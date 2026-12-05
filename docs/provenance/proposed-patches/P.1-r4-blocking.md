# P.1 → R.4: make the provenance gate blocking and retire `legacy/`

Text-only proposal (WP-P.1, owner decision). Nothing here is applied by the
package. The exact diff is
`docs/provenance/proposed-patches/49-p1-r4-blocking-gate.patch` — **rev 2**,
superseding the first delivery — and is reproduced below. Apply it with
`git apply` (a hand-rolled `patch -p1` may reject the context lines). Base:
commit `3e5bed7` of branch `wp/P.1-provenance-zero`.

Rev 2 fixes three defects the P.1b review found in rev 1: the hook never
passed `--prerewrite` (so it could not run the wall it claimed); the history
corpus was pinned to a branch-only commit a squash-merge would erase (now
`e4ecd1f02160f0cd9a4196d3648641304d01b289`, an ancestor of `main` whose tree
still contains `legacy/` — verified with `git merge-base --is-ancestor` and
`git ls-tree`); and the state section claimed a green wall. It is not green,
with either allow-list. Numbers below.

## Why now

WP-P.1 drove the similarity scan to **0 hits and 0 excused windows** over
`src/` and `tests/` with a facts-and-idioms allow-list (report:
`docs/rework/reports/WP-P.1.md`, §9), and patches 47 and 48 clear the two
flagged regions in the protected scan scripts. R.4 turns the gate from
information into a wall.

## Owner steps, in order

1. Merge WP-P.1 (its commits plus patches
   `47-p1-guard-policy-json-envelope-helper.patch`,
   `48-p1-similarity-single-use-from-imports.patch` — 47 additionally requires
   mirroring the new `scripts/guard/_policy.py` bytes into
   `ha-loxone-miniserver/scripts/guard/` and regenerating both `PARITY.sha256`
   files in the same owner commit) **and** apply the replacement allow-list
   from `P.1b-allowlist.md` to `scripts/provenance/allowlist.toml`. That
   patch ships together with the golden-fixture segment the shipped
   `tests/provenance/test_similarity.py` needs; the suite passes with the old
   list and with the replacement alike (measured on a scratch checkout).
2. Apply `49-p1-r4-blocking-gate.patch` (shown below): the prek hook runs
   `PROVENANCE_GATE=blocking scripts/provenance/run_gate.sh --prerewrite
   7de6aed` — hook args are not shell-expanded, so the pin is spelled out and
   must keep equaling `docs/provenance/prerewrite-rev`; the CI step passes
   `--prerewrite "$(cat docs/provenance/prerewrite-rev)"` and sets
   `PROVENANCE_ALLOW_MISSING_REFS` **for that step only**. The runner has no
   PyLoxone checkout, so the opt-out can only ever excuse the two external
   refs (`reference`, `reference-current`); the history ref resolves from the
   fetched objects (`fetch-depth: 0`) and the pre-rewrite scan reads the pin
   from this repository. `run_gate.sh` prints that the variable was set and
   names every ref it skipped — a skipped ref never passes as a scanned one.
3. Delete the import from the tree with **paths only**:

   ```bash
   git rm -r legacy && git commit -m "repository: delete the imported reference history (R.4)"
   ```

   This is deliberately not a patch file: a deletion patch would carry a fresh
   copy of the imported content into `docs/provenance/proposed-patches/`, the
   opposite of what R.4 is for.
4. If `main` history is ever rewritten or the branch is squash-merged away from
   the pin, re-pin with `PROVENANCE_HISTORY_PIN=<sha of a commit that contains
   legacy/>` — blocking mode refuses a missing configured ref, so a dead pin
   fails loudly instead of shrinking the corpus (unless the host itself sets
   the opt-out, which `run_gate.sh` always announces).

## State of blocking mode at delivery — not green

Measured on this branch at `3e5bed7` (`--blocking --prerewrite 7de6aed`,
targets `src tests`, all three refs readable, exit code 1 in both runs):

| allow-list | similarity | prerewrite | citations |
|---|---|---|---|
| shipped (old cumulative list) | ran, flagged 0 | **ran, flagged 16** | **ran, flagged 18** |
| replacement (`P.1b-allowlist.md`) | ran, flagged 0 | **ran, flagged 78** | **ran, flagged 18** |

The 18 citation hits are all `tests/r3/**` occurrences of the word "PyLoxone"
in comments and paths — a term the citation scan flags, owned by WP-R R.3's
lane, not by similarity. The prerewrite findings are files whose code matches
the pre-rewrite tree but that the narrower replacement list no longer masks
(the old list masked whole import headers with reference-shaped entries; the
replacement masks this repository's own headers, which do not excuse the
prerewrite scan's windows). R.4 as patched therefore **fails CI from day one**;
the owner decides whether it lands with those findings visible in the scan
output, after the R.3 lane works them off, or with additional allow-list
entries ruled on by the owner. The wall itself works: `scan similarity: ran,
flagged 0` with the replacement list, and both scans fail the run.

## Exact diff — 49-p1-r4-blocking-gate.patch

```diff
# P.1 patch 49 (rev 2) — make the provenance gate blocking (R.4).
# Apply with: git apply docs/provenance/proposed-patches/49-p1-r4-blocking-gate.patch
# (git apply; a hand-rolled `patch -p1` may reject the context lines).
# Base: commit 3e5bed7 of branch wp/P.1-provenance-zero.
#
# This rev replaces the first delivery, which was wrong in three ways:
#   * the hook never passed --prerewrite, so the hook could not run the wall it
#     claimed to run; it now passes --prerewrite 7de6aed, which must equal
#     docs/provenance/prerewrite-rev (hook args do not go through a shell, so
#     the pin is spelled out; run_gate.sh re-checks it against HEAD's copy);
#   * the history corpus was pinned to 62c6d8ab…, a branch-only commit that a
#     squash-merge would erase; it is pinned to
#     e4ecd1f02160f0cd9a4196d3648641304d01b289, an ancestor of main whose tree
#     still contains legacy/ (verified with git merge-base and git ls-tree);
#   * the state section claimed a green wall. It is not green with either
#     allow-list; see P.1-r4-blocking.md for the measured numbers.
#
# Owner steps, in order:
#   1. merge WP-P.1's commits AND apply the replacement allow-list
#      (P.1b-allowlist.md → scripts/provenance/allowlist.toml). The replacement
#      ships together with the golden-fixture segment in
#      tests/provenance/test_similarity.py's pair (WP-P.1 commit "tests: give
#      the golden pair a masked-by-both-lists segment"); the shipped test suite
#      passes with the old list and with the replacement alike.
#   2. apply this patch: prek hook and CI step go blocking; CI passes
#      --prerewrite from docs/provenance/prerewrite-rev and sets
#      PROVENANCE_ALLOW_MISSING_REFS for the step only. That runner has no
#      PyLoxone checkout, so the opt-out can only ever excuse the two external
#      refs; run_gate.sh prints that the variable was set and names each
#      skipped ref, and the history ref resolves from the fetched objects.
#   3. delete the imported history with PATHS ONLY:
#        git rm -r legacy && git commit -m "repository: delete the imported reference history (R.4)"
#      — deliberately not a patch file: a deletion patch would carry a fresh
#      copy of the imported content into this directory.
#   4. if main history is ever rewritten away from the pin, re-pin with
#      PROVENANCE_HISTORY_PIN=<sha of a commit that contains legacy/>; blocking
#      mode refuses a dead configured ref instead of shrinking the corpus.
#
# Blocking mode is NOT green at delivery, with either allow-list — see the
# measured numbers in P.1-r4-blocking.md. The owner decides whether R.4 lands
# with those findings visible in the scan output or after they are worked off.

diff --git a/.github/workflows/ci.yaml b/.github/workflows/ci.yaml
index 97e6502..38f4f37 100644
--- a/.github/workflows/ci.yaml
+++ b/.github/workflows/ci.yaml
@@ -151,10 +151,18 @@ jobs:
         with:
           python-version: ${{ env.DEFAULT_PYTHON }}
       - run: uv sync --group dev
-      - name: Provenance gate (report-only)
+      - name: Provenance gate (blocking, R.4)
         env:
           PROVENANCE_JSON_DIR: provenance
-        run: uv run --no-sync scripts/provenance/run_gate.sh
+          PROVENANCE_GATE: blocking
+          # This runner has no PyLoxone checkout, so exactly the two external
+          # refs (reference, reference-current) can be missing here; the
+          # history ref resolves from the fetched objects (fetch-depth: 0) and
+          # the pre-rewrite scan reads the pin from this repository. The opt-out
+          # therefore only ever excuses those two refs, and run_gate.sh prints
+          # that the variable was set and names every ref it skipped.
+          PROVENANCE_ALLOW_MISSING_REFS: "1"
+        run: uv run --no-sync scripts/provenance/run_gate.sh --prerewrite "$(cat docs/provenance/prerewrite-rev)"
       - uses: actions/upload-artifact@v5
         if: always()
         with:
diff --git a/.pre-commit-config.yaml b/.pre-commit-config.yaml
index b4f93a6..05006fa 100644
--- a/.pre-commit-config.yaml
+++ b/.pre-commit-config.yaml
@@ -91,12 +91,18 @@ repos:
         pass_filenames: false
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
         name: pytest (fast subset, no network)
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
