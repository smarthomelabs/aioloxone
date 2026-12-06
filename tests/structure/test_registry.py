"""The typed class a control gets, its registry hook, and the debug line (SR-3.9).

SR-3.9 assigns three things to this layer: consult the registry hook, hand out
the *generic* control for a name nothing registers (an empty type means "do not
visualise", so `visualised` is exactly "the type string is not empty"), and log
each unknown type **once per process** at debug level.

The table lives where `docs/spec/controls/README.md` §Registration puts it —
``aioloxone.controls.CONTROL_TYPES``, filled by each family module through the
shared module — and that package imports *this* one, so the parser reads it
**at parse time** behind a function-local import.  The tests below therefore
register a class of their own rather than depending on which families have
landed: `test_a_registered_class_is_the_one_parsed_out` would fail the moment
the lookup moved back to import time or stopped consulting the table at all.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, ClassVar
from uuid import uuid4

import pytest

from aioloxone.structure import parse
from aioloxone.structure.model import Control, Structure

if TYPE_CHECKING:
    from _pytest.monkeypatch import MonkeyPatch

_GENERIC_TYPE_FIELDS = ("loxone_type",)


def probe_type(prefix: str = "RegistryProbe") -> str:
    """A type string no other test in the process has seen (the log set is per-process)."""
    return f"{prefix}{uuid4().hex}"


def one_control_document(control_type: str, name: str = "Probe Block") -> dict[str, Any]:
    """A one-control document with an invented name and key."""
    return {"controls": {"a1000000-0000-0000-ffff000000000001": {"name": name, "type": control_type}}}


def parse_structure_document(document: dict[str, Any]) -> Control:
    """Parse a one-control document and hand back its single control."""
    parsed = parse.parse_structure(document)
    return parsed.controls["a1000000-0000-0000-ffff000000000001"]


@dataclass(frozen=True, slots=True, kw_only=True)
class _ProbeControl(Control):
    """A stand-in for a per-type class: exactly what R.2c declares on a subclass.

    The subclass contract of ``aioloxone/controls/__init__.py`` — behaviour over
    the frozen base fields, one ``loxone_type`` naming the Loxone type, no extra
    ``__init__`` fields — so the parser can build it with the generic field set.
    """

    loxone_type: ClassVar[str] = "ProbeTypedType"

    @property
    def probe_marker(self) -> str:
        """The one thing that tells a built-by-registry control from a generic one."""
        return "typed"


def register_type(monkeypatch: MonkeyPatch, control_type: str, control_class: type[Control]) -> None:
    """Add one row to the registry table for the duration of one test."""
    from aioloxone import controls

    monkeypatch.setattr(controls, "CONTROL_TYPES", MappingProxyType({control_type: control_class}))


def test_generic_control_declares_the_registry_hook() -> None:
    """SR-3.9: the hook is the class-level type declaration, empty on the generic shape."""
    assert Control.loxone_type == ""
    assert all(hasattr(Control, field) for field in _GENERIC_TYPE_FIELDS)


def test_a_subclass_declares_a_type_without_changing_the_generic_shape() -> None:
    """The registry hook is additive: the base keeps its empty declaration."""
    assert _ProbeControl.loxone_type == "ProbeTypedType"
    assert Control.loxone_type == ""
    typed = _ProbeControl(uuid="a1000000-0000-0000-ffff000000000001")
    assert typed.type == ""
    assert typed.visualised is True  # the generic fields still work
    assert typed.probe_marker == "typed"


def test_a_registered_class_is_the_one_parsed_out(monkeypatch: MonkeyPatch) -> None:
    """SR-3.9: a known type name yields the registered class, not the generic one.

    The table is consulted **while parsing** — this test registers its row after
    ``aioloxone.structure.parse`` was imported, and a lookup frozen at import
    time would still hand out ``Control``.
    """
    register_type(monkeypatch, "ProbeTypedType", _ProbeControl)
    control = parse_structure_document(one_control_document("ProbeTypedType"))
    assert type(control) is _ProbeControl
    assert control.probe_marker == "typed"
    assert control.type == "ProbeTypedType"
    assert control.visualised is True


def test_a_registered_sub_control_gets_its_class_too(monkeypatch: MonkeyPatch) -> None:
    """The registry decides sub-controls by the same rule as parents (SR-4.5 with SR-3.9)."""
    register_type(monkeypatch, "ProbeTypedType", _ProbeControl)
    document = {
        "controls": {
            "a1000000-0000-0000-ffff000000000001": {
                "name": "Parent",
                "type": "Switch",
                "subControls": {"child": {"name": "Child", "type": "ProbeTypedType"}},
            }
        }
    }
    parent = parse.parse_structure(document).controls["a1000000-0000-0000-ffff000000000001"]
    assert type(parent) is Control  # nothing registered this row names "Switch"
    (child,) = parent.sub_controls
    assert type(child) is _ProbeControl
    assert child.parent == parent.uuid


def test_the_registered_class_is_read_at_parse_time_not_import_time(monkeypatch: MonkeyPatch) -> None:
    """The same type string flips from generic to typed when the table gains a row."""
    assert type(parse_structure_document(one_control_document("ProbeTypedType"))) is Control
    register_type(monkeypatch, "ProbeTypedType", _ProbeControl)
    assert type(parse_structure_document(one_control_document("ProbeTypedType"))) is _ProbeControl


@pytest.mark.parametrize("loxone_type", [probe_type("UnknownA"), probe_type("UnknownB"), "NotYetTypedType"])
def test_an_unknown_type_yields_the_generic_control(loxone_type: str) -> None:
    """SR-3.9: an unknown type name yields the generic shape (``SP-14``)."""
    control = parse_structure_document(one_control_document(loxone_type))
    assert type(control) is Control
    assert control.type == loxone_type
    assert control.visualised is True


def test_an_empty_type_yields_the_generic_control_and_is_not_visualised() -> None:
    """SR-3.9: an empty type means *do not visualise* [D v17 p. 15], not "unknown" (``SP-15``)."""
    control = parse_structure_document(one_control_document(""))
    assert type(control) is Control
    assert control.type == ""
    assert control.visualised is False


def test_house_types_are_all_generic_or_registered(house: Structure) -> None:
    """The house is typed through the table, whatever rows the families registered."""
    from aioloxone.controls import CONTROL_TYPES

    types = {control.type for control in house.all_controls.values()}
    assert len(types) > 10  # the fixture really carries many families
    for control in house.all_controls.values():
        assert type(control) is CONTROL_TYPES.get(control.type, Control)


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
    note = f"no registered class ({len(loxone_type)} characters)"
    records = [record for record in caplog.records if note in record.getMessage()]
    assert len(records) == 1
    assert records[0].levelno == logging.DEBUG


def test_a_registered_type_is_never_logged(caplog: pytest.LogCaptureFixture, monkeypatch: MonkeyPatch) -> None:
    """A known name is not "unknown": the noise-control line is for names nothing registers."""
    register_type(monkeypatch, "ProbeTypedType", _ProbeControl)
    with caplog.at_level(logging.DEBUG, logger="aioloxone.structure.parse"):
        parse.parse_structure(one_control_document("ProbeTypedType"))
    assert not [record for record in caplog.records if "no registered class" in record.getMessage()]


def test_the_type_note_carries_no_project_text(caplog: pytest.LogCaptureFixture) -> None:
    """SR-7.5: the debug line carries neither the control's project-chosen name nor the raw type string.

    The type string of a raw document is unvalidated text (reviews P.11c item 9
    and P.11d item 1), so the line names its length only.
    """
    loxone_type = probe_type()
    with caplog.at_level(logging.DEBUG, logger="aioloxone.structure.parse"):
        parse.parse_structure(one_control_document(loxone_type, name="Secret Kitchen Name"))
    message = "\n".join(record.getMessage() for record in caplog.records)
    assert loxone_type not in message
    assert f"({len(loxone_type)} characters)" in message
    assert "Secret Kitchen Name" not in message


def test_an_empty_type_is_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    """A type of ``""`` is "do not visualise", not an unknown type to report."""
    with caplog.at_level(logging.DEBUG, logger="aioloxone.structure.parse"):
        parse.parse_structure(one_control_document("", name="Hidden Block"))
    assert not [record for record in caplog.records if "no registered class" in record.getMessage()]
