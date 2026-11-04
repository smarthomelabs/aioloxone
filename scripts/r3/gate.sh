#!/usr/bin/env bash
# WP-G.1: the blocking provenance gate for one R.3 lane, run OUTSIDE the sandbox.
#
# A lane host runs behind scripts/r3/sandbox.sb, which denies the reference
# checkout — that is the point of the sandbox (finding G-7) — so the lane
# cannot read what the blocking gate must scan against. The orchestrator runs
# this script when the lane reports done (dispatch.sh --gate <lane>); the lane
# still runs the same gate inside its session for its own loop, and the verdict
# that binds is the one printed here, from outside (finding G-4: the gate is
# the orchestrator's read, not a hand-off the lane must receive).
#
# WP-G.4's gate contract (merged): blocking mode requires --prerewrite, and the
# rev must equal the pin committed as docs/provenance/prerewrite-rev (read from
# HEAD, not the working tree) or the dispatch rev exported as R3_PREREWRITE.
# This script passes the HEAD pin; the dispatch start line exports the same
# value into the lane.
#
# Usage: scripts/r3/gate.sh <lane>
#   R3_SHARED   the shared checkout (default ~/github/aioloxone)
set -uo pipefail

for _gp in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX GIT_COMMON_DIR \
    GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE GIT_SPARSE_CHECKOUT; do
    unset "$_gp"
done
unset _gp

SHARED="${R3_SHARED:-$HOME/github/aioloxone}"
[ -d "$SHARED" ] || { echo "gate: no shared checkout at ${SHARED} (set R3_SHARED)" >&2; exit 2; }
LANE="${1:-}"
[ -n "$LANE" ] || { echo "gate: usage: gate.sh <lane>" >&2; exit 2; }
LANE_DIR="$SHARED/.wt/R.3-$LANE"
[ -d "$LANE_DIR" ] || { echo "gate: no lane worktree at $LANE_DIR" >&2; exit 2; }
[ -r "$LANE_DIR/.r3-targets" ] || { echo "gate: $LANE_DIR/.r3-targets is missing — dispatch writes it" >&2; exit 2; }

cd "$LANE_DIR" || exit 2
pin="$(git show HEAD:docs/provenance/prerewrite-rev 2>/dev/null | tr -d '[:space:]')"
prerewrite="${R3_PREREWRITE:-$pin}"
if [ -z "$prerewrite" ]; then
    echo "gate: no pre-rewrite rev: docs/provenance/prerewrite-rev is absent from HEAD and R3_PREREWRITE is unset" >&2
    exit 2
fi
echo "gate: lane $LANE, targets .r3-targets, --prerewrite $prerewrite (run outside the sandbox; the reference is readable here)"
uv run --no-sync scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets --prerewrite "$prerewrite"
rc=$?
if [ "$rc" -ne 0 ]; then
    echo "gate: lane $LANE FAILED the blocking gate (exit ${rc}) — the report is not done" >&2
fi
exit "$rc"
