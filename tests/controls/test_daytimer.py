"""The daytimer family, pinned by the `ctl-dt-*` vectors and `daytimer.md`.

Spec: `docs/spec/controls/daytimer.md` with the shared conventions of
`docs/spec/controls/README.md`; the minutes domain is delegated to
`docs/spec/protocol.md` §9.4 (closed 0-1440, 1440 = end of day) and is not
re-decided here. The `ctl-dt-*` vectors live in the package file
`docs/spec/vectors/controls-energy-audio-weather-system.json` (the daytimer rules
were written in the same pass as that group) and are loaded from there — no
expected value is retyped.

Two readings of the document are inferred and each sits behind the one constant
or helper its section names, with the live check that can settle it: the weekday
mode base 3-9 [I — **LC-A.11-8**] and the window bounds `from` inclusive / `to`
exclusive plus the past-midnight wrap [I — **LC-F.10-5**, **LC-A.11-9**]. The
module reads no clock: every query takes the caller's date or datetime [S].
"""

from __future__ import annotations

import ast
import json
from collections.abc import Callable
from dataclasses import fields, is_dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aioloxone.contract import DaytimerEntry, DaytimerEvent
from aioloxone.controls import CONTROL_TYPES
from aioloxone.controls import daytimer as daytimer_module
from aioloxone.controls.climate import format_temperature, unpack_custom_temperature
from aioloxone.controls.daytimer import (
    DAYTIMER_MINUTES_PER_DAY,
    DAYTIMER_WEEKDAY_MODE_BASE,
    TYPES,
    DayMode,
    Daytimer,
    DaytimerDetails,
    DaytimerMode,
    DaytimerSchedule,
    DaytimerStates,
    IRCDaytimer,
    IRCV2Daytimer,
    PoolDaytimer,
    daytimer_mode_for_date,
    default_value_command,
    entry_covers_minute,
    irc_v2_entry_temperature,
    parse_daytimer_mode_list,
    pulse_command,
    start_override_command,
    stop_override_command,
)
from aioloxone.errors import LoxoneArgumentError
from aioloxone.protocol.tables import DaytimerTableEntry
from aioloxone.structure.model import Control, Structure
from aioloxone.structure.parse import parse_structure
from fixtures import (
    OBJECT_ID_RE,
    REPOSITORY_ROOT,
    load_synthetic_house,
    make_control,
    new_object_id,
)

_ROOT = REPOSITORY_ROOT
_VECTORS = json.loads(
    (_ROOT / "docs/spec/vectors/controls-energy-audio-weather-system.json").read_text(encoding="utf-8")
)
_CASES: dict[str, dict[str, Any]] = {case["id"]: case for case in _VECTORS["cases"]}
_FIXTURE = json.loads((_ROOT / "tests/fixtures/controls/A.11.json").read_text(encoding="utf-8"))

#: Every daytimer case of that vector file; the rest belong to other lanes.
DAYTIMER_CLAIMED = frozenset({"ctl-dt-001", "ctl-dt-002", "ctl-dt-003", "ctl-dt-004", "ctl-dt-005"})

#: Synthetic object id in Loxone's printable 8-4-4-16 device shape [SR-4.3].
_UUID = new_object_id("daytimer/block")


def _wrong(value: object) -> Any:
    """Hand a value of the wrong shape to a reader that must report no information [S]."""
    return cast("Any", value)


def _entry(
    mode: int = 5,
    from_minutes: int = 480,
    to_minutes: int = 540,
    value: Any = 1.0,
    need_activate: int = 0,
) -> DaytimerEntry:
    """One decoded identifier-4 timer."""
    return DaytimerEntry(
        mode=mode,
        from_minutes=from_minutes,
        to_minutes=to_minutes,
        need_activate=need_activate,
        value=value,
    )


def _moment(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute)


def test_synthetic_ids_use_the_device_shape() -> None:
    """The ids this file mints are Loxone's printable 8-4-4-16 device shape [SR-4.3]."""
    assert OBJECT_ID_RE.fullmatch(_UUID), _UUID
    assert OBJECT_ID_RE.fullmatch(_block(Daytimer).uuid), "the parsed block carries the same shape"


def _parse_control(entry: dict[str, Any]) -> Any:
    """Parse one control entry through the real parser and return the model object."""
    document = load_synthetic_house()
    document["controls"] = {entry["uuidAction"]: entry}
    return parse_structure(document).all_controls[entry["uuidAction"]]


def _block[T: Daytimer](
    cls: type[T],
    *,
    states: dict[str, Any] | None = None,
    details: dict[str, Any] | None = None,
) -> T:
    """Build one daytimer block through ``fixtures.make_control`` and the parser."""
    entry = make_control(
        cls.loxone_type,
        name=f"{cls.loxone_type} block",
        label=f"daytimer/{cls.loxone_type}",
        uuid=_UUID,
        uuid_action=_UUID,
        states=states or {},
        details=details or {},
    )
    control = _parse_control(entry)
    assert isinstance(control, cls), f"{cls.loxone_type} parses as {type(control).__name__}"
    return control


def _fixture_structure() -> Structure:
    """The overlay document parsed once through the real parser."""
    return parse_structure(_FIXTURE)


def _fixture_control(name: str) -> Control:
    """Return one named block of the package's ``A.11.json`` overlay."""
    for control in _fixture_structure().all_controls.values():
        if control.name == name:
            return control
    raise AssertionError(_missing_overlay(name))


def _missing_overlay(name: str) -> str:
    """The message for an overlay block a test asks for but the file does not carry."""
    return f"{name} is not in the A.11 overlay"


def _fixture_block[T: Daytimer](cls: type[T], name: str) -> T:
    control = _fixture_control(name)
    assert isinstance(control, cls), f"{name} parses as {type(control).__name__}, not {cls.__name__}"
    return control


def _fixture_value(name: str, key: str) -> Any:
    return _fixture_control(name).states.get(key)


# --- the vector cases ------------------------------------------------------


def _mode_case(case: dict[str, Any]) -> None:
    year, month, day = (int(part) for part in case["given"]["date"].split("-"))
    assert daytimer_mode_for_date(date(year, month, day)) == case["expect"]["mode"]


def _covers_case(case: dict[str, Any]) -> None:
    given = case["given"]
    entry = _entry(from_minutes=given["from_minutes"], to_minutes=given["to_minutes"])
    results = [entry_covers_minute(entry, minute) for minute in given["minutes"]]
    assert results == case["expect"]["results"]


def _entry_temperature_case(case: dict[str, Any]) -> None:
    temperature = irc_v2_entry_temperature(_entry(value=case["given"]["value"]))
    assert temperature is not None
    expect = case["expect"]
    assert temperature.temperature == expect["temperature"]
    assert temperature.heating_allowed is expect["heating_allowed"]
    assert temperature.cooling_allowed is expect["cooling_allowed"]


def _mode_list_case(case: dict[str, Any]) -> None:
    records = parse_daytimer_mode_list(case["given"]["text"])
    assert [{"slot": record.slot, "mode": record.mode, "name": record.name} for record in records] == case["expect"][
        "modes"
    ]


HANDLERS: dict[str, Callable[[dict[str, Any]], None]] = {
    "ctl-dt-001": _mode_case,
    "ctl-dt-002": _covers_case,
    "ctl-dt-003": _covers_case,
    "ctl-dt-004": _entry_temperature_case,
    "ctl-dt-005": _mode_list_case,
}


@pytest.mark.parametrize("case_id", sorted(DAYTIMER_CLAIMED))
def test_daytimer_vector(case_id: str) -> None:
    case = _CASES[case_id]
    assert case["source"].startswith("["), case_id
    HANDLERS[case_id](case)


def test_the_daytimer_cases_are_all_claimed() -> None:
    """A new `ctl-dt-*` case has to arrive with a handler here."""
    present = frozenset(case_id for case_id in _CASES if case_id.startswith("ctl-dt-"))
    assert present == DAYTIMER_CLAIMED
    assert present <= frozenset(HANDLERS)


# --- the mode ids ----------------------------------------------------------


def test_weekday_mode_ids_are_one_constant_flip() -> None:
    """Monday 3 ... Sunday 9 [I — **LC-A.11-8**]; the base is the single flip."""
    assert DAYTIMER_WEEKDAY_MODE_BASE == 3
    week = [date(2025, 1, 6) + timedelta(days=offset) for offset in range(7)]
    assert [daytimer_mode_for_date(day) for day in week] == [
        DayMode.MONDAY,
        DayMode.TUESDAY,
        DayMode.WEDNESDAY,
        DayMode.THURSDAY,
        DayMode.FRIDAY,
        DayMode.SATURDAY,
        DayMode.SUNDAY,
    ]
    assert [int(daytimer_mode_for_date(day)) for day in week] == [3, 4, 5, 6, 7, 8, 9]
    assert [int(member) for member in DayMode] == [3, 4, 5, 6, 7, 8, 9]


def test_special_days_can_only_come_from_the_caller() -> None:
    """No library code knows a project's holidays, so they arrive as extra modes [D + S]."""
    wednesday = date(2025, 1, 1)
    holiday = _entry(mode=0, from_minutes=0, to_minutes=1440, value=1.0)
    weekday_entry = _entry(mode=5, from_minutes=600, to_minutes=660, value=2.0)
    schedule = DaytimerSchedule(default_value=0.0, entries=(holiday, weekday_entry))
    assert schedule.entries_for(wednesday) == (weekday_entry,)
    assert schedule.entries_for(wednesday, extra_modes=frozenset({0})) == (holiday, weekday_entry)
    assert schedule.active_entry(_moment(wednesday, 12)) is None
    assert schedule.active_entry(_moment(wednesday, 12), extra_modes=frozenset({0})) is holiday


def test_minutes_domain_is_the_protocols_closed_one() -> None:
    """0-1440 inclusive, 1440 the end of the day [protocol.md §9.4, not re-decided here]."""
    assert DAYTIMER_MINUTES_PER_DAY == 1440
    window = _entry(from_minutes=1380, to_minutes=DAYTIMER_MINUTES_PER_DAY)
    assert entry_covers_minute(window, 1380) is True
    assert entry_covers_minute(window, 1439) is True, "1440 as a `to` covers the last minute"
    assert entry_covers_minute(window, DAYTIMER_MINUTES_PER_DAY) is False, "1440 is not a minute of the day"
    assert entry_covers_minute(window, -1) is False
    assert entry_covers_minute(window, 1441) is False, "outside the domain covers nothing, never wraps"
    assert entry_covers_minute(window, _wrong("warm")) is False
    assert entry_covers_minute(window, minute_of_day=True) is False
    # Infinities are outside every window, not a bare OverflowError from the
    # int() conversion (L.5i).
    assert entry_covers_minute(window, _wrong(float("inf"))) is False
    assert entry_covers_minute(window, _wrong(float("-inf"))) is False


def test_window_bounds_and_the_midnight_wrap() -> None:
    """`from` inclusive, `to` exclusive, equal bounds empty, an inverted pair wraps [I — LC-F.10-5, LC-A.11-9]."""
    plain = _entry(from_minutes=60, to_minutes=120)
    assert entry_covers_minute(plain, 59) is False
    assert entry_covers_minute(plain, 60) is True
    assert entry_covers_minute(plain, 119) is True
    assert entry_covers_minute(plain, 120) is False
    empty = _entry(from_minutes=60, to_minutes=60)
    assert [entry_covers_minute(empty, minute) for minute in (0, 59, 60, 61, 1439)] == [False] * 5
    night = _entry(from_minutes=1320, to_minutes=360)
    assert entry_covers_minute(night, 1320) is True
    assert entry_covers_minute(night, 1439) is True
    assert entry_covers_minute(night, 0) is True
    assert entry_covers_minute(night, 359) is True
    assert entry_covers_minute(night, 360) is False
    assert entry_covers_minute(night, 700) is False, "the gap between `to` and `from` is not covered"


# --- the schedule view -----------------------------------------------------


def test_schedule_builds_from_the_table_and_the_event() -> None:
    entries = (_entry(mode=3, from_minutes=0, to_minutes=60, value=4.0),)
    table = DaytimerTableEntry(uuid=_UUID, default_value=7.5, timers=entries)
    from_table = DaytimerSchedule.from_table_entry(table)
    assert from_table.default_value == 7.5
    assert from_table.entries == entries
    assert from_table.needs_activation is False
    event = DaytimerEvent(uuid=_UUID, default_value=0.0, entries=entries)
    from_event = DaytimerSchedule.from_event(event, needs_activation=True)
    assert from_event.default_value == 0.0, "a default of 0 is a reading, not absence [S]"
    assert from_event.entries == entries
    assert from_event.needs_activation is True
    block = _block(Daytimer)
    assert block.schedule(table, needs_activation=True) == from_table.__class__(
        default_value=7.5, entries=entries, needs_activation=True
    )


def test_value_and_onness_use_the_covering_entry_or_the_default() -> None:
    monday = date(2025, 1, 6)
    on_entry = _entry(mode=3, from_minutes=480, to_minutes=540, value=0.0)
    schedule = DaytimerSchedule(default_value=0.0, entries=(on_entry,))
    # A digital entry's value is always 0: on-ness comes from the entry existing
    # [D §Daytimer 2369-2371], so 0 must not read as off.
    assert schedule.is_on_at(_moment(monday, 8)) is True
    assert schedule.is_on_at(_moment(monday, 9)) is False
    assert schedule.value_at(_moment(monday, 8)) == 0.0
    assert schedule.value_at(_moment(monday, 7)) == schedule.default_value
    assert schedule.active_entry(_moment(monday, 8, 30)) is on_entry
    assert schedule.active_entry(_moment(monday, 8, 30), extra_modes=frozenset({9})) is on_entry


def test_the_first_covering_entry_wins_and_analog_values_pass_through() -> None:
    tuesday = date(2025, 1, 7)
    first = _entry(mode=4, from_minutes=0, to_minutes=720, value=21.5)
    second = _entry(mode=4, from_minutes=0, to_minutes=1440, value=18.0)
    schedule = DaytimerSchedule(default_value=16.0, entries=(first, second))
    assert schedule.active_entry(_moment(tuesday, 3)) is first
    assert schedule.value_at(_moment(tuesday, 3)) == 21.5
    assert schedule.value_at(_moment(tuesday, 20)) == 18.0, "the second window still covers 20:00"
    assert schedule.entries_for(date(2025, 1, 8)) == (), "another weekday has its own entries"


def test_needs_activation_is_carried_not_invented() -> None:
    """While set, an entry does not switch by itself and needs `pulse` [D §Daytimer 2351-2352, 2360-2361]."""
    assert DaytimerSchedule(default_value=0.0).needs_activation is False
    assert DaytimerSchedule(default_value=0.0, needs_activation=True).needs_activation is True
    entry = _entry(need_activate=1)
    assert entry.need_activate == 1, "the per-entry flag stays raw [D §Daytimer 2347-2350]"


def test_no_clock_is_read() -> None:
    """Every query takes the caller's moment; the module never asks for the time [S]."""
    import inspect

    import aioloxone.controls.daytimer as module

    source = inspect.getsource(module)
    assert "datetime.now" not in source
    assert "utcnow" not in source
    assert "time.time" not in source
    schedule = DaytimerSchedule(default_value=3.0, entries=(_entry(mode=3, from_minutes=0, to_minutes=1440),))
    assert schedule.value_at(_moment(date(2020, 2, 29), 0)) == 3.0


# --- the commands ----------------------------------------------------------


def test_daytimer_commands() -> None:
    assert pulse_command() == "pulse"
    assert stop_override_command() == "stopOverride"
    assert default_value_command(8) == "default/8", "the document's own example [D §Daytimer 2353-2356]"
    assert default_value_command(0) == "default/0", "0 is a legitimate default value [S]"
    assert default_value_command(21.5) == f"default/{format_temperature(21.5)}"
    assert start_override_command(3, 60) == "startOverride/3/60"
    assert start_override_command(0, 0) == "startOverride/0/0"
    assert start_override_command(2, -5) == "startOverride/2/0", "a duration floors at 0 [README §Arguments]"
    assert start_override_command(2, _wrong(60.0)) == "startOverride/2/60", "a float with no fraction is 60"


@pytest.mark.parametrize("not_a_whole_second", [90.5, 1e-13, float("nan"), float("inf"), float("-inf"), True, "soon"])
def test_the_override_duration_is_a_whole_number_of_seconds(not_a_whole_second: object) -> None:
    """A duration converts nothing behind the caller's back (finding P.11b-5).

    `startOverride/1/90.5` used to become the 90 the caller did not ask for,
    `nan` and both booleans became the real duration 0, and either infinity
    raised a bare ``OverflowError``. Junk text such as ``"soon"`` also became
    0; it is an unreadable duration and refuses too (review P.11b item 9).
    """
    with pytest.raises(LoxoneArgumentError) as caught:
        start_override_command(1, _wrong(not_a_whole_second))
    assert caught.value.reason == "argument_out_of_range"


def test_control_commands_delegate_to_the_module_builders() -> None:
    block = _block(Daytimer)
    assert block.command_pulse() == pulse_command()
    assert block.command_stop_override() == stop_override_command()
    assert block.command_default_value(8) == default_value_command(8)
    assert block.command_start_override(1, 30) == start_override_command(1, 30)


# --- the `modeList` state text --------------------------------------------


def test_mode_list_parses_the_documents_example() -> None:
    records = parse_daytimer_mode_list('0:mode=0;name="Feiertag",1:mode=1;name="Urlaub"')
    assert records == (
        DaytimerMode(slot=0, mode=0, name="Feiertag"),
        DaytimerMode(slot=1, mode=1, name="Urlaub"),
    )


def test_mode_list_boundaries_and_garbage() -> None:
    """A record boundary sits only in front of the next `<digits>:`, because a name may carry a comma."""
    (one,) = parse_daytimer_mode_list('0:mode=7;name="Holiday, long weekend"')
    assert one.mode == 7
    assert one.name == "Holiday, long weekend"
    assert parse_daytimer_mode_list("garbage") == ()
    assert parse_daytimer_mode_list("") == ()
    assert parse_daytimer_mode_list("   ") == ()
    assert parse_daytimer_mode_list(None) == ()
    assert parse_daytimer_mode_list(7) == ()
    assert parse_daytimer_mode_list('0:mode=-1;name="Negative"') == (DaytimerMode(slot=0, mode=-1, name="Negative"),)
    assert parse_daytimer_mode_list("0:mode=1;name=Bare") == (DaytimerMode(slot=0, mode=1, name="Bare"),)
    assert parse_daytimer_mode_list('junk,1:mode=2;name="Second"') == (DaytimerMode(slot=1, mode=2, name="Second"),)


# --- states and details ----------------------------------------------------


def test_states_name_the_documented_roles() -> None:
    name = "A11 Digital Schedule"
    states = _fixture_block(Daytimer, name).typed_states
    for role, key in (
        (states.mode_list, "modeList"),
        (states.mode, "mode"),
        (states.override, "override"),
        (states.value, "value"),
        (states.entries_and_default_value, "entriesAndDefaultValue"),
        (states.reset_active, "resetActive"),
        (states.needs_activation, "needsActivation"),
    ):
        assert role == _fixture_value(name, key), key
    assert _block(Daytimer).typed_states == DaytimerStates()
    assert _block(Daytimer).typed_states.override is None, "no override role, so no reading - never a clock [S]"


def test_details_read_the_display_configuration() -> None:
    digital = _fixture_block(Daytimer, "A11 Digital Schedule").typed_details
    assert digital.analog is False
    assert digital.text_on == "A11 On"
    assert digital.text_off == "A11 Off"
    assert digital.format is None
    pool = _fixture_block(PoolDaytimer, "A11 Pool Schedule").typed_details
    assert pool.analog is True
    assert pool.format == "%.0f"
    assert pool.text_on is None
    plain = _fixture_block(Daytimer, "A11 Plain Text Schedule").typed_details
    assert plain.text_on is None, "`text` that is not an object carries no on/off text [S]"
    assert plain.analog is False
    assert _block(Daytimer, details={"analog": "true", "text": {"on": "On"}}).typed_details.analog is True
    assert _block(Daytimer, details={"analog": 1}).typed_details.analog is True
    assert _block(Daytimer, details={"analog": "off"}).typed_details.analog is False
    assert _block(Daytimer, details={"text": "not-an-object"}).typed_details.text_off is None
    assert _block(Daytimer, details={"text": {"on": 5}}).typed_details.text_on is None
    assert _block(Daytimer).typed_details == DaytimerDetails()


# --- the entry values per family ------------------------------------------


def test_plain_daytimer_entry_values() -> None:
    schedule = DaytimerSchedule(default_value=0.0, entries=(_entry(value=0.0), _entry(value=37.5)))
    assert [entry.value for entry in schedule.entries] == [0.0, 37.5], "0/1 digital, else analog [D 2324-2333]"


def test_irc_v1_daytimer_entry_values_are_temperature_ids() -> None:
    """0 Economy ... 7 Manual; anything else names no id [D §IRC v1 3339-3348]."""
    for code in range(8):
        assert IRCDaytimer.temperature_id_at(_entry(value=code)) == code
    assert IRCDaytimer.temperature_id_at(_entry(value="3")) is None
    assert IRCDaytimer.temperature_id_at(_entry(value=8)) is None
    assert IRCDaytimer.temperature_id_at(_entry(value=-1)) is None
    assert IRCDaytimer.temperature_id_at(_entry(value=21.5)) is None
    assert IRCDaytimer.temperature_id_at(_entry(value=True)) is None
    block = _block(IRCDaytimer)
    assert block.command_pulse() == "pulse"


def test_irc_v2_daytimer_entry_values() -> None:
    block = _block(IRCV2Daytimer)
    packed = block.entry_temperature(_entry(value=57648))
    assert packed == unpack_custom_temperature(57648)
    assert packed is not None
    assert packed.temperature == 22.5
    assert block.entry_temperature(_entry(value=1)) is None, "a plain temperature id carries no custom target"
    assert block.entry_temperature(_entry(value="warm")) is None
    assert block.entry_temperature(_entry(value=True)) is None
    assert irc_v2_entry_temperature(_entry(value=57648)) == packed


def test_pool_daytimer_entry_values_name_a_cycle() -> None:
    """The entry value is the cycle to run while the entry is active [D §Pool Daytimer 2435-2439]."""
    assert PoolDaytimer.cycle_id(_entry(value=0)) == 0
    assert PoolDaytimer.cycle_id(_entry(value=4)) == 4
    assert PoolDaytimer.cycle_id(_entry(value=-1)) is None
    assert PoolDaytimer.cycle_id(_entry(value=1.5)) is None
    assert PoolDaytimer.cycle_id(_entry(value="2")) is None
    assert PoolDaytimer.cycle_id(_entry(value=True)) is None
    # A hand-built integer beyond the float range names no cycle: the reader's
    # unreadable value, not a bare OverflowError from the float detour (L.5i).
    assert PoolDaytimer.cycle_id(_entry(value=10**400)) is None
    assert PoolDaytimer.cycle_id(_entry(value=-(10**400))) is None
    # The boundary itself still decodes: an integer within the float range
    # keeps every digit it carries.
    assert PoolDaytimer.cycle_id(_entry(value=10**308)) == 10**308


# --- the registry and the frozen names ------------------------------------


def test_the_four_types_are_registered() -> None:
    assert list(TYPES) == [Daytimer, IRCDaytimer, IRCV2Daytimer, PoolDaytimer]
    for cls in TYPES:
        assert CONTROL_TYPES[cls.loxone_type] is cls
    assert issubclass(IRCDaytimer, Daytimer)
    assert issubclass(IRCV2Daytimer, Daytimer)
    assert issubclass(PoolDaytimer, Daytimer)


def test_schedule_writers_stay_out_of_scope() -> None:
    """`set/...`, `modeslist` and the cooling variants are post-1.0 builders [S WP-R §5.6]."""
    forbidden = ("command_set_schedule", "command_set", "command_modeslist", "command_setc")
    assert all(not hasattr(Daytimer, name) for name in forbidden)


# --- properties ------------------------------------------------------------


@given(st.integers(min_value=0, max_value=1439), st.integers(min_value=0, max_value=1439))
@settings(max_examples=80)
def test_window_bounds_hold_for_every_pair_of_bounds(start: int, end: int) -> None:
    """`from` inclusive, `to` exclusive, equal bounds empty, an inverted pair wraps [I — LC-F.10-5, LC-A.11-9]."""
    entry = _entry(from_minutes=start, to_minutes=end)
    probe = (start, (start + 1) % 1440, end, (end + 1) % 1440, 0, 720)
    if start == end:
        assert not any(entry_covers_minute(entry, minute) for minute in probe), "equal bounds cover nothing"
        return
    assert entry_covers_minute(entry, start) is True
    assert entry_covers_minute(entry, end) is False
    if start < end:
        # A plain window and the night window that is its complement cover every
        # minute exactly once between them - the tiling the reading has to give.
        complement = _entry(from_minutes=end, to_minutes=start)
        for minute in probe:
            assert entry_covers_minute(entry, minute) is not entry_covers_minute(complement, minute)
    else:
        assert entry_covers_minute(entry, 0) is True or entry_covers_minute(entry, 1439) is True


@given(st.binary(max_size=48) | st.text(max_size=48) | st.integers())
@settings(max_examples=60)
def test_mode_list_parsing_never_raises(raw: object) -> None:
    """A state text can never crash a consumer [D §Daytimer 2334-2337 + S]."""
    records = parse_daytimer_mode_list(raw)
    assert all(isinstance(record, DaytimerMode) for record in records)


@given(st.integers(min_value=0, max_value=6))
def test_weekday_base_is_the_only_flip(weekday: int) -> None:
    """One constant decides the weekday ids, and an entry carrying one is found [I — LC-A.11-8]."""
    day = date(2025, 1, 6) + timedelta(days=weekday)
    mode = daytimer_mode_for_date(day)
    assert int(mode) == DAYTIMER_WEEKDAY_MODE_BASE + day.weekday()
    assert mode in tuple(DayMode)
    schedule = DaytimerSchedule(default_value=0.0, entries=(_entry(mode=int(mode), from_minutes=0, to_minutes=1),))
    assert schedule.is_on_at(_moment(day, 0, 0)) is True
    assert schedule.is_on_at(_moment(day + timedelta(days=1), 0, 0)) is False


# --- the frozen interface ---------------------------------------------------

_STUB = _ROOT / "docs/provenance/interface/aioloxone/controls/daytimer.pyi"
_SOURCE = _ROOT / "src/aioloxone/controls/daytimer.py"


def _stub_declarations(path: Path) -> tuple[dict[str, list[str]], set[str]]:
    """Read the frozen interface stub: fields per class, and every declared name."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    declared: dict[str, list[str]] = {}
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            names.add(node.name)
            declared[node.name] = [
                stmt.target.id
                for stmt in node.body
                if isinstance(stmt, ast.AnnAssign)
                and isinstance(stmt.target, ast.Name)
                and "ClassVar" not in ast.dump(stmt.annotation)
            ]
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            names.add(node.name)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return declared, names


#: ``docs/provenance/interface/`` is repository evidence - the frozen API
#: snapshots this package is compared against - and it does not ship in the
#: sdist (WP-P.9, finding L-M9). In a checkout these run; in an extracted sdist
#: they skip with a reason instead of failing on a missing file, so the archive's
#: own suite stays green for a packager.
_NEEDS_THE_SNAPSHOT = pytest.mark.skipif(
    not _STUB.exists(), reason="the interface snapshots are repository evidence and do not ship in the sdist"
)


@_NEEDS_THE_SNAPSHOT
def test_every_interface_name_exists() -> None:
    """The pinned snapshot names nothing that this lane dropped."""
    _, names = _stub_declarations(_STUB)
    assert names, "the stub snapshot must exist"
    missing = sorted(name for name in names if not hasattr(daytimer_module, name))
    assert missing == []


@_NEEDS_THE_SNAPSHOT
def test_view_field_names_match_the_frozen_interface() -> None:
    """`interface_check.py` pins functions; the view field names are pinned here."""
    declared, _ = _stub_declarations(_STUB)
    inherited = {field.name for field in fields(Control)}
    checked = 0
    for class_name, stub_fields in declared.items():
        declared_class = getattr(daytimer_module, class_name)
        if not is_dataclass(declared_class):
            continue
        checked += 1
        # A Control subclass inherits the base field names; a plain view keeps all of its own.
        skip = inherited if isinstance(declared_class, type) and issubclass(declared_class, Control) else set()
        own = [field.name for field in fields(declared_class) if field.name not in skip]
        assert own == stub_fields, class_name
    assert checked >= 4, "the schedule, the two views and the four control classes are checked"


@_NEEDS_THE_SNAPSHOT
def test_no_public_name_beyond_the_snapshot() -> None:
    """Every public name this module defines is one the frozen snapshot declares.

    A public name the owner has not pinned would be a second surface for the same
    behaviour, and the daytimer lane's classes reach their schedule view through
    the names the snapshot already carries.
    """
    _, names = _stub_declarations(_STUB)
    declared_names = names | _stub_all_names(_STUB)
    own_public = _module_public_names(_SOURCE)
    extra = sorted(own_public - declared_names)
    assert extra == [], f"public names the snapshot does not declare: {extra}"
    assert set(daytimer_module.__all__) <= declared_names


def _stub_annotations(path: Path) -> dict[str, str]:
    """The module-level annotations the snapshot carries, as source text."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.target.id: ast.unparse(node.annotation)
        for node in tree.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }


@_NEEDS_THE_SNAPSHOT
def test_module_annotations_match_the_snapshot() -> None:
    """A module-level constant keeps the snapshot's own annotation.

    The snapshot pins `TYPES` as a plain `tuple[type[Control], ...]` while the
    minute counts are `Final[...]`: `Final` here would be a different declaration
    than the one the owner froze, and `interface_check.py` reads the annotation.
    """
    pinned = _stub_annotations(_STUB)
    written = _stub_annotations(_SOURCE)
    drift = {name: (pinned[name], written.get(name)) for name in pinned if written.get(name) != pinned[name]}
    assert drift == {}


def _stub_all_names(path: Path) -> set[str]:
    """The snapshot's own ``__all__`` - the names it re-exports without declaring."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            values = (element for element in getattr(node.value, "elts", []) if isinstance(element, ast.Constant))
            return {element.value for element in values if isinstance(element.value, str)}
    return set()


def _module_public_names(path: Path) -> set[str]:
    """The names one module defines at top level and does not underscore."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            if not node.name.startswith("_"):
                found.add(node.name)
        elif isinstance(node, ast.Assign):
            found.update(
                target.id for target in node.targets if isinstance(target, ast.Name) and not target.id.startswith("_")
            )
        elif isinstance(node, ast.AnnAssign):
            target = node.target
            if isinstance(target, ast.Name) and not target.id.startswith("_"):
                found.add(target.id)
    return found
