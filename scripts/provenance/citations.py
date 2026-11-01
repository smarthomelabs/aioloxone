#!/usr/bin/env python3
r"""Provenance gate: citation lint — no reference-project citations in shipped code.

WP-R §4 (``docs/rework/prompts/WP-R-clean-room-rewrite.md``) forbids code, tests
and specifications that *cite* the tainted sources: a comment saying "ported
from ``helpers.py:392``" documents derivation even where the similarity scan
finds nothing, and it keeps sending a reader to a file they must not open. This
script fails on those citations. Its own directory and test directory are exempt
(see ``SELF_EXEMPT``): they have to name what they hunt.

What it looks for, in the paths you pass (``src tests`` by default):

``TERMS``
    ``fork``, ``pyloxone`` (so ``PyLoxone`` and ``pyloxone_api`` too),
    ``pyloxone_api``, ``dehli`` (so ``JoDehli`` and "Joachim Dehli"), the
    reference commit ``d266d8e`` and ``custom_components`` (the reference
    project's package directory). Case insensitive, matched anywhere on a line.
``REFERENCE_FILES``
    Every Python file name of the reference tree at the commit WP-R names, so a
    ``helpers.py:392`` or ``colorpickers.py:120`` citation is caught even when no
    project name sits next to it. The list is recorded below and was generated
    with::

        git -C ~/github/PyLoxone ls-tree -r --name-only d266d8e \\
            custom_components/loxone | grep '\\.py$' | xargs -n1 basename | sort -u

    Two deliberate limits, both so the lint does not cry wolf:

    * the citation must carry a line-number signature — ``name.py:``,
      ``name.py 123``, ``name.py#L12`` — because a bare file name in prose is
      not a citation;
    * a reference file name that our own package also uses is skipped
      (``const.py``, ``climate.py``, ``intercom.py``, ``redaction.py``,
      ``__init__.py`` and any other ``src/`` module name found at run time):
      that would flag a self-reference to our own module. A citation spelling
      out the reference project's path is still caught by the
      ``custom_components`` and ``pyloxone_api`` terms.
Paths
    A file or directory whose own name contains a term (a fixture named after
    the reference project) is a *path* hit, because renaming the file is what
    fixes it.

Documents: prose history under ``docs/`` keeps its citations — that audit trail
is why WP-R exists — so ``docs/`` is skipped **except** ``docs/spec/``, which
WP-R R.2 writes from specifications and which must be clean. This tool's own
directories ``scripts/provenance/`` and ``tests/provenance/`` are exempt: they
have to name the terms they hunt, and an invented citation is how the lint is
shown to work. ``docs/provenance/AUDIT.md`` lists those files with their counts,
so the exemption hides nothing.
A line carrying the marker ``provenance-allow`` is skipped, for a mention a
reviewer has agreed to keep (a test of this lint, for instance).

Exit codes: ``0`` clean (or with ``--report-only``), ``1`` at least one hit,
``2`` a usage error (a path that does not exist).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

MODULE = "citations"

#: Substrings that may not appear in shipped code, tests or specifications.
TERMS: tuple[str, ...] = (
    "fork",
    "pyloxone",
    "pyloxone_api",
    "dehli",
    "d266d8e",
    "custom_components",
)

#: Python file names of the reference tree at ``d266d8e`` (command in the docstring).
REFERENCE_FILES: tuple[str, ...] = (
    "__main__.py",
    "alarm_control_panel.py",
    "binary_sensor.py",
    "button.py",
    "climate.py",
    "colorpickers.py",
    "config_flow.py",
    "connection.py",
    "const.py",
    "coordinator.py",
    "cover.py",
    "diagnostics.py",
    "dimmer.py",
    "discover.py",
    "event.py",
    "exceptions.py",
    "fan.py",
    "helpers.py",
    "intercom.py",
    "light.py",
    "lightcontroller.py",
    "loxone_http_client.py",
    "loxone_token.py",
    "media_player.py",
    "message.py",
    "miniserver.py",
    "number.py",
    "redaction.py",
    "scene.py",
    "select.py",
    "sensor.py",
    "switch.py",
    "system_health.py",
    "text.py",
    "websocket_protocol.py",
    "window_monitor.py",
)

#: Names known to collide with ours even before ``src/`` is read: our package
#: uses them too, so ``const.py:12`` in a comment is a self-reference, not a
#: citation. ``__init__.py`` is left out of the reference list entirely.
AMBIGUOUS_FILES: tuple[str, ...] = ("climate.py", "const.py", "intercom.py", "redaction.py")

#: A line with this marker is a mention a reviewer agreed to keep.
IGNORE_MARKER = "provenance-allow"
#: Only this prefix of ``docs/`` must be citation-free (WP-R §3, R.2 output).
SPEC_PREFIX = "docs/spec/"
#: This tool and its tests must name the terms they hunt, so both are exempt:
#: an example citation is how the lint is shown to work. AUDIT.md still lists
#: those files, with their hit counts, so the exemption hides nothing.
SELF_EXEMPT = ("scripts/provenance/", "tests/provenance/")
#: File types that carry citations.
SUFFIXES = frozenset({".py", ".pyi", ".json", ".toml", ".txt", ".md", ".cfg", ".yaml", ".yml"})
SKIP_DIRS = frozenset(
    {".git", ".venv", "venv", "node_modules", ".mypy_cache", ".ruff_cache", ".pytest_cache", "__pycache__"}
)
#: Package directory whose module names may not be flagged as reference citations.
SOURCE_DIR = "src"

TERMS_PATTERN = re.compile("|".join(re.escape(term) for term in TERMS), re.IGNORECASE)


class CitationError(ValueError):
    """A path given to the scanner does not exist."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Hit:
    """One citation: where it is, what matched and how."""

    path: str
    line: int
    term: str
    excerpt: str
    kind: str

    def __str__(self) -> str:
        """Render in the ``path:line`` form reviewers paste into comments."""
        location = self.path if self.kind == "path" else f"{self.path}:{self.line}"
        return f"{location}: {self.kind} hit on {self.term!r}  |  {self.excerpt}"


def own_module_names(source_dir: Path = Path(SOURCE_DIR)) -> frozenset[str]:
    """Return the ``.py`` basenames under *source_dir*, which may never be citations.

    A reference file name that our package also uses cannot be told apart from a
    self-reference, so it is dropped from the file-name pattern. Missing
    directories yield an empty set: the lint still runs with the term list.
    """
    if not source_dir.is_dir():
        return frozenset()
    names: set[str] = set()
    for _, dirnames, filenames in os.walk(source_dir):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        names.update(name for name in filenames if name.endswith(".py"))
    return frozenset(names)


def citation_pattern(excluded: frozenset[str] = frozenset()) -> re.Pattern[str]:
    """Build the ``name.py`` plus line-signature pattern for the reference files.

    *excluded* (typically :func:`own_module_names` plus
    :data:`AMBIGUOUS_FILES`) drops the names our package also uses.
    """
    drop = set(excluded) | set(AMBIGUOUS_FILES) | {"__init__.py"}
    names = [name for name in REFERENCE_FILES if name not in drop]
    if not names:
        return re.compile(r"(?!x)x")
    return re.compile(r"\b(?:" + "|".join(re.escape(name) for name in names) + r")\s*(?::|#L|\d)", re.IGNORECASE)


def is_scanned(path: Path, root: Path | None = None) -> bool:
    """Return True when *path* must be citation-free (see the module docstring)."""
    relative = _relative(path, root).as_posix()
    if _under(relative, SELF_EXEMPT):
        return False
    if _under(relative, (SPEC_PREFIX,)):
        return True
    return not _inside_docs(relative)


def _inside_docs(relative: str) -> bool:
    """Return True for a path inside a ``docs/`` directory (prose keeps history)."""
    return relative.startswith("docs/") or "/docs/" in relative


def _under(text: str, prefixes: Sequence[str]) -> bool:
    """Return True when *text* starts with one of *prefixes*."""
    return any(text.startswith(prefix) for prefix in prefixes)


def _relative(path: Path, root: Path | None = None) -> Path:
    """Return *path* relative to *root* (default: the current directory)."""
    base = (root or Path.cwd()).resolve()
    try:
        return path.resolve().relative_to(base)
    except ValueError:
        return Path(path.as_posix())


def scan_text(text: str, *, path: str, pattern: re.Pattern[str] | None = None) -> list[Hit]:
    """Return every citation hit in *text*; at most one hit per term per line.

    A line carrying ``provenance-allow`` is skipped.
    """
    hits: list[Hit] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if IGNORE_MARKER in line:
            continue
        hits.extend(_line_hits(path, number, line, TERMS_PATTERN, "term"))
        if pattern is not None:
            hits.extend(_line_hits(path, number, line, pattern, "file"))
    return hits


def _line_hits(path: str, number: int, line: str, pattern: re.Pattern[str], kind: str) -> list[Hit]:
    """Return one hit per distinct match of *pattern* on one line."""
    hits: list[Hit] = []
    seen: set[str] = set()
    for match in pattern.finditer(line):
        term = match.group(0).lower()
        if term in seen:
            continue
        seen.add(term)
        hits.append(Hit(path=path, line=number, term=term, excerpt=line.strip()[:160], kind=kind))
    return hits


def scan_files(paths: Sequence[Path], *, root: Path | None = None, source_dir: Path = Path(SOURCE_DIR)) -> list[Hit]:
    """Return the line hits of every scanned text file under *paths*.

    Files that are not valid UTF-8 (a compiled fixture, a ``.pyc``) are skipped:
    a citation has to be readable to be fixed.
    """
    pattern = citation_pattern(own_module_names(source_dir))
    hits: list[Hit] = []
    for path in _walk(paths):
        if not is_scanned(path, root=root):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        hits.extend(scan_text(text, path=_relative(path, root).as_posix(), pattern=pattern))
    return hits


def scan_path_citations(paths: Sequence[Path], *, root: Path | None = None) -> list[Hit]:
    """Return path hits: a file or directory whose own name contains a term."""
    hits: list[Hit] = []
    for path in _walk(paths):
        if not is_scanned(path, root=root):
            continue
        for part in _relative(path, root).parts:
            match = TERMS_PATTERN.search(part)
            if match:
                hits.append(
                    Hit(
                        path=_relative(path, root).as_posix(),
                        line=0,
                        term=match.group(0).lower(),
                        excerpt=part,
                        kind="path",
                    )
                )
                break
    return hits


def _walk(paths: Sequence[Path]) -> list[Path]:
    """Return the candidate files under *paths*, sorted.

    Raises :class:`CitationError` for a path that does not exist at all.
    """
    found: list[Path] = []
    for path in paths:
        if not path.exists():
            message = f"{path} does not exist"
            raise CitationError(message)
        if path.is_file():
            found.append(path)
            continue
        for dirpath, dirnames, filenames in os.walk(path):
            dirnames[:] = sorted(name for name in dirnames if name not in SKIP_DIRS)
            found.extend(Path(dirpath) / name for name in sorted(filenames) if Path(name).suffix in SUFFIXES)
    return sorted(set(found))


def format_hits(hits: Sequence[Hit]) -> str:
    """Render hits as one line each, in path then line order."""
    if not hits:
        return "no citations found"
    return "\n".join(str(hit) for hit in _ordered(hits))


def hits_to_json(hits: Sequence[Hit]) -> dict[str, object]:
    """Return the machine-readable report for ``--json`` and ``AUDIT.md``."""
    return {
        "tool": MODULE,
        "terms": list(TERMS),
        "reference_files": list(REFERENCE_FILES),
        "hits": [
            {"path": hit.path, "line": hit.line, "term": hit.term, "kind": hit.kind, "excerpt": hit.excerpt}
            for hit in _ordered(hits)
        ],
    }


def _ordered(hits: Sequence[Hit]) -> list[Hit]:
    """Return *hits* in path, line and term order."""
    return sorted(hits, key=lambda hit: (hit.path, hit.line, hit.term))


def limit_per_file(hits: Sequence[Hit], *, limit: int) -> list[Hit]:
    """Return at most *limit* hits per file, so one loud file cannot hide another."""
    counts: dict[str, int] = {}
    kept: list[Hit] = []
    for hit in _ordered(hits):
        if counts.get(hit.path, 0) >= limit:
            continue
        counts[hit.path] = counts.get(hit.path, 0) + 1
        kept.append(hit)
    return kept


def main(argv: Sequence[str] | None = None) -> int:
    """Scan the given paths for reference-project citations; see the module docstring."""
    parser = argparse.ArgumentParser(description="Citation lint for the provenance gate (WP-R).")
    parser.add_argument(
        "paths", nargs="*", default=["src", "tests"], help="files or directories to scan (default: src tests)"
    )
    parser.add_argument(
        "--root", default=None, help="report paths relative to this directory (default: the current directory)"
    )
    parser.add_argument(
        "--json", dest="json_out", default=None, metavar="PATH", help="also write the machine-readable report here"
    )
    parser.add_argument("--all", action="store_true", help="print every hit instead of ten per file")
    parser.add_argument(
        "--list-reference-files", action="store_true", help="print the reference file-name list and exit"
    )
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="exit 0 even when there are hits (a report job); without this a hit exits 1",
    )
    args = parser.parse_args(argv)
    if args.list_reference_files:
        print("\n".join(REFERENCE_FILES))
        return 0

    root = Path(args.root) if args.root else None
    paths = [Path(text) for text in args.paths]
    try:
        hits = [*scan_files(paths, root=root), *scan_path_citations(paths, root=root)]
    except CitationError as exc:
        print(f"{MODULE}: error: {exc}", file=sys.stderr)
        return 2

    print(
        f"{MODULE}: {len(hits)} hit(s) in {len({hit.path for hit in hits})} file(s) "
        f"under {', '.join(args.paths) or '-'}"
    )
    shown = _ordered(hits) if args.all else limit_per_file(hits, limit=10)
    print(format_hits(shown))
    if len(shown) < len(hits):
        print(f"... {len(hits) - len(shown)} more hit(s); re-run with --all")
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(hits_to_json(hits), indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(f"json report written to {args.json_out}")
    return 0 if args.report_only or not hits else 1


if __name__ == "__main__":
    sys.exit(main())
