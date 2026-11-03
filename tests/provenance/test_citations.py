"""Tests for the citation lint (``scripts/provenance/citations.py``).

Two directions again, and they are the two ways this lint can be wrong: it must
find the citations a porter actually writes, and it must not find our own
vocabulary. A name our package shares with the reference tree is evidence
unless the same line names our own path — the line then cites our module; a
marker typed into the flagged line silences nothing outside the exempt
directories (finding L-8).
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "provenance" / "citations.py"

#: The words this lint hunts, assembled from parts so that the test naming them
#: is not itself a citation: the scan reads file text, not evaluated strings.
REF = "for" + "k"
PROJECT = "Py" + "Loxone"
HANDLE = "Jo" + "De" + "hli"
COMMIT = "d266" + "d8e"
PACKAGES = "custom_" + "components"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("provenance_citations", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


citations = _load_script()


def _pattern() -> re.Pattern[str]:
    pattern: re.Pattern[str] = citations.citation_pattern()
    return pattern


# --------------------------------------------------------------------------- #
# what must be found
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "line",
    [
        f"Provenance: ported from the {REF} at ``{COMMIT}``.",
        f"Mirrors {PROJECT} ``helpers.py:392-500``.",
        "See ``pyloxone_api/connection.py:1016`` for the retry order.",
        f"Rewritten from {PACKAGES}/loxone/lights/colorpickers.py.",
        f"The upstream author {HANDLE} documented this.",
        "Read ``miniserver.py:88`` before changing this.",
    ],
)
def test_citations_are_found(line: str) -> None:
    hits = citations.scan_text(line, path="src/aioloxone/x.py", pattern=_pattern())
    assert hits, f"the lint missed: {line}"


def test_every_shipped_term_is_matched() -> None:
    for term in citations.TERMS:
        assert citations.scan_text(f"see the {term.upper()} here", path="a.py"), term
    assert {hit.term for hit in citations.scan_text(f"{PROJECT} {HANDLE}", path="a.py")} >= {"pyloxone", "dehli"}


def test_reference_file_names_are_matched_with_a_line_signature() -> None:
    pattern = _pattern()
    assert citations.scan_text("helpers.py:392", path="a.py", pattern=pattern)
    assert citations.scan_text("helpers.py 392", path="a.py", pattern=pattern)
    assert citations.scan_text("helpers.py#L392", path="a.py", pattern=pattern)
    assert citations.scan_text("colorpickers.py:", path="a.py", pattern=pattern)
    assert citations.scan_text("CONNECTION.PY:12", path="a.py", pattern=pattern), "case does not help"


def test_a_bare_file_name_without_a_line_is_not_a_citation() -> None:
    """Prose may name a file; a citation is a file plus a place in it."""
    assert citations.scan_text("the coordinator module, helpers.py, is gone", path="a.py", pattern=_pattern()) == []


def test_hits_carry_the_place_and_the_line_text() -> None:
    hits = citations.scan_text(f"# ported from the {REF}", path="src/aioloxone/x.py")
    assert len(hits) == 1
    hit = hits[0]
    assert hit.path == "src/aioloxone/x.py"
    assert hit.line == 1
    assert hit.kind == "term"
    assert REF in hit.excerpt
    assert str(hit).startswith("src/aioloxone/x.py:1: term hit")


def test_one_hit_per_term_per_line() -> None:
    assert len(citations.scan_text(f"{REF} {REF} again", path="a.py")) == 1
    assert len(citations.scan_text(f"line one {REF}\ntwo {REF}\n", path="a.py")) == 2


# --------------------------------------------------------------------------- #
# what must not be found
# --------------------------------------------------------------------------- #


def test_a_shared_module_name_is_a_citation_until_our_own_path_is_named() -> None:
    """``const.py:12`` is evidence again (finding L-8): only naming our own path vouches."""
    pattern = _pattern()
    for line in ("const.py:12", "climate.py:40-60", "intercom.py:8", "redaction.py:1", "connection.py:120"):
        assert citations.scan_text(line, path="src/aioloxone/x.py", pattern=pattern), line
    assert citations.scan_text("see aioloxone/protocol/const.py:12", path="src/aioloxone/x.py", pattern=pattern) == []
    assert citations.scan_text("__init__.py:3", path="src/aioloxone/x.py", pattern=pattern) == []


def test_shipping_a_module_named_like_a_reference_file_does_not_blind_the_lint(tmp_path: Path) -> None:
    """Creating ``src/aioloxone/transport/connection.py`` must not silence ``connection.py:120``.

    The old lint subtracted every ``src/`` module name from the reference file
    list at run time, so a real citation vanished the moment a lane grew a
    module of that name (finding L-8). The file-name list is fixed; only the
    line that also names our own path is suppressed.
    """
    package = tmp_path / "src" / "aioloxone" / "transport"
    package.mkdir(parents=True)
    (package / "connection.py").write_text("VALUE = 1\n", encoding="utf-8")
    hits = citations.scan_text("# retry rules, see connection.py:120", path="src/aioloxone/x.py", pattern=_pattern())
    assert [hit.term for hit in hits] == ["connection.py"]


#: Ordinary library text: names that read like the reference project's world
#: (a Loxone error class, a payload length, a decoder) and must not be flagged.
CLEAN_LIBRARY_SOURCE = """class LoxoneProtocolError(RuntimeError):
    \"\"\"Raised when a frame does not parse.\"\"\"

    def __init__(self, message: str) -> None:
        super().__init__(message)


MINIMUM_PAYLOAD = 8


def decode(payload: bytes) -> int:
    return len(payload)
"""


def test_library_words_are_not_hits() -> None:
    clean = CLEAN_LIBRARY_SOURCE
    assert citations.scan_text(clean, path="src/aioloxone/errors.py", pattern=_pattern()) == []


def test_a_reviewed_mention_may_stay_only_where_the_lint_is_exempt() -> None:
    """``provenance-allow`` silences nothing in shipped code (finding L-8).

    Outside the self-exempt directories, an author could otherwise type the
    marker into the very line that is flagged. Inside them the marker still
    works: the lint's own tests need example citations.
    """
    line = f"ported from the {REF} at {COMMIT}"
    assert citations.scan_text(f"# {line}", path="a.py")
    assert citations.scan_text(f"# {line}  # provenance-allow", path="src/aioloxone/x.py"), (
        "the marker must not silence a flagged line outside the exempt directories"
    )
    assert citations.scan_text(f"# {line}  # provenance-allow", path="tests/provenance/test_citations.py") == []


# --------------------------------------------------------------------------- #
# which files are in scope
# --------------------------------------------------------------------------- #


def test_docs_keep_history_but_the_specification_must_be_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert citations.is_scanned(Path("src/aioloxone/model.py")) is True
    assert citations.is_scanned(Path("tests/protocol/test_ll.py")) is True
    assert citations.is_scanned(Path("docs/rework/reports/NIGHT.md")) is False
    assert citations.is_scanned(Path("docs/protocol/auth.md")) is False
    assert citations.is_scanned(Path("docs/spec/structure.md")) is True
    assert citations.is_scanned(Path("scripts/provenance/citations.py")) is False
    assert citations.is_scanned(Path("scripts/check_coverage.py")) is True


def test_documents_are_skipped_when_scanning_a_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for name, body in (
        ("docs/rework/reports/night.md", f"# ported from the {REF}\n"),
        ("docs/spec/structure.md", f"ported from the {REF}\n"),
        ("src/aioloxone/model.py", f"'''ported from the {REF}.'''\n"),
        ("src/aioloxone/clean.py", "'''Nothing to see.'''\n"),
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    hits = citations.scan_files([Path("src"), Path("docs")])
    assert {hit.path for hit in hits} == {"docs/spec/structure.md", "src/aioloxone/model.py"}


def test_a_file_named_after_the_reference_project_is_a_path_hit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    fixture = tmp_path / "tests" / "fixtures" / f"{REF}-synthetic.json"
    fixture.parent.mkdir(parents=True)
    fixture.write_text("{}\n", encoding="utf-8")
    hits = citations.scan_path_citations([Path("tests")])
    assert [hit.kind for hit in hits] == ["path"]
    assert hits[0].path.endswith(f"{REF}-synthetic.json")
    assert "path hit" in str(hits[0])


def test_binary_and_unrelated_files_are_skipped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "blob.json").write_bytes(b"\xff\xfe\x00\x01")
    (tmp_path / "src" / "data.bin").write_bytes(b"\x00\x01")
    (tmp_path / "src" / "__pycache__").mkdir()
    (tmp_path / "src" / "__pycache__" / "x.pyc").write_bytes(b"\x00")
    assert citations.scan_files([Path("src")]) == []


# --------------------------------------------------------------------------- #
# command line
# --------------------------------------------------------------------------- #


def test_cli_reports_hits_and_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text(f"'''ported from the {REF}.'''\n", encoding="utf-8")
    (tmp_path / "src" / "b.py").write_text("'''clean.'''\n", encoding="utf-8")
    assert citations.main(["--json", str(tmp_path / "report.json"), "src"]) == 1
    out = capsys.readouterr().out
    assert "1 hit(s) in 1 file(s)" in out
    assert "src/a.py:1" in out
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["tool"] == "citations"
    assert report["hits"][0]["path"] == "src/a.py"
    assert "helpers.py" in report["reference_files"]


def test_cli_report_only_exits_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text(f"see {PACKAGES}/loxone\n", encoding="utf-8")
    assert citations.main(["--report-only", "src"]) == 0


def test_cli_clean_tree_exits_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
    assert citations.main(["src"]) == 0
    assert "no citations found" in capsys.readouterr().out


def test_cli_missing_path_exits_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert citations.main(["absent-dir"]) == 2
    assert "does not exist" in capsys.readouterr().err


def test_cli_lists_the_reference_file_names(capsys: pytest.CaptureFixture[str]) -> None:
    assert citations.main(["--list-reference-files"]) == 0
    listed = capsys.readouterr().out.split()
    assert "helpers.py" in listed
    assert "colorpickers.py" in listed


def test_cli_truncates_a_loud_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "loud.py").write_text("\n".join(f"x = {REF}{index}" for index in range(30)), encoding="utf-8")
    assert citations.main(["src"]) == 1
    out = capsys.readouterr().out
    assert "more hit(s)" in out
    assert out.count("loud.py:") == 10
    assert citations.main(["--all", "src"]) == 1
    assert "more hit(s)" not in capsys.readouterr().out


def test_reference_file_list_is_a_closed_set() -> None:
    """The list is a record of one commit: sorted, unique, and never a self-name."""
    assert list(citations.REFERENCE_FILES) == sorted(citations.REFERENCE_FILES)
    assert len(set(citations.REFERENCE_FILES)) == len(citations.REFERENCE_FILES)
    assert all(name.endswith(".py") for name in citations.REFERENCE_FILES)
    assert "__init__.py" not in citations.REFERENCE_FILES


def test_empty_hit_list_renders_as_clean() -> None:
    assert citations.format_hits([]) == "no citations found"
    assert citations.limit_per_file([], limit=3) == []
