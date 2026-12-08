"""The public surface a consumer imports: one way in, and nothing missing (WP-P.8).

Finding M16 in the core review: the integration reached into twenty modules,
found four names that were not in their module's ``__all__``, and had to import
the client and its companions from submodules because the root did not export
them. This module pins the answer.

``tests/fixtures/integration-imports.txt`` is the evidence: every
``from aioloxone... import ...`` statement of the integration
(``ha-loxone-miniserver``, its ``integration/`` and ``custom/overlay/`` trees),
read once and written down. The integration itself is never imported — this
repository does not depend on it — so a name it needs and the library stops
exporting is caught here rather than in the consumer's CI.
"""

from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

import pytest

import aioloxone

#: The one fixture: ``<module>: <name> <name> ...``, comments with ``#``.
IMPORTS_FILE = Path(__file__).resolve().parents[1] / "fixtures" / "integration-imports.txt"


def integration_imports() -> dict[str, frozenset[str]]:
    """Return ``{module: names}`` for every aioloxone name the integration imports."""
    found: dict[str, frozenset[str]] = {}
    for line in IMPORTS_FILE.read_text(encoding="utf-8").splitlines():
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        module, _, names = entry.partition(":")
        found[module.strip()] = frozenset(names.split())
    return found


def test_the_fixture_names_the_module_it_was_read_from() -> None:
    """Evidence has a source, and an empty fixture would make every check vacuous."""
    header = IMPORTS_FILE.read_text(encoding="utf-8")
    assert "ha-loxone-miniserver" in header
    assert "integration/" in header
    assert "custom/overlay/" in header
    imports = integration_imports()
    assert imports, "the fixture must list the imports"
    assert sum(len(names) for names in imports.values()) > 100, "a stub list proves nothing"


def test_every_name_the_integration_imports_is_in_its_module_all() -> None:
    """M16's test: an imported name is an exported name, in the module it names."""
    missing: dict[str, list[str]] = {}
    for module_name, names in integration_imports().items():
        module = importlib.import_module(module_name)
        exported = set(getattr(module, "__all__", ()))
        absent = sorted(name for name in names if not hasattr(module, name))
        omitted = sorted(name for name in names - exported if hasattr(module, name))
        if absent or omitted:
            missing[module_name] = [*absent, *omitted]
    assert not missing, f"the integration imports what this module does not export: {missing}"


def test_every_name_the_integration_imports_from_the_root_is_a_root_export() -> None:
    """The root is one import: what is imported from it is in ``aioloxone.__all__``."""
    from_the_root = integration_imports()["aioloxone"]
    assert from_the_root <= set(aioloxone.__all__), sorted(from_the_root - set(aioloxone.__all__))


@pytest.mark.parametrize(
    "name",
    ["MiniserverClient", "ApiKeyInfo", "AuthFailureLedger", "probe", "validate_command_path"],
)
def test_the_client_and_its_companions_are_imported_from_the_root(name: str) -> None:
    """WP-P.8: the five names M16 asks for, reachable without a submodule path."""
    assert name in aioloxone.__all__
    assert getattr(aioloxone, name) is getattr(importlib.import_module(getattr(aioloxone, name).__module__), name)


def test_every_root_export_resolves() -> None:
    """``__all__`` is not a wish list: every name in it is an attribute of the root."""
    missing = sorted(name for name in aioloxone.__all__ if not hasattr(aioloxone, name))
    assert not missing, f"declared but absent: {missing}"


def test_the_root_lists_each_name_once() -> None:
    """A duplicated name in ``__all__`` is two spellings of one export."""
    assert len(aioloxone.__all__) == len(set(aioloxone.__all__))


def test_importing_the_root_loads_no_cryptography() -> None:
    """The deferral's measured claim: `import aioloxone` stays light (WP-P.8b).

    ``validate_command_path`` lives in ``aioloxone.protocol.commands``, which
    imports ``protocol.crypto``; imported eagerly at the root it put
    ``cryptography`` into every ``import aioloxone`` for a consumer that only
    wanted a contract type. A fresh interpreter is the only place the answer is
    visible — this process imported both long ago — so the check is a child, as
    ``tests/test_import_weight.py`` does it. The child then imports the name the
    way a consumer does, which must still work on first attribute access.
    """
    program = """
import sys
import aioloxone
print('LOADED ' + str('cryptography' in sys.modules))
from aioloxone import validate_command_path
print('CALLED ' + validate_command_path('on'))
"""
    built = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "-c", program],
        capture_output=True,
        text=True,
        check=True,
    )
    loaded, called = built.stdout.splitlines()
    assert loaded == "LOADED False", "import aioloxone must not load cryptography"
    assert called == "CALLED on", "the deferred name still resolves on first use"
