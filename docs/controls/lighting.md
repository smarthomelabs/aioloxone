# Lighting controls (WP-A.9)

Typed classes for lighting blocks in `aioloxone.controls.lighting`.
One section per registered type: typed states, typed details, `decode`
streams, command builders. Evidence tags: [D] *Structure File* v17
section, [O] observed (fork field notes / 2026-09-10 live run), [X] other
implementation, [R] reverse-engineered, [I] inferred — every [I] names a
live check in [`LIVE-CHECKS.md`](../../LIVE-CHECKS.md). Command builders
return the **command part** only (the `<uuid action>` prefix and URL
escaping are the transport's job, A.4+).

## LightControllerV2

`LightControllerV2` — states and details are all optional per structure
variant (missing → `None`, never `KeyError`) [O].

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `active_moods`, `favorite_moods`, `additional_moods`, `mood_list`, `presence`, `circuit_names`, `daylight_config` | [D LightControllerV2 States] |
| `typed_details` | `master_value`, `master_color` — both optional: [D] says `masterValue` "will always be present", the fork saw it missing on 13 of 20 controllers (LC-A.9-1) [O] | [D/O] |
| `master_control` / `master_color_control` | the `<uuid>/masterValue` (`.AI0` fallback) and `<uuid>/masterColor` sub-controls, or `None` | [O fork `lightcontroller.py:245`] |
| `circuit_controls` | sub-controls excluding the masters | [O fork] |
| `decode` | `*Moods` → `tuple[int, ...]` or `None`; `moodList` → `tuple[Mood, ...]`; `presence` → bitmask `int`; JSON states parsed, junk → `None` | [D] |
| `command_turn_on(mood_list=None)` | all-on 777 → first non-off mood → `plus` (never the fork's fictional `changeTo/99`) | [I, LC-A.9-1] |
| `command_turn_off()` | `changeTo/0` | [D] |
| `command_change_mood(id)` | `changeTo/{id}` | [D] |
| `command_plus()` / `command_minus()` | `plus` / `minus` | [D] |
| `command_learn(id, name)` | `learn/{id}/{name}` | [D] |
| `command_presence(enabled=…)` | `presence/on` / `presence/off` | [D] |

On-state helpers: `lcv2_mood_is_off` (id 0 or name "off"/"uit" [I]) and
`lcv2_is_on` (on when any non-off mood is active) — LC-A.9-1. Circuit
levels: `lcv2_circuit_level` maps a `Switch` circuit to 0/100 and passes
Dimmer/ColorPicker values through [O]. An `EIBDimmer` sub-control counts
as a circuit too (`circuit_controls`), its `position` passed through like a
Dimmer's [R + I, LC-A.9-8].

`LightControllerSwitch` is a documented subclass of `inputs.Switch` for
LCV2 circuits; it is **not registered** in `TYPES` (the circuit type
string is `Switch` itself — [D LightControllerV2 Subcontrols]).

## Dimmer / EIBDimmer

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `position`, `min`, `max`, `step` | [D Dimmer] |
| `typed_details` | empty — v17 documents no details; `layout` stays in `Control.raw` | [D] |
| `decode` | any documented state → finite float; `bool` is not a number | [D/O] |
| `command_on()` / `command_off()` | `on` / `off` | [D] |
| `command_set_position(p)` | `{position:g}` | [D] |

`EIBDimmer` behaves like `Dimmer` [O via fork]; no Structure File version
names it [R, R4 §3.8].

## ColorPickerV2

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `color`, `active_scene`, `sequence_color_idx`, `sequence` | [D ColorPickerV2] |
| `typed_details` | `picker_type` (`Rgb`/`Lumitech`/`TunableWhite`), kelvin range | [D] |
| `color_temp_range` | `TWMin`/`TWMax`, v16 fallback `minKelvin`/`maxKelvin`, defaults; each end must be a whole number above 0, and a pair with min ≥ max falls back to 2700/6500 | [D/I, LC-A.9-2] |
| `decode` | `color` → `HsvColor`/`TempColor` via `parse_color`; `sequenceColorIdx` → int (−1 = none); junk → `None` | [D] |
| `command_hsv(h, s, v)` | `hsv(b, s, v)` | [D] |
| `command_temp(brightness, kelvin)` | `temp(brightness, kelvin)` (spaced, as the fork sends live) | [O] |
| `command_set_brightness(v)` / `command_turn_off()` | `setBrightness/{v}` / `setBrightness/0` | [D/O] |

Pure planning helpers (unit conversions ported from the fork, defects
fixed): `parse_color`, `percent_to_position` / `position_to_percent`
(0 → min, never rounds a non-zero request to 0 = off, PC-18),
`plan_turn_on` (RGB) and `plan_temp_turn_on` (TunableWhite) —
coordinate-system precedence and defaults are [I], LC-A.9-2.

## LightsceneRGB

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `color`, `active_scene`, `red`/`green`/`blue` [O] | [D/O] |
| `typed_details` | `scene_list` raw (list or id→name mapping) | [D sceneList] |
| `scene_options` | `(options, raw_labels)` for a select entity | [I, LC-A.9-3] |
| `decode` | `color` → colour, `activeScene`/rgb → int | [D/O] |
| `command_on()` / `command_off()` | `on` / `off` | [D] |
| `command_scene(n)` | `{sceneNumber}` | [D] |
| `command_learn(n)` | `{sceneNr}/learn` | [D] |

The fork sent `scene/{name}` instead of the documented number — kept as
`lightscene_scene_command_by_name` [X]; the contradiction is LC-A.9-3
(F#22 inconclusive).

## CentralLightController

`typed_details.controls` → `tuple[CentralControlRef, ...]` (`uuid` +
numeric `id`, junk entries skipped) [D Central Objects]; no own state
streams documented [D].

## Tests

`tests/controls/test_lighting.py` (pure helpers),
`tests/controls/test_lighting_classes.py` (classes: decode matrix +
exact commands), `tests/controls/test_lighting_structure.py` (structure
mapping over the synthetic fixtures). Non-vacuity: see
`docs/rework/reports/WP-A.9.md`.
