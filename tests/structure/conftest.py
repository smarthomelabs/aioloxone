"""Shared fixtures for the structure layer's tests (WP-R lane R.3).

The rule set lives in ``docs/spec/vectors/structure*.json`` and
``cfmt-render.json``; the tests load those files and never retype their values
(WP-R §5.4, improvement 5), so a spec change moves a test by moving a vector.

Each test module carries a short loader of its own rather than importing one
from here: the vectors are needed at *collection* time for
``pytest.mark.parametrize``, and this lane owns exactly the files it ships, so
the loader is duplicated instead of adding a helper module to the tree.

Fixtures here are the wave-0 synthetic house (``tests/fixtures/structure/``,
invented ids and names only, per SR-7.5 and AGENTS rule 2) and the parsed view
of it.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest

from aioloxone.structure.model import Control, Structure
from aioloxone.structure.parse import parse_structure

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
VECTOR_DIR = REPOSITORY_ROOT / "docs" / "spec" / "vectors"
FIXTURE_DIR = REPOSITORY_ROOT / "tests" / "fixtures" / "structure"

#: The parse entry point, spelled so a test reads as ``parse(document)``.
Parse = Callable[[bytes | str | Mapping[str, Any]], Structure]


def load_json(path: Path) -> dict[str, Any]:
    """Read one JSON file from the repository."""
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


@pytest.fixture(scope="session")
def house_document() -> dict[str, Any]:
    """The wave-0 synthetic house, as parsed JSON (SR-3.10's authored floor)."""
    return load_json(FIXTURE_DIR / "synthetic-house.json")


@pytest.fixture(scope="session")
def house(house_document: dict[str, Any]) -> Structure:
    """The synthetic house, parsed once for the session."""
    return parse_structure(house_document)


@pytest.fixture(scope="session")
def structure_fixture() -> Callable[[str], dict[str, Any]]:
    """Return a loader for the other shipped structure fixtures, by name."""
    return lambda name: load_json(FIXTURE_DIR / f"{name}.json")


@pytest.fixture
def parse() -> Parse:
    """The parse entry point."""
    return parse_structure


@pytest.fixture
def rating_of() -> Callable[[Control], int | None]:
    """Return the parsed ``defaultRating`` of a control (SR-4.1's internal view).

    ``SP-23`` pins the *internal* view: the public ``Control.rating`` field is
    the deferred contract-gate proposal of SR-4.1, so this lane asserts the
    private attribute and nothing public.
    """

    def read(control: Control) -> int | None:
        return control._rating  # noqa: SLF001 - the vectors pin the internal view, not the deferred public field

    return read
