"""Input/sensor semantics helpers and command builders (WP-A.9).

Literals ported from the fork's tests (``tests/test_lights.py``,
``tests/test_select_mapping.py``, ``tests/test_value_selector.py``,
``tests/test_text_state.py``, ``tests/test_digital_device_class.py``,
``tests/test_wp73_entity_state.py``) — literals only, not the HA harness.
Unverified hardware semantics name their live check (skill
``loxone-protocol`` rule 4).
"""

from __future__ import annotations

import pytest

from aioloxone.controls.inputs import (
    MAX_TEXT_STATE_LENGTH,
    DigitalKind,
    InfoOnlyAnalog,
    InfoOnlyDigital,
    InfoOnlyText,
    Pushbutton,
    PushbuttonKind,
    Radio,
    RadioOption,
    Slider,
    Switch,
    TextInput,
    TextState,
    TimedSwitch,
    UpDownAnalog,
    UpDownDigital,
    UpDownDirection,
    ValueSelector,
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

# ---------------------------------------------------------------------------
# digital value decoding ([O/I] fork binary_sensor.py:95)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, True),
        (False, False),
        (1, True),
        (1.0, True),
        (0, False),
        (0.0, False),
        (0.5, True),  # a smoke level of 0.5 is an alarm [O]
        (2, True),
        (-1, False),
        ("0", False),  # the shared upstream bug read "0" as on [X]
        ("0.0", False),
        ("1", True),
        ("2.5", True),
        ("on", True),
        ("OFF", False),
        (" On ", True),
        ("", None),  # empty string: no information
        ("moving", None),  # not a digital value
        (None, None),
        ([1], None),
    ],
)
def test_digital_value_is_on(value: object, expected: bool | None) -> None:  # noqa: FBT001 - pytest parametrisation
    assert digital_value_is_on(value) is expected


# ---------------------------------------------------------------------------
# digital kind inference ([I], LC-A.9-6)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("details", "category", "expected"),
    [
        ({"text": {"on": "Open", "off": "Closed"}}, None, DigitalKind.OPENING),
        ({"text": {"on": "Offen", "off": "Zugefallen"}}, None, DigitalKind.OPENING),
        ({"text": {"on": "Tür offen", "off": "Tür zu"}}, None, DigitalKind.DOOR),
        ({"text": {"on": "Fenster offen", "off": "Fenster zu"}}, None, DigitalKind.WINDOW),
        ({"text": {"on": "Bewegung erkannt", "off": "keine Bewegung"}}, None, DigitalKind.MOTION),
        ({"text": {"on": "Bewegung", "off": "ruhig"}}, None, DigitalKind.MOTION),
        ({"text": {"on": "Rauch", "off": "OK"}}, "Wohnzimmer", DigitalKind.SMOKE),
        ({"text": {"on": "Water Leak", "off": "dry"}}, None, DigitalKind.MOISTURE),
        # text wins over the category name
        ({"text": {"on": "Open", "off": "Closed"}}, "Garden Door", DigitalKind.OPENING),
        # no usable text -> category substring (EN/DE)
        ({}, "Garden Door", DigitalKind.DOOR),
        ({}, "Fenster Bad", DigitalKind.WINDOW),
        ({}, "Energy Meter", DigitalKind.POWER),
        ({}, None, None),
        ({"text": {"on": "On", "off": "Off"}}, "unknown category", None),
        ({"text": "not a mapping"}, "Smoke", DigitalKind.SMOKE),
        (None, None, None),
        (None, "Motion", DigitalKind.MOTION),
    ],
)
def test_infer_digital_kind(details: object, category: object, expected: DigitalKind | None) -> None:
    """unverified (LC-A.9-6)"""
    assert infer_digital_kind(details, category) == expected  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# analog value / text helpers
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (-1, None),  # the ERROR_VALUE sentinel [O fork]
        (-1.0, None),
        (25, 25),
        (-2, -2),  # only exactly -1 is the sentinel
        (True, True),  # bool passes through (it is not read as a number)
        ("text", "text"),
    ],
)
def test_analog_value(value: object, expected: object) -> None:
    assert analog_value(value) == expected


@pytest.mark.parametrize(
    "raw",
    ['{"icon": "Icons/x.svg", "color": "#45864A"}', {"icon": "Icons/x.svg", "color": "#45864A"}],
)
def test_text_state_icon_and_color(raw: object) -> None:
    """unverified (LC-A.9-7)"""
    assert text_state_icon_and_color(raw) == {"icon": "Icons/x.svg", "color": "#45864A"}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('{"icon": "  Icons/x.svg  "}', {"icon": "Icons/x.svg"}),  # stripped
        ('{"icon": "", "color": "#000"}', {"color": "#000"}),  # blank dropped
        ('{"icon": 5}', {}),  # non-string dropped
        ("not json", {}),
        (None, {}),
        (42, {}),
        ({}, {}),
    ],
)
def test_text_state_icon_and_color_degrades(raw: object, expected: dict[str, str]) -> None:
    assert text_state_icon_and_color(raw) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("SET(Ap;Fav;4)", "SET(Ap;Fav;4)"),  # raw through the path [I, LC-A-9-5]
        ("Küche 21°C", "Küche 21°C"),  # non-ASCII stays raw
        ("a/b%c", "a%2Fb%25c"),  # % first, so %2F cannot pass for an escape
        ("%2F", "%252F"),
        ("q?#x", "q%3F%23x"),
        ("plain text (1), it's fine", "plain text (1), it's fine"),
        ("", ""),
    ],
)
def test_text_input_command(value: str, expected: str) -> None:
    """unverified (LC-A.9-5)"""
    assert text_input_command(value) == expected


# ---------------------------------------------------------------------------
# radio options
# ---------------------------------------------------------------------------


def test_radio_options_full() -> None:
    details = {"allOff": "Uit", "outputs": {"3": "High", "1": "Low", "2": "Medium"}}
    assert radio_options(details) == (
        RadioOption(number=0, label="Uit"),
        RadioOption(number=1, label="Low"),
        RadioOption(number=2, label="Medium"),
        RadioOption(number=3, label="High"),
    )


def test_radio_options_without_all_off() -> None:
    # [D] Radio Details: an empty allOff string means "not an option" — the
    # fork still offered a default label here; the document wins.
    assert radio_options({"allOff": "", "outputs": {"1": "A"}}) == (RadioOption(number=1, label="A"),)
    assert radio_options({"outputs": {"1": "A"}}) == (RadioOption(number=1, label="A"),)


def test_radio_options_gaps_duplicates_and_garbage() -> None:
    details = {"outputs": {"5": "B", "1": "A", "2": "A", "x": "bad", "3": 5}}
    assert radio_options(details) == (
        RadioOption(number=1, label="A"),
        RadioOption(number=2, label="A (2)"),
        RadioOption(number=5, label="B"),
    )
    assert radio_options({}) == ()
    assert radio_options(None) == ()  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# rocker / timed switch helpers
# ---------------------------------------------------------------------------


def test_updown_commands() -> None:
    assert updown_pulse_command(UpDownDirection.UP) == "PulseUp"  # [D]
    assert updown_pulse_command(UpDownDirection.DOWN) == "PulseDown"
    assert updown_hold_command(UpDownDirection.UP) == "UpOn"  # [D]; fork F#18
    assert updown_hold_command(UpDownDirection.UP, active=False) == "UpOff"
    assert updown_hold_command(UpDownDirection.DOWN) == "DownOn"
    assert updown_hold_command(UpDownDirection.DOWN, active=False) == "DownOff"


@pytest.mark.parametrize(
    ("delay", "expected"),
    [(None, None), (0, False), (0.0, False), (-1, True), (12.5, True)],
)
def test_timed_switch_is_on(delay: float | None, expected: bool | None) -> None:  # noqa: FBT001 - pytest parametrisation
    """[D] TimedSwitch: 0 = off, -1 = permanently on, else counting."""
    assert timed_switch_is_on(delay) is expected


# ---------------------------------------------------------------------------
# control classes: decode + command builders (exact strings)
# ---------------------------------------------------------------------------


def test_switch() -> None:
    switch = Switch(uuid="u1", states={"active": "s1", "lockedOn": "s2"})
    assert switch.decode("active", 1) is True
    assert switch.decode("active", "0") is False
    assert switch.decode("active", None) is None  # unknown until first value (PS-02)
    assert switch.decode("lockedOn", 1.0) is True
    assert switch.decode("nonsense", 1) is None
    assert switch.command_on() == "on"
    assert switch.command_off() == "off"


def test_timed_switch() -> None:
    timed = TimedSwitch(uuid="u", states={"deactivationDelay": "s1"}, details={"isStairwayLs": True})
    assert timed.decode("deactivationDelay", "30") == 30.0
    assert timed.decode("deactivationDelayTotal", "x") is None
    assert timed.is_stairway_light is True
    assert timed.command_on() == "on"
    assert timed.command_off() == "off"
    assert timed.command_pulse() == "pulse"
    assert TimedSwitch(uuid="u").is_stairway_light is None


def test_pushbutton() -> None:
    button = Pushbutton(uuid="u", details={"type": 511})
    assert button.kind is PushbuttonKind.SCENE
    assert button.is_scene is True
    assert Pushbutton(uuid="u").kind is PushbuttonKind.PUSH_BUTTON
    assert Pushbutton(uuid="u", details={"type": "71"}).kind is PushbuttonKind.VIRTUAL_INPUT
    assert Pushbutton(uuid="u", details={"type": 999}).kind is PushbuttonKind.PUSH_BUTTON
    assert button.decode("active", 1.0) is True
    assert button.decode("active", 0.0) is False
    assert button.command_pulse() == "pulse"
    assert button.command_on() == "on"
    assert button.command_off() == "off"


def test_updown_digital() -> None:
    rocker = UpDownDigital(uuid="u")
    assert rocker.typed_states == rocker.typed_states.__class__()
    assert rocker.decode("whatever", 1) is None  # no documented state streams [D]
    assert rocker.command_pulse(UpDownDirection.UP) == "PulseUp"
    assert rocker.command_hold(UpDownDirection.DOWN) == "DownOn"


def test_updown_analog_and_slider() -> None:
    rocker = UpDownAnalog(uuid="u", details={"min": 0.0, "max": 100.0, "step": 10.0}, states={"value": "v"})
    assert rocker.typed_details.min == 0.0
    assert rocker.typed_details.step == 10.0
    assert rocker.decode("value", "55") == 55.0
    assert rocker.decode("value", "x") is None
    assert rocker.decode("error", 1) is True
    assert rocker.decode("error", 0) is False
    assert rocker.command_set_value(55.0) == "55"
    assert rocker.command_set_value(52.5) == "52.5"
    slider = Slider(uuid="u", details={"min": 0, "max": 100, "step": 10})
    assert slider.decode("value", 40) == 40.0
    assert slider.typed_details.max == 100.0
    assert Slider(uuid="u").typed_details.min is None  # fork treated this as fatal; we stay tolerant
    assert slider.command_set_value(40) == "40"


def test_value_selector() -> None:
    selector = ValueSelector(
        uuid="u", details={"increaseOnly": True, "format": "%.0f"}, states={"min": "m", "value": "v"}
    )
    assert selector.typed_details.increase_only is True
    assert selector.typed_states.min == "m"
    assert selector.decode("min", "0") == 0.0
    assert selector.decode("step", True) is None  # noqa: FBT003 - bool positional is the point: not a step
    assert selector.decode("unknown", 5) is None
    assert selector.command_set_value(75) == "75"


def test_radio() -> None:
    radio = Radio(uuid="u", details={"allOff": "Uit", "outputs": {"1": "Low"}}, states={"activeOutput": "ao"})
    assert radio.decode("activeOutput", "2") == 2
    assert radio.decode("activeOutput", 0) == 0
    assert radio.decode("activeOutput", "x") is None
    assert radio.options == radio_options(radio.details)
    assert radio.command_select(3) == "3"  # [D] bare id, compared against the io() command part
    assert radio.command_reset() == "reset"
    assert radio.command_next() == "next"
    assert radio.command_prev() == "prev"


def test_text_input() -> None:
    text_input = TextInput(uuid="u", details={"maxLength": 20, "retain": False}, states={"text": "t"})
    assert text_input.typed_details.max_length == 20
    assert text_input.typed_details.retain is False
    assert text_input.decode("text", "Küche") == "Küche"
    assert text_input.decode("text", 5) is None
    assert text_input.command_set_text("SET(Ap;Fav;4)") == "SET(Ap;Fav;4)"


def test_info_only_sensors() -> None:
    analog = InfoOnlyAnalog(uuid="u", details={"format": "%.1f °C"}, states={"value": "v"})
    assert analog.decode("value", 21.5) == 21.5
    assert analog.decode("value", -1) is None
    assert analog.typed_details.format == "%.1f °C"
    digital = InfoOnlyDigital(uuid="u", details={"text": {"on": "Open", "off": "Closed"}}, states={"active": "a"})
    assert digital.decode("active", "0") is False
    assert digital.decode("active", "on") is True
    assert digital.infer_kind() is DigitalKind.OPENING
    assert digital.infer_kind("Energie") is DigitalKind.OPENING  # text wins
    assert InfoOnlyDigital(uuid="u").infer_kind("Garden Door") is DigitalKind.DOOR
    assert digital.typed_details.on_text == "Open"
    assert digital.typed_details.off_text == "Closed"
    assert InfoOnlyDigital(uuid="u").typed_details.on_text is None
    text_sensor = InfoOnlyText(uuid="u", states={"text": "t"})
    assert text_sensor.decode("text", "hello") == "hello"
    assert text_sensor.decode("text", None) is None
    assert MAX_TEXT_STATE_LENGTH == 255


def test_text_state() -> None:
    state = TextState(uuid="u", states={"textAndIcon": "ti", "iconAndColor": "ic"})
    assert state.decode("textAndIcon", "Heizung an") == "Heizung an"
    assert state.decode("iconAndColor", '{"icon": "i", "color": "#fff"}') == {"icon": "i", "color": "#fff"}
    assert state.decode("iconAndColor", "junk") == {}
    assert state.decode("unknown", "x") is None
    typed = state.typed_states
    assert typed.text_and_icon == "ti"
    assert typed.icon_and_color == "ic"


# ---------------------------------------------------------------------------
# class-level paths: typed mapping, unknown state names, defaults
# ---------------------------------------------------------------------------


def test_typed_mapping_defaults() -> None:
    assert Switch(uuid="u").typed_details.__class__.__name__ == "SwitchDetails"
    assert Switch(uuid="u").typed_states.active is None
    assert Pushbutton(uuid="u", states={"active": "a"}).typed_states.active == "a"
    assert UpDownDigital(uuid="u").typed_details.__class__.__name__ == "UpDownDigitalDetails"
    assert TextInput(uuid="u", states={"text": "t"}).typed_states.text == "t"
    assert TextState(uuid="u").typed_details.__class__.__name__ == "TextStateDetails"
    assert InfoOnlyText(uuid="u", details={"format": "%.0f"}).typed_details.format == "%.0f"
    assert InfoOnlyText(uuid="u").typed_details.format is None


def test_decode_unknown_state_names() -> None:
    assert Switch(uuid="u").decode("bogus", 1) is None
    assert TimedSwitch(uuid="u").decode("bogus", 1) is None
    assert Pushbutton(uuid="u").decode("bogus", 1) is None
    assert UpDownAnalog(uuid="u").decode("bogus", 1) is None
    assert Slider(uuid="u").decode("bogus", 1) is None
    assert ValueSelector(uuid="u").decode("bogus", 1) is None
    assert Radio(uuid="u").decode("bogus", 1) is None
    assert TextInput(uuid="u").decode("bogus", "x") is None
    assert InfoOnlyAnalog(uuid="u").decode("bogus", 1) is None
    assert InfoOnlyDigital(uuid="u").decode("bogus", 1) is None
    assert InfoOnlyText(uuid="u").decode("bogus", "x") is None
    assert TextState(uuid="u").decode("bogus", "x") is None


def test_slider_error_stream() -> None:
    slider = Slider(uuid="u", states={"value": "v", "error": "e"})
    assert slider.decode("error", 1.0) is True  # "indicates an invalid value" [D/I]
    assert slider.decode("error", 0.0) is False
    assert slider.decode("value", "12.5") == 12.5


def test_value_selector_typed_details() -> None:
    vs = ValueSelector(uuid="u", details={"increaseOnly": True, "format": "%.1f"})
    assert vs.typed_details.increase_only is True
    assert vs.typed_details.format == "%.1f"
    assert ValueSelector(uuid="u").typed_details.increase_only is False  # default [D]


def test_radio_typed_details_and_options() -> None:
    radio = Radio(uuid="u", details={"allOff": "Aus", "outputs": {"2": "B", "1": "A", "x": "bad"}})
    typed = radio.typed_details
    assert typed.all_off == "Aus"
    assert typed.outputs == {1: "A", 2: "B"}  # int keys, junk skipped [D]
    assert [o.number for o in radio.options] == [0, 1, 2]  # [D allOff non-empty]
    empty = Radio(uuid="u", details={"allOff": "", "outputs": "junk"})
    assert empty.typed_details.all_off is None
    assert dict(empty.typed_details.outputs) == {}
    assert radio_options({"outputs": {1: "A"}}) == (RadioOption(number=1, label="A"),)


def test_infer_digital_kind_non_string_labels() -> None:
    assert infer_digital_kind({"text": {"on": 5, "off": None}}, "unrelated") is None  # junk labels
    assert infer_digital_kind(None, None) is None
