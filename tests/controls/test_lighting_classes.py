"""Class-level behaviour of the WP-A.9 lighting types: states, decode, commands.

The pure helpers live in ``test_lighting.py``; this module drives each
registered class: ``typed_states``/``typed_details`` mapping, ``decode``
of every documented stream (and unknown names → ``None``), and the exact
command strings.
"""

from __future__ import annotations

from aioloxone.controls.lighting import (
    CentralLightController,
    ColorPickerV2,
    Dimmer,
    EIBDimmer,
    HsvColor,
    LightControllerV2,
    LightsceneRGB,
    PickerType,
    TempColor,
    hsv_command,
    parse_color,
    percent_to_position,
    plan_turn_on,
    temp_command,
)

# ---------------------------------------------------------------------------
# LightControllerV2
# ---------------------------------------------------------------------------

_LCV2_STATES = {
    "activeMoods": "s-active",
    "favoriteMoods": "s-fav",
    "moodList": "s-list",
    "presence": "s-presence",
    "circuitNames": "s-circuits",
}


def _lcv2() -> LightControllerV2:
    return LightControllerV2(uuid="u", states=dict(_LCV2_STATES), details={"masterColor": "m-color"})


def test_lcv2_typed_mapping() -> None:
    lcv2 = _lcv2()
    assert lcv2.typed_states.active_moods == "s-active"
    assert lcv2.typed_states.additional_moods is None  # not in states [O]
    assert lcv2.typed_details.master_value is None
    assert lcv2.typed_details.master_color == "m-color"


def test_lcv2_master_helpers_without_subs() -> None:
    lcv2 = LightControllerV2(uuid="u")
    assert lcv2.master_control is None
    assert lcv2.master_color_control is None
    assert lcv2.circuit_controls == ()


def test_lcv2_decode_moods() -> None:
    lcv2 = _lcv2()
    assert lcv2.decode("activeMoods", "[1, 2]") == (1, 2)  # [D JSON array]
    assert lcv2.decode("activeMoods", "not json") is None
    assert lcv2.decode("favoriteMoods", [1, "x", None]) == (1,)  # junk entries dropped
    assert lcv2.decode("additionalMoods", 5) is None


def test_lcv2_decode_mood_list() -> None:
    moods = _lcv2().decode("moodList", [{"id": 1, "name": "Relax"}])
    assert isinstance(moods, tuple)
    assert len(moods) == 1


def test_lcv2_decode_presence_and_json() -> None:
    lcv2 = _lcv2()
    assert lcv2.decode("presence", 3.0) == 3  # bitmask int [D]
    assert lcv2.decode("presence", "junk") is None
    assert lcv2.decode("circuitNames", '{"1": "Hl."}') == {"1": "Hl."}
    assert lcv2.decode("daylightConfig", {"a": 1}) == {"a": 1}
    assert lcv2.decode("unknownState", 1) is None


def test_lcv2_commands() -> None:
    lcv2 = _lcv2()
    assert lcv2.command_turn_off() == "changeTo/0"  # [D]
    assert lcv2.command_change_mood(5) == "changeTo/5"  # [D]
    assert lcv2.command_plus() == "plus"  # [D]
    assert lcv2.command_minus() == "minus"  # [D]
    assert lcv2.command_learn(3, "My Mood") == "learn/3/My Mood"  # [D]
    assert lcv2.command_presence(enabled=True) == "presence/on"  # [D]
    assert lcv2.command_presence(enabled=False) == "presence/off"


def test_lcv2_command_turn_on_delegates() -> None:
    assert _lcv2().command_turn_on() == "plus"  # no mood list -> plus [D]
    assert _lcv2().command_turn_on([{"id": "3", "name": "x"}]) == "changeTo/3"  # [I] (F#29)


# ---------------------------------------------------------------------------
# Dimmer / EIBDimmer
# ---------------------------------------------------------------------------


def test_dimmer() -> None:
    dimmer = Dimmer(uuid="u", states={"position": "p", "min": "mn"}, details={"layout": "x"})
    assert dimmer.typed_states.position == "p"
    assert dimmer.typed_states.max is None
    assert dimmer.typed_details == dimmer.typed_details.__class__()  # documented: none [D]
    assert dimmer.decode("position", 55.5) == 55.5  # [D]
    assert dimmer.decode("position", "55") == 55.0
    assert dimmer.decode("position", True) is None  # noqa: FBT003 - bool positional is the point: not a position
    assert dimmer.decode("bogus", 1) is None
    assert dimmer.command_on() == "on"  # [D]
    assert dimmer.command_off() == "off"  # [D]
    assert dimmer.command_set_position(42.5) == "42.5"  # [D {position}]


def test_eibdimmer_is_a_dimmer() -> None:
    eib = EIBDimmer(uuid="u", states={"position": "p"})
    assert eib.decode("position", 10) == 10.0
    assert eib.command_on() == "on"


# ---------------------------------------------------------------------------
# ColorPickerV2
# ---------------------------------------------------------------------------


def test_colorpicker_decode_and_commands() -> None:
    picker = ColorPickerV2(uuid="u", states={"color": "c"}, details={"TWMin": 2000, "TWMax": 5000})
    assert picker.color_temp_range == (2000, 5000)  # [D]
    assert ColorPickerV2(uuid="u").color_temp_range[0] > 0  # documented defaults [D]
    assert picker.decode("color", "hsv(10, 20, 30)") == HsvColor(hue=10, saturation=20, value=30)
    assert picker.decode("color", "nonsense") is None
    assert picker.decode("sequenceColorIdx", -1.0) == -1  # -1 = no sequence [D]
    assert picker.decode("bogus", 1) is None
    assert picker.command_hsv(1, 2, 3) == hsv_command(1, 2, 3)  # [D hsv(b, s, v)]
    assert picker.command_temp(50, 3000) == temp_command(50, 3000)  # [D temp(b, k)]
    assert picker.command_set_brightness(60) == "setBrightness/60"  # [D]
    assert picker.command_turn_off() == "setBrightness/0"  # [O fork]


def test_parse_color_malformed_parts() -> None:
    assert parse_color("hsv(a, 2, 3)") is None  # non-numeric part
    assert parse_color("temp(a, 3000)") is None
    assert parse_color("temp(50, 3e)") is None  # kelvin must be an int


# ---------------------------------------------------------------------------
# LightsceneRGB
# ---------------------------------------------------------------------------


def test_lightscene_rgb() -> None:
    rgb = LightsceneRGB(
        uuid="u",
        states={"color": "c", "activeScene": "a"},
        details={"sceneList": ["A", "B"]},
    )
    assert rgb.typed_details.scene_list == ("A", "B")
    assert rgb.typed_states.color == "c"
    assert rgb.decode("color", "hsv(1, 2, 3)") == HsvColor(hue=1, saturation=2, value=3)
    assert rgb.decode("activeScene", 2.0) == 2  # [O red/green/blue/activeScene]
    assert rgb.decode("bogus", 1) is None
    assert rgb.command_on() == "on"  # [D]
    assert rgb.command_off() == "off"  # [D]
    assert rgb.command_scene(2) == "2"  # [D {sceneNumber}]
    assert rgb.command_learn(3) == "3/learn"  # [D "{sceneNr}/learn"]


def test_lightscene_rgb_scene_options() -> None:
    options, labels = LightsceneRGB(uuid="u", details={"sceneList": {"1": "Movie", "": "x"}}).scene_options()
    assert "Movie" in options  # [I, LC-A.9-3]
    assert isinstance(labels, tuple)


# ---------------------------------------------------------------------------
# CentralLightController
# ---------------------------------------------------------------------------


def test_central_light_controller_details() -> None:
    central = CentralLightController(
        uuid="u",
        details={
            "controls": [
                {"uuid": "s1", "id": 1},
                {"uuid": 42},  # no uuid: skipped [D]
                "junk",  # not an object: skipped
            ]
        },
    )
    typed = central.typed_details
    assert len(typed.controls) == 1
    assert typed.controls[0].uuid == "s1"
    assert typed.controls[0].id == 1
    assert CentralLightController(uuid="u").typed_details.controls == ()
    assert CentralLightController(uuid="u", details={"controls": "junk"}).typed_details.controls == ()


# ---------------------------------------------------------------------------
# picker planning branches
# ---------------------------------------------------------------------------


def test_plan_turn_on_takes_level_from_current() -> None:
    # no requested brightness: the current colour's own level carries over [O fork PC-03]
    assert plan_turn_on(current=HsvColor(hue=1, saturation=2, value=40)) == hsv_command(1, 2, 40)
    assert plan_turn_on(current=TempColor(brightness=35, kelvin=3000)) == temp_command(35, 3000)


def test_percent_to_position_degenerate_span() -> None:
    assert percent_to_position(50, min_value=10, max_value=10) == 10  # fixed value [I]


def test_picker_type_from_value() -> None:
    assert PickerType.from_value("Rgb") is PickerType.RGB  # [D]
    assert PickerType.from_value("bogus") is None
    assert PickerType.from_value(1) is None  # fixture fiction, not wire [O]
