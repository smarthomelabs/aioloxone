"""The four binary event tables: identifier 2, 3, 4 and 7 bodies.

Every rule here is ``docs/spec/protocol.md`` §4 and §5 — record layouts, the
Loxone UUID wire order and printable form, the text-field padding rule, and the
truncation and negative-count rule that turns a short body into *records plus a
diagnostic value* rather than an exception. The layer never logs (§10.1) and
raises only :class:`aioloxone.errors.LoxoneProtocolError` (§10.2).

Decoding reads through a :class:`memoryview` and unpacks in place with
``Struct.unpack_from``, so a body of 5,000 records is walked without copying a
record out first (§10.4); the benchmark in ``tests/protocol/test_tables.py``
holds that open.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from struct import Struct
from typing import TYPE_CHECKING, Final
from uuid import UUID

if TYPE_CHECKING:
    from datetime import datetime

from aioloxone.contract import DaytimerEntry, WeatherEntry
from aioloxone.errors import ErrorReason, LoxoneProtocolError
from aioloxone.protocol.const import ProtocolDiagnostic
from aioloxone.protocol.timebase import EPOCH_2009_UTC, loxone_time_from_2009_epoch
from aioloxone.protocol.timebase import weather_entry_time as forecast_time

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

#: ``uuid(16) + float64 value`` — a fixed 24-byte record [D v16 p. 21, §5.1].
_VALUE_RECORD = Struct("<16sd")

#: ``uuid(16) + icon-uuid(16) + uint32 textLength`` [D v16 p. 21-22, §5.2].
_TEXT_HEAD = Struct("<16s16sI")

#: ``uuid(16) + float64 defaultValue + int32 nrEntries``: 28 bytes.
#: ``nrEntries`` is a **signed** int32 [D v16 p. 22, §5.3].
_DAYTIMER_HEAD = Struct("<16sdi")

#: ``int32 mode + int32 from + int32 to + int32 needActivate + float64 value``:
#: 24 bytes [D v16 p. 22, §5.3].
_DAYTIMER_ENTRY = Struct("<iiiid")

#: ``uuid(16) + uint32 lastUpdate + int32 nrEntries``: 24 bytes. ``lastUpdate``
#: is unsigned (there is no pre-2009 weather reading, §9's base table) and
#: ``nrEntries`` is signed [D v16 p. 22, §5.4].
_WEATHER_HEAD = Struct("<16sIi")

#: Five ``int32`` followed by six ``float64``: 5*4 + 6*8 = 68 bytes
#: [D v16 p. 22-23; X, ``modules/BinaryEvent.js`` "1 entry = 68 Bytes", §5.4].
_WEATHER_ENTRY = Struct("<iiiii dddddd")

#: Size of one daytimer entry and of one weather forecast entry (§5.3, §5.4).
DAYTIMER_ENTRY_SIZE: Final = _DAYTIMER_ENTRY.size
WEATHER_ENTRY_SIZE: Final = _WEATHER_ENTRY.size


@dataclass(frozen=True, slots=True, kw_only=True)
class StateEntry:
    """One value-table record: a control's reported float value (§5.1).

    The value is left out of the ``repr``: the credential rule of
    ``structure.md`` SR-7.1 is applied later, so it can still hold a raw code.
    """

    uuid: str
    value: float = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class TextEntry:
    """One text-table record: a control's text and the icon that carries it (§5.2).

    The text is left out of the ``repr`` for the reason :class:`StateEntry` gives.
    """

    uuid: str
    icon_uuid: str
    text: str = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerTableEntry:
    """One daytimer record: the control, its default value and its timers (§5.3)."""

    uuid: str
    default_value: float
    timers: tuple[DaytimerEntry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherTableEntry:
    """One weather record: the control, its 2009-UTC instant and its forecasts (§5.4)."""

    uuid: str
    last_update: datetime
    forecasts: tuple[WeatherEntry, ...]


#: A wire UUID is 16 raw bytes (§4.1). Public, and imported as such by the
#: layers that read UUIDs out of other binary payloads; deliberately absent from
#: ``__all__``, which is exactly how the shipped interface carries it, so naming
#: it here changes no exported entry (WP-R.3 round 2, item 3).
UUID_BYTES: Final[int] = 16


def uuid_from_bytes_le(raw: bytes) -> str:
    """Print a 16-byte binary UUID in the Loxone **8-4-4-16** form.

    ``docs/spec/protocol.md`` §4.1: the wire order is ``Data1`` uint32 LE,
    ``Data2`` uint16 LE, ``Data3`` uint16 LE and eight raw ``Data4`` bytes —
    which is Python's little-endian constructor, ``UUID(bytes_le=...)``; a
    big-endian read of the whole 16 bytes is wrong. §4.2: the printable form is
    the document's own ``%08x-%04x-%04x-`` plus the raw ``Data4`` as 16
    lower-case hex digits with **no dashes**, so the canonical 8-4-4-4-12 text
    is rewritten by dropping the fourth dash. ``Data4`` is taken raw and is not
    byte-swapped.

    This is the one printable formatter of §10.5: every table here reads its
    UUIDs through it, so no table restates the order.

    Raises:
        LoxoneProtocolError: ``raw`` is not 16 bytes. §10.2 allows no other error
            type on the wire path; the reason **word** ``uuid-length`` is this
            lane's own coinage — §10.6's canonical list names no reason for a
            UUID of the wrong length — so it is declared invented in the WP-R.3
            protocol report (round 2, item 9), not presented as spec vocabulary.
    """
    if len(raw) != UUID_BYTES:
        message = f"a wire UUID is {UUID_BYTES} bytes, got {len(raw)}"
        raise LoxoneProtocolError(message, reason=ErrorReason.UUID_LENGTH)
    canonical = str(UUID(bytes_le=bytes(raw)))
    return f"{canonical[:23]}{canonical[24:]}"


def _truncated(table: str, declared: int, available: int) -> list[ProtocolDiagnostic]:
    """Return the single truncation diagnostic §5.6 asks a short body for."""
    return [
        ProtocolDiagnostic(
            reason=f"truncated-table:{table}",
            subject=f"decode_{table}_table",
            detail={"declared_bytes": declared, "available_bytes": available},
        )
    ]


def decode_value_records(body: bytes) -> tuple[list[StateEntry], list[ProtocolDiagnostic]]:
    """Decode identifier 2's body into value records plus any diagnostic (§5.1, §5.6).

    This is the diagnostic channel of §10.1: :mod:`aioloxone.protocol.framing`
    calls it and hands the diagnostics out as values, while the snapshot decoder
    :func:`decode_value_table` returns the records only. The body is read
    through a ``memoryview`` with in-place unpacking (§10.4).
    """
    view = memoryview(body)
    records: list[StateEntry] = []
    offset = 0
    while offset < len(view):
        remaining = len(view) - offset
        if remaining < _VALUE_RECORD.size:
            return records, _truncated("value", _VALUE_RECORD.size, remaining)
        raw_uuid, value = _VALUE_RECORD.unpack_from(view, offset)
        records.append(StateEntry(uuid=uuid_from_bytes_le(raw_uuid), value=value))
        offset += _VALUE_RECORD.size
    return records, []


def decode_text_records(body: bytes) -> tuple[list[TextEntry], list[ProtocolDiagnostic]]:
    """Decode identifier 3's body into text records plus any diagnostic (§5.2, §5.6).

    A record is ``36 + ceil4(textLength)``: the multiple-of-four padding belongs
    to the **text field**, never to the record, and the padding bytes are
    ignored [D v16 p. 21]. Text bytes are UTF-8, so multi-byte sequences count
    in bytes.

    Two survivals, kept apart on purpose:

    * the declared **text bytes are all present** but the body ends inside the
      final pad → the record is **kept** and one ``text-pad-short`` diagnostic
      names the shortfall [X — ``modules/BinaryEvent.js`` ``readTextEvents``
      keeps the text it already read; + P — no evidence shows firmware omitting
      the pad, so this is robustness, not a hardware claim];
    * the text bytes themselves are short → the record is **dropped** with
      ``truncated-table:text`` (§5.2's contrast with §5.6).

    Raises:
        LoxoneProtocolError: the text bytes are present but not UTF-8. §5.2
            refuses such a record but names no reason word for it, so
            ``text-not-utf8`` is a second lane coinage, declared as invented in
            the WP-R.3 protocol report beside ``uuid-length`` (round 2, item 9).
    """
    view = memoryview(body)
    records: list[TextEntry] = []
    offset = 0
    while offset < len(view):
        remaining = len(view) - offset
        if remaining < _TEXT_HEAD.size:
            return records, _truncated("text", _TEXT_HEAD.size, remaining)
        raw_uuid, raw_icon, text_length = _TEXT_HEAD.unpack_from(view, offset)
        body_start = offset + _TEXT_HEAD.size
        available_text = remaining - _TEXT_HEAD.size
        if available_text < text_length:
            return records, _truncated("text", _TEXT_HEAD.size + text_length, remaining)
        raw_text = bytes(view[body_start : body_start + text_length])
        try:
            text = raw_text.decode()
        except UnicodeDecodeError as exc:
            message = f"text-table record text is not UTF-8: {exc}"
            raise LoxoneProtocolError(message, reason=ErrorReason.TEXT_NOT_UTF8) from exc
        records.append(
            TextEntry(
                uuid=uuid_from_bytes_le(raw_uuid),
                icon_uuid=uuid_from_bytes_le(raw_icon),
                text=text,
            )
        )
        padded = (text_length + 3) // 4 * 4
        pad = padded - text_length
        if available_text - text_length < pad:
            return records, [
                ProtocolDiagnostic(
                    reason="text-pad-short",
                    subject="decode_text_table",
                    detail={
                        "shortfall_bytes": pad - (available_text - text_length),
                        "text_length": text_length,
                    },
                )
            ]
        offset += _TEXT_HEAD.size + padded
    return records, []


def decode_daytimer_records(body: bytes) -> tuple[list[DaytimerTableEntry], list[ProtocolDiagnostic]]:
    """Decode identifier 4's body into daytimer records plus any diagnostic (§5.3, §5.6).

    ``uuid(16) + float64 defaultValue + int32 count`` then ``count`` 24-byte
    entries, so a record consumes ``28 + 24 * count`` bytes. ``count`` is a
    **signed** int32: a negative count is not a size, is never used to advance
    the cursor, and is never negated, wrapped or clamped — the earlier complete
    records are kept and one truncation diagnostic names the table.

    ``from``/``to`` are minutes since local midnight and pass through raw;
    §9.4's helper pair renders them. The layout is [D v16 p. 22] but firmware-17
    emission of identifier 4 is unobserved: **LC-A.3-2**.
    """
    view = memoryview(body)
    records: list[DaytimerTableEntry] = []
    offset = 0
    while offset < len(view):
        remaining = len(view) - offset
        if remaining < _DAYTIMER_HEAD.size:
            return records, _truncated("daytimer", _DAYTIMER_HEAD.size, remaining)
        raw_uuid, default_value, count = _DAYTIMER_HEAD.unpack_from(view, offset)
        if count < 0:
            return records, _truncated("daytimer", DAYTIMER_ENTRY_SIZE * -count, 0)
        needed = _DAYTIMER_HEAD.size + DAYTIMER_ENTRY_SIZE * count
        if remaining < needed:
            return records, _truncated("daytimer", needed, remaining)
        timers: list[DaytimerEntry] = []
        cursor = offset + _DAYTIMER_HEAD.size
        for _ in range(count):
            timers.append(_daytimer_entry(_DAYTIMER_ENTRY.unpack_from(view, cursor)))
            cursor += DAYTIMER_ENTRY_SIZE
        records.append(
            DaytimerTableEntry(uuid=uuid_from_bytes_le(raw_uuid), default_value=default_value, timers=tuple(timers))
        )
        offset += needed
    return records, []


def _daytimer_entry(fields: tuple[int, int, int, int, float]) -> DaytimerEntry:
    """Build one :class:`aioloxone.contract.DaytimerEntry` from a 24-byte unpack.

    One named place where §5.3's field order is read once, so the order of the
    ``Struct`` and the order of the contract dataclass meet exactly here and the
    record loop below stays about the cursor. ``from``/``to`` stay raw minutes
    since local midnight; §9.4's helper pair renders them.
    """
    mode, minutes_from, minutes_to, need_activate, value = fields
    return DaytimerEntry(
        mode=mode,
        from_minutes=minutes_from,
        to_minutes=minutes_to,
        need_activate=need_activate,
        value=value,
    )


def decode_weather_records(body: bytes) -> tuple[list[WeatherTableEntry], list[ProtocolDiagnostic]]:
    """Decode identifier 7's body into weather records plus any diagnostic (§5.4, §5.6).

    ``uuid(16) + uint32 lastUpdate + int32 count`` then ``count`` 68-byte
    entries — five ``int32`` followed by six ``float64``, ``windSpeed`` included
    [D v16 p. 23; X, ``modules/BinaryEvent.js``]. ``lastUpdate`` is unsigned
    seconds since 2009-01-01 00:00 UTC and is converted by the documented 2009
    helper (§5.5, §9.2): it is a *documented* base, so it goes through
    :func:`~aioloxone.protocol.timebase.loxone_time_from_2009_epoch` and must
    not move when **LC-A.3-3** settles the forecast belief. The per-entry
    ``timestamp`` is the undocumented one: it keeps its raw value
    (``timestamp_raw``) and :func:`weather_entry_time` is the single named
    conversion for it. A negative ``count`` is handled exactly as in
    :func:`decode_daytimer_records` (§5.6).
    """
    view = memoryview(body)
    records: list[WeatherTableEntry] = []
    offset = 0
    while offset < len(view):
        remaining = len(view) - offset
        if remaining < _WEATHER_HEAD.size:
            return records, _truncated("weather", _WEATHER_HEAD.size, remaining)
        raw_uuid, last_update, count = _WEATHER_HEAD.unpack_from(view, offset)
        if count < 0:
            return records, _truncated("weather", WEATHER_ENTRY_SIZE * -count, 0)
        needed = _WEATHER_HEAD.size + WEATHER_ENTRY_SIZE * count
        if remaining < needed:
            return records, _truncated("weather", needed, remaining)
        forecasts = tuple(
            _weather_entry(_WEATHER_ENTRY.unpack_from(view, offset + _WEATHER_HEAD.size + index * WEATHER_ENTRY_SIZE))
            for index in range(count)
        )
        records.append(
            WeatherTableEntry(
                uuid=uuid_from_bytes_le(raw_uuid),
                last_update=loxone_time_from_2009_epoch(last_update),
                forecasts=forecasts,
            )
        )
        offset += needed
    return records, []


def _weather_entry(fields: tuple[int, int, int, int, int, float, float, float, float, float, float]) -> WeatherEntry:
    """Build one :class:`aioloxone.contract.WeatherEntry` from a 68-byte unpack.

    One named place for the field order of §5.4, so the order of the ``Struct``
    and the order of the contract dataclass meet once.
    """
    (
        timestamp_raw,
        weather_type,
        wind_direction,
        solar_radiation,
        relative_humidity,
        temperature,
        perceived_temperature,
        dew_point,
        precipitation,
        wind_speed,
        barometric_pressure,
    ) = fields
    return WeatherEntry(
        timestamp_raw=timestamp_raw,
        weather_type=weather_type,
        wind_direction=wind_direction,
        solar_radiation=solar_radiation,
        relative_humidity=relative_humidity,
        temperature=temperature,
        perceived_temperature=perceived_temperature,
        dew_point=dew_point,
        precipitation=precipitation,
        wind_speed=wind_speed,
        barometric_pressure=barometric_pressure,
    )


def decode_value_table(data: bytes) -> list[StateEntry]:
    """Decode identifier 2's body into value records (§5.1).

    The truncation diagnostic of §5.6 is dropped here because this snapshot
    signature has no channel for it: :func:`decode_value_records` is the same
    decode with the diagnostic values attached, and the framer — the only
    caller on the wire path — uses that (§10.1).
    """
    records, _ = decode_value_records(data)
    return records


def decode_text_table(data: bytes) -> list[TextEntry]:
    """Decode identifier 3's body into text records (§5.2); see :func:`decode_value_table`."""
    records, _ = decode_text_records(data)
    return records


def decode_daytimer_table(data: bytes) -> list[DaytimerTableEntry]:
    """Decode identifier 4's body into daytimer records (§5.3); see :func:`decode_value_table`."""
    records, _ = decode_daytimer_records(data)
    return records


def decode_weather_table(data: bytes) -> list[WeatherTableEntry]:
    """Decode identifier 7's body into weather records (§5.4); see :func:`decode_value_table`."""
    records, _ = decode_weather_records(data)
    return records


def weather_entry_time(timestamp_raw: int, *, base: datetime = EPOCH_2009_UTC) -> datetime:
    """Convert a forecast entry's raw ``timestamp`` on the 2009-UTC base.

    The [I] helper of §5.5 and §9.1 whose epoch belief **LC-A.3-3** settles —
    the shipped name on this module. It forwards to
    :func:`aioloxone.protocol.timebase.weather_entry_time` so that the 2009 base
    and the single switch-point stay in one place (§10.5).
    """
    return forecast_time(timestamp_raw, base=base)
