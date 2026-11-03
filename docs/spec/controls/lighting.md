# Lighting controls — behaviour spec

Families: `LightControllerV2`, `Dimmer`, `EIBDimmer`, `ColorPickerV2`,
`LightsceneRGB`, `CentralLightController`. Shared rules (command
construction, number format, truthiness, clamping): [README](README.md).
Source anchors: *Structure File* v17 §LightControllerV2 (4077-4251),
§LightController (4037), §LightsceneRGB (4252-4273), §ColorPickerV2
(2181-2281), §Dimmer (2440-2464); v16 §ColorPickerV2 (2166-2270).

## LightControllerV2

Registered type name: `LightControllerV2` [D].

### States and details

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| active moods | `activeMoods` | JSON array of mood ids → tuple of ints; unparseable → no information | [D §LCV2 4089-4091] |
| mood list | `moodList` | JSON array of objects `name`, `shortName` (12.4.2.24+), `id`, `t5`, `static`, `used` (bitmask 0/1/2/4/8) → tuple of mood records, array order is the list order | [D §LCV2 4092-4121] |
| favourite / additional moods | `favoriteMoods`, `additionalMoods` | JSON id arrays → tuples | [D §LCV2 4122-4127] |
| circuit names | `circuitNames` | key-value JSON (11.3.1.26+) | [D §LCV2 4128-4132] |
| daylight config | `daylightConfig` | JSON object `from`/`until` minutes since midnight, `mode` 0 sunrise-sunset / 1 custom, `type` per-circuit 4 direct / 5 indirect (13.0+) | [D §LCV2 4133-4145] |
| presence | `presence` | integer bitmask: bit0 allowed by DisP input, bit1 allowed by App setting, bit2 presence used on the control. Presence is allowed **iff both bit0 and bit1 are set** (`ctl-lt-030`) | [D §LCV2 4146-4152] |
| master brightness / colour | `details.masterValue`, `details.masterColor` | uuids of sub-controls. The document says `masterValue` "will always be present"; field reality disagrees — the key was missing on 13 of 20 surveyed controllers [O LC-A.9-1]. Treat both as optional: missing → `None`, never a key error. `masterColor` legitimately appears only when a ColorPickerV2 sub-control exists [D §LCV2 4080-4086] | [D + O] |

Sub-controls: one per light circuit plus optional master brightness
(Dimmer-typed) and master colour (ColorPickerV2-typed); circuit types are
`Dimmer`, `ColorPickerV2`, `Switch` [D §LCV2 Subcontrols 4218-4235]. The
circuit level state is the circuit's own brightness state (`position` for
Dimmer, `color` for ColorPickerV2, `active` for Switch) [D + S]; a Switch
circuit reads as brightness 0 % or 100 %, and Dimmer / ColorPickerV2
circuits pass their value through [S].

### On-state — the decision order

* Mood id **0 is "off"** [D §LCV2 Commands 4155: "The moodID 0 is always
  'off'"]. The id **778** belongs to the off set next to 0, and **777**
  is the "all on" mood: both ids appear in real project mood lists but
  in no document [I — LC-A.9-1; helper `mood ids → off/all-on` is one
  table].
* The on-state is decided in exactly this order (vectors `ctl-lt-004…
  007`, `ctl-lt-021`), first deciding step wins:

  1. **Mood axis** — `activeMoods` supplies a mood id *outside* the off
     set → **on**; a supplied non-empty array holding only off-set ids
     (0, 778) → **off** [D §LCV2 Commands 4155 + I off-set LC-A.9-1].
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
  [D absence, §LCV2 Commands]. Intended order: play mood **777** when the
  mood list holds it, else the first non-off mood of the list, else
  `plus` ("Changes to the next mood") [I order — LC-A.9-1; the `plus`
  fallback itself is [D]; vectors `ctl-lt-022…024`]. A mood id of 99 is
  documented nowhere and must not be sent.

### Commands

| Action segment | Arguments | Source |
|---|---|---|
| `changeTo/{moodId}` | mood id; deactivates the others | [D §LCV2 4153-4156] |
| `changeTo/0` | the off command (mood 0) | [D §LCV2 4155] |
| `plus` / `minus` | next / previous mood | [D §LCV2 4196-4200] |
| `learn/{moodId}/{moodName}` | learn current outputs; ids < 8 bind to the T5 input; also renames | [D §LCV2 4183-4187] |
| `presence/on` / `presence/off` | enable/disable presence | [D §LCV2 4229-4231] |

The type's remaining documented mood-editing commands
(`addMood`, `removeMood`, `move*`, `delete`, `setmood*`,
`setcircuitnames`, `setdaylightconfig`) are out of modelled scope
(WP-R §5.6): the library models moods, on/off, learn and presence only.

**Range classes (README §Arguments out of range):** `changeTo/{moodId}`
is an **enumeration** — an id outside the block's mood list is refused
with `argument_out_of_range`, never sent (`ctl-lt-025`). All colour and
brightness builders are **continuous scales** and clamp: percent and
brightness to 0–100, kelvin into the picker's `TWMin`/`TWMax`
(§Turn-on planning).

## Dimmer

Registered name `Dimmer` [D §Dimmer 2440-2464].

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| position | `position` | finite number; booleans are not numbers → no information | [D + S] |
| min / max / step | `min`, `max`, `step` | numbers; optional, missing → `None` | [D] |

Commands:

* `on` — "Sets the Dimmer to the last known position" [D §Dimmer 2452].
* `off` — position to 0 [D §Dimmer 2454].
* `{pos}` — set position, formatted by the shared number rule (README):
  `75`, `75.5`, and **`0` for an explicit zero** (owner decision N7 — a
  0 % request must reach the wire as 0, never fall through to the last
  level or a default) [D §Dimmer 2456-2459 + S].

The server clamps out-of-range positions ("over max → max, under min →
min") [D §Dimmer 2460-2464]; the library clamps first (percent is a
continuous scale, README §Arguments out of range) and never rounds a
non-zero request down to 0 [O LC-F.10-3, the 2026-09-10 run restated].

### Percent ↔ position rescale

Consumers drive a Dimmer circuit in **percent (0–100)** while the block
reports and accepts `position` on its own `min`/`max` scale [D §Dimmer
2440-2464 — `position`, `min`, `max`, `step` states]. Two named
functions do the rescale, in exact arithmetic: **no rounding in either
direction** — the shared shortest-form number rule (README §Numbers) is
the only formatting step and rounding is the consumer's display concern
[S]; both directions are pinned by `ctl-lt-009…012`, whose live anchor is
**LC-F.10-3** (consumer full-scale mapped to the mid position of a
min-50/max-100 circuit; brightness steps 1–2 must not become off).

* `percent_to_position(percent, min, max)`:
  * `percent == 0` → `0.0` — **zero is off and is never rescaled**, so a
    0 % request can never land inside the min dead-band (owner decision
    N7) [S + O LC-F.10-3];
  * otherwise `min + percent × (max − min) ÷ 100`, percent clamped to
    0–100 first;
  * `min` or `max` missing → the percent passes through unrescaled [S].
* `position_to_percent(position, min, max)`:
  * `position ≤ min` → `0.0` — at or below the block's minimum the
    circuit reads as *off*: `min` is the smallest position the hardware
    reports while on (`ctl-lt-026`) [O LC-F.10-3 + S];
  * otherwise `(position − min) × 100 ÷ (max − min)`, clamped to 0–100;
  * `min` or `max` missing → the position passes through unrescaled [S].

The `position` scale itself is the block's own units — the same domain
as `min`/`max`, documented as the current position value, not a 0–1
fraction [D §Dimmer 2450-2451 + O LC-F.10-3].

`EIBDimmer` behaves exactly like `Dimmer` — same states, same commands
[O field-observed]; the name is absent from both structure-file documents
and is present in the Config binary's type inventory [R control-classes.md
wire-type census; LC-A.9 family does not gate it].

## ColorPickerV2

Registered name `ColorPickerV2`; occurs only as a LightControllerV2
sub-control [D §ColorPickerV2 2181-2183].

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| colour | `color` | text: `hsv(h,s,v)` → (hue, saturation, value) 0-100 each, or `temp(brightness,kelvin)`; any other text or junk → no information. Spaces around commas are tolerated on read | [D §ColorPickerV2 2203-2206] |
| sequence | `sequence` | JSON object `colors` (list of colour strings), `interval` (60-3600 s), `type` (0 rgb / 2 daylight, 13.0+), `mode` (4 direct / 5 indirect, daylight only) | [D §ColorPickerV2 2207-2224] |
| sequence index | `sequenceColorIdx` | int; **-1** means the sequence is inactive; otherwise index into `colors` (`ctl-lt-031`) | [D §ColorPickerV2 2225-2229] |
| picker type | `details.pickerType` | `Rgb` / `Lumitech` (colour + temperature) or `TunableWhite` (temperature only) | [D §ColorPickerV2 2194-2199, 2282-2287] |
| kelvin range | `details.TWMin`, `details.TWMax` | documented keys since 15.0, defaults 2700 / 6500; the v16 spelling is `minKelvin` / `maxKelvin` [D v17 §ColorPickerV2 2185-2193; D v16 2175-2183]. Read `TWMin`/`TWMax` first, fall back to the v16 pair, then to the defaults (`ctl-lt-029`); which key a given firmware writes is unverified [I — LC-A.9-2, helper `color temp range` reads both spellings] |

There is **no** `activeScene` state on ColorPickerV2 in v16 or v17 (the
`activeScene` listings there belong to Lightscene/LightsceneRGB) [D
absence]; an earlier model published one — that state is fiction and must
not return.

Commands:

| Action segment | Arguments | Source |
|---|---|---|
| `hsv({h},{s},{v})` | each 0-100 | [D §ColorPickerV2 2261-2262 documents `hsv({hue},{saturation},{value})`; the builder emits that documented, unspaced form — older field traffic with `", "` is unverified as *required*, and the separator constant is the one-line flip under **LC-R.2c-2**. Reads tolerate spaces around commas either way] |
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
| colour | `color` | colour string, same grammar as ColorPickerV2's `color` | [D §LightsceneRGB 4260-4262] |
| per-channel rgb | `red`, `green`, `blue` | int 0-255 each — states observed on real blocks, not in the v17 section | [O field-shape] |
| scene list | `details.sceneList` | "an array of scene names" [D §LightsceneRGB 4256-4257]; field deliveries have also carried an id→name mapping — accept array and mapping shapes, order otherwise preserved | [D + O field-shape] |

Commands:

| Action segment | Meaning | Source |
|---|---|---|
| `{sceneNumber}` | activate the scene — the documented argument is the **number** | [D §LightsceneRGB 4266-4267] |
| `{sceneNumber}/learn` | overwrite the scene with the current colour; never creates a missing scene | [D §LightsceneRGB 4268-4270] |
| `on` | all on | [D §LightsceneRGB 4264-4265] |
| `off` | scene 0, "all off" | [D §LightsceneRGB 4262-4263] |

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
  "off", never "last position"); mood ids 0 and 778 (falsy/near-zero ids
  that *are* meaningful); `activeMoods` `[]` vs missing (both are *no
  mood information*: the order falls through to circuits, master,
  unknown; neither asserts "all moods off"); `sequenceColorIdx` -1 and 0 (-1 is a sentinel,
  0 is a valid index); brightness 0 on `hsv`/`temp` states; Switch-circuit
  `active` 0; `masterValue` present-but-null treated as absent [O
  LC-A.9-1]; `moodId` arriving as the string `"7"` decodes as 7 (README
  rule 4).
* **§5.3 pins:** the mood tables (off ids {0,778}, all-on 777), circuit
  level-state map, and kelvin-key fallback order are capability tables —
  generate or pin them by test so this file and code cannot drift. The
  fiction check "`activeScene` is not a ColorPickerV2 state" stays
  regression-tested.
* **Frozen public names:** class `LightControllerV2` / `Dimmer` /
  `EIBDimmer` / `ColorPickerV2` / `LightsceneRGB` /
  `CentralLightController` and their shipped command-builder names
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
