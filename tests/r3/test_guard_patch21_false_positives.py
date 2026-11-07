"""Owner patch 21's guard hunks on a throw-away tree: the A-15 false positives, with pairs.

Red-team finding **A-15** (``docs/rework/reports/REVIEW-2026-11-04-lib-redteam.md``):
a built WP-H.2 lane — one commit, stubs instead of bodies, ``LANE.json`` as the build
record — was denied its own ordinary work by the armed guard:

* ``ls src/aioloxone/protocol`` in a lane whose package holds stubs next to this
  lane's rebuilt files: the directory rule asked "is anything under it unchanged
  against the removal anchor", and in a built lane the ONE commit already carries
  every stub, so the answer was always yes;
* a pathless ``Glob {"pattern":"docs/spec/**/*.md"}``: the pathless rule walked the
  whole session root, but a glob walks the literal prefix of its own pattern;
* ``Grep {"pattern":"PyLoxone","path":"docs/spec"}`` denied while bash ``rg`` of the
  same was allowed: the *pattern* of a search tool was judged as a path;
* ``cat ~/Library/Caches/pyloxone`` (the documented cache directory, no filename):
  the allow-list only blanked paths *under* it;
* ``git tag -l``: ``tag`` was not on the clean-room git allow-list at all.

Patch 21 fixes each and every fix ships a deny pair, run against the same guard in
the same tree: the manifest that stops naming the list the guard honours closes the
stub reads again; a pattern naming the reference's *layout* is still a read; a tag
that is created instead of listed is still the owner's act.

The owner has applied 17, 20, 21 and 22 to main (``bf31da7``), so the *after* world is
``HEAD``'s own guard. The *before* world is ``HEAD`` with ``_policy.py`` rebuilt from
the delivered patches alone through ``05``-``08``, ``15``, ``16`` and ``17``
(``tests/meta/guard_chain.py``; patch 20 moves no policy byte) — the guard right
before 21. It cannot come from replaying 21 backwards off ``HEAD``: 22 and the owner's
``ruff format`` moved its context, and a shallow CI checkout holds no pre-apply commit.

REVIEW-H.4 finding 1 adds the rule patch 21 must not cross: rewriting ``mode_path``
may not delete patch 17's G-8 ``file://`` denial — the last test block re-proves it
denies on the patched tree (once on ``HEAD``, once on the rebuilt policy with only 21
on top, where 22's later MCP walk cannot stand in for it), and pins every
PARITY.sha256 line against the committed bytes (finding 4: patch 21 rewrites two of
them).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSED = REPO_ROOT / "docs" / "provenance" / "proposed-patches"
OWNER = REPO_ROOT / "docs" / "provenance" / "owner-patches"

#: The builder's stub marker: the guard's stub trust reads the manifest, not the
#: marker, but the fixture is more honest for carrying it.
STUB_MARKER = "# Interface stub written by scripts/r3/build-lane-repo.sh (WP-H.2)."
STUB = (
    STUB_MARKER
    + """ The\n\
# implementation is absent by design: this repository never held a derived\n\
# body (WP-R R.3, red-team A-1/A-2).\n\n\
from __future__ import annotations\n\n\
def frame(text: str) -> bytes:\n\
    raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')\n"""
)

PATCH21 = (
    PROPOSED / "21-r3-false-positives.patch"
    if (PROPOSED / "21-r3-false-positives.patch").is_file()
    else (OWNER / "21-r3-false-positives.patch")
)


def _guard_chain() -> ModuleType:
    """``tests/meta/guard_chain.py``, loaded by path (it lives beside the meta tests)."""
    if "guard_chain" in sys.modules:
        return sys.modules["guard_chain"]
    found = importlib.util.spec_from_file_location("guard_chain", REPO_ROOT / "tests" / "meta" / "guard_chain.py")
    assert found is not None
    assert found.loader is not None
    module = importlib.util.module_from_spec(found)
    sys.modules["guard_chain"] = module
    found.loader.exec_module(module)
    return module


guard_chain = _guard_chain()

#: The guard policy, repository-relative.
POLICY = "scripts/guard/_policy.py"

#: ``_policy.py``'s delivered chain up to the patch under test: everything before 21.
BEFORE_21 = (*guard_chain.PRE_WINDOW, "17-")


def _git(cwd: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLEAN_ROOM"))}
    done = subprocess.run(
        ["git", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return done.stdout


def _policy_with_21() -> bytes:
    """The rebuilt pre-21 policy with patch 21's ``_policy.py`` section on top (and nothing later)."""
    with tempfile.TemporaryDirectory(prefix="p21-policy-") as scratch:
        work = Path(scratch)
        guard_chain.rebuild_policy(work, BEFORE_21)
        done = guard_chain.apply_section(work, PATCH21)
        assert done.returncode == 0, f"patch 21 does not apply to the rebuilt pre-21 policy: {done.stderr}"
        return (work / POLICY).read_bytes()


@pytest.fixture(scope="module")
def before(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tree: Path = guard_chain.head_tree(
        tmp_path_factory.mktemp("p21-before"), "tree", policy=guard_chain.policy_bytes(BEFORE_21)
    )
    return tree


@pytest.fixture(scope="module")
def after(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tree: Path = guard_chain.head_tree(tmp_path_factory.mktemp("p21-after"), "tree")
    return tree


@pytest.fixture(scope="module")
def only_21(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """``HEAD`` with the rebuilt policy plus 21 alone: 21's own effect, before 22 existed."""
    tree: Path = guard_chain.head_tree(tmp_path_factory.mktemp("p21-only"), "tree", policy=_policy_with_21())
    return tree


# ---------------------------------------------------------------------------
# the fixtures: a BUILT lane (stubs + LANE.json) and a body lane (old shape)
# ---------------------------------------------------------------------------


def _built_lane(root: Path) -> Path:
    """A WP-H.2 built lane: one commit with the stubs, markers, and a manifest."""
    lane = root / "built-lane"
    files = {
        "README.md": "# lane\n",
        "docs/spec/protocol.md": "# the spec this lane rebuilds from\n",
        "src/aioloxone/protocol/ll.py": STUB,
        "src/aioloxone/protocol/frame.py": STUB,
    }
    for rel, text in files.items():
        target = lane / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    _git(lane, "init", "-q", "-b", "main")
    _git(lane, "add", "-A")
    env_extra = ["-c", "user.name=case", "-c", "user.email=case@example.invalid"]
    _git(lane, *env_extra, "commit", "-qm", "lane base (case, from 0000000)")
    head = _git(lane, "rev-parse", "HEAD").strip()
    listing = "# regenerated from the audit at lane-repo build (WP-H.2): never retype this\n"
    listing += "src/aioloxone/protocol/ll.py\nsrc/aioloxone/protocol/frame.py\n"
    (lane / ".r3-forbidden").write_text(listing, encoding="utf-8")
    (lane / ".r3-removal").write_text(head + "\n", encoding="utf-8")
    manifest = {
        "lane": "case",
        "base_repository": "aioloxone",
        "base_ref": "main",
        "base_sha": head,
        "targets": ["src/aioloxone/protocol/ll.py"],
        "forbidden_sha256": hashlib.sha256(listing.encode()).hexdigest(),
        "files": {rel: hashlib.sha256(text.encode()).hexdigest() for rel, text in files.items()},
    }
    (lane / "LANE.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return lane


def _body_lane(root: Path) -> Path:
    """The old (patch-15) lane shape: listed bodies still sitting in the tree."""
    lane = root / "body-lane"
    files = {
        "README.md": "# lane\n",
        "docs/spec/protocol.md": "# the spec this lane rebuilds from\n",
        "src/aioloxone/protocol/ll.py": "imported body: framing\n",
        "src/aioloxone/structure/index.py": "imported body: index\n",
    }
    for rel, text in files.items():
        target = lane / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    _git(lane, "init", "-q", "-b", "main")
    _git(lane, "add", "-A")
    _git(lane, "-c", "user.name=case", "-c", "user.email=case@example.invalid", "commit", "-qm", "imported")
    (lane / ".r3-forbidden").write_text(
        "# bodies this lane replaces\nsrc/aioloxone/protocol/ll.py\nsrc/aioloxone/structure/\n",
        encoding="utf-8",
    )
    return lane


# ---------------------------------------------------------------------------
# asking the guards
# ---------------------------------------------------------------------------


def _scrubbed() -> dict[str, str]:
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
        "R3_FORBIDDEN_SHA256",
        "R3_REMOVAL",
    ):
        env.pop(name, None)
    return env


def _verdict(tree: Path, guard: str, payload: dict[str, object], cwd: Path) -> tuple[bool, str]:
    env = _scrubbed()
    env["CLEAN_ROOM"] = "1"  # the CHILD is the lane; this pytest process is never armed
    done = subprocess.run(
        ["bash", str(tree / "scripts" / "guard" / guard)],  # noqa: S607
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=cwd,
        env=env,
        check=False,
    )
    out = done.stdout + done.stderr
    denied = done.returncode != 0 or "BLOCKED by" in out or '"permissionDecision": "deny"' in out
    return denied, out


def bash(tree: Path, command: str, cwd: Path) -> tuple[bool, str]:
    return _verdict(
        tree, "guard_bash.sh", {"tool_name": "Bash", "cwd": str(cwd), "tool_input": {"command": command}}, cwd
    )


def tool(tree: Path, name: str, args: Mapping[str, object], cwd: Path) -> tuple[bool, str]:
    return _verdict(tree, "guard_paths.sh", {"tool_name": name, "cwd": str(cwd), "tool_input": args}, cwd)


# ---------------------------------------------------------------------------
# A-15: the stubbed directory, judged by the build manifest
# ---------------------------------------------------------------------------


def test_ls_of_a_stub_only_package_passes_after_21(before: Path, after: Path, tmp_path: Path) -> None:
    """The finding itself: a directory whose listed paths are all build stubs is fair work."""
    lane = _built_lane(tmp_path / "ls")
    denied_before, out_before = bash(before, "ls src/aioloxone/protocol", lane)
    assert denied_before, f"precondition (the A-15 hole): the unpatched guard allowed it:\n{out_before}"
    denied_after, out_after = bash(after, "ls src/aioloxone/protocol", lane)
    assert not denied_after, f"patch 21 must let the lane ls its own stubbed package:\n{out_after}"
    denied_after, out_after = bash(after, "cat src/aioloxone/protocol/ll.py", lane)
    assert not denied_after, f"reading the stub itself must pass too:\n{out_after}"


def test_the_manifest_is_trusted_only_while_it_names_the_list(after: Path, tmp_path: Path) -> None:
    """The pair: rewrite LANE.json's forbidden_sha256 — the manifest no longer names
    the .r3-forbidden the guard honours — and the same reads are bodies again."""
    lane = _built_lane(tmp_path / "pair")
    assert not bash(after, "ls src/aioloxone/protocol", lane)[0]
    manifest = json.loads((lane / "LANE.json").read_text(encoding="utf-8"))
    manifest["forbidden_sha256"] = "0" * 64
    (lane / "LANE.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assert bash(after, "ls src/aioloxone/protocol", lane)[0], (
        "a manifest that misnames the deny list must buy the lane nothing"
    )
    assert bash(after, "cat src/aioloxone/protocol/ll.py", lane)[0]


def test_untouched_bodies_are_still_bodies(after: Path, tmp_path: Path) -> None:
    """The old (body) lane shape is unchanged by the stub rule: an imported body the
    lane never rebuilt, in a listed directory, still denies the walk and the read."""
    lane = _body_lane(tmp_path / "bodies")
    assert bash(after, "rg -n def src/aioloxone/structure", lane)[0]
    assert bash(after, "cat src/aioloxone/structure/index.py", lane)[0]
    assert tool(after, "Read", {"file_path": "src/aioloxone/structure/index.py"}, lane)[0]


# ---------------------------------------------------------------------------
# A-15: the pathless Glob walks its own pattern, not the session root
# ---------------------------------------------------------------------------


def test_pathless_glob_judges_its_literal_prefix(before: Path, after: Path, tmp_path: Path) -> None:
    lane = _built_lane(tmp_path / "glob")
    args = {"pattern": "docs/spec/**/*.md"}
    denied_before, out = tool(before, "Glob", args, lane)
    assert denied_before, f"precondition (the A-15 hole): the unpatched guard allowed it:\n{out}"
    assert not tool(after, "Glob", args, lane)[0], "a spec glob from a readable lane must pass"
    # the pair: a prefix that reaches a body still stops, and a pattern with no
    # literal prefix keeps the session-root walk rule.
    bodies = _body_lane(tmp_path / "glob-bodies")
    assert tool(after, "Glob", {"pattern": "src/aioloxone/structure/*.py"}, bodies)[0]
    assert tool(after, "Glob", {"pattern": "**/*.py"}, bodies)[0]


# ---------------------------------------------------------------------------
# A-15: a search word is not a search location
# ---------------------------------------------------------------------------


def test_grep_pattern_is_a_word_and_glob_pattern_is_a_path(before: Path, after: Path, tmp_path: Path) -> None:
    lane = _built_lane(tmp_path / "search")
    word = {"pattern": "PyLoxone", "path": "docs/spec"}
    denied_before, out = tool(before, "Grep", word, lane)
    assert denied_before, f"precondition (the A-15 hole): the unpatched guard allowed it:\n{out}"
    assert not tool(after, "Grep", word, lane)[0], "the honest audit grep is WP-R 4's own ask"
    # the pair: the same word as a *location* pattern is still the reference's layout.
    assert tool(after, "Glob", {"pattern": "**/pyloxone_api/**"}, lane)[0]
    assert tool(after, "Glob", {"pattern": "**/pyloxone_api/**", "path": "."}, lane)[0]


# ---------------------------------------------------------------------------
# A-15: the documented cache directory without a filename
# ---------------------------------------------------------------------------


#: Whether ``HEAD``'s guard recognises *this* home's absolute spelling in a command.
#: ``ALLOWED_TEXT`` in ``scripts/guard/_policy.py`` knows ``~``, ``$HOME`` and the
#: macOS ``/Users/<name>``, but not ``/home/<name>``: on ubuntu ``cat /home/runner/
#: Library/Caches/pyloxone`` is denied while ``cat ~/Library/Caches/pyloxone`` passes.
#: The fix is a protected change, delivered as a guard patch (``_home_spellings``); once
#: the owner applies it, the marker below turns the absolute-spelling test back on.
_ABSOLUTE_HOME_KNOWN = str(Path.home()).startswith("/Users/") or "_home_spellings" in (
    REPO_ROOT / "scripts" / "guard" / "_policy.py"
).read_text(encoding="utf-8")


def test_the_cache_directory_itself_is_a_clean_input(before: Path, after: Path, tmp_path: Path) -> None:
    """A-15 in the finding's own spelling, ``cat ~/Library/Caches/pyloxone``: every platform."""
    lane = _built_lane(tmp_path / "cache")
    command = "cat ~/Library/Caches/pyloxone"
    denied_before, out = bash(before, command, lane)
    assert denied_before, f"precondition (the A-15 hole): the unpatched guard allowed it:\n{out}"
    assert not bash(after, command, lane)[0], "the documented PDF cache is a clean input bare"
    # the pair: a name under the same root that is NOT the documented cache stays dirty.
    assert bash(after, "cat ~/Library/Caches/pyloxone-api/README.md", lane)[0]
    assert bash(after, "rg -n pyloxone ~/Library/Caches", lane)[0]


@pytest.mark.skipif(
    not _ABSOLUTE_HOME_KNOWN,
    reason=(
        "the guard's ALLOWED_TEXT spells an absolute home only as /Users/<name> (macOS), so "
        f"{Path.home()}/Library/Caches/pyloxone is denied here; fixed by the guard patch "
        "ci-green-protected.patch delivered with wp/ci-linux (_home_spellings in "
        "scripts/guard/_policy.py), awaiting the owner"
    ),
)
def test_the_cache_directory_spelled_from_the_absolute_home_is_a_clean_input(
    before: Path, after: Path, tmp_path: Path
) -> None:
    """The same A-15 case with ``~`` expanded: the absolute path the shell hands over."""
    lane = _built_lane(tmp_path / "cache-abs")
    caches = Path.home() / "Library" / "Caches" / "pyloxone"
    command = f"cat {caches}"
    denied_before, out = bash(before, command, lane)
    assert denied_before, f"precondition (the A-15 hole): the unpatched guard allowed it:\n{out}"
    assert not bash(after, command, lane)[0], "the documented PDF cache is a clean input bare"
    assert bash(after, f"cat {caches}-api/README.md", lane)[0]
    assert bash(after, f"rg -n pyloxone {caches.parent}", lane)[0]


# ---------------------------------------------------------------------------
# A-15: git tag as a listing only
# ---------------------------------------------------------------------------


def test_git_tag_lists_only_when_the_listing_is_spelled(before: Path, after: Path, tmp_path: Path) -> None:
    lane = _built_lane(tmp_path / "tags")
    denied_before, out = bash(before, "git tag -l", lane)
    assert denied_before, f"precondition (the A-15 hole): the unpatched guard allowed it:\n{out}"
    assert not bash(after, "git tag -l", lane)[0]
    assert not bash(after, "git tag -l 'aioloxone-*'", lane)[0]
    # the pair: creation and the unspelled listing stay denied — the release act is
    # the owner's (skill release), and a bare `git tag` is not the shape any line asks for.
    assert bash(after, "git tag v9.9.9", lane)[0]
    assert bash(after, "git tag", lane)[0]
    assert bash(after, "git tag -d v9.9.9", lane)[0]


# ---------------------------------------------------------------------------
# G-8: patch 21 rewrote mode_path and must keep patch 17's file:// denial
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("key", ["url", "href", "uri"])
@pytest.mark.parametrize("world", ["after", "only_21"])
def test_a_file_url_is_still_denied_on_the_patched_tree(
    world: str, request: pytest.FixtureRequest, tmp_path: Path, key: str
) -> None:
    """REVIEW-H.4 finding 1: patch 21 rewrote ``mode_path``; patch 17's G-8 rule — under a
    clean-room run no ``file://`` URL opens at all, under any argument key — must survive
    the rewrite. (The review caught patch 21's first delivery deleting it.) ``after`` is
    ``HEAD``, the guard that ships; ``only_21`` is the rebuilt policy with 21 alone on top,
    where patch 22's later MCP payload walk — a second, independent ``file:`` denial —
    does not exist yet and cannot hide a 21 that dropped 17's rule."""
    tree: Path = request.getfixturevalue(world)
    lane = _built_lane(tmp_path / f"g8-{key}")
    payload: dict[str, object] = {
        "tool_name": "mcp__chrome-devtools__navigate_page",
        "tool_input": {key: "file:///tmp/x/README.md"},
    }
    denied, out = _verdict(tree, "guard_paths.sh", payload, lane)
    assert denied, f"patch 21 deleted patch 17's file:// denial (key {key}):\n{out}"
    assert "file://" in out, f"the denial must name what it denies:\n{out}"
    # the restoration must not break the honest shapes: an in-lane path read stays open.
    assert not tool(tree, "Read", {"file_path": "README.md"}, lane)[0]


# ---------------------------------------------------------------------------
# the patch is the shipped artefact, and the manifest knows its own bytes
# ---------------------------------------------------------------------------


def test_patch_21_is_byte_what_it_claims_and_records_the_new_parity(after: Path) -> None:
    """``HEAD`` carries 21, and every PARITY line names the committed bytes.

    21's non-policy sections still take back off ``HEAD`` cleanly: the Seatbelt pair (21
    is the last patch to touch it) and the clean-room case script once 22's later rows
    are taken off first. Its ``_policy.py`` section cannot be checked that way — the
    owner ran ``ruff format`` over the file when applying — so the policy half is the
    ``only_21`` fixture, which has to apply 21's section to the rebuilt pre-21 policy.
    """
    sandbox = subprocess.run(
        ["git", "apply", "--reverse", "--check", "--include=scripts/r3/*", str(PATCH21)],  # noqa: S607
        cwd=after,
        capture_output=True,
        text=True,
        check=False,
    )
    assert sandbox.returncode == 0, f"HEAD's Seatbelt pair does not carry patch 21: {sandbox.stderr}"
    cases = "--include=docs/provenance/owner-patches/guard-clean-room-cases.sh"
    patch22 = guard_chain.find_patch("22-guard-defence-in-depth")
    probe = after.parent / "cases-probe"
    probe.mkdir(exist_ok=True)
    target = probe / "docs/provenance/owner-patches/guard-clean-room-cases.sh"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((after / "docs/provenance/owner-patches/guard-clean-room-cases.sh").read_bytes())
    for patch, flags in ((patch22, ["--reverse"]), (PATCH21, ["--reverse", "--check"])):
        done = subprocess.run(
            ["git", "apply", *flags, cases, str(patch)],  # noqa: S607
            cwd=probe,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, f"HEAD's case script does not carry {patch.name}: {done.stderr}"
    # Every PARITY line, not just _policy.py: patch 21 rewrites the guard_paths.sh entry
    # too (patch 17 moved that file without regenerating the list), and a stale line in
    # either makes the guard-parity hook fail on the owner's applied tree (REVIEW-H.4
    # finding 4). The tree under test is the committed one — this hashes the bytes the
    # owner actually installed.
    manifest = (after / "scripts" / "guard" / "PARITY.sha256").read_text(encoding="utf-8")
    checked = 0
    for line in manifest.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        listed, path = line.split()
        digest = hashlib.sha256((after / path).read_bytes()).hexdigest()
        assert listed == digest, f"the committed tree moved {path} without regenerating its PARITY.sha256 line"
        checked += 1
    assert checked >= 10, f"PARITY.sha256 lists only {checked} files: the manifest lost lines"
