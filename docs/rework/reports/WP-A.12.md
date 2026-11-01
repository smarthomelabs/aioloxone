# WP-A.12 report — Controls: energy, audio zone, weather, system

Branch `wp/A.12-controls-energy-media-system`, worktree `.wt/A.12`,
base `main@da59e10` (with A.8 `695cb56` and A.3 `6cd5679` merged).

## 1. What changed and why

### Commits (`git log --oneline main..`)

| Hash | Subject |
|---|---|
| `271a0af` | structure: import the control registry lazily to break the import cycle |
| `ec4fa25` | controls: energy read models (Meter, EnergyManager, PowerUnit, Wallbox, EFM) |
| `d0ea512` | controls: AudioZoneV2 commands and state decoding |
| `f8b5153` | controls: map decoded weather tables onto the weatherServer section |
| `9d3d023` | controls: Message Center, notifications, sys/info and cfg/api parsing |
| `ad6a0c6` | docs: LC-A.12-1..9 and the Unreleased entry for the A.12 controls |

### Files (one line each)

- `src/aioloxone/controls/energy.py` — Meter registers (roles, formats
  with the `totalFormatNeg` chain, units), `MeterType`, storage percent,
  EnergyManager(2) load payload parsers, PowerUnit bitmask helpers,
  Wallbox Gen. 2 (+ `Wallbox` alias) with `WallboxSession`, Energy Flow
  Monitor tree + the two read commands, WallboxManager/LoadManager/
  SpotPriceOptimizer/PVProductionForecast read models. 12 types in
  `TYPES`.
- `src/aioloxone/controls/media.py` — command builders returning action
  words, `AudioZoneV2` methods wrapping them in `Command(uuid_action,
  action)`, `PlayState`, `ZoneAvailability`, volume-mode helpers, TTS
  encoding. Fork fiction (`on/off/mute/source`, metadata states) absent.
- `src/aioloxone/controls/weather.py` — `WeatherCondition` keyed by
  weatherType ids, `WeatherServer` view of the A.8 section,
  `decode_weather_table` → `WeatherSnapshot`/`ForecastEntry` over A.3's
  decoded tables. `TYPES = ()` (section, not control type).
- `src/aioloxone/controls/system.py` — Message Center entries/summary/
  issue-ids/severity, notifications, `parse_sys_info` (XML),
  `parse_cfg_api` (LL + Python-repr value), `sun_times`. `TYPES = ()`.
- `src/aioloxone/structure/parse.py` — lazy control-registry seam (see §6).
- `tests/fixtures/controls/A.12.json` — one synthetic structure file:
  four Meters, EnergyManager(2), PowerUnit, Wallbox2 + Wallbox, EFM,
  WallboxManager, LoadManager, SpotPriceOptimizer, PVProductionForecast,
  AudioZoneV2, weatherServer section (with `weatherFieldTypes` /
  `weatherTypeTexts`), messageCenter, globalStates. Synthetic uuids and
  generic names only.
- `tests/controls/{__init__,conftest}.py`, `test_energy.py`,
  `test_media.py`, `test_weather.py`, `test_system.py` — 119 tests.
- `docs/controls/{energy,media,weather,system}.md` — evidence-tagged
  surface docs.
- `LIVE-CHECKS.md` — LC-A.12-1…9 appended (open section, before F#15).
- `CHANGELOG.md` — one `## Unreleased → Added` bullet naming the fiction
  that was deliberately not ported.

## 2. Verification (all from the worktree root)

| Command | Result |
|---|---|
| `uv sync --locked --all-extras` | Checked 46 packages (no lock change) |
| `uv run pytest` | **557 passed**, coverage TOTAL 98 % |
| `uv run python scripts/check_coverage.py` | OK — all 34 modules > 95 % (energy 95.47, media 98.58, system 98.86, weather 95.60) |
| `uv run ruff check .` / `uv run ruff format --check .` | All checks passed / 65 files formatted |
| `uv run mypy` | Success, no issues in 65 source files |
| `uv run prek run --all-files` | every hook Passed |

`scripts/__pycache__/*.pyc` was rewritten by the first prek run; restored
with `git checkout --` and never committed (known worktree churn).

## 3. Non-vacuity evidence (each defect reintroduced, recorded, restored)

Note: after a revert, `touch` the module — a same-second revert with an
identical file size leaves a stale `.pyc` (bit me once; re-runs then clean).

1. **Meter loop over EnergyManager2 (fork fiction F#19)** — added `"Gpwr"`
   to `_METER_ROLES` + `METER_REGISTER_ORDER` →
   `TestEnergyManager2::test_meter_loop_finds_nothing_on_em2_or_power_unit`
   **failed**; reverted (verified `meter_registers(em2) == ()` again,
   119/119 green).
2. **Dropped `totalFormatNeg` from the fallback chain** →
   `TestRegisters::test_total_neg_falls_back_to_total_format` **and**
   `test_bidirectional_registers_order_roles_and_formats` **failed** (2
   failed); reverted.
3. **Fork fiction command re-added** (`def on(self)` on `AudioZoneV2`) →
   `TestFictionRemoved::test_fork_fiction_commands_are_not_ported[on]`
   **failed**; reverted.
4. **Text-ordered weather ids** (swapped `CLEAR`/`CLEAR_SKY`) →
   `TestConditionMapping::test_conditions_are_keyed_by_id_not_text`,
   `TestWeatherServerSection::test_from_parsed_structure`,
   `test_texts_never_drive_the_condition` **failed** (3 failed); reverted.
5. **Found by a test while writing it**: `presence_allowed` was coded
   `bool(raw & 0b011) == 0b011` — always `False`; the fixture test failed
   first, then the code was fixed to the mask comparison (`d0ea512`
   message records it).
6. Severity buckets are parametrised exactly at the fork boundaries
   (`0→INFO, 1→WARNING, 3→ERROR, 4→CRITICAL`); changing `>` to `>=` in
   `from_entry_value` fails `(3, ERROR)` by inspection (not separately
   executed).

## 4. Evidence

- [D] all state/command sets from *Structure File* v17 (sections read via
  the cached `StructureFile-v17.txt`), the `-1337` price sentinel, the
  `totalFormatNeg` chain, storage `storageMax`, EFM `getNodeValue/get`,
  the notification shape, the sunrise-seconds/sunset-minutes
  contradiction.
- [O] maintainer fw-17 device JSON (shapes only, nothing quoted):
  `weatherFieldTypes`/`weatherTypeTexts` shapes and the English weather
  type texts; live `/jdev/sys/info` element names and `cfg/api`
  Python-repr-with-`true`-tokens value (R4 §2.12 capture).
- [X] fork port sources (`sensor.py`, `media_player.py`) for the severity
  buckets, `getEntries/2`, Meter role/format tables, `Wallbox` spelling.
- [D-public] Loxone *Weather Server* knowledge base (id range; wording
  difference for ids 4-7 recorded in the enum docstring and LC-A.12-8).
- [I] items behind named helpers: bit bases (`device_info_flags`,
  `fuse_outputs`, `load_manager_mask`), `accepts_absolute_volume` /
  `volume_step_command` / `tts_command`, `ForecastEntry.time`,
  `sun_times` unit constants — each referenced to its LC entry.

Evidence tags were kept honest by grepping every `LC-A.12-*` reference in
`src/` and tests against `LIVE-CHECKS.md` — all nine entries exist and
every entry names its flip-point helper.

## 5. Deviations, assumed decisions, placeholders

- **Read models only**; the EFM `getNodeValue`/`get` builders are kept as
  *reads* (they change nothing) — everything else write-like
  (Meter `reset`, `setMinSoc`, Wallbox power, optimizer cycles) is
  post-1.0 per the package spec.
- `EnergyRole` replaces fork device-classes; `MeterType.from_details`:
  missing/empty → unidirectional, non-string → unidirectional (documented
  default), free-form string → legacy.
- "Bit n" read as `1 << n` everywhere (LC-A.12-2); LoadManager masks
  0-based.
- Wallbox registered under **both** type names (alias subclass,
  LC-A.12-3).
- `PAUSE = "pause"` (document spells `Pause`; words case-insensitive
  [O]); TTS percent-encodes the text as one path segment [I, LC-A.12-4].
- `parse_cfg_api` flow: outer string is JSON-pre-parsed when possible;
  a non-JSON string flows to the value coercion (JSON → token-swapped
  Python literal), so both the LL envelope *and* a bare repr value work.
- `xml.etree` with a justified `# noqa: S314` (no-new-dependency policy;
  input size-capped at 1 MiB; observed replies carry no entities).
- `ForecastEntry.time` reuses A.3's `weather_entry_time` — LC-A.12-5 is
  explicitly a consumer-side pointer to LC-A.3-3, not a second question.
- The fixture's weather text is synthetic English; the "different
  language" proof is a direct `type_texts={2: "ensoleillé"}` test.

## 6. Out-of-scope findings (not in the A.12 feature diff)

1. **A.8 latent defect, fixed here** (`271a0af`): `structure/parse.py`
   imported `aioloxone.controls` at module level, so `import
   aioloxone.controls` raised a partial circular import the moment an
   area module imported anything back from `aioloxone.structure.model`.
   Siblings A.9-A.11 hit the same wall — rebase onto this branch's fix
   (or replicate it).
2. `tests/structure/conftest.py` + `tests/controls/conftest.py` collide
   as duplicate `conftest` modules under `mypy strict` (files = src,
   tests, scripts); solved with `tests/controls/__init__.py`. The next
   package adding a second test conftest needs the same one-line fix.
3. `structure/model.py` `GlobalStates.sun_times` docstring references
   `:meth:`raw_seconds``, which does not exist (dangling A.8 reference;
   not touched — A.8's file).
4. `WeatherSnapshot.kind` docstring originally referenced a
   `WeatherServer.snapshot` method that was never in this WP's API list;
   reworded to name `state_name` as the stamping helper (still in my own
   file, no finding left).

## 7. Notes for dependent packages

- **B.11 (sensors/climate):** every energy sensor is driven by
  `MeterRegister(role, format, unit)` — device class from `role`, never
  from names; storage % via `Meter.storage_level_percent` (LC-A.12-1);
  sun-time sensors sit on `sun_times` (LC-A.12-7 flip point).
- **B.12 (media players):** call `accepts_absolute_volume(zone.volume_modes)`
  before `set_volume`; there are *no* metadata/queue states on the
  Miniserver — Audioserver metadata is A.14 territory. Fiction commands
  must not be reintroduced (negative test guards the library side).
- **B.21 (intercom/TTS):** `zone.speak(text)` percent-encodes — the door-
  bell speech path; encoding is LC-A.12-4's flip point.
- **B.23 (weather UI):** iterate `WeatherSnapshot.entries`, key icons by
  `WeatherCondition` (ids are stable across languages); x-axis times come
  from `ForecastEntry.time` and inherit LC-A.3-3's open epoch; use
  `WeatherServer.state_name` to stamp `kind`.
- **B.29 (repairs/diagnostics):** key issues with
  `message_center_issue_id(entry_uuid, namespace=config_entry_id)`; map
  `Severity` to repair severity there, not in the library; count only via
  `message_center_summary` (historic entries are resolved); surface
  `SysInfo.unknown_children` rather than dropping them; redact
  `SysInfo.ip/.name` and `CfgApi.snr`.

Tip at time of writing: `ad6a0c6` (this report follows as the seventh
commit).
