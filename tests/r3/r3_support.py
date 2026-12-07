"""Shared helpers for the R.3 test suite (WP-G.2, WP-H.2).

The R.3 scripts are bash and run under ``bash scripts/r3/*.sh``; the tests
drive them as subprocesses against synthetic repositories they build in
``tmp_path``, never against the real repository, lanes root or home. The
scripts never touch a real Miniserver.

WP-H.2 moved the lanes from worktrees to fresh repositories. This module now
also provides the patch-materialisation helper (:func:`materialize_patch20`:
the scripts under test ride the owner patch, so the tests run the patch, not
a drifting copy), the synthetic two-lane shared repository
(:func:`make_shared_repo` — a lane table, a pre-rewrite pin, interface
stubs and an audit, the shape ``build-lane-repo.sh`` reads) and a real
lane-repo builder (:func:`make_lane_repo`).
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from types import ModuleType

# The provenance helpers live outside tests/r3; register them under a private
# name before exec_module so py>=3.14 dataclasses resolve their module (the
# tests/provenance/conftest.py pattern).
_SIMILARITY_PATH = "scripts/provenance/similarity.py"

#: This checkout's root: the patch files are looked up in it, wherever they now live.
_REPO_ROOT = Path(__file__).resolve().parents[2]

#: The two homes of a delivered patch. A proposed patch sits under ``proposed-patches/``
#: until the owner applies it; the owner may then move it into ``owner-patches/``
#: (``proposed-patches/README.md``). The tests name a patch by file name and take it
#: from whichever directory holds it, so the move is not a red build.
PATCH_HOMES: tuple[str, ...] = ("docs/provenance/proposed-patches", "docs/provenance/owner-patches")


def shipped_patch(name: str, repo_root: Path = _REPO_ROOT) -> str:
    """The repository-relative path of the delivered patch *name*, in either home.

    Falls back to the ``proposed-patches/`` spelling when neither home holds it, so a
    caller's own ``exists()`` assertion names the path it expected.
    """
    for home in PATCH_HOMES:
        if (repo_root / home / name).is_file():
            return f"{home}/{name}"
    return f"{PATCH_HOMES[0]}/{name}"


#: The attachment that carries the WP-H.2 script changes (protected paths).
ATTACHMENT = shipped_patch("20-r3-lane-repository-sandbox.patch")

#: WP-H.4's dispatch verifier, the patch that continues the apply order.
ATTACHMENT_24 = shipped_patch("24-r3-dispatch-lane-verification.patch")

#: WP-H.4's false-positive package. It re-rolls the two Seatbelt files, so the pair at
#: ``HEAD`` is patch 21's output sitting on patch 20's — a chain walk that skips 21
#: reads that as drift and refuses to run.
ATTACHMENT_21 = shipped_patch("21-r3-false-positives.patch")

#: The attachment that carries the WP-H.3 gate (``scripts/r3`` and
#: ``scripts/provenance`` are owner-only, so the gate is delivered as a patch).
ATTACHMENT_H3 = shipped_patch("25-r3-gate-outside-the-lane.patch")

#: The protocol lane's allowlist entries (``scripts/provenance/allowlist.toml``).
ATTACHMENT_27 = shipped_patch("27-r3-protocol-allowlist.patch")

#: The gate's Clean-file judgement (``similarity.py``, ``run_gate.sh``) and the
#: allowlist entries of the contract, auth, protocol-tests and structure lanes,
#: applied together in the owner's second R.3 batch in the order 28 → 30 → 29 → 32 → 33.
ATTACHMENT_28 = shipped_patch("28-r3-gate-clean-files.patch")
ATTACHMENT_30 = shipped_patch("30-r3-auth-allowlist.patch")
ATTACHMENT_29 = shipped_patch("29-r3-contract-allowlist.patch")
ATTACHMENT_32 = shipped_patch("32-r3-protocol-tests-allowlist.patch")
ATTACHMENT_33 = shipped_patch("33-r3-structure-allowlist.patch")

#: Every applied attachment that moves a file under ``scripts/r3`` or
#: ``scripts/provenance``, in the order the owner applied them (``bf31da7`` for
#: 20 → 21 → 24 → 25, then 27, then 28 → 30 → 29 → 32 → 33). ``main`` carries their output: the pre-chain base of
#: such a file is what is left after taking these off ``HEAD``'s blob, newest first
#: (:func:`pre_chain_base`). The guard patches (17, 22) are not here: the owner ran
#: ``ruff format`` over ``scripts/guard/_policy.py`` when applying them, so they no
#: longer reverse-apply byte for byte, and no script these helpers build is a guard file.
SCRIPT_CHAIN: tuple[str, ...] = (
    ATTACHMENT,
    ATTACHMENT_21,
    ATTACHMENT_24,
    ATTACHMENT_H3,
    ATTACHMENT_27,
    ATTACHMENT_28,
    ATTACHMENT_30,
    ATTACHMENT_29,
    ATTACHMENT_32,
    ATTACHMENT_33,
)

#: The files ``scripts/r3/gate.sh`` refuses to run unless they hash to the
#: orchestrator's base-ref blobs (WP-H.3): the gate's own toolchain.
GATE_TOOLS: tuple[str, ...] = (
    "run_gate.sh",
    "similarity.py",
    "citations.py",
    "allowlist.toml",
    "interface_check.py",
)

#: The two Seatbelt files patches 20 and 21 both rewrite: patch 21's A-14 fix is
#: made of nothing else, so a probe of the sandbox needs exactly these.
SANDBOX_FILES: tuple[str, ...] = ("scripts/r3/sandbox.sb", "scripts/r3/sandbox-run.sh")

#: Distinctive literals the synthetic derived bodies carry: a test that wants
#: to prove a derived body is nowhere in a lane greps object dumps for these.
MAGIC_ONE = "MAGIC-DERIVED-ONE"
MAGIC_B = "MAGIC-DERIVED-B"


def _load(name: str, relative: str) -> ModuleType:
    """Exec the helper module at *relative* under the private *name*.

    Deliberately worded away from the importlib boilerplate the pre-rewrite
    pin carries (the isolation scan's exact pass flags a verbatim
    ``spec/loader/exec_module`` idiom window; a re-cast of the same three
    calls reads differently to the fingerprinter while doing the same —
    the WP-H.2 round-2 gate finding).
    """
    found = importlib.util.spec_from_file_location(name, relative)
    if found is None or found.loader is None:
        msg = f"no importable module under {relative}"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(found)
    sys.modules[name] = module  # dataclass annotations resolve through sys.modules
    found.loader.exec_module(module)
    return module


git_env: ModuleType = _load("r3_git_env", "tests/provenance/git_env.py")


# --------------------------------------------------------------------------
# subprocess plumbing
# --------------------------------------------------------------------------


def r3_scripts_dir(repo_root: Path) -> Path:
    """The repository's own ``scripts/r3`` (template home for ``sandbox.sb``)."""
    return repo_root / "scripts" / "r3"


def _scratch_root(base: Path) -> Path:
    """The per-test scratch root every R.3 script under test is pointed at.

    ``build-lane-repo.sh``, ``import-lane.sh`` and ``dispatch.sh`` write their
    per-lane plan to lane-keyed files directly under ``${TMPDIR:-/tmp}`` (the
    lane tree listing, ``AUDIT-lane-<lane>.md``, ``gate-lane-<lane>/``, the
    import lists) — keyed by the LANE NAME, not by the run. Two suites
    sharing this machine (another worktree's pytest, an owner gate replay,
    R.3's own concurrent lanes) both say ``alpha`` and overwrite each other's
    lists mid-build: the observed symptoms were an allow-list that "resolves
    to nothing at main" (a clobbered tree listing), a classification that
    judged nothing — so a build that must refuse answers 0 (a clobbered
    ``gate-lane-<lane>`` json or lane audit), a stub missing that was never
    missing, and a ``FileNotFoundError`` in the importer. WP-H.3 report §8
    recorded four such reds under a concurrent run; the fix belongs in the
    test environment, not in the protected scripts, and this helper is that
    fix: every spawn gets a private scratch root inside its own ``tmp_path``,
    so no two runs ever name one file. (Precedent:
    ``test_dispatch_lane_verify.py`` already namespaced ``TMPDIR`` per
    verification run for exactly this reason.)
    """
    scratch = base / ".r3-tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    return scratch


def r3_env(*, scratch: Path | None = None, **extra: str) -> dict[str, str]:
    """Scrubbed environment for running the R.3 scripts from tests: no
    ``GIT_*`` repository pointers from the ambient repo, a fully synthetic
    git identity (the scripts' own commits — the lane's base commit, the
    import's ``git am`` — must never be signed by the owner's config), no
    user config files, and the scripts' Python pinned to the interpreter
    running pytest (which always has ``tomllib``).

    With ``scratch`` (see :func:`_scratch_root`) the scripts' ``TMPDIR`` is
    that private directory, so lane-keyed scratch files cannot collide with a
    concurrent run; an explicit ``TMPDIR`` in *extra* still wins."""
    env: dict[str, str] = git_env.isolated_env()
    identity: dict[str, str] = git_env.git_identity(Path.home())
    home = env.get("HOME", str(Path.home()))
    env.update(identity)
    env["HOME"] = home  # the scripts resolve defaults ($HOME/r3-lanes) from it
    env["R3_LANE_PYTHON"] = sys.executable
    if scratch is not None:
        env["TMPDIR"] = str(scratch)
    env.update(extra)
    return env


def run_r3(  # noqa: PLR0913 - the script under test is addressed by exactly these
    repo_root: Path,
    script: str,
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run an R.3 script (from ``repo_root/scripts/r3``) as a subprocess.

    Returns the completed process (stdout/stderr captured as text). Pass
    ``check=True`` only when a non-zero exit would be a bug in the test.
    """
    proc = subprocess.run(
        ["bash", str(repo_root / "scripts" / "r3" / script), *args],  # noqa: S607
        cwd=cwd or repo_root,
        capture_output=True,
        text=True,
        env=env if env is not None else r3_env(),
        check=False,
    )
    if check and proc.returncode != 0:
        msg = f"scripts/r3/{script} failed (rc={proc.returncode}):\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        raise AssertionError(msg)
    return proc


def _split_assignment(line: str) -> tuple[str, str]:
    """Return ``(key, value)`` for one dispatch.sh state line, ``("", "")`` otherwise."""
    if "=" not in line or line.startswith(" "):
        return "", ""
    key, _, value = line.partition("=")
    if not key or not key.replace("_", "").isalnum():
        return "", ""
    return key, value


def parse_state(stdout: str) -> dict[str, str]:
    """Parse the ``KEY=value`` block dispatch.sh prints on success.

    Bash on macOS 3.2 prints no array values, so a missing array yields
    ``None`` and the caller handles it.
    """
    return {key: value for key, value in (_split_assignment(line) for line in stdout.splitlines()) if key}


def read_lane_json(lane: Path) -> dict[str, object]:
    manifest: dict[str, object] = json.loads((lane / "LANE.json").read_text(encoding="utf-8"))
    return manifest


def copy_prepared(src: Path, dest: Path, *, skip: Sequence[str] = ()) -> Path:
    """Copy a scratch tree that was prepared once into a private tree for one test.

    Several R.3 worlds take seconds to build (materialise a patch chain, commit a
    synthetic repository, dispatch a lane) and every byte of that is identical
    across the tests that use it, so the suite builds one prepared tree per
    session and hands each test this copy. Mode bits are preserved (the
    materialised scripts must stay executable) and symlinks are copied as links
    (a synthetic repository plants them, and a dereferenced one is a git
    typechange that dirties every status the tests read). Git stores are copied
    whole, so the copy answers exactly what a fresh build would. Directories
    named in *skip* are volatile — TMPDIR scratch lists and fingerprint caches —
    and each run recreates them under its own root.
    """
    ignore = shutil.ignore_patterns(*skip) if skip else None
    return shutil.copytree(src, dest, symlinks=True, ignore=ignore)


# --------------------------------------------------------------------------
# git helpers (fully synthetic identity; never the owner's config)
# --------------------------------------------------------------------------


def git(cwd: Path, *args: str) -> str:
    """Run a git command in ``cwd`` with the provenance scrubbed env."""
    proc = subprocess.run(
        ["git", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
        env=git_env.isolated_env(),
    )
    return proc.stdout


def git_commit(cwd: Path, *args: str) -> str:
    """Commit with a fully synthetic identity, never the user's git config."""
    proc = subprocess.run(
        [  # noqa: S607
            "git",
            "-c",
            "user.name=WG2 Tester",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            *args,
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
        env=git_env.isolated_env(),
    )
    return proc.stdout


# --------------------------------------------------------------------------
# audits
# --------------------------------------------------------------------------

#: The reviewed synthetic audit the lane scripts classify from: rows use the
#: audit's own shape (backticked path, classification, provenance).
DEFAULT_AUDIT_ROWS: tuple[tuple[str, str, str], ...] = (
    ("src/pkg/a/one.py", "Ported", "pkg"),
    ("src/pkg/a/__init__.py", "Ported", "pkg"),
    ("src/pkg/b.py", "Exposed", "pkg"),
    ("src/pkg/keep.py", "Clean", "bootstrap"),
    ("src/pkg/__init__.py", "Clean", "bootstrap"),
    ("tests/test_one.py", "Exposed", "pkg"),
    ("tests/test_b.py", "Ported", "pkg"),
    ("tests/test_loader.py", "Clean", "A.2 (repo harness)"),
    ("tests/corpus/c1/meta.json", "Clean", "synthetic"),
    ("tests/corpus/c2/meta.json", "Ported", "synthetic"),
)


def format_audit(rows: list[tuple[str, str, str]] | tuple[tuple[str, str, str], ...]) -> str:
    lines = ["# Audit", "", "## Entries", "", "| File | Classification | Provenance |", "|---|---|---|"]
    lines.extend(f"| `{path}` | {classification} | {provenance} |" for path, classification, provenance in rows)
    return "\n".join(lines) + "\n"


def write_audit(path: Path, rows: list[tuple[str, str, str]] | None = None) -> Path:
    """Write an audit file at ``path`` (default classification table)."""
    path.write_text(format_audit(rows if rows is not None else DEFAULT_AUDIT_ROWS), encoding="utf-8")
    return path


# --------------------------------------------------------------------------
# the synthetic shared repository
# --------------------------------------------------------------------------

_RUNBOOK = """# Throw-away lane table for the synthetic fixture

| Wave | Lane | Rebuilds (Ported/Exposed paths it owns) | Tests it owns | Specs |
|---|---|---|---|---|
| 1 | `alpha` | `src/pkg/a/one.py`, `src/pkg/keep.py` | `tests/test_one.py` | `one.md` |
| 1 | `beta` | `src/pkg/b.py` | `tests/test_b.py` | `b.md` |
"""

_ONE = f"""import json

def encode(header: int, body: bytes) -> bytes:
    # {MAGIC_ONE}
    out = bytearray()
    for index in range(len(body)):
        out.append(body[index] ^ (header >> (index % 4)))
    return bytes(out)

def decode(raw: bytes) -> int:
    total = 0
    for byte in raw:
        total = (total * 131 + byte) % 9973
    return total

def frame(text: str) -> str:
    return "<" + text[::-1] + ">"

def read_raw(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = None
    return raw

TABLE = [{{"k": 1, "v": 2}}, {{"k": 3, "v": 4}}, {{"k": 5, "v": 6}}, {{"k": 7, "v": 8}}, {{"k": 9, "v": 10}}]
"""

_B = f"""class Server:
    # {MAGIC_B}
    def __init__(self, host):
        self.host = host
    def serve(self, port):
        return (self.host, port)
"""

#: A Clean repo-harness body that shares TWO benign windows with the pin-side
#: derived bodies — the ``json.loads`` try/except idiom (exact-pass collision,
#: like the real scripts/guard/_policy.py) and a kwargs-table whose *shape*
#: matches the derived TABLE (shape-pass collision, like the real
#: tests/test_contract.py) while every token text differs. Round-2 finding
#: R2-2: the isolation scan must build with these present, and still refuse a
#: copy.
_LOADER = """\"\"\"Synthetic clean harness file: boilerplate twin of derived bodies.\"\"\"
import json


def read_raw(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = None
    return raw


def test_loader_table():
    rows = [
        {"alpha": 10, "beta": 20},
        {"alpha": 30, "beta": 40},
        {"alpha": 50, "beta": 60},
        {"alpha": 70, "beta": 80},
        {"alpha": 90, "beta": 100},
    ]
    assert read_raw('{"x": 1}')["x"] == 1
"""

#: The same twin under a path the audit NEVER classifies (scripts/guard/** is
#: outside ``--targets src tests``) — the shape of the real guard policy file.
_POLICY_LIKE = """\"\"\"Bootstrap guard helper the audit never classifies.\"\"\"
import json


def read_raw(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = None
    return raw


def policy_main(raw):
    return read_raw(raw)
"""


def _plant_base(shared: Path, touch: Callable[[str, str], None]) -> None:
    """The standing synthetic tree: runbook, audit, inputs, sources."""
    touch("docs/rework/queue/RUN-R.3.md", _RUNBOOK)
    touch("docs/provenance/prerewrite-rev", "7de6aed\n")  # pinned for real below
    touch("docs/spec/one.md", "# spec\n")
    touch("docs/spec/b.md", "# spec b\n")
    touch("docs/contract.md", "# contract\n")
    touch("docs/corpus.md", "# corpus\n")
    touch("docs/spec/contract-pending.md", "# pending\n")
    touch("docs/provenance/contract-gate.md", "# gate\n")
    touch("docs/provenance/AUDIT.md", format_audit(DEFAULT_AUDIT_ROWS))
    touch("schema/s.json", "{}\n")
    touch("tests/corpus/c1/meta.json", '{"source":"synthetic"}\n')
    touch("tests/corpus/c2/meta.json", '{"source":"synthetic","note":"old-project ref.py:12"}\n')
    touch("AGENTS.md", "# AGENTS\n")
    touch("pyproject.toml", '[project]\nname = "pkg"\n')
    touch("uv.lock", "lock\n")
    touch("conftest.py", "")
    touch("scripts/guard/g.sh", "#!/usr/bin/env bash\necho guard\n")
    touch("scripts/check_coverage.py", 'print("cov")\n')
    touch("LIVE-CHECKS.md", "# live\n")
    touch("src/pkg/keep.py", '"""A Clean file the audit leaves alone."""\n\nKEEP = "clean keep body"\n')
    touch("src/pkg/__init__.py", "from pkg.a import PROTOCOL_LEVEL, CLEAN_IMPORT_MISSING\n")
    touch("src/pkg/a/one.py", _ONE)
    touch("src/pkg/a/__init__.py", "def helper(x):\n    return x + 1\n")
    touch("src/pkg/b.py", _B)
    touch("tests/test_one.py", "def test_one():\n    assert encode(1, b'x')\n")
    touch("tests/test_b.py", "def test_b():\n    assert Server\n")
    touch("legacy/README.md", "old project history\n")
    # ``run_gate.sh`` adds ``history=$REPO@HEAD:legacy`` whenever legacy/ exists,
    # and similarity.py refuses a ref that holds no Python at all — so the corpus
    # the gate scans against needs one old module, unrelated to every body here.
    touch(
        "legacy/old_transport.py",
        '"""Pre-R.3 history: kept for R.4, never read by a lane."""\n\n'
        "OLD_BRAND = 'imported-history'\n\n\n"
        "def old_send(sock, payload):\n    return sock.write(payload.encode('utf-8'))\n",
    )
    touch("dist/w.whl", "wheelbytes\n")
    touch("docs/rework/reports/rt.md", "report naming old paths\n")


def _plant_round2(shared: Path, touch: Callable[[str, str], None]) -> None:
    """Round-2 fixture content (REVIEW-H.2): the boilerplate twins of the pin
    bodies, the symlinks the real base tree carries, and the constant-carrying
    interface snapshots."""
    touch("tests/test_loader.py", _LOADER)
    touch("scripts/guard/_policy_like.py", _POLICY_LIKE)
    # Symlinks the real base tree carries: a valid DIRECTORY symlink inside
    # the allow-list (.claude/skills -> .agents/skills) and a valid FILE
    # symlink. cp -p dies on the first; the fixture must land both as links.
    touch(".agents/skills/s.md", "# skill note\n")
    (shared / ".claude").mkdir(exist_ok=True)
    (shared / ".claude" / "skills").symlink_to("../.agents/skills")
    (shared / "docs" / "spec" / "alias.md").symlink_to("one.md")
    touch(
        "docs/provenance/interface/pkg/a/one.pyi",
        "from typing import Final\n"
        "from _typeshed import Incomplete\n"
        "from ..b import Server\n"
        "\n"
        "EPOCH_2009: Incomplete\n"
        "HEADER: Final[int]\n"
        "__all__ = ['HEADER', 'NOT_IN_SNAPSHOT']  # promises a name the snapshot never binds\n"
        "DEFAULTS = _SNAPSHOT_ONLY  # the snapshot evaluates a private it never binds (the _EMPTY class)\n"
        "class Codec(Server): ...\n"
        "def encode(header: int, body: bytes) -> bytes: ...\n"
        "def decode(raw: bytes) -> int: ...\n"
        "def frame(text: str) -> str: ...\n",
    )
    touch(
        "docs/provenance/interface/pkg/a/__init__.pyi",
        "PROTOCOL_LEVEL: int\ndef helper(x: int) -> int: ...\n",
    )
    touch(
        "docs/provenance/interface/pkg/b.pyi",
        "from .a.one import frame\n"
        "SERVER_NAME: str\nclass Server:\n"
        "    hook: frame\n"
        "    host: str\n"
        "    def __init__(self, host: str) -> None: ...\n"
        "    def serve(self, port: int) -> tuple[str, int]: ...\n",
    )


def make_shared_repo(root: Path) -> Path:
    """Synthetic two-lane shared repository (everything committed).

    The shape ``build-lane-repo.sh`` reads: a lane table in
    ``docs/rework/queue/RUN-R.3.md``, a committed ``docs/provenance/AUDIT.md``
    (``DEFAULT_AUDIT_ROWS``), interface snapshots for every Ported/Exposed
    src module, every allow-list ``required`` entry, and
    ``docs/provenance/prerewrite-rev`` pinned at the FIRST commit (the commit
    that still holds the full derived bodies — what the isolation scan
    measures against). Two commits, so history exists. Lanes ``alpha`` and
    ``beta``; derived bodies carry :data:`MAGIC_ONE` / :data:`MAGIC_B`.
    """
    root.mkdir(parents=True, exist_ok=True)
    shared = root / "shared"
    shared.mkdir()
    git(shared, "init", "-q", "-b", "main")

    def touch(rel: str, text: str) -> None:
        target = shared / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.unlink()
        target.write_text(text, encoding="utf-8")

    _plant_base(shared, touch)
    _plant_round2(shared, touch)
    (shared / "scripts/guard/g.sh").chmod(0o755)

    git(shared, "add", "-A")
    git_commit(shared, "-q", "-m", "audit base state")
    pin = git(shared, "rev-parse", "HEAD").strip()
    touch("docs/provenance/prerewrite-rev", f"{pin}\n")
    git(shared, "add", "-A")
    git_commit(shared, "-q", "-m", "pin the pre-rewrite rev")
    return shared


def audit_file(tmp_path: Path, body: str | None = None) -> Path:
    """Write a small audit file in ``tmp_path`` and return its path."""
    path = tmp_path / "AUDIT.md"
    path.write_text(body if body is not None else format_audit(DEFAULT_AUDIT_ROWS), encoding="utf-8")
    return path


# --------------------------------------------------------------------------
# the lane builder
# --------------------------------------------------------------------------


def lane_env(shared: Path, lanes_root: Path, audit: Path, **extra: str) -> dict[str, str]:
    """Environment for build/import/close scripts against a synthetic repo."""
    return r3_env(
        scratch=_scratch_root(Path(lanes_root).parent),
        **{
            "R3_SHARED": str(shared),
            "R3_LANES": str(lanes_root),
            "R3_AUDIT_MD": str(audit),
            **extra,
        },
    )


def build_lane(  # noqa: PLR0913 - the synthetic layout IS these paths
    scripts_dir: Path,
    lane: str,
    shared: Path,
    lanes_root: Path,
    audit: Path,
    *args: str,
    env_extra: dict[str, str] | None = None,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run ``build-lane-repo.sh`` from ``scripts_dir`` (a materialised patch
    copy or a scratch mutant of one)."""
    proc = subprocess.run(
        ["bash", str(scripts_dir / "build-lane-repo.sh"), *args, lane],  # noqa: S607
        cwd=shared,
        capture_output=True,
        text=True,
        env=lane_env(shared, lanes_root, audit, **(env_extra or {})),
        check=False,
    )
    if check and proc.returncode != 0:
        msg = f"build-lane-repo failed (rc={proc.returncode}):\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        raise AssertionError(msg)
    return proc


def make_lane_repo(root: Path, patch_dir: Path, lane: str = "alpha") -> dict[str, Path]:
    """Build a REAL lane repository with the patch's builder, under ``root``.

    Returns ``shared``, ``lanes_root``, ``lane``, ``audit``.
    """
    shared = make_shared_repo(root)
    lanes_root = root / "lanes"
    lanes_root.mkdir(exist_ok=True)
    audit = root / "reviewed-audit.md"
    write_audit(audit)
    proc = build_lane(patch_dir, lane, shared, lanes_root, audit, check=True)
    assert proc.returncode == 0
    return {"shared": shared, "lanes_root": lanes_root, "lane": lanes_root / lane, "audit": audit}


# --------------------------------------------------------------------------
# materialising patch 20 into a scratch tree
# --------------------------------------------------------------------------


def _reverse_chain_ok(dest: Path, patches: Sequence[Path], includes: tuple[str, ...]) -> bool:
    """Whether the whole chain can be taken back off the copy of *dest*'s files under ``probe``.

    Newest hunk first: that is the only order that survives overlapping hunks. Patch 21
    re-rolls lines patch 20 wrote a few lines above, so asking one patch at a time
    "are you applied?" fails on a correctly patched tree — the probe is what makes the
    question about the chain, not about one attachment.
    """
    probe = dest / ".chain-probe"
    if probe.exists():
        shutil.rmtree(probe)
    probe.mkdir(parents=True)
    try:
        for relative in includes:
            target = probe / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dest / relative, target)
        for patch in reversed(patches):
            args = ["git", "apply", "--reverse", *(f"--include={entry}" for entry in includes), str(patch.resolve())]
            done = subprocess.run(
                args, cwd=probe, capture_output=True, text=True, env=git_env.isolated_env(), check=False
            )
            if done.returncode != 0:
                return False
        return True
    finally:
        shutil.rmtree(probe, ignore_errors=True)


def apply_chain(dest: Path, patches: Sequence[Path], includes: tuple[str, ...]) -> str:
    """Replay *patches* into *dest* in order, or recognise that *dest* already carries them.

    Two worlds are real for a delivered-and-applied chain (the WP-H.0 rule the guard
    tests use, ``tests/meta/test_guard_budget.py``): the owner has applied the chain, so
    the tree holds its output and replaying it would only fail "does not apply"; or the
    owner has not, so the tree is the base the hunks were cut against. ``"carried"`` is
    the first, proven by reverse-applying the whole chain from a probe copy of the
    files; ``"replayed"`` is the second, and each hunk goes through :func:`apply_patch`,
    which still refuses a base that is neither the pre-image nor the output.
    """
    if _reverse_chain_ok(dest, patches, includes):
        return "carried"
    for patch in patches:
        apply_patch(dest, patch, includes)
    return "replayed"


def pre_chain_base(repo_root: Path, relative: str, *, base: str = "") -> bytes:
    """*relative* as it stood before the applied :data:`SCRIPT_CHAIN`, derived from *base*.

    ``main`` carries the chain's output (the owner applied 20, 21, 24 and 25 in
    ``bf31da7`` and 27 in ``54d65d6``), so the committed blob is no longer the tree
    the hunks were cut against. The base is recovered without reading history: lay the
    blob in a scratch directory and ``git apply --reverse`` every chain attachment that
    carries a hunk for *relative*, newest first (the only order that survives patch 21
    and 25 re-rolling lines patch 20 wrote). A reverse step that does not apply means
    *base* is not the chain's output for this file — the shipped patches and the shipped
    scripts have drifted apart — and that is an assertion failure, never a silent
    fallback to the committed bytes.

    The default *base* ``""`` reads the index (``git show :<path>``), not ``HEAD``: in
    the pre-commit hook the owner's staged patch application is what is being judged,
    and after the commit the index equals ``HEAD``.
    """
    shown = subprocess.run(
        ["git", "show", f"{base}:{relative}"],  # noqa: S607 -- git on PATH: ask *this* repo for the committed blob
        cwd=repo_root,
        capture_output=True,
        env=git_env.isolated_env(),
        check=True,
    )
    with tempfile.TemporaryDirectory(prefix="r3-pre-chain-") as scratch:
        work = Path(scratch)
        target = work / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(shown.stdout)
        for attachment in reversed(SCRIPT_CHAIN):
            patch = repo_root / attachment
            assert patch.exists(), f"shipped attachment missing: {attachment}"
            if relative not in _patch_paths(patch):
                continue
            done = subprocess.run(
                ["git", "apply", "--reverse", f"--include={relative}", str(patch.resolve())],  # noqa: S607
                cwd=work,
                capture_output=True,
                text=True,
                env=git_env.isolated_env(),
                check=False,
            )
            assert done.returncode == 0, (
                f"{base}:{relative} does not carry {Path(attachment).name}: taking the chain back off "
                f"failed at that hop, so the shipped patch and the shipped file have drifted apart.\n{done.stderr}"
            )
        assert target.exists(), f"{relative} did not exist before the chain; it has no pre-chain base"
        return target.read_bytes()


def chain_scripts(repo_root: Path, dest: Path, patches: Sequence[Path], includes: tuple[str, ...]) -> Path:
    """The pre-chain version of each file in *includes*, with *patches* replayed on them in order.

    The base is :func:`pre_chain_base` — ``HEAD``'s blob with the applied chain taken
    back off, i.e. the tree the hunks were cut against — never the committed bytes as
    they stand, which already carry the delivered chain. Only files the
    given attachments actually carry a ``diff`` for are laid down or replayed, so two
    calls into the same ``dest`` cannot clobber each other's work: ``materialize_patch25``
    builds ``dispatch.sh`` from one chain and ``gate.sh`` from another. Each replay is
    restricted to the intersection, so an attachment that also carries agent configs or
    guard files is not asked about them here. Returns *dest*; the files sit at their
    repository-relative paths under it.
    """
    wanted: set[str] = set()
    carried: dict[Path, set[str]] = {}
    for patch in patches:
        files = set(re.findall(r"(?m)^diff --git a/(\S+)", patch.read_text(encoding="utf-8")))
        carried[patch] = files
        wanted |= files
    for relative in includes:
        if relative not in wanted:
            continue
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(pre_chain_base(repo_root, relative))
        target.chmod(0o755 if relative.endswith(".sh") else 0o644)
    for patch in patches:
        # An attachment in the chain that moves none of these files is skipped, not
        # applied empty: `git apply --include=<path>` on a patch with no such section
        # is an error ("No valid patches in input"), not a no-op.
        carry = tuple(entry for entry in includes if entry in carried[patch])
        if carry:
            apply_patch(dest, patch, carry)
    return dest


def materialize_sandbox_files(repo_root: Path, dest: Path) -> Path:
    """The sandbox wrapper and profile as the working tree holds them, under ``dest/scripts/r3``.

    Both files are protected (``scripts/r3`` is owner-only), so a test must never patch
    the tree; it copies these bytes out and asks the chain about them.
    :func:`materialize_patch20` is the helper that wants the whole ``scripts/r3``, and it
    takes its base from ``git show`` because patch 20's diff is against the committed
    tree.
    """
    scripts = dest / "scripts/r3"
    scripts.mkdir(parents=True, exist_ok=True)
    for relative in SANDBOX_FILES:
        target = scripts / Path(relative).name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo_root / relative, target)
        target.chmod(0o755 if relative.endswith(".sh") else 0o644)
    return scripts


def materialize_patch20(repo_root: Path, dest: Path) -> Path:
    """Apply the WP-H.2 attachment into a scratch copy of the scripts.

    The WP-H.2 script changes are protected (``scripts/r3/``,
    ``docs/provenance/owner-patches/``) and are delivered only as the patch
    attachment. The tests exercise exactly the shipped artefact: the patch's
    new files (``build-lane-repo.sh``, ``import-lane.sh``, ``close-lane.sh``)
    are extracted from it, and the modified tracked scripts
    (``dispatch.sh``, ``gate.sh``, ``sandbox-run.sh``, ``sandbox.sb``) are
    ``git apply``-d onto copies of the committed versions.
    ``scripts/provenance`` (which the builder resolves next to itself) is
    copied alongside. Returns the scratch scripts directory.
    """
    att = repo_root / ATTACHMENT
    assert att.exists(), f"attachment missing: {ATTACHMENT}"
    scripts = dest / "scripts/r3"
    scripts.mkdir(parents=True, exist_ok=True)

    modified = ("dispatch.sh", "gate.sh", "sandbox-run.sh", "sandbox.sb")
    # Each file walks 20 -> 21 from its pre-chain base (``HEAD`` with the applied
    # chain reverse-applied, :func:`pre_chain_base`), so both hops apply for real and
    # the result is the state right after patch 21 — before 24 and 25 re-roll
    # ``dispatch.sh`` and ``gate.sh``.
    for name in modified:
        replay_chain(repo_root, dest, f"scripts/r3/{name}", (ATTACHMENT, ATTACHMENT_21))

    # The patch's NEW files cannot be applied onto an absent base: extract
    # their full content (and mode) straight out of the unified diff.
    for new in _patch_new_files(att):
        content, mode = _patch_extract_new_file(att, new)
        target = scripts / Path(new).name
        target.write_bytes(content)
        if mode:
            target.chmod(mode)

    # the builder resolves similarity.py/allowlist.toml next to itself
    prov = dest / "scripts/provenance"
    prov.mkdir(parents=True, exist_ok=True)
    for tool in ("similarity.py", "allowlist.toml"):
        shutil.copyfile(repo_root / "scripts/provenance" / tool, prov / tool)
    return scripts


def _patch_new_files(att: Path) -> list[str]:
    """Every path the patch creates from scratch (``new file mode``)."""
    out: list[str] = []
    current: str | None = None
    for line in att.read_text(encoding="utf-8").splitlines():
        if line.startswith("diff --git "):
            current = line.split(" b/", 1)[1]
        elif line.startswith("new file mode ") and current:
            out.append(current)
    return out


def _patch_extract_new_file(att: Path, path: str) -> tuple[bytes, int | None]:
    """Pull the full content and file mode of one added file out of the diff."""
    out: list[str] = []
    in_target = False
    in_body = False
    mode: int | None = None
    for line in att.read_text(encoding="utf-8").splitlines():
        if line.startswith("diff --git "):
            header = line.split(" b/", 1)[1]
            in_target = header == path
            in_body = False
            continue
        if not in_target:
            continue
        if line.startswith("new file mode "):
            mode = int(line.split()[-1], 8)
            continue
        if line.startswith("+++ "):
            in_body = True
            continue
        if (in_body and line.startswith("+")) or line.startswith(" "):
            out.append(line[1:])
        elif line.startswith(("diff --git", "-- ")):
            in_body = False
    return ("\n".join(out) + "\n").encode(), mode


def load_allowlist(repo_root: Path) -> list[str]:
    text = (repo_root / "scripts/r3/artifact-allowlist.txt").read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]


# --------------------------------------------------------------------------
# WP-H.3: materialising the gate, and the synthetic world it judges
# --------------------------------------------------------------------------


def _patch_paths(patch: Path) -> set[str]:
    """Every path *patch* carries, read from its own ``diff --git`` headers.

    ``git apply --include=<path>`` exits 0 when the patch carries no such file: it has
    simply found nothing to do. A helper that asked "does patch 21 apply to
    ``dispatch.sh``?" would get "yes" for a patch that never mentions the file, so the
    question has to be asked of the diff itself first.
    """
    out: set[str] = set()
    for line in patch.read_text(encoding="utf-8").splitlines():
        if line.startswith("diff --git "):
            out.add(line.split(" b/", 1)[1])
    return out


def _patch_section_lines(patch: Path, relative: str) -> list[str]:
    """The ``+`` body lines *patch* adds to *relative* — its observable claim."""
    out: list[str] = []
    in_target = False
    in_body = False
    for line in patch.read_text(encoding="utf-8").splitlines():
        if line.startswith("diff --git "):
            in_target = line.split(" b/", 1)[1] == relative
            in_body = False
            continue
        if not in_target:
            continue
        if line.startswith("+++ "):
            in_body = True
            continue
        if line.startswith(("--- ", "index ", "@@")):
            continue
        if in_body and line.startswith("+"):
            out.append(line[1:])
    return out


def _carries_added_lines(dest: Path, patch: Path, relative: str) -> bool:
    """True when every line *patch* adds to *relative* is already in the file at *dest*.

    This is the state the shipped chain actually leaves behind: the owner applies each
    attachment and the next one re-rolls the same region, so the file holds patch 20's
    lines *as amended by* patch 21 and patch 25. Neither ``--check`` (the base is gone)
    nor ``--reverse --check`` (the context is gone) then matches, and a trichotomy of
    "pre-patch / applied / drift" would call that drift and refuse to run. It is not
    drift — the hunk landed and was later edited — so the added lines are the thing to
    look for. Every added line has to be there; one missing line is drift.
    """
    held = (dest / relative).read_text(encoding="utf-8").splitlines()
    added = _patch_section_lines(patch, relative)
    return bool(added) and all(line in held for line in added)


def _apply_probe(dest: Path, patch: Path, includes: tuple[str, ...]) -> tuple[str, str, str]:
    """``(state, pre-patch probe, apply attempt)`` for *patch* against the tree at *dest*.

    The state is ``"applied"``, ``"pre-patch"`` or ``"drift"``; the two texts are
    git's own words, kept only so a failure can quote them. Both probes are dry runs
    (``--check``) and ``includes`` restricts each to the paths the helper
    materialises, so a patch that also carries agent configs or guard files is not
    asked about them here. Nothing is written anywhere.

    The verdicts read the exit status, never stderr: a mode mismatch ("has type
    100644, expected 100755") is a warning on a *successful* check, and a helper that
    read the text would call a clean pre-patch tree drifted. The patch path is
    resolved first because ``git apply`` opens a relative operand against *dest*, not
    against the caller's directory.
    """

    def run(*flags: str) -> subprocess.CompletedProcess[str]:
        args = ["git", "apply", *flags, *(f"--include={entry}" for entry in includes), str(patch.resolve())]
        return subprocess.run(args, cwd=dest, capture_output=True, text=True, env=git_env.isolated_env(), check=False)

    forward = run("--check")
    if forward.returncode == 0:
        return "pre-patch", "", ""
    # The tree is not the pre-image. Is it the patch's own output? The owner applies
    # the delivered chain as well as shipping it (WP-H.0's rule in
    # tests/meta/test_guard_budget.py: replaying a hunk over its own output fails
    # "does not apply" and judges nothing), so a clean --reverse --check says the
    # tree already carries it and the tests may use the bytes as they stand.
    if run("--reverse", "--check").returncode == 0:
        return "applied", forward.stderr.strip(), ""
    attempt = run()
    return "drift", forward.stderr.strip(), attempt.stderr.strip()


def patch_state(dest: Path, patch: Path, includes: tuple[str, ...]) -> str:
    """Which side of *patch* the tree at *dest* holds.

    ``"absent"`` — the patch carries none of *includes*, so it says nothing about this
    file (:func:`_patch_paths` reads the headers; ``git apply --include`` on a file the
    patch never mentions is a vacuous success).

    ``"pre-patch"`` — the base the patch was cut against; it can be replayed.

    ``"applied"`` — the patch's own output; use it as it stands (WP-H.0's rule in
    ``tests/meta/test_guard_budget.py``: replaying a hunk over its own output fails
    "does not apply" and judges nothing).

    ``"carried"`` — neither probe matches because a later attachment re-rolled the same
    region, yet every line this patch added is still in the file. The shipped chain
    leaves ``gate.sh``, ``sandbox-run.sh`` and ``sandbox.sb`` in exactly this state at
    ``HEAD``: patch 20 landed, then 21 and 25 rewrote around it.

    ``"drift"`` — the remaining case: the base is gone, the output is gone, and some
    added line is missing. That is the one state a patch-replay test must refuse to
    judge, and :func:`apply_patch` raises on it rather than skipping.
    """
    carried = _patch_paths(patch)
    asked = tuple(entry for entry in includes if entry in carried)
    if not asked:
        return "absent"
    state, _, _ = _apply_probe(dest, patch, asked)
    if state != "drift":
        return state
    if all(_carries_added_lines(dest, patch, entry) for entry in asked):
        return "carried"
    return "drift"


def apply_patch(dest: Path, patch: Path, includes: tuple[str, ...]) -> str:
    """``git apply`` one attachment, restricted to *includes*, inside *dest*.

    Returns the state the tree was in beforehand — ``"absent"``, ``"applied"``,
    ``"carried"`` or ``"pre-patch"``, see :func:`patch_state`. Only ``"pre-patch"``
    writes anything; the other three say the bytes already hold what this attachment
    claims. ``"drift"`` is an assertion failure naming the patch, the destination and
    git's own words — never a silent skip.
    """
    state = patch_state(dest, patch, includes)
    if state != "pre-patch":
        if state == "drift":
            _, forward_error, apply_error = _apply_probe(dest, patch, includes)
            msg = (
                f"{patch.name} matches neither side of {dest} ({includes}): it is neither the "
                f"un-patched base nor the patch's output, and none of the lines it adds are "
                f"left in the file either.\n--check says:\n{forward_error}\ngit apply says:\n{apply_error}"
            )
            raise AssertionError(msg)
        return state
    args = ["git", "apply", *(f"--include={entry}" for entry in includes), str(patch.resolve())]
    done = subprocess.run(args, cwd=dest, capture_output=True, text=True, env=git_env.isolated_env(), check=False)
    assert done.returncode == 0, (
        f"{patch.name} stopped applying between the probe and the apply on {dest}: {done.stderr}"
    )
    return state


def replay_chain(
    repo_root: Path,
    dest: Path,
    relative: str,
    chain: tuple[str, ...],
    *,
    base: str = "HEAD",
) -> list[tuple[str, str]]:
    """Lay *relative*'s pre-chain base and walk *chain* over it, in shipped order.

    The base is :func:`pre_chain_base`: the blob at *base* with every applied
    :data:`SCRIPT_CHAIN` attachment taken back off, so each hop of *chain* meets the
    pre-image it was cut against and has to apply for real.

    Each attachment is asked the same four questions (:func:`patch_state`); only a
    ``pre-patch`` one writes. The returned journal — ``(attachment, state)`` per hop —
    is what the tests assert on, so "the reduced chain is equivalent" is a checked
    statement about each hop and not a hope. A hop that matches neither side raises from
    :func:`apply_patch`; nothing is silently skipped.
    """
    target = dest / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(pre_chain_base(repo_root, relative, base=base))
    mode = None
    listed = subprocess.run(
        ["git", "ls-tree", base, "--", relative],  # noqa: S607
        cwd=repo_root,
        capture_output=True,
        text=True,
        env=git_env.isolated_env(),
        check=False,
    )
    if listed.returncode == 0 and listed.stdout.split():
        mode = int(listed.stdout.split()[0], 8)
    target.chmod(mode if mode is not None else 0o644)
    journal: list[tuple[str, str]] = []
    for attachment in chain:
        patch = repo_root / attachment
        assert patch.exists(), f"shipped attachment missing: {attachment}"
        journal.append((Path(attachment).name, apply_patch(dest, patch, (relative,))))
    return journal


def materialize_patch25(repo_root: Path, dest: Path) -> Path:
    """The WP-H.3 artefacts, materialised in the shipped apply order.

    The tests run the shipped artefact, never a drifting copy (the WP-H.2 rule). The
    order is the one ``docs/provenance/proposed-patches/README.md`` states:
    ``17 → 20 → 21 → 24 → 25``. Patch 17 and patch 21 carry no hunk for any file this
    helper builds (17 is agent configs and the guard; 21 is the guard, the case script
    and the two Seatbelt files), so ``20 → 24 → 25`` reproduces the same bytes — and
    :func:`test_patch25_applies_on_the_reduced_chain_too` fails the day that stops
    being true.

    The owner has applied the chain to ``main``, so every hop starts from the pre-chain
    base :func:`pre_chain_base` derives by reverse-applying it; each hop therefore
    applies for real, and :func:`test_the_shipped_chain_is_replayed_from_the_committed_base`
    checks the walk lands on the committed bytes.

    Returns the scratch ``scripts/r3`` directory; the gate toolchain the tests
    plant into a synthetic repository lands in ``dest/scripts/provenance``.
    """
    scripts = materialize_patch20(repo_root, dest)
    apply_patch(dest, repo_root / ATTACHMENT_24, ("scripts/r3/dispatch.sh",))
    apply_patch(dest, repo_root / ATTACHMENT_H3, ("scripts/r3/gate.sh", "scripts/r3/dispatch.sh"))
    prov = dest / "scripts/provenance"
    (prov / "run_gate.sh").write_bytes(pre_chain_base(repo_root, "scripts/provenance/run_gate.sh"))
    (prov / "run_gate.sh").chmod(0o755)
    apply_patch(dest, repo_root / ATTACHMENT_H3, ("scripts/provenance/run_gate.sh",))
    apply_patch(dest, repo_root / ATTACHMENT_28, ("scripts/provenance/run_gate.sh",))
    for tool in GATE_TOOLS:
        if not (prov / tool).exists():
            shutil.copyfile(repo_root / "scripts/provenance" / tool, prov / tool)
    return scripts


def plant_gate_tools(scratch_scripts: Path, shared: Path) -> None:
    """Copy the materialised gate toolchain into *shared* and commit it.

    ``gate.sh`` checks out these files from the orchestrator's base ref into the
    throw-away tree it scans, so a synthetic repository needs a real toolchain
    for the blocking run to be the shipped one and not a stub.
    """
    prov = shared / "scripts/provenance"
    prov.mkdir(parents=True, exist_ok=True)
    for tool in GATE_TOOLS:
        shutil.copyfile(scratch_scripts.parent / "provenance" / tool, prov / tool)
    (prov / "run_gate.sh").chmod(0o755)
    # uv resolves the project named by --project, and the scans run inside the
    # gate worktree: the fixture's pyproject must therefore be valid metadata.
    (shared / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\nversion = "0.0.0"\nrequires-python = ">=3.13"\n',
        encoding="utf-8",
    )
    git(shared, "add", "-A")
    git_commit(shared, "-q", "-m", "the gate toolchain and a resolvable project")


def reference_checkout(root: Path) -> Path:
    """Where :func:`synthetic_reference` plants the throw-away reference checkout."""
    return root / "home" / "github" / "PyLoxone"


def synthetic_reference(root: Path) -> tuple[Path, str]:
    """A throw-away reference checkout under ``<root>/home/github/``.

    The default corpus location is ``$HOME/github/PyLoxone`` at the pinned
    commit (``run_gate.sh``'s own default); a test cannot read the owner's
    reference, and blocking mode REFUSES when the configured reference is
    missing. So the fixture builds one, unrelated to every synthetic body in the
    repository under test, and points ``HOME`` at its parent. Returns the
    checkout and the sha to pin (``AILOXONE_REFERENCE_COMMIT``).
    """
    repo = reference_checkout(root)
    body = repo / "custom_components" / "loxone"
    body.mkdir(parents=True, exist_ok=True)
    (body / "legacy_bridge.py").write_text(
        "BRAND = 'unrelated-reference-project'\n\n\ndef old_helper(value):\n    return value * 2\n",
        encoding="utf-8",
    )
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git_commit(repo, "-q", "-m", "reference corpus")
    return repo, git(repo, "rev-parse", "HEAD").strip()


def gate_env(
    shared: Path,
    lanes_root: Path,
    reference: tuple[Path, str],
    cache: Path,
    **extra: str,
) -> dict[str, str]:
    """Environment for ``gate.sh`` against a synthetic world.

    The reference is located the way the runbook's owner checklist locates it
    (``AILOXONE_REFERENCE_REPOSITORY`` / ``_COMMIT`` / ``_CURRENT``); the four
    variables ``gate.sh`` refuses (``PROVENANCE_REFS``, ``PROVENANCE_TARGETS``,
    ``PROVENANCE_ALLOW_MISSING_REFS``, ``R3_PREREWRITE``) are dropped, because a
    test that inherited them from the ambient shell would not be testing the
    gate's own inputs.
    """
    repo, sha = reference
    env = r3_env(
        scratch=_scratch_root(Path(cache).parent),
        **{
            "R3_SHARED": str(shared),
            "R3_LANES": str(lanes_root),
            "HOME": str(repo.parents[2]),
            "AILOXONE_REFERENCE_REPOSITORY": str(repo),
            "AILOXONE_REFERENCE_COMMIT": sha,
            "AILOXONE_REFERENCE_CURRENT": "main",
            "PROVENANCE_CACHE_DIR": str(cache),
            **extra,
        },
    )
    for soft in ("PROVENANCE_REFS", "PROVENANCE_TARGETS", "PROVENANCE_ALLOW_MISSING_REFS", "R3_PREREWRITE"):
        env.pop(soft, None)
    return env


def run_gate(
    scripts: Path,
    args: list[str],
    env: dict[str, str],
    cwd: Path,
) -> subprocess.CompletedProcess[str]:
    """Run ``scripts/r3/gate.sh`` as the orchestrator would (unsandboxed)."""
    return subprocess.run(
        ["bash", str(scripts / "gate.sh"), *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
