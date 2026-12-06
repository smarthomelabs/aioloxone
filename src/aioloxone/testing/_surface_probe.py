"""Print what ``import aioloxone.testing as kit`` gives a fresh interpreter.

Run as a script in a subprocess (``python -E -s -m aioloxone.testing._surface_probe``)
by ``tests/test_import_weight.py``; it answers the questions the package's own
tests cannot answer in-process, where earlier tests have already imported the
kit (see that module):

* which top-level ``aioloxone`` modules a bare ``import aioloxone.testing``
  loads;
* whether every name in ``aioloxone.testing.__all__`` resolves on the package,
  and what ``kit.encoding`` is.

``tests/fixtures/testing_surface.json`` holds the *manifest*: the names
``aioloxone.testing`` exposed on ``main`` when WP-L.10 started, recorded there
before the encoders moved out of the kit. The manifest is the oracle of the
test; this probe only reports. An unreadable manifest is reported, not treated
as an empty surface.

Every value is a ``str``, a ``bool``, ``None`` or a list of those, so one JSON
document carries the whole answer. The probe imports nothing but the standard
library and the kit.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from types import ModuleType

MANIFEST_PATH: Final = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "testing_surface.json"


def encode_header_name(module: ModuleType | None) -> str | None:
    """Return the ``__name__`` of ``module.encode_header``, or ``None`` when it is not exposed."""
    attribute = getattr(module, "encode_header", None)
    return attribute.__name__ if attribute is not None else None


def surface(kit: ModuleType | None) -> dict[str, Any] | None:
    """Return the package surface (``__all__``, resolved names, ``dirmods``, ``encoding``)."""
    if kit is None:
        return None
    encoding = getattr(kit, "encoding", None)
    return {
        "dunder_all": list(getattr(kit, "__all__", ())),
        "dirmods": sorted(name for name in dir(kit) if not name.startswith("_")),
        "encode_header": encode_header_name(encoding),
        "encoding": None if encoding is None else type(encoding).__name__,
        "names": sorted(name for name in getattr(kit, "__all__", ()) if hasattr(kit, name)),
    }


def manifest(path: Path = MANIFEST_PATH) -> dict[str, Any]:
    """Return the recorded ``main`` surface from *path*; ``{"error": …}`` when unreadable."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return {"error": f"cannot read {path}: {exc}"}
    try:
        document = json.loads(text)
    except ValueError as exc:
        return {"error": f"{path} is not JSON: {exc}"}
    if not isinstance(document, dict) or not isinstance(document.get("all"), list):
        return {"error": f"{path} has no 'all' list"}
    return document


def kit_module() -> ModuleType:
    """Import ``aioloxone.testing`` and return it, exactly as a consumer would."""
    import aioloxone.testing as kit  # noqa: PLC0415 - after answer() asks whether it is importable

    return kit


def report() -> dict[str, Any]:
    """Return the whole answer: importability, manifest, package surface, loaded modules."""
    importable = importlib.util.find_spec("aioloxone.testing") is not None
    kit = kit_module() if importable else None
    recorded = manifest()
    return {
        "dirmods": sorted(name for name in sys.modules if re.match(r"aioloxone", name)),
        "error": recorded.get("error"),
        "exposed": recorded.get("all"),
        "importable": importable,
        "surface": surface(kit),
    }


def main() -> int:
    """Print the report as one JSON document; see :func:`report`."""
    json.dump(report(), sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
