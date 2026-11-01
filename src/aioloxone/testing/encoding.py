"""Server-side encoders: the exact inverse of :mod:`aioloxone.protocol.tables`.

The fake Miniserver must *write* what the library *reads*, so every layout
here is the byte-for-byte mirror of the A.3 decoder it pairs with, cited in
:func:`~aioloxone.protocol.framing.parse_header` and the four
``decode_*_table`` functions ([D] *Communicating with the Miniserver*
v16.0 p. 19-23; the page cites live in ``protocol/tables.py``). Round-trip
tests feed every encoder's output back through its decoder
(``tests/testing/test_encoding.py``), so a layout mistake cannot hide in
one direction only.

Sans-I/O like the decoders: pure ``bytes`` in, ``bytes`` out.
"""

from __future__ import annotations

import struct
import uuid as uuid_module
from typing import TYPE_CHECKING, Final

from aioloxone.protocol.framing import IDENTIFIER_BYTE, MessageType
from aioloxone.protocol.tables import UUID_BYTES
from aioloxone.protocol.timebase import loxone_time_to_2009_epoch

if TYPE_CHECKING:
    from collections.abc import Iterable

    from aioloxone.protocol.tables import (
        DaytimerTableEntry,
        StateEntry,
        TextEntry,
        WeatherTableEntry,
    )

__all__ = [
    "encode_daytimer_table",
    "encode_header",
    "encode_text_table",
    "encode_value_table",
    "encode_weather_table",
    "uuid_to_bytes_le",
]

#: ``cBinType, cIdentifier, cInfo, cReserved, nLen`` — the header the
#: fake puts in front of every binary message. [D v16.0 p. 19]
_HEADER_STRUCT: Final = struct.Struct("<BBBBI")

#: [D v16.0 p. 20] info bit 0 marks a length as *estimated*; the position
#: is A.3's ``ESTIMATED_FLAG_BIT``, reused so fake and decoder cannot drift.
_ESTIMATED_INFO_BIT: Final = 0x01

_VALUE_STRUCT: Final = struct.Struct("<16sd")  # [D v16.0 p. 21]
_TEXT_FIXED: Final = 2 * UUID_BYTES + 4  # uuid + icon uuid + uint32 length [D p. 21]
_TEXT_ALIGN: Final = 4
_DAYTIMER_HEADER: Final = struct.Struct("<16sdi")  # [D v16.0 p. 22]
_DAYTIMER_ENTRY: Final = struct.Struct("<4id")
_WEATHER_HEADER: Final = struct.Struct("<16sIi")  # [D v16.0 p. 22-23]
_WEATHER_ENTRY: Final = struct.Struct("<5i6d")


def uuid_to_bytes_le(value: str) -> bytes:
    """Encode a Loxone 8-4-4-16 uuid string to its 16 wire bytes. [D].

    The inverse of :func:`aioloxone.protocol.tables.uuid_from_bytes_le`:
    ``Data1``/``Data2``/``Data3`` little-endian, ``Data4`` raw — i.e.
    ``UUID(...).bytes_le``. Accepts the dashed Loxone spelling and the
    plain 32-hex-digit form.
    """
    parsed = uuid_module.UUID(hex=value.replace("-", ""))
    return parsed.bytes_le


def encode_header(
    message_type: MessageType,
    payload: bytes,
    *,
    estimated: bool = False,
    declare: int | None = None,
) -> bytes:
    """Build the 8-byte header in front of ``payload``. [D v16.0 p. 19-20].

    ``declare`` overrides the announced length — only the
    ``estimated``-header fault uses it, because a gateway's estimated
    header carries a *guessed* size and the exact header follows [D p. 20].
    """
    info = _ESTIMATED_INFO_BIT if estimated else 0
    length = len(payload) if declare is None else declare
    return _HEADER_STRUCT.pack(IDENTIFIER_BYTE, int(message_type), info, 0, length)


def encode_value_table(entries: Iterable[StateEntry]) -> bytes:
    """Encode identifier-2 entries: uuid + float64, 24 bytes each. [D p. 21]."""
    return b"".join(_VALUE_STRUCT.pack(uuid_to_bytes_le(entry.uuid), float(entry.value)) for entry in entries)


def encode_text_table(entries: Iterable[TextEntry]) -> bytes:
    """Encode identifier-3 entries with the 4-byte text alignment. [D p. 21-22, X].

    ``36 + ceil4(textLength)`` per record: the *text field* is NUL-padded,
    not the record, so a 0-length text yields a 36-byte record and an
    aligned length gets no extra pad — the exact rule A.3 pinned from
    lxcommunicator ``BinaryEvent.js`` [X] and ``tests/corpus/tables-text-alignment``.
    """
    out = bytearray()
    for entry in entries:
        raw = entry.text.encode()
        pad = -len(raw) % _TEXT_ALIGN
        out += uuid_to_bytes_le(entry.uuid)
        out += uuid_to_bytes_le(entry.icon_uuid)
        out += struct.pack("<I", len(raw))
        out += raw + b"\x00" * pad
    return bytes(out)


def encode_daytimer_table(entries: Iterable[DaytimerTableEntry]) -> bytes:
    """Encode identifier-4 entries. [D v16.0 p. 22]."""
    out = bytearray()
    for entry in entries:
        out += _DAYTIMER_HEADER.pack(uuid_to_bytes_le(entry.uuid), float(entry.default_value), len(entry.timers))
        for timer in entry.timers:
            out += _DAYTIMER_ENTRY.pack(
                timer.mode, timer.from_minutes, timer.to_minutes, timer.need_activate, timer.value
            )
    return bytes(out)


def encode_weather_table(entries: Iterable[WeatherTableEntry]) -> bytes:
    """Encode identifier-7 entries. [D v16.0 p. 22-23].

    ``last_update`` goes back through the single named epoch helper
    (:func:`~aioloxone.protocol.timebase.loxone_time_to_2009_epoch`,
    seconds since 2009-01-01 UTC [D p. 22]); forecast timestamps keep the
    raw value the entry carries, because their epoch is unverified
    (LC-A.3-3) and encoding one here would promote that belief.
    """
    out = bytearray()
    for entry in entries:
        out += _WEATHER_HEADER.pack(
            uuid_to_bytes_le(entry.uuid), loxone_time_to_2009_epoch(entry.last_update), len(entry.forecasts)
        )
        for forecast in entry.forecasts:
            out += _WEATHER_ENTRY.pack(
                forecast.timestamp_raw,
                forecast.weather_type,
                forecast.wind_direction,
                forecast.solar_radiation,
                forecast.relative_humidity,
                forecast.temperature,
                forecast.perceived_temperature,
                forecast.dew_point,
                forecast.precipitation,
                forecast.wind_speed,
                forecast.barometric_pressure,
            )
    return bytes(out)
