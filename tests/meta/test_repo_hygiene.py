"""Repository hygiene the agent instruction files depend on (WP-F.4).

Compiled bytecode is never tracked. ``__pycache__/`` is in ``.gitignore``, but
a tracked ``.pyc`` predates that rule: it sits in the index and every lane
worktree goes dirty the first time pytest rewrites it (review finding L-18).
Tracked bytecode also ships stale sources in distributions built from a dirty
tree.

The generated Copilot review preamble must agree with AGENTS.md hard rule 11:
commit messages carry *no* AI attribution trailers, so the preamble flags any
it finds and must never ask for a missing ``Assisted-by:`` or
``Co-Authored-By:`` disclosure (review finding L-19).

These tests need no network and no Home Assistant.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PREAMBLE_END = "The project rules follow verbatim."


def test_no_compiled_bytecode_is_tracked() -> None:
    """`git ls-files '*.pyc' '*/__pycache__/*'` must be empty."""
    result = subprocess.run(
        ["git", "ls-files", "*.pyc", "*/__pycache__/*"],  # noqa: S607 -- git on PATH: ask *this* repo's index
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    tracked = [line for line in result.stdout.splitlines() if line.strip()]
    assert not tracked, f"compiled bytecode is tracked; untrack it with `git rm --cached`: {tracked}"


def _copilot_preamble() -> str:
    """Return the review preamble of the generated file, not the verbatim AGENTS.md."""
    content = (REPO_ROOT / ".github" / "copilot-instructions.md").read_text(encoding="utf-8")
    assert PREAMBLE_END in content, "copilot-instructions.md lost its preamble separator"
    return content.split(PREAMBLE_END, 1)[0]


def test_copilot_preamble_never_requires_attribution_trailers() -> None:
    """The preamble must flag attribution trailers, never demand them (AGENTS.md rule 11)."""
    preamble = _copilot_preamble()
    offenders = [
        line.strip()
        for line in preamble.splitlines()
        if ("Assisted-by" in line or "Co-Authored-By" in line) and "missing" in line.lower()
    ]
    assert not offenders, (
        "the Copilot preamble demands disclosure trailers that AGENTS.md rule 11 forbids; "
        f"it must flag them, not require them: {offenders}"
    )
    assert "Flag any `Co-Authored-By:` or `Assisted-by:` trailer" in preamble, (
        "the Copilot preamble must explicitly flag any Co-Authored-By:/Assisted-by: trailer "
        "and any agent-added Signed-off-by: (AGENTS.md rule 11)"
    )
