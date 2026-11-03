#!/usr/bin/env bash
# Test cases for the push rule in scripts/guard/guard_bash.sh (WP-R §7.2).
#
# Proposal from WP-R R.1: the guard is a protected file, so the owner applies
# `01-guard-push-policy.patch` and then runs this to prove the rule catches the
# spelling that escaped in the integration repository. It needs no repository
# changes: it feeds the guard the same JSON a PreToolUse hook receives.
#
#   bash docs/provenance/owner-patches/guard-push-cases.sh
#   bash docs/provenance/owner-patches/guard-push-cases.sh --guard /tmp/guard_bash.sh
#
# Exit code 0 when every case behaves, 1 otherwise. Every case is one command
# line; "deny" means the guard must answer with its deny JSON and exit 2.
set -uo pipefail

guard="scripts/guard/guard_bash.sh"
if [ "${1:-}" = "--guard" ]; then
    guard="${2:?usage: --guard <path to guard_bash.sh>}"
elif [ "${1:-}" = "--guard-dir" ]; then
    # WP-F.2: the guard scripts are a set now (guard_bash.sh sources _lib.sh, which
    # runs _policy.py), so a patched copy is a directory, not one file. Same switch
    # as guard-clean-room-cases.sh, so the report runs both against the same copy.
    guard="${2:?usage: --guard-dir <directory holding _lib.sh and the guards>}/guard_bash.sh"
fi
[ -f "$guard" ] || { echo "no guard at $guard" >&2; exit 2; }

# One line per case: <expect>|<command>
#
# The first block is what the old pattern missed: `git` behind a path, behind
# `command `, behind `env `, behind a backslash, and anywhere but at the start.
CASES=(
    "deny|git push"
    "deny|git push origin main"
    "deny|git    push"
    "deny|/usr/bin/git push origin main"
    "deny|/opt/homebrew/bin/git push"
    "deny|command git push -u origin wp/R.1"
    "deny|env git push"
    "deny|\\\\git push"
    "deny|cd ~/github/aioloxone && git push"
    "deny|git status && git push --force-with-lease"
    "deny|GIT_PAGER=cat git push origin HEAD"
    "deny|git push --tags"
    "deny|git push origin :refs/heads/main"
    "deny|git push --force origin main"
    "allow|git pushy --version"
    "allow|git status"
    "allow|git pull --ff-only"
    "allow|git log --oneline -3"
    "allow|echo not-a-push"
)

fails=0
for case in "${CASES[@]}"; do
    expect="${case%%|*}"
    command="${case#*|}"
    payload="$(python3 -c 'import json,sys; print(json.dumps({"tool_input": {"command": sys.argv[1]}}))' "$command")"
    if printf '%s' "$payload" | bash "$guard" >/dev/null 2>&1; then
        got="allow"
    else
        got="deny"
    fi
    if [ "$got" = "$expect" ]; then
        printf 'PASS  %-6s %s\n' "$expect" "$command"
    else
        printf 'FAIL  want %-5s got %-5s %s\n' "$expect" "$got" "$command"
        fails=$((fails + 1))
    fi
done

# The WP-R §7.2 recommendation, when the owner uncomments it: exactly one push
# is allowed and it must be the whole command. Only checked when uncommented, so
# the same script is right before and after that decision.
if grep -Eq '^[^#]*guard_deny "Only .*git push origin main' "$guard" 2>/dev/null; then
    payload="$(python3 -c 'import json,sys; print(json.dumps({"tool_input": {"command": "git push origin main"}}))')"
    if printf '%s' "$payload" | bash "$guard" >/dev/null 2>&1; then
        printf 'PASS  allow  git push origin main (the section 7.2 exception)\n'
    else
        printf 'FAIL  want allow  git push origin main with the exception enabled\n'
        fails=$((fails + 1))
    fi
    for extra in 'git push -f origin main' 'git push origin main && git tag v1' 'git push origin wp/R.1'; do
        payload="$(python3 -c 'import json,sys; print(json.dumps({"tool_input": {"command": sys.argv[1]}}))' "$extra")"
        if printf '%s' "$payload" | bash "$guard" >/dev/null 2>&1; then
            printf 'FAIL  want deny  %s\n' "$extra"
            fails=$((fails + 1))
        else
            printf 'PASS  deny   %s\n' "$extra"
        fi
    done
fi

echo
if [ "$fails" -eq 0 ]; then
    echo "all push guard cases behave"
    exit 0
fi
echo "$fails push guard case(s) wrong"
exit 1
