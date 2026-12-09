"""Daytimer controls: `Daytimer`, `IRCDaytimer`, `IRCV2Daytimer`, `PoolDaytimer`.

Rebuilt from `docs/spec/controls/daytimer.md` plus the shared conventions of
`docs/spec/controls/README.md`. Evidence tags are the README's: [D] Loxone
*Structure File* v17, [O] a `LIVE-CHECKS.md` observation, [R] the Config
17.2.8.28 census, [I] inferred — each behind the one named constant or class
variable its section names, with the `LC-<id>` question that can settle it; `[S]`
marks a specification decision.

A daytimer's schedule is **not** in the structure file: the entries arrive as the
binary identifier-4 table on the push connection, which the protocol layer
decodes into `{uuid, default_value, timers}`. This module turns that record (or
the contract's :class:`~aioloxone.contract.DaytimerEvent`) into a schedule view,
and it reads **no clock** — every query takes a caller-supplied date or datetime
[S daytimer.md §Where the entries live].
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from typing import TYPE_CHECKING, ClassVar, Final

from aioloxone._reading import instant_number
from aioloxone.contract import DaytimerEntry, DaytimerEvent
from aioloxone.controls._shared import whole_number_argument
from aioloxone.controls.climate import (
    CUSTOM_TEMPERATURE_FLAG,
    CustomTemperature,
    format_temperature,
    unpack_custom_temperature,
)
from aioloxone.structure.model import Control

if TYPE_CHECKING:
    from datetime import date, datetime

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

#: Minutes in a day: the minute-of-day domain the shared minutes helper of the
#: protocol layer owns, and the value `to` 1440 renders as `24:00`
#: [D §Daytimer 2371, protocol.md §9.4 — the domain is decided there, not here].
DAYTIMER_MINUTES_PER_DAY: Final[int] = 1440

#: Weekday mode ids start here: `mode = 3 + weekday()`, Monday 3 … Sunday 9.
#: The mode list ends with "all weekdays from 3-9" [D §Daytimer 2372-2376]; the
#: reading itself is [I — **LC-A.11-8**: a one-entry Tuesday schedule settles it,
#: and the same check names the sub-control type strings]. Special-day ids
#: (holiday, vacation) are project-defined and can only come from the caller.
DAYTIMER_WEEKDAY_MODE_BASE: Final[int] = 3

#: The first and last documented IRC v1 temperature id
#: [D §IRC v1 temperatures 3339-3348].
_MIN_ROOM_TEMPERATURE_ID: Final[int] = 0
_MAX_ROOM_TEMPERATURE_ID: Final[int] = 7

#: A duration below this is not a duration; a documented duration floor clamps
#: here (daytimer.md §Commands, README §Arguments out of range).
_MIN_DURATION: Final[int] = 0

#: The lowest pool cycle id a pool daytimer entry can select [D §Pool Daytimer
#: 2435-2439 — the document numbers cycles from 0 and names no upper bound].
_MIN_CYCLE_ID: Final[int] = 0

#: A record of the proprietary `modeList` state: `<slot>:mode=<mode>;name="<name>"`,
#: the document's literal example being
#: `0:mode=0;name="Feiertag",1:mode=1;name="Urlaub"` [D §Daytimer 2334-2337].
_MODE_RECORD: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?P<slot>\d+)\s*:\s*mode\s*=\s*(?P<mode>-?\d+)\s*;\s*name\s*=\s*(?P<name>.*)$",
    re.DOTALL,
)

#: A record boundary sits only in front of the next `<digits>:`, because a name
#: may itself contain a comma [D §Daytimer 2334-2337 + S].
_RECORD_BOUNDARY: Final[re.Pattern[str]] = re.compile(r",(?=\s*\d+\s*:)")


class DayMode(IntEnum):
    """The weekday mode ids of a daytimer mode list [D §Daytimer 2372-2376; I — LC-A.11-8]."""

    MONDAY = 3
    """Monday — weekday id 3, ``date.isoweekday() + 2`` [D §Daytimer 2372-2376; I — LC-A.11-8]."""
    TUESDAY = 4
    """Tuesday — weekday id 4 [D §Daytimer 2372-2376; I — LC-A.11-8]."""
    WEDNESDAY = 5
    """Wednesday — weekday id 5 [D §Daytimer 2372-2376; I — LC-A.11-8]."""
    THURSDAY = 6
    """Thursday — weekday id 6 [D §Daytimer 2372-2376; I — LC-A.11-8]."""
    FRIDAY = 7
    """Friday — weekday id 7 [D §Daytimer 2372-2376; I — LC-A.11-8]."""
    SATURDAY = 8
    """Saturday — weekday id 8 [D §Daytimer 2372-2376; I — LC-A.11-8]."""
    SUNDAY = 9
    """Sunday — weekday id 9, the end of the documented 3-9 run [D §Daytimer 2372-2376; I — LC-A.11-8]."""


def daytimer_mode_for_date(day: date) -> DayMode:
    """Return the mode id a date's weekday carries — one constant, one flip.

    Monday 3 … Sunday 9 [I — **LC-A.11-8**]. Holiday and vacation ids are
    project-defined, so no library code can know them: a caller passes them as
    `extra_modes` [D + S daytimer.md §Mode ids and window bounds].
    """
    return DayMode(DAYTIMER_WEEKDAY_MODE_BASE + day.weekday())


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerMode:
    """One entry of the `modeList` state text: slot, mode id and project name.

    Names are project text, so redaction material [S daytimer.md §The modeList
    state text].
    """

    slot: int
    mode: int
    name: str


def _quoted(value: str) -> str:
    """Strip the document's quotes around a mode name, leaving bare text alone."""
    text = value.strip()
    if len(text) > 1 and text[0] == '"' and text[-1] == '"':
        return text[1:-1]
    return text


def parse_daytimer_mode_list(raw: object) -> tuple[DaytimerMode, ...]:
    """Decode the proprietary `modeList` state text into records.

    A record boundary is recognised only in front of the next `<digits>:`,
    because a name may contain a comma, and anything unparseable is skipped: a
    consumer must never crash on a state text [D §Daytimer 2334-2337 + S].
    """
    if not isinstance(raw, str) or not raw.strip():
        return ()
    modes: list[DaytimerMode] = []
    for part in _RECORD_BOUNDARY.split(raw.strip()):
        match = _MODE_RECORD.match(part)
        if match is None:
            continue
        modes.append(
            DaytimerMode(
                slot=int(match.group("slot")),
                mode=int(match.group("mode")),
                name=_quoted(match.group("name")),
            )
        )
    return tuple(modes)


def _minute_of_day(minute: int) -> int | None:
    """Return the minute of the day, or ``None`` outside the shared domain.

    The minutes-since-midnight domain belongs to the protocol layer
    (`protocol.md` §9.4, reported not wrapped); a value outside it covers no
    window here rather than wrapping around midnight [P — cross-lane pointer].
    """
    if isinstance(minute, bool):
        return None
    try:
        value = int(minute)
    except (OverflowError, TypeError, ValueError):
        return None
    if value < 0 or value >= DAYTIMER_MINUTES_PER_DAY:
        return None
    return value


def entry_covers_minute(entry: DaytimerEntry, minute_of_day: int) -> bool:
    """Whether an entry's window covers a minute of the day.

    `from` is inclusive and `to` exclusive, so consecutive windows tile without
    overlap or gap [I — **LC-F.10-5**; `ctl-dt-002`]. A window whose `to`
    precedes its `from` runs past midnight — the only reading that expresses
    22:00-06:00 [I — **LC-A.11-9**; `ctl-dt-003`] — and equal bounds cover
    **nothing**: an empty window, not an all-day one.
    """
    minute = _minute_of_day(minute_of_day)
    if minute is None:
        return False
    start, end = entry.from_minutes, entry.to_minutes
    if start == end:
        return False
    if start < end:
        return start <= minute < end
    return minute >= start or minute < end


def irc_v2_entry_temperature(entry: DaytimerEntry) -> CustomTemperature | None:
    """Unpack an IRCv2 entry value, or ``None`` when it names a plain mode id.

    An IRCv2 entry value is a temperature id **or** a packed custom temperature
    (0x10 flag, heat/cool permission bits, int16 x 10); the unpacking lives with
    the climate family, so this is the daytimer's only look at it
    [D §IRC Daytimer v2 2383-2421].
    """
    value = entry.value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not int(value) & CUSTOM_TEMPERATURE_FLAG:
        return None
    return unpack_custom_temperature(float(value))


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerSchedule:
    """A daytimer schedule: the value outside every window plus the windows.

    `needs_activation` comes from the `needsActivation` state — while it is set an
    entry does not switch by itself and needs `pulse` [D §Daytimer 2360-2361,
    2351-2352] — and the caller supplies it, because the structure file carries
    only the *role* of that state, not its value.
    """

    default_value: float
    entries: tuple[DaytimerEntry, ...] = ()
    needs_activation: bool = False

    @classmethod
    def from_table_entry(cls, table_entry: DaytimerTableEntry, *, needs_activation: bool = False) -> DaytimerSchedule:
        """Build the view of one decoded identifier-4 table entry."""
        return cls(
            default_value=table_entry.default_value,
            entries=tuple(table_entry.timers),
            needs_activation=needs_activation,
        )

    @classmethod
    def from_event(cls, event: DaytimerEvent, *, needs_activation: bool = False) -> DaytimerSchedule:
        """Build the view of one contract push event."""
        return cls(
            default_value=event.default_value,
            entries=tuple(event.entries),
            needs_activation=needs_activation,
        )

    def entries_for(self, day: date, *, extra_modes: frozenset[int] = frozenset()) -> tuple[DaytimerEntry, ...]:
        """Return the entries that apply on a date: its weekday id plus the caller's modes.

        Special-day ids (holiday, vacation) can only come from the caller — no
        library code knows a project's calendar [D + I — LC-A.11-8].
        """
        wanted = daytimer_mode_for_date(day).value
        return tuple(entry for entry in self.entries if entry.mode == wanted or entry.mode in extra_modes)

    def active_entry(self, moment: datetime, *, extra_modes: frozenset[int] = frozenset()) -> DaytimerEntry | None:
        """Return the first entry covering that moment, or ``None``."""
        minute = moment.hour * 60 + moment.minute
        for entry in self.entries_for(moment.date(), extra_modes=extra_modes):
            if entry_covers_minute(entry, minute):
                return entry
        return None

    def value_at(self, moment: datetime, *, extra_modes: frozenset[int] = frozenset()) -> float:
        """Return the value in force at a moment: the covering entry's, else the default.

        The default value is used only for analog blocks and is the value outside
        every window [D §Daytimer 2344-2346]; a default of 0 is a legitimate
        reading, not absence [S §Improvements].
        """
        entry = self.active_entry(moment, extra_modes=extra_modes)
        return self.default_value if entry is None else entry.value

    def is_on_at(self, moment: datetime, *, extra_modes: frozenset[int] = frozenset()) -> bool:
        """Whether a digital daytimer is on at a moment.

        A digital daytimer is on while *any* entry covers the moment — "digital
        daytimers outputs are 'On' as long as an entry exists" — and such an
        entry's value is always 0, so on-ness comes from the entry existing and
        never from its value [D §Daytimer 2369-2371 + S].
        """
        return self.active_entry(moment, extra_modes=extra_modes) is not None


def start_override_command(value: float, seconds: int) -> str:
    """Build `startOverride/{value}/{howLongInSecs}` [D §Daytimer 2357-2360].

    The value is the daytimer's own value — minutes, level percents, mode ids, per
    unit — so nothing is clamped here. The duration is a **whole number of
    seconds** floored at 0: `90.5` used to become `90` and `nan` became `0`
    (which is a real duration here, not a stop word), so a fraction, ``nan``,
    an infinity, a boolean or a non-number now refuses with
    ``argument_out_of_range`` (finding P.11b-5; README §Arguments out of range,
    daytimer.md §Commands).
    """
    duration = whole_number_argument(seconds, minimum=_MIN_DURATION, clamp=True)
    return f"startOverride/{format_temperature(value)}/{duration}"


def stop_override_command() -> str:
    """Build `stopOverride` [D §Daytimer 2361-2362]."""
    return "stopOverride"


def pulse_command() -> str:
    """Build `pulse`: apply the new value of an entry needing activation [D §Daytimer 2351-2352]."""
    return "pulse"


def default_value_command(value: float) -> str:
    """Build `default/{value}`; the document's own example is `default/8` [D §Daytimer 2353-2356]."""
    return f"default/{format_temperature(value)}"


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerStates:
    """Daytimer state roles: each carries the state's uuid, or inline text.

    `override` 0 means no override timer — a fact the consumer reads, never
    something this module decides by looking at a clock [D §Daytimer 2338-2352 + S].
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
    """Daytimer `details` decoded [D §Daytimer 2324-2333]."""

    analog: bool = False
    format: str | None = None
    text_on: str | None = None
    text_off: str | None = None


def _state_role(states: Mapping[str, str], name: str) -> str | None:
    """Read one state role out of the structure file's role map."""
    value = states.get(name)
    return value if isinstance(value, str) and value else None


_FLAG_WORDS: Final[frozenset[str]] = frozenset({"1", "true", "on"})


def _flag(value: object) -> bool:
    """Read a details flag whose absence means *not set* [D §Daytimer 2324-2333].

    The structure file spells details flags as booleans, numbers or the words
    ``1``/``true``/``on``; every other spelling is *not set* [README §Value
    reading rules 2 and 3].
    """
    if isinstance(value, str):
        return value.strip().lower() in _FLAG_WORDS
    if isinstance(value, bool):
        return value
    reading = instant_number(value)
    return reading is not None and reading != 0


def _text(details: Mapping[str, object], key: str) -> str | None:
    """Read a text details key, ignoring any other shape."""
    value = details.get(key)
    return value if isinstance(value, str) and value else None


def _details_text(details: Mapping[str, object], name: str) -> str | None:
    """Read `details.text.on` / `details.text.off`, tolerating a non-object."""
    text = details.get("text")
    if not isinstance(text, Mapping):
        return None
    value = text.get(name)
    return value if isinstance(value, str) else None


class Daytimer(Control):
    """Daytimer block (`Daytimer`), anchor v17 §Daytimer 2319-2376.

    Entry values are 0/1 for a digital block and the analog value otherwise; the
    display text comes from `details.text.on/off` for a digital block and from
    `details.format` for an analog one [D §Daytimer 2324-2333]. Schedule writes
    (`set/…`, `modeslist`, and the `setc`/`modeslistc` cooling variants) are
    documented but out of modelled scope, so those builders stay additive later
    [D §Daytimer 2363-2372 + S WP-R §5.6].
    """

    loxone_type: ClassVar[str] = "Daytimer"

    @property
    def typed_states(self) -> DaytimerStates:
        """The documented daytimer state roles of this block."""
        states = self.states
        return DaytimerStates(
            mode_list=_state_role(states, "modeList"),
            mode=_state_role(states, "mode"),
            override=_state_role(states, "override"),
            value=_state_role(states, "value"),
            entries_and_default_value=_state_role(states, "entriesAndDefaultValue"),
            reset_active=_state_role(states, "resetActive"),
            needs_activation=_state_role(states, "needsActivation"),
        )

    @property
    def typed_details(self) -> DaytimerDetails:
        """The block's display configuration."""
        details: Mapping[str, object] = self.details
        return DaytimerDetails(
            analog=_flag(details.get("analog")),
            format=_text(details, "format"),
            text_on=_details_text(details, "on"),
            text_off=_details_text(details, "off"),
        )

    def schedule(self, table_entry: DaytimerTableEntry, *, needs_activation: bool = False) -> DaytimerSchedule:
        """Return the schedule view of one decoded table entry.

        `needs_activation` is the caller's live `needsActivation` value: while set,
        an entry does not switch by itself and needs `pulse`
        [D §Daytimer 2360-2361].
        """
        return DaytimerSchedule.from_table_entry(table_entry, needs_activation=needs_activation)

    def command_start_override(self, value: float, seconds: int) -> str:
        """Build this block's `startOverride` command (§Commands)."""
        return start_override_command(value, seconds)

    def command_stop_override(self) -> str:
        """Build `stopOverride` (§Commands)."""
        return stop_override_command()

    def command_pulse(self) -> str:
        """Build `pulse` (§Commands)."""
        return pulse_command()

    def command_default_value(self, value: float) -> str:
        """Build `default/{value}` (§Commands)."""
        return default_value_command(value)


class IRCDaytimer(Daytimer):
    """IRC daytimer (`IRCDaytimer`), anchor v17 §IRC Daytimer 2422-2434.

    Its entry values are v1 temperature ids [D §IRC v1 temperatures 3339-3348].
    Only `Daytimer` and `IRCV2Daytimer` have been seen in real files; this
    registered name rests on the Config census, so the class variable below is the
    flip point if the name is wrong [I — **LC-A.11-8**].
    """

    loxone_type: ClassVar[str] = "IRCDaytimer"

    @staticmethod
    def temperature_id_at(entry: DaytimerEntry) -> int | None:
        """Return the v1 temperature id an entry names, or ``None`` when it names none.

        The table is 0 Economy, 1 Comfort heating, 2 Comfort cooling, 3 Empty
        house, 4 Heat protection, 5 Increased heat, 6 Party, 7 Manual
        [D §IRC v1 3339-3348]; an id outside it is reported as none rather than
        mapped onto the closest row [S README §Value reading 3].
        """
        value = entry.value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        try:
            integral = float(value).is_integer()
        except OverflowError:
            # A hand-built integer beyond the float range names no temperature
            # id; that is an unreadable value, not a bare interpreter error.
            return None
        if not integral:
            return None
        identifier = int(value)
        if identifier < _MIN_ROOM_TEMPERATURE_ID or identifier > _MAX_ROOM_TEMPERATURE_ID:
            return None
        return identifier


class IRCV2Daytimer(Daytimer):
    """IRC daytimer v2 (`IRCV2Daytimer`), anchor v17 §IRC Daytimer v2 2377-2421.

    Its entry values are temperature ids *or* packed custom temperatures; the
    packing and unpacking live with the climate family [D §IRC Daytimer v2
    2383-2421].
    """

    loxone_type: ClassVar[str] = "IRCV2Daytimer"

    def entry_temperature(self, entry: DaytimerEntry) -> CustomTemperature | None:
        """Return the custom temperature an entry carries, or ``None`` (§Entry values)."""
        return irc_v2_entry_temperature(entry)


class PoolDaytimer(Daytimer):
    """Pool daytimer (`PoolDaytimer`), anchor v17 §Pool Daytimer 2435-2439.

    Its entry value names the pool cycle to run while the entry is active
    [D §Pool Daytimer 2435-2439]. The registered name rests on the Config census,
    so the class variable below is the flip point [I — **LC-A.11-8**].
    """

    loxone_type: ClassVar[str] = "PoolDaytimer"

    @staticmethod
    def cycle_id(entry: DaytimerEntry) -> int | None:
        """Return the cycle an entry selects, or ``None`` when its value names none."""
        value = entry.value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        try:
            integral = float(value).is_integer()
        except OverflowError:
            # A hand-built integer beyond the float range names no cycle;
            # that is an unreadable value, not a bare interpreter error.
            return None
        if not integral or value < _MIN_CYCLE_ID:
            return None
        return int(value)


#: The Loxone types this module owns; `aioloxone.controls.build_registry` turns
#: this tuple into the parser's mapping (README §Registration). The last two names
#: are the documented-uncertain ones above [I — LC-A.11-8].
TYPES: tuple[type[Control], ...] = (Daytimer, IRCDaytimer, IRCV2Daytimer, PoolDaytimer)
