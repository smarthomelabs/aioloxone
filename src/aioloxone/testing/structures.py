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

DEFAULT_ICON_UUID: object = None  # stub placeholder: snapshot references it but binds nothing (WP-H.2)
DEFAULT_LAST_MODIFIED: object = None  # stub placeholder: snapshot references it but binds nothing (WP-H.2)

from typing import Any, Final

__all__ = ['ROOM_UUID', 'CATEGORY_UUID', 'SWITCH_UUID', 'SWITCH_ACTION_UUID', 'SWITCH_STATE_UUID', 'DIMMER_UUID', 'DIMMER_VALUE_UUID', 'INFO_UUID', 'INFO_STATE_UUID', 'TEXT_UUID', 'TEXT_STATE_UUID', 'SECURED_UUID', 'SECURED_ACTION_UUID', 'default_structure', 'default_states']

ROOM_UUID: Final[str] = ''
CATEGORY_UUID: Final[str] = ''
SWITCH_UUID: Final[str] = ''
SWITCH_ACTION_UUID: Final[str] = ''
SWITCH_STATE_UUID: Final[str] = ''
DIMMER_UUID: Final[str] = ''
DIMMER_VALUE_UUID: Final[str] = ''
INFO_UUID: Final[str] = ''
INFO_STATE_UUID: Final[str] = ''
TEXT_UUID: Final[str] = ''
TEXT_STATE_UUID: Final[str] = ''
SECURED_UUID: Final[str] = ''
SECURED_ACTION_UUID: Final[str] = ''

def default_structure(*, last_modified: str = ...) -> dict[str, Any]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def default_states() -> dict[str, float | str]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
