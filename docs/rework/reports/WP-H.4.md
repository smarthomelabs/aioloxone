# WP-H.4 — dispatch verifies the built lane; the guard stops crying wolf (report)

Branch `wp/H.4-dispatch-and-runbook` (off `main`, last main merge `e9446a7`).
Package: `docs/rework/prompts/WP-H.4-dispatch-and-runbook-agree.md`.
Closes red-team findings **A-14, A-15** and the dispatch-trust gap that
followed A-8 once WP-H.2 turned the removal into a build.
Status: complete on the branch; nothing pushed, nothing applied to a
protected path. Deliverable 2 landed earlier in `3834305` (runbook lines +
`tests/r3/test_runbook_lines_pass_the_guard.py`, 17 tests); this round adds
deliverables 1, 3 and 4.

## What changed

**1. `dispatch.sh` verifies the lane it is about to dispatch (proposed patch 24).**
After the builder exits, dispatch re-checks the built lane against the plan
before writing any orchestrator state: every planned row stub exists *and*
is tracked in the lane's single commit; `LANE.json`'s manifest lists exactly
the tracked files; `forbidden_sha256` in the manifest still names the
`.r3-forbidden` list on disk; no file outside the builder's allow-list. Any
disagreement refuses with exit 2, **removes the half-trusted lane tree**, and
leaves no orchestrator state. The tree's `--allow-empty` commit form is
already gone in the patch-20 code path (patch 20 dropped it); patch 24 adds
the explicit "stub missing / stub replaced by a body / smuggled file"
refusals. An empty lane is the extreme case of a missing stub and is refused.

The verifier is written as a python *script file* and run in a separate
invocation, because the macOS system bash 3.2 (3.2.57 here) cannot parse a
heredoc nested in `$( … )`; the added code carries no `< <( … )` either
(pinned by `test_verifier_script_carries_no_nested_process_substitution`).

**2. RUN-R.3** — done in `3834305`: every fenced lane command is spelled the
way the guard allows, and `tests/r3/test_runbook_lines_pass_the_guard.py`
feeds all seventeen of them to the armed guard.

**3. The A-14/A-15 false positives (proposed patch 21).** Guard side
(`scripts/guard/_policy.py`, delivered as a `git diff` against the post-17/20
bytes):

- A stubbed package directory read with `ls`/read is judged through the
  build manifest: trusted only while `LANE.json`'s `forbidden_sha256` names
  the `.r3-forbidden` list on disk; a drifted manifest earns the same refusal
  as a list rewritten under the manifest (the guard's own trust rule,
  mirrored).
- A pathless `Glob` is judged at its literal pattern root (and folded
  siblings), not the session root; `Glob` patterns stay locations, while a
  `Grep` `pattern` is judged as a **word** — the honest audit grep for the
  reference's name (`Grep PyLoxone docs/spec`) passes, while a location
  pattern naming the reference's layout (`**/pyloxone_api/**`) still denies.
- The `pyloxone` cache *directory itself* is a clean input
  (`pyloxone(?![\w.-])(?:/…)?`); anything deeper keeps denying.
- `git tag` is allowed only in its listing spelling (`-l`/`--list`); any
  mutation of tags stays denied.
- Case driver (deliverable 4, rides in the same patch):
  `guard-clean-room-cases.sh` takes `--repo`/`--primary` or
  `R3_CASE_REPO`/`R3_CASE_PRIMARY` instead of the hard-coded home layout,
  self-provisions its `$primary/.wt/main` worktree and local `main` branch
  (trap-removed), and maps `.wt/F.*` row paths to `.wt/*`.

Sandbox side (A-14, same patch):

- `file-read-metadata` re-allowed on the two root literals
  (`@R3_SHARED@/.wt`, `@R3_LANES@`) — path resolution stats every component,
  and denying a root that holds the lane made `uv run` die with
  `failed to canonicalize path …/.venv/bin/python3: Operation not permitted`
  inside a permitted lane. Content and *listing* of the roots stay denied
  (metadata is not data; sibling names stay hidden).
- The lane's own `legacy/` deny narrows from `file-read*` to
  `file-read-data` so `git status` can stat its tracked files, **plus** a
  `literal` re-allow of the legacy *node*: `git status` also enumerates the
  directory (untracked scan), and opening a directory is not reading a file.
  Files under `legacy/` (and nested directories) stay content-denied —
  tested in both directions.
- `sandbox-run.sh` renders `DENY_ROOT`/`LANES_RENDER` through `pwd -P`, like
  it already did for `@R3_LANE@`: Seatbelt matches literal prefixes, and the
  raw `/var` spelling of a resolved `/private/var` lanes root silently
  un-denied the sibling lanes (measured: a sibling `cat` passed the profile).

**4.** PARITY.sha256 gains the `guard_paths.sh` entry — patch 17 moved that
file without regenerating the parity list; without this fix the guard-parity
hook fails on any tree that carries patch 17.

## Delivery: protected paths ride the patches

`scripts/r3/**` and `scripts/guard/**` are protected; both artefacts are
proposed patches, generated against base `2b16485` = tip `e9446a7` **+ patch
17 + patch 20 applied** (scratch worktree, branch `p21base-17-20`).

| patch | sha256 | touches |
|---|---|---|
| `docs/provenance/proposed-patches/21-r3-false-positives.patch` | `4b3df018b375d2a0b4538c86f65272bf1a87a5c89d14ed76accb30135e16bf26` | `scripts/guard/_policy.py`, `scripts/guard/PARITY.sha256`, `scripts/r3/sandbox.sb`, `scripts/r3/sandbox-run.sh`, `docs/provenance/owner-patches/guard-clean-room-cases.sh` |
| `docs/provenance/proposed-patches/24-r3-dispatch-lane-verification.patch` | `ceea94b0969f6de0eb8bf17474dfdda98b444e7585d07a479f331bb6c5571ef1` | `scripts/r3/dispatch.sh` |

**Apply order: 17 → 20 → 21 → 24.** Chain apply re-verified byte-identical
on a fresh `HEAD` worktree after the repo's whitespace-trim hook had finalised
the patch files (the recorded shas are the final, trimmed bytes).
24 continues the proposed-patch numbering (23 is the last recorded row in
`docs/provenance/proposed-patches/README.md`; the README and the
`docs/provenance` table rows are the owner's edit — deviation 2).

## Tests (28 new; every refusal and every allow pinned separately)

- `tests/r3/test_dispatch_lane_verify.py` — **13**: happy path (row stubs
  present and tracked, `LANE.json` written, state recorded); a 30-module
  synthetic plan built end-to-end; eight refusals each driven by a mutation
  of the real built lane or the patched dispatcher (stub missing, stub
  replaced by a body, file outside the allow-list smuggled *before* the
  manifest, manifest losing a tracked file, tracked file untracked after the
  commit anchor, `forbidden_sha256`/list drift via the manifest half — the
  list itself is chmod 444 — audit gone, allow-list moved under the
  verifier); dry-run needs no verification; no nested process substitution
  in the added code; builder and dispatcher allow-lists stay identical;
  **twenty alternating build/refuse dispatches under `/bin/bash` 3.2.57**
  stay stable (10 builds, 10 refusals).
- `tests/r3/test_guard_patch21_false_positives.py` — **8**: before/after
  trees built from `git archive HEAD` + patches 17+20 (+21), guards armed in
  the child process only. Every test asserts the *precondition* that the
  unpatched guard had the hole, the patched allow, and the paired deny
  (body-lane `ls`, manifest misnaming the list, untouched bodies, reference
  layout as location, deep cache path, tag mutation). PARITY self-consistency
  and `git apply --reverse --check` pin the patch bytes.
- `tests/r3/test_sandbox_patch21_lane_resolution.py` — **7** (macOS only,
  skip-noted): the real `sandbox-run.sh` with patches 20+21 applied in a
  scratch copy. `realpath(3)` through libc (Python's `os.path.realpath`
  swallows the EPERM) resolves the lane's own interpreter under both the
  lanes root and the `.wt` root; sibling data and both root listings stay
  denied; `git status` is clean and silent while the legacy content stays
  unreadable; the raw `/var` spelling of the lanes root keeps the sibling
  denied; and the **non-vacuity mutant** — strip the `pwd -P` loop and the
  sibling leak returns.

Non-vacuity, one line each for the PR text:

- Non-vacuous: reverting the patch-24 verifier block fails
  `test_refuses_when_the_row_stub_is_missing` (and the other seven refusal
  tests, each with its own mutant).
- Non-vacuous: without patch 21, `test_untouched_bodies_are_still_bodies`
  and friends fail their explicit "the unpatched guard allowed it"
  preconditions on the 17+20 tree.
- Non-vacuous: stripping the `pwd -P` normalisation fails
  `test_the_normalisation_is_what_closes_it` (sibling `cat` passes the
  profile).
- Non-vacuous: the patched case driver against the *unpatched* guards fails
  exactly the six allow rows the patch fixes (`ls` of a stub-only package,
  stub read, pathless spec glob, `Grep PyLoxone docs/spec`, cache `cat`,
  `git tag -l`); before the roots fix it failed eight rows.

## Case-script evidence (deliverable 4)

Logs in `$TMPDIR/h4work/` (temp dir, not in the repo):

| run | result |
|---|---|
| unpatched script, scratch tree (old hard-coded roots) | 8 case rows wrong |
| patched script, scratch tree, roots from env | **0 wrong** |
| patched script vs UNPATCHED guards | 6 wrong — exactly the six allow fixes (non-vacuity) |
| full chain `17→20→21→24` tree | **341 ok, 0 wrong** |
| clean clone OUTSIDE `~/github` (scrubbed `GIT_*`) | **0 wrong** |
| owner layout via `--repo` on this worktree | 4 wrong — see caveat |

Caveat (documented, accepted): with `--guard-dir` pointing into a *different*
checkout, four enumeration rows (`rg`/`Grep` of the repo root and `.wt`)
follow the driver's roots while the guard resolves the walk against its own
checkout — mixed-tree runs disagree by construction. Any single consistent
tree (chain, clean clone) is 341/341; the owner's normal invocation
(`bash … --guard-dir scripts/guard` inside the fully patched tree) is in the
passing set.

## Verification

- `uv run --no-sync pytest` — **1963 passed** (coverage gates hold).
- `uv run --no-sync prek run --all-files` — **all hooks Passed** (incl.
  gitleaks, protected files, guard parity, fast tests).
- `uv run --no-sync mypy` — clean, 134 source files.
- `tests/r3/` alone: **107 passed**.
- Chain apply `17→20→21→24` onto a fresh `HEAD` worktree: clean, and the
  final patch bytes carry the legacy-node re-allow.
- Nothing contacted a Miniserver; all lane fixtures are synthetic;
  scratch clones lived outside `~/github` with `GIT_*` scrubbed; `_scratch/`
  drivers deleted before the commits.

## Deviations

1. **Deliverable 1 adapted, not omitted**: its wording targets the pre-WP-H.2
   "removal commit" world. WP-H.2 turned the removal into a lane *build*, so
   the check became post-build verification of the same trust property
   (refuse on any disagreement, including the empty/stubless lane).
   `--allow-empty` is gone in the patch-20 path the verifier lands on.
2. Deliverable 1 is **new proposed patch 24** (protected path). The owner
   adds the table row / README line (agents may not edit
   `proposed-patches/README.md`).
3. **Base includes patch 17** (not only 20): patch 17 moves
   `_policy.py`/`guard_paths.sh`, and patch 21's PARITY line must match the
   post-17 bytes. Hence apply order 17 → 20 → 21 → 24.
4. Patch 21 additionally fixes `PARITY.sha256` (`guard_paths.sh` hash —
   patch 17 moved the file without regenerating the list).
5. **Beyond the prompt list**: the `Grep` `pattern`-as-word fix — same A-15
   class (the honest audit grep hit it while the pathless-Glob rule was
   being written).
6. **Found while testing A-14**: the subpath `file-read-data` deny alone still
   broke `git status` (directory enumeration is also `file-read-data`);
   the profile now re-allows the legacy *node* with content under it denied.
7. `sandbox-run.sh` `pwd -P` normalisation of the deny roots — measured leak
   (raw spelling un-denied siblings), so it rides patch 21.
8. Root *listings* stay denied on purpose after the metadata allow (sibling
   lane names remain hidden).
9. Test module is `test_dispatch_lane_verify.py`: the package names
   `test_dispatch_removal.py`, which never existed in git history.
10. The repo's trailing-whitespace hook trims blank context lines inside the
    patch files at commit time; chain-apply was re-verified against those
    final bytes.

## For the owner

- Apply order 17 → 20 → 21 → 24, then regenerate nothing by hand: patch 21
  carries the PARITY line.
- The four cross-clone `--guard-dir` walk rows are the only known
  case-script disagreement; making the driver pass the guard's own roots to
  those rows is a small follow-up if wanted.
- Sandbox tests skip (loudly) on non-Darwin; the Seatbelt evidence is this
  machine's macOS.

## Commits on this branch (this round)

- `3834305` r3: make the runbook's own lane lines pass the guard it ships with
  (deliverable 2, credited from the previous round)
- `e06a0b7` r3: refuse to dispatch a lane that disagrees with the plan
  (patch 24 + 13 tests)
- `404a0c4` guard: stop the clean-room guards flagging the honest audit work
  (patch 21 + 15 tests + case driver)
