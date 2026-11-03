# Controls behaviour specification — shared conventions

Part of WP-R R.2c (spec team): the behaviour an implementation must show
for every Loxone control type the library models, written so an implementer
who has never seen earlier code can rebuild the controls layer from these
files plus the clean inputs named in `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3.
Every rule carries a non-code source. "As before" never appears — the rule
is stated.

Family files: [lighting](lighting.md) · [inputs](inputs.md) ·
[shading](shading.md) · [access-security](access-security.md) ·
[intercom](intercom.md) · [climate](climate.md) ·
[ventilation](ventilation.md) · [daytimer](daytimer.md) ·
[energy](energy.md) · [audio](audio.md) · [weather](weather.md) ·
[system](system.md) · [irrigation](irrigation.md). Vectors:
`docs/spec/vectors/controls*.json`
(one file per group of families, §Vectors).

## Evidence tags

| Tag | Source |
|---|---|
| [D] | Loxone *Structure File* v17 (§Name, line range of the text export); *Structure File* v16 where the rule is older or the v16 spelling differs |
| [O] | a `LIVE-CHECKS.md` observation (`F#<n>` result, a dated live run such as “2026-09-13”, or a recorded shape cited there); the live-verified-semantics table of the `loxone-protocol` skill |
| [R] | a reverse-engineering note from the Config 17.2.8.28 binary analysis, named by file (`control-classes.md`, …) |
| [X] | another client's observed behaviour, read as a behaviour reference and never transcribed |
| [I] | inferred. Each [I] sits behind one named helper or constant so it is a one-line flip, and either has a `LC-<id>` entry in `LIVE-CHECKS.md` or is explicitly a specification decision (labelled "[S]", §Decisions) |

Line ranges cite the v17 text export committed nowhere — it lives in the
owner's document cache; §section names are the stable anchor, line numbers
are a convenience.

## Command construction

A command builder is a pure function: control state + arguments → the
**action segment**, final and escaped, as a string — or *no command* at
all when the builder decides there is nothing to send. The transport
prepends the `<uuidAction>` prefix and the
`jdev/sps/io/{uuidAction}/{action}` route (contract, `docs/contract.md`).

* **Escaping ownership.** The builder returns the **final, escaped**
  action segment; nothing downstream rewrites it. Concretely: *The
  transport inserts the controls builder's action segment verbatim and
  never re-escapes it; credential path segments follow auth §3.5.* [P —
  contract; mirrored in the transport spec §5.1] A transport-side
  blanket escaper would double-escape every family escaper below, and
  no escaper at all would leak `/` into the path — both were live
  defects of split ownership, so ownership sits in exactly one place
  per segment [S].
* Two families escape inside their builder and their rules **differ on
  purpose** — §Command construction states the ownership, the family
  files state the rule, each behind its own named helper and with its
  own live check:
  * TextInput escapes exactly `%`, `/`, `?`, `#` (percent first) and
    sends everything else raw, spaces and non-ASCII included — the
    value is stored and displayed verbatim, so a blanket encoding
    would store the percent noise as the text itself ([inputs.md]
    §TextInput; open half: **LC-A.9-5**);
  * the audio `tts` builder percent-encodes every character outside
    the RFC 3986 unreserved set (UTF-8, space → `%20`) because the
    text is re-parsed as a path segment by the firmware's URL split
    ([audio.md] §Commands; open half: **LC-A.12-4**).
* A builder that sends nothing returns *no command*, never an empty
  action string — `""` is itself a sendable segment (§Value reading
  rule 1) [S].
* Route and command words are case-insensitive on the wire; path *arguments*
  are not. Builders emit the camel-case spellings of the *Structure File*
  [O, `loxone-protocol` skill case rule].
* A `Code 200` reply proves nothing — an unknown command answers `Code 200`
  with `"0"`, identical to a real zero [O, `docs/contract.md`]. Confirm a
  write by reading a state back, and never rely on a reply to distinguish a
  command from a typo.

## Arguments out of range — one rule

Every numeric-or-id command argument belongs to one of two classes, and
the class alone decides the policy. (This replaces the older,
contradictory pair of "out-of-range arguments raise" / "builders clamp"
sentences; each family file tags its builders with the class, and no
builder may do both.)

* **Continuous scales** — percent, position, tilt, brightness, colour
  temperature, time spans — **clamp** to the documented domain before
  formatting. The wire value is always inside the domain the document
  states, and an explicit `0` survives the clamp as `0` (§Value reading
  rule 1, owner decision N7) [S].
* **Enumerations** — mode ids, mood ids, timer/scene ids, view words,
  table ids — **refuse** before sending with the machine word
  `argument_out_of_range`. A refused command never reaches the wire:
  an unknown or typo'd id is indistinguishable from success without a
  read-back [O], so the sender must not create needless ones [S].

Documented server-side clamping (e.g. the Dimmer position) is no reason
to relax the client-side check. Exact bounds are per family.

## Secured controls

A command to a control whose `isSecured` flag is set travels **only** on
the secured path (`docs/spec/auth.md` §6): the visualisation-password
hash is part of the *route* (`jdev/sps/ios/{secHash}/…`), never of the
action segment. `isSecured` means "whether or not the visualisation
password has to be entered for this control" [D §Controls mandatory
fields 497-498], and the model exposes it as `requires_code` [D].
**The builder output is the same; the route differs** — family builders
emit the identical action segment for secured and unsecured controls,
never see a password, and the secured/unsecured decision is a routing
fact the caller supplies [P — auth §6]. Refusing to build a *secured*
command when no password source exists is preferred over silently
sending it unsecured [S]. Where a visualisation password would enter the
contract's `Command` is an open contract question, recorded for the owner
(report WP-F.10, item S-54).

## Numbers on the wire

* Decimal arguments use the decimal **dot** and the shortest round-tripping
  decimal form: no exponent, no trailing `.0`, no float noise
  (`22.0` → `22`, `21.5` → `21.5`, `21.500000000000004` → `21.5`) [S];
  the document's own command examples use plain decimals
  (`default/8`, `moveToPosition/100`, `temp(100,4483)`) [D]. Whether every
  firmware accepts a dot regardless of the project locale — and the exact
  accepted separator inside `hsv(...)`/`temp(...)` command arguments — is
  unverified: **LC-R.2c-2**; one number-format helper per layer is the flip
  point.
* Percent arguments are decimal numbers, not `"75 %"` strings, and the
  string `"75"` on a *state* stream decodes as the number 75
  (§Value reading).

## Value reading (the truthiness rules)

These rules bind every family; each family file adds its concrete list.

1. *Missing* and *zero* are different facts. An absent optional state is
   `None` (no information — the consumer keeps its previous value); a
   streamed `0`, `0.0`, `"0"` or `""` is a value and decodes as such.
   Deciders test “was a value supplied?”, never truthiness. Owner decision
   N7: an explicit brightness of 0 % is sent as 0 % [S].
2. A boolean payload is a boolean; a number is a number. `true` is not the
   number 1 and `1` is not `true` where the distinction matters (colour
   decoders, `PlayState`): booleans are not numbers [S].
3. An unreadable value decodes to *no information*, never to a guess and
   never to zero [S] (the inverse of rule 7 of `AGENTS.md` applied to
   decoders).
4. Numeric strings decode as numbers (`"0"` is the number 0 — off, closed,
   stopped, as the state's table says) [D value tables + O, the historical
   mis-read of `"0"` as on is exactly what rules 1 and 4 prevent].

## Ranges and clamping

Command arguments follow §Arguments out of range — continuous scales
clamp (percent to 0–100, colour temperature to the picker's reported
range), enumerations refuse (mode ids to their table, view words to
their set). Reads clamp only where the scale is closed (position 0–1 →
open-percent); elsewhere an out-of-scale reading is reported, not
hidden [S]. Exact bounds are per family.

## Timestamp bases [D unless tagged]

| Base | Used by |
|---|---|
| seconds since 2009-01-01 00:00 UTC (Loxone epoch) | `override/{until}`, `startmodetimer`, IRCv2 `overrideEntries.start/end`, EnergyManager `activeUntil`/`minimumActiveUntil`, SpotPrice `cycleFrom/cycleUntil`, PV forecast timestamps |
| Unix seconds | Alarm `armedAt`/`nextLevelAt`/`startTime`; NFC history `ts`; PowerUnit `supplyTimeRemaining`; Ventilation `overwriteUntil`; message `ts`; Wallbox session stamps; SpotPrice forecasts `s`/`e`; PV forecast `t` |
| Unix **milliseconds** | NFC `codeDate`, `historyDate` [D §NFC Code Touch 3855-3861] |
| minutes since local midnight | Daytimer entry `from`/`to` [D §Daytimer] |
| seconds / minutes since midnight (per state — inconsistent in the document itself) | `globalStates.sunrise` (seconds) / `sunset` (minutes) [D, inconsistent; LC-A.8-2, LC-A.12-7] |
| raw `YYYYMMDDHHMMSS` text, no timezone documented | Intercom `lastBellEvents`, `lastBellTimestamp` [D §Intercom 3510-3513] |

Conversion lives in exactly one named helper per base; family specs name it.
The weather per-entry epoch is open (LC-A.3-3/LC-A.12-5).

## Credential-bearing fields

Never serialised, never logged, never delivered to subscribers — enforced
by one rule set shared with the structure layer:

* NFC `lastcode`, `lasttag`, `events`, and the raw tag id `lastid` [O,
  F#21 settled half; `lastid` shape O] — the access-history record keeps
  no text either: a history `description` may echo a typed code, so the
  parsed record carries none as a defensive policy [S; payload formats
  ride on F#21].
* Intercom secured details: stream/SIP `user`/`pass` exist only behind an
  explicit read of the control's `securedDetails` [D §Secured Details
  929-935]; they never enter `repr`/`str`, logs, or any serialisation
  [S, `docs/contract.md` decision 1]. `details.serialNo` (IntercomV2) is a
  device serial: redaction material [D §IntercomV2 3543]; no accessor.
* Project/room/user names and `miniserverTime` are personal text: redact
  before logs [S, `AGENTS.md` rule 2].

## Spec decisions and open flips

Rules tagged [S] are this specification's decisions, made visible: they
choose an intended behaviour where no external source dictates one, and
they are listed in each family's *Improvements*. Rules tagged [I] with an
`LC-` id are hardware questions; the named helper is the single flip point.
Four new live checks came out of writing these specs (and their WP-F.10
corrections): **LC-R.2c-1** (`dismv/{n}` argument polarity — the document
and the merged library disagree) and **LC-R.2c-2** (numeric and colour
argument format on the io command path), plus **LC-F.10-4** (does any named
analog state carry a no-value marker) and **LC-F.10-5** (which minute edges
a daytimer window covers). Three predecessor runs are restated under
*Settled* with ids **LC-F.10-1…3** so this spec can cite them.

## Vectors

`docs/spec/vectors/controls-lighting-inputs.json`,
`controls-shading-security-intercom.json`, `controls-climate.json`,
`controls-energy-audio-weather-system.json` share one shape:

```json
{"vectors_version": 1, "layer": "controls", "note": "...",
 "cases": [{"id": "...", "source": "[D §Jalousie 3789-3793]",
            "given": {...}, "expect": {...}}]}
```

`given` holds control type, state/action name and arguments; a case that
must fail carries `"error"` (a stable machine word) instead of `"expect"`.
A case may additionally carry a top-level `current` — prose only,
recording where today's merged builder differs from `expect` (a known
defect or an open LC question). It is never an expectation; runners
ignore unknown keys and never compare `current`. To keep that key
unambiguous, no `given` key is ever named `current` — the turn-on cases'
last-known-colour input is `last_color`. Any uuid a case carries uses
the Loxone printable form — 8-4-4-**16**, the last group eight bytes of
unbroken lowercase hex (protocol.md §4.2) — never the RFC 8-4-4-12
shape. JSON primitives only; bytes
lowercase hex; wire strings byte-exact inside `expect`. Every crisp rule — command strings, inversions, packing,
clamping edges (0, boundary, beyond), decode matrices, timestamp
conversions — has at least one case; expected values were computed from the
sources cited per case (computation commands: `docs/rework/reports/WP-R.2c.md`).

## Improvements

This file is the shared conventions document, not a family file; its
WP-R §5 items live in the rules themselves. §5.1: the explicit-0 rule
(owner decision N7) and the truthiness sweep are rules 1-4 of §Value
reading, applied per family in each family's *Improvements*. §5.3: the
pins the vectors enforce are listed per family. §5.4: the vectors are
language-neutral and shared with other client implementations — ids are
stable and never reused. §N6: frozen public names are pinned per family.
