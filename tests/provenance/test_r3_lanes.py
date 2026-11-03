"""R.3 lane ownership: every derived file has exactly one owner (WP-F.3, finding L-4).

``docs/rework/queue/RUN-R.3.md`` is the only place a lane learns what it may
rebuild and ``docs/provenance/AUDIT.md`` the only place that says which files are
derived. Nothing checked that the two agreed, so four derived files belonged to
no lane at all — the controls test helper, the structure-mapping test, the
structure fixture named for the reference project and the kit's integration
harness — while one helper was shared by two wave-2 lanes that run in parallel.
The runbook is prose, so the check reads it the way a lane does: the lane table's
path columns.

Three directions are pinned, each for a failure that already happened:

* an orphan: derived and named by no lane (the L-4 defect itself);
* two owners: one derived path claimed by two lanes, which is a merge conflict
  and a doubled rebuild, or worse a file rebuilt twice with different semantics;
* a typo: a lane's test-path pattern that matches nothing on disk, which would
  send a lane looking for tests it was told to replace and leave the real ones
  derived.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AUDIT = REPO_ROOT / "docs" / "provenance" / "AUDIT.md"
RUNBOOK = REPO_ROOT / "docs" / "rework" / "queue" / "RUN-R.3.md"

#: ``| `path` | Class | package | …`` — the audit's "Every file" table.
AUDIT_ROW = re.compile(r"^\| `([^`]+)` \| (Ported|Exposed|Clean|Gate) \|", re.M)
#: ``| 1 | `lane` | rebuilds | tests | specs |`` — the runbook's lane table.
LANE_ROW = re.compile(r"^\|\s*(\d)\s*\|\s*`([a-z0-9-]+)`\s*\|", re.M)
BACKTICK = re.compile(r"`([^`]+)`")


def derived_paths() -> set[str]:
    """Return every file the audit classes Ported or Exposed under ``src/`` or ``tests/``."""
    rows = AUDIT.read_text(encoding="utf-8").splitlines()
    return {
        path.strip()
        for line in rows
        for match in [AUDIT_ROW.match(line)]
        if match
        for path, cls in [match.groups()]
        if cls in ("Ported", "Exposed") and path.startswith(("src/", "tests/"))
    }


def lane_rows() -> list[tuple[str, list[str], list[str]]]:
    """Return ``(lane, owned patterns, test patterns)`` for every row of the lane table.

    Ownership is read from the whole row: a lane also owns the files its notes
    call a sentence-level restatement (CG-5), because those are still its files
    to edit. The tests column is kept apart so it can be checked against disk.
    """
    lines = RUNBOOK.read_text(encoding="utf-8").splitlines()
    out: list[tuple[str, list[str], list[str]]] = []
    for line in lines:
        if not LANE_ROW.match(line):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        lane = cells[1].strip("`")
        owned = [
            token
            for cell in cells[2:]
            for token in BACKTICK.findall(cell)
            if token.startswith(("src/", "tests/"))
        ]
        tests = [token for token in BACKTICK.findall(cells[3]) if token.startswith(("src/", "tests/"))]
        out.append((lane, owned, tests))
    return out


def covers(pattern: str, path: str) -> bool:
    """Return whether one lane-table pattern names *path* (a trailing ``/`` is a subtree)."""
    if pattern.endswith("/"):
        return path.startswith(pattern)
    return fnmatch.fnmatch(path, pattern)


def test_every_derived_file_has_exactly_one_lane() -> None:
    """No Ported/Exposed file is left without an owner, and none has two."""
    lanes = lane_rows()
    assert lanes, f"no lane rows parsed out of {RUNBOOK.relative_to(REPO_ROOT)}"
    owners: dict[str, list[str]] = {}
    for lane, owned, _ in lanes:
        for path in sorted(derived_paths()):
            if any(covers(pattern, path) for pattern in owned):
                owners.setdefault(path, []).append(lane)

    orphans = sorted(path for path in derived_paths() if path not in owners)
    assert not orphans, "derived files no R.3 lane owns (add them to a row, or to wave 0): " + ", ".join(orphans)

    shared = {path: sorted(set(lane_names)) for path, lane_names in owners.items() if len(set(lane_names)) > 1}
    assert not shared, f"derived files claimed by more than one lane: {shared}"


def test_every_lane_test_pattern_names_a_file_on_disk() -> None:
    """A lane is sent at tests that exist; a stale or mistyped pattern is a defect."""
    for lane, _, tests in lane_rows():
        for pattern in tests:
            if pattern.endswith("/") or glob_chars(pattern):
                hits = list(REPO_ROOT.glob(pattern))
                assert hits, f"lane {lane}: test pattern {pattern} matches nothing"
            else:
                assert (REPO_ROOT / pattern).is_file(), f"lane {lane}: test path {pattern} does not exist"


def glob_chars(pattern: str) -> bool:
    """Return whether *pattern* holds a glob metacharacter."""
    return any(char in pattern for char in "*?[")


def test_no_lane_claims_a_top_level_directory() -> None:
    """A row that names ``src/`` or ``tests/`` owns the repository, so it owns nothing.

    A bare directory is a subtree pattern, so it silently matches every derived
    file and the two checks above go quiet: the failure mode is the audit going
    green while no lane owns anything.
    """
    broad = sorted(
        (lane, pattern)
        for lane, owned, tests in lane_rows()
        for pattern in owned + tests
        if pattern.rstrip("/") in ("src", "tests", "src/aioloxone", "tests/provenance")
    )
    assert not broad, f"lane rows may not name a top-level directory: {broad}"


def test_the_runbook_still_carries_the_lanes_the_findings_named() -> None:
    """The four unowned files have a row, and the kit harness is rebuilt, not moved.

    Wave 0 exists because L-4 found no owner for them; ``testing`` must say the
    harness is rebuilt from the spec, because "moved" is what made an Exposed
    file an input to its own rebuild.
    """
    text = RUNBOOK.read_text(encoding="utf-8")
    for path in (
        "tests/controls/fixtures.py",
        "tests/controls/test_structure_mapping.py",
        "tests/fixtures/structure/fork-synthetic.json",
        "tests/testing/harness.py",
    ):
        assert f"`{path}`" in text, f"{path} is not named by the runbook"
    assert "**rebuilt**" in text, "the harness wording must be a rebuild, not a move"
