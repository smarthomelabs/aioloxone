"""Tests for the gate entry point (``scripts/provenance/run_gate.sh``).

The one property that matters is that report-only mode — what prek and CI will
run until WP-R R.4 — exits 0 *while there are findings*. If that ever stops
being true, every later package fails AGENTS.md rule 12 for a reason it cannot
fix, so this file asserts it against a corpus built in the test rather than
against whatever the tree happens to contain today. ``--blocking`` is asserted
to be able to fail, or the gate would be decorative.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]
GATE = REPO_ROOT / "scripts" / "provenance" / "run_gate.sh"
GOLDEN = Path(__file__).resolve().parent / "golden"
BASH = shutil.which("bash") or "/bin/bash"
GIT = shutil.which("git") or "/usr/bin/git"


def _run(args: Sequence[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run the gate inside the repository, as prek and CI do, with test overrides."""
    return subprocess.run(
        [BASH, str(GATE), *args],
        cwd=REPO_ROOT,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="module")
def reference_repository(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A repository of one file, so the corpus is small and the run is fast."""
    import os
    import shutil

    repo = tmp_path_factory.mktemp("gate-repo")
    shutil.copy(GOLDEN / "reference_impl.py", repo / "reference_impl.py")
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "gate",
        "GIT_AUTHOR_EMAIL": "gate@example.invalid",
        "GIT_COMMITTER_NAME": "gate",
        "GIT_COMMITTER_EMAIL": "gate@example.invalid",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "HOME": str(repo),
    }
    for command in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "reference"]):
        subprocess.run([GIT, *command], cwd=repo, env=env, check=True)
    return repo


@pytest.fixture
def dirty_tree(tmp_path: Path) -> Path:
    """A tree holding a renamed copy: something for the gate to find."""
    target = tmp_path / "src"
    target.mkdir(parents=True, exist_ok=True)
    (target / "copied.py").write_text((GOLDEN / "renamed_copy.py").read_text(encoding="utf-8"), encoding="utf-8")
    return tmp_path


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


def test_blocking_mode_can_fail(reference_repository: Path, dirty_tree: Path, tmp_path: Path) -> None:
    result = _run(["--blocking"], _env(reference_repository, dirty_tree, tmp_path / "cache"))
    assert result.returncode == 1, "a blocking gate that cannot fail is not a gate"
    assert "blocking mode, exit 1" in result.stdout


def test_environment_switch_selects_blocking(reference_repository: Path, dirty_tree: Path, tmp_path: Path) -> None:
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {"PROVENANCE_GATE": "blocking"}
    assert _run([], env).returncode == 1
    assert _run(["--report-only"], env).returncode == 0, "the argument still wins over the environment"


def test_a_missing_reference_is_skipped_not_fatal(tmp_path: Path, dirty_tree: Path) -> None:
    env = {
        "PROVENANCE_REFS": f"absent={tmp_path / 'nope'}@HEAD:",
        "PROVENANCE_TARGETS": str(dirty_tree / "src"),
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
    }
    result = _run([], env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "skipping reference" in result.stdout
    assert "citations:" in result.stdout, "the citation lint still runs on its own"


def test_clean_tree_passes_in_blocking_mode(reference_repository: Path, tmp_path: Path) -> None:
    tree = tmp_path / "clean"
    (tree / "src").mkdir(parents=True)
    (tree / "src" / "own.py").write_text((GOLDEN / "independent_impl.py").read_text(encoding="utf-8"), encoding="utf-8")
    result = _run(["--blocking"], _env(reference_repository, tree, tmp_path / "cache"))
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
    """CI uploads the two reports, so a finding is reviewable without the fork."""
    out = tmp_path / "reports"
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {"PROVENANCE_JSON_DIR": str(out)}
    result = _run([], env)
    assert result.returncode == 0, result.stdout + result.stderr
    similarity = json.loads((out / "similarity.json").read_text(encoding="utf-8"))
    citations = json.loads((out / "citations.json").read_text(encoding="utf-8"))
    assert any(f["violated"] for f in similarity["files"]), "the report must carry the finding"
    assert "hits" in citations
    assert citations["fork_files"], "the citation lint ships its reference file list"
