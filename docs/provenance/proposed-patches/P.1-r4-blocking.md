# P.1 → R.4: make the provenance gate blocking and retire `legacy/`

Text-only proposal (WP-P.1, owner decision). Nothing here is applied by the
package; the exact diffs are delivered as
`docs/provenance/proposed-patches/49-p1-r4-blocking-gate.patch` and reproduced
below. Base for every hunk: commit `62c6d8ab7528d7e33ed0704dbbd967ed90c01cab` (branch
`wp/P.1-provenance-zero`, before the patches commit).

## Why now

WP-P.1 drove the similarity scan to **0 hits and 0 excused windows** over
`src/` and `tests/` (report: `docs/rework/reports/WP-P.1.md`), and patches 47
and 48 clear the two flagged regions in the protected scan scripts. R.4 turns
the gate from information into a wall.

## Owner steps, in order

1. Merge WP-P.1 (its commits plus patches
   `46-p1-allowlist-drop-unused-entries.patch`,
   `47-p1-guard-policy-json-envelope-helper.patch`,
   `48-p1-similarity-single-use-from-imports.patch` — 47 additionally requires
   mirroring the new `scripts/guard/_policy.py` bytes into
   `ha-loxone-miniserver/scripts/guard/` and regenerating both
   `PARITY.sha256` files in the same owner commit).
2. Apply `49-p1-r4-blocking-gate.patch` (shown below): the prek hook and the CI
   job run `PROVENANCE_GATE=blocking`; the imported-history corpus ref pins to
   `62c6d8ab7528d7e33ed0704dbbd967ed90c01cab` — the last commit whose tree still contains `legacy/` — so the
   corpus survives the deletion. Blocking mode also needs
   `--prerewrite $(cat docs/provenance/prerewrite-rev)`; the hook path already
   supplies it.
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
   fails loudly instead of shrinking the corpus.

## State of blocking mode at delivery

Measured on a scratch checkout with all of the above applied
(`--blocking --prerewrite 7de6aed`, targets `src tests
scripts/guard/_policy.py scripts/provenance/similarity.py`, all three refs
readable):

- `scan similarity: ran, flagged 0` — the wall holds with no findings.
- `scan prerewrite: ran, flagged 16` and `scan citations: ran, flagged 43`
  are pre-existing findings outside P.1's scope (similarity only); the owner
  decides whether R.4 lands with them, or after they are worked off.

## Exact diff — 49-p1-r4-blocking-gate.patch

```diff
# P.1 patch 49 — make the provenance gate blocking and retire legacy/ (R.4).
# Base: 62c6d8ab7528d7e33ed0704dbbd967ed90c01cab. Owner steps, in order:
#   1. apply this patch (prek hook + CI job go PROVENANCE_GATE=blocking; the
#      history ref pins to 62c6d8ab7528d7e33ed0704dbbd967ed90c01cab, the last commit before legacy/ leaves the
#      tree);
#   2. `git rm -r legacy` and commit — intentionally NOT a patch here: the
#      deletion is paths-only by WP-P.1 instruction, so no copy of the imported
#      history's content may land in a proposed patch;
#   3. if main history is ever rewritten or squash-merged away from the pin,
#      re-pin via PROVENANCE_HISTORY_PIN (blocking mode refuses a missing ref).
# Before applying: WP-P.1's own commits + patches 46-48 must be merged, since
# blocking mode fails on any similarity hit (46 keeps the allow-list honest;
# 47/48 clear the two protected script files).

diff --git a/.github/workflows/ci.yaml b/.github/workflows/ci.yaml
index 97e6502..82ef546 100644
--- a/.github/workflows/ci.yaml
+++ b/.github/workflows/ci.yaml
@@ -137,23 +137,24 @@ jobs:
         run: uv run --no-sync prek run gitleaks --all-files

   # ---------------------------------------------------------------------------
-  # provenance: the WP-R gate. Report-only until R.3 lands, so the job is
-  # information, not a wall: it prints both scans and uploads them. R.4 makes it
-  # blocking (PROVENANCE_GATE=blocking) once no ported file is left.
+  # provenance: the WP-R gate, blocking since R.4 (WP-P.1 took the similarity
+  # scan to zero hits and zero excuses over src/ and tests/): it prints both
+  # scans, uploads them and fails the job on a finding.
   # ---------------------------------------------------------------------------
   provenance:
     runs-on: ubuntu-latest
     steps:
       - uses: actions/checkout@v7
         with:
-          fetch-depth: 0            # the imported history under legacy/ is a corpus
+          fetch-depth: 0            # the pinned history corpus is read from git objects
       - uses: astral-sh/setup-uv@v7
         with:
           python-version: ${{ env.DEFAULT_PYTHON }}
       - run: uv sync --group dev
-      - name: Provenance gate (report-only)
+      - name: Provenance gate
         env:
           PROVENANCE_JSON_DIR: provenance
+          PROVENANCE_GATE: blocking
         run: uv run --no-sync scripts/provenance/run_gate.sh
       - uses: actions/upload-artifact@v5
         if: always()
diff --git a/.pre-commit-config.yaml b/.pre-commit-config.yaml
index b4f93a6..0f23e31 100644
--- a/.pre-commit-config.yaml
+++ b/.pre-commit-config.yaml
@@ -92,11 +92,13 @@ repos:
         files: ^(AGENTS\.md|.*/AGENTS\.md|CLAUDE\.md|\.github/|\.agents/|\.claude/|opencode\.json|\.gemini/|\.gitignore|tests/meta/)

       - id: provenance-gate
-        name: provenance gate (report-only until WP-R R.3)
+        name: provenance gate
         entry: scripts/provenance/run_gate.sh
         language: script
         pass_filenames: false
         always_run: true
+        env:
+          PROVENANCE_GATE: blocking

       - id: pytest-fast
         name: pytest (fast subset, no network)
diff --git a/scripts/provenance/run_gate.sh b/scripts/provenance/run_gate.sh
index 1738c33..5729245 100755
--- a/scripts/provenance/run_gate.sh
+++ b/scripts/provenance/run_gate.sh
@@ -52,6 +52,9 @@
 #                        scan that ran on the whole corpus keeps "ran, flagged
 #                        N". A scan that skipped a configured ref never reads
 #                        like one that judged the full corpus (finding G-11)
+#   PROVENANCE_HISTORY_PIN
+#                        the commit the imported-history corpus is read from (default:
+#                        the R.4 pin baked in below)
 #   PROVENANCE_TARGETS   paths to scan (default: "src tests")
 #   PROVENANCE_ALLOWLIST allow-list TOML (default: scripts/provenance/allowlist.toml)
 #   PROVENANCE_CACHE_DIR fingerprint-set cache dir (default: the user cache dir)
@@ -305,7 +308,7 @@ fi
 # requires it and it flags files the pinned commit misses, finding L-6) — in
 # report mode when that ref resolves *inside the reference repository*, in
 # blocking mode always configured so it cannot be skipped in silence (G-11);
-# and the imported history under legacy/ while it exists (R.4 removes it).
+# and the imported history under legacy/, read from a pinned commit (R.4).
 missing_refs=() # configured, blocking, unreadable, no opt-out: fatal
 skipped_refs=() # unreadable here but noted (report mode, or the opt-out)
 note() { echo "  $*"; }
@@ -355,7 +358,10 @@ if [ "${#REFS[@]}" -eq 0 ]; then
         refs_configured=$((refs_configured + 1))
         refs_skipped=$((refs_skipped + 1))
     fi
-    [ -d legacy ] && REFS+=("history=${REPO}@HEAD:legacy")
+    # R.4 (WP-P.1): legacy/ is deleted from the tree; the imported history stays
+    # a corpus through the pinned commit, read from git objects only. Re-pin by
+    # setting PROVENANCE_HISTORY_PIN when the pinned commit is filtered away.
+    REFS+=("history=${REPO}@${PROVENANCE_HISTORY_PIN:-62c6d8ab7528d7e33ed0704dbbd967ed90c01cab}:legacy")
 fi

 REF_ARGS=()
```
