"""WP-A.11 Ventilation: redesigned from *Structure File* v17, not ported.

The fork's ``setMode`` presets and its ``Low/Medium/High/Auto/Away`` table are
a confirmed negative on hardware (*CONFIRMED NEGATIVE 2026-09-13*, fork ``F#2``
and ``F#3``), so nothing here exposes them: speed is read from ``speed`` and
written only as a self-reverting ``setTimer`` override, and the presets are the
project's own ``timerProfiles``. See ``docs/decisions/A.11-ventilation-model.md``.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from aioloxone.controls.climate import (
    VENTILATION_MANUAL_PROFILE,
    VENTILATION_SPEED_MAX,
    NamedMode,
    Ventilation,
    VentilationMode,
    VentilationReason,
    VentilationTimerState,
    named_mode_id,
    ventilation_auto_command,
    ventilation_mode_name,
    ventilation_modes,
    ventilation_presets,
    ventilation_speed,
    ventilation_timer_command,
)
from aioloxone.structure import Structure, parse_structure
from aioloxone.structure.model import Control

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def load(*parts: str) -> dict[str, Any]:
    """A freshly loaded copy of one synthetic fixture (no project data, rule 2)."""
    payload = json.loads((FIXTURES.joinpath(*parts)).read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def by_suffix(controls: dict[str, Control], suffix: str) -> Control:
    """Pick a control of the A.11 fixture by its last uuid group (``"0001"``)."""
    matches = [control for uuid, control in controls.items() if uuid.endswith(suffix)]
    assert len(matches) == 1, f"{suffix} matched {len(matches)} controls"
    return matches[0]


@pytest.fixture(scope="session")
def a11_structure() -> Structure:
    return parse_structure(load("controls", "A.11.json"))


@pytest.fixture(scope="session")
def ventilation(a11_structure: Structure) -> Ventilation:
    control = by_suffix(dict(a11_structure.all_controls), "0006")
    assert isinstance(control, Ventilation)
    return control


@pytest.fixture(scope="session")
def ventilation_bare(a11_structure: Structure) -> Ventilation:
    control = by_suffix(dict(a11_structure.all_controls), "0007")
    assert isinstance(control, Ventilation)
    return control


# ---------------------------------------------------------------------------
# Presets: the block's own timerProfiles
# ---------------------------------------------------------------------------


def test_presets_are_the_timer_profiles_of_this_block(ventilation: Ventilation) -> None:
    """Names, intervals, speeds and mode ids come from ``details.timerProfiles`` [D]."""
    presets = ventilation.presets
    assert [preset.name for preset in presets] == ["Eco", "Comfort", "Fall asleep", "Broken profile"]
    eco = presets[0]
    assert eco.index == 0
    assert eco.interval_seconds == 3600
    assert eco.speed_percent == 30
    assert eco.speed_changeable is True
    assert eco.mode_ids == (0, 1)
    assert eco.default_mode == 1
    assert eco.use_case == "A11 eco use case"

    comfort = presets[1]
    assert comfort.index == 1
    assert comfort.speed_changeable is False
    assert comfort.use_case == ""
    assert comfort.mode_ids == (0, 1, 2, 3)


def test_a_profile_without_a_speed_is_not_invented(ventilation: Ventilation) -> None:
    """A malformed profile keeps ``None`` instead of a made-up 0 % [O fork PC-30]."""
    broken = ventilation.presets[-1]
    assert broken.interval_seconds == 0
    assert broken.speed_percent is None
    assert broken.speed_changeable is False
    assert broken.mode_ids == ()
    assert broken.default_mode is None


def test_a_block_without_profiles_has_no_presets(ventilation_bare: Ventilation) -> None:
    assert ventilation_bare.presets == ()
    assert ventilation_bare.modes == ()
    assert ventilation_bare.typed_details.timer_profiles == ()
    assert ventilation_bare.typed_details.modes == ()


def test_presets_ignore_junk_entries() -> None:
    assert ventilation_presets({"timerProfiles": "not a list"}) == ()
    junky: dict[str, object] = {"timerProfiles": [{"name": "Ok"}, {"name": 42}, "junk", {"interval": 60}]}
    (preset,) = ventilation_presets(junky)
    assert preset.name == "Ok"
    assert preset.index == 0


def test_speed_is_clamped_into_the_documented_range() -> None:
    """[D] sets no bounds, so a profile outside 0-100 is clamped, not trusted."""
    details = {
        "timerProfiles": [
            {"name": "Too fast", "interval": 60, "speed": {"value": 140, "enabled": True}},
            {"name": "Negative", "interval": 60, "speed": {"value": -20, "enabled": True}},
        ]
    }
    fast, negative = ventilation_presets(details)
    assert fast.speed_percent == VENTILATION_SPEED_MAX
    assert negative.speed_percent == 0


# ---------------------------------------------------------------------------
# Airflow modes are project-defined
# ---------------------------------------------------------------------------


def test_modes_are_read_from_the_block_itself(ventilation: Ventilation) -> None:
    """The app shows the project's names; nothing here hardcodes them [D]."""
    assert ventilation.modes == (
        NamedMode(id=0, name="Exhaust air"),
        NamedMode(id=1, name="Supply air"),
        NamedMode(id=2, name="Heat Exchanger Activated"),
        NamedMode(id=3, name="Heat exchanger deactivated"),
    )
    assert ventilation_mode_name(ventilation.details, 2) == "Heat Exchanger Activated"
    assert ventilation_mode_name(ventilation.details, 9) is None
    assert named_mode_id(ventilation.modes, "Supply air") == 1
    assert ventilation.typed_details.has_indoor_humidity is True
    assert ventilation.typed_details.has_presence_max is False
    assert ventilation.typed_details.has_presence is True
    assert ventilation.typed_details.type == 0


def test_mode_enum_labels_do_not_leak_into_a_command() -> None:
    """The observed ids are a display convenience only: resolve from the block [O]."""
    assert int(VentilationMode.HEAT_EXCHANGER_ON) == 2
    empty: dict[str, object] = {"modes": None}
    assert ventilation_modes(empty) == ()
    assert ventilation_modes({"modes": [{"name": "No id"}, {"id": "text", "name": "Text id"}]}) == (
        NamedMode(id="text", name="Text id"),
    )


# ---------------------------------------------------------------------------
# The only documented write path: setTimer
# ---------------------------------------------------------------------------


def test_timer_command_shape() -> None:
    """``setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}`` [D]."""
    assert ventilation_timer_command(3600, 50, 2, 1) == "setTimer/3600/50/2/1"
    assert ventilation_timer_command(300, 50, 2, VENTILATION_MANUAL_PROFILE) == "setTimer/300/50/2/-1"
    assert ventilation_timer_command(0, 0, 0, 0) == "setTimer/0/0/0/0"


@pytest.mark.parametrize(
    ("interval", "speed", "profile"),
    [
        (-1, 50, 0),
        (60, -1, 0),
        (60, 101, 0),
        (60, 50, -2),
    ],
)
def test_timer_command_rejects_values_the_document_does_not_allow(interval: int, speed: int, profile: int) -> None:
    """An unknown command still answers ``Code 200``, so refuse at build time [O]."""
    with pytest.raises(ValueError, match="ventilation"):
        ventilation_timer_command(interval, speed, 0, profile)


def test_auto_command_is_the_documented_stop() -> None:
    assert ventilation_auto_command() == "setTimer/0"


def test_preset_command_uses_the_profiles_own_numbers(ventilation: Ventilation) -> None:
    eco, comfort, fall_asleep, _broken = ventilation.presets
    assert ventilation.command_preset(eco) == "setTimer/3600/30/1/0"
    assert ventilation.command_preset(eco, mode_id=0) == "setTimer/3600/30/0/0"
    assert ventilation.command_preset(comfort) == "setTimer/7200/100/2/1"
    assert ventilation.command_preset(fall_asleep) == "setTimer/1800/50/0/2"


def test_preset_without_any_numbers_still_builds_a_timer(ventilation: Ventilation) -> None:
    broken = ventilation.presets[-1]
    assert ventilation.command_preset(broken) == "setTimer/0/0/0/3"


def test_the_observed_negative_has_no_command_of_its_own(ventilation: Ventilation) -> None:
    """``setMode`` does nothing on hardware, so the model has no ``command_set_mode`` [O]."""
    assert not hasattr(ventilation, "command_set_mode")
    assert not hasattr(ventilation, "command_set_speed")
    actions = {name for name in dir(ventilation) if name.startswith("command_")}
    assert actions == {
        "command_absence_max",
        "command_absence_min",
        "command_ack_filter_change",
        "command_automatic",
        "command_preset",
        "command_presence_max",
        "command_presence_min",
        "command_timer",
    }


def test_remaining_documented_writers(ventilation: Ventilation) -> None:
    assert ventilation.command_automatic() == "setTimer/0"
    assert ventilation.command_absence_min(20) == "setAbsenceMin/20"
    assert ventilation.command_absence_max(80) == "setAbsenceMax/80"
    assert ventilation.command_presence_min(30) == "setPresenceMin/30"
    assert ventilation.command_presence_max(90) == "setPresenceMax/90"
    assert ventilation.command_ack_filter_change() == "ackFilterChange"


# ---------------------------------------------------------------------------
# Reading the pushed states
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (0, 0),
        (50, 50),
        (100, 100),
        (49.6, 50),
        ("55", 55),
        (150, 100),
        (-5, 0),
        (None, None),
        ("", None),
        (float("nan"), None),
        ([], None),
    ],
)
def test_speed_percentage(raw: object, expected: int | None) -> None:
    """A speed we cannot read is unknown, never a silent 0 % [X fork PC-30]."""
    assert ventilation_speed(raw) == expected


def test_speed_state_survives_a_nan_push(ventilation: Ventilation) -> None:
    assert ventilation.decode("speed", math.nan) is None
    assert ventilation.decode("speed", 0) == 0


@pytest.mark.parametrize(
    ("state", "raw", "expected"),
    [
        ("ventReason", 7, VentilationReason.MANUAL),
        ("ventReason", 0, VentilationReason.BASIC),
        ("ventReason", 42, 42),
        ("ventReason", None, None),
        ("activeTimerProfile", -1, VentilationTimerState.MANUAL),
        ("activeTimerProfile", -2, VentilationTimerState.NO_TIMER),
        ("activeTimerProfile", 0, 0),
        ("mode", 2, 2),
        ("overwriteUntil", 1_800_000_000, 1_800_000_000),
    ],
)
def test_decode_of_the_states_with_an_encoding(
    ventilation: Ventilation, state: str, raw: object, expected: object
) -> None:
    """An unknown code stays the number; ``mode`` stays raw, it is project-defined [D]."""
    assert ventilation.decode(state, raw) == expected


def test_documented_states_of_the_observed_block(ventilation: Ventilation) -> None:
    states = ventilation.typed_states
    assert states.speed is not None
    assert states.vent_reason is not None
    assert states.active_timer_profile is not None
    assert states.overwrite_until is not None
    assert states.stopped_by is not None
    assert states.presence is not None


def test_missing_optional_states_are_none(ventilation_bare: Ventilation) -> None:
    states = ventilation_bare.typed_states
    assert states.speed is not None
    assert states.humidity_indoor is None
    assert states.air_quality_indoor is None
    assert states.temperature_target is None
    assert ventilation_bare.typed_details.has_humidity_max is False


def test_the_correct_humidity_spelling_is_read_too() -> None:
    """The document misspells ``hasIndorHumidity``; a correct spelling still works [D]."""
    control = Ventilation(uuid="a1100000-0000-4000-8000-00000000000000f6", details={"hasIndoorHumidity": True})
    assert control.typed_details.has_indoor_humidity is True


def test_the_control_timer_command_is_the_shared_builder(ventilation: Ventilation) -> None:
    assert ventilation.command_timer(300, 50, 2, VENTILATION_MANUAL_PROFILE) == "setTimer/300/50/2/-1"
