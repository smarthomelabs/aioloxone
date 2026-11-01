# WP-A.11 report — Controls: climate, ventilation, daytimers

Branch `wp/A.11-controls-climate` (in-repo worktree `.wt/A.11`). Cut from
`main` at `5ac6160`, then rebased onto `main` at `3f3c2b6` (after the A.9
merge) so the branch carries no duplicate of A.9's parse-cycle fix. Not
merged; nothing pushed. The live Miniserver was never contacted and no MCP
tool was used; every hardware question became an `LC-A.11-…` entry.

## 1. What changed and why

### Commits (`git log --oneline main..`)

```
1680138 feat(controls): typed climate, ventilation and daytimer controls
8988701 docs(controls): climate and daytimer guides with the ventilation ADR
f0f9337 test(controls): climate, ventilation and daytimer suites on one fixture
8704da5 docs: changelog entry and the nine A.11 live checks
```

This report is the last commit on the branch (`docs(rework): WP-A.11 run
report`); its hash is the tip reported at the bottom.

True history: branch created from `main` at `5ac6160` with six commits, the
first of them `fix(structure): resolve control types lazily to break the
controls import cycle`; after `wp/A.9-controls-lighting` merged (carrying the
identical fix as `a9aa4d6`), the branch was rebased onto `3f3c2b6` and git
dropped that commit as already applied. No amend of published work, nothing
pushed either way. Two merge-conflict resolutions came out of the rebase and
both were append-only files: `LIVE-CHECKS.md` keeps A.9's `LC-A.9-…` entries
and mine, and `CHANGELOG.md` keeps both `### Added` bullets.

### Files (one line each)

- (no change to `src/aioloxone/structure/parse.py` or
  `tests/structure/test_registry.py` on this branch: A.11 needed the lazy
  control-registry import and carried it as its own commit, but `main` gained
  the identical fix through A.9 (`a9aa4d6`), so the rebase dropped it.)
- `src/aioloxone/controls/climate.py` — the six registered classes
  (`IRoomControllerV2`, `IRoomController`, `ClimateController`,
  `ClimateControllerUS`, `AcControl`, `Ventilation`) with `typed_states` /
  `typed_details` / `decode` and one builder per documented command, plus the
  neutral vocabulary (`ClimateMode`, `ClimateAction`, `OperatingMode`,
  `ActiveMode`, `CapabilityBits`, `LegacyRoomMode`, `VentilationMode`,
  `VentilationReason`, `VentilationTimerState`) and the pure helpers
  `format_temperature`, `packed_custom_temperature`,
  `unpack_custom_temperature`, `active_state_from_raw`, `override_reason`,
  `parse_override_entries`, `override_command`, `stop_override_command`,
  `schedule_preset_commands`, `capability_modes`, `set_temperature_plan`,
  `step_temperature_command`, `temperature_unit`, `ac_action`,
  `ac_climate_mode`, `parse_named_modes`, `named_mode_name`, `named_mode_id`,
  `ventilation_presets`, `ventilation_modes`, `ventilation_mode_name`,
  `ventilation_timer_command`, `ventilation_auto_command`,
  `ventilation_speed`.
- `src/aioloxone/controls/daytimer.py` — `Daytimer`, `IRCDaytimer`,
  `IRCV2Daytimer`, `PoolDaytimer`, `DaytimerSchedule` (built from A.3's
  `DaytimerTableEntry` or the contract's `DaytimerEvent`),
  `daytimer_mode_for_date`, `entry_covers_minute`, `irc_v2_entry_temperature`,
  `parse_daytimer_mode_list` and the four command builders.
- `tests/fixtures/controls/A.11.json` — the overlay fixture: dual and
  heat-only IRCv2 (one with `co2`/`humidityActual`/`fan`/`co2Target`, one
  without), AcControl with the mode/airflow/fanspeed lists and a minimal one,
  Ventilation with four `timerProfiles` (one with `speed.enabled` false, one
  malformed) and observed airflow modes, a bare Ventilation,
  ClimateController, ClimateControllerUS, a legacy IRC with its list-shaped
  `temperatures` state, and four daytimers including an `IRCV2Daytimer`
  sub-control. Synthetic throughout: names `A11 …`, serial `TEST-SERIAL-A11`.
- `tests/controls/test_climate.py`, `tests/controls/test_ventilation.py`,
  `tests/controls/test_daytimer.py` — 341 tests of our own, literal
  expectations only (`tests/controls` as a whole is 607 with A.9's).
- `docs/controls/climate.md`, `docs/controls/daytimer.md` — per-member tables
  with evidence tags and the LC reference for every `[I]`.
- `docs/decisions/A.11-ventilation-model.md` — why the fork's fan model is
  gone and what the integration should expose instead.
- `CHANGELOG.md` — one `## Unreleased` → Added entry, naming the Ventilation
  redesign and the override fix.
- `LIVE-CHECKS.md` — `LC-A.11-1` … `LC-A.11-9`, appended; nothing edited.

## 2. Verification (all from the worktree root)

| Command | Result |
|---|---|
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | passed (66 files) |
| `uv run mypy` | passed — no issues in 66 source files |
| `uv run pytest` | 1045 passed (607 of them in `tests/controls`, 341 added here), per-module coverage gate satisfied |
| `uv run python scripts/check_coverage.py` | OK, 34 modules above 95 %; `controls/climate.py` 99.92 %, `controls/daytimer.py` 100 % |
| `uv run prek run --all-files` | 15 hooks pass every time; "agent files meta test" fails on the run right after a `pytest` because the tracked `scripts/__pycache__/*.pyc` is rewritten by that very hook, and passes when re-run unchanged (`git checkout -- scripts/__pycache__`). Known A.1 artefact, see §6 - no source file was involved. |

No new dependency, no Home Assistant import, no I/O in the two modules, no
clock read in `daytimer.py` (the schedule takes a `date`/`datetime`).

## 3. Non-vacuity evidence (each defect reintroduced once, recorded, restored)

Each row was applied to the working tree, the control tests were run
(`uv run pytest tests/controls -q --no-cov`), and the change was reverted in
the same session. The failure ids are the ones printed there, and the first
row was run again after the rebase onto `3f3c2b6` with the same result
(`6 failed, 601 passed`), so the list holds against the branch as it stands.

1. **Fork's override argument order** — `override_command` rebuilt as
   `override/{temp*2560+112}/{temp}` (fork `climate.py:262`) → **6 failures**:
   `test_climate.py::test_override_command_argument_order` (ids
   `2-None-21.5`, `2-500000600-21.5`, `2-500000600-22.0`,
   `57648-None-22.5`),
   `::test_override_command_never_puts_a_temperature_in_the_until_slot`,
   `::test_plan_packed_custom_target_sends_an_override`.
2. **`setMode` presets re-added** — a `Ventilation.command_set_mode`
   returning `setMode/{id}` (fork `fan.py:59`) → **1 failure**:
   `test_ventilation.py::test_the_observed_negative_has_no_command_of_its_own`
   (it asserts the command surface exactly).
3. **Unit from `"F" in fmt`** (upstream `e9f0c71`) → **2 failures**:
   `test_climate.py::test_temperature_unit_from_whole_tokens_then_ms_info`
   ids `%.1f°C Fußboden-°F-°C` and `%.1f°Fahrenheit-°C-°C` — the label
   around the unit flips the result, which is exactly PC-23.
4. **Packing with ×256 per degree** (forgetting the ×10 scale) → **33
   failures**, including
   `test_climate.py::test_packed_custom_temperature_matches_the_document_example`,
   the whole `::test_packed_custom_temperature_round_trips` matrix,
   `::test_unpack_custom_temperature_decodes_flags_and_temperature` and the
   IRCv2 entry-value tests in `test_daytimer.py`.
5. **No midnight wrap in a daytimer window** (`entry_covers_minute` reduced to
   `from <= minute < to`) → **5 failures**:
   `test_daytimer.py::test_entry_windows_including_the_midnight_wrap` (ids
   `1320-360-1320`, `1320-360-1439`, `1320-360-0`, `1320-360-359`) and
   `::test_active_entry_and_value_follow_the_clock_the_caller_passes`.

Also caught while writing the suite, and kept as tests: reading `0` as
"unknown" rather than a real value, `activeMode` 50 (a timer-mode id that is
not a mode and below the packed range) reading as unknown rather than 5 °C,
and `set_temperature_plan`'s PC-02 `NameError` path
(`::test_plan_building_protection_low_compares_against_frost_protect`).

## 4. Evidence

Documented [D] (Loxone *Structure File* v17, cited by section): IRCv2 details/
states/commands incl. `override/{modeId}/[{until}]/[{temp}]`,
`setFan`/`setAirDir`/`increasetemperature`/`decreasetemperature`; the
`overrideEntries.reason` table 0-20 (which upgrades the fork's [I] for codes
9-20 to [D] — only the slug wording is ours); IRCv2 Daytimer "Manual
Temperature Range in Schedule" with its worked example (22.5 °C heating only =
57 648, now a test literal); Intelligent Room Controller mode/`serviceMode`
tables and the temperature ids 0-7; ClimateController `autoMode` −1…2 vs
ClimateControllerUS `setMode` 0…3; ACControl details/states and
`setoverride/…` since 15.1; Ventilation `details.modes`,
`details.timerProfiles`, `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}`
and `setTimer/0`; Daytimer details/states, `pulse`, `default/{value}`,
`startOverride/{value}/{howLongInSecs}`, `stopOverride`, `set`, `modeslist`;
`msInfo.tempUnit` 0 °C / 1 °F.

Observed [O]: Ventilation `details.modes` ids and names, `setMode` doing
nothing, `setTimer/3600/50/2/-1` moving `speed`/`ventReason`/
`activeTimerProfile`/`overwriteUntil` (*CONFIRMED NEGATIVE 2026-09-13*, fork
F#2/F#3); command casing being case-insensitive (fork F#27, so no LC for it);
the inline-JSON spelling of AcControl `fanspeeds`/`airflows` in the fork
fixture; both `SingleComfortTemperature` spellings.

Reverse-engineered [R]: `setecoplusmintemperature/` and
`setecoplusmaxtemperature/` and `settemp/0/`…`settemp/7/` from Loxone Config
17.2.8.28's command table.

Other implementation [X]: the fork's `plan_set_temperature` decisions
(including PC-02's `NameError` and the offset-vs-absolute comfort fix),
`ActiveMode` 14/112 labels, the AcControl 1-5 numbering, the override-reason
slug list, `ventilation_speed`'s unknown-is-not-zero rule (PC-30), the
tolerant-list rule (PC-16).

Inferred [I], each behind the named helper and an LC entry: the
`{until}` placeholder `OVERRIDE_UNTIL_OPEN` and the 112 split
(LC-A.11-1), the AcControl numbering and `setFan`/`setAirDir` argument domain
(LC-A.11-2), the slug wording (LC-A.11-3), the legacy command argument syntax
(LC-A.11-4), the schedule preset during a non-timer override (LC-A.11-5), the
Ventilation profile-index behaviour and `modeId` meaning (LC-A.11-6), the Eco+
commands (LC-A.11-7), the weekday↔mode-id map and the daytimer sub-control
type strings (LC-A.11-8), the midnight-wrapping window (LC-A.11-9).

## 5. Deviations, assumed decisions, placeholders

1. **`set_temperature_plan(state, target_low=None, target_high=None, target=None)`**
   — the package spec lists `(state, target_low, target_high)`, but the fork
   also distinguishes "the user moved one number" from "the user moved a
   range": the single form adopts the comfort temperature, the range form
   moves the pair. Rather than lose that, the function takes an explicit
   `target`. Documented in the docstring and `docs/controls/climate.md`.
2. **Booleans are keyword-only** —
   `packed_custom_temperature(t, *, heating, cooling)`,
   `schedule_preset_commands(*, is_overridden, operating_mode)`,
   `command_ventilation(*, active)`. The spec wrote them positionally; a bare
   positional boolean in a two-boolean call is how the fork mixed up heating
   and cooling, and ruff's `FBT001` rejects the definition anyway (A.9's
   modules take the same stance).
3. **No `×2560` constant** — packing is `(round(t*10) & 0xFFFF) << 8 | flags`,
   so the ×2560 fact lives in the docstring, the tests and the document's own
   example rather than in a constant nothing uses. A
   `TEMPERATURE_PACK_SCALE = 2560` would be dead weight; say so if the reviewer
   prefers the constant.
4. **`temperature_unit(fmt, ms_info)` is an adapter** over A.8's
   `aioloxone.structure.units.temperature_unit(ms_info, fmt)` so the library
   keeps one rule and one place to fix it; the argument order differs because
   the spec asked for the format first.
5. **`ActiveMode` has no 14/112 members** — dropped as [X fork] readings of
   the packed encoding; `active_state_from_raw` returns `mode=None` plus the
   decoded `CustomTemperature`, whose flags say what the fork tried to name.
   Consumers must not read `mode=None` as "off" (`is_known` distinguishes it).
6. **`VentilationMode` exists but is display sugar** — the ids are
   project-defined [D], so no command builder takes an enum member and
   `docs/controls/climate.md` says so.
7. **Extra public API beyond the deliverable list** (all typed, documented and
   tested): `ClimateAction`, `AcControlMode`, `LegacyRoomMode`,
   `NamedMode`/`parse_named_modes`/`named_mode_name`/`named_mode_id`,
   `SourceRef`, `OverrideEntry`/`parse_override_entries`, `format_temperature`,
   `OVERRIDE_REASONS`/`OVERRIDE_REASON_UNKNOWN`, `CUSTOM_TEMPERATURE_ALL_MODES_FLAG`,
   the `Ventilation*` enums and the per-class `decode()` methods. They exist
   because B.9/B.10 need them and a platform must not re-parse Loxone lists.
8. **No `tests/controls/conftest.py`** — `pyproject.toml` gives mypy
   `files = ["src", "tests", "scripts"]`, and a second top-level `conftest`
   module is a hard mypy error ("Duplicate module named conftest", already
   taken by `tests/structure/conftest.py`). The fixture loader therefore lives
   inside each A.11 test module, the same shape A.9's control tests use. A
   shared conftest needs a config change (`__init__.py` files or
   `explicit_package_bases`) — flagged, not done, because `pyproject.toml` is
   shared.
9. **A dependency on A.9's parse-cycle fix, resolved by rebase** —
   A.11 cannot import `aioloxone.controls` at all until
   `structure/parse.py` resolves the control registry lazily (the area modules
   subclass `Control` at runtime), so this branch carried that fix as its own
   commit. `wp/A.9-controls-lighting` merged the identical change first, so the
   rebase onto `3f3c2b6` dropped ours and the branch no longer touches
   `parse.py`. Consequence for planning: a controls WP that starts before A.9
   merges must carry the fix and expect the drop.

## 6. Out-of-scope findings (not in the diff)

- A.9's branch was cut before the A.3 merge, so its own history had no
  `protocol/tables.py`; whatever it merged with carried A.3 already, but a
  future controls WP cut from an older `main` will hit the same two gaps
  (parse cycle, missing A.3 shapes) and should rebase rather than patch.
- The IRCv2 `details.timerModes` ids are free numbers chosen by the
  Miniserver [D]; an id ≥ 16 collides with the custom-temperature flag byte,
  so a platform must resolve names from `timer_modes` and never feed a raw
  id into `unpack_custom_temperature`. Recorded in LC-A.11-1's fail branch.
- `details.modes` (Ventilation) and `details.modes`/`airflow`/`fanspeed`
  (AcControl) are the same `{id, name}` shape, and daytimer names arrive as
  proprietary *text* — three spellings of "a list of named options". If A.13
  types more control families, one shared `NamedMode` parser is the place.
- `overrideEntries[].source` and the daytimer `modeList` names are user text:
  redaction material when a platform logs a decoded state (rule 2).
- `scripts/__pycache__/*.pyc` is tracked, so any `pytest` run dirties it and
  the `agent files meta test` hook then reports "files were modified by this
  hook". Every run of `prek` after a test run needs either a discard or a
  second pass. Worth fixing in A.1's footprint (ignore `__pycache__`, or stop
  tracking it) so a green gate never depends on run order.
- Nothing in `controls/__init__.py` was touched; the climate and daytimer
  `TYPES` were already registered by A.8, so no registry change was needed.

## 7. Notes for dependent packages

- **B.9 (climate entity).** Mode list from `capability_modes(possible_capabilities,
  range_allowed=range_possible)`; the shown mode from `OperatingMode.from_code`
  → `.climate_mode`; presets from `typed_details.timer_modes` (names are
  project text) plus the "Schedule" preset built with
  `command_schedule_preset`. `set_temperature_plan` is the whole
  `async_set_temperature` path — it decides single-vs-range-vs-manual and skips
  no-op writes; pass `target` for the single widget and
  `target_low`/`target_high` for the range widget. Action: IRCv2 has no single
  "action" state, so combine `operatingMode`/`currentMode` (and
  `overrideReason`) yourself; `ac_action`/`ac_climate_mode` are AcControl only.
- **B.10 (fan / water heater).** `Ventilation.presets` + one synthetic
  "Automatic" (`command_automatic()`) are the preset list; a percentage is
  `command_timer(duration, speed, mode_id, profile_index)` with a duration the
  user or the entity picks, and it *reverts*. Never send a `VentilationMode`
  member as `mode_id` — resolve it from `modes`. `decode("speed", …)` is the
  percentage source.
- **B.14 / B.18 (IRC numbers, override switch).** Every setter is a builder on
  `IRoomControllerV2`; the Eco+ pair is [R] and LC-A.11-7, so keep those
  entities behind the config flag until then. `{until}` values come from
  `aioloxone.protocol.timebase` (A.4), not from a timestamp here.
- **A.15 (`aioloxone watch`).** LC-A.11-1 and LC-A.11-6 both start with a
  read-only watch of one uuid; the entry text names the exact states.
- **A.5 (fake Miniserver).** `FakeMiniserver` gains nothing from this WP: the
  climate commands are plain strings, so the fake can answer
  `jdev/sps/io/<uuid>/override/...` without knowing the semantics — but a
  climate conformance entry should echo the states the builders imply
  (`activeMode`, `operatingMode`, `speed`, `activeTimerProfile`), which is
  cheapest to do while writing the fake's climate handler.
- **Branch tip:** see the last line of this report; the branch is unmerged and
  nothing was pushed.

## 8. Branch

`wp/A.11-controls-climate`, cut from `main` at `5ac6160`, unmerged, nothing
pushed, no tag, no PR. The tip is the commit that adds this report — run
`git log -1 --format=%H` on the branch for it, and
`git log --oneline main..wp/A.11-controls-climate` for the six commits.
