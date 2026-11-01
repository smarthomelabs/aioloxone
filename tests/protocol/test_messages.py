"""Message → contract mapping tests (WP-A.3).

The decoders emit typed messages; the session contract consumes events
(``docs/contract.md``). Value-table entries are per-uuid state updates
(``subscribe(uuid, cb)``, corpus-only ``"state"`` lines); text, daytimer,
weather and out-of-service become contract events serialised exactly like
``schema/contract-v1.json``.
"""

from __future__ import annotations

from datetime import UTC, datetime

from aioloxone.contract import (
    DaytimerEntry,
    DaytimerEvent,
    OutOfService,
    TextStateEvent,
    WeatherEntry,
    WeatherEvent,
)
from aioloxone.protocol.messages import (
    BinaryFile,
    DaytimerTable,
    KeepaliveReply,
    TextReply,
    TextTable,
    ValueTable,
    WeatherTable,
    expected_events,
    to_contract_events,
)
from aioloxone.protocol.tables import DaytimerTableEntry, StateEntry, TextEntry, WeatherTableEntry

UUID_A = "c0ffee00-0001-0002-030405060708090a"
ICON = "deadbeef-0001-0002-030405060708090c"


def test_value_table_becomes_corpus_state_lines() -> None:
    message = ValueTable(entries=(StateEntry(uuid=UUID_A, value=23.5),))
    assert to_contract_events(message) == ()  # states go through subscribe(), not events
    assert expected_events(message) == [{"type": "state", "uuid": UUID_A, "value": 23.5}]


def test_text_table_becomes_text_state_events() -> None:
    message = TextTable(entries=(TextEntry(uuid=UUID_A, icon_uuid=ICON, text="hall"),))
    events = to_contract_events(message)
    assert events == (TextStateEvent(uuid=UUID_A, icon_uuid=ICON, text="hall"),)
    assert expected_events(message) == [{"type": "text_state", "uuid": UUID_A, "icon_uuid": ICON, "text": "hall"}]


def test_daytimer_table_becomes_daytimer_events() -> None:
    timer = DaytimerEntry(mode=1, from_minutes=420, to_minutes=1320, need_activate=1, value=1.0)
    message = DaytimerTable(entries=(DaytimerTableEntry(uuid=UUID_A, default_value=0.5, timers=(timer,)),))
    events = to_contract_events(message)
    assert events == (DaytimerEvent(uuid=UUID_A, default_value=0.5, entries=(timer,)),)
    (line,) = expected_events(message)
    assert line == {
        "type": "daytimer",
        "uuid": UUID_A,
        "default_value": 0.5,
        "entries": [{"mode": 1, "from_minutes": 420, "to_minutes": 1320, "need_activate": 1, "value": 1.0}],
    }


def test_weather_table_becomes_weather_events_with_raw_timestamps() -> None:
    """WeatherEntry keeps timestamp_raw raw (verification debt 4 / LC-A.3-3)."""
    forecast = WeatherEntry(
        timestamp_raw=555_560_000,
        weather_type=3,
        wind_direction=180,
        solar_radiation=250,
        relative_humidity=64,
        temperature=7.5,
        perceived_temperature=5.25,
        dew_point=1.0,
        precipitation=0.5,
        wind_speed=12.5,
        barometric_pressure=1013.25,
    )
    last_update = datetime(2026, 8, 10, 0, 59, 15, tzinfo=UTC)
    message = WeatherTable(entries=(WeatherTableEntry(uuid=UUID_A, last_update=last_update, forecasts=(forecast,)),))
    events = to_contract_events(message)
    assert events == (WeatherEvent(uuid=UUID_A, last_update=last_update, entries=(forecast,)),)
    (line,) = expected_events(message)
    assert line["type"] == "weather"
    assert line["last_update"] == "2026-08-10T00:59:15+00:00"
    assert line["entries"][0]["timestamp_raw"] == 555_560_000


def test_out_of_service_maps_to_the_contract_event() -> None:
    assert to_contract_events(OutOfService()) == (OutOfService(),)
    assert expected_events(OutOfService()) == [{"type": "out_of_service"}]


def test_replies_files_and_keepalive_produce_no_events() -> None:
    for message in (TextReply(text="x"), BinaryFile(data=b"\x01"), KeepaliveReply()):
        assert to_contract_events(message) == ()
        assert expected_events(message) == []
