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
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, Final

__all__ = ['INTERCOM_TYPES', 'INTERCOM_SECURED_DETAILS_ACTION', 'bell_active', 'parse_last_bell_events', 'secured_details_request', 'StreamAddressParts', 'SecuredDetails', 'parse_secured_details', 'IntercomDeviceState', 'IntercomOutput', 'Intercom', 'IntercomV2', 'TYPES']

INTERCOM_TYPES: Final[Incomplete] = None
INTERCOM_SECURED_DETAILS_ACTION: Final[str] = ''

def bell_active(raw: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def parse_last_bell_events(raw: object) -> tuple[str, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def secured_details_request(uuid: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class StreamAddressParts:
    resolved_ip: str = ...
    remote_host: str = ...
    remote_port: int | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class SecuredDetails:
    stream_url: str = ...
    alert_image: str = ...
    sip_host: str = ...
    @property
    def has_video_credentials(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def has_audio_credentials(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def credential(self, channel: str) -> tuple[str, str]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def resolve_stream_url(self, parts: StreamAddressParts) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def parse_secured_details(raw: object) -> SecuredDetails | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class IntercomDeviceState(StrEnum):
    UNKNOWN = 'unknown'
    OK = 'ok'
    REBOOTING = 'rebooting'
    INITIALIZING = 'initializing'

@dataclass(frozen=True, slots=True, kw_only=True)
class IntercomOutput:
    uuid_action: str
    name: str
    active_state_uuid: str | None = ...
    @property
    def pulse_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Intercom(Control):
    loxone_type: ClassVar[str]
    @property
    def outputs(self) -> tuple[IntercomOutput, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def stores_bell_images(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def bell_active(raw: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def last_bell_events(raw: object) -> tuple[str, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def answer_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def secured_details_request(uuid: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def parse_secured_details(raw: object) -> SecuredDetails | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def resolve_stream_url(details: SecuredDetails, parts: StreamAddressParts) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class IntercomV2(Control):
    loxone_type: ClassVar[str]
    @property
    def outputs(self) -> tuple[IntercomOutput, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def answers(self) -> tuple[str, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def address_state_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def bell_active(raw: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def device_state(raw: object) -> IntercomDeviceState | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def muted(raw: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def answer_command(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def mute_command(self, *, muted: bool) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def play_answer_command(self, index: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @staticmethod
    def stream_url_from_address(address: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

TYPES: tuple[type[Control], ...] = ()
