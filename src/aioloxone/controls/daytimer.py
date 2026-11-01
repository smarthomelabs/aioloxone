"""Daytimers (schedules): ``Daytimer``, ``IRCDaytimer``, ``IRCV2Daytimer``, ``PoolDaytimer``.

Daytimers are the schedule blocks behind room controllers, pools and every
"Schedule" logic block. Their entries do **not** arrive in the structure
file: they arrive as an identifier-4 event table, decoded by
:func:`aioloxone.protocol.tables.decode_daytimer_table` (A.3) into the
contract's :class:`~aioloxone.contract.DaytimerEntry` — ``mode`` plus
``from_minutes``/``to_minutes`` as **minutes since local midnight** [D].
This module turns those decoded entries into a :class:`DaytimerSchedule`
and builds the documented commands. It stays sans-I/O: a schedule is
queried with a ``date`` or a ``datetime`` the caller passes in, never with
a clock read here (AGENTS.md rule 4).

Provenance: new for the rework. The fork discarded this table
(``message.py:262`` returned ``{}`` [O]), so the model is built from
*Structure File* v17 ("Daytimer", "Intelligent Room Controller Daytimer
v2", "Intelligent Room Controller Daytimer", "Pool Daytimer") plus the
documented binary layout [D], not ported.

Evidence tags follow skill ``loxone-protocol``. The genuinely inferred
parts — which mode id belongs to which calendar day, and what an entry
whose ``to`` precedes its ``from`` means — sit behind the named helpers
:func:`daytimer_mode_for_date` and :func:`entry_covers_minute`, with
``LC-A.11-8`` and ``LC-A.11-9`` in ``LIVE-CHECKS.md``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from typing import TYPE_CHECKING, ClassVar, Final

from aioloxone.contract import DaytimerEntry
from aioloxone.structure.model import Control

from .climate import CustomTemperature, format_temperature, unpack_custom_temperature

if TYPE_CHECKING:
    from datetime import date, datetime

    from aioloxone.contract import DaytimerEvent
    from aioloxone.protocol.tables import DaytimerTableEntry

__all__ = [
    "DAYTIMER_MINUTES_PER_DAY",
    "DAYTIMER_WEEKDAY_MODE_BASE",
    "TYPES",
    "DayMode",
    "Daytimer",
    "DaytimerDetails",
    "DaytimerEntry",
    "DaytimerMode",
    "DaytimerSchedule",
    "DaytimerStates",
    "IRCDaytimer",
    "IRCV2Daytimer",
    "PoolDaytimer",
    "daytimer_mode_for_date",
    "default_value_command",
    "entry_covers_minute",
    "irc_v2_entry_temperature",
    "parse_daytimer_mode_list",
    "pulse_command",
    "start_override_command",
    "stop_override_command",
]

#: [D Daytimer ``set``] "from and to are to be given as minutes since
#: midnight", so one day runs from minute 0 to minute 1439.
DAYTIMER_MINUTES_PER_DAY: Final = 1440

#: [I, D hint] The daytimer ``modeslist`` document says the priority list
#: ends with "all weekdays from 3-9", so the weekday ids are 3 (Monday) … 9
#: (Sunday); ids 0-2 are the project's special days (its example names 0
#: "Feiertag" and 1 "Urlaub") and cannot be derived from a date. Unverified
#: mapping: LC-A.11-8.
DAYTIMER_WEEKDAY_MODE_BASE: Final = 3

#: A record of the proprietary ``modeList`` text starts with ``<digits>:``.
_MODE_RECORD_START: Final = re.compile(r"(?:^|,)\s*\d+\s*:")


class DayMode(IntEnum):
    """The weekday half of the daytimer mode ids [I] — see LC-A.11-8."""

    MONDAY = 3
    TUESDAY = 4
    WEDNESDAY = 5
    THURSDAY = 6
    FRIDAY = 7
    SATURDAY = 8
    SUNDAY = 9


def daytimer_mode_for_date(day: date) -> DayMode:
    """Return the daytimer mode id that belongs to a calendar date. [I].

    ``date.weekday()`` is 0 on Monday and the documented weekday ids start
    at 3 [D hint], so Monday is 3 … Sunday is 9. Special days (holiday,
    vacation — ids 0-2 in the document's example, project-named through the
    ``modeList`` state [D]) override the weekday, and only a consumer that
    knows the project's calendar can say so: pass them to
    :meth:`DaytimerSchedule.entries_for` as ``extra_modes``.

    Unverified: LC-A.11-8 (one real structure file with a daytimer settles
    the mapping; the type strings of the daytimer sub-controls are asked in
    the same entry).
    """
    return DayMode(DAYTIMER_WEEKDAY_MODE_BASE + day.weekday())


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerMode:
    """One entry of the ``modeList`` text of a daytimer [D Daytimer]."""

    slot: int
    mode: int
    name: str


def parse_daytimer_mode_list(raw: object) -> tuple[DaytimerMode, ...]:
    """Parse Loxone's proprietary ``modeList`` text tolerantly. [D, O].

    The document gives the shape literally
    (``0:mode=0;name="Feiertag",1:mode=1;name="Urlaub"`` [D Daytimer
    ``modeList``]): comma-separated ``slot:mode=N;name="…"`` records. A name
    can contain a comma, so a split happens only in front of the next
    ``<digits>:``. Unparseable records are skipped; ``None`` gives ``()``
    (a platform must never crash on a state [O fork PC-16]).

    The text arrives as the value of the ``modeList`` *state* [D], not in
    ``details``.
    """
    if raw is None:
        return ()
    text = raw if isinstance(raw, str) else str(raw)
    modes: list[DaytimerMode] = []
    for record in _split_mode_records(text):
        parsed = _parse_mode_record(record)
        if parsed is not None:
            modes.append(parsed)
    return tuple(modes)


def _split_mode_records(text: str) -> list[str]:
    """Split the mode-list text at each record start (names may hold commas)."""
    starts = [match.start() for match in _MODE_RECORD_START.finditer(text)]
    if not starts:
        return [text] if text.strip() else []
    bounds = [*starts, len(text)]
    return [text[bounds[index] : bounds[index + 1]].strip().strip(",").strip() for index in range(len(starts))]


def _parse_mode_record(record: str) -> DaytimerMode | None:
    """Parse one ``slot:mode=N;name="text"`` record, ``None`` when it is malformed."""
    slot_text, separator, body = record.partition(":")
    if not separator:
        return None
    fields: dict[str, str] = {}
    for part in body.split(";"):
        key, assign, value = part.partition("=")
        if assign:
            fields[key.strip()] = value.strip().strip('"')
    try:
        slot = int(slot_text.strip())
        mode_text = fields.get("mode")
        mode = slot if mode_text is None else int(mode_text)
    except ValueError:
        return None
    name = fields.get("name", "")
    if not name:
        return None
    return DaytimerMode(slot=slot, mode=mode, name=name)


def entry_covers_minute(entry: DaytimerEntry, minute_of_day: int) -> bool:
    """Return whether an entry is active at ``minute_of_day`` (0-1439). [D, I].

    Times are minutes since local midnight [D]. An entry whose ``to`` is
    *before* its ``from`` is read as wrapping past midnight [I]: that is the
    only reading that makes a night window (22:00-06:00) expressible, but
    the document never states it — LC-A.11-9. Equal bounds cover nothing
    (an empty window, not an all-day one).
    """
    from_minute = entry.from_minutes
    to_minute = entry.to_minutes
    if from_minute <= to_minute:
        return from_minute <= minute_of_day < to_minute
    return minute_of_day >= from_minute or minute_of_day < to_minute


def irc_v2_entry_temperature(entry: DaytimerEntry) -> CustomTemperature | None:
    """Decode the value of one IRCv2 daytimer entry. [D IRCv2 daytimer].

    An IRCv2 daytimer is an analog daytimer whose entry values identify the
    target temperature [D]: a temperature/mode id, or — since the "Manual
    Temperature Range in Schedule" addition — a packed custom temperature
    (:func:`~aioloxone.controls.climate.unpack_custom_temperature`).
    ``None`` means the value is not a number.
    """
    try:
        return unpack_custom_temperature(float(entry.value))
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerSchedule:
    """The entries of one daytimer, decoded from an identifier-4 table. [D].

    Build it from a decoded table record (A.3's decoder) or from the
    contract's :class:`~aioloxone.contract.DaytimerEvent` — both carry the
    default value and the timer entries. ``needs_activation`` comes from the
    ``needsActivation`` state [D]: while it is set an entry does not switch
    by itself and the control needs ``pulse`` (:meth:`Daytimer.command_pulse`).
    """

    default_value: float
    entries: tuple[DaytimerEntry, ...] = ()
    needs_activation: bool = False

    @classmethod
    def from_table_entry(cls, table_entry: DaytimerTableEntry, *, needs_activation: bool = False) -> DaytimerSchedule:
        """Build from one record of A.3's daytimer-table decoder. [D]."""
        return cls(
            default_value=table_entry.default_value,
            entries=tuple(table_entry.timers),
            needs_activation=needs_activation,
        )

    @classmethod
    def from_event(cls, event: DaytimerEvent, *, needs_activation: bool = False) -> DaytimerSchedule:
        """Build from the contract's daytimer event (the push-stream shape). [D]."""
        return cls(default_value=event.default_value, entries=tuple(event.entries), needs_activation=needs_activation)

    def entries_for(self, day: date, *, extra_modes: frozenset[int] = frozenset()) -> tuple[DaytimerEntry, ...]:
        """Return the entries scheduled on ``day``, in table order. [D, I].

        An entry belongs to the day when its ``mode`` is that date's weekday
        id (:func:`daytimer_mode_for_date`, [I] → LC-A.11-8) or one of
        ``extra_modes`` — the caller's way of saying "today is a holiday"
        (the project's own ids, 0-2 in the document's example [D]).
        """
        wanted = set(extra_modes) | {int(daytimer_mode_for_date(day))}
        return tuple(entry for entry in self.entries if entry.mode in wanted)

    def active_entry(self, moment: datetime, *, extra_modes: frozenset[int] = frozenset()) -> DaytimerEntry | None:
        """Return the first entry covering ``moment``, or ``None``. [D, I]."""
        minute = moment.hour * 60 + moment.minute
        for entry in self.entries_for(moment.date(), extra_modes=extra_modes):
            if entry_covers_minute(entry, minute):
                return entry
        return None

    def value_at(self, moment: datetime, *, extra_modes: frozenset[int] = frozenset()) -> float:
        """Return the value the daytimer drives at ``moment``. [D].

        A covering entry wins; otherwise the table's default value [D — "a
        default value (used only for analog)"]. For a digital daytimer use
        :meth:`is_on_at` instead: its entry value is 0 or absent [D].
        """
        entry = self.active_entry(moment, extra_modes=extra_modes)
        return self.default_value if entry is None else entry.value

    def is_on_at(self, moment: datetime, *, extra_modes: frozenset[int] = frozenset()) -> bool:
        """Return whether a digital daytimer is "on" at ``moment`` [D].

        "Digital daytimers outputs are 'On' as long as an entry exists" [D],
        so the covering entry's number is irrelevant — covering means on.
        """
        return self.active_entry(moment, extra_modes=extra_modes) is not None


def start_override_command(value: float, seconds: int) -> str:
    """Build ``startOverride/{value}/{howLongInSecs}`` for a daytimer. [D]."""
    return f"startOverride/{format_temperature(value)}/{seconds}"


def stop_override_command() -> str:
    """``stopOverride`` — stops the daytimer's override timer [D]."""
    return "stopOverride"


def pulse_command() -> str:
    """``pulse`` — activates the new value while an entry needs activation [D]."""
    return "pulse"


def default_value_command(value: float) -> str:
    """Build ``default/{value}`` — the analog daytimer's default value [D]."""
    return f"default/{format_temperature(value)}"


# ---------------------------------------------------------------------------
# Typed states and details
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerStates:
    """State uuids of a daytimer and its subclasses [D Daytimer].

    ``entries_and_default_value`` names the state whose *value* is the
    identifier-4 daytimer table (default value plus mode, from/to minutes,
    needActivate, value per entry) [D]; the entries themselves never appear
    in the structure file.
    """

    mode_list: str | None = None
    mode: str | None = None
    override: str | None = None
    value: str | None = None
    entries_and_default_value: str | None = None
    reset_active: str | None = None
    needs_activation: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerDetails:
    """``details`` of a daytimer: analog or digital, plus the texts or format [D].

    ``text_on``/``text_off`` come from ``details.text``, which the document
    shows as an object with ``on``/``off`` [D]; a plain string is read into
    both (a tolerant reading of the same field [O]).
    """

    analog: bool = False
    format: str | None = None
    text_on: str | None = None
    text_off: str | None = None


def _daytimer_details(control: Control) -> DaytimerDetails:
    """Read the daytimer ``details`` (analog format or digital on/off texts). [D]."""
    details = control.details
    raw_text = details.get("text")
    on: str | None = None
    off: str | None = None
    if isinstance(raw_text, str):
        on = raw_text
        off = raw_text
    elif isinstance(raw_text, Mapping):
        on_value = raw_text.get("on")
        off_value = raw_text.get("off")
        on = on_value if isinstance(on_value, str) else None
        off = off_value if isinstance(off_value, str) else None
    raw_format = details.get("format")
    return DaytimerDetails(
        analog=bool(details.get("analog")),
        format=raw_format if isinstance(raw_format, str) else None,
        text_on=on,
        text_off=off,
    )


def _daytimer_states(control: Control) -> DaytimerStates:
    """Map the documented daytimer state names to uuids; missing ones are ``None`` [O]."""
    states = control.states
    return DaytimerStates(
        mode_list=states.get("modeList"),
        mode=states.get("mode"),
        override=states.get("override"),
        value=states.get("value"),
        entries_and_default_value=states.get("entriesAndDefaultValue"),
        reset_active=states.get("resetActive"),
        needs_activation=states.get("needsActivation"),
    )


def _whole_number(value: object) -> int | None:
    """Return a whole number from an entry value, ``None`` for anything else."""
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return int(number) if number == int(number) else None


class Daytimer(Control):
    """Schedule block (``Daytimer``): timed entries with an analog or digital value [D Daytimer].

    Its entries come from the identifier-4 table state named by
    :attr:`DaytimerStates.entries_and_default_value`; A.3 decodes that frame
    and :class:`DaytimerSchedule` is what a consumer works with. The
    calendar half — which mode id means which day — is [I] (LC-A.11-8), and
    calendar entities stay out of scope until after 1.0.
    """

    loxone_type: ClassVar[str] = "Daytimer"

    @property
    def typed_states(self) -> DaytimerStates:
        """Documented state uuids; a missing optional state is ``None`` [O]."""
        return _daytimer_states(self)

    @property
    def typed_details(self) -> DaytimerDetails:
        """Analog flag plus the digital on/off texts or the analog format [D]."""
        return _daytimer_details(self)

    def schedule(self, table_entry: DaytimerTableEntry, *, needs_activation: bool = False) -> DaytimerSchedule:
        """Return the :class:`DaytimerSchedule` for a decoded table record. [D]."""
        return DaytimerSchedule.from_table_entry(table_entry, needs_activation=needs_activation)

    def command_start_override(self, value: float, seconds: int) -> str:
        """``startOverride/{value}/{secs}`` [D]; ``pulse`` applies it when activation is needed."""
        return start_override_command(value, seconds)

    def command_stop_override(self) -> str:
        """``stopOverride`` [D]."""
        return stop_override_command()

    def command_pulse(self) -> str:
        """``pulse`` — apply the new value of an entry that needs activation [D]."""
        return pulse_command()

    def command_default_value(self, value: float) -> str:
        """``default/{value}`` — the analog default value [D]."""
        return default_value_command(value)


class IRCDaytimer(Daytimer):
    """Daytimer of the legacy room controller [D Intelligent Room Controller Daytimer].

    An analog daytimer whose entry value is a *temperature id*, not a
    number: 0 Economy, 1 Comfort Heating, 2 Comfort Cooling, 3 Empty House,
    4 Heat Protection, 5 Increased Heat, 6 Party, 7 Manual [D Intelligent
    Room Controller ``temperatures``]. Its cooling sibling uses ``setc`` and
    ``modeslistc`` [D]; schedule writes are out of scope for A.11.
    """

    loxone_type: ClassVar[str] = "IRCDaytimer"

    @staticmethod
    def temperature_id_at(entry: DaytimerEntry) -> int | None:
        """Return the temperature id of one entry [D], ``None`` for a non-integer value.

        A non-integer value is what an :class:`IRCV2Daytimer` packed custom
        temperature looks like; that family decodes with
        :func:`irc_v2_entry_temperature` instead [D].
        """
        return _whole_number(entry.value)


class IRCV2Daytimer(Daytimer):
    """Daytimer of an ``IRoomControllerV2`` [D Intelligent Room Controller Daytimer v2].

    Analog like its v1 sibling, but the entry value identifies a target
    temperature: a temperature id, or a packed custom temperature
    (:func:`irc_v2_entry_temperature`) that also says whether heating or
    cooling is allowed [D].
    """

    loxone_type: ClassVar[str] = "IRCV2Daytimer"

    def entry_temperature(self, entry: DaytimerEntry) -> CustomTemperature | None:
        """Return one entry's decoded value (temperature id or packed custom target) [D]."""
        return irc_v2_entry_temperature(entry)


class PoolDaytimer(Daytimer):
    """Pool daytimer: the analog value selects the cycle (Backwash, Filter, …) [D Pool Daytimer]."""

    loxone_type: ClassVar[str] = "PoolDaytimer"

    @staticmethod
    def cycle_id(entry: DaytimerEntry) -> int | None:
        """Return the cycle id one entry selects [D], ``None`` for a non-integer value."""
        return _whole_number(entry.value)


TYPES: tuple[type[Control], ...] = (Daytimer, IRCDaytimer, IRCV2Daytimer, PoolDaytimer)
