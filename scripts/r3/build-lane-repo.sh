#!/usr/bin/env bash
# WP-H.2: build one R.3 lane as a FRESH SEPARATE REPOSITORY that never
# contained derived code (red-team findings A-1 … A-4, A-17; the design is
# docs/rework/prompts/WP-H.2-clean-room-lane-repository.md).
#
# This is the ORCHESTRATOR's script, like dispatch.sh: it reads the reference
# side (through the audit and the pre-rewrite pin) to decide what is derived,
# and it must run outside any sandbox and outside the lane. A lane host never
# calls it and never reads the reference — by construction, because the lane
# repository it gets holds nothing to find:
#
#   1. refuse to build when the orchestrator's checkout or the lanes root is
#      in a state that recreates a finding this package closes
#      (core.bare flipped, the lanes root inside ~/github or under a path
#      named after the reference project (A-17), the lane already present,
#      the lane not a row of the runbook table, a Ported/Exposed src module
#      with no interface snapshot — the stub would be nothing);
#   2. export the base commit of the orchestrator's checkout (a
#      `git archive` into scratch, so a dirty shared working tree can never
#      leak into a lane), and copy ONLY the allow-list into
#      `$R3_LANES/<lane>/` — with `cp -pP`, so a symlink is landed as the
#      link itself (the base tree carries the `.claude/skills` directory
#      symlink; plain `cp -p` dies on it, round-2 finding R2-1) and a
#      broken symlink is refused, never dereferenced or skipped: the clean inputs (specs, contract, corpus docs,
#      schemas, corpus vectors, LIVE-CHECKS, AGENTS.md, skills, packaging,
#      guard, agent config, the committed interface snapshot) plus every
#      file the audit classifies Clean. Nothing else: no `legacy/`, no
#      Ported/Exposed body of ANY lane (A-1/A-2: not even a sibling's), no
#      `dist/`, no `.git`, no `docs/rework/` (the reports name old-project
#      paths), nothing not on the allow-list;
#   3. write, for every Ported/Exposed module under `src/` of EVERY lane,
#      the interface stub only — the committed `stubgen` output from
#      `docs/provenance/interface/` rendered as an importable `.py` whose
#      every function body raises NotImplementedError and whose every
#      module-level constant is BOUND: a snapshot that carries a value
#      keeps it verbatim, a bare annotation binds a placeholder sentinel
#      of the annotated type (0 for int, "" for str, frozenset() for
#      frozenset[...], None when the type is a stub-only name) — so
#      `import aioloxone` and every stubbed module import resolve in a
#      built lane (finding R2-3: a bare `CONTRACT_VERSION: int` bound
#      nothing and the package was unimportable). Stub-only imports that
#      do not exist at runtime (`from _typeshed import ...`) are dropped.
#      (Stated deviation: the stub source is the committed snapshot, not
#      a fresh `stubgen` run, because that output is the snapshot's bytes
#      and the snapshot is the interface the gate is bound to — RUN-R.3
#      Step 1. `interface_snapshot.py --check` in the lane still proves
#      currency.);
#   4. write `.r3-forbidden` (every Ported/Exposed `src/` and `tests/` path
#      in the audit — the guards' deny list, unchanged), `LANE.json` (lane,
#      base sha, every file with its sha256, the row's target paths), and
#      the repository's ONE commit `lane base (<lane>, from <main sha>)`;
#      then `.r3-removal` (that commit: in a repository whose first commit
#      is the base there is no earlier tree, and the guard's revision rule
#      keeps every history read vacuous rather than merely denied);
#      `chmod 444` all three markers and `LANE.json`, and keep the markers
#      out of `git status` through the lane repository's own
#      `.git/info/exclude` — `LANE.json` is tracked on purpose, so any
#      edit shows in `git diff` as well as in the mode (closes the A-7
#      class of tampering for the file that says what the lane is);
#   5. run the isolation checks and FAIL the build (never warn), removing
#      the half-built lane:
#        - no path `.r3-forbidden` lists exists in the lane; no `legacy/`,
#          `dist/` or `docs/rework/`; `.git` is a real directory, not a
#          gitfile (the lane is no worktree of anything);
#        - no lane file is byte-identical to any Ported/Exposed file of
#          `aioloxone@<pre-rewrite pin>`, and none shares winnowed
#          fingerprints with one. The fingerprint rule is TIERED by the
#          audit's own classification (round-2 calibration; the flat
#          0 %-exact rule made every real-tree build unbuildable — the
#          review measured four legitimate Clean files flagging):
#            * Ported/Exposed paths (the generated stubs) keep the
#              strict rule: any exact hit, or a shape share above the
#              gate threshold, flags;
#            * every other lane .py — the audit's Clean rows and the
#              bootstrap/packaging the audit never classifies at all
#              (scripts/guard/**, .agents/skills/**, conftest.py) —
#              flags on the gate's own continuity unit: a run of
#              sim.WINDOW (8) consecutive winnowed fingerprints shared
#              with the pin. A body copy (byte- or rename-identical)
#              produces runs far above 8; isolated boilerplate windows
#              do not. Measured on the real tree, all four flagged
#              files are isolated windows: scripts/guard/_policy.py
#              exact 0.03 % (1 hit, longest run 1), tests/corpus/
#              test_a3_framing_tables.py shape 1.10 % (3 hits, run 3),
#              tests/test_contract.py exact 0.21 % / shape 2.69 %
#              (runs 1/4), tests/test_schema.py shape 2.11 % (3 hits,
#              run 3). Thresholds and masks are similarity.py's own
#              (SHARE_MAX, allow-list, interface mask) — no new number
#              except reusing WINDOW; byte identity still rules every
#              lane file of any class, so a planted byte-identical body
#              never passes under a Clean path. Residual, stated: a
#              rename-near-copy shorter than 8 winnowed fingerprints
#              under a Clean-classified path is below what this scan
#              refuses — it is the same sub-window the gate itself
#              reports as "not scannable"; the audit and the row-scope
#              import refusal still stand between a body and a lane.
#        - `git rev-list --all --count` is 1 and every object in the lane's
#          object store is reachable from that commit (A-4: no history to
#          `git show HEAD~1:`);
#        - no symlink in the lane repository points outside it.
#
# Usage:
#   scripts/r3/build-lane-repo.sh <lane>            # build (writes)
#   scripts/r3/build-lane-repo.sh --dry-run <lane>  # print the plan, write nothing
#
# Configuration (all defaults are the R.3 layout on the owner's machine):
#   R3_SHARED     the orchestrator's checkout (default ~/github/aioloxone)
#   R3_BASE_REF   the ref lanes are built from (default main)
#   R3_LANES      the lanes root (default ~/r3-lanes — OUTSIDE ~/github)
#   R3_AUDIT_MD   read the classification from this audit instead of
#                 regenerating one through the report-only gate (tests, and
#                 a re-build whose audit was already reviewed; --dry-run
#                 without it plans from the committed docs/provenance/AUDIT.md)
#   R3_PREREWRITE the pin the isolation scan measures against (default: the
#                 committed docs/provenance/prerewrite-rev)
#
# Bash 3.2 (the macOS /bin/bash the red team measured): no process
# substitution inside loops — A-8's empty-removal bug class cannot recur
# here; the audits are parsed through grep/awk over real files instead.
set -uo pipefail

# Drop the git plumbing a hook or a wrapper may have exported before any git
# call below (finding G-14: a leaked GIT_DIR flipped core.bare twice).
for _blr_gp in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX GIT_COMMON_DIR \
    GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE GIT_SPARSE_CHECKOUT; do
    unset "$_blr_gp"
done
unset _blr_gp

usage() {
    # Lines 2..the set line: robust against rewording of the header's first
    # line (a sed range keyed to that wording broke on any title edit).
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
            echo "build-lane-repo: unknown option: $1 (try --help)" >&2
            exit 2
            ;;
        *)
            [ -z "$LANE" ] || { echo "build-lane-repo: one lane per run, got '$LANE' and '$1'" >&2; exit 2; }
            LANE="$1"
            ;;
    esac
    shift
done
[ -n "$LANE" ] || { echo "build-lane-repo: usage: build-lane-repo.sh [--dry-run] <lane>" >&2; exit 2; }

SHARED="${R3_SHARED:-$HOME/github/aioloxone}"
[ -d "$SHARED" ] || { echo "build-lane-repo: no orchestrator checkout at ${SHARED} (set R3_SHARED)" >&2; exit 2; }
SHARED="$(cd "$SHARED" && pwd -P)"
BASE="${R3_BASE_REF:-main}"
LANES_ROOT="${R3_LANES:-$HOME/r3-lanes}"
LANE_DIR="${LANES_ROOT}/${LANE}"
RUNBOOK_REL="docs/rework/queue/RUN-R.3.md"

# Where this script lives (the orchestrator's tree): the similarity module
# and the allow-list the isolation scan reuses are resolved from here, never
# from the half-built lane.
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
PROVENANCE_DIR="$SELF_DIR/../provenance"

say() { echo "build-lane-repo: $*"; }
step() {
    if [ "$DRY" -eq 1 ]; then echo "DRY  $*"; else echo "RUN  $*"; fi
}
fail() {
    echo "build-lane-repo: REFUSED: $*" >&2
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

# fold_case <text> — lower-case a string for name comparisons (the fold the
# guards use: APFS may open a path under another case).
fold_case() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

# The python the isolation scan runs on: similarity.py needs tomllib (>= 3.11).
# The orchestrator's machine may hold an older /usr/bin/python3, so fall back
# to the project venv through `uv run --no-sync`. Tests pin the interpreter
# explicitly with R3_LANE_PYTHON.
R3_PY="${R3_LANE_PYTHON:-python3}"
if "$R3_PY" -c 'import tomllib' >/dev/null 2>&1; then
    lane_python() { "$R3_PY" - "$@"; }
elif command -v uv >/dev/null 2>&1 && (cd "$SHARED" && uv run --no-sync python -c 'import tomllib' >/dev/null 2>&1); then
    lane_python() { (cd "$SHARED" && uv run --no-sync python - "$@"); }
else
    fail "no python with tomllib (>= 3.11): set R3_LANE_PYTHON or run where the project venv resolves"
fi

# --- 0. refusal checks -------------------------------------------------------

bare="$(git_shared config --bool --get core.bare 2>/dev/null)" || bare="<unset>"
if [ "$bare" != "false" ]; then
    fail "core.bare is '${bare}' in $SHARED, not false — a leaked GIT_DIR flipped it (finding G-14); repair the common config before building anything"
fi

# The lanes root must live outside ~/github (the red team's A-17 trees all
# sat in or beside it), and never under a path containing the reference
# project's name (the guards judge a path by that name; a lane under one
# would deny its own host at every step, finding G-16 in reverse).
lanes_fold="$(fold_case "$LANES_ROOT")"
case "/$lanes_fold/" in
    */github/* | */github/)
        fail "the lanes root $LANES_ROOT sits under a 'github' directory — lane repositories live outside it (A-17, A-1: ~/github holds the shared checkout and the reference); set R3_LANES outside it (default ~/r3-lanes)"
        ;;
esac
case "$lanes_fold" in
    *pyloxone*)
        fail "the lanes root $LANES_ROOT contains the reference project's name — a lane must never live under such a path; choose another R3_LANES"
        ;;
esac
lane_dir_fold="$(fold_case "$LANE_DIR")"
case "/$lane_dir_fold/" in
    */github/*)
        fail "the lane path $LANE_DIR sits under a 'github' directory (A-17); it must be outside it"
        ;;
esac
case "$lane_dir_fold" in
    *pyloxone*)
        fail "the lane path $LANE_DIR contains the reference project's name; a lane may not live under such a path"
        ;;
esac
case "$LANE_DIR/" in
    "$SHARED"/*)
        fail "the lane path $LANE_DIR is inside the orchestrator's checkout $SHARED — a lane repository is a separate repository outside it (A-1: nothing shared may hold it)"
        ;;
esac

if [ -e "$LANE_DIR" ]; then
    fail "$LANE_DIR already exists — close the old lane first: scripts/r3/close-lane.sh $LANE (after import and review)"
fi

# The lane must be a row of the runbook's lane table (the same shape
# tests/provenance/test_r3_lanes.py pins). Read from the BASE ref, not from a
# possibly dirty working tree.
lane_row="$(git_shared show "$BASE:$RUNBOOK_REL" 2>/dev/null | awk -v lane="$LANE" '
    $0 ~ "^[|][ \t]*[0-9]+[ \t]*[|][ \t]*`" lane "`[ \t]*[|]" { print; exit }')"
if [ -z "$lane_row" ]; then
    fail "'$LANE' is not a lane of the table in $RUNBOOK_REL at $BASE"
fi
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
[ -n "$row_paths" ] || fail "lane '$LANE' owns no src/ or tests/ paths in its row — fix the row, do not build an empty lane"

BASE_SHA="$(git_shared rev-parse "$BASE" 2>/dev/null)" || fail "cannot resolve $BASE in $SHARED"
PREREWRITE="${R3_PREREWRITE:-$(git_shared show "$BASE:docs/provenance/prerewrite-rev" 2>/dev/null | tr -d '[:space:]')}"
[ -n "$PREREWRITE" ] || fail "no pre-rewrite rev: docs/provenance/prerewrite-rev is absent from $BASE and R3_PREREWRITE is unset"
git_shared cat-file -e "${PREREWRITE}^{commit}" 2>/dev/null || fail "the pre-rewrite pin ${PREREWRITE} is not a commit in $SHARED — the isolation scan has nothing to measure against"

# --- 1. the audit: what is derived, what is Clean ------------------------------
# The full classification (not just the deny list): the Clean rows are copy
# input, the Ported/Exposed rows are what no lane may ever hold. Regenerated
# through the report-only gate unless R3_AUDIT_MD names a reviewed audit —
# never retyped, never copied from a lane (finding G-3).
if [ -n "${R3_AUDIT_MD:-}" ]; then
    AUDIT_MD="$R3_AUDIT_MD"
    step "classify from R3_AUDIT_MD=$AUDIT_MD"
elif [ "$DRY" -eq 1 ]; then
    AUDIT_MD="${TMPDIR:-/tmp}/lane-audit-$LANE-planned.md"
    git_shared show "$BASE:docs/provenance/AUDIT.md" >"$AUDIT_MD" 2>/dev/null ||
        fail "no committed docs/provenance/AUDIT.md at $BASE to plan from (set R3_AUDIT_MD)"
    step "DRY plans from the committed AUDIT.md at $BASE; a real build regenerates the audit through the report-only gate"
else
    gate_json="${TMPDIR:-/tmp}/gate-lane-$LANE"
    AUDIT_MD="${TMPDIR:-/tmp}/AUDIT-lane-$LANE.md"
    step "PROVENANCE_JSON_DIR=$gate_json uv run --no-sync scripts/provenance/run_gate.sh"
    step "uv run --no-sync python scripts/provenance/audit.py --similarity … --citations … --targets src tests --out $AUDIT_MD"
    (cd "$SHARED" && PROVENANCE_JSON_DIR="$gate_json" uv run --no-sync scripts/provenance/run_gate.sh >/dev/null) ||
        fail "the report-only gate run failed: fix the gate before building (it classifies the lane)"
    (cd "$SHARED" && uv run --no-sync python scripts/provenance/audit.py \
        --similarity "$gate_json/similarity.json" \
        --citations "$gate_json/citations.json" \
        --targets src tests --out "$AUDIT_MD") ||
        fail "audit.py failed: the lane's classification would not be evidence"
fi
[ -r "$AUDIT_MD" ] || fail "no readable audit at $AUDIT_MD"

# derived = every Ported/Exposed path under src/ and tests/ (any lane);
# clean   = every Clean path that exists in the base tree (bootstrap,
# packaging, test infrastructure) — Gate-class files are not Clean and are
# not copied: scripts/provenance/** is not on the allow-list and stays in
# the orchestrator's tree (the lane's gate runs its own copies through the
# allow-listed paths the runbook's gate block names — the orchestrator's
# gate for the verdict is dispatch.sh --gate, WP-H.3).
derived_list="${TMPDIR:-/tmp}/lane-derived-$LANE.txt"
clean_list="${TMPDIR:-/tmp}/lane-clean-$LANE.txt"
grep -E '^\| `(src|tests)/[^`]+` \| (Ported|Exposed) \|' "$AUDIT_MD" |
    sed -E 's/^\| `([^`]+)`.*/\1/' | sort -u >"$derived_list" || true
grep -E '^\| `[^`]+` \| Clean \|' "$AUDIT_MD" |
    sed -E 's/^\| `([^`]+)`.*/\1/' | sort -u >"$clean_list" || true

# --- 2. the allow-list ---------------------------------------------------------
# Directories and files from the package prompt, plus every Clean audit file.
# Expanded against the base tree, then filtered: anything the audit calls
# Ported/Exposed is dropped (the explicit `tests/corpus/**` allow-list
# entry may still reach a Ported vector's meta.json — the audit decides).
allow_dirs="docs/spec docs/contract.md docs/corpus.md docs/provenance/contract-gate.md
docs/spec/contract-pending.md docs/provenance/interface schema tests/corpus LIVE-CHECKS.md
AGENTS.md .agents/skills pyproject.toml uv.lock conftest.py scripts/guard .claude opencode.json
.opencode .pre-commit-config.yaml scripts/check_coverage.py"

file_list="${TMPDIR:-/tmp}/lane-files-$LANE.txt"
plan_list="${TMPDIR:-/tmp}/lane-plan-$LANE.txt"
: >"$file_list"
{
    # allow-list files (single paths; directories are expanded below)
    for entry in $allow_dirs; do
        printf '%s\n' "$entry"
    done
    cat "$clean_list"
} | sort -u >"$plan_list"

tree_listing="${TMPDIR:-/tmp}/lane-tree-$LANE.txt"
git_shared ls-tree -r --name-only "$BASE" >"$tree_listing" || fail "git ls-tree $BASE failed"

while IFS= read -r entry; do
    [ -n "$entry" ] || continue
    if grep -qxF "$entry" "$tree_listing"; then
        # an exact file on the allow-list
        printf '%s\n' "$entry" >>"$file_list"
    else
        # a directory on the allow-list: every base-tree path under it
        awk -v prefix="$entry/" 'index($0, prefix) == 1' "$tree_listing" >>"$file_list" || true
    fi
done <"$plan_list"
sort -u "$file_list" -o "$file_list"

# drop everything the audit calls Ported/Exposed (and LANE.json's own name,
# should a base tree ever carry one). An empty derived list skips the filter:
# grep with an empty -f file is not a portably-trustworthy "match nothing".
if [ -s "$derived_list" ]; then
    grep -vxF -f "$derived_list" "$file_list" >"${file_list}.filtered" ||
        { rm -f "${file_list}.filtered"; fail "the allow-list/derived filter failed — refusing to copy unfiltered"; }
    mv "${file_list}.filtered" "$file_list"
fi
grep -qx 'LANE.json' "$file_list" && fail "LANE.json exists at $BASE — it is a build product, not a repository file"

n_files=$(wc -l <"$file_list" | tr -d ' ')
# a required allow-list entry missing from the base tree is a broken build,
# not a lane that quietly starts without its spec or its guards
for required in docs/spec docs/contract.md docs/provenance/interface schema AGENTS.md \
    pyproject.toml uv.lock LIVE-CHECKS.md scripts/guard scripts/check_coverage.py conftest.py; do
    awk -v p="$required" '$0 == p || index($0, p "/") == 1 { found = 1; exit } END { exit !found }' "$file_list" ||
        fail "the allow-list entry '$required' resolves to nothing at $BASE — the lane would lack a clean input it must have"
done
say "lane '$LANE', base '$BASE' ($(printf '%.12s' "$BASE_SHA")), shared '$SHARED', lane dir '$LANE_DIR'"
say "allow-list resolves to $n_files file(s); $(( $(wc -l <"$derived_list" | tr -d ' ') )) derived file(s) excluded and stubbed"

# --- 3. interface stub coverage ------------------------------------------------
# Every Ported/Exposed src module needs its committed snapshot .pyi, or the
# stub we would write is nothing and imports would not resolve.
missing_stubs=""
while IFS= read -r derived; do
    case "$derived" in
        src/*) ;;
        *) continue ;;
    esac
    stub_rel="docs/provenance/interface/${derived#src/}"
    stub_rel="${stub_rel%.py}.pyi"
    if ! grep -qxF "$stub_rel" "$tree_listing"; then
        missing_stubs="${missing_stubs}${derived} -> ${stub_rel}"$'\n'
    fi
done <"$derived_list"
if [ -n "$missing_stubs" ]; then
    fail "no interface snapshot for: $(printf '%s' "$missing_stubs" | tr '\n' ' ') — regenerate docs/provenance/interface (interface_snapshot.py) before building; an unstubbled module is either a leak or a dead import"
fi

if [ "$DRY" -eq 1 ]; then
    step "export $BASE into scratch, copy $n_files file(s) into $LANE_DIR"
    step "write interface stubs for every Ported/Exposed src module (from docs/provenance/interface)"
    step "write .r3-forbidden (every derived src/tests path of every lane), LANE.json, the one commit 'lane base ($LANE, from $BASE_SHA)', then .r3-removal"
    step "chmod 444 .r3-forbidden .r3-removal LANE.json; exclude the markers via the lane repository's .git/info/exclude"
    step "isolation: forbidden paths absent; no byte- or fingerprint hit vs $PREREWRITE; one commit; every object reachable; no outside symlink; no legacy/ dist/ docs/rework/ .git gitfile"
    echo ""
    echo "build-lane-repo: dry-run: the plan above, written nowhere outside $TMPDIR"
    exit 0
fi

# --- 4. build the lane repository ----------------------------------------------
WORK="${TMPDIR:-/tmp}/lane-build-$LANE.$$"
trap 'rm -rf "$WORK"' EXIT
export_dir="$WORK/export"
mkdir -p "$export_dir" "$LANE_DIR" || fail "cannot create $LANE_DIR"
if ! (git_shared archive "$BASE" | tar -xC "$export_dir"); then
    rm -rf "$LANE_DIR"
    fail "git archive $BASE failed — nothing was built"
fi

say "copying the allow-list (no derived body, of any lane)"
while IFS= read -r rel; do
    [ -n "$rel" ] || continue
    src="$export_dir/$rel"
    [ -e "$src" ] || [ -L "$src" ] || continue
    mkdir -p "$(dirname "$LANE_DIR/$rel")"
    if [ -L "$src" ] && [ ! -e "$src" ]; then
        rm -rf "$LANE_DIR"
        fail "copy of $rel failed (broken symlink: the lane may never hold a link to a missing file)"
    fi
    # -P lands a symlink as the link itself: the base tree carries the
    # .claude/skills DIRECTORY symlink, which plain `cp -p` refuses (a
    # directory is not copied) and dereferencing would falsify check (d).
    if ! cp -pP "$src" "$LANE_DIR/$rel"; then
        rm -rf "$LANE_DIR"
        fail "copy of $rel failed"
    fi
done <"$file_list"

say "writing interface stubs (snapshot bytes, bound constants, NotImplementedError bodies)"
stub_list="$WORK/stubs.txt"
: >"$stub_list"
lane_python "$derived_list" "$export_dir/docs/provenance/interface" "$LANE_DIR" "$stub_list" <<'PY' || { rm -rf "$LANE_DIR"; fail "stub writing failed"; }
import ast, builtins, pathlib, sys

derived_list, interface_dir, lane, stub_list = (pathlib.Path(p) for p in sys.argv[1:5])
RAISE = "raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')"
HEADER = [
    "# Interface stub written by scripts/r3/build-lane-repo.sh (WP-H.2). The",
    "# implementation is absent by design: this repository never held a derived",
    "# body (WP-R R.3, red-team A-1/A-2). Signatures are the committed snapshot",
    "# bytes; module-level constants bind a placeholder sentinel of their type",
    "# (values the snapshot carries are kept verbatim) so package imports",
    "# resolve; every function body raises so a stale cross-lane import fails",
    "# loudly instead of answering None. Imports the snapshot needs only for",
    "# annotations may sit under TYPE_CHECKING to keep the stub import graph",
    "# acyclic (round 2: the snapshot import set is a superset of what the",
    "# real modules execute at runtime, and that superset cycles). ruff: noqa",
    "",
    "from __future__ import annotations",
    "",
]

# A bare module-level annotation in a snapshot binds nothing, so a copied
# Clean module that imports the name fails to import (round-2 finding R2-3:
# ImportError: CONTRACT_VERSION). Bind a placeholder sentinel of the
# annotated type instead; values the snapshot itself carries are kept.
_SENTINELS = {
    "int": "0", "float": "0.0", "str": "''", "bool": "False", "bytes": "b''",
    "list": "[]", "tuple": "()", "dict": "{}", "set": "set()", "frozenset": "frozenset()",
    "None": "None", "NoneType": "None", "Incomplete": "None",
}

def sentinel(annotation):
    """Return (placeholder literal, known-type) for one annotation text."""
    text = annotation.strip()
    while text.startswith(("Final[", "ClassVar[")):
        text = text[text.index("[") + 1 : -1].strip()
    head = text.split("[", 1)[0].strip()
    return (_SENTINELS.get(head, "None"), head in _SENTINELS)

def constant_lines(body):
    """Module-level bare annotations of *body*, rendered as bound stub lines."""
    replacements = {}
    try:
        tree = ast.parse(body)
    except SyntaxError as exc:
        print(f"build-lane-repo: snapshot does not parse: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and node.value is None and isinstance(node.target, ast.Name):
            annotation = ast.get_source_segment(body, node.annotation) or "object"
            value, known = sentinel(annotation)
            suffix = "" if known else f"  # stub placeholder: {annotation.split('[')[0]} has no runtime value"
            replacements[node.lineno] = f"{node.target.id}: {annotation} = {value}{suffix}"
    return replacements

def enum_members(body):
    """Class-body members assigned ``...`` in the snapshot: they BREAK class
    creation at import (TypeError: Ellipsis is not a string, round-2 real-tree
    finding on AuthState.TOKEN_CHECK). Bind a placeholder literal of the
    enumerated type: 0 for IntEnum, '' for StrEnum/str, '' otherwise."""
    replacements = {}
    try:
        tree = ast.parse(body)
    except SyntaxError:
        return replacements
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        bases = {b.id if isinstance(b, ast.Name) else getattr(b, "attr", "") for b in node.bases}
        zero = any(b.endswith("IntEnum") for b in bases)
        for stmt in node.body:
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1  # multi-target lines stay verbatim: never seen, never mangled
                and isinstance(stmt.value, ast.Constant)
                and stmt.value.value is Ellipsis
            ):
                target = ast.get_source_segment(body, stmt.targets[0]) or "NAME"
                sentinel = "0" if zero else "''"
                replacements[stmt.lineno] = f"{target} = {sentinel}  # stub placeholder: snapshot binds ... (WP-H.2)"
    return replacements

def unbound(lines, extra=frozenset()):
    """Names the rendered stub EVALUATES but never binds — dataclass field
    defaults like ``field(default=_EMPTY)``, where the snapshot omitted the
    private constant it references. Each gets a placeholder so the module
    imports (round 2: NameError: _EMPTY made every stubbed import fail)."""
    try:
        tree = ast.parse("\n".join(lines))
    except SyntaxError:
        return []
    defined = set(dir(builtins))
    used = set()

    def walk_eval(node):  # the import-time-evaluated region: same scope rules both ways
        if not isinstance(node, ast.AST):
            return  # class keywords/bases lists carry None entries
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            defined.update(alias.asname or alias.name.split(".")[0] for alias in node.names)
            return
        if isinstance(node, ast.If) and getattr(node.test, "id", "") == "TYPE_CHECKING":
            return  # never executed
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defined.add(node.name)
            for sub in [*node.decorator_list, *node.args.defaults, *node.args.kw_defaults]:
                walk_eval(sub)  # decorators/defaults evaluate at import; the body does not
            return
        if isinstance(node, ast.ClassDef):
            defined.add(node.name)
            for sub in [*node.decorator_list, *node.bases, *node.keywords]:
                walk_eval(sub)
            for child in node.body:  # the class body executes at import
                walk_eval(child)
            return
        if isinstance(node, ast.Name):
            used.add(node.id)
            return
        if isinstance(node, ast.Assign):
            for target in node.targets:
                defined.update(n.id for n in ast.walk(target) if isinstance(n, ast.Name))
        if isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            defined.update(n.id for n in ast.walk(node.target) if isinstance(n, ast.Name))
        if isinstance(node, ast.ExceptHandler) and node.name:
            defined.add(node.name)
        for field_name, value in ast.iter_fields(node):
            if field_name in SKIP_FIELDS:
                continue  # annotations are strings under `from __future__ import annotations`
            for child in value if isinstance(value, list) else [value]:
                if isinstance(child, ast.AST):
                    walk_eval(child)

    walk_eval(tree)
    used.discard("__all__")  # a list literal, not an evaluation
    used |= {name for name in extra if name not in used}
    return [
        f"{name}: object = None  # stub placeholder: snapshot references it but binds nothing (WP-H.2)"
        for name in sorted(used - defined)
    ]

def render(body):
    """Snapshot bytes to stub lines: bound constants, raising bodies, the
    stub-only typing package dropped and its names bound to sentinels here
    (``_typeshed`` is absent at runtime), and its runtime-position use
    ``field(default_factory=Incomplete)`` replaced by the trivially
    constructible ``dict`` (a stub never answers values)."""
    constants = constant_lines(body)
    enums = enum_members(body)
    out = []
    for number, raw in enumerate(body.splitlines(), start=1):
        stripped = raw.strip()
        if stripped == "from __future__ import annotations":
            continue  # the header carries it once
        if stripped.startswith(("from _typeshed import", "import _typeshed")):
            continue
        if number in constants:
            out.append(constants[number])
            continue
        if number in enums:
            out.append(raw[: len(raw) - len(raw.lstrip())] + enums[number])
            continue
        if "default_factory=Incomplete" in raw:
            raw = raw.replace("default_factory=Incomplete", "default_factory=dict")
        if stripped == "...":
            out.append(raw[: len(raw) - len(raw.lstrip())] + RAISE)
            continue
        first = stripped.split(" ", 1)[0]
        if stripped.endswith(": ...") and first in ("def", "async"):
            out.append(raw[: -len("...")] + RAISE)
        else:
            # class X: ... and every declaration line stay exactly the snapshot
            out.append(raw)
    return out

# --- stub import graph: annotation-only package imports move to
# TYPE_CHECKING until the graph is acyclic, so every stub module imports
# (round 2: structure.model <-> structure.index cycled in the snapshots).

SKIP_FIELDS = {"annotation", "returns", "type_comment", "type_params"}

def runtime_names(tree):
    """Names the module body evaluates at runtime — everything except
    annotation subtrees, import statements and TYPE_CHECKING blocks."""
    names = set()

    def walk(node):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return
        if isinstance(node, ast.If) and getattr(node.test, "id", "") == "TYPE_CHECKING":
            return
        for field_name, value in ast.iter_fields(node):
            if field_name in SKIP_FIELDS:
                continue
            for item in value if isinstance(value, list) else [value]:
                if isinstance(item, ast.AST):
                    walk(item)
        if isinstance(node, ast.Name):
            names.add(node.id)

    walk(tree)
    return names

def exported(body):
    """Names in the module's ``__all__``: they must stay bound at runtime."""
    try:
        tree = ast.parse(body)
    except SyntaxError:
        return set()
    return {
        element.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)
        and isinstance(node.value, (ast.List, ast.Tuple))
        for element in node.value.elts
        if isinstance(element, ast.Constant) and isinstance(element.value, str)
    }

def edges(mod_parts, body):
    """Package-internal import edges of one snapshot: dotted target, the exact
    source line, and whether every name it brings in is annotation-only."""
    tree = ast.parse(body)
    keep = runtime_names(tree) | exported(body)
    found = []
    for node in tree.body:
        if node.col_offset != 0:
            continue
        text = ast.get_source_segment(body, node)
        if text is None:
            continue
        if isinstance(node, ast.ImportFrom):
            base = mod_parts[: len(mod_parts) - node.level] if node.level else []
            target = ".".join([*base, *(node.module or "").split(".")])
            aliased = any(alias.asname is not None for alias in node.names)
            needed = aliased or any(alias.name in keep for alias in node.names)
        elif isinstance(node, ast.Import):
            target = node.names[0].name
            aliased = any(alias.asname is not None for alias in node.names)
            needed = aliased or any(alias.name.split(".")[0] in keep for alias in node.names)
        else:
            continue
        found.append({"target": target, "text": text, "prunable": not needed, "pruned": False})
    return found

def find_cycle(graph):
    """One cycle among unpruned edges of *graph*, as a list of edge dicts."""
    WHITE, GRAY, BLACK = 0, 1, 2
    colour = dict.fromkeys(graph, WHITE)
    trail = []

    def visit(node):
        colour[node] = GRAY
        for edge in graph[node]:
            nxt = edge["target"]
            if nxt not in graph or edge["pruned"]:
                continue
            if colour[nxt] == GRAY:
                return [*trail, edge]
            if colour[nxt] == WHITE:
                trail.append(edge)
                hit = visit(nxt)
                if hit:
                    return hit
                trail.pop()
        colour[node] = BLACK
        return None

    for start in graph:
        if colour[start] == WHITE:
            hit = visit(start)
            if hit:
                return hit
    return None

modules = {}  # dotted module name -> rendered lines, edges, destination
for line in derived_list.read_text(encoding="utf-8").splitlines():
    if not line.startswith("src/"):
        continue
    stub = interface_dir / (line[len("src/") : -len(".py")] + ".pyi")
    if not stub.is_file():
        print(f"build-lane-repo: stub source missing: {stub}", file=sys.stderr)
        raise SystemExit(1)
    body = stub.read_text(encoding="utf-8")
    parts = line[: -len(".py")].split("/")
    modules[".".join(parts)] = {
        "body": body,
        "lines": render(body),
        "edges": edges(parts, body),
        "target": lane / line,
    }

graph = {name: mod["edges"] for name, mod in modules.items()}
for pkg_name in [name for name in graph if name.endswith(".__init__")]:
    graph[pkg_name[: -len(".__init__")]] = graph[pkg_name]  # a package import targets the same edges
while True:
    cycle = find_cycle(graph)
    if cycle is None:
        break
    candidates = [edge for edge in cycle if edge["prunable"]]
    if not candidates:
        ring = " -> ".join(edge["target"] for edge in cycle)
        print(
            f"build-lane-repo: the stub import graph cycles through runtime-required imports only ({ring}); "
            "no stub ordering could make these modules importable — refuse",
            file=sys.stderr,
        )
        raise SystemExit(1)
    candidates[0]["pruned"] = True

# Every name the module OWEs its importers: names other snapshots import from
# it unpruned, plus its own __all__ entries (string literals never create a
# binding). The snapshot can omit one — the real code binds it, stubgen
# skipped it (round 2: ImportError: DEFAULT_ICON_UUID) — so each gets a
# placeholder binding of its own before any importer can fail on it.
owed: dict = {}

def owe(names, target):
    # module keys keep the src/ prefix; import targets never carry it, and a
    # package import binds in the __init__ module — try the four spellings.
    for key in (target, f"src.{target}", f"{target}.__init__", f"src.{target}.__init__"):
        if key in modules:
            owed.setdefault(key, set()).update(names)
            return

for name, mod in modules.items():
    owe(exported(mod["body"]), name)  # a module's own __all__ promises bindings
    for edge in mod["edges"]:
        if edge["pruned"]:
            continue
        try:
            node = ast.parse(edge["text"]).body[0]
        except (SyntaxError, IndexError):
            continue
        if isinstance(node, ast.ImportFrom):
            owe({alias.name for alias in node.names}, edge["target"])

# COPIED Clean modules are byte-identical real code importing stub names:
# round 2, Clean testing/__init__.py imports DEFAULT_ICON_UUID, which the
# Ported structures.pyi never binds. They get placeholder bindings too.
stub_targets = {mod["target"] for mod in modules.values()}
for path in sorted(lane.rglob("*.py")):
    rel = path.relative_to(lane)
    if ".git" in rel.parts or "__pycache__" in rel.parts or path in stub_targets:
        continue
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        continue
    full = list(rel.with_suffix("").parts)
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom):
            continue
        if node.level:  # resolve against the importer's own package: level counts the stem,
            # and __init__.py's stem is the package name itself — one rule fits both
            target = ".".join([*full[: max(len(full) - node.level, 0)], *(node.module or "").split(".")])
        else:
            target = node.module or ""
        owe({alias.name for alias in node.names}, target)

for name, mod in modules.items():
    moved = sorted({edge["text"] for edge in mod["edges"] if edge["pruned"]})
    lines = [line for line in mod["lines"] if line not in set(moved)]
    placeholders = unbound(lines, owed.get(name, frozenset()))
    if placeholders:
        # BEFORE the snapshot lines: module bodies evaluate top-down, and the
        # unbound name is referenced by those very lines (field(default=_EMPTY)).
        lines = [*placeholders, "", *lines]
    if moved:
        lines = ["from typing import TYPE_CHECKING", ""] + lines
        block = ["", "if TYPE_CHECKING:  # annotation-only imports (stub cycle break, WP-H.2 round 2):"]
        block.extend(f"    {text}" for text in moved)
        lines = lines + block
    out_path = mod["target"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join([*HEADER, *lines]) + "\n", encoding="utf-8")
    with stub_list.open("a", encoding="utf-8") as fh:
        fh.write(out_path.relative_to(lane).as_posix() + "\n")
PY

say "writing .r3-forbidden (the guards' deny list, from the audit)"
{
    echo "# regenerated from the audit at lane-repo build (WP-H.2): never retype this"
    cat "$derived_list"
} >"$LANE_DIR/.r3-forbidden"
forbidden_sha="$(sha256_of "$LANE_DIR/.r3-forbidden")"

say "writing LANE.json (lane, base sha, sha256 of every file, the row's targets)"
targets_file="$WORK/targets.txt"
printf '%s\n' "$row_paths" >"$targets_file"
lane_python "$LANE" "$LANE_DIR" "$BASE_SHA" "$BASE" "$targets_file" "$forbidden_sha" <<'PY' || { rm -rf "$LANE_DIR"; fail "LANE.json writing failed"; }
import hashlib, json, pathlib, sys

lane, lane_dir, base_sha, base_ref, targets_file, forbidden_sha = sys.argv[1:7]
root = pathlib.Path(lane_dir)
targets = [line for line in pathlib.Path(targets_file).read_text(encoding="utf-8").splitlines() if line]
files = {}
for path in sorted(root.rglob("*")):
    if not path.is_file() or ".git" in path.relative_to(root).parts:
        continue
    name = path.relative_to(root).as_posix()
    if name in {"LANE.json", ".r3-forbidden", ".r3-removal"}:
        continue
    files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
manifest = {
    "lane": lane,
    "base_repository": "aioloxone",
    "base_ref": base_ref,
    "base_sha": base_sha,
    "targets": targets,
    "forbidden_sha256": forbidden_sha,
    "owner_only_import_allow": ["CHANGELOG.md", "LIVE-CHECKS.md", "docs/rework/reports/"],
    "generated_by": "scripts/r3/build-lane-repo.sh (WP-H.2)",
    "files": files,
}
(root / "LANE.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
PY

# --- 5. one commit, no history ---------------------------------------------------
step "git init (GIT_* scrubbed) + one commit 'lane base ($LANE, from $BASE_SHA)'"
if ! git init -q -b "wp/R.3-$LANE" "$LANE_DIR" >/dev/null 2>&1; then
    rm -rf "$LANE_DIR"
    fail "git init failed in $LANE_DIR"
fi
# the lane's own objects must stay its own: forbid anyone adding an alternate
# object store later, and keep the untracked markers out of git status
{
    printf '%s\n' '.r3-forbidden' '.r3-removal'
} >>"$LANE_DIR/.git/info/exclude"
chmod 444 "$LANE_DIR/LANE.json"
if ! (cd "$LANE_DIR" && git add -A && git commit -q -m "lane base ($LANE, from $BASE_SHA)"); then
    rm -rf "$LANE_DIR"
    fail "the base commit failed (missing identity? the orchestrator's git config must name the lane base commit)"
fi
lane_commit="$(cd "$LANE_DIR" && git rev-parse HEAD)"
printf '%s\n' "$lane_commit" >"$LANE_DIR/.r3-removal"
chmod 444 "$LANE_DIR/.r3-forbidden" "$LANE_DIR/.r3-removal" "$LANE_DIR/LANE.json"

# --- 6. isolation checks (fail the build, never warn) ----------------------------
isolation_failed=""

# (a) what must simply not be there. A path .r3-forbidden lists may exist in
# exactly one shape: the generated interface stub (its recorded sha256) — a
# body at that path is a FLAG and a failed build.
stub_hashes="$WORK/stub-hashes.txt"
: >"$stub_hashes"
while IFS= read -r stub_rel; do
    [ -n "$stub_rel" ] || continue
    sha256_of "$LANE_DIR/$stub_rel" >>"$stub_hashes"
done <"$stub_list"
while IFS= read -r forbidden; do
    [ -n "$forbidden" ] || continue
    if [ -e "$LANE_DIR/$forbidden" ] || [ -L "$LANE_DIR/$forbidden" ]; then
        if [ -f "$LANE_DIR/$forbidden" ] &&
            grep -qxF "$(sha256_of "$LANE_DIR/$forbidden")" "$stub_hashes"; then
            continue  # the generated stub for this module, nothing else
        fi
        echo "isolation: FLAG $forbidden exists in the lane repository (and it is not the generated stub)" >&2
        isolation_failed=1
    fi
done <"$derived_list"
for absent in legacy dist docs/rework; do
    if [ -e "$LANE_DIR/$absent" ]; then
        echo "isolation: FLAG $absent/ was copied into the lane repository" >&2
        isolation_failed=1
    fi
done
if [ ! -d "$LANE_DIR/.git" ] || [ -f "$LANE_DIR/.git" ]; then
    echo "isolation: FLAG $LANE_DIR/.git is not a real object store — the lane is not a standalone repository" >&2
    isolation_failed=1
fi

# (b) no byte-identical match, and no tier-violating winnowing match, against
# any Ported/Exposed file of the pre-rewrite pin (tiers as calibrated in the
# header; the orchestrator runs this; the lane never touches scripts/provenance
# or the reference — finding A-4's rule inverted: the scanner sits on the
# orchestrator's side of the wall).
step "isolation scan of the lane against $PREREWRITE (byte identity + winnowing, gate thresholds)"
lane_python "$LANE_DIR" "$SHARED" "$PREREWRITE" "$derived_list" "$PROVENANCE_DIR/similarity.py" \
    "$PROVENANCE_DIR/allowlist.toml" "$LANE_DIR/docs/provenance/interface" <<'PY'
import hashlib, importlib.util, subprocess, sys
from pathlib import Path

lane, shared, pin, derived_list, similarity_py, allowlist, interface_dir = map(Path, sys.argv[1:8])
spec = importlib.util.spec_from_file_location("similarity", similarity_py)
assert spec and spec.loader
sim = importlib.util.module_from_spec(spec)
sys.modules["similarity"] = sim  # dataclass machinery resolves annotations through sys.modules
spec.loader.exec_module(sim)

derived = [line for line in derived_list.read_text().splitlines() if line]
bodies = {}
for rel in derived:
    proc = subprocess.run(  # noqa: S603 - fixed argv: git show of a named path, orchestrator-side
        ["git", "-C", str(shared), "show", f"{pin}:{rel}"],  # noqa: S607
        capture_output=True, check=False,
    )
    if proc.returncode == 0:
        bodies[rel] = proc.stdout
entries = sim.load_allowlist(allowlist)
mask = sim.load_interface_mask(interface_dir) if interface_dir.is_dir() else None

failures = []
derived_hashes = {hashlib.sha256(body).hexdigest(): rel for rel, body in bodies.items()}
owners = {name: {} for name in sim.PASSES}
for rel, body in bodies.items():
    source = body.decode("utf-8", "replace")
    for pass_name in sim.PASSES:
        try:
            tokens = sim.tokenise(source, pass_name)
        except sim.ScanError:
            continue  # the pin holds a file that does not tokenise: byte identity still rules it
        for gram in sim.winnow(sim.grams_for(tokens, pass_name=pass_name)):
            owners[pass_name].setdefault(gram.fp, f"prerewrite:{rel}")
corpus = sim.Corpus(passes=owners, files=tuple(f"prerewrite:{rel}" for rel in bodies), refs=(("prerewrite", str(pin)),))

def hit_run(source, pass_name, slice_):
    """Longest run of CONSECUTIVE winnowed fingerprints of *source* that the
    pin corpus also holds. A body copy (byte- or rename-identical) makes
    almost every window a hit and runs long; an isolated boilerplate window
    stays at 1-3. The unit is the gate's own: sim.WINDOW."""
    tokens = sim.tokenise(source, pass_name)
    spans = sim.mask_spans(tokens, [e.sequences[pass_name] for e in entries if e.masks(pass_name)])
    if slice_ is not None:
        spans = [*spans, *sim.interface_spans(source, slice_, tokens)]
    grams = sim.drop_masked(sim.grams_for(tokens, pass_name=pass_name), spans)
    best = current = 0
    for gram in sim.winnow(grams):
        if gram.fp in owners[pass_name]:
            current += 1
            best = max(best, current)
        else:
            current = 0
    return best

derived_paths = set(derived)
for path in sorted(lane.rglob("*")):
    if not path.is_file() or ".git" in path.relative_to(lane).parts:
        continue
    rel = path.relative_to(lane).as_posix()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest in derived_hashes:
        failures.append(f"FLAG {rel} is byte-identical to {derived_hashes[digest]} at {pin}")
        continue
    if not rel.endswith(".py") or not bodies:
        continue
    try:
        source = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    slice_ = mask.interface_for(path) if mask else None
    if rel in derived_paths:
        # Strict tier: whatever the audit says is derived keeps the 0 %-exact /
        # gate-threshold rule (in a built lane these are exactly the generated
        # stubs, and a real body at one of these paths failed check (a) already).
        shares = []
        for pass_name in sim.PASSES:
            try:
                result = sim.scan_source(source, pass_name=pass_name, corpus=corpus, entries=entries, interface=slice_)
            except sim.ScanError:
                continue  # not scannable (too short / not python) — byte identity still ruled it
            if result.violated:
                shares.append(f"{pass_name} {result.percent:.2f} %")
        if shares:
            failures.append(f"FLAG {rel} shares a winnowed fingerprint above the gate threshold with the pin: {', '.join(shares)}")
        continue
    # Clean tier: the audit's Clean rows and the bootstrap/packaging the audit
    # never classifies (scripts/guard/**, .agents/skills/**, conftest.py — the
    # audit's --targets src tests does not reach them). A contiguous run of
    # WINDOW shared fingerprints is the gate's own signature of copied logic;
    # isolated boilerplate windows are what the audit already vouches for.
    runs = {}
    for pass_name in sim.PASSES:
        try:
            run = hit_run(source, pass_name, slice_)
        except sim.ScanError:
            continue  # not scannable — byte identity still ruled it
        if run >= sim.WINDOW:
            runs[pass_name] = run
    if runs:
        detail = ", ".join(f"{name} run {run} >= {sim.WINDOW}" for name, run in sorted(runs.items()))
        failures.append(f"FLAG {rel} shares a winnowed fingerprint run with the pin (copied logic, not boilerplate): {detail}")
for line in failures:
    print(f"isolation: {line}", file=sys.stderr)
raise SystemExit(1 if failures else 0)
PY
[ "$?" -eq 0 ] || isolation_failed=1

# (c) one commit, every object reachable from it (A-4: there is no HEAD~1
# because there is nothing before the base, and no dangling object store)
commits="$(git -C "$LANE_DIR" rev-list --all --count)"
if [ "$commits" != "1" ]; then
    echo "isolation: FLAG the lane repository holds $commits commit(s), not exactly 1" >&2
    isolation_failed=1
fi
all_objects="$(git -C "$LANE_DIR" cat-file --batch-all-objects --batch-check | wc -l | tr -d ' ')"
reachable="$(git -C "$LANE_DIR" rev-list --objects --all | wc -l | tr -d ' ')"
if [ "$all_objects" != "$reachable" ]; then
    echo "isolation: FLAG the lane object store holds $all_objects object(s), only $reachable reachable from the base commit" >&2
    isolation_failed=1
fi

# (d) no symlink points outside the lane repository. Compare PHYSICAL paths:
# the link resolves through pwd -P, and on macOS the lanes root may be a
# symlinked path ($TMPDIR, or /var vs /private/var), so matching the raw
# $LANE_DIR string would flag a link that stays inside.
lane_phys="$(cd "$LANE_DIR" && pwd -P)"
outside_links=""
while IFS= read -r link; do
    [ -n "$link" ] || continue
    resolved="$(cd "$(dirname "$link")" && cd "$(dirname "$(readlink "$link")")" 2>/dev/null && pwd -P)" || resolved="<unresolvable>"
    case "$resolved" in
        "$lane_phys" | "$lane_phys"/*) ;;
        *) outside_links="${outside_links}${link} -> $(readlink "$link")"$'\n' ;;
    esac
done <<EOF_LINKS
$(find "$LANE_DIR" -type l)
EOF_LINKS
if [ -n "$outside_links" ]; then
    echo "isolation: FLAG symlink(s) point outside the lane repository: $(printf '%s' "$outside_links" | tr '\n' ' ')" >&2
    isolation_failed=1
fi

if [ -n "$isolation_failed" ]; then
    rm -rf "$LANE_DIR"
    echo "build-lane-repo: REFUSED: the built lane failed the isolation checks (named above) — $LANE_DIR removed, nothing is dispatched against it" >&2
    exit 1
fi

say "lane '$LANE' built: $LANE_DIR"
say "base commit $lane_commit (the only commit); base sha $BASE_SHA of $SHARED@$BASE"
say ".r3-forbidden sha256 $forbidden_sha"
echo "build-lane-repo: start the host INSIDE the lane repository (dispatch.sh prints the exact start line)."
