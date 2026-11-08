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

def clean_unit(lox_format: str, temperature_unit: str = ...) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def parse_format(lox_format: str) -> FormatInfo: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def temperature_unit(ms_info: MsInfo | None, lox_format: str | None) -> TemperatureUnit: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
