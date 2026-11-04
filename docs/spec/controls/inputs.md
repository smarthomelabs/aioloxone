# Inputs, switching and info controls — behaviour spec

Families: `Switch`, `TimedSwitch`, `Pushbutton`, `UpDownDigital`,
`UpDownAnalog`, `Slider`, `ValueSelector`, `Radio`, `TextInput`,
`InfoOnlyAnalog`, `InfoOnlyDigital`, `InfoOnlyText`, `TextState`. Shared
rules: [README](README.md). Anchors: v17 §Switch 5702-5717, §TimedSwitch
5774-5810, §Pushbutton 4757-4777, §UpDownLeftRight digital 5823-5848,
§UpDownLeftRight analog 5849-5872, §Slider 5194-5215, §ValueSelector
5873-5894, §Radio 4851-4886, §TextInput 5759-5773, §InfoOnlyAnalog
2933-2948, §InfoOnlyDigital 2949-2976, §InfoOnlyText 2977-2990,
§TextState 5748-5757.

## Digital on/off — the shared decode

`digital_value_is_on(value) → True | False | None` — the table is this
decoder's contract [S]; only the 0/1 rows sit on documented value tables
[D, e.g. §SmokeAlarm 5255-5260]:

| Input | Result | Why |
|---|---|---|
| `true` / `false` | as-is | bool payload is a bool |
| number > 0 | on | positivity is the rule [S]; the documented tables are 0/1 [D §SmokeAlarm 5255-5260] and no document carries a fractional level — the smoke example is illustrative only |
| number ≤ 0 (including 0 and −1) | off | documented 0/1 value tables [D] |
| string parsing as a number (`"0"`, `"0.0"`, `"1"`, `"2"`) | by the number rule — **`"0"` is off** | the historically shipped mis-read treated every non-`"off"` string, `"0"` included, as on; that reading is a defect, not a requirement [X; S] |
| `"on"` / `"off"` (any case, surrounding space trimmed) | as they say | [S — these words are the decoder's own contract; no document defines them [D absence]] |
| empty string, everything else | **None** — no information: the consumer keeps its previous state, unknown before the first value | [S — keep-previous is the decoder's contract, not a field fact] |

## Analog values — no generic −1 marker

`analog_value(value) → float | None`. README §Value reading rules 1, 2 and
4 decide the shapes and are not restated here; the outcome is: every number
passes, including negatives and 0; a string that parses as a number becomes
that number (the ordinary decimal parse: `" -1 "` → −1.0, and `"1e3"`
parses because a decimal exponent is a number, not because the library
invites it); `None`, a boolean, a container and a blank or non-numeric
string are **None** — no information. The result is a float, so an integer
input widens: `analog_value(-1)` is `-1.0` [S].

**−1 on an analog value is a reading, not "no reading"**, so the question
"how is a genuine −1 told apart" never has to be answered here: the generic
decoder carries no marker for a real value to collide with.

* *Structure File* v17 gives `InfoOnlyAnalog` exactly two things — details
  `format` and the state `value` [D §InfoOnlyAnalog 2933-2947] — and
  reserves no number for "no value" [D absence]. Where this protocol *does*
  want an analog value flagged, it says so in a **second state**:
  `UpDownLeftRight analog` carries `value` *and* `error`, "indicates an
  invalid value of the virtual input" [D §UpDownLeftRight analog
  5864-5867]. A magic number inside `value` is not how the document reports
  a bad reading [D + S].
* The merged `LOXONE_ERROR_VALUE = -1.0`, which `analog_value` maps to
  `None`, is another client's constant [X] — its comment's `[O]` is not an
  observation, it repeats the same open question this file has. Retagging
  it [X] retires it: −1.0 °C is a frost reading, and on the outdoor, soil
  and rain sensors where a negative is ordinary, a marker rule deletes the
  fact *silently* — a `Code 200` tells you nothing about a state you refuse
  to decode (AGENTS.md rule 7). So the constant leaves the public surface
  and `analog_value` special-cases nothing but the unreadable shapes above
  [S]. The public-API consequence (a `Final` name disappears, and
  `analog_value`'s merged return type is `object`, not the `float | None`
  this file has always declared) is listed in
  `docs/rework/reports/WP-F.12.md`, not decided here.
* **Named markers belong to their own state — and to no other file.** The
  −1s a consumer actually meets are per-state, documented tables with one
  owner each: `deactivationDelay` −1 = permanently on (this file
  §TimedSwitch), `sequenceColorIdx` −1 = the sequence is inactive
  ([lighting](lighting.md) §ColorPickerV2), `direction` −1 = closing
  ([shading](shading.md) §Window), the price and empty-register readings
  ([energy](energy.md)), `currentZone` −1 = off
  ([irrigation](irrigation.md) §States). That is the whole scope rule the
  integration review's marker question left behind (recorded in
  `docs/rework/reports/WP-F.12.md`), and it cuts both ways: those rows never travel into the generic
  decoder, and the generic decoder's non-rule never travels out to them —
  each family file owns its table, this file cites and does not restate
  [P — WP-R §5.3].
* Whether *some* named state carries an undocumented no-value marker stays
  **LC-F.10-4** [I]; a confirmation adds the check to *that* state's
  decoder and to no other. The same review asked for "a new LC" on this
  [I]: it is the same question, so it keeps the id it has rather than
  minting a second one (one question, one id) [P].
* Vectors: `ctl-in-004`/`ctl-in-005` (negatives are readings; each now
  carries the merged value in `current`) and `ctl-in-009` (the numeric
  string, the blank string and the junk matrix).

## Switch

Registered name `Switch` [D §Switch 5702]. States `active` (the current
state) and `lockedOn` (constant-on by logic) [D §Switch 5708-5712], both
decoded with `digital_value_is_on`. Commands `on` / `off` [D §Switch
5713-5717]. The same class serves LightControllerV2 circuits — the wire
type string there is `Switch` itself [D §LightControllerV2 Subcontrols].

## TimedSwitch

States `deactivationDelay` (countdown seconds) and
`deactivationDelayTotal` (full length) — v17 documents no `active` state
for this type [D §TimedSwitch 5782-5794]; details `isStairwayLs`:
true = stairwell light, false = comfort/multifunction switch, missing →
not published [D §TimedSwitch 5778-5781].
On-state read from the countdown alone: `0` → off, `-1` → permanently on,
any other value → counting down (active) [D §TimedSwitch 5787-5791].
Commands `on` (permanently on, delay → −1), `off` (delay → 0), `pulse`
(stairwell: no effect while permanently on; restarts a running countdown;
comfort switch: turns off) [D §TimedSwitch 5795-5810]. Because a comfort
switch shares the words, `pulse` must never be presented as "start the
countdown" on a block whose `isStairwayLs` is unknown [D].

## Pushbutton

State `active` — the press echo [D §Pushbutton 4770-4771]. Details
`type`: 511 = scene, 71 = virtual input shown as a button, missing/other =
plain push button [D §Pushbutton 4763-4767]. Commands `pulse` (a short
tap), `on` (held), `off` (release after `on`) [D §Pushbutton 4772-4777].
Consumers route the scene type to scene handling [D type table].

## UpDownDigital / UpDownAnalog

`UpDownDigital` (rocker input; the v17 section title is "UpDownLeftRight
digital" — the registered name is the shorter one seen on the wire, the
alias question rides on LC-A.9-4): commands only —
`UpOn` / `UpOff` activate/deactivate the up/right output, `DownOn` /
`DownOff` the down/left output, and `PulseUp` / `PulseDown` are one-shot
impulses (Config 8.0+) [D §UpDown digital 5828-5848]. **No state streams
are documented and none may be invented**; a press echo was never observed
[D absence + O]. Which spelling a UI press should send stays open:
**LC-A.9-4** [I].

`UpDownAnalog` ("UpDownLeftRight analog", virtual rocker input): states
`value`, `error`; details `format`, `min`, `max`, `step`; command
`{value}` "between min and max" [D §UpDown analog 5855-5872].

## Slider / ValueSelector

`Slider`: states `value`, `error` [D §Slider 5206-5210]; details
`format`, `min`, `max`, `step` — missing bounds stay `None` (they are
documented fields, not preconditions; the type still decodes without them)
[D + S]. Command `{value}` between min and max [D §Slider 5211-5215].

`ValueSelector` ("Push-button +/-"): the range arrives as **states**
`min`, `max`, `step`, `value`; details carry only `increaseOnly` and
`format` [D §ValueSelector 5878-5893]. Command `{value}` [D §ValueSelector
5894]. A non-numeric feed decodes to None and the consumer decides what an
unknown number means [S].

Number-valued setters (`Slider`, `UpDownAnalog`, `ValueSelector`) format
`{value}` with the shared number rule and clamp to `[min, max]` when both
bounds are known — **continuous scales** (README §Arguments out of
range); with unknown bounds the value is sent unclamped and
`format`/units are the consumer's view [D + S]. Output ids are
**enumerations**: a Radio `{id}` not present in `details.outputs` (and
not 0 — 0 routes to `reset` instead, [D §Radio 4868-4876]) refuses with
`argument_out_of_range` (`ctl-in-007`) [S].

## Radio

Details `allOff` — the label shown when no output is selected, **an empty
string when "none" is not an option** [D §Radio 4857-4859]; `outputs` —
id → name map, ids 1-16 with gaps allowed [D §Radio 4860-4862]. State
`activeOutput`: the active id; **0 = nothing selected** [D §Radio
4864-4866]. Command `{id}` activates that output — **0 cannot be
selected directly, only via `reset`** (`reset` sets `activeOutput` to 0)
[D §Radio 4868-4876]; `next` / `prev` (13.3.1.10+) respect the project's
skip-0 parameter [D §Radio 4877-4886].

The "all off" option (id 0) is offered **only when `allOff` is a
non-empty label** [D §Radio 4857-4859 read literally: an empty string
means the choice does not exist]; no fallback label is invented [S].

## TextInput

State `text`; command `{text}` — the new value is the whole action
segment [D §TextInput 5765-5773]. Details `maxLength` and `retain` are
absent from the v17 section and listed in the RE type inventory
[R control-types.json]; the model field for `maxLength` is `max_length`,
and both details are optional.

Escaping rule (named helper, single flip point; the builder's output is
the **final** action segment per README §Command construction — the
transport inserts it verbatim): escape exactly `%`, `/`,
`?`, `#` — `%` **first**, so an existing escape sequence cannot masquerade
as one — and send everything else raw, including non-ASCII text and
spaces and punctuation like `SET(Ap;Fav;4)` [I — **LC-A.9-5**; blanket URI
encoding is the alternative reading — it is what the audio `tts` builder
deliberately does for the opposite reason (audio.md §Commands), and which
form the text-command path wants is unconfirmed — the vector
`ctl-in-008` pins this family's rule]. No truncation happens library-side; a
display-length cap another client uses is that client's presentation
choice [X].

## InfoOnlyAnalog / InfoOnlyDigital / InfoOnlyText / TextState

| Type | States | Details | Decoding | Source |
|---|---|---|---|---|
| `InfoOnlyAnalog` | `value` | `format` (printf-style) | value via `analog_value`; unit/precision come from the shared format parser of the structure layer | [D §InfoOnlyAnalog 2933-2948] |
| `InfoOnlyDigital` | `active` | `text.on`, `text.off`; images and colours 13.1+ | `active` via `digital_value_is_on`; on/off texts are display pairs for value 1 / 0 | [D §InfoOnlyDigital 2949-2976] |
| `InfoOnlyText` | `text` | `format` | text passes as text | [D §InfoOnlyText 2977-2990] |
| `TextState` | `textAndIcon`, `iconAndColor` (13.1+) | — | `textAndIcon` → text; `iconAndColor` → JSON `{"icon": "...", "color": "#rrggbb"}`; absent or malformed → empty mapping, never an error | [D §TextState 5748-5757 documents the object shape; its exact contents field-confirmed once — O/I, LC-A.9-7] |

Classifying an `InfoOnlyDigital` by its on/off texts and category
(`infer digital kind` — "Open/Closed" → opening, "Door", "Window", …) is
a best-effort table in English; every unknown phrase yields *no kind*, and
the table is data, not control flow [I — **LC-A.9-6**].

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — inputs** (every rule above is written against
  these): `"0"`/`"0.0"` strings decode by number → off, closed, stopped
  [D value tables]; `deactivationDelay` 0 (off) vs −1 (permanent) vs a
  running count — none is "missing"; `activeOutput` 0 is a real
  selection state, not absent; `value` 0.0 on Slider/ValueSelector/
  UpDownAnalog is a legitimate position, send it; empty `text` is a
  legitimate text value (state), while an *unreadable* payload is None;
  `allOff` "" means the choice does not exist (README rule 4);
  Pushbutton `type` 0/missing stays a push button, never "scene";
  `lockedOn` false is a streamed fact, unknown is the absence [S].
* **§5.3 pins:** the digital decode table, the analog
  "no marker" matrix (`ctl-in-009`), the escape-character set,
  the radio 0/reset rule and the Pushbutton `type` map are capability
  tables — pin by test; `TextState`'s documented JSON shape is quoted
  from the structure file, so a doc test can keep both honest.
* **§5.4 vectors:** `controls-lighting-inputs.json` covers the decode
  matrices (digital, analog without sentinel, TimedSwitch −1), the
  radio option building and 0/reset rule (`ctl-in-006/007`), the
  TextInput escaping edges — `%2F`, `%25` first-escape,
  `SET(Ap;Fav;4)` raw, `Küche 21°C` raw (`ctl-in-008`) — and the
  analog shape matrix (`ctl-in-009`).
* **Open flips:** LC-A.9-4 (rocker press spelling / wire type name),
  LC-A.9-5 (escape set), LC-A.9-6 (kind table), LC-A.9-7 (iconAndColor
  contents), LC-F.10-4 (any named analog no-value marker — none is
  documented, the generic decoder treats −1.0 as a reading),
  LC-R.2c-2 (numeric `{value}` decimal separator).
* **Frozen public names:** `Switch`, `TimedSwitch`, `Pushbutton`,
  `UpDownDigital`, `UpDownAnalog`, `Slider`, `ValueSelector`, `Radio`,
  `TextInput`, `InfoOnlyAnalog`, `InfoOnlyDigital`, `InfoOnlyText`,
  `TextState`, and helpers `digital_value_is_on`, `analog_value`,
  `text_input_command`, `infer_digital_kind`, `text_state_icon_and_color`,
  plus builders `command_on`, `command_off`, `command_pulse`,
  `command_set_value`, `command_select`, `command_reset`, `command_next`,
  `command_prev`, `command_set_text`, `command_hold`. The merged
  `LOXONE_ERROR_VALUE` is deliberately **not** on this list: §Analog values
  retires it, and the interface snapshot regeneration belongs to whoever
  implements the flip.
