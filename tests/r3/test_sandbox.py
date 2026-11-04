"""The Seatbelt read sandbox for R.3 lanes bites (WP-G.1, finding G-7).

A regex guard cannot close globs, variables and one-liners; the runbook's
defence in depth is an OS read sandbox around the lane host. This test builds
a throw-away layout that mirrors the real roots — shared checkout with
``src/ tests/ dist/ legacy/ .wt/main``, a lane worktree with its own
``legacy/``, a reference checkout, a scratch-worktree root and a
user-level Claude config — renders ``scripts/r3/sandbox.sb`` through
``sandbox-run.sh`` and asserts, inside the profile:

* every denied root is **unreadable** (``test -r`` on README files only, and
  a failing directory listing where no README is guaranteed inside);
* the lane's own files and the PDF cache stay **readable**.

Non-vacuity is part of the contract, not an afterthought: the same probe run
with ``--no-sandbox`` must find every probe target readable (else the test
would pass on absent files), and a profile with one deny line removed must
let exactly that root through — measured by copying the scripts to the
fixture and mutating the copy.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
R3 = REPO_ROOT / "scripts" / "r3"

pytestmark = pytest.mark.skipif(
    not (os.uname().sysname == "Darwin" and shutil.which("sandbox-exec")),
    reason="the Seatbelt profile is the macOS mechanism (the report says what runs elsewhere)",
)


def _fixture(tmp_path: Path) -> dict[str, str]:
    """Build the throw-away roots; return the environment the probe reads."""
    shared = tmp_path / "repo"
    lane = shared / ".wt" / "R.3-probe"
    for rel in (
        "legacy/README.md",
        "src/README.md",
        "tests/README.md",
        "dist/README.md",
        ".wt/main/README.md",
    ):
        path = shared / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("body that must stay unreadable\n", encoding="utf-8")
    for rel in ("README.md", "docs/spec/README.md", "legacy/README.md"):
        path = lane / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("the lane reads its own files\n", encoding="utf-8")
    ref = tmp_path / "ref"
    ref.mkdir()
    (ref / "README.md").write_text("the reference body\n", encoding="utf-8")
    wt = tmp_path / "wt" / "aioloxone-main"
    wt.mkdir(parents=True)
    (wt / "README.md").write_text("a stray worktree of the same repository\n", encoding="utf-8")
    claude_json = tmp_path / "claude.json"
    claude_json.write_text('{"mcpServers": {}}\n', encoding="utf-8")
    return {
        "R3_SHARED": str(shared),
        "R3_LANE_DIR": str(lane),
        "AILOXONE_REFERENCE_REPOSITORY": str(ref),
        "R3_SCRATCH_WORKTREES": str(tmp_path / "wt"),
        "R3_CLAUDE_JSON": str(claude_json),
    }


def _run_probe(scripts: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    full = {**os.environ, **env}
    return subprocess.run(
        ["bash", str(scripts / "sandbox-probe.sh"), "probe", *args],  # noqa: S607
        env=full,
        capture_output=True,
        text=True,
        check=False,
    )


def test_control_run_finds_every_probe_target_readable(tmp_path: Path) -> None:
    """Without this, a sandboxed PASS could just be absent files: the control must see everything."""
    env = _fixture(tmp_path)
    done = _run_probe(R3, env, "--no-sandbox")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "control FAIL" not in done.stdout


def test_sandbox_denies_every_root_and_keeps_the_lane_readable(tmp_path: Path) -> None:
    """The package's probe: denied roots unreadable, lane + spec + cache readable, rc 0."""
    env = _fixture(tmp_path)
    done = _run_probe(R3, env)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "PROBE FAIL" not in done.stdout
    for probe in ("deny-read", "deny-list", "allow-read"):
        assert probe in done.stdout, f"no {probe} line ran: {done.stdout}"


def test_removing_one_deny_line_opens_exactly_that_root(tmp_path: Path) -> None:
    """Non-vacuity of the profile: mutate the rendered rule set, and the probe must go red."""
    env = _fixture(tmp_path)
    scripts = tmp_path / "scripts"
    shutil.copytree(R3, scripts)
    profile = scripts / "sandbox.sb"
    text = profile.read_text(encoding="utf-8")
    mutant = text.replace('(deny file-read* (subpath "@R3_REF@"))\n', "")
    assert mutant != text, "the reference deny drifted; update the mutation"
    profile.write_text(mutant, encoding="utf-8")
    done = _run_probe(scripts, env)
    assert done.returncode != 0, done.stdout
    assert "PROBE FAIL" in done.stdout, done.stdout
    assert "ref" in done.stdout, done.stdout
