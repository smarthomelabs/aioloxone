"""The ventilation family, pinned by `docs/spec/vectors/controls-climate.json`.

Spec: `docs/spec/controls/ventilation.md` with the shared conventions of
`docs/spec/controls/README.md`. The model this file holds the library to is the
one the spec calls a confirmed negative on hardware: the only documented speed
writer is the timed override `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}`,
and `setMode/{id}` changes **no state at all** on the maintainer's block
[O **LC-F.10-2**, settled 2026-09-13] — so there is no `command_set_mode` and no
`command_set_speed` here, and :func:`test_there_is_no_set_mode_or_set_speed_writer`
is the test the documentation cannot drift away from.

Every vector case named in :data:`VENTILATION_CLAIMED` is loaded from the JSON
file; no expected wire string is retyped.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any, cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aioloxone.controls.climate import (
    VENTILATION_MANUAL_PROFILE,
    VENTILATION_SPEED_MAX,
    NamedMode,
    Ventilation,
    VentilationPreset,
    VentilationReason,
    VentilationTimerState,
    ventilation_auto_command,
    ventilation_mode_name,
    ventilation_modes,
    ventilation_presets,
    ventilation_speed,
    ventilation_timer_command,
)
from aioloxone.controls.intercom import SecuredDetails
from aioloxone.controls.lighting import LightControllerV2, lightscene_scene_command_by_name
from aioloxone.controls.media import volume_command
from aioloxone.controls.security import alarm_arm_command, alarm_command
from aioloxone.controls.shading import jalousie_auto_command
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure.parse import parse_structure
from fixtures import (
    OBJECT_ID_RE,
    REPOSITORY_ROOT,
    load_synthetic_house,
    make_control,
    new_object_id,
)

_ROOT = REPOSITORY_ROOT
_VECTORS = json.loads((_ROOT / "docs/spec/vectors/controls-climate.json").read_text(encoding="utf-8"))
_CASES: dict[str, dict[str, Any]] = {case["id"]: case for case in _VECTORS["cases"]}
_FIXTURE = json.loads((_ROOT / "tests/fixtures/controls/A.11.json").read_text(encoding="utf-8"))

#: The cases this file asserts; the rest belong to ``test_climate.py``.
VENTILATION_CLAIMED = frozenset({"ctl-cl-025", "ctl-cl-026", "ctl-cl-027", "ctl-cl-028"})

#: Synthetic object id in Loxone's printable 8-4-4-16 device shape [SR-4.3].
_UUID = new_object_id("ventilation/block")


def _fixture_block(name: str) -> Ventilation:
    """Parse the package's ``A.11.json`` overlay and return one ventilation block."""
    parsed = parse_structure(_FIXTURE)
    for control in parsed.all_controls.values():
        if control.name == name:
            assert isinstance(control, Ventilation), f"{name} parses as {type(control).__name__}"
            return control
    raise AssertionError(_missing_overlay(name))


def _missing_overlay(name: str) -> str:
    """The message for an overlay block a test asks for but the file does not carry."""
    return f"{name} is not in the A.11 overlay"


def _block(**details: Any) -> Ventilation:
    """Build a ventilation block whose ``details`` are the keyword arguments."""
    entry = make_control(
        "Ventilation",
        name="Ventilation block",
        label="ventilation/block",
        uuid=_UUID,
        uuid_action=_UUID,
        details=details,
    )
    document = load_synthetic_house()
    document["controls"] = {entry["uuidAction"]: entry}
    control = parse_structure(document).all_controls[entry["uuidAction"]]
    assert isinstance(control, Ventilation)
    return control


@pytest.mark.parametrize(
    "interval_text",
    [
        "90.5",
        "1e-13",
        "Infinity",
        "-Infinity",
        "NaN",
        "true",
        "false",
        '"soon"',
        "null",
        '"1e-400"',
        '"90.000000000000001"',
        '"90.5"',
    ],
)
def test_a_parsed_preset_never_turns_an_unreadable_interval_into_zero(interval_text: str) -> None:
    """An interval the structure file does not state as whole seconds is *unreadable*, not 0.

    Review P.11b item 3: ``interval=90.5`` (and a tiny fraction, both
    infinities, NaN and both booleans) parsed to ``interval_seconds == 0``, and
    ``command_preset`` then built ``setTimer/0/50/2/0`` — a zero-duration
    action the library builds; the documented stop action is the short
    ``setTimer/0`` [D §Ventilation 6106-6107] — for a profile that asked for a
    timer.
    The preset now carries ``None`` and its write path refuses, the same way a
    profile with no recorded speed refuses [README §Value reading rule 3].
    """
    profile = json.loads(
        '{"name": "Odd", "interval": ' + interval_text + ', "speed": {"value": 50, "enabled": true},'
        ' "modes": [2], "defaultMode": 2}'
    )
    block = _block(modes=[{"id": 2, "name": "Two"}], timerProfiles=[profile])
    (preset,) = block.presets
    assert preset.interval_seconds is None
    _refusal(lambda: block.command_preset(preset))


def test_a_parsed_preset_keeps_a_large_whole_interval_exact() -> None:
    """A whole interval past ``2**53`` keeps its low bit from the structure file to the wire."""
    exact = 2**53 + 1
    profile = json.loads(
        '{"name": "Long", "interval": ' + str(exact) + ', "speed": {"value": 50, "enabled": true},'
        ' "modes": [2], "defaultMode": 2}'
    )
    block = _block(modes=[{"id": 2, "name": "Two"}], timerProfiles=[profile])
    (preset,) = block.presets
    assert preset.interval_seconds == exact
    assert block.command_preset(preset) == f"setTimer/{exact}/50/2/0"
    zero = _block(modes=[{"id": 2, "name": "Two"}], timerProfiles=[{**profile, "interval": 0}])
    assert zero.command_preset(zero.presets[0]) == "setTimer/0/50/2/0", "a stated 0 is still 0"


def test_synthetic_ids_use_the_device_shape() -> None:
    """The ids this file mints are Loxone's printable 8-4-4-16 device shape [SR-4.3]."""
    assert OBJECT_ID_RE.fullmatch(_UUID), _UUID
    assert OBJECT_ID_RE.fullmatch(_block().uuid), "the parsed block carries the same shape"


def _wrong(value: object) -> Any:
    """Hand a value of the wrong shape to a builder that has to refuse it [README §Refusal words]."""
    return cast("Any", value)


def _refusal(call: Callable[..., object], word: str = "argument_out_of_range") -> LoxoneArgumentError:
    """Run a builder that must refuse, and return the refusal it raised."""
    with pytest.raises(LoxoneArgumentError) as caught:
        call()
    error = caught.value
    assert error.reason == word
    return error


class _Unprintable:
    """A value whose ``repr`` raises: a refusal must never trigger it (backlog L.5m item 1)."""

    def __repr__(self) -> str:
        msg = "a refusal message must not repr() the refused value"
        raise RuntimeError(msg)


# --- the vector cases ------------------------------------------------------


def _timer_case(case: dict[str, Any]) -> None:
    given = case["given"]
    action = _fixture_block("A11 Ventilation").command_timer(
        given["interval_seconds"],
        given["speed_percent"],
        given["mode_id"],
        given["profile_index"],
    )
    assert action == case["expect"]["action"]


def _automatic_case(case: dict[str, Any]) -> None:
    assert _fixture_block("A11 Ventilation").command_automatic() == case["expect"]["action"]


def _reason_case(case: dict[str, Any]) -> None:
    block = _fixture_block("A11 Ventilation")
    decoded = [block.decode(case["given"]["state"], value) for value in case["given"]["values"]]
    assert decoded == case["expect"]["decoded"]


HANDLERS: dict[str, Callable[[dict[str, Any]], None]] = {
    "ctl-cl-025": _timer_case,
    "ctl-cl-026": _automatic_case,
    "ctl-cl-027": _timer_case,
    "ctl-cl-028": _reason_case,
}


@pytest.mark.parametrize("case_id", sorted(VENTILATION_CLAIMED))
def test_ventilation_vector(case_id: str) -> None:
    case = _CASES[case_id]
    assert case["source"].startswith("["), case_id
    HANDLERS[case_id](case)


def test_the_claimed_cases_belong_only_here() -> None:
    """The two files partition the vector file; a new case cannot arrive unclaimed."""
    assert frozenset(_CASES) >= VENTILATION_CLAIMED
    for case_id in VENTILATION_CLAIMED:
        assert _CASES[case_id]["given"]["type"] == "Ventilation"


# --- the speed reading -----------------------------------------------------


def test_speed_is_a_percentage_and_unknown_is_not_off() -> None:
    """An unreadable speed is ``None``; 0 is the real "off" reading [D §Ventilation 6069-6070 + S]."""
    assert ventilation_speed(0) == 0
    assert ventilation_speed("45") == 45
    assert ventilation_speed(49.6) == 50
    assert ventilation_speed(-10) == 0, "a continuous scale clamps before it is sent [README §Arguments]"
    assert ventilation_speed(150) == VENTILATION_SPEED_MAX
    assert ventilation_speed("") is None
    assert ventilation_speed("auto") is None
    assert ventilation_speed(None) is None
    assert ventilation_speed(raw=True) is None, "a boolean is not a number [README §Value reading]"
    block = _fixture_block("A11 Bare Ventilation")
    assert block.decode("speed", 0) == 0
    assert block.decode("speed", "warm") is None
    assert block.typed_states.speed == _fixture_block("A11 Bare Ventilation").states["speed"]


# --- the state readings ----------------------------------------------------


def test_states_name_the_documented_roles() -> None:
    name = "A11 Ventilation"
    states = _fixture_block(name).typed_states
    for role, key in (
        (states.speed, "speed"),
        (states.mode, "mode"),
        (states.vent_reason, "ventReason"),
        (states.active_timer_profile, "activeTimerProfile"),
        (states.overwrite_until, "overwriteUntil"),
        (states.stopped_by, "stoppedBy"),
        (states.control_info, "controlInfo"),
        (states.temperature_support, "temperatureSupport"),
        (states.presence, "presence"),
        (states.presence_min, "presenceMin"),
        (states.presence_max, "presenceMax"),
        (states.absence_min, "absenceMin"),
        (states.absence_max, "absenceMax"),
        (states.humidity_indoor, "humidityIndoor"),
        (states.humidity_max, "humidityMax"),
        (states.air_quality_indoor, "airQualityIndoor"),
        (states.air_quality_max, "airQualityMax"),
        (states.frost_temp, "frostTemp"),
        (states.temperature_indoor, "temperatureIndoor"),
        (states.temperature_outdoor, "temperatureOutdoor"),
        (states.temperature_target, "temperatureTarget"),
    ):
        assert role == _fixture_block(name).states[key], key
    bare = _fixture_block("A11 Bare Ventilation").typed_states
    assert bare.mode is None
    assert bare.vent_reason is None
    assert bare.stopped_by is None, "a missing role is no information, not an empty name"


def test_vent_reason_codes_and_unknown_codes_keep_their_value() -> None:
    """Code 0 is basic ventilation — a fact — and an unknown code keeps its number [D 5992-6016]."""
    block = _fixture_block("A11 Ventilation")
    for code, expected in (
        (0, "BASIC"),
        (1, "INCREASED"),
        (2, "RESERVED_2"),
        (3, "RESERVED_3"),
        (4, "STOP"),
        (5, "WINDOW_OPEN"),
        (6, "TURBO"),
        (7, "MANUAL"),
        (8, "EXHAUST"),
        (9, "FALL_ASLEEP"),
        (10, "FROST_PROTECTION"),
    ):
        assert block.decode("ventReason", code) == expected, code
    assert block.decode("ventReason", 77) == 77, "an unlisted code borrows no name [S]"
    assert block.decode("ventReason", "warm") is None
    assert [int(member) for member in VentilationReason] == list(range(11))


def test_active_timer_profile_reads_the_negatives_by_value() -> None:
    """-1/-2/-3 are their own facts and 0 is a legitimate profile index [D §Ventilation 6024-6031]."""
    block = _fixture_block("A11 Ventilation")
    assert block.decode("activeTimerProfile", -1) == "MANUAL"
    assert block.decode("activeTimerProfile", -2) == "NO_TIMER"
    assert block.decode("activeTimerProfile", -3) == "SOMEONE_CHANGING_SETTINGS"
    assert block.decode("activeTimerProfile", 0) == 0, "0 is profile 0, not 'no timer' [S]"
    assert block.decode("activeTimerProfile", "warm") is None
    assert VentilationTimerState.MANUAL == VENTILATION_MANUAL_PROFILE
    assert int(VentilationTimerState.NO_TIMER) == -2
    assert int(VentilationTimerState.SOMEONE_CHANGING_SETTINGS) == -3


def test_overwrite_until_and_the_other_documented_states() -> None:
    """`overwriteUntil` 0 is the documented "no timer" sentinel [D §Ventilation 6037-6040]."""
    block = _fixture_block("A11 Ventilation")
    assert block.decode("overwriteUntil", 0) == 0
    assert block.decode("overwriteUntil", 1_700_000_000) == 1_700_000_000
    assert block.decode("overwriteUntil", None) is None
    assert block.decode("stoppedBy", "Logic / St input") == "Logic / St input"
    assert block.decode("stoppedBy", 3) is None
    assert block.decode("temperatureSupport", -1) == -1
    assert block.decode("temperatureSupport", 0) == 0
    assert block.decode("temperatureSupport", 1) == 1
    assert block.decode("controlInfo", '{"level": 1, "desc": "Filter"}') == {"level": 1, "desc": "Filter"}
    assert block.decode("controlInfo", 0) is None
    assert block.decode("presence", 1) is True
    assert block.decode("presence", "false") is None, "only `on`/`off` are digital words [S inputs.md §Digital]"
    assert block.decode("presence", "off") is False
    assert block.decode("presence", -1) is False
    assert block.decode("mode", 2) == 2, "the airflow mode is an id of the block's own list [D 6071-6072]"
    assert block.decode("presenceMin", 0) == 0.0
    assert block.decode("presenceMax", "55") == 55.0
    assert block.decode("absenceMin", 20) == 20.0
    assert block.decode("absenceMax", "warm") is None
    assert block.decode("humidityIndoor", 41) == 41.0
    assert block.decode("humidityMax", 60) == 60.0
    assert block.decode("airQualityIndoor", 700) == 700.0
    assert block.decode("airQualityMax", 1000) == 1000.0
    assert block.decode("frostTemp", 5) == 5.0
    assert block.decode("temperatureIndoor", 21.5) == 21.5
    assert block.decode("temperatureOutdoor", "3") == 3.0
    assert block.decode("temperatureTarget", 20) == 20.0
    assert block.decode("someFutureState", 1) is None


# --- the detail tables -----------------------------------------------------


def test_details_flags_accept_the_documented_misspelling() -> None:
    """`hasIndorHumidity` is the documented spelling; a corrected one is accepted too [D 5906-5990]."""
    details = _fixture_block("A11 Ventilation").typed_details
    assert details.type == 0
    assert details.has_presence is True
    assert details.has_absence_min is True
    assert details.has_absence_max is True
    assert details.has_presence_min is True
    assert details.has_presence_max is False
    assert details.has_humidity_max is True
    assert details.has_indoor_humidity is True
    assert _block(hasIndoorHumidity=True).typed_details.has_indoor_humidity is True
    assert _block().typed_details.has_indoor_humidity is False
    assert _block().typed_details.type is None
    assert _block(hasPresence="false").typed_details.has_presence is False


def test_observed_air_quality_and_heat_exchanger_flags() -> None:
    """`hasAirQuality`/`hasHeatExchanger` parse like the documented flags [O owner's Gen 1, fw 17.3, 2026-11-26].

    The consumer's rule (``ventilation.md`` §States, owner ruling 2026-11-26): only a key the
    block *names* with value ``false`` hides the matching reading — so the parse must give the
    same answer for an explicit ``false`` and for silence, while the raw ``details`` mapping
    keeps the two apart, exactly as it already does for ``hasHumidityMax``. Synthetic block,
    invented uuid (``_UUID``), no real names.
    """
    refused = _block(hasAirQuality=False, hasHeatExchanger=False)
    assert refused.typed_details.has_air_quality is False
    assert refused.typed_details.has_heat_exchanger is False
    assert "hasAirQuality" in refused.details, "an explicit false is a refusal the consumer may act on"
    assert "hasHeatExchanger" in refused.details

    advertised = _block(hasAirQuality=True, hasHeatExchanger="true")
    assert advertised.typed_details.has_air_quality is True
    assert advertised.typed_details.has_heat_exchanger is True

    silent = _block()
    assert silent.typed_details.has_air_quality is False
    assert silent.typed_details.has_heat_exchanger is False
    assert "hasAirQuality" not in silent.details, "absence is silence, not refusal"
    assert "hasHeatExchanger" not in silent.details


def test_modes_are_the_blocks_own_list() -> None:
    name = "A11 Ventilation"
    block = _fixture_block(name)
    assert block.modes == (
        NamedMode(id=0, name="Exhaust air"),
        NamedMode(id=1, name="Supply air"),
        NamedMode(id=2, name="Heat Exchanger Activated"),
        NamedMode(id=3, name="Heat exchanger deactivated"),
    )
    assert block.typed_details.modes == block.modes
    assert ventilation_mode_name(block.details, 2) == "Heat Exchanger Activated"
    assert ventilation_mode_name(block.details, "1") == "Supply air"
    assert ventilation_mode_name(block.details, 9) is None
    assert ventilation_modes({}) == ()
    assert ventilation_modes({"modes": "not-json"}) == ()


def test_presets_are_the_blocks_own_timer_profiles() -> None:
    """No Low/Medium/High table exists: the profiles are `details.timerProfiles` [D + O LC-F.10-2]."""
    presets = _fixture_block("A11 Ventilation").presets
    assert [preset.index for preset in presets] == [0, 1, 2, 3]
    assert [preset.name for preset in presets] == ["Eco", "Comfort", "Fall asleep", "Broken profile"]
    eco = presets[0]
    assert eco.interval_seconds == 3600
    assert eco.speed_percent == 30
    assert eco.speed_changeable is True
    assert eco.mode_ids == (0, 1)
    assert eco.default_mode == 1
    assert eco.use_case == "A11 eco use case"
    comfort = presets[1]
    assert comfort.speed_percent == 100
    assert comfort.speed_changeable is False, "data the UI must respect, not an error [S]"
    assert comfort.mode_ids == (0, 1, 2, 3)
    assert comfort.use_case == ""
    broken = presets[3]
    assert broken.interval_seconds is None, (
        "no interval is unreadable, never a zero-duration action (review P.11b item 3)"
    )
    assert broken.speed_percent is None
    assert broken.mode_ids == ()
    assert broken.default_mode is None
    assert broken.use_case == ""
    assert ventilation_presets({}) == ()


# --- commands --------------------------------------------------------------


def test_timer_command_clamps_the_scales_and_keeps_the_ids() -> None:
    """Speed 0-100 and interval ≥ 0 clamp; the ids go out as the block's own values [D 6098-6105]."""
    assert ventilation_timer_command(300, 50, 2, -1) == "setTimer/300/50/2/-1"
    assert ventilation_timer_command(300, 101, 2, VENTILATION_MANUAL_PROFILE) == "setTimer/300/100/2/-1"
    assert ventilation_timer_command(300, -5, 2, 0) == "setTimer/300/0/2/0"
    assert ventilation_timer_command(-10, 50, 2, 0) == "setTimer/0/50/2/0"
    assert ventilation_timer_command(0, 0, "3", -1) == "setTimer/0/0/3/-1"
    assert ventilation_auto_command() == "setTimer/0"
    _refusal(lambda: ventilation_timer_command(300, _wrong("fast"), 2, -1))
    _refusal(lambda: ventilation_timer_command(300, 50, _wrong("auto"), -1))
    _refusal(lambda: ventilation_timer_command(300, 50, 2, -2))
    _refusal(lambda: ventilation_timer_command(300, 50, 2, _wrong(None)))


def test_commands_refuse_a_value_whose_repr_raises() -> None:
    """Every number gate names a refused value whose ``repr`` raises by its type (backlog L.5m item 1).

    The speed slot spells the value through ``_spellable``; the interval slot
    reaches the whole-number gate and ``volume_command`` the finite-number
    gate, which spelled the refused value with ``repr`` directly.
    """
    speed = _refusal(lambda: ventilation_timer_command(300, _wrong(_Unprintable()), 2, -1))
    assert "speed_percent" in str(speed)
    assert "<unprintable _Unprintable>" in str(speed)
    interval = _refusal(lambda: ventilation_timer_command(_wrong(_Unprintable()), 50, 2, -1))
    assert "<unprintable _Unprintable>" in str(interval)
    volume = _refusal(lambda: volume_command(_wrong(_Unprintable())))
    assert "<unprintable _Unprintable>" in str(volume)


#: A text value whose ``repr`` raises: the ``!r`` refusals below run it through
#: the subclass's own ``__repr__`` (review L.5m follow-up).
class _UnprintableText(str):
    """A ``str`` subclass whose ``repr`` raises: a refusal must not spell it with ``!r``."""

    __slots__ = ()

    def __repr__(self) -> str:
        msg = "a refusal message must not repr() the refused value"
        raise RuntimeError(msg)


def _light_controller() -> LightControllerV2:
    """One parsed ``LightControllerV2``: :meth:`command_learn` is a method and needs a block."""
    entry = make_control(
        "LightControllerV2",
        name="Light block",
        label="light/block",
        uuid=new_object_id("light/block"),
        details={},
    )
    document = load_synthetic_house()
    document["controls"] = {entry["uuidAction"]: entry}
    control = parse_structure(document).all_controls[entry["uuidAction"]]
    assert isinstance(control, LightControllerV2)
    return control


#: The refusals that still spelled the refused value through ``!r`` or ``str()``
#: on main (the flagged list of the review L.5m follow-up, measured on cb1fc4a):
#: the value to hand the builder, the call to make, the refusal word it already
#: uses, and the way the refusal must name the value once it spells it
#: message-safe.
REFUSAL_SITES: tuple[tuple[str, object, Callable[[Any], object], str, str], ...] = (
    (
        "alarm arm mode",
        _Unprintable(),
        lambda value: alarm_arm_command(_wrong(value)),
        "argument_out_of_range",
        "<unprintable _Unprintable>",
    ),
    (
        "alarm action",
        _Unprintable(),
        lambda value: alarm_command(_wrong(value)),
        "argument_out_of_range",
        "<unprintable _Unprintable>",
    ),
    (
        "jalousie auto mode",
        _Unprintable(),
        lambda value: jalousie_auto_command(_wrong(value)),
        "argument_out_of_range",
        "<unprintable _Unprintable>",
    ),
    (
        "secured-details channel",
        _Unprintable(),
        lambda value: SecuredDetails().credential(_wrong(value)),
        "argument_out_of_range",
        "<unprintable _Unprintable>",
    ),
    (
        "learned mood name",
        _UnprintableText("a/b"),
        lambda value: _light_controller().command_learn(3, _wrong(value)),
        "argument_out_of_range",
        "<unprintable _UnprintableText>",
    ),
    (
        "scene name by name",
        _UnprintableText("a/b"),
        lambda value: lightscene_scene_command_by_name(_wrong(value)),
        "argument_out_of_range",
        "<unprintable _UnprintableText>",
    ),
    (
        "learned mood name that is not text",
        object(),
        lambda value: _light_controller().command_learn(3, _wrong(value)),
        "argument_out_of_range",
        "must be text, not object",
    ),
)


@pytest.mark.parametrize(
    ("site", "value", "call", "word", "naming"),
    REFUSAL_SITES,
    ids=[site for site, *_ in REFUSAL_SITES],
)
def test_these_refusals_name_a_value_they_cannot_spell(
    site: str,
    value: object,
    call: Callable[[Any], object],
    word: str,
    naming: str,
) -> None:
    """None of these refusals runs the refused value's own ``str`` or ``repr`` (review L.5m follow-up).

    Measured on main: the first four raised the value's own ``RuntimeError``,
    from ``str()`` on the argument or from the message's ``!r``; the
    learned-mood name raised a bare ``AttributeError`` before the message when
    the name was not text at all. Each refusal keeps its own word and its own
    ``LoxoneArgumentError``; only the spelling of the refused value changes.
    """
    error = _refusal(lambda: call(value), word)
    assert naming in str(error), site
    assert "must not repr()" not in str(error), site


def test_secured_details_names_an_integer_the_interpreter_cannot_spell() -> None:
    """The secured-details channel refusal owed the integer-limit word too.

    An integer past ``sys.get_int_max_str_digits()`` raised the interpreter's
    bare ``ValueError`` at ``SecuredDetails.credential`` on main; the refusal
    names it by its digit count (review P.11e item 2, backlog L.5g item 3).
    """
    limit = sys.get_int_max_str_digits()
    if not limit:
        pytest.skip("this interpreter sets no integer-string limit")
    for value in (10**limit, -(10**limit)):
        error = _refusal(lambda value=value: SecuredDetails().credential(_wrong(value)))
        assert "digits" in str(error)


@pytest.mark.parametrize("not_a_span", [float("nan"), float("inf"), float("-inf"), True])
def test_timer_interval_refuses_a_value_that_is_not_a_number(not_a_span: float) -> None:
    """The clamp cannot place nan or True on the interval slot (finding L-M13)."""
    _refusal(lambda: ventilation_timer_command(_wrong(not_a_span), 50, 2, 0))


def test_timer_interval_is_whole_seconds() -> None:
    """The interval is a duration in whole seconds, floored at 0.

    Finding P.11b-2: a fractional interval used to reach the wire as
    `setTimer/90.5/…`, and a tiny positive collapsed onto `setTimer/0` — the
    documented *stop* form. Both refuse now.
    """
    assert ventilation_timer_command(90, 50, 2, 0) == "setTimer/90/50/2/0"
    for fraction in (90.5, 1e-13):
        _refusal(lambda value=fraction: ventilation_timer_command(_wrong(value), 50, 2, 0))


def test_command_timer_validates_against_the_blocks_own_tables() -> None:
    """A mode id or profile index the block does not list is refused [D 6098-6105 + S]."""
    block = _fixture_block("A11 Ventilation")
    assert block.command_timer(60, 40, 0, 0) == "setTimer/60/40/0/0"
    assert block.command_timer(60, 40, 3, VENTILATION_MANUAL_PROFILE) == "setTimer/60/40/3/-1"
    _refusal(lambda: block.command_timer(60, 40, 9, -1))
    _refusal(lambda: block.command_timer(60, 40, "auto", -1))
    _refusal(lambda: block.command_timer(60, 40, 1, 4))
    bare = _fixture_block("A11 Bare Ventilation")
    # a block that lists no modes offers no id, so nothing can be sent [S]
    _refusal(lambda: bare.command_timer(60, 40, 0, -1))
    _refusal(lambda: bare.command_timer(60, 40, 0, 0))


def test_command_preset_uses_the_profiles_own_values() -> None:
    """A preset is the profile's interval, speed and mode — including a non-changeable speed [D + I]."""
    block = _fixture_block("A11 Ventilation")
    eco, comfort, fall_asleep, _broken = block.presets
    assert block.command_preset(eco) == "setTimer/3600/30/1/0"
    assert block.command_preset(eco, 0) == "setTimer/3600/30/0/0"
    assert block.command_preset(comfort) == "setTimer/7200/100/2/1"
    assert block.command_preset(fall_asleep) == "setTimer/1800/50/0/2"
    # a caller may only pick an id the profile itself lists [S]
    _refusal(lambda: block.command_preset(eco, 2))
    ghost = VentilationPreset(
        index=9,
        name="Ghost",
        interval_seconds=60,
        speed_percent=None,
        speed_changeable=False,
        mode_ids=(),
        default_mode=None,
        use_case="",
    )
    _refusal(lambda: block.command_preset(ghost))
    no_default = _block(modes=[{"id": 4, "name": "Only"}], timerProfiles=[{"name": "No mode", "interval": 60}])
    (profile,) = no_default.presets
    # No `defaultMode` and no `modes` of its own: the builder has nothing to send,
    # because a caller id it cannot trace to the profile is refused [S].
    _refusal(lambda: no_default.command_preset(profile))
    _refusal(lambda: no_default.command_preset(profile, 4))
    listed = _block(modes=[{"id": 4, "name": "Only"}], timerProfiles=[{"name": "One", "interval": 60, "modes": [4]}])
    (no_speed,) = listed.presets
    # A profile that records **no** speed has no value for `{speed}`, and
    # `setTimer` has no "leave the speed alone" sentinel: the builder refuses
    # rather than invent 0 %, which the block would read as an explicit off and
    # the consumer would display as one [D §Ventilation 6098-6105 + S].
    _refusal(lambda: listed.command_preset(no_speed))
    _refusal(lambda: listed.command_preset(no_speed, 4))
    zeroed = _block(
        modes=[{"id": 4, "name": "Only"}],
        timerProfiles=[{"name": "Zero", "interval": 60, "modes": [4], "speed": {"value": 0}}],
    )
    (zero,) = zeroed.presets
    assert zeroed.command_preset(zero, 4) == "setTimer/60/0/4/0", "an explicit 0 % is sent as 0 %"


def test_command_preset_refusal_spells_the_argument_not_a_method() -> None:
    """The refusal for an argument that is no profile names the argument, not `str.index` (backlog L.5j)."""
    block = _fixture_block("A11 Ventilation")
    # A plain string is not a profile; its `.index` attribute is the string's
    # own method, and the old refusal spelled that method out
    # (`<built-in method index of str object at 0x…>`) instead of the value
    # the caller passed (review L.5h item 3).
    error = _refusal(lambda: block.command_preset(_wrong("Eco")))
    message = str(error)
    assert "<bound method" not in message, "the refusal must not spell a method"
    assert "<built-in method" not in message, "the refusal must not spell a method"
    assert "Eco" in message, "the refusal names the value the caller passed"


def test_intensity_and_filter_commands() -> None:
    block = _fixture_block("A11 Ventilation")
    assert block.command_absence_min(20) == "setAbsenceMin/20"
    assert block.command_absence_max(80) == "setAbsenceMax/80"
    assert block.command_presence_min(0) == "setPresenceMin/0", "an explicit 0 is sent as 0 (N7)"
    assert block.command_presence_max(101) == "setPresenceMax/100"
    assert block.command_ack_filter_change() == "ackFilterChange"
    _refusal(lambda: block.command_presence_max(_wrong("loud")))
    _refusal(lambda: block.command_absence_min(_wrong(None)))


def test_there_is_no_set_mode_or_set_speed_writer() -> None:
    """`setMode` changes no state on the maintainer's block — do not re-add a writer [O **LC-F.10-2**].

    If a future firmware accepts `setMode`, the builder is additive and changes
    nothing else (ventilation.md §Commands); until then a writer here would send
    a command that silently does nothing and read as success on `Code 200`.
    """
    forbidden = ("command_set_mode", "command_set_speed", "command_mode", "command_speed")
    assert all(not hasattr(Ventilation, name) for name in forbidden)


def test_a_slider_is_a_timed_override_the_consumer_times() -> None:
    """A percentage slider is `setTimer` with a caller-chosen duration [D + S ventilation.md]."""
    block = _fixture_block("A11 Ventilation")
    assert block.command_timer(3600, 65, 1, VENTILATION_MANUAL_PROFILE) == "setTimer/3600/65/1/-1"
    assert block.command_automatic() == ventilation_auto_command()


# --- properties ------------------------------------------------------------


@given(st.integers(min_value=-1000, max_value=1000), st.integers(min_value=-100, max_value=1000))
@settings(max_examples=60)
def test_timer_speed_and_interval_always_land_in_their_domain(interval: int, speed: int) -> None:
    action = ventilation_timer_command(interval, speed, 0, VENTILATION_MANUAL_PROFILE)
    _, seconds, percent, mode_id, profile = action.split("/")
    assert int(seconds) == max(0, interval)
    assert 0 <= int(percent) <= VENTILATION_SPEED_MAX
    assert mode_id == "0"
    assert int(profile) == VENTILATION_MANUAL_PROFILE


@given(st.integers(min_value=0, max_value=0xFF))
def test_every_documented_reason_code_names_itself_or_keeps_the_number(code: int) -> None:
    decoded = _fixture_block("A11 Ventilation").decode("ventReason", code)
    if code <= max(int(member) for member in VentilationReason):
        assert isinstance(decoded, str)
    else:
        assert decoded == code
