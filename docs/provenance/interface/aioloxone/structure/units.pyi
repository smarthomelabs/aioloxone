from .model import MsInfo
from dataclasses import dataclass
from enum import StrEnum

__all__ = ['TemperatureUnit', 'FormatInfo', 'clean_unit', 'parse_format', 'temperature_unit']

class TemperatureUnit(StrEnum):
    CELSIUS = '°C'
    FAHRENHEIT = '°F'

@dataclass(frozen=True, slots=True, kw_only=True)
class FormatInfo:
    unit: str
    precision: int | None
    kind: _ConversionKind

def clean_unit(lox_format: str, temperature_unit: str = ...) -> str: ...
def parse_format(lox_format: str) -> FormatInfo: ...
def temperature_unit(ms_info: MsInfo | None, lox_format: str | None) -> TemperatureUnit: ...
