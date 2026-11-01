"""FrameDecoder and header tests (WP-A.3): the strict header→body state machine.

Wire rules [D] (*Communicating with the Miniserver* v16.0 p. 19-20) and
the strict sequencing the old fork learned the hard way (API-18, F#9).
Frames are built with ``struct`` from the documented layouts; headers use
synthetic lengths only.
"""

from __future__ import annotations

import logging
import struct
import uuid as uuid_module

import pytest

from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol.framing import (
    ESTIMATED_FLAG_BIT,
    FrameDecoder,
    FrameState,
    MessageHeader,
    MessageType,
    decode_frame_text,
    header_carries_body,
    header_is_estimated,
    parse_header,
)
from aioloxone.protocol.messages import (
    BinaryFile,
    KeepaliveReply,
    OutOfService,
    TextReply,
    ValueTable,
)
from aioloxone.protocol.tables import StateEntry


def header_bytes(ident: int, length: int, info: int = 0) -> bytes:
    return struct.pack("<BBBBI", 0x03, ident, info, 0, length)


def value_record(value_uuid: str, value: float) -> bytes:
    return uuid_module.UUID(value_uuid).bytes_le + struct.pack("<d", value)


UUID_A = "c0ffee00-0001-0002-030405060708090a"


# --------------------------------------------------------------------- parse_header
def test_parse_header_fields() -> None:
    """[D] byte 0 0x03, byte 1 identifier, byte 2 info, bytes 4-7 uint32 LE length."""
    header = parse_header(header_bytes(int(MessageType.VALUE_TABLE), 512))
    assert header == MessageHeader(type=MessageType.VALUE_TABLE, info=0, estimated=False, length=512)


def test_parse_header_rejects_wrong_magic() -> None:
    with pytest.raises(LoxoneProtocolError, match="0x03"):
        parse_header(b"\x07" + bytes(7))


@pytest.mark.parametrize("data", [b"\x03\x02\x00\x00", b"\x03\x02\x00\x00\x00\x00\x00\x00\x00"])
def test_parse_header_rejects_wrong_length(data: bytes) -> None:
    with pytest.raises(LoxoneProtocolError, match="8 bytes"):
        parse_header(data)


@pytest.mark.parametrize("ident", [8, 42, 255])
def test_parse_header_rejects_unknown_identifier(ident: int) -> None:
    with pytest.raises(LoxoneProtocolError, match="unknown header identifier"):
        parse_header(header_bytes(ident, 0))


def test_header_is_estimated_uses_bit_0() -> None:
    """[D] v16.0 p.20 "1st Bit: Estimated" (the fork's bit 7 is contradicted).

    Whether fw 17 gateways set bit 0 is unverified: LC-A.3-1.
    """
    assert header_is_estimated(0x01) is True
    assert header_is_estimated(0x00) is False
    assert header_is_estimated(0x80) is False  # the fork's reading of the same byte
    assert ESTIMATED_FLAG_BIT == 0x01


def test_parse_header_estimated_flag() -> None:
    assert parse_header(header_bytes(2, 999, info=0x01)).estimated is True


def test_header_carries_body_table() -> None:
    """[D] identifiers 5 and 6 stand alone; 0-4 and 7 carry a body."""
    assert header_carries_body(MessageType.TEXT)
    assert header_carries_body(MessageType.WEATHER_TABLE)
    assert not header_carries_body(MessageType.OUT_OF_SERVICE)
    assert not header_carries_body(MessageType.KEEPALIVE)


# --------------------------------------------------------------------- strict two-message form
def test_strict_header_then_body() -> None:
    decoder = FrameDecoder()
    record = value_record(UUID_A, 23.5)
    assert decoder.feed(header_bytes(2, len(record))) == []
    assert decoder.state is FrameState.AWAIT_BODY
    messages = decoder.feed(record)
    assert messages == [ValueTable(entries=(StateEntry(uuid=UUID_A, value=23.5),))]
    # re-read after the feed: the stream completed, the narrowing above is stale
    assert decoder.state == FrameState("await_header")


def test_body_split_across_frames_is_concatenated() -> None:
    """[O, old fork] bodies are concatenated until payload_length (API-18)."""
    decoder = FrameDecoder()
    record = value_record(UUID_A, 1.5)
    decoder.feed(header_bytes(2, len(record)))
    assert decoder.feed(record[:12]) == []
    assert decoder.feed(record[12:]) == [ValueTable(entries=(StateEntry(uuid=UUID_A, value=1.5),))]


def test_estimated_header_is_followed_by_exact_header() -> None:
    """[D] the frame after an estimated header is the exact header [D]."""
    decoder = FrameDecoder()
    record = value_record(UUID_A, 42.0)
    assert decoder.feed(header_bytes(2, 999, info=0x01)) == []
    assert decoder.state is FrameState.AWAIT_BODY
    assert decoder.feed(header_bytes(2, len(record))) == []  # exact header replaces it
    assert decoder.feed(record) == [ValueTable(entries=(StateEntry(uuid=UUID_A, value=42.0),))]


def test_eight_byte_body_after_estimated_header_is_the_exact_header() -> None:
    """[D] Even a body that is exactly 8 bytes long: the exact header wins."""
    decoder = FrameDecoder()
    body = value_record(UUID_A, 0.0)  # exactly 24 bytes: take only its first 8 as "body"
    assert decoder.feed(header_bytes(0, 8, info=0x01)) == []
    assert decoder.feed(header_bytes(0, 8)) == []  # exact header (same type, exact length)
    assert decoder.feed(body[:8]) == [TextReply(text=body[:8].decode("latin-1"))]


def test_keepalive_header_stands_alone() -> None:
    """[D] identifier 6: response to "keepalive", no body follows."""
    decoder = FrameDecoder()
    assert decoder.feed(header_bytes(6, 0)) == [KeepaliveReply()]
    assert decoder.state is FrameState.AWAIT_HEADER


def test_out_of_service_header_emits_event_and_needs_no_body() -> None:
    """[D] identifier 5: no message follows; the Miniserver closes afterwards."""
    decoder = FrameDecoder()
    assert decoder.feed(header_bytes(5, 0)) == [OutOfService()]
    assert decoder.state is FrameState.AWAIT_HEADER


def test_text_frame_without_header_is_ll_reply() -> None:
    """[O, old fork] a websocket text message with no header is a reply."""
    decoder = FrameDecoder()
    reply = '{"LL": {"control": "jdev/sps/io/x/on", "value": "1", "Code": "200"}}'
    assert decoder.feed(reply) == [TextReply(text=reply)]


def test_single_byte_binary_frame_is_passed_as_text_reply() -> None:
    """[O, old fork] single-byte frames reach the listener as (non-LL) replies."""
    decoder = FrameDecoder()
    assert decoder.feed(b"\xff") == [TextReply(text="\xff")]  # latin-1 fallback


def test_body_without_header_raises() -> None:
    """API-18/F#9: framing never guesses a body from message length."""
    decoder = FrameDecoder()
    with pytest.raises(LoxoneProtocolError, match="without a pending header"):
        decoder.feed(value_record(UUID_A, 1.0))


def test_body_overrun_raises() -> None:
    decoder = FrameDecoder()
    decoder.feed(header_bytes(2, 24))
    with pytest.raises(LoxoneProtocolError, match="desynchronised"):
        decoder.feed(value_record(UUID_A, 1.0) + b"\x00")


def test_new_header_while_body_pending_replaces_with_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """[O, old fork] like the fork: warn once and take the new header."""
    decoder = FrameDecoder()
    decoder.feed(header_bytes(2, 24 * 3))
    decoder.feed(value_record(UUID_A, 1.0))
    record = value_record(UUID_A, 2.0)
    with caplog.at_level(logging.WARNING, logger="aioloxone.protocol.framing"):
        assert decoder.feed(header_bytes(2, len(record))) == []
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1
    assert decoder.feed(record) == [ValueTable(entries=(StateEntry(uuid=UUID_A, value=2.0),))]


def test_text_frame_while_body_pending_resyncs(caplog: pytest.LogCaptureFixture) -> None:
    decoder = FrameDecoder()
    decoder.feed(header_bytes(2, 24))
    with caplog.at_level(logging.DEBUG, logger="aioloxone.protocol.framing"):
        assert decoder.feed("some text") == []
    assert decoder.state is FrameState.AWAIT_HEADER
    record = value_record(UUID_A, 3.0)
    decoder.feed(header_bytes(2, len(record)))
    assert decoder.feed(record) == [ValueTable(entries=(StateEntry(uuid=UUID_A, value=3.0),))]


def test_reset_resyncs() -> None:
    decoder = FrameDecoder()
    decoder.feed(header_bytes(2, 24))
    decoder.reset()
    assert decoder.state is FrameState.AWAIT_HEADER
    with pytest.raises(LoxoneProtocolError):
        decoder.feed(b"\x01\x02\x03\x04\x05\x06\x07\x08\x09")


# --------------------------------------------------------------------- logical (corpus) form
def test_logical_frame_header_plus_payload_in_one_frame() -> None:
    """docs/corpus.md: recorded frames carry header and payload together."""
    decoder = FrameDecoder()
    record = value_record(UUID_A, 7.25)
    frame = header_bytes(2, len(record)) + record
    assert decoder.feed(frame) == [ValueTable(entries=(StateEntry(uuid=UUID_A, value=7.25),))]
    assert decoder.state is FrameState.AWAIT_HEADER


def test_logical_frame_partial_payload_waits_for_the_rest() -> None:
    decoder = FrameDecoder()
    record = value_record(UUID_A, 1.0)
    assert decoder.feed(header_bytes(2, 24) + record[:10]) == []
    assert decoder.feed(record[10:]) == [ValueTable(entries=(StateEntry(uuid=UUID_A, value=1.0),))]


def test_logical_identifier_0_body_decodes_to_text_reply() -> None:
    body = b'{"LL": {"control": "jdev/sys/keepalive", "value": "1", "Code": "200"}}'
    decoder = FrameDecoder()
    assert decoder.feed(header_bytes(0, len(body)) + body) == [TextReply(text=body.decode())]


def test_identifier_1_is_binary_file() -> None:
    decoder = FrameDecoder()
    assert decoder.feed(header_bytes(1, 3) + b"\xff\xd8\xff") == [BinaryFile(data=b"\xff\xd8\xff")]


# --------------------------------------------------------------------- text decoding helper
def test_decode_frame_text_prefers_utf8_then_latin1() -> None:
    """[O, old fork] utf-8 with a latin-1 fallback (message.py:21)."""
    assert decode_frame_text("plain") == "plain"
    assert decode_frame_text("ä".encode()) == "ä"
    assert decode_frame_text(b"\xff") == "\xff"
