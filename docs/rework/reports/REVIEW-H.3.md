# REVIEW-H.3 — the blocking gate runs outside the lane (round 1)

Branch `wp/H.3-gate-outside-the-lane` @ `e369bc5` (base `50fa2c9`), reviewed in
a detached worktree (`.wt/review-H.3`) of that tip. Package
`docs/rework/prompts/WP-H.3-gate-outside-the-lane.md`; report
`docs/rework/reports/WP-H.3.md`; red team
`docs/rework/reports/REVIEW-2026-11-04-lib-redteam.md` findings A-6, A-7.
Review role: gate tooling, no `CLEAN_ROOM` (the derived bodies are not what a
tooling review reads). Nothing pushed, no protected path touched, no reference
machine contacted beyond the read-only local `PyLoxone` checkout the gate uses
by design.

## Verdict

**MERGE-CANDIDATE.**

A-6 and A-7 are closed in substance, and closed non-vacuously: the binding
verdict now reads its scan code, pin, lane row, manifest and deny-list hash
only from the orchestrator's own ref, records and base-commit objects; every
replay of the red team's sequences that used to buy `gate: pass` exits non-zero
with a named reason, and every refusal was shown (by mutating the shipped
patch in a scratch clone) to fail its test when the guard is removed. One
MEDIUM finding — a wrong formula for the judged set in the review template's
own new checklist line, introduced by this branch — should ride the merge as a
one-sentence fixup or land before the first R.3 lane is reviewed (finding 1;
the error direction is safe: it produces reviewer false-alarms, never a miss).

## Gates — my measurements

| gate | report claims | my run | result |
|---|---|---|---|
| `uv run --no-sync pytest` | 2006 passed | 2006 passed in 286.14 s | reproduce |
| `uv run --no-sync mypy` | 135 files clean | `Success: no issues found in 135 source files` | reproduce |
| `uv run prek run --all-files` | 18 hooks | 18 hooks Passed | reproduce |
| `tests/r3` | 150 | 150 passed | reproduce |
| `tests/r3/test_gate_inputs.py` | 31 | 31 collected, 31 passed | reproduce |
| patch 25 sha256 | `206118790bd2…efde11` | identical at `6e1e087`, `8a6418f`, `e369bc5` and on disk | reproduce |

Chain proof, run myself in a scratch clone of `50fa2c9` (outside `~/github`,
`GIT_*` scrubbed): `17 → 20 → 21 → 24 → 25` with plain `git apply` — every
step clean; `--reverse --check --include=<file>` of 25 reproduces byte-exact
`scripts/r3/gate.sh`, `scripts/r3/dispatch.sh`, `scripts/provenance/run_gate.sh`
on the chain result. Reduced chain: fresh clone, `20 → 24 → 25` only — also
clean and byte-exact on all three, corroborating
`test_patch25_applies_on_the_reduced_chain_too` independently.

## Patch 25 discipline (and the H.4 lesson)

- Zero hunks outside `scripts/r3/gate.sh` (rewritten, 339 lines),
  `scripts/r3/dispatch.sh`, `scripts/provenance/run_gate.sh`; all three headers
  carry `100755`.
- Against patch 24's post-build verification block: the `@@ -488,30 +494,16 @@`
  hunk takes only the block's closing two lines (`rm -f "$verify_script"`,
  `fi`) as context and deletes the `.r3-targets` block that follows it. I
  diffed `dispatch.sh` before/after applying 25 on the chain: the §1b verify
  block (204 lines, through `rm -f "$verify_script"`) is **byte-identical** —
  25 composes with 24, it does not overwrite it.

## A-6 / A-7 replay against the patched tooling

The suite materialises the shipped artefact (`20 → 24 → 25`) and replays the
red team's own sequences; I read the replays and ran them, plus targeted
confirmations:

- **A-6** (`test_the_a6_replay_fails_the_gate`,
  `test_the_pre_h3_gate_shape_passes_that_same_lane`,
  `test_a_mutant_gate_never_replaces_the_orchestrators_scan`): the poison lane
  (mutant `run_gate.sh`, `prerewrite-rev → 0000000`, `scripts/guard` deleted,
  planted re-derived body) exits non-zero on the new gate with
  `scan prerewrite: ran, flagged 1`, the mutant marker **absent**, and `main`'s
  pin named; the same lane passes the pre-WP-H.3 shape (exit 0, mutant marker
  printed — the recorded `gate: pass`). Same poison + honest rebuild → exit 0
  from the orchestrator's own scans.
- **A-7** (`test_a_planted_target_list_is_not_an_input`,
  `test_the_pre_h3_gate_shape_passes_a_lane_that_shrank_its_list`): planted
  mode-444 `.r3-targets` naming one prose file is not an input — the new gate
  judges the row's files and flags the planted body; the old shape on the
  shrunk list prints `scan similarity: skipped` / `scan prerewrite: skipped`
  and **exits 0 in blocking mode** — the verdict-over-nothing that A-7 bought
  (run and green).
- **LANE.json rewritten on disk**
  (`test_a_rewritten_manifest_on_disk_is_not_read`): verdict unchanged — the
  gate reads the manifest from the lane's **base commit**, and the row/manifest
  cross-check reads `$BASE:RUN-R.3.md`. A disk rewrite is inert; detection of
  the tampering itself lives in `close-lane.sh`'s dirty check (finding 6,
  informational).
- **Dropped/moved pin**: missing pin on the orchestrator's ref → exit 2 "no
  pre-rewrite pin"; non-ancestor pin → exit 2; pin moved since dispatch →
  record mismatch refusal; a branch-rewritten `prerewrite-rev` is simply never
  consulted. Ran `test_a_missing_pin_refuses` explicitly: green.
- **Verdict inputs are all orchestrator-side** (gate.sh walkthrough): scan
  code = `$BASE` blobs, hash-checked against the ref before execution (also
  catches smudge-filter corruption of the worktree); pin via
  `git show $BASE:docs/provenance/prerewrite-rev`, never a working tree; row
  via `git show $BASE:RUN-R.3.md`; `.r3-forbidden` accepted only at the sha
  dispatch recorded at build; judged set = row ∩ forbidden ∪ branch
  src/tests changes; out-of-row change → exit 2; empty judged set → exit 2;
  four soft env variables refused by name; borrowed checkout (G-15), stale
  gate tree, missing record/branch/lane tree → refusal; worktree removed by
  trap on pass and fail (G-14).

## Kill tests (mutating the shipped patch in a scratch clone)

| mutation of 25 | consequence | test |
|---|---|---|
| remove the 5-line soft-env refuse loop (clean removal, parses) | softened env no longer refused at 2 — one run reaches the scan (exit 1) | `test_a_softened_environment_refuses` 4/4 red |
| remove the named missing-pin guard | the (still-existing, unnamed) downstream refusal answers instead — the self-naming contract breaks | `test_a_missing_pin_refuses` red |
| remove the `.r3-forbidden` sha guard | the gate proceeds over a lane-rewritten deny-list and answers exit 0 | `test_a_rewritten_deny_list_refuses` red |
| drift one word (`--report-only`) into the runbook §Gate block | help↔runbook pin trips | `test_the_help_lane_command_block_is_the_runbooks_gate_block` red |

All restored after (`git status` clean in the kill clone). Combined with the
paired "must not refuse" baselines in the module (`honest lane passes`,
`mutant + honest rebuild passes`), no refusal here passes because the gate
bailed out early.

## The runbook triangle

`tests/r3/test_runbook_lines_pass_the_guard.py` feeds all §Gate lines verbatim
to the armed guard (armed child only, marker flipped from
`r3-lane-commands-deferred`, `test_no_lane_block_is_deferred` now forbids
re-deferring); `test_run_gate.py::test_the_help_lane_command_block_is_the_runbooks_gate_block`
compares against the **materialised** `run_gate.sh` (patch 25 applied to
`HEAD`'s bytes in a scratch tree) — the patch-applied-world precedent set by
patch 20. Both modules green (26 tests); the word-drift above proves the pin
non-vacuous.

## Isolation commit `6e1e087`

Verdict: **real interference fixed, nothing hidden.** The diff allocates a
private scratch root per spawn (`_scratch_root` threaded through
`r3_env`/`lane_env`/`gate_env`, caller's explicit `TMPDIR` still wins) plus
fixture-world building for the gate tests; no assertion is removed or weakened
(the commit touches only `r3_support.py`, the patch file and the new test
module). Proof of the class, both directions:

- **Control on `50fa2c9`** (pre-isolation): two concurrent
  `pytest tests/r3/test_build_lane_repo.py tests/r3/test_import_close_lane.py`
  runs → **both red**, different victims per run (non-deterministic clobber:
  `test_winnowing_hit_in_a_clean_path_fails_the_build`,
  `test_byte_identical_body_in_a_clean_path_fails_the_build`,
  `test_valid_symlinks_land_as_links`) with report §8's exact signature
  (`REFUSED: the allow-list/derived filter failed` — a clobbered
  lane-keyed list).
- **Branch under three concurrent runs** (a scratch clone of `e369bc5`, all
  overlapping): 2× the three-module set (68 + 68, incl. the four named tests)
  and 1× full `tests/r3` (150) — **all green**.

## Provenance gate over the branch (reviewer measurement)

`PROVENANCE_TARGETS='<the 11 files the branch touches>' uv run --no-sync
scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed`:
`similarity: ran, flagged 0`; `prerewrite: ran, flagged 2`; `citations: ran,
flagged 17`; **exit 1**. Substance (finding 4): `tests/provenance/test_run_gate.py`
is flagged at base too (identical 130-line exact spans against its own
pre-rewrite ancestor — measured on `50fa2c9`: 11.98 % exact, same spans), so
it is pre-existing, not branch content; `tests/r3/test_gate_inputs.py` shows 2
exact boilerplate fingerprints (lines 152-153, a generic `subprocess` helper;
shape 0.77 % ≤ 1 %); the 17 citation hits are 14 CHANGELOG term hits on lines
79-290 (all pre-existing — the branch appends at 443+) and 3 `r3_support.py`
lines naming the synthetic reference path. No derived body anywhere; same
class and same exit the H.2 tooling review recorded and accepted
(`REVIEW-H.2.md`: flagged 1 + 15, exit 1). Not a blocker; see finding 4.

## Findings, ranked

1. **MEDIUM — `docs/rework/queue/REVIEW-template.md:87-88`**: the new
   checklist line says the gate's judged set "equals the row's **Clean files**
   plus the branch's `src/` and `tests/` **additions**". The delivered gate
   judges the row's **derived** paths (row ∩ hash-verified `.r3-forbidden`)
   plus **every** `src/`/`tests/` path the branch **changed** (modified files
   included; unchanged Clean row files are not judged; deleted row paths are
   named, not scanned — report §1, RUN-R.3:516 and gate.sh §5 all agree). No
   test pins this sentence, so it survived green. Consequence: the first R.3
   lane review that compares literally sees a mismatch against every honest
   lane (the rebuilt derived bodies are neither "Clean files" nor
   "additions"). Fix (one sentence, on this branch or as a merge-commit
   fixup): replace the clause with "its judged set equals the row's derived
   paths (the ones `.r3-forbidden` names) plus every `src/`/`tests/` path the
   branch changed, with the row paths the branch deleted named and left to
   review".
2. **LOW — commit boundaries**: `6e1e087` ("test(r3): … private scratch
   root") also carries the 494-line patch 25 and the 652-line
   `test_gate_inputs.py` (1146 of its 1348 added lines), while `8a6418f`
   ("r3: run the blocking provenance gate outside the lane") carries the
   runbook/template/test re-points but not the gate itself. Tree-correct and
   hook-green either way; only bisect-ability and message honesty suffer. If
   the merge squashes, note it; do not rewrite on a merge-candidate.
3. **LOW — stale pin wording, `docs/rework/queue/RUN-R.3.md:641`**: §Cleanup,
   rewritten in this branch, still calls the binding run "`dispatch.sh --gate
   <lane>`, with the HEAD pin"; the same branch's §Gate text says the pin is
   `main:docs/provenance/prerewrite-rev` read from the ref — the exact A-6
   distinction. Drop "(with the HEAD pin)".
4. **NIT — fixture-class gate flags on tooling branches** (see the gate
   measurement): the blocking form cannot reach exit 0 over tooling branches
   that (legitimately) name `PyLoxone` idioms or embed boilerplate matching
   pre-rewrite ancestors. Owner option: extend the `tests/provenance`
   citation-lint exemption class to `tests/r3` support code, or record per
   review as done here and in `REVIEW-H.2.md`. No action for this branch.
5. **NIT — `tests/r3/test_runbook_lines_pass_the_guard.py:297`**: the fixture
   lane still seeds `.r3-targets`, the file this package retired. Harmless for
   the classification tests (and consistent with the `guard-clean-room-cases.sh`
   rows WP-H.5 owns), but the next reader will ask; delete or comment when
   that fixture next moves.
6. **INFO — disk-rewritten `LANE.json` is inert, not refused** (verdict
   unchanged, exit 0 on an honest lane): by design — the gate reads the
   manifest from the base commit, so the tampering cannot steer the verdict,
   and the tampering itself is caught by `close-lane.sh`'s dirty check before
   the tree is retired. Report §1 states this exactly; noted only because a
   stricter "refuse on mismatch" was conceivable.
7. **INFO — production scratch-keying**: the lane-keyed (not run-keyed)
   `${TMPDIR:-/tmp}` plan files the isolation commit worked around remain in
   the protected scripts, honestly reported in §8 for WP-H.2's follow-up;
   `gate-r3-json-<lane>-$$` is PID-keyed and the `.wt/gate-<lane>` refusal
   serialises two gates on one lane, so the new script adds no new collision.

## Deviations ruled

| deviation (report §8) | ruling |
|---|---|
| chain base `main+17+20+21+24`, reduced-chain materialisation `20→24→25` | **Accept** — proven independently in scratch, both directions |
| README row for 25 left to the owner | **Accept** — matches the owner ruling in `proposed-patches/README.md` |
| `.gitignore` keeps `.r3-targets`; `guard-clean-room-cases.sh` rows left to WP-H.5 | **Accept** — declared, out of the protected-file budget |
| lane self-check keeps inline `PROVENANCE_TARGETS`; refused in the orchestrator's gate | **Accept** — the runbook §Gate says so in one line |
| `AILOXONE_REFERENCE_*` stays an operator knob | **Accept** — printed by the gate; a missing reference is a failure, not a skip |

## Non-vacuity proofs re-run here

`test_the_pre_h3_gate_shape_passes_a_lane_that_shrank_its_list` (old shape
exits 0 printing `skipped`, new shape runs both scans and never reads the
planted file) and `test_a_missing_pin_refuses` — both green; plus the four
mutations in the Kill-tests table above, each turning its guard's test red.

**MERGE-CANDIDATE** — with finding 1 fixed at merge or before the first R.3
lane review, and findings 2-3 as owner's taste.
