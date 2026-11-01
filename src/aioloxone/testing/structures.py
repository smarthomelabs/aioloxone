"""The synthetic default structure the fake Miniserver serves (WP-A.5).

Everything here is **invented for the test kit**: the room, the category,
the control names and every uuid are placeholders, never a value from the
maintainer's project (AGENTS.md rule 2, prompts README §4.3.3). The shape
follows the *Structure File* v17 sections the structure model reads
(:mod:`aioloxone.structure`, R4 §2.9), so a fake built on this structure
also feeds A.8's parser.

The uuids use the ``c0ffee``/``deadbeef`` placeholder style of
``tests/corpus/**`` so a reader instantly sees they are synthetic, and are
exported as constants so tests never hard-code one.
"""

from __future__ import annotations

from typing import Any, Final

__all__ = [
    "CATEGORY_UUID",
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

#: Synthetic room and category the two controls live in.
ROOM_UUID: Final = "c0ffee10-0001-0002-0304050607080901"
CATEGORY_UUID: Final = "c0ffee11-0001-0002-0304050607080902"

#: The plain switch: ``uuidAction`` plus one float state.
SWITCH_UUID: Final = "c0ffee12-0001-0002-0304050607080903"
SWITCH_ACTION_UUID: Final = "c0ffee13-0001-0002-0304050607080904"
SWITCH_STATE_UUID: Final = "c0ffee14-0001-0002-0304050607080905"

#: The dimmer: ``uuidAction`` plus the analog value state the delta tests use.
DIMMER_UUID: Final = "c0ffee15-0001-0002-0304050607080906"
DIMMER_VALUE_UUID: Final = "c0ffee16-0001-0002-0304050607080907"

#: An analog read-only info block (float state only).
INFO_UUID: Final = "c0ffee17-0001-0002-0304050607080908"
INFO_STATE_UUID: Final = "c0ffee18-0001-0002-0304050607080909"

#: A text-state block; its state is the fake's one text table entry.
TEXT_UUID: Final = "c0ffee19-0001-0002-030405060708090a"
TEXT_STATE_UUID: Final = "c0ffee1a-0001-0002-030405060708090b"

#: A ``isSecured`` switch, so secured-command tests have a control to hit.
SECURED_UUID: Final = "c0ffee1b-0001-0002-030405060708090c"
SECURED_ACTION_UUID: Final = "c0ffee1c-0001-0002-030405060708090d"

#: Icon uuid the fake puts into every text-table entry when the caller
#: does not name one (text tables always carry an icon uuid [D v16.0 p. 21]).
DEFAULT_ICON_UUID: Final = "deadbeef-0001-0002-030405060708090c"

#: ``lastModified`` of the default structure; the ``LoxAPPversion3`` reply
#: and the structure download both report it, and the
#: :attr:`~aioloxone.testing.Fault.CHANGE_LAST_MODIFIED` fault changes it.
DEFAULT_LAST_MODIFIED: Final = "2026-01-01T00:00:00"


def default_structure(*, last_modified: str = DEFAULT_LAST_MODIFIED) -> dict[str, Any]:
    """Return the synthetic LoxAPP3 document the fake serves by default.

    A fresh dict every call — handlers and tests may write into it.
    Sections: ``lastModified``, ``msInfo``, one room, one category, four
    controls (Switch, Dimmer, InfoOnlyAnalog, InfoOnlyText) and the
    secured switch. ``softwareVersion`` is *absent* on purpose: firmware
    17 reports no firmware field in ``msInfo`` [O R4 §2.4]; the version
    comes from ``GET /jdev/cfg/apiKey``.
    """
    return {
        "LastModified": last_modified,
        "lastModified": last_modified,
        "msInfo": {
            "serialNr": "TEST-FAKE-0001",
            "miniserverType": 1,
            "tempUnit": 0,
            "currency": "EUR",
            "latitude": 48.2,
            "longitude": 16.37,
            "altitude": 180.5,
            "sortByRating": False,
        },
        "rooms": {
            ROOM_UUID: {
                "name": "Test Room",
                "image": "00000000-0000-0000-0000000000000000",
                "defaultRating": 3,
            }
        },
        "cats": {
            CATEGORY_UUID: {
                "name": "Test Category",
                "type": "lights",
                "color": 1,
                "colorShade": 2,
            }
        },
        "controls": {
            SWITCH_UUID: {
                "name": "Test Switch",
                "type": "Switch",
                "uuidAction": SWITCH_ACTION_UUID,
                "room": ROOM_UUID,
                "cat": CATEGORY_UUID,
                "isSecured": False,
                "states": {"value": SWITCH_STATE_UUID},
            },
            DIMMER_UUID: {
                "name": "Test Dimmer",
                "type": "Dimmer",
                "uuidAction": DIMMER_VALUE_UUID,
                "room": ROOM_UUID,
                "cat": CATEGORY_UUID,
                "isSecured": False,
                "states": {"value": DIMMER_VALUE_UUID},
            },
            INFO_UUID: {
                "name": "Test Info",
                "type": "InfoOnlyAnalog",
                "uuidAction": INFO_STATE_UUID,
                "room": ROOM_UUID,
                "cat": CATEGORY_UUID,
                "isSecured": False,
                "states": {"value": INFO_STATE_UUID},
            },
            TEXT_UUID: {
                "name": "Test Text",
                "type": "InfoOnlyText",
                "uuidAction": TEXT_STATE_UUID,
                "room": ROOM_UUID,
                "cat": CATEGORY_UUID,
                "isSecured": False,
                "states": {"text": TEXT_STATE_UUID},
            },
            SECURED_UUID: {
                "name": "Test Secured Switch",
                "type": "Switch",
                "uuidAction": SECURED_ACTION_UUID,
                "room": ROOM_UUID,
                "cat": CATEGORY_UUID,
                "isSecured": True,
                "states": {"value": SECURED_ACTION_UUID},
            },
        },
    }


def default_states() -> dict[str, float | str]:
    """Return the initial state store matching :func:`default_structure`.

    ``str`` values are text states (they travel in identifier-3 tables),
    numbers are value states (identifier 2) — the fake branches on the
    Python type, which is the same split the wire makes between the two
    tables [D v16.0 p. 21].
    """
    return {
        SWITCH_STATE_UUID: 0.0,
        DIMMER_VALUE_UUID: 0.0,
        INFO_STATE_UUID: 21.0,
        TEXT_STATE_UUID: "test text",
        SECURED_ACTION_UUID: 0.0,
    }
