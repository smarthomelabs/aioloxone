"""Structure mapping for WP-A.9 types: right class, right state uuids.

Parses A.8's synthetic fork fixture and the WP-A.9 overlay
(``tests/fixtures/controls/A.9.json``) and asserts every lighting/input
control becomes the registered class with the documented state uuids,
missing optional states are ``None`` (never ``KeyError``), and unknown
sub-control types stay plain ``Control`` instances [policy R4 §3.8].
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from aioloxone.controls import CONTROL_TYPES
from aioloxone.controls.inputs import (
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
    ValueSelector,
)
from aioloxone.controls.lighting import (
    CentralControlRef,
    CentralLightController,
    ColorPickerV2,
    Dimmer,
    EIBDimmer,
    LightControllerSwitch,
    LightControllerV2,
    LightsceneRGB,
    PickerType,
)
from aioloxone.structure import Control, Structure, parse_structure

# ---------------------------------------------------------------------------
# registry surface
# ---------------------------------------------------------------------------

REGISTERED = {
    "LightControllerV2": LightControllerV2,
    "Dimmer": Dimmer,
    "EIBDimmer": EIBDimmer,
    "ColorPickerV2": ColorPickerV2,
    "LightsceneRGB": LightsceneRGB,
    "CentralLightController": CentralLightController,
    "Switch": Switch,
    "TimedSwitch": TimedSwitch,
    "Pushbutton": Pushbutton,
    "UpDownDigital": UpDownDigital,
    "UpDownAnalog": UpDownAnalog,
    "Slider": Slider,
    "ValueSelector": ValueSelector,
    "Radio": Radio,
    "TextInput": TextInput,
    "InfoOnlyAnalog": InfoOnlyAnalog,
    "InfoOnlyDigital": InfoOnlyDigital,
    "InfoOnlyText": InfoOnlyText,
    "TextState": TextState,
}


def test_a9_types_registered() -> None:
    from aioloxone.controls.inputs import UpDownAnalog

    expected = {**REGISTERED, "UpDownAnalog": UpDownAnalog}
    for name, cls in expected.items():
        assert CONTROL_TYPES[name] is cls
    # the LCV2 circuit alias must not shadow the Switch registration
    assert issubclass(LightControllerSwitch, Switch)
    assert "LightControllerSwitch" not in CONTROL_TYPES


def test_importing_controls_first_works() -> None:
    """``aioloxone.controls`` must be importable before ``aioloxone.structure``.

    Regression (WP-A.9): the area modules subclass ``Control`` at import
    time, so a module-level ``from aioloxone.controls import CONTROL_TYPES``
    in ``structure/parse.py`` deadlocks the controls-first import order —
    every area package (A.9-A.12) hits it in a fresh interpreter.
    """
    code = (
        "import aioloxone.controls as c;"
        "assert c.CONTROL_TYPES['Switch'].__module__ == 'aioloxone.controls.inputs';"
        "from aioloxone.structure import parse_structure;"
        "s = parse_structure({'controls': {'u1': {'type': 'Switch', 'states': {}}}});"
        "assert type(s.controls['u1']).__name__ == 'Switch'"
    )
    subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, timeout=120)


# ---------------------------------------------------------------------------
# the fork fixture
# ---------------------------------------------------------------------------


def _by_name(structure: Structure, name: str) -> Control:
    return next(control for control in structure.all_controls.values() if control.name == name)


def test_lighting_types_map_to_classes(fork_structure: Structure) -> None:
    for name, cls in [
        ("Living Light Controller", LightControllerV2),
        ("Kitchen Light Controller", LightControllerV2),
        ("Standalone Dimmer", Dimmer),
        ("EIB Dimmer", EIBDimmer),
        ("Parlour RGB Picker", ColorPickerV2),
        ("Cinema Light 1", LightsceneRGB),
        ("LCV2 Dimmer", Dimmer),
        ("LCV2 Switch", Switch),
        ("Colour RGB", ColorPickerV2),
    ]:
        assert isinstance(_by_name(fork_structure, name), cls), name


def test_lcv2_master_and_circuits(fork_structure: Structure) -> None:
    kitchen = _by_name(fork_structure, "Kitchen Light Controller")
    assert isinstance(kitchen, LightControllerV2)
    typed = kitchen.typed_states
    assert typed.active_moods == kitchen.states["activeMoods"]
    assert typed.mood_list == kitchen.states["moodList"]
    assert typed.favorite_moods == kitchen.states["favoriteMoods"]
    assert typed.additional_moods == kitchen.states["additionalMoods"]
    assert typed.circuit_names == kitchen.states["circuitNames"]
    assert kitchen.typed_details.master_value == kitchen.uuid + "/masterValue"
    assert kitchen.master_control is not None
    assert kitchen.master_control.uuid.endswith("/masterValue")
    assert isinstance(kitchen.master_control, Dimmer)
    circuits = kitchen.circuit_controls
    assert [c.uuid.rsplit("/", 1)[-1] for c in circuits] == ["AI1", "AI2"]
    assert isinstance(circuits[0], Dimmer)
    assert isinstance(circuits[1], Switch)

    bedroom = _by_name(fork_structure, "Bedroom Light Controller")
    assert isinstance(bedroom, LightControllerV2)
    assert bedroom.master_control is None  # 13 of 20 in the wild [O]
    assert bedroom.typed_details.master_value is None
    assert bedroom.typed_states.mood_list is None
    assert len(bedroom.circuit_controls) == 2


def test_colorpicker_details(fork_structure: Structure) -> None:
    rgb = _by_name(fork_structure, "Parlour RGB Picker")
    assert isinstance(rgb, ColorPickerV2)
    assert rgb.typed_details.picker_type is PickerType.RGB
    assert rgb.color_temp_range == (2200, 6500)
    assert rgb.typed_states.color == rgb.states["color"]
    assert rgb.typed_states.sequence_color_idx == rgb.states["sequenceColorIdx"]

    tw = _by_name(fork_structure, "Parlour Tunable White")
    assert isinstance(tw, ColorPickerV2)
    assert tw.typed_details.picker_type is PickerType.TUNABLE_WHITE
    assert tw.color_temp_range == (2700, 3500)

    # the fork fixture's numeric pickerType is fixture fiction -> None
    fiction = _by_name(fork_structure, "Colour RGB")
    assert isinstance(fiction, ColorPickerV2)
    assert fiction.typed_details.picker_type is None


def test_dimmer_states_and_missing(fork_structure: Structure) -> None:
    standalone = _by_name(fork_structure, "Standalone Dimmer")
    assert isinstance(standalone, Dimmer)
    typed = standalone.typed_states
    assert typed.position == standalone.states["position"]
    assert typed.min == standalone.states["min"]
    assert typed.step is None  # fixture has no step state: None, never KeyError


def test_scene_and_input_mappings(fork_structure: Structure) -> None:
    scene = _by_name(fork_structure, "Cinema Light 1")
    assert isinstance(scene, LightsceneRGB)
    assert scene.scene_options() == ((), ())  # empty sceneList -> no options
    assert scene.typed_states.red == scene.states["red"]  # observed states [O]

    radio = _by_name(fork_structure, "Ventilation Radio")
    assert isinstance(radio, Radio)
    assert radio.options == (
        RadioOption(number=0, label="Uit"),
        RadioOption(number=1, label="Low"),
        RadioOption(number=2, label="Medium"),
        RadioOption(number=3, label="High"),
    )
    assert radio.typed_states.active_output == radio.states["activeOutput"]

    slider = _by_name(fork_structure, "Brightness Slider")
    assert isinstance(slider, Slider)
    assert (slider.typed_details.min, slider.typed_details.max, slider.typed_details.step) == (0.0, 100.0, 10.0)
    assert slider.typed_states.error is None  # fixture carries no error state

    selector = _by_name(fork_structure, "Fan Level Selector")
    assert isinstance(selector, ValueSelector)
    assert selector.typed_states.step == selector.states["step"]
    assert selector.typed_details.increase_only is False

    button = _by_name(fork_structure, "Introduce Pushbutton")
    assert isinstance(button, Pushbutton)
    assert button.kind is PushbuttonKind.PUSH_BUTTON

    timed = _by_name(fork_structure, "Door Timed Switch")
    assert isinstance(timed, TimedSwitch)
    assert timed.typed_states.deactivation_delay is None  # fixture fiction names only

    text_input = _by_name(fork_structure, "Status Input")
    assert isinstance(text_input, TextInput)
    assert text_input.typed_details.max_length == 20

    text_state = _by_name(fork_structure, "Heating Status")
    assert isinstance(text_state, TextState)
    assert text_state.typed_states.icon_and_color == text_state.states["iconAndColor"]

    rocker = _by_name(fork_structure, "Stairwell")
    assert isinstance(rocker, UpDownDigital)

    switch = _by_name(fork_structure, "Living Room Light Switch")
    assert isinstance(switch, Switch)
    assert switch.typed_states.locked_on is None


def test_info_only_missing_states(fork_structure: Structure) -> None:
    # the fork fixture files InfoOnlyAnalog values under "active"/"hints",
    # not the documented "value" [O fixture fiction] -> typed states None.
    analog = _by_name(fork_structure, "Temperature Parlour")
    assert isinstance(analog, InfoOnlyAnalog)
    assert analog.typed_states.value is None
    assert analog.decode("active", 21.5) is None  # unknown state name
    digital = _by_name(fork_structure, "Main Door")
    assert isinstance(digital, InfoOnlyDigital)
    assert digital.typed_states.active == digital.states["active"]
    assert digital.typed_details.on_text == "ON"
    text = _by_name(fork_structure, "Dev Status")
    assert isinstance(text, InfoOnlyText)
    assert text.typed_states.text == text.states["text"]


# ---------------------------------------------------------------------------
# the A.9 overlay fixture
# ---------------------------------------------------------------------------

A9_MASTER = "a9000000-0000-4000-8000-0000000000000001"


def test_a9_overlay_master_controller(a9_structure: Structure) -> None:
    control = a9_structure.controls[A9_MASTER]
    assert isinstance(control, LightControllerV2)
    typed = control.typed_states
    for field_name, wire in [
        ("active_moods", "activeMoods"),
        ("mood_list", "moodList"),
        ("favorite_moods", "favoriteMoods"),
        ("additional_moods", "additionalMoods"),
        ("circuit_names", "circuitNames"),
        ("daylight_config", "daylightConfig"),
        ("presence", "presence"),
    ]:
        assert getattr(typed, field_name) == control.states[wire]
    assert control.master_control is not None
    assert control.master_control.uuid == f"{A9_MASTER}/masterValue"
    color_master = control.master_color_control
    assert color_master is not None
    assert isinstance(color_master, ColorPickerV2)
    circuits = {c.uuid.rsplit("/", 1)[-1] for c in control.circuit_controls}
    assert circuits == {"AI1", "AI2", "AI3"}


def test_a9_overlay_unknown_subcontrol_tolerated(a9_structure: Structure) -> None:
    fiction = a9_structure.all_controls[f"{A9_MASTER}/AI3"]
    assert type(fiction) is Control  # unknown type stays the plain base class
    assert fiction.parent == A9_MASTER
    assert fiction.room is None  # sub-controls carry no room [O]


def test_a9_overlay_switch_circuit_and_masterless(a9_structure: Structure) -> None:
    circuit = a9_structure.all_controls[f"{A9_MASTER}/AI2"]
    assert isinstance(circuit, Switch)  # LightControllerSwitch shares this class
    assert circuit.typed_states.locked_on == circuit.states["lockedOn"]
    masterless = a9_structure.controls["a9000000-0000-4000-8000-0000000000000002"]
    assert isinstance(masterless, LightControllerV2)
    assert masterless.master_control is None
    assert masterless.typed_states.mood_list is None


def test_a9_overlay_analog_rocker_scene_button_central(a9_structure: Structure) -> None:
    from aioloxone.controls.inputs import UpDownAnalog

    rocker = a9_structure.controls["a9000000-0000-4000-8000-0000000000000003"]
    assert isinstance(rocker, UpDownAnalog)
    assert rocker.typed_states.value == rocker.states["value"]
    assert rocker.typed_states.error == rocker.states["error"]
    assert (rocker.typed_details.min, rocker.typed_details.max, rocker.typed_details.step) == (0.0, 100.0, 10.0)
    assert rocker.command_set_value(30) == "30"

    button = a9_structure.controls["a9000000-0000-4000-8000-0000000000000004"]
    assert isinstance(button, Pushbutton)
    assert button.is_scene is True  # details.type 511 [D]

    central = a9_structure.controls["a9000000-0000-4000-8000-0000000000000005"]
    assert isinstance(central, CentralLightController)
    assert central.typed_details.controls == (
        CentralControlRef(uuid=A9_MASTER, id=1),
        CentralControlRef(
            uuid="a9000000-0000-4000-8000-0000000000000002",
            id=2,
        ),
    )
    assert central.typed_states.presence is None if hasattr(central.typed_states, "presence") else True


_FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _load(directory: Path, name: str) -> dict[str, Any]:
    """A freshly loaded copy of one synthetic fixture."""
    payload = json.loads((directory / name).read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


@pytest.fixture(scope="session")
def fork_structure() -> Structure:
    """A.8's ported fork fixture (synthetic, hand-written)."""
    return parse_structure(_load(_FIXTURES / "structure", "fork-synthetic.json"))


@pytest.fixture(scope="session")
def a9_structure() -> Structure:
    """The WP-A.9 overlay: master/masterless LCV2, ``<uuid>/AI<n>`` and
    ``<uuid>/masterValue`` sub-controls, an UpDownAnalog, a scene
    pushbutton, a central light controller, one fictional circuit."""
    return parse_structure(_load(_FIXTURES / "controls", "A.9.json"))
