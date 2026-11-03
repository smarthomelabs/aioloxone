#!/usr/bin/env python3
r"""Provenance gate: check a rebuilt module against the interface snapshot.

WP-R R.3 lanes must keep the public interface of every module they rebuild —
CG-5: every public signature, dataclass field and name stays (RUN-R.3 Step 1).
The snapshot under ``docs/provenance/interface/`` records that interface
(``interface_snapshot.py``); this script is the check that was missing
(finding L-10): regenerate the stubs for the given modules and compare them
with the snapshot.

A removed or changed public name, signature, dataclass field or base class is
a contract break: exit 1. Additions are reported but do not fail — a lane may
add names, CG-5 only forbids losing them. Imports are not compared: stubgen
moves them around freely and they are not surface.

Usage::

    uv run python scripts/provenance/interface_check.py src/aioloxone/contract.py \
        src/aioloxone/protocol                      # a directory scans all its modules
    uv run python scripts/provenance/interface_check.py --json report.json src/aioloxone

Exit codes: ``0`` every checked module keeps its interface (additions noted),
``1`` at least one module dropped or changed something public, ``2`` a usage
or generation error.
"""

from __future__ import annotations

import argparse
import ast
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

MODULE = "interface_check"

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INTERFACE_DIR = REPO_ROOT / "docs" / "provenance" / "interface"


class CheckError(ValueError):
    """A module could not be generated, parsed or mapped to a snapshot."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ModuleVerdict:
    """The comparison result for one module: what broke, what was added."""

    module: str
    ok: bool
    problems: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    @property
    def status(self) -> str:
        """Return ``drift``, ``added`` or ``ok`` for reports."""
        if not self.ok:
            return "drift"
        return "added" if self.notes else "ok"


def snapshot_key(path: Path) -> str:
    """Return the snapshot-relative key for a source path, e.g. ``aioloxone/errors.py``.

    Raises :class:`CheckError` when the path does not live under an
    ``aioloxone`` package (there is nothing to compare it with then).
    """
    parts = path.parts
    if "aioloxone" not in parts:
        message = f"{path} is not under an aioloxone package, so no snapshot can cover it"
        raise CheckError(message)
    index = len(parts) - 1 - parts[::-1].index("aioloxone")
    return Path(*parts[index:]).as_posix()


def lane_files(paths: Sequence[Path], *, interface_dir: Path) -> list[str]:
    """Return the snapshot keys to check for *paths*: files, or modules under directories.

    A directory additionally pulls in every snapshot key below it, so a module
    the lane deleted is checked too — deleting a public module is exactly the
    interface break this script must catch.
    """
    keys: set[str] = set()
    for path in paths:
        if path.is_file():
            keys.add(snapshot_key(path))
            continue
        if not path.is_dir():
            message = f"{path} is neither a file nor a directory"
            raise CheckError(message)
        prefix = snapshot_key(path) + "/"
        for module in sorted(path.rglob("*.py")):
            keys.add(snapshot_key(module))
        for stub in sorted(interface_dir.rglob("*.pyi")):
            key = stub.relative_to(interface_dir).with_suffix(".py").as_posix()
            if key.startswith(prefix):
                keys.add(key)
    return sorted(keys)


def generate_stubs(keys: Sequence[str], output: Path, *, root: Path = REPO_ROOT) -> None:
    """Write one fresh ``.pyi`` per key under *output* with the lane's own ``stubgen``.

    Only this repository's files are read; the reference repository is never
    touched. Raises :class:`CheckError` when stubgen fails.
    """
    if not keys:
        return
    output.mkdir(parents=True, exist_ok=True)
    sources = [str(Path("src") / key) for key in keys]
    command = ["stubgen", "-q", "-o", str(output), *sources]
    try:
        subprocess.run(command, cwd=root, check=True, capture_output=True)  # noqa: S603 - fixed argv, stubgen from the project env, read-only over src/
    except (subprocess.CalledProcessError, OSError) as exc:
        detail = getattr(exc, "stderr", b"") or b""
        message = f"stubgen failed: {exc} {detail.decode('utf-8', 'replace')[:400]}"
        raise CheckError(message) from exc


def interface_map(source: str) -> dict[str, str]:
    """Return the public names a stub declares, mapped to canonical statement text.

    Each module-level ``def``, ``class``, assignment, annotated declaration or
    ``type`` alias contributes every name it binds, keyed to the ``ast.unparse``
    of the whole statement — formatting- and quote-insensitive, so only real
    signature, field, base and member changes show up as differences. Imports
    are skipped on purpose. Raises :class:`CheckError` when the stub does not
    parse.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        message = f"cannot parse stub: {exc}"
        raise CheckError(message) from exc
    out: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        text = ast.unparse(node)
        for name in _bound_names(node):
            out[name] = text
    return out


def _bound_names(node: ast.stmt) -> list[str]:
    """Return the public names one module-level statement binds."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.TypeAlias) and isinstance(node.name, ast.Name):
        return [node.name.id]
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return [target.id for target in targets if isinstance(target, ast.Name) and not target.id.startswith("_")]
    return []


def all_names(source: str) -> frozenset[str] | None:
    """Return the ``__all__`` membership of a stub, or ``None`` when it has none.

    Membership, not order: a lane that reorders ``__all__`` keeps the public
    surface, one that drops a name does not.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        message = f"cannot parse stub: {exc}"
        raise CheckError(message) from exc
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets)
            and isinstance(node.value, (ast.List, ast.Tuple))
        ):
            return frozenset(
                element.value
                for element in node.value.elts
                if isinstance(element, ast.Constant) and isinstance(element.value, str)
            )
    return None


def compare(key: str, *, snapshot_text: str | None, fresh_text: str | None) -> ModuleVerdict:
    """Compare one module's fresh stub with its snapshot; never consults the disk."""
    if snapshot_text is None:
        if fresh_text is None:
            return ModuleVerdict(module=key, ok=True, notes=("nothing to check: no snapshot, no module",))
        return ModuleVerdict(module=key, ok=True, notes=("new module: no snapshot yet (addition)",))
    if fresh_text is None:
        return ModuleVerdict(module=key, ok=False, problems=(f"removed module: {key} is gone from src/",))
    problems, notes = _diff(snapshot=snapshot_text, fresh=fresh_text)
    return ModuleVerdict(module=key, ok=not problems, problems=tuple(problems), notes=tuple(notes))


def _diff(snapshot: str, fresh: str) -> tuple[list[str], list[str]]:
    """Return ``(problems, notes)`` between snapshot stub and fresh stub."""
    old, new = interface_map(snapshot), interface_map(fresh)
    problems: list[str] = []
    notes: list[str] = []
    for name in sorted(old):
        if name not in new:
            problems.append(f"removed public name: {name}")
        elif new[name] != old[name]:
            problems.append(f"changed: {name}\n    was {old[name]}\n    now {new[name]}")
    notes.extend(f"added: {name}" for name in sorted(new) if name not in old)
    problems.extend(_diff_all(snapshot, fresh))
    return problems, notes


def _diff_all(snapshot: str, fresh: str) -> list[str]:
    """Report ``__all__`` drops as problems; additions are notes, not failures."""
    old, new = all_names(snapshot), all_names(fresh)
    if old is None or new is None:
        return []
    dropped = sorted(old - new)
    if dropped:
        return [f"removed from __all__: {', '.join(dropped)}"]
    return []


def check_modules(keys: Sequence[str], *, interface_dir: Path, root: Path = REPO_ROOT) -> list[ModuleVerdict]:
    """Regenerate stubs for *keys* and compare each with its snapshot."""
    temporary = Path(tempfile.mkdtemp(prefix="aioloxone-interface-check-"))
    try:
        missing_sources = [key for key in keys if not (root / "src" / key).is_file()]
        generate_stubs([key for key in keys if key not in missing_sources], temporary, root=root)
        fresh = {path.relative_to(temporary).with_suffix(".py").as_posix(): path for path in temporary.rglob("*.pyi")}
        verdicts: list[ModuleVerdict] = []
        for key in keys:
            stub_path = interface_dir / Path(key).with_suffix(".pyi")
            snapshot_text = stub_path.read_text(encoding="utf-8") if stub_path.is_file() else None
            fresh_path = fresh.get(key)
            fresh_text = fresh_path.read_text(encoding="utf-8") if fresh_path is not None else None
            if snapshot_text is not None and fresh_text is None and key not in missing_sources:
                fresh_text = ""  # stubgen produced nothing for an existing file: an empty interface
            verdicts.append(compare(key, snapshot_text=snapshot_text, fresh_text=fresh_text))
        return verdicts
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def render(verdicts: Sequence[ModuleVerdict]) -> str:
    """Return the human-readable report lines."""
    lines: list[str] = []
    for verdict in verdicts:
        if verdict.status == "ok":
            lines.append(f"ok {verdict.module}")
            continue
        lines.append(f"{verdict.status.upper()} {verdict.module}")
        lines.extend(f"    {problem}" for problem in verdict.problems)
        lines.extend(f"    note: {note}" for note in verdict.notes)
    return "\n".join(lines)


def as_json(verdicts: Sequence[ModuleVerdict]) -> str:
    """Return the machine-readable report."""
    payload = {
        "modules": [
            {
                "module": verdict.module,
                "status": verdict.status,
                "problems": list(verdict.problems),
                "notes": list(verdict.notes),
            }
            for verdict in verdicts
        ],
        "drift": sum(1 for verdict in verdicts if not verdict.ok),
    }
    return json.dumps(payload, indent=1)


def main(argv: Sequence[str] | None = None) -> int:
    """Check rebuilt modules against the interface snapshot; see the module docstring."""
    parser = argparse.ArgumentParser(description=MODULE + ": interface check for the provenance gate (WP-R F.1).")
    parser.add_argument("--interface-dir", type=Path, default=DEFAULT_INTERFACE_DIR, help="snapshot directory")
    parser.add_argument("--json", type=Path, default=None, metavar="PATH", help="write the report here too")
    parser.add_argument("paths", nargs="+", type=Path, help="module files or directories to check")
    args = parser.parse_args(argv)

    try:
        keys = lane_files(args.paths, interface_dir=args.interface_dir)
        verdicts = check_modules(keys, interface_dir=args.interface_dir, root=REPO_ROOT)
    except CheckError as exc:
        print(f"{MODULE}: error: {exc}", file=sys.stderr)
        return 2

    print(render(verdicts))
    if args.json is not None:
        args.json.write_text(as_json(verdicts), encoding="utf-8")
    drift = [verdict for verdict in verdicts if not verdict.ok]
    if drift:
        print(f"{MODULE}: {len(drift)} module(s) broke the interface contract (CG-5)")
        return 1
    added = sum(1 for verdict in verdicts if verdict.notes)
    print(f"{MODULE}: {len(keys)} module(s) keep their interface" + (f", {added} with additions" if added else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
