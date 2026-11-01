# WP-A.6: Transport on an injected aiohttp session, bootstrap, Remote Connect v17

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.6-transport-and-bootstrap` off `main` |
| Depends on | WP-A.5 (merged); uses A.2–A.4 |
| Runs in parallel with | WP-A.8 … A.12 (file-disjoint); not with WP-A.7 |
| Size | M (≈ 2 days) |
| Owner | hardware, after merge and non-blocking: LC-A.6-1 needs a Miniserver reachable through Remote Connect (the owner's Gen 1 cannot; a Gen 2 volunteer) |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.6 -b wp/A.6-transport-and-bootstrap main
cd ~/github/wt/aioloxone-A.6
```

Read first: `AGENTS.md`, `.agents/skills/loxone-protocol/SKILL.md`,
`.agents/skills/aioloxone-lib/SKILL.md`, `docs/contract.md`,
`docs/protocol/auth.md`, `docs/testing/fake-miniserver.md`, and

- `docs/rework/research/07-platinum-gap-audit.md` §6 (the `websockets` → aiohttp table: every row), §2.2 `action-exceptions`, §2.4 `inject-websession`
- `docs/rework/research/04-loxone-protocol-and-features.md` §2.1 (transports, TLS, port 443 may be plain HTTP), §2.3 (external access), §2.4 (bootstrap order), §2.6 (secured details), §2.8 (LL algebra), §5 M7, M9
- `docs/rework/research/02-ha-best-practices.md` §2.1, §2.10 (no blocking `SSLContext` creation in the loop)
- `docs/rework/research/01-current-state-audit.md` §2.1 (nested closures in `start_listening`), §3.1 row "Bootstrap discipline"

## Goal

`MiniserverClient`, the asyncio implementation of
`contract.MiniserverSession` for **one connection pass** (the reconnect loop
is A.7):

1. All HTTP and the websocket go through an **injected**
   `aiohttp.ClientSession`; the library never creates a session or an
   `SSLContext` itself (the caller passes `ssl=` as `False`, `None` or a
   context built outside the loop).
2. Bootstrap in the documented order, with the fork's discipline: three
   GET tries with backoff, the structure parsed off the hot path, the
   websocket opened only on request (the integration opens it once its
   platforms are ready, fork #527).
3. A receive loop feeding A.3's `FrameDecoder`, a send path through A.4's
   builders and encryption, request/reply correlation with timeouts,
   keepalive every 30 s and a 90 s read watchdog, all as separate tasks in
   an `asyncio.TaskGroup` (no nested closures).
4. `command()` awaits the Miniserver's LL reply and returns a
   `CommandResult`; with `verify` it waits for the expected state change
   and reports `verified` (R4 M9). Failures raise contract errors; nothing is
   fire-and-forget.
5. Remote Connect v17 resolution (`connect.loxonecloud.com`) with the old
   CloudDNS as fallback, resolved **before** the websocket (it does not
   follow redirects).

## Inputs

### Specification sources (clean room — WP-R §3)

R.1 rewrites this section: an **implementation run reads specifications, not
the reference project**. Read, in order:

- `docs/spec/<this package>.md` and `docs/spec/vectors/*.json` — behaviour,
  states, wire effects and language-neutral test vectors, written by the R.2
  spec team. If the spec for this package does not exist yet, report
  `BLOCKED: docs/spec/<this package>.md missing (R.2)` and stop: the fallback
  this prompt used to offer — reading the reference implementation — is exactly
  what WP-R removes.
- `docs/contract.md`, `schema/`, `src/aioloxone/contract.py` — the A.2 session
  contract.
- `docs/protocol/` and `docs/controls/` — in-repo protocol and control notes.
- `docs/rework/research/` — the in-repo research copies (R.2 strips their
  reference file:line citations so they can be allow-listed whole).
- Loxone documents in `~/Library/Caches/pyloxone/` (cite file and page, as the
  corpus does), `LIVE-CHECKS.md` results (a result is a fact), and
  `loxone/lxcommunicator` as a behaviour reference — read, cite `[X]`, never
  transcribe.

The map below names files in the reference project. It is for the **R.2 spec
team**, who may read everything and turn it into prose in `docs/spec/`. An
implementation run must not open, grep, `git show` or `git log -p` it, nor
anything else under the reference checkout, `legacy/` or an installed
`pyloxone*` package: the guard deny rules and `scripts/provenance/run_gate.sh`
make that a failed run, not a judgement call.

make that a failed run, not a judgement call.

Where a section below cites a reference file, line or test, that citation
is provenance for R.2 to restate as behaviour in `docs/spec/`: implement
the rule, never the citation.
#### Reference implementation map (spec team only)

Paths relative to `/Users/alexandergeeraerts/github/PyLoxone/`. Port
behaviour; the structure changes completely.

- `custom_components/loxone/pyloxone_api/loxone_http_client.py` (264
  lines): `_basic_auth_header` `:24`, `LoxoneAsyncHttpClient.get` `:85-167`
  (error → exception mapping, the comment at `:118` about unreachable
  handlers), `_handle_error` `:185+`. Today it creates its own session when
  none is passed (`:69`); the new one never does.
- `custom_components/loxone/pyloxone_api/connection.py`:
  - `parse_loxone_url` / `build_loxone_url` `:231-266` (the Cloud-DNS
    redirect keeps the scheme, API-11, F#11)
  - `build_websocket_options` `:268-300` (ping disabled, close timeout,
    max size `MAX_WEBSOCKET_MESSAGE_SIZE` = 5 MiB in `const.py`):
    translate per R7 §6 to `ws_connect(heartbeat=None, autoping=True,
    max_msg_size=5 * 1024 * 1024, compress=0, timeout=ClientWSTimeout(...))`
  - `_websocket_ssl_context` `:553` (replaced by the caller-supplied `ssl`)
  - `_send_text_command` `:693-747`, `_get_with_retry` `:970-999`
  - `start_listening` `:1206-1486` (nested `keep_alive` `:1239-1262`,
    `check_refresh_token`, `reconnect_task`), `_process_message`
    `:1487-1553`, `_do_start_listening` `:1554-1725`
  - `open` `:1726-1933` (bootstrap, `connect_websocket=False` path),
    `_connect_websocket` `:1934-1983`, `close` `:1984-2048`
  - `send_websocket_command` `:2058-2085`, `send_secured_websocket_command`
    `:2086-2117` (and the deprecated alias `:2118`, which is **not** ported)
- `custom_components/loxone/pyloxone_api/const.py`: `CONNECT_TRIES`,
  `CONNECT_RETRY_BASE_DELAY`, `KEEP_ALIVE_PERIOD` (30), `WEBSOCKET_READ_TIMEOUT`
  (90), `TIMEOUT`, `LOXAPPPATH`, `CMD_GET_API_KEY`, `CMD_GET_PUBLIC_KEY`.
- `custom_components/loxone/coordinator.py:196-244` (`_async_setup`: the
  structure parsed in the executor; ws opened later).
- Tests to mine: `tests/test_cov_http_client.py` (432),
  `tests/test_tls_configuration.py` (118), `tests/test_connection_lifecycle.py`
  (543), `tests/test_send_thread_safety.py`, the URL table in
  `tests/test_connection_unit.py`.

### Research

- R4 §2.4: `GET /jdev/cfg/apiKey` first (reachability, firmware version,
  `httpsStatus`; `msInfo` has no firmware field on 17 [O]); public key;
  websocket; key exchange; auth; `LoxAPPversion3` vs cached `lastModified`;
  `enablebinstatusupdate`; keepalive.
- R4 §2.1: never infer TLS from port 443 (Gen 1 serves plain HTTP there [O]);
  TLS hostnames are `{ip-with-dashes}.{snr}.dyndns.loxonecloud.com`.
- R4 §2.3: Remote Connect ≥ 17 `connect.loxonecloud.com/{snr}` → 307,
  `/getip?snr=` → `{"url": …}`; CloudDNS
  `dns.loxonecloud.com/?getip&snr={snr}&json=true` deprecated in 2026,
  supported "at least until end of 2026" [D]. The fork has no explicit
  cloud resolver; it only follows the HTTP redirect.
- R4 §2.6: `jdev/sps/io/{uuid}/securedDetails` must be requested encrypted.

### Code from earlier WPs

A.2 contract and errors; A.3 framing/ll/tables; A.4 crypto, commands,
`AuthMachine`, `SecuredCommandQueue`; A.5 `FakeMiniserver` and the pytest
plugin.

## Deliverables

- `src/aioloxone/transport/http.py`: `HttpApi(session, base_url, user,
  password, ssl)` with `get_json(path)`, `get_text(path)`, retries
  (`CONNECT_TRIES`, exponential base 1 s), mapping: 401 →
  `LoxoneInvalidCredentialsError`, 403/423 → `LoxoneAuthError` subclasses,
  503 → `LoxoneOutOfServiceError`, 901 → `LoxoneSlotsExhaustedError`, HTML
  404 → `LoxoneUnsupportedError`, connector/timeout →
  `LoxoneConnectionError`. `probe_api_key()` returning a typed `ApiKeyInfo`
  (`serial`, `version`, `https_status`, `local`, `is_in_trust`) — the DHCP
  flow (B.4) uses this. `get_public_key()`, `get_structure(cached:
  StructureCache | None)` that checks `LoxAPPversion3` and only downloads
  on change, returning raw bytes plus `last_modified` (parsing is A.8).
- `src/aioloxone/transport/cloud.py`: `resolve_remote(session, serial) ->
  str` (v17 `getip` JSON first, then the 307 form, then CloudDNS JSON;
  errors per R4 §2.3 codes), `dyndns_hostname(ip, serial)`, and
  `parse_url`/`build_url` ported with the scheme-keeping rule.
- `src/aioloxone/transport/websocket.py`: `WebsocketChannel` wrapping
  `session.ws_connect(...)` with the R7 §6 settings; receive loop
  (`async for msg in ws`, TEXT/BINARY/CLOSE/CLOSED/ERROR, `ws.close_code`
  surfaced to the caller), `send_text`, one in-flight correlation table
  keyed by the LL `control` echo (`dev/...` vs `jdev/...` normalised),
  `request(cmd, timeout) -> LLResponse`, keepalive task, watchdog task
  (90 s without any frame → close with a `LoxoneTimeoutError` reason).
- `src/aioloxone/transport/session.py`: `MiniserverClient(session, host,
  port, user, password, *, ssl, token: TokenData | None, use_tls: bool |
  None, remote_serial: str | None)` implementing the contract for one
  pass: `async bootstrap()` (HTTP only; returns structure bytes and
  `ApiKeyInfo`), `async connect()` (websocket + key exchange + auth via
  `AuthMachine` + `enablebinstatusupdate`; `ConnectionChanged(CONNECTED)`
  only after the initial tables arrived), `subscribe`, `subscribe_events`,
  `snapshot()` (values flagged `confirmed=True` only when received from
  the Miniserver), `command()`, `secured_command()` (through
  `SecuredCommandQueue`, 30 s expiry), `secured_details(uuid)`
  (encrypted request, returns a mapping; never logged), `close()` (does
  **not** kill the token; `kill_token()` is a separate explicit call),
  `stats`. Callbacks are wrapped so an exception is logged once per
  subscriber and never breaks the loop.
- Read-back verification: `Command.verify` with `state_uuid`, an expected
  predicate and a timeout (default 3 s) → `CommandResult.verified` True if
  a matching update arrives, False if a different value arrives or none
  arrives within the timeout, None if no `verify` given. Debug-log a
  mismatch; never raise for it.
- Tests in `tests/transport/` against `FakeMiniserver` (no mocks of
  aiohttp): bootstrap order (assert the fake's request log), retry then
  success, each HTTP error mapping, TLS decision from `httpsStatus` and the
  explicit `use_tls` override, port 443 plain HTTP, structure cache hit
  skips the download, key exchange + login + initial tables, token reuse
  path, keepalive sent every 30 s (loop time advanced, not real sleeping),
  watchdog on a stalled fake, command reply correlation with two
  concurrent commands, `Code 200`/`"0"` unknown command with `verify` →
  `verified False`, `echo` rule → `verified True`, secured command OK /
  wrong code / expired, `secured_details`, close leaves no tasks, Remote
  Connect resolution against a small local aiohttp app standing in for
  `connect.loxonecloud.com` (no real network).

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Bootstrap order apiKey → key → ws → keyexchange → auth → LoxAPPversion3 → enablebinstatusupdate | D | R4 §2.4 | `MiniserverClient.connect` | – |
| Firmware version from `cfg/apiKey`, not `msInfo` (fw 17) | O | R4 §2.4 | `probe_api_key` | – |
| TLS from `httpsStatus` (1 available, 2 expired), never from port | D/O | R4 §2.1 | `decide_tls` | – |
| Library ping off; Loxone keepalive 30 s + 90 s watchdog is the liveness signal | O | F#10, fork `connection.py:268-300`, `const.py` | `WebsocketChannel` | F#10 (ported; re-observe once on aiohttp: LC-A.6-2, read-only 24 h run on the house with A.15 CLI, count 1011 closes) |
| Websocket does not follow redirects | D | R4 §2.3 | `resolve_remote` | – |
| Remote Connect v17 response shape | D | R4 §2.3 | `resolve_remote` | LC-A.6-1 (volunteer with Remote Connect: resolve and connect) |
| Cloud redirect keeps the scheme | O | F#11, fork `connection.py:231-252` | `parse_url` | F#11 (ported) |
| `Code 200` never proves a write | O | R4 §2.8 | `CommandResult.verified` | – |
| `securedDetails` must be requested encrypted | D | R4 §2.6 | `secured_details` | covered by B.22's LC |

## Tests

As listed under Deliverables. Plus:

- **Non-vacuity proof:** (1) create a private `ClientSession` inside the
  library (a test asserts the injected session's connector saw every
  request), (2) emit `CONNECTED` before the initial tables, (3) treat `Code
  200` as verified, (4) send an expired secured command, (5) let a
  subscriber exception kill the receive loop; each must fail named tests.
  Record in the commit bodies.

## Documentation

- `docs/transport.md`: session injection rules for consumers (HA:
  `async_get_clientsession(hass, verify_ssl=…)`), the task layout, the
  verify semantics, Remote Connect resolution.
- `CHANGELOG.md` `## Unreleased`; `LIVE-CHECKS.md`: LC-A.6-1, LC-A.6-2;
  F#11 ported.

## Out of scope

Reconnect, backoff and the close-code policy (A.7), structure parsing
(A.8), the CLI (A.15), Audioserver (A.14), statistics (A.13).

## Rules
- **Clean room (WP-R §3).** Implement from `docs/spec/`, `docs/contract.md` and
  `schema/`, `docs/protocol/` and `docs/controls/`, the in-repo
  `docs/rework/research/` copies, the Loxone PDFs with page numbers and
  `LIVE-CHECKS.md`. Do not open, grep, `git show` or `git log -p` the reference
  checkout (`~/github/PyLoxone`, `~/github/wt/*PyLoxone*`), `legacy/`, or an
  installed `pyloxone*` package: the reference map above is R.2 input. A missing
  spec is a `BLOCKED` report, not a licence to read code.
- **Improve, don't re-port (WP-R §5).** Read §5 before you design: §5.1 lists
  inherited defects you must not reproduce, §5.2 keeps API changes additive and
  gated, §5.3 single source of truth, §5.4 tests that prove more, §5.5 design
  and performance, §5.6 what "better" does not mean. Name in your report which
  §5 item each deliberate improvement answers.

- Never create an `aiohttp.ClientSession` or an `SSLContext` in library
  code (tests may). No blocking calls in the loop.
- Every task is created inside the `TaskGroup` and cancelled on `close()`.
- Secrets never appear in logs; use `command_for_log`.
- Do not push, tag, publish, open PRs or issues. Do not contact the live
  Miniserver, Loxone's cloud services or Home Assistant; no
  `mcp__loxone__*` tools.
- Conventional commits (`feat(transport): …`), bodies citing fork lines
  and R7 §6 rows; no AI attribution trailers
  (`AGENTS.md` rule 11).
  No `Signed-off-by`.

## Verification

```
cd ~/github/wt/aioloxone-A.6
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
```

## Report

README §4.8, plus: the `ws_connect` arguments used and why, the
correlation rule for replies (and any reply the fake sends that it cannot
correlate), and the HTTP error mapping table as implemented.
