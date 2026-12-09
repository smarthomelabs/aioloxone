"""How the structure model fits ``docs/contract.md`` and ``aioloxone.contract``.

The contract names three obligations for this layer, and each is asserted here
against the contract's *own* declarations rather than against restated words:

* ``Snapshot.structure`` and ``MiniserverSession.structure`` name this
  layer's ``Structure`` class — the annotations are read as text, so a rename
  or a second structure shape breaks this test instead of silently passing it
  (WP-P.8 retired the contract's two-member protocol twin);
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

import ast
import dataclasses
import importlib
import inspect
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, ClassVar

import pytest

import aioloxone
from aioloxone import contract
from aioloxone.structure import (
    MINIMUM_SUPPORTED_FIRMWARE,
    Control,
    CurrentUser,
    MsInfo,
    StatisticInfo,
    Structure,
    WeatherServerInfo,
    is_writable,
    meets_minimum_firmware,
)

#: The committed interface snapshot — the file the provenance gate masks against,
#: and the interface other layers import this one by.
INTERFACE_DIR = Path(__file__).resolve().parents[2] / "docs" / "provenance" / "interface" / "aioloxone" / "structure"

#: The index vectors, loaded once: ``SI-31`` is where this layer reads the
#: personal field names (the set itself belongs to ``aioloxone.redaction``).
INDEX_CASES: list[dict[str, Any]] = json.loads(
    (Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors" / "structure-index.json").read_text(
        encoding="utf-8"
    )
)["cases"]


def test_the_contract_names_this_model_as_its_one_structure_type(house: Structure) -> None:
    """The session hands out this very class — one type, no second shape (P.8).

    The contract writes the type's *name* in two places — ``Snapshot.structure``
    and ``MiniserverSession.structure`` — and this layer **defines** it. The
    annotations are read as text (the contract names the type without importing
    it, because this package imports that module), so a rename on either side,
    or a second ``Structure`` shape appearing in the contract, breaks this test
    instead of passing it silently. ``aioloxone.Structure`` is the same object:
    the root export is this class, not a view of it.
    """
    assert contract.Snapshot.__annotations__["structure"] == "Structure"
    member = inspect.getattr_static(contract.MiniserverSession, "structure")
    assert isinstance(member, property)
    assert member.fget is not None
    assert member.fget.__annotations__["return"] == "Structure"
    assert "Structure" not in vars(contract), "the contract defines no second structure type"
    assert aioloxone.Structure is Structure
    assert isinstance(house, Structure)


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
    """SR-7.6: the one hook keys on this view's field names, so they must exist.

    The names come from vector ``SI-31`` itself — this layer no longer carries a
    mark list of its own (T-45: the set is ``aioloxone.redaction.PERSONAL_FIELDS``,
    built by the contract lane), and re-typing them here would let the check and
    the vector drift apart.
    """
    marks = next(case["expect"] for case in INDEX_CASES if case["id"].startswith("SI-31"))
    view = house.to_jsonable()
    for name in marks["ms_info"]:
        assert name in view["ms_info"], f"{name} is marked but not in the view"
    user = view["ms_info"]["current_user"]
    assert user is not None
    for name in marks["current_user"]:
        assert name in user


def test_the_defaults_the_snapshot_prints_as_ellipsis_are_the_documented_values() -> None:
    """stubgen renders every plain default as ``= ...``, so the *values* need a test.

    The snapshot pins that a field has a default and of which kind (the test
    below); only the spec says what it holds.  ``CR-11``/``CR-12`` fix
    ``StatisticInfo`` at ``frequency=0, outputs=()`` and SR-5.6 makes the
    frequency code ``0`` mean "none" rather than "unset"; SR-1.6/SR-1.8 keep
    ``Control.details`` a plain field, so the payload stays in equality — while
    the debug view names the field and prints none of it.
    """
    assert StatisticInfo() == StatisticInfo(frequency=0, outputs=())
    assert StatisticInfo().frequency == 0  # the code for "none", not a missing default
    control = Control(uuid="a1000000-0000-0000-ffff000000000001", details={"active": 1})
    assert control.details == {"active": 1}
    assert "details='***'" in repr(control)
    assert "active" not in repr(control)
    assert control != replace(control, details={})


_SNAPSHOT_DIR = Path("docs/provenance/interface/aioloxone/structure")

#: ``docs/provenance/interface/`` is repository evidence - the frozen API
#: snapshots this package is compared against - and it does not ship in the
#: sdist (WP-P.9, finding L-M9). In a checkout these run; in an extracted sdist
#: they skip with a reason instead of failing on a missing file, so the archive's
#: own suite stays green for a packager.
_NEEDS_THE_SNAPSHOT = pytest.mark.skipif(
    not _SNAPSHOT_DIR.exists(), reason="the interface snapshots are repository evidence and do not ship in the sdist"
)


@_NEEDS_THE_SNAPSHOT
def test_every_snapshot_field_keeps_its_default_kind() -> None:
    """The committed interface snapshot is binding: each field's default *kind* matches.

    ``docs/provenance/interface/aioloxone/structure/*.pyi`` is the file the
    provenance gate masks against, and stubgen spells a default in exactly three
    ways — `= ...` for a plain default, `field(default=…)` and
    `field(default_factory=…)` (an unresolvable factory prints as `Incomplete`).
    Reading the snapshot and the live dataclasses side by side pins that no field
    lost its default, gained one, or moved between the three spellings, which is
    what an interface drift looks like in this layer.
    """
    for module_name in ("model", "index"):
        live_module = importlib.import_module(f"aioloxone.structure.{module_name}")
        snapshot = _snapshot_default_kinds(INTERFACE_DIR / f"{module_name}.pyi")
        for class_name, fields in snapshot.items():
            live_class = getattr(live_module, class_name, None)
            if live_class is None or not dataclasses.is_dataclass(live_class):
                continue  # enums and plain classes carry no fields to pin
            live_fields = {f.name: _live_default_kind(f) for f in dataclasses.fields(live_class)}
            for field_name, spelling in fields.items():
                assert field_name in live_fields, f"{module_name}.{class_name}.{field_name} was removed"
                assert live_fields[field_name] == spelling, (
                    f"{module_name}.{class_name}.{field_name}: snapshot {spelling}, live {live_fields[field_name]}"
                )


def _snapshot_default_kinds(path: Path) -> dict[str, dict[str, tuple[str, str, str]]]:
    """Read ``class -> field -> (default kind, repr, compare)`` out of a stubgen snapshot."""
    kinds: dict[str, dict[str, tuple[str, str, str]]] = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.ClassDef):
            continue
        fields: dict[str, tuple[str, str, str]] = {}
        for statement in node.body:
            if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
                if (
                    isinstance(statement.annotation, ast.Subscript)
                    and _name_of(statement.annotation.value) == "ClassVar"
                ):
                    continue
                fields[statement.target.id] = _snapshot_kind(statement.value)
        kinds[node.name] = fields
    return kinds


def _name_of(node: ast.expr) -> str:
    """The bare name of an annotation node, for the ``ClassVar[…]`` and ``field(...)`` tests."""
    return node.id if isinstance(node, ast.Name) else ast.unparse(node)


def _snapshot_kind(value: ast.expr | None) -> tuple[str, str, str]:
    """Spell one snapshot default the way stubgen wrote it: kind, ``repr``, ``compare``.

    stubgen prints a plain default as ``= ...``, keeps a ``field(...)`` call as
    written (so its ``repr=``/``compare=`` flags are visible) and prints a
    factory it cannot resolve as ``field(default_factory=Incomplete)``.
    """
    if isinstance(value, ast.Call) and _name_of(value.func) == "field":
        flags = {keyword.arg: keyword.value for keyword in value.keywords}
        kind = "factory" if "default_factory" in flags else "value"
        return kind, _flag(flags.get("repr")), _flag(flags.get("compare"))
    return "no-default" if value is None else "value", "on", "on"


def _flag(node: ast.expr | None) -> str:
    """Spell a ``repr=``/``compare=`` keyword the snapshot carries as ``on`` or ``off``."""
    if node is None or not isinstance(node, ast.Constant):
        return "on"
    return "on" if node.value else "off"


def _live_default_kind(field: dataclasses.Field[Any]) -> tuple[str, str, str]:
    """Spell one live dataclass field's default in the same words."""
    if field.default is dataclasses.MISSING and field.default_factory is dataclasses.MISSING:
        return "no-default", "on" if field.repr else "off", "on" if field.compare else "off"
    kind = "factory" if field.default_factory is not dataclasses.MISSING else "value"
    return kind, "on" if field.repr else "off", "on" if field.compare else "off"


def test_a_subclass_lean_view_drops_raw_and_details_too() -> None:
    """SR-1.6/SR-1.8 on a *registered* control: the exclusion follows the class, not the type id.

    A per-type control is a ``Control`` subclass; if the exclusion were looked
    up by exact type, every typed control would ship its raw entry and its
    ``details`` payload in the serialisable view.
    """

    @dataclass(frozen=True, slots=True, kw_only=True)
    class _TypedControl(Control):
        """A stand-in for a family's class: the generic fields, no new members."""

        loxone_type: ClassVar[str] = "ProbeTypedType"

    typed = _TypedControl(
        uuid="a1000000-0000-0000-ffff000000000001",
        type="ProbeTypedType",
        details={"secret": "x"},
        raw={"secret": "x", "type": "ProbeTypedType"},
    )
    view = Structure(controls={typed.uuid: typed}, all_controls={typed.uuid: typed}).to_jsonable()
    assert json.dumps(view)  # plain JSON, as always
    for section in ("controls", "all_controls"):
        assert "raw" not in view[section][typed.uuid]
        assert "details" not in view[section][typed.uuid]
    assert "secret" not in json.dumps(view)
    assert view["controls"][typed.uuid]["type"] == "ProbeTypedType"  # the typed control is still in the view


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
    """SR-1.6/SR-4.4: ``raw`` is carried, never compared, never printed.

    SR-1.6 names the exclusion on **`raw`** only — the type-specific `details`
    payload stays a plain field (SR-1.8 keeps it out of the *serialised* view,
    which is a different rule and is pinned in the lean-view test below).
    """
    quiet = Control(uuid="a1000000-0000-0000-ffff000000000001", name="Same", type="Switch")
    noisy = Control(
        uuid="a1000000-0000-0000-ffff000000000001",
        name="Same",
        type="Switch",
        raw={"details": {"secret": "x"}, "unknownKey": 1},
        _rating=7,
    )
    assert quiet == noisy
    text = repr(quiet)
    assert "raw" not in text
    assert Structure(controls={}) == Structure(controls={}, raw={"a": 1})
    assert WeatherServerInfo() == WeatherServerInfo(raw={"weatherFieldTypes": [1, 2]})
    assert "_rating" not in repr(noisy)
    assert "weatherFieldTypes" not in repr(WeatherServerInfo(raw={"weatherFieldTypes": [1, 2]}))
    assert "raw" not in repr(Structure(controls={}, raw={"serialNr": "personal"}))
