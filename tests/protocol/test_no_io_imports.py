"""`protocol/` must stay sans-I/O (AGENTS.md rule 4): an AST walk, WP-A.3.

A test can check less than it looks: this one parses every module under
``src/aioloxone/protocol/`` and refuses imports of I/O libraries
(``asyncio``, ``aiohttp``, ``socket``, ``ssl``) *and* of any third-party
package outside ``cryptography``. ``datetime`` is allowed (pure calendar
arithmetic); the protocol code must still never read a wall clock — the
forbidden calls (``datetime.now()`` etc.) are checked here too.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

PROTOCOL_DIR = Path(__file__).resolve().parents[2] / "src" / "aioloxone" / "protocol"

#: Modules that do I/O or touch the network/files/clock, by top-level name.
IO_MODULES = {"asyncio", "aiohttp", "socket", "ssl", "select", "subprocess", "os", "pathlib"}

#: The only third-party package protocol code may use (decision D6).
ALLOWED_THIRD_PARTY = {"cryptography"}

#: Stdlib names that are pure computation and allowed explicitly
#: (``logging.getLogger`` alone has no side effect; the protocol modules
#: never configure handlers).
ALLOWED_STDLIB = {"struct", "uuid", "json", "re", "dataclasses", "enum", "typing", "datetime", "collections", "logging"}

#: Never read a clock in protocol code (pass the value in instead).
FORBIDDEN_CALLS = {
    ("datetime", "now"),
    ("datetime", "utcnow"),
    ("date", "today"),
    ("time", "time"),
    ("time", "monotonic"),
}


def _modules() -> list[Path]:
    files = sorted(PROTOCOL_DIR.rglob("*.py"))
    assert files, f"no modules found under {PROTOCOL_DIR}"
    return files


def _top_level(name: str) -> str:
    return name.split(".", maxsplit=1)[0]


def _is_relative(node: ast.ImportFrom) -> bool:
    return node.level > 0


def _check_import_name(path: Path, lineno: int, name: str) -> None:
    """One imported module name against the pureness rules."""
    top = _top_level(name)
    if top == "aioloxone":
        # absolute imports of pure siblings (errors, contract, ...) are fine
        # (ruff TID252 wants them); the I/O layer is not (AGENTS.md rule 4).
        if top in IO_MODULES or name.startswith("aioloxone.transport"):
            pytest.fail(f"{path.name}:{lineno}: protocol/ must not import the I/O layer {name!r}")
        return
    if top in IO_MODULES:
        pytest.fail(f"{path.name}:{lineno}: protocol/ must not import {name!r} (AGENTS.md rule 4)")
    if top in ALLOWED_THIRD_PARTY:
        return
    if top not in ALLOWED_STDLIB and not _is_known_stdlib(top):
        pytest.fail(f"{path.name}:{lineno}: {name!r} is neither stdlib-pure nor cryptography")


@pytest.mark.parametrize("path", _modules(), ids=lambda p: p.name)
def test_protocol_modules_import_only_pure_things(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if _is_relative(node):
                continue
            names = [node.module or ""]
        else:
            continue
        for name in names:
            _check_import_name(path, node.lineno, name)


def _is_known_stdlib(top: str) -> bool:
    import sys

    name = f"{top}"
    return name in sys.stdlib_module_names


@pytest.mark.parametrize("path", _modules(), ids=lambda p: p.name)
def test_protocol_modules_never_read_a_clock(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name)
            and (func.value.id, func.attr) in FORBIDDEN_CALLS
        ):
            pytest.fail(f"{path.name}:{node.lineno}: protocol/ must not read the clock ({func.value.id}.{func.attr}())")
