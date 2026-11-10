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
from aioloxone.structure.model import Control, JsonValue, MessageCenterEntry, Structure
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, time as time_of_day
from enum import IntEnum
from typing import Final

__all__ = ['MESSAGE_CENTER_GET_ENTRIES_COMMAND', 'coerce_severity', 'Severity', 'message_center_entry_timestamp', 'MessageEntry', 'parse_message_entries', 'MessageCenterSummary', 'message_center_summary', 'message_center_issue_id', 'MessageCenter', 'NotificationLevel', 'Notification', 'parse_notification', 'sun_times', 'MAX_SYS_INFO_BYTES', 'SysInfoNode', 'SysInfo', 'parse_sys_info', 'CfgApi', 'parse_cfg_api', 'TYPES']

MESSAGE_CENTER_GET_ENTRIES_COMMAND: Final[str] = ''

def coerce_severity(value: object) -> int: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Severity(IntEnum):
    INFO = 0
    WARNING = 1
    ERROR = 2
    CRITICAL = 3
    @classmethod
    def from_entry_value(cls, value: object) -> Severity: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def message_center_entry_timestamp(timestamps: object) -> datetime | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class MessageEntry:
    entry_uuid: str
    severity: int = ...
    title: str = ...
    description: str = ...
    affected_name: str = ...
    affected_uuids: tuple[str, ...] = ...
    timestamps: tuple[int, ...] = ...
    is_historic: bool = ...
    help_link: str | None = ...
    @property
    def severity_class(self) -> Severity: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def occurred_at(self) -> datetime | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def parse_message_entries(payload: JsonValue | str) -> tuple[MessageEntry, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class MessageCenterSummary:
    counts: Mapping[Severity, int]
    max_severity: Severity
    @property
    def total(self) -> int: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def message_center_summary(entries: Iterable[MessageEntry]) -> MessageCenterSummary: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def message_center_issue_id(entry_uuid: str, *, namespace: str = '') -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class MessageCenter:
    uuid: str
    name: str = ...
    uuid_action: str = ...
    changed_state_uuid: str | None = ...
    @classmethod
    def from_section_entry(cls, entry: MessageCenterEntry) -> MessageCenter: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @classmethod
    def all_from_structure(cls, structure: Structure) -> tuple[MessageCenter, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def get_entries_command(self) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class NotificationLevel(IntEnum):
    INFO = 1
    ERROR = 2
    SYSTEM_ERROR = 3

@dataclass(frozen=True, slots=True, kw_only=True)
class Notification:
    uid: str
    timestamp: datetime | None = ...
    title: str = ...
    message: str = ...
    level: NotificationLevel | None = ...
    uuid: str | None = ...
    type: int = ...

def parse_notification(payload: JsonValue | str) -> Notification | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def sun_times(sunrise_raw: float | None, sunset_raw: float | None) -> tuple[time_of_day | None, time_of_day | None]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

MAX_SYS_INFO_BYTES: Final[Incomplete] = None

@dataclass(frozen=True, slots=True, kw_only=True)
class SysInfoNode:
    tag: str
    attributes: Mapping[str, str]
    text: str
    def counter(self, attribute: str) -> int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class SysInfo:
    version: str | None = ...
    content_version: str | None = ...
    boot: str | None = ...
    load: str | None = ...
    ip: str | None = ...
    name: str | None = ...
    attributes: Mapping[str, str]
    children: Mapping[str, tuple[SysInfoNode, ...]]
    @property
    def known_children(self) -> Mapping[str, tuple[SysInfoNode, ...]]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def unknown_children(self) -> Mapping[str, tuple[SysInfoNode, ...]]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def counters(self, tag: str) -> Mapping[str, str]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def parse_sys_info(payload: bytes | str) -> SysInfo: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class CfgApi:
    snr: str | None = ...
    version: str | None = ...
    has_event_slots: bool = ...
    is_in_trust: bool = ...
    local: bool = ...

def parse_cfg_api(payload: str | Mapping[str, object]) -> CfgApi: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

TYPES: tuple[type[Control], ...] = ()
