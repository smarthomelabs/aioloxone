#!/usr/bin/env bash
# Cases for the clean-room read block (WP-R §3), proposed by R.1.
#
#   bash docs/provenance/owner-patches/guard-clean-room-cases.sh \
#        --guard-dir /tmp/guard            # a directory holding _lib.sh + the two guards
#
# Proves three things, in this order: with AIOLXONE_CLEAN_ROOM unset the block is
# inert (the spec team of R.2 reads the reference on purpose), with the switch set
# the block denies the four ways a run reaches the reference by accident, and the
# edit guard denies an edit under the imported history. Exit 0 when all behave.
set -uo pipefail

dir="scripts/guard"
if [ "${1:-}" = "--guard-dir" ]; then
    dir="${2:?usage: --guard-dir <directory holding _lib.sh and the guards>}"
fi
[ -f "$dir/guard_bash.sh" ] || { echo "no guard_bash.sh in $dir" >&2; exit 2; }

payload() {  # payload command|path
    case "$1" in
        command:*) python3 -c 'import json,sys; print(json.dumps({"tool_input": {"command": sys.argv[1]}}))' "${1#command:}" ;;
        path:*) python3 -c 'import json,sys; print(json.dumps({"tool_input": {"file_path": sys.argv[1]}}))' "${1#path:}" ;;
    esac
}

fails=0
check() {  # check <expect> <switch> <guard> <payload-arg>
    local expect="$1" switch="$2" guard="$3" arg="$4"
    if [ "$switch" = "on" ]; then
        out="$(payload "$arg" | AIOLXONE_CLEAN_ROOM=1 bash "$dir/$guard" 2>&1)"
    else
        out="$(payload "$arg" | env -u AIOLXONE_CLEAN_ROOM bash "$dir/$guard" 2>&1)"
    fi
    got="allow"
    grep -q '"permissionDecision": *"deny"\|BLOCKED by' <<<"$out" && got="deny"
    if [ "$got" = "$expect" ]; then
        printf 'PASS  %-5s %-3s %-16s %s\n' "$expect" "$switch" "$guard" "$arg"
    else
        printf 'FAIL  want %-5s got %-5s %-3s %-16s %s\n' "$expect" "$got" "$switch" "$guard" "$arg"
        fails=$((fails + 1))
    fi
}

# --- inert without the switch: R.2 reads the reference deliberately -----------
check allow off guard_bash.sh 'command:grep -rn "def _hash_token" "$HOME/github/PyLoxone/custom_components"'
check allow off guard_bash.sh 'command:cat legacy/README.md'
check allow off guard_bash.sh 'command:git log -p -- legacy/'

# --- denied with the switch: the four accidental routes -----------------------
check deny on guard_bash.sh 'command:grep -rn "def _hash_token" "$HOME/github/PyLoxone/custom_components"'
check deny on guard_bash.sh 'command:rg helpers.py ~/github/PyLoxone/custom_components/loxone'
check deny on guard_bash.sh 'command:cat /Users/dev/github/PyLoxone/custom_components/loxone/helpers.py'
check deny on guard_bash.sh 'command:head -40 legacy/aioloxone/protocol/ll.py'
check deny on guard_bash.sh 'command:git show HEAD:legacy/aioloxone/structure/index.py'
check deny on guard_bash.sh 'command:git log -p -- legacy/'
check deny on guard_bash.sh 'command:git blame -- legacy/README.md'
check deny on guard_bash.sh 'command:git ls-tree -r --name-only d266d8e custom_components/loxone'
check deny on guard_bash.sh 'command:python -c "import pyloxone_api.connection"'

# --- the switch must not swallow ordinary work --------------------------------
check allow on guard_bash.sh 'command:git log --oneline -5'
check allow on guard_bash.sh 'command:grep -rn def src/aioloxone/protocol/ll.py'
check allow on guard_bash.sh 'command:uv run pytest tests/provenance -q'

# --- the edit guard -----------------------------------------------------------
check deny on guard_paths.sh 'path:legacy/aioloxone/protocol/ll.py'
check allow off guard_paths.sh 'path:legacy/aioloxone/protocol/ll.py'
check deny on guard_paths.sh 'path:src/aioloxone/pyloxone_api/connection.py'

echo
if [ "$fails" -eq 0 ]; then
    echo "all clean-room guard cases behave"
    exit 0
fi
echo "$fails clean-room guard case(s) wrong"
exit 1
