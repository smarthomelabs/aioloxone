#!/usr/bin/env bash
# commit-msg hook (WP-F.2 deliverable 4, finding L-14): AGENTS.md rule 11 — no AI
# attribution trailer, and no Signed-off-by added by an agent; the human signs the DCO.
#
# Until now nothing checked a commit message at all: guard_bash.sh pattern-matches the
# `git commit` command line, so `git commit -F <file>` wrote `Co-Authored-By: …` and an
# agent `Signed-off-by:` straight into history, and there was no commit-msg hook and no
# CODEOWNERS even though check_protected.sh's comment pointed at one.
#
# How the human is told apart from the agent: the owner exports HUMAN_DCO=1 in their own
# shell profile, the same way LOXONE_PROD_HOST is exported, and guard_bash.sh denies the
# name to an agent. The guard is a convenience layer; the DCO app and branch protection
# stay the binding gates.
#
# Usage: check_commit_msg.sh [message-file…]  — git and prek pass the message file as
# the only argument; with no readable file argument the message is read on stdin, so the
# script is also usable by hand (`git log -1 --format=%B | scripts/guard/check_commit_msg.sh`).
# Anything that is not a readable file is ignored: a hook must not fail because it was
# handed an unexpected argument, and it must not pass because it was handed nothing.
set -uo pipefail

files=()
for arg in "$@"; do
    [ -f "$arg" ] && files+=("$arg")
done
if [ "${#files[@]}" -eq 0 ]; then
    single="$(mktemp)"
    trap 'rm -f "$single"' EXIT
    cat >"$single" # no usable file argument: read the message on stdin
    files=("$single")
fi

fail() {
    printf 'commit-msg: %s\n' "$1" >&2
    exit 1
}

for message in "${files[@]}"; do
    while IFS= read -r line; do
        case "$line" in
            '#'*) continue ;;
        esac
        if printf '%s' "$line" | grep -Eqi '^[[:space:]]*(Co-Authored-By|Assisted-by|Co-authored-by):'; then
            fail "no AI attribution trailer (AGENTS.md rule 11): '${line}'. Disclose the AI help in the pull-request description instead."
        fi
        if printf '%s' "$line" | grep -Eqi '^[[:space:]]*Signed-off-by:' && [ "${HUMAN_DCO:-0}" != "1" ]; then
            fail "Signed-off-by is the human's DCO signature (AGENTS.md rule 11); the owner exports HUMAN_DCO=1 in their own shell profile."
        fi
    done <"$message"
done

exit 0
