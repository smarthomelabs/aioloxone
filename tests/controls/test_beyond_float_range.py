"""Numbers beyond the float range answer with the library's typed refusal, never a bare error.

Backlog L.5e / review L.5c item 5: an integer past the float range (``10**400``)
used to raise a bare ``OverflowError`` out of
:func:`aioloxone.controls._shared.format_wire_number`; the float-string form
(``"1e309"``) and the ``Decimal`` form (``Decimal("1e309")``) were already
refused typed there, with ``argument_out_of_range``, while the scene
builder's sign check raised a bare ``TypeError`` for any text — a scene listed
as ``"1e309"`` kept its command broken even after the list read the key.  The
shared gates now spell an exact integer from its own digits, up to the
interpreter's integer-string limit, and refuse everything else with
``LoxoneArgumentError`` and the spec's word ``argument_out_of_range``
(README §Arguments out of range).  This module pins that at every public
caller, in the two classes that section names: a **continuous scale** refuses
a magnitude no float can name, and a **counted argument** — a scene id, a
duration in whole seconds — keeps the exact integer and refuses text and
``Decimal`` alike.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from decimal import Decimal
from typing import Any, Final, cast

import pytest

from aioloxone.controls import _shared, media, shading
from aioloxone.controls.climate import AcControl, IRoomController, ventilation_timer_command
from aioloxone.controls.daytimer import start_override_command
from aioloxone.controls.inputs import Radio, Slider, UpDownAnalog, ValueSelector
from aioloxone.controls.lighting import (
    ColorPickerV2,
    Dimmer,
    LightsceneRGB,
    hsv_command,
    lightscene_scene_command,
    temp_command,
)
from aioloxone.controls.security import PresenceDetector
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure import parse_structure
from fixtures import make_control

#: An integer beyond the float range: exact in Python, unspellable as a ``float``.
BEYOND_FLOAT: Final[int] = 10**400

#: The same magnitude as text — a scene list key or a state value can carry it.
FLOAT_STRING: Final[str] = "1e309"

#: The same magnitude as a ``Decimal``, the shape an exact reader carries.
DECIMAL_FORM: Final[Decimal] = Decimal("1e309")

FORMS: Final[tuple[object, ...]] = (BEYOND_FLOAT, FLOAT_STRING, DECIMAL_FORM)

FORM_IDS: Final[tuple[str, ...]] = ("int-10**400", "float-string", "decimal")

#: The interpreter's integer-string limit, read once: ``10**limit`` costs a 4301-digit build.
STRING_LIMIT: Final[int] = sys.get_int_max_str_digits()

#: The shortest integer past that limit (``0`` when the interpreter sets no limit).
UNSPELLABLE_INTEGER: Final[int] = 10**STRING_LIMIT if STRING_LIMIT else 0

#: That integer in both signs: the positive one refuses everywhere, the negative one where it clamps.
UNSPELLABLE_IN_EITHER_SIGN: Final[tuple[int, ...]] = (UNSPELLABLE_INTEGER, -UNSPELLABLE_INTEGER)

#: The clamping duration callers of the sweep, and the floor form each owes a negative span.
FLOOR_FORMS: Final[dict[str, str]] = {
    "AcControl.command_start_pause": "startpause/0",
    "AcControl.command_set_override": "setoverride/0",
    "IRoomController.command_start_timer": "starttimer/2/0",
    "ventilation_timer_command interval": "setTimer/0/50/2/0",
}


def build(loxone_type: str, *, details: dict[str, Any] | None = None) -> Any:
    """One typed control of ``loxone_type``, built through the structure parser."""
    entry = make_control(loxone_type, details=details or {})
    return parse_structure({"controls": {"c1": entry}}).controls["c1"]


def _wrong(value: object) -> Any:
    """Hand a value of the wrong shape to a builder or reader that must refuse it."""
    return cast("Any", value)


def _callers() -> list[tuple[str, Callable[[object], str]]]:
    """Every public command caller that puts a caller-supplied number on the wire.

    Each entry takes one form value and returns the command it builds or the
    refusal it raises; the table is the sweep, the two class tests below pin
    which answer each class owes.
    """
    ac = build(AcControl.loxone_type)
    irc = build(IRoomController.loxone_type)
    picker = build(ColorPickerV2.loxone_type)
    scene = build(LightsceneRGB.loxone_type)
    dimmer = build(Dimmer.loxone_type)
    radio = build(Radio.loxone_type)
    slider = build(Slider.loxone_type, details={"min": 0, "max": 100})
    selector = build(ValueSelector.loxone_type)
    analog = build(UpDownAnalog.loxone_type, details={"min": 0, "max": 100})
    return [
        ("hsv_command hue", lambda v: hsv_command(_wrong(v), 50.0, 50.0)),
        ("hsv_command saturation", lambda v: hsv_command(200.0, _wrong(v), 50.0)),
        ("temp_command kelvin", lambda v: temp_command(50.0, _wrong(v))),
        ("lightscene_scene_command", lambda v: lightscene_scene_command(_wrong(v))),
        ("LightsceneRGB.command_scene", lambda v: scene.command_scene(_wrong(v))),
        ("LightsceneRGB.command_learn", lambda v: scene.command_learn(_wrong(v))),
        ("Dimmer.command_set_position", lambda v: dimmer.command_set_position(_wrong(v))),
        ("ColorPickerV2.command_hsv", lambda v: picker.command_hsv(_wrong(v), 50.0, 50.0)),
        ("ColorPickerV2.command_temp", lambda v: picker.command_temp(50.0, _wrong(v))),
        ("ColorPickerV2.command_set_brightness", lambda v: picker.command_set_brightness(_wrong(v))),
        ("volume_command", lambda v: media.volume_command(_wrong(v))),
        ("tts_command volume", lambda v: media.tts_command("text", _wrong(v))),
        ("jalousie_position_command", lambda v: shading.jalousie_position_command(_wrong(v))),
        ("gate_position_command", lambda v: shading.gate_position_command(_wrong(v))),
        ("lamelle_command", lambda v: shading.lamelle_command(_wrong(v))),
        ("Radio.command_select", lambda v: radio.command_select(_wrong(v))),
        ("Slider.command_set_value", lambda v: slider.command_set_value(_wrong(v))),
        ("ValueSelector.command_set_value", lambda v: selector.command_set_value(_wrong(v))),
        ("UpDownAnalog.command_set_value", lambda v: analog.command_set_value(_wrong(v))),
        ("AcControl.command_start_pause", lambda v: ac.command_start_pause(_wrong(v))),
        ("AcControl.command_set_override", lambda v: ac.command_set_override(_wrong(v), 0, 0, 0, 21.0)),
        ("AcControl.command_set_target", lambda v: ac.command_set_target(_wrong(v))),
        ("IRoomController.command_start_timer", lambda v: irc.command_start_timer(2, _wrong(v))),
        ("IRoomController.command_set_temperature", lambda v: irc.command_set_temperature(2, _wrong(v))),
        ("ventilation_timer_command interval", lambda v: ventilation_timer_command(_wrong(v), 50, 2, 0)),
        ("ventilation_timer_command speed", lambda v: ventilation_timer_command(60, _wrong(v), 2, 0)),
    ]


@pytest.mark.parametrize("form", FORMS, ids=FORM_IDS)
def test_no_caller_leaks_a_bare_error_for_a_number_beyond_the_float_range(form: object) -> None:
    """Every public caller answers with a command or ``LoxoneArgumentError`` — nothing else.

    The review's defect was a bare ``OverflowError`` escaping the shared
    formatter; the sweep is the regression guard that no caller — scene,
    scale, duration or id — lets any bare interpreter error (``OverflowError``,
    ``TypeError``, ``ValueError``) reach the consumer for these three forms.
    """
    for label, call in _callers():
        reason: str | None = None
        try:
            result = call(form)
        except LoxoneArgumentError as exc:
            reason = exc.reason
        if reason is not None:
            assert reason == "argument_out_of_range", label
            continue
        assert isinstance(result, str), f"{label} returned {result!r}"


@pytest.mark.parametrize("form", FORMS, ids=FORM_IDS)
def test_a_continuous_scale_refuses_every_form_beyond_the_float_range(form: object) -> None:
    """A scale clamps into a documented domain, and no float names a point there (README §Arguments out of range)."""
    scales = [
        (label, call)
        for label, call in _callers()
        if label
        not in {
            "lightscene_scene_command",
            "LightsceneRGB.command_scene",
            "LightsceneRGB.command_learn",
            "AcControl.command_start_pause",
            "AcControl.command_set_override",
            "IRoomController.command_start_timer",
            "ventilation_timer_command interval",
        }
    ]
    for label, call in scales:
        with pytest.raises(LoxoneArgumentError) as excinfo:
            call(form)
        assert excinfo.value.reason == "argument_out_of_range", label


@pytest.mark.parametrize("form", [FLOAT_STRING, DECIMAL_FORM], ids=FORM_IDS[1:])
def test_a_counted_builder_keeps_the_exact_integer_and_refuses_text_and_decimal(form: object) -> None:
    """A scene id or a whole duration is counted, not scaled: the exact int stays, text and ``Decimal`` refuse."""
    ac = build(AcControl.loxone_type)
    irc = build(IRoomController.loxone_type)
    counted: list[Callable[..., bool]] = [
        lambda: lightscene_scene_command(BEYOND_FLOAT) == str(BEYOND_FLOAT),
        lambda: ac.command_start_pause(BEYOND_FLOAT) == f"startpause/{BEYOND_FLOAT}",
        lambda: ac.command_set_override(BEYOND_FLOAT, 0, 0, 0, 21.0) == f"setoverride/{BEYOND_FLOAT}/0/0/0/21",
        lambda: irc.command_start_timer(2, BEYOND_FLOAT) == f"starttimer/2/{BEYOND_FLOAT}",
        lambda: ventilation_timer_command(BEYOND_FLOAT, 50, 2, 0).startswith(f"setTimer/{BEYOND_FLOAT}/"),
    ]
    for check in counted:
        assert check(), "the exact integer must survive to the wire"
    refusals: list[tuple[str, Callable[[], object]]] = [
        ("lightscene_scene_command", lambda: lightscene_scene_command(_wrong(form))),
        ("AcControl.command_start_pause", lambda: ac.command_start_pause(_wrong(form))),
        ("IRoomController.command_start_timer", lambda: irc.command_start_timer(2, _wrong(form))),
        ("ventilation_timer_command interval", lambda: ventilation_timer_command(_wrong(form), 50, 2, 0)),
    ]
    for label, call in refusals:
        with pytest.raises(LoxoneArgumentError) as excinfo:
            call()
        assert excinfo.value.reason == "argument_out_of_range", label


def test_a_scene_listed_as_1e309_is_offered_and_commanded_by_its_exact_id() -> None:
    """Review L.5c item 5: the scene the list offers is the integer, and its command spells it.

    A ``sceneList`` key of ``"1e309"`` is exactly integral, so the list offers
    the 310-digit integer it names; the command built for that id used to raise
    a bare ``OverflowError`` from the shared formatter, and the raw text form
    raised a bare ``TypeError`` from the sign check.  Both now answer with the
    library's own words: the exact id builds, the text refuses.
    """
    listed = build(LightsceneRGB.loxone_type, details={"sceneList": {"1e309": "absurd"}})
    numbers, labels = listed.scene_options()
    assert numbers == (str(10**309),)
    assert labels == ("absurd",)
    assert listed.command_scene(10**309) == str(10**309)
    assert listed.command_learn(10**309) == f"{10**309}/learn"
    assert listed.decode("activeScene", "1e309") == 10**309
    with pytest.raises(LoxoneArgumentError) as excinfo:
        listed.command_scene(_wrong(FLOAT_STRING))
    assert excinfo.value.reason == "argument_out_of_range"


def test_a_scene_number_that_is_not_a_whole_number_refuses() -> None:
    """A scene id is an enumeration of whole numbers: a fraction, a bool or text refuses.

    (README §Arguments out of range.)

    The bare builder used to compare the argument's sign before any validation,
    so a string raised a bare ``TypeError`` and a fraction was spelled onto the
    wire as ``1.5`` — a scene number no numbering produces.
    """
    with pytest.raises(LoxoneArgumentError) as excinfo:
        lightscene_scene_command(_wrong(1.5))
    assert excinfo.value.reason == "argument_out_of_range"
    for flag in (True, False):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            lightscene_scene_command(_wrong(flag))
        assert excinfo.value.reason == "argument_out_of_range"
    with pytest.raises(LoxoneArgumentError) as excinfo:
        lightscene_scene_command(_wrong("5"))
    assert excinfo.value.reason == "argument_out_of_range"
    assert lightscene_scene_command(_wrong(2.0)) == "2", "a whole float is still the whole number it spells"


def test_a_scene_number_past_the_integer_string_limit_refuses() -> None:
    """The shared formatter's last gate reaches the scene builder: an unspellable integer refuses typed."""
    if not STRING_LIMIT:
        pytest.skip("this interpreter sets no integer-string limit")
    with pytest.raises(LoxoneArgumentError) as excinfo:
        lightscene_scene_command(UNSPELLABLE_INTEGER)
    assert excinfo.value.reason == "argument_out_of_range"


def test_the_counted_gate_refuses_an_integer_past_the_string_limit_in_both_signs() -> None:
    """WP L.5g item 2: ``whole_number_argument`` refuses an unspellable integer itself.

    A builder that spells its counted argument with a plain f-string used to
    leak the interpreter's bare ``ValueError`` for an integer past
    ``sys.get_int_max_str_digits()``; the counted gate now refuses with
    ``argument_out_of_range`` before any builder can spell the value, in both
    directions (the negative sign is item 3's half of the same gate).
    """
    if not STRING_LIMIT:
        pytest.skip("this interpreter sets no integer-string limit")
    for value in UNSPELLABLE_IN_EITHER_SIGN:
        with pytest.raises(LoxoneArgumentError) as excinfo:
            _shared.whole_number_argument(value)
        assert excinfo.value.reason == "argument_out_of_range"
        with pytest.raises(LoxoneArgumentError) as excinfo:
            _shared.whole_number_argument(value, minimum=0)
        assert excinfo.value.reason == "argument_out_of_range"


def test_a_clamping_duration_builds_its_floor_for_an_unspellable_negative() -> None:
    """WP L.5g2 (review L.5g blocker 1): the clamp runs first, so a floored span still builds.

    The duration rule floors a negative span at its own zero (README
    §Arguments out of range), and the value the clamp moves onto the floor is
    never spelled — so ``-(10**limit)`` is the stop form it always was, at the
    gate and at every public duration builder that clamps.  WP L.5g ran the
    unspellable-integer refusal first and took these answers away.
    """
    if not STRING_LIMIT:
        pytest.skip("this interpreter sets no integer-string limit")
    negative = -UNSPELLABLE_INTEGER
    assert _shared.whole_number_argument(negative, minimum=0, clamp=True) == 0
    ac = build(AcControl.loxone_type)
    irc = build(IRoomController.loxone_type)
    presence = build(PresenceDetector.loxone_type)
    builders: list[tuple[str, Callable[[], str], str]] = [
        ("PresenceDetector.overrun_time_command", lambda: presence.overrun_time_command(negative), "time/0"),
        ("PresenceDetector.presence_command", lambda: presence.presence_command(negative), "presence/0"),
        ("PresenceDetector.deactivate_command", lambda: presence.deactivate_command(negative), "deactivate/0"),
        ("start_override_command", lambda: start_override_command(20, negative), "startOverride/20/0"),
        (
            "ventilation_timer_command interval",
            lambda: ventilation_timer_command(negative, 50, 2, 0),
            "setTimer/0/50/2/0",
        ),
        ("AcControl.command_start_pause", lambda: ac.command_start_pause(negative), "startpause/0"),
        ("AcControl.command_set_override", lambda: ac.command_set_override(negative, 0, 0, 0, 21.0), "setoverride/0"),
        ("IRoomController.command_start_timer", lambda: irc.command_start_timer(2, negative), "starttimer/2/0"),
    ]
    for label, call, floor_form in builders:
        assert call() == floor_form, label


def test_a_refusal_names_an_unspellable_negative_in_words() -> None:
    """WP L.5g2 (review L.5g minor 6): ``-an integer`` is not a sentence.

    The message-safe spelling prefixed the sign to the same words it used for a
    positive value, so a refusal read ``-an integer of more than 4300 digits``.
    It names the sign in words now, and still spells no digit of the value.
    """
    if not STRING_LIMIT:
        pytest.skip("this interpreter sets no integer-string limit")
    ac = build(AcControl.loxone_type)
    with pytest.raises(LoxoneArgumentError) as excinfo:
        ac.command_set_override(60, -UNSPELLABLE_INTEGER, 0, 0, 21.0)
    assert excinfo.value.reason == "argument_out_of_range"
    message = excinfo.value.args[0]
    assert "a negative integer of more than" in message
    assert "-an integer" not in message


def test_an_integer_past_the_string_limit_refuses_at_every_public_caller_in_either_sign() -> None:
    """WP L.5g item 3 (L.5e final review minor): the unspellable integer's negative sign.

    The continuous gate's refusal message spelled the value itself, so an
    integer past ``sys.get_int_max_str_digits()`` — negative or positive —
    raised the interpreter's bare ``ValueError`` while the layer built its
    own ``argument_out_of_range`` message.  No magnitude a float cannot hold
    names a domain, so every public caller refuses the unspellable integer
    with the typed word instead, in either direction — except where the sign's
    own documented floor takes the value before anything spells it: those four
    duration callers build the floor form (WP L.5g2).
    """
    if not STRING_LIMIT:
        pytest.skip("this interpreter sets no integer-string limit")
    for value in UNSPELLABLE_IN_EITHER_SIGN:
        for label, call in _callers():
            if value < 0 and label in FLOOR_FORMS:
                assert call(value) == FLOOR_FORMS[label], label
                continue
            with pytest.raises(LoxoneArgumentError) as excinfo:
                call(value)
            assert excinfo.value.reason == "argument_out_of_range", label
