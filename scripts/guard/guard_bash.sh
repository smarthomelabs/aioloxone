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

# Push and tag (AGENTS.md rule 10: no agent push at all; the release skill
# prepares and a human tags). One parser judges both: the `publish` mode of
# _policy.py splits the command into segments, recognises every spelling of
# `git` (a full path, `command `, `env `, an escaped `git`, a VAR=value
# prefix) and skips any run of git global options before the subcommand -
# `-C <dir>`, `-c key=value`, `--git-dir[=]...`, `--work-tree[=]...`,
# `--namespace[=]...`, `--no-pager`, `-P`, `-p`, `--paginate`,
# `--no-replace-objects`, `--literal-pathspecs`, `--bare` and friends - so
# `git --no-pager push origin main` and `git -C . tag v1` are caught exactly
# like a plain `git push` (finding J-8, the I-15 spellings: the old push regex
# enumerated four options and the tag rule wanted `tag` immediately after
# `git`). Listing tags stays allowed: `git tag`, `git tag -l`, `--list`, `-n`,
# patterns after them included.
#
# The other policy WP-R section 7.2 floats - allow exactly `git push origin
# main`, as the whole command: no force, no other ref, never part of a
# compound command - and deny every other push - stays unshipped, because
# AGENTS.md rule 10 forbids every agent push today. Flipping it is a policy
# change, so AGENTS.md (a protected file the owner edits) and this guard move
# in the same commit; when it ships, `publish` in _policy.py is where the
# exception lives and the case script checks the flip.
GUARD_COMMAND="$cmd" guard_policy publish || exit $?

# The names of the escapes an agent must never reach: the pre-commit skips, the
# owner-only edit switch (protected-paths.txt) and the DCO signature switch
# (check_commit_msg.sh). Both owner switches are ordinary environment variables
# the owner exports or prefixes in their own shell, like LOXONE_PROD_HOST; denying
# the *name* here is what makes them human acts (AGENTS.md rules 11 and 12).
#
# WP-G.3 (finding G-6) widens this in three ways, because the reviewer reached each of
# them past the literal name: `PREK_SKIP` is prek 0.5.9's own spelling of the skip,
# `GUARD_TOKEN_BUDGET` switches the policy's fail-closed deadline (a guard that runs
# out of time and reports nothing lets the call through, WP-G.2 finding G-5), and the
# owner switches are matched on a *part* of the name and after quote removal, so
# `A=ALLOW_PROTECTED; export ${A}_EDIT=1` and `ALLOW_PROTECTED""_EDIT=1` are refused
# too. A case script still spells the name in parts, so it can run and test this.
OWNER_SWITCHES='ALLOW_PROTECTED|HUMAN_DCO|PREK_SKIP|PRE_COMMIT_ALLOW_NO_CONFIG|GUARD_TOKEN_BUDGET'
deny_if "--no-verify|(^|[[:space:]])SKIP=|${OWNER_SWITCHES}" \
    "Hook bypasses are not allowed for agents. Fix the failure instead."
if printf '%s' "$cmd" | tr -d "\"'" | grep -Eiq -- "${OWNER_SWITCHES}"; then
    guard_deny "Hook bypasses are not allowed for agents, not even spelled around a quote or built in \${…}."
fi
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

# Clean-room block (WP-R 3, segment-aware since WP-F.2, armed by the policy since
# WP-G.2). R.3 implementers work with CLEAN_ROOM=1 so the reference implementation is
# not readable from the shell; R.2 spec runs leave it unset. The mode now decides
# whether it applies: `clean_room_armed()` treats CLEAN_ROOM=1 *or* a `.r3-forbidden`
# marker in the session's checkout as arming, so a lane that lost the environment
# variable is still held to the rules its dispatch asked for (finding G-3). The rules
# live in _policy.py, which splits the command into segments (`;`, `&&`, `||`, `|`,
# newlines, `$( )`, backticks), tracks `cd` inside it and resolves every path token,
# so a reader after `&&` or a relative path is judged where it lands. Every rule above
# it still wins; `|| exit $?` passes its own verdict on, because the helper returns
# rather than exits and a later rule may still have to be asked.
GUARD_COMMAND="$cmd" guard_policy clean-room || exit $?

# Owner-only writes (WP-F.2, finding L-14): the same list check_protected.sh applies
# to the staged tree, applied to the command line — `sed -i .gitleaks.toml`,
# `> scripts/guard/guard_bash.sh`, `git apply` of a patch whose headers name a guard,
# `git checkout main -- opencode.json`. The rules live in _policy.py (mode `writes`),
# segment by segment, with `cd` tracking, so a write after `&&` is judged where it
# lands. Not gated on CLEAN_ROOM, and it has to stay reachable when the switch *is*
# set: R.3 runs with it on, and `|| exit $?` is what keeps the clean-room rule above
# from ending the hook before this one is asked (review finding 1).
GUARD_COMMAND="$cmd" guard_policy writes || exit $?

exit 0
