"""Structure diff between two parses (A.7 reload signal, B.25 dynamic devices)."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from conftest import load

from aioloxone.structure import Structure, diff, parse_structure

SWITCH = "63746c3a-0157-9766-ffff-e6720526f6f6000087"


def _tweak(mutate: Callable[[dict[str, Any]], None]) -> tuple[Structure, Structure]:
    old = parse_structure(load("fork-synthetic.json"))
    document: dict[str, Any] = copy.deepcopy(load("fork-synthetic.json"))
    mutate(document)
    return old, parse_structure(document)


def test_identical_documents_have_no_changes() -> None:
    old, new = _tweak(lambda doc: None)
    result = diff(old, new)
    assert not result.has_changes
    assert result == diff(old, new)


def test_added_control(fork_structure: Structure) -> None:
    document = copy.deepcopy(load("fork-synthetic.json"))
    document["controls"]["e7000000-0000-0000-ffff000000000001"] = {
        "name": "Fresh Block",
        "type": "Switch",
        "uuidAction": "e7000000-0000-0000-ffff000000000002",
        "states": {"active": "e7000000-0000-0000-ffff000000000003"},
    }
    result = diff(fork_structure, parse_structure(document))
    assert result.added == ("e7000000-0000-0000-ffff000000000001",)
    assert not result.removed
    assert result.has_changes


def test_removed_control() -> None:
    def mutate(doc: dict[str, Any]) -> None:
        del doc["controls"][SWITCH]

    old, new = _tweak(mutate)
    result = diff(old, new)
    assert result.removed == (SWITCH,)
    assert not result.added


def test_changed_name_room_category_state_and_details() -> None:
    mutations = [
        ("name", lambda c: c.__setitem__("name", "Renamed Switch")),
        ("room", lambda c: c.__setitem__("room", "63746c3a-0109-96d7-ffff-572617475726000003")),
        ("cat", lambda c: c.__setitem__("cat", "63746c3a-0201-9202-ffff-0102030405ff000099")),
        ("states", lambda c: c["states"].__setitem__("active", "e7000000-0000-0000-ffff0000000000aa")),
        ("details", lambda c: c.__setitem__("details", {"format": "%.1f%%"})),
        ("type", lambda c: c.__setitem__("type", "Dimmer")),
    ]
    for what, mutate in mutations:

        def apply(doc: dict[str, Any], _m: Callable[[dict[str, Any]], None] = mutate) -> None:
            _m(doc["controls"][SWITCH])

        old, new = _tweak(apply)
        result = diff(old, new)
        assert result.changed == (SWITCH,), f"{what} change must mark the control changed"
        assert not result.added
        assert not result.removed


def test_undocumented_raw_drift_is_not_a_change() -> None:
    old, new = _tweak(lambda doc: doc["controls"][SWITCH].update({"isFavorite": True}))
    result = diff(old, new)
    assert not result.changed  # typed fields identical; raw-only drift is not "changed"


def test_sub_control_change_is_reported() -> None:
    parent_key = next(k for k, v in load("fork-synthetic.json")["controls"].items() if v.get("subControls"))

    def mutate(doc: dict[str, Any]) -> None:
        sub_key = next(iter(doc["controls"][parent_key]["subControls"]))
        doc["controls"][parent_key]["subControls"][sub_key]["name"] = "Renamed Circuit"

    old, new = _tweak(mutate)
    result = diff(old, new)
    assert result.changed == (sub_uuid(old, parent_key),)


def sub_uuid(structure: Structure, parent_key: str) -> str:
    parent = structure.controls[parent_key]
    return parent.sub_controls[0].uuid


def test_last_modified_only() -> None:
    old, new = _tweak(lambda doc: doc.__setitem__("lastModified", "2026-11-02T00:00:00"))
    result = diff(old, new)
    assert result.last_modified_changed
    assert not result.added
    assert not result.removed
    assert not result.changed
    assert result.has_changes  # A.7 reloads on the marker alone
