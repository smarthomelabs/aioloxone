# WP-P.6 — session lifecycle (build)

* Branch `wp/P.6-session-lifecycle`. The spec step (`a5f31d4`, `0755a2e`) was
  already on it. `main` (`9431b09`, which holds P.1 and P.5) was merged in with
  `git merge --no-ff main` as `d9addf8`. The merge was clean, with no conflict
  in `session.py`. Nothing was rebased or pushed.
* Goal (brief `~/github/wt/opencode/P.6-prompt.md`): build what
  `docs/rework/design/P.6-session-lifecycle.md` specifies. That covers review
  findings **L-M1, L-M2, L-M3, L-M6, L-m6**
  (`~/github/wt/P.0/reports/aioloxone-review.md`), the 25-scenario test plan
  under a time limit, a non-vacuity revert for each test, and CG-P6-1 in
  `docs/contract.md`.
* Owner answers of 2026-12-06, built as given: Q1 keep CG-1; Q2 a cancelled
  `close()` drops undelivered events, `CLOSED` included, and re-raises; Q3 an
  unbounded queue and no stats field; Q4 CG-P6-1 is applied to
  `docs/contract.md`. That file is not protected, so no owner patch was needed.
* Commits: `4f08318` (contract ruling, docs), `9174538` (implementation, tests,
  CHANGELOG), and this report.
* Clean room: `legacy/`, PyLoxone and loxone-mac were not opened. No network,
  LAN host or Miniserver was used. Every test runs against the shipped
  `FakeMiniserver` on loopback.

## 1. What changed

### 1.1 One dispatcher task, one FIFO queue (L-M1, L-M2; transport §4.4) — `9174538`

| what | where |
|---|---|
| `_apply_state` and `_emit` only **enqueue** now (a `_StateDelivery` or the contract event); they never await a callback. `_set_state`, the supervisor's `flip`/`emit` and `TokenChanged` all go through `_emit`, so every delivery point enqueues (§4.4.1). The internal `async` signatures stay, so `Supervisor` is unchanged. | `src/aioloxone/transport/session.py` `_apply_state`, `_emit`, `_enqueue` |
| One `aioloxone-dispatch` task, started by an enqueue that finds none alive. It is created with `asyncio.create_task`, so it is never a member of a pass's `TaskGroup`. It drains the queue in order and returns when the queue is empty **and** no session task is alive. A done-callback on the session task (`_start_main`) wakes it, so it can return (§4.4.2). | `_dispatch`, `_wake_dispatcher`, `_session_alive`, `_start_main` |
| Subscribers are resolved **at delivery**, from a copy of the list, and each one is re-checked against its live list before it is called. A callback whose unsubscribe handle has returned never starts again (§4.4.2). | `_targets`, `_dispatch` |
| `_deliver` (it replaces `_invoke`) sets the `_DISPATCHING` context variable around each call. It awaits any awaitable result (`inspect.isawaitable`, CG-1, L-m6) and logs an `Exception` once per callback. A `CancelledError` is contained while the dispatcher is not being cancelled and re-raised while it is (§4.4.3–§4.4.4). | `_deliver`, `_log_failure` |
| Backlog: one WARNING when the queue reaches `tuning.DISPATCH_BACKLOG_WARN` (10,000). The line carries only the length. It re-arms when the queue is next empty (§4.4.7). | `_enqueue`, `_dispatch`, `src/aioloxone/transport/tuning.py` |

### 1.2 Barriers and dispatch context (§3.7, §4.4.6)

`_barrier()` enqueues a marker future and awaits it. It is skipped in dispatch
context (`_DISPATCHING.get() is self`). Every task a callback creates inherits
that variable, so `await asyncio.create_task(client.close())` from a callback is
covered too. That case is T-2, and a `current_task()` test misses it (revert
R3). Barriers run at the end of `connect()` (success, and the runner's
failure), at the end of `start_updates()` (both paths), and before `run()`
re-raises a final row's error.

### 1.3 `close()` (L-M3; §7.6 rules 1–5)

* The first call sets the latch and starts one `aioloxone-close` teardown task
  (`_close_now`): it closes the supervisor, ends the pass, enqueues `CLOSED`
  and settles `_done`. Every call awaits that task through `asyncio.shield`.
* Outside dispatch context, `close()` then waits for the dispatcher to return
  (`_dispatch_drained`), so `CLOSED` has been delivered when it returns. A
  second or concurrent call does the same.
* If `close()` is cancelled outside dispatch context, `_stop_dispatch` cancels
  the dispatcher, drops the queue, releases any waiting barrier marker and
  latches enqueueing off. `close()` then re-raises. The teardown task keeps
  running to its end.
* `_end_pass` waits with `asyncio.wait({main})` instead of
  `contextlib.suppress(CancelledError)`.

### 1.4 One shared first pass (L-M6; §3.7)

`connect()` and `run()`'s `_connect()` go through `_shared_first_pass`. The
first caller creates `self._connecting` and runs the pass, plus §7.5's
judgement for `connect()`. Concurrent callers await `asyncio.shield(shared)` and
re-raise the same exception object. Only the runner touches the ledger. A
cancelled runner fails the future with
`LoxoneConnectionError("connect() was cancelled")`, with no `reason` and no
`code`, and marks it retrieved.

### 1.5 Contract, spec and CHANGELOG — `4f08318`, `9174538`

* `docs/contract.md` §Callback rule is replaced, and the `close()` bullet is
  added to §Lifecycle, both verbatim from CG-P6-1's proposed text.
* `docs/spec/contract-pending.md` (CG-P6-1 marked ruled and applied) and
  `docs/provenance/contract-gate.md` (owner ruling of 2026-12-06 recorded).
* `docs/spec/transport.md` Improvements bullet: "coroutines awaited" became
  "awaitables awaited", to match §4.4.3 and Q1.
* `CHANGELOG.md` `## Unreleased`: under **Fixed**, B-1, B-4, B-6 (with B-7) and
  B-8; under **Changed**, B-2 (with B-10, and the "yield before reading
  subscriber output" note for consumers' tests).

### 1.6 Existing tests touched

The changes follow the design note §6 integration-impact rule: a reader of
subscriber output must yield, because state reads may be ahead of delivery
(§4.4.5). No oracle changed.

* `tests/transport/test_session_edges.py::test_daytimer_and_weather_tables_are_delivered_never_waited_for`
  fed frames through `_on_frame` and read `events` without yielding. It now
  does `await eventually(lambda: len(events) == 2)` first.
* `tests/transport/conftest.py` `Live.connected()` polled `client.state`, which
  is now ahead of delivery. `start_live()` could clear its event list before
  the first `CONNECTED` arrived. This failed once, in full run 1:
  `test_supervisor.py::test_the_auth_deadline_is_retried`, `seen` began with a
  stale `('flip', 'connected')`. The helper now also awaits the session's
  barrier.

## 2. Tests — `tests/transport/test_session_lifecycle.py`

Every test body runs under `asyncio.timeout(LIMIT)` (5 s). The module overrides
the `clients` fixture so that teardown `close()` calls run under the same limit.
Without that override, a regressed `close()` failed the body and then hung in
teardown (see §3, first revert pass). 37 test ids: T-1…T-25 from the plan
(T-1 and T-4 are parametrised over the four subscribe methods; T-23 is split
into T-23 and T-23d), plus T-21b and T-26…T-29 for branches the plan did not
name. The extras are marked "beyond the plan" in the module.

## 3. Non-vacuity

Method: a throwaway script, not committed, applied one text substitution
(the revert named below) to `src/aioloxone/transport/session.py`. It ran each
named test in its own pytest process with a 40 s kill, then restored the
file. `git status` afterwards showed only the intended changes. "Fails" means the test failed inside
its own limit. Before the time-limited `clients` override, R2, R3, R4b, R4c and
R18 hung in fixture teardown instead. After the override, every one of them
fails within the limit (re-run recorded below).

| revert | tests that fail |
|---|---|
| R1 inline delivery (`_apply_state`/`_emit` call `_deliver` directly) | T-1a, T-1b, T-1c, T-1d, T-2, T-4a, T-4b, T-5, T-6, T-7, T-12, T-21 |
| R2 no dispatch context (`_in_dispatch` → `False`) | T-1a–d, T-2, T-12, T-26 |
| R3 `current_task() is dispatcher` instead of the context variable | T-2 |
| R4a `close()` swallows the cancellation (`raise` → `return`) | T-8, T-9, T-10 |
| R4b no dispatcher cancel on a cancelled `close()` | T-8, T-9, T-10 |
| R4c the design's revert: `suppress(CancelledError)` back in `_end_pass` and the cancellation swallowed | T-8, T-9 |
| R5 every `close()` after the latch returns at once | T-11 (T-10 passes, as the design note predicts) |
| R6 `run()` swallows its cancellation | T-13 |
| R7 no shared first pass (the waiter branch removed) | T-14, T-15, T-16, T-18 |
| R9 the waiter clears the ledger | T-16 (`assert 0 == 2`) |
| R10 the waiter awaits without `shield` | T-17 |
| R11 the shared future left pending on a cancelled runner | T-18 |
| R12 only `Exception` contained (the `CancelledError` row dropped) | T-19 |
| R13a `inspect.iscoroutinefunction(callback)` | T-20 |
| R13b `inspect.iscoroutine(result)` | T-20 |
| R14 subscribers resolved at enqueue time | T-21 (`[1.0, 2.0, 3.0] == []`) |
| R14b no live-membership check | T-21b |
| R15 the backlog warning never re-arms | T-22 (`1 == 2`) |
| R16a `_barrier` never waits | T-23, T-23d, T-25 |
| R16b `close()` skips `_dispatch_drained` | T-11, T-23 |
| R17 one task per callback | T-24 (values out of order) |
| R18 the dispatcher never returns | T-18, T-25 |
| R19 `_stop_dispatch` keeps waiting barrier markers | T-27 |
| R20 a cancelled marker gets `set_result` | T-28 (after T-28 was tightened: its first form passed R20, because a crashed dispatcher is replaced on the next enqueue) |
| R21 a cancelled `close()` stops dispatch in dispatch context too | T-29 |

Measured, not hoped for:

* **T-3** has no revert. It passes on the old code too, as the design note says.
* **T-4c, T-4d** (a command from a `CONNECTED` or `StructureChanged` callback)
  pass under R1 and on the old code. On a reconnect pass those events are
  emitted from the session task, not the receive task, so inline delivery did
  not block the pump there. They guard the new design, and only T-4a/b carry
  the L-M2 proof.
* **T-19** passes under R1, because my R1 keeps `_deliver`'s `CancelledError`
  row. Its proof is R12.
* **T-8, T-13** pass under R18: a cancelled dispatcher ends anyway, and a
  `run()` cancel goes through `close()`.

### Red first: the new tests on the unfixed code (merge tip `d9addf8` plus the test module)

24 of the 32 plan ids failed or hung. They were T-1a/b and T-2 (hang),
T-1c/d, T-4a/b, T-5, T-6, T-7, T-8, T-9, T-10, T-11, T-12 (hang), T-14, T-15,
T-16, T-17, T-18, T-19, T-21, T-22 (no constant) and T-25. The 8 that passed
were T-3, T-4c, T-4d, T-13, T-20, T-23, T-23d and T-24. Their proof is the
reverts above. T-20 passing confirms L-m6 was a contract-wording defect only:
the code already followed CG-1.

## 4. Gates

All commands ran in this session on `9174538` (the report commit adds only
this file). Exit codes are shown.

```
$ uv run --frozen pytest -q -p no:cacheprovider          # run 1
3996 passed in 445.13s (0:07:25)                          rc=0
$ uv run --frozen pytest -q -p no:cacheprovider          # run 2 (flakiness)
3996 passed in 466.69s (0:07:46)                          rc=0
$ uv run --frozen python scripts/check_coverage.py
  97.06 %  src/aioloxone/transport/session.py  (statements 1054, missing 18)
 100.00 %  src/aioloxone/transport/tuning.py  (statements 25, missing 0)
check_coverage: OK - all 62 modules are above 95.00 %.   rc=0
$ uv run --frozen mypy
Success: no issues found in 183 source files
$ uv run --frozen ruff check && uv run --frozen ruff format --check
All checks passed!
184 files already formatted
$ uv run --frozen prek run --all-files                    rc=0
check yaml...................................................................................Passed
check json...................................................................................Passed
check toml...................................................................................Passed
check for broken symlinks....................................................................Passed
check for added large files..................................................................Passed
detect private key...........................................................................Passed
fix end of files.............................................................................Passed
trim trailing whitespace.....................................................................Passed
ruff check...................................................................................Passed
ruff format..................................................................................Passed
Detect hardcoded secrets.....................................................................Passed
mypy --strict................................................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG).......................Passed
guard parity (scripts/guard/* against PARITY.sha256).........................................Passed
agent files in sync with AGENTS.md...........................................................Passed
agent files meta test........................................................................Passed
provenance gate (report-only until WP-R R.3).................................................Passed
pytest (fast subset, no network).............................................................Passed
$ PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml \
  PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.   rc=0
```

Similarity is **0 flagged**. The 18 citation hits all sit in `tests/meta/` and
`tests/r3/`: guard tests that name what they hunt. `git diff main..HEAD --
tests/meta tests/r3` is empty, so the same hits are on `main`, and none is in a
file this package touched. The first provenance attempt ran from a background
subshell whose `cd` failed silently (rc=1, no output). The run above used
`uv --directory` instead.

Before this final pair, one full run (run 0, on the pre-commit tree) had 1
failure. That was `test_supervisor.py::test_the_auth_deadline_is_retried`, the
`Live.connected()` race fixed in §1.6. The transport and testing suites then
passed three times in a row (728 each) before the two runs above.

### Integration suite (read-only): 1 failure

```
$ cd ~/github/wt/gate-int/ha-loxone-miniserver && \
  PYTHONPATH=~/github/wt/P.6/aioloxone/src uv run --frozen pytest -q -p no:cacheprovider
FAILED tests/test_entry.py::test_home_assistant_stop_ends_the_session - Asser...
E       AssertionError: assert ['aioloxone-dispatch'] == []
1 failed, 2194 passed, 7 skipped, 7 warnings in 418.33s (0:06:58)   rc=1
```

It is deterministic (3 of 3 runs alone). A temporary trace in `session.py`
(removed again; `git status` clean afterwards) shows this sequence:

1. `hass.async_stop(force=True)` cancels the entry's background task, and
   `run()` calls `close()`.
2. The teardown ends the pass, the socket closes and `state` becomes `CLOSED`.
3. A dispatcher starts to deliver `ConnectionChanged(CLOSED)`.
4. The test sees `fake.connections == 0` and lists the `aioloxone-*` tasks
   while `run()`'s `close()` has **not yet returned**. The dispatcher returns
   one step later, and `close()` then returns with nothing left.

The library keeps the promise as specified: §7.6 rule 2, "returns once `CLOSED`
has been delivered and the dispatcher has returned". The test checks before
that point. It is design note §6's integration impact (B-2: state is ahead of
delivery) in a form the note did not list, a leftover-task check instead of a
subscriber read. I found no library-side fix that keeps the spec:

* Making the teardown wait for delivery re-creates the L-M1 deadlock for a
  `close()` awaited from a callback.
* Flipping `CLOSED` before the socket closes contradicts §7.6 rule 1's order,
  and would still race.

See Questions.

## 5. Not done, and why

* The integration's own tests were run read-only. Nothing in
  `ha-loxone-miniserver` was changed.
* `id(callback)` reuse in the once-only failure log is existing behaviour,
  noted out of scope by the spec step, and unchanged.
* `connect()` while `run()` is in its first-pass 401 grace (a supervised
  session task without a structure) still returns at once, as before. The
  design note §5 keeps `_may_start_pass`'s behaviour for "a session task is
  alive and no first pass is in progress", and this case was not in scope.
* CI (Python 3.13 and 3.14) was not run: nothing is pushed. The full suite ran
  twice on the local interpreter (3.14).

## Questions

**Q1 — `ha-loxone-miniserver` `tests/test_entry.py::test_home_assistant_stop_ends_the_session`
fails against this branch (§4).** The options:

* **(a) Recommended.** The integration owner changes the test, not the
  library. Before listing leftover tasks, it waits until the entry's background
  task (the one running `run()`) is done, or until no `aioloxone-*` task is left
  (`wait_until(...)`, as it already does for the socket). Cost: a one-line test
  change in the integration, in a separate integration work package. The
  library promise is unchanged: nothing is left once `close()` and `run()`
  return.
* (b) A library change so the dispatcher ends before `state` reads `CLOSED`.
  This costs the L-M1 fix for `close()` from a callback, or the §7.6 rule 1
  order, so a spec change and a new ruling. Not recommended.
* (c) Accept the failure as known until the integration catches up. This costs
  a red integration gate in the meantime.

Not verified here: whether a real (non-forced) Home Assistant shutdown waits
for the cancelled background task long enough for `run()`'s `close()` to
return. If it does not, the dispatcher can still be pending when the loop
stops. This branch is otherwise complete, and nothing in it depends on the
answer.

---

# P.6b — fix round after the P.6 review

Brief: `~/github/wt/opencode/P.6b-prompt.md`. Review:
`~/github/wt/P.0/reports/P.6-review.md` (FIX FIRST, items 1–15). Base
`fa62332`; commits added on `wp/P.6-session-lifecycle`, nothing rebased or
amended. Owner answers stay as ruled: CG-1 kept, a cancelled `close()` drops
undelivered events and re-raises, unbounded queue with no stats field, CG-P6-1
in the contract.

## P.6b.1 Items → commits → tests

| Item | What changed | Commit | Test(s) in `tests/transport/test_session_lifecycle.py` |
|---|---|---|---|
| 1 CRITICAL | A failing callback is logged at WARNING by `module.qualname` and exception type only; no `exc_info`, for the `Exception` and the `CancelledError` rows (§4.4.4, §9). | `ae79c2f` | `test_r1_a_failing_callback_is_logged_without_its_text` |
| 2 | Concurrent `run()` calls on a first-pass 401 hand it to **one** supervisor (`_graced`); `close()` then ends everything. | `4d01710` | `test_r2_concurrent_runs_share_one_first_pass_grace` |
| 3 | The teardown delivers the final events itself when no dispatcher is alive, so no `aioloxone-*` task outlives the `CLOSED` flip; a stopped final delivery still ends the teardown normally. Fixed in the library only; the integration is unchanged and green. | `4d01710` | `test_r3_once_state_reads_closed_no_session_task_is_left`, `test_r3b_a_close_cancelled_during_the_teardowns_own_delivery` |
| 4 | `close()` latches the supervisor in the same tick (`Supervisor.stop()`); the supervisor checks after its back-off sleep; `_pass` refuses before any I/O after the latch. | `4d01710` | `test_r4_no_reconnect_starts_after_the_close_latch` |
| 5 | A pass's ending is settled before its socket closes; a pass that failed on its own is waited for, not cancelled again; `_end_pass` cancels only if nobody has. | `4d01710` | `test_r5_competing_cleanup_cancels_a_pass_once_and_settles_its_ending` |
| 6 | The stop latch and a generation counter are checked between subscribers of one item. | `d7fe6c0` | `test_r6_a_stopped_delivery_starts_no_further_subscriber_of_the_same_item` |
| 7 | An awaitable result runs as its own `aioloxone-callback` task; a sync call's cancel of the delivering task is withdrawn; only a rise of the delivering task's `cancelling()` stops delivery; an abnormal dispatcher exit resolves every queued marker. | `d7fe6c0` | `test_r7_a_callback_cancelling_its_own_task_fails_alone[async]`, `[sync]` |
| 8 | Every participant of the shared first pass waits for the one marker published with the outcome, on failure too. | `4d01710` | `test_r8_a_connect_waiter_passes_the_failure_barrier_too` |
| 9 | A failed first `start_updates()` un-latches, ends its pass and delivers what it queued before raising; a cancelled one cancels the running callback and drops the queue without latching delivery off; retry works. | `4d01710` | `test_r9a_a_failed_first_arm_delivers_its_values_before_it_raises`, `test_r9b_a_cancelled_first_arm_cancels_the_running_callback` |
| 10 | A repeat `connect()` on a live session returns without a barrier; repeat `start_updates()` reuses the first call's marker. T-27/T-28 now hold a genuine first-call marker behind a held `CONNECTED` callback. | `4d01710` | `test_r10_repeat_connect_and_start_updates_return_at_once`, T-27, T-28 (rewritten) |
| 11 | One `_Bootstrap` record holds the unjudged outcome; `connect()` judges it once per pass (one ledger update), `run()` reads it by its own rule — in either arrival order. | `4d01710` | `test_r11_connect_and_run_judge_one_401_by_their_own_rule[run]`, `[connect]` |
| 12 | Per-uuid state values go only to registrations made before they were enqueued (the snapshot already holds them); events keep FIFO for late subscribers. First applied to all items in `d7fe6c0`, which broke six integration weather tests; narrowed in `d9a6a5b`. | `d7fe6c0`, `d9a6a5b` | `test_r12_a_seeded_subscriber_never_receives_a_value_older_than_its_seed`, `test_r12b_a_structure_rebind_with_a_queued_burst_publishes_no_stale_value`, `test_r12c_an_event_subscriber_still_receives_what_was_queued_before_it` |
| 13 (minor) | Subscriptions are `_Subscription` records; an unsubscribe handle ends its own record. | `d7fe6c0` | `test_r13_a_re_registered_callable_does_not_receive_the_item_in_delivery` |
| 14 (minor, suggestion) | Not done: T-3/T-4 guards and T-23 left as they are. The per-test failures on `fa62332` are listed in P.6b.2. | — | — |
| 15 (minor) | `docs/contract.md` §Lifecycle names the login's `TokenChanged`; transport §1.3 lists the teardown and callback tasks. | `dd55c16` | docs only |

Spec and design: `dd55c16` updates `docs/spec/transport.md` §1.3, §3.7,
§4.4.2–§4.4.4, §4.4.6 and §7.6, the design note (new §9, one row per item),
`docs/contract.md`, `docs/spec/contract-pending.md` (a P.6b addendum under
CG-P6-1 that lists the three new contract sentences for the owner) and
`CHANGELOG.md` `## Unreleased` → Fixed.

## P.6b.2 Non-vacuity

Every new test ran against the `fa62332` tree (`git archive fa62332 src`
into a scratch directory, the new test module on top, `PYTHONPATH` first).
Measured result per test:

| Test | On `fa62332` |
|---|---|
| r1 | fails: the log record carries `exc_info` with the token in the `CancelledError` message |
| r2 | fails: `assert 2 == 1` (two `aioloxone-session` tasks in back-off) |
| r3 | fails: `{'aioloxone-dispatch'} == set()` when `state` reads `CLOSED` |
| r4 | fails: `[True] == []` (`_http_phase` entered with `_closed` set) |
| r5 | fails: `condition never held` (`wait_ended()` not settled while the socket close is held) |
| r6 | fails: `[1.0] == []` (the sibling ran after the stop) |
| r7 async, r7 sync | fail: dispatcher killed, the barrier never resolves (5 s limit, `TimeoutError`) |
| r8 | fails: 5 s limit (the waiter raised early; the test's own wait does not complete) |
| r9a, r9b | fail: 5 s limit |
| r10 | fails: `TimeoutError` from the 0.5 s bound |
| r11 run, r11 connect | fail: `connect()` raises the raw `LoxoneInvalidCredentialsError` / `run()` never enters its window |
| r12 | fails: `[22.0, 11.0, 22.0, 33.0] == [22.0, 33.0]` |
| r12b | fails: `[3.0, 1.0, 2.0, 3.0, 4.0] == [3.0, 4.0]` |
| r13 | fails: `[1.0, 2.0] == [2.0]` |
| r3b | passes on `fa62332` (a guard for the new teardown delivery). Non-vacuous: reverting the `except CancelledError … uncancel()` around the teardown's final `_dispatch` fails `test_r3b_…` (`CancelledError` from the later `close()`). |
| r12c | passes on `fa62332` (a guard for item 12's narrowing). Non-vacuous: on `d7fe6c0` (cut-off for every item) it fails, `condition never held`. |
| T-27, T-28 (rewritten) | pass on `fa62332`: they keep guarding the old rows with a genuine first-call marker. |

## P.6b.3 Gates

All commands ran in this session on `dd55c16` (the report commit adds only
this file). Run from outside the repository with `uv --directory`.

```
$ uv run --frozen pytest -q -p no:cacheprovider          # run 1
4015 passed in 459.58s (0:07:39)
rc=0
$ uv run --frozen python scripts/check_coverage.py
  96.11 %  src/aioloxone/transport/session.py  (statements 1182, missing 27)
  97.33 %  src/aioloxone/transport/supervisor.py  (statements 120, missing 1)
check_coverage: OK - all 62 modules are above 95.00 %.
rc=0
$ uv run --frozen pytest -q -p no:cacheprovider          # run 2
4015 passed in 437.12s (0:07:17)
rc=0
$ uv run --frozen mypy ; uv run --frozen ruff check ; uv run --frozen ruff format --check
Success: no issues found in 183 source files
rc=0
All checks passed!
rc=0
184 files already formatted
rc=0
$ uv run --frozen prek run --all-files
check yaml...................................................................................Passed
check json...................................................................................Passed
check toml...................................................................................Passed
check for broken symlinks....................................................................Passed
check for added large files..................................................................Passed
detect private key...........................................................................Passed
fix end of files.............................................................................Passed
trim trailing whitespace.....................................................................Passed
ruff check...................................................................................Passed
ruff format..................................................................................Passed
Detect hardcoded secrets.....................................................................Passed
mypy --strict................................................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG).......................Passed
guard parity (scripts/guard/* against PARITY.sha256).........................................Passed
agent files in sync with AGENTS.md...........................................................Passed
agent files meta test........................................................................Passed
provenance gate (report-only until WP-R R.3).................................................Passed
pytest (fast subset, no network).............................................................Passed
rc=0
$ PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml \
  PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
rc=0
$ cd ~/github/wt/gate-int/ha-loxone-miniserver && \
  PYTHONPATH=~/github/wt/P.6/aioloxone/src uv run --frozen pytest -q -p no:cacheprovider
472 snapshots passed.
2195 passed, 7 skipped, 7 warnings in 417.50s (0:06:57)
rc=0
```

Similarity is **0 flagged**. The 18 citation hits are the same as in §4:
`git diff --stat fa62332..HEAD -- tests/meta tests/r3` is empty. The
integration suite is fully green against this branch (2195 passed; the
shutdown test of §4 passes), with the integration checkout untouched
(`2a06779`, `git status` clean before and after).

Each of the five commits also passed the repository's pre-commit hook
(full test run included). One intermediate integration run, against the
`d7fe6c0` + `4d01710` state in a scratch copy, failed six
`tests/platforms/test_weather.py` tests: the cut-off for every item kept
the forecast table from the weather entity that subscribes after the first
table. `d9a6a5b` narrowed it to state values (R-12c); the weather and entry
tests then passed (62 passed), and the full run above is green.

## P.6b.4 Not done, and why

* Item 14 (suggestion): T-3/T-4's compatibility guards and T-23's grouping
  are unchanged; the per-test failures on `fa62332` are in P.6b.2 instead.
* The §4 question on the shutdown test is answered by item 3's library fix
  and needs no integration change.
* No owner patch: no protected path was needed (`supervisor.py`,
  `session.py`, the docs and the tests are all agent-editable).

## P.6b.5 For the owner

`docs/contract.md` gained three sentences beyond the CG-P6-1 ruled text: the
log line's content, the state-value cut-off at subscribe time, and
`connect()` delivering the login's `TokenChanged`. They are listed in
`docs/spec/contract-pending.md` under CG-P6-1, "P.6b addendum". None moves
a public name or signature. The cut-off restores for state values what
0.1.0's inline delivery did.
