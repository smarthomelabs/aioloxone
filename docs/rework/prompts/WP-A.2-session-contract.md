# WP-A.2: Session contract and conformance-corpus format

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.2-session-contract` off `main` |
| Depends on | WP-A.1 (merged) |
| Runs in parallel with | WP-B.1 (other repository) |
| Size | M (≈ 1.5 days) |
| Owner | **Review gate:** the owner reviews `docs/contract.md` before WP-A.3 and WP-A.8 start. No decision needed to run the WP. |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.2 -b wp/A.2-session-contract main
cd ~/github/wt/aioloxone-A.2
```

Read first: `AGENTS.md`, `.agents/skills/aioloxone-lib/SKILL.md`,
`.agents/skills/loxone-protocol/SKILL.md`, then

- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/03c-rebuttal-and-verdict.md` §4 ("Hybrid H1"): the contract shape and the language-neutral corpus
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/02-ha-best-practices.md` §2.1, §2.2 (push API, exception hierarchy, reconnection owned by the library), §7 "Library"
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/01-current-state-audit.md` §2.5 (today's API surface and its weaknesses), §6.1
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/04-loxone-protocol-and-features.md` §2.7, §2.8 (event kinds; "Code 200 proves nothing")
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/00-rework-proposal.md` §1 item 1 ("define the session contract first"), §3 design rules 3–5

## Goal

1. One written, typed contract between the protocol library and every
   consumer (the HA integration first; a future Go daemon or loxone-mcp
   later): what a session offers, what it emits, how commands report
   success, and which errors exist.
2. A JSON-schema mirror of the contract's data shapes, so another language
   can implement it.
3. A language-neutral **conformance corpus format** (recorded frames,
   expected decoded events, command encodings) and a loader stub, so A.3,
   A.4 and A.5 put their fixtures in one shape that loxstudio's Go code can
   also run.

## Inputs

### Port from (fork at `d266d8e`)

The contract replaces today's surface; read it to cover every use:

- `custom_components/loxone/pyloxone_api/connection.py`: `LoxoneConnection.run`
  (`:1016`, `on_state(bool)` and `callback(dict)`), `open` (`:1726`),
  `close` (`:1984`), `send_websocket_command` (`:2058`),
  `send_secured_websocket_command` (`:2086`), `messages_received`/`messages_sent`
  (`:2049-2056`), `get_token_dict` (`:572`), `kill_token` (`:936`).
- `custom_components/loxone/pyloxone_api/exceptions.py` (whole file, 93 lines):
  the old exception tree.
- `custom_components/loxone/coordinator.py`: what the integration consumes
  (`_on_token_changed` `:135`, `set_connected_state` `:250`,
  `handle_message` `:271`).
- `custom_components/loxone/diagnostics.py:69-91` (reads a private counter;
  the contract must expose connection statistics publicly instead).

### Research

R3c §4 lists the three operations: `snapshot()` with typed controls plus
`{uuid: value, ts, confirmed}`; an event stream (`state`,
`structure_changed`, `auth_required`, `connection`); `command(uuid, action,
args, verify)`. R2 §2.1 lists `subscribe(uuid, cb) -> unsubscribe`,
`subscribe_connection`, `subscribe_structure_changed`.

### Existing corpus to align with (read-only)

- `~/github/loxstudio/fixtures/README.md` and `fixtures/frames/`
  (`initial-value-table.bin`, `single-value-update.bin`,
  `weather-1entry.bin`, `enable-reply.json`, `structure-sanitized.json`):
  loxstudio's Go codec fixtures, captured on fw 17.0.3.31.
- `~/github/loxstudio/core/lox/ws`, `core/redact`: how Go decodes and redacts.

Do **not** copy those files: they come from the owner's house and the
loxstudio repository is private. Design the format so they could be
converted later (record that as an owner question in the report).

### Code from earlier WPs

A.1: the empty package, `src/aioloxone/__init__.py`, `docs/contract.md`.

## Deliverables

- `src/aioloxone/contract.py` (typed, no I/O imports):
  - `class ConnectionState(StrEnum)`: `CONNECTING`, `CONNECTED`,
    `RECONNECTING`, `AUTH_REQUIRED`, `CLOSED`.
  - `@dataclass(frozen=True, slots=True) class StateValue`: `value: float |
    str`, `ts: datetime` (aware, UTC), `confirmed: bool` (True only after
    the Miniserver reported it; never set from a command).
  - `Snapshot`: `structure` (the A.8 `Structure`, typed as a forward
    reference/Protocol so A.8 can fill it), `states: Mapping[str, StateValue]`.
  - `Command`: `uuid: str`, `action: str` (the Loxone command word or
    value, e.g. `"on"`, `"changeTo/0"`), `verify: VerifySpec | None`
    (`state_uuid`, `predicate` description, `timeout`).
  - `CommandResult`: `code: int`, `value: str | None`, `verified: bool |
    None` (None = not requested or no state to read back). Docstring: "A
    `Code 200` reply never proves a write worked [O] (R4 §2.8)."
  - Events (frozen dataclasses, one union type `SessionEvent`):
    `ConnectionChanged(state, reason, close_code)`,
    `StructureChanged(last_modified)`, `AuthRequired(reason)`,
    `TokenChanged(token: TokenData)` (opaque, persistable mapping without the
    password), `TextStateEvent`, `DaytimerEvent`, `WeatherEvent`,
    `SlotsExhausted(code)`, `OutOfService()`.
  - `class MiniserverSession(Protocol)`: `async connect()`,
    `async close()`, `state: ConnectionState`, `structure`,
    `snapshot() -> Snapshot`, `subscribe(uuid, cb) -> Callable[[], None]`,
    `subscribe_events(cb) -> Callable[[], None]`,
    `async command(cmd) -> CommandResult`,
    `async secured_command(cmd, code: str) -> CommandResult`,
    `async secured_details(uuid) -> Mapping[str, Any]`,
    `stats: SessionStats` (messages/bytes in and out, reconnects, last
    keepalive, refresh failures).
  - Callback rule in the docstring: callbacks are plain callables run in
    the event loop, must not block, and exceptions in a callback are logged
    and never kill the session.
- `src/aioloxone/errors.py`: `LoxoneError` → `LoxoneConnectionError`
  (`LoxoneTimeoutError`, `LoxoneOutOfServiceError`,
  `LoxoneSlotsExhaustedError` for 4008/901), `LoxoneAuthError`
  (`LoxoneInvalidCredentialsError`, `LoxoneTokenError`,
  `LoxoneUserBlockedError` 4003, `LoxoneUserDisabledError` 4006),
  `LoxoneCommandError` (`LoxoneCommandRejected` with `code`,
  `LoxoneSecuredCodeError` for `Code 500` on `ios`,
  `LoxoneLockedError` with `reason`), `LoxoneUnsupportedError`. Each
  carries structured fields, never secrets; `__str__` is safe to log.
- `src/aioloxone/__init__.py`: export the contract names and errors.
- `schema/contract-v1.json` (JSON Schema 2020-12): `StateValue`,
  `CommandResult`, every event, `TokenData` (fields, no password),
  `SessionStats`.
- `schema/corpus-v1.json` and the corpus layout, documented in
  `docs/corpus.md`:
  ```
  tests/corpus/<name>/
    meta.json          {schema: 1, source: "synthetic" | "recorded", firmware, date,
                        generation, redaction: {tool, version}, evidence: "D"|"O", notes}
    structure.json     optional, anonymised LoxAPP3 subset
    frames.jsonl       {t: seconds offset, dir: "in"|"out", kind: "text"|"binary",
                        header_b64?: ..., payload_b64? | text?}
    expected.jsonl     decoded events in contract shape ({type: "state", uuid, value} …)
    commands.jsonl     {call: {...Command...}, wire: "jdev/sps/io/…"} (encryption off)
  ```
- `src/aioloxone/testing/corpus.py`: `load_corpus(path) -> Corpus`
  (typed dataclasses, validation against the schema with a tiny built-in
  validator or `jsonschema` as a **dev** dependency only), iteration helpers.
  A.5 builds replay on it.
- `tests/corpus/sample-minimal/`: a synthetic entry (one value-table frame,
  one text-table frame, one keepalive) hand-built from the R4 §2.7 layouts;
  mark `evidence: "D"`.
- `tests/test_corpus_schema.py`: validates **every** directory under
  `tests/corpus/` against `schema/corpus-v1.json` and `load_corpus` (A.15's
  owner step runs this file before committing a recorded corpus).
- `docs/contract.md`: the contract in prose (lifecycle diagram, event
  ordering guarantees: initial `ConnectionChanged(CONNECTED)` only after
  `enablebinstatusupdate` and the initial tables; state callbacks for a
  uuid are ordered; `StructureChanged` comes before states of new controls),
  error mapping table for consumers (which HA exception each error becomes,
  as guidance), versioning (`CONTRACT_VERSION = 1`, semver rules).
- `docs/decisions/A.2-session-contract.md` (ADR: why a Protocol plus JSON
  schema, H1).

## Semantics and evidence

| Rule | Tag | Source | Where | Live check |
|---|---|---|---|---|
| A reply `Code 200` with value `"0"` comes for unknown commands too, so success needs read-back | O | R4 §2.8, `~/github/loxone-mac/docs/pyloxone/live/README.md` §2 | `CommandResult.verified` docstring | – (settled) |
| State is unknown until the Miniserver confirms it | policy | proposal §3 rule 3 | `StateValue.confirmed` | – |
| Event kinds: text 0, file 1, value 2, text table 3, daytimer 4, out-of-service 5, keepalive 6, weather 7 | D | R4 §2.7 | contract events | – |
| Close codes 4003–4008 and 901 map to the listed errors | D | R4 §2.8 | `errors.py` | – |
| 477 = invalid token | X | R4 §2.8 (lxcommunicator) | `LoxoneTokenError` docstring | LC-A.2-1 (does a fw 17 Miniserver ever send 477? read-only: watch logs across a token expiry) |

## Tests

- `tests/test_contract.py`: a minimal in-memory dummy class satisfies
  `MiniserverSession` (checked by mypy with an assignment to the Protocol
  type and at runtime by `isinstance` only if you mark it
  `@runtime_checkable`); every event and result dataclass is frozen and
  hashable; `StateValue` rejects naive datetimes.
- `tests/test_schema.py`: each dataclass instance serialised with a helper
  `to_jsonable()` validates against `schema/contract-v1.json`; the sample
  corpus validates against `schema/corpus-v1.json`; an invalid corpus entry
  (missing `meta.json`, wrong `dir`) is rejected with a readable error.
- `tests/test_errors.py`: hierarchy (`issubclass` table), `str()` contains
  no field named token/password/hash.
- **Non-vacuity proof:** make `StateValue` accept naive datetimes, drop
  `kind` from the corpus schema's required list, add a `password` field to
  `TokenData`; each must make a test fail. Record in the commit bodies.

## Documentation

- `docs/contract.md`, `docs/corpus.md`, the ADR.
- `CHANGELOG.md` `## Unreleased`: "Added the session contract …".
- `LIVE-CHECKS.md`: LC-A.2-1.

## Out of scope

Implementations of anything (framing A.3, auth A.4, transport A.6), the
structure model's fields (A.8 fills `Structure`), recording tools (A.15),
converting loxstudio fixtures.

## Rules

- No I/O imports in `contract.py` and `errors.py`.
- Do not push, tag, publish, open PRs or issues. Do not contact the live
  Miniserver or Home Assistant; no `mcp__loxone__*` tools.
- Never copy the owner's captures or loxstudio fixtures into the repo.
- Conventional commits (`feat(contract): …`, `docs: …`), ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.

## Verification

```
cd ~/github/wt/aioloxone-A.2
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
```

## Report

README §4.8, plus: the full public names of the contract (one list), the
open design questions for the owner's review (e.g. whether `secured_details`
belongs in the contract, permission of tokens), and how loxstudio's fixtures
would map onto the corpus format (fields that do not fit).
