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

from typing import TYPE_CHECKING

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

__all__ = ['Restrictions', 'LockSource', 'LockState', 'UNLOCKED', 'parse_lock', 'is_writable']

@dataclass(frozen=True, slots=True, kw_only=True)
class Restrictions:
    bits: int = ...
    @property
    def referenced_only_internal(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def read_only_internal(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def referenced_only_external(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def read_only_external(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def referenced_only(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def read_only(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def external(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class LockSource(StrEnum):
    NONE = 'none'
    VISU = 'visualisation'
    LOGIC = 'logic'

@dataclass(frozen=True, slots=True, kw_only=True)
class LockState:
    locked: LockSource = ...
    reason: str = ...
    @property
    def is_locked(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

UNLOCKED: Final[LockState] = None  # stub placeholder: Final has no runtime value

def parse_lock(value: object) -> LockState: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def is_writable(control: Control, lock_state: LockState, *, external: bool | None = None) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

if TYPE_CHECKING:  # annotation-only imports (stub cycle break, WP-H.2 round 2):
    from .model import Control
