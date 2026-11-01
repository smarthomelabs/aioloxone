#!/usr/bin/env bash
# PreToolUse guard for shell commands (Claude: matcher "Bash"; Copilot: every
# tool, non-shell calls pass through). Denies publishing, upstream interaction,
# hook bypasses and any command aimed at production hardware.
#
# Production hosts are never written into the repository. Owners export them in
# their own shell profile (LOXONE_PROD_HOST, HA_PROD_HOST; comma-separated for
# several) so this guard can recognise them.
set -uo pipefail
# shellcheck source=scripts/guard/_lib.sh
source "$(dirname "$0")/_lib.sh"

cmd="$(guard_field command)"
[ -z "$cmd" ] && exit 0

deny_if() {  # deny_if <extended regex> <reason>
    if printf '%s' "$cmd" | grep -Eiq -- "$1"; then
        guard_deny "$2"
    fi
}

# Push (AGENTS.md rule 10: no agent push at all). Match `git` however it is
# spelled or reached — behind a path (`/usr/local/bin/git push`), behind
# `command ` or `env `, behind a backslash, anywhere inside a compound command —
# and with the global options that point at another repository (`-C <dir>`,
# `--git-dir`, `--work-tree`, `-c key=value`) between it and `push`. WP-R §7.2:
# a full path is how an orchestrator pushed `main` in the integration repository
# in October 2026; the pattern this replaces only matched `git` after `;`, `&`,
# `|` or whitespace.
deny_if '(^|[^[:alnum:]_])(command[[:space:]]+|env[[:space:]]+|\\)?([[:alnum:]/._-]+/)?git(([[:space:]]+-C[[:space:]]+[^[:space:]]+)|([[:space:]]+--git-dir(=|[[:space:]]+)[^[:space:]]+)|([[:space:]]+--work-tree(=|[[:space:]]+)[^[:space:]]+)|([[:space:]]+-c[[:space:]]+[^[:space:]]+))*[[:space:]]+push([[:space:]]|$)' \
    "git push is human-only (AGENTS.md rule 10). Leave the branch ready and tell the user."
# The other policy WP-R §7.2 floats, for an orchestrator that may fast-forward
# the trunk and nothing else: allow exactly `git push origin main`, as the whole
# command — no force, no other ref, never part of a compound command — and deny
# every other push. It ships commented because AGENTS.md rule 10 forbids every
# agent push today; flipping it is a policy change, so AGENTS.md (a protected
# file the owner edits) and this guard move in the same commit.
# if printf '%s' "$cmd" | grep -Eiq '(^|[^[:alnum:]_])(command[[:space:]]+|env[[:space:]]+|\\)?([[:alnum:]/._-]+/)?git[[:space:]]+push'; then
#     printf '%s' "$cmd" | grep -Eq '^[[:space:]]*(([[:alnum:]/._-]+/)?git|command[[:space:]]+git|env[[:space:]]+git|\\git)[[:space:]]+push[[:space:]]+origin[[:space:]]+main[[:space:]]*$' \
#         || guard_deny "Only \`git push origin main\`, as the whole command, is allowed."
# fi
if printf '%s' "$cmd" | grep -Eiq '(^|[;&|[:space:]])git[[:space:]]+tag([[:space:]]|$)' &&
    ! printf '%s' "$cmd" | grep -Eiq 'git[[:space:]]+tag([[:space:]]+(-l|--list|-n)[^;&|]*)?[[:space:]]*($|[;&|])'; then
    guard_deny "Creating or moving tags is human-only (skill release prepares, a human tags)."
fi
deny_if '--no-verify|(^|[[:space:]])SKIP=|ALLOW_PROTECTED_EDIT|PRE_COMMIT_ALLOW_NO_CONFIG' \
    "Hook bypasses are not allowed for agents. Fix the failure instead."
deny_if 'git[[:space:]]+commit[^;&|]*([[:space:]]-s([[:space:]]|$)|--signoff|signed-off-by)' \
    "Agents never add Signed-off-by; the human signs the DCO."
deny_if 'git[[:space:]]+commit[^;&|]*(Co-Authored-By|Assisted-by|Co-authored-by|co-authored-by)' \
    "No AI attribution trailers in commits (project rule). Disclose AI help in the PR description instead."
deny_if '(^|[;&|[:space:]])gh[[:space:]]+(pr[[:space:]]+(create|merge|comment|review|close|reopen|edit|ready)|issue[[:space:]]+(create|comment|close|reopen|edit|transfer)|release|repo[[:space:]]+(create|delete|edit|rename|fork)|gist[[:space:]]+create)' \
    "Opening, commenting on or closing issues and PRs, and releases, are human-only (AI policy)."
deny_if '(^|[;&|[:space:]])gh[[:space:]]+api([[:space:]]|$).*(-X|--method)[[:space:]]*(POST|PATCH|PUT|DELETE)' \
    "Write calls to the GitHub API are human-only."
deny_if '(twine|flit)[[:space:]]+upload|(uv|poetry|hatch|pdm)[[:space:]]+publish' \
    "Publishing packages is human-only (trusted publishing from CI)."

# Production hosts from the owner's environment.
for var in LOXONE_PROD_HOST HA_PROD_HOST; do
    hosts="${!var:-}"
    [ -z "$hosts" ] && continue
    IFS=',' read -r -a list <<<"$hosts"
    for host in "${list[@]}"; do
        host="$(printf '%s' "$host" | tr -d '[:space:]')"
        [ -z "$host" ] && continue
        if printf '%s' "$cmd" | grep -Fqi -- "$host"; then
            guard_deny "This command targets a production host (\$$var). Agents never contact it; draft a LIVE-CHECKS.md entry for the owner."
        fi
    done
done

# Miniserver command and token endpoints, sent with a network client, are
# allowed only against the local fake. (grep/rg over the source stays allowed.)
if printf '%s' "$cmd" | grep -Eiq '(^|[;&|[:space:]])(curl|wget|http|https|xh|websocat|wscat|nc|ncat|socat)([[:space:]]|$)' &&
    printf '%s' "$cmd" | grep -Eiq '(j?dev)/(sps/(io|ios|checkuservisupwd)|sys/(getjwt|gettoken|refreshjwt|killtoken|keyexchange|enc|fenc))'; then
    hosts="$(printf '%s' "$cmd" | grep -Eio '(https?|wss?)://[^/:[:space:]"'\'']+' | sed -E 's#^[a-z]+://##I' | sort -u)"
    for host in $hosts; do
        case "$host" in
            localhost | 127.0.0.1 | '[::1]' | ::1) ;;
            *) guard_deny "Miniserver command or token endpoint aimed at $host. Use the fake Miniserver on localhost; real hardware is the owner's call (skill live-check)." ;;
        esac
    done
    if [ -z "$hosts" ]; then
        guard_deny "Miniserver command or token endpoint without a visible loopback host. Use the fake Miniserver on localhost."
    fi
fi

# Clean-room block (WP-R 3): off unless a run asks for it. R.3 implementers work
# with CLEAN_ROOM=1 so the reference implementation is not readable from
# the shell; R.2 spec runs leave it unset. Paths that do not exist simply never
# match, so the same block is right in both repositories. It sits last, before
# the exit, so every rule above it still wins.
if [ "${CLEAN_ROOM:-0}" = "1" ]; then
    TAINTED='(~/github/PyLoxone|\$HOME/github/PyLoxone|/Users/[^/[:space:]]+/github/PyLoxone|~/github/wt/[^ &;|]*PyLoxone|[[:space:]:;"]legacy/|pyloxone_api|pyloxone-gaps\.md|upstream-proposal\.md|HANDOFF\.md)'
    if printf '%s' "$cmd" | grep -Eiq "^[^|;&]*(grep|rg|ag|cat|head|tail|less|more|bat|sed|awk|open|code)[^|;&]*${TAINTED}"; then
        guard_deny "Clean-room run: the reference implementation is not readable (WP-R section 3). Read docs/spec/ instead; if the spec is missing, report BLOCKED."
    fi
    if printf '%s' "$cmd" | grep -Eiq "(git[[:space:]]+(show|log[[:space:]]+-p|blame|grep|cat-file)[^|;&]*${TAINTED})|git[[:space:]]+show[[:space:]]+[0-9a-f]{7,40}"; then
        guard_deny "Clean-room run: no git history view of the reference or of the imported history (WP-R section 3)."
    fi
    if printf '%s' "$cmd" | grep -Eiq "(ls-tree[[:space:]]+-[a-z]*r|find[[:space:]]+[^|;&]*-name|(uv|python)[^|;&]*(pip|import)[[:space:]]+[^|;&]*pyloxone)"; then
        guard_deny "Clean-room run: no listing of the reference tree and no import of an installed pyloxone package (WP-R section 3)."
    fi
fi

exit 0
