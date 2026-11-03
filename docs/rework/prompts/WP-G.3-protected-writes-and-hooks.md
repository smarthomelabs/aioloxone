# WP-G.3: Protected writes, hook bypasses and git config — owner patch 16

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/G.3-protected-writes-and-hooks` off `main` |
| Depends on | WP-G.2 (patch 16 is generated on top of `05`–`08` + `15`), WP-G.4 merged first (it edits `scripts/provenance/`, which this package puts on the owner-only list) |
| Runs in parallel with | WP-G.1 |
| Size | M (≈ 1.5 days) |
| Merge before R.3 | **yes** — blocks R.3 (G-5) |
| Protected files | `scripts/guard/*`, `.pre-commit-config.yaml` → **owner patch `16-protected-writes-v2.patch`**; the case scripts are edited in place |
| Session | **without** `CLEAN_ROOM`; read no reference source and no `legacy/` file |

```
R=~/github/aioloxone
git -C $R worktree add $R/.wt/G.3 -b wp/G.3-protected-writes-and-hooks main
cd $R/.wt/G.3
```

Read first: `AGENTS.md` rules 9–12; `scripts/guard/_policy.py` after `05`–`08` + `15`;
`protected-paths.txt`; `check_protected.sh`; `check_commit_msg.sh`; `protected-files-cases.sh`;
FINDINGS.md G-5, G-6, G-12, G-14.

## Goal
No single tool call can disable a guard, empty the owner-only list, skip the local hooks, or
change `core.*` / `.git/hooks` / user-level agent config. The owner-only list covers the gate's
own inputs for the R.3 window. Scratch-repository scripts can no longer flip the shared
`core.bare`.

## Findings
G-5, G-6, G-12, G-14 (guard and script half), G-17 (the `uv add` case row).

## Deliverables
1. Owner patch 16:
   - **Path handling**: case-folded `protected_write`.
   - **git**: `rm`, `mv`, `stash push`, `reset --hard`, `switch -f`, `checkout -f`, `update-index`, `read-tree`, `checkout-index` that name, or could reach, a listed path → deny. `git apply`/`am`/`patch` from stdin or a glob → deny.
   - **Writers by argv**: `dd of=`, `>|`, `cp -t`, `ln` (any form) onto a listed path, `perl -pi`, `awk -i inplace`; `python|node|ruby -c/-e` text naming a listed path; globbed or variable targets under a listed directory.
   - **OpenCode**: `patch`/`apply_patch` `patchText` headers parsed (`*** Update File:`, `--- a/`), and `guard.ts` maps `apply_patch`.
   - **Never writable**: `.git/**` of any repository (Edit/Write and shell) and user-level agent config (`~/.claude/settings*.json`, `~/.claude.json`, `~/.config/opencode/**`).
   - **Hook bypasses**: deny `git commit|merge|am|rebase|cherry-pick|revert` with `-n` or any `--no-v…` abbreviation; deny `-c core.*`/`include*`/`alias.*` and `git config` writes to those keys (`--global` too); deny `PREK_SKIP`; deny the owner-switch names after quote removal and inside `${…}`; deny `uv add|remove|lock` and `uv sync`/`uv run` without `--locked|--frozen|--no-sync` for agents.
   - **List additions**, marked "R.3 window, revert in R.4" where they are: `scripts/provenance/`, `docs/provenance/interface/`, `docs/provenance/owner-patches/`, `tests/provenance/test_r3_lanes.py`, `pyproject.toml`, `conftest.py`, `.r3-forbidden`, `.r3-removal`, `.agents/skills/release/SKILL.md`.
   - `check_protected.sh` (pre-commit) and `gate_stop.sh` (Stop hook) both fail when the common-dir `core.bare` is true.
2. Case scripts, edited in place:
   - `guard-clean-room-cases.sh` and `protected-files-cases.sh` start with `unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_PREFIX GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES`.
   - Every G-5/G-6/G-12 evidence row becomes a must-deny case. The `uv add httpx` row flips to deny.
   - New case: a sandbox repo with a linked worktree whose pre-commit hook runs the clean-room case script. After a commit there, `core.bare` must still be false; this is the G-14 reproduction as a regression test.
3. README rows for 16, the apply order `05 06 07 08 15 16`, and the revert list for R.4.

## Tests
- Three runs of both case scripts, pasted: against `05`–`08` + `15`, where the new rows fail; with `16`, where all pass; with `CLEAN_ROOM` unset.
- The G-14 regression case, shown failing without the `unset` line and passing with it.
- `uv run prek install --hook-type commit-msg` in a throw-away clone, then a commit with `-n` attempted through the guard JSON (deny) and directly (the hook layer still runs for a plain commit).
- `uv run pytest -q` green.

## Out of scope
Read rules (WP-G.2); MCP/sandbox (WP-G.1); the gate's own logic (WP-G.4); the integration repository (WP-G.5).

## Rules
- Read no reference source and no `legacy/` content.
- No live Miniserver or Home Assistant; no `mcp__loxone__*`.
- Never push, tag or publish; no AI attribution trailers; no agent `Signed-off-by`.
- `-U1` patches, `git apply --check` in sequence; never run `git config` against SHARED, and every scratch repository is scrubbed of `GIT_*`.
- No reference to the reference implementation beyond case-script path strings.

## Verification
```
tmp=$(mktemp -d)/v && git worktree add --detach "$tmp" main
( cd "$tmp" && for p in 05 06 07 08 15 16; do git apply docs/provenance/owner-patches/$p-*.patch || exit 1; done )
bash docs/provenance/owner-patches/protected-files-cases.sh --tree "$tmp"
bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir "$tmp/scripts/guard"
git -C ~/github/aioloxone config --get core.bare     # false, before and after
uv run pytest -q && uv run prek run --all-files ; git worktree remove --force "$tmp"
```

## Report
`docs/rework/reports/WP-G.3.md`: before/after verdict table per row; the three runs; the G-14
regression transcript; the R.4 revert list; and any writer spelling left open (the shell is
Turing-complete, and the sandbox in WP-G.1 is what closes "any program can write").
