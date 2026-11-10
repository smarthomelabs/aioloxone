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

from aioloxone.structure.model import Control
from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import ClassVar, Final

__all__ = ['LOXONE_ERROR_VALUE', 'MAX_TEXT_STATE_LENGTH', 'digital_value_is_on', 'DigitalKind', 'infer_digital_kind', 'analog_value', 'text_state_icon_and_color', 'text_input_command', 'RadioOption', 'radio_options', 'UpDownDirection', 'updown_pulse_command', 'updown_hold_command', 'timed_switch_is_on', 'SwitchStates', 'SwitchDetails', 'TimedSwitchStates', 'TimedSwitchDetails', 'PushbuttonStates', 'PushbuttonKind', 'PushbuttonDetails', 'UpDownDigitalStates', 'UpDownAnalogStates', 'UpDownAnalogDetails', 'SliderStates', 'SliderDetails', 'ValueSelectorStates', 'ValueSelectorDetails', 'RadioStates', 'RadioDetails', 'TextInputStates', 'TextInputDetails', 'InfoOnlyAnalogStates', 'InfoOnlyAnalogDetails', 'InfoOnlyDigitalStates', 'InfoOnlyDigitalDetails', 'InfoOnlyTextStates', 'InfoOnlyTextDetails', 'TextStateStates', 'TextStateDetails', 'Switch', 'TimedSwitch', 'Pushbutton', 'UpDownDigital', 'UpDownAnalog', 'Slider', 'ValueSelector', 'Radio', 'TextInput', 'InfoOnlyAnalog', 'InfoOnlyDigital', 'InfoOnlyText', 'TextState', 'TYPES']

LOXONE_ERROR_VALUE: Final[float] = 0.0
MAX_TEXT_STATE_LENGTH: Final[int] = 0

def digital_value_is_on(value: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class DigitalKind(StrEnum):
    OPENING = 'opening'
    DOOR = 'door'
    WINDOW = 'window'
    MOTION = 'motion'
    MOVING = 'moving'
    SMOKE = 'smoke'
    GAS = 'gas'
    MOISTURE = 'moisture'
    VIBRATION = 'vibration'
    POWER = 'power'

def infer_digital_kind(details: Mapping[str, object] | None, category: str | None) -> DigitalKind | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def analog_value(value: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def text_state_icon_and_color(raw: object) -> Mapping[str, str]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def text_input_command(value: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class RadioOption:
    number: int
    label: str

def radio_options(details: Mapping[str, object]) -> tuple[RadioOption, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class UpDownDirection(StrEnum):
    UP = 'up'
    DOWN = 'down'

def updown_pulse_command(direction: UpDownDirection) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def updown_hold_command(direction: UpDownDirection, *, active: bool = True) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def timed_switch_is_on(deactivation_delay: float | None) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchStates:
    active: str | None = ...
    locked_on: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchDetails: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class TimedSwitchStates:
    deactivation_delay: str | None = ...
    deactivation_delay_total: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class TimedSwitchDetails:
    is_stairway_ls: bool | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class PushbuttonStates:
    active: str | None = ...

class PushbuttonKind(IntEnum):
    SCENE = 511
    VIRTUAL_INPUT = 71
    PUSH_BUTTON = -1

@dataclass(frozen=True, slots=True, kw_only=True)
class PushbuttonDetails:
    kind: PushbuttonKind = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownDigitalStates: ...
@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownDigitalDetails: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownAnalogStates:
    value: str | None = ...
    error: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownAnalogDetails:
    format: str | None = ...
    min: float | None = ...
    max: float | None = ...
    step: float | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class SliderStates:
    value: str | None = ...
    error: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class SliderDetails:
    format: str | None = ...
    min: float | None = ...
    max: float | None = ...
    step: float | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class ValueSelectorStates:
    min: str | None = ...
    max: str | None = ...
    step: str | None = ...
    value: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class ValueSelectorDetails:
    increase_only: bool = ...
    format: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class RadioStates:
    active_output: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class RadioDetails:
    all_off: str | None = ...
    outputs: Mapping[int, str] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class TextInputStates:
    text: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class TextInputDetails:
    max_length: int | None = ...
    retain: bool | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyAnalogStates:
    value: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyAnalogDetails:
    format: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyDigitalStates:
    active: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyDigitalDetails:
    on_text: str | None = ...
    off_text: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyTextStates:
    text: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyTextDetails:
    format: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class TextStateStates:
    text_and_icon: str | None = ...
    icon_and_color: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class TextStateDetails: ...

class Switch(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> SwitchStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> SwitchDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_on(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_off(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class TimedSwitch(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> TimedSwitchStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> TimedSwitchDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def is_stairway_light(self) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_on(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_off(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_pulse(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Pushbutton(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> PushbuttonStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> PushbuttonDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def kind(self) -> PushbuttonKind: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def is_scene(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_pulse(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_on(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_off(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class UpDownDigital(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> UpDownDigitalStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> UpDownDigitalDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> object: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_pulse(self, direction: UpDownDirection) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_hold(self, direction: UpDownDirection, *, active: bool = True) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class UpDownAnalog(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> UpDownAnalogStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> UpDownAnalogDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> float | bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_set_value(self, value: float) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Slider(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> SliderStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> SliderDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> float | bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_set_value(self, value: float) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class ValueSelector(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> ValueSelectorStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> ValueSelectorDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_set_value(self, value: float) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Radio(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> RadioStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> RadioDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def options(self) -> tuple[RadioOption, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_select(self, output_id: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_reset(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_next(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_prev(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class TextInput(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> TextInputStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> TextInputDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def command_set_text(self, text: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class InfoOnlyAnalog(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> InfoOnlyAnalogStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> InfoOnlyAnalogDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> object: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class InfoOnlyDigital(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> InfoOnlyDigitalStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> InfoOnlyDigitalDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def infer_kind(self, category: str | None = None) -> DigitalKind | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class InfoOnlyText(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> InfoOnlyTextStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> InfoOnlyTextDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class TextState(Control):
    loxone_type: ClassVar[str]
    @property
    def typed_states(self) -> TextStateStates: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def typed_details(self) -> TextStateDetails: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def decode(self, state_name: str, raw: object) -> str | Mapping[str, str] | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

TYPES: tuple[type[Control], ...] = ()
