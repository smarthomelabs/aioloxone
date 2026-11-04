"""Shared fixture plumbing for ``tests/r3`` (WP-G.1).

The tests here drive shell scripts that build throw-away repositories, so they
need the same scrubbed git environment as the provenance suite. That helper
lives in ``tests/provenance/git_env.py``; those directories have no
``__init__.py`` (the suite imports by directory), so the module is loaded by
path — which also keeps ``pytest tests/r3`` alone working.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / relative)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


git_env: ModuleType = _load("r3_git_env", "tests/provenance/git_env.py")
