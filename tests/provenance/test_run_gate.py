"""Tests for the gate entry point (``scripts/provenance/run_gate.sh``).

The one property that matters is that report-only mode — what prek and CI will
run until WP-R R.4 — exits 0 *while there are findings*. If that ever stops
being true, every later package fails AGENTS.md rule 12 for a reason it cannot
fix, so this file asserts it against a corpus built in the test rather than
against whatever the tree happens to contain today. ``--blocking`` is asserted
to be able to fail, or the gate would be decorative.

The G-11 block at the bottom pins the other direction: a blocking run that a
lane could steer with its own flags is not a gate either. Each
``test_g11_*`` row is one evidence line of finding G-11 (the second review,
2026-11-03) and fails on the pre-fix ``run_gate.sh``, passing only once
``--blocking`` is sticky, ``--prerewrite`` is pinned to
``docs/provenance/prerewrite-rev`` or ``R3_PREREWRITE``, skipped references
are counted and named, and an exported ``GIT_DIR`` cannot redirect the gate's
ref lookups.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from git_env import git_identity, isolated_env

if TYPE_CHECKING:
    from collections.abc import Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]
GATE = REPO_ROOT / "scripts" / "provenance" / "run_gate.sh"
GOLDEN = Path(__file__).resolve().parent / "golden"
PIN_FILE = REPO_ROOT / "docs" / "provenance" / "prerewrite-rev"
RUNBOOK = REPO_ROOT / "docs" / "rework" / "queue" / "RUN-R.3.md"
BASH = shutil.which("bash") or "/bin/bash"
GIT = shutil.which("git") or "/usr/bin/git"


def _pin() -> str:
    """Return the pre-rewrite pin as recorded in the working tree."""
    return PIN_FILE.read_text(encoding="utf-8").strip()


def _resolves(rev: str) -> bool:
    """Whether *rev* is a commit object this clone can read."""
    return _git(["rev-parse", "--verify", f"{rev}^{{commit}}"], REPO_ROOT).returncode == 0


def _git(args: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run one git command in *cwd* with hooks off and no enclosing context."""
    return subprocess.run(
        [GIT, "-c", "core.hooksPath=/dev/null", *args],
        cwd=cwd,
        env=isolated_env(**git_identity(cwd)),
        capture_output=True,
        text=True,
        check=False,
    )


def _git_ok(args: Sequence[str], cwd: Path) -> str:
    result = _git(args, cwd)
    assert result.returncode == 0, f"git {' '.join(args)}: {result.stdout}{result.stderr}"
    return result.stdout


def _run(args: Sequence[str], env: dict[str, str], repo: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    """Run the gate inside a repository, as prek and CI do, with test overrides.

    The gate resolves reference repositories with ``git -C``, and the hook that
    runs this suite exports ``GIT_DIR``; started from the ambient environment it
    would read refs from the caller's repository instead of the one it is
    scanning, so the gate starts from a scrubbed environment (WP-F.8 review
    round 1, WP-F.5). Pass *repo* to run it inside a scratch clone instead of
    the checkout under test; a repository that carries no ``scripts/`` of its
    own runs this checkout's gate there, so it is the code under test either way.
    """
    gate = repo / "scripts" / "provenance" / "run_gate.sh"
    return subprocess.run(
        [BASH, str(gate if gate.is_file() else GATE), *args],
        cwd=repo,
        env=isolated_env(**env),
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="module")
def reference_repository(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A repository of one file, so the corpus is small and the run is fast.

    The file lives both at the root (for the explicit ``:reference_impl.py``
    specs) and under ``custom_components/loxone/`` like the real reference
    project, which the default ``--ref`` layout points at.
    """
    repo = tmp_path_factory.mktemp("gate-repo")
    shutil.copy(GOLDEN / "reference_impl.py", repo / "reference_impl.py")
    nested = repo / "custom_components" / "loxone"
    nested.mkdir(parents=True)
    shutil.copy(GOLDEN / "reference_impl.py", nested / "reference_impl.py")
    env = isolated_env(**git_identity(repo))
    # Each command below carries `-c core.hooksPath=/dev/null`: a hook installed
    # in *this* repository must not fire inside the temp repo, and real commits
    # here always run the owner's hook (WP-F.8 review round 1).
    for command in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "reference"]):
        subprocess.run([GIT, "-c", "core.hooksPath=/dev/null", *command], cwd=repo, env=env, check=True)
    return repo


@pytest.fixture
def dirty_tree(tmp_path: Path) -> Path:
    """A tree holding a renamed copy: something for the gate to find."""
    target = tmp_path / "src"
    target.mkdir(parents=True, exist_ok=True)
    (target / "copied.py").write_text((GOLDEN / "renamed_copy.py").read_text(encoding="utf-8"), encoding="utf-8")
    return tmp_path


#: Independent lane work for clean targets. Deliberately *not* the golden
#: ``independent_impl.py``: that file lives under ``tests/`` and is therefore
#: part of the pinned pre-rewrite corpus — a byte copy of it would (correctly)
#: flag in the prerewrite scan of every blocking run.
_OWN_SOURCE = '''"""Bucketing written for the gate tests; derived from nothing."""


def classify(total: int, scale: int) -> str:
    """Return the bucket label for a scaled total."""
    steps = [(7, "high"), (13, "mid"), (29, "low")]
    labels = []
    for edge, label in steps:
        if total // scale > edge:
            labels.append(label)
    if not labels:
        return "none"
    return "-".join(labels)


def buckets(values: list[int], scale: int) -> dict[str, int]:
    """Count the buckets across many values."""
    seen: dict[str, int] = {}
    for value in values:
        key = classify(value, scale)
        seen[key] = seen.get(key, 0) + 1
    return seen
'''


@pytest.fixture
def clean_tree(tmp_path: Path) -> Path:
    """A tree holding only independent work: nothing for the gate to find."""
    target = tmp_path / "src"
    target.mkdir(parents=True, exist_ok=True)
    (target / "own.py").write_text(_OWN_SOURCE, encoding="utf-8")
    return tmp_path


@pytest.fixture(scope="module")
def real_cache(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One fingerprint-set cache shared by the module's blocking runs.

    Blocking mode requires ``--prerewrite``, and the pin resolves in this
    repository, so those runs judge their temp targets against the real
    pre-R.3 tree. The fingerprint sets are identical across tests; one shared
    cache directory keeps the corpus build to a single warm-up.
    """
    return tmp_path_factory.mktemp("gate-cache-real")


@pytest.fixture(scope="module")
def pin() -> str:
    """The committed pre-rewrite pin, or a skip when this clone cannot see it.

    A shallow clone (``git clone --depth 1``, which is what a CI PR checkout
    is) does not contain the pinned commit, and every test that judges against
    the pin would fail on the probe alone. They skip with a named reason
    instead (review P6); the owner's follow-up gives CI the full history
    before R.4 turns the gate blocking.
    """
    pinned = _pin()
    if not _resolves(pinned):
        pytest.skip(f"pin {pinned} not present in this clone")
    return pinned


@pytest.fixture(scope="module")
def base_tree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A lane repository whose commit is the synthetic pre-rewrite baseline.

    It holds this checkout's scripts and ``docs/`` and its committed
    ``tests/``, one file of which the prerewrite row copies into ``src/``. The
    gate resolves ``--prerewrite`` inside the repository it judges, so the row
    reads no history — the pin's object included — that a depth-one PR
    checkout lacks (L.9b review 1).
    """
    repo = tmp_path_factory.mktemp("gate-prerewrite") / "repo"
    repo.mkdir()
    shutil.copytree(REPO_ROOT / "scripts" / "provenance", repo / "scripts" / "provenance")
    shutil.copytree(REPO_ROOT / "docs" / "provenance", repo / "docs" / "provenance")
    tests = repo / "tests" / "provenance" / "golden"
    tests.mkdir(parents=True)
    shutil.copy(GOLDEN / "independent_impl.py", tests / "independent_impl.py")
    (repo / "src").mkdir()
    (repo / "src" / "own.py").write_text(_OWN_SOURCE, encoding="utf-8")
    for command in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "pre-rewrite baseline"]):
        result = _git(command, repo)
        assert result.returncode == 0, result.stdout + result.stderr
    return repo


@pytest.fixture
def branch_clone(tmp_path: Path, pin: str) -> Path:
    """A cheap clone of this repository at HEAD, with the scripts under test.

    Tests commit into it — a rename, new work — so each gets a fresh clone;
    ``--shared`` keeps it to links and an alternate object store. The working
    copies of ``scripts/provenance/`` replace HEAD's, so the clone runs the
    code under review, not what was committed before it. The *pin* fixture
    guards the skip: a shallow clone has no pin to judge with.
    """
    del pin  # only the fixture's skip matters here
    dest = tmp_path / "clone"
    head = _git_ok(["rev-parse", "HEAD"], REPO_ROOT).strip()
    clone = _git(["clone", "-q", "--shared", "--no-hardlinks", str(REPO_ROOT), str(dest)], tmp_path)
    assert clone.returncode == 0, clone.stdout + clone.stderr
    _git_ok(["checkout", "-q", "--detach", head], dest)
    scripts = dest / "scripts" / "provenance"
    shutil.rmtree(scripts)
    shutil.copytree(REPO_ROOT / "scripts" / "provenance", scripts, ignore=shutil.ignore_patterns("__pycache__"))
    return dest


def _env(repo: Path, tree: Path, cache: Path) -> dict[str, str]:
    """Corpus, target tree and cache: everything the gate needs, all inside tmp_path.

    The gate changes into the repository before scanning, so the target tree is
    named by absolute path; ``AILOXONE_REFERENCE_REPOSITORY`` points at something
    absent so a developer's own checkout of the reference project cannot leak
    into these numbers.
    """
    return {
        "PROVENANCE_REFS": f"golden={repo}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": str(tree / "src"),
        "PROVENANCE_CACHE_DIR": str(cache),
        "AILOXONE_REFERENCE_REPOSITORY": str(tree / "definitely-absent"),
    }


def test_report_only_exits_zero_while_findings_are_printed(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path
) -> None:
    result = _run([], _env(reference_repository, dirty_tree, tmp_path / "cache"))
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "mode: report" in combined
    assert "report-only, so this run succeeds" in combined, "the output must say why it did not fail"
    assert "copied.py" in combined
    assert "citations:" in combined


def test_blocking_mode_can_fail(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {"PROVENANCE_CACHE_DIR": str(real_cache)}
    result = _run(["--blocking", "--prerewrite", pin], env)
    assert result.returncode == 1, "a blocking gate that cannot fail is not a gate"
    assert "blocking mode, exit 1" in result.stdout


def test_environment_switch_selects_blocking(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {
        "PROVENANCE_GATE": "blocking",
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    assert _run(["--prerewrite", pin], env).returncode == 1
    assert _run(["--report-only"], env).returncode == 0, "the argument still wins over the environment"
    downgraded = _run(["--report-only", "--blocking", "--prerewrite", pin], env)
    assert downgraded.returncode == 1, "and loses to a --blocking that follows it"


def test_a_missing_reference_is_a_note_in_report_mode(tmp_path: Path, dirty_tree: Path) -> None:
    env = {
        "PROVENANCE_REFS": f"absent={tmp_path / 'nope'}@HEAD:",
        "PROVENANCE_TARGETS": str(dirty_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
    }
    result = _run([], env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "skipping reference" in result.stdout
    assert "scan similarity: skipped, flagged -" in result.stdout
    assert "citations:" in result.stdout, "the citation lint still runs on its own"


def test_a_missing_reference_fails_the_blocking_gate(tmp_path: Path, dirty_tree: Path, pin: str) -> None:
    """Finding L-7: a gate that silently scans nothing is not a gate."""
    env = {
        "PROVENANCE_REFS": f"absent={tmp_path / 'nope'}@HEAD:",
        "PROVENANCE_TARGETS": str(dirty_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
    }
    result = _run(["--blocking", "--prerewrite", pin], env)
    assert result.returncode == 1, "a blocking run must not pass when its corpus is absent"
    assert "absent=" in result.stdout, "the failure must name the reference it could not read"
    assert "PROVENANCE_ALLOW_MISSING_REFS" in result.stdout


def test_the_operator_may_allow_missing_refs(
    reference_repository: Path, clean_tree: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    env = {
        "PROVENANCE_REFS": f"absent={tmp_path / 'nope'}@HEAD:",
        "PROVENANCE_TARGETS": str(clean_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(real_cache),
        "PROVENANCE_ALLOW_MISSING_REFS": "1",
    }
    result = _run(["--blocking", "--prerewrite", pin], env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "scan similarity: skipped, flagged -" in result.stdout
    # G-11: honouring the opt-out must be impossible to miss in the output.
    assert "PROVENANCE_ALLOW_MISSING_REFS=1 is set in the environment" in result.stdout
    assert "skipped, not judged: absent=" in result.stdout
    assert "skipped ref absent=" in result.stdout


def test_default_references_include_the_current_main_ref(reference_repository: Path, tmp_path: Path) -> None:
    """Finding L-6: the defaults are the pinned commit, the current main ref when
    it resolves, and legacy/ while it exists — not just the pinned commit."""
    clean = tmp_path / "clean"
    (clean / "src").mkdir(parents=True)
    (clean / "src" / "own.py").write_text(
        (GOLDEN / "independent_impl.py").read_text(encoding="utf-8"), encoding="utf-8"
    )
    env = {
        "PROVENANCE_REFS": "",
        "PROVENANCE_TARGETS": str(clean / "src"),
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
        "AILOXONE_REFERENCE_REPOSITORY": str(reference_repository),
        "AILOXONE_REFERENCE_COMMIT": "HEAD",
        "AILOXONE_REFERENCE_CURRENT": "HEAD",
    }
    result = _run([], env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "reference-current@" in result.stdout, "the current main ref must join the default corpus"
    assert "history@" in result.stdout, "legacy/ joins the default corpus while it exists"


def test_an_unusable_reference_is_an_error_not_a_pass(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Finding L-7 again: a corpus that yields nothing must never look like success."""
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {
        "PROVENANCE_REFS": f"empty={reference_repository}@HEAD:empty_dir",
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    result = _run(["--blocking", "--prerewrite", pin], env)
    assert result.returncode == 1
    assert "error (exit 2" in result.stdout


def test_targets_file_scans_only_the_listed_files(
    reference_repository: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Finding L-5: a lane is judged on its own files, not on another lane's."""
    tree = tmp_path / "lane"
    (tree / "src").mkdir(parents=True)
    (tree / "src" / "own.py").write_text(_OWN_SOURCE, encoding="utf-8")
    (tree / "src" / "other_lane.py").write_text(
        (GOLDEN / "renamed_copy.py").read_text(encoding="utf-8"), encoding="utf-8"
    )
    targets = tmp_path / "targets"
    targets.write_text(f"{tree / 'src' / 'own.py'}\n", encoding="utf-8")
    env = _env(reference_repository, tree, tmp_path / "cache") | {
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    blocking = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env)
    assert blocking.returncode == 0, blocking.stdout + blocking.stderr
    assert "FLAG" not in blocking.stdout, "the flagged file outside the list must not be scanned"
    assert "scan similarity: ran, flagged 0" in blocking.stdout


def test_a_prose_target_does_not_stop_similarity_judging_the_python(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """A lane list may hold prose; the similarity passes read Python only.

    ``similarity.py`` keeps an explicitly named file whatever its extension
    and exits 2 on one it cannot tokenise, so feeding it ``NOTES.md`` used to
    end the run with ``ran, error (exit 2 …)`` and no verdict on the lane's
    actual Python. The gate filters the list for the similarity passes; the
    citation scan still receives the prose.
    """
    notes = tmp_path / "NOTES.md"
    notes.write_text("# Lane notes\n\nNothing in here is code.\n", encoding="utf-8")
    targets = tmp_path / "targets"
    targets.write_text(f"{notes}\n{dirty_tree / 'src' / 'copied.py'}\n", encoding="utf-8")
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "error (exit 2" not in result.stdout, "the prose target must not break the similarity scan"
    assert "scan similarity: ran, flagged 1" in result.stdout, "the Python target must still be judged"


def test_a_targets_file_of_only_prose_skips_similarity_with_a_note(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Nothing Python left to scan is a stated skip, not an error and not a pass-by-silence."""
    notes = tmp_path / "NOTES.md"
    notes.write_text("# Lane notes\n", encoding="utf-8")
    targets = tmp_path / "targets"
    targets.write_text(f"{notes}\n", encoding="utf-8")
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env)
    assert "similarity scan skipped: the target list holds no Python" in result.stdout
    assert "scan similarity: skipped, flagged -" in result.stdout


def test_prerewrite_flags_a_test_file_copied_from_the_pre_rewrite_tree(base_tree: Path, real_cache: Path) -> None:
    """Finding L-5: rebuilt tests are compared with the deleted tests, too.

    The target is a byte copy of a ``tests/`` file committed at the baseline,
    so the ``prerewrite-tests`` corpus must flag it even though the
    reference-fork corpus sees nothing wrong with it. The baseline is the
    synthetic repository ``base_tree`` commits, holding this checkout's own
    committed ``tests/``: the same claim as the pin, at no history the clone
    does not have. The cache is the one the blocking rows share, and the
    similarity corpus is absent, which report mode notes rather than fails on.
    """
    copied = base_tree / "src" / "copied_test.py"
    shutil.copy(base_tree / "tests" / "provenance" / "golden" / "independent_impl.py", copied)
    targets = base_tree / "targets.txt"
    targets.write_text(f"{copied}\n", encoding="utf-8")
    env = {
        "PROVENANCE_REFS": "golden=/nonexistent-at-all@HEAD:",
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    baseline = _git_ok(["rev-parse", "HEAD"], base_tree).strip()
    result = _run(["--targets-file", str(targets), "--prerewrite", baseline], env, repo=base_tree)
    assert result.returncode == 0, "report mode stays report mode"
    assert "scan similarity: skipped, flagged -" in result.stdout
    assert "scan prerewrite: ran, flagged 1" in result.stdout, "the copied test must trip the prerewrite scan"
    assert "flagged: src/copied_test.py" in result.stdout


def test_prerewrite_with_an_unreadable_rev_fails_the_blocking_run(reference_repository: Path, tmp_path: Path) -> None:
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
    }
    targets = tmp_path / "targets"
    targets.write_text("tests/provenance/test_run_gate.py\n", encoding="utf-8")
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", "deadbeefdeadbeef"], env)
    # G-11: an unpinned rev is refused before any scan runs — a usage error,
    # not a scan result. It cannot even be compared with the pin, let alone
    # judged as "ran".
    assert result.returncode == 2
    assert "--prerewrite deadbeefdeadbeef" in result.stdout + result.stderr
    assert "neither the committed pin" in result.stdout + result.stderr


def test_the_summary_states_every_scan(tmp_path: Path, reference_repository: Path, dirty_tree: Path) -> None:
    env = _env(reference_repository, dirty_tree, tmp_path / "cache")
    result = _run(["--prerewrite", "no-such-rev"], env)
    combined = result.stdout + result.stderr
    assert "scan similarity: ran, flagged 1" in combined
    assert "scan prerewrite: skipped, flagged -" in combined
    assert "scan citations: ran, flagged 0" in combined


def test_a_dispatch_rev_that_does_not_resolve_is_a_usage_error(reference_repository: Path, tmp_path: Path) -> None:
    """A rev can only claim the dispatch exemption by *being* the dispatch rev.

    ``R3_PREREWRITE=deadbeefdeadbeef`` names an unverifiable rev: blocking
    mode cannot confirm what it points at, so it refuses the run as a usage
    error rather than trusting the name (G-11: no rev the gate cannot pin).
    """
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
        "R3_PREREWRITE": "deadbeefdeadbeef",
    }
    targets = tmp_path / "targets"
    targets.write_text(f"{tmp_path / 'lane.py'}\n", encoding="utf-8")
    (tmp_path / "lane.py").write_text((GOLDEN / "independent_impl.py").read_text(encoding="utf-8"), encoding="utf-8")
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", "deadbeefdeadbeef"], env)
    assert result.returncode == 2
    assert "neither the committed pin" in result.stdout + result.stderr


def test_clean_tree_passes_in_blocking_mode(
    reference_repository: Path, clean_tree: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    env = _env(reference_repository, clean_tree, tmp_path / "cache") | {"PROVENANCE_CACHE_DIR": str(real_cache)}
    result = _run(["--blocking", "--prerewrite", pin], env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "blocking mode, exit 0" in result.stdout


def test_unknown_argument_is_a_usage_error(tmp_path: Path, dirty_tree: Path) -> None:
    result = _run(["--please-nope"], _env(tmp_path, dirty_tree, tmp_path / "cache"))
    assert result.returncode == 2
    assert "unknown argument" in result.stderr


def test_help_explains_the_two_modes(tmp_path: Path, dirty_tree: Path) -> None:
    result = _run(["--help"], _env(tmp_path, dirty_tree, tmp_path / "cache"))
    assert result.returncode == 0
    assert "report-only" in result.stdout
    assert "--blocking" in result.stdout


def test_the_gate_script_is_executable() -> None:
    assert GATE.stat().st_mode & 0o111, "prek and CI call it directly"


def test_the_json_directory_keeps_both_reports(reference_repository: Path, dirty_tree: Path, tmp_path: Path) -> None:
    """CI uploads the two reports, so a finding is reviewable offline."""
    out = tmp_path / "reports"
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {"PROVENANCE_JSON_DIR": str(out)}
    result = _run([], env)
    assert result.returncode == 0, result.stdout + result.stderr
    similarity = json.loads((out / "similarity.json").read_text(encoding="utf-8"))
    citations = json.loads((out / "citations.json").read_text(encoding="utf-8"))
    assert any(f["violated"] for f in similarity["files"]), "the report must carry the finding"
    assert "hits" in citations
    assert citations["reference_files"], "the citation lint ships its reference file list"


# --- finding G-11: the blocking gate cannot be steered by the lane's own flags ---
#
# One row per G-11 evidence line (second review, 2026-11-03). On the pre-fix
# script every row except the control exits 0; each is pasted before/after in
# docs/rework/reports/WP-G.4.md. The corpus is the synthetic fixture repo and
# the targets are temp trees, so no reference source is read.


def test_g11_control_the_flagged_lane_fails_with_the_pin(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """The evidence line this whole finding hangs off: the correct run flags."""
    targets = tmp_path / "targets"
    targets.write_text(f"{dirty_tree / 'src' / 'copied.py'}\n", encoding="utf-8")
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "scan similarity: ran, flagged 1" in result.stdout
    assert "blocking mode, exit 1" in result.stdout


def test_g11_blocking_without_prerewrite_is_refused(reference_repository: Path, clean_tree: Path) -> None:
    """Pre-fix: exit 0 with no prerewrite line in the output at all."""
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": str(clean_tree / "src"),
        "PROVENANCE_CACHE_DIR": "/unused",
    }
    result = _run(["--blocking"], env)
    assert result.returncode == 2, "a scan that never compared against the pre-R.3 tree never ran"
    assert "requires --prerewrite" in result.stderr
    # P3: the documented reviewer command (REVIEW-template.md, no --prerewrite)
    # must self-heal from the error alone, so the refusal prints the command
    # that works, pin and all.
    assert "the working command is: scripts/provenance/run_gate.sh --blocking" in result.stderr
    assert '--targets-file <targets> --prerewrite "$(cat docs/provenance/prerewrite-rev)"' in result.stderr


def test_g11_prerewrite_head_is_refused(reference_repository: Path, clean_tree: Path) -> None:
    """Pre-fix: ``--prerewrite HEAD`` compared the lane against itself: exit 0."""
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": str(clean_tree / "src"),
        "PROVENANCE_CACHE_DIR": "/unused",
    }
    result = _run(["--blocking", "--prerewrite", "HEAD"], env)
    assert result.returncode == 2
    assert "neither the committed pin" in result.stderr


def test_g11_report_only_after_blocking_is_refused(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, pin: str
) -> None:
    """Pre-fix: the later ``--report-only`` won and the flagged run exited 0."""
    targets = tmp_path / "targets"
    targets.write_text(f"{dirty_tree / 'src' / 'copied.py'}\n", encoding="utf-8")
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": "/unused",
    }
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin, "--report-only"], env)
    assert result.returncode == 2
    assert "sticky" in result.stderr


def test_g11_a_partial_corpus_never_reads_as_a_full_pass(
    reference_repository: Path, clean_tree: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Pre-fix: both refs skipped under the opt-out, yet the line said ``ran, flagged 0``."""
    env = {
        "PROVENANCE_REFS": (f"golden={reference_repository}@HEAD:reference_impl.py absent={tmp_path / 'gone'}@HEAD:"),
        "PROVENANCE_TARGETS": str(clean_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(real_cache),
        "PROVENANCE_ALLOW_MISSING_REFS": "1",
    }
    result = _run(["--blocking", "--prerewrite", pin], env)
    assert result.returncode == 0, "the operator's opt-out still applies"
    combined = result.stdout + result.stderr
    assert "scan similarity: ran (1 of 2 refs), flagged 0" in combined
    assert "scan similarity: ran, flagged 0" not in combined, "the pre-fix lie must not come back"
    assert "skipped, not judged: absent=" in combined
    assert "PROVENANCE_ALLOW_MISSING_REFS=1 is set in the environment" in combined


def test_g11_an_unresolvable_default_current_ref_fails_blocking(
    reference_repository: Path, clean_tree: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Pre-fix: the ref was noted and skipped, and blocking continued on half the corpus."""
    env = {
        "PROVENANCE_REFS": "",
        "PROVENANCE_TARGETS": str(clean_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(real_cache),
        "AILOXONE_REFERENCE_REPOSITORY": str(reference_repository),
        "AILOXONE_REFERENCE_COMMIT": "HEAD",
        "AILOXONE_REFERENCE_CURRENT": "refs/heads/no-such-branch",
    }
    result = _run(["--blocking", "--prerewrite", pin], env)
    assert result.returncode == 1
    assert "reference-current" in result.stdout, "the failure must name the configured ref it cannot read"


def test_g11_an_unresolvable_default_current_ref_stays_a_note_in_report_mode(
    reference_repository: Path, clean_tree: Path, tmp_path: Path
) -> None:
    env = {
        "PROVENANCE_REFS": "",
        "PROVENANCE_TARGETS": str(clean_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
        "AILOXONE_REFERENCE_REPOSITORY": str(reference_repository),
        "AILOXONE_REFERENCE_COMMIT": "HEAD",
        "AILOXONE_REFERENCE_CURRENT": "refs/heads/no-such-branch",
    }
    result = _run([], env)
    assert result.returncode == 0, "report mode reports, it does not block"
    assert "does not resolve locally: skipping it" in result.stdout
    # P5: the noted default-current skip counts toward the configured corpus:
    # pinned and legacy were judged, current was not — two of three, not the
    # pre-fix arithmetic's one of two.
    assert "scan similarity: ran (2 of 3 refs), flagged 0" in result.stdout
    assert "skipped ref reference-current=" in result.stdout


def test_g11_an_exported_git_dir_cannot_redirect_the_gate(
    reference_repository: Path, clean_tree: Path, real_cache: Path, pin: str
) -> None:
    """A hook (or a lane) that exports GIT_DIR cannot move the pin lookup elsewhere.

    The fixture repository has no ``7de6aed``: reading the pin through a leaked
    ``GIT_DIR`` would refuse the run — after the scrub, every ref is read from
    the scanned repository and the run completes.
    """
    env = _env(reference_repository, clean_tree, real_cache) | {"GIT_DIR": str(reference_repository / ".git")}
    result = _run(["--blocking", "--prerewrite", pin], env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "blocking mode, exit 0" in result.stdout


def test_g11_an_interface_only_rebuild_still_exits_zero(
    reference_repository: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """L-1 stays fixed under the hardened flags: keeping the interface is not copying a body.

    The target is the committed interface of ``aioloxone/protocol/ll.py``
    verbatim — byte-identical to the corpus declarations, which is exactly
    what the interface mask exists to pass.
    """
    lane = tmp_path / "lane" / "aioloxone" / "protocol"
    lane.mkdir(parents=True)
    (lane / "ll.py").write_text(
        (REPO_ROOT / "docs" / "provenance" / "interface" / "aioloxone" / "protocol" / "ll.pyi").read_text(
            encoding="utf-8"
        ),
        encoding="utf-8",
    )
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": str(lane / "ll.py"),
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    result = _run(["--blocking", "--prerewrite", pin], env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "blocking mode, exit 0" in result.stdout


def test_the_pinned_pre_rewrite_rev_resolves(pin: str) -> None:
    """``docs/provenance/prerewrite-rev`` names a commit of this repository.

    In a shallow clone the *pin* fixture already skipped with the named
    reason (review P6): the probe below cannot pass there, and a failure
    would read as a broken pin rather than a missing object.
    """
    assert re.fullmatch(r"[0-9a-f]{7,40}", pin), pin
    probe = _git(["rev-parse", "--verify", f"{pin}^{{commit}}"], REPO_ROOT)
    assert probe.returncode == 0, f"{pin} does not resolve: {probe.stderr}"


def test_g11_a_pin_file_rewritten_in_the_worktree_is_not_trusted(
    branch_clone: Path, reference_repository: Path, clean_tree: Path, tmp_path: Path, pin: str
) -> None:
    """Review P1: the judged process owns the working tree, so its copy of the
    pin file must not steer the gate — the copy committed in HEAD governs.

    Pre-fix the reviewer reopened G-11 row B this way: the worktree copy said
    ``HEAD``, ``--prerewrite HEAD`` matched it, and a row that must exit 2
    exited 1.
    """
    (branch_clone / "docs" / "provenance" / "prerewrite-rev").write_text("HEAD\n", encoding="utf-8")
    env = _env(reference_repository, clean_tree, tmp_path / "cache") | {"PROVENANCE_TARGETS": ""}
    result = _run(["--blocking", "--prerewrite", "HEAD"], env, repo=branch_clone)
    assert result.returncode == 2, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "neither the committed pin" in combined
    assert f"docs/provenance/prerewrite-rev at HEAD: {pin}" in combined


def _restore_pinned_body(repo: Path, pin: str, relative: str) -> None:
    """Commit *relative* with the bytes it had at *pin*, so a following move carries the pinned body."""
    body = _git_ok(["show", f"{pin}:{relative}"], repo)
    (repo / relative).write_text(body, encoding="utf-8")
    _git_ok(["commit", "-q", "--allow-empty", "-am", f"restore the pinned {relative}"], repo)


def test_g11_a_committed_rename_of_a_pre_pin_source_is_refused(
    branch_clone: Path, reference_repository: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Review P2: the dodge the path rule exists for stays refused — a pinned
    ``src/`` file moved to a fresh path and committed — under every spelling.

    The pinned body is laid down first: after R.3 rebuilds ``contract.py`` the
    current file is no longer the pin's, and the dodge being tested is moving the
    pinned body, not whatever the tree holds today."""
    _restore_pinned_body(branch_clone, pin, "src/aioloxone/contract.py")
    _git_ok(["mv", "src/aioloxone/contract.py", "src/aioloxone/renamed_contract.py"], branch_clone)
    _git_ok(["commit", "-q", "-m", "rename dodge"], branch_clone)
    env = _env(reference_repository, tmp_path / "lane", real_cache) | {"PROVENANCE_TARGETS": ""}
    targets = tmp_path / "targets"
    for spelling in (
        "src/aioloxone/renamed_contract.py",
        "src/../src/aioloxone/renamed_contract.py",
        "./src/aioloxone/renamed_contract.py",
        str(branch_clone / "src" / "aioloxone" / "renamed_contract.py"),
    ):
        targets.write_text(f"{spelling}\n", encoding="utf-8")
        result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env, repo=branch_clone)
        assert result.returncode == 2, f"{spelling}: {result.stdout}{result.stderr}"
        assert "is a rename or copy of src/aioloxone/contract.py" in result.stderr, spelling


def test_g11_a_rename_whose_origin_is_declared_is_judged_not_refused(
    branch_clone: Path, reference_repository: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Declaring the pre-pin path too turns the refusal into a judgement: the
    copied body then flags in the prerewrite scan (exit 1, not exit 2)."""
    _restore_pinned_body(branch_clone, pin, "src/aioloxone/contract.py")
    _git_ok(["mv", "src/aioloxone/contract.py", "src/aioloxone/renamed_contract.py"], branch_clone)
    _git_ok(["commit", "-q", "-m", "rename dodge"], branch_clone)
    origin_body = _git_ok(["show", f"{pin}:src/aioloxone/contract.py"], branch_clone)
    (branch_clone / "src" / "aioloxone" / "contract.py").write_text(origin_body, encoding="utf-8")
    env = _env(reference_repository, tmp_path / "lane", real_cache) | {"PROVENANCE_TARGETS": ""}
    targets = tmp_path / "targets"
    targets.write_text("src/aioloxone/renamed_contract.py\nsrc/aioloxone/contract.py\n", encoding="utf-8")
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env, repo=branch_clone)
    combined = result.stdout + result.stderr
    assert result.returncode == 1, combined
    assert "rename or copy" not in combined, "the declared origin must clear the path rule"
    assert "scan prerewrite: ran, error" not in combined
    assert "scan prerewrite: ran" in combined, "the copied body must actually be judged"


def test_g11_added_paths_are_judged_not_refused(
    branch_clone: Path, reference_repository: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Review P2: the pre-fix rule refused the documented reviewer command, because
    main carries 126 files the pin does not know. Added paths — docs, a new
    ``src/`` module, a new ``tests/`` module, tracked and committed — are new
    work: judged, never refused."""
    (branch_clone / "src" / "aioloxone" / "_wp_g4_new.py").write_text(_OWN_SOURCE, encoding="utf-8")
    _git_ok(["add", "src/aioloxone/_wp_g4_new.py"], branch_clone)
    _git_ok(["commit", "-q", "-m", "new module"], branch_clone)
    (branch_clone / "tests" / "provenance" / "_wp_g4_new_test.py").write_text(
        '"""New tests, new work."""\n\n\ndef test_new_work() -> None:\n    assert 2 + 2 == 4\n', encoding="utf-8"
    )
    _git_ok(["add", "tests/provenance/_wp_g4_new_test.py"], branch_clone)
    _git_ok(["commit", "-q", "-m", "new tests"], branch_clone)
    env = _env(reference_repository, tmp_path / "lane", real_cache) | {"PROVENANCE_TARGETS": ""}
    targets = tmp_path / "targets"
    for path in (
        "docs/provenance/interface/README.md",
        "src/aioloxone/_wp_g4_new.py",
        "tests/provenance/_wp_g4_new_test.py",
    ):
        targets.write_text(f"{path}\n", encoding="utf-8")
        result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env, repo=branch_clone)
        combined = result.stdout + result.stderr
        assert result.returncode in (0, 1), f"{path}: {combined}"
        assert "rename or copy" not in combined, f"{path} must be judged, not refused"


def test_g11_a_new_untracked_src_file_is_judged_not_refused(
    branch_clone: Path, reference_repository: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """The same verdict before anyone commits it: an untracked fresh module is
    judged and passes."""
    (branch_clone / "src" / "aioloxone" / "_wp_g4_untracked.py").write_text(_OWN_SOURCE, encoding="utf-8")
    env = _env(reference_repository, tmp_path / "lane", real_cache) | {"PROVENANCE_TARGETS": ""}
    targets = tmp_path / "targets"
    targets.write_text("src/aioloxone/_wp_g4_untracked.py\n", encoding="utf-8")
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env, repo=branch_clone)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "scan similarity: ran, flagged 0" in result.stdout


def test_g11_every_spelling_of_a_target_reaches_the_same_verdict(
    reference_repository: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Review P4: targets are normalised before every check, so ``//``, ``./``,
    interior ``..`` and the absolute path all reach the plain path's verdict —
    and a post-pin tracked file is never refused."""

    def verdict(spelling: str) -> int:
        targets = tmp_path / "targets"
        targets.write_text(f"{spelling}\n", encoding="utf-8")
        env = _env(reference_repository, tmp_path / "lane", real_cache) | {"PROVENANCE_TARGETS": ""}
        result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env)
        assert "resolves above the repository" not in result.stdout + result.stderr, spelling
        return result.returncode

    base = verdict("src/aioloxone/redaction.py")  # tracked, added after the pin: new work
    assert base != 2, "a tracked post-pin file must be judged, not refused"
    for spelling in (
        "./src/aioloxone/redaction.py",
        "src//aioloxone/redaction.py",
        "src/../src/aioloxone/redaction.py",
        "src/aioloxone/../aioloxone/redaction.py",
        str(REPO_ROOT / "src" / "aioloxone" / "redaction.py"),
    ):
        assert verdict(spelling) == base, spelling


def test_g11_a_target_that_resolves_above_the_repository_is_a_usage_error(
    reference_repository: Path, tmp_path: Path, pin: str
) -> None:
    """P4's other half: collapsing stops at the repository root — a target that
    lands outside it is refused, not silently scanned."""
    targets = tmp_path / "targets"
    targets.write_text("../outside.py\n", encoding="utf-8")
    env = _env(reference_repository, tmp_path / "lane", tmp_path / "cache") | {"PROVENANCE_TARGETS": ""}
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env)
    assert result.returncode == 2
    assert "target ../outside.py resolves above the repository" in result.stderr


def test_g11_blocking_fails_when_the_pinned_tree_holds_no_source_to_compare(
    branch_clone: Path, reference_repository: Path, clean_tree: Path, tmp_path: Path, pin: str
) -> None:
    """S4: a rev the dispatch exported resolves, is honoured as the dispatch
    rev — and its tree holds no ``src/`` or ``tests/`` to compare against.
    That is a failed scan (exit 1), not a corpus that quietly vanished."""
    del pin  # the fixture only gates the skip; the rev below is the dispatch one
    _git_ok(["checkout", "-q", "--orphan", "no-source"], branch_clone)
    _git_ok(["rm", "-rq", "--cached", "src", "tests"], branch_clone)
    _git_ok(["commit", "-q", "-m", "no source tree"], branch_clone)
    orphan = _git_ok(["rev-parse", "HEAD"], branch_clone).strip()
    env = _env(reference_repository, clean_tree, tmp_path / "cache") | {"R3_PREREWRITE": orphan}
    result = _run(["--blocking", "--prerewrite", orphan], env, repo=branch_clone)
    combined = result.stdout + result.stderr
    assert result.returncode == 1, combined
    assert "contains no Python files" in combined, "the failure must name the corpus that was not there"
    assert "scan prerewrite: ran, error" in result.stdout


def _shipped_run_gate(dest: Path) -> Path:
    """The ``run_gate.sh`` the owner's patch chain ships, in *dest*.

    WP-H.3 changes the gate's help text, and that change is protected
    (``scripts/provenance/``): it was delivered as proposed patch 25, and the owner
    has since applied it to main (``bf31da7``). The committed ``run_gate.sh`` is
    therefore the shipped artefact itself. That is checked, not assumed: patch 25
    has to take back off the committed bytes (``git apply --reverse --check``), so
    a ``run_gate.sh`` that lost the WP-H.3 help, or a patch file that no longer
    describes it, fails here instead of comparing the runbook with the wrong text.
    Looking for the patch in both delivery homes keeps the test green when the
    owner moves it into ``owner-patches/``.
    """
    scripts = dest / "scripts" / "provenance"
    scripts.mkdir(parents=True, exist_ok=True)
    gate = scripts / "run_gate.sh"
    gate.write_bytes(
        subprocess.run(
            [GIT, "show", "HEAD:scripts/provenance/run_gate.sh"],
            cwd=REPO_ROOT,
            capture_output=True,
            check=True,
        ).stdout
    )
    gate.chmod(0o755)
    name = "25-r3-gate-outside-the-lane.patch"
    homes = [REPO_ROOT / "docs" / "provenance" / home / name for home in ("proposed-patches", "owner-patches")]
    patch = next((path for path in homes if path.is_file()), homes[0])
    assert patch.is_file(), f"patch 25 is missing from both delivery homes: {homes}"
    carried = subprocess.run(
        [GIT, "apply", "--reverse", "--check", "--include=scripts/provenance/run_gate.sh", str(patch)],
        cwd=dest,
        capture_output=True,
        text=True,
        check=False,
    )
    assert carried.returncode == 0, f"the committed run_gate.sh does not carry patch 25:\n{carried.stderr}"
    return gate


def _runbook_gate_block() -> list[str]:
    """RUN-R.3's fenced gate block, non-blank lines, in order."""
    text = RUNBOOK.read_text(encoding="utf-8")
    after = text.split("Gate — all must hold before you report:", 1)[1]
    fenced = after.split("```bash\n", 1)[1]
    block = fenced.split("\n```", 1)[0]
    return [line for line in block.splitlines() if line.strip()]


def _is_lane_command(line: str) -> bool:
    """Whether a ``--help`` line reads as one of the block's three commands."""
    return line.startswith(("git ", "uv ", "PROVENANCE_"))


def test_the_help_lane_command_block_is_the_runbooks_gate_block(tmp_path: Path) -> None:
    """``--help`` and RUN-R.3's gate block stay identical (deliverable 2).

    Review S1: the whole lane-command block is compared, in place, not three
    loose substrings the runbook could satisfy from anywhere. Review S2: the
    rev the block hard-codes equals the committed contents of
    ``docs/provenance/prerewrite-rev`` — the help, the runbook and the pin
    move together (S3: any future RUN-R.3 edit must keep them together).
    """
    help_text = subprocess.run(
        [BASH, str(_shipped_run_gate(tmp_path)), "--help"],
        cwd=tmp_path,
        env=_env(tmp_path, tmp_path, tmp_path),
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    lines = [line.strip() for line in help_text.splitlines()]
    heading = next(i for i, line in enumerate(lines) if line.startswith("Lane command"))
    # the commands are the lines that read as commands; the block's prose — the
    # heading line and its wrapped continuations — carries no command shape, and
    # the block ends where "Usage:" begins
    lane_commands: list[str] = []
    for line in lines[heading + 1 :]:
        if line.startswith("Usage:"):
            break
        if _is_lane_command(line):
            lane_commands.append(line)
    assert len(lane_commands) == 3, lane_commands
    assert lane_commands[0].startswith("git ls-files")
    gate_block = _runbook_gate_block()
    assert gate_block[-3:] == lane_commands, (
        "--help's lane command block and the runbook's gate block drifted apart:\n"
        f"  help:    {lane_commands}\n  runbook: {gate_block[-3:]}"
    )
    head_pin = _git_ok(["show", "HEAD:docs/provenance/prerewrite-rev"], REPO_ROOT).strip()
    assert f"--prerewrite {head_pin}" in lane_commands[1], (
        "--help pins a rev the committed docs/provenance/prerewrite-rev does not name"
    )


def test_a_shallow_clone_skips_the_pin_bound_tests(tmp_path: Path, pin: str) -> None:
    """Review P6: without history the module skips with a named reason.

    A depth-1 checkout — what a CI PR job gets today — has no pinned commit;
    before this, 17 tests failed there as if the pin were broken. They skip
    instead, and the skip line says exactly why.
    """
    dest = tmp_path / "shallow"
    clone = _git(["clone", "-q", "--depth", "1", "--single-branch", f"file://{REPO_ROOT}", str(dest)], tmp_path)
    assert clone.returncode == 0, clone.stdout + clone.stderr
    # the module as it stands now, not the copy HEAD happens to carry
    shutil.copy(Path(__file__), dest / "tests" / "provenance" / "test_run_gate.py")
    probe = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/provenance/test_run_gate.py",
            "-q",
            "-rs",
            "-p",
            "no:cacheprovider",
            "-p",
            "no:aioloxone",
            "-o",
            "addopts=",
            "-k",
            "test_the_pinned_pre_rewrite_rev_resolves",
        ],
        cwd=dest,
        env=isolated_env(HOME=str(dest)),
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    combined = probe.stdout + probe.stderr
    assert probe.returncode == 0, combined
    assert "1 skipped" in combined
    assert f"pin {pin} not present in this clone" in combined


def test_patch28_an_adapted_clean_file_is_judged_on_its_changes_only(
    branch_clone: Path, reference_repository: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Patch 28: a file the pin's AUDIT.md classes Clean is not judged against itself.

    R.3 lane ``contract`` failed its gate on ``tests/test_errors.py`` (41 %
    exact) although the lane only appended to it: the pin copy of the same
    file is in the prerewrite corpus. The Clean file as the pin carries it,
    plus a new test of the lane's own, must pass the blocking run.
    """
    body = _git_ok(["show", f"{pin}:tests/test_errors.py"], branch_clone)
    lane_test = (
        '\n\ndef test_patch28_lane_work() -> None:\n    """New lane work."""\n'
        "    marks = [n * 3 + 1 for n in range(9) if n % 4]\n    assert sum(marks) == 82\n"
    )
    (branch_clone / "tests" / "test_errors.py").write_text(body + lane_test, encoding="utf-8")
    env = _env(reference_repository, tmp_path / "lane", real_cache) | {"PROVENANCE_TARGETS": ""}
    targets = tmp_path / "targets"
    targets.write_text("tests/test_errors.py\n", encoding="utf-8")
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env, repo=branch_clone)
    combined = result.stdout + result.stderr
    assert result.returncode == 0, combined
    assert "judged on their changes only: tests/test_errors.py" in result.stdout
    assert "scan prerewrite: ran, flagged 0" in result.stdout


def test_patch28_a_clean_file_still_flags_a_paste_from_a_ported_file(
    branch_clone: Path, reference_repository: Path, tmp_path: Path, real_cache: Path, pin: str
) -> None:
    """Patch 28's abuse case: a Clean file is no hiding place for derived code.

    The Clean ``tests/test_errors.py`` gains the body of the pin's *Ported*
    ``tests/protocol/test_ll.py``: changed lines, windows the Clean version
    never had, so the prerewrite scan flags it as it would any new file.
    """
    body = _git_ok(["show", f"{pin}:tests/test_errors.py"], branch_clone)
    ported = _git_ok(["show", f"{pin}:tests/protocol/test_ll.py"], branch_clone)
    (branch_clone / "tests" / "test_errors.py").write_text(body + "\n\n" + ported, encoding="utf-8")
    env = _env(reference_repository, tmp_path / "lane", real_cache) | {
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_JSON_DIR": str(tmp_path / "json"),
    }
    targets = tmp_path / "targets"
    targets.write_text("tests/test_errors.py\n", encoding="utf-8")
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", pin], env, repo=branch_clone)
    combined = result.stdout + result.stderr
    assert result.returncode == 1, combined
    assert "scan prerewrite: ran, flagged 1" in result.stdout
    report = json.loads((tmp_path / "json" / "prerewrite.json").read_text(encoding="utf-8"))
    (entry,) = report["files"]
    assert entry["clean_baseline"], "the Clean file was judged against its baseline"
    pasted_from = body.count("\n") + 1
    for pass_name in ("exact", "shape"):
        result_pass = entry["passes"][pass_name]
        assert result_pass["hits"] > 0, pass_name
        assert all(first >= pasted_from for first, _ in result_pass["lines"]), "only the pasted lines are hits"
