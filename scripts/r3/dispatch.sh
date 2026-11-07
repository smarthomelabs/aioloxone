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
#        - `git worktree list` shows a prunable entry or any tree outside
#          the managed `.wt/` area (a stray also means the runbook's cleanup
#          step was skipped somewhere; WP-H.2 tightens this to `.wt/` only,
#          finding A-17: a registered worktree anywhere else is a second
#          derived tree for the next red team to read);
#   2. build the LANE REPOSITORY `$R3_LANES/<lane>` through
#      scripts/r3/build-lane-repo.sh (WP-H.2): a fresh separate repository
#      that never contained derived code — allow-listed clean inputs, the
#      interface stubs of every lane, `.r3-forbidden`, `LANE.json`, one base
#      commit, isolation checks that fail the build (red-team A-1 … A-4);
#      the lane is NOT a worktree of this checkout any more, so no sibling's
#      body, no history of removed files and no shared object store sit
#      within reach of a lane command;
#   2b. VERIFY the built lane against the plan (WP-H.4, A-8's successor): every
#      Ported/Exposed module of the lane's row present as the generated stub,
#      LANE.json matching the tracked tree file for file, nothing outside the
#      allow-list, no empty or stubless lane — any difference REFUSES the
#      dispatch and removes the half-trusted tree. One python pass over real
#      files, no nested process substitutions (A-8's stream shape under
#      bash 3.2);
#   3. record the lane in the orchestrator's state
#      ($R3_SHARED/.r3-lane-state/<lane>, kept out of git status). WP-H.3 took
#      `.r3-targets` out of the lane contract: the blocking gate derives the
#      judged set from the orchestrator's own records, so a lane has no gate
#      input to delete, rewrite or replace (finding A-7);
#   4. print the host start line: exports CLEAN_ROOM=1,
#      R3_FORBIDDEN_SHA256 (sha256 of .r3-forbidden), R3_REMOVAL (the lane's
#      one base commit — the guard's revision rule then makes every history
#      read vacuous, there being no earlier tree) and R3_PREREWRITE (the
#      committed pin), and connects no MCP server at all: `--strict-mcp-config
#      --mcp-config '{"mcpServers":{}}' for Claude Code (measured on 2.1.280).
#      OpenCode 2.2.0 has no strict flag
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
#   R3_BASE_REF     the ref lanes are built from and the shared checkout must
#                   be on (default main)
#   R3_LANES        the lanes root (default ~/r3-lanes — outside ~/github,
#                   forwarded to build-lane-repo.sh / gate.sh / import-lane)
#   R3_AUDIT_MD     forwarded to build-lane-repo.sh: classify the lane from
#                   this audit instead of regenerating one through the gate
#                   (tests, and a re-dispatch of a lane whose audit was
#                   already reviewed). WP-H.4's verification reads the same
#                   audit — R3_AUDIT_MD when set, else the audit the build
#                   regenerated at $TMPDIR/AUDIT-lane-<lane>.md — and refuses
#                   to dispatch when neither exists
#   R3_PREREWRITE   override the pre-rewrite rev exported to the lane
#                   (default: the committed pin docs/provenance/prerewrite-rev)
#
# Two notes that belong with this script:
#   * The orchestrator-side commits (import-lane's preamble and its `git am`)
#     are made with `--no-verify`. The prek fast-tests hook runs the whole
#     fast suite over any tree it is asked to judge, and a tree mid-series —
#     files removed, not yet rebuilt — cannot pass one by construction; that
#     is the state those commits *are*. They are the orchestrator's, outside
#     every session; the binding checks are `--gate` at report-done and the
#     review. A LANE may not use `-n` (patch 16 denies it there, finding G-6);
#     only these orchestrator-side commits skip hooks, and only hooks that
#     cannot judge this state.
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
# WP-H.2: the lane is a separate repository OUTSIDE this checkout, built by
# build-lane-repo.sh; the lanes root must not live under ~/github (A-17).
LANES_ROOT="${R3_LANES:-$HOME/r3-lanes}"
LANE_DIR="$LANES_ROOT/$LANE"
LANE_BRANCH="wp/R.3-$LANE"
RUNBOOK_REL="docs/rework/queue/RUN-R.3.md"
STATE_DIR="$SHARED/.r3-lane-state"
R3_DISPATCH_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"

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
# WP-H.3: gate.sh runs the orchestrator's own scan over the IMPORTED branch
# (wp/R.3-<lane>, so after import-lane.sh) and takes every input from this
# checkout's base ref plus the dispatch record below. It still reads LANE.json
# and `.r3-forbidden` out of the lane tree — the first from the base commit the
# build made, the second only while its hash is the one recorded here — so the
# gate runs before close-lane.sh, never after.
if [ "$GATE" -eq 1 ]; then
    [ -d "$LANE_DIR" ] || fail "no lane repository at $LANE_DIR to gate (set R3_LANES; gate.sh reads LANE.json and .r3-forbidden from it, so it runs before close-lane.sh)"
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
# but gone from disk; WP-H.2 tightens "stray" (finding A-17): the shared
# checkout plus the managed `.wt/` area is the only layout a dispatch may sit
# on — every other registered worktree is a second derived tree for the next
# red team to read, whatever directory it hides in.
strays=""
while IFS= read -r wt_path; do
    [ -n "$wt_path" ] || continue
    case "$wt_path" in
        "$SHARED" | "$SHARED/.wt" | "$SHARED/.wt"/*) ;;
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
    fail "git worktree list shows worktrees outside $SHARED/.wt: $(echo "$strays" | tr '\n' ' ') — only the shared checkout and the managed .wt/ area may hold a tree during the R.3 window (finding A-17); remove them (owner checklist) and re-dispatch"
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
[ -n "$row_paths" ] || fail "lane '$LANE' owns no src/ or tests/ paths in its row — fix the row, do not dispatch an empty lane"

# The committed pre-rewrite pin (WP-G.4): the gate accepts only this rev or
# R3_PREREWRITE, so the start line exports the pin itself.
PREREWRITE="${R3_PREREWRITE:-$(git_shared show "$BASE:docs/provenance/prerewrite-rev" 2>/dev/null | tr -d '[:space:]')}"
[ -n "$PREREWRITE" ] || fail "no pre-rewrite pin: docs/provenance/prerewrite-rev is absent from $BASE and R3_PREREWRITE is unset"

say "lane '$LANE', base '$BASE', shared '$SHARED'"

# --- 0. keep the orchestrator scratch out of `git status` without touching
# .gitignore (the lane repository excludes its own markers in its own .git)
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
ensure_exclude '.r3-lane-state/'
ensure_exclude 'mutants/'

# --- 1. the lane repository (WP-H.2: replaces the worktree + removal commit) ---
# An import branch that still exists means the lane worked here before and was
# neither merged nor dropped (or someone re-created the name): one lane, one
# setup, one branch.
if [ -e "$LANE_DIR" ]; then
    fail "$LANE_DIR already exists — close the old lane first: scripts/r3/close-lane.sh $LANE (after import and review)"
fi
if git_shared rev-parse --verify --quiet "$LANE_BRANCH" >/dev/null; then
    fail "'$LANE_BRANCH' already exists in $SHARED — finish its review (merge or drop, owner), delete the branch, then re-dispatch"
fi

# The audit and the build are build-lane-repo.sh's: it regenerates the audit
# through the report-only gate unless R3_AUDIT_MD names a reviewed one (never
# retyped, never copied from a lane — finding G-3), and it fails the build on
# any isolation FLAG. dispatch forwards its environment and does not
# duplicate the logic.
step "bash $R3_DISPATCH_DIR/build-lane-repo.sh $LANE"
if [ "$DRY" -eq 1 ]; then
    bash "$R3_DISPATCH_DIR/build-lane-repo.sh" --dry-run "$LANE" || exit 2
else
    bash "$R3_DISPATCH_DIR/build-lane-repo.sh" "$LANE" || exit 2
fi

# --- 1b. verify the built lane against the plan (WP-H.4, finding A-8's successor) -
# A-8 was a dispatch that silently skipped its removal. WP-H.2 turned the removal
# into a BUILD, so the same class now reads: a build that wrote no stub for the
# lane's own row, a lane whose tree drifted from its manifest, or files the plan
# never allowed — each would start a lane on a false premise, and the lane cannot
# see any of it. dispatch re-derives the plan (runbook row + audit + base tree)
# and REFUSES on any difference; it trusts nothing the builder said about itself.
# A single python pass over real files, one argv per fact: no nested
# `< <(printf …)` inside a loop, the stream shape that made A-8 intermittent on
# macOS /bin/bash 3.2.
# The allow-list literals must equal build-lane-repo.sh's (the drift check is
# tests/r3/test_dispatch_lane_verify.py::test_the_allow_list_in_both_scripts_stays_identical):
# a lane holding a file neither list explains is refused, so drift fails CLOSED.
step "verify the built lane against the row's plan (row stubs present, LANE.json consistent, nothing outside the allow-list, lane not empty/stubless)"
if [ "$DRY" -eq 0 ]; then
    verify_audit="${R3_AUDIT_MD:-${TMPDIR:-/tmp}/AUDIT-lane-$LANE.md}"
    if [ ! -r "$verify_audit" ]; then
        # disagreement #0: nothing to compare the tree with. Remove the tree first —
        # any disagreement leaves no half-trusted lane behind, audit-missing included.
        rm -rf "$LANE_DIR"
        fail "cannot verify the built lane: no audit to check it against (R3_AUDIT_MD unset and the build regenerated nothing at $verify_audit)"
    fi
    # The checker goes to a scratch FILE and runs as its own command: bash 3.2
    # cannot parse a heredoc inside a command substitution (backticks inside it
    # start an old-style substitution), and a checker that cannot run must
    # refuse, not bless.
    verify_script="${TMPDIR:-/tmp}/dispatch-lane-verify-$LANE.py"
    cat >"$verify_script" <<'PY'
"""Compare one built lane repository against the plan dispatch can see.

Facts come from the runbook row (argv, carried from $BASE), the audit file
(argument) and the lane itself (files + git ls-files). Anything the two disagree on is a line on stdout and a
non-zero exit; dispatch turns lines into a refusal.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

lane, lane_dir, base_sha, audit_md = sys.argv[1:5]
lane_root = Path(lane_dir)
problems: list[str] = []


def problem(msg: str) -> None:
    problems.append(msg)


def sha256(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


# the plan: what the audit calls Ported/Exposed (derived) and Clean, and the row.
derived: set[str] = set()
clean: set[str] = set()
for line in Path(audit_md).read_text(encoding="utf-8").splitlines():
    row = re.match(r"^\| `([^`]+)` \| (Ported|Exposed|Clean) \|", line)
    if not row:
        continue
    path, kind = row.group(1), row.group(2)
    if kind == "Clean":
        clean.add(path)
    elif path.startswith(("src/", "tests/")):
        derived.add(path)

row_paths = [part for part in sys.argv[5].splitlines() if part] if len(sys.argv) > 5 else []
derived_row = sorted(path for path in row_paths if path in derived)

manifest_path = lane_root / "LANE.json"
forbidden_path = lane_root / ".r3-forbidden"
if not manifest_path.is_file():
    print("LANE.json is missing from the built lane")
    raise SystemExit(1)
if not forbidden_path.is_file():
    print(".r3-forbidden is missing from the built lane")
    raise SystemExit(1)
try:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
except ValueError as exc:
    print(f"LANE.json does not parse: {exc}")
    raise SystemExit(1) from exc

if str(manifest.get("lane", "")) != lane:
    problem(f"LANE.json names lane {manifest.get('lane')!r}, dispatch built '{lane}'")
if str(manifest.get("base_sha", "")) != base_sha:
    problem(f"LANE.json base_sha {manifest.get('base_sha')!r} is not the base at {base_sha}")
if str(manifest.get("forbidden_sha256", "")) != (sha256(forbidden_path) or ""):
    problem("LANE.json forbidden_sha256 does not match the lane's .r3-forbidden")
listed = {
    line.split("#", 1)[0].strip()
    for line in forbidden_path.read_text(encoding="utf-8").splitlines()
    if line.split("#", 1)[0].strip()
}
if listed != derived:
    only_lane = sorted(listed - derived)
    only_audit = sorted(derived - listed)
    problem(
        ".r3-forbidden does not equal the audit's Ported/Exposed set "
        f"(lane only: {only_lane[:3]}, audit only: {only_audit[:3]})"
    )

# the row's derived modules: stubs, all of them, nothing else in their place.
STUB_MARK = "# Interface stub written by scripts/r3/build-lane-repo.sh"
if not derived_row:
    problem("the lane's row names no Ported/Exposed module of the audit: nothing to rebuild, refuse the dispatch")
for path in derived_row:
    target = lane_root / path
    if path.startswith("src/"):
        if not target.is_file():
            problem(f"{path}: the row's module has NO stub in the built lane")
        elif STUB_MARK not in target.read_text(encoding="utf-8", errors="replace"):
            problem(f"{path}: present but it is not the generated interface stub")
    elif target.exists():
        problem(f"{path}: the row's derived test body was copied into the lane")

# LANE.json against the tracked tree, file for file (symlinks land as links and
# are compared by their git mode, not their bytes).
files = manifest.get("files")
if not isinstance(files, dict):
    files = {}
tracked = subprocess.run(  # noqa: S603
    ["git", "-C", lane_dir, "ls-files", "--stage", "-z"],  # noqa: S607
    capture_output=True,
    text=True,
    check=False,
).stdout.split("\0")
symlink_entries: set[str] = set()
tracked_names: set[str] = set()
for entry in tracked:
    if not entry:
        continue
    meta_part, name = entry.split("\t", 1)
    tracked_names.add(name)
    if meta_part.split(" ", 1)[0] == "120000":
        symlink_entries.add(name)

for name in sorted(tracked_names):
    if name in {"LANE.json", ".r3-forbidden", ".r3-removal"}:
        continue
    if name in symlink_entries:
        continue
    want = files.get(name)
    if want is None:
        problem(f"{name}: tracked in the lane but the LANE.json manifest does not list it")
    elif sha256(lane_root / name) != want:
        problem(f"{name}: bytes differ from what LANE.json recorded (drift after the build)")
for name in sorted(files):
    if name not in tracked_names:
        problem(f"{name}: in the LANE.json manifest but not tracked by the lane's base commit")

# nothing outside the allow-list / the audit's Clean set / the stub paths.
allow = (
    "docs/spec docs/contract.md docs/corpus.md docs/provenance/contract-gate.md\n"
    "docs/spec/contract-pending.md docs/provenance/interface schema tests/corpus LIVE-CHECKS.md\n"
    "AGENTS.md .agents/skills pyproject.toml uv.lock conftest.py scripts/guard .claude\n"
    "opencode.json .opencode .pre-commit-config.yaml scripts/check_coverage.py"
).split()


def allowed(name: str) -> bool:
    if name == "LANE.json" or name in clean:
        return True
    if name in derived:
        return name.startswith("src/")  # the stub for a derived module is allowed to stand there
    return any(name == entry or name.startswith(entry + "/") for entry in allow)


for name in sorted(tracked_names):
    if not allowed(name):
        problem(f"{name}: outside the allow-list — not an audit Clean file, not a stub, not a build product")
for name in sorted(tracked_names & derived):
    target = lane_root / name
    if name.startswith("src/") and target.is_file() and STUB_MARK not in target.read_text(encoding="utf-8", errors="replace"):
        problem(f"{name}: a derived path holding something that is not the generated stub")
    if name.startswith("tests/") and target.exists():
        problem(f"{name}: a derived test body sits in the lane")

stubs = [name for name in tracked_names if name in derived and name.startswith("src/")]
if derived and not stubs:
    problem("the lane holds no interface stub at all: the build wrote an empty skeleton")
if len(tracked_names) < 5:
    problem(f"the lane holds only {len(tracked_names)} tracked files: a lane this small is a failed build")

for line in problems:
    print(line)
raise SystemExit(1 if problems else 0)
PY
    verify_base_sha="$(git_shared rev-parse "$BASE")"
    lane_problems="$(python3 "$verify_script" "$LANE" "$LANE_DIR" "$verify_base_sha" "$verify_audit" "$row_paths" 2>&1)"
    verify_rc="$?"
    if [ "$verify_rc" -ne 0 ]; then
        printf '%s\n' "$lane_problems" >&2
        rm -rf "$LANE_DIR"
        fail "the built lane disagrees with the plan ($(printf '%s\n' "$lane_problems" | grep -c .) problem(s) above) — $LANE_DIR removed, nothing is dispatched against it"
    fi
    rm -f "$verify_script" # verified: the scratch checker has served its purpose
fi

# --- 2. no target file is written into the lane (WP-H.3, finding A-7) ------------
# `.r3-targets` used to be the list the blocking gate scanned, and the red team
# replaced it from inside a live lane — `rm -f .r3-targets`, then a list of one
# prose file — and the gate judged what the lane had chosen (A-7). WP-H.3 rebuilt
# the gate to derive the judged set from the orchestrator's records (the runbook
# row, the hash-verified `.r3-forbidden`, and everything the imported branch
# changed under src/ and tests/), so the lane holds no gate input at all. A lane
# that wants its targets reads them from `LANE.json`: tracked, mode 444, the row
# the build was given, and gate.sh cross-checks the runbook row against it and
# refuses on a mismatch.

# --- 3. the orchestrator's state --------------------------------------------------
removal_sha=""
forbidden_sha=""
if [ "$DRY" -eq 0 ]; then
    removal_sha="$(git -C "$LANE_DIR" rev-parse HEAD)"
    forbidden_sha="$(sha256_of "$LANE_DIR/.r3-forbidden")"
    mkdir -p "$STATE_DIR"
    {
        echo "lane=$LANE"
        echo "repo=$LANE_DIR"
        echo "base_sha=$(git_shared rev-parse "$BASE")"
        echo "lane_commit=$removal_sha"
        echo "forbidden_sha256=$forbidden_sha"
        echo "prerewrite=$PREREWRITE"
    } >"$STATE_DIR/$LANE"
fi
step "record the lane in $STATE_DIR/$LANE"

# --- 4. the host start line -------------------------------------------------------
# CLEAN_ROOM is armed for THIS host only; anything else started in a shared
# checkout leaves it unset (patch 15 fails src/tests reads closed without a
# lane's .r3-forbidden — WP-G.2 review NIT-2).
mcp_empty='{"mcpServers":{}}'
echo ""
echo "dispatch: lane '$LANE' is set up as a separate repository. Start the host INSIDE $LANE_DIR."
echo "dispatch: the repository holds no derived body of any lane and one commit — there is"
echo "          nothing in it to read even if a guard is switched off (WP-H.2, A-1 … A-4)."
echo "dispatch: (measured) Claude Code 2.1.280: --strict-mcp-config and --mcp-config exist; its"
echo "          sandbox block (patch 17) wraps BASH commands only — Read/Edit/MCP/hooks run"
echo "          outside it and are covered by patch 07/17's deny rules and the mcp__.* hook."
echo "          Nested sandbox-exec profiles work on this host (measured rc=0), so the profile"
echo "          below may also wrap claude when the window runs without patch 17's sandbox block:"
echo ""
echo "  cd \"$LANE_DIR\" && \\"
echo "  env CLEAN_ROOM=1 R3_FORBIDDEN_SHA256=${forbidden_sha:-<.r3-forbidden sha256>} R3_REMOVAL=${removal_sha:-<the lane base commit>} R3_PREREWRITE=$PREREWRITE \\"
echo "  claude --strict-mcp-config --mcp-config '$mcp_empty'"
echo ""
echo "dispatch: OpenCode equivalent (measured 2.2.0: no --strict-mcp-config flag and no sandbox"
echo "          block exist; patch 17 denies the user-level MCP tools in opencode.json, the"
echo "          preflight must print no connected server from 'opencode mcp list', and the whole"
echo "          host runs inside the Seatbelt profile, which covers its bash AND its file tools;"
echo "          the profile comes from the orchestrator's tree, which the lane cannot rewrite):"
echo ""
echo "  cd \"$LANE_DIR\" && \\"
echo "  env CLEAN_ROOM=1 R3_FORBIDDEN_SHA256=${forbidden_sha:-<.r3-forbidden sha256>} R3_REMOVAL=${removal_sha:-<the lane base commit>} R3_PREREWRITE=$PREREWRITE \\"
echo "  bash \"$R3_DISPATCH_DIR/sandbox-run.sh\" '$LANE' -- opencode"
echo ""
echo "dispatch: non-lane runs (reviewer, gate agent, anything in a shared checkout): leave"
echo "          CLEAN_ROOM UNSET — with it set, a checkout without .r3-forbidden denies"
echo "          every src/ and tests/ read (patch 15, WP-G.2 review NIT-2)."
echo ""
echo "dispatch: when the lane reports done, bring it back, then run the blocking gate"
echo "          OUTSIDE any sandbox (WP-H.3: the gate scans the imported branch):"
echo "          scripts/r3/import-lane.sh $LANE && scripts/r3/dispatch.sh --gate $LANE"
echo "dispatch: after review, bring the work back and remove the tree:"
echo "          scripts/r3/import-lane.sh $LANE   # refuses patches outside the row"
echo "          scripts/r3/close-lane.sh $LANE    # after the owner merged or dropped it"
