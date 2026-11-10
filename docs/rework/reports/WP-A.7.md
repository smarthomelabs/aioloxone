# WP-A.7 — Supervisor, close-code policy, token persistence

Branch `wp/A.7-supervisor-and-close-codes`, cut from `r3/integration` at
`d9ec24e` (orchestrator override 1, 2026-11-10). Nothing pushed, merged or
tagged.

## 0. Verdict

| Item | Result |
|---|---|
| Prerequisites | met: WP-A.6 merged on `r3/integration` (`docs/rework/reports/WP-A.6.md`); spec `docs/spec/transport.md` §6–§8 and vectors `close-*`, `code-*`, `backoff-*`, `jitter-*`, `escalate-*` present; the R.3 testing lane still runs in parallel (override 2) — `src/aioloxone/testing` and `tests/testing` untouched |
| Deliverables | `transport/policy.py`, `transport/supervisor.py`, `MiniserverClient.run()` and supervision in `session.py`, exports in `transport/__init__.py`, four new test modules, `docs/transport.md`, `docs/decisions/A.7-close-code-policy.md`, `CHANGELOG.md` / `LIVE-CHECKS.md` (owner-only, uncommitted) |
| **Code commits** | **BLOCKED by pre-existing red hooks**: `mypy --strict` (`tests/testing/test_auth_flow.py:112`) and `pytest (fast subset)` (`tests/testing`), both repo-wide and red on `r3/integration` itself; a commit of only this package's Python files was refused by `mypy`. Not bypassed. Prepared messages: `~/github/aioloxone/.wt/A.7-commits/{1-policy-table,2-supervisor,3-owner-files}.txt`, each with a `Files:` line |
| Tests | full suite `--continue-on-collection-errors`: base **11 failed / 3174 passed / 4 errors**, branch **11 failed / 3281 passed / 4 errors** — **+107 passed, identical failure set** (the 15 `tests/testing` ids of the testing lane; 0 new, 0 fixed). `tests/transport`: 237 → 344 |
| Coverage | `check_coverage.py`: OK, all 52 modules ≥ 95 %. `policy` 100, `supervisor` 97.32, `session` 96.75 (A.6: 96.37), `tuning`/`__init__` 100 |
| Provenance gate (blocking, `--prerewrite 7de6aed`, unsandboxed, the 11 package files) | **exit 0** — similarity 0 flagged, prerewrite 0 flagged, citations 0 |

## 1. What changed and why

The spec is the source; where the package prompt and `docs/spec/transport.md`
differ, the spec won (§5.1).

| File | Content |
|---|---|
| `transport/policy.py` | `ClosePolicy` (frozen, the nine §7.4 columns + the row name, schema checked in `__post_init__`), `CLOSE_POLICY`, `LL_POLICY`, `POLICY_ROWS`, `FATAL_CLOSE_CODES`, `classify()`, `close_policy()`, `reconnect_backoff_seconds`, `jitter_bounds`, `reconnect_delay`, `should_escalate_auth_failure` |
| `transport/supervisor.py` | `Supervisor(run_pass, *, flip, emit, clock, rng)` with `run()`/`close()`, `reconnects`, `next_delay`; `PassEnding` |
| `transport/session.py` | `run()`; one session task running passes inline then the supervisor; the single flip point `_set_state`; `_arm_updates`/`_wait_tables` on the session clock; joined/latching `start_updates()`; `StructureChanged` on reconnect and the live `modifications` re-check with held tables; the file-window routing of LL replies; constructor token adopted once; `_fatal_close` fix for LL 423; `stats.reconnects`; the pump no longer emits `OutOfService` |
| `transport/tuning.py` | `AUTH_ESCALATION_MIN_FAILURES` = 5, `AUTH_ESCALATION_MIN_SECONDS` = 300 |
| `transport/__init__.py` | exports `Supervisor`, `PassEnding`, `ClosePolicy`, `CLOSE_POLICY`, `LL_POLICY`, `FATAL_CLOSE_CODES` |
| `tests/transport/` | `test_policy.py`, `test_supervisor.py`, `test_token_persistence.py`, `test_structure_change.py`; `conftest.py` gains the shared `Live` helpers and three `SpecFake` additions (below); one A.6 test window moved |
| docs | `docs/transport.md` (supervisor, generated policy table, event sequences, tokens, structure changes), `docs/decisions/A.7-close-code-policy.md` |

### The A.6 notes, resolved

| Note | Resolution | Pinning test |
|---|---|---|
| `_updates_latched` never read | `_reconnect_pass` runs `_pass(arm=self._updates_latched)` | every row test asserts `enablebinstatusupdate` is the last route of the reconnect pass |
| `state` stays `CONNECTED` after a pass | the supervisor flips to `RECONNECTING` through `_set_state`; `snapshot()` keeps the last values (ordering guarantee 4) | `test_three_failed_attempts_emit_no_extra_events` |
| two concurrent `start_updates()` both send | `_arming` future joins concurrent callers; later calls are no-ops | `test_two_concurrent_start_updates_send_one_enablebinstatusupdate` |
| table window on two clocks | `_wait_tables` races the tables event against `clock.sleep(window)` | `test_the_table_window_runs_on_the_session_clock` |
| pass task outside its own TaskGroup | one session task (`aioloxone-session`) runs each pass inline; the pass owns its TaskGroup; no free-standing pass task | `test_close_during_backoff_returns_within_one_tick` (no `aioloxone-*` task left) |

### Test-kit bridge additions (`tests/transport/conftest.py`, test-local)

* A token `SpecFake` issues is accepted on every later socket (`accept_token`,
  testing §5.5, applied to its own tokens): the pre-R.3 kit forgets issued
  tokens with the socket, so no reconnect could reuse its token.
* `scripted_codes` (route → queue of LL codes): the kit injects 477/503/901
  only on "the next command", which on a reconnect is the key exchange;
  testing §3's `ll_code_401`/`LL_CODE_423` knobs are the testing lane's.
* `file_gate` and `held_replies`: deterministic placement of a command's reply
  inside the file window (the kit serves frames one at a time).

The testing lane should provide all three as public behaviour.

### WP-R §5 items

§5.3 single source — one policy table (vectors + docs test), pure schedule
and predicate with no copy in the loop, one flip point; §5.4 — every rule
vector- or fault-pinned, no wall-clock sleeps (ManualClock + fixed jitter),
20 reintroduced defects each fail a named test; §5.5 — passes inline in one
task, supervisor injected with hooks; §5.1 inherited defects not reproduced —
no immediate `AUTH_REQUIRED` on a booting 401 (2026-09-02), no duplicate
availability events, no kill on close/refresh failure, no pre-auth `checktoken`.

## 2. Commits

Blocked (§0). Prepared, in order: `1-policy-table.txt`
(`feat(transport): add the close-code policy table and the pure reconnect decisions`),
`2-supervisor.txt` (`feat(transport): supervise the session: …`),
`3-owner-files.txt` (CHANGELOG/LIVE-CHECKS, owner commits). This report is the
only file committed (if the docs-only commit passes the hooks).

## 3. Non-vacuity evidence

Each defect was written into the source by a script, the named tests run, and
the file restored byte-identically (sha256 checked).

| Defect | Failing test(s) |
|---|---|
| 4004 removed from `CLOSE_POLICY` | `test_policy.py::…vector…[close-4004]`, `test_supervisor.py::test_a_user_change_reconnects_promptly_from_attempt_zero[close_4004]` |
| 4003 made retryable | `test_a_fatal_close_is_never_retried[4003…]`, `test_a_4003_at_the_reconnect_open_ends_the_supervisor`, `test_the_fatal_set_is_exactly_4003_and_4006_and_no_retry_path_reaches_it` |
| `CONNECTED` emitted on every retry | `test_three_failed_attempts_emit_no_extra_events` |
| token killed in `close()` | `test_close_never_kills_the_token_and_kill_token_does` |
| 300 s condition dropped | `test_a_booting_miniservers_401s_escalate_only_after_five_failures_and_300_seconds`, `test_the_escalation_window[escalate-002]` |
| no dedupe at the flip point | `test_three_failed_attempts_emit_no_extra_events` |
| constructor token re-adopted | `test_the_constructor_token_is_adopted_once` |
| no hold during the live re-check | `test_a_modifications_push_rechecks_on_the_live_socket` |
| LL reply taken for the file | `test_a_command_reply_inside_the_file_window_is_not_taken_for_the_file` (first version of this test was vacuous — it waited for the first pass's download; fixed with `held_replies`, then re-proved) |
| `StructureChanged` before apply | `test_a_changed_structure_on_reconnect_is_applied_then_announced_then_its_states_flow` |
| LL 423 re-read as close 4006 | `test_a_423_on_the_token_command_is_the_user_disabled_fatal` |
| concurrent `start_updates()` not joined | `test_two_concurrent_start_updates_send_one_enablebinstatusupdate` |
| table window on the loop clock | `test_the_table_window_runs_on_the_session_clock` |
| 401 count survives a connected pass | `test_a_connected_pass_starts_a_new_401_window` |
| pump emits `OutOfService` too | `test_out_of_service_is_reported_once_per_outage` |
| `SlotsExhausted` on every attempt | `test_slots_exhausted_is_reported_once_per_outage` |
| `reset_backoff` ignored | `test_a_user_change_reconnects_promptly_from_attempt_zero[4004,4005]` |
| 4007 floor dropped | `test_a_firmware_update_backs_off_at_least_a_minute` |
| `close()` not cancelling the back-off | ~~`test_the_supervisor_alone_closes_promptly_and_stays_closed`~~ — **false in round 1** (the test's own `wait_for` cancelled the task and hid the defect; the review's M14 survived). Fixed and re-proved in Round 2 |
| a defect retried as a connection loss | `test_a_defect_in_the_pass_factory_propagates_out_of_run` |

## 4. The final policy table

Generated from `POLICY_ROWS` (identical to `docs/transport.md`, pinned by
`test_the_documentation_table_is_the_policy_table`):

| Signal | retry | fatal | min_delay | reset_backoff | password_login | event | reason | error | log_level | Tag / live check |
|---|---|---|---|---|---|---|---|---|---|---|
| close 4003 | no | yes | - | no | no | `auth_required` | `user-blocked` | `LoxoneUserBlockedError` | info | D + P |
| close 4006 | no | yes | - | no | no | `auth_required` | `user-disabled` | `LoxoneUserDisabledError` | info | D + P |
| LL 423 | no | yes | - | no | no | `auth_required` | `user-disabled` | `LoxoneUserDisabledError` | info | D + P |
| close 4004/4005 | yes | no | 0 | yes | no | - | - | - | info | **I — LC-A.7-1** |
| close 4007 | yes | no | 60 | no | no | `connection_changed` | `firmware-update` | - | info | **I — LC-A.7-2** |
| close 4008 / LL 901 | yes | no | 0 | no | no | `slots_exhausted` | - | - | info | **D/I — LC-A.7-3** |
| LL 420 | yes | no | 0 | no | no | - | - | - | info | D + P |
| LL 503 / out-of-service | yes | no | 0 | no | no | `out_of_service` | - | - | info | D + P |
| LL 477 | yes | no | 0 | no | yes | - | - | - | info | X — LC-A.2-1 |
| LL 401 (stored token) | yes | no | 0 | no | no | - | - | - | debug | D + P (machine signal; LC-F.7-1) |
| LL 401 (password, below the window) | yes | no | 0 | no | no | - | - | - | debug | **I — LC-R.2d-2** |
| LL 401 (password, escalated) | no | yes | - | no | no | `auth_required` | `invalid-credentials` | `LoxoneInvalidCredentialsError` | info | **I — LC-R.2d-2** |
| close 1000/1001/1006/1011, network, watchdog | yes | no | 0 | no | no | - | - | - | info | P (F#10 / LC-A.6-2) |
| close 1009 | yes | no | 0 | no | no | - | - | - | info | P |
| close 1012/1013 | yes | no | 0 | no | no | - | - | - | info | P |
| close (unlisted) | yes | no | 0 | no | no | `connection_changed` | `unknown-close-code` | - | info | P |
| defect in aioloxone | no | yes | - | no | no | - | - | - | info | P |

## 5. Event sequences

| Scenario | Sequence (`subscribe_events`, states and tokens left out) |
|---|---|
| Miniserver reboot | `ConnectionChanged(RECONNECTING, close_code=1006/1011 or None)`; `OutOfService` once if the out-of-service header or an LL/HTTP 503 was seen; refused passes back off 1, 2, 4 … s × jitter silently; booting 401s stay quiet inside the window; `ConnectionChanged(CONNECTED)` |
| Firmware update | `ConnectionChanged(RECONNECTING, reason="firmware-update", close_code=4007)`; first retry ≥ 60 s; `StructureChanged` if the structure changed; `ConnectionChanged(CONNECTED)` |
| User blocked | `ConnectionChanged(AUTH_REQUIRED, reason="user-blocked", close_code=4003)`, `AuthRequired("user-blocked")`; nothing reconnects; `run()` raises `LoxoneUserBlockedError` |
| Slots full | `ConnectionChanged(RECONNECTING, close_code=4008)`, `SlotsExhausted(4008 or 901)` once per outage, back-off continues, `ConnectionChanged(CONNECTED)` |

## 6. Decisions, deviations, out-of-scope findings

### 6.1 Prompt vs spec (spec followed)

* **No `check_token` column**; 4004/4005 reconnect promptly from attempt 0
  with the stored token (`authwithtoken`), not "silent reconnect + checktoken"
  (§7.4, T-29; auth §4.4). The flip to `RECONNECTING` is still emitted (the
  row's `event` is null = "the standard flip only").
* `Supervisor(run_pass, …)` instead of `Supervisor(client_factory, …)`: one
  session object across passes keeps subscriptions, the structure cache and
  the per-session `refresh_failures` (auth §4.10, T-70).
* `reconnect_backoff_seconds` written from §7.3, not "ported".
* The `modifications` uuid comes from the structure
  (`structure.global_states.states["modifications"]`, SR-3.3, already merged)
  — no constructor argument.
* `Supervisor`/policy types are exported from `aioloxone.transport`, **not**
  the package root: the root re-exports only the committed interface
  snapshot's names (its docstring; snapshot is owner-only).
* `LoxoneTokenError` (HTTP 477) maps to the LL 477 row.

### 6.2 Assumed decisions [P]

* "Consecutive" 401s (§7.5) is literal: any other ending, or a connected
  pass, restarts the count.
* A library error the table does not name (403 `token-rights-denied`, an
  unsupported answer on a reconnect, `token-refresh-failed`) is retried as the
  network row; only a non-`LoxoneError` propagates.
* A defect during supervision closes the session (`CLOSED` emitted) and is
  re-raised out of `run()`.
* `connect()` after the supervisor ended (fatal row) refuses: "build a new one".
* Cancelling `run()` closes the session.
* `stats.reconnects` counts passes the supervisor started (the contract says
  "reconnect passes taken").
* Live `modifications` trigger: only on a pass that reached `CONNECTED`, and
  only when the value differs from the known one.
* Inside the file window an `LL` envelope that matches an outstanding command
  resolves that command (refinement of protocol §3.5's "any text body answers
  the file request"); spec owner to confirm.

### 6.3 Out-of-scope findings / owner items

1. **First-pass 401 has no window.** *(Resolved in Round 2 by the owner ruling of 2026-11-11.)* CG-G10-1 interim rule 4 makes a 401
   during `connect()` raise at once; an HA restart during a Miniserver reboot
   gets an immediate `LoxoneInvalidCredentialsError` (the integration's reauth
   path). Owner ruling wanted: should `run()`/the integration apply the window
   to the first pass too? Noted in LC-R.2d-2.
2. **`Target.serial`** stays `None`: the ruling (`str | None`) awaits the
   owner's contract snapshot update; `contract.py` untouched. Once it lands,
   set it from `client.probe.serial` in `_http_phase` (one line).
3. Contract docstring of `connect()` still says "delivers nothing to any
   subscriber"; the 2026-11-08 ruling allows `TokenChanged`. Snapshot update.
4. Reason words of A.6 still outside transport §10's list (`route-unknown`,
   `firmware-below-floor`, `secured-queue-expiry`, `dyndns-host-form`); A.7
   adds none.
5. The testing lane should absorb `SpecFake`'s three additions (§1).
6. `prek`'s end-of-file fixer rewrites `docs/rework/reports/WP-R.3-controls-energy.md`
   on `r3/integration` (trailing blank line); reverted here, not mine to fix.

## 7. Live checks

Added (uncommitted, owner-only file): **LC-A.7-1** (4004/4005, owner, Config),
**LC-A.7-2** (firmware update, owner, next update), **LC-A.7-3** (slots full,
volunteer/bench, not the house), **LC-A.7-5** (Config deploy →
`StructureChanged` within a minute, owner). **LC-R.2d-2** extended (implemented;
first-pass gap). **F#10** status note (ping stays disabled; re-observation is
LC-A.6-2). No LC-A.7-4 (the prompt names none).

## 8. Commands run

| Command | Result |
|---|---|
| `uv sync --locked --all-extras` | ok |
| `uv run ruff check .` / `ruff format --check .` | pass / 163 files formatted |
| `uv run mypy` | 1 error, the base's own (`tests/testing/test_auth_flow.py:112`); 0 in `transport` |
| `uv run pytest --continue-on-collection-errors` | branch 11 failed / 3281 passed / 4 errors; base (same worktree before any change) 11 / 3174 / 4; identical failure ids |
| `uv run pytest tests/transport` | 344 passed (×5 for the new modules: stable) |
| `uv run python scripts/check_coverage.py` | OK, all 52 modules ≥ 95 % |
| `uv run prek run --all-files` | all pass except `mypy --strict` and `pytest (fast subset)` (base `tests/testing`) and `end-of-file-fixer` (base report file, reverted) |
| `git commit` (policy files staged) | refused by `mypy` (base error); not bypassed |
| `uv run --no-sync scripts/provenance/run_gate.sh --blocking --targets-file <11 files> --prerewrite 7de6aed` (unsandboxed) | **exit 0**; sub-threshold shape windows only (no FORCED/DERIVED listing required): `policy.py` 92-120 (frozen dataclass field block), `session.py` constructor/property blocks, `conftest.py` 177-185/405-412 (kit hook signature, fake config dict), `test_structure_change.py` 53-59 (structure control dict shape) — all generic structure |

## 9. Notes for dependent packages

* **B.x (integration)**: call `connect()`, build platforms, `start_updates()`;
  react to `ConnectionChanged` (log loss/recovery once — the library already
  logs once per outage), `AuthRequired` (reauth flow), `SlotsExhausted`
  (repair), `StructureChanged` (diff and reload entities), `TokenChanged`
  (persist with `client_uuid`). Never reconnect yourself. Call `kill_token()`
  before `close()` on entry removal.
* **A.15 (CLI)**: `run()` is the single call; `stats.reconnects` and the
  supervisor's log lines serve the live checks above.
* **A.16 (soak)**: `test_two_hundred_reconnect_cycles_leave_nothing_behind`
  is the short version (1.3 s).
* **R.3 testing lane**: see §1 bridge additions.

## Round 2 (2026-11-11) — answer to the review's CHANGES and the owner ruling

Still uncommitted (hooks blocked as before). The fourth prepared message is
`~/github/aioloxone/.wt/A.7-commits/4-round2.txt`; apply it after 1–3.

### Review items

| Item | Change | Proof (mutation → failing test) |
|---|---|---|
| 1 — false non-vacuity claim (M14) | `test_the_supervisor_alone_closes_promptly_and_stays_closed` no longer uses `wait_for` (its own cancel, swallowed by `run()` because `_closed` was set, made the test pass with no cancel in `close()`). It waits 0.2 s **without cancelling** on a clock that never moves, and asserts `run()` is done. §3's round-1 row is corrected | `Supervisor.close()` without `task.cancel(); await asyncio.wait(...)` → that test fails |
| 2 — "consecutive" not pinned (M10) | new `test_an_interleaved_close_restarts_the_401_count`: 4 rejections, a 1006, 4 rejections over 800 s → no escalation | the reset in `_escalate` removed → that test fails (escalates at the first 401 after the 1006) |
| 3 — CHANGELOG wording | "raises `AuthRequired`" → "emits `AuthRequired`"; the reboot sentence now says it holds on a running session **and** on the first connection through `run()`, and that a bare `connect()` still reports its own refusal | owner file, uncommitted |

### Owner ruling 2026-11-11 — a first-pass 401 gets the grace window

* `run()`: a `LoxoneInvalidCredentialsError` out of `connect()`/`start_updates()`
  is handed to the supervisor as the first ending of the §7.5 window
  (`_grace_first_pass`: latch set, `start_updates()` becomes a no-op, a fresh
  session task runs `Supervisor.run(PassEnding(error, connected=False))`).
* The session stays `CONNECTING` while below the line: the flip point treats a
  `RECONNECTING` before the first `CONNECTED` as `CONNECTING`, so the first
  event is `CONNECTED` — or, past the line, `ConnectionChanged(AUTH_REQUIRED,
  "invalid-credentials")` + `AuthRequired("invalid-credentials")` once, and
  `run()` raises `LoxoneInvalidCredentialsError`. The reason still comes from
  the policy row (CG-G10-7 mapping).
* First-pass 4003 / 4006 / LL 423 (and every other first-pass error) stay
  immediate: raised out of `run()`, nothing emitted, nothing retried.
* A bare `connect()` outside `run()` still raises that pass's 401.
* `_session_main` was split into `_pass_or_report` / `_supervise` /
  `_settle_done`, so both entries share one outcome path.

| New test | Mutation that fails it |
|---|---|
| `test_first_pass_401s_below_the_line_keep_retrying_quietly` (4 refusals, then `CONNECTED`; only event `CONNECTED`; 5 sockets; later `start_updates()` a no-op) | `run()` re-raising the 401; retries flipping `RECONNECTING` |
| `test_first_pass_401s_past_the_line_raise_auth_required_once` | `run()` re-raising the 401 |
| `test_a_first_pass_401_then_success_connects_without_auth_required` (then a supervised reconnect) | `run()` re-raising the 401 |
| `test_a_fatal_first_pass_4003_is_immediate` (one socket, no events, `CONNECTING`) | the window applied to every first-pass `LoxoneAuthError` |
| `test_bare_connect_still_raises_its_own_401` | — (pins the boundary) |
| `test_close_during_the_first_pass_window_ends_run` | — (`close()` during the window: `run()` returns, only `CLOSED`) |

Docs: `docs/transport.md` (`run()` paragraph, the 401-window note),
`docs/decisions/A.7-close-code-policy.md` (decision 6). `LIVE-CHECKS.md`
LC-R.2d-2: the "first pass has no window" note replaced (owner file,
uncommitted). §6.3 item 1 is resolved.

### Not changed (review observations, for the owner)

* A 403 `token-rights-denied` on a reconnect retries forever on the network
  row (at most every 5 min); spec silent — spec owner to confirm.
* `close()` from inside a subscriber during a fatal ending makes `run()`
  return `None` instead of raising (close wins); undocumented elsewhere.
* A second `modifications` change while tables are held is applied without a
  further re-check (caught at the next pass) — worth recording under LC-A.7-5.
* The contract diagram lacks the CONNECTED → AUTH_REQUIRED edge (snapshot
  update).

### Verification (round 2)

| Command | Result |
|---|---|
| `uv run ruff check .` / `ruff format --check .` | pass / 163 files formatted |
| `uv run mypy` | only the base's `tests/testing/test_auth_flow.py:112` |
| `uv run pytest tests/transport` | 351 passed (×3, stable) |
| `uv run pytest --continue-on-collection-errors` | 11 failed / 3288 passed / 4 errors; base 11 / 3174 / 4 — **+114 passed, identical failure set** (diffed) |
| `uv run python scripts/check_coverage.py` | OK, all 52 ≥ 95 % (policy 100, supervisor 97.32, session 96.84) |
| blocking gate, same 11 files, `--prerewrite 7de6aed`, unsandboxed | **exit 0** — similarity 0, prerewrite 0, citations 0 |
| round-2 mutations (5) | each failed its named test; files restored and hash-checked |
