# ADR A.2: session contract as Python Protocol plus JSON Schema mirror

- Status: accepted — recorded by WP-A.2 on 2026-10-31, pending the owner's
  contract review (the review gate before A.3 and A.8).
- Affects: `src/aioloxone/contract.py`, `src/aioloxone/errors.py`,
  `schema/contract-v1.json`, `schema/corpus-v1.json`,
  `src/aioloxone/testing/corpus.py`, `docs/contract.md`, `docs/corpus.md`.

## Context

The rework follows hybrid plan H1 (R3c §4): the session contract between
the protocol library and its consumers is defined **first**, so the
integration depends only on the contract and a future Go daemon can
implement the same contract over a websocket without a second runtime
decision. Consumers today: the Home Assistant integration. Planned: a Go
daemon (`loxwired`), loxone-mcp, the CLI, `loxone2mqtt`.

Three shapes were on the table:

1. **Python-only** (dataclasses, no schema): cheapest, but the Go kill
   gate would re-derive the protocol from Python source, and "the
   semantics converge" (R3c) would rely on translation goodwill.
2. **Schema-first** (JSON Schema as the source, Python generated):
   language-neutral, but the integration needs Pythonic typing (frozen
   dataclasses, `Protocol`, mypy strict per AGENTS.md rule 6), and
   behaviour like "reject naive datetimes" or the `Code 200` rule has no
   schema representation.
3. **Protocol plus mirror** (H1's choice): hand-written Python is the
   behaviour, a hand-maintained JSON Schema mirror is the cross-language
   contract, and a test keeps the two from drifting.

## Decision

1. The contract lives in `src/aioloxone/contract.py` and
   `src/aioloxone/errors.py`: a `MiniserverSession` Protocol, frozen
   `slots=True, kw_only=True` dataclasses for every payload, and the
   `LoxoneError` hierarchy. Both modules are I/O-free; implementations
   arrive in A.3–A.7.
2. `schema/contract-v1.json` mirrors every **data shape** (not behaviour)
   under JSON Schema 2020-12 with `additionalProperties: false`, so a
   renamed or added field fails loudly on both sides. `tests/test_schema.py`
   validates a serialised instance of every contract object against the
   mirror — that test is the anti-drift mechanism.
3. `to_jsonable()` is the single serialiser: events carry their `"type"`
   tag, datetimes are ISO 8601 UTC, anything outside the contract raises
   `TypeError` instead of leaking objects into a JSON boundary.
4. Commands verify declaratively: `VerifySpec` is `'OP LITERAL'` plus a
   state uuid and a timeout, not a Python callable, so a command with its
   verification survives the JSON boundary and a Go implementation can
   honour the same command verbatim.
5. The conformance corpus (R3c §4 item 3) is format `corpus-v1`
   (`schema/corpus-v1.json`, `docs/corpus.md`): frames + expected decoded
   events + command wire forms per scenario. The loader
   (`aioloxone.testing.corpus`) is stdlib-only and ships in the library —
   the integration's fake-Miniserver tests (A.5, B.x) and the A.15
   recorder use the same code. Authoritative schema validation is a
   dev-time concern: `jsonschema[format]` + `types-jsonschema` are **dev**
   dependencies (owner: dev deps ride on A.1's dependency-set ADR; D6
   binds runtime deps only).
6. `CONTRACT_VERSION = 1`; versioning and the semver rules are in
   `docs/contract.md`.

## Consequences

- A Go daemon needs no Python: it reads the two JSON Schemas, the corpus
  fixtures and `docs/contract.md`, and CI runs the same corpus.
- Every contract change is two edits plus a test: Python, mirror,
  `tests/test_schema.py` sample. This is deliberate friction — the
  contract is the stability boundary, and API churn here is a MAJOR.
- The mirror is hand-maintained and can drift; the schema-mirror test
  catches drifted *shapes*, not drifted *prose*. `docs/contract.md`
  ordering guarantees are proven by A.5–A.7 tests, not by this WP.
- Callback signatures are typed for sync callbacks; async callbacks are
  allowed by convention (the library awaits coroutine functions) and are
  exercised by A.6/A.7.
- `Structure` is a placeholder Protocol until A.8 ships the real typed
  model; A.8 must keep `last_modified` and `controls` and add a
  `to_jsonable()`.
- Nothing in the corpus format is copyable from the owner's private
  captures by an agent; only the A.15 anonymiser (or the owner, per D19)
  brings recorded entries in.

## Links

- `docs/contract.md`, `docs/corpus.md`
- R3c §4 ("Hybrid H1"), R2 §2.1/§2.2/§7, R1 §2.5/§6.1, R4 §2.7/§2.8,
  proposal §1 item 1 and §3 rules 3–5
- fork surface replaced: `connection.py:1016/1726/1984/2049-2086`,
  `exceptions.py`, `coordinator.py:135/250/271`, `diagnostics.py:69-91`
  (fork `d266d8e`)
- `.agents/skills/aioloxone-lib/reference/api-contract.md` (the
  construction/lifecycle details A.6 implements)
