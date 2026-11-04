"""Owner patch 17's guard hunks, measured on a throw-away tree (WP-G.1).

Patch 17 is delivered, not applied — it is the one guard patch the owner is
still holding (``ec3e6f1`` applied the rest of the chain, 05-08 + 15 + 16 + 18 +
10, onto main). So the *before* world this test needs is HEAD itself, and the
*after* world is HEAD plus 17 unpacked into a throw-away tree; replaying the
chain would meet its own output ("already exists") and judge nothing. Only the
stacking-order test still needs a chain-free tree, and it takes that base from
the pre-apply snapshot (``PRE_APPLY_BASE``), the last commit before the chain
landed.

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

from r3_support import git_env

REPO_ROOT = Path(__file__).resolve().parents[2]
PATCH_DIR = REPO_ROOT / "docs" / "provenance" / "owner-patches"
GUARD_CHAIN = ("05-", "06-", "07-", "08-", "15-")
#: The last commit before the owner applied the guard chain (in ``ec3e6f1``): the
#: chain-free tree the hunks were generated against, for the stacking-order test.
PRE_APPLY_BASE = "ec3e6f1^"


def _patch(prefix: str) -> Path:
    found = sorted(PATCH_DIR.glob(f"{prefix}*.patch"))
    assert found, f"owner patch {prefix}*.patch missing from {PATCH_DIR}"
    return found[0]


def _chain_applied() -> bool:
    """Whether HEAD already carries the guard chain (the owner applied it in ``ec3e6f1``).

    Patch 15 only applies on top of 05-08, so patch 15's marker inside the
    committed policy module means the whole chain landed — and 17 applies to
    HEAD cleanly, exactly the mixed world the owner parked main in.
    """
    policy = REPO_ROOT / "scripts" / "guard" / "_policy.py"
    return policy.is_file() and "PATH_TOKEN_BUDGET" in policy.read_text(encoding="utf-8")


def _archive_tree(directory: Path, name: str, rev: str = "HEAD") -> Path:
    """``rev`` unpacked into ``directory/name``: a throw-away copy of that tree."""
    tree = directory / name
    tree.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", rev],  # noqa: S607
        check=True,
        capture_output=True,
    )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as bundle:
        bundle.extractall(tree, filter="data")  # a tar this repository made of itself
    return tree


def _chain_tree(tmp_path: Path, *, with_17: bool) -> Path:
    """The guard chain in a throw-away tree, patch 17 on top when asked for.

    On the applied world HEAD *is* the chain (plus 16/18/10, a superset the
    before-halves must survive anyway), so nothing is replayed; on a checkout
    that predates the application the delivered chain is applied in order, as
    originally written.
    """
    tree = _archive_tree(tmp_path, "tree")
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
    if not _chain_applied():
        for prefix in GUARD_CHAIN:
            subprocess.run(
                ["git", "apply", str(_patch(prefix))],  # noqa: S607
                cwd=tree,
                check=True,
            )
    if with_17:
        subprocess.run(
            ["git", "apply", str(_patch("17-"))],  # noqa: S607
            cwd=tree,
            check=True,
        )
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
    """The README order 05→08, 15, 17 is how the hunks were generated: replay it, then refuse gaps.

    The chain-free half cannot use HEAD any more — HEAD carries the chain since
    ``ec3e6f1`` and 17 applies to it cleanly. The chain-free world is the
    pre-apply snapshot, the tree the hunks were generated against.
    """
    tree = _chain_tree(tmp_path / "chain", with_17=True)
    reverse = subprocess.run(
        ["git", "apply", "--reverse", "--check", str(_patch("17-"))],  # noqa: S607
        cwd=tree,
        capture_output=True,
        text=True,
        check=False,
    )
    assert reverse.returncode == 0, f"patch 17 is not byte-what it claims to be: {reverse.stderr}"

    base = "HEAD" if not _chain_applied() else PRE_APPLY_BASE
    bare = _archive_tree(tmp_path, "bare", base)
    check = subprocess.run(
        ["git", "apply", "--check", str(_patch("17-"))],  # noqa: S607
        cwd=bare,
        capture_output=True,
        text=True,
        check=False,
    )
    assert check.returncode != 0, "17 must NOT apply on a chain-free tree: the stacking order is real"
