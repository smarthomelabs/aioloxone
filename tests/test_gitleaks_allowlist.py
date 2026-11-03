"""The gitleaks allowlist has to keep covering exactly what it covers today.

WP-F.5 (finding L-15) puts a blocking ``gitleaks git`` history scan and a
``gitleaks dir`` work-tree scan in CI. Both are green only because
``.gitleaks.toml`` allowlists the synthetic values this repository already
carries - one verified shape at a time. That pairing is invisible: a fixture
reformatted to a new shape turns CI red for no reason, and an allowlist widened
to "fix" that can hide a real credential, which is the failure this repository
must never have. So the two halves are pinned together here.

The rules are read from ``.gitleaks.toml`` rather than copied, and the flagged
lines are read from the files rather than quoted, so drift on either side fails
a test instead of a build.

Non-vacuity: widen a ``regexTarget = "line"`` regex in ``.gitleaks.toml`` to
``.*`` and :func:`test_a_digit_shaped_nfc_code_is_not_allowlisted` fails; delete
the hex-with-dashes regex and :func:`test_synthetic_nfc_values_stay_allowlisted`
fails.
"""

from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / ".gitleaks.toml"

#: Files holding synthetic NFC codes; the allowlist must keep covering them.
NFC_FILES = (
    "tests/fixtures/structure/edge-cases.json",
    "tests/fixtures/structure/fork-synthetic.json",
    "tests/controls/test_security.py",
)
#: Files holding synthetic key material under a ``FAKE_`` name.
KEY_FILES = ("tests/protocol/test_auth.py", "tests/protocol/test_crypto.py")

# The shapes a *real* credential has: an NFC code is a digit string, an AES key
# is 32 hex characters. Built here from pieces rather than written out, so this
# file holds nothing that reads as a captured value, and the pieces are named
# FAKE_* because that is how .gitleaks.toml recognises a synthetic constant: the
# test relies on the same rule it guards.
NFC_FIELD = "lastcode"
FAKE_DIGIT_CODE = "7" * 7
FAKE_AES_KEY = "0123456789abcdef" * 2
REAL_SHAPED_NFC = '"' + NFC_FIELD + '": "' + FAKE_DIGIT_CODE + '"'
REAL_SHAPED_KEY = "aes_key = " + '"' + FAKE_AES_KEY + '"'


def config() -> dict[str, Any]:
    """Return ``.gitleaks.toml`` as data."""
    with CONFIG_PATH.open("rb") as handle:
        return tomllib.load(handle)


def rule_regex(rule_id: str) -> re.Pattern[str]:
    """Return the regex of one declared rule, so the test follows the config."""
    for rule in config().get("rules", ()):
        if rule.get("id") == rule_id:
            return re.compile(str(rule["regex"]))
    message = f".gitleaks.toml no longer declares rule {rule_id!r}"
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
    """Return every ``[[allowlists]]`` entry of the config."""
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
    A dropped ``commits`` entry means the history scan reports that synthetic
    value again, on every push.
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
            result = subprocess.run(
                ["git", "-C", str(REPO_ROOT), "cat-file", "-e", f"{commit}^{{commit}}"],  # noqa: S607 - git from PATH, read-only
                capture_output=True,
                text=True,
                check=False,
            )
            assert result.returncode == 0, f"allowlisted commit {commit} is not in this history"
