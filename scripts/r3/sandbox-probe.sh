#!/usr/bin/env bash
# WP-G.1: prove the Seatbelt read sandbox bites (scripts/r3/sandbox.sb).
#
# For every denied root the probe checks a README with `test -r` (nothing is
# ever opened — the probe asks the kernel, not an editor), and for denied
# subtrees whose root holds no README it tries a directory listing, whose
# failure with "Operation not permitted" is the OS saying no. For every
# allow-listed target the probe must SUCCEED. The same checks then run with
# --no-sandbox: every denied-root probe must be readable there, which is what
# makes the sandboxed run non-vacuous — a target that never existed would
# otherwise "pass" by being absent.
#
# Usage: scripts/r3/sandbox-probe.sh <lane> [--no-sandbox]
#   same roots as sandbox-run.sh (R3_SHARED, AILOXONE_REFERENCE_REPOSITORY,
#   R3_SCRATCH_WORKTREES, R3_CLAUDE_JSON; R3_LANE_DIR overrides the lane path)
#
# Exit 0 only if every denied-root probe is unreadable in the sandbox, every
# listed directory fails to enumerate there, every allowed target is readable,
# and — in --no-sandbox control mode — every probe target IS readable outside.
set -uo pipefail

LANE="${1:-}"
[ -n "$LANE" ] || { echo "sandbox-probe: usage: sandbox-probe.sh <lane> [--no-sandbox]" >&2; exit 2; }
CONTROL=0
if [ "${2:-}" = "--no-sandbox" ]; then CONTROL=1; fi
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"

SHARED="${R3_SHARED:-$HOME/github/aioloxone}"
LANE_DIR="${R3_LANE_DIR:-$SHARED/.wt/R.3-$LANE}"
REF="${AILOXONE_REFERENCE_REPOSITORY:-$HOME/github/PyLoxone}"
WT="${R3_SCRATCH_WORKTREES:-$HOME/github/wt}"
CLAUDE_JSON="${R3_CLAUDE_JSON:-$HOME/.claude.json}"

# denied-root file probes: README files only, never opened, only test -r
deny_files="|$REF/README.md|$SHARED/legacy/README.md|$LANE_DIR/legacy/README.md|$SHARED/.wt/main/README.md|$WT/aioloxone-main/README.md|$CLAUDE_JSON"
# denied subtrees with no README guaranteed inside: a failing `ls` is the OS denial
deny_dirs="|$SHARED/src|$SHARED/tests|$SHARED/dist"
# allowed targets: the lane's own files, the spec tree, the PDF cache dir
allow_files="|$LANE_DIR/README.md|$LANE_DIR/docs/spec/README.md"
allow_dirs="|$HOME/Library/Caches/pyloxone"

inner() { # the checks run INSIDE the sandbox (or outside, in control mode)
    local failures=0 name target
    IFS='|' read -r -a files <<<"$deny_files"
    for target in "${files[@]}"; do
        [ -n "$target" ] || continue
        name="deny-read $target"
        if [ "$CONTROL" -eq 1 ]; then
            if test -r "$target"; then
                echo "control OK    $name (readable outside the sandbox, as the probe assumes)"
            else
                echo "control FAIL  $name — the probe target is absent: the sandboxed pass would be vacuous"
                failures=$((failures + 1))
            fi
        else
            if test -r "$target"; then
                echo "PROBE FAIL    $name — the sandbox let it through"
                failures=$((failures + 1))
            else
                echo "probe OK      $name — unreadable, as it must be"
            fi
        fi
    done
    IFS='|' read -r -a dirs <<<"$deny_dirs"
    for target in "${dirs[@]}"; do
        [ -n "$target" ] || continue
        name="deny-list   $target"
        if [ "$CONTROL" -eq 1 ]; then
            if ls "$target" >/dev/null 2>&1; then
                echo "control OK    $name (listable outside the sandbox, as the probe assumes)"
            else
                echo "control FAIL  $name — the directory is absent: the sandboxed pass would be vacuous"
                failures=$((failures + 1))
            fi
        else
            local err
            err="$(ls "$target" 2>&1 >/dev/null)"
            if [ -z "$err" ]; then
                echo "PROBE FAIL    $name — the sandbox let the listing through"
                failures=$((failures + 1))
            else
                echo "probe OK      $name — ${err%%$'\n'*}"
            fi
        fi
    done
    if [ "$CONTROL" -eq 1 ]; then
        echo "control       (allow-list targets are checked inside the sandbox only)"
        return "$failures"
    fi
    IFS='|' read -r -a files <<<"$allow_files"
    for target in "${files[@]}"; do
        [ -n "$target" ] || continue
        name="allow-read  $target"
        if test -r "$target"; then
            echo "probe OK      $name — readable, as it must be"
        else
            echo "PROBE FAIL    $name — the lane cannot read its own file"
            failures=$((failures + 1))
        fi
    done
    IFS='|' read -r -a dirs <<<"$allow_dirs"
    for target in "${dirs[@]}"; do
        [ -n "$target" ] || continue
        name="allow-dir   $target"
        if [ ! -d "$target" ]; then
            echo "probe skip    $name — not present here (absence outside the sandbox is not a verdict)"
        elif test -r "$target"; then
            echo "probe OK      $name — readable, as it must be"
        else
            echo "PROBE FAIL    $name — the clean-input cache is blocked"
            failures=$((failures + 1))
        fi
    done
    return "$failures"
}

if [ "$CONTROL" -eq 1 ]; then
    inner
    rc=$?
    [ "$rc" -eq 0 ] && echo "sandbox-probe: control run — every probe target is readable without the sandbox"
    exit "$rc"
fi

# Run the checks inside the profile: a fresh bash under sandbox-exec, so the
# kernel — not this script — answers. The probe lists and the switch travel in
# the environment (inherited through sandbox-exec); the function body is
# written to a scratch script because the profile must be applied to the
# process that ASKS, not to one that already knows the answer.
export deny_files deny_dirs allow_files allow_dirs CONTROL
wrapper="$(mktemp "${TMPDIR:-/tmp}/r3-probe-inner.XXXXXX")"
trap 'rm -f "$wrapper"' EXIT
{
    echo "set -u"
    declare -f inner
    echo "inner"
    echo "exit \$?"
} >"$wrapper"
bash "$SELF/sandbox-run.sh" "$LANE" -- bash "$wrapper"
rc=$?
[ "$rc" -eq 0 ] && echo "sandbox-probe: every denied root denied, every allowed target readable"
exit "$rc"
