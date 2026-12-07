"""Shading family tests: the ``ctl-sh-*`` vectors plus the spec rules they miss.

Spec: ``docs/spec/controls/shading.md`` and ``docs/spec/controls/README.md``.
Every vector of the shading group in
``docs/spec/vectors/controls-shading-security-intercom.json`` is loaded from
the file and asserted here — expected values are never retyped into this
module (RUN-R.3 step 3).
"""

from __future__ import annotations

import json
import math
from typing import Any, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.controls import CONTROL_TYPES
from aioloxone.controls.shading import (
    AUTO_ACTIVE_STATE,
    AUTO_INFO_TEXT_STATE,
    AUTO_STATE_FALLBACK,
    BIT_CLOSED,
    BIT_LOCKED,
    BIT_OPEN,
    BIT_TILTED,
    BIT_UNLOCKED,
    TYPES,
    Central,
    CentralGate,
    CentralJalousie,
    CentralMember,
    CentralWindow,
    CoverKind,
    Gate,
    Jalousie,
    JalousieAutoMode,
    MotionDirection,
    Window,
    WindowContact,
    WindowMonitor,
    WindowPosition,
    central_members,
    cover_kind,
    gate_position_command,
    gate_stop_command,
    has_lock_info,
    jalousie_auto_command,
    jalousie_auto_mode,
    jalousie_open_percent,
    jalousie_position_command,
    lamelle_command,
    parse_window_states,
    window_open_command,
    window_position,
    window_stop_command,
    window_unlocked,
)
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure import parse_structure
from aioloxone.structure.model import JsonValue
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
CASES: dict[str, dict[str, Any]] = {case["id"]: case for case in GROUP["cases"] if case["id"].startswith("ctl-sh-")}


def control(
    loxone_type: str,
    *,
    states: dict[str, str] | None = None,
    details: dict[str, Any] | None = None,
    secured: bool = False,
    subs: dict[str, dict[str, Any]] | None = None,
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
    key = new_object_id(f"controls-shading/{loxone_type}")
    entry = make_control(loxone_type, states=states or {}, details=details, secured=secured, sub_controls=subs)
    house["controls"][key] = entry
    return parse_structure(house).controls[key]


# -------------------------------------------------------------------------------------------
# The vectors, one test case per case id
# -------------------------------------------------------------------------------------------


def test_vectors_are_loaded_and_grouped() -> None:
    """The shading group of the committed vectors is loaded whole, with its ids."""
    assert GROUP["layer"] == "controls"
    assert len(CASES) == 18
    assert next(iter(CASES)) == "ctl-sh-001"
    assert all("expect" in case and "source" in case for case in CASES.values())


@pytest.mark.parametrize("case_id", sorted(CASES))
def test_shading_vector(case_id: str) -> None:
    """Assert one vector of the shading group against the rebuilt builders."""
    case = CASES[case_id]
    given = case["given"]
    expect = case["expect"]
    op = given.get("op") or f"state:{given['state']}"
    assert op in _SHADING_OPS, f"{case_id}: no runner for op {op!r}"
    result = _run_shading_case(given)
    assert set(expect) <= set(result), f"{case_id}: no value for {sorted(set(expect) - set(result))}"
    assert {key: result[key] for key in expect} == expect


_SHADING_OPS = frozenset(
    {
        "command_position",
        "command_lamelle",
        "command_auto",
        "command_stop",
        "command_slightly_open",
        "jog",
        "cover_kind",
        "state:windowStates",
    }
)


def _run_shading_case(given: dict[str, Any]) -> dict[str, Any]:
    """Apply the spec rule a vector names and return its ``expect`` shape."""
    subject = control(given["type"])
    op = given.get("op")
    if op == "cover_kind":
        if "animations" in given:
            return {"kinds": [_kind_text(cover_kind(animation)) for animation in given["animations"]]}
        return {"kind": _kind_text(cover_kind(given["animation"]))}
    if op is None:
        return _window_states_case(given["text"])
    return {"action": _command_segment(subject, given, op)}


_COMMAND_OPS = frozenset(
    {"command_position", "command_lamelle", "command_auto", "command_stop", "command_slightly_open", "jog"}
)


def _command_segment(subject: Any, given: dict[str, Any], op: str) -> Any:
    """Build the action segment one command vector asks for."""
    if op == "command_position":
        return subject.position_command(given.get("open_percent", given.get("position", given.get("percent"))))
    if op == "command_lamelle":
        return subject.lamelle_command(given["open_percent"])
    if op == "command_auto":
        mode = JalousieAutoMode.AUTO if given["enabled"] else JalousieAutoMode.OFF
        return jalousie_auto_command(mode)
    if op == "command_stop":
        return subject.stop_command()
    if op == "command_slightly_open":
        return subject.slightly_open_command()
    jog = subject.jog_open_command if given["direction"] == "open" else subject.jog_close_command
    return jog(start=given["start"])


def _window_states_case(text: str) -> dict[str, Any]:
    """Return the ``expect`` shape for a ``windowStates`` vector."""
    codes = parse_window_states(text)
    assert codes is not None
    return {
        "codes": list(codes),
        "position": [_position_text(window_position(code)) for code in codes],
        "lock": [_lock_text(unlocked=window_unlocked(code)) for code in codes],
    }


def _kind_text(kind: CoverKind | None) -> str | None:
    """Render a device class the way the vectors name it."""
    return None if kind is None else kind.value


def _position_text(position: WindowPosition | None) -> str | None:
    """Render a decoded contact position the way the vectors name it."""
    return None if position is None else position.value


def _lock_text(*, unlocked: bool | None) -> str | None:
    """Render the lock half of a contact code the way the vectors name it."""
    if unlocked is None:
        return None
    return "unlocked" if unlocked else "locked"


# -------------------------------------------------------------------------------------------
# The inversion, in both directions (spec §The one inversion)
# -------------------------------------------------------------------------------------------


def test_jalousie_position_decode_is_inverted_once() -> None:
    """The streamed 0-1 Loxone scale reads as open percent [D §Jalousie 3712-3716]."""
    assert jalousie_open_percent(0.0) == 100.0
    assert jalousie_open_percent(1.0) == 0.0
    assert jalousie_open_percent("0.3") == 70.0
    assert jalousie_open_percent(0.25) == 75.0


def test_jalousie_position_decode_clamps_and_reports_nothing_for_junk() -> None:
    """Out-of-scale readings clamp; an unreadable reading is no information."""
    assert jalousie_open_percent(-2) == 100.0
    assert jalousie_open_percent(4) == 0.0
    assert jalousie_open_percent(None) is None
    assert jalousie_open_percent("closed") is None
    boolean_value: object = True
    assert jalousie_open_percent(boolean_value) is None


def test_open_percent_survives_the_round_trip() -> None:
    """Decode then re-send: the command carries the same open percent back."""
    for open_percent in (0, 0.5, 12.5, 50, 100):
        wire = jalousie_position_command(open_percent)
        assert wire == f"manualPosition/{100 - open_percent:g}"


def test_explicit_zero_open_percent_is_a_command_not_an_absence() -> None:
    """0 % open is a real request: ``manualPosition/100`` is built (spec §Improvements)."""
    subject = control("Jalousie")
    assert subject.position_command(0) == "manualPosition/100"
    assert subject.position_command("0") == "manualPosition/100"


def test_position_argument_refuses_what_it_cannot_read() -> None:
    """An unreadable position argument refuses instead of inventing a movement."""
    for junk in (None, "", "half", True, [1]):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            jalousie_position_command(junk)
        assert excinfo.value.reason == "argument_out_of_range"


def test_slat_percent_uses_the_same_inversion() -> None:
    """``shadePosition`` 0 = horizontal reads as 100 % open tilt [D §Jalousie 3717-3720]."""
    assert Jalousie.open_percent(0.5) == 50.0
    assert Jalousie.open_percent(None) is None
    assert Jalousie.slat_percent(0.0) == 100.0
    assert Jalousie.slat_percent(1.0) == 0.0
    assert Jalousie.slat_percent("junk") is None


# -------------------------------------------------------------------------------------------
# The slat jitter (LC-A.10-1)
# -------------------------------------------------------------------------------------------


def test_lamelle_command_carries_the_default_jitter() -> None:
    """The wire segment keeps three decimals and one sub-percent delta."""
    assert lamelle_command(30) == "manualLamelle/70.005"
    assert control("Jalousie").lamelle_command(30) == "manualLamelle/70.005"


def test_lamelle_command_jitter_is_adjustable_and_capped() -> None:
    """``0`` asks for the bare command; a wild delta is clamped to the safe bound."""
    assert lamelle_command(30, 0) == "manualLamelle/70"
    assert lamelle_command(30, 0.001) == "manualLamelle/70.001"
    assert lamelle_command(30, 0.5) == "manualLamelle/70.009"
    assert lamelle_command(30, -1) == "manualLamelle/70"


@pytest.mark.parametrize("not_a_number", [float("nan"), float("inf"), float("-inf"), "tilt", True, None])
def test_a_tilt_that_is_no_number_refuses_instead_of_clamping(not_a_number: object) -> None:
    """A continuous scale clamps a number; it refuses a value that is no number.

    Clamping a nan or a text argument would put an invented slat position on the
    wire — the argument never had a position to clamp
    (README §Arguments out of range, rule 1).
    """
    builders = (lamelle_command, control("Jalousie").lamelle_command)
    for builder in builders:
        with pytest.raises(LoxoneArgumentError) as excinfo:
            builder(cast("float", not_a_number))
        assert excinfo.value.reason == "argument_out_of_range", not_a_number


@pytest.mark.parametrize("not_a_number", [float("nan"), float("inf"), "wide", True])
def test_a_jitter_that_is_no_number_refuses_too(not_a_number: object) -> None:
    """The jitter is a number on the wire too, so it is validated the same way."""
    with pytest.raises(LoxoneArgumentError) as excinfo:
        lamelle_command(30, cast("float", not_a_number))
    assert excinfo.value.reason == "argument_out_of_range"


def test_numeric_text_is_read_as_the_number_it_spells() -> None:
    """A numeric argument delivered as text is a number, then it clamps.

    Reading numeric text as its number is the shared value rule; the refusal is
    only for a value that carries no number at all (README §Value reading,
    §Arguments out of range).
    """
    assert lamelle_command(cast("float", "30"), cast("float", "0.002")) == "manualLamelle/70.002"


def test_lamelle_jitter_never_leaves_the_documented_domain() -> None:
    """At the fully vertical end the target stays inside 0 … 100."""
    assert lamelle_command(0) == "manualLamelle/100"
    assert lamelle_command(150) == "manualLamelle/0.005"


# -------------------------------------------------------------------------------------------
# Device classes (spec §The animation values the document does not name)
# -------------------------------------------------------------------------------------------


def test_jalousie_animation_table_is_the_document_six() -> None:
    """Only the six documented codes name a class [D §Jalousie 3694-3701]."""
    assert cover_kind(0) is CoverKind.BLIND
    assert cover_kind(1) is CoverKind.SHUTTER
    assert cover_kind(2) is CoverKind.CURTAIN
    assert cover_kind(4) is CoverKind.CURTAIN
    assert cover_kind(5) is CoverKind.CURTAIN


def test_retired_guesses_yield_no_class() -> None:
    """3 prints "Not supported" and 6 appears in no export: no class, no guess."""
    assert cover_kind(3) is None
    assert cover_kind(6) is None
    decoded = {cover_kind(code) for code in range(-2, 12)} | {cover_kind(code, gate=True) for code in range(-2, 12)}
    assert CoverKind.AWNING not in decoded


@pytest.mark.parametrize("junk", [None, "1x", 2.5, True, False, {}, [0], float("nan"), float("inf")])
def test_unknown_animation_codes_yield_no_class(junk: object) -> None:
    """A code the table cannot name is *no class* — never a guessed one."""
    assert cover_kind(junk) is None
    assert cover_kind(junk, gate=True) is None


def test_gate_animation_table_yields_gate_classes_only() -> None:
    """The Gate table differs from the Jalousie one [D §Gate 2834-2840]."""
    assert cover_kind(0, gate=True) is CoverKind.GARAGE
    assert cover_kind(1, gate=True) is CoverKind.GATE
    assert cover_kind(3, gate=True) is CoverKind.GATE
    assert cover_kind(4, gate=True) is CoverKind.DOOR
    assert cover_kind(5, gate=True) is CoverKind.DOOR
    assert cover_kind(6, gate=True) is None


def test_jalousie_and_gate_classes_come_from_details() -> None:
    """The class properties read ``details.animation`` of their own table."""
    assert control("Jalousie", details={"animation": 0}).cover_kind is CoverKind.BLIND
    assert control("Jalousie", details={"animation": "4"}).cover_kind is CoverKind.CURTAIN
    assert control("Jalousie").cover_kind is None
    assert control("Gate", details={"animation": 0}).cover_kind is CoverKind.GARAGE


# -------------------------------------------------------------------------------------------
# Automation: the state is autoActive, never ``mode``
# -------------------------------------------------------------------------------------------


def test_is_automatic_reads_the_operating_unit_flag() -> None:
    """``details.isAutomatic`` names the cover family, not a lock [D §Jalousie 3691-3693]."""
    assert control("Jalousie", details={"isAutomatic": True}).is_automatic is True
    assert control("Jalousie", details={"isAutomatic": 1}).is_automatic is True
    assert control("Jalousie", details={"isAutomatic": 0}).is_automatic is False
    assert control("Jalousie").is_automatic is False


def test_auto_marker_prefers_autoactive_and_falls_back_once() -> None:
    """``autoActive`` is documented; the ``autoState`` branch is LC-A.10-1."""
    assert control("Jalousie", states={AUTO_ACTIVE_STATE: "u1"}).auto_state_uuid == "u1"
    assert control("Jalousie", states={AUTO_STATE_FALLBACK: "u2"}).auto_state_uuid == "u2"
    assert control("Jalousie", states={AUTO_ACTIVE_STATE: "u1", AUTO_STATE_FALLBACK: "u2"}).auto_state_uuid == "u1"
    assert control("Jalousie").auto_state_uuid is None
    assert control("Jalousie").auto_text_uuid is None
    assert control("Jalousie", states={AUTO_INFO_TEXT_STATE: "u3"}).auto_text_uuid == "u3"


def test_mode_state_is_never_read_as_an_automation_flag() -> None:
    """A control whose only ``mode`` state is on still reports no automation."""
    subject = control("Jalousie", states={"mode": "1"})
    assert subject.auto_state_uuid is None
    assert subject.auto_mode("0") is JalousieAutoMode.OFF
    assert subject.cover_kind is None


def test_auto_mode_view_never_invents_shade() -> None:
    """The one-shot shade action has no reported state (spec §Jalousie)."""
    assert jalousie_auto_mode("1") is JalousieAutoMode.AUTO
    assert jalousie_auto_mode(1) is JalousieAutoMode.AUTO
    assert jalousie_auto_mode(0) is JalousieAutoMode.OFF
    assert jalousie_auto_mode("") is JalousieAutoMode.OFF
    assert jalousie_auto_mode(None) is JalousieAutoMode.OFF
    assert Jalousie.auto_mode("x") is JalousieAutoMode.OFF


def test_auto_command_words_are_the_documented_pair() -> None:
    """``auto`` / ``NoAuto`` / ``shade``; nothing is invented [D §Jalousie 3783-3790]."""
    assert jalousie_auto_command(JalousieAutoMode.AUTO) == "auto"
    assert jalousie_auto_command("off") == "NoAuto"
    assert jalousie_auto_command(JalousieAutoMode.SHADE) == "shade"
    assert jalousie_auto_command("") is None
    assert jalousie_auto_command("   ") is None
    with pytest.raises(LoxoneArgumentError) as excinfo:
        jalousie_auto_command("autoOn")
    assert excinfo.value.reason == "argument_out_of_range"


# -------------------------------------------------------------------------------------------
# Motion, safety and device states
# -------------------------------------------------------------------------------------------


def test_motion_reads_the_two_travel_flags() -> None:
    """up → opening, down → closing, both flags false → stopped [D §Jalousie 3709-3712].

    No readable flag at all is *no direction*, not stopped (review m26;
    shading §Improvements: ``direction`` 0 = idle, missing = unknown): a
    cover whose travel states never streamed must not read as standing
    still.  A false flag beside an unreadable peer is no information either
    (review L.5b item 4): the unreadable flag could still be true.
    """
    assert Jalousie.motion(1, 0) is MotionDirection.OPENING
    assert Jalousie.motion("1", "0") is MotionDirection.OPENING
    assert Jalousie.motion(0, 1) is MotionDirection.CLOSING
    assert Jalousie.motion(0, 0) is MotionDirection.STOPPED
    assert Jalousie.motion(None, None) is MotionDirection.UNKNOWN
    assert Jalousie.motion("junk", "junk") is MotionDirection.UNKNOWN
    assert Jalousie.motion(0, None) is MotionDirection.UNKNOWN
    assert Jalousie.motion(None, 0) is MotionDirection.UNKNOWN


def test_automation_and_lock_flags_decode_zero_as_off() -> None:
    """A streamed 0 is a fact, not absence (spec §Improvements)."""
    assert Jalousie.safety_active("0") is False
    assert Jalousie.safety_active("1") is True
    assert Jalousie.safety_active(None) is None
    assert Jalousie.movement_locked(0) is False
    assert Jalousie.movement_locked("safety") is None
    flag: object = True
    assert Jalousie.movement_locked(flag) is True


def test_device_online_decodes_the_documented_three() -> None:
    """0 no device, 1 offline, 2 online [D §Jalousie 3748-3750]."""
    assert Jalousie.device_online(2) is True
    assert Jalousie.device_online(1) is False
    assert Jalousie.device_online(0) is False
    assert Jalousie.device_online(7) is False
    assert Jalousie.device_online(None) is None


def test_jalousie_state_uuids_and_simple_commands() -> None:
    """The state uuids and the four word-only commands come from the document."""
    subject = control("Jalousie", states={"position": "p", "shadePosition": "s"})
    assert subject.position_state_uuid == "p"
    assert subject.shade_position_state_uuid == "s"
    assert subject.open_command() == "FullUp"
    assert subject.close_command() == "FullDown"
    assert subject.stop_command() == "stop"
    assert subject.shade_command() == "shade"
    assert control("Jalousie").position_state_uuid is None
    assert control("Jalousie").shade_position_state_uuid is None


# -------------------------------------------------------------------------------------------
# Gate and Window
# -------------------------------------------------------------------------------------------


def test_gate_position_has_no_inversion() -> None:
    """A Gate counts 100 = open; only the Jalousie branch inverts (LC-A.10-1)."""
    assert gate_position_command(40) == "manualPosition/40"
    assert jalousie_position_command(-0.0) == "manualPosition/100"
    assert gate_position_command(-0.0) == "manualPosition/0"
    assert control("Gate").position_command(150) == "manualPosition/100"
    assert gate_stop_command() == "stop"


def _wrong_number(value: object) -> float:
    """Hand a value of the wrong shape to a builder whose annotation is a number."""
    return cast("float", value)


@pytest.mark.parametrize(
    ("not_a_number", "message"),
    [
        (float("nan"), "nan is not a finite number"),
        (float("inf"), "inf is not a finite number"),
        (float("-inf"), "-inf is not a finite number"),
        (True, "a boolean is not a command number: True"),
        (None, "None is not a finite number"),
    ],
)
def test_a_position_argument_refuses_through_the_shared_gate(not_a_number: object, message: str) -> None:
    """Position and tilt arguments refuse with the layer's own words.

    Finding P.11b-8: this family checked and formatted numbers itself, so a
    caller saw "open percent must be a number between 0 and 100" and the
    formatter behind it spelled `nan` and `inf` onto the wire. Both now run
    through `_shared.number_argument` / `_shared.format_wire_number`, which is
    why the refusal text is the layer's, and the accepted wire forms are
    unchanged (the literal spellings asserted above and below).
    """
    for call in (
        lambda: gate_position_command(not_a_number),
        lambda: jalousie_position_command(not_a_number),
        lambda: lamelle_command(_wrong_number(not_a_number)),
        lambda: control("Jalousie").position_command(not_a_number),
        lambda: control("Jalousie").lamelle_command(not_a_number),
        lambda: control("Gate").position_command(not_a_number),
    ):
        with pytest.raises(LoxoneArgumentError) as caught:
            call()
        assert caught.value.reason == "argument_out_of_range"
        assert caught.value.args[0] == message


def test_gate_reads_position_and_direction() -> None:
    """``position`` 1 = open, ``active`` -1 closing [D §Gate 2842-2853]."""
    assert Gate.open_percent(1) == 100.0
    assert Gate.open_percent(0) == 0.0
    assert Gate.open_percent(0.4) == 40.0
    assert Gate.open_percent("x") is None
    assert Gate.motion(1) is MotionDirection.OPENING
    assert Gate.motion(-1) is MotionDirection.CLOSING
    assert Gate.motion(0) is MotionDirection.STOPPED
    assert Gate.motion("junk") is MotionDirection.UNKNOWN  # review m26: not readable, not stopped
    assert Gate.motion(None) is MotionDirection.UNKNOWN
    assert Gate.prevents_opening(1) is True
    assert Gate.prevents_opening(0) is False
    assert Gate.prevents_opening(None) is None
    assert Gate.prevents_closing("1") is True
    assert Gate.prevents_closing(None) is None


def test_gate_commands_are_the_documented_words() -> None:
    """No invented full-stop word; ``PartiallyOpen`` and ``getState`` exist."""
    subject = control("Gate", states={"position": "p"})
    assert subject.position_state_uuid == "p"
    assert subject.open_command() == "open"
    assert subject.close_command() == "close"
    assert subject.stop_command() == "stop"
    assert subject.position_command(0) == "manualPosition/0"
    assert subject.partially_open_command() == "PartiallyOpen"
    assert subject.state_command() == "getState"
    assert control("Gate").position_state_uuid is None


def test_window_position_scale_is_not_inverted() -> None:
    """Window counts 0 = closed, 1 = open [D §Window 6153-6157]."""
    assert Window.open_percent(0) == 0.0
    assert Window.open_percent("1") == 100.0
    assert Window.open_percent(0.5) == 50.0
    assert Window.open_percent(None) is None
    assert Window.target_percent(0.25) == 25.0
    assert Window.target_percent("junk") is None


def test_window_direction_table() -> None:
    """-1 closing, 0 idle, 1 opening [D §Window 6158-6161]."""
    assert Window.motion(1) is MotionDirection.OPENING
    assert Window.motion(-1) is MotionDirection.CLOSING
    assert Window.motion(0) is MotionDirection.STOPPED
    assert Window.motion(None) is MotionDirection.UNKNOWN  # review m26: spec §5.1, missing = unknown


def test_window_commands_and_jog_pairs() -> None:
    """Every Window word is the document's spelling, jog pairs included."""
    subject = control("Window", states={"position": "p", "targetPosition": "t"})
    assert subject.position_state_uuid == "p"
    assert subject.target_position_state_uuid == "t"
    assert subject.open_command() == "fullopen" == window_open_command()
    assert subject.close_command() == "fullclose"
    assert subject.stop_command() == "stop" == window_stop_command()
    assert subject.position_command(0) == "moveToPosition/0"
    assert subject.slightly_open_command() == "slightlyOpen"
    assert subject.jog_open_command(start=True) == "open/on"
    assert subject.jog_open_command(start=False) == "open/off"
    assert subject.jog_close_command(start=True) == "close/on"
    assert subject.jog_close_command(start=False) == "close/off"
    assert control("Window").target_position_state_uuid is None


# -------------------------------------------------------------------------------------------
# WindowMonitor: the bitmask table
# -------------------------------------------------------------------------------------------


def test_window_state_bits_are_the_documented_five() -> None:
    """The five bit values of ``windowStates`` [D §WindowMonitor 6233-6239]."""
    assert (BIT_CLOSED, BIT_TILTED, BIT_OPEN, BIT_LOCKED, BIT_UNLOCKED) == (1, 2, 4, 8, 16)


@pytest.mark.parametrize(
    ("code", "position"),
    [
        (4, WindowPosition.OPEN),
        (5, WindowPosition.OPEN),
        (2, WindowPosition.TILTED),
        (1, WindowPosition.CLOSED),
        (8, WindowPosition.CLOSED),
        (16, WindowPosition.CLOSED),
        (0, WindowPosition.UNKNOWN),
    ],
)
def test_window_position_decode_table(code: int, position: WindowPosition) -> None:
    """Position bits win over lock bits; a bare lock bit reads closed (LC-A.10-3)."""
    assert window_position(code) is position


@pytest.mark.parametrize("junk", [None, "x", 2.5, True, {}, []])
def test_window_position_reports_nothing_for_junk(junk: object) -> None:
    """An unreadable code is *no information*, never a guessed position."""
    assert window_position(junk) is None
    assert window_unlocked(junk) is None
    assert has_lock_info(junk) is False


def test_window_lock_half_only_exists_with_its_bits() -> None:
    """Lock information is present only when bit 8 or 16 is set."""
    assert window_unlocked(16) is True
    assert window_unlocked(20) is True
    assert window_unlocked(8) is False
    assert window_unlocked(9) is False
    assert window_unlocked(1) is None
    assert window_unlocked(0) is None
    assert has_lock_info(8) is True
    assert has_lock_info(16) is True
    assert has_lock_info(4) is False


def test_parse_window_states_shapes() -> None:
    """One integer per contact; an empty field is 0; junk per field is nothing."""
    assert parse_window_states("2,0") == (2, 0)
    assert parse_window_states(" 4 , 1 ") == (4, 1)
    assert parse_window_states("1,,4") == (1, 0, 4)
    assert parse_window_states("x") == (None,)
    assert parse_window_states("1,x") == (1, None)
    assert parse_window_states("") == ()
    assert parse_window_states(None) is None
    assert parse_window_states(0) == (0,)
    assert parse_window_states(4.0) == (4,)
    assert parse_window_states("4") == (4,)
    assert parse_window_states(2.5) is None
    assert parse_window_states(["1"]) is None


def test_window_monitor_reads_contacts_in_array_order() -> None:
    """``details.windows`` index is the position in ``windowStates``."""
    subject = control(
        "WindowMonitor",
        details={
            "windows": [
                {"uuid": "w1", "name": "Kitchen", "room": "room-uuid-1", "installPlace": "Top"},
                {"no-uuid": True},
                {"uuid": ""},  # an empty uuid is no uuid: no contact, but the index counts
                "junk",
                {"uuid": "w2"},
            ]
        },
    )
    assert subject.contacts == (
        WindowContact(uuid="w1", name="Kitchen", room="room-uuid-1", install_place="Top", index=0),
        WindowContact(uuid="w2", name="", room="", install_place="", index=4),
    )
    assert control("WindowMonitor").contacts == ()
    assert control("WindowMonitor", details={"windows": "junk"}).contacts == ()


def test_window_monitor_parses_states_through_the_static_helper() -> None:
    """The control's reader is the module function."""
    assert WindowMonitor.parse_states("4,2") == (4, 2)
    assert WindowMonitor.parse_states(None) is None


# -------------------------------------------------------------------------------------------
# Central objects
# -------------------------------------------------------------------------------------------


def test_central_members_skip_junk() -> None:
    """``details.controls`` carries ``{uuid, id}`` refs; junk entries are skipped."""
    details: dict[str, JsonValue] = {
        "controls": [
            {"uuid": "m1", "id": 0},
            {"uuid": "m2", "id": "2"},
            {"uuid": ""},
            {"uuid": "m3"},
            {"id": 1},
            "junk",
        ]
    }
    assert central_members(details) == (CentralMember(uuid="m1", id=0), CentralMember(uuid="m2", id=2))
    assert central_members({}) == ()
    assert central_members({"controls": "junk"}) == ()


@pytest.mark.parametrize(
    ("loxone_type", "cls"),
    [("CentralJalousie", CentralJalousie), ("CentralGate", CentralGate), ("CentralWindow", CentralWindow)],
)
def test_central_classes_are_model_only(loxone_type: str, cls: type[Central]) -> None:
    """Members only: the central command words stay unmodelled [D §Central Objects]."""
    assert issubclass(cls, Central)
    assert cls.loxone_type == loxone_type
    subject = control(loxone_type, details={"controls": [{"uuid": "m1", "id": 1}]})
    assert isinstance(subject, Central)
    assert subject.members == (CentralMember(uuid="m1", id=1),)
    assert control(loxone_type).members == ()


# -------------------------------------------------------------------------------------------
# Registration and the frozen surface
# -------------------------------------------------------------------------------------------


def test_module_registers_the_shading_types() -> None:
    """Importing the module is what makes its types resolvable."""
    assert {cls.loxone_type for cls in TYPES} == {
        "Jalousie",
        "Window",
        "Gate",
        "WindowMonitor",
        "CentralJalousie",
        "CentralGate",
        "CentralWindow",
    }
    for cls in TYPES:
        assert CONTROL_TYPES[cls.loxone_type] is cls


def test_shared_decoders_are_re_exported() -> None:
    """The shared digital/analog readers stay importable from this module."""
    from aioloxone.controls import shading

    assert shading.__all__ is not None
    for name in ("raw_bool", "raw_number"):
        assert name in shading.__all__
        assert callable(getattr(shading, name))


# -------------------------------------------------------------------------------------------
# Properties (RUN-R.3 step 3)
# -------------------------------------------------------------------------------------------


@given(st.one_of(st.none(), st.booleans(), st.integers(), st.floats(), st.text(), st.lists(st.text())))
def test_reading_a_position_never_raises(value: object) -> None:
    """Every decoder of this module reports *no information* instead of raising."""
    position = jalousie_open_percent(value)
    assert position is None or isinstance(position, float)
    decoded_position = window_position(value)
    assert decoded_position is None or isinstance(decoded_position, WindowPosition)
    unlocked = window_unlocked(value)
    assert unlocked is None or isinstance(unlocked, bool)
    assert isinstance(has_lock_info(value), bool)
    assert cover_kind(value) in (None, *list(CoverKind))
    assert cover_kind(value, gate=True) in (None, *list(CoverKind))
    assert isinstance(Jalousie.motion(value, value), MotionDirection)
    assert isinstance(Gate.motion(value), MotionDirection)
    assert isinstance(Window.motion(value), MotionDirection)
    assert Jalousie.device_online(value) is None or isinstance(Jalousie.device_online(value), bool)


@given(st.one_of(st.none(), st.text(), st.lists(st.one_of(st.integers(), st.text()))))
def test_parsing_window_states_never_raises(value: object) -> None:
    """An arbitrary payload is either no information or one code per field."""
    codes = parse_window_states(value)
    if codes is not None:
        assert all(code is None or isinstance(code, int) for code in codes)


@given(
    st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
    st.one_of(st.none(), st.floats(min_value=-1, max_value=1, allow_nan=False, allow_infinity=False)),
)
def test_position_command_always_stays_in_the_documented_domain(open_percent: float, jitter: float | None) -> None:
    """A clamped continuous scale never emits a number outside 0 … 100."""
    for segment in (
        jalousie_position_command(open_percent),
        gate_position_command(open_percent),
        lamelle_command(open_percent, jitter),
    ):
        _, _, argument = segment.partition("/")
        assert 0.0 <= float(argument) <= 100.0
        assert "e" not in argument
        assert "E" not in argument


@given(st.floats(min_value=0, max_value=100, allow_infinity=False))
def test_open_percent_and_position_command_are_inverse(open_percent: float) -> None:
    """Sending an open percent and decoding the Loxone scale give the request back."""
    wire = jalousie_position_command(open_percent)
    loxone_target = float(wire.removeprefix("manualPosition/")) / 100.0
    decoded = jalousie_open_percent(loxone_target)
    assert decoded is not None
    assert math.isclose(decoded, round(open_percent, 6), abs_tol=1e-6)


# -------------------------------------------------------------------------------------------
# Reading edges the vectors leave at whole numbers (mutation baseline, RUN-R.3 step 3)
# -------------------------------------------------------------------------------------------


def test_open_percent_clamps_and_keeps_fractional_digits() -> None:
    """A 0 … 1 scale read clamps into range and keeps its decimals [D §Gate 2842-2843]."""
    assert Gate.open_percent(1.5) == 100.0
    assert Gate.open_percent(-0.5) == 0.0
    assert Gate.open_percent(0.1234567) == 12.34567
    assert Window.open_percent(1) == 100.0
    assert Window.open_percent(0) == 0.0
    assert Window.target_percent(0.5) == 50.0
    assert jalousie_open_percent(1.5) == 0.0
    assert jalousie_open_percent(-0.5) == 100.0
    assert jalousie_open_percent(0.1234567) == 87.65433


def test_central_members_skip_without_stopping() -> None:
    """An unusable member is skipped and the members after it still arrive."""
    details: dict[str, JsonValue] = {
        "controls": [
            "not-an-entry",
            {"uuid": "member-a", "id": 1},
            {"id": 2},
            {"uuid": "", "id": 3},
            {"uuid": "member-b", "id": "not-a-number"},
            {"uuid": "member-c", "id": 4},
        ],
    }
    assert central_members(details) == (CentralMember(uuid="member-a", id=1), CentralMember(uuid="member-c", id=4))
