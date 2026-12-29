# The conformance corpus format (v1)

A corpus entry is one synthetic Miniserver session in a
language-neutral shape: raw wire frames, the decoded events a conforming
implementation must produce, and the wire form each command call must
encode to. The Python library and loxstudio's Go codec both run the same
corpus in CI, so protocol semantics converge across implementations
without sharing a runtime (R3c §4, plan H1). Work packages A.3 (framing),
A.4 (crypto/auth) and A.5 (fake Miniserver) produce and consume entries;
A.16 runs the suite as acceptance.

**The corpus is synthetic only** (owner decision 2026-12-06). A recording
of real hardware is never committed, not even anonymised: the one recorded
entry, `house-2026-11-11`, is retired with 0.1.1 (owner patch 51 of
WP-P.11d) and `session-synthetic` — hand-built from the spec in the shape a
recording has — takes its place. `tests/corpus/test_session_synthetic.py`
refuses any other recorded entry. The schema keeps its `"recorded"` source
value so that a recording made for local use still validates on the
machine that made it.

The normative shape is [`schema/corpus-v1.json`](../schema/corpus-v1.json)
(JSON Schema 2020-12). The reference loader is
[`aioloxone.testing.corpus`](../src/aioloxone/testing/corpus.py) (stdlib
only; schema validation lives in the test suite so the library carries no
validation dependency).

## Layout

```
tests/corpus/<name>/
  meta.json          required   entry identity and provenance
  structure.json     optional   anonymised LoxAPP3 subset
  frames.jsonl       required   the wire, one JSON object per line
  expected.jsonl     optional   decoded events in contract shape
  commands.jsonl     optional   command calls and their wire form
```

The layout is flat. The release gate rejects nested payloads in both the
sdist and the wheel. An entry's `meta.json` covers only its own files.

`tests/test_corpus_schema.py` validates **every** directory under
`tests/corpus/` against the schema and through the loader; run it on a
local recording too, before you share it.
Directories starting with `_` are scratch space and skipped.

### `meta.json`

| Field | Meaning |
|---|---|
| `schema` | corpus format version, currently `1` |
| `source` | `"synthetic"` (hand-built from the documents) — the only value committed here; `"recorded"` (real device, anonymised) is what `aioloxone record` writes for local use |
| `firmware`, `generation` | required for `recorded`, `null` allowed for synthetic |
| `date` | capture or build date, `YYYY-MM-DD` |
| `redaction` | `{tool, version}`; for `recorded` this is the A.15 anonymiser |
| `evidence` | `"D"` (layouts from the v17 documents) or `"O"` (observed on hardware) — the evidence tags of skill `loxone-protocol` |
| `notes` | what the entry pins down |

Secrets never enter an entry (AGENTS.md rule 2): no password, token,
hash, NFC code, real serial, MAC, IP, hostname or project/room/user name.

### `frames.jsonl` — the wire

One line per **logical** message (header and payload of one binary
message recorded together, even though a real websocket delivers them as
two messages [D]; a replayer re-splits them):

```json
{"t": 0.0, "dir": "in", "kind": "binary", "header_b64": "AwIAABgAAAA=", "payload_b64": "AO7/…"}
{"t": 0.5, "dir": "out", "kind": "text", "text": "jdev/sys/getkey2/{user}"}
```

- `t` — seconds since the session start of the entry (ordering, not wall
  time).
- `dir` — `"in"` from the Miniserver, `"out"` sent by the client.
- `kind` — `"text"` (a websocket text message, field `text`) or
  `"binary"` (field `header_b64` — the 8-byte header: `0x03`, identifier,
  two reserved bytes, payload length uint32 LE [D] — plus `payload_b64`,
  absent when empty, as for the keepalive reply or the out-of-service
  header).

The `commands.jsonl` wire form replaces a secret hash with the literal
`{hash}` placeholder; a recorded command hash is a secret.

### `expected.jsonl` — what a conforming decoder must emit

One line per event, in delivery order, in the shapes of
`schema/contract-v1.json` with a `"type"` tag:

```json
{"type": "state", "uuid": "…", "value": 23.5}
{"type": "text_state", "uuid": "…", "icon_uuid": "…", "text": "…"}
```

`"state"` is corpus-only (it is what `subscribe(uuid, …)` delivers; the
`confirmed` flag is implied true once the initial tables are applied);
every other tag is a contract event type. `uuid`/`value` are inline for
`state`.

### `commands.jsonl` — the command encoder's half

```json
{"call": {"uuid": "…", "action": "on", "verify": null},
 "wire": "jdev/sps/io/<uuid>/on", "secured": false}
```

Wire forms are recorded with **encryption off** (`enableencryption=0`)
so the path is readable; secured commands use
`jdev/sps/ios/{hash}/<uuid>/<action>`.

## The shipped sample

`tests/corpus/sample-minimal/` is synthetic (`evidence: "D"`): one
value-table frame (identifier 2, 24-byte entry: UUID + float64), one
text-table frame (identifier 3: UUID + icon UUID + uint32 length + UTF-8
padded to 4) and one keepalive reply (identifier 6, empty payload),
hand-built from the *Communicating with the Miniserver* v17.0 layouts
(R4 §2.7). UUIDs on the wire use Loxone's byte order — `Data1` uint32
LE, `Data2`/`Data3` uint16 LE, `Data4` raw — which is
`uuid.UUID(bytes_le=…)`; in string form it is Loxone's `8-4-4-16`
(spelling), the last eight bytes as 16 hex digits [D].

## The shipped table and framing entries (WP-A.3)

Beyond the sample, `tests/corpus/` carries eight synthetic entries built
from the same v16.0 layouts (`docs/protocol/framing.md`):
`framing-estimated`, `framing-keepalive`, `framing-out-of-service`,
`ll-dialects`, `tables-value-basic`, `tables-text-alignment`,
`tables-daytimer` and `tables-weather`. Every binary frame carries the
full 8-byte header in `header_b64` (the loader rejects anything else).
`aioloxone.testing.replay.decode_frames` feeds an entry through
`aioloxone.protocol.framing.FrameDecoder` both as the strict two-message
wire form (header frame, then body — what a real socket delivers) and as
the single logical frame recorded here; both must yield the same
messages, and `expected.jsonl` the listed events (`tests/corpus/
test_a3_framing_tables.py`).

## What `aioloxone record` writes — for local use only (WP-A.15)

A recording stays on the machine that made it. It never becomes a corpus
entry here; this section describes the entry format the recorder writes so
that its owner can replay it locally or share it by their own choice.
The anonymiser is a **best-effort** tool: it lowers what a recording gives
away and refuses to write what its self-check recognises, but it cannot
prove that nothing identifying is left (its known limits are listed below
and in `aioloxone.anonymise`).

`aioloxone record` (see [`docs/cli.md`](cli.md)) writes a `recorded` entry:
`meta.json` (`evidence: "O"`, the firmware and generation, `redaction`
naming `aioloxone.anonymise` and its version), `structure.json` and
`frames.jsonl`. It writes no `expected.jsonl`: the events a conforming
decoder must produce are derived from the frames by the conformance suite
(A.16), not written by the same decoder that would be judged.

What the recorder keeps of the wire, from `enablebinstatusupdate` on: the
Miniserver's event tables and header-only frames, and the client's
`keepalive` and `jdev/sps/enablebinstatusupdate` lines. Text replies (auth
replies carry keys and tokens) — every identifier-0 message, whatever
websocket type carried its body — encrypted or hashed commands and files are
dropped and counted in `notes`. A fake built with `from_corpus` replays the
inbound frames after its own `enablebinstatusupdate` reply (testing §6.1).

Before anything touches the disk, the structure and every frame pass the
anonymiser (`aioloxone.anonymise.Anonymiser`) and every payload passes the
one redaction hook (CG-3): personal fields of `structure.json` read
`[redacted]`, and control `details` blocks are left out — by the anonymiser
itself and again by the hook, which never serialises a whole-document block.
The anonymiser walks the structure by a schema of the structure spec
(`docs/rework/design/P.11c-anonymiser-schema.md`): a key the spec does not
describe at that place is removed with its value, at any depth; a value is
kept only in its documented kind (a uuid remapped, a protocol word from its
documented set, a number in its documented range, a format, a unit, a
custom icon `Icons/<uuid>.png`), names and free text become pseudonyms, and
a state name stays only when a state table of the controls spec lists it
for the control's type — never a command word or a detail field (any other
reads `Key …`); a list binding, a credential state and a free-text state
never keep their values, whatever other name shares their uuid. Event-table values of states the
spec does not document read `0` or a pseudonym, and coordinate-shaped text
becomes a pseudonym wherever it is written. Location states (`sunrise`,
`sunset`, `miniserverTime`, …) read `0` in the event tables, because with
the recording date they place the house. The anonymiser's self-check then
refuses to write if any original, unreviewed value or location value
survived. The `redaction.version` in `meta.json` names the anonymiser
version that wrote the entry; entries written before version 2 predate
both rules, entries written before version 3 predate the per-record
number rule, the documented-form checks, the wider location names and the
coordinate rule (WP-P.11b), entries written before version 4 predate
the schema (WP-P.11c), and entries written before version 5 predate the
state-table rule, the per-binding state roles, the bounded format rule and
the trusted firmware version (WP-P.11d).

Known limits — the review must look for these, because the anonymiser
does not: a value-table number of a documented state is kept as it is (a
coordinate or a code stored there survives); a short number with an
allowed unit or a clock time is kept as a documented state's text; a
longitude written with a `W` hemisphere letter and no degree sign reads as
watts; names the structure never defines, postal addresses, licence
plates, spelled-out e-mail addresses and tokens inside kept text are not
recognised; the weather forecast is kept (owner ruling 2026-12-06).

Whoever made a recording reviews it with
[`scripts/record-checklist.md`](../scripts/record-checklist.md) before
sharing it. It is not committed here.

## Converting loxstudio's fixtures (owner decision D19) — superseded

Superseded by the owner decision of 2026-12-06: the corpus is synthetic
only, so loxstudio's captures of the owner's house are not converted into
it. The mapping below is kept as a description of the format, not as a
plan.

loxstudio holds Go codec fixtures captured on fw 17.0.3.31 (private
repository, owner's house): `initial-value-table.bin`,
`single-value-update.bin`, `weather-1entry.bin`, `enable-reply.json`,
`structure-sanitized.json`. They are **not** copied here (privacy and
licence). Mapping onto this format:

| loxstudio file | corpus equivalent | does not fit |
|---|---|---|
| `*-table.bin` / `*-update.bin` | one `binary` frame each: split the 8-byte header into `header_b64`, the rest into `payload_b64`, `dir: "in"` | no `t` (single messages have no session time — use `0.0`) |
| `weather-1entry.bin` | as above; expected line `{"type": "weather", …}` | the per-entry `timestamp` epoch is unverified (verification debt 4) — `expected.jsonl` must keep `timestamp_raw` |
| `enable-reply.json` | a `text` frame with the LL reply | none |
| `structure-sanitized.json` | `structure.json` | run it through `aioloxone.anonymise.Anonymiser.structure` and the recorder's redaction hook, then review it with `scripts/record-checklist.md` |

Per D19 the conversion happens only after the owner reviews the
anonymised diff. The owner's question: *may the A.15 anonymiser convert
the loxstudio captures into this public corpus format, and does the
review of the anonymised diff happen per entry or once for the batch?*
