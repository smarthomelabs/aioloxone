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
import re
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


#: Inherited git context that makes a throw-away repository resolve to the
#: enclosing one: a pre-commit hook runs pytest with ``GIT_DIR`` (and friends)
#: set, and an unset ``HOME`` re-exposes the user's global config. Everything
#: matching is dropped from a temp repo's environment (WP-F.8 review round 1:
#: without this the fast prek subset poisons the worktree's own index, and has).
_GIT_CONTEXT = re.compile(r"^GIT_(DIR|WORK_TREE|INDEX_FILE|OBJECT_DIRECTORY|NAMESPACE|PREFIX)$")


def _scrub_git_context(**overrides: str) -> dict[str, str]:
    """The ambient environment minus the inherited git context (see ``_GIT_CONTEXT``)."""
    env = {k: v for k, v in os.environ.items() if not _GIT_CONTEXT.match(k)}
    env.update(overrides)
    return env


def _git_env(repo: Path, **overrides: str) -> dict[str, str]:
    """The environment for a throw-away git call: an isolated identity, no inherited context.

    ``core.hooksPath=/dev/null`` is passed on the command line by callers so a
    hook installed in *this* repository cannot fire inside the temp repo; only
    temp calls carry it — real commits in this repository always run the
    owner's hook.
    """
    return _scrub_git_context(
        GIT_AUTHOR_NAME="gate",
        GIT_AUTHOR_EMAIL="gate@example.invalid",
        GIT_COMMITTER_NAME="gate",
        GIT_COMMITTER_EMAIL="gate@example.invalid",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_SYSTEM=os.devnull,
        HOME=str(repo),
        **overrides,
    )


def _run(args: Sequence[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run the gate inside the repository, as prek and CI do, with test overrides.

    The gate resolves reference repositories with ``git -C``; an inherited
    ``GIT_DIR`` (a pre-commit hook runs pytest with it set) would point those
    at this repository instead, so the gate starts from a scrubbed environment
    (WP-F.8 review round 1).
    """
    return subprocess.run(
        [BASH, str(GATE), *args],
        cwd=REPO_ROOT,
        env=_scrub_git_context(**env),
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
    env = _git_env(repo)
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
    result = _run(["--blocking"], env)
    assert result.returncode == 1, "a blocking run must not pass when its corpus is absent"
    assert "absent=" in result.stdout, "the failure must name the reference it could not read"
    assert "PROVENANCE_ALLOW_MISSING_REFS" in result.stdout


def test_the_operator_may_allow_missing_refs(reference_repository: Path, tmp_path: Path) -> None:
    clean = tmp_path / "clean"
    (clean / "src").mkdir(parents=True)
    (clean / "src" / "own.py").write_text(
        (GOLDEN / "independent_impl.py").read_text(encoding="utf-8"), encoding="utf-8"
    )
    env = {
        "PROVENANCE_REFS": f"absent={tmp_path / 'nope'}@HEAD:",
        "PROVENANCE_TARGETS": str(clean / "src"),
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
        "PROVENANCE_ALLOW_MISSING_REFS": "1",
    }
    result = _run(["--blocking"], env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "scan similarity: skipped, flagged -" in result.stdout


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
    reference_repository: Path, dirty_tree: Path, tmp_path: Path
) -> None:
    """Finding L-7 again: a corpus that yields nothing must never look like success."""
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {
        "PROVENANCE_REFS": f"empty={reference_repository}@HEAD:empty_dir",
    }
    result = _run(["--blocking"], env)
    assert result.returncode == 1
    assert "error (exit 2" in result.stdout


def test_targets_file_scans_only_the_listed_files(reference_repository: Path, tmp_path: Path) -> None:
    """Finding L-5: a lane is judged on its own files, not on another lane's."""
    tree = tmp_path / "lane"
    (tree / "src").mkdir(parents=True)
    (tree / "src" / "own.py").write_text((GOLDEN / "independent_impl.py").read_text(encoding="utf-8"), encoding="utf-8")
    (tree / "src" / "other_lane.py").write_text(
        (GOLDEN / "renamed_copy.py").read_text(encoding="utf-8"), encoding="utf-8"
    )
    targets = tmp_path / "targets"
    targets.write_text(f"{tree / 'src' / 'own.py'}\n", encoding="utf-8")
    env = _env(reference_repository, tree, tmp_path / "cache") | {"PROVENANCE_TARGETS": ""}
    blocking = _run(["--blocking", "--targets-file", str(targets)], env)
    assert blocking.returncode == 0, blocking.stdout + blocking.stderr
    assert "FLAG" not in blocking.stdout, "the flagged file outside the list must not be scanned"
    assert "scan similarity: ran, flagged 0" in blocking.stdout


def test_a_prose_target_does_not_stop_similarity_judging_the_python(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path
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
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {"PROVENANCE_TARGETS": ""}
    result = _run(["--blocking", "--targets-file", str(targets)], env)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "error (exit 2" not in result.stdout, "the prose target must not break the similarity scan"
    assert "scan similarity: ran, flagged 1" in result.stdout, "the Python target must still be judged"


def test_a_targets_file_of_only_prose_skips_similarity_with_a_note(
    reference_repository: Path, dirty_tree: Path, tmp_path: Path
) -> None:
    """Nothing Python left to scan is a stated skip, not an error and not a pass-by-silence."""
    notes = tmp_path / "NOTES.md"
    notes.write_text("# Lane notes\n", encoding="utf-8")
    targets = tmp_path / "targets"
    targets.write_text(f"{notes}\n", encoding="utf-8")
    env = _env(reference_repository, dirty_tree, tmp_path / "cache") | {"PROVENANCE_TARGETS": ""}
    result = _run(["--blocking", "--targets-file", str(targets)], env)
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
        env=_scrub_git_context(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    blob = subprocess.run(
        ["git", "show", "HEAD:tests/provenance/golden/independent_impl.py"],  # noqa: S607
        cwd=REPO_ROOT,
        env=_scrub_git_context(),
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


def test_prerewrite_with_an_unreadable_rev_fails_blocking(reference_repository: Path, tmp_path: Path) -> None:
    env = {
        "PROVENANCE_REFS": f"golden={reference_repository}@HEAD:reference_impl.py",
        "PROVENANCE_TARGETS": "",
        "PROVENANCE_CACHE_DIR": str(tmp_path / "cache"),
    }
    targets = tmp_path / "targets"
    targets.write_text("tests/provenance/test_run_gate.py\n", encoding="utf-8")
    result = _run(["--blocking", "--targets-file", str(targets), "--prerewrite", "deadbeefdeadbeef"], env)
    assert result.returncode == 1
    assert "--prerewrite deadbeefdeadbeef" in result.stdout + result.stderr


def test_the_summary_states_every_scan(tmp_path: Path, reference_repository: Path, dirty_tree: Path) -> None:
    env = _env(reference_repository, dirty_tree, tmp_path / "cache")
    result = _run(["--prerewrite", "no-such-rev"], env)
    combined = result.stdout + result.stderr
    assert "scan similarity: ran, flagged 1" in combined
    assert "scan prerewrite: skipped, flagged -" in combined
    assert "scan citations: ran, flagged 0" in combined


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
