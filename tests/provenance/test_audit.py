"""Tests for the audit generator (``scripts/provenance/audit.py``).

The audit is the document R.3 works from, so its two failure modes are exactly
what is tested here: a derived file called Clean (a false negative that ships
derived code) and a clean file called Ported (which burns a rebuild on the A.2
contract). The third direction is WP-R §3's corpus claim: repeat it only for the
entries that really are synthetic, and flag the one that cites the reference
implementation.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "provenance" / "audit.py"


@pytest.fixture(scope="module")
def audit() -> ModuleType:
    """Return the audit script as a module."""
    spec = importlib.util.spec_from_file_location("provenance_audit", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _passes(exact: float, shape: float) -> dict[str, object]:
    """Return the two pass records of one scanned file."""
    return {
        name: {"share": value, "hits": 0, "grams": 10, "lines": [], "masked": 0, "excused": 0, "reference": []}
        for name, value in (("exact", exact), ("shape", shape))
    }


def _scanned(path: str, *, exact: float = 0.0, shape: float = 0.0, scannable: bool = True) -> dict[str, object]:
    """Return one file record of a similarity report; shares are fractions."""
    return {"path": path, "scannable": scannable, "passes": _passes(exact, shape)}


def _sim(files: list[dict[str, object]]) -> dict[str, object]:
    """Return a minimal similarity report."""
    return {"files": files, "corpus_files": 2, "corpus_fingerprints": 99, "thresholds": {"exact": 0.0, "shape": 0.01}}


def _cit(hits: list[dict[str, object]]) -> dict[str, object]:
    """Return a minimal citation report."""
    return {"hits": hits, "terms": [], "reference_files": [], "tool": "citations"}


def _hit(path: str, kind: str = "term", line: int = 1) -> dict[str, object]:
    """Return one citation hit, in the shape ``citations.py --json`` writes."""
    return {"path": path, "line": line, "term": "x", "excerpt": "text", "kind": kind}


# --------------------------------------------------------------------------- #
# classification, both directions
# --------------------------------------------------------------------------- #


def test_a_scan_hit_is_ported_whatever_else_is_true(audit: ModuleType) -> None:
    """A flagged file is Ported even when its package would say otherwise."""
    assert audit.classify(("src/aioloxone/structure/firmware.py", "py", 18.99, 12.0, 0, 0, False)) == "Ported"


def test_shape_noise_under_the_threshold_is_not_a_flag(audit: ModuleType) -> None:
    """0.7 % shape is the normalise-to-the-same-boilerplate level, not a hit."""
    assert audit.classify(("src/aioloxone/structure/model.py", "py", 0.0, 0.7, 0, 0, False)) == "Exposed"


def test_a_file_line_citation_is_ported_without_a_scan_hit(audit: ModuleType) -> None:
    """A ``helpers.py:392`` comment documents derivation on its own."""
    assert audit.classify(("src/aioloxone/protocol/crypto.py", "py", 0.0, 0.0, 23, 16, False)) == "Ported"


def test_a_prose_mention_alone_is_not_derivation(audit: ModuleType) -> None:
    """A mention is a lint finding; the class then follows the package."""
    assert audit.classify(("src/aioloxone/errors.py", "py", 0.0, 0.0, 3, 0, False)) == "Clean"
    assert audit.classify(("src/aioloxone/structure/parse.py", "py", 0.0, 0.0, 5, 0, False)) == "Exposed"


def test_the_allow_listed_inputs_are_clean(audit: ModuleType) -> None:
    """The skeleton and the schemas are the clean side of the boundary."""
    assert audit.classify(("src/aioloxone/__init__.py", "py", 0.0, 0.0, 0, 0, False)) == "Clean"
    assert audit.classify(("schema/contract-v1.json", "data", 0.0, 0.0, 0, 0, False)) == "Clean"


def test_the_gate_does_not_judge_itself(audit: ModuleType) -> None:
    """The gate names what it hunts and ships an invented reference: never Ported."""
    assert audit.classify(("scripts/provenance/similarity.py", "py", 0.0, 0.2, 0, 0, True)) == "Gate"
    assert audit.classify(("tests/provenance/test_citations.py", "py", 0.0, 0.0, 19, 9, True)) == "Gate"


def test_no_file_falls_out_of_the_classes(audit: ModuleType) -> None:
    """Every audited path gets one of the four classes."""
    paths = [
        "src/aioloxone/controls/climate.py",
        "src/aioloxone/testing/server.py",
        "tests/structure/test_units.py",
        "tests/corpus/sample-minimal/meta.json",
        "scripts/check_coverage.py",
        "schema/corpus-v1.json",
    ]
    classes = {audit.classify((path, "py", 0.0, 0.0, 0, 0, False)) for path in paths}
    assert classes <= {"Ported", "Exposed", "Clean", "Gate"}


def test_the_package_column_names_the_package_that_wrote_the_file(audit: ModuleType) -> None:
    """R.3 plans by package, so the column has to be the prompt, not the folder."""
    assert audit.package_of("src/aioloxone/protocol/crypto.py") == "A.4"
    assert audit.package_of("src/aioloxone/structure/index.py") == "A.8"
    assert audit.package_of("src/aioloxone/controls/climate.py") == "A.9-A.12"
    assert audit.package_of("tests/transport/test_session.py") == "A.6/A.7"
    assert audit.package_of("scripts/provenance/similarity.py") == "R.1 (gate tooling)"
    assert audit.package_of("tests/provenance/test_citations.py") == "R.1 (gate tooling)"


# --------------------------------------------------------------------------- #
# the generated document
# --------------------------------------------------------------------------- #

TREE = {
    "src/aioloxone/structure/firmware.py": '"""Ported from the reference at helpers.py:392."""\n',
    "src/aioloxone/structure/model.py": '"""Typed model, written from the structure document."""\n',
    "src/aioloxone/__init__.py": '"""Package skeleton."""\n',
    "src/aioloxone/contract.py": "SESSION = 1  # mirrors the diagnostics counters of the reference\n",
    "schema/contract-v1.json": '{"type": "object"}\n',
    "tests/corpus/good/meta.json": '{"source": "synthetic", "notes": "layout [D v16.0 p.21]"}\n',
    "tests/corpus/cited/meta.json": '{"source": "synthetic", "notes": "padding per helpers.py:252"}\n',
    "scripts/provenance/similarity.py": '"""Gate tooling."""\n',
}


def test_main_writes_the_audit(audit: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """One run classifies every file, lists the dirty clean inputs and keeps
    the corpus claim honest."""
    root = tmp_path / "repo"
    for name, text in TREE.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    sim_path = root / "sim.json"
    cit_path = root / "cit.json"
    sim_path.write_text(
        json.dumps(
            _sim(
                [
                    _scanned("src/aioloxone/structure/firmware.py", exact=0.19, shape=0.12),
                    _scanned("src/aioloxone/structure/model.py", shape=0.004),
                    _scanned("src/aioloxone/__init__.py", scannable=False),
                    _scanned("src/aioloxone/contract.py"),
                    _scanned("scripts/provenance/similarity.py"),
                ]
            )
        ),
        encoding="utf-8",
    )
    cit_path.write_text(
        json.dumps(
            _cit(
                [
                    _hit("src/aioloxone/structure/firmware.py"),
                    _hit("src/aioloxone/structure/firmware.py", "file", 1),
                    _hit("src/aioloxone/contract.py", "file", 1),
                    _hit("tests/corpus/cited/meta.json", "file", 1),
                ]
            )
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(root)
    assert audit.main(["--similarity", "sim.json", "--citations", "cit.json", "--out", "docs/provenance/AUDIT.md"]) == 0

    document = (root / "docs/provenance/AUDIT.md").read_text(encoding="utf-8")
    assert "| `src/aioloxone/structure/firmware.py` | Ported | A.8 | 19.0 / 12.0 |" in document
    assert "| `src/aioloxone/structure/model.py` | Exposed | A.8 |" in document
    assert "| `src/aioloxone/__init__.py` | Clean | A.2 (bootstrap) |" in document
    assert "| `scripts/provenance/similarity.py` | Gate |" in document
    dirty = document.split("Clean inputs that are not clean yet")[1]
    assert "`src/aioloxone/contract.py`" in dirty
    assert "`cited`: `source: synthetic`" in document
    assert "**carries a reference citation**" in document
    assert "`good`: `source: synthetic`" in document
    assert "good`: `source: synthetic`, synthetic from" in document


def test_a_missing_report_is_a_configuration_error(audit: ModuleType, tmp_path: Path) -> None:
    """An unreadable report exits 2 and writes no half audit."""
    missing = tmp_path / "absent.json"
    assert audit.main(["--similarity", str(missing), "--citations", str(missing), "--out", str(tmp_path / "a.md")]) == 2
    assert not (tmp_path / "a.md").exists()


def test_the_dirty_clean_input_table_lists_only_clean_inputs(audit: ModuleType) -> None:
    """A gate test file with citations is not a clean input that needs restating."""
    gate = audit.Row(
        path="tests/provenance/test_citations.py",
        kind="py",
        package="A.2 (repo harness)",
        exact=0.0,
        shape=0.0,
        terms=10,
        files=9,
        statement=True,
        cls="Gate",
    )
    assert audit.clean_input_rows([gate], frozenset({gate.path})) == ["| none | 0 | the clean inputs are clean |"]
    contract = audit.Row(
        path="src/aioloxone/contract.py",
        kind="py",
        package="A.2 (bootstrap)",
        exact=0.0,
        shape=0.0,
        terms=4,
        files=1,
        statement=False,
        cls="Ported",
    )
    rows = audit.clean_input_rows([contract, gate], frozenset({contract.path, gate.path}))
    assert rows == ["| `src/aioloxone/contract.py` | 5 | a reference file:line citation |"]
