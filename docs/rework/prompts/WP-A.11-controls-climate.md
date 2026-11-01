# WP-A.11: Controls: climate, ventilation, daytimers

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.11-controls-climate` off `main` |
| Depends on | WP-A.8 (merged); WP-A.3 (merged) for the daytimer table decoder |
| Runs in parallel with | WP-A.9, A.10, A.12, A.4–A.7; must not run with a WP that edits `controls/climate.py` or `controls/daytimer.py` |
| Size | M (≈ 2 days) |
| Owner | none for the code. The house has one Ventilation and **no** room controller: IRC/AcControl stay [D]/[I] until a volunteer checks. The Ventilation write path needs a live check by the owner after B.10 |

You work in a git worktree of `aioloxone`:

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.11 -b wp/A.11-controls-climate main
cd ~/github/wt/aioloxone-A.11
```

Read first: `AGENTS.md`, `src/aioloxone/protocol/AGENTS.md`,
`.agents/skills/loxone-protocol/SKILL.md`, `.agents/skills/aioloxone-lib/SKILL.md`,
`.agents/skills/live-check/SKILL.md`; research
`docs/rework/research/04-loxone-protocol-and-features.md`
§1 items 1–2, §2.7 (daytimer table), §2.13 (time bases), §3.3, §5 (M1, M2,
S3, S4); `01-current-state-audit.md` §3.2 (Ventilation verified negative,
temperature unit); `docs/rework/prompts/README.md` §4.

## Goal

1. Typed `IRoomControllerV2`, `IRoomController` (v1), `AcControl`,
   `ClimateController`, `ClimateControllerUS` and `Ventilation` in
   `controls/climate.py`, with every documented v17 command builder,
   including the ones the fork lacks (`increasetemperature/{amount}`,
   `decreasetemperature/{amount}`, `setFan/{mode}`, `setAirDir/{mode}`) and
   an `override` builder with the documented argument order
   `override/{modeId}/[{until}]/[{temp}]`.
2. **Ventilation redesigned from the v17 document**, not ported: speed and
   presets go through `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}`,
   `setTimer/0` returns to automatic, presets are the `timerProfiles` names.
   The fork's `setMode` path is fiction and is not carried over.
3. Typed `Daytimer`, `IRCDaytimer`, `IRCV2Daytimer`, `PoolDaytimer` in
   `controls/daytimer.py` that decode A.3's daytimer-table entries (mode,
   from/to minutes since midnight, needActivate, value) and decode IRCv2
   packed custom temperatures.
4. One temperature-unit rule for the whole library: whole unit tokens in the
   format, else `msInfo.tempUnit` (0 °C, 1 °F), never `"F" in fmt`.

## Inputs

### Specification sources (clean room — WP-R §3)

R.1 rewrites this section: an **implementation run reads specifications, not
the reference project**. Read, in order:

- `docs/spec/<this package>.md` and `docs/spec/vectors/*.json` — behaviour,
  states, wire effects and language-neutral test vectors, written by the R.2
  spec team. If the spec for this package does not exist yet, report
  `BLOCKED: docs/spec/<this package>.md missing (R.2)` and stop: the fallback
  this prompt used to offer — reading the reference implementation — is exactly
  what WP-R removes.
- `docs/contract.md`, `schema/`, `src/aioloxone/contract.py` — the A.2 session
  contract.
- `docs/protocol/` and `docs/controls/` — in-repo protocol and control notes.
- `docs/rework/research/` — the in-repo research copies (R.2 strips their
  reference file:line citations so they can be allow-listed whole).
- Loxone documents in `~/Library/Caches/pyloxone/` (cite file and page, as the
  corpus does), `LIVE-CHECKS.md` results (a result is a fact), and
  `loxone/lxcommunicator` as a behaviour reference — read, cite `[X]`, never
  transcribe.

The map below names files in the reference project. It is for the **R.2 spec
team**, who may read everything and turn it into prose in `docs/spec/`. An
implementation run must not open, grep, `git show` or `git log -p` it, nor
anything else under the reference checkout, `legacy/` or an installed
`pyloxone*` package: the guard deny rules and `scripts/provenance/run_gate.sh`
make that a failed run, not a judgement call.

make that a failed run, not a judgement call.

Where a section below cites a reference file, line or test, that citation
is provenance for R.2 to restate as behaviour in `docs/spec/`: implement
the rule, never the citation.
#### Reference implementation map (spec team only)

- `custom_components/loxone/climate.py`: `_parse_mode_list` (`:55`),
  `temperature_unit_from_format` (`:72`), legacy constants (`:153-159`),
  `legacy_mode_to_hvac` (`:169`), `hvac_to_legacy_mode` (`:186`),
  `hvac_to_loxone` (`:191`), `capabilities_to_hvac_modes` (`:204`),
  `plan_set_temperature` (`:224`, complexity 21: port its *decisions* as
  small pure functions, not the function), `ActiveMode`/`ActiveState`/
  `OperatingMode` (`:316-356`), `schedule_preset_commands` (`:357`),
  `ac_hvac_action` (`:1048`), the three entity classes `:488`, `:668`,
  `:1071` for state names and command words. HA enums (`HVACMode`) stay in
  B.9: return neutral enums (`ClimateMode`, `OperatingMode`, `CapabilityBits`).
- `custom_components/loxone/sensor.py:110-133` `OVERRIDE_REASON_SLUGS`,
  `OVERRIDE_REASON_UNKNOWN` (IRCv2 override reasons; F#26).
- `custom_components/loxone/helpers.py:622-654` `miniserver_temperature_unit`,
  `clean_unit` (A.8 may already own `clean_unit`; reuse it).
- `custom_components/loxone/fan.py` — **read for state names only**:
  `fan_speed_percentage` (`:42`), `ventilation_set_timer_command` (`:71`),
  `ventilation_profile_id` (`:85`). Do not port `VENTELATION_INT_TO_STR`
  (`:28`) or `ventilation_set_mode_command` (`:59`): verified broken on
  hardware (fork LIVE "CONFIRMED 2026-09-13").
- Fork tests to mine: `tests/test_climate.py`, `tests/test_climate_loxone.py`,
  `tests/test_climate_spec_commands.py`, `tests/test_cov_climate_cover.py`,
  `tests/test_units_from_formats.py`, `tests/test_fan_alarm_media.py`
  (fan part: only cases that stay true under the v17 model).

### Research and specification

- Structure File v17 (`~/Library/Caches/pyloxone/StructureFile-v17.txt`):
  msInfo `tempUnit` (~238), ClimateController (~1794), ClimateControllerUS
  (~1951), Daytimer (~2319), Intelligent Room Controller Daytimer v2
  (~2377) and v1 (~2422), Intelligent Room Controller v2 (~2992;
  `override/{modeId}/[{until}]/[{temp}]` ~3226, `setFan` ~3298, `setAirDir`
  ~3301, `increasetemperature` ~3304), Intelligent Room Controller v1
  (~3318), Ventilation (~5902; `setTimer/…` ~6105, `setTimer/0` ~6116),
  ACControl (~6558; `setFan`/`setAirDir`/`setoverride` ~6705-6718).
- Fork `docs/review/LIVE-MINISERVER-CHECKS.md` #2, #3 (ventilation, blocking,
  resolved negative), #4 (legacy IRC table), #26 (override reasons 9–20),
  #27 (command casing), #32 (schedule preset during override).

### Code from earlier WPs

`aioloxone.structure` (A.8: `Control`, `MsInfo.temp_unit`, `clean_unit`),
`aioloxone.controls` registry and stubs, `aioloxone.protocol.tables`
(A.3: `DaytimerEntry`, `DaytimerTable`), `aioloxone.protocol.timebase`
(A.4: seconds since 2009 UTC for `{until}` and `overrideEntries`).

## Deliverables

- `src/aioloxone/controls/climate.py`: the six classes; neutral enums
  `ClimateMode`, `OperatingMode` (−1…5), `ActiveMode` (0–4),
  `CapabilityBits`; helpers `temperature_unit(fmt, ms_info)`,
  `capability_modes(bits)`, `override_command(mode_id, until=None,
  temp=None)`, `packed_custom_temperature(temp, heat, cool)` /
  `unpack_custom_temperature(mode_id)` (low byte flags 0x10 custom, 0x20
  heating allowed, 0x40 cooling allowed; temperature × 10 in the next
  16 bits, hence ×2560), `override_reason(code) -> str`,
  `schedule_preset_commands(is_overridden, operating_mode)`,
  `set_temperature_plan(state, target_low, target_high) -> tuple[str, ...]`,
  `step_temperature_command(delta)`, `ac_action(status, mode)`,
  `ventilation_timer_command(interval_s, speed_pct, mode_id, profile_idx)`,
  `ventilation_auto_command()`, `ventilation_presets(details)`,
  `ventilation_speed(raw)`.
- `src/aioloxone/controls/daytimer.py`: daytimer classes, `DaytimerSchedule`
  (entries for a day, current value, `needsActivation`), `entries_for(date)`,
  `irc_v2_entry_temperature(entry)`; `startOverride/{value}/{secs}` and
  `stopOverride` builders (models only; the integration exposes them
  post-1.0).
- Tests `tests/controls/test_climate.py`, `test_ventilation.py`,
  `test_daytimer.py`; overlay `tests/fixtures/controls/A.11.json` (one
  IRCv2 with `capabilities`, one AcControl, one Ventilation with
  `timerProfiles`, one IRCV2Daytimer; synthetic shapes from the v17 text).
- `docs/decisions/A.11-ventilation-model.md`: why the fork's fan model is
  dropped, the v17 command set, and what the integration should expose
  (percentage = timed override with a configurable duration; presets =
  profiles + "Automatic").

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| `override/{modeId}/[{until}]/[{temp}]`; `{until}` is seconds since 2009 UTC | D | SF IRCv2 ~3226 | `override_command` | `LC-A.11-1` (volunteer IRCv2) |
| Fork sends `override/{temp*2560+112}/{temp}`: second segment is a temperature, not `{until}`; float → non-integer string | O (code) vs D | R4 §1.2 | `override_command` replaces it | `LC-A.11-1` |
| Packed mode: low byte flags, temperature ×10 above | D (daytimer encoding) | SF IRC Daytimer v2 ~2377 | `packed_custom_temperature` | – |
| `increase/decreasetemperature/{amount}`, `setFan`, `setAirDir` exist on IRCv2 | D (v17) | SF ~3298-3304 | builders | `LC-A.11-2` |
| Command word casing for IRCv2/AcControl | I | fork #27 | builders (one constant per word) | F#27 → `LC-A.11-2` |
| Override reasons 9–20 | I | fork #26 | `override_reason` | F#26 → `LC-A.11-3` |
| Legacy IRC mode table | I (fixture fiction) | fork #4 | `legacy_mode` | F#4 → `LC-A.11-4` |
| "Schedule" preset during an override | I | fork #32 | `schedule_preset_commands` | F#32 → `LC-A.11-5` |
| Ventilation: `setMode` does nothing; speed is a self-reverting `setTimer` override | O (negative, 2026-09-13) | fork LIVE CONFIRMED | (dropped) | – |
| Ventilation `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}`, `setTimer/0` | D | SF ~6105-6116 | `ventilation_timer_command`, `ventilation_auto_command` | `LC-A.11-6` (owner's house, write; after B.10) |
| `modeId` values and their meaning for Ventilation | D (confirm) / I | SF Ventilation | `VentilationMode` | `LC-A.11-6` |
| Temperature unit from whole tokens or `msInfo.tempUnit` | D + fork decision (differs from upstream `e9f0c71`) | SF ~238, fork `climate.py:72` | `temperature_unit` | – |
| Daytimer entry times are minutes since midnight | D | SF Daytimer, R4 §2.13 | `DaytimerSchedule` | – |

Fiction removed: Ventilation `setMode` presets and the `Low/Medium/High/
Auto/Away` table; the fork's override argument order.

## Tests

- Parametrised literals: `override_command` with and without `until`/`temp`,
  integer formatting of temperatures (21.5 → documented representation;
  never `21.500000001`), packing round trips (heat/cool flags combinations,
  0.5 °C steps, °F), capability bits → modes, override reasons incl.
  unknown codes, unit detection (`%.1f°C`, `%.1f°F`, `°`, empty with
  `tempUnit` 1), every Ventilation builder, `timerProfiles` → presets,
  daytimer entries across midnight and empty tables.
- Structure test: every type in the A.8 fixture plus the overlay maps to
  its class; missing optional states (`co2`, `humidityActual`, `fan`) are
  `None`.
- **Non-vacuity proof:** restore the fork's override order, re-add
  `setMode` presets, compute the unit with `"F" in fmt`, pack with ×256
  instead of ×2560; see the tests fail; record in commit bodies; restore.

## Documentation

- `CHANGELOG.md` `## Unreleased` (prose; call out the Ventilation redesign
  and the override fix).
- `LIVE-CHECKS.md`: `LC-A.11-1` … `LC-A.11-6`. `LC-A.11-6` is for the
  owner's house: read-only first (watch `speed`, `activeTimerProfile`,
  `ventReason`, `overwriteUntil` while using the Loxone app), then one
  `setTimer` with a 300 s interval and `setTimer/0`, reading the states back.
- `docs/controls/climate.md`, `docs/controls/daytimer.md`,
  `docs/decisions/A.11-ventilation-model.md`.

## Out of scope

HA climate/fan entities (B.9, B.10), IRC comfort-temperature numbers and
override switch (B.14, B.18), daytimer calendar entities (post-1.0),
schedule writes (`set/{n}/{entries}`), Heatmixer, SolarPumpController, pool
and sauna types.

## Rules
- **Clean room (WP-R §3).** Implement from `docs/spec/`, `docs/contract.md` and
  `schema/`, `docs/protocol/` and `docs/controls/`, the in-repo
  `docs/rework/research/` copies, the Loxone PDFs with page numbers and
  `LIVE-CHECKS.md`. Do not open, grep, `git show` or `git log -p` the reference
  checkout (`~/github/PyLoxone`, `~/github/wt/*PyLoxone*`), `legacy/`, or an
  installed `pyloxone*` package: the reference map above is R.2 input. A missing
  spec is a `BLOCKED` report, not a licence to read code.
- **Improve, don't re-port (WP-R §5).** Read §5 before you design: §5.1 lists
  inherited defects you must not reproduce, §5.2 keeps API changes additive and
  gated, §5.3 single source of truth, §5.4 tests that prove more, §5.5 design
  and performance, §5.6 what "better" does not mean. Name in your report which
  §5 item each deliberate improvement answers.

- Do not push, tag, publish, open PRs or post on GitHub. Never contact the
  live Miniserver or Home Assistant; never call `mcp__loxone__*`.
- No HA imports; no I/O. Synthetic fixtures only. Ruff py313; `mypy --strict`.
- Conventional commits (`feat(controls): …`), bodies citing fork paths and
  F-numbers; no AI attribution trailers
  (`AGENTS.md` rule 11).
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

README §4.8, plus: the exact Structure File text (line numbers) for
`override`, `setTimer` and the Ventilation `modeId` values; which fork
climate tests were dropped as fiction; the precise live-check procedure for
`LC-A.11-6`.
