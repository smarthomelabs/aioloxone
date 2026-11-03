#!/usr/bin/env python3
r"""Release-content gate: the sdist and the wheel carry a library, nothing else.

Finding L-16: ``pyproject.toml`` used to build the sdist as "everything in the
working tree except ``legacy/``", so it shipped the rework paperwork, the owner
patches, the guard scripts, the CI workflows, the agent configuration and a
fixture the provenance audit classifies as Ported. An explicit ``include`` list
in ``[tool.hatch.build.targets.sdist]`` fixes the build; this script is the
*check*, so the next person who reaches for ``exclude = ["/legacy"]`` gets a red
gate instead of a surprise on PyPI.

It reads the built artefacts (``uv build``) and rejects an archive that carries:

``FORBIDDEN_PREFIXES``
    A directory that belongs to this repository's process, not to a library
    user: the rework paperwork, the provenance evidence, the owner patches, the
    agent configuration, the guards, the CI workflows, the imported ``legacy/``
    history and the gate's own corpus under ``tests/provenance/golden``.
``FORBIDDEN_TERMS``
    A name the citation lint treats as a *path* hit (``scripts/provenance/
    citations.py``: "a file or directory whose own name contains a term … is a
    hit, because renaming the file is what fixes it"). ``tests/test_package.py``
    asserts this stays equal to ``citations.TERMS``, so the two cannot drift.

It always prints what it found — a count per top-level entry plus the offending
paths — because "list sdist and wheel, fail on X" is only useful in a CI log.

Usage::

    uv build
    uv run python scripts/check_package_contents.py [dist]

Exit codes: ``0`` clean, ``1`` a forbidden path is inside, ``2`` a usage error
(no dist directory, no sdist or wheel in it, an archive that does not open).
"""

from __future__ import annotations

import argparse
import sys
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

#: The sdist and the wheel are named after the distribution, not the import name.
SDIST_GLOB = "aioloxone-*.tar.gz"
WHEEL_GLOB = "aioloxone-*.whl"

#: Repository-process directories that must not reach an archive. Compared
#: against the path *inside* the archive, root directory stripped, so
#: ``aioloxone-0.0.1/docs/rework/x.md`` is checked as ``docs/rework/x.md``.
FORBIDDEN_PREFIXES: tuple[str, ...] = (
    "docs/rework",
    "docs/provenance",
    ".claude",
    ".gemini",
    ".opencode",
    ".github",
    "scripts/guard",
    "legacy",
    "tests/provenance/golden",
)

#: Mirrors ``scripts/provenance/citations.py::TERMS``; pinned by a test.
FORBIDDEN_TERMS: tuple[str, ...] = (
    "fork",
    "pyloxone",
    "pyloxone_api",
    "dehli",
    "d266d8e",
    "custom_components",
)

#: An offender list longer than this is truncated in the log: a build that
#: ships hundreds of repository files does not need every path printed.
MAX_REPORTED_OFFENDERS = 40

#: Paths still allowed, with the condition that removes them. One entry, one
#: reason: ``tests/fixtures/structure/fork-synthetic.json`` is classified
#: **Ported** by ``docs/provenance/AUDIT.md`` and its file name is itself a
#: citation-lint path hit. It is deleted by the wave-0 `fixtures` lane of
#: ``docs/rework/queue/RUN-R.3.md``, which re-authors it as
#: ``tests/fixtures/structure/synthetic-house.json``; until that merge the
#: content gate would otherwise be red on every push for a file this package
#: must not touch. Anything *new* that matches still fails, and
#: ``tests/test_package.py`` asserts this stays a one-entry list, so the
#: exception cannot quietly grow.
ALLOWED_UNTIL_R3: dict[str, str] = {
    "tests/fixtures/structure/fork-synthetic.json": "deleted by RUN-R.3 wave 0 (fixtures lane); AUDIT.md: Ported",
}


class ArchiveError(ValueError):
    """An artefact could not be opened or has no members."""


def archive_members(archive: Path) -> list[str]:
    """Return the paths inside *archive*, relative to its root directory.

    Raises :class:`ArchiveError` when the file is neither a tarball nor a zip.
    """
    name = archive.name
    try:
        if name.endswith(".tar.gz"):
            with tarfile.open(archive) as tar:
                members = [member.name for member in tar.getmembers()]
            return [strip_root(member, name.removesuffix(".tar.gz")) for member in members]
        if name.endswith(".whl"):
            with zipfile.ZipFile(archive) as archive_zip:
                return list(archive_zip.namelist())
    except (OSError, tarfile.TarError, zipfile.BadZipFile) as exc:
        message = f"cannot read {archive}: {exc}"
        raise ArchiveError(message) from exc
    message = f"{archive}: not a .tar.gz or a .whl"
    raise ArchiveError(message)


def strip_root(path: str, root: str) -> str:
    """Return *path* without the archive's top-level directory.

    An sdist wraps everything in ``<name>-<version>/``; the forbidden prefixes
    are written the way a developer writes them in the repository, so the wrap
    is removed before comparing. A path that is the root itself, or outside it,
    is returned unchanged.
    """
    prefix = f"{root}/"
    if path.startswith(prefix):
        return path[len(prefix) :]
    return path


def is_forbidden(path: str) -> str | None:
    """Return why *path* may not ship, or ``None`` when it may."""
    for prefix in FORBIDDEN_PREFIXES:
        if path == prefix or path.startswith(f"{prefix}/"):
            return f"under {prefix}/"
    for term in FORBIDDEN_TERMS:
        if any(term in component.lower() for component in path.split("/") if component):
            return f"name contains {term!r}"
    return None


def offending(archive: Path) -> list[str]:
    """Return the shipped paths of *archive* that must not ship.

    A path in :data:`ALLOWED_UNTIL_R3` is not an offender; :func:`allowed`
    reports it instead, so the exception is printed rather than silent.
    """
    found: list[str] = []
    for path in archive_members(archive):
        if not path or path.endswith("/") or path in ALLOWED_UNTIL_R3:
            continue
        if is_forbidden(path) is not None:
            found.append(path)
    return found


def allowed(archive: Path) -> list[str]:
    """Return the shipped paths of *archive* that the temporary exception covers."""
    return [path for path in archive_members(archive) if path in ALLOWED_UNTIL_R3]


def summary(archive: Path) -> str:
    """Return a one-line listing of *archive*: total plus a count per top level."""
    paths = [path for path in archive_members(archive) if path and not path.endswith("/")]
    counts: dict[str, int] = {}
    for path in paths:
        top = path.split("/", 1)[0]
        counts[top] = counts.get(top, 0) + 1
    listing = " ".join(f"{top}={count}" for top, count in sorted(counts.items()))
    return f"{archive.name}: {len(paths)} files  {listing}"


@dataclass(frozen=True, slots=True, kw_only=True)
class Report:
    """What the artefacts in one dist directory hold: the listing, the offenders."""

    listing: tuple[str, ...]
    offenders: tuple[str, ...]
    exceptions: tuple[str, ...]


def check(dist: Path) -> Report:
    """Scan every artefact in *dist* and return one :class:`Report`.

    Raises :class:`ArchiveError` when *dist* holds no sdist or no wheel: an
    empty listing proves nothing, which is the failure mode this gate exists to
    catch (L-16 was found by reading the sdist, L-7 by reading a CI log).
    """
    sdists = sorted(dist.glob(SDIST_GLOB))
    wheels = sorted(dist.glob(WHEEL_GLOB))
    if not sdists:
        message = f"no {SDIST_GLOB} in {dist}: build it first (uv build)"
        raise ArchiveError(message)
    if not wheels:
        message = f"no {WHEEL_GLOB} in {dist}: an sdist alone cannot prove the wheel is clean"
        raise ArchiveError(message)
    archives = [*sdists, *wheels]
    return Report(
        listing=tuple(summary(archive) for archive in archives),
        offenders=tuple(f"{archive.name}: {path}" for archive in archives for path in offending(archive)),
        exceptions=tuple(f"{archive.name}: {path}" for archive in archives for path in allowed(archive)),
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Print the listing, report the offenders, exit 1 when there are any."""
    parser = argparse.ArgumentParser(
        prog="check_package_contents.py",
        description="Fail if the built sdist or wheel carries repository-process files (finding L-16).",
    )
    parser.add_argument("dist", nargs="?", default="dist", type=Path, help="directory holding uv build's output")
    args = parser.parse_args(argv)

    dist: Path = args.dist
    if not dist.is_dir():
        print(f"check_package_contents: {dist} is not a directory", file=sys.stderr)
        return 2
    try:
        report = check(dist)
    except ArchiveError as exc:
        print(f"check_package_contents: {exc}", file=sys.stderr)
        return 2

    for line in report.listing:
        print(line)
    for path in report.exceptions:
        reason = ALLOWED_UNTIL_R3[path.split(": ", 1)[1]]
        print(f"  allowed, for now: {path}  ({reason})")
    if report.offenders:
        print()
        print("check_package_contents: the release must not ship these paths (finding L-16):")
        for path in report.offenders[:MAX_REPORTED_OFFENDERS]:
            print(f"  {path}")
        if len(report.offenders) > MAX_REPORTED_OFFENDERS:
            print(f"  … and {len(report.offenders) - MAX_REPORTED_OFFENDERS} more")
        return 1
    print()
    print("check_package_contents: no repository-process paths in the sdist or the wheel")
    return 0


if __name__ == "__main__":
    sys.exit(main())
