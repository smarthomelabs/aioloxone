"""The remaining public callables refuse an unspellable integer with the typed word.

Review L.5g Major 1 (WP L.5h): the invariant L.5g established — every public
refusal is an aioloxone exception — was wider than what L.5g fixed. These
callables spelled a caller-supplied integer with ``str()``, ``repr()`` or an
f-string, or carried one in a ``KeyError``, before any gate could refuse it,
so an integer past ``sys.get_int_max_str_digits()`` leaked the interpreter's
bare ``ValueError``. Each row of the table below names a public caller the
review found, and the refusal word it owes: ``argument_out_of_range`` or the
builder's own word for a miss of that shape (README §Arguments out of range).
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any, Final, cast

import pytest

from aioloxone.controls.climate import (
    ClimateControllerUS,
    IRoomControllerV2,
    override_command,
    ventilation_timer_command,
)
from aioloxone.controls.energy import node_value_command, totals_command
from aioloxone.controls.inputs import updown_hold_command, updown_pulse_command
from aioloxone.controls.intercom import secured_details_request
from aioloxone.controls.lighting import LightControllerV2, lcv2_change_mood_command
from aioloxone.controls.media import command_action
from aioloxone.controls.security import alarm_arm_command, alarm_command
from aioloxone.controls.shading import jalousie_auto_command
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure import parse_structure
from fixtures import make_control

#: One digit more than the interpreter spells: ``str()`` of it raises.
UNSPELLABLE: Final[int] = 10 ** sys.get_int_max_str_digits()


def _wrong(value: object) -> Any:
    """Hand a value of the wrong shape to a builder that must refuse it."""
    return cast("Any", value)


def _light_controller() -> Any:
    """One ``LightControllerV2`` built through the structure parser.

    Review L.5h major 1 named a mood id handed to this block: the builder
    behind :meth:`LightControllerV2.command_change_mood` spelled the value
    while writing its own refusal, so the interpreter's ``ValueError`` was
    what a consumer saw.
    """
    entry = make_control(LightControllerV2.loxone_type, details={})
    return parse_structure({"controls": {"c1": entry}}).controls["c1"]


def _room_controller_v2() -> Any:
    """One ``IRoomControllerV2`` built through the structure parser.

    Review L.5h3 named its ``override_command``: the ``until`` slot went
    through the absolute-time reader and was spelled afterwards, so the
    interpreter's ``ValueError`` was what a consumer saw (review L.5h final,
    blocker 1).
    """
    entry = make_control(IRoomControllerV2.loxone_type, details={})
    return parse_structure({"controls": {"c1": entry}}).controls["c1"]


def _climate_controller_us() -> Any:
    """One ``ClimateControllerUS`` built through the structure parser.

    Review L.5h3 named three of its timer builders: each spelled the ``until``
    value in its own f-string, so the interpreter's ``ValueError`` was what a
    consumer saw (review L.5h final, blocker 1).
    """
    entry = make_control(ClimateControllerUS.loxone_type, details={})
    return parse_structure({"controls": {"c1": entry}}).controls["c1"]


def _callers() -> list[tuple[str, Callable[[], object], str]]:
    """Every public callable the review named, with the refusal word it owes.

    Each entry builds its call lazily — the value only reaches the builder
    inside the test, so a caller that refuses nothing returns a command
    instead of raising under an interpreter with no digit limit — and names
    the word the builder's own refusal carries for a miss of this shape.
    """
    return [
        (
            "override_command mode_id",
            lambda: override_command(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "override_command until",
            lambda: override_command(1, _wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "IRoomControllerV2.override_command until",
            lambda: _room_controller_v2().override_command(1, _wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "ClimateControllerUS.command_mode_timer until",
            lambda: _climate_controller_us().command_mode_timer(0, _wrong(UNSPELLABLE), 0),
            "argument_out_of_range",
        ),
        (
            "ClimateControllerUS.command_start_ventilation_timer until",
            lambda: _climate_controller_us().command_start_ventilation_timer(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "ClimateControllerUS.command_start_emergency_timer until",
            lambda: _climate_controller_us().command_start_emergency_timer(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "alarm_arm_command mode",
            lambda: alarm_arm_command(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "alarm_command action",
            lambda: alarm_command(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "jalousie_auto_command mode",
            lambda: jalousie_auto_command(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "secured_details_request uuid",
            lambda: secured_details_request(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "totals_command view",
            lambda: totals_command(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "command_action name",
            lambda: command_action(_wrong(UNSPELLABLE)),
            "no_such_command",
        ),
        (
            "updown_pulse_command direction",
            lambda: updown_pulse_command(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "updown_hold_command direction",
            lambda: updown_hold_command(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "lcv2_change_mood_command mood_id",
            lambda: lcv2_change_mood_command(None, _wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "LightControllerV2.command_change_mood mood_id",
            lambda: _light_controller().command_change_mood(_wrong(UNSPELLABLE)),
            "argument_out_of_range",
        ),
        (
            "LightControllerV2.command_learn mood_id",
            lambda: _light_controller().command_learn(_wrong(UNSPELLABLE), "Cozy"),
            "argument_out_of_range",
        ),
        (
            "ventilation_timer_command mode_id",
            lambda: ventilation_timer_command(60, 50, _wrong(UNSPELLABLE), 0),
            "argument_out_of_range",
        ),
        (
            "node_value_command view",
            lambda: node_value_command(_wrong(UNSPELLABLE), ["c1-node"]),
            "argument_out_of_range",
        ),
    ]


CASES: Final[tuple[tuple[str, Callable[[], object], str], ...]] = tuple(_callers())


@pytest.mark.parametrize(("label", "call", "word"), CASES, ids=[case[0] for case in CASES])
def test_an_unspellable_integer_refuses_typed_at_every_remaining_public_caller(
    label: str,
    call: Callable[[], object],
    word: str,
) -> None:
    """The sweep: a command builder answers a typed refusal, never a bare error.

    The review's defect was a bare ``ValueError`` escaping ``str()``,
    ``repr()``, an f-string or a ``KeyError`` that carried an integer past
    ``sys.get_int_max_str_digits()``; the sweep is the regression guard that
    no remaining public caller leaks one for that value.  The message is
    checked too, not only the word: a refusal that spells the value it
    refuses breaks inside its own text, so the property the energy and audio
    hunks exist for is that no message carries the digits (review L.5h
    minor 7).
    """
    limit = sys.get_int_max_str_digits()
    if not limit:
        pytest.skip("this interpreter sets no integer-string limit")
    with pytest.raises(LoxoneArgumentError) as excinfo:
        call()
    assert excinfo.value.reason == word, label
    message = str(excinfo.value)
    assert len(message) < 400, f"{label}: the refusal spells the refused value ({len(message)} characters)"


def _refusal_message(call: Callable[[], object]) -> str:
    """Return the message *call* owes, without its machine word."""
    with pytest.raises(LoxoneArgumentError) as excinfo:
        call()
    return str(excinfo.value.args[0])


def test_a_substituted_value_reads_as_a_sentence() -> None:
    """A phrase needs the slot of a phrase: the refusals introduce it, not a bare repr.

    ``_spellable`` answers ``repr`` for every value that is spellable and a
    noun phrase — "an integer of more than 4300 digits" — for one that is not,
    so a message written around a ``repr`` read as ``AudioZoneV2 has no an
    integer of more than 4300 digits command`` once the phrase replaced one
    (review L.5h minor 6).  Each family now introduces the value with a word
    or parentheses, and the text for a spellable value is unchanged.
    """
    limit = sys.get_int_max_str_digits()
    if not limit:
        pytest.skip("this interpreter sets no integer-string limit")
    phrase = f"an integer of more than {limit} digits"
    assert _refusal_message(lambda: command_action(_wrong(UNSPELLABLE))) == f"AudioZoneV2 has no command named {phrase}"
    assert _refusal_message(lambda: command_action(_wrong(-UNSPELLABLE))) == (
        f"AudioZoneV2 has no command named a negative integer of more than {limit} digits"
    )
    assert _refusal_message(lambda: command_action("nope")) == "AudioZoneV2 has no command named 'nope'"
    assert _refusal_message(lambda: updown_pulse_command(_wrong(UNSPELLABLE))) == (
        f"unknown rocker direction ({phrase}) for action 'pulse'"
    )
    assert (
        _refusal_message(lambda: updown_pulse_command(_wrong("nope")))
        == "unknown rocker direction ('nope') for action 'pulse'"
    )
    assert _refusal_message(lambda: totals_command(_wrong(UNSPELLABLE))).startswith(
        f"unknown EnergyFlowMonitor view ({phrase}), expected one of ["
    )
    assert _refusal_message(lambda: totals_command("nope")).startswith(
        "unknown EnergyFlowMonitor view ('nope'), expected one of ["
    )


def test_the_digit_limit_threshold_is_built_once_per_limit() -> None:
    """The shared gate compares against one cached ``10**limit`` (review L.5h minor 5).

    Building that integer inside every call was the whole cost the int branch
    of the shared gate added — 58 µs a command that carries an integer id.
    Identity is the observable that says the exponentiation ran once: two
    separately built integers of 4301 digits are never the same object.
    """
    from aioloxone.controls._shared import _digit_limit_threshold

    limit = sys.get_int_max_str_digits()
    if not limit:
        pytest.skip("this interpreter sets no integer-string limit")
    assert _digit_limit_threshold(limit) is _digit_limit_threshold(limit)
