"""Shared helper for the WP-H.5 meta tests.

The WP-H.5 guard changes are protected (``scripts/guard/``, ``.claude/``,
``.opencode/``) and are delivered only as the attachment
``docs/provenance/proposed-patches/22-guard-defence-in-depth.patch``. Like the
WP-H.2 ``materialize_patch20`` helper, these tests exercise the shipped
artefact, not a drifting copy: the attachment is applied into a scratch tree
extracted from ``HEAD`` with its documented chain (17 → 20 → 21 → 24 → 22) and
the tests run against that. Once the chain is merged the tree itself answers,
and the same fixture serves.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
from pathlib import Path

#: The attachment these tests pin.
ATTACHMENT = "docs/provenance/proposed-patches/22-guard-defence-in-depth.patch"

#: The apply order the WP-H.5 report documents: patch 22 needs 17+20+21+24
#: applied first (its hunks carry their bytes as context).
PATCH_CHAIN: tuple[str, ...] = (
    "docs/provenance/owner-patches/17-r3-window-mcp-and-sandbox.patch",
    "docs/provenance/proposed-patches/20-r3-lane-repository-sandbox.patch",
    "docs/provenance/proposed-patches/21-r3-false-positives.patch",
    "docs/provenance/proposed-patches/24-r3-dispatch-lane-verification.patch",
    ATTACHMENT,
)

#: Relative paths copied out of an already-patched tree.
MATERIALIZED_PATHS: tuple[str, ...] = (
    ".claude/settings.json",
    ".opencode/plugins/guard.ts",
    "docs/provenance/owner-patches/guard-clean-room-cases.sh",
    "docs/provenance/owner-patches/guard-push-cases.sh",
    "docs/provenance/owner-patches/protected-files-cases.sh",
)


def isolated_env() -> dict[str, str]:
    """Environment with the ambient repository's GIT_* pointers removed, so
    git never answers about the repository the tests run inside."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def _extract_head(repo_root: Path, dest: Path) -> None:
    archive = dest / "head.tar"
    subprocess.run(
        ["git", "archive", "--output", str(archive), "HEAD"],  # noqa: S607
        cwd=repo_root,
        check=True,
        env=isolated_env(),
    )
    with tarfile.open(archive) as tar:
        tar.extractall(dest, filter="data")
    archive.unlink()


def _apply(patch_dir: Path, patch_rel: str) -> None:
    proc = subprocess.run(
        ["git", "apply", patch_rel],  # noqa: S607
        cwd=patch_dir,
        capture_output=True,
        text=True,
        check=False,
        env=isolated_env(),
    )
    assert proc.returncode == 0, f"git apply {patch_rel} failed: {proc.stderr}"


def _copy_into(repo_root: Path, dest: Path) -> None:
    shutil.copytree(repo_root / "scripts" / "guard", dest / "scripts" / "guard", symlinks=True)
    for rel in MATERIALIZED_PATHS:
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo_root / rel, target)


def materialize(repo_root: Path, dest: Path) -> Path:
    """The patched artefacts under ``dest`` (a fresh directory).

    Before the chain is merged this is HEAD + the patch chain; after the
    merge the committed tree already carries it and is copied out.
    ``scripts/guard/hook.sh`` is created only by patch 22, so its presence
    decides which state the tree is in.
    """
    dest.mkdir(parents=True, exist_ok=True)
    if (repo_root / "scripts" / "guard" / "hook.sh").exists():
        _copy_into(repo_root, dest)
        return dest
    _extract_head(repo_root, dest)
    for patch_rel in PATCH_CHAIN:
        _apply(dest, patch_rel)
    return dest
