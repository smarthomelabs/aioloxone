from typing import Any, Final

__all__ = ['ROOM_UUID', 'CATEGORY_UUID', 'SWITCH_UUID', 'SWITCH_ACTION_UUID', 'SWITCH_STATE_UUID', 'DIMMER_UUID', 'DIMMER_VALUE_UUID', 'INFO_UUID', 'INFO_STATE_UUID', 'TEXT_UUID', 'TEXT_STATE_UUID', 'SECURED_UUID', 'SECURED_ACTION_UUID', 'default_structure', 'default_states']

ROOM_UUID: Final[str]
CATEGORY_UUID: Final[str]
SWITCH_UUID: Final[str]
SWITCH_ACTION_UUID: Final[str]
SWITCH_STATE_UUID: Final[str]
DIMMER_UUID: Final[str]
DIMMER_VALUE_UUID: Final[str]
INFO_UUID: Final[str]
INFO_STATE_UUID: Final[str]
TEXT_UUID: Final[str]
TEXT_STATE_UUID: Final[str]
SECURED_UUID: Final[str]
SECURED_ACTION_UUID: Final[str]

def default_structure(*, last_modified: str = ...) -> dict[str, Any]: ...
def default_states() -> dict[str, float | str]: ...
