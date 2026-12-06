"""Print what a bare ``import aioloxone.testing`` gives a fresh interpreter.

``tests/test_import_weight.py`` runs this module as a script
(``python -E -s -m aioloxone.testing._surface_probe``) because the package's own
test process cannot answer the question: the root ``conftest.py`` imports
``aioloxone.testing`` (and with it every kit submodule) before any test runs.

The report is one JSON document:

``importable``
    whether ``aioloxone.testing`` resolves at all;
``dirmods``
    every top-level ``aioloxone`` module a bare ``import aioloxone.testing``
    put in ``sys.modules``;
``recorded``
    the manifest ``tests/fixtures/testing_surface.json``: what a fresh
    interpreter saw on ``main`` before the encoders moved out of the kit;
``surface``
    the package after that import: ``__all__`` in declared order, the public
    names ``dir()`` lists, which ``__all__`` names resolve, what ``kit.encoding``
    is and what its ``encode_header`` calls itself.

The manifest is the test's oracle; this probe only reports. The probe ships
inside the package so a consumer can print the same report.
"""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType


def _encoding_state(kit: ModuleType) -> dict[str, str | None] | None:
    """Return ``kit.encoding``'s type and its ``encode_header`` ``__name__``; ``None`` when unbound."""
    encoding = getattr(kit, "encoding", None)
    if encoding is None:
        return None
    attribute = getattr(encoding, "encode_header", None)
    return {"type": type(encoding).__name__, "encode_header": None if attribute is None else attribute.__name__}


def _surface(kit: ModuleType) -> dict[str, Any]:
    """Return ``kit``'s exported names, public ``dir()`` and ``encoding`` state."""
    exported = list(kit.__all__)
    return {
        "all": exported,
        "dirmods": sorted(name for name in dir(kit) if not name.startswith("_")),
        "encoding": _encoding_state(kit),
        "names": sorted(name for name in exported if hasattr(kit, name)),
    }


def _manifest() -> Any:
    """Return the recorded ``main`` surface, or an error string when it is not readable."""
    from pathlib import Path  # noqa: PLC0415 - only this branch needs the file system

    path = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "testing_surface.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return f"unreadable: {exc}"


def report() -> dict[str, Any]:
    """Return the report described in the module docstring."""
    import aioloxone.testing as kit  # noqa: PLC0415 - the import under test; see the module docstring

    return {
        "dirmods": sorted(name for name in sys.modules if name == "aioloxone" or name.startswith("aioloxone.")),
        "recorded": _manifest(),
        "surface": _surface(kit),
    }


def main() -> int:
    """Print :func:`report` as JSON and exit 0."""
    json.dump(report(), sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
