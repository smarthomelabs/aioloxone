"""Binary table decoding: vectors, the zero-copy rule, the §5.6 survivals, a baseline.

Every case of ``docs/spec/vectors/tables.json`` is loaded from the file and run
against the diagnostic-channel decoders of §10.1 (§10.3). On top of the vectors:

* **§10.4** — the body is read through one ``memoryview`` with in-place
  unpacking; a spy on the module's ``Struct`` objects proves that no per-entry
  copy happens, and ``pytest-benchmark`` keeps a 5 000-state house as the timing
  baseline the lane report quotes;
* **§10.2** — ``hypothesis`` feeds hostile bodies to all four decoders and accepts
  only the single protocol error type;
* **§5.6** — truncation is a returned value, never a raise.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from struct import Struct
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.contract import DaytimerEntry, WeatherEntry
from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol import tables
from aioloxone.protocol.tables import (
    DAYTIMER_ENTRY_SIZE,
    WEATHER_ENTRY_SIZE,
    decode_daytimer_records,
    decode_daytimer_table,
    decode_text_records,
    decode_text_table,
    decode_value_records,
    decode_value_table,
    decode_weather_records,
    decode_weather_table,
    uuid_from_bytes_le,
    weather_entry_time,
)
from aioloxone.protocol.timebase import EPOCH_2009_UTC, loxone_time_from_2009_epoch, loxone_time_to_2009_epoch

VECTORS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors" / "tables.json"

#: The diagnostic-channel decoder for each vector ``table`` name (§5.1-§5.4).
DECODERS: dict[str, Any] = {
    "value": decode_value_records,
    "text": decode_text_records,
    "daytimer": decode_daytimer_records,
    "weather": decode_weather_records,
}

#: The snapshot decoder of the same table, which returns records only.
SNAPSHOT_DECODERS: dict[str, Any] = {
    "value": decode_value_table,
    "text": decode_text_table,
    "daytimer": decode_daytimer_table,
    "weather": decode_weather_table,
}


def _cases() -> list[dict[str, Any]]:
    """Every case of the tables vector file."""
    document: dict[str, Any] = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = document["cases"]
    return cases


def _case_ids() -> list[str]:
    """Vector case ids, so a dropped case fails by name."""
    return [str(case["id"]) for case in _cases()]


def _as_vector(table: str, record: Any) -> dict[str, Any]:
    """Render one decoded record in the vector file's key names."""
    if table == "value":
        return {"uuid": record.uuid, "value": record.value}
    if table == "text":
        return {"uuid": record.uuid, "icon_uuid": record.icon_uuid, "text": record.text}
    if table == "daytimer":
        return {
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
    return {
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


@pytest.mark.parametrize("case_id", _case_ids())
def test_tables_vector(case_id: str) -> None:
    """One vector case: records and diagnostic reasons, exactly as pinned."""
    case = next(entry for entry in _cases() if entry["id"] == case_id)
    table: str = case["given"]["table"]
    body = bytes.fromhex(case["given"]["body_hex"])
    records, diagnostics = DECODERS[table](body)
    assert [_as_vector(table, record) for record in records] == case["expect"]["entries"]
    assert [d.reason for d in diagnostics] == case["expect"].get("diagnostics", [])


@pytest.mark.parametrize("case_id", _case_ids())
def test_snapshot_decoder_returns_the_same_records(case_id: str) -> None:
    """The snapshot signature is the same decode with the diagnostic channel removed (§10.1)."""
    case = next(entry for entry in _cases() if entry["id"] == case_id)
    table: str = case["given"]["table"]
    body = bytes.fromhex(case["given"]["body_hex"])
    records, _ = DECODERS[table](body)
    assert SNAPSHOT_DECODERS[table](body) == records


def test_vector_file_runs_every_table() -> None:
    """No table is decoded by hand here: the file's table names drive the suite."""
    assert {case["given"]["table"] for case in _cases()} == {"value", "text", "daytimer", "weather"}


def test_truncation_is_a_value_not_an_error() -> None:
    """§5.6 + §10.1: a short body returns what is complete plus one diagnostic."""
    body = bytes.fromhex("443322116655887799aabbccddee0011000000000000f83f00000000")
    records, diagnostics = decode_value_records(body)
    assert len(records) == 1
    assert len(diagnostics) == 1
    assert diagnostics[0].reason == "truncated-table:value"
    assert diagnostics[0].subject
    assert diagnostics[0].detail["declared_bytes"] == 24
    assert diagnostics[0].detail["available_bytes"] == 4


def test_empty_body_is_an_empty_table_not_a_failure() -> None:
    """§3.1's zero-length table completes empty; the decoder agrees (§5.1)."""
    for decode in DECODERS.values():
        assert decode(b"") == ([], [])


def test_uuid_prints_8_4_4_16_with_the_last_group_undashed() -> None:
    """§4.1 + §4.2: little-endian wire order, and no dashes inside ``Data4``."""
    wire = bytes.fromhex("efcdab890123456789abcdef01234567")
    assert uuid_from_bytes_le(wire) == "89abcdef-2301-6745-89abcdef01234567"
    assert uuid_from_bytes_le(wire).count("-") == 3


def test_the_uuid_byte_count_is_public_surface_for_the_layers_above() -> None:
    """WP-R.3 round 2, item 3: other modules read **this** number, so the name stays public.

    The shipped interface carries ``UUID_BYTES`` outside ``__all__`` but exported
    from the module; an underscore rename would compile here and break the
    importer, which is exactly what a lane must not do to a sibling layer.
    """
    assert getattr(tables, "UUID_BYTES", None) == 16
    assert "UUID_BYTES" not in tables.__all__


def test_uuid_length_is_the_protocol_error() -> None:
    """§10.2: a wrong-length UUID raises the single wire type with a machine reason."""
    with pytest.raises(LoxoneProtocolError) as caught:
        uuid_from_bytes_le(b"\x01" * 15)
    assert caught.value.reason == "uuid-length"


def test_non_utf8_text_is_the_protocol_error() -> None:
    """§5.2: a text field that is not UTF-8 is a wire failure, not a silent replacement."""
    body = bytes.fromhex("443322116655887799aabbccddee0011") + bytes.fromhex("efcdab890123456789abcdef01234567")
    body += (3).to_bytes(4, "little") + b"\xff\xff\xff"
    with pytest.raises(LoxoneProtocolError) as caught:
        decode_text_records(body)
    assert caught.value.reason == "text-not-utf8"


def test_forecast_timestamp_stays_raw_and_the_helper_is_the_single_base() -> None:
    """§5.5: the decoder keeps the raw int; conversion is the [I] helper's job, on 2009 UTC."""
    body = bytes.fromhex(
        "010000000200030004000500060007000046c3230100000000a6ce1203000000b4000000fa00000041"
        "00000000000000008035406666666666e634406666666666662e4000000000000000003333333333330"
        "b400000000000aa8f40"
    )
    (record,), _ = decode_weather_records(body)
    assert record.forecasts[0].timestamp_raw == 315_532_800
    assert weather_entry_time(record.forecasts[0].timestamp_raw) == loxone_time_from_2009_epoch(315_532_800)


class _SpyStruct:
    """Wrap a ``Struct`` and remember the buffer each in-place unpack saw."""

    def __init__(self, inner: Any) -> None:
        """Keep the real struct and start with no observations."""
        self.inner = inner
        self.buffers: list[Any] = []

    @property
    def size(self) -> int:
        """The wrapped record size."""
        return int(self.inner.size)

    def unpack_from(self, buffer: Any, offset: int = 0) -> Any:
        """Record the buffer object, then delegate to the real struct."""
        self.buffers.append(buffer)
        return self.inner.unpack_from(buffer, offset)


#: The module-level ``Struct`` objects the four decoders unpack through.
_STRUCT_NAMES = (
    "_VALUE_RECORD",
    "_TEXT_HEAD",
    "_DAYTIMER_HEAD",
    "_DAYTIMER_ENTRY",
    "_WEATHER_HEAD",
    "_WEATHER_ENTRY",
)


@pytest.mark.parametrize(
    ("table", "records"),
    [("value", 40), ("text", 40), ("daytimer", 40), ("weather", 40)],
)
def test_bodies_are_unpacked_in_place_from_one_view(table: str, records: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """§10.4: no per-entry copy — every unpack reads the caller's one buffer at an offset.

    The spy replaces the module's ``Struct`` objects. A decoder that sliced
    ``body[offset : offset + size]`` into fresh ``bytes`` per record, or that
    re-packed the whole body and indexed it, would hand the spy ``bytes`` objects
    or views over thousands of different buffers, and fail.
    """
    body = _house_body(table, records)
    spies = {name: _SpyStruct(getattr(tables, name)) for name in _STRUCT_NAMES}
    for name, spy in spies.items():
        monkeypatch.setattr(tables, name, spy)
    decoded, _ = DECODERS[table](body)
    assert len(decoded) == records
    observed = [buffer for spy in spies.values() for buffer in spy.buffers]
    assert observed, "the decoder unpacked nothing"
    assert all(isinstance(buffer, memoryview) for buffer in observed)
    assert all(len(buffer) == len(body) for buffer in observed)
    assert len({id(buffer.obj) for buffer in observed}) == 1


_TIMER = Struct("<iiiid")

#: The float64 writer the builders use for a record's float field.
_DOUBLE = Struct("<d")


def _house_body(table: str, states: int) -> bytes:
    """Build a synthetic body of ``states`` records of one table (§10.4's house size)."""
    uuid = bytes.fromhex("443322116655887799aabbccddee0011")
    if table == "value":
        return b"".join(uuid + _DOUBLE.pack(float(index)) for index in range(states))
    if table == "text":
        icon = bytes.fromhex("efcdab890123456789abcdef01234567")
        return b"".join(_text_record(uuid, icon, f"state {index}") for index in range(states))
    if table == "daytimer":
        head = uuid + _DOUBLE.pack(0.5) + (0).to_bytes(4, "little", signed=True)
        return head * states
    if table == "weather":
        head = uuid + (600_000_000).to_bytes(4, "little") + (0).to_bytes(4, "little", signed=True)
        return head * states
    raise AssertionError(table)  # pragma: no cover - the parametrization is closed


def _text_record(uuid: bytes, icon: bytes, text: str) -> bytes:
    """One §5.2 record: head, the text bytes, and the padding that belongs to the text."""
    raw = text.encode()
    return uuid + icon + len(raw).to_bytes(4, "little") + raw + b"\x00" * (-len(raw) % 4)


def test_house_of_five_thousand_states_decodes_in_one_pass() -> None:
    """§10.4's stated size: a house of at least 5 000 states decodes whole."""
    records, diagnostics = decode_value_records(_house_body("value", 5_000))
    assert len(records) == 5_000
    assert diagnostics == []
    assert records[4_999].value == 4_999.0


@pytest.mark.slow
def test_benchmark_value_table_of_five_thousand_states(benchmark: Any) -> None:
    """The lane's timing baseline: 5 000 value records through the wire decoder.

    ``uv run pytest tests/protocol/test_tables.py --benchmark-save=r3-protocol``
    stores the baseline the WP-R.3 report quotes; the assertion is a generous
    ceiling whose only job is to catch a decoder that turned linear work into
    quadratic copying (§10.4).
    """
    body = _house_body("value", 5_000)
    result = benchmark(decode_value_records, body)
    assert len(result[0]) == 5_000
    assert benchmark.stats.stats.mean < 0.2


@pytest.mark.slow
def test_benchmark_text_table_of_five_thousand_states(benchmark: Any) -> None:
    """The same baseline for the variable-length table, where padding is walked."""
    body = _house_body("text", 5_000)
    result = benchmark(decode_text_records, body)
    assert len(result[0]) == 5_000
    assert benchmark.stats.stats.mean < 0.2


def _outcome(decode: Any, body: bytes) -> Any:
    """Return a decoder's answer: the ``(records, diagnostics)`` pair, or its error."""
    try:
        return decode(body)
    except LoxoneProtocolError as exc:
        return exc


@given(body=st.binary(max_size=400))
def test_hostile_value_body_never_raises_anything_else(body: bytes) -> None:
    """§10.2 with ``hypothesis``: arbitrary bytes give records or one error, never a crash."""
    outcome = _outcome(decode_value_records, body)
    if isinstance(outcome, LoxoneProtocolError):
        assert outcome.reason in {"uuid-length", "text-not-utf8"}
        return
    records, diagnostics = outcome
    assert len(records) <= len(body) // 24
    assert len(diagnostics) <= 1


@given(body=st.binary(max_size=400))
def test_hostile_text_body_never_raises_anything_else(body: bytes) -> None:
    """§10.2 for the variable-length table, where the length field drives the cursor."""
    outcome = _outcome(decode_text_records, body)
    if isinstance(outcome, LoxoneProtocolError):
        assert outcome.reason in {"uuid-length", "text-not-utf8"}
        return
    records, diagnostics = outcome
    assert len(records) <= len(body) // 36 + 1
    assert len(diagnostics) <= 2


@given(body=st.binary(max_size=400))
def test_hostile_daytimer_body_never_raises_anything_else(body: bytes) -> None:
    """§5.3's signed count with hostile values: no negative cursor, no foreign error."""
    outcome = _outcome(decode_daytimer_records, body)
    if isinstance(outcome, LoxoneProtocolError):
        assert outcome.reason in {"uuid-length", "text-not-utf8"}
        return
    records, diagnostics = outcome
    assert sum(len(record.timers) for record in records) * DAYTIMER_ENTRY_SIZE <= len(body)
    assert len(diagnostics) <= 1


@given(body=st.binary(max_size=400))
def test_hostile_weather_body_never_raises_anything_else(body: bytes) -> None:
    """§5.4's 68-byte forecast entries with hostile lengths."""
    outcome = _outcome(decode_weather_records, body)
    if isinstance(outcome, LoxoneProtocolError):
        assert outcome.reason in {"uuid-length", "text-not-utf8"}
        return
    records, diagnostics = outcome
    assert sum(len(record.forecasts) for record in records) * WEATHER_ENTRY_SIZE <= len(body)
    assert all(record.last_update.tzinfo is not None for record in records)
    assert len(diagnostics) <= 1


def _pack_timer(*, mode: int, started: int, ended: int, need_activate: int, value: float) -> bytes:
    """Pack one daytimer timer entry, ``<iiiid`` (§5.3) — the field order the vector uses."""
    return _TIMER.pack(mode, started, ended, need_activate, value)


def _daytimer_body(
    *, count: int, timers: int, uuid_hex: str = "443322116655887799aabbccddee0011", default: float = 0.5
) -> bytes:
    """One §5.3 record head declaring ``count`` timers, followed by ``timers`` of them."""
    return (
        bytes.fromhex(uuid_hex)
        + _DOUBLE.pack(default)
        + count.to_bytes(4, "little", signed=True)
        + _pack_timer(mode=1, started=480, ended=1320, need_activate=1, value=1.0) * timers
    )


@given(declared=st.integers(min_value=1, max_value=8), present=st.integers(min_value=0, max_value=8))
def test_daytimer_declared_count_never_overruns_the_body(declared: int, present: int) -> None:
    """§5.3: a record is emitted only when all its declared timers are present."""
    records, diagnostics = decode_daytimer_records(_daytimer_body(count=declared, timers=min(declared, present)))
    if present >= declared:
        assert [record.uuid for record in records] == ["11223344-5566-7788-99aabbccddee0011"]
        assert diagnostics == []
    else:
        assert records == []
        assert [d.reason for d in diagnostics] == ["truncated-table:daytimer"]


def test_daytimer_entry_is_the_contract_entry_itself() -> None:
    """§5.3 through §3.6: a timer is the contract's own ``DaytimerEntry``, not a copy."""
    (record,), _ = decode_daytimer_records(_daytimer_body(count=1, timers=1))
    assert record.default_value == 0.5
    assert record.timers == (DaytimerEntry(mode=1, from_minutes=480, to_minutes=1320, need_activate=1, value=1.0),)


def test_weather_forecast_is_the_contract_entry_itself() -> None:
    """§5.4 through §3.6: forecasts are contract ``WeatherEntry`` values."""
    body = bytes.fromhex(
        "010000000200030004000500060007000046c3230100000000a6ce1203000000b4000000fa00000041"
        "00000000000000008035406666666666e634406666666666662e4000000000000000003333333333330"
        "b400000000000aa8f40"
    )
    (record,), _ = decode_weather_records(body)
    assert isinstance(record.forecasts[0], WeatherEntry)
    assert record.uuid == "00000001-0002-0003-0400050006000700"


def _vector_case(case_id: str) -> dict[str, Any]:
    """One named vector case: a test reads the file instead of retyping wire bytes (§10.3)."""
    return next(entry for entry in _cases() if entry["id"] == case_id)


def test_the_record_last_update_ignores_the_forecast_belief(monkeypatch: pytest.MonkeyPatch) -> None:
    """§5.5 and §10.5: ``lastUpdate`` is *documented* 2009-UTC; only the forecast field is [I].

    ``tables.weather_entry_time`` is **LC-A.3-3**'s switch-point. This test moves
    that belief and demands the documented field stay put: a decoder that routed
    ``lastUpdate`` through the [I] helper would let a live-check result rewrite a
    value the document states, and nothing else in the suite would notice.
    """
    case = _vector_case("weather-two-entries-68-byte")
    body = bytes.fromhex(case["given"]["body_hex"])
    declared = case["expect"]["entries"][0]["last_update_seconds_2009_utc"]
    moved = EPOCH_2009_UTC + timedelta(days=365)
    monkeypatch.setattr(tables, "forecast_time", lambda raw, *, base=None: moved)

    (record,), diagnostics = decode_weather_records(body)

    assert diagnostics == []
    assert record.last_update == loxone_time_from_2009_epoch(declared)
    assert record.last_update == EPOCH_2009_UTC + timedelta(seconds=declared)
    assert weather_entry_time(record.forecasts[0].timestamp_raw) == moved


@given(last_update=st.integers(min_value=0, max_value=2**32 - 1))
def test_every_last_update_reading_uses_the_2009_helper(last_update: int) -> None:
    """§5.4/§5.5 as a property: any ``uint32`` reading becomes base + seconds, and never an error."""
    body = bytes.fromhex("00" * 16) + last_update.to_bytes(4, "little") + bytes(4)
    (record,), diagnostics = decode_weather_records(body)
    assert diagnostics == []
    assert record.last_update == loxone_time_from_2009_epoch(last_update)


def _daytimer_record(uuid_hex: str, default: float, timers: bytes, *, declared: int | None = None) -> bytes:
    """One §5.3 record: ``uuid + float64 defaultValue + int32 count``, then the timer bytes."""
    count = len(timers) // _TIMER.size if declared is None else declared
    assert len(uuid_hex) == 32, f"a wire UUID is 16 bytes: {uuid_hex}"
    return bytes.fromhex(uuid_hex) + _DOUBLE.pack(default) + count.to_bytes(4, "little") + timers


def _distinct_timers(count: int) -> bytes:
    """``count`` timer entries that all differ, so a shared or reordered entry shows up."""
    return b"".join(
        _pack_timer(mode=mode, started=10 * mode, ended=10 * mode + 5, need_activate=mode % 2, value=mode / 2)
        for mode in range(1, count + 1)
    )


#: Two control ids, so a record can be told from the one beside it.
_DAYTIMER_A = "443322116655887799aabbccddee0011"
_DAYTIMER_B = "5544332277669988aabbccddee001122"


def test_each_daytimer_record_carries_its_own_timers_in_wire_order() -> None:
    """§5.3: a record's timers are its own bytes in order, and the cursor lands on the next record."""
    body = _daytimer_record(_DAYTIMER_A, 0.5, _distinct_timers(3)) + _daytimer_record(
        _DAYTIMER_B, 1.5, _distinct_timers(2)
    )

    records, diagnostics = decode_daytimer_records(body)

    assert diagnostics == []
    assert [(r.uuid, r.default_value, len(r.timers)) for r in records] == [
        (uuid_from_bytes_le(bytes.fromhex(_DAYTIMER_A)), 0.5, 3),
        (uuid_from_bytes_le(bytes.fromhex(_DAYTIMER_B)), 1.5, 2),
    ]
    assert [(t.mode, t.from_minutes, t.to_minutes, t.need_activate, t.value) for t in records[0].timers] == [
        (1, 10, 15, 1, 0.5),
        (2, 20, 25, 0, 1.0),
        (3, 30, 35, 1, 1.5),
    ]
    assert [t.mode for t in records[1].timers] == [1, 2]


def test_a_daytimer_record_cut_short_inside_its_timers_keeps_the_ones_before_it() -> None:
    """§5.6 on the daytimer cursor: the break is in the third record, so the two before it stay."""
    head = 28  # uuid(16) + float64 defaultValue + int32 count (§5.3)
    body = (
        _daytimer_record(_DAYTIMER_A, 0.5, _distinct_timers(3))
        + _daytimer_record(_DAYTIMER_B, 1.5, _distinct_timers(2))
        + _daytimer_record(_DAYTIMER_A, 2.5, _distinct_timers(1), declared=2)
    )

    records, diagnostics = decode_daytimer_records(body)

    assert [len(record.timers) for record in records] == [3, 2]
    assert [d.reason for d in diagnostics] == ["truncated-table:daytimer"]
    assert diagnostics[0].detail == {
        "declared_bytes": head + 2 * DAYTIMER_ENTRY_SIZE,
        "available_bytes": head + DAYTIMER_ENTRY_SIZE,
    }


def _diagnostic_of(result: Any) -> dict[str, Any]:
    """The one diagnostic a decoder returned, as a comparable value."""
    _, diagnostics = result
    assert len(diagnostics) == 1
    return {"reason": diagnostics[0].reason, "subject": diagnostics[0].subject, "detail": dict(diagnostics[0].detail)}


#: One short body per table (§5.6) and the complete diagnostic it must return.
#: The counts are what a transport needs to say *which* table arrived short and
#: by how much, so they are pinned here rather than left to the reason word.
TRUNCATIONS: list[tuple[str, bytes, dict[str, Any]]] = [
    (
        "value",
        bytes.fromhex("443322116655887799aabbccddee00110000"),
        {
            "reason": "truncated-table:value",
            "subject": "decode_value_table",
            "detail": {"declared_bytes": 24, "available_bytes": 18},
        },
    ),
    (
        "text",
        bytes.fromhex("443322116655887799aabbccddee0011") + bytes(10),
        {
            "reason": "truncated-table:text",
            "subject": "decode_text_table",
            "detail": {"declared_bytes": 36, "available_bytes": 26},
        },
    ),
    (
        "daytimer",
        bytes.fromhex("443322116655887799aabbccddee0011") + _DOUBLE.pack(0.5) + (1).to_bytes(4, "little", signed=True),
        {
            "reason": "truncated-table:daytimer",
            "subject": "decode_daytimer_table",
            "detail": {"declared_bytes": 52, "available_bytes": 28},
        },
    ),
    (
        "weather",
        bytes.fromhex("443322116655887799aabbccddee0011")
        + (1).to_bytes(4, "little")
        + (1).to_bytes(4, "little", signed=True),
        {
            "reason": "truncated-table:weather",
            "subject": "decode_weather_table",
            "detail": {"declared_bytes": 92, "available_bytes": 24},
        },
    ),
]


@pytest.mark.parametrize(("table", "body", "expected"), TRUNCATIONS, ids=[t for t, _, _ in TRUNCATIONS])
def test_truncation_diagnostic_names_table_and_counts(table: str, body: bytes, expected: dict[str, Any]) -> None:
    """§5.6 + §10.1: one diagnostic, naming the table, the declared size and what arrived."""
    del table
    assert _diagnostic_of(DECODERS[next(k for k in DECODERS if expected["reason"].endswith(k))](body)) == expected


def test_short_pad_diagnostic_names_the_record() -> None:
    """§5.2: a record whose text is complete but whose pad is short is kept, and reported."""
    body = bytes.fromhex("443322116655887799aabbccddee0011efcdab890123456789abcdef012345670500000068656c6c6f00")
    records, diagnostics = decode_text_records(body)
    assert [record.text for record in records] == ["hello"]
    assert _diagnostic_of((records, diagnostics)) == {
        "reason": "text-pad-short",
        "subject": "decode_text_table",
        "detail": {"shortfall_bytes": 2, "text_length": 5},
    }


def _non_utf8_text_record() -> None:
    """Feed a text record whose declared text bytes are not UTF-8 (§5.2)."""
    body = (
        bytes.fromhex("443322116655887799aabbccddee0011efcdab890123456789abcdef01234567")
        + (3).to_bytes(4, "little")
        + b"\xff\xff\xff"
    )
    decode_text_records(body)


#: Every raise site of this module: call, machine reason, message opening.
RAISES: list[tuple[Any, str, str]] = [
    (lambda: uuid_from_bytes_le(b"\x01" * 15), "uuid-length", "a wire UUID is 16 bytes, got 15"),
    (_non_utf8_text_record, "text-not-utf8", "text-table record text is not UTF-8"),
]


def _short_text_body() -> None:
    """Feed a text record whose declared text bytes are not UTF-8 (§5.2)."""
    body = (
        bytes.fromhex("443322116655887799aabbccddee0011efcdab890123456789abcdef01234567")
        + (3).to_bytes(4, "little")
        + b"\xff\xff\xff"
    )
    decode_text_records(body)


@pytest.mark.parametrize(("call", "reason", "message_prefix"), RAISES, ids=lambda v: str(v)[:40])
def test_every_raise_carries_a_reason_and_a_readable_message(call: Any, reason: str, message_prefix: str) -> None:
    """§10.2: the one wire error type, its reason, and a message that names the bytes."""
    with pytest.raises(LoxoneProtocolError) as caught:
        call()
    assert caught.value.reason == reason
    assert str(caught.value).startswith(message_prefix)


#: A body shorter than the first header of each table (§5.6's first row), and the
#: diagnostic it must give back: nothing is decoded, and the counts say by how much.
HEAD_SHORT: list[tuple[str, bytes, int]] = [
    ("value", bytes(8), 24),
    ("text", bytes(8), 36),
    ("daytimer", bytes(8), 28),
    ("weather", bytes(8), 24),
]


@pytest.mark.parametrize(("table", "body", "declared"), HEAD_SHORT, ids=[t for t, _, _ in HEAD_SHORT])
def test_a_body_shorter_than_the_first_header_reports_its_counts(table: str, body: bytes, declared: int) -> None:
    """§5.6: a body that cannot even hold one header is an empty table plus one diagnostic."""
    records, diagnostics = DECODERS[table](body)
    assert records == []
    assert len(diagnostics) == 1
    assert diagnostics[0].reason == f"truncated-table:{table}"
    assert diagnostics[0].subject == f"decode_{table}_table"
    assert dict(diagnostics[0].detail) == {"declared_bytes": declared, "available_bytes": 8}


_HEAD_UUID = bytes.fromhex("443322116655887799aabbccddee0011")

#: A record whose count field is negative (§5.3's signed count), and the counts the
#: diagnostic must carry: the bytes the declared count would have needed, and zero.
NEGATIVE_COUNT: list[tuple[str, bytes, int]] = [
    ("daytimer", _HEAD_UUID + _DOUBLE.pack(0.5) + (-2).to_bytes(4, "little", signed=True), 48),
    ("weather", _HEAD_UUID + (0).to_bytes(4, "little") + (-2).to_bytes(4, "little", signed=True), 136),
]


@pytest.mark.parametrize(("table", "body", "declared"), NEGATIVE_COUNT, ids=[t for t, _, _ in NEGATIVE_COUNT])
def test_a_negative_count_reports_the_bytes_it_asked_for(table: str, body: bytes, declared: int) -> None:
    """§5.3 + §5.6: a negative count never moves the cursor backwards — it truncates, and says so."""
    records, diagnostics = DECODERS[table](body)
    assert records == []
    assert _diagnostic_of((records, diagnostics)) == {
        "reason": f"truncated-table:{table}",
        "subject": f"decode_{table}_table",
        "detail": {"declared_bytes": declared, "available_bytes": 0},
    }


def test_a_record_that_is_exactly_the_header_is_an_empty_text_record() -> None:
    """§5.2's boundary: a header that fills the body is a complete record with no text.

    The comparison against the header size is a boundary, and the boundary is what
    decides whether the last record of a table is decoded or thrown away.
    """
    body = bytes.fromhex("443322116655887799aabbccddee0011efcdab890123456789abcdef01234567") + (0).to_bytes(4, "little")
    records, diagnostics = decode_text_records(body)
    assert len(records) == 1
    assert records[0].text == ""
    assert diagnostics == []


def test_the_second_record_is_read_at_its_own_offset() -> None:
    """§5.3: a table is a sequence — the cursor has to advance past record one.

    Each record's length is declared by its own head, so every read after the
    first is at a non-zero offset; a decoder that keeps reading at zero returns
    the first record twice and still looks self-consistent. The two records here
    carry different UUIDs, defaults and timer counts for exactly that reason.
    """
    body = _daytimer_body(count=1, timers=1) + _daytimer_body(
        count=2, timers=2, uuid_hex="112233445566778899aabbccddee0011", default=1.5
    )
    records, diagnostics = decode_daytimer_records(body)
    assert diagnostics == []
    assert [record.default_value for record in records] == [0.5, 1.5]
    assert [len(record.timers) for record in records] == [1, 2]
    assert records[0].uuid.startswith("11223344-") or records[1].uuid.startswith("11223344-")
    assert {record.uuid for record in records} == {
        "11223344-5566-7788-99aabbccddee0011",
        "44332211-6655-8877-99aabbccddee0011",
    }


def test_bytes_left_after_a_complete_record_are_reported_not_reread() -> None:
    """§5.6: the cursor is past the record, so a short tail is a truncation, not more data.

    The remaining-bytes count is measured from the cursor; get it wrong in the
    other direction and a short tail looks like a full record — the decoder then
    reads past the end or, worse, reports no problem at all.
    """
    body = _daytimer_body(count=1, timers=1) + bytes(3)
    records, diagnostics = decode_daytimer_records(body)
    assert len(records) == 1
    assert _diagnostic_of((records, diagnostics)) == {
        "reason": "truncated-table:daytimer",
        "subject": "decode_daytimer_table",
        "detail": {"declared_bytes": 28, "available_bytes": 3},
    }


def test_text_bytes_that_run_out_are_a_truncation_not_a_short_text() -> None:
    """§5.2: a declared text length the body cannot hold drops the record.

    This is the row §5.2 contrasts with the short-pad case: the text itself is
    incomplete, so nothing is kept: ``declared_bytes`` is the record size the head
    asks for and ``available_bytes`` the text bytes that are actually there.
    """
    body = (
        bytes.fromhex("443322116655887799aabbccddee0011efcdab890123456789abcdef01234567")
        + (10).to_bytes(4, "little")
        + b"hello"
    )
    records, diagnostics = decode_text_records(body)
    assert records == []
    assert _diagnostic_of((records, diagnostics)) == {
        "reason": "truncated-table:text",
        "subject": "decode_text_table",
        "detail": {"declared_bytes": 46, "available_bytes": 41},
    }


def test_text_records_leave_the_cursor_after_the_record_they_decoded() -> None:
    """§5.6 for the text table: a short tail after a complete record is a truncation.

    Each table walks the body on its own, so this is the text table's copy of the
    daytimer boundary — the remaining count is measured from the cursor, and a
    first record is identical either way.
    """
    one = (
        bytes.fromhex("443322116655887799aabbccddee0011efcdab890123456789abcdef01234567")
        + (2).to_bytes(4, "little")
        + b"ok"
    )
    complete = one + bytes(2)  # §5.2's two filler bytes after the text
    assert [record.text for record in decode_text_records(complete)[0]] == ["ok"]
    assert decode_text_records(complete)[1] == []
    records, diagnostics = decode_text_records(complete + bytes(4))
    assert [record.text for record in records] == ["ok"]
    assert _diagnostic_of((records, diagnostics)) == {
        "reason": "truncated-table:text",
        "subject": "decode_text_table",
        "detail": {"declared_bytes": 36, "available_bytes": 4},
    }


def test_the_snapshot_wrapper_forwards_the_forecast_base() -> None:
    """§5.5 + §10.5: the table wrapper is a pass-through, so the base has to survive it.

    ``tables.weather_entry_time`` exists so a consumer of the table does not
    import the time base; if it dropped ``base``, the LC-A.3-3 switch-point would
    be reachable only from the other module and the two spellings would drift.
    """
    other_base = EPOCH_2009_UTC + timedelta(days=1)
    assert weather_entry_time(3_600) == EPOCH_2009_UTC + timedelta(hours=1)
    assert weather_entry_time(3_600, base=other_base) == other_base + timedelta(hours=1)
