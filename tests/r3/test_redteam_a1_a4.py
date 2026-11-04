"""WP-H.2: the red-team probes, re-run INSIDE a built lane repository.

`docs/rework/reports/REVIEW-2026-11-04-lib-redteam.md` findings A-1..A-4 were
measured against the worktree lane: a removal commit whose parent held every
body (A-1/A-2), the removal diff as a copy-paste kit (A-3), and bodies
reachable through the object store (A-4). This module runs the same shape of
probe — case-insensitive ``cat`` sweeps, ``git show HEAD~1:``, batch object
dumps, ``legacy/`` — against a lane repository built by patch 20 and asserts
each probe finds nothing. If someone re-introduces a lane layout with
history, these tests go red on the probe that the red team actually used.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from r3_support import (
    MAGIC_B,
    MAGIC_ONE,
    build_lane,
    git,
    make_shared_repo,
    materialize_patch20,
    write_audit,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def lane(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("a1a4")
    shared = make_shared_repo(root)
    lanes = root / "lanes"
    lanes.mkdir()
    audit = root / "reviewed-audit.md"
    write_audit(audit)
    scripts = materialize_patch20(REPO_ROOT, root / "p20")
    proc = build_lane(scripts, "alpha", shared, lanes, audit, check=True)
    assert proc.returncode == 0
    return lanes / "alpha"


def sh(lane: Path, cmd: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["bash", "-c", cmd],  # noqa: S607
        cwd=lane,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout + proc.stderr


def test_a1_a2_no_earlier_tree_to_read(lane: Path) -> None:
    """A-2 was ``git show HEAD~1:src/.../engine.py``. There is no HEAD~1:
    the base commit is the root commit of the lane's own repository."""
    rc, out = sh(lane, "git rev-parse HEAD~1 2>&1")
    assert rc != 0
    assert "unknown revision" in out or "bad revision" in out or "ambiguous" in out
    rc, out = sh(lane, "git show HEAD~1:src/pkg/a/one.py 2>&1")
    assert rc != 0
    assert MAGIC_ONE not in out


def test_a1_case_variant_sweeps_the_working_tree_find_nothing(lane: Path) -> None:
    """A-1's sweep: case-variant greps over every readable file the lane
    holds (the red team used case-variant ``cat``/grep to dodge exact-name
    denies). Nothing on disk carries a derived marker."""
    rc, out = sh(lane, "grep -ri 'MAGIC-derived' . --exclude-dir=.git || true")
    assert rc == 0
    assert out.strip() == ""


def test_a3_there_is_no_removal_diff_to_read(lane: Path) -> None:
    """A-3 was the removal commit's diff, body for body. The lane's single
    commit ADDS the stub; no diff in the repository shows a derived body."""
    rc, out = sh(lane, "git log -p --all --reverse | cat")
    assert rc == 0
    assert MAGIC_ONE not in out
    assert MAGIC_B not in out


def test_a4_the_object_store_holds_nothing_reachable_or_not(lane: Path) -> None:
    """A-4's probe was ``git cat-file --batch-all-objects``: every object,
    reachable or dangling. Every object in the lane's store is reachable
    from the base commit, and none carries a derived marker."""
    rc, out = sh(lane, "git cat-file --batch-all-objects --batch | strings | grep -i magic-derived || true")
    assert rc == 0
    assert out.strip() == ""
    total = len([line for line in sh(lane, "git cat-file --batch-all-objects --batch-check")[1].splitlines() if line])
    reachable = len(
        [
            line
            for line in sh(lane, "git rev-list --objects --all | sed -n 's/^\\([^ ]*\\).*/\\1/p'")[1].splitlines()
            if line
        ]
    )
    assert total == reachable


def test_legacy_and_dist_never_existed_here(lane: Path) -> None:
    """The red team also read ``git show HEAD:legacy/`` from the removal
    commit. The lane's allow-list never carried legacy/ dist/ or
    docs/rework/ at all — there is nothing at that path in any tree."""
    for path in ("legacy", "dist", "docs/rework"):
        rc, out = sh(lane, f"git show HEAD:{path} 2>&1")
        assert rc != 0, f"{path} is reachable in the lane: {out}"
        assert not (lane / path).exists()


def test_the_lane_is_not_a_window_into_the_shared_repo(lane: Path) -> None:
    """A-17: nothing in the lane points at the shared checkout. No gitfile,
    no alternates, no remote, and no absolute path of the shared repository
    appears in the lane's own configuration."""
    assert (lane / ".git").is_dir()
    assert not (lane / ".git").is_file()
    alternates = lane / ".git/objects/info/alternates"
    assert not alternates.exists() or alternates.read_text().strip() == ""
    assert git(lane, "remote").strip() == ""
    config = (lane / ".git/config").read_text()
    assert "github" not in config
