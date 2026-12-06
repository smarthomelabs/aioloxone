"""Weather: the ``weatherServer`` section and the weather table streams.

Behaviour source: ``docs/spec/controls/weather.md`` (+ ``docs/spec/controls/README.md``).
Every ``ctl-we-*`` case of
``docs/spec/vectors/controls-energy-audio-weather-system.json`` is loaded from that
file and asserted here — no vector value is retyped [WP-R §5.4, README §Vectors].

Two committed fixtures feed the rest: the structure test house carries the
``weatherServer`` section (states, formats, ``weatherFieldTypes``,
``weatherTypeTexts``), and the protocol lane's weather-table corpus
``tests/corpus/tables-weather/expected.jsonl`` carries an entry of the documented
identifier-7 layout.  Both are read here, so no value is invented.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from hypothesis import example, given
from hypothesis import strategies as st

from aioloxone.contract import WeatherEntry
from aioloxone.controls.weather import (
    STREAM_NAMES,
    ForecastEntry,
    WeatherCondition,
    WeatherField,
    WeatherServer,
    WeatherSnapshot,
    decode_weather_table,
)
from aioloxone.protocol.tables import WeatherTableEntry
from aioloxone.structure.model import WeatherServerInfo
from fixtures import REPOSITORY_ROOT, load_synthetic_house

VECTOR_FILE = REPOSITORY_ROOT / "docs" / "spec" / "vectors" / "controls-energy-audio-weather-system.json"
WEATHER_CORPUS = REPOSITORY_ROOT / "tests" / "corpus" / "tables-weather" / "expected.jsonl"


def lane_vectors() -> list[dict[str, Any]]:
    """Return this lane's weather cases from the shared vector file."""
    document: dict[str, Any] = json.loads(VECTOR_FILE.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = document["cases"]
    return [case for case in cases if str(case["id"]).startswith("ctl-we-")]


LANE_VECTORS = lane_vectors()


def vector(case_id: str) -> dict[str, Any]:
    """Return one vector case by id."""
    return next(case for case in LANE_VECTORS if case["id"] == case_id)


def house_section() -> dict[str, Any]:
    """Return the ``weatherServer`` section of the structure test house.

    The house is loaded through ``tests/controls/fixtures.py`` — its own shape, copied
    by nobody here.
    """
    section: dict[str, Any] = load_synthetic_house()["weatherServer"]
    return section


def house_server() -> WeatherServer:
    """Return the typed view of the house section, as ``from_info`` builds it."""
    section = house_section()
    info = WeatherServerInfo(states=dict(section["states"]), formats=dict(section["format"]), raw=section)
    server = WeatherServer.from_info(info)
    assert server is not None
    return server


def corpus_entries() -> list[dict[str, Any]]:
    """Return the entries the protocol lane's weather corpus expects, from its own file."""
    rows = [json.loads(line) for line in WEATHER_CORPUS.read_text(encoding="utf-8").splitlines() if line.strip()]
    entries: list[dict[str, Any]] = rows[0]["entries"]
    return entries


def corpus_table() -> WeatherTableEntry:
    """Return a weather table built from the corpus row's own values."""
    row = json.loads(WEATHER_CORPUS.read_text(encoding="utf-8").splitlines()[0])
    entries = tuple(WeatherEntry(**entry) for entry in row["entries"])
    return WeatherTableEntry(
        uuid=row["uuid"],
        last_update=datetime.fromisoformat(row["last_update"]),
        forecasts=entries,
    )


def make_entry(**overrides: Any) -> WeatherEntry:
    """Return a weather entry of the documented layout, with a few fields overridden."""
    values: dict[str, Any] = dict(corpus_entries()[0])
    values.update(overrides)
    return WeatherEntry(**values)


def test_lane_owns_the_weather_vectors_of_the_shared_file() -> None:
    """Every ``ctl-we-*`` case of the shared vector file reaches a test below."""
    assert [case["id"] for case in LANE_VECTORS] == [f"ctl-we-{index:03d}" for index in range(1, 5)]


def test_condition_comes_from_the_numeric_id_vector() -> None:
    """``ctl-we-001``: ids 8 and 9 are the documented gap and unknown ids never guess."""
    case = vector("ctl-we-001")
    got = [WeatherCondition.from_type_id(type_id).name for type_id in case["given"]["ids"]]
    assert got == case["expect"]["conditions"]


def test_a_boolean_is_not_a_condition_id_vector() -> None:
    """``ctl-we-002``: a boolean payload is not a number, so it names no condition."""
    case = vector("ctl-we-002")
    got = [WeatherCondition.from_type_id(type_id).name for type_id in case["given"]["ids"]]
    assert got == case["expect"]["conditions"]


def test_field_types_are_sorted_by_id_vector() -> None:
    """``ctl-we-003``: JSON object order carries no meaning; entries without an id are skipped."""
    case = vector("ctl-we-003")
    info = WeatherServerInfo(states={}, formats={}, raw={"weatherFieldTypes": case["given"]["raw"]})
    server = WeatherServer.from_info(info)
    assert server is not None
    assert [field.id for field in server.fields] == case["expect"]["ids"]
    assert server.field(3) == WeatherField(id=3, name="f3")
    assert server.field(99) is None


def test_a_missing_section_is_no_subscription_vector() -> None:
    """``ctl-we-004``: no weatherServer section is a normal configuration, not a broken one."""
    case = vector("ctl-we-004")
    assert WeatherServer.from_info(case["given"]["section"]) == case["expect"]["server"]


def test_condition_table_is_the_device_list_with_the_8_9_gap() -> None:
    """The ids are the wire fact; 8 and 9 and everything outside the table is unknown."""
    assert [int(member) for member in WeatherCondition if member is not WeatherCondition.UNKNOWN] == [
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        20,
        21,
        22,
        23,
        24,
        25,
        26,
        27,
        28,
        29,
    ]
    assert WeatherCondition.from_type_id(8) is WeatherCondition.UNKNOWN
    assert WeatherCondition.from_type_id(9) is WeatherCondition.UNKNOWN
    assert WeatherCondition.from_type_id(0) is WeatherCondition.UNKNOWN
    assert WeatherCondition.from_type_id(30) is WeatherCondition.UNKNOWN
    assert WeatherCondition.from_type_id(-1) is WeatherCondition.UNKNOWN
    assert WeatherCondition.from_type_id([3]) is WeatherCondition.UNKNOWN
    assert WeatherCondition.from_type_id({"id": 3}) is WeatherCondition.UNKNOWN
    for member in WeatherCondition:
        assert WeatherCondition.from_type_id(int(member)) is member


def test_condition_reading_keeps_zero_apart_from_no_value() -> None:
    """Id 0 is the documented *unknown*, which still means "a value arrived" [weather.md §5.1]."""
    entry = make_entry(weather_type=0)
    assert ForecastEntry(raw=entry).condition is WeatherCondition.UNKNOWN
    assert ForecastEntry(raw=make_entry(weather_type=18)).condition is WeatherCondition.THUNDERSTORMS
    assert ForecastEntry(raw=make_entry(temperature=0.0)).raw.temperature == 0.0  # 0 °C is a reading


def test_house_section_names_its_two_streams() -> None:
    """``states`` holds exactly ``actual`` and ``forecast``; the map inverts [D 397-404]."""
    server = house_server()
    section = house_section()
    assert dict(server.states) == section["states"]
    assert dict(server.formats) == section["format"]
    assert server.actual_uuid == section["states"]["actual"]
    assert server.forecast_uuid == section["states"]["forecast"]
    forecast_uuid = server.forecast_uuid
    assert forecast_uuid is not None
    assert server.state_name(forecast_uuid) == "forecast"
    assert server.state_name("00000000-0000-0000-0000000000000000") is None
    actual_uuid = server.actual_uuid
    assert actual_uuid is not None
    assert server.stream_of(actual_uuid) == "actual"
    assert server.stream_of("00000000-0000-0000-0000000000000000") is None
    assert STREAM_NAMES == ("actual", "forecast")


def test_house_section_field_types_and_texts() -> None:
    """The field list and the text table come from the section, sorted and filtered."""
    section = house_section()
    server = house_server()
    assert [field.id for field in server.fields] == sorted(entry["id"] for entry in section["weatherFieldTypes"])
    first = server.field(section["weatherFieldTypes"][0]["id"])
    assert first is not None
    assert first.name == section["weatherFieldTypes"][0]["name"]
    assert first.analog is True  # the fixture spells it 1; a flag is a flag
    assert first.unit == section["weatherFieldTypes"][0]["unit"]
    assert first.format == section["weatherFieldTypes"][0]["format"]
    assert server.type_texts == {int(key): text for key, text in section["weatherTypeTexts"].items()}
    # The fixture's own project-language labels sit under the numeric ids; id 3 is
    # PARTLY_CLOUDY in this device's list and the fixture words it "Demo overcast" —
    # the wording conflict weather.md §Condition decoding warns about.
    assert server.condition_text(WeatherCondition.PARTLY_CLOUDY) == section["weatherTypeTexts"]["3"]
    missing = WeatherServer(states={}, formats={}, fields=(), type_texts={})
    assert missing.condition_text(WeatherCondition.PARTLY_CLOUDY) is None
    assert missing.actual_uuid is None
    assert missing.forecast_uuid is None
    assert missing.fields == ()


def test_section_parsers_skip_unusable_entries() -> None:
    """Entries without an integer id and texts under a non-integer key are skipped [S]."""
    info = WeatherServerInfo(
        states={},
        formats={},
        raw={
            "weatherFieldTypes": [
                {"name": "no id"},
                {"id": "7", "name": "text id"},
                {"id": True},
                5,
                {"id": 2, "name": "two"},
            ],
            "weatherTypeTexts": {"3": "three", "later": "text", "4": 5, "": "empty key"},
        },
    )
    server = WeatherServer.from_info(info)
    assert server is not None
    assert [field.id for field in server.fields] == [2]  # a string id is not an int id
    spelled = WeatherServer.from_info(
        WeatherServerInfo(
            states={}, formats={}, raw={"weatherFieldTypes": [{"id": 4, "analog": "1"}, {"id": 5, "analog": True}]}
        )
    )
    assert spelled is not None
    assert spelled.fields[0].analog is True  # a flag spelled "1" is on
    assert spelled.fields[1].analog is True  # and a real true is on too
    assert server.fields[0].unit is None  # no unit is unknown-unit, not unitless-by-declaration
    assert server.fields[0].analog is False
    assert dict(server.type_texts) == {3: "three"}  # a non-integer key and a non-text value are skipped


def test_decode_maps_the_protocol_table_onto_typed_entries() -> None:
    """The protocol layer decodes; this family names the streams and decodes the condition."""
    table = corpus_table()
    snapshot = decode_weather_table(table)
    assert isinstance(snapshot, WeatherSnapshot)
    assert snapshot.uuid == table.uuid
    assert snapshot.last_update == table.last_update
    assert snapshot.kind is None  # a table carries no stream name of its own
    (entry,) = snapshot.entries
    assert isinstance(entry.raw, WeatherEntry)
    assert entry.raw.timestamp_raw == table.forecasts[0].timestamp_raw
    assert entry.condition is WeatherCondition.from_type_id(table.forecasts[0].weather_type)
    assert snapshot.first == entry
    assert dict(snapshot.fields) == {}


def test_decode_attaches_field_types_from_either_shape() -> None:
    """Field types ride along as a sequence or a mapping; no entry value depends on them."""
    table = corpus_table()
    fields = (WeatherField(id=0, name="temperature", analog=True, unit="°C"), WeatherField(id=7, name="wind"))
    from_sequence = decode_weather_table(table, fields)
    from_mapping = decode_weather_table(table, {field.id: field for field in fields})
    assert [field.id for field in from_sequence.fields.values()] == [0, 7]
    assert dict(from_mapping.fields) == dict(from_sequence.fields)
    assert from_sequence.fields[0].unit == "°C"
    assert from_sequence.entries[0].raw.temperature == table.forecasts[0].temperature


def test_the_first_entry_of_a_snapshot_may_be_absent() -> None:
    """An empty table decodes as an empty snapshot — distinct from no subscription."""
    empty = WeatherTableEntry(
        uuid="22222222-2222-4222-8222-222222222222",
        last_update=datetime(2026, 1, 1, tzinfo=UTC),
        forecasts=(),
    )
    snapshot = decode_weather_table(empty)
    assert snapshot.entries == ()
    assert snapshot.first is None


def test_the_server_labels_a_snapshot_with_the_stream_it_came_on() -> None:
    """``actual``/``forecast`` are how a caller tells the two tables apart [D 397-404]."""
    server = house_server()
    actual = corpus_table()
    labelled = server.snapshot(actual)
    assert labelled.kind is None  # the corpus uuid is not one of the house's stream uuids
    house_table = WeatherTableEntry(
        uuid=str(server.actual_uuid),
        last_update=actual.last_update,
        forecasts=actual.forecasts,
    )
    assert server.snapshot(house_table).kind == "actual"
    assert len(server.snapshot(house_table).fields) == len(server.fields)


def test_entry_time_is_converted_by_the_protocol_layers_named_helper() -> None:
    """The per-entry epoch is open (LC-A.3-3 / LC-A.12-5): one helper is the whole flip.

    The assertion compares entries to each other — spacing and ordering — because a
    consumer that must not be wrong does not trust the absolute wall clock here
    [weather.md §Timestamps, S].
    """
    entry = make_entry(timestamp_raw=555560000)
    converted = ForecastEntry(raw=entry).time
    earlier = ForecastEntry(raw=make_entry(timestamp_raw=555560000 - 3600)).time
    assert converted.tzinfo is not None
    assert converted > earlier
    assert converted - earlier == timedelta(seconds=3600)
    assert entry.timestamp_raw == 555560000  # the raw value stays available next to it


# ---------------------------------------------------------------------------
# property tests


@given(
    type_id=st.one_of(st.none(), st.booleans(), st.text(max_size=4), st.integers(-400, 400), st.floats(allow_nan=False))
)
@example("1.0")
@example("1e1")
def test_any_weather_type_value_decodes_to_a_condition_never_a_guess(type_id: object) -> None:
    """Every value decodes to a member of the frozen table, and only documented ids do."""
    condition = WeatherCondition.from_type_id(type_id)
    assert isinstance(condition, WeatherCondition)
    documented = {int(member) for member in WeatherCondition} - {8, 9}
    numeric = read_int(type_id)
    if numeric is None or numeric not in documented:
        assert condition is WeatherCondition.UNKNOWN
    else:
        assert int(condition) == numeric


#: An integer as text, after surrounding whitespace: an optional sign, then
#: decimal digits, with single underscores allowed between digit groups —
#: Python's integer literal grammar, written out so the oracle owes nothing to
#: the reader it checks.
_INTEGER_TEXT = re.compile(r"[+-]?\d+(?:_\d+)*")


def read_int(value: object) -> int | None:
    """Read a value as an int the way README §Value reading rules 2 and 4 allow.

    Independent of the library: ``bool`` and ``None`` are no number, an ``int``
    is itself, a ``float`` only when it has no fraction, and text only when the
    whole stripped text is an integer.
    """
    match value:
        case None | bool():
            return None
        case int():
            return value
        case float():
            return int(value) if float.is_integer(value) else None
        case str() if _INTEGER_TEXT.fullmatch(value.strip()):
            try:
                return int(value.strip())
            except ValueError:  # longer than Python's integer-text limit
                return None
        case _:
            return None


@given(offset=st.integers(min_value=0, max_value=96 * 3600))
def test_snapshot_entries_keep_their_order_and_spacing(offset: int) -> None:
    """A 96-hour forecast keeps its entry order; the first entry is the current one [O]."""
    entries = tuple(make_entry(timestamp_raw=555560000 + index * 3600 + offset) for index in range(4))
    table = WeatherTableEntry(
        uuid="33333333-3333-4333-8333-333333333333",
        last_update=datetime(2026, 1, 1, tzinfo=UTC),
        forecasts=entries,
    )
    snapshot = decode_weather_table(table)
    assert [entry.raw.timestamp_raw for entry in snapshot.entries] == [entry.timestamp_raw for entry in entries]
    first = snapshot.first
    assert first is not None
    assert first.raw.timestamp_raw == 555560000 + offset


@given(
    raw=st.fixed_dictionaries(
        {
            "states": st.just({"actual": "u1"}),
            "formats": st.just({}),
            "raw": st.dictionaries(
                st.text(max_size=6), st.dictionaries(st.text(max_size=6), st.integers(), max_size=3), max_size=3
            ),
        }
    )
)
def test_any_section_shape_builds_a_usable_view_or_nothing(raw: dict[str, Any]) -> None:
    """No section shape crashes the view — absence and garbage both stay decodable."""
    server = WeatherServer.from_info(WeatherServerInfo(**raw))
    assert server is None or isinstance(server, WeatherServer)
    if server is not None:
        assert sorted(field.id for field in server.fields) == [field.id for field in server.fields]
        assert server.stream_of("u1") == "actual"
        assert server.field(-1) is None
