"""How the structure model fits ``docs/contract.md`` and ``aioloxone.contract``.

The contract names three obligations for this layer, and each is asserted here
against the contract's *own* declarations rather than against restated words:

* ``aioloxone.contract.Structure`` is the shape the session hands to consumers
  — the member set is read off the protocol, so a contract change breaks this
  test instead of silently passing it;
* ``aioloxone.structure.MINIMUM_SUPPORTED_FIRMWARE`` and
  ``meets_minimum_firmware(version, minimum=…)`` are the pre-connect check the
  contract names (its value and evidence stay in ``structure.md`` SR-2.3);
* the lean view is snake_case plain JSON that **never** carries ``raw`` or a
  control's ``details`` (``to_jsonable`` refuses them rather than emitting a
  copy that happens to look clean — accepted gate item CG-G10-6), and the
  personal marks the single redaction hook keys on are real field names of that
  view.
"""

from __future__ import annotations

import inspect
import json
from typing import Any, get_type_hints

import pytest

from aioloxone import contract
from aioloxone.structure import (
    MINIMUM_SUPPORTED_FIRMWARE,
    Control,
    CurrentUser,
    MsInfo,
    Structure,
    WeatherServerInfo,
    is_writable,
    meets_minimum_firmware,
)


def test_contract_structure_members_are_satisfied(house: Structure) -> None:
    """The contract's ``Structure`` protocol, checked member by member.

    The member set and its types are read off the protocol object — including
    its read-only properties — so a contract change breaks this test instead of
    passing it silently.
    """
    members = dict(get_type_hints(contract.Structure))
    for name, attribute in vars(contract.Structure).items():
        if isinstance(attribute, property) and attribute.fget is not None:
            members[name] = get_type_hints(attribute.fget)["return"]
    assert members, "the contract declares no Structure members"
    assert {"last_modified", "controls"} <= set(members)
    for name, hint in members.items():
        assert hasattr(house, name), f"Structure lacks the contract member {name!r}"
        value = getattr(house, name)
        assert _satisfies(value, hint), f"{name} is {type(value).__name__}, contract wants {hint!r}"


def test_the_model_fits_the_snapshot_payload_types(house: Structure) -> None:
    """The contract's ``StructureChanged`` payload is the model's reload marker."""
    event = contract.StructureChanged(last_modified=house.last_modified)
    assert event.last_modified == house.last_modified
    assert isinstance(event.last_modified, str)


def test_the_model_can_be_handed_to_a_snapshot(house: Structure) -> None:
    """``snapshot()`` couples the structure with the state map [contract]."""
    snapshot = contract.Snapshot(structure=house, states={})
    assert snapshot.structure.controls is house.controls
    assert snapshot.structure.last_modified == house.last_modified


def test_supported_floor_is_reachable_as_the_contract_names_it() -> None:
    """[contract] "A consumer may check the supported floor before it builds a session"."""
    assert isinstance(MINIMUM_SUPPORTED_FIRMWARE, tuple)
    assert all(isinstance(part, int) for part in MINIMUM_SUPPORTED_FIRMWARE)
    assert meets_minimum_firmware("9.3.0") is False
    assert meets_minimum_firmware("17.0.0.0") is True
    assert meets_minimum_firmware(None) is True  # unverifiable counts as supported


def test_lean_view_is_plain_json_with_snake_case_names(house: Structure) -> None:
    """SR-1.8: dataclass fields minus ``raw`` and the index, snake_case, encodable."""
    view = house.to_jsonable()
    text = json.dumps(view)  # raises if anything non-JSON leaked in
    assert json.loads(text) == view
    assert view["last_modified"] == house.last_modified
    assert "ms_info" in view
    assert "all_controls" in view
    control = view["controls"]["3c1e2959-f299-0dfd-14681f2502ed3999"]
    assert {"uuid_action", "sub_controls", "is_secured", "has_control_notes"} <= set(control)


def test_lean_view_never_carries_a_raw_payload(house: Structure) -> None:
    """SR-1.6/SR-1.8, accepted gate item CG-G10-6: raw and details are never serialised."""
    view = house.to_jsonable()
    assert "raw" not in view
    assert "index" not in view
    for section in ("controls", "all_controls"):
        for control in view[section].values():
            assert "raw" not in control
            assert "details" not in control
    weather = view.get("weather_server")
    if weather is not None:
        assert "raw" not in weather
    assert "restrictedDetails" not in json.dumps(view)


def test_lean_view_marks_are_real_field_names(house: Structure) -> None:
    """SR-7.6: the one hook keys on this view's field names, so they must exist."""
    from aioloxone.structure.model import PERSONAL_FIELD_MARKS

    view = house.to_jsonable()
    for name in PERSONAL_FIELD_MARKS["ms_info"]:
        assert name in view["ms_info"], f"{name} is marked but not in the view"
    user = view["ms_info"]["current_user"]
    assert user is not None
    for name in PERSONAL_FIELD_MARKS["current_user"]:
        assert name in user


def test_lean_view_renders_ids_and_codes_as_text(house: Structure) -> None:
    """Enums lean to their text and operating-mode ids to decimal keys (SR-1.8)."""
    view = house.to_jsonable()
    assert view["ms_info"]["generation"] == "Miniserver (Gen 2)"
    assert view["ms_info"]["temp_unit"] in {"°C", "°F"}
    assert all(isinstance(key, str) for key in view["operating_modes"])
    assert all(key.lstrip("-").isdigit() for key in view["operating_modes"])
    assert all(isinstance(value, str) for value in view["operating_modes"].values())


def test_lean_view_of_a_control_without_details_is_still_complete() -> None:
    """The lean view is the model, not a summary: the state map is there."""
    assert Structure(controls={}).to_jsonable()["controls"] == {}
    from aioloxone.structure import parse_structure

    view = parse_structure(
        {"controls": {"a1000000-0000-0000-ffff000000000001": {"name": "X", "type": "Switch", "states": {"s": "u1"}}}}
    ).to_jsonable()
    assert view["controls"]["a1000000-0000-0000-ffff000000000001"]["states"] == {"s": "u1"}
    assert "details" not in view["controls"]["a1000000-0000-0000-ffff000000000001"]


def test_lean_view_refuses_a_value_outside_the_contract() -> None:
    """[contract]: "anything outside the contract raises TypeError"."""
    with pytest.raises(TypeError):
        Structure(rooms={"k": {1, 2}}).to_jsonable()  # type: ignore[dict-item]


def test_the_writable_question_carries_the_side_keyword() -> None:
    """CG-G10-12: ``is_writable`` takes the side as a keyword-only input."""
    parameters = inspect.signature(is_writable).parameters
    assert parameters["external"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["external"].default is None


def _satisfies(value: object, hint: Any) -> bool:
    """Check one value against one annotation, as far as runtime typing goes."""
    origin = getattr(hint, "__origin__", None)
    if origin is not None:
        return isinstance(value, origin)
    return isinstance(value, hint) if isinstance(hint, type) else True


def _package_dataclasses() -> list[Any]:
    """Every dataclass the structure package defines (public modules only)."""
    import dataclasses
    import importlib

    members = [
        value
        for name in ["diff", "firmware", "index", "locks", "model", "parse", "units"]
        for value in vars(importlib.import_module(f"aioloxone.structure.{name}")).values()
    ]
    return [
        value
        for value in members
        if isinstance(value, type)
        and dataclasses.is_dataclass(value)
        and getattr(value, "__module__", "").startswith("aioloxone.structure.")
    ]


def test_every_model_type_is_immutable_slotted_and_keyword_only() -> None:
    """[contract]: the structure is parsed once and shared read-only by all consumers.

    One test for the whole layer: a type that loses ``frozen``, ``slots`` or
    ``kw_only`` would let a consumer mutate a shared model or bind a field by
    position, and both are silent breakages.
    """
    import dataclasses

    found = _package_dataclasses()
    assert len(found) >= 15
    for cls in found:
        params = cls.__dataclass_params__
        assert params.frozen, f"{cls.__name__} is not frozen"
        assert params.kw_only, f"{cls.__name__} accepts positional fields"
        assert "__slots__" in vars(cls), f"{cls.__name__} has no __slots__"
        assert not dataclasses.fields(cls) or all(f.kw_only for f in dataclasses.fields(cls))


def test_a_shared_model_object_refuses_assignment() -> None:
    """[contract]: the same parsed structure is handed to every consumer, unchanged."""
    import dataclasses

    control = Control(uuid="a1000000-0000-0000-ffff000000000001", name="Shared")
    with pytest.raises(dataclasses.FrozenInstanceError):
        control.name = "Mutated"  # type: ignore[misc]


def test_the_flags_that_decide_a_control_are_defaulted_off() -> None:
    """A control built with only its identity is unsecured, unlocked, headless and unrated."""
    control = Control(uuid="a1000000-0000-0000-ffff000000000001")
    assert control.is_secured is False
    assert control.lockable is False
    assert control.has_history is False
    assert control.has_control_notes is False
    assert control._rating is None  # noqa: SLF001 - the internal rating view
    assert control.states == {}
    assert control.sub_controls == ()
    assert control.restrictions.bits == 0
    assert CurrentUser().is_admin is False
    assert CurrentUser().change_password is False
    assert MsInfo().sort_by_rating is False


def test_a_raw_payload_never_changes_equality_or_shows_in_the_repr() -> None:
    """SR-1.6/SR-4.4: raw and details are carried, not compared, never printed."""
    quiet = Control(uuid="a1000000-0000-0000-ffff000000000001", name="Same", type="Switch")
    noisy = Control(
        uuid="a1000000-0000-0000-ffff000000000001",
        name="Same",
        type="Switch",
        raw={"details": {"secret": "x"}, "unknownKey": 1},
        details={"secret": "x"},
        _rating=7,
    )
    assert quiet == noisy
    text = repr(quiet)
    assert "raw" not in text
    assert "details" not in text
    assert Structure(controls={}) == Structure(controls={}, raw={"a": 1})
    assert WeatherServerInfo() == WeatherServerInfo(raw={"weatherFieldTypes": [1, 2]})
    assert "_rating" not in repr(noisy)
    assert "weatherFieldTypes" not in repr(WeatherServerInfo(raw={"weatherFieldTypes": [1, 2]}))
    assert "raw" not in repr(Structure(controls={}, raw={"serialNr": "personal"}))
