# WP-H.4 — dispatch verifies the built lane; the guard stops crying wolf (report)

Branch `wp/H.4-dispatch-and-runbook` (off `main`, last main merge `e9446a7`).
Package: `docs/rework/prompts/WP-H.4-dispatch-and-runbook-agree.md`.
Closes red-team findings **A-14, A-15** and the dispatch-trust gap that
followed A-8 once WP-H.2 turned the removal into a build.
Status: complete on the branch, **review round 1 closed** (see
“Review round 1 closure” below; the re-rolled patch shas in “Delivery”
supersede the round-1 artefacts); nothing pushed, nothing applied to a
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
feeds every command of the `r3-lane-commands` block (nine) to the armed
guard; the module holds seventeen tests in total (nine parametrised lane
lines plus eight).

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
17 + patch 20 applied** (scratch worktree, branch `p21base-17-20`). The
review round 1 re-roll rebuilt the same base in a fresh clone (`17→20`
applied onto the branch tip: the base-side blobs reproduce the patch
`index` lines byte-exactly — `edd3728` for `_policy.py`, `3d85805` for
`dispatch.sh`).

| patch | sha256 | touches |
|---|---|---|
| `docs/provenance/proposed-patches/21-r3-false-positives.patch` | `c0c7641f4da5dcf120ec830327e6339db53d5aa1512e811b22b03e9e0b9867ce` | `scripts/guard/_policy.py`, `scripts/guard/PARITY.sha256`, `scripts/r3/sandbox.sb`, `scripts/r3/sandbox-run.sh`, `docs/provenance/owner-patches/guard-clean-room-cases.sh` |
| `docs/provenance/proposed-patches/24-r3-dispatch-lane-verification.patch` | `89dc1c83eb6e3fcc402826639fa871d1dd6ce0bfd9d2becd7bf096321d539cd9` | `scripts/r3/dispatch.sh` |

(Review round 1 re-rolled both patches: the shas above replace
`4b3df018…` and `ceea94b0…`, which carried findings 1-4 and must not be
applied.)

**Apply order: 17 → 20 → 21 → 24.** Chain apply re-verified on the
committed (whitespace-trimmed) patch bytes in a fresh `HEAD` clone
OUTSIDE `~/github` with `GIT_*` scrubbed: `git apply --check` clean at
every step, all 11 `PARITY.sha256` lines hash-match the final tree, and
the G-8 payload is denied end-to-end there (`file://` under `url`,
`href`, `uri` armed → exit 2; unarmed → 0).
24 continues the proposed-patch numbering (23 is the last recorded row in
`docs/provenance/proposed-patches/README.md`; the README and the
`docs/provenance` table rows are the owner's edit — deviation 2).

## Tests (32 new; every refusal and every allow pinned separately)

- `tests/r3/test_dispatch_lane_verify.py` — **14**: happy path (row stubs
  present and tracked, `LANE.json` written, state recorded); a 30-module
  synthetic plan built end-to-end; nine refusals each driven by a mutation
  of the real built lane or the patched dispatcher (stub missing, stub
  replaced by a body, file outside the allow-list smuggled *before* the
  manifest, manifest losing a tracked file, tracked file untracked after the
  commit anchor, manifest-listed file vanished from index *and* disk
  (review finding 3), `forbidden_sha256`/list drift via the manifest half —
  the list itself is chmod 444 — audit gone, allow-list moved under the
  verifier); dry-run needs no verification; no nested process substitution
  in the added code; builder and dispatcher allow-lists stay identical;
  **twenty alternating build/refuse dispatches under `/bin/bash` 3.2.57**
  stay stable (10 builds, 10 refusals, now asserting the interpreter really
  reports 3.x).
- `tests/r3/test_guard_patch21_false_positives.py` — **11**: before/after
  trees built from `git archive HEAD` + patches 17+20 (+21), guards armed in
  the child process only. Every test asserts the *precondition* that the
  unpatched guard had the hole, the patched allow, and the paired deny
  (body-lane `ls`, manifest misnaming the list, untouched bodies, reference
  layout as location, deep cache path, tag mutation). The review round 1
  block adds the G-8 pair on the patched tree — a `file://` URL under
  `url`/`href`/`uri` still exits 2 armed (patch 24 only touches
  `dispatch.sh`, so the guard bytes of 17+20+21 are the chain's guard
  bytes) — and the PARITY test now hashes **every** listed line against
  the patched tree, not just `_policy.py`. PARITY self-consistency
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
  `test_refuses_when_the_row_stub_is_missing` (and the other eight refusal
  tests, each with its own mutant).
- Non-vacuous (review finding 3): restoring the verifier's `.exists()`
  condition fails `test_refuses_a_manifest_file_that_vanished_entirely`
  (dispatch blesses the lane; observed before the fix), while the existing
  untrack mutant still refuses both ways.
- Non-vacuous: without patch 21, `test_untouched_bodies_are_still_bodies`
  and friends fail their explicit "the unpatched guard allowed it"
  preconditions on the 17+20 tree.
- Non-vacuous (review finding 1): against the round-1 patch-21 bytes, the
  three `test_a_file_url_is_still_denied_on_the_patched_tree` cases fail
  (the payload is allowed armed); stripping the restored `mode_path` call
  from the fully chain-applied tree reopens the hole end-to-end (armed
  `file://` under `url` → exit 0).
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

- `uv run --no-sync pytest` — **1967 passed** (coverage gates hold).
- `uv run --no-sync prek run --all-files` — **all hooks Passed** (incl.
  gitleaks, protected files, guard parity, fast tests).
- `uv run --no-sync mypy` — clean, 134 source files.
- `tests/r3/` alone: **111 passed**.
- Chain apply `17→20→21→24` in a fresh `HEAD` clone outside `~/github`
  (GIT_* scrubbed), on the committed patch bytes: `git apply --check`
  clean at every step; all 11 PARITY lines re-hash against the final
  tree; the final patch bytes carry the legacy-node re-allow and patch
  17's G-8 rule (armed `file://` denial measured end-to-end there).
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

## Review round 1 closure (`docs/rework/reports/REVIEW-H.4.md`)

Fix pass on `b3efeec`; findings 1-4 required, 5-9 cheap cleanups. Where
each lives:

| finding | fix | proof |
|---|---|---|
| **F1** (critical) — patch 21 deleted patch 17's G-8 `file://` denial | the re-rolled patch leaves the region byte-identical to the 17/20 base: `file_url_denied` is untouched context (the deletion hunk is gone from `21-r3-false-positives.patch`) and the armed check is re-wired into the new `mode_path` body; PARITY `_policy.py` re-pinned to `e78d8371…` | `tests/r3/test_guard_patch21_false_positives.py::test_a_file_url_is_still_denied_on_the_patched_tree` (3 cases: `url`, `href`, `uri` on the 17+20+21 tree = the chain's guard bytes); end-to-end on the chain-applied clone: armed exit 2 under all three keys, unarmed 0; **non-vacuous**: round-1 patch bytes fail all three, and stripping the call there reopens the hole (armed exit 0) |
| **F2** — stale drift-alarm pointer | `24-r3-dispatch-lane-verification.patch:46` now names `tests/r3/test_dispatch_lane_verify.py::test_the_allow_list_in_both_scripts_stays_identical` | that test exists at `tests/r3/test_dispatch_lane_verify.py:355` and passes |
| **F3** — verifier walked past a manifest file that was neither tracked nor on disk | `24-…patch:190`: `if name not in tracked_names:` | `test_refuses_a_manifest_file_that_vanished_entirely` (`git rm -q -f` of a Clean file after the manifest was written); the old `.exists()` condition makes it fail (observed), the untrack mutant still refuses |
| **F4** — PARITY pinned only `_policy.py` | the patch test hashes **every** `PARITY.sha256` line against the patched tree; the `guard_paths.sh` digest `12898c71…` was recomputed from the real 17→20→21 apply bytes (it matches: patch 17's moved file is what the line names) | `tests/r3/test_guard_patch21_false_positives.py:372` (loop over all 11 lines) |
| **F5** — runbook claimed a `$TMPDIR` other-checkout | `docs/rework/queue/RUN-R.3.md:101` now says the defaults provision `$R3_SHARED/.wt/main` inside the clone, from `origin/main` when no local `main`, failing outright without either | commit `1d5fabd` |
| **F6** — "seventeen commands" conflation | report §What-changed 2 now: nine commands of the `r3-lane-commands` block; seventeen is the module's test count | this report |
| **F7** — dead `git()`, message-only `base`, scratch checker left behind | helper, `base` and `shared` argv dropped (the verifier reads neither; the base_sha-mismatch message no longer names a value it did not read); `rm -f "$verify_script"` after a verified lane (`24-…patch:238`) | `bash -n` + the 14-test module runs the whole dispatcher |
| **F8** — bash-version proof | `tests/r3/test_dispatch_lane_verify.py:388` asserts major version **3** | module run on `/bin/bash` 3.2.57 |
| **F9** — duplicated `PROVISIONED_BRANCH=0`, word-split array expansion | `21-…patch:73` (single assignment), `:55` (whole expansion quoted: `"${PROVISIONED_WT[@]+"${PROVISIONED_WT[@]}"}"`) | `bash -n` on the patched case driver |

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

Review round 1 (findings F1-F9 above):

- `76587dd` guard: stop patch 21 deleting patch 17's G-8 file:// denial
  (re-rolled patch 21 + 3 deny cases + full-PARITY pin)
- `4a6ce57` r3: refuse a lane whose manifest promises a vanished file
  (re-rolled patch 24 + 1 mutant test + bash-3.x proof)
- `1d5fabd` docs: tell the truth about the case driver's self-provisioning
  (RUN-R.3 finding F5)
- plus the commit updating this report (last, carrying the new shas)
