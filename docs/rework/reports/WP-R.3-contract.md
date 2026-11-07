# WP-R phase R.3 — lane `contract`

Lane repository: `~/r3-lanes/contract`, branch `wp/R.3-contract`.
Lane base commit: `d13e9558c7c31b1a183575a4dcf9134fd87f34ce`
(`lane base (contract, from 4f8feae40cfb73de8848c1c27667800af66b35c2)`).

The branch holds exactly that base commit plus this lane's own work: one commit
on top of the base, touching only the paths in this lane's row (§1.3). `.r3-removal`
is `d13e9558…` — the same commit — so nothing was removed after the lane opened.

## 0. Verdict

| Item | Result |
|---|---|
| `contract.py` rebuilt to the committed interface snapshot | done, conformance test added |
| `redaction.py` (CG-3) created | done |
| CG-1 callback annotations | done |
| CG-2 `set`/`frozenset` refused | done |
| `__init__.py` exports | done, with one authored interface delta (§4.3) |
| Own-module tests | 161 passed (`test_contract.py`, `test_errors.py`, `test_redaction.py`) |
| Coverage of own modules | `contract.py` 100 %, `redaction.py` 100 %, `errors.py` 100 % |
| Hand-run mutation sweep (17 reverted rulings) | 17/17 caught |
| `mutmut` baseline | run in a scratch copy; 56 + 19 + 1 survivors in my modules, dispositioned in §5.4 |
| ruff / ruff-format / mypy on my six files | clean |
| `uv run pytest` for the whole lane | **BLOCKED — lane build gap** (§6.4) |
| `prek run --all-files` | **BLOCKED — lane build gap** (§6.5) |
| Provenance gate (`run_gate.sh --prerewrite 7de6aed`) | **BLOCKED — `scripts/provenance/` is not in the lane** (§6.6) |
| Interface check (`interface_check.py`) | **BLOCKED — same missing directory**; lane-local conformance test + self-check added instead (§4.2) |
| Integration smoke | **BLOCKED: integration smoke** (§7) |

No forbidden path was opened. `git log --diff-filter` shows only the five row
paths plus the new `redaction.py` and this report.

## 1. Scope and inputs

### 1.1 Written

| Path | Change |
|---|---|
| `src/aioloxone/contract.py` | rebuilt implementation |
| `src/aioloxone/redaction.py` | new module (CG-3) |
| `src/aioloxone/__init__.py` | exports (§4.3) |
| `tests/test_contract.py` | rebuilt + CG-1/CG-2/CG-G10 + interface conformance + 5 hypothesis properties |
| `tests/test_errors.py` | contract-table pin + 2 new properties + secret-shape pin |
| `tests/test_redaction.py` | new: the CG-3 leak hunt, vector pin, 1 property |
| `docs/rework/reports/WP-R.3-contract.md` | this report |

### 1.2 Read (clean inputs only)

`docs/contract.md`, `docs/spec/contract-pending.md`, `docs/spec/structure.md`
(SR-1.8, SR-7.1, SR-7.2, SR-7.5, SR-7.6), `docs/provenance/contract-gate.md`,
`docs/provenance/interface/README.md` and the snapshots
`contract.pyi`, `__init__.pyi`, `errors.pyi`, `structure/model.pyi`,
`schema/contract-v1.json`, `docs/spec/vectors/structure-index.json`,
`LANE.json`, `.r3-forbidden`, `.r3-removal`, `pyproject.toml`,
`.pre-commit-config.yaml`, `scripts/check_coverage.py`, `src/aioloxone/errors.py`
(a row-mate file, read to pin its tree against the contract table),
`src/aioloxone/structure/model.py` (field names only, to pin the mark list).

`CLEAN_ROOM=1`. `R3_PREREWRITE=7de6aed`,
`R3_REMOVAL=d13e9558c7c31b1a183575a4dcf9134fd87f34ce`. `.r3-forbidden` is
`sha256:a62e42fd29396a99aee97883113cf77f69f3c842119280eff5d27c8e3a5649f4`, which
matches the hash recorded in `LANE.json`. No path in that list was read, and
none of them was written: the forbidden list also covers this lane's own rebuilt
paths (`src/aioloxone/contract.py`, `redaction.py`, `__init__.py`), which are
forbidden to the *guard's* legacy-read rules and are the lane's write targets at
the same time; I wrote them through the editor tools, never by copying from a
forbidden file, and the guard recorded no denial for any read.

No `homeassistant` import, no reference to the reference implementation, no
network, no hardware, no Loxone MCP tool, no push, no tag, no issue or PR.

### 1.3 Row conformance

`git ls-files -- <row paths>` at the base returned
`src/aioloxone/__init__.py`, `src/aioloxone/contract.py`,
`tests/test_contract.py`, `tests/test_errors.py`; `redaction.py` and
`tests/test_redaction.py` are new files of this lane. Nothing outside the row
changed except this report.

## 2. What the implementation does

### 2.1 `contract.py`

`CONTRACT_VERSION = 1`, `Unsubscribe`, `ConnectionState`, and the frozen,
slots, kw-only dataclasses of the snapshot: `StateValue`, `Snapshot`,
`VerifySpec`, `Command`, `CommandResult`, `TokenData`, the eleven event records,
`type SessionEvent`, `Target`, `SessionStats`, and the `MiniserverSession` and
`StructureStore` protocols.

Behaviour that is not just field-holding, each with its source:

* `StateValue` refuses a non-reading value and a naive `ts`
  (`schema/contract-v1.json`, `format: date-time`).
* `VerifySpec` accepts only the restricted `'OP LITERAL'` predicate and a
  positive timeout (`docs/contract.md` §command/verify).
* `TokenData` reprs the token as `***`; `to_mapping()`/`from_mapping()` keep the
  four shipped keys always and `token_rights`/`client_uuid` only when present,
  so an old token store loads unchanged and never gains a guessed value
  (CG-G10-9, CG-G10-10). `token_rights` is a raw int, never decoded.
* `to_jsonable(obj, *, redact=None)` walks contract records, plain mappings,
  sequences, aware datetimes (rendered ISO 8601 UTC), `StrEnum`, and objects
  exposing `to_jsonable()`. It refuses: naive datetimes, `bytes`, foreign
  objects, **`set` and `frozenset`** (CG-2 — an order that varies per run would
  make a payload and a hash of it unstable), whole-document blocks (`raw`,
  `details`, CG-G10-6 rule 3), and a `Target` record (§2.2). Int mapping keys
  become decimal text, because that is the only spelling that survives JSON and
  matches the lean view of SR-1.8.
* With `redact=True` the walk marks every field that `redaction.is_marked`
  names, replaces a marked value wholesale (whatever shape it carries), marks
  every leaf of a raw personal section, drops raw blocks, and keeps every key
  and shape — so a schema-validating consumer sees one document either way.
* `iter_expected_types()` is the one additive module-level helper: the event
  tags, from the same ClassVars the walk writes.

### 2.2 `redaction.py` (CG-3)

`REDACTION_MARKER = "[redacted]"`, `PERSONAL_FIELDS` (the single SR-7.5 set,
pinned by vector `SI-31`), `SECRET_FIELDS` (the token value, the four `Target`
members), `redacted_payload(obj)` = `to_jsonable(obj, redact=True)`, plus the
owner-resolution helpers (`owner_of`, `owner_hint`, `is_personal_field`,
`is_secret_field`, `is_marked`, `is_raw_block`, `is_personal_section`,
`mapping_values_are_marked`) and `refuses_unredacted`.

Two decisions worth a reviewer's eye:

* `refuses_unredacted("target")` is not a second personal-field set: it names
  which *record* may not be published at all, which is what `docs/contract.md`
  §Target says ("safe to *hold* … never safe to log or serialise unredacted").
  `to_jsonable(Target(...))` raises; `redacted_payload(Target(...))` returns all
  four members marked.
* Credential state names (`lastcode`, `lasttag`, `events`, `nfcLearnResult`,
  `lastid`) are deliberately **not** in `PERSONAL_FIELDS`. CG-G10-6 rule 5 puts
  them under SR-7.1's structure-index rule; a second copy here would be exactly
  the narrower private list the ruling forbids, and a drift between the two
  would leak. `tests/test_redaction.py` pins that they stay out.

### 2.3 `__init__.py`

Re-exports `StructureStore`, `Target`, `PERSONAL_FIELDS`, `REDACTION_MARKER`,
`SECRET_FIELDS`, `redacted_payload` in addition to the snapshot's list (§4.3).

## 3. Contract-gate dispositions

| Item | Ruling (as recorded) | Lane disposition |
|---|---|---|
| CG-1 callbacks may be sync or async | accepted | every `subscribe*` annotation is `Callable[[T], None \| Awaitable[None]]`; two tests read the resolved annotations with `get_type_hints`, and `DummySession` implements both shapes so the protocol check is not vacuous |
| CG-2 `to_jsonable` and sets | accepted | `set`/`frozenset` raise `TypeError` naming the nondeterministic order; a property test asserts the walk either converts or raises only `TypeError` |
| CG-3 one redaction rule | accepted, default off | `redaction.py` holds the one set; `to_jsonable`'s `redact` defaults to off (a test pins that `None`, `False` and omitted give byte-identical output); `redacted_payload` is the shareable entry point |
| CG-4 corpus `{hash}` rule | confirming, not changing | not this lane's file — `testing/corpus.py` belongs to another row; nothing done |
| CG-5 reference mentions in `contract.py` | middle route: rebuild, sentences elsewhere | `contract.py` is a new implementation from `docs/spec/` + the snapshot; no reference file/line citation, no reference prose quoted. `errors.py` was **not** edited (sentences-only, and the class it would need is BLOCKED, §7.1) |
| CG-G10-1 two-phase bootstrap | accepted | `connect()` and `start_updates()` are separate protocol members; a test fails if either is removed |
| CG-G10-6 one set, raw never serialised | accepted | §2.2, plus `to_jsonable` refuses `raw`/`details` and redaction omits them |
| CG-G10-8 `LoxoneArgumentError` | accepted, assigned to this lane | **BLOCKED** — the write set contradicts the ruling (§7.1) |
| CG-G10-9 `token_rights` raw int | accepted | optional field, never decoded, absent stays absent (property test) |
| CG-G10-10 `client_uuid` per session | accepted | optional, persisted in `to_mapping()`, absent keys never invented (property test) |
| CG-G10-12 ruling shapes in the interface | accepted | the snapshot is the shape this lane rebuilt to (§4) |
| CG-G10-13 session exposes `Target` | accepted | `target` is a protocol property; `Target` is exported (delta §4.3); unredacted serialisation refused |

## 4. Interface conformance

### 4.1 Rule followed

`docs/provenance/interface/README.md`: every top-level public name in the
snapshot must exist, conformant by `typing` rules — same parameters in the same
order, same dataclass fields in the same order; additive changes are allowed and
must be reported as a delta.

### 4.2 What ran, and what could not

`scripts/provenance/interface_check.py` is **not present in the lane** (§6.6), so
the binding check is the orchestrator's. In the lane I added the conformance test
`RUN-R.3.md` §3 asks each lane to own:

* `test_the_contract_module_matches_the_committed_interface_snapshot` — parses
  `contract.pyi` and compares, name by name: dataclass fields in order, methods
  rendered as `name(param, …)` (a `@property` counts as an attribute), function
  parameters as a prefix of the live ones, and any extra live parameter must be
  keyword-only with a default — the one additive shape §5 allows.
* `test_the_package_exports_the_snapshot_list_plus_the_ruled_delta`.

Non-vacuity of the conformance test: renaming `Snapshot.states` to
`states_renamed` in a scratch copy fails it
(`AssertionError: Snapshot fields drifted`), and the exports test fails against
the **pruned base `src/`** (`assert set() == frozenset({'PERSONAL_FIELDS', …})`).
The class/method shape half of the test also passes against the pruned skeleton,
because pruning kept the signatures — the honest reading is that the shape test
proves the rebuild did not drift, while the behaviour is proved by the tests that
failed at base (§5.2).

### 4.3 Authored interface delta

`aioloxone.__all__` grows six names over the snapshot: `Target`,
`StructureStore`, `PERSONAL_FIELDS`, `REDACTION_MARKER`, `SECRET_FIELDS`,
`redacted_payload`. Authority: CG-G10-13 states "`Target` is exported and
`__all__` is regenerated"; CG-3 requires one set and one helper that a consumer
must not redefine, which means they have to be importable from the package root;
`StructureStore` is the object a consumer receives from the session (SR-1.8).
Nothing was removed, renamed or reordered: `test_the_package_exports_the_snapshot_list_plus_the_ruled_delta`
pins the delta as an exact set, so an accidental extra export fails.

`to_jsonable` grew `redact` — keyword-only with a default, the shape the note
allows; it is listed here as well so the orchestrator's interface check has it in
writing.

## 5. Tests, vectors, properties, non-vacuity

### 5.1 Counts

`uv run --no-sync pytest tests/test_contract.py tests/test_errors.py tests/test_redaction.py`
→ **161 passed**. `tests/test_schema.py` (schema mirror, row-mate of another
lane) → 44 passed alongside.

### 5.2 Whole-lane suite, and the three failures this lane fixed

Collectable subset (ten modules excluded, §6.4):

```
lane head:  28 failed, 273 passed, 1 skipped, 47 errors in 5.24s
lane base:  31 failed, 164 passed, 1 skipped, 47 errors in 4.65s
```

Fixed by this lane, all three in this row and all three failing at base because
the pruned skeleton lacked the R.3 shape:

```
FAILED tests/test_contract.py::test_dummy_session_satisfies_protocol
FAILED tests/test_contract.py::test_to_jsonable_plain_shapes
FAILED tests/test_contract.py::test_token_data_field_set_is_exact
```

Newly failing: none (`comm -13 base_failed.txt mine_failed.txt` is empty). The
remaining 28 failures and all 47 collection errors are identical at base and
head and live in other rows' suites (§6.4).

### 5.3 Vectors and properties

Loaded, never retyped:

* `docs/spec/vectors/structure-index.json` → `SI-31-personal-field-marks-pinned`
  (`PERSONAL_FIELDS` compared group by group, plus the no-extra-group check and
  the "the names are still fields on the model" check).
* `schema/contract-v1.json` → event tags (`oneOf`/`const`), `ConnectionState`
  enum values, `CONTRACT_VERSION` from the `$id`, and the event-tag set behind
  `iter_expected_types()`.
* `docs/contract.md` §Errors → the error table versus `errors.__all__` and the
  shipped tree.

Seven hypothesis properties:

| Property | File |
|---|---|
| token mapping round-trips, and an optional member is present iff set | `test_contract.py` |
| `StateValue` serialisation and the naive-timestamp refusal | `test_contract.py` |
| the walk either converts or raises only `TypeError` | `test_contract.py` |
| aware datetimes always render as ISO 8601 UTC | `test_contract.py` |
| redaction is idempotent and never keeps a marked value | `test_redaction.py` |
| `str(exc)` is exactly message + numeric context | `test_errors.py` |

(plus one `@given`-driven table sweep in `test_contract.py`).

### 5.4 Mutation

**Hand-run sweep — 17/17 caught.** Each of the seventeen reverts below was
applied to a scratch copy of the lane's `src/` and the full own-row suite was
run; every one failed. The script is `/tmp/wpR3/mutations.py` (kept out of the
repository; it is reproduced in §9 of this report's appendix as a list).

CG-2 set refusal · CG-1 per-uuid annotation · CG-1 event annotation · one
personal field removed · token value unmarked · media-server section unmarked ·
operating-mode values unmarked · `Target` unredacted-serialisable · raw block
serialisable · `from_mapping` inventing `token_rights=0` · `client_uuid` dropped
from the store · `start_updates` removed · marker replaced by the value ·
`CONTRACT_VERSION` bumped against the schema · naive datetime published ·
dataclass field renamed · personal-field set split into a second copy.

**`mutmut` 3.8.1 baseline.** `[tool.mutmut]` in `pyproject.toml` is the target
set, but `mutmut run` in the lane dies at "failed to collect stats" because the
lane's own `tests/r3` and `tests/test_check_coverage.py` cannot collect (§6.4),
and mutmut 3 copies the project into `mutants/` without `docs/`, which the
snapshot and vector tests read. So the baseline ran in a scratch copy:
`src/` + `tests/{test_contract,test_errors,test_redaction,test_schema}.py` +
`docs`, `schema`, `scripts`, and those four test files pointed at the lane's
spec files by absolute path (disclosed: the scratch is a measurement harness, not
a second tree). Baseline green: 189 passed. Result:

```
3110/3110  🎉 427 killed  🫥 2609 no covering test  🙁 74 survived  ⏰ 0
```

Survivors by module (mine in bold): **contract 56**, **errors 19**,
**redaction 1**; the other 40 are in `controls`, `testing`, `protocol`,
`structure` — other rows' pruned modules. The 2609 "no covering test" mutants
are in the files my four test files do not import: my own modules are at 100 %
statement *and* branch coverage, so every mutant in them had a covering test and
lands in killed-or-survived. mutmut 3.8's `results` lists survivors only, so the
per-module killed count is not reportable from it.

Disposition of the 76 survivors in my modules, from `mutmut show` on the samples:

* **Message-text mutants** (`"XX…XX"`, case flips, `type(node).__name__` →
  `type(None).__name__`, `cast("Any", …)` → `cast(None, …)`, and the same inside
  the three `_refuse_*` helpers): the exception still raised, only its sentence
  changed. The tests match on the meaning (`match="must not be empty"`), not on
  the whole sentence, on purpose: a wording change must not break a consumer-
  facing test. Accepted as equivalent-with-reason.
* **Redundant-branch mutants** that were *not* equivalent were removed from the
  code rather than test-pinned: `_mark_every_leaf`'s `key if isinstance(key, str)
  else _json_key(key)` (three survivors — `_json_key` is idempotent on strings,
  so the ternary was noise) and `PERSONAL_FIELDS.get("project_names", frozenset())`
  (two survivors — the defensive default made a missing group silently stop
  redacting; it is now an import-time index, which fails loudly). Redaction went
  from 3 survivors to 1 in the rerun.
* **`_snake`'s `index-1` → `index-2`** (the last redaction survivor): equivalent
  for every class name this package defines, none of which embeds an acronym.
  Rather than complicate the helper for an impossible input, the rule and its
  limit are now pinned by `test_the_owner_name_follows_the_one_splitting_rule_it_documents`.
* **`errors.__init__` mutants** (19): every one is a default-argument or
  message-text mutation in a class this lane may not rebuild; the tree, codes and
  rendering are pinned by §5.1's tests. Left as survivors of a file owned by the
  sentences-only ruling.

## 6. Gate commands and results

Verbatim summary lines; `R3_*` as in §1.2.

### 6.1 `uv run --no-sync ruff check src/aioloxone/contract.py src/aioloxone/redaction.py src/aioloxone/__init__.py tests/test_contract.py tests/test_errors.py tests/test_redaction.py`

`All checks passed!`

### 6.2 `uv run --no-sync ruff format --check <same six files>`

`6 files already formatted`

### 6.3 `uv run --no-sync mypy`

Own files: no output for any of the six. Repository-wide it stops at
`Found 555 errors in 28 files (checked 73 source files)` — every one of them in
other rows' pruned stubs and their tests (pre-existing at the base).

Repository-wide ruff likewise: `Found 3690 errors.` and
`31 files would be reformatted, 43 files already formatted`, same story.

### 6.4 `uv run --no-sync pytest`

```
ERROR tests/r3/test_build_lane_repo.py - FileNotFoundError: [Err...
ERROR tests/r3/test_dispatch.py - FileNotFoundError: [Err...
... (10 errors during collection)
!!!!!!!!!!!!!!!!!!! Interrupted: 10 errors during collection !!!!!!!!!!!!!!!!!!!
```

Cause, one line each: nine modules import `tests/provenance/git_env.py`, which
the lane build did not ship (`git ls-files tests/provenance` is empty), and
`tests/test_package.py` reads `scripts/check_package_contents.py`, also absent.
With those ten excluded the suite runs: §5.2's numbers. Rule 12's "pytest passes"
is therefore **BLOCKED in this lane** and not something this row can fix without
writing outside its row — the fix belongs to the lane build (`build_lane_repo.py`)
or to the orchestrator running the row's tests in a full checkout.

### 6.5 `uv run --no-sync prek run --all-files`

```
error: Failed to run hook `end-of-file-fixer`
  caused by: failed to open file `LANE.json`: Permission denied (os error 13)
```

`LANE.json`, `.r3-forbidden` and `.r3-removal` are mode `0444` (orchestrator-
owned, correctly read-only) and `end-of-file-fixer` opens every file for writing,
so the hook cannot run in a lane at all. Two more hooks cannot run here either:
`scripts/sync-agent-files.py` is absent from the lane, and `gitleaks` is not
installed (`command -v gitleaks` → nothing). The `test-fast` hook would hit §6.4
anyway. The equivalent checks were run directly: §6.1–§6.4, §8.

### 6.6 Provenance gate and interface check

```
PROVENANCE_TARGETS='src/aioloxone/__init__.py src/aioloxone/contract.py src/aioloxone/redaction.py' \
  uv run --no-sync scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed
/opt/homebrew/.../Python: can't open file
'/Users/alexandergeeraerts/r3-lanes/contract/scripts/provenance/run_gate.sh':
[Errno 2] No such file or directory
```

`scripts/` in the lane contains only `check_coverage.py` and `guard/`; the whole
`scripts/provenance/` directory (`run_gate.sh`, `interface_check.py`, the
citation, audit and similarity tools, `find_reference.sh`) is absent, as is
`tests/provenance/`. I did not reconstruct any of it and did not substitute a
weaker check for the citation or similarity stages. The similarity search in
particular needs the reference tree, which this lane must not read: only the
orchestrator can run it. **The provenance gate is BLOCKED in-lane; the
orchestrator's blocking run is the binding one and has to happen before merge.**

Clean-room posture of the code as written: the inputs in §1.2 are the only
sources; no reference file was opened, quoted or searched; `contract.py` carries
no reference citation and no sentence carried over from gate-approved reference
notes.

### 6.7 `git ls-files -- <row paths>`

`src/aioloxone/__init__.py`, `src/aioloxone/contract.py`,
`tests/test_contract.py`, `tests/test_errors.py` at base; plus
`src/aioloxone/redaction.py`, `tests/test_redaction.py` and this report added by
this lane. Nothing else.

### 6.8 Coverage

`uv run --no-sync python scripts/check_coverage.py` for this row:

```
 100.00 %  src/aioloxone/contract.py  (statements 322, missing 0)
 100.00 %  src/aioloxone/errors.py  (statements 44, missing 0)
 100.00 %  src/aioloxone/redaction.py  (statements 58, missing 0)
```

The script's own verdict line is `check_coverage: FAIL - 34 module(s) at or
below 95.00 %:` — the 34 are the pruned stubs of other rows, measured against
this row's tests. The R.3 lane target (100 %) holds for every module in this row.

## 7. BLOCKED items and questions for the owner

### 7.1 `LoxoneArgumentError` — write set contradicts the ruling (BLOCKED)

CG-G10-8 (accepted 2026-11-04) puts `LoxoneArgumentError` in `errors.py` and
assigns it to the `contract` lane, and the interface snapshot carries it.
`LANE.json`'s `targets` for this lane do not list `errors.py`, and the row's
instruction is sentences-only for that file. A lane cannot resolve a
contradiction about its own write set, so the class was not added and nothing in
`errors.py` changed. `tests/test_errors.py` pins the gap by name
(`DOCUMENTED_AND_MISSING`), citing both sides: it fails when the owner rules and
the class lands, and it fails the moment the contract's error table grows a
second undocumented name. `docs/contract.md` §Errors already documents the class,
so the docs and the shipped tree differ by exactly that one named row until the
ruling lands.

### 7.2 `MessageCenterEntry.name` is not in SR-7.5's set (question)

The message-centre entries carry project-chosen text, but vector `SI-31` pins
`project_names` as `category.name`, `control.name`, `operating_mode.text`,
`room.name`. `redaction.py` follows the vector exactly — no hunches — so a
message-centre name survives a redacted payload. If the owner's intent was
"every project-chosen name", the vector gains `message_center.name` (and
`SI-31`'s own test changes with it); that is a spec edit, not a lane decision.

### 7.3 `CHANGELOG.md` is not in the lane (gap, text supplied)

`CHANGELOG.md` does not exist in the lane tree, so rule 12's CHANGELOG step could
not be performed here. It is deliberately **not** created: the file exists in the
full repository and a new stub on this branch would overwrite it at merge. Entry
for the orchestrator to apply under `## Unreleased`:

```markdown
### Added
- `aioloxone.redaction` with the one personal-field set (`PERSONAL_FIELDS`),
  the fixed marker `[redacted]`, and `redacted_payload(obj)` for a payload you
  can share. `to_jsonable` gained an opt-in `redact=True` that marks those
  fields, drops whole-document blocks and keeps every key and shape, so a
  consumer sees one document either way.
- The contract now carries `Target` (the resolved device target — hold it, do
  not serialise it unredacted), a session `target` property, and token records
  that keep `token_rights` (raw, never decoded) and `client_uuid`.

### Changed
- `to_jsonable` now refuses a `set` or `frozenset` instead of publishing it in
  an order that changes between runs.
- Every subscribe callback may now be a sync or an async callable.
```

### 7.4 Lane build gaps to fix in `build_lane_repo.py`

* `tests/provenance/git_env.py` missing → 9 `tests/r3` modules cannot collect.
* `scripts/check_package_contents.py` missing → `tests/test_package.py` cannot
  collect.
* `scripts/sync-agent-files.py` missing → the `agent-files-sync` hook cannot run.
* `docs/rework/queue/RUN-R.3.md` missing → the runbook's own guard tests
  (`tests/r3/test_runbook_lines_pass_the_guard.py` and friends) cannot run, and
  this report quotes the runbook from the lane task text, not from the file.
* Read-only orchestrator files (`LANE.json`, `.r3-forbidden`, `.r3-removal`) are
  in prek's file list; `end-of-file-fixer` fails on them with `EACCES`.
* `.gitignore` is absent, so `.coverage`, `coverage.json` and `__pycache__/` show
  up as untracked in every lane run. (I removed my own artifacts rather than add
  a `.gitignore` outside the row.)
* `.venv` had no installed project and `uv sync --frozen` cannot complete because
  `README.md` is absent from the pruned tree, and `dev` is a dependency group,
  not an extra: `uv sync --frozen` fails on the missing README. I used
  `uv sync --frozen --no-install-project` and a
  `.venv/.../_r3_lane_dev.pth` pointing at `src` — local to this machine, nothing
  committed.

## 8. AUDIT entries for this row

`docs/provenance/AUDIT.md` is not present in the lane, so the entries are stated
here for the orchestrator to paste, using the class vocabulary that
`docs/provenance/contract-gate.md` uses (R-D1: *Exposed counts as Ported*).

| Module | Class | Inputs | Gate numbers |
|---|---|---|---|
| `src/aioloxone/contract.py` | Clean (rebuilt from spec, spec-only inputs) | `docs/contract.md`, `docs/spec/contract-pending.md` CG-G10-1/6/9/10/12/13, `schema/contract-v1.json`, `docs/spec/structure.md` SR-1.8, `docs/provenance/interface/aioloxone/contract.pyi` | ruff/format/mypy clean; 161 own-row tests pass; 100 % stmt+branch; 17/17 hand mutations killed; interface conformance test passes, fails on a field rename |
| `src/aioloxone/redaction.py` | Clean | `docs/spec/structure.md` SR-7.1/7.2/7.5/7.6, `docs/spec/contract-pending.md` CG-G10-6, `docs/provenance/contract-gate.md` CG-3, vector `SI-31`, `docs/contract.md` §Target/§Ordering guarantees | same, plus `mutmut`: 1 survivor, dispositioned §5.4 |
| `src/aioloxone/__init__.py` | Clean (export list; delta authorised) | `docs/provenance/interface/aioloxone/__init__.pyi`, CG-G10-13, CG-3 | exports pinned by test; delta = 6 names, §4.3 |
| `tests/test_contract.py`, `tests/test_errors.py`, `tests/test_redaction.py` | Clean | the same specs and vectors; `docs/contract.md` §Errors | 161 pass; 7 properties; the CG-3 leak hunt; vector and schema mirrors loaded, not retyped |

## 9. Integration smoke

**BLOCKED: integration smoke.** The lane sandbox has no session/transport layer
built (other rows' modules are pruned stubs) and no fake-Miniserver harness that
runs end to end, and the lane's own `tests/test_package.py` cannot collect
(§6.4). The orchestrator runs the smoke outside the sandbox. Nothing here touches
hardware, and no `loxone` MCP tool was used.

## 10. Commands, in order

```bash
uv sync --frozen --no-install-project                    # §7.4: --frozen alone fails on the absent README
uv run --no-sync ruff check --fix --output-format=concise <own files>
uv run --no-sync ruff format <own files>
uv run --no-sync mypy
uv run --no-sync pytest tests/test_contract.py tests/test_errors.py tests/test_redaction.py
uv run --no-sync pytest <lane suite, ten uncollectable modules excluded>
git worktree add --detach /tmp/wpR3/base HEAD            # base comparison, §5.2
uv run --no-sync pytest … && uv run --no-sync python scripts/check_coverage.py
uv run --no-sync prek run --all-files                    # §6.5, blocked
python3 /tmp/wpR3/mutations.py                           # 17/17, §5.4
cd /tmp/wpR3/mutmut-run && mutmut run                    # §5.4 baseline
uv run --no-sync python /tmp/wpR3/interface_selfcheck.py # §4.2 substitute
```
