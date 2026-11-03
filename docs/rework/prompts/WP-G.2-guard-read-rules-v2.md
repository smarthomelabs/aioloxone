# WP-G.2: Clean-room read rules that hold — owner patch 15

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/G.2-guard-read-rules-v2` off `main` |
| Depends on | nothing (measure on a throw-away worktree with `05`–`08` applied) |
| Runs in parallel with | WP-G.1, WP-G.4 |
| Size | L (≈ 2 days) |
| Merge before R.3 | **yes** — blocks R.3 |
| Protected files | `scripts/guard/_policy.py`, `_lib.sh`, `.opencode/plugins/guard.ts` → **owner patch `15-guard-clean-room-reads-v2.patch`**, `-U1`, generated on top of `05`–`08` |
| Session | **without** `CLEAN_ROOM`; read no reference source and no `legacy/` file. Run the case scripts from a checkout whose path does not contain the reference project's name |

```
R=~/github/aioloxone
git -C $R worktree add $R/.wt/G.2 -b wp/G.2-guard-read-rules-v2 main
cd $R/.wt/G.2
```

Read first: `AGENTS.md`; WP-R §3; `scripts/guard/_policy.py` after `05`–`08`; `guard-clean-room-cases.sh`;
FINDINGS.md G-1, G-2, G-3, G-7, G-9, G-10, G-16.

## Goal
Under `CLEAN_ROOM=1` no ordinary spelling (directory, glob, case-folded path, index, staged
diff, plumbing, substitution, variable, one-liner, OpenCode `workdir`) prints a `.r3-forbidden`
body, another checkout's derived tree, `legacy/` or the reference. The lane's own rebuilt files,
`docs/spec/`, the allow-listed inputs and the gate commands keep working. The guard fails closed
on a tampered lane list and on its own time budget.

## Findings
G-1, G-2, G-7 (guard half), G-3 (guard half), G-9, G-10, G-16. Every evidence command in
FINDINGS.md for those ids becomes a case row.

## Deliverables
1. Owner patch 15:
   - **Path normalisation**: glob expansion (case-insensitive on a case-insensitive volume, detected once); case-folded comparisons; percent-decoding of URLs.
   - **Ancestor rule**: a read or search whose directory (Grep/Glob with no path means cwd) contains a forbidden entry, another checkout's `src/`, `tests/` or `legacy/`, any `dist/`, or REF is denied. The lane's own worktree root is denied only while a `.r3-forbidden` entry under it still holds a derived body.
   - **Git allow-list** under CLEAN_ROOM, replacing the deny-lists (shapes in FINDINGS G-2). The removal commit's own diff is not readable; `:path` and unexpanded `$`/backtick arguments are denied; `ls-files` and worktree-vs-index `diff` of rebuilt files are allowed.
   - **One-liner rule**: `bash|sh|zsh -c`, `eval`, `python|python3|node|perl|ruby -c|-e`, `uv run python -c` are denied under CLEAN_ROOM, except exact argv prefixes in a named allow-list (the gate commands, `-c 'import hypothesis, pytest_benchmark, mutmut'`). `NON_BODY_TOOLS` becomes that argv-prefix list, not a substring.
   - **Tamper and fail-closed**: with CLEAN_ROOM=1 a missing `.r3-forbidden`, or a hash ≠ `$R3_FORBIDDEN_SHA256`, denies every read under `src/` and `tests/`; `.r3-removal` must equal `$R3_REMOVAL` or revision reads are denied. Arming: CLEAN_ROOM is treated as 1 whenever `.r3-forbidden` exists in the session worktree.
   - **cwd**: OpenCode `workdir` → payload `cwd` → `$PWD`.
   - **Budget**: per-directory caches; deny with "guard budget exceeded" above 150 path tokens or 6 s; `guard.ts` `spawnSync` gets `timeout: 9000` and throws on timeout.
   - **False positives (G-16)**: the tainted-name rule ignores components inside the session worktree and `$TMPDIR`; non-existent bare words are not paths; REVISH only for arguments that resolve.
   - `_git()` scrubs the `GIT_*` plumbing variables (shared with WP-G.3; this package owns the hunk).
2. `guard-clean-room-cases.sh` (not protected, edit in place): every FINDINGS row above as must-deny, in both lane states (LANE-PRE without `.r3-removal`; LANE-POST with it) built in a throw-away repository with `GIT_*` scrubbed. Must-allow rows are the RUN-R.3 gate block line for line, plus: `cat`/Read/ruff/pytest/mypy of the rebuilt file, `git ls-files -- <row> > .r3-targets`, `git diff -- <rebuilt>`, `git log --oneline`, `git status`, `git rm`, `git commit -m`, `rg -n <name> src/` inside the lane, the PDF cache dir, `docs/spec/**`. Add an OpenCode `workdir` row and a 400-token row.
3. README row for 15 (what, when, permanent) and the apply order `05 06 07 08 15`.

## Tests
- Three runs pasted: against `05`–`08` only, where every new must-deny row fails (the non-vacuity proof, with the count); with `15` added, where all rows pass; with `CLEAN_ROOM` unset, where the R.2 allowances pass.
- A meta test (`tests/meta/test_guard_budget.py`) proves the budget denies.
- Non-vacuity for the tamper rule: edit one byte of `.r3-forbidden` in the throw-away lane; the row flips from allow to deny.
- `uv run pytest -q` green.

## Out of scope
Write and protected-file rules (WP-G.3); settings/MCP/sandbox (WP-G.1); `scripts/provenance/` (WP-G.4).

## Rules
- Read no reference source and no `legacy/` content; case rows judge path strings, and probes touch only a README with `test -f`.
- No live Miniserver or Home Assistant; no `mcp__loxone__*`.
- Never push, tag or publish; no AI attribution trailers; no agent `Signed-off-by`.
- Patches use `-U1` and must `git apply --check` in sequence on `main` after `05`–`08`.
- No reference to the reference implementation beyond the path strings the case script needs.

## Verification
```
tmp=$(mktemp -d)/v && git worktree add --detach "$tmp" main
( cd "$tmp" && for p in 05 06 07 08 15; do git apply --check docs/provenance/owner-patches/$p-*.patch && git apply docs/provenance/owner-patches/$p-*.patch || exit 1; done )
bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir "$tmp/scripts/guard"
env -u CLEAN_ROOM bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir "$tmp/scripts/guard"
bash docs/provenance/owner-patches/guard-push-cases.sh --guard-dir "$tmp/scripts/guard"
uv run pytest -q && uv run prek run --all-files ; git worktree remove --force "$tmp"
```

## Report
`docs/rework/reports/WP-G.2.md`: a table of FINDINGS row → before/after verdict; the three case
runs; the budget measurements (n=50/200/400); and the spellings still open, with reasons. The
"one-liner reads a file" class is closed only by WP-G.1's sandbox; say so.
