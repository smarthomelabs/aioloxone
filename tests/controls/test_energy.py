"""Energy controls: every vector of the lane plus the rules the spec states around them.

Behaviour source: ``docs/spec/controls/energy.md`` (+ ``docs/spec/controls/README.md``).
Every case of ``docs/spec/vectors/controls-energy-audio-weather-system.json`` whose id
starts ``ctl-en-`` is loaded from that file and asserted here — the expected values are
never retyped into this module [WP-R §5.4, README §Vectors].

The structure test house is ``tests/fixtures/structure/synthetic-house.json``; it is
read raw and its meter entries are handed to the public ``Control`` model, so the
assertions below use fixture-derived states and details rather than invented ones.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.controls.energy import (
    DEFAULT_FORMAT,
    EFM_VIEWS,
    NO_PRICE_SENTINEL,
    TYPES,
    EnergyFlowMonitor,
    EnergyFlowNode,
    EnergyFlowNodeType,
    EnergyManager,
    EnergyManager2,
    EnergyRole,
    FlowKind,
    LoadManager,
    ManagedLoad,
    ManagedLoad2,
    Meter,
    MeterType,
    PowerUnit,
    PowerUnitFlag,
    PVProductionForecast,
    SpotForecast,
    SpotPriceOptimizer,
    Wallbox,
    Wallbox2,
    WallboxManager,
    device_info_flags,
    flow_kind,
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
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure.model import Control, JsonValue
from aioloxone.structure.parse import parse_structure
from fixtures import load_synthetic_house, make_control, new_object_id

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
VECTOR_FILE = REPOSITORY_ROOT / "docs" / "spec" / "vectors" / "controls-energy-audio-weather-system.json"

MY_VECTOR_PREFIX = "ctl-en-"


def lane_vectors() -> list[dict[str, Any]]:
    """Return this lane's cases from the shared vector file (loaded, never retyped)."""
    document = json.loads(VECTOR_FILE.read_text(encoding="utf-8"))
    return [case for case in document["cases"] if str(case["id"]).startswith(MY_VECTOR_PREFIX)]


LANE_VECTORS = lane_vectors()
LANE_VECTOR_IDS = [case["id"] for case in LANE_VECTORS]


def vector(case_id: str) -> dict[str, Any]:
    """Return one vector case by id."""
    return next(case for case in LANE_VECTORS if case["id"] == case_id)


def control_of_type[ControlT: Control](cls: type[ControlT], name: str) -> ControlT:
    """Return the control the structure test house carries under this class and name.

    The house comes from ``tests/controls/fixtures.py`` and is parsed by the real
    structure layer, so the control is what the registry hands a consumer: the house's
    own states and details, nothing invented here.
    """
    control = next(
        entry
        for entry in parse_structure(load_synthetic_house()).controls.values()
        if entry.type == cls.loxone_type and entry.name == name
    )
    assert isinstance(control, cls)
    return control


def bare_control[ControlT: Control](
    cls: type[ControlT], *, details: dict[str, Any] | None = None, states: tuple[str, ...] | dict[str, str] = ()
) -> ControlT:
    """Build one control of a family class, through the fixture builder and the parser.

    ``make_control`` writes the five mandatory members and derives the state uuids from
    the label; :func:`~aioloxone.structure.parse.parse_structure` then instantiates the
    class this module registers.  Only the details and state names a rule is about are
    named here — everything else is the builder's default shape.
    """
    file_uuid = new_object_id(f"lane/{cls.loxone_type}")
    entry = make_control(
        cls.loxone_type, name="lane", label=f"{cls.loxone_type}-lane", uuid=file_uuid, details=details, states=states
    )
    control = parse_structure({"controls": {file_uuid: entry}}).controls[file_uuid]
    assert isinstance(control, cls)
    return control


def json_values() -> st.SearchStrategy[Any]:
    """Any JSON-shaped value, nested — the shape a corrupt stream can have."""
    leaves = st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(max_size=6)
    return st.recursive(
        leaves,
        lambda children: st.lists(children, max_size=3) | st.dictionaries(st.text(max_size=4), children, max_size=3),
        max_leaves=8,
    )


def iso(moment: datetime | None) -> str | None:
    """Return the ISO spelling a vector carries for a datetime."""
    return None if moment is None else moment.isoformat()


# ---------------------------------------------------------------------------
# the vectors themselves


def test_lane_owns_the_energy_vectors_of_the_shared_file() -> None:
    """Every ``ctl-en-*`` case of the shared vector file reaches a test below."""
    assert [f"ctl-en-{index:03d}" for index in range(1, 13)] == LANE_VECTOR_IDS


def test_storage_percent_of_a_quarter_and_a_half_vector() -> None:
    """``ctl-en-001``/``ctl-en-002``: the level is storage / storageMax, storageMax = 100 is a scale."""
    for case_id in ("ctl-en-001", "ctl-en-002"):
        given = vector(case_id)["given"]
        got = storage_percent(given["storage"], given["storage_max"])
        assert got == pytest.approx(vector(case_id)["expect"]["percent"])


def test_storage_percent_is_undefined_not_zero_vector() -> None:
    """``ctl-en-003``: a zero storageMax or a missing side leaves the level undefined."""
    given = vector("ctl-en-003")["given"]
    results = [storage_percent(storage, storage_max) for storage, storage_max in given["values"]]
    assert results == vector("ctl-en-003")["expect"]["results"]


def test_storage_percent_is_not_clamped() -> None:
    """An over-full storage may report above 100 % — the spec forbids clamping it."""
    assert storage_percent(120, 100) == pytest.approx(120.0)
    assert storage_percent(0, 100) == 0.0  # 0 % is a value: empty storage, not absence


def test_wallbox_session_price_sentinel_vector() -> None:
    """``ctl-en-004``: -1337 is "no price identifier", not a negative income."""
    case = vector("ctl-en-004")
    session = parse_wallbox_session(case["given"]["json"])
    assert session is not None
    expect = case["expect"]
    assert iso(session.connect) == expect["connect"]
    assert session.price == expect["price"]
    assert session.energy == pytest.approx(expect["energy"])
    assert session.ext_authority is None


def test_wallbox_session_reads_every_documented_field_and_the_sentinel() -> None:
    """The session stamps are Unix seconds and extAuthority is the 15.2 addition."""
    payload: JsonValue = {
        "connect": 1700000000,
        "disconnect": 1700003600,
        "start": 1700001000,
        "energy": 12.5,
        "power": 7.4,
        "user": "driver",
        "price": NO_PRICE_SENTINEL,
        "extAuthority": "OCPP Plugin",
    }
    session = parse_wallbox_session(payload)
    assert session is not None
    assert session.connect == datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC)
    assert session.disconnect is not None
    assert session.disconnect > session.connect
    assert session.start == datetime(2023, 11, 14, 22, 30, tzinfo=UTC)
    assert (session.energy, session.power, session.user) == (12.5, 7.4, "driver")
    assert session.price is None
    assert session.ext_authority == "OCPP Plugin"


@pytest.mark.parametrize("payload", ["", "not json", "[1, 2]", "null", 42, [1, 2], None, True])
def test_wallbox_session_of_anything_else_is_no_session(payload: JsonValue) -> None:
    """A payload that is not the documented object decodes as *no session*."""
    assert parse_wallbox_session(payload) is None


def test_load_manager_mask_vector() -> None:
    """``ctl-en-005``: a mask decodes to load indices, first bit to first load."""
    case = vector("ctl-en-005")
    assert sorted(load_manager_mask(case["given"]["mask"])) == case["expect"]["indices"]


def test_load_manager_masks_of_both_bitmasks_and_the_empty_mask() -> None:
    """``lockedLoads`` and ``statusLoads`` share the reading; an empty mask locks nothing."""
    assert LoadManager.locked_loads(0b101) == frozenset({0, 2})
    assert LoadManager.status_loads(0b10) == frozenset({1})
    assert load_manager_mask(0) == frozenset()
    assert load_manager_mask(-1) == frozenset()  # an unreadable mask is no information


def test_energy_flow_node_value_and_totals_vectors() -> None:
    """``ctl-en-006``/``ctl-en-007``: the view word, then the node uuids joined with ';'."""
    values = vector("ctl-en-006")
    monitor = bare_control(EnergyFlowMonitor)
    command = monitor.node_value(values["given"]["view"], values["given"]["node_uuids"])
    assert command.action == values["expect"]["action"]
    assert command.uuid == monitor.uuid_action
    assert node_value_command(values["given"]["view"], values["given"]["node_uuids"]) == values["expect"]["action"]

    totals = vector("ctl-en-007")
    assert totals_command(totals["given"]["view"]) == totals["expect"]["action"]
    assert monitor.node_value(totals["given"]["view"], ["00000000-0000-0000-0000000000000001"]).action.startswith(
        "getNodeValue/lifetime/"
    )


def test_unknown_view_is_refused_vector() -> None:
    """``ctl-en-008``: a view outside the documented set never reaches the wire."""
    case = vector("ctl-en-008")
    with pytest.raises(LoxoneArgumentError) as caught:
        totals_command(case["given"]["view"])
    assert caught.value.reason == case["expect"]["error"]
    with pytest.raises(LoxoneArgumentError) as caught:
        node_value_command(case["given"]["view"], ["a"])
    assert caught.value.reason == case["expect"]["error"]


def test_every_documented_view_is_accepted_and_nothing_else() -> None:
    """The view words are exactly ``actual, day, week, month, year, lifetime`` [D §EFM 2730-2736]."""
    assert set(EFM_VIEWS) == {"actual", "day", "week", "month", "year", "lifetime"}
    for view in sorted(EFM_VIEWS):
        assert totals_command(view) == f"get/{view}"
    for view in ("", "Actual", "hour", "lifetime ", "years"):
        with pytest.raises(LoxoneArgumentError) as caught:
            totals_command(view)
        assert caught.value.reason == "argument_out_of_range"


def test_node_value_needs_a_node() -> None:
    """An empty uuid list addresses no node, so it is refused like an unknown view."""
    with pytest.raises(LoxoneArgumentError) as caught:
        node_value_command("actual", [])
    assert caught.value.reason == "argument_out_of_range"


def test_pv_forecast_reply_shape_vector() -> None:
    """``ctl-en-009``: the reply is a day-keyed object of hourly ``{t, v}`` predictions."""
    case = vector("ctl-en-009")
    days = parse_pv_forecasts(case["given"]["json"])
    expect = case["expect"]["days"]
    assert sorted(days) == sorted(expect)
    for day, hours in expect.items():
        assert [iso(entry.time) for entry in days[day]] == [entry["time"] for entry in hours]
        assert [entry.energy_kwh for entry in days[day]] == pytest.approx([entry["kwh"] for entry in hours])


def test_pv_forecast_degrades_to_no_forecast_never_a_guess() -> None:
    """A bare array is *no forecast*; a bad day value and unknown keys degrade per day."""
    assert dict(parse_pv_forecasts("[1, 2, 3]")) == {}  # the document's prose "array" half
    assert dict(parse_pv_forecasts("not json")) == {}
    assert dict(parse_pv_forecasts(None)) == {}
    mixed = parse_pv_forecasts(
        {"today": [{"t": 1756072800, "v": 1.5}, {"v": 3}, "junk"], "tomorrow": "nope", "junk": []}
    )
    assert len(mixed["today"]) == 1  # the hour without a value is dropped, its day survives
    assert list(mixed["tomorrow"]) == []  # a known day holding no list is that day's empty list
    assert list(mixed) == ["today", "tomorrow", "after"]  # the three documented days stay keyed
    assert "junk" not in mixed  # an unknown day key is ignored


def test_power_unit_bitmask_vector() -> None:
    """``ctl-en-010``: "Bit n" is ``1 << (n - 1)`` — Bit 1 is backup-mode, not mask 0x02."""
    case = vector("ctl-en-010")
    # The vector's ``named`` column is the *document's* wording for a bit; the member
    # name the interface snapshot freezes for Bit 1 is BACKUP_MODE_ACTIVE, so the
    # test maps the wording onto the frozen member instead of renaming anything.
    worded = {"backup_mode": PowerUnitFlag.BACKUP_MODE_ACTIVE, "overcurrent": PowerUnitFlag.OVERCURRENT}
    for raw, expected in case["expect"]["device_info"].items():
        mask = int(raw.removeprefix("mask_"))
        flags = device_info_flags(mask)
        assert flags == {worded[label] for label in expected["named"]}
        assert (PowerUnitFlag.BACKUP_MODE_ACTIVE in flags) is expected["backup_mode"]
    for raw, expected in case["expect"]["fuse_outputs"].items():
        mask = int(raw.removeprefix("mask_"))
        assert sorted(fuse_outputs(mask)) == expected


def test_power_unit_flags_are_the_documented_bit_numbers() -> None:
    """The member value is the document's n; Bit 1 = 0x01, Bit 10 = overheating."""
    assert PowerUnitFlag.BACKUP_MODE_ACTIVE.value == 1
    assert PowerUnitFlag.OVERHEATING.value == 10
    assert device_info_flags(1 << 9) == frozenset({PowerUnitFlag.OVERHEATING})
    assert device_info_flags(0) == frozenset()
    assert device_info_flags(-1) == frozenset()  # unreadable: no flags, never a guess
    assert device_info_flags(1 << 20) == frozenset()  # an undocumented bit names no member
    assert sorted(device_info_flags(0b11_1111_1111)) == sorted(PowerUnitFlag)


def test_power_unit_output_numbers_start_at_one() -> None:
    """``Outputs`` index 0 is output 1, unused outputs carry an empty name [D §PowerUnit 6260-6265]."""
    unit = bare_control(
        PowerUnit, details={"Outputs": ["East (1)", "", "Cellar (3)"], "supplyMode": 1, "meterRefs": {"0": "m-total"}}
    )
    assert unit.outputs == ("East (1)", "", "Cellar (3)")
    assert unit.fuses(0b101) == frozenset({1, 3})
    assert unit.supply_mode == 1
    assert dict(unit.meter_refs) == {"0": "m-total"}
    assert unit.flags(0b1) == frozenset({PowerUnitFlag.BACKUP_MODE_ACTIVE})
    empty = bare_control(PowerUnit)
    assert empty.outputs == ()
    assert empty.supply_mode is None
    assert dict(empty.meter_refs) == {}


def test_supply_time_remaining_zero_is_unknown() -> None:
    """``supplyTimeRemaining`` 0 is the documented *unknown*, not the epoch [D 6282-6284]."""
    assert supply_time_remaining(0) is None
    assert supply_time_remaining(None) is None
    assert supply_time_remaining(10**12) is None  # past the calendar: no time, not a guess


def pv_clock_pairs() -> list[tuple[int, datetime]]:
    """Return the ``(Unix seconds, moment)`` pairs this lane's own vector spells out.

    ``ctl-en-009`` carries hourly predictions as ``t`` (Unix seconds) and pins the ISO
    moment each one spells; those pairs are the lane's pinned Unix-clock facts, so a test
    that needs a real instant reads it here instead of converting one by hand.
    """
    case = vector("ctl-en-009")
    return [
        (given["t"], datetime.fromisoformat(want["time"]))
        for given, want in zip(case["given"]["json"]["today"], case["expect"]["days"]["today"], strict=True)
    ]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [pytest.param(raw, expected, id=f"hour-{index}") for index, (raw, expected) in enumerate(pv_clock_pairs())],
)
def test_supply_time_remaining_is_a_unix_instant(raw: int, expected: datetime) -> None:
    """A non-zero ``supplyTimeRemaining`` is Unix seconds [D §PowerUnit 6282-6284]."""
    assert supply_time_remaining(raw) == expected


def test_flow_kind_vector() -> None:
    """``ctl-en-011``: the sign conventions per node type, Wallbox reading exactly like Load."""
    case = vector("ctl-en-011")
    kinds = [flow_kind(entry["node_type"], entry["actual"]) for entry in case["given"]["cases"]]
    assert [kind.value if kind else None for kind in kinds] == case["expect"]["kinds"]


def test_flow_kind_edges_and_unknown_types() -> None:
    """No value, a group node and a zero reading carry no direction word."""
    assert flow_kind(EnergyFlowNodeType.GRID, None) is None
    assert flow_kind(EnergyFlowNodeType.GROUP, 4.0) is None
    assert flow_kind(EnergyFlowNodeType.GROUP, -4.0) is None
    assert flow_kind("nonsense", 4.0) is None
    assert flow_kind(EnergyFlowNodeType.LOAD, 0) is None
    assert flow_kind(EnergyFlowNodeType.PRODUCTION, -0.5) is FlowKind.CONSUMING


def test_energy_manager_loads_vector() -> None:
    """``ctl-en-012``: ``activeUntil`` 0 is *active without end*, 100 is 2009-01-01T00:01:40Z."""
    case = vector("ctl-en-012")
    loads = parse_energy_manager_loads(case["given"]["json"])
    expect = case["expect"]["loads"]
    assert len(loads) == len(expect)
    for load, want in zip(loads, expect, strict=True):
        assert load.id == want["id"]
        assert load.is_active is want["active"]
        assert iso(load.active_until) == want["active_until"]
        assert load.active_without_end is want["active_without_end"]


def test_energy_manager_loads_survive_a_corrupt_stream() -> None:
    """Malformed payloads decode to the empty result, never a crash [S]."""
    corrupt: list[JsonValue] = ["", "not json", None, 7, True, [None, 3, "text"], {"id": 0}]
    for payload in corrupt:
        assert parse_energy_manager_loads(payload) == ()
    mixed = parse_energy_manager_loads([{"id": 1, "isActive": True}, {"isActive": True}, 5])
    assert [load.id for load in mixed] == [1]


def test_energy_manager_definitions_and_status() -> None:
    """``minOnTime`` 0 means *no trigger* — a value, not absence [D §EM 2471-2475]."""
    manager = bare_control(
        EnergyManager,
        details={
            "loads": [{"id": 0, "name": "Boiler", "minOnTime": 0}, {"id": 3, "minOnTime": 900}, {"name": "no id"}]
        },
    )
    assert manager.load_definitions == ((0, "Boiler", 0), (3, "", 900))
    assert bare_control(EnergyManager).load_definitions == ()
    assert bare_control(EnergyManager, details={"loads": "junk"}).load_definitions == ()
    status = manager.load_status([{"id": 3, "isActive": False, "activeUntil": 0}])
    assert status[0].active_without_end is False  # not active: no end time is nothing to report


def test_energy_manager2_lock_flags_and_loads() -> None:
    """The ``*Locked`` details say when a parameter must not be offered for writing."""
    manager = bare_control(
        EnergyManager2,
        details={"MinSocLocked": True, "MaxSpwrLocked": "0", "HasSsoc": 1, "HasSpwr": None},
    )
    assert manager.min_soc_locked is True
    assert manager.max_spwr_locked is False  # a streamed "0" is the fact that it is unlocked
    assert manager.has_storage_soc is True
    assert manager.has_storage_power is False
    assert bare_control(EnergyManager2).load_status("junk") == ()
    assert parse_energy_manager2_loads({"not": "a list"}) == ()


def test_energy_manager2_load_fields() -> None:
    """The 15.1 additions ``ppwr``/``hasActual`` stay apart from the actual power [D §EM2 2545-2572]."""
    payload: JsonValue = [
        {
            "uuid": "n-1",
            "id": 2,
            "prio": 1,
            "name": "Pool",
            "icon": "io",
            "pwr": 3.5,
            "ppwr": 4.0,
            "hasActual": True,
            "active": True,
            "activatedManually": True,
            "deactivatedManually": False,
            "minimumActiveUntil": 0,
            "activeDueToDailyRuntime": True,
        },
        {"name": "no uuid"},
    ]
    (load,) = parse_energy_manager2_loads(payload)
    assert isinstance(load, ManagedLoad2)
    assert (load.uuid, load.id, load.prio, load.name, load.icon) == ("n-1", 2, 1, "Pool", "io")
    assert (load.power, load.provided_power, load.has_actual) == (3.5, 4.0, True)
    assert load.active
    assert load.activated_manually
    assert not load.deactivated_manually
    assert load.active_due_to_daily_runtime is True
    assert load.minimum_active_until is not None  # 2009 epoch base, README §Timestamp bases
    without_address: JsonValue = [{}, {"uuid": ""}]
    assert parse_energy_manager2_loads(without_address) == ()  # the uuid is the load's address


# ---------------------------------------------------------------------------
# Meter rules


def test_meter_type_classification() -> None:
    """``details.type``: the documented values, the missing default, and old objects [D 4366-4381]."""
    assert MeterType.from_details({}).value == "unidirectional"
    assert MeterType.from_details({"type": ""}).value == "unidirectional"
    assert MeterType.from_details({"type": None}).value == "unidirectional"
    for value in ("unidirectional", "bidirectional", "storage"):
        assert MeterType.from_details({"type": value}).value == value
    assert MeterType.from_details({"type": "Module Meter"}) is MeterType.LEGACY
    assert MeterType.from_details({"type": "anything else"}) is MeterType.LEGACY


def test_house_meters_expose_their_advertised_registers() -> None:
    """The house's three meters yield exactly the states they advertise, in document order."""
    pv = control_of_type(Meter, "Demo PV Meter")
    assert isinstance(pv, Meter)
    assert pv.meter_type is MeterType.STORAGE
    assert [entry.state for entry in pv.registers] == ["actual", "total", "storage"]
    assert [entry.role for entry in pv.registers] == [
        EnergyRole.POWER,
        EnergyRole.ENERGY_TOTAL,
        EnergyRole.STORAGE_PERCENT,
    ]
    assert [entry.state_uuid for entry in pv.registers] == [
        pv.states[state] for state in ("actual", "total", "storage")
    ]

    grid = control_of_type(Meter, "Demo Grid Meter")
    assert isinstance(grid, Meter)
    assert grid.meter_type is MeterType.BIDIRECTIONAL
    assert [entry.state for entry in grid.registers] == [
        "actual",
        "total",
        "totalNeg",
        "storage",
        "totalDay",
        "totalWeek",
    ]
    roles = [entry.role for entry in grid.registers]
    assert roles[2] is EnergyRole.ENERGY_EXPORT
    assert roles[3] is EnergyRole.STORAGE_PERCENT
    assert roles[4] is EnergyRole.ENERGY_TOTAL


def test_meter_register_format_and_unit_come_from_the_documented_chain() -> None:
    """Format and unit per state, with the ``totalFormatNeg`` fallback chain [D §Meter 4360-4387]."""
    grid = control_of_type(Meter, "Demo Grid Meter")
    assert isinstance(grid, Meter)
    by_state = {entry.state: entry for entry in grid.registers}
    assert by_state["actual"].format == "%.3fkW"
    assert by_state["total"].format == "%.1fkWh"
    assert by_state["totalNeg"].format == "%.1fkWh"
    assert by_state["storage"].format == "%.0f%%"
    assert by_state["actual"].unit == "kW"
    assert by_state["total"].unit == "kWh"


def test_meter_format_falls_back_to_the_bare_default() -> None:
    """Missing format keys fall back along the documented chain to ``"%.1f"``."""
    assert DEFAULT_FORMAT == "%.1f"
    assert meter_format({"totalFormatNeg": "%.2fA"}, "totalNegYear") == "%.2fA"
    assert meter_format({"totalFormat": "%.2fB"}, "totalNeg") == "%.2fB"
    assert meter_format({}, "totalNeg") == DEFAULT_FORMAT
    assert meter_format({"totalFormat": "%.2fC"}, "totalMonth") == "%.2fC"
    assert meter_format({}, "total") == DEFAULT_FORMAT
    assert meter_format({"actualFormat": "%.4fD"}, "actual") == "%.4fD"
    assert meter_format({}, "actual") == DEFAULT_FORMAT
    assert meter_format({"storageFormat": "%.0f%%"}, "storage") == "%.0f%%"
    assert meter_format({}, "storage") == DEFAULT_FORMAT
    assert meter_format({"totalFormat": "%.1fE"}, "mysteryState") == DEFAULT_FORMAT


def test_meter_register_loop_finds_nothing_on_the_other_blocks() -> None:
    """EnergyManager, EnergyManager2, PowerUnit and Wallbox answer no meter registers [S pin]."""
    states = {state: f"uuid-{state}" for state in ("actual", "total", "totalNeg", "storage", "totalDay")}
    details = {"actualFormat": "%.3fkW", "totalFormat": "%.1fkWh"}
    for cls in (EnergyManager, EnergyManager2, PowerUnit, Wallbox, Wallbox2, WallboxManager, EnergyFlowMonitor):
        control = bare_control(cls, details=details, states=states)
        assert meter_registers(control) == ()


def test_wallbox_registers_are_exactly_actual_and_total() -> None:
    """A Wallbox Gen. 2 block carries the meter details "using actual + total" [D 6340-6342]."""
    box = bare_control(
        Wallbox2,
        details={"min": 2.0, "max": 22.0, "manager": "mgr-1", "modes": [{"id": 1, "name": "Eco"}, "junk"]},
        states={"actual": "s-actual", "total": "s-total", "limit": "s-limit"},
    )
    registers = box.registers()
    assert [entry.state for entry in registers] == ["actual", "total"]
    assert [entry.role for entry in registers] == [EnergyRole.POWER, EnergyRole.ENERGY_TOTAL]
    assert box.min_power == 2.0
    assert box.max_power == 22.0
    assert box.manager_uuid == "mgr-1"
    assert len(box.charge_modes) == 1
    session = box.session({"energy": 1.0})
    assert session is not None
    assert session.energy == 1.0
    assert box.session(None) is None
    assert isinstance(bare_control(Wallbox), Wallbox2)


def test_wallbox_details_defaults_are_no_information() -> None:
    """A block without details answers no numbers and no uuid — not zero, not the empty string."""
    box = bare_control(Wallbox)
    assert (box.min_power, box.max_power, box.manager_uuid) == (None, None, None)
    assert box.charge_modes == ()
    assert box.registers() == ()


def test_storage_meter_level_uses_the_block_scale() -> None:
    """``storageMax`` is the value that equals a full storage [D 4383-4385; LC-A.12-1 open]."""
    pv = control_of_type(Meter, "Demo PV Meter")
    assert isinstance(pv, Meter)
    assert pv.storage_max is None  # the house meter carries no storageMax detail
    assert pv.storage_level_percent(50) is None
    with_max = bare_control(Meter, details={"storageMax": 250})
    assert isinstance(with_max, Meter)
    assert with_max.storage_max == 250
    assert with_max.storage_level_percent(25) == pytest.approx(10.0)


# ---------------------------------------------------------------------------
# EnergyFlowMonitor / WallboxManager trees


def energy_flow_details() -> dict[str, Any]:
    """A two-level node tree in the shape the document describes."""
    return {
        "nodes": [
            {
                "uuid": "root-1",
                "nodeType": "Grid",
                "title": "Grid",
                "icon": "i",
                "actualEfmState": "gridActual",
                "ctrlUuid": "ctrl-1",
                "nodes": [
                    {"uuid": "child-1", "nodeType": "Production", "title": "PV"},
                    {"nodeType": "Load"},
                    "junk",
                ],
            },
            {"uuid": "root-2", "nodeType": "Group", "title": "House"},
            {"nodeType": "Load"},
        ]
    }


def test_energy_flow_tree_keeps_order_children_and_optional_keys() -> None:
    """Nodes keep their order; a node without a uuid cannot be addressed, so it is skipped."""
    monitor = bare_control(EnergyFlowMonitor, details=energy_flow_details())
    roots = monitor.nodes
    assert [node.uuid for node in roots] == ["root-1", "root-2"]
    grid = roots[0]
    assert grid.node_type is EnergyFlowNodeType.GRID
    assert (grid.title, grid.icon, grid.ctrl_uuid, grid.actual_efm_state) == ("Grid", "i", "ctrl-1", "gridActual")
    assert [child.uuid for child in grid.children] == ["child-1"]
    child = grid.children[0]
    assert child.node_type is EnergyFlowNodeType.PRODUCTION
    assert (child.ctrl_uuid, child.actual_efm_state) == (None, None)
    assert roots[1].node_type is EnergyFlowNodeType.GROUP
    assert bare_control(EnergyFlowMonitor).nodes == ()
    assert parse_energy_flow_nodes("junk") == ()
    assert parse_energy_flow_nodes([{"uuid": "x", "nodeType": "Later"}])[0].node_type is None


def test_node_lookup_searches_depth_first() -> None:
    """``node(uuid)`` finds a nested node and answers nothing for an unknown uuid."""
    monitor = bare_control(EnergyFlowMonitor, details=energy_flow_details())
    found = monitor.node("child-1")
    assert found == EnergyFlowNode(uuid="child-1", node_type=EnergyFlowNodeType.PRODUCTION, title="PV")
    root = monitor.node("root-2")
    assert root is not None
    assert root.uuid == "root-2"
    assert monitor.node("nope") is None
    # the documented *order*, not only the hit: with one uuid carried twice, the walk
    # takes the child of the first root before the next root [energy.md §EFM, "node(uuid)
    # searches depth-first"]
    doubled = bare_control(
        EnergyFlowMonitor,
        details={
            "nodes": [
                {
                    "uuid": "root-a",
                    "nodeType": "Group",
                    "nodes": [{"uuid": "twice", "title": "child of the first root"}],
                },
                {"uuid": "twice", "title": "second root"},
            ]
        },
    )
    hit = doubled.node("twice")
    assert hit is not None
    assert hit.title == "child of the first root"


def test_wallbox_manager_node_tree() -> None:
    """Groups carry the fuse budget; ``actualState``/``limitedByState`` are root-level only."""
    details = {
        "nodes": [
            {
                "uuid": "group-1",
                "nodeType": "Group",
                "title": "House fuse",
                "icon": "i",
                "fuse": 63.0,
                "actualState": "actual0",
                "limitedByState": "limitedBy0",
                "ctrlUuid": "ctrl-m",
                "nodes": [{"uuid": "wb-1", "nodeType": "Wallbox", "title": "Wallbox"}],
            },
            7,
            {"nodeType": "Wallbox"},
        ]
    }
    manager = bare_control(WallboxManager, details=details)
    (group,) = manager.nodes
    assert group.node_type == "Group"
    assert group.fuse_power == 63.0
    assert (group.actual_state, group.limited_by_state, group.ctrl_uuid) == ("actual0", "limitedBy0", "ctrl-m")
    assert [child.uuid for child in group.children] == ["wb-1"]
    assert group.children[0].fuse_power is None
    assert bare_control(WallboxManager).nodes == ()
    assert parse_wallbox_manager_nodes({"nope": 1}) == ()


# ---------------------------------------------------------------------------
# forecast blocks


def test_spot_price_forecasts_are_unix_seconds() -> None:
    """``getForecasts`` answers ``{u, v, s, e, planned?}`` with Unix stamps [D §Spot 5379-5391]."""
    payload: JsonValue = [
        {"u": "2025-08-24T22:00:00Z", "v": 0.123, "s": 1756072800, "e": 1756076400, "planned": False},
        {"u": "x", "v": 1},
        "junk",
    ]
    (forecast,) = parse_spot_forecasts(payload)
    assert isinstance(forecast, SpotForecast)
    assert forecast.id == "2025-08-24T22:00:00Z"
    assert forecast.value == pytest.approx(0.123)
    assert forecast.start == datetime(2025, 8, 24, 22, 0, tzinfo=UTC)
    assert forecast.end == datetime(2025, 8, 24, 23, 0, tzinfo=UTC)
    assert forecast.planned is False
    assert parse_spot_forecasts({"u": 1}) == ()
    assert parse_spot_forecasts("not json") == ()
    assert parse_spot_forecasts([{"u": "x", "v": 1, "s": "junk", "e": 1}]) == ()


def test_spot_price_optimizer_reads_its_price_format() -> None:
    """``details.format`` is display material; its unit token comes from the format parser."""
    optimizer = bare_control(SpotPriceOptimizer, details={"format": "%.3f€/kWh"})
    assert optimizer.price_format == "%.3f€/kWh"
    assert optimizer.price_unit == "€/kWh"
    assert optimizer.forecasts([]) == ()
    bare = bare_control(SpotPriceOptimizer)
    assert bare.price_format is None
    assert bare.price_unit is None


def test_pv_production_forecast_block_delegates() -> None:
    """The block's ``forecasts`` is the reply parser, with the three documented days."""
    block = bare_control(PVProductionForecast)
    days = block.forecasts({"today": [{"t": 1756072800, "v": 0.0}]})
    assert list(days) == ["today", "tomorrow", "after"]
    assert days["today"][0].energy_kwh == 0.0  # a grey-windless-day 0 kWh is a prediction
    assert days["after"] == ()  # no information for one day, while the reply itself stands
    assert dict(PVProductionForecast.forecasts(None)) == {}  # no reply at all


# ---------------------------------------------------------------------------
# LoadManager and the registry


def test_load_manager_definitions_and_mode() -> None:
    """``loads`` carries ``power`` and ``hasStatus``; idx 0 is the first load to lock."""
    manager = bare_control(
        LoadManager,
        details={
            "mode": 2,
            "loads": [
                {"id": 0, "name": "Car", "power": 11.0, "hasStatus": True},
                {"id": 1, "name": "Heat", "power": None, "hasStatus": False},
                {"name": "no id"},
            ],
        },
    )
    assert manager.mode == 2
    assert manager.load_definitions == ((0, "Car", 11.0, True), (1, "Heat", None, False))
    bare = bare_control(LoadManager)
    assert bare.mode is None
    assert bare.load_definitions == ()
    assert bare_control(LoadManager, details={"loads": 5}).load_definitions == ()


def test_every_energy_type_is_registered_including_the_wallbox_alias() -> None:
    """Both Wallbox spellings stay registered until one is observed dead [D vs O, LC-A.12-3]."""
    assert {cls.loxone_type for cls in TYPES} == {
        "Meter",
        "EnergyManager",
        "EnergyManager2",
        "PowerUnit",
        "Wallbox2",
        "Wallbox",
        "EnergyFlowMonitor",
        "SpotPriceOptimizer",
        "PVProductionForecast",
        "WallboxManager",
        "LoadManager",
    }


# ---------------------------------------------------------------------------
# property tests


@given(st.integers(min_value=0, max_value=2**63))
def test_load_manager_mask_round_trips_indices(mask: int) -> None:
    """Decoding a mask to indices and re-encoding it gives the mask back (bit base [I], LC-A.12-2)."""
    indices = load_manager_mask(mask)
    assert mask == sum(1 << index for index in indices)


@given(st.integers(min_value=0, max_value=2**16))
def test_power_unit_flags_and_fuse_outputs_split_a_mask(mask: int) -> None:
    """The flag and output views are disjoint reads of the same bit positions."""
    flags = {int(flag) for flag in device_info_flags(mask)}
    outputs = fuse_outputs(mask)
    assert flags <= outputs
    assert flags <= {1, 2, 3, 4, 5, 6, 7, 8, 9, 10}
    assert outputs == frozenset(range(1, mask.bit_length() + 1)) & outputs
    assert sum(1 << (bit - 1) for bit in outputs) == mask


@given(mask=st.integers(min_value=-(2**40), max_value=2**40))
def test_mask_readers_answer_a_subset_of_the_documented_bits(mask: int) -> None:
    """A negative or oversized mask answers the empty set, never a guessed bit [S]."""
    flags = device_info_flags(mask)
    assert flags <= frozenset(PowerUnitFlag)
    assert all(bit >= 0 for bit in fuse_outputs(mask))
    assert all(bit >= 0 for bit in load_manager_mask(mask))
    if mask < 0:
        assert flags == frozenset()


@given(
    node_type=st.sampled_from(list(EnergyFlowNodeType)),
    actual=st.one_of(st.none(), st.floats(min_value=-1e6, max_value=1e6, allow_nan=False)),
)
def test_flow_kind_is_always_a_documented_word_or_none(node_type: EnergyFlowNodeType, actual: float | None) -> None:
    """Every node type and value answers a documented direction word, or nothing."""
    kind = flow_kind(node_type, actual)
    assert kind is None or isinstance(kind, FlowKind)
    if node_type is EnergyFlowNodeType.GROUP or actual is None or actual == 0:
        assert kind is None
    else:
        positive = flow_kind(node_type, abs(actual) or 1.0)
        negative = flow_kind(node_type, -(abs(actual) or 1.0))
        assert positive is not None
        assert negative is not None
        assert positive is not negative


@given(payload=st.one_of(st.none(), st.booleans(), st.integers(), st.text(max_size=40), json_values()))
def test_payload_readers_decode_to_no_information_instead_of_raising(payload: JsonValue) -> None:
    """A corrupt stream never crashes a consumer: the parsers answer empty results [S]."""
    assert isinstance(parse_energy_manager_loads(payload), tuple)
    assert isinstance(parse_energy_manager2_loads(payload), tuple)
    assert isinstance(parse_spot_forecasts(payload), tuple)
    assert isinstance(parse_pv_forecasts(payload), dict)
    session = parse_wallbox_session(payload)
    assert session is None or session.price != NO_PRICE_SENTINEL


@given(view=st.text(max_size=12), node_uuids=st.lists(st.text(min_size=1, max_size=8), min_size=1, max_size=4))
def test_view_enumeration_refuses_everything_undocumented(view: str, node_uuids: list[str]) -> None:
    """A builder either returns a final action segment or refuses with one word [README §Arguments]."""
    if view in EFM_VIEWS:
        assert node_value_command(view, node_uuids) == f"getNodeValue/{view}/{';'.join(node_uuids)}"
    else:
        with pytest.raises(LoxoneArgumentError) as caught:
            node_value_command(view, node_uuids)
        assert caught.value.reason == "argument_out_of_range"


@given(
    storage=st.one_of(st.none(), st.floats(min_value=-1e3, max_value=1e3, allow_nan=False)),
    storage_max=st.floats(allow_nan=False),
)
def test_storage_percent_is_only_defined_with_a_positive_scale(storage: float | None, storage_max: float) -> None:
    """The percentage is undefined without a scale, and never clamped with one."""
    percent = storage_percent(storage, storage_max)
    if storage is None or storage_max == 0:
        assert percent is None
    else:
        assert percent == pytest.approx(storage / storage_max * 100)


def test_energy_modules_register_through_types_only() -> None:
    """The registry hook this lane owns is ``TYPES`` — no other lane's file is edited."""
    assert all(issubclass(cls, Control) for cls in TYPES)
    assert Meter.loxone_type == "Meter"


# ---------------------------------------------------------------------------
# absence and degradation pins (the readers' remaining edges)


def test_a_text_reader_renders_a_number_and_drops_a_container() -> None:
    """Display text is display text: a number spells itself, a container is absence [S]."""
    assert meter_format({"actualFormat": 21}, "actual") == "21"
    assert meter_format({"actualFormat": ["%"]}, "actual") == DEFAULT_FORMAT
    assert meter_format({"actualFormat": {"a": 1}}, "actual") == DEFAULT_FORMAT
    assert parse_energy_manager2_loads([{"uuid": "n", "name": 3}])[0].name == "3"
    assert parse_energy_manager2_loads([{"uuid": "n", "name": None}])[0].name == ""


def test_a_session_price_survives_and_an_uncalendared_stamp_is_dropped() -> None:
    """A real price is a price; a stamp no calendar can hold is no stamp [S]."""
    session = parse_wallbox_session({"price": 0.42, "connect": 1_735_689_600, "start": 1e18, "user": "driver"})
    assert session is not None
    assert session.price == 0.42
    assert session.connect == datetime(2025, 1, 1, tzinfo=UTC)
    assert session.start is None
    assert session.user == "driver"
    priced = parse_wallbox_session({"price": NO_PRICE_SENTINEL, "energy": 3.5})
    assert priced is not None
    assert priced.price is None
    assert priced.energy == 3.5


def test_unusable_entries_are_skipped_in_every_load_table() -> None:
    """One unusable entry never aborts a table, in either load list [S]."""
    assert [load.id for load in parse_energy_manager_loads([{"id": 1}, "junk", 5, {"no": "id"}])] == [1]
    assert [load.uuid for load in parse_energy_manager2_loads([{"uuid": "n"}, None, "junk", {"no": "uuid"}])] == ["n"]
    manager = bare_control(
        LoadManager,
        details={"loads": [{"id": 2, "name": "boiler", "power": 3.5, "hasStatus": 1}, None, "junk", {"name": "no id"}]},
    )
    assert manager.load_definitions == ((2, "boiler", 3.5, True),)
    assert bare_control(LoadManager, details={"loads": "not a list"}).load_definitions == ()


def test_a_blank_node_type_names_no_flow_kind() -> None:
    """An empty or non-text ``nodeType`` is *no kind*, not a guessed one [S]."""
    (node,) = parse_energy_flow_nodes([{"uuid": "n-1", "nodeType": "", "title": "M"}])
    assert node.node_type is None
    assert node.title == "M"
    assert flow_kind("", 3.0) is None
    assert flow_kind(EnergyFlowNodeType.GROUP, 3.0) is None


def test_the_energy_manager_load_detail_skips_unusable_entries() -> None:
    """The configured-load detail is a list of objects; anything else is skipped [S]."""
    manager = bare_control(
        EnergyManager,
        details={"loads": [{"id": 1, "name": "dishwasher", "minOnTime": 300}, "junk", None, {"name": "no id"}]},
    )
    assert manager.load_definitions == ((1, "dishwasher", 300),)
    assert bare_control(EnergyManager, details={"loads": {}}).load_definitions == ()


def test_payload_values_of_any_json_shape_are_read_or_dropped() -> None:
    """A payload value of any JSON type is read as a number or dropped — never guessed."""
    assert parse_energy_manager_loads([{"id": "3"}, {"id": 4.0}, {"id": 2.5}, {"id": [4]}]) == (
        ManagedLoad(id=3),
        ManagedLoad(id=4),
    )
    session = parse_wallbox_session({"energy": "", "power": [1], "connect": "  ", "start": "750"})
    assert session is not None
    assert session.energy is None  # an empty text value is no number
    assert session.power is None  # a container is no number
    assert session.connect is None
    assert session.start is not None  # "750" is the number 750 [README rule 4]
