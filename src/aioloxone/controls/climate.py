"""Climate and ventilation controls: IRCv2, IRC v1, central HVAC, AC split, Ventilation.

Rebuilt from `docs/spec/controls/climate.md`, `docs/spec/controls/ventilation.md`
and the shared conventions of `docs/spec/controls/README.md`; the vectors of
`docs/spec/vectors/controls-climate.json` pin the crisp rules. Evidence tags are
the README's: [D] Loxone *Structure File* v17 (v16 where the rule is older),
[O] a `LIVE-CHECKS.md` observation, [R] the Config 17.2.8.28 command table,
[X] another client's observed behaviour read as a behaviour reference and never
transcribed, [I] inferred — each one sitting behind the single named helper,
constant or class variable its section names, with the `LC-<id>` question that
can settle it. `[S]` marks a specification decision.

Every command builder here is a pure function over control state plus arguments
that returns the **final, escaped action segment**; the transport prepends the
route (README §Command construction). A builder that decides there is nothing to
send never returns a sendable segment (README §Command construction, `ctl-cl-016`).

Registration follows README §Registration: this module owns its Loxone type
names through :data:`TYPES`, and `aioloxone.controls.build_registry` turns those
into the parser's mapping, so no other lane ever edits this file to add a type.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import IntEnum, IntFlag, StrEnum
from typing import TYPE_CHECKING, Any, ClassVar, Final, Never

from aioloxone._reading import as_count, as_number, as_whole_number, parse_json_text, text_or_none
from aioloxone.errors import ErrorReason, LoxoneArgumentError
from aioloxone.redaction import hidden_repr
from aioloxone.structure import units as structure_units
from aioloxone.structure.model import Control

from ._shared import (
    _refuse_unspellable_integer,
    _spellable,
    format_wire_number,
    number_argument,
    raw_bool,
    whole_number_argument,
)

if TYPE_CHECKING:
    from aioloxone.structure.model import MsInfo
    from aioloxone.structure.units import TemperatureUnit

__all__ = [
    "COOLING_ALLOWED_FLAG",
    "CUSTOM_TEMPERATURE_FLAG",
    "HEATING_ALLOWED_FLAG",
    "OVERRIDE_UNTIL_OPEN",
    "TEMPERATURE_SCALE",
    "TEMPERATURE_STEP",
    "TYPES",
    "VENTILATION_MANUAL_PROFILE",
    "VENTILATION_SPEED_MAX",
    "AcControl",
    "AcControlMode",
    "ActiveMode",
    "ActiveState",
    "CapabilityBits",
    "ClimateAction",
    "ClimateController",
    "ClimateControllerUS",
    "ClimateMode",
    "ClimateTargetState",
    "CustomTemperature",
    "IRoomController",
    "IRoomControllerV2",
    "LegacyRoomMode",
    "NamedMode",
    "OperatingMode",
    "OverrideEntry",
    "SourceRef",
    "Ventilation",
    "VentilationDetails",
    "VentilationMode",
    "VentilationPreset",
    "VentilationReason",
    "VentilationTimerState",
    "ac_action",
    "ac_climate_mode",
    "active_state_from_raw",
    "capability_modes",
    "format_temperature",
    "named_mode_id",
    "named_mode_name",
    "override_command",
    "override_reason",
    "packed_custom_temperature",
    "parse_named_modes",
    "parse_override_entries",
    "schedule_preset_commands",
    "set_temperature_plan",
    "step_temperature_command",
    "temperature_unit",
    "unpack_custom_temperature",
    "ventilation_auto_command",
    "ventilation_mode_name",
    "ventilation_modes",
    "ventilation_presets",
    "ventilation_speed",
    "ventilation_timer_command",
]

# --- documented constants -------------------------------------------------

#: Bit 0x10 of a packed schedule value marks a custom temperature — the
#: document's "5th bit", counted from 1 [D §IRC Daytimer v2 2398].
CUSTOM_TEMPERATURE_FLAG: Final[int] = 0x10

#: Bit 0x20 of a packed value: heating allowed for that custom temperature
#: [D §IRC Daytimer v2 2410].
HEATING_ALLOWED_FLAG: Final[int] = 0x20

#: Bit 0x40 of a packed value: cooling allowed [D §IRC Daytimer v2 2412].
COOLING_ALLOWED_FLAG: Final[int] = 0x40

#: A packed value carries the target temperature multiplied by this factor in
#: bits 8-23 as a signed int16 — 2560 per kelvin [D §IRC Daytimer v2 2404-2415].
TEMPERATURE_SCALE: Final[int] = 10

#: The `{until}` slot text for an override that carries a temperature but no end
#: time, so the target cannot slide into `{until}`: the sibling `startmodetimer`
#: uses -1 for "always on" [D §ClimateControllerUS 2031-2036; I — **LC-A.11-1**].
OVERRIDE_UNTIL_OPEN: Final[str] = "-1"

#: The document's own step for `increasetemperature`/`decreasetemperature`, and
#: the step the Eco offsets are floored onto [D §IRCv2 3304-3310].
TEMPERATURE_STEP: Final[float] = 0.5

#: The `timerProfileIdx` / `activeTimerProfile` value of the manual timer the app
#: owns — the block delivers no profile for it [D §Ventilation 6024-6031,
#: 6098-6105 + O **LC-F.10-2**].
VENTILATION_MANUAL_PROFILE: Final[int] = -1

#: The top of the ventilation speed scale [D §Ventilation 6069-6070].
VENTILATION_SPEED_MAX: Final[int] = 100

# --- module-private domains ----------------------------------------------

#: The comfort-tolerance command domain — the document's "Min = 0.5, max = 3.0"
#: [D §IRCv2 3252-3258].
_TOLERANCE_MIN: Final[float] = 0.5
_TOLERANCE_MAX: Final[float] = 3.0

#: Highest documented override-reason code [D §IRCv2 3086-3106].
_MAX_REASON: Final[int] = 20

#: Largest documented IRC v1 service-mode, room-mode and temperature-id codes
#: [D §IRC v1 3340-3420].
_MAX_SERVICE_MODE: Final[int] = 4
_MAX_ROOM_MODE: Final[int] = 6
_MAX_ROOM_TEMPERATURE_ID: Final[int] = 7
_UNSELECTABLE_ROOM_MODES: Final[frozenset[int]] = frozenset({1, 2})

#: `ClimateController.autoMode` counts from -1 [D §ClimateController 1836-1842].
_MIN_AUTO_MODE: Final[int] = -1
_MAX_AUTO_MODE: Final[int] = 2

#: `ClimateControllerUS.setMode` counts from 0 — its own table, never shared with
#: `autoMode` [D §ClimateControllerUS 2018-2025].
_MIN_US_MODE: Final[int] = 0
_MAX_US_MODE: Final[int] = 3

#: A duration below this is not a duration; a documented duration floor clamps
#: here rather than refusing (README §Arguments out of range, the duration rule).
_MIN_DURATION: Final[int] = 0

#: The lowest documented absolute-time slot: `-1` is the "always / open" sentinel
#: and `0` the "stop" one [D §ClimateControllerUS 2015-2043; `OVERRIDE_UNTIL_OPEN`
#: carries the same -1 for an override with no end time], so an epoch second is
#: positive and -10 names no documented instant.
_MIN_ABSOLUTE_TIME: Final[int] = -1

#: `pauseUntil` sentinel: 0 means no pause [D §ACControl 6675-6677]; -1 means a
#: constant pause and stays an ordinary integer reading.
_PAUSE_NONE: Final[int] = 0

#: The most significant decimal the temperature formatter keeps — README
#: §Numbers on the wire allows no float noise onto the wire.
_NUMBER_PRECISION: Final[int] = 6

_UINT8_MASK: Final[int] = 0xFF
_UINT16_MASK: Final[int] = 0xFFFF
_INT16_BIAS: Final[int] = 0x8000
_INT16_SPAN: Final[int] = 0x10000

#: The lowest speed percentage the ventilation builders accept after clamping.
_SPEED_MIN: Final[int] = 0


# --- shared private readers -----------------------------------------------


#: The text spellings a *details* flag carries in the structure files this lane
#: reads. States never use them — §Digital admits only `on`/`off` there [O
#: spelling, `tests/fixtures/controls/A.11.json`
#: `singleComfortTemperature: "true"`, and `details.modes[].isTimer`].
_TEXT_BOOLEAN: Final[Mapping[str, bool]] = {"true": True, "false": False}


def _flag_or_false(value: object) -> bool:
    """Decode a details flag whose absence means *not enabled* [D details tables].

    A details flag is a digital value, and the structure files additionally carry
    the words `"true"`/`"false"` for the same thing [O spelling]; unlike a live
    digital state, an unreadable details flag means *not enabled* rather than
    *no information*.
    """
    flag = raw_bool(value)
    if flag is not None:
        return flag
    if isinstance(value, str):
        return _TEXT_BOOLEAN.get(value.strip().lower(), False)
    return False


def _as_list(value: object) -> list[Any]:
    """Accept a list that arrives as inline JSON text as well as the list [O shape]."""
    parsed = parse_json_text(value)
    return list(parsed) if isinstance(parsed, list) else []


def _as_mapping(value: object) -> Mapping[str, Any]:
    """Accept an object that arrives as inline JSON text as well as the object [O shape]."""
    parsed = parse_json_text(value)
    return parsed if isinstance(parsed, Mapping) else {}


def _clamp(value: float, low: float, high: float) -> float:
    """Clamp a continuous-scale argument into its documented domain [S README §Arguments]."""
    return min(max(value, low), high)


def _floor_to_step(value: float, step: float = TEMPERATURE_STEP) -> float:
    """Floor an Eco offset down onto the documented 0.5 step, never below 0.

    The floor is this library's own choice: the document's 0.5 step belongs to
    other commands, not to the absent-min/max offsets [P — climate.md §The
    set-temperature plan].

    Two finite targets can still name an offset no float holds once it is
    counted in steps — comfort 21 °C and a target of ``-1e308`` give an
    infinite step count — and ``math.floor`` would raise a bare
    ``OverflowError`` on it. Such an offset is refused with
    ``argument_out_of_range`` here, at the arithmetic boundary (review P.11b
    item 4; README §Arguments out of range).
    """
    steps = value / step
    if not math.isfinite(steps):
        _refuse("offset", value)
    return round(max(0.0, math.floor(steps) * step), _NUMBER_PRECISION)


def _refuse(argument: str, value: object, word: ErrorReason = ErrorReason.ARGUMENT_OUT_OF_RANGE) -> Never:
    """Refuse an argument before it reaches the wire [S README §Refusal words].

    The value is spelled message-safe: ``repr`` of an integer past the
    interpreter's integer-string limit would raise a bare ``ValueError``
    inside the refusal itself (backlog L.5g item 3).
    """
    msg = f"{argument} is not an accepted value: {_spellable(value)}"
    raise LoxoneArgumentError(msg, reason=word)


def _absolute_time(value: object, *, argument: str = "until") -> int:
    """Return one absolute-time slot exactly, refusing one that is not a whole second.

    Every timer in this family writes its end time as a *Loxone epoch second* —
    seconds since 2009-01-01 — with two documented sentinels, `0` (stop) and `-1`
    (always / open) [D §ClimateControllerUS 2015-2043; I — **LC-A.11-1** for the
    override's own -1]. Nothing states a fraction, and a value below -1 names no
    documented instant, so both refuse with ``argument_out_of_range`` [README
    §Arguments out of range].

    The read is :func:`aioloxone._reading.as_count`, not the float-based
    ``as_whole_number``: an ``int`` is kept as it stands, so a stamp past
    ``2**53`` does not quietly lose its low bit on the way to the wire (finding
    P.11b-5).

    Every caller writes the returned second into an f-string, so a whole second
    past the interpreter's integer-string limit would raise its bare
    ``ValueError`` there; the shared digit gate refuses it here instead, in
    either sign (review L.5h3, README §Arguments out of range).
    """
    whole = as_count(value)
    if whole is None or whole < _MIN_ABSOLUTE_TIME:
        _refuse(argument, value)
    _refuse_unspellable_integer(whole)
    return whole


def _id_segment(value: int | str, *, argument: str) -> str:
    """Return the action-segment text of an id argument, refusing a non-id.

    Ids are enumerated arguments: a typo'd id is indistinguishable from success
    without a read-back, so it never reaches the wire [S README §Arguments out of
    range, `ctl-cl-019`]. Which ids a block actually offers is the control's own
    check against its own tables.
    """
    if isinstance(value, bool):
        _refuse(argument, value)
    if isinstance(value, int):
        # An int past the interpreter's digit limit would raise a bare
        # ``ValueError`` from ``str()``; the helper refuses it typed instead
        # (review L.5g Major 1, README §Arguments out of range).
        return str(whole_number_argument(value))
    if isinstance(value, str):
        text = value.strip()
        if text and text.lstrip("-").isdigit():
            return text
    _refuse(argument, value)


# --- the neutral vocabularies ---------------------------------------------


class ClimateMode(StrEnum):
    """The library-neutral climate modes every climate family maps into."""

    OFF = "off"
    AUTO = "auto"
    HEAT = "heat"
    COOL = "cool"
    HEAT_COOL = "heat_cool"
    DRY = "dry"
    FAN_ONLY = "fan_only"


class ClimateAction(StrEnum):
    """What a climate device is doing right now."""

    OFF = "off"
    IDLE = "idle"
    HEATING = "heating"
    COOLING = "cooling"
    DRYING = "drying"
    FAN = "fan"


class OperatingMode(IntEnum):
    """IRCv2 `operatingMode`/`currentMode`: -1 … 5 [D §IRCv2 3064-3078, 3188-3192]."""

    OFF = -1
    AUTO_HEAT_COOL = 0
    AUTO_HEAT = 1
    AUTO_COOL = 2
    MANUAL_HEAT_COOL = 3
    MANUAL_HEAT = 4
    MANUAL_COOL = 5

    @classmethod
    def from_code(cls, code: object) -> OperatingMode | None:
        """Return the mode a code names, or ``None`` for a code with no table row."""
        value = as_whole_number(code)
        if value is None:
            return None
        try:
            return cls(value)
        except ValueError:
            return None

    @property
    def climate_mode(self) -> ClimateMode:
        """The neutral mode this operating mode presents.

        Every automatic code reads ``AUTO``: 0 (heat and cool), 1 ("Automatic,
        only heating allowed") and 2 (only cooling allowed) are the schedule
        running, with one side forbidden in 1 and 2. Whether the room is heating
        or cooling right now is the action (`currentMode`, `prepareState`), not
        the mode, so a consumer that writes `setOperatingMode/1` reads ``AUTO``
        back. The manual codes keep their side: 3 ``HEAT_COOL``, 4 ``HEAT``,
        5 ``COOL``; -1 is ``OFF`` [D §IRCv2 3064-3078 + S owner ruling
        2026-11-11, climate.md §IRoomControllerV2 *Mode presentation*].
        """
        return _OPERATING_TO_CLIMATE[self]


class ActiveMode(IntEnum):
    """IRCv2 timer-mode ids 0 … 4 [D §IRCv2 States 3055-3063]."""

    ECONOMY = 0
    COMFORT = 1
    BUILDING_PROTECT = 2
    MANUAL = 3
    OFF = 4

    @classmethod
    def from_code(cls, code: object) -> ActiveMode | None:
        """Return the mode a code names, or ``None`` — never a guessed label [S]."""
        value = as_whole_number(code)
        if value is None:
            return None
        try:
            return cls(value)
        except ValueError:
            return None


class CapabilityBits(IntFlag):
    """IRCv2 capability masks under the README §Bit bases default `1 << (N - 1)`.

    The document names the members "1 Bit = Active Heat possible … 6 Bit =
    Passive Cooling" — a 1-based list with no bit 0 — so bit *N* is
    ``1 << (N - 1)`` [D §IRCv2 3029-3036, 3193-3200; I — **LC-A.12-2**]. The
    0-based reading (`1 << N`) is the one-line flip, and it is this one class
    body for every consumer (`ctl-cl-032`).
    """

    ACTIVE_HEAT = 1
    ACTIVE_COOL = 2
    SHADING = 4
    VENTILATION = 8
    RESERVED = 16
    PASSIVE_COOLING = 32


class LegacyRoomMode(IntEnum):
    """IRC v1 `mode` codes 0 … 6 [D §IRC v1 3360-3420]."""

    AUTOMATIC = 0
    AUTOMATIC_HEATING = 1
    AUTOMATIC_COOLING = 2
    AUTOMATIC_HEAT = 3
    AUTOMATIC_COOL = 4
    MANUAL_HEAT = 5
    MANUAL_COOL = 6


class VentilationMode(IntEnum):
    """The documented ventilation airflow-mode table [D §Ventilation 5925-5936].

    Vocabulary for consumers only. What a block's `mode` state carries and what
    a `setTimer` `{modeId}` argument takes are the *project's own* ids from
    `details.modes`, never a member of this enum [D §Ventilation 6071-6072].
    """

    EXHAUST = 0
    SUPPLY = 1
    HEAT_EXCHANGER_ON = 2
    HEAT_EXCHANGER_OFF = 3


class VentilationReason(IntEnum):
    """Ventilation `ventReason` codes 0 … 10 [D §Ventilation 5992-6016]."""

    BASIC = 0
    """``ventReason`` 0: basic ventilation — a fact, not absence [D §Ventilation 5992-6016]."""
    INCREASED = 1
    """``ventReason`` 1: increased ventilation [D §Ventilation 5992-6016]."""
    RESERVED_2 = 2
    """``ventReason`` 2: reserved by the document [D §Ventilation 5992-6016]."""
    RESERVED_3 = 3
    """``ventReason`` 3: reserved by the document [D §Ventilation 5992-6016]."""
    STOP = 4
    """``ventReason`` 4: stopped through the ``St`` input [D §Ventilation 5992-6016]."""
    WINDOW_OPEN = 5
    """``ventReason`` 5: window state through the ``Iw`` input [D §Ventilation 5992-6016]."""
    TURBO = 6
    """``ventReason`` 6: turbo through the ``Tb`` input [D §Ventilation 5992-6016]."""
    MANUAL = 7
    """``ventReason`` 7: manual (timer) operation [D §Ventilation 5992-6016]."""
    EXHAUST = 8
    """``ventReason`` 8: exhaust through the ``Ex`` input [D §Ventilation 5992-6016]."""
    FALL_ASLEEP = 9
    """``ventReason`` 9: fall-asleep through the ``Sl`` input [D §Ventilation 5992-6016]."""
    FROST_PROTECTION = 10
    """``ventReason`` 10: frost protection, firmware 10.2 and later [D §Ventilation 5992-6016]."""


class VentilationTimerState(IntEnum):
    """The negative `activeTimerProfile` readings [D §Ventilation 6024-6031]."""

    MANUAL = -1
    """``-1``: the app's own manual timer, not delivered by the Miniserver [D §Ventilation 6024-6031]."""
    NO_TIMER = -2
    """``-2``: no timer is active [D §Ventilation 6024-6031]."""
    SOMEONE_CHANGING_SETTINGS = -3
    """``-3``: someone else is changing the settings [D §Ventilation 6024-6031]."""


#: Every automatic code presents as AUTO; heating or cooling right now is the
#: action, not the mode (climate.md §IRoomControllerV2 *Mode presentation*) [S].
_OPERATING_TO_CLIMATE: Final[Mapping[OperatingMode, ClimateMode]] = {
    OperatingMode.OFF: ClimateMode.OFF,
    OperatingMode.AUTO_HEAT_COOL: ClimateMode.AUTO,
    OperatingMode.AUTO_HEAT: ClimateMode.AUTO,
    OperatingMode.AUTO_COOL: ClimateMode.AUTO,
    OperatingMode.MANUAL_HEAT_COOL: ClimateMode.HEAT_COOL,
    OperatingMode.MANUAL_HEAT: ClimateMode.HEAT,
    OperatingMode.MANUAL_COOL: ClimateMode.COOL,
}

#: Operating modes that mean "a hand took over" (climate.md §The set-temperature plan).
_MANUAL_OPERATING_MODES: Final[frozenset[OperatingMode]] = frozenset(
    {OperatingMode.MANUAL_HEAT_COOL, OperatingMode.MANUAL_HEAT, OperatingMode.MANUAL_COOL}
)

#: Operating modes that let the schedule drive the unit.
_AUTOMATIC_OPERATING_MODES: Final[frozenset[OperatingMode]] = frozenset(
    {OperatingMode.AUTO_HEAT_COOL, OperatingMode.AUTO_HEAT, OperatingMode.AUTO_COOL}
)

#: The 0 … 20 override-reason slugs. The code table is [D §IRCv2 3086-3106]; the
#: English slugs are this library's translation keys [I — **LC-A.11-3**, a wording
#: review and not a protocol question].
_OVERRIDE_REASONS: Final[tuple[str, ...]] = (
    "none",
    "presence-comfort",
    "window-eco",
    "comfort-override",
    "eco-override",
    "eco-plus-override",
    "prepare-heat",
    "prepare-cool",
    "overridden-by-source",
    "cooling-forbidden",
    "heating-forbidden",
    "manual",
    "no-cooling",
    "no-heating",
    "low-request",
    "pause-timer",
    "different-mode",
    "load-shedding",
    "locked",
    "device-offline",
    "different-from-central",
)


# --- number encodings -----------------------------------------------------


def format_temperature(value: float) -> str:
    """Format a number for a command path: dot, shortest form, no float noise.

    ``22.0`` → ``"22"``, ``21.5`` → ``"21.5"``, ``21.500000000000004`` →
    ``"21.5"``, and an explicit 0 stays ``"0"`` (owner decision N7: an explicit
    zero is sent as zero, never replaced by a default) [S README §Numbers on the
    wire; `ctl-cl-013`]. Whether every firmware accepts the dot whatever the
    project locale is **LC-R.2c-2**, and this is the layer's one number-format
    helper, so that question stays one function.

    The argument is validated by :func:`_shared.number_argument`, the layer's
    one command-argument gate, rather than by a check of this function's own: a
    boolean, ``nan``, an infinity and anything that is not a number refuse with
    ``argument_out_of_range`` there (README §Arguments out of range; finding
    P.11b-8).
    """
    number = number_argument(value)
    rounded = round(number, _NUMBER_PRECISION)
    if rounded == 0:
        # -0.0 and 0.0 are the same wire value, and 0 is what the document prints.
        rounded = 0.0
    return f"{rounded:.{_NUMBER_PRECISION}f}".rstrip("0").rstrip(".") or "0"


@dataclass(frozen=True, slots=True, kw_only=True)
class CustomTemperature:
    """An unpacked IRCv2 schedule value: mode byte, permissions and target.

    The layout is the documented one: the low byte is the mode/flag byte, ``0x10``
    marks a custom temperature, ``0x20`` heating allowed, ``0x40`` cooling
    allowed, and bits 8-23 hold the target x 10 as int16
    [D §IRC Daytimer v2 2383-2421].
    """

    raw: int
    mode: int
    is_custom: bool
    temperature: float | None
    heating_allowed: bool
    cooling_allowed: bool


def packed_custom_temperature(temperature: float, *, heating: bool, cooling: bool) -> int:
    """Pack a custom temperature into the documented uint32 schedule value.

    22.5 °C with heating only is the document's own worked example, **57648**
    [D §IRC Daytimer v2 2386-2415; `ctl-cl-001`]. The target goes in as a signed
    int16 so a Fahrenheit project below zero round-trips (`ctl-cl-003`), and 0 is
    a value, not absence (`ctl-cl-004`, N7).
    """
    scaled = as_number(temperature)
    if scaled is None:
        _refuse("temperature", temperature)
    tenths = round(scaled * TEMPERATURE_SCALE)
    flags = (
        CUSTOM_TEMPERATURE_FLAG | (HEATING_ALLOWED_FLAG if heating else 0) | (COOLING_ALLOWED_FLAG if cooling else 0)
    )
    # The wire field is uint32, so a negative target goes out as two's complement.
    return ((tenths & _UINT16_MASK) << 8) | flags


def unpack_custom_temperature(mode_id: float) -> CustomTemperature:
    """Unpack a schedule value; the 0x10 flag decides, never a size threshold.

    Without the flag the value is a plain temperature-mode id and carries no
    target (`ctl-cl-007`), and the smallest packed value, 16, is 0 °C with no
    permission (`ctl-cl-029`) [D §IRC Daytimer v2 2393-2415].
    """
    raw_value = as_number(mode_id)
    if raw_value is None:
        _refuse("mode_id", mode_id)
    raw = int(raw_value)
    mode = raw & _UINT8_MASK
    is_custom = bool(mode & CUSTOM_TEMPERATURE_FLAG)
    temperature: float | None = None
    if is_custom:
        tenths = (raw >> 8) & _UINT16_MASK
        if tenths >= _INT16_BIAS:
            tenths -= _INT16_SPAN
        temperature = round(tenths / TEMPERATURE_SCALE, _NUMBER_PRECISION)
    return CustomTemperature(
        raw=raw,
        mode=mode,
        is_custom=is_custom,
        temperature=temperature,
        heating_allowed=bool(mode & HEATING_ALLOWED_FLAG),
        cooling_allowed=bool(mode & COOLING_ALLOWED_FLAG),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ActiveState:
    """What an IRCv2 reports as its active value: a timer mode *or* a custom temperature."""

    mode: ActiveMode | None
    custom: CustomTemperature | None

    @property
    def is_known(self) -> bool:
        """Whether the value decoded into something the document describes."""
        return self.mode is not None or self.custom is not None


def active_state_from_raw(raw: float) -> ActiveState:
    """Decode IRCv2 `activeMode` from its flag bits, not from a size threshold.

    In order: the ``0x10`` flag means a packed custom temperature — the
    document's own test — otherwise the whole value is a timer-mode id, and
    anything else is *unknown* rather than a guessed label [D §IRC Daytimer v2
    2398 + S; `ctl-cl-008…010`, `ctl-cl-029…031`]. The older "at or above 112"
    split is deleted: 16, 48 and 80 are 0 °C custom temperatures. Whether
    firmware 17 packs `activeMode` at all stays open (**LC-A.11-1**).
    """
    value = as_number(raw)
    if value is None or value < 0:
        return ActiveState(mode=None, custom=None)
    if int(value) & CUSTOM_TEMPERATURE_FLAG:
        return ActiveState(mode=None, custom=unpack_custom_temperature(value))
    return ActiveState(mode=ActiveMode.from_code(value), custom=None)


def override_reason(code: object) -> str:
    """Return the slug of an override-reason code, ``"unknown"`` for any other.

    The code table is [D §IRCv2 3086-3106] and the slugs are ours
    [I — **LC-A.11-3**]. A newer firmware never fabricates a key, so an unlisted
    code stays ``"unknown"`` instead of borrowing a neighbour's label.
    """
    value = as_whole_number(code)
    if value is None or value < 0 or value > _MAX_REASON:
        return "unknown"
    return _OVERRIDE_REASONS[value]


@dataclass(frozen=True, slots=True, kw_only=True)
class OverrideEntry:
    """One entry of the IRCv2 `overrideEntries` state.

    `start` and `end` are seconds since the 2009 epoch and an `end` of 0 means
    the entry is still active — a fact, not absence [D §IRCv2 3079-3126 + O
    shape]. `source` is a display name, so personal text: redaction material
    [S README §Credential-bearing fields].
    """

    start: int
    end: int
    reason: str
    reason_code: int | None
    level: int | None
    severity: int | None
    source: str | None
    is_timer: bool | None


def parse_override_entries(raw: object) -> tuple[OverrideEntry, ...]:
    """Decode the `overrideEntries` state tolerantly: no entry, never a crash.

    The payload is a JSON list, delivered either as text or already parsed
    [D §IRCv2 3079-3126 + O shape]. A record that is not an object, or that names
    no window, is skipped: a consumer must never crash on a state payload [S].
    An empty list means "no override"; a missing state means unknown
    [D §IRCv2 3079-3126 + S climate.md §Improvements].
    """
    entries: list[OverrideEntry] = []
    for record in _as_list(raw):
        data = _as_mapping(record)
        if not data:
            continue
        start = as_whole_number(data.get("start"))
        end = as_whole_number(data.get("end"))
        if start is None or end is None:
            continue
        reason_code = as_whole_number(data.get("reason"))
        entries.append(
            OverrideEntry(
                start=start,
                end=end,
                reason=override_reason(data.get("reason")),
                reason_code=reason_code,
                level=as_whole_number(data.get("level")),
                severity=as_whole_number(data.get("severity")),
                source=text_or_none(data.get("source")),
                is_timer=raw_bool(data.get("isTimer")),
            )
        )
    return tuple(entries)


def override_command(mode_id: int | str, until: int | None = None, temp: float | None = None) -> str:
    """Build `override/{modeId}/[{until}]/[{temp}]`.

    `{modeId}` is a timer-mode id or a packed custom temperature, `{until}` is
    seconds since the 2009 epoch, and `{temp}` carries only a manual target
    [D §IRCv2 3226-3234]. A temperature with no end time fills `{until}` with
    :data:`OVERRIDE_UNTIL_OPEN` so the target cannot slide into the time slot
    [I — **LC-A.11-1**; `ctl-cl-011`, `ctl-cl-012`]. A supplied `{until}` is an
    absolute-time slot: a whole epoch second, or the documented `0` stop and
    `-1` open sentinels, kept exactly and refused otherwise (findings L-M13 and
    P.11b-5; :func:`_absolute_time`).
    """
    parts = ["override", _id_segment(mode_id, argument="mode_id")]
    if until is not None:
        parts.append(str(_absolute_time(until)))
    elif temp is not None:
        parts.append(OVERRIDE_UNTIL_OPEN)
    if temp is not None:
        parts.append(format_temperature(temp))
    return "/".join(parts)


def schedule_preset_commands(
    *,
    is_overridden: bool,
    operating_mode: OperatingMode | None,  # noqa: ARG001 - the frozen interface pins this keyword
) -> tuple[str, ...]:
    """Build "back to the schedule".

    While an override runs: `stopOverride`; otherwise `setOperatingMode/0`
    [climate.md §The set-temperature plan]. Both halves carry a known unknown —
    what `stopOverride` does for the non-timer reasons 1, 2 and 17 is
    undocumented, and `setOperatingMode/0` also lifts a heat-only or cool-only
    restriction — a deliberate trade-off until hardware answers
    [I — **LC-A.11-5**]. The operating mode is part of the signature so a caller
    can see and log which restriction it is clearing; the documented form itself
    does not branch on it.
    """
    if is_overridden:
        return ("stopOverride",)
    return ("setOperatingMode/0",)


def _capability_bits(bits: object) -> CapabilityBits | None:
    """Read a capability mask as :class:`CapabilityBits`, or ``None``.

    This is the single decode site of the README §Bit bases reading for this
    family, so the 0-based alternative is one line here [I — **LC-A.12-2**].
    """
    value = as_whole_number(bits)
    if value is None or value < 0:
        return None
    return CapabilityBits(value)


def _range_capable(bits: object) -> bool:
    """Whether a capability mask carries both the heat and the cooling bit."""
    flags = _capability_bits(bits)
    if flags is None:
        return False
    return CapabilityBits.ACTIVE_HEAT in flags and CapabilityBits.ACTIVE_COOL in flags


def capability_modes(bits: object, *, range_allowed: bool = True) -> tuple[ClimateMode, ...]:
    """List the modes a capability mask admits.

    "Range capable" is the heat *and* cooling bits; `range_allowed` is the
    caller's hardware restriction, because a single-comfort-temperature block
    cannot hold a heat/cool range even with both bits set
    [D §IRCv2 3029-3036, 3040-3043]. An unreadable mask yields no modes at all
    rather than a plausible default [S README §Value reading 3].
    """
    flags = _capability_bits(bits)
    if flags is None:
        return ()
    heating = CapabilityBits.ACTIVE_HEAT in flags
    cooling = CapabilityBits.ACTIVE_COOL in flags
    modes = [ClimateMode.OFF]
    if heating or cooling:
        modes.append(ClimateMode.AUTO)
    if heating:
        modes.append(ClimateMode.HEAT)
    if cooling:
        modes.append(ClimateMode.COOL)
    if heating and cooling and range_allowed:
        modes.append(ClimateMode.HEAT_COOL)
    return tuple(modes)


# --- the set-temperature plan ---------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ClimateTargetState:
    """The reported state a target request is planned against."""

    operating_mode: OperatingMode | None = None
    active_state: ActiveState = field(default_factory=lambda: ActiveState(mode=None, custom=None))
    range_possible: bool = False
    comfort_temperature: float | None = None
    comfort_temperature_cool: float | None = None
    frost_protect_temperature: float | None = None
    heat_protect_temperature: float | None = None
    absent_min_offset: float | None = None
    absent_max_offset: float | None = None


def _command_for(prefix: str, value: float | None, current: float | None) -> str | None:
    """Build `prefix/{value}`, or nothing when the reported state already carries it.

    A `Code 200` reply proves nothing, so a redundant write adds noise without
    adding evidence [O, `docs/contract.md`; climate.md §The set-temperature plan].
    """
    if value is None:
        return None
    text = format_temperature(value)
    if current is not None and format_temperature(current) == text:
        return None
    return f"{prefix}/{text}"


def _is_manual(state: ClimateTargetState) -> bool:
    """Whether a target request has to go to `setManualTemperature`.

    True for a Manual active mode, for a manual operating mode, and for hardware
    with no heat/cool range — a single-comfort block has no window to write
    [climate.md §The set-temperature plan, D §IRCv2 3040-3043].
    """
    if state.active_state.mode is ActiveMode.MANUAL:
        return True
    if state.operating_mode in _MANUAL_OPERATING_MODES:
        return True
    return not state.range_possible


def _window_plan(
    state: ClimateTargetState, window: ActiveMode, low: float | None, high: float | None
) -> tuple[str, ...] | None:
    """Build the range-capable commands of one active window.

    Comfort writes the two absolute comfort temperatures; Economy writes
    **offsets** from comfort, floored onto the 0.5 step; Building protection
    writes the absolute Eco+ limits [D §IRCv2 3237-3271, 3278-3295 + R Eco+ row,
    **LC-A.11-7**]. ``None`` means this window has no plan of its own, so the
    caller falls through to the single-number row; an empty tuple means the
    window's plan is already in force and nothing has to be written [O + S].
    """
    candidates: tuple[str | None, ...]
    if window is ActiveMode.COMFORT:
        candidates = (
            _command_for("setComfortTemperature", low, state.comfort_temperature),
            _command_for("setComfortTemperatureCool", high, state.comfort_temperature_cool),
        )
    elif window is ActiveMode.ECONOMY:
        cool_reference = (
            state.comfort_temperature_cool if state.comfort_temperature_cool is not None else state.comfort_temperature
        )
        if state.comfort_temperature is None and cool_reference is None:
            return None
        low_offset = (
            None
            if low is None or state.comfort_temperature is None
            else _floor_to_step(state.comfort_temperature - low)
        )
        high_offset = None if high is None or cool_reference is None else _floor_to_step(high - cool_reference)
        candidates = (
            _command_for("setAbsentMinTemperature", low_offset, state.absent_min_offset),
            _command_for("setAbsentMaxTemperature", high_offset, state.absent_max_offset),
        )
    elif window is ActiveMode.BUILDING_PROTECT:
        # No reported Eco+ state exists to compare against, so nothing can be
        # dropped as redundant here [R Config command table; LC-A.11-7].
        candidates = (
            _command_for("setecoplusmintemperature", low, None),
            _command_for("setecoplusmaxtemperature", high, None),
        )
    else:
        return None
    return tuple(command for command in candidates if command is not None)


def _custom_override_plan(
    active: ActiveState, target_low: float | None, target: float | None
) -> tuple[str, ...] | None:
    """Build the override for a packed custom active value, or ``None`` with no target.

    The new target keeps the permission bits the active value carries, so an
    override written from a custom schedule entry does not silently widen or
    narrow what heating or cooling is allowed [D §IRC Daytimer v2 2383-2421].
    """
    value = target_low if target_low is not None else target
    custom = active.custom
    if value is None or custom is None:
        return None
    packed = packed_custom_temperature(value, heating=custom.heating_allowed, cooling=custom.cooling_allowed)
    return (override_command(packed, None, value),)


def set_temperature_plan(
    state: ClimateTargetState,
    target_low: float | None = None,
    target_high: float | None = None,
    target: float | None = None,
) -> tuple[str, ...]:
    """Turn one target request into the minimal command list.

    The rules run in the order `climate.md` §The set-temperature plan states
    them: a packed custom active value keeps its own permission bits and goes out
    as an override; a Manual active mode, a manual operating mode or hardware
    without a heat/cool range writes `setManualTemperature`; a range-capable
    automatic mode writes its window's pair — comfort values for Comfort, floored
    offsets for Economy, the Eco+ limits for Building protection; anything else
    with one number writes the absolute `setComfortModeTemp` [D §IRCv2
    3237-3295, 3258-3287 + R]. A command whose value the state already reports is
    dropped [O + S], and an empty tuple is the honest "nothing to send".

    A lone `target` is "one number": the temporary absolute comfort command, not
    a comfort pair, because the window rows describe a window request
    (`target_low`/`target_high`) [D §IRCv2 3278-3287 + S].

    Every supplied target is validated **before** plan selection and before any
    offset arithmetic (finding P.11b-6): a boolean, ``nan``, an infinity or a
    value that is not a number refuses with ``argument_out_of_range`` here,
    instead of surfacing later as a bare ``ValueError`` out of ``math.floor``,
    an ``OverflowError`` out of the difference, or — for a boolean — a
    plausible-looking offset computed from 1 °C.
    """
    low = None if target_low is None else number_argument(target_low)
    high = None if target_high is None else number_argument(target_high)
    target = None if target is None else number_argument(target)
    active = state.active_state
    if active.custom is not None:
        custom_plan = _custom_override_plan(active, low, target)
        return () if custom_plan is None else custom_plan
    single = target if target is not None else low
    if _is_manual(state):
        return () if single is None else (f"setManualTemperature/{format_temperature(single)}",)
    window_request = low is not None or high is not None
    window = active.mode
    if (
        window_request
        and window is not None
        and state.range_possible
        and state.operating_mode in _AUTOMATIC_OPERATING_MODES
    ):
        # `active.mode` 0 is Economy — a falsy mode, so the window is chosen by
        # identity and never by truthiness [S climate.md §Improvements]. An active
        # mode the table does not name (an unknown `activeMode`, for instance 99)
        # is no window at all, so `window is None`: the plan falls through to the
        # "anything else with one number" row instead of guessing Comfort
        # [S climate.md §The set-temperature plan row order].
        planned = _window_plan(state, window, low, high)
        if planned is not None:
            return planned
    if single is None:
        return ()
    return (f"setComfortModeTemp/{format_temperature(single)}",)


def step_temperature_command(delta: float) -> str:
    """Build the step word with the amount spelled out.

    The document defaults `{amt}` to 0.5; this builder always passes it
    explicitly [D §IRCv2 3304-3310; `ctl-cl-014`, `ctl-cl-015`]. A zero delta
    is **refused** with :class:`LoxoneArgumentError`: `ctl-cl-016` expects *no
    command* for it, an empty action became a sendable segment with finding
    L-M12, and the frozen ``-> str`` signature carries no "no command" value —
    so the typed refusal is the only spelling left for "nothing to send", and
    a caller can never put the empty segment on the wire through this builder.
    An argument that is not a number is refused for the same reason: the
    amount is a quantity, and `"warm"` names none [S README §Arguments out of
    range].
    """
    amount = as_number(delta)
    if amount is None or amount == 0:
        _refuse("delta", delta)
    magnitude = format_temperature(abs(amount))
    if amount > 0:
        return f"increasetemperature/{magnitude}"
    return f"decreasetemperature/{magnitude}"


def temperature_unit(lox_format: str | None, ms_info: MsInfo | None) -> TemperatureUnit:
    """Decide the unit of a temperature value: a whole unit token, else the project.

    A control's own `format` wins; without a unit token the project unit from
    `msInfo` decides [D §msInfo tempUnit + D Structure File v17 p. 9].  The
    rule itself belongs to `aioloxone.structure.units.temperature_unit`
    (§5.3) and this is that function under the argument order a *block's*
    caller expects — one implementation, so the two entry points can never
    disagree again (review m16: a second reading here mis-read the label
    word in `%.1f° Fußboden` as Fahrenheit).
    """
    return structure_units.temperature_unit(ms_info, lox_format)


# --- AcControl mode vocabularies ------------------------------------------


class AcControlMode(IntEnum):
    """The AC `mode` numbers 1 … 5.

    The document states the range and never names the five members
    [D §ACControl 6608-6609]; the reading 1 auto, 2 heat, 3 cool, 4 dry, 5 fan is
    another client's [X] and is the only mapping available, so it lives in
    exactly the two tables below and nowhere else [I — **LC-A.11-2**; the
    integration must not present these names as Loxone's].
    """

    AUTO = 1
    HEAT = 2
    COOL = 3
    DRY = 4
    FAN = 5


_AC_TO_ACTION: Final[Mapping[int, ClimateAction]] = {
    AcControlMode.AUTO: ClimateAction.IDLE,
    AcControlMode.HEAT: ClimateAction.HEATING,
    AcControlMode.COOL: ClimateAction.COOLING,
    AcControlMode.DRY: ClimateAction.DRYING,
    AcControlMode.FAN: ClimateAction.FAN,
}

_AC_TO_MODE: Final[Mapping[int, ClimateMode]] = {
    AcControlMode.AUTO: ClimateMode.AUTO,
    AcControlMode.HEAT: ClimateMode.HEAT,
    AcControlMode.COOL: ClimateMode.COOL,
    AcControlMode.DRY: ClimateMode.DRY,
    AcControlMode.FAN: ClimateMode.FAN_ONLY,
}


def _ac_is_on(status: object) -> bool:
    """Whether an AC power state says *on*; an unreadable reading is not on."""
    return raw_bool(status) is True


def ac_action(status: object, mode: object) -> ClimateAction:
    """Map an AC `status` plus `mode` onto what the device is doing.

    Off wins over any mode number — "Off is idle/off whatever the mode number
    says" [S]. An unknown mode on an on unit reads as idle rather than as an
    invented action [S README §Value reading 3].
    """
    if not _ac_is_on(status):
        return ClimateAction.OFF
    value = as_whole_number(mode)
    if value is None:
        return ClimateAction.IDLE
    return _AC_TO_ACTION.get(value, ClimateAction.IDLE)


def ac_climate_mode(status: object, mode: object) -> ClimateMode:
    """Map an AC `status` plus `mode` onto the neutral mode vocabulary.

    The same two-table reading as :func:`ac_action`; off and unknown readings are
    presented as :attr:`ClimateMode.OFF` [S].
    """
    if not _ac_is_on(status):
        return ClimateMode.OFF
    value = as_whole_number(mode)
    if value is None:
        return ClimateMode.OFF
    return _AC_TO_MODE.get(value, ClimateMode.OFF)


# --- project-defined named lists ------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class NamedMode:
    """One `{name, id}` entry of a block's own configured list [D §IRCv2 2999-3005]."""

    id: int | str
    name: str

    def __repr__(self) -> str:
        """Print the id; the mode name is project text (never shown)."""
        return hidden_repr(self, ("id",))


def _named_modes(records: object) -> tuple[NamedMode, ...]:
    """Decode a `[{name, id}]` list, skipping records that carry no name."""
    modes: list[NamedMode] = []
    for record in _as_list(records):
        data = _as_mapping(record)
        name = text_or_none(data.get("name"))
        if name is None:
            continue
        numeric = as_whole_number(data.get("id"))
        identifier = numeric if numeric is not None else text_or_none(data.get("id"))
        if identifier is None:
            continue
        modes.append(NamedMode(id=identifier, name=name))
    return tuple(modes)


def parse_named_modes(raw: object) -> tuple[NamedMode, ...]:
    """Decode a configured-name list that is either a list or inline JSON text.

    The AC `operatingmodes`, `fanspeeds` and `airflows` states arrive as uuids or
    as inline JSON text, so both shapes are accepted [O shape, D §ACControl
    6604-6687]; an unparsable list is empty and never a crash [S]. Names are
    project text — redaction material [S README §Credential-bearing fields].
    """
    return _named_modes(raw)


def _id_equal(left: object, right: object) -> bool:
    """Compare two ids: numerically when both are numbers, else exactly."""
    left_number, right_number = as_whole_number(left), as_whole_number(right)
    if left_number is not None and right_number is not None:
        return left_number == right_number
    left_text, right_text = text_or_none(left), text_or_none(right)
    return left_text is not None and left_text == right_text


def named_mode_name(modes: Iterable[NamedMode], identifier: object) -> str | None:
    """Return the project name of an id, or ``None`` when no entry carries it."""
    for mode in modes:
        if _id_equal(mode.id, identifier):
            return mode.name
    return None


def named_mode_id(modes: Iterable[NamedMode], name: str) -> int | str | None:
    """Return the id of a configured name, or ``None``.

    Project names match exactly: they are user text, and case-folding one would
    pick the wrong member of two profiles that differ only in case
    [S, `docs/spec/structure.md` SR-4.3].
    """
    for mode in modes:
        if mode.name == name:
            return mode.id
    return None


# --- ventilation detail tables --------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class VentilationPreset:
    """One profile of `details.timerProfiles` — the block's own presets.

    There is no fixed Low/Medium/High/Auto table: those names appear in no
    structure file [D §Ventilation 5906-5990 + O **LC-F.10-2**].
    """

    index: int
    name: str
    interval_seconds: int | None
    speed_percent: int | None
    speed_changeable: bool
    mode_ids: tuple[int, ...]
    default_mode: int | None
    use_case: str

    def __repr__(self) -> str:
        """Print the preset's numbers; the name is project text (never shown)."""
        return hidden_repr(
            self,
            ("index", "interval_seconds", "speed_percent", "speed_changeable", "mode_ids", "default_mode"),
        )


def ventilation_presets(details: Mapping[str, Any]) -> tuple[VentilationPreset, ...]:
    """Decode `details.timerProfiles`, keeping list order as the profile index.

    A profile with no recorded speed value reports ``None`` for it while
    `speed_changeable` stays false — data the UI must respect, not an error
    [S ventilation.md §Improvements]. The interval is read the same way: one
    the file does not state as whole seconds — a fraction, an infinity, NaN, a
    boolean, non-integral text or nothing — is ``None``, *unreadable*, and
    never ``0``: the library would build a zero-duration ``setTimer/0/…``
    action from it, and the documented stop action is the short
    ``setTimer/0`` [D §Ventilation 6106-6107; README §Value reading rule 3;
    review P.11b item 3]. Whole numeric text (``"90"``, ``"90.0"``) is read
    exactly, never through a float, so ``"1e-400"`` and
    ``"90.000000000000001"`` are unreadable rather than ``0`` and ``90``
    (review P.11e item 1). A whole interval keeps every digit, past ``2**53``
    too.
    """
    profiles: list[VentilationPreset] = []
    for index, record in enumerate(_as_list(details.get("timerProfiles"))):
        data = _as_mapping(record)
        speed = _as_mapping(data.get("speed"))
        profiles.append(
            VentilationPreset(
                index=index,
                name=text_or_none(data.get("name")) or "",
                interval_seconds=_preset_interval(data.get("interval")),
                speed_percent=as_whole_number(speed.get("value")),
                speed_changeable=_flag_or_false(speed.get("enabled")),
                mode_ids=tuple(
                    value
                    for value in (as_whole_number(item) for item in _as_list(data.get("modes")))
                    if value is not None
                ),
                default_mode=as_whole_number(data.get("defaultMode")),
                use_case=text_or_none(data.get("useCase")) or "",
            )
        )
    return tuple(profiles)


def ventilation_modes(details: Mapping[str, Any]) -> tuple[NamedMode, ...]:
    """Return the block's own airflow modes: `details.modes`, `[{name, id}]`."""
    return _named_modes(details.get("modes"))


def ventilation_mode_name(details: Mapping[str, Any], identifier: object) -> str | None:
    """Return the project name of a ventilation mode id, or ``None``."""
    return named_mode_name(ventilation_modes(details), identifier)


def ventilation_timer_command(interval_seconds: int, speed_percent: int, mode_id: int | str, profile_index: int) -> str:
    """Build `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}`.

    The interval is a duration in **whole seconds** floored at 0 — a fraction
    refuses rather than rounding into a duration nobody asked for — and the
    speed is a continuous scale that clamps into 0 … 100 before formatting;
    `{modeId}` and the profile index are enumerations, so this builder at least
    refuses anything that is not an id and the control validates the id and the
    index against the block's own tables [D §Ventilation 6098-6105 + S README
    §Arguments out of range; `ctl-cl-025`, `ctl-cl-027`; finding P.11b-2]. The
    index :data:`VENTILATION_MANUAL_PROFILE` (-1) is the manual timer the app
    owns and stays accepted [D §Ventilation 6024-6031].
    """
    interval = whole_number_argument(interval_seconds, minimum=_MIN_DURATION, clamp=True)
    speed_value = as_number(speed_percent)
    if speed_value is None:
        _refuse("speed_percent", speed_percent)
    speed = round(_clamp(speed_value, _SPEED_MIN, VENTILATION_SPEED_MAX))
    identifier = _id_segment(mode_id, argument="mode_id")
    index = as_whole_number(profile_index)
    if index is None or index < VENTILATION_MANUAL_PROFILE:
        _refuse("profile_index", profile_index)
    return f"setTimer/{interval}/{speed}/{identifier}/{index}"


def ventilation_auto_command() -> str:
    """Build `setTimer/0`: stop the timer and return to automatic [D §Ventilation 6106-6107]."""
    return "setTimer/0"


def ventilation_speed(raw: object) -> int | None:
    """Read `speed` as a percentage, or ``None`` when the reading is not a number.

    An unknown speed must never display as off, so it is ``None`` and not 0,
    while a real 0 stays 0 [D §Ventilation 6069-6070 + S].
    """
    value = as_number(raw)
    if value is None:
        return None
    return round(_clamp(value, _SPEED_MIN, VENTILATION_SPEED_MAX))


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceRef:
    """One `details.sources` entry: a display name (personal text) and a uuid."""

    name: str
    uuid: str

    def __repr__(self) -> str:
        """Print the uuid; the source name is project text (never shown)."""
        return hidden_repr(self, ("uuid",))


def _sources(details: Mapping[str, object]) -> tuple[SourceRef, ...]:
    """Decode `details.sources`, skipping records without a uuid."""
    sources: list[SourceRef] = []
    for record in _as_list(details.get("sources")):
        data = _as_mapping(record)
        uuid = text_or_none(data.get("uuid"))
        if uuid is None:
            continue
        sources.append(SourceRef(name=text_or_none(data.get("name")) or "", uuid=uuid))
    return tuple(sources)


def _string_tuple(value: object) -> tuple[str, ...]:
    """Read a list of uuid strings that may also arrive as a single string."""
    if isinstance(value, str):
        return (value,)
    return tuple(text for text in (text_or_none(item) for item in _as_list(value)) if text)


def _int_tuple(value: object) -> tuple[int, ...]:
    """Read a list of ids, skipping the entries that are not ids."""
    return tuple(number for number in (as_whole_number(item) for item in _as_list(value)) if number is not None)


# --- typed state and detail views -----------------------------------------
#
# `Control.states` is the structure file's *role map*: each documented state name
# carries the uuid of that state output, or inline text for the few states the
# Miniserver delivers inline. The views below name those roles; the live value of
# a role is decoded by the `decode` methods further down [D §Controls mandatory
# fields]. The views never invent a value: a role the file does not carry stays
# ``None`` [S README §Value reading 1].


@dataclass(frozen=True, slots=True, kw_only=True)
class IRoomControllerV2States:
    """IRCv2 state roles [D §IRCv2 3044-3224]."""

    active_mode: str | None = None
    operating_mode: str | None = None
    current_mode: str | None = None
    override_reason: str | None = None
    prepare_state: str | None = None
    temp_actual: str | None = None
    temp_target: str | None = None
    comfort_temperature: str | None = None
    comfort_temperature_cool: str | None = None
    comfort_tolerance: str | None = None
    absent_min_offset: str | None = None
    absent_max_offset: str | None = None
    frost_protect_temperature: str | None = None
    heat_protect_temperature: str | None = None
    comfort_temperature_offset: str | None = None
    excess_energy_temp_offset: str | None = None
    open_window: str | None = None
    temperature_boundary_info: str | None = None
    actual_outdoor_temp: str | None = None
    average_outdoor_temp: str | None = None
    capabilities: str | None = None
    shading_cool_temp: str | None = None
    shading_heat_temp: str | None = None
    shading_out: str | None = None
    co2: str | None = None
    humidity_actual: str | None = None
    fan: str | None = None
    vent_mode: str | None = None
    co2_target: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class IRoomControllerV2Details:
    """IRCv2 `details` decoded [D §IRCv2 2996-3043]."""

    format: str | None = None
    timer_modes: tuple[NamedMode, ...] = ()
    connected_inputs: int | None = None
    possible_capabilities: CapabilityBits | None = None
    single_comfort_temperature: bool = False
    linked_ac_controls: tuple[str, ...] = ()
    linked_fancoils: tuple[Mapping[str, Any], ...] = ()
    sources: tuple[SourceRef, ...] = ()

    def __repr__(self) -> str:
        """Print the wiring and limits; timer modes, sources and fancoils carry names.

        A source name is project text (never shown).
        """
        return hidden_repr(
            self, ("formatconnected_inputspossible_capabilitiessingle_comfort_temperaturelinked_ac_controls",)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class IRoomControllerStates:
    """IRC v1 state roles [D §IRC v1 3360-3420]."""

    temp_target: str | None = None
    temp_actual: str | None = None
    error: str | None = None
    mode: str | None = None
    service_mode: str | None = None
    curr_heat_temp_ix: str | None = None
    curr_cool_temp_ix: str | None = None
    override: str | None = None
    override_total: str | None = None
    open_window: str | None = None
    manual_mode: str | None = None
    stop: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class IRoomControllerDetails:
    """IRC v1 `details` decoded [D §IRC v1 3340-3359]."""

    restricted_to_mode: int | None = None
    heat_period_start: int | None = None
    heat_period_end: int | None = None
    cool_period_start: int | None = None
    cool_period_end: int | None = None
    temperature_ids: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class ClimateControllerStates:
    """ClimateController state roles [D §ClimateController 1848-1950]."""

    current_mode: str | None = None
    auto_mode: str | None = None
    current_automatic: str | None = None
    temperature_boundary_info: str | None = None
    heating_temp_boundary: str | None = None
    cooling_temp_boundary: str | None = None
    actual_outdoor_temp: str | None = None
    average_outdoor_temp: str | None = None
    overwrite_reason: str | None = None
    info_text: str | None = None
    service_mode: str | None = None
    next_maintenance: str | None = None
    ventilation: str | None = None
    excess_energy: str | None = None
    standby_reason: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ClimateControllerDetails:
    """ClimateController `details` decoded [D §ClimateController 1799-1827]."""

    capabilities: int | None = None
    connected_parameters: int | None = None
    connected_inputs: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ClimateControllerUSStates:
    """ClimateControllerUS state roles [D §ClimateControllerUS 2008-2180]."""

    mode: str | None = None
    current_status: str | None = None
    stage: str | None = None
    fan: str | None = None
    fan_timer_until: str | None = None
    mode_timer_until: str | None = None
    emergency_timer_until: str | None = None
    emergency_override: str | None = None
    humidity: str | None = None
    actual_outdoor_temp: str | None = None
    minimum_temp_cooling: str | None = None
    maximum_temp_heating: str | None = None
    protection_temp: str | None = None
    threshold: str | None = None
    demand_cool: str | None = None
    demand_heat: str | None = None
    service_mode: str | None = None
    outdoor_temp_info: str | None = None
    outdoor_temp_mode: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ClimateControllerUSDetails:
    """ClimateControllerUS `details` decoded [D §ClimateControllerUS 1956-2007]."""

    capabilities: int | None = None
    type: int | None = None
    ctype: int | None = None
    connected_outputs: int | None = None
    connected_inputs: int | None = None
    connected_parameters: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AcControlStates:
    """AcControl state roles, including the configured-name arrays [D §ACControl 6604-6687]."""

    status: str | None = None
    mode: str | None = None
    fan: str | None = None
    default_fan: str | None = None
    vent_mode: str | None = None
    operatingmodes: str | None = None
    fanspeeds: str | None = None
    airflows: str | None = None
    pause_until: str | None = None
    pause_reason: str | None = None
    pause_time: str | None = None
    temperature: str | None = None
    target_temperature: str | None = None
    silent_mode: str | None = None
    override: str | None = None
    settings: str | None = None
    min_temp: str | None = None
    max_temp: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AcControlDetails:
    """AcControl `details` decoded [D §ACControl 6563-6602]."""

    type: str | None = None
    modes: tuple[NamedMode, ...] = ()
    """The details' ``modes``: selectable operating modes in list order [D §ACControl 6563-6602]."""
    airflow: tuple[NamedMode, ...] = ()
    """The details' ``airflow``: named airflow settings in list order [D §ACControl 6563-6602]."""
    fanspeed: tuple[NamedMode, ...] = ()
    """The details' ``fanspeed``: named fan stages in list order [D §ACControl 6563-6602]."""
    connected_inputs: int | None = None
    connected_parameters: int | None = None
    external_controlled: bool = False
    uuid_external: str | None = None
    uuid_climate: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class VentilationStates:
    """Ventilation state roles [D §Ventilation 5992-6097]."""

    vent_reason: str | None = None
    temperature_support: str | None = None
    active_timer_profile: str | None = None
    stopped_by: str | None = None
    overwrite_until: str | None = None
    control_info: str | None = None
    speed: str | None = None
    mode: str | None = None
    presence_min: str | None = None
    presence_max: str | None = None
    absence_min: str | None = None
    absence_max: str | None = None
    humidity_indoor: str | None = None
    presence: str | None = None
    frost_temp: str | None = None
    humidity_max: str | None = None
    air_quality_max: str | None = None
    air_quality_indoor: str | None = None
    temperature_indoor: str | None = None
    temperature_outdoor: str | None = None
    temperature_target: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class VentilationDetails:
    """Ventilation `details` decoded [D §Ventilation 5906-5990].

    ``has_air_quality`` and ``has_heat_exchanger`` are undocumented but
    delivered [O owner's Gen 1, fw 17.3, 2026-11-26]; like the documented
    flags, only a key the block *names* with value `false` refuses the
    matching reading — a consumer tells *absent* from *explicit false* by
    testing the raw key in the block's `details` mapping
    [ventilation.md §States].
    """

    has_presence: bool = False
    has_absence_min: bool = False
    has_absence_max: bool = False
    has_presence_min: bool = False
    has_presence_max: bool = False
    has_humidity_max: bool = False
    has_indoor_humidity: bool = False
    has_air_quality: bool = False
    has_heat_exchanger: bool = False
    type: int | None = None
    modes: tuple[NamedMode, ...] = ()
    timer_profiles: tuple[VentilationPreset, ...] = ()

    def __repr__(self) -> str:
        """Print capability flags and the type; modes and timer profiles are left out.

        The nested mode and preset records carry project-chosen names.
        """
        return hidden_repr(
            self,
            (
                "has_presence",
                "has_absence_min",
                "has_absence_max",
                "has_presence_min",
                "has_presence_max",
                "has_humidity_max",
                "has_indoor_humidity",
                "has_air_quality",
                "has_heat_exchanger",
                "type",
            ),
        )


def _state_role(states: Mapping[str, str], name: str) -> str | None:
    """Read one state role out of the structure file's role map."""
    value = states.get(name)
    return value if isinstance(value, str) and value else None


def _details_flag(details: Mapping[str, object], *names: str) -> bool:
    """Read a details flag under each spelling seen in real files [O spelling]."""
    return any(_flag_or_false(details.get(name)) for name in names if name in details)


def _decode_temperature(raw: object) -> float | None:
    """Decode a temperature reading on the project unit.

    `0` is a reading, not absence [S README §5.4], and a bool is noise rather
    than a temperature.
    """
    return as_number(raw)


def _decode_int(raw: object) -> int | None:
    """Decode a code, count or id value."""
    return as_whole_number(raw)


def _decode_text(raw: object) -> str | None:
    """Pass a text value through unchanged (project text is redaction material)."""
    return text_or_none(raw)


def _decode_digital(raw: object) -> bool | None:
    """Decode a digital value [D digital value tables]."""
    return raw_bool(raw)


def _decode_operating_mode(raw: object) -> OperatingMode | None:
    """Decode `operatingMode` or `currentMode`."""
    return OperatingMode.from_code(raw)


def _decode_override_reason(raw: object) -> str:
    """Decode `overrideReason` into its slug."""
    return override_reason(raw)


def _decode_entries(raw: object) -> tuple[OverrideEntry, ...]:
    """Decode an `overrideEntries` payload."""
    return parse_override_entries(raw)


def _decode_capabilities(raw: object) -> CapabilityBits | None:
    """Decode a capability mask."""
    return _capability_bits(raw)


def _decode_active_state(raw: object) -> ActiveState:
    """Decode `activeMode` (§`activeMode` decoding)."""
    value = as_number(raw)
    return ActiveState(mode=None, custom=None) if value is None else active_state_from_raw(value)


def _decode_speed(raw: object) -> int | None:
    """Decode a ventilation speed percentage."""
    return ventilation_speed(raw)


def _decode_pause_until(raw: object) -> int | None:
    """Decode `pauseUntil`: 0 (none) and -1 (constant) are both facts [D §ACControl 6675-6677]."""
    return as_whole_number(raw)


def _decode_vent_reason(raw: object) -> object:
    """Decode `ventReason`: the documented name, or the raw code when unknown.

    Code 0 (basic ventilation) is a fact and decodes as `BASIC`; a code the table
    has no row for keeps its raw value instead of borrowing a name
    [D §Ventilation 5992-6016 + S; `ctl-cl-028`].
    """
    value = as_whole_number(raw)
    if value is None:
        return None
    try:
        return VentilationReason(value).name
    except ValueError:
        return value


def _decode_prepare_state(raw: object) -> int | None:
    """Decode `prepareState` as one of its three documented codes.

    -1 cooling down, 0 no action, 1 heating up [D §IRCv2 States 3127-3131]: the
    value is reported, not mapped onto a label the document never names, and any
    other code carries no information [S README §Value reading 3].
    """
    value = as_whole_number(raw)
    return value if value is not None and -1 <= value <= 1 else None


def _decode_timer_profile(raw: object) -> object:
    """Decode `activeTimerProfile`: the negatives are meaningful, and 0 is a profile.

    `NO_TIMER` is read by testing -2, never by falsiness, so a legitimate profile
    index 0 stays a profile index [D §Ventilation 6024-6031 + S].
    """
    value = as_whole_number(raw)
    if value is None:
        return None
    try:
        return VentilationTimerState(value).name
    except ValueError:
        return value


def _decode_info(raw: object) -> object:
    """Decode a JSON info object (`controlInfo`, `Override`, `settings`)."""
    return _as_mapping(raw) or None


def _decode_comfort_tolerance(raw: object) -> float | None:
    """Validate a reported comfort tolerance instead of coercing it.

    Outside the document's 0.5 … 3.0 the reading carries no information, while
    the *command* path clamps — the two directions are deliberate
    [D §IRCv2 3252-3258 + S; `ctl-cl-033`].
    """
    value = as_number(raw)
    if value is None or not _TOLERANCE_MIN <= value <= _TOLERANCE_MAX:
        return None
    return value


# --- decoders per family, as tables so an unmapped name means "no decode" --

_IRC_V2_DECODERS: Final[Mapping[str, Callable[[object], object | None]]] = {
    "activeMode": _decode_active_state,
    "operatingMode": _decode_operating_mode,
    "currentMode": _decode_operating_mode,
    "overrideReason": _decode_override_reason,
    "overrideEntries": _decode_entries,
    "capabilities": _decode_capabilities,
    "prepareState": _decode_prepare_state,
    "openWindow": _decode_digital,
    "comfortTolerance": _decode_comfort_tolerance,
    "tempActual": _decode_temperature,
    "tempTarget": _decode_temperature,
    "comfortTemperature": _decode_temperature,
    "comfortTemperatureCool": _decode_temperature,
    "absentMinOffset": _decode_temperature,
    "absentMaxOffset": _decode_temperature,
    "frostProtectTemperature": _decode_temperature,
    "heatProtectTemperature": _decode_temperature,
    "comfortTemperatureOffset": _decode_temperature,
    "excessEnergyTempOffset": _decode_temperature,
    "temperatureBoundaryInfo": _decode_int,
    "actualOutdoorTemp": _decode_temperature,
    "averageOutdoorTemp": _decode_temperature,
    "shadingCoolTemp": _decode_temperature,
    "shadingHeatTemp": _decode_temperature,
    "shadingOut": _decode_digital,
    "co2": _decode_temperature,
    "co2Target": _decode_temperature,
    "humidityActual": _decode_temperature,
    "fan": _decode_int,
    "ventMode": _decode_int,
}

_VENTILATION_DECODERS: Final[Mapping[str, Callable[[object], object | None]]] = {
    "ventReason": _decode_vent_reason,
    "temperatureSupport": _decode_int,
    "activeTimerProfile": _decode_timer_profile,
    "stoppedBy": _decode_text,
    "overwriteUntil": _decode_int,
    "controlInfo": _decode_info,
    "speed": _decode_speed,
    "mode": _decode_int,
    "presence": _decode_digital,
    "presenceMin": _decode_temperature,
    "presenceMax": _decode_temperature,
    "absenceMin": _decode_temperature,
    "absenceMax": _decode_temperature,
    "humidityIndoor": _decode_temperature,
    "humidityMax": _decode_temperature,
    "airQualityMax": _decode_temperature,
    "airQualityIndoor": _decode_temperature,
    "frostTemp": _decode_temperature,
    "temperatureIndoor": _decode_temperature,
    "temperatureOutdoor": _decode_temperature,
    "temperatureTarget": _decode_temperature,
}

_AC_DECODERS: Final[Mapping[str, Callable[[object], object | None]]] = {
    "status": _decode_digital,
    "mode": _decode_int,
    "fan": _decode_int,
    "defaultFan": _decode_int,
    "ventMode": _decode_int,
    "pauseUntil": _decode_pause_until,
    "pauseReason": _decode_int,
    "pauseTime": _decode_int,
    "temperature": _decode_temperature,
    "targetTemperature": _decode_temperature,
    "silentMode": _decode_digital,
    "minTemp": _decode_temperature,
    "maxTemp": _decode_temperature,
    "settings": _decode_info,
}

_ROOM_CONTROLLER_DECODERS: Final[Mapping[str, Callable[[object], object | None]]] = {
    "mode": _decode_int,
    "serviceMode": _decode_int,
    "currHeatTempIx": _decode_int,
    "currCoolTempIx": _decode_int,
    "manualMode": _decode_int,
    "tempActual": _decode_temperature,
    "tempTarget": _decode_temperature,
    "override": _decode_int,
    "overrideTotal": _decode_int,
    "openWindow": _decode_digital,
    "stop": _decode_digital,
    "error": _decode_int,
}


# --- IRoomControllerV2 -----------------------------------------------------


class IRoomControllerV2(Control):
    """Intelligent Room Controller v2 (`IRoomControllerV2`).

    Anchor v17 §Intelligent Room Controller v2 2992-3317. Temperatures arrive on
    the project unit — see :meth:`temperature_unit` for how that unit is decided.
    """

    loxone_type: ClassVar[str] = "IRoomControllerV2"

    @property
    def typed_states(self) -> IRoomControllerV2States:
        """The documented IRCv2 state roles of this block."""
        states = self.states
        return IRoomControllerV2States(
            active_mode=_state_role(states, "activeMode"),
            operating_mode=_state_role(states, "operatingMode"),
            current_mode=_state_role(states, "currentMode"),
            override_reason=_state_role(states, "overrideReason"),
            prepare_state=_state_role(states, "prepareState"),
            temp_actual=_state_role(states, "tempActual"),
            temp_target=_state_role(states, "tempTarget"),
            comfort_temperature=_state_role(states, "comfortTemperature"),
            comfort_temperature_cool=_state_role(states, "comfortTemperatureCool"),
            comfort_tolerance=_state_role(states, "comfortTolerance"),
            absent_min_offset=_state_role(states, "absentMinOffset"),
            absent_max_offset=_state_role(states, "absentMaxOffset"),
            frost_protect_temperature=_state_role(states, "frostProtectTemperature"),
            heat_protect_temperature=_state_role(states, "heatProtectTemperature"),
            comfort_temperature_offset=_state_role(states, "comfortTemperatureOffset"),
            excess_energy_temp_offset=_state_role(states, "excessEnergyTempOffset"),
            open_window=_state_role(states, "openWindow"),
            temperature_boundary_info=_state_role(states, "temperatureBoundaryInfo"),
            actual_outdoor_temp=_state_role(states, "actualOutdoorTemp"),
            average_outdoor_temp=_state_role(states, "averageOutdoorTemp"),
            capabilities=_state_role(states, "capabilities"),
            shading_cool_temp=_state_role(states, "shadingCoolTemp"),
            shading_heat_temp=_state_role(states, "shadingHeatTemp"),
            shading_out=_state_role(states, "shadingOut"),
            co2=_state_role(states, "co2"),
            humidity_actual=_state_role(states, "humidityActual"),
            fan=_state_role(states, "fan"),
            vent_mode=_state_role(states, "ventMode"),
            co2_target=_state_role(states, "co2Target"),
        )

    @property
    def typed_details(self) -> IRoomControllerV2Details:
        """The block's configured parameters [D §IRCv2 2996-3043]."""
        details = self.details
        fancoils = tuple(
            mapping for mapping in (_as_mapping(entry) for entry in _as_list(details.get("linkedFancoils"))) if mapping
        )
        return IRoomControllerV2Details(
            format=text_or_none(details.get("format")),
            timer_modes=_named_modes(details.get("timerModes")),
            connected_inputs=as_whole_number(details.get("connectedInputs")),
            possible_capabilities=_capability_bits(details.get("possibleCapabilities")),
            single_comfort_temperature=_details_flag(details, "SingleComfortTemperature", "singleComfortTemperature"),
            linked_ac_controls=_string_tuple(details.get("linkedAcControls")),
            linked_fancoils=fancoils,
            sources=_sources(details),
        )

    @property
    def range_possible(self) -> bool:
        """Whether the unit can hold a heat/cool range: heat *and* cooling bits."""
        return _range_capable(self._capability_source())

    def _capability_source(self) -> object:
        """Prefer the configured mask; fall back to a runtime mask delivered inline.

        `details.possibleCapabilities` is the configured mask, and
        `states.capabilities` names the runtime state — a role carrying a uuid is
        not a mask, so only an inline number can be read out of it
        [D §IRCv2 3029-3036, 3193-3200].
        """
        configured = self.details.get("possibleCapabilities")
        if as_whole_number(configured) is not None:
            return configured
        runtime = self.states.get("capabilities")
        return runtime if as_whole_number(runtime) is not None else None

    def temperature_unit(self, ms_info: MsInfo | None = None) -> TemperatureUnit:
        """Return the unit this block's temperatures are in [D §msInfo tempUnit]."""
        return temperature_unit(self.typed_details.format, ms_info)

    def override_command(self, mode_id: int | str, until: int | None = None, temp: float | None = None) -> str:
        """Override with one of this block's timer modes or a packed custom temperature.

        The ids themselves are project data (`details.timerModes`), so the check
        here is that the argument is an id at all; `until` is seconds since the
        2009 epoch and `temp` only goes with a manual target
        [D §IRCv2 3226-3234, 2999-3005].
        """
        return override_command(mode_id, until, temp)

    def command_stop_override(self) -> str:
        """Stop the running override timer [D §IRCv2 3235-3236]."""
        return "stopOverride"

    def command_set_operating_mode(self, mode: OperatingMode | int) -> str:
        """Set `setOperatingMode/{n}`, validated against -1 … 5 before sending."""
        resolved = OperatingMode.from_code(mode)
        if resolved is None:
            _refuse("mode", mode)
        return f"setOperatingMode/{int(resolved)}"

    def command_manual_temperature(self, temperature: float) -> str:
        """Set the manual target [D §IRCv2 3272-3274]."""
        return f"setManualTemperature/{format_temperature(temperature)}"

    def command_comfort_temperature(self, temperature: float) -> str:
        """Set the absolute comfort temperature [D §IRCv2 3237-3245; `ctl-cl-017`]."""
        return f"setComfortTemperature/{format_temperature(temperature)}"

    def command_comfort_temperature_cool(self, temperature: float) -> str:
        """Set the absolute cool-side comfort temperature (12.1+) [D §IRCv2 3237-3245]."""
        return f"setComfortTemperatureCool/{format_temperature(temperature)}"

    def command_comfort_tolerance(self, tolerance: float) -> str:
        """Set `setComfortTolerance/{x}`, clamped into the document's 0.5 … 3.0.

        A continuous scale clamps instead of refusing, so 0.1 becomes 0.5 and 5
        becomes 3 [D §IRCv2 3252-3258 + S; `ctl-cl-033`]. The matching *state*
        read validates and reports no information rather than coercing.
        """
        value = as_number(tolerance)
        if value is None:
            _refuse("tolerance", tolerance)
        return f"setComfortTolerance/{format_temperature(_clamp(value, _TOLERANCE_MIN, _TOLERANCE_MAX))}"

    def command_absent_min_temperature(self, offset: float) -> str:
        """Set the allowed Eco deviation below comfort — an **offset** [D §IRCv2 3258-3271]."""
        return f"setAbsentMinTemperature/{format_temperature(offset)}"

    def command_absent_max_temperature(self, offset: float) -> str:
        """Set the allowed Eco deviation above comfort — an **offset** [D §IRCv2 3258-3271]."""
        return f"setAbsentMaxTemperature/{format_temperature(offset)}"

    def command_comfort_mode_temp(self, temperature: float) -> str:
        """Set the temporary comfort target (absolute; resets at the next comfort end).

        The value is the absolute target the document's recipe computes — sending
        an offset here would ask for 0.5 °C instead of 22 °C [D §IRCv2 3278-3287
        + X another client's bug report].
        """
        return f"setComfortModeTemp/{format_temperature(temperature)}"

    def command_eco_plus_min_temperature(self, temperature: float) -> str:
        """Set the absolute Eco+ lower limit — absent from the v17 command list [R Config command table; LC-A.11-7]."""
        return f"setecoplusmintemperature/{format_temperature(temperature)}"

    def command_eco_plus_max_temperature(self, temperature: float) -> str:
        """Set the absolute Eco+ upper limit — absent from the v17 command list [R Config command table; LC-A.11-7]."""
        return f"setecoplusmaxtemperature/{format_temperature(temperature)}"

    def command_step_temperature(self, delta: float) -> str:
        """Step the target by an explicit amount; a zero delta builds no command."""
        return step_temperature_command(delta)

    def command_set_fan(self, mode: int | str) -> str:
        """Set the fan of the linked AC unit by one of *its* ids (16.2+) [D §IRCv2 3298-3303]."""
        return f"setFan/{_id_segment(mode, argument='mode')}"

    def command_set_air_dir(self, mode: int | str) -> str:
        """Set the airflow direction of the linked AC unit by one of its ids (16.2+)."""
        return f"setAirDir/{_id_segment(mode, argument='mode')}"

    def command_heating_boundary(self, temperature: float) -> str:
        """Set the heating boundary [D §IRCv2 3292-3295]."""
        return f"setHeatingBoundary/{format_temperature(temperature)}"

    def command_cooling_boundary(self, temperature: float) -> str:
        """Set the cooling boundary [D §IRCv2 3292-3295]."""
        return f"setCoolingBoundary/{format_temperature(temperature)}"

    def command_shading_temperature_heat(self, temperature: float) -> str:
        """Set the shading heat temperature (12.1+) [D §IRCv2 3246-3251]."""
        return f"setshadingtemperatureheat/{format_temperature(temperature)}"

    def command_shading_temperature_cool(self, temperature: float) -> str:
        """Set the shading cool temperature (12.1+) [D §IRCv2 3246-3251]."""
        return f"setshadingtemperaturecool/{format_temperature(temperature)}"

    def command_activate_presence_schedule(self) -> str:
        """Activate the presence schedule (12.0+) [D §IRCv2 3296-3297]."""
        return "activatePresenceSchedule"

    def command_schedule_preset(self, *, is_overridden: bool, operating_mode: OperatingMode | None) -> tuple[str, ...]:
        """Go back to the schedule [I — LC-A.11-5, see :func:`schedule_preset_commands`]."""
        return schedule_preset_commands(is_overridden=is_overridden, operating_mode=operating_mode)

    def command_set_temperature_plan(
        self,
        state: ClimateTargetState,
        target_low: float | None = None,
        target_high: float | None = None,
        target: float | None = None,
    ) -> tuple[str, ...]:
        """Build the minimal command list for one target request (§The set-temperature plan)."""
        return set_temperature_plan(state, target_low, target_high, target)

    def decode(self, state_name: str, raw: object) -> object | None:
        """Decode a pushed value for one documented IRCv2 state name.

        A name this family does not model, or an unparsable value, yields *no
        information* rather than a guess [S README §Value reading 3]. The active
        mode decodes on its flag bits (`active_state_from_raw`), the override
        entries decode tolerantly, and the comfort tolerance validates instead of
        coercing [D §IRCv2 3252-3258 + S].
        """
        decoder = _IRC_V2_DECODERS.get(state_name)
        return decoder(raw) if decoder is not None else None


class IRoomController(Control):
    """Intelligent Room Controller v1 (`IRoomController`), anchor v17 §IRC 3318-3438.

    The Miniserver already converts these temperatures to the project unit
    [D §IRC v1 Info 3321-3323]. The document names the command words and the
    value tables but not the argument syntax, so every slash form below is
    [I — **LC-A.11-4**]: a `Code 200` reply with `"0"` and no state movement
    means one of these forms is wrong, not that it worked [O].
    """

    loxone_type: ClassVar[str] = "IRoomController"

    #: The `serviceMode` code meaning "heating and cooling off": it wins over any
    #: mode value [D §IRC v1 3423-3425].
    SERVICE_OFF: ClassVar[int] = 1
    #: The `serviceMode` code with no service restriction in effect [D §IRC v1].
    SERVICE_NORMAL: ClassVar[int] = 0
    #: `details.restrictedToMode` value: cooling only [D §IRC v1 3340-3359].
    RESTRICTED_COOLING_ONLY: ClassVar[int] = 1
    #: `details.restrictedToMode` value: heating only [D §IRC v1 3340-3359].
    RESTRICTED_HEATING_ONLY: ClassVar[int] = 2
    #: The mode codes that read the *cooling* temperature index
    #: [D §IRC v1 temperature ids 3340-3359].
    COOLING_MODES: ClassVar[frozenset[int]] = frozenset({2, 4, 6})
    #: The v1 mode table onto the neutral vocabulary [D §IRC v1 3360-3420].
    MODE_TO_CLIMATE: ClassVar[Mapping[int, ClimateMode]] = {
        LegacyRoomMode.AUTOMATIC: ClimateMode.AUTO,
        # "Automatic (currently heating/cooling)" is the automatic mode carrying an
        # activity, which is the action (climate.md §IRoomController (v1)) [D + S].
        LegacyRoomMode.AUTOMATIC_HEATING: ClimateMode.AUTO,
        LegacyRoomMode.AUTOMATIC_COOLING: ClimateMode.AUTO,
        LegacyRoomMode.AUTOMATIC_HEAT: ClimateMode.HEAT,
        LegacyRoomMode.AUTOMATIC_COOL: ClimateMode.COOL,
        LegacyRoomMode.MANUAL_HEAT: ClimateMode.HEAT,
        LegacyRoomMode.MANUAL_COOL: ClimateMode.COOL,
    }

    @property
    def typed_states(self) -> IRoomControllerStates:
        """The documented v1 state roles of this block."""
        states = self.states
        return IRoomControllerStates(
            temp_target=_state_role(states, "tempTarget"),
            temp_actual=_state_role(states, "tempActual"),
            error=_state_role(states, "error"),
            mode=_state_role(states, "mode"),
            service_mode=_state_role(states, "serviceMode"),
            curr_heat_temp_ix=_state_role(states, "currHeatTempIx"),
            curr_cool_temp_ix=_state_role(states, "currCoolTempIx"),
            override=_state_role(states, "override"),
            override_total=_state_role(states, "overrideTotal"),
            open_window=_state_role(states, "openWindow"),
            manual_mode=_state_role(states, "manualMode"),
            stop=_state_role(states, "stop"),
        )

    @property
    def typed_details(self) -> IRoomControllerDetails:
        """The block's restrictions and its temperature id table."""
        details = self.details
        records = [_as_mapping(record) for record in _as_list(details.get("temperatures"))]
        ids = tuple(
            identifier
            for identifier in (as_whole_number(record.get("id")) for record in records if record)
            if identifier is not None
        )
        return IRoomControllerDetails(
            restricted_to_mode=as_whole_number(details.get("restrictedToMode")),
            heat_period_start=as_whole_number(details.get("heatPeriodStart")),
            heat_period_end=as_whole_number(details.get("heatPeriodEnd")),
            cool_period_start=as_whole_number(details.get("coolPeriodStart")),
            cool_period_end=as_whole_number(details.get("coolPeriodEnd")),
            temperature_ids=ids or _int_tuple(details.get("temperatures")),
        )

    def temperature_uuids(self) -> tuple[str, ...]:
        """Return the uuids of the `temperatures` **list** state.

        Its ids sit in the raw state map, not in a single-value role
        [D §IRC v1 3360-3420 + climate.md §IRoomController].
        """
        raw_states: object = self.raw.get("states")
        if isinstance(raw_states, str):
            raw_states = _as_mapping(raw_states)
        if not isinstance(raw_states, Mapping):
            return ()
        value = raw_states.get("temperatures")
        if isinstance(value, str):
            return (value,)
        return _string_tuple(value)

    def climate_mode(self, mode: object, service_mode: object) -> ClimateMode:
        """Map the reported `mode` and `serviceMode` onto the neutral vocabulary.

        Service mode 1 ("heating and cooling off") wins over any mode value, and
        unknown codes read as off rather than as a guess
        [D §IRC v1 3423-3425 + S climate.md §IRoomController]. Every automatic
        mode reads ``AUTO``: 0, 1 ("Automatic (currently heating)") and 2
        ("currently cooling") — the activity is the action, not the mode; 3 and 5
        read ``HEAT``, 4 and 6 ``COOL`` [S owner ruling 2026-11-11].
        """
        if as_whole_number(service_mode) == self.SERVICE_OFF:
            return ClimateMode.OFF
        value = as_whole_number(mode)
        if value is None:
            return ClimateMode.OFF
        return self.MODE_TO_CLIMATE.get(value, ClimateMode.OFF)

    def climate_modes(self) -> tuple[ClimateMode, ...]:
        """Return the modes this block offers, filtered by `restrictedToMode`.

        Codes 1 and 2 are never selectable — "use 3 & 4" — and a restriction to
        heating or cooling drops the other side [D §IRC v1 3423-3425].
        """
        offered: tuple[LegacyRoomMode, ...] = (
            LegacyRoomMode.AUTOMATIC,
            LegacyRoomMode.AUTOMATIC_HEAT,
            LegacyRoomMode.AUTOMATIC_COOL,
        )
        restricted = as_whole_number(self.details.get("restrictedToMode"))
        if restricted == self.RESTRICTED_COOLING_ONLY:
            offered = (LegacyRoomMode.AUTOMATIC, LegacyRoomMode.AUTOMATIC_COOL)
        elif restricted == self.RESTRICTED_HEATING_ONLY:
            offered = (LegacyRoomMode.AUTOMATIC, LegacyRoomMode.AUTOMATIC_HEAT)
        modes: dict[ClimateMode, None] = {}
        for code in offered:
            # Every offered code is a key of the table, so the lookup cannot miss;
            # the dict keeps the document's order and drops a repeat of a mode.
            modes[self.MODE_TO_CLIMATE[code]] = None
        return tuple(modes)

    def command_mode(self, mode: LegacyRoomMode | int) -> str:
        """Build `mode/{0-6}`; the argument syntax is [I — LC-A.11-4].

        Codes 1 and 2 are refused: the document states they are not manually
        selectable [D §IRC v1 3423-3425].
        """
        value = as_whole_number(mode)
        if value is None or value < 0 or value > _MAX_ROOM_MODE or value in _UNSELECTABLE_ROOM_MODES:
            _refuse("mode", mode)
        return f"mode/{value}"

    def command_for_mode(self, mode: ClimateMode) -> str:
        """Build the `mode/…` command that reaches a neutral mode.

        The v1 unit offers automatic, automatic heating and automatic cooling; a
        neutral mode it cannot express is refused with `no_such_command` instead
        of being answered with the closest-looking command [S README §Refusal
        words, D §IRC v1 3423-3425], and a mode the block's own restriction
        forbids is refused as out of range.
        """
        target = _CLIMATE_TO_ROOM_MODE.get(mode)
        if target is None or target in _UNSELECTABLE_ROOM_MODES:
            _refuse("mode", mode.value, word=ErrorReason.NO_SUCH_COMMAND)
        restricted = as_whole_number(self.details.get("restrictedToMode"))
        if restricted == self.RESTRICTED_COOLING_ONLY and target is LegacyRoomMode.AUTOMATIC_HEAT:
            _refuse("mode", mode.value)
        if restricted == self.RESTRICTED_HEATING_ONLY and target is LegacyRoomMode.AUTOMATIC_COOL:
            _refuse("mode", mode.value)
        return f"mode/{int(target)}"

    def command_service(self, service_mode: int) -> str:
        """Build `service/{0-4}` [D name, I — LC-A.11-4]."""
        value = as_whole_number(service_mode)
        if value is None or value < 0 or value > _MAX_SERVICE_MODE:
            _refuse("service_mode", service_mode)
        return f"service/{value}"

    def command_start_timer(self, temperature_id: int, seconds: int) -> str:
        """Build `starttimer/{temperature_id}/{seconds}` [D name, I — LC-A.11-4; `ctl-cl-023`].

        The id is an enumeration checked against this block's own temperature
        table; the duration is a whole number of seconds floored at 0, refused
        when it carries a fraction, is not finite or is not a number at all
        (findings L-M13 and P.11b-2) [README §Arguments out of range].
        """
        identifier = self._temperature_id(temperature_id)
        duration = whole_number_argument(seconds, minimum=_MIN_DURATION, clamp=True)
        return f"starttimer/{identifier}/{duration}"

    def command_stop_timer(self) -> str:
        """Build `stoptimer` [D name, I — LC-A.11-4]."""
        return "stoptimer"

    def command_set_temperature(self, temperature_id: int, temperature: float) -> str:
        """Build `settemp/{temperature_id}/{temp}` [R Config table; I — LC-A.11-4; `ctl-cl-024`]."""
        identifier = self._temperature_id(temperature_id)
        return f"settemp/{identifier}/{format_temperature(temperature)}"

    def temperature_id_for(self, mode: object, heat_index: object, cool_index: object) -> int | None:
        """Pick the temperature index the reported mode uses.

        The cooling modes 2, 4 and 6 read `currCoolTempIx`; every other mode reads
        `currHeatTempIx` [D §IRC v1 temperature ids 3340-3359].
        """
        value = as_whole_number(mode)
        index = cool_index if value is not None and value in self.COOLING_MODES else heat_index
        return as_whole_number(index)

    def _temperature_id(self, temperature_id: int) -> int:
        """Validate an id against the documented range and the block's own table."""
        value = as_whole_number(temperature_id)
        if value is None or value < 0 or value > _MAX_ROOM_TEMPERATURE_ID:
            _refuse("temperature_id", temperature_id)
        known = self.typed_details.temperature_ids
        if known and value not in known:
            _refuse("temperature_id", temperature_id)
        return value

    def _decode(self, state_name: str, raw: object) -> object | None:
        """Decode a pushed v1 value; an unmodelled name yields no information.

        Private on purpose: the frozen interface of this module declares the
        decoder for the v2 and ventilation blocks only, so the v1 reader is
        reached through the shared state-reading entry point, not as a name of
        its own.
        """
        decoder = _ROOM_CONTROLLER_DECODERS.get(state_name)
        return decoder(raw) if decoder is not None else None


_CLIMATE_TO_ROOM_MODE: Final[Mapping[ClimateMode, LegacyRoomMode]] = {
    ClimateMode.AUTO: LegacyRoomMode.AUTOMATIC,
    ClimateMode.HEAT: LegacyRoomMode.AUTOMATIC_HEAT,
    ClimateMode.COOL: LegacyRoomMode.AUTOMATIC_COOL,
}


class ClimateController(Control):
    """Central HVAC source block (`ClimateController`), anchor v17 §ClimateController 1794-1950."""

    loxone_type: ClassVar[str] = "ClimateController"

    @property
    def typed_states(self) -> ClimateControllerStates:
        """The documented state roles of this block [D §ClimateController 1848-1950]."""
        states = self.states
        return ClimateControllerStates(
            current_mode=_state_role(states, "currentMode"),
            auto_mode=_state_role(states, "autoMode"),
            current_automatic=_state_role(states, "currentAutomatic"),
            temperature_boundary_info=_state_role(states, "temperatureBoundaryInfo"),
            heating_temp_boundary=_state_role(states, "heatingTempBoundary"),
            cooling_temp_boundary=_state_role(states, "coolingTempBoundary"),
            actual_outdoor_temp=_state_role(states, "actualOutdoorTemp"),
            average_outdoor_temp=_state_role(states, "averageOutdoorTemp"),
            overwrite_reason=_state_role(states, "overwriteReason"),
            info_text=_state_role(states, "infoText"),
            service_mode=_state_role(states, "serviceMode"),
            next_maintenance=_state_role(states, "nextMaintenance"),
            ventilation=_state_role(states, "ventilation"),
            excess_energy=_state_role(states, "excessEnergy"),
            standby_reason=_state_role(states, "standbyReason"),
        )

    @property
    def typed_details(self) -> ClimateControllerDetails:
        """The capability and connected-parameter masks [D §ClimateController 1799-1827]."""
        details = self.details
        return ClimateControllerDetails(
            capabilities=as_whole_number(details.get("capabilities")),
            connected_parameters=as_whole_number(details.get("connectedParameters")),
            connected_inputs=as_whole_number(details.get("connectedInputs")),
        )

    def command_auto_mode(self, mode: int) -> str:
        """Build `autoMode/{-1,0,1,2}`, validated against this family's own table.

        -1 Off, 0 heat+cool, 1 heating, 2 cooling: a different table from the US
        controller's `setMode`, and the two never share a lookup [D
        §ClimateController 1836-1842]. A wrong command still answers `Code 200`
        [O], so nothing unlisted goes out.
        """
        value = as_whole_number(mode)
        if value is None or value < _MIN_AUTO_MODE or value > _MAX_AUTO_MODE:
            _refuse("mode", mode)
        return f"autoMode/{value}"

    def command_service_mode(self, active: int) -> str:
        """Build `setServiceMode/{active}` for the `serviceMode` table 0 … 4."""
        value = as_whole_number(active)
        if value is None or value < 0 or value > _MAX_SERVICE_MODE:
            _refuse("active", active)
        return f"setServiceMode/{value}"

    def command_ventilation(self, *, active: bool) -> str:
        """Build `ventilation/{0,1}` [D §ClimateController 1828-1847]."""
        return f"ventilation/{1 if active else 0}"

    def command_heating_boundary(self, temperature: float) -> str:
        """Build `setHeatingBoundary/{t}` [D §ClimateController 1828-1847]."""
        return f"setHeatingBoundary/{format_temperature(temperature)}"

    def command_cooling_boundary(self, temperature: float) -> str:
        """Build `setCoolingBoundary/{t}` [D §ClimateController 1828-1847]."""
        return f"setCoolingBoundary/{format_temperature(temperature)}"

    def command_reset_maintenance(self) -> str:
        """Build `resetMaintenance` [D §ClimateController 1828-1847]."""
        return "resetMaintenance"


class ClimateControllerUS(Control):
    """US central HVAC block (`ClimateControllerUS`), anchor v17 §ClimateControllerUS 1951-2180."""

    loxone_type: ClassVar[str] = "ClimateControllerUS"

    @property
    def typed_states(self) -> ClimateControllerUSStates:
        """The documented state roles of this block."""
        states = self.states
        return ClimateControllerUSStates(
            mode=_state_role(states, "mode"),
            current_status=_state_role(states, "currentStatus"),
            stage=_state_role(states, "stage"),
            fan=_state_role(states, "fan"),
            fan_timer_until=_state_role(states, "fanTimerUntil"),
            mode_timer_until=_state_role(states, "modeTimerUntil"),
            emergency_timer_until=_state_role(states, "emergencyTimerUntil"),
            emergency_override=_state_role(states, "emergencyOverride"),
            humidity=_state_role(states, "humidity"),
            actual_outdoor_temp=_state_role(states, "actualOutdoorTemp"),
            minimum_temp_cooling=_state_role(states, "minimumTempCooling"),
            maximum_temp_heating=_state_role(states, "maximumTempHeating"),
            protection_temp=_state_role(states, "protectionTemp"),
            threshold=_state_role(states, "threshold"),
            demand_cool=_state_role(states, "demandCool"),
            demand_heat=_state_role(states, "demandHeat"),
            service_mode=_state_role(states, "serviceMode"),
            outdoor_temp_info=_state_role(states, "outdoorTempInfo"),
            outdoor_temp_mode=_state_role(states, "outdoorTempMode"),
        )

    @property
    def typed_details(self) -> ClimateControllerUSDetails:
        """The capability and connection masks [D §ClimateControllerUS 1956-2007]."""
        details = self.details
        return ClimateControllerUSDetails(
            capabilities=as_whole_number(details.get("capabilities")),
            type=as_whole_number(details.get("type")),
            ctype=as_whole_number(details.get("ctype")),
            connected_outputs=as_whole_number(details.get("connectedOutputs")),
            connected_inputs=as_whole_number(details.get("connectedInputs")),
            connected_parameters=as_whole_number(details.get("connectedParameters")),
        )

    def command_mode(self, mode: int) -> str:
        """Build `setMode/{0,1,2,3}` — 0 Off, 1 heat+cool, 2 heating, 3 cooling.

        This table counts from 0 and is never shared with the European `autoMode`
        [D §ClimateControllerUS 2018-2025; `ctl-cl-018`, `ctl-cl-019`].
        """
        return f"setMode/{self._mode_value(mode)}"

    def command_mode_timer(self, mode: int, until: int, mode_end: int) -> str:
        """Build `startmodetimer/{mode}/{until}/{modeend}`.

        `until` is a 2009-epoch second: 0 stops the timer and -1 runs endlessly;
        `modeend` is the mode that takes over afterwards [D §ClimateControllerUS
        2026-2036; `ctl-cl-020`, `ctl-cl-021`]. It is an absolute-time slot, so
        it is kept exactly and refused outside that domain (findings L-M13 and
        P.11b-5; :func:`_absolute_time`).
        """
        until_value = _absolute_time(until)
        return f"startmodetimer/{self._mode_value(mode)}/{until_value}/{self._mode_value(mode_end)}"

    def command_ventilation(self, *, active: bool) -> str:
        """Build `ventilation/{0,1}`."""
        return f"ventilation/{1 if active else 0}"

    def command_start_ventilation_timer(self, until: int) -> str:
        """Build `startVentilationTimer/{until}` — 0 stops, -1 always [D §ClimateControllerUS 2015-2017]."""
        return f"startVentilationTimer/{_absolute_time(until)}"

    def command_use_emergency(self, *, active: bool) -> str:
        """Build `useEmergency/{0,1}` [D §ClimateControllerUS 2037-2054]."""
        return f"useEmergency/{1 if active else 0}"

    def command_start_emergency_timer(self, until: int) -> str:
        """Build `startEmergencyTimer/{until}` — 0 stops, -1 always [D §ClimateControllerUS 2040-2043]."""
        return f"startEmergencyTimer/{_absolute_time(until)}"

    def command_minimum_temp_cooling(self, temperature: float) -> str:
        """Build `setMinimumTempCooling/{t}` [D §ClimateControllerUS 2037-2054]."""
        return f"setMinimumTempCooling/{format_temperature(temperature)}"

    def command_maximum_temp_heating(self, temperature: float) -> str:
        """Build `setMaximumTempHeating/{t}` [D §ClimateControllerUS 2037-2054]."""
        return f"setMaximumTempHeating/{format_temperature(temperature)}"

    def command_service_mode(self, active: int) -> str:
        """Build `setServiceMode/{active}` (15.1+)."""
        value = as_whole_number(active)
        if value is None or value < 0 or value > _MAX_SERVICE_MODE:
            _refuse("active", active)
        return f"setServiceMode/{value}"

    @staticmethod
    def _mode_value(mode: int) -> int:
        """Validate one mode number against the US table (0 … 3)."""
        value = as_whole_number(mode)
        if value is None or value < _MIN_US_MODE or value > _MAX_US_MODE:
            _refuse("mode", mode)
        return value


class AcControl(Control):
    """Split air-conditioning unit (`AcControl`), anchor v17 §ACControl 6558-6744."""

    loxone_type: ClassVar[str] = "AcControl"

    @property
    def typed_states(self) -> AcControlStates:
        """The documented AC state roles, including the configured-name arrays."""
        states = self.states
        return AcControlStates(
            status=_state_role(states, "status"),
            mode=_state_role(states, "mode"),
            fan=_state_role(states, "fan"),
            default_fan=_state_role(states, "defaultFan"),
            vent_mode=_state_role(states, "ventMode"),
            operatingmodes=_state_role(states, "operatingmodes"),
            fanspeeds=_state_role(states, "fanspeeds"),
            airflows=_state_role(states, "airflows"),
            pause_until=_state_role(states, "pauseUntil"),
            pause_reason=_state_role(states, "pauseReason"),
            pause_time=_state_role(states, "pauseTime"),
            temperature=_state_role(states, "temperature"),
            target_temperature=_state_role(states, "targetTemperature"),
            silent_mode=_state_role(states, "silentMode"),
            # v17 names this state `Override` [D §ACControl 6675-6677]; the
            # repository's structure fixtures also carry the lower-case spelling,
            # so both resolve to the same role.
            override=_state_role(states, "Override") or _state_role(states, "override"),
            settings=_state_role(states, "settings"),
            min_temp=_state_role(states, "minTemp"),
            max_temp=_state_role(states, "maxTemp"),
        )

    @property
    def typed_details(self) -> AcControlDetails:
        """The block's own configured lists and its links (15.1+ fields included)."""
        details = self.details
        return AcControlDetails(
            type=text_or_none(details.get("type")),
            modes=_named_modes(details.get("modes")),
            airflow=_named_modes(details.get("airflow")),
            fanspeed=_named_modes(details.get("fanspeed")),
            connected_inputs=as_whole_number(details.get("connectedInputs")),
            connected_parameters=as_whole_number(details.get("connectedParameters")),
            external_controlled=_flag_or_false(details.get("externalControlled")),
            uuid_external=text_or_none(details.get("UuidExternal")),
            uuid_climate=text_or_none(details.get("UuidClimate")),
        )

    @property
    def inline_mode_lists(self) -> Mapping[str, str]:
        """The configured-name states that carry inline JSON instead of uuids.

        `operatingmodes`, `fanspeeds` and `airflows` arrive either way, and only
        the inline ones can be read out of the structure file [O shape,
        D §ACControl 6604-6687].
        """
        return {
            name: value
            for name, value in (
                ("operatingmodes", self.states.get("operatingmodes")),
                ("fanspeeds", self.states.get("fanspeeds")),
                ("airflows", self.states.get("airflows")),
            )
            if isinstance(value, str) and value.lstrip().startswith(("[", "{"))
        }

    def command_toggle(self) -> str:
        """Toggle power [D §ACControl 6686-6720]."""
        return "toggle"

    def command_on(self) -> str:
        """Switch the unit on [D §ACControl 6686-6720]."""
        return "on"

    def command_off(self) -> str:
        """Switch the unit off [D §ACControl 6686-6720]."""
        return "off"

    def command_set_target(self, temperature: float) -> str:
        """Set the target temperature [D §ACControl 6686-6720]."""
        return f"setTarget/{format_temperature(temperature)}"

    def command_set_mode(self, mode: int) -> str:
        """Set one of the five documented mode numbers 1 … 5.

        Their names are :class:`AcControlMode`, which is another client's reading
        and not Loxone's [I — LC-A.11-2]; the *ids of this block's own lists* are
        what `setFan` and `setAirDir` take, not this table.
        """
        value = as_whole_number(mode)
        if value is None or value < int(AcControlMode.AUTO) or value > int(AcControlMode.FAN):
            _refuse("mode", mode)
        return f"setMode/{value}"

    def command_set_fan(self, mode: int | str) -> str:
        """Set the fan speed by an id of this block's own list."""
        return f"setFan/{_id_segment(mode, argument='mode')}"

    def command_set_air_dir(self, mode: int | str) -> str:
        """Set the airflow direction by an id of this block's own list."""
        return f"setAirDir/{_id_segment(mode, argument='mode')}"

    def command_set_override(
        self,
        duration_seconds: int,
        mode: int = 0,
        fan: int = 0,
        airflow: int = 0,
        target: float = 0,
    ) -> str:
        """Build `setoverride/{duration}/{mode}/{fanspeed}/{airflow}/{targettemp}`.

        0 in any slot after the duration keeps the current setting, and a
        duration of 0 or less builds the documented stop form `setoverride/0`
        (V15.1+) [D §ACControl 6686-6720]. The duration is a whole number of
        seconds: a fraction, ``nan``, an infinity, a boolean or a non-number
        refuses instead of rounding into the stop form or into a duration
        nobody asked for (findings L-M13 and P.11b-2); a negative id slot has no
        documented meaning and is refused. The validated integer reaches the
        wire through the layer's one formatter, which spells an ``int`` from
        its own digits, so ``2**53 + 1`` keeps its low bit and ``10**400`` is
        the duration it names, as in :meth:`command_start_pause` (review P.11b
        item 2).
        """
        duration = whole_number_argument(duration_seconds, minimum=_MIN_DURATION, clamp=True)
        if duration <= _MIN_DURATION:
            return "setoverride/0"
        slots = [format_wire_number(duration)]
        for name, value in (("mode", mode), ("fan", fan), ("airflow", airflow)):
            slot = as_whole_number(value)
            if slot is None or slot < _MIN_DURATION:
                _refuse(name, value)
            slots.append(str(slot))
        slots.append(format_temperature(target))
        return f"setoverride/{'/'.join(slots)}"

    def command_stop_override(self) -> str:
        """Stop a running override — the documented `setoverride/0` (V15.1+)."""
        return "setoverride/0"

    def command_start_pause(self, duration_seconds: int) -> str:
        """Build `startpause/{seconds}`: a whole number of seconds floored at 0 [D §ACControl 6686-6720].

        A fraction, ``nan``, an infinity, a boolean or a non-number refuses with
        ``argument_out_of_range`` rather than reaching the wire as a rounded
        span (finding P.11b-2) [README §Arguments out of range].
        """
        duration = whole_number_argument(duration_seconds, minimum=_MIN_DURATION, clamp=True)
        return f"startpause/{duration}"

    def command_cancel_pause(self) -> str:
        """Build `cancelpause` [D §ACControl 6686-6720]."""
        return "cancelpause"

    def _decode(self, state_name: str, raw: object) -> object | None:
        """Decode a pushed AC value; an unmodelled name yields no information.

        `Override` 0 or false means "no override" by documentation, so it decodes
        to no information rather than to an empty record
        [D §ACControl 6675-6677]; both spellings of that state name resolve.
        Private on purpose: the frozen interface of this module declares the
        decoder for the v2 and ventilation blocks only.
        """
        if state_name in ("Override", "override"):
            if as_whole_number(raw) == _PAUSE_NONE or raw_bool(raw) is False:
                return None
            return _decode_info(raw)
        decoder = _AC_DECODERS.get(state_name)
        return decoder(raw) if decoder is not None else None


class Ventilation(Control):
    """Ventilation unit (`Ventilation`), anchor v17 §Ventilation 5902-6148.

    The model in one line: `speed` is a percentage with no persistent writer, so
    the only documented way to set one is the timed override `setTimer/…`, and
    `setMode/{id}` changes **no state at all** on the maintainer's block — which
    is why this class has no `command_set_mode` and no `command_set_speed`
    [O **LC-F.10-2**, settled negative 2026-09-13; ventilation.md §Commands]. If a
    future firmware accepts `setMode`, adding the builder is additive.
    """

    loxone_type: ClassVar[str] = "Ventilation"

    @property
    def typed_states(self) -> VentilationStates:
        """The documented ventilation state roles."""
        states = self.states
        return VentilationStates(
            vent_reason=_state_role(states, "ventReason"),
            temperature_support=_state_role(states, "temperatureSupport"),
            active_timer_profile=_state_role(states, "activeTimerProfile"),
            stopped_by=_state_role(states, "stoppedBy"),
            overwrite_until=_state_role(states, "overwriteUntil"),
            control_info=_state_role(states, "controlInfo"),
            speed=_state_role(states, "speed"),
            mode=_state_role(states, "mode"),
            presence_min=_state_role(states, "presenceMin"),
            presence_max=_state_role(states, "presenceMax"),
            absence_min=_state_role(states, "absenceMin"),
            absence_max=_state_role(states, "absenceMax"),
            humidity_indoor=_state_role(states, "humidityIndoor"),
            presence=_state_role(states, "presence"),
            frost_temp=_state_role(states, "frostTemp"),
            humidity_max=_state_role(states, "humidityMax"),
            air_quality_max=_state_role(states, "airQualityMax"),
            air_quality_indoor=_state_role(states, "airQualityIndoor"),
            temperature_indoor=_state_role(states, "temperatureIndoor"),
            temperature_outdoor=_state_role(states, "temperatureOutdoor"),
            temperature_target=_state_role(states, "temperatureTarget"),
        )

    @property
    def typed_details(self) -> VentilationDetails:
        """The block's own capabilities, airflow modes and timer profiles."""
        details = self.details
        return VentilationDetails(
            has_presence=_details_flag(details, "hasPresence"),
            has_absence_min=_details_flag(details, "hasAbsenceMin"),
            has_absence_max=_details_flag(details, "hasAbsenceMax"),
            has_presence_min=_details_flag(details, "hasPresenceMin"),
            has_presence_max=_details_flag(details, "hasPresenceMax"),
            has_humidity_max=_details_flag(details, "hasHumidityMax"),
            has_indoor_humidity=_details_flag(details, "hasIndorHumidity", "hasIndoorHumidity"),
            has_air_quality=_details_flag(details, "hasAirQuality"),
            has_heat_exchanger=_details_flag(details, "hasHeatExchanger"),
            type=as_whole_number(details.get("type")),
            modes=ventilation_modes(details),
            timer_profiles=ventilation_presets(details),
        )

    @property
    def presets(self) -> tuple[VentilationPreset, ...]:
        """The block's own `timerProfiles` — never a fixed Low/Medium/High table."""
        return ventilation_presets(self.details)

    @property
    def modes(self) -> tuple[NamedMode, ...]:
        """The block's own airflow modes."""
        return ventilation_modes(self.details)

    def command_timer(self, interval_seconds: int, speed_percent: int, mode_id: int | str, profile_index: int) -> str:
        """Build the timed override that is the only documented speed writer.

        The mode id must be one of this block's `details.modes` and the profile
        index one of its `timerProfiles` — with :data:`VENTILATION_MANUAL_PROFILE`
        (-1) excepted as the manual timer the app owns — because both are
        enumerations and a typo would be indistinguishable from success without a
        read-back [D §Ventilation 6098-6105 + S; **LC-A.11-6** covers what each
        id selects per project].
        """
        identifier = _id_segment(mode_id, argument="mode_id")
        if self._mode_index(identifier) is None:
            _refuse("mode_id", mode_id)
        index = as_whole_number(profile_index)
        known = {preset.index for preset in self.presets}
        if index is not None and index != VENTILATION_MANUAL_PROFILE and index not in known:
            _refuse("profile_index", profile_index)
        return ventilation_timer_command(interval_seconds, speed_percent, identifier, profile_index)

    def command_preset(self, preset: VentilationPreset, mode_id: int | str | None = None) -> str:
        """Build `setTimer` from one of the block's own profiles.

        The profile's own interval, speed and `defaultMode` are used; a caller may
        pick another mode id, and the id has to come from the profile's own
        `modes` — a profile that lists none offers none, so an id nobody can trace
        to the block is refused rather than guessed at. A profile whose
        `speed.enabled` is false still receives its own speed, because `setTimer`
        has no "leave the speed alone" sentinel — whether the block ignores it is
        inside **LC-A.11-6**
        [D §Ventilation 6098-6105 + I]. A profile that records **no** speed has no
        value to send, and `setTimer` offers no sentinel for "unchanged": the
        builder refuses rather than invent 0 %, which would read back as an
        explicit off [D §Ventilation 6098-6105 + S]. A profile whose interval is
        unreadable refuses for the same reason: sending 0 would build a
        zero-duration action, not the profile's timer (review P.11b item 3).
        """
        if preset.index not in {known.index for known in self.presets}:
            _refuse("preset", preset)
        if mode_id is None:
            if preset.default_mode is None:
                _refuse("mode_id", mode_id)
            identifier = str(preset.default_mode)
        else:
            identifier = _id_segment(mode_id, argument="mode_id")
            wanted = as_whole_number(identifier)
            if wanted is None or wanted not in preset.mode_ids:
                _refuse("mode_id", mode_id)
        if preset.speed_percent is None:
            _refuse("speed_percent", preset.speed_percent)
        if preset.interval_seconds is None:
            _refuse("interval_seconds", preset.interval_seconds)
        return ventilation_timer_command(preset.interval_seconds, preset.speed_percent, identifier, preset.index)

    def command_automatic(self) -> str:
        """Stop the timer and return to automatic — `setTimer/0` [D §Ventilation 6106-6107]."""
        return ventilation_auto_command()

    def command_absence_min(self, value: int) -> str:
        """Set the absence minimum intensity [D §Ventilation 6111-6122]."""
        return f"setAbsenceMin/{self._intensity(value)}"

    def command_absence_max(self, value: int) -> str:
        """Set the absence maximum intensity [D §Ventilation 6111-6122]."""
        return f"setAbsenceMax/{self._intensity(value)}"

    def command_presence_min(self, value: int) -> str:
        """Set the presence minimum intensity [D §Ventilation 6111-6122]."""
        return f"setPresenceMin/{self._intensity(value)}"

    def command_presence_max(self, value: int) -> str:
        """Set the presence maximum intensity [D §Ventilation 6111-6122]."""
        return f"setPresenceMax/{self._intensity(value)}"

    def command_ack_filter_change(self) -> str:
        """Acknowledge the filter-change message [D §Ventilation 6123-6124]."""
        return "ackFilterChange"

    def decode(self, state_name: str, raw: object) -> object | None:
        """Decode a pushed ventilation value.

        `speed` distinguishes 0 (off, a fact) from unknown (``None``);
        `ventReason` 0 decodes to `BASIC` and an unknown code keeps its raw value;
        `activeTimerProfile` reads -1/-2/-3 as themselves and 0 as profile 0;
        `overwriteUntil` 0 is the documented "no timer" sentinel
        [D §Ventilation 5992-6097 + S; `ctl-cl-028`].
        """
        decoder = _VENTILATION_DECODERS.get(state_name)
        return decoder(raw) if decoder is not None else None

    def _mode_index(self, identifier: str) -> int | None:
        """Return the position of a mode id in `details.modes`, or ``None``."""
        wanted = as_whole_number(identifier)
        for position, mode in enumerate(self.modes):
            if _id_equal(mode.id, wanted if wanted is not None else identifier):
                return position
        return None

    @staticmethod
    def _intensity(value: int) -> int:
        """Clamp an intensity percentage into 0 … 100 [S README §Arguments out of range]."""
        number = as_number(value)
        if number is None:
            _refuse("value", value)
        return round(_clamp(number, _SPEED_MIN, VENTILATION_SPEED_MAX))


#: The Loxone types this module owns; `aioloxone.controls.build_registry` turns
#: this tuple into the parser's mapping (README §Registration).
TYPES: tuple[type[Control], ...] = (
    IRoomControllerV2,
    IRoomController,
    ClimateController,
    ClimateControllerUS,
    AcControl,
    Ventilation,
)


def _preset_interval(value: object) -> int | None:
    """Read a timer profile's ``interval`` as exact whole seconds, or ``None`` (review P.11e item 1).

    An ``int`` stands as it is; a ``float`` counts only when it is finite and
    whole; numeric text is read through :class:`decimal.Decimal`, exactly, so
    a fraction too small or too precise for a float is never rounded into a
    whole number. A boolean, other text and anything else is unreadable.
    """
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    if isinstance(value, int):
        return value
    exact: Decimal | None = None
    if isinstance(value, float):
        if math.isfinite(value):
            exact = Decimal.from_float(value)
    else:
        try:
            exact = Decimal(value.strip())
        except InvalidOperation:
            exact = None
    limit = sys.get_int_max_str_digits()
    if (
        exact is None
        or not exact.is_finite()
        or exact != exact.to_integral_value()
        or (limit and exact.adjusted() + 1 > limit)
    ):
        return None
    return int(exact)
