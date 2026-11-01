"""Shared fixtures for the structure tests: synthetic fixtures only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from aioloxone.structure import Structure, parse_structure

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "structure"


def load(name: str) -> dict[str, Any]:
    """A freshly loaded copy of one synthetic structure fixture."""
    payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


@pytest.fixture(scope="session")
def fork_document() -> dict[str, Any]:
    """The ported fork fixture (synthetic, hand-written, no private data)."""
    return load("fork-synthetic.json")


@pytest.fixture(scope="session")
def fork_structure(fork_document: dict[str, Any]) -> Structure:
    return parse_structure(fork_document)


@pytest.fixture(scope="session")
def minimal_structure() -> Structure:
    return parse_structure(load("minimal.json"))


@pytest.fixture(scope="session")
def edge_structure() -> Structure:
    return parse_structure(load("edge-cases.json"))


@pytest.fixture(scope="session")
def flat_structure() -> Structure:
    return parse_structure(load("flat-subcontrols.json"))


@pytest.fixture(scope="session")
def sections_structure() -> Structure:
    return parse_structure(load("sections.json"))
