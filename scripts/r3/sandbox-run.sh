#!/usr/bin/env bash
# WP-G.1: render scripts/r3/sandbox.sb for one lane and run the command under it.
#
# Seatbelt profiles are static text — no environment expansion — so this
# wrapper substitutes the concrete roots into the template and execs
# `sandbox-exec -f <rendered> <command…>`. The rendered profile goes to a
# private file under $TMPDIR (mode 600) and is removed with the process.
#
# Usage: scripts/r3/sandbox-run.sh <lane> -- <command> [args…]
#   R3_SHARED           the shared checkout (default ~/github/aioloxone)
#   AILOXONE_REFERENCE_REPOSITORY
#                       the reference checkout the lane must not read
#                       (default $HOME/github/PyLoxone — the same default the
#                       provenance gate uses)
#   R3_SCRATCH_WORKTREES
#                       the scratch-worktree root (default $HOME/github/wt)
#   R3_CLAUDE_JSON      the user-level Claude/MCP config (default ~/.claude.json)
set -uo pipefail

for _gp in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX GIT_COMMON_DIR \
    GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE GIT_SPARSE_CHECKOUT; do
    unset "$_gp"
done
unset _gp

LANE="${1:-}"
[ -n "$LANE" ] || { echo "sandbox-run: usage: sandbox-run.sh <lane> -- <command> [args…]" >&2; exit 2; }
shift
[ "${1:-}" = "--" ] || { echo "sandbox-run: expected '--' before the command" >&2; exit 2; }
shift
[ "$#" -gt 0 ] || { echo "sandbox-run: no command to sandbox" >&2; exit 2; }

command -v sandbox-exec >/dev/null 2>&1 || { echo "sandbox-run: sandbox-exec is missing — this is the macOS Seatbelt wrapper; on another platform refuse the lane (finding G-7: the regex guard alone is not the answer)" >&2; exit 2; }

SHARED="${R3_SHARED:-$HOME/github/aioloxone}"
[ -d "$SHARED" ] || { echo "sandbox-run: no shared checkout at ${SHARED} (set R3_SHARED)" >&2; exit 2; }
SHARED="$(cd "$SHARED" && pwd -P)"
# WP-H.2: the lane is a separate repository under the lanes root, not a
# worktree of $SHARED. Its parent directory is no longer $SHARED/.wt, so the
# A-14 false positive (the .wt deny covering the lane's own parent metadata)
# goes away with the layout.
LANES_ROOT="${R3_LANES:-$HOME/r3-lanes}"
LANE_DIR="${R3_LANE_DIR:-$LANES_ROOT/$LANE}"
[ -d "$LANE_DIR" ] || { echo "sandbox-run: no lane repository at $LANE_DIR" >&2; exit 2; }
LANE_DIR="$(cd "$LANE_DIR" && pwd -P)"
REF="${AILOXONE_REFERENCE_REPOSITORY:-$HOME/github/PyLoxone}"
WT="${R3_SCRATCH_WORKTREES:-$HOME/github/wt}"
CLAUDE_JSON="${R3_CLAUDE_JSON:-$HOME/.claude.json}"
# owner patch 20 (WP-H.2): the rendered profile denies this whole root to the
# lane — the shared checkout, the reference, the integration and every other
# tree under it. The lane needs none of it; its own repository is allowed.
DENY_ROOT="${R3_DENY_ROOT:-$HOME/github}"
# the lanes root: the profile may deny sibling lanes while allowing @R3_LANE@
LANES_RENDER="${R3_LANES_RENDER:-$LANES_ROOT}"
# WP-H.4 (finding A-14): Seatbelt matches LITERAL path prefixes, and @R3_LANE@ is
# rendered from a `pwd -P` resolution above. Render the deny roots through the same
# resolution: a /var vs /private/var (or symlinked) spelling of the lanes root or
# the deny root would silently un-deny exactly the trees those rules exist to
# close — measured: with the raw spelling, cat of a sibling lane passed the profile.
# An unknown path stays as spelled (there is nothing to resolve yet).
for _r3_root_name in DENY_ROOT LANES_RENDER; do
    _r3_root="${!_r3_root_name}"
    if [ -d "$_r3_root" ]; then
        printf -v "$_r3_root_name" '%s' "$(cd "$_r3_root" && pwd -P)"
    fi
done
unset _r3_root_name _r3_root

TEMPLATE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)/sandbox.sb"
[ -r "$TEMPLATE" ] || { echo "sandbox-run: missing template $TEMPLATE" >&2; exit 2; }

PROFILE="$(mktemp "${TMPDIR:-/tmp}/r3-sandbox-$LANE.XXXXXX")"
trap 'rm -f "$PROFILE"' EXIT
sed -e "s|@R3_SHARED@|$SHARED|g" \
    -e "s|@R3_LANE@|$LANE_DIR|g" \
    -e "s|@R3_REF@|$REF|g" \
    -e "s|@R3_WT@|$WT|g" \
    -e "s|@R3_CLAUDE_JSON@|$CLAUDE_JSON|g" \
    -e "s|@R3_DENY_ROOT@|$DENY_ROOT|g" \
    -e "s|@R3_LANES@|$LANES_RENDER|g" \
    "$TEMPLATE" >"$PROFILE" || { echo "sandbox-run: render failed" >&2; exit 2; }
chmod 600 "$PROFILE"

exec sandbox-exec -f "$PROFILE" "$@"
