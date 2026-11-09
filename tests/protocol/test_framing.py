"""The framing vectors, the §3.2.1 decision table, and two ``hypothesis`` sweeps.

Every case of ``docs/spec/vectors/framing.json`` is loaded from the file and run
(§10.3): the ``parse_header`` family drives :func:`parse_header` directly, the
``stream-*`` family feeds the frames to one :class:`FrameDecoder` in order and
compares both the messages and the diagnostic reasons.

The property tests carry the two invariants the vectors state in prose:

* **splitting is invisible** — a header and its body delivered as two binary
  messages decode to the same messages as the corpus's concatenated *logical*
  frame (§1.1 vs §1.2), whatever the split points are;
* **hostile bytes are answered in one language** — an arbitrary frame sequence
  yields messages, diagnostics, or a :class:`~aioloxone.errors.LoxoneProtocolError`
  carrying one of the documented reasons, and never any other exception type
  (§10.2).
"""

from __future__ import annotations

import json
from pathlib import Path
from struct import Struct
from typing import Any
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.contract import OutOfService
from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol.framing import (
    IDENTIFIER_BYTE,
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
    DaytimerTable,
    KeepaliveReply,
    Message,
    TextFile,
    TextReply,
    TextTable,
    ValueTable,
    WeatherTable,
)
from aioloxone.protocol.timebase import loxone_time_to_2009_epoch

VECTORS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors" / "framing.json"

#: The reasons §10.2 allows out of this module.
ALLOWED_REASONS = {
    "header-length",
    "header-byte-0",
    "header-identifier",
    "body-without-header",
    "body-overrun",
}

_DOUBLE = Struct("<d")


def _cases() -> list[dict[str, Any]]:
    """Every case of the framing vector file."""
    document: dict[str, Any] = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = document["cases"]
    return cases


def _case_ids() -> list[str]:
    """Vector case ids, so a dropped case fails by name."""
    return [str(case["id"]) for case in _cases()]


def _frame(spec: dict[str, str]) -> bytes | str:
    """Turn one vector frame entry into a websocket payload.

    ``{"binary": hex}`` is a **binary** frame; ``{"text": ...}`` is a **text**
    frame — exactly the distinction §1.1 says a websocket frame carries in its
    type flag.
    """
    if "binary" in spec:
        return bytes.fromhex(spec["binary"])
    return spec["text"]


def _as_vector(message: Message) -> dict[str, Any]:
    """Render one completed message in the vector file's key names."""
    built: dict[str, Any]
    match message:
        case TextReply(text=text):
            built = {"message": "text_reply", "text": text}
        case TextFile(text=text):
            built = {"message": "text_file", "text": text}
        case BinaryFile(data=data):
            built = {"message": "binary_file", "bytes": data.hex()}
        case ValueTable(entries=entries):
            built = {"message": "value_table", "entries": [{"uuid": e.uuid, "value": e.value} for e in entries]}
        case TextTable(entries=entries):
            built = {
                "message": "text_table",
                "entries": [{"uuid": e.uuid, "icon_uuid": e.icon_uuid, "text": e.text} for e in entries],
            }
        case DaytimerTable(entries=entries):
            built = {
                "message": "daytimer_table",
                "entries": [
                    {
                        "uuid": record.uuid,
                        "default_value": record.default_value,
                        "entries": [
                            {
                                "mode": timer.mode,
                                "from_minutes": timer.from_minutes,
                                "to_minutes": timer.to_minutes,
                                "need_activate": timer.need_activate,
                                "value": timer.value,
                            }
                            for timer in record.timers
                        ],
                    }
                    for record in entries
                ],
            }
        case WeatherTable(entries=entries):
            built = {
                "message": "weather_table",
                "entries": [
                    {
                        "uuid": record.uuid,
                        "last_update_seconds_2009_utc": loxone_time_to_2009_epoch(record.last_update),
                        "entries": [
                            {
                                "timestamp_raw": forecast.timestamp_raw,
                                "weather_type": forecast.weather_type,
                                "wind_direction": forecast.wind_direction,
                                "solar_radiation": forecast.solar_radiation,
                                "relative_humidity": forecast.relative_humidity,
                                "temperature": forecast.temperature,
                                "perceived_temperature": forecast.perceived_temperature,
                                "dew_point": forecast.dew_point,
                                "precipitation": forecast.precipitation,
                                "wind_speed": forecast.wind_speed,
                                "barometric_pressure": forecast.barometric_pressure,
                            }
                            for forecast in record.forecasts
                        ],
                    }
                    for record in entries
                ],
            }
        case OutOfService():
            built = {"message": "out_of_service"}
        case KeepaliveReply():
            built = {"message": "keepalive"}
    return built


@pytest.mark.parametrize("case_id", _case_ids())
def test_framing_vector(case_id: str) -> None:
    """One vector case: a header parse, or a frame sequence through one decoder."""
    case = next(entry for entry in _cases() if entry["id"] == case_id)
    given: dict[str, Any] = case["given"]
    expect: dict[str, Any] = case["expect"]
    if "parse_header" in given:
        _check_parse_header(bytes.fromhex(given["parse_header"]), expect)
        return
    frames = [_frame(spec) for spec in given["frames"]]
    decoder = FrameDecoder()
    if "error" in expect:
        with pytest.raises(LoxoneProtocolError) as caught:
            _feed_all(decoder, frames)
        assert caught.value.reason == expect["error"]
        return
    messages: list[Message] = []
    for frame in frames:
        messages.extend(decoder.feed(frame))
    assert [_as_vector(message) for message in messages] == expect["messages"]
    assert [d.reason for d in decoder.drain_diagnostics()] == expect.get("diagnostics", [])


def _state_of(decoder: FrameDecoder) -> FrameState:
    """Read the decoder's state through a call, so each read is a fresh fact."""
    return decoder.state


def _feed_all(decoder: FrameDecoder, frames: list[bytes | str]) -> None:
    """Feed a whole frame sequence to one decoder (the driver a ``raises`` block needs)."""
    for frame in frames:
        decoder.feed(frame)


def _check_parse_header(data: bytes, expect: dict[str, Any]) -> None:
    """Compare a header parse with the vector, or assert the vector's raise."""
    if "error" in expect:
        with pytest.raises(LoxoneProtocolError) as caught:
            parse_header(data)
        assert caught.value.reason == expect["error"]
        return
    header = parse_header(data)
    assert int(header.type) == expect["identifier"]
    assert header.estimated is expect["estimated"]
    assert header.length == expect["payload_length"]


def test_header_layout_matches_the_document() -> None:
    """§2.1: the fields, their widths and the reserved byte that must not be validated."""
    header = parse_header(bytes([IDENTIFIER_BYTE, 2, 0x00, 0x00]) + (48).to_bytes(4, "little"))
    assert (header.type, header.info, header.length) == (MessageType.VALUE_TABLE, 0, 48)
    assert header_is_estimated(0x01) is True
    assert header_is_estimated(0x80) is False


@pytest.mark.parametrize("identifier", range(8))
def test_identifier_table_states_which_identifiers_carry_a_body(identifier: int) -> None:
    """§2.2's third column, read off the one table: 5 and 6 carry none."""
    message_type = MessageType(identifier)
    assert header_carries_body(message_type) is (identifier not in {5, 6})
    assert parse_header(_header(identifier)).carries_body is header_carries_body(message_type)


def test_no_unknown_message_type_exists() -> None:
    """§2.3: no member is invented for an identifier outside 0-7."""
    assert {member.value for member in MessageType} == set(range(8))
    assert not hasattr(MessageType, "UNKNOWN")


@pytest.mark.parametrize("identifier", [8, 255])
def test_identifier_outside_the_table_raises(identifier: int) -> None:
    """§2.3: an identifier this table does not name is a failure, not an unknown kind."""
    with pytest.raises(LoxoneProtocolError) as caught:
        parse_header(_header(identifier))
    assert caught.value.reason == "header-identifier"


def _header(identifier: int, *, info: int = 0, length: int = 0) -> bytes:
    """Build one header frame (§2.1)."""
    return bytes([IDENTIFIER_BYTE, identifier, info, 0x00]) + length.to_bytes(4, "little")


@pytest.mark.parametrize("data", [b"", b"\x03\x02\x00", b"\x03\x02\x00\x00\x30\x00\x00\x00\x00"])
def test_header_of_the_wrong_length_raises(data: bytes) -> None:
    """§2.1: the header is exactly 8 bytes — no prefix parse, no guessing."""
    with pytest.raises(LoxoneProtocolError) as caught:
        parse_header(data)
    assert caught.value.reason == "header-length"


def test_reserved_byte_is_never_validated() -> None:
    """§2.1 [D + P]: ``cReserved`` is unused and must not be checked."""
    assert parse_header(bytes([IDENTIFIER_BYTE, 6, 0x00, 0xFF]) + (0).to_bytes(4, "little")).length == 0


def test_decoder_starts_and_resets_to_awaiting_header() -> None:
    """§3: the machine's initial state, and the transport's reconnect reset."""
    decoder = FrameDecoder()
    assert _state_of(decoder) is FrameState.AWAIT_HEADER
    decoder.feed(_header(2, length=48))
    assert _state_of(decoder) is FrameState.AWAIT_BODY
    decoder.reset()
    assert _state_of(decoder) is FrameState.AWAIT_HEADER
    assert decoder.drain_diagnostics() == []


def test_diagnostic_drain_is_consumed_once() -> None:
    """§10.1: diagnostics are values that are handed over once, not a growing log."""
    decoder = FrameDecoder()
    decoder.feed(_header(0, length=5))
    decoder.feed("hello!")
    first = decoder.drain_diagnostics()
    assert [d.reason for d in first] == ["text-length-mismatch"]
    assert decoder.drain_diagnostics() == []


@pytest.mark.parametrize(
    ("frame", "expected"),
    [(b"", ""), ("already", "already"), (b"caf\xc3\xa9", "café"), (b"\xff\xfe", "ÿþ")],
)
def test_frame_text_decoding(frame: bytes | str, expected: str) -> None:
    """§3.4: text frames pass through, UTF-8 is preferred, latin-1 never raises."""
    assert decode_frame_text(frame) == expected


def test_body_of_more_than_eight_bytes_is_data_under_an_exact_header() -> None:
    """§3.2: only a *standalone* exact header interrupts an exact body.

    A 9-byte frame that starts with ``0x03`` is body material, not a header: the
    header row is an exact 8-byte frame and nothing else.
    """
    decoder = FrameDecoder()
    body = bytes([IDENTIFIER_BYTE]) + bytes(8) + bytes(39)
    assert decoder.feed(_header(2, length=48)) == []
    assert decoder.feed(body[:9]) == []
    assert _state_of(decoder) is FrameState.AWAIT_BODY
    (message,) = decoder.feed(body[9:])
    assert _as_vector(message) == {
        "message": "value_table",
        "entries": [
            {"uuid": "00000003-0000-0000-0000000000000000", "value": 0.0},
            {"uuid": "00000000-0000-0000-0000000000000000", "value": 0.0},
        ],
    }
    assert decoder.drain_diagnostics() == []


@given(
    values=st.lists(
        st.tuples(
            st.binary(min_size=16, max_size=16).filter(lambda raw: IDENTIFIER_BYTE not in raw),
            st.floats(allow_nan=False, allow_infinity=False).filter(
                lambda value: IDENTIFIER_BYTE not in _DOUBLE.pack(value)
            ),
        ),
        min_size=1,
        max_size=6,
    ),
    splits=st.lists(st.integers(min_value=1, max_value=120), min_size=1, max_size=5),
)
def test_splitting_a_stream_is_invisible(values: list[tuple[bytes, float]], splits: list[int]) -> None:
    """§1.1 vs §1.2: the wire form and the logical frame must produce the same messages.

    The body bytes are drawn without the identifier byte so that no body chunk
    can be mistaken for a header under §3.2 — the rule is tested deliberately
    elsewhere; here the question is only whether the split points matter.
    """
    body = b"".join(raw_uuid + _DOUBLE.pack(value) for raw_uuid, value in values)
    logical = _header(2, length=len(body)) + body
    expected = [_as_vector(message) for message in FrameDecoder().feed(logical)]
    assert expected == [
        {
            "message": "value_table",
            "entries": [{"uuid": _uuid_text(raw_uuid), "value": value} for raw_uuid, value in values],
        }
    ]

    bounds = sorted({min(max(split, 1), len(body)) for split in splits})
    chunks: list[bytes] = []
    previous = 0
    for bound in (*bounds, len(body)):
        if bound > previous:
            chunks.append(body[previous:bound])
            previous = bound
    decoder = FrameDecoder()
    messages: list[Message] = []
    for frame in (_header(2, length=len(body)), *chunks):
        messages.extend(decoder.feed(frame))
    assert [_as_vector(message) for message in messages] == expected
    assert _state_of(decoder) is FrameState.AWAIT_HEADER
    assert decoder.drain_diagnostics() == []


def _uuid_text(raw: bytes) -> str:
    """The §4.2 printable form, computed independently of the decoder under test."""
    canonical = str(UUID(bytes_le=raw))
    return f"{canonical[:23]}{canonical[24:]}"


@given(frames=st.lists(st.one_of(st.binary(max_size=40), st.text(max_size=20)), max_size=8))
def test_hostile_frame_sequence_speaks_one_language(frames: list[bytes | str]) -> None:
    """§10.2: any frame sequence gives messages, diagnostics, or the one error type."""
    decoder = FrameDecoder()
    failure = _collect_feed(decoder, frames)
    if failure is not None:
        assert failure in ALLOWED_REASONS


def _collect_feed(decoder: FrameDecoder, frames: list[bytes | str]) -> str | None:
    """Feed every frame, checking what came back; return the failure reason, if any.

    The shape of a §10.2 sweep: whatever the frames do, the only exception the
    decoder may raise is the protocol error type, and its reason must be one of
    the documented words.
    """
    try:
        for frame in frames:
            messages = decoder.feed(frame)
            assert isinstance(messages, list)
            for diagnostic in decoder.drain_diagnostics():
                assert diagnostic.reason
                assert diagnostic.subject
    except LoxoneProtocolError as exc:
        return exc.reason
    return None


@given(
    identifier=st.integers(min_value=0, max_value=7),
    info=st.integers(min_value=0, max_value=255),
    length=st.integers(min_value=0, max_value=2**32 - 1),
    reserved=st.integers(min_value=0, max_value=255),
)
def test_any_well_formed_header_parses_or_is_a_body(identifier: int, info: int, length: int, reserved: int) -> None:
    """§2.1 + §2.4: every byte combination in the layout parses; only the fields are read."""
    data = bytes([IDENTIFIER_BYTE, identifier, info, reserved]) + length.to_bytes(4, "little")
    header = parse_header(data)
    assert header.estimated is header_is_estimated(info)
    assert header.length == length


def test_estimated_header_replacement_produces_no_diagnostic() -> None:
    """§2.5: replacing an estimated header is the documented flow, not an anomaly."""
    decoder = FrameDecoder()
    assert decoder.feed(_header(2, info=0x01, length=9_999)) == []
    assert decoder.feed(_header(2, info=0x00, length=1)) == []
    assert decoder.drain_diagnostics() == []
    assert _state_of(decoder) is FrameState.AWAIT_BODY


def test_message_header_is_a_value() -> None:
    """The header is a frozen value: equal by content, hashable, no hidden state."""
    first = parse_header(_header(2, length=48))
    assert first == parse_header(_header(2, length=48))
    assert first != MessageHeader(type=MessageType.TEXT, info=0, estimated=False, length=48)
    assert {first}


def test_every_table_identifier_completes_from_a_binary_body() -> None:
    """§2.2: identifiers 2, 3, 4 and 7 each complete a table from the split wire form.

    The vectors cover identifier 2 in split form; this walks the other three, so a
    row of the identifier table that never runs is caught here rather than shipped
    as dead code.
    """
    cases = {
        3: (
            "443322116655887799aabbccddee0011efcdab890123456789abcdef012345670500000068656c6c6f000000",
            "text_table",
        ),
        4: (
            "00000000002000002000000000000000000000000000e03f00000000",
            "daytimer_table",
        ),
        7: (
            "010000000200030004000500060007000046c32300000000",
            "weather_table",
        ),
    }
    for identifier, (body_hex, kind) in cases.items():
        body = bytes.fromhex(body_hex)
        decoder = FrameDecoder()
        assert _state_of(decoder) is FrameState.AWAIT_HEADER
        assert decoder.feed(_header(identifier, length=len(body))) == []
        (message,) = decoder.feed(body)
        assert _as_vector(message)["message"] == kind
        assert decoder.drain_diagnostics() == []


def test_glued_body_longer_than_declared_is_an_overrun() -> None:
    """§3.2: a logical frame whose payload passes its own declared length cannot be trusted."""
    decoder = FrameDecoder()
    glued = _header(2, length=8) + bytes(24)
    with pytest.raises(LoxoneProtocolError) as caught:
        decoder.feed(glued)
    assert caught.value.reason == "body-overrun"


@pytest.mark.parametrize("identifier", [5, 6])
def test_payload_after_a_bodyless_identifier_is_an_overrun(identifier: int) -> None:
    """§2.2: nothing follows identifiers 5 and 6, so bytes that do mean a desynchronised stream."""
    decoder = FrameDecoder()
    with pytest.raises(LoxoneProtocolError) as caught:
        decoder.feed(_header(identifier) + b"\x00" * 8)
    assert caught.value.reason == "body-overrun"


def test_payload_after_a_zero_length_header_is_an_overrun() -> None:
    """§3.1: an exact ``nLen = 0`` header completes at once, so trailing bytes cannot be its body."""
    decoder = FrameDecoder()
    with pytest.raises(LoxoneProtocolError) as caught:
        decoder.feed(_header(2, length=0) + bytes(24))
    assert caught.value.reason == "body-overrun"


def _diagnostic_of(decoder: FrameDecoder) -> dict[str, Any]:
    """The one diagnostic a decoder buffered, as a comparable value."""
    drained = decoder.drain_diagnostics()
    assert len(drained) == 1
    return {"reason": drained[0].reason, "subject": drained[0].subject, "detail": dict(drained[0].detail)}


#: Each diagnostic §3.2 asks for, the frames that produce it, and its full value.
DIAGNOSTICS: list[tuple[str, list[bytes | str], dict[str, Any]]] = [
    (
        "text-length-mismatch",
        [_header(0, length=5), "hello!"],
        {
            "reason": "text-length-mismatch",
            "subject": "FrameDecoder.feed",
            "detail": {"declared_bytes": 5, "actual_bytes": 6},
        },
    ),
    (
        "mid-body-resync (text under a table identifier)",
        [_header(2, length=48), "hi"],
        {"reason": "mid-body-resync", "subject": "FrameDecoder.feed", "detail": {"identifier": 2, "dropped_bytes": 0}},
    ),
    (
        "mid-body-resync (estimated, sizes disagree)",
        [_header(2, info=0x01, length=9_999), b"\x00\x00\x00"],
        {
            "reason": "mid-body-resync",
            "subject": "FrameDecoder.feed",
            "detail": {"identifier": 2, "declared_bytes": 9_999, "collected_bytes": 3},
        },
    ),
    (
        "header-replaced",
        [_header(2, length=48), bytes(24), _header(6)],
        {
            "reason": "header-replaced",
            "subject": "FrameDecoder.feed",
            "detail": {"replaced_type": 2, "collected_bytes": 24, "declared_bytes": 48},
        },
    ),
    (
        "estimated-without-exact",
        [_header(2, info=0x01, length=24), bytes(24)],
        {
            "reason": "estimated-without-exact",
            "subject": "FrameDecoder.feed",
            "detail": {"identifier": 2, "declared_bytes": 24},
        },
    ),
]


@pytest.mark.parametrize(("name", "frames", "expected"), DIAGNOSTICS, ids=[name for name, _, _ in DIAGNOSTICS])
def test_each_diagnostic_is_a_complete_value(name: str, frames: list[bytes | str], expected: dict[str, Any]) -> None:
    """§10.1: a diagnostic names its reason, its subject and its byte counts.

    The transport logs these without reading the stream again, so a diagnostic
    missing its subject or its counts is not usable — this pins all three parts,
    not just the reason word.
    """
    del name
    decoder = FrameDecoder()
    for frame in frames:
        decoder.feed(frame)
    assert _diagnostic_of(decoder) == expected


def _feed_append_overrun() -> None:
    """Feed a body that passes its declared length in one appended frame (§3.2's overrun row)."""
    decoder = FrameDecoder()
    decoder.feed(_header(2, length=1))
    decoder.feed(bytes(24))


#: Every raise site: the call, the machine reason, and the message's opening.
RAISES: list[tuple[Any, str, str]] = [
    (lambda: parse_header(b"\x03\x02"), "header-length", "a message header is 8 bytes"),
    (lambda: parse_header(b"\x00\x02\x00\x00\x00\x00\x00\x00"), "header-byte-0", "header opens with 0x00"),
    (lambda: parse_header(_header(9)), "header-identifier", "unknown message identifier 9"),
    (lambda: FrameDecoder().feed(b"A" * 16), "body-without-header", "16 binary bytes without a pending header"),
    (_feed_append_overrun, "body-overrun", "body of 24 bytes overruns the declared 1"),
    (
        lambda: FrameDecoder().feed(_header(2, length=0) + bytes(24)),
        "body-overrun",
        "24 bytes followed identifier 2, which carries no payload, or a zero-length header",
    ),
    (lambda: FrameDecoder().feed(_header(6) + bytes(8)), "body-overrun", "8 bytes followed identifier 6"),
]


@pytest.mark.parametrize(("call", "reason", "message_prefix"), RAISES, ids=lambda v: str(v)[:40])
def test_every_raise_carries_a_reason_and_a_readable_message(call: Any, reason: str, message_prefix: str) -> None:
    """§10.2: one error type, its machine reason, and a message that names the bytes."""
    with pytest.raises(LoxoneProtocolError) as caught:
        call()
    assert caught.value.reason == reason
    assert str(caught.value).startswith(message_prefix)


def test_a_header_and_an_overrunning_body_in_one_frame_is_still_overrun() -> None:
    """§3.2: the overrun check is on the *collected* bytes, whichever frame they arrived in.

    Header and body data can share one websocket message, so this path is not the
    same code as the two-frame overrun; a decoder that only checks the appended
    case accepts a body longer than the sender declared and mis-slices the table.
    """
    frame = _header(2, length=1) + bytes(30)
    with pytest.raises(LoxoneProtocolError) as caught:
        FrameDecoder().feed(frame)
    assert caught.value.reason == "body-overrun"
    assert str(caught.value).startswith("body of 30 bytes overruns the declared 1")


#: A completion that clears the pending header, followed by the next message.
#: Each row is (the frames that complete, the diagnostic expected from them).
RESUME_AFTER_COMPLETION: list[tuple[str, list[bytes | str], str | None]] = [
    ("estimated header, payload only", [_header(2, info=0x01, length=24), bytes(24)], "estimated-without-exact"),
    ("estimated header, sizes disagree", [_header(2, info=0x01, length=9_999), b"\x00"], "mid-body-resync"),
    ("exact header replaced mid-body", [_header(2, length=48), bytes(24), _header(6)], "header-replaced"),
    ("text body under a table identifier", [_header(2, length=48), "hi"], "mid-body-resync"),
    ("table completed inside one frame", [_header(2, length=24) + bytes(24)], None),
    ("bodyless identifier with no tail", [_header(6)], None),
]


@pytest.mark.parametrize(
    ("name", "frames", "reason"), RESUME_AFTER_COMPLETION, ids=[name for name, _, _ in RESUME_AFTER_COMPLETION]
)
def test_the_decoder_is_back_at_the_header_after_each_completion(
    name: str, frames: list[bytes | str], reason: str | None
) -> None:
    """§3.2.1 row 8: after a drop or a completion the machine waits for a header again.

    The frames after the resync are the proof: a decoder that leaves a stale
    pending header behind treats the next header as body data and silently loses
    the message that follows the drop.
    """
    del name
    decoder = FrameDecoder()
    for frame in frames:
        decoder.feed(frame)
    drained = [d.reason for d in decoder.drain_diagnostics()]
    assert drained == ([reason] if reason is not None else [])
    assert decoder.state is FrameState.AWAIT_HEADER
    decoder.feed(_header(0, length=5))
    completed = decoder.feed("hello")
    assert [type(m).__name__ for m in completed] == ["TextReply"]
