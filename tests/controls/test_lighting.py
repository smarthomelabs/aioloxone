"""Lighting helpers, capability tables and the ``ctl-lt-*`` vectors.

Every case of ``docs/spec/vectors/controls-lighting-inputs.json`` whose id
starts with ``ctl-lt-`` runs here: the file is loaded, never retyped, and the
last test asserts the ids this module executed are exactly the ids the file
carries for lighting, so a case cannot be dropped silently.  A case's
``current`` key is prose about the pre-rewrite library and is never compared
(``docs/spec/controls/README.md`` §Vectors).

Spec: ``docs/spec/controls/lighting.md`` (§Mood ids are text tokens,
§On-state, §Commands, §Percent ↔ position rescale, §ColorPickerV2,
§Turn-on planning, §LightsceneRGB) and the shared conventions in
``docs/spec/controls/README.md``.
"""

from __future__ import annotations

import decimal
import inspect
import json
import math
import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Final, cast

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from aioloxone.controls import _shared, inputs, lighting
from aioloxone.controls.lighting import (
    ALL_ON_MOOD_ID,
    CIRCUIT_LEVEL_STATES,
    DEFAULT_MAX_KELVIN,
    DEFAULT_MIN_KELVIN,
    DEFAULT_TURN_ON_KELVIN,
    OFF_MOOD_IDS,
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
    parse_color,
    parse_mood_list,
    percent_to_position,
    plan_temp_turn_on,
    plan_turn_on,
    position_to_percent,
    temp_command,
)
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure import parse_structure
from fixtures import (
    REPOSITORY_ROOT,
    make_control,
)

VECTORS: Final[Path] = REPOSITORY_ROOT / "docs/spec/vectors/controls-lighting-inputs.json"


def vector_document() -> dict[str, Any]:
    """The vector file, loaded (the values are never retyped into this module)."""
    document: dict[str, Any] = json.loads(VECTORS.read_text(encoding="utf-8"))
    return document


def lighting_cases() -> list[dict[str, Any]]:
    """The ``ctl-lt-*`` cases, in file order."""
    return [case for case in vector_document()["cases"] if str(case["id"]).startswith("ctl-lt-")]


def build(loxone_type: str, *, details: dict[str, Any] | None = None, states: tuple[str, ...] = ()) -> Any:
    """One typed control of ``loxone_type``, built through the structure parser."""
    entry = make_control(loxone_type, details=details, states=states)
    return parse_structure({"controls": {"c1": entry}}).controls["c1"]


def _color_payload(color: HsvColor | TempColor | None) -> dict[str, Any] | None:
    """The vector spelling of a decoded colour (``kind`` plus its components)."""
    if color is None:
        return None
    if isinstance(color, HsvColor):
        return {"kind": "hsv", "hue": color.hue, "saturation": color.saturation, "value": color.value}
    return {"kind": "temp", "brightness": color.brightness, "kelvin": color.kelvin}


def _color_from_payload(payload: dict[str, Any] | None) -> HsvColor | TempColor | None:
    """The library spelling of the vector's ``last_color`` object."""
    if payload is None:
        return None
    if payload["kind"] == "hsv":
        return HsvColor(hue=payload["hue"], saturation=payload["saturation"], value=payload["value"])
    return TempColor(brightness=payload["brightness"], kelvin=payload["kelvin"])


def _refuse_word(call: Any) -> dict[str, Any]:
    """Run ``call`` and report the refusal word, or the action it produced."""
    try:
        return {"action": call()}
    except LoxoneArgumentError as exc:
        return {"error": exc.reason}


def _dimmer_position(given: dict[str, Any]) -> dict[str, Any]:
    """``command_set_position`` on a Dimmer built for the case.

    ``min``/``max`` in the case are the block's own *states*, so no builder can
    read their values; what the case pins is the 0 % spelling (``ctl-lt-009``).
    """
    control = build("Dimmer")
    return _refuse_word(lambda: control.command_set_position(given["value"]))


def _picker_brightness(given: dict[str, Any]) -> dict[str, Any]:
    control = build(str(given["type"]))
    return {"action": control.command_set_brightness(given["value"])}


def _scene_activate(given: dict[str, Any]) -> dict[str, Any]:
    return {"action": build(str(given["type"])).command_scene(given["scene_number"])}


def _scene_learn(given: dict[str, Any]) -> dict[str, Any]:
    return {"action": build(str(given["type"])).command_learn(given["scene_number"])}


def _scene_off(given: dict[str, Any]) -> dict[str, Any]:
    return {"action": build(str(given["type"])).command_off()}


def _change_mood(given: dict[str, Any]) -> dict[str, Any]:
    return _refuse_word(lambda: lighting.lcv2_change_mood_command(given["mood_ids"], given["mood_id"]))


def _hsv_build(given: dict[str, Any]) -> dict[str, Any]:
    return {"action": hsv_command(given["h"], given["s"], given["v"])}


def _on_state(given: dict[str, Any]) -> dict[str, Any]:
    return {"is_on": lcv2_is_on(given["active_moods"], given.get("master"), given.get("circuit_levels", []))}


def _plain_turn_on(given: dict[str, Any]) -> dict[str, Any]:
    return {"action": lcv2_plain_turn_on_command(given["mood_ids"])}


def _percent_position(given: dict[str, Any]) -> dict[str, Any]:
    return {"position": percent_to_position(given["percent"], given["min"], given["max"])}


def _position_percent(given: dict[str, Any]) -> dict[str, Any]:
    return {"percent": position_to_percent(given["position"], given["min"], given["max"])}


def _plan_turn_on(given: dict[str, Any]) -> dict[str, Any]:
    return {
        "action": plan_turn_on(
            current=_color_from_payload(given.get("last_color")),
            brightness_pct=given.get("brightness_pct"),
            request_hsv=_hsv(given.get("request_hsv")),
            request_kelvin=given.get("request_kelvin"),
            request_brightness_pct=given.get("request_brightness_pct"),
        ),
    }


def _plan_temp_turn_on(given: dict[str, Any]) -> dict[str, Any]:
    """``plan_temp_turn_on`` with the case's range: given bounds, or read from ``details``.

    A case carrying ``details`` (``ctl-lt-045``) takes the range the way a
    consumer does, through :func:`color_temp_range`, so the validity rule sits
    on the path the vector pins.
    """
    if "details" in given:
        bounds: tuple[int, int] | None = color_temp_range(given["details"])
    else:
        bounds = (given["tw_min"], given["tw_max"]) if "tw_min" in given else None
    return {
        "action": plan_temp_turn_on(
            current=_temp(given.get("last_color")),
            brightness_pct=given.get("brightness_pct"),
            request_kelvin=given.get("request_kelvin"),
            request_brightness_pct=given.get("request_brightness_pct"),
            **({"kelvin_range": bounds} if bounds is not None else {}),
        ),
    }


def _kelvin_range(given: dict[str, Any]) -> dict[str, Any]:
    return {"ranges": [list(color_temp_range(details)) for details in given["details"]]}


def _presence(given: dict[str, Any]) -> dict[str, Any]:
    control = build("LightControllerV2")
    return {"results": [control.decode("presence", mask) for mask in given["presence"]]}


def _mood_id(given: dict[str, Any]) -> dict[str, Any]:
    if "value" in given:
        return {"text": lcv2_mood_id(given["value"])}
    return {"texts": [lcv2_mood_id(value) for value in given["values"]]}


def _mood_list(given: dict[str, Any]) -> dict[str, Any]:
    return {"ids": [mood.id for mood in parse_mood_list(given["raw"])]}


def _hsv(payload: dict[str, Any] | None) -> HsvColor | None:
    """The library spelling of the vector's ``request_hsv`` object."""
    return None if payload is None else HsvColor(**payload)


def _temp(payload: dict[str, Any] | None) -> TempColor | None:
    """The library spelling of the vector's ``temp``-shaped ``last_color``."""
    return None if payload is None else TempColor(**payload)


#: ``given.op`` → the runner that answers in the shape of ``expect``.
RUNNERS: Final[dict[str, Any]] = {
    "command_set_position": _dimmer_position,
    "command_set_brightness": _picker_brightness,
    "command_scene": _scene_activate,
    "command_scene_learn": _scene_learn,
    "command_off": _scene_off,
    "command_change_mood": _change_mood,
    "command_hsv": _hsv_build,
    "is_on": _on_state,
    "plan_turn_on_mood": _plain_turn_on,
    "percent_to_position": _percent_position,
    "position_to_percent": _position_percent,
    "plan_turn_on": _plan_turn_on,
    "plan_temp_turn_on": _plan_temp_turn_on,
    "color_temp_range": _kelvin_range,
    "presence_allowed": _presence,
    "lcv2_mood_id": _mood_id,
    "parse_mood_list": _mood_list,
}


def _run_state_shape(given: dict[str, Any]) -> Any:
    """A case with no ``op``: one of the state-read shapes of §States and details."""
    if "text" in given and "state" in given:
        control = build(str(given["type"]))
        return _color_payload(control.decode(str(given["state"]), given["text"]))
    if "values" in given and "state" in given:
        control = build(str(given["type"]))
        return {"results": [control.decode(str(given["state"]), raw) for raw in given["values"]]}
    if "circuit_type" in given:
        return {"level": lcv2_circuit_level(str(given["circuit_type"]), given["level_text"])}
    return {"is_on": lcv2_is_on(given["active_moods"], given["master"], given["circuit_levels"])}


def run_case(case: dict[str, Any]) -> Any:
    """Evaluate one lighting vector and answer in the shape of its ``expect``."""
    given: dict[str, Any] = case["given"]
    op = given.get("op")
    if op is None:
        return _run_state_shape(given)
    runner = RUNNERS.get(str(op))
    if runner is None:
        msg = f"no runner for vector {case['id']} (op={op!r})"
        raise AssertionError(msg)
    return runner(given)


CASES: Final[list[dict[str, Any]]] = lighting_cases()


@pytest.mark.parametrize("case", CASES, ids=[str(case["id"]) for case in CASES])
def test_vector_case(case: dict[str, Any]) -> None:
    """The vector's ``expect`` holds, byte-exact for wire strings."""
    assert run_case(case) == case["expect"]


def test_every_lighting_vector_is_executed() -> None:
    """No ``ctl-lt-*`` case can be dropped, and none can pass without a runner.

    Two ways a vector file stops being evidence are checked here: an id that
    never reaches the parametrised run, and an ``op`` no runner implements (the
    runner table would answer for it without touching the library).  Both are
    read from the file on disk rather than from run history, so the check holds
    under ``-k`` and ``-x`` selection too.
    """
    on_disk = [case for case in vector_document()["cases"] if str(case["id"]).startswith("ctl-lt-")]
    assert on_disk, "the lighting vector file carries no ctl-lt-* cases"
    assert {str(case["id"]) for case in on_disk} == {str(case["id"]) for case in CASES}
    ops = {str(case["given"]["op"]) for case in on_disk if case["given"].get("op") is not None}
    assert sorted(ops - set(RUNNERS)) == []


# ---------------------------------------------------------------------------
# Capability tables (§Improvements §5.3: pin the tables so file and code cannot drift)
# ---------------------------------------------------------------------------


def test_mood_id_tables_are_texts() -> None:
    """The off table and the all-on id are **texts**, both spellings [D §LCV2]."""
    assert frozenset({"0", "ID0", "778", "ID778"}) == OFF_MOOD_IDS
    assert ALL_ON_MOOD_ID == "777"
    assert all(isinstance(token, str) for token in OFF_MOOD_IDS)


def test_circuit_level_state_table() -> None:
    """The circuit types that carry a level, and the state that carries it [D §LCV2 Subcontrols]."""
    assert dict(CIRCUIT_LEVEL_STATES) == {
        "Dimmer": "position",
        "EIBDimmer": "position",
        "ColorPickerV2": "color",
        "Switch": "active",
    }


def test_kelvin_and_brightness_defaults() -> None:
    """Documented defaults: 2700/6500 K, and full scale when nothing was reported."""
    assert (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN) == (2700, 6500)
    assert DEFAULT_TURN_ON_KELVIN == 4000


def test_lcv2_plain_turn_on_accepts_the_three_element_shapes() -> None:
    """A mood element may be a ``Mood`` or a raw ``moodList`` entry; a bare id too.

    The bare-id shapes arrive from the vectors (``ctl-lt-022…024``), whose JSON
    is untyped; the declared parameter is ``Mood | Mapping`` because that is
    what the shipped interface promises, so the typed call below uses those two
    shapes and the vector runner covers the third.
    """
    moods: list[Mood | Mapping[str, object]] = [Mood(id="2", name="Cozy"), {"id": "ID3", "name": "Party"}]
    assert lcv2_plain_turn_on_command(moods) == "changeTo/2"
    assert lcv2_plain_turn_on_command(None) == "plus"
    assert lcv2_plain_turn_on_command(()) == "plus"


def test_the_all_on_mood_is_found_under_both_spellings() -> None:
    """``777`` and ``ID777`` are the same mood (§Mood ids are text tokens).

    A token-spelled project holds ``ID777``; matching only the numeric spelling
    the document writes would skip the all-on mood and play the first ordinary
    mood instead — a different room atmosphere, not a near miss (**LC-A.9-1**).
    When a list carries both spellings, the documented numeric one is played.
    """
    all_on = Mood(id="ID777", name="All on")
    relaxed = Mood(id="ID1", name="Relaxed")
    assert lcv2_plain_turn_on_command([all_on]) == "changeTo/ID777"
    assert lcv2_plain_turn_on_command([relaxed, all_on]) == "changeTo/ID777"
    assert (
        lcv2_plain_turn_on_command([{"id": "ID1", "name": "Relaxed"}, {"id": "ID777", "name": "All on"}])
        == "changeTo/ID777"
    )
    assert lcv2_plain_turn_on_command([all_on, Mood(id="777", name="All on, numeric")]) == "changeTo/777"


# ---------------------------------------------------------------------------
# Mood ids: the single normaliser (§Mood ids are text tokens)
# ---------------------------------------------------------------------------


@given(st.one_of(st.integers(min_value=-10_000, max_value=10_000), st.integers().map(float), st.text()))
def test_mood_id_normaliser_is_idempotent(value: object) -> None:
    """Normalising twice is normalising once: the text is a fixed point."""
    once = lcv2_mood_id(value)
    assert lcv2_mood_id(once) == once


@given(
    st.booleans()
    | st.none()
    | st.lists(st.integers())
    | st.floats(allow_infinity=False).filter(lambda value: not value.is_integer())
    | st.just("")
    | st.just("   "),
)
def test_mood_id_reads_no_information(value: object) -> None:
    """A boolean, a container, a blank string, a fraction and ``None`` are no id [S rule 4]."""
    assert lcv2_mood_id(value) is None
    assert lcv2_mood_is_off(value) is False


def test_mood_id_keeps_token_case_and_leading_zeroes() -> None:
    """Nothing coerces through ``int``: ``007`` stays ``007``, ``id1`` keeps its case."""
    assert lcv2_mood_id("007") == "007"
    assert lcv2_mood_id(" id1 ") == "id1"
    assert lcv2_mood_is_off("ID0") is True
    assert lcv2_mood_is_off("id0") is False  # the table holds the documented spellings only


def test_parse_mood_list_keeps_named_entries_and_drops_the_unreadable() -> None:
    """An entry without a usable id is dropped; the rest keep order and raw payload [D §LCV2 4090]."""
    raw = '[{"id":"ID1","name":"Cozy","shortName":"C"},{"id":true,"name":"Junk"}]'
    moods = parse_mood_list(raw)
    assert [mood.id for mood in moods] == ["ID1"]
    assert moods[0].name == "Cozy"
    assert moods[0].raw["shortName"] == "C"


def test_parse_mood_list_drops_an_entry_without_a_name() -> None:
    """An id alone is not a mood: the entry needs a text ``name`` as well [S].

    The document describes a ``moodList`` entry as carrying ``name``, ``id`` and
    the rest [D §LCV2 4090-4124] but never says what a nameless entry means, so
    the reader keeps only what it can name — a missing name, a null name and a
    numeric name are all *no mood*, and the moods around them survive in array
    order.
    """
    raw = json.dumps(
        [
            {"id": "ID1"},
            {"id": "ID2", "name": None},
            {"id": "ID3", "name": 7},
            {"id": "ID4", "name": "Named"},
        ],
    )
    moods = parse_mood_list(raw)
    assert [(mood.id, mood.name) for mood in moods] == [("ID4", "Named")]


def test_the_layer_reads_whole_numbers_in_one_place() -> None:
    """One whole-number read for the layer, used by both family modules [S].

    An id, a scene number, a mask: each is counted in whole units, and a second
    copy of the read is a second place where a fraction could start rounding.
    So the shared function is what both modules bind, neither keeps a private
    variant, and the mask reader is the same read under its mask name.
    """
    for family in (lighting, inputs):
        assert vars(family)["whole_number"] is _shared.whole_number
        assert "_whole_number" not in vars(family)
        assert "_local_whole_number" not in vars(family)
        # the read itself lives in one file: neither family spells is_integer()
        assert "is_integer" not in inspect.getsource(family)
    assert _shared.bits_of("3") == _shared.whole_number("3") == 3
    assert _shared.whole_number(2.5) is None
    flag: object = True
    assert _shared.whole_number(flag) is None
    assert _shared.whole_number(" 4 ") == 4
    assert _shared.whole_number(-1) == -1  # a state's own -1 reading survives the read


@pytest.mark.parametrize("raw", [None, "", "not json", "[]", "{}", 5, b"[1,2]"])
def test_parse_mood_list_never_raises(raw: object) -> None:
    """Malformed or absent mood text is an empty tuple, never an exception."""
    assert parse_mood_list(raw) == ()


# ---------------------------------------------------------------------------
# On-state decision order (§On-state)
# ---------------------------------------------------------------------------


def test_mood_axis_beats_the_circuit_axis() -> None:
    """A non-off mood decides on even when every circuit reads 0."""
    assert lcv2_is_on(["2"], 0.0, [0.0, 0.0]) is True


def test_circuit_axis_beats_master() -> None:
    """The circuits decide before the master brightness is consulted."""
    assert lcv2_is_on(None, 100.0, [0.0]) is False
    assert lcv2_is_on(None, 0.0, [None, 5.0]) is True


def test_master_axis_decides_only_when_no_circuit_level_is_known() -> None:
    """§On-state step 3 runs when no circuit said anything (README §Value reading 5).

    An empty circuit set and a set of "no information" levels are the same
    silence: in both cases the master level is the last fact left, and a zero
    master reads *off* rather than unknown.
    """
    assert lcv2_is_on(None, 100.0, []) is True
    assert lcv2_is_on(None, 0.0, []) is False
    assert lcv2_is_on(None, 42.0, [None, None]) is True
    assert lcv2_is_on(None, 0.0, [None]) is False


def test_missing_moods_is_not_the_empty_list() -> None:
    """``None`` and ``[]`` are both *no mood information*: the order falls through."""
    assert lcv2_is_on(None, None, []) is None
    assert lcv2_is_on([], None, []) is None


def test_unreadable_mood_never_asserts_on() -> None:
    """One element that will not normalise drops the whole mood read (§Mood ids)."""
    assert lcv2_is_on(["ID1", True], 100.0, [0.0]) is False


# ---------------------------------------------------------------------------
# Colour grammar: the encode/decode pair (§ColorPickerV2)
# ---------------------------------------------------------------------------


@given(
    hue=st.floats(min_value=-1000, max_value=1000, allow_nan=False, allow_infinity=False),
    saturation=st.floats(min_value=-1000, max_value=1000, allow_nan=False, allow_infinity=False),
    value=st.floats(min_value=-1000, max_value=1000, allow_nan=False, allow_infinity=False),
)
@example(hue=370.0, saturation=120.0, value=50.0)
@example(hue=0.0, saturation=0.0, value=0.0)
def test_hsv_round_trip_through_the_builder_and_reader(hue: float, saturation: float, value: float) -> None:
    """``hsv_command`` clamps to the documented domain and its output reads back [D §ColorPickerV2 2261]."""
    command = hsv_command(hue, saturation, value)
    assert command.startswith("hsv(")
    assert ", " not in command  # the documented unspaced separator (LC-R.2c-2 flip point)
    decoded = parse_color(command)
    assert isinstance(decoded, HsvColor)
    assert 0 <= decoded.hue <= 360
    assert 0 <= decoded.saturation <= 100
    assert 0 <= decoded.value <= 100
    expected_hue = min(max(hue, 0.0), 360.0)
    assert math.isclose(decoded.hue, expected_hue, rel_tol=1e-9, abs_tol=1e-9)


@given(
    brightness=st.floats(min_value=-50, max_value=150, allow_nan=False, allow_infinity=False),
    kelvin=st.integers(min_value=1000, max_value=10000),
)
def test_temp_round_trip_through_the_builder_and_reader(brightness: float, kelvin: int) -> None:
    """``temp_command`` clamps brightness to 0-100 and its output reads back."""
    decoded = parse_color(temp_command(brightness, kelvin))
    assert isinstance(decoded, TempColor)
    assert decoded.kelvin == kelvin
    # The shared shortest-form number rule keeps twelve decimals, so a
    # sub-normal brightness is the number the wire can carry, not the float.
    assert math.isclose(decoded.brightness, min(max(brightness, 0.0), 100.0), abs_tol=1e-9)


@given(st.text(max_size=40))
def test_parse_color_never_raises(text: str) -> None:
    """Arbitrary text is either a colour or no information — never an error [S rule 3]."""
    assert parse_color(text) is None or isinstance(parse_color(text), (HsvColor, TempColor))


@pytest.mark.parametrize("text", ["hsv(210, 50, 80)", "HSV(210,50,80)", " hsv(210,50,80) "])
def test_colour_read_tolerates_spaces_and_case(text: str) -> None:
    """Reads tolerate the spaced spelling the documents use [D §LightsceneRGB 4262]."""
    colour = parse_color(text)
    assert isinstance(colour, HsvColor)
    assert (colour.hue, colour.saturation, colour.value) == (210.0, 50.0, 80.0)


def test_colour_rejects_a_partial_or_unparsable_grammar() -> None:
    """Wrong arity or a non-number is no information; a reading is never clamped.

    The component domain (hue 0-360, saturation and value 0-100) is the
    **builder's** clamp domain (README §Arguments out of range); a state that
    reports something outside it is still a reading, so the reader passes it
    and the consumer decides — clamping on read would invent a value.
    """
    for text in ["hsv(1,2)", "hsv(1,2,3,4)", "hsv(a,2,3)", "temp(50)", "temp(1,2,3)", "nonsense", ""]:
        assert parse_color(text) is None, text
    assert parse_color("hsv(400,50,50)") == HsvColor(hue=400.0, saturation=50.0, value=50.0)


def test_colour_state_grammar_is_the_only_shape_read() -> None:
    """Anything that is not the documented text grammar is no information."""
    assert parse_color(HsvColor(hue=1.0, saturation=2.0, value=3.0)) is None
    assert parse_color(["hsv(1,2,3)"]) is None
    assert parse_color(None) is None


# ---------------------------------------------------------------------------
# Percent ↔ position rescale (§Percent ↔ position rescale, owner decision N7)
# ---------------------------------------------------------------------------


def test_zero_percent_never_enters_the_min_dead_band() -> None:
    """0 % rescales to 0.0 whatever the circuit's minimum is (N7)."""
    assert percent_to_position(0, 10, 90) == 0.0
    assert percent_to_position(0, 50, 100) == 0.0


def test_rescale_passes_through_without_bounds() -> None:
    """A circuit that reports no bounds keeps the consumer's number."""
    assert percent_to_position(37.5, 0, 0) == 37.5
    assert position_to_percent(37.5, 0, 0) == 37.5


def test_set_position_is_bounded_by_the_block_not_by_an_invented_hundred() -> None:
    """Position is on the block's own scale (§Dimmer): a 0-255 circuit gets 255.

    The old clamp at 100 rewrote full scale on such a circuit to 39 %; the
    documented clamp is the server's own over-max → max on the block scale
    [D §Dimmer 2465-2466], and percent clamping belongs to
    :func:`percent_to_position` (review m17).
    """
    dimmer = build("Dimmer")
    assert dimmer.command_set_position(255) == "255"
    assert dimmer.command_set_position(percent_to_position(100, 0, 255)) == "255"


@given(
    percent=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
    low=st.floats(min_value=0.0, max_value=40.0, allow_nan=False, allow_infinity=False),
    span=st.floats(min_value=1.0, max_value=60.0, allow_nan=False, allow_infinity=False),
)
def test_rescale_round_trip(percent: float, low: float, span: float) -> None:
    """Percent → position → percent is the identity above 0, with no rounding loss."""
    high = low + span
    position = percent_to_position(percent, low, high)
    if percent == 0:
        assert position == 0.0
    else:
        assert math.isclose(position_to_percent(position, low, high), percent, rel_tol=1e-9, abs_tol=1e-9)


# ---------------------------------------------------------------------------
# Turn-on planning (§Turn-on planning, owner decision N7)
# ---------------------------------------------------------------------------


def test_explicit_zero_brightness_survives_the_fallback_chain() -> None:
    """N7: an explicit 0 % is honoured by "was it provided", never by truthiness."""
    last = HsvColor(hue=10, saturation=20, value=30)
    request = HsvColor(hue=10, saturation=20, value=30)
    assert plan_turn_on(current=last, request_hsv=request, request_brightness_pct=0) == "hsv(10,20,0)"
    # The current colour keeps its coordinate system before the brightness-only
    # branch is reached (§Turn-on planning), so this is still an hsv command.
    assert plan_turn_on(current=last, request_brightness_pct=0) == "hsv(10,20,0)"
    assert plan_turn_on(current=None, request_brightness_pct=0) == "setBrightness/0"
    assert plan_temp_turn_on(request_kelvin=4000, request_brightness_pct=0) == "temp(0,4000)"


def test_brightness_axis_owns_the_v_component() -> None:
    """The requested colour's own ``v`` is replaced, never consulted as a fallback."""
    assert plan_turn_on(request_hsv=HsvColor(hue=10, saturation=20, value=30)) == "hsv(10,20,100)"
    assert plan_turn_on(current=TempColor(brightness=55, kelvin=3000)) == "temp(100,3000)"
    assert plan_turn_on(current=TempColor(brightness=55, kelvin=3000), brightness_pct=55) == "temp(55,3000)"


def test_hsv_current_keeps_its_coordinate_system() -> None:
    """A turn-on from an ``hsv`` state stays ``hsv``; from ``temp`` it stays ``temp``."""
    assert plan_turn_on(current=HsvColor(hue=10, saturation=20, value=30)) == "hsv(10,20,100)"
    assert plan_turn_on(current=TempColor(brightness=60, kelvin=3000)) == "temp(100,3000)"
    # Nothing known about a colour at all → the brightness-only route, never nothing.
    assert plan_turn_on(current=None, brightness_pct=45) == "setBrightness/45"


def test_temperature_precedence_and_clamp() -> None:
    """Requested colour wins, then temperature; kelvin clamps into the picker range."""
    assert plan_turn_on(current=None, request_kelvin=4000, request_brightness_pct=65) == "temp(65,4000)"
    assert plan_temp_turn_on(request_kelvin=4000, kelvin_range=(2200, 3000)) == "temp(100,3000)"
    assert plan_temp_turn_on(request_kelvin=None) == f"temp(100,{DEFAULT_TURN_ON_KELVIN})"


def test_color_temp_range_key_order() -> None:
    """``TWMin``/``TWMax`` first, then the v16 pair, then the defaults (LC-A.9-2)."""
    assert color_temp_range({"TWMin": 2200}) == (2200, DEFAULT_MAX_KELVIN)
    assert color_temp_range({"minKelvin": 2500, "maxKelvin": 6000}) == (2500, 6000)
    assert color_temp_range({"TWMax": "not a number", "maxKelvin": 5000}) == (DEFAULT_MIN_KELVIN, 5000)
    assert color_temp_range({}) == (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)


def test_color_temp_range_rejects_a_bound_that_is_not_above_zero() -> None:
    """A zero end falls back to that end's default only (§ColorPickerV2 kelvin range validity)."""
    assert color_temp_range({"TWMin": 0}) == (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)
    assert color_temp_range({"TWMin": 0, "TWMax": 5000}) == (DEFAULT_MIN_KELVIN, 5000)
    assert color_temp_range({"TWMax": 0, "TWMin": 3000}) == (3000, DEFAULT_MAX_KELVIN)


def test_color_temp_range_falls_through_a_negative_bound_to_the_v16_key() -> None:
    """A negative ``TWMin`` is no information, so ``minKelvin`` answers for that end."""
    assert color_temp_range({"TWMin": -5, "minKelvin": 3000}) == (3000, DEFAULT_MAX_KELVIN)
    assert color_temp_range({"TWMax": -1, "maxKelvin": 5000}) == (DEFAULT_MIN_KELVIN, 5000)
    assert color_temp_range({"TWMin": -5, "minKelvin": -3}) == (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)


def test_color_temp_range_rejects_an_inverted_or_empty_pair() -> None:
    """``low >= high`` is not a range: both defaults are used instead."""
    assert color_temp_range({"TWMin": 6500, "TWMax": 2700}) == (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)
    assert color_temp_range({"TWMin": 4000, "TWMax": 4000}) == (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)
    # A lone end checked against the other end's default.
    assert color_temp_range({"TWMin": 7000}) == (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)
    assert color_temp_range({"TWMax": 2000}) == (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)


def test_an_inverted_range_no_longer_pins_a_request_to_one_end() -> None:
    """A 3000 K request on an inverted report goes out as 3000, not ``temp(100,2700)``."""
    kelvin_range = color_temp_range({"TWMin": 6500, "TWMax": 2700})
    assert plan_temp_turn_on(request_kelvin=3000, kelvin_range=kelvin_range) == "temp(100,3000)"


# ---------------------------------------------------------------------------
# The refusal rule for enumerations (README §Arguments out of range)
# ---------------------------------------------------------------------------


def test_change_mood_refuses_an_id_outside_the_block_list() -> None:
    """An id the block does not hold never reaches the wire (`ctl-lt-025`)."""
    with pytest.raises(LoxoneArgumentError) as excinfo:
        lighting.lcv2_change_mood_command(["0", "2"], 99)
    assert excinfo.value.reason == "argument_out_of_range"
    assert isinstance(excinfo.value, ValueError)


def test_change_mood_refuses_a_token_with_a_separator() -> None:
    """A mood token containing ``/`` would change the route shape, so it refuses."""
    with pytest.raises(LoxoneArgumentError) as excinfo:
        lighting.lcv2_change_mood_command(None, "ID1/x")
    assert excinfo.value.reason == "argument_out_of_range"
    assert lighting.lcv2_change_mood_command(None, "ID1") == "changeTo/ID1"


def test_scene_number_refuses_a_number_the_block_does_not_offer() -> None:
    """A scene outside the block's own list refuses; a block that reports none accepts."""
    listed = build("LightsceneRGB", details={"sceneList": {"1": "Warm", "3": "Cool"}})
    assert listed.command_scene(3) == "3"
    with pytest.raises(LoxoneArgumentError) as excinfo:
        listed.command_scene(9)
    assert excinfo.value.reason == "argument_out_of_range"
    assert build("LightsceneRGB").command_scene(9) == "9"  # no list reported → nothing to check
    assert lighting.lightscene_scene_lookup({}) == ((), ())


def test_scene_keys_are_normalised_to_whole_numbers() -> None:
    """Review m23: a mapping key may arrive spelled ``"1.0"`` or ``" 2"``.

    The list is an enumeration of scene *numbers*, so the ids the block
    offers and the membership check of ``command_scene`` both use the
    canonical whole-number spelling; a first-wins dedup keeps the id→label
    pairing when two spellings name the same scene.
    """
    listed = build("LightsceneRGB", details={"sceneList": {"1.0": "Warm", " 2": "Cool"}})
    assert listed.scene_options() == (("1", "2"), ("Warm", "Cool"))
    assert listed.command_scene(1) == "1"
    assert listed.command_scene(2) == "2"
    with pytest.raises(LoxoneArgumentError) as excinfo:
        listed.command_scene(3)
    assert excinfo.value.reason == "argument_out_of_range"
    doubled = build("LightsceneRGB", details={"sceneList": {"1": "Warm", "1.0": "Mild"}})
    assert doubled.scene_options() == (("1",), ("Warm",))


def test_scene_keys_keep_the_valid_label_and_the_integer_identity() -> None:
    """Review L.5b item 2 (m23): a malformed near-integer key must not merge.

    ``{"1.0000000000000001": "Fractional", "1": "Whole"}`` carries two
    distinct keys; rounding the first through a float would hand scene 1 the
    wrong label.  The key is read with exact integrality, so the malformed
    one names no scene and the valid one keeps its own label; two exact ids
    that only a float would collapse stay distinct as well.
    """
    listed = build("LightsceneRGB", details={"sceneList": {"1.0000000000000001": "Fractional", "1": "Whole"}})
    assert listed.scene_options() == (("1",), ("Whole",))
    assert listed.command_scene(1) == "1"
    wide = build("LightsceneRGB", details={"sceneList": {"9007199254740992": "Low", "9007199254740993": "High"}})
    assert wide.scene_options() == (("9007199254740992", "9007199254740993"), ("Low", "High"))


def test_a_scene_id_past_2_53_stays_exact_through_the_command_and_the_label() -> None:
    """Review L.5c item 2: a scene id above ``2**53`` keeps its exact integer.

    The wire spelling of ``command_scene`` went through the general number
    format, which rounds past ``2**53``: scene 9007199254740993
    (``2**53 + 1``) was sent as 9007199254740992 — the neighbour this list
    also offers — and the ``activeScene`` label join answered both ids with
    the same label.  The id is now spelled and read exactly, through the
    shared segment builder of activate and learn alike.
    """
    listed = build("LightsceneRGB", details={"sceneList": {"9007199254740992": "Low", "9007199254740993": "High"}})
    assert listed.command_scene(9007199254740993) == "9007199254740993"
    assert listed.command_learn(9007199254740993) == "9007199254740993/learn"
    numbers, labels = listed.scene_options()
    assert lighting.lightscene_active_scene_option(9007199254740993, numbers, labels) == "High"
    assert lighting.lightscene_active_scene_option(9007199254740992, numbers, labels) == "Low"
    # the decoded state keeps the id exactly, so the consumer's join cannot alias either
    assert listed.decode("activeScene", 9007199254740993) == 9007199254740993
    assert listed.decode("activeScene", "9007199254740993") == 9007199254740993


def test_an_oversized_scene_key_is_skipped_and_its_neighbour_kept() -> None:
    """Review L.5c item 4: a key whose spelling explodes is skipped, not fatal.

    ``"1e5000"`` is exactly integral to :class:`decimal.Decimal`, but the
    integer it names cannot be spelled inside the interpreter's own
    integer-string limit — reading the list used to raise that ``ValueError``
    and take the valid neighbour key with it.  The expansion is bounded
    before the conversion now, so the oversized key names no scene and scene
    1 stays usable, on the read side and in the command check alike.
    """
    listed = build("LightsceneRGB", details={"sceneList": {"1e5000": "Oversized", "1": "Whole"}})
    assert listed.scene_options() == (("1",), ("Whole",))
    assert listed.command_scene(1) == "1"
    numbers, labels = listed.scene_options()
    assert lighting.lightscene_active_scene_option("1e5000", numbers, labels) is None
    assert listed.decode("activeScene", "1e5000") is None


def test_an_unlimited_interpreter_keeps_the_scene_list() -> None:
    """Review L.5c-final item 1: ``sys.get_int_max_str_digits() == 0`` means *no limit*.

    An interpreter started with ``PYTHONINTMAXSTRDIGITS=0`` read as a bound of
    zero digits refused every id, so the whole list — the valid neighbour of
    an oversized key included — read as empty.  The bound now falls back to
    CPython's default; a fresh interpreter, since the setting is read at start.
    """
    probe = (
        "from aioloxone.controls import lighting\n"
        "lookup = lighting.lightscene_scene_lookup({'sceneList': {'1e5000': 'Oversized', '1': 'Whole'}})\n"
        "assert lookup == (('1',), ('Whole',)), lookup\n"
        "assert lighting.lightscene_active_scene_option(1, *lookup) is not None\n"
    )
    env = {**os.environ, "PYTHONINTMAXSTRDIGITS": "0"}
    completed = subprocess.run(
        [sys.executable, "-c", probe], env=env, capture_output=True, text=True, timeout=60, check=False
    )
    assert completed.returncode == 0, completed.stderr


def test_a_float_scene_reads_under_a_trapping_decimal_context() -> None:
    """Review L.5c-final item 2: the exact float conversion is intentional.

    ``Decimal(1.0)`` signals ``FloatOperation``, and a caller whose decimal
    context traps it saw ``decode("activeScene", 1.0)`` raise; the reader
    converts a float with ``Decimal.from_float`` now.
    """
    listed = build("LightsceneRGB", details={"sceneList": {"1": "Whole"}})
    with decimal.localcontext() as context:
        context.traps[decimal.FloatOperation] = True
        assert listed.decode("activeScene", 1.0) == 1
        assert listed.decode("activeScene", 1.5) is None


def test_a_negative_scene_number_never_reaches_the_wire() -> None:
    """The bare builder refuses a number no scene numbering produces (README §Arguments out of range).

    The block-level check above needs a reported scene list to miss against; this
    builder has nothing to compare with, so the sign is all it has — and a block
    that reports no list would otherwise send ``-1`` and hear ``Code 200`` back.
    """
    with pytest.raises(LoxoneArgumentError) as excinfo:
        lighting.lightscene_scene_command(-1)
    assert excinfo.value.reason == "argument_out_of_range"
    assert lighting.lightscene_scene_command(0) == "0"  # 0 is unusual but not impossible
    assert lighting.lightscene_scene_command(12) == "12"


@pytest.mark.parametrize("not_a_number", [float("nan"), float("inf"), float("-inf"), True, False])
def test_every_number_argument_is_refused_before_the_wire(not_a_number: float) -> None:
    """No builder spells ``nan``, ``±inf`` or a boolean: the check refuses first.

    README §Value reading rule 3 calls a non-finite number *no information* on
    the read side, and §Arguments out of range gives the word
    ``argument_out_of_range`` on the write side.  A clamp cannot rescue such a
    value — ``nan`` compares false against every bound so it passes a clamp
    untouched, and ``+inf`` is silently rewritten into whichever bound it hits —
    so the check sits ahead of the clamp, in the shared
    :func:`aioloxone.controls._shared.number_argument`, and every builder here
    runs its number through it.  A boolean is refused on rule 2's ground, a
    boolean is not a number, never ``True`` on the wire (finding L-M13).
    Each builder of the layer gets its own line below, because each has its
    own domain and its own way to go wrong.
    """
    picker = build("ColorPickerV2", details={"TWMin": 2700, "TWMax": 6500})
    dimmer = build("Dimmer", states=("position", "min", "max"))
    every_call: dict[str, Callable[[], object]] = {
        "percent_to_position": lambda: percent_to_position(not_a_number, 10, 90),
        "hsv_command.hue": lambda: hsv_command(not_a_number, 50, 50),
        "hsv_command.saturation": lambda: hsv_command(10, not_a_number, 50),
        "hsv_command.value": lambda: hsv_command(10, 50, not_a_number),
        "temp_command.brightness": lambda: temp_command(not_a_number, 4000),
        "temp_command.kelvin": lambda: temp_command(50, cast("int", not_a_number)),
        "plan_turn_on.requested": lambda: plan_turn_on(request_brightness_pct=not_a_number),
        "plan_turn_on.last_known": lambda: plan_turn_on(brightness_pct=not_a_number),
        "plan_turn_on.request_hsv": lambda: plan_turn_on(request_hsv=HsvColor(hue=not_a_number, saturation=1, value=1)),
        "plan_temp_turn_on": lambda: plan_temp_turn_on(request_kelvin=4000, request_brightness_pct=not_a_number),
        "Dimmer.command_set_position": lambda: dimmer.command_set_position(not_a_number),
        "picker.command_hsv": lambda: picker.command_hsv(10, 50, not_a_number),
        "picker.command_temp": lambda: picker.command_temp(not_a_number, 4000),
        "picker.command_temp.kelvin": lambda: picker.command_temp(50, cast("int", not_a_number)),
        "plan_temp_turn_on.kelvin": lambda: plan_temp_turn_on(request_kelvin=cast("int", not_a_number)),
        "picker.command_set_brightness": lambda: picker.command_set_brightness(not_a_number),
        "format_wire_number": lambda: _shared.format_wire_number(not_a_number),
    }
    for name, call in every_call.items():
        with pytest.raises(LoxoneArgumentError) as excinfo:
            call()
        assert excinfo.value.reason == "argument_out_of_range", name
        expected = (
            f"a boolean is not a command number: {not_a_number!r}"
            if isinstance(not_a_number, bool)
            else f"{not_a_number!r} is not a finite number"
        )
        assert excinfo.value.args[0] == expected, name


@pytest.mark.parametrize("not_kelvin", [float("nan"), float("inf"), float("-inf")])
def test_kelvin_is_refused_before_it_can_move(not_kelvin: float) -> None:
    """A colour temperature that is not a finite number never reaches the wire.

    The kelvin argument passes two steps that can each move it, and both used to
    be able to: the builder spelled it straight into the segment, so ``nan``
    left as ``temp(50,nan)``, and the picker clamped it before anything asked
    whether it was a number, so ``+inf`` became the picker's own maximum — a
    plausible-looking ``temp(50,6500)`` that a ``Code 200`` would have confirmed
    and nothing read back (AGENTS.md rule 7).  Kelvin now takes the same route
    as every other number of this layer: the shared argument check refuses first
    (README §Arguments out of range), the clamp only ever sees a real point on
    the scale, and the shared formatter is the last gate (§Numbers on the wire).
    The annotation is :class:`int` because a picker reports whole kelvin; a
    consumer that computed its temperature in floats must still not be able to
    write ``nan`` into a command, so the test hands over the float deliberately.
    """
    picker = build("ColorPickerV2", details={"TWMin": 2700, "TWMax": 6500})
    impossible = cast("int", not_kelvin)
    for name, command in (
        ("temp_command", lambda: temp_command(50, impossible)),
        ("ColorPickerV2.command_temp", lambda: picker.command_temp(50, impossible)),
        ("plan_turn_on", lambda: plan_turn_on(request_kelvin=impossible)),
        ("plan_temp_turn_on", lambda: plan_temp_turn_on(request_kelvin=impossible)),
    ):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            command()
        assert excinfo.value.reason == "argument_out_of_range", name
        assert excinfo.value.args[0] == f"{not_kelvin!r} is not a finite number", name
    # The refusal sits ahead of the clamp, it does not replace it: a finite
    # temperature outside the picker's reported range is still clamped, not
    # refused (`ctl-lt-027`, `ctl-lt-028`).
    assert picker.command_temp(50, 10000) == "temp(50,6500)"
    assert picker.command_temp(50, 100) == "temp(50,2700)"
