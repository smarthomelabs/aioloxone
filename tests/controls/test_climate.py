"""WP-A.11 climate semantics: IRCv2, legacy IRC, AcControl, ClimateController(US).

Literal, parametrised expectations only: every expected command string is
written out, so a change in a builder fails a test instead of matching itself.
Provenance of each rule is in ``src/aioloxone/controls/climate.py``; the tests
below pin the behaviour the Home Assistant mapping (B.9) relies on.
"""

from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from aioloxone.controls.climate import (
    OVERRIDE_REASON_UNKNOWN,
    OVERRIDE_UNTIL_OPEN,
    TEMPERATURE_STEP,
    AcControl,
    AcControlMode,
    ActiveMode,
    ActiveState,
    CapabilityBits,
    ClimateAction,
    ClimateController,
    ClimateControllerUS,
    ClimateMode,
    ClimateTargetState,
    IRoomController,
    IRoomControllerV2,
    LegacyRoomMode,
    OperatingMode,
    ac_action,
    ac_climate_mode,
    active_state_from_raw,
    capability_modes,
    format_temperature,
    named_mode_id,
    named_mode_name,
    override_command,
    override_reason,
    packed_custom_temperature,
    parse_named_modes,
    parse_override_entries,
    schedule_preset_commands,
    set_temperature_plan,
    step_temperature_command,
    stop_override_command,
    temperature_unit,
    unpack_custom_temperature,
)
from aioloxone.structure import Structure, parse_structure
from aioloxone.structure.model import Control, MsInfo
from aioloxone.structure.units import TemperatureUnit

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def load(*parts: str) -> dict[str, Any]:
    """A freshly loaded copy of one synthetic fixture (no project data, rule 2)."""
    payload = json.loads((FIXTURES.joinpath(*parts)).read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def by_suffix(controls: dict[str, Control], suffix: str) -> Control:
    """Pick a control of the A.11 fixture by its last uuid group (``"0001"``)."""
    matches = [control for uuid, control in controls.items() if uuid.endswith(suffix)]
    assert len(matches) == 1, f"{suffix} matched {len(matches)} controls"
    return matches[0]


@pytest.fixture(scope="session")
def a11_structure() -> Structure:
    return parse_structure(load("controls", "A.11.json"))


@pytest.fixture(scope="session")
def fork_structure() -> Structure:
    """The A.8 fixture, parsed with the A.11 classes registered."""
    return parse_structure(load("structure", "fork-synthetic.json"))


@pytest.fixture(scope="session")
def ircv2(a11_structure: Structure) -> IRoomControllerV2:
    """Dual (heating + cooling) IRCv2 with the documented details."""
    control = by_suffix(dict(a11_structure.all_controls), "0001")
    assert isinstance(control, IRoomControllerV2)
    return control


@pytest.fixture(scope="session")
def ircv2_heat_only(a11_structure: Structure) -> IRoomControllerV2:
    """Heat-only IRCv2 with a single comfort temperature and the co2/fan states."""
    control = by_suffix(dict(a11_structure.all_controls), "0003")
    assert isinstance(control, IRoomControllerV2)
    return control


@pytest.fixture(scope="session")
def ac_unit(a11_structure: Structure) -> AcControl:
    control = by_suffix(dict(a11_structure.all_controls), "0004")
    assert isinstance(control, AcControl)
    return control


@pytest.fixture(scope="session")
def ac_unit_minimal(a11_structure: Structure) -> AcControl:
    control = by_suffix(dict(a11_structure.all_controls), "0005")
    assert isinstance(control, AcControl)
    return control


@pytest.fixture(scope="session")
def climate_controller(a11_structure: Structure) -> ClimateController:
    control = by_suffix(dict(a11_structure.all_controls), "0008")
    assert isinstance(control, ClimateController)
    return control


@pytest.fixture(scope="session")
def hvac_controller(a11_structure: Structure) -> ClimateControllerUS:
    control = by_suffix(dict(a11_structure.all_controls), "0009")
    assert isinstance(control, ClimateControllerUS)
    return control


@pytest.fixture(scope="session")
def legacy_irc(a11_structure: Structure) -> IRoomController:
    control = by_suffix(dict(a11_structure.all_controls), "000a")
    assert isinstance(control, IRoomController)
    return control


@pytest.fixture(scope="session")
def bare_legacy_irc() -> IRoomController:
    """A v1 controller with nothing filled in: every optional read is ``None``."""
    return IRoomController(uuid="a1100000-0000-4000-8000-00000000000000fe")


# ---------------------------------------------------------------------------
# Structure mapping
# ---------------------------------------------------------------------------


def test_a8_fixture_climate_types_map_to_a11_classes(fork_structure: Structure) -> None:
    """Every climate type the A.8 fixture carries parses as its A.11 class."""
    expected = {
        "IRoomControllerV2": IRoomControllerV2,
        "IRoomController": IRoomController,
        "AcControl": AcControl,
        "ClimateController": ClimateController,
    }
    seen: set[str] = set()
    for control in fork_structure.all_controls.values():
        cls = expected.get(control.type)
        if cls is None:
            continue
        seen.add(control.type)
        assert isinstance(control, cls), control.type
    assert seen == set(expected)


def test_a11_overlay_maps_every_documented_type(a11_structure: Structure) -> None:
    """The overlay's types (including the daytimer sub-controls) are typed."""
    types = {control.type: type(control) for control in a11_structure.all_controls.values()}
    assert types["IRoomControllerV2"] is IRoomControllerV2
    assert types["AcControl"] is AcControl
    assert types["ClimateController"] is ClimateController
    assert types["ClimateControllerUS"] is ClimateControllerUS
    assert types["IRoomController"] is IRoomController


def test_missing_optional_states_are_none(ircv2: IRoomControllerV2) -> None:
    """A control without co2/humidity/fan reports ``None``, not a KeyError [O]."""
    states = ircv2.typed_states
    assert states.co2 is None
    assert states.humidity_actual is None
    assert states.fan is None
    assert states.vent_mode is None
    assert states.co2_target is None
    # comfortTemperatureCool is a 12.1 addition: older files simply lack it.
    assert states.comfort_temperature_cool is not None


def test_documented_optional_states_are_mapped(ircv2_heat_only: IRoomControllerV2) -> None:
    states = ircv2_heat_only.typed_states
    assert states.co2 == "a1100003-0000-4000-8000-0000000000000006"
    assert states.humidity_actual == "a1100003-0000-4000-8000-0000000000000007"
    assert states.fan == "a1100003-0000-4000-8000-0000000000000008"
    assert states.vent_mode == "a1100003-0000-4000-8000-0000000000000009"
    assert states.co2_target == "a1100003-0000-4000-8000-000000000000000a"


def test_typed_details_of_a_dual_controller(ircv2: IRoomControllerV2) -> None:
    details = ircv2.typed_details
    assert details.format == "%.1f °C"
    assert details.possible_capabilities is CapabilityBits.ACTIVE_HEAT | CapabilityBits.ACTIVE_COOL
    assert details.connected_inputs == 5
    assert details.single_comfort_temperature is False
    assert details.timer_modes[0].id == 0
    assert named_mode_name(details.timer_modes, 1) == "Here"
    assert named_mode_id(details.timer_modes, "Frost protect") == 2
    assert details.linked_ac_controls == ("a1100000-0000-4000-8000-0000000000000004",)
    assert details.linked_fancoils[0]["fanspeedSteps"] == 4
    assert details.sources[0].name == "A11 Input Source"
    assert ircv2.range_possible is True


def test_typed_details_of_a_heat_only_controller(ircv2_heat_only: IRoomControllerV2) -> None:
    details = ircv2_heat_only.typed_details
    assert details.possible_capabilities is CapabilityBits.ACTIVE_HEAT
    assert details.single_comfort_temperature is True
    assert details.timer_modes == ()
    assert details.sources == ()
    assert details.linked_ac_controls == ()
    assert details.linked_fancoils == ()
    assert details.connected_inputs is None
    assert ircv2_heat_only.range_possible is False


# ---------------------------------------------------------------------------
# Temperature formatting and the unit rule
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (21.5, "21.5"),
        (22.0, "22"),
        (0.5, "0.5"),
        (-5.5, "-5.5"),
        (21.500000000000004, "21.5"),
        (0.1 + 0.2, "0.3"),
        (18.0, "18"),
    ],
)
def test_format_temperature_never_carries_float_noise(value: float, expected: str) -> None:
    """The fork interpolated the float, so a computed target reached the wire noisy."""
    assert format_temperature(value) == expected


@pytest.mark.parametrize(
    ("lox_format", "temp_unit", "expected"),
    [
        ("%.1f°C", TemperatureUnit.CELSIUS, TemperatureUnit.CELSIUS),
        ("%.1f°C", TemperatureUnit.FAHRENHEIT, TemperatureUnit.CELSIUS),
        ("%.1f°F", TemperatureUnit.CELSIUS, TemperatureUnit.FAHRENHEIT),
        ("%.1f°F", TemperatureUnit.FAHRENHEIT, TemperatureUnit.FAHRENHEIT),
        ("%.1f°C Fußboden", TemperatureUnit.FAHRENHEIT, TemperatureUnit.CELSIUS),
        ("%.1f°", TemperatureUnit.CELSIUS, TemperatureUnit.CELSIUS),
        ("%.1f°", TemperatureUnit.FAHRENHEIT, TemperatureUnit.FAHRENHEIT),
        ("%.1f", TemperatureUnit.FAHRENHEIT, TemperatureUnit.FAHRENHEIT),
        ("", TemperatureUnit.FAHRENHEIT, TemperatureUnit.FAHRENHEIT),
        ("", TemperatureUnit.CELSIUS, TemperatureUnit.CELSIUS),
        (None, TemperatureUnit.FAHRENHEIT, TemperatureUnit.FAHRENHEIT),
        ("%.1f°Fahrenheit", TemperatureUnit.CELSIUS, TemperatureUnit.CELSIUS),
    ],
)
def test_temperature_unit_from_whole_tokens_then_ms_info(
    lox_format: str | None, temp_unit: TemperatureUnit, expected: TemperatureUnit
) -> None:
    """Whole unit tokens decide; a bare ``°``/empty format falls back to msInfo [D]."""
    assert temperature_unit(lox_format, MsInfo(temp_unit=temp_unit)) is expected


def test_temperature_unit_without_ms_info_is_celsius() -> None:
    assert temperature_unit("%.1f°", None) is TemperatureUnit.CELSIUS
    assert temperature_unit("", None) is TemperatureUnit.CELSIUS


def test_control_unit_prefers_its_own_format(ircv2: IRoomControllerV2, ircv2_heat_only: IRoomControllerV2) -> None:
    """``details.format`` wins; a bare ``°`` follows the Miniserver [D]."""
    fahrenheit = MsInfo(temp_unit=TemperatureUnit.FAHRENHEIT)
    assert ircv2.temperature_unit(MsInfo(temp_unit=TemperatureUnit.FAHRENHEIT)) is TemperatureUnit.CELSIUS
    assert ircv2_heat_only.temperature_unit(MsInfo()) is TemperatureUnit.CELSIUS
    assert ircv2_heat_only.temperature_unit(fahrenheit) is TemperatureUnit.FAHRENHEIT
    assert ircv2_heat_only.temperature_unit() is TemperatureUnit.CELSIUS


# ---------------------------------------------------------------------------
# Packed custom temperatures (IRCv2 schedule entries and manual overrides)
# ---------------------------------------------------------------------------


def test_packed_custom_temperature_matches_the_document_example() -> None:
    """[D] 22.5 °C with heating only is the document's own example: 57 648."""
    assert packed_custom_temperature(22.5, heating=True, cooling=False) == 57648


@pytest.mark.parametrize(
    ("raw", "temperature", "heating", "cooling"),
    [
        (57648, 22.5, True, False),
        (55152, 21.5, True, True),
        (66640, 26.0, False, True),
        (112, 0.0, True, True),
    ],
)
def test_unpack_custom_temperature_decodes_flags_and_temperature(
    raw: int,
    temperature: float,
    heating: bool,  # noqa: FBT001 - pytest parametrisation
    cooling: bool,  # noqa: FBT001 - pytest parametrisation
) -> None:
    decoded = unpack_custom_temperature(raw)
    assert decoded.is_custom is True
    assert decoded.temperature == temperature
    assert decoded.heating_allowed is heating
    assert decoded.cooling_allowed is cooling


@pytest.mark.parametrize("raw", [0, 1, 2, 3, 4, 9])
def test_plain_mode_values_are_not_custom_temperatures(raw: int) -> None:
    decoded = unpack_custom_temperature(raw)
    assert decoded.is_custom is False
    assert decoded.temperature is None
    assert decoded.mode == raw


@pytest.mark.parametrize(
    "temperature",
    [-18.5, -0.5, 0.0, 0.1, 5.5, 21.5, 22.5, 31.0, 68.0, 74.3],
)
@pytest.mark.parametrize(("heating", "cooling"), [(True, False), (False, True), (True, True)])
def test_packed_custom_temperature_round_trips(
    temperature: float,
    heating: bool,  # noqa: FBT001 - pytest parametrisation
    cooling: bool,  # noqa: FBT001 - pytest parametrisation
) -> None:
    """Round trip, including the negative values a °F project below zero carries."""
    packed = packed_custom_temperature(temperature, heating=heating, cooling=cooling)
    assert 0 <= packed <= 0xFFFFFFFF
    decoded = unpack_custom_temperature(packed)
    assert decoded.temperature == pytest.approx(temperature)
    assert decoded.heating_allowed is heating
    assert decoded.cooling_allowed is cooling


def test_packing_is_twice_a_hundred_per_degree_not_two_hundred() -> None:
    """A temperature of 1 °C is 2560 above the flag byte (the fork's x2560)."""
    assert packed_custom_temperature(1.0, heating=True, cooling=True) - 112 == 2560


def test_unpack_of_the_document_wire_value_arrives_as_a_double() -> None:
    """The wire value is a double: ``57648.0`` decodes like the int [D]."""
    assert unpack_custom_temperature(57648.0).temperature == 22.5


# ---------------------------------------------------------------------------
# activeMode / operatingMode / capabilities
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "mode"),
    [
        (0, ActiveMode.ECONOMY),
        (1, ActiveMode.COMFORT),
        (2, ActiveMode.BUILDING_PROTECT),
        (3, ActiveMode.MANUAL),
        (4, ActiveMode.OFF),
        (5, None),
        (14, None),
        (111, None),
    ],
)
def test_active_state_below_the_packed_range_is_a_mode_or_unknown(raw: int, mode: ActiveMode | None) -> None:
    state = active_state_from_raw(raw)
    assert state.mode is mode
    assert state.custom is None
    assert state.is_known is (mode is not None)


@pytest.mark.parametrize("raw", [112, 113, 57648, 4294967295])
def test_active_state_at_and_above_112_is_a_custom_temperature(raw: int) -> None:
    """The fork's ``fixed``/``fixed_dynamic`` labels are a packed value [D, X fork]."""
    state = active_state_from_raw(raw)
    assert state.mode is None
    assert state.custom is not None
    assert state.is_known is True


def test_active_state_flags_come_from_the_packed_byte() -> None:
    state = active_state_from_raw(packed_custom_temperature(23.0, heating=False, cooling=True))
    assert state.custom is not None
    assert state.custom.temperature == 23.0
    assert state.custom.cooling_allowed is True
    assert state.custom.heating_allowed is False


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (-1, OperatingMode.OFF),
        (0, OperatingMode.AUTO_HEAT_COOL),
        (1, OperatingMode.AUTO_HEAT),
        (2, OperatingMode.AUTO_COOL),
        (3, OperatingMode.MANUAL_HEAT_COOL),
        (4, OperatingMode.MANUAL_HEAT),
        (5, OperatingMode.MANUAL_COOL),
        (6, None),
        (-2, None),
        ("0", None),
        (True, None),
        (None, None),
    ],
)
def test_operating_mode_from_code_is_tolerant(code: object, expected: OperatingMode | None) -> None:
    assert OperatingMode.from_code(code) is expected


@pytest.mark.parametrize(
    ("mode", "climate_mode"),
    [
        (OperatingMode.OFF, ClimateMode.OFF),
        (OperatingMode.AUTO_HEAT_COOL, ClimateMode.AUTO),
        (OperatingMode.AUTO_HEAT, ClimateMode.AUTO),
        (OperatingMode.AUTO_COOL, ClimateMode.AUTO),
        (OperatingMode.MANUAL_HEAT_COOL, ClimateMode.HEAT_COOL),
        (OperatingMode.MANUAL_HEAT, ClimateMode.HEAT),
        (OperatingMode.MANUAL_COOL, ClimateMode.COOL),
    ],
)
def test_operating_mode_to_neutral_climate_mode(mode: OperatingMode, climate_mode: ClimateMode) -> None:
    assert mode.climate_mode is climate_mode


@pytest.mark.parametrize(
    ("bits", "expected"),
    [
        (0, (ClimateMode.AUTO, ClimateMode.OFF)),
        (1, (ClimateMode.AUTO, ClimateMode.OFF, ClimateMode.HEAT)),
        (2, (ClimateMode.AUTO, ClimateMode.OFF, ClimateMode.COOL)),
        (3, (ClimateMode.AUTO, ClimateMode.OFF, ClimateMode.HEAT, ClimateMode.COOL, ClimateMode.HEAT_COOL)),
        (33, (ClimateMode.AUTO, ClimateMode.OFF, ClimateMode.HEAT)),
        (34, (ClimateMode.AUTO, ClimateMode.OFF, ClimateMode.COOL)),
        (35, (ClimateMode.AUTO, ClimateMode.OFF, ClimateMode.HEAT, ClimateMode.COOL, ClimateMode.HEAT_COOL)),
        (None, (ClimateMode.AUTO, ClimateMode.OFF, ClimateMode.HEAT, ClimateMode.COOL, ClimateMode.HEAT_COOL)),
        ("nonsense", (ClimateMode.AUTO, ClimateMode.OFF, ClimateMode.HEAT, ClimateMode.COOL, ClimateMode.HEAT_COOL)),
    ],
)
def test_capability_modes_from_the_bitmask(bits: object, expected: tuple[ClimateMode, ...]) -> None:
    """Bit 1 = active heat, bit 2 = active cooling; both offer a range [D]."""
    assert capability_modes(bits) == expected


def test_capability_modes_without_range_capability() -> None:
    """SingleComfortTemperature means one number, so no heat_cool [D]."""
    assert capability_modes(3, range_allowed=False) == (
        ClimateMode.AUTO,
        ClimateMode.OFF,
        ClimateMode.HEAT,
        ClimateMode.COOL,
    )


# ---------------------------------------------------------------------------
# Override reasons and override entries
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "slug"),
    [
        (0, "none"),
        (1, "presence"),
        (2, "window_open"),
        (3, "comfort_override"),
        (4, "eco_override"),
        (5, "eco_plus_override"),
        (6, "prepare_heat_up"),
        (7, "prepare_cool_down"),
        (8, "overridden_by_source"),
        (9, "cooling_forbidden"),
        (10, "heating_forbidden"),
        (11, "manual"),
        (12, "no_cooling_available"),
        (13, "no_heating_available"),
        (14, "low_request"),
        (15, "pause_timer"),
        (16, "different_mode"),
        (17, "load_shedding"),
        (18, "locked"),
        (19, "device_offline"),
        (20, "different_mode_than_central"),
        (21, OVERRIDE_REASON_UNKNOWN),
        (-1, OVERRIDE_REASON_UNKNOWN),
        ("11", "manual"),
        ("", OVERRIDE_REASON_UNKNOWN),
        (None, OVERRIDE_REASON_UNKNOWN),
        (1.5, OVERRIDE_REASON_UNKNOWN),
    ],
)
def test_override_reason_codes(code: object, slug: str) -> None:
    """0-20 are the v17 ``overrideEntries.reason`` table; anything else is unknown [D]."""
    assert override_reason(code) == slug


def test_override_entries_decode_the_documented_shape() -> None:
    raw = (
        '[{"start":500000000,"end":0,"reason":11,"level":-1,"severity":-1,"source":"A11 Input Source","isTimer":true}]'
    )
    (entry,) = parse_override_entries(raw)
    assert entry.start == 500000000
    assert entry.end == 0
    assert entry.reason_code == 11
    assert entry.reason == "manual"
    assert entry.level == -1
    assert entry.severity == -1
    assert entry.source == "A11 Input Source"
    assert entry.is_timer is True


def test_override_entries_are_tolerant_of_a_firmware_we_do_not_know() -> None:
    assert parse_override_entries([]) == ()
    assert parse_override_entries(None) == ()
    assert parse_override_entries("not json") == ()
    assert parse_override_entries({"start": 1}) == ()
    (entry,) = parse_override_entries([{"reason": 99}, "junk", 3])
    assert entry.reason == OVERRIDE_REASON_UNKNOWN
    assert entry.reason_code == 99
    assert entry.source is None
    assert entry.is_timer is None
    assert entry.level is None


# ---------------------------------------------------------------------------
# The override command builder
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode_id", "until", "temp", "expected"),
    [
        (2, None, None, "override/2"),
        ("2", None, None, "override/2"),
        (2, 500000600, None, "override/2/500000600"),
        (2, 0, None, "override/2/0"),
        (2, None, 21.5, f"override/2/{OVERRIDE_UNTIL_OPEN}/21.5"),
        (2, 500000600, 21.5, "override/2/500000600/21.5"),
        (2, 500000600, 22.0, "override/2/500000600/22"),
        (57648, None, 22.5, f"override/57648/{OVERRIDE_UNTIL_OPEN}/22.5"),
    ],
)
def test_override_command_argument_order(
    mode_id: int | str, until: int | None, temp: float | None, expected: str
) -> None:
    """``override/{modeId}/[{until}]/[{temp}]`` — the documented order, ints as ints [D]."""
    assert override_command(mode_id, until, temp) == expected


def test_override_command_never_puts_a_temperature_in_the_until_slot() -> None:
    """The fork's ``override/{temp*2560+112}/{temp}`` is what this replaces [O fork]."""
    command = override_command(3, temp=21.5)
    assert not command.startswith("override/55132")
    assert command.split("/")[2] == OVERRIDE_UNTIL_OPEN
    assert "0.5000000" not in command


def test_ircv2_override_command_matches_the_helper(ircv2: IRoomControllerV2) -> None:
    assert ircv2.override_command(1, 500000600) == "override/1/500000600"
    assert ircv2.command_stop_override() == stop_override_command() == "stopOverride"


# ---------------------------------------------------------------------------
# "Back to the schedule" preset
# ---------------------------------------------------------------------------


def test_schedule_preset_stops_the_timer_while_an_override_runs() -> None:
    assert schedule_preset_commands(is_overridden=True, operating_mode=OperatingMode.AUTO_HEAT_COOL) == (
        "stopOverride",
    )


@pytest.mark.parametrize(
    "operating_mode",
    [None, OperatingMode.AUTO_HEAT, OperatingMode.MANUAL_HEAT],
)
def test_schedule_preset_goes_back_to_automatic_when_nothing_overrides(
    operating_mode: OperatingMode | None,
) -> None:
    assert schedule_preset_commands(is_overridden=False, operating_mode=operating_mode) == ("setOperatingMode/0",)


def test_schedule_preset_is_also_the_way_out_of_a_non_timer_override_reason() -> None:
    """``overrideReason`` 1/2 are presence/window, not timers — LC-A.11-5 [I]."""
    assert schedule_preset_commands(is_overridden=True, operating_mode=None) == ("setOperatingMode/0",)


# ---------------------------------------------------------------------------
# set_temperature_plan (the fork's complexity-21 function, as rules)
# ---------------------------------------------------------------------------


def dual_state(  # noqa: PLR0913 - the whole reported state of one controller, as keywords
    *,
    operating_mode: OperatingMode = OperatingMode.AUTO_HEAT_COOL,
    active_mode: ActiveMode | None = ActiveMode.COMFORT,
    custom: bool = False,
    range_possible: bool = True,
    comfort: float | None = 21.5,
    comfort_cool: float | None = 24.5,
    frost: float | None = 8.0,
    heat_protect: float | None = 30.0,
) -> ClimateTargetState:
    if custom:
        active = ActiveState(
            mode=None,
            custom=unpack_custom_temperature(packed_custom_temperature(20.0, heating=True, cooling=True)),
        )
    else:
        active = ActiveState(mode=active_mode, custom=None)
    return ClimateTargetState(
        operating_mode=operating_mode,
        active_state=active,
        range_possible=range_possible,
        comfort_temperature=comfort,
        comfort_temperature_cool=comfort_cool,
        frost_protect_temperature=frost,
        heat_protect_temperature=heat_protect,
        absent_min_offset=5.0,
        absent_max_offset=5.0,
    )


def test_plan_single_target_in_a_manual_situation() -> None:
    plan = set_temperature_plan(dual_state(active_mode=ActiveMode.MANUAL), target=21.5)
    assert plan == ("setManualTemperature/21.5",)


@pytest.mark.parametrize("operating_mode", [OperatingMode.MANUAL_HEAT, OperatingMode.MANUAL_COOL])
def test_plan_manual_operating_mode_sets_one_number(operating_mode: OperatingMode) -> None:
    plan = set_temperature_plan(dual_state(operating_mode=operating_mode, active_mode=None), target_low=19.0)
    assert plan == ("setManualTemperature/19",)


def test_plan_dual_manual_without_range_capability_sets_one_number() -> None:
    """``SingleComfortTemperature`` hardware gets one number, not a range [D]."""
    plan = set_temperature_plan(
        dual_state(operating_mode=OperatingMode.MANUAL_HEAT_COOL, active_mode=None, range_possible=False),
        target_low=19.0,
        target_high=25.0,
    )
    assert plan == ("setManualTemperature/19",)


def test_plan_packed_custom_target_sends_an_override() -> None:
    plan = set_temperature_plan(dual_state(custom=True), target=22.5)
    packed = packed_custom_temperature(22.5, heating=True, cooling=True)
    assert plan == (f"override/{packed}/{OVERRIDE_UNTIL_OPEN}/22.5",)


def test_plan_manual_without_a_target_is_empty() -> None:
    assert set_temperature_plan(dual_state(active_mode=ActiveMode.MANUAL)) == ()


def test_plan_comfort_window_moves_both_comfort_temperatures() -> None:
    plan = set_temperature_plan(dual_state(), target_low=22.0, target_high=25.0)
    assert plan == ("setComfortTemperatureCool/25", "setComfortTemperature/22")


def test_plan_comfort_window_skips_an_unchanged_side() -> None:
    plan = set_temperature_plan(dual_state(), target_low=21.5, target_high=25.0)
    assert plan == ("setComfortTemperatureCool/25",)


def test_plan_economy_mode_moves_the_absent_offsets() -> None:
    """The absent values are *offsets*, so the plan subtracts [D, X fork]."""
    plan = set_temperature_plan(dual_state(active_mode=ActiveMode.ECONOMY), target_low=18.5, target_high=27.5)
    assert plan == ("setAbsentMaxTemperature/3", "setAbsentMinTemperature/3")


def test_plan_economy_skips_an_offset_that_already_matches() -> None:
    state = replace(dual_state(active_mode=ActiveMode.ECONOMY), absent_min_offset=3.0, absent_max_offset=3.0)
    assert set_temperature_plan(state, target_low=18.5, target_high=27.5) == ()


def test_plan_economy_offsets_never_drop_below_the_step() -> None:
    plan = set_temperature_plan(dual_state(active_mode=ActiveMode.ECONOMY), target_low=21.4, target_high=24.6)
    assert plan == (
        f"setAbsentMaxTemperature/{TEMPERATURE_STEP}",
        f"setAbsentMinTemperature/{TEMPERATURE_STEP}",
    )


def test_plan_building_protection_uses_the_eco_plus_commands() -> None:
    """``setecoplusmin/maxtemperature`` come from the Config table [R] — LC-A.11-7."""
    plan = set_temperature_plan(dual_state(active_mode=ActiveMode.BUILDING_PROTECT), target_low=9.5, target_high=29.0)
    assert plan == ("setecoplusmaxtemperature/29", "setecoplusmintemperature/9.5")


def test_plan_building_protection_low_compares_against_frost_protect() -> None:
    """PC-02 [X fork]: the low side used the cooling comfort name and raised ``NameError``."""
    plan = set_temperature_plan(dual_state(active_mode=ActiveMode.BUILDING_PROTECT), target_low=8.0)
    assert plan == ()


def test_plan_single_target_adopts_the_comfort_temperature() -> None:
    """Outside a range-capable automatic/manual mode: absolute, not an offset (upstream #530)."""
    plan = set_temperature_plan(
        dual_state(operating_mode=OperatingMode.AUTO_HEAT, range_possible=False),
        target=22.5,
    )
    assert plan == ("setComfortModeTemp/22.5",)


def test_plan_without_any_target_is_empty() -> None:
    assert set_temperature_plan(dual_state()) == ()


def test_plan_manual_heat_only_controller_moves_the_single_comfort_temperature(
    ircv2_heat_only: IRoomControllerV2,
) -> None:
    state = dual_state(
        operating_mode=OperatingMode.AUTO_HEAT,
        active_mode=ActiveMode.COMFORT,
        range_possible=ircv2_heat_only.range_possible,
        comfort_cool=None,
    )
    assert ircv2_heat_only.command_set_temperature_plan(state, target_low=22.0) == ("setComfortModeTemp/22",)
    assert ircv2_heat_only.command_schedule_preset(is_overridden=True, operating_mode=OperatingMode.AUTO_HEAT) == (
        "stopOverride",
    )


# ---------------------------------------------------------------------------
# The commands the fork lacked, plus the rest of the IRCv2 command set
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("delta", "command"),
    [
        (0.5, "increasetemperature/0.5"),
        (-0.5, "decreasetemperature/0.5"),
        (1, "increasetemperature/1"),
        (-2.5, "decreasetemperature/2.5"),
        (0, ""),
    ],
)
def test_step_temperature_command(delta: float, command: str) -> None:
    assert step_temperature_command(delta) == command


def test_ircv2_command_builders(ircv2: IRoomControllerV2) -> None:
    """Every IRCv2 command word as the v17 section spells it [D]."""
    assert ircv2.command_set_operating_mode(OperatingMode.AUTO_COOL) == "setOperatingMode/2"
    assert ircv2.command_set_operating_mode(-1) == "setOperatingMode/-1"
    assert ircv2.command_manual_temperature(21.5) == "setManualTemperature/21.5"
    assert ircv2.command_comfort_temperature(21.5) == "setComfortTemperature/21.5"
    assert ircv2.command_comfort_temperature_cool(24.5) == "setComfortTemperatureCool/24.5"
    assert ircv2.command_comfort_tolerance(0.5) == "setComfortTolerance/0.5"
    assert ircv2.command_absent_min_temperature(3.0) == "setAbsentMinTemperature/3"
    assert ircv2.command_absent_max_temperature(3.5) == "setAbsentMaxTemperature/3.5"
    assert ircv2.command_comfort_mode_temp(22.0) == "setComfortModeTemp/22"
    assert ircv2.command_eco_plus_min_temperature(7.5) == "setecoplusmintemperature/7.5"
    assert ircv2.command_eco_plus_max_temperature(29.5) == "setecoplusmaxtemperature/29.5"
    assert ircv2.command_step_temperature(0.5) == "increasetemperature/0.5"
    assert ircv2.command_step_temperature(-0.5) == "decreasetemperature/0.5"
    assert ircv2.command_set_fan(2) == "setFan/2"
    assert ircv2.command_set_air_dir(1) == "setAirDir/1"
    assert ircv2.command_heating_boundary(18.5) == "setHeatingBoundary/18.5"
    assert ircv2.command_cooling_boundary(26.5) == "setCoolingBoundary/26.5"
    assert ircv2.command_shading_temperature_heat(25.0) == "setshadingtemperatureheat/25"
    assert ircv2.command_shading_temperature_cool(23.0) == "setshadingtemperaturecool/23"
    assert ircv2.command_activate_presence_schedule() == "activatePresenceSchedule"


@pytest.mark.parametrize("code", [6, -2, 100])
def test_ircv2_rejects_an_operating_mode_the_document_does_not_list(ircv2: IRoomControllerV2, code: int) -> None:
    """A wrong code would still answer ``Code 200``, so refuse it here [O]."""
    with pytest.raises(ValueError, match="operating mode"):
        ircv2.command_set_operating_mode(code)


@pytest.mark.parametrize("tolerance", [0.49, 3.01, -1.0])
def test_ircv2_rejects_a_comfort_tolerance_outside_the_document_range(
    ircv2: IRoomControllerV2, tolerance: float
) -> None:
    with pytest.raises(ValueError, match="comfort tolerance"):
        ircv2.command_comfort_tolerance(tolerance)


# ---------------------------------------------------------------------------
# decode(): the pushed states with a documented encoding
# ---------------------------------------------------------------------------


def test_ircv2_decode_of_documented_states(ircv2: IRoomControllerV2) -> None:
    assert ircv2.decode("activeMode", 1) == ActiveState(mode=ActiveMode.COMFORT, custom=None)
    assert ircv2.decode("operatingMode", 0) is OperatingMode.AUTO_HEAT_COOL
    assert ircv2.decode("currentMode", 4) is OperatingMode.MANUAL_HEAT
    assert ircv2.decode("overrideReason", 11) == "manual"
    assert ircv2.decode("capabilities", 3) is CapabilityBits.ACTIVE_HEAT | CapabilityBits.ACTIVE_COOL
    assert ircv2.decode("possibleCapabilities", 1) is CapabilityBits.ACTIVE_HEAT
    assert ircv2.decode("openWindow", 1) is True
    assert ircv2.decode("openWindow", 0) is False


def test_ircv2_decode_passes_plain_numbers_through_and_drops_junk(ircv2: IRoomControllerV2) -> None:
    assert ircv2.decode("tempActual", 21.5) == 21.5
    assert ircv2.decode("activeMode", "warm") is None
    assert ircv2.decode("operatingMode", "0") is None
    assert ircv2.decode("openWindow", None) is None
    assert ircv2.decode("capabilities", None) is None


# ---------------------------------------------------------------------------
# Legacy Intelligent Room Controller
# ---------------------------------------------------------------------------


def test_legacy_controller_details_and_temperature_uuids(legacy_irc: IRoomController) -> None:
    details = legacy_irc.typed_details
    assert details.restricted_to_mode == 0
    assert details.heat_period_start == 31622400
    assert details.cool_period_end == 23673600
    assert details.temperature_ids == (0, 1, 2, 3)
    assert legacy_irc.temperature_uuids() == (
        "a110000b-0000-4000-8000-0000000000000001",
        "a110000b-0000-4000-8000-0000000000000002",
        "a110000b-0000-4000-8000-0000000000000003",
        "a110000b-0000-4000-8000-0000000000000004",
    )


def test_legacy_controller_missing_states_and_details(bare_legacy_irc: IRoomController) -> None:
    states = bare_legacy_irc.typed_states
    assert states.mode is None
    assert states.service_mode is None
    assert states.curr_heat_temp_ix is None
    assert bare_legacy_irc.typed_details.temperature_ids == ()
    assert bare_legacy_irc.temperature_uuids() == ()


@pytest.mark.parametrize(
    ("mode", "service_mode", "expected"),
    [
        (0, 0, ClimateMode.AUTO),
        (1, 0, ClimateMode.AUTO),
        (2, 0, ClimateMode.AUTO),
        (3, 0, ClimateMode.HEAT),
        (4, 0, ClimateMode.COOL),
        (5, 0, ClimateMode.HEAT),
        (6, 0, ClimateMode.COOL),
        (7, 0, ClimateMode.OFF),
        (None, 0, ClimateMode.OFF),
        ("auto", 0, ClimateMode.OFF),
        (4, 1, ClimateMode.OFF),
        (0, 1, ClimateMode.OFF),
    ],
)
def test_legacy_mode_table(
    bare_legacy_irc: IRoomController, mode: object, service_mode: object, expected: ClimateMode
) -> None:
    """Service mode 1 (heating and cooling off) wins over any mode [D]."""
    assert bare_legacy_irc.climate_mode(mode, service_mode) is expected


ALL_MODES = (ClimateMode.OFF, ClimateMode.AUTO, ClimateMode.COOL, ClimateMode.HEAT)


@pytest.mark.parametrize(
    ("restricted", "expected"),
    [
        (None, ALL_MODES),
        (0, ALL_MODES),
        (1, (ClimateMode.OFF, ClimateMode.AUTO, ClimateMode.COOL)),
        (2, (ClimateMode.OFF, ClimateMode.AUTO, ClimateMode.HEAT)),
    ],
)
def test_legacy_offered_modes_respect_restricted_to_mode(
    restricted: int | None, expected: tuple[ClimateMode, ...]
) -> None:
    """``restrictedToMode`` 1 = cooling only, 2 = heating only [D]."""
    details = {} if restricted is None else {"restrictedToMode": restricted}
    control = IRoomController(uuid="a1100000-0000-4000-8000-00000000000000aa", details=details)
    assert control.climate_modes() == expected


@pytest.mark.parametrize(
    ("mode", "command"),
    [
        (ClimateMode.OFF, "service/1"),
        (ClimateMode.AUTO, "mode/0"),
        (ClimateMode.HEAT, "mode/3"),
        (ClimateMode.COOL, "mode/4"),
        (ClimateMode.DRY, "mode/0"),
    ],
)
def test_legacy_command_for_mode(bare_legacy_irc: IRoomController, mode: ClimateMode, command: str) -> None:
    """Off is the service mode; 1 and 2 are not selectable [D] — LC-A.11-4 for the syntax."""
    assert bare_legacy_irc.command_for_mode(mode) == command


def test_legacy_command_builders(bare_legacy_irc: IRoomController) -> None:
    assert bare_legacy_irc.command_mode(LegacyRoomMode.MANUAL_HEAT) == "mode/5"
    assert bare_legacy_irc.command_mode(0) == "mode/0"
    assert bare_legacy_irc.command_service(IRoomController.SERVICE_NORMAL) == "service/0"
    assert bare_legacy_irc.command_start_timer(2, 3600) == "starttimer/2/3600"
    assert bare_legacy_irc.command_stop_timer() == "stoptimer"
    assert bare_legacy_irc.command_set_temperature(7, 21.5) == "settemp/7/21.5"
    assert bare_legacy_irc.command_set_temperature(0, 18.0) == "settemp/0/18"


@pytest.mark.parametrize(
    ("mode", "heat_index", "cool_index", "expected"),
    [
        (0, 1, 2, 1),
        (2, 1, 2, 2),
        (4, 1, 2, 2),
        (6, 1, 2, 2),
        (2, 1, None, 1),
        (2, None, None, None),
        (None, 1, 2, 1),
    ],
)
def test_legacy_temperature_index_follows_the_cooling_modes(
    bare_legacy_irc: IRoomController, mode: object, heat_index: object, cool_index: object, expected: int | None
) -> None:
    assert bare_legacy_irc.temperature_id_for(mode, heat_index, cool_index) == expected


# ---------------------------------------------------------------------------
# AcControl
# ---------------------------------------------------------------------------


def test_ac_control_details_and_inline_lists(ac_unit: AcControl, ac_unit_minimal: AcControl) -> None:
    details = ac_unit.typed_details
    assert details.type == "SyntheticSplit"
    assert named_mode_name(details.modes, 3) == "Cool"
    assert named_mode_id(details.fanspeed, "Turbo") == 3
    assert details.airflow[1].name == "Swing"
    assert details.connected_inputs == 1
    assert details.external_controlled is True
    assert details.uuid_external == "a1100000-0000-4000-8000-0000000000000001"
    assert details.uuid_climate == "a1100000-0000-4000-8000-0000000000000008"
    assert ac_unit.inline_mode_lists["fanspeeds"] == '[{"id":1,"name":"Auto"},{"id":2,"name":"Quiet"}]'
    assert parse_named_modes(ac_unit.inline_mode_lists["airflows"])[1].name == "Swing"
    assert ac_unit.typed_states.silent_mode is not None
    assert ac_unit.typed_states.pause_reason is not None

    minimal = ac_unit_minimal.typed_details
    assert minimal.modes == ()
    assert minimal.external_controlled is False
    assert minimal.uuid_external is None
    assert ac_unit_minimal.inline_mode_lists == {}
    assert ac_unit_minimal.typed_states.target_temperature is None


@pytest.mark.parametrize(
    ("status", "mode", "action", "climate_mode"),
    [
        (0, 3, ClimateAction.IDLE, ClimateMode.OFF),
        (0, 1, ClimateAction.IDLE, ClimateMode.OFF),
        (1, 1, ClimateAction.IDLE, ClimateMode.AUTO),
        (1, 2, ClimateAction.HEATING, ClimateMode.HEAT),
        (1, 3, ClimateAction.COOLING, ClimateMode.COOL),
        (1, 4, ClimateAction.DRYING, ClimateMode.DRY),
        (1, 5, ClimateAction.FAN, ClimateMode.FAN_ONLY),
        (1, 9, ClimateAction.IDLE, ClimateMode.AUTO),
        (1, None, ClimateAction.IDLE, ClimateMode.AUTO),
        (None, 3, ClimateAction.IDLE, ClimateMode.OFF),
        ("1", "3", ClimateAction.COOLING, ClimateMode.COOL),
    ],
)
def test_ac_action_and_mode_numbering_is_one_place(
    status: object, mode: object, action: ClimateAction, climate_mode: ClimateMode
) -> None:
    """1-5 are unnamed in v17; this is the fork's reading, LC-A.11-2 [X, I]."""
    assert ac_action(status, mode) is action
    assert ac_climate_mode(status, mode) is climate_mode


def test_ac_control_mode_members() -> None:
    assert int(AcControlMode.AUTO) == 1
    assert int(AcControlMode.FAN) == 5


def test_ac_control_command_builders(ac_unit: AcControl) -> None:
    assert ac_unit.command_toggle() == "toggle"
    assert ac_unit.command_on() == "on"
    assert ac_unit.command_off() == "off"
    assert ac_unit.command_set_target(23.5) == "setTarget/23.5"
    assert ac_unit.command_set_target(23.0) == "setTarget/23"
    assert ac_unit.command_set_mode(3) == "setMode/3"
    assert ac_unit.command_set_fan(2) == "setFan/2"
    assert ac_unit.command_set_air_dir(1) == "setAirDir/1"
    assert ac_unit.command_start_pause(900) == "startpause/900"
    assert ac_unit.command_cancel_pause() == "cancelpause"


def test_ac_control_override_keeps_untouched_settings(ac_unit: AcControl) -> None:
    """A parameter of 0 keeps the current setting; a zero duration stops [D]."""
    assert ac_unit.command_set_override(3600, mode=3, fan=2, airflow=1, target=22.5) == ("setoverride/3600/3/2/1/22.5")
    assert ac_unit.command_set_override(3600) == "setoverride/3600/0/0/0/0"
    assert ac_unit.command_set_override(0) == "setoverride/0"
    assert ac_unit.command_set_override(-5, mode=3) == "setoverride/0"
    assert ac_unit.command_stop_override() == "setoverride/0"


# ---------------------------------------------------------------------------
# ClimateController and ClimateControllerUS
# ---------------------------------------------------------------------------


def test_climate_controller_details_and_commands(climate_controller: ClimateController) -> None:
    details = climate_controller.typed_details
    assert details.capabilities == 7
    assert details.connected_parameters == 2
    assert details.connected_inputs == 1
    assert climate_controller.typed_states.standby_reason is not None
    assert climate_controller.typed_states.next_maintenance is not None

    assert climate_controller.command_auto_mode(-1) == "autoMode/-1"
    assert climate_controller.command_auto_mode(2) == "autoMode/2"
    assert climate_controller.command_service_mode(0) == "setServiceMode/0"
    assert climate_controller.command_ventilation(active=True) == "ventilation/1"
    assert climate_controller.command_ventilation(active=False) == "ventilation/0"
    assert climate_controller.command_heating_boundary(18.5) == "setHeatingBoundary/18.5"
    assert climate_controller.command_cooling_boundary(26.0) == "setCoolingBoundary/26"
    assert climate_controller.command_reset_maintenance() == "resetMaintenance"


@pytest.mark.parametrize("mode", [-2, 3])
def test_climate_controller_rejects_an_unknown_auto_mode(climate_controller: ClimateController, mode: int) -> None:
    with pytest.raises(ValueError, match="autoMode"):
        climate_controller.command_auto_mode(mode)


@pytest.mark.parametrize("active", [5, -1])
def test_climate_controller_rejects_an_unknown_service_mode(climate_controller: ClimateController, active: int) -> None:
    with pytest.raises(ValueError, match="service mode"):
        climate_controller.command_service_mode(active)


def test_hvac_controller_details_and_commands(hvac_controller: ClimateControllerUS) -> None:
    details = hvac_controller.typed_details
    assert details.capabilities == 3
    assert details.type == 1
    assert details.ctype == 2
    assert details.connected_outputs == 4
    assert hvac_controller.typed_states.demand_cool is not None
    assert hvac_controller.typed_states.emergency_timer_until is not None

    assert hvac_controller.command_mode(0) == "setMode/0"
    assert hvac_controller.command_mode(3) == "setMode/3"
    assert hvac_controller.command_mode_timer(2, 500000600, 1) == "startmodetimer/2/500000600/1"
    assert hvac_controller.command_mode_timer(2, -1, 0) == "startmodetimer/2/-1/0"
    assert hvac_controller.command_ventilation(active=True) == "ventilation/1"
    assert hvac_controller.command_start_ventilation_timer(0) == "startVentilationTimer/0"
    assert hvac_controller.command_use_emergency(active=True) == "useEmergency/1"
    assert hvac_controller.command_use_emergency(active=False) == "useEmergency/0"
    assert hvac_controller.command_start_emergency_timer(-1) == "startEmergencyTimer/-1"
    assert hvac_controller.command_minimum_temp_cooling(21.5) == "setMinimumTempCooling/21.5"
    assert hvac_controller.command_maximum_temp_heating(22.0) == "setMaximumTempHeating/22"
    assert hvac_controller.command_service_mode(4) == "setServiceMode/4"


@pytest.mark.parametrize("mode", [-1, 4])
def test_hvac_controller_numbering_differs_from_auto_mode(hvac_controller: ClimateControllerUS, mode: int) -> None:
    """``setMode`` is 0-3 while ``autoMode`` is -1..2 [D] — never share one table."""
    with pytest.raises(ValueError, match="setMode"):
        hvac_controller.command_mode(mode)


def test_hvac_controller_rejects_an_unknown_service_mode(hvac_controller: ClimateControllerUS) -> None:
    with pytest.raises(ValueError, match="service mode"):
        hvac_controller.command_service_mode(9)


# ---------------------------------------------------------------------------
# Guard against the numeric coincidences that made the fork misfire
# ---------------------------------------------------------------------------


def test_zero_is_a_real_value_and_not_read_as_unknown() -> None:
    """The fork read ``or 0``-style fallbacks; a real 0 must survive [O fork]."""
    assert unpack_custom_temperature(0).mode == 0
    assert not math.isnan(0.0)
    assert format_temperature(0.0) == "0"


# ---------------------------------------------------------------------------
# Tolerant parsing: a structure variant we do not know must not crash [O PC-16]
# ---------------------------------------------------------------------------


def test_unknown_capability_mask_and_missing_details_are_not_ranges() -> None:
    bare = IRoomControllerV2(uuid="a1100000-0000-4000-8000-00000000000000fc")
    assert bare.range_possible is False
    assert bare.typed_details.format is None
    assert bare.temperature_unit() is TemperatureUnit.CELSIUS


def test_single_comfort_temperature_spelling_variants() -> None:
    """Both spellings seen in the wild land in the same field [O]."""
    lowercase = IRoomControllerV2(
        uuid="a1100000-0000-4000-8000-00000000000000fb",
        details={"singleComfortTemperature": True, "timerModes": "not a list", "sources": [7]},
    )
    assert lowercase.typed_details.single_comfort_temperature is True
    assert lowercase.typed_details.timer_modes == ()
    assert lowercase.typed_details.sources == ()


def test_junk_state_values_stay_out_of_the_inline_mode_lists(ac_unit: AcControl) -> None:
    control = AcControl(
        uuid="a1100000-0000-4000-8000-00000000000000fa",
        states={
            "fanspeeds": '[{"id":1,"name":"Auto"}]',
            "airflows": "2d646464-7265-4d0d-84cf-f0cca85f0f54",
            "operatingmodes": "auto-modes",
        },
    )
    assert control.inline_mode_lists == {
        "fanspeeds": '[{"id":1,"name":"Auto"}]',
        "operatingmodes": "auto-modes",
    }
    assert ac_unit.inline_mode_lists.keys() == {"operatingmodes", "fanspeeds", "airflows"}


def test_a_temperatures_state_that_is_not_a_list_is_empty() -> None:
    control = IRoomController(uuid="a1100000-0000-4000-8000-00000000000000f9", states={"temperatures": "one"})
    assert control.temperature_uuids() == ()


def test_named_mode_lists_drop_everything_without_a_useable_id() -> None:
    assert parse_named_modes('{"id": 1}') == ()
    assert parse_named_modes("[1, null]") == ()
    assert parse_named_modes([{"id": 1}, {"name": 2}, {"id": None, "name": "No id"}]) == ()
    assert named_mode_id(parse_named_modes('[{"id": 3, "name": "Eco"}]'), "Nope") is None


def test_temperature_plans_without_any_number_do_nothing() -> None:
    """A caller with no target sends nothing rather than a zero [X fork]."""
    state = dual_state(operating_mode=OperatingMode.AUTO_HEAT, range_possible=False)
    assert set_temperature_plan(state) == ()


@pytest.mark.parametrize("active_mode", [ActiveMode.OFF, None])
def test_a_range_target_in_a_mode_without_a_window_is_empty(active_mode: ActiveMode | None) -> None:
    """Only Economy, Comfort and Building protection carry a low/high pair [D]."""
    state = dual_state(active_mode=active_mode)
    plan = set_temperature_plan(state, target_low=18.0, target_high=27.0)
    assert plan == ()


def test_a_boolean_state_is_a_number_for_the_override_table() -> None:
    assert override_reason(True) == "presence"  # noqa: FBT003 - bool positional is the point


def test_active_mode_code_table_is_tolerant() -> None:
    assert ActiveMode.from_code(True) is None  # noqa: FBT003 - bool positional is the point
    assert ActiveMode.from_code("1") is None
    assert ActiveMode.from_code(1) is ActiveMode.COMFORT


def test_a_list_state_that_is_not_really_a_list_stays_empty() -> None:
    """A structure variant that spells ``temperatures`` wrong is empty, not an error."""
    control = IRoomController(
        uuid="a1100000-0000-4000-8000-00000000000000f8",
        raw={"states": {"temperatures": "one"}},
    )
    assert control.temperature_uuids() == ()


def test_temperature_detail_ids_only_count_whole_numbers() -> None:
    control = IRoomController(
        uuid="a1100000-0000-4000-8000-00000000000000f7",
        details={"temperatures": [{"id": 0}, {"id": "3"}, {"name": "No id"}, "junk", 7]},
    )
    assert control.typed_details.temperature_ids == (0, 3)
