"""Restriction bits, the ``jLocked`` decode, and the writability question (§6).

The 34 cases of ``structure-locks.json`` run through the projection the vector
note names (``SL-01``…``SL-22`` decode, ``SL-23``…``SL-30`` the two named
sides, ``SL-31``…``SL-34`` the side-unknown default), and the property tests
restate SR-6.1/SR-6.4 in bare bit arithmetic so the decode cannot agree with
itself by accident: the gate is the same rule written a second way, and the
fail-closed default is a subset of both explicit sides for every bitmap.

Whether these bits and locks appear for a real integration user at all is open
(``LC-A.8-1``, ``F#28``): nothing here was observed live, so every rule is the
document's, and the live question stays on the open list.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.structure import locks
from aioloxone.structure.model import Control

CASES: list[dict[str, Any]] = json.loads(
    (Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors" / "structure-locks.json").read_text(
        encoding="utf-8"
    )
)["cases"]

RESTRICTIONS = [case for case in CASES if "restrictions" in case["given"]]
LOCK = [case for case in CASES if "lock" in case["given"]]
WRITABLE = [case for case in CASES if "writable" in case["given"]]

SIDES = {"internal": False, "external": True, "unknown": None}
_LOCK_VALUES = st.sampled_from(["", '{"locked": 0}', '{"locked": 1}', '{"locked": 2}'])


def ids(cases: list[dict[str, Any]]) -> list[str]:
    """Vector ids, so a failing case names itself."""
    return [case["id"] for case in cases]


def test_every_vector_case_is_dispatched() -> None:
    """The harness dispatches every case — an undispatched key would pass silently."""
    assert len(RESTRICTIONS) + len(LOCK) + len(WRITABLE) == len(CASES)


@pytest.mark.parametrize("case", RESTRICTIONS, ids=ids(RESTRICTIONS))
def test_restrictions_vector(case: dict[str, Any]) -> None:
    """SR-6.1: each documented query on the bit map [D v17 p. 15-16]."""
    decoded = locks.Restrictions(bits=case["given"]["restrictions"])
    assert {name: getattr(decoded, name) for name in case["expect"]} == case["expect"]


@pytest.mark.parametrize("case", LOCK, ids=ids(LOCK))
def test_lock_vector(case: dict[str, Any]) -> None:
    """SR-6.3: the ``jLocked`` decode, failing open on anything unreadable."""
    state = locks.parse_lock(case["given"]["lock"])
    assert {"locked": state.locked.value, "reason": state.reason} == case["expect"]


@pytest.mark.parametrize("case", WRITABLE, ids=ids(WRITABLE))
def test_writable_vector(case: dict[str, Any]) -> None:
    """SR-6.4: the side is an input, and the unknown side fails closed."""
    spec = case["given"]["writable"]
    control = Control(
        uuid="11111111-2222-3333-4444555555555555",
        restrictions=locks.Restrictions(bits=spec["restrictions"]),
        details=spec.get("details", {}),
    )
    state = locks.parse_lock(spec["lock"])
    assert locks.is_writable(control, state, external=SIDES[spec["connection"]]) is case["expect"]


def test_restrictions_keep_the_raw_integer() -> None:
    """SR-6.1: the model decodes and keeps the bitmap; reserved bits expose nothing."""
    decoded = locks.Restrictions(bits=63)
    assert decoded.bits == 63
    assert locks.Restrictions().bits == 0
    assert locks.Restrictions().read_only is False
    assert locks.Restrictions(bits=12).external is False  # reserved bits 2-3


def test_unlocked_constant() -> None:
    """SR-6.3: the shared unlocked state is what a parse problem degrades to."""
    assert locks.UNLOCKED.is_locked is False
    assert locks.UNLOCKED.locked is locks.LockSource.NONE
    assert locks.parse_lock(None) == locks.UNLOCKED


def test_lock_sources_are_the_documented_words() -> None:
    """SR-6.3 [D v16/v17 p. 16-17]: 0 not locked, 1 visualisation, 2 logic."""
    assert [source.value for source in locks.LockSource] == ["none", "visualisation", "logic"]


def test_is_writable_is_the_pure_question_over_the_control() -> None:
    """SR-6.4: the answer comes from the control's restrictions and the lock state."""
    free = Control(uuid="a", restrictions=locks.Restrictions(bits=0))
    assert locks.is_writable(free, locks.UNLOCKED) is True
    assert locks.is_writable(free, locks.parse_lock('{"locked": 2}')) is False


@given(bits=st.integers(min_value=0, max_value=255))
def test_every_query_is_the_documented_bit(bits: int) -> None:
    """SR-6.1: ``bits & (1 << index)``, restated as bare arithmetic."""
    decoded = locks.Restrictions(bits=bits)
    assert decoded.referenced_only_internal is bool(bits & 1 << 0)
    assert decoded.read_only_internal is bool(bits & 1 << 1)
    assert decoded.referenced_only_external is bool(bits & 1 << 4)
    assert decoded.read_only_external is bool(bits & 1 << 5)
    assert decoded.referenced_only is bool(bits & (1 << 0 | 1 << 4))
    assert decoded.read_only is bool(bits & (1 << 1 | 1 << 5))
    assert decoded.external is bool(bits & (1 << 4 | 1 << 5))


@given(
    bits=st.integers(min_value=0, max_value=63),
    lock=_LOCK_VALUES,
    external=st.sampled_from([True, False, None]),
)
def test_writability_is_the_gating_bit_of_that_side(bits: int, lock: str, *, external: bool | None) -> None:
    """SR-6.4: unlocked and not read-only *for the side asked about* — nothing else."""
    control = Control(uuid="a", restrictions=locks.Restrictions(bits=bits))
    state = locks.parse_lock(lock)
    gating = {False: bits & 1 << 1, True: bits & 1 << 5, None: bits & (1 << 1 | 1 << 5)}[external]
    assert locks.is_writable(control, state, external=external) is (not state.is_locked and not gating)


@given(bits=st.integers(min_value=0, max_value=63), lock=_LOCK_VALUES)
def test_the_unknown_side_fails_closed_on_both_sides(bits: int, lock: str) -> None:
    """SR-6.4: an answer for the unknown side is an answer for *both* explicit sides."""
    control = Control(uuid="a", restrictions=locks.Restrictions(bits=bits))
    state = locks.parse_lock(lock)
    if locks.is_writable(control, state):
        assert locks.is_writable(control, state, external=False) is True
        assert locks.is_writable(control, state, external=True) is True


@given(bits=st.integers(min_value=0, max_value=63))
def test_referenced_only_never_forbids_a_command(bits: int) -> None:
    """SR-6.4 [D]: only the read-only pair says "not allowed to send any commands"."""
    control = Control(uuid="a", restrictions=locks.Restrictions(bits=bits))
    if not locks.Restrictions(bits=bits).read_only:
        assert locks.is_writable(control, locks.UNLOCKED) is True


@given(
    details=st.fixed_dictionaries(
        {
            "isAutomatic": st.booleans(),
            "animation": st.integers(min_value=0, max_value=2),
            "safetyActive": st.booleans(),
            "autoAllowed": st.booleans(),
            "autoActive": st.booleans(),
        }
    )
)
def test_the_jalousie_flags_are_not_locks(details: dict[str, Any]) -> None:
    """SR-6.5 [D v17 p. 87-88]: ``isAutomatic`` names the cover family, never a lock."""
    control = Control(uuid="a", restrictions=locks.Restrictions(bits=0), details=details)
    assert locks.is_writable(control, locks.UNLOCKED) is True


def test_house_controls_expose_their_restrictions(house: Any) -> None:
    """The synthetic house's restricted control decodes through the same queries."""
    restricted = [control for control in house.all_controls.values() if control.restrictions.bits]
    assert restricted, "the synthetic house carries no restricted control"
    for control in restricted:
        assert control.restrictions == locks.Restrictions(bits=control.restrictions.bits)
        assert locks.is_writable(control, locks.UNLOCKED, external=False) is (
            not control.restrictions.read_only_internal
        )


def test_house_carries_no_lock_state(house: Any) -> None:
    """SR-6.2/SR-6.3: the file says which controls *can* lock; the state streams.

    ``jLockable`` is the per-control capability in ``details``; the lock itself
    arrives on the ``jLocked`` text state, so nothing in a structure document
    decodes as locked.
    """
    controls = list(house.all_controls.values())
    assert any(control.lockable for control in controls), "the house carries no jLockable control"
    for control in controls:
        assert control.lockable is (control.details.get("jLockable") is True)
        assert locks.parse_lock(control.details.get("jLocked")) == locks.UNLOCKED
