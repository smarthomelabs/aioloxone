"""Server-side encoders: the bytes a Miniserver puts on the wire (protocol §10.3).

Each encoder is the exact inverse of a decoder in
:mod:`aioloxone.protocol.framing` / :mod:`aioloxone.protocol.tables`, and the
round trip is pinned by ``docs/spec/vectors/framing.json`` (headers) and
``docs/spec/vectors/tables.json`` (table bodies) — protocol §10.3's
"for every encoder there is a decoder".

The module lives in the sans-I/O core, not in the test kit, because three
things use it: the fake Miniserver, which builds every binary frame it sends
(``docs/spec/testing.md`` §2), the anonymiser, which rewrites a recorded frame
by decoding its tables and encoding the kept records again, and tests that
hand-build frames. The kit is the one caller that needs the test kit, so it
imports these names through :mod:`aioloxone.testing.encoding`, and that runs
the package's ``__init__`` (the fake, the corpus loader, the synthetic
device). The other two — ``aioloxone.anonymise`` and this module — reach the
protocol core directly and load no part of :mod:`aioloxone.testing` (review
P.0, finding m30): importing either one leaves the kit unloaded. The fake
Miniserver itself is the kit — it lives under :mod:`aioloxone.testing`,
``testing/server.py`` imports these encoders directly from this module, and
importing it loads the package like any other kit module.
``aioloxone.testing.encoding`` re-exports these six names unchanged.

Layouts, all little-endian and IEEE-754 binary64 [D v16 p. 19-23]:

* header — ``<BBBBI``: ``0x03``, identifier, info flags (bit 0 = estimated),
  reserved ``0``, payload length (protocol §2.1, §2.4);
* uuid — ``Data1`` uint32 LE, ``Data2``/``Data3`` uint16 LE, ``Data4`` eight
  raw bytes (protocol §4.1);
* value record — ``uuid + float64`` (§5.1);
* text record — ``uuid + icon uuid + uint32 length + UTF-8 text``, the text
  padded with zeros to a multiple of four (§5.2);
* daytimer record — ``uuid + float64 default + int32 count`` then ``count``
  ``{int32 mode, int32 from, int32 to, int32 needActivate, float64 value}``
  (§5.3);
* weather record — ``uuid + uint32 lastUpdate + int32 count`` then ``count``
  68-byte entries of five int32 and six float64 (§5.4); ``lastUpdate`` is
  seconds since 2009-01-01 UTC (§5.5).

Nothing here does I/O, reads a clock or logs.
"""

from __future__ import annotations

from dataclasses import astuple
from struct import Struct
from typing import TYPE_CHECKING, Final

from aioloxone.protocol.timebase import loxone_time_to_2009_epoch

if TYPE_CHECKING:
    from collections.abc import Iterable

    from aioloxone.protocol.framing import MessageType
    from aioloxone.protocol.tables import DaytimerTableEntry, StateEntry, TextEntry, WeatherTableEntry

__all__ = [
    "encode_daytimer_table",
    "encode_header",
    "encode_text_table",
    "encode_value_table",
    "encode_weather_table",
    "uuid_to_bytes_le",
]

_HEADER: Final = Struct("<BBBBI")
_HEADER_BYTE: Final[int] = 0x03
_ESTIMATED: Final[int] = 0x01
_U32: Final = Struct("<I")
_FLOAT: Final = Struct("<d")
_DAYTIMER_HEAD: Final = Struct("<di")
_DAYTIMER_ENTRY: Final = Struct("<iiiid")
_WEATHER_HEAD: Final = Struct("<Ii")
_WEATHER_ENTRY: Final = Struct("<iiiiidddddd")
_UUID_HEX_DIGITS: Final[int] = 32
_TEXT_ALIGNMENT: Final[int] = 4


def uuid_to_bytes_le(value: str) -> bytes:
    """Return the 16 wire bytes of a printable uuid (protocol §4.1, §4.2).

    Accepts the Loxone 8-4-4-16 form and the 8-4-4-4-12 spelling alike — the
    dashes carry no information, only the 32 hex digits do — in either case
    (comparison is case-insensitive, §4.2). ``Data1``, ``Data2`` and ``Data3``
    are written little-endian; ``Data4`` is copied raw and never swapped.

    Raises:
        ValueError: ``value`` does not hold exactly 32 hex digits. A caller
            passing a malformed id has a bug; this is not a wire decode, so the
            protocol error type of §10.2 does not apply.
    """
    digits = value.replace("-", "")
    if len(digits) != _UUID_HEX_DIGITS:
        message = f"a uuid has {_UUID_HEX_DIGITS} hex digits"
        raise ValueError(message)
    raw = bytes.fromhex(digits)
    return raw[3::-1] + raw[5:3:-1] + raw[7:5:-1] + raw[8:]


def encode_header(
    message_type: MessageType,
    payload: bytes,
    *,
    estimated: bool = False,
    declare: int | None = None,
) -> bytes:
    """Return the 8-byte header that announces ``payload`` (protocol §2.1).

    ``nLen`` is ``len(payload)`` unless ``declare`` overrides it — the fake's
    framing faults announce a length the body does not have (testing §4.2:
    ``TRUNCATED_BODY``, ``ESTIMATED_HEADER``). ``estimated`` sets bit 0 of the
    info byte, the documented estimated flag (§2.4); the reserved byte is
    always written as ``0``.
    """
    length = len(payload) if declare is None else declare
    return _HEADER.pack(_HEADER_BYTE, int(message_type), _ESTIMATED if estimated else 0, 0, length)


def encode_value_table(entries: Iterable[StateEntry]) -> bytes:
    """Return an identifier-2 body: one 24-byte ``uuid + float64`` record per entry (§5.1)."""
    return b"".join(uuid_to_bytes_le(entry.uuid) + _FLOAT.pack(entry.value) for entry in entries)


def encode_text_table(entries: Iterable[TextEntry]) -> bytes:
    """Return an identifier-3 body (§5.2).

    Each record is ``uuid + icon uuid + uint32 textLength + text``; the text is
    UTF-8, its length counts **bytes**, and only the text field is padded with
    zeros up to the next multiple of four — a length already aligned gets no pad.
    """
    parts: list[bytes] = []
    for entry in entries:
        text = entry.text.encode("utf-8")
        pad = -len(text) % _TEXT_ALIGNMENT
        parts.append(
            uuid_to_bytes_le(entry.uuid) + uuid_to_bytes_le(entry.icon_uuid) + _U32.pack(len(text)) + text + bytes(pad)
        )
    return b"".join(parts)


def encode_daytimer_table(entries: Iterable[DaytimerTableEntry]) -> bytes:
    """Return an identifier-4 body (§5.3): head, then one 24-byte entry per timer."""
    parts: list[bytes] = []
    for entry in entries:
        parts.append(uuid_to_bytes_le(entry.uuid) + _DAYTIMER_HEAD.pack(entry.default_value, len(entry.timers)))
        parts.extend(
            _DAYTIMER_ENTRY.pack(timer.mode, timer.from_minutes, timer.to_minutes, timer.need_activate, timer.value)
            for timer in entry.timers
        )
    return b"".join(parts)


def encode_weather_table(entries: Iterable[WeatherTableEntry]) -> bytes:
    """Return an identifier-7 body (§5.4).

    ``last_update`` goes back to seconds since 2009-01-01 UTC through the one
    timebase helper (§5.5, §9); each forecast's ``timestamp_raw`` is written
    raw, because its epoch is unverified (LC-A.3-3) and the kit never guesses.
    """
    parts: list[bytes] = []
    for entry in entries:
        seconds = loxone_time_to_2009_epoch(entry.last_update)
        parts.append(uuid_to_bytes_le(entry.uuid) + _WEATHER_HEAD.pack(seconds, len(entry.forecasts)))
        # ``WeatherEntry``'s field order is the wire order; the weather vectors
        # are what pin that equation, so the encode needs no second list.
        parts.extend(_WEATHER_ENTRY.pack(*astuple(forecast)) for forecast in entry.forecasts)
    return b"".join(parts)
