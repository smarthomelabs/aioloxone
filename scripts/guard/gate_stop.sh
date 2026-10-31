#!/usr/bin/env bash
# Stop hook (Claude Code): before the agent reports "done", run the fast gate on
# a working tree with Python changes. On failure, block the stop once with the
# summary; the second stop in a row passes (stop_hook_active) to avoid loops.
set -uo pipefail
# shellcheck source=scripts/guard/_lib.sh
source "$(dirname "$0")/_lib.sh"

[ -n "$(guard_field stop_active)" ] && exit 0
cd "$GUARD_ROOT" || exit 0

changed="$( { git diff --name-only HEAD -- '*.py' '*.pyi'; git ls-files --others --exclude-standard -- '*.py' '*.pyi'; } 2>/dev/null | sort -u)"
[ -z "$changed" ] && exit 0

failures=""
run() {  # run <label> <command...>
    local label="$1"
    shift
    local out
    if ! out="$("$@" 2>&1)"; then
        failures+="## ${label}"$'\n'"$(printf '%s' "$out" | tail -n 40)"$'\n\n'
    fi
}

# shellcheck disable=SC2086 # word splitting of the file list is intended
run "ruff check" uv run --no-sync ruff check --quiet -- $changed
run "ruff format --check" uv run --no-sync ruff format --check --quiet -- $changed
run "mypy" uv run --no-sync mypy
run "pytest (fast subset)" uv run --no-sync pytest -x -q -m "not slow" --no-cov -p no:cacheprovider

[ -z "$failures" ] && exit 0

python3 -c '
import json, sys
reason = "The fast gate failed. Fix these before you report done (definition of done: AGENTS.md hard rule 12):\n\n" + sys.argv[1]
print(json.dumps({"decision": "block", "reason": reason[:6000]}))
' "$failures"
exit 0
