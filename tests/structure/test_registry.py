"""Control-type registry: stubs, no double registration (WP-A.8 skeleton).

A.9-A.12 fill the area modules; this pins the contract between them: one
module per area, ``TYPES`` per module, one name per type across all of them
(``build_registry`` raises at import otherwise), and the parser's fallback
to the plain base class for unknown types [policy R4 §3.8].
"""

from __future__ import annotations

import types

import pytest

from aioloxone.controls import AREA_MODULES, CONTROL_TYPES, build_registry
from aioloxone.structure import Control


def test_area_modules_expose_types() -> None:
    names = [module.__name__.rsplit(".", 1)[-1] for module in AREA_MODULES]
    assert names == [
        "lighting",
        "inputs",
        "shading",
        "security",
        "intercom",
        "climate",
        "daytimer",
        "energy",
        "media",
        "weather",
        "system",
    ]
    for module in AREA_MODULES:
        assert isinstance(module.TYPES, tuple)


def test_no_two_modules_register_the_same_type() -> None:
    """The real registry today (and after A.9-A.12) has no shadowed names."""
    total = sum(len(module.TYPES) for module in AREA_MODULES)
    assert len(CONTROL_TYPES) == total


def test_registry_is_read_only() -> None:
    with pytest.raises(TypeError):
        CONTROL_TYPES["Switch"] = Control  # type: ignore[index]


def _module_with(*classes: type[Control]) -> types.ModuleType:
    module = types.ModuleType("temp_area")
    module.TYPES = classes  # type: ignore[attr-defined]
    return module


def _named(name: str) -> type[Control]:
    return type(f"ControlFor{name}", (Control,), {"loxone_type": name})


def test_duplicate_registration_raises() -> None:
    first = _module_with(_named("Switch"))
    second = _module_with(_named("Switch"))
    with pytest.raises(ValueError, match="registered twice"):
        build_registry([first, second])


def test_empty_loxone_type_raises() -> None:
    with pytest.raises(ValueError, match="empty loxone_type"):
        build_registry([_module_with(type("NoName", (Control,), {}))])


def test_registry_maps_names_to_classes() -> None:
    switch = _named("Switch")
    registry = build_registry([_module_with(switch), _module_with(_named("Dimmer"))])
    assert registry["Switch"] is switch


def test_parser_instantiates_registered_class(monkeypatch: pytest.MonkeyPatch) -> None:
    """A registered subclass is what the parser builds — proven with a
    temporary registry entry (the area modules of A.10 are real by now;
    tests/controls/test_structure_mapping.py pins the real table)."""
    import aioloxone.controls as controls_module
    import aioloxone.structure.parse as parse_module

    class Registered(Control):
        loxone_type = "MysteryBlock"

    # parse.py imports the registry lazily (the area modules subclass
    # structure.model at import time), so the patch goes onto the controls
    # module attribute that lazy import reads.
    monkeypatch.setattr(controls_module, "CONTROL_TYPES", {**CONTROL_TYPES, "MysteryBlock": Registered})
    from conftest import load

    structure = parse_module.parse_structure(load("edge-cases.json"))
    assert type(structure.controls["a1000000-0000-0000-ffff000000000001"]) is Registered
