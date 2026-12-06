"""Read the documented state words of each control type out of ``docs/spec/controls``.

The anonymiser's schema (:mod:`aioloxone._anonymise_schema`) keeps a state-map
key only when the controls spec documents that word *as a state* for the
control's type. The library ships without ``docs/``, so the schema carries the
table as a literal; ``tests/test_anonymise_schema.py`` regenerates it with this
reader and asserts the literal is exactly what the spec says (one source of truth).

The rule, stated once (review P.11c item 1): a word is a state only when a
**state table** of the type's section lists it — the ``Wire key`` cell of a
``Role | Wire key`` table (a row whose role is ``details`` lists detail fields,
not states, and is skipped; a ``Control`` column names the type of the row,
``both`` every type of the section), or the ``States`` cell of a
``Type | States`` table. Command words, detail fields and every other
back-quoted word of the prose are never states. A family file without
per-type headings gives its tables to the types it covers
(:data:`FAMILY_FILES`). Sections listing what must *not* exist (``Fiction ...``)
and the improvement lists are skipped.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping
    from pathlib import Path

#: Family files whose sections are not headed by type names.
FAMILY_FILES: dict[str, tuple[str, ...]] = {
    "audio.md": ("AudioZoneV2",),
    "intercom.md": ("Intercom", "IntercomV2"),
    "irrigation.md": ("Irrigation",),
    "ventilation.md": ("Ventilation",),
    "daytimer.md": ("Daytimer", "IRCDaytimer", "IRCV2Daytimer", "PoolDaytimer"),
}
#: Headings that cover types they do not spell out.
HEADING_TYPES: dict[str, tuple[str, ...]] = {
    "Central shading objects": ("CentralJalousie", "CentralGate", "CentralWindow"),
}
#: Files that document no control type (system diagnostics, the weather section).
NO_TYPES: frozenset[str] = frozenset({"README.md", "system.md", "weather.md"})
_SKIPPED_HEADING = re.compile(r"Improvements|Fiction")
#: A wire word alone in its back-quotes: ``details.x`` and ``a[].b`` are not state keys.
_WORD = re.compile(r"`([a-z][A-Za-z0-9]*)`")
_TYPE_NAME = re.compile(r"[A-Z][A-Za-z0-9]+")
_DETAILS_ROLE = "details"


def _sections(text: str) -> Iterable[tuple[str, str]]:
    """Yield ``(level-2 heading, body including its subsections)``."""
    parts = re.split(r"(?m)^## (.*)$", text)
    yield "", parts[0]
    for index in range(1, len(parts), 2):
        yield parts[index].strip(), parts[index + 1]


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _tables(body: str) -> Iterator[tuple[list[str], list[list[str]]]]:
    """Yield ``(header cells, rows)`` of every markdown table in ``body``."""
    lines = body.splitlines()
    index = 0
    while index < len(lines):
        if lines[index].startswith("|") and index + 1 < len(lines) and re.fullmatch(r"\|[-:| ]+\|?", lines[index + 1]):
            header = _cells(lines[index])
            rows: list[list[str]] = []
            index += 2
            while index < len(lines) and lines[index].startswith("|"):
                rows.append(_cells(lines[index]))
                index += 1
            yield header, rows
        else:
            index += 1


def _state_rows(body: str, types: tuple[str, ...]) -> Iterator[tuple[str, set[str]]]:
    """Yield ``(control type, state words)`` of every state table row in ``body``."""
    for header, rows in _tables(body):
        if "Wire key" in header:
            key, role = header.index("Wire key"), header.index("Role")
            control = header.index("Control") if "Control" in header else None
            for row in rows:
                if len(row) < len(header) or row[role].casefold() == _DETAILS_ROLE:  # a `|` in a later cell adds cells
                    continue
                words = set(_WORD.findall(row[key]))
                owners = types if control is None or row[control] == "both" else (row[control],)
                for name in owners:
                    yield name, words
        elif "States" in header and "Type" in header:
            states, kind = header.index("States"), header.index("Type")
            for row in rows:
                if len(row) >= len(header):
                    yield row[kind].strip("`"), set(_WORD.findall(row[states]))


def documented_states(spec: Path, known_types: Iterable[str] = ()) -> Mapping[str, frozenset[str]]:
    """Return ``{control type: documented state words}`` read from the controls spec's state tables."""
    known = set(known_types) | {name for names in FAMILY_FILES.values() for name in names}
    table: dict[str, set[str]] = {}
    for path in sorted(spec.glob("*.md")):
        if path.name in NO_TYPES:
            continue
        family = FAMILY_FILES.get(path.name)
        for heading, body in _sections(path.read_text(encoding="utf-8")):
            if not heading or _SKIPPED_HEADING.search(heading):
                continue
            if family is not None:
                types: tuple[str, ...] = family
            else:
                types = HEADING_TYPES.get(heading, ()) or tuple(
                    name for name in _TYPE_NAME.findall(heading) if name in known
                )
            kept = re.split(r"(?m)^### .*(?:Improvements|Fiction).*$", body)[0]
            for name, words in _state_rows(kept, types):
                if words:
                    table.setdefault(name, set()).update(words)
    return {name: frozenset(words) for name, words in table.items()}
