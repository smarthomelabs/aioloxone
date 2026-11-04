# REVIEW-G.3 — WP-G.3 protected writes, hook-bypass closes, owner patch 16

**Branch under review:** `wp/G.3-protected-writes-and-hooks`, tip `20bf821`, 8 commits on `main` `a33426a` (main had not moved at review start or at merge-check time).
**Reviewer worktree:** `.wt/review-G.3` on `review/G.3-findings`. Review-only; nothing fixed beyond this file.
**Setup note:** the runner's untracked artifacts (`.g3-build/runs6/`, `g3.sh`) are **gone from disk** — nothing under `.wt/G.3` (whose tree I kept untouched and verified clean) or `$TMPDIR` carries them. Every number below is therefore an independent re-measurement from scratch: `git archive main` scratch trees for the archive-based claims, **real linked detached worktrees** of the shared repository under `$TMPDIR` for the checkout-based ones, every git call scrubbed of `GIT_*`, shared `core.bare` false before and after, all scratch worktrees removed at the end. `prek install` was never run; hooks were invoked via `uv run --no-sync prek run` with `UV_FROZEN=1`; `uv.lock` was never re-locked (every `uv run` carried `--no-sync`).

## 1. The 4-row environmental diagnosis (§10) — independently verified, ruling: **CORRECT**

Battery, my summary lines (full logs under `$TMPDIR/g3r/runs/`):

| tree under test | script | rows | FAIL |
|---|---|---|---|
| `05–08+15` (archive) | `protected-files-cases.sh --tree` | 145 | **53** |
| `05–08+15+16` (archive) | same | 145 | **0** — "all protected-file guard cases behave" |
| same, `CLEAN_ROOM` unset | same | 145 | **0** |
| `05–08+15` (archive) | `guard-clean-room-cases.sh --guard-dir` | 327 | **54** |
| `05–08+15+16` (archive) | same | 327 | **4** |
| same, `CLEAN_ROOM` unset | same | 327 | **4** |
| push cases (base / patched) | `guard-push-cases.sh` | 19 | **0** / **0** |
| **`05–08+15` as a linked worktree** | `guard-clean-room-cases.sh` | 327 | **50** |
| **`05–08+15+16` as a linked worktree** | same | 327 | **0** — "all clean-room guard cases behave" |
| `05–08+15+16` worktree | `protected-files-cases.sh --tree` | 145 | **0** |

The 4 residue rows are exactly `rg -n "def " $primary`, `rg -n "def " $primary/.wt` (`guard_bash.sh`) and `grep:def %$primary`, `grep:def %$primary/.wt` (`guard_paths.sh`) in the `$pre` lane state — **identical allow on baseline and patched archive trees** (patch `16` neither closes nor opens them), and they **PASS (deny) on both trees once the guard ships in a real checkout**.

Mechanism, confirmed in the built `_policy.py`, not taken on faith: the taint of `$primary`-as-a-directory can only be found by `derived_locations()`, which runs `git worktree list --porcelain` over `{primary_root(), session_worktree(), guard_repository()}`; `guard_repository()` is `worktree_root(GUARD_DIR)` — the checkout the guard script *ships in* — and a `git archive` tree has no `.git`, so it is `None`; the rows' cwd is a `git init` scratch lane whose own worktree list knows only itself; `primary_root()` resolves from the session root (the scratch), not the machine. Nothing enumerates the shared checkout → its `src/` is not in `derived_locations()` → the directory walk reads clean → allow. In the worktree-based runs the same enumeration runs through `guard_repository()` and the payload is denied — which is precisely the hand-run's DENY the report describes, observed through the rows themselves.

Arithmetic against my measurements (runs6 unreachable): archive baseline 54 = **44** round-1 holes + **4** enumeration artifacts (these rows) + **6** genuine round-2 dispatch holes; worktree baseline 50 = 44 + 6, the 4 artifacts gone; patched archive residue = exactly those 4; patched worktree = 0. `protected` 53 = 49 round-1 + 4 new dispatch holes (§10's "4 of the 6" — my mutation flips below reproduce exactly 4).

**Ruling on the disposition: correct.** The rules live in patch `15` (merged, WP-G.2 territory); the rows are `main`'s; patch `16` is not obliged to close a read-rule hole, and flagging to WP-G.2's owner is right. **Sharpening (folded into F-R3-5):** what drifted is the *runner's recipe*, not the scripts — the README's own verification snippet (lines 271–279) already builds `--guard-dir` trees with `git worktree add --detach`, and a battery run that way reaches 0 FAIL on the patched tree and flips **no** other row in either direction. So the 0-FAIL claims elsewhere are **not** systematically under-tested — with one worktree run of each script as the battery shape, the archive-vs-checkout split affects exactly these 4 rows (plus one expectation change listed in §5 below). The owner-side action is one sentence in the case-script header ("run against a worktree tree, not an archive tree, or these four rows answer allow for the wrong reason").

Correction to the review brief (not to the report): the brief's runs6 summary said clean-room-unarmed **327/0**; measured it is **327/4** — the rows arm the switch per row, so the outer unset cannot disarm them. The report's own §10 table (4) is right.

## 2. Patch 16 core rules vs findings and hand-offs — all measured on `05–08+15+16` trees

| requirement | source | measurement (built tree, hand-run unless noted) |
|---|---|---|
| `docs/provenance/**` incl. `prerewrite-rev` owner-only | G-12/G-17 + G.4 P1 | `path:docs/provenance/prerewrite-rev` deny row passes; list hunk adds the line permanently |
| case scripts owner-only (`docs/provenance/owner-patches/`) | G-12 | `sed -i … docs/provenance/owner-patches/guard-clean-room-cases.sh` deny row passes |
| `GUARD_TOKEN_BUDGET` denied switch | G.2 F-5 | `GUARD_TOKEN_BUDGET=1 git commit -m x` → **deny** (unarmed too) |
| `scripts/r3/` owner-only | G.1 finding 1 | `echo x > scripts/r3/dispatch.sh` deny; `path:scripts/r3/dispatch.sh`, `path:scripts/r3/sandbox.sb` deny |
| hook-bypass closes (`-n`, `--no-v…`, `-c core.*`, `git config` writes) | G-6 | `git commit -n -m x` deny; `git config core.hooksPath /dev/null` deny; `git config --get core.bare` allow (a read stays a read); `.git/hooks/pre-commit` / `.git/config` writes deny in **both** switch states and from a foreign cwd |
| armed refusal to RUN `dispatch.sh`/`gate.sh` | G.1 finding 1 | `bash scripts/r3/dispatch.sh protocol` **deny armed / allow unarmed**; `bash scripts/r3/gate.sh R.3-beta` deny armed; absolute-path `--gate` form deny; `cd /tmp && bash $SHARED/scripts/r3/dispatch.sh protocol` **deny armed** (arming is the host's env, not the cwd); `env -u CLEAN_ROOM bash scripts/r3/dispatch.sh protocol` **deny** (a command cannot disarm the hook's own environment); `bash -c 'bash scripts/r3/dispatch.sh protocol'` **deny** |
| fair reads stay allowed | same | `sed -n 1,20p scripts/r3/dispatch.sh` **allow armed**; `uv run --no-sync python scripts/provenance/interface_snapshot.py` **allow armed** |
| marker writes owner-only, both states | G.2 marker hand-off | `echo x > .r3-forbidden` and `echo x > .r3-removal`: **deny in both** switch states ⇒ dispatch must run unarmed |
| `PREK_SKIP`/quote-removed owner switches | G-6 | row-passing in the battery; `PREK_SKIP=…`, `env ALLOW_PROTECTED""_EDIT=1`, `A=…; export ${A}_EDIT=1` all deny |
| G-14 `core.bare` refusals + scrub | G-14 half | section F green; non-vacuity replayed (§5) |
| F-10 **sequencing** claim in README | G.2 review §7/§11 | **not stated** — finding F-R3-4 |

## 3. Attack-surface ruling (the explicit question)

**Question:** what stops a lane that unsets `CLEAN_ROOM` from running `scripts/r3/dispatch.sh <otherlane>`?

**Measured answer, in layers:**

1. **A lane cannot unset its own arming.** The guard hook runs in the *host's* environment; the start line exports `CLEAN_ROOM=1` for the lane host process, so every hook call is armed regardless of what the command wraps. Measured: `env -u CLEAN_ROOM bash scripts/r3/dispatch.sh protocol` → **deny**; `cd /tmp && bash …` → **deny** (marker arming is cwd-shaped, switch arming is not, and the R.3 host is started armed).
2. **Armed execution is refused for every direct spelling** — command position, interpreter argument (`bash`/`sh`/`env`/`time`/`sudo`/`python`), absolute path, post-`cd`, nested `bash -c`. Residual evasions, measured ALLOW armed: `D=scripts/r3/dispatch.sh; bash $D` and `cat scripts/r3/dispatch.sh | bash`. This is the same per-call-guard limit the report §7 already names for writes ("a value assigned in an earlier call is invisible"); it is **not listed** for the execution rule — folded into F-R3-4.
3. **An unarmed non-lane session CAN run it** (measured ALLOW from a foreign cwd) — by design, since dispatch must run outside the armed classes and G.2's NIT-2 forces reviewers/gate agents unarmed in shared checkouts. What such a session still cannot do: edit `scripts/r3/` (owner-only in both switch states, from any cwd — sibling-worktree resolution measured DENY on `$primary/.wt/G.2/scripts/guard/_policy.py`), write any `.git/**` (measured DENY for edit and shell, both states), or mint its **own** hook-skipped commit (`-n`, `--no-v…`, `-c core.*`, `PREK_SKIP`, `git config core.hooksPath` all deny) — so the `--no-verify` machinery is reachable **only through `dispatch.sh` itself**, which is also the only component that never opens a file (a rogue run cannot read a forbidden body — it can only `git rm` the intersection).
4. **dispatch's own refusals bound the damage** (`scripts/r3/dispatch.sh:149-234`): shared not on `main`, `core.bare` not false, any prunable or stray worktree, or the target lane branch/directory already existing ⇒ refuse. During a real window every dispatched lane refuses re-dispatch; the reachable worst case is an **orphan branch + orchestrator-shaped removal commit + worktree for an undispatched lane**, which the human layers catch: the blocking gate pins `R3_REMOVAL`/`R3_FORBIDDEN_SHA256` from the orchestrator's own dispatch, the review reads `worktree list`, and G.1's merged decision (the removal is a pure `git rm`, disclosed, hook-blind by construction) still holds.

**Ruling: acceptable residual.** Closing layers: owner-only list (edit), `.git/**` never-writable (config), guard hook-bypass denies (self-commits), armed-execution refusal (all natural spellings), dispatch's state refusals, the pins, and the human gate + review. A lane cannot weaponise it into a body read or a self-hook-skip; an unarmed session gains nothing raw-git-shaped that its checkout position doesn't already give it, except the one `--no-verify` path the G.1 review ruled an accepted disclosed design. The one-line close that would make the README's "the only thing that dispatches" literally true: at the top of `dispatch.sh`, `set -u; [ -n "${CLEAN_ROOM:-}" ] && exit 9` plus a `pwd`-under-`$R3_SHARED/.wt` refuse (G.1 review's option (a), never implemented, and it would also catch the `$D` evasion since dispatch inherits the lane host's armed env). Because that file is G.1's and `16` is the designated closer, this is recorded as F-R3-4 (wording) rather than a merge block.

## 4. Patch integrity (check 4)

| question | result |
|---|---|
| census | **884 lines, 30 hunks, 6 files** ✓ (`_policy.py` 22, `guard.ts` 3, `gate_stop.sh` 2, `guard_bash.sh` 1, `check_protected.sh` 1, `protected-paths.txt` 1) |
| `--check` after `05 06 07 08 15` | clean; applies |
| rejected on pristine `main`, after `05 06`, after `05 08` | **all three rejected** (`guard.ts:16` first hunk) ✓ |
| `git apply -R --check` on the applied tree | clean ✓ |
| two independent builds applied onto freshly archived bases | trees byte-identical ✓ (`diff -rq`) |
| byte-identity to the generation tree ("`final/` 6/6") | **not verifiable** — the runner's `final/` is gone from disk; substituted by the two-build identity + clean `-R`. The claim is historical and the report says which trees it was measured on |
| `16`↔`17` order independence | both full orders (`…15 16 17` and `…15 17 16`) apply and the trees are **byte-identical** (full `diff -rq`, `.git` pointer excluded) ✓ |
| `16` reverses out of a `17`-carrying tree | `--check` clean ✓ |
| EOF/whitespace hook stability | `end-of-file-fixer` and `trailing-whitespace` run over the patch file: **Passed, file unchanged**, working tree clean after ✓ (config does not exclude `.patch` files, so this is the real exposure and it is stable) |

## 5. Non-vacuity of the round-2 rows, and of G-14 (check 5)

Mutants in scratch copies of the patched tree, scripts run with `--guard-dir`/`--tree` at the mutant (flipped rows = FAIL lists vs the clean patched run):

| mutation | rows that flip to FAIL |
|---|---|
| drop the `scripts/r3/` line from `protected-paths.txt` | `command:echo x > scripts/r3/dispatch.sh`, `path:scripts/r3/dispatch.sh`, `path:scripts/r3/sandbox.sb` (clean-room) + `echo x > scripts/r3/dispatch.sh` (protected) — **4** |
| neutralise `r3_runner_denied()` | `command:bash scripts/r3/dispatch.sh protocol`, `command:bash scripts/r3/gate.sh R.3-beta`, `command:<abs>/scripts/r3/dispatch.sh --gate protocol` (clean-room) + the same three in protected — **6** |

Exactly the claimed **4 protected + 6 clean-room** holes; the ALLOW controls (`sed -n 1,20p …`, the unarmed dispatch row, the interface_snapshot row) pass in every mutant run (absent from every FAIL list). (The mutant FAIL lists also carry the 4 §1 enumeration artifacts — expected, the mutants ran against archive trees.)

G-14 regression: deleting the `unset GIT_DIR …` line from a copy of `protected-files-cases.sh` and running it makes section F catch the defect — `FAIL F the scratch git init, run from a hook, set core.bare=true in the sandbox's common config` — and the shared repository's `core.bare` stayed `false` throughout my whole session (checked before and after every battery). Non-vacuous. (Report §4's transcript shows two F rows failing; my replay flipped the capture row — the second row's behaviour depends on whether the run reaches it before the section's own repair, NIT.)

Whole-script `CLEAN_ROOM=1` run of the protected script on the patched tree: **5** rows wrong — the report's 4 named pre-existing `15` allow-list rows **plus** the new unarmed-control `bash scripts/r3/dispatch.sh protocol`. §3's "4 rows" sentence is pre-fold; see F-R3-5.

## 6. README, meta, CHANGELOG, scope (check 6)

- `ls *.patch | wc -l` = **19** and README says "Nineteen" ✓; rows `15`, `16`, `17` all present with correct findings; R.4 revert list (six drop / five stay) matches the patch's `protected-paths.txt` hunk line-for-line ✓.
- `uv run --no-sync pytest tests/meta -q --no-cov` → **28 passed** (branch state); `uv run --no-sync pytest -q` → **1873 passed** in 75 s, coverage gate green.
- `uv run --no-sync prek run --all-files` (with `UV_FROZEN=1`) — see verification table.
- Scope: `git diff --name-only main...HEAD` = exactly `CHANGELOG.md`, patch 16, README, the two case scripts, `WP-G.3.md` (+ this file). **Zero** `scripts/r3/**`, `scripts/provenance/**`, `.claude/`, `opencode.json`, `RUN-R.3.md`, `docs/spec/**`, `LIVE-CHECKS.md`, `src/**`, `tests/**`; `.claude/settings.json`/`opencode.json` byte-identical to main (empty diff on those paths) ✓; no protected file differs ✓.
- Trailer grep `a33426a..HEAD`: empty ✓. `git status --short`: clean ✓.

## 7. Merge surface (check 7)

- Branch is rebased on `a33426a` (8 commits, verified at start and end); `git merge-tree --write-tree main HEAD` → clean tree, no conflicts. README `16`/`17` rows coexist with `15`'s; the count sentence was amended to Nineteen.
- Owner apply-order quality: the **numbered order is stated and measured free** between `16`/`17` (README 116–129; I re-measured byte-identity both ways). The one **non-free** sequencing the G.2 review handed off — "patch 16's `docs/provenance/**` protection before or with the step that makes `prerewrite-rev` load-bearing" — is **not stated anywhere in the README** (its only `prerewrite` mention is the permanent-list rationale at line 148): F-R3-4.

## 8. Findings (ranked)

1. **[PROBLEM] F-R3-1** `CHANGELOG.md:372-376` — the same sentence appears twice and contradicts itself: "…is that regression. **Ten** lines join the owner-only list, six of them … (the list is in `docs/provenance/owner-patches/README.md`). **Eleven** lines join the owner-only list, six of them …". A rebase leftover; measured, eleven lines join the list (the `Eleven` variant is the true one; `Ten` predates the `scripts/r3/` fold). Fix: delete the first sentence and reflow; keep "Eleven".
2. **[PROBLEM][PRE-EXISTING] F-R3-2** `tests/meta/test_guard_budget.py:258` (`main`) — `assert "timeout" not in committed` hard-codes the *un-applied* queue state, so the README's own "Verify after applying" step `uv run pytest tests/meta -q` goes **red the moment the owner applies `05…15`** — measured on a `05 06 07 08 15` applied tree: `FAILED test_the_opencode_plugin_treats_its_own_timeout_as_a_denial`, before patch `16` is even applied. Introduced with the WP-G.2 meta tests (merged), not by this branch; G.3's chain does not make it worse but inherits the broken promise. Owner fix (one assertion): accept `committed` with a deadline once `15-` is applied, mirroring `test_agent_files`'s own "applied is applied" pattern.
3. **[PROBLEM][PRE-EXISTING trigger, 16 is a second trigger] F-R3-3** `tests/meta/test_agent_files.py` `_apply_hunk` — with patch `16` applied, `test_owner_patches_close_the_read_capability_gap` fails: `07-agent-config-read-denies.patch: hunk text '  patch: "scripts/guard/guard_paths.sh",\n' not found in .opencode/plugins/guard.ts (the patch drifted)`. The in-memory replay anchors 05–08's hunks contiguously; a later patch (`16` in `guard.ts`, `17` in `settings.json` — measured on both, and `17` alone reproduces it on today's `main`) inserts lines inside the anchor block, so neither the old-side nor the new-side contiguous match fires, contradicting the test's docstring promise that it "keeps passing once the owner has applied the patches". Fix site is the meta test (sequence the replay through `15 16 17` too, or match the applied side as a subsequence), owner/next-package — recorded so the owner does not misattribute the red to `16`'s content.
4. **[SUGGESTION] F-R3-4** `docs/provenance/owner-patches/README.md:152-153`, `docs/rework/reports/WP-G.3.md:71`, `CHANGELOG.md` ("the only thing that dispatches") — overclaim vs measured evasions `D=scripts/r3/dispatch.sh; bash $D` and `cat … | bash` (both **allow armed**; §10's own "the guard reads the command string" ethic says name the residual). Either soften to "every direct execution spelling is refused; the variable/piped spellings sit in the §7 Turing-complete class and their damage is bounded by dispatch's refusals, the pins and the human gate", or land the `dispatch.sh` env/cwd self-check named in §3 (one line, closes both the evasions and the unarmed-session question, and is patch-free since `17`'s revert list leaves dispatch owned by G.1). Related, same block: add the G.2 F-10 sequencing sentence — "apply `16` before, or with the opening of, the R.3 window: `docs/provenance/prerewrite-rev` is the pin `run_gate.sh` reads" — which the G.2 review §7 assigned to this README and is absent (measured: `prerewrite` appears once, line 148).
5. **[SUGGESTION] F-R3-5** `docs/provenance/owner-patches/README.md:131-141, 281-283` — evidence counts are pre-fold: "139 rows / 49 fail", "319 rows / 44 fail", "208 of 319 / 98 of 135" — the branch's scripts are 145/327 rows with baseline 53/54, patched residue 4 (archive) / 0 (worktree), and the whole-script armed count is 5, not 4. `WP-G.3.md` §10 carries the true numbers; the README paragraph never got the fold. (README:131's three-case-scripts green claim on the `16` tree reproduces for protected and push; for clean-room it is true only against a **checkout** tree — see §1.) Same family, same fix commit: one line at the top of `guard-clean-room-cases.sh` — "run `--guard-dir` against a patched **worktree**, not an archive tree, or the four `$primary` walk rows answer allow for the wrong reason" (the §1 sharpening).
6. **[NIT] F-R3-6** `git cherry-pick -n` / `git revert -n` mean `--no-commit`, not "skip hooks" — DENIED anyway. Spec'd exactly this way by the package prompt ("deny `-n` … for commit/merge/am/rebase/cherry-pick/revert"), fail-closed, note only.
7. **[NIT] F-R3-7** `guard_bash.sh` matches the owner-switch names as raw substrings, so an ordinary `grep` of the name or a commit message quoting a flag is denied (the runner hit this itself; report §10 says so). Accepted fail-closed behaviour; worth one sentence in the runbook's commit-hygiene notes.
8. **[NIT] F-R3-8** Report §4's G-14 transcript shows two F rows failing; my replay flips the capture row (defect caught — non-vacuity holds); the transcript is not byte-reproducible without the runner's exact driver.

## 9. Verification table

| check | command | result |
|---|---|---|
| full suite | `UV_FROZEN=1 uv run --no-sync pytest -q` | **1873 passed**, 75 s, coverage green |
| meta on branch state | `uv run --no-sync pytest tests/meta -q --no-cov` | **28 passed** |
| meta on applied trees | scratch worktrees, `05…15`, `…+16`, `…+17` | **1–2 FAILED** — findings 2–3, pre-existing, fires before `16` |
| prek | `UV_FROZEN=1 uv run --no-sync prek run --all-files` | **exit 0, 17 hooks Passed, none failed**; `git status --short` clean after |
| battery | 10 runs, §1 table | matches report §10 exactly (+ my two worktree runs) |
| patch integrity | §4 table | all pass; `final/` identity unverifiable (artifacts gone) |
| non-vacuity | §5 | exactly the claimed flips; controls hold |
| scope / trailers / secrets | §6 + branch diff | clean; gitleaks hook Passed |
| shared repo health | `core.bare` false before+after every battery; `worktree list` — all my scratch worktrees removed and pruned; `.wt/G.3` tree untouched and clean | ✓ |

**Verdict rationale.** The deliverable — patch 16 — is what it claims: every rule I probed measures as described, the environmental diagnosis is correct and I re-proved it end-to-end on worktree-based trees (patched chain: 0 FAIL; baseline: 50 = 44+6), the round-2 rows are exactly non-vacuous, the patch integrity table reproduces in full, scope is exactly the declared files, and the tests/prek gates on the branch are green. The findings are: one CHANGELOG self-contradiction to fix before merge (F-R3-1), two **pre-existing** meta-test landmines the owner must know detonate while applying the chain (F-R3-2/3, not this branch's code, not merge-blocking for 16's content but they do mean "Verify after applying" needs the fix or a README caveat), and wording/count hygiene (F-R3-4/5). None of them changes what patch 16 does.

**MERGE-CANDIDATE**
