"""Event table decoder tests (WP-A.3): bytes in, typed values out.

Every expected value is hand-assembled from the documented layouts
[DEPRECATED prose kept for readability — tags below] [D] (*Communicating
with the Miniserver* v16.0 p. 21-23, R4 §2.7). The uuid byte-order tests
pin the wire order via ``uuid.UUID(bytes_le=...)`` (contract-review
requirement): ``str(uuid)`` is *not* Loxone's form.
"""

from __future__ import annotations

import logging
import struct
import uuid as uuid_module
from datetime import timedelta

import pytest

from aioloxone.protocol.tables import (
    DaytimerEntry,
    StateEntry,
    TextEntry,
    WeatherEntry,
    decode_daytimer_table,
    decode_text_table,
    decode_value_table,
    decode_weather_table,
    uuid_from_bytes_le,
    weather_entry_time,
)
from aioloxone.protocol.timebase import EPOCH_2009_UTC

# synthetic uuids only (AGENTS.md rule 2)
UUID_STR = "c0ffee00-0001-0002-030405060708090a"
# the same uuid in the conventional dotted spelling: the tail is split
# 4-12, where Loxone spells the last 8 bytes as one 16-digit group
UUID_DOTTED = "c0ffee00-0001-0002-0304-05060708090a"


def wire_uuid(value: str) -> bytes:
    return uuid_module.UUID(value).bytes_le


def value_record(value_uuid: str, value: float) -> bytes:
    return wire_uuid(value_uuid) + struct.pack("<d", value)


# --------------------------------------------------------------------- uuid byte order
def test_uuid_wire_order_is_bytes_le() -> None:
    """[D] Data1/Data2/Data3 LE + Data4 raw == uuid.UUID(bytes_le=...)."""
    raw = bytes.fromhex("00ee ffc0 0100 0200 030405060708090a".replace(" ", ""))
    # cross-checked against Python's own little-endian form of the same uuid
    assert wire_uuid(UUID_STR) == raw == uuid_module.UUID("c0ffee00-0001-0002-0304-05060708090a").bytes_le
    assert uuid_from_bytes_le(raw) == UUID_STR


def test_uuid_string_form_is_loxone_8_4_4_16_not_str_uuid() -> None:
    """[D] v16.0 p.23: the last 8 bytes are 16 hex digits without a dash."""
    parsed = uuid_module.UUID(bytes_le=wire_uuid(UUID_STR))
    assert str(parsed) == UUID_DOTTED  # the plain str(uuid) form is NOT Loxone's
    assert uuid_from_bytes_le(wire_uuid(UUID_STR)) == UUID_STR
    assert uuid_from_bytes_le(bytes(16)) == "00000000-0000-0000-0000000000000000"


def test_uuid_rejects_wrong_length() -> None:
    with pytest.raises(ValueError, match="bytes_le"):
        uuid_from_bytes_le(b"\x00" * 15)


# --------------------------------------------------------------------- value table
@pytest.mark.parametrize("value", [0.0, -1.0, 1.0, 23.5, 1234.5, float("inf")])
def test_value_table_single_record(value: float) -> None:
    assert decode_value_table(value_record(UUID_STR, value)) == [StateEntry(uuid=UUID_STR, value=value)]


def test_value_table_multiple_records_keep_order() -> None:
    data = value_record(UUID_STR, 1.5) + value_record("c0ffee01-0001-0002-030405060708090b", -2.5)
    assert decode_value_table(data) == [
        StateEntry(uuid=UUID_STR, value=1.5),
        StateEntry(uuid="c0ffee01-0001-0002-030405060708090b", value=-2.5),
    ]


def test_value_table_empty() -> None:
    assert decode_value_table(b"") == []


def test_value_table_truncated_tail_dropped_with_one_warning(caplog: pytest.LogCaptureFixture) -> None:
    data = value_record(UUID_STR, 1.0) + b"\x01\x02\x03"
    with caplog.at_level(logging.WARNING, logger="aioloxone.protocol.tables"):
        entries = decode_value_table(data)
    assert entries == [StateEntry(uuid=UUID_STR, value=1.0)]
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "trailing partial record" in warnings[0].getMessage()


# --------------------------------------------------------------------- text table
@pytest.mark.parametrize("text", ["", "a", "ab", "abc", "abcd", "abcde", "ä£€"])
def test_text_table_alignment_every_padding_case(text: str) -> None:
    """[D] text padded to a multiple of 4; lengths 0-5 hit every remainder."""
    raw = text.encode()
    icon = "deadbeef-0001-0002-030405060708090c"
    payload = wire_uuid(UUID_STR) + wire_uuid(icon) + struct.pack("<I", len(raw)) + raw
    payload += b"\x00" * (-(-len(raw) // 4) * 4 - len(raw))
    assert decode_text_table(payload) == [TextEntry(uuid=UUID_STR, icon_uuid=icon, text=text)]


def test_text_table_two_records_back_to_back() -> None:
    icon = "deadbeef-0001-0002-030405060708090c"
    one = wire_uuid(UUID_STR) + wire_uuid(icon) + struct.pack("<I", 1) + b"A\x00\x00\x00"
    two = wire_uuid("c0ffee01-0001-0002-030405060708090b") + wire_uuid(icon) + struct.pack("<I", 4) + b"BCDE"
    assert decode_text_table(one + two) == [
        TextEntry(uuid=UUID_STR, icon_uuid=icon, text="A"),
        TextEntry(uuid="c0ffee01-0001-0002-030405060708090b", icon_uuid=icon, text="BCDE"),
    ]


def test_text_table_empty() -> None:
    assert decode_text_table(b"") == []


def test_text_table_non_utf8_uses_replacement_never_crashes() -> None:
    raw = b"a\xffb"  # 0xFF is not valid UTF-8 anywhere
    payload = wire_uuid(UUID_STR) + wire_uuid("deadbeef-0001-0002-030405060708090c")
    payload += struct.pack("<I", len(raw)) + raw + b"\x00"
    entries = decode_text_table(payload)
    assert entries[0].text == "a\ufffdb"


def test_text_table_truncated_text_dropped_with_one_warning(caplog: pytest.LogCaptureFixture) -> None:
    icon = "deadbeef-0001-0002-030405060708090c"
    good = wire_uuid(UUID_STR) + wire_uuid(icon) + struct.pack("<I", 4) + b"BCDE"
    # declared 8 text bytes, only 3 present
    bad = wire_uuid("c0ffee01-0001-0002-030405060708090b") + wire_uuid(icon) + struct.pack("<I", 8) + b"XYZ"
    with caplog.at_level(logging.WARNING, logger="aioloxone.protocol.tables"):
        entries = decode_text_table(good + bad)
    assert entries == [TextEntry(uuid=UUID_STR, icon_uuid=icon, text="BCDE")]
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1


def test_text_table_short_trailing_header_dropped(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="aioloxone.protocol.tables"):
        assert decode_text_table(b"\x03\x00\x00") == []
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1


# --------------------------------------------------------------------- daytimer table
def _daytimer_record(
    value_uuid: str,
    default: float,
    timers: list[tuple[int, int, int, int, float]],
) -> bytes:
    data = wire_uuid(value_uuid) + struct.pack("<di", default, len(timers))
    for mode, since, until, need, value in timers:
        data += struct.pack("<4id", mode, since, until, need, value)
    return data


def test_daytimer_table_full_entry() -> None:
    """[D] layout v16.0 p.22: uuid, dDefValue, nrEntries, n x {4 int32, double}."""
    timers = [(1, 420, 1320, 1, 1.0), (2, 0, 1439, 0, 0.25)]
    entries = decode_daytimer_table(_daytimer_record(UUID_STR, 0.5, timers))
    assert entries[0].uuid == UUID_STR
    assert entries[0].default_value == 0.5
    assert entries[0].timers == (
        DaytimerEntry(mode=1, from_minutes=420, to_minutes=1320, need_activate=1, value=1.0),
        DaytimerEntry(mode=2, from_minutes=0, to_minutes=1439, need_activate=0, value=0.25),
    )


def test_daytimer_table_zero_entries() -> None:
    entries = decode_daytimer_table(_daytimer_record(UUID_STR, 0.0, []))
    assert entries[0].timers == ()


def test_daytimer_table_two_controls() -> None:
    data = _daytimer_record(UUID_STR, 1.0, [(1, 1, 2, 0, 1.0)]) + _daytimer_record(
        "c0ffee01-0001-0002-030405060708090b", 0.0, []
    )
    assert [e.uuid for e in decode_daytimer_table(data)] == [UUID_STR, "c0ffee01-0001-0002-030405060708090b"]


def test_daytimer_table_truncated_record_dropped(caplog: pytest.LogCaptureFixture) -> None:
    good = _daytimer_record(UUID_STR, 1.0, [(1, 1, 2, 0, 1.0)])
    # declares two timers but carries one
    bad = (
        wire_uuid("c0ffee01-0001-0002-030405060708090b")
        + struct.pack("<di", 0.0, 2)
        + struct.pack("<4id", 1, 1, 2, 0, 1.0)
    )
    with caplog.at_level(logging.WARNING, logger="aioloxone.protocol.tables"):
        entries = decode_daytimer_table(good + bad)
    assert [e.uuid for e in entries] == [UUID_STR]
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1


def test_daytimer_table_negative_count_is_truncation_not_crash(caplog: pytest.LogCaptureFixture) -> None:
    data = wire_uuid(UUID_STR) + struct.pack("<di", 0.0, -7)
    with caplog.at_level(logging.WARNING, logger="aioloxone.protocol.tables"):
        assert decode_daytimer_table(data) == []


# --------------------------------------------------------------------- weather table
def _weather_record(
    value_uuid: str,
    last_update: int,
    forecasts: list[tuple[tuple[int, int, int, int, int], tuple[float, float, float, float, float, float]]],
) -> bytes:
    data = wire_uuid(value_uuid) + struct.pack("<Ii", last_update, len(forecasts))
    for ints, floats in forecasts:
        data += struct.pack("<5i", *ints) + struct.pack("<6d", *floats)
    return data


def test_weather_table_full_entry() -> None:
    """[D] layout v16.0 p.22-23: five int32 then six float64 per forecast."""
    ints = (555_560_000, 3, 180, 250, 64)
    floats = (7.5, 5.25, 1.0, 0.5, 12.5, 1013.25)
    entries = decode_weather_table(_weather_record(UUID_STR, 555_555_555, [(ints, floats)]))
    assert len(entries) == 1
    entry = entries[0]
    assert entry.uuid == UUID_STR
    assert entry.last_update == EPOCH_2009_UTC + timedelta(seconds=555_555_555)
    forecast = entry.forecasts[0]
    assert isinstance(forecast, WeatherEntry)
    assert forecast.timestamp_raw == 555_560_000  # kept raw: epoch unverified (LC-A.3-3)
    assert forecast.weather_type == 3
    assert forecast.wind_direction == 180
    assert forecast.solar_radiation == 250
    assert forecast.relative_humidity == 64
    assert forecast.temperature == 7.5
    assert forecast.perceived_temperature == 5.25
    assert forecast.dew_point == 1.0
    assert forecast.precipitation == 0.5
    assert forecast.wind_speed == 12.5
    assert forecast.barometric_pressure == 1013.25


def test_weather_table_two_forecasts_and_two_controls() -> None:
    one = _weather_record(UUID_STR, 1, [((2, 1, 1, 1, 1), (1.0,) * 6), ((3, 1, 1, 1, 1), (2.0,) * 6)])
    two = _weather_record("c0ffee01-0001-0002-030405060708090b", 2, [])
    entries = decode_weather_table(one + two)
    assert [e.uuid for e in entries] == [UUID_STR, "c0ffee01-0001-0002-030405060708090b"]
    assert [f.timestamp_raw for f in entries[0].forecasts] == [2, 3]


def test_weather_table_truncated_forecast_dropped(caplog: pytest.LogCaptureFixture) -> None:
    good = _weather_record(UUID_STR, 1, [((2, 1, 1, 1, 1), (1.0,) * 6)])
    bad = wire_uuid("c0ffee01-0001-0002-030405060708090b") + struct.pack("<Ii", 1, 1) + b"\x00" * 10
    with caplog.at_level(logging.WARNING, logger="aioloxone.protocol.tables"):
        entries = decode_weather_table(good + bad)
    assert [e.uuid for e in entries] == [UUID_STR]
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1


# --------------------------------------------------------------------- weather entry time
def test_weather_entry_time_default_assumption_is_2009_utc() -> None:
    """[I] unverified (LC-A.3-3): per-entry timestamp assumed 2009-UTC."""
    assert weather_entry_time(0) == EPOCH_2009_UTC


def test_weather_entry_time_accepts_a_corrected_base() -> None:
    """If LC-A.3-3 finds a Unix base, flipping the call site's base is the fix."""
    from datetime import UTC, datetime

    assert weather_entry_time(0, base=datetime(1970, 1, 1, tzinfo=UTC)) == datetime(1970, 1, 1, tzinfo=UTC)
