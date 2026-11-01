"""Every server-side encoder against the A.3 decoder it pairs with.

The fake has to *write* what the library *reads*, so each test here encodes a
value, feeds the bytes to the decoder from :mod:`aioloxone.protocol.tables`
and asks for the original back.  A layout mistake then fails in both
directions at once instead of hiding in whichever half nobody tested — the
reason the encoders live next to the decoders' documentation rather than
inside the server.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Final

import pytest

from aioloxone.contract import DaytimerEntry, WeatherEntry
from aioloxone.protocol.framing import MessageType, parse_header
from aioloxone.protocol.tables import (
    UUID_BYTES,
    DaytimerTableEntry,
    StateEntry,
    TextEntry,
    WeatherTableEntry,
    decode_daytimer_table,
    decode_text_table,
    decode_value_table,
    decode_weather_table,
    uuid_from_bytes_le,
)
from aioloxone.testing.encoding import (
    encode_daytimer_table,
    encode_header,
    encode_text_table,
    encode_value_table,
    encode_weather_table,
    uuid_to_bytes_le,
)

#: A synthetic uuid pair; the same placeholder style as the structure module.
UUID_A: Final = "c0ffee30-0001-0002-0304050607080911"
UUID_B: Final = "deadbeef-0001-0002-0304050607080912"


def test_a_uuid_encodes_to_the_wires_own_bytes() -> None:
    """[D v16.0 p. 20] the first three groups are little-endian, the last is raw."""
    packed = uuid_to_bytes_le(UUID_A)
    assert len(packed) == UUID_BYTES
    assert uuid_from_bytes_le(packed) == UUID_A
    assert uuid_from_bytes_le(uuid_to_bytes_le(UUID_A.replace("-", ""))) == UUID_A


def test_a_header_announces_its_body() -> None:
    """[D v16.0 p. 19] ``cBinType/cIdentifier/cInfo/cReserved/nLen``."""
    body = encode_value_table([StateEntry(uuid=UUID_A, value=1.0)])
    header = parse_header(encode_header(MessageType.VALUE_TABLE, body))
    assert header.type is MessageType.VALUE_TABLE
    assert header.length == len(body)
    assert header.estimated is False
    assert header.carries_body is True


def test_an_estimated_header_says_so() -> None:
    """[D v16.0 p. 20] the estimated flag rides the info byte, never a new field."""
    header = parse_header(encode_header(MessageType.TEXT_TABLE, b"ab", estimated=True, declare=99))
    assert header.estimated is True
    assert header.length == 99  # the *declared* size, which is why it is a hint


def test_a_value_table_round_trips() -> None:
    """[D v16.0 p. 21] 24 bytes per entry: uuid then float64."""
    entries = [StateEntry(uuid=UUID_A, value=0.0), StateEntry(uuid=UUID_B, value=-17.25)]
    assert decode_value_table(encode_value_table(entries)) == entries


def test_an_empty_table_is_empty_bytes() -> None:
    """The fake skips an empty table instead of announcing a zero-length one."""
    assert encode_value_table(()) == b""
    assert encode_text_table(()) == b""
    assert encode_daytimer_table(()) == b""
    assert encode_weather_table(()) == b""


@pytest.mark.parametrize("text", ["", "a", "abc", "abcd", "abcde", "1234567", "Ünïcödé ✓"])
def test_a_text_table_round_trips_at_every_alignment(text: str) -> None:
    """[D v16.0 p. 21] the record is ``36 + ceil4(len)`` — padding is not content.

    Every alignment matters because the fork and the document disagree for
    lengths that are already a multiple of four, so the encoder follows the
    decoder rather than either third-party reading.
    """
    entries = [TextEntry(uuid=UUID_A, icon_uuid=UUID_B, text=text)]
    body = encode_text_table(entries)
    assert decode_text_table(body) == entries
    assert len(body) % 4 == 0


def test_several_text_records_stay_aligned() -> None:
    """Padding between records, not only after the last one."""
    entries = [
        TextEntry(uuid=UUID_A, icon_uuid=UUID_B, text="one"),
        TextEntry(uuid=UUID_B, icon_uuid=UUID_A, text="a longer piece of text"),
        TextEntry(uuid=UUID_A, icon_uuid=UUID_B, text="four"),
    ]
    assert decode_text_table(encode_text_table(entries)) == entries


def test_a_daytimer_table_round_trips() -> None:
    """[D v16.0 p. 22] header per control, then one record per timer."""
    entries = [
        DaytimerTableEntry(
            uuid=UUID_A,
            default_value=1.5,
            timers=(
                DaytimerEntry(mode=1, from_minutes=480, to_minutes=1320, need_activate=0, value=21.0),
                DaytimerEntry(mode=2, from_minutes=0, to_minutes=60, need_activate=1, value=0.0),
            ),
        ),
        DaytimerTableEntry(uuid=UUID_B, default_value=0.0, timers=()),
    ]
    assert decode_daytimer_table(encode_daytimer_table(entries)) == entries


def test_a_weather_table_round_trips() -> None:
    """[D v16.0 p. 22-23] the table's ``lastUpdate`` uses the 2009-UTC epoch.

    The forecast's own timestamp stays raw in both directions: its epoch is
    unverified (LC-A.3-3), so neither half converts it and neither half can
    silently invent one.
    """
    last_update = datetime(2009, 1, 1, tzinfo=UTC) + timedelta(days=100, hours=3)
    forecast = WeatherEntry(
        timestamp_raw=1_700_000,
        weather_type=3,
        wind_direction=225,
        solar_radiation=400,
        relative_humidity=61,
        temperature=19.5,
        perceived_temperature=19.0,
        dew_point=11.25,
        precipitation=0.5,
        wind_speed=3.25,
        barometric_pressure=1013.5,
    )
    entries = [WeatherTableEntry(uuid=UUID_A, last_update=last_update, forecasts=(forecast,))]
    decoded = decode_weather_table(encode_weather_table(entries))
    assert decoded == entries
    assert decoded[0].last_update == last_update
    assert decoded[0].forecasts[0].timestamp_raw == forecast.timestamp_raw
