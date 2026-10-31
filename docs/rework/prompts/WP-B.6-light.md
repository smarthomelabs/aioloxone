# WP-B.6: light (LightControllerV2, Dimmer, ColorPickerV2, circuits, LightsceneRGB)

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.6-light` off `main` |
| Depends on | WP-B.5 (registry, entity, parity scaffold), WP-A.9 (lighting controls), both merged; `~/github/aioloxone` at a `main` that contains A.9 |
| Runs in parallel with | every other platform WP (B.7–B.24), B.25, B.29, C.1; must not run with another WP that edits `light.py` |
| Size | M (≈ 2 days) |
| Owner | hardware, after merge: live checks `F#29`, `F#30` and `LC-B.6-*` on the house (20 LCV2, 3 RGB pickers). Not blocking the merge. |

You work in a git worktree of `ha-loxone-miniserver`:

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.6 -b wp/B.6-light main
cd ~/github/wt/ha-loxone-miniserver-B.6
```

Read first: `AGENTS.md`, `custom_components/loxone_miniserver/AGENTS.md`,
`.agents/skills/ha-integration-dev/SKILL.md`, `.agents/skills/ha-testing/SKILL.md`,
`.agents/skills/loxone-protocol/SKILL.md`; the prompts README
(`/Users/alexandergeeraerts/github/PyLoxone/docs/rework/prompts/README.md`
§2 file ownership, §4 conventions); research
`/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/04-loxone-protocol-and-features.md`
§3.1 (lighting) and `01-current-state-audit.md` §3.2, §4.3.

## Goal

1. Every light the fork creates is created again with the same unique id
   and entity id: 18 records of domain `light` in the fork's
   `entity_names.json`.
2. LightControllerV2 (LCV2): on/off from moods, master and circuits
   (unknown until `activeMoods` arrives); plain turn-on through the named
   helper; moods exposed as `effect` list; `effect` selects a mood
   (`changeTo/{id}`); turn-off `changeTo/0`.
3. LCV2 circuits (sub-controls `<uuid>/AI<n>`, `masterValue`,
   `masterColor`) as their own lights, **disabled by default** (fork
   parity: the 9 circuit records are `disabled: true`); the option
   `generate_lightcontroller_subcontrols` from B.4 keeps its fork meaning.
4. Dimmer / EIBDimmer: brightness rescaled to the control's `min`/`max`
   both ways; brightness 1–2 never rounds to off (live-verified).
5. ColorPickerV2: `Rgb` → HS + brightness, `TunableWhite` → color_temp
   (Kelvin range from `TWMin`/`TWMax`), `Lumitech` → both; explicit
   `supported_color_modes`; no mireds.
6. LightsceneRGB as a light (on/off, RGB channels) exactly as the fork,
   its write path kept behind the existing helpers (F#22 inconclusive).
7. Every write is sent through the B.5 command decorator; the state
   changes only when the Miniserver confirms it.

## Inputs

### Port from (fork at `d266d8e`; port behaviour, not structure)

- `custom_components/loxone/light.py:28-60` LoxoneLights / ColorPickerTypes
  / `picker_class_for`; `:79-136` LightsceneRGB channel helpers;
  `:138-222` `LoxoneLightsceneRGB`; `:239-357` `async_setup_entry`
  (which controls become lights, sub-control handling, `enabled_default`).
- `custom_components/loxone/lights/lightcontroller.py:22-210`
  (`OFF_MOOD_IDS`, `ALL_ON_MOOD_ID`, `lcv2_mood_id`, `lcv2_is_on`,
  `lcv2_plain_turn_on_command`, `lcv2_circuit_level`) and `:211-515`
  `LoxoneLightControllerV2` (effects, event handler, turn on/off).
  The helpers themselves live in `aioloxone.controls.lighting` after A.9;
  do not copy them again.
- `custom_components/loxone/lights/dimmer.py:17-173` (`LoxoneDimmer`,
  `EIBDimmer`), `helpers.py:279-340` range mapping (now in A.9).
- `custom_components/loxone/lights/colorpickers.py:23-381`
  (`color_temp_range`, `plan_turn_on`, `plan_temp_turn_on`,
  `TunableWhiteLight`, `RGBColorPicker`, `LumiTech`).
- `custom_components/loxone/lights/switch.py:10-86` (`LoxoneLightSwitch`).
- Fork tests to mine for cases (rewrite on the new harness, do not copy
  their mocks): `tests/test_lights.py` (747 lines), `tests/test_lcv2_state.py`,
  `tests/test_colorpicker_range.py`, `tests/test_cov_event_handlers_lights.py`,
  `tests/test_wp610_nfc_lightscene.py` (LightsceneRGB part).

### Research

- R4 §3.1: LCV2 states/commands, ColorPickerV2 `hsv()` / `temp()`, Dimmer
  `min`/`max`/`step`, LightsceneRGB "no colour-set command is documented".
- R1 §3.2 rows LCV2, Dimmer; R2 §2.11 (light kelvin, explicit color modes).
- Fork `docs/review/LIVE-MINISERVER-CHECKS.md` #13, #22, #29, #30.

### Code from earlier WPs

- `aioloxone.controls.lighting` (A.9): `LightControllerV2`, `Dimmer`,
  `EibDimmer`, `ColorPickerV2`, `Switch`, `LightsceneRgb` control classes,
  their typed states and command builders.
- `custom_components/loxone_miniserver/registry.py`, `entity.py`,
  `commands.py`, `unique_ids.py`, `devices.py` (B.5); `light.py` stub
  with `PARALLEL_UPDATES` and empty `SCHEMAS`.
- `tests/conftest.py` (B.3): `fake_miniserver`, `setup_integration`,
  `feed(uuid, value)`, `sent_commands`, `loxapp3_with(*overlays)`.

## Deliverables

- `custom_components/loxone_miniserver/light.py`: `SCHEMAS` for
  `LightControllerV2`, LCV2 sub-controls (`Dimmer`, `EIBDimmer`, `Switch`,
  `ColorPickerV2`), standalone `Dimmer`, `EIBDimmer`, `ColorPickerV2`,
  `LightsceneRGB`; one entity class per behaviour family (controller,
  dimmer, picker, switch circuit, lightscene), all subclasses of
  `LoxoneEntity`, no kwargs copying, no raw dict access.
  `PARALLEL_UPDATES = 1` unless B.5 documented that the library
  serialises commands (then `0`, with the comment).
- `strings/en/light.json`: translation keys for the effect names that are
  not user moods (e.g. "Manual"), exception keys; `icons/light.json` if
  any icon differs from the default (no `_attr_icon`).
- `tests/platforms/test_light.py` and its syrupy snapshot
  (`snapshot_platform`, PLATFORMS patched to `[Platform.LIGHT]`).
- Delete `tests/parity/pending/light.txt` after every id in it is produced.
- `LIVE-CHECKS.md` entries, `CHANGELOG.md` `## Unreleased`.

## Parity target (fork `tests/snapshots/entity_names.json`, domain `light`: 18)

| Pattern | Count | Example source |
|---|---|---|
| `<uuidAction>` LightControllerV2 | 3 | `1d8f0a20-…`, `1d8f0a10-…`, `63746c3a-0183-…` |
| `<lcv2 uuid>/AI<n>` circuits, disabled | 4 | `…/AI1` "Left", "Right", "Ceiling", "Counter" |
| `<sub-control uuidAction>` circuits (`7375623a-…`), disabled | 5 | "Colour CT", "Colour CT Full", "Colour RGB", "LCV2 Dimmer", "LCV2 Switch" |
| `<uuidAction>` Dimmer, EIBDimmer | 2 | |
| `<uuidAction>` ColorPickerV2 | 2 | |
| `<uuidAction>` LightsceneRGB | 2 | |

The circuit entities carry `original_name` (the circuit name); the
primary entities have `name None`. Keep `disabled` exactly as the fork.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Moods 0 and 778 are off; manual mode follows master, then circuits; unknown until `activeMoods` | [O] shape / [I] 778 | fork `lightcontroller.py:22-125`, F#29 | `aioloxone.controls.lighting.lcv2_is_on` | F#29 (keep open) |
| Plain turn-on: first non-off mood of `moodList`, else `plus`; nothing when already on | [I] | upstream `466ea0e`, F#29 | `lcv2_plain_turn_on_command` | F#29 |
| `changeTo/{moodId}` plays a mood, `changeTo/0` off | [D] | Structure File v17, LightControllerV2 | A.9 builder | – |
| Dimmer HA↔Loxone rescale over `min..max`; 1–2 not off | [O] live-verified | fork `helpers.py:302-340`, R1 §3.2 | A.9 range helpers | – |
| ColorPickerV2 Kelvin range from `TWMin`/`TWMax`, default 2700–6500, TunableWhite plain turn-on | [D] details / [I] default | fork `colorpickers.py:23-127`, F#30 | `color_temp_range`, `plan_temp_turn_on` | F#30 |
| Picker type mapping and default Kelvin | [I] | F#13 | `picker_class_for` equivalent | F#13 |
| LightsceneRGB writes (`on`, `off`, channel commands) | [I] inconclusive | F#22 | A.9 lightscene builders | F#22 |
| Moods as `effect` list from `moodList` (names are project text) | [D] | R4 §3.1 | entity | LC-B.6-1: effect selection activates the mood and `activeMoods` reads back |

Fiction removed: none known for lights. Do not invent mood ids (no `99`).

## Tests (real `hass`, fake Miniserver)

All through `setup_integration` and `hass.services.async_call("light", …, blocking=True)`;
assert on `hass.states.get(...)` and `sent_commands`.

- Parity: the 18 unique ids above exist with the fork entity ids; the 9
  circuits are disabled by default; `tests/parity/pending/light.txt` gone.
- LCV2 state: unknown before `activeMoods`; `[0]`, `[778]`, `[0, 778]`
  off; `[3]`, `[0, 3]` on; `[]` with master 0 / 57; masterless controller
  with circuits 0, then a dimmer circuit at 40, then a switch circuit on.
- LCV2 turn-on: plain turn-on sends the first non-off mood; `plus` when
  only off moods; nothing when already on; `effect` sends `changeTo/<id>`;
  turn-off sends `changeTo/0`.
- Dimmer: brightness 128 on a 50–100 circuit sends 75; Loxone 50 reads as
  brightness 1, not off; state stays unchanged until the fake echoes the
  position.
- ColorPickerV2: `hsv(…)` and `temp(…)` values parse into HS / Kelvin;
  Kelvin outside `TWMin..TWMax` is clamped; color modes per picker type.
- LightsceneRGB: on/off/channel command strings unchanged from the fork.
- Locked control (`jLocked.locked = 1`) refuses `turn_on` with the
  translated `ServiceValidationError`; read-only `restrictions` creates
  no writable light (B.5 rule, asserted here for one light).
- A failed command (fake answers `Code 500`) raises translated
  `HomeAssistantError` from the service call.
- Snapshot of every light entity (registry + state).
- **Non-vacuity proof:** reintroduce in turn (a) `ON_MOOD_ID = "99"`,
  (b) `master or 0` for a masterless controller, (c) the HA→Loxone
  rescale without `min`/`max`, (d) optimistic state after a command;
  run the new tests, record the failing names in the commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: lights ported; moods as effects.
- `LIVE-CHECKS.md`: carry F#29, F#30, F#13, F#22 (status unchanged) and
  add `LC-B.6-1` (effect → mood read-back).
- If you decide the LCV2 effect naming, write
  `docs/decisions/B.6-lcv2-effects.md`.

## Out of scope

Mood scenes (B.7), the LightsceneRGB scene select (B.17), LCV2 presence
switch (B.14), central lighting controllers, colour sequences / daylight
effects, `addMood` / `removeMood`, child-device modelling (D13).

## Rules

- Do not push, tag, open PRs or post on GitHub. Do not contact the live
  Miniserver or Home Assistant; never call `mcp__loxone__*` tools.
- No raw structure dicts in the entity; no hard-coded English names; no
  `_attr_icon`; never set `entity_id`.
- Small commits (`feat(light): …`, `test(light): …`), bodies citing fork
  paths and lines, live-check numbers and the non-vacuity evidence,
  ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.
- Ruff targets py314 in this repo; leave it.

## Verification

```
uv sync --locked
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_strings.py --check
uv run python scripts/check_coverage.py
L=~/github/aioloxone/src; D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # only if D2 floor <= 2026.9, else report "skipped: below floor"
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q   # same rule (HA 2026.8.1)
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker runs
```

## Report

README §4.8, plus: the parity table above ticked off, which fork
behaviours you changed on purpose (and why), and the live checks the owner
should run on the house first (F#29 on one controller with and one
without master).
