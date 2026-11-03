# REVIEW-F.1 — provenance gate that a clean rebuild can pass and a re-derived one cannot

Branch `wp/F.1-provenance-gate-for-r3`, diff `cdcfdce..HEAD` (13 commits, the
last being the WP-F.1 report itself). Reviewed against
`docs/rework/prompts/WP-F.1-provenance-gate-for-r3.md`, findings L-1/L-5/L-6/L-7/L-8/L-10
of `REVIEW-2026-11-02-lib-infra.md`, and the `review` skill checklist. The
agent's report was read only as a list of claims to re-check; every claim
below was reproduced in this review worktree.

## Findings (ranked)

1. `[NIT]` **Report misattributes Deviation 4 to the wrong file.**
   `docs/rework/reports/WP-F.1.md:159-161` says "*`interface_snapshot.py`
   resolves `AILOXONE_REFERENCE_CURRENT` inside the reference repository*".
   `scripts/provenance/interface_snapshot.py` contains no such code (no
   `AILOXONE_REFERENCE_CURRENT` at all); the behaviour — `git -C
   "$reference_repo" rev-parse --verify`, never in aioloxone — lives in
   `scripts/provenance/run_gate.sh:144-152` and is correct there. Report-vs-artifact
   accuracy has bitten this rework before (R.2d), so fix the attribution.
   **Fix:** reword the deviation to name `run_gate.sh`. Nothing on the branch
   changes; the report file is the only artefact touched.

2. `[SUGGESTION]` **`--targets-file` passes non-Python files to the similarity
   scan, which errors on prose.** `scripts/provenance/run_gate.sh:100-102`
   feeds every listed path to `similarity.py`, and `similarity.py:1229-1231`
   appends any explicit *file* argument regardless of extension (deliberately —
   `test_target_files_skips_caches_and_keeps_python_only` pins it). A lane
   following the documented `git ls-files -- <lane paths>` with a lane path
   that picks up a prose file (a `.md`; `py.typed`, `meta.json`, `*.jsonl` do
   tokenise and merely scan as "too short") makes the scan exit 2, and a
   blocking lane run then ends `scan similarity: ran, error (exit 2 …)`
   instead of judging the lane's Python. Reproduced: a `.md` target gives
   `similarity: error: cannot tokenise source`.
   **Fix:** in `run_gate.sh`, filter the target list to `*.py` for the two
   similarity invocations only (lines 232 and 252) — keep the broad list for
   the citations scan, which legitimately flags citations in the lane's
   `.json`/`.md` files. Add a gate test with a `.md` line in the targets file.
   Narrow in practice (no current RUN-R.3 lane path contains prose files),
   hence not a blocker.

3. `[NIT]` **Dead condition in `lane_modules`.**
   `scripts/provenance/interface_snapshot.py:77-78`:
   `relative.parts[0] == "__init__.py" and len(relative.parts) > 1` can never
   fire, because `relative` is rooted at `aioloxone/`, so parts[0] is
   `__init__.py` only for the top-level file. The snapshot *does* include
   sub-package `__init__.pyi` (correct — the lane table rebuilds
   `protocol/__init__.py` etc.), so behaviour is right and the branch is
   misleading. **Fix:** delete the branch or state its intended meaning.

4. `[NIT]` **Accepted residual risk, recorded here for the next tooling
   package.** The masked interface-only stub passes by becoming *unscannable*
   (fewer than k tokens) — acknowledged in the report, and a real lane module
   with a body is always scannable. Separately, an adversarial lane could
   fragment copied logic into runs shorter than the k=20 exact window and
   evade winnowing; the mask contributes only marginally to that (adjacent
   masked headers merge into one span). Both are inherent properties of the
   base detector, pre-existing `cdcfdce`, not introduced here. No action for
   F.1; worth a sentence in the F.5 CI discussion.

## Highest-risk points, explicitly judged

**1. Over-masking (Deviation 1).** From code: `_pinnable_statements`
(`similarity.py:418-434`) yields only module- and class-level
`Assign`/`AnnAssign`/`TypeAlias`/`Import`/`ImportFrom` (recursing only into
class bodies, `if`, `try`) and explicitly skips `FunctionDef`; `_pinned`
(`:562-569`) additionally requires the statement's *full* canonical token text
to equal a snapshot statement and a bound name to be in the snapshot's names.
So the mask can never reach into a function body or a parameter default:
`_header_regions` (`:463-485`) cuts defaults out of the header span and ends
at the first body token. A lane cannot hide pasted reference logic: what is
whole-statement-masked is, by construction, text CG-5 already forces it to
write (it is verbatim in the committed snapshot), and any other body token is
counted. **Non-vacuity:** `test_mask_never_reaches_into_a_function_body` and
`test_mask_excludes_parameter_defaults` pin the limits, and I ran the
mutation the report does *not* list: removing the whole-statement-pinning
line (`interface_spans`, the exact Deviation-1 delta) fails the golden pair —
`test_interface_only_rebuild_passes_the_pre_rewrite_scan_with_the_mask`,
`test_mask_cannot_hide_a_pasted_body…`, `test_main_with_mask_passes_and_without_mask_fails`
— so the golden pair does pin Deviation 1 non-vacuously. Verdict: deviation
justified, bounded, proven.

**2. Scope.** `git diff cdcfdce..HEAD` shows zero diff under `src/aioloxone/`;
zero diff in `scripts/guard/`, `.claude/settings.json`, `opencode.json`,
`.opencode/`, `.github/`, `.pre-commit-config.yaml`; the only prompt edit is
the single WP-R §8 command line (verified in the diff); `CHANGELOG.md` is
appended under `## Unreleased`. `.r3-targets` added to `.gitignore` next to
`.r3-stubs/` as the prompt demands. **Deviation 2 (`pyproject.toml`
`extend-exclude` for `docs/provenance/interface`)**: in scope and minimally
justified — the prompt mandates the snapshot directory, the files are
byte-compared by `--check` so they cannot be made lint-clean by editing them,
`pyproject.toml` is neither a protected file (the prek protected-files hook
passes) nor on the package's out-of-scope list, and the change follows the
existing `legacy` precedent. It is exactly one entry.

**3. Test hygiene.** Every new gate/similarity/interface test builds its
"reference" repository synthetically in `tmp_path` with `git init` and pinned
fake identities; the gate tests force
`AILOXONE_REFERENCE_REPOSITORY` at an absent path so a developer's real
reference checkout cannot leak in (`test_run_gate.py:84-97`); no test points
at `legacy/` or at `~/github/PyLoxone`. `test_a_missing_reference_is_skipped_not_fatal`
is genuinely gone (grep over `tests/` finds nothing) and replaced by three
non-contradicting tests: note-in-report, fail-in-blocking, opt-out. The one
test that reads real history (`test_prerewrite_flags_a_test_file_copied_from_the_pre_rewrite_tree`)
reads this repository's own `HEAD` — that is what a prerewrite reference *is*,
not the foreign project.

**4. Report-vs-artifact accuracy.** Every number I could check reproduces:
1802 tests; 32 new test functions, 4 removed → net +28 (counted from the
diff); 41 snapshot modules (count, `--check` output, README list); coverage
gate "all 43 modules above 95 %"; mypy "115 source files"; ruff "116 files";
gate summary `similarity ran, flagged 1` / `citations ran, flagged 17`; AUDIT
Gate 11→14 and 874→900 hits in 65 files, with `AUDIT.md` regenerating
byte-identically; all 21 named mutation tests exist verbatim; the eight-module
witness reports `0 over threshold` with all eight "not scannable (too short)",
as the report states. Only defect: finding 1 above.

**5. Evidence hygiene.** `git log cdcfdce..HEAD --format=%B | grep -iE
'co-authored-by|assisted-by|signed-off-by'` prints nothing. No `.pyc`,
`__pycache__`, `work/` or `.r3-stubs` file in the diff (the dirty
`scripts/__pycache__/*.pyc` in the worktree is the pre-existing L-18 tracked-pyc
churn, correctly left unstaged and named in the report). gitleaks/detect-private-key
hooks pass. Added prose outside the self-exempt directories contains no
reference-project identifiers; `run_gate.sh`'s default ref spec
(`custom_components/loxone`) lives in `scripts/provenance/`, which the lint
exempts by design and AUDIT lists.

## What I re-ran, and results

| command / proof | result |
|---|---|
| `uv run ruff check .` / `uv run ruff format --check .` | pass, 116 files formatted |
| `uv run mypy` | success, 115 source files |
| `uv run pytest` | 1802 passed (twice — once for coverage.json, once after mutations restored) |
| `uv run python scripts/check_coverage.py` | OK — all 43 modules above 95 % |
| `uv run prek run --all-files` | every hook Passed |
| L-1 acceptance, masked: stubgen `contract.py` + `protocol/tables.py` → `.py`, `--mask-interface docs/provenance/interface --ref prerewrite=$PWD@7de6aed:src` | `2 file(s) scanned, 0 over threshold`, exit 0 |
| same run without `--mask-interface` | exit 1 |
| 8-module witness (contract, tables, units, server, lighting, model, framing, const), masked | `8 file(s) scanned, 0 over threshold`, exit 0 |
| `run_gate.sh --blocking --targets-file <(echo src/aioloxone/structure/index.py)` | exit 1; summary `similarity ran, flagged 1`, `citations ran, flagged 17` |
| same blocking with `AILOXONE_REFERENCE_REPOSITORY=/nonexistent-repo` | exit 1, names the missing spec, mentions `PROVENANCE_ALLOW_MISSING_REFS` |
| same with `PROVENANCE_ALLOW_MISSING_REFS=1`, clean target | exit 0, `skipping reference …`, `similarity ran, flagged 0` |
| report mode (no flag) on the same index.py target | exit 0, `report-only, so this run succeeds` |
| `interface_snapshot.py --check` | exit 0, `41 module(s), snapshot current` |
| `interface_snapshot.py --write` to temp dir, `diff -r` | all 41 `.pyi` byte-identical; only the README commit stamp differs (records generation HEAD — expected) |
| AUDIT regeneration (`similarity.json` + `citations.json`, targets `src tests schema scripts`) → `audit.py` | `AUDIT.md` byte-reproducible; 900 hits / 65 files; Gate 14 |
| **M3** `interface_spans` returns nothing | 3 failed, exactly the report's named trio |
| **M6** `run_gate.sh` restored from `ee739c1^` | 9 failed — the note/fail/allow trio, defaults, targets-file, both prerewrite, summary, error-not-pass |
| **M8** raw string tokens in `statement_key` | 1 failed, `test_statement_key_ignores_quote_style_comments_and_layout` |
| **extra: remove whole-statement pinning only** (Deviation 1 delta) | 3 failed — same golden-pair trio, pinning the non-vacuity verdict above |
| non-.py target probe | `.md` target → `similarity: error: cannot tokenise` (finding 2); `meta.json`/JSONL/`py.typed` scan harmlessly |

After every mutation the file was restored with `git checkout --` and
`git status --short scripts/provenance/` was empty.

## Verdict

Deliverables 1-8 all present and behaving as specified; deviations 1-3
justified and pinned, deviation 4 correct but misfiled in the report;
findings are two NITs and one SUGGESTION, none blocking the merge or the
R.3 lanes. The three findings should be applied as a follow-up commit (the
report-wording fix can ride the merge).

MERGE-CANDIDATE
