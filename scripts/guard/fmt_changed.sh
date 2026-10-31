#!/usr/bin/env bash
# PostToolUse hook for edits: format and lint-fix the touched Python file, then
# report what ruff and mypy still find. Exit 2 hands the report back to the
# agent (Claude Code shows stderr of a PostToolUse exit 2 to the model).
set -uo pipefail
# shellcheck source=scripts/guard/_lib.sh
source "$(dirname "$0")/_lib.sh"

path="$(guard_field path)"
case "$path" in
    *.py | *.pyi) ;;
    *) exit 0 ;;
esac
[ -f "$path" ] || exit 0
cd "$GUARD_ROOT" || exit 0

uv run --no-sync ruff format --quiet -- "$path" >/dev/null 2>&1
uv run --no-sync ruff check --fix --quiet -- "$path" >/dev/null 2>&1

report=""
if ! out="$(uv run --no-sync ruff check --quiet -- "$path" 2>&1)"; then
    report+="ruff check ${path}:"$'\n'"${out}"$'\n'
fi
case "$path" in
    tests/*) ;; # the test tree is type-checked in the Stop gate and in CI
    *)
        if ! out="$(uv run --no-sync mypy --follow-imports=silent -- "$path" 2>&1)"; then
            report+="mypy ${path}:"$'\n'"${out}"$'\n'
        fi
        ;;
esac

if [ -n "$report" ]; then
    printf '%s' "$report" | head -c 4000 >&2
    exit 2
fi
exit 0
