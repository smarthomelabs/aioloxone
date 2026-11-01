# Climate controls (WP-A.11)

Typed classes and neutral semantics helpers for the climate block family in
`aioloxone.controls.climate`: `IRoomControllerV2`, `IRoomController` (v1),
`AcControl`, `ClimateController`, `ClimateControllerUS` and `Ventilation`.
Source of truth: Loxone *Structure File* v17, cited by section [D]; the
PyLoxone fork at `d266d8e` supplied *decisions*, never facts [X]; the
maintainer's Miniserver settled the Ventilation question [O]. Every row
carries its tag; every `[I]` rule sits behind a named helper with an
`LC-A.11-…` entry in [`LIVE-CHECKS.md`](../../LIVE-CHECKS.md).

Conventions shared with [the lighting guide](lighting.md) and
[the structure model guide](../structure.md): typed
states/details are uuid maps where a missing optional state is `None`, a
command builder returns only the action word for
`jdev/sps/io/<uuidAction>/<action>`, and `decode(state_name, raw)` decodes
the states that have a documented encoding and passes plain numbers
through. Nothing here imports Home Assistant: `ClimateMode`,
`ClimateAction`, `OperatingMode`, `ActiveMode` and `CapabilityBits` are the
vocabulary the integration (B.9) maps onto `HVACMode`/`HVACAction`/presets.

## The three number encodings

| Encoding | Rule | Evidence | Helper |
|---|---|---|---|
| Temperature in a command path | `format_temperature(21.5)` → `"21.5"`, `22.0` → `"22"`, never `21.500000000000004` | the fork interpolated floats [X] | `format_temperature` |
| Packed custom temperature (IRCv2 schedule entry, manual override value) | uint32: low byte = flags (`0x10` custom, `0x20` heating allowed, `0x40` cooling allowed), the next 16 bits = temperature × 10 as **int16** — hence ×2560 per degree, and negatives (a °F project below zero) round-trip. The document's own example, 22.5 °C heating only, is 57 648 | [D IRCv2 Daytimer "Manual Temperature Range in Schedule"] | `packed_custom_temperature`, `unpack_custom_temperature` |
| Timestamp in a command (`{until}`) | raw **seconds since 2009**, converted by `aioloxone.protocol.timebase` (A.4), never formatted here | [D IRCv2, overrideEntries] | `override_command` |

`states.activeMode` of an IRCv2 goes through `active_state_from_raw`: below
112 it is a documented timer mode (0 Economy, 1 Comfort, 2 Building
protection, 3 Manual, 4 Off) [D], at or above 112 it is a packed custom
temperature [D, X fork]. The fork's labels for those two cases — 14
`fixed`, 112 `fixed_dynamic` — are not documented codes and stay out of the
neutral vocabulary; the boundary itself is LC-A.11-1.

## Temperature unit — one rule for the whole library

`temperature_unit(lox_format, ms_info)` is the argument-order adapter over
`aioloxone.structure.units.temperature_unit` (A.8), which owns the rule:
whole whitespace-separated unit tokens decide (`%.1f°F` is Fahrenheit,
`%.1f°C Fußboden` is Celsius), and `%.1f°`, `%.1f`, an empty or a missing
format fall back to `msInfo.tempUnit` (0 °C, 1 °F) [D msInfo]. The substring
test upstream used (`"F" in fmt`, upstream `e9f0c71`) read every label with
a capital F as Fahrenheit and is what this replaces [X]. A control's own
`IRoomControllerV2.temperature_unit(ms_info)` prefers `details.format`
[D].

## IRoomControllerV2

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | the documented single-value states (`activeMode`, `operatingMode`, `currentMode`, `overrideReason`, `prepareState`, `tempActual`/`tempTarget`, the comfort/economy/protection temperatures, `capabilities`, `shading*`, `co2`, `humidityActual`, `fan`, `ventMode`, `co2Target`, …); anything a variant lacks is `None` | [D IRCv2 States] |
| `typed_details` | `format`, `timer_modes` (`details.timerModes`), `connected_inputs`, `possible_capabilities`, `single_comfort_temperature` (both spellings [O]), `sources`, `linked_ac_controls`, `linked_fancoils` | [D IRCv2 Details] |
| `range_possible` | both "active heat" and "active cooling" set in `possibleCapabilities` | [D] |
| `temperature_unit(ms_info)` | the unit to show for this control's numbers | [D] |
| `override_command(mode_id, until, temp)` | `override/{modeId}/[{until}]/[{temp}]` | [D] + LC-A.11-1 |
| `command_stop_override()` | `stopOverride` | [D] |
| `command_set_operating_mode(mode)` | `setOperatingMode/{-1…5}`, refused outside the documented table | [D] |
| `command_manual_temperature`, `command_comfort_temperature`, `command_comfort_temperature_cool`, `command_comfort_tolerance` (0.5-3.0 enforced), `command_absent_min/max_temperature` (offsets, not temperatures), `command_comfort_mode_temp` (absolute) | one builder per documented command | [D] |
| `command_eco_plus_min/max_temperature` | `setecoplusmin/maxtemperature` — in Loxone Config's command table, not in the v17 IRCv2 list | [R] + LC-A.11-7 |
| `command_step_temperature(delta)` | `increasetemperature/{amount}` / `decreasetemperature/{amount}` — the fork lacked both | [D] |
| `command_set_fan(mode)` / `command_set_air_dir(mode)` | `setFan` / `setAirDir` to the linked AC unit (since 16.2) | [D] + LC-A.11-2 |
| `command_heating_boundary` / `command_cooling_boundary`, `command_shading_temperature_heat/cool`, `command_activate_presence_schedule` | as documented | [D] |
| `command_schedule_preset(is_overridden=…, operating_mode=…)` | the "back to the schedule" preset: `stopOverride` while an override runs, else `setOperatingMode/0` | [D, I] + LC-A.11-5 |
| `command_set_temperature_plan(state, target_low, target_high, target)` | the commands for one target request — see below | [D, X] |
| `decode` | `activeMode` → `ActiveState`, `operatingMode`/`currentMode` → `OperatingMode`, `overrideReason` → slug, `capabilities` → `CapabilityBits`, `openWindow` → `bool` | [D] |

### The set-temperature plan

`set_temperature_plan` is the fork's complexity-21 `plan_set_temperature`
rebuilt as rules [X fork `climate.py:224`]:

| Situation | Commands |
|---|---|
| active value is a packed custom temperature | `override/{packed}/{until or -1}/{temp}` [D, I] |
| Manual active mode, a manual operating mode, or dual hardware that cannot do ranges (`SingleComfortTemperature`) | `setManualTemperature/{temp}` [D] |
| range-capable automatic/manual mode, Comfort window | `setComfortTemperature/{low}`, `setComfortTemperatureCool/{high}` [D] |
| same, Economy window | `setAbsentMinTemperature/{comfort_low - low}`, `setAbsentMaxTemperature/{high - comfort_cool}` — offsets, floor `TEMPERATURE_STEP` [D, X] |
| same, Building-protection window | `setecoplusmintemperature/{low}`, `setecoplusmaxtemperature/{high}` [R] + LC-A.11-7 |
| anything else with one number | `setComfortModeTemp/{temp}` — absolute; the fork's offset form asked for 1 °C instead of 22 °C (upstream #530) [D, X] |

A command whose value already equals the reported state is dropped: an
unknown command also answers `Code 200` with `"0"`, so redundant writes are
noise rather than proof [O]. The PC-02 defect (the building-protection low
side compared against the cooling comfort name and raised `NameError`) is
regression-tested [X fork].

### Overrides

`override_reason(code)` maps the v17 `overrideEntries.reason` table 0-20 to
translation slugs and returns `"unknown"` for anything else, so a newer
firmware never produces a per-code key we never declared [D]; only the slug
*wording* is ours (LC-A.11-3). `parse_override_entries` decodes the
`overrideEntries` JSON list tolerously (`start`/`end` are seconds since
2009, `end` is 0 while the override is active, `source` is a display name
and therefore redaction material) [D, O].

`OVERRIDE_UNTIL_OPEN` (`-1`) is what `override_command` puts in `{until}`
when the caller passes a temperature but no end time: the document has two
optional trailing segments and no documented "no end" value, and dropping
the slot would slide the temperature into `{until}` [I] — LC-A.11-1 asks
the hardware which form it wants. This is also the fix for the fork's
`override/{temp*2560+112}/{temp}` [O fork `climate.py:262`].

## IRoomController (v1)

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `mode`, `serviceMode`, `currHeatTempIx`/`currCoolTempIx`, `tempActual`/`tempTarget`, `error`, `override*`, `openWindow`, `manualMode`, `stop` | [D Intelligent Room Controller] |
| `typed_details` | `restricted_to_mode` (1 cooling only, 2 heating only), the heating/cooling period boundaries, `temperature_ids` | [D] |
| `temperature_uuids()` | the `states.temperatures` uuid **list** — a list state lives in `Control.raw`, not in `typed_states` | [D, O] |
| `climate_mode(mode, service_mode)` | service mode 1 ("heating and cooling off") wins over any mode; the documented 0-6 table; unknown codes are `OFF` [X fork PC-26] | [D, X] |
| `climate_modes()` | the modes to offer, limited by `restrictedToMode` | [D] |
| `command_mode`, `command_for_mode`, `command_service`, `command_start_timer`, `command_stop_timer`, `command_set_temperature` | `mode/{0-6}`, `service/{0-4}`, `starttimer/{id}/{secs}`, `stoptimer`, `settemp/{id}/{temp}`; 1 and 2 are not selectable, "off" is the service mode | [D names, I syntax] + LC-A.11-4 |
| `temperature_id_for(mode, heat_ix, cool_ix)` | modes 2/4/6 use the cooling index [D] | [D] |

The fork's pre-0.11 mode guess sent `setMode/4` — automatic *cooling* — for
off (upstream #530); the table above is the document's.

## AcControl

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `status`, `mode`, `fan`, `defaultFan`, `ventMode`, `operatingmodes`/`fanspeeds`/`airflows`, `pause*`, `temperature`, `targetTemperature`, `silentMode`, `override`, `settings`, `minTemp`, `maxTemp` | [D ACControl States] |
| `typed_details` | `type`, `modes`, `airflow`, `fanspeed`, the connected masks, `external_controlled`, `uuid_external`, `uuid_climate` | [D] |
| `inline_mode_lists` | the `*modes`/`*speeds`/`*airflows` values when the file carries the JSON text instead of a uuid | [O] |
| `ac_action(status, mode)` / `ac_climate_mode(status, mode)` | off is `IDLE`/`OFF` whatever the mode says; 1 auto, 2 heat, 3 cool, 4 dry, 5 fan | [D says "1-5" and names none] + LC-A.11-2 |
| `command_toggle/on/off`, `command_set_target`, `command_set_mode`, `command_set_fan`, `command_set_air_dir`, `command_start_pause`, `command_cancel_pause` | as documented | [D] |
| `command_set_override(duration, mode, fan, airflow, target)` | `setoverride/{duration}/{mode}/{fanspeed}/{airflow}/{targettemp}` (since 15.1); 0 keeps the current setting, a duration ≤ 0 builds the documented `setoverride/0` stop | [D] |

`AcControlMode` (1-5) is the fork's numbering, the only reading available;
B.9 must not present its names as Loxone's [X, I].

## ClimateController and ClimateControllerUS

Both are the central HVAC source blocks: `typed_details` gives the
capability/connected masks, and the builders cover `autoMode/{-1,0,1,2}`,
`setServiceMode/{0-4}`, `ventilation/{0,1}`, the heating/cooling boundaries
and `resetMaintenance` (ClimateController) [D], plus `setMode/{0-3}`,
`startmodetimer/{mode}/{until}/{modeend}`,
`startVentilationTimer/{until}`, `useEmergency/{0,1}`,
`startEmergencyTimer/{until}`, `setMinimumTempCooling`,
`setMaximumTempHeating` and `setServiceMode` (ClimateControllerUS) [D].
The two numbering tables differ on purpose — `autoMode` counts from `-1`,
`setMode` from `0` — so they are validated separately and never share a
lookup [D]. Out-of-range values raise instead of being sent, because a
wrong command still answers `Code 200` [O].

## Ventilation

Read `speed` as a percentage, write it only as a timed override, and take
the presets from the block itself: `docs/decisions/A.11-ventilation-model.md`.

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `speed`, `mode`, `ventReason`, `activeTimerProfile`, `overwriteUntil`, `stoppedBy`, `controlInfo`, `temperatureSupport`, the presence/absence and humidity/air-quality inputs | [D Ventilation States] |
| `typed_details` | the presence/humidity flags (`hasIndorHumidity` misspelling accepted, correct spelling too), `type`, `modes`, `timer_profiles` | [D] |
| `presets` | the block's `timerProfiles` — index is `timerProfileIdx` | [D] |
| `modes`, `ventilation_mode_name` | project-defined airflow modes; never send an id because it is an enum member | [D, O] |
| `command_timer(interval, speed, mode_id, profile_idx)` | `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}`, `-1` = the manual timer | [D] + LC-A.11-6 |
| `command_preset(preset, mode_id=None)` | `setTimer` with the profile's own interval, speed and default mode | [D] |
| `command_automatic()` | `setTimer/0` — stops the timer, back to automatic | [D] |
| `command_absence_min/max`, `command_presence_min/max`, `command_ack_filter_change` | as documented | [D] |
| `decode` | `speed` → whole percent or `None`, `ventReason`/`activeTimerProfile` → enum or the raw code, `mode` stays raw (project-defined) | [D, X fork PC-30] |

There is **no** `command_set_mode` and no `Low/Medium/High/Auto/Away`
table: `setMode` does nothing on the maintainer's block and those names
appear in no structure file [O, *CONFIRMED NEGATIVE 2026-09-13*].

## Out of scope for A.11

Home Assistant climate/fan entities (B.9, B.10), the comfort/eco number
entities and the override switch (B.14, B.18), daytimer calendar entities
(post-1.0), schedule writes (`set/{n}/{entries}`), Heatmixer,
SolarPumpController and the pool/sauna types.
