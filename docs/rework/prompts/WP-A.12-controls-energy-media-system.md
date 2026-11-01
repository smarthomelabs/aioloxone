# WP-A.12: Controls: energy, audio zone, weather, system

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.12-controls-energy-media-system` off `main` |
| Depends on | WP-A.8 (merged); WP-A.3 (merged) for the weather table decoder |
| Runs in parallel with | WP-A.9, A.10, A.11, A.4–A.7; must not run with a WP that edits `controls/energy.py`, `media.py`, `weather.py` or `system.py` |
| Size | M (≈ 2 days; if it runs long, finish energy + weather + system and leave AudioZoneV2 for a follow-up run, saying so in the report) |
| Owner | none for the code. Later read-only checks on the house (7 legacy Meters, weather server, `/jdev/sys/info`); AudioZoneV2 and the energy blocks other than Meter need a volunteer or Dave |

You work in a git worktree of `aioloxone`:

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.12 -b wp/A.12-controls-energy-media-system main
cd ~/github/wt/aioloxone-A.12
```

Read first: `AGENTS.md`, `src/aioloxone/protocol/AGENTS.md`,
`.agents/skills/loxone-protocol/SKILL.md`, `.agents/skills/aioloxone-lib/SKILL.md`,
`.agents/skills/live-check/SKILL.md`; research
`docs/rework/research/04-loxone-protocol-and-features.md`
§1 items 3, 5, 6, §2.9 (globalStates, weather sections), §2.11, §2.12,
§3.4, §3.6, §5 (M1, M3, M4, M5, S9); `docs/rework/prompts/README.md` §4.

## Goal

1. **Energy** (`controls/energy.py`): `Meter` with its real register set
   and classes; `EnergyManager2`, `PowerUnit`, `Wallbox2`,
   `EnergyFlowMonitor` modelled from their own v17 states; read models for
   `SpotPriceOptimizer`, `PvProductionForecast`, `EnergyManager` (v1),
   `WallboxManager`, `LoadManager`. The fork's "run the Meter register loop
   over every energy block" is fiction and is removed.
2. **Audio** (`controls/media.py`): `AudioZoneV2` rebuilt from v17 (states
   `power`, `playState`, `volume`, `volumeStep`, `defaultVolume`,
   `maxVolume`, `clientState`, `serverState`, `bluetooth`, `isLocked`, …;
   commands `play`, `pause`, `prev`, `next`, `volume/{v}`, `volUp`,
   `volDown`, `tts/{text}/{vol}`, `playZoneFav/{id}`, `bluetooth/{0|1}`,
   `presence/{on|off}`). The fork's `on`/`off`/`mute`/`source` commands and
   `active`/`mute`/`source`/`sourceList`/`favouriteList`/`metadata` states
   are fiction and are removed.
3. **Weather** (`controls/weather.py`): `WeatherServer` from the structure
   (`states.actual`, `states.forecast`, `format`, `weatherTypeTexts`,
   `weatherFieldTypes`) plus decoding of identifier-7 tables into typed
   `WeatherSnapshot` and hourly `ForecastEntry` records; a condition enum
   keyed by the Loxone weather type **id**, not the localised text.
4. **System** (`controls/system.py`): `MessageCenter` (entries, severities,
   issue id helper), `globalStates.notifications` payload model, and parsers
   for `/jdev/sys/info` (undocumented XML tree) and `/jdev/cfg/api`.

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

- `custom_components/loxone/sensor.py:138-230`: `METER_STATE_CLASSES`,
  `METER_FORMAT_KEYS`, `METER_FORMAT_FALLBACK_KEYS` (`totalNeg` →
  `totalFormatNeg` → `totalFormat` → `"%.1f"`), `meter_format` (`:161`),
  `METER_NAME_SUFFIX`, `METER_FAMILY_TYPES` (`:187`, the fiction),
  `meter_device_model` (`:546`), `meter_sub_sensor_kwargs` (`:590`, register
  list only). State classes become neutral enums (`EnergyRole.POWER`,
  `ENERGY_TOTAL`, `ENERGY_EXPORT`, `STORAGE_PERCENT`).
- `custom_components/loxone/sensor.py:384-497` `_as_int_severity`,
  `message_center_summary`, `message_center_issue_severity` (neutral
  severity enum here), `message_center_entry_timestamp`,
  `_is_get_entries_response`, `message_center_issue_id`,
  `MESSAGE_CENTER_GET_ENTRIES_COMMAND` (`:226`); `:1902-1938`
  notifications sensor (payload fields).
- `custom_components/loxone/media_player.py:55-225`: keep
  `play_state_to_media_player_state` (`:55`) as a neutral `PlayState`
  decoder after checking it against v17; drop `audio_zone_power_command`
  (`:89`), `audio_zone_mute_command` (`:100`), `audio_zone_source_command`
  (`:110`), `audio_zone_source_options` (`:147`), `audio_zone_metadata`
  (`:198`) as fiction unless the v17 text documents them.
- `custom_components/loxone/pyloxone_api/message.py:262-290`
  (`DaytimerStatesTable`, `WeatherStatesTable` returning `{}`) for context;
  the decoders themselves are A.3's.
- Fork tests to mine: `tests/test_wp65_meter_family.py`,
  `tests/test_wp73_entity_state.py` (Meter `totalFormatNeg`),
  `tests/test_message_center.py`, `tests/test_wp67_audio_zone.py` (keep only
  what v17 supports), `tests/test_units_from_formats.py`.

### Research and specification

- Structure File v17 (`~/Library/Caches/pyloxone/StructureFile-v17.txt`):
  weatherServer (~388, Weather-State-Events ~400, weatherTypeTexts ~412,
  weatherFieldTypes ~415), messageCenter (~470), globalStates (~309),
  AudioZoneV2 (~1526), EnergyManager2 (~2508), EnergyFlowMonitor (~2606),
  Meter (~4356), PVProductionForecast (~4778), SpotPriceOptimizer (~5330),
  PowerUnit (~6250), Wallbox2 (~6308); EnergyManager, WallboxManager and
  LoadManager by name.
- `~/github/loxone-mac/docs/pyloxone/statistics-weather-visibility.md`,
  `units-and-formats.md` [R]; `~/github/loxone-mac/docs/pyloxone/live/`
  (read-only, for the `/jdev/sys/info` and `/jdev/cfg/api` shapes; quote
  element names only).
- Fork `docs/review/LIVE-MINISERVER-CHECKS.md` #5–#7, #14 (audio, fiction),
  #19 (Meter family register set).

### Code from earlier WPs

`aioloxone.structure` (A.8: `Control`, `MsInfo` incl. `currency`,
`GlobalStates`, `WeatherServer` raw section, `clean_unit`),
`aioloxone.controls` registry and stubs, `aioloxone.protocol.tables` (A.3:
`WeatherTable`, `WeatherEntry`), `aioloxone.protocol.timebase` (A.4).

## Deliverables

- `src/aioloxone/controls/energy.py`: `Meter` (details `type`
  uni/bi/storage, `actualFormat`, `totalFormat`, `totalFormatNeg`,
  `storageFormat`, `storageMax`; states `actual`, `total`, `totalNeg`,
  `storage`, period totals `totalDay/Week/Month/Year`, `totalNeg…`),
  `meter_registers(meter) -> tuple[MeterRegister, ...]` (state name, state
  uuid, role, format, unit), `meter_format(details, state)`,
  `storage_percent(storage, storage_max)`; `EnergyManager2`,
  `PowerUnit` (`fuse` and `deviceInfo` bitmasks decoded),
  `Wallbox2` (session JSON parsed), `EnergyFlowMonitor` (node tree typed:
  Grid/Storage/Production/Load/Wallbox/Group with ctrlUuids), read models
  for the rest; `TYPES`.
- `src/aioloxone/controls/media.py`: `AudioZoneV2`, `PlayState`,
  `ZoneAvailability(client_state, server_state)`, builders
  `volume_command`, `volume_step_command(up, volume_modes)`,
  `tts_command(text, volume)` (text encoding rule stated and tested),
  `favourite_command(fav_id)`, `bluetooth_command(on)`,
  `presence_command(on)`; details `playerid`, `server`, `volumeModes`.
- `src/aioloxone/controls/weather.py`: `WeatherServer`, `WeatherField`,
  `WeatherCondition` (id-keyed), `decode_weather_table(table, fields) ->
  WeatherSnapshot`, `ForecastEntry`.
- `src/aioloxone/controls/system.py`: `MessageCenter`, `MessageEntry`,
  `Severity`, `message_center_summary`, `message_center_issue_id`,
  `Notification` (uid, ts, title, message, level, uuid),
  `parse_sys_info(xml) -> SysInfo` (attributes `Version`, `Boot`, `Load`,
  `IP`, `Name`; children `WatchdogWarnings`, `RebootReason`,
  `CrashedPicoC`, `CarrierErrors`, `SdUsage`, `SDerrors`, `SDlocks`,
  `MaxHeap`, `RdPerf`/`WrPerf`, `AuthErrors`, `SocketErrors`, `NTPErrors`,
  `WeatherErrors`, `MailErrors`, `Link`/`LAN` counters; unknown children
  kept as a mapping), `parse_cfg_api(text) -> CfgApi` (`snr`, `version`,
  `hasEventSlots`, `isInTrust`, `local`). XML parsing with the standard
  library `xml.etree.ElementTree` on trusted-size input (reject > 1 MiB).
- Tests `tests/controls/test_energy.py`, `test_media.py`, `test_weather.py`,
  `test_system.py`; overlay `tests/fixtures/controls/A.12.json` (one
  bidirectional Meter, one storage Meter, one legacy Meter with only
  `actual`/`total`, one EnergyManager2, one PowerUnit, one Wallbox2, one
  EnergyFlowMonitor, one AudioZoneV2, a weatherServer section); synthetic
  XML sample for sys/info built from element names only.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Meter `actual` = power/measurement, `total` = energy/total_increasing | O (7 meters, live) | fork `sensor.py:138-160` | `meter_registers` | – |
| `totalNeg` uses `totalFormatNeg`, fallback `totalFormat`, then `%.1f` | D (13.01+) | SF Meter | `meter_format` | – |
| Meter `type` uni/bi/storage; `storage/storageMax` → % | D | SF Meter | `storage_percent` | `LC-A.12-1` (volunteer with storage meter) |
| EnergyManager2 / PowerUnit / Wallbox2 / EFM states as documented; fork loop finds nothing | D; fork **fiction** | SF, R4 M5 | per-class decoders | F#19 → `LC-A.12-2` |
| Wallbox Gen 2 wire type `Wallbox2` vs `Wallbox` | I | R4 §5 verification debt | `TYPES` registers both names | `LC-A.12-3` |
| AudioZoneV2 v17 state/command set; fork `on/off/mute/source/metadata` are fiction | D; fork **fiction** | SF ~1526, fork #5–7, #14 | `AudioZoneV2` | `LC-A.12-4` (HW-Dave) |
| `volUp`/`volDown` respect `volumeModes` | D (confirm) / I | SF AudioZoneV2 | `volume_step_command` | `LC-A.12-4` |
| TTS text encoding | I | – | `tts_command` | `LC-A.12-4` |
| Weather values arrive only in identifier-7 tables; map by type id | D | SF ~388-415, R4 §2.11 | `decode_weather_table` | – |
| Weather entry `timestamp` epoch | I (R4 verification debt) | R4 §5 | `ForecastEntry.time` helper | `LC-A.12-5` (owner's house, read-only) |
| `/jdev/sys/info` element set | O (undocumented) | R4 §2.12, loxone-mac live capture | `parse_sys_info` | `LC-A.12-6` (owner, read-only, fw 17) |
| Notifications payload `{uid, ts, type 10, title, message, data{lvl, uuid}}` | D | SF globalStates | `Notification` | – |
| `sunrise` seconds vs `sunset` minutes since midnight | D (inconsistent in the document) | SF globalStates | `sun_times()` | `LC-A.12-7` |

## Tests

- Parametrised literals: register sets for the four Meter shapes (legacy
  meters produce exactly `actual` + `total` — the owner's 7 meters must not
  change), format fallback chain, storage percent edge cases (`storageMax`
  0 or missing), PowerUnit bitmasks, Wallbox2 session JSON (valid, empty,
  malformed), EFM node tree.
- AudioZoneV2: every builder; play-state decoding; no builder emits `on`,
  `off`, `mute` or `source/` (explicit negative test).
- Weather: a synthetic table round trip (build bytes with A.3's encoder or
  `struct`, decode, compare fields and units); condition mapping for every
  id in a synthetic `weatherTypeTexts`; unknown id → `UNKNOWN`.
- System: message-center summary; sys/info parse of a synthetic tree and
  of a tree with unknown children; oversize input rejected.
- **Non-vacuity proof:** re-add the Meter loop over `EnergyManager2`,
  restore the fork's `audio_zone_power_command`, map weather by text instead
  of id, drop the `totalFormatNeg` fallback; see tests fail; record in commit
  bodies; restore.

## Documentation

- `CHANGELOG.md` `## Unreleased` (prose; name the removed fiction).
- `LIVE-CHECKS.md`: `LC-A.12-1` … `LC-A.12-7`; mark which need Dave or a
  volunteer, which the owner can run read-only.
- `docs/controls/energy.md`, `media.md`, `weather.md`, `system.md`.

## Out of scope

HA sensors/media_player/weather entities (B.11, B.12, B.21, B.23, B.29),
statistics (A.13), the Audioserver websocket (A.14), writes to energy
blocks (`setMinSoc`, Wallbox2 control: post-1.0), price/forecast entities.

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
- Never copy from the owner's structure file or captures; element names and
  shapes only. Synthetic fixtures.
- No HA imports, no I/O; ruff py313; `mypy --strict`; no new dependency
  (`xml.etree` is stdlib).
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

README §4.8, plus: the confirmed AudioZoneV2 and energy state/command sets
(Structure File lines); which fork tests were dropped as fiction; whether
AudioZoneV2 was finished in this run.
