# The specification — what is normative, what implements what

Status: **normative** (WP-R R.2/R.3, rework package WP-G.10). This file is the
first thing a WP-R R.3 implementer reads, and it is written *for* that reader:
every rule here is written so it can be followed literally, with no second
document open. It states precedence (§1), the module map (§2), and the vector
conventions (§3). It changes no behaviour and no signature: behaviour lives in
the sections it maps, signatures in `docs/contract.md` and the pending gate
list.

Read in this order: §1 (what binds), §2 (your row), §3 (how to read the
vectors), then your spec sections, then `docs/spec/contract-pending.md` for
every contract sentence your row touches.

## 1. Precedence (normative)

**P-1 [policy — WP-R §3, WP-G.10]** The normative inputs to an implementation
lane are exactly two sets of documents:

- `docs/spec/**` — behaviour: every rule the library must honour, with its
  evidence tag; and
- `docs/contract.md` plus `schema/` — the session contract: names, shapes,
  events, errors, versioning.

**P-2 [policy — WP-G.10]** Where those two disagree, or where `docs/contract.md`
is behind the spec, **the *Interim rule* of the matching section of
`docs/spec/contract-pending.md` binds**, and it binds until the owner rules on
that gate item. An interim rule is written to be buildable today: one
behaviour, one wording, no choice left open. A lane that follows an interim
rule is never wrong, whatever the owner rules later; a ruling changes the
*contract sentence*, and a lane that has to move because of a ruling is a lane
the queue re-dispatches, not a lane that guessed. Sections of
`docs/spec/contract-pending.md` marked **Applied** no longer override
`docs/contract.md`: there the contract states the ruling and binds.

**P-3 [policy — review T-5, WP-G.10]** `docs/protocol/`, `docs/controls/`,
`docs/structure.md` and `docs/testing/fake-miniserver.md` are **non-normative
history**. They predate `docs/spec/`, they still state defects the spec fixes
(a text message described as carrying no header, an undocumented animation
value, a sentinel described as a general "no reading" rule, a structure
download over HTTP that the spec says arrives on the websocket), and they
carry citations to the source an implementer must not open. **An implementer
never takes a rule from them — not a value, not a phrasing, not a "they surely
mean".** Where a spec section cites one of these paths for history, the
citation is provenance, not a source of rules [P].

**P-4 [policy — WP-R §5.2, RUN-R.3 step 1]** The interface an implementer keeps
is the committed snapshot `docs/provenance/interface/**`: it says which public
names exist and what they take, and `interface_check.py` enforces it. It is
**interface only** — it states no behaviour, and where its shape contradicts a
spec rule, the contradiction is itself a contract question: `interface_check.py`
fails on a removed public name, a changed signature, a changed dataclass
field, base or enum member, so the only authority to move any of those is a
ruling in `docs/spec/contract-pending.md` accepted by the owner (its
interface-conflict item CG-G10-12 *is* the snapshot-regeneration ruling the
runbook asks for). Silence in `contract-pending.md` means: keep the snapshot
as it is.

**P-5 [policy]** `LIVE-CHECKS.md`, `docs/corpus.md`, `tests/corpus/`, `schema/`,
`docs/rework/research/` and the Loxone documents keep the roles WP-R §3 gives
them. A rule tagged `[I]` is implemented behind the named helper the spec
names, with its live-check id, and never hardened into more than the spec says.

**P-6 [policy]** Nothing else is a source of rules: not `legacy/`, not any
reference project or installed package, not another worktree's `src/` or
`tests/`, not a git object read of a path the lane's `.r3-forbidden` lists, and
not this file's own wording where a mapped section states the behaviour — this
README maps, it does not restate.

## 2. Module map — spec section → implementing module → pinning vectors

The map has two halves with one key between them:

- **§2.1 vector groups**: one row per vector *group*, naming the vector file
  that pins it, the spec sections it pins and the module(s) that implement
  them. **Every file under `docs/spec/vectors/` is named exactly once in this
  table** — that is the orphan rule, and §2.3 is the check.
- **§2.2 section map**: one row per spec section, naming the implementing
  module and the group(s) that pin it. A section with no crisp wire answer
  names no group and says what pins it instead.

An implementation lane owns the row(s) its queue lane names
(`docs/rework/queue/RUN-R.3.md`); a module named here that no lane owns yet is
marked **[no lane row]** — the owner assigns it, a lane never takes it.

### 2.1 Vector groups — every vector file, exactly once

| Group | Vector file | Spec sections it pins | Implemented by |
|---|---|---|---|
| `framing` | `framing.json` | `protocol.md` §1 channels, §2 header, §3 framing state machine | `src/aioloxone/protocol/framing.py` |
| `tables` | `tables.json` | `protocol.md` §4 uuid wire order and printable form, §5 event tables (value/text/daytimer/weather bodies) | `src/aioloxone/protocol/tables.py` |
| `ll` | `ll.json` | `protocol.md` §6 LL reply dialects, §7 command words that never arrive | `src/aioloxone/protocol/ll.py` |
| `timebase` | `timebase.json` | `protocol.md` §9 timebase | `src/aioloxone/protocol/timebase.py` |
| `messages` | `messages.json` | `protocol.md` §3.6 message → contract event mapping | `src/aioloxone/protocol/messages.py` |
| `crypto` | `crypto.json` | `auth.md` §2 key exchange, §3 credential hashing, §7 encryption | `src/aioloxone/protocol/crypto.py` |
| `auth-commands` | `auth-commands.json` | `protocol.md` §6 and `auth.md` §1, §2.4a, §4, §6, §7.4 — command-word builders, client-identity formatting, reply routing | `src/aioloxone/protocol/commands.py` |
| `auth-machine` | `auth-machine.json` | `auth.md` §4 token lifecycle, §5 salts, §8 close codes, §9 secrecy | `src/aioloxone/protocol/auth.py` |
| `structure-parse` | `structure-parse.json` | `structure.md` §1 parsing contract, §3 section models, §9 typed view | `src/aioloxone/structure/parse.py` (types land in `model.py`) |
| `structure-firmware` | `structure-firmware.json` | `structure.md` §2 firmware normalisation (SR-2.1–SR-2.4) | `src/aioloxone/structure/firmware.py` |
| `structure-index` | `structure-index.json` | `structure.md` §4 controls, rooms, uuid index; §7 SR-7.1/SR-7.2 which states carry credentials | `src/aioloxone/structure/index.py` (the credential marks live in `model.py`) |
| `structure-units` | `structure-units.json` | `structure.md` §5 units, SR-5.1–SR-5.5 format parsing (including the temperature-unit decision) | `src/aioloxone/structure/units.py` |
| `cfmt-render` | `cfmt-render.json` | `structure.md` §5 units, SR-5.7–SR-5.8 rendering | `src/aioloxone/structure/units.py` |
| `structure-locks` | `structure-locks.json` | `structure.md` §6 locks and restrictions (SR-6.1–SR-6.5) | `src/aioloxone/structure/locks.py` |
| `structure-diff` | `structure-diff.json` | `structure.md` §8 structure diff (SR-8.1–SR-8.4) | `src/aioloxone/structure/diff.py` |
| `transport` | `transport.json` | `transport.md` §2 addresses/schemes/ports/cloud adoption/probe, §3.5 the initial-tables predicate, §5.3 the secured queue, §7 the close-code policy | `src/aioloxone/transport/` (address, session and supervisor modules) |
| `controls-lighting-inputs` | `controls-lighting-inputs.json` | `controls/README.md` shared conventions + `controls/lighting.md`, `controls/inputs.md` | `src/aioloxone/controls/lighting.py`, `src/aioloxone/controls/inputs.py`, `src/aioloxone/controls/_shared.py` |
| `controls-climate` | `controls-climate.json` | `controls/README.md` + `controls/climate.md`, `controls/ventilation.md`, `controls/daytimer.md` | `src/aioloxone/controls/climate.py`, `src/aioloxone/controls/daytimer.py`, `src/aioloxone/controls/_shared.py` |
| `controls-shading-security-intercom` | `controls-shading-security-intercom.json` | `controls/README.md` + `controls/shading.md`, `controls/access-security.md`, `controls/intercom.md` | `src/aioloxone/controls/shading.py`, `src/aioloxone/controls/security.py`, `src/aioloxone/controls/intercom.py`, `src/aioloxone/controls/_shared.py` |
| `controls-energy-audio-weather-system` | `controls-energy-audio-weather-system.json` | `controls/README.md` + `controls/energy.md`, `controls/audio.md`, `controls/weather.md`, `controls/system.md` | `src/aioloxone/controls/energy.py`, `src/aioloxone/controls/media.py`, `src/aioloxone/controls/weather.py`, `src/aioloxone/controls/system.py`, `src/aioloxone/controls/_shared.py` |
| `controls-irrigation` | `controls-irrigation.json` | `controls/README.md` + `controls/irrigation.md` | `src/aioloxone/controls/irrigation.py` *(new)* **[no lane row]** — proposed: `controls-shading` gains it; the registration line in `controls/__init__.py` stays with `controls-lighting` |

### 2.2 Section map — every spec section, its module, its pins

| Spec | Section | Implemented by | Pinned by |
|---|---|---|---|
| `protocol.md` | §1–§3 channels, header, framing state machine | `src/aioloxone/protocol/framing.py` | group `framing` |
| `protocol.md` | §4–§5 uuids on the wire, event tables | `src/aioloxone/protocol/tables.py` | group `tables` |
| `protocol.md` | §6–§7 LL reply dialects, never-arriving command words | `src/aioloxone/protocol/ll.py` | group `ll` |
| `protocol.md` | §8 keepalive (liveness messages, cadence words) | `src/aioloxone/protocol/const.py` (cadence constants), `src/aioloxone/protocol/messages.py` (frame → message mapping) | group `messages` (the frame → message mapping); cadence words stay the fake's conformance cases (`testing.md` §9) |
| `protocol.md` | §9 timebase | `src/aioloxone/protocol/timebase.py` | group `timebase` |
| `protocol.md` | §10 single sources and error discipline (one error type on the wire path, `reason` strings) | `src/aioloxone/errors.py` (the classes), `src/aioloxone/protocol/**` (the raising discipline) | *(no vector of its own — the failure cases inside `framing`, `ll`, `tables`, `timebase` are its pins)* |
| `protocol.md` §6 + `auth.md` §1/§2.4a/§4/§6/§7.4 | command-word builders, client-identity formatting, reply routing | `src/aioloxone/protocol/commands.py` | group `auth-commands`; `messages.json` when WP-G.11 adds it |
| `auth.md` | §2–§3, §7 key exchange, hashing, encryption | `src/aioloxone/protocol/crypto.py` | group `crypto` |
| `auth.md` | §4–§6, §8–§9 token lifecycle, salts, secured commands, close codes, secrecy | `src/aioloxone/protocol/auth.py` | group `auth-machine` (builders: group `auth-commands`) — the `auth` lane row names `crypto` and `auth-commands` only: see the queue correction in the WP-G.10 report |
| `structure.md` | §1 parsing contract | `src/aioloxone/structure/parse.py` | group `structure-parse` |
| `structure.md` | §2 firmware normalisation | `src/aioloxone/structure/firmware.py` | group `structure-firmware` |
| `structure.md` | §3 section models, §9 typed view | `src/aioloxone/structure/model.py` | group `structure-parse` |
| `structure.md` | §4 controls, rooms, uuid index | `src/aioloxone/structure/index.py` | group `structure-index` |
| `structure.md` | §5 units and `cfmt` | `src/aioloxone/structure/units.py` | groups `structure-units`, `cfmt-render` |
| `structure.md` | §6 locks and restrictions | `src/aioloxone/structure/locks.py` | group `structure-locks` |
| `structure.md` | §7 credential safety (the model's marks) | `src/aioloxone/structure/model.py` | group `structure-index` |
| `structure.md` | §7.6 the redaction hook (`PERSONAL_FIELDS`, `redacted_payload`, `redact=`) | `src/aioloxone/redaction.py` *(new)* | *(no vector — the `contract` lane's tests; gate item CG-G10-6)* |
| `structure.md` | §8 structure diff | `src/aioloxone/structure/diff.py` | group `structure-diff` |
| `transport.md` | §2 addresses, schemes, ports, cloud adoption, probe | `src/aioloxone/transport/` — the address module | group `transport` (`url-*`, `dyndns-*`, `remote-*`, `probe-*`) |
| `transport.md` | §3 bootstrap and pass order (§3.5's predicate), §4 reply routing, §5 command path (§5.3 secured queue, §5.7 reader-side reads) | `src/aioloxone/transport/` — the session module, plus `src/aioloxone/contract.py` (the `MiniserverSession` protocol, `Command`, `CommandResult`) | group `transport` (`secured-*`, `initial-*`); reply shapes are group `ll` |
| `transport.md` | §6 liveness, §7 reconnection/back-off/close-code policy, §8 token persistence | `src/aioloxone/transport/` — the supervisor module | group `transport` (`close-*`) |
| `transport.md` | §9 diagnostics, logging and redaction at the log boundary | `src/aioloxone/transport/` + `src/aioloxone/redaction.py` | *(no vector — a code rule with tests)* |
| `controls/README.md` | every shared convention (command construction, the two argument classes, secured controls, numbers, truthiness, ranges, timestamp bases, credential fields) | `src/aioloxone/controls/_shared.py` + each family module | *(no group of its own — the shared shapes are pinned inside the five `controls-*` groups)*; no lane row names this file today: see the queue correction |
| `controls/lighting.md`, `controls/inputs.md` | lighting and input families | `src/aioloxone/controls/lighting.py`, `src/aioloxone/controls/inputs.py` | group `controls-lighting-inputs` |
| `controls/climate.md`, `controls/ventilation.md`, `controls/daytimer.md` | climate, ventilation, daytimer | `src/aioloxone/controls/climate.py`, `src/aioloxone/controls/daytimer.py` | group `controls-climate` |
| `controls/shading.md`, `controls/access-security.md`, `controls/intercom.md` | shading, access/security, intercom | `src/aioloxone/controls/shading.py`, `src/aioloxone/controls/security.py`, `src/aioloxone/controls/intercom.py` | group `controls-shading-security-intercom` |
| `controls/energy.md`, `controls/audio.md`, `controls/weather.md`, `controls/system.md` | energy, audio, weather, system | `src/aioloxone/controls/energy.py`, `src/aioloxone/controls/media.py`, `src/aioloxone/controls/weather.py`, `src/aioloxone/controls/system.py` | group `controls-energy-audio-weather-system` |
| `controls/irrigation.md` | the irrigation family | `src/aioloxone/controls/irrigation.py` *(new)* | group `controls-irrigation` |
| `testing.md` | §1–§7 the shipped kit: fake Miniserver, encoding, corpus replay, fixtures, pytest plugin | `src/aioloxone/testing/` (`server.py`, `encoding.py`, `corpus.py`, `replay.py`, `structures.py`, `pytest_plugin.py`) | *(no group — the kit's own tests; per-layer vectors stay per layer, §9)* |
| `testing.md` | §8 the harness (`MiniserverHarness`, `run_harness`) | `src/aioloxone/testing/harness.py` *(new)*, re-exported from `aioloxone.testing`; the `miniserver_harness` fixture and its `miniserver_client_session` fixture stay in `pytest_plugin.py`, and `server.py` never imports the client (`testing.md` §8.5, §8.6 — owner ruling 2026-11-11, GAP-13) | *(no group — harness tests)*; **the harness needs a client session no other row builds** (§8.2, §8.4: `client_session=` is required), so it follows the transport row: see the queue correction |
| `docs/contract.md` + `schema/` | the session contract: types, events, errors, serialisation | `src/aioloxone/contract.py`, `src/aioloxone/errors.py`, `src/aioloxone/__init__.py` (exports) | *(no group — `tests/test_contract.py`, `tests/test_errors.py`, the schema mirror)* |

### 2.3 The orphan check (checked, not asserted)

Every file under `docs/spec/vectors/` is named exactly once in §2.1, and every
file named there exists. One command, recorded with its output in the WP-G.10
report:

```bash
python3 - <<'PY'
import pathlib, re
rows = [ln.split("|") for ln in pathlib.Path("docs/spec/README.md").read_text().splitlines()
        if ln.startswith("| `")]
files = [c[2].strip().strip("`") for c in rows
         if len(c) > 3 and c[2].strip().strip("`").endswith(".json")]   # the §2.1 vector-file column
on_disk = {p.name for p in pathlib.Path("docs/spec/vectors").glob("*.json")}
print("files named in 2.1:", len(files))
print("vectors on disk:", len(on_disk))
print("unmapped:", sorted(on_disk - set(files)))
print("named but absent:", sorted(set(files) - on_disk))
print("named twice:", sorted({f for f in files if files.count(f) > 1}))
PY
```

It must print `files named in 2.1: 21`, `vectors on disk: 21`, `unmapped: []`,
`named but absent: []`, `named twice: []`. Adding a vector file without adding
it to exactly one §2.1 row is a queue defect, and this is how a reviewer
proves it.

## 3. Vector conventions (normative for every `docs/spec/vectors/*.json`)

**V-1 [policy — review T-80]** A case has the shape
`{"id", "source", "given", "expect"}`, plus the optional `current` key (§V-5).
`source` is the spec section (with its evidence tag) the case follows; `given`
is input only; `expect` is the *only* expectation.

**V-2 [policy — T-80]** A failure expectation is `"expect": {"error":
"<word>"}` — one machine-readable word, and the word is the refusal word its
spec section names, never a prose sentence. Where a call partly succeeds, the
partial failures are `"errors"` **inside `expect`**, next to the successes it
still reports. Today **seven** cases put the failure in the wrong place: six
carry `error` at the *top level* of the case (`ctl-cl-019`, `ctl-en-008`,
`ctl-au-008`, `ctl-sy-010`, `ctl-sy-012`, `ctl-lt-025`), and
`controls-irrigation.json`'s `ctl-ir-007` carries a top-level `errors`
**beside** `expect` instead of inside it. They are history, the owning lane
migrates them when it first loads the file, and no new vector file adds a
fourth spelling [P].

**V-3 [policy]** `expect.error` names the *behaviour*, never a host language's
exception class. Which class a word surfaces as is the contract's business,
and `docs/spec/contract-pending.md` **CG-G10-8** is the single mapping for the
words that have no contract class yet (`argument_out_of_range`,
`no_such_command`, `not_xml`, `not_an_object`, the configuration words). A
vector stays language-neutral [P].

**V-4 [policy]** Numbers, byte strings and timestamps in a vector are derived
from the cited document or computed with general tooling (stdlib `struct`,
`datetime`, `hashlib`, `openssl`), exactly as each file's `note` records; a
value is never copied from an implementation, and a `source` that cites only
an implementation is a defect [P — WP-R §3].

**V-5 [policy]** `current` keys are **prose about the shipped build, never an
expectation**: they say what the pre-rewrite library did where the spec rules
differently, so a reviewer can see the intended delta. A test never asserts a
`current` value. `current` exists to be retired: once R.3 has rebuilt the
layer it describes nothing true, and the lane that rebuilds the family deletes
the key (the spec rule and `expect` are the durable record) [P].

**V-6 [policy]** Wire byte strings in a vector are complete frames or exact
record bodies as the spec section assembles them, and hex/base64 spellings
follow the file's `note`. Synthetic hosts, serials, names and uuids only —
AGENTS rule 2 applies to vectors exactly as to fixtures [P].
