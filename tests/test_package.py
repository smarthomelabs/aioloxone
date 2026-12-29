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
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

SRC_AILOXONE = Path(__file__).resolve().parents[1] / "src" / "aioloxone"
PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
REPO_ROOT = Path(__file__).resolve().parents[1]

#: The patch that takes ``tests/r3/`` out of the sdist. ``pyproject.toml`` is an
#: owner-only path, so while this is pending the archive still carries it.
SDIST_INPUTS_PATCH = REPO_ROOT / "docs" / "provenance" / "proposed-patches" / "61-p9-sdist-test-inputs.patch"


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


def _contents() -> ModuleType:
    """Load ``scripts/check_package_contents.py``: the release gate CI and the release run.

    ``scripts/`` is repository tooling and does not ship in the sdist (finding
    L-M9), so a packager running this suite from the extracted archive skips the
    artefact checks with a reason instead of failing on a missing file.
    """
    if not (REPO_ROOT / "scripts" / "check_package_contents.py").is_file():
        pytest.skip("scripts/ does not ship in the sdist: the content gate is repository tooling")
    return _load_script("check_package_contents.py")


def _citations() -> ModuleType:
    """Load ``scripts/provenance/citations.py``, the term list the gate mirrors."""
    if not (REPO_ROOT / "scripts" / "provenance" / "citations.py").is_file():
        pytest.skip("scripts/ does not ship in the sdist: the citation lint is repository tooling")
    return _load_script("provenance", "citations.py")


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

    ``_contents()`` runs before ``_build()``: a packager running this suite from
    an extracted archive has no ``scripts/`` to load (finding L-M9) and often no
    network to fetch a build backend with, so it must skip before ``uv build``
    tries to resolve ``hatchling`` (P.9b review, item 3).
    """
    contents = _contents()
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

    Skips before ``_build()`` off an archive for the same reason as the test above.
    """
    contents = _contents()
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


@pytest.mark.slow
def test_the_extracted_sdist_runs_its_own_tests(tmp_path: Path) -> None:
    """Finding L-M9: the archive a packager receives has to *run*, not just exist.

    ``ci.yaml``'s ``sdist`` job does this with ``uv sync`` and a full run; this is
    the local half, and it needs no network — the extracted tree's ``src`` goes on
    ``PYTHONPATH`` and the interpreter is the one running this test. Collection is
    the part that was broken (a shipped test imported ``tests/provenance/``, which
    does not ship), so collection is asserted over the whole archive, and one
    module is then run for real.

    The input list is ``pyproject.toml``, an owner-only path, so the fix arrives as
    ``61-p9-sdist-test-inputs.patch``. While that patch is pending the archive is
    what this branch builds and collection still fails on ``tests/r3`` — the state
    the patch removes, and the only reason this skips. A tree that carries the
    directory in its sdist without a pending patch fails here.

    Non-vacuous: drop ``/tests/r3`` from the ``exclude`` list (or make the skip
    sticky) and the run after the patch fails on ``tests/provenance/git_env.py``.
    """
    if not (REPO_ROOT / ".git").exists():
        pytest.skip("this is an extracted sdist, not a checkout: there is nothing to build and compare against")
    excludes = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["hatch"]["build"]["targets"]["sdist"][
        "exclude"
    ]
    if "/tests/r3" not in excludes:
        assert SDIST_INPUTS_PATCH.is_file(), (
            f"the sdist still carries tests/r3 ({excludes}) and no delivered patch removes it (L-M9)"
        )
        pytest.skip("owner patch 61 is not applied yet: the archive still carries tests/r3, which cannot start")
    sdist, _ = _build(tmp_path)
    extracted = tmp_path / "extracted"
    extracted.mkdir()
    with tarfile.open(sdist) as tar:
        tar.extractall(extracted, filter="data")
    root = next(iter(extracted.glob("aioloxone-*"))).resolve()

    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(root / "src"), env.get("PYTHONPATH")]))

    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--no-cov", "-p", "no:cacheprovider", *arguments],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )

    collected = run("--collect-only")
    assert collected.returncode == 0, collected.stdout + collected.stderr
    assert re.search(r"\b(\d{4,}) tests collected", collected.stdout), collected.stdout[-2000:]
    ran = run("tests/protocol/test_framing.py")
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert "passed" in ran.stdout, ran.stdout


def test_content_gate_terms_are_the_citation_lint_terms() -> None:
    """A path hit is a *name* the citation lint flags: the two lists may not drift."""
    assert _contents().FORBIDDEN_TERMS == _citations().TERMS


def _write_gate_archives(dist: Path, files: dict[str, bytes]) -> None:
    """Write the smallest archives that exercise the provenance gate."""
    sdist = dist / "aioloxone-0.0.0.tar.gz"
    with tarfile.open(sdist, "w:gz") as archive:
        for path, data in files.items():
            member = tarfile.TarInfo(f"aioloxone-0.0.0/{path}")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    wheel = dist / "aioloxone-0.0.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for path, data in files.items():
            archive.writestr(path, data)


@pytest.mark.parametrize(
    ("meta", "expected"),
    [
        (b'{"source":"synthetic"}', False),
        (b'{"source":"recorded"}', True),
        (b'{"source":"unknown"}', True),
        (b"not json", True),
        (None, True),
    ],
)
def test_package_gate_requires_synthetic_corpus_provenance(
    tmp_path: Path, meta: bytes | None, *, expected: bool
) -> None:
    """[P] Every shipped corpus entry declares synthetic provenance in the archive."""
    contents = _contents()
    files = {"tests/corpus/house-x/frames.jsonl": b"{}"}
    if meta is not None:
        files["tests/corpus/house-x/meta.json"] = meta
    _write_gate_archives(tmp_path, files)
    report = contents.check(tmp_path)
    assert bool(report.offenders) is expected
    if expected:
        for archive in tmp_path.iterdir():
            assert any(archive.name in item and "house-x" in item for item in report.offenders)


def test_package_gate_rejects_nested_recording(tmp_path: Path) -> None:
    """[P] A synthetic parent cannot vouch for a nested payload in either archive."""
    _write_gate_archives(
        tmp_path,
        {
            "tests/corpus/entry/meta.json": b'{"source":"synthetic"}',
            "tests/corpus/entry/frames.jsonl": b"{}",
            "tests/corpus/entry/local/meta.json": b'{"source":"recorded"}',
            "tests/corpus/entry/local/frames.jsonl": b"{}",
        },
    )
    report = _contents().check(tmp_path)
    for archive in tmp_path.iterdir():
        assert any(archive.name in item and "entry/local" in item for item in report.offenders)


def test_package_gate_checks_recorded_fixture_provenance(tmp_path: Path) -> None:
    """[P] Recorded fixtures cannot ship in either archive."""
    _write_gate_archives(
        tmp_path,
        {
            "tests/fixtures/recorded/cap-x/frames.jsonl": b"{}",
            "tests/fixtures/recorded/cap-x/meta.json": b'{"source":"recorded"}',
        },
    )
    report = _contents().check(tmp_path)
    for archive in tmp_path.iterdir():
        assert any(archive.name in item and "recorded/cap-x" in item for item in report.offenders)


def test_content_gate_has_no_exception_left() -> None:
    """RUN-R.3 wave 0 deleted the only allowed path, so the exception list is empty.

    A new entry is a new exception to the content gate: it needs its own reason
    in ``scripts/check_package_contents.py`` and a change to this test.
    """
    assert _contents().ALLOWED_UNTIL_R3 == {}
