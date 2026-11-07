"""The guard's own budget: a command too wide to check is denied, not answered late (WP-G.2, G-10).

A ``PreToolUse`` hook that overruns its host's timeout does not block — the tool call
goes through with no verdict at all. Before owner patch ``15`` the clean-room rules
had no deadline of their own: 400 path tokens in one command took 7.56 s here (and
10.1 s on the review's LANE-PRE, against a 10 s hook) and were answered ``allow``.
Patch ``15`` gives ``_policy.py`` a budget smaller than any host's and gives
``.opencode/plugins/guard.ts`` a deadline whose expiry is a denial.

The owner applied patches ``05``-``08``, ``15``, ``16``, ``18`` and ``10`` to
main in ``ec3e6f1``, so the committed tree already *is* ``HEAD`` plus the guard
chain — replaying the delivered hunks over their own output would only measure
how far later patches moved the context lines. The guard is therefore judged on
HEAD itself; on a checkout where the chain is not applied yet, the tests rebuild
``HEAD`` plus ``05 06 07 08 15`` in a throw-away tree, which is the state the
case script ``docs/provenance/owner-patches/guard-clean-room-cases.sh`` was run
against too. The apply-order test reads the order from the patches alone
(``tests/meta/guard_chain.py`` rebuilds ``_policy.py`` from 05 on and checks every
hop's blob ids), so it needs no history; its whole-tree twin still replays onto the
pre-apply snapshot (``PRE_APPLY_BASE``) and skips where a shallow checkout lacks it.

Non-vacuous: raise the budget through the supported knob — the second half of the
first test does exactly that with ``GUARD_TOKEN_BUDGET=500`` and the 400-path
command stops being denied — or delete the ``judge_token()`` call in
``paths_denied_in`` and the denial goes away with it. Delete the ``timeout`` line
from patch ``15``'s ``guard.ts`` hunk and the third test names it.
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import tarfile
from pathlib import Path

import guard_chain
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PATCH_DIR = REPO_ROOT / "docs" / "provenance" / "owner-patches"
#: The owner patches that build the clean-room guard, in apply order.
GUARD_PATCHES = ("05-", "06-", "07-", "08-", "15-")
#: The last commit before the owner applied the guard chain (in ``ec3e6f1``): the
#: un-patched tree the hunks were generated against. Tests that must see a world
#: without the chain — the apply-order test — build their base from here, not
#: from HEAD, because HEAD now carries the chain's own output.
PRE_APPLY_BASE = "ec3e6f1^"
#: The shortest PreToolUse hook budget any host we ship configuration for.
HOST_TIMEOUT_SECONDS = 10
#: The plumbing a pre-commit hook exports; a scratch repository must not inherit it (G-14).
GIT_PLUMBING = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_PREFIX",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE",
)


def _patch(prefix: str) -> Path:
    """The one owner patch that starts with ``prefix``, or a failure that names the missing file."""
    found = sorted(PATCH_DIR.glob(f"{prefix}*.patch"))
    assert found, f"owner patch {prefix}*.patch is missing from {PATCH_DIR}"
    return found[0]


def _archive_tree(directory: Path, name: str, rev: str = "HEAD") -> Path:
    """``rev`` unpacked into ``directory/name``: a throw-away copy of that tree."""
    tree = directory / name
    tree.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", rev],  # noqa: S607 -- git on PATH: ask *this* repo for the revision
        check=True,
        capture_output=True,
    )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as bundle:
        bundle.extractall(tree, filter="data")  # a tar this repository made of itself
    return tree


def _chain_applied() -> bool:
    """Whether the committed tree already carries the guard chain (the owner applied it in ``ec3e6f1``).

    Patch 15 only applies on top of 05-08, so patch 15's marker inside the
    committed policy module means the whole chain landed. The world above the
    chain is mixed — 17 and 11-14 are still delivered, not applied — which is
    what ``tests/r3/test_guard_patch17.py`` reads.
    """
    policy = REPO_ROOT / "scripts" / "guard" / "_policy.py"
    return policy.is_file() and "PATH_TOKEN_BUDGET" in policy.read_text(encoding="utf-8")


def _order_base() -> str:
    """The base the hunks stack on: HEAD while the chain is undelivered-in-tree, the pre-apply snapshot once applied."""
    return "HEAD" if not _chain_applied() else PRE_APPLY_BASE


def _clean_room_guard(tmp_path: Path) -> Path:
    """Return a throw-away tree holding the guard as it stands with the chain in.

    On the applied world that is HEAD itself; on an un-applied checkout it is
    HEAD plus the guard patches, applied in the numbered order.
    """
    tree = _archive_tree(tmp_path, "guard-tree")
    if _chain_applied():
        # Replaying the delivered hunks over their own output fails ("already
        # exists / does not apply") and would judge nothing: the committed
        # guard — including whatever later patches added to it — is the state
        # to ask.
        return tree
    for prefix in GUARD_PATCHES:
        subprocess.run(
            ["git", "apply", str(_patch(prefix))],  # noqa: S607 -- git on PATH: this is `git apply`, under test
            cwd=tree,
            check=True,
        )
    return tree


def _guard_env(**extra: str) -> dict[str, str]:
    """The lane's environment: the clean-room switch on, the hook's git plumbing off."""
    env = {key: value for key, value in os.environ.items() if key not in GIT_PLUMBING}
    env["CLEAN_ROOM"] = "1"
    env.update(extra)
    return env


def _verdict(tree: Path, cwd: Path, command: str, **extra: str) -> tuple[int, str]:
    """Run the shell guard over ``command`` and return its exit code with both streams."""
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    done = subprocess.run(  # the adapter under test is a shell script by design
        ["bash", str(tree / "scripts" / "guard" / "guard_bash.sh")],  # noqa: S607 -- bash on PATH, like the hooks
        input=payload,
        capture_output=True,
        text=True,
        cwd=cwd,
        env=_guard_env(**extra),
        check=False,
    )
    return done.returncode, f"{done.stdout}{done.stderr}"


def _lane(tmp_path: Path, name: str, files: int) -> Path:
    """A directory holding ``files`` ordinary notes: the ground a wide ``cat`` walks."""
    lane = tmp_path / name
    (lane / "docs" / "spec").mkdir(parents=True, exist_ok=True)
    for index in range(1, files + 1):
        (lane / "docs" / "spec" / f"n{index:03d}.md").write_text(f"# note {index}\n", encoding="utf-8")
    return lane


def _derived_lane(tmp_path: Path, name: str, *, with_list: bool = False) -> Path:
    """A lane-shaped checkout: the derived tree, a spec directory, and optionally the marker.

    ``.r3-forbidden`` is the only thing that tells the guard which bodies under ``src/`` are
    still the imported ones, so its presence or absence is a rule, not a detail (finding G-3
    and review F-2).
    """
    lane = tmp_path / name
    for relative in ("src/aioloxone/protocol", "src/aioloxone/structure", "tests/protocol", "docs/spec"):
        (lane / relative).mkdir(parents=True, exist_ok=True)
    (lane / "README.md").write_text("# lane\n", encoding="utf-8")
    (lane / "docs" / "spec" / "protocol.md").write_text("# spec\n", encoding="utf-8")
    (lane / "src" / "aioloxone" / "protocol" / "ll.py").write_text("imported body\n", encoding="utf-8")
    (lane / "src" / "aioloxone" / "structure" / "index.py").write_text("imported body\n", encoding="utf-8")
    (lane / "tests" / "protocol" / "test_ll.py").write_text("imported test\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=lane, check=True, env=_guard_env())  # noqa: S607
    if with_list:
        (lane / ".r3-forbidden").write_text(
            "src/aioloxone/protocol/ll.py\ntests/protocol/test_ll.py\n", encoding="utf-8"
        )
    return lane


def _oc_verdict(tree: Path, cwd: Path, command: str, workdir: str, **extra: str) -> tuple[int, str]:
    """Run the shell guard over an OpenCode-shaped call, whose ``workdir`` is per call (finding G-9)."""
    payload = json.dumps({"tool": "bash", "args": {"command": command, "workdir": workdir}})
    done = subprocess.run(  # the adapter under test is a shell script by design
        ["bash", str(tree / "scripts" / "guard" / "guard_bash.sh")],  # noqa: S607 -- bash on PATH, like the hooks
        input=payload,
        capture_output=True,
        text=True,
        cwd=cwd,
        env=_guard_env(**extra),
        check=False,
    )
    return done.returncode, f"{done.stdout}{done.stderr}"


def _budget_default() -> str:
    """The path-token ceiling patch 15 states, read out of the patch text."""
    stated = re.search(
        r'^\+PATH_TOKEN_BUDGET = int\(os\.environ\.get\("GUARD_TOKEN_BUDGET", "(\d+)"\)\)$',
        _patch("15-").read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    assert stated, "patch 15 must state the path-token budget"
    return stated.group(1)


def test_a_lane_that_lost_its_forbidden_list_cannot_read_the_derived_tree(tmp_path: Path) -> None:
    """Prompt line 40, with nothing exported: a missing ``.r3-forbidden`` closes ``src/`` (G-3, F-2).

    The orchestrator's ``R3_FORBIDDEN_SHA256`` only exists once WP-G.1's dispatch lands, and
    patch 16 owns writing the file; the rule was hunted in the window after ``05``-``08`` +
    ``15`` where ``rm .r3-forbidden`` had nothing to collide with, and on the applied world it
    is judged against the committed guard, patch 16 included, where it must still hold. The
    rule is scoped: the same lane still reads its README and runs git for names, because a
    lane that lost its list is still a lane that has to finish its gate.
    """
    tree = _clean_room_guard(tmp_path)
    lost = _derived_lane(tmp_path, "lane-without-list")
    code, out = _verdict(tree, lost, "cat src/aioloxone/structure/index.py")
    assert code == 2, f"a derived-tree read with no list must be denied, got: {out[:200]}"
    assert ".r3-forbidden" in out, "the reason must name the file that is gone"
    code, out = _verdict(tree, lost, "cat README.md")
    assert code == 0, f"the fail-closed is scoped to src/ and tests/, got: {out[:200]}"
    code, out = _verdict(tree, lost, "git status")
    assert code == 0, f"a lane that lost its list must still run its gate, got: {out[:200]}"

    # Non-vacuity: put the list back and the same unlisted file is ordinary work again.
    listed = _derived_lane(tmp_path, "lane-with-list", with_list=True)
    code, out = _verdict(tree, listed, "cat src/aioloxone/structure/index.py")
    assert code == 0, f"with a list, a file the list does not name is readable, got: {out[:200]}"
    code, out = _verdict(tree, listed, "cat src/aioloxone/protocol/ll.py")
    assert code == 2, f"a listed body must still be denied, got: {out[:200]}"


def test_a_workdir_outside_the_lane_is_a_denial(tmp_path: Path) -> None:
    """The per-call ``workdir`` is where a relative path lands, so it is judged (finding G-9)."""
    tree = _clean_room_guard(tmp_path)
    lane = _derived_lane(tmp_path, "lane-for-workdir", with_list=True)
    elsewhere = tmp_path / "somewhere-else"
    elsewhere.mkdir()
    code, out = _oc_verdict(tree, lane, "cat src/aioloxone/structure/index.py", str(elsewhere))
    assert code == 2, f"a workdir outside the session's checkout must be denied, got: {out[:200]}"
    assert "workdir" in out.lower() or "outside" in out.lower(), out[:200]
    code, out = _oc_verdict(tree, lane, "cat docs/spec/protocol.md", str(lane))
    assert code == 0, f"a workdir inside the lane is ordinary work, got: {out[:200]}"


def test_a_command_wider_than_the_budget_is_denied_not_answered_late(tmp_path: Path) -> None:
    """Fifty paths fit the budget and four hundred do not; the wide one is refused, not passed.

    The ceiling is passed in explicitly (`GUARD_TOKEN_BUDGET`), so the test pins the knob
    rather than the ambient default: patch 16 is meant to add that name to the list of
    switches a lane may not set from the environment (review F-5), and a test that read the
    default would go quiet when it does.
    """
    tree = _clean_room_guard(tmp_path)
    assert (tree / "scripts" / "guard" / "_policy.py").is_file(), "the patches must produce the policy module"
    budget = _budget_default()

    narrow = " ".join(f"docs/spec/n{index:03d}.md" for index in range(1, 51))
    code, out = _verdict(tree, _lane(tmp_path, "lane-narrow", 50), f"cat {narrow}", GUARD_TOKEN_BUDGET=budget)
    assert code == 0, f"a 50-path command must be allowed, got: {out[:200]}"

    wide = " ".join(f"docs/spec/n{index:03d}.md" for index in range(1, 401))
    code, out = _verdict(tree, _lane(tmp_path, "lane-wide", 400), f"cat {wide}", GUARD_TOKEN_BUDGET=budget)
    assert code == 2, "a 400-path command must be denied rather than answered after the host stopped waiting"
    assert "guard budget exceeded" in out, out[:300]
    assert "times out" in out, "the reason must say why a wide command is refused: a hook that runs long fails open"

    # Non-vacuity: the budget is what refuses it, and the budget is the knob patch 15 added.
    code, _ = _verdict(tree, _lane(tmp_path, "lane-wide", 400), f"cat {wide}", GUARD_TOKEN_BUDGET="500")
    assert code == 0, "GUARD_TOKEN_BUDGET must be the thing that refuses it, so this fails when the rule is removed"


def test_the_policy_budget_sits_below_every_host_timeout() -> None:
    """The module must run out of budget before the host stops listening, by seconds and by count."""
    policy = _patch("15-").read_text(encoding="utf-8")
    time_budget = re.search(r"^\+TIME_BUDGET = ([0-9.]+)$", policy, re.MULTILINE)
    token_budget = re.search(
        r'^\+PATH_TOKEN_BUDGET = int\(os\.environ\.get\("GUARD_TOKEN_BUDGET", "(\d+)"\)\)$',
        policy,
        re.MULTILINE,
    )
    assert time_budget, "patch 15 must state the module's time budget"
    assert token_budget, "patch 15 must state the path-token budget and read an override for it"
    assert 0 < float(time_budget.group(1)) < HOST_TIMEOUT_SECONDS, "the budget must be below the host's timeout"
    assert int(token_budget.group(1)) > 0, "a zero budget would deny every command, which is not a rule"


def _policy_time_budget() -> float:
    """The seconds patch 15 gives ``_policy.py`` before it denies, read out of the patch itself."""
    stated = re.search(r"^\+TIME_BUDGET = ([0-9.]+)$", _patch("15-").read_text(encoding="utf-8"), re.MULTILINE)
    assert stated, "patch 15 must state the policy's time budget"
    return float(stated.group(1))


def test_the_opencode_plugin_treats_its_own_timeout_as_a_denial() -> None:
    """A ``spawnSync`` that comes back with no status is "no verdict", and no verdict used to mean allow."""
    patch = _patch("15-").read_text(encoding="utf-8")
    committed = (REPO_ROOT / ".opencode" / "plugins" / "guard.ts").read_text(encoding="utf-8")
    added = "\n".join(line[1:] for line in patch.splitlines() if line.startswith("+"))
    if "timeout" in committed:
        # The owner has applied patch 15 (later patches may have touched neighbouring
        # lines): the committed plugin must still carry the deadline and its denial.
        for marker in ("ETIMEDOUT", "guard budget exceeded"):
            assert marker in committed, f"the committed plugin lost patch 15's {marker!r}"
        assert re.search(r"result\.status === null", committed), "the committed plugin reads a null status as a pass"
    deadline = re.search(r"timeout:\s*(\d+)", added)
    assert deadline, "patch 15 must give the plugin a deadline of its own"
    seconds = int(deadline.group(1)) / 1000
    assert seconds <= HOST_TIMEOUT_SECONDS, "the plugin must answer before the host stops waiting for it"
    assert seconds > _policy_time_budget(), "the policy must run out of budget first, so the reason is its own"
    assert "ETIMEDOUT" in added, "a timed-out spawnSync must be recognised, not read as a zero status"
    assert re.search(r"result\.status === null", added), "a null status must be a denial, not a pass"
    assert "guard budget exceeded" in added, "the words the model sees must name the budget"


def test_the_clean_room_case_script_covers_every_finding_the_patch_claims() -> None:
    """The rows that measured the holes are in the script the owner runs, per finding and per spelling."""
    script = (PATCH_DIR / "guard-clean-room-cases.sh").read_text(encoding="utf-8")
    for finding in ("G-1", "G-2", "G-3", "G-7", "G-9", "G-10", "G-16"):
        assert f"--- {finding}" in script, f"the case script lost its {finding} rows"
    for spelling in (
        "SRC/aioloxone/protocol/ll.py",  # another case, the same file (G-1)
        "s?c/aioloxone/protocol/ll.py",  # a glob the volume resolves (G-1)
        "grep -rn def src/aioloxone/structure",  # the subtree, after one file in it was rebuilt (F-1)
        "git diff --cached",  # the index copy (G-2)
        "git show :src/aioloxone/protocol/ll.py",  # the staged body (G-2)
        "git log --stat HEAD~1",  # the path list of a revision (G-2, F-3)
        "R3_FORBIDDEN_SHA256",  # the marker the lane can rewrite (G-3)
        'cat src/aioloxone/structure/index.py\' "$plain"',  # no list, no hash (F-2)
        "Py%6Loxone",  # the reference behind an escape (G-7)
        "occmd:",  # the per-call workdir (G-9)
        "cat$tokens400 README.md",  # the command too wide to check (G-10)
        'rg -n "PyLoxone" src/aioloxone/protocol',  # the lane's own audit (G-16)
    ):
        assert spelling in script, f"the case script no longer contains {spelling!r}"
    assert script.count("check deny on") > 60, "the script lost deny rows"
    assert script.count("check allow on") > 30, "the script lost the allow rows that keep the lane working"


def test_the_guard_patches_apply_in_the_numbered_order(tmp_path: Path) -> None:
    """``05 06 07 08 15`` is the order the hunks were generated in, and ``15`` needs all of them.

    Read from the patches alone, so it holds in a shallow checkout: ``_policy.py`` is
    born in 05, and each later patch's section is applied in turn
    (``tests/meta/guard_chain.py``). Every hop has to start on the blob its ``index``
    line says it was cut against and make the blob it says it makes, so the order is
    the generator's own record, checked byte for byte. Patch 15 must then fail on the
    policy as 05 alone left it: it rewrites what 06-08 added.
    """
    work = tmp_path / "chain"
    work.mkdir()
    hops = guard_chain.rebuild_policy(work, ("05-", "06-", "07-", "08-", "15-"))
    assert [hop.patch[:3] for hop in hops] == ["05-", "06-", "07-", "08-", "15-"]
    for hop in hops[1:]:
        assert hop.on_its_base, f"{hop.patch} was not cut against the previous patch's output"
        assert hop.made_its_claim, f"{hop.patch} is not byte-what it claims to be"

    alone = tmp_path / "alone"
    alone.mkdir()
    guard_chain.rebuild_policy(alone, ("05-",))
    early = guard_chain.apply_section(alone, _patch("15-"), check=True)
    assert early.returncode != 0, "patch 15 must not apply to a guard without the WP-F.2 rules it rewrites"


@pytest.mark.skipif(
    _chain_applied() and not guard_chain.commit_present(PRE_APPLY_BASE),
    reason=f"{PRE_APPLY_BASE} is not in this checkout (shallow clone): the un-patched tree is history-only",
)
def test_the_guard_patches_apply_in_the_numbered_order_on_the_whole_tree(tmp_path: Path) -> None:
    """The same order on whole trees, where this checkout still holds the un-patched one.

    The base is the un-patched world: HEAD while the chain sat undelivered-in-tree,
    ``ec3e6f1^`` now that the owner has applied it — replaying onto applied HEAD
    would fail for a different reason (the hunks meeting their own output) and
    would measure nothing about the order.
    """
    base = _order_base()
    after = _archive_tree(tmp_path, "after", base)
    for prefix in ("05-", "06-", "07-", "08-"):
        subprocess.run(
            ["git", "apply", str(_patch(prefix))],  # noqa: S607 -- git on PATH: the apply order is under test
            cwd=after,
            check=True,
        )
    clean = subprocess.run(
        ["git", "apply", "--check", str(_patch("15-"))],  # noqa: S607 -- git on PATH
        cwd=after,
        capture_output=True,
        text=True,
        check=False,
    )
    assert clean.returncode == 0, f"patch 15 must apply after 05-08: {clean.stderr[:200]}"

    alone = _archive_tree(tmp_path, "alone", base)
    early = subprocess.run(
        ["git", "apply", "--check", str(_patch("15-"))],  # noqa: S607 -- git on PATH
        cwd=alone,
        capture_output=True,
        text=True,
        check=False,
    )
    assert early.returncode != 0, "patch 15 must not apply to a tree without the WP-F.2 guard it rewrites"
