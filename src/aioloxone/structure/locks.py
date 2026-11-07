"""Restriction bits, the ``jLocked`` lock state, and the writability question.

Spec: ``docs/spec/structure.md`` §6 — SR-6.1 (restriction bit map), SR-6.2
(which controls can be locked at all), SR-6.3 (lock-state decode), SR-6.4
(writability, side-scoped), SR-6.5 (``isAutomatic`` is not a lock).  Vectors:
``structure-locks.json`` (``SL-01``…``SL-22`` decode, ``SL-23``…``SL-30`` the
named sides, ``SL-31``…``SL-34`` the side-unknown default).

Nothing here decides *which* side a connection is on: that is the transport's
knowledge (the ``local`` attribute of the probe reply), and this layer answers
the pure question ``(restrictions, lock, side) → writable`` (SR-6.4).  Whether
firmware enforces the read-only bits per side or globally is unobserved —
``LC-A.8-1`` and ``F#28`` carry that live question.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:  # annotation-only: model imports locks, so locks must not import model at runtime
    from .model import Control

__all__ = ["UNLOCKED", "LockSource", "LockState", "Restrictions", "is_writable", "parse_lock"]

#: SR-6.1 [D Structure File v17 p. 15-16]: the bit index of each documented
#: restriction.  Bits 2-3 are reserved and expose nothing.
_BIT_REFERENCED_INTERNAL = 0
_BIT_READ_ONLY_INTERNAL = 1
_BIT_REFERENCED_EXTERNAL = 4
_BIT_READ_ONLY_EXTERNAL = 5

#: SR-6.3 [D v16/v17 p. 16-17]: the ``locked`` codes of the ``jLocked`` state.
#: Code ``0`` needs no constant: it and every unknown code read as not locked.
_CODE_LOCKED_BY_VISU = 1
_CODE_LOCKED_BY_LOGIC = 2


def _bit_is_set(bits: int, index: int) -> bool:
    """Return whether bit ``index`` of ``bits`` is set (SR-6.1's decode)."""
    return bool(bits & (1 << index))


@dataclass(frozen=True, slots=True, kw_only=True)
class Restrictions:
    """The ``restrictions`` bit map of one control (SR-6.1).

    Available since firmware 11.0 [D Structure File v17 p. 15-16].  The model
    only decodes; whether these bits appear for a real integration user at all
    is open (``LC-A.8-1`` — no non-zero value has ever been observed live).

    Attributes:
        bits: The raw integer exactly as delivered.
    """

    bits: int = 0

    @property
    def referenced_only_internal(self) -> bool:
        """Bit 0: show the control only inside the system-scheme block (internal)."""
        return _bit_is_set(self.bits, _BIT_REFERENCED_INTERNAL)

    @property
    def read_only_internal(self) -> bool:
        """Bit 1: visualise values, never send commands, on an internal connection."""
        return _bit_is_set(self.bits, _BIT_READ_ONLY_INTERNAL)

    @property
    def referenced_only_external(self) -> bool:
        """Bit 4: bit 0 again, for connections from outside the local network."""
        return _bit_is_set(self.bits, _BIT_REFERENCED_EXTERNAL)

    @property
    def read_only_external(self) -> bool:
        """Bit 5: bit 1 again, for connections from outside the local network."""
        return _bit_is_set(self.bits, _BIT_READ_ONLY_EXTERNAL)

    @property
    def referenced_only(self) -> bool:
        """Either referenced-only bit (0 or 4) — a placement hint, never a command ban."""
        return self.referenced_only_internal or self.referenced_only_external

    @property
    def read_only(self) -> bool:
        """Either read-only bit (1 or 5) — the fail-closed reading of an unknown side."""
        return self.read_only_internal or self.read_only_external

    @property
    def external(self) -> bool:
        """Any external-scope bit (4 or 5): this control is restricted differently externally."""
        return self.referenced_only_external or self.read_only_external


class LockSource(StrEnum):
    """Who holds the lock on a control (SR-6.3, [D v16/v17 p. 16-17])."""

    NONE = "none"
    VISU = "visualisation"
    LOGIC = "logic"


@dataclass(frozen=True, slots=True, kw_only=True)
class LockState:
    """The decoded ``jLocked`` state of one control (SR-6.3).

    Attributes:
        locked: Which source holds the lock; :attr:`LockSource.NONE` when the
            control is free or the value could not be decoded.
        reason: The reason text the device sends with a lock, kept whenever it
            is a string — including on a code that means *not locked*
            (vectors ``SL-14``/``SL-15``), so a leftover reason stays visible.
    """

    locked: LockSource = LockSource.NONE
    reason: str = ""

    @property
    def is_locked(self) -> bool:
        """Whether any source holds the lock."""
        return self.locked is not LockSource.NONE


#: The unlocked state, shared by every control whose lock state is absent or
#: unreadable (SR-6.3: a parse problem never blocks a control).
UNLOCKED: Final[LockState] = LockState()


def parse_lock(value: object) -> LockState:
    """Decode a ``jLocked`` state value (SR-6.3).

    The state streams as text: JSON ``{locked: 0|1|2, reason}`` with 0 not
    locked, 1 locked by the visualisation, 2 locked by logic, and an empty
    string meaning not locked [D Structure File v16/v17 p. 16-17].  A code
    outside those three, a missing, ``null`` or empty value, text that is not
    JSON, and JSON that is not an object all read as **not locked** — failing
    open, because the alternative turns any format surprise into a permanent
    lock.  A boolean is not a lock code; a bare number (as text or as an
    already-parsed value) is accepted defensively [I, ``F#28`` names whether
    the state ever carries one].

    Args:
        value: The raw state value.

    Returns:
        The decoded :class:`LockState`; :data:`UNLOCKED` for anything this
        decoder cannot read.
    """
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return UNLOCKED
        try:
            value = json.loads(text)
        except ValueError:
            return UNLOCKED  # SR-6.3: text that is not JSON is not locked
    if isinstance(value, dict):
        return _lock_from_members(value)
    return _lock_from_code(value)


def _lock_from_members(members: dict[str, object]) -> LockState:
    """Decode the ``{locked, reason}`` object form (SR-6.3)."""
    reason = members.get("reason")
    state = _lock_from_code(members.get("locked"))
    return LockState(locked=state.locked, reason=reason) if isinstance(reason, str) else state


def _lock_from_code(code: object) -> LockState:
    """Map one ``locked`` code to a :class:`LockState` (SR-6.3)."""
    if isinstance(code, bool) or not isinstance(code, int):
        return UNLOCKED  # a boolean is not a lock code; neither is any other type
    if code == _CODE_LOCKED_BY_VISU:
        return LockState(locked=LockSource.VISU)
    if code == _CODE_LOCKED_BY_LOGIC:
        return LockState(locked=LockSource.LOGIC)
    return UNLOCKED  # 0 and every unknown code read as not locked


def is_writable(control: Control, lock_state: LockState, *, external: bool | None = None) -> bool:
    """Answer the writability question for one control (SR-6.4).

    A command may be sent when the structure file does not mark the control
    read-only **for the side the caller is on** and the decoded lock state is
    unlocked.  The side is an input because the read-only bits are side-scoped
    in the document — bit 1 is labelled "(internal)", bit 5 "same as bit #1"
    for external connections [D Structure File v17 p. 15-16]:
    ``external=False`` asks as a local connection (bit 1 gates), ``external=True``
    as an external one (bit 5 gates), and ``external=None`` — the default, for a
    caller that cannot tell the side apart — refuses when *either* read-only bit
    is set, fail closed (vectors ``SL-31``…``SL-34``).  Referenced-only bits never forbid commands (only bits 1
    and 5 say "not allowed to send any commands"), and neither does the
    Jalousie ``isAutomatic`` flag, which names the cover family and is not a
    lock (SR-6.5, vector ``SL-28``).

    Args:
        control: The control whose restrictions apply.
        lock_state: Its decoded lock state (SR-6.3).
        external: The connection side; ``None`` means unknown.  The keyword is
            contract pending gate item CG-G10-12 — the snapshot signature
            takes no side — whose accepted default is this three-way input.

    Returns:
        ``True`` when a command may be sent.
    """
    if lock_state.is_locked:
        return False
    restrictions = control.restrictions
    if external is None:
        return not restrictions.read_only
    return not (restrictions.read_only_external if external else restrictions.read_only_internal)
