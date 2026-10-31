"""Package-level guarantees that stay forever, from WP-A.1 onwards.

1. The package imports, and ``__version__`` agrees with the distribution
   metadata and with ``pyproject.toml``.
2. ``py.typed`` ships inside the package (quality-scale strict-typing,
   research R7 §7.3).
3. Nothing under ``src/aioloxone`` imports ``homeassistant``: this is the
   protocol library, the integration lives elsewhere (AGENTS.md rule 3).
   Checked by AST so it works without Home Assistant installed.
"""

from __future__ import annotations

import ast
import importlib.metadata
import tomllib
from pathlib import Path

SRC_AILOXONE = Path(__file__).resolve().parents[1] / "src" / "aioloxone"
PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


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
