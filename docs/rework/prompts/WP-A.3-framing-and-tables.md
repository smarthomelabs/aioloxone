# WP-A.3: Sans-I/O framing, LL envelope and event tables

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.3-framing-and-tables` off `main` |
| Depends on | WP-A.2 (merged; contract reviewed) |
| Runs in parallel with | WP-A.8, WP-B.2 (file-disjoint); **not** with WP-A.4 (it uses this WP's LL types) |
| Size | M (≈ 2 days) |
| Owner | none |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.3 -b wp/A.3-framing-and-tables main
cd ~/github/wt/aioloxone-A.3
```

Read first: `AGENTS.md`, `src/aioloxone/protocol/AGENTS.md` (if present),
`.agents/skills/loxone-protocol/SKILL.md`, `.agents/skills/aioloxone-lib/SKILL.md`,
`docs/contract.md`, `docs/corpus.md`, and

- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/04-loxone-protocol-and-features.md` §2.7 (framing and table layouts), §2.8 (LL algebra), §1 finding 3 (weather and daytimer tables thrown away)
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/01-current-state-audit.md` §3.1 row "Binary parsing", §2.1 (`_websocket_event` complexity 56)
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/07-platinum-gap-audit.md` §6 ("Loxone frames come as a binary header followed by the payload frame")

## Goal

A pure, I/O-free decoder layer in `src/aioloxone/protocol/` that turns the
byte/str frames a websocket delivers into typed messages:

1. A frame decoder that pairs each 8-byte header with its body, handles the
   estimated-size header (gateway setups), the out-of-service header
   (identifier 5, no payload) and the keepalive reply (identifier 6), and
   refuses out-of-order bodies (API-18).
2. Decoders for all four event tables: value, text, **daytimer** and
   **weather** (the last two return `{}` in the fork today).
3. An LL-envelope parser that branches on the payload, not on the
   transport, with the per-endpoint dialects observed on fw 17.
4. A test that `protocol/` never imports `asyncio`, `aiohttp`, `socket` or
   `ssl`.

## Inputs

### Port from (fork at `d266d8e`)

Port behaviour, not structure. Paths relative to
`/Users/alexandergeeraerts/github/PyLoxone/`:

- `custom_components/loxone/pyloxone_api/message.py` (all 308 lines):
  `check_and_decode_if_needed` `:21`, `MessageType` `:39`, `LLResponse`
  `:53-97`, `MessageHeader` `:99-127`, `TextMessage` `:151`,
  `BinaryFile` `:169`, `ValueStatesTable` `:177-214`, `TextStatesTable`
  `:216-260` (4-byte alignment formula at `:252`), `DaytimerStatesTable`
  `:262` and `WeatherStatesTable` `:284` (both stubs), `OutOfServiceIndicator`
  `:270`, `Keepalive` `:276`, `parse_header` `:291`, `parse_message` `:303`.
- `custom_components/loxone/pyloxone_api/connection.py`: the API-18 note
  `:300-315`, the strict header→body sequencing in `_do_start_listening`
  `:1591-1650` (estimated-header handling at `:1631`), `_process_message`
  `:1487-1553`, `is_auth_response` `:179-188` and the auth-command list
  `:159-176`, the event dispatch in `_websocket_event` `:2127+` (only the
  parsing branches; the auth branches belong to A.4).
- Tests to mine for cases: `tests/test_message_parsing.py` (236 lines),
  `tests/test_safe_decoders.py` (50), the frame-sequencing cases in
  `tests/test_connection_unit.py` (675).

**Known discrepancy to resolve:** the fork reads the estimated-size flag as
bit 7 of the info byte (`message.py:125`, `ord(...) >> 7 == 1`); R4 §2.7
says "byte 2: bit 0 = estimated size". Check the *Communicating with the
Miniserver* v17 PDF (download per README §4.4 if missing) and implement what
it says; put the rule behind `header_is_estimated(info: int) -> bool` and
add LC-A.3-1 whichever way it falls (the owner's Gen 1 is not a gateway, so
nobody has observed the flag).

### Research

R4 §2.7 gives every layout ([D]); R4 §2.8 the LL algebra ([O]); R4 §2.11
says weather values arrive only through identifier-7 tables.

### Code from earlier WPs

A.2: `contract.py` (event dataclasses `TextStateEvent`, `DaytimerEvent`,
`WeatherEvent`), `errors.py`, `testing/corpus.py`, `tests/corpus/` format.

## Deliverables

- `src/aioloxone/protocol/framing.py`: `MessageType(IntEnum)` (0–7),
  `MessageHeader` (frozen dataclass: `type`, `info`, `estimated`,
  `length`), `parse_header(data: bytes) -> MessageHeader`,
  `header_is_estimated(info)`, `FrameDecoder` with
  `feed(frame: bytes | str) -> list[Message]` (sans-I/O state machine:
  `AWAIT_HEADER` → `AWAIT_BODY`; an estimated header is followed by an
  exact header; identifier 5 and 6 carry no body; a text frame without a
  pending header is an LL text reply; a body without a header is a
  `ProtocolError`; a header while a body is pending replaces it with a
  logged warning, exactly as the fork does).
- `src/aioloxone/protocol/tables.py`: `uuid_from_bytes_le(b) -> str` in
  Loxone form `8-4-4-16` (R4 §2.7 byte order), `decode_value_table(data)
  -> list[tuple[str, float]]` (24-byte entries, `<d`),
  `decode_text_table(data) -> list[TextEntry(uuid, icon_uuid, text)]` (UTF-8,
  4-byte alignment), `decode_daytimer_table(data) -> list[DaytimerEntry]`
  (uuid, default value, n × {mode, from, to, need_activate, value}),
  `decode_weather_table(data) -> list[WeatherEntry]` (uuid, last_update
  as aware datetime via the 2009-UTC epoch, n × {timestamp, weather_type,
  wind_direction, solar_radiation, relative_humidity, temperature,
  perceived_temperature, dew_point, precipitation, wind_speed,
  barometric_pressure}). A truncated trailing record is dropped with one
  warning (fork behaviour), never an exception.
- `src/aioloxone/protocol/ll.py`: `LLResponse` (frozen: `control`, `code:
  int`, `value: str | Mapping`, `dialect`), `parse_ll(text) -> LLResponse |
  BareJson | HtmlError`, `Dialect` enum (`UPPER_CODE_STRING`,
  `LOWER_CODE_OBJECT`, `BARE_JSON`, `HTML_ERROR`), `is_auth_response`.
  The `timebase` helper for the 2009 epoch can live in
  `protocol/timebase.py` (A.4 extends it).
- `src/aioloxone/protocol/messages.py`: the typed `Message` union
  (`TextReply`, `BinaryFile`, `ValueTable`, `TextTable`, `DaytimerTable`,
  `WeatherTable`, `OutOfService`, `KeepaliveReply`).
- `tests/protocol/` unit tests, plus corpus entries under `tests/corpus/`:
  `tables-value-basic`, `tables-text-alignment` (lengths 0–5 to hit every
  padding case), `tables-daytimer`, `tables-weather`, `framing-estimated`,
  `framing-out-of-service`, `framing-keepalive`, `ll-dialects`
  (`getkey2` lowercase `code` with JSON object, `Code` string, bare JSON
  from `getReadings`, HTML `<errorcode>404`). All synthetic, built from the
  documented layouts, `evidence: "D"` or `"O"` in `meta.json`.
- `tests/protocol/test_no_io_imports.py`: AST walk of `src/aioloxone/protocol/`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Header: byte 0 = 0x03, byte 1 identifier, byte 2 info, bytes 4–7 uint32 LE length | D | R4 §2.7 | `parse_header` | – |
| Estimated-size flag position (bit 0 per R4, bit 7 in the fork) | D (confirm) | Communicating v17 | `header_is_estimated` | LC-A.3-1 (needs a gateway/client setup; volunteer) |
| Identifier 5 (out of service) has no payload; the socket closes after it | D | R4 §2.7 | `FrameDecoder` | – |
| Header→body sequencing is strict | O | fork F#9, API-18 | `FrameDecoder` | F#9 (settled, ported) |
| Value table 24 bytes/entry, float64 LE | D | R4 §2.7 | `decode_value_table` | – |
| Text table padded to multiple of 4 | D/O | R4 §2.7, `message.py:252` | `decode_text_table` | – |
| Daytimer entry: mode, from/to in minutes since midnight, needActivate, value | D | R4 §2.7, §2.13 time bases | `decode_daytimer_table` | LC-A.3-2 (IRCv2 daytimer table on a volunteer's room controller) |
| Weather `lastUpdate` is seconds since 2009 UTC; entry `timestamp` epoch unconfirmed | D / I | R4 §2.7, §5 "verification debt" | `weather_entry_time` | LC-A.3-3 (read-only: compare the first forecast entry to the Loxone app; the owner's house has a weather subscription? confirm) |
| LL key spelling depends on the endpoint (`code` vs `Code`) | O | R4 §2.8 | `parse_ll` | – (settled) |
| Unknown command → `Code 200` value `"0"`; HTML 404 = unknown route | O | R4 §2.8, loxone-mac live README §2 | `parse_ll` docstring | – |

## Tests

- Parametrised literals for every decoder (hand-assembled bytes with
  `struct.pack`), including uuid byte order (`Data1` LE etc.), the text
  alignment cases, an empty table, a truncated last record (one warning,
  previous records returned), non-UTF-8 text (replacement, no crash).
- `FrameDecoder`: header then body; estimated then exact header then body;
  keepalive header without body; out-of-service; body without header
  raises `ProtocolError`; text LL reply without header.
- Corpus replay: for each corpus entry in this WP, feeding `frames.jsonl`
  through `FrameDecoder` + decoders yields exactly `expected.jsonl`
  (a reusable helper in `aioloxone.testing.corpus`, used again by A.16).
- **Non-vacuity proof:** reintroduce (1) the fork's `{}` return for
  daytimer and weather tables, (2) a wrong padding (`+ 0` instead of the
  alignment), (3) big-endian uuid fields, (4) acceptance of a body without
  a header; each must fail named tests. Record in the commit bodies.

## Documentation

- `docs/protocol/framing.md`: layouts with tags, the estimated-flag
  finding, and the LL dialect table.
- `CHANGELOG.md` `## Unreleased`.
- `LIVE-CHECKS.md`: LC-A.3-1, LC-A.3-2, LC-A.3-3; mark F#9 "ported, settled".

## Out of scope

Encryption, auth replies and command building (A.4); sockets (A.6);
mapping weather type ids to conditions (A.12); control semantics (A.9+).

## Rules

- `protocol/` imports nothing that does I/O. No `print`, logging through
  `logging.getLogger(__name__)` only; never log payloads at INFO or above.
- Fixtures are synthetic; never copy bytes from the owner's captures or
  from `~/github/loxstudio/fixtures/`.
- Do not push, tag, publish, open PRs or issues. Do not contact the live
  Miniserver or Home Assistant; no `mcp__loxone__*` tools.
- Conventional commits (`feat(protocol): …`, `test(protocol): …`), bodies
  citing `message.py:<line>` and R4 sections, ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.

## Verification

```
cd ~/github/wt/aioloxone-A.3
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
```

## Report

README §4.8, plus: what the Communicating v17 PDF says about the
estimated-size bit (quote the page number, not the text), the weather entry
timestamp epoch if the PDF settles it, and the list of corpus entries added.
