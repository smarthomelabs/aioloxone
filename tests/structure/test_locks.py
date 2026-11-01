"""Restriction bits and ``jLocked`` decoding (ported table, WP-A.8).

Fork source: ``parse_control_lock`` (``helpers.py:591-620``) and its test
``tests/test_control_lock.py`` at ``d266d8e``. Semantics [D Structure File
v16/v17 "Locking and Unlocking Controls"]: text state with JSON
``{"locked": 0|1|2, "reason": "..."}``; empty string = not locked; anything
unreadable reads as unlocked (policy: a parse problem never blocks a
control). Whether a locked control refuses commands on the wire was never
observed — F#28, verification debt 13.
"""

from __future__ import annotations

import pytest

from aioloxone.structure import Control, LockSource, Restrictions, is_writable, parse_lock
from aioloxone.structure.locks import UNLOCKED


@pytest.mark.parametrize(
    ("value", "source", "reason"),
    [
        ("", LockSource.NONE, ""),
        (None, LockSource.NONE, ""),
        ('{"locked": 0, "reason": ""}', LockSource.NONE, ""),
        ('{"locked": 1, "reason": "Cleaning"}', LockSource.VISU, "Cleaning"),
        ('{"locked": 2, "reason": "Holiday mode"}', LockSource.LOGIC, "Holiday mode"),
        (1.0, LockSource.VISU, ""),  # bare number accepted (fork parity)
        ("2", LockSource.LOGIC, ""),  # bare number inside the text (fork parity)
        ("not json", LockSource.NONE, ""),
        ('{"locked": 7}', LockSource.NONE, ""),  # unknown code reads as unlocked
        ('{"locked": "x"}', LockSource.NONE, ""),
        ('["locked"]', LockSource.NONE, ""),  # JSON but not an object/number
        ({"locked": 1}, LockSource.NONE, ""),  # already-decoded dict is not a stream value
        (True, LockSource.VISU, ""),  # bool is int parity with the fork
    ],
)
def test_parse_lock_table(value: object, source: LockSource, reason: str) -> None:
    state = parse_lock(value)
    assert state.locked is source
    assert state.reason == reason
    assert state.is_locked is (source is not LockSource.NONE)


def test_unlocked_constant() -> None:
    assert parse_lock("") == UNLOCKED
    assert not UNLOCKED.is_locked


def test_restrictions_bits() -> None:
    """Bits 0/4 referenced-only, 1/5 read-only, 2..3 reserved [D]."""
    assert Restrictions(bits=0).bits == 0
    r0 = Restrictions(bits=0b000001)
    assert r0.referenced_only
    assert r0.referenced_only_internal
    assert not r0.read_only
    assert not r0.external
    r1 = Restrictions(bits=0b000010)
    assert r1.read_only
    assert r1.read_only_internal
    assert not r1.external
    r4 = Restrictions(bits=0b010000)
    assert r4.referenced_only
    assert r4.referenced_only_external
    assert r4.external
    r5 = Restrictions(bits=0b100000)
    assert r5.read_only
    assert r5.read_only_external
    assert r5.external
    both = Restrictions(bits=0b100010)
    assert both.read_only
    assert both.external
    reserved = Restrictions(bits=0b001100)  # reserved bits change nothing exposed
    assert not reserved.read_only
    assert not reserved.referenced_only


def _control(**overrides: object) -> Control:
    defaults: dict[str, object] = {"uuid": "u", "uuid_action": "a"}
    defaults.update(overrides)
    return Control(**defaults)  # type: ignore[arg-type]


def test_is_writable_matrix() -> None:
    open_control = _control()
    locked = parse_lock('{"locked": 1, "reason": "Cleaning"}')
    assert is_writable(open_control, UNLOCKED)
    assert not is_writable(open_control, locked)  # jLocked blocks [D, wire behaviour F#28 open]
    assert not is_writable(_control(restrictions=Restrictions(bits=0b000010)), UNLOCKED)
    assert not is_writable(_control(restrictions=Restrictions(bits=0b100000)), UNLOCKED)
    # referenced-only still streams values but is not read-only per the bits [D].
    assert is_writable(_control(restrictions=Restrictions(bits=0b000001)), UNLOCKED)
