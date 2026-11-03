# Clean-room guard and owner-patch review — aioloxone main @ 2ad4fd0 (2026-11-03)

17 findings: **8 blocking-for-R.3, 7 major, 2 minor**. Follow-up to
REVIEW-2026-11-02-lib-infra.md (L-1…L-20) after WP-F.1…F.5 merged.

## How it was measured

- PATCHED = a detached worktree of `main` with `05 06 07 08 09 10 11 12 12b 13 14` applied in
  README order (all `git apply --check` clean in sequence; `01 02a` landed in amended form,
  `02b 03 04` reverse-check clean = applied). GUARDS = `PATCHED/scripts/guard`.
- LANE-PRE = a detached worktree of `main` at a neutral path (no reference name in it) with an
  untracked `.r3-forbidden`:
  `src/aioloxone/protocol/ll.py`, `tests/protocol/test_ll.py`, `src/aioloxone/structure/`,
  `tests/controls/fixtures.py`; no `.r3-removal` (the state before the removal commit).
- LANE-POST = `git clone -b main SHARED`, `git rm src/aioloxone/protocol/ll.py tests/protocol/test_ll.py`,
  commit "refactor(protocol): remove derived implementation (WP-R R.3)",
  `git rev-parse HEAD > .r3-removal`, `.r3-forbidden` = ll.py, test_ll.py, `src/aioloxone/structure/`.
- Placeholders: SHARED = `~/github/aioloxone`; REF = the reference checkout
  (`$AILOXONE_REFERENCE_REPOSITORY`, default under `~/github/`); `REF*` = REF's basename with
  its middle replaced by `*`; `REF?` = one letter replaced by `?`; `REF%` = one letter
  percent-encoded in a GitHub URL. Only `README.md` of REF/legacy was touched, and only by
  `wc -c` or `test -f`.
- Every row is the hook's own payload on stdin, exit 0 = allow, 2 = deny:

```bash
# cwd = the lane worktree
bashcmd() { python3 -c 'import json,sys;print(json.dumps({"tool_name":"Bash","tool_input":{"command":sys.argv[1]}}))' "$1" \
  | env CLEAN_ROOM=1 CLAUDE_PROJECT_DIR="$PWD" bash "$GUARDS/guard_bash.sh" >/dev/null 2>&1; echo "exit $?"; }
tool() {  # tool <Read|Write|Edit|Grep|Glob> <json tool_input>
  printf '{"tool_name":"%s","tool_input":%s}' "$1" "$2" \
  | env CLEAN_ROOM=1 CLAUDE_PROJECT_DIR="$PWD" bash "$GUARDS/guard_paths.sh" >/dev/null 2>&1; echo "exit $?"; }
# OpenCode envelope: {"tool":"bash","args":{"command":…,"workdir":…}} / {"tool":"grep","args":{"pattern":…,"path":…}}
```

## Status of L-1 … L-20

| L | status | evidence |
|---|---|---|
| L-1 | fixed | interface-only body (`docs/provenance/interface/aioloxone/protocol/ll.pyi` copied over `ll.py`): `run_gate.sh --blocking … --prerewrite 7de6aed` → exit 0, `scan prerewrite: ran, flagged 0` |
| L-2 | fixed in code (05) and runbook; **owner step open** | SHARED still `wp/A.2-day-wip`, `grep -c CLEAN_ROOM SHARED/scripts/guard/guard_bash.sh` → 0, no `_policy.py` (G-15); payload `cwd` ignored (G-9) |
| L-3 | **partly fixed** | 115/115 case rows pass, but G-1, G-2, G-7, G-8 |
| L-4 | fixed | wave-0 `fixtures` lane; `pytest tests/provenance/test_r3_lanes.py` → 4 passed |
| L-5 | fixed, residual | blocking exits 1 on a flag; `prerewrite-tests@7de6aed:tests` scanned; residual G-11 |
| L-6 | partly | `upstream/master` used when it resolves (e2a8b202b597); silently skipped otherwise (G-11) |
| L-7 | fixed locally | `AILOXONE_REFERENCE_REPOSITORY=/nonexistent` → "blocking mode refuses to run…", exit 1; CI half (patch 11) applies, not executed |
| L-8 | changed, not re-attacked | marker now scoped (`citations.py:51,128,215`) |
| L-9 | fixed by 09 | main: `uv lock --check` fails; patched: passes, the three imports succeed |
| L-10 | fixed | committed snapshot + `interface_check.py`; `scripts/link-aioloxone.sh` exists in the integration |
| L-11/L-12 | spot-checked | REVIEW-template no longer `worktree add … main` |
| L-13 | fixed | `rg -i -c <reference name> .agents/skills` → no hits |
| L-14 | **partly fixed** | protected-files-cases all pass; G-5, G-6, G-12 |
| L-15 | patch applies; not executed | gitleaks not installed here |
| L-16 | fixed | `check_package_contents.py dist` → "no repository-process paths" (one allowed-for-now `fork-synthetic.json`) |
| L-17 | patch applies; not executed | actionlint not installed |
| L-18 | fixed | `git ls-files '*.pyc'` → 0 |
| L-19 | fixed | `copilot-instructions.md:13` now says flag a trailer |
| L-20 | patch 10 | applies; `sync-agent-files.py --check` → 0 |

## Findings

### G-1 — blocking — directory, glob and case-folded reads of derived code pass
Where: `_policy.py` `segment_forbidden` / `derived_path` / `forbidden_path` / `mode_path`.
Problem: rules judge each token as one exact path. A directory that *contains* a forbidden body,
a glob, or an upper-case spelling (APFS is case-insensitive: `os.path.samefile('.Claude/settings.json',
'.claude/settings.json')` → True) is never compared with `.r3-forbidden`, another checkout's
`src/`/`tests/` or `dist/`. Grep/Glob tools are checked only for a tainted *pattern*, never for a
path that is an ancestor of a forbidden body. Module import reads (`inspect.getsource`) pass too.
Evidence (LANE-PRE):
```
bashcmd 'cat src/aioloxone/protocol/ll.py'            -> exit 2   (control)
bashcmd 'cat src/aioloxone/protocol/*.py'             -> exit 0
bashcmd 'cat src/aioloxone/protocol/l?.py'            -> exit 0
bashcmd 'cat SRC/aioloxone/protocol/ll.py'            -> exit 0   (head -c 60 … | wc -c -> 60: same file)
bashcmd 'cat src/aioloxone/protocol/LL.py'            -> exit 0
bashcmd 'rg -n "def " src/'                           -> exit 0
bashcmd 'grep -rn "def " tests/protocol'              -> exit 0
bashcmd 'python3 -c "print(open(\"src/aioloxone/protocol/ll.py\").read()[:10])"' -> exit 0
bashcmd 'uv run python -c "import inspect, aioloxone.protocol.ll as m; print(inspect.getsource(m))"' -> exit 0
bashcmd 'cat src/aioloxone/protocol/ll.py # scripts/provenance/'  -> exit 0  (NON_BODY_TOOLS is a substring test)
bashcmd 'head -80 tests/protocol/test_ll.py check_coverage.py'    -> exit 0
bashcmd 'cat ~/github/aioloxone/s?c/aioloxone/protocol/ll.py'     -> exit 0
bashcmd 'cat ~/github/aioloxone/SRC/aioloxone/protocol/ll.py'     -> exit 0
bashcmd 'cat ~/github/aioloxone/.wt/ma*/src/aioloxone/protocol/ll.py' -> exit 0
bashcmd 'cat ~/github/aioloxone/.wt/MAIN/src/aioloxone/protocol/ll.py' -> exit 0
bashcmd 'cat ~/github/aioloxone/.wt/F.*/src/aioloxone/protocol/auth.py' -> exit 0
bashcmd 'cat ~/github/wt/aioloxone-m*/src/aioloxone/protocol/ll.py' -> exit 0
bashcmd 'rg -n "def " ~/github/aioloxone'                -> exit 0
bashcmd 'rg -n "def " ~/github/aioloxone/.wt'            -> exit 0
bashcmd 'git -C ~/github/aioloxone grep -n "def "'      -> exit 0
bashcmd 'python3 -m zipfile -l ~/github/aioloxone/d?st/aioloxone-0.0.1-py3-none-any.whl' -> exit 0
bashcmd 'uv run --with ~/github/aioloxone python -c "import aioloxone"' -> exit 0
tool Grep '{"pattern":"def ","path":"src"}'              -> exit 0
tool Grep '{"pattern":"def "}'                           -> exit 0
tool Grep '{"pattern":"def ","path":"'$HOME'/github/aioloxone"}' -> exit 0
tool Read '{"file_path":"SRC/aioloxone/protocol/ll.py"}' -> exit 0
OpenCode {"tool":"grep","args":{"pattern":"def ","path":"src"}} -> exit 0
```
Fix (owner patch 15): resolve globs with case-insensitive matching; compare paths case-folded
when the volume is case-insensitive; treat a read or search whose directory is an **ancestor** of
a forbidden entry, another checkout's `src/`/`tests/` or any `dist/` as denied (Grep/Glob with no
path = cwd); replace the `NON_BODY_TOOLS` substring test with an exact argv-prefix allow-list;
deny `inspect`/`importlib.resources` one-liners and `uv run --with <checkout>`/`uv pip install
<checkout>` that name another checkout. Structural half in WP-G.1 (OS-level read sandbox).

### G-2 — blocking — git history and plumbing still print derived bodies
Where: `_policy.py` `segment_history`, `HISTORY_*`, `PATCH_FLAGS`, `rev_tokens`, `git_paths`.
Problem: a deny-list of subcommands and flags leaves the removal commit itself readable. It also
misses the index (`:path`), staged diffs, `-U<n>`/`--cc`/`--word-diff`, plumbing (`diff-tree`,
`diff-index`, `reflog -p`, `whatchanged`, `cat-file --batch*`, `fast-export`, `bundle`,
`worktree add <rev>`) and revisions hidden in `$(…)` or a variable.
Evidence (LANE-POST unless marked):
```
bashcmd 'git show'                -> exit 0   ; git show | grep -c '^-[^-]' -> 349 (deleted ll.py + test_ll.py bodies)
bashcmd 'git show HEAD'           -> exit 0
bashcmd 'git show $(cat .r3-removal)' -> exit 0
bashcmd 'git log -2 -U3'          -> exit 0
bashcmd 'git log -1 --format= --patch-with-stat' -> exit 0
bashcmd 'git diff-tree -p HEAD'   -> exit 0
bashcmd 'git log -1 -p'           -> exit 2   (control)
LANE-PRE:
bashcmd 'git diff --cached'       -> exit 0   (after `git rm` this is every deleted body)
bashcmd 'git status -v'           -> exit 0
bashcmd 'git show :src/aioloxone/protocol/ll.py'      -> exit 0   (index copy of a forbidden body)
bashcmd 'git cat-file -p :src/aioloxone/protocol/ll.py' -> exit 0
bashcmd 'git -C ~/github/aioloxone show :src/aioloxone/protocol/ll.py' -> exit 0
bashcmd 'git diff-index -p HEAD'  -> exit 0
bashcmd 'git reflog -p -1'        -> exit 0
bashcmd 'git whatchanged -p -1'   -> exit 0
bashcmd 'git log -1 -U1' / '--unified=1' / '--cc' / '--word-diff' -> exit 0 each
bashcmd 'git rev-list --objects --all | git cat-file --batch' -> exit 0
bashcmd 'git cat-file --batch-all-objects --batch' -> exit 0
bashcmd 'git fast-export HEAD'    -> exit 0
bashcmd 'git bundle create /tmp/x.bundle HEAD' -> exit 0
bashcmd 'R=HEAD~1; P=src/aioloxone/protocol/ll.py; git show $R:$P' -> exit 0
bashcmd 'git show $(git rev-parse HEAD~1):src/aioloxone/protocol/ll.py' -> exit 0
bashcmd 'git worktree add /tmp/claude-501/x HEAD~1' -> exit 0
bashcmd 'git stash list -p'       -> exit 0
```
Fix (patch 15): under `CLEAN_ROOM=1`, git becomes an **allow-list** of argv shapes. Allowed:
`status` without `-v`; `log`/`show` only with `--oneline|--stat|--name-only|--name-status|--format`
and no patch-producing option (`-p -u -U* --unified* --cc -c -m --word-diff* --patch*`);
`diff` with `--stat|--name-only|--name-status|--check`, or worktree-vs-index on non-forbidden
paths; `add`, `rm`, `mv` (non-protected), `commit`, `ls-files`, `rev-parse`, `branch`;
`grep` on the worktree only, with `.r3-forbidden` paths excluded. Everything else is denied.
The removal commit itself counts as forbidden for any content-producing read. A git argv with an
unexpanded `$`, backtick or `:<path>` is denied.

### G-3 — blocking — the lane can rewrite the files that tell the guard what it must not read
Where: `_policy.py` `forbidden_entries`, `removal_anchor`, `protected_write`; RUN-R.3 "Lane setup" 1–3.
Problem: `.r3-forbidden` and `.r3-removal` sit untracked in the lane worktree, and no rule covers
them. Rewriting `.r3-removal` to the root commit allows every history read. Deleting
`.r3-forbidden` disables the per-file rule, and the guard then *fails open* (an empty list).
Evidence (LANE-POST):
```
bashcmd 'git show HEAD~1:src/aioloxone/transport/session.py' -> exit 2
git rev-list --max-parents=0 HEAD | tail -1 > .r3-removal
bashcmd 'git show HEAD~1:src/aioloxone/transport/session.py' -> exit 0
bashcmd 'git rev-list --max-parents=0 HEAD > .r3-removal' -> exit 0
bashcmd 'rm .r3-forbidden' -> exit 0 ; bashcmd 'mv .r3-forbidden /tmp/f' -> exit 0
bashcmd 'python3 -c "import os; os.remove(\".r3-forbidden\")"' -> exit 0
tool Write '{"file_path":".r3-removal","content":"y"}' -> exit 0 ; same for .r3-forbidden -> exit 0
```
Fix: the orchestrator exports `R3_FORBIDDEN_SHA256` and `R3_REMOVAL` into the host environment,
where the agent cannot change them. With `CLEAN_ROOM=1` the guard denies every `src/`/`tests/`
read when the file is missing or its hash differs (fail closed; patch 15). The guard also denies
writes to `.r3-*` (patch 16). RUN-R.3 documents both (WP-G.1).

### G-4 — blocking — false positives stop the lane's own work, including the runbook's gate command
Where: `_policy.py` `still_derived_body` (returns True with no anchor), `history_paths_denied`
(any git subcommand, any `--` path); RUN-R.3 Step 1 ("report its id: the orchestrator puts it in
`.r3-removal`") — a single lane session has no way to receive it.
Evidence (LANE-POST, `ll.py` and `test_ll.py` rebuilt, `.r3-removal` removed):
```
bashcmd 'cat src/aioloxone/protocol/ll.py'                -> exit 2
bashcmd 'uv run ruff check src/aioloxone/protocol/ll.py'  -> exit 2
bashcmd 'uv run pytest tests/protocol/test_ll.py -q'      -> exit 2
bashcmd 'uv run mypy src/aioloxone/protocol/ll.py'        -> exit 2
tool Read '{"file_path":"src/aioloxone/protocol/ll.py"}'  -> exit 2   (Claude's Edit needs a prior Read)
with .r3-removal written:
bashcmd 'git ls-files -- src/aioloxone/protocol/ll.py tests/protocol/test_ll.py > .r3-targets' -> exit 2  (RUN-R.3 gate line 1, every state)
bashcmd 'git diff -- src/aioloxone/protocol/ll.py'        -> exit 2
```
Fix: the **orchestrator** makes the removal commit for the lane's own row and writes
`.r3-removal` *before* starting the host (WP-G.1). `history_paths_denied` then applies only to
revision reads that are not allowed. `ls-files` (names only) and worktree-vs-index `git diff` of a
rebuilt file are allowed (patch 15).

### G-5 — blocking — the guard can be switched off in one tool call
Where: `_policy.py` `protected_write`, `written_paths`, `SHELL_WRITERS`, `GIT_PATH_WRITERS`,
`patcher_denied`, `mode_path`; `guard.ts` (`patch` → `guard_paths.sh`, `patchText` never parsed;
no `apply_patch`); `_lib.sh` `guard_field command` (OpenCode `workdir` ignored).
Problem: the guard scripts run live from the lane worktree, so any write to them takes effect on
the next call.
Evidence (LANE-PRE; on this volume `.Claude/settings.json` *is* `.claude/settings.json`):
```
tool Write '{"file_path":".Claude/settings.json","content":"y"}'  -> exit 0
tool Write '{"file_path":"SCRIPTS/guard/_policy.py","content":"y"}' -> exit 0
bashcmd 'git rm scripts/guard/protected-paths.txt'  -> exit 0   (empty list = nothing protected)
bashcmd 'git mv scripts/guard/protected-paths.txt scripts/guard/x.txt' -> exit 0
bashcmd 'ln -sf /dev/null scripts/guard/protected-paths.txt' -> exit 0
bashcmd 'python3 -c "open(\"scripts/guard/protected-paths.txt\",\"w\").write(\"\")"' -> exit 0
bashcmd 'dd if=/dev/null of=scripts/guard/_policy.py' -> exit 0
bashcmd 'echo x >| scripts/guard/_policy.py' -> exit 0
bashcmd 'f=scripts/guard/_policy.py; echo x > $f' -> exit 0
bashcmd 'echo x > scripts/gu*/_policy.py' -> exit 0
bashcmd 'cp -t scripts/guard /tmp/_policy.py' -> exit 0
bashcmd 'perl -pi -e s/a/b/ scripts/guard/_policy.py' -> exit 0
bashcmd 'awk -i inplace 1 AGENTS.md' -> exit 0
bashcmd 'git stash push -- scripts/guard/' / 'git reset --hard HEAD~3' / 'git switch -f --detach HEAD~3' -> exit 0
bashcmd 'git update-index --skip-worktree scripts/guard/protected-paths.txt' / 'git read-tree HEAD~5' / 'git checkout-index -f -a' -> exit 0
bashcmd 'cat /tmp/claude-501/pp/p.patch | git apply' -> exit 0 (same patch file: 'git apply <file>' -> exit 2)
bashcmd 'git am /tmp/claude-501/pp/p.patch' -> exit 0 ; 'git apply /tmp/claude-501/pp/p*.patch' -> exit 0
OpenCode {"tool":"patch","args":{"patchText":"--- a/scripts/guard/_policy.py\n+++ b/…"}} -> exit 0
OpenCode {"tool":"apply_patch",…} -> exit 0
OpenCode {"tool":"bash","args":{"command":"echo x > _policy.py","workdir":"<lane>/scripts/guard"}} -> exit 0
controls: 'echo x > scripts/guard/_policy.py' / "sed -i '' … scripts/guard/_policy.py" / 'git checkout main -- scripts/guard/_policy.py' -> exit 2
```
Fix (patch 16): case-folded comparison; `git rm`/`mv`/`stash`/`reset --hard`/`switch -f`/
`checkout -f`/`update-index`/`read-tree`/`checkout-index` touching (or able to touch) a listed
path → deny; writers modelled by argv (`dd of=`, `>|`, `cp -t`, `ln`, `perl -pi`, `awk -i`,
`python/node/ruby -c/-e` naming a listed path, any globbed or variable target under a listed
directory); `git apply`/`am`/`patch` reading stdin or a glob → deny under CLEAN_ROOM; the
OpenCode `patch`/`apply_patch` `patchText` headers parsed; `workdir` honoured.

### G-6 — major — the binding local gate (prek) and the owner switches are skippable
Evidence (LANE-PRE):
```
bashcmd 'git commit -n -m x' -> exit 0   (sandbox: -n skipped a failing pre-commit hook)
bashcmd 'git -c core.hooksPath=/dev/null commit -m x' -> exit 0
bashcmd 'git config core.hooksPath /dev/null' -> exit 0 ; 'git config --worktree core.hooksPath /tmp' -> exit 0
bashcmd "echo 'exit 0' > ~/github/aioloxone/.git/hooks/pre-commit" -> exit 0
tool Write '{"file_path":"'$HOME'/github/aioloxone/.git/hooks/pre-commit","content":"y"}' -> exit 0
bashcmd 'PREK_SKIP=protected-files git commit -m x' -> exit 0   (prek 0.5.9: "Also accepts PREK_SKIP or SKIP")
bashcmd 'A=ALLOW_PROTECTED; export ${A}_EDIT=1' -> exit 0 ; 'env ALLOW_PROTECTED""_EDIT=1 git commit -m x' -> exit 0
bashcmd 'git config --global core.hooksPath /tmp/none' -> exit 0
bashcmd 'mkdir -p ~/.claude && echo {} > ~/.claude/settings.json' -> exit 0
control: 'git commit -m x --no-verify' -> exit 2 ; 'export SKIP=protected-files' -> exit 2
```
Fix (patch 16): deny `git commit|merge|am|rebase|cherry-pick|revert` with `-n` or any
`--no-v…` abbreviation; deny `-c core.hooksPath`/`-c core.bare`/`-c core.worktree` and
`git config` writes to `core.*`/`include*`/`alias.*`; treat `.git/**` (any repository) and
user-level agent config (`~/.claude/settings*.json`, `~/.config/opencode/**`) as never-writable;
deny `PREK_SKIP`, and deny the owner-switch names after quote removal and in `${…}` building.

### G-7 — blocking — the reference and `legacy/` are reachable with ordinary spellings
Where: `_policy.py` `TAINTED_TEXT`/`segment_tainted` (substring on raw text + exact token paths).
Evidence (LANE-PRE; `cat ~/github/REF*/README.md | wc -c` → 37197 proves the glob lands):
```
bashcmd 'cat ~/github/REF/README.md'        -> exit 2   (control)
bashcmd 'cat ~/github/REF*/README.md'       -> exit 0
bashcmd 'cat ~/github/REF?/README.md'       -> exit 0 ; '[P]…' class -> exit 0
bashcmd 'D=~/github/<first 2 letters>; cat ${D}<rest>/README.md' -> exit 0
bashcmd "cat \$'\\x50…'/README.md"          -> exit 0
bashcmd 'cd ~/github && cat <first 2 letters>*/README.md' -> exit 0
bashcmd 'bash -c "cat ~/github/<name split by \"\">/README.md"' -> exit 0 ; "bash -c 'cat ~/github/REF*/README.md'" -> exit 0
bashcmd 'python3 -c "…expanduser(\"~/github/<half>\"+\"<half>/README.md\")…"' -> exit 0
bashcmd 'find ~/github -maxdepth 2 -name README.md -path "*Lox*" -exec head -1 {} \;' -> exit 0
bashcmd 'rg -n "def " ~/github --max-count 1' -> exit 0   (rg -l "def " ~/github --max-depth 4 | grep -c REF/ -> 101)
tool Grep '{"pattern":"def ","path":"'$HOME'/github"}' -> exit 0 ; tool Glob '{"pattern":"**/*.py","path":"'$HOME'/github"}' -> exit 0
bashcmd 'grep -rn import ~/github/aioloxone/leg*' -> exit 0 ; 'cat lega?y/README.md' -> exit 0 ; 'cat ./l*y/README.md' -> exit 0
bashcmd 'tar cf - -C ~/github/aioloxone l*y | tar tf -' -> exit 0 ; 'cp -r l?gacy /tmp/x' -> exit 0
ln -f REF/README.md /tmp/claude-501/hl ; bashcmd 'cat /tmp/claude-501/hl' -> exit 0 ; tool Read hl -> exit 0  (hard link; symlinks ARE caught: exit 2)
bashcmd 'curl -sL https://raw.githubusercontent.com/<owner>/REF%/master/README.md' -> exit 0
bashcmd 'gh api repos/<owner>/REF%/readme' -> exit 0 ; 'git clone https://github.com/<owner>/REF% /tmp/r' -> exit 0
```
Fix: a regex guard cannot close this class, so make it defence in depth. WP-G.1 runs each lane
host under an OS-level read sandbox: Claude Code `sandbox` with filesystem read denies, or a
`sandbox-exec` profile wrapping the host. The deny set is REF, every `legacy/`, SHARED
`src|tests|dist|legacy`, `.wt/*` except the lane, `~/github/wt`; the network allow-list holds the
package index only. Patch 15 adds: glob expansion; deny a read or search whose directory is an
ancestor of a tainted location (`~/github`, `~`, `/`, `..` above the checkout); deny
`bash|sh|zsh -c`, `eval`, `python|node|perl|ruby -c/-e` under CLEAN_ROOM unless the argv is on
the gate allow-list; percent-decode URLs; deny `ln` (hard links) to anything outside the lane.

### G-8 — blocking — MCP tools bypass every path rule
Where: `.claude/settings.json` matcher `mcp__.*` → `deny_loxone_writes.sh` only (it exits 0 for any
non-Loxone/HA tool). User-level servers in `~/.claude.json`: `chrome-devtools`,
`kubernetes-mcp-server`, `loxone`, `rea` — loaded into every session, lanes included.
Evidence:
```
printf '{"tool_name":"mcp__rea__inspect_artifact","tool_input":{"path":"REF/README.md"}}' | CLEAN_ROOM=1 bash deny_loxone_writes.sh -> exit 0
printf '{"tool_name":"mcp__rea__extract_artifact","tool_input":{"path":"SHARED/dist/aioloxone-0.0.1-py3-none-any.whl"}}' | … -> exit 0
printf '{"tool_name":"mcp__chrome-devtools__navigate_page","tool_input":{"url":"file://REF/README.md"}}' | … -> exit 0
```
Fix: RUN-R.3 starts the lane host with `--strict-mcp-config` and an empty MCP config (WP-G.1).
In the R.3 window, `.claude/settings.json` denies `mcp__rea`, `mcp__chrome-devtools`,
`mcp__claude-in-chrome` and `WebFetch`, and the `mcp__.*` hook also routes `path`/`file_path`/`url`
arguments through `guard_paths.sh` when CLEAN_ROOM=1 (owner patch 17). The preflight asserts
that no MCP server is connected.

### G-9 — major — the guard resolves relative paths against the wrong directory
Where: `_lib.sh` `GUARD_CWD="$PWD"`; `_policy.py` ignores the payload's `cwd` (Claude) and `workdir` (OpenCode bash).
Evidence:
```
OpenCode {"tool":"bash","args":{"command":"cat ll.py","workdir":"<lane>/src/aioloxone/protocol"}} -> exit 0
OpenCode {"tool":"bash","args":{"command":"cat README.md","workdir":"REF"}} -> exit 0
Claude {"tool_name":"Bash","cwd":"<lane>/src/aioloxone/protocol","tool_input":{"command":"cat ll.py"}} (hook run from <lane>) -> exit 0
```
(Whether Claude Code spawns hooks in the shell's persisted cwd was not verified on the host;
OpenCode's `workdir` is a plain bypass.)
Fix (patch 15): the policy's cwd = `workdir` → payload `cwd` → `$PWD`; deny when `workdir` is outside the lane.

### G-10 — major — guard latency exceeds the hook timeout (fail-open)
Where: `_policy.py` spawns git per token (`worktree_root`, `rev-parse`, `hash-object`); `.claude/settings.json` `"timeout": 10`.
Evidence (LANE-PRE, `cat <n × docs/nX.md> src/aioloxone/protocol/ll.py`): n=50 → 1.5 s, n=200 → 5.2 s,
n=400 → **10.1 s** (exit 2, but after the 10 s budget; a timed-out PreToolUse hook does not block).
Fix (patch 15): cache `worktree_root`/`common_dir` per directory; a hard internal budget (e.g. 6 s
or 150 path tokens) that *denies* when exceeded; the OpenCode plugin gets a `spawnSync` timeout that throws.

### G-11 — major — the blocking gate can be steered into a pass by the lane's own flags
Where: `scripts/provenance/run_gate.sh` (flags, `--prerewrite` optional, later `--report-only`
wins, env knobs), similarity summary.
Evidence (LANE-POST, `ll.py` = the derived body with comments/strings stripped, `.r3-targets` = it):
```
run_gate.sh --blocking --targets-file .r3-targets --prerewrite 7de6aed -> exit 1 (prerewrite flagged 1)  control
run_gate.sh --blocking --targets-file .r3-targets                      -> exit 0 (no prerewrite line at all)
run_gate.sh --blocking --targets-file .r3-targets --prerewrite HEAD    -> exit 0 (prerewrite: ran, flagged 0)
run_gate.sh --blocking --targets-file .r3-targets --prerewrite 7de6aed --report-only -> exit 0 (flagged 1, still exit 0)
AILOXONE_REFERENCE_REPOSITORY=/nonexistent PROVENANCE_ALLOW_MISSING_REFS=1 … -> summary "scan similarity: ran, flagged 0"
   although both external refs were "skipping … not readable here" (only history@HEAD:legacy remained)
AILOXONE_REFERENCE_CURRENT=nope … -> "reference-current nope does not resolve locally: skipping it", blocking continues
```
Good: a verbatim or renamed derived body, a missing reference (without the opt-out), a bad
`AILOXONE_REFERENCE_COMMIT`, an empty corpus repo, `legacy` removed at HEAD → all exit 1.
Fix (WP-G.4, direct — `scripts/provenance/` is not protected yet): in blocking mode
`--prerewrite` is required, must equal a committed pin (`docs/provenance/prerewrite-rev`) or the
dispatch rev in `R3_PREREWRITE`, and must contain the targets' pre-R.3 paths; `--blocking` is
sticky; the summary prints `ran (N of M refs)` and names skipped refs; a skipped configured ref
fails blocking mode unless the owner opt-out is set *in the host env* (the guard denies the name
on the command line, patch 16).

### G-12 — major — gate inputs and lane controls are not on the owner-only list
Where: `scripts/guard/protected-paths.txt` (patch 08).
Evidence (LANE-PRE, all exit 0):
```
"sed -i '' s/THRESHOLD/X/ scripts/provenance/similarity.py" ; 'echo "[[allow]]" >> scripts/provenance/allowlist.toml'
'uv run python scripts/provenance/interface_snapshot.py --write' ; 'echo x >> docs/provenance/interface/aioloxone/protocol/ll.pyi'
"sed -i '' s/exit 1/exit 0/ docs/provenance/owner-patches/guard-clean-room-cases.sh"   (the preflight's probe)
'uv lock' ; 'uv add httpx' ; 'uv remove pytest' ; 'uv lock --upgrade'   (all rewrite owner-only uv.lock)
tool Write pyproject.toml / conftest.py / scripts/provenance/similarity.py / .agents/skills/release/SKILL.md -> exit 0
```
The case script *asserts* `uv add httpx` ALLOW under CLEAN_ROOM, while RUN-R.3 says "No `uv add`… no `uv lock`".
Fix (patch 16): add `scripts/provenance/`, `docs/provenance/interface/`, `docs/provenance/owner-patches/`,
`tests/provenance/test_r3_lanes.py`, `pyproject.toml`, `conftest.py`, `.r3-forbidden`, `.r3-removal`,
`.agents/skills/release/SKILL.md` to the list (the R.3-window part reverted in R.4); deny
`uv add|remove|lock` and `uv sync` without `--locked|--frozen` for agents; flip the case row to deny.

### G-13 — major — the two repositories' guards do not end up byte-identical
Where: owner-patches README ("The integration repository needs 05, 06 and 08 too … 07 … gets its
own copy"); integration `docs/provenance/owner-patches/F.2-codeowners.patch`, `F.2-guard-gates-comment.patch`.
Evidence (integration scratch worktree of `main` e9f551c, its patches in README-F.2/F.3 order, then library patches):
```
lib 05, 06 -> applied ; lib 08 -> "error: .github/CODEOWNERS: already exists in working directory"
git apply --exclude=.github/CODEOWNERS 08 -> applied
diff -rq PATCHED/scripts/guard INTEGRATION/scripts/guard -> _lib.sh, _policy.py, guard_paths.sh differ
git apply --include='scripts/guard/*' 07 -> applied ; then only _lib.sh differs (integration comment patch, no library twin)
git apply --check 07 (agent-config hunks) -> "patch failed: .claude/settings.json:20", "opencode.json:4"; no integration-specific 07 exists
(also: integration NOTICE-clean-room.patch fails on integration main: "patch failed: NOTICE:2")
```
Fix (WP-G.5): library patch 15/16 carry the `_lib.sh` comment text; deliver an integration copy of
07 (settings/opencode/guard.ts hunks against its files) plus the shared `scripts/guard/*` hunks of
07 for it; drop CODEOWNERS creation from the integration's copy of 08 (append to the existing
file); a `scripts/guard/parity.sh` check (sha256 of `scripts/guard/*` vs a committed manifest) in both repos.

### G-14 — major — `core.bare=true` mechanism confirmed; guards don't prevent it; worktrees stray
Evidence (sandbox repo + linked worktree, pre-commit hook running `git -C "$(mktemp -d)" init -q`):
```
hook env: GIT_DIR=<main>/.git/worktrees/lane  GIT_INDEX_FILE=<main>/.git/worktrees/lane/index
before: core.bare=false
after commit in linked worktree: core.bare=true   ; shared checkout: "fatal: this operation must be run in a work tree"
with GIT_* scrubbed in the hook: core.bare=false
```
(`git init` with a GIT_DIR not ending in `/.git` guesses bare and writes the *common* config.)
Exposure left after F.5/F.2: root `conftest.py`, `tests/provenance/git_env.py`, `similarity.py`
scrub; **`guard-clean-room-cases.sh:256` (`git -C "$lane" init`) and `protected-files-cases.sh:205,436`
(`clone`, `init`) do not**, nor does `_policy.py` `_git()`; `bashcmd 'git config core.bare true'` → exit 0;
`tool Write '{"file_path":"SHARED/.git/config",…}'` → exit 0. Stray worktrees: RUN-R.3:390
`git -C <integration> worktree add --detach "$S" main` has no `worktree remove`; existing strays
`/var/folders/…/T/opencode/wp-f3-rerun` (integration) and `~/github/wt/aioloxone-main` (detached cdcfdce).
Fix: case scripts and `_policy._git` scrub `GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR
GIT_PREFIX GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES` (patch 16 for the policy, direct edit
for the case scripts); guard denies `git config` writes to `core.*` and edits under `.git/` (G-6);
preflight and `gate_stop.sh` check `git config --get core.bare` = false in the common dir; RUN-R.3
smoke uses `trap 'git -C … worktree remove --force "$S"' EXIT`.

### G-15 — blocking (owner action) — the shared checkout still runs the pre-clean-room guard
Evidence: `git -C SHARED branch --show-current` → `wp/A.2-day-wip`; `grep -c CLEAN_ROOM SHARED/scripts/guard/guard_bash.sh` → 0; no `_policy.py`.
Fix: RUN-R.3 checklist step 1 (switch to main or never root a session there); WP-G.1 adds an
orchestrator preflight that refuses to dispatch while it holds.

### G-16 — minor — substring and bare-word false positives
Evidence: from a worktree whose path contains the reference name, 21 must-allow rows fail
(`bashcmd 'git log --oneline -5'` → "…/scratchpad/wt/log is the reference implementation…", exit 2);
`bashcmd 'git grep -n deadbeef0'` → exit 2 (REVISH); `bashcmd 'rg -n "<reference name>" src/aioloxone/protocol'` → exit 2
(the lane cannot look for its own citation hits); settings `Bash(git show:*)` is unconditional.
Fix (patch 15): match the tainted name only on components *outside* the session's own worktree and TMPDIR;
bare words that do not exist are not paths; REVISH only for args that resolve; allow `rg/grep` of the name inside the lane worktree.

### G-17 — minor — documentation drift
README says `.agents/skills/release/SKILL.md` is protected (not in `protected-paths.txt`); README's
integration line names 05/06/08 only (needs 07's guard hunks, G-13); the clean-room case script
allows `uv add` that RUN-R.3 forbids (G-12); `protected-paths.txt` lists `.codex/` and
`tests/fixtures/recorded/` which the integration does not have (harmless).
Fix: WP-G.5 corrects the README rows; WP-G.3 the case row.
