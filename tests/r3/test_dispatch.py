"""``scripts/r3/dispatch.sh``: the orchestrator's R.3 lane setup (WP-G.1).

The findings this pins are the ones that made a lane session unstartable or a
shared checkout corruptible:

* **G-15 / G-14** — dispatch ran while the shared checkout sat on a feature
  branch, while ``core.bare`` was ``true`` (twice, via a leaked ``GIT_DIR``),
  and while stray smoke worktrees littered `git worktree list`. Each refusal
  is pinned **separately** (package prompt, non-vacuity row): deleting the
  check for one of these states must fail exactly its test.
* **G-4** — the lane cannot receive a mid-session hand-off, so the removal
  commit, `.r3-removal` and `.r3-targets` exist before any host starts, and
  the removal commit holds **exactly** the row's derived paths (a Clean file
  named by the row stays — the audit decides, not the row).
* **G-3** — the three control files are written by the orchestrator and made
  read-only; the host learns their pins through the environment it cannot
  rewrite (`R3_FORBIDDEN_SHA256`, `R3_REMOVAL`).

Everything runs against a throw-away repository built with the scrubbed git
environment of `tests/provenance/git_env.py` — a leaked ``GIT_DIR`` here is
the very defect G-14 records, so the fixture is the demonstration.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from r3_support import git_env

REPO_ROOT = Path(__file__).resolve().parents[2]
DISPATCH = REPO_ROOT / "scripts" / "r3" / "dispatch.sh"

git_identity = git_env.git_identity
isolated_env = git_env.isolated_env

RUNBOOK = """\
# Throw-away lane table (shape pinned by tests/provenance/test_r3_lanes.py)

| Wave | Lane | Rebuilds (Ported/Exposed paths it owns) | Tests it owns | Specs, vectors and notes |
|---|---|---|---|---|
| 1 | `alpha` | `src/pkg/a.py`, `src/pkg/keep.py` | `tests/test_a.py` | `alpha.md`, vectors `alpha` |
"""

#: keep.py is Clean: named by the row, so it must survive the removal commit.
AUDIT = """\
| `src/pkg/a.py` | Ported | pkg |
| `src/pkg/keep.py` | Clean | bootstrap |
| `tests/test_a.py` | Exposed | pkg |
"""


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Run git in *repo* with every enclosing-repository pointer scrubbed."""
    env = isolated_env(**git_identity(repo))
    return subprocess.run(
        ["git", "-C", str(repo), *args],  # noqa: S607 -- git on PATH: this is git, under test
        env=env,
        capture_output=True,
        text=True,
        check=check,
    )


def _shared(tmp_path: Path) -> Path:
    """A throw-away shared checkout: on main, lane row, audit-ready files."""
    shared = tmp_path / "shared"
    shared.mkdir()
    env = isolated_env(**git_identity(shared))
    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(shared)],  # noqa: S607
        env=env,
        check=True,
    )
    for rel, body in (
        ("docs/rework/queue/RUN-R.3.md", RUNBOOK),
        ("docs/provenance/prerewrite-rev", "7de6aed\n"),
        ("src/pkg/a.py", "derived body\n"),
        ("src/pkg/keep.py", "clean body\n"),
        ("tests/test_a.py", "derived test\n"),
        ("README.md", "# throw-away\n"),
    ):
        path = shared / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    _git(shared, "config", "user.name", "gate")
    _git(shared, "config", "user.email", "gate@example.invalid")
    _git(shared, "add", "-A")
    _git(shared, "commit", "-q", "-m", "throw-away base")
    return shared


def _dispatch(shared: Path, *args: str, tmp_path_backup: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run dispatch.sh for *shared*; R3_AUDIT_MD keeps the audit read offline."""
    audit = (tmp_path_backup or shared.parent) / "audit.md"
    audit.write_text(AUDIT, encoding="utf-8")
    env = isolated_env(
        **git_identity(shared),
        R3_SHARED=str(shared),
        R3_AUDIT_MD=str(audit),
        R3_BASE_REF="main",
    )
    return subprocess.run(
        ["bash", str(DISPATCH), *args],  # noqa: S607 -- bash on PATH, like the hooks
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _refusal(shared: Path, needle: str, *args: str) -> subprocess.CompletedProcess[str]:
    done = _dispatch(shared, *args or ("alpha",))
    assert done.returncode == 2, f"expected refusal, got {done.returncode}: {done.stdout}{done.stderr}"
    assert "REFUSED" in done.stderr, done.stderr
    assert needle in done.stderr, f"refusal must name {needle!r}: {done.stderr}"
    return done


def test_refuses_while_the_shared_checkout_is_not_on_main(tmp_path: Path) -> None:
    """Finding G-15: dispatch from a checkout on some other branch is refused, named."""
    shared = _shared(tmp_path)
    _git(shared, "switch", "-q", "-c", "wp/some-work")
    _refusal(shared, "wp/some-work")
    assert not (shared / ".wt").exists(), "a refused dispatch may not create the lane worktree"


def test_refuses_when_core_bare_is_true(tmp_path: Path) -> None:
    """Finding G-14: a leaked GIT_DIR flipped core.bare twice; dispatch names it and stops."""
    shared = _shared(tmp_path)
    _git(shared, "config", "core.bare", "true")
    _refusal(shared, "core.bare")


def test_refuses_on_a_stray_worktree_outside_the_shared_checkout(tmp_path: Path) -> None:
    """Finding G-14: a smoke worktree nobody removed must stop the next dispatch."""
    shared = _shared(tmp_path)
    stray = tmp_path / "outside" / "smoke"
    _git(shared, "worktree", "add", "--detach", str(stray), "HEAD")
    _refusal(shared, "outside")
    assert not (shared / ".wt").exists(), "a refused dispatch may not create the lane worktree"


def test_refuses_on_a_prunable_worktree(tmp_path: Path) -> None:
    """A worktree record whose directory is gone is a refusal, not a shrug."""
    shared = _shared(tmp_path)
    gone = tmp_path / "gone"
    _git(shared, "worktree", "add", "--detach", str(gone), "HEAD")
    shutil.rmtree(gone)  # the defect under test: a killed smoke run leaves the record behind
    done = _dispatch(shared, "alpha")
    assert done.returncode == 2, done.stdout
    assert "prunable" in done.stderr.lower(), done.stderr


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    """The package's verification line: `--dry-run` prints every step, touches nothing."""
    shared = _shared(tmp_path)
    before = _git(shared, "rev-parse", "HEAD").stdout
    done = _dispatch(shared, "--dry-run", "alpha")
    assert done.returncode == 0, done.stderr
    assert "DRY" in done.stdout, done.stdout
    assert "RUN" not in done.stdout, done.stdout
    assert not (shared / ".wt").exists()
    branches = _git(shared, "branch", "--list", "wp/R.3-alpha").stdout
    assert branches.strip() == "", "dry-run may not create the lane branch"
    assert _git(shared, "rev-parse", "HEAD").stdout == before


def test_dispatch_writes_the_three_control_files_read_only(tmp_path: Path) -> None:
    """G-3: the lane's control files exist before it starts, and it cannot rewrite them."""
    shared = _shared(tmp_path)
    done = _dispatch(shared, "alpha")
    assert done.returncode == 0, done.stderr
    lane = shared / ".wt" / "R.3-alpha"
    forbidden = lane / ".r3-forbidden"
    removal = lane / ".r3-removal"
    targets = lane / ".r3-targets"
    for path in (forbidden, removal, targets):
        assert path.is_file(), f"{path.name} missing"
        mode = path.stat().st_mode & 0o777
        assert mode == 0o444, f"{path.name} mode is {mode:o}, not 444"
    body = forbidden.read_text(encoding="utf-8")
    assert body.startswith("# regenerated from the audit"), "the list must carry its provenance line"
    assert "src/pkg/a.py" in body
    assert "tests/test_a.py" in body
    assert "src/pkg/keep.py" not in body, "a Clean file is not forbidden: the audit decides"
    # excluded from git status without touching .gitignore (RUN-R.3 step 4)
    exclude = _git(shared, "rev-parse", "--git-common-dir")
    exclude_file = Path(exclude.stdout.strip())
    if not exclude_file.is_absolute():
        exclude_file = shared / exclude_file
    text = (exclude_file / "info" / "exclude").read_text(encoding="utf-8")
    for line in (".wt/", ".r3-forbidden", ".r3-removal", "mutants/"):
        assert line in text.splitlines(), f"{line} missing from info/exclude"


def test_removal_commit_carries_exactly_the_row_derived_paths(tmp_path: Path) -> None:
    """G-4: the removal is committed before the host starts — and holds only the derived row files."""
    shared = _shared(tmp_path)
    done = _dispatch(shared, "alpha")
    assert done.returncode == 0, done.stderr
    lane = shared / ".wt" / "R.3-alpha"
    removal = lane / ".r3-removal"
    sha = removal.read_text(encoding="utf-8").strip()
    assert re.fullmatch(r"[0-9a-f]{40}", sha), f".r3-removal must hold one commit id, got {sha!r}"
    show = subprocess.run(
        ["git", "-C", str(lane), "show", "--format=%s", "--name-status", sha],  # noqa: S607
        env=isolated_env(**git_identity(lane)),
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "refactor(alpha): remove derived implementation (WP-R R.3)" in show
    changed = sorted(line.split("\t")[-1] for line in show.splitlines() if line.startswith(("D", "A", "M")))
    assert changed == ["src/pkg/a.py", "tests/test_a.py"], "the removal commit holds exactly the derived row paths"
    assert (lane / "src" / "pkg" / "keep.py").is_file(), "the Clean file named by the row stays"
    assert (lane / ".r3-targets").read_text(encoding="utf-8").split() == ["src/pkg/keep.py"], (
        ".r3-targets lists what the lane still owns after the removal"
    )


def test_start_line_exports_the_pins(tmp_path: Path) -> None:
    """The host start line carries every pin G-3/G-4 need, including the empty MCP config."""
    shared = _shared(tmp_path)
    done = _dispatch(shared, "alpha")
    assert done.returncode == 0, done.stderr
    lane = shared / ".wt" / "R.3-alpha"
    digest = hashlib.sha256((lane / ".r3-forbidden").read_bytes()).hexdigest()
    sha = (lane / ".r3-removal").read_text(encoding="utf-8").strip()
    assert f"CLEAN_ROOM=1 R3_FORBIDDEN_SHA256={digest}" in done.stdout, "exported hash must match the file"
    assert f"R3_REMOVAL={sha}" in done.stdout
    assert "R3_PREREWRITE=7de6aed" in done.stdout, "the start line exports the committed pin"
    assert "--strict-mcp-config" in done.stdout
    assert '"mcpServers"' in done.stdout, "the MCP config passed to the host is empty"
    assert "UNSET" in done.stdout, "G-2 NIT-2: the start line must tell non-lane runs to leave CLEAN_ROOM unset"


def test_unknown_lane_and_existing_lane_are_refused(tmp_path: Path) -> None:
    """A lane is a row of the runbook, and one lane gets one setup."""
    shared = _shared(tmp_path)
    done = _dispatch(shared, "beta")
    assert done.returncode == 2, done.stderr
    assert "not a lane" in done.stderr, done.stderr
    assert _dispatch(shared, "alpha").returncode == 0
    second = _dispatch(shared, "alpha")
    assert second.returncode == 2, second.stderr
    assert "already exists" in second.stderr, second.stderr


@pytest.mark.parametrize("drop", ["core.bare", "chmod"])
def test_non_vacuity_of_the_pinned_checks(tmp_path: Path, drop: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mutate dispatch.sh; the matching pin goes red, which proves both are load-bearing.

    Prompt non-vacuity row: drop the `core.bare` check and its test fails; drop
    `chmod 444` and the mode test fails. The mutation goes into a copy of the
    script in the fixture directory, never into the repository file.
    """
    script = tmp_path / "dispatch-mutant.sh"
    text = DISPATCH.read_text(encoding="utf-8")
    if drop == "core.bare":
        mutant = text.replace('if [ "$bare" != "false" ]; then', 'if [ "$bare" = "__never__" ]; then')
    else:
        mutant = text.replace("chmod 444 ", "chmod 644 ")
    assert mutant != text, "the mutation found nothing to change — the script drifted"
    script.write_text(mutant, encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "DISPATCH", script)

    mut = tmp_path / "mut"
    mut.mkdir()
    shared = _shared(mut)
    if drop == "core.bare":
        _git(shared, "config", "core.bare", "true")
        done = _dispatch(shared, "alpha")
        # The mutant no longer carries the named refusal — the dispatch may still
        # die on later git calls, but never on the core.bare rule — so the real
        # test_refuses_when_core_bare_is_true would not pass against it.
        assert "core.bare" not in done.stderr, done.stderr
    else:
        done = _dispatch(shared, "alpha")
        assert done.returncode == 0, done.stderr
        mode = (shared / ".wt" / "R.3-alpha" / ".r3-forbidden").stat().st_mode & 0o777
        assert mode != 0o444, "the mode pin is gone: test_dispatch_writes_the_three_files_read_only would fail"
