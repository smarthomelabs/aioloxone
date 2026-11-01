"""WP-A.10 registry mapping: every type this WP owns resolves to its class.

A.8 owns the registry machinery (``tests/structure/test_registry.py``);
this file only pins A.10's own types: the ``CONTROL_TYPES`` entries, the
parsed fixtures handing back typed instances, and the credential-state
uuids of the synthetic NFC fixture staying redaction-style placeholders.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aioloxone.controls import CONTROL_TYPES
from aioloxone.controls.intercom import TYPES as INTERCOM_TYPES_TUPLE
from aioloxone.controls.intercom import Intercom, IntercomV2
from aioloxone.controls.security import (
    CREDENTIAL_STATES,
    Alarm,
    CentralAlarm,
    NfcCodeTouch,
    PresenceDetector,
    SmokeAlarm,
    Tracker,
)
from aioloxone.controls.security import TYPES as SECURITY_TYPES_TUPLE
from aioloxone.controls.shading import TYPES as SHADING_TYPES_TUPLE
from aioloxone.controls.shading import (
    CentralJalousie,
    Gate,
    Jalousie,
    Window,
    WindowMonitor,
)
from aioloxone.structure import Control
from fixtures import a10_structure, control_of, fork_structure

A10_TYPES: dict[str, type[Control]] = {
    "Jalousie": Jalousie,
    "Window": Window,
    "Gate": Gate,
    "WindowMonitor": WindowMonitor,
    "CentralJalousie": CentralJalousie,
    "Alarm": Alarm,
    "SmokeAlarm": SmokeAlarm,
    "PresenceDetector": PresenceDetector,
    "NfcCodeTouch": NfcCodeTouch,
    "Tracker": Tracker,
    "CentralAlarm": CentralAlarm,
    "Intercom": Intercom,
    "IntercomV2": IntercomV2,
}


@pytest.mark.parametrize(("loxone_type", "control_class"), sorted(A10_TYPES.items()))
def test_registry_maps_type_to_class(loxone_type: str, control_class: type[Control]) -> None:
    """The registry resolves the wire type name to the A.10 class [policy R4 §3.8]."""
    assert CONTROL_TYPES[loxone_type] is control_class
    assert control_class.loxone_type == loxone_type


def test_area_type_tuples_match_registry() -> None:
    """TYPES and the registry agree; no class is registered twice."""
    own = (*SHADING_TYPES_TUPLE, *SECURITY_TYPES_TUPLE, *INTERCOM_TYPES_TUPLE)
    for control_class in own:
        assert CONTROL_TYPES[control_class.loxone_type] is control_class
    assert len({control_class.loxone_type for control_class in own}) == len(own)


def test_parsed_fixtures_hand_back_typed_instances() -> None:
    """Every A.10-typed entry in both fixtures parses to its class, not to plain Control."""
    seen: set[str] = set()
    for structure in (fork_structure(), a10_structure()):
        for control in structure.all_controls.values():
            expected = A10_TYPES.get(control.type)
            if expected is None:
                continue
            seen.add(control.type)
            assert isinstance(control, expected), control.name
    # no Central* fixture entry: those classes model details.controls only
    assert seen == set(A10_TYPES) - {"CentralJalousie", "CentralAlarm"}


def test_pushbutton_outputs_parse_as_generic_until_a9() -> None:
    """Intercom outputs are typed *records* even though A.9 has not registered Pushbutton.

    The sub-controls keep their wire ``type``; ``loxone_type`` stays empty
    until the A.9 class lands — ``_intercom_outputs`` matches the wire type
    so the outputs work today and after the merge (non-vacuity proof).
    """
    v2 = control_of(a10_structure(), "IntercomV2")
    assert isinstance(v2, IntercomV2)
    sub = v2.sub_controls[0]
    assert sub.type == "Pushbutton"
    assert not isinstance(sub, Jalousie)
    opener, _lights = v2.outputs
    assert opener.name == "Door opener"


def test_fork_nfc_credential_state_uuids_are_placeholders() -> None:
    """AGENTS.md rule 2: the synthetic NFC fixture carries no real codes, tags or users.

    The credential state uuids of the NfcCodeTouch entry are redaction-
    style placeholders, and the rule set lists every one of them, so the
    index redaction can never be surprised by an unlisted name.
    """
    fixture_path = Path(__file__).resolve().parent.parent / "fixtures" / "structure" / "fork-synthetic.json"
    controls = json.loads(fixture_path.read_text(encoding="utf-8"))["controls"]
    nfc = next(entry for entry in controls.values() if entry["type"] == "NfcCodeTouch")
    credential_states = CREDENTIAL_STATES["NfcCodeTouch"]
    present = credential_states & set(nfc["states"])
    # every credential name the rule set knows is exercised here; lastuser
    # (a user name, rule 2 as well) is checked as a placeholder too
    assert {"lastcode", "lasttag", "lastid", "events"} <= present
    for name in present | ({"lastuser"} & set(nfc["states"])):
        value = nfc["states"][name]
        assert isinstance(value, str)
        assert value == value.lower()
        assert not value.isdigit()  # a real code would be digits, not a uuid
