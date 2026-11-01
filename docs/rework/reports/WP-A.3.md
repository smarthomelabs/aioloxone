# WP-A.3 report: sans-I/O framing, LL envelope and event tables

Branch `wp/A.3-framing-and-tables` in worktree `.wt/A.3`, off `main`
(`0503fb6` after the wave-2 dispatch). Not merged — left for review.
Nothing pushed, no remote contacted, no hardware touched; all work is
against synthetic fixtures and the fake corpus. `src/aioloxone/structure/`,
`controls/` and their tests untouched (A.8 runs concurrently on the same
base).

## 1. Commits

| Commit | Subject |
|---|---|
| `a779368` | `protocol: frame, decode and type the push stream` — framing.py, tables.py, ll.py, messages.py, timebase.py, `LoxoneProtocolError`, exports, contract.md error row |
| `d8721b0` | `testing: replay corpus entries through the framing decoders` — `testing/replay.py`, loader enum pin + 8-byte header refusal in `testing/corpus.py` |
| `f5c6e22` | `protocol: unit tests for framing, tables, LL dialects and the clock` — 119 tests under `tests/protocol/`, `tests/test_errors.py` tree |
| `0e78fc8` | `corpus: table, framing and LL entries replayed against the decoders` — 8 new entries, `tests/corpus/test_a3_framing_tables.py`, schema-test updates |
| `efbfe87` | `protocol: framing layout reference and LC-A.3 live checks` — `docs/protocol/framing.md`, corpus.md, CHANGELOG, LIVE-CHECKS |

## 2. What changed and why

| File | Change |
|---|---|
| `src/aioloxone/protocol/framing.py` | new: 8-byte header (`<BBBBI`, `0x03` prefix, identifiers 0-7 only — unknown identifiers refuse instead of the fork's `UNKNOWN`), `FrameDecoder` strict header→body state machine (split-body concatenation, estimated-header replacement, standalone-header replacement with warning, mid-body text resync, single-byte latin-1 frames), `MessageType`, `ESTIMATED_FLAG_BIT = 0x01` |
| `src/aioloxone/protocol/tables.py` | new: value (24 B), text (`36 + ceil4(textLength)`), daytimer (24 B timers) and weather (68 B entries) decoders; `uuid_from_bytes_le` prints Loxone's 8-4-4-16 form; `weather_entry_time` named-inference helper; truncated records drop with one warning |
| `src/aioloxone/protocol/ll.py` | new: `parse_ll` accepting both key spellings, bare JSON, HTML errors, raw control chars; `Dialect`; `AUTH_COMMANDS` + `is_auth_response`; `BareJson.token_reply` secret flag |
| `src/aioloxone/protocol/messages.py` | new: the `Message` union and `to_contract_events` / `expected_events` mappings onto the A.2 contract events |
| `src/aioloxone/protocol/timebase.py` | new: `EPOCH_2009_UTC` + both conversion directions, naive/negative refused |
| `src/aioloxone/errors.py` | `LoxoneProtocolError(LoxoneConnectionError)` added (carries `reason`), exported from the package root, row added to the `docs/contract.md` errors table |
| `src/aioloxone/testing/replay.py` | new: `decode_frames` (strict wire form or recorded logical form) + `to_expected`, for this package's tests and WP-A.16 |
| `src/aioloxone/testing/corpus.py` | `CORPUS_EXPECTED_TYPES` tuple pinned to the schema enum (REVIEW-A.2 finding 2); loader refuses headers that are not the 8-byte header |
| `tests/corpus/` | 8 synthetic entries (`framing-estimated`, `framing-keepalive`, `framing-out-of-service`, `ll-dialects`, `tables-value-basic`, `tables-text-alignment`, `tables-daytimer`, `tables-weather`), `evidence: "D"` |
| `tests/corpus/test_a3_framing_tables.py` | the REVIEW-A.2 finding-1 test: replays `sample-minimal` through the A.3 decoders asserting the documented uuids (`uuid.UUID(bytes_le=…)`), `23.5` and the padded text; replays every entry in **both** frame forms; pins `CORPUS_EXPECTED_TYPES` to `schema/corpus-v1.json` |
| `tests/protocol/` | 119 unit tests incl. the no-I/O guard extended to clock calls and the `aioloxone.transport` ban |
| `docs/protocol/framing.md` | new: layouts with evidence tags and the findings below |
| `LIVE-CHECKS.md` | LC-A.3-1/-2/-3 added; F#9 marked "ported, settled awaiting long-run observation" |
| `CHANGELOG.md` | Unreleased entries for all of the above |

`tests/corpus/sample-minimal` is **unchanged**: the fixture committed in
A.2 (`259e8fe`) already carries little-endian uuids and the padded text
record — finding 1 was the missing replay test, which now exists and
passes. (The earlier working assumption that the fixture itself was
big-endian came from an intermediate draft, not from `main`.)

## 3. Protocol findings (evidence)

* **Estimated flag = bit 0** of the info byte: *Communicating with the
  Miniserver* v16.0 p. 20 "1st Bit: Estimated" [D]; R4 §2.7 agrees; the
  fork read bit 7 (`legacy/.../message.py:125`) [X, contradicted]. The
  **v17 PDF was unreachable all week** (loxone.com CDN answers 403
  AccessDenied for every v17 URL, plain and proxied — plausibly fallout
  of the Oct-2026 attack), so the v17 wording and any live observation
  are both open → **LC-A.3-1**.
* **Weather entry = 5×int32 + 6×float64 = 68 bytes** [D v16.0 p.23
  `EvDataWeatherEntry` types `windSpeed` double]; R4 §2.7's prose
  miscounts it into the int group (→ 60 B); loxone/lxcommunicator parses
  a double [X]. Fork returned `{}` for the table (`message.py:284`).
* **Text padding = `36 + ceil4(textLength)`** — text field padded, record
  starts aligned [D v16.0 p.21]; lxcommunicator `BinaryEvent.js`
  `readTextEvents` skips exactly `ceil4(textLength) - textLength` [X];
  the fork's stride is algebraically identical (checked over lengths
  0-63 — no divergence, contrary to an early suspicion).
* **Daytimer table decoded at all**: the fork returned `{}`
  (`message.py:262`) though the layout is fully documented [D p.22].
* **Wire uuids = `uuid.UUID(bytes_le=…)`** printed `8-4-4-16` (str(uuid)
  minus the last dash) [D p.23]; `UUID.fields` byte-swaps Data4 and
  plain `str(uuid)` is the wrong spelling.
* Deviation from the fork (deliberate): a body that **overruns** its
  declared length raises `LoxoneProtocolError` (desynchronised stream →
  reconnect) instead of the fork's drop-trailing-bytes-and-log-error.

## 4. Non-vacuity (each defect reintroduced, watched it fail)

Method: patch the source, run `uv run pytest -q --no-cov`, restore.

| Defect reintroduced | Failing tests (observed) |
|---|---|
| Fork's `{}` daytimer/weather decoders (`return []`) | `test_daytimer_table_full_entry`, `test_daytimer_table_zero_entries`, `test_daytimer_table_two_controls`, `test_daytimer_table_truncated_record_dropped`, `test_weather_table_full_entry`, `test_weather_table_two_forecasts_and_two_controls`, `test_weather_table_truncated_forecast_dropped`, corpus replays `[tables-daytimer]`, `[tables-weather]` |
| Wrong padding (stride without `ceil4`) | `test_text_table_two_records_back_to_back`, corpus replay `[tables-text-alignment]` |
| Big-endian uuid (`UUID(bytes=…)` — the early-draft reading) | `test_uuid_wire_order_is_bytes_le`, `test_uuid_string_form_is_loxone_8_4_4_16_not_str_uuid`, all `test_value_table_single_record[…]`, corpus `[sample-minimal]` uuid/replay tests |
| Accepting a body frame without a pending header (fork guess) | `test_body_without_header_raises`, `test_reset_resyncs`, `test_frame_decoder_rejects_the_same_bad_header` |

All restored: 314 passed afterwards.

## 5. Verification (all run in `.wt/A.3`, all green)

| Command | Result |
|---|---|
| `uv sync --locked --all-extras` | ok |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 32 files already formatted |
| `uv run mypy` | Success, 32 source files (strict) |
| `uv run pytest` | **314 passed**, coverage gate enforced |
| `uv run python scripts/check_coverage.py` | OK — all 16 modules > 95 % |
| `uv run prek run --all-files` | all hooks Passed (incl. gitleaks, protected files, agent sync) |

`scripts/__pycache__/*.pyc` churn reported by prek was restored, not
committed.

## 6. Notes for dependants

* **A.4 (crypto/token)**: `ll.py` does **not** strip the `salt/<hex>/`
  prefix of encrypted replies (deliberate — decryption is A.4's) but
  hands the full `control` string over; `is_auth_response` +
  `AUTH_COMMANDS` + `BareJson.token_reply` are the never-forward /
  never-log-unredacted hooks. `LoxoneProtocolError` is exported from the
  package root.
* **A.5 (fake Miniserver)**: emit the **strict** wire form (8-byte header
  frame, then body frame) — `testing.replay.decode_frames(strict=True)`
  is the reference pattern; identifier 5 means "emit `OutOfService`, then
  the peer closes"; identifier 6 is the keepalive reply, empty payload
  (the sample capture agrees; the fork's `b'keepalive'` comment does not).
* **A.6 (transport)**: feed every received frame to one `FrameDecoder`
  verbatim; on `LoxoneProtocolError` (`.reason`: `header-identifier`,
  `body-without-header`, `body-overrun`, …) reconnect — do not resync by
  guessing; `KeepaliveReply` is liveness evidence, not state; the
  estimated-header replacement is already inside the decoder (F#9
  settled, observation pending once A.6 can run hours-long sessions).
* **A.16 (conformance)**: reuse `testing.replay.decode_frames` +
  `to_expected`; when new expected-event types are added, update
  `schema/corpus-v1.json` **and** `CORPUS_EXPECTED_TYPES` together —
  `test_loader_expected_types_equal_the_corpus_schema_enum` fails on drift.

## 7. Deviations and touched-settled things

* `docs/contract.md`: added the promised `LoxoneProtocolError` row to
  the errors table (settled document, append-only row).
* Body overrun raises (see §3) — flagged for reviewer attention.
* The weather entry size (68 B) contradicts R4 §2.7's prose and agrees
  with the v16 PDF + lxcommunicator; if a future capture disagrees, the
  struct is one line.
* `tests/test_corpus_schema.py` (A.2-owned) updated so the shipped-entry
  sweep and loader listing follow the now-nine entries (dirs with a
  `meta.json`), ignoring `__pycache__` and the new test module.

Branch `wp/A.3-framing-and-tables`, tip `efbfe87` (this report follows as
its own `docs(rework)` commit).
