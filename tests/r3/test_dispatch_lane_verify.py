"""``dispatch.sh`` refuses a built lane that disagrees with the plan (WP-H.4, deliverable 1).

A-8 was a dispatch that silently skipped its removal; WP-H.2 turned the removal
into a BUILD, so the same class of failure now reads: a build that wrote no stub
for the lane's own row, a lane whose tree drifted from its ``LANE.json``, or files
the plan never allowed. ``dispatch.sh`` re-derives the plan (runbook row + audit +
base tree) after the build and REFUSES on any difference, removing the half-trusted
tree — the verifier trusts nothing the builder said about itself.

The verifier rides owner patch 24 (``scripts/r3/`` is protected: the tests run the
shipped artefact — patch 20 materialised, patch 24 ``git apply``-d on top), and one
test drives the whole thing under macOS ``/bin/bash`` 3.2 twenty times: A-8's
intermittency lived in nested ``< <(printf …)`` stream shapes, and the verifier is
deliberately written without any (one python pass, plain argv).

Mutants: the refusals are provoked by mutating the *builder* copy (a stub missing,
all stubs missing, a smuggled file, a manifest that lost an entry) — the honest
shape of "the build disagrees with what dispatch can see" — plus post-build tree
drift and a missing audit. Every refusal test asserts the lane tree is gone.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from r3_support import (
    ATTACHMENT_24,
    git,
    git_commit,
    lane_env,
    make_shared_repo,
    materialize_patch20,
    write_audit,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PATCH24 = REPO_ROOT / ATTACHMENT_24

WIDE_COUNT = 30


# ---------------------------------------------------------------------------
# materialisation: patch 20, then patch 24 on top (the shipped apply order)
# ---------------------------------------------------------------------------


def _apply_patch24(scripts: Path) -> None:
    done = subprocess.run(
        ["git", "apply", "--include=scripts/r3/dispatch.sh", str(PATCH24)],  # noqa: S607
        cwd=scripts.parent.parent,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, f"patch 24 does not apply onto the patch-20 dispatch: {done.stderr}"


@pytest.fixture(scope="module")
def patched(tmp_path_factory: pytest.TempPathFactory) -> Path:
    dest = tmp_path_factory.mktemp("patch24")
    scripts = materialize_patch20(REPO_ROOT, dest)
    _apply_patch24(scripts)
    return scripts


def _mutate(  # noqa: PLR0913 - the injected defect is addressed by exactly these paths
    scripts: Path,
    tmp: Path,
    name: str,
    old: str,
    new: str,
    *,
    after: bool = False,
    count: int = 1,
) -> Path:
    """A copy of the patched scripts with one mutation of the *builder*.

    ``new`` is inserted as its own statement on the line before (or, with
    ``after=True``, the line after) the line holding the anchor — never spliced
    into a pipeline or an ``|| { …; }`` list, which is how a mutation would
    otherwise stop being a build and become a syntax error.
    """
    mutant_dir = tmp / f"mutant-{name}"
    (mutant_dir / "scripts").mkdir(parents=True)
    mutant_scripts = mutant_dir / "scripts" / "r3"
    shutil.copytree(scripts, mutant_scripts)
    shutil.copytree(scripts.parent / "provenance", mutant_dir / "scripts" / "provenance")
    builder = mutant_scripts / "build-lane-repo.sh"
    text = builder.read_text(encoding="utf-8")
    assert text.count(old) == count, f"mutant anchor x{text.count(old)} in build-lane-repo.sh: {old[:60]!r}"
    at = text.index(old)
    line_start = text.rindex("\n", 0, at) + 1
    if after:
        line_start = text.index("\n", at + len(old)) + 1
    text = text[:line_start] + new + text[line_start:]
    builder.write_text(text, encoding="utf-8")
    return mutant_scripts


# ---------------------------------------------------------------------------
# the synthetic lane: a plain one and a 30-module wide one
# ---------------------------------------------------------------------------


def add_wide_lane(shared: Path, count: int = WIDE_COUNT) -> None:
    """A second lane row owning *count* derived modules, with the audit entries
    and interface snapshots the builder needs, committed like a real runbook edit."""
    names = [f"m{index:02d}" for index in range(count)]
    paths = [f"src/pkg/wide/{name}.py" for name in names]
    runbook = shared / "docs/rework/queue/RUN-R.3.md"
    row = f"| 2 | `wide` | {', '.join(f'`{path}`' for path in paths)} | `tests/test_wide.py` | `wide.md` |\n"
    runbook.write_text(runbook.read_text(encoding="utf-8") + row, encoding="utf-8")
    (shared / "docs/spec/wide.md").write_text("# wide spec\n", encoding="utf-8")
    (shared / "tests/test_wide.py").write_text("def test_wide() -> None:\n    assert True\n", encoding="utf-8")
    for name in names:
        (shared / "src/pkg/wide").mkdir(parents=True, exist_ok=True)
        (shared / f"src/pkg/wide/{name}.py").write_text(
            f'"""Wide synthetic module {name}: derived body."""\n\n\ndef value() -> int:\n    return {name[1:]}\n',
            encoding="utf-8",
        )
        snapshot = shared / f"docs/provenance/interface/pkg/wide/{name}.pyi"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_text("def value() -> int: ...\n", encoding="utf-8")
    audit = shared / "docs/provenance/AUDIT.md"
    table = audit.read_text(encoding="utf-8").rstrip("\n")
    table += "\n" + "\n".join(f"| `{path}` | Ported | wide |" for path in paths)
    table += "\n| `tests/test_wide.py` | Exposed | wide |\n"
    audit.write_text(table, encoding="utf-8")
    git(shared, "add", "-A")
    git_commit(shared, "-q", "-m", "add the wide lane row")


def _wide_audit(audit: Path) -> None:
    """Append the wide rows to the reviewed audit dispatch is handed."""
    table = audit.read_text(encoding="utf-8").rstrip("\n")
    table += "\n" + "\n".join(f"| `src/pkg/wide/m{index:02d}.py` | Ported | wide |" for index in range(WIDE_COUNT))
    table += "\n| `tests/test_wide.py` | Exposed | wide |\n"
    audit.write_text(table, encoding="utf-8")


@pytest.fixture
def fx(tmp_path: Path) -> dict[str, Path]:
    shared = make_shared_repo(tmp_path)
    lanes = tmp_path / "lanes"
    lanes.mkdir()
    audit = tmp_path / "reviewed-audit.md"
    write_audit(audit)
    return {"shared": shared, "lanes": lanes, "audit": audit, "tmp": tmp_path}


def dispatch(
    scripts: Path,
    fx_map: dict[str, Path],
    *args: str,
    env_extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = lane_env(fx_map["shared"], fx_map["lanes"], fx_map["audit"])
    env.update(env_extra or {})
    return subprocess.run(
        ["bash", str(scripts / "dispatch.sh"), *args],  # noqa: S607
        cwd=fx_map["shared"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def _reset_lane(fx_map: dict[str, Path], lane: str) -> None:
    """Undo one dispatch completely (tree, branch, orchestrator state)."""
    subprocess.run(["rm", "-rf", str(fx_map["lanes"] / lane)], check=True)  # noqa: S607
    subprocess.run(
        ["git", "branch", "-D", f"wp/R.3-{lane}"],  # noqa: S607
        cwd=fx_map["shared"],
        capture_output=True,
        text=True,
        check=False,
    )
    (fx_map["shared"] / ".r3-lane-state" / lane).unlink(missing_ok=True)


def _tracked(lane: Path) -> list[str]:
    return git(lane, "ls-files").split()


# ---------------------------------------------------------------------------
# the happy paths: the verifier passes a real build, at 30 files too
# ---------------------------------------------------------------------------


def test_dispatch_verifies_and_builds_the_row_stubs(patched: Path, fx: dict[str, Path]) -> None:
    proc = dispatch(patched, fx, "alpha")
    assert proc.returncode == 0, proc.stderr
    assert "verify the built lane against the row" in proc.stdout
    lane = fx["lanes"] / "alpha"
    tracked = _tracked(lane)
    assert "src/pkg/a/one.py" in tracked
    assert "src/pkg/a/__init__.py" in tracked
    assert not (lane / "tests/test_one.py").exists()
    assert (lane / "LANE.json").is_file()


def test_dry_run_needs_no_verification(patched: Path, fx: dict[str, Path]) -> None:
    """--dry-run builds nothing, so there is nothing to verify and nothing to refuse."""
    proc = dispatch(patched, fx, "--dry-run", "alpha")
    assert proc.returncode == 0, proc.stderr
    assert not (fx["lanes"] / "alpha").exists()
    assert "REFUSED" not in proc.stderr


def test_dispatch_verifies_a_thirty_module_plan(patched: Path, fx: dict[str, Path]) -> None:
    """The 30-file synthetic plan: every row module present as the generated stub."""
    add_wide_lane(fx["shared"])
    _wide_audit(fx["audit"])
    proc = dispatch(patched, fx, "wide")
    assert proc.returncode == 0, proc.stderr
    tracked = _tracked(fx["lanes"] / "wide")
    stubs = [name for name in tracked if name.startswith("src/pkg/wide/")]
    assert len(stubs) == WIDE_COUNT, stubs


# ---------------------------------------------------------------------------
# the refusals (each mutant provokes exactly one named disagreement)
# ---------------------------------------------------------------------------

# Mutants land on unique bash lines near the END of the builder's flow — never on a
# line that also appears in a dry-run step list or inside a python heredoc, or the
# mutation would edit the wrong program.
_STUB_SLOT = 'say ".r3-forbidden sha256 $forbidden_sha"'  # the last say: after every check
_BEFORE_COMMIT = "# --- 5. one commit"
_BEFORE_MANIFEST = 'say "writing LANE.json'


def test_refuses_when_the_row_stub_is_missing(patched: Path, fx: dict[str, Path]) -> None:
    scripts = _mutate(patched, fx["tmp"], "no-stub", _STUB_SLOT, 'rm -f "$LANE_DIR/src/pkg/a/one.py"\n', after=True)
    proc = dispatch(scripts, fx, "alpha")
    assert proc.returncode == 2
    assert "the row's module has NO stub" in proc.stderr
    assert not (fx["lanes"] / "alpha").exists(), "dispatch must remove the half-trusted tree"


def test_refuses_a_stub_replaced_by_a_body(patched: Path, fx: dict[str, Path]) -> None:
    """A derived path holding something that is NOT the generated stub is refused —
    the A-1 shape (a body smuggled into the stub slot) cannot start a lane."""
    body = 'printf "imported body: framing\\n" > "$LANE_DIR/src/pkg/a/one.py"\n'
    scripts = _mutate(patched, fx["tmp"], "body-stub", _STUB_SLOT, body, after=True)
    proc = dispatch(scripts, fx, "alpha")
    assert proc.returncode == 2
    assert "not the generated interface stub" in proc.stderr
    assert not (fx["lanes"] / "alpha").exists()


def test_refuses_a_file_outside_the_allow_list(patched: Path, fx: dict[str, Path]) -> None:
    """A file neither the audit's Clean set nor the allow-list explains is a smuggled
    artifact: refused, even though it rides the manifest and the commit cleanly."""
    smuggle = 'printf "smuggled\\n" > "$LANE_DIR/secret.env"\n'
    scripts = _mutate(patched, fx["tmp"], "smuggle", _BEFORE_MANIFEST, smuggle)
    proc = dispatch(scripts, fx, "alpha")
    assert proc.returncode == 2
    assert "secret.env: outside the allow-list" in proc.stderr
    assert not (fx["lanes"] / "alpha").exists()


def test_refuses_a_manifest_that_lost_a_tracked_file(patched: Path, fx: dict[str, Path]) -> None:
    """The manifest-vs-tree rule: any file the tracked tree holds that LANE.json does
    not describe (mutated here, drifted after a build in reality) refuses the lane —
    the guard's manifest trust (patch 21) and dispatch's refusal read the same file."""
    drop = (
        "LANE_DIR=\"$LANE_DIR\" python3 - <<'PYMD'\n"
        "import json, pathlib\n"
        "p = pathlib.Path(__import__('os').environ['LANE_DIR']) / 'LANE.json'\n"
        "d = json.loads(p.read_text())\n"
        "d['files'].pop('src/pkg/a/one.py')\n"
        "p.write_text(json.dumps(d, indent=1, sort_keys=True) + '\\n')\n"
        "PYMD\n"
    )
    scripts = _mutate(patched, fx["tmp"], "manifest-drop", _BEFORE_COMMIT, drop)
    proc = dispatch(scripts, fx, "alpha")
    assert proc.returncode == 2
    assert "the LANE.json manifest does not list it" in proc.stderr
    assert not (fx["lanes"] / "alpha").exists()


def test_refuses_a_tracked_file_that_disappeared_from_the_commit(patched: Path, fx: dict[str, Path]) -> None:
    """The manifest names a file the base commit never took: a commit that silently
    dropped a build product is as untrustworthy as drift."""
    drop = 'git -C "$LANE_DIR" rm -q --cached src/pkg/a/one.py\n'
    scripts = _mutate(patched, fx["tmp"], "untrack", 'lane_commit="$(cd "$LANE_DIR" && git rev-parse HEAD)"', drop)
    proc = dispatch(scripts, fx, "alpha")
    assert proc.returncode == 2
    assert "not tracked by the lane's base commit" in proc.stderr
    assert not (fx["lanes"] / "alpha").exists()


def test_refuses_a_manifest_file_that_vanished_entirely(patched: Path, fx: dict[str, Path]) -> None:
    """REVIEW-H.4 finding 3: the same rule must hold when the file is gone from the
    index *and* the disk. The builder wrote LANE.json from the full tree; a
    ``git rm -f`` after it leaves the manifest promising a file that is neither
    tracked nor on disk — the ``.exists()`` condition made that silence the
    default, and a build that drops a promised Clean file while its manifest
    still names it dispatched a lane on a false premise."""
    vanish = 'git -C "$LANE_DIR" rm -q -f src/pkg/keep.py\n'
    scripts = _mutate(patched, fx["tmp"], "vanish", _STUB_SLOT, vanish, after=True)
    proc = dispatch(scripts, fx, "alpha")
    assert proc.returncode == 2
    assert "not tracked by the lane's base commit" in proc.stderr
    assert not (fx["lanes"] / "alpha").exists(), "dispatch must remove the half-trusted tree"


def test_refuses_when_forbidden_and_manifest_drift_apart(patched: Path, fx: dict[str, Path]) -> None:
    """.r3-forbidden is chmod 444 when the builder finishes; the manifest is the
    writable half of the pair, and a manifest that misnames the list earns the same
    refusal as a list rewritten under the manifest (the guard's trust rule, mirrored)."""
    # One python pass, not ``sed -i ""``: that is BSD sed's spelling, and GNU sed reads the
    # "" as an empty script and the substitution as a file name, so on ubuntu LANE.json
    # stayed untouched and the honest lane dispatched (the CI red). The rewrite goes
    # through a temp file and a rename, as ``sed -i`` does, because the builder has made
    # LANE.json read-only (chmod 444) and only its directory is writable. A mutant that
    # cannot drift the manifest exits 97 instead of passing the build on silently.
    drift = (
        "python3 -c 'import json,os,sys;p=sys.argv[1];m=json.load(open(p));"
        'assert m["forbidden_sha256"] != "0" * 64;m["forbidden_sha256"] = "0" * 64;'
        'open(p + ".drift", "w").write(json.dumps(m, indent=1, sort_keys=True) + chr(10));'
        'os.replace(p + ".drift", p)\' "$LANE_DIR/LANE.json" || exit 97\n'
    )
    scripts = _mutate(patched, fx["tmp"], "forbidden-drift", _STUB_SLOT, drift, after=True)
    proc = dispatch(scripts, fx, "alpha")
    assert proc.returncode == 2
    assert "forbidden_sha256 does not match" in proc.stderr
    assert not (fx["lanes"] / "alpha").exists()


def test_refuses_without_an_audit_to_verify_against(patched: Path, fx: dict[str, Path]) -> None:
    """The build succeeded but no audit stands where dispatch looks: refuse, bless never.

    (A missing ``R3_AUDIT_MD`` file never reaches the verifier — the builder refuses
    first — so the mutant deletes the audit after the builder's last own line.)
    """
    vanish = 'rm -f "${R3_AUDIT_MD:-${TMPDIR:-/tmp}/AUDIT-lane-$LANE.md}"\n'
    scripts = _mutate(patched, fx["tmp"], "audit-gone", _STUB_SLOT, vanish, after=True)
    proc = dispatch(scripts, fx, "alpha")
    assert proc.returncode == 2
    assert "cannot verify the built lane" in proc.stderr
    assert not (fx["lanes"] / "alpha").exists()


def test_verifier_script_carries_no_nested_process_substitution(patched: Path) -> None:
    """A-8's shape: the verifier is one python pass over argv — no ``< <(``, and no
    heredoc inside a command substitution (bash 3.2 cannot parse one)."""
    text = (patched / "dispatch.sh").read_text(encoding="utf-8")
    block = text[text.index("1b. verify the built lane") : text.index("# --- 2. .r3-targets")]
    code = " ".join(line for line in block.splitlines() if not line.lstrip().startswith("#"))
    assert "< <(" not in code, "a nested process substitution is back (A-8's stream shape)"
    assert "dispatch-lane-verify-" in block  # the checker goes to a scratch file
    assert block.count("<<'PY'") == 1, "exactly one top-level heredoc: bash 3.2 cannot nest one in $( … )"


def test_the_allow_list_in_both_scripts_stays_identical(patched: Path) -> None:
    """The verifier duplicates the builder's allow-list on purpose; drift fails CLOSED
    (a lane holding a file neither list explains is refused), but identical is the
    contract — this test is the drift alarm."""
    builder = (patched / "build-lane-repo.sh").read_text(encoding="utf-8")
    dispatcher = (patched / "dispatch.sh").read_text(encoding="utf-8")
    builder_entry = re.search('allow_dirs="([^"]*)"', builder)
    assert builder_entry, "the builder allow-list anchor moved"
    assert builder_entry.group(1).strip(), "the builder allow-list is empty"
    lines = dispatcher.splitlines()
    begin = lines.index("allow = (")
    end = next(i for i in range(begin + 1, len(lines)) if lines[i].startswith(").split()"))
    dispatch_entries = set(
        " ".join(line.strip().strip('"').rstrip(chr(92) + "n").strip() for line in lines[begin + 1 : end]).split()
    )
    assert dispatch_entries, "the dispatch allow-list anchor moved"
    builder_entries = set(builder_entry.group(1).split())
    assert builder_entries == dispatch_entries, (
        f"allow-lists drifted apart — builder only: {sorted(builder_entries - dispatch_entries)}, "
        f"dispatch only: {sorted(dispatch_entries - builder_entries)}"
    )


# ---------------------------------------------------------------------------
# twenty runs under /bin/bash 3.2 (A-8's intermittency was a parser/stream shape)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    sys.platform != "darwin",
    reason="A-8's parser is the macOS system bash 3.2; another OS's /bin/bash is a different shell, not the proof",
)
@pytest.mark.slow  # twenty real dispatches under the system bash: the CI test job runs it, the fast subset does not
def test_twenty_alternating_dispatches_are_stable_under_bash_32(patched: Path, fx: dict[str, Path]) -> None:
    version = subprocess.run(["/bin/bash", "--version"], capture_output=True, text=True, check=True).stdout
    match = re.search(r"version (\d+)\.", version)
    assert match, f"the macOS system bash did not answer with a version: {version.splitlines()[0]!r}"
    assert match.group(1) == "3", (
        "the proof targets the macOS system bash 3.2 (A-8's parser); it must not silently "
        f"degrade when macOS ships a newer /bin/bash: {version.splitlines()[0]!r}"
    )
    anchor = 'built: $LANE_DIR"'
    bad_scripts = _mutate(
        patched,
        fx["tmp"],
        "loop-mutant",
        anchor,
        'rm -f "$LANE_DIR/src/pkg/a/one.py"\n',
        after=True,
    )
    results: list[str] = []
    for run in range(20):
        scripts = bad_scripts if run % 2 else patched
        env_extra = {"TMPDIR": str(fx["tmp"] / f"verify-run-{run}")}
        (fx["tmp"] / f"verify-run-{run}").mkdir()
        proc = dispatch(scripts, fx, "alpha", env_extra=env_extra)
        if run % 2:
            assert proc.returncode == 2, f"run {run}: the mutant dispatch did not refuse: {proc.stdout[-400:]}"
            assert "the row's module has NO stub" in proc.stderr, f"run {run}: {proc.stderr[-400:]}"
            assert not (fx["lanes"] / "alpha").exists(), f"run {run}: the refused tree was left behind"
            results.append("refuse")
        else:
            assert proc.returncode == 0, f"run {run}: clean dispatch failed: {proc.stderr[-400:]}"
            assert (fx["lanes"] / "alpha/src/pkg/a/one.py").is_file(), f"run {run}: stub missing"
            results.append("build")
        _reset_lane(fx, "alpha")
    assert results.count("build") == 10
    assert results.count("refuse") == 10
