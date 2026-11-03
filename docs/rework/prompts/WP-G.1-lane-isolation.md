# WP-G.1: Lane isolation — the orchestrator removes, pins and sandboxes before the host starts

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/G.1-lane-isolation` off `main` |
| Depends on | nothing (owner patches 05–09 applied in a throw-away tree for measuring) |
| Runs in parallel with | WP-G.2, WP-G.4 |
| Size | M (≈ 1 day) |
| Merge before R.3 | **yes** — blocks R.3 |
| Protected files | `.claude/settings.json`, `opencode.json` → **owner patch `17-r3-window-mcp-and-sandbox.patch`**, generated on top of `05`–`08`. RUN-R.3, queue docs and new scripts under `scripts/r3/` are edited directly |
| Session | **without** `CLEAN_ROOM`; read no reference source and no `legacy/` file |

```
R=~/github/aioloxone
git -C $R worktree add $R/.wt/G.1 -b wp/G.1-lane-isolation main
cd $R/.wt/G.1
```

Read first: `AGENTS.md`; WP-R §3; `docs/rework/queue/RUN-R.3.md`; `docs/provenance/owner-patches/README.md`;
`scripts/guard/_policy.py` *as patches 05–08 leave it* (apply them in a throw-away worktree);
FINDINGS.md G-3, G-4, G-7, G-8, G-14, G-15.

## Goal
A lane host starts with its own Ported/Exposed bodies already removed and committed. Its control
files are tamper-evident. MCP servers and other checkouts are out of reach at the OS or host level.
The runbook leaves no stray worktree behind. The lane never needs a mid-session hand-off from the
orchestrator.

## Findings
- **G-4** (blocking): without `.r3-removal` the lane cannot read/lint/test its own rebuilt files; Step 1 expects a mid-session hand-off that a single session cannot receive.
- **G-3** (blocking, orchestration half): `.r3-forbidden`/`.r3-removal` live writable in the lane.
- **G-8** (blocking): user-level MCP servers (`rea`, `chrome-devtools`) read any file; the `mcp__.*` hook ignores them.
- **G-7** (blocking, structural half): regex guarding cannot close globs/variables/one-liners; an OS read sandbox can.
- **G-15** (blocking owner action): shared checkout on `wp/A.2-day-wip`, guard without the clean-room block.
- **G-14** (runbook half): RUN-R.3:390 integration smoke never removes its worktree.

## Deliverables
1. `scripts/r3/dispatch.sh <lane>` (new, not protected): it is the orchestrator's script and runs no agent. It:
   - refuses while SHARED is not on `main`, `core.bare` is true, or `git worktree list` shows a prunable or stray tree;
   - creates `.wt/R.3-<lane>`;
   - writes `.r3-forbidden` from the audit (RUN-R.3's snippet, moved into the script);
   - makes the removal commit: `git rm` of the row's paths, no file opened, message `refactor(<layer>): remove derived implementation (WP-R R.3)`;
   - writes `.r3-removal`, then `.r3-targets`;
   - `chmod 444`s the three files;
   - prints the host start line, which exports `CLEAN_ROOM=1`, `R3_FORBIDDEN_SHA256=<sha256 of .r3-forbidden>`, `R3_REMOVAL=<commit>`, `R3_PREREWRITE=7de6aed`, and passes `--strict-mcp-config --mcp-config <empty json>` (Claude) or the equivalent for OpenCode.
2. A sandbox profile, `scripts/r3/sandbox.sb` or the Claude Code `sandbox` settings block in patch 17. Measure which mechanism the host supports and say so in the report. Read deny: REF (`$AILOXONE_REFERENCE_REPOSITORY`), every `*/legacy/`, SHARED's `src tests dist legacy`, `$R/.wt/*` except the lane, `~/github/wt`, `~/.claude.json`. Network: the package index only. The gate's own reference read runs **outside** the sandbox: `dispatch.sh` runs the blocking gate for the lane when it reports done (`scripts/r3/gate.sh <lane>`), because a sandboxed lane cannot read REF.
3. Owner patch `17-r3-window-mcp-and-sandbox.patch`: `.claude/settings.json` deny `mcp__rea`, `mcp__chrome-devtools`, `mcp__claude-in-chrome`, `WebFetch`, `WebSearch` for the R.3 window. The `mcp__.*` hook also runs `guard_paths.sh`, and `_policy.py` reads `path`/`url`/`file_path` there and denies any `file://` URL under CLEAN_ROOM (coordinate the `_policy.py` hunk with WP-G.2 so the order 15 → 17 applies). Plus the `opencode.json` equivalent. README row: "R.3 window, reverted in R.4".
4. RUN-R.3 rewritten to match:
   - Lane setup = `dispatch.sh`.
   - Step 1 becomes "the removal is already committed; read the interface snapshot".
   - The preflight adds `test "$(git config --get core.bare)" = false`, "no MCP server connected" (`claude mcp list` or the host equivalent prints none), `sha256sum .r3-forbidden` = `$R3_FORBIDDEN_SHA256`, and `git rev-parse HEAD~0` descends from `$R3_REMOVAL`.
   - The integration smoke gets `trap 'git -C ~/github/ha-loxone-miniserver worktree remove --force "$S"' EXIT`.
   - A closing "Cleanup" section for the orchestrator (`worktree remove`, `worktree prune --dry-run` reported).
   - The owner checklist names the two existing strays to remove.

## Tests
- `tests/r3/test_dispatch.py`. It builds a throw-away repository (scrub `GIT_*` with `tests/provenance/git_env.py`) and checks that `dispatch.sh`:
  - refuses on a non-`main` shared checkout, `core.bare=true` and a stray worktree, each case separately;
  - writes the three files read-only;
  - produces a removal commit containing exactly the row's paths, and an exported hash that matches.
- Non-vacuity: drop the `core.bare` check and the corresponding test fails; drop `chmod 444` and the mode test fails.
- Sandbox: a script `scripts/r3/sandbox-probe.sh` runs inside the profile, `test -r` on a harmless `README.md` under each denied root, and must fail for every one, while `docs/spec/*.md`, the PDF cache dir and the lane's own files stay readable. Paste the run.
- `uv run pytest tests/meta -q` green.

## Out of scope
The guard's read and write rules (WP-G.2/G.3); `scripts/provenance/` (WP-G.4); the integration repository.

## Rules
- Do not read reference sources or `legacy/` content; probes use `test -r`/`test -f` on a README only.
- No live Miniserver or Home Assistant; no `mcp__loxone__*` tool.
- Never push, tag or publish. No AI attribution trailers, no `Signed-off-by` added by you.
- Protected files only through patch 17 (`-U1` context, `git apply --check` after `05`–`08` and `15`).
- No reference to the reference implementation beyond the variable names provenance tooling already uses.

## Verification
```
tmp=$(mktemp -d)/v && git worktree add --detach "$tmp" main && ( cd "$tmp" && for p in 05 06 07 08 09 15 17; do git apply docs/provenance/owner-patches/$p-*.patch || exit 1; done )
bash scripts/r3/dispatch.sh --dry-run protocol     # prints every step, writes nothing
uv run pytest tests/r3 tests/meta -q && uv run prek run --all-files
git worktree remove --force "$tmp"
```

## Report
`docs/rework/reports/WP-G.1.md`: the dispatch transcript (dry run and a real throw-away run), the
sandbox mechanism chosen and the probe output, patch 17's apply check, the new RUN-R.3 diff summary,
and the owner checklist lines (switch SHARED to main, remove the two strays, apply 17, start lanes only via `dispatch.sh`).
