"""Read models for the energy families of a Loxone structure file.

Families: Meter, EnergyManager and EnergyManager2, PowerUnit, Wallbox Gen. 2,
WallboxManager, EnergyFlowMonitor, SpotPriceOptimizer, PVProductionForecast,
LoadManager.

Behaviour source: ``docs/spec/controls/energy.md`` with the shared conventions of
``docs/spec/controls/README.md``.  Wire facts are the Loxone *Structure File* v17
sections named per rule (Meter 4356-4431, EnergyManager 2467-2507, EnergyManager2
2508-2605, PowerUnit 6250-6307, Wallbox2 6308-6449, WallboxManager 6450-6517,
EnergyFlowMonitor 2606-2745, SpotPriceOptimizer 5330-5420, PVProductionForecast
4778-4850, LoadManager 4274-4355).

Everything here is a **read model**: no write from this module is modelled — Meter
``reset``, the EnergyManager triggers and every Wallbox write are post-1.0
[WP-R §5.6].  The two EnergyFlowMonitor commands *are* modelled because they answer
state instead of performing an action [D §EnergyFlowMonitor 2714-2744].

Values are read per README §Value reading: a missing state is ``None`` (no
information), a streamed ``0`` or ``"0"`` is a value, a boolean is never a number,
and an unreadable value decodes to no information rather than to a guess.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import IntEnum, StrEnum
from typing import ClassVar, Final

from aioloxone.contract import Command
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure.firmware import loxone_timestamp
from aioloxone.structure.model import Control, JsonValue
from aioloxone.structure.units import parse_format

# The structure-model stub in this repository binds ``JsonValue`` as a placeholder
# variable instead of the alias the interface snapshot carries (WP-H.2), so every
# use of the name as a type needs the ignore below until wave 1 replaces the stub.

__all__ = [
    "NO_PRICE_SENTINEL",
    "TYPES",
    "EnergyFlowMonitor",
    "EnergyFlowNode",
    "EnergyFlowNodeType",
    "EnergyManager",
    "EnergyManager2",
    "EnergyRole",
    # additions this rebuild adds on top of the snapshot, both named by the spec:
    "FlowKind",
    "LoadManager",
    "ManagedLoad",
    "ManagedLoad2",
    "Meter",
    "MeterRegister",
    "MeterType",
    "PVProductionForecast",
    "PowerUnit",
    "PowerUnitFlag",
    "PvForecastHour",
    "SpotForecast",
    "SpotPriceOptimizer",
    "Wallbox",
    "Wallbox2",
    "WallboxManager",
    "WallboxManagerNode",
    "WallboxSession",
    "device_info_flags",
    "flow_kind",
    "fuse_outputs",
    "load_manager_mask",
    "meter_format",
    "meter_registers",
    "node_value_command",
    "parse_energy_flow_nodes",
    "parse_energy_manager2_loads",
    "parse_energy_manager_loads",
    "parse_pv_forecasts",
    "parse_spot_forecasts",
    "parse_wallbox_manager_nodes",
    "parse_wallbox_session",
    "storage_percent",
    "supply_time_remaining",
    "totals_command",
]

#: Bare display format when a Meter block carries no format specifier for a state
#: [D §Meter 4360-4387 — the tail of the documented ``totalFormatNeg`` chain].
DEFAULT_FORMAT: Final[str] = "%.1f"

#: Price value that means "no price identifier" since firmware 15.1
#: [D §Wallbox2 6372-6390 + revision history 6799-6801].  It applies to the session
#: ``price`` and to the ``pricePerHour`` / ``pricePerkWh`` states: it is no
#: information, never a negative income [README §Value reading rule 1].
NO_PRICE_SENTINEL: Final[float] = -1337.0

#: Documented views of the EnergyFlowMonitor read commands [D §EnergyFlowMonitor
#: 2730-2736].  A view is an enumeration, so an unknown word is refused before the
#: wire [README §Arguments out of range; vector ``ctl-en-008``].
EFM_VIEWS: Final[frozenset[str]] = frozenset({"actual", "day", "week", "month", "year", "lifetime"})

#: Meter states that carry a register, in the order the *Structure File* lists them
#: [D §Meter 4388-4430].  Only advertised states become registers.
_METER_STATES: Final[tuple[str, ...]] = (
    "actual",
    "total",
    "totalNeg",
    "storage",
    "totalDay",
    "totalWeek",
    "totalMonth",
    "totalYear",
    "totalNegDay",
    "totalNegWeek",
    "totalNegMonth",
    "totalNegYear",
)

#: Meter-like registers of a Wallbox Gen. 2 block: exactly ``actual`` + ``total``
#: [D §Wallbox2 6340-6342 "Details for Meter … using actual + total"].
_WALLBOX_STATES: Final[tuple[str, ...]] = ("actual", "total")

#: Only the Meter block answers :func:`meter_registers`.  The register loop yields
#: nothing for EnergyManager, EnergyManager2, PowerUnit or Wallbox — those blocks are
#: read through their own accessors, and the empties are regression-pinned
#: [S energy.md §Meter; ``Meter`` never yields registers for the other blocks].
_METER_TYPES: Final[frozenset[str]] = frozenset({"Meter"})

_EMPTY_MAPPING: Mapping[str, JsonValue] = {}  # type: ignore[valid-type]


def _number(value: object) -> float | None:
    """Read a pushed or stored value as a number, or nothing when it is not one.

    A boolean is not a number [README §Value reading rule 2]; a numeric string is
    [rule 4]; an unreadable value is *no information*, never zero [rule 3].
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            number = float(text)
        except ValueError:
            return None
        return number if math.isfinite(number) else None
    return None


def _whole_number(value: object) -> int | None:
    """Read a value as an integral number, or nothing when it is not one.

    An int is taken as it stands — going through ``float`` would lose the low bits of
    a large mask or counter, and a bitmask is read bit by bit.
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    number = _number(value)
    if number is None or number != int(number):
        return None
    return int(number)


def _flag(value: object) -> bool | None:
    """Read a value as a flag, keeping ``false``/``0`` as the fact that it is off."""
    if isinstance(value, bool):
        return value
    number = _number(value)
    if number is None:
        return None
    return number != 0


def _text(value: object) -> str:
    """Read a value as display text; anything unreadable becomes the empty string."""
    if isinstance(value, str):
        return value
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    return ""


def _mapping(value: object) -> Mapping[str, JsonValue] | None:  # type: ignore[valid-type]
    """Read a value as a JSON object, or nothing when it is not one."""
    if isinstance(value, Mapping):
        return value
    return None


def _items(value: object) -> Sequence[JsonValue] | None:  # type: ignore[valid-type]
    """Read a value as a JSON list, or nothing when it is not one."""
    if isinstance(value, Sequence) and not isinstance(value, str | bytes):
        return value
    return None


def _loaded(payload: JsonValue | str) -> JsonValue:  # type: ignore[valid-type]
    """Return the parsed payload, reading JSON text only when text was pushed.

    A payload that is not readable JSON is *no information* (``None``), which every
    parser below turns into its empty result: a corrupt stream never crashes a
    consumer [S energy.md §EnergyManager2].
    """
    if not isinstance(payload, str):
        return payload
    try:
        parsed: JsonValue = json.loads(payload)  # type: ignore[valid-type]
    except (TypeError, ValueError):
        return None
    return parsed


def _price(value: object) -> float | None:
    """Read a price, turning the 15.1 "no price identifier" sentinel into nothing."""
    number = _number(value)
    if number is None or number == NO_PRICE_SENTINEL:
        return None
    return number


def _unix(seconds: object) -> datetime | None:
    """Convert Unix seconds to an aware UTC datetime, or nothing when it is not a stamp."""
    number = _number(seconds)
    if number is None:
        return None
    try:
        return datetime.fromtimestamp(number, UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _bits(mask: object) -> int | None:
    """Read a bitmask value as a non-negative integer, or nothing when it is not one."""
    number = _whole_number(mask)
    if number is None or number < 0:
        return None
    return number


def _set_bit_positions(mask: object) -> frozenset[int]:
    """Return the **1-based** positions set in ``mask``, so Bit 1 of ``0x01`` is ``1``.

    The *Structure File* numbers its mask members "Bit n" and never states a bit 0,
    so Bit 1 is ``0x01`` — the README §Bit bases default ``1 << (n - 1)``.  The
    reading is [I] and this function is its single flip for every mask in this
    module: **LC-A.12-2** (``ctl-en-010`` pins it).
    """
    bits = _bits(mask)
    if bits is None:
        return frozenset()
    return frozenset(position for position in range(1, bits.bit_length() + 1) if bits & (1 << (position - 1)))


class EnergyRole(StrEnum):
    """What a Meter register means, independent of the project's state names."""

    POWER = "power"
    ENERGY_TOTAL = "energy_total"
    ENERGY_EXPORT = "energy_export"
    STORAGE_PERCENT = "storage_percent"


class MeterType(StrEnum):
    """``details.type`` of a Meter block, available since 13.01 [D §Meter 4366-4381]."""

    UNIDIRECTIONAL = "unidirectional"
    BIDIRECTIONAL = "bidirectional"
    STORAGE = "storage"
    #: The documented label for *old meter objects*.  Any value outside the three
    #: documented spellings — free-form strings real projects carry, e.g.
    #: ``Module Meter`` [I — LC-G.14-2, the meter-type census] — classifies like it.
    LEGACY = "legacy"

    @classmethod
    def from_details(cls, details: Mapping[str, JsonValue]) -> MeterType:  # type: ignore[valid-type]
        """Classify a Meter block from its ``details.type``.

        ``unidirectional`` is the documented default when the key is missing or empty
        [D §Meter 4370-4372]; every other string is an old meter [D + I, LC-G.14-2].
        """
        raw = details.get("type")
        if not isinstance(raw, str) or not raw.strip():
            return cls.UNIDIRECTIONAL
        try:
            return cls(raw.strip())
        except ValueError:
            return cls.LEGACY


@dataclass(frozen=True, slots=True, kw_only=True)
class MeterRegister:
    """One advertised Meter state with the role, display format and unit it carries."""

    state: str
    state_uuid: str
    role: EnergyRole
    format: str
    unit: str


def meter_format(details: Mapping[str, JsonValue], state: str) -> str:  # type: ignore[valid-type]
    """Return the documented display format for one Meter state of ``details``.

    The fallback chain is the documented one: ``totalNeg*`` read ``totalFormatNeg``
    falling back to ``totalFormat``, then the bare default; the other totals read
    ``totalFormat``; ``actual`` reads ``actualFormat`` and storage reads
    ``storageFormat`` [D §Meter 4360-4387].
    """
    if state.startswith("totalNeg"):
        return _text(details.get("totalFormatNeg")) or _text(details.get("totalFormat")) or DEFAULT_FORMAT
    if state == "actual":
        return _text(details.get("actualFormat")) or DEFAULT_FORMAT
    if state == "storage":
        return _text(details.get("storageFormat")) or DEFAULT_FORMAT
    if state == "total" or state.startswith("total"):
        return _text(details.get("totalFormat")) or DEFAULT_FORMAT
    return DEFAULT_FORMAT


def _role_of(state: str) -> EnergyRole:
    """Return the neutral role of one Meter register state [D §Meter 4398-4430]."""
    if state == "actual":
        return EnergyRole.POWER
    if state == "storage":
        return EnergyRole.STORAGE_PERCENT
    if state.startswith("totalNeg"):
        return EnergyRole.ENERGY_EXPORT
    return EnergyRole.ENERGY_TOTAL


def _unit_of(fmt: str) -> str:
    """Return the unit token of a display format, via the structure layer's parser."""
    return parse_format(fmt).unit


def _registers_for(control: Control, states: Sequence[str]) -> tuple[MeterRegister, ...]:
    """Build one register per advertised state, in the order ``states`` lists them."""
    details = control.details
    registers: list[MeterRegister] = []
    for state in states:
        state_uuid = control.states.get(state)
        if not state_uuid:
            continue
        fmt = meter_format(details, state)
        registers.append(
            MeterRegister(
                state=state,
                state_uuid=state_uuid,
                role=_role_of(state),
                format=fmt,
                unit=_unit_of(fmt),
            )
        )
    return tuple(registers)


def meter_registers(meter: Control) -> tuple[MeterRegister, ...]:
    """Return one register per advertised Meter state, in structure-file order.

    Only the Meter block answers; EnergyManager, EnergyManager2, PowerUnit and
    Wallbox return the empty tuple [S energy.md §Meter, regression-pinned].
    """
    if meter.loxone_type not in _METER_TYPES:
        return ()
    return _registers_for(meter, _METER_STATES)


def storage_percent(storage: float | None, storage_max: float | None) -> float | None:
    """Return the fill level in percent, or nothing when it is undefined.

    ``details.storageMax`` is the value that "equals 100 % filled storage"
    [D §Meter 4383-4385], so the level is ``storage / storageMax * 100`` — **not
    clamped**, an over-full storage may report above 100 %.  A missing side or a
    ``storageMax`` of 0 leaves the percentage undefined, not 0 % and not 100 %
    [vector ``ctl-en-003``; README §Value reading rules 1 and 3].  Whether the Loxone
    app renders exactly this number is unverified [I — **LC-A.12-1**].
    """
    if storage is None or storage_max is None or storage_max == 0:
        return None
    return storage / storage_max * 100


class Meter(Control):
    """A utility meter block: registers, meter kind and storage fill level [D §Meter]."""

    loxone_type: ClassVar[str] = "Meter"

    @property
    def meter_type(self) -> MeterType:
        """Return the documented meter classification of this block."""
        return MeterType.from_details(self.details)

    @property
    def registers(self) -> tuple[MeterRegister, ...]:
        """Return this meter's advertised registers."""
        return meter_registers(self)

    @property
    def storage_max(self) -> float | None:
        """Return the raw value that equals a full storage, or nothing [D §Meter 4383]."""
        return _number(self.details.get("storageMax"))

    def storage_level_percent(self, storage: float | None) -> float | None:
        """Return the fill level in percent for a pushed ``storage`` value."""
        return storage_percent(storage, self.storage_max)


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagedLoad:
    """One load of an EnergyManager (v1) status event [D §EnergyManager 2481-2496]."""

    id: int
    name: str = ""
    min_on_time_seconds: int = 0
    is_active: bool = False
    is_preparing: bool = False
    active_until: datetime | None = None
    is_waiting_for_activation: bool = False
    is_permanent_on: bool = False

    @property
    def active_without_end(self) -> bool:
        """Return whether this active load runs with no end time.

        ``activeUntil`` counts seconds since 2009 and **0 means active without
        end** [D §EnergyManager 2489-2490]; reading that falsy stamp as "expired"
        inverts the load view, so 0 decodes as no end rather than as a timestamp
        [vector ``ctl-en-012``].  An absent ``activeUntil`` reads the same way.
        """
        return self.is_active and self.active_until is None


def parse_energy_manager_loads(payload: JsonValue | str) -> tuple[ManagedLoad, ...]:  # type: ignore[valid-type]
    """Parse the EnergyManager ``loads`` text event into typed loads.

    The payload is a JSON array of ``{id, isActive, isPreparing, activeUntil,
    isWaitingforActivation, isPermanentOn}`` with ``activeUntil`` in seconds since
    2009 [D §EnergyManager 2481-2496].  Anything that is not that shape decodes to
    the empty tuple, and one unusable item is skipped without losing the others
    [S].
    """
    items = _items(_loaded(payload))
    if items is None:
        return ()
    loads: list[ManagedLoad] = []
    for item in items:
        entry = _mapping(item)
        if entry is None:
            continue
        load_id = _whole_number(entry.get("id"))
        if load_id is None:
            continue
        raw_until = _number(entry.get("activeUntil"))
        loads.append(
            ManagedLoad(
                id=load_id,
                is_active=_flag(entry.get("isActive")) or False,
                is_preparing=_flag(entry.get("isPreparing")) or False,
                active_until=None if raw_until in (None, 0) else loxone_timestamp(raw_until),
                is_waiting_for_activation=_flag(entry.get("isWaitingforActivation")) or False,
                is_permanent_on=_flag(entry.get("isPermanentOn")) or False,
            )
        )
    return tuple(loads)


class EnergyManager(Control):
    """The v1 EnergyManager: its configured loads and its ``loads`` status event."""

    loxone_type: ClassVar[str] = "EnergyManager"

    @property
    def load_definitions(self) -> tuple[tuple[int, str, int], ...]:
        """Return ``(id, name, minOnTime seconds)`` per configured load.

        ``minOnTime`` of 0 means *no trigger*, which is a value, not absence
        [D §EnergyManager 2471-2475].
        """
        items = _items(self.details.get("loads"))
        if items is None:
            return ()
        definitions: list[tuple[int, str, int]] = []
        for item in items:
            entry = _mapping(item)
            if entry is None:
                continue
            load_id = _whole_number(entry.get("id"))
            if load_id is None:
                continue
            definitions.append((load_id, _text(entry.get("name")), _whole_number(entry.get("minOnTime")) or 0))
        return tuple(definitions)

    def load_status(self, payload: JsonValue | str) -> tuple[ManagedLoad, ...]:  # type: ignore[valid-type]
        """Parse this block's ``loads`` text event into typed loads."""
        return parse_energy_manager_loads(payload)


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagedLoad2:
    """One load of an EnergyManager2 status event [D §EnergyManager2 2545-2572]."""

    uuid: str
    id: int = 0
    prio: int = 0
    name: str = ""
    icon: str = ""
    power: float | None = None
    provided_power: float | None = None
    has_actual: bool | None = None
    active: bool = False
    activated_manually: bool = False
    deactivated_manually: bool = False
    minimum_active_until: datetime | None = None
    active_due_to_daily_runtime: bool = False


def parse_energy_manager2_loads(payload: JsonValue | str) -> tuple[ManagedLoad2, ...]:  # type: ignore[valid-type]
    """Parse the EnergyManager2 ``loads`` text event into typed loads.

    ``power`` is the actually used power — it equals the provided power when the
    manager cannot know more — and ``provided_power``/``has_actual`` exist since
    15.1; ``minimumActiveUntil`` counts seconds since 2009 [D §EnergyManager2
    2545-2572].  A malformed payload decodes to the empty tuple: a corrupt stream
    never crashes a consumer [S].
    """
    items = _items(_loaded(payload))
    if items is None:
        return ()
    loads: list[ManagedLoad2] = []
    for item in items:
        entry = _mapping(item)
        if entry is None:
            continue
        node_uuid = entry.get("uuid")
        if not isinstance(node_uuid, str) or not node_uuid:
            continue
        loads.append(
            ManagedLoad2(
                uuid=node_uuid,
                id=_whole_number(entry.get("id")) or 0,
                prio=_whole_number(entry.get("prio")) or 0,
                name=_text(entry.get("name")),
                icon=_text(entry.get("icon")),
                power=_number(entry.get("pwr")),
                provided_power=_number(entry.get("ppwr")),
                has_actual=_flag(entry.get("hasActual")),
                active=_flag(entry.get("active")) or False,
                activated_manually=_flag(entry.get("activatedManually")) or False,
                deactivated_manually=_flag(entry.get("deactivatedManually")) or False,
                minimum_active_until=loxone_timestamp(entry.get("minimumActiveUntil")),
                active_due_to_daily_runtime=_flag(entry.get("activeDueToDailyRuntime")) or False,
            )
        )
    return tuple(loads)


class EnergyManager2(Control):
    """The EnergyManager2 block: lock flags for its writable parameters and its loads."""

    loxone_type: ClassVar[str] = "EnergyManager2"

    @property
    def min_soc_locked(self) -> bool:
        """Return whether the minimum state of charge must not be offered for writing."""
        return _flag(self.details.get("MinSocLocked")) or False

    @property
    def max_spwr_locked(self) -> bool:
        """Return whether the maximum supplied power must not be offered for writing."""
        return _flag(self.details.get("MaxSpwrLocked")) or False

    @property
    def has_storage_soc(self) -> bool:
        """Return whether this manager has a storage state of charge at all."""
        return _flag(self.details.get("HasSsoc")) or False

    @property
    def has_storage_power(self) -> bool:
        """Return whether this manager has a storage power at all."""
        return _flag(self.details.get("HasSpwr")) or False

    def load_status(self, payload: JsonValue | str) -> tuple[ManagedLoad2, ...]:  # type: ignore[valid-type]
        """Parse this block's ``loads`` text event into typed loads."""
        return parse_energy_manager2_loads(payload)


class PowerUnitFlag(IntEnum):
    """Members of the PowerUnit ``deviceInfo`` bitmask, numbered as the document numbers them.

    The document says "Bit 1: Backup-Mode active" … "Bit 10: Device is overheating"
    and never states a bit 0, so the member value **is the document's n** and the
    mask bit is ``1 << (n - 1)`` [D §PowerUnit 6285-6296; README §Bit bases].
    """

    BACKUP_MODE_ACTIVE = 1
    OVERCURRENT = 2
    BATTERY_MISSING = 3
    BATTERY_EMPTY = 4
    BATTERY_TEST_ACTIVE = 5
    BATTERY_TEST_FINISHED = 6
    BATTERY_NEEDS_SERVICE = 7
    BATTERY_DEFECTIVE = 8
    BATTERY_TEST_OK = 9
    OVERHEATING = 10


def device_info_flags(device_info: int) -> frozenset[PowerUnitFlag]:
    """Return the named ``deviceInfo`` flags that are set.

    Bit 1 is ``0x01`` [README §Bit bases]; the reading is [I], one flip in
    :func:`_named_bit_mask`, answered by **LC-A.12-2** and pinned by
    ``ctl-en-010``.
    """
    positions = _set_bit_positions(device_info)
    return frozenset(flag for flag in PowerUnitFlag if flag in positions)


def fuse_outputs(fuse: int) -> frozenset[int]:
    """Return the output numbers whose fuse is reported in the ``fuse`` bitmask.

    "Bit 1: Fuse for Output 1" — output numbers start at 1 [D §PowerUnit 6274-6279].
    """
    return _set_bit_positions(fuse)


def supply_time_remaining(supply_time: int | None) -> datetime | None:
    """Return the end of the backup supply, or nothing when it is unknown.

    ``supplyTimeRemaining`` is a **Unix timestamp of the end of the backup supply**
    and 0 means unknown or not applicable [D §PowerUnit 6282-6284] — the one place
    where falsiness is a documented sentinel, stated as a value table rather than a
    truthiness test [energy.md §Improvements].
    """
    seconds = _whole_number(supply_time)
    if seconds is None or seconds == 0:
        return None
    return _unix(seconds)


class PowerUnit(Control):
    """The PowerUnit block: outputs, supply mode, meter references and its bitmasks."""

    loxone_type: ClassVar[str] = "PowerUnit"

    @property
    def outputs(self) -> tuple[str, ...]:
        """Return the configured name per output/fuse; entry 0 is **output 1**.

        Unused outputs carry an empty string [D §PowerUnit 6260-6265].
        """
        items = _items(self.details.get("Outputs"))
        if items is None:
            return ()
        return tuple(_text(item) for item in items)

    @property
    def supply_mode(self) -> int | None:
        """Return the configured supply mode (0 supply+backup, 1 supply only) [D 6266]."""
        return _whole_number(self.details.get("supplyMode"))

    @property
    def meter_refs(self) -> Mapping[str, JsonValue]:  # type: ignore[valid-type]
        """Return the meter references (id 0 total meter, ids 1-7 CP1-CP7) [D 6266-6272]."""
        return _mapping(self.details.get("meterRefs")) or _EMPTY_MAPPING

    def fuses(self, fuse: int) -> frozenset[int]:
        """Return the output numbers whose fuse bit is set in ``fuse``."""
        return fuse_outputs(fuse)

    def flags(self, device_info: int) -> frozenset[PowerUnitFlag]:
        """Return the named flags set in a ``deviceInfo`` value."""
        return device_info_flags(device_info)


@dataclass(frozen=True, slots=True, kw_only=True)
class WallboxSession:
    """The current charging session of a Wallbox Gen. 2 block [D §Wallbox2 6372-6390]."""

    connect: datetime | None = None
    disconnect: datetime | None = None
    start: datetime | None = None
    energy: float | None = None
    power: float | None = None
    user: str | None = None
    price: float | None = None
    ext_authority: str | None = None


def parse_wallbox_session(payload: JsonValue | str) -> WallboxSession | None:  # type: ignore[valid-type]
    """Parse the ``session`` JSON object of a charging session, or nothing at all.

    Timestamps are Unix seconds [D §Wallbox2 6372-6390].  A ``price`` of -1337 is
    the documented "no price identifier" sentinel since 15.1 and stays no
    information, not a negative number [vector ``ctl-en-004``]; the same sentinel
    applies to the ``pricePerHour`` and ``pricePerkWh`` states
    (:data:`NO_PRICE_SENTINEL`).  ``extAuthority`` is optional and since 15.2.  A
    payload that is not the documented object decodes to *no session*.
    """
    entry = _mapping(_loaded(payload))
    if entry is None:
        return None
    user = entry.get("user")
    authority = entry.get("extAuthority")
    return WallboxSession(
        connect=_unix(entry.get("connect")),
        disconnect=_unix(entry.get("disconnect")),
        start=_unix(entry.get("start")),
        energy=_number(entry.get("energy")),
        power=_number(entry.get("power")),
        user=user if isinstance(user, str) and user else None,
        price=_price(entry.get("price")),
        ext_authority=authority if isinstance(authority, str) and authority else None,
    )


class Wallbox2(Control):
    """The Wallbox Gen. 2 block [D §Wallbox2 6308-6449].  Writes are post-1.0 [S]."""

    loxone_type: ClassVar[str] = "Wallbox2"

    @property
    def min_power(self) -> float | None:
        """Return the minimum allowed charging power [D §Wallbox2 6314]."""
        return _number(self.details.get("min"))

    @property
    def max_power(self) -> float | None:
        """Return the maximum allowed charging power [D §Wallbox2 6315]."""
        return _number(self.details.get("max"))

    @property
    def charge_modes(self) -> tuple[Mapping[str, JsonValue], ...]:  # type: ignore[valid-type]
        """Return the configured charging modes (id, name, value, setByLogic, price).

        ``id`` is the connector id since 14.5; the manual mode is id 99 — its limit
        is editable, its name is not [D §Wallbox2 6316-6327, 6343-6350].
        """
        items = _items(self.details.get("modes"))
        if items is None:
            return ()
        return tuple(entry for item in items if (entry := _mapping(item)) is not None)

    @property
    def manager_uuid(self) -> str | None:
        """Return the uuid of the Wallbox Energy Manager this box belongs to (14.5+)."""
        manager = self.details.get("manager")
        return manager if isinstance(manager, str) and manager else None

    def registers(self) -> tuple[MeterRegister, ...]:
        """Return the Meter-like registers of this block: exactly ``actual`` + ``total``.

        [D §Wallbox2 6340-6342]
        """
        return _registers_for(self, _WALLBOX_STATES)

    def session(self, payload: JsonValue | str) -> WallboxSession | None:  # type: ignore[valid-type]
        """Parse this block's ``session`` state payload."""
        return parse_wallbox_session(payload)


class Wallbox(Wallbox2):
    """The short spelling of the Wallbox Gen. 2 type name.

    Real structure files have carried it; which spelling current firmware writes is
    open [D vs O — **LC-A.12-3**].  An unregistered type name degrades the control
    silently, so both spellings stay registered until one is observed dead.
    """

    loxone_type: ClassVar[str] = "Wallbox"


class EnergyFlowNodeType(StrEnum):
    """Node types of an EnergyFlowMonitor tree [D §EnergyFlowMonitor 2643-2668]."""

    GRID = "Grid"
    STORAGE = "Storage"
    PRODUCTION = "Production"
    LOAD = "Load"
    WALLBOX = "Wallbox"
    GROUP = "Group"


class FlowKind(StrEnum):
    """The direction word an EnergyFlowMonitor node's sign means (see :func:`flow_kind`)."""

    EXPORTING = "exporting"
    CONSUMING = "consuming"
    CHARGING = "charging"
    DISCHARGING = "discharging"
    PRODUCING = "producing"
    PROVIDING = "providing"


def _node_type(value: object) -> EnergyFlowNodeType | None:
    """Return the node type a ``nodeType`` value names, or nothing when it is unknown.

    The stored spelling is the document's camel-case one; the lookup folds case, so
    a project file or a caller writing ``grid`` gets the same answer [S].
    """
    if not isinstance(value, str) or not value:
        return None
    wanted = value.strip().lower()
    for candidate in EnergyFlowNodeType:
        if candidate.value.lower() == wanted:
            return candidate
    return None


_POSITIVE_MEANS: Final[Mapping[EnergyFlowNodeType, FlowKind]] = {
    EnergyFlowNodeType.GRID: FlowKind.CONSUMING,
    EnergyFlowNodeType.STORAGE: FlowKind.DISCHARGING,
    EnergyFlowNodeType.PRODUCTION: FlowKind.PRODUCING,
    EnergyFlowNodeType.LOAD: FlowKind.CONSUMING,
    EnergyFlowNodeType.WALLBOX: FlowKind.CONSUMING,
}

_NEGATIVE_MEANS: Final[Mapping[EnergyFlowNodeType, FlowKind]] = {
    EnergyFlowNodeType.GRID: FlowKind.EXPORTING,
    EnergyFlowNodeType.STORAGE: FlowKind.CHARGING,
    EnergyFlowNodeType.PRODUCTION: FlowKind.CONSUMING,
    EnergyFlowNodeType.LOAD: FlowKind.PROVIDING,
    EnergyFlowNodeType.WALLBOX: FlowKind.PROVIDING,
}


def flow_kind(node_type: EnergyFlowNodeType | str, actual: float | None) -> FlowKind | None:
    """Return the direction an EnergyFlowMonitor ``actual`` value means for a node type.

    The document states the sign conventions per type: Grid ``actual`` < 0 exports
    (the total accumulates on ``totalNeg``) and > 0 consumes; Storage < 0 charges and
    > 0 discharges; Production > 0 produces and **< 0 does not produce but consumes**
    (its own example: panels warming up to melt snow); Load > 0 consumes and **< 0
    does not consume but provides** (a battery or solar behind the meter); **Wallbox
    reads exactly like Load** — "same as consumption" [D §EnergyFlowMonitor
    2643-2666; vector ``ctl-en-011``].  A group node, no node type and a value that
    did not arrive answer *no direction*; 0 means no flow, which no documented
    direction word describes [S].
    """
    if actual is None or actual == 0:
        return None
    kind = node_type if isinstance(node_type, EnergyFlowNodeType) else _node_type(node_type)
    if kind is None:
        return None
    if actual > 0:
        return _POSITIVE_MEANS.get(kind)
    return _NEGATIVE_MEANS.get(kind)


@dataclass(frozen=True, slots=True, kw_only=True)
class EnergyFlowNode:
    """One node of an EnergyFlowMonitor tree [D §EnergyFlowMonitor 2669-2694]."""

    uuid: str
    node_type: EnergyFlowNodeType | None
    title: str = ""
    icon: str = ""
    ctrl_uuid: str | None = None
    actual_efm_state: str | None = None
    children: tuple[EnergyFlowNode, ...] = ()


def parse_energy_flow_nodes(nodes: JsonValue) -> tuple[EnergyFlowNode, ...]:  # type: ignore[valid-type]
    """Parse the ``details.nodes`` array of an EnergyFlowMonitor into a tree.

    Children keep the order the structure file lists them.  A node without a uuid
    cannot be addressed by ``getNodeValue``, so it is skipped together with anything
    that is not an object [S]; ``actualEfmState`` belongs to root-level nodes only —
    a child must never be read through its parent's state [D §EnergyFlowMonitor
    2680-2686].
    """
    items = _items(nodes)
    if items is None:
        return ()
    parsed: list[EnergyFlowNode] = []
    for item in items:
        entry = _mapping(item)
        if entry is None:
            continue
        node_uuid = entry.get("uuid")
        if not isinstance(node_uuid, str) or not node_uuid:
            continue
        control_uuid = entry.get("ctrlUuid")
        state_name = entry.get("actualEfmState")
        parsed.append(
            EnergyFlowNode(
                uuid=node_uuid,
                node_type=_node_type(entry.get("nodeType")),
                title=_text(entry.get("title")),
                icon=_text(entry.get("icon")),
                ctrl_uuid=control_uuid if isinstance(control_uuid, str) and control_uuid else None,
                actual_efm_state=state_name if isinstance(state_name, str) and state_name else None,
                children=parse_energy_flow_nodes(entry.get("nodes")),
            )
        )
    return tuple(parsed)


def _checked_view(view: str) -> str:
    """Return ``view`` when it is a documented EnergyFlowMonitor view word.

    A view is an enumeration, so any other word refuses with
    ``argument_out_of_range`` and never reaches the wire [README §Arguments out of
    range; D §EnergyFlowMonitor 2730-2736; vector ``ctl-en-008``].
    """
    if view not in EFM_VIEWS:
        msg = f"unknown EnergyFlowMonitor view {view!r}, expected one of {sorted(EFM_VIEWS)}"
        raise LoxoneArgumentError(msg, reason="argument_out_of_range")
    return view


def node_value_command(view: str, node_uuids: Sequence[str]) -> str:
    """Return the ``getNodeValue/{view}/{uuid;uuid;…}`` action segment.

    The node uuids are joined with ``;`` [D §EnergyFlowMonitor 2714-2729].  An empty
    list would address no node at all, so it is refused like an unknown view rather
    than sent as a command nobody asked for [S, README §Arguments out of range].
    """
    if not node_uuids:
        msg = "getNodeValue needs at least one node uuid"
        raise LoxoneArgumentError(msg, reason="argument_out_of_range")
    return f"getNodeValue/{_checked_view(view)}/{';'.join(node_uuids)}"


def _find_node(nodes: Sequence[EnergyFlowNode], uuid: str) -> EnergyFlowNode | None:
    """Return the node with this node uuid, searching depth-first [S energy.md §EFM]."""
    for node in nodes:
        if node.uuid == uuid:
            return node
        found = _find_node(node.children, uuid)
        if found is not None:
            return found
    return None


def totals_command(view: str) -> str:
    """Return the ``get/{view}`` action segment for the documented totals [D 2737-2744]."""
    return f"get/{_checked_view(view)}"


class EnergyFlowMonitor(Control):
    """The EnergyFlowMonitor block: its node tree and its two read commands."""

    loxone_type: ClassVar[str] = "EnergyFlowMonitor"

    @property
    def nodes(self) -> tuple[EnergyFlowNode, ...]:
        """Return the root nodes of this monitor's tree."""
        return parse_energy_flow_nodes(self.details.get("nodes"))

    def node(self, uuid: str) -> EnergyFlowNode | None:
        """Return the node with this node uuid, searching depth-first, or nothing."""
        return _find_node(self.nodes, uuid)

    def node_value(self, view: str, node_uuids: Sequence[str]) -> Command:
        """Return the read command for the values of ``node_uuids`` in ``view``."""
        return Command(uuid=self.uuid_action, action=node_value_command(view, node_uuids))


@dataclass(frozen=True, slots=True, kw_only=True)
class SpotForecast:
    """One price or runtime forecast of a SpotPriceOptimizer block [D §Spot 5379-5391]."""

    id: str
    value: float
    start: datetime
    end: datetime
    planned: bool | None = None


def parse_spot_forecasts(payload: JsonValue | str) -> tuple[SpotForecast, ...]:  # type: ignore[valid-type]
    """Parse a ``getForecasts`` reply: a JSON array of ``{u, v, s, e, planned?}``.

    ``s`` and ``e`` are Unix UTC seconds [D §SpotPriceOptimizer 5379-5391].  A reply
    that is not that shape, and any item without a usable id, value and span,
    decodes to no forecast rather than to a partial guess [S].
    """
    items = _items(_loaded(payload))
    if items is None:
        return ()
    forecasts: list[SpotForecast] = []
    for item in items:
        entry = _mapping(item)
        if entry is None:
            continue
        ident = entry.get("u")
        value = _number(entry.get("v"))
        start = _unix(entry.get("s"))
        end = _unix(entry.get("e"))
        if not isinstance(ident, str) or value is None or start is None or end is None:
            continue
        forecasts.append(SpotForecast(id=ident, value=value, start=start, end=end, planned=_flag(entry.get("planned"))))
    return tuple(forecasts)


class SpotPriceOptimizer(Control):
    """The SpotPriceOptimizer block: its price format and its forecast list."""

    loxone_type: ClassVar[str] = "SpotPriceOptimizer"

    @property
    def price_format(self) -> str | None:
        """Return the configured price format (e.g. ``"%.3f€/kWh"``) [D §Spot 5334-5344]."""
        fmt = self.details.get("format")
        return fmt if isinstance(fmt, str) and fmt else None

    @property
    def price_unit(self) -> str | None:
        """Return the unit token of the configured price format, or nothing."""
        fmt = self.price_format
        return _unit_of(fmt) if fmt else None

    @staticmethod
    def forecasts(payload: JsonValue | str) -> tuple[SpotForecast, ...]:  # type: ignore[valid-type]
        """Parse a ``getForecasts`` reply for this block."""
        return parse_spot_forecasts(payload)


@dataclass(frozen=True, slots=True, kw_only=True)
class PvForecastHour:
    """One hourly PV production prediction [D §PVProductionForecast 4823-4850]."""

    time: datetime
    energy_kwh: float


#: The day keys of a PVProductionForecast ``getForecasts`` reply [D §PV 4823-4850].
_PV_DAYS: Final[tuple[str, ...]] = ("today", "tomorrow", "after")


def parse_pv_forecasts(payload: JsonValue | str) -> Mapping[str, tuple[PvForecastHour, ...]]:  # type: ignore[valid-type]
    """Parse a ``getForecasts`` reply into the hourly predictions per day.

    The reply is a JSON **object** keyed ``today``/``tomorrow``/``after``, each a
    list of hourly ``{t, v}`` with ``t`` in Unix seconds and ``v`` in kWh
    [D §PVProductionForecast 4823-4850].  The document contradicts itself here — the
    prose one line above its own example says "JSON array" — and the example is the
    parseable statement, so the example rules [energy.md §PVProductionForecast].  A
    reply that is not that shape decodes to no forecast, unknown day keys are
    ignored, and a known day key holding anything but a list degrades to that day's
    empty list [S; vector ``ctl-en-009``].  All three documented days are always
    present in the result, so "no information for tomorrow" and "no forecast at all"
    stay tellable apart [S].
    """
    entry = _mapping(_loaded(payload))
    days: dict[str, tuple[PvForecastHour, ...]] = {}
    for day in _PV_DAYS:
        items = _items(entry.get(day)) if entry is not None else None
        if items is None:
            days[day] = ()
            continue
        hours: list[PvForecastHour] = []
        for item in items:
            hour = _mapping(item)
            if hour is None:
                continue
            moment = _unix(hour.get("t"))
            value = _number(hour.get("v"))
            if moment is None or value is None:
                continue
            hours.append(PvForecastHour(time=moment, energy_kwh=value))
        days[day] = tuple(hours)
    return days


class PVProductionForecast(Control):
    """The PVProductionForecast block: hourly predictions per day of its reply."""

    loxone_type: ClassVar[str] = "PVProductionForecast"

    @staticmethod
    def forecasts(payload: JsonValue | str) -> Mapping[str, tuple[PvForecastHour, ...]]:  # type: ignore[valid-type]
        """Parse this block's ``getForecasts`` reply."""
        return parse_pv_forecasts(payload)


@dataclass(frozen=True, slots=True, kw_only=True)
class WallboxManagerNode:
    """One node of a WallboxManager tree [D §WallboxManager 6450-6517]."""

    uuid: str
    node_type: str = ""
    title: str = ""
    icon: str = ""
    fuse_power: float | None = None
    actual_state: str | None = None
    limited_by_state: str | None = None
    ctrl_uuid: str | None = None
    children: tuple[WallboxManagerNode, ...] = ()


def _state_name(value: object) -> str | None:
    """Return the state-property name a node carries, or nothing when it does not."""
    return value if isinstance(value, str) and value else None


def parse_wallbox_manager_nodes(nodes: JsonValue) -> tuple[WallboxManagerNode, ...]:  # type: ignore[valid-type]
    """Parse the ``details.nodes`` array of a WallboxManager into a tree.

    Nodes are wallboxes or groups; a group carries the fuse budget in ``fuse``, and
    ``actualState`` / ``limitedByState`` name the live states — for **root-level
    nodes only**, a child must ask ``getNodeValue`` for its own values.  A missing
    ``ctrlUuid`` means the node's statistics come from its children
    [D §WallboxManager 6458-6495].  A node without a uuid is skipped [S].
    """
    items = _items(nodes)
    if items is None:
        return ()
    parsed: list[WallboxManagerNode] = []
    for item in items:
        entry = _mapping(item)
        if entry is None:
            continue
        node_uuid = entry.get("uuid")
        if not isinstance(node_uuid, str) or not node_uuid:
            continue
        parsed.append(
            WallboxManagerNode(
                uuid=node_uuid,
                node_type=_text(entry.get("nodeType")),
                title=_text(entry.get("title")),
                icon=_text(entry.get("icon")),
                fuse_power=_number(entry.get("fuse")),
                actual_state=_state_name(entry.get("actualState")),
                limited_by_state=_state_name(entry.get("limitedByState")),
                ctrl_uuid=_state_name(entry.get("ctrlUuid")),
                children=parse_wallbox_manager_nodes(entry.get("nodes")),
            )
        )
    return tuple(parsed)


class WallboxManager(Control):
    """The WallboxManager block: its typed node tree (reads only; writes are post-1.0)."""

    loxone_type: ClassVar[str] = "WallboxManager"

    @property
    def nodes(self) -> tuple[WallboxManagerNode, ...]:
        """Return the root nodes of this manager's tree."""
        return parse_wallbox_manager_nodes(self.details.get("nodes"))


class LoadManager(Control):
    """The LoadManager block: its load list and the two load bitmasks."""

    loxone_type: ClassVar[str] = "LoadManager"

    @property
    def mode(self) -> int | None:
        """Return the configured mode (0 overload, 1 peak, 2 peak-overload since 15.3)."""
        return _whole_number(self.details.get("mode"))

    @property
    def load_definitions(self) -> tuple[tuple[int, str, float | None, bool], ...]:
        """Return ``(id, name, power kW, hasStatus)`` per configured load.

        Index 0 is the first load that will be locked [D §LoadManager 4276-4291].
        """
        items = _items(self.details.get("loads"))
        if items is None:
            return ()
        definitions: list[tuple[int, str, float | None, bool]] = []
        for item in items:
            entry = _mapping(item)
            if entry is None:
                continue
            load_id = _whole_number(entry.get("id"))
            if load_id is None:
                continue
            definitions.append(
                (load_id, _text(entry.get("name")), _number(entry.get("power")), _flag(entry.get("hasStatus")) or False)
            )
        return tuple(definitions)

    @staticmethod
    def locked_loads(locked_mask: int) -> frozenset[int]:
        """Return the **list indices** of the loads the ``lockedLoads`` bitmask locks."""
        return load_manager_mask(locked_mask)

    @staticmethod
    def status_loads(status_mask: int) -> frozenset[int]:
        """Return the **list indices** of the loads the ``statusLoads`` bitmask reports.

        The status of a load is meaningful only when its ``hasStatus`` is true
        [D §LoadManager 4315-4322].
        """
        return load_manager_mask(status_mask)


def load_manager_mask(mask: int) -> frozenset[int]:
    """Return the zero-based load indices a LoadManager bitmask reports.

    "First Bit → First Load" counts from 1, so Bit 1 is ``0x01`` and names list
    index 0 — which matches "idx 0 is the first load that will be locked"
    [D §LoadManager 4276-4322; README §Bit bases].  The ``1 << n`` alternative is the
    single flip, in :func:`_named_bit_mask` [I — **LC-A.12-2**; ``ctl-en-005``].
    """
    return frozenset(position - 1 for position in _set_bit_positions(mask))


#: Control classes this module registers in the area registry [README §Registration]:
#: importing this module is what makes these Loxone type names resolvable.
TYPES: tuple[type[Control], ...] = (
    Meter,
    EnergyManager,
    EnergyManager2,
    PowerUnit,
    Wallbox2,
    Wallbox,
    EnergyFlowMonitor,
    SpotPriceOptimizer,
    PVProductionForecast,
    WallboxManager,
    LoadManager,
)
