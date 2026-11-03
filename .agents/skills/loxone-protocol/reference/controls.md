# Control types: states, commands, mapping, fiction, verified semantics

Source: Structure File v17 [D] unless tagged. "HA mapping" is the integration's target and is
a design choice, not a protocol fact. P1 = in most installs, P2 = common, P3 = niche.

## Live-verified semantics (keep the helper and its test)

| Semantics | Evidence | Helper rule |
|---|---|---|
| **Alarm:** the `on/{x}` / `delayedon/{x}` argument is the *movement* flag: `/0` suppresses movement, `/1` leaves it on. ARMED_HOME = `delayedon/0`, ARMED_AWAY = `delayedon/1`. Read: `armed && disabledMove` → HOME | **[O] 2026-09-13**, raw `armed`/`disabledMove` read back. A 707-test suite had encoded the opposite guess | `alarm_arm_value` |
| Alarm `delayedon` starts an exit-delay countdown (about 594 s on that block) before `armed` flips; `on` arms immediately; `off` disarms from either | [O] 2026-09-13 | — |
| **Dimmer:** brightness rescales to the circuit's `min`/`max` both ways; HA 128 → Loxone 75 on a min 50 / max 100 circuit; brightness 1–2 must not round to off | [O] 2026-09-10 | dimmer scale helpers |
| **Meter:** `actual` = power / measurement; `total` = energy / total_increasing; `totalNeg` uses `totalFormatNeg`; unit from the format string | [O] on 7 meters | meter classification helper |
| **Jalousie:** Loxone `position` 1.0 = closed → HA position 0 | [O] | position inversion helper |
| **Ventilation:** `setMode/{id}` does nothing; `details.modes` (exhaust/supply/heat exchanger) are not user presets; `activeMode` is an override enum (0 automatic, 6 manual), not the airflow mode; speed is settable only as a self-reverting timed override `setTimer/{s}/{speed}/{mode}/{profile}`; real presets are `timerProfiles` | **[O] 2026-09-13, negative result**; `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}` and `setTimer/0` are [D] v17 | redesign, do not port the old fan |
| **Case:** routes and command words are case-insensitive (`getPublicKey`/`getpublickey`/`GETPUBLICKEY` byte-identical); user segments are not | [O] 2026-10-18 | keep Structure File spellings |
| **Temperature unit** from whole unit tokens in the format or `msInfo.tempUnit`, not `"F" in fmt` | [D] whole-token rule; the substring test mis-reads labels and is rejected [X] — `docs/spec/structure.md` §5.3, `docs/spec/controls/climate.md` | unit helper |
| **LCV2:** moods 0 and 778 are "off"; manual mode follows circuits, master as fallback; plain turn-on prefers mood 777 | derived from a real structure file; behaviour [I], open check | LCV2 helpers |
| **NFC:** `codeDate`/`historyDate` are Unix ms; `lastcode`/`lasttag`/`events` are credentials and are never exposed | [D] + [O] shapes | redaction rule set |
| **Locks:** `jLocked` JSON → refuse commands while locked | [D], never observed locked [I] | `parse_control_lock` |

## Fiction both ways (do not re-derive)

These were shipped reading states real Miniservers never send and sending commands they
do not know; each row cites why the fiction is settled. Do not re-derive them from any
other integration:

- **AudioZoneV2:** read `active/mute/source/sourceList/favouriteList/metadata` and sent
  `on/off/mute/source/` — none exist [D][R]. Documented: states `serverState`, `clientState`,
  `playState`, `power`, `volume`, `volumeStep`, `defaultVolume`, `maxVolume`, alarm/bell/buzzer/
  tts volumes, `bluetooth`, `isLocked`, `presenceFrom/To`; commands `play`, `pause`, `prev`,
  `next`, `volume/{v}`, `volUp`, `volDown`, `tts/{text}/{vol}`, `playZoneFav/{id}`,
  `bluetooth/{0|1}`, `resetbluetoothpairings`, `presence/{on|off}`.
- **EnergyManager2, EnergyManager v1, PowerUnit, Wallbox:** the Meter register loop
  (`actual/total/totalNeg/storage`) finds nothing; their real states are below.
- **PresenceDetector illuminance/noise** sub-sensors: not in v17 [D]; one community
  integration reports them, unconfirmed [X].
- **Ventilation `setMode` presets** reading `mode`: see the verified table.

## Catalogue (key types)

| Type | Key states | Key commands | HA mapping | Prio |
|---|---|---|---|---|
| LightControllerV2 | `activeMoods`, `moodList`, `favoriteMoods`, `additionalMoods`, `circuitNames`, `daylightConfig`, `presence` | `changeTo/{id}`, `addMood/`, `removeMood/`, `plus`, `minus`, `learn/{id}/{name}`, `presence/{on,off}` | `light` (effects = moods), `scene` per mood, `switch` presence | P1 |
| Dimmer / EIBDimmer | `position`, `min`, `max`, `step` | `on`, `off`, `{pos}` | `light` scaled to min/max (EIBDimmer is not in v17 [R]) | P1 |
| ColorPickerV2 | `color` (`hsv()` / `temp(b,K)`), `sequence`, `sequenceColorIdx` | `hsv()`, `temp()`, `setBrightness/`, `daylight()`, `setSequence/…` | `light` HS + color temp (TWMin/TWMax) | P1 |
| LightsceneRGB | `activeScene`, `color`, `red/green/blue` [O] | `{n}`, `on`, `off`, `{n}/learn`; **no colour-set command documented** | `light` + `select` | P3 |
| Jalousie | `position` (0 = up), `shadePosition`, `up`/`down`, `targetPosition[Lamelle]`, `autoAllowed`/`autoActive`, `safetyActive`, `locked`, `infoText`, `deviceState` | `FullUp`, `FullDown`, `up`/`UpOff`, `down`/`DownOff`, `stop`, `shade`, `auto`, `NoAuto`, `manualPosition/0-100`, `manualLamelle/`, `manualPosBlind/p/l` | `cover` + tilt; never expose end-position adjustment | P1 |
| Gate | `position` (1 = open), `active` −1/0/1, `preventOpen`/`preventClose` | `open`, `close`, `stop`, `forceOpen`, `forceClose`, `PartiallyOpen` (14.2), `getState` (16.2) | `cover` gate/garage | P1 |
| Window | `position` (1 = open), `direction`, `targetPosition`, `lockedReason`, `type` | `fullopen`, `fullclose`, `moveToPosition/0-100`, `slightlyOpen`, `stop` | `cover` window | P2 |
| WindowMonitor | `windowStates` (bitmask CSV: 1 closed, 2 tilted, 4 open, 8 locked, 16 unlocked), `numOpen/Closed/Tilted/Offline/Locked/Unlocked` | — | per-contact `binary_sensor`, counters | P2 |
| NfcCodeTouch | `historyDate`, `codeDate`, `deviceState`, `nfcLearnResult`, `keyPadAuthType`; observed `lastuser`/`lastcode`/`lasttag`/`lastid`/`events` [O] | `output/{n}` (423 = not permitted), `history`, `codes`, `code/*`, `nfc/startlearn`, `nfc/stoplearn` | `event` access; secured output `button`s; never codes or tags | P2 |
| IRoomControllerV2 | `tempActual`, `tempTarget`, `activeMode` 0–4, `operatingMode` −1…5, `comfortTemperature[Cool]`, `comfortTolerance`, `absentMin/MaxOffset`, `frost/heatProtectTemperature`, `overrideEntries`, `openWindow`, `capabilities`, `co2`, `humidityActual` (15.1), `fan`, `ventMode` (16.2), `co2Target` (16.3) | `override/{modeId}/[{until}]/[{temp}]`, `stopOverride`, `setComfortTemperature[Cool]/`, `setComfortTolerance/`, `setAbsentMin/MaxTemperature/`, `setManualTemperature/`, `setOperatingMode/`, `setComfortModeTemp/`, `increasetemperature/{amt}`, `decreasetemperature/{amt}`, `setFan/`, `setAirDir/` | `climate` + sensors | P1 |
| IRoomController (v1) | `tempActual/Target`, `mode` 0–6, `serviceMode`, `temperatures[]` | `mode/`, `service/`, `starttimer/`, `stoptimer`, `settemp/{id}/{v}` (argument syntax [I]) | `climate` | P3 |
| AcControl | `status`, `mode` 1–5, `fan` 1–6, `ventMode` 1–7, `temperature`, `targetTemperature`, `pauseUntil`, `silentMode`, `minTemp/maxTemp` | `on`, `off`, `setTarget/`, `setMode/`, `setFan/`, `setAirDir/`, `startpause/`, `cancelpause`, `setsilentmode/` | `climate` fan + swing | P2 |
| Ventilation | `speed`, `mode`, `activeMode`, `activeTimerProfile`, `ventReason`, `overwriteUntil`, `presence`, `humidityIndoor`, `airQualityIndoor`, temperatures, `controlInfo` | `setTimer/{interval}/{speed}/{modeId}/{profileIdx}`, `setTimer/0`, `setAbsence/PresenceMin/Max/`, `ackFilterChange` | `fan` percentage = timed override; presets = `timerProfiles` + Automatic | P2 |
| Meter | `actual`, `total`, `totalNeg`, `storage`, `totalDay/Week/Month/Year`, `totalNeg*`; details `type` uni/bi/storage, `actualFormat`, `totalFormat`, `totalFormatNeg`, `storageFormat`, `storageMax` | `reset` (never send from an agent) | power + `total_increasing` energy | P1 |
| EnergyFlowMonitor | `Ppwr`, `Gpwr`, `Spwr`, `Pre`, `Pri`, `CO2`, `actual0…N`; details `nodes` tree | `getNodeValue/{view}/{uuids}`, `get/{period}` | grid/production/storage sensors | P1 (new installs) |
| EnergyManager2 | `Gpwr`, `Spwr`, `Ppwr`, `Ssoc`, `MinSoc`, `MaxSpwr`, `loads` JSON | `setMinSoc/`, `setMaxSpwr/`, `{loadUuid}/activate\|deactivate\|automatic` | sensors, numbers, selects | P2 |
| Wallbox2 | Meter states + `connected`, `enabled`, `active`, `mode`, `limit`, `session` JSON, `limitedBy`; wire type name still to confirm | `allow/on\|off`, `setmode/{1-5,99}`, `manualLimit/{kW}` | switch, select, number, sensors | P2 |
| PowerUnit | `outputPower`, `CP1–CP7`, `fuse` bitmask, `supplyTimeRemaining`, `batteryStateOfCharge`, `deviceInfo` | — | sensors | P3 |
| Alarm | `armed`, `armedAt`, `level` 1–6, `nextLevel`, `nextLevelAt`, `disabledMove`, `startTime`, `events` [O]; Tracker sub-control | `on[/0\|1]`, `delayedon[/0\|1]`, `off`, `quit`, `dismv/{0\|1}` | `alarm_control_panel`, ack `button`, level `event` | P1 |
| SmokeAlarm | `level` (1 pre, 2 main), `alarmCause` bitmask, `testAlarm`, `timeServiceMode` | `mute`, `confirm`, `servicemode/{s}`, `startDrill` | binary sensors by cause, buttons | P2 |
| PresenceDetector | `active`, `activeSince`, `locked`, `infoText`, `time` | `time/{s}`, `presence/{s}`, `deactivate/{s}` (v17) | occupancy `binary_sensor` | P1 |
| Intercom / IntercomV2 | see [structure-file.md](structure-file.md) | `answer`, `mute/`, `playTts/{idx}` | `camera`, doorbell `event`, output `button`s | P2/P1 |
| Switch | `active`, `lockedOn` | `on`, `off` | `switch` | P1 |
| Pushbutton | `active`; details `type` 511 = scene, 71 = VI | `pulse`, `on`, `off` | `button`; type 511 → `scene` | P1 |
| TimedSwitch | `deactivationDelay`, `deactivationDelayTotal` | `on`, `off`, `pulse` | `switch` + remaining time | P2 |
| InfoOnlyAnalog / InfoOnlyDigital | `value` / `active`; details `format`, `text.on/off` | — | `sensor` / `binary_sensor` | P1 |
| Slider / UpDownAnalog / ValueSelector | `value` (+ `min`, `max`, `step`) | `{value}` | `number` | P2 |
| UpDownDigital | — | `UpOn`/`UpOff`/`PulseUp`, `DownOn`/`DownOff`/`PulseDown` | 2 `button`s | P3 |
| Radio | `activeOutput` | `{id}`, `reset`, `next`, `prev` | `select` | P2 |
| TextState / TextInput / InfoOnlyText | text | `{text}` (TextInput) | `sensor` / `text` | P2 |
| Tracker | `entries` (`|`-separated, `\x14` newlines) | — | `event` per new entry | P2 |
| Daytimer variants | `mode`, `modeList`, `value`, `override`, `entriesAndDefaultValue` (daytimer table) | `startOverride/{v}/{s}`, `stopOverride`, `set/{n}/{entries}`, `pulse` | sensor, read-only calendar | P2 |
| Central* | `details.controls` | `selectedcontrols/{ids}/{cmd}` | buttons or HA groups | P2 |

Types Config can create but never seen in a `LoxAPP3.json` [R]: `AudioGroup`,
`AudioPlayerGroup`, `CentralPresence`, `PresenceController`, `DaylightController`,
`AutomaticScene`, `AutoPilotRule`, `TaskScheduler`, `Trust`, `TrustM`,
`WallDisplayController`, `TouchDisplayController`, `FanController`, `Valve`, `Heatmixer2`.
Log unknown types once at DEBUG and expose nothing.

## Command shapes with open questions

- IRCv2 `override/{temp*2560+112}/{temp}`: the first segment is a packed custom-temperature
  modeId (low byte flags 0x10/0x20/0x40, next 16 bits temperature × 10) [D]; the second is
  documented as `{until}` (s since 2009), not a temperature, so any shape that puts a
  temperature in the `{until}` slot is suspect [I] — live check `LC-A.11-1` in
  `LIVE-CHECKS.md`, spec `docs/spec/controls/climate.md` §IRoomControllerV2 → Commands.
- Window `stop` is sent unconditionally; Gate `stop` on a moving gate is unverified [I].
- TextInput: only `/ ? # %` are percent-encoded; other signs in values are an open check [I].
- UpDownDigital: field reports send `UpOn`; `PulseUp` is the documented pulse [D]
  (verification-debt row 7).
