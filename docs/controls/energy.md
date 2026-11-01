# Energy controls (`aioloxone.controls.energy`)

Built by work package A.12. Source of truth: Loxone *Structure File* v17
[D], the fork's live-verified port [X] where noted, and the local research
note R4 §1 (fiction list) and §2.9. Every claim carries its evidence tag;
open hardware questions are `LC-A.12-<n>` in `LIVE-CHECKS.md`.

Read models only: no write command from this module is ported (Meter
`reset`, `setMinSoc`, every Wallbox write are post-1.0). The two Energy
Flow Monitor *read* commands are ported because they answer state, not
actions.

## Meter

`Meter` classifies its `details.type` through `MeterType`
(`unidirectional` / `bidirectional` / `storage`, missing or empty →
unidirectional [D], free-form old strings like `Module Meter` → `legacy`
[O, fork's 7 meters]). `meter_registers(meter)` returns one
`MeterRegister` per *advertised* state in the canonical order (structure
file state order), each with:

- `role`: the neutral `EnergyRole` — `actual` → power, `total` and period
  totals → `energy_total`, `totalNeg*` → `energy_export`, `storage` →
  `storage_percent` (replaces the fork's per-sensor device-class table
  [O, fork `sensor.py:138-160`]);
- `format`: the Loxone printf format with the documented fallback chain
  `totalFormatNeg` → `totalFormat` → `"%.1f"` [D, fork
  `sensor.py:144-166`];
- `unit`: via `aioloxone.structure.units.clean_unit`.

Storage meters: `Meter.storage_level_percent(raw)` divides by
`details.storageMax` (the 100 % value [D]); unclamped, `None` when either
side is missing — unverified on hardware: LC-A.12-1.

## EnergyManager and EnergyManager2

`EnergyManager` (v1) exposes `load_definitions` (`details.loads`) and
`load_status(payload)` for the `loads` JSON TextEvent (`activeUntil` in
seconds since 2009 UTC [D]). `EnergyManager2` exposes the four lock/capability
details (`MinSocLocked`, `MaxSpwrLocked`, `HasSsoc`, `HasSpwr` [D]) and its
richer loads (`ManagedLoad2`: `pwr`, `ppwr`, `hasActual` [D since 15.1]).
Malformed payloads decode to `()` — a corrupt stream never crashes a
consumer [policy]. The fork ran its Meter loop over these controls and
found nothing [R4 §1 item 5]: `meter_registers()` returns `()` for them,
pinned by a regression test.

## PowerUnit

Own states, not Meter registers [D]: `fuse_outputs(fuse)` (outputs are
numbered from 1 [D]), `device_info_flags(device_info)` (`deviceInfo` bits,
"Bit n" read as `1 << n` — base unverified, LC-A.12-2),
`supply_time_remaining(value)` (Unix seconds, `0` = unknown [D]) and the
`details` views (`Outputs`, `supplyMode`, `meterRefs`).

## Wallbox Gen. 2

Registered under both wire spellings `Wallbox2` [D] and `Wallbox` [X fork
capture] — which one firmware sends is LC-A.12-3. Meter-like registers are
exactly `actual` + `total` [D "see Meter"]. `parse_wallbox_session(payload)`
decodes the `session` JSON state: Unix timestamps, and `price=None` for the
documented "no price identifier" sentinel `-1337` [D since 15.1]. The
`WallboxManager` node tree (`details.nodes`, groups with `fuse` budgets)
types recursively [D].

## EnergyFlowMonitor

`details.nodes` becomes a typed `EnergyFlowNode` tree (`EnergyFlowNodeType`,
`ctrl_uuid`, `actual_efm_state` on root nodes [D]); `node(uuid)` searches
depth-first. The two read commands: `node_value(view, uuids)` →
`getNodeValue/{view}/{uuids;joined}` and `totals_command(view)` →
`get/{view}` [D] — views limited to the documented set
(`actual`/`day`/`week`/`month`/`year`/`lifetime`).

## Spot price and PV forecast

`SpotPriceOptimizer.price_format`/`price_unit` [D] and
`parse_spot_forecasts` for `getForecasts` replies (`s`/`e` are Unix UTC
seconds [D]); `PVProductionForecast.forecasts(payload)` returns the
`today`/`tomorrow`/`after` day maps of hourly `PvForecastHour`s [D].
Starting and cancelling optimizer cycles are writes — post-1.0.

## LoadManager

`mode` (`0` overload, `1` peak, `2` peak-overload [D since 15.3]),
`load_definitions` (`id`, `name`, `power`, `hasStatus` [D]) and the
`lockedLoads`/`statusLoads` bitmask decoders (`load_manager_mask`, bit `i` ↔
load `i` — 0-based reading is [I], LC-A.12-2).
