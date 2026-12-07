"""Inputs, switching and info controls: rules and the ``ctl-in-*`` vectors.

Spec: ``docs/spec/controls/inputs.md`` (§Digital on/off, §Analog values,
§Switch … §InfoOnly*/TextState) with the shared conventions of
``docs/spec/controls/README.md``.  Every ``ctl-in-*`` case of
``docs/spec/vectors/controls-lighting-inputs.json`` runs here, loaded from the
file; a final test compares the ids that ran with the ids on disk.

A case's ``current`` key describes the pre-rewrite library and is never an
expectation (README §Vectors).
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Mapping
from dataclasses import fields
from pathlib import Path
from typing import Any, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.contract import Command
from aioloxone.controls import inputs
from aioloxone.controls.inputs import (
    DigitalKind,
    PushbuttonKind,
    RadioOption,
    UpDownDirection,
    analog_value,
    digital_value_is_on,
    infer_digital_kind,
    radio_options,
    text_input_command,
    text_state_icon_and_color,
    timed_switch_is_on,
    updown_hold_command,
    updown_pulse_command,
)
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure import parse_structure
from fixtures import (
    REPOSITORY_ROOT,
    make_control,
)

VECTORS: Final[Path] = REPOSITORY_ROOT / "docs/spec/vectors/controls-lighting-inputs.json"


def build(loxone_type: str, *, details: dict[str, Any] | None = None, states: tuple[str, ...] = ()) -> Any:
    """One typed control of ``loxone_type``, built through the structure parser."""
    entry = make_control(loxone_type, details=details, states=states)
    return parse_structure({"controls": {"c1": entry}}).controls["c1"]


def _select(case_given: dict[str, Any]) -> dict[str, Any]:
    """Run the Radio ``{id}`` enumeration over the case's values (`ctl-in-007`)."""
    control = build("Radio", details={"outputs": case_given["outputs"]})
    actions: list[Any] = []
    errors: list[Any] = []
    for value in case_given["values"]:
        try:
            actions.append(control.command_select(value))
            errors.append(None)
        except LoxoneArgumentError as exc:
            actions.append(None)
            errors.append(exc.reason)
    return {"actions": actions, "errors": errors}


def _set_text(case_given: dict[str, Any]) -> dict[str, Any]:
    control = build("TextInput")
    return {"actions": [control.command_set_text(text) for text in case_given["values"]]}


#: ``given.op`` → the runner that answers in the shape of ``expect``.
RUNNERS: Final[dict[str, Any]] = {
    "digital_value_is_on": lambda given: {"results": [digital_value_is_on(v) for v in given["values"]]},
    "analog_value": lambda given: {"results": [analog_value(v) for v in given["values"]]},
    "timed_switch_is_on": lambda given: {"results": [timed_switch_is_on(v) for v in given["values"]]},
    "radio_options": lambda given: {
        "ids": [
            [option.number for option in radio_options({"allOff": case["all_off"], "outputs": case["outputs"]})]
            for case in given["cases"]
        ]
    },
    "command_select": _select,
    "command_set_text": _set_text,
}


def run_case(case: dict[str, Any]) -> Any:
    """Evaluate one inputs vector and answer in the shape of its ``expect``."""
    given: dict[str, Any] = case["given"]
    runner = RUNNERS.get(str(given.get("op")))
    if runner is None:
        msg = f"no runner for vector {case['id']} (op={given.get('op')!r})"
        raise AssertionError(msg)
    return runner(given)


CASES: Final[list[dict[str, Any]]] = [
    case for case in json.loads(VECTORS.read_text(encoding="utf-8"))["cases"] if str(case["id"]).startswith("ctl-in-")
]


@pytest.mark.parametrize("case", CASES, ids=[str(case["id"]) for case in CASES])
def test_vector_case(case: dict[str, Any]) -> None:
    """The vector's ``expect`` holds, byte-exact for wire strings."""
    assert run_case(case) == case["expect"]


def test_every_inputs_vector_is_executed() -> None:
    """No ``ctl-in-*`` case can be dropped, and none can pass without a runner.

    Read from the file rather than from run history, so this holds under ``-k``
    and ``-x`` selection: the ids on disk are the ids parametrised, and every
    ``op`` they carry has a runner that reaches the library.
    """
    document = json.loads(VECTORS.read_text(encoding="utf-8"))
    on_disk = [case for case in document["cases"] if str(case["id"]).startswith("ctl-in-")]
    assert on_disk, "the vector file carries no ctl-in-* cases"
    assert {str(case["id"]) for case in on_disk} == {str(case["id"]) for case in CASES}
    ops = {str(case["given"]["op"]) for case in on_disk if case["given"].get("op") is not None}
    assert sorted(ops - set(RUNNERS)) == []


# ---------------------------------------------------------------------------
# §Digital on/off — the shared decode is the decoder's contract
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, True),
        (False, False),
        (1, True),
        (0, False),
        (-1, False),
        (0.5, True),
        ("1", True),
        ("0", False),
        ("0.0", False),
        ("ON", True),
        (" off ", False),
        ("", None),
        ("junk", None),
        (None, None),
        ([], None),
        ({}, None),
    ],
)
def test_digital_decode_table(value: object, expected: object) -> None:
    """The table in §Digital on/off is this decoder's contract [S; 0/1 rows D]."""
    assert digital_value_is_on(value) is expected


@given(st.one_of(st.integers(), st.floats(allow_nan=False), st.text(), st.none(), st.booleans()))
def test_digital_decode_only_answers_three_ways(value: object) -> None:
    """A digital read is True, False or *no information* — never a guess."""
    assert digital_value_is_on(value) in (True, False, None)


def test_zero_string_is_off_not_on() -> None:
    """The historically shipped mis-read treated every non-"off" string as on."""
    assert digital_value_is_on("0") is False
    assert digital_value_is_on("0.0") is False


# ---------------------------------------------------------------------------
# §Analog values — no generic -1 marker
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (-1, -1.0),
        (-1.0, -1.0),
        (-0.5, -0.5),
        (0, 0.0),
        (" -1 ", -1.0),
        ("21.5", 21.5),
        ("1e3", 1000.0),
        (1.5, 1.5),
        (None, None),
        ("", None),
        ("   ", None),
        ("abc", None),
        (True, None),
        (False, None),
        ([1], None),
        ({"a": 1}, None),
    ],
)
def test_analog_shape_matrix(value: object, expected: float | None) -> None:
    """Every number passes, a numeric string becomes that number, junk is None (§Analog values)."""
    assert analog_value(value) == expected


def test_minus_one_is_a_reading_not_the_absence_of_one() -> None:
    """-1.0 °C is a frost reading; the generic decoder carries no marker (LC-F.10-4)."""
    assert analog_value(-1.0) == -1.0
    control = build("InfoOnlyAnalog")
    assert control.decode("value", -1.0) == -1.0
    assert control.decode("value", -12.75) == -12.75


def test_analog_widens_an_integer_to_a_float() -> None:
    """The result is a float, so an integer input widens [S]."""
    assert isinstance(analog_value(-1), float)


@given(st.one_of(st.integers(), st.floats(allow_nan=False, allow_infinity=False), st.text(), st.none()))
def test_analog_never_raises_and_only_answers_float_or_none(value: object) -> None:
    """Random payloads produce a number or *no information*, never an exception."""
    result = analog_value(value)
    assert result is None or isinstance(result, float)


# ---------------------------------------------------------------------------
# Switch / TimedSwitch / Pushbutton
# ---------------------------------------------------------------------------


def test_switch_states_and_commands() -> None:
    """``active`` and ``lockedOn`` decode digitally; commands are ``on``/``off``."""
    control = build("Switch", states=("active", "lockedOn"))
    assert control.decode("active", "0") is False
    assert control.decode("lockedOn", 1) is True
    assert control.decode("unknownState", 1) is None
    assert (control.command_on(), control.command_off()) == ("on", "off")
    assert control.typed_states.active is not None
    assert control.typed_states.locked_on is not None


def test_timed_switch_reads_the_countdown_alone() -> None:
    """0 off, -1 permanently on, anything else counting down [D §TimedSwitch 5787-5791]."""
    control = build("TimedSwitch", details={"isStairwayLs": True}, states=("deactivationDelay",))
    assert control.decode("deactivationDelay", 0) == 0.0
    assert control.decode("deactivationDelay", -1) == -1.0
    assert timed_switch_is_on(control.decode("deactivationDelay", -1)) is True
    assert timed_switch_is_on(control.decode("deactivationDelay", 0)) is False
    assert timed_switch_is_on(control.decode("deactivationDelay", 12.5)) is True
    assert timed_switch_is_on(None) is None
    assert control.is_stairway_light is True
    assert (control.command_on(), control.command_off(), control.command_pulse()) == ("on", "off", "pulse")


def test_timed_switch_comfort_and_unknown_are_distinguishable() -> None:
    """``isStairwayLs`` false is a comfort switch; absent is *not published* [D §TimedSwitch]."""
    assert build("TimedSwitch").is_stairway_light is None
    assert build("TimedSwitch", details={"isStairwayLs": False}).is_stairway_light is False


def test_pushbutton_kind_table() -> None:
    """511 scene, 71 virtual input, anything else a plain button — never "scene" [D §Pushbutton]."""
    assert build("Pushbutton", details={"type": 511}).kind is PushbuttonKind.SCENE
    assert build("Pushbutton", details={"type": 71}).kind is PushbuttonKind.VIRTUAL_INPUT
    # A numeric string is the number it spells (README §Value reading rule 4),
    # so a detail delivered as ``"511"`` is the scene button too.
    assert build("Pushbutton", details={"type": "511"}).kind is PushbuttonKind.SCENE
    for details in ({}, {"type": 0}, {"type": 12}, {"type": "scene"}, {"type": None}):
        control = build("Pushbutton", details=details)
        assert control.kind is PushbuttonKind.PUSH_BUTTON, details
    assert build("Pushbutton", details={"type": 511}).is_scene is True
    assert build("Pushbutton").is_scene is False
    control = build("Pushbutton", states=("active",))
    assert control.decode("active", 1) is True
    assert (control.command_pulse(), control.command_on(), control.command_off()) == ("pulse", "on", "off")


# ---------------------------------------------------------------------------
# Rockers, sliders, selectors
# ---------------------------------------------------------------------------


def test_rocker_command_spellings() -> None:
    """``UpOn``/``UpOff``/``DownOn``/``DownOff`` and the one-shot ``Pulse*`` [D §UpDown digital]."""
    assert updown_pulse_command(UpDownDirection.UP) == "PulseUp"
    assert updown_pulse_command(UpDownDirection.DOWN) == "PulseDown"
    assert updown_hold_command(UpDownDirection.UP) == "UpOn"
    assert updown_hold_command(UpDownDirection.UP, active=False) == "UpOff"
    assert updown_hold_command(UpDownDirection.DOWN) == "DownOn"
    assert updown_hold_command(UpDownDirection.DOWN, active=False) == "DownOff"
    control = build("UpDownDigital")
    assert control.decode("active", 1) is None  # no state is documented, none invented
    assert fields(control.typed_states) == ()  # the state holder is deliberately empty


def test_the_six_rocker_words_are_one_table_both_builders_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """The type's whole vocabulary is one table, and no builder re-spells it.

    [D §UpDown digital 5828-5848 lists exactly these six words.]  Keeping them
    in one mapping keyed by direction and action is what makes **LC-A.9-4** —
    which spelling a UI press should send — a row edit rather than a change to
    two builders.  Three halves are pinned here: the six documented words, the
    module holding no second copy of any of them, and both pinned builders
    following the table when it is swapped under them — the last one is what a
    builder that re-spelled the word from the enum would fail, since the text it
    produced would still be right.
    """
    table = inputs._UPDOWN_WORDS  # noqa: SLF001 - the point of the test is the private table itself
    assert dict(table) == {
        (UpDownDirection.UP, "activate"): "UpOn",
        (UpDownDirection.UP, "deactivate"): "UpOff",
        (UpDownDirection.UP, "pulse"): "PulseUp",
        (UpDownDirection.DOWN, "activate"): "DownOn",
        (UpDownDirection.DOWN, "deactivate"): "DownOff",
        (UpDownDirection.DOWN, "pulse"): "PulseDown",
    }
    # The module holds no second copy of any of the six words.
    source = inspect.getsource(inputs)
    words = list(table.values())
    assert len(words) == len(set(words)) == 6
    for word in words:
        assert source.count(f'"{word}"') == 1, word
    built = {
        (direction, action): word
        for direction in UpDownDirection
        for action, word in (
            ("pulse", updown_pulse_command(direction)),
            ("activate", updown_hold_command(direction)),
            ("deactivate", updown_hold_command(direction, active=False)),
        )
    }
    assert built == dict(table)

    swapped = {(direction, action): f"word-{direction.value}-{action}" for (direction, action) in table}
    monkeypatch.setattr(inputs, "_UPDOWN_WORDS", swapped)
    assert updown_hold_command(UpDownDirection.UP) == "word-up-activate"
    assert updown_hold_command(UpDownDirection.DOWN, active=False) == "word-down-deactivate"
    assert updown_pulse_command(UpDownDirection.UP) == "word-up-pulse"
    assert updown_pulse_command(UpDownDirection.DOWN) == "word-down-pulse"


@pytest.mark.parametrize("loxone_type", ["UpDownAnalog", "Slider"])
def test_setpoint_bounds_and_error_flag(loxone_type: str) -> None:
    """A value 0.0 is a position; ``error`` is the documented companion [D §Slider 5206-5210]."""
    control = build(loxone_type, details={"min": 10, "max": 90, "step": 1, "format": "%.1f"}, states=("value", "error"))
    assert control.decode("value", "0") == 0.0
    assert control.decode("error", "1") is True
    assert control.decode("error", 0) is False
    assert control.decode("nonsense", 1) is None
    assert control.typed_details.min == 10.0
    assert control.typed_details.max == 90.0
    assert control.typed_details.step == 1.0
    assert control.typed_details.format == "%.1f"


@pytest.mark.parametrize("loxone_type", ["UpDownAnalog", "Slider"])
def test_continuous_scale_clamps_to_the_reported_domain(loxone_type: str) -> None:
    """Continuous scales clamp before formatting (README §Arguments out of range)."""
    control = build(loxone_type, details={"min": 10, "max": 90})
    assert control.command_set_value(120) == "90"
    assert control.command_set_value(-5) == "10"
    assert control.command_set_value(37.5) == "37.5"
    assert control.command_set_value(0) == "10"


def test_unknown_bounds_send_the_value_unclamped() -> None:
    """A block that reports no bounds has no domain to clamp against [S]."""
    assert build("Slider").command_set_value(150) == "150"
    assert build("Slider", details={"min": 10}).command_set_value(-3) == "-3"


@pytest.mark.parametrize("loxone_type", ["UpDownAnalog", "Slider", "ValueSelector"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), True, False])
def test_number_setters_refuse_a_value_that_is_not_a_number(loxone_type: str, value: float) -> None:
    """``nan``, ``±inf`` and booleans never reach the wire, clamped or not.

    Two ways this could go wrong, both refused here: the clamp would rewrite
    ``+inf`` into whichever bound it hits and so send a setpoint nobody asked
    for, and ``nan`` compares false against every bound, so it would sail
    through a clamp and be spelled ``nan`` into the action segment.  README
    §Value reading rule 3 calls a non-finite number *no information*, and
    rule 2 says a boolean is not a number — the wire must not see ``True``
    (finding L-M13).  The word is ``argument_out_of_range``
    (§Arguments out of range), and the refusal is the shared argument check —
    here with bounds reported, below with none, and in the formatter itself
    for any builder that skips the clamp.
    """
    bounded = build(loxone_type, details={"min": 10, "max": 90})
    unbounded = build(loxone_type)
    for control in (bounded, unbounded):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            control.command_set_value(value)
        assert excinfo.value.reason == "argument_out_of_range"
        expected = (
            f"a boolean is not a command number: {value!r}"
            if isinstance(value, bool)
            else f"{value!r} is not a finite number"
        )
        assert excinfo.value.args[0] == expected


def test_value_selector_range_arrives_as_states() -> None:
    """Details carry only ``increaseOnly``/``format``; min/max/step are *states* [D §ValueSelector]."""
    control = build("ValueSelector", states=("min", "max", "step", "value"), details={"increaseOnly": True})
    assert control.typed_states.min is not None
    assert control.typed_states.max is not None
    assert control.typed_details.increase_only is True
    assert control.decode("min", "5") == 5.0
    assert control.decode("nonsense", "5") is None
    assert control.command_set_value(-7) == "-7"  # no details domain → no clamp


# ---------------------------------------------------------------------------
# Radio
# ---------------------------------------------------------------------------


def test_radio_all_off_choice_exists_only_with_a_label() -> None:
    """An empty ``allOff`` means the choice does not exist; no label is invented [D §Radio 4857-4859]."""
    outputs = {"1": "a", "2": "b", "5": "c"}
    assert radio_options({"allOff": "", "outputs": outputs}) == (
        RadioOption(number=1, label="a"),
        RadioOption(number=2, label="b"),
        RadioOption(number=5, label="c"),
    )
    with_none = radio_options({"allOff": "None", "outputs": outputs})
    assert [option.number for option in with_none] == [0, 1, 2, 5]
    assert with_none[0].label == "None"
    assert radio_options({}) == ()


def test_radio_zero_is_a_selection_state_not_absence() -> None:
    """``activeOutput`` 0 means nothing selected; ``reset`` is the way there [D §Radio 4864-4876]."""
    control = build("Radio", details={"allOff": "None", "outputs": {"1": "a"}}, states=("activeOutput",))
    assert control.decode("activeOutput", 0) == 0
    assert control.decode("activeOutput", "2") == 2
    assert control.decode("activeOutput", "junk") is None
    assert control.command_select(0) == "reset"
    assert control.command_select(1) == "1"
    assert control.command_reset() == "reset"
    assert (control.command_next(), control.command_prev()) == ("next", "prev")


def test_radio_refuses_an_output_it_does_not_offer() -> None:
    """Output ids are an enumeration: a typo never reaches the wire (`ctl-in-007`)."""
    control = build("Radio", details={"outputs": {"1": "a", "2": "b"}})
    with pytest.raises(LoxoneArgumentError) as excinfo:
        control.command_select(4)
    assert excinfo.value.reason == "argument_out_of_range"


def test_radio_select_refuses_a_boolean_that_would_compare_equal_to_an_id() -> None:
    """A flag is not an output id, even though ``True == 1`` and ``False == 0``.

    Left unchecked, ``command_select(True)`` would activate output 1 and
    ``command_select(False)`` would answer ``reset`` — two selections a caller
    never asked for, and neither is an id the block offers.
    """
    control = build("Radio", details={"allOff": "None", "outputs": {"1": "a", "2": "b"}})
    for flag in (True, False):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            control.command_select(flag)
        assert excinfo.value.reason == "argument_out_of_range"
    assert control.command_select(1) == "1"  # the id next to the refused flag still works


def test_radio_options_are_built_from_the_detail_output_map() -> None:
    """``options`` is the published ``outputs`` map, spelled with the all-off row.

    The block's ``typed_details.outputs`` is the one read of
    ``details.outputs``; the selectable list is that map plus the id 0 row the
    ``allOff`` label offers, in ascending id order, gaps kept [D §Radio
    4857-4862].
    """
    details = {"allOff": "None", "outputs": {"5": "c", "1": "a", "2": 7, "junk": "d"}}
    control = build("Radio", details=details)
    published = dict(control.typed_details.outputs)
    assert published == {1: "a", 5: "c"}
    assert [(option.number, option.label) for option in control.options] == [
        (0, "None"),
        *[(number, published[number]) for number in sorted(published)],
    ]
    assert [option.number for option in radio_options({"outputs": details["outputs"]})] == [1, 5]


def test_radio_details_skip_output_entries_that_are_not_usable() -> None:
    """A non-numeric id key or a non-string label is not a choice [S]."""
    control = build("Radio", details={"outputs": {"1": "a", "x": "b", "2": 7}})
    assert dict(control.typed_details.outputs) == {1: "a"}


# ---------------------------------------------------------------------------
# TextInput (§TextInput, LC-A.9-5)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a/b", "a%2Fb"),
        ("100% sure", "100%25 sure"),
        ("q?x#y", "q%3Fx%23y"),
        ("SET(Ap;Fav;4)", "SET(Ap;Fav;4)"),
        ("Küche 21°C", "Küche 21°C"),
        ("", ""),
        ("plain text", "plain text"),
    ],
)
def test_text_escape_set(text: str, expected: str) -> None:
    """Exactly ``%``, ``/``, ``?`` and ``#`` are escaped, the percent first [I — LC-A.9-5]."""
    assert text_input_command(text) == expected


@given(st.text(max_size=60))
def test_escaped_text_carries_no_raw_path_character(text: str) -> None:
    """The builder's output is the final action segment: no bare ``/``, ``?`` or ``#``.

    Escaping ``%`` first is what makes the segment invertible, so the inverse here
    undoes the four escapes in the reverse order (``hypothesis`` found this by
    feeding ``%2F`` through the wrong order and getting ``/`` back).
    """
    segment = text_input_command(text)
    for character in "/?#":
        assert character not in segment
    unescaped = segment.replace("%23", "#").replace("%3F", "?").replace("%2F", "/").replace("%25", "%")
    assert unescaped == text


def test_text_state_passes_text_and_length_is_not_truncated() -> None:
    """No library-side truncation: a display cap is another client's choice [X]."""
    control = build("TextInput", details={"maxLength": 3, "retain": True}, states=("text",))
    long_text = "way beyond three"
    assert control.command_set_text(long_text) == long_text
    assert control.decode("text", "") == ""  # a cleared input is a value
    assert control.decode("text", 5) is None
    assert control.decode("other", "x") is None
    assert control.typed_details.max_length == 3
    assert control.typed_details.retain is True
    assert build("TextInput").typed_details.max_length is None


def test_clearing_a_text_input_sends_the_empty_segment() -> None:
    """An empty text is a legitimate value; its command is the empty segment.

    README §Command construction says ``""`` is itself a sendable segment and
    §Value reading rule 1 says the empty string is a value, so the clear
    travels as ``Command(action="")`` — a typed ``Command``, never the bare
    ``ValueError`` the old contract check raised. That the *firmware* accepts
    the trailing-slash route is [I] and **open**: live check **LC-A.9-9**
    answers it, and this test proves the construction only.
    """
    control = build("TextInput")
    action = control.command_set_text("")
    assert action == ""
    assert Command(uuid=control.uuid_action, action=action).action == ""


# ---------------------------------------------------------------------------
# InfoOnly* / TextState
# ---------------------------------------------------------------------------


def test_info_only_display_pairs_and_format() -> None:
    """``text.on``/``text.off`` and ``format`` are display data, not control flow."""
    digital = build("InfoOnlyDigital", details={"text": {"on": "Open", "off": "Closed"}}, states=("active",))
    assert digital.typed_details.on_text == "Open"
    assert digital.typed_details.off_text == "Closed"
    assert digital.decode("active", "1") is True
    assert build("InfoOnlyDigital").typed_details.on_text is None
    assert build("InfoOnlyAnalog", details={"format": "%.1f °C"}).typed_details.format == "%.1f °C"
    assert build("InfoOnlyText", details={"format": "%s"}).typed_details.format == "%s"
    assert build("InfoOnlyText").decode("text", "Küche") == "Küche"
    assert build("InfoOnlyText").decode("text", None) is None


@pytest.mark.parametrize(
    ("details", "category", "expected"),
    [
        ({"text": {"on": "Open", "off": "Closed"}}, None, DigitalKind.OPENING),
        ({"text": {"on": "Door open", "off": "Door closed"}}, None, DigitalKind.DOOR),
        ({"text": {"on": "Window open", "off": "Window closed"}}, None, DigitalKind.WINDOW),
        ({"text": {"on": "Motion", "off": "No motion"}}, None, DigitalKind.MOTION),
        ({"text": {"on": "Smoke", "off": "No smoke"}}, None, DigitalKind.SMOKE),
        ({}, "Windows", DigitalKind.WINDOW),
        ({}, "Motion detection", DigitalKind.MOTION),
        # The block's own display pair is the nearer fact, so it wins over the
        # category name when both are there.
        ({"text": {"on": "Open", "off": "Closed"}}, "Garage door", DigitalKind.OPENING),
        ({"text": {"on": "Door open", "off": "Door closed"}}, "Windows", DigitalKind.DOOR),
        # Review m22: a phrase is a whole word (optionally English-plural),
        # never a substring — three synthetic false reads from the review
        # (not observed deliveries) that would drive the HA device class
        # wrongly.
        ({"text": {"on": "Wetter gut", "off": "Wetter schlecht"}}, None, None),
        ({"text": {"on": "Gast da", "off": "Gast weg"}}, None, None),
        ({"text": {"on": "Outdoor lights", "off": "Outdoor lights off"}}, None, None),
        ({}, "Gastring", None),
        ({}, "something else", None),
        ({}, None, None),
    ],
)
def test_digital_kind_table_is_data(
    details: dict[str, Any], category: str | None, expected: DigitalKind | None
) -> None:
    """Best-effort English table; every unknown phrase yields *no kind* (LC-A.9-6)."""
    assert infer_digital_kind(details, category) is expected


def test_infer_kind_uses_the_block_category_unless_overridden() -> None:
    """`category` overrides the block's own name; with nothing to match, *no kind*."""
    paired = build("InfoOnlyDigital", details={"text": {"on": "Open", "off": "Closed"}})
    assert paired.infer_kind() is DigitalKind.OPENING  # the pair alone already decides
    assert paired.infer_kind("Windows") is DigitalKind.OPENING  # and it beats the category
    bare = build("InfoOnlyDigital")
    assert bare.infer_kind() is None  # no texts, no category: unknown, never a guess
    assert bare.infer_kind("Windows") is DigitalKind.WINDOW


@pytest.mark.parametrize("details", [None, "junk", 7, ["on", "off"]])
def test_infer_kind_survives_details_that_are_not_an_object(details: Any) -> None:
    """The on/off texts live in a dict; anything else is simply no text to match.

    The same holds for the TextState icon: a ``displayText`` that is a list (a
    field-shape deviation) reads as no icon, not as a crash.
    """
    assert infer_digital_kind(details, None) is None
    assert infer_digital_kind(details, "Windows") is DigitalKind.WINDOW  # the category still stands
    assert dict(text_state_icon_and_color(details)) == {}  # a non-object icon text is empty


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('{"icon": "door", "color": "#ff0000"}', {"icon": "door", "color": "#ff0000"}),
        ("", {}),
        ("not json", {}),
        ("[1,2]", {}),
        ('{"icon": 5}', {}),
        (None, {}),
    ],
)
def test_text_state_icon_descriptor_is_never_an_error(raw: object, expected: dict[str, str]) -> None:
    """Absent or malformed → the empty mapping [D §TextState 5748-5757, LC-A.9-7]."""
    assert dict(text_state_icon_and_color(raw)) == expected


def test_text_state_states_and_decode() -> None:
    """``textAndIcon`` → text; ``iconAndColor`` → the mapping."""
    control = build("TextState", states=("textAndIcon", "iconAndColor"))
    assert control.decode("textAndIcon", "Warm") == "Warm"
    assert control.decode("textAndIcon", 5) is None
    assert dict(control.decode("iconAndColor", '{"icon": "sun", "color": "#00ff00"}')) == {
        "icon": "sun",
        "color": "#00ff00",
    }
    assert control.decode("unknown", 1) is None
    assert control.typed_states.icon_and_color is not None


# ---------------------------------------------------------------------------
# The decode contract: hostile bytes never raise
# ---------------------------------------------------------------------------


@given(
    state=st.text(max_size=12), raw=st.one_of(st.binary(max_size=16), st.text(max_size=16), st.none(), st.integers())
)
def test_every_family_decodes_without_raising(state: str, raw: object) -> None:
    """A decoder returns a value or *no information*; raising is a defect (README rule 3)."""
    allowed = (bool, int, float, str, Mapping)
    for loxone_type in (
        "Switch",
        "TimedSwitch",
        "Pushbutton",
        "UpDownDigital",
        "UpDownAnalog",
        "Slider",
        "ValueSelector",
        "Radio",
        "TextInput",
        "InfoOnlyAnalog",
        "InfoOnlyDigital",
        "InfoOnlyText",
        "TextState",
    ):
        result = build(loxone_type).decode(state, raw)
        assert result is None or isinstance(result, allowed), (loxone_type, state, raw, result)


def test_the_inputs_family_is_registered_under_its_wire_names() -> None:
    """``TYPES`` is what the registry reads; the names are the wire spellings."""
    registered = {klass.loxone_type for klass in inputs.TYPES}
    assert registered == set(ALL_INPUT_TYPES)


ALL_INPUT_TYPES: Final[tuple[str, ...]] = (
    "Switch",
    "TimedSwitch",
    "Pushbutton",
    "UpDownDigital",
    "UpDownAnalog",
    "Slider",
    "ValueSelector",
    "Radio",
    "TextInput",
    "InfoOnlyAnalog",
    "InfoOnlyDigital",
    "InfoOnlyText",
    "TextState",
)


@pytest.mark.parametrize("loxone_type", ALL_INPUT_TYPES)
def test_every_family_publishes_its_typed_state_and_detail_holders(loxone_type: str) -> None:
    """Each family names its own states and details; a field the block lacks is ``None``.

    An empty holder is not a missing feature: ``UpDownDigital`` and ``TextState``
    have no documented details, so their details holder carries no fields at all.
    """
    control = build(loxone_type, states=("value", "active", "text"))
    states = control.typed_states
    details = control.typed_details
    assert states is not None
    assert details is not None
    for field in fields(states):
        if field.name in {"value", "active", "text"}:
            assert getattr(states, field.name) is not None
        else:
            assert getattr(states, field.name) is None
    if loxone_type in {"UpDownDigital", "TextState"}:
        assert fields(details) == ()


def test_rocker_class_commands_take_the_direction_argument() -> None:
    """The class builders forward to the named helpers, direction included."""
    control = build("UpDownDigital")
    assert control.command_pulse(UpDownDirection.UP) == "PulseUp"
    assert control.command_hold(UpDownDirection.DOWN, active=False) == "DownOff"


def test_radio_options_property_matches_the_module_helper() -> None:
    """The block's ``options`` property is the shared builder over its own details."""
    details = {"allOff": "None", "outputs": {"2": "b", "1": "a"}}
    control = build("Radio", details=details)
    assert control.options == radio_options(details)
    assert [option.number for option in control.options] == [0, 1, 2]


def test_radio_options_drop_entries_that_are_not_number_to_label() -> None:
    """A key that is not a whole number, or a label that is not text, is not an option."""
    details = {"outputs": {"1.5": "fraction", "2": 7, "3": "ok", "junk": "text"}}
    assert [option.number for option in radio_options(details)] == [3]


def test_number_and_text_decoders_agree_on_a_shared_reading() -> None:
    """The same wire text reads the same number through both entry points [S]."""
    for raw in ["21.5", " 21.5 ", 21.5]:
        shared = analog_value(raw)
        assert shared == build("Slider").decode("value", raw)
        assert shared is not None
        assert build("UpDownAnalog").decode("value", raw) is not None
    assert isinstance(build("TextInput").decode("text", "21.5"), str)


def test_radio_refusals_name_the_control_by_uuid_never_by_its_project_name() -> None:
    """Neither refusal message carries the project-chosen control name.

    A ``LoxoneArgumentError`` ends up in logs and issue reports; the control
    name is SR-7.5 project text, so both branches of ``command_select`` name
    the control by its ``uuid_action`` instead.
    """
    project_name = "PROJECT-NAME-SENTINEL"
    entry = make_control("Radio", name=project_name, details={"outputs": {"1": "a", "2": "b"}})
    control: Any = parse_structure({"controls": {"c1": entry}}).controls["c1"]
    assert control.name == project_name  # the sentinel really is the control's name
    for refused in (True, 4):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            control.command_select(refused)
        assert project_name not in str(excinfo.value), refused
        assert all(project_name not in str(arg) for arg in excinfo.value.args), refused
        assert control.uuid_action in str(excinfo.value), refused
