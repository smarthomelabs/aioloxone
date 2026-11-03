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
    """Return the committed pre-rewrite pin, as blocking mode demands it."""
    return PIN_FILE.read_text(encoding="utf-8").strip()


def _run(args: Sequence[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run the gate inside the repository, as prek and CI do, with test overrides.

    The gate resolves reference repositories with ``git -C``, and the hook that
    runs this suite exports ``GIT_DIR``; started from the ambient environment it
    would read refs from the caller's repository instead of the one it is
    scanning, so the gate starts from a scrubbed environment (WP-F.8 review
    round 1, WP-F.5).
    """
    return subprocess.run(
        [BASH, str(GATE), *args],
        cwd=REPO_ROOT,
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


def test_blocking_mode_can_fail(reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path) -> None:
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {"PROVENANCE_CACHE_DIR": str(real_cache)}
    result = _run(["--blocking", "--prerewrite", _pin()], env)
    assert result.returncode == 1, "a blocking gate that cannot fail is not a gate"
    assert "blocking mode, exit 1" in result.stdout


def test_environment_switch_selects_blocking(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path
) -> None:
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {
        "PROVENANCE_GATE": "blocking",
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    assert _run(["--prerewrite", _pin()], env).returncode == 1
    assert _run(["--report-only"], env).returncode == 0, "the argument still wins over the environment"
    downgraded = _run(["--report-only", "--blocking", "--prerewrite", _pin()], env)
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


def test_a_missing_reference_fails_the_blocking_gate(tmp_path: Path, dirty_tree: Path) -> None:
    """Finding L-7: a gate that silently scans nothing is not a gate."""
    env = {
        "PROVENANCE_REFS": f"absent={tmp_path / 'nope'}@HEAD:",
        "PROVENANCE_TARGETS": str(dirty_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
    }
    result = _run(["--blocking", "--prerewrite", _pin()], env)
    assert result.returncode == 1, "a blocking run must not pass when its corpus is absent"
    assert "absent=" in result.stdout, "the failure must name the reference it could not read"
    assert "PROVENANCE_ALLOW_MISSING_REFS" in result.stdout


def test_the_operator_may_allow_missing_refs(
    reference_repository: Path, clean_tree: Path, tmp_path: Path, real_cache: Path
) -> None:
    env = {
        "PROVENANCE_REFS": f"absent={tmp_path / 'nope'}@HEAD:",
        "PROVENANCE_TARGETS": str(clean_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(real_cache),
        "PROVENANCE_ALLOW_MISSING_REFS": "1",
    }
    result = _run(["--blocking", "--prerewrite", _pin()], env)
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
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path
) -> None:
    """Finding L-7 again: a corpus that yields nothing must never look like success."""
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {
        "PROVENANCE_REFS": f"empty={reference_repository}@HEAD:empty_dir",
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    result = _run(["--blocking", "--prerewrite", _pin()], env)
    assert result.returncode == 1
    assert "error (exit 2" in result.stdout


def test_targets_file_scans_only_the_listed_files(reference_repository: Path, tmp_path: Path, real_cache: Path) -> None:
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
    blocking = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", _pin()], env)
    assert blocking.returncode == 0, blocking.stdout + blocking.stderr
    assert "FLAG" not in blocking.stdout, "the flagged file outside the list must not be scanned"
    assert "scan similarity: ran, flagged 0" in blocking.stdout


def test_a_prose_target_does_not_stop_similarity_judging_the_python(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path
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
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", _pin()], env)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "error (exit 2" not in result.stdout, "the prose target must not break the similarity scan"
    assert "scan similarity: ran, flagged 1" in result.stdout, "the Python target must still be judged"


def test_a_targets_file_of_only_prose_skips_similarity_with_a_note(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path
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
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", _pin()], env)
    assert "similarity scan skipped: the target list holds no Python" in result.stdout
    assert "scan similarity: skipped, flagged -" in result.stdout


def test_prerewrite_flags_a_test_file_copied_from_the_pre_rewrite_tree(tmp_path: Path) -> None:
    """Finding L-5: rebuilt tests are compared with the deleted tests, too.

    The target is a byte copy of a committed ``tests/`` file, so the
    ``prerewrite-tests`` corpus must flag it even though the reference-fork
    corpus sees nothing wrong with it.
    """
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],  # noqa: S607 - git from PATH
        cwd=REPO_ROOT,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    blob = subprocess.run(
        ["git", "show", "HEAD:tests/provenance/golden/independent_impl.py"],  # noqa: S607
        cwd=REPO_ROOT,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    tree = tmp_path / "lane"
    (tree / "src").mkdir(parents=True)
    copied = tree / "src" / "copied_test.py"
    copied.write_text(blob, encoding="utf-8")
    targets = tmp_path / "targets"
    targets.write_text(f"{copied}\n", encoding="utf-8")
    env = {
        "PROVENANCE_REFS": "golden=/nonexistent-at-all@HEAD:",
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
        "PROVENANCE_ALLOW_MISSING_REFS": "1",
    }
    result = _run(["--targets-file", str(targets), "--prerewrite", head], env)
    assert result.returncode == 0, "report mode stays report mode"
    assert "scan similarity: skipped, flagged -" in result.stdout
    assert "scan prerewrite: ran, flagged 1" in result.stdout, "the copied test must trip the prerewrite scan"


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
    reference_repository: Path, clean_tree: Path, tmp_path: Path, real_cache: Path
) -> None:
    env = _env(reference_repository, clean_tree, tmp_path / "cache") | {"PROVENANCE_CACHE_DIR": str(real_cache)}
    result = _run(["--blocking", "--prerewrite", _pin()], env)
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
    reference_repository: Path, dirty_tree: Path, tmp_path: Path, real_cache: Path
) -> None:
    """The evidence line this whole finding hangs off: the correct run flags."""
    targets = tmp_path / "targets"
    targets.write_text(f"{dirty_tree / 'src' / 'copied.py'}\n", encoding="utf-8")
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": str(real_cache),
    }
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", _pin()], env)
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
    reference_repository: Path, dirty_tree: Path, tmp_path: Path
) -> None:
    """Pre-fix: the later ``--report-only`` won and the flagged run exited 0."""
    targets = tmp_path / "targets"
    targets.write_text(f"{dirty_tree / 'src' / 'copied.py'}\n", encoding="utf-8")
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": "/unused",
    }
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", _pin(), "--report-only"], env)
    assert result.returncode == 2
    assert "sticky" in result.stderr


def test_g11_a_partial_corpus_never_reads_as_a_full_pass(
    reference_repository: Path, clean_tree: Path, tmp_path: Path, real_cache: Path
) -> None:
    """Pre-fix: both refs skipped under the opt-out, yet the line said ``ran, flagged 0``."""
    env = {
        "PROVENANCE_REFS": (f"golden={reference_repository}@HEAD:reference_impl.py absent={tmp_path / 'gone'}@HEAD:"),
        "PROVENANCE_TARGETS": str(clean_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(real_cache),
        "PROVENANCE_ALLOW_MISSING_REFS": "1",
    }
    result = _run(["--blocking", "--prerewrite", _pin()], env)
    assert result.returncode == 0, "the operator's opt-out still applies"
    combined = result.stdout + result.stderr
    assert "scan similarity: ran (1 of 2 refs), flagged 0" in combined
    assert "scan similarity: ran, flagged 0" not in combined, "the pre-fix lie must not come back"
    assert "skipped, not judged: absent=" in combined
    assert "PROVENANCE_ALLOW_MISSING_REFS=1 is set in the environment" in combined


def test_g11_an_unresolvable_default_current_ref_fails_blocking(
    reference_repository: Path, clean_tree: Path, tmp_path: Path
) -> None:
    """Pre-fix: the ref was noted and skipped, and blocking continued on half the corpus."""
    env = {
        "PROVENANCE_REFS": "",
        "PROVENANCE_TARGETS": str(clean_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
        "AILOXONE_REFERENCE_REPOSITORY": str(reference_repository),
        "AILOXONE_REFERENCE_COMMIT": "HEAD",
        "AILOXONE_REFERENCE_CURRENT": "refs/heads/no-such-branch",
    }
    result = _run(["--blocking", "--prerewrite", _pin()], env)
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


def test_g11_a_committed_path_the_pin_does_not_know_is_refused(reference_repository: Path, tmp_path: Path) -> None:
    """A lane target tracked in HEAD but absent from the pre-rewrite tree is a rename, not a rebuild.

    ``docs/rework/reports/WP-F.1.md`` joined the tree after the pin: judging it
    "new" on its HEAD self would hide a pre-R.3 file moved out of the scan.
    """
    targets = tmp_path / "targets"
    targets.write_text("docs/rework/reports/WP-F.1.md\n", encoding="utf-8")
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": "/unused",
    }
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", _pin()], env)
    assert result.returncode == 2
    assert "docs/rework/reports/WP-F.1.md" in result.stderr
    assert "not a pre-R.3 path and not new work" in result.stderr


def test_g11_a_new_untracked_target_is_judged_and_not_refused(
    reference_repository: Path, tmp_path: Path, real_cache: Path
) -> None:
    """New work the pin cannot know passes the path rule and is still scanned."""
    stubs = REPO_ROOT / ".r3-stubs" / "wp-g4-new-module.py"  # gitignored scratch area
    stubs.parent.mkdir(parents=True, exist_ok=True)
    try:
        stubs.write_text(_OWN_SOURCE, encoding="utf-8")
        targets = tmp_path / "targets"
        targets.write_text(".r3-stubs/wp-g4-new-module.py\n", encoding="utf-8")
        env = {
            "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
            "PROVENANCE_TARGETS": "",
            "PROVENANCE_CACHE_DIR": str(real_cache),
        }
        result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", _pin()], env)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "not a pre-R.3 path and not new work" not in result.stdout + result.stderr
        assert "scan similarity: ran, flagged 0" in result.stdout
    finally:
        stubs.unlink(missing_ok=True)


def test_g11_an_exported_git_dir_cannot_redirect_the_gate(
    reference_repository: Path, clean_tree: Path, real_cache: Path
) -> None:
    """A hook (or a lane) that exports GIT_DIR cannot move the pin lookup elsewhere.

    The fixture repository has no ``7de6aed``: reading the pin through a leaked
    ``GIT_DIR`` would refuse the run — after the scrub, every ref is read from
    the scanned repository and the run completes.
    """
    env = _env(reference_repository, clean_tree, real_cache) | {"GIT_DIR": str(reference_repository / ".git")}
    result = _run(["--blocking", "--prerewrite", _pin()], env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "blocking mode, exit 0" in result.stdout


def test_g11_an_interface_only_rebuild_still_exits_zero(reference_repository: Path, tmp_path: Path) -> None:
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
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
    }
    result = _run(["--blocking", "--prerewrite", _pin()], env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "blocking mode, exit 0" in result.stdout


def test_the_pinned_pre_rewrite_rev_resolves() -> None:
    """``docs/provenance/prerewrite-rev`` names a commit of this repository."""
    pinned = _pin()
    assert re.fullmatch(r"[0-9a-f]{7,40}", pinned), pinned
    probe = subprocess.run(
        [GIT, "rev-parse", "--verify", f"{pinned}^{{commit}}"],
        cwd=REPO_ROOT,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert probe.returncode == 0, f"{pinned} does not resolve: {probe.stderr}"


def test_the_help_lane_command_block_is_the_runbooks_gate_block(tmp_path: Path) -> None:
    """``--help`` and RUN-R.3's gate block stay identical (deliverable 2)."""
    help_text = _run(["--help"], _env(tmp_path, tmp_path, tmp_path)).stdout
    lines = [line.strip() for line in help_text.splitlines()]
    heading = next(i for i, line in enumerate(lines) if line.startswith("Lane command"))
    lane_commands = [line for line in lines[heading + 1 :] if line][:3]
    assert len(lane_commands) == 3, lane_commands
    assert lane_commands[0].startswith("git ls-files")
    runbook = RUNBOOK.read_text(encoding="utf-8")
    for command in lane_commands:
        assert command in runbook, f"--help prints {command!r}, the runbook's gate block does not"
