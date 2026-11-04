#!/usr/bin/env bash
# Stop hook (Claude Code): before the agent reports "done", run the fast gate on
# a working tree with Python changes. On failure, block the stop once with the
# summary; the second stop in a row passes (stop_hook_active) to avoid loops.
set -uo pipefail
# shellcheck source=scripts/guard/_lib.sh
source "$(dirname "$0")/_lib.sh"

[ -n "$(guard_field stop_active)" ] && exit 0
cd "$GUARD_ROOT" || exit 0

failures=""

# WP-G.3 (finding G-14): the same check check_protected.sh makes, asked here first
# because the Stop hook is where a lane notices the damage soonest — it runs in the
# lane's own hook environment, before the agent reports done. A scratch `git init` that
# inherited GIT_DIR decides it is bare and writes core.bare=true into the *common*
# config, and every later git command in that checkout then fails for a reason that has
# nothing to do with the change. Asked of the common directory's own file, so the
# hook's GIT_DIR cannot point the question somewhere else, and before the "no Python
# changes" shortcut: a broken checkout is a failure whether or not anything is to test.
common_dir="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
if [ -n "$common_dir" ] &&
    [ "$(git config --file "$common_dir/config" --get core.bare 2>/dev/null)" = "true" ]; then
    failures+="## core.bare in the common git config"$'\n'\
"core.bare is true in ${common_dir}/config: a scratch repository wrote its configuration into a
real one (WP-G.3, finding G-14). Set it back to false and scrub GIT_DIR and GIT_INDEX_FILE from
the script that did it; nothing else in this checkout works until you do."$'\n\n'
fi

changed="$( { git diff --name-only HEAD -- '*.py' '*.pyi'; git ls-files --others --exclude-standard -- '*.py' '*.pyi'; } 2>/dev/null | sort -u)"
if [ -z "$changed" ] && [ -z "$failures" ]; then
    exit 0
fi

run() {  # run <label> <command...>
    local label="$1"
    shift
    local out
    if ! out="$("$@" 2>&1)"; then
        failures+="## ${label}"$'\n'"$(printf '%s' "$out" | tail -n 40)"$'\n\n'
    fi
}

if [ -n "$changed" ]; then
    # shellcheck disable=SC2086 # word splitting of the file list is intended
    run "ruff check" uv run --no-sync ruff check --quiet -- $changed
    run "ruff format --check" uv run --no-sync ruff format --check --quiet -- $changed
    run "mypy" uv run --no-sync mypy
    run "pytest (fast subset)" uv run --no-sync pytest -x -q -m "not slow" --no-cov -p no:cacheprovider
fi

[ -z "$failures" ] && exit 0

python3 -c '
import json, sys
reason = "The fast gate failed. Fix these before you report done (definition of done: AGENTS.md hard rule 12):\n\n" + sys.argv[1]
print(json.dumps({"decision": "block", "reason": reason[:6000]}))
' "$failures"
exit 0
