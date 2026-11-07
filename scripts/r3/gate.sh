#!/usr/bin/env bash
# WP-H.3: the blocking provenance gate for one R.3 lane, run OUTSIDE the lane.
#
# This is the orchestrator's verdict — the one that binds when a lane reports
# done (RUN-R.3 §Cleanup). A lane host runs behind scripts/r3/sandbox.sb, which
# denies the reference the scan compares against (finding G-7), so the scan can
# only run out here; and since WP-H.3 nothing the lane controls is an input to
# it either. The red team rewrote a lane's scripts/provenance/run_gate.sh, its
# docs/provenance/prerewrite-rev and its target list from inside a real lane and
# `dispatch.sh --gate` printed `gate: pass` (findings A-6, A-7). Every input
# below has a named source, and not one of them is the lane:
#
#   gate script + scans   $GATE_DIR/scripts/provenance/* — the orchestrator's own
#                         `main` bytes, checked out into a throw-away worktree;
#                         the branch's copies are never executed, and the gate
#                         refuses unless the files it runs hash to main's blobs
#   pre-rewrite pin       git show $BASE:docs/provenance/prerewrite-rev — read
#                         from the ref, never from a working tree (the process
#                         being judged owns its working tree, review P1); it must
#                         resolve and be an ancestor of $BASE
#   lane row (targets)    git show $BASE:docs/rework/queue/RUN-R.3.md, expanded
#                         against the imported branch's tree and cross-checked
#                         against LANE.json — the manifest the orchestrator's
#                         build committed into the lane's base commit; a
#                         disagreement refuses. Never `.r3-targets`: a lane that
#                         deleted or rewrote that file chose what the gate
#                         scanned, which is exactly A-7
#   derived list          $lane_repo/.r3-forbidden, accepted only while its
#                         sha256 is the forbidden_sha256 in dispatch's own record
#                         ($R3_SHARED/.r3-lane-state/<lane>)
#   scanned content       the imported branch wp/R.3-<lane> (import-lane.sh),
#                         overlaid onto main in $GATE_DIR: the lane's work is
#                         what gets judged, the lane's tooling is not
#
# The judged set is (the row's derived paths) ∪ (every src/ or tests/ path the
# branch changed), and a branch that changed something outside its row is
# refused rather than scanned quietly. A lane can therefore neither shrink the
# set (A-7) nor widen it.
#
# What it does, in order: refuses on a missing or contradictory input (exit 2,
# nothing written), builds `$R3_SHARED/.wt/gate-<lane>` detached at `$BASE`,
# lands the branch's version of every judged path in it, checks the tree differs
# from main in those paths and nowhere else, runs `scripts/provenance/run_gate.sh
# --blocking` there, and removes the worktree on the way out (trap, so a crash
# leaves no registered tree behind — finding G-14).
#
# Usage:
#   scripts/r3/gate.sh <lane>            # the binding blocking run
#   scripts/r3/gate.sh --dry-run <lane>  # print every input and the command
#
# Configuration:
#   R3_SHARED        the orchestrator's checkout (default ~/github/aioloxone)
#   R3_BASE_REF      the orchestrator's ref the gate reads (default main)
#   R3_LANES         the lanes root, named when the dispatch record's lane
#                    repository is gone (default ~/r3-lanes)
#   R3_LANE_PYTHON   python for the LANE.json read (default python3), the pin
#                    build-lane-repo.sh uses too
#
# Refused environment (each names itself): PROVENANCE_REFS, PROVENANCE_TARGETS,
# PROVENANCE_ALLOW_MISSING_REFS, R3_PREREWRITE. They change the corpus, the
# judged set, the missing-reference opt-out or the pin; the binding verdict takes
# all four from the orchestrator's records, so a shell that carries one is not
# the orchestrator's shell. The gate also refuses while $R3_SHARED is not on
# $R3_BASE_REF (finding G-15).
set -uo pipefail

for _gp in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX GIT_COMMON_DIR \
    GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE GIT_SPARSE_CHECKOUT; do
    unset "$_gp"
done
unset _gp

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
            echo "gate: unknown option: $1 (try --help)" >&2
            exit 2
            ;;
        *)
            [ -z "$LANE" ] || { echo "gate: one lane per run, got '$LANE' and '$1'" >&2; exit 2; }
            LANE="$1"
            ;;
    esac
    shift
done
[ -n "$LANE" ] || { echo "gate: usage: gate.sh [--dry-run] <lane>" >&2; exit 2; }

SHARED="${R3_SHARED:-$HOME/github/aioloxone}"
BASE="${R3_BASE_REF:-main}"
LANES_ROOT="${R3_LANES:-$HOME/r3-lanes}"
RUNBOOK_REL="docs/rework/queue/RUN-R.3.md"

say() { echo "gate: $*"; }
fail() {
    echo "gate: REFUSED: $*" >&2
    exit 2
}
gate_python() {
    if [ -n "${R3_LANE_PYTHON:-}" ]; then "$R3_LANE_PYTHON" "$@"; else python3 "$@"; fi
}
sha256_of() { # file
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    else
        shasum -a 256 "$1" | cut -d' ' -f1
    fi
}

# --- 0. the orchestrator's tree is the trust root; refuse a borrowed one --------
[ -d "${R3_SHARED:-$SHARED}" ] || fail "no orchestrator checkout at ${SHARED} (set R3_SHARED)"
SHARED="$(cd "$SHARED" && pwd -P)"
STATE_DIR="$SHARED/.r3-lane-state"
GATE_DIR="$SHARED/.wt/gate-$LANE"
LANE_BRANCH="wp/R.3-$LANE"
git_shared() { git -C "$SHARED" "$@"; }

for _soft in PROVENANCE_REFS PROVENANCE_TARGETS PROVENANCE_ALLOW_MISSING_REFS R3_PREREWRITE; do
    if [ -n "${!_soft:-}" ]; then
        fail "${_soft} is set in this shell: the corpus, the judged set, the missing-reference opt-out and the pin come from ${BASE} and the dispatch record, not from the environment"
    fi
done
current="$(git_shared branch --show-current 2>/dev/null)"
[ "$current" = "$BASE" ] ||
    fail "$SHARED is on branch '${current:-<detached>}', not '${BASE}': the gate reads its own ${BASE}, so it will not hand down a verdict from a borrowed checkout (finding G-15) — switch it first (owner checklist)"
BASE_SHA="$(git_shared rev-parse --verify --quiet "${BASE}^{commit}")" ||
    fail "cannot resolve ${BASE} in $SHARED"

work="$(mktemp -d "${TMPDIR:-/tmp}/r3-gate-$LANE.XXXXXX")" || fail "cannot make a scratch directory"
cleanup() {
    if [ -n "${GATE_DIR:-}" ] && [ -e "${GATE_DIR:-/nonexistent}" ]; then
        git_shared worktree remove --force "$GATE_DIR" >/dev/null 2>&1
    fi
    git_shared worktree prune >/dev/null 2>&1
    [ -n "${work:-}" ] && rm -rf "$work"
}
trap 'cleanup' EXIT
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM
row_file="$work/row-paths.txt"
state_file="$STATE_DIR/$LANE"

# --- 1. the pre-rewrite pin: from the ref, resolving, an ancestor of main -------
pin="$(git_shared show "${BASE}:docs/provenance/prerewrite-rev" 2>/dev/null | tr -d '[:space:]')"
[ -n "$pin" ] || fail "no pre-rewrite pin: ${BASE}:docs/provenance/prerewrite-rev is absent or empty (a working-tree copy is never read: A-6 rewrote the lane's)"
PIN_SHA="$(git_shared rev-parse --verify --quiet "${pin}^{commit}")" ||
    fail "the pre-rewrite pin '${pin}' does not resolve to a commit in $SHARED"
git_shared merge-base --is-ancestor "$PIN_SHA" "$BASE_SHA" 2>/dev/null ||
    fail "the pre-rewrite pin '${pin}' is not an ancestor of ${BASE}: every diff the gate measures is taken from it, so a pin off the trunk is not a pin"

# --- 2. the lane row: the target list's source (A-7) ----------------------------
git_shared show "${BASE}:${RUNBOOK_REL}" >"$work/runbook.md" 2>/dev/null ||
    fail "cannot read ${BASE}:${RUNBOOK_REL}: the lane table IS the target list"
lane_row="$(awk -v lane="$LANE" '
    $0 ~ "^[|][ \t]*[0-9]+[ \t]*[|][ \t]*`" lane "`[ \t]*[|]" { print; exit }' "$work/runbook.md")"
[ -n "$lane_row" ] || fail "'$LANE' is not a lane of the table in ${BASE}:${RUNBOOK_REL}"
printf '%s\n' "$lane_row" | awk -F'|' '{
    for (c = 4; c <= 5; c++) {
        s = $c
        while (match(s, /`[^`]+`/)) {
            t = substr(s, RSTART + 1, RLENGTH - 2)
            if (t ~ /^(src|tests)\//) print t
            s = substr(s, RSTART + RLENGTH)
        }
    }
}' | sort -u >"$row_file"
[ -s "$row_file" ] || fail "lane '$LANE' owns no src/ or tests/ paths in its row — the gate has nothing to scan and will not guess"

# --- 3. dispatch's record, the lane's LANE.json, the lane's derived list --------
[ -r "$state_file" ] ||
    fail "no dispatch record at $state_file: the gate will not judge a lane it did not build (dispatch.sh writes it; R3_SHARED and R3_LANES must be the ones it ran with)"
state_field() { sed -n -e "s/^$1=//p" "$state_file" | head -1; }
lane_repo="$(state_field repo)"
lane_commit="$(state_field lane_commit)"
state_base="$(state_field base_sha)"
state_pin="$(state_field prerewrite)"
state_forbidden="$(state_field forbidden_sha256)"
{ [ -n "$lane_repo" ] && [ -d "$lane_repo" ]; } ||
    fail "the dispatch record names lane repository '${lane_repo:-<empty>}', which is not a directory (lanes root: $LANES_ROOT): LANE.json and the derived list come from it, so close-lane.sh must come after the gate, not before"
[ -n "$lane_commit" ] || fail "the dispatch record for '$LANE' carries no lane_commit"
[ "$state_pin" = "$pin" ] ||
    fail "dispatch pinned '${state_pin:-<empty>}' and ${BASE} carries '${pin}': the anchor moved since this lane was built — re-dispatch rather than gate across a moved pin"
git -C "$lane_repo" show "${lane_commit}:LANE.json" >"$work/LANE.json" 2>/dev/null ||
    fail "no LANE.json at ${lane_commit} in $lane_repo: nothing here vouches for this tree's targets, so nothing is gated"
lane_json_lane="$(gate_python -c 'import json,sys; print(json.load(open(sys.argv[1])).get("lane",""))' "$work/LANE.json")" ||
    fail "LANE.json in $lane_repo is not readable JSON (it is mode 444 for a reason — was it rewritten?)"
lane_json_base="$(gate_python -c 'import json,sys; print(json.load(open(sys.argv[1])).get("base_sha",""))' "$work/LANE.json")"
gate_python -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1])).get("targets", [])))' "$work/LANE.json" >"$work/lane-json-targets.txt" ||
    fail "LANE.json in $lane_repo carries no readable targets list"
[ "$lane_json_lane" = "$LANE" ] ||
    fail "LANE.json says lane '${lane_json_lane}': the dispatch record and the lane repository disagree about which lane this is"
[ -r "$lane_repo/.r3-forbidden" ] ||
    fail "$lane_repo/.r3-forbidden is missing: the derived list is an input to the gate (close-lane.sh removes it only after the verdict)"
forbidden_sha="$(sha256_of "$lane_repo/.r3-forbidden")"
[ "$forbidden_sha" = "$state_forbidden" ] ||
    fail "$lane_repo/.r3-forbidden is not what dispatch wrote (sha256 ${forbidden_sha} vs the record's ${state_forbidden:-<empty>}): the deny-list was rewritten inside the lane — nothing is gated on top of it"
grep -v '^#' "$lane_repo/.r3-forbidden" | grep -v '^[[:space:]]*$' >"$work/forbidden.txt"
[ -s "$work/forbidden.txt" ] || fail "$lane_repo/.r3-forbidden lists no path: an empty derived list means the build classified nothing, and the gate will not scan nothing"

# --- 4. the imported branch ------------------------------------------------------
branch_sha="$(git_shared rev-parse --verify --quiet "${LANE_BRANCH}^{commit}")" ||
    fail "no imported branch ${LANE_BRANCH} in $SHARED — run scripts/r3/import-lane.sh $LANE before gating it"
gate_base="$(git_shared merge-base "$BASE_SHA" "$branch_sha")" ||
    fail "${LANE_BRANCH} shares no history with ${BASE}: the import must sit on the orchestrator's trunk"
{ [ -n "$state_base" ] && [ "$state_base" = "$lane_json_base" ] && [ "$lane_json_base" = "$gate_base" ]; } ||
    fail "the lane's recorded base disagrees with the branch: LANE.json '${lane_json_base:-<empty>}' vs the dispatch record '${state_base:-<empty>}' vs ${LANE_BRANCH}'s merge-base with ${BASE} '${gate_base:-<none>}'"

# --- 5. the judged set: the row's derived paths + everything the branch changed --
row_words="$(tr '\n' ' ' <"$row_file")"
# shellcheck disable=SC2086
git_shared ls-tree -r --name-only "$gate_base" -- $row_words | sort -u >"$work/row-at-base.txt"
# shellcheck disable=SC2086
git_shared ls-tree -r --name-only "$branch_sha" -- $row_words | sort -u >"$work/row-at-branch.txt"
git_shared diff --name-only "$gate_base" "$branch_sha" -- src tests | sort -u >"$work/changed.txt"
outside="$(comm -23 "$work/changed.txt" <(sort -u "$work/row-at-base.txt" "$work/row-at-branch.txt") | tr '\n' ' ')"
[ -z "$outside" ] ||
    fail "${LANE_BRANCH} changes src/ or tests/ paths outside the lane's row — import-lane.sh should have refused them: ${outside}"
: >"$work/derived-row.txt"
while IFS= read -r path; do
    [ -n "$path" ] || continue
    while IFS= read -r pat; do
        [ -n "$pat" ] || continue
        if [ "$path" = "$pat" ] || [ "${path#"$pat"/}" != "$path" ]; then
            printf '%s\n' "$path" >>"$work/derived-row.txt"
            break
        fi
    done <"$work/forbidden.txt"
done < <(sort -u "$work/row-at-base.txt" "$work/row-at-branch.txt")
sort -u "$work/derived-row.txt" "$work/changed.txt" >"$work/candidates.txt"
# A row path the branch does not carry is the lane's deletion (wave 0 deletes a
# fixture): no content is left to scan, so the gate names it rather than dropping
# it quietly — and main's pre-R.3 body is removed from the tree so it can never
# be mistaken for judged content.
: >"$work/removed.txt"
while IFS= read -r path; do
    [ -n "$path" ] || continue
    grep -qxF "$path" "$work/row-at-branch.txt" || printf '%s\n' "$path" >>"$work/removed.txt"
done <"$work/row-at-base.txt"
if [ -s "$work/removed.txt" ]; then
    grep -vxF -f "$work/removed.txt" "$work/candidates.txt" >"$work/targets.txt" || true
    say "not scanned — absent from ${LANE_BRANCH} (a deletion is judged by review, not by a content scan):"
    sed 's/^/    /' "$work/removed.txt"
else
    cp "$work/candidates.txt" "$work/targets.txt"
fi
sort -u "$work/targets.txt" "$work/removed.txt" >"$work/tree-delta.txt"
[ -s "$work/targets.txt" ] ||
    fail "the row of '$LANE' resolves to no file to scan in ${LANE_BRANCH}: an empty judged set is not a pass (A-7 refused exactly this way)"

# --- 6. LANE.json's promise vs the row the orchestrator reads today --------------
sort -u "$work/lane-json-targets.txt" >"$work/lane-json-sorted.txt"
if ! diff -q "$work/lane-json-sorted.txt" "$row_file" >/dev/null; then
    echo "gate: REFUSED: the row of '$LANE' in ${BASE}:${RUNBOOK_REL} is not what the build wrote into LANE.json (the A-7 cross-check):" >&2
    diff "$work/lane-json-sorted.txt" "$row_file" | sed 's/^/  /' >&2
    echo "  either the runbook row moved after dispatch (re-dispatch, or rebuild the lane) or the manifest was rewritten" >&2
    exit 2
fi

say "lane '$LANE' on ${BASE} ($(git_shared rev-parse --short "$BASE_SHA")), pin $pin, $(wc -l <"$work/targets.txt" | tr -d ' ') path(s) judged"
say "  gate script + scans : ${BASE}:scripts/provenance/ — main's bytes, never ${LANE_BRANCH}'s"
say "  pre-rewrite pin     : ${BASE}:docs/provenance/prerewrite-rev"
say "  judged set          : ${BASE}:${RUNBOOK_REL} row '$LANE' (derived) ∪ ${LANE_BRANCH}'s src/tests changes, LANE.json cross-checked"
say "  derived list        : $lane_repo/.r3-forbidden, hash-verified against $state_file"
say "  content             : ${LANE_BRANCH} @ $(git_shared rev-parse --short "$branch_sha")"
say "  reference           : ${AILOXONE_REFERENCE_REPOSITORY:-$HOME/github/PyLoxone} @ ${AILOXONE_REFERENCE_COMMIT:-d266d8e} (run_gate.sh's own default; owner checklist step 5)"

if [ "$DRY" -eq 1 ]; then
    say "dry run: nothing written; the binding run would be"
    echo "    uv run --no-sync --project \"$SHARED\" \"$GATE_DIR/scripts/provenance/run_gate.sh\" \\"
    echo "        --blocking --targets-file <the $(wc -l <"$work/targets.txt" | tr -d ' ') path(s) above> --prerewrite $pin"
    exit 0
fi

# --- 7. the throw-away tree: main's body, the lane's row -------------------------
[ ! -e "$GATE_DIR" ] ||
    fail "$GATE_DIR already exists — a previous gate run did not clean up: git -C $SHARED worktree remove --force .wt/gate-$LANE && git -C $SHARED worktree prune"
git_shared worktree add --detach "$GATE_DIR" "$BASE_SHA" >/dev/null ||
    fail "cannot create the gate worktree at $GATE_DIR"

# The gate must execute what the orchestrator wrote, so hash every file it is
# about to run against main's blob; then the tree must differ from main in the
# judged paths and nowhere else.
while IFS= read -r tool; do
    base_blob="$(git_shared rev-parse --verify --quiet "${BASE}:${tool}")" || fail "${BASE} carries no ${tool}"
    work_blob="$(git -C "$GATE_DIR" hash-object "${GATE_DIR}/${tool}" 2>/dev/null)" ||
        fail "${tool} is missing from the gate worktree"
    [ "$base_blob" = "$work_blob" ] ||
        fail "${GATE_DIR}/${tool} is not ${BASE}'s copy — the scan would run code the orchestrator did not write"
done <<EOF_TOOLS
scripts/provenance/run_gate.sh
scripts/provenance/similarity.py
scripts/provenance/citations.py
scripts/provenance/allowlist.toml
scripts/provenance/interface_check.py
EOF_TOOLS

while IFS= read -r path; do
    [ -n "$path" ] || continue
    git -C "$GATE_DIR" checkout "$branch_sha" -- "$path" >/dev/null 2>&1 ||
        fail "cannot land ${LANE_BRANCH}:${path} into the gate worktree"
done <"$work/targets.txt"
while IFS= read -r path; do
    [ -n "$path" ] || continue
    git -C "$GATE_DIR" rm -q --cached -- "$path" >/dev/null 2>&1
    rm -f "${GATE_DIR}/${path}"
done <"$work/removed.txt"
unexpected="$(
    git -C "$GATE_DIR" diff --name-only "$BASE_SHA" | while IFS= read -r path; do
        grep -qxF "$path" "$work/tree-delta.txt" || printf '%s\n' "$path"
    done | tr '\n' ' '
)"
[ -z "$unexpected" ] ||
    fail "the gate worktree differs from ${BASE} outside the judged set: ${unexpected} — no verdict is handed down over files the orchestrator did not choose"

# --- 8. the blocking run ---------------------------------------------------------
gate_json="${TMPDIR:-/tmp}/gate-r3-json-$LANE-$$"
say "blocking run, outside every sandbox (the reference is readable here); json evidence in $gate_json"
(
    cd "$GATE_DIR" || exit 2
    PROVENANCE_JSON_DIR="$gate_json" exec uv run --no-sync --project "$SHARED" \
        "$GATE_DIR/scripts/provenance/run_gate.sh" --blocking --targets-file "$work/targets.txt" --prerewrite "$pin"
)
rc=$?
if [ "$rc" -ne 0 ]; then
    echo "gate: lane $LANE FAILED the blocking gate (exit ${rc}) — the report is not done" >&2
    echo "gate: this is the orchestrator's verdict; the lane's own in-sandbox run was a loop, not a pass" >&2
fi
exit "$rc"
