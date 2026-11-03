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

---

# Second pass — round 2 (`d8f0f7b`) + rebase resolution + merge surface

Reviewed: `wp/F.5-ci-release-packaging` @ `d8f0f7b` (rebased onto `9a9955c`) from
`.wt/review-F.5b` (branch `review/F.5-findings-b`). Delta: round-1 finding 1+2 closure
(commit `d8f0f7b`: patch `12b`, README, reworked `tests/test_gitleaks_allowlist.py`)
plus the rebase-resolved `tests/provenance/{test_run_gate,test_similarity}.py`
(F.8 `3706fa8` overlap). Content compared against the first-pass lineage at
`17d91b2` (shas differ by rebase; file contents diffed directly). Throw-away
detached worktrees and clones under `$TMPDIR`, all removed after; the shared
checkout and `.wt/main` were never touched; nothing repaired, nothing pushed.

**Process observation, stated before any verdict.** Local `main` moved twice during
this review and now **already contains the branch**: merge `17b2097` (committer
2026-11-03 15:30, parents `9a9955c` + `d8f0f7b`), then `eb44f0a` (the round-1
report, content-identical to `2386300`), then `73a8774` (night log: “WP-F.5 merge
and the second `core.bare` repair”). The merge therefore **preceded this second
pass**; `git merge-base main HEAD` is `d8f0f7b` = the branch tip, so “merge
simulation” is trivially conflict-free and the four merged-tree suites were
measured in this worktree (its tree is the merged tree modulo `docs/` only).
Nothing is pushed — `origin/main` is still `cdcfdce` — so the history is local and
the owner's to keep or unwind; the verdict below is about the content. No
`core.bare`-type config anomaly surfaced in this review's worktrees and no worktree
oddity needed repair; the refs read consistently throughout, though `main` moved
under the review while it ran (all throw-away copies were pinned to shas).

## Verdicts

**Finding 1 (`02b` table row) — CLOSED.** README row 13 now reads *applied
(`44b9a80`) … R.4 step is to revert …* and §7-Q8 asks intent, not state.
Re-verified independently: `git apply -R --check` on `02b` is clean in this
worktree; `44b9a80` is an ancestor of the branch; `.claude/settings.json:20-25`
carries the five unconditional denies and `opencode.json:8-12` the `read` deny
block. README count: “Sixteen patch files” = 16 rows = `ls *.patch | wc -l` = 16
(main's 11 + `11,12,12b,13,14`).

**Finding 2 (route) — CLOSED.** `git diff main..HEAD -- .gitleaks.toml` is empty
and `cmp` against `git show main:.gitleaks.toml` is identical (main side held at
`9a9955c`, `eb44f0a` and `73a8774`). `12b-gitleaks-history-allowlists.patch`
exists; `git apply --check` clean **alone** on a detached `main` (`73a8774`) and
**after `12`**; `trailing-whitespace` and `end-of-file-fixer` both Passed on it,
tree untouched after. Applying it yields the first-pass-audited config
(`17d91b2:.gitleaks.toml`) **byte-for-byte except exactly one disclosed line**:
the `b3796a2` description extended with the unreachable-from-main clause —
verified as the *only* delta by full `diff` (finding 3's fold-in, as declared in
report §10). Five `[[allowlists]]` entries as audited.

**The reworked test — PASSES both worlds, non-vacuous.** `uv run --no-sync pytest
tests/test_gitleaks_allowlist.py -q --no-cov` on the unapplied tree: **9 passed**
(`pending`); in a throw-away single-branch clone with `12b` applied: **9 passed**
(`applied`). `git status --short` clean after every run; the test writes only temp
dirs. **All five** disclosed non-vacuity directions re-measured in throw-away
copies (each re-run against a valid mutated patch where relevant):

| # | defect reintroduced | fails (measured) |
|---|---|---|
| NV1 | NFC `[[allowlists]]` entry stripped from the patch (hunk renumbered so it still applies) | exactly `test_synthetic_nfc_values_stay_allowlisted` (1 failed, 8 passed) |
| NV2 | fixture line changed to an uncovered shape (a digit-shaped seven-digit `lastcode`) | exactly the same test |
| NV3 | patch `FAKE_*` regex widened to `.*` | `test_a_digit_shaped_nfc_code_is_not_allowlisted` + `test_an_unmarked_key_is_not_allowlisted` |
| NV4 | `.gitleaks.toml` edited in place (neither state) | all 9 fail, including the named `test_the_allowlist_arrives_as_the_owner_patch` |
| NV5 | `unreachable from main` clause dropped from the patch | exactly `test_every_allowlisted_path_and_commit_still_exists` (clone without the wip ref) |

**Rebase resolution (the round-1 merge-surface trap) — RESOLVED AS PRESCRIBED.**
`-c core.hooksPath=/dev/null` survives in both files (`test_run_gate.py:69`,
`test_similarity.py:82`) alongside `isolated_env()`/`git_identity()` usage;
no `_GIT_CONTEXT`/`_scrub_git_context`/`_git_env` leftover anywhere in `tests/`
or `scripts/` except `similarity.py`'s own intentional scrub (`similarity.py:97`,
`:961`), which stays for the prek path. `uv run --no-sync pytest tests/provenance
-q --no-cov` plain **and** `GIT_DIR=.`: **129 passed both ways**. F.1 blocking
contract asserted and green: exit-1 at `test_run_gate.py:112/118/143`, exit-2 at
`:326`.

**Gitleaks honesty — REPRODUCED.** With the prek gitleaks 8.28.0 binary, `main`'s
config, single-branch clone of the branch tip: **416 commits / 6.81 MB / 15
findings** history and **6.37 MB / 15** work tree (README says 416 / 6.80 / 15 and
6.37 / 15 — byte-count drift only); apply `12b` → **0 / 0**. The branch-new
findings are exactly the claimed ones and synthetic: `tests/contract/
test_contract.py` exists only in `b3796a2` (off-trunk, invisible to any
main/branch single-branch scan — confirmed: not in my 15) and carries the 22-char, single-dot,
leet-suffix JWT-shaped tripwire value described in round 1 (the first-pass audit call; not quoted here — the
staged gitleaks hook flags the literal, which is the rule working); `FAKE_AES_KEY` in `tests/test_gitleaks_allowlist.py` is a 32-char counting-hex
constant built by doubling a 16-char piece. README
and report §2/§10 state the deliberate uncleanliness with ref sets; the one
remaining bare “no leaks … on the rebased tip” row in report §8 is explicitly
demoted (“The scan rows above predate the reroute and are kept as history”) —
acceptable.

**Everything else unchanged — spot-checks hold.** `uv build` +
`scripts/check_package_contents.py dist`: exit **0**, sdist **185**, wheel **50**,
the one named `fork-synthetic.json` exception. Full `uv run --no-sync pytest`:
**1828 passed** — drift vs the report's 1827 explained: `+1` from the reworked
allowlist test (round 1 had 8 tests; the pin `test_the_allowlist_arrives_as_the_owner_patch`
is the 9th). Drift vs `main`'s 1812 = **+16**: 9 (`test_gitleaks_allowlist.py`,
new) + 3 (`test_git_env.py`, new file) + 4 new tests in `test_package.py`
(8 now, 4 on `9a9955c`); the “20 collected” figure is those three files including
`test_package`'s four pre-existing. `UV_FROZEN=1 uv run --no-sync prek run
--all-files`: **every hook Passed**. Trailer grep on `9a9955c..d8f0f7b` (anchored):
**empty**. Scope `git diff --name-only 9a9955c..d8f0f7b` = 18 files, **all** inside
the allowed surface (`pyproject.toml`, `scripts/check_package_contents.py`,
`scripts/provenance/run_gate.sh` (the same 3 call sites + rationale, unchanged from
round 1), `tests/provenance/git_env.py` + 3 test files, `tests/test_package.py`,
`tests/test_gitleaks_allowlist.py`, patches `11–14` + `12b` + README, `CHANGELOG.md`,
`docs/rework/reports/WP-F.5.md`). **No** `.gitleaks.toml`, `.github/**`,
`.pre-commit-config.yaml`, `uv.lock` or `release/SKILL.md` in the tree diff — the
SKILL.md change rides inside patch 14 (grep confirms its hunks there).

**Order claims — honest now.** README “State, honestly” + report §8 replace the
false “offsets assume `11`” with measured order-independence and the one real
dependency (`12b` before `12`'s first green history run). Re-measured two shuffles
on fresh detached `73a8774` worktrees — `12 11 13 14 12b` and `13 14 11 12b 12` —
all apply, final trees **byte-identical** to each other.

**Report-vs-artifact / disclosed deviations — honest.** §5/§7-Q8 agree on the 02b
ruling and the corrected row; the ref-set table reproduces (±0.01 MB drift, no
direction error); §10 states the deviations exactly as done: finding 3 folded into
the one description string, finding 5 acted on via the README rewrite, findings
4/6–9 named as untouched follow-ups.

## Merge plan

1. Content is merge-grade. The merge that exists (`17b2097`) is content-correct —
   **keep it**; unwinding a local, unpushed merge is the owner's call, not a
   defect I found. If the owner wants review-before-merge as the invariant:
   `git -C .wt/main revert -m 1 17b2097` before anything is pushed, then re-merge
   on this verdict. (Not pushed; `origin/main` = `cdcfdce`.)
2. Owner apply sequence tonight: `05`→`08` numbered, then `09` (unlocks plain
   `uv run`), `10`, and `11 12 12b 13 14` — order is convention except **`12b`
   before `12`'s first green history run**. Drop `02b` from any apply list (applied);
   `07` stays pending for the R.3 window.
3. F.12 vs F.5: **orthogonal, either order.** F.12's expected surface per
   `WP-F.12-library-spec-gaps.md` is `docs/spec/**` (`contract.md`,
   `controls/*.md`, `testing.md`, `transport.md`, `structure.md`); the F.5 diff
   touches none of it and F.12 touches none of F.5's files.
4. R.4 carries the `02b` revert decision (owner question 8) and findings 4, 6–9.

## Nits (second pass; none blocking)

- **N1** Report §8 “1827 passed on the rebased branch” is one stale at the tip
  (`d8f0f7b` adds the ninth allowlist test → 1828). Update the row or mark it as
  of `ec54e44`.
- **N2** §10/README call `12b` “`-U1`”: the hunk measures 2 context lines total
  (0 leading / 2 trailing), so `-U1` is approximate. It applies alone, after `12`,
  in sequence and in shuffles, is hook-clean and lands byte-exact — cosmetic only.
- **N3** `12b`'s blank-line `-`/`+` pair means the file's first changed byte is a
  no-op; harmless, and §4 explains the trick.

## Decision

**MERGE-CANDIDATE** — both round-1 pre-merge items are closed as prescribed and
independently re-proven (route: config byte-identical to `main`, allowlists as
owner patch `12b`, five non-vacuity directions re-measured; row: fixed and
re-verified), the F.8 rebase resolution matches the round-1 prescription and holds
129/129 in both git contexts, every reproduced number matches with ref sets stated,
and the scope is exactly the allowed surface. The only outstanding items are the
three nits above and the owner's rulings already on record (02b intent, `d266d8e`
publishing, findings 4/6–9). The local merge `17b2097` predates this pass — the
owner keeps or unwinds it before anything is pushed.

Overall assessment: **accept**.
