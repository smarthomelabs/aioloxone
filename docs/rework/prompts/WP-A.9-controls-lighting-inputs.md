# WP-A.9: Controls: lighting, switching and inputs

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.9-controls-lighting-inputs` off `main` |
| Depends on | WP-A.8 (merged: `structure/`, `controls/__init__.py` registry, area stubs) |
| Runs in parallel with | WP-A.10, A.11, A.12 (each owns other `controls/<area>.py` files), A.3–A.7; must not run with another WP that edits `controls/lighting.py` or `controls/inputs.py` |
| Size | M (≈ 2 days) |
| Owner | none. Live checks added here are run later by the owner (house has LCV2 ×20, Dimmer ×36, Switch, ColorPickerV2 Rgb ×3, LightsceneRGB ×2) |

You work in a git worktree of `aioloxone`:

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.9 -b wp/A.9-controls-lighting-inputs main
cd ~/github/wt/aioloxone-A.9
```

Read first: `AGENTS.md`, `src/aioloxone/protocol/AGENTS.md`,
`.agents/skills/loxone-protocol/SKILL.md`, `.agents/skills/aioloxone-lib/SKILL.md`,
`.agents/skills/live-check/SKILL.md`; the fork's research
`/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/04-loxone-protocol-and-features.md`
§3.1 (lighting) and §3.7 (inputs), `01-current-state-audit.md` §3.2 (live-verified semantics) and
`docs/rework/prompts/README.md` §4.

## Goal

Typed control classes for every lighting, switching and input type the
integration needs for 1.0, with the fork's live-verified semantics ported
as named, pure helpers:

1. Each type has a frozen `…States` dataclass (state name → state uuid,
   optional states `None`), a typed details dataclass, a `Control[T]`
   subclass registered in `controls/lighting.py` / `controls/inputs.py`
   `TYPES`, value decoders (raw state value → typed value) and command
   builders that return the command string for `protocol/commands.io()`.
2. The helpers speak Loxone semantics in neutral types (percent 0–100,
   Kelvin, `bool | None`); no Home Assistant scale (0–255 brightness) and no
   HA import.
3. Every rule that is inferred stays behind a named helper with an
   `LC-A.9-<n>` entry; nothing the fork marked open is promoted to fact.

## Inputs

### Port from (fork at `d266d8e`, `/Users/alexandergeeraerts/github/PyLoxone`)

Port behaviour, not structure. The fork works on raw dicts and HA classes;
you work on the A.8 typed `Control`.

- `custom_components/loxone/lights/lightcontroller.py:22-210`:
  `OFF_MOOD_ID`, `OFF_MOOD_IDS = frozenset({0, 778})` (`:34`),
  `ALL_ON_MOOD_ID = 777` (`:44`), `CIRCUIT_LEVEL_STATES` (`:49`),
  `lcv2_mood_id` (`:57`), `lcv2_mood_is_off` (`:77`), `lcv2_is_on` (`:82`),
  `lcv2_plain_turn_on_command` (`:126`), `_numeric_level` (`:164`),
  `lcv2_circuit_level` (`:178`). Master sub-control detection (`details.masterValue`
  / `masterColor`, sub-control keys `<uuid>/AI<n>`, `<uuid>/masterValue`).
- `custom_components/loxone/scene.py:22` `parse_mood_list` (mood list JSON →
  `[(id, name)]`); moods are also consumed by B.7.
- `custom_components/loxone/helpers.py:279-340` `map_range`, `hass_to_lox`,
  `lox_to_hass`, `lox_to_hass_range`, `hass_to_lox_range` (dimmer min/max
  rescale; brightness 1–2 must not round to off). Port as percent ↔ Loxone
  position on `min..max`; the 0–255 step moves to the integration.
- `custom_components/loxone/lights/dimmer.py:17-173` (`LoxoneDimmer`,
  `EIBDimmer`): states `position`, `min`, `max`, `step`; commands `on`,
  `off`, `{pos}`.
- `custom_components/loxone/lights/colorpickers.py`: `DEFAULT_TURN_ON_KELVIN`
  (`:23`), `DEFAULT_MIN_KELVIN`/`MAX` (`:29-30`), `color_temp_range` (`:33`,
  TWMin/TWMax), `plan_turn_on` (`:65`), `plan_temp_turn_on` (`:95`), the
  `hsv(h,s,v)` / `temp(b,K)` / Lumitech parsing in `TunableWhiteLight` (`:128`),
  `RGBColorPicker` (`:240`), `LumiTech` (`:360`).
- `custom_components/loxone/lights/switch.py` (LCV2 Switch circuit; `is_on`
  `None` until known), `switch.py:71-275` (`LoxoneTimedSwitch`,
  `LoxoneSwitch`).
- `custom_components/loxone/button.py:68-185` (`LoxoneButton`,
  `LoxoneUpDownDigitalButton`): commands `pulse`, `UpOn`/`DownOn`.
- `custom_components/loxone/select.py:72` `build_option_maps` (Radio),
  `:175-245` `lightscene_scene_lookup`, `lightscene_active_scene_option`,
  `lightscene_scene_command` (LightsceneRGB).
- `custom_components/loxone/number.py:46-234` (`LoxoneNumber` Slider,
  `LoxoneValueSelector`, defaults `:178-179`).
- `custom_components/loxone/text.py:22-47` `MAX_TEXT_LENGTH`,
  `text_input_command` (encode only `%`, `/`, `?`, `#`; WP-7.8 relaxed it).
- `custom_components/loxone/binary_sensor.py:95` `digital_value_is_on`,
  `:129-168` `_normalize_label`, `_category_device_class`,
  `infer_digital_device_class` (the inference returns a neutral enum here;
  the HA device class mapping stays in B.13).
- `custom_components/loxone/sensor.py:345-372` `_is_numeric_format`,
  `_analog_value`; `:1446-1472` `TEXT_STATE_MAX_LENGTH`,
  `text_state_icon_and_color`.
- Fork tests to mine for cases (literals, not harness):
  `tests/test_lcv2_state.py`, `tests/test_lights.py`,
  `tests/test_colorpicker_range.py`, `tests/test_cov_event_handlers_lights.py`,
  `tests/test_select_mapping.py`, `tests/test_value_selector.py`,
  `tests/test_text_state.py`, `tests/test_wp73_entity_state.py`,
  `tests/test_safe_decoders.py`, `tests/test_wp610_nfc_lightscene.py`
  (LightsceneRGB part), `tests/test_digital_device_class.py`.

### Research and specification

- Structure File v17 (`~/Library/Caches/pyloxone/StructureFile-v17.txt`):
  LightControllerV2 (from line ~4077), Dimmer (~2440), ColorPickerV2 (~2181),
  LightsceneRGB (~4252), Pushbutton (~4757), Radio (~4851), Slider (~5194),
  Switch (~5702), TextState (~5748), TextInput (~5759), TimedSwitch (~5774),
  UpDownLeftRight digital (~5823) and analog (~5849), ValueSelector (~5873),
  InfoOnlyAnalog (~2933), InfoOnlyDigital (~2949). Grep the type name; quote
  only facts, never long passages.
- Fork live checks: `docs/review/LIVE-MINISERVER-CHECKS.md` #13, #16, #18,
  #22, #25, #29, #30, #31.
- R4 §3.1, §3.7; R1 §3.2 rows LCV2, Dimmer, text input.

### Code from earlier WPs

- `aioloxone.structure` (A.8): `Control`, `Structure`, `ControlRestrictions`,
  `LockState`, `parse_format`/`clean_unit`, sub-control access.
- `aioloxone.controls` (A.8): `Control[T]` base, registry assembling
  `TYPES` from each area module; `controls/lighting.py` and
  `controls/inputs.py` exist as stubs.
- `aioloxone.protocol.commands` (A.4): `io(uuid, cmd)`; `text_input_command`
  lives there if A.4 ported it, otherwise add it to `controls/inputs.py`
  and say so in the report.

## Deliverables

- `src/aioloxone/controls/lighting.py`: `LightControllerV2`, `Dimmer`,
  `EIBDimmer`, `ColorPickerV2` (variants `Rgb`, `TunableWhite`, `Lumitech`
  as an enum on details `pickerType`), `LightControllerSwitch` (circuit
  `Switch`), `LightsceneRGB`, `CentralLightController` (model only:
  `details.controls`, no commands). Helpers (public, documented):
  `lcv2_mood_id`, `lcv2_mood_is_off`, `OFF_MOOD_IDS`, `ALL_ON_MOOD_ID`,
  `lcv2_is_on(active_moods, master_position, circuit_levels) -> bool | None`,
  `lcv2_plain_turn_on_command(mood_list) -> str`, `lcv2_circuit_level`,
  `parse_mood_list(raw) -> tuple[Mood, ...]`, `percent_to_position(pct,
  min, max)`, `position_to_percent(pos, min, max)`,
  `parse_color(raw) -> HsvColor | TempColor | None`,
  `color_temp_range(details) -> tuple[int, int]`, `hsv_command`,
  `temp_command`, `lightscene_*` helpers.
- `src/aioloxone/controls/inputs.py`: `Switch`, `TimedSwitch`,
  `Pushbutton` (details `type`: 511 scene, 71 VI → `PushbuttonKind`),
  `UpDownDigital`, `UpDownAnalog` (new: `value`, `error`; details `min`,
  `max`, `step`; command `{value}`), `Slider`, `ValueSelector`, `Radio`,
  `TextInput`, `InfoOnlyAnalog`, `InfoOnlyDigital`, `InfoOnlyText`,
  `TextState`. Helpers: `digital_value_is_on`, `infer_digital_kind`
  (neutral enum: door, window, motion, … from `details.text.on/off` and
  category), `analog_value`, `text_state_icon_and_color`,
  `text_input_command`, `radio_options(details) -> tuple[RadioOption, ...]`,
  `updown_pulse_command(direction)`.
- Each class: `states: <Type>States`, `details: <Type>Details`,
  `decode(state_name, raw) -> typed value`, command builders as methods
  returning `str`; `TYPES = (...)` tuple at module end.
- `tests/controls/test_lighting.py`, `tests/controls/test_inputs.py`
  (parametrised literals) and `tests/controls/test_lighting_structure.py`
  (parse the synthetic structure fixture from A.8 and assert every control of
  these types becomes the right class with the right state uuids).
- Synthetic overlay fixture `tests/fixtures/controls/A.9.json` with one LCV2
  with master and one without, sub-controls `<uuid>/AI<n>` and
  `<uuid>/masterValue`, one UpDownAnalog, one Pushbutton type 511 (shapes
  from R4 / the fork's WP-7.1 description; synthetic uuids and names only).

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Mood id 0 is always off; `changeTo/{id}` plays a mood | D | SF v17 LightControllerV2 | `lcv2_mood_is_off` | – |
| 778 is an off mood | I (upstream install) | fork `lightcontroller.py:34` docstring | `OFF_MOOD_IDS` | F#29 → `LC-A.9-1` |
| Manual mode (`activeMoods == []`) follows master, else circuits; unknown until first `activeMoods` | I | fork `lcv2_is_on` | `lcv2_is_on` | `LC-A.9-1` |
| Plain turn-on: first non-off mood of `moodList`, else `plus`; no `changeTo/99` | I | fork WP-7.1 | `lcv2_plain_turn_on_command` | `LC-A.9-1` |
| Dimmer min/max rescale both ways; 1–2 % does not round to off | O (live-verified, HA 128 → Loxone 75 on a 50–100 circuit) | fork `helpers.py:302-340` | `percent_to_position` | – |
| ColorPickerV2 `hsv()` / `temp(b,K)` grammar | D | SF v17 ColorPickerV2 | `parse_color` | – |
| TW range from `TWMin`/`TWMax`, defaults 2700–6500 K, turn-on 4000 K | I (defaults) | fork `colorpickers.py:23-63` | `color_temp_range` | F#13/F#30 → `LC-A.9-2` |
| LightsceneRGB write commands | I, **inconclusive live** (2026-09-10) | fork LIVE #22 | `lightscene_scene_command` | `LC-A.9-3` |
| Pushbutton `type` 511 = scene, 71 = VI | D (confirm in SF) | R4 §3.7 | `PushbuttonKind` | – |
| UpDownDigital pulse: `PulseUp`/`PulseDown` documented, fork sends `UpOn` | D vs fork | R4 §3.7, fork LIVE #18 | `updown_pulse_command` | `LC-A.9-4` |
| TextInput: encode only `%`, `/`, `?`, `#` | I | fork `text.py:25`, WP-7.8 | `text_input_command` | F#31 → `LC-A.9-5` |
| Digital value parsing: numbers `> 0` on; numeric strings as numbers; `on`/`off` any case; else keep previous | O/I | fork `binary_sensor.py:95` | `digital_value_is_on` | – |
| InfoOnlyDigital kind inference from on/off texts | I | fork `binary_sensor.py:152`, LIVE #16 | `infer_digital_kind` | F#16 → `LC-A.9-6` |
| TextState icon/colour payload | I | fork LIVE #25 | `text_state_icon_and_color` | F#25 → `LC-A.9-7` |

Fork fiction removed: `ON_MOOD_ID = "99"` (no source), the LCV2 `Switch`
circuit starting as the string `"unknown"`. Confirm every [D] row in the
Structure File; if the text contradicts the fork, follow the text, keep the
fork value behind the helper and write the contradiction into the LC entry.

## Tests

- Pure helpers: parametrised literals for every row above, including the
  WP-7.1 matrix (`[0]`, `[778]`, `[0, 778]` off; `[3]`, `[0, 3]` on; `[]`
  with master 0/57; masterless with circuits 0, dimmer 40, switch on;
  unknown before `activeMoods`), dimmer ranges (0–100, 50–100, 1 %, 99 %),
  colour strings (`hsv(120,100,50)`, `temp(80,3000)`, malformed → `None`),
  text encoding (`SET(Ap;Fav;4)` unchanged, `a/b%c` encoded).
- Structure: every type above in the A.8 synthetic fixture plus the A.9
  overlay maps to its class; optional states missing → `None`, never
  `KeyError`; unknown sub-control types tolerated.
- Command builders: exact strings, compared with `protocol.commands.io()`
  output where relevant.
- **Non-vacuity proof:** reintroduce `changeTo/99`, `master or 0`, the
  `[778]`-only off rule, rounding 1 % to 0 and full percent-encoding of text
  input, one at a time; run the new tests; record failing test names in the
  commit bodies; restore.

## Documentation

- `CHANGELOG.md` `## Unreleased`: "Added: typed lighting and input controls…"
  in prose, citing fork files and F#29/F#30/F#31.
- `LIVE-CHECKS.md`: `LC-A.9-1` … `LC-A.9-7` (Where / The doubt / Test
  (read-only first) / Pass / Fail), each referencing its fork number.
- `docs/controls/lighting.md` and `docs/controls/inputs.md`: one table per
  type (states, commands, helper, evidence tag).

## Out of scope

Home Assistant mapping (B.6, B.7, B.13–B.19), scene entity creation,
LightController v1 / ColorPicker v1 (post-1.0), LCV2 `addMood`/`removeMood`,
daylight/sequence effects, sending anything to a Miniserver.

## Rules

- Do not push, tag, publish, open PRs or post on GitHub. Never contact the
  live Miniserver or Home Assistant; never call `mcp__loxone__*`.
- No HA imports; no I/O in `controls/`. No new dependency.
- Never copy from the owner's private structure file; shapes only.
- Ruff targets py313 on purpose. `mypy --strict` clean.
- Small commits, conventional subjects (`feat(controls): …`), bodies
  citing fork paths and live-check numbers, ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.

## Verification

```
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
```

## Report

README §4.8, plus: the list of types with their class names; each [D] fact
you confirmed (with the Structure File line) or could not; the live checks
the owner must run before B.6/B.7 ship (at least `LC-A.9-1`).
