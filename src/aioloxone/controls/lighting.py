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

from .inputs import Switch
from aioloxone.structure.model import Control
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import ClassVar, Final

__all__ = ['OFF_MOOD_IDS', 'ALL_ON_MOOD_ID', 'CIRCUIT_LEVEL_STATES', 'DEFAULT_MIN_KELVIN', 'DEFAULT_MAX_KELVIN', 'DEFAULT_TURN_ON_KELVIN', 'lcv2_mood_id', 'lcv2_mood_is_off', 'lcv2_is_on', 'lcv2_plain_turn_on_command', 'Mood', 'parse_mood_list', 'percent_to_position', 'position_to_percent', 'HsvColor', 'TempColor', 'parse_color', 'color_temp_range', 'hsv_command', 'temp_command', 'lcv2_circuit_level', 'plan_turn_on', 'plan_temp_turn_on', 'lightscene_scene_lookup', 'lightscene_active_scene_option', 'lightscene_scene_command', 'lightscene_scene_command_by_name', 'LightControllerV2States', 'LightControllerV2Details', 'DimmerStates', 'DimmerDetails', 'PickerType', 'ColorPickerV2States', 'ColorPickerV2Details', 'LightsceneRGBStates', 'LightsceneRGBDetails', 'CentralControlRef', 'CentralLightControllerDetails', 'CentralLightControllerStates', 'LightControllerV2', 'Dimmer', 'EIBDimmer', 'ColorPickerV2', 'LightControllerSwitch', 'LightsceneRGB', 'CentralLightController', 'TYPES']

OFF_MOOD_IDS: Final[frozenset[str]] = frozenset()
ALL_ON_MOOD_ID: Final[str] = ''
CIRCUIT_LEVEL_STATES: Final[Mapping[str, str]] = None  # stub placeholder: Final has no runtime value
DEFAULT_MIN_KELVIN: Final[int] = 0
DEFAULT_MAX_KELVIN: Final[int] = 0
DEFAULT_TURN_ON_KELVIN: Final[int] = 0

def lcv2_mood_id(value: object) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def lcv2_mood_is_off(mood_id: object) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def lcv2_is_on(active_moods: Iterable[object] | None, master_position: float | None, circuit_levels: Iterable[float | None]) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def lcv2_plain_turn_on_command(mood_list: Iterable[Mood | Mapping[str, object]] | None) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class Mood:
    id: str
    name: str
    raw: Mapping[str, object] = field(default=MappingProxyType({}), compare=False, repr=False)

def parse_mood_list(raw: object) -> tuple[Mood, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def percent_to_position(percent: float, min_value: float, max_value: float) -> float: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def position_to_percent(position: float, min_value: float, max_value: float) -> float: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class HsvColor:
    hue: float
    saturation: float
    value: float

@dataclass(frozen=True, slots=True, kw_only=True)
class TempColor:
    brightness: float
    kelvin: int

def parse_color(raw: object) -> HsvColor | TempColor | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def color_temp_range(details: Mapping[str, object]) -> tuple[int, int]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def hsv_command(hue: float, saturation: float, value: float) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def temp_command(brightness: float, kelvin: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def lcv2_circuit_level(circuit_type: str, raw: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def plan_turn_on(*, current: HsvColor | TempColor | None = None, brightness_pct: float | None = None, request_hsv: HsvColor | None = None, request_kelvin: int | None = None, request_brightness_pct: float | None = None) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def plan_temp_turn_on(*, current: TempColor | None = None, brightness_pct: float | None = None, request_kelvin: int | None = None, request_brightness_pct: float | None = None, kelvin_range: tuple[int, int] = ...) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def lightscene_scene_lookup(details: Mapping[str, object]) -> tuple[tuple[str, ...], tuple[str, ...]]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def lightscene_active_scene_option(value: object, options: tuple[str, ...], raw_labels: tuple[str, ...]) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def lightscene_scene_command(scene_number: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def lightscene_scene_command_by_name(name: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class LightControllerV2States:
    active_moods: str | None = ...
    mood_list: str | None = ...
    favorite_moods: str | None = ...
    additional_moods: str | None = ...
    circuit_names: str | None = ...
    daylight_config: str | None = ...
    presence: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class LightControllerV2Details:
    master_value: str | None = ...
    master_color: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class DimmerStates:
    position: str | None = ...
    min: str | None = ...
    max: str | None = ...
    step: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class DimmerDetails: ...

class PickerType(StrEnum):
    RGB = 'Rgb'
    LUMITECH = 'Lumitech'
    TUNABLE_WHITE = 'TunableWhite'
    @classmethod
    def from_value(cls, value: object) -> PickerType | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class ColorPickerV2States:
    color: str | None = ...
    sequence: str | None = ...
    sequence_color_idx: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class ColorPickerV2Details:
    picker_type: PickerType | None = ...
    tw_min: int | None = ...
    tw_max: int | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class LightsceneRGBStates:
    active_scene: str | None = ...
    color: str | None = ...
    red: str | None = ...
    green: str | None = ...
    blue: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class LightsceneRGBDetails:
    scene_list: Mapping[str, object] | tuple[object, ...] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class CentralControlRef:
    uuid: str
    id: int

@dataclass(frozen=True, slots=True, kw_only=True)
class CentralLightControllerDetails:
    controls: tuple[CentralControlRef, ...] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class CentralLightControllerStates: ...

class LightControllerV2(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> LightControllerV2States: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> LightControllerV2Details: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def master_control(self) -> Control | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def master_color_control(self) -> Control | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def circuit_controls(self) -> tuple[Control, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> object | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_turn_on(self, mood_list: Iterable[Mood | Mapping[str, object]] | None = None) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_turn_off(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_change_mood(self, mood_id: int | str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_plus(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_minus(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_learn(self, mood_id: int | str, name: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_presence(self, *, enabled: bool) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Dimmer(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> DimmerStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> DimmerDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_on(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_off(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_set_position(self, position: float) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class EIBDimmer(Dimmer):
    loxone_type: ClassVar[str]

class ColorPickerV2(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> ColorPickerV2States: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> ColorPickerV2Details: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def color_temp_range(self) -> tuple[int, int]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> HsvColor | TempColor | int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_hsv(self, hue: float, saturation: float, value: float) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_temp(self, brightness: float, kelvin: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_set_brightness(self, value: float) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_turn_off(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class LightControllerSwitch(Switch):
    loxone_type: ClassVar[str]

class LightsceneRGB(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> LightsceneRGBStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> LightsceneRGBDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def scene_options(self) -> tuple[tuple[str, ...], tuple[str, ...]]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> HsvColor | TempColor | int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_on(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_off(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_scene(self, scene_number: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_learn(self, scene_number: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class CentralLightController(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> CentralLightControllerStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> CentralLightControllerDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

TYPES: tuple[type[Control], ...] = ()
