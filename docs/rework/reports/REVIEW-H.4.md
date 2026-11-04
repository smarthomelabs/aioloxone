# REVIEW-H.4 — `wp/H.4-dispatch-and-runbook` @ `b3efeec`

## Verdict: **NOT MERGED**

One guard-weakening regression shipped inside patch 21 that no test on the
branch can see (finding 1). It is a one-hunk fix, but the artefact as
delivered must not reach the owner's apply queue.

Reviewer method note: this review was performed by direct reading of the
branch-tip bytes (patch-21/24 tests confirm the tree is unpatched). The
review session had no shell: every gate, chain apply and PARITY recompute is
marked **NOT RUN** below. The orchestrator's addendum at the end records
which findings were subsequently verified on disk.

## Findings (ranked)

1. **[CRITICAL] `docs/provenance/proposed-patches/21-r3-false-positives.patch:414-446`
   — patch 21 deletes the G-8 `file://` denial (`file_url_denied` in
   `scripts/guard/_policy.py`, added by owner patch 17) with no replacement,
   no deny pair, no test, and no mention in the report.** The hunk
   `@@ -2489,30 +2582,9 @@` removes the function and its call in `mode_path`;
   the new `mode_path` reads `raw = … _first(args, "file_path", "filePath",
   "path", "notebook_path")` — `url` is never judged, so on the final tree
   (17+20+21+24) the payload `mcp__chrome-devtools__navigate_page
   {"url":"file:///…"}` (the exact G-8 payload,
   `tests/r3/test_guard_patch17.py:124-142`) is **allowed armed**. Why nothing
   catches it: `test_guard_patch17.py` builds HEAD+17 only (no 21) so it stays
   green; the patched case script has no `file://` row (grep of the whole
   tree: the only `file_url_denied` references outside reports/tests are the
   deleted code itself); the report's allow/deny pairs don't include it.
   Contradictions it creates: `RUN-R.3.md:68-71` (owner checklist) still
   promises "the `file://` rule in `_policy.py`" on the applied tree, and
   `WP-G.1.md` / proposed-patches records call G-8 closed. Violates the
   package rule "Each fix comes with a deny case proving the same rule still
   denies" — this isn't a fix, it's an unannounced removal of a guard rule.
   **Fix: restore `file_url_denied` and its `mode_path` call in the patch
   (adapt the call site to the new body), regenerate the patch, and keep the
   `_policy.py` PARITY hash consistent.**

2. **[PROBLEM] `24-r3-dispatch-lane-verification.patch:46` — the shipped patch
   comment points the allow-list drift alarm at
   `tests/r3/test_dispatch_removal.py::test_the_allow_list_in_both_scripts_stays_identical`,
   which does not exist; the test lives at
   `tests/r3/test_dispatch_lane_verify.py:340`.** Report deviation 9
   (report:206-207) admits the named file never existed — yet the artefact
   the owner will read still cites it. Fix the comment in the re-rolled patch.

3. **[PROBLEM] `24-r3-dispatch-lane-verification.patch:196-198` — verifier
   fail-open gap: a file listed in `LANE.json` that is neither tracked nor on
   disk passes silently**
   (`if name not in tracked_names and (lane_root / name).exists()`). A build
   (or post-build `git rm -f`) that drops a promised Clean file or sibling
   stub while the manifest still lists it is a plan/tree disagreement that the
   block's own claim "LANE.json matching the tracked tree file for file"
   (patch comment, report:16-17, CHANGELOG) says must refuse. Not a
   body-smuggling hole, but the package demands refusal on **any** difference.
   One-line fix: drop the `exists()` condition (the untrack mutant at
   `test_dispatch_lane_verify.py:288-296` still trips it, since its file
   remains on disk).

4. **[PROBLEM][UNVERIFIED] `tests/r3/test_guard_patch21_false_positives.py:328-341`
   pins PARITY for `_policy.py` only — the new `guard_paths.sh` line
   (`21-r3-false-positives.patch:242-243`, `12898c71…`) is checked by no test
   on the branch**, and could not be recomputed (no shell). This hash asserts
   patch-17's moved-file bytes; if it is off, the `guard-parity` hook fails on
   the owner's applied tree and the whole chain stalls. Extend the test to
   hash **every** PARITY line against the `after` tree, and recompute before
   accepting patch 21.

5. **[SUGGESTION] `docs/rework/queue/RUN-R.3.md:101-103` vs patch 21 — the
   runbook claim "the defaults build their own throw-away *other checkout* in
   `$TMPDIR`" is wrong as delivered**: patch 21
   (`21-r3-false-positives.patch:64-81`) provisions `$primary/.wt/main`
   **inside the clone/primary** (trap-removed) and hard-fails without a local
   `main` or `origin/main`. A clean `git clone` has `origin/main`, so the pass
   claim holds, but the location and the failure mode are misdescribed in the
   orchestrator's checklist.

6. **[NIT] `docs/rework/reports/WP-H.4.md:32-33` — "feeds all seventeen of
   them to the armed guard" is a conflation: the `r3-lane-commands` block at
   `RUN-R.3.md:307-338` yields 9 commands; 17 is the module's total test
   count (9 parametrised + 8).** Report-accuracy only.

7. **[NIT] `24-r3-dispatch-lane-verification.patch:96-99` — the embedded
   python verifier defines a `git()` helper that is never called** (the
   docstring's "git ls-tree" fact was dropped from the implementation); `base`
   argv is used only in a message. Also `dispatch-lane-verify-$LANE.py` in
   `$TMPDIR` is never cleaned after success.

8. **[NIT] `tests/r3/test_dispatch_lane_verify.py:370-371` — the bash-3.2
   evidence test only checks the word "version" in `/bin/bash --version`;
   assert it reports 3.x or the 20-run proof silently degrades when macOS
   ships bash 5.**

9. **[NIT] `21-r3-false-positives.patch:73-74` — `PROVISIONED_BRANCH=0` set
   twice; `21-r3-false-positives.patch:55` —
   `${PROVISIONED_WT[@]+"${PROVISIONED_WT[@]}"}` outside quotes word-splits
   paths containing spaces.**

## Positives that decided non-findings (checked, not listed as good)

- Deliverable 2 (`3834305`): marker-enforcing structure test, verbatim feeding
  of lane lines to the armed `guard_bash.sh` with `CLEAN_ROOM` armed in the
  child only, `--no-sync`-removal deny proof, `git merge-base` still denied
  (`test_runbook_lines_pass_the_guard.py:345-388`) — a drifted runbook line
  fails parametrised `test_lane_line_passes_the_armed_guard` by construction.
  Non-vacuity is real in the static reading.
- Deliverable 1 refusals are genuinely mutation-driven (8 mutants incl.
  manifest/forbidden drift via the writable half only, audit-gone removes the
  tree too), every refusal asserts tree removal, dry-run skips verification,
  and the no-nested-`< <(`/no-nested-heredoc pin exists
  (`test_dispatch_lane_verify.py:329-337`); the added code uses one top-level
  heredoc + one `$(python3 …)`.
- Every A-15 allow has a paired deny in both the test module and the case
  script (`ls`↔body-lane `ls`, manifest-misnames-list↔stub-read deny,
  word↔`**/pyloxone_api/**`, cache dir↔`pyloxone-api/README.md`,
  `tag -l`↔`tag`/`tag v`/`tag -d`); `still_derived_body`'s directory branch
  fails closed when the manifest is absent or a path is unlisted.
- `pwd -P` normalisation has a real leak-mutant test
  (`test_sandbox_patch21_lane_resolution.py:243-265`), metadata-allow keeps
  sibling reads **and root listings** denied, legacy content stays denied.
- Rails: `scripts/r3/dispatch.sh`, `scripts/guard/**` and
  `docs/provenance/owner-patches/guard-clean-room-cases.sh` are **unpatched
  in-tree** (verified by absence of the patch markers);
  `proposed-patches/README.md` follows the owner ruling (rows 20/23 only;
  21/24 rows are the orchestrator's per the README); numbering does not
  collide (23 = H.1 present on disk, 22/22i reserved in the ruling quote).
  Secrets static-scan clean. CHANGELOG `## Unreleased` entry exists,
  user-impact voice, names both patches.
- Report vs disk: patch file names, touched-file lists (21: exactly 5 files;
  24: exactly `scripts/r3/dispatch.sh`), test-module names and per-module
  test counts (13/8/7, recount by reading) match the report.

## Gate numbers

**None — NOT RUN** (no shell in the review session). `uv run --no-sync pytest`
(1963 claim), `prek run --all-files`, `mypy`, `tests/r3` (107 claim),
case-script run, and the 20-run bash-3.2 loop must be re-run after the fix —
note that even a green branch run would not have caught finding 1.

## Chain-apply result

**NOT RUN** (no shell). `17→20→21→24` clean-apply onto `b3efeec`, sha256
`4b3df018…`/`ceea94b0…`, base `2b16485` = tip+17+20: unverified claims.
Applying 21 as delivered would install finding 1 — re-verify the chain
**after** the patch is re-rolled.

## Per-deviation ruling

| # | Deviation | Ruling |
|---|---|---|
| 1 | Deliverable 1 adapted (post-build lane-vs-plan refusal replaces moot removal-loop fix) | **Accept** — A-8's loop is gone with H.2's rebuild; the adapted property is the right one |
| 2 | Delivery as proposed patch 24, README row left to owner | **Accept** — matches the owner ruling in `proposed-patches/README.md` |
| 3 | Base = tip+17+20, order 17→20→21→24 | **Accept in principle**, contingent on chain re-verification (NOT RUN here) |
| 4 | PARITY `guard_paths.sh` fix riding patch 21 | **Conditional** — accept only after PARITY is recomputed against patched bytes (finding 4) |
| 5 | `Grep` pattern-as-word extra | **Accept** — same A-15 class, paired deny present |
| 6 | Legacy-node `file-read-data` re-allow | **Accept** — both directions tested |
| 7 | `pwd -P` of deny roots | **Accept** — measured leak + mutant test |
| 8 | Root listings stay denied | **Accept** |
| 9 | Test module named `test_dispatch_lane_verify.py` | **Accept** the name; the stale in-patch reference must be fixed (finding 2) |
| 10 | Whitespace-hook byte re-verification | **Accept in principle**, sha re-check NOT RUN |

## Required before re-review

Re-roll patch 21 with `file_url_denied` restored (finding 1), fix the in-patch
test pointer (finding 2), close the manifest-absent-file gap (finding 3),
extend the PARITY test to all lines and recompute (finding 4). Findings 5-9
are non-blocking.

**NOT MERGED.**

---

## Orchestrator addendum — disk verification (shell present, same night)

The review session had no shell; each finding was therefore re-verified by the
orchestrator against the patch bytes before dispatching the fix pass:

- **Finding 1 CONFIRMED.** All `file_url_denied` / `file://` lines in patch 21
  sit on `-` side only; patch 20 does not touch `file_url_denied` (0 hits);
  the in-tree `_policy.py` carries the rule only via owner patch 17
  (`docs/provenance/owner-patches/17-r3-window-mcp-and-sandbox.patch`,
  3 references incl. its own G-8 denial header); `WP-H.4.md` contains no
  mention of `file_url`, G-8 or `file://` — the removal is unannounced.
- **Finding 2 CONFIRMED** at `24-r3-dispatch-lane-verification.patch:46`.
  The report's "never existed in git history" claim itself verified true:
  `git log --all --diff-filter=A -- '*test_dispatch_removal*'` is empty.
- **Finding 3 CONFIRMED** at `24-r3-dispatch-lane-verification.patch:197`.
- **Finding 4 CONFIRMED structurally**: patch 21 rewrites both PARITY lines
  (`_policy.py` and `guard_paths.sh`); the branch test pins only
  `_policy.py`. Recompute still owed by the fix pass.
- Findings 5-9 accepted as written (not independently re-checked; all
  non-blocking).

Fix pass dispatched as WP-H.4 re-run 1 with findings 1-4 required and 5-9
included as cheap cleanups.
