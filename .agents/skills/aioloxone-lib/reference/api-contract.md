# Public API and session contract

This is the contract between aioloxone and its consumers (first of all the Home Assistant
integration). Changing it is a MAJOR version unless it only adds.

## Construction

```python
client = LoxoneClient(
    session,                 # aiohttp.ClientSession, owned and closed by the caller
    host="…", port=80,
    username="…", password="…",
    ssl=ssl_context_or_False,  # built by the caller outside the event loop, or False
    token_store=callback,    # async (TokenData | None) -> None, persists token, hash alg, validUntil
    token=stored_token_data, # optional, from a previous run
)
```

- The library never creates an `aiohttp.ClientSession`, `TCPConnector` or `SSLContext`.
  Building an `SSLContext` blocks the loop; the caller (Home Assistant:
  `homeassistant.util.ssl.get_default_context()` / `client_context_no_verify()`) passes it in.
- Credentials are kept in the client only; `__repr__` of the client and of `TokenData` shows
  no secret.
- The token is persisted through `token_store` on every change. It is never killed on close or
  reload; `async kill_token()` is a separate call for entry removal.

## Lifecycle

| Call | Behaviour |
|---|---|
| `await client.connect()` | apiKey probe, key exchange, auth, structure (cached by `lastModified`), `enablebinstatusupdate`. Raises `LoxoneAuthError` / `LoxoneConnectionError`; nothing keeps running after a raise |
| `client.start()` / `await client.run()` | supervisor: keeps the session alive, reconnects with backoff, re-syncs state, refreshes the token |
| `await client.close()` | idempotent; sets a latch checked during backoff; cancels every owned task |
| `client.structure` | typed `Structure` (msInfo, rooms, cats, controls as `Control[T]`) |

## Push API

```python
unsub = client.subscribe(uuid, callback)          # callback(uuid, value) on every state change
unsub = client.subscribe_connection(callback)      # callback(ConnectionState)
unsub = client.subscribe_structure_changed(callback)  # callback(old, new) after a reload
```

- Callbacks may be sync or `async def`; the library checks with
  `inspect.iscoroutinefunction` and never awaits a sync callback — awaiting one
  floods the log and does not run it ([P], `docs/contract.md` §Callback rule).
- Callbacks run in the event loop; they must not block. Exceptions in a callback are logged
  (redacted) and do not kill the session.
- Credential states (NFC `lastcode`, `lasttag`, `events`) and auth replies are never
  delivered to callbacks.
- Text, daytimer and weather tables arrive as typed values, not raw bytes.

## Commands

- Typed command methods per control (`await light.set_brightness(…)`, `await alarm.arm(home=True)`)
  build strings through `protocol/` builders; there is no public "send any string" except
  `await client.send_raw(uuid, command)`, documented as unverified territory.
- Each command awaits the Miniserver's LL reply and raises `LoxoneCommandError` on a non-200
  code, timeout or disconnect. A `Code 200` reply returns `CommandResult(confirmed=False)`;
  confirmation comes from the state stream (`await result.wait_for_state(predicate, timeout)`
  where the control supports it).
- Secured commands take the visualisation password per call; they are queued as parameters
  and dropped after 30 s, so a gate never opens late.
- A control whose `restrictions` read-only bit is set, or that is `jLocked`, raises
  `LoxoneCommandError` with a reason before sending.

## aiohttp websocket settings

```python
session.ws_connect(url, protocols=("remotecontrol",), heartbeat=None, autoping=True,
                   compress=0, max_msg_size=<one named library constant: the 5 MiB bound
                   of docs/spec/transport.md §6.5>, ssl=<caller value>,
                   timeout=aiohttp.ClientWSTimeout(ws_receive=None, ws_close=…))
```

The Loxone keepalive (30 s) plus the 90 s read watchdog is the liveness signal;
transport pings are off (`docs/spec/transport.md` §6.2).

## Versioning

SemVer. Additive API: MINOR. Removed or renamed public names, changed callback signatures,
changed exception types: MAJOR. The integration pins `aioloxone==x.y.z` exactly.
