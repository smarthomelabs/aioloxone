# REVIEW-A.3 — wp/A.3-framing-and-tables

Branch `wp/A.3-framing-and-tables` (tip `db45b06`, six commits `a779368`…
`db45b06`, cut from `main` at `0503fb6`) reviewed in worktree
`.wt/review-A.3` against the package
`docs/rework/prompts/WP-A.3-framing-and-tables.md`, not the report.

**Decision: MERGED.** `git merge --no-ff` on `main` → merge commit
**`6cd5679`**. One append-only conflict in `LIVE-CHECKS.md` (main-side
F#21/F#28/LC-A.8-* vs branch-side LC-A.3-1/-2/-3 inserted at the same
anchor) resolved by keeping both sides; `CHANGELOG.md` and
`docs/contract.md` auto-merged.

## Findings

1. [NIT] `docs/protocol/framing.md:121-123`,
   `src/aioloxone/protocol/tables.py:218-220` and
   `docs/rework/reports/WP-A.3.md` §3 state that "R4 §2.7's prose groups
   `windSpeed` with the integers (→ 60-byte entries)". The R4 §2.7 text
   in `~/github/PyLoxone/docs/rework/research/04-…md` (lines 203-204)
   and the skill reference
   `.agents/skills/loxone-protocol/reference/framing-and-codes.md:22-26`
   both place `windSpeed` in the float64 group — i.e. the local research
   sources *agree* with 68 bytes; the "miscount" citation is stale
   (an intermediate-draft artifact, like the big-endian reading the
   report itself flags for the fixture). The decoder is right —
   independently re-verified against loxone/lxcommunicator
   `modules/BinaryEvent.js` (`readWeatherEvents`: "1 entry = 68 Bytes",
   `windSpeed float64`; `readTextEvents` skips exactly
   `4 - textLength % 4` when unaligned = `ceil4` stride; `getUUID` is
   `bytes_le` + `8-4-4-16`; `readWeatherEvents` `lastUpdate` epoch is
   2009; `identifyHeader` reads `estimated` from byte 2 bit 0,
   corroborating bit 0 beyond the v16 PDF). Fix (follow-up, cosmetic):
   reword the three places to cite lxcommunicator [X] + v16.0 p.23 [D]
   as the agreement and drop the R4-miscount claim.
2. [NIT][PRE-EXISTING] AGENTS.md rule 4 says "no … logging" in
   `protocol/`, while `framing.py` and `tables.py` use
   `logging.getLogger(__name__)` — the WP-A.3 package explicitly permits
   it ("logging through `logging.getLogger(__name__)` only") and its
   deliverable mandates the header-replacement warning; the module
   docstrings disclose the reading. Worth one clarifying clause in
   AGENTS.md rule 4 by the owner; not a violation of the package.
3. [NIT] Commit subjects use the AGENTS.md form (`protocol: …`,
   `corpus: …`) while the package rules cited the Conventional form
   (`feat(protocol): …`) that A.8 used. AGENTS.md is canonical and its
   own example is `protocol: parse weather table`, so the branch is
   compliant; noted only because the style now differs between merged
   waves — the orchestrator may want one form per wave.

No CRITICAL or PROBLEM findings. Secrets scan clean (gitleaks passed;
frames use `c0ffee…`/`deadbeef…` uuids and `key-placeholder`,
`salt-placeholder`, `jwt-placeholder-value`); `git log main..HEAD
--format=%B | grep -iE 'co-authored-by|assisted-by|signed-off-by'`
printed nothing.

## Package conformance

Every deliverable is present and named as specified: `framing.py`
(`MessageType` 0-7, frozen `MessageHeader`, `parse_header`,
`header_is_estimated`, `FrameDecoder` state machine with estimated-
header replacement, warning on standalone-header replacement, no-body
identifiers 5/6, body-without-header raise), `tables.py` (all four
decoders, `uuid_from_bytes_le` in `8-4-4-16`, truncated record → one
warning), `ll.py` (`LLResponse`, `parse_ll`, `Dialect`,
`is_auth_response`), `messages.py` (the union + contract mapping),
`timebase.py` (no wall clock), `tests/protocol/` (119 tests incl. the
AST no-I/O guard extended to clock calls and the `aioloxone.transport`
ban), the eight corpus entries, `docs/protocol/framing.md`, CHANGELOG
`## Unreleased`, LC-A.3-1/-2/-3 and F#9 "ported, settled awaiting
long-run observation". `decode_value_table` returns typed `StateEntry`
instead of the prompt's `tuple[str, float]` — a documented improvement
reusing the contract shapes, not a deviation of behaviour. Out-of-scope
lines hold: no crypto/auth/command-building, no sockets, no controls.
`tests/corpus/sample-minimal/` has **no diff** vs `main` (report claim
verified).

## Runner-flagged scrutiny, decided

1. **Estimated flag = bit 0** — accepted. One constant
   `ESTIMATED_FLAG_BIT = 0x01` (`framing.py:110`) is the sole source;
   `header_is_estimated` is the sole consumer; the test asserts
   `ESTIMATED_FLAG_BIT == 0x01` and the doc cite (v16.0 p.20 "1st Bit:
   Estimated") appears in code, docs and LC-A.3-1, which is open because
   the v17 PDF 403s and no gateway capture exists. lxcommunicator reads
   the same bit 0 — extra [X] corroboration found during review.
2. **Weather entry = 68 B** — decoder math (`<5i6d`, verified digit by
   digit against the doc field list and lxcommunicator, see finding 1)
   is correct; residual risk is covered: size is [D v16.0 p.23], the
   unverified per-entry *epoch* is [I] behind the named helper
   `weather_entry_time` with LC-A.3-3, and the contract keeps
   `timestamp_raw` raw. Only the R4-attribution sentence is off
   (finding 1).
3. **Body overrun raises `LoxoneProtocolError`** — accepted as the
   documented deliberate deviation (framing.md "Frame forms the decoder
   accepts", report §3/§7, `errors.py` docstring tags it [D/O] and
   promises secret-free messages, which holds: sizes and identifiers
   only). `LoxoneProtocolError(LoxoneConnectionError)` is pinned in
   `tests/test_errors.py::EXPECTED_TREE`; the added `docs/contract.md`
   row fits the three-column table shape and changes no frozen row
   (diff is a single added line).
4. **`testing/replay.py` + loader** — pin test genuinely fails on drift:
   renaming one `CORPUS_EXPECTED_TYPES` entry made
   `test_loader_expected_types_equal_the_corpus_schema_enum` fail
   (reproduced, then restored). The non-8-byte-header loader refusal is
   tested both ways (`test_loader_rejects_a_header_that_is_not_eight_bytes`,
   `test_frame_decoder_rejects_the_same_bad_header`). All eight new
   entries carry `"source": "synthetic"` and `evidence: "D"`
   (`ll-dialects`: `"O"`, allowed by the package); `tests/test_corpus_schema.py`
   sweep now enumerates dirs with a `meta.json` and every shipped entry
   validates against `schema/corpus-v1.json` in the run.
5. **Sans-I/O** — grep over `src/aioloxone/protocol/*.py` finds no
   `asyncio`/`aiohttp`/`socket`/`ssl`/`os`/`open()`/clock calls; the AST
   guard additionally bans `aioloxone.transport` and wall-clock calls,
   and `timebase.py` only does `datetime + timedelta` arithmetic.
6. **`sample-minimal` unchanged** — `git diff main...HEAD --
   tests/corpus/sample-minimal` is empty.

## Re-runs (all in `.wt/review-A.3`, README §4.6 battery)

| Command | Result |
|---|---|
| `uv sync --locked --all-extras` | ok |
| `uv run pytest -q` | 314 passed, coverage gate on (TOTAL 99 %) |
| `uv run ruff check .` / `ruff format --check .` | passed / 32 files formatted |
| `uv run mypy` | success, 32 source files (strict) |
| `uv run python scripts/check_coverage.py` | OK, all 16 modules > 95 % |
| `uv run prek run --all-files` | all hooks passed (gitleaks, protected files, agent sync) |
| trailer grep over `main..HEAD` | no output |
| non-vacuity re-run A: `"state"` → `"stateX"` in `CORPUS_EXPECTED_TYPES` | `test_loader_expected_types_equal_the_corpus_schema_enum` **failed**, restored |
| non-vacuity re-run B: stride without `ceil4` in `decode_text_table` | `test_text_table_two_records_back_to_back` and corpus `[tables-text-alignment]` **failed** (matches report §4 row 2), restored |

Post-merge smoke on `main`: `uv run pytest -q` → **438 passed**
(A.3 + merged A.8 combined; full battery not re-run). The known A.1
artifact (`scripts/__pycache__/*.pyc` rewritten by the first prek run)
occurred, was restored and not committed.

## Merge

- Merge commit `6cd5679` on `main` (`--no-ff`, parent `477f204`).
- Conflict resolution kept both sides in `LIVE-CHECKS.md`
  (F#21, F#28, LC-A.8-1/-2 from main; LC-A.3-1/-2/-3 from the branch);
  markers verified gone and each entry ends with its own
  `- **Result:** open`.
- A.9/A.10 worktrees and branches untouched; their append-only
  collisions remain theirs to resolve.

Overall assessment: approve.
