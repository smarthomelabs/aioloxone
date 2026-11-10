"""The kit's server-side encoders against the protocol layer's decoders (protocol §10.3).

Every case of ``docs/spec/vectors/tables.json`` and every ``parse-header-*``
case of ``docs/spec/vectors/framing.json`` is loaded from the JSON (never
retyped): the encoder must reproduce the vector's bytes from the decoded
records, and ``hypothesis`` checks the encode → decode round trip for
arbitrary records, plus "arbitrary bytes raise only the protocol error type"
for the decoders the kit's frames feed.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.contract import DaytimerEntry, WeatherEntry
from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol.framing import MessageType, parse_header
from aioloxone.protocol.tables import (
    DaytimerTableEntry,
    StateEntry,
    TextEntry,
    WeatherTableEntry,
    decode_daytimer_records,
    decode_text_records,
    decode_value_records,
    decode_weather_records,
    uuid_from_bytes_le,
)
from aioloxone.testing.encoding import (
    encode_daytimer_table,
    encode_header,
    encode_text_table,
    encode_value_table,
    encode_weather_table,
    uuid_to_bytes_le,
)

VECTORS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors"


def _cases(name: str) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = json.loads((VECTORS / name).read_text(encoding="utf-8"))["cases"]
    return cases


TABLE_CASES = _cases("tables.json")
HEADER_CASES = [case for case in _cases("framing.json") if "parse_header" in case["given"]]

_DECODERS: dict[str, Any] = {
    "value": decode_value_records,
    "text": decode_text_records,
    "daytimer": decode_daytimer_records,
    "weather": decode_weather_records,
}
_ENCODERS: dict[str, Any] = {
    "value": encode_value_table,
    "text": encode_text_table,
    "daytimer": encode_daytimer_table,
    "weather": encode_weather_table,
}


@pytest.mark.parametrize("case", TABLE_CASES, ids=[case["id"] for case in TABLE_CASES])
def test_tables_vector_reencodes_to_its_body(case: dict[str, Any]) -> None:
    """``vectors/tables.json``: the encoder is the decoder's inverse on every vector body.

    A clean body must come back byte-for-byte. A truncated body keeps its
    complete records (protocol §5.6), so their encoding is a prefix of the body —
    or, for ``text-pad-short``, the body is a prefix of the fully padded record.
    """
    body = bytes.fromhex(case["given"]["body_hex"])
    table = case["given"]["table"]
    records, diagnostics = _DECODERS[table](body)
    assert len(records) == len(case["expect"]["entries"])
    encoded = _ENCODERS[table](records)
    if not case["expect"].get("diagnostics"):
        assert encoded == body
        assert diagnostics == []
    else:
        assert body.startswith(encoded) or encoded.startswith(body)


@pytest.mark.parametrize("case", HEADER_CASES, ids=[case["id"] for case in HEADER_CASES])
def test_framing_header_vector_round_trips(case: dict[str, Any]) -> None:
    """``vectors/framing.json`` ``parse-header-*``: :func:`encode_header` writes what the parser reads.

    The writer always sets the reserved byte and the info byte's high bits to
    zero, so for the cases that carry other values there the re-encoded header
    is compared through the parser, not byte-for-byte; the error cases are
    headers no encoder can write, which the parser must refuse.
    """
    raw = bytes.fromhex(case["given"]["parse_header"])
    expect = case["expect"]
    if "error" in expect:
        with pytest.raises(LoxoneProtocolError) as caught:
            parse_header(raw)
        assert caught.value.reason == expect["error"]
        return
    header = encode_header(
        MessageType(expect["identifier"]),
        b"",
        estimated=expect["estimated"],
        declare=expect["payload_length"],
    )
    parsed = parse_header(header)
    assert (int(parsed.type), parsed.estimated, parsed.length) == (
        expect["identifier"],
        expect["estimated"],
        expect["payload_length"],
    )
    if raw[3] == 0 and raw[2] in (0, 1):
        assert header == raw


def test_encode_header_counts_the_payload_by_default() -> None:
    assert encode_header(MessageType.TEXT, "é".encode()) == bytes.fromhex("0300000002000000")


@pytest.mark.parametrize(
    "printable",
    [
        "11223344-5566-7788-99aabbccddee0011",
        "11223344-5566-7788-99aa-bbccddee0011",
        "11223344-5566-7788-99AABBCCDDEE0011",
    ],
)
def test_uuid_to_bytes_le_accepts_both_spellings(printable: str) -> None:
    raw = uuid_to_bytes_le(printable)
    assert raw.hex() == "443322116655887799aabbccddee0011"
    assert uuid_from_bytes_le(raw) == "11223344-5566-7788-99aabbccddee0011"


@pytest.mark.parametrize("bad", ["", "11223344", "11223344-5566-7788-99aabbccddee001122"])
def test_uuid_to_bytes_le_refuses_a_wrong_digit_count(bad: str) -> None:
    with pytest.raises(ValueError, match="32 hex digits"):
        uuid_to_bytes_le(bad)


# -- property tests (WP-R §5.4) -------------------------------------------------------------

_uuids = st.binary(min_size=16, max_size=16).map(uuid_from_bytes_le)
_floats = st.floats(allow_nan=False)
_int32 = st.integers(min_value=-(2**31), max_value=2**31 - 1)
_instants = st.integers(min_value=0, max_value=2**32 - 1).map(
    lambda seconds: datetime(2009, 1, 1, tzinfo=UTC) + timedelta(seconds=seconds)
)


@given(st.lists(st.builds(StateEntry, uuid=_uuids, value=_floats), max_size=8))
def test_value_table_round_trips(entries: list[StateEntry]) -> None:
    assert decode_value_records(encode_value_table(entries)) == (entries, [])


@given(st.lists(st.builds(TextEntry, uuid=_uuids, icon_uuid=_uuids, text=st.text(max_size=12)), max_size=6))
def test_text_table_round_trips(entries: list[TextEntry]) -> None:
    body = encode_text_table(entries)
    assert len(body) % 4 == 0
    assert decode_text_records(body) == (entries, [])


_timers = st.builds(
    DaytimerEntry,
    mode=_int32,
    from_minutes=_int32,
    to_minutes=_int32,
    need_activate=_int32,
    value=_floats,
)


@given(
    st.lists(
        st.builds(
            DaytimerTableEntry,
            uuid=_uuids,
            default_value=_floats,
            timers=st.lists(_timers, max_size=3).map(tuple),
        ),
        max_size=4,
    )
)
def test_daytimer_table_round_trips(entries: list[DaytimerTableEntry]) -> None:
    assert decode_daytimer_records(encode_daytimer_table(entries)) == (entries, [])


_forecasts = st.builds(
    WeatherEntry,
    timestamp_raw=_int32,
    weather_type=_int32,
    wind_direction=_int32,
    solar_radiation=_int32,
    relative_humidity=_int32,
    temperature=_floats,
    perceived_temperature=_floats,
    dew_point=_floats,
    precipitation=_floats,
    wind_speed=_floats,
    barometric_pressure=_floats,
)


@given(
    st.lists(
        st.builds(
            WeatherTableEntry,
            uuid=_uuids,
            last_update=_instants,
            forecasts=st.lists(_forecasts, max_size=2).map(tuple),
        ),
        max_size=3,
    )
)
def test_weather_table_round_trips(entries: list[WeatherTableEntry]) -> None:
    assert decode_weather_records(encode_weather_table(entries)) == (entries, [])


@given(
    st.sampled_from(list(MessageType)),
    st.booleans(),
    st.integers(min_value=0, max_value=2**32 - 1),
)
def test_header_round_trips(message_type: MessageType, estimated: bool, length: int) -> None:  # noqa: FBT001
    parsed = parse_header(encode_header(message_type, b"", estimated=estimated, declare=length))
    assert (parsed.type, parsed.estimated, parsed.length) == (message_type, estimated, length)


@given(st.binary(min_size=16, max_size=16))
def test_uuid_round_trips(raw: bytes) -> None:
    assert uuid_to_bytes_le(uuid_from_bytes_le(raw)) == raw


@given(st.sampled_from(sorted(_DECODERS)), st.binary(max_size=200))
def test_arbitrary_bytes_never_raise_from_the_table_decoders(table: str, body: bytes) -> None:
    """Protocol §10.2 as the kit relies on it: a body decodes to records plus diagnostics, never a raise."""
    records, diagnostics = _DECODERS[table](body)
    assert isinstance(records, list)
    assert isinstance(diagnostics, list)


@given(st.binary(max_size=16))
def test_arbitrary_header_bytes_raise_only_the_protocol_error(raw: bytes) -> None:
    reasons: set[str] = set()
    try:
        parse_header(raw)
    except LoxoneProtocolError as exc:
        reasons.add(str(exc.reason))
    assert reasons <= {"header-length", "header-byte-0", "header-identifier"}
