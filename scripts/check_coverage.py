#!/usr/bin/env python3
"""Per-module coverage gate: every module under src/aioloxone above the floor.

The project rule is "above 95 % for every module", not an average (AGENTS.md,
research R7 §5). This script reads the ``coverage.json`` written by
``uv run pytest`` (``--cov-report=json`` comes from the pytest addopts) and
prints one table row per module.

A module fails when its coverage is *at or below* the floor and the value is
not rounded first: with the default floor, 94.96 % fails and so does exactly
95.00 %; 95.01 % passes. Files with no statements report 100 % and pass.

An empty result (no package files in the JSON at all) is a failure too: in CI
that means the suite never imported the package, which is a red gate, not a
green one.

Usage::

    uv run pytest                       # writes coverage.json
    uv run python scripts/check_coverage.py [coverage.json] [--min 95.0]
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_COVERAGE_FILE = "coverage.json"
DEFAULT_MIN_PERCENT = 95.0
PACKAGE_PART = "src/aioloxone/"


class CoverageFileError(ValueError):
    """The coverage JSON cannot be read or has the wrong shape."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ModuleCoverage:
    """One row of the gate: a package module and its coverage summary."""

    path: str
    percent: float
    missing_lines: int
    num_statements: int


def read_modules(coverage_file: Path) -> list[ModuleCoverage]:
    """Return one :class:`ModuleCoverage` per file of the package in the JSON.

    Raises :class:`CoverageFileError` when the file is not readable or not a
    coverage JSON report.
    """
    try:
        data = json.loads(coverage_file.read_text(encoding="utf-8"))
    except OSError as exc:
        message = f"cannot read {coverage_file}: {exc}"
        raise CoverageFileError(message) from exc
    except json.JSONDecodeError as exc:
        message = f"{coverage_file} is not valid JSON: {exc}"
        raise CoverageFileError(message) from exc
    files = data.get("files")
    if not isinstance(files, dict):
        message = f"{coverage_file} has no 'files' map; is it a coverage JSON report?"
        raise CoverageFileError(message)
    modules: list[ModuleCoverage] = []
    for raw_path, info in files.items():
        path = raw_path.replace("\\", "/")
        if PACKAGE_PART not in path:
            continue
        summary = info.get("summary", {})
        modules.append(
            ModuleCoverage(
                path=path[path.index(PACKAGE_PART) :],
                percent=float(summary.get("percent_covered", 0.0)),
                missing_lines=int(summary.get("missing_lines", 0)),
                num_statements=int(summary.get("num_statements", 0)),
            )
        )
    return sorted(modules, key=lambda module: module.path)


def format_table(modules: list[ModuleCoverage], minimum: float) -> str:
    """Render the gate report: one sorted row per module, then the verdict."""
    lines = [f"Coverage gate: every module must be above {minimum:.2f} %", ""]
    lines.extend(
        f"{module.percent:7.2f} %  {module.path}  (statements {module.num_statements}, missing {module.missing_lines})"
        for module in modules
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Print the table; return 0 if every module clears the floor, else 1."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "coverage_file",
        nargs="?",
        default=DEFAULT_COVERAGE_FILE,
        help=f"coverage JSON to check (default: {DEFAULT_COVERAGE_FILE})",
    )
    parser.add_argument(
        "--min",
        dest="minimum",
        type=float,
        default=DEFAULT_MIN_PERCENT,
        help=f"floor in percent, exclusive (default: {DEFAULT_MIN_PERCENT})",
    )
    args = parser.parse_args(argv)

    try:
        modules = read_modules(Path(args.coverage_file))
    except ValueError as exc:
        print(f"check_coverage: {exc}", file=sys.stderr)
        return 2

    print(format_table(modules, args.minimum))
    if not modules:
        print(
            f"\ncheck_coverage: FAIL - no modules under {PACKAGE_PART} in the report "
            "(was the package imported? --cov configured?)",
            file=sys.stderr,
        )
        return 1
    low = [module for module in modules if module.percent <= args.minimum]
    if low:
        print(f"\ncheck_coverage: FAIL - {len(low)} module(s) at or below {args.minimum:.2f} %:", file=sys.stderr)
        for module in low:
            print(f"  {module.percent:7.2f} %  {module.path}", file=sys.stderr)
        return 1
    print(f"\ncheck_coverage: OK - all {len(modules)} modules are above {args.minimum:.2f} %.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
