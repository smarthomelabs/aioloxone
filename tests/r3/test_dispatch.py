"""``scripts/r3/dispatch.sh``: the orchestrator's R.3 lane setup (WP-G.1,
reworked for lane repositories by WP-H.2).

The findings this pins, and where WP-H.2 moved them:

* **G-15 / G-14** — dispatch refuses while the shared checkout sits on a
  feature branch, while ``core.bare`` is ``true`` (twice, via a leaked
  ``GIT_DIR``), and while ``git worktree list`` holds prunable or stray
  trees. Each refusal is pinned **separately** (package prompt, non-vacuity
  row): deleting one check must fail exactly its test. WP-H.2 tightened
  "stray" to ``$SHARED`` + ``$SHARED/.wt/**`` only (finding A-17): lanes are
  separate repositories outside the checkout now, and anything else
  registered is an unaccounted second tree.
* **A-1..A-4** — the lane is now a fresh separate repository built by
  ``build-lane-repo.sh`` (see test_build_lane_repo.py); dispatch records the
  lane and prints a start line that pins the lane's control files through the
  environment (finding G-3): ``R3_FORBIDDEN_SHA256``, ``R3_REMOVAL`` (the
  lane's single base commit) and ``R3_PREREWRITE``.
* **A-7** — dispatch writes **no** ``.r3-targets`` (WP-H.3 took the judged set
  away from the lane; the blocking gate rebuilds it from the runbook row, the
  hash-verified ``.r3-forbidden`` and the imported branch's diff).
* **G-4** — no mid-session hand-off any more: the removal of the derived
  bodies happened when the lane repository was BUILT (its history never
  held them), and the import-side preamble commit (test_import_close_lane.py)
  is what a reviewer reads as the removal.

Everything runs against the synthetic repository of ``r3_support`` and the
scripts materialised from the shipped chain — 20, then 24, then 25, the order
``docs/provenance/proposed-patches/README.md`` states — never the real
repository or lanes root.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest
from r3_support import (
    git,
    git_commit,
    lane_env,
    make_shared_repo,
    materialize_patch25,
    parse_state,
    write_audit,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def patch20(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The shipped chain: patch 20, patch 24's verifier, patch 25's gate."""
    return materialize_patch25(REPO_ROOT, tmp_path_factory.mktemp("chain-dispatch"))


@pytest.fixture
def fx(tmp_path: Path) -> dict[str, Path]:
    shared = make_shared_repo(tmp_path)
    lanes = tmp_path / "lanes"
    lanes.mkdir()
    audit = tmp_path / "reviewed-audit.md"
    write_audit(audit)
    return {"shared": shared, "lanes": lanes, "audit": audit}


def dispatch(
    patch20: Path,
    fx_map: dict[str, Path],
    *args: str,
    env_extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(patch20 / "dispatch.sh"), *args],  # noqa: S607
        cwd=fx_map["shared"],
        capture_output=True,
        text=True,
        env=lane_env(fx_map["shared"], fx_map["lanes"], fx_map["audit"], **(env_extra or {})),
        check=False,
    )


# ---------------------------------------------------------------------------
# the three shared-checkout refusals, each separately (G-15, G-14)
# ---------------------------------------------------------------------------


def test_refuses_when_core_bare_is_true(fx: dict[str, Path], patch20: Path) -> None:
    git(fx["shared"], "config", "core.bare", "true")
    proc = dispatch(patch20, fx, "--dry-run", "alpha")
    assert proc.returncode == 2
    assert "core.bare" in proc.stderr


def test_refuses_when_shared_is_not_on_the_base_branch(fx: dict[str, Path], patch20: Path) -> None:
    git(fx["shared"], "checkout", "-q", "-b", "feature/late")
    proc = dispatch(patch20, fx, "--dry-run", "alpha")
    assert proc.returncode == 2
    assert "feature/late" in proc.stderr
    assert "main" in proc.stderr


def test_refuses_prunable_worktrees(fx: dict[str, Path], patch20: Path) -> None:
    doomed = fx["shared"].parent / "smoke-wt"
    git(fx["shared"], "worktree", "add", "--detach", str(doomed), "HEAD")
    subprocess.run(["rm", "-rf", str(doomed)], check=True)  # noqa: S607
    proc = dispatch(patch20, fx, "--dry-run", "alpha")
    assert proc.returncode == 2
    assert "prunable" in proc.stderr


def test_refuses_a_worktree_outside_the_managed_area(fx: dict[str, Path], patch20: Path) -> None:
    """A-17's tightened rule: during the window only $SHARED and $SHARED/.wt
    may hold a registered tree."""
    stray = fx["shared"].parent / "scratch" / "looks-harmless"
    stray.parent.mkdir()
    git(fx["shared"], "worktree", "add", "--detach", str(stray), "HEAD")
    proc = dispatch(patch20, fx, "--dry-run", "alpha")
    assert proc.returncode == 2
    assert "outside" in proc.stderr
    assert "scratch/looks-harmless" in proc.stderr


def test_accepts_a_worktree_inside_the_managed_wt_area(fx: dict[str, Path], patch20: Path) -> None:
    managed = fx["shared"] / ".wt" / "import-R.3-beta"
    git(fx["shared"], "worktree", "add", "--detach", str(managed), "HEAD")
    proc = dispatch(patch20, fx, "--dry-run", "alpha")
    assert proc.returncode == 0, proc.stderr
    git(fx["shared"], "worktree", "remove", "--force", str(managed))


def test_refuses_unknown_lane(fx: dict[str, Path], patch20: Path) -> None:
    proc = dispatch(patch20, fx, "--dry-run", "gamma")
    assert proc.returncode == 2
    assert "not a lane of the table" in proc.stderr


def test_refuses_a_lane_row_that_owns_nothing(fx: dict[str, Path], patch20: Path) -> None:
    runbook = fx["shared"] / "docs/rework/queue/RUN-R.3.md"
    text = runbook.read_text(encoding="utf-8")
    runbook.write_text(text + "| 2 | `hollow` | none | none | — |\n", encoding="utf-8")
    git(fx["shared"], "add", "-A")
    git_commit(fx["shared"], "-q", "-m", "add a hollow row")
    proc = dispatch(patch20, fx, "--dry-run", "hollow")
    assert proc.returncode == 2
    assert "owns no src/ or tests/ paths" in proc.stderr


# ---------------------------------------------------------------------------
# dry-run writes nothing
# ---------------------------------------------------------------------------


def test_dry_run_writes_no_lane_and_no_state(fx: dict[str, Path], patch20: Path) -> None:
    proc = dispatch(patch20, fx, "--dry-run", "alpha")
    assert proc.returncode == 0, proc.stderr
    assert not (fx["lanes"] / "alpha").exists()
    assert not (fx["shared"] / ".r3-lane-state").exists()
    # exclude entries are only printed, not appended
    exclude = (fx["shared"] / ".git/info/exclude").read_text()
    assert ".r3-lane-state/" not in exclude
    assert "DRY" in proc.stdout


# ---------------------------------------------------------------------------
# the real dispatch
# ---------------------------------------------------------------------------


def test_dispatch_builds_lane_records_state_and_pins_the_host(fx: dict[str, Path], patch20: Path) -> None:
    proc = dispatch(patch20, fx, "alpha")
    assert proc.returncode == 0, proc.stderr
    lane = fx["lanes"] / "alpha"
    assert lane.is_dir()
    assert git(lane, "rev-list", "--all", "--count").strip() == "1"

    # A-7 (WP-H.3): no target file is written into the lane and none is
    # excluded, because the lane must hold no input to the blocking gate. Its
    # row is still visible to it: LANE.json is tracked and mode 444.
    assert not (lane / ".r3-targets").exists()
    assert ".r3-targets" not in (lane / ".git/info/exclude").read_text()
    manifest = json.loads((lane / "LANE.json").read_text())
    assert manifest["targets"] == ["src/pkg/a/one.py", "src/pkg/keep.py", "tests/test_one.py"]
    assert git(lane, "status", "--porcelain") == ""  # markers invisible

    # orchestrator state
    state = parse_state((fx["shared"] / ".r3-lane-state/alpha").read_text())
    assert state["lane"] == "alpha"
    assert state["repo"] == str(lane)
    assert state["base_sha"] == git(fx["shared"], "rev-parse", "main").strip()
    assert state["lane_commit"] == git(lane, "rev-parse", "HEAD").strip()
    assert state["forbidden_sha256"] == hashlib.sha256((lane / ".r3-forbidden").read_bytes()).hexdigest()
    # the state directory never dirties git status
    assert ".r3-lane-state/" in (fx["shared"] / ".git/info/exclude").read_text()
    assert git(fx["shared"], "status", "--porcelain") == ""

    # the start line: pins the control files through the environment, cds
    # into the LANE repository, connects no MCP, and names the follow-ups
    out = proc.stdout
    lane_commit_sha = git(lane, "rev-parse", "HEAD").strip()
    forbidden_sha = hashlib.sha256((lane / ".r3-forbidden").read_bytes()).hexdigest()
    assert f'cd "{lane}"' in out
    assert f"R3_FORBIDDEN_SHA256={forbidden_sha}" in out
    assert f"R3_REMOVAL={lane_commit_sha}" in out
    assert "R3_PREREWRITE=" in out
    assert "--strict-mcp-config" in out
    assert "sandbox-run.sh" in out
    assert "dispatch.sh --gate alpha" in out
    assert "import-lane.sh alpha" in out
    assert "close-lane.sh alpha" in out


def test_dispatch_refuses_an_existing_lane(fx: dict[str, Path], patch20: Path) -> None:
    (fx["lanes"] / "alpha").mkdir()
    proc = dispatch(patch20, fx, "alpha")
    assert proc.returncode == 2
    assert "already exists" in proc.stderr


def test_dispatch_refuses_an_existing_import_branch(fx: dict[str, Path], patch20: Path) -> None:
    git(fx["shared"], "branch", "wp/R.3-alpha", "main")
    proc = dispatch(patch20, fx, "alpha")
    assert proc.returncode == 2
    assert "wp/R.3-alpha" in proc.stderr


# ---------------------------------------------------------------------------
# gate mode
# ---------------------------------------------------------------------------


def test_gate_mode_refuses_without_a_lane(fx: dict[str, Path], patch20: Path) -> None:
    proc = dispatch(patch20, fx, "--gate", "alpha")
    assert proc.returncode == 2
    assert "no lane repository" in proc.stderr


def test_gate_mode_hands_over_to_gate_sh(fx: dict[str, Path], patch20: Path) -> None:
    # after a real dispatch the lane exists, so --gate execs gate.sh; the
    # synthetic shared checkout has no scripts/provenance/run_gate.sh (the
    # gate is WP-H.3's subject) — the hand-over must be gate.sh's own
    # failure, not dispatch's "no lane repository" refusal.
    assert dispatch(patch20, fx, "alpha").returncode == 0
    proc = dispatch(patch20, fx, "--gate", "alpha")
    assert proc.returncode != 0
    assert "no lane repository" not in proc.stderr
    assert "gate" in (proc.stdout + proc.stderr).lower()
