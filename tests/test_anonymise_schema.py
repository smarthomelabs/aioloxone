"""The anonymiser's schema is the structure spec, not a second opinion (WP-P.11c)."""

from __future__ import annotations

from pathlib import Path

from aioloxone._anonymise_schema import CONTROL_STATES, LOCK_STATE
from aioloxone._anonymise_schema import documented_states as kept_states
from aioloxone.controls import CONTROL_TYPES
from anonymise_spec_states import documented_states

SPEC = Path(__file__).resolve().parents[1] / "docs" / "spec" / "controls"


def test_the_state_table_is_exactly_what_the_controls_spec_documents() -> None:
    assert documented_states(SPEC, CONTROL_TYPES) == CONTROL_STATES


def test_every_control_keeps_its_lock_state_and_an_undocumented_type_keeps_only_that() -> None:
    assert kept_states("Dimmer") == CONTROL_STATES["Dimmer"] | {LOCK_STATE}
    assert kept_states("MysteryBlock") == {LOCK_STATE}
    assert "position" in kept_states("Dimmer")
