"""System surface: Message Center, notifications, sys/info and cfg/api (WP-A.12)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, time
from typing import Any

import pytest

from aioloxone.contract import Command
from aioloxone.controls.system import (
    KNOWN_SYS_INFO_CHILDREN,
    MAX_SYS_INFO_BYTES,
    MESSAGE_CENTER_GET_ENTRIES_COMMAND,
    CfgApi,
    MessageCenter,
    MessageEntry,
    Notification,
    NotificationLevel,
    Severity,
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
from aioloxone.errors import LoxoneProtocolError
from aioloxone.structure import Structure
from fixtures import _a12_structure_fixture  # noqa: F401 - registers the a12_structure session fixture

MC = "88000000-0000-0000-ffff000000000001"
MC_ACTION = "88000000-0000-0000-ffff000000000009"

ENTRY_ONE: dict[str, Any] = {
    "entryUuid": "entry-1",
    "severity": 4,
    "title": "Battery low",
    "desc": "Check the backup battery",
    "affectedName": "Utility",
    "affectedUuids": ["u1", 5, "u2"],
    "timestamps": [1700000000, "x", None],
    "isHistoric": False,
    "helpLink": "https://example.invalid/help",
}


class TestSeverity:
    def test_coerce(self) -> None:
        assert coerce_severity(3) == 3
        assert coerce_severity(3.0) == 3
        assert coerce_severity(" 2 ") == 2
        assert coerce_severity("-1") == -1
        assert coerce_severity(True) == 0  # noqa: FBT003 - bool is not a severity
        assert coerce_severity("high") == 0
        assert coerce_severity(None) == 0

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (4, Severity.CRITICAL),  # [X fork] > 3 is critical
            (100, Severity.CRITICAL),
            (3, Severity.ERROR),  # [X fork] > 2 is error
            (1, Severity.WARNING),  # [X fork] > 0 is warning
            (0, Severity.INFO),  # [X fork] 0 = informational
            (-2, Severity.INFO),
            ("junk", Severity.INFO),
        ],
    )
    def test_buckets(self, raw: object, expected: Severity) -> None:
        assert Severity.from_entry_value(raw) is expected


class TestEntryTimestamp:
    def test_first_element(self) -> None:
        assert message_center_entry_timestamp([1700000000, 1700003600]) == datetime.fromtimestamp(1700000000, UTC)

    @pytest.mark.parametrize("bad", [None, "x", [], [True], [None], ["no"], 1700000000])
    def test_guards(self, bad: object) -> None:
        assert message_center_entry_timestamp(bad) is None

    def test_out_of_range(self) -> None:
        assert message_center_entry_timestamp([10**15]) is None


class TestEntries:
    def test_wrapped_and_bare(self) -> None:
        entries = parse_message_entries({"entries": [ENTRY_ONE]})
        assert len(entries) == 1
        entry = entries[0]
        assert entry.entry_uuid == "entry-1"
        assert entry.severity == 4
        assert entry.severity_class is Severity.CRITICAL
        assert entry.title == "Battery low"
        assert entry.description == "Check the backup battery"
        assert entry.affected_name == "Utility"
        assert entry.affected_uuids == ("u1", "u2")  # non-strings skipped
        assert entry.timestamps == (1700000000,)
        assert entry.occurred_at == datetime.fromtimestamp(1700000000, UTC)
        assert entry.help_link == "https://example.invalid/help"
        assert parse_message_entries(json.dumps([ENTRY_ONE]))[0] == entry

    def test_malformed_items_skipped(self) -> None:
        payload = json.dumps({"entries": [{"no": "uuid"}, ENTRY_ONE, "junk"]})
        assert [e.entry_uuid for e in parse_message_entries(payload)] == ["entry-1"]

    def test_non_string_description_stringified(self) -> None:
        (entry,) = parse_message_entries([{"entryUuid": "e", "desc": 42}])
        assert entry.description == "42"

    def test_unusable_payloads(self) -> None:
        assert parse_message_entries("nope") == ()
        assert parse_message_entries(None) == ()
        assert parse_message_entries({"entries": "no"}) == ()


class TestSummary:
    def test_historic_excluded(self) -> None:
        entries = [
            MessageEntry(entry_uuid="a", severity=4),
            MessageEntry(entry_uuid="b", severity=1, is_historic=True),
            MessageEntry(entry_uuid="c", severity=3),
        ]
        summary = message_center_summary(entries)
        assert summary.counts == {Severity.CRITICAL: 1, Severity.ERROR: 1}
        assert summary.max_severity is Severity.CRITICAL
        assert summary.total == 2

    def test_empty(self) -> None:
        summary = message_center_summary([])
        assert summary.counts == {}
        assert summary.max_severity is Severity.INFO
        assert summary.total == 0


class TestIssueId:
    def test_scoping(self) -> None:
        assert message_center_issue_id("e1") == "message_center_e1"
        assert message_center_issue_id("e1", namespace="cfg-entry") == "message_center_cfg-entry_e1"


class TestMessageCenterControl:
    def test_from_structure(self, a12_structure: Structure) -> None:
        centers = MessageCenter.all_from_structure(a12_structure)
        assert len(centers) == 2
        by_uuid = {center.uuid: center for center in centers}
        system = by_uuid[MC]
        assert system.name == "System status"
        assert system.uuid_action == MC_ACTION
        assert system.changed_state_uuid == "88000000-0000-0000-ffff000000000002"
        room = by_uuid["88000000-0000-0000-ffff000000000005"]
        assert room.uuid_action == room.uuid  # no uuidAction falls back to uuid
        assert room.changed_state_uuid is None

    def test_command(self, a12_structure: Structure) -> None:
        (system,) = [c for c in MessageCenter.all_from_structure(a12_structure) if c.uuid == MC]
        command = system.get_entries_command()
        assert command == Command(uuid=MC_ACTION, action=MESSAGE_CENTER_GET_ENTRIES_COMMAND)
        assert MESSAGE_CENTER_GET_ENTRIES_COMMAND == "getEntries/2"  # [X fork, LC-A.12-9]

    def test_no_section(self, a12_structure: Structure) -> None:
        import dataclasses

        bare = dataclasses.replace(a12_structure, message_center=None)
        assert MessageCenter.all_from_structure(bare) == ()


class TestNotifications:
    def test_full_payload(self) -> None:
        payload = json.dumps(
            {
                "uid": "note-1",
                "ts": 1700000000,
                "type": 10,
                "title": "Heating",
                "message": "Sensor fault",
                "data": {"lvl": 2, "uuid": "control-1"},
            }
        )
        note = parse_notification(payload)
        assert note is not None
        assert note.uid == "note-1"
        assert note.timestamp == datetime.fromtimestamp(1700000000, UTC)
        assert note.level is NotificationLevel.ERROR
        assert note.uuid == "control-1"
        assert note.type == 10

    def test_plain_text_is_not_an_object(self) -> None:
        assert parse_notification("plain text") is None  # [X fork mirrored it as text]

    def test_out_of_contract_level_stays_none(self) -> None:
        note = parse_notification({"uid": "n", "data": {"lvl": 7}})
        assert note is not None
        assert note.level is None
        assert note.timestamp is None

    def test_missing_uid(self) -> None:
        assert parse_notification({"title": "x"}) is None

    def test_overflow_timestamp(self) -> None:
        note = parse_notification({"uid": "n", "ts": 10**15})
        assert note is not None
        assert note.timestamp is None

    def test_defaults(self) -> None:
        note = parse_notification({"uid": "n"})
        assert note == Notification(uid="n")


class TestSysInfo:
    XML = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<RootNode Version="17.0.11.28" ContentVersion="42" Boot="cold" Load="0.5" '
        'IP="192.0.2.10" Name="Synthetic MS">'
        '<WatchdogWarnings count="2"/>'
        '<SocketErrors count="3">detail text</SocketErrors>'
        '<SocketErrors count="4"/>'
        '<BrandNewFutureElement x="1"/>'
        "</RootNode>"
    )

    def test_parse(self) -> None:
        info = parse_sys_info(self.XML)
        assert info.version == "17.0.11.28"
        assert info.content_version == "42"  # a counter, not a schema version [O]
        assert info.boot == "cold"
        assert info.load == "0.5"
        assert info.ip == "192.0.2.10"
        assert info.attributes["Name"] == "Synthetic MS"
        assert info.counters("WatchdogWarnings") == {"count": "2"}
        assert info.counters("SocketErrors") == {"count": "3"}  # first wins
        assert info.children["SocketErrors"][0].text == "detail text"
        assert info.counters("Missing") == {}

    def test_known_vs_unknown_children(self) -> None:
        info = parse_sys_info(self.XML)
        assert "WatchdogWarnings" in info.known_children
        assert "BrandNewFutureElement" in info.unknown_children
        assert "BrandNewFutureElement" not in info.known_children
        assert "SocketErrors" in KNOWN_SYS_INFO_CHILDREN  # [O live capture names]

    def test_node_counter(self) -> None:
        info = parse_sys_info(self.XML)
        node = info.children["SocketErrors"][0]
        assert node.counter("count") == 3
        assert node.counter("absent") is None

    def test_bom_stripped(self) -> None:
        info = parse_sys_info("\ufeff" + self.XML)
        assert info.version == "17.0.11.28"
        assert parse_sys_info(self.XML.encode()).version == "17.0.11.28"

    def test_too_large(self) -> None:
        huge = "<RootNode>" + "x" * (MAX_SYS_INFO_BYTES + 1) + "</RootNode>"
        with pytest.raises(LoxoneProtocolError, match="above"):
            parse_sys_info(huge)

    def test_not_xml(self) -> None:
        with pytest.raises(LoxoneProtocolError, match="not readable XML"):
            parse_sys_info("<broken")


class TestCfgApi:
    REPR_VALUE = (
        "{'snr': 'TESTSERIAL', 'version': '17.0.11.28', 'hasEventSlots': true, 'isInTrust': false, 'local': true}"
    )

    def test_repr_with_js_tokens(self) -> None:
        # [O live capture] single-quoted dict repr with JS true/false tokens.
        cfg = parse_cfg_api(self.REPR_VALUE)
        assert cfg == CfgApi(
            snr="TESTSERIAL", version="17.0.11.28", has_event_slots=True, is_in_trust=False, local=True
        )

    def test_ll_envelope(self) -> None:
        envelope = json.dumps({"LL": {"Code": "200", "value": self.REPR_VALUE}})
        assert parse_cfg_api(envelope).version == "17.0.11.28"

    def test_inner_ll_object(self) -> None:
        assert parse_cfg_api({"LL": {"snr": "X"}}).snr == "X"

    def test_plain_json_and_mapping(self) -> None:
        assert parse_cfg_api('{"version": "17.1"}').version == "17.1"
        assert parse_cfg_api({"local": True}).local is True

    def test_errors(self) -> None:
        with pytest.raises(LoxoneProtocolError, match="not a readable object"):
            parse_cfg_api("<<not json>>")
        with pytest.raises(LoxoneProtocolError, match="not a readable object"):
            parse_cfg_api({"LL": "<<gibberish>>"})
        with pytest.raises(LoxoneProtocolError, match="neither an object"):
            parse_cfg_api("[1, 2]")  # top-level text parses to a list, not a mapping
        with pytest.raises(LoxoneProtocolError, match="not an object"):
            parse_cfg_api({"LL": '"[1, 2]"'})  # decodes to a JSON string of a list
        with pytest.raises(LoxoneProtocolError, match="neither an object"):
            parse_cfg_api(42)  # type: ignore[arg-type]


class TestSunTimes:
    def test_documented_inconsistent_units(self) -> None:
        # [D] sunrise in seconds, sunset in minutes since midnight — the
        # inconsistency is in the document itself (LC-A.12-7).
        sunrise, sunset = sun_times(28800.0, 1200.0)
        assert sunrise == time(8, 0)
        assert sunset == time(20, 0)  # 1200 minutes [D]

    def test_guards(self) -> None:
        assert sun_times(None, None) == (None, None)
        assert sun_times(-1.0, 60.0)[0] is None
        assert sun_times(90000.0, 60.0)[0] is None  # no 25th hour [I]
        assert sun_times(60.0, 1500.0)[1] is None

    def test_seconds_rounding(self) -> None:
        sunrise, _ = sun_times(28830.9, None)
        assert sunrise == time(8, 0, 30)
