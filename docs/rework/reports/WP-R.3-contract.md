# WP-R phase R.3 — lane `contract`

Lane repository: `~/r3-lanes/contract`, branch `wp/R.3-contract`.
Lane base commit: `1a3cc870b1677d989f312d85c6b5f9c8b99ea89d`
(`lane base (contract, from e6458312f57d1ab8a082d00b639ad076c0958056)`) — the
first commit of this lane repository, as the round-2 review item 5 requires.

> **Round 1's shas are history.** Round 1 was written against an earlier lane
> build whose base and `.r3-removal` were `d13e9558c7c31b1a183575a4dcf9134fd87f34ce`
> (`lane base (contract, from 4f8feae…)`) and whose `R3_REMOVAL` was that same sha.
> That repository no longer exists. The lane was rebuilt before round 2: base and
> `.r3-removal` are now `1a3cc87…`, `R3_PREREWRITE` is unchanged at `7de6aed…` and
> still matches the runbook pin. Sections 1 to 10 keep round 1's wording and
> numbers; §R2 restates what changed.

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
| `__init__.py` exports | done; delta is three ruled names (§R2.4 supersedes §4.3) |
| Own-module tests | 174 passed in round 2 (`test_contract.py`, `test_errors.py`, `test_redaction.py`); 161 in round 1 |
| Coverage of own modules | `contract.py` 100 %, `redaction.py` 100 %, `errors.py` 100 %, `__init__.py` 100 % (statements and branches) |
| Hand-run mutation sweep (17 reverted rulings) | 17/17 caught; round 2 adds 11 more, 11/11 (§R2.9) |
| `mutmut` baseline | run in a scratch copy; 56 + 19 + 1 survivors in my modules, dispositioned in §5.4 |
| ruff / ruff-format / mypy on the seven row files | clean |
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

### 4.3 Authored interface delta (superseded by §R2.4)

> **Round 2 withdrew most of this section.** CG-G10-8 forbids a package-root name
> that no ruling names, so `PERSONAL_FIELDS`, `REDACTION_MARKER` and
> `redacted_payload` are no longer exported from `aioloxone` and `SECRET_FIELDS`
> is not public at all. The delta is three names — `Target`, `StructureStore`,
> `LoxoneArgumentError` — each named by a ruling. §R2.4 is the current text and
> `test_the_package_exports_the_snapshot_list_plus_the_ruled_delta` pins it.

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

### 7.1 `LoxoneArgumentError` — write set contradicted the ruling (RESOLVED in round 2)

> **Resolved.** The re-scoped row lists `src/aioloxone/errors.py` and
> `tests/test_errors.py`, so the contradiction this item reported is gone; the
> class, the `reason` keyword and the gap-pin were handled in `85cc66c`. See
> §R2.2 for what shipped and §R2.9 for the reverted-ruling runs. The text below
> is kept as the record of why round 1 did not add it.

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

`docs/provenance/AUDIT.md` is not present in the lane. The inputs and the gate
numbers are stated here for the orchestrator to paste; **the classification is
not assigned by this lane** (round 2 item 5) — the AUDIT owner applies the class
vocabulary of `docs/provenance/contract-gate.md`, including R-D1 (*Exposed counts
as Ported*), and this row has no view on whether these modules are `Clean` or
something else. Numbers are as of round 2.

| Module | Inputs read while writing it | Gate numbers |
|---|---|---|
| `src/aioloxone/contract.py` | `docs/contract.md`, `docs/spec/contract-pending.md` CG-G10-1/6/9/10/12/13, `schema/contract-v1.json`, `docs/spec/structure.md` SR-1.8, `docs/provenance/interface/aioloxone/contract.pyi` | ruff/format/mypy clean; 174 own-row tests pass; 100 % stmt+branch; 11/11 round-2 mutations killed (§R2.9) plus the 17 of §5.4; annotation conformance test passes and fails on a reverted annotation |
| `src/aioloxone/errors.py` | `docs/contract.md` §Errors, `docs/spec/contract-pending.md` CG-G10-8, `docs/provenance/interface/aioloxone/errors.pyi` | ruff/format/mypy clean; 80 tests; 100 % stmt+branch; snapshot conformance on names, bases and `__init__` signatures |
| `src/aioloxone/redaction.py` | `docs/spec/structure.md` SR-7.1/7.2/7.5/7.6, `docs/spec/contract-pending.md` CG-G10-6, `docs/provenance/contract-gate.md` CG-3, vector `SI-31`, `docs/contract.md` §Target/§Ordering guarantees | as above; `mutmut` survivor dispositioned §5.4; one exported rule set (§R2.4) |
| `src/aioloxone/__init__.py` | `docs/provenance/interface/aioloxone/__init__.pyi`, CG-G10-3/8/13 | exports pinned by test; delta = 3 names (§R2.4 supersedes §4.3) |
| `tests/test_contract.py`, `tests/test_errors.py`, `tests/test_redaction.py` | the same specs and vectors; `docs/contract.md` §Errors; both interface snapshots | 174 pass; 7 properties; the CG-3 leak hunt; vector and schema mirrors loaded, not retyped |
| `tests/corpus/tables-text-alignment/meta.json` and the three sentence-only files of §R2.8 | `docs/corpus.md`, `docs/spec/protocol.md` §5.2–§5.4, `schema/corpus-v1.json`, the entry's own decoded frame | `tests/test_corpus_schema.py` 67 passed; corpus replay blocked only on the protocol row's stubs |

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

---

# Round 2 (2026-11-07) — review returned CHANGES

The lane repository was rebuilt between rounds. Current lane facts:

```
lane base   1a3cc87  lane base (contract, from e6458312f57d1ab8a082d00b639ad076c0958056)
.r3-removal 1a3cc870b1677d989f312d85c6b5f9c8b99ea89d
R3_PREREWRITE 7de6aed75b09b207b42765b6d30e8892c51f94ef  (as the dispatch sets it)
```

Round 1 measured its "before" numbers against `d13e9558` (that lane build is
replaced); every "lane base" number below is `1a3cc87`, the first commit of *this*
lane repository, as item 5 requires. `.r3-removal` holds that same sha, so in this
build the removal *is* the base: the tree opened already stripped, and nothing was
removed after the lane opened. `R3_PREREWRITE` is unchanged from round 1 at `7de6aed`. The runbook is not in this
lane (`docs/rework/` holds `reports/` only, §6.4), so the value is taken from the
environment as the dispatch sets it; nothing in the lane contradicts it.

This round's row also owns `src/aioloxone/errors.py`, `tests/test_errors.py`,
`tests/corpus/tables-text-alignment/meta.json` (Ported) and the sentence-only
files `tests/corpus/tables-daytimer/meta.json`,
`tests/corpus/tables-weather/meta.json`, `tests/fixtures/controls/A.9.json`,
`tests/fixtures/controls/A.11.json`.

## R2.1 Item 1 (HIGH) — the walk reached a dataclass's fields before its own lean view

Confirmed by reproduction, not by reading: `to_jsonable` tried `isinstance(node,
dataclass)` before `to_jsonable` on the object, so any object that is *both* —
which is what a parsed structure is — never got asked. With a dataclass carrying
one `frozenset` member and its own view, the pre-fix walk raised

```
TypeError: to_jsonable: frozenset is not part of the contract because its order
is not deterministic; pass the values in the order you mean (CG-2)
```

which is the exact symptom the review described for a snapshot of a real parsed
`Structure`: the members the lean view exists to leave out were reached first.

Fixed by ordering the rules explicitly. `_convert` now handles scalars, mappings
and sequences inline and hands everything else to `_convert_object`, which asks
`_own_lean_view(node)` before it looks at fields. `_own_lean_view` returns the
object's own `to_jsonable` when it carries one and returns `None` for the
contract's own shapes — their field names *are* the schema's field names, so a
`to_jsonable` bolted onto `Snapshot` must not become a way around
`schema/contract-v1.json`. `_convert_object` calls the view, refuses one that
returns the object itself (`_refuse_self_view`, which is what made the old
identity shortcut recurse forever), and walks the result back through `_convert`.
That last step is what keeps redaction whole: the view arrives with the owner in
force, so marked fields inside it become `[redacted]`
(`test_…_is_asked_before_its_fields_are_walked`) and a whole-document key inside a
view is still refused (`test_snapshot_structure_uses_the_lean_view_only`, unchanged
from round 1). `redacted_payload` shares the code path, so the same test pins both
entry points, at depth inside a container as well as at the top.

* Files: `src/aioloxone/contract.py`, `tests/test_contract.py`.
* Non-vacuity: reverting the order (`lean = None`) fails
  `test_an_object_with_a_lean_view_is_asked_before_its_fields_are_walked`; removing
  the self-view guard fails
  `test_a_lean_view_that_returns_itself_is_refused`. Both in §R2.9.

## R2.2 Item 2 (CG-G10-8) — `LoxoneArgumentError` and the `reason` keyword

Implemented exactly as `docs/provenance/interface/aioloxone/errors.pyi` gives
them:

```python
class LoxoneArgumentError(LoxoneCommandError, ValueError):
    def __init__(self, message: str, *, reason: str) -> None: ...

class LoxoneUnsupportedError(LoxoneCommandError):
    def __init__(self, feature: str, *, reason: str | None = None) -> None: ...
```

The two bases are not decoration: `LoxoneCommandError` keeps it inside the
command family `docs/contract.md` §Errors documents, and `ValueError` is what a
caller already catches when they pass an argument that does not exist. `reason` is
required on the argument error — the refusal word is the whole point of the class
— and optional on the unsupported error, whose old positional `feature` behaviour
is unchanged so nothing written against round 1 breaks.

Round 1's BLOCKED item is dropped. It said the write set contradicted the ruling:

> `LANE.json`'s `targets` for this lane do not list `errors.py`, and the row's
> instruction is sentences-only for that file.

The re-scoped row now lists `errors.py` and `tests/test_errors.py`, so the
contradiction is resolved by the owner and the gap-pin (`DOCUMENTED_AND_MISSING`)
is deleted rather than left to fail.

* Files: `src/aioloxone/errors.py`, `tests/test_errors.py`.
* New tests: the class is in the hierarchy table with both bases; both refusal
  words (`argument_out_of_range`, `no_such_command`) are pinned as the words CG-G10-8
  names; building without `reason` raises `TypeError`; `reason=` is accepted by
  `LoxoneUnsupportedError`; and `test_the_error_module_matches_the_committed_interface_snapshot`
  compares the module to the snapshot's class list, bases and `__init__`
  parameters (names, kinds, defaults).
* Non-vacuity: dropping the name from `__all__`, widening `reason` to a defaulted
  parameter, deleting the `reason` keyword from the unsupported error and dropping
  the class from the hierarchy each fail a named test (§R2.9).

## R2.3 Item 3 — interface drift, annotations, and `CONTRACT_VERSION`

`CONTRACT_VERSION` is back to the snapshot's annotation: `CONTRACT_VERSION: int = 1`,
not `Final[int]`. `interface_check.py` compares annotations, and CG-G10-12 forbids
a lane regenerating the snapshot to match its own code, so where the two disagree
the code moves. The rule still holds in substance — nothing in the library
assigns to it, and `test_contract_version_matches_the_schema` keeps it equal to
`schema/contract-v1.json`.

Conformance now compares annotations, not only names.
`test_the_public_annotations_match_the_committed_snapshot` parses
`contract.pyi` and walks it: module-level annotated constants, class attributes
(including `ClassVar`s such as `MiniserverSession.stats_schema_version`) and
dataclass fields, every parameter annotation of every method and function, and
every return annotation. Snapshot text and live text are each re-unparsed through
`ast` (`_normalise`) so spacing, brackets and `Optional` spelling cannot make a
difference that is not one. Two tests read the drift map:

* unexpected drift fails — a name that kept its shape is how a consumer gets
  surprised, e.g. `TokenData.token_rights` becoming `str`;
* listed drift must still be drift —
  `test_the_ruled_widening_is_what_the_snapshot_still_lacks` re-reads the live
  annotation and requires `Awaitable` in it and not in the snapshot, so the list
  cannot hollow out in either direction.

The deltas this leaves with the owner are listed in §R2.6. `CG-3`'s `redact=` is a *parameter
addition*, not a changed annotation, so it is pinned where additions belong —
`_extra_parameters`, which already requires every extra live parameter to be
keyword-only with a default (round 1 §4.2).

* Files: `src/aioloxone/contract.py`, `tests/test_contract.py`.
* Non-vacuity: writing `Final` back fails the annotation test; narrowing
  `subscribe`'s callback to the snapshot's shape fails the widening test (§R2.9).

## R2.4 Item 4 — one rule set, and the package root

`SECRET_FIELDS` is now `_SECRET_FIELDS` and `is_secret_field` is gone: the module
exports one rule set, `PERSONAL_FIELDS`, and one public question, `is_marked`,
which is the only thing that joins the two tables. The secret names are still the
second half of the decision — `_UNREDACTABLE_OWNERS` cannot lean on the `personal`
marker, because a real project names a field `personal` and means "personality",
so the unredactable-owner rule is keyed on the names themselves and not on a
marker a project can define away — but they are an internal table now, and there
is no second exported rule set beside `PERSONAL_FIELDS`. No module in `src/`
imports the redaction module but `contract.py`, so nothing had to change;
`PERSONAL_FIELDS` keeps its single address in `aioloxone.redaction` and the test
asserts the old public names are gone.

The package root stops growing aliases. `PERSONAL_FIELDS`, `REDACTION_MARKER` and
`redacted_payload` are no longer exported from `aioloxone`; `to_jsonable` stays,
because the contract puts it there. The root is now the committed snapshot plus
exactly the three names a ruling names — `Target` (CG-G10-13: "`Target` is
exported and `__all__` is regenerated", and `MiniserverSession.target` cannot
spell a Protocol it does not export), `StructureStore` (CG-G10-3, named in the
session signature) and `LoxoneArgumentError` (CG-G10-8). This supersedes §4.3:
the delta is three names, not six, and `test_the_redaction_surface_stays_in_the_module_cg_3_names`
asserts the redaction names are absent from the root and present in the module.

* Files: `src/aioloxone/redaction.py`, `src/aioloxone/__init__.py`,
  `tests/test_redaction.py`, `tests/test_contract.py`.
* Non-vacuity: re-exporting `SECRET_FIELDS` fails
  `test_the_module_exports_one_rule_set_and_keeps_the_secrets_private`; adding
  `PERSONAL_FIELDS` or `redacted_payload` to the root fails the export delta test
  (§R2.9).

## R2.5 Item 5 — report and lint fixes

* **Lane base.** §R2's preamble states the correction: the base is `1a3cc87`, the
  first commit of this lane repository, and every round-2 number is measured
  there or at HEAD. Round 1's `d13e9558` comparison is left in place as history
  with this pointer.
* **`I001`.** `src/aioloxone/__init__.py` sorts clean; `ruff check` over the seven
  round-2 files exits 0 (§R2.7).
* **AUDIT classes.** §8 assigned classes (`Clean`, with inputs and gate numbers).
  That is not a lane's call, so the class column is withdrawn and §8 now carries
  inputs and gate numbers only, for whoever fills `docs/provenance/AUDIT.md`.

## R2.6 Needs snapshot update (owner)

`docs/provenance/interface/aioloxone/` predates the rulings accepted after
2026-11-01 and no lane may regenerate it (CG-G10-12). Six items, all implemented
in the lane and pinned by name in the tests so the snapshot cannot drift twice:

| # | Snapshot says | Ruling says | Test that pins it |
|---|---|---|---|
| 1 | `MiniserverSession.subscribe(cb: Callable[[StateValue], None])` | CG-1: the callback may return `None \| Awaitable[None]` | `AUTHORED_ANNOTATION_DELTA["contract.MiniserverSession.subscribe(cb)"]` |
| 2 | `subscribe_events(cb: Callable[[SessionEvent], None])` | CG-1, same widening | `…subscribe_events(cb)` |
| 3 | `subscribe_connection(cb: Callable[[ConnectionChanged], None])` | CG-1, same widening | `…subscribe_connection(cb)` |
| 4 | `subscribe_structure_changed(cb: Callable[[StructureChanged], None])` | CG-1, same widening | `…subscribe_structure_changed(cb)` |
| 5 | `to_jsonable(obj)` | CG-3: `redact: bool \| None = None`, keyword-only | `_extra_parameters` in the module conformance test |
| 6 | `__init__.pyi` exports no `Target`, `StructureStore` or `LoxoneArgumentError` | CG-G10-13, CG-G10-3, CG-G10-8 each name one | `AUTHORED___ALL___DELTA` |

Items 1 to 4 are annotations the snapshot does not carry; 5 is a parameter
addition and 6 is the root list, and both are additive in the sense
`docs/contract.md` §Versioning gives (quoted at `docs/spec/contract-pending.md`
line 33: additive = a new member, nothing removed or renamed). The interface note
says the snapshot is regenerated "only when a contract ruling changes a public
signature" and that the diff of that regeneration *is* the review of the ruling —
which is an owner action, not a lane one (CG-G10-12, and the note's own "Do not
`fix` a row by regenerating from today's code"). The README also lists what the
snapshot *does* already carry from CG-G10-12 (`Target`, `StructureStore`,
`LoxoneArgumentError`, the `LoxoneUnsupportedError` `reason` keyword): those are
implemented here, not requested above.

When the owner regenerates, the two delta lists fail on purpose: a listed delta
that has gone away fails `test_the_public_annotations_match_the_committed_snapshot`,
which is the signal to delete the entry.

## R2.7 Verification, round 2

Seven files in this row's code and tests, all `--no-sync`:

```
uv run --no-sync pytest tests/test_contract.py tests/test_errors.py tests/test_redaction.py -q
  174 passed          (64 + 80 + 30)
uv run --no-sync ruff check   <seven files>   exit 0, no findings
uv run --no-sync ruff format --check <seven files>   7 files already formatted
uv run --no-sync mypy         <seven files>   Success: no issues found in 7 source files
```

Coverage of the lane's modules, statement *and* branch, from the run above:

| Module | Stmts | Branches | Coverage |
|---|---|---|---|
| `src/aioloxone/contract.py` | 335 | 86 | 100 % |
| `src/aioloxone/errors.py` | 47 | 6 | 100 % |
| `src/aioloxone/redaction.py` | 59 | 20 | 100 % |
| `src/aioloxone/__init__.py` | 6 | 0 | 100 % |

`scripts/check_coverage.py` still reports FAIL for the lane as a whole — 34
modules at or below the floor, every one of them another row's stub — and the
four rows above are 100.00 % in its own table.

Corpus and schema, the part of the suite my row feeds:

```
uv run --no-sync pytest tests/test_corpus_schema.py -q            67 passed
uv run --no-sync pytest tests/corpus tests/test_corpus_schema.py  17 failed, 70 passed
```

Before §R2.8 those two commands were 19 broken: the absent
`tables-text-alignment/meta.json` made `load_all_corpora` raise
`CorpusError: tables-text-alignment: meta.json is required` for the whole set.
The 17 that remain all end in `NotImplementedError: lane stub: implementation
absent by design (WP-H.2)` inside `protocol/framing.py` and `protocol/tables.py` —
the protocol row's rebuild, not data.

Whole-lane suite, excluding the two modules that import the pruned `scripts/**`
(`tests/test_package.py`, `tests/r3/**` — §6.4):

```
40 failed, 297 passed, 1 skipped, 19 errors
  17 tests/corpus/test_a3_framing_tables.py       lane stubs (protocol row)
  11 tests/meta/test_hook_wrappers.py             pruned root files
   9 tests/test_gitleaks_allowlist.py            owner patch 12b absent
   8 tests/meta/test_opencode_patch_parser.py    pruned root files
   7 tests/meta/test_agent_files.py              root CLAUDE.md absent
   6 tests/meta/test_guard_budget.py             pruned root files
   1 tests/meta/test_repo_hygiene.py             .gitignore absent
```

None of the 59 is in this row's files; the causes are the lane build gaps of §6.4
and §7.4. Lane-wide `mypy` reports 529 errors in 25 files — every other row's
stub, as in round 1 — while the seven files above are clean. `prek run --files`
on the row passes `end-of-file-fixer`, `trailing-whitespace`, `ruff-check`,
`ruff-format`, `gitleaks`, `protected-files` and skips `agent-files`; the
aggregate `prek run --all-files` still aborts at the `provenance-gate` hook,
because `scripts/provenance/run_gate.sh` is not in the lane (§6.6), and the
`mypy` hook fails lane-wide on the other rows' stubs. The provenance gate and
`interface_check.py` therefore remain the orchestrator's runs.

## R2.8 Row files the review added

* `tests/corpus/tables-text-alignment/meta.json` — written from `docs/corpus.md`
  (format, field table, synthetic-versus-recorded) and `docs/spec/protocol.md`
  §5.2, after decoding the entry's own frame: identifier 3, declared length 124,
  `textLength` 0 then 5 then 7, pad bytes `—`/`000000`/`00`, and the third record
  ending exactly on the declared length. `frames.jsonl` and `expected.jsonl` are
  untouched evidence. `date` stays the entry's build date (2026-11-01, matching
  its siblings); the metadata file itself is new in this commit.
* `tests/corpus/tables-daytimer/meta.json`, `tests/corpus/tables-weather/meta.json`
  — sentences only. Both closed with "The earlier code returned {} for this
  table.", a claim about the implementation under rewrite that this lane may
  not read and so cannot cite. The notes now give the documented layout, the
  [D] pages, and the
  open live check (LC-A.3-2) for daytimer.
* `tests/fixtures/controls/A.9.json`, `tests/fixtures/controls/A.11.json` — the
  synthetic project name in `msInfo.projectName` named the implementation under
  rewrite. Nothing in the repository reads that field (`grep -rn projectName
  tests/ src/ --include="*.py"` finds no reader), and `A.12.json` already uses a
  neutral `msName`, so both now read `WP A9 Test Project` / `WP A11 Test Project`.
  Every other byte, including `serialNr`, is unchanged.

## R2.9 Non-vacuity runs, round 2

`/tmp/wpR3/nonvacuity.py` (outside the repository) reverts one ruled behaviour at
a time, runs the named test, restores the file, and prints the verdict. Eleven for
eleven killed:

| Reverted ruling | Test that fails |
|---|---|
| lean view asked first | `test_an_object_with_a_lean_view_is_asked_before_its_fields_are_walked` |
| self-view guard | `test_a_lean_view_that_returns_itself_is_refused` |
| `CONTRACT_VERSION: int` | `test_the_public_annotations_match_the_committed_snapshot` |
| CG-1 widening on `subscribe` | `test_the_ruled_widening_is_what_the_snapshot_still_lacks` |
| `SECRET_FIELDS` exported | `test_the_module_exports_one_rule_set_and_keeps_the_secrets_private` |
| `PERSONAL_FIELDS` on the root | `test_the_redaction_surface_stays_in_the_module_cg_3_names` |
| `redacted_payload` on the root | `test_the_package_exports_the_snapshot_list_plus_the_ruled_delta` |
| `LoxoneArgumentError` out of `__all__` | `test_the_documented_error_table_is_the_shipped_hierarchy` |
| `reason` keyword removed | `test_the_unsupported_error_takes_the_refusal_word_as_a_keyword` |
| `reason: str \| None = None` | `test_the_error_module_matches_the_committed_interface_snapshot` |
| `reason` defaulted at runtime | `test_the_argument_error_refuses_to_build_without_a_word` |

Two runs are not in the script because they are deletions, not mutations: removing
`tests/corpus/tables-text-alignment/meta.json` puts 19 corpus and schema tests back
to error (§R2.7), and the prose changes in §R2.8 are pinned by nothing — no test
reads `projectName`, and `notes` is free text — so they are reported as prose
fixes rather than as tested behaviour.

## R2.10 Commits and status

| Commit | Subject |
|---|---|
| `85cc66c` | `errors: add the argument-refusal error the interface names` |
| `d48da65` | `contract: ask an object for its own lean view before walking its fields` |
| `051df89` | `redaction: publish one rule set and keep it out of the package root` |
| `1b53e41` | `corpus: write the text-alignment entry metadata and clean the owned prose` |
| (this commit) | `docs: answer the contract lane review` |

Each commit is one review item's code with its own message; the four code and
data commits are not individually green, because the package root, the error
table and the export test form one invariant — `tests/test_contract.py` cannot
pass until the root and the delta list change together. The verification in §R2.7
is reported at the tip, which is what AGENTS.md rule 12 means by done. No
`Co-Authored-By`, no `Assisted-by`, no `Signed-off-by`: the human sending the PR
signs it and discloses the AI help in the description.

Still BLOCKED, unchanged from round 1 except where the re-scope fixed them: the
provenance gate and `interface_check.py` (`scripts/provenance/` absent),
`prek run --all-files` (same missing hook target), `uv run pytest` for the whole
lane (`scripts/check_package_contents.py` and `docs/rework/queue/RUN-R.3.md`
absent), and **BLOCKED: integration smoke** — no session or transport layer is
built in this lane, so the orchestrator runs it.

## R3.1 The three citation hits (`src/aioloxone/errors.py`)

The orchestrator's round-2 gate flagged lines 89, 157 and 176 for the evidence tag
`[O, old fork]` — a tag that names the project under rewrite, which no lane may
cite. All three sentences are behaviour my own specs carry, so each now cites the
spec section and, where the spec gives one, the Loxone page:

| Line (now) | Before | After |
|---|---|---|
| 87-90 `LoxoneTimeoutError` | "…as this error `[O, old fork]`" | "The Miniserver closes a silent socket after 5 minutes `[D v16 p. 32]`; the library's keepalive (30 s) and read watchdog (90 s) surface violations of that as this error `[P]` (``docs/spec/transport.md`` 6.1-6.3; the cadence and the window are tuning constants)." |
| 158-161 `LoxoneUserBlockedError` | "Close code 4003 `[D]`, `[O, old fork]`. Fatal: no retry `[O, old fork]` …" | "Close code 4003 `[D v16 p. 9]`: blocked after too many failed logins, and the socket closes right after it opens. Fatal: never retried `[P]` — retrying extends the lockout (``docs/spec/auth.md`` 8.1, ``docs/contract.md`` Errors)." |
| 178-180 `LoxoneUserDisabledError` | "Close code 4006 `[D]`, `[O, old fork]`. Fatal: no retry." | "Close code 4006 `[D v16 p. 35]`: the connecting user is disabled on the Miniserver. Fatal: never retried `[P]` (``docs/spec/auth.md`` 8.1, ``docs/contract.md`` Errors)." |

Where the evidence comes from, per row:

* The 5-minute idle-socket rule and the keepalive frame are `[D v16 p. 32, p. 20]`
  in `docs/spec/transport.md` §6.1; the 30 s cadence is §6.2 and the 90 s read
  window is §6.3, both explicitly tuning constants — a decision of this library,
  so `[P]` (`skill loxone-protocol` tag table: `[P]` = policy, not a hardware
  claim). Nothing here is an observation I am entitled to claim as `[O]`.
* Close 4003 meaning and the "closes right after it opens" wording are
  `docs/spec/auth.md` §8.1 `[D v16 p. 9]`, restated in §4.10's `close` rule.
* Close 4006 meaning is `docs/spec/auth.md` §8.1 `[D v16 p. 35 (4004-4008)]`.
* "Never retried" is policy in both places: §8.1 marks the meanings `[D]` and the
  policy column `[P]`, and `docs/contract.md` §Errors carries the two rows
  (`LoxoneUserBlockedError` / `LoxoneUserDisabledError`, fatal) plus the sentence
  "Fatal close codes 4003/4006 are never retried". `AGENTS.md` states it as a hard
  rule. So the fatal half is tagged `[P]` with the spec named, not `[D]` — the
  code meaning is Loxone's, the no-retry decision is ours.

Bracket spellings follow what this row already shipped and the gate accepted
(`[D v16 p. 16-17, p. 30]`, `[D, v16 p. 22]`): short brackets, the reference in
prose outside them.

## R3.2 Sweep for other forbidden naming in the row

`grep -rniE "fork|pyloxone|old project|previous implementation"` over the twelve row
paths (`contract.py`, `errors.py`, `redaction.py`, `__init__.py`, the three test
files, the three corpus `meta.json`, the two control fixtures) returns **no
matches**, in code, docstrings, comments, test names and JSON prose.

Evidence tags now in `errors.py` (all from the vocabulary in
`skill loxone-protocol`): `[D]`, `[D v16 p. 9]`, `[D v16 p. 32]`, `[D v16 p. 35]`,
`[D/O]`, `[O]` (the fabricated-salt and `Code 404` behaviours, which the specs
carry as `[O]` — `skill loxone-protocol` rule 5 and `docs/spec/protocol.md`),
`[X]` (lxcommunicator for 477, MIT, cited not transcribed), `[I]` (slots-exhausted
repair hint, LC-A.2-1), `[P]` (the two re-tagged policy sentences). No tag names a
project.

One prose mention of the same word survived in this report itself (§R2.8 quoted the
sentence I deleted from `tests/corpus/tables-text-alignment/meta.json`); it is now
paraphrased as "The earlier code returned {} for this table." No other file in the
row, and no commit message, names it. Commit messages and this report say "the
reference" or "the implementation under rewrite" — the read guard also treats an
unquoted name in a command as a reference touch, so the sweep was run with the
pattern in quotes.

## R3.3 Verification, round 3

Docstring text only: no signature, field, base, member or behaviour changed, so the
interface check has nothing new to drift on and `tests/test_errors.py` asserts the
names, bases, `close_code`/`code`/`reason` fields and the fatal-set membership, not
the prose.

```
uv run --no-sync ruff check <seven files>              All checks passed!
uv run --no-sync ruff format --check <seven files>     7 files already formatted
uv run --no-sync mypy <seven files>                    Success: no issues found in 7 source files
uv run --no-sync pytest tests/test_errors.py tests/test_contract.py tests/test_redaction.py -q
                                                       174 passed in 1.50s
grep -nE "\[O, old fork\]" src/aioloxone/errors.py     (no output; 3 hits at the round-2 tip)
```

Non-vacuity for this round is the grep line: the exact pattern the round-2 gate
named returns three hits before the change and none after. The provenance gate,
`interface_check.py` and `prek run --all-files` stay **BLOCKED** for the reason in
§6.6 — `scripts/provenance/` is not in a lane repository — so the citation scan is
the orchestrator's to re-run; nothing about a docstring can be asserted locally
beyond the pattern sweep above. Lane-wide `ruff check .` still reports 3689 errors
and lane-wide `mypy` still reports errors in the other rows' stubs (§R2.7):
unchanged by this commit, and not this row's to fix.

## R3.4 Commits and status, round 3

| Commit | Subject |
|---|---|
| `df95c63` | `errors: cite the spec sections for the fatal close codes` |
| (this commit) | `docs: record the round-3 citation fixes` |

The lane repository still holds the base commit `1a3cc87` (id in `.r3-removal`) as
its first commit, with this lane's work above it and nothing else; no other branch,
no push, no tag. Out-of-row paths are untouched: `git status --short` shows only
`src/aioloxone/errors.py` and this report (plus unignored `__pycache__`,
`.coverage`, `coverage.json`, which stay uncommitted).

The BLOCKED list is unchanged from round 2: the provenance gate and
`interface_check.py` (§6.6), `prek run --all-files` (same missing hook target),
lane-wide `uv run pytest` (`scripts/check_package_contents.py` absent), lane-wide
`check_coverage.py` on the whole tree, and **BLOCKED: integration smoke** — this
lane has no transport or session layer, so the orchestrator runs the smoke against
the imported branch and pastes the result back.
