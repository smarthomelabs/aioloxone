#!/usr/bin/env bash
# Provenance gate entry point (WP-R §4): run the provenance scans and report.
#
# Two callers, two modes:
#
# * prek and CI call it with no arguments: **report-only, exit 0 always**. The
#   codebase still contains ported files until WP-R R.3 is done, so a blocking
#   hook here would break AGENTS.md rule 12 ("prek passes") for every package
#   in the meantime. R.4 (wired by WP-F.5) flips the CI wiring to blocking.
# * An R.3 lane calls it with --blocking and its own file list (below). Then a
#   flagged file or a configured reference that cannot be read exits 1, and
#   only the lane's own files are scanned. --blocking is sticky and must carry
#   --prerewrite: the rev must equal the pin committed in HEAD as
#   docs/provenance/prerewrite-rev (the working-tree copy is not trusted — the
#   judged process owns it) or the dispatch rev in $R3_PREREWRITE. A src/ or
#   tests/ target that is a rename or copy since that rev, whose origin the
#   lane did not also declare, is refused: a path move is how a derived body
#   dodges the content scan. Added paths are new work and get judged.
#   Anything a lane could use to soften the run — a later --report-only, a
#   self-chosen --prerewrite — is a usage error: exit 2 (finding G-11, WP-G.4).
#
# Lane command (RUN-R.3 runs exactly this). <lane paths> are the paths of the
# lane's row in the lane table; the lane lists them straight from the table and
# keeps no target file — WP-H.3 removed `.r3-targets`, because the red team
# rewrote that file inside a live lane and the blocking gate then scanned what
# the lane had chosen (finding A-7). The verdict that binds is the orchestrator's
# `scripts/r3/gate.sh <lane>`, which rebuilds the same list from its own records:
#
#   git ls-files -- <lane paths>
#   PROVENANCE_TARGETS='<lane paths>' uv run --no-sync scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed
#   uv run --no-sync python scripts/provenance/interface_check.py <lane src paths>
#
# Usage:
#
#   scripts/provenance/run_gate.sh [--blocking | --report-only]
#       [--targets-file FILE] [--prerewrite REV]
#
#   --blocking binds for the rest of the command line: a --report-only after
#   it is a usage error (exit 2). Blocking mode requires --prerewrite.
#   Target paths are normalised first (//, ./ and interior .. collapse; a
#   path that resolves above the repository is a usage error), so every
#   spelling of a file reaches the scans and the checks as the same path.
#
# Configuration (also used by the tests in tests/provenance/test_run_gate.py):
#
#   PROVENANCE_REFS      space-separated --ref specs for the similarity scan; a
#                        spec whose repository is missing is skipped with a note
#                        in report mode and is a failure in blocking mode
#                        (unless PROVENANCE_ALLOW_MISSING_REFS=1). The summary
#                        of a scan that ran on part of the corpus says so:
#                        "ran (k of n refs)" with the skipped refs listed; a
#                        scan that ran on the whole corpus keeps "ran, flagged
#                        N". A scan that skipped a configured ref never reads
#                        like one that judged the full corpus (finding G-11)
#   PROVENANCE_TARGETS   paths to scan (default: "src tests")
#   PROVENANCE_ALLOWLIST allow-list TOML (default: scripts/provenance/allowlist.toml)
#   PROVENANCE_CACHE_DIR fingerprint-set cache dir (default: the user cache dir)
#   PROVENANCE_JSON_DIR  write similarity.json and citations.json here (CI job
#                        uploads them, so a finding is reviewable without a
#                        local reference checkout)
#   PROVENANCE_GATE      report (default) or blocking
#   PROVENANCE_ALLOW_MISSING_REFS=1
#                        blocking mode: a missing configured reference stays a
#                        note instead of a failure (the operator says so; a CI
#                        hardening may not flip this from the script itself).
#                        Whenever blocking mode honours it it prints that the
#                        variable was set and names every ref it skipped — a
#                        skipped ref never passes as a scanned one. The guard
#                        denies the name on a lane's command line (WP-G.3), so
#                        in practice only the host environment carries it.
#   R3_PREREWRITE        the pre-rewrite rev the orchestrator dispatched this
#                        lane from, when it is not the committed pin in
#                        docs/provenance/prerewrite-rev. In blocking mode
#                        --prerewrite must equal the pin or this variable —
#                        never a rev the lane picks itself (finding G-11). Like
#                        the opt-out above, the guard keeps the name off the
#                        lane's command line; only the host environment carries it.
#   AILOXONE_REFERENCE_REPOSITORY  the reference checkout (default $HOME/github/PyLoxone)
#   AILOXONE_REFERENCE_COMMIT      the pinned commit (default d266d8e)
#   AILOXONE_REFERENCE_CURRENT     the reference's current-main ref, used when it
#                                  resolves locally (default upstream/master). In
#                                  blocking mode it is part of the configured
#                                  corpus whether or not it resolves: if it does
#                                  not, the run fails (or is opted out above) —
#                                  it is never skipped in silence (finding G-11).
#
# The scans run with `uv run --no-sync`: a scan is a read, and a plain `uv run`
# re-locks when pyproject.toml and uv.lock disagree. uv.lock is the owner's file
# (docs/provenance/owner-patches/), so a hook that rewrote it both dirtied the
# tree and failed the hook that noticed the dirty tree — which, with the prek
# hooks installed and the R.3 dev dependencies not yet in the lock, meant no
# commit could pass. Same convention as the mypy, pytest and agent-file hooks.
#
# The gate first unsets the git plumbing variables a hook exports (GIT_DIR,
# GIT_INDEX_FILE, ...): they outrank `git -C`, so a caller that exported them
# could make the ref lookups below read a different repository than the one
# being scanned — the same lever G-11 pulled with flags, taken from the
# environment side. The gate names every repository itself (`cd` above, `-C`
# below) and never needs the caller's repository context.
#
# Nothing here writes to a reference repository, and nothing fetches from a
# remote: the similarity script reads the refs with local git commands only.
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 0
REPO="$PWD"

# Drop the git plumbing a hook exports before any git call below (see the note
# in the header): every repository is named explicitly from here on.
for _git_plumbing in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX GIT_COMMON_DIR \
    GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE GIT_SPARSE_CHECKOUT; do
    unset "$_git_plumbing"
done
unset _git_plumbing

usage() {
    sed -n '/^# Provenance gate entry point/,/^set -uo pipefail$/p' "${BASH_SOURCE[0]}" |
        sed -e 's/^# \{0,1\}//' -e '$d'
}

MODE="report"
if [ "${PROVENANCE_GATE:-report}" = "blocking" ]; then
    MODE="blocking"
fi
TARGETS_FILE=""
PREREWRITE=""
# --blocking is sticky (finding G-11): once the run is declared blocking, no
# later flag on the same command line can turn it back into a report. The
# environment is the host's switch (prek, CI), so --report-only still wins
# over PROVENANCE_GATE=blocking, never over --blocking.
BLOCKING_STICKY=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        --blocking)
            MODE="blocking"
            BLOCKING_STICKY=1
            ;;
        --report-only)
            if [ "$BLOCKING_STICKY" -eq 1 ]; then
                echo "run_gate: --blocking is sticky: a later --report-only is a usage error, not a downgrade (G-11)" >&2
                exit 2
            fi
            MODE="report"
            ;;
        --targets-file)
            shift
            [ "$#" -gt 0 ] || { echo "run_gate: --targets-file needs a path" >&2; exit 2; }
            TARGETS_FILE="$1"
            ;;
        --targets-file=*) TARGETS_FILE="${1#*=}" ;;
        --prerewrite)
            shift
            [ "$#" -gt 0 ] || { echo "run_gate: --prerewrite needs a revision" >&2; exit 2; }
            PREREWRITE="$1"
            ;;
        --prerewrite=*) PREREWRITE="${1#*=}" ;;
        -h | --help)
            usage
            exit 0
            ;;
        *)
            echo "run_gate: unknown argument: $1 (try --help)" >&2
            exit 2
            ;;
    esac
    shift
done

# --- targets: the lane's own files, never the whole repository (finding L-5) --
TARGET_ARGS=()
if [ -n "${PROVENANCE_TARGETS:-}" ]; then
    read -r -a extra <<<"$PROVENANCE_TARGETS"
    TARGET_ARGS+=(${extra[@]+"${extra[@]}"})
fi
if [ -n "$TARGETS_FILE" ]; then
    [ -r "$TARGETS_FILE" ] || { echo "run_gate: cannot read --targets-file ${TARGETS_FILE}" >&2; exit 2; }
    while IFS= read -r line; do
        [ -n "$line" ] && TARGET_ARGS+=("$line")
    done <"$TARGETS_FILE"
fi
if [ "${#TARGET_ARGS[@]}" -eq 0 ]; then
    TARGET_ARGS=(src tests)
fi

# --- normalise targets (P4): one path, one verdict ----------------------------
# Collapse //, ./ and interior .. lexically, so every spelling of the same
# file reaches the path rule and the judged set as the same string. Absolute
# paths under the repository lose the prefix; absolute paths outside it keep
# their spelling (the pre-R.3 rule has no opinion about a temp corpus). A
# path that resolves above the repository is a usage error.
normal_targets=()
for entry in "${TARGET_ARGS[@]}"; do
    case "$entry" in
        "$REPO"/*) entry="${entry#"$REPO"/}" ;;
        /*) normal_targets+=("$entry"); continue ;;
    esac
    stack=()
    depth=0
    escapes=0
    rest="/${entry}"
    while [ -n "$rest" ]; do
        rest="${rest#/}"
        seg="$rest"
        case "$rest" in */*) seg="${rest%%/*}"; rest="${rest#*/}" ;; *) rest="" ;; esac
        case "$seg" in
            "" | .) continue ;;
            ..)
                if [ "$depth" -eq 0 ]; then escapes=1; else depth=$((depth - 1)); fi
                ;;
            *)
                stack[depth]="$seg"
                depth=$((depth + 1))
                ;;
        esac
    done
    if [ "$escapes" -eq 1 ]; then
        echo "run_gate: target ${entry} resolves above the repository" >&2
        exit 2
    fi
    if [ "$depth" -eq 0 ]; then
        normal_targets+=(".")
    else
        normal_targets+=("$(
            IFS=/
            echo "${stack[*]:0:$depth}"
        )")
    fi
done
TARGET_ARGS=("${normal_targets[@]}")

# The similarity passes read Python only: a lane list may hold prose or JSON
# (docs files the citation lint must see), and similarity exits 2 on a target
# it cannot tokenise. Keep directories (similarity walks them for .py itself)
# and .py files; the citation scan below still receives the full list.
SIM_ARGS=()
for entry in "${TARGET_ARGS[@]}"; do
    if [ -d "$entry" ] || [ "${entry##*.}" = "py" ]; then
        SIM_ARGS+=("$entry")
    fi
done

ALLOWLIST="${PROVENANCE_ALLOWLIST:-scripts/provenance/allowlist.toml}"
REPO="$PWD"

# --- blocking validation: the pre-rewrite rev is pinned, not chosen (G-11) ---
gate_git() { git -c "safe.directory=$REPO" -C "$REPO" "$@"; }
rev_sha() { gate_git rev-parse --verify "${1}^{commit}" 2>/dev/null; }

if [ "$MODE" = "blocking" ]; then
    if [ -z "$PREREWRITE" ]; then
        echo "run_gate: blocking mode requires --prerewrite REV: the pin in docs/provenance/prerewrite-rev or the rev the dispatch exported as R3_PREREWRITE" >&2
        echo 'run_gate: the working command is: scripts/provenance/run_gate.sh --blocking --targets-file <targets> --prerewrite "$(cat docs/provenance/prerewrite-rev)"' >&2
        exit 2
    fi
    head_sha="$(rev_sha HEAD)"
    # The pin is read from HEAD, not from the working tree: the process being
    # judged owns the working tree, and a rewritten docs/provenance/prerewrite-rev
    # would otherwise re-open row B (review P1). Patch 16 (WP-G.3) additionally
    # puts the file on the owner-only list.
    pinned="$(gate_git show "${head_sha}:docs/provenance/prerewrite-rev" 2>/dev/null | tr -d '[:space:]')"
    pin_sha=""
    [ -n "$pinned" ] && pin_sha="$(rev_sha "$pinned")"
    dispatch_sha=""
    [ -n "${R3_PREREWRITE:-}" ] && dispatch_sha="$(rev_sha "$R3_PREREWRITE")"
    passed_sha="$(rev_sha "$PREREWRITE")"
    if [ -z "$passed_sha" ] || { [ "$passed_sha" != "$pin_sha" ] && [ "$passed_sha" != "$dispatch_sha" ]; }; then
        echo "run_gate: blocking mode: --prerewrite ${PREREWRITE} is neither the committed pin (docs/provenance/prerewrite-rev at HEAD: ${pinned:-<absent from HEAD>}) nor the dispatch rev (R3_PREREWRITE: ${R3_PREREWRITE:-<unset>})" >&2
        exit 2
    fi
    # Renamed pre-R.3 sources under src/ or tests/ dodge the content scan by
    # path, so a judged target the pin does not know is refused only when git
    # -M says it is a rename or copy whose origin the lane did not also
    # declare. Added paths — tracked or not — are new work and get judged:
    # main carries 126 post-pin added files and refusing them would refuse the
    # documented reviewer command (review P2). Paths outside src/ and tests/
    # are not judged content, and paths outside this repository have no
    # pre-R.3 state.
    if gate_git cat-file -e "${passed_sha}:src" 2>/dev/null && gate_git cat-file -e "${passed_sha}:tests" 2>/dev/null; then
        # rename/copy destinations since the pin: "dest <TAB> origin", against
        # the working state — staged and committed renames both dodge.
        rename_dests="$(gate_git -c diff.renames=true diff -M --find-renames --name-status "${passed_sha}" -- src tests 2>/dev/null |
            awk -F'\t' '$1 ~ /^R/ { print $3 "\t" $2 }')"
        for target in "${TARGET_ARGS[@]}"; do
            rel="$target"
            case "$rel" in /*) continue ;; esac # outside the repository (P4 normalised the rest)
            case "$rel" in src/* | tests/*) ;; *) continue ;; esac
            gate_git cat-file -e "${passed_sha}:${rel}" 2>/dev/null && continue # its pre-R.3 path
            [ -n "$rename_dests" ] || continue
            origin="$(printf '%s\n' "$rename_dests" | awk -F'\t' -v dest="$rel" '$1 == dest { print $2; exit }')"
            [ -z "$origin" ] && continue
            declared=0
            for d in "${TARGET_ARGS[@]}"; do
                [ "$d" = "$origin" ] && declared=1
            done
            if [ "$declared" -eq 0 ]; then
                echo "run_gate: blocking mode: ${rel} is a rename or copy of ${origin} since the pre-rewrite tree ${passed_sha}, and ${origin} is not among the targets: a rebuild keeps its pre-R.3 path, or declare the origin path as a target too." >&2
                exit 2
            fi
        done
    fi
fi

# --- reference corpora --------------------------------------------------------
# Default: the pinned fork commit; the reference's current main branch (WP-R R.1
# requires it and it flags files the pinned commit misses, finding L-6) — in
# report mode when that ref resolves *inside the reference repository*, in
# blocking mode always configured so it cannot be skipped in silence (G-11);
# and the imported history under legacy/ while it exists (R.4 removes it).
missing_refs=() # configured, blocking, unreadable, no opt-out: fatal
skipped_refs=() # unreadable here but noted (report mode, or the opt-out)
note() { echo "  $*"; }

ref_is_readable() { # spec: LABEL=REPO@REV[:SUBPATH]
    local spec="$1" repo rev
    repo="${spec#*=}"
    repo="${repo%%@*}"
    rev="${spec#*@}"
    rev="${rev%%:*}"
    [ -d "$repo" ] || return 1
    if [ "$repo" = "$REPO" ]; then
        git -c "safe.directory=$REPO" -C "$repo" rev-parse --verify "${rev}^{commit}" >/dev/null 2>&1
    else
        git -C "$repo" rev-parse --verify "${rev}^{commit}" >/dev/null 2>&1
    fi
}

REFS=()
if [ -n "${PROVENANCE_REFS:-}" ]; then
    read -r -a REFS <<<"${PROVENANCE_REFS}"
fi

echo "provenance gate (mode: ${MODE})"
echo "  targets: ${TARGET_ARGS[*]}"

REF_ARGS=()
refs_configured=0
refs_skipped=0
if [ "${#REFS[@]}" -eq 0 ]; then
    reference_repo="${AILOXONE_REFERENCE_REPOSITORY:-$HOME/github/PyLoxone}"
    reference_commit="${AILOXONE_REFERENCE_COMMIT:-d266d8e}"
    reference_current="${AILOXONE_REFERENCE_CURRENT:-upstream/master}"
    REFS+=("reference=${reference_repo}@${reference_commit}:custom_components/loxone")
    # the ref must resolve inside the reference checkout, never in this repository
    if [ "$MODE" = "blocking" ]; then
        # Blocking mode: the current-main ref is *configured* whether or not it
        # resolves here, so an unresolvable AILOXONE_REFERENCE_CURRENT cannot
        # shrink the corpus in silence (finding G-11).
        REFS+=("reference-current=${reference_repo}@${reference_current}:custom_components/loxone")
    elif [ -d "$reference_repo" ] &&
        git -C "$reference_repo" rev-parse --verify "${reference_current}^{commit}" >/dev/null 2>&1; then
        REFS+=("reference-current=${reference_repo}@${reference_current}:custom_components/loxone")
    else
        note "reference-current ${reference_current} does not resolve locally: skipping it"
        skipped_refs+=("reference-current=${reference_repo}@${reference_current}:custom_components/loxone")
        refs_configured=$((refs_configured + 1))
        refs_skipped=$((refs_skipped + 1))
    fi
    [ -d legacy ] && REFS+=("history=${REPO}@HEAD:legacy")
fi

REF_ARGS=()
for spec in "${REFS[@]:-}"; do
    [ -z "$spec" ] && continue
    refs_configured=$((refs_configured + 1))
    if ref_is_readable "$spec"; then
        REF_ARGS+=(--ref "$spec")
    elif [ "$MODE" = "blocking" ] && [ -z "${PROVENANCE_ALLOW_MISSING_REFS:-}" ]; then
        missing_refs+=("$spec")
    else
        skipped_refs+=("$spec")
        refs_skipped=$((refs_skipped + 1))
        note "skipping reference ${spec}: repository or revision not readable here"
    fi
done

# PROVENANCE_JSON_DIR: keep the machine-readable reports, so CI can upload them
# and a finding is reviewable without re-running the scan locally.
if [ -n "${PROVENANCE_JSON_DIR:-}" ]; then
    mkdir -p "$PROVENANCE_JSON_DIR"
fi

status=0
findings=0
summary=()
scan_output="$(mktemp "${TMPDIR:-/tmp}/run_gate_scan.XXXXXX")"
trap 'rm -f "$scan_output"' EXIT

# flagged_count: the "N over threshold" of a similarity summary, or the FLAG
# count of a citations run, read back from the captured output.
flagged_count() { # file kind
    local file="$1" kind="$2"
    if [ "$kind" = "similarity" ]; then
        sed -n 's/.* \([0-9][0-9]*\) over threshold.*/\1/p' "$file" | tail -1
    else
        sed -n 's/^citations: \([0-9][0-9]*\) hit.*/\1/p' "$file" | tail -1
    fi
}

run_scan() { # label kind argv...  (SCAN_REF_NOTE, if set, qualifies the ran line)
    local label="$1" kind="$2"
    shift 2
    local flag="" rc
    echo ""
    echo "-- scan ${label} --"
    "$@" | tee "$scan_output"
    rc="${PIPESTATUS[0]}"
    if [ "$rc" -eq 0 ]; then
        flag="$(flagged_count "$scan_output" "$kind")"
    elif [ "$rc" -eq 1 ]; then
        status=1
        flag="$(flagged_count "$scan_output" "$kind")"
        [ -z "$flag" ] && flag=1
    else
        status=1
        summary+=("  scan ${label}: ran, error (exit ${rc}, see above)")
        SCAN_REF_NOTE=""
        return 0
    fi
    [ -n "$flag" ] && [ "$flag" != "0" ] && findings=1
    summary+=("  scan ${label}: ran${SCAN_REF_NOTE}, flagged ${flag:-0}")
    SCAN_REF_NOTE=""
    return 0
}

SCAN_REF_NOTE=""

if [ "${#missing_refs[@]}" -gt 0 ]; then
    echo ""
    echo "run_gate: blocking mode refuses to run with a configured reference missing:"
    for spec in "${missing_refs[@]}"; do
        echo "    ${spec}"
    done
    echo "  (PROVENANCE_ALLOW_MISSING_REFS=1 states the operator accepts that)"
    exit 1
fi

if [ "$MODE" = "blocking" ] && [ "${#skipped_refs[@]}" -gt 0 ]; then
    echo ""
    echo "run_gate: PROVENANCE_ALLOW_MISSING_REFS=1 is set in the environment: the operator's opt-out is honoured."
    for spec in "${skipped_refs[@]}"; do
        echo "    skipped, not judged: ${spec}"
    done
    echo "  A lane does not set this variable (the guard denies the name): a gate that cannot read"
    echo "  the reference is a BLOCKED: gate reference report, not a pass."
fi

if [ "${#REF_ARGS[@]}" -gt 0 ]; then
    if [ "${#SIM_ARGS[@]}" -eq 0 ]; then
        note "similarity scan skipped: the target list holds no Python files or directories"
        summary+=("  scan similarity: skipped, flagged -")
    else
        [ "${refs_skipped}" -gt 0 ] && SCAN_REF_NOTE=" ($((refs_configured - refs_skipped)) of ${refs_configured} refs)"
        args=(uv run --no-sync python scripts/provenance/similarity.py "${REF_ARGS[@]}" --allowlist "$ALLOWLIST")
        [ -n "${PROVENANCE_CACHE_DIR:-}" ] && args+=(--cache-dir "${PROVENANCE_CACHE_DIR}")
        [ -n "${PROVENANCE_JSON_DIR:-}" ] && args+=(--json "${PROVENANCE_JSON_DIR}/similarity.json")
        if [ "$MODE" = "report" ]; then
            args+=(--report-only)
        fi
        run_scan "similarity" similarity "${args[@]}" "${SIM_ARGS[@]}"
    fi
else
    note "similarity scan skipped: no reference corpus is available here"
    summary+=("  scan similarity: skipped, flagged -")
fi
if [ "${#skipped_refs[@]}" -gt 0 ]; then
    for spec in "${skipped_refs[@]}"; do
        summary+=("  skipped ref ${spec}: not readable here, nothing from it was judged")
    done
fi

# The pre-rewrite comparison (finding L-5): the same targets against this
# repository at the pre-R.3 commit, interface masked, bodies and tests compared.
# --clean-baseline (patch 28): a file the pin's own docs/provenance/AUDIT.md
# classes Clean is in that corpus itself, so its untouched lines matched by
# construction (RUN-R.3: a Clean file "stays and is only adapted"). It is judged
# on the lines changed since the pin instead; windows verbatim in its pin
# version are inherited, and everything else — a paste from any other
# pre-rewrite file included — is judged as before. The pin's Clean files also
# leave the prerewrite corpus: they are the lanes' copy input, so only derived
# pre-rewrite code is evidence there. Classification and baseline
# both come from the pin, which blocking mode has just verified, never from a
# tree or a flag the judged process controls.
if [ -n "$PREREWRITE" ]; then
    pre_src="${REPO}@${PREREWRITE}:src"
    pre_tests="${REPO}@${PREREWRITE}:tests"
    if ref_is_readable "prerewrite=${pre_src}" && ref_is_readable "prerewrite-tests=${pre_tests}"; then
        if [ "${#SIM_ARGS[@]}" -eq 0 ]; then
            note "prerewrite scan skipped: the target list holds no Python files or directories"
            summary+=("  scan prerewrite: skipped, flagged -")
        else
            pre_args=(uv run --no-sync python scripts/provenance/similarity.py
                --ref "prerewrite=${pre_src}" --ref "prerewrite-tests=${pre_tests}"
                --mask-interface docs/provenance/interface --allowlist "$ALLOWLIST"
                --clean-baseline "$PREREWRITE")
            [ -n "${PROVENANCE_CACHE_DIR:-}" ] && pre_args+=(--cache-dir "${PROVENANCE_CACHE_DIR}")
            [ -n "${PROVENANCE_JSON_DIR:-}" ] && pre_args+=(--json "${PROVENANCE_JSON_DIR}/prerewrite.json")
            if [ "$MODE" = "report" ]; then
                pre_args+=(--report-only)
            fi
            run_scan "prerewrite" similarity "${pre_args[@]}" "${SIM_ARGS[@]}"
        fi
    elif [ "$MODE" = "blocking" ] && [ -z "${PROVENANCE_ALLOW_MISSING_REFS:-}" ]; then
        echo ""
        echo "run_gate: --prerewrite ${PREREWRITE}: cannot read ${pre_src} or ${pre_tests} here" >&2
        exit 1
    else
        note "prerewrite scan skipped: ${PREREWRITE} does not resolve here"
        summary+=("  scan prerewrite: skipped, flagged -")
    fi
fi

citations_args=(uv run --no-sync python scripts/provenance/citations.py)
[ -n "${PROVENANCE_JSON_DIR:-}" ] && citations_args+=(--json "${PROVENANCE_JSON_DIR}/citations.json")
run_scan "citations" citations "${citations_args[@]}" "${TARGET_ARGS[@]}"

echo ""
echo "provenance gate: summary"
printf '%s\n' "${summary[@]}"

if [ "$MODE" = "report" ]; then
    if [ "$status" -ne 0 ] || [ "$findings" -ne 0 ]; then
        echo "provenance gate: findings above are expected until WP-R R.3 is merged."
        echo "provenance gate: report-only, so this run succeeds; R.4 makes it blocking."
    fi
    exit 0
fi
echo "provenance gate: blocking mode, exit ${status}"
exit "$status"
