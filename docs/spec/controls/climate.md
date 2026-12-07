# Climate controls — behaviour spec

Families: `IRoomControllerV2`, `IRoomController` (v1), `AcControl`,
`ClimateController`, `ClimateControllerUS`. Ventilation has its own file
([ventilation.md](ventilation.md)). Shared rules: [README](README.md).
Anchors: v17 §Intelligent Room Controller v2 2992-3317, §Intelligent Room
Controller 3318-3438, §ACControl 6558-6744, §ClimateController 1794-1950,
§ClimateControllerUS 1951-2180.

## Number encodings shared by the family

1. **Temperature in a command path** — the shared temperature formatter:
   `21.5` → `21.5`, `22.0` → `22`, never `21.500000000000004`
   [S formatter + README number rule; float interpolation into a command
   string is a defect].
2. **Packed custom temperature** (IRCv2 schedule entry value, manual
   override target): an entry value as uint32 (it arrives as a float —
   cast first): low byte = mode/flags, **bit 0x10 marks a custom
   temperature**, bit 0x20 = heating allowed, bit 0x40 = cooling allowed
   (both = heat+cool); the next 16 bits are the target temperature × 10
   as **int16** — so 2560 per kelvin and negative targets (a Fahrenheit
   project below zero) round-trip [D §IRC Daytimer v2 "Manual Temperature
   Range in Schedule" 2383-2421, whose worked example — 22.5 °C heating
   only = **57648** — is the vector anchor]. Pack and unpack each live in
   one named helper [D].
3. **Timestamp in a command** (`{until}` slots) — raw **seconds since
   2009** [D]; conversion lives in the protocol time base helper, never in
   a command builder [S].

**Temperature unit** is decided in one place for the whole library: a
whole whitespace-separated unit token in the control's `format` decides
(`%.1f°F` is Fahrenheit; `%.1f°C Fußboden` is Celsius), and `%.1f°`,
`%.1f`, an empty or missing format fall back to `msInfo.tempUnit`
(0 = °C, 1 = °F) [D §msInfo tempUnit + D format semantics; a substring
test for the letter F mis-reads every label containing one — the whole-
token rule replaces it [X]].

## `activeMode` decoding (IRCv2)

`states.activeMode` is decoded from its flag bits, not from a size
threshold. In order:

1. **`raw & 0x10` set → packed custom temperature** (number-encoding
   rule 2) — the document's own test: "If the 5th bit is set, the
   value contains a custom temperature" [D §IRC Daytimer v2 2398; the
   document counts bits from 1, so the "5th bit" is the 0x10 mask].
2. Otherwise the whole value is looked up in the timer-mode table —
   0 Economy, 1 Comfort, 2 Building protection, 3 Manual, 4 Off —
   [D §IRCv2 States 3055-3063].
3. Anything else (5…15, or any value ≥ 16 without the 0x10 flag)
   decodes to *unknown*, never a guessed label [S]; the labels some
   tooling invented around 14/112 are not codes and stay out of the
   vocabulary [X + S].

An older "at or above 112" split contradicted rule 1 — 16 (0x10),
48 (0x30) and 80 (0x50) are custom temperatures of 0 °C with
none/heating/cooling permission and read as *unknown* under a size
split — and is deleted; `ctl-cl-008` and `ctl-cl-029…031` pin the
flag decoding [D 2398 + S]. Whether firmware 17 packs `activeMode` at
all stays open — **LC-A.11-1** keeps that half.

## IRoomControllerV2

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| active mode | `activeMode` | §`activeMode` decoding | [D + I] |
| operating / current mode | `operatingMode`, `currentMode` | −1 Off, 0 Auto heat+cool, 1 Auto heat only, 2 Auto cool only, 3 Manual heat+cool, 4 Manual heat, 5 Manual cool | [D §IRCv2 3064-3078, 3188-3192] |
| override reason | `overrideReason`, and `overrideEntries[].reason` | codes 0-20 per the v17 table (0 none, 1 presence→comfort, 2 window→Eco+, 3 comfort override, 4 Eco override, 5 Eco+ override, 6 prepare heat, 7 prepare cool, 8 overridden by source, 9 cooling forbidden, 10 heating forbidden, 11 manual, 12 no cooling, 13 no heating, 14 low request, 15 pause timer, 16 different mode, 17 load shedding, 18 locked, 19 device offline, 20 different from central); any other code → `"unknown"` — a newer firmware never fabricates a key | [D §IRCv2 3086-3106] |
| override entries | `overrideEntries` | JSON list: `start`/`end` seconds since 2009, **`end` 0 while still active**, `level`, `severity`, `source` (a display name — personal text), `isTimer`; tolerant decode | [D §IRCv2 3079-3126 + O shape] |
| temperatures | `tempActual`, `tempTarget`, `comfortTemperature`, `comfortTemperatureCool` (12.1+), `comfortTolerance` (15.1+), `absentMinOffset`, `absentMaxOffset`, `frostProtectTemperature`, `heatProtectTemperature`, `comfortTemperatureOffset` | plain numbers on the project unit | [D §IRCv2 3135-3162] |
| prepare state | `prepareState` | −1 cooling down, 0 none, 1 heating up | [D §IRCv2 3127-3131] |
| open window | `openWindow` | digital | [D §IRCv2 3163-3170] |
| capabilities | `capabilities` (runtime) and `details.possibleCapabilities` | the document names the members "1 Bit = Active Heat possible … 6 Bit = Passive Cooling" — a 1-based list with no bit 0 [D §IRCv2 3029-3036 (details), 3193-3200 (state)] — so the masks take the README §Bit bases default `1 << (N − 1)`: heat `0x01`, cooling `0x02`, shading `0x04`, ventilation `0x08`, passive cooling `0x20`; the 0-based alternative (`1 << N`) is the same one-line flip as the PowerUnit/LoadManager masks, one decode site per mask [I — **LC-A.12-2**, shared entry; `ctl-cl-032`]; "range capable" = heat **and** cooling bits | [D names + I base] |
| single comfort temp | `details.SingleComfortTemperature` (15.1+); both spellings seen | true = one comfort temperature instead of heat/cool pair | [D §IRCv2 3040-3043 + O spelling] |
| timers | `details.timerModes` | `[{name, id}]`, id is what `activeMode` reports; manual mode 3 exists but is not listed | [D §IRCv2 2999-3005] |
| ventilation side | `fan`, `ventMode` (16.2+), `co2`, `co2Target` (16.3+), `humidityActual` (15.1+), `shadingHeatTemp`/`shadingCoolTemp` | numbers/enums pass through; modes are ids of the linked unit's own lists | [D §IRCv2 3201-3224] |

**Mode presentation** (`OperatingMode.climate_mode`): every automatic code
reads as the neutral `auto` — 0 Auto heat+cool, **1 Auto heat only and
2 Auto cool only** all present as `auto`; 3 Manual heat+cool → `heat_cool`,
4 Manual heat → `heat`, 5 Manual cool → `cool`, −1 → `off`. Codes 1 and 2
are the schedule running with one side forbidden ("Automatic, only heating
allowed" [D §IRCv2 3064-3072]); whether the room is heating right now is the
*action* (`currentMode`, `prepareState`), not the mode. A consumer that
writes `setOperatingMode/1` reads `auto` back — what is written is what is
read [S — owner ruling 2026-11-11; `ctl-cl-034`].

### Commands

| Action segment | Domain | Source |
|---|---|---|
| `override/{modeId}/[{until}]/[{temp}]` | modeId = a timer-mode id or a packed custom temperature; `until` = seconds since 2009; `temp` only for a manual target. A temperature without an end time fills `{until}` with **`-1`** — the document offers no "no end" value here, and dropping the slot would slide the temperature into `{until}`; the sibling `startmodetimer` uses −1 for "always on" [D §ClimateControllerUS 2031-2036] [I — **LC-A.11-1**] | [D §IRCv2 3226-3234 + I] |
| `stopOverride` | stop the running override timer | [D §IRCv2 3235-3236] |
| `setComfortTemperature/{t}`, `setComfortTemperatureCool/{t}` | absolute comfort temperatures (single-value mode: absolute comfort, 15.1+) | [D §IRCv2 3237-3245] |
| `setComfortTolerance/{x}` | **continuous scale** (README §Arguments out of range): clamped client-side to 0.5 … 3.0 — the document's own "Min = 0.5, max = 3.0" [D §IRCv2 3252-3258]; `ctl-cl-033` pins 0.1 → `setComfortTolerance/0.5` and 5 → `setComfortTolerance/3`; the state read stays validate-don't-coerce (§Truthiness) |
| `setAbsentMinTemperature/{off}`, `setAbsentMaxTemperature/{off}` | **offsets**, not temperatures (single-value mode: allowed Eco deviation ±, 15.1+) | [D §IRCv2 3258-3271] |
| `setManualTemperature/{t}` | manual target | [D §IRCv2 3272-3274] |
| `setOperatingMode/{n}` | −1 … 5 validated against the state table before sending | [D §IRCv2 3275-3277] |
| `setComfortModeTemp/{t}` | temporary comfort change, resets at the next scheduled comfort end; the value is the **absolute** target the document's recipe computes (`comfort + offset ± step`) — sending an offset here asks for 0.5 °C instead of 22 °C [D §IRCv2 3278-3287 + X another client's bug report] |
| `increasetemperature/{amt}` / `decreasetemperature/{amt}` | step the target; the document defaults the amount to 0.5 — builders always pass it explicitly; a **zero delta builds *no command***: it is refused with the typed argument error, because an empty action is itself sendable and cannot double as the no-command marker — README §Arguments out of range [D §IRCv2 3304-3310 + S; `ctl-cl-016`] |
| `setCoolingBoundary/{t}`, `setHeatingBoundary/{t}` | as named | [D §IRCv2 3292-3295] |
| `setshadingtemperaturecool/{t}`, `setshadingtemperatureheat/{t}` (12.1+) | as named | [D §IRCv2 3246-3251] |
| `activatePresenceSchedule` | 12.0+ | [D §IRCv2 3296-3297] |
| `setFan/{id}`, `setAirDir/{id}` (16.2+) | ids from the linked AC unit's own lists (see AcControl) | [D §IRCv2 3298-3303] |
| `setecoplusmintemperature/{t}`, `setecoplusmaxtemperature/{t}` | **not in the v17 command list** — present in the Config 17.2.8.28 command table; absolute Eco+ limits [R Config command table; **LC-A.11-7** decides whether a writer exists at all] |

**Range classes (README §Arguments out of range):** temperatures
(absolute targets, comfort values, boundaries, offsets) are
**continuous scales** — clamped to their documented domains, the
comfort-tolerance domain 0.5–3.0 among them (`setComfortTolerance/{x}`,
above; `ctl-cl-033`); mode numbers, override-reason
codes and timer-mode ids are **enumerations** — an id no table admits
refuses with `argument_out_of_range` (`ctl-cl-019`) [D tables + S].
The **durations** — `setTimer/{interval}`, `starttimer/{seconds}`,
`startpause/{seconds}` and `setoverride/{duration}` — are whole seconds:
a fraction refuses, a documented floor still clamps (README §Arguments out
of range, the duration rule). The **absolute-time slots** —
`override/…/{until}`, `startmodetimer/{until}`, `startVentilationTimer/{until}`
and `startEmergencyTimer/{until}` — are whole 2009-epoch seconds kept
exactly, with `0` (stop) and `-1` (always / open) the only accepted
non-positive values [D §ClimateControllerUS 2015-2043; I — LC-A.11-1]. A
caller target is validated before the plan picks a row, so an Economy
offset is never computed from a value that is not a number.

### The set-temperature plan

One target request → the minimal command list. Rules, in order:

| Situation | Commands | Source |
|---|---|---|
| the active value is a packed custom temperature | `override/{packed}/{until or -1}/{temp}` | [D + I LC-A.11-1] |
| Manual active mode, a manual operating mode, or single-comfort hardware | `setManualTemperature/{t}` | [D] |
| range-capable automatic mode, Comfort window | `setComfortTemperature/{low}` + `setComfortTemperatureCool/{high}` | [D] |
| same, Economy window | `setAbsentMinTemperature/{comfort_heat − low}`, `setAbsentMaxTemperature/{high − comfort_cool}` — offsets, floored at a 0.5 step | [D §IRCv2 3258-3271 offsets + P floor — the floor is this library's own choice: the document's 0.5 step belongs to other commands, not to these offsets] |
| same, Building-protection window | `setecoplusmintemperature` / `setecoplusmaxtemperature` | [R + LC-A.11-7] |
| anything else with one number | `setComfortModeTemp/{absolute}` | [D] |

A command whose value already equals the reported state is **dropped**:
`Code 200` is not proof, so a redundant write adds noise without adding
evidence [O + S].

"Back to the schedule" preset: while an override is running send
`stopOverride`, else `setOperatingMode/0`. What `stopOverride` does for
non-timer reasons (1 presence, 2 window, 17 load shedding) is unknown,
and `setOperatingMode/0` also lifts a heat-only/cool-only restriction — a
deliberate trade-off until hardware answers [I — **LC-A.11-5**].

`override_reason(code)` owns the slug wording; the code table itself is
[D], the English slugs are ours (translation keys) [I — LC-A.11-3 is a
wording review, not a protocol question].

## IRoomController (v1)

The Miniserver already converts temperatures to the project unit [D
§IRC v1 Info 3321-3323]. States: `mode` (0 Automatic, 1 Auto-heating,
2 Auto-cooling, 3 Automatic heating, 4 Automatic cooling, 5 manual
heating, 6 manual cooling), `serviceMode` (0 off, 1 both off, 2 heating
on, 3 cooling on, 4 both on), `currHeatTempIx`, `currCoolTempIx`,
`tempActual`, `tempTarget`, `error`, `override`/`overrideTotal` (timer
seconds), `openWindow`, `manualMode` (0-4), `temperatures` (a **list**
state — its uuid is read from the raw states map, not a single-value
role), `stop` (9.0+) [D §IRC v1 3360-3420]. Details: `restrictedToMode`
(0 both, 1 cooling only, 2 heating only), custom heating/cooling period
boundaries, `temperatures` id table (0 Economy, 1 Comfort heating,
2 Comfort cooling, 3 Empty house, 4 Heat protection, 5 Increased heat,
6 Party, 7 Manual, each `isAbsolute`) [D §IRC v1 3340-3359].

Mode mapping rules: service mode 1 ("heating and cooling off") **wins
over any mode value**; the 0-6 table maps to the neutral mode vocabulary
— **every automatic state 0, 1 and 2 reads `auto`** (1 "Automatic
(currently heating)" and 2 "Automatic (currently cooling)" are the
automatic mode carrying an activity, which is the action, not the mode),
3 and 5 read `heat`, 4 and 6 read `cool` [D §IRC v1 3360-3420 table + S —
owner ruling 2026-11-11; `ctl-cl-035`]; unknown codes read as off [D tables
+ S never-guess]; offered modes are
filtered by `restrictedToMode`, and modes 1/2 are never selectable ("not
manually selectable … use 3 & 4") [D §IRC v1 3423-3425]. Temperature id
selection: modes 2/4/6 (the cooling modes) use `currCoolTempIx`, others
`currHeatTempIx` [D §IRC v1 temperature ids 3340-3359].

Commands — the document names the words and the value tables but not the
argument syntax; the slash forms are [I — **LC-A.11-4**]: `mode/{0-6}`,
`service/{0-4}`, `starttimer/{temperature_id}/{seconds}`, `stoptimer`,
`settemp/{temperature_id}/{temp}` (`settemp/{0..7}/` appears literally in
the Config command table [R], the strongest backing without hardware). A
reply of `Code 200` with `"0"` and no state movement means one of these
forms is wrong, not that it worked [O].

## AcControl

States: `status` (power), `mode` (active mode 1-5), `fan` (1-6),
`ventMode` (airflow 1-7), `defaultFan` (15.1+), the configured-name
arrays `operatingmodes`/`fanspeeds`/`airflows` (either uuids or inline
JSON text — accept both shapes [O shape]), `pauseUntil` (0 none, −1
constant, else UTC unix seconds), `pauseReason` (bitmask 0x01-0x80:
timer, window, load shedding, silent, prohibited heat/cool, central
diff-mode, IRC diff-mode; V15.x), `pauseTime`, `temperature`,
`targetTemperature`, `silentMode` (15.1+), `Override` (JSON or 0),
`settings`, `minTemp`/`maxTemp` (15.3+) [D §ACControl 6604-6687].
Details: `type`, `modes`, `airflow`, `fanspeed`, `connectedInputs`,
`connectedParameters`, `externalControlled` + `UuidExternal` +
`UuidClimate` (15.1+) [D §ACControl 6563-6602].

The five mode numbers 1-5 are documented as a range and **never named**
[D §ACControl 6608-6609]; the reading 1 auto, 2 heat, 3 cool, 4 dry,
5 fan is another client's [X] and is the only available mapping — it
lives in exactly two tables (action, climate-mode) [I — **LC-A.11-2**;
the integration must not present those names as Loxone's]. Off is
idle/off whatever the mode number says [S].

Commands: `toggle`, `on`, `off`, `setTarget/{temp}`, `setMode/{n}`,
`setFan/{id}`, `setAirDir/{id}` (ids from the block's own configured
lists — not the 1-5 mode table), `startpause/{seconds}`, `cancelpause`,
`setoverride/{duration}/{mode}/{fanspeed}/{airflow}/{targettemp}` —
0 in any non-duration slot keeps the current setting, and a duration ≤ 0
builds the documented stop form `setoverride/0` (V15.1+) [D §ACControl
6686-6720]. `setmodename`, `setdefault*`, `setsilentmode`, `GetSettings`
exist [D §ACControl 6701-6744] and are out of modelled scope [S].

## ClimateController and ClimateControllerUS

Central HVAC source blocks: `typed_details` carries the capability and
connected-parameter masks [D §ClimateController 1799-1827,
§ClimateControllerUS 1956-2007]. The two automatic-mode tables **differ
on purpose and never share a lookup**: `autoMode/{-1,0,1,2}` counts from
−1 (−1 Off, 0 heat+cool, 1 heating, 2 cooling) [D §ClimateController
1836-1842], `setMode/{0,1,2,3}` counts from 0 (0 Off, 1 heat+cool,
2 heating, 3 cooling) [D §ClimateControllerUS 2018-2025]; each is
validated against its own table before sending — a wrong command still
answers `Code 200` [O + S].

ClimateController commands: `resetMaintenance`, `setServiceMode/{active}`
(active per the `serviceMode` table 0-4), `ventilation/{0,1}`,
`setHeatingBoundary/{t}`, `setCoolingBoundary/{t}` [D §ClimateController
1828-1847]. ClimateControllerUS adds: `startmodetimer/{mode}/{until}/{modeend}`
(`until` seconds since 2009; **0 stops the timer, −1 runs endlessly**;
`modeend` runs after) [D §ClimateControllerUS 2026-2033],
`startVentilationTimer/{until}` and `startEmergencyTimer/{until}`
(same 0-stop / −1-always convention) [D §ClimateControllerUS 2015-2017,
2040-2043], `useEmergency/{0,1}`, `setMinimumTempCooling/{t}`,
`setMaximumTempHeating/{t}`, `setServiceMode/{active}` (15.1+) [D
§ClimateControllerUS 2037-2054].

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — climate:** `activeMode` 0 is Economy (a
  falsy *mode*), −1 Off is a truthy negative; `operatingMode` −1;
  `activeTimerProfile`-style sentinels in ventilation (see its file);
  `tempActual` 0.0 °C is a real reading; `pauseUntil` 0 vs −1 (none vs
  constant) are both facts; `Override` value 0 = "no override" by
  documentation [D §ACControl 6675-6677]; `comfortTemperatureOffset` 0
  is "no temporary shift"; an empty `overrideEntries` array means
  "no override", missing means unknown; `comfortTolerance` 0 is invalid — the
  **state read** validates and reports no information rather than
  coercing; the **command path** clamps to 0.5–3.0 (§Commands,
  `ctl-cl-033`) [D §IRCv2 3252-3258 + S].
* **Automatic modes read `auto` (owner ruling 2026-11-11):** IRCv2 codes
  0/1/2 and v1 modes 0/1/2 all present as `auto`; heating or cooling right
  now is the action. The table rows are [D], the presentation is [S]
  (§IRoomControllerV2 *Mode presentation*, §IRoomController (v1);
  `ctl-cl-034`, `ctl-cl-035`).
* **Explicit zero (N7 family):** a requested target of 0 (°C project
  freezing guard) is sent as `0` by the temperature formatter; no plan
  branch replaces "falsy" targets with defaults.
* **§5.3 pins:** operating-mode/reason/service tables, the packed-value
  bit layout (with the document's 57648 example as the vector), the AC
  mode-number caveat, and the activeMode flag decode (0x10 custom, no
  size threshold) are capability data — generate or pin; every [I] here
  names its one-line flip helper.
* **Frozen public names:** `IRoomControllerV2`, `IRoomController`,
  `AcControl`, `ClimateController`, `ClimateControllerUS`,
  `ClimateMode`, `ClimateAction`, `OperatingMode`, `ActiveMode`,
  `CapabilityBits`, `AcControlMode`, helpers `format_temperature`,
  `packed_custom_temperature`, `unpack_custom_temperature`,
  `active_state_from_raw`, `override_command`, `override_reason`,
  `parse_override_entries`, `set_temperature_plan`,
  `schedule_preset_commands`, `ac_action`, `ac_climate_mode`,
  `temperature_unit`, constant `OVERRIDE_UNTIL_OPEN`.
* **Open flips:** LC-A.11-1 (override form + does firmware pack
  `activeMode` at all), LC-A.11-2 (AC
  mode numbering, fan/airflow ids), LC-A.11-3 (slug wording), LC-A.11-4
  (v1 argument syntax), LC-A.11-5 (schedule-preset branch), LC-A.11-7
  (Eco+ writers), LC-R.2c-2 (decimal separator).
