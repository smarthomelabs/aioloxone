"""The §3.5 message carriers and the single §3.6 mapping to contract events.

Every case of ``docs/spec/vectors/messages.json`` is run from the file (§10.3),
against **both** halves of the mapping: :func:`to_contract_events`, the one
mapping the transport uses, and :func:`expected_events`, the ``expected.jsonl``
line renderer ``docs/corpus.md`` defines for the conformance corpus. The two are
also compared with each other, because §10.5 forbids one of them carrying a row
the other lacks. The vectors' own ``{"event": …}`` spelling is not library
behaviour, so this file projects it from the corpus lines (:func:`_vector_view`)
and nowhere else does.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st
from jsonschema import Draft202012Validator, FormatChecker, ValidationError

from aioloxone.contract import (
    DaytimerEntry,
    DaytimerEvent,
    OutOfService,
    StateValue,
    TextStateEvent,
    WeatherEntry,
    WeatherEvent,
)
from aioloxone.protocol.messages import (
    UNSTAMPED_TS,
    BinaryFile,
    DaytimerTable,
    KeepaliveReply,
    Message,
    TextFile,
    TextReply,
    TextTable,
    ValueTable,
    WeatherTable,
    expected_events,
    to_contract_events,
)
from aioloxone.protocol.tables import (
    DaytimerTableEntry,
    StateEntry,
    TextEntry,
    WeatherTableEntry,
)
from aioloxone.protocol.timebase import loxone_time_from_2009_epoch
from aioloxone.testing.corpus import CORPUS_EXPECTED_TYPES, CorpusError, load_corpus
from aioloxone.testing.replay import decode_frames

REPO_ROOT = Path(__file__).resolve().parents[2]
UUID_A = "0f1e5a17-2002-4a01-a1b2c3d4e5f62002"
VECTORS = REPO_ROOT / "docs" / "spec" / "vectors" / "messages.json"
CORPUS_ROOT = REPO_ROOT / "tests" / "corpus"
CORPUS_DOC = REPO_ROOT / "docs" / "corpus.md"
CONTRACT_SCHEMA = REPO_ROOT / "schema" / "contract-v1.json"


def _contract_state_row_is_real() -> bool:
    """Whether :class:`aioloxone.contract.StateValue` can be built in this tree.

    ``src/aioloxone/contract.py`` in this lane repository is the WP-H.2 interface
    stub, whose ``__post_init__`` raises on purpose so a stale cross-lane import
    fails loudly. Constructing a ``StateValue`` therefore cannot run here; the
    value-table row of §3.6 is still asserted below, and it executes in full once
    the contract lane's real module lands. See the WP-R.3 protocol report,
    BLOCKED-contract-stub-1.
    """
    try:
        StateValue(value=0.0, ts=UNSTAMPED_TS, confirmed=True)
    except NotImplementedError:
        return False
    return True


#: Skip reason for the rows that need a real contract ``StateValue``.
_STATE_ROW = "contract.StateValue is a WP-H.2 interface stub in this tree (BLOCKED-contract-stub-1)"
_STATE_ROW_OK = _contract_state_row_is_real()


def _require_state_row(kind: str = "") -> None:
    """Skip the calling test when the contract stub refuses to build a value state."""
    if not _STATE_ROW_OK and kind in ("", "value_table"):
        pytest.skip(_STATE_ROW)


def _cases() -> list[dict[str, Any]]:
    """Every case of the messages vector file."""
    document: dict[str, Any] = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = document["cases"]
    return cases


def _case_ids() -> list[str]:
    """Vector case ids, so a dropped case fails by name."""
    return [str(case["id"]) for case in _cases()]


def _value_table(spec: dict[str, Any]) -> Message:
    """Identifier 2's carrier from the vector's ``entries`` objects (§5.1)."""
    return ValueTable(
        entries=tuple(StateEntry(uuid=entry["uuid"], value=float(entry["value"])) for entry in spec["entries"]),
    )


def _text_table(spec: dict[str, Any]) -> Message:
    """Identifier 3's carrier (§5.2)."""
    return TextTable(
        entries=tuple(
            TextEntry(uuid=record["uuid"], icon_uuid=record["icon_uuid"], text=record["text"])
            for record in spec["entries"]
        ),
    )


def _daytimer_table(spec: dict[str, Any]) -> Message:
    """Identifier 4's carrier (§5.3)."""
    return DaytimerTable(
        entries=tuple(
            DaytimerTableEntry(
                uuid=record["uuid"],
                default_value=float(record["default_value"]),
                timers=tuple(DaytimerEntry(**timer) for timer in record["entries"]),
            )
            for record in spec["entries"]
        ),
    )


def _weather_table(spec: dict[str, Any]) -> Message:
    """Identifier 7's carrier; the raw 2009 instant goes through the single helper (§5.4, §9.2)."""
    return WeatherTable(
        entries=tuple(
            WeatherTableEntry(
                uuid=record["uuid"],
                last_update=loxone_time_from_2009_epoch(record["last_update_seconds_2009_utc"]),
                forecasts=tuple(WeatherEntry(**forecast) for forecast in record["entries"]),
            )
            for record in spec["entries"]
        ),
    )


def _text_reply(spec: dict[str, Any]) -> Message:
    """Identifier 0's carrier (§3.5)."""
    return TextReply(text=spec["text"])


def _text_file(spec: dict[str, Any]) -> Message:
    """§10.6's carrier for a text-content file."""
    return TextFile(text=spec["text"])


def _binary_file(spec: dict[str, Any]) -> Message:
    """Identifier 1's binary carrier (§2.2)."""
    return BinaryFile(data=bytes.fromhex(spec.get("bytes", "")))


def _keepalive(spec: dict[str, Any]) -> Message:
    """Identifier 6's carrier (§8.2)."""
    del spec
    return KeepaliveReply()


def _out_of_service(spec: dict[str, Any]) -> Message:
    """Identifier 5's carrier, the contract's own event (§3.6)."""
    del spec
    return OutOfService()


#: The vector's ``message`` names, one builder each (§3.5 plus §10.6).
_BUILDERS: dict[str, Callable[[dict[str, Any]], Message]] = {
    "value_table": _value_table,
    "text_table": _text_table,
    "daytimer_table": _daytimer_table,
    "weather_table": _weather_table,
    "text_reply": _text_reply,
    "text_file": _text_file,
    "binary_file": _binary_file,
    "keepalive": _keepalive,
    "out_of_service": _out_of_service,
}


def _message(spec: dict[str, Any]) -> Message:
    """Rebuild one §3.5 carrier from the vector's ``message`` object."""
    kind = spec["message"]
    if kind not in _BUILDERS:
        pytest.fail(f"unhandled message kind {kind!r}")
    return _BUILDERS[kind](spec)


def _contract_events_from_spec(spec: dict[str, Any]) -> tuple[object, ...]:
    """Build the §3.6 events the vector's *given* data implies, as contract objects."""
    kind = spec["message"]
    if kind == "value_table":
        # §3.6: confirmed=True because the Miniserver reported it, and the ts the
        # protocol layer is allowed to supply is the sentinel, never a clock read.
        return tuple(
            StateValue(value=float(entry["value"]), ts=UNSTAMPED_TS, confirmed=True) for entry in spec["entries"]
        )
    if kind in ("text_table", "daytimer_table", "weather_table"):
        return _contract_events_from_records(kind, spec["entries"])
    if kind == "out_of_service":
        return (OutOfService(),)
    return ()  # §3.6: identifiers 0, 1 and 6 are transport-level and yield nothing


def _contract_events_from_records(kind: str, records: list[dict[str, Any]]) -> tuple[object, ...]:
    """Build the record-shaped §3.6 events of one table carrier from the vector data."""
    if kind == "text_table":
        return tuple(
            TextStateEvent(uuid=record["uuid"], icon_uuid=record["icon_uuid"], text=record["text"])
            for record in records
        )
    if kind == "daytimer_table":
        return tuple(
            DaytimerEvent(
                uuid=record["uuid"],
                default_value=float(record["default_value"]),
                entries=tuple(DaytimerEntry(**timer) for timer in record["entries"]),
            )
            for record in records
        )
    return tuple(
        WeatherEvent(
            uuid=record["uuid"],
            last_update=loxone_time_from_2009_epoch(record["last_update_seconds_2009_utc"]),
            entries=tuple(WeatherEntry(**forecast) for forecast in record["entries"]),
        )
        for record in records
    )


#: ``docs/corpus.md`` gives each §3.6 row a corpus ``type`` tag; the vector file
#: names the same row by its contract class. This table is the only place that
#: knows both spellings — the library emits the corpus line, the spec pins the
#: vector, and neither imports the other.
_TAG_TO_VECTOR_EVENT: dict[str, str] = {
    "state": "StateValue",
    "text_state": "TextStateEvent",
    "daytimer": "DaytimerEvent",
    "weather": "WeatherEvent",
    "out_of_service": "OutOfService",
}


def _to_zulu(text: str) -> str:
    """Print an ISO 8601 offset instant in the vector file's ``Z`` spelling."""
    return datetime.fromisoformat(text).astimezone(UTC).isoformat().replace("+00:00", "Z")


def _vector_view(message: Message) -> list[dict[str, Any]]:
    """Render :func:`expected_events` in the shape ``vectors/messages.json`` pins.

    Three differences, all of them the vector file's spelling and none of them
    library behaviour: the row is named by ``event`` with the contract class name
    instead of the corpus ``type`` tag, a value row carries the ``confirmed`` the
    corpus line leaves implied, and the weather instant prints ``Z`` for the same
    offset the corpus prints as ``+00:00``.
    """
    rows: list[dict[str, Any]] = []
    for line in expected_events(message):
        tag = str(line["type"])
        row = {key: value for key, value in line.items() if key != "type"}
        if tag == "state":
            row["confirmed"] = True
        if tag == "weather":
            row["last_update"] = _to_zulu(str(row["last_update"]))
        rows.append({"event": _TAG_TO_VECTOR_EVENT[tag], **row})
    return rows


@pytest.mark.parametrize("case_id", _case_ids())
def test_messages_vector_projection(case_id: str) -> None:
    """One vector case: the projection equals what the file pins, key for key."""
    case = next(entry for entry in _cases() if entry["id"] == case_id)
    message = _message(case["given"]["message"])
    assert _vector_view(message) == case["expect"]["events"]


@pytest.mark.parametrize("case_id", _case_ids())
def test_messages_vector_contract_mapping(case_id: str) -> None:
    """The same case through the mapping the transport actually uses (§3.6)."""
    case = next(entry for entry in _cases() if entry["id"] == case_id)
    spec = case["given"]["message"]
    _require_state_row(spec["message"])
    message = _message(spec)
    assert to_contract_events(message) == _contract_events_from_spec(spec)


@pytest.mark.parametrize("case_id", _case_ids())
def test_both_mappings_agree_on_order_and_kind(case_id: str) -> None:
    """§10.5: one mapping, two views — they cannot list different rows."""
    case = next(entry for entry in _cases() if entry["id"] == case_id)
    _require_state_row(case["given"]["message"]["message"])
    message = _message(case["given"]["message"])
    assert [type(event).__name__ for event in to_contract_events(message)] == [
        row["event"] for row in _vector_view(message)
    ]


def test_vector_file_covers_every_carrier() -> None:
    """The file is run whole, and every §3.5 carrier plus §10.6's ``TextFile`` appears in it."""
    kinds = {case["given"]["message"]["message"] for case in _cases()}
    assert kinds == {
        "value_table",
        "text_table",
        "daytimer_table",
        "weather_table",
        "text_reply",
        "text_file",
        "binary_file",
        "keepalive",
        "out_of_service",
    }


def test_out_of_service_is_the_contract_carrier_itself() -> None:
    """§3.6: identifier 5 maps to the contract's own ``OutOfService``, not a copy."""
    assert to_contract_events(OutOfService()) == (OutOfService(),)
    assert type(to_contract_events(OutOfService())[0]) is OutOfService


def test_an_unmapped_carrier_is_refused_not_dropped() -> None:
    """§10.5: the mapping is complete, so a carrier it has no row for is a bug, not silence."""

    class _CarrierWithNoRow:
        """A carrier the framer must never build; its name has to reach the log."""

    stranger = cast("Message", _CarrierWithNoRow())
    for mapping in (to_contract_events, expected_events):
        with pytest.raises(RuntimeError) as caught:
            mapping(stranger)
        assert str(caught.value) == "no §3.6 mapping for message carrier _CarrierWithNoRow"


def test_text_table_yields_no_numeric_state() -> None:
    """§3.6: the text stream has no float semantics — no ``StateValue`` is fabricated."""
    _require_state_row("text_table")
    message = TextTable(entries=(TextEntry(uuid="u", icon_uuid="i", text="hello"),))
    assert all(not isinstance(event, StateValue) for event in to_contract_events(message))


def test_transport_level_messages_yield_nothing() -> None:
    """§3.6 [D v16 p. 20 + P]: identifiers 0, 1 and 6 produce no consumer-facing state."""
    for message in (
        TextReply(text="{}"),
        TextFile(text="<svg/>"),
        BinaryFile(data=b"\x00\x01"),
        KeepaliveReply(),
    ):
        assert to_contract_events(message) == ()
        assert expected_events(message) == []


def test_no_line_is_written_in_the_vector_spelling() -> None:
    """C1: ``expected_events`` feeds ``expected.jsonl``, so no vector key may appear.

    ``{"event": …}`` and an explicit ``confirmed`` belong to
    ``docs/spec/vectors/messages.json``; the corpus line is tagged by ``type`` and
    its tags come from the corpus loader's own list, not from a class name.
    """
    for message in (
        ValueTable(entries=(StateEntry(uuid="u", value=1.0),)),
        TextTable(entries=(TextEntry(uuid="u", icon_uuid="i", text="t"),)),
        _daytimer_message([("u", 0.5, [(1, 0, 1440, 1, 1.0)])]),
        _weather_row(),
        OutOfService(),
    ):
        for line in expected_events(message):
            assert "event" not in line
            assert "confirmed" not in line
            assert line["type"] in CORPUS_EXPECTED_TYPES


def test_empty_tables_map_to_no_events() -> None:
    """A zero-length table body completes (§3.1) and maps to nothing, not to a phantom."""
    for message in (
        ValueTable(entries=()),
        TextTable(entries=()),
        DaytimerTable(entries=()),
        WeatherTable(entries=()),
    ):
        assert to_contract_events(message) == ()


def test_mapping_is_a_pure_function_of_the_message() -> None:
    """§1.4: no clock, no logging, no state — the same carrier maps to equal events twice."""
    _require_state_row("value_table")
    message = ValueTable(entries=(StateEntry(uuid="11223344-5566-7788-99aabbccddee0011", value=1.0),))
    first = to_contract_events(message)
    second = to_contract_events(message)
    assert first == second
    event = first[0]
    assert isinstance(event, StateValue)
    assert event.ts == UNSTAMPED_TS


@pytest.mark.skipif(not _STATE_ROW_OK, reason=_STATE_ROW)
@given(values=st.lists(st.floats(allow_nan=False, allow_infinity=False), max_size=25))
def test_every_value_entry_becomes_one_confirmed_state(values: list[float]) -> None:
    """§3.6 with ``hypothesis``: one event per record, stream order, always confirmed."""
    message = ValueTable(entries=tuple(StateEntry(uuid=f"u{n}", value=v) for n, v in enumerate(values)))
    states = [event for event in to_contract_events(message) if isinstance(event, StateValue)]
    assert [state.value for state in states] == values
    assert all(state.confirmed for state in states)
    assert all(state.ts is UNSTAMPED_TS for state in states)


#: One daytimer record: a uuid, its default value and up to three timers.
_TIMER = st.tuples(
    st.integers(min_value=0, max_value=3),
    st.integers(min_value=0, max_value=1440),
    st.integers(min_value=0, max_value=1440),
    st.booleans(),
    st.floats(allow_nan=False),
)
_RECORD = st.tuples(st.text(max_size=8), st.floats(allow_nan=False), st.lists(_TIMER, max_size=3))


def _daytimer_message(records: list[tuple[str, float, list[tuple[int, int, int, int, float]]]]) -> DaytimerTable:
    """Build one §5.3 carrier from generated records."""
    return DaytimerTable(
        entries=tuple(
            DaytimerTableEntry(
                uuid=uuid,
                default_value=default_value,
                timers=tuple(
                    DaytimerEntry(
                        mode=mode,
                        from_minutes=started,
                        to_minutes=ended,
                        need_activate=need_activate,
                        value=value,
                    )
                    for mode, started, ended, need_activate, value in timers
                ),
            )
            for uuid, default_value, timers in records
        )
    )


@given(records=st.lists(_RECORD, max_size=4))
def test_daytimer_records_map_with_their_timers_intact(
    records: list[tuple[str, float, list[tuple[int, int, int, int, float]]]],
) -> None:
    """§3.6 + §5.3: the mapping carries the timer list through unchanged, minutes still raw."""
    daytimers = [event for event in to_contract_events(_daytimer_message(records)) if isinstance(event, DaytimerEvent)]
    assert [event.uuid for event in daytimers] == [uuid for uuid, _, _ in records]
    assert [event.entries for event in daytimers] == [
        tuple(
            DaytimerEntry(
                mode=mode,
                from_minutes=started,
                to_minutes=ended,
                need_activate=need_activate,
                value=value,
            )
            for mode, started, ended, need_activate, value in timers
        )
        for _, _, timers in records
    ]


def _weather_row(seconds_since_2009: int = 0) -> WeatherTable:
    """One §5.4 weather record with a single forecast, for the corpus-line tests."""
    return WeatherTable(
        entries=(
            WeatherTableEntry(
                uuid="c0ffee40-0001-0002-0304050607080909",
                last_update=loxone_time_from_2009_epoch(seconds_since_2009),
                forecasts=(
                    WeatherEntry(
                        timestamp_raw=555560000,
                        weather_type=3,
                        wind_direction=180,
                        solar_radiation=250,
                        relative_humidity=64,
                        temperature=7.5,
                        perceived_temperature=5.25,
                        dew_point=1.0,
                        precipitation=0.5,
                        wind_speed=12.5,
                        barometric_pressure=1013.25,
                    ),
                ),
            ),
        )
    )


def _text_row(text: str = "synthetic text") -> TextTable:
    """One §5.2 text record, with the corpus sample's uuids."""
    return TextTable(
        entries=(
            TextEntry(
                uuid="c0ffee01-0001-0002-030405060708090b",
                icon_uuid="deadbeef-0001-0002-030405060708090c",
                text=text,
            ),
        )
    )


def _value_row(value: float = 23.5) -> ValueTable:
    """One §5.1 value record, with the corpus sample's uuid."""
    return ValueTable(entries=(StateEntry(uuid="c0ffee00-0001-0002-030405060708090a", value=value),))


#: One message per corpus tag (§3.6's rows, tagged as ``docs/corpus.md`` tags them).
_ROWS_BY_TAG: tuple[tuple[str, Message], ...] = (
    ("state", _value_row()),
    ("text_state", _text_row()),
    (
        "daytimer",
        _daytimer_message([("c0ffee30-0001-0002-0304050607080908", 0.5, [(1, 420, 1320, 1, 1.0)])]),
    ),
    ("weather", _weather_row()),
    ("out_of_service", OutOfService()),
)


def _documented_corpus_lines() -> list[dict[str, Any]]:
    """The example lines of ``docs/corpus.md`` §"expected.jsonl", parsed out of the document.

    The document is the specification of this renderer, so the test reads the
    shape out of the file instead of restating it here: the fenced block under the
    ``expected.jsonl`` heading is the only statement of what a conforming decoder
    must emit, and a key it does not list is a key this lane must not invent.
    """
    text = CORPUS_DOC.read_text(encoding="utf-8")
    section = text.split("### `expected.jsonl`", 1)[1]
    block = section.split("```json", 1)[1].split("```", 1)[0]
    return [json.loads(line) for line in block.splitlines() if line.strip()]


@pytest.mark.skipif(
    not CORPUS_DOC.exists(),
    reason="docs/corpus.md is repository documentation and does not ship in the sdist (finding L-M9)",
)
def test_expected_events_has_the_line_shape_docs_corpus_md_documents() -> None:
    """C1: every key of the documented line, and no key the document does not list.

    The document gives two worked lines; the assertion is the key set of each, so
    an added ``confirmed`` or a renamed ``event`` fails against the spec file
    itself rather than against a copy of it kept in this test.
    """
    documented = _documented_corpus_lines()
    assert [line["type"] for line in documented] == ["state", "text_state"]
    emitted = {line["type"]: line for line in (*expected_events(_value_row()), *expected_events(_text_row()))}
    for line in documented:
        assert emitted[line["type"]].keys() == line.keys()
    assert emitted["state"]["value"] == documented[0]["value"]


@pytest.mark.parametrize(("tag", "message"), _ROWS_BY_TAG, ids=[tag for tag, _ in _ROWS_BY_TAG])
def test_every_line_is_the_contract_shape_plus_its_tag(tag: str, message: Message) -> None:
    """``docs/corpus.md``: the lines are ``schema/contract-v1.json`` shapes with a ``type`` tag.

    Each contract row must validate against the root schema — its ``oneOf`` with
    ``additionalProperties: false`` per event is what rejects the vector spelling
    (``event`` plus an explicit ``confirmed``). The ``state`` row is the documented
    corpus-only exception: the root schema refuses it, and its key set is
    ``type``/``uuid``/``value`` with the flag implied rather than printed.
    """
    (line,) = expected_events(message)
    assert line["type"] == tag
    if tag == "state":
        assert set(line) == {"type", "uuid", "value"}
        with pytest.raises(ValidationError, match="is not valid under any of the given schemas"):
            _contract_validator().validate(line)
        return
    _contract_validator().validate(line)


def _contract_validator() -> Draft202012Validator:
    """A validator for ``schema/contract-v1.json`` as it ships (root ``oneOf``, formats checked)."""
    schema = json.loads(CONTRACT_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


#: ``tests/corpus/tables-text-alignment/meta.json`` is listed by ``.r3-forbidden``
#: (WP-H.2 removed it with the rest of the Ported files) and ``tests/corpus/`` is
#: the testing lane's row, so this lane cannot supply it and the loader refuses
#: that one entry. Reported as **BLOCKED-corpus-meta-1**; every other entry runs.
_UNLOADABLE_CORPUS = frozenset({"tables-text-alignment"})


def _corpus_entries_with_expected() -> list[str]:
    """Every corpus entry that records expected lines."""
    return sorted(entry.name for entry in CORPUS_ROOT.iterdir() if (entry / "expected.jsonl").is_file())


@pytest.mark.parametrize("entry", _corpus_entries_with_expected())
def test_expected_events_reproduces_the_shipped_expected_jsonl(entry: str) -> None:
    """C1's regression witness: the recorded lines are the target, not a hand-written copy.

    :func:`aioloxone.testing.replay.to_expected` appends :func:`expected_events`
    per decoded message and the corpus tests compare the result with the entry's
    ``expected.jsonl`` line for line. Running the same comparison here keeps the
    break visible inside the lane that can cause it.
    """
    directory = CORPUS_ROOT / entry
    try:
        corpus = load_corpus(directory)
    except CorpusError as exc:
        if entry not in _UNLOADABLE_CORPUS:
            raise
        pytest.skip(f"{entry}: {exc} (BLOCKED-corpus-meta-1)")
    recorded = [
        json.loads(text)
        for text in (directory / "expected.jsonl").read_text(encoding="utf-8").splitlines()
        if text.strip()
    ]
    emitted = [line for message in decode_frames(corpus.frames) for line in expected_events(message)]
    assert emitted == recorded


@pytest.mark.parametrize(
    "message",
    [
        TextReply(text="MARKER"),
        TextFile(text="MARKER"),
        TextTable(entries=(TextEntry(uuid=UUID_A, icon_uuid=UUID_A, text="MARKER"),)),
        ValueTable(entries=(StateEntry(uuid=UUID_A, value=135790.0),)),
    ],
)
def test_no_carrier_prints_its_payload(message: Message) -> None:
    """auth §9.1, structure SR-7.2: a raw body or table never prints, not even inside its container."""
    rendered = repr(message)
    assert "MARKER" not in rendered
    assert "135790" not in rendered
    if isinstance(message, TextTable | ValueTable):
        assert UUID_A in rendered  # uuids may show
