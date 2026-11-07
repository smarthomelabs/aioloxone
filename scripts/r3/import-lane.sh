#!/usr/bin/env bash
# WP-H.2: import a finished lane repository back into aioloxone as patches.
#
# This is the ORCHESTRATOR's script (docs/rework/prompts/
# WP-H.2-clean-room-lane-repository.md, design item 4): it takes the lane's
# commits AFTER its base with `git format-patch`, and applies them onto a
# branch `wp/R.3-<lane>` of aioloxone created off the base sha recorded in the
# lane's LANE.json — refusing any patch that touches a path outside the
# lane's row or the owner-only list (CHANGELOG.md, LIVE-CHECKS.md and the
# lane's own report file, which the runbook tells the lane to write).
#
# The import never copies the lane's `.git` — the exchange is the patch text,
# and the lane's repository object store stays where it is (and dies with
# close-lane.sh). The patches are applied in a throw-away worktree under the
# orchestrator's managed `.wt/` area so the shared checkout's working tree is
# never switched; the worktree is removed before this script exits, trap or
# no trap (finding G-14: leftover smoke worktrees are what dispatch refuses
# on). The branch is left for the owner to review and merge; nothing is
# pushed and nothing is merged here.
#
# What must match is what the lane worked on: after the series, every
# touched path on the branch equals the lane's tip blob. The lane's own tree
# can never equal the orchestrator's — it holds stubs and no derived bodies
# — so content equality is per path, computed from hashes that need no
# shared objects: `import-lane: every touched path matches` means the branch
# holds exactly what the lane's reviewers read, commit boundaries included.
#
# Usage:
#   scripts/r3/import-lane.sh <lane>              # import into wp/R.3-<lane>
#   scripts/r3/import-lane.sh --dry-run <lane>    # validate every patch, write nothing
#
# Configuration:
#   R3_SHARED   the orchestrator's checkout (default ~/github/aioloxone)
#   R3_LANES    the lanes root (default ~/r3-lanes)
#   R3_LANE_DIR the lane repository, when it is not $R3_LANES/<lane>
set -uo pipefail

for _il_gp in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX GIT_COMMON_DIR \
    GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE GIT_SPARSE_CHECKOUT; do
    unset "$_il_gp"
done
unset _il_gp

usage() {
    sed -n '2,/^set -uo pipefail$/p' "${BASH_SOURCE[0]}" |
        sed -e 's/^# \{0,1\}//' -e '$d'
}

DRY=0
LANE=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --dry-run) DRY=1 ;;
        -h | --help)
            usage
            exit 0
            ;;
        -*)
            echo "import-lane: unknown option: $1 (try --help)" >&2
            exit 2
            ;;
        *)
            [ -z "$LANE" ] || { echo "import-lane: one lane per run, got '$LANE' and '$1'" >&2; exit 2; }
            LANE="$1"
            ;;
    esac
    shift
done
[ -n "$LANE" ] || { echo "import-lane: usage: import-lane.sh [--dry-run] <lane>" >&2; exit 2; }

SHARED="${R3_SHARED:-$HOME/github/aioloxone}"
[ -d "$SHARED" ] || { echo "import-lane: no orchestrator checkout at ${SHARED} (set R3_SHARED)" >&2; exit 2; }
SHARED="$(cd "$SHARED" && pwd -P)"
LANES_ROOT="${R3_LANES:-$HOME/r3-lanes}"
LANE_DIR="${R3_LANE_DIR:-$LANES_ROOT/$LANE}"
[ -d "$LANE_DIR" ] || { echo "import-lane: no lane repository at $LANE_DIR (set R3_LANE_DIR or R3_LANES)" >&2; exit 2; }
LANE_DIR="$(cd "$LANE_DIR" && pwd -P)"
[ -r "$LANE_DIR/LANE.json" ] || { echo "import-lane: $LANE_DIR/LANE.json is missing — this is not a build-lane-repo lane" >&2; exit 2; }
BRANCH="wp/R.3-$LANE"

say() { echo "import-lane: $*"; }
fail() {
    echo "import-lane: REFUSED: $*" >&2
    exit 2
}

hash_stdin() { # read bytes on stdin, print the sha256
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum | cut -d' ' -f1
    else
        shasum -a 256 | cut -d' ' -f1
    fi
}

# blob_hash <repo> <rev> <path> — the sha256 of one blob, or ABSENT when the
# rev has no such path (existence checked first: an empty pipe is a hash too)
blob_hash() { # repo rev path
    local repo="$1" rev="$2" path="$3"
    git -C "$repo" cat-file -e "$rev:$path" 2>/dev/null || { echo ABSENT; return; }
    git -C "$repo" show "$rev:$path" 2>/dev/null | hash_stdin
}

git_shared() { git -C "$SHARED" "$@"; }
git_lane() { git -C "$LANE_DIR" "$@"; }

# --- lane facts from LANE.json (the build's record, mode 444) --------------------
lane_field() { # key
    python3 -c '
import json, sys
key = sys.argv[1]
value = json.load(open(sys.argv[2]))
for part in key.split("."):
    value = value[part]
if isinstance(value, list):
    print("\n".join(value))
else:
    print(value)
' "$1" "$LANE_DIR/LANE.json"
}
BASE_SHA="$(lane_field base_sha)" || fail "LANE.json is not readable JSON (it is mode 444 for a reason — was it rewritten?)"
[ -n "$(git_shared rev-parse --verify --quiet "${BASE_SHA}^{commit}")" ] ||
    fail "the base sha $BASE_SHA recorded in LANE.json is not a commit in $SHARED — this lane is not buildable against this orchestrator tree"
targets_list="${TMPDIR:-/tmp}/import-targets-$LANE.txt"
lane_field targets >"$targets_list"
owner_only_list="${TMPDIR:-/tmp}/import-owner-only-$LANE.txt"
lane_field owner_only_import_allow >"$owner_only_list"
[ -s "$targets_list" ] || fail "LANE.json lists no targets for $LANE — the import would refuse everything anyway"

if git_shared rev-parse --verify --quiet "$BRANCH" >/dev/null; then
    fail "'$BRANCH' already exists in $SHARED — the lane is imported or in review; delete it (owner) before re-importing"
fi

# --- the patch series ----------------------------------------------------------------
patches_dir="${TMPDIR:-/tmp}/import-patches-$LANE.$$"
rm -rf "$patches_dir"
mkdir -p "$patches_dir"
# the lane's base is the root commit of its own repository; everything after
# it imports (the lane could have amended nothing before it — LANE.json
# records it, the repository starts at it)
base_rev="$(git_lane rev-list --max-parents=0 HEAD 2>/dev/null | head -n1)"
[ -n "$base_rev" ] || fail "cannot find the lane's root commit in $LANE_DIR"
if ! git_lane format-patch "${base_rev}..HEAD" --stdout >"$patches_dir/series.patch"; then
    rm -rf "$patches_dir"
    fail "git format-patch over the lane's commits failed"
fi
[ -s "$patches_dir/series.patch" ] || { rm -rf "$patches_dir"; fail "the lane holds no commits after its base — nothing to import"; }

# Refuse any patch touching a path outside the lane's row or the owner-only
# list. Paths are read from the patch text itself (diff --git / --- / +++ /
# rename lines): the lane's commit message is untrusted prose, the diff
# headers are what git am will write.
touched_list="${TMPDIR:-/tmp}/import-touched-$LANE.txt"
awk '
    /^diff --git a\// { p = $0; sub(/^diff --git a\/[^ ]+ b\//, "", p); print p; next }
    /^--- a\//        { p = $0; sub(/^--- a\//, "", p); print p; next }
    /^\+\+\+ b\//     { p = $0; sub(/^\+\+\+ b\//, "", p); print p; next }
    /^rename to /     { p = $0; sub(/^rename to /, "", p); print p; next }
' "$patches_dir/series.patch" | grep -v '^/dev/null$' | sort -u >"$touched_list"

allowed_list="${TMPDIR:-/tmp}/import-allowed-$LANE.txt"
: >"$allowed_list"
while IFS= read -r path; do
    [ -n "$path" ] || continue
    ok=0
    while IFS= read -r t; do
        [ -n "$t" ] || continue
        case "$path" in
            "$t" | "$t"/*) ok=1; break ;;
        esac
    done <"$targets_list"
    if [ "$ok" -eq 0 ]; then
        while IFS= read -r t; do
            [ -n "$t" ] || continue
            case "$t" in
                */) case "$path" in "$t"*) ok=1; break ;; esac ;;
                *) [ "$path" = "$t" ] && { ok=1; break; } ;;
            esac
        done <"$owner_only_list"
    fi
    [ "$ok" -eq 1 ] || printf '%s\n' "$path" >>"$allowed_list"
done <"$touched_list"
if [ -s "$allowed_list" ]; then
    sed 's/^/  /' "$allowed_list" >&2
    rm -rf "$patches_dir"
    fail "the lane touched paths outside its row and the owner-only list (above) — files outside the row are BLOCKED, not taken (RUN-R.3 lane table)"
fi

commits="$(git_lane rev-list --count "${base_rev}..HEAD")"
say "lane '$LANE' at $LANE_DIR: $commits commit(s), $(wc -l <"$touched_list" | tr -d ' ') path(s), onto $BRANCH from $BASE_SHA"

if [ "$DRY" -eq 1 ]; then
    say "dry-run: every patch passed the path filter; nothing was applied and no branch was created"
    rm -rf "$patches_dir"
    exit 0
fi

# --- apply onto the branch, in a throw-away worktree under .wt/ --------------------
IMPORT_DIR="$SHARED/.wt/import-R.3-$LANE"
git_shared rev-parse --verify --quiet "$BASE_SHA" >/dev/null || fail "base sha $BASE_SHA is not usable"
[ ! -e "$IMPORT_DIR" ] || fail "$IMPORT_DIR exists — remove it after a failed import (owner checklist)"
cleanup() {
    git -C "$IMPORT_DIR" am --abort >/dev/null 2>&1 || true
    git_shared worktree remove --force "$IMPORT_DIR" >/dev/null 2>&1 || true
    git_shared worktree prune >/dev/null 2>&1 || true
    rm -rf "$patches_dir"
}
trap cleanup EXIT
git_shared worktree add --detach "$IMPORT_DIR" "$BASE_SHA" >/dev/null || fail "cannot create the import worktree at $IMPORT_DIR"

# Preamble commit: bring every touched path to the LANE's base state before
# its commits are applied. The lane's patches carry stub context; the
# orchestrator's base carries the derived body — so the row's derived paths
# are removed or stubbed here first, exactly the tree the lane started from.
# This commit is also what a reviewer reads as the removal: it precedes the
# lane's work (RUN-R.3's "removal commit precedes any new code", now
# import-side because the lane never had the bodies).
preamble=0
while IFS= read -r path; do
    [ -n "$path" ] || continue
    lane_hash="$(blob_hash "$LANE_DIR" "$base_rev" "$path")"
    orch_hash="$(blob_hash "$SHARED" "$BASE_SHA" "$path")"
    [ "$lane_hash" = "$orch_hash" ] && continue
    if [ "$lane_hash" = "ABSENT" ]; then
        (cd "$IMPORT_DIR" && git rm --quiet --ignore-unmatch -- "$path") >/dev/null 2>&1 || true
    else
        mkdir -p "$(dirname "$IMPORT_DIR/$path")"
        git_lane show "$base_rev:$path" >"$IMPORT_DIR/$path"
        (cd "$IMPORT_DIR" && git add -- "$path")
    fi
    preamble=1
done <"$touched_list"
if [ "$preamble" -eq 1 ]; then
    (cd "$IMPORT_DIR" && git commit -q --no-verify -m "refactor($LANE): lane base state — remove derived, restore stubs (WP-R R.3, WP-H.2 import)") ||
        { cleanup; fail "the preamble commit failed"; }
fi

# These are the orchestrator's commits outside every session, and the prek
# fast-tests hook cannot judge a mid-series tree (the same argument dispatch
# makes for the removal commit, WP-G.1). The trailer rule (AGENTS.md rule 11)
# is what hooks would have caught, so it is checked here, per message, before
# the branch is offered to review.
if ! (cd "$IMPORT_DIR" && git am --no-verify "$patches_dir/series.patch"); then
    cleanup
    fail "git am rejected the series (conflict or malformed patch) — nothing was kept; the lane must re-export from its base"
fi
msg_file="${TMPDIR:-/tmp}/import-msg-$LANE.txt"
if [ -x "$SHARED/scripts/guard/check_commit_msg.sh" ] || [ -r "$SHARED/scripts/guard/check_commit_msg.sh" ]; then
    n=0
    while [ "$n" -lt "$commits" ]; do
        git -C "$IMPORT_DIR" show -s --format=%B "HEAD~$n" >"$msg_file"
        bash "$SHARED/scripts/guard/check_commit_msg.sh" "$msg_file" ||
            { cleanup; fail "a lane commit message fails the trailer rule (AGENTS.md rule 11) — the lane must reword it"; }
        n=$(( n + 1 ))
    done
else
    say "note: $SHARED/scripts/guard/check_commit_msg.sh is absent — trailer rule not re-checked here (it binds at the owner's commit anyway)"
fi
# What must match is what the lane worked on: for every touched path, the
# branch tip blob equals the lane tip blob. (Whole-tree equality cannot hold
# by design: the lane tree has stubs and no derived bodies.)
mismatch=""
while IFS= read -r path; do
    [ -n "$path" ] || continue
    lane_tip_hash="$(blob_hash "$LANE_DIR" HEAD "$path")"
    branch_hash="$(blob_hash "$IMPORT_DIR" HEAD "$path")"
    [ "$lane_tip_hash" = "$branch_hash" ] || mismatch="${mismatch}${path} (lane $lane_tip_hash vs branch $branch_hash)
"
done <"$touched_list"
if [ -n "$mismatch" ]; then
    printf '  %s' "$mismatch" >&2
    cleanup
    fail "the imported branch differs from the lane tip on the paths above — refusing to hand a mutated tree to review"
fi
git_shared rev-parse HEAD >/dev/null
tip_commit="$(git -C "$IMPORT_DIR" rev-parse HEAD)"
(cd "$IMPORT_DIR" && git branch "$BRANCH" HEAD) >/dev/null || fail "cannot create $BRANCH"
say "imported: $BRANCH (tip $tip_commit) — every touched path matches the lane tip"
say "review and merge in $SHARED (never here); then scripts/r3/close-lane.sh $LANE"
