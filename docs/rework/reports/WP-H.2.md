# WP-H.2 — clean-room lane repositories (report)

Branch `wp/H.2-clean-room-lane-repository` (off `main` at `6546c55`).
Package: `docs/rework/prompts/WP-H.2-clean-room-lane-repository.md`.
Closes red-team findings **A-1, A-2, A-3, A-4, A-17** at the layout level.
Status: complete; branch left for review, nothing pushed, nothing applied
to the protected paths themselves.

## What changed

The lane stops being a worktree of the shared checkout and becomes a
**fresh, separate git repository** whose single base commit never contained
a derived body:

| script | role |
|---|---|
| `scripts/r3/build-lane-repo.sh` | build `$R3_LANES/<lane>` (default `~/r3-lanes`): allow-listed clean inputs + interface stubs (`raise NotImplementedError`), `.r3-forbidden`, tracked read-only `LANE.json`, one base commit, `.r3-removal` = that commit; pre-commit isolation scan (byte identity + winnowing vs `docs/provenance/prerewrite-rev`, interface-masked, reusing `scripts/provenance/similarity.py`); any FLAG deletes the half-built lane |
| `scripts/r3/import-lane.sh` | a finished lane comes back as patch text onto `wp/R.3-<lane>`: preamble commit "lane base state — remove derived, restore stubs" (the removal a reviewer reads), then `git am`; refuses any path outside the row + owner-only list; verifies per touched path branch-tip blob == lane-tip blob; throw-away worktree under `$R3_SHARED/.wt`, removed by trap |
| `scripts/r3/close-lane.sh` | removes the lane directory; refuses unless it is a direct child of `$R3_LANES` with a real `.git` store and `LANE.json`; refuses while dirty or when the lane tip differs from what the import carried; `--force` prints what it discards |
| `scripts/r3/dispatch.sh` | refuses the G-15/G-14 states as before; stray rule tightened to `$R3_SHARED` + `$R3_SHARED/.wt/**` only (A-17); builds through `build-lane-repo.sh`; records `$R3_SHARED/.r3-lane-state/<lane>`; writes `.r3-targets`; start line cds into the lane repository |
| `scripts/r3/gate.sh` | interim bridge (WP-H.3 rebuilds it): locates the lane via `R3_LANE_DIR`/`R3_LANES`, pins from the orchestrator HEAD, runs `$SHARED/scripts/provenance/run_gate.sh` via `uv run --no-sync --project "$SHARED"` — fails loudly from inside a lane by design |
| `scripts/r3/sandbox-run.sh`, `scripts/r3/sandbox.sb` | new placeholders `@R3_DENY_ROOT@` (default `$HOME/github`) and `@R3_LANES@` denied wholesale; the lane's own directory allowed after both denies |
| `.claude/settings.json`, `opencode.json` | widen scratch-worktree read denies to `~/github/wt/**` (dispatcher scratch roots). Deliberately NOT a blanket `~/github/**` deny: these files load in every session machine-wide and would kill ordinary sessions; the blanket deny lives in the lane sandbox |
| `scripts/guard/protected-paths.txt`, `PARITY.sha256` | `LANE.json` and `.r3-lane-state/` join the owner-only list; parity hash regenerated (`bash scripts/guard/parity.sh`: 11 files match) |
| `docs/rework/queue/RUN-R.3.md` | §Lane setup and §Cleanup rewritten for the repository flow ("no scratch copies and no extra worktrees during R.3") |

## Delivery: protected files ride the patch (owner ruling of 2026-11-04)

Every `scripts/r3/**` file and `docs/provenance/owner-patches/` are on the
owner-only list, and the shared `prek` `protected-files` hook refuses agent
commits there. Verbatim refusals observed on this branch:

```
protected-files: scripts/r3/build-lane-repo.sh: owner-only (scripts/r3/); commit with ALLOW_PROTECTED_EDIT=1 if the owner intends it
```

```
protected-files: docs/provenance/owner-patches/.h2-probe.patch: owner-only (docs/provenance/owner-patches/); commit with ALLOW_PROTECTED_EDIT=1 if the owner intends it
```

Therefore **all script changes ride the patch attachment**, delivered per
the owner ruling of 2026-11-04 (option 4: no `ALLOW_PROTECTED_EDIT`):

| | |
|---|---|
| path (committed) | `docs/provenance/proposed-patches/20-r3-lane-repository-sandbox.patch` |
| sha256 | `ab81413e12478b628041d102ebc1d65bb5f0a83d8910cb71b855a3ed83cc3136` |
| generated against | `scripts/r3` of `6546c55`; `git apply --check` clean also on this branch's merged tip (`main` = `72793a5` beneath it) — re-verified after the merge; no hunk drifted |
| apply order | after patch 17 (`git apply -3` if anything drifted since) |
| contents | 11 files: the three new scripts (mode 755), `dispatch.sh`, `gate.sh`, `sandbox-run.sh`, `sandbox.sb`, `.claude/settings.json`, `opencode.json`, `scripts/guard/protected-paths.txt` (+`LANE.json`, `.r3-lane-state/`) and `scripts/guard/PARITY.sha256` regenerated for this repository (`bash scripts/guard/parity.sh`: 11 files match) |

The proposal is reviewed and merged normally on this branch; the owner
moves the file into `docs/provenance/owner-patches/` in the same commit
that applies it, and maintains the `proposed-patches/README.md` table row
(not the package's to edit).

**Integration mirror duty:** if `ha-loxone-miniserver` mirrors
`scripts/guard/`, mirror the `protected-paths.txt` bytes and regenerate
`PARITY.sha256` in BOTH repositories, exactly as patches 22/22i do.

Tests materialise the scripts **from the patch** (`r3_support.materialize_patch20`),
so the tests run the shipped artefact, not a drifting working copy.

`dispatch.sh` regions touched (for WP-H.4's rebase): header items 1–4, the
configuration/notes block, the `LANES_ROOT`/`LANE_DIR`/`STATE_DIR` block,
the gate-mode refusal message, the stray-worktree block, and old sections
0–4 (worktree creation, forbidden regeneration, removal commit, markers)
replaced by the build call + `.r3-targets` + state + the new start lines.
The A-8 empty-removal loop is **gone with the worktrees** — H.4's removal-
loop fix is moot; its runbook/preflight lines that still reference the
removal commit and the `.wt` lane path remain H.4 scope.

## Tests (51 added; every refusal pinned separately)

- `tests/r3/test_build_lane_repo.py` (19): one-commit standalone store, stubs
  import and raise, `LANE.json` provenance (mode 444, tracked; markers
  untracked+excluded; `.r3-removal` = the base commit), dry-run writes
  nothing, no-clobber, roots inside `$SHARED`/under `github`/naming the
  reference refused, unknown lane, missing stub/pin fail closed,
  **byte-identical body planted at a Clean path fails the build**,
  **winnowing hit (byte + one comment line) fails the build**, broken
  symlink refused, missing `similarity.py` fails closed, shared repo never
  written, patch carries executable modes — and the CI non-vacuity test:
  **a builder mutant with the isolation scan removed ships the planted
  body** (`test_mutant_without_isolation_scan_accepts_the_planted_body`).
- `tests/r3/test_import_close_lane.py` (13): preamble + lane commits in
  order, removal visible at the preamble commit, per-path tip equality, no
  worktree survives; out-of-row and contract-touching patches refused
  (recorded both); dry-run writes nothing; double import refused; forged
  `LANE.json` base sha refused and visible in git status; close refuses
  dirty/unimported/drifted, `--force` warns and discards, scope guard
  refuses non-direct-children and non-lanes; close-after-import removes
  only the lane and leaves the branch.
- `tests/r3/test_dispatch.py` (13): G-15/G-14 refusals kept **separately**
  (bare, branch, prunable, stray-outside-`.wt`, `.wt` accepted), hollow
  row refused, dry-run writes nothing incl. exclude file untouched, full
  dispatch (targets = row ∩ Clean ∩ copied, state file fields, start line
  pins `R3_FORBIDDEN_SHA256`/`R3_REMOVAL`/`R3_PREREWRITE`, gate/import/
  close lines), existing lane/branch refusals, gate hand-over to `gate.sh`.
- `tests/r3/test_redteam_a1_a4.py` (6): the red team's own probes re-run
  inside a built lane — `HEAD~1` unresolvable, case-variant sweeps empty,
  no diff shows a body, every object reachable and clean, `legacy/`,
  `dist/`, `docs/rework/` in no tree, no gitfile/alternates/remote and no
  shared path in the lane's config.
- Fixture plumbing (`tests/r3/r3_support.py`): synthetic two-lane shared
  repository (lane table, committed audit, interface snapshots, pin at the
  first commit), patch-20 materialiser, fully synthetic git identity for
  every script-spawned commit.

Non-vacuity, per the package's list: reverting the isolation-scan invocation
makes `test_byte_identical_body_in_a_clean_path_fails_the_build`,
`test_winnowing_hit_in_a_clean_path_fails_the_build` and
`test_missing_similarity_tool_fails_closed` pass-to-build (demonstrated in
CI by the mutant test itself); deleting any single refusal check fails
exactly its dispatch/close test.

## Verification

- `uv run ruff check .` / `ruff format --check .` / `uv run mypy` — clean.
- `uv run pytest` — **1913 passed, 0 failed, 0 skipped** on the merged tip;
  `uv run prek run --all-files` — all 18 hooks Passed. No hook was bypassed
  on any commit (the guard blocks `--no-verify` for agents; none was needed).
- History that matters for reviewers: at the original base `6546c55` the
  suite was red (4× `tests/meta/test_guard_budget.py`, 3×
  `tests/r3/test_guard_patch17.py`) because the patch-chain harnesses
  blind-`git apply` owner patches 05–08/15 onto a `HEAD` that now carries
  them in amended form, and that red blocks every python commit through
  the `pytest-fast` hook. This branch carried an inline repair; the merge
  of `main` **dropped it wholesale in favour of the canonical WP-H.0
  adaptation** (`4ebf832`, report `docs/rework/reports/WP-H.0-main-test-unblock.md`),
  which reads the applied-patch world with per-test non-vacuity evidence
  and reaches green without skips. Pointer to the real owner item (which
  WP-H.0's report also records): the patch artefacts, their harnesses and
  the README landing table drifted silently when the chain landed amended.
- `bash scripts/r3/build-lane-repo.sh protocol --dry-run` (patch-applied
  scratch copy, `R3_SHARED` = this checkout, read-only): rc 0, "allow-list
  resolves to 188 file(s); 83 derived file(s) excluded and stubbed", pin
  `7de6aed`, nothing written, `~/r3-lanes` untouched.
- A-1…A-4 re-run inside a built lane: `tests/r3/test_redteam_a1_a4.py`, all
  pass (see table in the review addendum).

## For WP-H.3 / H.4 / owner

- H.3 builds on: the lane layout (`$R3_LANES/<lane>`, `LANE.json` fields,
  markers + lane-local `.git/info/exclude`), `$R3_LANES`/`R3_LANE_DIR`,
  `.r3-lane-state/<lane>` as the orchestrator's record, and `gate.sh`'s
  interim direction (run the gate from `$SHARED`, never from the lane).
  `.r3-targets` protection (A-7) stays open for H.3/H.5.
- H.4: the runbook preflight/report lines still naming the removal commit
  and `.wt/R.3-<lane>`; the sandbox `@R3_DENY_ROOT@` default (`$HOME/github`)
  also denies the in-sandbox integration-smoke step its own checkout —
  owner decision: run that step unsandboxed, or point the deny at
  `$R3_SHARED` only (the placeholder is one `env` away).
- Owner: apply patch 20 after 17; move the attachment into
  `docs/provenance/owner-patches/` + add its README row; mirror the guard
  bytes to `ha-loxone-miniserver` if applicable; the `CODEOWNERS`
  `@OWNER` replacement from WP-G remains open.

## Commits on this branch

- `a41160d` — the patch-20 attachment (docs-only commit: every script byte
  rides inside it; the protected-files hook passed, not skipped).
- `94243c2` — the 51 new tests plus an inline repair of the two
  patch-chain harnesses.
- `c32860f` — docs: this report, the RUN-R.3 rewrite, the review addendum
  and the CHANGELOG entry.
- `c0d5a56` — merge of `main` (`72793a5`): the two conflicted harness files
  (`tests/meta/test_guard_budget.py`, `tests/r3/test_guard_patch17.py`)
  resolved to **main's canonical WP-H.0 version wholesale** — the inline
  repair hunks from `94243c2` are dropped here, byte-identical to main;
  `tests/r3/r3_support.py` and the new test modules are untouched by main
  and kept.
- `477e6b6` — patch 20 moved to `docs/provenance/proposed-patches/` per
  the owner ruling of 2026-11-04; interim directory removed, header and
  `r3_support.ATTACHMENT` follow.
- the final commit — this report's reconciliation update (ruling-convention
  delivery table, supersession note, merged-tip verification).

No hook was bypassed (the guard blocks `--no-verify` for agents, and no
`SKIP` was used); every hook ran and passed on every commit. Commits carry
no AI trailers; identity is the owner's local git config. The branch is not
pushed and no PR is opened (hard rule 10).
