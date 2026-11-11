# Lighting controls — behaviour spec

Families: `LightControllerV2`, `Dimmer`, `EIBDimmer`, `ColorPickerV2`,
`LightsceneRGB`, `CentralLightController`. Shared rules (command
construction, number format, truthiness, clamping): [README](README.md).
Source anchors: *Structure File* v17 §LightControllerV2 (4077-4251),
§LightController (4037), §LightsceneRGB (4252-4273), §ColorPickerV2
(2181-2281), §Dimmer (2440-2466); v16 §ColorPickerV2 (2166-2270).

## LightControllerV2

Registered type name: `LightControllerV2` [D].

### States and details

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| active moods | `activeMoods` | JSON array of mood ids → tuple of mood-id **texts** in array order (`lcv2_mood_id` per element, §Mood ids are text tokens); one element that will not normalise drops the whole read as no information — never one silently-dropped id, never an id that is not a token [S]; unparseable JSON → no information | [D §LCV2 4088-4089 + §Mood ids] |
| mood list | `moodList` | JSON array of objects `name`, `shortName` (12.4.2.24+), `id` (mood-id text, §Mood ids are text tokens), `t5`, `static`, `used` (bitmask 0/1/2/4/8) → tuple of mood records, array order is the list order [D §LCV2 4090-4124]; an entry needs a normalisable `id` **and** a string `name`, otherwise it is skipped [S] | [D §LCV2 4090-4124] |
| favourite / additional moods | `favoriteMoods`, `additionalMoods` | JSON id arrays → tuples of mood-id texts, order preserved (the document prints both as `ID…` token lists) | [D §LCV2 4125-4129 + §Mood ids] |
| circuit names | `circuitNames` | key-value JSON (11.3.1.26+) | [D §LCV2 4128-4132] |
| daylight config | `daylightConfig` | JSON object `from`/`until` minutes since midnight, `mode` 0 sunrise-sunset / 1 custom, `type` per-circuit 4 direct / 5 indirect (13.0+) | [D §LCV2 4133-4145] |
| presence | `presence` | integer bitmask: bit0 allowed by DisP input, bit1 allowed by App setting, bit2 presence used on the control. Presence is allowed **iff both bit0 and bit1 are set** (`ctl-lt-030`) | [D §LCV2 4146-4152] |
| master brightness / colour | `details.masterValue`, `details.masterColor` | uuids of sub-controls. The document says `masterValue` "will always be present"; field reality disagrees — the key was missing on 13 of 20 surveyed controllers [O LC-A.9-1]. Treat both as optional: missing → `None`, never a key error. `masterColor` legitimately appears only when a ColorPickerV2 sub-control exists [D §LCV2 4080-4086] | [D + O] |

Sub-controls: one per light circuit plus optional master brightness
(Dimmer-typed) and master colour (ColorPickerV2-typed); circuit types are
`Dimmer`, `ColorPickerV2`, `Switch` [D §LCV2 Subcontrols 4218-4235], and
`EIBDimmer` — absent from the v17 list, but exactly a `Dimmer` under another
name (§Dimmer), so an EIB-wired circuit is a circuit too [R
control-classes.md + I — **LC-A.9-8**]. The circuit level state is the circuit's own
brightness state (`position` for Dimmer and EIBDimmer, `color` for
ColorPickerV2, `active` for Switch) [D + S]; a Switch circuit reads as
brightness 0 % or 100 %, and Dimmer / EIBDimmer / ColorPickerV2 circuits
pass their value through [S]. A controller lit only through an EIBDimmer
circuit therefore decides its on-state on the circuit axis (`ctl-lt-043`
pins the EIBDimmer level read).

### Mood ids are text tokens

The document spells a mood id as a **token**: the `moodList` entry's `id`
is "An ID that uniquely identifies this mood (e.g. inside `activeMoods`)
(e.g. **ID1, ID2,..**)" [D §LCV2 4104-4106], `activeMoods` is "a list of
mood ids that are currently active (JSON-Array)" [D §LCV2 4088-4089], and
the two order lists are printed as `favoriteMoods [ID1,ID12,ID4,ID5]` and
`additionalMoods [ID2,ID3,ID6,ID7,ID8,ID9,ID10,ID11,ID13]` [D §LCV2
4125-4129]. Where the document means a number it writes one: "The moodID
**0** is always 'off'" [D §LCV2 4161] and "moodIds **< 8** are linked to
the appropriate T5 Input" [D §LCV2 4198-4201]. And the id space is not
even stable: `setmoodid/{currentID}/{newID}` renumbers an existing mood,
exchanging ids when the target is taken [D §LCV2 4208-4210]. No statement
in the document says ids are integers [D absence], and the same export
uses `ID`-style object ids for the circuits of this very block
(`setcircuitnames` example `{"AI1": "Name circuit 1", …}`) [D §LCV2
4216-4219]. So the id space mixes a device-chosen token with small
numbers, and a mood id is an opaque **text token**:

* `lcv2_mood_id(value) → str | None` is the one normaliser — a **type
  change** from the merged `int | None`, and the fix for the integration
  review's finding recorded in `docs/rework/reports/WP-F.12.md`. A string
  passes through (surrounding whitespace trimmed,
  case **kept**); an integer or an integral float becomes its shortest
  decimal text (`7` and `7.0` → `"7"`, `0` → `"0"`), because the
  document's own off id is written as a number; a boolean, a container,
  the empty or blank string, `None` or anything else is **no information**
  [S — README §Value reading rules 1, 2 and 4: a number is not a bool, a
  numeric string is the number, unreadable is never guessed]. `"007"`
  stays `"007"`: nothing coerces through `int`, so a token cannot change
  identity on the way through the library.
* Every comparison — the off set, the all-on id, mood-list membership, the
  enumeration check of README §Arguments out of range — happens on that
  normalised text, exactly, with no case folding and no int coercion
  anywhere [S]. So `OFF_MOOD_IDS` is a `frozenset[str]` holding each off id
  **in both documented spellings**: the numeric texts `"0"` (the documented
  off id [D §LCV2 4161]) and `"778"`, and their `ID` forms `"ID0"` and
  `"ID778"` — the document spells ids as `ID…` tokens [D §LCV2 4104-4106]
  but writes the special ids as numbers, so a table that holds only the
  numeric spelling reads a project's `ID0` mood as *on*; the `ID` forms are
  [I — LC-A.9-1, and LC-F.12-3 must record the real off/all-on tokens].
  `ALL_ON_MOOD_ID` is `"777"`, compared together with its `ID` form
  `"ID777"` the same way. **A token absent from a table reads *not off*
  (and *not all-on*)** — unknown is unknown, never off and never a
  validation error. `Mood.id` is `str`, `parse_mood_list` keeps an entry
  whose `id` is `ID1`, and `lcv2_mood_is_off` consults the table, never
  arithmetic [I for `"778"`/`"777"` — LC-A.9-1; both appear in real project
  lists and in no document]. An int-only decode does the opposite: it
  turns `ID1`
  into nothing, drops every mood of such a project from `parse_mood_list`,
  and leaves `lcv2_mood_is_off` answering *not off* for a value it failed
  to read — an unparseable token then reads as **on**.
* The command builders take the token back **verbatim**: `command_change_mood`
  and `command_learn` accept `int | str` (the int spelling stays accepted,
  so existing callers keep working) and emit `changeTo/ID12`,
  `learn/ID3/Cozy` unchanged (README §Command construction — a builder
  returns the final segment). A token containing `/` cannot come from the
  device's own mood list; if one ever appears the builder refuses with
  `argument_out_of_range` rather than inventing an escaping rule for a
  value no document shows [S].
* `learn`'s "moodIds < 8 are linked to the appropriate T5 Input" [D §LCV2
  4198-4201] is a fact **about the device**. It is evaluated numerically
  only when the whole token is digits; it is not a client-side refusal and
  no builder consults it [S].
* Because `setmoodid` renumbers moods and `learn` / `delete` / the
  move-commands edit the lists [D §LCV2 4166-4215], a mood id is **not** a
  durable identity: a consumer's cached id → name map goes stale on a
  config change, and the structure-changed re-fetch (`transport.md` §7.7)
  is the refresh — never re-derive an id from a position in the list.
* Whether a firmware 17 controller quotes the tokens in its JSON text
  states (`["ID1","ID12"]`) or emits bare numbers has never been recorded
  here: **LC-F.12-3**. The rule survives either outcome — `lcv2_mood_id`
  accepts both shapes and the off/all-on tables match the numeric and `ID`
  spellings — but that is true only *because* the tables are token-aware;
  the same check must also record the off and all-on tokens themselves,
  which no document names (LC-F.12-3 amendment) [I — LC-A.9-1].
* Vectors: `ctl-lt-032…038`, `ctl-lt-042`.

The read path therefore changes type (`lcv2_mood_id`, `Mood.id`,
`OFF_MOOD_IDS`, `ALL_ON_MOOD_ID`) while the command path only widens
(`int | str`): the interface snapshot regenerates and the CHANGELOG entry
of the implementing lane says so plainly. `docs/contract.md` names no mood
API, so this is not a contract-gate item [D absence]; it is recorded as a
public-API change in `docs/rework/reports/WP-F.12.md`.

### On-state — the decision order

* Mood id **"0"** (a text, §Mood ids are text tokens) is "off" [D §LCV2
  4159-4161: "The moodID 0 is always 'off'"]. `"778"` belongs to the off
  set next to `"0"`, and `"777"` is the "all on" mood: both ids appear in
  real project mood lists but in no document [I — LC-A.9-1; the tables are
  `OFF_MOOD_IDS` and `ALL_ON_MOOD_ID`, they hold texts, and they match the
  `ID` forms alongside the numeric ones — `ctl-lt-042` pins
  `["ID0", "ID778"]` reading *off*].
* The on-state is decided in exactly this order (vectors `ctl-lt-004…
  007`, `ctl-lt-021`), first deciding step wins:

  1. **Mood axis** — `activeMoods` supplies a mood id *outside* the off
     set → **on**; a supplied non-empty array holding only off-set ids
     (`"0"`, `"ID0"`, `"778"`, `"ID778"` — §Mood ids are text tokens) →
     **off**; an array holding a token that will not
     normalise is *no mood information* and falls through — it is never
     read as "on" (§Mood ids are text tokens) [D §LCV2 4159-4161 + I
     off-set LC-A.9-1 + S].
     The **empty array `[]` is *no mood information*, not "all moods
     off"**: the controller reports `[]` after the last mood has
     ended, and circuits can be driven without any mood being active,
     so `[]` decides nothing and the order falls through — the same
     fact as a missing state [S; pinned by `ctl-lt-006`/`ctl-lt-007`].
  2. **Circuit levels** — any known circuit level > 0 → **on**; at
     least one known level and all known levels 0 → **off** (an
     explicit 0.0 is a value that decides, §Value reading rule 1).
  3. **Master level** — same rule as the circuits.
  4. Nothing reported → **unknown** (no information).

* A plain turn-on (no brightness, no colour requested): the document lists
  no `on` command for this type — moods are its only on/off vocabulary
  [D absence, §LCV2 Commands]. Intended order: play the all-on mood —
  `"777"`, or that id's `ID` form if it is the one the list holds — when
  the mood list holds it, else the first mood outside the off table
  (§Mood ids are text tokens), else `plus` ("Changes to the next mood")
  [I order — LC-A.9-1; the `plus` fallback itself is [D]; vectors
  `ctl-lt-022…024`]. A mood id of `99` is documented nowhere and must not
  be sent.

### Commands

| Action segment | Arguments | Source |
|---|---|---|
| `changeTo/{moodId}` | mood id (§Mood ids are text tokens); deactivates the others | [D §LCV2 4159-4160] |
| `changeTo/0` | the off command (mood id `"0"`) | [D §LCV2 4161] |
| `plus` / `minus` | next / previous mood | [D §LCV2 4204-4207] |
| `learn/{moodId}/{moodName}` | learn current outputs; ids < 8 bind to the T5 input; also renames | [D §LCV2 4198-4201] |
| `presence/on` / `presence/off` | enable/disable presence | [D §LCV2 4227-4228] |

The type's remaining documented mood-editing commands
(`addMood`, `removeMood`, `move*`, `delete`, `setmood*`,
`setcircuitnames`, `setdaylightconfig`) are out of modelled scope
(WP-R §5.6): the library models moods, on/off, learn and presence only.

**Range classes (README §Arguments out of range):** `changeTo/{moodId}`
is an **enumeration** — an id outside the block's mood list is refused
with `argument_out_of_range`, never sent (`ctl-lt-025`). All colour and
brightness builders are **continuous scales** and clamp: percent and
brightness to 0–100, hue to 0–360 (`ctl-lt-039`), kelvin into the picker's
`TWMin`/`TWMax` (§Turn-on planning).

## Dimmer

Registered name `Dimmer` [D §Dimmer 2440-2466].

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| position | `position` | finite number; booleans are not numbers → no information | [D + S] |
| min / max / step | `min`, `max`, `step` | numbers; optional, missing → `None` | [D] |

Commands:

* `on` — "Sets the Dimmer to the last known position" [D §Dimmer
  2459-2460].
* `off` — "Disables the dimmer, sets position to 0" [D §Dimmer 2461-2462].
* `{pos}` — set position, formatted by the shared number rule (README):
  `75`, `75.5` [D §Dimmer 2463-2464]. **A 0 % request is never sent as a
  bare `{pos}`=0**: the documented clamp ("if position is over min
  [sic — the document's own misprint for *under*], min will be set")
  applies to every bare position [D §Dimmer 2465-2466], so on a
  min-above-zero circuit a wire `0` can come back lit; the documented
  route to 0 is `off` [D §Dimmer 2461-2462]. **`command_set_position(0)`
  and every 0 % builder therefore emit `off`** (`ctl-lt-009`) [I —
  LC-G.14-1 for the write direction; the `off` → position 0 effect itself
  is [D]]. Owner decision N7 keeps its meaning: an explicit 0 % is honoured
  by the "was it provided" check, never by truthiness, and never falls
  through to the last level or a default — it just reaches the wire as
  `off`, not as `0`.

The server clamps out-of-range positions ("over max → max, under min →
min") [D §Dimmer 2465-2466]; the library clamps first (percent is a
continuous scale, README §Arguments out of range) and never rounds a
non-zero request down to 0 [S; the 2026-09-10 LC-F.10-3 run covered the
75 %-to-50 mid-scale map and 1-2 % steps on a min-50 circuit — it did not
exercise a 0 % request or an at-or-below-min read, which are
**LC-G.14-1**].

### Percent ↔ position rescale

Consumers drive a Dimmer circuit in **percent (0–100)** while the block
reports and accepts `position` on its own `min`/`max` scale [D §Dimmer
2440-2466 — `position`, `min`, `max`, `step` states]. Two named
functions do the rescale, in exact arithmetic: **no rounding in either
direction** — the shared shortest-form number rule (README §Numbers) is
the only formatting step and rounding is the consumer's display concern
[S]; both directions are pinned by `ctl-lt-009…012`, whose live anchor is
**LC-F.10-3** (consumer full-scale mapped to the mid position of a
min-50/max-100 circuit; brightness steps 1–2 must not become off).

* `percent_to_position(percent, min, max)`:
  * `percent == 0` → `0.0` — **zero is never rescaled**, so no 0 %
    request can land inside the min dead-band (owner decision N7) [S]; the
    command builder spells that 0 as `off`, never as a bare position
    (§Commands) [I — LC-G.14-1];
  * otherwise `min + percent × (max − min) ÷ 100`, percent clamped to
    0–100 first;
  * `min` or `max` missing → the percent passes through unrescaled [S].
* `position_to_percent(position, min, max)`:
  * `position ≤ min` → `0.0` — **0 % on the percent scale, not an on/off
    verdict**: the on-state is `position > 0` (`lcv2_is_on` and the circuit
    levels read the raw position), and a consumer that displays a level
    should floor a `position > 0` at its smallest non-zero step, so a lit
    circuit at its minimum never shows as 0. The rule rests on `min` being
    the smallest position the hardware reports while on (`ctl-lt-026`) [S +
    I — LC-G.14-1, the single flip point; the LC-F.10-3 run did not cover
    an at-or-below-min read];
  * otherwise `(position − min) × 100 ÷ (max − min)`, clamped to 0–100;
  * `min` or `max` missing → the position passes through unrescaled [S].

The `position` scale itself is the block's own units — the same domain
as `min`/`max`, documented as the current position value, not a 0–1
fraction [D §Dimmer 2450-2451 + O LC-F.10-3].

`EIBDimmer` behaves exactly like `Dimmer` — same states, same commands
[R control-classes.md + S]; the name is absent from both structure-file documents
and is present in the Config binary's type inventory [R control-classes.md
wire-type census; LC-A.9 family does not gate it].

## ColorPickerV2

Registered name `ColorPickerV2`; occurs only as a LightControllerV2
sub-control [D §ColorPickerV2 2181-2183].

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| colour | `color` | text: `hsv(h,s,v)` → (hue, saturation, value) — **hue 0-360, saturation and value each 0-100** (the document's own colour list carries `hsv(200,100,100)`, and the command grammar is `hsv({hue},{saturation},{value})` [D §ColorPickerV2 2208, 2261-2262]) — or `temp(brightness,kelvin)`; any other text or junk → no information. Spaces around commas are tolerated on read | [D §ColorPickerV2 2203-2206] |
| sequence | `sequence` | JSON object `colors` (list of colour strings), `interval` (60-3600 s), `type` (0 rgb / 2 daylight, 13.0+), `mode` (4 direct / 5 indirect, daylight only) | [D §ColorPickerV2 2207-2224] |
| sequence index | `sequenceColorIdx` | int; **-1** means the sequence is inactive; otherwise index into `colors` (`ctl-lt-031`) | [D §ColorPickerV2 2225-2229] |
| picker type | `details.pickerType` | `Rgb` / `Lumitech` (colour + temperature) or `TunableWhite` (temperature only) | [D §ColorPickerV2 2194-2199, 2282-2287] |
| kelvin range | `details.TWMin`, `details.TWMax` | documented keys since 15.0, defaults 2700 / 6500; the v16 spelling is `minKelvin` / `maxKelvin` [D v17 §ColorPickerV2 2185-2193; D v16 2175-2183]. Read `TWMin`/`TWMax` first, fall back to the v16 pair, then to the defaults (`ctl-lt-029`); which key a given firmware writes is unverified [I — LC-A.9-2, helper `color temp range` reads both spellings] |

**Kelvin range validity** (`ctl-lt-044`, `ctl-lt-045`). Each end of the
range accepts only a whole number **above 0**: an end that is missing, not a
number, a fraction, zero or negative is no information under that key, so
the read falls through to the v16 key and then to **that end's** default,
the other end unaffected [S — README §Value reading rule 3; a 0 K or
negative bound is not a colour temperature]. If the resulting pair is not a
range (`low >= high`, e.g. `TWMin` 6500 with `TWMax` 2700, or a lone `TWMin`
of 7000 against the 6500 default), the report is rejected and **both**
defaults are used, 2700 / 6500 [S]: an inverted range would otherwise clamp
every request onto one end (a 3000 K request would go out as
`temp(100,2700)`). `color_temp_range` applies the rule, so every kelvin
clamped into it lands inside a real interval; `typed_details.tw_min` /
`tw_max` apply the same rule and answer `None` for an end that fails it —
for both ends when the pair is rejected — so the typed view never reports a
bound the range helper ignores.

There is **no** `activeScene` state on ColorPickerV2 in v16 or v17 (the
`activeScene` listings there belong to Lightscene/LightsceneRGB) [D
absence]; an earlier model published one — that state is fiction and must
not return.

Commands:

| Action segment | Arguments | Source |
|---|---|---|
| `hsv({h},{s},{v})` | hue 0-360, saturation and value each 0-100 — the `color` state's own domain, whose documented sample list carries `hsv(200,100,100)` [D §ColorPickerV2 2208]; clamped to the domain before building (`ctl-lt-039`) | [D §ColorPickerV2 2261-2262 documents `hsv({hue},{saturation},{value})`; the builder emits that documented, unspaced form — older field traffic with `", "` is unverified as *required*, and the separator constant is the one-line flip under **LC-R.2c-2**. Reads tolerate spaces around commas either way] |
| `temp({brightness},{kelvin})` | brightness 0-100, kelvin clamped to the picker range above | [D §ColorPickerV2 2263-2264 + the document's own unspaced state example `temp(100,4483)` 2203; same separator note] |
| `setBrightness/{v}` | 0-100 | [D §ColorPickerV2 2259-2260 documents only "updates the sequencers brightness" — treating `setBrightness/0` as this type's off command is field behaviour, **not** [D] [I — **LC-A.9-2**; the builder emits the segment either way] |

There is **no** `on` command for this type [D absence]; an unknown command
would still answer `Code 200` [O], so turning on never sends `on` —
it sends exactly one of `hsv(...)`, `temp(...)`, `setBrightness/{v}`.

### Turn-on planning

A turn-on builds **exactly one** command. Precedence: an explicitly
requested colour wins; else an explicitly requested temperature; else the
current colour keeps its coordinate system (`hsv(...)` from an `hsv(...)`
state, `temp(...)` from a `temp(...)` state); else — brightness only was
asked or is known — `setBrightness/{level}`, so a brightness-only call
never emits nothing [I order — LC-A.9-2].

Brightness for the command: the explicitly requested percent first —
**an explicit 0 % is kept and sent as 0** (owner decision N7; truthiness
must not skip it) — else the last known brightness, else 100 % when
nothing was ever reported [I default — LC-A.9-2]. This brightness is
what the command's `v` component carries: **the requested colour's own
`v` is replaced by it**, never consulted as a fallback — the brightness
axis owns `v` in exactly one place (`ctl-lt-013` pins the 100 %
substitution, `ctl-lt-014` the explicit 0 %) [I — LC-A.9-2].

Temperature for a `temp(...)` turn-on: the requested kelvin, else the
current temperature, else the constant **4000 K** (`ctl-lt-028`), each clamped
into the picker's own `TWMin`/`TWMax` range — a 2200-3000 K hardware
block must never receive 4000 (`ctl-lt-027`) [I constant and clamp —
LC-A.9-2; clamp itself [D]].

`setFav`, `setFavSequence`, `setSequence`, `daylight`, `daylighttype`
exist [D §ColorPickerV2 2231-2265] but are out of modelled scope (WP-R §5.6).

## LightsceneRGB

Registered name `LightsceneRGB` [D §LightsceneRGB 4252-4273].

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| active scene | `activeScene` | int scene number | [D §LightsceneRGB 4258-4259] |
| colour | `color` | colour string, same grammar as ColorPickerV2's `color`; the document's own sample is spaced — `hsv(0, 100, 100)` [D §LightsceneRGB 4262] — so reads tolerate spaces around commas (as ColorPickerV2 §States does) while builders emit the unspaced form | [D §LightsceneRGB 4260-4262] |
| per-channel rgb | `red`, `green`, `blue` | int 0-255 each — states absent from the v17 section, listed in the RE type inventory | [R control-types.json] |
| scene list | `details.sceneList` | "an array of scene names" [D §LightsceneRGB 4255-4256]; field deliveries have also carried an id→name mapping — accept array and mapping shapes, order otherwise preserved | [D + O field-shape] |

Commands:

| Action segment | Meaning | Source |
|---|---|---|
| `{sceneNumber}` | activate the scene — the documented argument is the **number** | [D §LightsceneRGB 4268-4269] |
| `{sceneNumber}/learn` | overwrite the scene with the current colour; never creates a missing scene | [D §LightsceneRGB 4270-4273] |
| `on` | all on | [D §LightsceneRGB 4266-4267] |
| `off` | scene 0, "all off" | [D §LightsceneRGB 4264-4265] |

A by-name spelling (`scene/{name}`) circulates in other clients [X]; the
document says number and the document wins. Which spellings a 14.x server
accepts stayed inconclusive on hardware: **LC-A.9-3**. The primary builder
takes the number; keep a second named builder for the by-name form so a
confirmed negative is a one-line switch in the consumer, not a rewrite
[I — LC-A.9-3]. No colour-set command exists for this type [D absence].

## CentralLightController

Registered name `CentralLightController`; model-only, like every central
object [D §Central Objects 1736-1784]. `details.controls` → list of
`{uuid, id}` references (skip entries missing either); it issues no
commands of its own in the modelled scope — consumers drive the members
(the documented `selectedcontrols/…` dispatch and `setMoods` are out of
modelled scope, WP-R §5.6) [D §Central Objects 1748-1782].

## Improvements (WP-R §5)

* **Explicit-0 brightness (N7)** — stated positively: every brightness
  input is honoured when supplied, including 0 %; the fallback chain
  (request → last known → 100 %) consults "was it provided", not truthiness
  (Dimmer `{pos}` builder, ColorPickerV2 planners, `setBrightness`).
* **§5.1 truthiness sweep — lighting:** `position` 0.0 (Dimmer — a real
  "off", never "last position"); mood ids `"0"` and `"778"` (a token that
  *is* meaningful is not "empty", and `"0"` is a text, not falsiness —
  §Mood ids are text tokens); `activeMoods` `[]` vs missing (both are *no
  mood information*: the order falls through to circuits, master,
  unknown; neither asserts "all moods off"); `sequenceColorIdx` -1 and 0 (-1 is a sentinel,
  0 is a valid index); brightness 0 on `hsv`/`temp` states; Switch-circuit
  `active` 0; `masterValue` present-but-null treated as absent [O
  LC-A.9-1]; a mood id arriving as `7`, `7.0` or `"7"` is the *same* token
  `"7"` (§Mood ids are text tokens — README rule 4 normalises the number,
  it never turns a token into a number).
* **§5.3 pins:** the mood tables (off ids `{"0", "ID0", "778", "ID778"}`,
  all-on `"777"` and its `ID` form),
  circuit level-state map (with `EIBDimmer`), and kelvin-key fallback order
  and validity rule are capability
  tables — generate or pin them by test so this file and code cannot
  drift, and the pin says *texts*. The
  fiction check "`activeScene` is not a ColorPickerV2 state" stays
  regression-tested.
* **Frozen public names:** class `LightControllerV2` / `Dimmer` /
  `EIBDimmer` / `ColorPickerV2` / `LightsceneRGB` /
  `CentralLightController`, the shipped mood read path
  (`lcv2_mood_id`, `lcv2_mood_is_off`, `lcv2_is_on`,
  `lcv2_plain_turn_on_command`, `Mood`, `parse_mood_list`,
  `OFF_MOOD_IDS`, `ALL_ON_MOOD_ID` — §Mood ids are text tokens changes
  their id type to `str`) and their shipped command-builder names
  (`command_turn_on`, `command_turn_off`, `command_change_mood`,
  `command_plus`, `command_minus`, `command_learn`, `command_presence`,
  `command_on`, `command_off`, `command_set_position`, `command_hsv`,
  `command_temp`, `command_set_brightness`, `command_scene`) are the
  interface R.3 must keep (owner decision N6 discipline: prompts and
  consumers follow the shipped names).
* **Open flips:** LC-A.9-1 (on-state, all-on/off ids, plain-turn-on
  order), LC-A.9-2 (planning precedence, 4000 K default, kelvin keys),
  LC-A.9-3 (scene spelling), LC-R.2c-2 (argument separator and decimal
  format).
