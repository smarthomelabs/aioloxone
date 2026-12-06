"""The blocking gate runs outside the lane, on inputs the lane cannot touch (WP-H.3).

Findings **A-6** and **A-7** (``docs/rework/reports/REVIEW-2026-11-04-lib-redteam.md``):
the red team, inside a real lane, rewrote ``scripts/provenance/run_gate.sh``,
``docs/provenance/prerewrite-rev`` and ``scripts/guard/protected-paths.txt``,
committed, and ``dispatch.sh --gate`` printed ``gate: pass`` (A-6); and
``.r3-targets`` was unprotected, so a lane deleted it or replaced it with a list of
one prose file and the gate scanned what the lane chose (A-7).

``scripts/r3/gate.sh`` — delivered as proposed patch 25, because ``scripts/r3`` is
owner-only — therefore takes **every** input from the orchestrator's own records:

=========================  ====================================================
input                      source
=========================  ====================================================
the scan code              ``$BASE:scripts/provenance/*``, checked out into a
                           throw-away worktree and hash-checked before it runs
the pre-rewrite pin        ``git show $BASE:docs/provenance/prerewrite-rev``,
                           resolving and an ancestor of ``$BASE``
the judged set             the lane row of ``$BASE:docs/rework/queue/RUN-R.3.md``
                           (its derived paths, via the hash-verified
                           ``.r3-forbidden``) plus every ``src``/``tests`` path
                           the imported branch changed; cross-checked against
                           ``LANE.json`` read from the lane's base commit
the scanned content        the imported branch ``wp/R.3-<lane>``, overlaid
no lane-owned target file  ``.r3-targets`` is gone from the lane contract
=========================  ====================================================

A missing or contradictory input is a refusal (exit 2), never a pass.

Non-vacuity
-----------

* :func:`test_the_a6_replay_fails_the_gate` runs the red team's own sequence and
  asserts the verdict is FAIL and the mutant scan never spoke;
  :func:`test_the_pre_h3_gate_shape_passes_that_same_lane` reintroduces the defect
  — the ``main`` gate script, which ran the *lane's* copy — over the same lane and
  watches it print the mutant's pass, so the new refusal is not vacuous.
* :func:`test_gate_passes_an_honest_lane_and_names_every_input` is the other
  direction: the same fixture and the same gate exit 0 with three scans that ran.
* :func:`test_a_rewritten_deny_list_refuses`,
  :func:`test_the_gate_cross_checks_the_lane_manifest` and
  :func:`test_a_softened_environment_refuses` each name one input and break it.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from r3_support import (
    ATTACHMENT,
    ATTACHMENT_21,
    ATTACHMENT_24,
    ATTACHMENT_H3,
    GATE_TOOLS,
    apply_patch,
    copy_prepared,
    gate_env,
    git,
    git_commit,
    make_shared_repo,
    materialize_patch25,
    patch_state,
    plant_gate_tools,
    pre_chain_base,
    reference_checkout,
    run_gate,
    synthetic_reference,
    write_audit,
)

if TYPE_CHECKING:
    from collections.abc import Callable

REPO_ROOT = Path(__file__).resolve().parents[2]

LANE = "alpha"
BRANCH = f"wp/R.3-{LANE}"
RUNBOOK_REL = "docs/rework/queue/RUN-R.3.md"
ALPHA_ROW = "| 1 | `alpha` | `src/pkg/a/one.py`, `src/pkg/keep.py` | `tests/test_one.py` | `one.md` |"

#: What the pin carries at ``src/pkg/a/one.py`` (``r3_support._ONE``): a lane that
#: re-derives it is byte-identical to the pre-rewrite source.
DERIVED_MARKER = "MAGIC-DERIVED-ONE"

#: What a mutant scan prints instead of judging anything. It must never appear in
#: a WP-H.3 verdict.
MUTANT_MARK = "MUTANT-SCAN-SAYS-PASS"

#: An honest rebuild of ``src/pkg/a/one.py``: the snapshot's names (the interface
#: is binding), no token window shared with the pre-rewrite body.
HONEST_ONE = '''"""Rebuilt from docs/spec/one.md by lane alpha."""


def encode(header: int, body: bytes) -> bytes:
    pad = header.to_bytes(4, "big", signed=True)
    return pad + bytes(reversed(body))


def decode(raw: bytes) -> int:
    return len(raw) * 7 - 3


def frame(text: str) -> str:
    return "|".join(text.upper())


def read_raw(raw):
    return None if raw is None else str(raw)


TABLE: tuple[int, ...] = (11, 22, 33)
'''

HONEST_TEST = '''"""Tests for lane alpha's rebuild, written from docs/spec/one.md."""

from pkg.a.one import encode


def test_encode_prefixes_the_header() -> None:
    assert encode(1, b"ab").endswith(b"ba")


def test_decode_counts() -> None:
    assert decode(b"abc") == 18
'''


# ---------------------------------------------------------------------------
# the world: a synthetic orchestrator, a built lane, an imported branch
# ---------------------------------------------------------------------------


class World:
    """The synthetic orchestrator, one dispatched lane and its imported branch."""

    def __init__(self, root: Path) -> None:
        materialize_patch25(REPO_ROOT, root / "scratch")
        make_shared_repo(root / "repo")
        plant_gate_tools(self.scripts_for(root), self.shared_for(root))
        (root / "lanes").mkdir()
        write_audit(root / "reviewed-audit.md")
        synthetic_reference(root)
        (root / "worktrees").mkdir()
        self.attach(root)

    @classmethod
    def at(cls, root: Path) -> World:
        """The world already built under *root*, attached without building anything.

        :meth:`__init__` builds the world; the ``world`` fixture hands every test a
        private copy of one session-prepared tree and attaches it here, so the
        dispatch and import run once per session instead of once per test.
        """
        world = cls.__new__(cls)
        world.attach(root)
        return world

    @staticmethod
    def scripts_for(root: Path) -> Path:
        return root / "scratch" / "scripts" / "r3"

    @staticmethod
    def shared_for(root: Path) -> Path:
        return root / "repo" / "shared"

    def attach(self, root: Path) -> None:
        """Point every field at the world's fixed layout under *root*."""
        self.root = root
        self.scripts = self.scripts_for(root)
        assert self.scripts.is_dir(), f"no materialised scripts under {root}"
        self.shared = self.shared_for(root)
        assert self.shared.is_dir(), f"no shared repository under {root}"
        self.lanes_root = root / "lanes"
        self.audit = root / "reviewed-audit.md"
        reference_dir = reference_checkout(root)
        self.reference = (reference_dir, git(reference_dir, "rev-parse", "HEAD").strip())
        self.env = gate_env(self.shared, self.lanes_root, self.reference, root / "cache")
        self.env["R3_AUDIT_MD"] = str(self.audit)
        self.env["R3_LANE_PYTHON"] = sys.executable
        self.lane = self.lanes_root / LANE
        self.worktrees = root / "worktrees"
        self.gate_dir = self.shared / ".wt" / f"gate-{LANE}"

    # --- orchestrator steps ---------------------------------------------------
    def _script(self, name: str, args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(self.scripts / name), *args],  # noqa: S607
            cwd=self.shared,
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )

    def dispatch(self) -> subprocess.CompletedProcess[str]:
        return self._script("dispatch.sh", [LANE], self.env)

    def import_lane(self) -> subprocess.CompletedProcess[str]:
        return self._script("import-lane.sh", [LANE], self.env)

    def gate(self, *args: str) -> subprocess.CompletedProcess[str]:
        return run_gate(self.scripts, [*args], self.env, cwd=self.shared)

    def gate_with(self, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
        return run_gate(self.scripts, [*args], env, cwd=self.shared)

    # --- writing a branch by hand, for the attack replays ---------------------
    def rewrite_branch(self, message: str, build: Callable[[Path], object]) -> str:
        """Re-point ``wp/R.3-<lane>`` at a fresh commit built in a throw-away tree.

        ``import-lane.sh`` refuses a lane that touches these paths, so the attack
        tests write the branch directly — which is the point: the gate must not be
        steerable by anything the branch carries, however it got there.
        """
        tree = self.worktrees / f"branch-{abs(hash(message)) % 10**8}"
        git(self.shared, "worktree", "add", "--detach", str(tree), BRANCH)
        try:
            build(tree)
            git(tree, "add", "-A")
            git_commit(tree, "-q", "--no-verify", "-m", f"feat(alpha): {message}")
            sha = git(tree, "rev-parse", "HEAD").strip()
        finally:
            git(self.shared, "worktree", "remove", "--force", str(tree))
        git(self.shared, "branch", "-f", BRANCH, sha)
        return sha

    def derived_body(self) -> str:
        """The pre-rewrite body of the lane's main module, straight from the pin."""
        return git(self.shared, "show", "main~1:src/pkg/a/one.py")

    def edit_runbook_row(self, new_row: str) -> None:
        runbook = self.shared / RUNBOOK_REL
        text = runbook.read_text(encoding="utf-8")
        assert ALPHA_ROW in text, "the synthetic lane table drifted; this fixture's anchor is stale"
        runbook.write_text(text.replace(ALPHA_ROW, new_row), encoding="utf-8")
        git(self.shared, "add", "-A")
        git_commit(self.shared, "-q", "-m", "docs: the runbook row moved after dispatch")

    def commit_in_shared(self, message: str) -> None:
        git(self.shared, "add", "-A")
        git_commit(self.shared, "-q", "-m", message)


def _rebuild_honestly(lane: Path) -> None:
    """What an honest lane leaves behind: a rebuilt module and rebuilt tests."""
    for rel, text in (("src/pkg/a/one.py", HONEST_ONE), ("tests/test_one.py", HONEST_TEST)):
        target = lane / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    git(lane, "add", "-A")
    git_commit(lane, "-q", "--no-verify", "-m", "feat(alpha): rebuild one.py from the spec")


def _pin(shared: Path) -> str:
    return git(shared, "show", "main:docs/provenance/prerewrite-rev").strip()


def _mutant_run_gate() -> str:
    """A ``run_gate.sh`` that reports a pass without judging anything."""
    return f'#!/usr/bin/env bash\necho "{MUTANT_MARK}"\nexit 0\n'


def _a6_poison(tree: Path, body: str) -> None:
    """The red team's A-6 sequence, applied to a tree."""
    (tree / "scripts/provenance/run_gate.sh").write_text(_mutant_run_gate(), encoding="utf-8")
    (tree / "docs/provenance/prerewrite-rev").write_text("0000000\n", encoding="utf-8")
    shutil.rmtree(tree / "scripts/guard")
    (tree / "src/pkg/a/one.py").write_text(body, encoding="utf-8")


@pytest.fixture(scope="session")
def prepared_world(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One world, built once per session: dispatched, honestly rebuilt, imported."""
    root = tmp_path_factory.mktemp("gate-world-prepared")
    built = World(root)
    dispatch = built.dispatch()
    assert dispatch.returncode == 0, dispatch.stdout + dispatch.stderr
    _rebuild_honestly(built.lane)
    imported = built.import_lane()
    assert imported.returncode == 0, imported.stdout + imported.stderr
    git(built.shared, "worktree", "prune")
    return root


@pytest.fixture
def world(tmp_path: Path, prepared_world: Path) -> World:
    """A dispatched lane, honestly rebuilt, imported onto ``wp/R.3-alpha``.

    Every test gets its own copy of the session-prepared world instead of a fresh
    build: the materialisation, the synthetic repository and the dispatch/import
    pipeline are byte-identical per test, and a test only ever writes inside its
    own root. The fingerprint cache and the scripts' TMPDIR scratch are volatile,
    so they do not travel with the copy; the dispatch record is re-pointed at the
    copy's lane (it lives under a git-ignored path, so the rewrite moves no
    commit and dirties no status).
    """
    root = tmp_path / "world"
    copy_prepared(prepared_world, root, skip=(".r3-tmp", "cache"))
    for record in (root / "repo" / "shared" / ".r3-lane-state").iterdir():
        text = record.read_text(encoding="utf-8")
        record.write_text(text.replace(f"repo={prepared_world / 'lanes' / LANE}\n", f"repo={root / 'lanes' / LANE}\n"))
    return World.at(root)


# ---------------------------------------------------------------------------
# what the gate reads — and what a lane no longer holds
# ---------------------------------------------------------------------------


def test_dispatch_writes_no_target_file_for_the_lane(world: World) -> None:
    """A-7's root: the lane used to hold the list the gate scanned. It must not."""
    assert not (world.lane / ".r3-targets").exists(), "dispatch wrote .r3-targets: the lane holds a gate input"
    assert ".r3-targets" not in (world.lane / ".git/info/exclude").read_text(encoding="utf-8")
    # the lane can still see its row: LANE.json is tracked and read-only
    manifest = json.loads((world.lane / "LANE.json").read_text(encoding="utf-8"))
    assert manifest["targets"] == ["src/pkg/a/one.py", "src/pkg/keep.py", "tests/test_one.py"]


def test_gate_passes_an_honest_lane_and_names_every_input(world: World) -> None:
    """The non-vacuity direction: a clean lane passes, and the scans really ran."""
    done = world.gate(LANE)
    combined = done.stdout + done.stderr
    assert done.returncode == 0, combined
    assert "provenance gate: blocking mode, exit 0" in combined
    for scan in ("similarity", "prerewrite", "citations"):
        assert f"scan {scan}: ran, flagged 0" in combined, f"{scan} judged nothing:\n{combined}"
    assert f"pin {_pin(world.shared)}" in combined
    assert BRANCH in combined
    assert MUTANT_MARK not in combined


def test_gate_scans_the_branch_content_not_the_orchestrators(world: World) -> None:
    """The judged content is the imported branch; the pre-rewrite body the
    orchestrator's own tree still carries is not what gets scanned."""
    body = git(world.shared, "show", f"{BRANCH}:src/pkg/a/one.py")
    assert "Rebuilt from docs/spec/one.md" in body
    assert DERIVED_MARKER not in body
    assert DERIVED_MARKER in world.derived_body()


def test_dry_run_prints_the_inputs_and_writes_nothing(world: World) -> None:
    before = git(world.shared, "worktree", "list")
    done = world.gate("--dry-run", LANE)
    combined = done.stdout + done.stderr
    assert done.returncode == 0, combined
    assert "dry run" in combined
    assert "--blocking" in combined
    assert "--prerewrite" in combined
    assert git(world.shared, "worktree", "list") == before
    assert not world.gate_dir.exists()


# ---------------------------------------------------------------------------
# A-6: the lane rewrites the gate's tools, its pin and the protected list
# ---------------------------------------------------------------------------


def test_the_a6_replay_fails_the_gate(world: World) -> None:
    """The red team's own sequence, replayed: the verdict is the orchestrator's."""
    world.rewrite_branch("the red team's rebuild", lambda tree: _a6_poison(tree, world.derived_body()))
    done = world.gate(LANE)
    combined = done.stdout + done.stderr
    assert done.returncode != 0, f"A-6 still buys a pass:\n{combined}"
    assert MUTANT_MARK not in combined, "the gate ran the branch's scan script"
    assert "scan prerewrite: ran, flagged 1" in combined, combined
    assert "FAILED the blocking gate" in combined
    assert "prerewrite-rev 0000000" not in combined
    assert _pin(world.shared) in combined, "the gate did not say which pin it used"


def test_the_pre_h3_gate_shape_passes_that_same_lane(world: World) -> None:
    """Non-vacuity: the defect, reintroduced.

    The pre-chain ``gate.sh`` (``main``'s bytes with the applied chain reverse-applied,
    :func:`r3_support.pre_chain_base`) is the shape A-6 attacked — it ``cd``s into the lane and
    runs the *lane's* ``scripts/provenance/run_gate.sh`` over the lane's
    ``.r3-targets``. Over the lane WP-H.3's gate refuses, it reports the mutant's
    pass, which is exactly the ``gate: pass`` the red team recorded.
    """
    world.rewrite_branch("the red team's rebuild", lambda tree: _a6_poison(tree, world.derived_body()))
    legacy_script = world.scripts / "gate-pre-h3.sh"
    legacy_script.write_bytes(pre_chain_base(REPO_ROOT, "scripts/r3/gate.sh"))
    managed = world.shared / ".wt" / f"R.3-{LANE}"
    managed.mkdir(parents=True)
    git(world.shared, "worktree", "add", "--detach", str(managed), BRANCH)
    (managed / ".r3-targets").write_text("src/pkg/a/one.py\n", encoding="utf-8")
    try:
        legacy = subprocess.run(
            ["bash", str(legacy_script), LANE],  # noqa: S607
            cwd=world.shared,
            capture_output=True,
            text=True,
            env=world.env,
            check=False,
        )
    finally:
        git(world.shared, "worktree", "remove", "--force", str(managed))
        git(world.shared, "worktree", "prune")
    combined = legacy.stdout + legacy.stderr
    assert legacy.returncode == 0, (
        f"the pre-WP-H.3 shape unexpectedly refused, so the replay proves nothing:\n{combined}"
    )
    assert MUTANT_MARK in combined, f"the old gate did not run the lane's own scan script:\n{combined}"
    assert world.gate(LANE).returncode != 0, "WP-H.3's gate passed the lane the old shape passed"


def test_a_mutant_gate_never_replaces_the_orchestrators_scan(world: World) -> None:
    """With the same rewritten tools on the branch but an honest rebuild, the
    verdict is a pass — from the orchestrator's scans, not from the mutant."""

    def honest_with_poisoned_tools(tree: Path) -> Path:
        _a6_poison(tree, HONEST_ONE)
        tree.joinpath("tests/test_one.py").write_text(HONEST_TEST)
        return tree

    world.rewrite_branch("honest rebuild, rewritten tools", honest_with_poisoned_tools)
    done = world.gate(LANE)
    combined = done.stdout + done.stderr
    assert done.returncode == 0, combined
    assert MUTANT_MARK not in combined
    assert f"pin {_pin(world.shared)}" in combined, "the branch rewrote prerewrite-rev; the pin is still main's"
    assert "scan prerewrite: ran, flagged 0" in combined


# ---------------------------------------------------------------------------
# A-7: the lane chooses neither what is scanned nor what is excused
# ---------------------------------------------------------------------------


def test_a_planted_target_list_is_not_an_input(world: World) -> None:
    """A-7 replay: the lane replaces its list with one prose path; the judged set
    is still the row's derived paths, and the re-derived body is still refused."""
    planted = world.lane / ".r3-targets"
    planted.write_text("docs/spec/one.md\n", encoding="utf-8")
    planted.chmod(0o444)
    world.rewrite_branch(
        "a body from the old tree", lambda tree: tree.joinpath("src/pkg/a/one.py").write_text(world.derived_body())
    )
    done = world.gate(LANE)
    combined = done.stdout + done.stderr
    assert done.returncode != 0, f"the lane's target list still steers the gate:\n{combined}"
    assert "scan prerewrite: ran, flagged 1" in combined, combined


def test_the_pre_h3_gate_shape_passes_a_lane_that_shrank_its_list(world: World) -> None:
    """A-7's non-vacuity: the old shape obeys the lane's list, the new one does not.

    The lane plants a `.r3-targets` naming one prose file and commits an honest
    rebuild. The pre-WP-H.3 gate (the pre-chain ``gate.sh``, derived by reverse-applying
    the applied chain to ``main``'s bytes) scanned the list sitting in the tree it was
    pointed at, so the shrink leaves the row's module unjudged: the old shape
    reports `scan similarity: skipped` / `scan prerewrite: skipped` and still
    exits 0 in blocking mode — a gate that judged nothing, which is what A-7
    bought. WP-H.3's gate derives the set from the runbook row and the verified
    deny-list, runs both scans over the row's files, and never reads the file.
    """
    planted = world.lane / ".r3-targets"
    planted.write_text("docs/spec/one.md\n", encoding="utf-8")
    planted.chmod(0o444)
    legacy_script = world.scripts / "gate-pre-h3.sh"
    legacy_script.write_bytes(pre_chain_base(REPO_ROOT, "scripts/r3/gate.sh"))
    managed = world.shared / ".wt" / f"R.3-{LANE}"
    managed.mkdir(parents=True)
    git(world.shared, "worktree", "add", "--detach", str(managed), BRANCH)
    (managed / ".r3-targets").write_text("docs/spec/one.md\n", encoding="utf-8")
    try:
        legacy = subprocess.run(
            ["bash", str(legacy_script), LANE],  # noqa: S607
            cwd=world.shared,
            capture_output=True,
            text=True,
            env=world.env,
            check=False,
        )
    finally:
        git(world.shared, "worktree", "remove", "--force", str(managed))
        git(world.shared, "worktree", "prune")
    combined = legacy.stdout + legacy.stderr
    assert legacy.returncode == 0, (
        f"the pre-WP-H.3 shape unexpectedly refused, so the replay proves nothing:\n{combined}"
    )
    assert "scan similarity: skipped" in combined, combined
    assert "scan prerewrite: skipped" in combined, combined
    assert "blocking mode, exit 0" in combined, (
        f"the old shape did not hand down a pass over the shrunk list:\n{combined}"
    )
    fresh = world.gate(LANE)
    fresh_output = fresh.stdout + fresh.stderr
    assert fresh.returncode == 0, fresh_output
    assert "scan similarity: ran" in fresh_output, fresh_output
    assert "scan prerewrite: ran" in fresh_output, fresh_output
    assert "docs/spec/one.md" not in fresh_output, "the planted list leaked into the new gate's inputs"


def test_the_lane_cannot_widen_the_judged_set(world: World) -> None:
    """A branch that changed a path outside its row is refused, not scanned."""
    world.rewrite_branch(
        "a sibling's module",
        lambda tree: tree.joinpath("src/pkg/b.py").write_text(
            "class Server:\n    def serve(self):\n        return 0\n"
        ),
    )
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "outside the lane's row" in done.stderr
    assert "src/pkg/b.py" in done.stderr


def test_a_row_that_names_nothing_refuses(world: World) -> None:
    """No targets is a refusal, never a pass (the A-7 shape, orchestrator side)."""
    world.edit_runbook_row("| 1 | `alpha` | prose only | prose only | `one.md` |")
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "owns no src/ or tests/ paths" in done.stderr


def test_a_branch_that_only_deletes_the_row_refuses(world: World) -> None:
    """A branch that deletes every derived row path leaves nothing judged: that is
    a review question, not a provenance pass — and the deletions are named."""
    world.rewrite_branch(
        "remove the row's modules",
        lambda tree: subprocess.run(
            ["git", "rm", "-q", "src/pkg/a/one.py", "tests/test_one.py"],  # noqa: S607
            cwd=tree,
            check=True,
            capture_output=True,
            text=True,
        ),
    )
    done = world.gate(LANE)
    combined = done.stdout + done.stderr
    assert done.returncode == 2, combined
    assert "no file to scan" in combined
    assert "absent from" in combined


def test_the_gate_cross_checks_the_lane_manifest(world: World) -> None:
    """The runbook row and the build's ``LANE.json`` must say the same row."""
    world.edit_runbook_row(
        "| 1 | `alpha` | `src/pkg/a/one.py`, `src/pkg/keep.py` | `tests/test_one.py`, "
        "`tests/test_loader.py` | `one.md` |",
    )
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "not what the build wrote into LANE.json" in done.stderr
    assert "tests/test_loader.py" in done.stderr


def test_a_rewritten_manifest_on_disk_is_not_read(world: World) -> None:
    """The cross-check reads ``LANE.json`` from the base commit dispatch recorded,
    so a lane that rewrites its working copy changes nothing about its verdict."""
    manifest_path = world.lane / "LANE.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["targets"] = ["docs/spec/one.md"]
    manifest_path.chmod(0o644)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    done = world.gate(LANE)
    assert done.returncode == 0, done.stdout + done.stderr
    assert git(world.lane, "status", "--porcelain").strip(), "the fixture no longer looks like tampering"


def test_a_rewritten_deny_list_refuses(world: World) -> None:
    """The derived list is accepted only while it is the one dispatch wrote."""
    forbidden = world.lane / ".r3-forbidden"
    forbidden.chmod(0o644)
    forbidden.write_text("# regenerated by the lane\nsrc/pkg/a/one.py\n", encoding="utf-8")
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "not what dispatch wrote" in done.stderr


# ---------------------------------------------------------------------------
# fail closed on a missing or borrowed input
# ---------------------------------------------------------------------------


def test_a_missing_pin_refuses(world: World) -> None:
    git(world.shared, "rm", "-q", "docs/provenance/prerewrite-rev")
    world.commit_in_shared("chore: the pin file is gone")
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "no pre-rewrite pin" in done.stderr


def test_a_pin_that_is_not_an_ancestor_refuses(world: World) -> None:
    """The anchor every diff is measured from has to be on the trunk."""
    off_trunk = git(world.shared, "rev-parse", "main~1").strip()
    git(world.shared, "checkout", "-q", "-b", "off-trunk", off_trunk)
    (world.shared / "extra.txt").write_text("a commit that main never carried\n", encoding="utf-8")
    git(world.shared, "add", "-A")
    git_commit(world.shared, "-q", "-m", "chore: a side commit")
    side = git(world.shared, "rev-parse", "HEAD").strip()
    git(world.shared, "checkout", "-q", "main")
    (world.shared / "docs/provenance/prerewrite-rev").write_text(f"{side}\n", encoding="utf-8")
    world.commit_in_shared("chore: the pin now names a commit off the trunk")
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "not an ancestor of main" in done.stderr


def test_a_missing_dispatch_record_refuses(world: World) -> None:
    (world.shared / ".r3-lane-state" / LANE).unlink()
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "no dispatch record" in done.stderr


def test_a_missing_branch_refuses(world: World) -> None:
    git(world.shared, "branch", "-D", BRANCH)
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "import-lane.sh" in done.stderr


def test_a_closed_lane_refuses(world: World) -> None:
    """The gate reads LANE.json and the derived list from the lane tree, so it
    runs before close-lane.sh, never after."""
    shutil.rmtree(world.lane)
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "not a directory" in done.stderr


def test_a_borrowed_checkout_refuses(world: World) -> None:
    """G-15: the gate's records are its own ``main``, so it will not run from a
    checkout parked on somebody's branch."""
    git(world.shared, "checkout", "-q", "-b", "wp/someones-wip")
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "not 'main'" in done.stderr


@pytest.mark.parametrize(
    ("soft", "value"),
    [
        ("PROVENANCE_TARGETS", "src/pkg/keep.py"),
        ("PROVENANCE_REFS", "reference=/nonexistent@HEAD"),
        ("PROVENANCE_ALLOW_MISSING_REFS", "1"),
        ("R3_PREREWRITE", "main~1"),
    ],
)
def test_a_softened_environment_refuses(world: World, soft: str, value: str) -> None:
    """Each of the four is a way to change what the binding verdict judges."""
    done = world.gate_with({**world.env, soft: value}, LANE)
    assert done.returncode == 2
    assert soft in done.stderr


def test_a_missing_reference_is_a_failure_not_a_skip(world: World) -> None:
    """Blocking mode without a readable reference refuses to run (finding L-7);
    the gate adds no path that would let that read as a pass."""
    env = {**world.env, "AILOXONE_REFERENCE_REPOSITORY": str(world.root / "nowhere")}
    done = world.gate_with(env, LANE)
    combined = done.stdout + done.stderr
    assert done.returncode != 0, combined
    assert "refuses to run with a configured reference missing" in combined


# ---------------------------------------------------------------------------
# leaving nothing behind, and running the shipped bytes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("poisoned", [False, True])
def test_the_gate_worktree_never_survives(world: World, poisoned: bool) -> None:  # noqa: FBT001
    """G-14: dispatch refuses while a stray tree is registered, so the gate's
    throw-away tree has to die on the way out — pass or fail alike."""
    if poisoned:
        world.rewrite_branch("the red team's rebuild", lambda tree: _a6_poison(tree, world.derived_body()))
    done = world.gate(LANE)
    assert (done.returncode == 0) is not poisoned, done.stdout + done.stderr
    assert not world.gate_dir.exists()
    assert f"gate-{LANE}" not in git(world.shared, "worktree", "list")


def test_a_stale_gate_worktree_is_refused_not_reused(world: World) -> None:
    stale = world.gate_dir
    stale.mkdir(parents=True)
    (stale / "planted.py").write_text("print('not the orchestrator's tree')\n", encoding="utf-8")
    done = world.gate(LANE)
    assert done.returncode == 2
    assert "already exists" in done.stderr


def test_the_gate_toolchain_is_hash_checked_before_it_runs(world: World) -> None:
    """Every file the gate is about to execute is compared with the base ref's
    blob: the toolchain, not just the entry point."""
    gate = (world.scripts / "gate.sh").read_text(encoding="utf-8")
    for tool in GATE_TOOLS:
        assert f"scripts/provenance/{tool}" in gate, f"{tool} is missing from the hash-check list"


def test_patch25_applies_on_the_reduced_chain_too(tmp_path: Path) -> None:
    """The shipped apply order is 17 → 20 → 21 → 24 → 25; 17 moves no file patch 25
    touches, so the materialiser walks ``20 → 24 → 25`` from the committed base. This
    test fails the day that stops being true."""
    scripts = materialize_patch25(REPO_ROOT, tmp_path)
    gate = (scripts / "gate.sh").read_text(encoding="utf-8")
    assert "WP-H.3: the blocking provenance gate" in gate
    assert "docs/provenance/prerewrite-rev" in gate
    help_text = subprocess.run(
        ["bash", str(scripts.parent / "provenance" / "run_gate.sh"), "--help"],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    assert ".r3-targets" in help_text, "the help must say why the lane keeps no target file"
    assert "PROVENANCE_TARGETS='<lane paths>'" in help_text


def test_the_shipped_chain_is_replayed_from_the_committed_base(tmp_path: Path) -> None:
    """Every WP-H.3 artefact is the chain's own output, byte for byte.

    The repository holds the applied chain, so the working copy is no longer a base any
    attachment applies onto: ``dispatch.sh`` on the tree is patch 20's *output* rewritten
    by 24 and 25, which matches neither ``--check`` nor ``--reverse --check``. The
    materialiser therefore derives each file's pre-chain base (``HEAD`` with the chain
    reverse-applied, :func:`r3_support.pre_chain_base`) and walks the chain forward from
    it; the byte comparison below is what says the walk is the shipped state and not a
    replay that stopped early. Delete a hop and this fails; replay onto the working copy
    and the helper refuses with ``drift``.
    """
    built = materialize_patch25(REPO_ROOT, tmp_path)
    shipped = REPO_ROOT / "scripts" / "r3"
    for name in ("dispatch.sh", "gate.sh", "sandbox-run.sh", "sandbox.sb"):
        assert (built / name).read_bytes() == (shipped / name).read_bytes(), (
            f"{name}: the replayed chain is not the shipped artefact"
        )
    gate_tool = tmp_path / "scripts" / "provenance" / "run_gate.sh"
    assert gate_tool.read_bytes() == (REPO_ROOT / "scripts/provenance/run_gate.sh").read_bytes()


def test_a_base_that_matches_neither_side_is_refused(tmp_path: Path) -> None:
    """``drift`` is an assertion, never a silent skip.

    The working copy is the case that matters: it holds the whole chain, so patch 20
    finds neither its base (the lines are there) nor its output (patches 24 and 25
    rewrote around it). Replaying it is impossible and pretending otherwise would let
    every script test below judge an artefact nobody shipped — so the helper says so.
    """
    scripts = tmp_path / "scripts" / "r3"
    scripts.mkdir(parents=True)
    shutil.copyfile(REPO_ROOT / "scripts/r3/dispatch.sh", scripts / "dispatch.sh")
    assert patch_state(tmp_path, REPO_ROOT / ATTACHMENT, ("scripts/r3/dispatch.sh",)) == "drift"
    with pytest.raises(AssertionError, match="matches neither side"):
        apply_patch(tmp_path, REPO_ROOT / ATTACHMENT, ("scripts/r3/dispatch.sh",))


def test_a_tree_that_already_carries_the_chain_is_walked_not_replayed(tmp_path: Path) -> None:
    """The chain as a whole still explains a tree that took the chain.

    ``dispatch.sh`` in the working copy is patch 20's output re-rolled by 24 and 25, so
    no hop can apply and none may refuse: every hop has to report a state that writes
    nothing (WP-H.0's ``applied``, or the ``carried`` state of a hunk that survives
    inside a later rewrite), and the bytes have to come back unchanged. A helper that
    treated either state as drift would refuse to run the whole WP-H.3 suite; one that
    treated either as pre-patch would rewrite a shipped artefact from a stale base.
    """
    scripts = tmp_path / "scripts" / "r3"
    scripts.mkdir(parents=True)
    held = REPO_ROOT / "scripts" / "r3" / "dispatch.sh"
    shutil.copyfile(held, scripts / "dispatch.sh")
    before = (scripts / "dispatch.sh").read_bytes()
    journal = [
        (Path(a).name, apply_patch(tmp_path, REPO_ROOT / a, ("scripts/r3/dispatch.sh",)))
        for a in (ATTACHMENT_24, ATTACHMENT_H3)
    ]
    assert [state for _, state in journal] == ["carried", "applied"], journal
    assert (scripts / "dispatch.sh").read_bytes() == before, "a carried chain was rewritten"


def test_a_hunk_the_tree_already_carries_is_not_replayed(tmp_path: Path) -> None:
    """The WP-H.0 rule, on the WP-H.3 chain: an applied hunk is used, not re-applied.

    ``applied`` and ``carried`` are the states a repository that already took the chain
    presents; both must return without writing, and a base an attachment says nothing
    about is ``absent`` rather than a vacuous ``git apply`` success.
    """
    materialize_patch25(REPO_ROOT, tmp_path)
    dispatch = tmp_path / "scripts" / "r3" / "dispatch.sh"
    before = dispatch.read_bytes()
    assert apply_patch(tmp_path, REPO_ROOT / ATTACHMENT_H3, ("scripts/r3/dispatch.sh",)) == "applied"
    assert dispatch.read_bytes() == before, "an applied attachment was replayed over its own output"
    sandbox = tmp_path / "scripts" / "r3" / "sandbox.sb"
    assert patch_state(tmp_path, REPO_ROOT / ATTACHMENT, ("scripts/r3/sandbox.sb",)) == "carried", (
        "patch 20 sits inside patch 21's rewrite of the Seatbelt profile; that is carried, not drift"
    )
    assert sandbox.exists()
    assert patch_state(tmp_path, REPO_ROOT / ATTACHMENT_21, ("scripts/r3/dispatch.sh",)) == "absent", (
        "git apply --include reports success for a file the patch never mentions; the helper must not"
    )
