"""What importing a module must *not* drag in, and what the kit must keep exposing.

Two guarantees live here, both from review P.0 (finding m30, fix round L.10b).

**Import weight.** ``aioloxone.anonymise`` and ``aioloxone.protocol.encoding``
are two sides of the anonymiser's frame rewrite: it decodes a recorded frame
with the protocol table decoders and encodes the kept records again. Neither is
the test kit, so neither may import it — before this module existed,
``aioloxone.anonymise`` imported ``aioloxone.testing.encoding`` and the
package's ``__init__`` ran first, which built the whole fake Miniserver (aiohttp
server module, corpus loader, synthetic device) for a tool that only needs bytes
in and bytes out.

**Public surface.** Moving the encoders must not change what
``import aioloxone.testing as kit`` gives a consumer. On ``main`` that import
also bound the ``aioloxone.testing.encoding`` submodule (``server.py`` imported
from it), so ``kit.encoding.encode_header`` worked; after the move it did not
until the package bound the module itself.
``tests/fixtures/testing_surface.json`` is the manifest recorded from ``main``
before the move, and it is the oracle here: its ``all`` list in declared order,
its ``dirmods``, and its ``encoding`` entry.

**Why every check runs a fresh interpreter.** This module's own process is
contaminated before a single test runs: the root ``conftest.py`` loads
``aioloxone.testing.pytest_plugin``, which imports ``aioloxone.testing`` and
with it ``server``, ``corpus`` and the rest. In-process, every
``aioloxone.testing`` submodule is already in ``sys.modules`` whatever path a
test took, so a check for "the kit did not load" could never fail and a check
for "the surface" could never see a bare import at all — it would read
``conftest``'s import, not the one under test. Each probe therefore runs
``sys.executable`` with ``-E -s``: ``-E`` ignores ``PYTHON*`` environment
variables (``PYTHONPATH`` cannot put another module in place of the one under
test) and ``-s`` drops the user site directory. Neither flag is full isolation:
the interpreter can still run a system ``sitecustomize`` or a ``.pth`` file,
and whatever sits next to the interpreter in site-packages stays importable —
which is why the import-weight check reads ``sys.modules`` after the import
rather than trusting the launch, and the surface check compares one process's
answer against a manifest recorded from another.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Final

REPO_ROOT: Final = Path(__file__).resolve().parents[1]
MANIFEST_PATH: Final = REPO_ROOT / "tests" / "fixtures" / "testing_surface.json"
KIT_PREFIX: Final = "aioloxone.testing"
PROBE_MODULE: Final = "aioloxone.testing._surface_probe"

_PROBE: Final = """
import sys
import {module}
print(" ".join(sorted(name for name in sys.modules if name.startswith("aioloxone"))))
"""


def _run(arguments: list[str]) -> subprocess.CompletedProcess[str]:
    """Run *arguments* in a fresh ``-E -s`` interpreter; see the module docstring."""
    return subprocess.run(
        [sys.executable, "-E", "-s", *arguments],
        capture_output=True,
        text=True,
        check=False,
        cwd=str(REPO_ROOT),
    )


def _kit_modules_loaded_by(module: str) -> list[str]:
    """Import ``module`` in a fresh interpreter and return the kit modules it loaded."""
    result = _run(["-c", _PROBE.format(module=module)])
    assert result.returncode == 0, result.stderr
    loaded = set(result.stdout.split())
    assert module in loaded, "the probe did not import the module it asks about"
    return sorted(name for name in loaded if name == KIT_PREFIX or name.startswith(f"{KIT_PREFIX}."))


def _surface() -> dict[str, Any]:
    """Return the probe's report from a fresh interpreter; fail with its stderr.

    The report carries the manifest the probe read next to the surface it
    measured, so the caller compares against the same document (see
    :func:`_recorded`).
    """
    result = _run(["-m", PROBE_MODULE])
    assert result.returncode == 0, result.stderr
    report: dict[str, Any] = json.loads(result.stdout)
    return report


def _manifest() -> dict[str, Any]:
    """Return the recorded ``main`` surface; the fixture must exist and carry the keys used below."""
    document: dict[str, Any] = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for key in ("all", "dirmods", "encoding", "encode_header", "allowed_additions"):
        assert key in document, f"{MANIFEST_PATH.name} has no {key!r}"
    assert isinstance(document["allowed_additions"], list), "allowed_additions must be a list"
    return document


def _recorded(report: dict[str, Any]) -> dict[str, Any]:
    """Check the probe read this repository's manifest and return the manifest it read there."""
    recorded = report["recorded"]
    assert isinstance(recorded, dict), f"the probe could not read the manifest: {recorded}"
    assert recorded == _manifest(), "the probe read a different manifest than this test"
    return recorded


def test_the_anonymiser_never_imports_the_test_kit() -> None:
    """Finding m30: the anonymiser is a tool that needs bytes, not a fake Miniserver."""
    assert _kit_modules_loaded_by("aioloxone.anonymise") == []


def test_the_protocol_encoders_never_import_the_test_kit() -> None:
    """The encoders moved to the sans-I/O core (``protocol/``) and stay free of the kit."""
    assert _kit_modules_loaded_by("aioloxone.protocol.encoding") == []


def test_a_bare_kit_import_binds_the_encoding_submodule() -> None:
    """``kit.encoding.encode_header`` worked on ``main`` and must keep working (L.10b item 1)."""
    report = _surface()
    manifest = _recorded(report)
    encoding = report["surface"]["encoding"]
    assert encoding is not None, "a bare `import aioloxone.testing as kit` left kit.encoding unbound"
    assert encoding["type"] == "module", f"kit.encoding is a {encoding['type']}, not the module main bound"
    assert encoding["encode_header"] == manifest["encode_header"]


def test_a_bare_kit_import_resolves_every_published_name() -> None:
    """Every entry of ``__all__`` resolves on the package, lazy harness names included."""
    report = _surface()
    surface = report["surface"]
    assert surface["all"] == _recorded(report)["all"]
    assert surface["names"] == sorted(surface["all"]), "a name of __all__ does not resolve on the package"


def test_the_kit_surface_is_what_main_exposed() -> None:
    """The manifest recorded from ``main`` is the oracle: nothing lost, nothing gained unannounced."""
    report = _surface()
    manifest = _recorded(report)
    surface = report["surface"]
    assert surface["all"] == manifest["all"], "`aioloxone.testing.__all__` lost or reordered a name"
    assert surface["names"] == sorted(manifest["all"]), "a name main exposed does not resolve any more"
    lost = sorted(set(manifest["dirmods"]) - set(surface["dirmods"]))
    gained = sorted(set(surface["dirmods"]) - set(manifest["dirmods"]) - set(manifest["allowed_additions"]))
    assert lost == [], "the bare import exposes fewer names than main did"
    assert gained == [], "the bare import exposes names main did not"


def test_the_kit_still_binds_the_submodules_main_bound() -> None:
    """``kit.corpus``, ``kit.replay``, ``kit.server``, ``kit.structures`` and ``kit.encoding`` stay bound."""
    report = _surface()
    manifest = _recorded(report)
    bound = set(report["surface"]["dirmods"])
    recorded = set(manifest["dirmods"]) - set(manifest["all"])
    assert recorded, "the manifest lists no submodules; it was recorded wrongly"
    assert sorted(recorded - bound) == [], "a submodule the bare import used to bind is gone"
    assert "encoding" in bound
