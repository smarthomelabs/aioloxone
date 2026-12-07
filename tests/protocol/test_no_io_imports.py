"""The sans-I/O contract of this package, enforced on the source (§1.4, §10.1, §10.2).

``AGENTS.md`` rule 4 and ``docs/spec/protocol.md`` §1.4 say the same thing from
two directions: ``src/aioloxone/protocol/`` may not touch the outside world, and
§10.1 adds that it may not even *report* — diagnostics come back as values for
the transport to log. A rule that is only written down is not a rule, so this
module checks the lane's own source four ways, and pins the values of
``const.py`` on top of that:

* **imports** — no forbidden module is imported, directly;
* **transitive imports** — a subprocess re-imports every lane module with the
  forbidden names made unimportable, so an indirect path through another
  ``aioloxone`` module fails too;
* **clocks and logs** — no clock call and no logging call anywhere in the
  package, even through ``datetime``/``logging`` aliases;
* **shape** — nothing in the package is a coroutine: an ``async def`` here would
  mean the layer is waiting on something;
* **values** — the numbers of ``const.py``, pinned here because the WP-R.3 row
  names no ``test_const.py``: a spec-stated constant that only a docstring pins
  can be edited in place without a single test failing (round 2, item 7). Moving
  these cases to a file of their own is a one-commit follow-up for whoever owns
  the test row.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

from aioloxone.protocol import const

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


def _imported_names(tree: ast.Module, *, package: str = "aioloxone.protocol") -> list[str]:
    """Every module name imported by a tree, including ``from x import y`` forms.

    A relative import is resolved against *package*, the package the tree's
    file lives in: ``from .. import testing`` in a protocol module is
    ``aioloxone.testing``, and ``from .tables import x`` is
    ``aioloxone.protocol.tables``. A ``from . import a, b`` brings in the
    submodules ``a`` and ``b``, so each name of its ``fromlist`` counts too —
    that is the form that binds a forbidden package under another name.
    """
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                # Python's rule: level 1 is the package itself, each further
                # dot drops one trailing component (review L.10c item 1).
                parts = package.split(".")
                if node.level - 1 >= len(parts):
                    msg = f"relative import beyond the top-level package from {package}"
                    raise ValueError(msg)
                anchor = ".".join(parts[: len(parts) - (node.level - 1)])
                module = f"{anchor}.{node.module}" if node.module else anchor
                names.append(module)
                if not node.module:
                    names.extend(f"{module}.{alias.name}" for alias in node.names if alias.name != "*")
            elif node.module:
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


def test_the_frame_encoders_import_only_the_standard_library_and_the_protocol() -> None:
    """``encoding.py`` is sans-I/O too: stdlib modules and the protocol's own, nothing else.

    ``encoding.py`` was moved here from the test kit by WP-L.10 (review P.0 m30)
    and is not in the WP-R.3 row, so the clock, logger, coroutine and
    environment tests above never see it. The move exists so importing it pulls
    in nothing but the standard library and the protocol core — in particular
    no part of ``aioloxone.testing`` — and this asserts exactly that: every
    import is a stdlib module, ``__future__`` or under ``aioloxone.protocol``.
    The set of stdlib names comes from the interpreter itself, so a newly
    added module cannot pass by accident, but that alone would let the very
    modules the lane forbids through in stdlib spelling — ``socket``,
    ``asyncio``, ``os``: §1.4 bans them whatever the module's job — so
    :data:`FORBIDDEN_ROOTS` applies here as it does to the lane's own files.
    Relative imports are resolved against ``aioloxone.protocol`` first, so a
    ``from .. import testing`` cannot hide behind an empty ``module`` field.
    """
    forbidden, outside = _encoder_violations(_tree(PROTOCOL_DIR / "encoding.py"))
    assert forbidden == [], f"encoding.py imports modules §1.4 forbids: {forbidden}"
    assert outside == [], f"encoding.py imports from outside the protocol: {outside}"


def _encoder_violations(tree: ast.Module) -> tuple[list[str], list[str]]:
    """The encoder guard: ``(forbidden-root imports, imports outside stdlib and the protocol)``."""
    allowed_lane = frozenset({"__future__"}) | frozenset(sys.stdlib_module_names)
    imported = _imported_names(tree, package="aioloxone.protocol")
    forbidden = sorted(name for name in imported if name.split(".")[0] in FORBIDDEN_ROOTS)
    outside = sorted(
        name
        for name in imported
        if name.split(".")[0] not in allowed_lane
        and name != "aioloxone.protocol"
        and not name.startswith("aioloxone.protocol.")
    )
    return forbidden, outside


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("from .. import testing\n", ["aioloxone", "aioloxone.testing"]),
        ("from ..testing import server\n", ["aioloxone.testing"]),
        ("from . import tables\n", ["aioloxone.protocol", "aioloxone.protocol.tables"]),
        ("from .tables import x\n", ["aioloxone.protocol.tables"]),
    ],
)
def test_relative_imports_resolve_by_pythons_rule(source: str, expected: list[str]) -> None:
    """Review L.10c item 1: level 2 from ``aioloxone.protocol`` is ``aioloxone``, not the protocol itself."""
    assert _imported_names(ast.parse(source), package="aioloxone.protocol") == expected


def test_the_encoder_guard_rejects_a_forbidden_stdlib_module() -> None:
    """Review L.10c item 1: ``import socket`` is stdlib, and §1.4 still forbids it."""
    forbidden, _ = _encoder_violations(ast.parse("import socket\n"))
    assert forbidden == ["socket"]


def test_the_encoder_guard_rejects_the_test_kit_through_a_relative_import() -> None:
    """Review L.10c item 1: ``from .. import testing`` reaches ``aioloxone.testing``."""
    _, outside = _encoder_violations(ast.parse("from .. import testing\n"))
    assert "aioloxone.testing" in outside


# ---------------------------------------------------------------------------
# ``const.py``: every value the spec states, pinned as a value
# ---------------------------------------------------------------------------

#: The worked example of D v16 p. 30, quoted by ``docs/spec/auth.md`` §4.1. An
#: example is not an identity: ``auth.md`` §4.3 requires the client identity to
#: be generated and never inherited, and the Miniserver looks tokens up per
#: client id — a shipped example would be one shared token-store key.
DOCUMENTED_EXAMPLE_UUID: Final = "098802e1-02b4-603c-ffffeee000d80cfd"

#: ``(name, value, citation)`` — the rows of ``auth.md`` §10's constant table,
#: plus the key, IV and salt lengths of that spec's §2.1 and §5.1.
AUTH_CONSTANTS: Final = (
    ("AES_KEY_SIZE", 32, "auth.md §2.1: a fresh AES-256 key, 32 bytes"),
    ("IV_BYTES", 16, "auth.md §2.1 [D v16 p. 27]"),
    ("SALT_BYTES", 2, "auth.md §5.1: a 2-byte salt printed as 4 hex digits"),
    ("SALT_MAX_USE_COUNT", 100, "auth.md §5.2 step 3; §10 row SALT_MAX_COMMANDS"),
    ("SALT_MAX_AGE_SECONDS", 3600, "auth.md §5.2 step 2; §10 row (1 h)"),
    ("SECURED_COMMAND_TIMEOUT", 30, "auth.md §6.4; §10 row; transport.md §5.3"),
    ("TOKEN_PERMISSION", 4, "auth.md §4.2 (owner decision D7); §10 row"),
    ("MAX_REFRESH_DELAY", 86400, "auth.md §4.6; §10 row TOKEN_REFRESH_MAX_DELAY (1 day)"),
    ("TOKEN_REFRESH_MAX_FAILURES", 3, "auth.md §4.6 and the §4.10 row; §10 row"),
)


@pytest.mark.parametrize(("name", "value", "citation"), AUTH_CONSTANTS)
def test_the_auth_constants_hold_the_values_the_spec_states(name: str, value: int, citation: str) -> None:
    """A changed number in ``const.py`` fails here, before it fails in a field report (§10.5)."""
    assert getattr(const, name) == value, citation


def test_the_firmware_floor_is_version_parts_not_a_display_string() -> None:
    """``auth.md`` §4.9 puts the JSON Web Token floor at 10.2 (CG-G10-11: kept, deprecated, unused).

    This library states firmware versions as tuples of integers — that is the
    shape every floor and comparison in the structure layer takes — so the
    constant carries ``(10, 2)``, which a comparator can consume, and not a
    string it cannot (WP-R.3 round 2, item 8).
    """
    floor = const.JSON_WEB_MIN_FIRMWARE
    assert isinstance(floor, tuple)
    assert all(isinstance(part, int) and not isinstance(part, bool) for part in floor)
    assert floor == (10, 2)


def test_the_token_reuse_guard_still_carries_the_lane_stub_placeholder() -> None:
    """**BLOCKED-const-1**: no allowed input states this number, so the placeholder stands.

    The type is the snapshot's (``int``); the value ``0`` is the **lane-stub
    placeholder** this repository was built with — the value is not in the spec.
    It is not a measured tolerance and not a decision that the guard reads as
    off; the open check is ``LIVE-CHECKS.md`` **LC-F.7-1** and the number belongs
    to ``auth.md`` §7.x. If this test fails, someone chose a tolerance — which is
    the auth lane's or the owner's call, not this one's.
    """
    assert isinstance(const.TOKEN_REUSE_MIN_SECONDS, int)
    assert const.TOKEN_REUSE_MIN_SECONDS == 0


def test_the_client_identity_is_generated_and_is_not_the_documents_example() -> None:
    """``auth.md`` §4.3: the client identity is generated, never inherited (§4.1 prints it).

    Three things are pinned: the value differs from the document's worked
    example, it is 128 bits of lower-case hex, and it is printed in Loxone's
    **8-4-4-16** form — three dashes, the last group 16 digits with none — which
    is not the RFC 4122 8-4-4-4-12 spelling a generic stringifier produces.
    """
    identity = const.CLIENT_UUID
    assert identity != DOCUMENTED_EXAMPLE_UUID
    assert re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{16}", identity), identity
    assert identity.count("-") == 3
    assert len(identity) == 35
    assert len(identity.replace("-", "")) == 128 // 4


def test_the_auth_word_set_is_one_object_shared_with_the_parser() -> None:
    """§10.5: the §6.9 word set exists once — the parser and the auth machine bind the same object."""
    from aioloxone.protocol import ll

    assert const.LL_AUTH_COMMAND_WORDS is ll.AUTH_COMMANDS
