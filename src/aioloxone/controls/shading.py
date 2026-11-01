"""Shading and openings: Jalousie, Gate, Window, WindowMonitor, central objects.

Typed :class:`~aioloxone.structure.model.Control` subclasses plus the pure
semantics helpers for covers, gates, monitored contacts and their central
objects. Every protocol statement carries an evidence tag (skill
``loxone-protocol``): [D] *Structure File* v17 (line numbers of the local
text export ``StructureFile-v17.txt``), [O] observed on the maintainer's
Miniserver fw 17.2.8.28, [X] the PyLoxone fork at ``d266d8e``, [I] inferred
— behind a named helper with a ``LIVE-CHECKS.md`` entry.

Facts this module rests on (SF v17 line numbers):

* Jalousie (SF 3684-3832): ``position`` 0 = upper (open), 1 = lower
  (closed) [D SF 3714-3716]; ``shadePosition`` slats 0 = horizontal,
  1 = vertical [D SF ~3720]; ``animation`` 0 Blinds, 1 Shutters,
  2 Curtain both sides, 3 "Not supported" (Schlotterer Retrolux),
  4 Curtain Left, 5 Curtain Right [D SF 3695-3701]; commands ``FullUp``,
  ``FullDown``, ``stop``, ``shade``, ``auto``, ``NoAuto``,
  ``manualPosition/0-100`` (0 = fully open, 100 = fully closed — the
  command counts *down*, like the position stream) [D SF ~3800-3823].
* Gate (SF 2830-2873): ``position`` 1 = open, 0 = closed [D SF 2841-2842];
  ``active`` -1 closing, 0 idle, 1 opening [D SF 2843-2846];
  ``animation`` 0 Garage Door, 1-3 Gates, 4-5 Folding doors [D SF
  2834-2839]; commands ``open``/``close``/``stop``/``forceOpen``/
  ``forceClose``/``PartiallyOpen`` (14.2)/``getState`` (16.2) [D SF
  2855-2873]. ``stop`` on a moving gate and ``manualPosition`` on a Gate
  are unverified: LC-A.10-1 (fork F#34, ``cover.py:75-101``).
* Window (SF 6149-6200): ``position`` 1 = open [D SF 6153-6156];
  ``direction`` -1 closing, 1 opening [D SF 6157-6160]; commands
  ``fullopen``/``fullclose``/``moveToPosition/0-100``/``slightlyOpen``/
  ``stop`` (11.3) and the jog pairs ``open/on|off``, ``close/on|off``
  [D SF 6178-6200]. Sending ``stop`` unconditionally instead of the old
  opposite-direction heuristic is the fork's decision (upstream #501):
  LC-A.10-2.
* WindowMonitor (SF 6201-6246): ``details.windows`` array whose index
  matches the ``windowStates`` positions [D SF 6211-6224]; the state is a
  comma-separated list of per-contact bitmasks — empty = unknown/offline,
  1 closed, 2 tilted, 4 open, 8 locked, 16 unlocked [D SF 6225-6235]. The
  combined decoding (single ``8``/``16``/``4`` values on lockable doors)
  is fork-observed, not confirmed: LC-A.10-3 (fork F#24).
* Central objects (SF 1736-1784): ``details.controls`` with ``uuid`` and
  ``id``; ``selectedcontrols/{ids}/{command}`` [D]. Model only here — the
  command path belongs to the session packages.

Removed fork fiction: the PresenceDetector illuminance/noise sub-states
(``sensor.py:207-212`` — see ``security.py``) never existed in this model.

Streamed state *values* are not part of the frozen structure model: the
properties here read only the structure file (``details``) or decode values
the caller hands in. ``states`` maps a state name to its uuid; the helpers
take the streamed value (``index.state_owner()`` tells a consumer which
control a value belongs to).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, Final

from aioloxone.structure.model import Control

# Submodule import, not the structure package: controls/_shared.py
# explains the parse <-> controls cycle this avoids.
from ._shared import bits_of, raw_bool, raw_number

if TYPE_CHECKING:
    from aioloxone.structure.model import JsonValue

__all__ = [
    "BIT_CLOSED",
    "BIT_LOCKED",
    "BIT_OPEN",
    "BIT_TILTED",
    "BIT_UNLOCKED",
    "TYPES",
    "Central",
    "CentralGate",
    "CentralJalousie",
    "CentralWindow",
    "CoverKind",
    "Gate",
    "Jalousie",
    "JalousieAutoMode",
    "MotionDirection",
    "Window",
    "WindowContact",
    "WindowMonitor",
    "WindowPosition",
    "central_members",
    "cover_kind",
    "gate_position_command",
    "gate_stop_command",
    "has_lock_info",
    "jalousie_auto_command",
    "jalousie_auto_mode",
    "jalousie_open_percent",
    "jalousie_position_command",
    "lamelle_command",
    "parse_window_states",
    "raw_bool",
    "raw_number",
    "window_open_command",
    "window_position",
    "window_stop_command",
    "window_unlocked",
]

# ---------------------------------------------------------------------------
# Neutral enums (the HA mapping is B.8's, never a protocol fact)
# ---------------------------------------------------------------------------


class CoverKind(StrEnum):
    """What kind of cover a shading/opening block drives (neutral, no HA types)."""

    BLIND = "blind"
    SHUTTER = "shutter"
    CURTAIN = "curtain"
    AWNING = "awning"
    GARAGE = "garage"
    GATE = "gate"
    DOOR = "door"


class MotionDirection(StrEnum):
    """Direction a moving cover reports, decoded from its direction state."""

    OPENING = "opening"
    CLOSING = "closing"
    STOPPED = "stopped"


class WindowPosition(StrEnum):
    """Position of one monitored contact, decoded from its bitmask [D SF 6229-6234]."""

    CLOSED = "closed"
    TILTED = "tilted"
    OPEN = "open"


class JalousieAutoMode(StrEnum):
    """Sun-automation mode of a Jalousie.

    ``SHADE`` is the one-shot slat action: it has no distinct reported
    state (fork ``select.py:41-54``, unverified), so
    :func:`jalousie_auto_mode` never returns it from a streamed value.
    """

    OFF = "off"
    AUTO = "auto"
    SHADE = "shade"


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

#: ``deviceState`` value meaning "online" [D SF ~3744].
_DEVICE_STATE_ONLINE: Final = 2

_JALOUSIE_ANIMATION_KINDS: Final[Mapping[int, CoverKind]] = {
    0: CoverKind.BLIND,
    1: CoverKind.SHUTTER,
    2: CoverKind.CURTAIN,
    # 3 = "Not supported" in v17 (Schlotterer Retrolux); the fork still
    # treats it as a shutter (cover.py:122-131) [X].
    3: CoverKind.SHUTTER,
    4: CoverKind.CURTAIN,
    5: CoverKind.CURTAIN,
    # Not in the v17 Jalousie list; the fork maps 6 to an awning [X].
    6: CoverKind.AWNING,
}

_GATE_ANIMATION_KINDS: Final[Mapping[int, CoverKind]] = {
    0: CoverKind.GARAGE,
    1: CoverKind.GATE,
    2: CoverKind.GATE,
    3: CoverKind.GATE,
    # Folding doors [D SF 2838-2839]; the fork calls them doors
    # (cover.py:111-120) [X].
    4: CoverKind.DOOR,
    5: CoverKind.DOOR,
}


def cover_kind(animation: object, *, gate: bool = False) -> CoverKind | None:
    """Map the ``details.animation`` value to a neutral :class:`CoverKind`.

    [D SF v17] the value enumerates the drive type; the tables differ per
    control (Jalousie SF 3695-3701, Gate SF 2834-2839), so ``gate`` picks
    the Gate table. Unknown or missing values give ``None`` — a consumer
    must not guess a device class (fork ``cover.py:111-131``).
    """
    table = _GATE_ANIMATION_KINDS if gate else _JALOUSIE_ANIMATION_KINDS
    number = raw_number(animation)
    if number is None or number != int(number):
        return None
    return table.get(int(number))


def jalousie_open_percent(position: object) -> float | None:
    """Convert a Jalousie ``position`` value to open-percent (0 closed … 100 open).

    [D SF 3714-3716, O] Loxone counts *downward*: 0.0 is the upper (fully
    open) position, 1.0 the lower (fully closed) one; the fork inverted the
    same way (``cover.py:566-569``). Values outside 0..1 are clamped; an
    unreadable value gives ``None`` (unknown — keep the last known).
    """
    number = raw_number(position)
    if number is None:
        return None
    clamped = min(1.0, max(0.0, number))
    return 100.0 * (1.0 - clamped)


#: Largest lamelle jitter the fork allowed (still means "open"/"closed", PC-19).
_LAMELLE_JITTER_MAX: Final = 0.009
#: Deterministic default jitter inside the fork's PC-19 bounds.
_DEFAULT_LAMELLE_JITTER: Final = 0.005


def lamelle_command(position: float, jitter: float | None = None) -> str:
    """Build ``manualLamelle/{position}`` (slats; 0 = horizontal, 100 = vertical [D SF ~3808]).

    [I, fork PC-19 ``cover.py:45-69``] Loxone ignores a lamelle command
    whose value equals the current one, so the fork added a sub-percent
    jitter (0 < jitter <= 0.009, formatted with 3 decimals). This helper
    keeps that behaviour with a *deterministic* default; pass
    ``jitter=0.0`` for the raw command. The jitter bound has never been
    confirmed on hardware — LC-A.10-1 records it next to the gate
    assumptions.
    """
    clamped = min(100.0, max(0.0, position))
    delta = _DEFAULT_LAMELLE_JITTER if jitter is None else max(0.0, min(_LAMELLE_JITTER_MAX, jitter))
    return f"manualLamelle/{clamped + delta:.3f}"


def jalousie_position_command(percent: object) -> str:
    """Build ``manualPosition/{0-100}`` from an *open* percent (open 100 → ``0``).

    [D SF ~3800-3805] the command counts 0 = fully open, 100 = fully
    closed, so an open-percent consumer value is inverted here (fork
    ``cover.py:707-710`` uses the same ``map_range`` inversion).
    """
    number = raw_number(percent)
    open_percent = 0.0 if number is None else min(100.0, max(0.0, number))
    return f"manualPosition/{100.0 - open_percent}"


def gate_stop_command() -> str:
    """Return the command that should stop a moving Gate: ``stop``.

    [D SF 2861-2862] the Gate documents ``stop`` ("Stops a moving gate");
    whether firmware 17 honours it has never been observed [I, fork F#34]
    — LC-A.10-1. The fork's pre-fix code re-sent the opposite direction,
    which parks the gate at the far end instead of stopping it
    (``cover.py:75-86``).
    """
    return "stop"


def gate_position_command(position: object) -> str:
    """Build the Gate position command ``manualPosition/{0-100}`` (100 = open).

    [I] The Gate section (SF 2855-2873) documents no position command; the
    fork sends the Jalousie's ``manualPosition`` and reads the gate's
    ``position`` stream back (``cover.py:88-101``, "VERIFY"). Gate
    orientation is 1 = open [D SF 2841-2842], so *no* inversion is applied
    here (unlike the Jalousie). LC-A.10-1 covers this assumption.
    """
    number = raw_number(position)
    clamped = 0.0 if number is None else min(100.0, max(0.0, number))
    return f"manualPosition/{clamped}"


def window_stop_command() -> str:
    """Return the command that stops a moving Window: ``stop``.

    [D SF 6199-6200] documented since Miniserver 11.3. [I, fork decision
    ``cover.py:436-445``, upstream #501] it is sent unconditionally — the
    old code ran the window to the *opposite* end instead of stopping —
    and the supported firmware floor is 17.x, so no fallback is offered.
    LC-A.10-2.
    """
    return "stop"


def window_open_command() -> str:
    """Return the Window jog-open start command ``open/on`` (stop: ``open/off``) [D SF 6178-6181]."""
    return "open/on"


def parse_window_states(raw: object) -> tuple[int | None, ...] | None:
    """Split a ``windowStates`` payload into one bitmask per contact.

    [D SF 6225-6235] comma-separated integer bitmasks, position ``i``
    belonging to ``details.windows[i]``. [X fork ``window_monitor.py:90-116``]
    An empty field is ``0`` (the document calls the offline state "none"),
    a non-numeric or negative field is ``None`` (unknown — the contact
    stays available), and a completely unusable payload (``None``, bool,
    container) gives ``None`` so the caller keeps its last known values.
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int | float):
        fields = [str(raw)]
    elif isinstance(raw, str):
        if not raw.strip():
            return ()
        fields = raw.split(",")
    else:
        return None
    values: list[int | None] = []
    for field in fields:
        text = field.strip()
        if not text:
            values.append(0)
            continue
        values.append(bits_of(text))
    return tuple(values)


#: ``windowStates`` bitmask values [D SF 6229-6234].
BIT_CLOSED: Final = 1
BIT_TILTED: Final = 2
BIT_OPEN: Final = 4
BIT_LOCKED: Final = 8
BIT_UNLOCKED: Final = 16


def window_position(value: object) -> WindowPosition | None:
    """Decode one contact value to closed/tilted/open, or ``None`` when unknown.

    [D SF] the open and tilted bits win over the lock bits. [I, fork
    ``window_monitor.py:124-136``] a bare ``8``/``16`` (locked/unlocked
    without the closed bit) is a *closed* lockable door — observed for
    one reporter's door, not confirmed on hardware: LC-A.10-3.
    """
    bits = bits_of(value)
    if bits is None or bits == 0:
        return None
    if bits & BIT_OPEN:
        return WindowPosition.OPEN
    if bits & BIT_TILTED:
        return WindowPosition.TILTED
    if bits & (BIT_CLOSED | BIT_LOCKED | BIT_UNLOCKED):
        return WindowPosition.CLOSED
    return None


def window_unlocked(value: object) -> bool | None:
    """Lock state of one contact value: ``True`` unlocked, ``False`` locked, ``None`` no info.

    [I, fork ``window_monitor.py:138-154``] an open or tilted contact
    cannot be locked, so it reads as unlocked; only values carrying bit 8
    or 16 (or the open/tilted case) carry lock information. LC-A.10-3.
    """
    bits = bits_of(value)
    if bits is None or bits == 0:
        return None
    if bits & BIT_UNLOCKED:
        return True
    if bits & BIT_LOCKED:
        return False
    if bits & (BIT_OPEN | BIT_TILTED):
        return True
    return None


def has_lock_info(value: object) -> bool:
    """Whether one contact value carries a lock bit (8 or 16) [D SF 6233-6234]."""
    bits = bits_of(value)
    return bits is not None and bits != 0 and bool(bits & (BIT_LOCKED | BIT_UNLOCKED))


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowContact:
    """One monitored contact of a ``WindowMonitor`` [D SF 6211-6224].

    ``index`` is the position in ``details.windows`` and therefore the
    position of this contact's bitmask in ``windowStates``. ``uuid`` is
    "the uuid of the control which may be visualised to" [D] — on real
    files often an ``InfoOnlyDigital`` block [O fork]; the contact itself
    has no control of its own.
    """

    uuid: str
    name: str
    room: str
    install_place: str
    index: int


def _window_contacts(details: Mapping[str, JsonValue]) -> tuple[WindowContact, ...]:
    """Build the contacts of a monitor's ``details.windows`` array (tolerant)."""
    windows = details.get("windows")
    if not isinstance(windows, list):
        return ()
    contacts: list[WindowContact] = []
    seen: set[str] = set()

    def text(key: str, entry: Mapping[str, JsonValue]) -> str:
        value = entry.get(key)
        return value if isinstance(value, str) else ""

    for index, entry in enumerate(windows):
        if not isinstance(entry, Mapping):
            continue
        uuid = text("uuid", entry)
        if not uuid or uuid in seen:
            continue
        seen.add(uuid)
        contacts.append(
            WindowContact(
                uuid=uuid,
                name=text("name", entry) or uuid,
                room=text("room", entry),
                install_place=text("installPlace", entry),
                index=index,
            )
        )
    return tuple(contacts)


# ---------------------------------------------------------------------------
# Control classes (behaviour only — no extra __init__ fields)
# ---------------------------------------------------------------------------


class Jalousie(Control):
    """Jalousie / automatic blind cover (SF v17 3684-3832)."""

    loxone_type: ClassVar[str] = "Jalousie"

    @property
    def cover_kind(self) -> CoverKind | None:
        """Drive type from ``details.animation`` [D SF 3695-3701], or ``None``."""
        return cover_kind(self.details.get("animation"))

    @property
    def is_automatic(self) -> bool:
        """``details.isAutomatic``: has sun automation (automatic blinds) [D SF 3690-3692]."""
        return bool(self.details.get("isAutomatic"))

    @property
    def position_state_uuid(self) -> str | None:
        """The ``position`` state uuid, or ``None`` when the block has none [O fork ``cover.py:54``]."""
        return self.states.get("position") or None

    @property
    def shade_position_state_uuid(self) -> str | None:
        """The ``shadePosition`` (slats) state uuid, or ``None`` [D SF ~3720]."""
        return self.states.get("shadePosition") or None

    @property
    def auto_state_uuid(self) -> str | None:
        """Sun-automation state uuid: spec ``autoActive``, fork fallback ``autoState`` [O upstream #530]."""
        return self.states.get("autoActive") or self.states.get("autoState") or None

    @property
    def auto_text_uuid(self) -> str | None:
        """Info-text state uuid: spec ``infoText``, fork fallback ``autoInfoText`` [O upstream #530]."""
        return self.states.get("infoText") or self.states.get("autoInfoText") or None

    @staticmethod
    def open_percent(position: object) -> float | None:
        """Streamed ``position`` as open-percent — see :func:`jalousie_open_percent`."""
        return jalousie_open_percent(position)

    @staticmethod
    def slat_percent(shade_position: object) -> float | None:
        """Streamed ``shadePosition`` as open-tilt percent (same down-counting scale [D])."""
        return jalousie_open_percent(shade_position)

    @staticmethod
    def motion(up: object, down: object) -> MotionDirection:
        """Direction from the ``up``/``down`` flag states [D SF 3708-3712].

        [X fork ``cover.py:582-587``] both flags are checked; a Jalousie
        reporting neither reads as stopped.
        """
        if raw_bool(up) is True:
            return MotionDirection.OPENING
        if raw_bool(down) is True:
            return MotionDirection.CLOSING
        return MotionDirection.STOPPED

    @staticmethod
    def auto_mode(raw: object) -> JalousieAutoMode:
        """Streamed ``autoActive`` value as a mode — see :func:`jalousie_auto_mode`."""
        return jalousie_auto_mode(raw)

    @staticmethod
    def safety_active(state: object) -> bool | None:
        """Safety shutdown active (wind guard etc.) [D SF ~3730], automatic blinds only."""
        return raw_bool(state)

    @staticmethod
    def movement_locked(state: object) -> bool | None:
        """QI lock output [D SF ~3734] — overrules even the safety position."""
        return raw_bool(state)

    @staticmethod
    def device_online(state: object) -> bool | None:
        """``deviceState`` (0 no device, 1 offline, 2 online) [D SF ~3744] as tri-state."""
        number = raw_number(state)
        return None if number is None else number >= _DEVICE_STATE_ONLINE

    def open_command(self) -> str:
        """``FullUp`` — full up motion [D SF ~3796]."""
        return "FullUp"

    def close_command(self) -> str:
        """``FullDown`` — full down motion [D SF ~3798]."""
        return "FullDown"

    def stop_command(self) -> str:
        """``stop`` — immediate stop, keeps position [D SF ~3822]."""
        return "stop"

    def shade_command(self) -> str:
        """``shade`` — move the slats to Loxone's computed shade position [D SF ~3783]."""
        return "shade"

    def position_command(self, open_percent: object) -> str:
        """``manualPosition/`` from an open percent — see :func:`jalousie_position_command`."""
        return jalousie_position_command(open_percent)

    def lamelle_command(self, open_tilt_percent: object) -> str:
        """``manualLamelle/`` from an open-tilt percent (100 = horizontal slats [D SF ~3720]).

        The command counts 0 = horizontal (the "closed slats" in cover
        terms), 100 = vertical, so the consumer's *open-tilt* percent is
        inverted here, mirroring the fork's tilt ``map_range``
        (``cover.py:727-731``).
        """
        number = raw_number(open_tilt_percent)
        slat = 100.0 - (0.0 if number is None else min(100.0, max(0.0, number)))
        return lamelle_command(slat)


def jalousie_auto_command(mode: JalousieAutoMode | str) -> str | None:
    """Return the command word for a sun-automation mode, or ``None`` for an unknown one.

    [D SF ~3783-3789] ``auto`` enables the Automatic, ``NoAuto`` disables
    it, ``shade`` is the one-shot slat action (fork ``select.py:28-40``).
    """
    try:
        resolved = mode if isinstance(mode, JalousieAutoMode) else JalousieAutoMode(mode)
    except ValueError:
        return None
    return {JalousieAutoMode.OFF: "NoAuto", JalousieAutoMode.AUTO: "auto", JalousieAutoMode.SHADE: "shade"}[resolved]


def jalousie_auto_mode(raw: object) -> JalousieAutoMode:
    """Map the ``autoActive`` stream value to a mode (non-zero = AUTO).

    [D SF — ``autoActive`` exists for automatic blinds; O fork
    ``select.py:41-54``] the value is a 0/1 flag. ``SHADE`` is never
    returned: the one-shot action has no distinct reported state
    (unverified, fork "VERIFY").
    """
    return JalousieAutoMode.AUTO if raw_bool(raw) else JalousieAutoMode.OFF


class Gate(Control):
    """Gate / garage door cover (SF v17 2830-2873)."""

    loxone_type: ClassVar[str] = "Gate"

    @property
    def cover_kind(self) -> CoverKind | None:
        """Drive type from ``details.animation`` [D SF 2834-2839], or ``None``."""
        return cover_kind(self.details.get("animation"), gate=True)

    @property
    def position_state_uuid(self) -> str | None:
        """The ``position`` state uuid (advertises set-position support) [D SF 2841]."""
        return self.states.get("position") or None

    @staticmethod
    def open_percent(position: object) -> float | None:
        """Streamed ``position`` as open-percent; 1 = open [D SF 2841-2842], no inversion."""
        number = raw_number(position)
        if number is None:
            return None
        return 100.0 * min(1.0, max(0.0, number))

    @staticmethod
    def motion(active: object) -> MotionDirection:
        """``active``: -1 closing, 0 idle, 1 opening [D SF 2843-2846]."""
        number = raw_number(active)
        if number is not None and number < 0:
            return MotionDirection.CLOSING
        if number is not None and number > 0:
            return MotionDirection.OPENING
        return MotionDirection.STOPPED

    @staticmethod
    def prevents_opening(state: object) -> bool | None:
        """``preventOpen`` — opening currently prevented (obstruction) [D SF 2847-2849]."""
        return raw_bool(state)

    @staticmethod
    def prevents_closing(state: object) -> bool | None:
        """``preventClose`` — closing currently prevented (obstruction) [D SF 2850-2852]."""
        return raw_bool(state)

    def open_command(self) -> str:
        """``open`` [D SF 2855-2856]."""
        return "open"

    def close_command(self) -> str:
        """``close`` [D SF 2858-2859]."""
        return "close"

    def stop_command(self) -> str:
        """``stop`` — see :func:`gate_stop_command` (LC-A.10-1)."""
        return gate_stop_command()

    def position_command(self, percent: object) -> str:
        """``manualPosition/{0-100}`` (100 = open) — see :func:`gate_position_command`."""
        return gate_position_command(percent)

    def partially_open_command(self) -> str:
        """``PartiallyOpen`` — move to the configured partial position [D SF 2869-2871, since 14.2]."""
        return "PartiallyOpen"

    def state_command(self) -> str:
        """``getState`` — fetch ``[direction, position]`` [D SF 2872-2873, since 16.2]."""
        return "getState"


class Window(Control):
    """Motorised window (SF v17 6149-6200)."""

    loxone_type: ClassVar[str] = "Window"

    @property
    def position_state_uuid(self) -> str | None:
        """The ``position`` state uuid, or ``None`` [D SF 6153]."""
        return self.states.get("position") or None

    @property
    def target_position_state_uuid(self) -> str | None:
        """The ``targetPosition`` state uuid (since 11.3) [D SF 6168-6170]."""
        return self.states.get("targetPosition") or None

    @staticmethod
    def open_percent(position: object) -> float | None:
        """Streamed ``position`` as open-percent; 1 = fully open [D SF 6153-6156], no inversion."""
        number = raw_number(position)
        if number is None:
            return None
        return 100.0 * min(1.0, max(0.0, number))

    @staticmethod
    def target_percent(target: object) -> float | None:
        """Streamed ``targetPosition`` (0 = closed, 1 = open) as open-percent [D SF 6168-6170]."""
        number = raw_number(target)
        if number is None:
            return None
        return 100.0 * min(1.0, max(0.0, number))

    @staticmethod
    def motion(direction: object) -> MotionDirection:
        """``direction``: -1 closing, 0 idle, 1 opening [D SF 6157-6160]."""
        number = raw_number(direction)
        if number is not None and number < 0:
            return MotionDirection.CLOSING
        if number is not None and number > 0:
            return MotionDirection.OPENING
        return MotionDirection.STOPPED

    def open_command(self) -> str:
        """``fullopen`` — open completely [D SF 6184-6185]."""
        return "fullopen"

    def close_command(self) -> str:
        """``fullclose`` — close completely [D SF 6187-6188]."""
        return "fullclose"

    def stop_command(self) -> str:
        """``stop`` — see :func:`window_stop_command` (LC-A.10-2)."""
        return window_stop_command()

    def position_command(self, percent: object) -> str:
        """``moveToPosition/{0-100}`` where 100 is fully open [D SF 6190-6192], no inversion."""
        number = raw_number(percent)
        clamped = 0.0 if number is None else min(100.0, max(0.0, number))
        return f"moveToPosition/{clamped}"

    def slightly_open_command(self) -> str:
        """``slightlyOpen`` — move to the partially open position [D SF 6194-6195]."""
        return "slightlyOpen"

    def jog_open_command(self, *, start: bool) -> str:
        """Jog mode: ``open/on`` / ``open/off`` [D SF 6178-6181]."""
        return "open/on" if start else "open/off"

    def jog_close_command(self, *, start: bool) -> str:
        """Jog mode: ``close/on`` / ``close/off`` [D SF 6182-6183]."""
        return "close/on" if start else "close/off"


class WindowMonitor(Control):
    """Window- and door monitor (SF v17 6201-6246)."""

    loxone_type: ClassVar[str] = "WindowMonitor"

    @property
    def contacts(self) -> tuple[WindowContact, ...]:
        """The monitored contacts from ``details.windows`` [D SF 6211-6224].

        Entries without a ``uuid`` cannot get a stable identity and are
        skipped [X fork ``window_monitor.py:266-299``]; duplicate uuids
        inside one monitor are collapsed (the first index feeds them).
        """
        return _window_contacts(self.details)

    @staticmethod
    def parse_states(raw: object) -> tuple[int | None, ...] | None:
        """Decode a pushed ``windowStates`` value — see :func:`parse_window_states`."""
        return parse_window_states(raw)


@dataclass(frozen=True, slots=True, kw_only=True)
class CentralMember:
    """One entry of a central object's ``details.controls`` [D SF 1748-1751]."""

    uuid: str
    id: int


def central_members(details: Mapping[str, JsonValue]) -> tuple[CentralMember, ...]:
    """Parse ``details.controls`` of any central object (tolerant) [D SF 1748-1751]."""
    entries = details.get("controls")
    if not isinstance(entries, list):
        return ()
    members: list[CentralMember] = []
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        uuid = entry.get("uuid")
        ident = entry.get("id")
        if not isinstance(uuid, str) or not uuid:
            continue
        clean_id = ident if isinstance(ident, int) and not isinstance(ident, bool) else 0
        members.append(CentralMember(uuid=uuid, id=clean_id))
    return tuple(members)


class Central(Control):
    """Central object base: ``details.controls`` members [D SF 1736-1752].

    Model only in this package — ``selectedcontrols/{ids}/{command}`` is
    sent by the registry/session packages (B.5), which read
    :attr:`members` for the ``ids`` segment.
    """

    @property
    def members(self) -> tuple[CentralMember, ...]:
        """The member controls with their ``selectedcontrols`` ids."""
        return central_members(self.details)


class CentralJalousie(Central):
    """Central Jalousie (model only).

    Commands ``FullUp``/``FullDown``/``shade``/``auto``/``NoAuto``/``stop``
    via ``selectedcontrols`` [D SF 1764-1770].
    """

    loxone_type: ClassVar[str] = "CentralJalousie"


class CentralGate(Central):
    """Central Gate (model only; ``open``/``close``/``stop`` [D SF 1762-1763])."""

    loxone_type: ClassVar[str] = "CentralGate"


class CentralWindow(Central):
    """Central Window (model only; ``toggle``/``fullopen``/``fullclose``/``stop``/... [D SF 1778-1784])."""

    loxone_type: ClassVar[str] = "CentralWindow"


TYPES: tuple[type[Control], ...] = (
    Jalousie,
    Gate,
    Window,
    WindowMonitor,
    CentralJalousie,
    CentralGate,
    CentralWindow,
)
