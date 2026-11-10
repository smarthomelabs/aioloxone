"""Completed messages out of the framer, and their mapping to contract events.

The carrier names are ``docs/spec/protocol.md`` §3.5's kinds plus ``TextFile``
(§10.6), and :func:`to_contract_events` is the **one** mapping of §3.6: the
transport adds no row and invents no event. The mapping is stated as a single
dispatch table over the carriers, which §10.5 requires — the identifier table in
:mod:`aioloxone.protocol.framing` decides which carrier a frame completes, and
this module decides what that carrier means to a consumer; neither restates the
other.

This module converts time (through the single 2009 helper) but never reads a
clock (§1.4), and it never logs (§10.1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from aioloxone.contract import (
    DaytimerEntry,
    DaytimerEvent,
    OutOfService,
    StateValue,
    TextStateEvent,
    WeatherEntry,
    WeatherEvent,
)

if TYPE_CHECKING:
    from aioloxone.protocol.tables import (
        DaytimerTableEntry,
        StateEntry,
        TextEntry,
        WeatherTableEntry,
    )

__all__ = [
    "BinaryFile",
    "DaytimerTable",
    "KeepaliveReply",
    "Message",
    "OutOfService",
    "TextFile",
    "TextReply",
    "TextTable",
    "ValueTable",
    "WeatherTable",
    "expected_events",
    "to_contract_events",
]

#: Stand-in reception instant for a :class:`aioloxone.contract.StateValue`.
#:
#: The protocol layer never reads a clock (§1.4, ``AGENTS.md`` rule 4), so
#: :func:`to_contract_events` cannot stamp a reception time: §3.6's field note
#: says the *transport's* receive instant is injected by the caller, which does
#: ``dataclasses.replace(event, ts=...)`` on the way to a subscriber. Until that
#: replacement happens the value carries this sentinel, and no contract
#: guarantee depends on it — vectors never pin ``ts``.
UNSTAMPED_TS: datetime = datetime(2009, 1, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True, kw_only=True)
class TextReply:
    """Identifier 0's completed body: an LL reply to a command (§3.5).

    It goes to :func:`aioloxone.protocol.ll.parse_ll` and from there to command
    correlation — never to a state subscriber, and never to the file requester
    unless a file request is outstanding (§3.5's file-answer rule, **LC-F.8-1**).
    """

    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class TextFile:
    """Identifier 1's completed body when the body arrived as **text** (§2.2, §3.5).

    A file, not a reply: :class:`TextReply` stays "reply to a text command" and
    :class:`BinaryFile` stays "file whose bytes are not text". Added under
    §10.6 (CG-5's additive-union rule) because §2.2 leaves the identifier a
    text-content file carries unrecorded — the framer stays identifier-faithful
    and the frame type picks between these two carriers.
    """

    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class BinaryFile:
    """Identifier 1's completed body when the body arrived as binary (§2.2)."""

    data: bytes = field(default=b"", repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class ValueTable:
    """Identifier 2's completed body: value records in table order (§5.1)."""

    entries: tuple[StateEntry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TextTable:
    """Identifier 3's completed body: text records in table order (§5.2)."""

    entries: tuple[TextEntry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerTable:
    """Identifier 4's completed body: daytimer records in table order (§5.3)."""

    entries: tuple[DaytimerTableEntry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherTable:
    """Identifier 7's completed body: weather records in table order (§5.4)."""

    entries: tuple[WeatherTableEntry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class KeepaliveReply:
    """Identifier 6: the connection is up, and that is all it says (§8.2)."""


#: The completed messages the framer yields (§3.5 plus §10.6's ``TextFile``).
#: Identifiers 0, 1 and 6 are transport-level and produce no consumer-facing
#: state events [D v16 p. 20 + P — contract v1, §7].
type Message = (
    TextReply
    | TextFile
    | BinaryFile
    | ValueTable
    | TextTable
    | DaytimerTable
    | WeatherTable
    | OutOfService
    | KeepaliveReply
)


def to_contract_events(message: Message) -> tuple[object, ...]:
    """Map one completed message to its contract events, in stream order (§3.6).

    The one mapping of §3.6 — the transport adds no row. ``confirmed=True`` on a
    value entry because the Miniserver reported it on the event stream: the
    contract guarantees ``confirmed`` is never set from a command reply. A text
    table yields :class:`aioloxone.contract.TextStateEvent` **only** — the text
    stream has no float semantics and fabricating ``0.0``/``1.0`` would pose as
    a numeric state [P, §3.6]. A weather record's raw ``lastUpdate`` becomes an
    aware UTC datetime through the single 2009 helper, while a forecast entry's
    ``timestamp`` stays raw (**LC-A.3-3**).

    :func:`expected_events` renders these same rows as the corpus's
    ``expected.jsonl`` lines; the two are tested against each other so they
    cannot drift.
    """
    match message:
        case ValueTable(entries=entries):
            return tuple(StateValue(value=entry.value, ts=UNSTAMPED_TS, confirmed=True) for entry in entries)
        case TextTable(entries=entries):
            return tuple(
                TextStateEvent(uuid=entry.uuid, icon_uuid=entry.icon_uuid, text=entry.text) for entry in entries
            )
        case DaytimerTable(entries=entries):
            return tuple(
                DaytimerEvent(uuid=entry.uuid, default_value=entry.default_value, entries=entry.timers)
                for entry in entries
            )
        case WeatherTable(entries=entries):
            return tuple(
                WeatherEvent(uuid=entry.uuid, last_update=entry.last_update, entries=entry.forecasts)
                for entry in entries
            )
        case OutOfService():
            return (OutOfService(),)
        case TextReply() | TextFile() | BinaryFile() | KeepaliveReply():
            return ()
    raise _unknown_carrier(message)


def expected_events(message: Message) -> list[dict[str, Any]]:
    """Render one completed message as its ``expected.jsonl`` lines (§3.6).

    The same rows as :func:`to_contract_events`, in the JSON shape
    ``docs/corpus.md`` §"expected.jsonl" defines: one object per event in
    delivery order, in the field shapes of ``schema/contract-v1.json`` with a
    ``"type"`` tag. This is the shape the conformance corpus measures —
    :func:`aioloxone.testing.replay.to_expected` appends these lines per decoded
    message and the corpus tests compare them line for line with the entry's
    recorded ``expected.jsonl``. It is **not** the shape of
    ``docs/spec/vectors/messages.json``, which names each event by its contract
    class; that file is the spec's own record of §3.6 and is projected from here
    inside the tests, never by library code.

    Two renderings follow from the corpus rules rather than from §3.6. The value
    row takes the corpus-only ``state`` tag with ``uuid`` and ``value`` inline and
    **no** ``confirmed`` key — the flag is implied true once the initial tables
    are applied, so emitting it would add a field the recorded lines never
    carried. The weather instant prints as :meth:`datetime.isoformat`, offset
    spelled ``+00:00``, which is the ``date-time`` form the schema states; ``Z``
    is another spelling of the same instant and is not what the corpus records.
    """
    match message:
        case ValueTable(entries=entries):
            return [_line_state(entry) for entry in entries]
        case TextTable(entries=entries):
            return [_line_text(entry) for entry in entries]
        case DaytimerTable(entries=entries):
            return [_line_daytimer(entry) for entry in entries]
        case WeatherTable(entries=entries):
            return [_line_weather(entry) for entry in entries]
        case OutOfService():
            return [_line_out_of_service()]
        case TextReply() | TextFile() | BinaryFile() | KeepaliveReply():
            return []
    raise _unknown_carrier(message)


def _unknown_carrier(message: object) -> RuntimeError:
    """Refuse a carrier this mapping has no row for (§10.5: the mapping is complete).

    The framer builds only the §3.5 carriers, so reaching this means the two
    modules drifted apart — a code bug, not wire behaviour, and therefore not a
    :class:`~aioloxone.errors.LoxoneProtocolError` (§10.2 reserves that type for
    the wire path).
    """
    detail = f"no §3.6 mapping for message carrier {type(message).__name__}"
    return RuntimeError(detail)


def _line_state(entry: StateEntry) -> dict[str, Any]:
    """Render one value record as a corpus ``state`` line (``docs/corpus.md``).

    ``uuid`` is inline here although :class:`aioloxone.contract.StateValue` keeps
    the delivery key out of the event: the corpus line addresses the subscriber
    of that uuid, and it carries no ``confirmed`` field at all.
    """
    return {"type": "state", "uuid": entry.uuid, "value": entry.value}


def _line_text(entry: TextEntry) -> dict[str, Any]:
    """Render one text record as its ``text_state`` line (§3.6, contract v1)."""
    return {"type": "text_state", "uuid": entry.uuid, "icon_uuid": entry.icon_uuid, "text": entry.text}


def _line_daytimer(entry: DaytimerTableEntry) -> dict[str, Any]:
    """Render one daytimer record; minutes stay raw minutes (§3.6, §9.4)."""
    return {
        "type": "daytimer",
        "uuid": entry.uuid,
        "default_value": entry.default_value,
        "entries": [_line_timer(timer) for timer in entry.timers],
    }


def _line_timer(timer: DaytimerEntry) -> dict[str, Any]:
    """Render one daytimer timer entry (§5.3) with the contract's key names."""
    return {
        "mode": timer.mode,
        "from_minutes": timer.from_minutes,
        "to_minutes": timer.to_minutes,
        "need_activate": timer.need_activate,
        "value": timer.value,
    }


def _line_weather(entry: WeatherTableEntry) -> dict[str, Any]:
    """Render one weather record; ``last_update`` prints as ``schema``'s ``date-time`` (§3.6)."""
    return {
        "type": "weather",
        "uuid": entry.uuid,
        "last_update": entry.last_update.isoformat(),
        "entries": [_line_forecast(forecast) for forecast in entry.forecasts],
    }


def _line_out_of_service() -> dict[str, Any]:
    """Render identifier 5's line: the tag is the whole event (§3.6, contract v1)."""
    return {"type": "out_of_service"}


def _line_forecast(forecast: WeatherEntry) -> dict[str, Any]:
    """Render one forecast entry, keeping ``timestamp_raw`` uninterpreted (§5.5)."""
    return {
        "timestamp_raw": forecast.timestamp_raw,
        "weather_type": forecast.weather_type,
        "wind_direction": forecast.wind_direction,
        "solar_radiation": forecast.solar_radiation,
        "relative_humidity": forecast.relative_humidity,
        "temperature": forecast.temperature,
        "perceived_temperature": forecast.perceived_temperature,
        "dew_point": forecast.dew_point,
        "precipitation": forecast.precipitation,
        "wind_speed": forecast.wind_speed,
        "barometric_pressure": forecast.barometric_pressure,
    }
