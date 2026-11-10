# WP-A.6 — Transport on an injected aiohttp session, bootstrap, Remote Connect v17

Branch `wp/A.6-transport-and-bootstrap`, cut from `r3/integration` at
`6109845` (orchestrator override 1, 2026-11-08). Nothing pushed, merged or
tagged.

## 0. Verdict

| Item | Result |
|---|---|
| Prerequisites | met: R.3 lanes protocol, auth and contract merged on `r3/integration` (`docs/rework/reports/WP-R.3-{protocol,auth,contract}.md` present; review files live outside the repo this round, override 2); the testing lane deliberately not merged (override 2); A.5 merged (`WP-A.5.md`, `REVIEW-A.5.md`, `src/aioloxone/testing/*`) |
| Deliverables | all written: `src/aioloxone/transport/{tuning,cloud,http,rules,websocket,session}.py`, `__init__.py` exports, `tests/transport/` (221 tests), `docs/transport.md`, `LIVE-CHECKS.md` (LC-A.6-1..3, F#11 ported), `CHANGELOG.md` |
| **Code commits** | **BLOCKED by pre-existing red hooks** (§6): `mypy --strict` and `pytest (fast subset)` run repo-wide (`pass_filenames: false`) and fail on `r3/integration` itself (old `tests/controls` collection errors, `tests/testing` type errors). Staging only this package's files does not help — both hooks ignore the file list. Not bypassed (no `--no-verify`, no `SKIP`). The deliverables sit uncommitted in the worktree with three prepared commit messages (§2); only this report is committed |
| Tests | full suite, `--continue-on-collection-errors`: base **11 failed / 2645 passed / 18 errors**, branch **11 failed / 2866 passed / 18 errors** — +221 passed, **identical failure set** (0 new, 0 fixed) |
| Coverage | every transport module above 95 %: `cloud` 100, `http` 100, `tuning` 100, `__init__` 100, `rules` 98.96, `session` 97.08, `websocket` 97.04. `check_coverage.py` exits 1 on the same 9 `controls/*` modules as the base (wave-2 rebuild) |
| Provenance gate (blocking, lane-scoped, unsandboxed) | **exit 1 — 9 of 15 files flagged by the `prerewrite` shape scan; 0 similarity flags against the reference, 0 citations** (§7) |

## 1. What changed and why

The spec is the source (override 4); where the package prompt and
`docs/spec/transport.md` differ, the spec won and the difference is listed in
§5.1.

| File | Content |
|---|---|
| `transport/tuning.py` | every tunable of §6.4 in one module (keepalive 30 s, read timeout 90 s, open/close/command/file timeouts, the §3.3 triple, `INITIAL_TABLES_WINDOW`, 5 MiB frame bound, `MAX_FETCH_BYTES`, back-off constants for A.7) |
| `transport/cloud.py` | §2.1 `parse_url`/`build_base`, §2.2 `ws_url`, §2.4 `dyndns_hostname`, §2.5 `apply_redirect_target` (verbatim), §2.6 `tls_dial_target`, the three pure resolution readers and `resolve_remote` (getip JSON → 307 → CloudDNS) on the injected session |
| `transport/http.py` | §3.6 `HTTP_STATUS_ERRORS`/`http_error`, §2.7 `parse_probe` → `ApiKeyInfo` (serial hidden from `repr`), §2.3 `decide_tls`, firmware floor, `HttpApi` with the §3.3 bounded retries |
| `transport/websocket.py` | `WebsocketChannel` (`ws_connect` with the R7 §6 rows), receive/keepalive/watchdog loops, `ReplyRouter`, `Clock`/`SystemClock`, pure `keepalive_due`/`watchdog_expired` |
| `transport/rules.py` | `initial_tables_complete` (§3.5), `evaluate_predicate` (§5.2), `plan_dial` (§2.3/§2.5/§2.6), `tls_port_for_upgrade` ([I] LC-A.6-3), `fenc_value`/`fenc_reply` (auth §7.7, [I] LC-R.2a-1) |
| `transport/session.py` | `MiniserverClient`: `connect()`/`start_updates()`/`close()`/`kill_token()`/`wait_ended()`, `command`, `secured_command`, `secured_details`, subscriptions, `snapshot`, `stats`, `target`, `https_status`, `token_rights` |
| `tests/transport/` | vectors (76 cases), HTTP against a local app, Remote Connect against a local stand-in, router/rules, the session against the fake |
| `docs/transport.md` | consumer guide |

`ws_connect` arguments and why (R7 §6): `protocols=("remotecontrol",)` [D v16
p. 8 step 3]; `heartbeat=None` + `autoping=True` — no library ping, Loxone's
keepalive is the single liveness channel (§6.2, F#10), server pings still
answered; `autoclose=True`; `compress=0`; `max_msg_size=5 MiB` (§6.5);
`ClientWSTimeout(ws_receive=None, ws_close=5 s)` — the watchdog owns the read
timeout; the handshake bounded by `asyncio.timeout(OPEN_TIMEOUT)`; `ssl` is the
caller's value (`None` → aiohttp's default `True`).

Correlation rule (§4.2, auth §7.4a): `commands.correlation_key` of the reply's
`control` (`io:<uuid>`, `ios:<uuid>` without the hash, else the word; `dev/` and
`jdev/` alike); FIFO within one key; the outer `enc`/`fenc` echo resolves the
oldest outstanding **encrypted** command; bare JSON and HTML resolve the oldest
outstanding command (auth commands are serialised under one lock); anything else
is an unsolicited reply, logged at DEBUG by key, never fatal. A file request
(`data/LoxAPP3.json`) takes the next text body under identifier 0 **or** 1
(protocol §3.5, LC-F.8-1). Replies of the fake the router cannot correlate: the
pre-R.3 fake answers a `fenc` command with the cipher in `control`
(`jdev/sys/enc/<b64>`) — that echo correlates (word `enc`), but its value is not
the §7.7 cipher, so the stub replaces it (§4); with that stub every fake reply
correlates.

HTTP error map as implemented (`HTTP_STATUS_ERRORS`, also applied to an LL `Code`
inside a 200): 401 `LoxoneInvalidCredentialsError`, 403 `LoxoneAuthError`, 423
`LoxoneUserDisabledError`, 429 `LoxoneAuthError`, 477 `LoxoneTokenError`, 500
`LoxoneConnectionError`, 503 `LoxoneOutOfServiceError`, 901
`LoxoneSlotsExhaustedError`; unlisted status → `LoxoneConnectionError(code=…)`;
refused/DNS/reset → `LoxoneConnectionError`, timeout → `LoxoneTimeoutError`
(both after 3 tries, delays 1 s and 2 s; an answered status is never retried);
HTML 404 page → `LoxoneUnsupportedError`; firmware below 10.2 →
`LoxoneUnsupportedError("firmware-below-floor")` before the socket.

WP-R §5 items: single source (§5.3) — one tuning module, one probe parser, one
TLS decision, one predicate, one router; tests that prove more (§5.4) — vector
families pinned case by case, a test that every vector family has an owner,
clock-injected keepalive/watchdog/refresh/rotation (no wall-clock sleeps for
them); design (§5.5) — loops as plain coroutines in one TaskGroup, no nested
closures, defects propagate instead of posing as connection errors; §5.1
inherited defects not reproduced — no library-created session/context, TLS
never from the port, `Code 200` never verifies, one secured reply never drains
two entries (secured commands are serialised), no early websocket.

## 2. Commits

Committed: this report only (`docs(rework): WP-A.6 report`). Prepared but
**blocked** (§6), messages in the session scratchpad
(`…/scratchpad/commits/{1-rules-and-channel,2-session,3-docs}.txt`), each body
naming its files, spec sections, R7 §6 rows and non-vacuity proofs:

1. `feat(transport): add the pure pass rules, the HTTP phase and the websocket channel`
2. `feat(transport): add MiniserverClient for one connection pass`
3. `docs(transport): consumer guide, live checks LC-A.6-1..3 and the changelog`

## 3. Non-vacuity evidence

Each defect was written into the module by a script, the named test run, and the
file restored byte-identically (`restored: unchanged` each time).

| # | Defect reintroduced | Failing test |
|---|---|---|
| 1 | `HttpApi` opens a private `aiohttp.ClientSession` | `test_session.py::test_the_injected_session_carries_every_request` |
| 2 | `CONNECTED` emitted right after the ack, before the tables | `test_session.py::test_connected_only_after_the_initial_tables` |
| 3 | `verified = (code == 200)` | `test_session.py::test_code_200_zero_with_verify_is_not_verified` |
| 4 | secured entry released with its creation time (never expires) | `test_session.py::test_secured_command_expired` |
| 5 | subscriber exception re-raised | `test_session.py::test_a_raising_subscriber_never_stops_delivery` |
| 6 | watchdog never fires | `test_session.py::test_the_watchdog_ends_a_stalled_pass` |
| 7 | keepalive cadence 60 s | `test_session.py::test_keepalive_is_sent_every_30_seconds` |
| 8 | structure cache ignored | `test_session.py::test_a_cache_hit_skips_the_download` |
| 9 | file accepted under identifier 1 only | `test_session.py::test_the_text_file_may_arrive_under_identifier_0` |
| 10 | router LIFO within one key | `test_router_and_rules.py::test_two_commands_of_one_key_resolve_in_send_order` |
| 11 | answered 4xx retried | `test_http.py::test_each_answered_status_maps_once_and_is_never_retried[401-…]` |
| 12 | TLS inferred from port 443 | `test_router_and_rules.py::test_port_443_without_a_scheme_and_no_probe_signal_stays_plain` |
| 13 | `fenc` value not decrypted | `test_session.py::test_bootstrap_runs_in_the_documented_order` |
| 14 | `TokenChanged` withheld from subscribers | `test_session.py::test_the_token_path_reuses_a_stored_token` |

## 4. The test kit bridge (override 3)

`aioloxone.testing` is the pre-R.3 kit and its answers predate four spec rules
this transport needs. `tests/transport/conftest.py::SpecFake` is a test-local
subclass (nothing shipped edited, `src/aioloxone/testing` and `tests/testing`
untouched) that answers them as `docs/spec/testing.md` §2 states: the
`jdev/cfg/apiKey` pseudo-JSON of transport §2.7 (the kit sends `Version` and
`httpsStatus: "valid"`); the `fenc` reply **value** encrypted (auth §7.7; the kit
puts the cipher in `control`); `jdev/sys/getkey` minting a one-time key (the kit
answers `"0"`); `jdev/sps/LoxAPPversion3` and `data/LoxAPP3.json` on the
authenticated websocket, the file as header + text body under identifier 1 or 0.
Two test knobs ride along (`file_close_code`, `weak_password`). The stub overrides
private hooks of the kit; the R.3 testing lane should make all four public
behaviour and then delete the stub.

## 5. Decisions, deviations, and out-of-scope findings

### 5.1 Prompt vs spec (spec followed)

* Two-phase shape is §3.7's `connect()` → `start_updates()`, not the prompt's
  HTTP-only `bootstrap()` + `connect()`; `connect()` returns with the structure.
* The structure travels the authenticated websocket (§3.4), so `HttpApi` has no
  `get_structure`; `StructureStore` (`load`/`save`) is the cache.
* `HttpApi` takes no user/password: basic auth is not a client path (§3.4).
* No `use_tls` parameter: §2.3 gives "the user chose" one spelling (scheme or
  `ssl`). Remote Connect is the `remote_serial=` keyword.
* Reconnection, the close-code table, back-off and escalation stay A.7's; the
  pass reports its ending through `wait_ended()`.

### 5.2 Assumed decisions [P]

* `decide_tls` also refuses a plain scheme with a caller-built context as
  `url-choice` (§2.3 names only `https` + `ssl=False`).
* Secured commands are serialised (one `getvisusalt` round-trip at a time), so a
  failed salt request can never shift the FIFO under another caller (§5.3).
* An unparsable text reply is an unsolicited diagnostic, not a pass-ending
  protocol error (framer errors still end the pass).
* `TokenChanged` is delivered during `connect()` (see 5.3, item 3).
* Resolution raises the **last** step's error when all three steps fail.

### 5.3 Out-of-scope findings (not changed here)

1. **`commands.COMMAND_ENCRYPTION_FORM["loxappversion3"] = "enc"`** (and its
   "no command ever drops below its row") contradicts transport §3.4: "both
   requests are sent plain … sending it under enc/fenc is a builder defect". The
   transport sends it plain. Auth/transport spec owners to reconcile.
2. **`contract.Target.serial: int | None`** cannot carry the probe's `snr`
   (text). `target.serial` is left `None`; no conversion guessed. Contract lane
   (CG-G10-13).
3. **Contract interim rule 1 of CG-G10-1** ("no subscriber callback run" during
   `connect()`) vs transport §3.1/§8.1 (the caller already holds any new token
   before the version token). Built per the transport spec; ruling wanted.
4. **Reason words outside the §10 closed list**: `dyndns-host-form` (from the
   vectors) and `route` (the HTML-404 `LoxoneUnsupportedError`, §3.6 row 10 names
   no word). Spec list to absorb or rename.
5. Credential-bearing **text states** are delivered as the framer decoded them;
   contract guarantee 5 says they arrive redacted, and neither
   `messages.to_contract_events` nor the transport spec names the step. Owner of
   that redaction step to be named.
6. The live `modifications` re-check of §7.7 and `StructureChanged` are not in
   this package (A.7 / the next transport package).
7. `AGENTS.md`'s repository map lists `tests/{protocol,structure,controls,testing}`;
   `tests/transport/` is new. `AGENTS.md` is owner-only.
8. aiohttp retries an idempotent GET once by itself on a dropped connection, so
   a "refused" try can be two TCP attempts; the §3.3 budget counts our tries.

## 6. Commands run

| Command | Result |
|---|---|
| `uv sync --locked --all-extras` | ok |
| `uv run ruff check .` / `uv run ruff format --check .` | pass / 156 files formatted |
| `uv run mypy` | **fails on the base's own errors only** (`tests/controls/test_intercom.py`, `test_energy.py`, `tests/testing/test_auth_flow.py`, …); 0 errors in `src/aioloxone/transport` or `tests/transport` |
| `uv run pytest --continue-on-collection-errors` | 11 failed, 2866 passed, 18 errors — the same 29 ids as the base run (11 failed, 2645 passed, 18 errors): 14 `tests/controls` errors (wave 2), 11 `tests/testing` failures and 4 `test_secrets` errors (testing lane) |
| `uv run pytest tests/transport` | 221 passed |
| `uv run python scripts/check_coverage.py` | exit 1 on the same 9 `controls/*` modules as the base; transport ≥ 97.04 % |
| `uv run prek run --all-files` | every hook passes except `mypy --strict` and `pytest (fast subset)`, both red on the base |
| `git commit` (package files staged alone) | **refused by the `mypy` and `pytest-fast` hooks** (repo-wide, `pass_filenames: false`; first error `tests/controls/test_energy.py` collection) — not bypassed |
| `PROVENANCE_TARGETS='<the 15 files>' uv run --no-sync scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed` | exit 1 (§7) |

## 7. Provenance gate

Clean room: no read, grep or `git show` of `~/github/PyLoxone`, `legacy/`, an
installed `pyloxone*`, or any pre-R.3 body of a rebuilt module. Written from
`docs/spec/{transport,auth,protocol,testing,contract-pending}.md`,
`docs/spec/vectors/transport.json`, `docs/contract.md`/`contract.py`, the
research copies (R4, R7 §6) and the merged R.3 code's public interfaces.

Result: `scan similarity` 0 flagged, `scan citations` 0 hits, `scan prerewrite`
9 of 15 flagged — every window is generic structure, none is logic:

| File | Windows | What they are |
|---|---|---|
| `transport/__init__.py` | shape 1/2 | the `__all__` string list |
| `transport/tuning.py` | shape 3/24 | `__all__`, `NAME: Final[float] = …` constant lines |
| `transport/rules.py` | shape 4/148 | `__all__` |
| `transport/cloud.py` | exact 1/440, shape 6/432 | `__all__`, the `isinstance` ladder of `_flag`, a two-line helper |
| `transport/http.py` | shape 4/292 | the errors import block, a frozen dataclass's field block and `__repr__` |
| `tests/transport/conftest.py` | exact 8/400 | the **override signatures** of the pre-R.3 kit's own hooks (`_answer_command`, `_send_ll`) — the bridge stub must repeat them, and the kit is in the `prerewrite` corpus |
| `tests/transport/test_cloud.py` | shape 9/288 | `app.router.add_get(...)` lines |
| `tests/transport/test_http.py` | shape 6/307 | parametrize tables |
| `tests/transport/test_session_edges.py` | exact 1/564 | one `DaytimerEntry(...)` constructor call |

`session.py` (the bulk of the logic) and `websocket.py` pass. The allow-list is
owner-only (`scripts/provenance/`), so nothing was masked; the reviewer judges.

## 8. Owner steps (live checks — nothing contacted here)

* **LC-A.6-1** (volunteer with a Gen 2 on Remote Connect): resolve and connect
  with `remote_serial=`.
* **LC-A.6-2** (owner, read-only, 24 h): F#10 re-observed on the aiohttp
  channel; count pass endings by close code.
* **LC-A.6-3** (read-only): which port a no-choice TLS upgrade should dial.
* **F#11** (owner, only with the Loxone DNS service): connect through it.
* Commit the three prepared commits once the repo-wide hooks are green (wave-2
  controls merged, testing lane done) or under the owner's override.

## 9. Notes for dependent packages

* **A.7**: build the supervisor on `connect()` → `start_updates()` →
  `wait_ended()`; `wait_ended()` returns the ending `LoxoneError` (with
  `close_code`) or raises a defect. 4003/4006 already arrive as
  `LoxoneUserBlockedError`/`LoxoneUserDisabledError` via the auth machine. The
  updates latch, `_reset_pass_state()` and the per-session `AuthMachine` carry
  over passes; `ConnectionChanged` beyond `CONNECTED`/`CLOSED` is yours. The
  back-off constants are in `tuning`.
* **R.3 testing lane**: §4's four behaviours, then delete `SpecFake`.
* **B.x (integration)**: `client.probe` is the typed config-flow probe; persist
  `client.client_uuid` beside the token.

## Round 2 (2026-11-10) — answer to the review's CHANGES

Still uncommitted in the worktree (the owner commits under his override). A
fourth prepared message covers this round:
`…/scratchpad/commits/4-round2.txt` (`fix(transport): answer the WP-A.6 review: …`).
Messages 1-3 are unchanged; commit them first, then 4. Only this report is
committed on the branch.

### Fixes

| Review item | Change | Test (non-vacuity: reintroduced defect → failing test) |
|---|---|---|
| 1 MAJOR — a non-structure file answer became the structure | `_parse_matching`: the body is parsed off the loop and accepted only when its `lastModified` equals the version-token marker; saved and applied only after that; otherwise the pass fails with `LoxoneConnectionError`. A stored document that does not match is downloaded again | `test_session_failures.py::test_a_file_answer_that_is_not_the_structure_fails_the_pass[ll-refusal / json-not-a-structure / unparsable]`, `::test_a_corrupt_cached_document_is_downloaded_again` (dropping the marker check fails `[ll-refusal]`) |
| 2 MAJOR — `start_updates()` blind to the pass ending | `_finish_pass` wakes the table wait; `_raise_if_ended()` raises the pass's own error (4003 → `LoxoneUserBlockedError`) | `::test_a_4003_close_during_the_table_window_is_the_fatal_error` (< 1 s), `::test_close_during_the_table_window_returns_promptly` (not waking the wait fails the first) |
| 3 — `close()` during the HTTP phase | the HTTP phase runs inside the pass task, so `close()` cancels it; a non-library exception there propagates as a defect | `::test_close_during_the_http_phase_stops_the_pass` (only `/jdev/cfg/apiKey` is ever requested; shielding the phase fails it) |
| 4 — unguarded `set_exception` | `done()` guard | `::test_a_late_unreadable_reply_after_a_timeout_does_not_end_the_pass` (unguarded fails it) |
| 5 — `_pass_authenticated` guard unpinned (M3b) | pragma removed | `::test_the_pass_learns_authentication_only_from_the_machine` with a machine that never emits `Authenticated` (M3b now fails it) |
| 6 — TLS failures retried | `aiohttp.ClientSSLError` (covers `ClientConnectorCertificateError` and `ClientConnectorSSLError`) raises at once | `::test_a_tls_failure_is_not_retried` (catching another class fails it) |
| 7 — refresh vs structure download | the refresh loop starts after `_load_structure` | `::test_no_refresh_runs_while_the_file_is_outstanding` — 1 s token, file delayed 1.5 s, records every client send while the file request is outstanding (starting the loop early fails it) |
| 8 — `kill_token()` after `close()` | `docs/transport.md`: call `kill_token()` before `close()` (HA: in the unload path of a removed entry) | docs only |
| ruling — credential text states | `_redacted_text`: `structure.index.redact_value(uuid, text)` (SR-7.1/SR-7.6, the structure's one rule) before the state cache, the `StateValue` delivery and the `TextStateEvent` | `::test_credential_text_states_are_never_cached_or_delivered_raw` (an `NfcCodeTouch` `lastcode` pushed as text: subscriber, snapshot, cache and event all carry `REDACTION`; skipping the step fails it) |
| reason words | HTML 404 → `LoxoneUnsupportedError(reason="route-unknown")` | `test_http.py::test_the_html_404_page_is_unsupported` asserts the word |
| floor single source | — | `::test_the_two_firmware_floor_refusals_agree` (9.3, 10.1, 10.2, 17.0: `check_firmware_floor` and `AuthMachine.start` refuse alike, same reason word) |

The test-local `SpecFake` gained three knobs for this round (`file_answer`,
`file_delay`, `file_answered_at`); the testing lane's list in the review's §4
covers them under "a fault on the file request".

### Owner items

* **TODO (owner ruling 2026-11-10, `Target.serial: str | None`):** `target.serial`
  stays `None` here; once the contract snapshot update lands, A.7 (or that update)
  sets it from the probe's `snr` (`client.probe.serial`). `contract.py` untouched.
* **Reason words to add to transport §10 (owner spec amendment):**
  `dyndns-host-form`, `firmware-below-floor`, `secured-queue-expiry`, and
  row 10's `route-unknown`.
* **Spec follow-up (from the review):** protocol §3.5's file-answer rule says
  nothing about an LL refusal of the file request; the transport now rejects any
  answer whose `lastModified` differs from the version token.
* Patch 41 (allow-list) is the owner's to apply.

### Notes for A.7 (not changed here)

* `_updates_latched` is written and never read — A.7's re-arm reads it.
* `state` stays `CONNECTED`, `_connected` stays `True` and `snapshot()` stays
  non-`None` after a pass ends; the supervisor owns the flip to `RECONNECTING`.
* Two concurrent `start_updates()` calls both send `enablebinstatusupdate`.
* The table window is measured on two clocks (`asyncio.timeout` for the wait,
  `clock.monotonic` for the arrivals).
* The pass task lives outside the TaskGroup it owns; `close()` cancels it.

### Verification (round 2)

| Command | Result |
|---|---|
| `uv run ruff check .` / `ruff format --check .` | pass |
| `uv run mypy` | only the base's own errors; 0 in `src/aioloxone/transport`, `tests/transport` |
| `uv run pytest tests/transport --cov=aioloxone.transport` | 237 passed; `cloud`/`http`/`tuning`/`__init__` 100 %, `rules` 98.96 %, `websocket` 97.04 %, `session` 96.37 % |
| `uv run pytest --continue-on-collection-errors` | 11 failed, 2882 passed, 18 errors; base 11 / 2645 / 18 — +237, identical failure set (0 new, 0 fixed) |
| `scripts/check_coverage.py` | exit 1 on the same 9 `controls/*` modules as the base; transport all above 95 % |
| blocking gate, the 16 package files, allow-list = `main` + patches 37-41 in a scratch copy (`PROVENANCE_ALLOWLIST=…`, unsandboxed) | **exit 0**: similarity 0, prerewrite 0, citations 0. With `r3/integration`'s allow-list + 41 alone, `tuning.py` stays flagged — it needs an entry from 37-40 too |
