# Wire framing and event tables (WP-A.3)

Everything on the Miniserver websocket is either a **text message** (LL
replies, JSON) or a **binary message** preceded by an 8-byte header. This
page is the layout reference for the binary side; the code lives in
`src/aioloxone/protocol/framing.py` and `src/aioloxone/protocol/tables.py`
(sans-I/O — the transport in A.6 feeds frames and sends results).

Evidence tags: **[D]** documented in *Communicating with the Miniserver*
v16.0 (page cites below; the v17 PDF was unreachable from a CDN 403 during
WP-A.3, confirmation is part of LC-A.3-1), **[O]** observed, **[R]**
reverse-engineered, **[X]** other implementation, **[I]** inferred.

## The 8-byte header [D]

`cBinType, cIdentifier, cInfo, cReserved, nLen(uint32 LE)` —
`struct("<BBBBI")`, v16.0 p. 19. A header that is not exactly 8 bytes,
does not start with `0x03`, or carries an identifier outside 0–7 is a
`LoxoneProtocolError` — framing never guesses from message length.

| Identifier | Meaning | Body? |
|---|---|---|
| 0 | text | yes |
| 1 | binary file (structure, config) | yes |
| 2 | value table (states) | yes |
| 3 | text table | yes |
| 4 | daytimer table | yes |
| 5 | out of service — restart announced | **no**, and the socket closes after it [D p. 20] |
| 6 | keepalive response | **no** [D p. 20] |
| 7 | weather table | yes |

Identifiers outside 0–7 do not parse. `FrameDecoder` emits
`OutOfService` (mapped to `contract.OutOfService` by
`protocol.messages.to_contract_events`) and `KeepaliveReply`.

### Estimated flag — bit 0, not bit 7 [D/I → LC-A.3-1]

An *estimated* header announces a payload length that is a guess: gateways
send it, then follow with the exact header carrying the real length [D].
The v16 PDF, p. 20: “1st Bit: Estimated”. R4 §2.7 agrees. **The old fork
read bit 7 instead** (`legacy/.../message.py:125`, `ord(...) >> 7 == 1`) —
contradicted by the document. `ESTIMATED_FLAG_BIT = 0x01` follows the
document; no fw-17 gateway has been observed setting the flag (the
maintainer's Gen 1 is not a gateway), so LC-A.3-1 pins the observation.
Because an estimated header is *always* followed by an exact header [D],
`FrameDecoder` lets the next header replace a pending estimated one even
when a real body would have been exactly 8 bytes.

### Frame forms the decoder accepts

The real wire sends the header as its own message, then the body [D].
The corpus records header+payload as **one logical frame**
(`docs/corpus.md`). `FrameDecoder.feed` accepts both in AWAIT_HEADER:
an exact 8-byte header, or a `header + payload` frame of any length.
In AWAIT_BODY the rules are strict:

* a body that overruns its declared length raises (the stream is
  desynchronised — the transport reconnects; the fork dropped the
  trailing bytes with an error log instead, a deliberate deviation);
* a *standalone 8-byte header* frame replaces a pending header (warning
  logged — fork behaviour [O]); a longer frame that merely starts like a
  header is body data;
* a text frame mid-body is logged and the stream resyncs on the next
  header (bodies are binary only [O, old fork]);
* a body without a pending header raises `LoxoneProtocolError`
  (reason `body-without-header`) — never accepted, never guessed.

Single-byte non-UTF-8 frames reach subscribers decoded latin-1 [O, old
fork `message.py:21`].

## Tables

All uuids are **`uuid.UUID(bytes_le=raw)`** rendered in the Loxone
8-4-4-16 string form [D v16.0 p. 23]: Data1/2/3 little-endian, Data4 raw;
the last 8 bytes print as 16 hex digits with **no dash** —
`str(u)[:23] + str(u)[24:]`, *not* `str(u)` and not `u.fields`
(which byte-swaps Data4). A big-endian reading (`UUID(bytes=...)`) is
wrong on the wire.

### Value table (identifier 2) [D p. 21]

`uuid(16) + float64 value` per record, stride 24. A truncated record ends
the table with one warning (fork parity).

### Text table (identifier 3) [D p. 21-22, X]

`uuid(16) + icon uuid(16) + uint32 textLength + text bytes`, where the
**text bytes are padded with NUL up to `ceil4(textLength)`** — the record
starts on a multiple of 4 and the *text field* is padded, not the record.
Record size is `36 + ceil4(textLength)`, text length 0 → 36.

Finding: the record stride is `36 + ceil4(textLength)`, **not** a flat
multiple of `36 + textLength` — a length of 0 yields a 36-byte record and
an aligned length gets no extra pad. Loxone's own web visualisation
confirms the exact rule: lxcommunicator `modules/BinaryEvent.js`,
`readTextEvents`, skips exactly `ceil4(textLength) - textLength` zero
bytes after the text [X]. The old fork's stride
(`legacy/.../message.py:252`, `(floor((4 + textLength + 32 - 1) / 4) + 1) * 4`)
is algebraically identical. `tests/corpus/tables-text-alignment` pins
lengths 0, 5 and 7 (three padding cases, one of them needing no pad) on
one frame.

### Daytimer table (identifier 4) [D p. 22]

Per record: `uuid(16) + float64 default + int32 count`, then `count ×`
`{int32 mode, int32 from (minutes since midnight), int32 to,
int32 needActivate, float64 value}` (24 bytes each). Timers map onto
`contract.DaytimerEntry`. **The fork returned `{}` for this table**
(`message.py:262` — “not implemented yet”) even though the layout is
fully documented; daytimer states were therefore invisible there. Whether
fw 17 sends identifier 4 in exactly this form is LC-A.3-2.

### Weather table (identifier 7) [D p. 22-23]

Per record: `uuid(16) + uint32 lastUpdate + int32 count`, then `count ×`
`{5 × int32: timestamp, weatherType, windDirection, solarRadiation,
relativeHumidity; 6 × float64: temperature, perceivedTemperature,
dewPoint, precipitation, windSpeed, barometricPressure}` — **68-byte
entries** (`struct("<5i6d")`), 11 fields total.

The PDF's `EvDataWeatherEntry` types `windSpeed` **double** (p. 23) [D]
and loxone/lxcommunicator parses it as a double too [X]
(`BinaryEvent.js`: "1 entry = 68 Bytes") — 68 is correct, and R4 §2.7's
prose agrees. (An earlier draft here claimed R4 §2.7 miscounted
`windSpeed` into the integer group; that citation was a stale
draft artifact and is dropped per REVIEW-A.3.) The fork returned `{}`
for this table as well (`message.py:284`), so weather was invisible
there; values arrive **only** through identifier-7 tables [O]
(R4 §2.11).

Times: `lastUpdate` is seconds since **2009-01-01 UTC**
(`timebase.EPOCH_2009_UTC`) [D p. 22]. The per-entry `timestamp` field's
epoch is not stated in the document — `weather_entry_time()` is the named
helper that converts it, and LC-A.3-3 verifies the assumption against a
live server before the transport exposes forecast times.

## LL text replies

Text messages carry no header. `protocol/ll.py` parses four dialects
[O] (R4 §2.8, firmware 17): `Code` + string `value` (most endpoints),
lowercase `code` + object `value` (`getkey2`, `getvisusalt`), bare JSON
without an `LL` envelope (`getReadings`), and HTML error pages
(`<errorcode>404` — unknown route). `Code 200` with `"0"` never proves a
write (hard rule 7). Raw control characters inside JSON strings are
accepted [O, JoDehli/PyLoxone#517]. Replies to `AUTH_COMMANDS`
(`getkey2`, `getjwt`, `refreshjwt`, `authwithtoken`, …) are protocol
traffic — never forwarded to subscribers, never logged unredacted
[O, old fork `connection.py:159-176`]. `tests/corpus/ll-dialects` pins
all four dialects as recorded frames.

## Corpus entries added by WP-A.3

`framing-estimated`, `framing-keepalive`, `framing-out-of-service`,
`ll-dialects`, `tables-value-basic`, `tables-text-alignment`,
`tables-daytimer`, `tables-weather` (synthetic, `evidence: "D"`, layouts
as above); `sample-minimal` (A.2) decodes through the same tests, which
are the replay test its report promised (`docs/rework/reports/WP-A.2.md`
finding 1 — the fixture was fine, the test was missing).
`aioloxone.testing.replay.decode_frames` feeds an entry through
`FrameDecoder` in **both** frame forms; they must yield identical
messages (`tests/corpus/test_a3_framing_tables.py`).
