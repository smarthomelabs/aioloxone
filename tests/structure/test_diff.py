"""The structure diff over the file-key identity (§8).

The 13 cases of ``structure-diff.json`` run through the projection their note
names, and the property tests pin the two invariants a consumer relies on: a
document parsed twice diffs to nothing, and the join is symmetric — what one
direction calls an addition the other calls a removal, in both directions.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.structure import diff, parse_structure
from aioloxone.structure.diff import StructureDiff
from aioloxone.structure.model import Structure

_ROOT = Path(__file__).resolve().parents[2]
CASES: list[dict[str, Any]] = json.loads(
    (_ROOT / "docs" / "spec" / "vectors" / "structure-diff.json").read_text(encoding="utf-8")
)["cases"]

_KEY = st.from_regex(r"[0-9a-f]{8}-0000-0000-000000000000000[0-9a-f]", fullmatch=True)
_DOCUMENT = st.fixed_dictionaries(
    {
        "lastModified": st.text(max_size=4),
        "controls": st.dictionaries(
            _KEY,
            st.fixed_dictionaries(
                {
                    "name": st.text(max_size=5),
                    "type": st.sampled_from(["Switch", "Dimmer"]),
                    "states": st.dictionaries(st.sampled_from(["state", "value"]), _KEY, max_size=2),
                }
            ),
            max_size=4,
        ),
    }
)


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_diff_vector(case: dict[str, Any]) -> None:
    """``structure-diff.json``: identity, change set, and the reload marker."""
    old = parse_structure(case["given"]["old"])
    new = parse_structure(case["given"]["new"])
    delta = diff(old, new)
    observed = dict[str, object](
        added=list(delta.added),
        removed=list(delta.removed),
        changed=list(delta.changed),
        last_modified_changed=delta.last_modified_changed,
        has_changes=delta.has_changes,
    )
    assert observed == case["expect"]


def test_rename_is_a_change_never_a_move(house: Structure, house_document: dict[str, Any]) -> None:
    """SR-8.1: the join is by file key, so a rename keeps one consumer entity."""
    renamed = json.loads(json.dumps(house_document))
    key = next(iter(renamed["controls"]))
    renamed["controls"][key]["name"] = "Renamed For The Test"
    delta = diff(house, parse_structure(renamed))
    assert delta.changed == (key,)
    assert delta.added == ()
    assert delta.removed == ()
    assert delta.has_changes is True


def test_the_marker_moves_on_its_own(house: Structure, house_document: dict[str, Any]) -> None:
    """SR-8.4: the marker alone is a change the reload path must see."""
    moved = json.loads(json.dumps(house_document))
    moved["lastModified"] = "2099-01-01T00:00:00"
    delta = diff(house, parse_structure(moved))
    assert delta.last_modified_changed is True
    assert delta.added == delta.removed == delta.changed == ()
    assert delta.has_changes is True


def test_room_rename_is_not_a_control_change(house: Structure, house_document: dict[str, Any]) -> None:
    """SR-8.2: the *uuid* of the resolved room is what counts, not its name."""
    moved = json.loads(json.dumps(house_document))
    room_key = next(iter(moved["rooms"]))
    moved["rooms"][room_key]["name"] = "Renamed Room"
    delta = diff(house, parse_structure(moved))
    assert delta.changed == ()
    assert delta.last_modified_changed is False


def test_sub_control_appearing_is_an_addition(house: Structure, house_document: dict[str, Any]) -> None:
    """SR-8.1: the join covers parents plus sub-controls, not just the parents."""
    grown = json.loads(json.dumps(house_document))
    parent_uuid = "da1ef7db-0f74-a786-1b516938b99468e4"
    grown["controls"][parent_uuid]["subControls"]["newborn"] = {"name": "New", "type": "InfoOnlyAnalog"}
    delta = diff(house, parse_structure(grown))
    assert f"{parent_uuid}/newborn" in delta.added
    assert parent_uuid not in delta.changed  # the parent's own view did not move


def test_raw_only_drift_is_not_a_change(house: Structure, house_document: dict[str, Any]) -> None:
    """SR-8.2: an undocumented extra key on the entry is byte drift, not a change."""
    drifted = json.loads(json.dumps(house_document))
    key = next(iter(drifted["controls"]))
    drifted["controls"][key]["someFutureField"] = {"deep": True}
    drifted["lastModified"] = house.last_modified
    delta = diff(house, parse_structure(drifted))
    assert delta.changed == ()
    assert delta.has_changes is False


def test_details_drift_is_a_change(house: Structure, house_document: dict[str, Any]) -> None:
    """SR-8.2: ``details`` drives state wiring, so it *is* in the change test."""
    drifted = json.loads(json.dumps(house_document))
    key = next(iter(drifted["controls"]))
    drifted["controls"][key].setdefault("details", {})["animation"] = 7
    delta = diff(house, parse_structure(drifted))
    assert key in delta.changed


def test_empty_diff_shape() -> None:
    """SR-8.3: an all-empty result reports no changes; any member flips it."""
    assert StructureDiff().has_changes is False
    assert StructureDiff(changed=("x",)).has_changes is True
    assert StructureDiff(removed=("x",)).changed == ()


@given(document=_DOCUMENT)
def test_a_document_never_diffs_from_itself(document: dict[str, Any]) -> None:
    """SR-8: parsing the same document twice is not a change — no ghost reloads."""
    delta = diff(parse_structure(document), parse_structure(document))
    assert delta.has_changes is False
    assert (delta.added, delta.removed, delta.changed) == ((), (), ())


@given(old=_DOCUMENT, new=_DOCUMENT)
def test_the_join_is_symmetric(old: dict[str, Any], new: dict[str, Any]) -> None:
    """SR-8.1/SR-8.3: added one way is removed the other way, and so is changed."""
    forward = diff(parse_structure(old), parse_structure(new))
    backward = diff(parse_structure(new), parse_structure(old))
    assert forward.added == backward.removed
    assert forward.removed == backward.added
    assert forward.changed == backward.changed
    assert forward.last_modified_changed == backward.last_modified_changed


@given(old=_DOCUMENT, new=_DOCUMENT)
def test_every_reported_key_is_a_file_key_of_one_side(old: dict[str, Any], new: dict[str, Any]) -> None:
    """SR-8.1: the diff speaks file keys of the parents-plus-sub-controls index."""
    before, after = parse_structure(old), parse_structure(new)
    forward = diff(before, after)
    keys = set(before.all_controls) | set(after.all_controls)
    assert set(forward.added) <= set(after.all_controls)
    assert set(forward.removed) <= set(before.all_controls)
    assert set(forward.changed) <= keys
    assert forward.has_changes is bool(
        forward.added or forward.removed or forward.changed or forward.last_modified_changed
    )
