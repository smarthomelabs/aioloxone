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
tests copy this repository's ``src`` and ``tests`` trees into a temporary root
and import the probe from that copy, with the copied ``src`` named first on the
child's ``sys.path`` (see :func:`_import_from_copy`), and the in-process tests
check its functions against the package this process has imported.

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
with it ``server``, ``corpus`` and the rest. A check for "the kit did not
load" would therefore fail here for the wrong reason: the kit is already in
``sys.modules`` before the import under test runs, whatever that import
pulls in. The public-name manifest has the same problem in the other
direction: in this process the package carries the submodules the plugin
loaded as attributes (``pytest_plugin`` among them), names a bare
``import aioloxone.testing`` does not bind. (``Any`` and ``TYPE_CHECKING`` are bound by the package's own
``typing`` import, so they belong to the bare surface too.) Only a fresh
interpreter shows a bare import as a consumer sees it.

The children are launched with ``-E -s`` — no ``PYTHON*`` variables, no user
site — so the environment decides nothing. What decides is the search path the
child builds itself: :func:`_import_from_copy` copies the trees into a
temporary root, runs the child from that root with ``-B`` (no bytecode cache),
and the child puts the copy's ``src`` directory first on ``sys.path`` before it
imports anything, then reports the search path it built and the file every
component of the module resolves to. The probe runs parentless from the copy, so
it is the copied package that answers, the way a consumer's installed copy sees
its own files. A child that forgot the path imports this worktree's editable
installation and fails the inside-the-copy assertions instead of passing
quietly — measured: without the path step, the mutation case reports a bound
``kit.encoding`` for a copy whose binding was removed. It is not full isolation —
the interpreter can still run a system ``sitecustomize`` — which is why the
import-weight checks read ``sys.modules`` after the import instead of trusting
the launch.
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

#: What binds ``kit.encoding`` inside the kit package, and the two shapes of it in
#: ``aioloxone/testing/__init__.py``: the explicit assignment (L.10b's fix) and
#: the module-left ``from . import encoding`` and ``name in fromlist`` forms.
#: The mutation case removes all three from a copy — this checkout is never
#: edited — and the measurement there must then report ``kit.encoding`` as gone.
BINDING_SOURCE: Final = "aioloxone/testing/__init__.py"
BINDING_LINE: Final = 'encoding = _importlib.import_module(f"{__name__}.encoding")\n'
BINDING_IMPORT: Final = "from . import encoding"
BINDING_FROM: Final = "    encoding,\n"

#: What the child prints besides the JSON: the search path it built and the file
#: the probe resolves to, so the parent can prove the answer came from the copy
#: and not from this worktree's installation.
_SEARCH_PATH_PREFIX: Final = "SEARCH-PATH "

#: What the child reports before its import under test, once the copy's ``src``
#: is on the search path: that path, then where each component of the module
#: would resolve. The parent compares both with the copy, so a child that fell
#: back to the installation fails here instead of measuring the wrong tree.
_WHERE: Final = f"""
import importlib.util
import json
import sys
print({_SEARCH_PATH_PREFIX!r} + json.dumps(sys.path))
parts = {{parts!r}}
print("RESOLVED " + json.dumps([importlib.util.find_spec(part).origin for part in parts]))
"""

#: What the child reports after its import under test: the ``aioloxone`` names
#: that ended up in ``sys.modules``.
_LOADED: Final = """
print("MODULES " + " ".join(sorted(name for name in sys.modules if name.startswith("aioloxone"))))
"""

#: What the surface measurement prints on the copy: the kit as a consumer's bare
#: import leaves it, through the probe that was imported from the copy.
_KIT_SURFACE: Final = f"""
import {PROBE_MODULE} as probe
import aioloxone.testing as kit
print(json.dumps(probe.surface(kit)))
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


def _install_tree(scratch: Path) -> Path:
    """Copy ``src`` and ``tests/fixtures`` into *scratch*; return the copied ``src``."""
    shutil.copytree(REPO_ROOT / "src", scratch / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(REPO_ROOT / "tests" / "fixtures", scratch / "tests" / "fixtures")
    return scratch / "src"


def _components(module: str) -> list[str]:
    """``aioloxone.testing.x`` → ``aioloxone``, ``aioloxone.testing``, …: what ``find_spec`` resolves first."""
    parts = module.split(".")
    return [".".join(parts[: count + 1]) for count in range(len(parts))]


def _search_path_first(source_dir: Path) -> str:
    """The child's first line: the copy's ``src`` goes first, whatever the installation put there."""
    return f"import sys\nsys.path.insert(0, {str(source_dir)!r})"


def _import_from_copy(module: str, *, scratch: Path, source_dir: Path, import_line: str) -> dict[str, Any]:
    """Import ``module`` from the copied tree in a fresh interpreter and return what it printed.

    *import_line* runs after the copy's ``src`` is first on the child's search
    path; *scratch* must hold a tree already installed by :func:`_install_tree`
    and *source_dir* is the ``src`` that call returned. The report carries the
    child's ``search_path``, the ``resolved`` origins of every component, the
    ``aioloxone`` names in its ``sys.modules`` and every JSON line the child
    printed after the import: the probe lives on the copy and reports there.
    """
    parts = _components(module)
    program = "\n".join(
        [
            _search_path_first(source_dir),
            _WHERE.format(parts=parts),
            import_line,
            _LOADED,
        ]
    )
    result = _run(["-B", "-c", program], cwd=scratch)
    assert result.returncode == 0, result.stderr
    report: dict[str, Any] = {"search_path": [], "resolved": set(), "modules": [], "json": []}
    for line in result.stdout.splitlines():
        if line.startswith(_SEARCH_PATH_PREFIX):
            report["search_path"] = list(json.loads(line.removeprefix(_SEARCH_PATH_PREFIX)))
        elif line.startswith("RESOLVED "):
            report["resolved"] = set(json.loads(line.removeprefix("RESOLVED ")))
        elif line.startswith("MODULES "):
            report["modules"] = line.removeprefix("MODULES ").split()
        elif line.startswith("{"):
            report["json"].append(json.loads(line))
    # The copy wins: it is first on the search path and every component resolves inside it.
    assert report["search_path"][0] == str(source_dir), (
        f"the child's first search-path entry is {report['search_path'][0]!r}, not the copy's src"
    )
    for part in parts:
        expected = source_dir / part.replace(".", "/")
        assert expected.is_dir() or expected.with_suffix(".py").is_file(), f"the copy has no {part}"
        in_copy = {str(expected / "__init__.py"), str(expected.with_suffix(".py"))}
        assert in_copy & report["resolved"], f"{part} does not resolve inside the copy: {sorted(report['resolved'])}"
    assert module in report["modules"], "the probe did not import the module it asks about"
    return report


def _kit_modules_loaded_by(module: str, scratch: Path) -> list[str]:
    """Import ``module`` from the copied tree and return the kit modules it loaded."""
    source_dir = _install_tree(scratch)
    report = _import_from_copy(module, scratch=scratch, source_dir=source_dir, import_line=f"import {module}")
    return sorted(name for name in report["modules"] if name == KIT_PREFIX or name.startswith(f"{KIT_PREFIX}."))


def _kit_measurement(scratch: Path, *, remove_binding: bool) -> dict[str, Any]:
    """Measure a bare kit import on the copy in *scratch*, optionally with every binding removed.

    A fresh interpreter imports the probe from the copy and prints what it
    measures there: the report speaks for the copy, not for the installation in
    this worktree. Only the copy is edited.
    """
    source_dir = _install_tree(scratch)
    if remove_binding:
        edited = source_dir / BINDING_SOURCE
        text = edited.read_text(encoding="utf-8")
        mutated = (
            text.replace(BINDING_LINE, "").replace(BINDING_IMPORT, "from . import corpus").replace(BINDING_FROM, "")
        )
        assert mutated != text, f"the copied {edited} has no line that binds kit.encoding"
        assert "encoding as _encoding" not in mutated
        assert "encoding = _encoding" not in mutated
        assert "\n    encoding,\n" not in mutated, f"the copied {edited} still lists the encoding submodule"
        edited.write_text(mutated, encoding="utf-8")
    printed = _import_from_copy(
        PROBE_MODULE,
        scratch=scratch,
        source_dir=source_dir,
        import_line=_KIT_SURFACE,
    )
    assert len(printed["json"]) == 1, f"the child printed {len(printed['json'])} JSON lines"
    measured: dict[str, Any] = printed["json"][0]
    return measured


def _manifest() -> dict[str, Any]:
    """Return the recorded ``main`` surface; the fixture must exist and carry the keys used below."""
    document: dict[str, Any] = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for key in ("all", "dirmods", "encoding", "encode_header", "allowed_additions"):
        assert key in document, f"{MANIFEST_PATH.name} has no {key!r}"
    assert isinstance(document["allowed_additions"], list), "allowed_additions must be a list"
    return document


def test_the_anonymiser_never_imports_the_test_kit(tmp_path: Path) -> None:
    """Finding m30: the anonymiser is a tool that needs bytes, not a fake Miniserver."""
    assert _kit_modules_loaded_by("aioloxone.anonymise", tmp_path) == []


def test_the_protocol_encoders_never_import_the_test_kit(tmp_path: Path) -> None:
    """The encoders moved to the sans-I/O core (``protocol/``) and stay free of the kit."""
    assert _kit_modules_loaded_by("aioloxone.protocol.encoding", tmp_path) == []


def test_a_bare_kit_import_binds_the_encoding_submodule(tmp_path: Path) -> None:
    """``kit.encoding.encode_header`` worked on ``main`` and must keep working (L.10b item 1)."""
    measured = _kit_measurement(tmp_path, remove_binding=False)
    manifest = _manifest()
    encoding = measured["encoding"]
    assert encoding is not None, "a bare `import aioloxone.testing as kit` left kit.encoding unbound"
    assert encoding["type"] == manifest["encoding"], f"kit.encoding is a {encoding['type']}"
    assert encoding["encode_header"] == manifest["encode_header"]


def test_the_surface_test_bites_on_the_copied_tree(tmp_path: Path) -> None:
    """The mutation that L.10b's review used: the same measurement, binding removed, must see it gone.

    The report comes from a fresh interpreter started on the copy with the
    copy's ``src`` first on its search path, so the editable installation in
    this worktree cannot answer for it: were the child importing from there,
    it would report a bound ``kit.encoding`` and this test would fail.
    """
    bound = _kit_measurement(tmp_path / "bound", remove_binding=False)
    assert bound["encoding"] is not None, "the unmutated copy already lost kit.encoding"
    mutated = _kit_measurement(tmp_path / "mutated", remove_binding=True)
    assert mutated["encoding"] is None, (
        f"removing {BINDING_LINE!r} from the copied __init__.py left kit.encoding {mutated['encoding']}"
    )


def test_a_bare_kit_import_resolves_every_published_name(tmp_path: Path) -> None:
    """Every entry of ``__all__`` resolves on the package, lazy harness names included."""
    measured = _kit_measurement(tmp_path, remove_binding=False)
    assert measured["all"] == _manifest()["all"]
    assert measured["names"] == sorted(measured["all"]), "a name of __all__ does not resolve on the package"


def test_the_kit_surface_is_what_main_exposed(tmp_path: Path) -> None:
    """The manifest recorded from ``main`` is the oracle: nothing lost, nothing gained unannounced."""
    measured = _kit_measurement(tmp_path, remove_binding=False)
    manifest = _manifest()
    assert measured["all"] == manifest["all"], "`aioloxone.testing.__all__` lost or reordered a name"
    assert measured["names"] == sorted(manifest["all"]), "a name main exposed does not resolve any more"
    lost = sorted(set(manifest["dirmods"]) - set(measured["dirmods"]))
    gained = sorted(set(measured["dirmods"]) - set(manifest["dirmods"]) - set(manifest["allowed_additions"]))
    assert lost == [], "the bare import exposes fewer names than main did"
    assert gained == [], "the bare import exposes names main did not"


def test_the_kit_still_binds_the_submodules_main_bound(tmp_path: Path) -> None:
    """``kit.corpus``, ``kit.replay``, ``kit.server``, ``kit.structures`` and ``kit.encoding`` stay bound."""
    measured = _kit_measurement(tmp_path, remove_binding=False)
    manifest = _manifest()
    bound = set(measured["dirmods"])
    recorded = set(manifest["dirmods"]) - set(manifest["all"])
    assert recorded, "the manifest lists no submodules; it was recorded wrongly"
    assert sorted(recorded - bound) == [], "a submodule the bare import used to bind is gone"
    assert "encoding" in bound


def test_the_probe_reads_this_repositorys_manifest() -> None:
    """The probe and this test read the same file, and an unreadable one is reported, not raised."""
    assert _surface_probe.MANIFEST_PATH == MANIFEST_PATH
    assert _surface_probe.manifest() == _manifest()


def test_the_probe_reports_a_missing_manifest(tmp_path: Path) -> None:
    """A manifest that is not there is reported with its path; the probe never raises for it."""
    missing = tmp_path / "no-such-manifest.json"
    error = _surface_probe.manifest(missing)
    assert isinstance(error, str)
    assert error.startswith("unreadable: "), error
    assert str(missing) in error, error
    assert not missing.exists()


def test_the_probe_reports_a_malformed_manifest(tmp_path: Path) -> None:
    """A manifest that is not JSON is reported with its path; the scratch file lives in *tmp_path*."""
    malformed = tmp_path / "no-such-document.json"
    malformed.write_text("{not json", encoding="utf-8")
    error = _surface_probe.manifest(malformed)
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
    fresh = _kit_measurement(tmp_path, remove_binding=False)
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


def test_the_probe_measures_the_kit_on_the_copy(tmp_path: Path) -> None:
    """Its whole report, from a fresh interpreter on the copy, is the manifest and the copy's kit."""
    source_dir = _install_tree(tmp_path)
    printed = _import_from_copy(
        PROBE_MODULE,
        scratch=tmp_path,
        source_dir=source_dir,
        import_line=f"import {PROBE_MODULE} as probe\nprint(json.dumps(probe.report()))",
    )
    assert len(printed["json"]) == 1, f"the child printed {len(printed['json'])} JSON lines"
    report = printed["json"][0]
    assert report["recorded"] == _manifest()
    assert "aioloxone.testing" in report["dirmods"]
    assert report["surface"]["all"] == _manifest()["all"]
    assert report["surface"]["encoding"] == {"type": "module", "encode_header": "encode_header"}


def test_the_probe_runs_as_a_script(tmp_path: Path) -> None:
    """Launched by path as ``__main__`` (what ``python -m`` does), it prints the report and exits 0."""
    printed = io.StringIO()
    with redirect_stdout(printed), pytest.raises(SystemExit) as exit_code:
        runpy.run_path(_surface_probe.__file__ or "", run_name="__main__")
    assert exit_code.value.code == 0
    document = json.loads(printed.getvalue())
    assert document["recorded"] == _manifest()
    assert document["surface"]["all"] == list(sys.modules["aioloxone.testing"].__all__)
