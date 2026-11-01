"""Restriction bits, the ``jLocked`` lock state and the write check.

Evidence: the ``restrictions`` bitmap is [D] *Structure File* v17,
"Controls / Optional fields" (bit 0 referenced-only internal, bit 1
read-only internal, bits 2-3 reserved, bit 4 referenced-only external,
bit 5 read-only external). Locking is [D] v16/v17 "Locking and Unlocking
Controls": ``details.jLockable`` marks a control lockable via API, and the
``jLocked`` *text state* carries JSON ``{"locked": 0|1|2, "reason": "..."}``
with ``0`` not locked, ``1`` locked by the visualisation and ``2`` locked by
logic; an empty string means not locked.

``is_writable`` judges the flags carried by the structure file and the
parsed state value only. Whether a locked control also refuses the command on
the wire was never observed (verification debt 13 in skill
``loxone-protocol``; live check F#28 in ``LIVE-CHECKS.md``), so the library
checks the flag and raises ``LoxoneLockedError`` *before* sending.

Ported from the PyLoxone fork at ``d266d8e`` (``helpers.py:585-620``,
``LOCKED_BY`` at ``:583``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from .model import Control

__all__ = ["UNLOCKED", "LockSource", "LockState", "Restrictions", "is_writable", "parse_lock"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Restrictions:
    """The ``restrictions`` bitmap of a control [D Structure File v17].

    ``bits`` is the raw integer from the structure file (0 when the field is
    missing). Bit 2 and 3 are reserved and not exposed.
    """

    bits: int = 0

    def _bit(self, index: int) -> bool:
        return bool(self.bits & (1 << index))

    @property
    def referenced_only_internal(self) -> bool:
        """Bit 0: show only inside the system scheme, not in room lists [D]."""
        return self._bit(0)

    @property
    def read_only_internal(self) -> bool:
        """Bit 1: visualise values, never send commands [D]."""
        return self._bit(1)

    @property
    def referenced_only_external(self) -> bool:
        """Bit 4: bit 0 again, for external connections [D]."""
        return self._bit(4)

    @property
    def read_only_external(self) -> bool:
        """Bit 5: bit 1 again, for external connections [D]."""
        return self._bit(5)

    @property
    def referenced_only(self) -> bool:
        """Referenced-only for this connection (internal or external bit) [D]."""
        return self.referenced_only_internal or self.referenced_only_external

    @property
    def read_only(self) -> bool:
        """Read-only for this connection (internal or external bit) [D]."""
        return self.read_only_internal or self.read_only_external

    @property
    def external(self) -> bool:
        """Whether a restriction bit applies through the external bits 4/5 [D]."""
        return self.referenced_only_external or self.read_only_external


class LockSource(StrEnum):
    """Who holds a control's ``jLocked`` lock [D Structure File v17]."""

    NONE = "none"
    VISU = "visualisation"
    LOGIC = "logic"


@dataclass(frozen=True, slots=True, kw_only=True)
class LockState:
    """The decoded ``jLocked`` state of one control."""

    locked: LockSource = LockSource.NONE
    reason: str = ""

    @property
    def is_locked(self) -> bool:
        """Whether anything holds the lock."""
        return self.locked is not LockSource.NONE


#: The state of a control that is not locked (empty, unreadable or ``locked: 0``).
UNLOCKED: Final[LockState] = LockState()

_SOURCE_BY_CODE: Final[dict[int, LockSource]] = {
    0: LockSource.NONE,
    1: LockSource.VISU,
    2: LockSource.LOGIC,
}


def _lock_state(locked: int, reason: object) -> LockState:
    source = _SOURCE_BY_CODE.get(locked, LockSource.NONE)
    text = reason if isinstance(reason, str) else ""
    return LockState(locked=source, reason=text)


def parse_lock(value: object) -> LockState:
    """Decode one ``jLocked`` state value into a :class:`LockState`.

    [D Structure File v16/v17 "Locking and Unlocking Controls"] the state is
    text holding JSON ``{"locked": 0|1|2, "reason": "..."}``; an empty string
    means not locked. The fork also accepted a bare number as the ``locked``
    value (``helpers.py:591-620``), which is kept. Anything unreadable reads
    as unlocked — a parse problem never blocks a control (policy).

    Whether a locked control really refuses API commands is unobserved; see
    F#28 and verification debt 13 (skill ``loxone-protocol``).
    """
    if value is None or value == "":
        return UNLOCKED
    if isinstance(value, int | float):
        code = int(value)
        return _lock_state(code if code in _SOURCE_BY_CODE else 0, "")
    if isinstance(value, str):
        try:
            data = json.loads(value)
        except ValueError:
            return UNLOCKED
        if isinstance(data, dict):
            try:
                code = int(data.get("locked", 0))
            except (TypeError, ValueError):
                code = 0
            return _lock_state(code if code in _SOURCE_BY_CODE else 0, data.get("reason"))
        if isinstance(data, int | float):
            return parse_lock(data)
    return UNLOCKED


def is_writable(control: Control, lock_state: LockState) -> bool:
    """Whether a command may be sent to ``control`` right now.

    False when the structure file marks the control read-only
    (``restrictions`` bit 1 or 5 [D]) or when its ``jLocked`` state reports a
    lock [D]. This judges the structure-file flags and the streamed state
    only; the wire behaviour behind a lock is unverified (F#28), so callers
    raise ``aioloxone.errors.LoxoneLockedError`` from these flags instead of
    trusting a ``Code 200`` reply (AGENTS.md rule 7).
    """
    if control.restrictions.read_only:
        return False
    return not lock_state.is_locked
