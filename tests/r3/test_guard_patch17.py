"""Owner patch 17's guard hunks, measured before and after (WP-G.1).

The owner has applied 17 to main (``bf31da7``, with 20, 21, 24, 25, 22 and 23), so the
*after* world is ``HEAD`` itself: the committed guard and the committed configs. The
*before* world cannot come from replaying onto ``HEAD`` (17 meets its own output, and
later patches plus the owner's ``ruff format`` moved its context), nor from a
pre-apply commit a shallow CI checkout does not have. It is rebuilt from the delivered
patches alone (``tests/meta/guard_chain.py``): ``_policy.py`` through ``05``-``08``,
``15`` and ``16``, every hop checked against the blob ids the patches claim, dropped
into a copy of ``HEAD``. That is the guard right before 17 — without 17's ``file://``
rule and without 22's MCP payload walk, which came later and closes the same hole a
second time.

Two directions are pinned:

* the behaviour: ``mcp__chrome-devtools__navigate_page`` with a ``file://``
  URL is ALLOWED by the pre-17 guard (no path key, so the path mode waved it
  through — G-8's hole with the guard's own vocabulary) and DENIED by ``HEAD``;
  with ``CLEAN_ROOM`` unset the rule stays inert;
* the config: on ``HEAD`` the ``mcp__.*`` matcher routes through
  ``guard_paths.sh``, the R.3-window denies name the MCP servers and the web
  tools, and the sandbox block exists — the JSON the hooks actually load.

The stacking order is read from the patches' own blob claims (17 was cut against
15's ``_policy.py`` and 07's ``guard_paths.sh`` and configs); where this checkout
still holds the pre-apply commit, 17 is also shown not to apply to it.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest
from r3_support import git_env

REPO_ROOT = Path(__file__).resolve().parents[2]
#: The last commit before the owner applied the guard chain (in ``ec3e6f1``): the
#: chain-free tree the hunks were generated against. Only the optional history test
#: reads it, and it skips when a shallow checkout does not carry the commit.
PRE_APPLY_BASE = "ec3e6f1^"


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


def _patch(prefix: str) -> Path:
    found: Path = guard_chain.find_patch(prefix)
    return found


def _before_17(tmp_path: Path) -> Path:
    """``HEAD`` with ``_policy.py`` rebuilt through 05-08, 15, 16: the guard right before 17."""
    tree: Path = guard_chain.head_tree(tmp_path, "tree", policy=guard_chain.policy_bytes(guard_chain.PRE_WINDOW))
    return tree


def _head(tmp_path: Path) -> Path:
    """``HEAD`` unpacked as its own repository: the guard and configs with 17 applied."""
    tree: Path = guard_chain.head_tree(tmp_path, "tree")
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
    before = _before_17(tmp_path / "before")
    code, _ = _paths_verdict(before, NAVIGATE)
    assert code == 0, "precondition: without 17 the payload passes (this is the hole G-8 measured)"

    after = _head(tmp_path / "after")
    code, out = _paths_verdict(after, NAVIGATE)
    assert code == 2, f"patch 17 must deny the file:// URL, got exit {code}: {out}"
    assert "file://" in out

    code, _ = _paths_verdict(after, NAVIGATE, armed=False)
    assert code == 0, "the rule is inert unless a clean-room run arms it"

    # A normal MCP path read keeps working: the hunk denies URLs, not tools.
    code, out = _paths_verdict(after, {"tool_name": "mcp__rea__inspect_artifact", "tool_input": {"path": "README.md"}})
    assert code == 0, f"an in-lane relative path must stay readable: {out}"


def test_settings_after_17_route_mcp_and_sandbox_the_window(tmp_path: Path) -> None:
    """The state the owner's tree holds after 17: denies, the path hook, the sandbox block."""
    tree = _head(tmp_path)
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
    """The README order 05→08, 15, 17 is how the hunks were generated, read from the patches.

    Each section of 17 names the blob it was cut against; that blob has to be the one the
    numbered chain produced for that file — 15's ``_policy.py`` (rebuilt here and hashed,
    not just read off the ``index`` line), 07's ``guard_paths.sh`` and agent configs —
    and must not be the chain-free blob the file had before 05/07. 17 must then apply to
    the rebuilt 15 and make exactly the ``_policy.py`` blob it claims: it is byte-what it
    claims to be.
    """
    claims = guard_chain.blob_claims(_patch("17-"))
    assert set(claims) == {
        ".claude/settings.json",
        "opencode.json",
        "scripts/guard/_policy.py",
        "scripts/guard/guard_paths.sh",
    }
    seven = guard_chain.blob_claims(_patch("07-"))
    for relative in (".claude/settings.json", "opencode.json", "scripts/guard/guard_paths.sh"):
        assert claims[relative][0] == seven[relative][1], f"17's {relative} is not cut against 07's output"
        assert claims[relative][0] != seven[relative][0], f"17's {relative} is cut against the chain-free file"

    work = tmp_path / "rebuild"
    work.mkdir()
    hops = guard_chain.rebuild_policy(work, ("05-", "06-", "07-", "08-", "15-"))
    assert all(hop.on_its_base and hop.made_its_claim for hop in hops[1:]), hops
    assert hops[-1].ended.startswith(claims["scripts/guard/_policy.py"][0]), "17 is not cut against 15's policy"
    done = guard_chain.apply_section(work, _patch("17-"))
    assert done.returncode == 0, f"17 does not apply on the rebuilt 15: {done.stderr}"
    rebuilt = subprocess.run(
        ["git", "hash-object", str(work / "scripts/guard/_policy.py")],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert rebuilt.startswith(claims["scripts/guard/_policy.py"][1]), "patch 17 is not byte-what it claims to be"


@pytest.mark.skipif(
    not guard_chain.commit_present(PRE_APPLY_BASE),
    reason=f"{PRE_APPLY_BASE} is not in this checkout (shallow clone): the chain-free tree is history-only",
)
def test_patch_17_does_not_apply_to_the_chain_free_tree(tmp_path: Path) -> None:
    """Where the history is at hand, the order is also shown on the real chain-free tree."""
    bare = tmp_path / "bare"
    bare.mkdir()
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", PRE_APPLY_BASE],  # noqa: S607
        check=True,
        capture_output=True,
        env=git_env.isolated_env(),
    )
    subprocess.run(["tar", "-x", "-C", str(bare)], input=archive.stdout, check=True)  # noqa: S607
    check = subprocess.run(
        ["git", "apply", "--check", str(_patch("17-"))],  # noqa: S607
        cwd=bare,
        capture_output=True,
        text=True,
        check=False,
    )
    assert check.returncode != 0, "17 must NOT apply on a chain-free tree: the stacking order is real"
