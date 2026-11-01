# REVIEW-R.1 — provenance audit, gate tooling, prompt amendments

Branch `wp/R.1-provenance-gate` at `bf1b6ad`, base `main` (moved to
`48c2dac` during review — one docs-only dispatch commit above the
merge base `2f337b5`). Reviewer: fresh worktree, detached at `bf1b6ad`.
Reviewed against the package (`WP-R-clean-room-rewrite.md` §4 "R.1",
context §3/§5/§7), not against the report.

**Decision: NOT MERGED.** One merge-blocking check failed: amended A
prompts still carry reference-checkout paths in their `Read first`
blocks (findings 1 and 2). Everything else is green, and green in the
strong sense — every headline number in the report reproduced exactly.
The fix is a few prompt lines on top of the existing tip; then this
package merges as-is.

## Findings (ranked)

1. **[PROBLEM] `docs/rework/prompts/WP-A.7-supervisor-and-close-codes.md:25`
   — `Read first` still points into the reference checkout.**
   The bullet `/Users/alexandergeeraerts/github/PyLoxone/docs/incidents/2026-09-02-401-during-miniserver-reboot.md`
   sits inside the branch's own rewritten `Read first` list: the diff
   (`git diff main...HEAD` hunk 1) converts the four neighbouring
   research bullets to in-repo paths and leaves this one. A.7 is one of
   the prompts WP-R §4 says to amend *first*, and the amended prompt
   contradicts itself: its own `## Rules` clean-room bullet (line ~99)
   forbids opening `~/github/PyLoxone`, and owner patch `02a` (verified
   content) denies every `PyLoxone` path spelling when
   `AIOLXONE_CLEAN_ROOM=1`. An A.7 run under enforcement hits a guard
   deny on its own first page. **Fix:** drop the bullet — the facts of
   that incident are already in-repo and already the preceding bullet
   (`docs/rework/research/01-current-state-audit.md` §3.1, row
   "Transient 401 during a Miniserver reboot", which cites the incident)
   — or move it under `#### Reference implementation map (spec team
   only)`.

2. **[PROBLEM] `docs/rework/prompts/WP-A.16-conformance-and-acceptance.md:24`
   — same defect, untouched line.** `Read first` lists
   `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/00-rework-proposal.md`
   §4, §6. The branch amended this prompt (its `Port from` became
   `Specification sources`) but did not sweep its `Read first`; the same
   self-contradiction and guard-deny as finding 1 applies. **Fix:**
   repoint to the in-repo copy `docs/rework/00-rework-proposal.md`,
   which exists and carries the same §4 and §6 (verified: `## 4. Quality
   bar…`, `## 6. Plan and effort`).

3. **[PROBLEM, documentation accuracy] `docs/rework/reports/WP-R.1.md:92` —
   "Research inputs in 41 places now point at the in-repo copies instead
   of the reference checkout" overstates the sweep.** It is 41 of 43;
   the two misses are findings 1 and 2, neither disclosed. Restate the
   count (or fix the two and the sentence becomes true) in the same
   fix commit.

4. **[SUGGESTION] `docs/rework/prompts/README.md:25-27`** — "Fork paths
   left in an unamended prompt are spec-team provenance only" is true
   for the B/C prompts R.5 will amend, but after findings 1–2 no A
   prompt should contain a checkout path outside the spec-team map. One
   clause ("every amended A prompt: none") would let a later grep check
   replace this prose.

5. **[NIT] brief-vs-audit wording, not a branch defect:** my dispatch
   expected `contract.py` "Clean (per CG-5 caveat)". The audit
   classifies it **Ported (citation-only)** — `src/aioloxone/contract.py:435`
   carries a `diagnostics.py:86` citation, and WP-R §4 is explicit that
   "a citation documents derivation even where the scan finds nothing".
   The branch's classification is the honest one and CG-5 is the correct
   mechanism for the owner's narrower ruling. Flag the wording so the
   owner is not surprised by `contract.py` showing as Ported.

6. **[NIT] `src/aioloxone/testing/encoding.py` lands exactly on the
   1.0 % shape limit** (not flagged; the rule is *over* 1 %). It is A.5
   material rebuilt in R.3 anyway; noted so nobody reads "under limit"
   as "clean".

7. **[NIT][PRE-EXISTING] absolute `/Users/alexandergeeraerts/...` paths**
   remain in unamended B/C prompts and `prompts/README.md` §4.6 — out of
   R.1's scope (R.5), and pre-existing everywhere they appear on this
   branch.

## What I re-ran, with results

- **Calibration (my own run):** exported `9d89ead` `src`+`tests` via
  `git archive` to a cache dir; corpus = fork `d266d8e:custom_components/loxone`
  only. `firmware.py` **18.99 % exact / 12.00 % shape**, `index.py`
  **14.93 % / 15.26 %**; also reproduced `units 7.02/10.34`,
  `lighting 5.00/5.10`, `inputs 3.32/8.22`, `locks 0.94/0.95`,
  `test_index 2.75/7.07`, `ll 0.66/0` — every row within ~1 point of
  WP-R §2.1 and **exactly** equal to the report's table. 9 flagged of 61
  scannable; the 4 short `__init__.py` reported unscannable, as claimed.
  Nothing corpus-, cache- or fingerprint-shaped appears in the diff.
- **Non-vacuity (my own mutation, not the report's list):** edited
  `similarity.py:_token_text` so the shape pass keeps identifiers →
  `test_renamed_copy_is_flagged_by_the_shape_pass` failed
  (`assert 0.0 > 0.01`) and
  `test_main_flags_a_renamed_copy_and_exits_one` failed (`0 == 1`);
  restored byte-identical (`git diff` empty), tests green again.
- **Golden pair content:** `renamed_copy.parse_stream` is a one-to-one
  statement-level rename of `reference_impl.read_records` (same order,
  same offsets 4/8/16/24/28, same `<I`/`<d` formats, same duplicate and
  truncation checks); all three fixtures return identical dicts,
  identical renders and identical `ValueError` behaviour on short,
  absurd-count and truncated payloads (ran them). Note for the record:
  the golden reference is invented by design — the corpus is built in a
  throwaway repo, which is what keeps real reference source out of the
  test suite; measurement against real fork code is the calibration
  above. Together the two cover both directions WP-R §4 asks for.
- **Gate modes:** `./scripts/provenance/run_gate.sh` → **exit 0** on
  today's flagged tree (findings printed); `--blocking` → **1**;
  `PROVENANCE_GATE=blocking` → **1**. Report-only-by-default is exactly
  what keeps rule 12 alive for R.2/R.3 packages.
- **AUDIT.md:** regenerated the whole pipeline (similarity with both
  refs incl. `legacy/` → citations → audit.py) → **byte-identical** to
  the committed file (`133 files: Ported 44, Exposed 39, Clean 39,
  Gate 11`). Spot classifications against reality: `firmware.py` Ported
  (scan hit + port statement, verified the docstring), `contract.py`
  Ported citation-only (verified `:435`), `tests/testing/harness.py`
  Exposed A.5 (zero reference mentions, verified),
  `scripts/provenance/similarity.py` Gate ("shape 0.2 % under limit",
  honest), golden pair Gate. Corpus claim: 9 `tests/corpus/*/meta.json`,
  all `source: synthetic`.
- **Owner patches:** `git apply --check` clean for all five against
  current `main` at `48c2dac`; applied all five **in sequence in a
  throwaway scratch worktree** (removed after; disclosed deviation from
  "check only", done to run the case scripts) — patch-pushed guard:
  push cases **all pass**, today's guard leaks exactly the 3 spellings
  the report says; clean-room cases **18/18** with `01`+`02a` applied,
  and correctly inert with the switch off. Nothing was applied to the
  shared checkout, `.wt/main` or `.wt/R.1`.
- **Prompts:** all 11 amended A prompts have `Specification sources
  (clean room — WP-R §3)`, the R.2-provenance preamble, an explicitly
  marked `(spec team only)` map, the clean-room rule and the WP-R §5
  pointer; `no remote` is gone from all 56 RUN files and the template;
  RUN-A.* carry the clean-room bullet and the gate command; A.4's
  known-answer vectors moved to openssl/spec vectors; A.14's client
  list is spec-team-scoped; the "differences" in A.4 are behaviour
  bullets under the Research heading, not a code table. RUN read-first
  blocks carry no checkout paths. Integration repo: clean tree, nothing
  from this branch (its R.5a activity is a different phase on its own
  track; its one stash is pre-existing B.1 material).
- **Hard-rule scans:** `git diff --name-only main...HEAD | grep '^src/'`
  → empty; no protected file (`scripts/guard/`, `.claude/`,
  `opencode.json`, `AGENTS.md`, `.pre-commit-config.yaml`, `.github/`,
  `LICENSE`, `NOTICE`, `AI_POLICY.md`, `uv.lock`) in the diff;
  `docs/contract.md`, `schema/`, `LIVE-CHECKS.md` untouched;
  `tests/fixtures/structure/fork-synthetic.json` — 0 commits touching
  it. Trailer grep over `main..HEAD` → **empty**.
- **Shared-checkout incident (disclosed by the runner):** shared
  checkout clean at `b3796a2` on `wp/A.2-day-wip` (log tip unchanged),
  `git stash list` **empty**. Verified before and after my work.
- **Full verification (README §4.6) on the branch:** `uv sync --locked
  --all-extras` ok; `ruff check` pass; `ruff format --check` pass (113
  files); `mypy` strict pass (112 files); `pytest -q` **1774 passed**,
  coverage gate included; `scripts/check_coverage.py` **all 43 modules
  > 95 %**; `prek run --all-files` **all hooks passed** (gitleaks
  included); `tests/provenance` collects **92 tests** (matches the
  report). One `scripts/__pycache__/*.pyc` rewrite — the known A.1
  tracked-pyc artifact; restored, not committed.

## Out-of-scope review

Nothing outside the package: no `src/`, no `docs/spec/` (R.2's), no
feature changes; CHANGELOG entry is Unreleased-only and accurate; the
commit subjects follow `area: imperative`; `legacy/` untouched.

## Owner actions this package already queued (no code needed from R.2)

- Apply the five owner patches (`01`, `02a`, `02b`, `03`, `04`), then
  run the two case scripts; `04` is what actually lands the gate in
  prek/CI — until then the gate exists but is not wired (by design).
- Contract gate: CG-1…CG-6, with the CG-5 ruling on
  restatement-vs-rebuild for `contract.py`/`errors.py`/corpus notes.
- `lxcommunicator` licence still unrecorded (report says so); before R.3
  cites `[X]`.

## Path to merge

Fix findings 1–3 (three prompt/report lines), rerun
`prek run --all-files` + `pytest -q` (both cheap), push the amended tip.
No re-review of the green items needed; a delta check of the two `Read
first` blocks suffices. Everything else in R.1 is done and verified.

NOT MERGED

## Second pass (delta re-review of `824419b`, merged)

The runner fixed all three findings in one docs-only commit (`824419b`).
Delta check per the path to merge; the green items from the first pass
were not re-reviewed. Review worktree: detached `.wt/review-R.1b` at
`824419b` (the branch itself stays checked out in `.wt/R.1`).

1. **Finding 1 — FIXED.** A.7's `Read first` (read from the tree, not
   the commit message) no longer names the fork's incident note. It now
   points at `docs/rework/research/01-current-state-audit.md` §3.1,
   which exists and carries all five named rows (supervisor, fatal
   close codes, read watchdog, token lifecycle, transient 401 — audit
   lines 366–376, inside §3.1). The incident path
   `docs/incidents/2026-09-02-…` appears in the prompt only under
   `#### Reference implementation map (spec team only)` (line 110,
   inside the 86–119 section).
2. **Finding 2 — FIXED.** A.16's `Read first` points at the in-repo
   `docs/rework/00-rework-proposal.md` §4/§6. Both exist; §4 (Quality
   bar) contains the conformance suite and soak tests the prompt relies
   on, §6 (Plan and effort) carries the phase table with the phase-1
   exit criterion.
3. **Finding 3 — FIXED, one nit.** The restated counts reproduce:
   `git show d8e4bb0 | grep -c '^-.*PyLoxone.*research/'` = **22**,
   `'^+.*docs/rework/research/'` = **55**, both exact. The "24
   references" is exact as the count of `docs/rework/research/`
   occurrences in the eleven prompts' `Read first` blocks. Nit
   (non-blocking): the sentence does not name that scope — a naive
   whole-file grep counts 47 (35 above the spec-team map). The number
   under-states rather than over-states, unlike the original finding.
4. **Sweep — CLEAN and non-vacuous.** The README loop and its `/Users/`
   variant over the 11 amended prompts print nothing; the same two
   patterns over each `RUN-A.*` read-first block (cut at
   `**How to work:**`, each block genuinely 12 lines) print nothing.
   The only remaining `PyLoxone` mentions in the RUN files are the
   clean-room prohibition itself (line 46 in each) — as the report
   says.
5. **Delta — EXACTLY four files.** `git diff abb0df2..HEAD --stat`:
   prompts README, WP-A.7, WP-A.16, `reports/WP-R.1.md`. Nothing else.
6. **Battery — GREEN.** `pytest -q` **1774 passed**; `ruff check` +
   `ruff format --check` clean (113 files); `mypy` clean (112 files);
   `prek run --all-files` **16/16 hooks passed**. The tracked
   `scripts/__pycache__/*.pyc` rewrite appeared again; restored, not
   committed, not counted.
7. **Trailers + secrets — EMPTY.** Trailer grep over `main..HEAD`
   empty; strict secret grep over the diff hits only policy prose and
   the fork-path quotes in this review report itself; gitleaks hook
   passed. (The pre-existing absolute-path NIT stands, unchanged.)

**Merge:** main had moved to `23890ac` meanwhile; `status --short`
proved empty, merge-tree dry-run was clean, merged `--no-ff` as
**`5909b56`**. Post-merge on main: `uv run pytest -q` **1774 passed**;
`./scripts/provenance/run_gate.sh` **exit 0** (report-only; its
pre-R.3 term/file hits are expected); `check_coverage.py` **OK, all 43
modules > 95 %**. Review worktree `.wt/review-R.1b` removed after this
append; `.wt/main` carries only this review commit.

MERGED
