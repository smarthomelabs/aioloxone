#!/usr/bin/env bash
# Fail-closed wrapper for the Claude Code hooks (WP-H.5, finding A-5).
#
# A hook whose command cannot be run exits 127, and Claude Code reads 127 as
# "no verdict" and answers *allow*: one `mv scripts/guard /tmp/g` switched
# every hook of this repository off (red-team finding A-5, measured). So every
# command in .claude/settings.json is an inline `/bin/sh -c` that checks this
# wrapper is there and executable before exec'ing it, and exits 2 — a block —
# when it is not. This script closes the next layer: the wrapper is present,
# but the guard script it must run, or the set that script sources, is not
# there — `rm scripts/guard/guard_bash.sh`, a partial `git rm -r scripts`, an
# `rm scripts/guard/_lib.sh` that would leave every adapter exiting on an
# empty command and answer *allow*. A guard that cannot judge a call is a
# DENY, never a pass — the same shape _policy.py's main already fails closed
# on its own exceptions (WP-G.3).
#
# Usage: hook.sh <guard-script> [args…] — stdin and arguments pass through to
# the guard; the guard's own verdict (0 allow, 2 deny) is the wrapper's
# verdict. The wrapper only ever turns a *missing* guard into a denial; it
# never overrides a verdict the guard actually gave.
set -uo pipefail
guard_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)" || guard_dir=""
deny_missing() {  # deny_missing <what> — never returns
    printf '%s\n' '{"permissionDecision": "deny", "permissionDecisionReason": "guard wrapper: '"$1"' is missing or not executable, so the guard cannot judge this call; the guard fails closed (WP-H.5, finding A-5)"}'
    echo "BLOCKED by guard wrapper: $1; restore scripts/guard/ before continuing" >&2
    exit 2
}
if [ "$#" -lt 1 ] || [ -z "$guard_dir" ]; then
    deny_missing "the wrapper was invoked without a guard script"
fi
target="$guard_dir/$1"
shift
[ -f "$target" ] && [ -x "$target" ] || deny_missing "${target##*/} is missing or not executable"
# The adapters all source _lib.sh, which runs _policy.py; a set with one of
# those missing misjudges every call (an empty `guard_field` reads as "no
# command" and exits 0), so the wrapper asks for the whole set.
[ -r "$guard_dir/_lib.sh" ] || deny_missing "_lib.sh is missing"
[ -r "$guard_dir/_policy.py" ] || deny_missing "_policy.py is missing"
exec "$target" "$@"
