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


---

# P.7b — fix round on the Codex review

* Brief `~/github/wt/opencode/P.7b-prompt.md`: fix items 1–9 of the Codex
  review `~/github/wt/P.0/reports/P.7-review.md` (verdict FIX FIRST) on top
  of `34f19f4`. Each code item has a test that fails on `34f19f4` and passes
  after, under a time limit. Only commits were added; nothing was rebased,
  amended, reset or pushed.
* Clean room as above: no `legacy/`, PyLoxone or loxone-mac; no network, LAN
  or Miniserver. Every socket is the shipped `FakeMiniserver` on loopback,
  except one aiohttp-only loopback probe that measured the M4 boundary
  (§P.7b.3). Every `uv` command carried `--frozen`.
* The first round's work was read critically. Two of its mechanisms were
  replaced, not patched: the `structure_answer_marker` rule (it decoded the
  file on the event loop and compared the file's marker with itself), and
  the close-code test for a local oversize. `kill_token()` was rewritten
  around one lock boundary.
* P.6 lifecycle rules (transport §3.7, §4.4, §7.6) are untouched: there is
  still one bootstrap owner, one delivery queue and an awaited `close()`.
  The full `tests/transport/test_session_lifecycle.py` suite passes in both
  full runs below.

## P.7b.1 Items → commit → test

| # | Review item | Commit | Tests (all in `tests/transport/`) |
|---|---|---|---|
| 1 | m2: the file must carry the **announced** marker | `987496e` | `test_session_robustness.py::test_m2_a_file_with_another_marker_than_announced_fails_the_first_pass`, `::test_m2_a_live_recheck_never_applies_a_file_with_another_marker` |
| 2–3 | M7: the kill reports only an acknowledged kill, forgets every token, and the whole auth machine is serialised | `da13815` | `test_session_robustness.py::test_m7_a_kill_waits_for_a_running_refresh_and_kills_the_refreshed_token`, `::test_m7_a_kill_before_the_next_pass_authenticated_sends_nothing[close-1011]`, `[no-close-code]`, `::test_m7_a_pass_ending_mid_kill_frees_the_lock_for_the_next_pass`, `::test_m7_a_second_kill_sends_nothing_and_reports_false`, `::test_m7_a_refused_kill_reports_false_and_forgets_the_token`, `::test_m7_a_kill_before_connect_forgets_the_constructor_token` |
| 4 | m2: one decode, off the loop, every format the base accepted | `e2920ea` | `::test_m2_the_downloaded_structure_is_decoded_once_and_off_the_loop`, `::test_m2_every_structure_shape_the_parser_reads_still_loads[bom]`, `[capital-last-modified]`, `[leading-whitespace]`, and the helper vectors `::test_m2_ll_envelope_prefix_is_the_cheap_test[*]` and `::test_m2_refuses_file_request_reads_the_echo[*]` |
| 5 | M4: a local parser refusal is not a peer close 1009 | `b7e5a4b` | `::test_m4_the_local_parser_refusal_is_our_oversize_error[close-sent]`, `[close-write-failed]`, `::test_m4_a_peer_close_1009_is_the_miniservers_close`, `::test_m4_another_parser_error_is_a_connection_ending`, `test_supervisor.py::test_an_ordinary_close_reconnects_on_the_schedule[1009]` (restored to the base expectation: the flip carries 1009) |
| 6 | M8: connected time ends when the pass drops, before teardown | `3426531` | `::test_m8_the_connected_time_ends_before_the_teardown[below-minimum]`, `[above-minimum]` |
| 7 | m2: an explicit refusal of the file request fails at once | `e2920ea` | `test_session_failures.py::test_a_file_answer_that_is_not_the_structure_fails_the_pass[ll-refusal]` (now under a 10 s bound and asserting not `LoxoneTimeoutError`; the other two cases are tightened the same way) |
| 8 | M4 boundary and hardware-check wording stated as measured | `b7e5a4b` | `::test_m4_a_structure_above_the_old_bound_loads` (also asserts the new DEBUG byte-count line and that no content is logged) |
| 9 | tests synchronise on what they assert | `e2920ea` | `::test_m5_a_raising_store_write_during_a_live_recheck_keeps_the_session` (now waits for `StructureChanged`), `::test_m2_a_timed_out_commands_late_reply_never_answers_the_file_request` (new); the transposed vector ids went away with the helper they named |

### Item 1 (`987496e`)

`_load_structure` passed the downloaded body's own `lastModified` to
`_parse_matching`, so the comparison could never fail. It now passes the
version token's marker, as transport §3.4 always said. On a mismatch the
pass fails with `LoxoneConnectionError`; nothing is cached, saved, applied
or announced. Both bootstrap and a live re-check are tested.

### Items 4, 7 and 9 (`e2920ea`)

The pump no longer decodes a body while the file request is outstanding.
`rules.ll_envelope_prefix` (the `{"LL"` prefix test the base pump already
used) picks out envelopes. Only those are parsed on the loop, because they
are small:

* an envelope an outstanding command waits for resolves that command;
* an envelope whose `control` echoes the file request
  (`rules.refuses_file_request`) fails the request at once with
  `LoxoneConnectionError`, as the base did; the base test now asserts that
  it is not a timeout and runs under a 10 s bound;
* any other envelope is a late reply. It is logged as unsolicited and
  answers nothing, which is the review m2 fix the first round made.

Everything else goes to the waiter as it is. `_parse_matching` encodes and
parses it in one worker-thread call with `parse_structure`, so a BOM, the
`LastModified` spelling and the parser's `RecursionError` guard apply as at
the base. The `"LL"`-key rule of the first round is kept, read from the
parsed document's `raw` mapping without a second decode.
`structure_answer_marker` and `_is_structure_answer` are gone.

Item 9: the fake answers one socket's commands strictly in order, so a
timed-out command's late reply cannot reach the client inside a re-check's
file window end to end. The new test makes a command time out for real
(`command_timeout=0.5`, the fake stalled), opens the file window through
`_fetch_file`, starts a second command, and delivers the late reply, the
second command's reply and the file through the real pump
(`_FileWindow.deliver`). The late reply resolves nothing, the second
command gets its own reply, and the file then answers the window.

### Items 5 and 8 (`b7e5a4b`)

`WebsocketChannel.receive_loop` now reads the carrier aiohttp provides.
`WSMsgType.ERROR` with `WebSocketError.code == 1009` is this client's
refusal and ends the pass with `LoxoneProtocolError(reason="oversize-message")`,
whatever the final close code (1006 after a failed close write). A peer
close 1009 is a `CLOSE` and keeps `close_code=1009` and the close-1009 policy
row, as at the base.

Item 8 rewrote the wording. Transport §6.5, the `tuning.MAX_MESSAGE_SIZE`
comment, the CHANGELOG and LC-P.7-1 now state the measured boundary (below)
and no longer claim a margin. The base had no way to observe a file's size,
so the session now logs one DEBUG line per download,
`structure file downloaded: <n> bytes`, with the number only. That line is
added to the §9.1 log-point list, and LC-P.7-1's observation step points at
it.

### Item 6 (`3426531`)

`_pass` now samples the connected time as the first step of its `finally`,
before `_fatal_close` and the awaited `_finish_pass`/websocket close. The
test makes the websocket close take 2 s on the session's clock: 59 s
connected plus a 2 s close keeps the schedule advancing, and 61 s resets
it. Transport §7.3 says when the time ends. The CHANGELOG line now says
that 4004/4005 still reconnect at once, which predates P.7 and is kept.

### Items 2–3 (`da13815`)

* **One lock boundary.** `_auth_lock` now covers every input of the auth
  machine: token adoption and `machine.start()` in `_authenticate`, the
  `on_tick()` read in `_refresh_loop`, and the whole of `kill_token()`,
  including its failure handling and forgetting.
* **Bound to the pass.** `_send_kill` asks the machine for a kill only on
  the current pass once it has authenticated (`_pass_authenticated` and a
  live channel). A new socket before its key exchange never carries a
  `getkey`.
* **No deadlock.** The pass teardown takes no lock: `_finish_pass` fails
  every outstanding command, which ends a kill that waits on a dying pass's
  reply and releases the lock to the next pass's `_authenticate`. The test
  `::test_m7_a_pass_ending_mid_kill_frees_the_lock_for_the_next_pass`
  coordinates exactly that: the kill holds the lock on a held `getkey`
  reply, the pass ends, the next pass connects by password, and both tasks
  finish under the 40 s bound. `_fatal_close` stays outside the lock for
  the same reason. It is one synchronous step and cannot split another
  holder's transition.
* **Result.** `kill_token()` returns `True` only when `killtoken` was sent
  and answered `Code 200`. `_drive(..., watch="killtoken")` returns that
  reply. The docstring, transport §8.2, auth §4.8 and the CHANGELOG call
  this an acknowledgement, not a verified removal.
* **Forget.** `_forget_tokens()` runs in `finally` under the lock on every
  path. It clears the machine's copy (`forget_token()`), `session.token`
  and the constructor token not yet adopted.

## P.7b.2 Non-vacuity

### Red on `34f19f4`

The new tests were copied into a `git archive 34f19f4` tree in scratch and
run against that tree's `src` (`PYTHONPATH=src`). The two pure helpers do
not exist there, so their import was stubbed in that copy only.

```
$ PYTHONPATH=src python -m pytest -p no:cacheprovider -o addopts="-p no:aioloxone" -q \
    tests/transport/test_session_robustness.py tests/transport/test_session_failures.py tests/transport/test_supervisor.py
FAILED tests/transport/test_session_robustness.py::test_m4_a_structure_above_the_old_bound_loads
FAILED tests/transport/test_session_robustness.py::test_m4_the_local_parser_refusal_is_our_oversize_error[close-write-failed]
FAILED tests/transport/test_session_robustness.py::test_m4_a_peer_close_1009_is_the_miniservers_close
FAILED tests/transport/test_session_robustness.py::test_m2_a_file_with_another_marker_than_announced_fails_the_first_pass
FAILED tests/transport/test_session_robustness.py::test_m2_a_live_recheck_never_applies_a_file_with_another_marker
FAILED tests/transport/test_session_robustness.py::test_m2_the_downloaded_structure_is_decoded_once_and_off_the_loop
FAILED tests/transport/test_session_robustness.py::test_m2_every_structure_shape_the_parser_reads_still_loads[bom]
FAILED tests/transport/test_session_robustness.py::test_m2_every_structure_shape_the_parser_reads_still_loads[capital-last-modified]
FAILED tests/transport/test_session_robustness.py::test_m2_ll_envelope_prefix_is_the_cheap_test[envelope]
FAILED tests/transport/test_session_robustness.py::test_m2_ll_envelope_prefix_is_the_cheap_test[envelope-after-whitespace]
FAILED tests/transport/test_session_robustness.py::test_m2_ll_envelope_prefix_is_the_cheap_test[ll-key-not-first]
FAILED tests/transport/test_session_robustness.py::test_m2_ll_envelope_prefix_is_the_cheap_test[structure]
FAILED tests/transport/test_session_robustness.py::test_m2_ll_envelope_prefix_is_the_cheap_test[bom]
FAILED tests/transport/test_session_robustness.py::test_m2_ll_envelope_prefix_is_the_cheap_test[unparsable]
FAILED tests/transport/test_session_robustness.py::test_m2_refuses_file_request_reads_the_echo[echo]
FAILED tests/transport/test_session_robustness.py::test_m2_refuses_file_request_reads_the_echo[slashes]
FAILED tests/transport/test_session_robustness.py::test_m2_refuses_file_request_reads_the_echo[case]
FAILED tests/transport/test_session_robustness.py::test_m2_refuses_file_request_reads_the_echo[prefixed-echo]
FAILED tests/transport/test_session_robustness.py::test_m2_refuses_file_request_reads_the_echo[other-command]
FAILED tests/transport/test_session_robustness.py::test_m2_refuses_file_request_reads_the_echo[other-path]
FAILED tests/transport/test_session_robustness.py::test_m2_refuses_file_request_reads_the_echo[empty]
FAILED tests/transport/test_session_robustness.py::test_m8_the_connected_time_ends_before_the_teardown[below-minimum]
FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_waits_for_a_running_refresh_and_kills_the_refreshed_token
FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_before_the_next_pass_authenticated_sends_nothing[close-1011]
FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_before_the_next_pass_authenticated_sends_nothing[no-close-code]
FAILED tests/transport/test_session_robustness.py::test_m7_a_pass_ending_mid_kill_frees_the_lock_for_the_next_pass
FAILED tests/transport/test_session_robustness.py::test_m7_a_second_kill_sends_nothing_and_reports_false
FAILED tests/transport/test_session_robustness.py::test_m7_a_refused_kill_reports_false_and_forgets_the_token
FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_before_connect_forgets_the_constructor_token
FAILED tests/transport/test_session_failures.py::test_a_file_answer_that_is_not_the_structure_fails_the_pass[ll-refusal]
FAILED tests/transport/test_session_failures.py::test_a_file_answer_that_is_not_the_structure_fails_the_pass[json-not-a-structure]
FAILED tests/transport/test_session_failures.py::test_a_file_answer_that_is_not_the_structure_fails_the_pass[unparsable]
FAILED tests/transport/test_supervisor.py::test_an_ordinary_close_reconnects_on_the_schedule[1009]
33 failed, 72 passed in 59.18s
```

Every item fails for its own reason at `34f19f4`. Item 1 does not raise
(`DID NOT RAISE`) and the re-check never leaves `CONNECTED`. The decode test
finds decodes on the loop thread. BOM, `LastModified` and the LL refusal
fail at the 10 s bound (the old rule never hands them to the file waiter).
The local refusal with close 1006 and the peer 1009 are mislabelled; the
old-bound test lacks the new byte-count line. 59 s plus
a 2 s close resets the schedule. The tick and start run without the lock.
The kill answers `True` with nothing sent or a 503. The constructor token
is presented again (`authwithtoken`).

### Reverting each fix in the fixed tree

Each mutation was applied to a scratch copy of the fixed tree and the
matching tests were run. Every mutation is killed:

```
item1-own-marker
  FAILED tests/transport/test_session_robustness.py::test_m2_a_file_with_another_marker_than_announced_fails_the_first_pass
  FAILED tests/transport/test_session_robustness.py::test_m2_a_live_recheck_never_applies_a_file_with_another_marker
  2 failed, 59 deselected in 2.78s
item4-decode-on-loop
  FAILED tests/transport/test_session_robustness.py::test_m2_the_downloaded_structure_is_decoded_once_and_off_the_loop
  1 failed, 60 deselected in 0.30s
item7-no-refusal
  FAILED tests/transport/test_session_failures.py::test_a_file_answer_that_is_not_the_structure_fails_the_pass[ll-refusal]
  1 failed, 2 passed, 58 deselected in 10.28s
item5-close-code
  FAILED tests/transport/test_session_robustness.py::test_m4_an_oversize_structure_is_our_error_not_a_close
  FAILED tests/transport/test_session_robustness.py::test_m4_the_local_parser_refusal_is_our_oversize_error[close-sent]
  FAILED tests/transport/test_session_robustness.py::test_m4_the_local_parser_refusal_is_our_oversize_error[close-write-failed]
  3 failed, 3 passed, 55 deselected in 0.54s
item6-after-teardown
  FAILED tests/transport/test_session_robustness.py::test_m8_the_connected_time_ends_before_the_teardown[below-minimum]
  1 failed, 1 passed, 59 deselected in 0.38s
item3-tick-outside
  FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_waits_for_a_running_refresh_and_kills_the_refreshed_token
  1 failed, 60 deselected in 0.30s
item3-start-outside
  FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_before_the_next_pass_authenticated_sends_nothing[close-1011]
  FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_before_the_next_pass_authenticated_sends_nothing[no-close-code]
  FAILED tests/transport/test_session_robustness.py::test_m7_a_pass_ending_mid_kill_frees_the_lock_for_the_next_pass
  3 failed, 58 deselected in 0.38s
item3-unbound-kill
  FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_before_the_next_pass_authenticated_sends_nothing[no-close-code]
  1 failed, 1 passed, 59 deselected in 0.36s
item2-any-reply
  FAILED tests/transport/test_session_robustness.py::test_m7_a_refused_kill_reports_false_and_forgets_the_token
  1 failed, 1 passed, 59 deselected in 0.31s
item2-keep-ctor-token
  FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_before_connect_forgets_the_constructor_token
  1 failed, 60 deselected in 0.29s
```

One mutation first survived. Dropping the pass binding passed, because a
close 1011 already moves the machine to `IDLE`. The test was parametrised
with an ending that carries no close code (a garbage header), where the
machine stays `AUTHENTICATED`; the mutation now fails `[no-close-code]`.

Non-vacuous: reverting the announced-marker comparison fails `test_m2_a_file_with_another_marker_than_announced_fails_the_first_pass`;
reverting the off-loop decode fails `test_m2_the_downloaded_structure_is_decoded_once_and_off_the_loop`;
removing the refusal branch fails `test_a_file_answer_that_is_not_the_structure_fails_the_pass[ll-refusal]`;
reading the close code instead of the ERROR carrier fails `test_m4_the_local_parser_refusal_is_our_oversize_error[close-write-failed]`;
sampling after teardown fails `test_m8_the_connected_time_ends_before_the_teardown[below-minimum]`;
moving `on_tick`/`start` out of the lock fails `test_m7_a_kill_waits_for_a_running_refresh_and_kills_the_refreshed_token` / `test_m7_a_pass_ending_mid_kill_frees_the_lock_for_the_next_pass`;
dropping the pass binding fails `test_m7_a_kill_before_the_next_pass_authenticated_sends_nothing[no-close-code]`;
returning `True` for any reply fails `test_m7_a_refused_kill_reports_false_and_forgets_the_token`;
keeping the constructor token fails `test_m7_a_kill_before_connect_forgets_the_constructor_token`.

## P.7b.3 The M4 boundary, measured

An aiohttp server and client on loopback with the pinned aiohttp 3.14.5
sent one text message of `limit-1`, `limit` and `limit+1` bytes. The probe
script was a scratch file, not committed. Output:

```
limit=1000 n=999: TEXT 999 close_code=None
limit=1000 n=1000: ERROR 1009 close_code=1009
limit=1000 n=1001: ERROR 1009 close_code=1009
limit=67108864 n=67108863: TEXT 67108863 close_code=None
limit=67108864 n=67108864: ERROR 1009 close_code=1009
limit=67108864 n=67108865: ERROR 1009 close_code=1009
```

So a message is accepted only when it is strictly smaller than
`max_msg_size`. At 64 MiB the largest accepted message is 67,108,863
bytes, and the refusal is the `ERROR`/1009 carrier item 5 reads.

## P.7b.4 Gates

All on the final code commit `da13815`, in this session, from the
worktree with a clean `git status`. The first two runs are complete suites
with coverage measured.

```
$ uv run --frozen pytest -q -p no:cacheprovider          # run 1
4480 passed in 406.23s (0:06:46)
exit=0
$ uv run --frozen pytest -q -p no:cacheprovider          # run 2
4480 passed in 409.87s (0:06:49)
exit=0
$ uv run --frozen python scripts/check_coverage.py       # the rows this round touched
 100.00 %  src/aioloxone/protocol/auth.py  (statements 539, missing 0)
  99.02 %  src/aioloxone/transport/rules.py  (statements 80, missing 0)
  96.31 %  src/aioloxone/transport/session.py  (statements 1265, missing 27)
  97.37 %  src/aioloxone/transport/supervisor.py  (statements 122, missing 1)
 100.00 %  src/aioloxone/transport/tuning.py  (statements 26, missing 0)
  98.31 %  src/aioloxone/transport/websocket.py  (statements 152, missing 3)
check_coverage: OK - all 63 modules are above 95.00 %.
exit=0
$ uv run --frozen mypy
Success: no issues found in 190 source files
exit=0
$ uv run --frozen ruff check
All checks passed!
exit=0
$ uv run --frozen ruff format --check
191 files already formatted
exit=0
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
exit=0
```

The provenance gate ran inside `prek` (report-only) and passed. Each of the
five code commits also passed its own pre-commit hook. One first attempt at
`987496e` was stopped by a ruff E501 in a test comment and fixed; another
hit the lifecycle flake below.

## P.7b.5 Not done, and notes

* **Supervised re-acquisition after a kill** (the original M7 finding) is
  not prevented. The brief's items 2–3 do not ask for it, and preventing it
  would change the two-phase lifecycle. Transport §8.2 now says that the
  session stays supervised and that the caller closes it.
* **Full `prek run --all-files`** ran above (the reviewer had skipped it),
  including the report-only provenance gate.
* **Pre-existing flake.** `tests/transport/test_session_lifecycle.py::test_r2_concurrent_runs_share_one_first_pass_grace`
  (P.6) failed once inside the first commit hook's fast subset. Rerun alone
  on the branch with only item 1 applied, it failed 1 of 18 times, and 0 of
  12 times on the `34f19f4` copy, so its rate is low and it was not
  reproduced on the base. It passed in both full runs above. It does not touch the structure, kill or back-off paths
  changed here. It was not changed: it is outside this brief. The orchestrator
  may want a ticket.
* Python 3.13 was not run locally (the venv is 3.14.8); CI covers it.

## P.7c and P.7d

The two rounds after P.7b live in a separate file, `WP-P.7c.md`, and this is
the pointer the P.7c brief asked for.

* **P.7c** (`66470ab`, report `7ee7ab6`) fixes the two findings of
  `P.7b-review.md`: a whole-cipher `fenc` reply that arrived during a
  structure download was taken for the file, and `kill_token()` reported
  `True` for a reply that carried no `LL` envelope. Both are `src` fixes,
  both verified non-vacuous by reverting them, in `WP-P.7c.md` §P.7c.2.
* **P.7d** (same file, §P.7d) is the fix round for the re-review
  `P.7c-review-ds.md`. It changes no `src` behaviour: it adds the kill test
  the P.7c report had invented a name and a failure line for, rewrites
  `test_p7c_a_cipher_this_session_cannot_read_never_becomes_the_structure` so
  that it asserts what the client actually does, narrows `kill_token`'s
  docstring to the `LL` envelope, adds the missing `CHANGELOG` bullet, drops
  an owner-local path from the record and corrects the claims that did not
  match the code.

The P.7b record stays above in this file (§P.7b.1 to §P.7b.5): one branch, two
report files, and a third round that only edits the record.
