"""WP-A.11 daytimers: A.3's decoded table entries become a queryable schedule.

The fork threw the identifier-4 table away (``message.py:262`` returned ``{}``
[O]), so this model is built from *Structure File* v17 plus A.3's decoder.
Times are minutes since local midnight [D]; the calendar half (which mode id
is which weekday) is inferred and lives behind :func:`daytimer_mode_for_date`
(LC-A.11-8), and a window whose ``to`` precedes its ``from`` is read as
wrapping past midnight (LC-A.11-9).
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest

from aioloxone.contract import DaytimerEntry, DaytimerEvent
from aioloxone.controls.climate import packed_custom_temperature
from aioloxone.controls.daytimer import (
    DAYTIMER_MINUTES_PER_DAY,
    DAYTIMER_WEEKDAY_MODE_BASE,
    DayMode,
    Daytimer,
    DaytimerSchedule,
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
from aioloxone.protocol.tables import DaytimerTableEntry
from aioloxone.structure import Structure, parse_structure
from aioloxone.structure.model import Control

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
def ircv2_daytimer(a11_structure: Structure) -> IRCV2Daytimer:
    control = by_suffix(dict(a11_structure.all_controls), "0002")
    assert isinstance(control, IRCV2Daytimer)
    return control


@pytest.fixture(scope="session")
def legacy_irc_daytimer(a11_structure: Structure) -> IRCDaytimer:
    control = by_suffix(dict(a11_structure.all_controls), "000c")
    assert isinstance(control, IRCDaytimer)
    return control


@pytest.fixture(scope="session")
def daytimer_digital(a11_structure: Structure) -> Daytimer:
    control = by_suffix(dict(a11_structure.all_controls), "000d")
    assert isinstance(control, Daytimer)
    return control


@pytest.fixture(scope="session")
def daytimer_plain_text(a11_structure: Structure) -> Daytimer:
    control = by_suffix(dict(a11_structure.all_controls), "000e")
    assert isinstance(control, Daytimer)
    return control


@pytest.fixture(scope="session")
def pool_daytimer(a11_structure: Structure) -> PoolDaytimer:
    control = by_suffix(dict(a11_structure.all_controls), "000f")
    assert isinstance(control, PoolDaytimer)
    return control


MONDAY = date(2026, 1, 5)
TUESDAY = date(2026, 1, 6)
SUNDAY = date(2026, 1, 4)
SATURDAY = date(2026, 1, 3)


def entry(
    mode: int,
    from_minutes: int,
    to_minutes: int,
    value: float = 1.0,
    *,
    need_activate: int = 0,
) -> DaytimerEntry:
    return DaytimerEntry(
        mode=mode,
        from_minutes=from_minutes,
        to_minutes=to_minutes,
        need_activate=need_activate,
        value=value,
    )


# ---------------------------------------------------------------------------
# Which mode id belongs to which day
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("day", "mode"),
    [
        (MONDAY, DayMode.MONDAY),
        (TUESDAY, DayMode.TUESDAY),
        (date(2026, 1, 7), DayMode.WEDNESDAY),
        (date(2026, 1, 8), DayMode.THURSDAY),
        (date(2026, 1, 9), DayMode.FRIDAY),
        (SATURDAY, DayMode.SATURDAY),
        (SUNDAY, DayMode.SUNDAY),
    ],
)
def test_weekday_mode_ids_run_from_three_to_nine(day: date, mode: DayMode) -> None:
    """The documented priority list ends with "all weekdays from 3-9" [D hint]."""
    assert daytimer_mode_for_date(day) is mode
    assert DAYTIMER_WEEKDAY_MODE_BASE == 3
    assert mode == 3 + day.weekday()


# ---------------------------------------------------------------------------
# The proprietary modeList text
# ---------------------------------------------------------------------------


def test_mode_list_uses_the_documents_own_example() -> None:
    modes = parse_daytimer_mode_list('0:mode=0;name="Feiertag",1:mode=1;name="Urlaub"')
    assert [(mode.slot, mode.mode, mode.name) for mode in modes] == [
        (0, 0, "Feiertag"),
        (1, 1, "Urlaub"),
    ]


def test_mode_list_keeps_a_name_that_contains_a_comma() -> None:
    modes = parse_daytimer_mode_list('0:mode=0;name="Holiday, long",7:mode=7;name="Work"')
    assert [mode.name for mode in modes] == ["Holiday, long", "Work"]
    assert [mode.mode for mode in modes] == [0, 7]


def test_mode_list_without_a_mode_field_uses_the_slot() -> None:
    (mode,) = parse_daytimer_mode_list("3:name='Weekend'")
    assert (mode.slot, mode.mode) == (3, 3)


@pytest.mark.parametrize(
    "raw",
    [None, "", "not a list", "0:no-name", 'x:mode=0;name="Bad"', '0:mode=x;name="Bad"'],
)
def test_mode_list_is_tolerant(raw: object) -> None:
    """A platform must never crash on a state it cannot read [O fork PC-16]."""
    assert parse_daytimer_mode_list(raw) == ()


# ---------------------------------------------------------------------------
# Entry windows
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("from_minutes", "to_minutes", "minute", "expected"),
    [
        (480, 1020, 479, False),
        (480, 1020, 480, True),
        (480, 1020, 1019, True),
        (480, 1020, 1020, False),
        (1320, 360, 1320, True),
        (1320, 360, 1439, True),
        (1320, 360, 0, True),
        (1320, 360, 359, True),
        (1320, 360, 360, False),
        (1320, 360, 700, False),
        (600, 600, 600, False),
        (0, DAYTIMER_MINUTES_PER_DAY, 0, True),
        (0, DAYTIMER_MINUTES_PER_DAY, 1439, True),
    ],
)
def test_entry_windows_including_the_midnight_wrap(
    from_minutes: int,
    to_minutes: int,
    minute: int,
    expected: bool,  # noqa: FBT001 - pytest parametrisation
) -> None:
    """``to`` before ``from`` is a night window — the only reading that fits [I]."""
    window = entry(3, from_minutes, to_minutes)
    assert entry_covers_minute(window, minute) is expected


# ---------------------------------------------------------------------------
# The schedule
# ---------------------------------------------------------------------------


def schedule(*, default_value: float, entries: tuple[DaytimerEntry, ...] = ()) -> DaytimerSchedule:
    return DaytimerSchedule(default_value=default_value, entries=entries)


def test_schedule_from_a_decoded_table_record() -> None:
    """A.3's decoder output is the input; the schedule adds no clock of its own [D]."""
    record = DaytimerTableEntry(
        uuid="a1100000-0000-4000-8000-0000000000000002",
        default_value=0.0,
        timers=(entry(3, 480, 1020, 1.0), entry(9, 1320, 360, 0.0, need_activate=1)),
    )
    made = DaytimerSchedule.from_table_entry(record, needs_activation=True)
    assert made.default_value == 0.0
    assert made.needs_activation is True
    assert made.entries == record.timers

    event = DaytimerEvent(
        uuid=record.uuid,
        default_value=21.5,
        entries=(entry(4, 0, 60, 2.0),),
    )
    from_event = DaytimerSchedule.from_event(event)
    assert from_event.default_value == 21.5
    assert from_event.entries == event.entries
    assert from_event.needs_activation is False


def test_entries_for_a_day_are_the_weekday_plus_what_the_caller_declares() -> None:
    made = schedule(
        default_value=0.0,
        entries=(
            entry(3, 480, 1020, 1.0),
            entry(4, 480, 1020, 2.0),
            entry(0, 0, 1440, 3.0),
            entry(9, 1320, 360, 4.0),
        ),
    )
    assert [timer.value for timer in made.entries_for(MONDAY)] == [1.0]
    assert [timer.value for timer in made.entries_for(SUNDAY)] == [4.0]
    assert [timer.value for timer in made.entries_for(SATURDAY)] == []
    assert [timer.value for timer in made.entries_for(MONDAY, extra_modes=frozenset({0}))] == [1.0, 3.0]


def test_active_entry_and_value_follow_the_clock_the_caller_passes() -> None:
    made = schedule(
        default_value=17.0,
        entries=(entry(3, 480, 1020, 22.5), entry(3, 1320, 360, 18.0)),
    )
    assert made.active_entry(datetime(2026, 1, 5, 8, 0)) == made.entries[0]
    assert made.value_at(datetime(2026, 1, 5, 8, 0)) == 22.5
    assert made.value_at(datetime(2026, 1, 5, 7, 59)) == 17.0
    assert made.value_at(datetime(2026, 1, 5, 23, 30)) == 18.0
    assert made.value_at(datetime(2026, 1, 5, 1, 0)) == 18.0
    assert made.active_entry(datetime(2026, 1, 4, 8, 0)) is None


def test_a_digital_daytimer_is_on_while_an_entry_covers_the_moment() -> None:
    """[D] "digital daytimers outputs are On as long as an entry exists" [D]."""
    made = schedule(default_value=0.0, entries=(entry(3, 480, 1020, 0.0),))
    assert made.is_on_at(datetime(2026, 1, 5, 9, 0)) is True
    assert made.is_on_at(datetime(2026, 1, 5, 17, 0)) is False
    assert made.is_on_at(datetime(2026, 1, 5, 9, 0), extra_modes=frozenset({7})) is True


def test_an_empty_table_is_a_valid_schedule() -> None:
    made = schedule(default_value=0.0)
    assert made.entries == ()
    assert made.entries_for(MONDAY) == ()
    assert made.active_entry(datetime(2026, 1, 5, 9, 0)) is None
    assert made.value_at(datetime(2026, 1, 5, 9, 0)) == 0.0
    assert made.is_on_at(datetime(2026, 1, 5, 9, 0)) is False


# ---------------------------------------------------------------------------
# IRCv2 entry values
# ---------------------------------------------------------------------------


def test_ircv2_entry_value_is_a_temperature_id_or_a_packed_target() -> None:
    plain = entry(3, 480, 1020, 1.0)
    decoded = irc_v2_entry_temperature(plain)
    assert decoded is not None
    assert decoded.is_custom is False
    assert decoded.mode == 1

    packed = entry(3, 480, 1020, float(packed_custom_temperature(22.5, heating=True, cooling=False)))
    decoded = irc_v2_entry_temperature(packed)
    assert decoded is not None
    assert decoded.temperature == 22.5
    assert decoded.heating_allowed is True
    assert decoded.cooling_allowed is False


def test_ircv2_entry_value_that_is_not_a_number_is_unknown() -> None:
    """A NaN on the wire decodes to "unknown", not to a 0 °C target [X fork PC-30]."""
    assert irc_v2_entry_temperature(entry(3, 0, 60, math.nan)) is None


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def test_daytimer_commands(daytimer_digital: Daytimer) -> None:
    """``pulse``, ``default/{value}``, ``startOverride/{value}/{secs}``, ``stopOverride`` [D]."""
    assert start_override_command(22.5, 3600) == "startOverride/22.5/3600"
    assert start_override_command(22.0, 0) == "startOverride/22/0"
    assert stop_override_command() == "stopOverride"
    assert pulse_command() == "pulse"
    assert default_value_command(8) == "default/8"
    assert default_value_command(21.5) == "default/21.5"
    assert daytimer_digital.command_start_override(21.5, 60) == "startOverride/21.5/60"
    assert daytimer_digital.command_stop_override() == "stopOverride"
    assert daytimer_digital.command_pulse() == "pulse"
    assert daytimer_digital.command_default_value(8.0) == "default/8"


# ---------------------------------------------------------------------------
# Typed controls
# ---------------------------------------------------------------------------


def test_digital_daytimer_states_and_details(daytimer_digital: Daytimer) -> None:
    states = daytimer_digital.typed_states
    assert states.entries_and_default_value == "a110000d-0000-4000-8000-0000000000000005"
    assert states.mode_list is not None
    assert states.needs_activation is not None
    assert states.reset_active is not None
    details = daytimer_digital.typed_details
    assert details.analog is False
    assert details.text_on == "A11 On"
    assert details.text_off == "A11 Off"
    assert details.format is None
    made = daytimer_digital.schedule(
        DaytimerTableEntry(
            uuid="a1100000-0000-4000-8000-000000000000000d",
            default_value=0.0,
            timers=(entry(3, 480, 1020, 0.0),),
        ),
        needs_activation=True,
    )
    assert made.needs_activation is True
    assert made.entries == (entry(3, 480, 1020, 0.0),)


def test_a_plain_string_text_is_read_into_both_directions(daytimer_plain_text: Daytimer) -> None:
    """Some structure variants carry one text instead of on/off [O]."""
    details = daytimer_plain_text.typed_details
    assert details.text_on == "A11 Schedule"
    assert details.text_off == "A11 Schedule"
    assert details.analog is False
    assert daytimer_plain_text.typed_states.mode_list is None
    assert daytimer_plain_text.typed_states.entries_and_default_value is None


def test_analog_daytimers_keep_their_format(pool_daytimer: PoolDaytimer) -> None:
    assert pool_daytimer.typed_details.analog is True
    assert pool_daytimer.typed_details.format == "%.0f"
    assert pool_daytimer.typed_details.text_on is None


def test_irc_daytimer_entry_value_is_a_temperature_id(legacy_irc_daytimer: IRCDaytimer) -> None:
    """0 Economy … 7 Manual: an id, not a temperature [D Intelligent Room Controller]."""
    assert IRCDaytimer.temperature_id_at(entry(3, 480, 1020, 4.0)) == 4
    assert IRCDaytimer.temperature_id_at(entry(3, 480, 1020, 0.0)) == 0
    assert IRCDaytimer.temperature_id_at(entry(3, 480, 1020, 21.5)) is None
    assert legacy_irc_daytimer.typed_states.entries_and_default_value is not None
    assert isinstance(legacy_irc_daytimer, Daytimer)


def test_ircv2_daytimer_decodes_its_own_entries(ircv2_daytimer: IRCV2Daytimer) -> None:
    packed = entry(3, 480, 1020, float(packed_custom_temperature(21.5, heating=False, cooling=True)))
    decoded = ircv2_daytimer.entry_temperature(packed)
    assert decoded is not None
    assert decoded.temperature == 21.5
    assert decoded.cooling_allowed is True
    assert ircv2_daytimer.typed_details.analog is True
    assert ircv2_daytimer.typed_details.format == "%.1f °C"


def test_pool_daytimer_entry_value_selects_the_cycle(pool_daytimer: PoolDaytimer) -> None:
    """The analog value picks the cycle (Backwash, Filter, …) [D Pool Daytimer]."""
    assert PoolDaytimer.cycle_id(entry(3, 480, 1020, 2.0)) == 2
    assert PoolDaytimer.cycle_id(entry(3, 480, 1020, 1.5)) is None
    assert pool_daytimer.command_default_value(2.0) == "default/2"


def test_daytimer_types_registered_and_used_by_the_parser(a11_structure: Structure) -> None:
    """The four daytimer types map to the classes, sub-controls included."""
    controls = a11_structure.all_controls.values()
    assert {control.type for control in controls} >= {"Daytimer", "IRCDaytimer", "IRCV2Daytimer", "PoolDaytimer"}
    assert {type(control) for control in controls} >= {Daytimer, IRCDaytimer, IRCV2Daytimer, PoolDaytimer}


def test_an_entry_value_that_is_not_a_number_has_no_id() -> None:
    """A malformed entry value reads as "no id", never as temperature id 0."""
    assert IRCDaytimer.temperature_id_at(entry(3, 0, 60, "comfort")) is None  # type: ignore[arg-type]
    assert PoolDaytimer.cycle_id(entry(3, 0, 60, "filter")) is None  # type: ignore[arg-type]
