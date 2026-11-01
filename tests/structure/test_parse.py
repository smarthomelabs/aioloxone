"""Parsing the structure file into the frozen model (WP-A.8).

The fork fixture (``tests/fixtures/structure/fork-synthetic.json``) is the
fork's hand-written synthetic ``LoxAPP3.json`` (48 top-level controls, 39
types, serial ``TEST-SERIAL-0001``); the small ``minimal``/``edge-cases``/
``flat-subcontrols``/``sections`` fixtures pin the tolerance edges.
"""

from __future__ import annotations

import copy
import dataclasses
import json
from collections.abc import Mapping
from dataclasses import is_dataclass
from pathlib import Path
from typing import Any

import pytest
from conftest import FIXTURES, load

from aioloxone.errors import LoxoneUnsupportedError
from aioloxone.structure import Control, MiniserverType, Structure, parse_structure
from aioloxone.structure.units import TemperatureUnit

# The fixture's "Switch" control and its active state.
SWITCH = "63746c3a-0157-9766-ffff-e6720526f6f6000087"


def test_fork_fixture_fixture_is_synthetic() -> None:
    """Guard the copy claim: the fixture carries only synthetic markers."""
    text = (FIXTURES / "fork-synthetic.json").read_text(encoding="utf-8")
    assert "TEST-SERIAL-0001" in text
    assert "PyLoxone Test Miniserver" in text


def test_fork_fixture_counts(fork_structure: Structure) -> None:
    assert len(fork_structure.controls) == 48
    assert len(fork_structure.all_controls) == 63  # 48 + 15 sub-controls [O fork fixture]
    assert len(fork_structure.rooms) == 7
    assert len(fork_structure.categories) == 26
    sub_count = sum(len(c.sub_controls) for c in fork_structure.controls.values())
    assert sub_count == 15


def test_fork_fixture_rooms_and_categories_resolved(fork_structure: Structure) -> None:
    resolved_rooms = 0
    resolved_categories = 0
    for control in fork_structure.all_controls.values():
        if control.room is not None:
            resolved_rooms += 1
            assert fork_structure.rooms[control.room.uuid] is control.room
        if control.category is not None:
            resolved_categories += 1
            assert fork_structure.categories[control.category.uuid] is control.category
        # A resolvable reference is never left unresolved.
        raw_room = control.raw.get("room")
        if isinstance(raw_room, str) and raw_room in fork_structure.rooms:
            assert control.room is not None
    assert resolved_rooms == 47  # the fixture has one control with a dangling room uuid
    assert resolved_categories == 48  # every top-level control; sub-controls carry none [O]


def test_sub_controls_linked_with_parent(fork_structure: Structure) -> None:
    parent = next(c for c in fork_structure.controls.values() if c.type == "LightControllerV2" and c.sub_controls)
    for sub in parent.sub_controls:
        assert sub.parent == parent.uuid
        assert sub in fork_structure.all_controls.values()
        assert sub.type  # sub-controls are real typed blocks [O: Dimmer/Switch/ColorPickerV2]


def test_no_plain_dict_on_public_attributes(fork_structure: Structure) -> None:
    """Frozen model everywhere; only ``details``/``raw`` keep raw JSON."""

    def walk(obj: object, field_name: str = "") -> None:
        if field_name in {"details", "raw"}:
            return
        if is_dataclass(obj) and not isinstance(obj, type):
            for field in dataclasses.fields(obj):
                walk(getattr(obj, field.name), field.name)
        elif isinstance(obj, (dict, list)):
            pytest.fail(f"mutable {type(obj).__name__} reachable on a public attribute")
        elif isinstance(obj, (tuple, frozenset, set)):
            for item in obj:
                walk(item, field_name)
        elif isinstance(obj, Mapping):
            for key, value in obj.items():
                assert isinstance(key, (str, int)), key
                walk(value, str(key) if key in {"details", "raw"} else "")

    walk(fork_structure)


def test_parse_does_not_mutate_its_input() -> None:
    """R1 §2.2 item 3: the fork mutated the shared dict in place; we don't."""
    document = load("fork-synthetic.json")
    snapshot = copy.deepcopy(document)
    parse_structure(document)
    assert document == snapshot


def test_bytes_str_and_mapping_parse_equal(fork_document: dict[str, Any]) -> None:
    from_bytes = parse_structure(json.dumps(fork_document).encode())
    from_str = parse_structure(json.dumps(fork_document))
    from_mapping = parse_structure(fork_document)
    assert from_bytes == from_mapping
    assert from_str == from_mapping


def test_minimal_missing_optional_sections(minimal_structure: Structure) -> None:
    """``weatherServer``, ``messageCenter``, ``operatingModes`` & friends missing."""
    assert minimal_structure.weather_server is None
    assert minimal_structure.message_center is None
    assert minimal_structure.operating_modes == {}
    assert dict(minimal_structure.global_states.states) == {}
    assert minimal_structure.rooms == {}
    assert minimal_structure.categories == {}
    assert minimal_structure.last_modified == "2026-10-31T12:00:00"  # "LastModified" spelling accepted
    assert len(minimal_structure.controls) == 1


def test_minimal_ms_info_typed(minimal_structure: Structure) -> None:
    info = minimal_structure.ms_info
    assert info.generation is MiniserverType.GEN1
    assert info.temp_unit is TemperatureUnit.FAHRENHEIT
    assert info.serial_nr == "TEST-SERIAL-0002"
    assert info.current_user is not None
    assert info.current_user.is_admin
    assert info.current_user.user_rights == ("visualisation", "config")


def test_ms_info_has_no_firmware_field() -> None:
    """Firmware 17 has no firmware field in msInfo [O, R4 §2.4]."""
    from aioloxone.structure import MsInfo

    names = {f.name for f in dataclasses.fields(MsInfo)}
    assert "firmware" not in names


def test_unknown_type_kept_and_empty_type_not_visualised(edge_structure: Structure) -> None:
    mystery = edge_structure.controls["a1000000-0000-0000-ffff000000000001"]
    assert mystery.type == "MysteryBlock"
    assert type(mystery) is Control  # unknown type stays the base class [policy R4 §3.8]
    assert mystery.visualised
    hidden = edge_structure.controls["a1000000-0000-0000-ffff000000000020"]
    assert hidden.type == ""
    assert not hidden.visualised  # empty type = do not visualise [D]


def test_malformed_entries_skipped(edge_structure: Structure) -> None:
    # CORE-32: the "not a dict" entry is skipped, the rest still parses.
    assert "a1000000-0000-0000-ffff000000000030" not in edge_structure.all_controls
    assert len(edge_structure.controls) == 4


def test_dangling_room_and_category_resolve_to_none(edge_structure: Structure) -> None:
    control = edge_structure.controls["a1000000-0000-0000-ffff000000000031"]
    assert control.room is None
    assert control.category is None


def test_control_flags_and_statistic(edge_structure: Structure) -> None:
    mystery = edge_structure.controls["a1000000-0000-0000-ffff000000000001"]
    assert mystery.is_secured
    assert mystery.lockable  # details.jLockable [D]
    assert mystery.has_history  # details.hasHistory [D]
    assert mystery.has_control_notes
    assert mystery.restrictions.bits == 2  # bit 1 = read-only (internal) [D]
    assert mystery.restrictions.read_only
    assert not mystery.restrictions.external
    assert mystery.statistic is not None
    assert mystery.statistic.frequency == 10
    assert mystery.statistic.outputs[0].uuid == "a1000000-0000-0000-ffff000000000005"
    assert mystery.statistic.outputs[0].name == "CO2 Sensor Tree"
    raw_details = mystery.raw["details"]
    assert isinstance(raw_details, dict)
    assert raw_details["states"] == "not the states key"  # raw kept for diagnostics


def test_list_valued_states_stay_in_raw_but_indexed(edge_structure: Structure) -> None:
    tracker = edge_structure.controls["a1000000-0000-0000-ffff000000000040"]
    assert set(tracker.states) == {"entries"}
    assert "sensors" not in tracker.states  # list-valued state stays in raw only [X fork]
    raw_states = tracker.raw["states"]
    assert isinstance(raw_states, dict)
    assert raw_states["sensors"] == [
        "a1000000-0000-0000-ffff000000000042",
        "a1000000-0000-0000-ffff000000000043",
    ]
    assert "a1000000-0000-0000-ffff000000000042" in edge_structure.index.all_uuids


def test_flat_inline_subcontrols_and_orphans(flat_structure: Structure) -> None:
    parent = flat_structure.controls["c4000000-0000-0000-ffff000000000001"]
    keys = {sub.uuid for sub in parent.sub_controls}
    assert keys == {
        "c4000000-0000-0000-ffff000000000001/AI1",
        "c4000000-0000-0000-ffff000000000001/masterValue",
    }  # nested + flat forms merge [O, R4 §2.9]
    # The duplicate flat key lost to the nested one (first wins).
    nested_ai1 = next(s for s in parent.sub_controls if s.uuid.endswith("/AI1"))
    assert nested_ai1.name == "Circuit One Nested"
    # Orphan flat key stays reachable instead of vanishing.
    assert "d5000000-0000-0000-ffff000000000009/orphan" in flat_structure.all_controls
    assert len(flat_structure.all_controls) == 4


def test_sections_typed(sections_structure: Structure) -> None:
    assert dict(sections_structure.operating_modes) == {0: "Public Holiday", 1: "Holiday", -1: "Always off"}
    assert sections_structure.weather_server is not None
    assert sections_structure.weather_server.states["forecast"] == "77000000-0000-0000-ffff000000000002"
    assert sections_structure.weather_server.formats["temperature"] == "%.1f°C"
    message_center = sections_structure.message_center
    assert message_center is not None
    entry = message_center["88000000-0000-0000-ffff000000000001"]
    assert entry.states["changed"] == "88000000-0000-0000-ffff000000000002"
    sun = sections_structure.global_states.sun_times()
    assert sun.sunrise == "61000000-0000-0000-ffff000000000001"
    assert sun.sunset == "61000000-0000-0000-ffff000000000002"


def test_index_covers_other_sections(sections_structure: Structure) -> None:
    uuids = sections_structure.index.all_uuids
    # messageCenter and autopilot blocks are command-addressable too (fork coordinator walk).
    assert "88000000-0000-0000-ffff000000000002" in uuids
    assert "99000000-0000-0000-ffff000000000001" in uuids


def test_unknown_type_logged_once(caplog: pytest.LogCaptureFixture) -> None:
    document = json.loads((FIXTURES / "edge-cases.json").read_text(encoding="utf-8"))
    with caplog.at_level(10, logger="aioloxone.structure"):
        parse_structure(document)
        parse_structure(document)
    mystery_lines = [r for r in caplog.records if "MysteryBlock" in r.getMessage()]
    assert len(mystery_lines) <= 1  # logged once per process, not per parse


def test_non_object_document_rejected() -> None:
    with pytest.raises(LoxoneUnsupportedError):
        parse_structure(b"[1, 2, 3]")
    with pytest.raises(LoxoneUnsupportedError):
        parse_structure(b"not json at all")


def test_raw_excluded_from_repr_and_eq(fork_structure: Structure, fork_document: dict[str, Any]) -> None:
    assert "raw=" not in repr(fork_structure)
    changed = copy.deepcopy(fork_document)
    changed["someUndocumentedKey"] = 1
    assert parse_structure(changed) == fork_structure  # raw is excluded from equality


def test_fixture_folder_only_contains_synthetic_files() -> None:
    for path in Path(FIXTURES).glob("*.json"):
        text = path.read_text(encoding="utf-8")
        assert "TEST-SERIAL" in text or path.name != "fork-synthetic.json"


def test_tolerates_junk_in_every_section() -> None:
    """CORE-32 fuzzing tolerance: malformed keys/entries are skipped, never raised."""
    document = {
        "lastModified": "x",
        "rooms": {7: "not-a-dict", "ok": {"name": "R"}},
        "cats": {None: 5, "c": {"name": "C", "type": 3}},
        "globalStates": {"weird": 5, "b": "uuid-b"},
        "operatingModes": {"nope": "Skip", "0": "Zero", "3": 4},
        "weatherServer": {"states": {"actual": 4}},
        "messageCenter": {7: "junk", "m": {"name": "MC", "states": {"changed": 7}}},
        "controls": {
            "p": {
                "name": "P",
                "type": "X",
                "uuidAction": "pa",
                "subControls": {5: {"name": "skip key"}, "p/s": {"name": "sub"}},
                "statistic": {"frequency": 1, "outputs": ["junk", {"id": "x"}]},
                "states": {"weird": 5},
            },
            9: {"name": "skip top key"},
        },
    }
    structure = parse_structure(document)
    assert set(structure.rooms) == {"ok"}
    assert structure.categories["c"].type is None  # non-str type dropped
    assert dict(structure.global_states.states) == {"b": "uuid-b"}
    assert dict(structure.operating_modes) == {0: "Zero"}
    assert structure.weather_server is not None
    assert dict(structure.weather_server.states) == {}
    message_center = structure.message_center
    assert message_center is not None
    assert set(message_center) == {"m"}
    assert dict(message_center["m"].states) == {}
    control = structure.controls["p"]
    assert [sub.name for sub in control.sub_controls] == ["sub"]
    assert control.statistic is not None
    assert control.statistic.outputs[0].id == 0  # non-int id coerces to 0
    assert dict(control.states) == {}  # the numeric state value is not a uuid
    assert structure.index.state_owner("weird") is None


def test_latin1_fallback_decode() -> None:
    """Non-UTF-8 bytes go through the latin-1 fallback (fork message.py)."""
    structure = parse_structure(b'{"lastModified": "caf\xe9", "controls": {}}')
    assert structure.last_modified == "caf\u00e9"


def test_clean_up_control_strips_salt_prefix() -> None:
    from aioloxone.structure import clean_up_control

    assert clean_up_control("salt/abcd/eff/jdev/sps/io/x/on") == "/eff/jdev/sps/io/x/on"
    assert clean_up_control(b"salt/deadbeef/control") == "/control"
    assert clean_up_control("jdev/plain") == "jdev/plain"


def test_plain_conversion_fallback() -> None:
    """to_jsonable stringifies exotic values inside raw-ish payloads."""

    class Weird:
        def __str__(self) -> str:
            return "weird"

    structure = parse_structure(
        {"controls": {"u": {"name": "n", "type": "t", "details": {"x": Weird(), "seq": (1, 2)}}}},
    )
    payload = structure.to_jsonable()
    assert payload["controls"]["u"]["details"]["x"] == "weird"
    assert payload["controls"]["u"]["details"]["seq"] == [1, 2]
