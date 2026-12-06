"""The synthetic stand-in for the retired real-house recording (owner decision 2026-12-06).

``tests/corpus/session-synthetic`` has the shape of an ``aioloxone record``
entry — a ``structure.json`` beside the stream after ``enablebinstatusupdate``
— built from the spec's tables alone. It takes over what the recording
``house-2026-11-11`` exercised in the corpus-wide tests (schema validation,
the loader, strict and logical replay, the fake serving an entry's own
structure) and adds what only a recorder-shaped entry can show: every state
in its tables belongs to its structure, and the anonymiser passes it through
its own self-check. The guard at the end keeps the corpus synthetic.
"""

from __future__ import annotations

import json
from pathlib import Path

from aioloxone.anonymise import Anonymiser
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.tables import decode_text_table, decode_value_table
from aioloxone.structure import parse_structure
from aioloxone.testing.corpus import load_all_corpora, load_corpus
from aioloxone.testing.replay import decode_frames

CORPUS = Path(__file__).resolve().parent
ENTRY = CORPUS / "session-synthetic"
#: Recorded entries still in the tree until the owner applies the retirement patch
#: (``docs/provenance/proposed-patches/51-p11d-retire-house-recording.patch`` empties it).
RETIRED: frozenset[str] = frozenset({"house-2026-11-11"})


def _table_records() -> list[tuple[int, str, object]]:
    records: list[tuple[int, str, object]] = []
    for frame in load_corpus(ENTRY).frames:
        if frame.kind != "binary" or frame.direction != "in":
            continue
        identifier, payload = frame.header_bytes()[1], frame.payload_bytes()
        if identifier == MessageType.VALUE_TABLE:
            records.extend((identifier, entry.uuid, entry.value) for entry in decode_value_table(payload))
        elif identifier == MessageType.TEXT_TABLE:
            records.extend((identifier, entry.uuid, entry.text) for entry in decode_text_table(payload))
    return records


def test_the_entry_is_synthetic_and_carries_a_structure() -> None:
    corpus = load_corpus(ENTRY)
    assert corpus.meta.source == "synthetic"
    assert corpus.structure is not None
    assert {frame.direction for frame in corpus.frames} == {"in", "out"}


def test_every_table_state_belongs_to_the_structure() -> None:
    structure = json.loads((ENTRY / "structure.json").read_text(encoding="utf-8"))
    parsed = parse_structure(structure)
    bound = {uuid.lower() for control in parsed.controls.values() for uuid in control.states.values()}
    bound |= {uuid.lower() for uuid in structure["globalStates"].values()}

    records = _table_records()

    assert len(records) == 8  # six values, one text, one later update (the entry's notes)
    assert {uuid.lower() for _, uuid, _ in records} <= bound


def test_the_stream_decodes_in_both_frame_forms() -> None:
    frames = load_corpus(ENTRY).frames
    assert decode_frames(frames, strict=True) == decode_frames(frames, strict=False)


def test_the_anonymiser_keeps_its_documented_readings_and_passes_its_own_check() -> None:
    corpus = load_corpus(ENTRY)
    assert corpus.structure is not None
    anonymiser = Anonymiser("synthetic-entry")
    document = anonymiser.structure(corpus.structure)
    outputs = [
        anonymiser.frame(frame.header_bytes() + frame.payload_bytes())
        for frame in corpus.frames
        if frame.kind == "binary" and frame.direction == "in"
    ]

    anonymiser.self_check(*outputs, structure=document)
    values = [
        entry.value
        for output in outputs
        if isinstance(output, bytes) and output[1] == MessageType.VALUE_TABLE
        for entry in decode_value_table(output[8:])
    ]
    assert values == [50.0, 21.5, 0.25, 0.0, 0.0, 0.0, 75.0]  # documented readings kept; sunrise/sunset 0 already


def test_the_corpus_holds_no_recording_of_real_hardware() -> None:
    recorded = {corpus.name for corpus in load_all_corpora(CORPUS) if corpus.meta.source != "synthetic"}
    assert recorded <= RETIRED, "a recording of real hardware is never committed; the corpus is synthetic only"
