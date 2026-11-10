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

import datetime as dt
from .shading import CentralMember
from aioloxone.structure.model import Control
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar

__all__ = ['AlarmArmMode', 'AlarmMode', 'AlarmAction', 'alarm_arm_command', 'alarm_disarm_command', 'alarm_ack_command', 'alarm_command', 'alarm_mode_from_states', 'alarm_delay', 'requires_code', 'SmokeCause', 'smoke_causes', 'Alarm', 'SmokeAlarm', 'PresenceDetector', 'NfcHistoryType', 'unix_timestamp', 'nfc_timestamp', 'NfcAccessEvent', 'nfc_access_events', 'NfcCodeTouch', 'tracker_entries', 'Tracker', 'CentralAlarm', 'CREDENTIAL_STATES', 'TYPES']

class AlarmArmMode(StrEnum):
    HOME = 'home'
    AWAY = 'away'

class AlarmMode(StrEnum):
    DISARMED = 'disarmed'
    ARMED_HOME = 'armed_home'
    ARMED_AWAY = 'armed_away'

class AlarmAction(StrEnum):
    ARM = 'arm'
    DISARM = 'disarm'
    ACKNOWLEDGE = 'acknowledge'
    MOTION_ON = 'motion_on'
    MOTION_OFF = 'motion_off'

def alarm_arm_command(mode: AlarmArmMode | str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def alarm_disarm_command() -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def alarm_ack_command() -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def alarm_command(action: AlarmAction | str, mode: AlarmArmMode | str | None = None) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def alarm_mode_from_states(armed: object, disabled_move: object) -> AlarmMode | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def alarm_delay(armed_at: object, next_level_at: object) -> dt.timedelta | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def requires_code(*, is_secured: bool) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class SmokeCause(StrEnum):
    SMOKE = 'smoke'
    WATER = 'water'
    TEMPERATURE = 'temperature'
    ARC_FAULT = 'arc_fault'

def smoke_causes(bits: object) -> frozenset[SmokeCause]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Alarm(Control):
    loxone_type: ClassVar[str]
    @property
    def armed_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def disabled_move_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def arm(self, mode: AlarmArmMode | str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def disarm(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def acknowledge(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def motion_command(self, *, enabled: bool) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def mode_from_states(armed: object, disabled_move: object) -> AlarmMode | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def delay(armed_at: object, next_level_at: object) -> dt.timedelta | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def requires_code(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class SmokeAlarm(Control):
    loxone_type: ClassVar[str]
    @property
    def has_acoustic_alarm(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def causes(alarm_cause: object) -> frozenset[SmokeCause]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def mute_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def confirm_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def service_mode_command(self, seconds: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def drill_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class PresenceDetector(Control):
    loxone_type: ClassVar[str]
    @property
    def active_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def overrun_time_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def overrun_time_command(self, seconds: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def presence_command(self, seconds: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def deactivate_command(self, seconds: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class NfcHistoryType(StrEnum):
    CODE = 'code'
    CODE_NAMED = 'code_named'
    CODE_AMBIGUOUS = 'code_ambiguous'
    NFC = 'nfc'
    NFC_NAMED = 'nfc_named'
    NFC_AMBIGUOUS = 'nfc_ambiguous'
    APP = 'app'
    DENIED_CODE = 'denied_code'
    DENIED_NFC = 'denied_nfc'
    DENIED_APP = 'denied_app'
    ALLOWED_EXTERNAL = 'allowed_external'
    DENIED_EXTERNAL = 'denied_external'
    CODE_DISABLED = 'code_disabled'
    NFC_DISABLED = 'nfc_disabled'

def unix_timestamp(value: object, *, unit: str = 's') -> dt.datetime | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def nfc_timestamp(ms: object) -> dt.datetime | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class NfcAccessEvent:
    user: str | None
    output: int
    type: NfcHistoryType | None
    ts: dt.datetime | None
    @property
    def allowed(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def nfc_access_events(history_json: object) -> tuple[NfcAccessEvent, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class NfcCodeTouch(Control):
    loxone_type: ClassVar[str]
    @property
    def auth_trigger_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def last_user_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def timestamp(value: object) -> dt.datetime | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def access_events(history_json: object) -> tuple[NfcAccessEvent, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def output_command(self, output: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def history_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def codes_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def start_learn_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def stop_learn_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def tracker_entries(raw: object) -> tuple[str, ...] | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Tracker(Control):
    loxone_type: ClassVar[str]
    @property
    def entries_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def entries(raw: object) -> tuple[str, ...] | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class CentralAlarm(Control):
    loxone_type: ClassVar[str]
    @property
    def members(self) -> tuple[CentralMember, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

CREDENTIAL_STATES: Mapping[str, frozenset[str]] = None  # stub placeholder: Mapping has no runtime value
TYPES: tuple[type[Control], ...] = ()
