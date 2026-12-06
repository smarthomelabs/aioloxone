"""Print what a bare ``import aioloxone.testing`` gives a fresh interpreter.

This module ships in the package on purpose: the surface it measures is the
kit's public API, so anyone who wants to know whether a future release kept it
can run the same probe. The test
(``tests/test_import_weight.py``) runs it under ``python -m`` from a copy of
``src`` and ``tests/fixtures`` in a temporary root, because this repository's
own pytest process imports ``aioloxone.testing`` from its root ``conftest.py``
before any test runs — in-process, the kit would already be loaded.

The report is one JSON document:

``dirmods``
    every ``aioloxone`` module the bare import put in ``sys.modules``;
``recorded``
    the manifest at ``tests/fixtures/testing_surface.json`` above the
    ``src`` directory this file came from: what a fresh interpreter saw on
    ``main`` before the encoders moved out of the kit;
``surface``
    the package after that import: ``__all__`` in declared order, the public
    names ``dir()`` lists, which ``__all__`` names resolve, what ``kit.encoding``
    is and what its ``encode_header`` calls itself.

The manifest is the test's oracle. When this module runs outside a source tree
(installed from a wheel) the file is absent; that is reported, not raised, so the
surface can still be printed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

MANIFEST_PATH = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "testing_surface.json"


def encoding_state(module: ModuleType) -> dict[str, str | None] | None:
    """Return ``module.encoding``'s type and its ``encode_header`` ``__name__``; ``None`` when unbound."""
    encoding = getattr(module, "encoding", None)
    if encoding is None:
        return None
    attribute = getattr(encoding, "encode_header", None)
    return {"type": type(encoding).__name__, "encode_header": None if attribute is None else attribute.__name__}


def surface(module: ModuleType) -> dict[str, Any]:
    """Return ``module``'s exported names, public ``dir()`` and ``encoding`` state."""
    exported = list(module.__all__)
    return {
        "all": exported,
        "dirmods": sorted(name for name in dir(module) if not name.startswith("_")),
        "encoding": encoding_state(module),
        "names": sorted(name for name in exported if hasattr(module, name)),
    }


def manifest(path: Path = MANIFEST_PATH) -> Any:
    """Return the JSON document at *path*, or a string saying why it could not be read."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return f"unreadable: {exc}"
    try:
        return json.loads(text)
    except ValueError as exc:
        return f"unreadable: {path} is not JSON: {exc}"


def kit_module() -> ModuleType:
    """Import the kit package exactly as a consumer does and return it."""
    import aioloxone.testing as kit  # noqa: PLC0415 - the import under test; see the module docstring

    return kit


def report(kit: ModuleType | None = None) -> dict[str, Any]:
    """Return the report described in the module docstring, measuring ``kit`` or importing the package."""
    package = kit_module() if kit is None else kit
    return {
        "dirmods": sorted(name for name in sys.modules if name == "aioloxone" or name.startswith("aioloxone.")),
        "recorded": manifest(),
        "surface": surface(package),
    }


def main() -> int:
    """Print :func:`report` as JSON and exit 0."""
    json.dump(report(), sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
