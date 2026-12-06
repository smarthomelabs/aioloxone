# P.1 → R.4: make the provenance gate blocking and retire `legacy/`

Text-only proposal (WP-P.1, owner decision). Nothing here is applied by the
package. The exact diff is
`docs/provenance/proposed-patches/49-p1-r4-blocking-gate.patch` — **rev 4**,
superseding revs 1 to 3 — and is reproduced below. Apply it with
`git apply` (a hand-rolled `patch -p1` may reject the context lines). Base:
`main` `e4ecd1f`; the three files it touches are byte-identical on branch
`wp/P.1-provenance-zero`, and it applies there too.

Rev 2 fixed three defects of rev 1: the hook never passed `--prerewrite`; the
history corpus was pinned to a branch-only commit (now
`e4ecd1f02160f0cd9a4196d3648641304d01b289`, an ancestor of `main` whose tree
still contains `legacy/`); and the text claimed a green wall. Rev 3 fixes the
defect the P.1c review found in rev 2 (N2): the CI step set
`PROVENANCE_ALLOW_MISSING_REFS`, and the text said that opt-out could only
excuse the two external refs. It excuses **every** unreadable ref: with a dead
history pin the history ref was skipped as well and the similarity summary
read `skipped`. Rev 3 described the fix but its `ci.yaml` hunk still
carried the rev 2 opt-out (P.1d review, B-1). Rev 4 is the fix in the diff
itself: the CI step names its corpus explicitly with `PROVENANCE_REFS` and
sets no opt-out.

## Why now

WP-P.1 drove the similarity scan to **flagged 0** over `src/` and `tests/`
with a facts, import-header and two-idiom allow-list (report:
`docs/rework/reports/WP-P.1.md`, §9 to §12); windows in seven files stay
visible on purpose, all under the threshold. Patches 47 and 48 clear the two flagged regions
in the protected scan scripts. R.4 turns the gate from information into a wall.

## Owner steps, in order

1. Merge WP-P.1 (its commits plus patches
   `47-p1-guard-policy-json-envelope-helper.patch`,
   `48-p1-similarity-single-use-from-imports.patch` — 47 additionally requires
   mirroring the new `scripts/guard/_policy.py` bytes into
   `ha-loxone-miniserver/scripts/guard/` and regenerating both `PARITY.sha256`
   files in the same owner commit) **and** apply the replacement allow-list
   from `P.1b-allowlist.md` to `scripts/provenance/allowlist.toml`. The shipped
   `tests/provenance/test_similarity.py` passes with the old list and with the
   replacement alike.
2. Apply `49-p1-r4-blocking-gate.patch` (shown below):
   * the prek hook runs `PROVENANCE_GATE=blocking scripts/provenance/run_gate.sh
     --prerewrite 7de6aed` — hook args are not shell-expanded, so the pin is
     spelled out and must keep equaling `docs/provenance/prerewrite-rev`. It
     uses the default corpus (both external refs and the history pin), so it
     needs the reference checkout; without it, blocking mode refuses to run;
   * the CI step runs blocking with `--prerewrite "$(cat
     docs/provenance/prerewrite-rev)"` and
     `PROVENANCE_REFS="history=${{ github.workspace }}@<pin>:legacy"`: the
     runner has no reference checkout, so its similarity corpus is the
     imported history only, read from the fetched objects (`fetch-depth: 0`).
     No opt-out is set, so an unreadable pin fails the step before any scan
     runs. The pin is spelled in `ci.yaml` and as the `run_gate.sh` default;
     keep the two equal.
3. Delete the import from the tree with **paths only**:

   ```bash
   git rm -r legacy && git commit -m "repository: delete the imported reference history (R.4)"
   ```

   This is deliberately not a patch file: a deletion patch would carry a fresh
   copy of the imported content into `docs/provenance/proposed-patches/`, the
   opposite of what R.4 is for.
4. If `main` history is ever rewritten away from the pin, re-pin in both places
   with the sha of a commit that contains `legacy/`. A dead pin fails a
   blocking run; only `PROVENANCE_ALLOW_MISSING_REFS`, which excuses every
   unreadable ref and prints that it did, turns it into a skip.

## The CI step, measured (scratch clone of `main`, rev 4 applied)

The step was read out of the patched `ci.yaml` and run as written: its `env`
block (`PROVENANCE_JSON_DIR`, `PROVENANCE_GATE`, `PROVENANCE_REFS` with
`${{ github.workspace }}` replaced by the clone root) and its `run` line,
with `PROVENANCE_ALLOW_MISSING_REFS` unset. For the dead-pin row only the
pin inside `PROVENANCE_REFS` was replaced:

| pin in `PROVENANCE_REFS` | result |
|---|---|
| `e4ecd1f…` (as written) | `scan similarity: ran, flagged 0`; `scan prerewrite: ran, flagged 15`; `scan citations: ran, flagged 18`; `provenance gate: blocking mode, exit 1` (prerewrite and citations as on `main` with its own list) |
| `0123456789abcdef0123456789abcdef01234567` (not in the repository) | `run_gate: blocking mode refuses to run with a configured reference missing:` naming the history ref; no scan runs; exit 1 — it **fails**, it does not skip |

## State of blocking mode at delivery — not green

Measured on this branch at `08ce206` and again at `7ea7857` with the rev 4
list, same numbers (`--blocking --prerewrite 7de6aed`,
targets `src tests`, all three refs readable, exit code 1 in both runs):

| allow-list | similarity | prerewrite | citations |
|---|---|---|---|
| shipped (old cumulative list) | ran, flagged 0 | **ran, flagged 18** | **ran, flagged 18** |
| replacement (`P.1b-allowlist.md`) | ran, flagged 0 | **ran, flagged 78** | **ran, flagged 18** |

At `dd5a6fc` (the P.1c tip) the shipped list gave prerewrite 16. The two added
files come from this round's import merges, not from new logic:
`controls/shading.py` was at 0.99 % and is now at 1.04 % (shape) because the
one-statement import header shrank the file's gram count, and
`structure/parse.py`'s new `_reading` import line matches the pre-rewrite tree
exactly (5 exact grams, lines 26-40). With the replacement list the 78 files
are the same set at both commits.

The 18 citation hits are all `tests/r3/**` occurrences of the word "PyLoxone"
in comments and paths — a term the citation scan flags, owned by WP-R R.3's
lane, not by similarity. The prerewrite findings are files whose code matches
the pre-rewrite tree but that the replacement list no longer masks (the old
list masked whole import headers with reference-shaped entries; the
replacement masks this repository's own headers, which do not excuse the
prerewrite scan's windows). R.4 as patched therefore **fails CI from day one**;
the owner decides whether it lands with those findings visible in the scan
output, after the R.3 lane works them off, or with additional allow-list
entries ruled on by the owner.

## Exact diff — 49-p1-r4-blocking-gate.patch

```diff
# P.1 patch 49 (rev 4) — make the provenance gate blocking (R.4).
# Apply with: git apply docs/provenance/proposed-patches/49-p1-r4-blocking-gate.patch
# (git apply; a hand-rolled `patch -p1` may reject the context lines).
# Base: main e4ecd1f; the three files it touches are byte-identical on branch
# wp/P.1-provenance-zero, and it applies there too. Context: two lines, three
# in the run_gate.sh hunk so that every hunk ends on a non-blank line.
#
# Rev 2 set PROVENANCE_ALLOW_MISSING_REFS on the CI step and said the opt-out
# could only excuse the two external refs. It excuses every unreadable ref:
# with a dead history pin the history ref was skipped too and the similarity
# scan read "skipped" (P.1c review, N2). Rev 3 described the fix in this header
# but still carried the rev 2 ci.yaml hunk (P.1d review, B-1). Rev 4 is the
# fix: the CI step names its corpus explicitly —
# PROVENANCE_REFS="history=${{ github.workspace }}@<pin>:legacy" — and sets no
# opt-out, so an unreadable pin fails the step before any scan runs. Measured
# by running the step as this patch writes it, on main with the patch applied:
# real pin "scan similarity: ran, flagged 0"; unreadable pin "blocking mode
# refuses to run with a configured reference missing", exit 1.
#
# What the patch does:
#   * prek hook: PROVENANCE_GATE=blocking, --prerewrite 7de6aed (hook args do
#     not go through a shell, so the pin is spelled out; run_gate.sh re-checks
#     it against docs/provenance/prerewrite-rev in HEAD). Default corpus: both
#     external refs plus the history pin, so the hook needs the reference
#     checkout; without it blocking mode refuses to run.
#   * CI step: blocking, --prerewrite "$(cat docs/provenance/prerewrite-rev)",
#     corpus = the imported history at the pin only (the runner has no
#     reference checkout), read from the fetched objects (fetch-depth: 0). The
#     pin is spelled in two places, ci.yaml and the run_gate.sh default; keep
#     them equal.
#   * run_gate.sh: the default history corpus is read from the pinned commit
#     e4ecd1f02160f0cd9a4196d3648641304d01b289 (an ancestor of main whose tree
#     contains legacy/), overridable with PROVENANCE_HISTORY_PIN, instead of
#     HEAD:legacy, so the corpus survives the deletion of legacy/.
#
# Owner steps, in order:
#   1. merge WP-P.1's commits AND apply the replacement allow-list
#      (P.1b-allowlist.md → scripts/provenance/allowlist.toml); the shipped
#      test suite passes with the old list and with the replacement alike.
#   2. apply this patch.
#   3. delete the imported history with PATHS ONLY:
#        git rm -r legacy && git commit -m "repository: delete the imported reference history (R.4)"
#      — deliberately not a patch file: a deletion patch would carry a fresh
#      copy of the imported content into this directory.
#   4. if main history is ever rewritten away from the pin, re-pin in both
#      places (ci.yaml, and run_gate.sh or PROVENANCE_HISTORY_PIN) with the sha
#      of a commit that contains legacy/. A dead pin fails a blocking run;
#      only PROVENANCE_ALLOW_MISSING_REFS, which excuses every unreadable ref
#      and says so, turns it into a printed skip.
#
# Blocking mode is NOT green at delivery, with either allow-list — measured
# numbers in P.1-r4-blocking.md. The owner decides whether R.4 lands with those
# findings visible in the scan output or after they are worked off.

diff --git a/.github/workflows/ci.yaml b/.github/workflows/ci.yaml
index 97e6502..0478bae 100644
--- a/.github/workflows/ci.yaml
+++ b/.github/workflows/ci.yaml
@@ -152,8 +152,10 @@ jobs:
           python-version: ${{ env.DEFAULT_PYTHON }}
       - run: uv sync --group dev
-      - name: Provenance gate (report-only)
+      - name: Provenance gate (blocking, R.4)
         env:
           PROVENANCE_JSON_DIR: provenance
-        run: uv run --no-sync scripts/provenance/run_gate.sh
+          PROVENANCE_GATE: blocking
+          PROVENANCE_REFS: "history=${{ github.workspace }}@e4ecd1f02160f0cd9a4196d3648641304d01b289:legacy"
+        run: uv run --no-sync scripts/provenance/run_gate.sh --prerewrite "$(cat docs/provenance/prerewrite-rev)"
       - uses: actions/upload-artifact@v5
         if: always()
diff --git a/.pre-commit-config.yaml b/.pre-commit-config.yaml
index b4f93a6..05006fa 100644
--- a/.pre-commit-config.yaml
+++ b/.pre-commit-config.yaml
@@ -92,10 +92,16 @@ repos:
         files: ^(AGENTS\.md|.*/AGENTS\.md|CLAUDE\.md|\.github/|\.agents/|\.claude/|opencode\.json|\.gemini/|\.gitignore|tests/meta/)

+      # The --prerewrite value must equal docs/provenance/prerewrite-rev; hook
+      # args are not run through a shell, so the pin is spelled out here and
+      # run_gate.sh re-checks it against the copy committed in HEAD.
       - id: provenance-gate
-        name: provenance gate (report-only until WP-R R.3)
+        name: provenance gate (blocking, R.4)
         entry: scripts/provenance/run_gate.sh
+        args: ["--prerewrite", "7de6aed"]
         language: script
         pass_filenames: false
         always_run: true
+        env:
+          PROVENANCE_GATE: blocking

       - id: pytest-fast
diff --git a/scripts/provenance/run_gate.sh b/scripts/provenance/run_gate.sh
index 1738c33..9c1a204 100755
--- a/scripts/provenance/run_gate.sh
+++ b/scripts/provenance/run_gate.sh
@@ -52,6 +52,10 @@
 #                        scan that ran on the whole corpus keeps "ran, flagged
 #                        N". A scan that skipped a configured ref never reads
 #                        like one that judged the full corpus (finding G-11)
+#   PROVENANCE_HISTORY_PIN
+#                        the commit the imported-history corpus is read from
+#                        (default: the R.4 pin baked in below; it must be an
+#                        ancestor whose tree still contains legacy/)
 #   PROVENANCE_TARGETS   paths to scan (default: "src tests")
 #   PROVENANCE_ALLOWLIST allow-list TOML (default: scripts/provenance/allowlist.toml)
 #   PROVENANCE_CACHE_DIR fingerprint-set cache dir (default: the user cache dir)
@@ -355,7 +359,13 @@ if [ "${#REFS[@]}" -eq 0 ]; then
         refs_configured=$((refs_configured + 1))
         refs_skipped=$((refs_skipped + 1))
     fi
-    [ -d legacy ] && REFS+=("history=${REPO}@HEAD:legacy")
+    # R.4 (WP-P.1): legacy/ leaves the tree; the imported history stays a corpus
+    # through a pinned commit, read from git objects only. The pin is an
+    # ancestor of main and its tree still contains legacy/, so it survives
+    # branch squash-merges. Re-pin via PROVENANCE_HISTORY_PIN if main history is
+    # ever rewritten away from it; blocking mode refuses a dead ref silently
+    # only when the host sets PROVENANCE_ALLOW_MISSING_REFS.
+    REFS+=("history=${REPO}@${PROVENANCE_HISTORY_PIN:-e4ecd1f02160f0cd9a4196d3648641304d01b289}:legacy")
 fi

 REF_ARGS=()
```
