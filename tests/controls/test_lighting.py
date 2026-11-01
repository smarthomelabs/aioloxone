"""Lighting semantics helpers and command builders (WP-A.9).

Every expected value that encodes Miniserver behaviour carries its evidence
tag; the unverified ones name their live check (skill ``loxone-protocol``
rule 4). Literals ported from the fork's tests (``tests/test_lcv2_state.py``,
``tests/test_colorpicker_range.py``, ``tests/test_lights.py``) — literals
only, not the HA harness.
"""

from __future__ import annotations

import pytest

from aioloxone.controls.lighting import (
    ALL_ON_MOOD_ID,
    DEFAULT_MAX_KELVIN,
    DEFAULT_MIN_KELVIN,
    HsvColor,
    Mood,
    TempColor,
    color_temp_range,
    hsv_command,
    lcv2_circuit_level,
    lcv2_is_on,
    lcv2_mood_id,
    lcv2_mood_is_off,
    lcv2_plain_turn_on_command,
    lightscene_active_scene_option,
    lightscene_scene_command,
    lightscene_scene_command_by_name,
    lightscene_scene_lookup,
    parse_color,
    parse_mood_list,
    percent_to_position,
    plan_temp_turn_on,
    plan_turn_on,
    position_to_percent,
    temp_command,
)

# ---------------------------------------------------------------------------
# mood helpers
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (3, 3),
        ("3", 3),
        (" 777 ", 777),
        (0, 0),
        ("0", 0),
        (True, None),
        (False, None),
        ("x", None),
        ("", None),
        (None, None),
        (3.5, None),
        ([1], None),
    ],
)
def test_lcv2_mood_id(value: object, expected: int | None) -> None:
    result = lcv2_mood_id(value)
    if expected is None:
        assert result is None
    else:
        assert result == expected


@pytest.mark.parametrize(
    ("mood_id", "expected"),
    [(0, True), ("0", True), (778, True), ("778", True), (777, False), (3, False), ("x", False), (None, False)],
)
def test_lcv2_mood_is_off(mood_id: object, expected: bool) -> None:  # noqa: FBT001 - pytest parametrisation
    assert lcv2_mood_is_off(mood_id) is expected


# The WP-7.1 matrix. The [778] off rule and the manual-mode rule are
# unverified (LC-A.9-1).
@pytest.mark.parametrize(
    ("active_moods", "master_position", "circuit_levels", "expected"),
    [
        # unknown before the first activeMoods push — nothing may guess
        (None, 57, [40.0], None),
        (None, None, [], None),
        # only off ids ([I], LC-A.9-1)
        ([0], None, [], False),
        ([778], None, [], False),
        ([0, 778], 57, [40.0], False),
        # any non-off mood is on
        ([3], None, [], True),
        ([0, 3], None, [], True),
        (["3"], None, [], True),
        # manual mode (empty list): circuits decide first
        ([], 0, [None, 40.0, 1.0], True),  # masterless-style: lit circuit wins
        ([], 57, [0.0, 0.0], False),  # master up, every circuit dark
        ([], 57, [], True),  # no circuit known: master decides
        ([], 0, [None], False),  # circuit unknown, master known-dark
        ([], None, [None], None),  # nothing known at all
        ([], None, [0.0], False),
        ([], None, [7.5], True),
    ],
)
def test_lcv2_is_on_matrix(
    active_moods: list[object] | None,
    master_position: float | None,
    circuit_levels: list[float | None],
    expected: bool | None,  # noqa: FBT001 - pytest parametrisation
) -> None:
    """unverified (LC-A.9-1)"""
    assert lcv2_is_on(active_moods, master_position, circuit_levels) is expected


@pytest.mark.parametrize(
    ("moods", "expected"),
    [
        # 777 preferred wherever it sits ([I], LC-A.9-1)
        ([Mood(id=0, name="off"), Mood(id=777, name="bright"), Mood(id=3, name="cozy")], f"changeTo/{ALL_ON_MOOD_ID}"),
        # else first non-off mood
        ([Mood(id=3, name="cozy"), Mood(id=5, name="night")], "changeTo/3"),
        ([Mood(id=0, name="off"), Mood(id=5, name="night")], "changeTo/5"),
        # missing/empty/all-off list -> plus [D]
        ([], "plus"),
        ([Mood(id=0, name="off"), Mood(id=778, name="uit")], "plus"),
        (None, "plus"),
        # raw mappings with string ids are accepted (moodList shape [O])
        ([{"id": "777", "name": "bright"}], "changeTo/777"),
        ([{"id": "7", "name": "x"}], "changeTo/7"),
        ([{"name": "no id"}, Mood(id=4, name="ok")], "changeTo/4"),
    ],
)
def test_lcv2_plain_turn_on_command(moods: object, expected: str) -> None:
    """unverified (LC-A.9-1): never ``changeTo/99`` — that was fork fiction."""
    assert lcv2_plain_turn_on_command(moods) == expected  # type: ignore[arg-type]


def test_parse_mood_list_shapes() -> None:
    raw = '[{"id": "107", "name": "Cozy", "static": false}, {"id": 0, "name": "off"}]'
    moods = parse_mood_list(raw)
    assert [(m.id, m.name) for m in moods] == [(107, "Cozy"), (0, "off")]
    assert moods[0].raw["static"] is False
    # already parsed, entries without id/name skipped, non-list ignored
    assert parse_mood_list([{"id": 3, "name": "x"}, {"name": "y"}, "junk", {"id": "z", "name": "w"}]) == (
        Mood(id=3, name="x"),
    )
    assert parse_mood_list("not json") == ()
    assert parse_mood_list(None) == ()
    assert parse_mood_list("3633-uuid-of-state") == ()


# ---------------------------------------------------------------------------
# dimmer scaling ([O live-verified 2026-09-10])
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("percent", "min_value", "max_value", "expected"),
    [
        (0, 0, 100, 0),  # 0 means off
        (0, 50, 100, 0),
        (100, 0, 100, 100),
        (100, 50, 100, 100),
        (1, 0, 100, 1),  # 1 % must not round to 0 = off (PC-18)
        (2, 0, 100, 2),
        (1, 50, 100, 50),  # minimum of the span, floored non-zero
        (50, 50, 100, 75),
        (99, 50, 100, 100),  # 99.5 rounds (banker's) onto the span top
        (128 * 100 / 255, 50, 100, 75),  # the live-verified HA 128 case
        (50, 0, 100, 50),
        (50, 10, 10, 10),  # degenerate span sits at its one value
        (5, 0, 0, 0),
    ],
)
def test_percent_to_position(percent: float, min_value: float, max_value: float, expected: float) -> None:
    assert percent_to_position(percent, min_value, max_value) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("position", "min_value", "max_value", "expected"),
    [
        (0, 0, 100, 0),
        (50, 0, 100, 50),
        (100, 0, 100, 100),
        (75, 50, 100, 50),  # inverse of the live-verified case
        (50, 50, 100, 0),  # at the minimum: dark
        (49, 50, 100, 0),  # below the minimum: dark
        (51, 50, 100, 2),
        (1, 0, 100, 1),  # above minimum never reads off (PC-18)
        (150, 0, 100, 100),  # clamped at the top
        (60, 50, 50, 100),  # degenerate span: at/above is full
        (40, 50, 50, 0),
    ],
)
def test_position_to_percent(position: float, min_value: float, max_value: float, expected: float) -> None:
    assert position_to_percent(position, min_value, max_value) == pytest.approx(expected)


@pytest.mark.parametrize("percent", [1, 2, 30, 50, 99, 100])
@pytest.mark.parametrize(("min_value", "max_value"), [(0, 100), (50, 100), (10, 80)])
def test_dimmer_round_trip(percent: float, min_value: float, max_value: float) -> None:
    position = percent_to_position(percent, min_value, max_value)
    assert position > 0
    assert position_to_percent(position, min_value, max_value) == pytest.approx(percent, abs=1)


# ---------------------------------------------------------------------------
# colour parsing and commands ([D] grammar)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("hsv(120,100,50)", HsvColor(hue=120, saturation=100, value=50)),
        ("hsv(0, 0, 0)", HsvColor(hue=0, saturation=0, value=0)),
        ("HSV(1,2,3)", HsvColor(hue=1, saturation=2, value=3)),
        (" hsv(12.5,50,50) ", HsvColor(hue=12.5, saturation=50, value=50)),
        ("temp(80,3000)", TempColor(brightness=80, kelvin=3000)),
        ("temp(100,4483)", TempColor(brightness=100, kelvin=4483)),
        ("temp[0.85, 2700]", TempColor(brightness=0.85, kelvin=2700)),  # bracket variant [O fork]
        ("hsv(120,100)", None),  # wrong arity
        ("hsv(1,2,3,4)", None),
        ("temp(80)", None),
        ("temp(80,x)", None),
        ("lumitech(1,2,3,4)", None),  # v1 picker grammar, not ColorPickerV2
        ("junk", None),
        ("", None),
        (None, None),
        (5, None),
    ],
)
def test_parse_color(raw: object, expected: HsvColor | TempColor | None) -> None:
    assert parse_color(raw) == expected


@pytest.mark.parametrize(
    ("details", "expected"),
    [
        ({}, (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)),  # defaults [D]
        ({"TWMin": 2200, "TWMax": 6500}, (2200, 6500)),  # real device value [O]
        ({"TWMin": "2200", "TWMax": "6500"}, (2200, 6500)),  # digit strings accepted
        ({"minKelvin": 2000, "maxKelvin": 6000}, (2000, 6000)),  # v16 names [D]
        ({"TWMin": 2200, "maxKelvin": 6000}, (2200, 6000)),  # per-end fallback [I]
        ({"TWMin": 2700}, (2700, DEFAULT_MAX_KELVIN)),
        ({"TWMin": None, "TWMax": None}, (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)),
        ({"TWMin": -5, "TWMax": 0}, (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)),  # non-positive
        ({"TWMin": 6500, "TWMax": 2700}, (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)),  # nonsensical pair
        ({"TWMin": "abc"}, (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)),
        (None, (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)),
    ],
)
def test_color_temp_range(details: object, expected: tuple[int, int]) -> None:
    """unverified (LC-A.9-2)"""
    assert color_temp_range(details) == expected  # type: ignore[arg-type]


def test_color_commands_exact() -> None:
    assert hsv_command(120, 100, 50) == "hsv(120, 100, 50)"
    assert temp_command(75, 3000) == "temp(75, 3000)"


# ---------------------------------------------------------------------------
# circuit levels ([I], LC-A.9-1)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("circuit_type", "raw", "expected"),
    [
        ("Dimmer", "57", 57.0),
        ("Dimmer", 40.0, 40.0),
        ("EIBDimmer", "40", 40.0),
        ("Dimmer", "dark", None),
        ("Dimmer", None, None),
        ("Switch", 1.0, 1.0),
        ("Switch", 0.0, 0.0),
        ("Switch", 0.5, 0.0),  # anything below 1 is off for a circuit [O fork]
        ("Switch", True, 1.0),
        ("ColorPickerV2", "hsv(0,0,42)", 42.0),
        ("ColorPickerV2", "temp(30,2700)", 30.0),
        ("ColorPickerV2", "junk", None),
        ("ColorPickerV2", 1.0, None),  # picker colour must be a string
        ("Unknown", 5, 5.0),  # plain numeric fallback (fork behaviour)
    ],
)
def test_lcv2_circuit_level(circuit_type: str, raw: object, expected: float | None) -> None:
    level = lcv2_circuit_level(circuit_type, raw)
    if expected is None:
        assert level is None
    else:
        assert level == pytest.approx(expected)


# ---------------------------------------------------------------------------
# turn-on planning ([O fork], defaults unverified LC-A.9-2)
# ---------------------------------------------------------------------------


def test_plan_turn_on_precedence() -> None:
    hsv = HsvColor(hue=10, saturation=20, value=30)
    temp = TempColor(brightness=40, kelvin=2800)
    assert plan_turn_on(request_hsv=hsv, request_brightness_pct=60) == "hsv(10, 20, 60)"
    assert plan_turn_on(request_kelvin=3000, request_brightness_pct=60) == "temp(60, 3000)"
    # no request: the current colour keeps its coordinate system
    assert plan_turn_on(current=hsv, brightness_pct=55) == "hsv(10, 20, 55)"
    assert plan_turn_on(current=temp, brightness_pct=55) == "temp(55, 2800)"
    # nothing known at all: brightness-only fallthrough, never nothing (PC-03)
    assert plan_turn_on() == "setBrightness/100"
    assert plan_turn_on(request_brightness_pct=40) == "setBrightness/40"


def test_plan_temp_turn_on() -> None:
    temp = TempColor(brightness=40, kelvin=2800)
    # a plain turn-on sends setBrightness, never "On" (no on command [D])
    assert plan_temp_turn_on(current=temp) == "setBrightness/40"
    assert plan_temp_turn_on() == "setBrightness/100"
    assert plan_temp_turn_on(current=temp, request_brightness_pct=70) == "temp(70, 2800)"
    assert plan_temp_turn_on(request_kelvin=3000, request_brightness_pct=70) == "temp(70, 3000)"
    # unreported kelvin: 4000 clamped into the picker's range ([I], LC-A.9-2)
    assert plan_temp_turn_on(request_brightness_pct=70) == "temp(70, 4000)"
    assert plan_temp_turn_on(request_brightness_pct=70, kelvin_range=(2200, 3000)) == "temp(70, 3000)"
    assert plan_temp_turn_on(request_brightness_pct=70, kelvin_range=(5000, 6500)) == "temp(70, 5000)"


# ---------------------------------------------------------------------------
# LightsceneRGB helpers ([D] numbers; names [I], LC-A.9-3)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("details", "options", "raw_labels"),
    [
        ({"sceneList": ["A", "B"]}, ("A", "B"), ("A", "B")),
        ({"sceneList": ["A", "B", "A"]}, ("A", "B", "A (2)"), ("A", "B", "A")),
        ({"sceneList": {"1": "One", "2": "Two"}}, ("One", "Two"), ("One", "Two")),
        ({"sceneList": {"2": "", "10": "Ten"}}, ("Ten", "2"), ("Ten", "2")),  # key fallback, str sort [I]
        ({"sceneList": ["  ", "B"]}, ("B",), ("B",)),
        ({"sceneList": []}, (), ()),
        ({}, (), ()),
        ({"sceneList": {"a": 5}}, ("a",), ("a",)),
        (None, (), ()),
    ],
)
def test_lightscene_scene_lookup(details: object, options: tuple[str, ...], raw_labels: tuple[str, ...]) -> None:
    """unverified (LC-A.9-3)"""
    assert lightscene_scene_lookup(details) == (options, raw_labels)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1, "B"),
        (0, "A"),
        ("A", "A"),
        ("1", "B"),
        ("B ", "B"),
        (2, None),  # out of range
        (-1, None),
        (True, None),
        ("nope", None),
        (None, None),
        (3.5, None),  # int() of a float index 3 out of range
    ],
)
def test_lightscene_active_scene_option(value: object, expected: str | None) -> None:
    """unverified (LC-A.9-3)"""
    options = ("A", "B")
    raw_labels = ("A", "B")
    assert lightscene_active_scene_option(value, options, raw_labels) == expected


def test_lightscene_scene_command_follows_the_document() -> None:
    assert lightscene_scene_command(3) == "3"  # [D] {sceneNumber}
    assert lightscene_scene_command_by_name("Cinema") == "scene/Cinema"  # [I fork], LC-A.9-3
