# WP-P.7 — session robustness (build)

* Branch `wp/P.7-session-robustness`, made from `main` right after the P.6
  merge (`5182b3b`). Nothing was rebased, amended, reset or pushed.
* Goal (brief `~/github/wt/opencode/P.7-prompt.md`): fix review findings
  **L-M4, L-M5, L-M7, L-M8, L-m1, L-m2** of
  `~/github/wt/P.0/reports/aioloxone-review.md`, every one with a test that
  fails on the branch base and passes after, the P.6 lifecycle rules
  (`docs/spec/transport.md` §3.7, §4.4, §7.6) intact, the spec updated where
  behaviour changed, `CHANGELOG.md` `## Unreleased`, and the full gate set.
* Clean room: `legacy/`, PyLoxone and loxone-mac were not opened. No network,
  LAN host or Miniserver was used; every socket is the shipped
  `FakeMiniserver` on loopback. Every `uv` command carried `--frozen`.
* Contract note: the brief said "do not touch `contract.py` or
  `redaction.py`". Neither source file was touched. The behaviour that changes
  for the `StructureStore` seam was written into `docs/contract.md` (`contract.py`
  is the typed surface; `docs/contract.md` is the consumer-facing text).

## 1. Commits and what each one changed

| Commit | Subject | Findings |
|---|---|---|
| `050db94` | `transport: make a session survive a bad cache, a big file and a flapping server` | L-M5, L-M4, L-M7, L-M8, L-m1, and m2's main path |
| `5b3fe82` | `transport: never take an LL envelope for the structure file` | m2, the one path base code already handled that a revert could still undo |
| `19ced1d` | `docs: state that an LL-keyed body is never the structure file` | spec, design note and CHANGELOG wording for m2 |
| this one | `docs: report the P.7 session-robustness run` | this report |

Design note: `docs/rework/design/P.7-session-robustness.md` (finding →
mechanism → fix → test, with the wrong readings each fix rejects).

### 1.1 L-M5 — a StructureStore exception never decides the session (`050db94`)

`_load_structure` called `store.load()` and `store.save()` unguarded. Two
guarded seams replace them, `_load_from_store` and `_save_structure`: each
catches `Exception`, logs at WARNING through the existing `_error_label` (the
exception **type** only, never its text, traceback or chain, per §4.4.4's rule
and because a consumer exception can carry a path), and continues without the
cache. `connect()` therefore raises only the §3.6/§3.4 error classes and a
supervised pass whose store fails keeps reconnecting. Spec: transport §3.4
("The store never decides whether the session lives") and §9.1 (the new log
point). `docs/contract.md` §`StructureStore` gained the consumer-facing
sentence.

### 1.2 L-M4 — the frame bound is sized for the file and a 1009 is ours (`050db94`)

* `tuning.MAX_MESSAGE_SIZE` 5 MiB → **64 MiB**, sized from the structure file
  (§3.4) with §10.4 as the table half. The largest file **ever observed** is
  **unknown**: no file size is recorded in this repository, so it is named
  **LC-P.7-1** in `LIVE-CHECKS.md` (open) and transport §6.5 says so.
* `WebsocketChannel.receive_loop` maps the socket ending on
  `WSCloseCode.MESSAGE_TOO_BIG` to
  `LoxoneProtocolError(reason="oversize-message")` whose message names the
  limit; `connect()` raises it, and the supervisor retries it as §7.4's 1009
  row. The message no longer says "the Miniserver closed the websocket" —
  aiohttp dropped it, not the device.

### 1.3 L-M7 — the kill takes the lock, forgets, and reports (`050db94`)

`kill_token()` now takes `_auth_lock` **before** asking the machine, returns
`bool` (`True` only when a `killtoken` went out), and discards the machine's
copy through a new pure input `AuthMachine.forget_token()` whenever no kill
could be sent — the `idle.kill-requested` / `failed.kill-requested` reading of
auth §4.10, which emits `TokenKilled` and builds no command. `_token_data` is
cleared in every case. Spec: transport §8.2 (rewritten) and auth §4.8 (one
added paragraph). Public signature change: `kill_token() -> None` becomes
`kill_token() -> bool`, which is additive for callers that ignore it and is
noted in `CHANGELOG.md`.

### 1.4 L-M8 — the back-off resets after a minimum connected time (`050db94`)

`PassEnding` gained `connected_seconds` (read on the session's one clock
between the `CONNECTED` flip and the pass ending); `Supervisor` gained
`reset_min_seconds` (`BACKOFF_RESET_MIN_SECONDS`, 60 s). A pass starts a new
outage — resetting the schedule, the once-per-outage flags and the §7.5 401
window — only after it stayed up at least that long. §7.4's
`reset_backoff` rows (close 4004/4005) still reset at once. Spec: §7.3 and §10.

### 1.5 L-m1 — an unchanged marker is neither parsed nor applied (`050db94`)

`_load_structure` compares the version token with the **applied** marker
first; equal, it reuses `self._structure`: no download, no parse, no apply, no
`StructureChanged`, and every `Control` object keeps its identity. Spec: §3.4.

### 1.6 L-m2 — only a structure-shaped body answers the file request (`050db94`, `5b3fe82`, `19ced1d`)

While the file request is open, a text body now answers it only when it is a
JSON object that carries no `"LL"` key; one pure helper,
`rules.structure_answer_marker`, draws the line and the parse step compares the
body's **own** `lastModified` with the version token. A late reply of a
timed-out command, an LL refusal, HTML or any other body is not the file, so it
can no longer end the pass through a parse failure. `5b3fe82` closed the one
loophole the main commit left (an envelope carrying structure-shaped keys).
Spec: §3.4 and §10.

## 2. Tests — `tests/transport/test_session_robustness.py`

Every awaited body runs under `asyncio.timeout(LIMIT)`, so a regression fails
inside its own limit instead of hanging. 17 test ids:

| Finding | Test id |
|---|---|
| M5 | `test_m5_a_raising_store_save_never_leaves_connect_raw`, `test_m5_a_raising_store_load_neither_fails_nor_surfaces`, `test_m5_a_raising_store_survives_a_supervised_change` (structure changed while disconnected, save fails, the session keeps reconnecting), `test_m5_a_raising_store_write_during_a_live_recheck_keeps_the_session` (the re-check's own save in the pass) |
| M4 | `test_m4_a_structure_above_the_old_bound_loads` (a 5 MiB + 64 KiB file), `test_m4_an_oversize_structure_is_our_error_not_a_close` (1 MiB above the bound: `LoxoneProtocolError`, `reason="oversize-message"`, the limit in the text, `close_code is None`) |
| M7 | `test_m7_a_kill_under_the_auth_lock_sends_the_kill_and_reports`, `test_m7_a_kill_without_a_socket_forgets_the_token_and_reports` (a dead socket, then a later `connect()` sends `getjwt`, never `authwithtoken`) |
| M8 | `test_m8_a_flapping_pass_never_resets_the_schedule` (four flaps: 0.75, 1.5, 3.0, 6.0 s), `test_m8_a_pass_that_stayed_connected_resets_the_schedule` |
| m1 | `test_m1_an_unchanged_marker_is_neither_parsed_nor_reapplied` (no `data` download, `parse_structure` never called, `structure is applied`) |
| m2 | `test_m2_an_envelope_carrying_structure_keys_never_becomes_the_structure` (the real file window `_fetch_file` opens, held open by `Fault.STALL`, answered through the framer and pump), `test_m2_structure_answer_marker_is_the_one_rule` (five vectors) |

Existing tests touched, each where its oracle encoded the defect rather than
the rule:

* `tests/transport/test_supervisor.py` — `test_an_ordinary_close_reconnects_on_the_schedule`
  now expects no close code on the 1009 flip; `test_two_hundred_reconnect_cycles_leave_nothing_behind`
  and `test_a_first_pass_401_then_success_connects_without_auth_required` let a
  pass stay up past `BACKOFF_RESET_MIN_SECONDS` before expecting a reset (their
  purpose is the soak and the 401 window, not the reset rule, which the new M8
  tests own); `test_a_connected_pass_starts_a_new_401_window` gives its
  connected ending `connected_seconds=BACKOFF_RESET_MIN_SECONDS`, because the
  §7.3 finding says a flap does not start a new window.
* `tests/transport/test_session_failures.py` — one assertion read the fake's
  **last** command, which a keepalive can own legitimately; it now asserts that
  exactly one `data` request went out, which is what the test's name means.

## 3. Non-vacuity

Two proofs, both measured in this session.

### 3.1 The tests on the branch base `5182b3b` (red first)

`git archive 5182b3b src` into a scratch directory, the new test module on
top (with `structure_answer_marker` stubbed to raise, since the helper does
not exist there), `PYTHONPATH` pointing at the base `src`:

```
$ pytest -q -p no:cacheprovider --no-cov tests/transport/test_session_robustness.py
FAILED test_m5_a_raising_store_save_never_leaves_connect_raw            OSError: disk full
FAILED test_m5_a_raising_store_load_neither_fails_nor_surfaces          RuntimeError: consumer text ...
FAILED test_m5_a_raising_store_survives_a_supervised_change             condition never held
FAILED test_m5_a_raising_store_write_during_a_live_recheck_keeps_the_session  condition never held
FAILED test_m4_a_structure_above_the_old_bound_loads                    LoxoneConnectionError: ... close=1009
FAILED test_m4_an_oversize_structure_is_our_error_not_a_close           LoxoneConnectionError: ... close=1009
FAILED test_m1_an_unchanged_marker_is_neither_parsed_nor_reapplied      AttributeError: module 'aioloxone.transport.tuning' has no attribute 'BACKOFF_RESET_MIN_SECONDS' (the test's own clock step)
FAILED test_m2_an_envelope_carrying_structure_keys_never_becomes_the_structure
        assert '{"LL": ...' .startswith('{"lastModified"')  -> False
FAILED test_m2_structure_answer_marker_is_the_one_rule[structure|no-marker|ll-envelope|unparsable|envelope-with-marker]
        NotImplementedError: absent on the base
FAILED test_m7_a_kill_under_the_auth_lock_sends_the_kill_and_reports   assert not True (requested under the lock)
FAILED test_m7_a_kill_without_a_socket_forgets_the_token_and_reports   assert None is False
FAILED test_m8_a_flapping_pass_never_resets_the_schedule               condition never held
FAILED test_m8_a_pass_that_stayed_connected_resets_the_schedule        condition never held
17 failed in 9.87s
```

All 17 fail on the base. Two of those failures are "the new constant/helper is
absent" (m1 and the m2 vectors), which is not a behavioural proof; §3.2 covers
both by reverting only the behaviour inside the fixed tree.

### 3.2 Reverting each fix in the fixed tree

A throwaway script (not committed) applied one textual revert per finding to
`src/`, ran that finding's tests, and restored the file; `git status` was
clean of `src/` changes afterwards. Measured:

| Revert | Fails |
|---|---|
| R-M5: the two guards removed (unguarded `load`/`save`) | `test_m5_a_raising_store_save_never_leaves_connect_raw`, `test_m5_a_raising_store_write_during_a_live_recheck_keeps_the_session` |
| R-M4a: `MAX_MESSAGE_SIZE` back to 5 MiB | `test_m4_a_structure_above_the_old_bound_loads` |
| R-M4b: the 1009 mapping removed | `test_m4_an_oversize_structure_is_our_error_not_a_close` |
| R-M7a: the kill asked outside `_auth_lock` | `test_m7_a_kill_under_the_auth_lock_sends_the_kill_and_reports` |
| R-M7b: `forget_token()` replaced by `pass` | `test_m7_a_kill_without_a_socket_forgets_the_token_and_reports` |
| R-M7c: `return sent` → `return None` | both M7 tests |
| R-M8: reset on `ending.connected` again | `test_m8_a_flapping_pass_never_resets_the_schedule` |
| R-m1: the applied marker compared away | `test_m1_an_unchanged_marker_is_neither_parsed_nor_reapplied` |
| R-m2-helper: the `"LL"` exclusion dropped from the helper | `test_m2_structure_answer_marker_is_the_one_rule[unparsable]` |
| R-m2-session: the session stops asking the router and accepts any LL body for the file | `test_m2_an_envelope_carrying_structure_keys_never_becomes_the_structure` |

Two reverts passed and are reported as such, not hidden:

* **R-m2-any-body** (`_is_structure_answer` accepts every text body again):
  passes, because the session also decides before it reaches that helper and
  because the helper's marker comes from the body's keys only, never from the
  message type. So the helper's return type cannot be tightened with a test of
  its own; it is covered through the pump tests above.
* **`test_m5_a_raising_store_load_neither_fails_nor_surfaces`** passes under
  R-M5 with two other M5 tests failing. On the base it fails (raw
  `RuntimeError`). It is kept as the log-hygiene half (type only, no consumer
  text) and its non-vacuity is its base failure, not a single-line revert; the
  guard's behaviour is proven by the two tests R-M5 fails.

Non-vacuous lines for the PR:

* `Non-vacuous: reverting the store guards fails test_m5_a_raising_store_save_never_leaves_connect_raw`
* `Non-vacuous: reverting MAX_MESSAGE_SIZE to 5 MiB fails test_m4_a_structure_above_the_old_bound_loads`
* `Non-vacuous: reverting the 1009 mapping fails test_m4_an_oversize_structure_is_our_error_not_a_close`
* `Non-vacuous: reverting the auth lock fails test_m7_a_kill_under_the_auth_lock_sends_the_kill_and_reports`
* `Non-vacuous: reverting forget_token() fails test_m7_a_kill_without_a_socket_forgets_the_token_and_reports`
* `Non-vacuous: reverting the connected-time condition fails test_m8_a_flapping_pass_never_resets_the_schedule`
* `Non-vacuous: reverting the unchanged-marker comparison fails test_m1_an_unchanged_marker_is_neither_parsed_nor_reapplied`
* `Non-vacuous: reverting the envelope exclusion fails test_m2_an_envelope_carrying_structure_keys_never_becomes_the_structure`

## 4. Gates

All commands ran in this session on `19ced1d` (the report commit adds only
this file), with `--frozen`, from the repository root.

```
$ uv run --frozen pytest -q -p no:cacheprovider          # run 1 (on 050db94)
4450 passed in 742.68s (0:12:22)
rc=0
$ uv run --frozen pytest -q -p no:cacheprovider          # run 2 (on 050db94, flakiness)
4450 passed in 761.33s (0:12:41)
rc=0
$ uv run --frozen pytest -q -p no:cacheprovider          # run 3 (on 19ced1d)
4452 passed in 750.45s (0:12:30)
rc=0
$ uv run --frozen pytest -q -p no:cacheprovider          # run 4 (on 19ced1d, the second full run)
4452 passed in 721.90s (0:12:01)
rc=0
$ uv run --frozen python scripts/check_coverage.py
  97.32 %  src/aioloxone/transport/rules.py  (statements 86, missing 2)
  95.28 %  src/aioloxone/transport/session.py  (statements 1248, missing 39)
  97.37 %  src/aioloxone/transport/supervisor.py  (statements 122, missing 1)
 100.00 %  src/aioloxone/transport/tuning.py  (statements 26, missing 0)
  98.30 %  src/aioloxone/transport/websocket.py  (statements 150, missing 3)
check_coverage: OK - all 63 modules are above 95.00 %.
rc=0
$ uv run --frozen mypy
Success: no issues found in 190 source files
rc=0
$ uv run --frozen ruff check
All checks passed!
rc=0
$ uv run --frozen ruff format --check
191 files already formatted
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
provenance gate (report-only until WP-R R.3)................................................Passed
pytest (fast subset, no network).............................................................Passed
rc=0
```

The first `prek run --all-files` (before `050db94`) passed with every hook
listed above; the second (after `19ced1d`) is the block pasted here. Every
commit's own hooks (including `commit message trailers`) ran and passed; no
`--no-verify`, `SKIP=` or `ALLOW_PROTECTED_EDIT` was used.

## 5. Questions and what was not done

* **L-m2, public helper (`rules.py`):** to make the strict reading testable
  on the base tree, the new public helper `structure_answer_marker` is
  imported at module level in the test, so COPYING that test file onto the base
  needs the import stubbed (the base red run in §3.1 does exactly that). The
  full non-vacuity proof is §3.2.
* **L-M8's 60 s:** a client policy, not a measured server rule (the review
  gives "for example 60 s"). No `LC-` entry is opened for it: nothing on
  hardware can confirm a client's own back-off.
* **L-M4's largest file:** unknown here; **LC-P.7-1** (open) names the helper
  and the observation. No hardware run was done or requested.
* **The 1009 flip** now carries no close code, also when the Miniserver itself
  sent 1009 (the two cannot be told apart; §6.5 says so).
* **`kill_token() -> bool`:** a return-value change on a public method. Callers
  that ignore the result are unaffected; `CHANGELOG.md` says what `True` and
  `False` mean. If the owner prefers an exception for "not sent", it is one
  branch in `kill_token()` and one line of spec.
* Not done, out of scope: the other review minors (m3, m4, m5, m7–m30),
  integrating the new `forget_token()` into LC-A.5-1's arm, and a CI run
  (nothing is pushed; the suite ran twice locally on CPython 3.14.8).
