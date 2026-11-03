from aioloxone.protocol.tables import WeatherEntry, WeatherTableEntry
from aioloxone.structure.model import WeatherServerInfo
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum

__all__ = ['WeatherCondition', 'WeatherField', 'WeatherServer', 'ForecastEntry', 'WeatherSnapshot', 'decode_weather_table']

class WeatherCondition(IntEnum):
    UNKNOWN = 0
    CLEAR_SKY = 1
    CLEAR = 2
    PARTLY_CLOUDY = 3
    HEAVY_CLOUD_COVER = 4
    CLOUDY = 5
    FOG = 6
    OVERCAST = 7
    LIGHT_RAIN = 10
    RAIN = 11
    HEAVY_RAIN = 12
    DRIZZLE = 13
    SLEET = 14
    HEAVY_FREEZING_RAIN = 15
    LIGHT_SHOWER = 16
    HEAVY_RAIN_SHOWERS = 17
    THUNDERSTORMS = 18
    STRONG_THUNDERSTORMS = 19
    LIGHT_SNOW = 20
    SNOW = 21
    HEAVY_SNOW = 22
    LIGHT_SNOW_SHOWERS = 23
    HEAVY_SNOW_SHOWERS = 24
    LIGHT_SLEET = 25
    SLEET_WET = 26
    HEAVY_SLEET = 27
    LIGHT_SLEET_SHOWERS = 28
    HEAVY_SLEET_SHOWERS = 29
    @classmethod
    def from_type_id(cls, type_id: object) -> WeatherCondition: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherField:
    id: int
    name: str = ...
    analog: bool = ...
    unit: str | None = ...
    format: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherServer:
    states: Mapping[str, str]
    formats: Mapping[str, str]
    fields: tuple[WeatherField, ...] = ...
    type_texts: Mapping[int, str] = field(default_factory=dict)
    @classmethod
    def from_info(cls, info: WeatherServerInfo | None) -> WeatherServer | None: ...
    @property
    def actual_uuid(self) -> str | None: ...
    @property
    def forecast_uuid(self) -> str | None: ...
    def state_name(self, uuid: str) -> str | None: ...
    def condition_text(self, condition: WeatherCondition) -> str | None: ...
    def field(self, field_id: int) -> WeatherField | None: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class ForecastEntry:
    raw: WeatherEntry
    @property
    def time(self) -> datetime: ...
    @property
    def condition(self) -> WeatherCondition: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherSnapshot:
    uuid: str
    last_update: datetime
    entries: tuple[ForecastEntry, ...]
    fields: Mapping[int, WeatherField]
    kind: str | None = ...
    @property
    def first(self) -> ForecastEntry | None: ...

def decode_weather_table(table: WeatherTableEntry, fields: Sequence[WeatherField] | Mapping[int, WeatherField] = ()) -> WeatherSnapshot: ...
