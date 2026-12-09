"""Importing the fake client adds no stack and no plugin (testing §12.2).

:class:`aioloxone.testing.FakeClient` is a test double, not a device: building
one must add **nothing** to the import graph — no ``aiohttp``, no
``cryptography``, no ``pytest``. The kit package itself still imports the wire
fake eagerly (its ``FakeMiniserver`` is a published name, and serving sockets
and crypto is what that fake is), so the purity is measured twice:

* in a **copy of the source tree whose kit ``__init__.py`` imports only the
  fake client**, so the module's own import graph is what the child loads. This
  checkout is never edited: the copy is a throwaway under ``tmp_path``, the
  technique ``tests/test_import_weight.py`` uses for the ``kit.encoding``
  binding;
* in the real tree, where importing and building the fake may add no module at
  all beyond the kit's own eager imports.

Both measurements run in a **fresh interpreter** (``-E -s``), because this
suite imports the kit before any test runs.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final, cast

import pytest

REPO_ROOT: Final = Path(__file__).resolve().parents[2]

#: What the fake client may not import: the transport's stack and the test runner's.
FORBIDDEN: Final[tuple[str, ...]] = ("aiohttp", "cryptography", "pytest")

#: The bare kit package the copy gets: the fake client and nothing else.
BARE_INIT: Final = '"""A kit that imports the fake client only (test copy)."""\n\nfrom .client import FakeClient\n'

#: What the child reports: the forbidden modules it holds, every module it added
#: to the interpreter's baseline, the non-stdlib, non-library modules among those,
#: the tree the ``aioloxone`` package was imported from and the fake's own
#: members. The baseline is taken before the import under test, so *added* is
#: exactly that import's graph, and ``origin`` says which tree it measured — the
#: real-tree child reaches ``aioloxone`` through the venv's editable install, so
#: without it the test could measure a different checkout and still pass.
_REPORT: Final = """
added = sorted(set(sys.modules) - baseline)
print(json.dumps({
    "loaded": sorted(name for name in sys.modules
                     if name.split(".")[0] in {"aiohttp", "cryptography", "pytest"}
                     or name.startswith("aioloxone.transport")),
    "added": added,
    "foreign": [name for name in added
                if not name.startswith("aioloxone")
                and name.split(".")[0] not in sys.stdlib_module_names],
    "origin": sys.modules["aioloxone"].__file__,
    "members": [name for name in ("connect", "structure", "command", "push", "close") if name in dir(client)],
}))
"""

#: The bare-copy child: its kit package imports the fake client and nothing else.
_PROGRAM_BARE: Final = f"""
import json, sys
baseline = set(sys.modules)
from aioloxone.testing import FakeClient
client = FakeClient()
{_REPORT}"""

#: The real-tree child: the kit's own eager imports are the baseline, because the
#: wire fake a published kit name is loaded by the package itself. It imports the
#: fake and does not build one: building parses a structure, and the structure
#: model is the parser's import, not the fake's (the bare-copy case above covers
#: the build).
_PROGRAM_KIT: Final = f"""
import json, sys
import aioloxone.testing
baseline = set(sys.modules)
from aioloxone.testing import FakeClient
client = FakeClient
{_REPORT}"""


def _child(program: str, *, root: Path) -> dict[str, object]:
    """Run *program* in a fresh interpreter rooted at *root* and parse its one JSON line."""
    environment = {key: value for key, value in os.environ.items() if not key.startswith(("PYTHON", "UV_"))}
    completed = subprocess.run(
        [sys.executable, "-E", "-s", "-c", program],
        capture_output=True,
        text=True,
        check=True,
        cwd=str(root),
        env=environment,
    )
    report: dict[str, object] = json.loads(completed.stdout)
    return report


def _bare_kit_copy(scratch: Path) -> Path:
    """Copy ``src`` into *scratch* with a kit ``__init__.py`` that imports only the fake client."""
    tree = scratch / "src"
    shutil.copytree(REPO_ROOT / "src", tree, ignore=shutil.ignore_patterns("__pycache__"))
    (tree / "aioloxone" / "testing" / "__init__.py").write_text(BARE_INIT, encoding="utf-8")
    return tree


def test_the_fake_clients_own_import_graph_is_weightless(tmp_path: Path) -> None:
    """§12.2: the module a core test patches in needs neither the transport nor the crypto backend."""
    tree = _bare_kit_copy(tmp_path)
    program = f"import sys\nsys.path.insert(0, {str(tree)!r})\n{_PROGRAM_BARE}"
    report = _child(program, root=tmp_path)
    origin = Path(str(report["origin"])).resolve()
    assert origin.is_relative_to(tree.resolve()), f"the child measured {origin}, not the copy"
    assert report["loaded"] == [], f"the fake client's import graph holds {report['loaded']}"
    assert report["foreign"] == [], f"the fake client imported a third-party module: {report['foreign']}"
    assert report["members"] == ["connect", "structure", "command", "push", "close"]


def test_importing_the_fake_adds_nothing_to_the_kit_import() -> None:
    """§12.2: the kit's own eager imports are the baseline; the fake adds no module on top.

    The child reaches ``aioloxone`` through this checkout's editable install, so
    the run also asserts *which* tree it measured: without that, the copy test
    below could pass while this one measured another checkout. The assertion is
    waived only where the question has no answer to give — in an extracted
    sdist, where a packager may have another ``aioloxone`` installed and this
    tree is not a checkout to measure against (finding L-M9). In a checkout a
    shadowing install fails here instead of skipping (P.9b review, item 5). The
    paths are compared resolved, because this tree is often reached through one.
    """
    report = _child(_PROGRAM_KIT, root=REPO_ROOT)
    origin = Path(str(report["origin"])).resolve()
    if not (REPO_ROOT / ".git").exists():
        pytest.skip(f"this is an extracted sdist, not a checkout: installed aioloxone is {origin}")
    assert origin.is_relative_to((REPO_ROOT / "src").resolve()), f"the child measured {origin}, not this tree"
    assert report["added"] == [], f"importing the fake client added {report['added']}"
    assert report["members"] == ["connect", "structure", "command", "push", "close"]


def test_importing_the_fake_client_registers_no_pytest_plugin() -> None:
    """§1.2: importing the kit pulls in no pytest module at all.

    The plugin reaches a run only where a consumer opts in by naming the
    module (§7.1: ``pytest_plugins = ["aioloxone.testing.pytest_plugin"]``);
    there is no ``pytest11`` entry point any more.
    """
    report = _child(_PROGRAM_KIT, root=REPO_ROOT)
    assert not any(name.split(".")[0] == "pytest" for name in cast("list[str]", report["added"]))
    assert not any(name.startswith("pytest") for name in cast("list[str]", report["loaded"]))
