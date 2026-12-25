# WP L.13 — the flaky first-pass grace test

Base `55dcb34` (`main`), branch `wp/L.13-flaky-grace-test`. No network, no hardware,
`uv run --frozen` throughout, `-p no:cacheprovider` for pytest. `pytest-randomly` is not
installed in this environment (only `pytest_asyncio`), so ordering was never a factor.

## The test and the symptom

`tests/transport/test_session_lifecycle.py::test_r2_concurrent_runs_share_one_first_pass_grace`
starts two `run()` calls on one client whose fake answers every `LL 401`, waits, then
asserts that exactly one `aioloxone-session` task exists and that `client.state` is
`CONNECTING` (the §7.5 first-pass window), closes, and requires both `run()` calls and all
session tasks to be gone.

Two different failures, about one run in two on a loaded machine:

1. `assert 0 == 1` on the task count — no session task at all at that moment.
2. `aioloxone.errors.LoxoneInvalidCredentialsError: ... code=401 reason=credentials-rejected`
   raised out of `await asyncio.gather(*runs)` after `close()`, from
   `src/aioloxone/transport/session.py:844`.

## Reproduction

Four CPU burners (`yes > /dev/null`), then the test 50 times in one loop, one pytest process
per iteration (`--no-cov`, `-p no:randomly`):

```
for i in $(seq 1 4); do yes > /dev/null & done
for i in $(seq 1 50); do uv run --frozen pytest -q -p no:cacheprovider --no-cov -p no:randomly \
  "tests/transport/test_session_lifecycle.py::test_r2_concurrent_runs_share_one_first_pass_grace" \
  || echo "FAIL $i"; done
```

Before, on the base revision: **29 failures in 50** — 27 of shape 1 (`assert 0 == 1`),
2 of shape 2 (the `LoxoneInvalidCredentialsError`). Alone, with no load, it passed every
time.

## Root cause

The wait was on the wrong thing, and the wrong thing is satisfied before the situation the
test is about even exists.

`tests/transport/test_session_lifecycle.py:996` (base) defined

```python
def _backing_off(clock: ManualClock) -> bool:
    return any(not future.done() for _, future in clock._sleepers)
```

"some sleeper on the manual clock is pending" — not "the supervisor is backing off". The
first pass opens the websocket before the `LL 401` arrives, and the websocket watchdog
immediately registers its 90 s read-timeout sleep on the *same injected clock*
(`src/aioloxone/transport/websocket.py:366`, `self._read_timeout = 90.0`
`src/aioloxone/transport/tuning.py:50`). So `eventually(_backing_off)` returned while the
first pass was still in flight — the diagnostic dump showed
`aioloxone-session ... session.py:1312 in _session_main` with `aioloxone-receive` and
`aioloxone-watchdog` alive and `clock.sleeps == [90.0]`, `_boot.outcome` still pending.

The `await settle()` that followed is 20 `asyncio.sleep(0)` rounds: loop ticks, not time.
The remaining work — the loopback login reply, the pass's teardown, the delivery marker,
the handoff — is real I/O plus a variable number of ticks, so under CPU load it landed in a
different place on every run:

- The pass task is *itself* named `aioloxone-session` (`session.py:887-889`, `_start_main`), so
  the count could read 1 while no supervisor existed yet: the oracle could pass for the wrong
  reason.
- The pass had ended but `run()` had not handed the 401 over yet: it sits between
  `boot.outcome.result()` and the `except` clause, awaiting the delivery marker at
  `session.py:846`. The pass task is gone and `_grace_first_pass` has not run, so the count
  reads 0 → shape 1 (27 of 29 failures).
- The test asserted and called `close()` before the second `run()` read the shared outcome.
  That `run()` then hits `if self._closed: raise` (`session.py:849-850`) and re-raises the
  pass's `LoxoneInvalidCredentialsError` from `session.py:844` → shape 2 (2 of 29).

So the outcome depended on wall-clock scheduling of loopback I/O, which is exactly the
reported flakiness.

### Not a library defect

Nothing in `src/` was wrong, and nothing in `src/` changed:

- `session.py:849-850` (`if self._closed: raise`) is §7.6: no supervisor may start after the
  close latch. Surfacing the pass's own error is the deliberate alternative, and the
  diagnostic confirms it only fired because the test closed before the second `run()` had
  read the outcome.
- `session.py:874-876` (`if self._graced is error: return`) is the "only the first runner
  hands it over" guard, and it is covered by the proof below.

`CHANGELOG.md` is untouched: no `src/` change, no caller-visible change.

## Fix

`tests/` only, three lines of behaviour plus one shared helper.

- `tests/transport/conftest.py`: new `supervisor_sleeping(client, clock, delay)`. True only
  when `client._supervisor.next_delay` equals `delay` **and** a sleeper with exactly that
  deadline is pending. It is false until the supervisor's first decision sets
  `next_delay`, so it can be used as an `eventually` predicate from the start. `Live.sleeping` now delegates to it (same behaviour, one
  implementation).
- `tests/transport/test_session_lifecycle.py`: `_backing_off` deleted. All three of its call
  sites wait on `supervisor_sleeping(client, clock, 1 * FACTOR)` — the supervisor's first
  window back-off, 1 s × the fixed 0.75 jitter — with a comment saying why any-sleeper is not
  the same predicate.

The four assertions the test makes are unchanged: exactly one `aioloxone-session` task,
`client.state is ConnectionState.CONNECTING`, `gather(*runs)` returns after `close()`, and no
`aioloxone-*` task is left. The new wait is strictly stronger than the old one: it also
requires that *the* supervisor, not a pass, is sleeping at the first window delay.

### Why this is deterministic and not merely rarer

The handoff is published in `_grace_first_pass` only after `run()` awaited the delivery
marker created in `_settle_boot` (`session.py:846`). The same marker resolves both `run()`
calls waiting on the shared outcome, and both then read that outcome before the supervisor
task can run its first `_decide`. So by the time a supervisor sleeps its scheduled delay,
both `run()` calls are provably past `boot.outcome.result()` and the `_closed` check, and are
parked on `self._done`. Nothing in that chain waits for I/O — only loop ticks — so `close()`
can no longer beat the second `run()`, and the task count can no longer be read from the pass
task. No sleep and no retry was added.

## After

Same loop, same four burners: **0 failures in 50**. The two sibling tests that shared the old
predicate, `test_r11_connect_and_run_judge_one_401_by_their_own_rule` (both parameters) and
`test_c2_a_connect_in_the_401_handoff_joins_the_bootstrap`, ran 30 times under the same load:
**0 failures in 30**.

## Non-vacuity

1. Reverting the synchronisation (restoring `_backing_off`) fails
   `tests/transport/test_session_lifecycle.py::test_r2_concurrent_runs_share_one_first_pass_grace`
   under load: 29 of 50 runs, with the two failures quoted above.
2. Removing the early return in `_grace_first_pass` (`session.py:874-875`) so every `run()`
   starts its own supervisor fails the test:
   `AssertionError: condition never held` — the second handoff starts a second pass instead of
   joining the one supervisor.
3. Removing the `RECONNECTING → CONNECTING` mapping pre-first-`CONNECTED`
   (`session.py:1481-1483`) fails the test:
   `assert <ConnectionState.RECONNECTING: 'reconnecting'> is <ConnectionState.CONNECTING: 'connecting'>`
   — the grace would be visible as a reconnect.

Each mutation was applied by hand, run, and reverted with `git checkout -- src/aioloxone/transport/session.py`;
`git status` shows only the two test files changed.

## Gates

| Gate | Tail |
|---|---|
| `uv run --frozen pytest -q -p no:cacheprovider tests/transport` | `10 files skipped due to complete coverage.` / `Coverage JSON written to file coverage.json` / `566 passed in 37.72s` |
| `uv run --frozen pytest -q -p no:cacheprovider` | `54 files skipped due to complete coverage.` / `Coverage JSON written to file coverage.json` / `4917 passed in 539.05s (0:08:59)` |
| `uv run --frozen python scripts/check_coverage.py` | `98.31 %  src/aioloxone/transport/websocket.py  (statements 152, missing 3)` / `check_coverage: OK - all 67 modules are above 95.00 %.` |
| `uv run --frozen mypy` | `Success: no issues found in 204 source files` |
| `uv run --frozen ruff check` | `All checks passed!` |
| `uv run --frozen ruff format --check` | `205 files already formatted` |
| `uv run --frozen prek run --all-files` (hard rule 12) | `mypy --strict ... Passed` / `protected files (owner-only list, licence, policy, released CHANGELOG) ... Passed` / `provenance gate (report-only until WP-R R.3) ... Passed` / `pytest (fast subset, no network) ... Passed` |

`src/aioloxone/transport/session.py` measures 96.22 % with 29 statements and 36 branches
missing, unchanged from the base revision: this work package added no executable code.

## Notes for the owner

- `open pass` sleepers are a general trap in these tests: an open pass keeps live sleepers
  on the injected clock (the keepalive and the read timeout), so "any pending sleeper" is a
  wrong predicate for "the supervisor is backing off". `test_r11` and `test_c2` only escaped it because they wait after the pass has
  ended; all three now use `supervisor_sleeping`.
- `run()` re-raising the first-pass error when `close()` latched during the handoff
  (`session.py:849-850`) is intended (§7.6), but it does mean a host that closes at shutdown
  while a 401 is in flight sees an exception from `run()` rather than a return. Recorded here
  as an observation, not a change request: no test assert depends on the other reading.
