"""Regression test for the fixture-isolation helper (``git_env.py``).

The provenance tests run ``git init/add/commit`` in temporary repositories, and
a hook manager exports ``GIT_DIR`` to the hook that runs them. Read together
with the current directory, that made a fixture's ``git add -A`` rewrite the
**caller's index**: the staged tree became the fixture's two synthetic files and
every real file showed up as a staged deletion. A developer hit it on the next
``git commit`` — the pytest hook failed and the index was already rewritten.

These two tests hold both halves of the contract: the inherited environment
really does poison the enclosing repository (so the helper is not decoration),
and the isolated one really does not (so the suite is safe to run from a hook).
Both run inside ``tmp_path``, so a regression cannot touch a real checkout.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from git_env import GIT_REPO_ENV, git_identity, isolated_env

GIT = shutil.which("git") or "/usr/bin/git"


def _git(args: list[str], cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run git with *env* in *cwd*, without raising on a nonzero exit."""
    return subprocess.run(
        [GIT, *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _outer_repo(root: Path) -> Path:
    """Return a committed repository of one file, to be the caller's repository."""
    outer = root / "outer"
    outer.mkdir()
    (outer / "a.txt").write_text("real work\n", encoding="utf-8")
    env = isolated_env(**git_identity(outer))
    assert _git(["init", "-q", "."], outer, env).returncode == 0
    assert _git(["add", "-A"], outer, env).returncode == 0
    assert _git(["commit", "-q", "-m", "one"], outer, env).returncode == 0
    return outer


def _fixture_repo(root: Path, name: str) -> Path:
    """Return an uncommitted directory that looks like the reference-corpus fixture."""
    inner = root / name
    (inner / "custom_components" / "loxone").mkdir(parents=True)
    (inner / "reference_impl.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (inner / "custom_components" / "loxone" / "reference_impl.py").write_text(
        "def f():\n    return 1\n", encoding="utf-8"
    )
    return inner


def _staged(outer: Path) -> list[str]:
    """Return the paths the caller's index has staged, sorted."""
    done = _git(["diff", "--cached", "--name-only"], outer, isolated_env(**git_identity(outer)))
    assert done.returncode == 0, done.stdout + done.stderr
    return sorted(line for line in done.stdout.splitlines() if line)


def test_inheriting_the_callers_git_dir_poisons_it(tmp_path: Path) -> None:
    """What the hook environment did before ``isolated_env`` existed."""
    outer = _outer_repo(tmp_path)
    inner = _fixture_repo(tmp_path, "inherited")
    # Exactly what a hook hands out: GIT_DIR pointing at the enclosing repository.
    hook_env = isolated_env(**git_identity(inner), GIT_DIR=str(outer / ".git"))

    for command in (["init", "-q", "."], ["add", "-A"]):
        assert _git(command, inner, hook_env).returncode == 0

    assert _staged(outer) != ["a.txt"], "the fixture's git add -A must not restage the caller's index"
    assert "reference_impl.py" in _staged(outer), "the poison is the fixture's tree, staged in the caller"


def test_isolated_env_leaves_the_callers_index_alone(tmp_path: Path) -> None:
    """The same fixture commands, run the way the suite runs them now."""
    outer = _outer_repo(tmp_path)
    inner = _fixture_repo(tmp_path, "isolated")
    env = isolated_env(**git_identity(inner))

    for command in (["init", "-q", "."], ["add", "-A"], ["commit", "-q", "-m", "reference"]):
        done = _git(command, inner, env)
        assert done.returncode == 0, f"{command}: {done.stdout}{done.stderr}"

    assert _staged(outer) == [], "the caller's index is untouched"
    head = _git(["rev-parse", "--short", "HEAD"], inner, isolated_env(**git_identity(inner)))
    assert head.returncode == 0, "the fixture repository still got its commit"


def test_isolated_env_drops_every_pointer_it_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every named pointer is dropped, and an explicit override still wins."""
    for name in GIT_REPO_ENV:
        monkeypatch.setenv(name, "/must/not/survive")

    env = isolated_env(GIT_PREFIX="/explicit/is/mine")

    leaked = [name for name in GIT_REPO_ENV if name in env and name != "GIT_PREFIX"]
    assert not leaked, f"isolated_env kept {leaked}"
    assert env["GIT_PREFIX"] == "/explicit/is/mine", "an override is a statement, not inherited noise"
