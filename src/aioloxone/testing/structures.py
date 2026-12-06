"""The synthetic default device the fake Miniserver serves (``docs/spec/testing.md`` §1.2, §1.3).

Every name, serial and uuid here is invented: nothing in the kit has ever seen
a real project (``AGENTS.md`` rule 2). The uuid constants exist **once**, in
this module, and every fixture, test and doc cites them (§10 "Single
sources"), so a test never has to invent an id and never reaches for a real
device's.

The ids use the device's own printable shape — 8-4-4-16, lower-case hex, the
last group without a dash — and none holds a run of four zeros, so a short
synthetic code such as the default visualisation code ``0000`` can never be
found inside an id in a log line (``docs/spec/protocol.md`` §4.2) — because the fake
puts them on the wire through :func:`aioloxone.protocol.encoding.uuid_to_bytes_le`
and a consumer reads them back through the protocol layer's decoder.

The house is deliberately small: one room, one category and five controls,
each picked to exercise one side of the kit —

* a ``Switch`` whose command address (``uuidAction``) differs from its file
  key, so a test can tell the two apart;
* a ``Dimmer`` with a numeric ``position`` state (value table);
* an ``InfoOnlyAnalog`` with a numeric ``value`` state (value table);
* a ``TextState`` whose ``textAndIcon`` state rides the **text** table
  (protocol §5.2: icon uuid + text);
* a ``Pushbutton`` marked ``isSecured`` — the control the secured-command
  rows of §2 and the client-side refusal of transport §5.1 are about.

The top level carries what ``docs/spec/structure.md`` §3 lists for a minimal
synthetic house that the kit needs: ``lastModified``, ``msInfo`` (with
``tempUnit`` and ``miniserverType``), ``globalStates`` (``sunrise`` and
``sunset``), ``rooms``, ``cats`` and ``controls``.
"""

from __future__ import annotations

import copy
from typing import Any, Final

__all__ = [
    "CATEGORY_UUID",
    "DEFAULT_ICON_UUID",
    "DEFAULT_LAST_MODIFIED",
    "DIMMER_UUID",
    "DIMMER_VALUE_UUID",
    "INFO_STATE_UUID",
    "INFO_UUID",
    "ROOM_UUID",
    "SECURED_ACTION_UUID",
    "SECURED_UUID",
    "SWITCH_ACTION_UUID",
    "SWITCH_STATE_UUID",
    "SWITCH_UUID",
    "TEXT_STATE_UUID",
    "TEXT_UUID",
    "default_states",
    "default_structure",
]

ROOM_UUID: Final[str] = "0f1e5a17-1001-4a01-a1b2c3d4e5f61001"
CATEGORY_UUID: Final[str] = "0f1e5a17-1002-4a01-a1b2c3d4e5f61002"
SWITCH_UUID: Final[str] = "0f1e5a17-2001-4a01-a1b2c3d4e5f62001"
SWITCH_ACTION_UUID: Final[str] = "0f1e5a17-2002-4a01-a1b2c3d4e5f62002"
SWITCH_STATE_UUID: Final[str] = "0f1e5a17-2003-4a01-a1b2c3d4e5f62003"
DIMMER_UUID: Final[str] = "0f1e5a17-3001-4a01-a1b2c3d4e5f63001"
DIMMER_VALUE_UUID: Final[str] = "0f1e5a17-3002-4a01-a1b2c3d4e5f63002"
INFO_UUID: Final[str] = "0f1e5a17-4001-4a01-a1b2c3d4e5f64001"
INFO_STATE_UUID: Final[str] = "0f1e5a17-4002-4a01-a1b2c3d4e5f64002"
TEXT_UUID: Final[str] = "0f1e5a17-5001-4a01-a1b2c3d4e5f65001"
TEXT_STATE_UUID: Final[str] = "0f1e5a17-5002-4a01-a1b2c3d4e5f65002"
SECURED_UUID: Final[str] = "0f1e5a17-6001-4a01-a1b2c3d4e5f66001"
SECURED_ACTION_UUID: Final[str] = "0f1e5a17-6002-4a01-a1b2c3d4e5f66002"

#: The icon a text-table entry carries when a test names none (§1.3, §5.2):
#: protocol §5.1 makes a text entry "icon uuid + text", so the kit needs one.
DEFAULT_ICON_UUID: Final[str] = "0f1e5a17-7001-4a01-a1b2c3d4e5f67001"

#: The ``lastModified`` marker of the default structure, and the version token
#: ``jdev/sps/LoxAPPversion3`` answers until a test moves it (§2, transport §3.4).
DEFAULT_LAST_MODIFIED: Final[str] = "2026-01-01 00:00:00"

#: The secured control's own state. Private because no test needs to name it:
#: a plain ``io`` write to a secured control changes nothing (§2), and a secured
#: write moves a state only through an echo rule the test writes itself.
_SECURED_STATE_UUID: Final[str] = "0f1e5a17-6003-4a01-a1b2c3d4e5f66003"

#: The ``globalStates`` ids of the minimal house: ids only, nothing pushes them.
_SUNRISE_UUID: Final[str] = "0f1e5a17-8001-4a01-a1b2c3d4e5f68001"
_SUNSET_UUID: Final[str] = "0f1e5a17-8002-4a01-a1b2c3d4e5f68002"

_DEFAULT_TEXT: Final[str] = "test text"


def _control(
    name: str,
    control_type: str,
    uuid_action: str,
    states: dict[str, str],
    *,
    secured: bool = False,
) -> dict[str, Any]:
    """Return one ``controls`` entry carrying the entry's mandatory fields.

    ``name``, ``type``, ``uuidAction``, ``defaultRating`` and ``isSecured`` are
    mandatory; ``room``, ``cat`` and ``states`` are optional, and every default
    control carries them (``docs/spec/structure.md`` §3).
    """
    return {
        "name": name,
        "type": control_type,
        "uuidAction": uuid_action,
        "room": ROOM_UUID,
        "cat": CATEGORY_UUID,
        "defaultRating": 0,
        "isSecured": secured,
        "states": dict(states),
    }


_TEMPLATE: Final[dict[str, Any]] = {
    "msInfo": {
        "serialNr": "000000000000",
        "msName": "Synthetic Miniserver",
        "projectName": "Synthetic House",
        "miniserverType": 0,
        "tempUnit": 0,
    },
    "globalStates": {"sunrise": _SUNRISE_UUID, "sunset": _SUNSET_UUID},
    "rooms": {ROOM_UUID: {"uuid": ROOM_UUID, "name": "Synthetic Room", "defaultRating": 0}},
    "cats": {CATEGORY_UUID: {"uuid": CATEGORY_UUID, "name": "Synthetic Category", "defaultRating": 0}},
    "controls": {
        SWITCH_UUID: _control("Synthetic Switch", "Switch", SWITCH_ACTION_UUID, {"active": SWITCH_STATE_UUID}),
        DIMMER_UUID: _control("Synthetic Dimmer", "Dimmer", DIMMER_UUID, {"position": DIMMER_VALUE_UUID}),
        INFO_UUID: _control("Synthetic Value", "InfoOnlyAnalog", INFO_UUID, {"value": INFO_STATE_UUID}),
        TEXT_UUID: _control("Synthetic Text", "TextState", TEXT_UUID, {"textAndIcon": TEXT_STATE_UUID}),
        SECURED_UUID: _control(
            "Synthetic Secured Button",
            "Pushbutton",
            SECURED_ACTION_UUID,
            {"active": _SECURED_STATE_UUID},
            secured=True,
        ),
    },
}


def default_structure(*, last_modified: str = DEFAULT_LAST_MODIFIED) -> dict[str, Any]:
    """Return a fresh copy of the synthetic default structure file (``LoxAPP3.json`` shape).

    ``last_modified`` is the file's top-level ``lastModified`` marker — the
    value a client compares the version token against (transport §3.4). Every
    call returns an independent deep copy, so a test may edit its own house
    without touching another test's.
    """
    return {"lastModified": last_modified, **copy.deepcopy(_TEMPLATE)}


def default_states() -> dict[str, float | str]:
    """Return the initial state store of the default device.

    Numbers ride the value table and strings the text table (protocol §5.1,
    §5.2 — the kit's by-type rule, ``docs/spec/testing.md`` §5.2). Every value
    is synthetic.
    """
    return {
        SWITCH_STATE_UUID: 0.0,
        DIMMER_VALUE_UUID: 0.0,
        INFO_STATE_UUID: 21.5,
        TEXT_STATE_UUID: _DEFAULT_TEXT,
        _SECURED_STATE_UUID: 0.0,
    }
