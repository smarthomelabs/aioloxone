"""The kit's public surface, and what importing a module must *not* drag in.

Two guarantees live here, both from review P.0 (finding m30, fix round L.10b).

**Public surface.** Moving the encoders must not change what
``import aioloxone.testing as kit`` gives a consumer. On ``main`` that import
also bound the ``aioloxone.testing.encoding`` submodule (``server.py`` imported
from it), so ``kit.encoding.encode_header`` worked; after the move it did not
until the package bound the module itself.
``tests/fixtures/testing_surface.json`` is the manifest of what a fresh
interpreter saw on ``main`` before the move, and it is the oracle here: its
``all`` list in declared order, its ``dirmods`` and its ``encoding`` entry.
``aioloxone.testing._surface_probe`` produces the same measurement; the surface
tests run it under ``python -m`` from a copy of this repository's ``src`` and
``tests`` trees in a temporary root (see :func:`_probe`), and the in-process
tests check its functions against the package this process has imported.

**Import weight.** ``aioloxone.anonymise`` and ``aioloxone.protocol.encoding``
are two sides of the anonymiser's frame rewrite: it decodes a recorded frame
with the protocol table decoders and encodes the kept records again. Neither is
the test kit, so neither may import it — before this module existed,
``aioloxone.anonymise`` imported ``aioloxone.testing.encoding`` and the
package's ``__init__`` ran first, which built the whole fake Miniserver (aiohttp
server module, corpus loader, synthetic device) for a tool that only needs bytes
in and bytes out. Those checks import one module in a fresh interpreter and read
``sys.modules`` there.

**Why the subprocesses.** This module's own process is contaminated before a
single test runs: the root ``conftest.py`` loads
``aioloxone.testing.pytest_plugin``, which imports ``aioloxone.testing`` and
with it ``server``, ``corpus`` and the rest. In-process, every
``aioloxone.testing`` submodule is already in ``sys.modules`` whatever path a
test took, so a check for "the kit did not load" could never fail and a check
for "the surface" could never see a bare import at all — it would read
``conftest``'s import, not the one under test. The children are launched with
``-E -s`` — no ``PYTHON*`` variables, no user site — so the environment decides
nothing; what decides is the working directory and the ``.pth`` file
:func:`_probe` writes, and that is the point: the probe runs against a copy whose
package and manifest are the ones in the temporary root, the way a consumer's
installed copy sees its own files. It is not full isolation — the interpreter
can still run a system ``sitecustomize`` — which is why the import-weight check
reads ``sys.modules`` after the import instead of trusting the launch.
"""

from __future__ import annotations

import io
import json
import runpy
import shutil
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, Final

import pytest

from aioloxone.testing import _surface_probe

REPO_ROOT: Final = Path(__file__).resolve().parents[1]
MANIFEST_PATH: Final = REPO_ROOT / "tests" / "fixtures" / "testing_surface.json"
KIT_PREFIX: Final = "aioloxone.testing"
PROBE_MODULE: Final = "aioloxone.testing._surface_probe"

_PROBE: Final = """
import sys
import {module}
print(" ".join(sorted(name for name in sys.modules if name.startswith("aioloxone"))))
"""


def _run(arguments: list[str], *, cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    """Run *arguments* in a fresh ``-E -s`` interpreter; see the module docstring."""
    return subprocess.run(
        [sys.executable, "-E", "-s", *arguments],
        capture_output=True,
        text=True,
        check=False,
        cwd=str(cwd),
    )


def _install_tree(scratch: Path) -> None:
    """Copy ``src`` and ``tests/fixtures`` into *scratch* and make them importable there."""
    shutil.copytree(REPO_ROOT / "src", scratch / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(REPO_ROOT / "tests" / "fixtures", scratch / "tests" / "fixtures")
    (scratch / "aioloxone_scratch.pth").write_text(f"{scratch / 'src'}\n", encoding="utf-8")


def _probe(scratch: Path) -> dict[str, Any]:
    """Copy the trees into *scratch*, run the probe as a module there, return its report."""
    _install_tree(scratch)
    result = _run(["-m", PROBE_MODULE], cwd=scratch)
    assert result.returncode == 0, result.stderr
    report: dict[str, Any] = json.loads(result.stdout)
    return report


def _kit_modules_loaded_by(module: str) -> list[str]:
    """Import ``module`` in a fresh interpreter and return the kit modules it loaded."""
    result = _run(["-c", _PROBE.format(module=module)])
    assert result.returncode == 0, result.stderr
    loaded = set(result.stdout.split())
    assert module in loaded, "the probe did not import the module it asks about"
    return sorted(name for name in loaded if name == KIT_PREFIX or name.startswith(f"{KIT_PREFIX}."))


def _manifest() -> dict[str, Any]:
    """Return the recorded ``main`` surface; the fixture must exist and carry the keys used below."""
    document: dict[str, Any] = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for key in ("all", "dirmods", "encoding", "encode_header", "allowed_additions"):
        assert key in document, f"{MANIFEST_PATH.name} has no {key!r}"
    assert isinstance(document["allowed_additions"], list), "allowed_additions must be a list"
    return document


def _recorded(report: dict[str, Any]) -> dict[str, Any]:
    """Check the probe read the manifest beside the copied tree and return that manifest."""
    recorded = report["recorded"]
    assert isinstance(recorded, dict), f"the probe could not read the manifest: {recorded}"
    assert recorded == _manifest(), "the copied manifest differs from this repository's"
    return recorded


def test_the_anonymiser_never_imports_the_test_kit() -> None:
    """Finding m30: the anonymiser is a tool that needs bytes, not a fake Miniserver."""
    assert _kit_modules_loaded_by("aioloxone.anonymise") == []


def test_the_protocol_encoders_never_import_the_test_kit() -> None:
    """The encoders moved to the sans-I/O core (``protocol/``) and stay free of the kit."""
    assert _kit_modules_loaded_by("aioloxone.protocol.encoding") == []


def test_a_bare_kit_import_binds_the_encoding_submodule(tmp_path: Path) -> None:
    """``kit.encoding.encode_header`` worked on ``main`` and must keep working (L.10b item 1)."""
    report = _probe(tmp_path)
    manifest = _recorded(report)
    encoding = report["surface"]["encoding"]
    assert encoding is not None, "a bare `import aioloxone.testing as kit` left kit.encoding unbound"
    assert encoding["type"] == manifest["encoding"], f"kit.encoding is a {encoding['type']}"
    assert encoding["encode_header"] == manifest["encode_header"]


def test_a_bare_kit_import_resolves_every_published_name(tmp_path: Path) -> None:
    """Every entry of ``__all__`` resolves on the package, lazy harness names included."""
    report = _probe(tmp_path)
    surface = report["surface"]
    assert surface["all"] == _recorded(report)["all"]
    assert surface["names"] == sorted(surface["all"]), "a name of __all__ does not resolve on the package"


def test_the_kit_surface_is_what_main_exposed(tmp_path: Path) -> None:
    """The manifest recorded from ``main`` is the oracle: nothing lost, nothing gained unannounced."""
    report = _probe(tmp_path)
    manifest = _recorded(report)
    surface = report["surface"]
    assert surface["all"] == manifest["all"], "`aioloxone.testing.__all__` lost or reordered a name"
    assert surface["names"] == sorted(manifest["all"]), "a name main exposed does not resolve any more"
    lost = sorted(set(manifest["dirmods"]) - set(surface["dirmods"]))
    gained = sorted(set(surface["dirmods"]) - set(manifest["dirmods"]) - set(manifest["allowed_additions"]))
    assert lost == [], "the bare import exposes fewer names than main did"
    assert gained == [], "the bare import exposes names main did not"


def test_the_kit_still_binds_the_submodules_main_bound(tmp_path: Path) -> None:
    """``kit.corpus``, ``kit.replay``, ``kit.server``, ``kit.structures`` and ``kit.encoding`` stay bound."""
    report = _probe(tmp_path)
    manifest = _recorded(report)
    bound = set(report["surface"]["dirmods"])
    recorded = set(manifest["dirmods"]) - set(manifest["all"])
    assert recorded, "the manifest lists no submodules; it was recorded wrongly"
    assert sorted(recorded - bound) == [], "a submodule the bare import used to bind is gone"
    assert "encoding" in bound


def test_the_probe_reads_this_repositorys_manifest() -> None:
    """The probe and this test read the same file, and an unreadable one is reported, not raised."""
    assert _surface_probe.MANIFEST_PATH == MANIFEST_PATH
    assert _surface_probe.manifest() == _manifest()
    missing = REPO_ROOT / "tests" / "fixtures" / "no-such-manifest.json"
    error = _surface_probe.manifest(missing)
    assert isinstance(error, str)
    assert error.startswith("unreadable: "), error
    assert str(missing) in error, error
    malformed = REPO_ROOT / "no-such-document.json"
    malformed.write_text("{not json", encoding="utf-8")
    try:
        error = _surface_probe.manifest(malformed)
    finally:
        malformed.unlink()
    assert isinstance(error, str)
    assert error.startswith(f"unreadable: {malformed} is not JSON: "), error


@pytest.mark.parametrize(
    "package_name",
    ["aioloxone.testing", "aioloxone.testing.server", "aioloxone.protocol.framing"],
)
def test_the_probe_measures_a_bound_encoding(package_name: str) -> None:
    """``encoding_state`` reports the submodule's type and its encoder's name, and ``None`` when unbound."""
    module = sys.modules[package_name]
    state = _surface_probe.encoding_state(module)
    if package_name == "aioloxone.testing":
        assert state == {"type": "module", "encode_header": "encode_header"}
    else:
        assert state is None, f"{package_name} binds an encoding it should not"


def test_the_probe_describes_a_surface(tmp_path: Path) -> None:
    """``surface`` lists ``__all__``, the public names and what resolves, like the fresh process does."""
    package = sys.modules["aioloxone.testing"]
    measured = _surface_probe.surface(package)
    assert measured["all"] == list(package.__all__)
    assert measured["names"] == sorted(name for name in package.__all__ if hasattr(package, name))
    assert measured["encoding"] == {"type": "module", "encode_header": "encode_header"}
    fresh = _probe(tmp_path)["surface"]
    for key in ("all", "names", "encoding"):
        assert measured[key] == fresh[key], key


def test_the_probe_reports_in_process() -> None:
    """``report`` gives the loaded modules and the surface; ``main`` prints it as JSON and exits 0."""
    report = _surface_probe.report()
    assert report["recorded"] == _manifest()
    assert "aioloxone.testing" in report["dirmods"]
    assert report["surface"]["all"] == list(sys.modules["aioloxone.testing"].__all__)
    printed = io.StringIO()
    with redirect_stdout(printed):
        assert _surface_probe.main() == 0
    assert json.loads(printed.getvalue()) == report


def test_the_probe_can_measure_a_package_it_is_given() -> None:
    """``report(kit=...)`` skips the import and measures the module handed in."""
    package = sys.modules["aioloxone.testing"]
    report = _surface_probe.report(package)
    assert report["surface"] == _surface_probe.surface(package)
    assert report["recorded"] == _manifest()


def test_the_probe_runs_as_a_script(tmp_path: Path) -> None:
    """Launched by path as ``__main__`` (what ``python -m`` does), it prints the report and exits 0."""
    printed = io.StringIO()
    with redirect_stdout(printed), pytest.raises(SystemExit) as exit_code:
        runpy.run_path(_surface_probe.__file__ or "", run_name="__main__")
    assert exit_code.value.code == 0
    document = json.loads(printed.getvalue())
    assert document["recorded"] == _manifest()
    assert document["surface"]["all"] == list(sys.modules["aioloxone.testing"].__all__)
