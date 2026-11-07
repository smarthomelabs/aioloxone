# Interface stub written by scripts/r3/build-lane-repo.sh (WP-H.2). The
# implementation is absent by design: this repository never held a derived
# body (WP-R R.3, red-team A-1/A-2). Signatures are the committed snapshot
# bytes; module-level constants bind a placeholder sentinel of their type
# (values the snapshot carries are kept verbatim) so package imports
# resolve; every function body raises so a stale cross-lane import fails
# loudly instead of answering None. Imports the snapshot needs only for
# annotations may sit under TYPE_CHECKING to keep the stub import graph
# acyclic (round 2: the snapshot import set is a superset of what the
# real modules execute at runtime, and that superset cycles). ruff: noqa

from __future__ import annotations

from aioloxone.contract import DaytimerEntry as DaytimerEntry, WeatherEntry as WeatherEntry
from dataclasses import dataclass
from datetime import datetime

__all__ = ['DaytimerEntry', 'WeatherEntry', 'uuid_from_bytes_le', 'TextEntry', 'decode_text_table', 'StateEntry', 'decode_value_table', 'DaytimerTableEntry', 'decode_daytimer_table', 'WeatherTableEntry', 'decode_weather_table', 'weather_entry_time']

def uuid_from_bytes_le(raw: bytes) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class TextEntry:
    uuid: str
    icon_uuid: str
    text: str

def decode_text_table(data: bytes) -> list[TextEntry]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class StateEntry:
    uuid: str
    value: float

def decode_value_table(data: bytes) -> list[StateEntry]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerTableEntry:
    uuid: str
    default_value: float
    timers: tuple[DaytimerEntry, ...]

def decode_daytimer_table(data: bytes) -> list[DaytimerTableEntry]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherTableEntry:
    uuid: str
    last_update: datetime
    forecasts: tuple[WeatherEntry, ...]

def decode_weather_table(data: bytes) -> list[WeatherTableEntry]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def weather_entry_time(timestamp_raw: int, *, base: datetime = ...) -> datetime: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
