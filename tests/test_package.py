"""Package-level guarantees that stay forever, from WP-A.1 onwards.

1. The package imports, and ``__version__`` agrees with the distribution
   metadata and with ``pyproject.toml``.
2. ``py.typed`` ships inside the package (quality-scale strict-typing,
   research R7 §7.3).
3. Nothing under ``src/aioloxone`` imports ``homeassistant``: this is the
   protocol library, the integration lives elsewhere (AGENTS.md rule 3).
   Checked by AST so it works without Home Assistant installed.
4. The built artefacts carry a library and nothing else (finding L-16): no
   rework paperwork, no owner patches, no guards, no workflows, no agent
   configuration, and no file whose *name* the citation lint treats as a path
   hit. ``scripts/check_package_contents.py`` is the same check CI and the
   release run, so a failure here is a failure there.
"""

from __future__ import annotations

import ast
import importlib.metadata
import importlib.util
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from types import ModuleType

import pytest

SRC_AILOXONE = Path(__file__).resolve().parents[1] / "src" / "aioloxone"
PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_script(*parts: str) -> ModuleType:
    """Import a ``scripts/`` module by path, as ``test_check_coverage.py`` does."""
    path = REPO_ROOT.joinpath("scripts", *parts)
    name = parts[-1].removesuffix(".py")
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclass(slots=True) resolves lazily through sys.modules on 3.14+.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


contents = _load_script("check_package_contents.py")
citations = _load_script("provenance", "citations.py")


def test_version_matches_distribution_metadata() -> None:
    import aioloxone

    assert aioloxone.__version__ == importlib.metadata.version("aioloxone")


def test_version_matches_pyproject() -> None:
    import aioloxone

    pyproject = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    assert aioloxone.__version__ == pyproject["project"]["version"]


def test_py_typed_ships_inside_the_package() -> None:
    import importlib.resources

    assert (importlib.resources.files("aioloxone") / "py.typed").is_file()


def _homeassistant_imports(path: Path) -> list[int]:
    """Return the line numbers where *path* imports homeassistant."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    offenders: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            offenders.extend(node.lineno for alias in node.names if alias.name.split(".")[0] == "homeassistant")
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "homeassistant":
            offenders.append(node.lineno)
    return offenders


def test_no_module_under_src_imports_homeassistant() -> None:
    files = sorted(SRC_AILOXONE.rglob("*.py"))
    assert files, f"no Python files under {SRC_AILOXONE}"
    offenders = [(path, line) for path in files for line in _homeassistant_imports(path)]
    assert not offenders, f"homeassistant is forbidden in the library: {offenders}"


# --------------------------------------------------------------------------- #
# what the built artefacts carry (finding L-16)
# --------------------------------------------------------------------------- #


def _build(tmp_path: Path) -> tuple[Path, Path]:
    """Build sdist and wheel into *tmp_path* and return them.

    ``uv`` is the project's own build entry point (CI calls ``uv build``); a
    machine without it skips rather than passes, so the gate cannot go quiet.
    """
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is not installed, so the artefacts cannot be built here")
    built = subprocess.run(
        [uv, "build", "--out-dir", str(tmp_path)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert built.returncode == 0, built.stdout + built.stderr
    sdist = next(iter(sorted(tmp_path.glob("aioloxone-*.tar.gz"))), None)
    wheel = next(iter(sorted(tmp_path.glob("aioloxone-*.whl"))), None)
    assert sdist is not None, f"uv build produced no sdist: {built.stdout}"
    assert wheel is not None, f"uv build produced no wheel: {built.stdout}"
    return sdist, wheel


@pytest.mark.slow
def test_built_artefacts_carry_no_repository_process_files(tmp_path: Path) -> None:
    """The sdist ships a library: no paperwork, no patches, no guards, no workflows.

    Non-vacuous: remove the ``include`` list from
    ``[tool.hatch.build.targets.sdist]`` and this fails on the first offender
    (``docs/rework/``, ``.github/workflows/ci.yaml``, the owner patches).
    """
    sdist, wheel = _build(tmp_path)
    report = contents.check(tmp_path)
    assert not report.offenders, "the release carries repository files:\n" + "\n".join(report.offenders)
    assert len(report.listing) == 2, "both artefacts must be listed, so an empty scan cannot look like a pass"

    members = contents.archive_members(sdist)
    for prefix in contents.FORBIDDEN_PREFIXES:
        inside = [path for path in members if path == prefix or path.startswith(f"{prefix}/")]
        assert not inside, f"the sdist carries {prefix}/: {inside[:3]}"
    wheel_paths = contents.archive_members(wheel)
    assert not [path for path in wheel_paths if path.startswith("legacy/")], "the wheel ships legacy/"


@pytest.mark.slow
def test_sdist_still_ships_what_a_packager_needs(tmp_path: Path) -> None:
    """The other direction: the include list may not be satisfied by shipping nothing.

    A packager builds and tests from the sdist, so the library, its licence,
    the contract, the schemas and the library's own tests have to be in it.
    """
    sdist, _ = _build(tmp_path)
    members = set(contents.archive_members(sdist))
    for required in (
        "src/aioloxone/__init__.py",
        "src/aioloxone/py.typed",
        "README.md",
        "LICENSE",
        "NOTICE",
        "CHANGELOG.md",
        "docs/contract.md",
        "schema/contract-v1.json",
        "conftest.py",
    ):
        assert required in members, f"the sdist does not ship {required}"
    assert any(path.startswith("tests/") and path.endswith("test_package.py") for path in members)
    assert any(path.startswith("docs/spec/") for path in members), "the specifications are not shipped"


def test_content_gate_terms_are_the_citation_lint_terms() -> None:
    """A path hit is a *name* the citation lint flags: the two lists may not drift."""
    assert contents.FORBIDDEN_TERMS == citations.TERMS


def test_content_gate_exception_names_a_file_that_still_exists() -> None:
    """The single allowed path is the fixture RUN-R.3 wave 0 deletes.

    When that lane removes the fixture this test fails, which is the point: the
    exception has to be deleted with the file instead of outliving it.
    """
    assert set(contents.ALLOWED_UNTIL_R3) == {"tests/fixtures/structure/fork-synthetic.json"}
    for path in contents.ALLOWED_UNTIL_R3:
        assert (REPO_ROOT / path).is_file(), f"{path} is gone: drop it from ALLOWED_UNTIL_R3"
        assert contents.is_forbidden(path) is not None, f"{path} is not a term hit: why is it allowed?"
