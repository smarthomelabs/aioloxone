#!/usr/bin/env python3
r"""Provenance gate: the public interface an R.3 lane must keep, in git.

WP-R R.3 tells a lane to capture each module's public interface with ``stubgen``
before deleting the body, and RUN-R.3 calls that interface *binding* (CG-5:
every public signature, dataclass field and name stays). Until now that capture
lived in ``.r3-stubs/``, which is git-ignored scratch: nothing in the repository
said what the interface was, so nothing could check it (finding L-10).

This script writes the capture into ``docs/provenance/interface/``, mirroring the
package tree, so the snapshot is reviewable, diffable and reachable by
``interface_check.py`` and by ``similarity.py --mask-interface``.

What a snapshot is: the ``stubgen`` output for one module — public signatures
only, with no bodies, no docstrings and no private names. **It is interface, not
behaviour**: it says which names exist and what they take and return. It is not a
specification and never a source of logic; the bodies come from ``docs/spec/``.

Usage::

    uv run python scripts/provenance/interface_snapshot.py --write   # regenerate
    uv run python scripts/provenance/interface_snapshot.py --check   # drift? exit 1

Exit codes: ``0`` written, or checked and current, ``1`` checked and stale,
``2`` a usage or generation error.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

MODULE = "interface_snapshot"

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INTERFACE_DIR = REPO_ROOT / "docs" / "provenance" / "interface"
PACKAGE_ROOT = Path("src")

#: Directories whose modules no R.3 lane rebuilds: ``transport`` is A.6/A.7 and
#: ``cli`` is A.15, both written after R.1 under the clean-room rules, so there
#: is no derived interface to preserve and nothing to keep them from.
NOT_A_LANE = ("transport", "cli")

#: Files a lane owns the interface of without being a package directory.
LANE_ROOT_MODULES = ("__init__.py", "contract.py", "errors.py")


class SnapshotError(ValueError):
    """The interface could not be generated or compared."""


def lane_modules(root: Path = REPO_ROOT) -> tuple[str, ...]:
    """Return the ``src/``-relative module paths RUN-R.3's lane table rebuilds.

    That is every module of ``aioloxone``, its ``protocol``, ``structure``,
    ``testing`` and ``controls`` packages, plus the top-level contract files —
    minus ``transport/`` and ``cli/``, which no lane rebuilds. Sorted, so a
    regenerated snapshot is byte-stable.
    """
    package = root / PACKAGE_ROOT / "aioloxone"
    if not package.is_dir():
        message = f"{package} is not a package directory"
        raise SnapshotError(message)
    found: list[str] = []
    for path in sorted(package.rglob("*.py")):
        relative = path.relative_to(package)
        if relative.parts[0] in NOT_A_LANE:
            continue
        if relative.parts[0] == "__init__.py" and len(relative.parts) > 1:
            continue
        found.append(path.relative_to(root / PACKAGE_ROOT).as_posix())
    for name in LANE_ROOT_MODULES:
        candidate = package / name
        if candidate.is_file() and f"aioloxone/{name}" not in found:
            found.append(f"aioloxone/{name}")
    return tuple(sorted(set(found)))


def generate_stubs(modules: Sequence[str], output: Path, *, root: Path = REPO_ROOT) -> None:
    """Write one ``.pyi`` per module under *output*, mirroring the package tree.

    Runs the same ``stubgen`` the lane runs (``uv run stubgen``), so the
    snapshot is exactly what R.3 Step 1 would have captured. Never reads a
    reference repository: the inputs are this repository's own files.

    Raises :class:`SnapshotError` when stubgen fails or writes nothing.
    """
    if not modules:
        message = "no modules to snapshot"
        raise SnapshotError(message)
    output.mkdir(parents=True, exist_ok=True)
    command = ["stubgen", "-q", "-o", str(output), *(str(PACKAGE_ROOT / module) for module in modules)]
    try:
        subprocess.run(command, cwd=root, check=True, capture_output=True)  # noqa: S603 - fixed argv, stubgen from the project env, read-only over src/
    except (subprocess.CalledProcessError, OSError) as exc:
        detail = getattr(exc, "stderr", b"") or b""
        message = f"stubgen failed: {exc} {detail.decode('utf-8', 'replace')[:400]}"
        raise SnapshotError(message) from exc
    if not any(output.rglob("*.pyi")):
        message = "stubgen produced no .pyi file"
        raise SnapshotError(message)


def render_snapshot(modules: Sequence[str], output: Path, *, command: str) -> list[Path]:
    """Generate stubs into *output* and return the files written, sorted."""
    generate_stubs(modules, output)
    del command  # recorded in README.md, not in each .pyi: the files stay stubgen output
    return sorted(output.rglob("*.pyi"))


def readme_text(modules: Sequence[str], *, revision: str, command: str) -> str:
    """Return ``README.md`` for the snapshot tree: what it is and how it was made."""
    lines = [
        "# Interface snapshot (pre-R.3)",
        "",
        "One `.pyi` per module that a WP-R R.3 lane rebuilds — the public",
        "interface that RUN-R.3 and CG-5 make binding, captured before any body",
        "is deleted and kept here instead of in git-ignored scratch (finding",
        "L-10).",
        "",
        "**This is interface only.** It lists which names exist, what they take,",
        "and what they return. It carries no bodies, no docstrings and no",
        "private names, and it is not a specification: the behaviour comes from",
        "`docs/spec/`. Read it to know what must not be renamed or removed —",
        "`python scripts/provenance/interface_check.py <module>` checks a",
        "rebuilt module against it, and `similarity.py --mask-interface` uses it",
        "to hide these same signatures from the pre-rewrite scan so keeping the",
        "interface is not mistaken for copying the body (finding L-1).",
        "",
        "## How it was generated",
        "",
        f"Commit `{revision}` (the pre-R.3 tree), from the repository root:",
        "",
        "```",
        command,
        "```",
        "",
        "`stubgen` output, unedited, one file per module. Regenerate it only",
        "when a contract ruling changes a public signature; the diff of that",
        "regeneration is the review of the ruling.",
        "",
        "## Modules",
        "",
    ]
    lines += [f"- `{module}`" for module in modules]
    lines += [
        "",
        "`transport/` and `cli/` are absent on purpose: no R.3 lane rebuilds",
        "them (they arrive in A.6/A.7 and A.15, written under the clean-room",
        "rules), so there is no derived interface to preserve there.",
        "",
    ]
    return "\n".join(lines)


def head_revision(root: Path = REPO_ROOT) -> str:
    """Return the current commit, or ``working tree`` outside a repository."""
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, read-only
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],  # noqa: S607 - git from PATH
            check=True,
            capture_output=True,
        )
    except (subprocess.CalledProcessError, OSError):
        return "working tree"
    return completed.stdout.decode("utf-8", "replace").strip() or "working tree"


def check(interface_dir: Path, modules: Sequence[str], *, root: Path = REPO_ROOT) -> list[str]:
    """Return a line per snapshot that no longer matches a fresh stubgen run."""
    fresh = Path(tempfile.mkdtemp(prefix="aioloxone-interface-"))
    try:
        generate_stubs(modules, fresh, root=root)
        problems: list[str] = []
        produced = {path.relative_to(fresh).as_posix(): path for path in fresh.rglob("*.pyi")}
        recorded = {path.relative_to(interface_dir).as_posix(): path for path in interface_dir.rglob("*.pyi")}
        for name in sorted(set(produced) | set(recorded)):
            if name not in recorded:
                problems.append(f"{name}: not in the snapshot (regenerate with --write)")
            elif name not in produced:
                problems.append(f"{name}: in the snapshot but stubgen produced nothing")
            elif produced[name].read_text(encoding="utf-8") != recorded[name].read_text(encoding="utf-8"):
                problems.append(f"{name}: interface changed since the snapshot")
        return problems
    finally:
        shutil.rmtree(fresh, ignore_errors=True)


def write(interface_dir: Path, modules: Sequence[str], *, root: Path = REPO_ROOT) -> int:
    """Regenerate every snapshot plus ``README.md``; return the file count."""
    temporary = Path(tempfile.mkdtemp(prefix="aioloxone-interface-"))
    try:
        generate_stubs(modules, temporary, root=root)
        written = 0
        for path in sorted(temporary.rglob("*.pyi")):
            target = interface_dir / path.relative_to(temporary)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
            written += 1
        command = "uv run python scripts/provenance/interface_snapshot.py --write"
        (interface_dir / "README.md").write_text(
            readme_text(modules, revision=head_revision(root), command=command), encoding="utf-8"
        )
        return written
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def _do_check(interface_dir: Path, modules: Sequence[str]) -> int:
    """Compare the snapshot with a fresh stubgen run; return the process exit code."""
    try:
        if not interface_dir.is_dir():
            message = f"{interface_dir} does not exist: run --write first"
            raise SnapshotError(message)  # noqa: TRY301
        problems = check(interface_dir, modules)
    except SnapshotError as exc:
        print(f"{MODULE}: error: {exc}", file=sys.stderr)
        return 2
    if problems:
        print(f"{MODULE}: {len(problems)} stale entr{'y' if len(problems) == 1 else 'ies'}:")
        print("\n".join(f"  {line}" for line in problems))
        return 1
    print(f"{interface_dir}: {len(modules)} module(s), snapshot current")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Write or verify the interface snapshot; see the module docstring."""
    parser = argparse.ArgumentParser(description="Interface snapshot for the provenance gate (WP-R F.1).")
    parser.add_argument("--interface-dir", type=Path, default=DEFAULT_INTERFACE_DIR, help="snapshot directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="regenerate every snapshot plus README.md")
    mode.add_argument("--check", action="store_true", help="compare the snapshot with a fresh stubgen run")
    parser.add_argument("--list", action="store_true", help="print the modules the snapshot covers and exit")
    args = parser.parse_args(argv)

    try:
        modules = lane_modules()
    except SnapshotError as exc:
        print(f"{MODULE}: error: {exc}", file=sys.stderr)
        return 2

    if args.list:
        print("\n".join(modules))
        return 0
    if not (args.write or args.check):
        print(f"{MODULE}: error: pass --write or --check", file=sys.stderr)
        return 2
    if args.check:
        return _do_check(args.interface_dir, modules)

    try:
        count = write(args.interface_dir, modules)
    except SnapshotError as exc:
        print(f"{MODULE}: error: {exc}", file=sys.stderr)
        return 2

    print(f"{args.interface_dir}: {count} snapshot(s) for {len(modules)} module(s) + README.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
