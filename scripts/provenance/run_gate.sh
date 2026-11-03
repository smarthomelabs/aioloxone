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
#   flagged file, a missing configured reference and a bad --prerewrite rev all
#   exit 1, and only the lane's own files are scanned.
#
# Lane command (RUN-R.3 runs exactly this; one path per line, rebuilt files only):
#
#   git ls-files -- <lane paths> > .r3-targets
#   uv run scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets --prerewrite 7de6aed
#   uv run python scripts/provenance/interface_check.py $(grep '^src/' .r3-targets)
#
# Usage:
#
#   scripts/provenance/run_gate.sh [--blocking | --report-only]
#       [--targets-file FILE] [--prerewrite REV]
#
# Configuration (also used by the tests in tests/provenance/test_run_gate.py):
#
#   PROVENANCE_REFS      space-separated --ref specs for the similarity scan; a
#                        spec whose repository is missing is skipped with a note
#                        in report mode and is a failure in blocking mode
#                        (unless PROVENANCE_ALLOW_MISSING_REFS=1)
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
#                        hardening may not flip this from the script itself)
#   AILOXONE_REFERENCE_REPOSITORY  the reference checkout (default $HOME/github/PyLoxone)
#   AILOXONE_REFERENCE_COMMIT      the pinned commit (default d266d8e)
#   AILOXONE_REFERENCE_CURRENT     the reference's current-main ref, used when it
#                                  resolves locally (default upstream/master)
#
# The scans run with `uv run --no-sync`: a scan is a read, and a plain `uv run`
# re-locks when pyproject.toml and uv.lock disagree. uv.lock is the owner's file
# (docs/provenance/owner-patches/), so a hook that rewrote it both dirtied the
# tree and failed the hook that noticed the dirty tree — which, with the prek
# hooks installed and the R.3 dev dependencies not yet in the lock, meant no
# commit could pass. Same convention as the mypy, pytest and agent-file hooks.
#
# Nothing here writes to a reference repository, and nothing fetches from a
# remote: the similarity script reads the refs with local git commands only.
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 0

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
while [ "$#" -gt 0 ]; do
    case "$1" in
        --blocking) MODE="blocking" ;;
        --report-only) MODE="report" ;;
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

# --- reference corpora --------------------------------------------------------
# Default: the pinned fork commit; the reference's current main branch when that
# ref resolves *inside the reference repository* (WP-R R.1 requires it and it
# flags files the pinned commit misses, finding L-6); and the imported history
# under legacy/ while it exists (R.4 removes it).
missing_refs=()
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

if [ "${#REFS[@]}" -eq 0 ]; then
    reference_repo="${AILOXONE_REFERENCE_REPOSITORY:-$HOME/github/PyLoxone}"
    reference_commit="${AILOXONE_REFERENCE_COMMIT:-d266d8e}"
    reference_current="${AILOXONE_REFERENCE_CURRENT:-upstream/master}"
    REFS+=("reference=${reference_repo}@${reference_commit}:custom_components/loxone")
    # the ref must resolve inside the reference checkout, never in this repository
    if [ -d "$reference_repo" ] &&
        git -C "$reference_repo" rev-parse --verify "${reference_current}^{commit}" >/dev/null 2>&1; then
        REFS+=("reference-current=${reference_repo}@${reference_current}:custom_components/loxone")
    else
        note "reference-current ${reference_current} does not resolve locally: skipping it"
    fi
    [ -d legacy ] && REFS+=("history=${REPO}@HEAD:legacy")
fi

REF_ARGS=()
for spec in "${REFS[@]:-}"; do
    [ -z "$spec" ] && continue
    if ref_is_readable "$spec"; then
        REF_ARGS+=(--ref "$spec")
    elif [ "$MODE" = "blocking" ] && [ -z "${PROVENANCE_ALLOW_MISSING_REFS:-}" ]; then
        missing_refs+=("$spec")
    else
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

run_scan() { # label kind argv...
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
        return 0
    fi
    [ -n "$flag" ] && [ "$flag" != "0" ] && findings=1
    summary+=("  scan ${label}: ran, flagged ${flag:-0}")
    return 0
}

if [ "${#missing_refs[@]}" -gt 0 ]; then
    echo ""
    echo "run_gate: blocking mode refuses to run with a configured reference missing:"
    for spec in "${missing_refs[@]}"; do
        echo "    ${spec}"
    done
    echo "  (PROVENANCE_ALLOW_MISSING_REFS=1 states the operator accepts that)"
    exit 1
fi

if [ "${#REF_ARGS[@]}" -gt 0 ]; then
    if [ "${#SIM_ARGS[@]}" -eq 0 ]; then
        note "similarity scan skipped: the target list holds no Python files or directories"
        summary+=("  scan similarity: skipped, flagged -")
    else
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

# The pre-rewrite comparison (finding L-5): the same targets against this
# repository at the pre-R.3 commit, interface masked, bodies and tests compared.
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
                --mask-interface docs/provenance/interface --allowlist "$ALLOWLIST")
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
