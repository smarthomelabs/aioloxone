"""Typed messages one complete websocket frame decodes to, and their mapping onto the contract.

:class:`FrameDecoder` (``framing.py``) pairs headers with bodies and
produces these; the transport (A.6/A.7) maps them onto contract events
with :func:`expected_events` / the contract dataclasses re-exported here.
Nothing in this module does I/O.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from aioloxone.contract import (
    DaytimerEvent,
    OutOfService,
    TextStateEvent,
    WeatherEvent,
    to_jsonable,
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
    "TextReply",
    "TextTable",
    "ValueTable",
    "WeatherTable",
    "expected_events",
    "to_contract_events",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class TextReply:
    """A websocket text message (LL reply, bare JSON or HTML error). [D].

    The envelope is parsed by :func:`aioloxone.protocol.ll.parse_ll`, not
    here: framing decides *what kind of frame* this is, the payload decides
    the dialect (skill ``loxone-protocol`` rule 7).
    """

    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class BinaryFile:
    """Identifier 1: a binary file (icon or JPEG thumbnail). [D].

    ``data`` is excluded from ``repr`` — thumbnails reach debug logs
    through generic formatting and must not dump kilobytes of bytes.
    """

    data: bytes = field(default=b"", repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class ValueTable:
    """Identifier 2: an event table of value states. [D]."""

    entries: tuple[StateEntry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TextTable:
    """Identifier 3: an event table of text states. [D]."""

    entries: tuple[TextEntry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerTable:
    """Identifier 4: an event table of daytimer states. [D]."""

    entries: tuple[DaytimerTableEntry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherTable:
    """Identifier 7: an event table of weather states. [D]."""

    entries: tuple[WeatherTableEntry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class KeepaliveReply:
    """Identifier 6: the keepalive response; liveness evidence, no payload. [D]."""


#: Identifier 5 is represented by the contract's ``OutOfService`` event
#: directly: no fields, no payload, the socket closes after it [D].
#: Whatever one complete frame decodes to.
type Message = (
    TextReply | BinaryFile | ValueTable | TextTable | DaytimerTable | WeatherTable | OutOfService | KeepaliveReply
)


def to_contract_events(message: Message) -> tuple[object, ...]:
    """Map one decoded message onto contract event objects.

    Table messages become one event per entry (the contract's events are
    per-entry, the wire tables are per-frame [D]): ``ValueTable`` entries
    are per-uuid state updates the transport delivers through
    ``subscribe(uuid, cb)`` rather than ``SessionEvent``s, and
    ``TextReply``/``BinaryFile``/``KeepaliveReply`` produce no
    ``SessionEvent`` either — the transport interprets them (reply
    matching via ``protocol.ll``, liveness). That is exactly what the
    contract promises in ``docs/contract.md``.
    """
    match message:
        case TextTable():
            return tuple(
                TextStateEvent(uuid=entry.uuid, icon_uuid=entry.icon_uuid, text=entry.text) for entry in message.entries
            )
        case DaytimerTable():
            return tuple(
                DaytimerEvent(uuid=entry.uuid, default_value=entry.default_value, entries=entry.timers)
                for entry in message.entries
            )
        case WeatherTable():
            return tuple(
                WeatherEvent(uuid=entry.uuid, last_update=entry.last_update, entries=entry.forecasts)
                for entry in message.entries
            )
        case OutOfService():
            return (message,)
        case _:
            return ()


def expected_events(message: Message) -> list[dict[str, Any]]:
    """Map one message onto the ``expected.jsonl`` lines it must produce (`docs/corpus.md`).

    Value-table entries become corpus-only ``"state"`` lines (uuid/value
    inline — they are what ``subscribe(uuid, ...)`` delivers, not
    ``SessionEvent``s); text/daytimer/weather/out-of-service become the
    contract event serialisations of ``schema/contract-v1.json``.
    ``TextReply``, ``BinaryFile`` and ``KeepaliveReply`` produce nothing.
    """
    if isinstance(message, ValueTable):
        return [{"type": "state", "uuid": entry.uuid, "value": entry.value} for entry in message.entries]
    return [to_jsonable(event) for event in to_contract_events(message)]
