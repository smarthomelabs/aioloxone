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
  [O, `loxone-protocol` skill case rule]. The one shared exception: uuid
  arguments compare case-insensitively while other path arguments (user
  names, free text) are case-sensitive — the case rule of
  `docs/spec/structure.md` SR-4.3, mirrored here verbatim because a
  controls builder that lower-cased a text argument or case-folded a mood
  id would contradict it [P — cross-lane pointer].
* **Registration (which file adds a type to the registry).** Each family
  module registers its own type names through the registry hook the shared
  module exposes (`_shared.py`): importing the family module is what makes
  its types resolvable, and no lane ever edits another lane's file to add
  a line. This replaces the older shape where one file listed every type
  — under that shape an irrigation or ventilation change had to edit the
  lighting lane's file. A family with no wave-2 row yet (irrigation) gets
  the same rule the moment its row exists; the assignment itself is the
  owner's (G.10's proposed lane rows) [S — cross-lane rule, mirrors
  `docs/spec/structure.md`'s module-ownership discipline].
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
  temperature, hue, time spans — **clamp** to the documented domain before
  formatting. The wire value is always inside the domain the document
  states, and an explicit `0` survives the clamp as `0` (§Value reading
  rule 1, owner decision N7) [S]. A family names its own domain
  per builder (brightness and percent 0–100, hue 0–360 — §Colour
  domains in [lighting](lighting.md), colour temperature into the
  picker's reported range, comfort tolerance 0.5–3.0 — every
  command argument in every family file carries its class and domain).
* **Enumerations** — mode ids, mood ids, timer/scene ids, view words,
  table ids — **refuse** before sending with the machine word
  `argument_out_of_range`. A refused command never reaches the wire:
  an unknown or typo'd id is indistinguishable from success without a
  read-back [O], so the sender must not create needless ones [S].
* **Durations are whole seconds, and a fraction refuses.** Every
  duration argument in a command path — `time/`, `presence/`,
  `deactivate/`, `setTimer/`, `starttimer/`, `startpause/`,
  `setoverride/`'s first slot, `startOverride/`, `servicemode/`, the
  irrigation spans — is an **integral** number of seconds: a fraction,
  `nan`, either infinity, a boolean and anything that is not a number
  refuse with `argument_out_of_range`, and nothing is rounded or
  truncated into the value that happens to fit. A *documented* floor
  still clamps: a negative span means its own zero (`setTimer/0` is the
  stop form, `startpause/0` the cleared pause). [P — the older flat
  "time spans clamp and keep their fraction" sentence had no spelling of
  an integral requirement, and the two families that did refuse
  (irrigation, SmokeAlarm) were carried as an exception; the rule is now
  the layer's, recorded for the owner with refusal adopted as the
  decision.] Counting ids follow the same shape rule and refuse rather
  than clamp. A favourite id is a positive whole number, so
  `playZoneFav/0` refuses [P — the protocol names `playZoneFav/{id}`
  and leaves the starting id unspecified, D §Music Server Zone Gen. 2
  1657; the floor of 1 is this library's policy, finding P.11b-3].

Documented server-side clamping (e.g. the Dimmer position) is no reason
to relax the client-side check — **except where the server-side clamp
makes the client's own value unreachable**: a Dimmer `{pos}` argument
below the circuit's minimum is raised to the minimum by the firmware, so
the library expresses an explicit 0 % as the documented `off` command
instead ([lighting](lighting.md) §Dimmer). Exact bounds are per family.

## Secured controls

A command to a control whose `isSecured` flag is set travels **only** on
the secured path (`docs/spec/auth.md` §6): the visualisation-password
hash is part of the *route* (`jdev/sps/ios/{secHash}/…`), never of the
action segment. `isSecured` means "whether or not the visualisation
password has to be entered for this control" [D §Controls mandatory
fields 497-498], and the model exposes it as `requires_code` [D].
**The builder output is the same; the route differs** — family builders
emit the identical action segment for secured and unsecured controls and
**never see a code**: no builder takes a password, a hash or a salt
argument. Ownership is one pair of session operations
[P — contract-pending gate item **CG-G10-4**; its interim rule is
binding here until the owner rules]:

* `secured_command(cmd, code)` is the **only** secured write. It runs
  the secured-command queue (`docs/spec/transport.md` §5.3 and §5.7;
  `docs/spec/auth.md` §6 is its only rule set); a wrong visualisation
  code raises `LoxoneSecuredCodeError`, and a queue that does not
  release inside its timeout raises `LoxoneTimeoutError` — the timeout
  row covers secured-queue expiry.
* The ordinary `command()` on a control whose `isSecured` is set raises
  **`LoxoneUnsupportedError(reason="secured-control")` before anything
  is sent** — it never rides the `io` route and there is no "caller
  supplies the routing" variant. The refusing party is the session's
  command path — not the builder, not the consumer.
* Where a visualisation password would enter the contract's `Command`:
  it does not — `Command` stays code-free, the code is a `str` argument
  of `secured_command` only and never enters a log, `repr` or result
  [CG-G10-4; `docs/spec/transport.md` §5.7].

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

## Bit bases — one default for "Bit n" lists

*Structure File* v17 numbers mask members as "Bit n"/"N Bit" and never
states the base. The document's **own convention decides**: its one
worked example — the IRCv2 custom-temperature flag — calls it the
"5th bit", prints the value 0x10, and counts the permission bits as
"Bit 6"/"Bit 7" with the printed binaries again only reachable from 1
[SF v17 §IRC Daytimer v2 L2398-2411]. So:

* **Default: a 1-based "N Bit"/"Bit n" list with no bit 0 decodes
  `1 << (N − 1)`.** Applies wherever the document counts from 1: the
  PowerUnit `deviceInfo` and `fuse` masks ("Bit 1: Backup-Mode active",
  "Bit 1: Fuse for Output 1" [SF v17 §PowerUnit 6285-6296, 6274-6281]),
  the LoadManager `lockedLoads`/`statusLoads` ("First Bit → First Load"
  [SF v17 §LoadManager 4292-4322]) and the IRCv2 `capabilities` /
  `possibleCapabilities` ("1 Bit = Active Heat possible" …
  [SF v17 §IRCv2 3029-3036, 3193-3200]).
* The reading stays [I] per family until hardware answers — **one
  question, one id: LC-A.12-2**, whose one read-only report from any one
  of the four mask families settles all of them. The alternative
  (`1 << N`) remains the single flip, one decode site per mask.
* A list that is **not** 1-based (values named 0/1/2, like the audio
  `volumeModes`) keeps its own documented reading and its own entry
  (LC-A.12-4); it does not inherit this default.

## Refusal words → exceptions (one mapping, all families)

Every machine word this spec's builders and readers refuse with maps to
exactly one exception and `reason`, so parallel lanes cannot each pick
a class. [P — contract-pending gate item **CG-G10-8**, interim rule
binding until the owner rules; the words themselves are this spec's
[S] vocabulary pinned by the vectors.]

| Word | Raised by | Exception | `reason` |
|---|---|---|---|
| `argument_out_of_range` | command builders (enumerations, §Arguments out of range) | `LoxoneArgumentError` (a `LoxoneCommandError` and `ValueError`) | `argument_out_of_range` |
| `no_such_command` | command lookup (a word the family does not model, e.g. audio `mute`) | `LoxoneArgumentError` | `no_such_command` |
| `not_xml` | readers of an XML reply (`/jdev/sys/info`) | `LoxoneProtocolError` | `not_xml` |
| `not_an_object` | readers of a JSON/reply object (`/jdev/cfg/api`, secured details) | `LoxoneProtocolError` | `not_an_object` |
| `secured-control` | `command()` on an `isSecured` control (§Secured controls) | `LoxoneUnsupportedError` | `secured-control` |
| configuration words (transport's `remote-port-closed`, `probe-reply-unparsable`, …) | the transport, not a builder | `LoxoneConnectionError` | the word |

Wrong visualisation code, locked control and reply-code rejections keep
the classes named in `docs/spec/transport.md` §5.7 — this table covers
the refusal *words*, not the reply-error mapping. A refused command
never reaches the wire and carries no reply bytes.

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
clamp (percent to 0–100, hue to 0–360, colour temperature to the
picker's reported range, comfort tolerance to 0.5–3.0, time spans
≥ 0 — irrigation durations excepted per §Arguments out of range),
enumerations refuse (mode ids to their table, view words to their set).
Reads clamp only where the scale is closed (position 0–1 → open-percent);
elsewhere an out-of-scale reading is reported, not hidden [S]. Exact
bounds are per family.

## Timestamp bases [D unless tagged]

| Base | Used by |
|---|---|
| seconds since 2009-01-01 00:00 UTC (Loxone epoch) | `override/{until}`, `startmodetimer`, IRCv2 `overrideEntries.start/end`, EnergyManager `activeUntil`/`minimumActiveUntil`, SpotPrice `cycleFrom/cycleUntil`, PV forecast timestamps, PresenceDetector `activeSince` [D §PresenceDetector 4896-4897 "timestamp in seconds since 2009"] |
| Unix seconds | Alarm `armedAt`/`nextLevelAt`/`startTime`; PowerUnit `supplyTimeRemaining`; Ventilation `overwriteUntil`; message `ts`; Wallbox session stamps; SpotPrice forecasts `s`/`e`; PV forecast `t` |
| Unix seconds — **unit undocumented** | NFC history-entry `ts`: the document says only "unix timestamp in utc" [SF v17 §NFC 3902-3903], so the seconds reading is [I] — flip point `nfc_timestamp`'s unit argument, question **LC-A.10-4** (the field belongs to the `history` command's entry objects, not to the credential state `events`) |
| Unix **milliseconds** | NFC `codeDate`, `historyDate` [D §NFC Code Touch 3855-3861] |
| minutes since local midnight | Daytimer entry `from`/`to` [D §Daytimer] |
| seconds / minutes since midnight (per state — inconsistent in the document itself) | `globalStates.sunrise` (seconds) / `sunset` (minutes) [D, inconsistent; LC-A.8-2, LC-A.12-7] |
| raw `YYYYMMDDHHMMSS` text, no timezone documented | Intercom `lastBellEvents`, `lastBellTimestamp` [D §Intercom 3510-3513] |

Conversion lives in exactly one named helper per base; family specs name it.
The weather per-entry epoch is open (LC-A.3-3/LC-A.12-5).

## Credential-bearing fields

Never serialised, never logged, never delivered **raw** — enforced by
one rule set shared with the structure layer. One list of **five**
names, identical here, in [access-security](access-security.md) and in
`docs/spec/structure.md` SR-7.1 [P — contract-pending gate item
**CG-G10-5** settles the delivery form; the interim rule below binds
until the owner rules]:

* NFC `lastcode`, `lasttag`, `events`, `nfcLearnResult` and the raw tag
  id `lastid` — `lastid` is tagged **[X]**: its shape comes from another
  client's field use and was never observed here; F#21's **confirmed**
  half covers `lastcode`/`lasttag`, not `lastid`, and says nothing about
  `nfcLearnResult`. The access-history record keeps no text either: a
  history `description` may echo a typed code, so the parsed record
  carries none as a defensive policy [S; payload formats ride on F#21].
* **Delivery (interim per CG-G10-5):** a credential-named value is
  delivered **only element-wise redacted with the marker `[redacted]`,
  including on `TextStateEvent` — never raw**. The older "never leaves
  the library" wording is exactly what the gate item replaces; whichever
  way the owner rules, redaction happens in the one shared rule set,
  never in callers.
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
Four live checks came out of writing these specs (and their WP-F.10
corrections): **LC-R.2c-1** (`dismv/{n}` argument polarity — the document
and the merged library disagree) and **LC-R.2c-2** (numeric and colour
argument format on the io command path), plus **LC-F.10-4** (does any named
analog state carry a no-value marker) and **LC-F.10-5** (which minute edges
a daytimer window covers). Three predecessor runs are restated under
*Settled* with ids **LC-F.10-1…3** so this spec can cite them. The
WP-G.14 round added **LC-G.14-1** (does a Dimmer position at or below
the circuit minimum read as 0 % — the retagged at-or-below-min rule) and
**LC-G.14-2** (which free-form `details.type` strings real Meters carry).
Rules pending an owner gate ruling carry **[P]** with their
`CG-G10-<n>` id — the interim rule stated in the text binds meanwhile
(precedence: `docs/spec/contract-pending.md`).

## Vectors

`docs/spec/vectors/controls-lighting-inputs.json`,
`controls-shading-security-intercom.json`, `controls-climate.json`,
`controls-energy-audio-weather-system.json` and `controls-irrigation.json`
— all five share one shape:

```json
{"vectors_version": 1, "layer": "controls", "note": "...",
 "cases": [{"id": "...", "source": "[D §Jalousie 3789-3793]",
            "given": {...}, "expect": {...}}]}
```

`given` holds control type, state/action name and arguments; a case
that must fail carries `"expect": {"error": "<machine word>"}` — the
shape and the partial-failure `errors` spelling are **normative in
`docs/spec/README.md` §3 (V-1, V-2), the single owner**; this file only
applies them: no case carries a top-level `error` or `errors` key, and
the word is the `reason` of §Refusal words above. That table binds the
**library**, never the vectors — a vector names the behaviour word only
(`docs/spec/README.md` §3 **V-3**); the word→class mapping is pending
gate item **CG-G10-8** in `docs/spec/contract-pending.md`. A case may
additionally carry a top-level `current` —
prose only,
recording where today's merged builder differs from `expect` (a known
defect or an open LC question). It is never an expectation; runners
ignore unknown keys and never compare `current`; after R.3 rewrites the
builders the key carries no information and the family lanes drop it
with the rewrite. To keep that key
unambiguous, no `given` key is ever named `current` — the turn-on cases'
last-known-colour input is `last_color`. Any uuid a case carries uses
the Loxone printable form — 8-4-4-**16**, the last group eight bytes of
unbroken lowercase hex (protocol.md §4.2, and the case rule of
`docs/spec/structure.md` SR-4.3: uuid arguments compare
case-insensitively) — never the RFC 8-4-4-12
shape. JSON primitives only; bytes lowercase hex; wire strings byte-exact inside `expect`. Every crisp rule — command strings, inversions, packing,
clamping edges (0, boundary, beyond), decode matrices, timestamp
conversions — has at least one case; expected values were computed from the
sources cited per case (computation commands: `docs/rework/reports/WP-R.2c.md`,
extended by `docs/rework/reports/WP-G.14.md`).

## Improvements

This file is the shared conventions document, not a family file; its
WP-R §5 items live in the rules themselves. §5.1: the explicit-0 rule
(owner decision N7) and the truthiness sweep are rules 1-4 of §Value
reading, applied per family in each family's *Improvements*. §5.3: the
pins the vectors enforce are listed per family. §5.4: the vectors are
language-neutral and shared with other client implementations — ids are
stable and never reused. §N6: frozen public names are pinned per family.
