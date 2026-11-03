# REVIEW-F.2 — the clean-room and owner-only patch package

Reviewed: `wp/F.2-clean-room-enforcement` at `a65dce7` (the nine commits `cdcfdce..a65dce7`).
Judged against `docs/rework/prompts/WP-F.2-clean-room-enforcement.md`, as a package of
patches nobody applies: do the patches close L-2 / L-3 / L-14, do the case scripts prove it,
and is nothing edited in place.

**Verdict: NOT MERGED.** One CRITICAL, three PROBLEM. The CRITICAL is three lines in patches 05
and 08, and every finding here is contained in the package; none questions the design.

Branch identity moved while this review ran: the package was `wp/rework-wp-f2` at `cdcfdce`,
which was superseded by `wp/F.2-clean-room-enforcement`. The extra commit `06692ca`
("keep the four patches in the form the repository's own hooks produce") is an improvement —
the four patch files are now stable under `trailing-whitespace` and `end-of-file-fixer`.
Every number below is `a65dce7`, re-measured from scratch.

---

## 1. CRITICAL — `CLEAN_ROOM=1` switches owner-only write enforcement off

`guard_policy()` ends in `exit $?`, so the first call in `guard_bash.sh` is also the last:
the clean-room call at `scripts/guard/guard_bash.sh:101-103` exits the hook and the
owner-only `writes` call at `scripts/guard/guard_bash.sh:111` never runs. The helper is
`scripts/guard/_lib.sh:32-35` (patch 05, `+ exit $?`), the later call comes from patch 08,
whose own comment at `scripts/guard/guard_bash.sh:107-110` says "Not gated on `CLEAN_ROOM`:
the guard files are owner-only in every run". In the state R.3 runs in, the opposite is true.

Measured in a throw-away worktree at `a65dce7` with `05`–`08` applied, using the shipped
`protected-files-cases.sh --tree <worktree>`:

| `CLEAN_ROOM` | result |
|---|---|
| unset | `all protected-file guard cases behave` (70/70) |
| `1` | **22 protected-file guard case(s) wrong** |

Direct probes against the same guards (`GUARD_TEST_TREE` set, payload on stdin):

| command | switch unset | `CLEAN_ROOM=1` |
|---|---|---|
| `sed -i '' s/x/y/ uv.lock` | `BLOCKED … sed rewrites uv.lock (owner-only: uv.lock)` | **allowed** |
| `rm .pre-commit-config.yaml` | `BLOCKED … rm rewrites .pre-commit-config.yaml` | **allowed** |
| `cat x > .gitleaks.toml` | `BLOCKED … a redirection rewrites .gitleaks.toml` | **allowed** |

R.3 implementers work with `CLEAN_ROOM=1` (`guard-clean-room-cases.sh:113`, the R.3 runbook),
so the package's owner-only half is inert exactly when the clean room is live — and the guard
files, `AGENTS.md`, `.pre-commit-config.yaml`, `.gitleaks.toml` and `uv.lock` are writable from
the shell. `check_protected.sh` still catches it at commit time, which is the L-14 backstop,
not the gate the package promises.

Fix (applied and re-verified in a throw-away worktree, not committed):

- `scripts/guard/_lib.sh:34` — `exit $?` → `return $?`
- `scripts/guard/guard_bash.sh:102` — `… guard_policy clean-room || exit $?`
- `scripts/guard/guard_bash.sh:111` — `… guard_policy writes || exit $?`

With those three lines, all three case scripts pass with the switch unset **and** with
`CLEAN_ROOM=1`: `all clean-room guard cases behave`, `all protected-file guard cases behave`,
`all push guard cases behave`, six runs, and the three probes above deny in both states.
The three lines belong in patch 05 (the helper) and patch 08 (the call sites), so the
committed patch files change too.

## 2. PROBLEM — the package's own integration step turns the required gates red

`README.md:75-76` and `WP-F.2.md:233` tell the owner to apply `05`–`08` in this repository and
commit. In a throw-away worktree at `a65dce7` with the four patches applied:

```
$ uv run pytest tests/meta -q
FAILED tests/meta/test_agent_files.py::test_owner_patches_close_the_read_capability_gap
1 failed, 18 passed
$ uv run prek run --all-files
agent files meta test....................................Failed
pytest (fast subset, no network).........................Failed
```

One test, two causes that fire one after the other, both in `tests/meta/test_agent_files.py`:

- `:489` asserts the *committed* tree still shows the read gap. That is a snapshot of the
  pre-patch world: it is true today and false the moment patch 07 is committed.
  `WP-F.2.md:282` lists this as the non-vacuity proof ("applying the patched configs fails the
  gap test's committed half") — it is a proof once and a broken gate forever.
- delete that line and the same test still fails: `_patched_text()` (`:438`) replays the patches
  onto the working text and raises `AssertionError: … (the patch drifted)` when a hunk's context
  is already present, which is exactly the case once `07` is applied. So the test cannot survive
  its own success in either half.

The other new test, `test_guard_hooks_do_not_disagree_about_their_reach`, does pass with the
patches applied: the durable three-host parity proof is sound.

`agent-files-test` and `pytest-fast` are `pre-commit` hooks, so the owner cannot commit the
applied patches: hard rule 12 (`prek run --all-files` and `pytest` pass) is unreachable in the
state this package tells the owner to create.

Fix, in the test file only:

- delete `:489` and the "Non-vacuous: it fails on the committed tree" sentence in its
  docstring; the durable direction is already asserted at `:492-495` (the patched state must
  close the gap for all three hosts), and it stays non-vacuous — stripping patch 07's
  `.claude/settings.json` section from the shipped patch makes the test fail.
- make `_patched_text()` treat an already-applied section as applied (detect the `+` side at
  the anchor and skip the section) instead of raising, so the parity rule keeps judging the
  post-patch state after the owner lands `05`–`08`.

## 3. PROBLEM — `.claude/settings.local.json` is an open side door to the hook config

`.gitignore:11` ignores `.claude/settings.local.json`. It is absent from
`scripts/guard/protected-paths.txt`, from `.github/CODEOWNERS`, from patch 07's deny list and
from the "not closed" table in `WP-F.2.md` §5. Claude Code merges that file into the hook
configuration, so a run can write a local settings file that overrides what patch 07 installs,
and `check_protected.sh` can never see it because it is never staged. The edit tool and the
shell both take it today; patch 08's stated point is that the agent configuration is
owner-maintained.

Fix: in `_policy.py` `edit_rules()`, deny edits to git-ignored agent configuration
(`.claude/settings*.json`, `.opencode/**`, `.codex/**`) rather than relying on the staged-tree
list for files the index never sees, and add the must-deny row to
`protected-files-cases.sh` (section A) so the hole stays closed. If the owner prefers to leave
it open, it belongs in §5 as a named, accepted hole.

## 4. PROBLEM — `WP-F.2.md` §5 promises something the guard does not do

`WP-F.2.md:266` states that `uv add <approved package>` under `CLEAN_ROOM=1` is "still
allowed", because `pip download` / `uv pip` / `uv add` / `uv tool` are "denied only when the
*name* is the reference's". Measured against the applied guards, the rule is a blanket deny
(`scripts/guard/_policy.py:744`, reached only under `CLEAN_ROOM=1`; all five are allowed with
the switch unset):

```
uv add httpx                     -> BLOCKED … installing from the package index is not how this lane gets code
uv add hypothesis                -> BLOCKED …
uv pip install pytest-benchmark  -> BLOCKED …
pip install rich                 -> BLOCKED …
uv tool install ruff             -> BLOCKED …
```

So WP-F.3's approved dependency additions stop working mid-R.3, and the report tells the
reader they are fine. Either gate the rule on the reference's names, as the row claims, or move
the row to "not closed: an approved addition needs the owner's shell escape" and say so in
`RUN-R.3`.

## 5. MINOR — the in-memory replay is not identical for every file

`WP-F.2.md:283` claims the meta test's in-memory replay matches `git apply` "for every file the
patches touch". Replaying `[05,06,07,08]` from a pristine `a65dce7` and comparing to the
`git apply` result: identical for 7 files, and `_patched_text()` raises for
`scripts/guard/_policy.py` (patch 07's hunk) and `scripts/guard/check_protected.sh` (patch 08's
hunk). No test asks for those two today, so it is latent, but the blank context lines that
`06692ca` accepted are exactly what the helper cannot anchor. Fix: normalise an empty line in a
hunk to `" "` when matching, and correct the §6 row to name the two files.

## 6. MINOR — `guard-clean-room-cases.sh` misjudges a flag and lies from a worktree

The script accepts only `--guard-dir` (`guard-clean-room-cases.sh:32-34`) and silently ignores
anything else in `$1`, so `guard-clean-room-cases.sh --tree <dir>` tests `scripts/guard`
resolved against the *caller's* directory, not the tree named. Because `dir` stays relative
(`:88` runs `cd "$cwd" && bash "$dir/$guard"`), every row that passes a `cwd` cannot find the
guard and is scored `allow`:

- run from the shared checkout with `--guard-dir scripts/guard` → `112/112`;
- run from a worktree with `--tree <worktree>` (the flag `protected-files-cases.sh` uses) →
  **10 rows report false failures**;
- run in a standalone clone the same way → 20 false failures.

One-liner: `dir="$(cd -- "$dir" && pwd)"` after `:34`, plus `[ $# -eq 0 ] || [ "$1" = --guard-dir ]
|| { echo "usage: …" >&2; exit 2; }`. The report's own round-2 command (`WP-F.2.md:176`) is
fine; `README.md:58` invites the trap.

## 7. MINOR — the apply-order claim is stronger than the facts

`README.md:31-32` and `WP-F.2.md:221-222`: "each patch's hunks are generated against its
predecessor's output". `05 06 08 07` applies cleanly and yields a tree checksum identical to
`05 06 07 08`, and `05 08` applies on its own; `07` alone and `08` alone are correctly rejected
(`_policy.py` must exist first). "Apply in order" is good advice — keep it — but the literal
claim is not true for `07`/`08`.

---

## What holds, re-measured

- Scope and "nothing edited in place": `git diff --name-only cdcfdce a65dce7` is 11 files — the
  four patches, `README.md`, two case scripts, `guard-push-cases.sh`, the meta test,
  `CHANGELOG.md`, the report. `scripts/guard/**`, `.github/CODEOWNERS`, `.claude/settings.json`,
  `opencode.json`, `.pre-commit-config.yaml`, `.github/workflows/ci.yaml`, `uv.lock`,
  `AGENTS.md` and `scripts/provenance/**` are byte-identical to `cdcfdce`. No `owner-patches/work/`
  directory, no AI or DCO trailers in any of the nine commits.
- The four patch files are stable under the repository's own hooks:
  `prek run trailing-whitespace` / `end-of-file-fixer` on them → Passed, 0 files changed.
- Gates at the tip, in a throw-away worktree: `uv run pytest` → **1776 passed**;
  `uv run prek run --all-files` → **17 hooks Passed, 0 Failed**; `uv run pytest tests/meta -q` →
  **19 passed**.
- Round 1, guards as the branch has them: clean-room `53 wrong`, push `all push guard cases
  behave`, protected-files `38 wrong` (25 pass, 40 fail, 1 skip for the not-yet-existing
  `CODEOWNERS`). Round 2, with `05`–`08` applied: `112/112`, `19/19`, `70/70`. Round 3, with
  `CLEAN_ROOM` unset: the 10 spec-team allowance rows all allow. All three reproduce the report.
- Finding coverage: every L-2, L-3 and L-14 row in `WP-F.2.md` §2 has a must-deny case, including
  `sed -i` on a guard file, `git checkout <rev> -- <owner path>`, `git commit -F` with a forged
  trailer, the `.wt/<lane>/` prefix rows and the `.wt/main` lockout, and the must-allow rows keep
  the lane's own work working (`git rm`, `stubgen`, rebuild reads, gate output in `/tmp`).
- Owner-only list parity: 15 entries in `scripts/guard/protected-paths.txt` (the `+` prefix is
  the documented "new file under this path is allowed" marker, `_policy.py:766-776`) mirrored
  1:1 in `.github/CODEOWNERS`, `@OWNER` placeholder only, no real names, serials or paths.
- Recorded captures are denied in the shell and in the edit guard (`rm`, `Edit`, `sed -i` on a
  `tests/fixtures/recorded/**` file all `BLOCKED`).
- `.github/CODEOWNERS` and the report's "not applied anywhere" state are accurate: patches
  `01`–`04` are untouched rows, `02b` is not applied, `05`–`08` are unapplied here.

## Notes on the environment

- Another session was moving `HEAD` and rewriting branches in this repository during the review
  (`main` moved twice; `review/F.2-findings` was recreated from the new package branch). Two
  probes that had looked like defects on the superseded tip were re-run with correct controls on
  `a65dce7` and do **not** reproduce — the `.r3-forbidden` read side behaves as documented
  (a listed path denies only while it still holds the body the removal commit deleted, and the
  copy that would create an unreadable duplicate is itself denied). They are not reported here.
- `scripts/__pycache__/sync-agent-files.cpython-314.pyc` is tracked, so running the tests dirties
  the tree. Outside F.2's scope, but it will show up in the owner's `git status` during the
  apply-and-commit step; `git rm --cached` it in a separate one-line commit.
- Scratch worktrees used for this review were created under `.wt/` and removed;
  `git worktree list` shows only the package and review worktrees for F.2.

## Not done

No merge, no push, no comment on the package branch, no change to `wp/F.2-clean-room-enforcement`.
The candidate fixes in findings 1 and 2 were applied only inside throw-away worktrees and are
gone; the only commit in this review is this file.

VERDICT: **NOT MERGED** — fix finding 1 (three lines, and its must-deny rows must run under
`CLEAN_ROOM=1` so it cannot regress), finding 2 (the owner must be able to commit the applied
patches), finding 3 (name it or close it) and finding 4 (correct the §5 row), then re-review.

---
---

# Second pass — the delta `a65dce7..d792a5d` and the merge surface

Reviewed: the seven-commit delta on `wp/F.2-clean-room-enforcement` (`cdcfdce..d792a5d`
overall; delta `a65dce7..d792a5d`, 11 files), against `main` at `6f06363`. Scope per
the round-1 verdict: the delta and the merge surface only. All numbers below were
re-measured from scratch in throw-away worktrees (removed; only the package and the
two review worktrees remain). Nothing on `wp/F.2-clean-room-enforcement` was edited.

**Verdict: MERGE-CANDIDATE.** All seven findings are closed and regression-proofed;
the merge against current `main` simulates clean with zero conflicts. Three new
MINORs are documentation-only (§ New notes) — none blocks the merge, and two of
them are best fixed by the owner in the merge commit itself.

## Correction to the round-1 environmental note

The 3 clean-room round-2 FAILs the WP-F.2 report §6 blamed on "the shared checkout
momentarily `bare = true` (owner tooling mid-operation)" were **real damage, not a
transient**: the shared repository's `.git/config` carried `core.bare=true`, a leak
from some lane's hook environment. The orchestrator has since reset it to `false`
and verified the parked checkout clean (the same incident class as the shared
`core.hooksPath` leak recorded in `docs/rework/reports/WP-F.8.md` — hook
environment leaking into shared state). Per the correction, the rule's
fail-open-on-unreadable-checkout behaviour was **not** the cause of those rows;
the checkout simply was not the readable repository the rule probes.

Re-run in the healthy environment, in this second pass: **115 PASS, 0 FAIL** for
`guard-clean-room-cases.sh --guard-dir <patched>` — all three formerly-failing
rows (`read:`/`ocread:` of `$primary/src/aioloxone/protocol/ll.py`, the
`$primary/dist/*.whl` allow-row) now behave. The report §6's own prediction
("Re-run that round once the shared checkout is back to normal; three PASS
expected, no code change") is confirmed; its "112 behave, 3 fail" row is superseded
by 115/0 and should be updated by the lane or the owner at merge.

## Finding-by-finding re-verdicts

### 1. CRITICAL — `CLEAN_ROOM=1` disabled owner-only writes: **CLOSED, regression-proofed**

- `scripts/guard/_lib.sh:40` ends `guard_policy` with `return $?`; the clean-room
  call site `guard_bash.sh:103` and the owner-only call site `guard_bash.sh:114`
  each carry `|| exit $?`; `guard_paths.sh:19` stays the adapter's last command so
  its return code ends the hook. Read the regenerated hunks of patches 05 and 08:
  exactly these three lines plus comments — nothing else changed in the adapters.
- Re-derivation in a throw-away detached worktree at `d792a5d` (05→06→07→08 applied
  with `git apply`, no failures): `protected-files-cases.sh --tree <patched>` →
  **81/81 with `CLEAN_ROOM` unset and 81/81 with `CLEAN_ROOM=1`** (70 rows from
  round 1 + the 11 new ones), including every new must-deny row under the switch.
- Six direct probes against the patched guards, **deny in both switch states**:
  `sed -i … uv.lock`, `rm .pre-commit-config.yaml`, `cat x > .gitleaks.toml`,
  `cd docs && rm ../uv.lock`, `echo x > .claude/settings.local.json`,
  `echo x > .codex/config.toml`.
- Unpatched-tree non-vacuity re-measured too: `--guard-dir scripts/guard` → 27
  pass, 49 FAIL lines, "47 wrong", 1 skip — the 11 new rows fail there as they must.

### 2. PROBLEM — patch-apply turned the gates red: **CLOSED**

- Unpatched tree: `uv run pytest tests/meta -q` → **19 passed**. Fully-patched
  throw-away tree: **19 passed** — the replay counts already-applied sections as
  applied (exercised: patch 07 *is* applied there, and `_patched_text()` returns
  the applied text without drift errors).
- Non-vacuity, coarse form: stripped patch 07's whole `.claude/settings.json`
  section from the shipped file → `test_owner_patches_close_the_read_capability_gap`
  FAILS ("an owner patch must touch .claude/settings.json"). Fine-grained form:
  stripped only the `"matcher": "Edit|Write|…|Read|Grep|Glob"` upgrade lines →
  the test FAILS naming the un-routed read tools at `guard_paths.sh`. Restored both
  times; `git status` back to intended files.
- `test_guard_hooks_do_not_disagree_about_their_reach` still passes unpatched and
  patched (the durable three-host parity proof).

### 3. PROBLEM — `.claude/settings.local.json` side door: **CLOSED**

- Edit tool (`guard_paths.sh`): writes to `.claude/settings.local.json`,
  `.opencode/**` and `.codex/**` DENY in both switch states; reads of the same
  paths ALLOW in both states (verified with correct `tool_name`/`tool` payloads —
  a payload that omits the tool name falls to the edit rules and denies, which is
  the fail-safe direction). Shell (`_policy.py` mode `writes` via `protected_write`):
  `echo x >`, `sed -i`, `rm` on the same paths DENY in both states; `cat` ALLOW.
  `.claude/settings.json` reads also stay allowed — a guard can read its own source.
- `.agents/skills/**`: edit and read both ALLOW — the deliberate carve-out is
  stated in the WP-F.2 report §8 finding-3 row ("maintaining skills is legitimate
  agent work").
- `protected-paths.txt` additions are `.claude/settings.local.json` and `.codex/` —
  pure paths, nothing secret; CODEOWNERS mirrors the 15 index-visible entries 1:1
  with `@OWNER` placeholders only (the two git-invisible paths are guard-side by
  design, since a staged-tree hook and a review half cannot cite what git never
  shows). Phrasing nit only: `.codex/` is *untracked*, not git-ignored (§ New
  notes N3).

### 4. PROBLEM — blanket package-index deny vs the §5 claim: **CLOSED (code chosen)**

- Measured against the patched guards with `CLEAN_ROOM=1`: `uv add httpx` ALLOW,
  `uv add --dev hypothesis` ALLOW, `pip install attrs` ALLOW; `uv add pyloxone-api`
  DENY, `pip download pyloxone-api …` DENY. Case-script pair in place (3 must-allow
  rows + the existing deny rows), all passing in the 115/0 run.
- `segment_package` adds **no new name literals**: after the verb/sub-verb gate it
  tests the operands through the existing `clean_inputs` blanking and the existing
  `TAINTED_TEXT` patterns — the same vocabulary every other clean-room rule uses —
  and those patterns are compiled `re.IGNORECASE`, so casing adds nothing an
  already-tainted command could use to slip past (e.g. `pip download PyLoxone-API`
  denies). Encoding/glob games (`pyloxone*`, percent-encoded spellings) are outside
  the guard's existing threat model exactly as they are for `segment_tainted` —
  this is a footgun guard, not a sandbox, and the name gate does not widen that gap.
- §5/CHANGELOG/README/§8-F.3-handoff rows now say name-gated; matches the code.

### 5. MINOR — replay not byte-identical: **CLOSED**

`_hunk_rows()` reads an emptied context line back as `" "`. Replaying the four
patches in memory from this review worktree and comparing to the `git apply`'d
throw-away tree: **identical 12/12**, including the two that previously diverged
(`scripts/guard/_policy.py` under patch 07, `scripts/guard/check_protected.sh`
under patch 08) — both spot-checked individually. Adjudicating the report's
finding-5 attribution against the OLD row filter, reproduced faithfully: the old
helper RAISES on exactly `_policy.py` and `check_protected.sh`; `check_commit_msg.sh`
(a pure new-file hunk, no context at all) never diverged. See N1.

### 6. MINOR — case-script flag handling: **CLOSED**

- `--help` → exit 0 (both scripts, plus `guard-push-cases.sh`); unknown flag →
  message + usage + exit 2; `--tree`/`--guard-dir` resolved to absolute before any
  row's `cd` can repoint them (`dir="$(cd -- "$dir" && pwd)"` in both).
- The old trap re-run from THIS review worktree:
  `guard-clean-room-cases.sh --tree <patched>` → "unknown argument: --tree" + usage
  + exit 2. The silent wrong-tree run is now impossible by refusal, and that
  script documents `--guard-dir` as its flag. `protected-files-cases.sh --tree`
  runs the named tree from any caller (used for all 81-row runs below, invoked
  from this worktree against another worktree's tree).
- `bash_case` gained per-row env pinning — that's how the finding-1 rows run under
  `CLEAN_ROOM=1` inside an otherwise-unset run.

### 7. MINOR — apply-order overstatement: **CLOSED**

Re-measured the full matrix in throw-away worktrees: `06` alone REJECT, `07` alone
REJECT, `08` alone REJECT; `05 08` applies; `05 06 08 07` and `05 06 07 08` yield
the **identical tree hash** (`ac5c4327…`, compared also against the other worktree's
fully-applied tree — equal apart from the base's tracked `.pyc`, which pytest
rewrites and which no longer exists on `main`). README and report §3 now state
exactly these facts, with "apply in the numbered order" kept as the rule of
practice.

## The conftest commit `3354464` — judgement: legitimate, keep

- **Hazard reproduced as described.** In a throw-away worktree with the root
  conftest reverted to `a65dce7`, exporting a hook's worst environment
  (`GIT_DIR=<gitdir> GIT_INDEX_FILE=<gitdir>/index`) and running
  `pytest tests/provenance`: **2 failed, 76 passed, 14 errors**, and the scratch
  `git add -A` rewrote the OUTER index — 480 files staged for deletion
  (`git diff --cached --stat`). With the branch's conftest, the identical
  invocation: **all green, `git status` unchanged** (111 passed here for
  provenance+meta; full suite 1776 passed; the report's numbers reproduce).
- **Scope.** Root `conftest.py` is outside F.2's declared file list and the
  affected tests belong to WP-F.1's provenance suite. It is nonetheless a
  guard-hygiene fix, not scope creep: with owner hooks installed, the fast-tests
  hook runs this suite inside every `git commit`, and without the fix **no Python
  file could be committed from any linked worktree** without reaching for the
  hook's verify-skip escape or its skip-variable siblings — precisely the escapes
  this package argues an agent must never take. Splitting it into its own WP would
  have blocked the branch's own Definition of Done; the commit message and report
  §8 flag it to the reviewer, which is the right handling. The orchestrator's
  remediation of the shared `core.bare=true` corruption and the `core.hooksPath`
  leak (recorded in `docs/rework/reports/WP-F.8.md`) removes the *environment*
  half of this incident class; the conftest defends the remaining half — hook-env
  inheritance into scratch repositories — and belongs in the merge.
- **Weakening check.** The unset list (`GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`,
  `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_COMMON_DIR`,
  `GIT_PREFIX`) is exactly git's locating plumbing. Nothing in `tests/`, `scripts/`
  or `src/` reads or sets any of them (grep over the suite: zero hits outside
  `conftest.py` itself), and every test roots its git by cwd or `-C`, so no real
  test stops seeing anything it needs. CI runs hooks outside a commit and is
  unaffected.

## New notes (none blocks the merge)

- **N1 (MINOR, report accuracy).** WP-F.2 §8 finding-5 row attributes the
  round-1 divergence to "`check_commit_msg.sh` (empty-line context)". Measured
  against the old filter, the diverging files were `_policy.py` (patch 07) and
  `check_protected.sh` (patch 08); `check_commit_msg.sh` is created by a pure
  add-hunk and never diverged. The fix and the 12/12 claim are correct; the
  named file is wrong. One-word correction in the next report touch.
- **N2 (MINOR, README at merge).** The branch README says "Ten patch files" and
  adds a row for `10` — but the branch itself ships nine, and `main` additionally
  carries `09-uv-lock-r3-dev-deps` with no row. The **merged** tree holds eleven
  patch files against a README listing ten (no `09` row). `main`'s README was
  already stale ("Five patch files"), so this is continuity of a known drift, not
  branch damage — but the merge commit (or its immediate follow-up) should count
  eleven and add the `09` row. Same place: README:86 still says "38 protected-file
  rows" fail unpatched; the regenerated script measures **47 wrong** (49 FAIL
  lines), as report §6 itself states.
- **N3 (NOTE).** §8 finding-3 row calls `.codex/` "not imported"; it is simply
  untracked (only `.claude/settings.local.json` is git-ignored per
  `.gitignore:11`). Behaviour is right either way — the deny is by path, and the
  `protected-paths.txt` entry gives the staged-tree hook the backstop for the day
  it *is* tracked.

## Scope and hygiene — measured, all clean

- `git diff --name-only a65dce7..d792a5d` = exactly the 11 declared files.
- Zero protected files in the tree: `scripts/guard/**`, `.claude/**`,
  `opencode.json`, `.opencode/**`, `.github/**`, `.pre-commit-config.yaml`,
  `AGENTS.md`, `uv.lock` byte-identical to the branch base — the patches are the
  only carrier. No `owner-patches/work/`.
- The four patch files are stable under the repository's own hooks:
  `prek run trailing-whitespace` / `end-of-file-fixer` on them → Passed.
- Anchored trailer grep over `cdcfdce..HEAD`: zero `Co-Authored-By` /
  `Assisted-by` / `Signed-off-by` trailers (one prose mention describing what the
  commit-msg hook blocks — not a trailer).
- Tracked `.pyc`: `git diff a65dce7..d792a5d -- scripts/__pycache__` empty — the
  runner's mtime-alignment trick left content untouched; the file self-heals at
  merge when `main`'s deletion (eab2105) carries through (verified in the
  simulation: both `.pyc` paths merge to `D`).
- Gates on the branch tip: `uv run pytest` → **1776 passed**;
  `uv run prek run --all-files` → all hooks pass except the base-only
  `agent-files-test` "files were modified by this hook" on the tracked `.pyc`
  (the report's documented base artifact; the tests inside it pass; a
  back-to-back run can go green, as observed here — gone at merge).

## Merge surface against `main` (`6f06363`)

Simulated in this review worktree with `git merge --no-ff --no-commit main`
(then aborted): **clean, zero conflicts.** Concretely:

- `CHANGELOG.md` auto-merged (both sides appended under `## Unreleased`).
- `uv.lock` untouched by the branch and untouched by the merge (`git diff
  --cached HEAD -- uv.lock` empty). `pyproject.toml` comes over from `main`
  (F.3's dev deps) with `uv.lock` deliberately stale — that is main's
  patch-09-window state, expected; keep `UV_FROZEN=1` for hooks until the owner
  applies patch 09.
- Tracked `.pyc` deletions from `main` (eab2105) carry through as `D` — the
  merge removes `scripts/__pycache__/sync-agent-files.cpython-314.pyc` and the
  `tests/meta/__pycache__` one, killing the `agent-files-test` base artifact.
- `tests/meta/test_agent_files.py`: `main` has not touched it since the merge
  base (only `test_repo_hygiene.py`, which the branch does not touch; F.4's
  `587c9c0` is a docs commit and predates the base) — **no conflict, no
  resolution needed** (measured, not just predicted).
- `conftest.py`: `main` has a root conftest since before the base and has not
  touched it since — the branch's +22 applies as the only change; no conflict
  (measured).
- With the merge simulated in place: `uv run pytest tests/provenance tests/meta -q
  --no-cov` → **147 passed** (the branch conftest coexists with main's expanded
  F.1/F.3 provenance suite).

### Merge instructions for the owner

1. `git switch main && git pull` (tip `6f06363` or later).
2. `git merge --no-ff wp/F.2-clean-room-enforcement` — expected clean (verified);
   if `main` has moved again, re-check only `CHANGELOG.md` and
   `docs/provenance/owner-patches/README.md` first.
3. In the merge commit (or one follow-up): fix the README to "Eleven patch
   files", add the `09-uv-lock-r3-dev-deps` row, correct "38 protected-file
   rows" → 47 (N2), and refresh report §6's clean-room row to 115/0 now the
   shared checkout is healthy (environmental correction above).
4. `uv run pytest && uv run prek run --all-files` → both green with the `.pyc`
   deletion in.
5. Apply owner patches `05`→`08` in the numbered order per
   `docs/provenance/owner-patches/README.md` (both repositories; `07`'s
   lane-specific four lines go to the integration repo per the README),
   then `uv run prek install --hook-type commit-msg`, the three case scripts
   (expect 115 / 19 / 81, and 81 again under `CLEAN_ROOM=1`), and
   `uv run pytest tests/meta -q`.

## Verification table (this pass)

| check | result |
|---|---|
| 05→06→07→08 `git apply` on a throw-away `d792a5d` tree | all four apply, uneventfully |
| `protected-files-cases.sh --tree <patched>`, `CLEAN_ROOM` unset | 81 PASS / 0 FAIL ("all behave") |
| same, whole script under `CLEAN_ROOM=1` | 81 PASS / 0 FAIL |
| six direct write probes, both switch states | 12/12 deny |
| `guard-clean-room-cases.sh --guard-dir <patched>` (healthy env) | **115 PASS / 0 FAIL** — the 3 formerly-"environmental" rows PASS |
| `guard-push-cases.sh --guard-dir <patched>` | all behave (19/19) |
| unpatched non-vacuity: clean-room / protected-files | 62 behave 53 wrong / 27 pass 49 FAIL lines "47 wrong" 1 skip |
| `pytest tests/meta -q` unpatched tree / patched tree | 19 passed / 19 passed |
| gap-test non-vacuity: strip 07's settings section / strip matcher lines only | FAILS naming the file / FAILS naming the read gap; restored |
| finding-3 matrix (edit+shell, reads+writes, both switch states) | writes deny, reads allow, `.agents/skills/` allowed both ways |
| finding-4 probes | `uv add httpx`, `uv add --dev hypothesis`, `pip install attrs` allow; `uv add pyloxone-api`, `pip download pyloxone-api …` deny (all `CLEAN_ROOM=1`) |
| replay vs `git apply`, all 12 touched files | identical 12/12; old-filter reproduction raises only on `_policy.py` + `check_protected.sh` |
| apply-order matrix | 06/07/08 alone reject; `05 08` applies; `05 06 08 07` tree == `05 06 07 08` tree |
| conftest hazard, unfixed tree + exported `GIT_DIR`/`GIT_INDEX_FILE` | 2 failed, 14 errors, outer index corrupted (480 files) — reproduced in throw-away tree |
| conftest fix, same invocation | all green, index untouched |
| `uv run pytest` on the branch tip | 1776 passed |
| `uv run prek run --all-files` on the branch tip | only `agent-files-test` fails, on the base-only tracked `.pyc` (documented, gone at merge) |
| `git merge --no-ff --no-commit main` in the review worktree | clean, zero conflicts; `.pyc` deletions carried; `uv.lock` untouched |
| merged tree: `pytest tests/provenance tests/meta -q --no-cov` | 147 passed |
| protected files byte-identical to branch base; trailers; patch-hook stability | 0 protected files in delta; 0 trailers; whitespace/EOF hooks Passed |
| throw-away worktrees | created under `.wt/`, removed; `git worktree list` shows only F.2 package + review worktrees |

## Not done

No merge, no push, no comment on the package branch. The first-pass report above
is untouched except for the restoration of this file onto the review branch
(`git checkout 3edb5b4 -- …`, byte-identical, then this section appended). The
only commits are this file on `review/F.2-findings-b`.

VERDICT: **MERGE-CANDIDATE** — findings 1–7 closed and regression-proofed; the
conftest is legitimate guard hygiene with the hazard reproduced both ways; the
merge simulates clean. Owner: follow the merge instructions, fold the N1/N2
README corrections into the merge commit, then apply patches 05–08.
