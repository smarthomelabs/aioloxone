#!/usr/bin/env bash
# Cross-repository guard parity (WP-G.5; aioloxone finding G-13,
# docs/rework/reports/REVIEW-2026-11-03-lib-guards.md).
#
# scripts/guard/ is shared byte-for-byte with the other repository of this
# pair (aioloxone <-> ha-loxone-miniserver): both build it from the same owner
# patches, so after each repository's documented patch list - aioloxone:
# docs/provenance/owner-patches/README.md; the integration:
# docs/provenance/owner-patches/README-G.5.md - every file in this directory
# must be identical in the two checkouts. PARITY.sha256 holds the agreed
# content hashes; this script recomputes them over every file in this
# directory except PARITY.sha256 itself and reports every difference. The
# hook "guard-parity" in .pre-commit-config.yaml runs it on every commit and
# on `prek run --all-files`; the same file and the same manifest live in both
# repositories, so a pass here and a pass there means the two directories are
# identical, and `diff -rq` of the two trees is the proof (WP-G.5 report).
#
# A mismatch means one of two things, and both are the owner's to fix:
#   - a guard file was edited here without regenerating PARITY.sha256 in BOTH
#     repositories in the same change (scripts/guard/ is owner-only and the
#     manifest is part of it), or
#   - one repository carries a guard-carrying patch the other has not applied
#     or retired; docs/provenance/owner-patches/README*.md records which
#     repository owes which patch.
#
# One documented window breaks parity by design: aioloxone patch 17 (the R.3
# window, library-only, reverted in R.4) rewrites _policy.py and
# guard_paths.sh there alone. While it is applied this check fails in
# aioloxone on exactly those two files, and the hook runs on every commit,
# so EVERY library commit fails for that whole window -- an agent may not
# bypass a failing hook, so "accept the documented split" is not cost-free.
# At R.3 open the owner picks one close: hold 18 and 18i until R.4 reverts
# 17, or apply 17's two guard hunks in the integration (they apply verbatim,
# the trees are equal pre-17) AND regenerate PARITY.sha256 from the post-17
# bytes in BOTH repositories in the same change -- mirroring alone leaves
# both repositories failing the manifest, which pins the pre-17 hashes.
#
# Content only: file modes are git's to keep and are not compared.

set -uo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
manifest=$here/PARITY.sha256

if command -v sha256sum >/dev/null 2>&1; then
    hash_line() { sha256sum "$1" | cut -d' ' -f1; }
elif command -v shasum >/dev/null 2>&1; then
    hash_line() { shasum -a 256 "$1" | cut -d' ' -f1; }
else
    echo "guard-parity: neither sha256sum nor shasum is on PATH" >&2
    exit 2
fi

if [ ! -f "$manifest" ]; then
    echo "guard-parity: $manifest is missing; it ships with the 18 row of the owner-patches README" >&2
    exit 1
fi

# "scripts/guard/<name> <TAB> <hash>", sorted. PARITY.sha256 is the manifest
# and never its own subject; the path prefix is the agreed spelling, so the
# two repositories' manifests agree regardless of where the checkout lives.
current=$(mktemp) || exit 2
expected=$(mktemp) || exit 2
trap 'rm -f "$current" "$expected"' EXIT

for f in "$here"/*; do
    [ -f "$f" ] || continue
    name=${f##*/}
    [ "$name" = "PARITY.sha256" ] && continue
    printf 'scripts/guard/%s\t%s\n' "$name" "$(hash_line "$f")" >>"$current"
done
LC_ALL=C sort -o "$current" "$current"

awk '$1 ~ /^[0-9a-f][0-9a-f][0-9a-f][0-9a-f]/ { print $2 "\t" $1 }' "$manifest" | LC_ALL=C sort >"$expected"

status=0
while IFS=$'\t' read -r path want; do
    have=$(awk -F'\t' -v p="$path" '$1 == p { print $2; exit }' "$current")
    if [ -z "$have" ]; then
        echo "guard-parity: $path is listed in PARITY.sha256 but missing here" >&2
        status=1
    elif [ "$have" != "$want" ]; then
        echo "guard-parity: $path differs from PARITY.sha256" >&2
        status=1
    fi
done <"$expected"

while IFS=$'\t' read -r path _; do
    if ! awk -F'\t' -v p="$path" '$1 == p { found = 1 } END { exit !found }' "$expected"; then
        echo "guard-parity: $path is not listed in PARITY.sha256" >&2
        status=1
    fi
done <"$current"

if [ "$status" -eq 0 ]; then
    echo "guard-parity: $(LC_ALL=C wc -l <"$current" | tr -d ' ') files match PARITY.sha256"
fi
exit "$status"
