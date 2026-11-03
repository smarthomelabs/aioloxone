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
