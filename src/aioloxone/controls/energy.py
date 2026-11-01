"""Energy controls: meters, power units, wallboxes and the energy managers.

 Filled by work package A.12 (prompts README §2 file ownership). Every state name, command word and payload shape here
comes from *Structure File* v17 [D] unless tagged otherwise; the fork's "run the Meter register loop over every energy
block" (fork ``sensor.py:187`` ``METER_FAMILY_TYPES``, finding F#19 / R4 §1 item 5) found no registers on
``EnergyManager2``, ``PowerUnit`` or ``Wallbox`` — it is fiction and is not ported. Each block is modelled from its
own documented states instead. Command builders here are *action words* (``str``); consumers wrap them in
``aioloxone.contract.Command(uuid, action)``. Writes to energy blocks (``setMinSoc``, Wallbox2 control) are out of
scope for 1.0 (WP-A.12); only the state-request commands of the Energy Flow Monitor have builders.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import IntEnum, StrEnum
from typing import TYPE_CHECKING, ClassVar, Final

from aioloxone.contract import Command
from aioloxone.protocol.timebase import loxone_time_from_2009_epoch
from aioloxone.structure.model import Control
from aioloxone.structure.units import clean_unit

if TYPE_CHECKING:
    from aioloxone.structure.model import JsonValue

__all__ = [
    "TYPES",
    "EnergyFlowMonitor",
    "EnergyFlowNode",
    "EnergyFlowNodeType",
    "EnergyManager",
    "EnergyManager2",
    "EnergyRole",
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

#: [D] Fallback format when a Meter detail carries none (fork
#: ``sensor.py:157`` ``METER_DEFAULT_FORMAT``, structure file Meter section:
#: "totalFormatNeg unavailable if unidirectional" — old structures lack it).
METER_DEFAULT_FORMAT: Final = "%.1f"


def _opt_str(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _opt_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def _opt_int(value: object) -> int | None:
    number = _opt_float(value)
    return int(number) if number is not None else None


def _opt_bool(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _json_value(payload: JsonValue | str) -> JsonValue:
    """Accept an already-parsed payload or its JSON text [D: the loads payloads are text states]."""
    if isinstance(payload, str):
        try:
            parsed: JsonValue = json.loads(payload)
        except (json.JSONDecodeError, ValueError):
            return None
        return parsed
    return payload


class EnergyRole(StrEnum):
    """What one Meter register means: the neutral role, replacing fork ``sensor.py:138-143``."""

    POWER = "power"
    ENERGY_TOTAL = "energy_total"
    ENERGY_EXPORT = "energy_export"
    STORAGE_PERCENT = "storage_percent"


class MeterType(StrEnum):
    """``details.type`` of a Meter [D since 13.01: unidirectional, bidirectional, storage, legacy].

    Missing or empty is the documented default unidirectional; free-form values
    seen on old meters ("Module Meter", fork ``sensor.py:546``) map to
    :attr:`LEGACY` [O, old fork].
    """

    UNIDIRECTIONAL = "unidirectional"
    BIDIRECTIONAL = "bidirectional"
    STORAGE = "storage"
    LEGACY = "legacy"

    @classmethod
    def from_details(cls, details: Mapping[str, JsonValue]) -> MeterType:
        """Missing or empty is unidirectional (the documented default) [D]."""
        raw = details.get("type")
        if not isinstance(raw, str) or not raw:
            return cls.UNIDIRECTIONAL
        try:
            return cls(raw)
        except ValueError:
            return cls.LEGACY


@dataclass(frozen=True, slots=True, kw_only=True)
class MeterRegister:
    """One advertised Meter register: what it is, where it streams and how to render it."""

    state: str
    state_uuid: str
    role: EnergyRole
    format: str
    unit: str


_METER_FORMAT_KEYS: Final[Mapping[str, tuple[str, ...]]] = {
    # state -> format detail keys, tried in order [D structure file Meter;
    # the totalNeg chain totalFormatNeg -> totalFormat -> "%.1f" is
    # documented since 13.01, port of fork sensor.py:144-166].
    "actual": ("actualFormat",),
    "total": ("totalFormat",),
    "totalNeg": ("totalFormatNeg", "totalFormat"),
    "storage": ("storageFormat",),
    "totalDay": ("totalFormat",),
    "totalWeek": ("totalFormat",),
    "totalMonth": ("totalFormat",),
    "totalYear": ("totalFormat",),
    "totalNegDay": ("totalFormatNeg", "totalFormat"),
    "totalNegWeek": ("totalFormatNeg", "totalFormat"),
    "totalNegMonth": ("totalFormatNeg", "totalFormat"),
    "totalNegYear": ("totalFormatNeg", "totalFormat"),
}

_METER_ROLES: Final[Mapping[str, EnergyRole]] = {
    # actual = power/measurement, total = energy/total_increasing: observed
    # on the maintainer's 7 legacy meters [O, fork sensor.py:138-160];
    # period totals are documented Meter states [D since 13.01].
    "actual": EnergyRole.POWER,
    "total": EnergyRole.ENERGY_TOTAL,
    "totalNeg": EnergyRole.ENERGY_EXPORT,
    "storage": EnergyRole.STORAGE_PERCENT,
    "totalDay": EnergyRole.ENERGY_TOTAL,
    "totalWeek": EnergyRole.ENERGY_TOTAL,
    "totalMonth": EnergyRole.ENERGY_TOTAL,
    "totalYear": EnergyRole.ENERGY_TOTAL,
    "totalNegDay": EnergyRole.ENERGY_EXPORT,
    "totalNegWeek": EnergyRole.ENERGY_EXPORT,
    "totalNegMonth": EnergyRole.ENERGY_EXPORT,
    "totalNegYear": EnergyRole.ENERGY_EXPORT,
}

#: Canonical register order (structure-file state order, fork
#: ``METER_STATE_CLASSES`` insertion order): output never depends on the
#: structure file's key order.
METER_REGISTER_ORDER: Final = (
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


def meter_format(details: Mapping[str, JsonValue], state: str) -> str:
    """Return the Loxone format string of one meter register [D].

    Ports the fallback chain of fork ``sensor.py:161``: ``totalFormatNeg`` → ``totalFormat`` → ``"%.1f"``; other
    registers use their own detail key and fall back to ``"%.1f"`` when it is missing (old structures and
    unidirectional meters have no ``totalFormatNeg``).
    """
    for key in _METER_FORMAT_KEYS.get(state, ()):
        value = details.get(key)
        if isinstance(value, str):
            return value
    return METER_DEFAULT_FORMAT


def meter_registers(meter: Control) -> tuple[MeterRegister, ...]:
    """Return the registers a meter-like control actually advertises.

    Only states present in ``control.states`` yield a register, so a legacy meter with just ``actual`` + ``total``
    stays exactly that [O, the maintainer's 7 meters]. Works for :class:`Meter` and for the Wallbox2 meter registers
    (its details "see Meter", using ``actual`` + ``total`` [D]).
    """
    details = meter.details
    registers: list[MeterRegister] = []
    for state in METER_REGISTER_ORDER:
        role = _METER_ROLES[state]
        state_uuid = meter.states.get(state)
        if not state_uuid:
            continue
        fmt = meter_format(details, state)
        registers.append(
            MeterRegister(
                state=state,
                state_uuid=state_uuid,
                role=role,
                format=fmt,
                unit=clean_unit(fmt),
            )
        )
    return tuple(registers)


def storage_percent(storage: float | None, storage_max: float | None) -> float | None:
    """Storage level in percent: ``details.storageMax`` is 100 % filled [D].

    ``None`` when either value is missing or ``storageMax`` is not positive (a storage meter without the detail
    cannot render a percent). The value is *not* clamped — Loxone can report over-full storage. Unverified on
    hardware: LC-A.12-1 (a volunteer with a storage meter).
    """
    if storage is None or storage_max is None or storage_max <= 0:
        return None
    return storage / storage_max * 100


class Meter(Control):
    """The Loxone ``Meter`` block [D]."""

    loxone_type: ClassVar[str] = "Meter"

    @property
    def meter_type(self) -> MeterType:
        """The ``details.type`` classification (uni/bi/storage/legacy) [D]."""
        return MeterType.from_details(self.details)

    @property
    def registers(self) -> tuple[MeterRegister, ...]:
        """Every advertised register with role, format and unit."""
        return meter_registers(self)

    @property
    def storage_max(self) -> float | None:
        """``details.storageMax``: the value that equals 100 % storage [D]."""
        return _opt_float(self.details.get("storageMax"))

    def storage_level_percent(self, storage: float | None) -> float | None:
        """Percent for a raw ``storage`` state value [D, LC-A.12-1]."""
        return storage_percent(storage, self.storage_max)


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagedLoad:
    """One load of an (v1) ``EnergyManager``: details merged with the live ``loads`` status [D]."""

    id: int
    name: str = ""
    min_on_time_seconds: int = 0
    is_active: bool = False
    is_preparing: bool = False
    active_until: datetime | None = None
    """Seconds since 2009 UTC in the payload; 0 / missing (active without end) becomes ``None`` [D]."""
    is_waiting_for_activation: bool = False
    is_permanent_on: bool = False


def _loads_mapping(payload: JsonValue) -> list[JsonValue]:
    value = _json_value(payload)
    return value if isinstance(value, list) else []


def parse_energy_manager_loads(payload: JsonValue | str) -> tuple[ManagedLoad, ...]:
    """Parse the ``loads`` JSON TextEvent of an ``EnergyManager`` (v1) [D].

    Malformed payloads yield ``()`` (a corrupt stream never crashes a consumer [policy, fork PC-16 discipline]).
    """
    loads: list[ManagedLoad] = []
    for item in _loads_mapping(payload):
        if not isinstance(item, Mapping):
            continue
        ident = _opt_int(item.get("id"))
        if ident is None:
            continue
        active_until = _opt_int(item.get("activeUntil"))
        loads.append(
            ManagedLoad(
                id=ident,
                is_active=bool(item.get("isActive")),
                is_preparing=bool(item.get("isPreparing")),
                active_until=loxone_time_from_2009_epoch(active_until) if active_until else None,
                is_waiting_for_activation=bool(item.get("isWaitingforActivation")),
                is_permanent_on=bool(item.get("isPermanentOn")),
            )
        )
    return tuple(loads)


class EnergyManager(Control):
    """``EnergyManager`` (v1) [D]: ``currentPower``, ``currentBat``, ``loads``.

    The fork ran the Meter loop over it and found nothing — fiction, not ported [R4 §1 item 5].
    """

    loxone_type: ClassVar[str] = "EnergyManager"

    @property
    def load_definitions(self) -> tuple[tuple[int, str, int], ...]:
        """``details.loads``: ``(id, name, min_on_time_seconds)`` per load [D]."""
        definitions: list[tuple[int, str, int]] = []
        for item in _loads_mapping(self.details.get("loads")):
            if not isinstance(item, Mapping):
                continue
            ident = _opt_int(item.get("id"))
            if ident is None:
                continue
            definitions.append((ident, _opt_str(item.get("name")) or "", _opt_int(item.get("minOnTime")) or 0))
        return tuple(definitions)

    def load_status(self, payload: JsonValue | str) -> tuple[ManagedLoad, ...]:
        """Parse this manager's ``loads`` state payload [D]."""
        return parse_energy_manager_loads(payload)


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagedLoad2:
    """One load of an ``EnergyManager2`` ``loads`` JSON TextEvent [D]."""

    uuid: str
    id: int = 0
    prio: int = 0
    name: str = ""
    icon: str = ""
    power: float | None = None
    """``pwr``: actual used power; equals the provided power when the manager does not know the load's state [D]."""
    provided_power: float | None = None
    """``ppwr`` [D since 15.1]."""
    has_actual: bool | None = None
    """``hasActual``: True when the manager knows the load status [D 15.1]."""
    active: bool = False
    activated_manually: bool = False
    deactivated_manually: bool = False
    minimum_active_until: datetime | None = None
    """``minimumActiveUntil``: seconds since 2009 UTC; 0 → ``None`` [D]."""
    active_due_to_daily_runtime: bool = False


def parse_energy_manager2_loads(payload: JsonValue | str) -> tuple[ManagedLoad2, ...]:
    """Parse the ``loads`` JSON TextEvent of an ``EnergyManager2`` [D].

    Malformed payloads yield ``()``.
    """
    loads: list[ManagedLoad2] = []
    for item in _loads_mapping(payload):
        if not isinstance(item, Mapping):
            continue
        uuid = _opt_str(item.get("uuid"))
        if not uuid:
            continue
        minimum_until = _opt_int(item.get("minimumActiveUntil"))
        loads.append(
            ManagedLoad2(
                uuid=uuid,
                id=_opt_int(item.get("id")) or 0,
                prio=_opt_int(item.get("prio")) or 0,
                name=_opt_str(item.get("name")) or "",
                icon=_opt_str(item.get("icon")) or "",
                power=_opt_float(item.get("pwr")),
                provided_power=_opt_float(item.get("ppwr")),
                has_actual=_opt_bool(item.get("hasActual")),
                active=bool(item.get("active")),
                activated_manually=bool(item.get("activatedManually")),
                deactivated_manually=bool(item.get("deactivatedManually")),
                minimum_active_until=loxone_time_from_2009_epoch(minimum_until) if minimum_until else None,
                active_due_to_daily_runtime=bool(item.get("activeDueToDailyRuntime")),
            )
        )
    return tuple(loads)


class EnergyManager2(Control):
    """``EnergyManager2`` (Gen.

    2) [D]: grid/storage/production power, storage SoC and the managed loads. Its states are ``Gpwr``, ``Spwr``,
    ``Ppwr``, ``Ssoc``, ``MinSoc``, ``MaxSpwr``, ``loads`` — the Meter register set does not exist here [D; fork
    fiction F#19, LC-A.12-2].
    """

    loxone_type: ClassVar[str] = "EnergyManager2"

    @property
    def min_soc_locked(self) -> bool:
        """``details.MinSocLocked``: MinSoc is driven by logic [D]."""
        return bool(self.details.get("MinSocLocked"))

    @property
    def max_spwr_locked(self) -> bool:
        """``details.MaxSpwrLocked``: MaxSpwr is driven by logic [D]."""
        return bool(self.details.get("MaxSpwrLocked"))

    @property
    def has_storage_soc(self) -> bool:
        """``details.HasSsoc``: the Ssoc input is connected and valid [D]."""
        return bool(self.details.get("HasSsoc"))

    @property
    def has_storage_power(self) -> bool:
        """``details.HasSpwr``: the Spwr input is connected and valid [D]."""
        return bool(self.details.get("HasSpwr"))

    def load_status(self, payload: JsonValue | str) -> tuple[ManagedLoad2, ...]:
        """Parse this manager's ``loads`` state payload [D]."""
        return parse_energy_manager2_loads(payload)


class PowerUnitFlag(IntEnum):
    """Bits of the ``deviceInfo`` bitmask of a ``PowerUnit`` [D], numbered as the structure file numbers them.

    The member values are the structure-file "Bit n" numbers; whether Loxone
    means ``1 << n`` or ``1 << (n-1)`` is unverified on hardware (LC-A.12-2) —
    :func:`device_info_flags` is the one decoding site.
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
    """Decode a ``deviceInfo`` bitmask; the documented "Bit n" means ``1 << n`` [D].

    Whether Loxone numbers the structure-file bits from 0 or 1 is unverified on
    hardware (LC-A.12-2).  Unknown bits are dropped.
    """
    return frozenset(flag for flag in PowerUnitFlag if device_info & (1 << flag.value))


def fuse_outputs(fuse: int) -> frozenset[int]:
    """Return the output numbers whose fuse has fallen (``fuse`` bit n ↔ output n, outputs start at 1) [D, I].

    PowerUnit outputs are numbered from 1, not 0 [D]; the bit base itself is
    unverified (LC-A.12-2).
    """
    return frozenset(bit for bit in range(1, 8) if fuse & (1 << bit))


def supply_time_remaining(supply_time: int | None) -> datetime | None:
    """``supplyTimeRemaining`` as aware UTC: a Unix timestamp, 0 means unknown / not applicable [D]."""
    if supply_time is None or supply_time <= 0:
        return None
    return datetime.fromtimestamp(supply_time, tz=UTC)


class PowerUnit(Control):
    """``PowerUnit`` (power supply & backup) with its own states, not Meter registers [D].

    States: ``outputPower``, ``CP1``-``CP7``, the ``fuse`` and ``deviceInfo``
    bitmasks, ``supplyTimeRemaining``, ``batteryStateOfCharge``. The fork's
    Meter loop finds nothing here [D; fiction F#19, LC-A.12-2].
    """

    loxone_type: ClassVar[str] = "PowerUnit"

    @property
    def outputs(self) -> tuple[str, ...]:
        """``details.Outputs``: names per output, index = output number - 1, empty marks unused [D]."""
        raw = self.details.get("Outputs")
        if not isinstance(raw, list):
            return ()
        return tuple(item if isinstance(item, str) else "" for item in raw)

    @property
    def supply_mode(self) -> int | None:
        """``details.supplyMode``: 0 power-supply and backup, 1 supply only [D]."""
        return _opt_int(self.details.get("supplyMode"))

    @property
    def meter_refs(self) -> Mapping[str, JsonValue]:
        """``details.meterRefs``: meter id (0 total, 1-7 CP1-CP7) to sub-control [D]."""
        raw = self.details.get("meterRefs")
        return raw if isinstance(raw, Mapping) else {}

    def fuses(self, fuse: int) -> frozenset[int]:
        """Fallen-fuse output numbers for a raw ``fuse`` state value [D]."""
        return fuse_outputs(fuse)

    def flags(self, device_info: int) -> frozenset[PowerUnitFlag]:
        """Return decoded ``deviceInfo`` flags for a raw state value [D]."""
        return device_info_flags(device_info)


@dataclass(frozen=True, slots=True, kw_only=True)
class WallboxSession:
    """The ``session`` JSON object of a Wallbox2 charging session [D].

    ``connect``/``disconnect``/``start`` are Unix timestamps; ``price`` is ``None`` for the documented "no price
    identifier" sentinel ``-1337`` [D since 15.1].
    """

    connect: datetime | None = None
    disconnect: datetime | None = None
    start: datetime | None = None
    energy: float | None = None
    power: float | None = None
    user: str | None = None
    price: float | None = None
    ext_authority: str | None = None
    """``extAuthority``: name of the OCPP plugin that approved the session [D since 15.2]."""


#: [D since 15.1] Wallbox2 price fields use this sentinel for "no price".
NO_PRICE_IDENTIFIER: Final = -1337


def _unix_or_none(value: object) -> datetime | None:
    seconds = _opt_float(value)
    if seconds is None or seconds <= 0:
        return None
    return datetime.fromtimestamp(seconds, tz=UTC)


def parse_wallbox_session(payload: JsonValue | str) -> WallboxSession | None:
    """Parse the Wallbox2 ``session`` state (a JSON object) [D].

    Returns ``None`` for a malformed payload — a truncated JSON never crashes a consumer. Tracker sub-control session
    history lines use the same fields [D].
    """
    value = _json_value(payload)
    if not isinstance(value, Mapping):
        return None
    price = _opt_float(value.get("price"))
    return WallboxSession(
        connect=_unix_or_none(value.get("connect")),
        disconnect=_unix_or_none(value.get("disconnect")),
        start=_unix_or_none(value.get("start")),
        energy=_opt_float(value.get("energy")),
        power=_opt_float(value.get("power")),
        user=_opt_str(value.get("user")),
        price=None if price is None or price == NO_PRICE_IDENTIFIER else price,
        ext_authority=_opt_str(value.get("extAuthority")),
    )


class Wallbox2(Control):
    """``Wallbox2`` (Wallbox Gen. 2) [D].

    The Meter registers ``actual`` + ``total`` plus ``connected``, ``enabled``,
    ``active``, ``mode``, ``limit`` and the ``session`` JSON state. Which wire
    type name a Miniserver actually sends (``Wallbox2`` vs the fork's
    ``Wallbox``) is unverified: LC-A.12-3.
    """

    loxone_type: ClassVar[str] = "Wallbox2"

    @property
    def min_power(self) -> float | None:
        """``details.min``: minimum allowed charging power [kW] [D]."""
        return _opt_float(self.details.get("min"))

    @property
    def max_power(self) -> float | None:
        """``details.max``: maximum allowed charging power [kW] [D]."""
        return _opt_float(self.details.get("max"))

    @property
    def charge_modes(self) -> tuple[Mapping[str, JsonValue], ...]:
        """``details.modes``: the configurable charging modes [D]."""
        raw = self.details.get("modes")
        if not isinstance(raw, list):
            return ()
        return tuple(item for item in raw if isinstance(item, Mapping))

    @property
    def manager_uuid(self) -> str | None:
        """``details.manager``: uuid of the Wallbox Energy Manager [D since 14.5]."""
        return _opt_str(self.details.get("manager"))

    def registers(self) -> tuple[MeterRegister, ...]:
        """Return the advertised meter registers (``actual`` + ``total`` [D])."""
        return meter_registers(self)

    def session(self, payload: JsonValue | str) -> WallboxSession | None:
        """Parse a raw ``session`` state value [D]."""
        return parse_wallbox_session(payload)


class Wallbox(Wallbox2):
    """Same Gen. 2 block under the older spelling of the wire type name.

    The old fork saw ``"Wallbox"`` in structure files; the structure file
    document names the type ``Wallbox2`` — which one the Miniserver sends is
    unverified, so both names are registered [I, LC-A.12-3].
    """

    loxone_type: ClassVar[str] = "Wallbox"


class EnergyFlowNodeType(StrEnum):
    """``nodeType`` of an Energy Flow Monitor node [D]."""

    GRID = "Grid"
    STORAGE = "Storage"
    PRODUCTION = "Production"
    LOAD = "Load"
    WALLBOX = "Wallbox"
    GROUP = "Group"


@dataclass(frozen=True, slots=True, kw_only=True)
class EnergyFlowNode:
    """One node of the Energy Flow Monitor tree [D].

    ``actual_efm_state`` names the control state carrying this node's live value and exists only for root-level
    nodes; child nodes are polled with ``getNodeValue``. A missing ``ctrl_uuid`` means the node's statistics come from
    its children [D].
    """

    uuid: str
    node_type: EnergyFlowNodeType | None
    title: str = ""
    icon: str = ""
    ctrl_uuid: str | None = None
    actual_efm_state: str | None = None
    children: tuple[EnergyFlowNode, ...] = ()


def _parse_flow_nodes(value: JsonValue) -> tuple[EnergyFlowNode, ...]:
    if not isinstance(value, list):
        return ()
    nodes: list[EnergyFlowNode] = []
    for item in value:
        if not isinstance(item, Mapping):
            continue
        uuid = _opt_str(item.get("uuid"))
        if not uuid:
            continue
        raw_type = _opt_str(item.get("nodeType"))
        node_type: EnergyFlowNodeType | None = None
        if raw_type is not None:
            try:
                node_type = EnergyFlowNodeType(raw_type)
            except ValueError:
                node_type = None
        nodes.append(
            EnergyFlowNode(
                uuid=uuid,
                node_type=node_type,
                title=_opt_str(item.get("title")) or "",
                icon=_opt_str(item.get("icon")) or "",
                ctrl_uuid=_opt_str(item.get("ctrlUuid")),
                actual_efm_state=_opt_str(item.get("actualEfmState")),
                children=_parse_flow_nodes(item.get("nodes")),
            )
        )
    return tuple(nodes)


def parse_energy_flow_nodes(nodes: JsonValue) -> tuple[EnergyFlowNode, ...]:
    """Parse ``details.nodes`` of an Energy Flow Monitor into a typed tree [D]."""
    return _parse_flow_nodes(nodes)


_EFM_VIEWS: Final = frozenset({"actual", "day", "week", "month", "year", "lifetime"})


def node_value_command(view: str, node_uuids: Sequence[str]) -> str:
    """``getNodeValue/{viewType}/{nodeUuids}``: values for the listed nodes, semicolon-joined [D].

    A read command (no state change) that avoids streaming every node.
    Raises ``ValueError`` for a view outside the documented set.
    """
    if view not in _EFM_VIEWS:
        msg = f"unknown energy-flow view {view!r}, expected one of {sorted(_EFM_VIEWS)}"
        raise ValueError(msg)
    if not node_uuids:
        msg = "node_value_command needs at least one node uuid"
        raise ValueError(msg)
    return f"getNodeValue/{view}/{';'.join(node_uuids)}"


def totals_command(view: str) -> str:
    """``get/{viewType}`` — the totals the EFM itself calculates [D]."""
    if view not in _EFM_VIEWS:
        msg = f"unknown energy-flow view {view!r}, expected one of {sorted(_EFM_VIEWS)}"
        raise ValueError(msg)
    return f"get/{view}"


class EnergyFlowMonitor(Control):
    """``EnergyFlowMonitor``: power, price and CO2 states plus a typed node tree [D].

    States ``Ppwr``/``Gpwr``/``Spwr``, prices ``Pre``/``Pri``, ``CO2`` factor
    and ``actual0``...``actualN`` per root node; the tree lives in
    ``details.nodes``.
    """

    loxone_type: ClassVar[str] = "EnergyFlowMonitor"

    @property
    def nodes(self) -> tuple[EnergyFlowNode, ...]:
        """The typed node tree [D]."""
        return parse_energy_flow_nodes(self.details.get("nodes"))

    def node(self, uuid: str) -> EnergyFlowNode | None:
        """Depth-first lookup of one node by its EFM uuid."""
        for node in _walk_flow_nodes(self.nodes):
            if node.uuid == uuid:
                return node
        return None

    def node_value(self, view: str, node_uuids: Sequence[str]) -> Command:
        """Read-command for the listed nodes' values (no state change) [D]."""
        return Command(uuid=self.uuid_action, action=node_value_command(view, node_uuids))


def _walk_flow_nodes(nodes: tuple[EnergyFlowNode, ...]) -> Iterator[EnergyFlowNode]:
    for node in nodes:
        yield node
        yield from _walk_flow_nodes(node.children)


@dataclass(frozen=True, slots=True, kw_only=True)
class SpotForecast:
    """One forecast of a ``SpotPriceOptimizer`` ``getForecasts`` reply [D]; ``s``/``e`` are Unix UTC seconds."""

    id: str
    value: float
    start: datetime
    end: datetime
    planned: bool | None = None


def parse_spot_forecasts(payload: JsonValue | str) -> tuple[SpotForecast, ...]:
    """Parse a ``getForecasts`` / ``getCheapestForecasts`` JSON array [D].

    Malformed items are skipped; a malformed payload yields ``()``.
    """
    forecasts: list[SpotForecast] = []
    for item in _loads_mapping(payload):
        if not isinstance(item, Mapping):
            continue
        uuid = _opt_str(item.get("u"))
        value = _opt_float(item.get("v"))
        start = _opt_int(item.get("s"))
        end = _opt_int(item.get("e"))
        if uuid is None or value is None or start is None or end is None:
            continue
        forecasts.append(
            SpotForecast(
                id=uuid,
                value=value,
                start=_unix_required(start),
                end=_unix_required(end),
                planned=_opt_bool(item.get("planned")),
            )
        )
    return tuple(forecasts)


def _unix_required(seconds: int) -> datetime:
    from datetime import UTC, datetime  # noqa: PLC0415 - used on the forecast hot path only

    return datetime.fromtimestamp(seconds, tz=UTC)


class SpotPriceOptimizer(Control):
    """``SpotPriceOptimizer`` read model: price, output state, cycle window [D].

    Starting and cancelling cycles are writes (post-1.0).
    """

    loxone_type: ClassVar[str] = "SpotPriceOptimizer"

    @property
    def price_format(self) -> str | None:
        """``details.format``: unit format, e.g. ``%.3f€/kWh`` [D]."""
        return _opt_str(self.details.get("format"))

    @property
    def price_unit(self) -> str | None:
        """The unit behind ``details.format`` [D]; ``None`` without a format."""
        fmt = self.price_format
        return clean_unit(fmt) if fmt is not None else None

    @staticmethod
    def forecasts(payload: JsonValue | str) -> tuple[SpotForecast, ...]:
        """Parse a forecast reply [D]."""
        return parse_spot_forecasts(payload)


@dataclass(frozen=True, slots=True, kw_only=True)
class PvForecastHour:
    """One hourly PV production prediction [D]: ``t`` is a Unix timestamp, ``v`` the predicted energy in kWh."""

    time: datetime
    energy_kwh: float


def parse_pv_forecasts(payload: JsonValue | str) -> Mapping[str, tuple[PvForecastHour, ...]]:
    """Parse a ``PVProductionForecast`` ``getForecasts`` reply [D].

    The reply is an object keyed ``today`` / ``tomorrow`` / ``after`` with 24 hourly ``{"t": …, "v": …}`` entries
    each. Malformed payloads yield ``{}``; malformed hours inside a day are skipped.
    """
    value = _json_value(payload)
    if not isinstance(value, Mapping):
        return {}
    days: dict[str, tuple[PvForecastHour, ...]] = {}
    for day, entries in value.items():
        if not isinstance(entries, list):
            continue
        hours: list[PvForecastHour] = []
        for item in entries:
            if not isinstance(item, Mapping):
                continue
            stamp = _opt_int(item.get("t"))
            energy = _opt_float(item.get("v"))
            if stamp is None or energy is None:
                continue
            hours.append(PvForecastHour(time=_unix_required(stamp), energy_kwh=energy))
        days[str(day)] = tuple(hours)
    return days


class PVProductionForecast(Control):
    """``PVProductionForecast`` read model: day predictions plus the hourly ``getForecasts`` reply [D]."""

    loxone_type: ClassVar[str] = "PVProductionForecast"

    @staticmethod
    def forecasts(payload: JsonValue | str) -> Mapping[str, tuple[PvForecastHour, ...]]:
        """Parse a ``getForecasts`` reply [D]."""
        return parse_pv_forecasts(payload)


@dataclass(frozen=True, slots=True, kw_only=True)
class WallboxManagerNode:
    """One node of a ``WallboxManager`` tree [D]: either a wallbox or a group (strand) with a fuse budget."""

    uuid: str
    node_type: str = ""
    title: str = ""
    icon: str = ""
    fuse_power: float | None = None
    actual_state: str | None = None
    limited_by_state: str | None = None
    ctrl_uuid: str | None = None
    children: tuple[WallboxManagerNode, ...] = ()


def _parse_wbm_nodes(value: JsonValue) -> tuple[WallboxManagerNode, ...]:
    if not isinstance(value, list):
        return ()
    nodes: list[WallboxManagerNode] = []
    for item in value:
        if not isinstance(item, Mapping):
            continue
        uuid = _opt_str(item.get("uuid"))
        if not uuid:
            continue
        nodes.append(
            WallboxManagerNode(
                uuid=uuid,
                node_type=_opt_str(item.get("nodeType")) or "",
                title=_opt_str(item.get("title")) or "",
                icon=_opt_str(item.get("icon")) or "",
                fuse_power=_opt_float(item.get("fuse")),
                actual_state=_opt_str(item.get("actualState")),
                limited_by_state=_opt_str(item.get("limitedByState")),
                ctrl_uuid=_opt_str(item.get("ctrlUuid")),
                children=_parse_wbm_nodes(item.get("nodes")),
            )
        )
    return tuple(nodes)


def parse_wallbox_manager_nodes(nodes: JsonValue) -> tuple[WallboxManagerNode, ...]:
    """Parse ``details.nodes`` of a ``WallboxManager`` [D]."""
    return _parse_wbm_nodes(nodes)


class WallboxManager(Control):
    """``WallboxManager`` read model: assigned/used power, eco prices, per-node states [D]."""

    loxone_type: ClassVar[str] = "WallboxManager"

    @property
    def nodes(self) -> tuple[WallboxManagerNode, ...]:
        """The typed node tree [D]."""
        return parse_wallbox_manager_nodes(self.details.get("nodes"))


class LoadManager(Control):
    """``LoadManager`` read model: overload/peak manager power states and load bitmasks [D]."""

    loxone_type: ClassVar[str] = "LoadManager"

    @property
    def mode(self) -> int | None:
        """``details.mode``: 0 overload, 1 peak, 2 peak-overload [D since 15.3]."""
        return _opt_int(self.details.get("mode"))

    @property
    def load_definitions(self) -> tuple[tuple[int, str, float | None, bool], ...]:
        """``details.loads`` per load: ``(id, name, power_kw, has_status)`` [D]."""
        definitions: list[tuple[int, str, float | None, bool]] = []
        for item in _loads_mapping(self.details.get("loads")):
            if not isinstance(item, Mapping):
                continue
            ident = _opt_int(item.get("id"))
            if ident is None:
                continue
            definitions.append(
                (ident, _opt_str(item.get("name")) or "", _opt_float(item.get("power")), bool(item.get("hasStatus")))
            )
        return tuple(definitions)

    @staticmethod
    def locked_loads(locked_mask: int) -> frozenset[int]:
        """Load indices whose bit is set in a ``lockedLoads`` mask [D, I bit base: LC-A.12-2]."""
        return load_manager_mask(locked_mask)

    @staticmethod
    def status_loads(status_mask: int) -> frozenset[int]:
        """Load indices currently active per ``statusLoads`` [D, same bit-base assumption: LC-A.12-2]."""
        return load_manager_mask(status_mask)


def load_manager_mask(mask: int) -> frozenset[int]:
    """Decode a LoadManager bitmask to load indices, bit ``i`` ↔ load ``i`` [D wording, I bit base: LC-A.12-2]."""
    return frozenset(index for index in range(mask.bit_length()) if mask & (1 << index))


#: Control classes this module registers in the area registry.
TYPES: tuple[type[Control], ...] = (
    Meter,
    EnergyManager,
    EnergyManager2,
    EnergyFlowMonitor,
    LoadManager,
    PVProductionForecast,
    PowerUnit,
    SpotPriceOptimizer,
    Wallbox,
    Wallbox2,
    WallboxManager,
)
