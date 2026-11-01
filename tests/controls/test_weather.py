"""Weather: typed weatherServer section and identifier-7 table mapping (WP-A.12)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from aioloxone.controls.weather import (
    ForecastEntry,
    WeatherCondition,
    WeatherField,
    WeatherServer,
    decode_weather_table,
)
from aioloxone.protocol.tables import WeatherEntry, WeatherTableEntry, weather_entry_time
from aioloxone.structure import Structure
from aioloxone.structure.model import WeatherServerInfo
from fixtures import _a12_structure_fixture  # noqa: F401 - registers the a12_structure session fixture

ACTUAL = "77000000-0000-0000-ffff000000000001"
FORECAST = "77000000-0000-0000-ffff000000000002"


def _entry(**overrides: object) -> WeatherEntry:
    values: dict[str, object] = {
        "timestamp_raw": 31536000,  # 2010-01-01 on the 2009 epoch [I]
        "weather_type": 2,
        "wind_direction": 180,
        "solar_radiation": 300,
        "relative_humidity": 65,
        "temperature": 21.5,
        "perceived_temperature": 21.0,
        "dew_point": 12.0,
        "precipitation": 0.0,
        "wind_speed": 7.5,
        "barometric_pressure": 1013.0,
    }
    values.update(overrides)
    return WeatherEntry(**values)  # type: ignore[arg-type]


class TestConditionMapping:
    def test_conditions_are_keyed_by_id_not_text(self) -> None:
        # Non-vacuity: a text-mapped port (the fork matched weatherTypeTexts)
        # fails here — the mapping must survive a project language change.
        assert WeatherCondition.from_type_id(2) is WeatherCondition.CLEAR
        assert WeatherCondition.from_type_id(18) is WeatherCondition.THUNDERSTORMS
        assert WeatherCondition.from_type_id(1) is WeatherCondition.CLEAR_SKY

    @pytest.mark.parametrize("dead_id", [8, 9])
    def test_documented_unused_slots(self, dead_id: int) -> None:
        assert WeatherCondition.from_type_id(dead_id) is WeatherCondition.UNKNOWN

    def test_unknown_values_stay_unknown(self) -> None:
        assert WeatherCondition.from_type_id(200) is WeatherCondition.UNKNOWN
        assert WeatherCondition.from_type_id("sunny") is WeatherCondition.UNKNOWN
        assert WeatherCondition.from_type_id(True) is WeatherCondition.UNKNOWN  # noqa: FBT003 - bool is not an id
        assert WeatherCondition.from_type_id(None) is WeatherCondition.UNKNOWN


class TestWeatherServerSection:
    def test_from_parsed_structure(self, a12_structure: Structure) -> None:
        server = WeatherServer.from_info(a12_structure.weather_server)
        assert server is not None
        assert server.actual_uuid == ACTUAL
        assert server.forecast_uuid == FORECAST
        assert server.state_name(ACTUAL) == "actual"
        assert server.state_name(FORECAST) == "forecast"
        assert server.state_name("unknown-uuid") is None
        # weatherFieldTypes arrive scrambled; fields sort by id [D shape].
        assert [field.id for field in server.fields] == [1, 2, 26]
        temperature = server.field(2)
        assert temperature is not None
        assert temperature.name == "Temperature"
        assert temperature.unit == "°C"
        condition = server.field(1)
        assert condition is not None
        assert condition.analog is False
        assert server.field(999) is None
        assert server.type_texts[2] == "clear"
        assert server.condition_text(WeatherCondition.CLEAR) == "clear"
        assert server.condition_text(WeatherCondition.SNOW) is None

    def test_from_none(self) -> None:
        assert WeatherServer.from_info(None) is None  # no weather subscription [D]

    def test_texts_never_drive_the_condition(self) -> None:
        # A project-language section: same ids, different words; the typed
        # condition is unaffected [D, R4 §2.11].
        server = WeatherServer(
            states={"actual": "u1", "forecast": "u2"},
            formats={},
            fields=(),
            type_texts={2: "ensoleillé"},
        )
        assert server.condition_text(WeatherCondition.CLEAR) == "ensoleillé"
        assert WeatherCondition.from_type_id(2) is WeatherCondition.CLEAR

    def test_malformed_section_degrades(self) -> None:
        info = WeatherServerInfo(
            states={},
            formats={},
            raw={
                "weatherFieldTypes": ["not-a-mapping", {"noId": 1}, {"id": True}],
                "weatherTypeTexts": {"nope": "x", "3": "cloudy", "5": "int-key"},
            },
        )
        server = WeatherServer.from_info(info)
        assert server is not None
        assert server.fields == ()
        assert server.type_texts == {3: "cloudy", 5: "int-key"}  # int keys pass through too


class TestTableMapping:
    def test_decode_maps_entries_and_fields(self) -> None:
        table = WeatherTableEntry(
            uuid="77000000-0000-0000-ffff000000000001",
            last_update=datetime(2026, 11, 1, tzinfo=UTC),
            forecasts=(_entry(), _entry(weather_type=18, timestamp_raw=31622400)),
        )
        fields = [WeatherField(id=2, name="Temperature", unit="°C"), WeatherField(id=1)]
        snapshot = decode_weather_table(table, fields)
        assert snapshot.uuid == table.uuid
        assert snapshot.last_update == table.last_update
        assert len(snapshot.entries) == 2
        assert all(isinstance(entry, ForecastEntry) for entry in snapshot.entries)
        first = snapshot.first
        assert first is not None
        assert first.condition is WeatherCondition.CLEAR
        assert first.raw.temperature == 21.5
        assert snapshot.entries[1].condition is WeatherCondition.THUNDERSTORMS
        # [I, LC-A.12-5] the timestamp rides A.3's named epoch helper.
        assert first.time == weather_entry_time(31536000)
        assert first.time == datetime(2009, 1, 1, tzinfo=UTC) + timedelta(seconds=31536000)
        assert snapshot.fields[2].unit == "°C"
        assert snapshot.kind is None

    def test_mapping_accepts_field_mapping_and_empty(self) -> None:
        table = WeatherTableEntry(uuid="u", last_update=datetime(2026, 1, 1, tzinfo=UTC), forecasts=())
        fields = {4: WeatherField(id=4, name="Humidity")}
        snapshot = decode_weather_table(table, fields)
        assert snapshot.fields == fields
        assert decode_weather_table(table).fields == {}
        assert snapshot.first is None  # empty table [policy]
