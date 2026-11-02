# Spec — protocol layer: push stream, framing, event tables, LL replies, timebase

Status: R.2 behaviour specification (WP-R §4 R.2a). This file is the
complete behavioural contract of the protocol layer's *stream* side:
what arrives over the Miniserver websocket, how it is framed, how each
message form decodes, and what the decoder does with anything that does
not fit. The authentication side — key exchange, hashes, tokens,
secured commands, encryption, close-code policy — is specified in
[`auth.md`](auth.md). The transport spec (a later phase) owns sockets,
reconnection and scheduling; nothing here touches I/O.

An implementer who has never seen any earlier implementation must be
able to rebuild this layer from this file, [`auth.md`](auth.md), the
vectors under [`vectors/`](vectors/) and the clean inputs of WP-R §3
alone. Where a rule has no stronger source, it is labelled as a policy
decision of *this* library; policies are normative for R.3 exactly like
protocol facts.

## Evidence tags

| Tag | Meaning here |
|---|---|
| **[D]** | Loxone, *Communicating with the Miniserver*, firmware 16.0 (36-page edition) — cited as `v16 p. N` with that document's own printed page numbers. Every cited passage was re-read from that PDF. The v17 edition was not obtainable while this spec was written; confirmation of the deltas is part of `LC-A.3-1`. |
| **[O]** | Observed on real firmware 17.2.8.28 hardware and recorded in this repository: the `LIVE-CHECKS.md` entries named inline, the fw-17 LL-algebra record, and the synthetic corpus entries under `tests/corpus/` (shapes cited, contents never copied here). |
| **[R]** | Reverse-engineering note about Loxone Config 17.2.8.28 (the `loxone-mac` repository's Config reverse-engineering notes, excluding the three notes that quote reference code locations). |
| **[X]** | Loxone's own web client, the `loxone/lxcommunicator` repository (GitHub, `master` as read 2026-11-01, commit `8cba727`): read for behaviour, cited by file, never transcribed. |
| **[I]** | Inferred. Every [I] rule names the single helper R.3 must put it behind and either an existing open live-check id or a new `LC-R.2a-<n>` entry in `LIVE-CHECKS.md`. |
| **[P]** | Policy of this library (a decision, not a hardware claim): the contract file, an owner decision, or a deliberate robustness stance recorded here. |

`Code 200` proves nothing [O]: an unknown command also answers `Code
200` with value `"0"`, indistinguishable from a real zero (fw-17 LL
algebra; hard rule 7 of `AGENTS.md`). Every "did the write work"
question in this spec is answered by reading state back, never by a
reply.

---

## 1. Message channels

1.1 Every websocket message from the Miniserver is either a **text
message** or a **binary message** [D v16 p. 18–19]. Binary *events* are
each preceded by an 8-byte message header (section 2). Text messages
carry no header; they carry LL command replies, JSON files and other
text payloads (sections 6–7).

1.2 **Two frame forms exist; only one is normative on the wire.** On the
real wire the header arrives as its own binary message and the payload
follows as a separate message: "The header is sent as a separate data
packet before the actual payload is transmitted" [D v16 p. 19]. The
recorded corpus form stores one message as a *logical frame* — the
header and the payload concatenated onto one line (`docs/corpus.md`)
[O]. The logical form is a storage and replay convenience and is never
assumed on the wire [P].

1.3 A decoder must accept **both** forms and must yield identical
messages for the same logical content in either form [P]; the corpus
replay tests already require this of any implementation
(`tests/corpus/`, `aioloxone.testing.replay.decode_frames`). Vectors in
`vectors/framing.json` pin the equivalence (case `concat-equals-split`).

1.4 The transport hands the decoder **every** frame in arrival order,
verbatim; the decoder is a pure state machine over that sequence with no
socket, clock or logging side effects (owner decision N5; section 9)
[P].

## 2. The 8-byte message header

2.1 Layout [D v16 p. 19–20]:

| Byte | Field | Meaning |
|---|---|---|
| 0 | `cBinType` | always `0x03` |
| 1 | `cIdentifier` | message type, values 0–7 (table below) |
| 2 | `cInfo` | information flags; bit 0 = estimated size |
| 3 | `cReserved` | reserved, "not used right now" — must **not** be validated [D + P] |
| 4–7 | `nLen` | payload length, 32-bit unsigned little-endian |

The header parses as the packed structure `<BBBBI` (one byte, one byte,
one byte, one byte, uint32 LE).

2.2 Identifier set [D v16 p. 20]:

| Id | Name | Body follows? |
|---|---|---|
| 0 | text message | yes |
| 1 | binary file (structure file, config, images) | yes |
| 2 | event table of value states | yes |
| 3 | event table of text states | yes |
| 4 | event table of daytimer states | yes |
| 5 | out-of-service indicator | **no** — no payload follows and the Miniserver closes the connection afterwards; the client may reconnect [D v16 p. 20] |
| 6 | keepalive response | **no** [D v16 p. 20, 32] |
| 7 | event table of weather states | yes |

2.3 Strict parse. A header candidate that is not exactly 8 bytes when
interpreted as a header, does not start with `0x03`, or carries an
identifier outside 0–7, is a protocol error with a distinct machine
reason (`header-length`, `header-byte-0`, `header-identifier`) [P]. The
decoder never invents an "unknown type" and never guesses a message
kind from its length [P] (this rejects the tolerant alternative of an
`UNKNOWN` placeholder type).

2.4 **Estimated flag = bit 0** of the info byte [D v16 p. 20]: the
document's bit table marks the *1st bit* "Estimated" and states "An
Estimated-Header is always followed by an exact Header to be able to
read the data correctly!". Residual doubt: no gateway-attached capture
exists, and one earlier client read bit 7 instead; nothing observed ever
contradicts bit 0, but bit 0 has never been observed set either. The
flag helper is `header_is_estimated(info)` and the open check is
**LC-A.3-1** [D, observation of the bit on a gateway still open].

2.5 Estimated headers are replaced, not executed. While a body is
pending under an *estimated* header, the next frame that starts like a
header (`0x03`, at least 8 bytes) replaces the pending header — with its
tail as body data if it is longer than 8 bytes, empty body if it is
exactly 8 [D v16 p. 20: the exact header always follows, so waiting for
the estimated length would desynchronise]. The replacement applies even
when the pending estimated length happens to equal 8 [D + P].

## 3. The framing state machine

The decoder has two states. `AWAIT_HEADER` (also the resynchronised
state) and `AWAIT_BODY(header, collected)` [P]. The rules:

3.1 In `AWAIT_HEADER`:

* a binary message of exactly 8 bytes that parses (2.3) is a header;
  identifiers 5 and 6 emit their message immediately (no body); others
  move to `AWAIT_BODY` [D v16 p. 19–20];
* a binary message longer than 8 bytes whose first byte is `0x03` is the
  logical corpus frame: parse bytes 0–7 as the header, treat the rest as
  initial body bytes, continue collecting across later binary messages
  until the declared length is reached — this is the **split-body
  concatenation** rule [O corpus + P];
* a **text message** is an LL reply (section 6) and is delivered as
  such [O];
* a binary message of exactly **one byte** is handed to subscribers as
  a decoded text reply (3.4) rather than dropped [P, section 3.4];
* any other binary message — longer than 8 bytes without the `0x03`
  opening, or otherwise unclassifiable — is a protocol error
  `body-without-header`: the stream position is unknown and the decoder
  refuses to guess [P].

3.2 In `AWAIT_BODY`:

* a binary message not starting with `0x03` is appended to the body;
  once the collected length reaches the declared length the message
  completes and the decoder returns to `AWAIT_HEADER`;
* if the collected body **overruns** the declared length, that is a
  protocol error `body-overrun` — the stream is desynchronised and the
  transport must reconnect rather than the decoder silently dropping the
  extra bytes [P, deliberate deviation from the tolerant alternative of
  trimming to length];
* under an **exact** pending header, a frame longer than 8 bytes that
  merely *starts* with `0x03` is body data, not a header — only a
  standalone exact header may interrupt an exact pending body [P];
  under an **estimated** pending header any header-shaped frame (≥ 8
  bytes, opening `0x03`) replaces it, its tail becoming the start of the
  new body (§2.5) [D + P];
* a standalone exact header (exactly 8 bytes, parses) while a body is
  pending: under an **estimated** header it replaces per 2.5; under an
  **exact** header it also replaces the pending header, and the decoder
  must produce a diagnostic value (replaced type, collected/declared
  byte counts) — never log from inside the protocol layer (N5) [P].
  A body interrupted this way is abandoned; its partial bytes are
  dropped;
* a **text** message mid-body must not be misread as body content: the
  decoder drops the pending body **and** the text message, emits the
  resync diagnostic value and re-enters `AWAIT_HEADER` [P]. Event
  bodies are binary [O — the fw-17 stream carries no text bodies]; the
  rule is a resynchronisation policy, not a hardware claim. (A text
  frame that arrives while no body is pending is a normal LL reply,
  §3.1.)

3.3 Truncated tables are not framing errors. A *complete* body whose
table content is shorter than its last record requires is handled by
section 5's truncation rule, not by the state machine.

3.4 **Single-byte binary frames.** The client behaviour is a tolerance,
not a hardware claim [P]: when a binary frame of one byte (not a header)
does arrive, the decoder must deliver it to subscribers as text, decoded
UTF-8 when that succeeds and otherwise **latin-1**, which maps every
byte and therefore never raises. Whether firmware ever sends such frames
is *not recorded in this repository*: the only public report of
non-conforming small/text payloads of this class is an external tracker
issue that predates this project (issue #517: raw control characters
inside JSON reply strings), and long-run observation of the fw-17 stream
for framing anomalies — such frames included — is the open **F#9**. The
helper is one function, `decode_frame_text(bytes | str) -> str`.

## 4. UUIDs on the wire

4.1 Binary wire order [D v16 p. 23]: `Data1` uint32 LE, `Data2` uint16
LE, `Data3` uint16 LE, `Data4` 8 raw bytes — 16 bytes total. A
big-endian reading of the whole 16 bytes is wrong.

4.2 Printable form [D v16 p. 23, the document's own format string]:
`%08x-%04x-%04x-` then the eight `Data4` bytes as 16 consecutive lower-
case hex digits — the Loxone **8-4-4-16** shape, e.g.
`89abcdef-2301-6745-89abcdef01234567`. The last group carries **no
dashes**; it is not the dotted-hex form a generic UUID library's default
stringifier produces for the tail. Implementers must format the four
fields explicitly (or, in Python, take the first 23 characters of the
canonical string and append the last 12 without its dash — never the
generic "fields" accessor, which byte-swaps `Data4`).
`tests/corpus/tables-value-basic` pins the order.

## 5. Event tables

All tables arrive as the body of identifiers 2, 3, 4, 7 after
`enablebinstatusupdate` (initial bulk tables and later change tables;
section 8). All integers little-endian; all doubles IEEE-754 binary64.
Each record starts with its control's UUID per section 4.

5.1 **Value table** (id 2) [D v16 p. 21]: fixed 24-byte records —
`uuid(16) + float64 value`.

5.2 **Text table** (id 3) [D v16 p. 21–22]: `uuid(16) + icon-uuid(16) +
uint32 textLength + text bytes`. "If textLength is not a multiple of 4
then padding bytes are appended, that are to be ignored" [D v16 p. 21],
and the record itself "starts at multiple of 4" [D v16 p. 22].
Consequences, all pinned by `tests/corpus/tables-text-alignment` on
three lengths (0, 5 and a multi-byte-UTF-8 length of 7) in one frame:

* the padding applies to the **text field**, not to the record:
  record size is `36 + ceil4(textLength)` where
  `ceil4(n) = (n + 3) // 4 * 4`;
* `textLength = 0` → a 36-byte record with no padding;
  `textLength = 5` or `7` → 44-byte records (pad to 8);
* a length already a multiple of 4 gets **no** pad;
* text bytes are UTF-8; multi-byte sequences count in bytes, not
  characters.

Cross-check: Loxone's own web client skips exactly
`ceil4(textLength) − textLength` bytes after the text
(`loxone/lxcommunicator`, `modules/BinaryEvent.js`, `readTextEvents`)
[X].

5.3 **Daytimer table** (id 4) [D v16 p. 22]: per record
`uuid(16) + float64 defaultValue + int32 count`, then `count ×` a
24-byte entry `{int32 mode, int32 from, int32 to, int32 needActivate,
float64 value}`. `from`/`to` are **minutes since (local) midnight**
[D v16 p. 22]. A record therefore consumes `28 + 24 × count` bytes from
its start. Analog daytimers carry a value per entry; digital daytimers
use entry presence as "on" [D v16 p. 22]. Whether firmware 17 emits
identifier 4 in exactly this layout is unobserved (no capture of
id 4 exists anywhere; the table was never decoded by any earlier client
in this lineage) — **LC-A.3-2** [D→O pending].

5.4 **Weather table** (id 7) [D v16 p. 22–23]: per record
`uuid(16) + uint32 lastUpdate + int32 count`, then `count ×` a
**68-byte** entry `{int32 timestamp, int32 weatherType, int32
windDirection, int32 solarRadiation, int32 relativeHumidity, float64
temperature, float64 perceivedTemperature, float64 dewPoint, float64
precipitation, float64 windSpeed, float64 barometricPressure}` — five
int32s followed by six float64s (5×4 + 6×8 = 68). `windSpeed` is a
double: the document types it so [D v16 p. 23] and Loxone's own client
parses the entry as 68 bytes ("1 entry = 68 Bytes",
`modules/BinaryEvent.js`, `readWeatherEvents`) [X].

5.5 `lastUpdate` is "Seconds since 2009, UTC" [D v16 p. 22, the
document's own words]. The per-entry `timestamp` epoch is **not
documented** [I]: the named helper `weather_entry_time()` converts it
on the assumption of the same 2009-UTC base, the decoder keeps the raw
field (`timestamp_raw`) beside it, and **LC-A.3-3** decides the base
against wall time before any consumer surfaces forecast times.

5.6 **Truncated records.** When the body ends inside a record — fewer
than a full record's bytes, a text body shorter than its declared
padded length, or a declared `count` the remaining bytes cannot carry —
the decoder emits every *complete* record before the break, emits one
truncation diagnostic value naming the table and the shortfall, and does
**not** raise [P — robustness stance of this library: a partially
decodable table is still evidence]. Whether firmware ever truncates
mid-table is not claimed either way; the rule exists so that it cannot
corrupt the stream. R.3 must keep the diagnostic as a returned value
(N5), not a log call.

## 6. Text messages: the LL reply dialects

Text messages carry the replies to commands and carry no binary header
[D v16 p. 21]. One sans-I/O parse function must accept **all** of the
following and return a typed result [O — fw-17 algebra, shapes pinned by
the corpus entry `ll-dialects`]:

6.1 **`Code` + string value** — the common dialect:
`{"LL":{"control":"<route echo>","value":"<string>","Code":"200"}}`.
`Code` is a *string* in this dialect and must be accepted as an integer
too [P].

6.2 **`code` + object value** — `getkey2` and `getvisusalt` answer with
a **lowercase** `code` (integer) and a JSON **object** `value` [O; the
corpus entry pins the shape with placeholder secrets]. Branch on the
payload keys, never on the transport.

6.3 **Bare JSON** — some endpoints answer without any `LL` envelope
(e.g. `getReadings`): a valid JSON document that is not an envelope
object is a bare-JSON result [O].

6.4 **Bare JSON string** — `authwithtoken` may answer with a bare JSON
*string*: the raw token itself, not an envelope [O]. The parser exposes
this as a distinct shape so the auth state machine can consume it; the
string is a secret (auth spec section on secrecy).

6.5 **HTML error page** — an unknown *route* answers HTML containing
`<errorcode>404</errorcode>` (and siblings). The parser recognises the
error-code element case-insensitively and reports the number, or 0 when
the page carries none [O]. Note the algebra: `<errorcode>404` (no `LL`)
= unknown **route**; `LL Code 404` = known route, unknown **command**
[O].

6.6 Raw control characters inside JSON string values must be tolerated
by the parser: firmware replies of this class are publicly reported
(issue #517 — an external defect tracker, not a capture recorded here)
[P — tolerance policy]. The parse must not reject such a reply; it
decodes it.

6.7 An undecidable text message — neither an `LL` envelope, nor valid
bare JSON, nor an HTML error page — is a protocol error
(`ll-unparsable`) [P]; a reply the library cannot address (no usable
control field or code) is unparsable too [P].

6.8 The reply's `control` field echoes the addressed route as a
**path**, and **both prefix spellings occur in the record**: Loxone's
own web client documents and parses replies whose `control` carries the
route *without* the leading `j` of the sent command (its reply-handling
and manual-recovery examples show `dev/sps/version` and
`dev/sps/listcmds`) [X, `modules/WebSocket.js`], while this repository's
corpus entry `ll-dialects` records the echo *with* the `j`
(`jdev/sys/getkey2/…`) [O]. The corpus therefore **contradicts** the
earlier belief that the `j` is always absent; nothing observed shows
that spelling to matter for anything. The normative rule is
prefix-agnostic: reply routing (`command_word_of_control`, auth spec
§7.4) never depends on the presence or absence of a leading `j`, on the
route prefix, or on an optional `salt/<hex>/` envelope. Should the
spelling ever matter to a consumer, that is a new live check, not a
folk rule. Command words and routes are case-insensitive; path
*arguments* are case-sensitive [O].

6.9 **Auth replies never reach subscribers.** Replies whose command word
is one of `keyexchange`, `getkey`, `getkey2`, `getvisusalt`, `getjwt`,
`gettoken`, `checktoken`, `refreshjwt`, `refreshtoken`, `authwithtoken`,
`killtoken` are protocol traffic for the connection itself: they are
consumed internally and **never** delivered to state callbacks [P —
contract v1 ordering guarantee 5; security invariant of this library].
The word set is a single named constant shared by the parse function and
the auth state machine — it must not exist twice (section 10).

## 7. Command words that never arrive at all

The Miniserver sends on its own initiative only: binary messages per
section 2, and text replies to client commands. There is no server-push
text event other than LL replies; everything the consumer sees as
"live" arrives through the binary tables [D v16 p. 18–20 + O].
Identifiers 0 (text), 1 (binary file) and 6 (keepalive) are
transport-level and produce no consumer-facing state events [D + P —
contract v1].

## 8. Keepalive: liveness, not state

8.1 The Miniserver closes a socket that has sent nothing for more than 5
minutes; the client sends the plain text command `keepalive` to keep it
open, and the answer is a binary **header with identifier 6 and no
payload** [D v16 p. 32].

8.2 Keepalive semantics are liveness only: a keepalive reply says "the
connection is up" and carries no state; it must not be mapped to any
consumer event [D v16 p. 20 + P]. (Its round-trip time is the document's
suggested connection-quality signal, and header payload sizes are the
hint for stretching timeouts before a large table completes [D v16
p. 33]; using that signal is the transport spec's business.)

8.3 Client cadence [P, library defaults; the server-side 5-minute rule
is D]: send `keepalive` at least every 60 s (default 30 s) and declare
the socket dead when **no frame at all** has arrived for 90 s. These are
tuning constants of the watchdog (transport), not protocol facts; the
watchdog policy is the open question of **F#10** (whether intermediaries
drop idle sockets before the 5-minute mark).

8.4 A `keepalive` line sent while a body is pending is a text mid-body
frame only in the broken-stream case; a correct client sends it only
between frames [P].

## 9. Timebase

The protocol layer converts time; it never reads a clock. Bases in use
on this stream [D unless tagged]:

| Base | Direction | Used by |
|---|---|---|
| Seconds since **2009-01-01 00:00 UTC** | both signs legal; pre-2009 instants are negative | token `validUntil` [D v16 p. 30], weather `lastUpdate` [D v16 p. 22] |
| Seconds since 2009 in **Miniserver-local** time | both signs | v1-era binary statistics stream — pointer only, and the rule lives where the statistics block is modelled: `structure.md` SR-2.5 and its time-base list ([D Structure File v17 p. 19, BinaryFormat]), not in this file and not in a controls family file |
| Unix seconds | positive | Alarm `armedAt`, Ventilation `overwriteUntil`, StatisticV2 and other control payloads — *control semantics*, owned by the controls spec |
| Unix milliseconds | positive | NFC `historyDate`, `codeDate` — controls spec |
| Seconds since midnight, local | | `globalStates.sunrise` [D, Structure File v17] |
| **Minutes** since midnight, local (the page says "since midnight"; the local reading is this spec's, as with `sunrise`) | | daytimer entries [D v16 p. 22]; `globalStates.sunset` is documented in minutes and thereby **contradicts** `sunrise`'s seconds [D, inconsistent] — open check `LC-A.8-2` / `LC-A.12-7` |

9.1 The two epoch directions must not be confused: a 2009-based field
reaches its int32 ceiling at `2009-01-01 + 2^31 s ≈ 2076` if signed, and
`lastUpdate`'s uint32 at `2145`; a Unix-based int32 field overflows in
2038. The weather per-entry `timestamp` epoch is unresolved and
LC-A.3-3 decides it [I, helper `weather_entry_time()`].

9.2 Every base gets exactly one named, tested conversion helper per
consumer (2009-UTC ↔ aware datetime; minutes-since-midnight ↔
time-of-day), and the vectors in `vectors/timebase.json` pin them at
fixed instants, both directions, including `0` (the epoch itself) and a
pre-epoch negative value [P].

9.3 `validUntil`-style 2009-second fields arrive as **unsigned or
signed integers depending on the reply**; parse as the field's declared
width and let the helper sign-extend only where the base table says
"both signs" [P].

## 10. Single sources and error discipline (normative for R.3)

10.1 **Diagnostics, never logs.** The protocol layer returns every
anomaly it survives as a structured diagnostic *value* (truncated
table, replaced header, mid-body resync). It never calls a logging
facility; the transport decides what to log and how to redact (owner
decision N5) [P].

10.2 **One error type on the wire path.** Every failure to decode a
frame, header, table body or LL reply raises the single protocol error
type with a machine-readable `reason` string; arbitrary, hostile or
random bytes must never raise anything else (a property test of
"decode(any bytes) → message | diagnostic | protocol error only") [P].

10.3 **Round trips.** For every encoder there is a decoder and both are
pinned by vectors: framing header encode↔parse, table encode↔decode,
LL reply parse, timebase conversions. UUID wire order and printable
form are vector-pinned so a change in either must pass identical
vectors [P].

10.4 **Decode from a buffer view.** Table decoding must consume a
memory view without copying each record out first; the behaviour target
is a synthetic house of ≥ 5,000 states decoding without per-entry
copies (benchmark baseline recorded by R.3, no later regression) [P —
WP-R §5.5].

10.5 **Shapes stated twice** in this layer, each of which R.3 must
generate from one source or pin by a test (WP-R §5.3):

* the identifier 0–7 table (this spec §2.2 vs contract event mapping);
* the auth command-word set (§6.9 vs the auth state machine — one
  constant);
* the UUID printable formatter (§4.2 — one helper, used by every table);
* the epoch constants (§9 — one per base);
* the `LL` key-spelling dialect decision (§6 — one parse function);
* the secured-command wire grammar (auth spec §6 vs the fake server and
  corpus schema, WP-R contract-gate item CG-4 — the schema stays
  authoritative and the spec cites it);
* the keepalive cadence constants (§8.3 — transport reads them from one
  tuning module).

## Improvements (this layer, WP-R §5)

* **No logging in the protocol layer** (N5): decoders return
  diagnostics as values; §10.1 is the behaviour, the transport logs
  them.
* **Property-testable error contract**: §10.2's "arbitrary bytes raise
  nothing but the protocol error type" is written for `hypothesis`-style
  property tests over framing and all four tables (WP-R §5.4).
* **Round-trip contracts** for every encode/decode pair (§10.3), driven
  by `docs/spec/vectors/` rather than by any earlier known-answer test;
  these vectors *replace* every known-answer test produced by earlier
  tooling (the night report's finding that A.4's crypto vectors were
  generated inside the reference project's environment is closed here:
  §vectors were computed with system `openssl` and Python stdlib only —
  commands recorded in the R.2a report).
* **Zero-copy tables** (§10.4) with the ≥ 5,000-state benchmark as a
  hard behaviour target.
* **Strictness as spec**: header-replacement, body-overrun and
  unknown-identifier rules (§§2–3) replace the earlier tolerant shapes —
  trimming overruns, an `UNKNOWN` message type, and reading the estimated
  flag from bit 7 — each a documented deviation [P], each with the page
  it follows.
* **Duplication list** §10.5 is the R.3 generation/pinning checklist for
  this layer.
