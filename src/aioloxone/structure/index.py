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

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

__all__ = ['REDACTION', 'CREDENTIAL_STATE_RULES', 'structure_ids', 'leading_loxone_id', 'StructureIndex', 'build_index']

REDACTION: Final[str] = ''
CREDENTIAL_STATE_RULES: Mapping[str, frozenset[str]] = None  # stub placeholder: Mapping has no runtime value

def structure_ids(lox_config: Mapping[str, Any] | None) -> frozenset[str]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def leading_loxone_id(value: str) -> str | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class StructureIndex:
    all_uuids: frozenset[str] = ...
    credential_state_uuids: frozenset[str] = ...
    state_owners: Mapping[str, tuple[Control, str]] = field(default_factory=dict)
    def state_owner(self, state_uuid: str) -> tuple[Control, str] | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def redact_value(self, state_uuid: str, value: object) -> object: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def build_index(raw: Mapping[str, Any], controls: Iterable[Control]) -> StructureIndex: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

if TYPE_CHECKING:  # annotation-only imports (stub cycle break, WP-H.2 round 2):
    from .model import Control
