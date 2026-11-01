# WP-R.1 — Provenance audit, gate tooling, prompt amendments

Branch `wp/R.1-provenance-gate`, base `main` at `2f337b5`. Gate role: no code in
`src/aioloxone/`, no `docs/spec/`, no protected file edited, nothing pushed.

## What landed

| path | what it is |
|---|---|
| `scripts/provenance/similarity.py` | winnowing scan: exact (k = 20) and shape (k = 30, names/strings/numbers normalised), window 8, BLAKE2b fingerprints, corpus built from git refs at run time and cached as fingerprint sets outside the repository |
| `scripts/provenance/allowlist.toml` | five generic shapes, each with its token window, a reason naming the file it was added for, and a fingerprint that is re-hashed on load |
| `scripts/provenance/citations.py` | citation lint: reference names, the reference commit, and `name.py:123` citations of the reference tree's module names; docs exempt, `docs/spec/` not |
| `scripts/provenance/audit.py` | turns both `--json` reports into the audit, so the audit cannot disagree with the gate |
| `scripts/provenance/run_gate.sh` | the entry point prek and CI call: report-only and exit 0 by default, `--blocking` or `PROVENANCE_GATE=blocking` for R.4 |
| `docs/provenance/AUDIT.md` | every file in `src/`, `tests/`, `schema/`, `scripts/` classified, with scan numbers, citation counts, package, calibration and the corpus claim |
| `docs/provenance/contract-gate.md` | CG-1 … CG-6 for the contract gate |
| `docs/provenance/owner-patches/` | five unapplied patches for protected files, plus two runnable guard case scripts and a README |
| `tests/provenance/` | 92 tests and the golden pair (`reference_impl.py`, `renamed_copy.py`, `independent_impl.py`) |
| 11 A prompts, 56 run prompts, prompts README | "Port from" → "Specification sources", clean-room rules in Rules, research inputs moved in-repo |

## Calibration against WP-R §2.1

Corpus: the reference tree at `d266d8e` only (§2.1 also mixed in `legacy/`, which
raises every number). Target: `src` + `tests` at `9d89ead`, exported to the cache
dir. Allow-list applied.

| file | this scan exact / shape | WP-R §2.1 exact / shape |
|---|---|---|
| `structure/firmware.py` | 18.99 % / 12.00 % | 19.7 % / 12.0 % |
| `structure/index.py` | 14.93 % / 15.26 % | 14.7 % / 14.8 % |
| `structure/units.py` | 7.02 % / 10.34 % | 7.3 % / 9.8 % |
| `controls/lighting.py` | 5.00 % / 5.10 % | 4.6 % / 4.6 % |
| `controls/inputs.py` | 3.32 % / 8.22 % | 3.4 % / 7.3 % |
| `structure/locks.py` | 0.94 % / 0.95 % | 0.9 % / 1.0 % |
| `tests/structure/test_index.py` | 2.75 % / 7.07 % | 3.9 % / 9.9 % |
| `protocol/ll.py` | 0.66 % / 0 % | not in the table |
| `tests/protocol/test_ll.py` | 0.63 % / 0 % | not in the table |

Within about a point on every row, so the gate measures what the plan measured.
It also finds the two `ll` files: their hit is the auth-command word list, which
is protocol vocabulary rather than logic and is deliberately **not** allow-listed
because R.3 rewrites it.

Golden pair, the other calibration: reference against itself 100 % exact; the
renamed copy 0 % exact, 59.02 % shape (flagged); the independent implementation
0 % / 0 % (passes). Four `__init__.py` files are shorter than one token window and
are reported as unscannable rather than as clean.

## Audit summary

133 files: **44 Ported, 39 Exposed, 39 Clean, 11 Gate** (the gate's own files,
which must name what they hunt). Over threshold today in `src tests schema
scripts`: 19 of 112 scannable files; 874 citations in 65 shipped files (643 of
them the word for the source project, 184 `name.py:123` citations, 1 path hit).

| package | Ported | Exposed |
|---|---|---|
| A.3 framing/tables | 3 | 2 |
| A.3/A.4 tests | 4 | 5 |
| A.4 crypto, commands, auth, const | 4 | 0 |
| A.5 fake Miniserver | 3 | 15 |
| A.8 structure model | 9 | 7 |
| A.9–A.12 controls | 18 | 10 |
| A.2 bootstrap, corpus fixture | 2 | 0 |

Two findings the scans did not make visible on their own:

1. **The A.2 contract is not yet a clean input.** `contract.py` carries one
   reference `file:line` citation and four prose mentions, `errors.py` three
   mentions, one corpus `meta.json` notes a padding formula by reference file and
   line, and `tests/fixtures/structure/fork-synthetic.json` is the reference
   project's own structure file — a path hit whose name every test repeats. These
   are sentences, not rebuilds, so CG-5 asks the owner to rule that R.3 restates
   them rather than rewriting the merged contract.
2. **The corpus claim holds with one asterisk.** All nine `tests/corpus/*/meta.json`
   are `source: synthetic` with a Loxone-document or observation note; three of
   them mention the reference project in the note, one with a file and line. The
   corpus is clean to *use* and needs restating to *ship*.

## Prompts changed

`WP-A.4`, `A.5`, `A.6`, `A.7`, `A.10`, `A.11`, `A.12`, `A.13`, `A.14`, `A.15`,
`A.16`: `### Port from (fork at d266d8e)` → `### Specification sources (clean
room — WP-R §3)`, listing `docs/spec/` and its vectors, `docs/contract.md` and
`schema/`, `docs/protocol/` and `docs/controls/`, the in-repo
`docs/rework/research/` copies, the Loxone PDFs with page numbers and live-check
results, `lxcommunicator` as `[X]`; the old file map kept below a heading that
marks it R.2 input; `## Rules` gained the clean-room rule and the pointer to
WP-R §5. `A.4` no longer generates known-answer vectors inside the reference
project's environment (openssl and spec vectors instead). `A.14`'s third-party
client list is scoped to the spec team. Commit `d8e4bb0` removed 22
fork-prefixed research paths and added 55 in-repo references; the 11 amended
prompts now carry 24 `docs/rework/research/…` references and no
reference-checkout path above the spec-team map — with two exceptions the
first review caught (A.7's incident note, A.16's rework proposal), fixed in
the re-run commit below, so the sweep is now exhaustive and grep-checkable
(see `docs/rework/prompts/README.md`).

Run prompts: the clean-room bullet and the gate command added to all 11
`RUN-A.*` files behind the A.5 gate; the stale "no remote" sentence corrected in
all 56 `RUN-*.md` files and in `REVIEW-template.md`; prompts README records that
A.6 also depends on R.2's `protocol.md` and `auth.md`.

## Owner patches

`docs/provenance/owner-patches/`, none applied, each `git apply --check` clean:
`01` push guard (catches the full-path spelling that escaped, plus the commented
section 7.2 exception), `02a` clean-room read block behind
`AIOLXONE_CLEAN_ROOM=1`, `02b` the unconditional variant for the agent configs
(R.3 window only), `03` AGENTS.md rule 4 for N5, `04` the gate in prek and CI
report-only. `01`, `02a` and `02b` apply unchanged to the integration repository
— the files are byte-identical there. Verify with
`guard-push-cases.sh` (19/19 against a patched guard; against today's guard it
reports three spellings that get through) and `guard-clean-room-cases.sh` (18/18,
including the three cases that must stay allowed with the switch off). Both suites
were last run against the files that the committed patches produce in a clean
worktree, not against hand-written copies, and the five patches are `git apply
--check` clean in the form the repository's own whitespace hooks leave them in.

## Contract gate

CG-1 async callbacks, CG-2 `to_jsonable` rejects sets, CG-3 one redaction hook,
CG-4 the corpus `{hash}` wildcard confirmed as contract, CG-5 the sentence-level
restatements in the merged A.2 files, CG-6 spec rules name their live checks.
Proposals only, each with its compatibility note in `docs/provenance/contract-gate.md`.

## Non-vacuity

Nine mutations, each restored; the named test fails every time.

| mutation | test that fails |
|---|---|
| allow-list masking not applied | `test_shipped_allowlist_loads_masks_and_explains_itself` |
| threshold raised to 90 % | `test_renamed_copy_is_flagged_by_the_shape_pass`, `test_blocking_mode_can_fail`, `test_report_only_exits_zero_while_findings_are_printed`, `test_environment_switch_selects_blocking` |
| shape pass keeps identifiers | same four (a renamed copy walks straight through) |
| one banned term removed | `test_hits_carry_the_place_and_the_line_text`, `test_one_hit_per_term_per_line`, `test_a_file_named_after_the_reference_project_is_a_path_hit` |
| file names matched with no line signature | `test_a_bare_file_name_without_a_line_is_not_a_citation` |
| `docs/` exemption removed | `test_docs_keep_history_but_the_specification_must_be_clean`, `test_documents_are_skipped_when_scanning_a_directory` |
| the gate judges its own tooling | `test_the_gate_does_not_judge_itself`, `test_main_writes_the_audit`, `test_the_dirty_clean_input_table_lists_only_clean_inputs` |
| a citation alone no longer means Ported | `test_a_file_line_citation_is_ported_without_a_scan_hit` |
| the citation report is not written | `test_the_json_directory_keeps_both_reports` |

`tests/provenance/golden/` is the direction WP-R §4 asked for: a renamed copy must
be flagged, an independent implementation of the same behaviour must pass, and the
reference must match itself at 100 % so a zero cannot mean "broken detector".

## Commands run

```
uv run ruff check .                      All checks passed! (113 files formatted)
uv run mypy                              Success: no issues found in 112 source files
uv run pytest                            1774 passed, 99 % total
uv run python scripts/check_coverage.py  OK - all 43 modules above 95 %
uv run prek run --all-files              all 16 hooks Passed; on some runs the
                                         agent-files meta test reports "files
                                         were modified" - the tracked .pyc below
uv run python -m coverage run --source=scripts/provenance -m pytest tests/provenance
                                         similarity 96 %, citations 95 %, audit 94 %
./scripts/provenance/run_gate.sh         112 scanned, 19 flagged; 874 citations in 65 files
                                         (report-only, exits 0 — expected until R.3)
```

Coverage caveat: `scripts/check_coverage.py` gates `src/aioloxone/` only, so the
three new scripts are measured separately, at 94–96 % (numbers above). ruff and
strict mypy do cover `scripts/` through `pyproject.toml`, so nothing lands
untyped.

## Out of scope, found here

- `scripts/__pycache__/sync-agent-files.cpython-314.pyc` is tracked (since the
  A.11 merge). Every `prek run --all-files` rewrites it, so that hook reports
  "files were modified" and the tree looks dirty. `git rm --cached` it and ignore
  `__pycache__/` — belongs to A.16, and `AUDIT.md` records it so the audit does
  not read a `.pyc` as a source.
- `pyproject.toml` explains a ruff convention as "carried over from the fork's
  ruff.toml". R.4 rewords it: the convention is ours now, and a citation in the
  build config is the kind of line the lint exists to catch.
- `AGENTS.md`'s repository map lists `src/aioloxone/redaction.py` and
  `src/aioloxone/audioserver/`, which do not exist at this base. Protected file,
  so no patch here; the map becomes true with A.15 and A.14.
- `lxcommunicator`'s licence is not recorded: no local copy to read, and no
  network from a gate run. Owner call before R.3 cites it as `[X]`.
- No live-check entries: this package touches no protocol behaviour.

## Re-run after REVIEW-R.1

The first review (`REVIEW-R.1.md`) reproduced everything green but held the
merge on two prompt defects and one overstated sentence. Fixed here:

- **A.7**: the `Read first` bullet naming the fork's incident note is gone
  from the run-visible list; the incident now lives in A.7's
  `(spec team only)` map, pointing at the in-repo row of
  `docs/rework/research/01-current-state-audit.md` §3.1 as the clean-room
  input.
- **A.16**: `Read first` repointed to the in-repo
  `docs/rework/00-rework-proposal.md` §4/§6 (same sections), and two bare
  `research/…` references normalised to `docs/rework/research/…`.
- **Report**: the "41 places" sentence above restated with counts a reviewer
  can reproduce from `git show d8e4bb0` and a grep.
- **Suggestion taken**: `docs/rework/prompts/README.md` now carries the
  grep-able statement (the `sed '/^#### Reference implementation map/,$d' …
  | grep 'PyLoxone'` loop) that the caveat can be checked mechanically.

Sweep of all 11 amended prompts and their `RUN-A.*` files: the loop above and
its `/Users/` variant, plus the same two patterns applied to each RUN file's
read-first block (cut at `**How to work:**`), print nothing — the only
remaining `PyLoxone` mentions in RUN files are the clean-room prohibition
itself and this repository's own `~/github/wt/aioloxone-*` worktree paths.

Battery after the fix: `ruff check` + `ruff format --check` clean (113 files);
`mypy` clean (112 files); `pytest -q` 1774 passed; `check_coverage.py` OK (43
modules > 95 %); `prek run --all-files` 16/16 hooks passed (the agent-files
hook rewrote a tracked `__pycache__` `.pyc` again; restored, not committed).

## What R.2 needs first

1. `docs/spec/protocol.md` and `docs/spec/auth.md`, then `docs/spec/transport.md`
   — the A.5 gate stays closed until these merge, because A.6's port list is gone.
2. The reference file map for A.4 is the largest (auth branches alone span
   `:2127+`); start there, and restate `message.py:99-260` for A.13's tables while
   in the same file.
3. `docs/spec/audioserver.md` for A.14: no reference map exists, so the spec is
   built from Structure File v17 and the community emulators.
4. For each spec rule, name the `LC-A.*` entry it rests on or mark it `[I]`
   (CG-6): 41 live checks are drafted and none have run.
5. Say at the contract gate whether CG-5 is a restatement or a rebuild — R.3
   cannot start on `contract.py` without that answer.
