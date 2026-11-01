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

```python
unsub = session.subscribe(uuid, on_value)      # callback(StateValue), arrival order
unsub = session.subscribe_connection(cb)       # callback(ConnectionChanged)
unsub = session.subscribe_structure_changed(cb)  # callback(StructureChanged)
unsub = session.subscribe_events(cb)           # callback(SessionEvent)
```

`subscribe_connection` and `subscribe_structure_changed` are filtered views
over `subscribe_events` (AGENTS.md push API). An unsubscribe handle is a
plain callable; calling it twice is allowed and does nothing.

### Callback rule

Every `cb` is a plain callable **run in the event loop**. It must not block.
Exceptions raised by a callback are logged (redacted) and never kill the
session. Callbacks must not mutate what they receive: every object the
contract passes out is a frozen dataclass. Callbacks may be sync or async;
the implementation checks with `inspect.iscoroutinefunction` and never
awaits a sync callback (an old-fork bug that flooded the log).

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

- `connect()` bootstraps once: probe, key exchange, auth, structure
  (cached by `lastModified`), `enablebinstatusupdate`. It raises
  `LoxoneAuthError` / `LoxoneConnectionError`; after a raise nothing keeps
  running.
- The **supervisor** (A.7) owns reconnection with backoff and jitter,
  token refresh, the keepalive watchdog and state re-sync. Consumers never
  see a raw socket error; they see `RECONNECTING` and later `CONNECTED`
  again.
- `close()` is idempotent and latches: a closed session stays closed.
- `AUTH_REQUIRED` means stored credentials or the token can no longer
  work; an `AuthRequired` event names the machine-readable reason.
  The consumer's job is a reauthentication flow, not a retry.
- Construction (injected `aiohttp.ClientSession`, host, credentials,
  `ssl`, `token_store`) is defined by A.6; this contract describes what a
  session *does*, not how you build one.

### Ordering guarantees

These are the guarantees consumers may rely on (and tests must pin):

1. The **first `ConnectionChanged(CONNECTED)` of a session arrives only
   after** `enablebinstatusupdate` was accepted **and** the initial value,
   text, daytimer and weather tables were applied [D + O, old fork].
   Before that moment `snapshot()` returns `None`.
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
   **never** delivered to state callbacks, and NFC Code Touch credential
   states (`lastcode`, `lasttag`, `events`) never leave the library at all
   [O, old-fork rule; AGENTS.md].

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
| `AuthRequired` | `reason` | credentials/token can't work: `invalid-credentials`, `token-invalid`, `user-blocked`, `user-disabled` |
| `TokenChanged` | `token: TokenData` | a fresh token was issued or refreshed — persist it now; never emitted on close, never carries a password |
| `TextStateEvent` | `uuid`, `icon_uuid`, `text` | text-state table entry (binary identifier 3) [D] |
| `DaytimerEvent` | `uuid`, `default_value`, `entries` | daytimer table entry (identifier 4) [D]; minutes since local midnight |
| `WeatherEvent` | `uuid`, `last_update`, `entries` | weather table entry (identifier 7) [D]; per-entry `timestamp_raw` stays raw — its epoch is unverified (verification debt 4) |
| `SlotsExhausted` | `code` | no event slot (close 4008) or connection capacity (HTTP 901) [D]; informational, the supervisor keeps trying |
| `OutOfService` | – | the Miniserver announced a restart (identifier 5) [D]; reconnect with backoff, do not reauthenticate |

Binary identifiers 0 (text), 1 (binary file) and 6 (keepalive) are
transport-level and produce no consumer events [D, R4 §2.7].

### `TokenData`

`TokenData` is the persistable token: `token`, `valid_until` (Loxone
seconds since 2009-01-01 UTC [D]), `hash_alg`, and `unsecure_password` —
which is the `unsecurePass` **flag** from `getjwt` [D], not a credential.
There is deliberately **no password field**. The token value is a secret:
it lives in the data (persistence needs it) but `repr`/`str` show `***`,
and it never enters a log line. `to_mapping()` / `from_mapping()` are the
token-store round trip. Whether tokens are requested with permission 2
(web, hours) or 4 (app, weeks) is decision D7 and belongs to A.4/A.7.

## Errors

Every failure derives from `LoxoneError`; messages and structured fields
carry no secret, host, serial or token, so `str(exc)` is safe to log. The
HA column is guidance for the integration (it uses translation keys).

| Error | Raised when | Home Assistant mapping (guidance) |
|---|---|---|
| `LoxoneConnectionError` | unreachable, TLS/DNS failure, retryable close codes | `ConfigEntryNotReady`; `cannot_connect` in flows |
| `LoxoneTimeoutError` | reply or keepalive missing in time | as above |
| `LoxoneProtocolError` | wire violation: bad header, body without header, body overrun, unknown identifier, unparsable text reply (carries `reason`) | reconnect (framing resyncs); a repeat across reconnects is `RepairRequired`-worthy — the stream, not the network, is broken |
| `LoxoneOutOfServiceError` | restart announced (identifier 5, `Code 503`) | `ConfigEntryNotReady` |
| `LoxoneSlotsExhaustedError` | `Code`/close 901 or 4008 (carries `code`) | `ConfigEntryNotReady` + repair hint |
| `LoxoneAuthError` | authentication/authorisation failed | `ConfigEntryAuthFailed` → reauth flow |
| `LoxoneInvalidCredentialsError` | password rejected after a real challenge | `invalid_auth` |
| `LoxoneTokenError` | token invalid/refresh rejected (incl. 477 [X], see LC-A.2-1) | reauth flow |
| `LoxoneUserBlockedError` | close 4003, fatal [D, O] | reauth flow, retry would extend the lockout |
| `LoxoneUserDisabledError` | close 4006, fatal [D, O] | reauth flow |
| `LoxoneCommandError` | command path failed (base of the three below) | translated `HomeAssistantError` |
| `LoxoneCommandRejected` | non-success LL `Code` (carries `code`) | `HomeAssistantError` |
| `LoxoneSecuredCodeError` | wrong visualisation password (`Code 500` on `ios` [D]) | `HomeAssistantError` |
| `LoxoneLockedError` | control is `jLocked`/read-only, checked before sending (carries `reason`) | `ServiceValidationError` |
| `LoxoneUnsupportedError` | type/command/firmware unsupported (carries `reason`) | repair issue / `ServiceValidationError` |

Transport exceptions (`aiohttp.ClientError`, `TimeoutError`, `OSError`)
are wrapped at the boundary (`raise … from err`). Programming errors
propagate; the supervisor retries only the documented retryable set.
Fatal close codes 4003/4006 are never retried, and a refresh that failed
for *connection* reasons never kills the stored token.

## Serialisation

`to_jsonable(obj)` converts contract objects to plain JSON data:
dataclasses become dicts (events gain their `"type"` tag), aware
datetimes become ISO 8601 UTC strings, and anything outside the contract
raises `TypeError`. Every output validates against
`schema/contract-v1.json`; the field names are the Python field names,
snake_case. Corpus expected-events use the same shapes (`docs/corpus.md`).

## Versioning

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

## Decisions from the owner's contract review (2026-11-01)

The three open questions of A.2 are decided; the gate "contract reviewed by
the owner" is passed (see `docs/rework/reports/GATE-contract-review.md`).

1. **`secured_details(uuid)` stays in the contract** as a fourth operation:
   `async secured_details(uuid: str) -> Mapping[str, object]`, a read of the
   control's `securedDetails` [D]. Its result is never logged, serialised by
   `to_jsonable`, or cached beyond the session. A.6/A.7 add it to
   `MiniserverSession` and the schema (additive, MINOR); B.22 consumes it.
2. **Token permission is 4 (app, weeks)** (D7): the token is persisted via
   `TokenChanged`, kept across reloads, and killed only on entry removal.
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
