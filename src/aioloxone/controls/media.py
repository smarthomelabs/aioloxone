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
from aioloxone.structure.model import Control
from dataclasses import dataclass
from enum import IntEnum
from typing import ClassVar, Final

__all__ = ['PLAY', 'PAUSE', 'RESET_BLUETOOTH_PAIRINGS', 'PlayState', 'ZoneAvailability', 'volume_command', 'volume_step_command', 'accepts_absolute_volume', 'tts_command', 'favourite_command', 'bluetooth_command', 'presence_command', 'previous_command', 'next_command', 'AudioZoneV2', 'TYPES']

PLAY: Final[str] = ''
PAUSE: Final[str] = ''
RESET_BLUETOOTH_PAIRINGS: Final[str] = ''

class PlayState(IntEnum):
    UNKNOWN = -1
    STOPPED = 0
    PAUSED = 1
    PLAYING = 2
    @classmethod
    def from_value(cls, value: object) -> PlayState: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class ZoneAvailability:
    client_state: int
    server_state: int
    @property
    def server_online(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def client_online(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def server_rebooting(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def client_rebooting(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def client_updating(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def available(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def volume_command(value: float) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def volume_step_command(*, up: bool, volume_modes: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def accepts_absolute_volume(volume_modes: int) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def tts_command(text: str, volume: float | None = None) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def favourite_command(favourite_id: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def bluetooth_command(*, enabled: bool) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def presence_command(*, enabled: bool) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def previous_command() -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def next_command() -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class AudioZoneV2(Control):
    loxone_type: ClassVar[str]
    @property
    def server_uuid(self) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def player_id(self) -> int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def volume_modes(self) -> int: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def presence_allowed(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def availability(self, client_state: object, server_state: object) -> ZoneAvailability: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def play(self) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def pause(self) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def previous(self) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def next_track(self) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def set_volume(self, value: float) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def step_volume(self, *, up: bool = True) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def speak(self, text: str, volume: float | None = None) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def play_favourite(self, favourite_id: int) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def bluetooth(self, *, enabled: bool) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def presence(self, *, enabled: bool) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def reset_bluetooth_pairings(self) -> Command: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

TYPES: tuple[type[Control], ...] = ()
