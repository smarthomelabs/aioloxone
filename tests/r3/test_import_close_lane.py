"""WP-H.2: importing a finished lane and closing it (design items 4 and 5).

The exchange between a lane repository and the shared repository is patch
text only — no shared object store, no worktree left behind, and the branch
must end up holding exactly what the lane's reviewers read. These tests
build real lane repositories (patch 20's builder), add synthetic lane work,
and run the real import/close scripts from the materialised patch.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest
from r3_support import (
    build_lane,
    copy_prepared,
    git,
    git_commit,
    lane_env,
    make_shared_repo,
    materialize_patch20,
    write_audit,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

CLEAN_ROOM_ONE = "def encode(header: int, body: bytes) -> bytes:\n    return bytes(b ^ header for b in body)\n"


@pytest.fixture(scope="module")
def patch20(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return materialize_patch20(REPO_ROOT, tmp_path_factory.mktemp("patch20-import"))


@pytest.fixture(scope="module")
def prepared_fx(tmp_path_factory: pytest.TempPathFactory, patch20: Path) -> Path:
    """One built lane world per module: shared repo, audit, built ``alpha`` lane.

    The build is byte-identical for every test here, so it runs once and each
    test copies the tree (see :func:`r3_support.copy_prepared`); only the
    scripts' TMPDIR scratch stays behind, recreated per root.
    """
    root = tmp_path_factory.mktemp("fx-prepared-import")
    shared = make_shared_repo(root)
    lanes = root / "lanes"
    lanes.mkdir()
    audit = root / "reviewed-audit.md"
    write_audit(audit)
    build_lane(patch20, "alpha", shared, lanes, audit, check=True)
    return root


@pytest.fixture
def fx(tmp_path: Path, prepared_fx: Path) -> dict[str, Path]:
    root = tmp_path / "fx"
    copy_prepared(prepared_fx, root, skip=(".r3-tmp",))
    return {
        "shared": root / "shared",
        "lanes": root / "lanes",
        "audit": root / "reviewed-audit.md",
        "lane": root / "lanes" / "alpha",
    }


def lane_commit(lane: Path, message: str, *paths: str) -> None:
    """Commit named paths only: a tampered LANE.json must not sneak into a
    synthetic lane commit (the forged-manifest test pins that it stays
    visible in git status)."""
    git(lane, "add", "--", *paths)
    git_commit(lane, "-q", "-m", message)


def add_lane_work(lane: Path) -> None:
    """Two synthetic lane commits: the row's target, plus the owner-only
    CHANGELOG.md the runbook tells the lane to append to."""
    one = lane / "src/pkg/a/one.py"
    one.write_text(CLEAN_ROOM_ONE, encoding="utf-8")
    (lane / "tests/test_one.py").write_text(
        "def test_encode():\n    assert encode(3, b'\\x01') == b'\\x02'\n", encoding="utf-8"
    )
    lane_commit(lane, "feat(alpha): clean-room encode", "src/pkg/a/one.py", "tests/test_one.py")
    (lane / "CHANGELOG.md").write_text("## Unreleased\n- alpha: encode\n", encoding="utf-8")
    lane_commit(lane, "docs(alpha): changelog", "CHANGELOG.md")


def run_script(
    scripts: Path,
    script: str,
    lane: str,
    fx_map: dict[str, Path],
    *args: str,
    env_extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(scripts / script), *args, lane],  # noqa: S607
        cwd=fx_map["shared"],
        capture_output=True,
        text=True,
        env=lane_env(fx_map["shared"], fx_map["lanes"], fx_map["audit"], **(env_extra or {})),
        check=False,
    )


def blob(repo: Path, rev: str, path: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), "show", f"{rev}:{path}"],  # noqa: S607
        capture_output=True,
        check=True,
    )
    return hashlib.sha256(proc.stdout).hexdigest()


# ---------------------------------------------------------------------------
# import
# ---------------------------------------------------------------------------


def test_import_creates_branch_with_removal_preamble(fx: dict[str, Path], patch20: Path) -> None:
    add_lane_work(fx["lane"])
    proc = run_script(patch20, "import-lane.sh", "alpha", fx)
    assert proc.returncode == 0, proc.stderr
    shared = fx["shared"]
    assert "every touched path matches the lane tip" in proc.stdout
    branch = "wp/R.3-alpha"
    base_sha = git(shared, "rev-parse", "HEAD").strip()
    # one preamble + the lane's two commits, in that order
    msgs = git(shared, "log", "--format=%s", f"{base_sha}..{branch}").splitlines()
    assert len(msgs) == 3
    assert msgs[2].startswith("refactor(alpha): lane base state")
    assert msgs[1].startswith("feat(alpha): clean-room encode")
    assert msgs[0].startswith("docs(alpha): changelog")
    # the preamble is the removal a reviewer reads: at that commit the derived
    # body is GONE from the branch, replaced by the lane's stub
    preamble_rev = git(shared, "rev-parse", f"{branch}~2").strip()
    content = git(shared, "show", f"{preamble_rev}:src/pkg/a/one.py")
    assert "MAGIC-DERIVED-ONE" not in content
    assert "NotImplementedError" in content
    # tip: every touched path equals the lane tip, byte for byte
    for path in ("src/pkg/a/one.py", "tests/test_one.py", "CHANGELOG.md"):
        assert blob(fx["lane"], "HEAD", path) == blob(shared, branch, path)
    # the shared checkout never moved, and no worktree survived
    assert git(shared, "rev-parse", "HEAD").strip() == base_sha
    assert not (shared / ".wt/import-R.3-alpha").exists()
    assert "import-R.3-alpha" not in git(shared, "worktree", "list")


def test_import_touches_nothing_outside_the_branch(fx: dict[str, Path], patch20: Path) -> None:
    add_lane_work(fx["lane"])
    status_before = git(fx["shared"], "status", "--porcelain")
    proc = run_script(patch20, "import-lane.sh", "alpha", fx)
    assert proc.returncode == 0, proc.stderr
    assert git(fx["shared"], "status", "--porcelain") == status_before


def test_import_refuses_paths_outside_the_row(fx: dict[str, Path], patch20: Path) -> None:
    """Another lane's module and the gate's own scripts are BLOCKED, not
    taken: the patch text is filtered before anything is applied."""
    (fx["lane"] / "src/pkg/b.py").write_text("class Server: pass\n", encoding="utf-8")
    lane_commit(fx["lane"], "feat(alpha): reach into another lane's module", "src/pkg/b.py")
    proc = run_script(patch20, "import-lane.sh", "alpha", fx)
    assert proc.returncode == 2
    assert "outside its row" in proc.stderr
    assert "src/pkg/b.py" in proc.stderr
    assert not git(fx["shared"], "branch", "--list", "wp/R.3-alpha").strip()


def test_import_refuses_guard_touching_commits(fx: dict[str, Path], patch20: Path) -> None:
    (fx["lane"] / "docs").mkdir(exist_ok=True)
    (fx["lane"] / "docs/contract.md").write_text("# rewritten contract\n", encoding="utf-8")
    lane_commit(fx["lane"], "feat(alpha): rewrite the contract", "docs/contract.md")
    proc = run_script(patch20, "import-lane.sh", "alpha", fx)
    assert proc.returncode == 2
    assert "outside its row" in proc.stderr
    assert "docs/contract.md" in proc.stderr


def test_import_dry_run_writes_nothing(fx: dict[str, Path], patch20: Path) -> None:
    add_lane_work(fx["lane"])
    proc = run_script(patch20, "import-lane.sh", "alpha", fx, "--dry-run")
    assert proc.returncode == 0, proc.stderr
    assert "dry-run" in proc.stdout
    assert not git(fx["shared"], "branch", "--list", "wp/R.3-alpha").strip()
    assert not (fx["shared"] / ".wt").exists()


def test_import_refused_twice(fx: dict[str, Path], patch20: Path) -> None:
    add_lane_work(fx["lane"])
    assert run_script(patch20, "import-lane.sh", "alpha", fx).returncode == 0
    proc = run_script(patch20, "import-lane.sh", "alpha", fx)
    assert proc.returncode == 2
    assert "already exists" in proc.stderr


def test_import_refuses_an_empty_lane(fx: dict[str, Path], patch20: Path) -> None:
    proc = run_script(patch20, "import-lane.sh", "alpha", fx)
    assert proc.returncode == 2
    assert "no commits after its base" in proc.stderr


def test_import_refuses_a_forged_base_sha(fx: dict[str, Path], patch20: Path) -> None:
    """LANE.json is the build's record; a rewritten one (mode 444 is the
    tripwire) is refused because the recorded base does not exist here."""
    lane = fx["lane"]
    manifest = lane / "LANE.json"
    manifest.chmod(0o644)
    text = manifest.read_text(encoding="utf-8")
    import json

    data = json.loads(text)
    data["base_sha"] = "0" * 40
    manifest.chmod(0o644)
    manifest.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    add_lane_work(lane)
    proc = run_script(patch20, "import-lane.sh", "alpha", fx)
    assert proc.returncode == 2
    assert "not a commit in" in proc.stderr
    # the tampering is visible to git (LANE.json is tracked)
    assert "LANE.json" in git(lane, "status", "--porcelain")


# ---------------------------------------------------------------------------
# close
# ---------------------------------------------------------------------------


def test_close_refuses_uncommitted_lane(fx: dict[str, Path], patch20: Path) -> None:
    add_lane_work(fx["lane"])
    (fx["lane"] / "src/pkg/a/one.py").write_text("wip = True\n", encoding="utf-8")
    proc = run_script(patch20, "close-lane.sh", "alpha", fx)
    assert proc.returncode == 2
    assert "uncommitted" in proc.stderr
    assert fx["lane"].exists()


def test_close_refuses_an_unimported_lane(fx: dict[str, Path], patch20: Path) -> None:
    add_lane_work(fx["lane"])
    proc = run_script(patch20, "close-lane.sh", "alpha", fx)
    assert proc.returncode == 2
    assert "import-lane.sh" in proc.stderr
    assert fx["lane"].exists()


def test_close_after_import_removes_only_the_lane(fx: dict[str, Path], patch20: Path) -> None:
    add_lane_work(fx["lane"])
    assert run_script(patch20, "import-lane.sh", "alpha", fx).returncode == 0
    dry = run_script(patch20, "close-lane.sh", "alpha", fx, "--dry-run")
    assert dry.returncode == 0
    assert "would remove" in dry.stdout
    assert fx["lane"].exists()
    proc = run_script(patch20, "close-lane.sh", "alpha", fx)
    assert proc.returncode == 0, proc.stderr
    assert not fx["lane"].exists()
    # the branch and the shared tree are untouched by the close
    assert git(fx["shared"], "branch", "--list", "wp/R.3-alpha").strip()
    assert git(fx["shared"], "status", "--porcelain") == ""


def test_close_refuses_lane_work_the_import_missed(fx: dict[str, Path], patch20: Path) -> None:
    add_lane_work(fx["lane"])
    assert run_script(patch20, "import-lane.sh", "alpha", fx).returncode == 0
    # the lane keeps working after the import — the close must notice
    (fx["lane"] / "src/pkg/a/one.py").write_text(CLEAN_ROOM_ONE + "\nEOF_MARKER = 'late work'\n", encoding="utf-8")
    lane_commit(fx["lane"], "feat(alpha): late work after import", "src/pkg/a/one.py")
    proc = run_script(patch20, "close-lane.sh", "alpha", fx)
    assert proc.returncode == 2
    assert "differs from wp/R.3-alpha" in proc.stderr
    forced = run_script(patch20, "close-lane.sh", "alpha", fx, "--force")
    assert forced.returncode == 0
    assert "discarding lane work" in forced.stdout
    assert not fx["lane"].exists()


def test_close_refuses_directories_it_does_not_own(fx: dict[str, Path], patch20: Path) -> None:
    """The scope guard: close-lane.sh rm -rf's, so it may only ever point at
    a direct child of the lanes root that is a real build-lane-repo lane."""
    add_lane_work(fx["lane"])
    # a tree that is not a lane at all
    stranger = fx["lanes"] / "stranger"
    stranger.mkdir()
    proc = run_script(patch20, "close-lane.sh", "stranger", fx)
    assert proc.returncode == 2
    assert "LANE.json is missing" in proc.stderr
    # a nested path under a lane is not the lane (the scope guard refuses to
    # rm -rf anything but a direct child of the lanes root)
    proc = run_script(
        patch20,
        "close-lane.sh",
        "alpha",
        fx,
        env_extra={"R3_LANE_DIR": str(fx["lane"] / "src")},
    )
    assert proc.returncode == 2
    assert "direct child" in proc.stderr
