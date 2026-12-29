# The transport (`aioloxone.transport`)

`MiniserverClient` is the asyncio implementation of
`aioloxone.contract.MiniserverSession`: probe, key exchange, authentication,
structure, push stream, commands — and, once `start_updates()` reached
`CONNECTED`, the supervisor that keeps the session alive in place:
reconnection with back-off, the close-code policy table, token persistence
and structure-change detection. The behaviour is specified in
`docs/spec/transport.md`; this page is the consumer's view of it.

## Session injection

All HTTP and the websocket ride **your** `aiohttp.ClientSession`. The library
never creates a session and never builds an `SSLContext` (AGENTS.md rule 5,
transport §1.2). TLS is a value you decide outside the event loop:

| `ssl=` | Meaning |
|---|---|
| `None` (default) | no choice: when the address carries no scheme either, the API-key probe decides — `httpsStatus` 1 dials TLS, 2 stays plain and logs a warning, absent stays plain (transport §2.3) |
| `False` | plain HTTP and `ws://`, whatever the probe says |
| an `SSLContext` you built | TLS with that context |

An explicit `https://` address is a TLS choice too; `https://` together with
`ssl=False` is refused (`reason="url-choice"`) before anything is sent. The port
is never a TLS signal: a Gen 1 answers plain HTTP on 443.

### Migrating direct TLS connections

[P] Direct sessions and `probe()` now start over HTTPS when you supply an
`SSLContext`. With a scheme-less address the first request uses port 443.
For another TLS port use an explicit HTTPS URL, or the standalone probe's
`port=` override.

If you connect by IP, pass `expected_serial=` from trusted configuration
to both calls. Colons and ASCII case do not affect the comparison or the
TLS hostname. The client builds that name before the first secure
request, including automatic upgrades. A missing serial
at that point raises `tls-target-no-serial`.
You can also configure a hostname covered by the device certificate.

```python
from aioloxone import MiniserverClient, probe

info = await probe(session, address, ssl=context, expected_serial=trusted_serial)
client = MiniserverClient(
    session, address, user=user, password=password, ssl=context, expected_serial=trusted_serial
)
```

Never take `trusted_serial` from an unauthenticated discovery response.
Every direct probe must match the configured identity or the client
raises `serial-mismatch` before requesting the public key. This closes
the session even on a supervised reconnect. An automatic HTTP
probe can still select plain transport. Use an explicit HTTPS URL or
TLS context if your application requires TLS.

### Shared session example

Home Assistant passes its shared session:

```python
from homeassistant.helpers.aiohttp_client import async_get_clientsession

session = async_get_clientsession(hass, verify_ssl=entry.data["verify_ssl"])
client = MiniserverClient(
    session,
    entry.data["host"],                      # host, host:port or an http(s) URL
    user=entry.data["username"],
    password=entry.data["password"],
    token=stored_token,                      # TokenData from an earlier TokenChanged
    client_uuid=stored_client_uuid,          # persist client.client_uuid with the token
    structure_store=my_store,                # optional: load()/save() of (bytes, lastModified)
    auth_failures=ledger,                    # optional: the 401 window across setup retries (below)
)
```

Use `async_create_clientsession` instead when the Loxone cloud's cookies must
stay out of the shared jar.

## The two phases

```python
await client.connect()        # probe, public key, websocket, key exchange, auth, structure
build_platforms(client.structure)
await client.start_updates()  # enablebinstatusupdate; returns once the value and text tables arrived
```

* After `connect()` the structure is readable, the state is `CONNECTING`,
  `snapshot()` is `None` and no state or `ConnectionChanged` has been
  delivered. A `TokenChanged` from the login **is** delivered during
  `connect()`, so you hold the new token before anything else happens
  (transport §3.1, §8.1) — persist it.
* `start_updates()` sends `enablebinstatusupdate` and returns when the value
  table and the text table both arrived inside `INITIAL_TABLES_WINDOW` (5 s);
  the first `ConnectionChanged(CONNECTED)` comes after the initial states.
  Daytimer and weather tables are delivered when they arrive and never waited
  for. It is idempotent.
* `start_updates()` also arms the supervisor (below). A concurrent second call
  waits for the first and sends nothing; a later call is a no-op.
* `close()` is idempotent and latching, ends with
  `ConnectionChanged(CLOSED)`, and never kills the token. `kill_token()` is
  the explicit call for entry removal or an unused validation or superseded
  token of your own client (auth §4.8) — **call it
  before `close()`**: it needs the open pass to reach the device, and after
  `close()` it only discards the local copy (the server-side entry then ages
  out). Home Assistant's remove-entry hook runs after unload, so the
  integration kills the token in its unload path when the entry is being
  removed, or opens a short pass for it.

For a short cleanup pass use the original connection settings. An invalid
stored token raises `LoxoneTokenError` without attempting password login.
Revocation is best effort. Acknowledgement alone cannot prove removal [O].

```python
cleanup = MiniserverClient.token_only(
    session, host, user=user, token=stored, expected_serial=trusted_serial, ssl=context
)
try:
    await cleanup.connect()
    await cleanup.kill_token()
finally:
    await cleanup.close()
```

A consumer without a platform split makes one call:

```python
await client.run()   # connect(), start_updates(), then supervise until close() or a fatal row
```

`run()` raises what `connect()`/`start_updates()` raise on the first pass —
except a credentials rejection (401), which enters the supervisor's 401 window
below like on any later pass (owner ruling 2026-11-11) — and later only a fatal row's error (`LoxoneUserBlockedError`,
`LoxoneUserDisabledError`, `LoxoneInvalidCredentialsError` past the 401 window)
or a defect of the library. A serial mismatch or a token-only refusal also
ends supervision. After `CONNECTED`, even on the first pass, a defect emits
`CLOSED` before `run()` raises. Cancelling `run()` closes the session.

## The supervisor

Every pass that ends after the first `CONNECTED` is followed by another one —
the whole sequence again: probe, key exchange, the stored token
(`authwithtoken`), the version token, `enablebinstatusupdate`, the initial
tables, `CONNECTED`. You never re-arm anything. `client.stats.reconnects`
counts the passes the supervisor started.

* **Back-off** before attempt *n* (0-based within one outage):
  `min(300, 2ⁿ)` s — 1, 2, 4 … 256, then 300 — scaled by a jitter factor in
  [0.5, 1.0] from the injectable `rng=`, then raised to the row's floor
  (`min_delay`). A pass that reaches `CONNECTED` ends the outage: the next one
  starts at attempt 0 again.
* **One flip per real change.** `ConnectionChanged(RECONNECTING)` once when the
  outage starts (with the close code and, for rows that name one, the reason),
  `ConnectionChanged(CONNECTED)` once when it ends; failed attempts in between
  emit nothing. `snapshot()` keeps the last values meanwhile.
* **Logging**: one INFO line per outage per row (the 401 rows at DEBUG),
  every repeat at DEBUG, and one INFO line `reconnected to the Miniserver` on
  recovery. No host, serial, token or credential.
* **`close()`** during a back-off or a pass ends the session within one tick.

### The policy table

One table decides every ending (`aioloxone.transport.policy`, transport §7.4;
the vectors `close-*`/`code-*` pin it). `event` is the contract event beyond
the standard flip (`connection_changed`: the reason rides on the flip);
`min_delay` is a floor in seconds; `reset_backoff` restarts the schedule;
`password_login` allows the auth machine's one password login **in this pass**.
There is no "check the token first" column: every pass runs the stored-token
path, and a password login happens only when the machine finds the token dead.
This table is generated from `POLICY_ROWS`; a test fails when the two differ.

<!-- policy-table:start -->
| Signal | retry | fatal | min_delay | reset_backoff | password_login | event | reason | error | log_level |
|---|---|---|---|---|---|---|---|---|---|
| close 4003 | no | yes | - | no | no | `auth_required` | `user-blocked` | `LoxoneUserBlockedError` | `info` |
| close 4006 | no | yes | - | no | no | `auth_required` | `user-disabled` | `LoxoneUserDisabledError` | `info` |
| LL 423 | no | yes | - | no | no | `auth_required` | `user-disabled` | `LoxoneUserDisabledError` | `info` |
| token-only refusal | no | yes | - | no | no | `auth_required` | `token-invalid` | `LoxoneTokenError` | `info` |
| close 4004/4005 | yes | no | 0 | yes | no | - | - | - | `info` |
| close 4007 | yes | no | 60 | no | no | `connection_changed` | `firmware-update` | - | `info` |
| close 4008 / LL 901 | yes | no | 0 | no | no | `slots_exhausted` | - | - | `info` |
| LL 420 | yes | no | 0 | no | no | - | - | - | `info` |
| LL 503 / out-of-service | yes | no | 0 | no | no | `out_of_service` | - | - | `info` |
| LL 477 | yes | no | 0 | no | yes | - | - | - | `info` |
| LL 401 (stored token) | yes | no | 0 | no | no | - | - | - | `debug` |
| LL 401 (password, below the window) | yes | no | 0 | no | no | - | - | - | `debug` |
| LL 401 (password, escalated) | no | yes | - | no | no | `auth_required` | `invalid-credentials` | `LoxoneInvalidCredentialsError` | `info` |
| close 1000/1001/1006/1011, network, watchdog | yes | no | 0 | no | no | - | - | - | `info` |
| close 1009 | yes | no | 0 | no | no | - | - | - | `info` |
| close 1012/1013 | yes | no | 0 | no | no | - | - | - | `info` |
| close (unlisted) | yes | no | 0 | no | no | `connection_changed` | `unknown-close-code` | - | `info` |
| defect in aioloxone | no | yes | - | no | no | - | - | - | `info` |
<!-- policy-table:end -->

Notes:

* **4003 / 4006 are never retried** — retrying extends a block. LL 423 on a
  token command is the same user fact as 4006 and carries no close code.
* **The 401 window** (the 2026-09-02 incident): a booting Miniserver answers
  401 for a while. A password-login rejection is retried quietly until at
  least **5 consecutive** rejections span at least **300 s**
  (`should_escalate_auth_failure`, `tuning.AUTH_ESCALATION_MIN_*`, LC-R.2d-2);
  any other ending, or a pass that reached `CONNECTED`, starts the count over.
  **The first pass under `run()` gets the same window** (owner ruling
  2026-11-11): its 401 is retried with back-off while the session stays
  `CONNECTING` (no `RECONNECTING`, no `AUTH_REQUIRED`), and `AuthRequired` is
  emitted only past the line. 4003, 4006 and LL 423 on the first pass stay
  immediate: the error carries out of `run()` and nothing is emitted.
* **The bare `connect()` gets the same line when the client holds a stored
  token** (owner ruling 2026-11-11, WP-A.7b). Below the line its 401 raises a
  retryable `LoxoneConnectionError` with `code=401` (the rejection is its
  `__cause__`); the rejection that crosses the line raises
  `LoxoneInvalidCredentialsError` once. Without a stored token the 401 is
  raised at once; 4003, 4006 and LL 423 are always immediate. Because a
  consumer such as Home Assistant builds a new client per setup attempt, the
  count lives in an `AuthFailureLedger` the consumer owns and hands to every
  client (see below).

### Keeping the 401 window across setup retries

```python
from aioloxone.transport import AuthFailureLedger, MiniserverClient

ledger = AuthFailureLedger()  # one per Miniserver, kept as long as the config entry lives

async def setup_attempt() -> MiniserverClient:
    client = MiniserverClient(session, host, user=user, password=password,
                              token=stored_token, auth_failures=ledger)
    try:
        await client.connect()        # 401 below the line -> LoxoneConnectionError(code=401)
    except LoxoneInvalidCredentialsError:
        raise ConfigEntryAuthFailed    # the line was crossed (5 failures and 300 s)
    except LoxoneConnectionError:
        raise ConfigEntryNotReady      # booting, unreachable, ... : retry setup later
    ...
```

`ledger.failures` and `ledger.first_failure` (a `monotonic()` reading of the
client's clock) say how far the run has come. A `connect()` that returns, or
fails for any other reason, empties it. Keep the ledger outside the per-setup
runtime data (that is discarded on every retry), and let every client that
shares it use the same clock. `run()` ignores it and keeps its own window.
* A library error the table does not name (a 403 on `getjwt`, an unsupported
  answer seen on a reconnect) is a fact about the server and is retried like
  a lost connection; only an exception that is no `LoxoneError` propagates.
* A refresh that fails for connection reasons keeps the token; after three in
  a row the pass ends `token-refresh-failed` — a connection-class ending
  (`RECONNECTING`), never `AUTH_REQUIRED`.

### Event sequences

| Scenario | Events (`subscribe_events`, states left out) |
|---|---|
| Miniserver reboot (close 1006/1011 or the out-of-service header, refused passes, then up) | `ConnectionChanged(RECONNECTING, close_code=…)`, `OutOfService` once if the header or a 503 was seen, then `ConnectionChanged(CONNECTED)`; 401s while it boots stay quiet inside the window |
| Firmware update (close 4007) | `ConnectionChanged(RECONNECTING, reason="firmware-update", close_code=4007)`; the first retry waits at least 60 s; then `ConnectionChanged(CONNECTED)` (and `StructureChanged` first if the update changed the structure) |
| User blocked (close 4003) | `ConnectionChanged(AUTH_REQUIRED, reason="user-blocked", close_code=4003)`, `AuthRequired("user-blocked")`; nothing reconnects; `run()` raises `LoxoneUserBlockedError` |
| User disabled (close 4006 / LL 423) | `ConnectionChanged(AUTH_REQUIRED, reason="user-disabled", close_code=4006 or None)`, `AuthRequired("user-disabled")`; the token is kept |
| Slots full (close 4008 / LL 901) | `ConnectionChanged(RECONNECTING, close_code=4008)`, `SlotsExhausted(code)` once per outage, back-off continues, `ConnectionChanged(CONNECTED)` when a slot frees |
| A user changed (close 4004/4005) | `ConnectionChanged(RECONNECTING, close_code=4004)`, a reconnect after ≤ 1 s with the stored token, `ConnectionChanged(CONNECTED)` |
| Wrong credentials (401 past the window) | `ConnectionChanged(RECONNECTING)` when the outage began, … quiet retries …, `ConnectionChanged(AUTH_REQUIRED, reason="invalid-credentials")`, `AuthRequired("invalid-credentials")` |

## Tokens

The library never stores a token. Every token the Miniserver issues or
refreshes is delivered once as `TokenChanged` (also during `connect()`); persist
`event.token` (it carries `client_uuid`). A reconnect reuses the session's
current token through `authwithtoken`; a token the auth machine finds dead
(477, or a second 401) is dropped locally. [P] The same pass attempts
one login if a password is configured. A token-only session raises
`LoxoneTokenError` instead. Only explicit `kill_token()` requests revocation.

## Structure changes

Each pass compares the version token with the applied structure's
`lastModified`. On a difference the order is fixed: download, apply, then
`StructureChanged(last_modified)` — a callback reading `client.structure` sees
the new one — and only then the states, so no state of a new control arrives
before the event. While the session is live, a change of the structure's
`globalStates.modifications` state runs the same check at once on the live
socket; tables that arrive meanwhile are held and delivered after the event, in
order. A Loxone Config deploy that pushes nothing is noticed at the next pass
(LC-F.12-4, LC-A.7-5). Nothing polls.

## Task layout

One session task runs the passes and, between them, the supervisor. Each pass
runs inline in that task and owns an `asyncio.TaskGroup`. Its children are
plain coroutine methods, not nested closures:

| Task | Does | Ends the pass with |
|---|---|---|
| receive loop | hands every websocket message to the framing decoder, routes replies, applies tables, delivers states and events | `LoxoneConnectionError` carrying `close_code` when the socket closes; `LoxoneProtocolError` when the stream desynchronises; `LoxoneOutOfServiceError` on identifier 5 |
| watchdog | ends the pass when **no frame at all** arrived for 90 s | `LoxoneTimeoutError` |
| keepalive | sends `keepalive` every 30 s; aiohttp's own ping is off (`heartbeat=None`), Loxone's keepalive is the one liveness channel (F#10) | `LoxoneConnectionError` when the send fails |
| token refresh | asks the auth machine at its computed refresh point | the machine's failure after three counted refresh failures |
| structure re-check | runs when the `modifications` state moves: version token, download on a change, apply, `StructureChanged`, then the held tables | any failure of those requests |

`close()` cancels the session task; the group cancels every child and the
socket is closed. `wait_ended()` returns the error that ended the current pass.
An exception that is not a library error is a defect: it propagates out of
`connect()`, `start_updates()` or `run()` instead of posing as a connection
failure, and a defect during supervision closes the session.

`ws_connect` arguments, and why (R7 §6): `protocols=("remotecontrol",)` [D v16
p. 8], `heartbeat=None` and `autoping=True` (no library ping, server pings
still answered), `compress=0`, `max_msg_size=5 MiB` (transport §6.5),
`ClientWSTimeout(ws_receive=None, ws_close=5 s)` (the watchdog owns the read
timeout), the handshake bounded by `OPEN_TIMEOUT`.

All tunables live in `aioloxone.transport.tuning`.

## Reply correlation

Replies route by the command word of their `control` echo (`dev/…` and
`jdev/…` both accepted; the library sends `jdev/`): `io` replies by
`io:<uuid>`, `ios` replies by `ios:<uuid>` (the hash segment is never part of
the key), everything else by the word. Two commands with one key resolve in
send order. The outer `enc`/`fenc` echo resolves the oldest outstanding
encrypted command; a bare-JSON or HTML reply resolves the oldest outstanding
command. A reply that addresses nothing is logged once at DEBUG and dropped —
never fatal.

## Commands and read-back

`command(Command(uuid, action, verify))` sends `jdev/sps/io/{uuid}/{action}`,
waits for the LL reply and raises `LoxoneCommandRejected` on a non-success
code. `Code 200` proves nothing — an unknown command answers `Code 200` with
`"0"` — so the only proof is the state stream:

| `verify` | `CommandResult.verified` |
|---|---|
| `None` | `None` |
| a matching update arrives within `verify.timeout` | `True` |
| a different value arrives first, or nothing arrives | `False` (debug-logged, never raised) |

A control marked `isSecured` is refused by `command()` before anything is
sent (`reason="secured-control"`); write it with
`secured_command(cmd, code)`, which runs one `getvisusalt` round-trip per
command and refuses an entry older than 30 s
(`LoxoneTimeoutError(reason="secured-queue-expiry")`). A locked or read-only
control is refused with `LoxoneLockedError` before sending.
`secured_details(uuid)` reads the stream credentials `fenc`-encrypted and
returns a mapping that is never logged.

## Device reads

`fetch_file(path)` GETs one finite device file — a
`camimage/{uuidAction}/{timestamp}` bell picture, an intercom still — and
returns `(body, content_type)` (transport §5.7). It is a plain-HTTP read, not
a websocket command: a fresh `jdev/sys/getkey` challenge, then the file at
`{path}?autht={tokenHash}&user={user}`, the HMAC computed with the algorithm
the token was minted under (`TokenData.hash_alg`). A body over
`MAX_FETCH_BYTES` is refused **before it is read** — the declared
`Content-Length` first, then the bound enforced on the running total as the
pieces accumulate to EOF — with `LoxoneProtocolError(reason="oversize-body")`.
The URL carries the credential, so neither the URL nor the raw path is ever
logged and no error carries it as a cause: each failed read writes one DEBUG
line (§9.1) with the route word, the refusal word and the byte count, and
each is raised `from None`. Whether
every generation serves these non-`/jdev` routes with the token form is
unobserved (**LC-F.12-5**); the auth construction lives behind the single
helper `file_fetch_url`, the flip point when hardware says otherwise.

`sys_info()` returns the raw `/jdev/sys/info` text — no parsing, no size cap,
no BOM stripping, all of which belong to the structure/control layer — and
nothing in the library polls it (contract: `sys_info()`). It rides the same
carrier as the file family — a plain `jdev/sys/getkey`, then the route on the
token form — the owner decision of 2026-11-20, chosen in the one helper
`sys_info_url` and pinned by **LC-L.1-1**. A 401 on either read maps through
§3.6 to `LoxoneInvalidCredentialsError` — it says the *read* was refused, and
is not by itself a reauth trigger (open owner question, `WP-L.1` report).

## Remote Connect

Pass `remote_serial=` to dial through Loxone's cloud. [P] Omit
`expected_serial` and use the default verification or a TLS context.
Combining `remote_serial` with `expected_serial` or `ssl=False` raises
`url-choice` before resolution. The target is resolved
before opening the websocket. The client tries Remote Connect's
`getip` JSON first, then its 307 form, then CloudDNS. A TLS target at a bare
IP is rebuilt as `{ip-with-dashes}.{serial}.dyndns.loxonecloud.com` (or the
adopted `DataCenter` domain) so the certificate matches. `client.target` is
the resolved `(host, port, serial, cloud_domain)` record — build any other URL
to the same device from it, never from your own host string.

[P] A probe or public-key redirect must keep the scheme, host and effective
port on every hop. This also applies after cloud resolution. Use
`remote_serial` for cloud resolution instead of a direct relay address.
An HTTPS cloud lookup cannot lead to a plain device request. Websocket
upgrades and signed reads never follow redirects. An unsafe bootstrap
redirect or a websocket redirect raises `url-choice` before another request.

## Errors

| Signal | Raised |
|---|---|
| HTTP 401 / 403 / 423 / 429 / 477 | `LoxoneInvalidCredentialsError` / `LoxoneAuthError` / `LoxoneUserDisabledError` / `LoxoneAuthError` / `LoxoneTokenError` |
| HTTP 500 / 503 / 901 | `LoxoneConnectionError` / `LoxoneOutOfServiceError` / `LoxoneSlotsExhaustedError` |
| refused, DNS, reset / timeout | `LoxoneConnectionError` / `LoxoneTimeoutError` (after three tries, 1 s and 2 s apart) |
| HTML 404 page | `LoxoneUnsupportedError(reason="route-unknown")` |
| device file over `MAX_FETCH_BYTES` | `LoxoneProtocolError(reason="oversize-body")`, refused before the body is read |
| firmware below 10.2 | `LoxoneUnsupportedError(reason="firmware-below-floor")`, before the socket opens |
| bad address or contradiction | `LoxoneConnectionError` with `reason` `url-scheme`, `url-host`, `url-choice`, `serial-mismatch`, `probe-reply-unparsable`, `remote-status-<n>`, `remote-port-closed` or `tls-target-no-serial` |
| close 4003 / 4006 | `LoxoneUserBlockedError` / `LoxoneUserDisabledError` (on a later pass: the policy table above) |

The same table is `aioloxone.transport.http.HTTP_STATUS_ERRORS`.

## Failures inside the pass

* An answer to `data/LoxAPP3.json` that is not the structure the version token
  announced — an LL refusal, text that does not parse, a document whose
  `lastModified` differs — fails the pass with `LoxoneConnectionError`; nothing
  is applied and nothing is stored. A stored document that does not match is
  downloaded again.
* A pass that ends while `start_updates()` waits for the initial tables raises
  that pass's own error at once (a 4003 close stays `LoxoneUserBlockedError`),
  never a window timeout. The window is measured on the session's clock, the
  same one that times the tables' arrival.
* While a structure download is outstanding on the live socket, an LL reply
  that answers an outstanding command goes to that command; any other text
  answers the file request.
* `close()` during the HTTP phase stops it: nothing is requested after it.
* A TLS certificate or handshake failure is not retried by the bootstrap budget.
* The token refresh starts only after the structure is loaded, so no refresh
  reply can be taken for the file.
* Credential-bearing text states (the structure's credential-state rule,
  `StructureIndex.redact_value`) are redacted before they enter the state cache
  and before any subscriber sees them.
