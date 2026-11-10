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

from ._shared import raw_bool as raw_bool, raw_number as raw_number
from aioloxone.structure.model import Control, JsonValue
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, Final

__all__ = ['raw_bool', 'raw_number', 'CoverKind', 'MotionDirection', 'WindowPosition', 'JalousieAutoMode', 'cover_kind', 'jalousie_open_percent', 'lamelle_command', 'jalousie_position_command', 'gate_stop_command', 'gate_position_command', 'window_stop_command', 'window_open_command', 'parse_window_states', 'BIT_CLOSED', 'BIT_TILTED', 'BIT_OPEN', 'BIT_LOCKED', 'BIT_UNLOCKED', 'window_position', 'window_unlocked', 'has_lock_info', 'WindowContact', 'Jalousie', 'jalousie_auto_command', 'jalousie_auto_mode', 'Gate', 'Window', 'WindowMonitor', 'central_members', 'Central', 'CentralJalousie', 'CentralGate', 'CentralWindow', 'TYPES']

class CoverKind(StrEnum):
    BLIND = 'blind'
    SHUTTER = 'shutter'
    CURTAIN = 'curtain'
    AWNING = 'awning'
    GARAGE = 'garage'
    GATE = 'gate'
    DOOR = 'door'

class MotionDirection(StrEnum):
    OPENING = 'opening'
    CLOSING = 'closing'
    STOPPED = 'stopped'

class WindowPosition(StrEnum):
    CLOSED = 'closed'
    TILTED = 'tilted'
    OPEN = 'open'

class JalousieAutoMode(StrEnum):
    OFF = 'off'
    AUTO = 'auto'
    SHADE = 'shade'

def cover_kind(animation: object, *, gate: bool = False) -> CoverKind | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def jalousie_open_percent(position: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def lamelle_command(position: float, jitter: float | None = None) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def jalousie_position_command(percent: object) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def gate_stop_command() -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def gate_position_command(position: object) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def window_stop_command() -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def window_open_command() -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def parse_window_states(raw: object) -> tuple[int | None, ...] | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

BIT_CLOSED: Final[int] = 0
BIT_TILTED: Final[int] = 0
BIT_OPEN: Final[int] = 0
BIT_LOCKED: Final[int] = 0
BIT_UNLOCKED: Final[int] = 0

def window_position(value: object) -> WindowPosition | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def window_unlocked(value: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def has_lock_info(value: object) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class WindowContact:
    uuid: str
    name: str
    room: str
    install_place: str
    index: int

class Jalousie(Control):
    loxone_type: ClassVar[str]
    @property
    def cover_kind(self) -> CoverKind | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def is_automatic(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def position_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def shade_position_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def auto_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def auto_text_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def open_percent(position: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def slat_percent(shade_position: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def motion(up: object, down: object) -> MotionDirection: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def auto_mode(raw: object) -> JalousieAutoMode: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def safety_active(state: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def movement_locked(state: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def device_online(state: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def open_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def close_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def stop_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def shade_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def position_command(self, open_percent: object) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def lamelle_command(self, open_tilt_percent: object) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def jalousie_auto_command(mode: JalousieAutoMode | str) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def jalousie_auto_mode(raw: object) -> JalousieAutoMode: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Gate(Control):
    loxone_type: ClassVar[str]
    @property
    def cover_kind(self) -> CoverKind | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def position_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def open_percent(position: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def motion(active: object) -> MotionDirection: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def prevents_opening(state: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def prevents_closing(state: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def open_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def close_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def stop_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def position_command(self, percent: object) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def partially_open_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def state_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Window(Control):
    loxone_type: ClassVar[str]
    @property
    def position_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def target_position_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def open_percent(position: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def target_percent(target: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def motion(direction: object) -> MotionDirection: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def open_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def close_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def stop_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def position_command(self, percent: object) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def slightly_open_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def jog_open_command(self, *, start: bool) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def jog_close_command(self, *, start: bool) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class WindowMonitor(Control):
    loxone_type: ClassVar[str]
    @property
    def contacts(self) -> tuple[WindowContact, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def parse_states(raw: object) -> tuple[int | None, ...] | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class CentralMember:
    uuid: str
    id: int

def central_members(details: Mapping[str, JsonValue]) -> tuple[CentralMember, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Central(Control):
    @property
    def members(self) -> tuple[CentralMember, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class CentralJalousie(Central):
    loxone_type: ClassVar[str]

class CentralGate(Central):
    loxone_type: ClassVar[str]

class CentralWindow(Central):
    loxone_type: ClassVar[str]

TYPES: tuple[type[Control], ...] = ()
