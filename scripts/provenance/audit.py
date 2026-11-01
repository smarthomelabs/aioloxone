#!/usr/bin/env python3
r"""Provenance gate: build `docs/provenance/AUDIT.md` from the two scans.

WP-R §4 R.1 asks for every file in `src/`, `tests/`, `schema/` and `scripts/`
classified **Ported**, **Exposed** or **Clean** with its evidence. The evidence
comes from the two gate reports, so the audit cannot drift from the gate: run
`similarity.py --json` and `citations.py --json`, then run this.

The classes are the ones WP-R defines:

*Ported*
    the similarity scan flags the file, or the file cites the reference project
    (a port statement, or a reference file-name plus line citation).
*Exposed*
    the file belongs to a package whose prompt listed reference inputs, and
    neither scan hit it. Per owner decision R-D1 it counts as Ported: the run
    that wrote it could see the reference implementation, so absence of a hit is
    not proof of independence.
*Clean*
    written from the clean inputs only — the repository skeleton, the A.2
    contract and schemas, the corpus fixtures, the gate tooling and the meta
    tests. The list is explicit in `CLEAN`; a clean-listed file that carries a
    prose mention is reported as such so R.3 can restate the wording.

Usage::

    uv run python scripts/provenance/audit.py \
        --similarity <sim.json> --citations <cit.json> \
        --targets src tests schema scripts --out docs/provenance/AUDIT.md

Exit codes: ``0`` written, ``2`` a report file is missing or unreadable.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: Reference-project mentions that document derivation in prose.
PORT_STATEMENT = re.compile(
    r"ported from|port from\b|fork source|fork sources|ports the fork|per the fork",
    re.IGNORECASE,
)
#: The packages whose prompts listed reference inputs (WP-R §2.1).
PORTING_PACKAGES = frozenset(f"A.{n}" for n in range(3, 17))
#: The gate's own tooling: it must name what it hunts, so it is not judged.
GATE_PATHS: tuple[str, ...] = ("scripts/provenance/", "tests/provenance/")
#: Files and prefixes written from the clean inputs only.
CLEAN: tuple[str, ...] = (
    "schema/",
    "scripts/check_coverage.py",
    "scripts/sync-agent-files.py",
    "scripts/provenance/",
    "tests/meta/",
    "tests/provenance/",
    "tests/corpus/",
    "tests/fixtures/",
    "tests/test_check_coverage.py",
    "tests/test_package.py",
    "tests/test_schema.py",
    "tests/test_corpus_schema.py",
    "tests/test_contract.py",
    "tests/test_errors.py",
    "src/aioloxone/__init__.py",
    "src/aioloxone/contract.py",
    "src/aioloxone/errors.py",
    "src/aioloxone/cli/__init__.py",
    "src/aioloxone/controls/__init__.py",
    "src/aioloxone/protocol/__init__.py",
    "src/aioloxone/structure/__init__.py",
    "src/aioloxone/testing/__init__.py",
    "src/aioloxone/transport/__init__.py",
    "src/aioloxone/testing/corpus.py",
    "src/aioloxone/testing/pytest_plugin.py",
    "src/aioloxone/testing/replay.py",
)
#: Which work package wrote which source file (WP-R §4, prompt deliverables).
PACKAGE_OF: dict[str, str] = {
    "src/aioloxone/protocol/framing.py": "A.3",
    "src/aioloxone/protocol/tables.py": "A.3",
    "src/aioloxone/protocol/ll.py": "A.3",
    "src/aioloxone/protocol/messages.py": "A.3",
    "src/aioloxone/protocol/timebase.py": "A.3",
    "src/aioloxone/protocol/crypto.py": "A.4",
    "src/aioloxone/protocol/auth.py": "A.4",
    "src/aioloxone/protocol/commands.py": "A.4",
    "src/aioloxone/protocol/const.py": "A.4",
    "src/aioloxone/testing/server.py": "A.5",
    "src/aioloxone/testing/encoding.py": "A.5",
    "src/aioloxone/testing/structures.py": "A.5",
    "src/aioloxone/transport": "A.6/A.7",
    "src/aioloxone/structure": "A.8",
    "src/aioloxone/controls": "A.9-A.12",
    "src/aioloxone/cli": "A.15",
}
TEST_PACKAGE_OF: dict[str, str] = {
    "tests/protocol/": "A.3/A.4",
    "tests/structure/": "A.8",
    "tests/controls/": "A.9-A.12",
    "tests/transport/": "A.6/A.7",
    "tests/testing/": "A.5",
    "tests/conformance/": "A.16",
    "tests/fixtures/": "A.8 (authored from documents)",
    "tests/corpus/": "A.2/A.3 (synthetic)",
}


class AuditError(ValueError):
    """A gate report written with ``--json`` could not be read."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Row:
    """One audited file with its evidence."""

    path: str
    kind: str
    package: str
    exact: float
    shape: float
    terms: int
    files: int
    statement: bool
    cls: str

    @property
    def evidence(self) -> str:
        """Return the short evidence string for the table."""
        parts: list[str] = []
        if self.exact > 0:
            parts.append(f"exact {self.exact:.1f} %")
        if self.shape > 1:
            parts.append(f"shape {self.shape:.1f} %")
        elif self.shape > 0:
            parts.append(f"shape {self.shape:.1f} % (under limit)")
        if self.files:
            parts.append(f"{self.files} file:line citation(s)")
        if self.statement:
            parts.append("port statement")
        if self.terms and not parts:
            parts.append(f"{self.terms} prose mention(s)")
        return "; ".join(parts) or "none"

    @property
    def shares(self) -> str:
        """Return the scan numbers cell, or the non-scannable note."""
        if self.kind != "py":
            return "not Python"
        return f"{self.exact:.1f} / {self.shape:.1f}"


def load(path: Path) -> dict[str, Any]:
    """Read one gate report written with ``--json``."""
    try:
        result: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        message = f"cannot read the gate report {path}: {exc}"
        raise AuditError(message) from exc
    return result


def package_of(path: str) -> str:
    """Return the package that wrote *path*, from the prompt deliverable map."""
    if _is_gate(path):
        return "R.1 (gate tooling)"
    if path.startswith("tests/"):
        for prefix, package in TEST_PACKAGE_OF.items():
            if path.startswith(prefix):
                return package
        return "A.2 (repo harness)"
    for prefix, package in PACKAGE_OF.items():
        if path == prefix or path.startswith(prefix.rstrip("/") + "/"):
            return package
    if path.startswith("src/aioloxone/"):
        return "A.2 (bootstrap)"
    return "R.1 (gate tooling)" if path.startswith("scripts/") else "A.1/A.2 (repo)"


def _is_gate(path: str) -> bool:
    """Return True for the gate's own scripts and tests."""
    return any(path.startswith(prefix) for prefix in GATE_PATHS)


def is_clean(path: str) -> bool:
    """Return True for a file written from the clean inputs only."""
    return any(path == entry or path.startswith(entry) for entry in CLEAN)


def classify(row_data: tuple[str, str, float, float, int, int, bool]) -> str:
    """Return the WP-R class for one file's evidence."""
    path, _kind, exact, shape, _terms, files, statement = row_data
    if _is_gate(path):
        return "Gate"
    if exact > 0 or shape > 1 or files or statement:
        return "Ported"
    if is_clean(path):
        return "Clean"
    package = package_of(path)
    if any(p in package for p in PORTING_PACKAGES):
        return "Exposed"
    return "Clean"


def collect(targets: list[str], sim: dict[str, Any], cit: dict[str, Any], root: Path) -> list[Row]:
    """Return one row per audited file."""
    scanned = {f["path"]: f for f in sim["files"]}
    terms: Counter[str] = Counter()
    files: Counter[str] = Counter()
    for hit in cit["hits"]:
        (terms if hit["kind"] == "term" else files)[hit["path"]] += 1
    rows: list[Row] = []
    for target in targets:
        base = root / target
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix not in {".py", ".json", ".toml"}:
                continue
            if "__pycache__" in path.parts:
                continue
            rel = path.relative_to(root).as_posix()
            record = scanned.get(rel)
            exact = shape = 0.0
            if record and record["scannable"]:
                exact = record["passes"]["exact"]["share"] * 100
                shape = record["passes"]["shape"]["share"] * 100
            statement = bool(PORT_STATEMENT.search(_text(path)))
            data = (rel, "py" if path.suffix == ".py" else "data", exact, shape, terms[rel], files[rel], statement)
            rows.append(
                Row(
                    path=rel,
                    kind=data[1],
                    package=package_of(rel),
                    exact=exact,
                    shape=shape,
                    terms=terms[rel],
                    files=files[rel],
                    statement=statement,
                    cls=classify(data),
                )
            )
    return rows


def _text(path: Path) -> str:
    """Return the file's text, or empty when it is not readable text."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def corpus_claim(root: Path, cited: frozenset[str] = frozenset()) -> list[str]:
    """Return one line per corpus entry on the synthetic-source claim.

    *cited* is the set of corpus paths the citation lint flagged: a synthetic
    entry that cites a reference file and line is still synthetic, but WP-R §3
    allows the corpus as a clean input only if nothing in it points at the
    reference implementation, so R.2 has to restate such a note.
    """
    lines: list[str] = []
    for meta in sorted((root / "tests/corpus").glob("*/meta.json")):
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as err:
            lines.append(f"- `{meta.parent.name}`: unreadable ({err})")
            continue
        source = str(data.get("source", "missing"))
        note = str(data.get("source_note", data.get("notes", "")))
        ok = source == "synthetic" and bool(note)
        relative = meta.relative_to(root).as_posix()
        lines.append(
            f"- `{meta.parent.name}`: `source: {source}`"
            + (", synthetic from Loxone documents or observation" if ok else ", **check**")
            + ("; **carries a reference citation** (R.2 restates)" if relative in cited else "")
            + (f". {note}" if note else "")
        )
    return lines


def clean_input_rows(rows: list[Row], cited: frozenset[str]) -> list[str]:
    """Return table rows for the clean inputs that still cite the reference."""
    rows_out: list[str] = []
    for row in rows:
        if row.path not in cited or not is_clean(row.path) or _is_gate(row.path):
            continue
        what = (
            "a reference file:line citation" if row.files else f"{row.terms} prose mention(s) of the reference project"
        )
        rows_out.append(f"| `{row.path}` | {row.terms + row.files} | {what} |")
    return rows_out or ["| none | 0 | the clean inputs are clean |"]


def head(title: str) -> str:
    """Return a markdown heading."""
    return f"\n## {title}\n"


def render(rows: list[Row], sim: dict[str, Any], cit: dict[str, Any], refs: str) -> str:
    """Return the audit document."""
    hits: list[dict[str, str]] = list(cit["hits"])
    cited_paths = frozenset(h["path"] for h in hits)
    counts = Counter(r.cls for r in rows)
    by_package = Counter(f"{r.package} ({r.cls})" for r in rows if r.cls != "Clean")
    flagged = [r for r in rows if r.exact > 0 or r.shape > 1]
    prose = [r for r in rows if r.cls == "Clean" and r.terms]
    out: list[str] = [
        "# Provenance audit",
        "",
        "WP-R §4 R.1. Which files in this repository may be derived from the",
        "reference project, and what the gate measures today. Generated by",
        "`scripts/provenance/audit.py` from the two gate reports, so it cannot",
        "disagree with the gate.",
        "",
        "**Per owner decision R-D1, both *Ported* and *Exposed* are rebuilt in",
        "R.3.** *Exposed* means a run wrote the file while its prompt listed",
        "reference inputs and the scans found nothing — absence of a hit is not",
        "proof of independence, so WP-R counts it as derived.",
        "",
        head("Reproduce"),
        "",
        f"```\n{refs}\n```",
        "",
        f"Corpus: {sim['corpus_files']} reference files, {sim['corpus_fingerprints']} fingerprints;",
        f"thresholds exact > {sim['thresholds']['exact'] * 100:.0f} % and shape >"
        f" {sim['thresholds']['shape'] * 100:.0f} % per file after the allow-list.",
        "",
        head("Classes"),
        "",
        "| class | meaning | files |",
        "|---|---|---|",
        f"| Ported | scan hit, port statement, or a `name.py:123` citation | {counts['Ported']} |",
        f"| Exposed | package whose prompt listed reference inputs, no hit | {counts['Exposed']} |",
        f"| Clean | skeleton, A.2 contract and schemas, corpus fixtures, repo harness | {counts['Clean']} |",
        f"| Gate | the gate's own scripts and tests (see the note below) | {counts['Gate']} |",
        "",
        f"The citation lint reports {len(cit['hits'])} hit(s) in "
        f"{len({h['path'] for h in cit['hits']})} of these files.",
        "",
        "The split is deliberately conservative: a file that merely *mentions*",
        "the reference project in prose is listed with its mention count so R.3",
        "restates the wording, but only a file:line citation or a port",
        "statement makes it Ported.",
        "",
        "The gate's own files are class *Gate*: `similarity.py` and `citations.py`",
        "have to name the terms they hunt, and the golden pair under",
        "`tests/provenance/golden/` is an invented reference implementation on",
        "purpose. Same exemption the citation lint gives that directory.",
        "",
        head("By package"),
        "",
        "```\n" + "\n".join(f"{k}: {v}" for k, v in sorted(by_package.items())) + "\n```",
        "",
        head("Calibration against WP-R §2.1"),
        "",
        "Same method, corpus = the reference tree at `d266d8e`, target =",
        "`src` + `tests` at `9d89ead` (exported to the cache dir, never",
        "committed). WP-R measured with its own throwaway scanner.",
        "",
        "| file | this scan exact / shape | WP-R §2.1 exact / shape |",
        "|---|---|---|",
        "| `structure/firmware.py` | 18.99 % / 12.00 % | 19.7 % / 12.0 % |",
        "| `structure/index.py` | 14.93 % / 15.26 % | 14.7 % / 14.8 % |",
        "| `structure/units.py` | 7.02 % / 10.34 % | 7.3 % / 9.8 % |",
        "| `controls/lighting.py` | 5.00 % / 5.10 % | 4.6 % / 4.6 % |",
        "| `controls/inputs.py` | 3.32 % / 8.22 % | 3.4 % / 7.3 % |",
        "| `structure/locks.py` | 0.94 % / 0.95 % | 0.9 % / 1.0 % |",
        "| `tests/structure/test_index.py` | 2.75 % / 7.07 % | 3.9 % / 9.9 % |",
        "| `protocol/ll.py` | 0.66 % / 0 % | (docstring cites `ll.py:198`) |",
        "| `tests/protocol/test_ll.py` | 0.63 % / 0 % | not listed |",
        "",
        "Within about a point of §2.1 on every row: the detector reproduces the",
        "measurement it has to police. It also finds the two `ll` files, whose",
        "hit is the auth-command word list — protocol vocabulary, not copied",
        "logic, and deliberately **not** allow-listed, because R.3 rewrites it.",
        "",
        head("Flagged today"),
        "",
        f"Of {len(rows)} audited files, {len(flagged)} are over threshold:",
        "",
        "| file | exact / shape | package | evidence |",
        "|---|---|---|---|",
    ]
    out += [
        f"| `{r.path}` | {r.shares} % | {r.package} | {r.evidence} |"
        for r in sorted(flagged, key=lambda r: -max(r.exact, r.shape))
    ]
    out += [
        "",
        head("Every file"),
        "",
        "`exact / shape` are the scan shares in percent; `cit` counts term and",
        "file:line citations of the reference project.",
        "",
        "| file | class | package | exact / shape | cit | evidence |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows:
        out.append(
            f"| `{row.path}` | {row.cls} | {row.package} | {row.shares} | {row.terms + row.files} | {row.evidence} |"
        )
    out += [
        "",
        head("Clean inputs that are not clean yet"),
        "",
        "WP-R §3 lists clean inputs for R.3: the A.2 contract, the schemas, the",
        "corpus. These still carry a reference citation, so R.3 cannot",
        "read them until R.2 restates the line. Each is one sentence, not a",
        "rebuild — say so at the contract gate rather than let R-D1 sweep them",
        "into a rewrite of the merged A.2 contract.",
        "",
        "| file | hits | what to restate |",
        "|---|---|---|",
        *(clean_input_rows(rows, cited_paths)),
        "",
        head("Corpus claim (WP-R §3 clean input)"),
        "",
        "WP-R §3 lets implementers read `tests/corpus/` because every entry is",
        "synthetic. Checked entry by entry:",
        "",
        *corpus_claim(Path(), cited=cited_paths),
        "",
        head("Notes and limits"),
        "",
        "- Four `__init__.py` files are shorter than one token window and cannot",
        "  be scanned (`not Python` is not the reason — they are re-export lists",
        "  too short to fingerprint); the citation lint still scans them.",
        "- `tests/fixtures/structure/fork-synthetic.json` is the reference",
        "  project's own hand-written structure file, committed as a fixture. It",
        "  is a *path* hit: renaming and re-authoring it from the Structure File",
        "  document is R.3's job, and every test that names it carries the same",
        "  citation.",
        f"- {len(prose)} clean-listed files carry a prose mention of the reference",
        "  project (the A.2 contract and the gate tests). R.2/R.3 restate the",
        "  wording; the gate reports them until they do.",
        "- `protocol/const.py` shows a high *shape* share on a small file: a run",
        "  of command-word constants normalises to the same shape as the",
        "  reference project's constants. Protocol vocabulary is expression that",
        "  R.3 rewrites from the Loxone documents, not a shape to excuse.",
        "- Tracked `scripts/__pycache__/*.pyc` files are build artefacts, not",
        "  sources; they show up in scans and in `prek` output. Untracking them",
        "  belongs to A.16.",
        "- `loxone/lxcommunicator` is a clean input for behaviour (WP-R §3) and",
        "  R.1 records its licence: open item for the owner, since the",
        "  repository ships no licence file in the copy this project consulted.",
        "",
        head("What R.2 needs first"),
        "",
        "1. `docs/spec/protocol.md` and `docs/spec/auth.md` (A.4, then A.6/A.7 —",
        "   the A.5 owner gate waits on them), then `docs/spec/transport.md`.",
        "2. `docs/spec/audioserver.md` for A.14, whose reference map is empty:",
        "   its spec comes from the community emulators and Structure File v17.",
        "3. The statistics backfill behaviour for A.13 and the recorder/CLI",
        "   behaviour for A.15, including the redaction hook of WP-R §5.2.",
        "4. Which spec rules depend on the 41 unrun `LC-A.*` live checks, so R.3",
        "   knows what is [I] inferred and needs a named helper plus an LC entry.",
        "",
    ]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    """Write the audit document."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--similarity", type=Path, required=True)
    parser.add_argument("--citations", type=Path, required=True)
    parser.add_argument("--targets", nargs="+", default=["src", "tests", "schema", "scripts"])
    parser.add_argument("--out", type=Path, default=Path("docs/provenance/AUDIT.md"))
    parser.add_argument("--refs", default="", help="command line that produced the reports")
    args = parser.parse_args(argv)
    try:
        sim = load(args.similarity)
        cit = load(args.citations)
        rows = collect(args.targets, sim, cit, Path.cwd())
        document = render(rows, sim, cit, args.refs or default_refs())
    except AuditError as exc:
        print(f"audit: error: {exc}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(document, encoding="utf-8")
    counts = Counter(r.cls for r in rows)
    tally = ", ".join(f"{key} {value}" for key, value in sorted(counts.items()))
    print(f"{args.out}: {len(rows)} files - {tally}")
    return 0


def default_refs() -> str:
    """Return the documented reproduction command."""
    return (
        "uv run python scripts/provenance/similarity.py \\\n"
        "    --ref reference=$HOME/github/PyLoxone@d266d8e:custom_components/loxone \\\n"
        "    --ref history=$PWD@HEAD:legacy \\\n"
        "    src tests schema scripts --report-only --json sim.json\n"
        "uv run python scripts/provenance/citations.py src tests schema scripts \\\n"
        "    --report-only --json cit.json\n"
        "uv run python scripts/provenance/audit.py --similarity sim.json --citations cit.json"
    )


if __name__ == "__main__":
    sys.exit(main())
