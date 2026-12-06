"""Read the documented state words of each control type out of ``docs/spec/controls``.

The anonymiser's schema (:mod:`aioloxone._anonymise_schema`) keeps a state-map
key only when the controls spec documents that word for the control's type.
The library ships without ``docs/``, so the schema carries the table as a
literal; ``tests/test_anonymise_schema.py`` regenerates it with this reader and
asserts the literal is exactly what the spec says (one source of truth).

The rule, stated once: a control type's words are the back-quoted lower-camel
identifiers of the spec section(s) that name the type in their ``##`` heading,
including their ``###`` subsections; a family file without per-type headings
gives its words to the types it covers (:data:`FAMILY_FILES`). Sections that
list what must *not* exist (``Fiction ...``) and the improvement lists are
skipped, and so are a handful of words that are JSON or Python spellings in the
prose, never wire keys (:data:`NOT_WIRE_WORDS`).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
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
#: Prose spellings that are not wire keys.
NOT_WIRE_WORDS: frozenset[str] = frozenset({"true", "false", "null", "str", "int", "repr", "object"})
_SKIPPED_HEADING = re.compile(r"Improvements|Fiction")
_WORD = re.compile(r"`([a-z][A-Za-z0-9]*)`")
_TYPE_NAME = re.compile(r"[A-Z][A-Za-z0-9]+")


def _sections(text: str) -> Iterable[tuple[str, str]]:
    """Yield ``(level-2 heading, body including its subsections)``."""
    parts = re.split(r"(?m)^## (.*)$", text)
    yield "", parts[0]
    for index in range(1, len(parts), 2):
        yield parts[index].strip(), parts[index + 1]


def _words(body: str) -> set[str]:
    kept = re.split(r"(?m)^### .*(?:Improvements|Fiction).*$", body)[0]
    return {word for word in _WORD.findall(kept) if word not in NOT_WIRE_WORDS}


def documented_states(spec: Path, known_types: Iterable[str] = ()) -> Mapping[str, frozenset[str]]:
    """Return ``{control type: documented words}`` read from the controls spec files."""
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
            for name in types:
                table.setdefault(name, set()).update(_words(body))
    return {name: frozenset(words) for name, words in table.items()}
