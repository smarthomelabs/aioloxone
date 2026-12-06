"""What importing a module must *not* drag in (review P.0, finding m30).

``aioloxone.anonymise`` and ``aioloxone.protocol.encoding`` are two sides of
the anonymiser's frame rewrite: it decodes a recorded frame with the protocol
table decoders and encodes the kept records again. Neither is the test kit, so
neither may import it — before this module existed, ``aioloxone.anonymise``
imported ``aioloxone.testing.encoding`` and the package's ``__init__`` ran
first, which built the whole fake Miniserver (aiohttp server module, corpus
loader, synthetic device) for a tool that only needs bytes in and bytes out
(review P.0, finding m30).

Each check runs in a **fresh interpreter** and reads ``sys.modules`` there: an
in-process check would see whatever an earlier test already imported and pass
even when the import path is wrong. The probe runs with ``-E -s`` so neither
``PYTHONPATH`` nor ``sitecustomize`` decides the answer.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Final

REPO_ROOT: Final = Path(__file__).resolve().parents[1]

_PROBE: Final = """
import sys
import {module}
print(" ".join(sorted(name for name in sys.modules if name.startswith("aioloxone"))))
"""


def _modules_after_import(module: str) -> set[str]:
    """Import ``module`` in a fresh interpreter and return the ``aioloxone`` modules it loaded."""
    result = subprocess.run(
        [sys.executable, "-E", "-s", "-c", _PROBE.format(module=module)],
        capture_output=True,
        text=True,
        check=False,
        cwd=str(REPO_ROOT),
    )
    assert result.returncode == 0, result.stderr
    return set(result.stdout.split())


def test_the_anonymiser_never_imports_the_test_kit() -> None:
    """Finding m30: the anonymiser is a tool that needs bytes, not a fake Miniserver."""
    loaded = _modules_after_import("aioloxone.anonymise")
    assert "aioloxone.anonymise" in loaded, "the probe did not import the module it asks about"
    kit = sorted(name for name in loaded if name == "aioloxone.testing" or name.startswith("aioloxone.testing."))
    assert kit == [], f"importing aioloxone.anonymise loaded the test kit: {kit}"


def test_the_protocol_encoders_never_import_the_test_kit() -> None:
    """The encoders moved to the sans-I/O core (``protocol/``) and stay free of the kit."""
    loaded = _modules_after_import("aioloxone.protocol.encoding")
    assert "aioloxone.protocol.encoding" in loaded
    kit = sorted(name for name in loaded if name == "aioloxone.testing" or name.startswith("aioloxone.testing."))
    assert kit == [], f"importing aioloxone.protocol.encoding loaded the test kit: {kit}"
