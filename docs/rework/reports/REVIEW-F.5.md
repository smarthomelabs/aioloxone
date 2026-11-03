# REVIEW-F.5 — CI that scans, release that ships only the library

Reviewed: `wp/F.5-ci-release-packaging` @ `17d91b2` (8 commits on `d31f318`) against
`main` @ `73d6fca` — **`main` moved under the branch during review: WP-F.8 merged
(`58284fb`, incl. `3706fa8`) after the branch was rebased onto `d31f318`.** The
merge simulation below is against `73d6fca`, the tree the orchestrator will merge
into. Review worktree `.wt/review-F.5` (branch `review/F.5-findings`); throw-away
detached worktrees for patch application, merge simulation and reference-clone
fingerprinting, all removed after. No file but this one was touched; nothing pushed.

Artifacts reviewed against `docs/rework/prompts/WP-F.5-ci-release-packaging.md`
(binding scope) and `docs/rework/queue/REVIEW-template.md`; the report
`docs/rework/reports/WP-F.5.md` read only as a claims ledger.

## Findings

1. `[PROBLEM]` `docs/provenance/owner-patches/README.md:13` vs `:33-41` — the
   branch corrects the `02b` state in “State, honestly” (applied, with `44b9a80`,
   the live config lines and a clean `-R`) but leaves the **table row** saying
   “not applied; only for the R.3 window, revert in R.4”. The file contradicts
   itself: the row the owner reads first is the wrong half. Fix (one line):
   change the `when` cell to “applied (`44b9a80`, 2026-11-02) for the R.3
   window; revert in R.4”. The report §5 ruling itself is right (see the 02b
   ruling below) — the branch simply did not finish the edit it justified.
2. `[PROBLEM]` `.gitleaks.toml` edited **in place** (`4c5f909`) although the
   repository’s agent-guard layer declares it owner-only: `scripts/guard/guard_paths.sh:51`
   lists it in `OWNER_ONLY` since the repo seed (`18b59c9`), present at the
   branch base `a85e084` and at current `main`, and pending patch `08` would add
   it to `protected-paths.txt` and `CODEOWNERS` too. Mitigating: the package
   prompt’s protected-files table does **not** list `.gitleaks.toml` (only
   `ci.yaml`, `release.yaml`, `.pre-commit-config.yaml`), the `check_protected.sh`
   commit hook does not block it, and the prompt’s Tests section requires the
   history scan to be green — which needs the allowlists. The content is
   audited clean (all 15 values synthetic, see the audit below), so this is a
   delivery-route ruling, not a safety defect. Owner, choose one: (a) accept —
   add one state note to the owner-patches README that the WP-F.5 branch was
   authorised to edit `.gitleaks.toml` directly; or (b) route it — move the same
   hunks into `12b-gitleaks-allowlists.patch` and revert `4c5f909`’s config half
   (keeping `tests/test_gitleaks_allowlist.py`, which is not protected).
3. `[SUGGESTION]` `.gitleaks.toml` (last entry) `commits = ["b3796a22…"]` names
   a commit reachable **only** from the local `wp/A.2-day-wip` branch — not from
   `main`, not from this branch. A CI history scan can never reach it, so the
   entry is inert in CI; it only matters if that WIP branch is ever pushed or
   merged, where it would permanently suppress that commit’s JWT-shaped test
   value. The value is verified synthetic (22 chars, one dot instead of two, a
   leet-looking suffix, and the very next source line asserts on a literal
   fake-secret word). Fix: say so in the entry’s `description` (“reachable only
   from the owner’s pre-clean-room wip branch”), or drop it with that branch’s GC.
4. `[SUGGESTION]` `.gitleaks.toml` “Prose … not a key” entry is `paths`-only:
   it suppresses **every** finding in the two named doc files, not just the AES
   sentences. `tests/test_gitleaks_allowlist.py::test_no_allowlist_path_reaches_the_sensitive_trees`
   guards `src/` and `tests/fixtures/recorded/` but not future real values in
   those two files. Fix: add a `regexes` (the AES key/IV sentence shape)
   alongside `paths` so the entry names the shape, per the report’s own
   “each *shape*, not each directory” claim.
5. `[SUGGESTION]` apply-order claims are false (measured): the four patches are
   **order-independent** — `12` alone applies to pristine `d31f318`, `11`
   applies after `12`, `12` after `13`. README:43-46 (“`12`’s hunk offsets
   assume `11` has landed”) and report §4 overstate a dependency. Harmless
   (numbered order is still correct advice); fix the sentence, or keep it as
   convention and drop the measured-sounding claim.
6. `[NIT]` report §7.2: patch `12` “removed two [tag-pinned `uses:`] from the
   `secrets` job” — the diff removes one (`astral-sh/setup-uv@v7`;
   `actions/checkout@v7` stays). The surviving count of 15 is right (16 → 15,
   measured: `checkout@v7` ×7 + `setup-uv@v7` ×6 + `upload-artifact@v5` ×2).
7. `[NIT]` scan figures are ref-set dependent and should say so: the history
   scan on a single-branch clone of the branch tip measures **396 commits /
   6.65 MB** (429 reachable commits, 33 empty/merge skipped), against the
   report’s 428 / 7.20 MB; the 15 findings and the clean result reproduce
   exactly. Likewise “before” sdist is 547 listing entries on today’s tree vs
   the report’s 523 at `a85e084` — the tree grew. The claims are plausible for
   an all-refs scan; state the ref set next to the numbers.
8. `[NIT]` `tests/provenance/test_git_env.py:11` — “These two tests hold both
   halves” while the module has three test functions.
9. `[NIT][PRE-EXISTING]` report-only mode stays green when a scan *errors*
   (`run_gate.sh:223-227` turns rc≥2 into “ran, error” and report mode still
   exits 0). F.1 design, not an F.5 defect; patch `11`’s `Corpus resolved` step
   closes the vacuous-*skip* (the L-7 case) but not the erroring-*scan* case.
   Cheap hardening for R.4 or a follow-up step: grep the summary for
   `ran, error`.

## Audit of the 15 allowlisted history values (rule-2 check)

Reproduced with gitleaks **8.28.0** (published binary; patch `12`’s
`GITLEAKS_SHA256` matches the linux_x64 digest in the release’s
`checksums.txt`) on a single-branch clone, scanning with **main’s** config:
**15 findings**, identical set to the report. Every one verified synthetic:
a doubled counting-hex pattern and an ascending-hex key/salt pair with a
visible digit-run pattern (crypto/auth tests), hex-with-dashes NFC values
built from zero/`ff` runs plus two `xx<digit>` placeholders, two prose
sentences about AES key+IV, and the 22-char single-dot `eyJ…`-shaped WIP
value described in finding 3. Nothing in `src/` or `tests/fixtures/recorded/`;
both trees deliberately not allowlisted, and pinned against by
`test_no_allowlist_path_reaches_the_sensitive_trees`. Probe (throw-away clone):
a JWT-shaped and a digit-shaped NFC synthetic value report in `dir` mode
(2 findings) and disappear after deletion; a `FAKE_*`-named value is
suppressed by the `regexTarget = "line"` rule — the trade the config
documents, guarded by `test_a_digit_shaped_nfc_code_is_not_allowlisted`.

## The `02b` ruling

**`02b` is applied — the branch’s correction is right, `main`’s note was wrong.**
Measured three ways: `44b9a80` “chore: apply WP-R owner patch 02b for the R.3
window” (2026-11-02) is an ancestor of `main`; `.claude/settings.json:20-25`
carries the five unconditional denies (`legacy/**`, `~/github/PyLoxone/**`,
`~/github/wt/**PyLoxone*`, `git log -p`, `git blame`) and `opencode.json:8-12`
its `read` deny block; `git apply -R --check` on `02b` is clean on `d31f318`,
on the branch tip **and** on `73d6fca`. What the owner should now believe:
02b’s denies are **live in every agent session today**, not queued for the R.3
window; tonight’s merge instruction “apply 05–08; 02b/07 are the R.3 window”
must drop 02b from the apply list (07 is genuinely unapplied — `external_directory`
is still `deny`, and `git apply --check 07` still passes). Whether to revert 02b
before R.3 ends is a separate owner decision (its cost — reviewers lose
`git show`/`git blame` — is already being paid). F.5 shipped the correction
faithfully; only the table row lags (finding 1).

## Merge surface (measured against `main` = `73d6fca`, F.8 already merged)

`git merge --no-ff --no-commit wp/F.5-ci-release-packaging` in a throw-away
detached worktree conflicts in **exactly two files** —
`tests/provenance/test_run_gate.py` (4 hunks) and `tests/provenance/test_similarity.py`
(2 hunks): F.5’s `311c1e6` (`git_env.py` helper) vs F.8’s `3706fa8` (inline
scrub + `-c core.hooksPath=/dev/null`), which landed after the branch was
rebased. Everything else auto-merges: CHANGELOG (both `### Changed` entries),
owner-patches README, night log (the branch does **not** touch it — the
`git diff main..HEAD` deletion lines are the newer main-side rows, kept by the
merge), `run_gate.sh`, `.gitleaks.toml`, `pyproject.toml`.

**Duplicate or layered?** Layered, and the merge should keep all layers:
the root `conftest.py` (`3354464`) scrubs `os.environ` once for the whole
process; `git_env.isolated_env()` (tests) scrubs a **superset** per subprocess
— `GIT_REPO_ENV` (9 vars) ⊇ conftest (7) ∪ `3706fa8`’s regex (6, which lacks
`GIT_COMMON_DIR`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_SPARSE_CHECKOUT`) —
and `git_identity()` pins author, config and `HOME`; `similarity.py`’s own
scrub (`3706fa8`) must stay because the script runs under prek/CI, outside
pytest, and cannot import from `tests/`; `core.hooksPath=/dev/null` guards a
different vector (clone-local hooks) that no env scrub covers. Owner question 9
(“fold the halves?”): folding saves ~40 lines and re-opens the poisoned-hook
test matrix — not worth it now; if the owner wants one scrub list repo-wide,
that is an R.4 task with its own non-vacuity run.

**Recommended resolution (applied in the sim, green — keep the F.8 hooksPath
lines, keep the F.5 env helper):**

- `test_run_gate.py`: take the F.5 side in all 4 hunks (docstrings +
  `isolated_env` / `isolated_env(**git_identity(repo))`); keep the auto-merged
  `subprocess.run([GIT, "-c", "core.hooksPath=/dev/null", *command], …)` line;
  delete F.8’s now-dead `_GIT_CONTEXT`/`_scrub_git_context`/`_git_env` block and
  replace its two remaining call sites in the prerewrite test
  (`env=_scrub_git_context()`) with `env=isolated_env()`.
- `test_similarity.py`: take the F.5 side in both hunks; **re-add**
  `-c core.hooksPath=/dev/null` to the `_git` `subprocess.run` (the F.5 side
  alone would silently drop F.8’s round-1 requirement — this is the one trap in
  the merge; note `git checkout --theirs` is the wrong tool here, it discards
  the auto-merged F.8 hunks); delete the dead `_GIT_CONTEXT` line and the
  `import re`/`import os` that came with it.

Post-resolution measurement in the sim: `166 passed` (the requested four
suites), `tests/provenance` **129 passed under `GIT_DIR=.`** (F.8’s
non-vacuity survives the merge), `ruff check` / `ruff format --check` /
`mypy` clean, `uv run --no-sync prek run --all-files` **every hook Passed**
(report-only provenance hook included). Merge in `.wt/main` only (clean),
`git -C …/.wt/main merge --no-ff wp/F.5-ci-release-packaging`, resolve the two
files as above; `uv.lock` stays untouched (patch 09 still pending — it applies
clean, the lock holds none of its three dev tools).

## Claim-by-claim reproduction

| claim (report §) | measured here | verdict |
|---|---|---|
| sdist 523 → 185, wheel 50, gate exit 0/1/2 (§1, §8) | `uv build`: sdist **185**, wheel **50**; gate exit **0** with the one named `ALLOWED_UNTIL_R3` exception line; old-style `exclude = ["/legacy"]` rebuild → exit **1**, “40 printed + 248 more” (273 on their tree); empty `dist/` → exit **2** | reproduced |
| gate non-vacuity: drop include list → test fails (§1) | rebuild with the include list removed flags paperwork + agent-config offenders; `test_built_artefacts_carry_no_repository_process_files` is the same code path | reproduced |
| history scan 0 → 428 commits, 15 findings → 0 (§2, §8) | main’s hook command on a clean checkout: **0 commits scanned** (the L-15 defect, reproduced); honest scan on the branch clone: **396 commits / 6.65 MB / no leaks**; main’s config on the same clone: **15 findings**, identical set, all synthetic; commit-scoped scan of `b3796a2`: 1 leak with main’s config, 0 with the branch’s | reproduced modulo ref-set (finding 7) |
| allowlist test pin + non-vacuity (§2) | delete hex-with-dashes regex → `test_synthetic_nfc_values_stay_allowlisted` **fails**; widen `FAKE_*` to `.*` → both tightness tests **fail**; restore → 8/8 pass | reproduced |
| corpus gate 43 / 11126 / 113 / flagged 12 / citations 902 / exit 0 (§3) | blobless clone (not read), patch-11 ref spec verbatim: **43 files, 11 126 fingerprints, 113 scanned, similarity ran, flagged 12 (same 12 files), citations ran, flagged 902, exit 0**; 2 cache files written; `origin/master = 026e8b93…`, `d266d8e` unreachable exactly as the patch’s warning path describes | reproduced exactly |
| blocking exit 1 on configured-missing-ref, report-only 0, bad arg 2 (§3) | measured **1 / 0 / 2**; `Corpus resolved` fragment: exit **1** with `::error::` on empty `PROVENANCE_REFS`, 0 otherwise | reproduced |
| patches 11–14: alone + in order on `d31f318` and tip; 3 files +193 −12 (§4) | all four `git apply --check` clean **alone** and the **sequence** on detached `d31f318` and on the tip; `3 files changed, 193 insertions(+), 12 deletions(-)` | reproduced |
| actionlint 1.7.7 clean on the patched pair (§4) | downloaded 1.7.7: patched pair **exit 0**, pristine main exit 0 | reproduced |
| `run_gate.sh` → `uv run --no-sync` (one line expected) | **three** scan call sites + rationale comment; no other logic change | claim holds, change is slightly larger than “one line” |
| no protected file edited (§header) | `ci.yaml`, `release.yaml`, `release/SKILL.md`, `.pre-commit-config.yaml`, `uv.lock`, `conftest.py`, night log all **byte-identical to `d31f318` and to `73d6fca`**; `.gitleaks.toml` differs — finding 2 | holds except finding 2 |
| SHA pins (§4, patch 14) | all six `ls-remote`-verified against their tags (`pypa` tag is annotated; pinned = peeled commit); only new `uses:` outside main is `actions/cache` by SHA — **no new tag-pinned action**; 15 tag-pinned remain in ci.yaml, none introduced | reproduced |
| patch 14 adds no publishing behaviour | `publish` step unchanged (trusted publishing, no tokens); job gains gates + tag/artefact match + content gate; SKILL.md change is pre-tag checklist prose | confirmed |
| README 15 rows = 15 patch files, “Fifteen patch files”, 09/10/11–14 pending | rows 15, files 15; patch 09 still applies clean and the lock holds none of its tools | reproduced (02b row aside — finding 1) |
| 1827 passed, coverage ≥95 % (§8) | `uv run --no-sync pytest` → **1827 passed** on the branch tip | reproduced |
| trailers / secrets | `git log d31f318..HEAD --format=%B` trailer grep **empty**; added-lines scanned with the strict config: 1 flag, the new test file’s own named `FAKE_AES_KEY` constant (suppressed by design); `example.invalid` identities, public URLs only | clean |

## Decision

**NOT MERGED** — two findings need action before the merge, one of them the
owner’s ruling:

1. finding 1: one-line table-row fix (author: fixer, trivial).
2. finding 2: owner ruling on the in-place `.gitleaks.toml` edit — accept with a
   state note, or re-route as patch `12b`. Nothing in the content is unsafe.

With those two closed (≈15 minutes plus one owner word), this branch is ready
to merge into `73d6fca` with the two-file conflict resolution recorded above;
every mechanical claim reproduced exactly, including the two non-vacuity proofs,
the corpus gate’s five numbers, and the F.8-overlap resolution passing the
poisoned-env suite and `prek run --all-files`.

Overall assessment: request changes (the two items above); no other red.
