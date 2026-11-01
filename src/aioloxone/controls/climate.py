"""Room controllers, climate and ventilation.

Typed :class:`~aioloxone.structure.model.Control` subclasses and pure,
neutral-typed semantics helpers for the climate block family, filled by
work package A.11: ``IRoomControllerV2``, ``IRoomController`` (v1),
``AcControl``, ``ClimateController``, ``ClimateControllerUS`` and
``Ventilation`` — with the command builders the *Structure File* v17
documents, including the ones the PyLoxone fork lacks
(`increasetemperature/{amount}`, ``decreasetemperature/{amount}``,
``setFan/{mode}``, ``setAirDir/{mode}``).

Nothing here knows Home Assistant: :class:`ClimateMode`,
:class:`ClimateAction`, :class:`OperatingMode`, :class:`ActiveMode` and
:class:`CapabilityBits` are the neutral vocabulary B.9 maps onto
``HVACMode``/``HVACAction``/presets. Commands are the **action word** for
``jdev/sps/io/<uuidAction>/<action>`` (``Command(uuid, action)`` is the
only write path — ``docs/contract.md``), returned as plain strings.

Provenance: ported *decisions* from the fork at ``d266d8e``
(`climate.py:55-430`, ``sensor.py:100-128``, ``fan.py`` read for state
names only) rebuilt on the A.8 typed model; the Ventilation model is
redesigned from v17 rather than ported (its fork predecessor is a
confirmed negative on hardware, ``F#2``/``F#3`` → *CONFIRMED NEGATIVE
2026-09-13*, see ``docs/decisions/A.11-ventilation-model.md``).

Evidence tags follow skill ``loxone-protocol``: [D] *Structure File* v17
(cited by section), [O] observed on the maintainer's Miniserver (fork
live checks ``F#<n>``), [R] reverse-engineered from Loxone Config
17.2.8.28, [X] another implementation, [I] inferred — every [I] rule sits
behind a named helper with a ``LC-A.11-<n>`` entry in ``LIVE-CHECKS.md``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from enum import IntEnum, IntFlag, StrEnum
from typing import TYPE_CHECKING, Any, ClassVar, Final

from aioloxone.structure.model import Control
from aioloxone.structure.units import TemperatureUnit
from aioloxone.structure.units import temperature_unit as _structure_temperature_unit

if TYPE_CHECKING:
    from collections.abc import Iterable

    from aioloxone.structure.model import MsInfo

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

# ---------------------------------------------------------------------------
# Constants — every magic number in a command builder lives here once
# ---------------------------------------------------------------------------

#: [D IRCv2 "Manual Temperature Range in Schedule"] bit 5 of the packed low
#: byte: the value carries a custom temperature.
CUSTOM_TEMPERATURE_FLAG: Final = 0x10
#: [D ibid.] bit 6: heating allowed while reaching that temperature.
HEATING_ALLOWED_FLAG: Final = 0x20
#: [D ibid.] bit 7: cooling allowed while reaching that temperature.
COOLING_ALLOWED_FLAG: Final = 0x40

#: [D ibid.] masks of the packed form: the value is a uint32 whose low byte
#: is the flag byte and whose next 16 bits are a signed int16.
UINT32_MASK: Final = 0xFFFFFFFF
UINT16_MASK: Final = 0xFFFF
INT16_SIGN_BIT: Final = 0x8000

#: [D ibid.] the packed low byte of a custom temperature the Loxone app
#: writes for "this exact temperature, heating and cooling allowed"
#: (``0x10 | 0x20 | 0x40`` = 112, the constant the fork computed as
#: ``temp * 2560 + 112``).
CUSTOM_TEMPERATURE_ALL_MODES_FLAG: Final = CUSTOM_TEMPERATURE_FLAG | HEATING_ALLOWED_FLAG | COOLING_ALLOWED_FLAG

#: [D] The packed value is the temperature x10 in the 16 bits above the low
#: byte, i.e. x256 — hence x2560 per degree.
TEMPERATURE_SCALE: Final = 10

#: [I] ``override/{modeId}/[{until}]/[{temp}]`` has two optional trailing
#: segments. To pass ``{temp}`` without an end time this placeholder fills
#: the ``{until}`` slot: the document names no "no end" value for the IRCv2
#: override (the sibling block ClimateControllerUS documents ``-1`` = always
#: on for its mode timer [D]), and leaving the slot out would move the
#: temperature into the ``{until}`` position. Unverified: LC-A.11-1.
OVERRIDE_UNTIL_OPEN: Final = "-1"

#: [D IRCv2 ``setComfortModeTemp``, ``increase/decreasetemperature``] the
#: documented step (default amount of the increase/decrease commands).
TEMPERATURE_STEP: Final = 0.5

#: [D IRCv2 ``setComfortTolerance``] "Min = 0.5, max = 3.0".
COMFORT_TOLERANCE_MIN: Final = 0.5
COMFORT_TOLERANCE_MAX: Final = 3.0

#: [D Ventilation ``setTimer``] ``timerProfileIdx`` ``-1`` is the manual
#: timer, which the app owns and the Miniserver does not list in
#: ``timerProfiles``.
VENTILATION_MANUAL_PROFILE: Final = -1

#: [D Ventilation ``setTimer``] speed is "0 - 100" percent.
VENTILATION_SPEED_MAX: Final = 100

# ---------------------------------------------------------------------------
# Neutral vocabulary (B.9/B.10 map these onto Home Assistant enums)
# ---------------------------------------------------------------------------


class ClimateMode(StrEnum):
    """Neutral climate mode; the Home Assistant ``HVACMode`` mapping is B.9's."""

    OFF = "off"
    AUTO = "auto"
    HEAT = "heat"
    COOL = "cool"
    HEAT_COOL = "heat_cool"
    DRY = "dry"
    FAN_ONLY = "fan_only"


class ClimateAction(StrEnum):
    """Neutral "what is it doing right now"; B.9 maps it onto ``HVACAction``."""

    OFF = "off"
    IDLE = "idle"
    HEATING = "heating"
    COOLING = "cooling"
    DRYING = "drying"
    FAN = "fan"


class OperatingMode(IntEnum):
    """``states.operatingMode`` of an ``IRoomControllerV2`` [D IRCv2]."""

    OFF = -1
    AUTO_HEAT_COOL = 0
    AUTO_HEAT = 1
    AUTO_COOL = 2
    MANUAL_HEAT_COOL = 3
    MANUAL_HEAT = 4
    MANUAL_COOL = 5

    @classmethod
    def from_code(cls, code: object) -> OperatingMode | None:
        """Return the member for a raw state value, ``None`` for anything else.

        Tolerance is deliberate [O, fork PC-13]: an unknown code must not
        abort a state update — the caller keeps the previous mode.
        """
        if isinstance(code, bool):
            return None
        if isinstance(code, int):
            for member in cls:
                if member == code:
                    return member
        return None

    @property
    def climate_mode(self) -> ClimateMode:
        """The mode a UI shows for this operating mode.

        [D IRCv2] splits automatic from manual and heat/cool/both; whether an
        *automatic* mode currently heats or cools comes from ``currentMode``
        and whether an override is active from :func:`override_reason` — B.9
        combines those, this mapping stays neutral.
        """
        return {
            OperatingMode.OFF: ClimateMode.OFF,
            OperatingMode.AUTO_HEAT_COOL: ClimateMode.AUTO,
            OperatingMode.AUTO_HEAT: ClimateMode.AUTO,
            OperatingMode.AUTO_COOL: ClimateMode.AUTO,
            OperatingMode.MANUAL_HEAT_COOL: ClimateMode.HEAT_COOL,
            OperatingMode.MANUAL_HEAT: ClimateMode.HEAT,
            OperatingMode.MANUAL_COOL: ClimateMode.COOL,
        }[self]


class ActiveMode(IntEnum):
    """``states.activeMode`` of an ``IRoomControllerV2`` [D IRCv2].

    [D] documents 0-4 and notes that a "combined mode can also be set
    here"; values ≥ 112 are not a fifth mode but a packed custom
    temperature (:func:`unpack_custom_temperature`) [D IRCv2 daytimer]. The
    fork's extra members 14 (``fixed``) and 112 (``fixed_dynamic``) are [X
    fork] readings of exactly that, not documented codes.
    """

    ECONOMY = 0
    COMFORT = 1
    BUILDING_PROTECT = 2
    MANUAL = 3
    OFF = 4

    @classmethod
    def from_code(cls, code: object) -> ActiveMode | None:
        """Return the member for a raw value, ``None`` for unknown codes [O PC-13]."""
        if isinstance(code, bool):
            return None
        if isinstance(code, int):
            for member in cls:
                if member == code:
                    return member
        return None


class CapabilityBits(IntFlag):
    """``details.possibleCapabilities`` and ``states.capabilities`` [D IRCv2].

    Bit numbers are 1-based in the document ("1 Bit = Active Heat
    possible" … "6 Bit = Passive Cooling"), so the values below are 1, 2,
    4, 8, 16, 32. ``states.capabilities`` narrows at runtime when the HVAC
    source cannot deliver [D].
    """

    ACTIVE_HEAT = 1
    ACTIVE_COOL = 2
    SHADING = 4
    VENTILATION = 8
    RESERVED = 16
    PASSIVE_COOLING = 32


class LegacyRoomMode(IntEnum):
    """``states.mode`` of the legacy ``IRoomController`` [D Intelligent Room Controller].

    1 and 2 ("automatic, currently heating/cooling") are read-only: "not
    manually selectable, they are chosen depending on the heating/cooling
    period. Use 3 & 4 instead" [D].
    """

    AUTOMATIC = 0
    AUTOMATIC_HEATING = 1
    AUTOMATIC_COOLING = 2
    AUTOMATIC_HEAT = 3
    AUTOMATIC_COOL = 4
    MANUAL_HEAT = 5
    MANUAL_COOL = 6


class VentilationMode(IntEnum):
    """Airflow-mode ids seen on a real Ventilation block [O, fork live check 2026-09-13].

    **Ids are project-defined**: the app reads the names from
    ``details.modes`` [D], and the observed set on the maintainer's block
    is ``0 = Exhaust air, 1 = Supply air, 2 = Heat Exchanger Activated,
    3 = Heat exchanger deactivated`` while the v17 example names ``1 =
    Exhaust`` and ``2 = Heat exchanger``. Never send one of these numbers
    because it is an enum member — resolve it from the control's own
    ``details.modes`` (:func:`ventilation_modes`). The labels are a display
    convenience for one observed family only, so the read side must treat
    them as unverified: LC-A.11-6.
    """

    EXHAUST = 0
    SUPPLY = 1
    HEAT_EXCHANGER_ON = 2
    HEAT_EXCHANGER_OFF = 3


class VentilationReason(IntEnum):
    """``states.ventReason`` of a Ventilation block [D Ventilation]."""

    BASIC = 0
    INCREASED = 1
    RESERVED_2 = 2
    RESERVED_3 = 3
    STOP = 4
    WINDOW_OPEN = 5
    TURBO = 6
    MANUAL = 7
    EXHAUST = 8
    FALL_ASLEEP = 9
    FROST_PROTECTION = 10


class VentilationTimerState(IntEnum):
    """``states.activeTimerProfile`` of a Ventilation block [D Ventilation]."""

    MANUAL = -1
    NO_TIMER = -2
    SOMEONE_CHANGING_SETTINGS = -3


# ---------------------------------------------------------------------------
# Small shared builders
# ---------------------------------------------------------------------------


def format_temperature(value: float) -> str:
    """Render a temperature for a command path without float noise.

    ``21.5`` becomes ``"21.5"`` and ``22.0`` becomes ``"22"``; a value that
    only exists as ``21.500000000000004`` after arithmetic still renders as
    ``"21.5"`` (ten significant digits, no exponent in the HVAC range). The
    fork interpolated the raw float, so a computed target reached the
    Miniserver as ``21.500000000000004`` [O, fork ``climate.py``].
    """
    return f"{value:.10g}"


def _text_or_none(value: object) -> str | None:
    """Return a structure value as text, or ``None`` when it is not text."""
    return value if isinstance(value, str) else None


def _number(value: object) -> float | None:
    """Best-effort number from a state or structure value, ``None`` otherwise."""
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            parsed = float(value.strip())
        except ValueError:
            return None
        return parsed
    return None


def _clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


# ---------------------------------------------------------------------------
# Packed custom temperatures (IRCv2 schedule entries and manual overrides)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class CustomTemperature:
    """A decoded IRCv2 packed value [D IRCv2 daytimer "Manual Temperature Range"].

    ``is_custom`` is False for a plain temperature/mode id, and then
    ``temperature`` is ``None`` — the value means "use this temperature
    mode", not "reach this number".
    """

    raw: int
    mode: int
    is_custom: bool
    temperature: float | None
    heating_allowed: bool
    cooling_allowed: bool


def packed_custom_temperature(temperature: float, *, heating: bool, cooling: bool) -> int:
    """Pack a custom target temperature into an IRCv2 mode value. [D].

    ``UINT32 nVal``: low byte = flags (0x10 custom, 0x20 heating allowed,
    0x40 cooling allowed), the next 16 bits = the temperature x10 as a
    signed integer — hence x256 per x10, i.e. x2560 per degree. The document's
    own example, 22.5 °C heating only, packs to 57 648. The result is the
    unsigned 32-bit form Loxone uses, so a negative temperature (a Fahrenheit
    project below 0) round-trips through :func:`unpack_custom_temperature`.

    Both permission flags are required: sending the wrong permission is how
    a controller heats when the user asked it to cool.
    """
    scaled = round(temperature * TEMPERATURE_SCALE)
    flags = CUSTOM_TEMPERATURE_FLAG
    if heating:
        flags |= HEATING_ALLOWED_FLAG
    if cooling:
        flags |= COOLING_ALLOWED_FLAG
    return ((scaled & UINT16_MASK) << 8) | flags


def unpack_custom_temperature(mode_id: float) -> CustomTemperature:
    """Decode an IRCv2 packed value. [D].

    Takes the raw numeric value as it arrives (a double on the wire: a
    daytimer entry value or ``states.activeMode``), casts to uint32 the way
    the document does, and splits flags from temperature. ``mode`` is the low
    byte, which is a mode id for a plain value and the flag byte for a custom
    temperature.
    """
    raw = int(mode_id) & UINT32_MASK
    low = raw & 0xFF
    is_custom = bool(low & CUSTOM_TEMPERATURE_FLAG)
    temperature: float | None = None
    if is_custom:
        scaled = (raw >> 8) & UINT16_MASK
        if scaled >= INT16_SIGN_BIT:
            scaled -= UINT16_MASK + 1
        temperature = scaled / TEMPERATURE_SCALE
    return CustomTemperature(
        raw=raw,
        mode=low,
        is_custom=is_custom,
        temperature=temperature,
        heating_allowed=bool(low & HEATING_ALLOWED_FLAG),
        cooling_allowed=bool(low & COOLING_ALLOWED_FLAG),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ActiveState:
    """``states.activeMode`` of an ``IRoomControllerV2``, decoded.

    A value ≥ 112 is a packed custom temperature, not a timer mode
    [D IRCv2 daytimer]: ``mode`` is then ``None`` and the heating/cooling
    permission comes from the flag bits [D]. The fork labelled this case
    ``fixed_dynamic`` and 14 ``fixed`` [X fork]; both stay out of the
    neutral vocabulary, the flags are what the document defines.
    """

    mode: ActiveMode | None
    custom: CustomTemperature | None

    @property
    def is_known(self) -> bool:
        """False when the value is neither a documented mode nor a custom temperature."""
        return self.mode is not None or self.custom is not None


def active_state_from_raw(raw: float) -> ActiveState:
    """Decode ``states.activeMode`` into an :class:`ActiveState`. [D, I].

    Values below 112 are the documented timer modes 0-4 [D]; anything else
    goes through :func:`unpack_custom_temperature`. That 112 is the split
    point follows the fork's reading of the packed encoding [X fork
    ``climate.py:341-356``] plus [D] — an unverified boundary for the small
    values between 5 and 111, which decode as "unknown" here rather than as
    a temperature. Unverified boundary: LC-A.11-1.
    """
    if raw < CUSTOM_TEMPERATURE_ALL_MODES_FLAG:
        return ActiveState(mode=ActiveMode.from_code(int(raw)), custom=None)
    custom = unpack_custom_temperature(raw)
    return ActiveState(mode=None, custom=custom)


# ---------------------------------------------------------------------------
# Override: reasons, entries and the command builder
# ---------------------------------------------------------------------------

#: [D IRCv2 ``overrideEntries.reason`` 0-20] the reason table. The fork's
#: slugs (``sensor.py:110-128``) named 0-8 from v16 and 9-20 from an
#: upstream pull request [X]; v17 documents all twenty-one, so the codes
#: are [D] and only the *slug wording* is ours (LC-A.11-3).
OVERRIDE_REASONS: Mapping[int, str] = {
    0: "none",
    1: "presence",
    2: "window_open",
    3: "comfort_override",
    4: "eco_override",
    5: "eco_plus_override",
    6: "prepare_heat_up",
    7: "prepare_cool_down",
    8: "overridden_by_source",
    9: "cooling_forbidden",
    10: "heating_forbidden",
    11: "manual",
    12: "no_cooling_available",
    13: "no_heating_available",
    14: "low_request",
    15: "pause_timer",
    16: "different_mode",
    17: "load_shedding",
    18: "locked",
    19: "device_offline",
    20: "different_mode_than_central",
}

#: Returned for a code outside the documented table, so a newer firmware
#: never produces a per-code translation key [X fork ``OVERRIDE_REASON_UNKNOWN``].
OVERRIDE_REASON_UNKNOWN: Final = "unknown"


def override_reason(code: object) -> str:
    """Return the translation slug for an ``overrideReason`` code. [D].

    Non-numeric and out-of-range values give :data:`OVERRIDE_REASON_UNKNOWN`
    instead of raising (a firmware may add codes). Slug wording: LC-A.11-3.
    """
    number = _number(code)
    if number is None or number != int(number):
        return OVERRIDE_REASON_UNKNOWN
    return OVERRIDE_REASONS.get(int(number), OVERRIDE_REASON_UNKNOWN)


@dataclass(frozen=True, slots=True, kw_only=True)
class OverrideEntry:
    """One entry of the IRCv2 ``overrideEntries`` state [D IRCv2].

    ``start``/``end`` are seconds since 2009 [D — the document does not say
    UTC here, unlike the token and weather bases]; ``end`` is 0 while the
    override is still active. ``source`` is a display name, so redact it
    before it reaches a log or fixture. Conversion of the raw seconds goes
    through ``aioloxone.protocol.timebase`` (A.4).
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
    """Decode the ``overrideEntries`` state (a JSON list) tolerantly. [D, O].

    An empty list means no active override [D]. Anything that is not a JSON
    list of objects yields ``()`` — a platform must never crash on a state
    it does not understand (fork PC-16).
    """
    payload: object = raw
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except (TypeError, ValueError):
            return ()
    if not isinstance(payload, list):
        return ()
    entries: list[OverrideEntry] = []
    for item in payload:
        if not isinstance(item, Mapping):
            continue
        reason_code_number = _number(item.get("reason"))
        reason_code = int(reason_code_number) if reason_code_number is not None else None
        level = _number(item.get("level"))
        severity = _number(item.get("severity"))
        source = item.get("source")
        is_timer = item.get("isTimer")
        entries.append(
            OverrideEntry(
                start=int(_number(item.get("start")) or 0),
                end=int(_number(item.get("end")) or 0),
                reason=override_reason(reason_code),
                reason_code=reason_code,
                level=int(level) if level is not None else None,
                severity=int(severity) if severity is not None else None,
                source=source if isinstance(source, str) else None,
                is_timer=is_timer if isinstance(is_timer, bool) else None,
            )
        )
    return tuple(entries)


def override_command(mode_id: int | str, until: int | None = None, temp: float | None = None) -> str:
    """Build the IRCv2 ``override/{modeId}/[{until}]/[{temp}]`` command. [D].

    ``mode_id`` is an id from ``details.timerModes`` (a preset) or a packed
    custom temperature (:func:`packed_custom_temperature`). ``until`` is raw
    **seconds since 2009** [D] — convert an aware ``datetime`` with
    ``aioloxone.protocol.timebase.loxone_time_to_2009_epoch`` (A.4).
    ``temp`` only matters for a manual/preset target [D].

    This replaces the fork's ``override/{temp*2560+112}/{temp}`` [O fork
    ``climate.py:262``], which put a *temperature* in the documented
    ``{until}`` slot and interpolated a float, so ``21.5`` could reach the
    Miniserver as ``21.500000000000004``. Passing ``temp`` without ``until``
    fills the ``{until}`` slot with :data:`OVERRIDE_UNTIL_OPEN` [I] —
    LC-A.11-1 asks the hardware which form it actually wants.
    """
    segments = ["override", str(mode_id)]
    if temp is None:
        if until is not None:
            segments.append(str(until))
        return "/".join(segments)
    segments.append(str(until) if until is not None else OVERRIDE_UNTIL_OPEN)
    segments.append(format_temperature(temp))
    return "/".join(segments)


def stop_override_command() -> str:
    """``stopOverride`` — ends the running override timer, nothing else [D IRCv2]."""
    return "stopOverride"


def schedule_preset_commands(*, is_overridden: bool, operating_mode: OperatingMode | None) -> tuple[str, ...]:
    """Return the commands for the "back to the schedule" preset. [D, I].

    Keyword-only arguments: ``is_overridden`` alone decides the branch, and a
    bare positional would read as a coincidence.

    Ported decision, fork ``climate.py:357-383`` (PC-20/PC-32):
    ``stopOverride`` "Stops a currently running override timer" [D] and
    leaves the operating mode alone; ``setOperatingMode/0`` = "Automatic,
    heating and cooling allowed" [D] is the documented way back when nothing
    overrides. ``overrideReason`` also counts reasons that are not timers
    (1 = presence, 2 = window open), so what ``stopOverride`` does for those
    is unverified: LC-A.11-5 (fork ``F#32``). The not-overridden branch also
    lifts a heat-only/cool-only restriction (1/2) — a deliberate trade-off
    inherited from upstream, same entry.
    """
    if is_overridden and operating_mode is not None:
        return (stop_override_command(),)
    return (f"setOperatingMode/{int(OperatingMode.AUTO_HEAT_COOL)}",)


# ---------------------------------------------------------------------------
# Capabilities and the set-temperature plan
# ---------------------------------------------------------------------------


def capability_modes(bits: object, *, range_allowed: bool = True) -> tuple[ClimateMode, ...]:
    """Return the modes a controller offers for its capability bitmask. [D, X].

    [D IRCv2] defines the bits (heat, cool, shading, ventilation, …); only
    the heat and cool bits decide the offered climate modes here. The
    ordering and the "unknown input means everything" fallback are the
    fork's (``climate.py:204-222`` [X]). ``range_allowed`` gates
    :attr:`ClimateMode.HEAT_COOL`: a target *range* needs both heats and
    cooling and, with ``details.SingleComfortTemperature`` set, the control
    works on a single number instead [D].
    """
    number = _number(bits)
    value = 3 if number is None else int(number)
    modes = [ClimateMode.AUTO, ClimateMode.OFF]
    if value & CapabilityBits.ACTIVE_HEAT:
        modes.append(ClimateMode.HEAT)
    if value & CapabilityBits.ACTIVE_COOL:
        modes.append(ClimateMode.COOL)
    both = bool(value & CapabilityBits.ACTIVE_HEAT) and bool(value & CapabilityBits.ACTIVE_COOL)
    if range_allowed and both:
        modes.append(ClimateMode.HEAT_COOL)
    return tuple(modes)


@dataclass(frozen=True, slots=True, kw_only=True)
class ClimateTargetState:
    """What the controller currently reports, for :func:`set_temperature_plan`.

    Field names mirror the IRCv2 states so the caller can fill this straight
    from the push stream (missing state = ``None``, never a KeyError [O]).
    """

    operating_mode: OperatingMode | None = None
    active_state: ActiveState = field(default_factory=lambda: ActiveState(mode=None, custom=None))
    range_possible: bool = False
    comfort_temperature: float | None = None
    comfort_temperature_cool: float | None = None
    frost_protect_temperature: float | None = None
    heat_protect_temperature: float | None = None
    absent_min_offset: float | None = None
    absent_max_offset: float | None = None


def _single_target(target: float | None, target_low: float | None, target_high: float | None) -> float | None:
    if target is not None:
        return target
    if target_low is not None:
        return target_low
    return target_high


def set_temperature_plan(
    state: ClimateTargetState,
    target_low: float | None = None,
    target_high: float | None = None,
    target: float | None = None,
) -> tuple[str, ...]:
    """Build the IRCv2 commands for one "set the temperature" request. [D, X].

    The fork's ``plan_set_temperature`` (complexity 21, ``climate.py:224``)
    as small pure rules; ``target`` is the single-number form (Home
    Assistant's ``temperature``), ``target_low``/``target_high`` the range
    form. Which parameter arrives with which value decides the branch —
    the caller does not have to say which UI widget was used.

    * A manual situation (active mode Manual, a manual operating mode, or a
      dual mode whose hardware cannot do ranges [D IRCv2]) sets one number:
      ``setManualTemperature/{temp}``, or an ``override/…`` when the active
      value is a packed custom temperature.
    * A dual automatic/manual mode with range capability moves the comfort
      (``setComfortTemperature[Cool]``), the economy *offsets*
      (``setAbsentMin/MaxTemperature`` — they are offsets, not temperatures,
      hence the subtraction, floor 0.5 [X fork]) or the building-protection
      limits (``setecoplusmin/maxtemperature`` [R] — in the Config command
      table, not in the v17 IRCv2 list, LC-A.11-7).
    * Anything else temporarily adopts the comfort temperature with
      ``setComfortModeTemp/{absolute temperature}`` [D] — the fork's earlier
      offset form asked for e.g. 1 °C instead of 22 °C (upstream #530).

    A command whose value already matches the reported state is skipped
    [X fork]: redundant writes are noise on a Miniserver that answers every
    unknown command with ``Code 200`` [O].
    """
    active = state.active_state
    custom = active.custom
    is_custom = custom is not None
    is_manual = (
        active.mode is ActiveMode.MANUAL
        or state.operating_mode in (OperatingMode.MANUAL_HEAT, OperatingMode.MANUAL_COOL)
        or (state.operating_mode is OperatingMode.MANUAL_HEAT_COOL and not state.range_possible)
    )
    if is_custom or is_manual:
        single = _single_target(target, target_low, target_high)
        if single is None:
            return ()
        if custom is not None:
            return (
                override_command(
                    packed_custom_temperature(single, heating=custom.heating_allowed, cooling=custom.cooling_allowed),
                    temp=single,
                ),
            )
        return (f"setManualTemperature/{format_temperature(single)}",)

    if state.range_possible and state.operating_mode in (OperatingMode.AUTO_HEAT_COOL, OperatingMode.MANUAL_HEAT_COOL):
        commands: list[str] = []
        if target_high is not None and state.comfort_temperature_cool is not None:
            commands.extend(_cool_target_commands(state, target_high))
        if target_low is not None and state.comfort_temperature is not None:
            commands.extend(_heat_target_commands(state, target_low))
        return tuple(commands)

    single = _single_target(target, target_low, target_high)
    if single is None:
        return ()
    return (f"setComfortModeTemp/{format_temperature(single)}",)


def _cool_target_commands(state: ClimateTargetState, target_high: float) -> tuple[str, ...]:
    """High (cooling) side of a range target, per active mode. [D] plus [R] for Eco+."""
    comfort_cool = state.comfort_temperature_cool
    if comfort_cool is None:  # pragma: no cover - caller guards, kept for direct use
        return ()
    match state.active_state.mode:
        case ActiveMode.ECONOMY:
            word = "setAbsentMaxTemperature"
            value = max(target_high - comfort_cool, TEMPERATURE_STEP)
            current = state.absent_max_offset
        case ActiveMode.COMFORT:
            word, value, current = "setComfortTemperatureCool", target_high, comfort_cool
        case ActiveMode.BUILDING_PROTECT:
            word, value, current = "setecoplusmaxtemperature", target_high, state.heat_protect_temperature
        case _:
            return ()
    if current is not None and value == current:
        return ()
    return (f"{word}/{format_temperature(value)}",)


def _heat_target_commands(state: ClimateTargetState, target_low: float) -> tuple[str, ...]:
    """Low (heating) side of a range target, per active mode. [D] plus [R] for Eco+.

    PC-02 [X fork]: the building-protection low target compares against
    ``frostProtectTemperature`` — the fork first compared against the
    cooling comfort temperature, a name only bound in the cool branch, and
    raised ``NameError``.
    """
    comfort_heat = state.comfort_temperature
    if comfort_heat is None:  # pragma: no cover - caller guards, kept for direct use
        return ()
    match state.active_state.mode:
        case ActiveMode.ECONOMY:
            word = "setAbsentMinTemperature"
            value = max(comfort_heat - target_low, TEMPERATURE_STEP)
            current = state.absent_min_offset
        case ActiveMode.COMFORT:
            word, value, current = "setComfortTemperature", target_low, comfort_heat
        case ActiveMode.BUILDING_PROTECT:
            word, value, current = "setecoplusmintemperature", target_low, state.frost_protect_temperature
        case _:
            return ()
    if current is not None and value == current:
        return ()
    return (f"{word}/{format_temperature(value)}",)


def step_temperature_command(delta: float) -> str:
    """Build ``increasetemperature/{amount}`` or ``decreasetemperature/{amount}``. [D].

    Both commands are documented for IRCv2 since the fork stopped: "when no
    amount is given default: 0.5 is used" [D], and 0.5 is also what the
    ``setComfortModeTemp`` recipe steps by, so :data:`TEMPERATURE_STEP` is
    the natural unit. A zero delta sends nothing (``""``): an empty command
    word is a wiring bug, so the caller decides what "no change" means.
    """
    if delta == 0:
        return ""
    amount = abs(delta)
    word = "increasetemperature" if delta > 0 else "decreasetemperature"
    return f"{word}/{format_temperature(amount)}"


def temperature_unit(lox_format: str | None, ms_info: MsInfo | None) -> TemperatureUnit:
    """Return the unit to show for a control's temperatures — one library rule.

    Argument-order adapter over
    :func:`aioloxone.structure.units.temperature_unit` (A.8), which owns the
    rule: whole whitespace-separated unit tokens in the format decide
    (``%.1f°F`` is Fahrenheit, ``%.1f°C Fußboden`` is Celsius), and
    ``%.1f°``/``%.1f``/an empty or missing format fall back to
    ``msInfo.tempUnit`` (0 = °C, 1 = °F) [D Structure File v17 msInfo].
    Never ``"F" in fmt`` — upstream ``e9f0c71`` read every label with a
    capital F as Fahrenheit (PC-23).
    """
    return _structure_temperature_unit(ms_info, lox_format)


# ---------------------------------------------------------------------------
# AcControl
# ---------------------------------------------------------------------------


class AcControlMode(IntEnum):
    """``states.mode`` of an ``AcControl``: the numbers are documented, the names are not.

    [D AcControl] says "Active mode (1-5)" and names none of them. The
    reading below (auto, heat, cool, dry, fan) is the fork's
    (``climate.py:1048-1069`` and ``:1180-1195``) [X] and decides what a user
    is told the unit is doing. Unverified: LC-A.11-2.
    """

    AUTO = 1
    HEAT = 2
    COOL = 3
    DRY = 4
    FAN = 5


#: [X fork, I] AcControl mode → what the unit is doing / is set to (LC-A.11-2).
AC_MODE_TO_ACTION: Mapping[AcControlMode, ClimateAction] = {
    AcControlMode.HEAT: ClimateAction.HEATING,
    AcControlMode.COOL: ClimateAction.COOLING,
    AcControlMode.DRY: ClimateAction.DRYING,
    AcControlMode.FAN: ClimateAction.FAN,
}
AC_MODE_TO_CLIMATE: Mapping[AcControlMode, ClimateMode] = {
    AcControlMode.HEAT: ClimateMode.HEAT,
    AcControlMode.COOL: ClimateMode.COOL,
    AcControlMode.DRY: ClimateMode.DRY,
    AcControlMode.FAN: ClimateMode.FAN_ONLY,
}


def _ac_mode(mode: object) -> AcControlMode | None:
    """Return the :class:`AcControlMode` for a raw state value, ``None`` when unusable."""
    number = _number(mode)
    if number is None:
        return None
    for member in AcControlMode:
        if number == int(member):
            return member
    return None


def ac_action(status: object, mode: object) -> ClimateAction:
    """Return what an AcControl is doing, from ``status`` and ``mode``. [X, I].

    The v17 section documents ``status`` as the on/off state and ``mode`` as
    "Active mode (1-5)" **without naming the modes** [D]; the numbering used
    here (1 auto, 2 heat, 3 cool, 4 dry, 5 fan) is the fork's reading
    (``climate.py:1048-1069``) and is what B.9 shows as "heating"/"cooling".
    Unverified: LC-A.11-2. A unit that is off reports :attr:`ClimateAction.IDLE`
    whatever the mode says, and the auto mode has no single action.
    """
    if not _number(status):
        return ClimateAction.IDLE
    resolved = _ac_mode(mode)
    if resolved is None:
        return ClimateAction.IDLE
    return AC_MODE_TO_ACTION.get(resolved, ClimateAction.IDLE)


def ac_climate_mode(status: object, mode: object) -> ClimateMode:
    """Return the mode an AcControl is set to, from ``status`` and ``mode``. [X, I].

    Same numbering caveat as :func:`ac_action` (LC-A.11-2); power off is
    :attr:`ClimateMode.OFF` [D ``status`` is the power state].
    """
    if not _number(status):
        return ClimateMode.OFF
    resolved = _ac_mode(mode)
    if resolved is None:
        return ClimateMode.AUTO
    return AC_MODE_TO_CLIMATE.get(resolved, ClimateMode.AUTO)


# ---------------------------------------------------------------------------
# Ventilation — redesigned from v17, not ported (see the decision document)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class NamedMode:
    """An ``{id, name}`` entry of a Loxone mode list [D].

    Used by ``details.modes`` (Ventilation), ``details.timerModes``
    (IRCv2), ``states.operatingmodes``/``fanspeeds``/``airflows``
    (AcControl) and the Ventilation ``timerProfiles[].modes`` ids.
    """

    id: int | str
    name: str


def parse_named_modes(raw: object) -> tuple[NamedMode, ...]:
    """Parse a Loxone ``{id, name}`` list tolerantly. [D, O].

    Accepts the list itself, a JSON string (the shape the fork's fixture
    uses for AcControl ``fanspeeds``/``airflows`` [O]) or ``None``, and
    drops entries that are not objects with a name (fork PC-16: a malformed
    list must not break a platform).
    """
    payload: object = raw
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except (TypeError, ValueError):
            return ()
    if not isinstance(payload, list):
        return ()
    modes: list[NamedMode] = []
    for item in payload:
        if not isinstance(item, Mapping):
            continue
        name = item.get("name")
        if not isinstance(name, str):
            continue
        identifier = item.get("id")
        if isinstance(identifier, bool) or not isinstance(identifier, int | str):
            continue
        modes.append(NamedMode(id=identifier, name=name))
    return tuple(modes)


def named_mode_name(modes: Iterable[NamedMode], identifier: object) -> str | None:
    """Return the display name for a mode id, or ``None`` when it is unknown."""
    for mode in modes:
        if mode.id == identifier:
            return mode.name
    return None


def named_mode_id(modes: Iterable[NamedMode], name: str) -> int | str | None:
    """Return the id to send for a display name, or ``None`` when it is unknown."""
    for mode in modes:
        if mode.name == name:
            return mode.id
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class VentilationPreset:
    """One ``details.timerProfiles`` entry — the user-facing preset [D Ventilation].

    ``index`` is the ``timerProfileIdx`` argument of ``setTimer`` [D].
    ``speed_changeable`` is False when the profile does not allow a speed
    change, and then a caller must not send a speed (:func:`ventilation_timer_command`
    refuses one too). ``mode_ids`` are ids of ``details.modes`` and
    ``default_mode`` the per-profile default [D].
    """

    index: int
    name: str
    interval_seconds: int
    speed_percent: int | None
    speed_changeable: bool
    mode_ids: tuple[int, ...]
    default_mode: int | None
    use_case: str


def ventilation_presets(details: Mapping[str, Any]) -> tuple[VentilationPreset, ...]:
    """Return the presets of a Ventilation control — its ``timerProfiles``. [D].

    The fork's ``Low/Medium/High/Auto/Away`` table is fiction, removed
    (*CONFIRMED NEGATIVE 2026-09-13*); the real presets are these profiles,
    and a UI adds one "Automatic" entry that sends
    :func:`ventilation_auto_command` (``docs/decisions/A.11-ventilation-model.md``).
    """
    profiles = details.get("timerProfiles")
    if not isinstance(profiles, list):
        return ()
    presets: list[VentilationPreset] = []
    for index, profile in enumerate(profiles):
        if not isinstance(profile, Mapping):
            continue
        name = profile.get("name")
        if not isinstance(name, str):
            continue
        interval = _number(profile.get("interval"))
        speed = profile.get("speed")
        speed_value: float | None = None
        speed_enabled = False
        if isinstance(speed, Mapping):
            speed_value = _number(speed.get("value"))
            speed_enabled = bool(speed.get("enabled"))
        raw_modes = profile.get("modes")
        mode_ids: list[int] = []
        if isinstance(raw_modes, list):
            mode_ids = [int(value) for value in raw_modes if _number(value) is not None]
        default_mode = _number(profile.get("defaultMode"))
        use_case = profile.get("useCase")
        presets.append(
            VentilationPreset(
                index=index,
                name=name,
                interval_seconds=int(interval) if interval is not None else 0,
                speed_percent=(int(_clamp(speed_value, 0, VENTILATION_SPEED_MAX)) if speed_value is not None else None),
                speed_changeable=speed_enabled,
                mode_ids=tuple(mode_ids),
                default_mode=int(default_mode) if default_mode is not None else None,
                use_case=use_case if isinstance(use_case, str) else "",
            )
        )
    return tuple(presets)


def ventilation_modes(details: Mapping[str, Any]) -> tuple[NamedMode, ...]:
    """Return the project-defined airflow modes of a Ventilation control [D]."""
    return parse_named_modes(details.get("modes"))


def ventilation_mode_name(details: Mapping[str, Any], identifier: object) -> str | None:
    """Name of an airflow mode from this control's own ``details.modes`` [D]."""
    return named_mode_name(ventilation_modes(details), identifier)


def ventilation_timer_command(interval_seconds: int, speed_percent: int, mode_id: int | str, profile_index: int) -> str:
    """Build ``setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}``. [D].

    ``interval_seconds`` is how long the override runs, ``speed_percent``
    0-100, ``mode_id`` an id from ``details.modes`` (resolve it with
    :func:`ventilation_mode_name`/`named_mode_id`, never a hardcoded
    number) and ``profile_index`` the index into ``timerProfiles`` or ``-1``
    for a manual timer [D].

    This is the *only* documented way to set a Ventilation speed: it is a
    self-reverting override, and the block returns to automatic on its own
    (*CONFIRMED NEGATIVE 2026-09-13* for the fork's ``setMode`` presets and
    their persistent-speed assumption [O]; LC-A.11-6 confirms the write
    path against the owner's block).
    """
    if interval_seconds < 0:
        msg = f"ventilation interval must not be negative, got {interval_seconds}"
        raise ValueError(msg)
    if not 0 <= speed_percent <= VENTILATION_SPEED_MAX:
        msg = f"ventilation speed must be 0-{VENTILATION_SPEED_MAX}, got {speed_percent}"
        raise ValueError(msg)
    if profile_index < VENTILATION_MANUAL_PROFILE:
        msg = f"ventilation profile index must be -1 (manual) or a profile index, got {profile_index}"
        raise ValueError(msg)
    return f"setTimer/{interval_seconds}/{speed_percent}/{mode_id}/{profile_index}"


def ventilation_auto_command() -> str:
    """Build ``setTimer/0``: stop any running timer, back to automatic [D]."""
    return "setTimer/0"


def _enum_or_int(enum_type: type[IntEnum], raw: object) -> IntEnum | int | None:
    """Return the enum member for a code, the int when it is unknown, ``None`` when not a number."""
    number = _number(raw)
    if number is None:
        return None
    try:
        return enum_type(int(number))
    except ValueError:
        return int(number)


def ventilation_speed(raw: object) -> int | None:
    """Return the ``speed`` state as a whole percentage, or ``None``. [D, X].

    [D] says ``speed`` is a value in %; it sets no bounds and NaN appears in
    the wild, so a non-numeric value is "unknown", not 0 (fork PC-30 [X]).
    """
    number = _number(raw)
    if number is None or math.isnan(number):
        return None
    return int(_clamp(round(number), 0, VENTILATION_SPEED_MAX))


# ---------------------------------------------------------------------------
# Typed states/details
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceRef:
    """One entry of an IRCv2 ``details.sources`` array [D IRCv2 sources]."""

    name: str
    uuid: str


def _parse_sources(raw: object) -> tuple[SourceRef, ...]:
    """Parse the ``sources`` array (objects with ``name`` and ``uuid``) tolerantly. [D]."""
    if not isinstance(raw, list):
        return ()
    sources: list[SourceRef] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        name = item.get("name")
        uuid = item.get("uuid")
        if isinstance(name, str) and isinstance(uuid, str):
            sources.append(SourceRef(name=name, uuid=uuid))
    return tuple(sources)


def _list_state(control: Control, name: str) -> tuple[str, ...]:
    """Read a state whose structure value is a JSON *list* (A.8 keeps it in ``raw``) [O].

    ``states`` only carries string values, so a list-valued state — the v1
    room controller's ``temperatures`` array of uuids [D] — is reachable only
    through :attr:`Control.raw`.
    """
    raw_states = control.raw.get("states")
    if not isinstance(raw_states, Mapping):
        return ()
    value = raw_states.get(name)
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, str))


def _camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in rest)


def _build[T](cls: type[T], mapping: Mapping[str, str]) -> T:
    """Instantiate an all-optional states dataclass from a state-uuid mapping.

    A state a structure variant does not have is ``None``, never a
    ``KeyError`` [O, fork PC-10/PC-16].
    """
    wire: Any = cls
    return cls(**{f.name: mapping.get(_camel(f.name)) for f in fields(wire)})


def _json_lists(control: Control, *names: str) -> Mapping[str, str]:
    """State entries whose value is inline JSON text rather than a uuid [O].

    ``states`` values are normally state uuids, but a few climate controls
    carry the JSON array itself in the structure file (AcControl
    ``fanspeeds``/``airflows``/``operatingmodes`` in the fork's fixture
    [O]). A.8 keeps such values in :attr:`Control.states` — they are
    strings — so the caller can feed them to :func:`parse_named_modes`.
    """
    found: dict[str, str] = {}
    for name in names:
        value = control.states.get(name)
        if isinstance(value, str) and not _looks_like_uuid(value):
            found[name] = value
    return found


#: [D] Loxone spells a uuid as 32 hex digits, grouped 8-4-4-16.
_UUID_HEX_DIGITS: Final = 32


def _looks_like_uuid(value: str) -> bool:
    """Return whether a value has the 8-4-4-16 uuid shape Loxone uses [D]."""
    if "-" not in value:
        return False
    compact = value.replace("-", "")
    if len(compact) != _UUID_HEX_DIGITS:
        return False
    return all(character in "0123456789abcdefABCDEF" for character in compact)


@dataclass(frozen=True, slots=True, kw_only=True)
class IRoomControllerV2States:
    """State uuids of an ``IRoomControllerV2`` [D IRCv2]; every one optional [O].

    ``override_entries``/``sources``-style list states stay in
    :attr:`Control.raw` when the file carries them inline [O]; the ones
    listed here are the documented single-value states.
    """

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
    """``details`` of an ``IRoomControllerV2`` [D IRCv2]."""

    format: str | None = None
    timer_modes: tuple[NamedMode, ...] = ()
    connected_inputs: int | None = None
    possible_capabilities: CapabilityBits | None = None
    single_comfort_temperature: bool = False
    linked_ac_controls: tuple[str, ...] = ()
    linked_fancoils: tuple[Mapping[str, Any], ...] = ()
    sources: tuple[SourceRef, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class IRoomControllerStates:
    """State uuids of the legacy ``IRoomController`` [D Intelligent Room Controller].

    ``temperatures`` is a *list* of state uuids [D] and therefore stays in
    :attr:`Control.raw` (A.8 keeps list-valued states there); use
    :meth:`IRoomController.temperature_uuids`.
    """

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
    """``details`` of the legacy ``IRoomController`` [D]; heating/cooling periods may be absent [D]."""

    restricted_to_mode: int | None = None
    heat_period_start: int | None = None
    heat_period_end: int | None = None
    cool_period_start: int | None = None
    cool_period_end: int | None = None
    temperature_ids: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class ClimateControllerStates:
    """State uuids of a ``ClimateController`` [D ClimateController]."""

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
    """``details`` of a ``ClimateController`` [D]; ``controls`` is a list state, so it stays in ``raw``."""

    capabilities: int | None = None
    connected_parameters: int | None = None
    connected_inputs: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ClimateControllerUSStates:
    """State uuids of a ``ClimateControllerUS`` (HVAC Controller) [D ClimateControllerUS]."""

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
    """``details`` of a ``ClimateControllerUS`` [D]."""

    capabilities: int | None = None
    type: int | None = None
    ctype: int | None = None
    connected_outputs: int | None = None
    connected_inputs: int | None = None
    connected_parameters: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AcControlStates:
    """State uuids of an ``AcControl`` [D AcControl].

    ``operatingmodes``, ``fanspeeds`` and ``airflows`` are JSON-array
    states [D]: either their value arrives on the stream (the usual shape)
    or the structure file carries the text inline (fork fixture [O]) —
    :meth:`AcControl.inline_mode_lists` returns the latter.
    """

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
    """``details`` of an ``AcControl`` [D]."""

    type: str | None = None
    modes: tuple[NamedMode, ...] = ()
    airflow: tuple[NamedMode, ...] = ()
    fanspeed: tuple[NamedMode, ...] = ()
    connected_inputs: int | None = None
    connected_parameters: int | None = None
    external_controlled: bool = False
    uuid_external: str | None = None
    uuid_climate: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class VentilationStates:
    """State uuids of a ``Ventilation`` block [D Ventilation]."""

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
    """``details`` of a ``Ventilation`` block [D].

    ``has_indoor_humidity`` keeps Loxone's own misspelling of the key
    (``hasIndorHumidity`` in the document) [D]; a project that spells it
    correctly is read into the same field.
    """

    has_presence: bool = False
    has_absence_min: bool = False
    has_absence_max: bool = False
    has_presence_min: bool = False
    has_presence_max: bool = False
    has_humidity_max: bool = False
    has_indoor_humidity: bool = False
    type: int | None = None
    modes: tuple[NamedMode, ...] = ()
    timer_profiles: tuple[VentilationPreset, ...] = ()


# ---------------------------------------------------------------------------
# The controls
# ---------------------------------------------------------------------------


class IRoomControllerV2(Control):
    """Intelligent Room Controller v2: the deepest climate control [D IRCv2].

    Read side: decode ``activeMode`` with :func:`active_state_from_raw`,
    ``operatingMode`` with :class:`OperatingMode`, ``overrideReason`` with
    :func:`override_reason`, and offer :func:`capability_modes` as the mode
    list. Write side: every documented command builder below; B.9 turns them
    into a climate entity, B.18 the comfort/eco numbers.
    """

    loxone_type: ClassVar[str] = "IRoomControllerV2"

    @property
    def typed_states(self) -> IRoomControllerV2States:
        """Documented state uuids; a missing optional state is ``None`` [O]."""
        return _build(IRoomControllerV2States, self.states)

    @property
    def typed_details(self) -> IRoomControllerV2Details:
        """Format, timer modes, capability mask and the linked AC references [D]."""
        details = self.details
        capabilities = _number(details.get("possibleCapabilities"))
        single = details.get("SingleComfortTemperature")
        if single is None:
            single = details.get("singleComfortTemperature")  # [O] both spellings appear
        sources = details.get("sources")
        linked_ac = details.get("linkedAcControls")
        linked_fancoils = details.get("linkedFancoils")
        connected = _number(details.get("connectedInputs"))
        return IRoomControllerV2Details(
            format=_text_or_none(details.get("format")),
            timer_modes=parse_named_modes(details.get("timerModes")),
            connected_inputs=int(connected) if connected is not None else None,
            possible_capabilities=CapabilityBits(int(capabilities)) if capabilities is not None else None,
            single_comfort_temperature=bool(single),
            linked_ac_controls=tuple(item for item in linked_ac if isinstance(item, str))
            if isinstance(linked_ac, list)
            else (),
            linked_fancoils=tuple(item for item in linked_fancoils if isinstance(item, Mapping))
            if isinstance(linked_fancoils, list)
            else (),
            sources=_parse_sources(sources),
        )

    @property
    def range_possible(self) -> bool:
        """True when both active heating and active cooling are possible [D bits]."""
        capabilities = self.typed_details.possible_capabilities
        if capabilities is None:
            return False
        return bool(capabilities & CapabilityBits.ACTIVE_HEAT) and bool(capabilities & CapabilityBits.ACTIVE_COOL)

    def temperature_unit(self, ms_info: MsInfo | None = None) -> TemperatureUnit:
        """Return this controller's unit: ``details.format``, else the Miniserver's [D]."""
        return temperature_unit(self.typed_details.format, ms_info)

    def override_command(self, mode_id: int | str, until: int | None = None, temp: float | None = None) -> str:
        """Build this controller's ``override/…`` — see :func:`override_command` [D]."""
        return override_command(mode_id, until, temp)

    def command_stop_override(self) -> str:
        """``stopOverride`` [D]."""
        return stop_override_command()

    def command_set_operating_mode(self, mode: OperatingMode | int) -> str:
        """``setOperatingMode/{opMode}`` [D]; ``-1``…``5`` only.

        Raises ``ValueError`` for a code the document does not list: the
        Miniserver answers ``Code 200`` with ``"0"`` to an unknown command
        anyway [O], so a bad code must not look like a success.
        """
        code = int(mode)
        if code not in {int(member) for member in OperatingMode}:
            msg = f"operating mode must be -1..5, got {code}"
            raise ValueError(msg)
        return f"setOperatingMode/{code}"

    def command_manual_temperature(self, temperature: float) -> str:
        """``setManualTemperature/{temp}`` [D]."""
        return f"setManualTemperature/{format_temperature(temperature)}"

    def command_comfort_temperature(self, temperature: float) -> str:
        """``setComfortTemperature/{temp}`` [D]."""
        return f"setComfortTemperature/{format_temperature(temperature)}"

    def command_comfort_temperature_cool(self, temperature: float) -> str:
        """``setComfortTemperatureCool/{temp}`` [D, since Miniserver 12.1]."""
        return f"setComfortTemperatureCool/{format_temperature(temperature)}"

    def command_comfort_tolerance(self, tolerance: float) -> str:
        """``setComfortTolerance/{tolerance}`` [D, since 15.1; "Min = 0.5, max = 3.0"]."""
        if not COMFORT_TOLERANCE_MIN <= tolerance <= COMFORT_TOLERANCE_MAX:
            msg = f"comfort tolerance must be {COMFORT_TOLERANCE_MIN}..{COMFORT_TOLERANCE_MAX}, got {tolerance}"
            raise ValueError(msg)
        return f"setComfortTolerance/{format_temperature(tolerance)}"

    def command_absent_min_temperature(self, offset: float) -> str:
        """``setAbsentMinTemperature/{offset}`` — an *offset*, not a temperature [D]."""
        return f"setAbsentMinTemperature/{format_temperature(offset)}"

    def command_absent_max_temperature(self, offset: float) -> str:
        """``setAbsentMaxTemperature/{offset}`` — an *offset*, not a temperature [D]."""
        return f"setAbsentMaxTemperature/{format_temperature(offset)}"

    def command_comfort_mode_temp(self, temperature: float) -> str:
        """``setComfortModeTemp/{temp}`` — absolute, resets after the comfort window [D]."""
        return f"setComfortModeTemp/{format_temperature(temperature)}"

    def command_eco_plus_min_temperature(self, temperature: float) -> str:
        """``setecoplusmintemperature/{temp}`` [R] (Config command table; LC-A.11-7)."""
        return f"setecoplusmintemperature/{format_temperature(temperature)}"

    def command_eco_plus_max_temperature(self, temperature: float) -> str:
        """``setecoplusmaxtemperature/{temp}`` [R] (Config command table; LC-A.11-7)."""
        return f"setecoplusmaxtemperature/{format_temperature(temperature)}"

    def command_step_temperature(self, delta: float) -> str:
        """``increase/decreasetemperature/{amount}`` [D, the fork lacked both]."""
        return step_temperature_command(delta)

    def command_set_fan(self, mode: int | str) -> str:
        """``setFan/{mode}`` — fan speed to the linked AC unit [D, since 16.2]."""
        return f"setFan/{mode}"

    def command_set_air_dir(self, mode: int | str) -> str:
        """``setAirDir/{mode}`` — airflow to the linked AC unit [D, since 16.2]."""
        return f"setAirDir/{mode}"

    def command_heating_boundary(self, temperature: float) -> str:
        """``setHeatingBoundary/{temp}`` [D]."""
        return f"setHeatingBoundary/{format_temperature(temperature)}"

    def command_cooling_boundary(self, temperature: float) -> str:
        """``setCoolingBoundary/{temp}`` [D]."""
        return f"setCoolingBoundary/{format_temperature(temperature)}"

    def command_shading_temperature_heat(self, temperature: float) -> str:
        """``setshadingtemperatureheat/{temp}`` [D, since 12.1]."""
        return f"setshadingtemperatureheat/{format_temperature(temperature)}"

    def command_shading_temperature_cool(self, temperature: float) -> str:
        """``setshadingtemperaturecool/{temp}`` [D, since 12.1]."""
        return f"setshadingtemperaturecool/{format_temperature(temperature)}"

    def command_activate_presence_schedule(self) -> str:
        """``activatePresenceSchedule`` [D, since 12.0]."""
        return "activatePresenceSchedule"

    def command_schedule_preset(self, *, is_overridden: bool, operating_mode: OperatingMode | None) -> tuple[str, ...]:
        """Return the "back to the schedule" commands — see :func:`schedule_preset_commands` [D, I]."""
        return schedule_preset_commands(is_overridden=is_overridden, operating_mode=operating_mode)

    def command_set_temperature_plan(
        self,
        state: ClimateTargetState,
        target_low: float | None = None,
        target_high: float | None = None,
        target: float | None = None,
    ) -> tuple[str, ...]:
        """Build the commands for one target-temperature request — :func:`set_temperature_plan` [D, X]."""
        return set_temperature_plan(state, target_low=target_low, target_high=target_high, target=target)

    def decode(self, state_name: str, raw: object) -> object | None:
        """Decode one pushed IRCv2 state value, ``None`` when it is unusable.

        Only the states with a documented encoding are decoded
        (``activeMode``, ``operatingMode``, ``overrideReason``,
        ``capabilities``); plain numbers pass through untouched so the
        caller sees the wire value.
        """
        match state_name:
            case "activeMode":
                number = _number(raw)
                return None if number is None else active_state_from_raw(number)
            case "operatingMode" | "currentMode":
                return OperatingMode.from_code(raw)
            case "overrideReason":
                return override_reason(raw)
            case "capabilities" | "possibleCapabilities":
                number = _number(raw)
                return None if number is None else CapabilityBits(int(number))
            case "openWindow":
                number = _number(raw)
                return None if number is None else bool(number)
        return raw


class IRoomController(Control):
    """Legacy Intelligent Room Controller [D Intelligent Room Controller].

    Its ``mode``/``serviceMode`` tables are documented; the *argument
    syntax* of its commands is not, so every builder here is [I] behind
    :meth:`command_mode` and friends — LC-A.11-4 (fork ``F#4``). The
    ``settemp/<id>/<value>`` form has at least [R] backing: Loxone Config
    carries the literal strings ``settemp/0/`` … ``settemp/7/``.
    """

    loxone_type: ClassVar[str] = "IRoomController"

    #: [D] ``serviceMode`` 1 = "heating and cooling off": the v1 controller
    #: has no off *mode*, so a UI's "off" is this service mode (fork
    #: ``climate.py:159``, upstream #530).
    SERVICE_OFF: ClassVar[int] = 1
    #: [D] ``serviceMode`` 0 = normal operation.
    SERVICE_NORMAL: ClassVar[int] = 0
    #: [D ``details.restrictedToMode``] 1 = cooling only, 2 = heating only.
    RESTRICTED_COOLING_ONLY: ClassVar[int] = 1
    RESTRICTED_HEATING_ONLY: ClassVar[int] = 2
    #: [D] modes that cool: 2, 4 and 6 — they use ``currCoolTempIx``.
    COOLING_MODES: ClassVar[frozenset[int]] = frozenset({2, 4, 6})

    #: [D Intelligent Room Controller] ``mode`` → the mode a UI shows. 1 and 2
    #: ("automatic, currently heating/cooling") read as automatic; unknown codes
    #: read ``OFF`` [X fork PC-26].
    MODE_TO_CLIMATE: ClassVar[Mapping[int, ClimateMode]] = {
        0: ClimateMode.AUTO,
        1: ClimateMode.AUTO,
        2: ClimateMode.AUTO,
        3: ClimateMode.HEAT,
        4: ClimateMode.COOL,
        5: ClimateMode.HEAT,
        6: ClimateMode.COOL,
    }

    @property
    def typed_states(self) -> IRoomControllerStates:
        """Documented state uuids; missing optional states are ``None`` [O]."""
        return _build(IRoomControllerStates, self.states)

    @property
    def typed_details(self) -> IRoomControllerDetails:
        """``restrictedToMode`` and the custom heating/cooling periods [D]."""
        details = self.details
        temperatures = details.get("temperatures")
        temperature_ids: list[int] = []
        if isinstance(temperatures, list):
            for entry in temperatures:
                if isinstance(entry, Mapping):
                    number = _number(entry.get("id"))
                    if number is not None:
                        temperature_ids.append(int(number))
        return IRoomControllerDetails(
            restricted_to_mode=_int_or_none(details.get("restrictedToMode")),
            heat_period_start=_int_or_none(details.get("heatPeriodStart")),
            heat_period_end=_int_or_none(details.get("heatPeriodEnd")),
            cool_period_start=_int_or_none(details.get("coolPeriodStart")),
            cool_period_end=_int_or_none(details.get("coolPeriodEnd")),
            temperature_ids=tuple(temperature_ids),
        )

    def temperature_uuids(self) -> tuple[str, ...]:
        """Return the ``states.temperatures`` uuid list (a list state, so not in ``typed_states``) [D, O]."""
        return _list_state(self, "temperatures")

    def climate_mode(self, mode: object, service_mode: object) -> ClimateMode:
        """Return the mode a v1 controller reports, service mode folded in. [D, X].

        Service mode 1 wins over any mode ("heating and cooling off" [D]);
        unknown codes are ``OFF`` rather than an exception [X fork PC-26].
        The 0-6 table is the Structure File's; the fork's pre-0.11 guess
        (0 auto, 1 heat, 2 cool, 3 heat/cool, 4 off) sent ``setMode/4`` —
        automatic *cooling* — for off (upstream #530).
        """
        if _int_or_none(service_mode) == self.SERVICE_OFF:
            return ClimateMode.OFF
        code = _int_or_none(mode)
        if code is None:
            return ClimateMode.OFF
        return self.MODE_TO_CLIMATE.get(code, ClimateMode.OFF)

    def climate_modes(self) -> tuple[ClimateMode, ...]:
        """Modes to offer, limited by ``details.restrictedToMode`` [D]."""
        restricted = self.typed_details.restricted_to_mode
        modes = [ClimateMode.OFF, ClimateMode.AUTO]
        if restricted != self.RESTRICTED_HEATING_ONLY:
            modes.append(ClimateMode.COOL)
        if restricted != self.RESTRICTED_COOLING_ONLY:
            modes.append(ClimateMode.HEAT)
        return tuple(modes)

    def command_mode(self, mode: LegacyRoomMode | int) -> str:
        """``mode/{0-6}`` [D name, I syntax — LC-A.11-4].

        1 and 2 are not selectable [D]; the selectable codes are 0, 3, 4, 5
        and 6.
        """
        return f"mode/{int(mode)}"

    def command_for_mode(self, mode: ClimateMode) -> str:
        """Return the command word that puts a v1 controller into ``mode``. [D, I].

        ``OFF`` is the service mode, not a mode; ``AUTO``/``HEAT``/``COOL``
        map to 0/3/4. A cooling-period-dependent "automatic (currently
        heating)" is chosen by the Miniserver itself [D].
        """
        match mode:
            case ClimateMode.OFF:
                return self.command_service(self.SERVICE_OFF)
            case ClimateMode.AUTO:
                return self.command_mode(LegacyRoomMode.AUTOMATIC)
            case ClimateMode.HEAT:
                return self.command_mode(LegacyRoomMode.AUTOMATIC_HEAT)
            case ClimateMode.COOL:
                return self.command_mode(LegacyRoomMode.AUTOMATIC_COOL)
        return self.command_mode(LegacyRoomMode.AUTOMATIC)

    def command_service(self, service_mode: int) -> str:
        """``service/{0-4}`` [D name, I syntax — LC-A.11-4]."""
        return f"service/{service_mode}"

    def command_start_timer(self, temperature_id: int, seconds: int) -> str:
        """``starttimer/{temperature id}/{remaining seconds}`` [D name, I syntax]."""
        return f"starttimer/{temperature_id}/{seconds}"

    def command_stop_timer(self) -> str:
        """``stoptimer`` [D name, I syntax]."""
        return "stoptimer"

    def command_set_temperature(self, temperature_id: int, temperature: float) -> str:
        """``settemp/{id}/{value}`` [D name, R arg form, I — LC-A.11-4]."""
        return f"settemp/{temperature_id}/{format_temperature(temperature)}"

    def temperature_id_for(self, mode: object, heat_index: object, cool_index: object) -> int | None:
        """Which temperature index is live: the cooling one in modes 2/4/6 [D]."""
        code = _int_or_none(mode)
        if code in self.COOLING_MODES:
            cool = _int_or_none(cool_index)
            if cool is not None:
                return cool
        return _int_or_none(heat_index)


class ClimateController(Control):
    """ClimateController (central heating/cooling source) [D ClimateController]."""

    loxone_type: ClassVar[str] = "ClimateController"

    @property
    def typed_states(self) -> ClimateControllerStates:
        """Documented state uuids; missing optional states are ``None`` [O]."""
        return _build(ClimateControllerStates, self.states)

    @property
    def typed_details(self) -> ClimateControllerDetails:
        """Capability and connected-input/parameter masks [D]."""
        details = self.details
        return ClimateControllerDetails(
            capabilities=_int_or_none(details.get("capabilities")),
            connected_parameters=_int_or_none(details.get("connectedParameters")),
            connected_inputs=_int_or_none(details.get("connectedInputs")),
        )

    def command_auto_mode(self, mode: int) -> str:
        """``autoMode/{mode}``: -1 off, 0 heat+cool, 1 heat, 2 cool [D]."""
        if mode not in (-1, 0, 1, 2):
            msg = f"autoMode must be -1, 0, 1 or 2, got {mode}"
            raise ValueError(msg)
        return f"autoMode/{mode}"

    def command_service_mode(self, active: int) -> str:
        """``setServiceMode/{active}`` — see ``states.serviceMode`` 0-4 [D]."""
        if active not in (0, 1, 2, 3, 4):
            msg = f"service mode must be 0..4, got {active}"
            raise ValueError(msg)
        return f"setServiceMode/{active}"

    def command_ventilation(self, *, active: bool) -> str:
        """``ventilation/{0|1}`` — the ventilation output [D]."""
        return f"ventilation/{1 if active else 0}"

    def command_heating_boundary(self, temperature: float) -> str:
        """``setHeatingBoundary/{temp}`` [D]."""
        return f"setHeatingBoundary/{format_temperature(temperature)}"

    def command_cooling_boundary(self, temperature: float) -> str:
        """``setCoolingBoundary/{temp}`` [D]."""
        return f"setCoolingBoundary/{format_temperature(temperature)}"

    def command_reset_maintenance(self) -> str:
        """``resetMaintenance`` [D]."""
        return "resetMaintenance"


class ClimateControllerUS(Control):
    """ClimateControllerUS / HVAC Controller [D ClimateControllerUS]."""

    loxone_type: ClassVar[str] = "ClimateControllerUS"

    @property
    def typed_states(self) -> ClimateControllerUSStates:
        """Documented state uuids; missing optional states are ``None`` [O]."""
        return _build(ClimateControllerUSStates, self.states)

    @property
    def typed_details(self) -> ClimateControllerUSDetails:
        """Capability/output/input/parameter masks and the visualisation type [D]."""
        details = self.details
        return ClimateControllerUSDetails(
            capabilities=_int_or_none(details.get("capabilities")),
            type=_int_or_none(details.get("type")),
            ctype=_int_or_none(details.get("ctype")),
            connected_outputs=_int_or_none(details.get("connectedOutputs")),
            connected_inputs=_int_or_none(details.get("connectedInputs")),
            connected_parameters=_int_or_none(details.get("connectedParameters")),
        )

    def command_mode(self, mode: int) -> str:
        """``setMode/{mode}``: 0 off, 1 heat+cool, 2 heat, 3 cool [D].

        Note the numbering differs from ``ClimateController.autoMode`` [D] —
        do not share one table between the two types.
        """
        if mode not in (0, 1, 2, 3):
            msg = f"setMode must be 0..3, got {mode}"
            raise ValueError(msg)
        return f"setMode/{mode}"

    def command_mode_timer(self, mode: int, until: int, mode_end: int) -> str:
        """``startmodetimer/{mode}/{until}/{modeend}`` [D].

        ``until`` is seconds since 2009 [D]: 0 stops an existing timer, -1
        runs the mode endlessly.
        """
        return f"startmodetimer/{mode}/{until}/{mode_end}"

    def command_ventilation(self, *, active: bool) -> str:
        """``ventilation/{0|1}`` [D]."""
        return f"ventilation/{1 if active else 0}"

    def command_start_ventilation_timer(self, until: int) -> str:
        """``startVentilationTimer/{secondsSince2009Until}`` [D]; 0 stops, -1 always on."""
        return f"startVentilationTimer/{until}"

    def command_use_emergency(self, *, active: bool) -> str:
        """``useEmergency/{1|0}`` [D]."""
        return f"useEmergency/{1 if active else 0}"

    def command_start_emergency_timer(self, until: int) -> str:
        """``startEmergencyTimer/{secondsSince2009Until}`` [D]; 0 stops, -1 always on."""
        return f"startEmergencyTimer/{until}"

    def command_minimum_temp_cooling(self, temperature: float) -> str:
        """``setMinimumTempCooling/{temp}`` [D]."""
        return f"setMinimumTempCooling/{format_temperature(temperature)}"

    def command_maximum_temp_heating(self, temperature: float) -> str:
        """``setMaximumTempHeating/{temp}`` [D]."""
        return f"setMaximumTempHeating/{format_temperature(temperature)}"

    def command_service_mode(self, active: int) -> str:
        """``setServiceMode/{active}`` — see ``states.serviceMode`` 0-4 [D, since 15.1]."""
        if active not in (0, 1, 2, 3, 4):
            msg = f"service mode must be 0..4, got {active}"
            raise ValueError(msg)
        return f"setServiceMode/{active}"


class AcControl(Control):
    """AC Control unit: power, target temperature, mode, fan and airflow [D AcControl]."""

    loxone_type: ClassVar[str] = "AcControl"

    @property
    def typed_states(self) -> AcControlStates:
        """Documented state uuids; missing optional states are ``None`` [O]."""
        return _build(AcControlStates, self.states)

    @property
    def typed_details(self) -> AcControlDetails:
        """Configured modes/airflows/fanspeeds and the external-control references [D]."""
        details = self.details
        external = details.get("externalControlled")
        uuid_external = details.get("UuidExternal")
        uuid_climate = details.get("UuidClimate")
        return AcControlDetails(
            type=_text_or_none(details.get("type")),
            modes=parse_named_modes(details.get("modes")),
            airflow=parse_named_modes(details.get("airflow")),
            fanspeed=parse_named_modes(details.get("fanspeed")),
            connected_inputs=_int_or_none(details.get("connectedInputs")),
            connected_parameters=_int_or_none(details.get("connectedParameters")),
            external_controlled=bool(external),
            uuid_external=uuid_external if isinstance(uuid_external, str) else None,
            uuid_climate=uuid_climate if isinstance(uuid_climate, str) else None,
        )

    @property
    def inline_mode_lists(self) -> Mapping[str, str]:
        """``operatingmodes``/``fanspeeds``/``airflows`` carried as inline JSON text [O].

        The usual shape is a state uuid whose *value* is the JSON array [D];
        the fork's fixture carries the text in the structure file instead
        [O], so both are readable: this property for the inline case, the
        pushed state value for the normal one. Feed either to
        :func:`parse_named_modes`.
        """
        return _json_lists(self, "operatingmodes", "fanspeeds", "airflows")

    def command_toggle(self) -> str:
        """``toggle`` [D]."""
        return "toggle"

    def command_on(self) -> str:
        """``on`` [D]."""
        return "on"

    def command_off(self) -> str:
        """``off`` [D]."""
        return "off"

    def command_set_target(self, temperature: float) -> str:
        """``setTarget/{temp}`` [D] (``minTemp``/``maxTemp`` bound it [D])."""
        return f"setTarget/{format_temperature(temperature)}"

    def command_set_mode(self, mode: int) -> str:
        """Build ``setMode/{mode}`` [D].

        The numbering of the five modes is not documented: LC-A.11-2.
        """
        return f"setMode/{mode}"

    def command_set_fan(self, mode: int | str) -> str:
        """``setFan/{mode}`` [D]; ``mode`` is an id from the control's own fan list."""
        return f"setFan/{mode}"

    def command_set_air_dir(self, mode: int | str) -> str:
        """``setAirDir/{mode}`` [D]; ``mode`` is an id from the control's own airflow list."""
        return f"setAirDir/{mode}"

    def command_set_override(
        self, duration_seconds: int, mode: int = 0, fan: int = 0, airflow: int = 0, target: float = 0
    ) -> str:
        """``setoverride/{duration}/{mode}/{fanspeed}/{airflow}/{targettemp}`` [D, since 15.1].

        A parameter of 0 keeps the current setting [D]. A duration of 0 (or
        less) builds the documented ``setoverride/0``, which stops the timer
        instead — the six-segment form with a zero duration is not what the
        document shows for stopping.
        """
        if duration_seconds <= 0:
            return "setoverride/0"
        segments = [
            "setoverride",
            str(duration_seconds),
            str(mode),
            str(fan),
            str(airflow),
            format_temperature(target),
        ]
        return "/".join(segments)

    def command_stop_override(self) -> str:
        """``setoverride/0`` — stops the override timer [D]."""
        return "setoverride/0"

    def command_start_pause(self, duration_seconds: int) -> str:
        """``startpause/{duration}`` — the sleep timer, seconds [D]."""
        return f"startpause/{duration_seconds}"

    def command_cancel_pause(self) -> str:
        """``cancelpause`` [D]."""
        return "cancelpause"


class Ventilation(Control):
    """Room Ventilation Controller [D Ventilation].

    Model (``docs/decisions/A.11-ventilation-model.md``): ``speed`` is the
    read source for a percentage, but the only way to *set* it is the
    self-reverting ``setTimer`` override; the presets are
    :attr:`presets` (``timerProfiles``) plus "Automatic"
    (:meth:`command_automatic`). ``setMode`` does nothing on hardware [O],
    so this class has no ``command_set_mode``.
    """

    loxone_type: ClassVar[str] = "Ventilation"

    @property
    def typed_states(self) -> VentilationStates:
        """Documented state uuids; missing optional states are ``None`` [O]."""
        return _build(VentilationStates, self.states)

    @property
    def typed_details(self) -> VentilationDetails:
        """Presence/humidity flags plus the project's modes and timer profiles [D]."""
        details = self.details
        humidity = details.get("hasIndoorHumidity")
        if humidity is None:
            humidity = details.get("hasIndorHumidity")  # [D] Loxone's own spelling
        return VentilationDetails(
            has_presence=bool(details.get("hasPresence")),
            has_absence_min=bool(details.get("hasAbsenceMin")),
            has_absence_max=bool(details.get("hasAbsenceMax")),
            has_presence_min=bool(details.get("hasPresenceMin")),
            has_presence_max=bool(details.get("hasPresenceMax")),
            has_humidity_max=bool(details.get("hasHumidityMax")),
            has_indoor_humidity=bool(humidity),
            type=_int_or_none(details.get("type")),
            modes=ventilation_modes(details),
            timer_profiles=ventilation_presets(details),
        )

    @property
    def presets(self) -> tuple[VentilationPreset, ...]:
        """The user-facing presets: this block's ``timerProfiles`` [D]."""
        return ventilation_presets(self.details)

    @property
    def modes(self) -> tuple[NamedMode, ...]:
        """The project-defined airflow modes [D ``details.modes``]."""
        return ventilation_modes(self.details)

    def command_timer(self, interval_seconds: int, speed_percent: int, mode_id: int | str, profile_index: int) -> str:
        """Build ``setTimer/…``, a timed speed override — :func:`ventilation_timer_command` [D]."""
        return ventilation_timer_command(interval_seconds, speed_percent, mode_id, profile_index)

    def command_preset(self, preset: VentilationPreset, mode_id: int | str | None = None) -> str:
        """Build ``setTimer`` for one ``timerProfiles`` entry. [D].

        The profile carries its own interval, speed and default mode [D], so
        a preset needs nothing else; pass ``mode_id`` to use another airflow
        mode than the profile's default. When the profile may not change the
        speed (``speed.enabled`` false [D]) its configured value is still
        sent, because ``setTimer`` has no "leave the speed alone" sentinel
        (AcControl's ``setoverride`` has one, Ventilation's does not) —
        whether the block ignores it is part of LC-A.11-6.
        """
        speed = preset.speed_percent or 0
        mode = mode_id if mode_id is not None else (preset.default_mode or 0)
        return ventilation_timer_command(preset.interval_seconds, speed, mode, preset.index)

    def command_automatic(self) -> str:
        """``setTimer/0`` — back to automatic [D]."""
        return ventilation_auto_command()

    def command_absence_min(self, value: int) -> str:
        """``setAbsenceMin/{value}`` — minimal intensity when nobody is present [D]."""
        return f"setAbsenceMin/{value}"

    def command_absence_max(self, value: int) -> str:
        """``setAbsenceMax/{value}`` — maximal intensity when nobody is present [D]."""
        return f"setAbsenceMax/{value}"

    def command_presence_min(self, value: int) -> str:
        """``setPresenceMin/{value}`` — minimal intensity when someone is present [D]."""
        return f"setPresenceMin/{value}"

    def command_presence_max(self, value: int) -> str:
        """``setPresenceMax/{value}`` — maximal intensity when someone is present [D]."""
        return f"setPresenceMax/{value}"

    def command_ack_filter_change(self) -> str:
        """``ackFilterChange`` — acknowledges the filter-change message [D]."""
        return "ackFilterChange"

    def decode(self, state_name: str, raw: object) -> object | None:
        """Decode one pushed Ventilation state value.

        ``speed`` becomes a whole percentage (:func:`ventilation_speed`),
        ``ventReason``/``activeTimerProfile`` their enums when the code is
        known, ``mode`` stays a raw id (its meaning is project-defined [D]).
        """
        enums = {"ventReason": VentilationReason, "activeTimerProfile": VentilationTimerState}
        if state_name == "speed":
            return ventilation_speed(raw)
        if state_name in enums:
            return _enum_or_int(enums[state_name], raw)
        return raw


TYPES: tuple[type[Control], ...] = (
    IRoomControllerV2,
    IRoomController,
    ClimateController,
    ClimateControllerUS,
    AcControl,
    Ventilation,
)


def _int_or_none(value: object) -> int | None:
    """Whole number from a structure value, ``None`` for anything else."""
    number = _number(value)
    if number is None or number != int(number):
        return None
    return int(number)
