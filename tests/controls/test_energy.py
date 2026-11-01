"""Energy-area controls: Meter, EnergyManager(2), PowerUnit, Wallbox, EFM (WP-A.12)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from aioloxone.contract import Command
from aioloxone.controls import CONTROL_TYPES
from aioloxone.controls.energy import (
    METER_REGISTER_ORDER,
    NO_PRICE_IDENTIFIER,
    EnergyFlowMonitor,
    EnergyFlowNodeType,
    EnergyManager,
    EnergyManager2,
    EnergyRole,
    LoadManager,
    Meter,
    MeterType,
    PowerUnit,
    PowerUnitFlag,
    PVProductionForecast,
    SpotPriceOptimizer,
    Wallbox,
    Wallbox2,
    WallboxManager,
    device_info_flags,
    fuse_outputs,
    load_manager_mask,
    meter_format,
    meter_registers,
    node_value_command,
    parse_energy_flow_nodes,
    parse_energy_manager2_loads,
    parse_energy_manager_loads,
    parse_pv_forecasts,
    parse_spot_forecasts,
    parse_wallbox_manager_nodes,
    parse_wallbox_session,
    storage_percent,
    supply_time_remaining,
    totals_command,
)
from aioloxone.protocol.timebase import loxone_time_from_2009_epoch
from aioloxone.structure import Structure
from fixtures import _a12_structure_fixture  # noqa: F401 - registers the a12_structure session fixture

GRID = "a1200001-0000-0000-ffff000000000001"
STORAGE = "a1200002-0000-0000-ffff000000000002"
CELLAR = "a1200003-0000-0000-ffff000000000003"
BARE = "a1200004-0000-0000-ffff000000000004"
EM1 = "a1200005-0000-0000-ffff000000000005"
EM2 = "a1200006-0000-0000-ffff000000000006"
PWR = "a1200007-0000-0000-ffff000000000007"
BOX = "a1200008-0000-0000-ffff000000000008"
BOX_OLD = "a1200009-0000-0000-ffff000000000009"
EFM = "a120000a-0000-0000-ffff00000000000a"
WBM = "a120000b-0000-0000-ffff00000000000b"
LDM = "a120000c-0000-0000-ffff00000000000c"


def _meter(**kwargs: object) -> Meter:
    return Meter(uuid="meter-test", **kwargs)  # type: ignore[arg-type]


# ---------------------------------------------------------------- Meter type


class TestMeterType:
    def test_missing_or_empty_is_unidirectional(self) -> None:
        # [D] documented default: a Meter without details.type is unidirectional.
        assert MeterType.from_details({}) is MeterType.UNIDIRECTIONAL
        assert MeterType.from_details({"type": ""}) is MeterType.UNIDIRECTIONAL

    def test_known_values(self) -> None:
        assert MeterType.from_details({"type": "bidirectional"}) is MeterType.BIDIRECTIONAL
        assert MeterType.from_details({"type": "storage"}) is MeterType.STORAGE

    def test_free_form_is_legacy(self) -> None:
        # [O fork] old meters carry free-form strings like "Module Meter".
        assert MeterType.from_details({"type": "Module Meter"}) is MeterType.LEGACY

    def test_non_string_type_is_the_documented_default(self) -> None:
        # A type that is not text at all behaves like a missing one [D].
        assert MeterType.from_details({"type": 7}) is MeterType.UNIDIRECTIONAL


class TestRegisters:
    def test_bidirectional_registers_order_roles_and_formats(self, a12_structure: Structure) -> None:
        meter = a12_structure.controls[GRID]
        assert isinstance(meter, Meter)
        registers = meter.registers
        # The fixture scrambles the state key order; output order is canonical.
        assert [reg.state for reg in registers] == [
            "actual",
            "total",
            "totalNeg",
            "totalDay",
            "totalYear",
            "totalNegYear",
        ]
        roles = {reg.state: reg.role for reg in registers}
        assert roles["actual"] is EnergyRole.POWER
        assert roles["total"] is EnergyRole.ENERGY_TOTAL
        assert roles["totalNeg"] is EnergyRole.ENERGY_EXPORT
        assert roles["totalYear"] is EnergyRole.ENERGY_TOTAL
        assert roles["totalNegYear"] is EnergyRole.ENERGY_EXPORT
        formats = {reg.state: reg.format for reg in registers}
        assert formats["actual"] == "%.1fW"
        assert formats["total"] == "%.1fkWh"
        assert formats["totalNeg"] == "%.2fkWh"  # from totalFormatNeg [D]
        assert formats["totalNegYear"] == "%.2fkWh"
        assert formats["totalDay"] == "%.1fkWh"  # period totals reuse totalFormat [D]
        units = {reg.state: reg.unit for reg in registers}
        assert units["actual"] == "W"
        assert units["total"] == "kWh"

    def test_registers_only_cover_advertised_states(self, a12_structure: Structure) -> None:
        meter = a12_structure.controls[CELLAR]
        assert isinstance(meter, Meter)
        assert [reg.state for reg in meter.registers] == ["actual", "total"]

    def test_total_neg_falls_back_to_total_format(self) -> None:
        # [D fork chain] totalFormatNeg -> totalFormat -> "%.1f".
        assert meter_format({"totalFormat": "%.3fkWh"}, "totalNeg") == "%.3fkWh"
        assert meter_format({"totalFormatNeg": "%.4f"}, "totalNeg") == "%.4f"
        assert meter_format({}, "totalNeg") == "%.1f"
        meter = _meter(
            details={"totalFormat": "%.3fkWh"},
            states={"totalNeg": "u-neg"},
        )
        (register,) = meter_registers(meter)
        assert register.format == "%.3fkWh"
        assert register.role is EnergyRole.ENERGY_EXPORT

    def test_unknown_state_uses_default_format(self) -> None:
        assert meter_format({"weird": "%.9f"}, "storage") == "%.1f"

    def test_canonical_order_is_the_structure_order(self) -> None:
        assert METER_REGISTER_ORDER == (
            "actual",
            "total",
            "totalNeg",
            "storage",
            "totalDay",
            "totalWeek",
            "totalMonth",
            "totalYear",
            "totalNegDay",
            "totalNegWeek",
            "totalNegMonth",
            "totalNegYear",
        )


class TestStorage:
    def test_percent_math(self) -> None:
        # [D] details.storageMax is the value that means 100 % filled.
        assert storage_percent(4900.25, 9800.5) == 50.0
        assert storage_percent(19601.0, 9800.5) == 200.0  # not clamped: over-full happens [D]

    def test_percent_guards(self) -> None:
        assert storage_percent(None, 100.0) is None
        assert storage_percent(50.0, None) is None
        assert storage_percent(50.0, 0.0) is None
        assert storage_percent(50.0, -5.0) is None

    def test_storage_meter(self, a12_structure: Structure) -> None:
        meter = a12_structure.controls[STORAGE]
        assert isinstance(meter, Meter)
        assert meter.meter_type is MeterType.STORAGE
        assert meter.storage_max == 9800.5
        assert meter.storage_level_percent(9800.5) == 100.0
        (register,) = meter.registers
        assert register.state == "storage"
        assert register.role is EnergyRole.STORAGE_PERCENT
        assert register.format == "%.0fWh"

    def test_meter_without_storage_max(self, a12_structure: Structure) -> None:
        meter = a12_structure.controls[GRID]
        assert isinstance(meter, Meter)
        assert meter.storage_max is None
        assert meter.storage_level_percent(10.0) is None


# --------------------------------------------------------- Energy managers


class TestEnergyManagerV1:
    def test_load_definitions(self, a12_structure: Structure) -> None:
        manager = a12_structure.controls[EM1]
        assert isinstance(manager, EnergyManager)
        assert manager.load_definitions == ((1, "Load One", 300), (2, "Load Two", 0))

    def test_load_status(self) -> None:
        payload = json.dumps(
            [
                {
                    "id": 1,
                    "isActive": True,
                    "isPreparing": False,
                    "activeUntil": 63115200,
                    "isWaitingforActivation": True,
                    "isPermanentOn": True,
                },
                {"id": 2},
                "junk",
            ]
        )
        loads = parse_energy_manager_loads(payload)
        assert len(loads) == 2
        first, second = loads
        assert first.id == 1
        assert first.is_active is True
        assert first.is_preparing is False
        assert first.active_until == loxone_time_from_2009_epoch(63115200)
        assert first.is_waiting_for_activation is True
        assert first.is_permanent_on is True
        assert second.active_until is None  # missing activeUntil [D]

    def test_malformed_payloads_never_raise(self) -> None:
        assert parse_energy_manager_loads("not json") == ()
        assert parse_energy_manager_loads({"id": 1}) == ()
        assert parse_energy_manager_loads([{"noId": 1}]) == ()


class TestEnergyManager2:
    def test_detail_flags(self, a12_structure: Structure) -> None:
        manager = a12_structure.controls[EM2]
        assert isinstance(manager, EnergyManager2)
        assert manager.min_soc_locked is False
        assert manager.max_spwr_locked is True
        assert manager.has_storage_soc is True
        assert manager.has_storage_power is False

    def test_load_status(self, a12_structure: Structure) -> None:
        manager = a12_structure.controls[EM2]
        assert isinstance(manager, EnergyManager2)
        payload = json.dumps(
            [
                {
                    "uuid": "load-one",
                    "id": 1,
                    "prio": 5,
                    "name": "Box Load",
                    "icon": "load.svg",
                    "pwr": 100.0,
                    "ppwr": 200.0,
                    "hasActual": True,
                    "active": True,
                    "activatedManually": False,
                    "deactivatedManually": True,
                    "minimumActiveUntil": 31536000,
                    "activeDueToDailyRuntime": True,
                },
                {"name": "no uuid - skipped"},
            ]
        )
        (load,) = manager.load_status(payload)
        assert load.uuid == "load-one"
        assert load.prio == 5
        assert load.power == 100.0
        assert load.provided_power == 200.0
        assert load.has_actual is True
        assert load.active is True
        assert load.deactivated_manually is True
        assert load.minimum_active_until == loxone_time_from_2009_epoch(31536000)
        assert load.active_due_to_daily_runtime is True

    def test_malformed(self) -> None:
        assert parse_energy_manager2_loads("{oops") == ()

    def test_meter_loop_finds_nothing_on_em2_or_power_unit(self, a12_structure: Structure) -> None:
        # The fork ran its Meter register loop over EnergyManager2 and PowerUnit
        # and found no Meter registers [R4 fiction F#19]; registering them as
        # meter-like is the defect this pins.
        em2 = a12_structure.controls[EM2]
        pu = a12_structure.controls[PWR]
        assert meter_registers(em2) == ()
        assert meter_registers(pu) == ()


# ---------------------------------------------------------------- PowerUnit


class TestPowerUnit:
    def test_details(self, a12_structure: Structure) -> None:
        unit = a12_structure.controls[PWR]
        assert isinstance(unit, PowerUnit)
        assert unit.outputs == ("Output One", "", "Output Three")
        assert unit.supply_mode == 1
        assert set(unit.meter_refs) == {"0"}

    def test_missing_details_degrade(self) -> None:
        unit = PowerUnit(uuid="pu", details={"meterRefs": "not-a-mapping"})
        assert unit.outputs == ()
        assert unit.supply_mode is None
        assert unit.meter_refs == {}

    def test_device_info_bits(self) -> None:
        # [D] "Bit n" is read as 1 << n here [I, LC-A.12-2].
        flags = device_info_flags((1 << 1) | (1 << 2) | (1 << 31))
        assert flags == frozenset({PowerUnitFlag.BACKUP_MODE_ACTIVE, PowerUnitFlag.OVERCURRENT})
        assert device_info_flags(0) == frozenset()

    def test_fuse_outputs_start_at_one(self) -> None:
        # [D] outputs are numbered from 1; bit 0 is not an output.
        assert fuse_outputs(0b110) == frozenset({1, 2})
        assert fuse_outputs(0b1) == frozenset()
        assert fuse_outputs(0) == frozenset()

    def test_supply_time(self) -> None:
        assert supply_time_remaining(0) is None  # 0 means unknown [D]
        assert supply_time_remaining(None) is None
        assert supply_time_remaining(1700000000) == datetime.fromtimestamp(1700000000, UTC)

    def test_delegation(self, a12_structure: Structure) -> None:
        unit = a12_structure.controls[PWR]
        assert isinstance(unit, PowerUnit)
        assert unit.fuses(0b10) == frozenset({1})
        assert unit.flags(1 << 1) == frozenset({PowerUnitFlag.BACKUP_MODE_ACTIVE})


# ---------------------------------------------------------------- Wallboxes


class TestWallbox:
    def test_details(self, a12_structure: Structure) -> None:
        box = a12_structure.controls[BOX]
        assert isinstance(box, Wallbox2)
        assert box.min_power == 6.0
        assert box.max_power == 11.0
        assert box.charge_modes == ({"mode": 1, "name": "Fast"},)
        assert box.manager_uuid == WBM

    def test_registers_are_meter_registers(self, a12_structure: Structure) -> None:
        box = a12_structure.controls[BOX]
        assert isinstance(box, Wallbox2)
        assert [reg.state for reg in box.registers()] == ["actual", "total"]
        assert box.registers()[0].format == "%.2fkW"

    def test_older_spelling_registered(self, a12_structure: Structure) -> None:
        # [I, LC-A.12-3] both wire spellings map to the same behaviour.
        assert CONTROL_TYPES["Wallbox"] is Wallbox
        assert CONTROL_TYPES["Wallbox2"] is Wallbox2
        box = a12_structure.controls[BOX_OLD]
        assert isinstance(box, Wallbox)
        assert isinstance(box, Wallbox2)
        assert box.min_power == 4.0

    def test_session(self) -> None:
        payload = json.dumps(
            {
                "connect": 1700000000,
                "disconnect": 0,
                "start": 1700000100,
                "energy": 12.5,
                "power": 7.4,
                "user": "driver-one",
                "price": NO_PRICE_IDENTIFIER,
                "extAuthority": "ocpp-plugin",
            }
        )
        session = parse_wallbox_session(payload)
        assert session is not None
        assert session.connect == datetime.fromtimestamp(1700000000, UTC)
        assert session.disconnect is None  # 0 is "not happened" [D]
        assert session.energy == 12.5
        assert session.user == "driver-one"
        assert session.price is None  # -1337 sentinel [D since 15.1]
        assert session.ext_authority == "ocpp-plugin"

    def test_session_real_price(self) -> None:
        session = parse_wallbox_session({"price": 0.25})
        assert session is not None
        assert session.price == 0.25

    def test_session_malformed(self) -> None:
        assert parse_wallbox_session("trunc") is None
        assert parse_wallbox_session([1, 2]) is None

    def test_session_through_control(self, a12_structure: Structure) -> None:
        box = a12_structure.controls[BOX]
        assert isinstance(box, Wallbox2)
        session = box.session('{"energy": 1.0}')
        assert session is not None
        assert session.energy == 1.0


# ------------------------------------------------------- EnergyFlowMonitor


class TestEnergyFlowMonitor:
    def test_typed_tree(self, a12_structure: Structure) -> None:
        efm = a12_structure.controls[EFM]
        assert isinstance(efm, EnergyFlowMonitor)
        nodes = efm.nodes
        assert len(nodes) == 2
        grid, production = nodes
        assert grid.node_type is EnergyFlowNodeType.GRID
        assert grid.ctrl_uuid == GRID
        assert grid.actual_efm_state == "a120000a-0000-0000-ffff0000000000a1"
        assert grid.children == ()
        assert production.node_type is EnergyFlowNodeType.PRODUCTION
        (child,) = production.children
        assert child.node_type is EnergyFlowNodeType.GROUP
        assert child.ctrl_uuid == EM2

    def test_depth_first_lookup(self, a12_structure: Structure) -> None:
        efm = a12_structure.controls[EFM]
        assert isinstance(efm, EnergyFlowMonitor)
        found = efm.node("efm00001-0000-0000-ffff000000000003")
        assert found is not None
        assert found.title == "Strings"
        assert efm.node("missing") is None

    def test_unknown_node_type_is_none(self) -> None:
        nodes = parse_energy_flow_nodes([{"uuid": "n1", "nodeType": "Quantum", "title": "Weird"}, {"no": "uuid"}])
        assert len(nodes) == 1
        assert nodes[0].node_type is None
        assert nodes[0].title == "Weird"

    def test_read_commands(self, a12_structure: Structure) -> None:
        efm = a12_structure.controls[EFM]
        assert isinstance(efm, EnergyFlowMonitor)
        command = efm.node_value("day", ["n1", "n2"])
        assert command == Command(
            uuid=EFM,
            action="getNodeValue/day/n1;n2",
        )
        assert totals_command("lifetime") == "get/lifetime"

    def test_command_validation(self) -> None:
        with pytest.raises(ValueError, match="unknown energy-flow view"):
            node_value_command("eons", ["n1"])
        with pytest.raises(ValueError, match="at least one node"):
            node_value_command("day", [])
        with pytest.raises(ValueError, match="unknown energy-flow view"):
            totals_command("hour")


# ------------------------------------------------------------- other reads


class TestSpotPriceOptimizer:
    def test_price_unit(self, a12_structure: Structure) -> None:
        optimizer = a12_structure.controls["a120000d-0000-0000-ffff00000000000d"]
        assert isinstance(optimizer, SpotPriceOptimizer)
        assert optimizer.price_format == "%.3f€/kWh"
        assert optimizer.price_unit == "€/kWh"

    def test_forecasts(self) -> None:
        payload = json.dumps(
            [
                {"u": "f1", "v": 0.12, "s": 1700000000, "e": 1700003600, "planned": True},
                {"v": 1.0},  # malformed item is skipped [policy]
            ]
        )
        (forecast,) = parse_spot_forecasts(payload)
        assert forecast.id == "f1"
        assert forecast.value == 0.12
        assert forecast.start == datetime.fromtimestamp(1700000000, UTC)
        assert forecast.end == datetime.fromtimestamp(1700003600, UTC)
        assert forecast.planned is True
        assert parse_spot_forecasts("nope") == ()


class TestPvForecast:
    def test_forecasts(self, a12_structure: Structure) -> None:
        pv = a12_structure.controls["a120000e-0000-0000-ffff00000000000e"]
        assert isinstance(pv, PVProductionForecast)
        days = pv.forecasts(
            json.dumps(
                {
                    "today": [{"t": 1700000000, "v": 1.5}, {"bad": True}],
                    "tomorrow": [],
                    "junk": "not-a-list",
                }
            )
        )
        assert set(days) == {"today", "tomorrow"}
        (hour,) = days["today"]
        assert hour.energy_kwh == 1.5
        assert hour.time == datetime.fromtimestamp(1700000000, UTC)
        assert parse_pv_forecasts("[not a mapping]") == {}


class TestWallboxManager:
    def test_tree(self, a12_structure: Structure) -> None:
        manager = a12_structure.controls[WBM]
        assert isinstance(manager, WallboxManager)
        (group,) = manager.nodes
        assert group.node_type == "WallboxGroup"
        assert group.fuse_power == 22000.0
        (child,) = group.children
        assert child.ctrl_uuid == BOX
        assert child.actual_state == "a120000b-0000-0000-ffff0000000000b1"
        assert child.limited_by_state == "a120000b-0000-0000-ffff0000000000b2"

    def test_malformed(self) -> None:
        assert parse_wallbox_manager_nodes("x") == ()
        assert parse_wallbox_manager_nodes([{"no": 1}]) == ()


class TestLoadManager:
    def test_definitions(self, a12_structure: Structure) -> None:
        manager = a12_structure.controls[LDM]
        assert isinstance(manager, LoadManager)
        assert manager.mode == 1
        assert manager.load_definitions == (
            (0, "Load Alpha", 3.5, True),
            (1, "Load Beta", 7.0, False),
        )

    def test_masks_are_zero_based_bits(self) -> None:
        # [D wording, I bit base: LC-A.12-2] bit i <-> load i.
        assert LoadManager.locked_loads(0b101) == frozenset({0, 2})
        assert LoadManager.status_loads(0) == frozenset()
        assert load_manager_mask(8) == frozenset({3})
