#!/usr/bin/env bash
# Provenance gate entry point (WP-R §4): run both provenance scans and report.
#
# This is what prek and CI call, and it is what a developer runs locally. It is
# deliberately **report-only by default and always exits 0** in that mode: the
# codebase still contains ported files until WP-R R.3 is done, so a blocking
# hook here would break AGENTS.md rule 12 ("prek passes") for every package in
# the meantime. R.4 flips the wiring to blocking with one argument.
#
#   scripts/provenance/run_gate.sh                 # report-only, exit 0, always
#   scripts/provenance/run_gate.sh --blocking      # exit 1 when a scan flags
#   PROVENANCE_GATE=blocking scripts/provenance/run_gate.sh
#
# Configuration, for CI and for the tests in tests/provenance/test_run_gate.py:
#
#   PROVENANCE_REFS      space-separated --ref specs for the similarity scan; a
#                        spec whose repository is missing is skipped with a note
#                        (a CI runner has neither the reference fork nor legacy/)
#   PROVENANCE_TARGETS   paths to scan (default: "src tests")
#   PROVENANCE_ALLOWLIST allow-list TOML (default: scripts/provenance/allowlist.toml)
#   PROVENANCE_CACHE_DIR fingerprint-set cache dir (default: the user cache dir)
#   PROVENANCE_JSON_DIR  write similarity.json and citations.json here (CI job
#                        uploads them, so a finding is reviewable without a
#                        local reference checkout)
#
# Nothing here writes to a reference repository, and nothing fetches from a
# remote: the similarity script reads the refs with local git commands only.
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 0

MODE="report"
if [ "${PROVENANCE_GATE:-report}" = "blocking" ]; then
    MODE="blocking"
fi
for arg in "$@"; do
    case "$arg" in
        --blocking) MODE="blocking" ;;
        --report-only) MODE="report" ;;
        -h | --help)
            sed -n '2,24p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
            exit 0
            ;;
        *)
            echo "run_gate: unknown argument: $arg (try --help)" >&2
            exit 2
            ;;
    esac
done

TARGETS="${PROVENANCE_TARGETS:-src tests}"
ALLOWLIST="${PROVENANCE_ALLOWLIST:-scripts/provenance/allowlist.toml}"

# Reference corpora. Default: the reference project's fork of the integration at
# the commit WP-R names, plus the imported history under legacy/ while legacy/
# still exists (R.4 removes it). Both are skipped when they are not here, which
# is the normal case on a CI runner.
REPO="$PWD"
if [ -z "${PROVENANCE_REFS:-}" ]; then
    REFS=()
    reference_repo="${AILOXONE_REFERENCE_REPOSITORY:-$HOME/github/PyLoxone}"
    reference_commit="${AILOXONE_REFERENCE_COMMIT:-d266d8e}"
    REFS+=("reference=${reference_repo}@${reference_commit}:custom_components/loxone")
    [ -d legacy ] && REFS+=("history=${REPO}@HEAD:legacy")
else
    read -r -a REFS <<<"${PROVENANCE_REFS}"
fi

echo "provenance gate (mode: ${MODE})"
echo "  targets: ${TARGETS}"

status=0
similarity_ran=0
REF_ARGS=()
for spec in "${REFS[@]:-}"; do
    [ -z "$spec" ] && continue
    repo="${spec#*=}"
    repo="${repo%%@*}"
    if [ ! -d "$repo" ]; then
        echo "  skipping reference ${spec}: ${repo} is not a repository here"
        continue
    fi
    REF_ARGS+=(--ref "$spec")
done

# PROVENANCE_JSON_DIR: keep the machine-readable reports, so CI can upload them
# and a finding is reviewable without re-running the scan locally.
if [ -n "${PROVENANCE_JSON_DIR:-}" ]; then
    mkdir -p "$PROVENANCE_JSON_DIR"
fi

if [ "${#REF_ARGS[@]}" -gt 0 ]; then
    similarity_ran=1
    args=(scripts/provenance/similarity.py "${REF_ARGS[@]}" --allowlist "$ALLOWLIST")
    [ -n "${PROVENANCE_CACHE_DIR:-}" ] && args+=(--cache-dir "${PROVENANCE_CACHE_DIR}")
    [ -n "${PROVENANCE_JSON_DIR:-}" ] && args+=(--json "${PROVENANCE_JSON_DIR}/similarity.json")
    # shellcheck disable=SC2086
    uv run python "${args[@]}" $TARGETS || status=1
else
    echo "  similarity scan skipped: no reference corpus is available here"
fi

citations_args=(scripts/provenance/citations.py)
[ -n "${PROVENANCE_JSON_DIR:-}" ] && citations_args+=(--json "${PROVENANCE_JSON_DIR}/citations.json")
# shellcheck disable=SC2086
uv run python "${citations_args[@]}" $TARGETS || status=1

if [ "$MODE" = "report" ]; then
    if [ "$status" -ne 0 ]; then
        echo ""
        echo "provenance gate: findings above are expected until WP-R R.3 is merged."
        echo "provenance gate: report-only, so this run succeeds; R.4 makes it blocking."
    fi
    exit 0
fi
echo "provenance gate: blocking mode, exit ${status} (similarity ran: ${similarity_ran})"
exit "$status"
