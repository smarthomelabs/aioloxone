"""The guard policy's delivered patch chain, rebuilt from the patch files alone.

``scripts/guard/_policy.py`` is born in owner patch ``05`` (a ``new file``), so every
state it went through on its way to ``main`` can be rebuilt without reading history:
lay ``05``'s file, then ``git apply`` each later patch's ``_policy.py`` section in the
numbered order. Each hop is checked against the patch's own ``index <pre>..<post>``
line — when the bytes a hop starts from are the blob the patch says it was cut
against, the bytes it produces must be the blob it says it makes — so the rebuild is
the delivered chain, byte for byte, and not an approximation.

Why the tests need this: the owner has applied the whole guard chain to ``main``
(``05``-``08``, ``15``, ``16``, ``18`` in ``ec3e6f1``; ``17``, ``21``, ``22`` in
``bf31da7``) and ran ``ruff format`` over ``_policy.py`` on the way. The committed file
is therefore no tree any of these patches applies to, forwards or backwards, and a test
that wants the guard *before* a patch can neither replay onto ``HEAD`` nor rely on a
pre-apply commit (a shallow CI checkout has none). The rebuilt pre-patch policy,
dropped into a copy of ``HEAD``, is that *before* world; ``HEAD`` itself is the
*after*. The other guard files a test drives (``guard_bash.sh``, ``guard_paths.sh``,
``_lib.sh``) are not moved by ``17``, ``21`` or ``22`` beyond comments, so ``HEAD``'s
copies run either policy.
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OWNER_PATCHES = REPO_ROOT / "docs" / "provenance" / "owner-patches"
PROPOSED_PATCHES = REPO_ROOT / "docs" / "provenance" / "proposed-patches"
POLICY = "scripts/guard/_policy.py"

#: The owner patches that move ``_policy.py`` before the R.3 window, in apply order.
#: ``16`` and ``17`` were both cut against ``15``'s output; the owner applied 16 first,
#: so 17 lands on 16 (it applies cleanly there, its own blob claim no longer holds).
PRE_WINDOW = ("05-", "06-", "07-", "08-", "15-", "16-")


def _env() -> dict[str, str]:
    """The ambient environment without git's repository pointers.

    A pre-commit hook exports ``GIT_DIR``/``GIT_INDEX_FILE`` and friends; a scratch
    ``git apply``/``git init`` that inherited them would act on the hooked repository.
    """
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def find_patch(prefix: str) -> Path:
    """The delivered patch whose name starts with *prefix*, in either delivery home."""
    for home in (OWNER_PATCHES, PROPOSED_PATCHES):
        found = sorted(home.glob(f"{prefix}*.patch"))
        if found:
            return found[0]
    msg = f"no delivered patch {prefix}*.patch in {OWNER_PATCHES} or {PROPOSED_PATCHES}"
    raise AssertionError(msg)


def blob_claims(patch: Path) -> dict[str, tuple[str, str]]:
    """``{path: (pre, post)}`` from each section's ``index`` line (abbreviated blob ids)."""
    claims: dict[str, tuple[str, str]] = {}
    current: str | None = None
    for line in patch.read_text(encoding="utf-8").splitlines():
        if line.startswith("diff --git "):
            current = line.split(" b/", 1)[1]
            continue
        found = re.match(r"index ([0-9a-f]+)\.\.([0-9a-f]+)", line)
        if found and current is not None and current not in claims:
            claims[current] = (found.group(1), found.group(2))
    return claims


def _hash(path: Path) -> str:
    done = subprocess.run(
        ["git", "hash-object", str(path)],  # noqa: S607 -- git on PATH: the blob id of the bytes in hand
        capture_output=True,
        text=True,
        check=True,
        env=_env(),
    )
    return done.stdout.strip()


@dataclass(frozen=True)
class Hop:
    """One patch of a rebuild: where it started, where it ended, what it claimed."""

    patch: str
    started: str
    ended: str
    claim: tuple[str, str] | None

    @property
    def on_its_base(self) -> bool:
        """Whether the hop started from the blob the patch says it was cut against."""
        return self.claim is not None and self.started.startswith(self.claim[0])

    @property
    def made_its_claim(self) -> bool:
        """Whether the hop produced the blob the patch says it makes."""
        return self.claim is not None and self.ended.startswith(self.claim[1])


def apply_section(work: Path, patch: Path, *, check: bool = False) -> subprocess.CompletedProcess[str]:
    """``git apply`` *patch*'s ``_policy.py`` section inside *work* (``--check`` on request)."""
    flags = ["--check"] if check else []
    return subprocess.run(
        ["git", "apply", *flags, f"--include={POLICY}", str(patch)],  # noqa: S607
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
        env=_env(),
    )


def rebuild_policy(work: Path, prefixes: tuple[str, ...]) -> list[Hop]:
    """Rebuild ``_policy.py`` under *work* through *prefixes*, in the order given.

    The first prefix must be ``05-`` (the patch that creates the file). A hop that does
    not apply, or that started on its claimed base and did not produce its claimed
    blob, is an assertion failure: the delivered chain is not what it says it is.
    """
    assert prefixes[:1] == ("05-",), "the policy is born in patch 05; a rebuild starts there"
    target = work / POLICY
    hops: list[Hop] = []
    for prefix in prefixes:
        patch = find_patch(prefix)
        started = _hash(target) if target.exists() else "0" * 40
        done = apply_section(work, patch)
        assert done.returncode == 0, f"{patch.name} does not apply in the rebuilt chain: {done.stderr}"
        hop = Hop(patch.name, started, _hash(target), blob_claims(patch).get(POLICY))
        if hop.on_its_base:
            assert hop.made_its_claim, f"{patch.name} started on its base and did not make the blob it claims"
        hops.append(hop)
    return hops


def policy_bytes(prefixes: tuple[str, ...]) -> bytes:
    """The rebuilt ``_policy.py`` through *prefixes*, as bytes."""
    with tempfile.TemporaryDirectory(prefix="guard-chain-") as scratch:
        work = Path(scratch)
        rebuild_policy(work, prefixes)
        return (work / POLICY).read_bytes()


def head_tree(directory: Path, name: str, *, policy: bytes | None = None) -> Path:
    """``HEAD`` unpacked into ``directory/name`` as its own repository.

    With *policy*, the committed ``_policy.py`` is replaced by those bytes — the guard
    as it stood before the patches the rebuild left out. The tree gets its own
    ``git init`` because the guard resolves its root with ``git rev-parse
    --show-toplevel``; without it every in-tree path would read as "outside".
    """
    tree = directory / name
    tree.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", "HEAD"],  # noqa: S607 -- git on PATH: this repo's own tree
        check=True,
        capture_output=True,
        env=_env(),
    )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as bundle:
        bundle.extractall(tree, filter="data")  # a tar this repository made of itself
    subprocess.run(["git", "init", "-q"], cwd=tree, check=True, capture_output=True, env=_env())  # noqa: S607
    if policy is not None:
        (tree / POLICY).write_bytes(policy)
    return tree


def commit_present(rev: str) -> bool:
    """Whether *rev* names a commit this checkout holds (a shallow CI clone may not)."""
    return (
        subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
            env=_env(),
        ).returncode
        == 0
    )
