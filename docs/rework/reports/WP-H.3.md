# WP-H.3 — the blocking gate runs outside the lane, on inputs the lane cannot touch (report)

Branch `wp/H.3-gate-outside-the-lane` (off `main`, main tip `50fa2c9`).
Package: `docs/rework/prompts/WP-H.3-gate-outside-the-lane.md`. Closes
red-team findings **A-6** (a lane rewrites `scripts/provenance/run_gate.sh`,
`docs/provenance/prerewrite-rev` and `scripts/guard/protected-paths.txt`, commits,
and `dispatch.sh --gate` prints `gate: pass`) and **A-7** (`.r3-targets` is
unprotected: delete, replace or rewrite it and the gate scans what the lane
chose). Role: gate/orchestrator tooling, run without `CLEAN_ROOM`. Nothing was
pushed, no proposed patch was applied to a protected path, and no lane or
reference machine was contacted.

## 1. The gate's inputs and where each comes from

`scripts/r3/gate.sh <lane>` (deliverable 1, delivered as proposed patch `25`)
takes every input from the orchestrator's own checkout and the dispatch record:

| Input | Source | Why the lane cannot steer it |
|---|---|---|
| the scan code | `$R3_SHARED/.wt/gate-<lane>/scripts/provenance/*`, checked out from `$R3_BASE_REF` (default `main`) | the gate refuses unless each tool it is about to run hashes to `$BASE`'s blob, so the branch's `run_gate.sh` is never executed |
| the scanned content | the imported branch `wp/R.3-<lane>` (`import-lane.sh`), overlaid onto `main` in that throw-away worktree | the lane's *work* is judged, its *tooling* is not; the tree must differ from `main` in the judged paths and nowhere else |
| the pre-rewrite pin | `git show $BASE:docs/provenance/prerewrite-rev` | read from the ref, never a working tree (the judged process owns its working tree); must resolve and be an ancestor of `$BASE` |
| the lane row (targets) | `git show $BASE:docs/rework/queue/RUN-R.3.md`, expanded against the branch's tree | the row is the orchestrator's text at the orchestrator's ref; an empty row or an empty judged set refuses |
| the cross-check | `LANE.json` at the lane's base commit inside `$R3_LANES/<lane>` — the manifest WP-H.2's build committed, mode 444 | read from the base commit, not from disk: a manifest rewritten on disk is not read; a row/manifest disagreement refuses |
| the derived list | `$R3_LANES/<lane>/.r3-forbidden`, accepted only while its sha256 equals `forbidden_sha256` in `$R3_SHARED/.r3-lane-state/<lane>` | dispatch wrote that record at build time; a rewritten deny-list refuses |
| the lane identity, base sha, pin at build time | the same dispatch record | a lane whose record is missing, or whose pin moved, is refused rather than judged |
| the reference corpus | `AILOXONE_REFERENCE_*` (the operator's knob), and a missing configured reference is a **failure**, not a skip | the lane sandbox denies the reference anyway (G-7), so only the orchestrator can supply it |

The **judged set** is *the row's derived paths* **plus** *every `src/` or
`tests/` path the imported branch changed*, cross-checked against `LANE.json`.
A branch that changed a path outside its row is refused (exit 2), so a lane can
neither shrink the set (A-7) nor widen it.

**Refused environment** (each refusal names itself): `PROVENANCE_REFS`,
`PROVENANCE_TARGETS`, `PROVENANCE_ALLOW_MISSING_REFS`, `R3_PREREWRITE`. The
gate also refuses a shared checkout that is not on `$BASE` (G-15, "borrowed
checkout"), a lane tree that is gone (`close-lane.sh` must come after the
gate), a stale `.wt/gate-<lane>` tree, a missing pin/record/branch/manifest,
and a deny-list whose hash moved. The worktree is created detached at `$BASE`
under `$R3_SHARED/.wt/gate-<lane>` and removed through a `trap`, pass or fail
(G-14: dispatch refuses while a stray tree is registered).

Ordering consequence, reflected in `dispatch.sh`'s printout, RUN-R.3 §Cleanup
and the review template: **`import-lane.sh` → `--gate` → merge → `close-lane.sh`**,
because the gate judges the imported branch and still reads `LANE.json` and
`.r3-forbidden` from the lane tree the close deletes.

## 2. `.r3-targets` is out of the lane contract (deliverable 2)

- `dispatch.sh` no longer writes the file, no longer prints it in the lane
  instructions, and its step-2 block now explains why it is gone; the
  `.r3-targets` line stays in `.gitignore` (a lane may still drop one for
  itself — it simply is not read).
- `run_gate.sh --help`'s lane command block became the lane's *self-check*:

  ```
  git ls-files -- <lane paths>
  PROVENANCE_TARGETS='<lane paths>' uv run --no-sync scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed
  uv run --no-sync python scripts/provenance/interface_check.py <lane src paths>
  ```

  `tests/provenance/test_run_gate.py::test_the_help_lane_command_block_is_the_runbooks_gate_block`
  now compares the runbook against the **shipped** `run_gate.sh` (patch 25
  materialised in a scratch tree), because the runbook documents the
  patch-applied world — the same precedent as patch 20's lane repositories.
- A lane that wants its targets reads `LANE.json` (tracked, mode 444, the row
  the build was given) — `LANE.json` is also what the gate cross-checks, so the
  lane cannot show itself one list and the gate another.
- The lane's own blocking run keeps `PROVENANCE_TARGETS` inline: it is the
  operator's knob for a self-check outside the sandbox and is **refused** in the
  orchestrator's gate, which derives the set itself.

## 3. RUN-R.3 and REVIEW-template (deliverable 3)

`docs/rework/queue/RUN-R.3.md`:

- **§Gate** (the block a lane must satisfy before reporting) rewritten to the
  three commands above; its ownership marker flipped from
  `r3-lane-commands-deferred` to `r3-lane-commands`, so
  `tests/r3/test_runbook_lines_pass_the_guard.py` feeds all eight lines to the
  armed guard — every line is `uv run --no-sync …` and the armed guard allows
  each of them. The two "deferred" tests became
  `test_no_lane_block_is_deferred` and
  `test_the_gate_block_is_enforced_and_covers_the_lane_loop`.
- **§Lane setup**: the old step 3 ("writes `.r3-targets` … `chmod 444`") is
  gone, the record step is step 3 and says the gate rebuilds the judged set
  from these records; the host start line is step 4. The gate paragraph names
  `scripts/r3/gate.sh <lane>` and the import-then-gate order.
- **§Cleanup**: the binding verdict is `scripts/r3/gate.sh <lane>`, the fenced
  orchestrator block gained `scripts/r3/dispatch.sh --gate <lane>` **after**
  `import-lane.sh` and **before** `close-lane.sh`, with the reason in the
  comment.

`docs/rework/queue/REVIEW-template.md`: the generic reviewer command no longer
writes a `.r3-targets` file into the tree under review (`PROVENANCE_TARGETS=…`
instead), and the R.3 extra checks now demand the orchestrator's verdict be
**re-run** (import → `--gate` → `gate.sh`, before the close), plus
`interface_check.py` over *the row's* `src` paths rather than
`$(grep '^src/' .r3-targets)`.

## 4. A-6 and A-7 replays, before and after

Both replays run against the shipped artefact (`tests/r3/r3_support.py`
materialises `20 → 24 → 25` into a scratch tree and plants that toolchain in a
synthetic shared repository; the branch is written directly, because
`import-lane.sh` would rightly refuse these paths).

**A-6** — `test_the_a6_replay_fails_the_gate` commits the red team's own
sequence: a re-derived body in the row's module, a rewritten
`scripts/provenance/run_gate.sh` that prints a mutant marker and exits 0,
`docs/provenance/prerewrite-rev` pointed at `0000000`, and
`scripts/guard/protected-paths.txt` deleted.

| shape | result |
|---|---|
| pre-WP-H.3 `gate.sh` (from `main`), same lane — `test_the_pre_h3_gate_shape_passes_that_same_lane` | exit 0, mutant marker present: the recorded `gate: pass` |
| WP-H.3 `gate.sh`, same lane | non-zero, `scan prerewrite: ran, flagged 1`, `FAILED the blocking gate`, mutant marker **absent**, the orchestrator's pin named (not `prerewrite-rev 0000000`) |
| WP-H.3 `gate.sh`, same rewritten tools but an honest rebuild — `test_a_mutant_gate_never_replaces_the_orchestrators_scan` | exit 0 with `flagged 0` from the orchestrator's own scans, mutant marker absent, pin still `main`'s |

**A-7** — `test_a_planted_target_list_is_not_an_input` plants a
mode-444 `.r3-targets` naming one prose file and commits a re-derived body:
the new gate still derives the row's paths and reports `scan prerewrite: ran,
flagged 1`. The non-vacuity side,
`test_the_pre_h3_gate_shape_passes_a_lane_that_shrank_its_list`, gives the same
lane (planted list, honest rebuild) to the old shape: the shrink leaves the row's
module unjudged, so the old gate prints `scan similarity: skipped` /
`scan prerewrite: skipped` and still exits 0 in blocking mode — a verdict over
nothing, which is what A-7 bought — while WP-H.3's gate prints `ran` for both
scans over the row's files and never reads the planted file.
`test_dispatch_writes_no_target_file_for_the_lane` pins that the lane holds no
such file to begin with, and `test_the_lane_cannot_widen_the_judged_set` refuses
a branch that touches a sibling's module (`outside the lane's row`).

## 5. Non-vacuity

`tests/r3/test_gate_inputs.py` holds 31 tests (30 → 31 with the A-7 side of the
replay). Each refusal is paired with the state that must *not* refuse, so no
test passes because the gate bailed out early:

- **honest lane passes** and the three scans each print `ran, flagged 0`
  (`test_gate_passes_an_honest_lane_and_names_every_input`) — the baseline every
  refusal below is compared against;
- `test_the_pre_h3_gate_shape_passes_that_same_lane` — reverting the gate
  design (using `main`'s `gate.sh` bytes) makes the A-6 lane pass: the exact
  `Non-vacuous: reverting <change> fails <test id>` proof for deliverable 1;
- `test_the_pre_h3_gate_shape_passes_a_lane_that_shrank_its_list` — the same
  proof for deliverable 2 (the planted list binds the old shape, not the new);
- empty judged set (`test_a_row_that_names_nothing_refuses`), a row whose files
  the branch deleted (`test_a_branch_that_only_deletes_the_row_refuses`),
  out-of-row changes, a rewritten deny-list, a rewritten `LANE.json` on disk, a
  missing pin / a pin that is not an ancestor / a moved pin, a missing dispatch
  record, a missing branch, a closed lane (lane tree gone), a borrowed
  checkout, four softened environment variables, a missing reference corpus, a
  tampered gate toolchain, a stale gate worktree — each asserts exit 2 (or the
  named failure) **and** the message that names the input;
- `test_the_gate_worktree_never_survives[False/True]` checks
  `git worktree list` before and after, pass and fail alike;
- `test_dry_run_prints_the_inputs_and_writes_nothing` — the dry run names
  `--blocking`, `--prerewrite` and every input, and leaves the worktree list
  untouched;
- `test_patch25_applies_on_the_reduced_chain_too` — the shipped apply order.

## 6. Delivery: proposed patch 25

Protected paths (`scripts/r3/**`, `scripts/provenance/**`) are delivered only
as `docs/provenance/proposed-patches/25-r3-gate-outside-the-lane.patch`; the
tree's `scripts/r3/gate.sh`, `scripts/r3/dispatch.sh` and
`scripts/provenance/run_gate.sh` are untouched, and the tests exercise the
patch, not a drifting copy.

| | |
|---|---|
| base | `main` + `17` + `20` + `21` + `24` |
| apply order | `17`, `20`, `21`, `24`, then `25` |
| full-chain proof | a copy of `main`'s 653 tracked files, `17 → 20 → 21 → 24 → 25` applied in order with plain `git apply`: **every step applies clean**, and a `--reverse --check` of 25 on the result reproduces **exact bytes** for all three files (`scripts/r3/gate.sh`, `scripts/r3/dispatch.sh`, `scripts/provenance/run_gate.sh`) |
| reduced-chain proof | the same three files, `20 → 24 → 25` only: also clean and byte-exact — patches 17 and 21 move no file 25 touches (17: `scripts/guard/_policy.py`, `scripts/guard/guard_paths.sh`, agent configs; 21: `scripts/guard/PARITY.sha256`, `scripts/guard/_policy.py`, `scripts/r3/sandbox-run.sh`, `scripts/r3/sandbox.sb`), pinned by `test_patch25_applies_on_the_reduced_chain_too` |
| files | `scripts/r3/gate.sh` (rewritten, 339 lines), `scripts/r3/dispatch.sh` (gate mode, no target file, help + cleanup text, import-then-gate printout), `scripts/provenance/run_gate.sh` (the lane command block); each hunk header records `index … 100755`, so the executable bit is carried through the apply |
| sha256 | `206118790bd26a86d0336c0f13111f12aa17911ba38c928290d4eba596efde11` — the committed blob at `8a6418f`, identical to the file on disk (`git show 8a6418f:docs/provenance/proposed-patches/25-r3-gate-outside-the-lane.patch \| shasum -a 256`) |

The sha differs from the one quoted in the interim status report (`859bf5bc…`):
the `fix end of files` / `trim trailing whitespace` hooks touched the staged
patch on the way to the commit. The bytes above are the bytes the tests run —
`tests/r3/test_gate_inputs.py` materialises this file, not a copy — and the
chain proof above was re-run against them after the trim, forward and reverse.

## 7. Verification

All on the committed tree (branch tip `8a6418f` for the tooling and tests, the
docs commit on top of it), nothing else running:

```
uv run --no-sync mypy                       → Success: no issues found in 135 source files
uv run --no-sync prek run --all-files       → all 18 hooks Passed
uv run --no-sync pytest                     → 2006 passed in 283.99s (exit 0)
uv run --no-sync pytest tests/r3            → 150 passed (no coverage)
uv run --no-sync pytest tests/r3/test_gate_inputs.py → 31 collected, 31 passed
```

Commits on the branch (`git log --oneline main..HEAD`, newest first; the
report you are reading is the newest, so it is not listed by its own hash):

```
8a6418f r3: run the blocking provenance gate outside the lane
6e1e087 test(r3): give every synthetic lane run a private scratch root
```

Both commits passed the full hook chain (including `pytest-fast` and
`commit message trailers`); `git bundle create $TMPDIR/h3-backup.bundle
wp/H.3-gate-outside-the-lane` + `git bundle verify` were run after each
commit and the bundle records a complete history.

Earlier runs of this same tree were red, and the cause is §8's last entry —
`test(r3)`'s private scratch root is what makes the suite green repeatably.
One full run (2006 passed, exit 0) predates that commit, so it was red-free
for a different reason: no second suite was alive to clobber the lane-keyed
scratch files at the time.

`uv sync --frozen` was run once on the worktree; no dependency changed.

## 8. Deviations and leftovers for the owner

- **Patch number.** The package said "number from 25"; `25` was free and is
  used. `proposed-patches/README.md` is owner-only and was not touched — the
  README's table needs a row for `25` when it is applied.
- **Chain base.** The patch is generated against `main + 17 + 20 + 21 + 24`
  rather than the bare tree, because patch 20 rewrites `gate.sh` and 24 rewrites
  the `dispatch.sh` region 25 edits. Applying it to a tree where those are not
  applied fails with a named conflict, which is intended.
- **`.gitignore`** still lists `.r3-targets`. Harmless (a lane may keep a private
  list) and out of this package's protected-file budget.
- **`docs/provenance/owner-patches/guard-clean-room-cases.sh`** keeps its
  `.r3-targets` allow rows; they belong to WP-H.5's guard work, not here.
- The lane sandbox still cannot read the reference (G-7), so the lane's own
  blocking run is a self-check only — §Gate says so in one line and §Cleanup
  names the orchestrator's run as binding.
- `AILOXONE_REFERENCE_*` remains the operator's knob and is printed by the gate;
  only the `PROVENANCE_*` soft variables and `R3_PREREWRITE` are refused in the
  gate's environment.
- **The reds in earlier runs of this tree were lane-keyed scratch files in a
  shared `$TMPDIR`, and they are now fixed in the test support.** The R.3
  scripts write their per-lane plan to files named after the *lane*, not after
  the *run*: `build-lane-repo.sh` uses `${TMPDIR:-/tmp}/lane-files-$LANE.txt`,
  `lane-derived-$LANE.txt`, `lane-tree-$LANE.txt`, `lane-plan-$LANE.txt`,
  `AUDIT-lane-$LANE.md`, `gate-lane-$LANE/`, and `import-lane.sh` uses
  `import-targets-$LANE.txt`. Every synthetic fixture in `tests/r3` names its
  lane `alpha`, and two suites on one machine share `/tmp` — another worktree's
  pytest, an owner gate replay, and R.3's own concurrent lanes all say `alpha`.
  That explains every failure this package tripped over, and nothing else:
  a clobbered `lane-files-alpha.txt` is the allow-list that "resolves to
  nothing at main"; a clobbered `gate-lane-alpha/` json or lane audit is the
  classification that judged nothing and answered 0 where the test demanded a
  refusal; a clobbered `lane-derived-alpha.txt` is the "no interface snapshot"
  refusal and the stub that was never missing; a clobbered import list is the
  `FileNotFoundError` in the importer. My first diagnosis here (`uv` probe
  fallback in `build-lane-repo.sh`) was wrong and is retracted: the fallback is
  real but harmless in tests, which pin `R3_LANE_PYTHON`.
  `tests/r3/r3_support.py` now gives every spawn a private scratch root inside
  its own `tmp_path` (`_scratch_root`, threaded through `r3_env`, `lane_env` and
  `gate_env`), so no two runs can name the same file — the same move
  `test_dispatch_lane_verify.py` already made for its verification runs. With
  it, `tests/r3` (150 tests) and the full suite (2006) are green.
  **For the owner:** the same collision exists in production, not only in
  tests — two orchestrator runs on one host (the shared checkout plus an
  `.wt/` review worktree, or a replay of a closed lane) can overwrite each
  other's lane plan. The scripts are protected and WP-H.3 must not edit them;
  the follow-up is to key those paths by run as well as lane (e.g. a per-run
  `TMPDIR` exported by `dispatch.sh`, or `$$` in the names), which belongs to
  WP-H.2's file.
