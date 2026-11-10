# The transport: one connection pass (`aioloxone.transport`)

`MiniserverClient` is the asyncio implementation of
`aioloxone.contract.MiniserverSession` for **one connection pass**: probe,
key exchange, authentication, structure, push stream, commands. Reconnection,
back-off and the close-code policy are the supervisor's (WP-A.7). The
behaviour is specified in `docs/spec/transport.md`; this page is the
consumer's view of it.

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
* `close()` is idempotent and latching, ends with
  `ConnectionChanged(CLOSED)`, and never kills the token. `kill_token()` is
  the separate, explicit call for an entry that is being removed — **call it
  before `close()`**: it needs the open pass to reach the device, and after
  `close()` it only discards the local copy (the server-side entry then ages
  out). Home Assistant's remove-entry hook runs after unload, so the
  integration kills the token in its unload path when the entry is being
  removed, or opens a short pass for it.

## Task layout

The websocket phase runs in one pass task that owns an `asyncio.TaskGroup`.
Its children are plain coroutine methods, not nested closures:

| Task | Does | Ends the pass with |
|---|---|---|
| receive loop | hands every websocket message to the framing decoder, routes replies, applies tables, delivers states and events | `LoxoneConnectionError` carrying `close_code` when the socket closes; `LoxoneProtocolError` when the stream desynchronises; `LoxoneOutOfServiceError` on identifier 5 |
| watchdog | ends the pass when **no frame at all** arrived for 90 s | `LoxoneTimeoutError` |
| keepalive | sends `keepalive` every 30 s; aiohttp's own ping is off (`heartbeat=None`), Loxone's keepalive is the one liveness channel (F#10) | `LoxoneConnectionError` when the send fails |
| token refresh | asks the auth machine at its computed refresh point | the machine's failure after three counted refresh failures |

`close()` cancels the pass task; the group cancels every child and the socket
is closed. `wait_ended()` returns the error that ended the pass — the
supervisor's input. An exception that is not a library error is a defect and
propagates out of `wait_ended()` (and out of `connect()`) instead of posing as
a connection failure.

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

## Remote Connect

Pass `remote_serial=` to dial through Loxone's cloud. The target is resolved
before the websocket (which follows no redirects): Remote Connect's
`getip` JSON first, then its 307 form, then CloudDNS. A TLS target at a bare
IP is rebuilt as `{ip-with-dashes}.{serial}.dyndns.loxonecloud.com` (or the
adopted `DataCenter` domain) so the certificate matches. `client.target` is
the resolved `(host, port, serial, cloud_domain)` record — build any other URL
to the same device from it, never from your own host string.

A probe that the device redirects is adopted verbatim (scheme, host and port
of the final URL); the websocket then dials the scheme of the adopted target
(F#11).

## Errors

| Signal | Raised |
|---|---|
| HTTP 401 / 403 / 423 / 429 / 477 | `LoxoneInvalidCredentialsError` / `LoxoneAuthError` / `LoxoneUserDisabledError` / `LoxoneAuthError` / `LoxoneTokenError` |
| HTTP 500 / 503 / 901 | `LoxoneConnectionError` / `LoxoneOutOfServiceError` / `LoxoneSlotsExhaustedError` |
| refused, DNS, reset / timeout | `LoxoneConnectionError` / `LoxoneTimeoutError` (after three tries, 1 s and 2 s apart) |
| HTML 404 page | `LoxoneUnsupportedError(reason="route-unknown")` |
| firmware below 10.2 | `LoxoneUnsupportedError(reason="firmware-below-floor")`, before the socket opens |
| bad address or contradiction | `LoxoneConnectionError` with `reason` `url-scheme`, `url-host`, `url-choice`, `probe-reply-unparsable`, `remote-status-<n>`, `remote-port-closed` or `tls-target-no-serial` |
| close 4003 / 4006 | `LoxoneUserBlockedError` / `LoxoneUserDisabledError` |

The same table is `aioloxone.transport.http.HTTP_STATUS_ERRORS`.

## Failures inside the pass

* An answer to `data/LoxAPP3.json` that is not the structure the version token
  announced — an LL refusal, text that does not parse, a document whose
  `lastModified` differs — fails the pass with `LoxoneConnectionError`; nothing
  is applied and nothing is stored. A stored document that does not match is
  downloaded again.
* A pass that ends while `start_updates()` waits for the initial tables raises
  that pass's own error at once (a 4003 close stays `LoxoneUserBlockedError`),
  never a window timeout.
* `close()` during the HTTP phase stops it: nothing is requested after it.
* A TLS certificate or handshake failure is not retried by the bootstrap budget.
* The token refresh starts only after the structure is loaded, so no refresh
  reply can be taken for the file.
* Credential-bearing text states (the structure's credential-state rule,
  `StructureIndex.redact_value`) are redacted before they enter the state cache
  and before any subscriber sees them.
