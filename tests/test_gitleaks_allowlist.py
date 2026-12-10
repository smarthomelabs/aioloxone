"""The gitleaks allowlist has to keep covering exactly what it covers today.

WP-F.5 (finding L-15) puts a blocking ``gitleaks git`` history scan and a
``gitleaks dir`` work-tree scan in CI. Both are green only because the gitleaks
config allowlists the synthetic values this repository already carries - one
verified shape at a time. That pairing is invisible: a fixture reformatted to a
new shape turns CI red for no reason, and an allowlist widened to "fix" that can
hide a real credential, which is the failure this repository must never have. So
the two halves are pinned together here.

The config is owner-only (``scripts/guard/guard_paths.sh`` lists it in
``OWNER_ONLY``), so the allowlists are not edited in place on a branch: they ship
as ``docs/provenance/owner-patches/12b-gitleaks-history-allowlists.patch``, and
``26-gitleaks-loxone-state-uuids.patch`` is cut on top of it, then
``proposed-patches/64-gitleaks-history-false-positives.patch`` (agent-cut, waiting
for the owner). This file therefore
tests the **effective** config - the tree's own once the owner has applied the
chain (main carries 12b and 26 since ``c875d3b``), or the tree's own with the rest of the
chain replayed onto it in a throw-away copy before that. The applied world is
proved, not assumed: the chain is taken back off a copy and replayed, and the
result has to be the tree's config byte for byte. A config that fits no state of
the chain fails, which is also what keeps a branch from slipping a different
allowlist into the protected file.

The rules are read from the config rather than copied, and the flagged lines are
read from the files rather than quoted, so drift on either side fails a test
instead of a build.

Non-vacuity, four ways, each measured in WP-F.5:

* widen a ``regexTarget = "line"`` regex **in the shipped patch** to ``.*`` and
  :func:`test_a_digit_shaped_nfc_code_is_not_allowlisted` fails;
* delete an ``[[allowlists]]`` entry from the shipped patch and
  :func:`test_synthetic_nfc_values_stay_allowlisted` (or
  :func:`test_named_synthetic_keys_stay_allowlisted`) fails;
* widen the ``FAKE_*`` regex and :func:`test_an_unmarked_key_is_not_allowlisted`
  fails;
* change ``.gitleaks.toml`` in place so it is no state of the ``12b -> 26 -> 64`` chain
  (even by only appending an entry), and every test here fails at
  :func:`carried_patches`;
* drop the ``unreachable from main`` clause from the ``commits`` entry and
  :func:`test_every_allowlisted_path_and_commit_still_exists` fails in any checkout
  that does not carry the branch holding that commit - which is every CI checkout.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / ".gitleaks.toml"
#: The delivery route for the allowlists: owner-only file, so a patch, not an edit.
PATCH_DIR = REPO_ROOT / "docs" / "provenance" / "owner-patches"
PATCH_PATH = PATCH_DIR / "12b-gitleaks-history-allowlists.patch"

#: Both inputs are repository process and do not ship in the sdist (WP-P.9,
#: finding L-M9): in a checkout this module runs, in an extracted sdist it skips
#: with a reason instead of failing on a missing config.
pytestmark = pytest.mark.skipif(
    not CONFIG_PATH.exists(),
    reason=".gitleaks.toml and the owner patches are repository process and do not ship in the sdist",
)
#: Every patch that moves the config, in apply order: ``26`` (the Loxone state-uuid
#: entry) is cut against ``12b``'s output, and ``64`` (the four history-only false
#: positives, commit + path + line shape) against ``26``'s.
PATCH_CHAIN = (
    PATCH_PATH,
    PATCH_DIR / "26-gitleaks-loxone-state-uuids.patch",
    REPO_ROOT / "docs" / "provenance" / "proposed-patches" / "64-gitleaks-history-false-positives.patch",
)

#: Files holding synthetic NFC codes; the allowlist must keep covering them.
NFC_FILES = (
    "tests/fixtures/structure/edge-cases.json",
    "tests/fixtures/structure/synthetic-house.json",
    "tests/controls/test_security.py",
)
#: Files holding synthetic key material under a ``FAKE_*`` name.
KEY_FILES = ("tests/protocol/test_auth.py", "tests/protocol/test_crypto.py")

# The shapes a *real* credential has: an NFC code is a digit string, an AES key
# is 32 hex characters. Built here from pieces rather than written out, so this
# file holds nothing that reads as a captured value, and the pieces are named
# FAKE_* because that is how the config recognises a synthetic constant: the
# test relies on the same rule it guards.
NFC_FIELD = "lastcode"
FAKE_DIGIT_CODE = "7" * 7
FAKE_AES_KEY = "0123456789abcdef" * 2
REAL_SHAPED_NFC = '"' + NFC_FIELD + '": "' + FAKE_DIGIT_CODE + '"'
REAL_SHAPED_KEY = "aes_key = " + '"' + FAKE_AES_KEY + '"'


def _git_apply(root: Path, patch: Path, *, reverse: bool) -> bool:
    """``git apply`` *patch* to the copy of the config in *root*; whether it fit."""
    command = ["git", "apply"]
    command += ["-R"] if reverse else []
    command += ["-p1", str(patch)]
    return subprocess.run(command, cwd=root, capture_output=True, text=True, check=False).returncode == 0


def _replayed(applied: int) -> str | None:
    """The effective config if the tree carries the first *applied* patches of the chain.

    In a throw-away copy of the tree's config: take the carried patches back off,
    newest first, then replay the whole chain forward. ``None`` when either step does
    not fit - the tree is not that state of the chain. The forward replay is not a
    formality: it proves the carried patches are byte-what they claim, because it has
    to rebuild a config that then matches the tree's own.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copy(CONFIG_PATH, root / CONFIG_PATH.name)
        for patch in reversed(PATCH_CHAIN[:applied]):
            if not _git_apply(root, patch, reverse=True):
                return None
        for patch in PATCH_CHAIN:
            if not _git_apply(root, patch, reverse=False):
                return None
        return (root / CONFIG_PATH.name).read_text(encoding="utf-8")


def carried_patches() -> int:
    """How many patches of :data:`PATCH_CHAIN` the tree's config already carries.

    The owner applied ``12b`` and ``26`` to main together (``c875d3b``); ``64`` waits
    for the owner, so main carries two of three; ``0`` is the world before, and anything in between is a
    partial application. Each count is checked by taking those patches off and
    replaying the chain (:func:`_replayed`), and the applied world must rebuild the
    tree's config byte for byte. A config that fits no count is a divergence - edited
    in place, or a patch that no longer fits the file it claims to change - and is a
    failure, not a skip.
    """
    for patch in PATCH_CHAIN:
        if not patch.is_file():
            pytest.fail(f"{patch.relative_to(REPO_ROOT)} is gone: the allowlists have no route")
    in_tree = CONFIG_PATH.read_text(encoding="utf-8")
    for applied in range(len(PATCH_CHAIN), -1, -1):
        rebuilt = _replayed(applied)
        if rebuilt is None:
            continue
        if applied == len(PATCH_CHAIN) and rebuilt != in_tree:
            continue
        return applied
    pytest.fail(
        ".gitleaks.toml matches no state of the 12b -> 26 -> 64 chain: the config is "
        "owner-only, so change it by amending a patch (or apply the patch) - never by "
        "editing the file on a branch"
    )


def effective_config_text() -> str:
    """The config the CI scan will read, whether or not the owner has applied the chain.

    Applied: the tree's own file. Pending: the tree's file with the rest of the
    shipped chain replayed onto it in a throw-away directory - the real tree is never
    touched.
    """
    applied = carried_patches()
    if applied == len(PATCH_CHAIN):
        return CONFIG_PATH.read_text(encoding="utf-8")
    rebuilt = _replayed(applied)
    assert rebuilt is not None
    return rebuilt


def config() -> dict[str, Any]:
    """Return the effective gitleaks config as data."""
    return tomllib.loads(effective_config_text())


def rule_regex(rule_id: str) -> re.Pattern[str]:
    """Return the regex of one declared rule, so the test follows the config."""
    for rule in config().get("rules", ()):
        if rule.get("id") == rule_id:
            return re.compile(str(rule["regex"]))
    message = f"the gitleaks config no longer declares rule {rule_id!r}"
    raise AssertionError(message)


def line_allowlist() -> list[re.Pattern[str]]:
    """Return the allowlist regexes gitleaks matches against a finding's line."""
    patterns: list[re.Pattern[str]] = []
    for entry in config().get("allowlists", ()):
        if entry.get("regexTarget", "match") != "line":
            continue
        patterns.extend(re.compile(str(raw)) for raw in entry.get("regexes", ()))
    return patterns


def allowlist_entries() -> list[dict[str, Any]]:
    """Return every ``[[allowlists]]`` entry of the effective config."""
    return cast("list[dict[str, Any]]", list(config().get("allowlists", ())))


def git_files() -> list[str]:
    """Return the tracked paths of this checkout."""
    result = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files"],  # noqa: S607 - git from PATH
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        pytest.skip("no git checkout to list")
    return [line for line in result.stdout.splitlines() if line]


def commit_state(commit: str) -> str:
    """Where an allowlisted commit lives: ``"on-main"``, ``"local-only"``, ``"absent"`` or ``"shallow"``.

    ``on-main`` is what a CI history scan reads. The other two are the same entry
    seen from a checkout that does not carry the branch holding it - a CI checkout
    has fewer refs than the owner's machine - so the config has to name that fact
    instead of silently changing what the scan suppresses. ``main`` is spelled the
    same way here as anywhere else in the suite: the branch, or its remote-tracking
    twin when this checkout only has that. ``shallow`` is a commit this checkout
    cannot see because it is shallow (``fetch-depth: 1``, every CI cell but the
    full-history ones): there "missing" and "older than the clone depth" look the
    same, so nothing can be judged; the full-history checkouts (the secrets job and
    the 3.13 test cell) judge it.
    """
    present = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "cat-file", "-e", f"{commit}^{{commit}}"],  # noqa: S607 - read-only
        capture_output=True,
        text=True,
        check=False,
    ).returncode
    if present != 0:
        shallow = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--is-shallow-repository"],  # noqa: S607 - read-only
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        return "shallow" if shallow == "true" else "absent"
    trunk = next(
        (
            ref
            for ref in ("main", "origin/main")
            if subprocess.run(
                ["git", "-C", str(REPO_ROOT), "rev-parse", "--verify", "--quiet", ref],  # noqa: S607 - read-only
                capture_output=True,
                text=True,
                check=False,
            ).returncode
            == 0
        ),
        None,
    )
    if trunk is None:
        return "local-only"
    on_main = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "merge-base", "--is-ancestor", commit, trunk],  # noqa: S607 - read-only
        capture_output=True,
        text=True,
        check=False,
    ).returncode
    return "on-main" if on_main == 0 else "local-only"


def test_the_allowlist_arrives_as_the_owner_patch() -> None:
    """``.gitleaks.toml`` is owner-only, so it is either pre-patch or post-patch.

    Both states are correct and both are tested; a third state means someone put a
    config on a branch that no owner ever agreed to, which is the delivery route
    WP-F.5 review finding 2 rules out.
    """
    applied = carried_patches()
    assert 0 <= applied <= len(PATCH_CHAIN)
    in_tree = CONFIG_PATH.read_text(encoding="utf-8")
    if applied == 0:
        assert "[allowlist]" in in_tree, "the pre-patch config lost the table 12b starts from"
        assert "[[allowlists]]" not in in_tree, (
            "the tree already carries the array form but the patch does not fit it: the "
            "config was edited outside the patch route"
        )


def test_the_deprecated_allowlist_table_is_gone() -> None:
    """gitleaks 8.28 refuses a config mixing ``[allowlist]`` with ``[[allowlists]]``."""
    data = config()
    assert "allowlists" in data, "the allowlist moved: this test has to follow it"
    assert "allowlist" not in data, "gitleaks fails to load a config that has both tables"


def test_every_allowlist_entry_is_documented_and_narrow() -> None:
    """Each entry says why it exists and actually matches something."""
    for entry in allowlist_entries():
        description = str(entry.get("description", "")).strip()
        assert len(description) > 30, f"undocumented allowlist entry: {description!r}"
        assert entry.get("regexes") or entry.get("paths") or entry.get("commits"), (
            f"{description}: matches nothing, so it hides nothing either"
        )
        target = entry.get("regexTarget", "match")
        assert target in {"match", "line", "content"}, f"{description}: unknown regexTarget {target!r}"


def test_synthetic_nfc_values_stay_allowlisted() -> None:
    """Every line the NFC rule flags in those files is still allowlisted."""
    nfc = rule_regex("loxone-nfc-credential")
    allowed = line_allowlist()
    checked = 0
    for relative in NFC_FILES:
        lines = (REPO_ROOT / relative).read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            if nfc.search(line) is None:
                continue
            checked += 1
            assert any(pattern.search(line) for pattern in allowed), (
                f"{relative}:{number} is synthetic but no longer allowlisted, so the CI "
                f"scan reports it: {line.strip()[:60]}"
            )
    assert checked >= 4, f"only {checked} synthetic NFC lines: the fixtures changed shape"


def test_a_digit_shaped_nfc_code_is_not_allowlisted() -> None:
    """The shape a *real* NFC credential has stays reported: the tightness proof."""
    assert rule_regex("loxone-nfc-credential").search(REAL_SHAPED_NFC) is not None
    assert not any(pattern.search(REAL_SHAPED_NFC) for pattern in line_allowlist()), (
        "an allowlist regex now covers a digit-shaped NFC code: a real credential in a "
        "test or a document would go unreported"
    )


def test_named_synthetic_keys_stay_allowlisted() -> None:
    """The ``FAKE_*`` constants the config names are still there and still covered."""
    allowed = line_allowlist()
    checked = 0
    for relative in KEY_FILES:
        lines = (REPO_ROOT / relative).read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            if "FAKE_" not in line:
                continue
            checked += 1
            assert any(pattern.search(line) for pattern in allowed), (
                f"{relative}:{number}: a FAKE_* constant the allowlist no longer names"
            )
    assert checked >= 3, f"only {checked} FAKE_* lines: the tests changed, the config did not"


def test_an_unmarked_key_is_not_allowlisted() -> None:
    """A key with nothing naming it as synthetic is not swept up by the line regexes."""
    assert not any(pattern.search(REAL_SHAPED_KEY) for pattern in line_allowlist()), (
        "the generic-key allowlist reaches past named test constants"
    )


def test_no_allowlist_path_reaches_the_sensitive_trees() -> None:
    """No path entry may cover ``src/`` or a recorded capture.

    ``tests/fixtures/recorded/**`` holds redacted real captures and ``src/`` is
    what ships: every rule scans both, today and forever. A path entry matching
    either would silence the whole scan there, not one rule.
    """
    protected = re.compile(r"^(src/|tests/fixtures/recorded/)")
    for entry in allowlist_entries():
        for raw in entry.get("paths", ()):
            pattern = re.compile(str(raw))
            hits = [path for path in git_files() if pattern.search(path) and protected.match(path)]
            assert not hits, f"{entry.get('description')}: path {raw!r} covers {hits}"


def test_every_allowlisted_path_and_commit_still_exists() -> None:
    """An entry whose target is gone quietly changes what the scan reads.

    A dropped ``paths`` entry means the file moved: the new location is scanned,
    which is safe, but a stale pattern that later matches a different file is not.
    A ``commits`` entry whose commit is gone from the trunk's history is not a
    mistake - the value may live on a branch no CI checkout carries - but it is
    then inert in CI, and the entry has to say so rather than look load-bearing.
    """
    tracked = set(git_files())
    for entry in allowlist_entries():
        for raw in entry.get("paths", ()):
            pattern = re.compile(str(raw))
            assert any(pattern.search(path) for path in tracked), (
                f"{entry.get('description')}: path {raw!r} matches no tracked file"
            )
    for entry in allowlist_entries():
        for commit in entry.get("commits", ()):
            state = commit_state(str(commit))
            if state in {"on-main", "shallow"}:
                continue
            description = str(entry.get("description", ""))
            assert "unreachable from main" in description, (
                f"{description}: commit {commit} is {state}, so the history scan on the "
                "trunk never reads it and the entry must say where it does live"
            )
