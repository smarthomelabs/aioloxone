#!/usr/bin/env bash
# WP-H.2: delete a finished lane repository, after import and review.
#
# This is the ORCHESTRATOR's script (docs/rework/prompts/
# WP-H.2-clean-room-lane-repository.md, design item 5; RUN-R.3 §Cleanup).
# A lane repository holds the lane's in-progress code and nothing else — no
# derived bodies ever — but it is still a second tree the R.3 window must not
# leave lying around (finding A-17: every surviving scratch tree is a tree
# the next red team reads). close-lane.sh therefore:
#
#   1. refuses unless the directory really is a lane repository (LANE.json
#      readable, .git a real object store) and sits directly under $R3_LANES;
#   2. refuses while the lane holds work nothing imported: uncommitted
#      changes, or lane-tip commits whose patch-ids are missing from the
#      orchestrator's `wp/R.3-<lane>` branch (the import ran but the lane
#      worked on after it); `--force` overrides both, printing what it threw
#      away, for the explicit "owner reviewed and dropped it" case;
#   3. deletes the repository, and nothing else — it never touches the
#      orchestrator's branches (the owner merges or drops those) and never
#      touches a path outside $R3_LANES.
#
# Usage:
#   scripts/r3/close-lane.sh [--dry-run] [--force] <lane>
#
# Configuration:
#   R3_SHARED   the orchestrator's checkout (only to check the branch)
#               (default ~/github/aioloxone)
#   R3_LANES    the lanes root (default ~/r3-lanes)
#   R3_LANE_DIR the lane repository, when it is not $R3_LANES/<lane>
set -uo pipefail

for _cl_gp in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX GIT_COMMON_DIR \
    GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE GIT_SPARSE_CHECKOUT; do
    unset "$_cl_gp"
done
unset _cl_gp

usage() {
    sed -n '2,/^set -uo pipefail$/p' "${BASH_SOURCE[0]}" |
        sed -e 's/^# \{0,1\}//' -e '$d'
}

DRY=0
FORCE=0
LANE=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --dry-run) DRY=1 ;;
        --force) FORCE=1 ;;
        -h | --help)
            usage
            exit 0
            ;;
        -*)
            echo "close-lane: unknown option: $1 (try --help)" >&2
            exit 2
            ;;
        *)
            [ -z "$LANE" ] || { echo "close-lane: one lane per run, got '$LANE' and '$1'" >&2; exit 2; }
            LANE="$1"
            ;;
    esac
    shift
done
[ -n "$LANE" ] || { echo "close-lane: usage: close-lane.sh [--dry-run] [--force] <lane>" >&2; exit 2; }

SHARED="${R3_SHARED:-$HOME/github/aioloxone}"
LANES_ROOT="${R3_LANES:-$HOME/r3-lanes}"
LANE_DIR="${R3_LANE_DIR:-$LANES_ROOT/$LANE}"

say() { echo "close-lane: $*"; }
fail() {
    echo "close-lane: REFUSED: $*" >&2
    exit 2
}

hash_stdin() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum | cut -d' ' -f1
    else
        shasum -a 256 | cut -d' ' -f1
    fi
}

# blob_hash_of <repo> <rev> <path> — sha256 of one blob, or ABSENT
blob_hash_of() { # repo rev path
    local repo="$1" rev="$2" path="$3"
    git -C "$repo" cat-file -e "$rev:$path" 2>/dev/null || { echo ABSENT; return; }
    git -C "$repo" show "$rev:$path" 2>/dev/null | hash_stdin
}

[ -d "$LANE_DIR" ] || fail "no lane repository at $LANE_DIR (set R3_LANE_DIR or R3_LANES)"
LANE_DIR="$(cd "$LANE_DIR" && pwd -P)"
LANES_ROOT="$(cd "$LANES_ROOT" 2>/dev/null && pwd -P)" || fail "no lanes root at $LANES_ROOT"

# scope guard: $LANE_DIR must be a direct child of $R3_LANES — this script
# rm -rf's, and an rm -rf that can be pointed at a parent is a finding.
# (A case-glob cannot express this: bash `*` matches across `/`, so
# `$LANES_ROOT/*/` would accept any depth — compare the parent instead.)
if [ "$(dirname "$LANE_DIR")" != "$LANES_ROOT" ]; then
    fail "$LANE_DIR is not a direct child of the lanes root $LANES_ROOT — refusing to delete"
fi
[ -r "$LANE_DIR/LANE.json" ] || fail "$LANE_DIR/LANE.json is missing — this is not a build-lane-repo lane; remove such trees by hand, named in your report (A-17)"
[ -d "$LANE_DIR/.git" ] && [ ! -f "$LANE_DIR/.git" ] || fail "$LANE_DIR/.git is not a real object store — refusing to delete a tree this script does not recognise"

# uncommitted work
if [ -n "$(git -C "$LANE_DIR" status --porcelain)" ]; then
    if [ "$FORCE" -eq 1 ]; then
        say "warning: discarding uncommitted lane work (--force)"
    else
        fail "the lane has uncommitted changes — import what matters (scripts/r3/import-lane.sh $LANE) or pass --force after review"
    fi
fi

# commits the import did not carry
branch_ref="$(git -C "$SHARED" rev-parse --verify --quiet "wp/R.3-$LANE" 2>/dev/null || true)"
had_branch=0
if [ -z "$branch_ref" ]; then
    if [ "$FORCE" -eq 1 ]; then
        say "warning: wp/R.3-$LANE does not exist in $SHARED — closing an unimported lane (--force)"
    else
        fail "wp/R.3-$LANE is not in $SHARED — run scripts/r3/import-lane.sh $LANE (or pass --force when the owner dropped it)"
    fi
else
    had_branch=1
    # The import rewrites the trees (preamble + orchestrator base), so commit
    # equality across repositories is by CONTENT: every path the lane ever
    # touched must hold the lane tip's blob on the orchestrator's branch.
    # That catches "the lane kept working after the import" without shared
    # objects (the point of the lane separation is that there are none).
    lane_base="$(git -C "$LANE_DIR" rev-list --max-parents=0 HEAD | head -n1)"
    drift=""
    while IFS= read -r path; do
        [ -n "$path" ] || continue
        h_lane="$(blob_hash_of "$LANE_DIR" HEAD "$path")"
        h_branch="$(blob_hash_of "$SHARED" "wp/R.3-$LANE" "$path")"
        [ "$h_lane" = "$h_branch" ] || drift="${drift}  ${path} (lane ${h_lane} vs branch ${h_branch})"$'\n'
    done <<EOF_PATHS
$(git -C "$LANE_DIR" diff --name-only "${lane_base}..HEAD")
EOF_PATHS
    if [ -n "$drift" ]; then
        if [ "$FORCE" -eq 1 ]; then
            say "warning: discarding lane work no import carried (--force):"
            printf '%s' "$drift" >&2
        else
            printf '%s' "$drift" >&2
            fail "the lane tip differs from wp/R.3-$LANE on the paths above — import again, or pass --force after review"
        fi
    fi
fi

if [ "$DRY" -eq 1 ]; then
    if [ "$had_branch" -eq 1 ]; then
        say "dry-run: would remove $LANE_DIR (the branch wp/R.3-$LANE in $SHARED stays for the owner)"
    else
        say "dry-run: would remove $LANE_DIR (no wp/R.3-$LANE branch exists in $SHARED: nothing was imported for this lane)"
    fi
    exit 0
fi

rm -rf "$LANE_DIR"
say "removed $LANE_DIR"
if [ "$had_branch" -eq 1 ]; then
    say "wp/R.3-$LANE stays in $SHARED for the owner to merge or drop; the import worktree under .wt/ is already gone with the import"
else
    say "no wp/R.3-$LANE branch exists in $SHARED: this lane was never imported, and nothing of it survives beyond this removal"
fi
