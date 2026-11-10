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

from .climate import CustomTemperature
from aioloxone.contract import DaytimerEntry as DaytimerEntry, DaytimerEvent
from aioloxone.protocol.tables import DaytimerTableEntry
from aioloxone.structure.model import Control
from dataclasses import dataclass
from datetime import date, datetime
from enum import IntEnum
from typing import ClassVar, Final

__all__ = ['DaytimerEntry', 'DAYTIMER_MINUTES_PER_DAY', 'DAYTIMER_WEEKDAY_MODE_BASE', 'DayMode', 'daytimer_mode_for_date', 'DaytimerMode', 'parse_daytimer_mode_list', 'entry_covers_minute', 'irc_v2_entry_temperature', 'DaytimerSchedule', 'start_override_command', 'stop_override_command', 'pulse_command', 'default_value_command', 'DaytimerStates', 'DaytimerDetails', 'Daytimer', 'IRCDaytimer', 'IRCV2Daytimer', 'PoolDaytimer', 'TYPES']

DAYTIMER_MINUTES_PER_DAY: Final[int] = 0
DAYTIMER_WEEKDAY_MODE_BASE: Final[int] = 0

class DayMode(IntEnum):
    MONDAY = 3
    TUESDAY = 4
    WEDNESDAY = 5
    THURSDAY = 6
    FRIDAY = 7
    SATURDAY = 8
    SUNDAY = 9

def daytimer_mode_for_date(day: date) -> DayMode: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerMode:
    slot: int
    mode: int
    name: str

def parse_daytimer_mode_list(raw: object) -> tuple[DaytimerMode, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def entry_covers_minute(entry: DaytimerEntry, minute_of_day: int) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def irc_v2_entry_temperature(entry: DaytimerEntry) -> CustomTemperature | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerSchedule:
    default_value: float
    entries: tuple[DaytimerEntry, ...] = ...
    needs_activation: bool = ...
    @classmethod
    def from_table_entry(cls, table_entry: DaytimerTableEntry, *, needs_activation: bool = False) -> DaytimerSchedule: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @classmethod
    def from_event(cls, event: DaytimerEvent, *, needs_activation: bool = False) -> DaytimerSchedule: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def entries_for(self, day: date, *, extra_modes: frozenset[int] = ...) -> tuple[DaytimerEntry, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def active_entry(self, moment: datetime, *, extra_modes: frozenset[int] = ...) -> DaytimerEntry | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def value_at(self, moment: datetime, *, extra_modes: frozenset[int] = ...) -> float: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def is_on_at(self, moment: datetime, *, extra_modes: frozenset[int] = ...) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def start_override_command(value: float, seconds: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def stop_override_command() -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def pulse_command() -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def default_value_command(value: float) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerStates:
    mode_list: str | None = ...
    mode: str | None = ...
    override: str | None = ...
    value: str | None = ...
    entries_and_default_value: str | None = ...
    reset_active: str | None = ...
    needs_activation: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerDetails:
    analog: bool = ...
    format: str | None = ...
    text_on: str | None = ...
    text_off: str | None = ...

class Daytimer(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> DaytimerStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> DaytimerDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def schedule(self, table_entry: DaytimerTableEntry, *, needs_activation: bool = False) -> DaytimerSchedule: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_start_override(self, value: float, seconds: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_stop_override(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_pulse(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_default_value(self, value: float) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class IRCDaytimer(Daytimer):
    loxone_type: ClassVar[str]
    @staticmethod
    def temperature_id_at(entry: DaytimerEntry) -> int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class IRCV2Daytimer(Daytimer):
    loxone_type: ClassVar[str]
    def entry_temperature(self, entry: DaytimerEntry) -> CustomTemperature | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class PoolDaytimer(Daytimer):
    loxone_type: ClassVar[str]
    @staticmethod
    def cycle_id(entry: DaytimerEntry) -> int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

TYPES: tuple[type[Control], ...] = ()
