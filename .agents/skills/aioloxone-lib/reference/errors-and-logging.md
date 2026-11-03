# Errors, logging and redaction

## Exception hierarchy

| Exception | Raised when | Integration maps it to |
|---|---|---|
| `LoxoneError` | base class; never raised directly | — |
| `LoxoneConnectionError` | unreachable, timeout, TLS failure, close codes that allow retry, 503/out-of-service, 901/4008 | `ConfigEntryNotReady` in setup; `cannot_connect` in flows; translated `HomeAssistantError` in actions |
| `LoxoneAuthError` | wrong credentials (401 after a real challenge), 477, close 4003/4006, user unknown | `ConfigEntryAuthFailed` (starts reauth); `invalid_auth` in flows |
| `LoxoneCommandError` | non-200 LL code, timeout or disconnect while awaiting a reply, read-only or locked control, wrong visualisation password (`Code 500` on `ios`) | translated `HomeAssistantError` in actions; `ServiceValidationError` for locked/read-only |
| `LoxoneUnsupportedError` | firmware too old, control/command not available | repair issue or `ServiceValidationError` |

Rules:
- Wrap transport exceptions (`aiohttp.ClientError`, `WSServerHandshakeError`, `TimeoutError`,
  `OSError`) at the boundary with `raise LoxoneConnectionError(...) from err`.
- Programming errors (`TypeError`, `KeyError` in our code) propagate; the supervisor retries
  only the explicit retryable set of `docs/spec/transport.md` §7.2 — a catch-all retry loop
  hides bugs [P].
- Exception messages contain no secrets and no host or serial.
- Keep `try` blocks to the statement that can raise; no bare `except`; `except Exception`
  only at the supervisor's crash boundary, logged once.

## Logging

- `_LOGGER = logging.getLogger(__name__)` per module; the top logger is `aioloxone`.
- `%`-style arguments, never f-strings in log calls (ruff `G004`).
- Hot paths (frames, state updates) log at DEBUG only, behind
  `if _LOGGER.isEnabledFor(logging.DEBUG):` when formatting is expensive.
- Connection loss: one INFO line per outage and one on recovery, not per retry.
- No log-and-raise: either log or raise.
- Every command or reply that reaches a log goes through `redaction.command_for_log()` /
  `redaction.redact_reply()` first.

## Redaction (`src/aioloxone/redaction.py`)

One rule set used by logs, `__repr__`, the CLI, diagnostics helpers and the fixture recorder:

- Command paths: hash and token segments of `authwithtoken`, `getjwt`, `gettoken`,
  `refreshjwt`, `checktoken`, `killtoken`, `jdev/sps/ios`, `checkuservisupwd`,
  `keyexchange`, `jdev/sys/enc`/`fenc` payloads.
- Reply payloads of `getkey`, `getkey2`, `getjwt`, `refreshjwt`, `getvisusalt`: never logged
  and never forwarded to callbacks.
- State values of NFC Code Touch `lastcode`, `lasttag`, `events` (state uuids resolved once
  from the structure file).
- Structure fields: `serialNr`, `msName`, `projectName`, `localUrl`, `remoteUrl`,
  `hostname`, location, user names; `securedDetails` contents.

Each rule has a test that feeds a known secret through the path and asserts it is absent
from the output (logs via `caplog`, `repr()`, callback payloads).
