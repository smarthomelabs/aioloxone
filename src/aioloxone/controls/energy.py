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

from aioloxone.contract import Command
from aioloxone.structure.model import Control, JsonValue
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum, StrEnum
from typing import ClassVar

__all__ = ['EnergyRole', 'MeterType', 'MeterRegister', 'meter_format', 'meter_registers', 'storage_percent', 'Meter', 'ManagedLoad', 'parse_energy_manager_loads', 'EnergyManager', 'ManagedLoad2', 'parse_energy_manager2_loads', 'EnergyManager2', 'PowerUnitFlag', 'device_info_flags', 'fuse_outputs', 'supply_time_remaining', 'PowerUnit', 'WallboxSession', 'parse_wallbox_session', 'Wallbox2', 'Wallbox', 'EnergyFlowNodeType', 'EnergyFlowNode', 'parse_energy_flow_nodes', 'node_value_command', 'totals_command', 'EnergyFlowMonitor', 'SpotForecast', 'parse_spot_forecasts', 'SpotPriceOptimizer', 'PvForecastHour', 'parse_pv_forecasts', 'PVProductionForecast', 'WallboxManagerNode', 'parse_wallbox_manager_nodes', 'WallboxManager', 'LoadManager', 'load_manager_mask', 'TYPES']

class EnergyRole(StrEnum):
    POWER = 'power'
    ENERGY_TOTAL = 'energy_total'
    ENERGY_EXPORT = 'energy_export'
    STORAGE_PERCENT = 'storage_percent'

class MeterType(StrEnum):
    UNIDIRECTIONAL = 'unidirectional'
    BIDIRECTIONAL = 'bidirectional'
    STORAGE = 'storage'
    LEGACY = 'legacy'
    @classmethod
    def from_details(cls, details: Mapping[str, JsonValue]) -> MeterType: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class MeterRegister:
    state: str
    state_uuid: str
    role: EnergyRole
    format: str
    unit: str

def meter_format(details: Mapping[str, JsonValue], state: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def meter_registers(meter: Control) -> tuple[MeterRegister, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def storage_percent(storage: float | None, storage_max: float | None) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Meter(Control):
    loxone_type: ClassVar[str]
    @property
    def meter_type(self) -> MeterType: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def registers(self) -> tuple[MeterRegister, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def storage_max(self) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def storage_level_percent(self, storage: float | None) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class ManagedLoad:
    id: int
    name: str = ...
    min_on_time_seconds: int = ...
    is_active: bool = ...
    is_preparing: bool = ...
    active_until: datetime | None = ...
    is_waiting_for_activation: bool = ...
    is_permanent_on: bool = ...

def parse_energy_manager_loads(payload: JsonValue | str) -> tuple[ManagedLoad, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class EnergyManager(Control):
    loxone_type: ClassVar[str]
    @property
    def load_definitions(self) -> tuple[tuple[int, str, int], ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def load_status(self, payload: JsonValue | str) -> tuple[ManagedLoad, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class ManagedLoad2:
    uuid: str
    id: int = ...
    prio: int = ...
    name: str = ...
    icon: str = ...
    power: float | None = ...
    provided_power: float | None = ...
    has_actual: bool | None = ...
    active: bool = ...
    activated_manually: bool = ...
    deactivated_manually: bool = ...
    minimum_active_until: datetime | None = ...
    active_due_to_daily_runtime: bool = ...

def parse_energy_manager2_loads(payload: JsonValue | str) -> tuple[ManagedLoad2, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class EnergyManager2(Control):
    loxone_type: ClassVar[str]
    @property
    def min_soc_locked(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def max_spwr_locked(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def has_storage_soc(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def has_storage_power(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def load_status(self, payload: JsonValue | str) -> tuple[ManagedLoad2, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class PowerUnitFlag(IntEnum):
    BACKUP_MODE_ACTIVE = 1
    OVERCURRENT = 2
    BATTERY_MISSING = 3
    BATTERY_EMPTY = 4
    BATTERY_TEST_ACTIVE = 5
    BATTERY_TEST_FINISHED = 6
    BATTERY_NEEDS_SERVICE = 7
    BATTERY_DEFECTIVE = 8
    BATTERY_TEST_OK = 9
    OVERHEATING = 10

def device_info_flags(device_info: int) -> frozenset[PowerUnitFlag]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def fuse_outputs(fuse: int) -> frozenset[int]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def supply_time_remaining(supply_time: int | None) -> datetime | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class PowerUnit(Control):
    loxone_type: ClassVar[str]
    @property
    def outputs(self) -> tuple[str, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def supply_mode(self) -> int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def meter_refs(self) -> Mapping[str, JsonValue]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def fuses(self, fuse: int) -> frozenset[int]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def flags(self, device_info: int) -> frozenset[PowerUnitFlag]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class WallboxSession:
    connect: datetime | None = ...
    disconnect: datetime | None = ...
    start: datetime | None = ...
    energy: float | None = ...
    power: float | None = ...
    user: str | None = ...
    price: float | None = ...
    ext_authority: str | None = ...

def parse_wallbox_session(payload: JsonValue | str) -> WallboxSession | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Wallbox2(Control):
    loxone_type: ClassVar[str]
    @property
    def min_power(self) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def max_power(self) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def charge_modes(self) -> tuple[Mapping[str, JsonValue], ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def manager_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def registers(self) -> tuple[MeterRegister, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def session(self, payload: JsonValue | str) -> WallboxSession | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Wallbox(Wallbox2):
    loxone_type: ClassVar[str]

class EnergyFlowNodeType(StrEnum):
    GRID = 'Grid'
    STORAGE = 'Storage'
    PRODUCTION = 'Production'
    LOAD = 'Load'
    WALLBOX = 'Wallbox'
    GROUP = 'Group'

@dataclass(frozen=True, slots=True, kw_only=True)
class EnergyFlowNode:
    uuid: str
    node_type: EnergyFlowNodeType | None
    title: str = ...
    icon: str = ...
    ctrl_uuid: str | None = ...
    actual_efm_state: str | None = ...
    children: tuple[EnergyFlowNode, ...] = ...

def parse_energy_flow_nodes(nodes: JsonValue) -> tuple[EnergyFlowNode, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def node_value_command(view: str, node_uuids: Sequence[str]) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def totals_command(view: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class EnergyFlowMonitor(Control):
    loxone_type: ClassVar[str]
    @property
    def nodes(self) -> tuple[EnergyFlowNode, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def node(self, uuid: str) -> EnergyFlowNode | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def node_value(self, view: str, node_uuids: Sequence[str]) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class SpotForecast:
    id: str
    value: float
    start: datetime
    end: datetime
    planned: bool | None = ...

def parse_spot_forecasts(payload: JsonValue | str) -> tuple[SpotForecast, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class SpotPriceOptimizer(Control):
    loxone_type: ClassVar[str]
    @property
    def price_format(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def price_unit(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def forecasts(payload: JsonValue | str) -> tuple[SpotForecast, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class PvForecastHour:
    time: datetime
    energy_kwh: float

def parse_pv_forecasts(payload: JsonValue | str) -> Mapping[str, tuple[PvForecastHour, ...]]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class PVProductionForecast(Control):
    loxone_type: ClassVar[str]
    @staticmethod
    def forecasts(payload: JsonValue | str) -> Mapping[str, tuple[PvForecastHour, ...]]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class WallboxManagerNode:
    uuid: str
    node_type: str = ...
    title: str = ...
    icon: str = ...
    fuse_power: float | None = ...
    actual_state: str | None = ...
    limited_by_state: str | None = ...
    ctrl_uuid: str | None = ...
    children: tuple[WallboxManagerNode, ...] = ...

def parse_wallbox_manager_nodes(nodes: JsonValue) -> tuple[WallboxManagerNode, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class WallboxManager(Control):
    loxone_type: ClassVar[str]
    @property
    def nodes(self) -> tuple[WallboxManagerNode, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class LoadManager(Control):
    loxone_type: ClassVar[str]
    @property
    def mode(self) -> int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def load_definitions(self) -> tuple[tuple[int, str, float | None, bool], ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def locked_loads(locked_mask: int) -> frozenset[int]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def status_loads(status_mask: int) -> frozenset[int]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def load_manager_mask(mask: int) -> frozenset[int]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

TYPES: tuple[type[Control], ...] = ()
