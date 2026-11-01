"""Shared fixtures for the controls tests (WP-A.12): synthetic structures only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from aioloxone.structure import Structure, parse_structure

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "controls"


def load(name: str) -> dict[str, Any]:
    """A freshly loaded copy of one synthetic controls fixture."""
    payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


@pytest.fixture(scope="session")
def a12_document() -> dict[str, Any]:
    """The energy/media/weather/system fixture (synthetic, no private data)."""
    return load("A.12.json")


@pytest.fixture(scope="session")
def a12_structure(a12_document: dict[str, Any]) -> Structure:
    return parse_structure(a12_document)
