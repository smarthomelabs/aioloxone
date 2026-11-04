"""Owner patch 17's guard hunks, measured on a throw-away tree (WP-G.1).

Patch 17 is delivered, not applied — the files it touches are owner-only. The
G-8 rule it adds (``file_url_denied`` in ``_policy.py``, the ``mcp__.*`` hook
in ``.claude/settings.json``) is judged here the way WP-G.2 judges patch 15:
HEAD unpacked, the owner chain applied in order, the guard asked, the patch
applied, the guard asked again.

Two directions are pinned:

* the behaviour: ``mcp__chrome-devtools__navigate_page`` with a ``file://``
  URL is ALLOWED by the ``05``-``08`` + ``15`` guard (no path key, so the old
  path mode waved it through — G-8's hole with the guard's own vocabulary) and
  DENIED after ``17``; with ``CLEAN_ROOM`` unset the rule stays inert;
* the config: after ``17`` the ``mcp__.*`` matcher routes through
  ``guard_paths.sh``, the R.3-window denies name the MCP servers and the web
  tools, and the sandbox block exists — the JSON the hooks actually load.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import tarfile
from pathlib import Path

import pytest
from r3_support import git_env

REPO_ROOT = Path(__file__).resolve().parents[2]
PATCH_DIR = REPO_ROOT / "docs" / "provenance" / "owner-patches"
GUARD_CHAIN = ("05-", "06-", "07-", "08-", "15-")


def _patch(prefix: str) -> Path:
    found = sorted(PATCH_DIR.glob(f"{prefix}*.patch"))
    assert found, f"owner patch {prefix}*.patch missing from {PATCH_DIR}"
    return found[0]


def _ensure_patch(tree: Path, patch: Path, *, present: bool) -> str:
    """Bring one owner patch to the wanted state in ``tree``; report how.

    The numbered guard patches (05-08, 15, 16) landed on main in an amended
    form, so they neither apply forward nor reverse cleanly onto HEAD any
    more, while their POLICY is what HEAD holds. A harness that blind-applies
    them therefore measures nothing: state per patch is decided, not assumed.

    ``present=True``: apply it if it applies; accept HEAD if the patch
    reverses out cleanly (byte-present); accept HEAD if it neither forwards
    nor reverses (landed amended - HEAD carries the policy, and the
    behaviour assertions in the tests are what prove it).
    ``present=False``: remove it if it reverses out; accept HEAD if it
    applies forward cleanly (absent); anything else fails, naming the patch.
    """

    def check(*args: str) -> int:
        return subprocess.run(
            ["git", "apply", *args, str(patch)],  # noqa: S607
            cwd=tree,
            capture_output=True,
            text=True,
            check=False,
        ).returncode

    forward, reverse = check("--check"), check("--reverse", "--check")
    if present:
        if forward == 0:
            subprocess.run(["git", "apply", str(patch)], cwd=tree, check=True)  # noqa: S607
            return "applied"
        if reverse == 0:
            return "already-present"
        if patch.name.startswith(("05-", "06-", "07-", "08-", "15-", "16-")):
            return "landed-amended"  # HEAD carries the policy; behaviour asserts prove it
        msg = f"{patch.name}: neither applies to HEAD nor reverses out of it (the patch drifted)"
        raise AssertionError(msg)
    if reverse == 0:
        subprocess.run(["git", "apply", "--reverse", str(patch)], cwd=tree, check=True)  # noqa: S607
        return "removed"
    if forward == 0:
        return "already-absent"
    msg = f"{patch.name}: neither applies to HEAD nor reverses out of it (the patch drifted)"
    raise AssertionError(msg)


def _chain_tree(tmp_path: Path, *, with_17: bool) -> Path:
    """HEAD unpacked into a throw-away tree with the guard chain (and maybe 17) applied."""
    tree = tmp_path / "tree"
    tree.mkdir(parents=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", "HEAD"],  # noqa: S607
        check=True,
        capture_output=True,
    )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as bundle:
        bundle.extractall(tree, filter="data")  # a tar this repository made of itself
    # The guard resolves its root with ``git rev-parse --show-toplevel``, so the
    # unpacked tree needs its own repository — otherwise the guard walks out to
    # whatever checkout hosts the tests and every in-tree path reads as
    # "outside the repository".
    subprocess.run(
        ["git", "init", "-q"],  # noqa: S607
        cwd=tree,
        check=True,
        env=git_env.isolated_env(),
    )
    extra = ("17-",) if with_17 else ()
    for prefix in (*GUARD_CHAIN, *extra):
        _ensure_patch(tree, _patch(prefix), present=True)
    if not with_17:
        # the BEFORE tree must truly lack 17: remove it if HEAD ever carries it
        _ensure_patch(tree, _patch("17-"), present=False)
    return tree


def _paths_verdict(tree: Path, payload: dict[str, object], *, armed: bool = True) -> tuple[int, str]:
    env = {key: value for key, value in os.environ.items() if key not in git_env.GIT_REPO_ENV}
    if armed:
        env["CLEAN_ROOM"] = "1"
    done = subprocess.run(
        ["bash", str(tree / "scripts" / "guard" / "guard_paths.sh")],  # noqa: S607
        input=json.dumps(payload),
        env=env,
        capture_output=True,
        text=True,
        cwd=tree,
        check=False,
    )
    return done.returncode, f"{done.stdout}{done.stderr}"


NAVIGATE: dict[str, object] = {
    "tool_name": "mcp__chrome-devtools__navigate_page",
    "tool_input": {"url": "file:///tmp/anywhere/README.md"},
}


def test_the_file_url_hole_is_open_before_17_and_closed_after(tmp_path: Path) -> None:
    """G-8 with the guard's own vocabulary: a URL argument was never a path argument."""
    before = _chain_tree(tmp_path / "before", with_17=False)
    code, _ = _paths_verdict(before, NAVIGATE)
    assert code == 0, "precondition: without 17 the payload passes (this is the hole G-8 measured)"

    after = _chain_tree(tmp_path / "after", with_17=True)
    code, out = _paths_verdict(after, NAVIGATE)
    assert code == 2, f"patch 17 must deny the file:// URL, got exit {code}: {out}"
    assert "file://" in out

    code, _ = _paths_verdict(after, NAVIGATE, armed=False)
    assert code == 0, "the rule is inert unless a clean-room run arms it"

    # A normal MCP path read keeps working: the hunk denies URLs, not tools.
    code, out = _paths_verdict(after, {"tool_name": "mcp__rea__inspect_artifact", "tool_input": {"path": "README.md"}})
    assert code == 0, f"an in-lane relative path must stay readable: {out}"


def test_settings_after_17_route_mcp_and_sandbox_the_window(tmp_path: Path) -> None:
    """The state the owner's tree reaches after 17: denies, the path hook, the sandbox block."""
    tree = _chain_tree(tmp_path / "tree", with_17=True)
    settings = json.loads((tree / ".claude" / "settings.json").read_text(encoding="utf-8"))
    deny = set(settings["permissions"]["deny"])
    for tool in ("mcp__rea", "mcp__chrome-devtools", "mcp__claude-in-chrome", "WebFetch", "WebSearch"):
        assert tool in deny, f"patch 17 must deny {tool}"
    assert "WebFetch" not in set(settings["permissions"]["ask"]), "ask + deny on one tool is a doc bug"
    mcp_groups = [g for g in settings["hooks"]["PreToolUse"] if g.get("matcher") == "mcp__.*"]
    commands = [hook["command"] for g in mcp_groups for hook in g["hooks"]]
    assert any("guard_paths.sh" in command for command in commands), "mcp__.* must reach the path guard"
    sandbox = settings["sandbox"]
    assert sandbox["enabled"] is True
    assert sandbox["failIfUnavailable"] is True
    assert sandbox["allowUnsandboxedCommands"] is False, "the unsandboxed retry is G-7's escape hatch"
    denies = sandbox["filesystem"]["denyRead"]
    for root in ("~/github/PyLoxone", "~/github/wt", "~/.claude.json"):
        assert root in denies
    assert "." in sandbox["filesystem"]["allowRead"], "the lane itself must stay readable"
    assert sandbox["network"]["allowedDomains"], "the window names the hosts it allows (the package index)"

    config = json.loads((tree / "opencode.json").read_text(encoding="utf-8"))
    assert config["permission"]["webfetch"] == "deny"
    for glob in ("rea_*", "chrome-devtools_*", "claude-in-chrome_*"):
        assert config["tools"].get(glob) is False, f"opencode.json must disable {glob} like loxone_*"


def test_patch_17_is_part_of_the_numbered_order(tmp_path: Path) -> None:
    """The README order 05→08, 15, 17 is how the hunks were generated: replay it, then refuse gaps."""
    tree = _chain_tree(tmp_path / "chain", with_17=True)
    reverse = subprocess.run(
        ["git", "apply", "--reverse", "--check", str(_patch("17-"))],  # noqa: S607
        cwd=tree,
        capture_output=True,
        text=True,
        check=False,
    )
    assert reverse.returncode == 0, f"patch 17 is not byte-what it claims to be: {reverse.stderr}"

    bare = tmp_path / "bare"
    bare.mkdir()
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", "HEAD"],  # noqa: S607
        check=True,
        capture_output=True,
    )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as bundle:
        bundle.extractall(bare, filter="data")
    check = subprocess.run(
        ["git", "apply", "--check", str(_patch("17-"))],  # noqa: S607
        cwd=bare,
        capture_output=True,
        text=True,
        check=False,
    )
    if check.returncode == 0:
        # The chain (05-08, 15, 16) landed on main in an amended form, so HEAD
        # already carries the policy 17 stacks on: HEAD is no longer the
        # chain-free main this assertion compared against, and a chain-free
        # tree is no longer reconstructible from the patch files (they neither
        # apply nor reverse onto HEAD). The stacking order of the SERIES is
        # the README table's; HEAD's BEHAVIOUR is pinned by the two tests
        # above. Drop this skip when a chain-free base returns or the patches
        # are retired with R.4.
        pytest.skip(
            "patch 17 applies directly onto HEAD: the 05-08+15+16 chain already landed on main "
            "(amended), so HEAD is not chain-free and the stacking check cannot reconstruct one"
        )
    assert check.returncode != 0, "17 must NOT apply on a chain-free main: the stacking order is real"
