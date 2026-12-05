"""Conformance-corpus loader (format: ``docs/corpus.md``, schema: ``schema/corpus-v1.json``).

A corpus entry is one directory under ``tests/corpus/<name>/`` holding
recorded or synthetic wire frames plus the decoded events and command
encodings a conforming implementation must produce. The loader validates
the shape *structurally* (stdlib only — this ships in the library); the
authoritative validation is ``schema/corpus-v1.json``, run for every entry
by ``tests/test_corpus_schema.py`` (and by CI). A.5 builds the
replay-driven fake Miniserver on top of this; the owner's A.15 recording
step runs the same test before committing a captured corpus.
"""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

__all__ = [
    "CORPUS_EXPECTED_TYPES",
    "CORPUS_SCHEMA_VERSION",
    "HASH_PLACEHOLDER",
    "CommandRecord",
    "Corpus",
    "CorpusError",
    "CorpusFrame",
    "CorpusMeta",
    "ExpectedEvent",
    "load_all_corpora",
    "load_corpus",
]

#: The strict header size enforced by ``aioloxone.protocol.framing`` (WP-A.3);
#: inlined here so the stdlib loader has no import on the protocol layer.
_HEADER_BYTES = 8

CORPUS_SCHEMA_VERSION = 1

#: The literal a corpus command line writes in a credential-hash position
#: (``docs/spec/testing.md`` §6.2, contract-gate item CG-4): a real hash is a
#: secret and a stable one a replayable credential. This is the one place the
#: string exists (testing §10); the fake's replay matcher reads it from here and
#: ``schema/corpus-v1.json`` cites it.
HASH_PLACEHOLDER = "{hash}"

#: The complete ``expected.jsonl`` type enum of ``schema/corpus-v1.json``
#: ($defs/Expected.properties.type.enum). ``tests/test_corpus_schema.py``
#: pins this tuple to the schema file so loader and schema cannot drift
#: when work packages extend the event types (WP-A.3 contract-review
#: finding 2). ``"state"`` is corpus-only; every other tag is a contract
#: event type (docs/corpus.md).
CORPUS_EXPECTED_TYPES: tuple[str, ...] = (
    "state",
    "connection",
    "structure_changed",
    "auth_required",
    "token_changed",
    "text_state",
    "daytimer",
    "weather",
    "slots_exhausted",
    "out_of_service",
)

_SOURCES = ("synthetic", "recorded")
_EVIDENCE = ("D", "O")
_GENERATIONS = ("gen1", "gen2", "go", "compact")
_DIRS = ("in", "out")
_KINDS = ("text", "binary")
_EXPECTED_TYPES = CORPUS_EXPECTED_TYPES


class CorpusError(ValueError):
    """A corpus entry is missing, malformed or violates schema v1.

    ``CorpusError`` messages are readable on purpose (``<entry>:
    frames.jsonl:3: ...``): A.15's recording step runs the corpus tests and
    the owner reads exactly this output.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class CorpusMeta:
    """``meta.json`` of one corpus entry."""

    schema: int
    source: str
    date: str
    evidence: str
    redaction_tool: str
    redaction_version: str
    firmware: str | None = None
    generation: str | None = None
    notes: str = ""

    @property
    def recorded(self) -> bool:
        """True when the frames come from a real device (must be redacted)."""
        return self.source == "recorded"


@dataclass(frozen=True, slots=True, kw_only=True)
class CorpusFrame:
    """One logical wire frame (header and payload of one message together)."""

    t: float
    direction: str
    kind: str
    text: str | None = None
    header_b64: str | None = None
    payload_b64: str | None = None
    line: int = 0

    def header_bytes(self) -> bytes:
        """Decode ``header_b64`` (empty bytes for text frames)."""
        return _decode(self.header_b64)

    def payload_bytes(self) -> bytes:
        """Decode the payload (``text`` encoded, or ``payload_b64``; empty when absent)."""
        if self.kind == "text":
            # _parse_frame guarantees a string for kind=text; direct construction
            # with no text yields the empty payload rather than an AttributeError.
            return (self.text or "").encode()
        return _decode(self.payload_b64)


@dataclass(frozen=True, slots=True, kw_only=True)
class ExpectedEvent:
    """One ``expected.jsonl`` line: a decoded event in contract shape."""

    type: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    line: int = 0

    @property
    def uuid(self) -> str | None:
        """The state/control uuid for uuid-keyed events, else None."""
        value = self.payload.get("uuid")
        return str(value) if value is not None else None


@dataclass(frozen=True, slots=True, kw_only=True)
class CommandRecord:
    """One ``commands.jsonl`` line: a command call and its wire form."""

    call: Mapping[str, Any]
    wire: str
    secured: bool = False
    line: int = 0

    @property
    def uuid(self) -> str:
        """The control uuid of the recorded call."""
        return str(self.call["uuid"])

    @property
    def action(self) -> str:
        """The action of the recorded call."""
        return str(self.call["action"])


@dataclass(frozen=True, slots=True, kw_only=True)
class Corpus:
    """A validated corpus entry, ready for replay (A.5) and conformance tests."""

    name: str
    directory: Path
    meta: CorpusMeta
    frames: tuple[CorpusFrame, ...] = ()
    """The recorded frames, in arrival order."""
    expected: tuple[ExpectedEvent, ...] = ()
    """The events a faithful client must surface for these frames."""
    commands: tuple[CommandRecord, ...] = ()
    """The command calls the corpus expects, each paired with its wire form.

    Expected calls from docs/corpus.md, not observed traffic.
    """
    structure: Mapping[str, Any] | None = None

    def iter_frames(self) -> Iterator[CorpusFrame]:
        """Iterate the wire frames in session order."""
        return iter(self.frames)

    def iter_expected(self) -> Iterator[ExpectedEvent]:
        """Iterate the expected decoded events in order."""
        return iter(self.expected)

    def iter_commands(self) -> Iterator[CommandRecord]:
        """Iterate the recorded command encodings in order."""
        return iter(self.commands)


def _decode(blob: str | None) -> bytes:
    if blob is None:
        return b""
    try:
        return base64.b64decode(blob, validate=True)
    except (binascii.Error, ValueError) as exc:
        msg = f"invalid base64: {exc}"
        raise CorpusError(msg) from exc


def _load_jsonl(path: Path, entry: str) -> list[tuple[dict[str, Any], int]]:
    rows: list[tuple[dict[str, Any], int]] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        msg = f"{entry}: cannot read {path.name}: {exc}"
        raise CorpusError(msg) from exc
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            msg = f"{entry}: {path.name}:{number}: not JSON: {exc}"
            raise CorpusError(msg) from exc
        if not isinstance(row, dict):
            msg = f"{entry}: {path.name}:{number}: expected an object"
            raise CorpusError(msg)
        rows.append((row, number))
    return rows


def _require(row: Mapping[str, Any], key: str, where: str) -> Any:
    if key not in row:
        msg = f"{where}: missing {key!r}"
        raise CorpusError(msg)
    return row[key]


def _parse_meta(entry: str, directory: Path) -> CorpusMeta:
    path = directory / "meta.json"
    if not path.is_file():
        msg = f"{entry}: meta.json is required"
        raise CorpusError(msg)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"{entry}: meta.json unreadable: {exc}"
        raise CorpusError(msg) from exc
    if not isinstance(raw, dict):
        msg = f"{entry}: meta.json must be an object"
        raise CorpusError(msg)
    version = _require(raw, "schema", f"{entry}: meta.json")
    if version != CORPUS_SCHEMA_VERSION:
        msg = f"{entry}: meta.json: unsupported corpus schema {version!r} (this loader speaks {CORPUS_SCHEMA_VERSION})"
        raise CorpusError(msg)
    source = _require(raw, "source", f"{entry}: meta.json")
    if source not in _SOURCES:
        msg = f"{entry}: meta.json: source must be one of {_SOURCES}, got {source!r}"
        raise CorpusError(msg)
    evidence = _require(raw, "evidence", f"{entry}: meta.json")
    if evidence not in _EVIDENCE:
        msg = f"{entry}: meta.json: evidence must be one of {_EVIDENCE}, got {evidence!r}"
        raise CorpusError(msg)
    date = str(_require(raw, "date", f"{entry}: meta.json"))
    generation = raw.get("generation")
    if generation is not None and generation not in _GENERATIONS:
        msg = f"{entry}: meta.json: generation must be one of {_GENERATIONS}, got {generation!r}"
        raise CorpusError(msg)
    redaction = _require(raw, "redaction", f"{entry}: meta.json")
    if not isinstance(redaction, dict) or "tool" not in redaction:
        msg = f"{entry}: meta.json: redaction must be an object with a 'tool' key"
        raise CorpusError(msg)
    firmware = raw.get("firmware")
    if source == "recorded" and (firmware is None or generation is None):
        msg = f"{entry}: recorded entries must name firmware and generation"
        raise CorpusError(msg)
    return CorpusMeta(
        schema=CORPUS_SCHEMA_VERSION,
        source=source,
        date=date,
        evidence=evidence,
        redaction_tool=str(redaction["tool"]),
        redaction_version=str(redaction.get("version", "")),
        firmware=None if firmware is None else str(firmware),
        generation=None if generation is None else str(generation),
        notes=str(raw.get("notes", "")),
    )


def _parse_frame(row: Mapping[str, Any], number: int, entry: str) -> CorpusFrame:
    where = f"{entry}: frames.jsonl:{number}"
    t = _require(row, "t", where)
    if not isinstance(t, int | float) or isinstance(t, bool) or t < 0:
        msg = f"{where}: t must be a non-negative number, got {t!r}"
        raise CorpusError(msg)
    direction = _require(row, "dir", where)
    if direction not in _DIRS:
        msg = f"{where}: dir must be one of {_DIRS}, got {direction!r}"
        raise CorpusError(msg)
    kind = _require(row, "kind", where)
    if kind not in _KINDS:
        msg = f"{where}: kind must be one of {_KINDS}, got {kind!r}"
        raise CorpusError(msg)
    text = row.get("text")
    header_b64 = row.get("header_b64")
    payload_b64 = row.get("payload_b64")
    if kind == "text" and not isinstance(text, str):
        msg = f"{where}: kind=text requires a string 'text'"
        raise CorpusError(msg)
    if kind == "binary" and header_b64 is None:
        msg = f"{where}: kind=binary requires 'header_b64' (the 8-byte header, docs/corpus.md)"
        raise CorpusError(msg)
    frame = CorpusFrame(
        t=float(t),
        direction=str(direction),
        kind=str(kind),
        text=None if text is None else str(text),
        header_b64=None if header_b64 is None else str(header_b64),
        payload_b64=None if payload_b64 is None else str(payload_b64),
        line=number,
    )
    try:
        frame.header_bytes()
        frame.payload_bytes()
    except CorpusError as exc:
        msg = f"{where}: {exc}"
        raise CorpusError(msg) from exc
    if kind == "binary":
        header = frame.header_bytes()
        if len(header) != _HEADER_BYTES:
            # The framing decoder refuses any other size (WP-A.3); refuse
            # it here too so a bad entry fails with the readable
            # "<entry>: <file>:<line>" message instead of a decode error.
            msg = f"{where}: header_b64 must decode to the 8-byte header, got {len(header)} bytes"
            raise CorpusError(msg)
    return frame


def _parse_expected(row: Mapping[str, Any], number: int, entry: str) -> ExpectedEvent:
    where = f"{entry}: expected.jsonl:{number}"
    event_type = _require(row, "type", where)
    if event_type not in _EXPECTED_TYPES:
        msg = f"{where}: unknown expected event type {event_type!r} (docs/corpus.md lists {_EXPECTED_TYPES})"
        raise CorpusError(msg)
    if event_type == "state" and ("uuid" not in row or "value" not in row):
        msg = f"{where}: type=state requires 'uuid' and 'value'"
        raise CorpusError(msg)
    return ExpectedEvent(type=str(event_type), payload=dict(row), line=number)


def _parse_command(row: Mapping[str, Any], number: int, entry: str) -> CommandRecord:
    where = f"{entry}: commands.jsonl:{number}"
    call = _require(row, "call", where)
    if not isinstance(call, dict) or "uuid" not in call or "action" not in call:
        msg = f"{where}: call must be an object with 'uuid' and 'action'"
        raise CorpusError(msg)
    wire = _require(row, "wire", where)
    secured = row.get("secured", False)
    if not isinstance(wire, str) or not isinstance(secured, bool):
        msg = f"{where}: wire must be a string and secured a boolean"
        raise CorpusError(msg)
    addressed = f"jdev/sps/io/{call['uuid']}" in wire.replace("jdev/sps/ios/", "jdev/sps/io/")
    if HASH_PLACEHOLDER not in wire and not addressed:
        # Unsecured wire forms must name the control they address; secured
        # forms carry the {hash} placeholder instead of a real secret hash.
        msg = f"{where}: wire {wire!r} does not address the call's uuid (use {{hash}} for secured commands)"
        raise CorpusError(msg)
    return CommandRecord(call=dict(call), wire=wire, secured=secured, line=number)


def load_corpus(path: Path | str) -> Corpus:
    """Load and structurally validate one corpus entry directory.

    Raises :class:`CorpusError` with an ``<entry>: <file>:<line>: reason``
    message for the first violation. ``jsonschema`` validation against
    ``schema/corpus-v1.json`` happens in the test suite, not here (the
    library carries no validation dependency).
    """
    directory = Path(path)
    entry = directory.name
    if not directory.is_dir():
        msg = f"{entry}: not a directory: {directory}"
        raise CorpusError(msg)
    meta = _parse_meta(entry, directory)

    frames = tuple(_parse_frame(row, n, entry) for row, n in _load_jsonl(directory / "frames.jsonl", entry))

    expected_path = directory / "expected.jsonl"
    expected: tuple[ExpectedEvent, ...] = ()
    if expected_path.is_file():
        expected = tuple(_parse_expected(row, n, entry) for row, n in _load_jsonl(expected_path, entry))

    commands_path = directory / "commands.jsonl"
    commands: tuple[CommandRecord, ...] = ()
    if commands_path.is_file():
        commands = tuple(_parse_command(row, n, entry) for row, n in _load_jsonl(commands_path, entry))

    structure: Mapping[str, Any] | None = None
    structure_path = directory / "structure.json"
    if structure_path.is_file():
        try:
            loaded = json.loads(structure_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            msg = f"{entry}: structure.json is not valid JSON: {exc}"
            raise CorpusError(msg) from exc
        if not isinstance(loaded, dict):
            msg = f"{entry}: structure.json must be an object"
            raise CorpusError(msg)
        structure = loaded

    return Corpus(
        name=entry,
        directory=directory,
        meta=meta,
        frames=frames,
        expected=expected,
        commands=commands,
        structure=structure,
    )


def load_all_corpora(root: Path | str = "tests/corpus") -> tuple[Corpus, ...]:
    """Load every corpus entry under ``root``, sorted by name."""
    root_path = Path(root)
    if not root_path.is_dir():
        return ()
    entries = sorted(p for p in root_path.iterdir() if p.is_dir() and not p.name.startswith("_"))
    return tuple(load_corpus(p) for p in entries)
