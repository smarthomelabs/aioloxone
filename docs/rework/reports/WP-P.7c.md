## P.7c. Items → commit → test

The P.7c round fixes the two findings of `P.7b-review.md` on
`wp/P.7-session-robustness` (head `c2a4264`). One commit carries the fixes,
their tests, the spec wording and the CHANGELOG (`66470ab`). The test-only
intermediate commit that the brief's "fail first" order asked for
(`9338a71`, in the branch's history) could not be pushed through this
worktree's commit hook, so it never became a commit; the red-first proof was
taken from a pinned copy of the final test module instead (P.7c.2), which is
stronger than a git-level split because it proves that no later edit softened
an assertion.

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
  and the window stays open. If it decrypts to nothing it is dropped as
  unsolicited — the handling it had before 34f19f4 — rather than kept as the
  file: `_decode_matching` would accept a text that is not base64 as the
  document. Everything that opens a document takes the unchanged `34f19f4`
  →`c2a4264` path: the `{"LL"` envelope branch (a matched reply, the file
  refusal of P.7b item 7, a dropped late reply, review m2), then
  `waiter.set_result` for the file, which `_parse_matching` decodes once off
  the loop (P.7b item 4). The four P.7b file-window tests are unchanged and
  green.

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
  a base64 body under identifier 0 that opens no document and decrypts to
  nothing does not settle the file waiter.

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
  code. `parse_ll` reads it as a bare JSON object, so it covers the `"LL" in
  raw` guard path as well: the body is routed, the kill reads no code, and
  `False` is reported.
* `test_p7c_a_file_body_carrying_an_ll_key_never_becomes_the_structure`
  (P.7b minor 3) — `_parse_matching` refuses a structure-shaped document
  that parses with the announced marker but carries an `LL` key; removing
  `"LL" in structure.raw` fails it and nothing else.

**Failing before:** on `c2a4264` the first test fails with
`assert True is False` (the bare body is reported as acknowledged), the
second also (`True`). Both pass with the fix.

**Non-vacuous:** reverting `_send_kill` to `c2a4264` fails both (P.7c.2).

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
| the same revert | `test_m7_a_kill_answered_by_an_ll_reply_without_code_is_no_acknowledgement` | `assert True is False` |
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
$ PROVENANCE_ALLOWLIST=/Users/alexandergeeraerts/github/wt/P.1/prov/allowlist-final.toml
  PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
  scan similarity: ran (1 of 3 refs), flagged 0
  scan citations: ran, flagged 18
```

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
