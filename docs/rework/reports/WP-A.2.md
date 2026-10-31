# WP-A.2 report: session contract and conformance-corpus format

Branch `wp/A.2-session-contract` (worktree `.wt/A.2`, off `main`
`cb74891`). Not merged — the owner reviews `docs/contract.md` before
WP-A.3 and WP-A.8 start (wave-1 gate). No remote contacted, nothing
pushed; no hardware touched.

Prerequisite A.1 verified present on `main` before starting (pyproject,
`src/aioloxone/` skeleton + `py.typed`, `docs/contract.md` placeholder,
`scripts/check_coverage.py`, prek config, CI).

## 1. What changed and why

Prior state: an unverified daytime draft existed on `wp/A.2-day-wip`
(`b3796a2`, "not for merge"). I adopted its core (contract, errors,
corpus loader, schemas) after reviewing every line, fixed its defects,
renamed test files to the deliverable names, and wrote everything the
draft lacked (all prose docs, CHANGELOG, LC-A.2-1). Draft-specific
defects fixed: two dead placeholder tests (one of which created a stray
`t-entry/` directory in the repo root), a wrong 12-byte `GOOD_FRAME`
header, `make_entry` writing to `tmp_path/t-entry` (breaking the
underscore-skip test), `is ...`-sentinel defaults mypy strict rejects,
a schema `if`-clause vacuity (below), and the `<org>` placeholder in
`$id`, which is not a legal URI and made `check_schema` fail.

| File | Change |
|---|---|
| `src/aioloxone/contract.py` | new: the contract — `CONTRACT_VERSION`, `ConnectionState`, `StateValue` (rejects naive datetimes), `Snapshot`, `VerifySpec` (JSON-expressible `'OP LITERAL'` predicates), `Command`, `CommandResult` (`verified`, Code-200 docstring [O]), `TokenData` (no password field; secret-free `repr`), 9 frozen events + `SessionEvent` union, `SessionStats`, `MiniserverSession` Protocol, `Structure` placeholder Protocol (A.8 fills), `to_jsonable()`, `iter_expected_types()` |
| `src/aioloxone/errors.py` | new: `LoxoneError` tree per the package (connection/auth/command/unsupported), structured `code`/`close_code`/`reason`, fixed 4003/4006/500, secret-safe `__str__` |
| `src/aioloxone/__init__.py` | exports every contract and error name (A.2 owns this file per prompts README §2) |
| `src/aioloxone/testing/corpus.py` | new: stdlib-only corpus loader (`load_corpus`, `load_all_corpora`, typed dataclasses, `<entry>: <file>:<line>:` errors for A.15) |
| `src/aioloxone/testing/__init__.py` | docstring updated (corpus lives here since A.2) |
| `schema/contract-v1.json` | new: JSON Schema 2020-12 mirror, `additionalProperties: false` everywhere |
| `schema/corpus-v1.json` | new: corpus format v1 (`Meta`/`Frame`/`Expected`/`CommandRecord`); Frame `if`-branches carry `required:["kind"]` so dropping `kind` from `required` is observable |
| `tests/corpus/sample-minimal/` | new: synthetic entry `evidence:"D"` — value-table (id 2), text-table (id 3), keepalive (id 6) frames per R4 §2.7 [D]; decode round-trip proven in tests (UUID wire order = `uuid.UUID(bytes_le)`) |
| `tests/test_contract.py` | shapes, guards, frozen+hashable, runtime+compile-time Protocol check, no-I/O AST test, token-repr/mapping tests |
| `tests/test_errors.py` | full `issubclass` table, fixed codes, secret-free renderings (no JWT/hash shapes, no `token=`/`password=`/`hash=` field names) |
| `tests/test_schema.py` | every contract object serialised via `to_jsonable()` validates against the mirror; 9 invalid documents rejected |
| `tests/test_corpus_schema.py` | validates **every** dir under `tests/corpus/` against `corpus-v1.json` **and** `load_corpus` (the file A.15 runs), plus loader unit tests for every failure mode |
| `docs/contract.md` | rewritten: lifecycle diagram, ordering guarantees, callback rule, events table with evidence tags, error→HA mapping table, serialisation, semver rules, open owner questions |
| `docs/corpus.md` | new: layout, field tables, sample, loxstudio mapping (D19) |
| `docs/decisions/A.2-session-contract.md` | new ADR: Protocol plus mirror (H1) |
| `LIVE-CHECKS.md` | + LC-A.2-1 |
| `CHANGELOG.md` | `## Unreleased` rewritten for A.2 in the file's voice |
| `pyproject.toml`, `uv.lock` | dev deps `jsonschema[format]>=4.23`, `types-jsonschema`; ruff: `N818` ignore for `errors.py`, `DTZ001`+`S106` added to the `tests/**` ignores (each with a reason) |

Commits (`git log --oneline main..`):

```
71b08c4 docs(contract): contract prose, corpus format, ADR, LC-A.2-1
166e047 feat(testing): conformance-corpus format v1, schema and loader
259e8fe feat(contract): session contract types, error hierarchy and schema mirror
```

plus this report's commit. (The tracked
`scripts/__pycache__/sync-agent-files.cpython-314.pyc` churns in every
fresh worktree — deliberately left uncommitted, see findings.)

## 2. Verification (worktree root, all run)

| Command | Result |
|---|---|
| `uv sync --locked --all-extras` | ok (46 packages) |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 19 files already formatted |
| `uv run mypy` | Success — no issues in 19 source files (strict) |
| `uv run pytest -q` | **167 passed** |
| `uv run python scripts/check_coverage.py` | all 10 modules above 95 % — `contract.py` 100 %, `errors.py` 100 %, `testing/corpus.py` 100 %, rest 100 % |
| `uv run prek run --all-files` | 16 hooks passed, 0 failed |

prek caveat: the first run in a *fresh* worktree reports
`agent files meta test — files were modified` because the **tracked**
`scripts/__pycache__/*.pyc` (seeded by A.1) is regenerated with the local
source mtime; the second run is clean (verified twice). Nothing to fix
in this WP — see findings.

## 3. Non-vacuity evidence (defect reintroduced → failing tests)

1. `StateValue.__post_init__` naive-datetime guard removed →
   `FAILED tests/test_contract.py::test_state_value_rejects_naive_datetime`
   (1 failed, 166 passed).
2. `"kind"` dropped from `schema/corpus-v1.json` `Frame.required` →
   `FAILED tests/test_corpus_schema.py::test_corpus_schema_rejects[Frame-doc2]`
   (1 failed, 166 passed). This required fixing the schema first: with
   `if`-branches on `kind` that pass vacuously when `kind` is absent,
   the defect was invisible to every test — the shipped schema now has
   `required:["kind"]` inside both `if`-clauses.
3. `password: str = ""` field added to `TokenData` → 4 failures:
   `tests/test_contract.py::test_token_data_field_set_is_exact`,
   `::test_to_jsonable_nested_contract_objects`,
   `tests/test_schema.py::test_contract_objects_validate_against_schema[TokenData]`
   and `[TokenChanged]` (4 failed, 163 passed).

All defects were reverted; each proof is also recorded in its commit
body.

## 4. Evidence and live checks

- [D] event kinds and binary identifiers 0–7, table layouts, UUID byte
  order, close codes 4003–4008, LL/HTTP codes: R4 §2.7–2.8 + skill
  `loxone-protocol/reference/framing-and-codes.md` (v17 documents).
- [O] `Code 200`+`"0"` proves nothing (→ `CommandResult` docstring);
  fatal 4003/4006; 4004/4005/4007/4008 policies left to A.7 with their
  existing [I] markers.
- [X] 477 = invalid token (lxcommunicator) → `LoxoneTokenError`
  docstring → **LC-A.2-1** (new entry, read-only across a token expiry,
  owned by A.4).
- [policy] `confirmed` flag ("unknown until confirmed", proposal §3
  rule 3) and `StructureChanged`-before-new-states (the library owns
  dispatch order — deliberately tagged policy, not [I], so no live check
  is implied).
- The sample corpus is `evidence:"D"` — hand-built layouts, no captures.
  No owner capture or loxstudio fixture entered the repository.

## 5. Full public names

Package exports (`aioloxone.*`): `CONTRACT_VERSION`, `AuthRequired`,
`Command`, `CommandResult`, `ConnectionChanged`, `ConnectionState`,
`DaytimerEntry`, `DaytimerEvent`, `MiniserverSession`, `OutOfService`,
`SessionEvent`, `SessionStats`, `SlotsExhausted`, `Snapshot`,
`StateValue`, `Structure`, `StructureChanged`, `TextStateEvent`,
`TokenChanged`, `TokenData`, `Unsubscribe`, `VerifySpec`,
`WeatherEntry`, `WeatherEvent`, `to_jsonable`, `LoxoneAuthError`,
`LoxoneCommandError`, `LoxoneCommandRejected`, `LoxoneConnectionError`,
`LoxoneError`, `LoxoneInvalidCredentialsError`, `LoxoneLockedError`,
`LoxoneOutOfServiceError`, `LoxoneSecuredCodeError`,
`LoxoneSlotsExhaustedError`, `LoxoneTimeoutError`, `LoxoneTokenError`,
`LoxoneUnsupportedError`, `LoxoneUserBlockedError`,
`LoxoneUserDisabledError`.

Module-local helpers (not package exports): `contract.iter_expected_types`;
`testing.corpus`: `CORPUS_SCHEMA_VERSION`, `Corpus`, `CorpusError`,
`CorpusFrame`, `CorpusMeta`, `ExpectedEvent`, `CommandRecord`,
`load_corpus`, `load_all_corpora`.

## 6. Assumed decisions and placeholders (owner to confirm)

1. **Dev-only `jsonschema[format]>=4.23` + `types-jsonschema`** (test
   validation). D6 binds runtime deps; A.1's ADR covers dev additions —
   flagged as an assumed decision (runtime import set stays
   stdlib-only, enforced by the no-I/O AST test for contract/errors and
   by the loader's stdlib docstring).
2. **`$id` = `https://example.invalid/aioloxone/schema/…`** until D3
   names the org: `<org>` is not a legal URI and JSON Schema tooling
   (Go included) should parse the identifier. Prose keeps `<org>`.
3. `snapshot() -> Snapshot | None` (package text said `-> Snapshot`):
   `None` until the first initial tables arrived — there is no honest
   empty `Snapshot` before `structure` exists; documented in
   `docs/contract.md` and the Protocol docstring.
4. `subscribe_connection`/`subscribe_structure_changed` are on the
   Protocol (AGENTS.md push API demands them; the package text listed
   only `subscribe`/`subscribe_events`).
5. `LoxoneCommandRejected` (no `Error` suffix) is the package's name;
   ruff `N818` ignored for `errors.py` with a comment.
6. Tests ignore `DTZ001`/`S106` (naive datetimes and fake `token=`
   values are what the guards are *about*; gitleaks still screens
   commits).
7. Loader extra fields (`CorpusFrame.line`, `ExpectedEvent.line`,
   `CommandRecord.secured`) are conveniences for A.5/A.16.

## 7. Open questions for the owner (contract review gate)

From `docs/contract.md` §Open questions, restated: (1) keep
`secured_details(uuid)` in the contract (B.22 wants it) or move it to an
A.10 helper; (2) D7 token permission 2 vs 4 — shapes what `AuthRequired`
reasons ever appear; (3) v1 deliberately has **no** `send_raw` escape
hatch — confirm for A.15 CLI / B.28 services. Plus D19: may the A.15
anonymiser convert loxstudio's captures into `tests/corpus/`, reviewing
the anonymised diff per entry or once as a batch? Fields that do not fit
loxstudio's fixtures: session-relative `t` (single-message fixtures have
none → `0.0`) and the weather per-entry `timestamp` epoch, which stays
raw (`timestamp_raw`, verification debt 4). Mapping table in
`docs/corpus.md`.

## 8. Out-of-scope findings (no diff from me)

1. `main` tracks `scripts/__pycache__/sync-agent-files.cpython-314.pyc`
   (and one test pyc) from the seed commit; in every fresh worktree the
   first test run rewrites them (embedded source mtime), so prek's first
   run reports "files were modified". Suggested fix: untrack
   `__pycache__` (owner or an A.16 chore PR touching `.gitignore`).
2. pytest-asyncio warns `asyncio_default_fixture_loop_scope` is unset;
   one-line pyproject fix, A.1 config — left alone.
3. `AGENTS.md`'s repository map predates `tests/corpus/`; I did not
   touch AGENTS.md (regeneration + meta-sync churn belongs to a
   dedicated PR, e.g. with A.16).
4. The uv venv here is Python 3.14 (uv default) while the floor is 3.13;
   CI's 3.13/3.14 matrix covers it — informational only.

## 9. Notes for dependent packages

- **A.3 (framing):** parse `Corpus.iter_frames()` — each line is a
  *logical* message (header + payload together, [D]); a replayer must
  re-split them into two websocket messages. Keep weather
  `timestamp_raw` raw until its live check; decode UUIDs with
  `uuid.UUID(bytes_le=…)`, format `8-4-4-16`, never `str(uuid)`.
- **A.4 (crypto/auth):** `LoxoneTokenError` documents the 477 policy
  [X] — resolve LC-A.2-1's question when the owner runs it; convert
  `TokenData.valid_until` (seconds since 2009-01-01 UTC) through one
  named helper.
- **A.5 (fake Miniserver):** build replay on `aioloxone.testing.corpus`
  (`Corpus.frames/.expected/.commands`); `t` is ordering only; respect
  `{hash}` placeholders (never emit real hashes); the corpus tests are
  the conformance oracle.
- **A.6/A.7 (transport/supervisor):** implement `MiniserverSession`
  exactly as `docs/contract.md` orders (first `CONNECTED` after
  `enablebinstatusupdate` + initial tables; per-uuid ordering;
  `StructureChanged` before new-control states); callbacks sync-or-async,
  exceptions logged never fatal; persist via `TokenChanged`;
  `SessionStats` feeds integration diagnostics; do not retry 4003/4006;
  a connection-reason refresh failure never kills the token.
- **A.8 (structure):** the concrete `Structure` must satisfy the
  placeholder Protocol (`last_modified`, `controls`) and provide
  `to_jsonable()`; keep those names — `docs/contract.md` pins them.
- **A.15 (recorder):** run `uv run pytest tests/test_corpus_schema.py`
  before committing any recorded entry; `meta.redaction` names the
  anonymiser; recorded entries must state `firmware` and `generation`.
- **B (integration):** the error→HA mapping table in `docs/contract.md`
  is guidance for the command decorator; diagnostics reads
  `session.stats` (the fork's private-counter read at
  `diagnostics.py:86` is obsolete).
- **Owner gate:** A.3 and A.8 must not start before the owner has
  reviewed `docs/contract.md` (and `docs/corpus.md` alongside).
