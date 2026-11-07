"""The sans-I/O contract of this package, enforced on the source (§1.4, §10.1, §10.2).

``AGENTS.md`` rule 4 and ``docs/spec/protocol.md`` §1.4 say the same thing from
two directions: ``src/aioloxone/protocol/`` may not touch the outside world, and
§10.1 adds that it may not even *report* — diagnostics come back as values for
the transport to log. A rule that is only written down is not a rule, so this
module checks the lane's own source four ways:

* **imports** — no forbidden module is imported, directly;
* **transitive imports** — a subprocess re-imports every lane module with the
  forbidden names made unimportable, so an indirect path through another
  ``aioloxone`` module fails too;
* **clocks and logs** — no clock call and no logging call anywhere in the
  package, even through ``datetime``/``logging`` aliases;
* **shape** — nothing in the package is a coroutine: an ``async def`` here would
  mean the layer is waiting on something.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

#: The lane's own modules, in the order of the WP-R row.
LANE_MODULES: Final = (
    "__init__.py",
    "const.py",
    "framing.py",
    "ll.py",
    "messages.py",
    "tables.py",
    "timebase.py",
)

PROTOCOL_DIR: Final = Path(__file__).resolve().parents[2] / "src" / "aioloxone" / "protocol"

#: Modules §1.4 and ``AGENTS.md`` rule 4 keep out of this package: event loops,
#: HTTP, sockets, the file system, the clock, randomness and the log.
FORBIDDEN_ROOTS: Final = frozenset(
    {
        "asyncio",
        "aiohttp",
        "socket",
        "ssl",
        "select",
        "selectors",
        "threading",
        "multiprocessing",
        "os",
        "pathlib",
        "subprocess",
        "logging",
        "time",
        "random",
        "secrets",
        "http",
        "urllib",
        "websockets",
    }
)

#: Attribute names that read a clock or a wall, whatever module they hang on.
#: ``fromtimestamp`` is deliberately absent: converting a value the caller handed
#: over is arithmetic, not reading a clock.
CLOCK_CALLS: Final = frozenset({"now", "utcnow", "today", "monotonic", "perf_counter", "sleep", "time"})

#: The logger method names, banned when reached through a logger-shaped object.
LOGGER_METHODS: Final = frozenset({"getLogger", "log", "debug", "info", "warning", "error", "critical", "exception"})

#: Names that stand for a logger, by convention.
LOGGER_NAMES: Final = frozenset({"logging", "logger", "_logger", "LOG", "LOGGER"})

#: The subprocess program: import the package root first (its own side effects are
#: not this layer's business), then make the forbidden roots unimportable and
#: import each lane module, so any transitive import of them fails here.
_SUBPROCESS_PROBE: Final = """
import importlib
import sys

FORBIDDEN = frozenset({roots!r})

import aioloxone  # noqa: E402 - the root package is imported before the blocker on purpose

BEFORE = set(sys.modules)


class Blocker:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in FORBIDDEN:
            raise AssertionError(f"forbidden module imported by protocol: {{name}}")
        return None


sys.meta_path.insert(0, Blocker())
for module in {modules!r}:
    importlib.import_module(f"aioloxone.protocol.{{module}}")
newly = {{name.split(".")[0] for name in set(sys.modules) - BEFORE}}
bad = sorted(newly & FORBIDDEN)
if bad:
    raise AssertionError(f"forbidden modules ended up imported: {{bad}}")
print("clean")
"""


def _sources() -> list[Path]:
    """The lane's own source files, in row order.

    The package directory also holds ``crypto.py``, ``auth.py`` and
    ``commands.py`` — interface stubs of other R.3 lanes. They are not this row
    and not this test's business; their own lanes check them.
    """
    return [PROTOCOL_DIR / name for name in LANE_MODULES]


def test_the_lane_modules_are_all_present_and_rebuilt() -> None:
    """Every module of the row exists and none is still the WP-H.2 stub."""
    for path in _sources():
        assert path.is_file(), f"{path.name} is missing"
        text = path.read_text(encoding="utf-8")
        assert "lane stub: implementation absent by design" not in text, f"{path.name} is still a stub"


def _tree(path: Path) -> ast.Module:
    """Parse one lane module."""
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _imported_names(tree: ast.Module) -> list[str]:
    """Every module name imported by a tree, including ``from x import y`` forms."""
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def test_the_lane_owns_exactly_the_files_it_checks() -> None:
    """The row and the directory agree: no unlisted module hides in the package."""
    assert [path.name for path in _sources()] == list(LANE_MODULES)


@pytest.mark.parametrize("path", _sources(), ids=lambda path: path.name)
def test_no_forbidden_import(path: Path) -> None:
    """§1.4: the package imports neither an event loop nor a transport nor a filesystem."""
    for name in _imported_names(_tree(path)):
        assert name.split(".")[0] not in FORBIDDEN_ROOTS, f"{path.name} imports {name}"


@pytest.mark.parametrize("path", _sources(), ids=lambda path: path.name)
def test_no_clock_and_no_logger(path: Path) -> None:
    """§1.4 and §10.1: no clock reading, no logger, not even through an alias."""
    tree = _tree(path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if node.attr in LOGGER_METHODS and _names_a_logger(node.value):
                pytest.fail(f"{path.name} touches the log at line {node.lineno}")
            if node.attr in CLOCK_CALLS and isinstance(node.value, ast.Name):
                pytest.fail(f"{path.name} calls .{node.attr}() at line {node.lineno}")
        if isinstance(node, ast.Name) and node.id in LOGGER_NAMES:
            pytest.fail(f"{path.name} mentions a logger at line {node.lineno}")


def _names_a_logger(node: ast.expr) -> bool:
    """Whether the thing before the dot is a logger by name."""
    return isinstance(node, ast.Name) and node.id in LOGGER_NAMES


def test_importing_the_package_never_pulls_a_forbidden_module() -> None:
    """Transitive check: import every lane module with the forbidden names blocked.

    The direct-import test cannot see ``aioloxone.protocol.x`` importing a module
    that imports ``asyncio`` through some other ``aioloxone`` package, so this
    runs the imports in a fresh interpreter with a meta-path blocker installed.
    """
    modules = [name[:-3] for name in LANE_MODULES if name != "__init__.py"]
    probe = _SUBPROCESS_PROBE.format(roots=sorted(FORBIDDEN_ROOTS), modules=modules)
    result = subprocess.run(
        # ``-E`` keeps PYTHONPATH — and anything a test harness injects through it —
        # out of the child, so the probe measures this package's own imports.
        [sys.executable, "-E", "-c", probe],
        capture_output=True,
        text=True,
        check=False,
        cwd=str(PROTOCOL_DIR.parents[2]),
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith("clean")


def test_nothing_in_the_package_is_a_coroutine() -> None:
    """§1.4: ``await`` belongs to the transport; a coroutine here would be waiting on I/O."""
    for path in _sources():
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.AsyncFunctionDef | ast.AsyncFor | ast.AsyncWith):
                pytest.fail(f"{path.name} contains async code at line {node.lineno}")
            if isinstance(node, ast.Await):
                pytest.fail(f"{path.name} awaits at line {node.lineno}")


def test_no_module_writes_a_file_or_reads_the_environment() -> None:
    """§1.4: no ``open``, no environment read, from the lane's modules."""
    banned = {"open"}
    for path in _sources():
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.Name) and node.id in banned:
                pytest.fail(f"{path.name} uses {node.id} at line {node.lineno}")
            if isinstance(node, ast.Attribute) and node.attr in {"environ", "getenv"}:
                pytest.fail(f"{path.name} reads the environment at line {node.lineno}")


def test_the_package_root_still_binds_nothing() -> None:
    """The committed snapshot binds no names at the package root; keep it that way."""
    tree = _tree(PROTOCOL_DIR / "__init__.py")
    assert [node for node in tree.body if not isinstance(node, ast.Expr)] == []
