"""Shading controls: ``Jalousie``, ``Window``, ``Gate``, ``WindowMonitor``.

Behaviour source: ``docs/spec/controls/shading.md`` with the shared rules of
``docs/spec/controls/README.md``. Line anchors are the *Structure File* v17
text export: §Jalousie 3684-3832, §Gate 2830-2874, §Window 6149-6199,
§WindowMonitor 6201-6248, §Central Objects 1736-1766.

The library speaks **open percent** (0 % closed, 100 % fully open) and Loxone
counts the other way on the Jalousie scale, so exactly two functions invert —
:func:`jalousie_open_percent` for the streamed side and
:func:`jalousie_position_command` for the wire (§The one inversion). Nothing
else in this module flips a scale.

Command builders return the final, escaped action segment and never a route
(README §Command construction); continuous arguments clamp and enumerations
refuse with ``argument_out_of_range`` (README §Arguments out of range).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, Final

from aioloxone._reading import as_number, as_whole_number, digital_state, text_or_empty
from aioloxone.errors import ErrorReason, LoxoneArgumentError
from aioloxone.structure.model import Control

from ._shared import (
    _refuse_unspellable_integer,
    _spellable,
    format_wire_number,
    number_argument,
    raw_bool,
    raw_number,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aioloxone.structure.model import JsonValue

__all__ = [
    "AUTO_ACTIVE_STATE",
    "AUTO_STATE_FALLBACK",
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

#: Sub-percent delta a slat command carries (README/shading §Jalousie).
LAMELLE_JITTER: Final[float] = 0.005

#: Widest jitter the builder accepts; the safe bound is unconfirmed (LC-A.10-1).
LAMELLE_JITTER_LIMIT: Final[float] = 0.009

#: The only auto marker with a document line [D §Jalousie 3732-3733].
AUTO_ACTIVE_STATE: Final[str] = "autoActive"

#: Field-delivery fallback for the auto marker; it appears in no structure-file
#: version, so this single branch is the pending half of **LC-A.10-1**.
AUTO_STATE_FALLBACK: Final[str] = "autoState"

#: Field-delivery companion of :data:`AUTO_STATE_FALLBACK` (also LC-A.10-1).
AUTO_INFO_TEXT_STATE: Final[str] = "autoInfoText"

BIT_CLOSED: Final[int] = 1
BIT_TILTED: Final[int] = 2
BIT_OPEN: Final[int] = 4
BIT_LOCKED: Final[int] = 8
BIT_UNLOCKED: Final[int] = 16


class CoverKind(StrEnum):
    """Device class a shading control drives (shading §Device-class mapping)."""

    BLIND = "blind"
    """Blinds — Jalousie animation 0 [D §Jalousie 3694-3701]."""
    SHUTTER = "shutter"
    """Shutters — Jalousie animation 1 [D §Jalousie 3694-3701]."""
    CURTAIN = "curtain"
    """Curtain — Jalousie animations 2, 4 and 5 [D §Jalousie 3694-3701]."""
    AWNING = "awning"
    """Awning — no document names it for any cover.

    Another client maps animation 6 to it [X; shading §The animation values].
    """
    GARAGE = "garage"
    """Garage door — gate animation 0 [D §Gate 2834-2840]."""
    GATE = "gate"
    """Gate — gate animations 1, 2 and 3 [D §Gate 2834-2840]."""
    DOOR = "door"
    """Folding door — gate animations 4 and 5 [D §Gate 2834-2840]."""


class MotionDirection(StrEnum):
    """Which way a cover is travelling right now (shading §Jalousie, §Gate)."""

    OPENING = "opening"
    """The cover travels towards open [shading §Jalousie, §Gate]."""
    CLOSING = "closing"
    """The cover travels towards closed [shading §Jalousie, §Gate]."""
    STOPPED = "stopped"
    """The cover stands still [shading §Jalousie, §Gate]."""
    UNKNOWN = "unknown"
    """No readable travel reading — *no direction*, never a verdict of stopped
    (review m26; shading §Improvements: ``direction`` 0 = idle, missing =
    unknown, and the WindowMonitor rule "unreadable decodes to unknown")."""


class WindowPosition(StrEnum):
    """Contact position decoded from a WindowMonitor bitmask (shading §WindowMonitor)."""

    CLOSED = "closed"
    """The contact reports closed [shading §WindowMonitor; LC-A.10-3]."""
    TILTED = "tilted"
    """The contact reports tilted [shading §WindowMonitor; LC-A.10-3]."""
    OPEN = "open"
    """The contact reports fully open [shading §WindowMonitor; LC-A.10-3]."""
    UNKNOWN = "unknown"
    """The contact reads 0 or nothing: unknown, or the sensor is offline.

    [D §WindowMonitor 6227-6240; shading.md §WindowMonitor].
    """


class JalousieAutoMode(StrEnum):
    """Sun-automation view of a Jalousie (shading §Jalousie auto row)."""

    OFF = "off"
    """Sun automation off [shading §Jalousie auto row]."""
    AUTO = "auto"
    """Regular automatic shading [shading §Jalousie auto row]."""
    SHADE = "shade"
    """The one-shot ``shade`` action to the configured shading position [D §Jalousie 3783-3785].

    It has no distinct reported state and is never decoded, only sent
    [D §Jalousie 3728-3735 + S].
    """


#: Jalousie ``details.animation`` [D §Jalousie 3694-3701]. ``3`` prints
#: "Not supported" and ``6`` appears in neither export, so neither is in the
#: table: no class is invented for them (shading §The animation values).
JALOUSIE_ANIMATIONS: Final[dict[int, CoverKind]] = {
    0: CoverKind.BLIND,
    1: CoverKind.SHUTTER,
    2: CoverKind.CURTAIN,
    4: CoverKind.CURTAIN,
    5: CoverKind.CURTAIN,
}

#: Gate ``details.animation`` [D §Gate 2834-2840]: garage door, single gate
#: left/right, gate both sides, then two folding-door spellings.
GATE_ANIMATIONS: Final[dict[int, CoverKind]] = {
    0: CoverKind.GARAGE,
    1: CoverKind.GATE,
    2: CoverKind.GATE,
    3: CoverKind.GATE,
    4: CoverKind.DOOR,
    5: CoverKind.DOOR,
}

_POSITION_STATE: Final[str] = "position"
_SHADE_POSITION_STATE: Final[str] = "shadePosition"
_ONLINE_DEVICE_CODE: Final[int] = 2
_PERCENT_SCALE: Final[float] = 100.0
_NUMBER_PRECISION: Final[int] = 6


def _clamp(value: float, low: float, high: float) -> float:
    """Return ``value`` moved inside the closed interval ``low`` … ``high``."""
    return min(max(value, low), high)


def _decimal(value: object) -> str:
    """Format a position or tilt for the wire: the shared formatter, this scale.

    The spelling — no exponent, no trailing ``.0``, no float noise — belongs to
    one function for the whole layer, :func:`aioloxone.controls._shared.format_wire_number`
    [S — README §Numbers on the wire; the accepted separator is LC-R.2c-2].
    This family adds one thing to it: positions and tilts are read to
    :data:`_NUMBER_PRECISION` decimals, so a value is rounded there first and
    the accepted wire forms stay exactly what they were (finding P.11b-8).

    The argument is validated by that formatter, which refuses a boolean,
    ``nan``, an infinity and a non-number with ``argument_out_of_range`` — this
    function used to spell ``nan`` and ``inf`` onto the wire.
    """
    return format_wire_number(round(number_argument(value), _NUMBER_PRECISION))


def _scale_to_open_percent(value: object) -> float | None:
    """Read a documented 0 … 1 position scale as open percent, clamped."""
    raw = as_number(value)
    if raw is None:
        return None
    return round(_clamp(raw, 0.0, 1.0) * _PERCENT_SCALE, _NUMBER_PRECISION)


def _open_percent_argument(value: object) -> float:
    """Validate an open-percent command argument and clamp it to 0 … 100.

    A missing or unreadable argument is refused rather than silently read as
    0 %: the caller would otherwise send a movement nobody asked for (README
    §Value reading rule 1, §Arguments out of range). The check itself is
    :func:`aioloxone.controls._shared.number_argument`, the layer's one
    command-argument gate, so a boolean, ``nan``, an infinity and a non-number
    refuse on the same word as every other family (finding P.11b-8).
    """
    return number_argument(value, minimum=0.0, maximum=_PERCENT_SCALE)


def cover_kind(animation: object, *, gate: bool = False) -> CoverKind | None:
    """Return the device class an ``animation`` code names, or *no class*.

    The Jalousie and Gate tables differ [D §Jalousie 3694-3701, §Gate
    2834-2840]; every value the table does not name — including ``3`` ("Not
    supported") and ``6``, which no export mentions — decodes to *no class*
    rather than a guess (shading §The animation values the document does not
    name).
    """
    code = as_whole_number(animation)
    if code is None:
        return None
    table = GATE_ANIMATIONS if gate else JALOUSIE_ANIMATIONS
    return table.get(code)


def jalousie_open_percent(position: object) -> float | None:
    """Convert a streamed Jalousie ``position`` to open percent.

    Loxone counts 0.0 = the upper (fully open) position and 1.0 = the lower
    (fully closed) one [D §Jalousie 3712-3716 + O], so open percent is
    ``100 * (1 - position)`` with the scale clamped; an unreadable value is
    *no information*.
    """
    raw = as_number(position)
    if raw is None:
        return None
    return round((1.0 - _clamp(raw, 0.0, 1.0)) * _PERCENT_SCALE, _NUMBER_PRECISION)


def jalousie_position_command(percent: object) -> str:
    """Build ``manualPosition/{0-100}`` from an open percent [D §Jalousie 3789-3793].

    The wire counts 0 = fully open and 100 = fully closed, so this is the one
    place the open-percent request is inverted on its way out.
    """
    return f"manualPosition/{_decimal(_PERCENT_SCALE - _open_percent_argument(percent))}"


def _tilt_argument(value: object, *, limit: float = _PERCENT_SCALE) -> float:
    """Validate a tilt-scale command argument and clamp it to ``0 … limit``.

    A tilt is a continuous scale, so an in-range number clamps; a value that is
    no number at all — text, a boolean, a non-finite float — is refused,
    because clamping a value that never had a position would send a movement
    nobody asked for (README §Arguments out of range, rule 1).
    """
    return number_argument(value, minimum=0.0, maximum=limit)


def lamelle_command(position: float, jitter: float | None = None) -> str:
    """Build ``manualLamelle/{0-100}`` from an open-tilt percent.

    The wire counts 0 = horizontal and 100 = vertical [D §Jalousie 3794-3797],
    the API's open-tilt percent counts 100 = horizontal, so the inversion
    happens here and nowhere else. The command carries :data:`LAMELLE_JITTER`
    because a slat command equal to the current position is reported to be
    ignored [I — LC-A.10-1]; pass ``0`` for the bare command.
    """
    target = _PERCENT_SCALE - _tilt_argument(position)
    delta = LAMELLE_JITTER if jitter is None else _tilt_argument(jitter, limit=LAMELLE_JITTER_LIMIT)
    return f"manualLamelle/{_decimal(min(target + delta, _PERCENT_SCALE))}"


def gate_stop_command() -> str:
    """Return the stop word for a moving Gate [D §Gate 2865-2866].

    The single flip point for LC-A.10-1: another client reports a Gate that
    answers ``stop``, never the Jalousie ``FullStop``-style spelling.
    """
    return "stop"


def gate_position_command(position: object) -> str:
    """Build the Gate position command **without** the Jalousie inversion.

    100 = open [D §Gate 2842-2843 orientation]. The Gate section documents no
    position command at all, so the word and its base ride on LC-A.10-1; this
    builder is the flip point.
    """
    return f"manualPosition/{_decimal(_open_percent_argument(position))}"


def window_stop_command() -> str:
    """Return the Window stop word [D §Window 6198-6200].

    Sent unconditionally; whether every chain drive halts instead of reversing
    is LC-A.10-2.
    """
    return "stop"


def window_open_command() -> str:
    """Return the Window full-open word [D §Window 6188-6189]."""
    return "fullopen"


def _window_states_text(raw: object) -> str | None:
    """Return the comma-separated contact text the state carries.

    Text carries itself and a whole number is a one-contact payload; anything
    else — a fraction, a boolean, a container — is *no information* rather than
    an empty list [D §WindowMonitor 6225-6232]. An empty string is the text of
    "nothing reported yet" and is returned as such.
    """
    if isinstance(raw, str):
        return raw.strip()
    code = as_whole_number(raw)
    return None if code is None else str(code)


def _window_state_from_text(field: str) -> int | None:
    """Read one contact code of the packed text.

    An empty field inside the list is 0 [D §WindowMonitor 6213-6214]; an
    unreadable field is ``None`` for that contact, never a guessed 0 [S].
    """
    stripped = field.strip()
    return 0 if not stripped else as_whole_number(stripped)


def parse_window_states(raw: object) -> tuple[int | None, ...] | None:
    """Split a ``windowStates`` payload into one code per contact.

    The state is one integer per contact, comma separated, the position in the
    text matching ``details.windows`` [D §WindowMonitor 6225-6232], so the
    contact text splits into exactly one entry per reported contact.
    """
    text = _window_states_text(raw)
    if text is None:
        return None
    return () if not text else tuple(_window_state_from_text(field) for field in text.split(","))


def window_position(value: object) -> WindowPosition | None:
    """Decode the position half of a contact bitmask.

    The position bits win over the lock bits [D §WindowMonitor 6227-6240]:
    4 → open, 2 → tilted, any other position bit or a bare lock bit → closed
    [I — LC-A.10-3 reads a bare 8/16 as a closed lockable door], no bit at all
    → unknown (sensor offline), and an unreadable code is *no information*.
    """
    code = as_whole_number(value)
    if code is None:
        return None
    if code & BIT_OPEN:
        return WindowPosition.OPEN
    if code & BIT_TILTED:
        return WindowPosition.TILTED
    if not code:
        return WindowPosition.UNKNOWN
    return WindowPosition.CLOSED


def window_unlocked(value: object) -> bool | None:
    """Report the lock half of a contact bitmask, or nothing when it carries none.

    Lock information exists only when bit 8 or bit 16 is set [D §WindowMonitor
    6233-6239].
    """
    code = as_whole_number(value)
    if code is None:
        return None
    if code & BIT_UNLOCKED:
        return True
    if code & BIT_LOCKED:
        return False
    return None


def has_lock_info(value: object) -> bool:
    """Report whether a contact code carries any lock information."""
    code = as_whole_number(value)
    return code is not None and bool(code & (BIT_LOCKED | BIT_UNLOCKED))


def _detail_rows(value: object) -> tuple[object, ...]:
    """Return the rows of a ``details`` list; a payload that is not a list has none."""
    return tuple(value) if isinstance(value, (list, tuple)) else ()


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowContact:
    """One window or door a :class:`WindowMonitor` watches.

    ``index`` is the position of this contact's value inside ``windowStates``,
    which is the array index of its ``details.windows`` entry
    [D §WindowMonitor 6214-6215]. ``room`` carries what the details carry: the
    room **uuid**, not a resolved room [D §WindowMonitor 6222].
    """

    uuid: str
    name: str
    room: str
    install_place: str
    index: int


class Jalousie(Control):
    """A blind, shutter or curtain drive with the open-percent API.

    [D §Jalousie 3684-3832] The ``mode`` state is *not* decoded: the document
    calls it "ConfigMode, not documented" and the automation state is
    ``autoActive`` (shading §Jalousie) — an earlier model read ``mode`` as an
    off/auto flag and that reading must not come back.
    """

    loxone_type: ClassVar[str] = "Jalousie"

    @property
    def cover_kind(self) -> CoverKind | None:
        """Return the device class from ``details.animation`` [D §Jalousie 3694-3701]."""
        return cover_kind(self.details.get("animation"))

    @property
    def is_automatic(self) -> bool:
        """Report whether this is a Jalousie *with Automatic* [D §Jalousie 3691-3693]."""
        return digital_state(self.details.get("isAutomatic")) is True

    @property
    def position_state_uuid(self) -> str | None:
        """Return the uuid of the ``position`` state [D §Jalousie 3713-3716]."""
        return self.states.get(_POSITION_STATE) or None

    @property
    def shade_position_state_uuid(self) -> str | None:
        """Return the uuid of the slat ``shadePosition`` state [D §Jalousie 3717-3720]."""
        return self.states.get(_SHADE_POSITION_STATE) or None

    @property
    def auto_state_uuid(self) -> str | None:
        """Return the sun-automation marker, or ``None`` when the control has none.

        ``autoActive`` is the only marker with a document line [D §Jalousie
        3732-3733]; ``autoState`` appears in field deliveries but in no
        structure-file version, so the fallback below is the single pending
        branch of **LC-A.10-1**.
        """
        return self.states.get(AUTO_ACTIVE_STATE) or self.states.get(AUTO_STATE_FALLBACK) or None

    @property
    def auto_text_uuid(self) -> str | None:
        """Return the automation text state (field delivery only, LC-A.10-1)."""
        return self.states.get(AUTO_INFO_TEXT_STATE) or None

    @staticmethod
    def open_percent(position: object) -> float | None:
        """Convert a streamed ``position`` to open percent (see :func:`jalousie_open_percent`)."""
        return jalousie_open_percent(position)

    @staticmethod
    def slat_percent(shade_position: object) -> float | None:
        """Convert a streamed ``shadePosition`` to an open-tilt percent.

        0 = horizontal, 1 = vertical [D §Jalousie 3717-3720], so the open-tilt
        reading uses the same inversion as the cover position.
        """
        return jalousie_open_percent(shade_position)

    @staticmethod
    def motion(up: object, down: object) -> MotionDirection:
        """Decode the ``up``/``down`` travel flags [D §Jalousie 3709-3712].

        Both flags readable and false is *stopped* [D]; a false flag beside
        an unreadable peer leaves the reading unknown, because the unreadable
        flag could still be true (review m26; shading §Improvements
        ``direction`` 0 = idle, missing = unknown).
        """
        up_state = digital_state(up)
        down_state = digital_state(down)
        if up_state is True:
            return MotionDirection.OPENING
        if down_state is True:
            return MotionDirection.CLOSING
        if up_state is False and down_state is False:
            return MotionDirection.STOPPED
        return MotionDirection.UNKNOWN

    @staticmethod
    def auto_mode(raw: object) -> JalousieAutoMode:
        """Read the sun-automation state ``autoActive``.

        A non-zero marker is *auto*, anything readable and zero is *off*. The
        one-shot ``shade`` action has no reported state, so this view never
        returns :attr:`JalousieAutoMode.SHADE` (shading §Jalousie, automation
        row); a missing or unreadable marker reads as *off* because the
        signature carries no *no information* case.
        """
        return JalousieAutoMode.AUTO if digital_state(raw) is True else JalousieAutoMode.OFF

    @staticmethod
    def safety_active(state: object) -> bool | None:
        """Decode ``safetyActive`` — the automatic drives' safety shutdown [D §Jalousie 3728-3729]."""
        return digital_state(state)

    @staticmethod
    def movement_locked(state: object) -> bool | None:
        """Decode ``locked`` (the QI output), which overrules the safety position [D §Jalousie 3734-3737]."""
        return digital_state(state)

    @staticmethod
    def device_online(state: object) -> bool | None:
        """Decode ``deviceState``: 0 no device, 1 offline, 2 online [D §Jalousie 3748-3750]."""
        code = as_whole_number(state)
        if code is None:
            return None
        return code == _ONLINE_DEVICE_CODE

    def open_command(self) -> str:
        """Return the full travel to the open (upper) position [D §Jalousie 3779-3780]."""
        return "FullUp"

    def close_command(self) -> str:
        """Return the full travel to the closed (lower) position [D §Jalousie 3781-3782]."""
        return "FullDown"

    def stop_command(self) -> str:
        """Return the immediate stop, which stays put [D §Jalousie 3800-3801]."""
        return "stop"

    def shade_command(self) -> str:
        """Return the one-shot shading position [D §Jalousie 3783-3784]."""
        return "shade"

    def position_command(self, open_percent: object) -> str:
        """Build the position command for an open percent (see :func:`jalousie_position_command`)."""
        return jalousie_position_command(open_percent)

    def lamelle_command(self, open_tilt_percent: object) -> str:
        """Build the slat command for an open-tilt percent (see :func:`lamelle_command`).

        The argument is typed ``object`` by the frozen interface, so a
        non-numeric value is refused the same way a position argument is.
        """
        return lamelle_command(_open_percent_argument(open_tilt_percent))


def jalousie_auto_command(mode: JalousieAutoMode | str) -> str | None:
    """Build the automation word for a mode: ``auto``, ``NoAuto`` or ``shade``.

    [D §Jalousie 3783-3790] An empty or unknown mode sends nothing — it is
    *no command*, never an empty action segment (README §Command
    construction); a non-empty word the family does not model is refused.
    A value that cannot spell itself cannot name a mode either: the ``str()``
    conversion is guarded and such a value is refused with the same word,
    named by ``_spellable``, which never runs the value's own ``str``
    (review L.5m follow-up).
    """
    # An int past the interpreter's digit limit would raise a bare
    # ``ValueError`` from ``str()`` below; refuse it typed first (review
    # L.5g Major 1, README §Arguments out of range).
    _refuse_unspellable_integer(mode)
    if isinstance(mode, JalousieAutoMode):
        text = mode.value
    else:
        try:
            text = str(mode).strip()
        except Exception:  # noqa: BLE001 - a caller's own ``str`` may raise anything; the refusal must not leak it (review L.5m follow-up)
            msg = f"unknown jalousie auto mode {_spellable(mode)}"
            raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE) from None
    if not text:
        return None
    try:
        wanted = JalousieAutoMode(text)
    except ValueError:
        msg = f"unknown jalousie auto mode {text!r}"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE) from None
    if wanted is JalousieAutoMode.AUTO:
        return "auto"
    if wanted is JalousieAutoMode.OFF:
        return "NoAuto"
    return "shade"


def jalousie_auto_mode(raw: object) -> JalousieAutoMode:
    """Read a raw sun-automation marker (see :meth:`Jalousie.auto_mode`)."""
    return Jalousie.auto_mode(raw)


class Gate(Control):
    """A gate, garage door or folding door [D §Gate 2830-2874]."""

    loxone_type: ClassVar[str] = "Gate"

    @property
    def cover_kind(self) -> CoverKind | None:
        """Return the device class from the Gate ``animation`` table [D §Gate 2834-2840]."""
        return cover_kind(self.details.get("animation"), gate=True)

    @property
    def position_state_uuid(self) -> str | None:
        """Return the uuid of the ``position`` state [D §Gate 2842-2843]."""
        return self.states.get(_POSITION_STATE) or None

    @staticmethod
    def open_percent(position: object) -> float | None:
        """Convert ``position`` to open percent: 1 = open, 0 = closed [D §Gate 2842-2843]."""
        return _scale_to_open_percent(position)

    @staticmethod
    def motion(active: object) -> MotionDirection:
        """Decode ``active``: -1 closing, 0 not moving, 1 opening [D §Gate 2844-2847].

        A missing or unreadable code reports :attr:`MotionDirection.UNKNOWN`
        — no information, not a verdict of standing still (review m26;
        shading §Improvements ``missing = unknown``).
        """
        code = as_whole_number(active)
        if code is None:
            return MotionDirection.UNKNOWN
        if code == 0:
            return MotionDirection.STOPPED
        if code > 0:
            return MotionDirection.OPENING
        return MotionDirection.CLOSING

    @staticmethod
    def prevents_opening(state: object) -> bool | None:
        """Decode ``preventOpen`` [D §Gate 2848-2850]."""
        return digital_state(state)

    @staticmethod
    def prevents_closing(state: object) -> bool | None:
        """Decode ``preventClose`` [D §Gate 2851-2853]."""
        return digital_state(state)

    def open_command(self) -> str:
        """Return the open word [D §Gate 2861-2862]."""
        return "open"

    def close_command(self) -> str:
        """Return the close word [D §Gate 2863-2864]."""
        return "close"

    def stop_command(self) -> str:
        """Return the stop word (see :func:`gate_stop_command`, LC-A.10-1)."""
        return gate_stop_command()

    def position_command(self, percent: object) -> str:
        """Build the position command (see :func:`gate_position_command`, LC-A.10-1)."""
        return gate_position_command(percent)

    def partially_open_command(self) -> str:
        """Return the partially-open word, Miniserver 14.2+ [D §Gate 2873-2874]."""
        return "PartiallyOpen"

    def state_command(self) -> str:
        """Return the state request word, Miniserver 16.2+ [D §Gate 2854-2858]."""
        return "getState"


class Window(Control):
    """A chain drive or sliding window [D §Window 6149-6199]."""

    loxone_type: ClassVar[str] = "Window"

    @property
    def position_state_uuid(self) -> str | None:
        """Return the uuid of the ``position`` state [D §Window 6153-6157]."""
        return self.states.get(_POSITION_STATE) or None

    @property
    def target_position_state_uuid(self) -> str | None:
        """Return the uuid of the ``targetPosition`` state, 11.3+ [D §Window 6171-6173]."""
        return self.states.get("targetPosition") or None

    @staticmethod
    def open_percent(position: object) -> float | None:
        """Convert ``position`` to open percent: 0 = fully closed, 1 = fully open [D §Window 6153-6157]."""
        return _scale_to_open_percent(position)

    @staticmethod
    def target_percent(target: object) -> float | None:
        """Convert ``targetPosition`` to open percent [D §Window 6171-6173]."""
        return _scale_to_open_percent(target)

    @staticmethod
    def motion(direction: object) -> MotionDirection:
        """Decode ``direction``: -1 closing, 0 idle, 1 opening [D §Window 6158-6161].

        A missing or unreadable code reports :attr:`MotionDirection.UNKNOWN`
        — the spec's own rule, ``direction`` 0 = idle, missing = unknown
        (shading §Improvements; review m26).
        """
        code = as_whole_number(direction)
        if code is None:
            return MotionDirection.UNKNOWN
        if code == 0:
            return MotionDirection.STOPPED
        if code > 0:
            return MotionDirection.OPENING
        return MotionDirection.CLOSING

    def open_command(self) -> str:
        """Return the full-open word [D §Window 6188-6189]."""
        return window_open_command()

    def close_command(self) -> str:
        """Return the full-close word [D §Window 6190-6191]."""
        return "fullclose"

    def stop_command(self) -> str:
        """Return the stop word (see :func:`window_stop_command`, LC-A.10-2)."""
        return window_stop_command()

    def position_command(self, percent: object) -> str:
        """Build ``moveToPosition/{0-100}``: 0 closed, 100 open, no inversion [D §Window 6192-6195]."""
        return f"moveToPosition/{_decimal(_open_percent_argument(percent))}"

    def slightly_open_command(self) -> str:
        """Return the partially-open word [D §Window 6196-6197]."""
        return "slightlyOpen"

    def jog_open_command(self, *, start: bool) -> str:
        """Build the jog pair for opening: ``open/on`` starts, ``open/off`` stops [D §Window 6184-6185]."""
        return "open/on" if start else "open/off"

    def jog_close_command(self, *, start: bool) -> str:
        """Build the jog pair for closing: ``close/on`` starts, ``close/off`` stops [D §Window 6186-6187]."""
        return "close/on" if start else "close/off"


def _window_contact(index: int, entry: object) -> WindowContact | None:
    """Read one ``details.windows`` row as a contact.

    ``index`` is the row's position in the array, which is the position of its
    value inside ``windowStates`` [D §WindowMonitor 6205-6224]. A row with no
    usable ``uuid`` is not a contact.
    """
    if not isinstance(entry, dict):
        return None
    uuid = entry.get("uuid")
    if not isinstance(uuid, str) or not uuid:
        return None
    return WindowContact(
        uuid=uuid,
        name=text_or_empty(entry.get("name")),
        room=text_or_empty(entry.get("room")),
        install_place=text_or_empty(entry.get("installPlace")),
        index=index,
    )


class WindowMonitor(Control):
    """The window and door monitor block [D §WindowMonitor 6201-6248]."""

    loxone_type: ClassVar[str] = "WindowMonitor"

    @property
    def contacts(self) -> tuple[WindowContact, ...]:
        """Return one record per ``details.windows`` row, in array order."""
        rows = enumerate(_detail_rows(self.details.get("windows")))
        return tuple(
            contact for contact in (_window_contact(index, entry) for index, entry in rows) if contact is not None
        )

    @staticmethod
    def parse_states(raw: object) -> tuple[int | None, ...] | None:
        """Split a ``windowStates`` payload (see :func:`parse_window_states`)."""
        return parse_window_states(raw)


@dataclass(frozen=True, slots=True, kw_only=True)
class CentralMember:
    """One member of a central object: its uuid and its ``selectedcontrols`` id.

    [D §Central Objects 1746-1749]
    """

    uuid: str
    id: int


def _central_member(entry: object) -> CentralMember | None:
    """Read one ``details.controls`` row as a member.

    A member needs both its uuid and its ``selectedcontrols`` id; a row that
    carries neither is not a member [D §Central Objects 1746-1749].
    """
    if not isinstance(entry, dict):
        return None
    uuid = entry.get("uuid")
    identifier = as_whole_number(entry.get("id"))
    if not isinstance(uuid, str) or not uuid or identifier is None:
        return None
    return CentralMember(uuid=uuid, id=identifier)


def central_members(details: Mapping[str, JsonValue]) -> tuple[CentralMember, ...]:
    """Read ``details.controls`` into members, one reader per row.

    [D §Central Objects 1746-1749] Dispatching through the central is out of
    modelled scope — consumers drive the members (shading §Central shading
    objects).
    """
    rows = _detail_rows(details.get("controls"))
    return tuple(member for member in (_central_member(entry) for entry in rows) if member is not None)


class Central(Control):
    """Base for the model-only central objects (no central command dispatch)."""

    @property
    def members(self) -> tuple[CentralMember, ...]:
        """Return the members listed in ``details.controls`` [D §Central Objects 1746-1749]."""
        return central_members(self.details)


class CentralJalousie(Central):
    """The shading central object [D §Central Objects 1742, 1764-1765]."""

    loxone_type: ClassVar[str] = "CentralJalousie"


class CentralGate(Central):
    """The gate central object [D §Central Objects 1741, 1762-1763]."""

    loxone_type: ClassVar[str] = "CentralGate"


class CentralWindow(Central):
    """The window central object [D §Central Objects 1744]."""

    loxone_type: ClassVar[str] = "CentralWindow"


#: The shading types this module registers with the area registry.
TYPES: tuple[type[Control], ...] = (
    Jalousie,
    Window,
    Gate,
    WindowMonitor,
    CentralJalousie,
    CentralGate,
    CentralWindow,
)
