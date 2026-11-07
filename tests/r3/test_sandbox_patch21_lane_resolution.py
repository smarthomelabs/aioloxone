"""Owner patch 21's Seatbelt hunks: the lane resolves its own path under the sandbox (A-14).

Finding **A-14** (``docs/rework/reports/REVIEW-2026-11-04-lib-redteam.md``): inside
the OpenCode sandbox line, ``uv run --no-sync python -V`` died with ``failed to
canonicalize path …/.venv/bin/python3: Operation not permitted`` — denying a ROOT
that holds the lane (the lanes root, ``$SHARED/.wt``) also denies the *metadata*
of that root, and path resolution stats every component. ``git status`` printed
``Operation not permitted`` for every tracked ``legacy/`` file for the same reason.

Patch 21 re-allows ``file-read-metadata`` on the two root literals (content and
listing of siblings stay denied — data is not metadata), narrows the lane's own
``legacy/`` deny from ``file-read*`` to ``file-read-data`` (git may stat, may not
read; the directory node itself is re-allowed so ``git status`` can enumerate it —
content under it stays denied), and renders the deny roots through the same
``pwd -P`` resolution as ``@R3_LANE@``: Seatbelt matches LITERAL prefixes, so a
``/var`` spelling of the lanes root silently un-denied the sibling lanes
(measured: a sibling ``cat`` passed the profile).

These probes run the real ``sandbox-run.sh``. Non-vacuity: every denied probe runs
outside the profile first (the file is there and readable), and the normalization
test feeds the raw spelling — which the *unpatched* wrapper renders un-normalized,
and which then leaks: the same fixture run with a mutated (un-normalized) wrapper
must let the sibling through.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from r3_support import SANDBOX_FILES, apply_chain, materialize_sandbox_files

REPO_ROOT = Path(__file__).resolve().parents[2]
R3 = REPO_ROOT / "scripts" / "r3"
PATCH21 = REPO_ROOT / "docs" / "provenance" / "proposed-patches" / "21-r3-false-positives.patch"
#: The two attachments that build the Seatbelt files, in the order
#: ``docs/provenance/proposed-patches/README.md`` states: patch 20 rewrites both and
#: patch 21's hunks carry those bytes as context, so only the pair answers "is the
#: chain in?" — one attachment at a time does not (WP-H.4 re-rolled patch 21 over
#: patch 20's own comment lines).
SHIPPED_SANDBOX_PATCHES: tuple[Path, ...] = (
    next(iter(sorted((REPO_ROOT / "docs" / "provenance" / "proposed-patches").glob("20-r3-*.patch")))),
    PATCH21,
)

pytestmark = pytest.mark.skipif(
    not (os.uname().sysname == "Darwin" and shutil.which("sandbox-exec")),
    reason="the Seatbelt profile is the macOS mechanism (the report says what runs elsewhere)",
)

_REALPATH_SRC = (
    "import ctypes, sys\n"
    "libc = ctypes.CDLL(None, use_errno=True)\n"
    "buf = ctypes.create_string_buffer(4096)\n"
    "r = libc.realpath(sys.argv[1].encode(), buf)\n"
    "print('REALPATH-OK ' + buf.value.decode() if r else 'REALPATH-FAIL errno=' + str(ctypes.get_errno()))\n"
)


@pytest.fixture(scope="module")
def patched_scripts(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """``scripts/r3`` as owner patches 20 and 21 leave the two Seatbelt files.

    The shipped artefacts, judged in the owner's apply order (the WP-H.2 rule: run the
    chain, never a drifting copy). Neither file is ever patched in the tree —
    ``scripts/r3`` is a protected path — so the working bytes are copied out and
    :func:`r3_support.apply_chain` decides which world this is: they already carry the
    chain (the owner applied it, which is the state of this repository today) or they
    are the base it was cut against, and then the chain is replayed onto them in order.
    Bytes that are neither are a failure, not a skip. Only these two files are
    materialised because the probes run ``sandbox-run.sh``.
    """
    root = tmp_path_factory.mktemp("p21-sandbox")
    scripts = materialize_sandbox_files(REPO_ROOT, root)
    apply_chain(root, SHIPPED_SANDBOX_PATCHES, SANDBOX_FILES)
    return scripts


def _fixture(tmp_path: Path, *, worktree_layout: bool) -> dict[str, str]:
    """The roots of one lane, in the layout the finding was measured in.

    ``worktree_layout=False``: the WP-H.2 lanes root (``$R3_LANES/<lane>``) under a
    denied parent. ``worktree_layout=True``: the A-14 layout — the lane is a
    worktree under ``$SHARED/.wt``, which the profile denies wholesale.
    """
    shared = tmp_path / "repo"
    (shared / "src").mkdir(parents=True)
    (shared / "src" / "f.py").write_text("body of the shared checkout\n", encoding="utf-8")
    (shared / ".wt").mkdir()
    (shared / ".wt" / "main").mkdir()
    (shared / ".wt" / "main" / "README.md").write_text("the main worktree stays denied\n", encoding="utf-8")
    lanes = tmp_path / "lanes"
    lane = lanes / "alpha" if not worktree_layout else shared / ".wt" / "R.3-alpha"
    for target in (lane, lanes / "sibling" if not worktree_layout else lane):
        target.mkdir(parents=True, exist_ok=True)
    (lane / "README.md").write_text("the lane reads its own file\n", encoding="utf-8")
    venv = lane / ".venv" / "bin"
    venv.mkdir(parents=True, exist_ok=True)
    (venv / "python3").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    if not worktree_layout:
        (lanes / "sibling").mkdir(exist_ok=True)
        (lanes / "sibling" / "README.md").write_text("another lane's tree is not readable\n", encoding="utf-8")
    # the lane tracks a legacy/ file: git must be able to STAT it (lstat EPERM made
    # `git status` print an error line per file — the second half of A-14)
    (lane / "legacy").mkdir(exist_ok=True)
    (lane / "legacy" / "README.md").write_text("imported history in the lane's own tree\n", encoding="utf-8")
    env = {
        "R3_SHARED": str(shared),
        "R3_LANES": str(lanes),
        "R3_LANE_DIR": str(lane),
        "AILOXONE_REFERENCE_REPOSITORY": str(tmp_path / "ref"),
        "R3_SCRATCH_WORKTREES": str(tmp_path / "wt"),
        "R3_CLAUDE_JSON": str(tmp_path / "claude.json"),
        "R3_DENY_ROOT": str(tmp_path / "denyroot"),
    }
    (tmp_path / "claude.json").write_text('{"mcpServers": {}}\n', encoding="utf-8")
    return env


def _run(scripts: Path, env: dict[str, str], command: str) -> subprocess.CompletedProcess[str]:
    full = {**os.environ, **env}
    return subprocess.run(
        ["bash", str(scripts / "sandbox-run.sh"), "alpha", "--", "/bin/bash", "-c", command],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
        env=full,
    )


def _realpath_probe(scripts: Path, env: dict[str, str], target: Path) -> str:
    """``realpath(3)`` through the C library: Python's os.path.realpath swallows the
    EPERM (it answers a best-effort path), the C call is what `uv run` does and what
    the finding measured."""
    script = target.parent / "_realpath_probe.py"
    script.write_text(_REALPATH_SRC, encoding="utf-8")
    done = _run(scripts, env, f"{sys.executable} {script} {target}")
    script.unlink(missing_ok=True)
    return done.stdout.strip() + done.stderr.strip()


def test_lane_canonicalises_its_own_interpreter_under_the_lanes_root(patched_scripts: Path, tmp_path: Path) -> None:
    env = _fixture(tmp_path, worktree_layout=False)
    lane = Path(env["R3_LANE_DIR"])
    control = subprocess.run(
        [sys.executable, "-c", _REALPATH_SRC, str(lane / ".venv" / "bin" / "python3")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "REALPATH-OK" in control.stdout, f"precondition: the target must resolve outside the sandbox: {control}"
    out = _realpath_probe(patched_scripts, env, lane / ".venv" / "bin" / "python3")
    assert "REALPATH-OK" in out, f"A-14 again — the lane cannot canonicalize its own path: {out}"
    own = _run(patched_scripts, env, f"cat {lane / 'README.md'}")
    assert own.returncode == 0, own.stderr
    assert "own file" in own.stdout


def test_lane_canonicalises_its_own_interpreter_under_the_wt_root(patched_scripts: Path, tmp_path: Path) -> None:
    """The A-14 layout proper: the lane sits under the denied ``$SHARED/.wt`` root."""
    env = _fixture(tmp_path, worktree_layout=True)
    lane = Path(env["R3_LANE_DIR"])
    out = _realpath_probe(patched_scripts, env, lane / ".venv" / "bin" / "python3")
    assert "REALPATH-OK" in out, f"A-14 again — the .wt deny covers the lane's own parent: {out}"
    main = _run(patched_scripts, env, f"cat {Path(env['R3_SHARED']) / '.wt' / 'main' / 'README.md'}")
    assert main.returncode != 0, "the metadata allow must not open the main worktree's files"


def test_sibling_lanes_and_root_listings_stay_denied_after_the_metadata_allow(
    patched_scripts: Path, tmp_path: Path
) -> None:
    env = _fixture(tmp_path, worktree_layout=False)
    lane = Path(env["R3_LANE_DIR"])
    sibling = Path(env["R3_LANES"]) / "sibling" / "README.md"
    control = subprocess.run(["cat", str(sibling)], capture_output=True, text=True, check=True)  # noqa: S607
    assert "not readable" in control.stdout, "precondition: the sibling file exists outside the sandbox"
    leak = _run(patched_scripts, env, f"cat {sibling}")
    assert leak.returncode != 0, "file-read-metadata on the lanes root must not read a sibling's data"
    listing = _run(patched_scripts, env, f"ls {Path(env['R3_LANES'])}")
    assert listing.returncode != 0, "listing the lanes root hides sibling names; the metadata allow must not open it"
    listing_wt = _run(patched_scripts, env, f"ls {Path(env['R3_SHARED']) / '.wt'}")
    assert listing_wt.returncode != 0, "listing the .wt root must stay denied for the same reason"
    own = _run(patched_scripts, env, f"cat {lane / 'README.md'}")
    assert own.returncode == 0


def test_git_stats_the_lanes_legacy_files_but_cannot_read_them(patched_scripts: Path, tmp_path: Path) -> None:
    """A-14's second half: the legacy/ deny narrowed to file-read-data. git status
    must be clean and silent; reading the tracked legacy content stays denied."""
    env = _fixture(tmp_path, worktree_layout=False)
    lane = Path(env["R3_LANE_DIR"])
    git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    for args in (
        ["init", "-q", "-b", "main"],
        ["add", "-A"],
        ["-c", "user.name=case", "-c", "user.email=case@example.invalid", "commit", "-qm", "legacy probe"],
    ):
        subprocess.run(["git", *args], cwd=lane, check=True, env=git_env, capture_output=True)  # noqa: S607
    # Past git's one-second racy-index window: inside it git re-hashes every entry,
    # and a content it cannot read (denied, by design) would be reported as M.
    time.sleep(2.0)
    outside = subprocess.run(
        ["git", "status", "--porcelain"],  # noqa: S607
        cwd=lane,
        capture_output=True,
        text=True,
        check=True,
        env=git_env,
    )
    assert outside.stdout.strip() == "", f"precondition: the fixture must be committed and clean: {outside.stdout!r}"
    status = _run(patched_scripts, env, f"git -C {lane} status --porcelain 2>&1")
    assert "Operation not permitted" not in status.stdout, f"git status is A-14-dirty again: {status.stdout!r}"
    assert status.stdout.strip() == "", f"the sandbox changed the lane's own status: {status.stdout!r}"
    read = _run(patched_scripts, env, f"cat {lane / 'legacy' / 'README.md'}")
    assert read.returncode != 0, "the legacy CONTENT stays denied (finding A-7): stat yes, read no"


def test_raw_spelling_of_the_lanes_root_is_normalised_before_rendering(patched_scripts: Path, tmp_path: Path) -> None:
    """Seatbelt matches literal prefixes: a ``/var``-spelled lanes root (the macOS
    symlink spelling of a resolved ``/private/var``) must not silently un-deny the
    sibling lanes — patch 21 renders the deny roots through ``pwd -P``."""
    env = _fixture(tmp_path, worktree_layout=False)
    lanes = Path(env["R3_LANES"])
    raw = Path(str(lanes).replace("/private/var/", "/var/", 1))
    if raw == lanes:
        pytest.skip("the fixture root is not under the /var symlink — no raw spelling to test")
    assert raw.resolve() == lanes.resolve()
    env["R3_LANES_RENDER"] = str(raw)
    sibling = lanes / "sibling" / "README.md"
    leak = _run(patched_scripts, env, f"cat {sibling}")
    assert leak.returncode != 0, (
        "the raw spelling of the lanes root un-denied the sibling lanes: "
        "sandbox-run.sh must resolve DENY_ROOT/LANES_RENDER like it resolves @R3_LANE@"
    )
    own = _run(patched_scripts, env, f"cat {Path(env['R3_LANE_DIR']) / 'README.md'}")
    assert own.returncode == 0, "the lane itself must stay readable with the raw spelling rendered"


def test_the_normalisation_is_what_closes_it(patched_scripts: Path, tmp_path: Path) -> None:
    """Non-vacuity of the wrapper fix: strip the normalisation loop from a copy of
    sandbox-run.sh and the very same raw-spelling fixture LEAKS the sibling."""
    base = tmp_path / "unnormalized"
    (base / "scripts").mkdir(parents=True)
    shutil.copytree(patched_scripts, base / "scripts" / "r3")
    scripts = base / "scripts" / "r3"
    wrapper = scripts / "sandbox-run.sh"
    text = wrapper.read_text(encoding="utf-8")
    start = text.index("for _r3_root_name in DENY_ROOT LANES_RENDER")
    end = text.index("unset _r3_root_name _r3_root") + len("unset _r3_root_name _r3_root\n")
    wrapper.write_text(text[:start] + text[end:], encoding="utf-8")
    env = _fixture(tmp_path, worktree_layout=False)
    lanes = Path(env["R3_LANES"])
    raw = Path(str(lanes).replace("/private/var/", "/var/", 1))
    if raw == lanes:
        pytest.skip("the fixture root is not under the /var symlink — no raw spelling to test")
    env["R3_LANES_RENDER"] = str(raw)
    leak = _run(scripts, env, f"cat {lanes / 'sibling' / 'README.md'}")
    assert leak.returncode == 0, (
        "the un-normalized wrapper must let the sibling through (else the patched "
        "refusal above proves nothing): Seatbelt saw two different spellings of one path"
    )


def test_patch_21_carries_the_profile_and_wrapper_hunks(tmp_path: Path) -> None:
    """The shipped attachment holds both A-14 hunks, and the bytes the probes run agree.

    This test was written while patch 21 was delivered but not applied, so it asked the
    working tree to stay un-patched. The owner has applied the chain since, and that
    assertion can no longer be true without lying about the tree; what the test really
    guards is drift between the attachment and the bytes this module's probes run. So:
    the attachment carries both hunks, and the working bytes sit on one side of the
    chain or the other. ``carried`` — this repository today — must show both of A-14's
    fixes: the metadata allow on each deny root (without it Seatbelt cannot resolve a
    path under a denied root, which is the finding) and the ``pwd -p`` normalisation of
    the deny roots (without it a ``/var`` spelling un-denies the sibling lanes). The
    other side is the pre-A-14 profile, which must still have no metadata allow at all.
    Half-applied bytes are neither side: the chain cannot be taken back off them, they
    are not the base it was cut against, and :func:`r3_support.apply_chain` refuses.
    """
    text = PATCH21.read_text(encoding="utf-8")
    assert "scripts/r3/sandbox.sb" in text
    assert "scripts/r3/sandbox-run.sh" in text
    scripts = materialize_sandbox_files(REPO_ROOT, tmp_path)
    state = apply_chain(tmp_path, SHIPPED_SANDBOX_PATCHES, SANDBOX_FILES)
    profile = (scripts / "sandbox.sb").read_text(encoding="utf-8")
    wrapper = (scripts / "sandbox-run.sh").read_text(encoding="utf-8")
    if state != "carried":
        assert "file-read-metadata" not in profile, (
            "the sandbox bytes are neither the un-patched profile nor a clean "
            "application of the shipped chain — the tests run the chain, not a "
            "drifting copy of the tree"
        )
        return
    for root in ("@R3_SHARED@/.wt", "@R3_LANES@"):
        assert f'(allow file-read-metadata (literal "{root}"))' in profile, (
            f"the chain says it is applied, but the profile cannot resolve {root}: "
            "denying a root that holds a lane also denies the metadata of that root"
        )
    assert "for _r3_root_name in DENY_ROOT LANES_RENDER" in wrapper, (
        "the chain says it is applied, but sandbox-run.sh still renders the deny roots "
        "un-normalised: a /var spelling of them silently un-denies the sibling lanes"
    )
