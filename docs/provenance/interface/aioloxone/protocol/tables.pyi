from aioloxone.contract import DaytimerEntry as DaytimerEntry, WeatherEntry as WeatherEntry
from dataclasses import dataclass
from datetime import datetime

__all__ = ['DaytimerEntry', 'WeatherEntry', 'uuid_from_bytes_le', 'TextEntry', 'decode_text_table', 'StateEntry', 'decode_value_table', 'DaytimerTableEntry', 'decode_daytimer_table', 'WeatherTableEntry', 'decode_weather_table', 'weather_entry_time']

def uuid_from_bytes_le(raw: bytes) -> str: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class TextEntry:
    uuid: str
    icon_uuid: str
    text: str

def decode_text_table(data: bytes) -> list[TextEntry]: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class StateEntry:
    uuid: str
    value: float

def decode_value_table(data: bytes) -> list[StateEntry]: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerTableEntry:
    uuid: str
    default_value: float
    timers: tuple[DaytimerEntry, ...]

def decode_daytimer_table(data: bytes) -> list[DaytimerTableEntry]: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherTableEntry:
    uuid: str
    last_update: datetime
    forecasts: tuple[WeatherEntry, ...]

def decode_weather_table(data: bytes) -> list[WeatherTableEntry]: ...
def weather_entry_time(timestamp_raw: int, *, base: datetime = ...) -> datetime: ...
