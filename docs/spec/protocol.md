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
message** or a **binary message** [D v16 p. 18–19]. **Every message the
Miniserver sends — binary *or* text — is preceded by its own 8-byte
binary message header** (section 2): "messages sent by the Miniserver
are always prequeled by a binary message that contains a MessageHeader"
[D v16 p. 19], and for text messages Loxone added the header
deliberately, "in order to stay consistent in our application
protocol" [D v16 p. 21]. Under header identifier 0 a text message is a
command reply; a text message that is a **file** (the structure file and
other JSON/XML files, "are sent as Text-Messages too") is commonly read
as arriving under identifier 1 — but that pairing is **not documented**
and is a policy reading of this spec (§2.2, [I], **LC-F.8-1**): the
document's own identifier table names 1 "Binary File" [D v16 p. 20], and
p. 21/p. 24 read as the *frame type* (text vs binary), not the
identifier, separating text-content files from binary ones. Loxone's
own web client treats a text frame that does **not** follow a pending
header as an error and delivers a text frame under that header's type
[X `vendor/WebSocketWrapper.js` `onmessage`]. Sections 3, 6 and 7 say
what each message form then means.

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
| 0 | text message (LL command reply) | yes — the body is the next **text** frame (§3.2); a **binary** frame under this identifier is decoded as text (§3.2, §3.4) [P] |
| 1 | file (structure file, config, images) | yes — a **binary** file (e.g. a PNG icon) arrives under this identifier as a binary frame [D v16 p. 20: the table names 1 "Binary File"; D p. 24: the header "will indicate that it's a binary file"]. That a file with **text** content (`LoxAPP3.json`, an SVG) arrives under identifier **1** as a text frame — rather than under identifier 0 like every other text message — is **[I]**, not [D]: p. 21 ("files with text-content … will be delivered as a text-message") and p. 24 ("If it's an Text-Message, then it's an SVG … otherwise it's a PNG and the Message-Header will indicate that it's a binary file") read as the *frame type* telling the two apart while the identifier table keeps 1 for binary files; no allowed source pins the identifier a text file carries. The rule that closes the gap is §3.5's file-answer rule: while a file request is outstanding, a text body under identifier **0 or 1** completes it. Observation anchor: **LC-F.8-1** (which identifier firmware answers `data/LoxAPP3.json` under; unobserved here) |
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
when the pending estimated length happens to equal 8 [D + P]. A frame
that is **not** header-shaped arriving under an estimated pending header
means the promised exact header never came — §3.2 gives that rule.

## 3. The framing state machine

The decoder has two states. `AWAIT_HEADER` (also the resynchronised
state) and `AWAIT_BODY(header, collected)` [P]. The rules:

3.1 In `AWAIT_HEADER`:

* a binary message of exactly 8 bytes that parses (2.3) is a header;
  identifiers 5 and 6 emit their message immediately (no body); others
  move to `AWAIT_BODY` [D v16 p. 19–20], **except** that an **exact**
  header (estimated bit clear) with `nLen = 0` and identifier 0–4 or 7
  completes immediately as an empty message — an empty text reply, an
  empty file, an empty table — and the decoder stays in `AWAIT_HEADER`;
  it never enters `AWAIT_BODY` for a zero-length body [X —
  `vendor/WebSocketWrapper.js` resolves a zero-length header at once
  rather than waiting; + P — the alternative strands the decoder until
  the next header arrives and turns it into a spurious replacement,
  losing the empty message];
* a binary message longer than 8 bytes whose first byte is `0x03` is the
  logical corpus frame: parse bytes 0–7 as the header, treat the rest as
  initial body bytes, continue collecting across later binary messages
  until the declared length is reached — this is the **split-body
  concatenation** rule [O corpus + P];
* a **text message** that arrives while no header is pending is
  delivered as a reply (section 6) [P — tolerance]: on the wire a text
  message always follows a header (§1.1), so this case exists for the
  corpus's logical form (§1.2) and for long-run observation tolerance,
  not as a wire rule;
* a binary message of exactly **one byte** is handed to subscribers as
  a decoded text reply (3.4) rather than dropped [P, section 3.4];
* any other binary message — longer than 8 bytes without the `0x03`
  opening, or otherwise unclassifiable — is a protocol error
  `body-without-header`: the stream position is unknown and the decoder
  refuses to guess [P].

3.2 In `AWAIT_BODY`, the rules are consulted in this order:

* under an **estimated** pending header, a frame that starts like a
  header (≥ 8 bytes, opening `0x03`) replaces it, its tail becoming the
  start of the new body (§2.5) [D + P];
* under an **estimated** pending header, a frame that is **not**
  header-shaped means the exact header promised by [D v16 p. 20] never
  arrived: if the frame's byte length **equals** the estimated length it
  **is** the payload — the message completes and the decoder emits the
  diagnostic value `estimated-without-exact`; **any other length**
  cannot be trusted, so the decoder emits the resync diagnostic value,
  drops the pending header and re-enters `AWAIT_HEADER` [X —
  `vendor/WebSocketWrapper.js` accepts a payload directly after an
  estimated header only when the sizes are exactly equal, and only ever
  as a single frame; + LC-A.3-1 — estimated headers are unobserved in
  this repository]. A **text** frame under a pending identifier 0 or 1
  is still governed by the text rule below (it completes and, on a
  length difference, yields `text-length-mismatch`) — that combination
  is a **[P] choice of this library, not [X]**: the web client's size
  gate compares the estimated length against the payload's binary
  `byteLength`, which a text frame does not carry, so [X] treats a text
  frame after an estimated header as an error rather than accepting it;
  LC-A.3-1 stays the anchor (estimated headers are unobserved here);
* a **text** message under a pending header with identifier **0 or 1**
  **is the body**: it completes the message regardless of its UTF-8 byte
  length and the decoder returns to `AWAIT_HEADER`. Under identifier 0
  it completes as a text reply (section 6); under identifier 1 as a text
  file (§1.1, §3.5). When the text's UTF-8 byte length differs from the
  declared `nLen` the message is still delivered and the decoder emits
  the diagnostic value `text-length-mismatch` (declared length, actual
  byte count) — it never raises on the mismatch and never logs in this
  layer (§10.1) [D v16 p. 21 + X — `vendor/WebSocketWrapper.js`
  delivers a text frame under the pending header's type (0 → command
  reply, 1 → file) and checks no length for text frames];
* under a pending header with identifier **0**, a **binary** frame is
  body data for a text message: it is collected by the ordinary append
  rule below and, when the message completes, its bytes are decoded with
  the §3.4 fallback (UTF-8 when that succeeds, otherwise latin-1) and
  delivered as a text reply [P — decision of this library, taken because
  the frame type carries no meaning under identifier 0 and no record
  shows firmware behaviour here];
* under an **exact** pending header, a frame longer than 8 bytes that
  merely *starts* with `0x03` is body data, not a header — only a
  standalone exact header may interrupt an exact pending body [P];
* a standalone exact header (exactly 8 bytes, parses) while a body is
  pending: under an **estimated** header it replaces per 2.5; under an
  **exact** header it also replaces the pending header, and the decoder
  must produce a diagnostic value (replaced type, collected/declared
  byte counts) — never log from inside the protocol layer (N5) [P].
  A body interrupted this way is abandoned; its partial bytes are
  dropped;
* a binary message not starting with `0x03` is appended to the body;
  once the collected length reaches the declared length the message
  completes and the decoder returns to `AWAIT_HEADER`;
* if the collected body **overruns** the declared length, that is a
  protocol error `body-overrun` — the stream is desynchronised and the
  transport must reconnect rather than the decoder silently dropping the
  extra bytes [P, deliberate deviation from the tolerant alternative of
  trimming to length];
* a **text** message under a pending header with identifier **2, 3, 4
  or 7** must not be misread as body content: the decoder drops the
  pending body **and** the text message, emits the resync diagnostic
  value and re-enters `AWAIT_HEADER` [P]. Event bodies are binary [O —
  the fw-17 stream carries no text bodies]; the rule is a
  resynchronisation policy, not a hardware claim. (A text frame that
  arrives while no body is pending is handled by §3.1.)

3.2.1 **Per-state decision table** (normative; every row is pinned by a
`vectors/framing.json` case, named in brackets; the earlier prose of
§3.1/§3.2 stays the *why*, this table is the *what* and is the single
lookup R.3 implements [P — WP-G.11 T-65/T-68: the decisions previously
lived partly in prose and partly in a vector note]:

| state | pending header | frame | decision |
|---|---|---|---|
| AWAIT_HEADER | – | binary, exactly 8 B, parses | header: id 5/6 emit immediately; exact + `nLen = 0` + id 0–4/7 completes empty in-state; else → AWAIT_BODY [`stream-split-form`, `stream-exact-header-0-empty-text-reply`, `stream-exact-header-1-empty-text-file`, `stream-exact-header-2-empty-value-table`, `stream-exact-header-3-empty-text-table`, `stream-exact-header-4-empty-daytimer-table`, `stream-exact-header-7-empty-weather-table`, `stream-keepalive-no-payload`, `stream-out-of-service-no-payload`] |
| AWAIT_HEADER | – | binary, > 8 B, first byte `0x03` | logical corpus frame: parse 0–7 as header, rest is initial body [`stream-concat-form-equals-split`] |
| AWAIT_HEADER | – | binary, exactly 1 B | deliver decoded text reply per §3.4 [`stream-single-byte-frame-latin1`] |
| AWAIT_HEADER | – | text | deliver as `text_reply` (§3.1 tolerance) [`stream-text-without-header-is-reply`] |
| AWAIT_HEADER | – | binary, > 8 B, no `0x03` opening, or other | raise `body-without-header` [`stream-body-without-header`] |
| AWAIT_BODY | estimated | binary ≥ 8 B starting `0x03` | replace pending header; tail = body start [`stream-estimated-header-replaced`, `stream-estimated-header-replaced-by-longer-frame`] |
| AWAIT_BODY | estimated | frame not header-shaped, length == estimated `nLen` | complete as payload + `estimated-without-exact` [`stream-estimated-without-exact-equal-length`] |
| AWAIT_BODY | estimated | frame not header-shaped, other length | resync diagnostic, drop pending header [`stream-estimated-without-exact-different-length`] |
| AWAIT_BODY | id 0 or 1, any flag | **text** | body: completes as `text_reply`/`text_file`; UTF-8 length ≠ `nLen` → `text-length-mismatch`, still delivered [`stream-header-0-text-reply`, `stream-header-1-text-file`, `stream-header-0-text-length-mismatch`, `stream-estimated-id-1-text-file-mismatch`] |
| AWAIT_BODY | id 0, exact | binary | collect as body; on completion decode per §3.4 [`stream-header-0-binary-body-latin1`] |
| AWAIT_BODY | exact, `nLen` not yet reached | standalone 8 B parseable header (including when `nLen = 8` — a header-shaped 8-byte frame is a header, never the last body bytes) | replace pending header, abandon partial body, `header-replaced` [`stream-exact-header-replaces-pending-body`, `stream-nlen8-body-interrupted-by-header-shaped-frame`] |
| AWAIT_BODY | exact | binary > 8 B merely starting `0x03` | body data, append [`stream-body-starting-like-header-is-data`] |
| AWAIT_BODY | any | binary append reaches `nLen` | complete message → AWAIT_HEADER [`stream-split-body-two-chunks`] |
| AWAIT_BODY | any | binary append exceeds `nLen` | raise `body-overrun` [`stream-body-overrun`] |
| AWAIT_BODY | id 2/3/4/7 | text | drop pending body AND frame, resync diagnostic [`stream-text-mid-body-resyncs`] |

3.3 Truncated tables are not framing errors. A *complete* body whose
table content is shorter than its last record requires is handled by
section 5's truncation rule, not by the state machine.

3.4 **Single-byte binary frames.** The client behaviour is a tolerance,
not a hardware claim [P]: when a binary frame of one byte (not a header)
does arrive, the decoder must deliver it to subscribers as text, decoded
UTF-8 when that succeeds and otherwise **latin-1**, which maps every
byte and therefore never raises. Whether firmware ever sends such frames
is *not recorded in this repository*: the only public report of
non-conforming small/text payloads of this class is externally reported,
not captured in this repository (raw control characters inside JSON
reply strings, reported long before this project existed), and long-run
observation of the fw-17 stream for framing anomalies — such frames
included — is the open **F#9**. The helper is one function,
`decode_frame_text(bytes | str) -> str`.

3.5 **Message kinds out of the framer.** The completed messages the
decoder yields are `text_reply` (identifier 0), `text_file` and
`binary_file` (identifier 1, by frame type per §2.2), `value_table`,
`text_table`, `daytimer_table`, `weather_table`, `keepalive` and
`out_of_service` [D v16 p. 20 + P naming]. A `text_reply` goes to the
LL parser of section 6 and from there to command correlation; a
`text_file` or `binary_file` goes to whoever asked for the file (the
structure-file download and icon downloads live above this layer) —
never to the LL parser and never to state subscribers [P].

**File-answer rule [I — LC-F.8-1, added by WP-G.11 T-24]:** while a file
request is outstanding, a text body that the framer completed under
header identifier **0 or 1** satisfies it — the requester accepts both
`text_file` and `text_reply` as the file's content. Necessity: §2.2
shows the document does not pin which identifier a *text-content* file
carries (p. 20 names 1 "Binary File"; p. 21/24 separate text from binary
by *frame type*), so a client that insists on identifier 1 hangs if a
firmware generation answers `data/LoxAPP3.json` under identifier 0, and
a fake that only ever sends identifier 1 cannot tell that answer apart
from a guess. The framer itself stays identifier-faithful and emits what
the header says; only the outstanding file request widens what it
accepts, and it never parses the body as LL [P]. **LC-F.8-1** observes
the identifier firmware really uses (its Fail branch is widened
accordingly); the matching fake knob belongs to the test kit (G.12 owns
`testing.md`). Framing vectors pin the two framer outputs this rule
pairs: `stream-header-0-text-reply` (id 0) and
`stream-header-1-text-file` (id 1).

3.6 **From message to contract event** (normative; pinned by
`vectors/messages.json`, one case per row — WP-G.11 T-17).
`messages.to_contract_events(message)` maps each completed message; the
`Message` carrier names are §3.5's kinds plus `TextFile` (§10.6):

| framer message | contract event(s) | mapping | evidence |
|---|---|---|---|
| `value_table` entry | `StateValue(value, ts, confirmed=True)` per entry, in table order | `value` verbatim; `ts` is the transport's receive instant injected by the caller (never vector-pinned); `confirmed=True` because the Miniserver reported it on the event stream (contract guarantee: confirmed is never set from a command reply) | [D v16 p. 21 + P contract v1 `StateValue.confirmed`] |
| `text_table` entry | `TextStateEvent(uuid, icon_uuid, text)` — **and no parallel `StateValue`** | **decision [P]**: the text stream has no float semantics; fabricating `0.0`/`1.0` would pose as a numeric state, and consumers read text from `TextStateEvent` | [D v16 p. 21–22 + P this package's decision on the open question] |
| `daytimer_table` record | `DaytimerEvent(uuid, default_value, entries)` | minutes pass through raw (0–1440 domain, §9.4); rendering is the caller's minutes helper | [D v16 p. 22 + P] |
| `weather_table` record | `WeatherEvent(uuid, last_update, entries)` | the raw `last_update_seconds_2009_utc` integer becomes an **aware UTC `datetime`** via the single 2009-UTC helper (§9); per-entry `timestamp_raw` stays raw (epoch unverified, LC-A.3-3) | [D v16 p. 22 + I LC-A.3-3 + P] |
| `out_of_service` (id 5) | `OutOfService` | exactly one event; reconnect policy lives above | [D v16 p. 20 + P contract v1] |
| `text_reply` (id 0) | none | command traffic, §6/§6.9 | [P contract v1] |
| `text_file` / `binary_file` (id 1) | none | goes to the requester only (§3.5) | [P contract v1] |
| `keepalive` (id 6) | none | liveness only (§8.2) | [D v16 p. 20, 32 + P] |

**Field-name map (vector key → decoded dataclass field → contract
event field).** The vectors use wire-shaped keys; the snapshot
dataclasses and contract events use these names — a lane must not
invent a third set:

| vector key | decoded dataclass field | contract event field |
|---|---|---|
| value entry `value` | `StateEntry.value` | `StateValue.value` |
| text entry `icon_uuid`, `text` | `TextEntry.icon_uuid`, `.text` | `TextStateEvent.icon_uuid`, `.text` |
| daytimer record `entries` (the timers list) | `DaytimerTableEntry.timers` | `DaytimerEvent.entries` |
| weather record `entries` (the forecast list) | `WeatherTableEntry.forecasts` | `WeatherEvent.entries` |
| weather record `last_update_seconds_2009_utc` (integer, wire shape) | `WeatherTableEntry.last_update` (aware UTC `datetime`) | `WeatherEvent.last_update` |
| weather entry `timestamp_raw` | kept raw, same name | kept raw, same name |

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
fields explicitly, or in Python build the value with the **little-endian
constructor** — `UUID(bytes_le=raw16)` (the wire's `Data1/Data2/Data3`
are little-endian; the default `UUID(bytes=...)` reads them big-endian
and misprints them — `Data4` itself is taken raw by both and is *not*
byte-swapped: the earlier claim that a generic fields accessor swaps
`Data4` was wrong, corrected by WP-G.11 T-66) — then print the Loxone
form from the canonical string as `str(u)[:23] + str(u)[24:]` (drop the
fourth dash). UUID *comparison* is case-insensitive and *printing* is
lower-case, mirroring the structure spec's SR-4.3 rule for structure-file
ids (that section is the owner of the rule; this sentence mirrors it so
the protocol lane needs no second reading) [P].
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
  characters;
* a record whose declared **text bytes are all present** is emitted even
  when the body ends inside that record's final pad: the decoder emits
  the complete record, then the diagnostic value `text-pad-short`
  naming the shortfall, and stops reading further records from that body
  [X — `modules/BinaryEvent.js` `readTextEvents` keeps the text it has
  already read when the buffer runs out mid-pad; + P — no evidence shows
  firmware ever omits the final pad, so this is a robustness rule, not a
  hardware claim; contrast §5.6, where the *text bytes themselves* are
  short and the record is dropped].

Cross-check: Loxone's own web client skips exactly
`ceil4(textLength) − textLength` bytes after the text
(`loxone/lxcommunicator`, `modules/BinaryEvent.js`, `readTextEvents`)
[X].

5.3 **Daytimer table** (id 4) [D v16 p. 22]: per record
`uuid(16) + float64 defaultValue + int32 count`, then `count ×` a
24-byte entry `{int32 mode, int32 from, int32 to, int32 needActivate,
float64 value}`. `count` (`nrEntries`) is a **signed** int32 [D v16
p. 22]. `from`/`to` are **minutes since (local) midnight**
[D v16 p. 22]. A record therefore consumes `28 + 24 × count` bytes from
its start — a **negative** `count` is not a record size and must never
be used to advance the cursor; §5.6's count rule handles it. Analog
daytimers carry a value per entry; digital daytimers use entry presence
as "on" [D v16 p. 22]. Whether firmware 17 emits identifier 4 in exactly
this layout is unobserved (no capture of id 4 exists anywhere; the table
was never decoded by any earlier client in this lineage) — **LC-A.3-2**
[D→O pending].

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

5.6 **Truncated and negative-count records.** When the body ends inside
a record — fewer than a full record's bytes, a text body shorter than
its declared padded length (but see §5.2: a record whose *text* is
complete with only the pad cut off is kept), or a declared `count` the
remaining bytes cannot carry — the decoder emits every *complete* record
before the break, emits one truncation diagnostic value naming the table
and the shortfall, and does **not** raise [P — robustness stance of this
library: a partially decodable table is still evidence]. A **negative**
`count` (`nrEntries` is a signed int32 [D v16 p. 22–23], so one can
arrive) is treated the same way and never as a record size: the decoder
emits the complete records before it, emits one truncation diagnostic
naming the table, stops decoding that body at the offending record, and
keeps the earlier records — it does **not** wrap, negate or otherwise
reinterpret a negative count, because a naive `28 + 24 × count` cursor
arithmetic would misalign every following record [P — signedness is the
documented fact [D v16 p. 22–23]; treating a negative count as a
truncation is this library's stated handling]. Whether firmware ever
truncates mid-table or sends a negative count is not claimed either way;
the rule exists so that neither can corrupt the stream. R.3 must keep
the diagnostic as a returned value (N5), not a log call.

## 6. Text messages: the LL reply dialects

Text messages carry the replies to commands. On the wire each such
message follows an exact header with identifier 0 (§1.1, §3.2); this
section parses the *content* of a text message, whichever rule of
section 3 handed it over. One sans-I/O parse function must accept
**all** of the following and return a typed result [O — fw-17 algebra,
shapes pinned by the corpus entry `ll-dialects`]:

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

6.4 **Bare JSON string** — a text message whose entire content is a
single JSON string (not an `LL` envelope) is a distinct parseable shape:
the raw string itself. `parse_ll` returns it and the named helper
`ll_value_shape(reply)` — a function **over `parse_ll`'s result**, not a
second text parser (§10.6) — names the shape so the auth state machine
*can* consume a token delivered this way, and the string is a secret
when it is a token (auth spec section on secrecy). **Evidence status:** the claim that firmware
answers `authwithtoken` with this bare-string shape is **[I]**, not [O]:
the recorded fw-17 LL algebra does not list the shape (research
document 04 §2.8), the RE notes and live captures do not show it, and
Loxone's own web client reads the `authwithtoken` reply as an **`LL`
envelope whose object value carries `tokenRights`** (read into a
permission in `modules/WebSocket.js` `_authWithToken`) and consumes the
same object value's `validUntil` field in its token store
(`modules/TokenHandler.js`) [X] — i.e. the *documented/[X]* success
shape is an `LL` envelope (§6.2 family), not a bare string. R.3
keeps `ll_value_shape` able to classify the bare-string shape (it is a
legal JSON document and must not raise `ll-unparsable`), but the auth
state machine must be able to consume the `LL`-envelope-with-object
shape as the expected `authwithtoken` success, and the bare-string
success path sits behind the live check **LC-F.6-1**: one redacted
`authwithtoken` reply, recording only its envelope shape and value type.

6.5 **HTML error page** — an unknown *route* answers HTML containing
`<errorcode>404</errorcode>` (and siblings). Recognition is one named
helper, `recognise_html_error(text) -> HtmlError | None` (§10.6): it
recognises the error-code element case-insensitively and reports the
number, or 0 when the page carries none [O]. Note the algebra:
`<errorcode>404` (no `LL`) = unknown **route**; `LL Code 404` = known
route, unknown **command** [O].

6.5a **The dialect name set** (WP-G.11 T-26). A *dialect* is exactly one
cell of **key spelling (`Code` | `code`) × value type (string | object)**
for enveloped replies, plus the three envelope-less shapes. Seven names,
lower-snake-case, and **this list is the one vocabulary** shared by
`vectors/ll.json`, `vectors/auth-machine.json` and the LC-F.6-1 text
(dated note appended there):

| name | cell | section | evidence |
|---|---|---|---|
| `upper_code_string` | `Code` + string | §6.1 | [O] |
| `upper_code_object` | `Code` + object | §6.2 family | token commands answer the object value in this spelling [X + P — shape pinned synthetically, `vectors/ll.json` `upper-code-object-token-auth-shape`] |
| `lower_code_string` | `code` + string | §6.2 family | never recorded here; pinned synthetically (`vectors/ll.json` `lower-code-string`) [P] |
| `lower_code_object` | `code` + object | §6.2 | [O] |
| `bare_json` | envelope-less document | §6.3 | [O] |
| `bare_json_string` | envelope-less JSON string | §6.4 | classification only, no observation [I] |
| `html_error` | HTML error page | §6.5 | [O] |

The three spellings the snapshot's `Dialect` lacks are additive enum
members (§10.6). `Code` arriving as the *string* `"404"` inside an
otherwise-upper envelope is a value-encoding variation of
`upper_code_string`, not an eighth dialect — pinned by
`vectors/ll.json` `upper-code-404-string` [P].

6.5b **A value that is neither a string nor an object** (owner ruling
2026-11-07). An enveloped reply whose `value` is a number, a boolean, an
array or `null` is a valid reply when its control and code are valid: the
value is carried through unchanged, never coerced to a string and never
reported as `ll-unparsable`. For the dialect matrix it counts as the
non-object cell of its key spelling (`upper_code_string` or
`lower_code_string`), so the vocabulary stays the seven names above. The
fake Miniserver's slot-list probe answers an array value this way [R:
owner ruling, no observation].

6.6 Raw control characters inside JSON string values must be tolerated
by the parser: firmware replies of this class are **externally reported,
not captured in this repository** (an external defect tracker predating
this project; no capture of one exists here) [P — tolerance policy of
this library]. The parse must not reject such a reply; it decodes it.

6.7 **Decidability is about the content, not the addressability**
(WP-G.11 T-25 — this section applies to the classification itself;
routing of what has no `LL` envelope is the rule below). A text message
that matches **none** of the §6.1–§6.5 shapes is a protocol error
(`ll-unparsable`) [P; §10.6 rules it a raise of the single protocol error
type]. Within an `LL` **envelope**, a reply with neither a usable
`control` nor a code is unparsable too [P]. A bare JSON document, a bare
JSON string and an HTML error body, by contrast, are *decidable* and
carry **no control word** — control-word routing can never deliver them,
and §6.3/§6.4/§6.5 must not be read as requiring one.

**Envelope-less routing [P, built on X].** An envelope-less reply
resolves the **oldest outstanding command** on the socket — the reply
belongs to whoever has been waiting longest, because the library only
ever lets one such command be outstanding at a time. Rationale: Loxone's
own web client keeps exactly **one** request in flight and hands every
arriving text body to it (`modules/WebSocket.js` `send`: the first
command becomes the single current request, every other command queues,
and the reply resolves that one regardless of its shape — there is no
control-word lookup on its side at all); a client that **serialises**
the commands able to produce an envelope-less reply therefore needs no
invention of a correlation key [X + P]. The auth commands able to answer
envelope-less (`authwithtoken` is the known member, §6.4) are serialised
end-to-end — request out, reply in, next — and an HTML error body
resolves its outstanding command through the §6.5 recogniser rather
than waiting for the command's timeout [P]. The queue half of this
sentence is **transport spec §4.2's**, mirrored there by WP-G.12; the
machine-side half (auth commands never overlap) is auth spec §7.4a's.

6.8 The reply's `control` field echoes the addressed route as a
**path**, and the echo **drops the leading `j`** of the sent command:
commands may start with `jdev/` or `dev/`, and the document states the
answer "will contain 'dev' instead of 'jdev'" [D v16 p. 13]. Loxone's
own web client documents and parses replies whose `control` carries the
route without the `j` (its reply-handling and manual-recovery examples
show `dev/sps/version` and `dev/sps/listcmds`) [X,
`modules/WebSocket.js`], and the reverse-engineering live captures show
the `dev/` echo and never a `jdev/` one: a recount of the
`20261018-transport-auth` captures under the `loxone-mac` Config
reverse-engineering record that WP-R §3 allow-lists finds **8**
`dev/`-prefixed echoes among the captured responses, **0** `jdev/`
echoes, with all sent paths carrying `jdev/` (shapes and counts cited,
contents not copied here) [R].
This repository's corpus entry `ll-dialects` is **synthetic** — its
`meta.json` says `"source": "synthetic"`, hand-built — so its `jdev/`
echo is an unobserved hand-authored spelling, **not** an observation that
contradicts the `dev/` rule [R + D; the corpus entry's `[O]` evidence tag
is a misstatement the testing lane, which owns `tests/corpus/`, should
correct]. The normative rule is prefix-agnostic: reply routing
(`command_word_of_control`, auth spec §7.4) never depends on the presence
or absence of a leading `j`, on the route prefix, or on an optional
`salt/<hex>/` envelope [P]. **Outbound the library sends `jdev/` only**
[P]: `dev/` is the spelling of the deprecated XML interface [D v16
p. 13], and a `dev/` echo is therefore inbound-only material, never a
template for what this client writes. Should the spelling ever matter to
a consumer, that is a new live check, not a folk rule. Command words and
routes are case-insensitive; path *arguments* are case-sensitive [O].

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
Identifiers 0 (text reply), 1 (file — text or binary) and 6 (keepalive)
are transport-level and produce no consumer-facing state events [D + P —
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
| Seconds since **1.1.2009** — the document does **not** say the base is UTC for the token field; the **UTC reading is [I]** and **LC-G.11-1** settles it | sign not stated by the document for this field; read as the unsigned count of seconds it describes (§9.3) | token `validUntil` [D v16 p. 30 wording, **I** on the timezone] |
| Seconds since **2009-01-01 00:00 UTC**, **unsigned** | unsigned only — there is no pre-2009 reading of a weather timestamp | weather `lastUpdate` [D v16 p. 22] |
| Seconds since 2009 in **Miniserver-local** time | both signs | v1-era binary statistics stream — pointer only, and the rule lives where the statistics block is modelled: `structure.md` SR-2.5 and its time-base list ([D Structure File v17 p. 19, BinaryFormat]), not in this file and not in a controls family file |
| Unix seconds | positive | Alarm `armedAt`, Ventilation `overwriteUntil`, StatisticV2 and other control payloads — *control semantics*, owned by the controls spec |
| Unix milliseconds | positive | NFC `historyDate`, `codeDate` — controls spec |
| Seconds since midnight, local | | `globalStates.sunrise` [D, Structure File v17] |
| **Minutes** since midnight, local (the page says "since midnight"; the local reading is this spec's, as with `sunrise`) | | daytimer entries [D v16 p. 22]; `globalStates.sunset` is documented in minutes and thereby **contradicts** `sunrise`'s seconds [D, inconsistent] — open check `LC-A.8-2` / `LC-A.12-7` |

9.1 The two epoch directions must not be confused. A 2009-based field
read as a **signed** int32 reaches its ceiling at
`2009-01-01T00:00:00Z + (2^31 − 1) s = 2077-01-19T03:14:07Z` (vector
`from-2009-int32-ceiling`); `lastUpdate`'s **uint32** at
`2009-01-01T00:00:00Z + (2^32 − 1) s = 2145-02-07T06:28:15Z` (vector
`from-2009-uint32-ceiling`); a Unix-based int32 field overflows in 2038.
The helper therefore accepts the full unsigned range for the 2009 base —
it does not stop at the int32 line — while the *statistics* base
(`structure.md` SR-2.5) genuinely has both signs. The weather per-entry
`timestamp` epoch is unresolved and LC-A.3-3 decides it [I, helper
`weather_entry_time()`; the vector family `weather-entry-time-*` pins
the raw value passing through the helper, not an epoch reading].

9.2 Every base gets exactly one named, tested conversion helper per
consumer (2009-UTC ↔ aware datetime; minutes-since-midnight ↔
time-of-day), and the vectors in `vectors/timebase.json` pin them at
fixed instants, both directions, including `0` (the epoch itself) and a
pre-epoch negative value [P].

9.3 `validUntil`-style 2009-second fields arrive as **unsigned or
signed integers depending on the reply**; parse as the field's declared
width and sign-extend only where the base table above declares the
direction signed (today: only the statistics-stream base) [P]. The
2009-UTC helper accepts the whole unsigned range (§9.1) rather than
rejecting values above the int32 line — a device configured with a far
future clock must produce a far-future `datetime`, not an error [P].

9.4 The **minutes-since-midnight** helper **pair** — named in §10.6:
`minutes_to_time_of_day(minutes) -> str` (forward) and
`time_of_day_to_minutes(text) -> int` (reverse) — owns the daytimer
`from`/`to` domain (§5.3): a **closed domain of 0–1440 inclusive**, where
**1440 is the end of the day**, not the next day's `00:00` [P — the sibling controls spec
delegates the minutes domain to this section (its "Window bounds"
paragraph in `controls/daytimer.md` points here as the rule instead of
restating a bound), and that spec's window tiling — `to` exclusive, per
the same paragraph — needs an end-of-day bound that no `00:00` in the
domain can express; this rule fixes that domain's rendering and its
reverse].

* **Forward (minutes → time-of-day string):** `0` → `00:00`, `480` →
  `08:00`, `1439` → `23:59`, and `1440` → **`24:00`** — a distinct
  printed form from `00:00`, because a `to` bound of 1440 means "up to
  and including the last instant of this day", which `00:00` would
  misread as the start of the day [P; the `24:00` rendering is the
  recommendation this package adopts, ISO-8601's own end-of-day form].
* **Reverse (time-of-day string → minutes):** the same helper parses
  `HH:MM` back to minutes: `00:00` → `0`, `08:00` → `480`, `23:59` →
  `1439`, and `24:00` → `1440`. Both directions are vector-pinned in
  `vectors/timebase.json` [P].
* **Out of domain — raised, never wrapped:** a value `< 0` or `> 1440`
  (e.g. `-1`, `1441`), on either side of the pair, is **not** wrapped
  modulo 1440 and **not** clamped; the helper **raises the single
  protocol error type** (§10.2) with reason `minutes-out-of-range`,
  naming the offending value [P — §10.6 rules it a raise: an out-of
  domain input yields *no* rendering to carry a diagnostic alongside, so
  there is nothing to survive; and a caller that passes `-1` has a bug
  the raise surfaces]. Wrapping would silently move a daytimer band to
  the wrong hour. `vectors/timebase.json` pins `-1`, `1441` and `24:01`
  as raising, not rendering.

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

* the identifier 0–7 table (§2.2) and the framer's message-kind set
  (§3.5) — one source: the identifier table states each identifier's
  body type once (including identifier 1's text-vs-binary frame rule and
  identifier 0's text/binary-as-text rule), and the §3.5 kinds, the §3
  state machine and the contract event mapping must all be generated
  from it, never restated;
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

10.6 **Public surface named by this file** (WP-G.11 T-23). Every name
below is what the protocol layer exposes *beyond* the interface
snapshot: each is **additive under CG-5** (WP-G.10's contract-gate list
carries the gate item; this spec cites the id and changes no contract).
Modules are named where the symbol will live; the mapping to existing
snapshot names is stated so a reviewer can see that nothing here renames
or removes a public symbol.

| Name | Module | What it is | Against the snapshot |
|---|---|---|---|
| `ProtocolDiagnostic(reason: str, subject: str, detail: Mapping[str, str \| int])` | `aioloxone/protocol/diagnostics.py` | the structured *value* §10.1 speaks of: what was survived, by which helper (`subject`), with redaction-safe detail — never a log call, never a raised exception | new module, additive; the snapshot has no diagnostic carrier |
| `TextFile(text: str)` | `aioloxone/protocol/messages.py` | an identifier-1 answer whose body is **text** (§2.2, §3.5) — a file, not a text reply: `TextReply` stays "reply to a text command", `BinaryFile` stays "file whose bytes are not text" | new member of the `Message` union, additive (consumers match the union exhaustively — CG-5's additive-union rule) |
| `Dialect.BARE_JSON_STRING`, `Dialect.UPPER_CODE_OBJECT`, `Dialect.LOWER_CODE_STRING` | `aioloxone/protocol/ll.py` | the three §6.2 matrix cells the snapshot's four-member `Dialect` lacks (`bare_json_string` = §6.4's token shape; the two cross-product spellings pinned by `vectors/ll.json`) | additive enum members; existing member values keep their wire text |
| `ll_value_shape(reply: ParsedReply) -> str` | `aioloxone/protocol/ll.py` | the **classifier over `parse_ll`'s result** that names the shape `LC-F.6-1` must observe (e.g. `ll-object`, `bare-json-string`); it classifies and never raises — unparsable text already raised inside `parse_ll` (§6.7) | new function, additive; auth spec §4.5 is its only consumer |
| `recognise_html_error(text: str) -> HtmlError \| None` | `aioloxone/protocol/ll.py` | the single §6.5 recogniser named there; `parse_ll` calls it, the transport may call it on a resolving body (§6.7) | new function, additive; `HtmlError` itself is in the snapshot |
| `minutes_to_time_of_day(minutes: int) -> str` / `time_of_day_to_minutes(text: str) -> int` | `aioloxone/protocol/timebase.py` | the §9.4 minutes-since-midnight pair, closed domain 0–1440, `24:00` round trip, raise on out-of-domain | new pair, additive; the 2009 pair of the snapshot keeps its names |
| `weather_entry_time(seconds: int) -> datetime` | `aioloxone/protocol/timebase.py` | the named [I] helper of §9.1 whose epoch belief **LC-A.3-3** settles; a single switch-point | new function, additive |

**Diagnostic and reason names — the single canonical list** (moved here
from the vector notes per T-65; vector notes reference this section).
Each name is ruled **raise** (the single protocol error type of §10.2,
carrying the `reason` string) or **value** (a `ProtocolDiagnostic` the
layer survives and returns):

* **Raise:** `header-length`, `header-byte-0`, `header-identifier`,
  `body-without-header`, `body-overrun` (frame/header discipline — a
  stream this decoder cannot trust yields no message to carry a value
  alongside), `oversize-message` (the declared or accumulated logical body
  exceeds the websocket ceiling), `ll-unparsable` (§6.7), `minutes-out-of-range` (§9.4, both
  directions), `unroutable-control` (auth spec §7.4 step 5),
  `fenc-reply-unusable` (auth spec §7.7), `public-key-not-spki`
  (auth spec §2.3 — the SPKI loader refusing a non-SPKI wrapper).
* **Value:** `header-replaced`, `mid-body-resync`,
  `estimated-without-exact`, `text-length-mismatch` (framer survives,
  §3.2), `truncated-table:value`, `truncated-table:text`,
  `truncated-table:daytimer`, `truncated-table:weather` (§5 — complete
  records still arrive), `text-pad-short` (§5.2: a text record whose NUL
  padding runs short keeps its text — the name this package adds to the
  list).

The split rule is one sentence: **if the layer can still produce the
object the frame promised, it is a value; if it cannot, it is a raise**
[P]. Every name above is pinned by a case in `vectors/framing.json`,
`vectors/tables.json`, `vectors/ll.json` or `vectors/timebase.json`
under the same string.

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
