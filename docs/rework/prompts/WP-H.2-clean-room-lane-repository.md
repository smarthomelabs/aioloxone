# WP-H.2: Clean room by construction — each R.3 lane works in a repository that holds no derived code

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/H.2-clean-room-lane-repository` off `main` |
| Depends on | – (main at `ec3e6f1` or later: patches 05–08, 15, 16, 18, 10, 19 applied) |
| Runs in parallel with | WP-H.4, WP-H.5 (file-disjoint, see "Files"); **before** WP-H.3, which builds its gate on this package's lane layout |
| Size | M–L (≈ 2 days) |
| Merge before R.3 | **yes** — closes the red-team blockers A-1 … A-4 by design |
| Role | gate/orchestrator tooling, run **without** `CLEAN_ROOM` |

## Goal

Today a lane is a worktree of `aioloxone`: every other lane's derived body is still on
disk in it, the shared object store holds the whole history, and the guards are the only
wall between the lane and that code. The 2026-11-04 red team
(`docs/rework/reports/REVIEW-2026-11-04-lib-redteam.md`) read 1.1 MB of derived bodies,
the history of removed files and the reference through ordinary commands (A-1 … A-4,
A-17). Command filters cannot hide what is on the same disk.

After this package a lane is a **fresh, separate git repository** that never contained
derived code: built from an allow-listed snapshot, with no history before its own first
commit, its own object store and no link back to `aioloxone`. The guards stay as defence
in depth (WP-H.5); the lane simply has nothing to find.

## Findings carried

- **A-1, A-2, A-3** — other lanes' bodies on disk inside a lane, case variants on APFS,
  plain `cat`/`wc`/`git mv`/`uv build`/`pydoc`, mutate-to-unlock through `ruff --add-noqa`.
- **A-4** — lane-written code reads `git show HEAD~1:…` and `HEAD:legacy/…` through the
  shared object store; neither sandbox denies it.
- **A-17** — full derived trees outside every deny root (scratch copies).

## Design (implement this, deviate only with a stated reason)

1. **`scripts/r3/build-lane-repo.sh <lane>`** builds `$R3_LANES/<lane>/` (default
   `~/r3-lanes/<lane>`, outside `~/github`, never under a path containing the
   reference name):
   - copies, from the orchestrator's `main` checkout, **only** an allow-list:
     `docs/spec/**`, `docs/contract.md`, `docs/corpus.md`, `docs/provenance/contract-gate.md`,
     `docs/spec/contract-pending.md`, `docs/provenance/interface/**` (the snapshot),
     `schema/**`, `tests/corpus/**`, `LIVE-CHECKS.md`, `AGENTS.md`, `.agents/skills/**`,
     `pyproject.toml`, `uv.lock`, `conftest.py`, `scripts/guard/**`, `.claude/`,
     `opencode.json`, `.opencode/`, `.pre-commit-config.yaml`, `scripts/check_coverage.py`,
     and every **Clean** file of `docs/provenance/AUDIT.md` (bootstrap, packaging, test
     infrastructure);
   - writes, for every Ported/Exposed module of **every** lane, the interface stub only
     (`stubgen` output from `docs/provenance/interface/`), so imports resolve and nothing
     derived exists — not only the lane's own row (this is what A-1/A-2 needed);
   - does **not** copy `legacy/`, `src/` bodies, `tests/` files classified Ported/Exposed,
     `dist/`, `.git`, `docs/rework/**` (reports name old-project paths), or anything not on
     the allow-list;
   - `git init` with `GIT_*` scrubbed, one commit "lane base (<lane>, from <main sha>)",
     and writes `LANE.json`: lane, base sha of `aioloxone`, file list with sha256, the row's
     target paths. `LANE.json` is read-only (`chmod 444`) and listed in the lane's
     owner-only paths.
2. **Isolation checks** in the same script (fail the build, never warn):
   - no file in the lane repository is byte-identical to, or shares a winnowing
     fingerprint above the gate threshold with, any Ported/Exposed file of
     `aioloxone@<prerewrite pin>` (reuse `scripts/provenance/similarity.py`, run by the
     orchestrator — the lane never runs it against the reference);
   - `git -C <lane> rev-list --all --count` is 1; `git -C <lane> cat-file --batch-all-objects --batch-check`
     lists only objects reachable from that commit;
   - no symlink in the lane repository points outside it.
3. **`dispatch.sh`** builds the lane repository instead of a worktree, starts the host in
   it (`CLEAN_ROOM=1`, `.r3-forbidden` replaced by `LANE.json`), and records the lane in
   the orchestrator's state. The sandbox profiles (`sandbox.sb`, patch 17's Claude block)
   allow the lane repository and deny `~/github/**` entirely; adjust them as owner patches.
4. **`scripts/r3/import-lane.sh <lane>`** brings a finished lane back: `git format-patch`
   of the lane's commits after its base, applied onto a branch `wp/R.3-<lane>` of
   `aioloxone` off the base sha in `LANE.json`, **refusing** any patch that touches a path
   outside the lane's row or the owner-only list. The import never copies the lane's
   `.git`.
5. **Cleanup:** `scripts/r3/close-lane.sh <lane>` deletes the lane repository after
   import and review; RUN-R.3 §Cleanup points at it. Document that scratch copies of
   `aioloxone` (any `cp -R`, any extra worktree) must not exist during the R.3 window, and
   make `dispatch.sh` refuse when `git worktree list` shows a worktree outside `.wt/` (A-17).

## Files

`scripts/r3/build-lane-repo.sh`, `scripts/r3/import-lane.sh`, `scripts/r3/close-lane.sh`,
`scripts/r3/dispatch.sh`, `tests/r3/**`, `docs/rework/queue/RUN-R.3.md` §Lane setup and
§Cleanup. Sandbox profile and agent-config changes are **owner patches**
(`docs/provenance/owner-patches/20-r3-lane-repository-sandbox.patch`).

## Tests and non-vacuity

- `tests/r3/test_build_lane_repo.py` on a synthetic `aioloxone` fixture repository under
  `tmp_path` (scrub `GIT_*`): the built lane holds no Ported/Exposed body of any lane, one
  commit, no outside symlink; a planted derived file in the allow-list makes the build
  fail (record the failing run).
- `test_import_lane.py`: a lane patch touching only its row imports; one touching
  `scripts/guard/` or another lane's module is refused (record both).
- Re-run the red team's A-1 … A-4 commands inside a built lane repository: each finds
  nothing (no such file / no such object), list them in the report.

## Out of scope

Guard rule changes (WP-H.5), the gate's inputs (WP-H.3), the removal-loop bug and runbook
lines (WP-H.4), the R.3 lanes themselves.

## Rules

- Gate role: you may read the current derived code's *interface* (stubs) and AUDIT.md;
  never copy a derived body anywhere, never into a lane fixture.
- Scrub `GIT_*` before every `git init`/`clone`; never create a lane under `~/github`.
- Protected files only as owner patches. Small conventional commits; no AI attribution
  trailers, no agent `Signed-off-by`. Never push.

## Verification

```bash
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run prek run --all-files
bash scripts/r3/build-lane-repo.sh protocol --dry-run   # prints the plan; builds nothing outside tmp
```

## Report

`docs/rework/reports/WP-H.2.md`: the allow-list as built, the isolation checks and their
non-vacuity runs, the A-1 … A-4 re-runs inside a lane repository, the owner patch and how
to apply it, and what WP-H.3 builds on.
