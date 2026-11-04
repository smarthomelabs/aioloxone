#!/usr/bin/env bash
# WP-G.1: lane dispatch for the R.3 window (docs/rework/queue/RUN-R.3.md).
#
# This is the ORCHESTRATOR's script. It runs no agent and is not a lane tool:
# a lane host never calls it, and it must run outside any sandbox because it
# reads the reference (through the gate) to generate the lane's forbidden list.
# It performs, before the host starts, everything that previously needed a
# mid-session hand-off the lane could not receive (finding G-4), and it pins
# the lane's control files so the session cannot rewrite its own rules
# (finding G-3):
#
#   1. refuse to dispatch while the shared checkout is in the state that has
#      already corrupted this repository twice (finding G-15, G-14):
#        - not on `main`,
#        - core.bare not false (a leaked GIT_DIR flips it),
#        - `git worktree list` shows a prunable or stray tree (a stray also
#          means the runbook's cleanup step was skipped somewhere);
#   2. create the lane worktree `$R/.wt/R.3-<lane>` on branch `wp/R.3-<lane>`;
#   3. write `.r3-forbidden` from a freshly regenerated audit (RUN-R.3's
#      snippet, moved here — never retyped, never copied from a lane);
#   4. make the removal commit: `git rm` of the row's derived paths, no file
#      opened, message `refactor(<layer>): remove derived implementation
#      (WP-R R.3)`;
#   5. write `.r3-removal` (that commit id), then `.r3-targets`;
#   6. chmod 444 the three files, so a lane that tampers with them is visible
#      to `git diff` and to the file mode, and patch 16 denies the write;
#   7. print the host start line: exports CLEAN_ROOM=1,
#      R3_FORBIDDEN_SHA256 (sha256 of .r3-forbidden), R3_REMOVAL (the commit)
#      and R3_PREREWRITE (the committed pin), and connects no MCP server at
#      all: `--strict-mcp-config --mcp-config '{"mcpServers":{}}' for Claude
#      Code (measured on 2.1.280). OpenCode 2.2.0 has no strict flag
#      (measured); its line wraps the host in the OS read sandbox
#      (scripts/r3/sandbox.sb via sandbox-run.sh) and relies on patch 17's
#      tool denies plus the preflight's "no MCP server connected" check. For
#      Claude the read sandbox is patch 17's own sandbox block (host-native,
#      and the only layer that can allow-list the package index by name);
#      wrapping claude in sandbox.sb is measured to nest fine and stays the
#      fallback for a window run without patch 17 — see
#      docs/rework/reports/WP-G.1.md for the mechanism measurement.
#
# When the lane reports done, the same script runs the BLOCKING GATE for it —
# outside the sandbox, because a sandboxed lane cannot read the reference the
# gate scans against:
#
#   scripts/r3/dispatch.sh --gate <lane>     # execs scripts/r3/gate.sh <lane>
#
# Usage:
#   scripts/r3/dispatch.sh <lane>            # dispatch one lane (writes)
#   scripts/r3/dispatch.sh --dry-run <lane>  # print every step, write nothing
#   scripts/r3/dispatch.sh --gate <lane>     # run the lane's blocking gate
#
# Configuration (all defaults are the R.3 layout on the owner's machine):
#   R3_SHARED       the shared checkout (default ~/github/aioloxone)
#   R3_BASE_REF     the ref lanes are cut from and the shared checkout must be
#                   on (default main)
#   R3_AUDIT_MD     read the Ported/Exposed rows from this audit instead of
#                   regenerating one through the gate (tests, and a re-dispatch
#                   of a lane whose audit was already reviewed)
#   R3_PREREWRITE   override the pre-rewrite rev exported to the lane
#                   (default: the committed pin docs/provenance/prerewrite-rev)
#
# Two notes that belong with this script:
#   * The removal commit is made with `--no-verify`. The prek fast-tests hook
#     runs the whole fast suite over any tree it is asked to judge, and a tree
#     whose lane files are deleted-but-not-yet-rebuilt cannot pass one by
#     construction — that is the state a removal commit *is*. This commit is
#     the orchestrator's, outside every session; the binding checks are
#     `--gate` at report-done and the review. A LANE may not use `-n` (patch
#     16 denies it there, finding G-6); only this orchestrator-side removal
#     commit skips hooks, and only hooks that cannot judge this state.
#   * The printed start line arms CLEAN_ROOM for the LANE only. A non-lane run
#     (reviewer, gate agent, anything started in a shared checkout) must leave
#     CLEAN_ROOM unset: patch 15's fail-closed rule denies every src/ and
#     tests/ read in a checkout that has no .r3-forbidden (WP-G.2 review, NIT-2).
set -uo pipefail

# Drop the git plumbing a hook or a wrapper may have exported before any git
# call below: a leaked GIT_DIR is what flipped core.bare twice (finding G-14).
for _r3_gp in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX GIT_COMMON_DIR \
    GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE GIT_SPARSE_CHECKOUT; do
    unset "$_r3_gp"
done
unset _r3_gp

usage() {
    sed -n '/^# WP-G.1: lane dispatch/,/^set -uo pipefail$/p' "${BASH_SOURCE[0]}" |
        sed -e 's/^# \{0,1\}//' -e '$d'
}

DRY=0
GATE=0
LANE=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --dry-run) DRY=1 ;;
        --gate) GATE=1 ;;
        -h | --help)
            usage
            exit 0
            ;;
        -*)
            echo "dispatch: unknown option: $1 (try --help)" >&2
            exit 2
            ;;
        *)
            [ -z "$LANE" ] || { echo "dispatch: one lane per run, got '$LANE' and '$1'" >&2; exit 2; }
            LANE="$1"
            ;;
    esac
    shift
done
[ -n "$LANE" ] || { echo "dispatch: usage: dispatch.sh [--dry-run | --gate] <lane> (the lane table is in docs/rework/queue/RUN-R.3.md)" >&2; exit 2; }

SHARED="${R3_SHARED:-$HOME/github/aioloxone}"
[ -d "$SHARED" ] || { echo "dispatch: no shared checkout at ${SHARED} (set R3_SHARED)" >&2; exit 2; }
SHARED="$(cd "$SHARED" && pwd -P)"
BASE="${R3_BASE_REF:-main}"
LANE_DIR="$SHARED/.wt/R.3-$LANE"
LANE_BRANCH="wp/R.3-$LANE"
RUNBOOK_REL="docs/rework/queue/RUN-R.3.md"

say() { echo "dispatch: $*"; }
step() {
    if [ "$DRY" -eq 1 ]; then echo "DRY  $*"; else echo "RUN  $*"; fi
}
fail() {
    echo "dispatch: REFUSED: $*" >&2
    exit 2
}

git_shared() { git -C "$SHARED" "$@"; }

sha256_of() { # file
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    else
        shasum -a 256 "$1" | cut -d' ' -f1
    fi
}

# --- gate mode: the blocking run happens here, outside the lane sandbox ------
if [ "$GATE" -eq 1 ]; then
    [ -d "$LANE_DIR" ] || fail "no lane worktree at $LANE_DIR to gate"
    exec bash "$SHARED/scripts/r3/gate.sh" "$LANE"
fi

# --- refusal checks (finding G-15/G-14: each one closes a real, observed state) --

# core.bare must be false. A `git init` run with a leaked GIT_DIR writes
# core.bare=true into this repository's COMMON config and every worktree call
# then dies with "this operation must be run in a work tree".
bare="$(git_shared config --bool --get core.bare 2>/dev/null)" || bare="<unset>"
if [ "$bare" != "false" ]; then
    fail "core.bare is '${bare}' in $SHARED, not false — a leaked GIT_DIR flipped it (finding G-14); repair the common config before dispatching anything"
fi

# The shared checkout must sit on the dispatch base (finding G-15: it sat on a
# feature branch with pre-clean-room guards while lanes were cut from main).
current="$(git_shared branch --show-current 2>/dev/null)"
if [ "$current" != "$BASE" ]; then
    fail "the shared checkout $SHARED is on branch '${current:-<detached>}', not '${BASE}' — switch it first (owner checklist, RUN-R.3 step 1); git holds '${BASE}' in exactly one checkout, so retire any worktree that currently holds it"
fi

# No prunable and no stray worktrees (finding G-14: a smoke worktree without a
# `worktree remove`, a scratch repository under $TMPDIR). Prunable = recorded
# but gone from disk; stray = any worktree outside $SHARED. `.wt/` inside the
# shared checkout is the managed area (lanes, .wt/main, review copies).
strays=""
while IFS= read -r wt_path; do
    [ -n "$wt_path" ] || continue
    case "$wt_path" in
        "$SHARED" | "$SHARED"/*) ;;
        *) strays="${strays}${wt_path}"$'\n' ;;
    esac
done < <(git_shared worktree list --porcelain | sed -n 's/^worktree //p')
prunables="$(git_shared worktree list --porcelain | awk '
    /^worktree / { path = substr($0, 10) }
    /^prunable / { print path }')"
if [ -n "$prunables" ]; then
    fail "git worktree list shows prunable entries (records without a directory): $(echo "$prunables" | tr '\n' ' ') — run \`git -C $SHARED worktree prune\` and name them in the report"
fi
if [ -n "$strays" ]; then
    fail "git worktree list shows worktrees outside $SHARED: $(echo "$strays" | tr '\n' ' ') — the runbook leaves no stray worktree (finding G-14); remove them (owner checklist) and re-dispatch"
fi

# The lane must be a row of the runbook's lane table (the same shape
# tests/provenance/test_r3_lanes.py pins). Row = "| <wave> | `<lane>` | ...".
[ -f "$SHARED/$RUNBOOK_REL" ] || fail "no lane table at $SHARED/$RUNBOOK_REL"
lane_row="$(awk -v lane="$LANE" '
    $0 ~ "^[|][ \t]*[0-9]+[ \t]*[|][ \t]*`" lane "`[ \t]*[|]" { print; exit }' "$SHARED/$RUNBOOK_REL")"
if [ -z "$lane_row" ]; then
    fail "'$LANE' is not a lane of the table in $RUNBOOK_REL"
fi
# The row's owned paths: backticked src/ and tests/ tokens of the *Rebuilds*
# and *Tests it owns* cells. Prose cells are not owned paths.
row_paths="$(printf '%s\n' "$lane_row" | awk -F'|' '{
    for (c = 4; c <= 5; c++) {
        s = $c
        while (match(s, /`[^`]+`/)) {
            t = substr(s, RSTART + 1, RLENGTH - 2)
            if (t ~ /^(src|tests)\//) print t
            s = substr(s, RSTART + RLENGTH)
        }
    }
}' | sort -u)"
[ -n "$row_paths" ] || fail "lane '$LANE' owns no src/ or tests/ paths in its row — fix the row, do not dispatch an empty removal"

# The committed pre-rewrite pin (WP-G.4): the gate accepts only this rev or
# R3_PREREWRITE, so the start line exports the pin itself.
PREREWRITE="${R3_PREREWRITE:-$(git_shared show "$BASE:docs/provenance/prerewrite-rev" 2>/dev/null | tr -d '[:space:]')}"
[ -n "$PREREWRITE" ] || fail "no pre-rewrite pin: docs/provenance/prerewrite-rev is absent from $BASE and R3_PREREWRITE is unset"

say "lane '$LANE', base '$BASE', shared '$SHARED'"

# --- 0. keep the lane scratch out of `git status` without touching .gitignore
GIT_DIR_SHARED="$(git_shared rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
if [ -z "$GIT_DIR_SHARED" ]; then
    GIT_DIR_SHARED="$SHARED/$(git_shared rev-parse --git-common-dir)"
fi
EXCLUDE_FILE="$GIT_DIR_SHARED/info/exclude"
ensure_exclude() { # line
    if ! grep -qxF "$1" "$EXCLUDE_FILE" 2>/dev/null; then
        step "echo '$1' >> $EXCLUDE_FILE"
        [ "$DRY" -eq 1 ] || printf '%s\n' "$1" >>"$EXCLUDE_FILE"
    fi
}
ensure_exclude '.wt/'
ensure_exclude '.r3-forbidden'
ensure_exclude '.r3-removal'
ensure_exclude 'mutants/'

# --- 1. the lane worktree ------------------------------------------------------
if [ -e "$LANE_DIR" ] || git_shared rev-parse --verify --quiet "$LANE_BRANCH" >/dev/null; then
    fail "'$LANE_BRANCH' or $LANE_DIR already exists — remove the old lane first: git -C $SHARED worktree remove --force .wt/R.3-$LANE && git -C $SHARED branch -D $LANE_BRANCH"
fi
step "git -C $SHARED worktree add $LANE_DIR -b $LANE_BRANCH $BASE"
if [ "$DRY" -eq 0 ]; then
    git_shared worktree add "$LANE_DIR" -b "$LANE_BRANCH" "$BASE" >/dev/null || fail "worktree add failed"
fi

# --- 2. .r3-forbidden, from the audit (RUN-R.3's snippet, moved here) ---------
# Never retyped and never copied from a lane: a lane that edits its own deny
# list is finding G-3. Regenerated into scratch, because the committed
# AUDIT.md is the record of a *scan* and the audit here must be current.
forbidden_snippet() { # audit_md  -> the file body on stdout
    python3 - "$1" <<'PY'
import pathlib, re, sys
rows = re.findall(r"^\| `([^`]+)` \| (Ported|Exposed) \|",
                  pathlib.Path(sys.argv[1]).read_text(), re.M)
paths = sorted({p for p, _ in rows if p.startswith(("src/", "tests/"))})
print("# regenerated from the audit at dispatch: never retype this")
print("\n".join(paths))
PY
}
if [ -n "${R3_AUDIT_MD:-}" ]; then
    step "parse .r3-forbidden from R3_AUDIT_MD=$R3_AUDIT_MD"
    [ "$DRY" -eq 1 ] || forbidden_snippet "$R3_AUDIT_MD" >"$LANE_DIR/.r3-forbidden"
else
    step "PROVENANCE_JSON_DIR=\$TMPDIR/gate-r3-$LANE uv run --no-sync scripts/provenance/run_gate.sh"
    step "uv run --no-sync python scripts/provenance/audit.py --similarity … --citations … --targets src tests --out \$TMPDIR/AUDIT-scratch.md"
    if [ "$DRY" -eq 0 ]; then
        gate_json="${TMPDIR:-/tmp}/gate-r3-$LANE"
        scratch_audit="${TMPDIR:-/tmp}/AUDIT-scratch-$LANE.md"
        (cd "$SHARED" && PROVENANCE_JSON_DIR="$gate_json" uv run --no-sync scripts/provenance/run_gate.sh >/dev/null) ||
            fail "the report-only gate run failed: fix the gate before dispatching (it feeds .r3-forbidden)"
        (cd "$SHARED" && uv run --no-sync python scripts/provenance/audit.py \
            --similarity "$gate_json/similarity.json" \
            --citations "$gate_json/citations.json" \
            --targets src tests --out "$scratch_audit") ||
            fail "audit.py failed: .r3-forbidden would not be evidence"
        forbidden_snippet "$scratch_audit" >"$LANE_DIR/.r3-forbidden"
    fi
fi

# --- 3. the removal commit: git rm of the row's derived paths, no file opened -
# Derived = what the audit lists (the just-written .r3-forbidden), so a Clean
# file named by the row stays and is only adapted (RUN-R.3, lane table note).
removal_plan() { # -> matching tracked paths on stdout (needs the lane to exist)
    [ -f "$LANE_DIR/.r3-forbidden" ] || return 0
    git -C "$LANE_DIR" ls-files | while IFS= read -r tracked; do
        while IFS= read -r pat; do
            case "$pat" in
                '' | \#*) continue ;;
                */) [ "${tracked#"$pat"}" != "$tracked" ] && { echo "$tracked"; break; } ;;
                *)
                    # shellcheck disable=SC2254
                    case "$tracked" in $pat) echo "$tracked"; break ;; esac
                    # a directory named in the audit matches its children too
                    [ "${tracked#"$pat"/}" != "$tracked" ] && { echo "$tracked"; break; }
                    ;;
            esac
        done < <(printf '%s\n' "$row_paths")
    done | sort -u | while IFS= read -r cand; do
        # intersect with the audit list: only Ported/Exposed paths are removed
        grep -qxF "$cand" "$LANE_DIR/.r3-forbidden" && echo "$cand"
    done
}
step "git rm the row's derived paths (from .r3-forbidden ∩ row) — no file opened"
step "git commit --no-verify -m 'refactor($LANE): remove derived implementation (WP-R R.3)'"
if [ "$DRY" -eq 0 ]; then
    removals="$(removal_plan)"
    if [ -n "$removals" ]; then
        # shellcheck disable=SC2086
        (cd "$LANE_DIR" && printf '%s\n' "$removals" | tr '\n' '\0' | xargs -0 git rm --quiet --) ||
            fail "git rm of the row's paths failed"
    fi
    (cd "$LANE_DIR" && git commit --no-verify --allow-empty -q \
        -m "refactor($LANE): remove derived implementation (WP-R R.3)") ||
        fail "the removal commit failed"
fi

# --- 4. .r3-removal, then .r3-targets, then make all three read-only ---------
step "write .r3-removal (the removal commit id), then .r3-targets (git ls-files of the row)"
step "chmod 444 .r3-forbidden .r3-removal .r3-targets"
if [ "$DRY" -eq 0 ]; then
    removal_sha="$(git -C "$LANE_DIR" rev-parse HEAD)"
    printf '%s\n' "$removal_sha" >"$LANE_DIR/.r3-removal"
    # shellcheck disable=SC2086
    (cd "$LANE_DIR" && git ls-files -- $(printf '%s\n' "$row_paths") > .r3-targets)
    chmod 444 "$LANE_DIR/.r3-forbidden" "$LANE_DIR/.r3-removal" "$LANE_DIR/.r3-targets"
fi

# --- 5. the host start line -----------------------------------------------------
# CLEAN_ROOM is armed for THIS host only; anything else started in a shared
# checkout leaves it unset (patch 15 fails src/tests reads closed without a
# lane's .r3-forbidden — WP-G.2 review NIT-2).
forbidden_sha=""
[ "$DRY" -eq 1 ] || forbidden_sha="$(sha256_of "$LANE_DIR/.r3-forbidden")"
mcp_empty='{"mcpServers":{}}'
echo ""
echo "dispatch: lane '$LANE' is set up. Start the host INSIDE the worktree."
echo "dispatch: (measured) Claude Code 2.1.280: --strict-mcp-config and --mcp-config exist; its"
echo "          sandbox block (patch 17) wraps BASH commands only — Read/Edit/MCP/hooks run"
echo "          outside it and are covered by patch 07/17's deny rules and the mcp__.* hook."
echo "          Nested sandbox-exec profiles work on this host (measured rc=0), so the profile"
echo "          below may also wrap claude when the window runs without patch 17's sandbox block:"
echo ""
echo "  cd \"$LANE_DIR\" && \\"
echo "  env CLEAN_ROOM=1 R3_FORBIDDEN_SHA256=${forbidden_sha:-<.r3-forbidden sha256>} R3_REMOVAL=${removal_sha:-<the removal commit>} R3_PREREWRITE=$PREREWRITE \\"
echo "  claude --strict-mcp-config --mcp-config '$mcp_empty'"
echo ""
echo "dispatch: OpenCode equivalent (measured 2.2.0: no --strict-mcp-config flag and no sandbox"
echo "          block exist; patch 17 denies the user-level MCP tools in opencode.json, the"
echo "          preflight must print no connected server from 'opencode mcp list', and the whole"
echo "          host runs inside the Seatbelt profile, which covers its bash AND its file tools):"
echo ""
echo "  cd \"$LANE_DIR\" && \\"
echo "  env CLEAN_ROOM=1 R3_FORBIDDEN_SHA256=${forbidden_sha:-<.r3-forbidden sha256>} R3_REMOVAL=${removal_sha:-<the removal commit>} R3_PREREWRITE=$PREREWRITE \\"
echo "  bash scripts/r3/sandbox-run.sh '$LANE' -- opencode"
echo ""
echo "dispatch: non-lane runs (reviewer, gate agent, anything in a shared checkout): leave"
echo "          CLEAN_ROOM UNSET — with it set, a checkout without .r3-forbidden denies"
echo "          every src/ and tests/ read (patch 15, WP-G.2 review NIT-2)."
echo ""
echo "dispatch: when the lane reports done, run its blocking gate OUTSIDE any sandbox:"
echo "          scripts/r3/dispatch.sh --gate $LANE"
