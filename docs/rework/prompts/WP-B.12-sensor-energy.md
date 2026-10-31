# WP-B.12: sensor, energy model (Meter family, EnergyManager2, PowerUnit, Wallbox2, EnergyFlowMonitor)

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.12-sensor-energy` off `main` |
| Depends on | WP-B.5, WP-A.12 (merged) |
| Runs in parallel with | all platform WPs; B.5 split the sensor records: you own `tests/parity/pending/energy.txt` (B.11 owns `sensor.txt`). You own `custom_components/loxone_miniserver/energy.py` (descriptions, imported by `sensor.py` through the line B.5 pre-wired); do not edit `sensor.py`. |
| Size | M (≈ 2 days) |
| Owner | hardware, after merge: `LC-B.12-1` read-only on the house's 7 legacy Meters (compare HA values with the Loxone app); EM2/PowerUnit/Wallbox2/EFM need volunteers |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.12 -b wp/B.12-sensor-energy main
cd ~/github/wt/ha-loxone-miniserver-B.12
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`,
the prompts README §2/§4, R4 §1 item 5, §3.4 (energy and EV), §4 "Energy
dashboard", §5 M1/M5, R1 §3.2 (Meter row), R8 §2.1 (statistics residual
risk: unit and state class must not change for an existing entity id).

## Goal

1. **Meter** (live-verified on 7 meters [O]): `actual` = power,
   `measurement`; `total` = energy, `total_increasing`; `totalNeg` =
   export energy with `totalFormatNeg` → `totalFormat` → `"%.1f"`
   fallback; unit and precision from the format; per `details.type`
   (unidirectional / bidirectional / storage): storage state of charge
   from `storage` / `storageMax` as battery %; period totals
   (`totalDay/Week/Month/Year`, `totalNegDay…`) created **disabled by
   default**. Sub-entities on the meter's device, unique id = the state
   uuid (fork format).
2. **Remove the fiction** (R4 M1/M5): the fork runs the Meter register loop
   (`actual/total/totalNeg/storage` → names Actual/Total/Total Neg/Level)
   over `EnergyManager`, `EnergyManager2`, `PowerUnit` and `Wallbox`
   (`METER_FAMILY_TYPES`, fork `sensor.py:187`). Check each register
   against the Structure File v17 section of that type. A register that v17
   does not document for that type is not created; its id goes into
   `tests/parity/declared_exceptions/sensor_energy.yaml` with the v17
   evidence.
3. Real states from v17 (read-only sensors, new unique ids = the state
   uuid): EnergyManager2 `Gpwr`, `Spwr`, `Ppwr`, `Ssoc`, `MinSoc`,
   `MaxSpwr`; PowerUnit `outputPower`, `CP1…CP7`, `batteryStateOfCharge`,
   `supplyTimeRemaining`; Wallbox2 power/energy plus session energy and
   `connected`/`active` (binary parts are B.13's; list them in your report);
   EnergyFlowMonitor `Ppwr`, `Gpwr`, `Spwr`, `Pre`, `Pri`, `CO2`.
   Price sensors use `msInfo.currency` per kWh.
4. Statistics safety: for every entity id that exists in the fork, the
   unit of measurement, device class and state class are **identical** to
   what the fork produced (the energy dashboard and long-term statistics
   key on the entity id). Produce that list from the fork (run the fork's
   own snapshot test with the extra fields written to a temp file, see
   Tests) and assert it.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/sensor.py:138-230` (`METER_STATE_CLASSES`,
  `METER_FORMAT_KEYS`, `METER_FORMAT_FALLBACK_KEYS`, `meter_format`,
  `METER_NAME_SUFFIX`, `METER_FAMILY_TYPES`), `:546-648`
  (`meter_device_model`, `meter_device_info`, `meter_sub_sensor_kwargs`),
  `:1725-1734` `LoxoneMeterSensor`, the Meter branch of `:964-1175`.
- Fork tests: `tests/test_wp65_meter_family.py` (338 lines),
  `tests/test_wp73_entity_state.py` (totalFormatNeg),
  `tests/test_units_from_formats.py`, `tests/test_sensor_matching.py`.

### Code from earlier WPs

`aioloxone.controls.energy` (A.12: `Meter`, `EnergyManager2`,
`PowerUnit`, `Wallbox2`, `EnergyFlowMonitor` typed states, format helpers),
`aioloxone.structure` units; B.5 description base classes; the
`energy.py` stub with `SENSOR_SCHEMAS = ()`; B.3 harness.

## Deliverables

- `custom_components/loxone_miniserver/energy.py`: `SENSOR_SCHEMAS` for
  the energy types (descriptions only; the entity class is B.11's generic
  sensor; if you need a hook there, ask in the report rather than editing
  `sensor.py`).
- `strings/en/energy.json` (sub-entity names: actual power, total energy,
  export energy, storage level, period totals, EM2/PowerUnit/EFM names);
  `icons/energy.json`.
- `tests/platforms/test_sensor_energy.py` + snapshot;
  `tests/fixtures/controls/B.12.json` with synthetic v17-shaped
  EnergyManager2, PowerUnit, Wallbox2, EnergyFlowMonitor and a
  bidirectional + a storage Meter.
- `tests/parity/energy_contract.json`: for every fork energy entity,
  `{unique_id, entity_id, unit_of_measurement, device_class, state_class}`
  extracted from the fork (method below).
- Empty and delete `tests/parity/pending/energy.txt` (the 15 energy records)
  (reproduced or declared).
- `tests/parity/declared_exceptions/sensor_energy.yaml`.
- `docs/decisions/B.12-energy-model.md`: which fork registers were fiction
  and what replaces them.

## Parity target (domain `sensor`, energy: 15)

| Control (fixture) | Records (`original_name`) |
|---|---|
| Meter `36333734-011c…011e` | Total, Total Neg, Level |
| EnergyManager `…01e1…01e4` | Actual, Total, Total Neg, Level |
| EnergyManager2 `…01e9…01eb` | Total, Total Neg, Level |
| PowerUnit `…01f1…01f3` | Actual, Total, Level |
| Wallbox `…01f9…01fa` | Actual, Total |

All unique ids are state uuids. Expect most non-Meter records to become
declared exceptions; each needs the v17 citation.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Meter classes (actual=power/measurement, total=energy/total_increasing) | [O] live-verified | R1 §3.2 | A.12 | – |
| `totalFormatNeg` exists since 13.01, missing for unidirectional | [D] | upstream `6441290`, fork WP-7.3 | A.12 `meter_format` | – |
| Storage % = `storage / storageMax` | [D] details, [I] formula | R4 §3.4 | A.12 `storage_percent` | LC-B.12-2 (volunteer with a storage meter) |
| EM2/PowerUnit/Wallbox2/EFM state sets | [D] v17 | R4 §3.4 | A.12 | LC-B.12-3 (volunteer) |
| Wire type `Wallbox2` vs `Wallbox` | [I] | R4 §5 verification debt | A.12 type registry | LC-B.12-4 |
| House meters unchanged (7 legacy meters, only `actual`/`total`) | [O] | fork 2026-10 gaps doc | – | LC-B.12-1 (read-only) |

## Tests

- Parity: the reproduced ids keep entity ids; the declared ones are not
  created and are listed with evidence.
- Statistics contract: produce `tests/parity/energy_contract.json` by
  running, in the fork checkout and **without changing it**, its snapshot
  test with output redirected:
  `cd /Users/alexandergeeraerts/github/PyLoxone && LOXONE_ENTITY_SNAPSHOT_OUT=/tmp/fork-entities.json .venv/bin/python -m pytest -q tests/test_entity_name_snapshot.py`;
  if that output lacks unit/state class, write a throwaway script in your
  scratch directory that sets up the fork's harness and dumps
  `hass.states` attributes for the energy entities. Copy only the derived
  JSON into this repo. Then assert equality for every reproduced id.
- Bidirectional meter: `Total Neg` uses `totalFormatNeg`; without it,
  `totalFormat`; without both, `%.1f` (precision in the registry options).
- Storage meter: battery % from storage/storageMax; unknown when
  `storageMax` is 0 or missing.
- Period totals exist and are disabled by default.
- EM2 / PowerUnit / Wallbox2 / EFM sensors from the overlay.
- Unknown until first value.
- Snapshot.
- **Non-vacuity:** re-enable the Meter loop for `EnergyManager2`; swap
  `totalFormatNeg` back to `totalFormat`; change a state class; record
  failing tests (the contract test must catch the last one).

## Documentation

CHANGELOG (energy blocks now read their real states; removed fiction
listed with entity ids); `LIVE-CHECKS.md` LC-B.12-1..4, F#19 resolved by
this model; the ADR.

## Out of scope

Statistics backfill (post-1.0, A.13 API), writes (EM2 `setMinSoc`,
Wallbox2 control: post-1.0, S8), SpotPriceOptimizer / PV forecast
(post-1.0), energy-dashboard preference writing, binary sensors for
Wallbox `connected`/`active` and PowerUnit fuse bits (B.13).

## Rules

No push/PR/tag/posting; no device contact; no `mcp__loxone__*`; the fork
is read-only (temporary outputs go to `/tmp` or your scratch directory).
Commits `feat(energy): …` ending with

```
Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
```

No `Signed-off-by`.

## Verification

```
uv sync --locked
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_strings.py --check
uv run python scripts/check_coverage.py
L=~/github/aioloxone/src; D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # only if D2 floor <= 2026.9
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q   # only if D2 floor <= 2026.8
```

## Report

README §4.8, plus: reproduced vs declared energy ids with the v17
citation for each declared one, the statistics-contract result, and the
binary-sensor states you left for B.13.
