"""Every lane command in ``docs/rework/queue/RUN-R.3.md`` passes the armed guard.

Red-team finding **A-13** (major, false positive): the runbook's own lane lines were
denied verbatim — ``uv run …`` without ``--no-sync``, ``git merge-base --is-ancestor``
(not on the clean-room git allow-list, and never able to see through ``$R3_REMOVAL``) —
so the preflight's "every line must hold" step could not pass. Runbook and guard have to
agree, and nothing but a test keeps them agreeing: this module is that test.

Classification, not line numbers
-------------------------------

Every fenced ```bash block in the runbook carries one of three markers, and a block
without one **fails the test** — an unclassified line is exactly how A-13 survived three
runbook rewrites:

``r3-lane-commands``
    the lane runs these lines, so each one is fed verbatim to the repository's own
    ``scripts/guard/guard_bash.sh`` as a Claude ``Bash`` payload, with ``CLEAN_ROOM=1``
    in the **child** environment only (this pytest process never arms the clean-room
    rules), the payload ``cwd`` and ``CLAUDE_PROJECT_DIR`` set to a synthetic lane, and
    the process cwd in that lane. Exit 0 and no deny verdict is required.
``r3-lane-commands-deferred``
    lane lines another package owns and that this test therefore only *measures*. WP-H.4
    put the §Gate block here (seven denied lines, recorded in its report); WP-H.3 rewrote
    that block and flipped its marker, so as of this writing **no block is deferred** and
    the marker exists only as a claim a future package may not make quietly:
    :func:`test_no_lane_block_is_deferred` fails if one appears.
``r3-orchestrator-commands``
    run by the orchestrator or the owner, unsandboxed, with ``CLEAN_ROOM`` unset
    (dispatch, import/close, the integration smoke, the owner checklist). The armed
    guard denies those on purpose; asserting them would assert the opposite of the
    clean-room rules.

Non-vacuity, per the package prompt
-----------------------------------

* :func:`test_a_missing_no_sync_flag_is_denied` — delete the ``--no-sync`` from a lane
  line and the guard denies it (a guard that waved everything through would otherwise
  pass every other test here). Recorded in ``docs/rework/reports/WP-H.4.md``.
* :func:`test_the_ancestry_check_shape_is_allowed_but_only_that` — the runbook's
  ``git rev-parse`` ancestry form passes while ``git merge-base <rev> <rev>`` stays
  denied, so A-13's fix did not open the git allow-list.

The lane fixture mirrors ``docs/provenance/owner-patches/guard-clean-room-cases.sh``'s
``make_lane``: a git repository, one commit, a ``.r3-forbidden`` listing a module this
lane replaces, and the specs the runbook tells the lane to read.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNBOOK = REPO_ROOT / "docs" / "rework" / "queue" / "RUN-R.3.md"

LANE = "r3-lane-commands"
DEFERRED = "r3-lane-commands-deferred"
ORCHESTRATOR = "r3-orchestrator-commands"
_MARKERS = (LANE, DEFERRED, ORCHESTRATOR)

_CONTINUATION = re.compile(r"\\\s*$")


class Block:
    """One fenced ```bash block of the runbook, with its marker and first line."""

    def __init__(self, start_line: int, kind: str | None, reason: str, lines: list[str]) -> None:
        self.start_line = start_line
        self.kind = kind
        self.reason = reason
        self.lines = lines

    @property
    def commands(self) -> list[str]:
        """The lines a host would actually run: continuations joined, comments dropped."""
        out: list[str] = []
        buffer = ""
        for raw in self.lines:
            line = raw.rstrip()
            if not line.strip():
                continue
            if not buffer and line.lstrip().startswith("#"):
                continue  # an alignment comment is prose, not a command
            buffer = f"{buffer} {line}" if buffer else line
            if _CONTINUATION.search(buffer):
                buffer = _CONTINUATION.sub("", buffer).rstrip()
                continue
            out.append(buffer)
            buffer = ""
        if buffer:
            out.append(buffer)
        return out

    @property
    def first_command(self) -> str:
        return self.commands[0] if self.commands else "<empty>"

    def __repr__(self) -> str:  # pragma: no cover - failure messages only
        return f"Block(L{self.start_line} {self.kind or 'UNMARKED'}: {self.first_command[:60]!r})"


def _marker_before(lines: list[str], fence_index: int) -> tuple[str | None, str]:
    """The marker comment immediately above a fence, skipping blank lines.

    Markers wrap over several lines, so the comment is found by its closing ``-->``
    (the line the fence sits under) and its opening ``<!--``.
    """
    index = fence_index - 1
    while index >= 0 and not lines[index].strip():
        index -= 1
    if index < 0 or not lines[index].strip().endswith("-->"):
        return None, ""
    start = index
    while start >= 0 and not lines[start].strip().startswith("<!--"):
        start -= 1
    if start < 0:
        return None, ""
    body = " ".join(part.strip() for part in lines[start : index + 1])
    body = body.removeprefix("<!--").removesuffix("-->").strip()
    for marker in sorted(_MARKERS, key=len, reverse=True):
        if body.startswith(marker):
            return marker, body.removeprefix(marker).lstrip(": ").strip()
    return None, ""


def _blocks(text: str) -> list[Block]:
    """Every fenced ```bash block, classified by the marker comment above it."""
    lines = text.splitlines()
    out: list[Block] = []
    index = 0
    while index < len(lines):
        if lines[index].strip().startswith("```bash"):
            kind, reason = _marker_before(lines, index)
            body: list[str] = []
            start = index + 1
            index += 1
            while index < len(lines) and not lines[index].strip().startswith("```"):
                body.append(lines[index])
                index += 1
            out.append(Block(start, kind, reason, body))
        index += 1
    return out


def _lane_commands(text: str, kind: str = LANE) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for block in _blocks(text):
        if block.kind != kind:
            continue
        for offset, command in enumerate(block.commands):
            out.append((block.start_line + offset, command))
    return out


# ---------------------------------------------------------------------------
# structure of the runbook
# ---------------------------------------------------------------------------


def test_every_fenced_block_is_classified() -> None:
    """A lane command nobody classified is how A-13 survived three runbook rewrites."""
    blocks = _blocks(RUNBOOK.read_text(encoding="utf-8"))
    assert blocks, "the runbook has no fenced bash blocks — did the format change?"
    unmarked = [b for b in blocks if b.kind is None]
    assert not unmarked, (
        "fenced bash blocks with no r3-lane-commands / r3-orchestrator-commands marker "
        f"(a lane line nobody classified is finding A-13): {unmarked}"
    )
    unexplained = [b for b in blocks if b.kind in {DEFERRED, ORCHESTRATOR} and len(b.reason) < 20]
    assert not unexplained, f"markers must say who owns the block and why: {unexplained}"


def test_the_lane_blocks_are_present_and_cover_the_preflight() -> None:
    """The preflight really is under test, with a credible number of lines."""
    text = RUNBOOK.read_text(encoding="utf-8")
    lane_blocks = [b for b in _blocks(text) if b.kind == LANE]
    assert lane_blocks, "no block is marked r3-lane-commands"
    commands = _lane_commands(text)
    assert len(commands) >= 8, f"only {len(commands)} lane commands are covered: {commands}"
    joined = "\n".join(c for _, c in commands)
    assert 'echo "CLEAN_ROOM=' in joined, "the preflight's CLEAN_ROOM line left the covered set"
    assert "shasum -a 256 .r3-forbidden" in joined, "the deny-list pin check left the covered set"
    assert "pytest_benchmark" in joined, "the patch-09 tool probe left the covered set"
    assert "$R3_REMOVAL" in joined, "the lane-base-commit check left the covered set"


def test_no_lane_block_is_deferred() -> None:
    """WP-H.3 closed the last deferred block: every lane line is enforced again.

    WP-H.4 left the §Gate block under ``r3-lane-commands-deferred`` with seven lines
    the armed guard denied, because rewriting it belonged to WP-H.3 (findings A-6,
    A-7). A deferred block is a lane command nobody checks, so re-introducing one is
    a decision the orchestrator has to see in red.
    """
    deferred = [b for b in _blocks(RUNBOOK.read_text(encoding="utf-8")) if b.kind == DEFERRED]
    assert not deferred, f"a lane block sits unenforced again: {deferred}"


def test_the_gate_block_is_enforced_and_covers_the_lane_loop() -> None:
    """The §Gate block WP-H.3 rewrote is now part of what this module asserts.

    It used to be measured; a rewrite that quietly dropped the gate commands would
    otherwise leave this module green while the runbook stopped telling a lane how to
    run the gate at all.
    """
    text = RUNBOOK.read_text(encoding="utf-8")
    joined = "\n".join(command for _, command in _lane_commands(text))
    assert "run_gate.sh --blocking" in joined, "the lane's blocking gate command left the enforced set"
    assert "interface_check.py" in joined, "the interface check left the enforced set"
    assert "--prerewrite" in joined, "the pinned pre-rewrite rev left the enforced set"
    assert "PROVENANCE_TARGETS" in joined, "the runbook still tells the lane to keep a target file"
    assert ">.r3-targets" not in joined.replace(" > .r3-targets", ">.r3-targets"), (
        "A-7 is closed: a lane command must not write a target file the gate would read"
    )


# ---------------------------------------------------------------------------
# the lane fixture and the armed guard
# ---------------------------------------------------------------------------


def _scrubbed_env() -> dict[str, str]:
    """Environment with the ambient repository's plumbing *and* CLEAN_ROOM removed."""
    env = dict(os.environ)
    for name in (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_PREFIX",
        "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE",
        "GIT_SPARSE_CHECKOUT",
        "CLEAN_ROOM",
    ):
        env.pop(name, None)
    return env


def _git(cwd: Path, *args: str) -> None:
    env = _scrubbed_env()
    subprocess.run(
        ["git", *args],  # noqa: S607
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )


def make_lane(root: Path) -> Path:
    """A synthetic lane repository: the state a dispatched lane starts in.

    Mirrors the case script's ``make_lane``: the lane holds its specs, one module it
    already rebuilt, a sibling module the audit still calls derived, and
    ``.r3-forbidden`` naming the derived ones.
    """
    lane = root / "lane"
    for rel in (
        "src/aioloxone/protocol",
        "src/aioloxone/structure",
        "tests/protocol",
        "docs/spec",
        "docs/provenance/interface/aioloxone/protocol",
        "scripts/provenance",
        "scripts/guard",
    ):
        (lane / rel).mkdir(parents=True, exist_ok=True)
    files = {
        "README.md": "# lane\n",
        "docs/spec/protocol.md": "# the spec this lane rebuilds from\n",
        "src/aioloxone/protocol/ll.py": "# rebuilt from docs/spec/protocol.md\n",
        "src/aioloxone/protocol/framing.py": "# rebuilt from docs/spec/protocol.md\n",
        "src/aioloxone/structure/index.py": "imported body: index\n",
        "tests/protocol/test_ll.py": "def test_ll() -> None:\n    assert True\n",
        "docs/provenance/interface/aioloxone/protocol/ll.pyi": "def frame(text: str) -> bytes: ...\n",
        "scripts/provenance/run_gate.sh": "#!/usr/bin/env bash\nexit 0\n",
        "scripts/provenance/interface_check.py": "print('ok')\n",
        "scripts/check_coverage.py": "print('coverage')\n",
        "scripts/guard/guard_bash.sh": "# the lane's copy of the guard\n",
    }
    for rel, text in files.items():
        (lane / rel).write_text(text, encoding="utf-8")
    (lane / ".r3-forbidden").write_text(
        "# bodies this lane replaces\nsrc/aioloxone/structure/index.py\ntests/protocol/test_ll.py\n",
        encoding="utf-8",
    )
    (lane / ".r3-targets").write_text("src/aioloxone/protocol/ll.py\n", encoding="utf-8")
    _git(lane, "init", "-q", "-b", "main")
    _git(lane, "add", "-A")
    _git(
        lane,
        "-c",
        "user.name=Runbook Tester",
        "-c",
        "user.email=runbook@example.invalid",
        "commit",
        "-qm",
        "lane base state",
    )
    return lane


def ask_guard(command: str, lane: Path) -> subprocess.CompletedProcess[str]:
    """Run the repository's own guard against one lane command, armed."""
    payload = json.dumps({"tool_name": "Bash", "cwd": str(lane), "tool_input": {"command": command}})
    env = _scrubbed_env()
    env["CLEAN_ROOM"] = "1"  # the CHILD is the lane; this pytest process is never armed
    env["CLAUDE_PROJECT_DIR"] = str(lane)
    return subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "guard" / "guard_bash.sh")],  # noqa: S607
        input=payload,
        capture_output=True,
        text=True,
        cwd=lane,
        env=env,
        check=False,
    )


def denied(proc: subprocess.CompletedProcess[str]) -> bool:
    return (
        proc.returncode != 0
        or "BLOCKED by" in proc.stdout + proc.stderr
        or '"permissionDecision": "deny"' in proc.stdout
    )


@pytest.fixture(scope="module")
def lane(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return make_lane(tmp_path_factory.mktemp("runbook-lane"))


def _ids(text: str) -> list[str]:
    return [f"L{line}-{re.sub(r'[^0-9A-Za-z]+', '', command)[:22]}" for line, command in _lane_commands(text)]


@pytest.mark.parametrize(
    ("line", "command"),
    _lane_commands(RUNBOOK.read_text(encoding="utf-8")),
    ids=_ids(RUNBOOK.read_text(encoding="utf-8")),
)
def test_lane_line_passes_the_armed_guard(lane: Path, line: int, command: str) -> None:
    proc = ask_guard(command, lane)
    assert not denied(proc), (
        f"RUN-R.3:{line} is denied by the armed guard — finding A-13 again.\n"
        f"command: {command}\nguard said: {(proc.stdout + proc.stderr).strip()[:400]}"
    )


# ---------------------------------------------------------------------------
# non-vacuity
# ---------------------------------------------------------------------------


def test_a_missing_no_sync_flag_is_denied(lane: Path) -> None:
    """The package prompt's proof: drop a ``--no-sync`` and the guard denies that line."""
    text = RUNBOOK.read_text(encoding="utf-8")
    candidates = [c for _, c in _lane_commands(text) if "--no-sync" in c]
    assert candidates, "no lane line pins the lockfile, so the runbook stopped caring about A-13"
    stripped = candidates[0].replace("--no-sync", "", 1)
    proc = ask_guard(stripped, lane)
    assert denied(proc), (
        f"the guard allowed a `uv run` without --no-sync, so every other verdict here is vacuous: {stripped}"
    )


def test_the_lane_also_passes_unarmed(lane: Path) -> None:
    """A lane line must not depend on the switch: unset ``CLEAN_ROOM`` and it still runs."""
    text = RUNBOOK.read_text(encoding="utf-8")
    for line, command in _lane_commands(text):
        payload = json.dumps({"tool_name": "Bash", "cwd": str(lane), "tool_input": {"command": command}})
        env = _scrubbed_env()  # CLEAN_ROOM removed: the R.2/orchestrator state
        env["CLAUDE_PROJECT_DIR"] = str(lane)
        proc = subprocess.run(
            ["bash", str(REPO_ROOT / "scripts" / "guard" / "guard_bash.sh")],  # noqa: S607
            input=payload,
            capture_output=True,
            text=True,
            cwd=lane,
            env=env,
            check=False,
        )
        assert not denied(proc), f"RUN-R.3:{line} is denied with CLEAN_ROOM unset too: {command}"


def test_the_ancestry_check_shape_is_allowed_but_only_that(lane: Path) -> None:
    """A-13's fix must not widen the git allow-list on its way past the preflight."""
    text = RUNBOOK.read_text(encoding="utf-8")
    ancestry = [c for _, c in _lane_commands(text) if "$R3_REMOVAL" in c]
    assert ancestry, "the runbook no longer checks the lane base commit it was handed"
    for command in ancestry:
        assert not denied(ask_guard(command, lane)), f"the lane-base-commit check is denied: {command}"
    assert not denied(ask_guard("git rev-parse HEAD", lane))
    for shape in ("git merge-base HEAD HEAD~1", 'git merge-base --is-ancestor "$R3_REMOVAL" HEAD'):
        assert denied(ask_guard(shape, lane)), (
            f"{shape} must stay denied: it answers with ids of revisions the lane may not "
            "enumerate, and the preflight no longer asks for it"
        )


def test_fixture_lane_is_a_real_lane(tmp_path: Path) -> None:
    """The fixture itself is non-trivial: armed, it denies a sibling's body."""
    with tempfile.TemporaryDirectory() as td:
        built = make_lane(Path(td))
        assert not denied(ask_guard("cat src/aioloxone/protocol/ll.py", built))
        assert denied(ask_guard("cat src/aioloxone/structure/index.py", built)), (
            "the fixture lane does not deny what `.r3-forbidden` lists, so every verdict "
            "this module reports would be meaningless"
        )
