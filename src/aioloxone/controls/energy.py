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
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import IntEnum, StrEnum
from typing import Any, ClassVar, Final

from aioloxone.contract import Command
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure.firmware import loxone_timestamp
from aioloxone.structure.model import Control, JsonValue
from aioloxone.structure.units import parse_format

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

_EMPTY_MAPPING: Mapping[str, JsonValue] = {}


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


def _flag(value: object) -> bool | None:
    """Read a value as a flag, keeping ``false``/``0`` as the fact that it is off.

    A real boolean is the fact itself; anything else is a number that is off exactly
    when it is zero, and a value that is no number at all is no information rather
    than "off" [README §Value reading rules 2 and 3].
    """
    if isinstance(value, bool):
        return value
    return (number := _number(value)) is not None and number != 0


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


def _is_set(value: object) -> bool:
    """Return :func:`_flag` for a field whose no-information reading is *off*.

    The flag fields of these read models carry no unknown state — a key that never
    arrived and a value that cannot be read both answer "not on", while ``false``
    and ``0`` stay the streamed fact that the thing is off [README §Value reading
    rule 1].
    """
    return _flag(value) or False


def _whole_or_zero(value: object) -> int:
    """Return an integral number, or ``0`` for a field that carries none."""
    return _whole_number(value) or 0


def _text(value: object) -> str:
    """Read a value as display text; anything unreadable becomes the empty string."""
    if isinstance(value, str):
        return value
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    return ""


def _non_empty_text(value: object) -> str | None:
    """Read an optional text field, keeping "absent" apart from "empty".

    The empty string is not a uuid, a state name or a user name, so it reads the same
    way as the missing key [README §Value reading rule 1].
    """
    return value if isinstance(value, str) and value else None


def _mapping(value: object) -> Mapping[str, JsonValue] | None:
    """Read a value as a JSON object, or nothing when it is not one."""
    if isinstance(value, Mapping):
        return value
    return None


def _items(value: object) -> Sequence[JsonValue] | None:
    """Read a value as a JSON list, or nothing when it is not one."""
    if isinstance(value, Sequence) and not isinstance(value, str | bytes):
        return value
    return None


def _loaded(payload: JsonValue | str) -> JsonValue:
    """Return the parsed payload, reading JSON text only when text was pushed.

    A payload that is not readable JSON is *no information* (``None``), which every
    parser below turns into its empty result: a corrupt stream never crashes a
    consumer [S energy.md §EnergyManager2].
    """
    if not isinstance(payload, str):
        return payload
    try:
        parsed: JsonValue = json.loads(payload)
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


# ---------------------------------------------------------------------------
# One table per wire record, one decoder for all of them.
#
# A record type carries exactly one table — model field, wire key, reader — and every
# record of this module is decoded by :func:`_decode_records`.  The wire key therefore
# appears once, the reading rules live in the shared readers above, and adding a field
# means adding a row instead of writing another loop body
# [energy.md §Improvements §5.3: capability tables, single source].


@dataclass(frozen=True, slots=True)
class _RecordField:
    """One column of a record table: the model field, the wire key, the reader.

    ``wire`` is a key path when the value sits inside a nested object.  ``required``
    marks a field the record cannot exist without: an item whose reader answers
    ``None`` there is skipped, so one corrupt entry never drops its neighbours [S].

    The readers are the module's shared value readers and, for a tree, the module's own
    child parser; ``Any`` in the reader type is the variance allowance that lets a
    parser typed for :data:`JsonValue` sit in the same table as a reader typed for
    ``object``.
    """

    field: str
    wire: str | tuple[str, ...]
    read: Callable[[Any], Any]
    required: bool = False


def _wire_value(entry: Mapping[str, JsonValue], wire: str | tuple[str, ...]) -> object:
    """Return the value ``wire`` names, following a key path through nested objects."""
    value: object = entry
    for key in (wire,) if isinstance(wire, str) else wire:
        step = _mapping(value)
        if step is None:
            return None
        value = step.get(key)
    return value


def _decode_records[RecordT](
    target: Callable[..., RecordT],
    items: Iterable[object],
    table: Sequence[_RecordField],
) -> tuple[RecordT, ...]:
    """Return one ``target`` per usable item, in wire order, mapped through ``table``.

    An item that is not a JSON object is skipped, and so is one whose value for a
    ``required`` column reads as no information [S].  This is the only record loop in
    the module: the field names, the wire keys and the reading rule of each record are
    the table that is passed in.
    """
    records: list[RecordT] = []
    for item in items:
        entry = _mapping(item)
        if entry is None:
            continue
        values: dict[str, Any] = {}
        for column in table:
            value = column.read(_wire_value(entry, column.wire))
            if value is None and column.required:
                break
            values[column.field] = value
        else:
            records.append(target(**values))
    return tuple(records)


def _decode_record[RecordT](
    target: Callable[..., RecordT],
    payload: object,
    table: Sequence[_RecordField],
) -> RecordT | None:
    """Return the single record ``payload`` carries, or nothing when it is no object."""
    records = _decode_records(target, [payload], table)
    return records[0] if records else None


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
    def from_details(cls, details: Mapping[str, JsonValue]) -> MeterType:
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


def meter_format(details: Mapping[str, JsonValue], state: str) -> str:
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


def _register(control: Control, state: str) -> MeterRegister | None:
    """Return the register for one advertised state, or nothing when it is not there.

    A state the block does not advertise carries no register at all — period totals
    are absent on old meters, which is missing material and not a zero total
    [D §Meter 4388-4430; energy.md §Improvements §5.1].
    """
    state_uuid = control.states.get(state)
    if not state_uuid:
        return None
    fmt = meter_format(control.details, state)
    return MeterRegister(
        state=state,
        state_uuid=state_uuid,
        role=_role_of(state),
        format=fmt,
        unit=_unit_of(fmt),
    )


def _registers_for(control: Control, states: Sequence[str]) -> tuple[MeterRegister, ...]:
    """Build one register per advertised state, in the order ``states`` lists them."""
    return tuple(register for state in states if (register := _register(control, state)) is not None)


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


def _open_ended_stamp(value: object) -> datetime | None:
    """Return the end of an active load, or nothing when it runs **without end**.

    ``activeUntil`` counts seconds since 2009 and ``0`` means active without end, so
    the falsy stamp is the open-ended reading — read as a timestamp it would invert
    the load view into "expired" [D §EnergyManager 2489-2490; vector ``ctl-en-012``].
    """
    seconds = _number(value)
    return None if seconds is None or seconds == 0 else loxone_timestamp(seconds)


#: :class:`ManagedLoad`: model field → wire key → reader [D §EnergyManager 2481-2496].
_MANAGED_LOAD_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("id", "id", _whole_number, required=True),
    _RecordField("is_active", "isActive", _is_set),
    _RecordField("is_preparing", "isPreparing", _is_set),
    _RecordField("active_until", "activeUntil", _open_ended_stamp),
    _RecordField("is_waiting_for_activation", "isWaitingforActivation", _is_set),
    _RecordField("is_permanent_on", "isPermanentOn", _is_set),
)


def parse_energy_manager_loads(payload: JsonValue | str) -> tuple[ManagedLoad, ...]:
    """Parse the EnergyManager ``loads`` text event into typed loads.

    The payload is a JSON array of ``{id, isActive, isPreparing, activeUntil,
    isWaitingforActivation, isPermanentOn}`` with ``activeUntil`` in seconds since
    2009 [D §EnergyManager 2481-2496].  Anything that is not that shape decodes to
    the empty tuple, and one unusable item is skipped without losing the others
    [S].
    """
    return _decode_records(ManagedLoad, _items(_loaded(payload)) or (), _MANAGED_LOAD_FIELDS)


def _load_definition(entry: Mapping[str, JsonValue]) -> tuple[int, str, int] | None:
    """Return ``(id, name, minOnTime)`` for one configured load, or nothing.

    A load without an id is not addressable, so it is not a load at all; ``minOnTime``
    of 0 means *no trigger*, which is a value and not absence
    [D §EnergyManager 2471-2475].
    """
    load_id = _whole_number(entry.get("id"))
    return None if load_id is None else (load_id, _text(entry.get("name")), _whole_or_zero(entry.get("minOnTime")))


def _configured_loads[DefinitionT](
    details: Mapping[str, JsonValue],
    read: Callable[[Mapping[str, JsonValue]], DefinitionT | None],
) -> tuple[DefinitionT, ...]:
    """Return one entry per usable ``details.loads`` item, in file order."""
    return tuple(
        definition
        for item in _items(details.get("loads")) or ()
        if (entry := _mapping(item)) is not None and (definition := read(entry)) is not None
    )


class EnergyManager(Control):
    """The v1 EnergyManager: its configured loads and its ``loads`` status event."""

    loxone_type: ClassVar[str] = "EnergyManager"

    @property
    def load_definitions(self) -> tuple[tuple[int, str, int], ...]:
        """Return ``(id, name, minOnTime seconds)`` per configured load."""
        return _configured_loads(self.details, _load_definition)

    def load_status(self, payload: JsonValue | str) -> tuple[ManagedLoad, ...]:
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


#: :class:`ManagedLoad2`: model field → wire key → reader [D §EnergyManager2 2545-2572].
#: ``ppwr`` and ``hasActual`` exist only since 15.1, so both read as no information
#: when an older device leaves them out.
_MANAGED_LOAD2_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("uuid", "uuid", _non_empty_text, required=True),
    _RecordField("id", "id", _whole_or_zero),
    _RecordField("prio", "prio", _whole_or_zero),
    _RecordField("name", "name", _text),
    _RecordField("icon", "icon", _text),
    _RecordField("power", "pwr", _number),
    _RecordField("provided_power", "ppwr", _number),
    _RecordField("has_actual", "hasActual", _flag),
    _RecordField("active", "active", _is_set),
    _RecordField("activated_manually", "activatedManually", _is_set),
    _RecordField("deactivated_manually", "deactivatedManually", _is_set),
    _RecordField("minimum_active_until", "minimumActiveUntil", loxone_timestamp),
    _RecordField("active_due_to_daily_runtime", "activeDueToDailyRuntime", _is_set),
)


def parse_energy_manager2_loads(payload: JsonValue | str) -> tuple[ManagedLoad2, ...]:
    """Parse the EnergyManager2 ``loads`` text event into typed loads.

    ``power`` is the actually used power — it equals the provided power when the
    manager cannot know more — and ``provided_power``/``has_actual`` exist since
    15.1; ``minimumActiveUntil`` counts seconds since 2009 [D §EnergyManager2
    2545-2572].  A malformed payload decodes to the empty tuple: a corrupt stream
    never crashes a consumer [S].  A load without a ``uuid`` is skipped: it is the
    load's address, not a label [S].
    """
    return _decode_records(ManagedLoad2, _items(_loaded(payload)) or (), _MANAGED_LOAD2_FIELDS)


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

    def load_status(self, payload: JsonValue | str) -> tuple[ManagedLoad2, ...]:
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
    def meter_refs(self) -> Mapping[str, JsonValue]:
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


#: :class:`WallboxSession`: model field → wire key → reader [D §Wallbox2 6372-6390].
_WALLBOX_SESSION_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("connect", "connect", _unix),
    _RecordField("disconnect", "disconnect", _unix),
    _RecordField("start", "start", _unix),
    _RecordField("energy", "energy", _number),
    _RecordField("power", "power", _number),
    _RecordField("user", "user", _non_empty_text),
    _RecordField("price", "price", _price),
    _RecordField("ext_authority", "extAuthority", _non_empty_text),
)


def parse_wallbox_session(payload: JsonValue | str) -> WallboxSession | None:
    """Parse the ``session`` JSON object of a charging session, or nothing at all.

    Timestamps are Unix seconds [D §Wallbox2 6372-6390].  A ``price`` of -1337 is
    the documented "no price identifier" sentinel since 15.1 and stays no
    information, not a negative number [vector ``ctl-en-004``]; the same sentinel
    applies to the ``pricePerHour`` and ``pricePerkWh`` states
    (:data:`NO_PRICE_SENTINEL`).  ``extAuthority`` is optional and since 15.2.  A
    payload that is not the documented object decodes to *no session*.
    """
    return _decode_record(WallboxSession, _loaded(payload), _WALLBOX_SESSION_FIELDS)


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
    def charge_modes(self) -> tuple[Mapping[str, JsonValue], ...]:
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

    def session(self, payload: JsonValue | str) -> WallboxSession | None:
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


def _node_type(value: object) -> EnergyFlowNodeType | None:
    """Return the node type a ``nodeType`` value names, or nothing when it is unknown.

    The stored spelling is the document's camel-case one; the lookup folds case, so
    a project file or a caller writing ``grid`` gets the same answer [S].
    """
    if not isinstance(value, str) or not value:
        return None
    wanted = value.strip().lower()
    return next((member for member in EnergyFlowNodeType if member.value.lower() == wanted), None)


def parse_energy_flow_nodes(nodes: JsonValue) -> tuple[EnergyFlowNode, ...]:
    """Parse the ``details.nodes`` array of an EnergyFlowMonitor into a tree.

    Children keep the order the structure file lists them.  A node without a uuid
    cannot be addressed by ``getNodeValue``, so it is skipped together with anything
    that is not an object [S]; ``actualEfmState`` belongs to root-level nodes only —
    a child must never be read through its parent's state [D §EnergyFlowMonitor
    2680-2686].
    """
    return _decode_records(EnergyFlowNode, _items(nodes) or (), _ENERGY_FLOW_NODE_FIELDS)


#: :class:`EnergyFlowNode`: model field → wire key → reader [D §EnergyFlowMonitor
#: 2669-2694].  The child list has the same shape as its parent, so that row is this
#: module's own parser.
_ENERGY_FLOW_NODE_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("uuid", "uuid", _non_empty_text, required=True),
    _RecordField("node_type", "nodeType", _node_type),
    _RecordField("title", "title", _text),
    _RecordField("icon", "icon", _text),
    _RecordField("ctrl_uuid", "ctrlUuid", _non_empty_text),
    _RecordField("actual_efm_state", "actualEfmState", _non_empty_text),
    _RecordField("children", "nodes", parse_energy_flow_nodes),
)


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
    """Return the node with this node uuid, searching depth-first [S energy.md §EFM].

    The walk is iterative on an explicit pending list: a structure file may nest nodes
    several levels deep, and a recursive search would spend one Python frame per level
    before it could answer "not here".
    """
    pending = list(nodes)
    while pending:
        node = pending.pop(0)
        if node.uuid == uuid:
            return node
        pending[0:0] = node.children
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


#: :class:`SpotForecast`: model field → wire key → reader [D §SpotPriceOptimizer
#: 5379-5391].  ``s`` and ``e`` are Unix UTC seconds, not seconds since 2009.
_SPOT_FORECAST_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("id", "u", _non_empty_text, required=True),
    _RecordField("value", "v", _number, required=True),
    _RecordField("start", "s", _unix, required=True),
    _RecordField("end", "e", _unix, required=True),
    _RecordField("planned", "planned", _flag),
)


def parse_spot_forecasts(payload: JsonValue | str) -> tuple[SpotForecast, ...]:
    """Parse a ``getForecasts`` reply: a JSON array of ``{u, v, s, e, planned?}``.

    ``s`` and ``e`` are Unix UTC seconds [D §SpotPriceOptimizer 5379-5391].  A reply
    that is not that shape, and any item without a usable id, value and span,
    decodes to no forecast rather than to a partial guess [S].
    """
    return _decode_records(SpotForecast, _items(_loaded(payload)) or (), _SPOT_FORECAST_FIELDS)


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
    def forecasts(payload: JsonValue | str) -> tuple[SpotForecast, ...]:
        """Parse a ``getForecasts`` reply for this block."""
        return parse_spot_forecasts(payload)


@dataclass(frozen=True, slots=True, kw_only=True)
class PvForecastHour:
    """One hourly PV production prediction [D §PVProductionForecast 4823-4850]."""

    time: datetime
    energy_kwh: float


#: The day keys of a PVProductionForecast ``getForecasts`` reply [D §PV 4823-4850].
_PV_DAYS: Final[tuple[str, ...]] = ("today", "tomorrow", "after")


#: :class:`PvForecastHour`: model field → wire key → reader [D §PVProductionForecast
#: 4823-4850].  ``t`` is Unix seconds and ``v`` the predicted kWh.
_PV_HOUR_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("time", "t", _unix, required=True),
    _RecordField("energy_kwh", "v", _number, required=True),
)


def parse_pv_forecasts(payload: JsonValue | str) -> Mapping[str, tuple[PvForecastHour, ...]]:
    """Parse a ``getForecasts`` reply into the hourly predictions per day.

    The reply is a JSON **object** keyed ``today``/``tomorrow``/``after``, each a
    list of hourly ``{t, v}`` with ``t`` in Unix seconds and ``v`` in kWh
    [D §PVProductionForecast 4823-4850].  The document contradicts itself here — the
    prose one line above its own example says "JSON array" — and the example is the
    parseable statement, so the example rules [energy.md §PVProductionForecast].  A
    reply that is not that object — a bare array included — answers the **empty
    mapping**: no forecast at all, which stays tellable apart from the three
    documented days with nothing in them, because that answer carries the three keys
    [S; vector ``ctl-en-009``].  Unknown day keys are ignored and a known day key
    holding anything but a list degrades to that day's empty list [S].
    """
    entry = _mapping(_loaded(payload))
    if entry is None:
        return {}
    return {day: _decode_records(PvForecastHour, _items(entry.get(day)) or (), _PV_HOUR_FIELDS) for day in _PV_DAYS}


class PVProductionForecast(Control):
    """The PVProductionForecast block: hourly predictions per day of its reply."""

    loxone_type: ClassVar[str] = "PVProductionForecast"

    @staticmethod
    def forecasts(payload: JsonValue | str) -> Mapping[str, tuple[PvForecastHour, ...]]:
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


def parse_wallbox_manager_nodes(nodes: JsonValue) -> tuple[WallboxManagerNode, ...]:
    """Parse the ``details.nodes`` array of a WallboxManager into a tree.

    Nodes are wallboxes or groups; a group carries the fuse budget in ``fuse``, and
    ``actualState`` / ``limitedByState`` name the live states — for **root-level
    nodes only**, a child must ask ``getNodeValue`` for its own values.  A missing
    ``ctrlUuid`` means the node's statistics come from its children
    [D §WallboxManager 6458-6495].  A node without a uuid is skipped [S].
    """
    return _decode_records(WallboxManagerNode, _items(nodes) or (), _WALLBOX_MANAGER_NODE_FIELDS)


#: :class:`WallboxManagerNode`: model field → wire key → reader [D §WallboxManager
#: 6458-6495].  ``fuse`` is the group's budget in kW and the two ``…State`` rows name
#: live states; the child list has the same shape as its parent, so that row is this
#: module's own parser.
_WALLBOX_MANAGER_NODE_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("uuid", "uuid", _non_empty_text, required=True),
    _RecordField("node_type", "nodeType", _text),
    _RecordField("title", "title", _text),
    _RecordField("icon", "icon", _text),
    _RecordField("fuse_power", "fuse", _number),
    _RecordField("actual_state", "actualState", _non_empty_text),
    _RecordField("limited_by_state", "limitedByState", _non_empty_text),
    _RecordField("ctrl_uuid", "ctrlUuid", _non_empty_text),
    _RecordField("children", "nodes", parse_wallbox_manager_nodes),
)


class WallboxManager(Control):
    """The WallboxManager block: its typed node tree (reads only; writes are post-1.0)."""

    loxone_type: ClassVar[str] = "WallboxManager"

    @property
    def nodes(self) -> tuple[WallboxManagerNode, ...]:
        """Return the root nodes of this manager's tree."""
        return parse_wallbox_manager_nodes(self.details.get("nodes"))


def _managed_load_definition(entry: Mapping[str, JsonValue]) -> tuple[int, str, float | None, bool] | None:
    """Return ``(id, name, power, hasStatus)`` for one configured load, or nothing.

    ``hasStatus`` gates the ``statusLoads`` mask: the status of a load means nothing
    unless the load reports one [D §LoadManager 4292-4322].
    """
    load_id = _whole_number(entry.get("id"))
    return (
        None
        if load_id is None
        else (load_id, _text(entry.get("name")), _number(entry.get("power")), _is_set(entry.get("hasStatus")))
    )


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
        return _configured_loads(self.details, _managed_load_definition)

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
