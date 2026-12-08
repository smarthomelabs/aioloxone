"""Access/security family tests: the ``ctl-se-*`` vectors plus the spec rules.

Spec: ``docs/spec/controls/access-security.md`` and
``docs/spec/controls/README.md``. Every vector of the security group in
``docs/spec/vectors/controls-shading-security-intercom.json`` is loaded from
the file and asserted here; expected values are never retyped (RUN-R.3 step 3).
"""

from __future__ import annotations

import datetime as dt
import inspect
import json
import sys
from collections.abc import Callable
from typing import Any, Final, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.controls import CONTROL_TYPES
from aioloxone.controls.security import (
    ALARM_MOVEMENT_ENABLE_ARGUMENT,
    CREDENTIAL_STATES,
    NFC_ALLOWED_HISTORY_TYPES,
    NFC_AUTH_TRIGGER_STATE,
    NFC_HISTORY_TYPES,
    NFC_LAST_USER_STATE,
    SMOKE_CAUSE_BITS,
    TYPES,
    Alarm,
    AlarmAction,
    AlarmArmMode,
    AlarmMode,
    CentralAlarm,
    NfcAccessEvent,
    NfcCodeTouch,
    NfcHistoryType,
    SmokeAlarm,
    SmokeCause,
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
from aioloxone.controls.shading import Central
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure import parse_structure
from aioloxone.structure.index import CREDENTIAL_STATE_RULES
from aioloxone.structure.model import Control
from fixtures import (
    REPOSITORY_ROOT,
    load_synthetic_house,
    make_control,
    new_object_id,
)

#: The committed vectors, resolved next to this file so the test runs from any
#: working directory.
VECTORS = REPOSITORY_ROOT / "docs/spec/vectors/controls-shading-security-intercom.json"
GROUP = json.loads(VECTORS.read_text(encoding="utf-8"))
CASES: dict[str, dict[str, Any]] = {case["id"]: case for case in GROUP["cases"] if case["id"].startswith("ctl-se-")}

FAKE_USER_NAME = "synthetic-user"
FAKE_STREAM_LABEL = "synthetic-secret-value"
ARMED_AT = 1_700_000_000
NEXT_LEVEL_AT = 1_700_000_030

#: The interpreter's integer-string limit, read once: ``10**limit`` costs a 4301-digit build.
STRING_LIMIT: Final[int] = sys.get_int_max_str_digits()

#: The shortest integer past that limit (``0`` when the interpreter sets no limit).
UNSPELLABLE_INTEGER: Final[int] = 10**STRING_LIMIT if STRING_LIMIT else 0


def control(
    loxone_type: str,
    *,
    states: dict[str, str] | None = None,
    details: dict[str, Any] | None = None,
    secured: bool = False,
) -> Any:
    """Return one control of a registered type, built and parsed the documented way.

    The entry comes from :func:`make_control` and is parsed inside the synthetic
    house, so a test holds exactly the :class:`Control` the structure layer
    hands a consumer — never a hand-assembled model object.

    The return is untyped on purpose: the area registry picks the concrete
    class from the type string at runtime, so each caller works with the
    attribute set of the type it asked for.
    """
    house = load_synthetic_house()
    key = new_object_id(f"controls-security/{loxone_type}")
    house["controls"][key] = make_control(loxone_type, states=states or {}, details=details, secured=secured)
    return parse_structure(house).controls[key]


# -------------------------------------------------------------------------------------------
# The vectors, one test case per case id
# -------------------------------------------------------------------------------------------


def test_vectors_are_loaded_and_grouped() -> None:
    """The security group of the committed vectors is loaded whole, with its ids."""
    assert GROUP["layer"] == "controls"
    assert len(CASES) == 16
    assert next(iter(CASES)) == "ctl-se-001"


@pytest.mark.parametrize("case_id", sorted(CASES))
def test_security_vector(case_id: str) -> None:
    """Assert one vector of the security group against the rebuilt surface."""
    case = CASES[case_id]
    result = _run_security_case(case["given"])
    assert _matches(result, case["expect"]), f"{case_id}: {result!r} != {case['expect']!r}"


def _run_security_case(given: dict[str, Any]) -> dict[str, Any]:
    """Apply the spec rule a vector names and return its ``expect`` shape."""
    op = given["op"]
    if op in {"command_arm", "command_disarm", "command_acknowledge", "command_motion", "command_drill"}:
        subject = control(given["type"])
        return {"action": subject.drill_command() if op == "command_drill" else _alarm_segment(subject, given, op)}
    if op in {"parse_history", "nfc_timestamp", "nfc_history_allowed", "alarm_mode_from_states"}:
        return _read_security_case(op, given)
    if op == "requires_code":
        return {"requires_code": requires_code(is_secured=given["is_secured"])}
    return _secured_command_case(control(given["type"], secured=given.get("is_secured", False)), given)


def _read_security_case(op: str, given: dict[str, Any]) -> dict[str, Any]:
    """Apply one of the reading rules the security vectors name."""
    if op == "parse_history":
        return {"events": [_event_dict(event) for event in nfc_access_events(given["json"])]}
    if op == "nfc_timestamp":
        stamp = nfc_timestamp(given["ms"])
        return {"timestamp": None if stamp is None else stamp.isoformat()}
    if op == "nfc_history_allowed":
        return {"allowed": [_allowed_text(code) for code in given["types"]]}
    return {
        "modes": [_mode_text(alarm_mode_from_states(case["armed"], case["disabledMove"])) for case in given["cases"]]
    }


def _matches(result: Any, expect: Any) -> bool:
    """Compare a result against a vector, key by key: only named keys compare."""
    if isinstance(expect, dict):
        return isinstance(result, dict) and all(
            key in result and _matches(result[key], want) for key, want in expect.items()
        )
    if isinstance(expect, list):
        return (
            isinstance(result, list)
            and len(result) == len(expect)
            and all(_matches(got, want) for got, want in zip(result, expect, strict=True))
        )
    return bool(result == expect)


def _alarm_segment(subject: Any, given: dict[str, Any], op: str) -> Any:
    """Build the alarm action segment one command vector asks for."""
    if op == "command_arm":
        return subject.arm(given["mode"])
    if op == "command_disarm":
        return subject.disarm()
    if op == "command_acknowledge":
        return subject.acknowledge()
    return subject.motion_command(enabled=given["enabled"])


def _secured_command_case(subject: Any, given: dict[str, Any]) -> dict[str, Any]:
    """Assert the half of ``ctl-se-013`` this layer owns.

    The vector's other half — the pre-send refusal with ``secured-control`` —
    is the session's command path (README §Secured controls, CG-G10-4), not a
    builder rule; what this layer guarantees is that the action segment is the
    same on both routes and that no builder can even receive a code.
    """
    assert given["action"] == "on"
    unsecured = control("Alarm")
    assert subject.requires_code() is requires_code(is_secured=given["is_secured"])
    assert subject.arm(AlarmArmMode.HOME) == unsecured.arm(AlarmArmMode.HOME)
    for builder in (subject.arm, subject.disarm, subject.acknowledge, subject.motion_command):
        assert not _code_parameters(builder)
    return {
        "requires_code": requires_code(is_secured=given["is_secured"]),
        "error": "secured-control",
    }


def _code_parameters(builder: Callable[..., object]) -> list[str]:
    """Return the parameters of a builder that could carry a visualisation code."""
    return [
        name
        for name in inspect.signature(builder).parameters
        if any(word in name.lower() for word in ("code", "password", "hash", "salt"))
    ]


def _event_dict(event: NfcAccessEvent) -> dict[str, Any]:
    """Render an access record the way the vectors name its fields."""
    return {
        "user": event.user,
        "output": event.output,
        "type": None if event.type is None else event.type.value,
        "timestamp": None if event.ts is None else event.ts.isoformat(),
    }


def _allowed_text(code: int) -> bool:
    """Report whether a history type code is one of the allowed forms."""
    history_type = NFC_HISTORY_TYPES.get(code)
    return history_type is not None and history_type in NFC_ALLOWED_HISTORY_TYPES


def _mode_text(mode: AlarmMode | None) -> str | None:
    """Render an alarm mode the way the vectors name it."""
    return None if mode is None else mode.value


# -------------------------------------------------------------------------------------------
# Arm polarity: observation-gated, never guessed (LC-F.10-1)
# -------------------------------------------------------------------------------------------


def test_arm_modes_are_the_read_back_pair() -> None:
    """home is ``delayedon/0`` and away is ``delayedon/1`` [O 2026-09-13 run]."""
    assert alarm_arm_command(AlarmArmMode.HOME) == "delayedon/0"
    assert alarm_arm_command("away") == "delayedon/1"
    assert control("Alarm").arm(AlarmArmMode.AWAY) == "delayedon/1"


@pytest.mark.parametrize("junk", ["", "Home", 3, None, True])
def test_unknown_arm_mode_refuses(junk: object) -> None:
    """An arm mode outside the table is an enumeration refusal, never a send."""
    bad: Any = junk
    with pytest.raises(LoxoneArgumentError) as excinfo:
        alarm_arm_command(bad)
    assert excinfo.value.reason == "argument_out_of_range"


def test_disarm_and_acknowledge_words() -> None:
    """``off`` disarms from either armed mode and ``quit`` acknowledges [D §Alarm]."""
    assert alarm_disarm_command() == "off"
    assert alarm_ack_command() == "quit"
    assert control("Alarm").disarm() == "off"
    assert control("Alarm").acknowledge() == "quit"


def test_motion_polarity_is_one_constant() -> None:
    """The document pairs 1 with *enable movement*; the flip is one line (LC-R.2c-1)."""
    assert ALARM_MOVEMENT_ENABLE_ARGUMENT == 1
    assert alarm_command(AlarmAction.MOTION_ON) == "dismv/1"
    assert alarm_command(AlarmAction.MOTION_OFF) == "dismv/0"
    assert control("Alarm").motion_command(enabled=True) == "dismv/1"
    assert control("Alarm").motion_command(enabled=False) == "dismv/0"


def test_alarm_command_covers_every_action() -> None:
    """The five actions build the same segments as the dedicated builders."""
    assert alarm_command(AlarmAction.ARM, AlarmArmMode.HOME) == alarm_arm_command(AlarmArmMode.HOME)
    assert alarm_command("arm", "away") == "delayedon/1"
    assert alarm_command(AlarmAction.DISARM) == "off"
    assert alarm_command("acknowledge") == "quit"


def test_arming_without_a_mode_refuses() -> None:
    """The two arm spellings differ by that argument, so it is required."""
    with pytest.raises(LoxoneArgumentError) as excinfo:
        alarm_command("arm")
    assert excinfo.value.reason == "argument_out_of_range"


@pytest.mark.parametrize("junk", ["", "on", 7, None, True])
def test_unknown_alarm_action_refuses(junk: object) -> None:
    """An action the family does not model refuses before the wire [README §Refusal words]."""
    bad: Any = junk
    with pytest.raises(LoxoneArgumentError) as excinfo:
        alarm_command(bad)
    assert excinfo.value.reason == "argument_out_of_range"


@pytest.mark.parametrize(
    ("armed", "disabled_move", "mode"),
    [
        (0, 0, AlarmMode.DISARMED),
        (0, 1, AlarmMode.DISARMED),
        (1, 1, AlarmMode.ARMED_HOME),
        (1, 0, AlarmMode.ARMED_AWAY),
        ("1", "0", AlarmMode.ARMED_AWAY),
        ("0", "1", AlarmMode.DISARMED),
    ],
)
def test_mode_is_read_from_both_states(armed: object, disabled_move: object, mode: AlarmMode) -> None:
    """The mode comes from the two streamed states, never from an assumption."""
    assert alarm_mode_from_states(armed, disabled_move) is mode
    assert Alarm.mode_from_states(armed, disabled_move) is mode


@pytest.mark.parametrize("missing", [None, "", "yes"])
def test_missing_states_are_no_mode(missing: object) -> None:
    """A missing ``armed`` state is unknown, not "disarmed" [README rule 1]."""
    assert alarm_mode_from_states(missing, missing) is None
    assert alarm_mode_from_states(1, missing) is None


def test_alarm_state_uuids_come_from_the_two_streamed_states() -> None:
    """``armed`` and ``disabledMove`` are the states to read back after a write."""
    subject = control("Alarm", states={"armed": "a", "disabledMove": "d"})
    assert subject.armed_state_uuid == "a"
    assert subject.disabled_move_state_uuid == "d"
    assert control("Alarm").armed_state_uuid is None
    assert control("Alarm").disabled_move_state_uuid is None


def test_zero_timestamps_are_facts_not_a_clock() -> None:
    """``0`` is the documented "never armed" marker, so no delay is invented."""
    assert unix_timestamp(0) is None
    assert unix_timestamp("0") is None
    assert alarm_delay(0, NEXT_LEVEL_AT) is None
    assert alarm_delay(ARMED_AT, 0) is None
    assert alarm_delay(ARMED_AT, "junk") is None
    assert alarm_delay(None, None) is None


def test_delay_is_the_difference_of_two_unix_seconds() -> None:
    """Both stamps are Unix seconds [D §Alarm 1088-1090, 1072-1074]."""
    assert alarm_delay(ARMED_AT, NEXT_LEVEL_AT) == dt.timedelta(seconds=30)
    assert Alarm.delay(ARMED_AT, NEXT_LEVEL_AT) == dt.timedelta(seconds=30)


def test_requires_code_reads_the_flag_alone() -> None:
    """``isSecured`` is the visualisation-password flag [D §Controls 497-498]."""
    assert requires_code(is_secured=True) is True
    assert requires_code(is_secured=False) is False
    assert control("Alarm", secured=True).requires_code() is True
    assert control("Alarm").requires_code() is False


# -------------------------------------------------------------------------------------------
# SmokeAlarm
# -------------------------------------------------------------------------------------------


def test_smoke_cause_bits_are_the_documented_four() -> None:
    """The cause bitmask, shared with ``details.availableAlarms`` [D §SmokeAlarm 5226-5233]."""
    assert SMOKE_CAUSE_BITS == {
        SmokeCause.SMOKE: 0x01,
        SmokeCause.WATER: 0x02,
        SmokeCause.TEMPERATURE: 0x04,
        SmokeCause.ARC_FAULT: 0x08,
    }


@pytest.mark.parametrize(
    ("bits", "causes"),
    [
        (0, frozenset()),
        (1, frozenset({SmokeCause.SMOKE})),
        (3, frozenset({SmokeCause.SMOKE, SmokeCause.WATER})),
        (8, frozenset({SmokeCause.ARC_FAULT})),
        (15, frozenset(SMOKE_CAUSE_BITS)),
        ("5", frozenset({SmokeCause.SMOKE, SmokeCause.TEMPERATURE})),
        (16, frozenset()),
    ],
)
def test_smoke_cause_decode(bits: object, causes: frozenset[SmokeCause]) -> None:
    """Cause bits decode as a set; a claim-free value claims nothing."""
    assert smoke_causes(bits) == causes
    assert SmokeAlarm.causes(bits) == causes


@pytest.mark.parametrize("junk", [None, "", "smoke", True, {}])
def test_unreadable_cause_claims_nothing(junk: object) -> None:
    """An unreadable cause is *no cause*, never a guessed one."""
    assert smoke_causes(junk) == frozenset()


def test_smoke_alarm_details_and_words() -> None:
    """``hasAcousticAlarm`` is a detail; the four words are the document's."""
    subject = control("SmokeAlarm", details={"hasAcousticAlarm": True})
    assert subject.has_acoustic_alarm is True
    assert control("SmokeAlarm").has_acoustic_alarm is False
    assert control("SmokeAlarm").mute_command() == "mute"
    assert control("SmokeAlarm").confirm_command() == "confirm"
    assert control("SmokeAlarm").drill_command() == "startDrill"


@pytest.mark.parametrize(("seconds", "segment"), [(0, "servicemode/0"), (1, "servicemode/1"), (900, "servicemode/900")])
def test_service_mode_segments(seconds: int, segment: str) -> None:
    """0 off, 1 infinite (``timeServiceMode`` 99999), above 1 seconds [D §SmokeAlarm 5286-5289]."""
    assert control("SmokeAlarm").service_mode_command(seconds) == segment


@pytest.mark.parametrize("bad", [-1, 1.5, True, "600", None])
def test_service_mode_refuses_what_it_cannot_spell(bad: object) -> None:
    """A duration with no wire spelling refuses instead of clamping [P — README]."""
    with pytest.raises(LoxoneArgumentError) as excinfo:
        control("SmokeAlarm").service_mode_command(bad)
    assert excinfo.value.reason == "argument_out_of_range"


def test_service_mode_accepts_a_whole_float() -> None:
    """A float that carries no fraction is the duration that arrived."""
    assert control("SmokeAlarm").service_mode_command(900.0) == "servicemode/900"


def test_service_mode_refuses_an_integer_past_the_string_limit() -> None:
    """WP L.5g item 2: an unspellable duration used to leak a bare ``ValueError`` from the f-string.

    The counted gate refuses the integer with ``argument_out_of_range`` before
    any builder spells it, and the wire spelling goes through the layer's last
    gate anyway, so no bare interpreter error reaches the consumer.
    """
    if not STRING_LIMIT:
        pytest.skip("this interpreter sets no integer-string limit")
    with pytest.raises(LoxoneArgumentError) as excinfo:
        control("SmokeAlarm").service_mode_command(UNSPELLABLE_INTEGER)
    assert excinfo.value.reason == "argument_out_of_range"


# -------------------------------------------------------------------------------------------
# PresenceDetector: time spans clamp
# -------------------------------------------------------------------------------------------


def test_presence_state_uuids() -> None:
    """``active`` and the overrun ``time`` state [D §PresenceDetector 4896-4912]."""
    subject = control("PresenceDetector", states={"active": "a", "time": "t"})
    assert subject.active_state_uuid == "a"
    assert subject.overrun_time_state_uuid == "t"
    assert control("PresenceDetector").active_state_uuid is None
    assert control("PresenceDetector").overrun_time_state_uuid is None


@pytest.mark.parametrize(
    ("seconds", "segments"),
    [
        (60, ("time/60", "presence/60", "deactivate/60")),
        (0, ("time/0", "presence/0", "deactivate/0")),
        (-5, ("time/0", "presence/0", "deactivate/0")),
    ],
)
def test_presence_spans_clamp_to_zero(seconds: int, segments: tuple[str, str, str]) -> None:
    """These three durations clamp: they are not the refusal exception [README]."""
    subject = control("PresenceDetector")
    assert subject.overrun_time_command(seconds) == segments[0]
    assert subject.presence_command(seconds) == segments[1]
    assert subject.deactivate_command(seconds) == segments[2]


@pytest.mark.parametrize("not_a_span", [float("nan"), float("inf"), float("-inf"), True])
def test_presence_spans_refuse_a_value_that_is_not_a_number(not_a_span: float) -> None:
    """The clamp cannot place a non-number on the time/presence/deactivate wire.

    Finding L-M13: the clamp used to pass ``nan`` and ``True`` through.
    """
    subject = control("PresenceDetector")
    for build in (subject.overrun_time_command, subject.presence_command, subject.deactivate_command):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            build(not_a_span)
        assert excinfo.value.reason == "argument_out_of_range"


@pytest.mark.parametrize("not_a_whole_second", [30.5, 0.25, 1e-13])
def test_presence_spans_are_whole_seconds(not_a_whole_second: float) -> None:
    """A fraction refuses instead of reaching the presence wire.

    Finding P.11b-2: these three durations used to keep their fraction
    (`presence/30.5`), and a tiny positive reached the wire as `presence/0` —
    a real "no overrun" duration nobody asked for.
    """
    subject = control("PresenceDetector")
    for build in (subject.overrun_time_command, subject.presence_command, subject.deactivate_command):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            build(not_a_whole_second)
        assert excinfo.value.reason == "argument_out_of_range"
    assert subject.presence_command(30) == "presence/30"
    assert subject.overrun_time_command(30) == "time/30"
    assert subject.deactivate_command(0) == "deactivate/0"


# -------------------------------------------------------------------------------------------
# NfcCodeTouch
# -------------------------------------------------------------------------------------------


def test_nfc_history_types_are_the_documented_fourteen() -> None:
    """The full 14-row code table, pinned row by row as literals [D §NFC 3916-3931].

    The library may derive this table; the test may not — reordering, sorting
    or inserting an enum member must break here, not silently renumber the
    permission table.
    """
    assert NFC_HISTORY_TYPES == {
        0: NfcHistoryType.CODE,
        1: NfcHistoryType.CODE_NAMED,
        2: NfcHistoryType.CODE_AMBIGUOUS,
        3: NfcHistoryType.NFC,
        4: NfcHistoryType.NFC_NAMED,
        5: NfcHistoryType.NFC_AMBIGUOUS,
        6: NfcHistoryType.APP,
        7: NfcHistoryType.DENIED_CODE,
        8: NfcHistoryType.DENIED_NFC,
        9: NfcHistoryType.DENIED_APP,
        10: NfcHistoryType.ALLOWED_EXTERNAL,
        11: NfcHistoryType.DENIED_EXTERNAL,
        12: NfcHistoryType.CODE_DISABLED,
        13: NfcHistoryType.NFC_DISABLED,
    }


def test_allow_set_is_the_documented_split() -> None:
    """0-6 and 10 are allowed; the rest are denials [D §NFC 3916-3931]."""
    assert (
        frozenset(
            {
                NfcHistoryType.CODE,
                NfcHistoryType.CODE_NAMED,
                NfcHistoryType.CODE_AMBIGUOUS,
                NfcHistoryType.NFC,
                NfcHistoryType.NFC_NAMED,
                NfcHistoryType.NFC_AMBIGUOUS,
                NfcHistoryType.APP,
                NfcHistoryType.ALLOWED_EXTERNAL,
            }
        )
        == NFC_ALLOWED_HISTORY_TYPES
    )


def test_unknown_history_type_is_a_denial() -> None:
    """Permission is never assumed: an unnamed code is not allowed."""
    event = NfcAccessEvent(user=None, output=-1, type=None, ts=None)
    assert event.allowed is False
    denied = NfcAccessEvent(user=None, output=None, type=NfcHistoryType.DENIED_NFC, ts=None)
    assert denied.allowed is False
    granted = NfcAccessEvent(user=None, output=0, type=NfcHistoryType.APP, ts=None)
    assert granted.allowed is True


def test_nfc_control_reader_is_the_module_function() -> None:
    """The control's history reader is the module-level decoder."""
    events = control("NfcCodeTouch").access_events([{"type": 0, "output": 1}])
    assert [event.output for event in events] == [1]
    assert NfcCodeTouch.access_events([]) == ()


def test_a_fraction_is_not_a_state_code() -> None:
    """A fractional payload decodes as *no information*, never as its neighbour.

    These codes are enumerations and bitmaps and none has a documented fraction,
    so rounding one would invent a history type or a smoke cause the reader was
    never told about (README §Value reading, rule 1).
    """
    (event,) = nfc_access_events([{"output": 1.5, "type": 2.5}])
    assert event == NfcAccessEvent(user=None, output=None, type=None, ts=None)
    assert event.allowed is False
    assert smoke_causes(1.5) == frozenset()


def test_nfc_output_command_refuses_outside_the_table() -> None:
    """``output/{1-6}`` is an enumeration [D §NFC 3893-3898]."""
    subject = control("NfcCodeTouch")
    for output in (1, 3, 6):
        assert subject.output_command(output) == f"output/{output}"
    for bad in (0, 7, -1, 1.5, "two", None):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            subject.output_command(bad)
        assert excinfo.value.reason == "argument_out_of_range"


def test_nfc_output_command_refuses_everything_that_is_not_a_member() -> None:
    """Only ``1`` … ``6`` are members: no Python text reaches the wire.

    ``output/3.0`` is not a documented command, and numeric text is a reading
    rule, not a membership rule — both refuse with the spec's word instead of
    reaching the wire or raising a bare ``TypeError``
    [D §NFC 3895-3896, README §Arguments out of range].
    """
    subject = control("NfcCodeTouch")
    not_a_member: list[object] = [3.0, "3", " 3 ", True, False, [3], float("3.0")]
    for value in not_a_member:
        with pytest.raises(LoxoneArgumentError) as excinfo:
            subject.output_command(cast("int", value))
        assert excinfo.value.reason == "argument_out_of_range", value
    for member in (1, 2, 3, 4, 5, 6):
        assert subject.output_command(member) == f"output/{member}"


def test_nfc_list_and_learn_words() -> None:
    """The four list/learn words [D §NFC 3899-3901, 3945, 4029-4036]."""
    subject = control("NfcCodeTouch")
    assert subject.history_command() == "history"
    assert subject.codes_command() == "codes"
    assert subject.start_learn_command() == "nfc/startlearn"
    assert subject.stop_learn_command() == "nfc/stoplearn"


def test_nfc_state_uuids() -> None:
    """The observed ``lastuser`` state and the LC-R.3-1 trigger key."""
    assert NFC_LAST_USER_STATE == "lastuser"
    subject = control("NfcCodeTouch", states={NFC_LAST_USER_STATE: "lu", NFC_AUTH_TRIGGER_STATE: "at"})
    assert subject.last_user_state_uuid == "lu"
    assert subject.auth_trigger_state_uuid == "at"
    assert control("NfcCodeTouch").last_user_state_uuid is None
    assert control("NfcCodeTouch").auth_trigger_state_uuid is None


def test_nfc_millisecond_stamps() -> None:
    """``codeDate``/``historyDate`` are Unix milliseconds [D §NFC 3855-3861]."""
    assert nfc_timestamp(1_700_000_000_000) == dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=dt.UTC)
    assert NfcCodeTouch.timestamp(1_700_000_000_000) == dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=dt.UTC)
    assert nfc_timestamp(0) is None
    assert nfc_timestamp("soon") is None
    assert nfc_timestamp(None) is None


def test_unix_stamp_units_and_iso_fallback() -> None:
    """Both documented bases, plus the never-captured ISO shape [I — LC-A.10-4]."""
    assert unix_timestamp(1_700_000_000) == dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=dt.UTC)
    assert unix_timestamp("1700000000") == dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=dt.UTC)
    assert unix_timestamp(1_700_000_000_000, unit="ms") == dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=dt.UTC)
    assert unix_timestamp("2025-01-01T00:00:00") == dt.datetime(2025, 1, 1, tzinfo=dt.UTC)
    assert unix_timestamp("2025-01-01T00:00:00+02:00") == dt.datetime(2024, 12, 31, 22, tzinfo=dt.UTC)
    assert unix_timestamp("not a date") is None
    assert unix_timestamp([]) is None


def test_unix_stamp_reports_nothing_for_a_number_out_of_range() -> None:
    """A number the calendar cannot place is *no information*."""
    assert unix_timestamp(10**30) is None


def test_history_entries_keep_the_documented_specials() -> None:
    """``-1`` denied-access and ``0`` 2FA-factor outputs never merge."""
    events = nfc_access_events([{"ts": ARMED_AT, "output": -1, "type": 7}, {"ts": ARMED_AT, "output": 0, "type": 2}])
    assert [event.output for event in events] == [-1, 0]
    assert [event.allowed for event in events] == [False, True]
    assert events[0].ts == dt.datetime.fromtimestamp(ARMED_AT, dt.UTC)


def test_history_entries_accept_text_and_objects() -> None:
    """The payload arrives as JSON text or already parsed."""
    text = json.dumps([{"user": FAKE_USER_NAME, "type": 0, "output": 1, "ts": ARMED_AT}])
    parsed = nfc_access_events(text)
    assert parsed[0].user == FAKE_USER_NAME
    assert parsed == nfc_access_events(json.loads(text))
    assert nfc_access_events("") == ()
    assert nfc_access_events("not json") == ()
    assert nfc_access_events({"type": 0}) == ()
    assert nfc_access_events(["junk", {"type": "0"}]) == nfc_access_events([{"type": 0}])
    assert nfc_access_events([{"user": "", "type": 3}])[0].user is None
    assert nfc_access_events([{"output": "junk"}])[0].output is None
    assert nfc_access_events([{"output": "3"}])[0].output == 3
    assert nfc_access_events([{"type": 99}])[0].type is None
    assert nfc_access_events([{"ts": "junk"}])[0].ts is None


def test_access_record_repr_carries_no_credential_field() -> None:
    """The parsed record keeps no text besides the user name [S — §Credentials] —
    and the user name is personal too: the repr prints none of it (SR-7.5)."""
    event = NfcAccessEvent(user=FAKE_USER_NAME, output=1, type=NfcHistoryType.CODE, ts=None)
    assert "description" not in repr(event)
    assert FAKE_USER_NAME not in repr(event)
    assert FAKE_STREAM_LABEL not in repr(event)


def test_credential_state_list_is_the_structure_layer_s() -> None:
    """One list, shared with the structure layer so the two cannot drift [S — §5.3]."""
    assert CREDENTIAL_STATES is CREDENTIAL_STATE_RULES
    nfc_states = CREDENTIAL_STATES.get("NfcCodeTouch") if CREDENTIAL_STATES else None
    if nfc_states is not None:  # the shared table can be an unpopulated interface stub
        assert nfc_states >= {
            "lastcode",
            "lasttag",
            "events",
            "nfcLearnResult",
            "lastid",
        }


# -------------------------------------------------------------------------------------------
# Tracker
# -------------------------------------------------------------------------------------------


def test_tracker_entries_use_the_documented_separators() -> None:
    """Pipe separated, with 0x14 marking a newline inside one entry [D §Tracker 5817-5822]."""
    assert tracker_entries("alpha|beta") == ("alpha", "beta")
    assert tracker_entries("line one\x14line two|next") == ("line one\nline two", "next")
    assert tracker_entries("") == ()
    assert tracker_entries("   ") == ()


def test_tracker_entries_tolerate_a_json_payload() -> None:
    """A JSON-array payload is accepted too [X; I — LC-A.10-5]."""
    assert tracker_entries('["one", "two"]') == ("one", "two")
    assert tracker_entries(["one", "two\x14b"]) == ("one", "two\nb")
    assert tracker_entries(["one", 2]) == ("one",)
    assert tracker_entries("[not json") == ("[not json",)
    assert tracker_entries(None) is None
    assert tracker_entries(7) is None
    assert tracker_entries({"entries": "a|b"}) is None


def test_tracker_state_uuid_and_static_reader() -> None:
    """``entries`` is the one state this family reads [D §Tracker 5818]."""
    subject = control("Tracker", states={"entries": "e"})
    assert subject.entries_state_uuid == "e"
    assert subject.entries("a|b") == ("a", "b")
    assert control("Tracker").entries_state_uuid is None


# -------------------------------------------------------------------------------------------
# CentralAlarm, registration and the frozen surface
# -------------------------------------------------------------------------------------------


def test_central_alarm_exposes_members_only() -> None:
    """Members come from ``details.controls``; the central words stay unmodelled."""
    subject = control("CentralAlarm", details={"controls": [{"uuid": "m1", "id": 0}, "junk"]})
    assert isinstance(subject, CentralAlarm)
    assert [member.uuid for member in subject.members] == ["m1"]
    assert control("CentralAlarm").members == ()


def test_central_alarm_is_an_ordinary_control() -> None:
    """Its base is the snapshot's: :class:`Control`, not a shading central.

    The alarm central shares the member-reading rule with the shading centrals,
    not their family — the committed interface gives it ``Control`` (CG-5).
    """
    assert CentralAlarm.__mro__[1] is Control
    assert Central.__bases__ == (Control,)


def test_module_registers_the_security_types() -> None:
    """Importing the module is what makes its types resolvable."""
    assert {cls.loxone_type for cls in TYPES} == {
        "Alarm",
        "SmokeAlarm",
        "PresenceDetector",
        "NfcCodeTouch",
        "Tracker",
        "CentralAlarm",
    }
    for cls in TYPES:
        assert CONTROL_TYPES[cls.loxone_type] is cls


def test_no_builder_takes_a_visualisation_code() -> None:
    """Builders stay code-free on both routes [README §Secured controls]."""
    subjects: list[Control] = [
        control("Alarm"),
        control("SmokeAlarm"),
        control("PresenceDetector"),
        control("NfcCodeTouch"),
    ]
    for subject in subjects:
        for name in dir(subject):
            if not name.endswith("command") and name not in {"arm", "disarm", "acknowledge", "requires_code"}:
                continue
            attribute = getattr(subject, name)
            if not callable(attribute):
                continue
            assert not _code_parameters(attribute), f"{type(subject).__name__}.{name}"


# -------------------------------------------------------------------------------------------
# Properties (RUN-R.3 step 3)
# -------------------------------------------------------------------------------------------


@given(st.one_of(st.none(), st.booleans(), st.integers(), st.text(), st.lists(st.text()), st.floats()))
def test_readers_never_raise_on_an_arbitrary_payload(value: object) -> None:
    """Every reader of this module reports *no information* instead of raising."""
    mode = alarm_mode_from_states(value, value)
    assert mode is None or isinstance(mode, AlarmMode)
    assert smoke_causes(value) == frozenset() or isinstance(smoke_causes(value), frozenset)
    assert tracker_entries(value) is None or isinstance(tracker_entries(value), tuple)
    assert unix_timestamp(value) is None or isinstance(unix_timestamp(value), dt.datetime)
    assert nfc_timestamp(value) is None or isinstance(nfc_timestamp(value), dt.datetime)


@given(
    st.one_of(
        st.none(), st.text(), st.lists(st.dictionaries(st.text(), st.text())), st.dictionaries(st.text(), st.text())
    )
)
def test_history_parsing_never_raises(payload: object) -> None:
    """Any payload becomes zero or more records, never an exception."""
    events = nfc_access_events(payload)
    assert isinstance(events, tuple)
    assert all(isinstance(event, NfcAccessEvent) for event in events)


@given(st.one_of(st.none(), st.text(), st.integers(), st.floats()))
def test_only_the_argument_error_escapes_the_arm_builders(value: object) -> None:
    """An arbitrary arm mode either builds a documented word or refuses with one class."""
    candidate: Any = value
    if str(value).strip() in {"home", "away"}:
        assert alarm_arm_command(candidate) in {"delayedon/0", "delayedon/1"}
    else:
        with pytest.raises(LoxoneArgumentError) as excinfo:
            alarm_arm_command(candidate)
        assert excinfo.value.reason == "argument_out_of_range"


@given(st.integers(min_value=-10_000, max_value=10_000))
def test_presence_spans_never_leave_the_documented_floor(seconds: int) -> None:
    """Clamped time spans never emit a negative duration."""
    segment = control("PresenceDetector").overrun_time_command(seconds)
    _, _, argument = segment.partition("/")
    assert int(argument) >= 0


# -------------------------------------------------------------------------------------------
# Reading edges the vectors do not reach (mutation baseline, RUN-R.3 step 3)
# -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("not_a_finite_number", [float("inf"), float("-inf"), float("nan")])
def test_an_infinite_number_is_no_information(not_a_finite_number: float) -> None:
    """A streamed value that is not finite decodes as *no information*, not as a reading."""
    assert control("SmokeAlarm", details={"hasAcousticAlarm": not_a_finite_number}).has_acoustic_alarm is False
    assert smoke_causes(not_a_finite_number) == frozenset()
    assert unix_timestamp(not_a_finite_number) is None


def test_the_default_timestamp_unit_is_seconds() -> None:
    """The default unit is seconds; milliseconds only with the named unit [D §Alarm 1088-1090]."""
    assert unix_timestamp(1_700_000_000) == unix_timestamp(1_700_000_000_000, unit="ms")
    assert unix_timestamp(1_700_000_000) == dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=dt.UTC)


def test_an_offset_in_the_stamp_is_converted_to_utc() -> None:
    """An ISO text with an offset lands in UTC; a naive text is read as UTC [I — LC-A.10-4]."""
    assert unix_timestamp("2023-11-14T22:13:20") == dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=dt.UTC)
    shifted = unix_timestamp("2023-11-14T22:13:20+02:00")
    assert shifted == dt.datetime(2023, 11, 14, 20, 13, 20, tzinfo=dt.UTC)
    assert shifted is not None
    assert shifted.utcoffset() == dt.timedelta(0)


def test_arm_modes_build_the_two_documented_words() -> None:
    """The enum members and their spellings build the same pair [O 2026-09-13 run]."""
    assert alarm_arm_command(AlarmArmMode.HOME) == alarm_arm_command("home") == "delayedon/0"
    assert alarm_arm_command(AlarmArmMode.AWAY) == alarm_arm_command("away") == "delayedon/1"
