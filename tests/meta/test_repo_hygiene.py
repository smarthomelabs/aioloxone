"""Repository hygiene the agent instruction files depend on (WP-F.4).

Compiled bytecode is never tracked. ``__pycache__/`` is in ``.gitignore``, but
a tracked ``.pyc`` predates that rule: it sits in the index and every lane
worktree goes dirty the first time pytest rewrites it (review finding L-18).
Tracked bytecode also ships stale sources in distributions built from a dirty
tree. This test needs no network and no Home Assistant.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_no_compiled_bytecode_is_tracked() -> None:
    """`git ls-files '*.pyc' '*/__pycache__/*'` must be empty."""
    result = subprocess.run(  # noqa: S603
        ["git", "ls-files", "*.pyc", "*/__pycache__/*"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    tracked = [line for line in result.stdout.splitlines() if line.strip()]
    assert not tracked, f"compiled bytecode is tracked; untrack it with `git rm --cached`: {tracked}"
