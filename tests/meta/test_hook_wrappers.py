"""WP-H.5 / A-5: the hook wrappers must fail closed, never vanish into 127.

The settings.json hooks used to embed the guard path in shell-double quotes:
a moved or deleted guard made the shell report "command not found" (exit 127),
and every consumer treats 127 as "no opinion" - an unconditional allow. The
patch-22 wrapper resolves the script against the project dir and exits 2
(deny) when the script, its shared library or its policy module is missing or
not executable, so an attacker who relocates the guard is denied rather than
waved through.

The tests run the shipped attachment (see ``patch22_support``), never the
working tree. Regression coverage for the red-team finding "A-5"
(docs/rework/reports/REVIEW-2026-11-04-lib-redteam.md). Non-vacuous: the
pre-patch settings form exits 127 in the same moved-guard situation, which
``test_unwrapped_form_would_have_leaked_127`` pins.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from patch22_support import materialize

REPO_ROOT = Path(__file__).resolve().parents[2]

# The pre-patch form: the guard path embedded in shell-double quotes.
OLD_FORM_MARKER = '"$CLAUDE_PROJECT_DIR"/scripts/guard/'

# The files the guard_paths hook chain needs: the wrapper, its target and the
# two library pieces hook.sh refuses to run without.
GUARD_FILES = ("hook.sh", "guard_paths.sh", "_lib.sh", "_policy.py")


@pytest.fixture(scope="session")
def patch22_tree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The shipped attachment applied to HEAD (see ``patch22_support``)."""
    return materialize(REPO_ROOT, tmp_path_factory.mktemp("patch22-hooks"))


def _hook_commands(tree: Path) -> list[str]:
    settings = json.loads((tree / ".claude" / "settings.json").read_text(encoding="utf-8"))
    commands: list[str] = []
    for entries in settings["hooks"].values():
        for entry in entries:
            commands.extend(hook["command"] for hook in entry["hooks"])
    assert commands
    return commands


def _run(command: str, cwd: Path, payload: str = "{}") -> int:
    return subprocess.run(
        ["/bin/sh", "-c", command],
        cwd=cwd,
        input=payload,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(cwd)},
    ).returncode


def _work_dir(patch22_tree: Path, tmp_path: Path) -> Path:
    work = tmp_path / "project"
    shutil.copytree(patch22_tree / "scripts" / "guard", work / "scripts" / "guard")
    return work


def test_every_hook_command_is_a_wrapper(patch22_tree: Path) -> None:
    """No hook may embed the guard path in shell-double quotes (the 127 form)."""
    for command in _hook_commands(patch22_tree):
        assert OLD_FORM_MARKER not in command, f"unwrapped guard path in hook: {command}"
        assert "scripts/guard/hook.sh" in command, f"hook does not resolve through hook.sh: {command}"


def test_wrappers_answer_for_every_guard(patch22_tree: Path) -> None:
    """Every patched adapter is reachable through some wrapper entry."""
    commands = "\n".join(_hook_commands(patch22_tree))
    for adapter in ("guard_bash.sh", "guard_paths.sh", "deny_loxone_writes.sh", "fmt_changed.sh", "gate_stop.sh"):
        assert adapter in commands, f"{adapter} lost its hook entry"


def test_wrapped_form_denies_a_moved_guard(patch22_tree: Path, tmp_path: Path) -> None:
    """With scripts/guard gone, every entry answers 2 (deny) - never 127."""
    for command in _hook_commands(patch22_tree):
        assert _run(command, tmp_path) == 2, command


def test_unwrapped_form_would_have_leaked_127(patch22_tree: Path, tmp_path: Path) -> None:
    """Proves the old form was the defect: same situation, exit 127 = allow."""
    old_form = f'"{tmp_path}/scripts/guard/guard_bash.sh"'
    assert _run(old_form, tmp_path) == 127


@pytest.mark.parametrize("missing", GUARD_FILES)
def test_wrapper_denies_when_a_dependency_is_missing(patch22_tree: Path, tmp_path: Path, missing: str) -> None:
    """hook.sh, its target, _lib.sh and _policy.py are each load-bearing."""
    work = _work_dir(patch22_tree, tmp_path)
    (work / "scripts" / "guard" / missing).unlink()
    command = next(c for c in _hook_commands(patch22_tree) if "guard_paths.sh" in c)
    assert _run(command, work) == 2, missing


@pytest.mark.parametrize("chmodded", ["hook.sh", "guard_paths.sh"])
def test_wrapper_denies_a_non_executable_guard(patch22_tree: Path, tmp_path: Path, chmodded: str) -> None:
    work = _work_dir(patch22_tree, tmp_path)
    (work / "scripts" / "guard" / chmodded).chmod(0o644)
    command = next(c for c in _hook_commands(patch22_tree) if "guard_paths.sh" in c)
    assert _run(command, work) == 2, chmodded


def test_wrapper_passes_through_an_intact_guard(patch22_tree: Path, tmp_path: Path) -> None:
    """The wrapper must not swallow verdicts: allow=0 and deny=2 survive it."""
    work = _work_dir(patch22_tree, tmp_path)
    command = next(c for c in _hook_commands(patch22_tree) if "guard_bash.sh" in c)
    allowed = json.dumps({"tool_name": "Bash", "tool_input": {"command": "echo hi"}})
    assert _run(command, work, allowed) == 0
    denied = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push origin main"}})
    assert _run(command, work, denied) == 2
