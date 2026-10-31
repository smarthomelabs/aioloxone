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

deny_if '(^|[;&|[:space:]])git[[:space:]]+push([[:space:]]|$)' \
    "git push is human-only. Leave the branch ready and tell the user."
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

exit 0
