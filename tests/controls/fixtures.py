"""Fixture loading for the controls tests (WP-A.10).

A plain module rather than a ``conftest.py``: ``tests/structure/conftest.py``
already owns that module name for mypy (WP-A.8 pattern), and the prompt
gives A.10 only ``tests/controls/**`` to touch. Synthetic fixtures only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from aioloxone.structure import Control, Structure, parse_structure

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "structure"
CONTROLS_FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "controls"


def load(name: str) -> dict[str, Any]:
    """A freshly loaded copy of one synthetic structure fixture."""
    payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def load_controls_fixture(name: str) -> dict[str, Any]:
    """A freshly loaded copy of one per-WP controls overlay fixture."""
    payload = json.loads((CONTROLS_FIXTURES / name).read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def fork_structure() -> Structure:
    """The ported fork fixture (synthetic, hand-written, no private data)."""
    return parse_structure(load("fork-synthetic.json"))


def a10_structure() -> Structure:
    """The A.10 overlay: IntercomV2 with outputs, secured Alarm, SmokeAlarm, WindowMonitor."""
    return parse_structure(load_controls_fixture("A.10.json"))


@pytest.fixture(name="a12_structure", scope="session")
def _a12_structure_fixture() -> Structure:
    """The A.12 overlay: Meters, EnergyManager(2), PowerUnit, Wallbox(2), EFM, AudioZoneV2, weatherServer.

    A fixture (not a plain function) because the WP-A.12 tests take it as a
    parameter; test modules import ``_a12_structure_fixture`` to register it
    under the explicit name ``a12_structure`` (importing it under its own name
    would collide with the identically named test parameter under ruff F811,
    and the conftest module name belongs to ``tests/structure/``, see the
    module docstring).
    """
    return parse_structure(load_controls_fixture("A.12.json"))


def control_of(structure: Structure, loxone_type: str) -> Control:
    """The first control of that Loxone type (test readability)."""
    for control in structure.all_controls.values():
        if control.type == loxone_type:
            return control
    msg = f"no {loxone_type} in the fixture"
    raise AssertionError(msg)
