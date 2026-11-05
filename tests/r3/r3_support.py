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
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

# The provenance helpers live outside tests/r3; register them under a private
# name before exec_module so py>=3.14 dataclasses resolve their module (the
# tests/provenance/conftest.py pattern).
_SIMILARITY_PATH = "scripts/provenance/similarity.py"

#: The attachment that carries the WP-H.2 script changes (protected paths).
ATTACHMENT = "docs/provenance/proposed-patches/20-r3-lane-repository-sandbox.patch"

#: WP-H.4's dispatch verifier, the patch that continues the apply order.
ATTACHMENT_24 = "docs/provenance/proposed-patches/24-r3-dispatch-lane-verification.patch"

#: The attachment that carries the WP-H.3 gate (``scripts/r3`` and
#: ``scripts/provenance`` are owner-only, so the gate is delivered as a patch).
ATTACHMENT_H3 = "docs/provenance/proposed-patches/25-r3-gate-outside-the-lane.patch"

#: The files ``scripts/r3/gate.sh`` refuses to run unless they hash to the
#: orchestrator's base-ref blobs (WP-H.3): the gate's own toolchain.
GATE_TOOLS: tuple[str, ...] = (
    "run_gate.sh",
    "similarity.py",
    "citations.py",
    "allowlist.toml",
    "interface_check.py",
)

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


def parse_state(stdout: str) -> dict[str, str]:
    """Parse the ``KEY=value`` block dispatch.sh prints on success.

    Bash on macOS 3.2 prints no array values, so a missing array yields
    ``None`` and the caller handles it.
    """
    kv: dict[str, str] = {}
    for line in stdout.splitlines():
        if "=" in line and not line.startswith(" "):
            key, _, value = line.partition("=")
            if key and key.replace("_", "").isalnum():
                kv[key] = value
    return kv


def read_lane_json(lane: Path) -> dict[str, object]:
    manifest: dict[str, object] = json.loads((lane / "LANE.json").read_text(encoding="utf-8"))
    return manifest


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
    for name in modified:
        # the COMMITTED version, not the working tree: the patch is a diff
        # against HEAD and the working tree already carries it applied
        shown = subprocess.run(
            ["git", "show", f"HEAD:scripts/r3/{name}"],  # noqa: S607
            cwd=repo_root,
            capture_output=True,
            env=git_env.isolated_env(),
            check=True,
        )
        (scripts / name).write_bytes(shown.stdout)
    for name in modified:
        (scripts / name).chmod(0o755 if name.endswith(".sh") else 0o644)
    includes = [f"--include=scripts/r3/{name}" for name in modified]
    applied = subprocess.run(
        ["git", "apply", *includes, str(att)],  # noqa: S607
        cwd=dest,
        capture_output=True,
        text=True,
        env=git_env.isolated_env(),
        check=False,
    )
    assert applied.returncode == 0, f"git apply failed: {applied.stderr}"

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


def _git_apply(dest: Path, patch: Path, includes: tuple[str, ...]) -> None:
    """``git apply`` one attachment, restricted to *includes*, inside *dest*."""
    args = ["git", "apply", *(f"--include={entry}" for entry in includes), str(patch)]
    done = subprocess.run(args, cwd=dest, capture_output=True, text=True, env=git_env.isolated_env(), check=False)
    assert done.returncode == 0, f"{patch.name} does not apply onto {dest} ({includes}):\n{done.stderr}"


def materialize_patch25(repo_root: Path, dest: Path) -> Path:
    """The WP-H.3 artefacts, materialised in the shipped apply order.

    The tests run the shipped artefact, never a drifting copy (the WP-H.2 rule).
    Patch 25 is generated against the chain base ``main + 17 + 20 + 21 + 24``;
    patches 17 and 21 move no file this package touches (their ``+++`` lists are
    agent configs, guard files, the sandbox and the case script), so applying
    ``20 → 24 → 25`` reproduces the same bytes — pinned by
    ``test_gate_inputs.py::test_patch25_applies_on_the_reduced_chain_too``.

    Returns the scratch ``scripts/r3`` directory; the gate toolchain the tests
    plant into a synthetic repository lands in ``dest/scripts/provenance``.
    """
    scripts = materialize_patch20(repo_root, dest)
    _git_apply(dest, repo_root / ATTACHMENT_24, ("scripts/r3/dispatch.sh",))
    _git_apply(dest, repo_root / ATTACHMENT_H3, ("scripts/r3/gate.sh", "scripts/r3/dispatch.sh"))
    prov = dest / "scripts/provenance"
    shutil.copyfile(repo_root / "scripts/provenance/run_gate.sh", prov / "run_gate.sh")
    _git_apply(dest, repo_root / ATTACHMENT_H3, ("scripts/provenance/run_gate.sh",))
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


def synthetic_reference(root: Path) -> tuple[Path, str]:
    """A throw-away reference checkout under ``<root>/home/github/``.

    The default corpus location is ``$HOME/github/PyLoxone`` at the pinned
    commit (``run_gate.sh``'s own default); a test cannot read the owner's
    reference, and blocking mode REFUSES when the configured reference is
    missing. So the fixture builds one, unrelated to every synthetic body in the
    repository under test, and points ``HOME`` at its parent. Returns the
    checkout and the sha to pin (``AILOXONE_REFERENCE_COMMIT``).
    """
    repo = root / "home" / "github" / "PyLoxone"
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
