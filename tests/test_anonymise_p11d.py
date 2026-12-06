"""WP-P.11d: one regression per item of the P.11c review (``P.11c-review.md``).

Every probe is synthetic (``AGENTS.md`` rule 2) and goes through the recorder's
full path where the item is about the disk (:func:`test_anonymise_p11c.written`).
The anonymiser is a best-effort local tool (owner decision 2026-12-06); these
tests pin the shapes the last review found, not a completeness claim.
"""

from __future__ import annotations

from typing import Any

from aioloxone._anonymise_schema import documented_states
from test_anonymise import PARENT_UUID, house
from test_anonymise_p11c import PHONE, S1, S2, text_frame, value_frame, written

CLOCK = "07:50:12"


def one_control(control_type: str, states: dict[str, Any]) -> dict[str, Any]:
    """The synthetic house with one invented control of ``control_type`` bound to ``states``."""
    document = house()
    document["controls"] = {
        PARENT_UUID: {
            "name": "Probe Block",
            "type": control_type,
            "uuidAction": PARENT_UUID,
            "defaultRating": 0,
            "isSecured": False,
            "states": states,
        }
    }
    return document


# --------------------------------------------------------------------------- item 1


def test_p11d_1_command_and_detail_words_are_not_states() -> None:
    assert {"on", "off"}.isdisjoint(documented_states("Dimmer"))
    assert {"maxLength", "retain"}.isdisjoint(documented_states("TextInput"))
    document = one_control("Dimmer", {"position": S1, "on": S2})

    out = written(document, [value_frame([(S2, float(PHONE))]), text_frame([(S2, "21.5")])])

    assert str(PHONE) not in out
    assert '"on"' not in out
    assert "21.5" not in out  # an undocumented state's text is a pseudonym
