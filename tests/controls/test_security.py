"""Security/access controls: alarm direction, NFC dates, credentials (WP-A.10).

Evidence tags per skill ``loxone-protocol``; fork line references are the
PyLoxone fork at ``d266d8e``. The alarm direction is [O] — verified on
hardware 2026-09-13 — everything tagged [I] carries its live-check id.
"""

from __future__ import annotations

import datetime as dt

import pytest

from aioloxone.controls.security import (
    CREDENTIAL_STATES,
    Alarm,
    AlarmAction,
    AlarmArmMode,
    AlarmMode,
    CentralAlarm,
    NfcAccessEvent,
    NfcCodeTouch,
    NfcHistoryType,
    PresenceDetector,
    SmokeAlarm,
    SmokeCause,
    Tracker,
    alarm_ack_command,
    alarm_arm_command,
    alarm_command,
    alarm_delay,
    alarm_disarm_command,
    alarm_mode_from_states,
    nfc_access_events,
    nfc_timestamp,
    requires_code,
    smoke_causes,
    tracker_entries,
    unix_timestamp,
)
from aioloxone.structure import CREDENTIAL_STATE_RULES, parse_structure
from fixtures import a10_structure, control_of, fork_structure

# ---------------------------------------------------------------------------
# Alarm
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "command"),
    [
        (AlarmArmMode.HOME, "delayedon/0"),
        (AlarmArmMode.AWAY, "delayedon/1"),
        ("home", "delayedon/0"),
        ("away", "delayedon/1"),
    ],
)
def test_alarm_arm_command_direction(mode: AlarmArmMode | str, command: str) -> None:
    """[O verified 2026-09-13] the argument is the movement flag, /0 = no movement.

    Fork ``alarm_control_panel.py:27-52`` (RESOLVED): a 707-test suite had
    once encoded the inverse; ``on/0`` set ``disabledMove`` to 1.
    """
    assert alarm_arm_command(mode) == command
    assert Alarm(uuid="a").arm(mode) == command


def test_alarm_arm_command_rejects_other_modes() -> None:
    with pytest.raises(ValueError, match="not an arm mode"):
        alarm_arm_command("night")
    with pytest.raises(ValueError, match="not an alarm action"):
        alarm_command("sleep")
    with pytest.raises(ValueError, match="needs a mode"):
        alarm_command(AlarmAction.ARM)


def test_alarm_no_argument_commands() -> None:
    alarm = Alarm(uuid="a")
    assert alarm_disarm_command() == "off"
    assert alarm_ack_command() == "quit"
    assert alarm.disarm() == "off"
    assert alarm.acknowledge() == "quit"
    assert alarm_command(AlarmAction.DISARM) == "off"
    assert alarm_command(AlarmAction.ACKNOWLEDGE) == "quit"
    assert alarm_command(AlarmAction.ARM, AlarmArmMode.AWAY) == "delayedon/1"


def test_alarm_motion_switch_inverts_dismv() -> None:
    """[D SF 1124-1128] dismv *disables* movement: dismv/0 enables it again."""
    alarm = Alarm(uuid="a")
    assert alarm.motion_command(enabled=True) == "dismv/0"
    assert alarm.motion_command(enabled=False) == "dismv/1"
    assert alarm_command(AlarmAction.MOTION_ON) == "dismv/0"
    assert alarm_command(AlarmAction.MOTION_OFF) == "dismv/1"


@pytest.mark.parametrize(
    ("armed", "disabled_move", "mode"),
    [
        (0, 0, AlarmMode.DISARMED),
        (0, 1, AlarmMode.DISARMED),  # not armed: disabledMove is irrelevant
        (1, 0, AlarmMode.ARMED_AWAY),
        (1, 1, AlarmMode.ARMED_HOME),
        ("true", "true", AlarmMode.ARMED_HOME),
        (None, 1, None),
        (1, None, None),
        ("junk", 1, None),
    ],
)
def test_alarm_mode_from_states_all_four_combinations(
    armed: object, disabled_move: object, mode: AlarmMode | None
) -> None:
    """[O verified 2026-09-13] read path: armed && disabledMove -> ARMED_HOME."""
    assert alarm_mode_from_states(armed, disabled_move) is mode
    assert Alarm(uuid="a").mode_from_states(armed, disabled_move) is mode


def test_alarm_delay_from_unix_seconds() -> None:
    """[D SF ~1063/~1100] armedAt and nextLevelAt are Unix seconds, 0 = unset."""
    assert alarm_delay(1_700_000_000, 1_700_000_600) == dt.timedelta(seconds=600)
    assert alarm_delay("1700000000", "1700000059") == dt.timedelta(seconds=59)
    assert alarm_delay(0, 1_700_000_600) is None  # initial value 0 [D]
    assert alarm_delay(1_700_000_000, None) is None
    assert alarm_delay(1_700_000_600, 1_700_000_000) == dt.timedelta(seconds=-600)
    assert Alarm(uuid="a").delay(1_700_000_000, 1_700_000_600) == dt.timedelta(seconds=600)


def test_requires_code_only_for_secured() -> None:
    """[D isSecured; X fork alarm_control_panel.py:101-107, PC-06] unsecured asks nothing."""
    assert requires_code(is_secured=True) is True
    assert requires_code(is_secured=False) is False
    secured = control_of(a10_structure(), "Alarm")
    assert isinstance(secured, Alarm)
    assert secured.requires_code() is True


def test_alarm_fixture_wiring() -> None:
    alarm = control_of(a10_structure(), "Alarm")
    assert isinstance(alarm, Alarm)
    assert alarm.armed_state_uuid == alarm.states["armed"]
    assert alarm.disabled_move_state_uuid == alarm.states["disabledMove"]


# ---------------------------------------------------------------------------
# SmokeAlarm
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("bits", "causes"),
    [
        (0, frozenset()),
        (1, frozenset({SmokeCause.SMOKE})),
        (2, frozenset({SmokeCause.WATER})),
        (4, frozenset({SmokeCause.TEMPERATURE})),
        (8, frozenset({SmokeCause.ARC_FAULT})),
        (3, frozenset({SmokeCause.SMOKE, SmokeCause.WATER})),
        (15, frozenset(SmokeCause)),
        (16, frozenset()),  # unknown high bits ignored
        ("2", frozenset({SmokeCause.WATER})),
        (None, frozenset()),
        (-1, frozenset()),
    ],
)
def test_smoke_causes(bits: object, causes: frozenset[SmokeCause]) -> None:
    """[D SF ~5262-5267] alarmCause bitmask may combine causes."""
    assert smoke_causes(bits) == causes
    assert SmokeAlarm(uuid="a").causes(bits) == causes


def test_smoke_alarm_class() -> None:
    smoke = control_of(a10_structure(), "SmokeAlarm")
    assert isinstance(smoke, SmokeAlarm)
    assert smoke.has_acoustic_alarm is True
    assert smoke.mute_command() == "mute"
    assert smoke.confirm_command() == "confirm"
    assert smoke.drill_command() == "startDrill"
    assert smoke.service_mode_command(120) == "servicemode/120"
    assert smoke.service_mode_command(-5) == "servicemode/0"


# ---------------------------------------------------------------------------
# PresenceDetector — fiction removed
# ---------------------------------------------------------------------------


def test_presence_detector_has_no_illuminance_or_noise() -> None:
    """[D absent v17; X fork sensor.py:207-212, F#23] the fiction is gone.

    Dropped fork tests: ``tests/test_presence_sensors.py`` (the illuminance
    / noise sub-sensor kwargs, units and setup cases) — their states exist
    only in the fork's synthetic fixture; v17 lists active, activeSince,
    locked, infoText and time only.
    """
    detector = PresenceDetector(uuid="a")
    assert not any("illuminance" in name.lower() or "noise" in name.lower() for name in dir(detector))
    assert detector.overrun_time_command(60) == "time/60"
    assert detector.presence_command(30) == "presence/30"
    assert detector.deactivate_command(0) == "deactivate/0"
    assert detector.active_state_uuid is None
    assert detector.overrun_time_state_uuid is None
    wired = PresenceDetector(uuid="a", states={"time": "s-time"})
    assert wired.overrun_time_state_uuid == "s-time"


def test_presence_detector_fixture_keeps_fiction_states_untyped() -> None:
    """The fork fixture carries the fictional states; the class exposes no helper for them."""
    detector = control_of(fork_structure(), "PresenceDetector")
    assert isinstance(detector, PresenceDetector)
    assert "illuminance" in detector.states  # raw structure data stays raw
    assert not hasattr(detector, "illuminance")


# ---------------------------------------------------------------------------
# NFC Code Touch
# ---------------------------------------------------------------------------

#: One instant used through the NFC tests: 2023-11-14T22:13:20Z.
EPOCH_MS = 1_700_000_000_000
EPOCH_DT = dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=dt.UTC)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (0, dt.datetime(1970, 1, 1, tzinfo=dt.UTC)),
        (EPOCH_MS, EPOCH_DT),
        (str(EPOCH_MS), EPOCH_DT),
        (-1000, dt.datetime(1969, 12, 31, 23, 59, 59, tzinfo=dt.UTC)),
        ("2026-09-10 12:34:56", dt.datetime(2026, 9, 10, 12, 34, 56, tzinfo=dt.UTC)),
        ("2026-09-10T12:34:56+02:00", dt.datetime(2026, 9, 10, 10, 34, 56, tzinfo=dt.UTC)),
        (None, None),
        ("", None),
        ("nonsense", None),
        (True, None),
        (float("inf"), None),
    ],
)
def test_nfc_timestamp_is_unix_milliseconds(raw: object, expected: dt.datetime | None) -> None:
    """[D SF 3855-3861] historyDate/codeDate are Unix ms, not 2009-epoch, not seconds.

    Treating them as *seconds* would put a 2026 event centuries ahead; the
    fork read them as 2009-epoch ms until 1.0 (sensor.py:652-683). The
    raw-format question rides on LC-A.10-4 (F#21).
    """
    assert nfc_timestamp(raw) == expected
    assert NfcCodeTouch(uuid="a").timestamp(raw) == expected


def test_nfc_timestamp_year_is_2023_not_a_millennium_off() -> None:
    as_ms = nfc_timestamp(EPOCH_MS)
    assert as_ms is not None
    assert as_ms.year == 2023


def test_unix_timestamp_units() -> None:
    assert unix_timestamp(EPOCH_MS / 1000) == EPOCH_DT
    assert unix_timestamp(EPOCH_MS, unit="ms") == unix_timestamp(EPOCH_MS / 1000)
    assert unix_timestamp(1_500_000_000_000_000, unit="us") == unix_timestamp(1_500_000_000)
    assert unix_timestamp(1e308) is None  # out of range
    with pytest.raises(ValueError, match="unknown timestamp unit"):
        unix_timestamp(1, unit="weeks")


HISTORY_JSON = (
    '[{"ts": 1700000000, "output": 2, "type": 0, "user": "Ada", "description": "kitchen label"},'
    ' {"ts": 1700000060, "output": -1, "type": 8, "description": "tag label"},'
    ' {"ts": 1700000120, "output": 0, "type": 99}, {}, 42, "junk"]'
)


def test_nfc_access_events_parses_history() -> None:
    """[D SF 3897-3945] ts is Unix *seconds*; non-object entries are skipped."""
    events = nfc_access_events(HISTORY_JSON)
    assert len(events) == 4
    first, denied, unknown, defaulted = events
    assert first == NfcAccessEvent(user="Ada", output=2, type=NfcHistoryType.CODE, ts=EPOCH_DT)
    assert first.allowed is True
    assert denied.allowed is False
    assert denied.user is None
    assert unknown.type is None
    assert unknown.allowed is False
    assert defaulted.output == 0
    assert defaulted.ts is None
    assert nfc_access_events(None) == ()
    assert nfc_access_events("not json") == ()
    assert NfcCodeTouch(uuid="a").access_events(HISTORY_JSON) == events


def test_nfc_access_event_carries_no_credential() -> None:
    """[PS-27] the description can echo the code, so the record drops it."""
    text = repr(nfc_access_events(HISTORY_JSON))
    assert "kitchen label" not in text
    assert "Ada" in text  # the user name is a display value, not a credential


def test_nfc_code_touch_commands_and_trigger() -> None:
    nfc = NfcCodeTouch(uuid="a", states={"historyDate": "h", "codeDate": "c", "lastuser": "u"})
    assert nfc.auth_trigger_state_uuid == "h"  # historyDate wins over codeDate [D]
    assert NfcCodeTouch(uuid="a", states={"codeDate": "c"}).auth_trigger_state_uuid == "c"
    assert nfc.last_user_state_uuid == "u"
    assert nfc.output_command(3) == "output/3"
    with pytest.raises(ValueError, match="1-6"):
        nfc.output_command(7)
    assert nfc.history_command() == "history"
    assert nfc.codes_command() == "codes"
    assert nfc.start_learn_command() == "nfc/startlearn"
    assert nfc.stop_learn_command() == "nfc/stoplearn"


def test_credential_states_match_the_structure_rule() -> None:
    """A.10's CREDENTIAL_STATES and A.8's redaction rule stay one rule set."""
    assert CREDENTIAL_STATES.keys() == CREDENTIAL_STATE_RULES.keys()
    for loxone_type, names in CREDENTIAL_STATES.items():
        required = CREDENTIAL_STATE_RULES[loxone_type]
        assert required <= names, loxone_type  # rule subset of states: all enforced


def test_credential_state_uuids_cover_the_nfc_reader() -> None:
    """[PS-27] A.8's index redacts exactly the credential states of a reader.

    The state uuids are placeholders; the credential-looking values are
    deliberately redaction-style placeholders as well.
    """
    reader_states = {
        "lastcode": "xx1",
        "lasttag": "xx2",
        "events": "xx3",
        "lastuser": "xx4",
    }
    structure = parse_structure(
        {"controls": {"n1": {"type": "NfcCodeTouch", "uuidAction": "n1", "states": reader_states}}}
    )
    credential_uuids = structure.index.credential_state_uuids
    assert credential_uuids == frozenset({reader_states["lastcode"], reader_states["lasttag"], reader_states["events"]})
    assert reader_states["lastuser"] not in credential_uuids


# ---------------------------------------------------------------------------
# Tracker
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("alpha|beta", ("alpha", "beta")),  # [D SF 5818] pipe separated
        ("first\x14second|other", ("first\nsecond", "other")),  # [D SF 5820] \x14 = new line
        ("solo", ("solo",)),
        ("", ()),
        ("  ", ()),
        ("|a||b|", ("a", "b")),
        ('["alpha", "beta"]', ("alpha", "beta")),  # [X fork] JSON form accepted
        ('["x", 3, true]', ("x", "3")),
        ("[broken", None),
        (["a", 1, True], ("a", "1")),  # already-decoded list payload [O websocket framing]
        (None, None),
        (5, None),
        ({"a": 1}, None),
    ],
)
def test_tracker_entries_pipe_and_unit_separator(raw: object, expected: tuple[str, ...] | None) -> None:
    """[D SF 5818-5820] pipe-separated, \\x14 newlines; the fork's JSON shape still parses.

    Which shape firmware 17 really streams is LC-A.10-5 (fork F#17).
    """
    assert tracker_entries(raw) == expected
    assert Tracker(uuid="a").entries(raw) == expected


def test_tracker_class_state_uuid() -> None:
    tracker = control_of(fork_structure(), "Tracker")
    assert isinstance(tracker, Tracker)
    assert tracker.entries_state_uuid == tracker.states["entries"]


# ---------------------------------------------------------------------------
# CentralAlarm (model only)
# ---------------------------------------------------------------------------


def test_central_alarm_members() -> None:
    central = CentralAlarm(uuid="a", details={"controls": [{"uuid": "m1", "id": 2}]})
    assert [(m.uuid, m.id) for m in central.members] == [("m1", 2)]
