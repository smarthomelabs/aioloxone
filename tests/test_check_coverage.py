"""Tests for the per-module coverage gate script (synthetic coverage.json).

The gate is a build-quality tool, so it is tested against hand-made JSON:
the boundary is *at or below* the floor and unrounded, matching the
`uv run python scripts/check_coverage.py` contract in CI.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_script() -> ModuleType:
    path = REPO_ROOT / "scripts" / "check_coverage.py"
    spec = importlib.util.spec_from_file_location("check_coverage", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclass(slots=True) resolves lazily through sys.modules on 3.14+.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


check_coverage = _load_script()


def _write_coverage(tmp_path: Path, percentages: dict[str, float]) -> Path:
    """Build a minimal coverage.json with one file entry per mapping item."""
    files = {
        path: {
            "summary": {
                "percent_covered": percent,
                "missing_lines": 1 if percent < 100.0 else 0,
                "num_statements": 100,
                "num_branches": 0,
            }
        }
        for path, percent in percentages.items()
    }
    target = tmp_path / "coverage.json"
    target.write_text(json.dumps({"files": files}), encoding="utf-8")
    return target


def test_all_modules_above_floor_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    coverage = _write_coverage(tmp_path, {"src/aioloxone/__init__.py": 100.0, "src/aioloxone/protocol/x.py": 99.99})
    assert check_coverage.main([str(coverage)]) == 0
    out = capsys.readouterr().out
    assert "src/aioloxone/__init__.py" in out
    assert "OK" in out


def test_just_below_floor_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """94.96 % is above 94 %, yet still fails: the value is not rounded."""
    coverage = _write_coverage(tmp_path, {"src/aioloxone/message.py": 94.96})
    assert check_coverage.main([str(coverage)]) == 1
    assert "94.96" in capsys.readouterr().err


def test_exactly_at_floor_fails(tmp_path: Path) -> None:
    coverage = _write_coverage(tmp_path, {"src/aioloxone/message.py": 95.0})
    assert check_coverage.main([str(coverage)]) == 1


def test_just_above_floor_passes(tmp_path: Path) -> None:
    coverage = _write_coverage(tmp_path, {"src/aioloxone/message.py": 95.01})
    assert check_coverage.main([str(coverage)]) == 0


def test_files_outside_the_package_do_not_count(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    coverage = _write_coverage(tmp_path, {"tests/test_x.py": 12.5, "src/aioloxone/__init__.py": 99.0})
    assert check_coverage.main([str(coverage)]) == 0
    out = capsys.readouterr().out
    assert "tests/test_x.py" not in out


def test_report_without_package_modules_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    coverage = _write_coverage(tmp_path, {"tests/test_x.py": 12.5})
    assert check_coverage.main([str(coverage)]) == 1
    assert "no modules" in capsys.readouterr().err


def test_absolute_paths_still_match(tmp_path: Path) -> None:
    coverage = _write_coverage(tmp_path, {"/home/dev/wt/src/aioloxone/message.py": 99.0})
    assert check_coverage.main([str(coverage)]) == 0


def test_min_override_raises_the_floor(tmp_path: Path) -> None:
    coverage = _write_coverage(tmp_path, {"src/aioloxone/message.py": 96.0})
    assert check_coverage.main([str(coverage), "--min", "96.0"]) == 1
    assert check_coverage.main([str(coverage), "--min", "90.0"]) == 0


def test_empty_report_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    coverage = tmp_path / "coverage.json"
    coverage.write_text(json.dumps({"files": {}}), encoding="utf-8")
    assert check_coverage.main([str(coverage)]) == 1
    assert "no modules" in capsys.readouterr().err


def test_missing_file_exits_two(tmp_path: Path) -> None:
    assert check_coverage.main([str(tmp_path / "nope.json")]) == 2


def test_non_coverage_json_exits_two(tmp_path: Path) -> None:
    odd = tmp_path / "coverage.json"
    odd.write_text(json.dumps({"meta": 1}), encoding="utf-8")
    assert check_coverage.main([str(odd)]) == 2


def test_script_runs_as_main(tmp_path: Path) -> None:
    """`uv run python scripts/check_coverage.py` is how CI calls it."""
    import subprocess

    coverage = _write_coverage(tmp_path, {"src/aioloxone/__init__.py": 100.0})
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "check_coverage.py"), str(coverage)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "OK" in result.stdout
