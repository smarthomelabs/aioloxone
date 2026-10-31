# REVIEW-A.2: session contract and conformance-corpus format

- Branch reviewed: `wp/A.2-session-contract` (`259e8fe`, `166e047`,
  `71b08c4`, `0e49e18`), base `main` at `cb74891` (merge base).
- Reviewer: reviewer subagent, worktree `.wt/review-A.2`. Reviewed against
  the package `docs/rework/prompts/WP-A.2-session-contract.md`, not against
  the report. Skill `review` + `reference/checklist.md` followed.
- **Decision: merged.** Merge commit `607714c` (`--no-ff`) into `main`
  (`4d36f11`), performed in the orchestrator's worktree
  `~/github/aioloxone/.wt/main`, not the shared checkout.

## Findings

Ranked; none blocks the merge. Categories per skill `review`.

1. [SUGGESTION] `docs/rework/reports/WP-A.2.md:35` and commit `166e047`
   (body) claim the sample corpus's UUID wire order was "verified by decode
   roundtrip in the tests". No test decodes the sample frames (no `struct`
   or `bytes_le` use anywhere in `tests/`); `tests/test_corpus_schema.py:81-90`
   checks only the identifier byte, the payload length and `expected.jsonl`
   against itself. I verified the claim manually instead: the sample
   value-table frame decodes to `c0ffee00-…090a` + `23.5` and the
   text-table frame to `c0ffee01-…090a` / `deadbeef-…090c` + `"synthetic
   text"` under `uuid.UUID(bytes_le=…)` and the R4 §2.7 layout, exactly as
   `expected.jsonl` says — the data is right, the test claim is overstated.
   Fix: A.3 adds a decoder test over `tests/corpus/sample-minimal` (pinning
   uuid/value/text from the bytes); future report prose says "verified by
   hand-decode" unless a test exists.
2. [SUGGESTION] `src/aioloxone/testing/corpus.py:44-55` — the loader's
   `_EXPECTED_TYPES` duplicates the enum in `schema/corpus-v1.json`
   (`$defs/Expected.properties.type.enum`, `schema/corpus-v1.json:61`) by
   hand with no pinning test; A.3-A.5 will add event types and the two can
   drift. Fix: one test asserting
   `set(testing.corpus._EXPECTED_TYPES) == schema enum ∪ {"state"}` (or
   derive it from `contract.iter_expected_types()`).
3. [SUGGESTION] `src/aioloxone/contract.py:459-462` and
   `docs/decisions/A.2-session-contract.md:73-75` — async callbacks are
   allowed "by convention" but the Protocol types every `cb` as
   `Callable[[X], None]`; a coroutine callback is a mypy error for
   consumers. The ADR acknowledges this; A.6/A.7 must either widen the
   annotations or keep the convention documented. Not a v1 shape change.
4. [NIT] `src/aioloxone/contract.py:573` — `to_jsonable` converts `set`/
   `frozenset` to a list in arbitrary iteration order, so a set leaking into
   a contract payload serialises non-deterministically. Consider rejecting
   sets like `bytes` is rejected, or documenting the sort.
5. [NIT][PRE-EXISTING] `scripts/__pycache__/sync-agent-files.cpython-314.pyc`
   and `tests/meta/__pycache__/test_agent_files…pyc` are tracked on `main`
   (A.1 seed); in every fresh worktree the first test run rewrites them, so
   the first `prek run --all-files` reports "files were modified". Not a
   WP-A.2 defect (the agent correctly left them alone and reported it);
   fix is an A.16-style chore: untrack `__pycache__`.
6. [NIT][PRE-EXISTING] `AGENTS.md`'s repository map predates `schema/` and
   `tests/corpus/`, and `.agents/skills/aioloxone-lib/reference/api-contract.md:40`
   types the `subscribe_connection` callback as `ConnectionState` where
   contract v1 delivers `ConnectionChanged`. Agent-file regeneration belongs
   to a dedicated sync PR (the agent flagged both; not touched here).

## Deliverable check (package §Deliverables)

All present and in scope: `src/aioloxone/contract.py` (ConnectionState,
StateValue with aware-UTC guard, Snapshot, Command/VerifySpec,
CommandResult with the Code-200 docstring [O], the nine frozen events +
`SessionEvent` union, TokenData without a password field, SessionStats,
`MiniserverSession` Protocol incl. `subscribe_connection`/
`subscribe_structure_changed` per AGENTS.md, `to_jsonable`);
`src/aioloxone/errors.py` (exact tree, fixed 4003/4006/500, structured
fields, secret-safe `__str__`); package exports; `schema/contract-v1.json`
(2020-12, `additionalProperties:false` throughout);
`schema/corpus-v1.json` + `docs/corpus.md`;
`src/aioloxone/testing/corpus.py` (stdlib-only `load_corpus`, readable
`<entry>: <file>:<line>:` errors); `tests/corpus/sample-minimal/`
(synthetic, `evidence:"D"`, value-table + text-table + keepalive);
`tests/test_contract.py`, `test_errors.py`, `test_schema.py`,
`test_corpus_schema.py` (validates every dir under `tests/corpus/`);
`docs/contract.md` (lifecycle, five ordering guarantees, callback rule,
error→HA table, semver, open owner questions), the ADR, `CHANGELOG.md`
`## Unreleased`, `LIVE-CHECKS.md` LC-A.2-1.

Out-of-scope lines: only `pyproject.toml` (dev-group `jsonschema[format]` +
`types-jsonschema`, ruff per-file ignores with reasons), `uv.lock`, and the
`testing/__init__.py` docstring — all inside the package's own text ("or
`jsonschema` as a **dev** dependency only"). Runtime deps unchanged
(aiohttp + cryptography, D6 honoured). No framing/auth/structure/transport
implementation crept in. No owner capture or loxstudio fixture entered the
repo; `tests/fixtures/recorded/` untouched.

Deviations the report declares, checked against the package and accepted as
prompt-sanctioned: `snapshot() -> Snapshot | None` (the honest pre-tables
answer, documented in contract.md and the Protocol docstring),
`$id = https://example.invalid/…` until D3 names the org, schema validation
kept in the test suite rather than a built-in loader validator. The
open-owner-question list matches contract.md §Open questions and D19.

## What I re-ran

All from the review worktree root (README §4.6), on the branch tip:

| Command | Result |
|---|---|
| `uv sync --locked --all-extras` | ok |
| `uv run pytest -q` | 167 passed, TOTAL coverage 100 % |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 19 files already formatted |
| `uv run mypy` (strict) | Success, no issues in 19 source files |
| `uv run python scripts/check_coverage.py` | all 10 modules 100 % (> 95 %) |
| `uv run prek run --all-files` | 16 hooks passed, 0 failed (first run touched only the tracked A.1 `__pycache__` pyc, restored with `git checkout --`, finding 5) |

Non-vacuity proofs re-introduced myself and reverted:

1. Dropped `"kind"` from `schema/corpus-v1.json` `Frame.required` →
   `FAILED tests/test_corpus_schema.py::test_corpus_schema_rejects[Frame-doc2]`
   (1 failed, 58 passed) — matches the report's proof 2, including the
   `if`-clause `required:["kind"]` fix that makes the defect observable.
2. Replaced the naive-datetime guard body in `StateValue.__post_init__`
   with `pass` → `FAILED tests/test_contract.py::test_state_value_rejects_naive_datetime`
   (1 failed, 30 passed) — matches proof 1. (Proof 3, the `TokenData`
   `password` field, was not re-run; the exact-set tripwire test
   `test_token_data_field_set_is_exact` and the schema `additionalProperties:
   false` were verified by reading.)

After the merge I re-ran `pytest`, `mypy`, `ruff check`, `ruff format
--check` and `check_coverage.py` on `main` at `607714c`: all green
(167 passed, 100 % coverage).

## Secrets, trailers, evidence

- `git log main..HEAD --format=%B | grep -iE 'co-authored-by|assisted-by|signed-off-by'`
  printed nothing; also grepped for `generated with|claude|gpt|copilot` —
  nothing. Author/committer are the owner.
- Diff scanned for IPs, MACs, JWT shapes (`eyJ…`), ≥32-hex runs,
  password/token/secret literals, host paths and personal names: only
  placeholder material (`c0ffee…`, `deadbeef…`, `"jwt placeholder value"`,
  `token="t"`), the documented `{hash}` placeholder convention and prose.
  `TokenData.__repr__` shows `***`; `LoxoneError.__str__` renders only
  message + numeric context + reason (note: the *message* is caller-supplied,
  so A.4-A.7 must keep messages secret-free per contract.md — the docstring
  says so).
- gitleaks hook passed in prek.
- Evidence tags checked against skill `loxone-protocol`: event/binary
  identifiers 0-7 and table layouts [D] match `reference/framing-and-codes.md`;
  close codes 4003/4006 fatal, 4008/901 policy, 477 [X] → **LC-A.2-1**
  (well-formed, read-only, owned by A.4, result "open"); `Code 200`+`"0"`
  [O]; keepalive 30 s / watchdog 90 s / idle 5 min and the secured-command
  30 s queue expiry match `reference/transport-and-auth.md` [D/O]; the
  fabricated-salt discriminator [O] matches; `confirmed` and
  StructureChanged-ordering are honestly tagged [policy] with no implied
  live check; weather `timestamp_raw` stays raw citing verification debt 4.
  No untagged protocol claim found.

## Notes for the owner (unchanged from the report)

The wave-2 gate stands: A.3 and A.8 start after the owner reviews
`docs/contract.md` (open questions 1-3: `secured_details`, D7 token
permission, absence of `send_raw`) and `docs/corpus.md` (D19 loxstudio
conversion). Findings 1 and 2 above are worth folding into A.3's test list.
