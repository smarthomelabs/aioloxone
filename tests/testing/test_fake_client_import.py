"""Importing the fake client adds no stack and no plugin (testing §12.2).

:class:`aioloxone.testing.FakeClient` is a test double, not a device: it must
add **nothing** to the import graph — no ``aiohttp``, no ``cryptography``, no
``pytest`` — so a consumer can patch it in without pulling the client's stack
along with it. The kit package itself still imports the wire fake eagerly (its
``FakeMiniserver`` is a published name, and serving sockets and crypto is what
that fake is), so the measurement is a **difference**: what a fresh interpreter
holds after importing the kit, and what it holds after also importing and
building the fake client. The second set may add nothing at all.

The measurement runs in a **fresh interpreter** (``-E -s``), because this suite
imports the kit before any test runs.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Final, cast

REPO_ROOT: Final = Path(__file__).resolve().parents[2]

#: What the fake client may not add: the transport's stack and the test runner's.
FORBIDDEN: Final[tuple[str, ...]] = ("aiohttp", "cryptography", "pytest")

_PROGRAM: Final = """
import json, sys
import aioloxone.testing  # the kit package: its own eager imports are the baseline
baseline = set(sys.modules)
from aioloxone.testing import FakeClient
client = FakeClient()
added = sorted(set(sys.modules) - baseline)
print(json.dumps({
    "added": added,
    "foreign": [name for name in added
                if not name.startswith("aioloxone")
                and name.split(".")[0] not in sys.stdlib_module_names],
    "pytest_loaded": sorted(name for name in sys.modules if name.split(".")[0] == "pytest"),
    "members": [name for name in ("connect", "structure", "command", "push", "close") if name in dir(client)],
}))
"""


def _fresh_import() -> dict[str, object]:
    """Import the kit and then the fake client in a child interpreter, and report the difference."""
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith(("PYTHON", "UV_", "VIRTUAL_ENV"))
    }
    completed = subprocess.run(
        [sys.executable, "-E", "-s", "-c", _PROGRAM],
        capture_output=True,
        text=True,
        check=True,
        cwd=str(REPO_ROOT),
        env=environment,
    )
    report: dict[str, object] = json.loads(completed.stdout)
    return report


def test_importing_the_fake_client_adds_no_transport_and_no_crypto() -> None:
    """§12.2: the module a core test patches in brings no module of its own."""
    report = _fresh_import()
    added = cast("list[str]", report["added"])
    forbidden = [name for name in added if name.split(".")[0] in FORBIDDEN]
    assert forbidden == [], f"building the fake client imported {forbidden}"
    # Everything else it touches is the library's own structure/control model or
    # the standard library: parsing a house is the parser's import, not a stack
    # of the fake's own.
    foreign = cast("list[str]", report["foreign"])
    assert foreign == [], f"the fake client imported a third-party module: {foreign}"
    assert report["members"] == ["connect", "structure", "command", "push", "close"]


def test_importing_the_fake_client_registers_no_pytest_plugin() -> None:
    """§1.2: the kit's plugin arrives through the entry point, never through this import."""
    report = _fresh_import()
    assert report["pytest_loaded"] == [], f"the kit import loaded pytest: {report['pytest_loaded']}"
