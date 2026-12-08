## P.7c. Items → commit → test

The P.7c round fixes the two findings of `P.7b-review.md` on
`wp/P.7-session-robustness` (head `c2a4264`). One commit carries the fixes,
their tests, the spec wording and the CHANGELOG (`66470ab`). The test-only
intermediate commit that the brief's "fail first" order asked for
(`9338a71`) never became a commit: the worktree's commit hook refused it. The
red-first proof was taken from a pinned copy of the final test module instead
(P.7c.2), which is stronger than a git-level split because it proves that no
later edit softened an assertion. `66470ab`'s body still says "the tests came
first in the previous commit"; that sentence is false and is corrected in
P.7d rather than rewritten (history is not amended).

### Item 1 (Major) — a whole-cipher `fenc` reply inside the file window

**Shared Modules** (read-only survey).

* **The finding.** `_file_window` (`session.py:1772` at `c2a4264`) hands any
  text that does not start with `{"LL"` to the file waiter. A real Miniserver
  encrypts a whole `fenc` reply as one base64 cipher of the envelope ([O]
  LC-R.2a-1), so such a body has no `{"LL"` prefix: a `secured_command` or
  `secured_details()` answered during a download was taken for the structure,
  the command timed out and the download failed the pass. The reviewer's
  probe (a) measured exactly that at `c2a4264`; `34f19f4`'s
  `_is_structure_answer` had routed it correctly.
* **The design.** `rules.opens_a_document(text)` — the new pure helper: does
  the body open a JSON document (first character past a BOM and whitespace
  is `{`)? A structure file and an `LL` envelope both do; a base64 cipher and
  a body that opens nothing do not. In `_file_window`, a `TextReply` that
  opens no document is first tried as a whole-cipher `fenc` reply
  (`_whole_fenc_reply`, the existing helper `_route_text` uses, which only
  decrypts when an `fenc` command waits and a session key exists). If it
  decrypts to an LL reply it is routed with `_resolve(..., decrypted=True)`
  and the window stays open. A body that decrypts to nothing — the shape
  measured here, where no `fenc` command is outstanding and there is nothing
  to decrypt it for — goes to the file waiter unchanged, exactly as `c2a4264`
  handed it there: the request completes with that text and `_parse_matching`
  refuses it off the loop, so the pass fails at once instead of waiting out
  `FILE_TIMEOUT`. Everything that opens a document takes the unchanged
  `34f19f4` →`c2a4264` path: the `{"LL"` envelope branch (a matched reply, the
  file refusal of P.7b item 7, a dropped late reply, review m2), then
  `waiter.set_result` for the file, which `_parse_matching` decodes once off
  the loop (P.7b item 4). The four P.7b file-window tests are unchanged and
  green.

  *Corrected in P.7d (P.7c re-review, Major 2).* This paragraph first said
  such a body "is dropped as unsolicited — the handling it had before 34f19f4
  — rather than kept as the file: `_decode_matching` would accept a text that
  is not base64 as the document". Three claims of that sentence are wrong: the
  body is not dropped, `set_result` receives it as before, and
  `_decode_matching("bm90…", "x")` returns `None` — a text that is not JSON
  never becomes the document. The shipped design is the one the P.7b review
  prescribed ("otherwise keep `set_result`, so the `[unparsable]` file answer
  still fails at once") and the one `docs/spec/transport.md` §3.4 states; only
  the claims were wrong, and no `src` line changed in P.7d.

**Changed:** `src/aioloxone/transport/rules.py` (`opens_a_document`, its
`__all__` entry and the module docstring), `src/aioloxone/transport/session.py`
(`_file_window` and its docstring, the import), `docs/spec/transport.md` §3.4
("What answers the file request").

**Tests** (`tests/transport/test_session_robustness.py`):

* `test_m2_a_whole_cipher_fenc_reply_inside_the_window_answers_its_command` —
  the fake runs with `fenc_whole_reply=True`; a real `secured_command` is in
  flight, its `getvisusalt` answer is delivered through the real pump as one
  base64 cipher while `_FileWindow` is open. The salt is read and accepted,
  so the secured command puts its own encrypted `ios` on the socket, the
  window is still open, the file body then answers it, and the secured write
  ends in its own timeout (the stalled fake never answers it).
* `test_m2_opens_a_document_reads_the_prefix` — eight vectors (structure,
  whitespace, BOM, envelope, cipher, text, empty, array).
* `test_p7c_a_cipher_this_session_cannot_read_never_becomes_the_structure` —
  a base64 body under identifier 0 that opens no document, with no `fenc`
  command outstanding, reaches the file waiter unchanged: the request then
  completes with that cipher text and `_parse_matching` refuses it at once.
  *Corrected in P.7d (Major 2).* This bullet first said the body "does not
  settle the file waiter"; it does, exactly as on `c2a4264`, and the test's
  `assert not window.request.done()` could not observe either reading — see
  P.7d.

**Failing before:** on `c2a4264` (and the test-only commit `9338a71`) the
first test fails with `AssertionError: condition never held` — the `ios` is
never sent because the `getvisusalt` cipher went to the file waiter — and the
pinned failure is `LoxoneTimeoutError` on the secured command, the
reviewer's probe (a). The other two are green there (they pin the
unchanged and the newly correct behaviour); `opens_a_document` has no
pre-fix equivalent and the third test fails alone with the `c2a4264` window
and only the helper present.

**Non-vacuous:** reverting `_file_window` to `c2a4264` fails
`test_m2_a_whole_cipher_fenc_reply_inside_the_window_answers_its_command`
(see P.7c.2).

### Item 2 (Minor) — a bare-JSON body is no `killtoken` acknowledgement

**The finding.** `_send_kill` returned `_code_of(reply) == 200`, and
`_code_of` maps every `BareJson` to 200. A body without an `LL` envelope
that the router settles on the kill's `killtoken` was reported `True`,
though the docstring and the CHANGELOG promise `True` only for a
`Code 200` acknowledgement.

**Changed:** `session.py`, `_send_kill`:
`return isinstance(reply, LLResponse) and reply.code == _CODE_OK`.
`docs/spec/transport.md` §8.2 says the same ("`Code 200` inside an `LL`
envelope"), and the CHANGELOG entry says it now.

**Tests:**

* `test_m7_a_kill_answered_without_an_envelope_is_no_acknowledgement` — the
  fake's own answer to `killtoken` is replaced, on its one open websocket and
  through the real pump, by `{"probe": "not an acknowledgement"}` (a
  `_KillConnection` wrapper; the fake's reply is held back, the test's body is
  sent in its place). The kill reports `False` and still forgets the token.
* `test_m7_a_kill_answered_by_an_ll_reply_without_code_is_no_acknowledgement`
  — the reviewer's probe (b2) shape: an `LL` object whose envelope carries no
  code (`{"LL": {"control": "jdev/sys/killtoken", "value": ""}}`). The test
  asserts what `parse_ll` makes of it before it reaches the kill: an
  `LLResponse` whose code is `0` (§6.7: a present control makes the reply
  decidable), **not** a bare JSON object, so code `0` is no acknowledgement
  and the kill reports `False`. *Corrected in P.7d (Major 1).* This bullet
  first claimed the body parses as bare JSON and "covers the `"LL" in raw`
  guard path", which is a `_decode_matching` guard, not a router path; the
  name it gave had no test behind it at all. The sibling test below was added
  in P.7d because this shape alone does not exercise the `isinstance(reply,
  LLResponse)` guard — reverting the guard leaves it green (P.7d).
* `test_m7_a_kill_answered_by_ll_keyed_bare_json_is_no_acknowledgement`
  (added in P.7d) — the shape in which that guard is the whole answer:
  `{"LL": null, "control": "jdev/sys/killtoken"}`, a body that carries an
  `LL` key but no usable envelope, which `parse_ll` reads as a `BareJson`
  (§6.3) and `_code_of` reads as `200`. The kill reports `False`, and
  reverting the guard turns it into `True`.
* `test_p7c_a_file_body_carrying_an_ll_key_never_becomes_the_structure`
  (P.7b minor 3) — `_parse_matching` refuses a structure-shaped document
  that parses with the announced marker but carries an `LL` key; removing
  `"LL" in structure.raw` fails it and nothing else.

**Failing before:** on `c2a4264` the first test and the `LL`-keyed bare-JSON
test both fail with `assert True is False` (the body is reported as
acknowledged). The `LL`-reply-without-code test passes there as well: its
`False` comes from the code, not from the guard. All three pass with the fix.

**Non-vacuous:** reverting `_send_kill` to `c2a4264` fails the first and the
`LL`-keyed bare-JSON test (P.7c.2); the `LL`-reply-without-code test is a
regression test for the code path, not for the guard.

### How the red run was measured

 For the non-vacuity proof the worktree's
module files were replaced for the duration of a run by `c2a4264`'s
`session.py` and `rules.py`, plus a three-line stand-in for
`opens_a_document` (`text.lstrip("\ufeff \t\r\n").startswith("{")`, which
is the helper's own implementation) so the module imports. The measured
results:

* the two item tests against that source: `2 failed`, one with
  `AssertionError: condition never held` (item 1: the `ios` is never sent
  because the `getvisusalt` cipher went to the file waiter, the reviewer's
  probe (a)), one with `assert True is False` (item 2);
* the same two tests against the branch source (fixes in): `2 passed`;
* the worktree's test module against the fix: `57 passed`.

They ran under pytest from inside the worktree: a test module run outside
pytest does not apply its `filterwarnings` mark. The module files were
restored from a checksummed copy after each run, and `git diff` was checked
to be the fix alone before the commit. The worktree's commit hook twice
restored a `session.py` that was not the worktree's current one (a fast
subset started while the intermediate commit was still uncommitted, and its
restore step wrote its own version back); every run reported here was
repeated after a checksum check of the two module files.

## P.7c.1 Not done, and notes

* **No public API change.** `opens_a_document` is a `transport.rules`
  helper, not re-exported by `transport/__init__.py`; no public name,
  signature or exception changed. The CHANGELOG states both user-visible
  fixes.
* **Leftover from P.7b.** `_decode_matching` encodes a `str` body with
  `document.encode()`, which raises `UnicodeEncodeError` for a lone surrogate
  (a body that opens a document but is no structure and holds a surrogate).
  It predates this branch's changes (the same line was there before
  `c2a4264`), is outside both findings, and was not changed.
* **The bare-body test reaches the fake's internals**: the `_KillConnection`
  wrapper swaps the fake's one open websocket's `send_str` so the test's body
  goes out where the fake's `killtoken` answer would, and the
  minor-3 test calls `session_module._parse_matching` directly. Both are test
  seams, not the fake's public knobs (the transport conftest's rule), and
  they read only: nothing in `src/` or in `tests/fixtures/` changed for them.
  The alternative — a full end-to-end kill whose body is the oldest
  outstanding reply — needs a command order the fake does not expose: with
  the stall the bare body lands on the kill's `getkey` entry first, the auth
  machine refuses it, and the kill is never sent.
* Python 3.13 was not run locally (the venv is 3.14.8); CI covers it.

## P.7c.2 Non-vacuity

| Fix reverted | Test that fails | Observed |
| --- | --- | --- |
| `_file_window` back to `c2a4264` (the cipher goes to the file waiter) | `test_m2_a_whole_cipher_fenc_reply_inside_the_window_answers_its_command` | `AssertionError: condition never held`; the secured command's `LoxoneTimeoutError` |
| `_send_kill` back to `_code_of(reply) == _CODE_OK` | `test_m7_a_kill_answered_without_an_envelope_is_no_acknowledgement` | `assert True is False` |
| the same revert | `test_m7_a_kill_answered_by_ll_keyed_bare_json_is_no_acknowledgement` (added in P.7d) | `assert True is False` |
| the same revert | `test_m7_a_kill_answered_by_an_ll_reply_without_code_is_no_acknowledgement` | **passes** — its `False` is the envelope's code `0`, not the guard (corrected in P.7d; this row first claimed the failure above, for a test that did not exist) |
| `_file_window` back to `c2a4264` | `test_p7c_a_cipher_this_session_cannot_read_never_becomes_the_structure` | **passes** — the behaviour for this shape is unchanged by the fix; the row that claimed a proof here is corrected in P.7d |
| `"LL" in structure.raw` dropped from `_decode_matching` | `test_p7c_a_file_body_carrying_an_ll_key_never_becomes_the_structure` | `148 passed` → `1 failed` in `tests/transport/` with the guard dropped (`540 passed` before the test existed) |

## P.7c.3 Gates

All run in this session on the final tree with this report in place. Each
block is the last line of the command as it printed; the source is the same
tree in both suite runs.

```
$ uv run --frozen pytest -q                # run 1, complete suite, coverage measured
4492 passed in 413.68s (0:06:53)
$ uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 63 modules are above 95.00 %.
$ uv run --frozen mypy
Success: no issues found in 190 source files
$ uv run --frozen ruff check
All checks passed!
$ uv run --frozen ruff format --check
191 files already formatted
$ PATH=.venv/bin:$PATH prek run --all-files
pytest (fast subset, no network).............................................................Passed
$ PROVENANCE_ALLOWLIST=<allowlist.toml>
  PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
  scan similarity: ran (1 of 3 refs), flagged 0
  scan citations: ran, flagged 18
```

`<allowlist.toml>` is the owner's similarity allowlist (`allowlist-final.toml`)
in the P.1 provenance directory outside this repository; it is named, not
path-spelled, because an owner-local absolute path does not belong in the tree
(P.7c re-review Minor 3).

Run 2 of the suite, with this report in the tree:

```
$ uv run --frozen pytest -q                # run 2
4492 passed in 407.76s (0:06:47)
```

The similarity scan flags 0: the three touched files (`rules.py`,
`session.py`, the test module) add no flagged window. The 18 citation hits
are pre-existing: 13 in `tests/r3/test_guard_patch21_false_positives.py`,
3 in `tests/r3/r3_support.py`, 1 in `tests/r3/test_guard_patch17.py` and 1
in `tests/meta/test_guard_budget.py`, the ones that name the term they
guard. None is in a file this round touched, and the branch's `P.7b.4`
records the gate as report-only. `PROVENANCE_JSON_DIR` was `/tmp/p7cprov`.

Notes on the hooks in this worktree, recorded because they shaped this run:

* The shared pre-commit hook of the repository points at another worktree's
  `prek` (`.../wt/P.5/aioloxone/.venv/bin/prek`), which is not executable
  here, so it falls back to `prek` on `PATH`. Every commit ran with this
  worktree's `.venv/bin` on `PATH`; no commit used a bypass flag.
* The commit hook began its fast subset while the tests-only commit was still
  uncommitted, and its restore step then wrote back a different `session.py`
  than the worktree had. That made "run the tests against the unfixed
  source" unreliable: one such run did run the fixed code. The red run and
  the non-vacuity proof in P.7c.2 were therefore measured the honest way: a
  pinned copy of the test module inside the worktree, run under pytest
  against the branch source and against `c2a4264`'s source, with the source
  restored from a checksummed copy after each run and `git diff` checked to
  be the fix alone.

The report is the last commit, so `git status` is clean at hand-off.

## P.7d. The P.7c re-review's items

Input `P.7c-review-ds.md` on `7ee7ab6` (FIX FIRST). That review confirmed both
P.7c fixes non-vacuous by reverting each `src` hunk; every item here is in the
*record*, in a test, or in a docstring. **No `src` statement changed in this
round.** The two `src` edits are prose — `kill_token`'s `Returns:` block and
one inline comment in `_file_window` — which is what the review asked for
("Do not 'fix' `src` to match the docstring"). The behaviour of the client is
byte-for-byte what `7ee7ab6` shipped.

### Major 1 — the test the report claimed but never existed

`WP-P.7c.md` named `test_m7_a_kill_answered_by_an_ll_reply_without_code_is_no_acknowledgement`
and pulled an "observed `assert True is False`" out of the air for it; no such
test existed. Two tests now do, and the record names what they measure.

The re-review's premise — and the brief's — was that `parse_ll` reads "an `LL`
object whose envelope carries no code" as a `BareJson`. Measured, that is true
of one shape and false of the other:

| Delivered body | `parse_ll` | `_code_of` | `kill_token()` |
| --- | --- | --- | --- |
| `{"LL": {"control": "jdev/sys/killtoken", "value": ""}}` | `LLResponse`, `code == 0` | 0 | `False` |
| `{"LL": null, "control": "jdev/sys/killtoken"}` | `BareJson` (§6.3) | 200 | `False` |
| `{"probe": "not an acknowledgement"}` (P.7c's) | `BareJson` | 200 | `False` |

An envelope with a control and no `Code`/`code` key is decidable, so §6.7 makes
it an `LLResponse` whose code is `0`, not a bare object. Only the second shape
reaches `_code_of`'s `200` default, and only there is `isinstance(reply,
LLResponse)` the whole answer. Hence two tests:

* `test_m7_a_kill_answered_by_an_ll_reply_without_code_is_no_acknowledgement`
  — the probe (b2) shape, with the §6.7 reading asserted in the test before the
  kill runs, so a later "simplification" of the parser to bare JSON is caught.
  Its `False` comes from the code, not from the guard; reverting the guard
  leaves it green, and the docstring says so.
* `test_m7_a_kill_answered_by_ll_keyed_bare_json_is_no_acknowledgement` — the
  shape the guard exists for: a body that carries an `LL` key but no usable
  envelope. It asserts `isinstance(parse_ll(body), BareJson)` and
  `_code_of(bare) == 200` before the kill, so the test states its own oracle
  instead of trusting the comment.

**Failing before**, with `_send_kill` reverted to
`return _code_of(reply) == _CODE_OK` in a `/tmp` copy of this tree:

```
FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_answered_without_an_envelope_is_no_acknowledgement - assert True is False
FAILED tests/transport/test_session_robustness.py::test_m7_a_kill_answered_by_ll_keyed_bare_json_is_no_acknowledgement - assert True is False
2 failed, 1 passed, 56 deselected in 0.46s
```

and the line, from the added test:

```
>           assert await _kill_reports(client, fake, body) is False
E           assert True is False
tests/transport/test_session_robustness.py:1170: AssertionError
```

The `1 passed` is `…by_an_ll_reply_without_code…`: the honest result, and the
reason that row was rewritten instead of being given a failure it never had.

`Non-vacuous: reverting _send_kill to _code_of(reply) == _CODE_OK fails tests/transport/test_session_robustness.py::test_m7_a_kill_answered_by_ll_keyed_bare_json_is_no_acknowledgement (assert True is False).`

### Major 2 — the test that could not fail

`test_p7c_a_cipher_this_session_cannot_read_never_becomes_the_structure`
delivered a base64 body into the window and asserted `not
window.request.done()`. `_FileWindow.deliver` (`test_session_robustness.py`)
awaits `_handle_message`, which never yields, so the request task cannot have
run its next step when the assert executes: `done()` is `False` under any
`src` — it passed on `c2a4264` as well.

The assertions now state what the client does: after `await asyncio.sleep(0)`
the request is done, `await window.request` is the cipher text itself (the
`c2a4264` path — no `fenc` command is outstanding, so there is nothing to
decrypt it for), and `_parse_matching(cipher, marker)` is `None` off the loop,
which is what fails `_load_structure` at once instead of after
`FILE_TIMEOUT`. The docstring, the item-1 design paragraph above, the test
bullet above and the `66470ab` body all claimed the body was "dropped as
unsolicited"; it is not, and `_decode_matching` never accepted it.

Two measurements, both in `/tmp` copies of this tree:

* **The item-1 fix removed** (`_file_window`'s cipher block deleted, the
  `c2a4264` body): `1 passed, 58 deselected`. The behaviour for this shape is
  the same with and without the fix, so this test cannot be the fix's proof
  and the record no longer says it is — `test_m2_a_whole_cipher_fenc_reply_inside_the_window_answers_its_command`
  is, and it still fails with `AssertionError: condition never held` (re-
  measured by the P.7c review on `7ee7ab6`).
* **The docstring's claim applied instead** — a body that decrypts to nothing
  returned as unsolicited, the `src` change the P.7c docstring implied:

```
>           assert window.request.done()  # the cipher is the file step's answer, exactly as on c2a4264
E           AssertionError: assert False
tests/transport/test_session_robustness.py:497: AssertionError
1 failed, 58 deselected in 0.40s
```

  The request then hangs until `FILE_TIMEOUT`, so the test is red on exactly
  the misreading it was written under.

`Non-vacuous: dropping the body instead of handing it to the file waiter (the P.7c docstring's claim) fails tests/transport/test_session_robustness.py::test_p7c_a_cipher_this_session_cannot_read_never_becomes_the_structure (AssertionError: assert False, on window.request.done()).`

The brief asked for a failure on the *item-1 revert* here. There is none to
have: that fix changes the routing only when an `fenc` command waits, and this
test deliberately has none. Inventing one would need a `src` change the review
forbids, or an assertion about something the code does not do — the defect
being fixed.

### Minors from the re-review

* **Minor 3** — the owner-local path is gone from P.7c.3: the gate line reads
  `PROVENANCE_ALLOWLIST=<allowlist.toml>` and a sentence names the file
  instead of spelling the path.
* **Minor 4** — `kill_token`'s public `Returns:` block now says `True` only
  when `Code 200` arrived **inside an `LL` envelope**, and lists an
  envelope-less answer among the `False` cases (the `_send_kill` comment
  already said it; the docstring a caller reads did not). The CHANGELOG bullet
  carries the same wording.
* **Minor 5** — `CHANGELOG.md` `## Unreleased` `### Fixed` gains a bullet for
  item 1's user impact: a command answered with an encrypted reply during a
  structure download is no longer taken for the file.
* **Minor 6** — the section the P.7c brief asked for is in `WP-P.7.md` now: a
  short "P.7c and P.7d" pointer to this report, with the branch's head and the
  shape of the record.
* **Nit 7** — `66470ab`'s body claims a tests-first commit that never existed
  ("The tests came first in the previous commit", whose parent is the docs
  commit `c2a4264`). History is not amended; the false sentence is recorded in
  the P.7c intro above and here.
* **Nit 8** — the inline comment in `_file_window` no longer claims a body
  that opens no document and no cipher "goes on to the routing below, as
  `34f19f4` did it". For that body the routing below is `waiter.set_result`,
  which is what `c2a4264` did; the comment says that now, and why dropping it
  instead would leave the download to time out.

### P.7d.1 Gates

Every gate ran in this session with `uv run --frozen --no-sync`, and each
block is the last line the command printed. The suite (both runs), coverage,
mypy, ruff and the provenance gate ran on this tree with the P.7d section
written; the docs-only edit that recorded their output is the change after
them. `prek run --all-files` ran last, with the report complete.

```
$ pytest -q -p no:cacheprovider        # run 1, complete suite, coverage measured
4494 passed in 428.35s (0:07:08)
$ python scripts/check_coverage.py
check_coverage: OK - all 63 modules are above 95.00 %.
$ mypy
Success: no issues found in 190 source files
$ ruff check .
All checks passed!
$ ruff format --check .
191 files already formatted
$ prek run --all-files
provenance gate (report-only until WP-R R.3).................................................Passed
pytest (fast subset, no network).............................................................Passed
exit=0
$ PROVENANCE_ALLOWLIST=<allowlist.toml> PROVENANCE_JSON_DIR=/tmp/p7dprov \
  PROVENANCE_TARGETS="src tests" scripts/provenance/run_gate.sh
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
```

Run 2 of the suite, with this report in the tree:

```
$ pytest -q -p no:cacheprovider        # run 2
4494 passed in 412.97s (0:06:52)
```

The two runs are 4492 + the two tests added here. The similarity scan flags 0,
which is what the brief asks for; the 18 citation hits are the same
pre-existing ones P.7c.3 lists (13 in
`tests/r3/test_guard_patch21_false_positives.py`, 3 in `tests/r3/r3_support.py`,
1 in `tests/r3/test_guard_patch17.py`, 1 in `tests/meta/test_guard_budget.py`),
none in a file this round touched, and the gate stays report-only. The JSON
reports are in `/tmp/p7dprov`.

Python 3.13 was again not run locally (the venv is 3.14.8); CI covers it.
