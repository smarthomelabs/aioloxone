# WP-H.4: Dispatch that cannot silently skip the removal, and a runbook the guard accepts

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/H.4-dispatch-and-runbook` off `main` |
| Depends on | – (coordinate with WP-H.2, which also edits `dispatch.sh`: land H.2 first, or rebase) |
| Runs in parallel with | WP-H.5 |
| Size | M (≈ 1 day) |
| Merge before R.3 | **yes** — A-8 can leave a lane with every body on disk; A-13 makes the preflight fail |
| Role | orchestrator tooling and docs, run **without** `CLEAN_ROOM` |

## Findings carried

- **A-8** (major) — on macOS `/bin/bash` 3.2 the removal loop's `< <(printf …)` process
  substitution intermittently hit EOF and ate the outer `git ls-files` stream: the first
  five dispatches produced an **empty** removal commit (`--allow-empty`) with no error.
- **A-13** (major, false positive) — the guard denies RUN-R.3's own lane lines verbatim:
  `:297`, `:300`, `:415–419`, `:422`, `:423` (`uv run …` without `--no-sync`, the `$(…)`
  on 423) and `:292` (`git merge-base --is-ancestor`, not on the clean-room git allow-list).
  The preflight's "must exit 0" step cannot pass.
- **A-14** (major, false positive) — inside the OpenCode sandbox `uv run --no-sync python -V`
  fails (`failed to canonicalize path …/.venv/bin/python3: Operation not permitted`)
  because the `.wt` deny also covers the lane's parent metadata; `git status` prints EPERM
  for `legacy/` files.
- **A-15** (minor, false positives) — pathless Glob of `docs/spec/**/*.md`, `ls`/`rg` of
  shared package directories, `rg … ~/Library/Caches/pyloxone` without a trailing slash,
  the Grep tool on `docs/spec` with the old project's name as the pattern, armed
  `git tag -l` — all denied.
- **A-18** (minor) — `guard-clean-room-cases.sh` depends on the owner's `.wt/main` layout;
  5 rows fail in a clean clone, so the preflight cannot pass elsewhere.

## Deliverables

1. `dispatch.sh`: replace the process-substitution loop with a single
   `git ls-files -z | grep -zFxf <plan>`-style pass (no nested reads of a shared stream);
   after the removal commit, compare `git show --name-only --format= <removal>` with the
   plan (row ∩ forbidden, or with WP-H.2 the lane repository's stub list) and **refuse**
   on any difference, including an empty commit. Drop `--allow-empty`.
2. RUN-R.3: every lane command spelled the way the guard allows (`uv run --no-sync …`, no
   `$(…)` in a lane line, an allowed form of the ancestry check or the check moved to the
   orchestrator). Add `tests/r3/test_runbook_lines_pass_the_guard.py`: extract every
   fenced lane command from RUN-R.3 and feed it to the armed guard; all must exit 0.
3. The A-14 and A-15 false positives: fix as owner patch
   `docs/provenance/owner-patches/21-r3-false-positives.patch` (sandbox profile scoping,
   Glob without path resolved against the lane, read-only `ls`/`rg` of a shared package
   directory allowed when every hit is a stub or a Clean file, the cache path with or
   without slash, `git tag -l` armed). Each fix comes with a deny case proving the same
   rule still denies the forbidden target.
4. `guard-clean-room-cases.sh`: take its roots from arguments/environment instead of the
   owner's layout; passes in a clean clone and in the owner's checkout.

## Tests and non-vacuity

- `test_dispatch_removal.py`: a synthetic repository where the plan has 30 files; the
  removal commit lists all 30; injecting the old loop (or an empty plan) makes dispatch
  refuse (record it). Run it 20 times in a loop on macOS bash 3.2 to show no empty commit.
- `test_runbook_lines_pass_the_guard.py`: deleting one `--no-sync` in RUN-R.3 makes it
  fail (record it).
- For every false-positive fix: the allowed case and its paired deny case.

## Out of scope

The lane repository design (WP-H.2), gate inputs (WP-H.3), the bypasses of WP-H.5.

## Rules

Orchestrator role, no `CLEAN_ROOM`. Protected files only as owner patches. Scrub `GIT_*`
before scratch repositories. Small conventional commits; no AI attribution trailers, no
agent `Signed-off-by`. Never push.

## Verification

```bash
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run prek run --all-files
bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir scripts/guard
```

## Report

`docs/rework/reports/WP-H.4.md`: the dispatch change and its 20-run evidence, every
RUN-R.3 line changed, patch 21 with each allow/deny pair, and the case-script run in a
clean clone.
