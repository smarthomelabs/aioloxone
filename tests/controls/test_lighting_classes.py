"""The lighting classes: typed states and details, decoders and builders.

Spec: ``docs/spec/controls/lighting.md`` — §States and details, §Commands,
§Dimmer, §ColorPickerV2, §LightsceneRGB, §CentralLightController — and the
shared conventions in ``docs/spec/controls/README.md``.  Controls are built as
structure documents and parsed with :func:`aioloxone.structure.parse_structure`
(the fixtures module builds documents, never models), so every assertion here
runs on the object the parser hands a consumer.
"""

from __future__ import annotations

from typing import Any, Final, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.controls import lighting
from aioloxone.controls.inputs import Switch
from aioloxone.controls.lighting import (
    Dimmer,
    EIBDimmer,
    LightControllerSwitch,
    Mood,
    PickerType,
)
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure import parse_structure
from aioloxone.structure.model import Control
from fixtures import make_control

LCV2_UUID = "00000000-0000-4000-8000-0000000000lc01"


def parse_one(entry: dict[str, Any]) -> Control:
    """Parse a single-control document and return the typed control."""
    return parse_structure({"controls": {"c1": entry}}).controls["c1"]


def control(loxone_type: str, **kwargs: Any) -> Any:
    """One typed control of ``loxone_type`` built through the parser.

    Typed ``Any`` on purpose: the tests here walk thirteen different classes,
    each with its own commands and holders, and the base class types none of
    those.  Per-class tests below name the class they exercise.
    """
    return parse_one(make_control(loxone_type, **kwargs))


def light_controller(**kwargs: Any) -> Any:
    """A ``LightControllerV2`` carrying every documented state by default."""
    kwargs.setdefault(
        "states",
        ("activeMoods", "favoriteMoods", "additionalMoods", "moodList", "circuitNames", "daylightConfig", "presence"),
    )
    return parse_one(make_control("LightControllerV2", **kwargs))


# ---------------------------------------------------------------------------
# LightControllerV2 — states, details, decoders (§States and details)
# ---------------------------------------------------------------------------


def test_lcv2_states_are_the_documented_names() -> None:
    """Every state of §States and details is published under its own field."""
    states = light_controller().typed_states
    assert states.active_moods is not None
    assert states.mood_list is not None
    assert states.favorite_moods is not None
    assert states.additional_moods is not None
    assert states.circuit_names is not None
    assert states.daylight_config is not None
    assert states.presence is not None
    assert light_controller(states=("activeMoods",)).typed_states.presence is None


def test_lcv2_master_references() -> None:
    """``masterValue``/``masterColor`` are references; an empty one is absent [O LC-A.9-1]."""
    details = {"masterValue": f"{LCV2_UUID}/0", "masterColor": f"{LCV2_UUID}/AI2"}
    typed = control("LightControllerV2", details=details).typed_details
    assert (typed.master_value, typed.master_color) == (f"{LCV2_UUID}/0", f"{LCV2_UUID}/AI2")
    blanks: tuple[object, ...] = ("", "   ", None, 7, [], True)
    for blank in blanks:
        empty = control("LightControllerV2", details={"masterValue": blank, "masterColor": blank})
        assert empty.typed_details.master_value is None
        assert empty.typed_details.master_color is None
    assert control("LightControllerV2").typed_details.master_value is None


@pytest.mark.parametrize(
    ("state", "raw", "expected"),
    [
        ("activeMoods", '["ID1","7"]', ("ID1", "7")),
        ("activeMoods", "[]", ()),
        ("activeMoods", "nonsense", None),
        ("activeMoods", None, None),
        ("favoriteMoods", "[0]", ("0",)),
        ("additionalMoods", "[true]", None),
    ],
)
def test_lcv2_mood_states_decode_to_texts(state: str, raw: object, expected: object) -> None:
    """A mood state is a tuple of mood-id **texts** in array order (§Mood ids)."""
    assert light_controller().decode(state, raw) == expected


def test_a_mood_state_with_one_unreadable_element_is_no_information() -> None:
    """One element that will not normalise drops the whole read — never one dropped id."""
    assert light_controller().decode("activeMoods", "[1,true]") is None


def test_lcv2_mood_list_state_decodes_to_moods() -> None:
    """``moodList`` is the tuple the plain turn-on consumes (§States and details)."""
    raw = '[{"id":"ID1","name":"Cozy"},{"id":2,"name":"Party"}]'
    moods = light_controller().decode("moodList", raw)
    assert [mood.id for mood in moods] == ["ID1", "2"]
    assert moods[0].name == "Cozy"


@pytest.mark.parametrize("state", ["circuitNames", "daylightConfig"])
def test_lcv2_json_object_states(state: str) -> None:
    """A JSON object state parses; anything that is not an object is no information."""
    block = light_controller()
    assert block.decode(state, '{"c1": "Hall"}') == {"c1": "Hall"}
    assert block.decode(state, "[1,2]") is None
    assert block.decode(state, "") is None


def test_lcv2_unknown_state_is_no_information() -> None:
    """A state name this type does not model answers ``None``, not a guess."""
    assert light_controller().decode("noSuchState", "1") is None


def test_lcv2_presence_permission_bits() -> None:
    """``presence`` decodes to the boolean *may presence drive this block* (`ctl-lt-030`)."""
    block = light_controller()
    assert [block.decode("presence", mask) for mask in (0, 1, 2, 3, 7, None)] == [
        False,
        False,
        False,
        True,
        True,
        False,
    ]


# ---------------------------------------------------------------------------
# LightControllerV2 — commands (§Commands)
# ---------------------------------------------------------------------------


def test_lcv2_commands_are_the_documented_segments() -> None:
    """``changeTo``, ``plus``/``minus``, ``learn/{id}/{name}``, ``presence/{on,off}``."""
    block = light_controller()
    assert block.command_turn_off() == "changeTo/0"
    assert block.command_plus() == "plus"
    assert block.command_minus() == "minus"
    assert block.command_change_mood("ID12") == "changeTo/ID12"
    assert block.command_change_mood(7) == "changeTo/7"
    assert block.command_learn(3, "Cozy") == "learn/3/Cozy"
    assert block.command_learn("ID3", "Cozy") == "learn/ID3/Cozy"
    assert block.command_presence(enabled=True) == "presence/on"
    assert block.command_presence(enabled=False) == "presence/off"
    assert block.command_turn_on([Mood(id="2", name="Cozy")]) == "changeTo/2"


def test_lcv2_has_no_plain_on_command() -> None:
    """The document lists no ``on`` for this type — moods are its on vocabulary [D absence]."""
    assert not hasattr(light_controller(), "command_on")


@pytest.mark.parametrize(
    ("mood_id", "name"),
    [(3, "Two/words"), (3, "   "), ("ID/1", "Cozy"), (True, "Cozy")],
)
def test_lcv2_learn_refuses_a_segment_changing_argument(mood_id: object, name: object) -> None:
    """An id or name carrying ``/`` would move the route, so it refuses [S, README §Command construction]."""
    with pytest.raises(LoxoneArgumentError) as excinfo:
        light_controller().command_learn(mood_id, name)
    assert excinfo.value.reason == "argument_out_of_range"


def test_lcv2_change_mood_never_invents_a_route() -> None:
    """A token carrying ``/`` refuses; the builder emits the token verbatim otherwise."""
    with pytest.raises(LoxoneArgumentError) as excinfo:
        light_controller().command_change_mood("1/2")
    assert excinfo.value.reason == "argument_out_of_range"


# ---------------------------------------------------------------------------
# Dimmer / EIBDimmer (§Dimmer)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "raw", "expected"),
    [
        ("position", "37.5", 37.5),
        ("position", 0, 0.0),
        ("position", -1, -1.0),
        ("position", True, None),
        ("position", "dark", None),
        ("min", "10", 10.0),
        ("max", None, None),
        ("step", 0.5, 0.5),
        ("other", 1, None),
    ],
)
def test_dimmer_number_states(state: str, raw: object, expected: float | None) -> None:
    """A boolean is not a number and an unreadable value is *no information*, never 0.0."""
    assert control("Dimmer", states=("position", "min", "max", "step")).decode(state, raw) == expected


def test_dimmer_commands() -> None:
    """``on`` is the last known position, ``off`` the documented route to 0 [D §Dimmer 2459-2462]."""
    dimmer = control("Dimmer")
    assert dimmer.command_on() == "on"
    assert dimmer.command_off() == "off"
    assert dimmer.command_set_position(75) == "75"
    assert dimmer.command_set_position(75.5) == "75.5"
    # m17: no upper bound is invented — a 0-255 circuit must reach 255; the
    # server clamps past its own max [D §Dimmer 2465-2466].
    assert dimmer.command_set_position(120) == "120"


@pytest.mark.parametrize("position", [0, 0.0, -5, -0.5])
def test_zero_position_uses_the_documented_off_route(position: float) -> None:
    """A bare ``0`` can come back lit through the firmware's under-min clamp (N7, `ctl-lt-009`)."""
    assert control("Dimmer").command_set_position(position) == "off"


def test_eibdimmer_is_a_dimmer_under_another_name() -> None:
    """Same states, same commands [R control-classes.md]; its own wire name."""
    assert issubclass(EIBDimmer, Dimmer)
    assert EIBDimmer.loxone_type == "EIBDimmer"
    block = control("EIBDimmer", states=("position",))
    assert block.decode("position", "50") == 50.0
    assert block.command_set_position(0) == "off"
    assert block.command_on() == "on"


# ---------------------------------------------------------------------------
# ColorPickerV2 (§ColorPickerV2)
# ---------------------------------------------------------------------------


def test_picker_details_and_kelvin_range() -> None:
    """``pickerType`` and the two kelvin keys, with the documented fallback order."""
    picker = control("ColorPickerV2", details={"pickerType": "Rgb", "TWMin": 2200, "TWMax": 3000})
    assert picker.typed_details.picker_type is PickerType.RGB
    assert (picker.typed_details.tw_min, picker.typed_details.tw_max) == (2200, 3000)
    assert picker.color_temp_range == (2200, 3000)
    assert (
        control("ColorPickerV2", details={"pickerType": "TunableWhite"}).typed_details.picker_type
        is PickerType.TUNABLE_WHITE
    )
    assert control("ColorPickerV2", details={"pickerType": "Lumitech"}).typed_details.picker_type is PickerType.LUMITECH
    assert control("ColorPickerV2", details={"pickerType": "Other"}).typed_details.picker_type is None
    assert control("ColorPickerV2", details={"pickerType": 7}).typed_details.picker_type is None
    legacy = control("ColorPickerV2", details={"minKelvin": 2500, "maxKelvin": 6000})
    assert legacy.color_temp_range == (2500, 6000)
    assert control("ColorPickerV2").color_temp_range == (2700, 6500)


def test_picker_details_apply_the_kelvin_validity_rule() -> None:
    """``tw_min``/``tw_max`` never report a bound the range helper ignores."""

    def bounds(**details: Any) -> tuple[int | None, int | None]:
        typed = control("ColorPickerV2", details=details).typed_details
        return typed.tw_min, typed.tw_max

    assert bounds(TWMin=0) == (None, None)
    assert bounds(TWMin=0, TWMax=5000) == (None, 5000)
    assert bounds(TWMin=-5, minKelvin=3000) == (3000, None)
    assert bounds(TWMin=6500, TWMax=2700) == (None, None)
    assert bounds(TWMin=7000) == (None, None)
    picker = control("ColorPickerV2", details={"TWMin": 6500, "TWMax": 2700})
    assert picker.color_temp_range == (2700, 6500)
    assert picker.command_temp(100, 3000) == "temp(100,3000)"


def test_active_scene_is_not_a_picker_state() -> None:
    """``activeScene`` belongs to Lightscene/LightsceneRGB — the field is fiction here [D absence]."""
    picker = control("ColorPickerV2", states=("color", "sequence", "sequenceColorIdx", "activeScene"))
    assert not hasattr(picker.typed_states, "active_scene")
    assert picker.decode("activeScene", 1) is None
    assert "active_scene" not in picker.typed_states.__dataclass_fields__


def test_picker_sequence_index() -> None:
    """``-1`` is the inactive sequence, ``0`` a valid first index (`ctl-lt-031`)."""
    picker = control("ColorPickerV2", states=("color",))
    assert [picker.decode("sequenceColorIdx", raw) for raw in (-1, 0, 2, "3", "x", None)] == [None, 0, 2, 3, None, None]


def test_picker_commands_clamp_to_the_documented_domains() -> None:
    """Colour and brightness are continuous scales; kelvin clamps into the picker's range."""
    picker = control("ColorPickerV2", details={"TWMin": 2200, "TWMax": 3000})
    assert picker.command_hsv(400, 120, -5) == "hsv(360,100,0)"
    assert picker.command_temp(150, 4000) == "temp(100,3000)"
    assert picker.command_temp(-10, 1000) == "temp(0,2200)"
    assert picker.command_set_brightness(0) == "setBrightness/0"
    assert picker.command_set_brightness(66.5) == "setBrightness/66.5"
    assert picker.command_set_brightness(200) == "setBrightness/100"


def test_picker_has_no_on_command_and_turns_off_through_brightness() -> None:
    """No ``on`` exists for this type; the field's off route is the zero-brightness write."""
    picker = control("ColorPickerV2")
    assert not hasattr(picker, "command_on")
    assert picker.command_turn_off() == "setBrightness/0"


# ---------------------------------------------------------------------------
# LightsceneRGB (§LightsceneRGB)
# ---------------------------------------------------------------------------


def test_lightscene_scene_list_in_both_field_shapes() -> None:
    """``sceneList`` arrives as an array of names or an id → name mapping [D + O field-shape]."""
    listed = control("LightsceneRGB", details={"sceneList": ["Warm", "Cool"]})
    assert listed.scene_options() == (("1", "2"), ("Warm", "Cool"))
    mapped = control("LightsceneRGB", details={"sceneList": {"3": "Warm", "1": "Cool"}})
    assert mapped.scene_options() == (("3", "1"), ("Warm", "Cool"))
    assert control("LightsceneRGB").scene_options() == ((), ())
    assert control("LightsceneRGB", details={"sceneList": "junk"}).scene_options() == ((), ())


def test_lightscene_active_scene_option() -> None:
    """The active scene's label, or *no information* when the list does not name it.

    The join is the consumer's, between :meth:`LightsceneRGB.decode` and
    :meth:`LightsceneRGB.scene_options`: the interface carries the helper as a
    module function, so this is how the shipped surface spells it.
    """
    listed = control("LightsceneRGB", states=("activeScene",), details={"sceneList": ["Warm", "Cool"]})
    numbers, labels = listed.scene_options()

    def label_of(raw: object) -> str | None:
        return lighting.lightscene_active_scene_option(listed.decode("activeScene", raw), numbers, labels)

    assert label_of("2") == "Cool"
    assert label_of("1") == "Warm"
    assert label_of("9") is None  # a scene the list does not name
    assert label_of(None) is None
    assert label_of("junk") is None


def test_lightscene_states_and_decode() -> None:
    """``activeScene`` a number, ``color`` the shared grammar, channels 0-255."""
    block = control("LightsceneRGB", states=("activeScene", "color", "red", "green", "blue"))
    assert block.decode("activeScene", "3") == 3
    assert block.decode("activeScene", "x") is None
    assert block.decode("color", "hsv(0, 100, 100)").value == 100.0  # spaced sample [D §LightsceneRGB 4262]
    assert block.decode("red", "255") == 255
    assert block.decode("green", None) is None
    assert block.decode("noSuchState", 1) is None
    assert block.typed_states.blue is not None


def test_lightscene_commands() -> None:
    """``on``/``off`` and the scene number, with the enumeration rule applied."""
    block = control("LightsceneRGB", details={"sceneList": ["Warm", "Cool"]})
    assert block.command_on() == "on"
    assert block.command_off() == "off"
    assert block.command_scene(1) == "1"
    assert block.command_learn(2) == "2/learn"
    with pytest.raises(LoxoneArgumentError) as excinfo:
        block.command_scene(7)
    assert excinfo.value.reason == "argument_out_of_range"
    with pytest.raises(LoxoneArgumentError) as negative:
        block.command_scene(-1)
    assert negative.value.reason == "argument_out_of_range"


def test_lightscene_by_name_spelling_stays_a_separate_builder() -> None:
    """The number is primary; ``scene/{name}`` exists only as the flip side of LC-A.9-3."""
    assert lighting.lightscene_scene_command_by_name("Warm douch") == "scene/Warm douch"
    for bad in ("", "   ", "a/b"):
        with pytest.raises(LoxoneArgumentError):
            lighting.lightscene_scene_command_by_name(bad)


def test_lightscene_by_name_refuses_a_non_text_name() -> None:
    """WP L.5g item 4: a name that is not text refuses with the typed word.

    ``10**400`` — or any non-text object — used to raise a bare
    ``AttributeError`` from ``name.strip()`` before the blank and separator
    check even ran.  A scene name is text; anything else is an argument this
    block cannot address, and refuses with ``argument_out_of_range`` (README
    §Arguments out of range, the enumeration rule the number builder follows).
    """
    for bad in (10**400, 5, 1.5, None, b"Warm", ["Warm"], {"a": 1}):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            lighting.lightscene_scene_command_by_name(cast("Any", bad))
        assert excinfo.value.reason == "argument_out_of_range"


# ---------------------------------------------------------------------------
# CentralLightController (§CentralLightController)
# ---------------------------------------------------------------------------


def test_central_object_lists_members_and_issues_no_commands() -> None:
    """``details.controls`` → references; incomplete entries are skipped [D §Central Objects]."""
    block = control(
        "CentralLightController",
        details={
            "controls": [
                {"uuid": f"{LCV2_UUID}", "id": 1},
                {"uuid": "other"},
                {"id": 2},
                "junk",
                {"uuid": "second", "id": "3"},
            ],
        },
    )
    assert [(ref.uuid, ref.id) for ref in block.typed_details.controls] == [(LCV2_UUID, 1), ("second", 3)]
    assert block.typed_states.__dataclass_fields__ == {}  # no state is modelled for it
    assert not hasattr(block, "command_on")


def test_central_object_without_members() -> None:
    """A central object that lists nothing has no members — not a partial list."""
    assert control("CentralLightController").typed_details.controls == ()
    assert control("CentralLightController", details={"controls": "junk"}).typed_details.controls == ()


# ---------------------------------------------------------------------------
# The circuit-side switch class
# ---------------------------------------------------------------------------


def test_light_controller_switch_is_a_switch_and_is_not_registered() -> None:
    """A circuit whose wire type is ``Switch`` resolves to ``inputs.Switch`` [D §LCV2 Subcontrols]."""
    assert issubclass(LightControllerSwitch, Switch)
    assert LightControllerSwitch.loxone_type == ""
    assert LightControllerSwitch not in lighting.TYPES
    circuit = control("Switch", states=("active",))
    assert isinstance(circuit, Switch)
    assert circuit.decode("active", "1") is True


# ---------------------------------------------------------------------------
# Decoders never raise (README §Value reading rule 3)
# ---------------------------------------------------------------------------

LIGHTING_TYPES: Final[tuple[str, ...]] = (
    "LightControllerV2",
    "Dimmer",
    "EIBDimmer",
    "ColorPickerV2",
    "LightsceneRGB",
    "CentralLightController",
)


@given(
    state=st.text(max_size=14), raw=st.one_of(st.binary(max_size=12), st.text(max_size=12), st.none(), st.integers())
)
def test_lighting_decoders_never_raise(state: str, raw: object) -> None:
    """Hostile bytes are a value or *no information* — never an exception, never a guess.

    ``CentralLightController`` models no state at all (§CentralLightController),
    so it carries no decoder and is skipped rather than given one to invent.
    """
    for loxone_type in LIGHTING_TYPES:
        block = control(loxone_type)
        decode = getattr(block, "decode", None)
        if decode is None:
            continue
        result = decode(state, raw)
        assert result is None or isinstance(result, bool | int | float | str | tuple | dict | Mood)


def test_registering_module_names_are_the_wire_spellings() -> None:
    """``TYPES`` is what the registry reads; these are the names the structure carries."""
    assert [klass.loxone_type for klass in lighting.TYPES] == list(LIGHTING_TYPES)


# ---------------------------------------------------------------------------
# Typed state and detail holders (§States and details, per family)
# ---------------------------------------------------------------------------


def test_dimmer_holds_its_scale_as_states() -> None:
    """The block's ``min``/``max``/``step`` are streamed states, and details are empty."""
    dimmer = control("Dimmer", states=("position", "min", "max", "step"))
    states = dimmer.typed_states
    assert states.position is not None
    assert (states.min, states.max, states.step) == (None, None, None) or all(
        value is not None for value in (states.min, states.max, states.step)
    )
    assert dimmer.typed_details.__dataclass_fields__ == {}


def test_lightscene_details_keep_both_scene_list_shapes() -> None:
    """A mapping stays a mapping and an array stays an array; junk is empty."""
    mapped = control("LightsceneRGB", details={"sceneList": {"1": "Warm"}}).typed_details.scene_list
    assert dict(mapped) == {"1": "Warm"}
    listed = control("LightsceneRGB", details={"sceneList": ["Warm", "Cool"]}).typed_details.scene_list
    assert list(listed) == ["Warm", "Cool"]
    assert dict(control("LightsceneRGB", details={"sceneList": 7}).typed_details.scene_list) == {}


def test_colour_parsing_needs_every_component_to_be_a_number() -> None:
    """A well-shaped ``hsv``/``temp`` with an unreadable component is no colour at all.

    The shape alone is not enough: ``temp(50,x)`` matches the documented form,
    but its kelvin is not a whole number, so there is no colour to report — a
    half-parsed colour would put a made-up component on the wire (§Colours).
    """
    assert lighting.parse_color("temp(50,x)") is None
    assert lighting.parse_color("temp(x,3000)") is None
    assert lighting.parse_color("temp(50)") is None
    assert lighting.parse_color("hsv(10,20)") is None
    assert lighting.parse_color("hsv(10,x,40)") is None
    assert lighting.parse_color("hsv(10,20,40)") == lighting.HsvColor(hue=10, saturation=20, value=40)
    assert lighting.parse_color("temp(50,3000)") == lighting.TempColor(brightness=50, kelvin=3000)


def test_lcv2_circuit_level_per_circuit_type() -> None:
    """Each circuit type reports its level on its own state (`ctl-lt-008`)."""
    assert lighting.lcv2_circuit_level("Dimmer", "37.5") == 37.5
    assert lighting.lcv2_circuit_level("ColorPickerV2", "hsv(10,20,40)") == 40.0
    assert lighting.lcv2_circuit_level("ColorPickerV2", "temp(55,4000)") == 55.0
    assert lighting.lcv2_circuit_level("ColorPickerV2", "nonsense") is None
    assert lighting.lcv2_circuit_level("Switch", "1") == 100.0
    assert lighting.lcv2_circuit_level("Switch", "0") == 0.0
    assert lighting.lcv2_circuit_level("Switch", "junk") is None
    assert lighting.lcv2_circuit_level("Jalousie", "50") is None


def test_parse_mood_list_skips_entries_that_are_not_objects() -> None:
    """A bare number in ``moodList`` is not an entry; the rest survive."""
    moods = lighting.parse_mood_list('["ID1", 7, {"id": "ID2", "name": "Party"}]')
    assert [mood.id for mood in moods] == ["ID2"]


def test_plan_temp_turn_on_keeps_the_current_temperature() -> None:
    """With no kelvin requested, the current temperature carries on (§Turn-on planning)."""
    current = lighting.TempColor(brightness=50, kelvin=3100)
    assert lighting.plan_temp_turn_on(current=current) == "temp(100,3100)"
    assert lighting.plan_temp_turn_on(current=current, request_kelvin=2000) == "temp(100,2700)"
