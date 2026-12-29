"""System surface: Message Center, notifications, sun times, ``/jdev/sys/info``,
``/jdev/cfg/api``.

Behaviour source: ``docs/spec/controls/system.md`` (+ ``docs/spec/controls/README.md``).
Every ``ctl-sy-*`` case of
``docs/spec/vectors/controls-energy-audio-weather-system.json`` is loaded from that
file and asserted here — no vector value is retyped [WP-R §5.4, README §Vectors].

The Message Center block the house carries is read from
``tests/fixtures/structure/synthetic-house.json`` through the public structure model,
so the fixture's own uuid, name and ``changed`` state drive those assertions.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from datetime import time as time_of_day
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.controls.system import (
    KNOWN_SYS_INFO_CHILDREN,
    MAX_SYS_INFO_BYTES,
    MESSAGE_CENTER_GET_ENTRIES_COMMAND,
    SUNRISE_UNIT_SECONDS,
    SUNSET_UNIT_SECONDS,
    TYPES,
    CfgApi,
    MessageCenter,
    MessageCenterSummary,
    MessageEntry,
    Notification,
    NotificationLevel,
    Severity,
    SysInfo,
    SysInfoNode,
    coerce_severity,
    message_center_entry_timestamp,
    message_center_issue_id,
    message_center_summary,
    parse_cfg_api,
    parse_message_entries,
    parse_notification,
    parse_sys_info,
    sun_times,
)
from aioloxone.errors import LoxoneArgumentError, LoxoneProtocolError
from aioloxone.structure.model import JsonValue, MessageCenterEntry, Structure
from fixtures import REPOSITORY_ROOT, load_synthetic_house

VECTOR_FILE = REPOSITORY_ROOT / "docs" / "spec" / "vectors" / "controls-energy-audio-weather-system.json"

#: The route the transport puts in front of a command's action segment (contract):
#: ``jdev/sps/io/{uuidAction}/{action}``.
IO_ROUTE = "jdev/sps/io"


def lane_vectors() -> list[dict[str, Any]]:
    """Return this lane's system cases from the shared vector file."""
    document: dict[str, Any] = json.loads(VECTOR_FILE.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = document["cases"]
    return [case for case in cases if str(case["id"]).startswith("ctl-sy-")]


LANE_VECTORS = lane_vectors()


def vector(case_id: str) -> dict[str, Any]:
    """Return one vector case by id."""
    return next(case for case in LANE_VECTORS if case["id"] == case_id)


def json_values() -> st.SearchStrategy[Any]:
    """Any JSON-shaped value, nested — the shape a corrupt reply body can have."""
    leaves = st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(max_size=6)
    return st.recursive(
        leaves,
        lambda children: st.lists(children, max_size=3) | st.dictionaries(st.text(max_size=4), children, max_size=3),
        max_leaves=8,
    )


def house_message_center() -> dict[str, Any]:
    """Return the ``messageCenter`` section of the structure test house.

    The house is loaded through ``tests/controls/fixtures.py`` — the section stays as the
    house carries it.
    """
    section: dict[str, Any] = load_synthetic_house()["messageCenter"]
    return section


def structure_with_message_center(section: Any) -> Structure:
    """Return a structure whose only meaningful field is the Message Center section."""
    fields: dict[str, Any] = {field.name: {} for field in dataclasses.fields(Structure)}
    if isinstance(section, dict):
        fields["message_center"] = {
            key: MessageCenterEntry(
                uuid=entry["uuid"],
                name=entry["name"],
                uuid_action=entry["uuidAction"],
                states=dict(entry["states"]),
            )
            for key, entry in section.items()
        }
    else:
        fields["message_center"] = section
    return Structure(**fields)


def xml_reply(body: str = '<NTPErrors n="3"/><BrandX v="9"/>', root: str = "") -> str:
    """Return a sys/info reply with the BOM a firmware-17 device prefixes [R §13]."""
    return f'\ufeff<?xml version="1.0"?><System Version="17.0.7.14" IP="192.0.2.1"{root}>{body}</System>'


def clock_time(spelling: str | None) -> time_of_day | None:
    """Return the clock time a vector spells, or nothing where the vector says null."""
    return None if spelling is None else time_of_day.fromisoformat(spelling)


def test_lane_owns_the_system_vectors_of_the_shared_file() -> None:
    """Every ``ctl-sy-*`` case of the shared vector file reaches a test below."""
    assert [case["id"] for case in LANE_VECTORS] == [f"ctl-sy-{index:03d}" for index in range(1, 14)]


def test_sun_times_apply_the_documents_asymmetric_units_vector() -> None:
    """``ctl-sy-001``: sunrise is seconds since local midnight, sunset is minutes."""
    case = vector("ctl-sy-001")
    sunrise, sunset = sun_times(case["given"]["sunrise"], case["given"]["sunset"])
    assert sunrise is not None
    assert sunrise.isoformat() == case["expect"]["sunrise"]
    assert sunset is not None
    assert sunset.isoformat() == case["expect"]["sunset"]


def test_sun_value_zero_is_midnight_vector() -> None:
    """``ctl-sy-002``: 0 is a value — midnight — not absence."""
    case = vector("ctl-sy-002")
    sunrise, sunset = sun_times(case["given"]["sunrise"], case["given"]["sunset"])
    assert sunrise is not None
    assert sunrise.isoformat() == case["expect"]["sunrise"]
    assert sunset is not None
    assert sunset.isoformat() == case["expect"]["sunset"]


def test_sun_values_out_of_range_are_no_information_vector() -> None:
    """``ctl-sy-003``: after conversion, a value at or beyond the next midnight is nothing."""
    case = vector("ctl-sy-003")
    expect = case["expect"]
    sunrise, sunset = sun_times(case["given"]["sunrise"], case["given"]["sunset"])
    assert sunrise == clock_time(expect["sunrise"])  # the vector spells null, so: no time
    assert sunset == clock_time(expect["sunset"])


def test_sun_units_are_the_two_named_constants_of_the_flip() -> None:
    """LC-A.12-7 is one line per unit, and the range edges follow the constants."""
    assert SUNRISE_UNIT_SECONDS == 1.0
    assert SUNSET_UNIT_SECONDS == 60.0
    sunrise, sunset = sun_times(None, None)
    assert sunrise is None
    assert sunset is None
    assert sun_times(-1, 0)[0] is None
    assert sun_times(86400, None)[0] is None  # at the next midnight: no 25th hour
    assert sun_times(86399, None)[0] is not None
    assert sun_times(float("nan"), None)[0] is None  # no finite value: no time of day
    assert sun_times(float("inf"), None)[0] is None


def test_severity_buckets_and_junk_coercion_vector() -> None:
    """``ctl-sy-004``: > 3 critical, > 2 error, > 0 warning, else info; junk is 0."""
    case = vector("ctl-sy-004")
    got = [Severity.from_entry_value(value).name.lower() for value in case["given"]["values"]]
    assert got == case["expect"]["classes"]
    assert coerce_severity(2) == 2
    assert coerce_severity("3") == 3
    assert coerce_severity(1.0) == 1
    assert coerce_severity("nope") == 0
    assert coerce_severity(None) == 0
    assert coerce_severity(value=True) == 0  # a boolean is not a number [README rule 2]
    assert coerce_severity(2.5) == 0


def test_notification_shape_vector() -> None:
    """``ctl-sy-005``: ``ts`` is Unix seconds and ``data.lvl`` 2 is an error."""
    case = vector("ctl-sy-005")
    got = parse_notification(case["given"]["payload"])
    expect = case["expect"]
    assert got is not None
    assert got.uid == expect["uid"]
    assert got.timestamp is not None
    assert got.timestamp.isoformat() == expect["timestamp"]
    assert got.level is NotificationLevel[expect["level"].upper()]
    assert got.type == expect["type"]


def test_plain_text_state_yields_no_notification_vector() -> None:
    """``ctl-sy-006``: plain text on the state is not a parse failure [O]."""
    case = vector("ctl-sy-006")
    assert parse_notification(case["given"]["payload"]) == case["expect"]["notification"]


def test_notification_levels_outside_the_contract_vector() -> None:
    """``ctl-sy-007``: an out-of-contract lvl is *no level*; a missing uid is no object."""
    case = vector("ctl-sy-007")
    notifications = [parse_notification(entry["payload"]) for entry in case["given"]["values"]]
    assert [got.level.value if got and got.level else None for got in notifications] == case["expect"]["levels"]
    assert [got is not None for got in notifications] == case["expect"]["survived"]


def test_notification_keeps_its_type_and_survives_a_bad_stamp() -> None:
    """A numeric ``type`` is kept as-is; a missing one reads 10; a bad ``ts`` costs only ts."""
    typed = parse_notification({"uid": "u3", "type": 42, "ts": "later"})
    assert typed is not None
    assert typed.type == 42
    assert typed.timestamp is None
    assert typed.title == ""
    assert typed.uuid is None
    default = parse_notification({"uid": "u4", "type": "ten", "data": {"lvl": 3, "uuid": "ctrl-9"}})
    assert default is not None
    assert default.type == 10
    assert default.level is NotificationLevel.SYSTEM_ERROR
    assert default.uuid == "ctrl-9"
    unshaped: list[JsonValue] = [None, 5, True, [1, 2], {"uid": ""}, {"uid": 7}, "text"]
    for payload in unshaped:
        assert parse_notification(payload) is None


def test_entries_are_skipped_and_historic_never_counted_vector() -> None:
    """``ctl-sy-008``: one corrupt entry never aborts the sync; historic entries are kept."""
    case = vector("ctl-sy-008")
    entries = parse_message_entries(case["given"]["entries"])
    expect = case["expect"]
    assert len(entries) == expect["parsed"]
    summary = message_center_summary(entries)
    assert summary.total == expect["total_active"]
    assert {bucket.name.lower(): count for bucket, count in summary.counts.items()} == expect["counts"]
    assert summary.max_severity is Severity[expect["max_severity"].upper()]
    assert entries[0].occurred_at is not None
    assert entries[0].occurred_at.isoformat() == expect["occurred_at"]


def test_summary_of_nothing_is_no_counts_and_info() -> None:
    """The empty summary is *no counts, max = info*, not a zero-filled table."""
    empty = message_center_summary([])
    assert isinstance(empty, MessageCenterSummary)
    assert dict(empty.counts) == {}
    assert empty.max_severity is Severity.INFO
    assert empty.total == 0
    historic = message_center_summary([MessageEntry(entry_uuid="h", severity=4, is_historic=True)])
    assert dict(historic.counts) == {}
    assert historic.max_severity is Severity.INFO


def test_entry_fields_carry_their_documented_reading() -> None:
    """The entry text fields, affected list and help link survive a loaded reply."""
    (entry,) = parse_message_entries(
        {
            "entries": [
                {
                    "entryUuid": "e-9",
                    "severity": "2",
                    "title": "Sensor",
                    "description": "no data",
                    "affectedName": "Roof sensor",
                    "affectedUuids": ["u-1", "", "u-2"],
                    "timestamps": [1735689600, "junk", 1735690000],
                    "isHistoric": False,
                    "helpLink": "https://example.invalid/help",
                }
            ]
        }
    )
    assert entry.entry_uuid == "e-9"
    assert entry.severity == 2
    assert entry.severity_class is Severity.WARNING
    assert (entry.title, entry.description, entry.affected_name) == ("Sensor", "no data", "Roof sensor")
    assert entry.affected_uuids == ("u-1", "u-2")
    # the stamp list stops at the first element that is not a number: the head is the
    # entry's moment, so the elements after an unreadable one are not re-numbered into
    # earlier positions [system.md §Message Center]
    assert entry.timestamps == (1735689600,)
    assert entry.is_historic is False
    assert entry.help_link == "https://example.invalid/help"
    assert entry.occurred_at == datetime(2025, 1, 1, tzinfo=UTC)
    assert parse_message_entries({"entries": "junk"}) == ()
    assert parse_message_entries("not json") == ()
    assert parse_message_entries(None) == ()


def test_entry_timestamp_is_the_first_head_or_nothing() -> None:
    """An out-of-range or non-numeric head decodes ``None`` and never raises [S]."""
    assert message_center_entry_timestamp([1735689600, 1]) == datetime(2025, 1, 1, tzinfo=UTC)
    assert message_center_entry_timestamp([]) is None
    assert message_center_entry_timestamp(None) is None
    assert message_center_entry_timestamp("1735689600") is None  # not a list of stamps
    assert message_center_entry_timestamp(["junk"]) is None
    assert message_center_entry_timestamp([10**18]) is None
    assert MessageEntry(entry_uuid="x").occurred_at is None


def test_a_non_numeric_head_leaves_no_moment_and_the_next_stamp_is_never_taken() -> None:
    """The **first** ``timestamps`` element is the moment — nothing else is substituted.

    A head that is not a number, and one that is a number the clock cannot represent,
    both decode ``None``; reaching for the second element would report a moment the
    device never stated [system.md §Message Center, **LC-A.12-9**; vector ``ctl-sy-008``
    keeps the entry itself].
    """
    (junk_head,) = parse_message_entries({"entries": [{"entryUuid": "e-junk", "timestamps": ["junk", 1735689600]}]})
    assert junk_head.timestamps == ()
    assert junk_head.occurred_at is None
    (unreachable_head,) = parse_message_entries(
        {"entries": [{"entryUuid": "e-far", "timestamps": [10**12, 1735689600]}]}
    )
    assert unreachable_head.timestamps == (10**12, 1735689600)  # both are numbers, both stay
    assert unreachable_head.occurred_at is None  # the head is out of range: no moment


def test_issue_id_is_stable_and_namespaced() -> None:
    """[P] The same entry is stable within a namespace (system.md §Message Center)."""
    assert message_center_issue_id("entry-1") == message_center_issue_id("entry-1")
    assert message_center_issue_id("entry-1") != message_center_issue_id("entry-2")
    assert message_center_issue_id("a" * 33) != message_center_issue_id("a" * 32 + "b")
    assert message_center_issue_id("entry-1", namespace="weather") != message_center_issue_id("entry-1")
    with pytest.raises(LoxoneArgumentError) as caught:
        message_center_issue_id("")
    assert caught.value.reason == "argument_out_of_range"
    # An integer past the interpreter's integer-string limit cannot be spelled
    # into an id either: the f-string would leak the interpreter's ValueError,
    # so the helper refuses it first with the layer's own word (L.5i).
    unspellable: Any = 10**4300
    with pytest.raises(LoxoneArgumentError) as caught:
        message_center_issue_id("entry-1", namespace=unspellable)
    assert caught.value.reason == "argument_out_of_range"
    with pytest.raises(LoxoneArgumentError) as caught:
        message_center_issue_id(unspellable, namespace="weather")
    assert caught.value.reason == "argument_out_of_range"
    # A spellable integer namespace still decodes: the digits ride along.
    numeric: Any = 123
    assert message_center_issue_id("entry-1", namespace=numeric) == f"123:{hashlib.sha256(b'entry-1').hexdigest()}"


def test_message_center_block_and_entries_command_vector() -> None:
    """``ctl-sy-013``: the entries fetch is the fixed word ``getEntries/2`` at the block."""
    case = vector("ctl-sy-013")
    block = MessageCenter(uuid="x", uuid_action=case["given"]["uuid_action"])
    command = block.get_entries_command()
    assert f"{IO_ROUTE}/{command.uuid}/{command.action}" == case["expect"]["request"]
    assert MESSAGE_CENTER_GET_ENTRIES_COMMAND == "getEntries/2"


def test_message_center_blocks_come_from_the_house_section() -> None:
    """The house's block is typed with its own uuid, name and ``changed`` state [D 470-478]."""
    section = house_message_center()
    raw = next(iter(section.values()))
    block = MessageCenter.from_section_entry(
        MessageCenterEntry(
            uuid=raw["uuid"],
            name=raw["name"],
            uuid_action=raw["uuidAction"],
            states=dict(raw["states"]),
        )
    )
    assert block.uuid == raw["uuid"]
    assert block.name == raw["name"]
    assert block.uuid_action == raw["uuidAction"]
    assert block.changed_state_uuid == raw["states"]["changed"]
    bare = MessageCenterEntry(uuid="u", name="", uuid_action="", states={})
    assert MessageCenter.from_section_entry(bare).uuid_action == "u"
    assert MessageCenter.from_section_entry(bare).changed_state_uuid is None
    typed = MessageCenter.all_from_structure(structure_with_message_center(section))
    assert [entry.uuid for entry in typed] == [entry["uuid"] for entry in section.values()]
    assert MessageCenter.all_from_structure(structure_with_message_center({})) == ()
    assert MessageCenter.all_from_structure(structure_with_message_center(None)) == ()


def test_sys_info_strips_the_bom_and_splits_known_from_unknown_vector() -> None:
    """``ctl-sy-009``: BOM stripped, ``ntp_errors_n`` exposed, unknown children kept."""
    case = vector("ctl-sy-009")
    info = parse_sys_info(case["given"]["text"])
    expect = case["expect"]
    assert info.version == expect["version"]
    assert info.ntp_errors_n == expect["ntp_errors_n"]
    assert sorted(info.known_children) == expect["known_children"]
    assert sorted(info.unknown_children) == expect["unknown_children"]
    assert dict(info.attributes) == {"Version": "17.0.7.14", "IP": "192.0.2.1"}


def test_sys_info_lifts_the_stable_attributes_and_keeps_everything() -> None:
    """The root attributes of stable meaning are named fields; all stay on raw [R §13]."""
    text = (
        '\ufeff<?xml version="1.0"?><System Version="17.0.7.14" ContentVersion="42" Boot="0x1" '
        'Load="0.25" IP="192.0.2.1" Name="Demo MS" Extra="kept">'
        '<WatchdogWarnings n="2"/><RebootReason>wdt</RebootReason><NTPErrors n="0"/>'
        "</System>"
    )
    info = parse_sys_info(text)
    assert isinstance(info, SysInfo)
    assert info.version == "17.0.7.14"
    assert info.content_version == "42"
    assert info.boot == "0x1"
    assert info.load == "0.25"
    assert info.ip == "192.0.2.1"
    assert info.name == "Demo MS"
    assert info.attributes["Extra"] == "kept"
    assert info.counters("WatchdogWarnings") == {"n": "2"}
    assert info.counters("Absent") == {}
    (reason,) = info.children["RebootReason"]
    assert isinstance(reason, SysInfoNode)
    assert reason.text == "wdt"
    assert reason.counter("n") is None
    assert info.ntp_errors_n == 0  # a counter of 0 is a read fact
    assert "WatchdogWarnings" in KNOWN_SYS_INFO_CHILDREN
    assert "RebootReason" in KNOWN_SYS_INFO_CHILDREN


def test_sys_info_accepts_bytes_and_a_reply_without_a_bom() -> None:
    """The endpoint answers UTF-8 with a BOM; a plain reply parses the same way."""
    from_text = parse_sys_info(xml_reply())
    from_bytes = parse_sys_info(xml_reply().encode("utf-8"))
    assert from_text.version == from_bytes.version == "17.0.7.14"
    assert from_text.unknown_children == from_bytes.unknown_children
    plain = parse_sys_info('<?xml version="1.0"?><System Version="17.0"><SdUsage/></System>')
    assert plain.content_version is None
    assert sorted(plain.children) == ["SdUsage"]


def test_unparsable_xml_is_a_protocol_error_vector() -> None:
    """``ctl-sy-010``: a peer that answers non-XML on this route is not a Miniserver."""
    case = vector("ctl-sy-010")
    with pytest.raises(LoxoneProtocolError) as caught:
        parse_sys_info(case["given"]["text"])
    assert caught.value.reason == case["expect"]["error"]


def test_an_oversized_reply_is_refused_before_the_parser() -> None:
    """The 1 MiB cap is a memory policy, stated in bytes and applied to both shapes."""
    huge = xml_reply(body='<Suspicious n="1"' + " " * MAX_SYS_INFO_BYTES + "/>")
    for payload in (huge, huge.encode("utf-8")):
        with pytest.raises(LoxoneProtocolError) as caught:
            parse_sys_info(payload)
        assert caught.value.reason == "too-large"


def test_the_boundary_itself_is_parsed_and_one_byte_more_is_refused() -> None:
    """The rule refuses anything **above** 1 MiB, so the exact boundary still parses.

    The filler is sized from the limit itself, so the reply is exactly
    :data:`MAX_SYS_INFO_BYTES` bytes in text and in bytes — the two shapes the endpoint
    answers in — and one more byte is the refusal [S system.md §/jdev/sys/info].
    """
    template = '<Suspicious n="1" note=""/>'
    filler = "x" * (MAX_SYS_INFO_BYTES - len(xml_reply(body=template).encode("utf-8")))
    reply = xml_reply(body=f'<Suspicious n="1" note="{filler}"/>')
    encoded = reply.encode("utf-8")
    assert len(encoded) == MAX_SYS_INFO_BYTES == len(reply.encode("utf-8"))
    assert parse_sys_info(encoded).counters("Suspicious")["note"] == filler
    assert parse_sys_info(reply).counters("Suspicious")["n"] == "1"
    for payload in (encoded + b" ", reply + " "):
        with pytest.raises(LoxoneProtocolError) as caught:
            parse_sys_info(payload)
        assert caught.value.reason == "too-large"


def test_cfg_api_reads_both_reply_spellings_vector() -> None:
    """``ctl-sy-011``: plain JSON first, then the token-swapped Python literal."""
    case = vector("ctl-sy-011")
    api = parse_cfg_api(case["given"]["text"])
    expect = case["expect"]
    assert api.snr == expect["snr"]
    assert api.version == expect["version"]
    assert api.has_event_slots is expect["has_event_slots"]
    assert api.is_in_trust is expect["is_in_trust"]
    assert api.local is expect["local"]
    plain = parse_cfg_api(json.dumps({"snr": "abc", "version": "17.0.7", "hasEventSlots": True}))
    assert isinstance(plain, CfgApi)
    assert plain.snr == "abc"
    assert plain.is_in_trust is False  # an absent capability bit reads false
    assert plain.local is False
    assert parse_cfg_api({"snr": None, "local": 1}).local is True


def test_cfg_api_unwraps_the_ll_envelope_at_either_depth() -> None:
    """Both ``{"LL": {"value": …}}`` and a single ``{"value": …}`` layer unwrap [O + S]."""
    payload = {"snr": "abc", "version": "17.0.7"}
    deep = parse_cfg_api(json.dumps({"LL": {"value": payload}}))
    shallow = parse_cfg_api(json.dumps({"value": payload}))
    assert deep.snr == shallow.snr == "abc"


def test_unreadable_cfg_api_is_a_protocol_error_vector() -> None:
    """``ctl-sy-012``: neither reading produced an object, so the reply is refused."""
    case = vector("ctl-sy-012")
    with pytest.raises(LoxoneProtocolError) as caught:
        parse_cfg_api(case["given"]["text"])
    assert caught.value.reason == case["expect"]["error"]


def test_unspellable_cfg_api_integer_is_an_unreadable_reply() -> None:
    """A hand-built integer past the interpreter's limit is an unreadable reply,
    not a bare ``ValueError`` from the render detour [L.5i]."""
    unspellable: Any = 10**4300
    with pytest.raises(LoxoneProtocolError) as caught:
        parse_cfg_api(unspellable)
    assert caught.value.reason == "not_an_object"


def test_system_surface_registers_nothing_in_the_area_registry() -> None:
    """The Message Center is a section and the endpoints are routes, not control types."""
    assert TYPES == ()


# ---------------------------------------------------------------------------
# property tests


@given(
    sunrise=st.one_of(st.none(), st.floats(min_value=-1e6, max_value=1e6, allow_nan=False)),
    sunset=st.one_of(st.none(), st.floats(min_value=-1e6, max_value=1e6, allow_nan=False)),
)
def test_sun_times_only_answer_inside_one_day(sunrise: float | None, sunset: float | None) -> None:
    """A sun value answers a time of day exactly when its converted seconds fit a day."""
    morning, evening = sun_times(sunrise, sunset)
    for raw, unit, result in ((sunrise, SUNRISE_UNIT_SECONDS, morning), (sunset, SUNSET_UNIT_SECONDS, evening)):
        if raw is None or not isinstance(raw, float):
            assert result is None
        else:
            seconds = int(raw * unit)
            if 0 <= seconds < 86400:
                assert result is not None
                assert result.hour * 3600 + result.minute * 60 + result.second == seconds
            else:
                assert result is None


@given(payload=st.one_of(st.none(), st.booleans(), st.integers(), st.text(max_size=40), json_values()))
def test_reply_readers_answer_a_value_or_nothing_never_a_crash(payload: JsonValue) -> None:
    """A corrupt or unexpected reply decodes to no information [README rules 1 and 3]."""
    assert isinstance(parse_message_entries(payload), tuple)
    assert parse_notification(payload) is None or isinstance(parse_notification(payload), Notification)
    assert isinstance(message_center_entry_timestamp(payload), datetime | type(None))


def cfg_api_outcome(payload: str | Mapping[str, object]) -> str:
    """Return the refusal word ``parse_cfg_api`` answers with, or "ok" [README rule 3]."""
    try:
        parse_cfg_api(payload)
    except LoxoneProtocolError as error:
        return error.reason or "error"
    return "ok"


def sys_info_outcome(text: str) -> tuple[str, str, SysInfo | None]:
    """Return how ``parse_sys_info`` answers one reply text: ok with a value or refused."""
    try:
        return "ok", "", parse_sys_info(text)
    except LoxoneProtocolError as error:
        return "error", error.reason or "error", None


@given(payload=st.one_of(st.text(max_size=60), st.dictionaries(st.text(max_size=6), st.integers(), max_size=4)))
def test_only_the_protocol_error_leaves_a_reader_on_bad_payloads(payload: str | Mapping[str, object]) -> None:
    """The endpoint readers raise the protocol error type and nothing else."""
    assert cfg_api_outcome(payload) in {"ok", "not_an_object"}
    assert isinstance(message_center_summary([]), MessageCenterSummary)


@given(
    text=st.text(max_size=80),
    prefix=st.sampled_from(("\ufeff", "", "<!-- lead -->")),
)
def test_sys_info_refuses_only_with_the_protocol_word(text: str, prefix: str) -> None:
    """Arbitrary reply text either parses or raises ``not_xml`` — nothing else."""
    kind, reason, info = sys_info_outcome(prefix + text)
    if kind == "error":
        assert reason in {"not_xml", "too-large"}
    else:
        assert reason == ""
        assert info is not None
        assert set(info.unknown_children) <= set(info.children)
        assert not (set(info.known_children) & set(info.unknown_children))


@given(
    entries=st.lists(
        st.fixed_dictionaries(
            {
                "entry_uuid": st.text(min_size=1, max_size=6),
                "severity": st.integers(min_value=-2, max_value=8),
                "is_historic": st.booleans(),
            }
        ),
        max_size=6,
    )
)
def test_summary_counts_only_open_entries(entries: list[dict[str, Any]]) -> None:
    """The summary's total is exactly the non-historic entries, whatever they carry."""
    parsed = [MessageEntry(**entry) for entry in entries]
    summary = message_center_summary(parsed)
    open_entries = [entry for entry in parsed if not entry.is_historic]
    assert summary.total == len(open_entries)
    if open_entries:
        worst = max(entry.severity_class for entry in open_entries)
        assert summary.max_severity is worst
    else:
        assert summary.max_severity is Severity.INFO


def test_entries_may_arrive_as_reply_text() -> None:
    """A sync reply arrives as text; the reader parses it before it reads the list [O]."""
    text = '{"entries": [{"entryUuid": "e1", "severity": 1, "timestamps": [1735689600]}], "LL": {"value": 200}}'
    (entry,) = parse_message_entries(text)
    assert entry.entry_uuid == "e1"
    assert entry.severity == 1
    assert entry.severity_class is Severity.WARNING  # 1 is above info, below error
    assert parse_message_entries('{"entries": [1, "junk"]}') == ()


def test_entry_text_fields_read_a_number_and_drop_a_container() -> None:
    """A number in a text field spells itself; a container is no text [README rule 3]."""
    (entry,) = parse_message_entries(
        {"entries": [{"entryUuid": "e", "title": 42, "description": [1], "affectedUuids": [7, "", None]}]}
    )
    assert entry.title == "42"
    assert entry.description == ""
    assert entry.description == ""  # a container is no text
    assert entry.affected_uuids == ("7",)


@pytest.mark.parametrize("prefix", ["12345678-0001-0002-ffff", "12345678-0001-0002-ffff-", "1234567800010002ffff"])
def test_issue_id_masks_hardware_before_hashing(prefix: str) -> None:
    """[P] A hardware-only difference cannot be checked against the public id (SI-2)."""
    first = prefix + "a" * 12
    second = prefix + "b" * 12
    issue = message_center_issue_id(first, namespace="test")
    assert issue == message_center_issue_id(second, namespace="test")
    assert issue != message_center_issue_id(first.replace("0001", "0003"), namespace="test")
    namespace, suffix = issue.split(":")
    assert namespace == "test"
    assert suffix == hashlib.sha256(f"{prefix}*".encode()).hexdigest()
    assert len(suffix) == 64
    assert set(suffix) <= set("0123456789abcdef")
    assert first not in issue
    assert "a" * 12 not in issue
    assert "entry-1" not in message_center_issue_id("entry-1")
