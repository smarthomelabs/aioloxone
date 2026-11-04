# Energy controls — behaviour spec

Families: `Meter`, `EnergyManager`, `EnergyManager2`, `PowerUnit`,
`Wallbox2` (alias `Wallbox`), `WallboxManager`, `EnergyFlowMonitor`,
`SpotPriceOptimizer`, `PVProductionForecast`, `LoadManager`. Shared
rules: [README](README.md). Anchors: v17 §Meter 4356-4431,
§EnergyManager 2467-2507, §EnergyManager2 2508-2605, §PowerUnit
6250-6307, §Wallbox2 6308-6449, §WallboxManager 6450-6517,
§EnergyFlowMonitor 2606-2745, §SpotPriceOptimizer 5330-5420,
§PVProductionForecast 4778-4850, §LoadManager 4274-4355.

**Read models only:** no write from this module is modelled — Meter
`reset`, EnergyManager `trigger`/`turnOn`/`turnOff`/`setMinSoc`/
`setMaxSpwr`/load activation, and every Wallbox write are post-1.0
[WP-R §5.6]. The two EnergyFlowMonitor *read* commands are modelled
because they answer state, not actions [D].

## Meter

`details.type` (13.01+) classifies: `unidirectional` — the documented
default when the key is missing or empty — `bidirectional`, `storage`,
and a fourth documented value the structure file uses to label *old meter
objects* [D §Meter 4366-4381]. (That fourth literal is a word this
repository's provenance gate forbids under `docs/spec/`; read it at the
cited line — this is protocol data, not project vocabulary [S].) Any
other string — free-form values seen on real old meters, e.g.
`Module Meter` [I — **LC-G.14-2**, the meter-type census; no capture in
this repository records them] — classifies like that fourth value: an old
meter [D absence + I].

`meter_registers(meter)` yields one register per **advertised** state, in
the structure file's state order — `actual`, `total`, `totalNeg`,
`storage`, `totalDay/Week/Month/Year`, `totalNeg{Day,Week,Month,Year}`
[D §Meter 4398-4430] — each with:

* **role**: `actual` → power; `total` and the period totals → energy
  total; every `totalNeg*` → energy export; `storage` → storage percent
  [D state meanings 4398-4430 + S neutral roles];
* **format**: the block's documented format with its fallback chain —
  `totalNeg*` use `totalFormatNeg` falling back to `totalFormat`, then
  the bare default `"%.1f"`; other totals use `totalFormat`; `actual`
  uses `actualFormat`; storage uses `storageFormat` [D §Meter 4360-4387];
* **unit**: the printf format's unit token, via the shared format parser
  of the structure layer [D format semantics].

Storage meters: `storage_percent(raw, storage_max)` = raw ÷
`details.storageMax`, which the document states "equals 100 % filled
storage" [D §Meter 4383-4385]; **unclamped** (over-full values may
appear), `None` when either side is missing; whether the app renders the
same number is unverified [I — **LC-A.12-1**].

`Meter` never yields registers for the other energy blocks — the register
loop finds nothing on EnergyManager, EnergyManager2, PowerUnit or Wallbox
(regression-tested empties) [S; real-structure coverage is part of
**LC-G.14-2**].

## EnergyManager (v1) / EnergyManager2

`EnergyManager` details `loads` = `[{id, name, minOnTime}]` (`minOnTime`
seconds; 0 = no trigger) [D §EM 2471-2475]. Its `loads` state is a JSON
text event `[{id, isActive, isPreparing, activeUntil,
isWaitingforActivation, isPermanentOn}]` with **`activeUntil` in seconds
since 2009, 0 meaning "active without end"** [D §EM 2481-2496; `ctl-en-012`].

`EnergyManager2` details: `MinSocLocked`, `MaxSpwrLocked`, `HasSsoc`,
`HasSpwr` (booleans telling when a parameter must not be offered for
writing) [D §EM2 2512-2526]; states `Gpwr`/`Spwr`/`Ppwr` (kW), `Ssoc`/
`MinSoc` (%), `MaxSpwr` (kW) [D §EM2 2528-2544]; its `loads` text event
carries `prio`, `id`, `name`, `uuid`, `icon`, `pwr` (actual used power —
equals the provided power when the manager cannot know more), `ppwr`
(provided power, 15.1+), `hasActual` (15.1+), `active`,
`activatedManually`, `deactivatedManually`, `minimumActiveUntil` (UTC
seconds since 2009), `activeDueToDailyRuntime` [D §EM2 2545-2572].
Malformed payloads decode to the empty list — a corrupt stream never
crashes a consumer [S].

## PowerUnit

Details: `Outputs` — names per output/fuse, **output numbers start at 1**
(the example array carries a name `"East (1)"` at index 0 and empty
strings for unused outputs) [D §PowerUnit 6260-6265]; `supplyMode`
(0 supply+backup, 1 supply only); `meterRefs` (id 0 = total meter, ids
1-7 = CP1-CP7 meters) [D §PowerUnit 6266-6272]. States: `outputPower` and
`CP1`-`CP7` (kW), `fuse` bitmask ("Bit 1: Fuse for Output 1…") [D
§PowerUnit 6274-6279], `supplyTimeRemaining` — **Unix timestamp of the
end of backup supply, 0 = unknown / not applicable** [D §PowerUnit
6282-6284], `batteryStateOfCharge` 0-100 %, `deviceInfo` bitmask
("Bit 1: Backup-Mode active" … "Bit 10: Device is overheating") [D
§PowerUnit 6285-6296].

Bit-base rule: the document says "Bit n" everywhere and counts from 1
("Bit 1: Fuse for Output 1", "Bit 1: Backup-Mode active") with no bit 0,
so the masks take the README §Bit bases default `1 << (n − 1)` in
`device_info_flags`, `fuse_outputs` and the LoadManager masks (below):
Bit 1 = `0x01` = output 1 / backup-mode active. The `1 << n` reading is
the one flip, one decode site per mask, answered by **LC-A.12-2**;
`ctl-en-010` pins the default reading.

## Wallbox2 / WallboxManager

Registered under the documented name `Wallbox2` [D §Wallbox2 6308] and
the alias `Wallbox`, because real structure files have carried the short
spelling; which spelling current firmware writes is open [D vs O —
**LC-A.12-3**; an unregistered name degrades the control silently, so
both names stay until one is observed dead]. Meter-like registers are
exactly `actual` + `total` ("see Meter") [D §Wallbox2 6340-6342].
Details: `min`/`max` allowed charging power; `modes` `[{id, name, value,
setByLogic, price}]` (id = connector id, 14.5+); `connectedInputs`
(bitmask: 0 allow-charging Ec, 1 vehicle-connected Vc, 2 power,
3 meter reading, 4 charge-active info); `manager` uuid (14.5+); `ocpp`
(15.1+) [D §Wallbox2 6312-6338]. States: `connected`, `enabled`,
`active`, `loadshed`, `phaseSwitching`, `mode` (limitation mode; manual
mode = id **99**, limit editable, name not), `limit` (kW), `modeUnplug`,
`session` (JSON), `priority`, `pricePerHour`, `pricePerkWh`,
`limitedBy` [D §Wallbox2 6343-6402].

`parse_wallbox_session(payload)`: `{connect, disconnect, start, energy,
power, user, price}` — timestamps are Unix seconds; **`price` −1337
(15.1+) is the documented "no price identifier" sentinel → `price=None`**
(also applied to `pricePerHour`/`pricePerkWh`); optional `extAuthority`
(15.2+) [D §Wallbox2 6372-6390 + revision history 6799-6801].

`WallboxManager` (`details.nodes`) is a typed node tree (nodes are
wallboxes or strands; groups carry fuse budgets) [D §WallboxManager
6450-6517]. Wallbox writes (`allow/…`, `setmode/…`, `manualLimit/…`) are
post-1.0 [S].

## EnergyFlowMonitor

`details.nodes` becomes an `EnergyFlowNode` tree: node properties `uuid`
(the id used in `getNodeValue`), `nodeType` Grid/Storage/Production/Load/
Wallbox/Group with **sign conventions** — Grid: `actual` < 0 exporting
(total accumulated on `totalNeg`), > 0 consuming (`total`); Storage: < 0
charging, > 0 discharging; Production: > 0 producing, **< 0 not producing
but consuming** (the document's own example: panels warming up to melt
snow); Load: > 0 consuming, **< 0 not consuming but providing** (a
battery or solar behind the meter); **Wallbox reads exactly like Load**
— "same as consumption" [D §EFM 2643-2668; `ctl-en-011`]; `title`, `icon`, optional
`actualEfmState` (root-level nodes only — children must not be read
through the parent's state), `ctrlUuid` (missing ⇒ the node's statistics
come from elsewhere), child `nodes`, `rest`/`restName`/`restIcon` [D
§EFM 2669-2694]. `node(uuid)` searches depth-first [S]. Display formats
`actualFormat`, `totalFormat` (serves both total and totalNeg),
`storageFormat` [D §EFM 2613-2622].

Read commands:
`getNodeValue/{view}/{uuid;uuid;…}` — node uuids joined with `;` [D
§EFM 2714-2729] — and `get/{view}` [D §EFM 2737-2744];
`view ∈ actual, day, week, month, year, lifetime` [D §EFM 2730-2736] is
an **enumeration** (README §Arguments out of range): any other view word
refuses with `argument_out_of_range` and never reaches the wire
(`ctl-en-008`) [D set + S].

## SpotPriceOptimizer

`details.format` (unit format e.g. `"%.3f€/kWh"`), `demandByLogic`,
`periodByLogic`, `minRuntimeByLogic`, `hasAutomation` [D §Spot
5334-5344]; states `active`, `current`, `demand`, `period`, `minRuntime`,
`manualMax`, `forecastsTimestamp`, `cycleFrom`/`cycleUntil` (**seconds
since 2009 UTC**, hour-rounded) [D §Spot 5345-5378]. `getForecasts`
replies a JSON array `{u, v, s, e, planned?}` with **`s`/`e` Unix UTC
seconds** [D §Spot 5379-5391]. Starting and cancelling cycles are
writes — post-1.0 [S].

## PVProductionForecast

State names follow the *Structure File* exactly. The names
`periodValue` and `dayAfter` appear in **no** structure-file version (v16
carries no PVProductionForecast section at all) and must not return [D
absence: v17 §PVProductionForecast 4778-4850, v16 §table of contents].

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| period length | `inputperiod` | the configured period, **hours** | [D §PV 4801-4802] |
| period production | `period` | predicted production over that period, **kWh** — `period` is the kWh state, not the hours state | [D §PV 4803-4804] |
| day predictions | `today`, `tomorrow`, `after` | predicted kWh for today, tomorrow, and **the day after tomorrow** — the key is `after` | [D §PV 4805-4810] |
| ready | `ready` | false when the block is locked by the off input or in error (fetching, weather subscription expired); a real `false` is a fact, §5.1 | [D §PV 4811-4813] |
| stamps | `timestamp`, `cycleFrom`, `cycleUntil` | **seconds since 2009**: the predictions' moment; start and end of the current prediction hour | [D §PV 4814-4819 + README §Timestamp bases] |
| errors | `errorInfo` | kept as the raw bitmask — the document sketches it as "xy where x = WeatherServiceError and y = InternetError" but states no bit weights, so no per-flag decode is modelled [D §PV 4820-4822 + S] |
| details | `periodByLogic`, `hasPeriodAutomation`, `hasTodayAutomation`, `hasTomorrowAutomation`, `hasReadyAutomation`, `maxPower` (kWp) | flags and the theoretical maximum; pass-through | [D §PV 4783-4799] |

`getForecasts` (a read command) answers a JSON **object**, not a bare
array — `{"today": [{"t": …, "v": …}, …], "tomorrow": […], "after":
[…]}` with 24 hourly entries per day, **`t` Unix seconds, `v` kWh** [D
§PV 4823-4850, the document's own reply example]. The document
contradicts itself here: the prose introducing the reply says "Current
predictions as JSON **array**" (§PV 4825) while the example printed
directly beneath it is that day-keyed **object**; the example is the
stricter, parseable statement, so this spec follows the example [D +
noted defect]. A reply that is not
that shape decodes to *no forecast* — no information, never a partial
guess; unknown day keys are ignored, a known day key with a non-list
value degrades to that day's empty list [S; `ctl-en-009`].

## LoadManager

Details `loads`: `[{id, name, power, hasStatus}]` — **idx 0 is the first
load that will be locked** [D §LM 4276-4291]. States: `mode` (0 overload,
1 peak, 2 peak-overload, 15.3+), `currentPower`, `peakOverloadPower`,
`maxTp`, `maxPower`, `availablePower`, `maxPowerExceeded`, and the
bitmasks `lockedLoads` / `statusLoads` — "1 → locked, First Bit → First
Load"; status of a load is meaningful only when its `hasStatus` is true
[D §LM 4292-4322]. `load_manager_mask` decodes list index *i* to mask
`1 << i` under the README §Bit bases default — "First Bit → First Load"
counts from 1, so Bit 1 = `0x01` = list index 0, matching "idx 0 is the
first load that will be locked"; the `1 << N` alternative is the one
flip [I — **LC-A.12-2**, shared entry; `ctl-en-010`].

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — energy:** `actual` 0.0 is "no power flows"
  (a fact); `total` 0 is a legitimate register; `storage_percent` 0 =
  empty storage, while a *missing* side is `None`; `Ssoc` 0;
  `activeUntil` 0 means **active without end** — a falsy timestamp read
  as "expired" inverts the load view [D §EM 2489-2490]; `minOnTime` 0 =
  no trigger [D §EM 2474]; `supplyTimeRemaining` 0 = unknown by
  documentation — here zero *is* the unknown sentinel, the one place
  falsiness is meaningful and it is stated as a table, not a truthiness
  test [D §PowerUnit 6282-6284]; price sentinel −1337 → no price, not
  negative income [D]; `maxPowerExceeded` 0 is a streamed fact; period
  totals absent on old meters → registers missing, not zero [D optional
  brackets]; PV `ready` false is a stated fact (locked or in error) while
  a missing state is unknown, and PV `period`/`today` 0 kWh are real
  predictions on a windless grey day [D §PV 4803-4813].
* **§5.3 pins:** state→role/format/unit maps, the sign conventions, the
  view set, the −1337 sentinel, and the register-empty regressions for
  the non-Meter blocks are capability tables — single source + doc test;
  the "Meter loop finds nothing on EnergyManager/2, PowerUnit, Wallbox"
  fact stays regression-tested [S].
* **Frozen public names:** `Meter`, `MeterRegister`, `MeterType`,
  `EnergyRole`, `EnergyManager`, `EnergyManager2`, `ManagedLoad2`,
  `PowerUnit`, `PowerUnitFlag`, `Wallbox2`, `Wallbox`, `WallboxManager`,
  `WallboxManagerNode`, `WallboxSession`, `EnergyFlowMonitor`,
  `EnergyFlowNode`, `EnergyFlowNodeType`, `SpotPriceOptimizer`,
  `SpotForecast`, `PVProductionForecast`, `PvForecastHour`,
  `LoadManager`, helpers `meter_registers`, `meter_format`,
  `storage_percent`, `device_info_flags`, `fuse_outputs`,
  `supply_time_remaining`, `parse_wallbox_session`,
  `parse_energy_manager_loads`, `parse_energy_manager2_loads`,
  `parse_energy_flow_nodes`, `node_value_command`, `totals_command`,
  `parse_spot_forecasts`, `parse_pv_forecasts`, `load_manager_mask`.
* **Open flips:** LC-A.12-1 (storageMax rendering), LC-A.12-2 (bit base,
  three sites), LC-A.12-3 (registered spelling), LC-R.2c-2.
