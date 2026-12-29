# The aioloxone session contract

Status: **contract v1** (`aioloxone.contract.CONTRACT_VERSION == 1`), written
by work package [A.2](../rework/prompts/WP-A.2-session-contract.md) and
pending the owner's review. The Python source of truth is
[`src/aioloxone/contract.py`](../src/aioloxone/contract.py) and
[`src/aioloxone/errors.py`](../src/aioloxone/errors.py);
[`schema/contract-v1.json`](../schema/contract-v1.json) is the
language-neutral mirror of the same shapes (decision:
[ADR A.2](decisions/A.2-session-contract.md)). Nothing in this file is
implemented yet: implementations arrive with A.3–A.7. Until then no class
in `aioloxone` can talk to a Miniserver.

This contract binds the library and every consumer: the Home Assistant
integration `loxone_miniserver` first, later a Go daemon over the same
shapes, loxone-mcp and the CLI. Changing a name, a signature or a meaning
here is a breaking change (see [Versioning](#versioning)).

## The three operations

A session is exactly three things (R3c §4):

| Operation | What it gives you |
|---|---|
| `snapshot()` | `structure` (`aioloxone.structure.Structure`, delivered by A.8 — see `docs/structure.md`) plus `{state_uuid: StateValue(value, ts, confirmed)}` — everything needed to rebuild a consumer's view after a restart |
| events | one ordered stream: per-uuid `StateValue`s via `subscribe(uuid, cb)`, everything else as `SessionEvent` objects via `subscribe_events(cb)` |
| `command(cmd)` | one command to one control, answered by a `CommandResult`, optionally verified by reading a state back |
| `secured_command(cmd, code)` | the same write for a control the project
  marked `isSecured`, sent with the visualisation password [D]. `code` never
  enters a log line, a `repr`, a `CommandResult` or a diagnostic. Mapping:
  wrong code → `LoxoneSecuredCodeError`; another non-success `Code` →
  `LoxoneCommandRejected` (carries `code`); no release inside
  `SECURED_COMMAND_TIMEOUT` → `LoxoneTimeoutError`; a `jLocked` control →
  `LoxoneLockedError` before anything is sent; no open pass →
  `LoxoneConnectionError`. `command()` on such a control is refused, not
  downgraded — see the row below. |
| `fetch_file(path)` | one **finite** device file — a
  `camimage/{uuidAction}/{timestamp}` bell picture, an intercom still [D] —
  as `(body, content_type)`, over the session's adopted base and the HTTP
  token form. Bodies above `MAX_FETCH_BYTES` are refused before they are
  read. The URL carries the auth form, so neither the URL nor the raw path
  is ever logged; the log line is the route word and the byte count,
  redacted. Whether every generation serves these non-`/jdev` routes with
  that auth form is unobserved (LC-F.12-5) |
| `sys_info()` | the raw `/jdev/sys/info` text [O R4 §2.12]; the cap's
  value and rule are `controls/system.md`'s (`MAX_SYS_INFO_BYTES`, 1 MiB);
  the session enforces it **while reading** (declared length first, then the
  accumulating body) and refuses a larger reply as
  `LoxoneProtocolError(reason="oversize-body")`; a non-200 answer's body is
  read only as a bounded head. An HTTP 200 whose body is an `LL` envelope
  with a non-2xx `Code` (the device refusing the read to this user, live
  LC-L.1-1) raises `LoxoneCommandRejected(reason="ll-refusal")` carrying the
  code — never an authentication error. Parsing and BOM handling stay in the
  structure/control layer, and nothing in the library polls it |

```python
unsub = session.subscribe(uuid, on_value)      # callback(StateValue), arrival order
unsub = session.subscribe_connection(cb)       # callback(ConnectionChanged)
unsub = session.subscribe_structure_changed(cb)  # callback(StructureChanged)
unsub = session.subscribe_events(cb)           # callback(SessionEvent)
```

`subscribe_connection` and `subscribe_structure_changed` are filtered views
over `subscribe_events` (AGENTS.md push API). An unsubscribe handle is a
plain callable; calling it twice is allowed and does nothing.

**One structure type.** The structure a session hands out is
`aioloxone.structure.Structure`, the structure layer's model
(`structure.md`, SR-1): `Snapshot.structure` and `MiniserverSession.structure`
are that class, and the contract defines no second shape of it. A consumer
imports it as `from aioloxone import Structure` (or from
`aioloxone.structure`), and a `cast` between a "protocol view" and the model
has nothing left to convert (WP-P.8, review finding M16).

### Callback rule

Every `cb` is a plain callable run in the event loop, by one delivery task
per session, in the order the events happened. A callback may be sync or
async. If calling it returns an awaitable, the awaitable is awaited before
the next delivery. The check is on what the call returns, not on the
callable. Any other return value is ignored. A callback may await any
operation of the session it subscribed to: `command()`,
`secured_command()`, `close()`, and the rest. A slow callback delays later deliveries, never the
connection. Exceptions raised by a callback are logged (redacted) once per
callback, by the subscriber's registration number and, for a built-in, `asyncio` or
`aioloxone` exception, its type name only (no text the consumer can write),
and never
end the session. Callbacks must not mutate what they receive: every object
the contract passes out is a frozen dataclass. While a callback runs, the
session's own reads (`state`, `snapshot()`, `structure`) may already show
newer values than the event it was given, never older ones. A state
callback (`subscribe(uuid, cb)`) receives the values applied after it
subscribed: a value already applied — and so already in `snapshot()` — is
not replayed to it, so seeding from `snapshot()` and then subscribing never
goes backwards. An event callback receives every event still waiting for
delivery when it subscribes, in order.

## Lifecycle

`ConnectionState` is the only vocabulary a consumer sees for availability:

```
                connect()            initial tables applied
   CLOSED ──────────────────▶ CONNECTING ──────────────▶ CONNECTED
      ▲   ▲                        │  ▲                      │
      │   └───────── close() ──────┼──┼──────────────────────┤
      │                            ▼  │ (reconnected,        │
      └────── close() ─────  RECONNECTING ◀── supervisor     │
                                 │                           │
                                 ▼ (credentials/token dead)  │
                            AUTH_REQUIRED ──── close() ──────┘
```

- `connect()` bootstraps once: probe, public key, websocket open, key
  exchange, authentication, the version token and the structure (cached by
  `lastModified`). It raises `LoxoneAuthError` / `LoxoneConnectionError`;
  after a raise nothing keeps running. It sends no
  `enablebinstatusupdate`. It delivers the login's `TokenChanged` before
  returning or raising. A direct identity mismatch also emits `CLOSED`.
- [P] A library defect after the first `CONNECTED` closes the session and
  emits `ConnectionChanged(CLOSED)` once, including on the first pass.
  `run()` raises the original exception after delivery.
- `start_updates()` arms the push stream: `enablebinstatusupdate`, then the
  pass's first `ConnectionChanged(CONNECTED)` once the initial tables are in
  (§Ordering guarantees 1). It is idempotent; once called, every later
  reconnect pass re-arms itself. A session that never got this call stays
  `CONNECTING` with `snapshot() == None` — the documented no-information
  branch, not an error. A first pass that fails after this call ends the
  session as `connect()` does: the error carries out and nothing keeps
  running. `close()` does not un-latch it; calling it on a closed session
  raises `LoxoneConnectionError`.

```python
    async def connect(self) -> None: ...
    async def start_updates(self) -> None: ...
    async def close(self) -> None: ...
```

- The **supervisor** (A.7) owns reconnection with backoff and jitter,
  token refresh, the keepalive watchdog and state re-sync. Consumers never
  see a raw socket error; they see `RECONNECTING` and later `CONNECTED`
  again.
- `close()` is idempotent and latches: a closed session stays closed.
- `close()` never swallows its caller's cancellation. When it returns
  normally, `ConnectionChanged(CLOSED)` has been delivered. Called from
  inside a callback, it returns once the connection is closed, and
  `ConnectionChanged(CLOSED)` follows after that callback returns. A
  `close()` that is cancelled still finishes closing the connection, but
  the events not yet delivered, `CLOSED` included, are dropped.
- `close()` is the awaited shutdown. Awaited outside a callback, it
  returns only after every task the session started has ended. A host
  that shuts down by cancelling background tasks without awaiting them
  awaits `close()` in its own stop hook; cancelling `run()` alone is not
  an awaited shutdown.
- `AUTH_REQUIRED` means stored credentials or the token can no longer
  work; an `AuthRequired` event names the machine-readable reason.
  The consumer's job is a reauthentication flow, not a retry.
- Construction (injected `aiohttp.ClientSession`, host, credentials,
  `ssl`, `token_store`) is defined by A.6; this contract describes what a
  session *does*, not how you build one.

[P] `MiniserverClient.token_only(session, host, *, user, token, ssl=None,
expected_serial=None, remote_serial=None, client_uuid=None)` returns a client
using the supplied `TokenData` and `password=None`. No pass can fall back to
a password. A dead token raises `LoxoneTokenError` with `token-invalid` from
`connect()` or ends supervision with `AuthRequired` and the same error.
Use `connect()`, explicit best-effort `kill_token()`, then `close()` in
`finally` for revocation under auth §4.8. No update stream is needed.

`StructureStore` is the persistent structure cache, one seam like
`token_store`:

    async load() -> tuple[bytes, str] | None      # (body, last_modified marker); None = nothing stored
    async save(body: bytes, last_modified: str) -> None

Construction takes `structure_store=None`, and then the cache is
memory-only. Without it the whole file is re-downloaded on every pass. A
stored document is project data: never logged, never handed to a shareable
payload except through the redaction hook. The cache never decides whether
the session lives: an exception from either call is logged by its type only
and the pass continues without it (review L-M5), so `connect()` raises only
the documented error classes.

`MiniserverSession.target` is the resolved target the session dialled, for
consumers that must build a URL to the same device (an intercom stream, a
still image): a frozen, log-safe record

    target: host: str        # the adopted host, the form the session uses
            port: int        # the adopted port
            serial: str | None   # the API-key probe's snr, verbatim; never in the repr
            cloud_domain: str | None   # the adopted DataCenter domain, None for a local target

It is refreshed per pass, carries **no credential and no token**, and is the
only way a consumer learns the adopted cloud domain. Its members are personal
data (`structure.md` SR-7.5: addresses and the serial), so the record is safe
to *hold* and to pass to a hostname builder but never safe to log or
serialise unredacted. Building a device URL from anything else — a hard-coded
domain, the constructor's host string, a journalled address — is a defect.

`MiniserverSession.https_status: int | None` — the probe's `httpsStatus`
[O R4 §2.1: `1` TLS available, `2` certificate expired], refreshed on every
pass, `None` when the probe carried nothing. It is a readout for a repair
flow; the TLS decision stays the constructor's `ssl` choice.

`aioloxone.probe(session, host, *, port=None, ssl=None, expected_serial=None, sleep=None) -> ApiKeyInfo`
is the one call for a consumer that must know what is on the other end
**before** it builds a session — a discovery or configuration flow, the Home
Assistant config flow first. It sends the transport's API-key probe and nothing
else (`transport.md` §2.7: no public key, no websocket, no login, no token) and
answers the typed record `aioloxone.transport.MiniserverClient.probe` carries:
`serial` (personal data, never in the `repr`), `version`, `https_status`,
`local` and `is_in_trust`. It takes the same caller-owned
`aiohttp.ClientSession` and the same §2.3 `ssl` value as the constructor, so a
TLS choice means the same thing in both places, and its configuration refusals
are the same `LoxoneConnectionError` (`url-scheme`, `url-host`, `url-choice`,
`tls-target-no-serial`, `serial-mismatch`).

Both `probe()` and each direct session pass apply §2.3 before the first
request [P]. A caller-built TLS context with a scheme-less address starts
over HTTPS on port 443, even if the input includes a plain port. An explicit
HTTPS URL keeps its port. The standalone `port` argument overrides either
default. Automatic discovery (no scheme and `ssl=None`) still probes over
HTTP and the session can upgrade after the reply. `sleep` is the §3.3
back-off, injectable for the same reason a session's is: a test seam, never
something a configuration flow passes. It reports; it does not gate: the
firmware floor stays the caller's question (`meets_minimum_firmware` below), and
`connect()` still hands back a non-optional probe of its own.

Both `MiniserverClient` and `probe()` accept a keyword-only
`expected_serial: str | None = None` for direct connections [P, §2.6].
Supply it from trusted configuration. The client checks the reported
`snr` on every direct pass, including reconnects. Comparison and TLS label
construction ignore colons and ASCII case. The label must still be a single
valid DNS label. `ApiKeyInfo.serial` keeps the spelling from the probe.
`ApiKeyInfo.check_serial(expected_serial)` performs this check and accepts
`None` when no identity was supplied. A mismatch raises `serial-mismatch`
without either value in the error, before any public-key request or login.
The session emits `ConnectionChanged(CLOSED, reason="serial-mismatch")` and
stops without retrying. `run()` propagates the `LoxoneConnectionError`.
`url-choice` covers combining `expected_serial` with `remote_serial`
or using `ssl=False` with Remote Connect. Both fail before resolution.

For TLS at a bare IP, including an automatic upgrade, the
client builds the certificate hostname **before** sending the first secure
request. It uses only the configured direct or remote serial. Missing
identity raises `tls-target-no-serial` instead of trusting an HTTP reply.
An existing certificate hostname needs no serial. A plain probe can still
report a serial for discovery. Its value alone cannot authenticate a device.
The CLI has no serial option. For TLS it requires a hostname, even with
`--no-verify`. See [migration guidance](transport.md#migrating-direct-tls-connections).

[P, §§2.5–2.6] Every probe and public-key redirect must preserve the scheme,
host and effective port. This applies even without session credentials and
after cloud resolution. Only explicit cloud resolution can select a new
origin. An HTTPS lookup preserves the HTTPS floor. Signed reads and
websocket upgrades follow no redirects. An origin change during bootstrap,
a websocket redirect or a negotiated TLS mismatch raises `url-choice`
before a second request or key exchange. `HttpApi` still accepts the
`serial` keyword for compatibility. It cannot authorize a redirect.

[P, §3.6] After the probe, a session checks direct identity first, then
the firmware floor, then plans the dial. Unsupported firmware raises
`LoxoneUnsupportedError` with `firmware-below-floor` before an automatic
upgrade can require a serial. Standalone `probe()` still reports the version.

A consumer may check the supported floor before it builds a session, so
"firmware too old" is an answer in a configuration flow rather than a failed
connect: `aioloxone.structure.MINIMUM_SUPPORTED_FIRMWARE` (a tuple of
integers) and `meets_minimum_firmware(version, minimum=…) -> bool`.
Unverifiable versions count as supported — a repair must never fire for a
version the code could not read. The floor's value and its evidence live in
`docs/spec/auth.md` §4.9 with `structure.md` SR-2.3 taking the same number
(CG-6: the live-check ids are named there); the contract names the check, not
the number.

The opt-in `structure_check_interval` is on hold (LC-F.12-4): contract v1
adds no polling knob.

### Ordering guarantees

These are the guarantees consumers may rely on (and tests must pin):

1. The **first `ConnectionChanged(CONNECTED)` of a session arrives only
   after** `enablebinstatusupdate` was accepted **and** the initial value and
   text tables have each completed within `INITIAL_TABLES_WINDOW`. The
   daytimer and weather tables are applied as they arrive and are never
   waited for: weather exists only with an active weather subscription [D],
   so waiting for it can never complete on a house without one. A window that
   expires without both required tables ends the pass as an ordinary
   retryable failure — never a silent `CONNECTED` on partial state. Before
   that first `CONNECTED`, `snapshot()` returns `None`.
2. **Per-uuid ordering**: state callbacks for one uuid fire in the order
   the Miniserver sent the values; a consumer never sees value B before
   value A when B followed A on the wire.
3. **`StructureChanged` precedes states of new controls**: when a control
   appears in the new structure, its `StructureChanged` event was already
   delivered before any `StateValue` for one of its uuids [policy — the
   library applies the reload before dispatching states].
4. `snapshot()` never goes backwards: while reconnecting it keeps the last
   known values, each with its own `confirmed` flag and reception `ts`.
5. Auth replies (`getkey2`, `getjwt`, `refreshjwt`, `getvisusalt`, …) are
   **never** delivered to state callbacks, and the NFC Code Touch credential
   states (`lastcode`, `lasttag`, `events`, `nfcLearnResult`, `lastid`) are
   **never delivered raw**: a credential value never appears in a state
   callback, a `TextStateEvent`, an event payload, a log line, a `repr` or any
   serialised payload. What a subscriber may receive for one of those uuids is
   the element-wise redaction with the marker `[redacted]` (see
   §Serialisation), and the structural rule of `structure.md` SR-7.2 for
   `nfcLearnResult`'s JSON array; a consumer never has a path to the raw
   value.

### State is unknown until confirmed

`StateValue.confirmed` is True only after the Miniserver reported that
value on the event stream; it is **never** set from a command reply
[proposal §3 rule 3]. Likewise `CommandResult.verified`:

> A `Code 200` reply never proves a write worked: an unknown command
> answers `Code 200` with value `"0"`, the same as a real zero [O]
> (R4 §2.8). Read the state back.

`Command.verify` describes the read-back declaratively (`VerifySpec`:
state uuid, a restricted `'OP LITERAL'` predicate, a timeout) so the
verification is expressible in JSON and a non-Python implementation
verifies the same way. `verified=None` means verification was not
requested or the control has no state to read back.

## Events

Everything `subscribe_events` delivers (state values themselves arrive
per-uuid):

| Event | Payload | Meaning (evidence) |
|---|---|---|
| `ConnectionChanged` | `state`, `reason`, `close_code` | lifecycle transition; `close_code` set when a websocket close caused it [D, 4003–4008 table] |
| `StructureChanged` | `last_modified` | the structure file changed on the Miniserver |
| `AuthRequired` | `reason` | credentials or the stored token can no longer
  work. The reason vocabulary is the contract's existing four —
  `invalid-credentials`, `token-invalid`, `user-blocked`, `user-disabled` —
  and it is reached **only** from the mapping of `auth.md` §8.4: `token-invalid`
  fires only when the spec's one password-login fallback could not run. Every
  other auth failure is a connection-class failure (`RECONNECTING`), never a
  reauthentication request. |
| `TokenChanged` | `token: TokenData` | a fresh token was issued or refreshed — persist it now; never emitted on close, never carries a password |
| `TextStateEvent` | `uuid`, `icon_uuid`, `text` | text-state table entry (binary identifier 3) [D] |
| `DaytimerEvent` | `uuid`, `default_value`, `entries` | daytimer table entry (identifier 4) [D]; minutes since local midnight |
| `WeatherEvent` | `uuid`, `last_update`, `entries` | weather table entry (identifier 7) [D]; per-entry `timestamp_raw` stays raw — its epoch is unverified (verification debt 4) |
| `SlotsExhausted` | `code` | no event slot (close 4008) or connection capacity (HTTP 901) [D]; informational, the supervisor keeps trying |
| `OutOfService` | – | the Miniserver announced a restart (identifier 5) [D]; reconnect with backoff, do not reauthenticate |

Binary identifiers 0 (text), 1 (binary file) and 6 (keepalive) are
transport-level and produce no consumer events [D, R4 §2.7].

### `StructureChanged`

`session.structure` is the structure the session has **applied**: it is
readable as soon as `connect()` returns, and on a change the session applies
the new structure, then emits `StructureChanged`, then dispatches states — so
a callback reading `session.structure` sees the structure its own event
announces. The diff is the consumer's (`structure.md` SR-8).

### `TokenData`

`TokenData` is the persistable token: `token`, `valid_until` (Loxone
seconds since 2009-01-01 UTC [D]), `hash_alg`, and `unsecure_password` —
which is the `unsecurePass` **flag** from `getjwt` [D], not a credential.
There is deliberately **no password field**. The token value is a secret:
it lives in the data (persistence needs it) but `repr`/`str` show `***`,
and it never enters a log line. `to_mapping()` / `from_mapping()` are the
token-store round trip. Tokens are requested with permission 4 (app, weeks) —
owner decision D7, recorded below — and the permission is a request parameter,
not contract data: `TokenData` carries no permission field, and nothing in the
library infers a lifetime from the value.

`token_rights: int | None = None` carries the raw `tokenRights` value of the
`getjwt` reply [D v16 p. 16-17 "List of permission bit-flags", p. 30
"{tokenRights} holds a bitmap"], **undecoded**: the document names the bits
that gate *access*, but nothing names a bit the library would need to branch
on, so no rule in the library keys on them and none is invented.
`to_mapping()` / `from_mapping()` round-trip it when present and tolerate its
absence, so a token store written before the field exists keeps working and
never gains a guessed value. `MiniserverSession.token_rights: int | None` is
the current token's value, `None` before the first token.

`client_uuid: str | None = None` is the client identity the token was issued
for — the 16-byte id in Loxone's 8-4-4-16 printed form (`auth.md` §4.1), a
**per-session** value, not a library constant. It is persisted with the token
and round-tripped by `to_mapping()` / `from_mapping()` (absent in an old
store → `None`, never a guessed identity). `MiniserverSession` exposes the
identity it used; construction may override it, and the default stays stable
across passes for one store.

## Errors

Every failure derives from `LoxoneError`; messages and structured fields
carry no secret, host, serial or token, so `str(exc)` is safe to log. The
HA column is guidance for the integration (it uses translation keys).

| Error | Raised when | Home Assistant mapping (guidance) |
|---|---|---|
| `LoxoneConnectionError` | unreachable, TLS/DNS failure, retryable close codes, **and a configuration refusal — a target that cannot be parsed or an unparsable probe reply (`reason="configuration"`, or the section's own sub-word such as `probe-reply-unparsable`)** | `ConfigEntryNotReady`; `cannot_connect` in flows |
| `LoxoneTimeoutError` | reply or keepalive missing in time, **or a secured queue entry expiring unreleased inside `SECURED_COMMAND_TIMEOUT`** | as above |
| `LoxoneProtocolError` | wire violation: bad header, body without header, body overrun, unknown identifier, unparsable text reply, **a payload that is not XML (`reason="not_xml"`) or not an object (`reason="not_an_object"`)** (carries `reason`) | reconnect (framing resyncs); a repeat across reconnects is `RepairRequired`-worthy — the stream, not the network, is broken |
| `LoxoneOutOfServiceError` | restart announced (identifier 5, `Code 503`) | `ConfigEntryNotReady` |
| `LoxoneSlotsExhaustedError` | `Code`/close 901 or 4008 (carries `code`) | `ConfigEntryNotReady` + repair hint |
| `LoxoneAuthError` | authentication/authorisation failed | `ConfigEntryAuthFailed` → reauth flow |
| `LoxoneInvalidCredentialsError` | password rejected after a real challenge | `invalid_auth` |
| `LoxoneTokenError` | **recorded by the auth machine** when it drops a dead token and runs its one password login (`auth.md` §4.7): that recovery is internal and a consumer never sees it. The transport raises it on exactly one branch — the dead token with **no** password login available to fall back on (`auth.md` §8.4) — and on no other. | reauth flow, on that branch only |
| `LoxoneUserBlockedError` | close 4003, fatal [D, O] | reauth flow, retry would extend the lockout |
| `LoxoneUserDisabledError` | close 4006, fatal [D, O] | reauth flow |
| `LoxoneCommandError` | command path failed (base of the three below) | translated `HomeAssistantError` |
| `LoxoneCommandRejected` | non-success LL `Code` (carries `code`) | `HomeAssistantError` |
| `LoxoneSecuredCodeError` | wrong visualisation password (`Code 500` on `ios` [D]) | `HomeAssistantError` |
| `LoxoneLockedError` | control is `jLocked`/read-only, checked before sending (carries `reason`) | `ServiceValidationError` |
| `LoxoneArgumentError` | a command refused **before sending** because an
  argument is outside its documented domain (`reason="argument_out_of_range"`)
  or the control has no such command (`reason="no_such_command"`). Base of
  `LoxoneCommandError`, also a `ValueError`: a refused command never reaches
  the wire (controls README §Arguments out of range). | `ServiceValidationError` |
| `LoxoneUnsupportedError` | type/command/firmware unsupported (carries
  `reason`), **and `command()` called for a control the project marked
  `isSecured` — `reason="secured-control"`, raised before anything is sent** |
  repair issue / `ServiceValidationError` |

Transport exceptions (`aiohttp.ClientError`, `TimeoutError`, `OSError`)
are wrapped at the boundary (`raise … from err`). Programming errors
propagate; the supervisor retries only the documented retryable set.
Fatal close codes 4003/4006 are never retried, and a refresh that failed
for *connection* reasons never kills the stored token.

### A raw command path

A consumer that sends a command **it did not build from a typed control** — a
service that takes a command path from the user, a CLI, a script — passes it
through `aioloxone.validate_command_path(path) -> str` first:

- `path` is the control's **action segment**: the command word and its
  `/`-separated arguments, without the `jdev/sps/io/{uuid}/` route prefix the
  transport adds (`transport.md` §5.1) — `on`, `hsv(200,100,100)`,
  `getNodeValue/1/a;b`, `setTimer/1/2/0f1a/0`,
  `text/Pause%20%2F%20play%20now`;
- it returns the value unchanged, or raises `LoxoneArgumentError` with
  `reason="argument_out_of_range"` — the row above — **before anything is
  sent**: a segment that is empty, `.` or `..` (checked again after
  percent-decoding), a raw `?`, `#`, `@`, backslash or control character, a
  malformed percent escape or one of a structural character, and an argument
  that is spelled as a number but is not a finite one or is neither a number
  nor an id (`manualPosition/5O`, `manualPosition/nan`);
- its message names the class, never the value: a command path can carry a
  credential-shaped segment, so `str(exc)` stays safe to log.

The grammar is the library's own — the device documents none of it (owner
decision O7; controls README §Command construction and §Arguments out of
range). `command()` and `secured_command()` do **not** re-validate what a
typed builder produced: the builders own the escaping and the domains, and a
blanket second pass would double-escape every family escaper. This gate is for
the value that came from outside the type system (WP-P.8, review finding M16).

### Error reasons

Import `ErrorReason` from `aioloxone` to check a fixed reason on
`LoxoneError.reason`, for example
`exc.reason == ErrorReason.PROBE_REPLY_UNPARSABLE`. Members are strings and
compare equal to the values below.

`LoxoneError.reason` can also contain a generated string such as
`remote-status-<status>` or `truncated-table:<table>`, a caller-supplied
string, or `None`.

[P] `URL_CHOICE` covers conflicting TLS or connection options, a refused
redirect, a websocket TLS mismatch or an invalid
serial DNS label (transport §§2.3, 2.5, 2.6). `SERIAL_MISMATCH` identifies a direct probe that failed the configured identity check.

Close-policy members also appear on `ConnectionChanged.reason` and
`AuthRequired.reason`.

| Member | String value |
|---|---|
| `ARGUMENT_OUT_OF_RANGE` | `argument_out_of_range` |
| `AUTH_DEADLINE` | `auth-deadline` |
| `BODY_OVERRUN` | `body-overrun` |
| `BODY_WITHOUT_HEADER` | `body-without-header` |
| `CONNECTION_LOST` | `connection-lost` |
| `CREDENTIALS_REJECTED` | `credentials-rejected` |
| `DYNDNS_HOST_FORM` | `dyndns-host-form` |
| `FENC_REPLY_UNUSABLE` | `fenc-reply-unusable` |
| `FIRMWARE_BELOW_FLOOR` | `firmware-below-floor` |
| `FIRMWARE_UPDATE` | `firmware-update` |
| `HASH_ALG_UNSUPPORTED` | `hash-alg-unsupported` |
| `HEADER_BYTE_0` | `header-byte-0` |
| `HEADER_IDENTIFIER` | `header-identifier` |
| `HEADER_LENGTH` | `header-length` |
| `INVALID_CREDENTIALS` | `invalid-credentials` |
| `J_LOCKED` | `jLocked` |
| `KEYEXCHANGE_REJECTED` | `keyexchange-rejected` |
| `KEY_REQUEST_REJECTED` | `key-request-rejected` |
| `LL_REFUSAL` | `ll-refusal` |
| `LL_UNPARSABLE` | `ll-unparsable` |
| `MINUTES_OUT_OF_RANGE` | `minutes-out-of-range` |
| `NETWORK` | `network` |
| `NOT_AN_OBJECT` | `not_an_object` |
| `NOT_XML` | `not_xml` |
| `NO_SUCH_COMMAND` | `no_such_command` |
| `OVERSIZE_BODY` | `oversize-body` |
| `OVERSIZE_MESSAGE` | `oversize-message` |
| `PROBE_REPLY_UNPARSABLE` | `probe-reply-unparsable` |
| `PUBLIC_KEY_NOT_SPKI` | `public-key-not-spki` |
| `PUBLIC_KEY_STALE` | `public-key-stale` |
| `READ_ONLY` | `read-only` |
| `REMOTE_PORT_CLOSED` | `remote-port-closed` |
| `ROUTE_UNKNOWN` | `route-unknown` |
| `SALT_REJECTED` | `salt-rejected` |
| `SALT_UNUSABLE` | `salt-unusable` |
| `SECURED_CONTROL` | `secured-control` |
| `SECURED_QUEUE_EXPIRY` | `secured-queue-expiry` |
| `SERIAL_MISMATCH` | `serial-mismatch` |
| `STRUCTURE_FILE` | `structure file` |
| `TEXT_NOT_UTF8` | `text-not-utf8` |
| `TIMEOUT` | `timeout` |
| `TLS_TARGET_NO_SERIAL` | `tls-target-no-serial` |
| `TOKEN_ACQUISITION_REFUSED` | `token-acquisition-refused` |
| `TOKEN_COMMAND_REFUSED` | `token-command-refused` |
| `TOKEN_INVALID` | `token-invalid` |
| `TOKEN_REFRESH_FAILED` | `token-refresh-failed` |
| `TOKEN_RIGHTS_DENIED` | `token-rights-denied` |
| `TOO_LARGE` | `too-large` |
| `UNKNOWN_CLOSE_CODE` | `unknown-close-code` |
| `UNROUTABLE_CONTROL` | `unroutable-control` |
| `URL_CHOICE` | `url-choice` |
| `URL_HOST` | `url-host` |
| `URL_SCHEME` | `url-scheme` |
| `USER_BLOCKED` | `user-blocked` |
| `USER_DISABLED` | `user-disabled` |
| `UUID_LENGTH` | `uuid-length` |
| `WATCHDOG` | `watchdog` |

## Message Center repair identifiers

[P] `message_center_issue_id(entry_uuid, *, namespace="")` returns a stable
opaque suffix with an optional literal `namespace:` prefix. It masks the
UUID hardware slot before hashing (system.md §Message Center). Use a
non-personal namespace per installation. Retire existing ids of the form
`namespace:entryUuid` (or bare `entryUuid`) and regenerate active repairs
from their entries. The old suffix could expose a device serial.

## Serialisation

`to_jsonable(obj)` converts contract objects to plain JSON data:
dataclasses become dicts (events gain their `"type"` tag), aware
datetimes become ISO 8601 UTC strings, and anything outside the contract
raises `TypeError`. Every output validates against
`schema/contract-v1.json`; the field names are the Python field names,
snake_case. Corpus expected-events use the same shapes (`docs/corpus.md`).

`to_jsonable(obj, *, redact=None)` converts contract objects to plain JSON
data. `aioloxone.redaction` is the single redaction rule set:
`PERSONAL_FIELDS` marks the fields, `redacted_payload(obj)` produces a
shareable payload, and `redact=` opts a general caller in — the default keeps
today's output. `PERSONAL_FIELDS` **is** the set of `structure.md` SR-7.5, in
one place: the serial number, Miniserver name, project name, local and remote
URLs, hostname, location, latitude/longitude/altitude, currency, the current
user's name and uuid, media-server MAC addresses and hosts, every
project-chosen name (rooms, categories, controls, operating-mode names,
the message-center and statistic-output display names), and the user name
of an NFC access-history entry (personal the same way although it is read
outside the file — owner ruling 2026-12-06). The module's private secret
table marks the remaining credentials and device identities: the token
value, the members of the resolved target and dial records, the serial the
API-key probe reports, the session key and the visusalt hash.
[P] `Command.action`, `SecuredRequest.action` and `SecuredRequest.code`
are omitted from `repr` and carry `[redacted]` in shareable payloads.
The original fields, ordinary unredacted serialization and outbound
command text are unchanged.

The whole-document payload (`Structure.raw`, and each control's `details`) is
**never** serialised: `to_jsonable` refuses it rather than emitting a copy
that happens to look clean. The output of `redacted_payload` keeps these
shapes and field names, so a schema-validating consumer sees one document
whether redacted or not. Two consumers never opt in, because they never opt
out: the recorder in `aioloxone.testing` and the integration's diagnostics
export always redact (CG-3's ruling), each with a test that fails when a
personal field survives.

Calling it on a part instead of the whole makes the rule visible:
`to_jsonable(structure)` serialises in either mode without the raw document
— unredacted through the structure's own lean view, redacted by the typed
walk of its fields described below — while a
bare `to_jsonable(control)` has no lean view to fall back on, so the walk
reaches its `details` and the same whole-document rule refuses the call
unredacted; a single control is serialised with `redact=True`.

Records that carry a stream credential — the parsed `securedDetails`
result and its channel-pair record — are refused in **both** modes
(`structure.md` SR-7.4): a redaction of one would still say which
channel holds a usable pair, so no payload of them exists. For every
record whose debug `repr` hides fields, a test pins the parity: the
payload marks each hidden field, leaves it out, or refuses the record —
the two paths never disagree in the direction that prints (2026-12-06).

Default-deny (owner ruling 2026-12-06, the same principle as the anonymiser):
under `redact=True` a dataclass with no registered owner is **refused** — its
fields are not known to be free of personal text, so `redacted_payload`
raises instead of passing them through verbatim. A registered owner whose
record publishes by allow-list emits only its listed fields; an unlisted
field — including one the record grows later — carries the marker, so the
shape is kept and nothing new travels without a registration. The
credential and address records — `TokenData`, the API-key probe result, the
dial target, the NFC access record, the session key and the salt — publish
by allow-list too, each listing exactly what its debug `repr` shows (fix
round P.5b); the resolved `Target` publishes by its marks. And a
dataclass field named on the never-shown floor — `name`, `title`, `message`,
`user`, `ip`, `mac`, `host`, `serial`, `snr` — is marked under **every**
owner. The floor is about record fields only: the keys of plain JSON data
passed in by the caller keep the owner-hint rules above, so a shape-only
document whose `name` key holds the type name `"str"` passes unchanged
(orchestrator ruling (a), fix round P.5b).

Threat model (orchestrator decision, fix round P.5e): redaction protects
against **accidental** exposure of Miniserver and account data that flows
through the library's own types and documented paths — diagnostics,
recordings, logs and reprs. It is not a sandbox against consumer code
written to defeat it. Within that model the shareable walk stays
fail-closed and cheap, as follows.

Fail-closed (fix rounds P.5d, P.5e and L.8): under `redact=True` the walk
publishes a record only when `type(obj)` **is** one of this library's own
registered record classes — registration is by class identity, never by
the module name or any other label a class carries — field by declared
field: the allow-list and the floor above decide each field, and the
built-in `Structure` is walked through its typed sections with its lean
view's exclusions (`raw`, `index`, a control's `details`). It never asks an
object's `to_jsonable()` in this mode. A consumer's subclass of any library
record, a consumer's own dataclass, any object declaring its own
`to_jsonable` (found without running it: a property or other descriptor is
never executed by the lookup, in either mode), and any scalar, `Mapping`,
list or tuple whose type is not exactly a built-in (`dict`, `list`,
`tuple`, `str`, `int`, `float`, `bool`, `None`, plus an aware `datetime`,
the parser's read-only dict view and the library's own enums) raise
`TypeError` naming only the class, before any of its data is read. A
`@dataclass` subclass of one of those types, or a dataclass `Mapping`, is
refused the same way: the decorator does not make a data type part of the
contract (fix round L.8). A mapping key the payload will publish is judged
by that same exact-type rule before it is formatted, so a `str` subclass or
an `int` enum cannot put its own display text where a key goes; an exact
`str` or `int` key is unchanged (fix round L.8). The
refusal applies to every value the serializer would otherwise publish, at
any depth, so a structure or snapshot holding one is refused whole. A value
under a field that is already marked, or inside a raw block or a raw
personal section, is not published at all: it is dropped or marked, not
refused. The unredacted mode keeps asking lean views first, as above, and
refuses an object whose declared `to_jsonable` is not a plain method
instead of falling back to its fields (fix round L.8).

Inside a typed record, only the maps whose keys are identities or state
names — the structure's `rooms`, `categories`, `controls`, `all_controls`
and `message_center`, and the `states` maps of a control, the global
states, a message-center entry, the weather server and a snapshot
(`aioloxone.redaction.holds_keyed_entries`) — treat their keys as data;
their keys are judged before the raw-block and whole-section rules, so a
parsed control filed under `mediaServer` stays a control. Every other
mapping field keeps the owner-hint rules. A plain document — a raw
recording, a caller's dict — has no class to say what an entry is, so it
keeps the whole-section and raw-block rules under every key: an entry
keyed `mediaServer` is marked whole and one keyed `raw` or `details` is
left out (fix round P.5e).

## Test doubles

A consumer's tests do not have to reach a device. The kit ships
`aioloxone.testing.FakeClient`: an in-memory implementation of the session
surface above — `connect`, `structure`, `probe`, `https_status`, `target`,
`stats`, the four subscription methods, `command`, `secured_command`,
`secured_details`, `fetch_file`, `sys_info`, `start_updates`, `snapshot`, an
awaited `close` and the event stream — with no socket and no crypto,
serving the same synthetic structure document, `SentCommand` records and
`Fault` enumeration as the wire fake. It satisfies this contract, not a
subset of it: a test that puts it where a session is built asserts what a
test against a real session asserts. What a consumer replaces is that call —
`_build_session` in the integration's entry — and not the class, and the
patch goes on the binding the calling module looks up: if the setup module
does `from .entry import _build_session`, it calls its own binding, so the
patch targets that module — `mock.patch("pkg.setup._build_session", ...)` —
and patching the defining module instead changes nothing for that caller.
The fake takes no host, user, password or token and is a
`MiniserverSession`, never a `MiniserverClient`, so the field that holds it
is annotated `MiniserverSession`. Its behaviour, and the places where it
deliberately differs from the wire, are specified in
[`docs/spec/testing.md`](spec/testing.md) §12.

## Versioning

- Contract v1 is **unreleased** (owner ruling of 2026-11-04,
  `docs/spec/contract-pending.md` § "Owner ruling (2026-11-04)"): no consumer
  has shipped against it, so the items the ruling marks *meaning change*
  (CG-G10-1, CG-G10-2 and the mood-id and `analog_value` rows of CG-G10-12)
  land as v1 corrections, not as a MAJOR.
- `CONTRACT_VERSION = 1` mirrors `schema/contract-v1.json`; a document
  from a newer contract must be rejected, never guessed at.
- SemVer for the package: an additive change (new optional field, new
  event type, new method) is a MINOR; removing or renaming a public name,
  changing a callback signature or an exception type is a MAJOR.
- New *required* JSON fields are a MAJOR for consumers that validate
  strictly; the schema keeps `additionalProperties: false` so a renamed
  field fails loudly on both sides.
- The integration pins `aioloxone==x.y.z` exactly; a Go daemon pins a
  `CONTRACT_VERSION`.
- **0.2.0** settles the public surface (WP-P.8): the session hands out
  `aioloxone.structure.Structure` and the `contract.Structure` protocol is
  gone; the package root exports `MiniserverClient`, `ApiKeyInfo`,
  `AuthFailureLedger`, `probe` and `validate_command_path`; and the four names
  a consumer imported from `controls.climate`/`controls.shading` are in those
  modules' `__all__`. For a 0.1.0 consumer the first is breaking (a `cast` and
  an annotation to update) and the rest are additive; `CHANGELOG.md` lists
  them under the 0.2.0 headings.

## Decisions from the owner's contract review (2026-11-01)

The three open questions of A.2 are decided; the gate "contract reviewed by
the owner" is passed (see `docs/rework/reports/GATE-contract-review.md`).

1. **`secured_details(uuid)` stays in the contract** as a fourth operation:
   `async secured_details(uuid: str) -> Mapping[str, object]`, a read of the
   control's `securedDetails` [D]. Its result is never logged, serialised by
   `to_jsonable`, or cached beyond the session. A.6/A.7 add it to
   `MiniserverSession` and the schema (additive, MINOR); B.22 consumes it.
2. **Token permission is 4 (app, weeks)** (D7): the token is persisted via
   `TokenChanged`, kept across reloads, and revoked only for entry removal,
   unused validation or supersession of this client's own token (auth §4.8).
   A.4 requests it, A.7 refreshes it.
3. **No `send_raw` in v1.** `Command(uuid, action)` is the only write path;
   the CLI (A.15) and the legacy service shim (C.6) send an arbitrary action
   word through `Command` with `verify=None`, and the result is honestly
   `verified=None`.

Follow-ups passed to dependents, not contract changes: A.6/A.7 widen the
callback annotations to `Callable[[X], None | Awaitable[None]]`
(REVIEW-A.2 finding 3); `to_jsonable` rejects `set`/`frozenset` like
`bytes` (finding 4); A.3 adds the decoder test over
`tests/corpus/sample-minimal` (finding 1); the corpus loader's expected-type
list is pinned to the schema enum (finding 2).
