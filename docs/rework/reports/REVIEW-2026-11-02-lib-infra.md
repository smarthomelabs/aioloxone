# Library infrastructure review — aioloxone @ 44b9a80 (2026-11-02)

20 findings: 5 blocking-for-R.3, 11 major, 4 minor. Reproduced in a throwaway detached worktree.
Placeholders: REF = the reference checkout forbidden to implementers; SHARED = ~/github/aioloxone;
MAINWT = ~/github/aioloxone/.wt/main. Full evidence is in each WP-F file's Findings section.

| id | severity | where | finding | package |
|---|---|---|---|---|
| L-1 | blocking | `RUN-R.3.md:66-77,108-117`, `similarity.py:101` | the kept public interface alone fails "0 % exact vs prerewrite@7de6aed" (stubgen of 8 modules all over threshold; contract 48.9 % exact) | F.1 |
| L-2 | blocking | `.claude/settings.json:43,49`, `_lib.sh:16`, `guard_paths.sh`, `guard.ts:22`, `RUN-R.3.md` | which guard runs depends on the host's start dir; SHARED sits on `wp/A.2-day-wip` (170 behind main, no clean-room block); a root above the lane worktree lets protected edits through | F.2, F.3 |
| L-3 | blocking | `guard_bash.sh:94-105`, settings `Read(./legacy/**)`, `opencode.json`, `guard.ts` | with CLEAN_ROOM=1 only the direct `cat REF/...` is denied: `true && cat …`, `cd REF`, `git -C REF show`, `git show HEAD~1:src/…`, `git log -1 -p`, MAINWT reads, symlink alias all pass; OpenCode read/grep/glob not hooked; case script covers none | F.2 |
| L-4 | blocking | `RUN-R.3.md:11-24` | `tests/controls/fixtures.py` (shared by two parallel lanes), `tests/controls/test_structure_mapping.py`, the Ported structure fixture have no lane; harness "moved" not rebuilt | F.3 |
| L-5 | major | `RUN-R.3.md:98-119`, `run_gate.sh:108-117`, `RUN-A.*` | run_gate.sh always exits 0 in report mode; `--blocking` fails on other lanes; prerewrite scan covers src only, not tests | F.1, F.3 |
| L-6 | major | `run_gate.sh:59-67`, WP-R §8 | defaults miss the reference's current branch (12 vs 19 flags, different sets); WP-R §8 `--ref` command exits 2 | F.1 |
| L-7 | major | `run_gate.sh`, `ci.yaml:139-158` | no reference corpus in CI / after R.4 → blocking mode passes vacuously ("similarity ran: 0", exit 0) | F.1, F.5 |
| L-8 | major | `citations.py:129,232,167-193` | `provenance-allow` marker and own-module-name logic let citations through | F.1 |
| L-9 | blocking | `pyproject.toml`, `uv.lock` | hypothesis, pytest-benchmark, mutmut not installed; lock is owner-only and four lanes would each change it | F.3 (+ owner patch) |
| L-10 | major | RUN-R.3, `test_contract.py` | binding stubs are git-ignored scratch, nothing compares them with rebuilt modules; integration venv points at SHARED's stale branch | F.1, F.3 |
| L-11 | major | `QUEUE.md:38`, `RUN-A.6.md:3,20`, prompts README `:44` | A.6/A.7/A.13–16 dispatchable without the WP-R R.3 gate | F.3 |
| L-12 | major | prompts README, REVIEW-template, WP-R, owner-patches README | stale/contradictory process docs (cite reference in commit bodies, venv in reference checkout, no provenance step, worktree conventions, template's `worktree add main` fails, "none applied") | F.3 |
| L-13 | major | `.agents/skills/**` | 29 reference citations in 13 skill files, incl. an identifier and a value only knowable from the reference; skills are required R.3 reading | F.4 |
| L-14 | major | `check_protected.sh`, guards | protected files protected only against Edit/Write; staged edits, `sed -i`, `git checkout <branch> -- guard` pass; no commit-msg hook, no CODEOWNERS — a lane could switch its guard off | F.2 |
| L-15 | major | `ci.yaml:131-132` | gitleaks `--pre-commit --staged` in CI scans nothing | F.5 |
| L-16 | major | `pyproject.toml` | sdist ships 444 files incl. docs/rework, owner patches, guards, workflows, Ported fixture (wheel clean) | F.5 |
| L-17 | minor | `release.yaml` | publishes without tests/provenance/content checks; actions pinned by tag | F.5 |
| L-18 | minor | `scripts/__pycache__`, `tests/meta/__pycache__` | tracked .pyc files dirty every worktree | F.4 |
| L-19 | minor | `sync-agent-files.py:54` → `copilot-instructions.md:13` | tells Copilot to flag a missing Assisted-by/Co-Authored-By — opposite of rule 11 | F.4 |
| L-20 | minor | `AGENTS.md` | repo map lists missing files, omits docs/spec, scripts/provenance, tests dirs; coverage claim wrong; no pointer to clean-room rules | F.4 |

Owner action outside the packages: switch SHARED back to `main` or stop using it as any session's project directory.
