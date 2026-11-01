# WP-A.9 report — Typed lighting and input/switching controls

Branch `wp/A.9-controls-lighting-inputs` (in-repo worktree `.wt/A.9`), cut
from `main` at `b919145`. Not merged; nothing pushed. No real Miniserver,
Audioserver or intercom was contacted; no MCP tool was used; no secret
entered the tree (fixtures are synthetic).

## 1. What changed and why

### Commits (`git log --oneline b919145..`)

```
a9aa4d6 fix(structure): resolve control types lazily to break the controls import cycle
2d5fc9f feat(controls): typed inputs, sensors and switching with decoded streams
72460d6 feat(controls): typed lighting with mood, colour and dimmer semantics
6d2fd3b test(controls): structure-mapping fixture and class mapping tests
32a295d docs(controls): lighting and input guides, changelog, seven live checks
```

This report ships as the sixth commit, `docs(rework): WP-A.9 run report`
— its hash is the branch tip (`git log -1 --format=%H`).

### Files (one line each)

- `src/aioloxone/controls/lighting.py` — full rewrite of the A.1 stub:
  LightControllerV2, Dimmer, EIBDimmer, ColorPickerV2, LightsceneRGB,
  CentralLightController + pure helpers (moods, colours, ranges,
  turn-on planning).
- `src/aioloxone/controls/inputs.py` — full rewrite: Switch,
  TimedSwitch, Pushbutton, UpDownDigital, UpDownAnalog, Slider,
  ValueSelector, Radio, TextInput, InfoOnlyAnalog/Digital/Text,
  TextState + shared decoders (`digital_value_is_on`, `analog_value`,
  `infer_digital_kind`, `text_input_command`).
- `src/aioloxone/structure/parse.py` — lazy registry import (see §4).
- `tests/structure/test_registry.py` — monkeypatch retargeted to
  `aioloxone.controls.CONTROL_TYPES` to match.
- `tests/controls/test_inputs.py`, `test_lighting.py`,
  `test_lighting_classes.py`, `test_lighting_structure.py` — 260 tests.
- `tests/fixtures/controls/A.9.json` — synthetic overlay fixture.
- `docs/controls/lighting.md`, `docs/controls/inputs.md` — per-type
  tables with evidence tags.
- `CHANGELOG.md`, `LIVE-CHECKS.md` — append-only additions.

### Type → class map (registered in `TYPES`)

| Wire type | Class | Module |
|---|---|---|
| `LightControllerV2` | `LightControllerV2` | lighting |
| `Dimmer` / `EIBDimmer` | `Dimmer` / `EIBDimmer(Dimmer)` | lighting |
| `ColorPickerV2` | `ColorPickerV2` | lighting |
| `LightsceneRGB` | `LightsceneRGB` | lighting |
| `CentralLightController` | `CentralLightController` | lighting |
| `Switch` | `Switch` | inputs |
| `TimedSwitch` | `TimedSwitch` | inputs |
| `Pushbutton` | `Pushbutton` | inputs |
| `UpDownDigital` | `UpDownDigital` | inputs |
| `UpDownAnalog` | `UpDownAnalog` | inputs |
| `Slider` | `Slider` | inputs |
| `ValueSelector` | `ValueSelector` | inputs |
| `Radio` | `Radio` | inputs |
| `TextInput` | `TextInput` | inputs |
| `InfoOnlyAnalog` / `InfoOnlyDigital` / `InfoOnlyText` / `TextState` | matching classes | inputs |

`controls/__init__.py` was not touched (frozen for this WP): the stubs'
star-import surface still resolves — the modules export everything the
init already promised.

## 2. Confirmed [D] facts (Structure File v17 line anchors)

Citations are to the v17 text at `~/Library/Caches/pyloxone/StructureFile-v17.txt`:
LightControllerV2 ~4077 (states, commands incl. `learn/{moodnr}/{name}`,
`presence/on|off`, sub-controls incl. `masterValue` "will always be
present"), LightsceneRGB 4252 (`{sceneNumber}`, `on`, `off`,
`{sceneNr}/learn`, `sceneList`), ColorPickerV2 2181 (`hsv(b,s,v)`,
`temp(b,k)`, `setBrightness`, `TWMin`/`TWMax` "since 15.0",
`pickerType`), Dimmer 2440 (position/min/max/step, `on`, `off`,
`{position}`), InfoOnly* 2933–2977 (`text.{on,off}`, `format`),
Pushbutton 4757 (`type` 511 scene / 71 virtual input), Radio 4851
(`outputs` id→names, `allOff` "Empty string if selecting neither one …",
`next`/`prev` since 13.3.1.10), Slider 5194, Switch 5702
(`active`, `lockedOn`; `on`/`off`), TextState 5748 (`iconAndColor`
"since 13.1"), TextInput 5759 (`{text}`), TimedSwitch 5774
(`deactivationDelay` −1 permanently on, `isStairwayLs`), UpDownLeftRight
digital 5823 (`PulseUp`/`PulseDown`, hold pairs) and analog 5849
(`value`/`error`, min/max/step), ValueSelector 5873 (`min`/`max`/`step`
as states, `increaseOnly`), Central Objects 1736.

Fork sources (`~/github/PyLoxone/custom_components/loxone/`:
`lightcontroller.py`, `colorpickers.py`, `covers.py`, `helpers.py`,
`switch.py`, `button.py`, `select.py`, `number.py`, `text.py`,
`binary_sensor.py`, `sensor.py`) supplied [X]/[O] behaviour; deviations
from the fork are documented in the two guides row by row.

## 3. Live checks drafted (not run — hard rule 1)

`LC-A.9-1` LCV2 master/mood/on-state incl. the [D]-vs-field
`masterValue` contradiction (13 of 20 missing [O fork WP-7.1b]) ·
`LC-A.9-2` picker turn-on planning + kelvin key spelling ·
`LC-A.9-3` LightsceneRGB scene number-or-name (F#22 inconclusive) ·
`LC-A.9-4` rocker pulse-vs-hold press spelling and the
`UpDownDigital`/`UpDownAnalog` type-name aliases (v17 spells
"UpDownLeftRight digital/analog") · `LC-A.9-5` TextInput minimal
percent-encoding vs full quoting · `LC-A.9-6` digital-inference table ·
`LC-A.9-7` TextState `iconAndColor` payload shape. Every [I] helper
names its LC entry in its docstring.

## 4. Deviations and judgement calls

- **`structure/parse.py` lazy registry import (out of my area, needed).**
  Area modules subclass `Control` at runtime, so the module-level
  registry import in `parse.py` deadlocks on any controls-first import
  (`tests/controls` hit it immediately; `A.8`'s TYPE_CHECKING stubs hid
  it). One-line behavioural no-op: the lookup moved inside
  `_control_type`. `tests/structure/test_registry.py` patched to match.
  Every later area WP hits this without the fix.
- **`LightControllerSwitch`** is a documented subclass of `inputs.Switch`
  but is *not* registered (the wire circuit type is `Switch` itself; the
  registry raises on duplicate type strings).
- **`typed_states` / `typed_details` naming:** the base `Control.states`
  / `.details` raw fields keep their names; the typed views are new
  properties. `decode(state_name, raw)` keys are wire camelCase names.
- **`text_input_command` lives in `controls/inputs.py`** because
  `protocol/commands.py` (A.4) does not exist on this base. Command
  builders return the command part only.
- **No `tests/controls/conftest.py`:** mypy flags two root-level
  `conftest.py` files without `__init__.py` as duplicate modules, so the
  A.9 fixtures live inside `test_lighting_structure.py`.
- **Radio all-off option** appears only for a non-empty `allOff`
  [D beats fork default-label behaviour].
- **`UpDownDigital`/`UpDownAnalog` keep the fork's wire spellings** as
  registered type names (what real structure files carry [O fork]);
  v17's different display spelling is tracked by LC-A.9-4.
- **Percent rescale keeps `round()` semantics** (banker's): `99 %` on a
  50–100 span maps onto the span top; asserted explicitly so a future
  "fix" must decide on purpose.

## 5. Base moved during the run (orchestrator note)

The run started with `main == b919145`. During the run `main` advanced
(`6cd5679` = A.3 merge, then `da59e10`); this branch stayed on the
instructed base `b919145` and contains no A.3 files. The worktree had
also materialised untracked leftovers from an earlier checkout state
(`transport/websocket.py`, `tests/protocol/*`, …) that belong to no
commit on any branch (`git log --all` knows none of them); the reset
that reconciled the worktree swept them and this report's branch
contains no reference to them — nothing WP-A.9 owns was lost. When
merging, rebase onto current main and re-run `uv run prek run
--all-files` on the merged tree (touching files are disjoint except
append-only `CHANGELOG.md`/`LIVE-CHECKS.md`).

## 6. Commands run and results

- `uv run pytest` → **557 passed** (260 of them new; +13 pre-existing
  registry/structure tests retargeted).
- `uv run python scripts/check_coverage.py` → every module above the
  gate; `controls/lighting.py` and `controls/inputs.py` at **100 %**.
- `uv run mypy` → **Success: no issues found in 50 source files**.
- `uv run ruff check .` / `ruff format --check .` → clean.
- `uv run prek run --all-files` → **all hooks Passed** (gitleaks,
  protected files, agent-file sync, fast pytest included).
- Non-vacuity (each defect reintroduced alone, then reverted):

| Reintroduced defect | Failing tests |
|---|---|
| fork `changeTo/99` plain turn-on | `test_lcv2_plain_turn_on_command`, `test_lcv2_command_turn_on_delegates` |
| unknown master position read as 0 | `test_lcv2_is_on_matrix` |
| drop the 778 off-mood rule | `test_lcv2_mood_is_off`, `test_lcv2_is_on_matrix`, `test_lcv2_plain_turn_on_command` |
| fork half-up rounding in `percent_to_position` (1 % may round to 0 = off, PC-18) | `test_percent_to_position` |
| full `quote()` for TextInput payloads | `test_text_input_command`, `test_text_input` |

## 7. Notes for dependent packages

- **B.6 (covers/blinds):** `UpDownDigital` has no state streams — the
  entity must not wait for an echo; the press-command choice (pulse vs
  hold) must not ship until **LC-A.9-4** has a result.
- **B.7 (lights):** plain turn-on is `LightControllerV2.command_turn_on`
  (never `changeTo/99`); circuit on-state via `lcv2_is_on` +
  `lcv2_circuit_level`; colour turn-on via `plan_turn_on` /
  `plan_temp_turn_on` — **LC-A.9-1** and **LC-A.9-2** must run before
  shipping the defaults; LightsceneRGB entities should offer
  `command_scene(number)` and keep `lightscene_scene_command_by_name`
  behind LC-A.9-3 until settled.
- **B.13 (sensors/switches):** `digital_value_is_on` returning `None`
  means *keep previous / stay unknown* — never map it to off;
  `analog_value`'s `None` likewise; `infer_kind` gives the neutral
  `DigitalKind` (device-class mapping stays in B.13, table pending
  LC-A.9-6); `MAX_TEXT_STATE_LENGTH` is a display cap only.
- A.4's command layer can move `text_input_command` when
  `protocol/commands.py` lands; keep the escaping behaviour (tests pin
  it).

## 8. AI involvement

Implementation, docs and this report were drafted by an agent
(Fixer subagent) under the human's package spec; every claim above is
checkable in the diff, the tests or the cited documents. A human reviews
before merge (AI policy: no autonomous contributions).
