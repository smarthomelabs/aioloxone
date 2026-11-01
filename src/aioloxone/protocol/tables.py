"""Event table decoders: value, text, daytimer and weather (identifiers 2-4, 7).

All four layouts are documented little-endian structs [D] (*Communicating
with the Miniserver* v16.0, "Event tables"; R4 §2.7; skill
``loxone-protocol`` reference/framing-and-codes.md). Truncated trailing
records are dropped with **one** warning and never raise (the fork's
behaviour, ``message.py:192-199`` [O, old fork]).

The per-entry shapes reuse the contract dataclasses (``contract.DaytimerEntry``,
``contract.WeatherEntry``) so decoded entries reach the session contract
without a second, drift-prone copy of the same fields.
"""

from __future__ import annotations

import logging
import struct
import uuid as uuid_module
from dataclasses import dataclass
from datetime import datetime, timedelta

from aioloxone.contract import DaytimerEntry, WeatherEntry

from .timebase import EPOCH_2009_UTC, loxone_time_from_2009_epoch

__all__ = [
    "DaytimerEntry",
    "DaytimerTableEntry",
    "StateEntry",
    "TextEntry",
    "WeatherEntry",
    "WeatherTableEntry",
    "decode_daytimer_table",
    "decode_text_table",
    "decode_value_table",
    "decode_weather_table",
    "uuid_from_bytes_le",
    "weather_entry_time",
]

_LOGGER = logging.getLogger(__name__)

#: [D] UUIDs are 16 raw bytes on the wire; Loxone's byte order is ``Data1``
#: uint32 LE, ``Data2``/``Data3`` uint16 LE, ``Data4`` raw — exactly
#: ``uuid.UUID(bytes_le=...)`` (R4 §2.7, docs/corpus.md).
UUID_BYTES = 16


def uuid_from_bytes_le(raw: bytes) -> str:
    """Decode a wire UUID to Loxone's string form. [D].

    Loxone spells uuids ``8-4-4-16``: ``%08x-%04x-%04x-`` + the 8 ``Data4``
    bytes as 16 hex digits *without* a dash (v16.0 p.23 "Converting a UUID
    to a string"). Byte for byte this is ``str(uuid.UUID(bytes_le=raw))``
    with the last dash removed — going through ``UUID.fields`` instead
    would byte-swap ``Data4`` (its fields[3] is a big-endian int). The
    plain ``str(uuid)`` form (dashed tail) is *not* what Loxone devices,
    structure files or the corpus use.
    """
    parsed = uuid_module.UUID(bytes_le=bytes(raw))
    text = str(parsed)  # 8-4-4-2-2-12
    return text[:23] + text[24:]  # drop the 19th-char dash -> 8-4-4-16


def _truncate_warning(table: str, declared: int, length: int) -> None:
    """One warning for a trailing partial record (fork behaviour [O])."""
    _LOGGER.warning(
        "%s frame is %d byte(s) short of a whole record (length %d); dropping the trailing partial record",
        table,
        declared - length,
        length,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class TextEntry:
    """One text-table entry (identifier 3). [D]."""

    uuid: str
    icon_uuid: str
    text: str


_TEXT_FIXED_LENGTH = 2 * UUID_BYTES + 4  # uuid + icon uuid + uint32 length
_TEXT_ALIGN = 4


def decode_text_table(data: bytes) -> list[TextEntry]:
    """Decode a text-state table. [D].

    Entry layout: uuid (16) + icon uuid (16) + uint32 text length LE +
    UTF-8 text; "if textLength is not a multiple of 4 then padding bytes
    are appended, that are to be ignored" (v16.0 p.21), i.e. the record
    is ``36 + ceil4(textLength)`` and every record starts on a multiple
    of 4. Loxone's own lxcommunicator (``modules/BinaryEvent.js``,
    ``readTextEvents``) skips exactly ``ceil4(textLength) - textLength``
    padding bytes [X], confirming this reading; the fork's formula at
    ``message.py:252`` matches it only for lengths that are *not* a
    multiple of 4 — it also pads aligned lengths (a 52-byte record for a
    12-byte text), which the document contradicts.
    Non-UTF-8 bytes decode with U+FFFD replacement (never a crash). A
    trailing partial record is dropped with one warning.
    """
    entries: list[TextEntry] = []
    start = 0
    length = len(data)
    while start < length:
        if length - start < _TEXT_FIXED_LENGTH:
            _truncate_warning("text states", start + _TEXT_FIXED_LENGTH, length)
            break
        state_uuid = uuid_from_bytes_le(data[start : start + UUID_BYTES])
        icon_uuid = uuid_from_bytes_le(data[start + UUID_BYTES : start + 2 * UUID_BYTES])
        (text_length,) = struct.unpack_from("<I", data, start + 2 * UUID_BYTES)
        padded_length = -(-text_length // _TEXT_ALIGN) * _TEXT_ALIGN
        text_end = start + _TEXT_FIXED_LENGTH + text_length
        if text_end > length:
            _truncate_warning("text states", text_end, length)
            break
        text = data[start + _TEXT_FIXED_LENGTH : text_end].decode("utf-8", errors="replace")
        entries.append(TextEntry(uuid=state_uuid, icon_uuid=icon_uuid, text=text))
        start += _TEXT_FIXED_LENGTH + padded_length
    return entries


_VALUE_RECORD_LENGTH = UUID_BYTES + 8  # uuid + float64
_VALUE_STRUCT = struct.Struct("<16sd")


@dataclass(frozen=True, slots=True, kw_only=True)
class StateEntry:
    """One value-table entry (identifier 2): a state uuid and its float. [D]."""

    uuid: str
    value: float


def decode_value_table(data: bytes) -> list[StateEntry]:
    """Decode a value-state table: 24 bytes per entry, uuid + float64 LE. [D].

    A trailing partial record is dropped with one warning [O, old fork].
    """
    complete = len(data) - len(data) % _VALUE_RECORD_LENGTH
    if complete != len(data):
        _truncate_warning("value states", len(data), complete)
    entries: list[StateEntry] = []
    for offset in range(0, complete, _VALUE_RECORD_LENGTH):
        raw_uuid, value = _VALUE_STRUCT.unpack_from(data, offset)
        entries.append(StateEntry(uuid=uuid_from_bytes_le(raw_uuid), value=value))
    return entries


_DAYTIMER_FIXED_LENGTH = UUID_BYTES + 8 + 4  # uuid + float64 default value + int32 n
_DAYTIMER_ENTRY_LENGTH = 4 * 4 + 8  # mode, from, to, needActivate (int32) + value (float64)
# Digit-repeat formats ("<3i..." style) on purpose: with adjacent letter
# repeats CPython's struct is ambiguous to read, and the digit form states
# the count exactly as the Loxone structs do.
_DAYTIMER_HEADER = struct.Struct("<16sdi")
_DAYTIMER_ENTRY = struct.Struct("<4id")


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerTableEntry:
    """One daytimer-table entry (identifier 4): a control and its timers. [D].

    ``timers`` reuses :class:`aioloxone.contract.DaytimerEntry`:
    ``from_minutes``/``to_minutes`` count minutes since local midnight [D].
    """

    uuid: str
    default_value: float
    timers: tuple[DaytimerEntry, ...]


def decode_daytimer_table(data: bytes) -> list[DaytimerTableEntry]:
    """Decode a daytimer-state table. [D].

    Layout per entry (R4 §2.7): uuid, float64 default value, int32 count,
    then count x {int32 mode, int32 from (minutes since midnight), int32
    to, int32 needActivate, float64 value}. The fork returned ``{}`` for
    this table (``message.py:262``); the layout is fully documented. A
    truncated record (including a declared count the frame cannot carry)
    ends the table with one warning.
    """
    entries: list[DaytimerTableEntry] = []
    start = 0
    length = len(data)
    while start < length:
        if length - start < _DAYTIMER_FIXED_LENGTH:
            _truncate_warning("daytimer states", start + _DAYTIMER_FIXED_LENGTH, length)
            break
        raw_uuid, default_value, count = _DAYTIMER_HEADER.unpack_from(data, start)
        body = start + _DAYTIMER_FIXED_LENGTH
        if count < 0 or length - body < count * _DAYTIMER_ENTRY_LENGTH:
            _truncate_warning("daytimer states", body + count * _DAYTIMER_ENTRY_LENGTH, length)
            break
        timers = tuple(
            DaytimerEntry(
                mode=mode,
                from_minutes=from_minutes,
                to_minutes=to_minutes,
                need_activate=need_activate,
                value=value,
            )
            for mode, from_minutes, to_minutes, need_activate, value in (
                _DAYTIMER_ENTRY.unpack_from(data, body + index * _DAYTIMER_ENTRY_LENGTH) for index in range(count)
            )
        )
        entries.append(
            DaytimerTableEntry(uuid=uuid_from_bytes_le(raw_uuid), default_value=default_value, timers=timers)
        )
        start = body + count * _DAYTIMER_ENTRY_LENGTH
    return entries


_WEATHER_FIXED_LENGTH = UUID_BYTES + 4 + 4  # uuid + uint32 lastUpdate + int32 n
# Entry: five int32 (timestamp, weatherType, windDirection, solarRadiation,
# relativeHumidity) then SIX float64 (temperature, perceivedTemperature,
# dewPoint, precipitation, windSpeed, barometricPressure) = 68 bytes
# [D v16.0 p.23 EvDataWeatherEntry types windSpeed double; lxcommunicator
# BinaryEvent.js parses 68-byte entries with windSpeed float64 [X]].
_WEATHER_ENTRY_LENGTH = 5 * 4 + 6 * 8
_WEATHER_HEADER = struct.Struct("<16sIi")
# Digit repeat on purpose: it states the count exactly as the Loxone struct does.
_WEATHER_ENTRY = struct.Struct("<5i6d")


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherTableEntry:
    """One weather-table entry (identifier 7): a control and its forecast. [D].

    ``last_update`` is the table's uint32 seconds-since-2009-UTC converted
    by the named epoch helper [D]. The forecast entries keep their raw
    ``timestamp_raw``: the per-entry epoch is unverified (verification
    debt 4; live check LC-A.3-3).
    """

    uuid: str
    last_update: datetime
    forecasts: tuple[WeatherEntry, ...]


def decode_weather_table(data: bytes) -> list[WeatherTableEntry]:
    """Decode a weather-state table. [D].

    Layout per entry: uuid, uint32 lastUpdate (seconds since 2009 UTC),
    int32 count, then count x {int32 timestamp, weatherType,
    windDirection, solarRadiation, relativeHumidity; float64 temperature,
    perceivedTemperature, dewPoint, precipitation, windSpeed,
    barometricPressure} (v16.0 p.22-23; R4 §2.7's prose groups windSpeed
    with the ints, the PDF's ``EvDataWeatherEntry`` types it double, and
    11 fields are what the contract's ``WeatherEntry`` carries). The fork
    returned ``{}`` (``message.py:284``). Weather values arrive *only*
    through identifier-7 tables [O] (R4 §2.11). Truncated records end the
    table with one warning.
    """
    entries: list[WeatherTableEntry] = []
    start = 0
    length = len(data)
    while start < length:
        if length - start < _WEATHER_FIXED_LENGTH:
            _truncate_warning("weather states", start + _WEATHER_FIXED_LENGTH, length)
            break
        raw_uuid, last_update_raw, count = _WEATHER_HEADER.unpack_from(data, start)
        body = start + _WEATHER_FIXED_LENGTH
        if count < 0 or length - body < count * _WEATHER_ENTRY_LENGTH:
            _truncate_warning("weather states", body + count * _WEATHER_ENTRY_LENGTH, length)
            break
        forecasts: list[WeatherEntry] = []
        for index in range(count):
            values = _WEATHER_ENTRY.unpack_from(data, body + index * _WEATHER_ENTRY_LENGTH)
            forecasts.append(
                WeatherEntry(
                    timestamp_raw=values[0],
                    weather_type=values[1],
                    wind_direction=values[2],
                    solar_radiation=values[3],
                    relative_humidity=values[4],
                    temperature=values[5],
                    perceived_temperature=values[6],
                    dew_point=values[7],
                    precipitation=values[8],
                    wind_speed=values[9],
                    barometric_pressure=values[10],
                )
            )
        entries.append(
            WeatherTableEntry(
                uuid=uuid_from_bytes_le(raw_uuid),
                last_update=loxone_time_from_2009_epoch(last_update_raw),
                forecasts=tuple(forecasts),
            )
        )
        start = body + count * _WEATHER_ENTRY_LENGTH
    return entries


def weather_entry_time(timestamp_raw: int, *, base: datetime = EPOCH_2009_UTC) -> datetime:
    """Best-effort conversion of a forecast entry's raw timestamp. [I].

    Assumes the per-entry ``timestamp`` shares the table's 2009-UTC epoch
    [I] — unverified: live check LC-A.3-3 in ``LIVE-CHECKS.md``. The
    contract keeps the value raw (``WeatherEntry.timestamp_raw``); only
    display code (A.12/B.23) calls this, and it is the one line to flip
    when hardware disagrees — pass the corrected ``base`` there.
    """
    return base + timedelta(seconds=timestamp_raw)
