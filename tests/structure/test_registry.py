"""The generic control, its registry hook, and the once-per-type debug line (SR-3.9).

SR-3.9 assigns two things to this layer: hand out the *generic* control for any
type string, with the registry hook a per-type class declares
(:attr:`Control.loxone_type`), and log each unknown type
**once per process** at debug level.

The second half has a boundary this lane reports rather than hides: the table
that decides which Loxone type names are typed is ``aioloxone.controls``'
(R.2c), and that package imports *this* one — structure cannot consult it
without an import cycle, and the interface snapshot gives structure no hook to
be told.  What this layer can and does honour is the noise-control half, the
level, and the silence about project text; the assertions below pin exactly
that, and the "which names are known" half is named as the spec gap in the
lane's report.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, ClassVar
from uuid import uuid4

import pytest

from aioloxone.structure import parse
from aioloxone.structure.model import Control, Structure

_GENERIC_TYPE_FIELDS = ("loxone_type",)


def probe_type(prefix: str = "RegistryProbe") -> str:
    """A type string no other test in the process has seen (the log set is per-process)."""
    return f"{prefix}{uuid4().hex}"


def one_control_document(control_type: str, name: str = "Probe Block") -> dict[str, Any]:
    """A one-control document with an invented name and key."""
    return {"controls": {"a1000000-0000-0000-ffff000000000001": {"name": name, "type": control_type}}}


def test_generic_control_declares_the_registry_hook() -> None:
    """SR-3.9: the hook is the class-level type declaration, empty on the generic shape."""
    assert Control.loxone_type == ""
    assert all(hasattr(Control, field) for field in _GENERIC_TYPE_FIELDS)


@dataclass(frozen=True, slots=True, kw_only=True)
class _SwitchControl(Control):
    """A stand-in for a per-type class: exactly what R.2c declares on a subclass."""

    loxone_type: ClassVar[str] = "Switch"


def test_a_subclass_declares_a_type_without_changing_the_generic_shape() -> None:
    """The registry hook is additive: the base keeps its empty declaration."""
    assert _SwitchControl.loxone_type == "Switch"
    assert Control.loxone_type == ""
    typed = _SwitchControl(uuid="a1000000-0000-0000-ffff000000000001")
    assert typed.type == ""
    assert typed.visualised is True  # the generic fields still work


@pytest.mark.parametrize("loxone_type", ["Switch", "NotYetTypedType", "Jalousie", ""])
def test_every_type_string_yields_the_generic_control(loxone_type: str) -> None:
    """SR-3.9: an unknown or empty type name yields the generic shape (``SP-14``/``SP-15``)."""
    control = parse_structure_document(one_control_document(loxone_type))
    assert type(control) is Control
    assert control.type == loxone_type
    assert control.visualised is bool(loxone_type)  # empty type means "do not visualise" [D v17 p. 15]


def parse_structure_document(document: dict[str, Any]) -> Control:
    """Parse a one-control document and hand back its single control."""
    parsed = parse.parse_structure(document)
    return parsed.controls["a1000000-0000-0000-ffff000000000001"]


def test_house_types_are_all_generic(house: Structure) -> None:
    """The house carries many Loxone types; none of them is typed in this layer."""
    types = {control.type for control in house.all_controls.values()}
    assert len(types) > 10
    assert all(type(control) is Control for control in house.all_controls.values())


def test_unknown_type_is_logged_once_per_process(caplog: pytest.LogCaptureFixture) -> None:
    """SR-3.9: two controls of one new type produce one debug line, not two."""
    loxone_type = probe_type()
    document = {
        "controls": {
            "a1000000-0000-0000-ffff000000000001": {"name": "First Probe", "type": loxone_type},
            "a2000000-0000-0000-ffff000000000002": {"name": "Second Probe", "type": loxone_type},
        }
    }
    with caplog.at_level(logging.DEBUG, logger="aioloxone.structure.parse"):
        parse.parse_structure(document)
        parse.parse_structure(document)  # a second parse adds nothing: the set is per-process
    records = [record for record in caplog.records if loxone_type in record.getMessage()]
    assert len(records) == 1
    assert records[0].levelno == logging.DEBUG


def test_the_type_note_carries_no_project_text(caplog: pytest.LogCaptureFixture) -> None:
    """SR-7.5: the debug line names the type, never the control's project-chosen name."""
    loxone_type = probe_type()
    with caplog.at_level(logging.DEBUG, logger="aioloxone.structure.parse"):
        parse.parse_structure(one_control_document(loxone_type, name="Secret Kitchen Name"))
    message = "\n".join(record.getMessage() for record in caplog.records)
    assert loxone_type in message
    assert "Secret Kitchen Name" not in message


def test_an_empty_type_is_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    """A type of ``""`` is "do not visualise", not an unknown type to report."""
    with caplog.at_level(logging.DEBUG, logger="aioloxone.structure.parse"):
        parse.parse_structure(one_control_document("", name="Hidden Block"))
    assert not [record for record in caplog.records if "generic control" in record.getMessage()]


def test_a_type_this_layer_cannot_resolve_still_yields_the_generic_shape() -> None:
    """The boundary in testable form: a name R.2c knows is unresolvable *here*.

    This is the spec gap of SR-3.9 stated as a fact about the layer: the
    controls package decides which Loxone type names are typed, and this layer
    cannot read that table, so the generic shape it hands out is the same for a
    name the registry knows and for a name it has never seen.
    """
    control = parse_structure_document(one_control_document("Switch"))
    assert type(control) is Control
    assert control.type == "Switch"
    assert control.visualised is True
