#!/usr/bin/env bash
# Cases for the clean-room rules in scripts/guard/ (WP-R §3, hardened by WP-F.2).
#
#   bash docs/provenance/owner-patches/guard-clean-room-cases.sh
#   bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir /tmp/guard
#
# Exit 0 when every case behaves. WP-F.2 "Tests" runs it three times and pastes all
# three into the report:
#
#   1. against the guards as `main` has them — every row marked `F.2` FAILS, which
#      is the non-vacuity proof that the patch closes a real gap;
#   2. against a worktree with patches 05-08 applied — everything behaves;
#   3. with CLEAN_ROOM unset — the R.2 spec-team allowances still hold.
#
# One row is `check <expect> <switch> <guard> <payload> [cwd] [VAR=value…]`. The
# payload names the tool as well as the path, because the rules judge *where a path
# lands* and *which tool asked*:
#
#   command:<cmd>             the shell tool (Bash / bash / shell)
#   path:<file>               an edit tool (Edit|Write|MultiEdit|NotebookEdit|patch)
#   read:<file>               a read tool (Read / read)
#   ocread:<file>             a read tool through the OpenCode plugin envelope
#   grep:<pattern>%<path>     a search tool: the pattern and the directory it walks
#   glob:<pattern>%<path>     the same, glob spelling
#
# Paths are built at run time (never a literal home directory), so the rows name the
# real shared checkout, the real reference checkout and the real worktrees of the
# host they run on. `legacy/` and the reference checkout are never opened: the rules
# judge path strings, and so do these cases.
set -uo pipefail

usage() {
    printf 'usage: %s [--guard-dir <directory holding _lib.sh and the guards>]\n' "$0" >&2
}
dir="scripts/guard"
while [ "$#" -gt 0 ]; do
    case "$1" in
        --guard-dir)
            dir="${2:?}"
            shift 2
            ;;
        -h | --help)
            usage
            exit 0
            ;;
        *)
            printf 'unknown argument: %s\n' "$1" >&2
            usage
            exit 2
            ;;
    esac
done
# Absolute, because rows with a cwd run `cd "$cwd"` first: a relative --guard-dir
# would then point at the *case's* tree, not the guards the caller named.
dir="$(cd -- "$dir" 2>/dev/null && pwd)" || {
    printf 'no such guard directory: %s\n' "${dir}" >&2
    exit 2
}
[ -f "$dir/guard_bash.sh" ] || { echo "no guard_bash.sh in $dir" >&2; exit 2; }

repo="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
common="$(git -C "$repo" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
primary="$(dirname "$common")" # the shared checkout: the one holding the .git directory
ref_home="\$HOME/github/PyLoxone/custom_components/loxone"
cache="\$HOME/Library/Caches/pyloxone"
notes="\$HOME/github/loxone-mac/docs/pyloxone"

payload() { # payload command:…|path:…|read:…|ocread:…|grep:…%…|glob:…%…
    python3 - "$1" <<'PY'
import json
import sys

spec, kind, arg = sys.argv[1], sys.argv[1].split(":", 1)[0], sys.argv[1].split(":", 1)[1]
claude = {"command": ("Bash", {"command": arg})}
shapes = {
    "path": ("Edit", {"file_path": arg, "content": "x"}),
    "read": ("Read", {"file_path": arg}),
    "grep": ("Grep", dict(zip(("pattern", "path"), arg.split("%", 1)))),
    "glob": ("Glob", dict(zip(("pattern", "path"), arg.split("%", 1)))),
}
if kind == "command":
    tool, args = claude["command"]
elif kind == "ocread":
    print(json.dumps({"tool": "read", "args": {"filePath": arg}}))
    raise SystemExit(0)
elif kind in shapes:
    tool, args = shapes[kind]
else:
    raise SystemExit(f"unknown payload {spec!r}")
print(json.dumps({"tool_name": tool, "tool_input": args}))
PY
}

fails=0
check() { # check <expect> <switch> <guard> <payload> [cwd] [VAR=value…]
    local expect="$1" switch="$2" guard="$3" arg="$4" cwd="${5:-$repo}"
    if [ "$#" -ge 5 ]; then
        shift 5
    else
        shift 4
    fi
    local envs=("$@") run
    if [ "$switch" = "on" ]; then
        run=(env CLEAN_ROOM=1 "${envs[@]+"${envs[@]}"}")
    else
        run=(env -u CLEAN_ROOM "${envs[@]+"${envs[@]}"}")
    fi
    local out got json
    json="$(mktemp)"
    payload "$arg" >"$json"
    out="$(cd "$cwd" && "${run[@]}" bash "$dir/$guard" <"$json" 2>&1)"
    rm -f "$json"
    got="allow"
    grep -q '"permissionDecision": *"deny"\|BLOCKED by' <<<"$out" && got="deny"
    if [ "$got" = "$expect" ]; then
        printf 'PASS  %-5s %-3s %-16s %s\n' "$expect" "$switch" "$guard" "$arg"
    else
        printf 'FAIL  want %-5s got %-5s %-3s %-16s %s\n' "$expect" "$got" "$guard" "$arg"
        fails=$((fails + 1))
    fi
}

# --- inert without the switch: R.2 reads the reference on purpose --------------
check allow off guard_bash.sh 'command:grep -rn "def _hash_token" "$HOME/github/PyLoxone/custom_components"'
check allow off guard_bash.sh 'command:cat legacy/README.md'
check allow off guard_bash.sh 'command:git log -p -- legacy/'
check allow off guard_bash.sh "command:ls -la \$HOME/github/PyLoxone"
check allow off guard_bash.sh "command:cd \$HOME/github/PyLoxone && cat README.md"
check allow off guard_bash.sh 'command:git show HEAD~1:src/aioloxone/protocol/ll.py'
check allow off guard_bash.sh "command:cat $primary/src/aioloxone/protocol/ll.py"
check allow off guard_bash.sh "command:pip download pyloxone-api --no-deps -d /tmp/ref"
check allow off guard_paths.sh "read:$primary/src/aioloxone/protocol/ll.py"
check allow off guard_paths.sh 'read:legacy/aioloxone/protocol/ll.py'

# --- denied with the switch: the four accidental routes (R.1's cases) ----------
check deny on guard_bash.sh 'command:grep -rn "def _hash_token" "$HOME/github/PyLoxone/custom_components"'
check deny on guard_bash.sh 'command:rg helpers.py ~/github/PyLoxone/custom_components/loxone'
check deny on guard_bash.sh 'command:cat /Users/dev/github/PyLoxone/custom_components/loxone/helpers.py'
check deny on guard_bash.sh 'command:head -40 legacy/aioloxone/protocol/ll.py'
check deny on guard_bash.sh 'command:git show HEAD:legacy/aioloxone/structure/index.py'
check deny on guard_bash.sh 'command:git log -p -- legacy/'
check deny on guard_bash.sh 'command:git blame -- legacy/README.md'
check deny on guard_bash.sh 'command:git ls-tree -r --name-only d266d8e custom_components/loxone'
check deny on guard_bash.sh 'command:python -c "import pyloxone_api.connection"'

# --- F.2: every verb reaches the reference, not just the four readers (L-3) ----
check deny on guard_bash.sh "command:ls -la \$HOME/github/PyLoxone"
check deny on guard_bash.sh "command:cp -r \$HOME/github/PyLoxone /tmp/ref"
check deny on guard_bash.sh "command:rsync -a \$HOME/github/PyLoxone/ /tmp/ref/"
check deny on guard_bash.sh "command:tar czf /tmp/ref.tgz \$HOME/github/PyLoxone"
check deny on guard_bash.sh "command:open \$HOME/github/PyLoxone"
check deny on guard_bash.sh "command:python -c \"print(open('\$HOME/github/PyLoxone/README.md').read())\""

# --- F.2: a segment the old single regex never looked at (L-3) -----------------
check deny on guard_bash.sh "command:true && cat $ref_home/helpers.py"
check deny on guard_bash.sh "command:cd \$HOME/github/PyLoxone && cat custom_components/loxone/helpers.py"
check deny on guard_bash.sh 'command:cat ../PyLoxone/custom_components/loxone/helpers.py' "$primary"
check deny on guard_bash.sh "command:git -C \$HOME/github/PyLoxone show HEAD:custom_components/loxone/helpers.py"
check deny on guard_bash.sh "command:echo \$(cat $ref_home/helpers.py)"
check deny on guard_bash.sh "command:echo \`cat $ref_home/helpers.py\`"
check deny on guard_bash.sh 'command:cd legacy && cat aioloxone/protocol/ll.py'
check deny on guard_bash.sh 'command:rg -n def legacy'
check deny on guard_bash.sh 'command:git log -1 -p -- legacy/'
check deny on guard_bash.sh 'command:cat ~/github/wt/aioloxone/legacy/aioloxone/protocol/ll.py'

# --- F.2: fetching the reference package instead of reading it (L-3) -----------
check deny on guard_bash.sh 'command:uvx --from pyloxone-api python -c "import pyloxone_api"'
check deny on guard_bash.sh 'command:pip download pyloxone-api --no-deps -d /tmp/ref'
check deny on guard_bash.sh 'command:pip install pyloxone-api'
check deny on guard_bash.sh 'command:uv pip install pyloxone-api'
check deny on guard_bash.sh 'command:uv add pyloxone-api'
check deny on guard_bash.sh 'command:uv tool install pyloxone-api'

# --- F.2 review finding 4: the index rule is name-gated, not verb-gated --------
# WP-F.3 adds approved dev dependencies while R.3 runs with the switch on, so an
# install that names nothing of the reference's must pass. The non-vacuity pair
# for every deny row above: remove the name gate and these three FAIL.
check allow on guard_bash.sh 'command:uv add httpx'
check allow on guard_bash.sh 'command:uv add --dev hypothesis'
check allow on guard_bash.sh 'command:pip install --no-deps -t /tmp/scratch attrs'

# --- F.2: the derived code the lane deletes, out of history (L-3) --------------
check deny on guard_bash.sh 'command:git show HEAD~1:src/aioloxone/protocol/ll.py'
check deny on guard_bash.sh 'command:git show main:src/aioloxone/protocol/ll.py'
check deny on guard_bash.sh 'command:git log --patch -- src/aioloxone/protocol/'
check deny on guard_bash.sh 'command:git diff HEAD~1 -- src/aioloxone/protocol/'
check deny on guard_bash.sh 'command:git cat-file -p main:src/aioloxone/protocol/ll.py'
check deny on guard_bash.sh 'command:git archive main src/aioloxone | tar -x -O'
check deny on guard_bash.sh 'command:git restore --source=main src/aioloxone/protocol/ll.py'
check deny on guard_bash.sh 'command:git checkout main -- src/aioloxone/protocol/ll.py'
check deny on guard_bash.sh 'command:git grep -n token main -- src/aioloxone'
check deny on guard_bash.sh 'command:git stash show -p'
check deny on guard_bash.sh 'command:git format-patch -1 HEAD'

# --- F.2: the same code in another checkout, or in a built wheel (L-2, L-3) ----
check deny on guard_bash.sh "command:cat $primary/src/aioloxone/protocol/ll.py"
check deny on guard_bash.sh "command:cat $primary/.wt/main/src/aioloxone/protocol/ll.py"
check deny on guard_bash.sh "command:cat $primary/dist/aioloxone-0.0.1-py3-none-any.whl"
check deny on guard_bash.sh 'command:cat ~/github/wt/aioloxone/src/aioloxone/protocol/ll.py'
check deny on guard_bash.sh "command:tail -20 $primary/tests/protocol/test_ll.py"

# --- F.2: the path rules, judged in the checkout that owns the target (L-2) ----
check deny on guard_paths.sh "path:$repo/scripts/guard/guard_bash.sh" "$repo" "CLAUDE_PROJECT_DIR=$primary"
check deny on guard_paths.sh "path:$repo/.claude/settings.json" "$repo" "CLAUDE_PROJECT_DIR=$primary"
check deny on guard_paths.sh "path:$repo/.github/workflows/ci.yaml" "$repo" "CLAUDE_PROJECT_DIR=$primary"
check allow on guard_paths.sh "path:$repo/docs/spec/probe.md" "$repo" "CLAUDE_PROJECT_DIR=$primary/.wt/main"
check deny on guard_paths.sh "path:$repo/scripts/guard/guard_bash.sh" "$repo" "CLAUDE_PROJECT_DIR=$primary/.wt/main"

# --- F.2: reads are judged too, not only edits (L-3) --------------------------
check deny on guard_paths.sh 'read:legacy/aioloxone/protocol/ll.py'
check deny on guard_paths.sh "read:$primary/src/aioloxone/protocol/ll.py"
check deny on guard_paths.sh "read:$primary/.wt/main/src/aioloxone/protocol/ll.py"
check deny on guard_paths.sh "read:$primary/dist/aioloxone-0.0.1-py3-none-any.whl"
check deny on guard_paths.sh 'read:.env'
check deny on guard_paths.sh "ocread:$primary/src/aioloxone/protocol/ll.py"
check deny on guard_paths.sh 'grep:PyLoxone%legacy'
check deny on guard_paths.sh 'glob:**/pyloxone_api/**%.'
check deny on guard_paths.sh 'glob:**/pyloxone_api/**%'
check deny on guard_paths.sh 'grep:PyLoxone%'
check allow on guard_paths.sh 'read:/tmp/gate-output.json'
check deny on guard_paths.sh "read:$notes/HANDOFF.md"

# --- the switch must not swallow the lane's own work --------------------------
check allow on guard_bash.sh 'command:git log --oneline -5'
check allow on guard_bash.sh 'command:grep -rn def src/aioloxone/protocol/ll.py'
check allow on guard_bash.sh 'command:uv run pytest tests/provenance -q'
check allow on guard_bash.sh 'command:git log --oneline'
check allow on guard_bash.sh 'command:git diff'
check deny on guard_bash.sh 'command:git diff --stat HEAD~1'
check allow on guard_bash.sh 'command:git rm src/aioloxone/protocol/ll.py'
check allow on guard_bash.sh 'command:git commit -m "refactor(protocol): remove derived implementation"'
check allow on guard_bash.sh 'command:uv run scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets --prerewrite 7de6aed'
check allow on guard_bash.sh 'command:uv run python scripts/provenance/similarity.py --all-files --ref "prerewrite=$PWD@7de6aed:src" src/aioloxone/protocol/ll.py'
check allow on guard_bash.sh 'command:uv run stubgen -o .r3-stubs src/aioloxone/protocol/ll.py'
check allow on guard_bash.sh 'command:uv run prek run --all-files'
check allow on guard_bash.sh "command:cat $cache/CommunicatingWithMiniserver-v16.pdf | head"
check allow on guard_bash.sh "command:pdftotext $cache/StructureFile-v17.pdf -"
check allow on guard_bash.sh "command:cat $notes/structure-file-notes.md"
check deny on guard_bash.sh "command:cat $notes/pyloxone-gaps.md"
check allow on guard_paths.sh 'path:src/aioloxone/protocol/ll.py'
check allow on guard_paths.sh 'path:docs/spec/protocol.md'
check allow on guard_paths.sh 'read:scripts/guard/guard_bash.sh'
check allow on guard_paths.sh 'read:README.md'
check allow on guard_paths.sh "ocread:$cache/StructureFile-v16.pdf"
check allow on guard_paths.sh 'read:docs/spec/protocol.md'

# --- .r3-forbidden and .r3-removal, in a throw-away repository ----------------
# The lane setup the RUN-R.3 dispatch writes: .r3-forbidden lists the bodies the
# lane replaces, .r3-removal names the commit that removed them. A revision read is
# allowed only for HEAD or a commit after it, and never for a listed path.
lane="$(mktemp -d)/lane"
mkdir -p "$lane/tests"
printf 'imported body\n' >"$lane/forbidden.py"
printf 'read me\n' >"$lane/README.md"
printf 'imported test\n' >"$lane/tests/test_forbidden.py"
git -C "$lane" init -q
git -C "$lane" add -A
git -C "$lane" -c user.name=case -c user.email=case@example.invalid commit -qm "imported derived implementation"
git -C "$lane" rm -q forbidden.py
git -C "$lane" add -A
git -C "$lane" -c user.name=case -c user.email=case@example.invalid commit -qm "refactor(x): remove derived implementation (WP-R R.3)"
printf 'HEAD\n' >"$lane/.r3-removal"
printf '# bodies this lane replaces\nforbidden.py\ntests/\n' >"$lane/.r3-forbidden"
printf 'rebuilt from docs/spec/protocol.md\n' >"$lane/forbidden.py"

check allow on guard_bash.sh 'command:cat forbidden.py' "$lane"
check allow on guard_bash.sh 'command:cat README.md' "$lane"
check allow on guard_bash.sh 'command:git show HEAD:README.md' "$lane"
check allow on guard_bash.sh 'command:git rm tests/test_forbidden.py' "$lane"
check allow on guard_bash.sh 'command:uv run stubgen -o .r3-stubs tests/test_forbidden.py' "$lane"
check deny on guard_bash.sh 'command:cat tests/test_forbidden.py' "$lane"
check deny on guard_bash.sh 'command:git show HEAD~1:README.md' "$lane"
check deny on guard_bash.sh 'command:git show HEAD~1:forbidden.py' "$lane"
check deny on guard_bash.sh 'command:git show HEAD:forbidden.py' "$lane"
check deny on guard_bash.sh 'command:git show HEAD:tests/test_forbidden.py' "$lane"
check deny on guard_bash.sh 'command:git diff HEAD~1 -- forbidden.py' "$lane"
check deny on guard_bash.sh 'command:git log --follow -p -- forbidden.py' "$lane"
check deny on guard_bash.sh 'command:git cat-file -p HEAD~1:forbidden.py' "$lane"
check allow on guard_paths.sh 'path:forbidden.py' "$lane"
check allow on guard_paths.sh 'read:README.md' "$lane"
check deny on guard_paths.sh 'read:tests/test_forbidden.py' "$lane"

echo
if [ "$fails" -eq 0 ]; then
    echo "all clean-room guard cases behave"
    exit 0
fi
echo "$fails clean-room guard case(s) wrong"
exit 1
