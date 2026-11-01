"""Corpus replay through the WP-A.3 framing decoders.

This is the test the A.2 report claimed and no test performed: it decodes
``tests/corpus/sample-minimal`` with the A.3 decoders and asserts the
documented uuids, values and padded text (REVIEW-A.2 finding 1). It then
replays every corpus entry in both frame forms — the strict two-message
wire form [D] and the logical recorded form (docs/corpus.md) — and pins
the loader's expected-type list to the schema enum (REVIEW-A.2 finding 2).
"""

from __future__ import annotations

import json
import struct
import uuid as uuid_module
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from aioloxone.protocol.framing import FrameDecoder, parse_header
from aioloxone.protocol.ll import BareJson, HtmlError, LLResponse, is_auth_response, parse_ll
from aioloxone.protocol.messages import KeepaliveReply, OutOfService, TextReply
from aioloxone.protocol.tables import decode_text_table, decode_value_table, uuid_from_bytes_le
from aioloxone.testing.corpus import CORPUS_EXPECTED_TYPES, Corpus, CorpusError, load_all_corpora, load_corpus
from aioloxone.testing.replay import decode_frames, to_expected

REPO_ROOT = Path(__file__).resolve().parents[2]

# the documented shapes of tests/corpus/sample-minimal (docs/corpus.md)
STATE_UUID = "c0ffee00-0001-0002-030405060708090a"
TEXT_UUID = "c0ffee01-0001-0002-030405060708090b"
ICON_UUID = "deadbeef-0001-0002-030405060708090c"


@pytest.fixture(scope="module")
def corpora() -> dict[str, Corpus]:
    """All corpus entries under tests/corpus, keyed by entry name."""
    return {corpus.name: corpus for corpus in load_all_corpora(REPO_ROOT / "tests" / "corpus")}


def test_sample_minimal_frames_have_the_documented_shapes(corpora: dict[str, Corpus]) -> None:
    frames = corpora["sample-minimal"].frames
    assert [f.line for f in frames] == [1, 2, 3]
    value_frame, text_frame, keepalive_frame = frames
    assert value_frame.header_bytes()[0] == 0x03
    assert value_frame.header_bytes()[1] == 2  # identifier 2: value table [D]
    assert text_frame.header_bytes()[1] == 3
    assert keepalive_frame.header_bytes()[1] == 6
    assert keepalive_frame.payload_bytes() == b""


def test_sample_minimal_value_frame_decodes_to_documented_uuid_and_value(corpora: dict[str, Corpus]) -> None:
    """[D] uuid wire order = uuid.UUID(bytes_le=...); value 23.5 float64 LE."""
    payload = corpora["sample-minimal"].frames[0].payload_bytes()
    raw_uuid, value = struct.unpack("<16sd", payload)
    parsed = uuid_module.UUID(bytes_le=raw_uuid)
    loxone_form = str(parsed)[:23] + str(parsed)[24:]  # 8-4-4-16 (v16.0 p.23)
    # decode with the A.3 decoder and cross-check against the raw interpretation
    (entry,) = decode_value_table(payload)
    assert entry.uuid == uuid_from_bytes_le(raw_uuid) == loxone_form == STATE_UUID
    assert str(parsed) == "c0ffee00-0001-0002-0304-05060708090a"  # plain str(uuid) is the wrong form
    assert value == 23.5
    assert entry.value == 23.5


def test_sample_minimal_text_frame_decodes_the_padded_text(corpora: dict[str, Corpus]) -> None:
    """[D] 14 text bytes; the record is padded to 52 = 16+16+4+16."""
    payload = corpora["sample-minimal"].frames[1].payload_bytes()
    (entry,) = decode_text_table(payload)
    assert entry.uuid == TEXT_UUID
    assert entry.icon_uuid == ICON_UUID
    assert entry.text == "synthetic text"
    assert struct.unpack_from("<I", payload, 32)[0] == 14  # length excludes the padding
    assert len(payload) == 52  # 36 + 14 padded up to 36 + 16 [D]


def test_sample_minimal_keepalive_and_out_of_service_headers(corpora: dict[str, Corpus]) -> None:
    """[D] identifier 6 stands alone; identifier 5 closes the socket after it."""
    keepalive = corpora["sample-minimal"].frames[2]
    assert parse_header(keepalive.header_bytes()).type.name == "KEEPALIVE"
    decoded = decode_frames([keepalive])
    assert decoded == [KeepaliveReply()]
    out_of_service = corpora["framing-out-of-service"].frames[1]
    assert decode_frames([out_of_service]) == [OutOfService()]


def test_sample_minimal_replay_matches_expected_jsonl(corpora: dict[str, Corpus]) -> None:
    corpus = corpora["sample-minimal"]
    expected = [json.loads(line) for line in (corpus.directory / "expected.jsonl").read_text().splitlines()]
    assert to_expected(corpus) == expected


# --------------------------------------------------------------------- per-entry replay
def _expected_lines(corpus: Corpus) -> list[dict[str, Any]]:
    path = corpus.directory / "expected.jsonl"
    if not path.is_file():
        return [dict(event.payload) for event in corpus.expected]
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


@pytest.mark.parametrize(
    "entry",
    [
        "framing-estimated",
        "framing-keepalive",
        "framing-out-of-service",
        "ll-dialects",
        "sample-minimal",
        "tables-daytimer",
        "tables-text-alignment",
        "tables-value-basic",
        "tables-weather",
    ],
)
def test_corpus_replay_yields_expected_events(entry: str, corpora: dict[str, Corpus]) -> None:
    corpus = corpora[entry]
    assert to_expected(corpus) == _expected_lines(corpus)
    assert to_expected(corpus, strict=False) == _expected_lines(corpus)


def test_strict_and_logical_replay_yield_identical_messages(corpora: dict[str, Corpus]) -> None:
    """The decoder accepts both forms and they must agree exactly."""
    for corpus in corpora.values():
        strict = decode_frames(corpus.frames, strict=True)
        logical = decode_frames(corpus.frames, strict=False)
        assert strict == logical, corpus.name


def test_outbound_frames_are_not_part_of_the_inbound_stream(corpora: dict[str, Corpus]) -> None:
    corpus = corpora["framing-keepalive"]
    assert any(frame.direction == "out" for frame in corpus.frames)
    assert decode_frames(corpus.frames) == [KeepaliveReply()]


# --------------------------------------------------------------------- ll-dialects entry
def test_ll_dialects_corpus_entry_decodes_all_dialects(corpora: dict[str, Corpus]) -> None:
    """[O] R4 §2.8 dialects, replayed from the corpus entry, not only from literals."""
    messages = decode_frames(corpora["ll-dialects"].frames)
    replies = []
    for message in messages:
        assert isinstance(message, TextReply)
        replies.append(parse_ll(message.text))
    getkey, command, readings, not_found, token = replies
    assert isinstance(getkey, LLResponse)
    assert (getkey.code, getkey.dialect.value) == (200, "lower_code_object")
    assert isinstance(getkey.value, dict)
    assert set(getkey.value) == {"key", "salt", "hashAlg"}
    assert isinstance(command, LLResponse)
    assert (command.code, command.value, command.dialect.value) == (200, "1.0", "upper_code_string")
    assert isinstance(readings, BareJson)
    assert isinstance(not_found, HtmlError)
    assert not_found.code == 404
    assert isinstance(token, BareJson)
    assert is_auth_response(getkey) is True
    assert is_auth_response(command) is False
    assert is_auth_response(BareJson.token_reply(str(token.data))) is True


# --------------------------------------------------------------------- loader/schema pin (finding 2)
def test_loader_expected_types_equal_the_corpus_schema_enum() -> None:
    """REVIEW-A.2 finding 2: loader and schema cannot drift silently."""
    schema = json.loads((REPO_ROOT / "schema" / "corpus-v1.json").read_text(encoding="utf-8"))
    enum = schema["$defs"]["Expected"]["properties"]["type"]["enum"]
    assert list(CORPUS_EXPECTED_TYPES) == enum
    # and the schema is a valid schema (cheap while we are here)
    Draft202012Validator.check_schema(schema)


def test_loader_rejects_a_header_that_is_not_eight_bytes(tmp_path: Path) -> None:
    """A.3 framing refuses non-8-byte headers, so the loader must too."""
    source = load_corpus(REPO_ROOT / "tests" / "corpus" / "sample-minimal")
    entry = tmp_path / "bad-header"
    entry.mkdir()
    (entry / "meta.json").write_text((source.directory / "meta.json").read_text())
    frame = json.loads((source.directory / "frames.jsonl").read_text().splitlines()[0])
    frame["header_b64"] = "AwIA"  # 3 bytes, not the 8-byte header
    (entry / "frames.jsonl").write_text(json.dumps(frame) + "\n")
    with pytest.raises(CorpusError, match="8-byte header"):
        load_corpus(entry)


def test_frame_decoder_rejects_the_same_bad_header() -> None:
    from aioloxone.errors import LoxoneProtocolError

    decoder = FrameDecoder()
    with pytest.raises(LoxoneProtocolError, match="without a pending header"):
        decoder.feed(b"\x03\x02")
