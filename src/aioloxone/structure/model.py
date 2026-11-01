"""Frozen, typed dataclasses for the Loxone structure file (``LoxAPP3.json``).

The whole file becomes typed data in one pure parse step
(:func:`aioloxone.structure.parse.parse_structure`); nothing downstream
touches the raw dict — it is kept only as ``raw`` for diagnostics and the
unsupported-control snippet (rework proposal §3 design rule 1, "Parse once").
This module is sans-I/O like the rest of ``structure/``.

Field evidence tags refer to *Structure File* v17 (v16 where noted), the
local research note R4 §2.9, or observations on the maintainer's Miniserver
fw 17.2.8.28 [O]; see ``docs/structure.md`` for the model overview.

The concrete :class:`Structure` structurally satisfies the A.2 placeholder
protocol ``aioloxone.contract.Structure`` (``last_modified``, ``controls``)
and carries ``to_jsonable()`` so contract snapshots serialise.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields, is_dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, ClassVar

from .index import build_index
from .locks import Restrictions
from .units import TemperatureUnit

if TYPE_CHECKING:
    from .index import StructureIndex

__all__ = [
    "Category",
    "Control",
    "CurrentUser",
    "GlobalStates",
    "JsonObject",
    "JsonValue",
    "MessageCenterEntry",
    "MiniserverType",
    "MsInfo",
    "Room",
    "StatisticInfo",
    "StatisticOutput",
    "Structure",
    "SunTimes",
    "WeatherServerInfo",
]

#: Any JSON value as ``json.loads`` produces it; the escape hatch for payload
#: the library does not type (``details``, ``raw``).
type JsonValue = str | int | float | bool | None | list[JsonValue] | dict[str, JsonValue]

#: A JSON object as loaded (the input side of the same escape hatch).
type JsonObject = dict[str, Any]

_EMPTY: Mapping[str, Any] = MappingProxyType({})
_EMPTY_ANY: Mapping[Any, Any] = MappingProxyType({})


def _freeze(mapping: Mapping[Any, Any]) -> Mapping[Any, Any]:
    """Return a read-only copy: the model never shares its dicts with the input."""
    return MappingProxyType(dict(mapping))


def _skip_field(field_name: str) -> bool:
    """Fields left out of serialisation and ``repr`` (diagnostics only)."""
    return field_name in {"raw", "index"}


class MiniserverType(StrEnum):
    """``msInfo.miniserverType`` [D Structure File v17]."""

    GEN1 = "Miniserver (Gen 1)"
    GO_GEN1 = "Miniserver Go (Gen 1)"
    GEN2 = "Miniserver (Gen 2)"
    GO_GEN2 = "Miniserver Go (Gen 2)"
    COMPACT = "Miniserver Compact"
    UNKNOWN = "Unknown type"

    @classmethod
    def from_code(cls, code: object) -> MiniserverType:
        """Map the documented codes 0-4 [D]; anything else is :attr:`UNKNOWN`."""
        by_code: Mapping[int, MiniserverType] = {
            0: cls.GEN1,
            1: cls.GO_GEN1,
            2: cls.GEN2,
            3: cls.GO_GEN2,
            4: cls.COMPACT,
        }
        if isinstance(code, int) and not isinstance(code, bool):
            return by_code.get(code, cls.UNKNOWN)
        return cls.UNKNOWN


@dataclass(frozen=True, slots=True, kw_only=True)
class Room:
    """One entry of the ``rooms`` section [D]."""

    uuid: str
    name: str = ""
    image: str | None = None
    default_rating: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Category:
    """One entry of the ``cats`` section [D]."""

    uuid: str
    name: str = ""
    type: str | None = None
    """Semantic group: ``lights``, ``indoortemperature``, ``shading``, ``media`` [D];
    free text otherwise [O]."""
    color: int | None = None
    color_shade: int | None = None
    default_rating: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CurrentUser:
    """``msInfo.currentUser`` [D]. The name is personal data: redact it."""

    uuid: str = ""
    name: str = ""
    is_admin: bool = False
    change_password: bool = False
    user_rights: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class MsInfo:
    """The ``msInfo`` section: static facts about the Miniserver [D].

    There is deliberately **no** firmware field: firmware 17 does not carry
    one here [O, R4 §2.4]; the version comes from ``jdev/cfg/apiKey``.
    Several fields are personal data (serial, names, URLs, location, user):
    redact before they enter a fixture or log (skill ``untrusted-input``).
    """

    serial_nr: str | None = None
    ms_name: str | None = None
    project_name: str | None = None
    local_url: str | None = None
    remote_url: str | None = None
    hostname: str | None = None
    temp_unit: TemperatureUnit = TemperatureUnit.CELSIUS
    currency: str | None = None
    square_measure: str | None = None
    location: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    altitude: float | None = None
    cat_title: str | None = None
    room_title: str | None = None
    generation: MiniserverType = MiniserverType.UNKNOWN
    sort_by_rating: bool = False
    current_user: CurrentUser | None = None
    language_code: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SunTimes:
    """State uuids of the ``globalStates`` sunrise/sunset states.

    The values arrive on the state stream. The document is self-inconsistent
    about their unit — ``sunrise`` in *seconds* since midnight, ``sunset`` in
    *minutes* [D, inconsistent] — so no conversion is offered until live
    check LC-A.8-2 settles it; pass the raw value to :meth:`raw_seconds`
    only after that check confirms the base.
    """

    sunrise: str | None = None
    sunset: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class GlobalStates:
    """The ``globalStates`` section: Miniserver-wide state uuids [D].

    ``states`` maps state name to state uuid; undocumented names appear too
    (``operatingMode``, ``hasInternet``, ``plannedTasks``, …) [O].
    """

    states: Mapping[str, str] = _EMPTY

    def sun_times(self) -> SunTimes:
        """Return the raw sunrise/sunset state uuids; unit unresolved (LC-A.8-2)."""
        return SunTimes(sunrise=self.states.get("sunrise"), sunset=self.states.get("sunset"))


@dataclass(frozen=True, slots=True, kw_only=True)
class StatisticOutput:
    """One recorded output of a v1 ``statistic`` block [D]."""

    id: int
    name: str = ""
    format: str = ""
    uuid: str = ""
    visu_type: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StatisticInfo:
    """The ``statistic`` block of a control (v1 recording) [D].

    ``frequency`` is the raw documented value (0 none, 1 every change,
    2-6 averages, 8-12 intervals). The v2 block (``statisticV2``) stays in
    :attr:`Control.raw` until work package A.13 types it.
    """

    frequency: int = 0
    outputs: tuple[StatisticOutput, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherServerInfo:
    """The ``weatherServer`` section, present with a cloud weather [D].

    ``states`` holds the ``actual``/``forecast`` state uuids, ``formats``
    the per-field printf formats; ``weatherFieldTypes`` and
    ``weatherTypeTexts`` stay in ``raw`` (A.12 maps them).
    """

    states: Mapping[str, str] = _EMPTY
    formats: Mapping[str, str] = _EMPTY
    raw: Mapping[str, JsonValue] = field(default=_EMPTY, repr=False, compare=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageCenterEntry:
    """One entry of the ``messageCenter`` section (fw 10+) [D].

    The System-Status entries themselves come from the ``changed`` state and
    later fetches; only the uuids are typed here.
    """

    uuid: str
    name: str = ""
    uuid_action: str = ""
    states: Mapping[str, str] = _EMPTY


@dataclass(frozen=True, slots=True, kw_only=True)
class Control:
    """One control (block) of the structure file, sub-controls included.

    ``uuid`` is the key this control is filed under (for a sub-control that
    is its ``<parent>/<name>`` key, e.g. ``.../AI1`` or ``.../masterValue``
    [O]); ``uuid_action`` is the command-addressable ``uuidAction``. Room and
    category are resolved to the parsed objects (``None`` when the field is
    missing or the uuid dangles — sub-controls carry neither field [O], so
    consumers fall back to the parent).

    Lock *state* is not part of the frozen model: it streams through the
    ``jLocked`` state (``states.get("jLocked")``) and is decoded by
    :func:`aioloxone.structure.locks.parse_lock`; ``lockable`` here is the
    ``details.jLockable`` flag [D].

    Type-specific subclasses (work packages A.9-A.12) are **behaviour only**
    — properties and methods over these fields, never extra ``__init__``
    fields — and declare their Loxone type name in ``loxone_type`` for the
    registry in ``aioloxone.controls``. Unknown and empty (``""`` = do not
    visualise [D]) types stay plain ``Control`` instances.
    """

    loxone_type: ClassVar[str] = ""

    uuid: str
    uuid_action: str = ""
    name: str = ""
    type: str = ""
    room: Room | None = None
    category: Category | None = None
    states: Mapping[str, str] = _EMPTY
    """State name → state uuid. States whose value is a JSON *list* (rare:
    e.g. a ``Tracker``'s sensor list [X fork]) stay in :attr:`raw` only;
    :attr:`aioloxone.structure.index.StructureIndex.all_uuids` still covers
    their uuids."""
    details: Mapping[str, JsonValue] = _EMPTY
    sub_controls: tuple[Control, ...] = ()
    parent: str | None = None
    is_secured: bool = False
    restrictions: Restrictions = field(default_factory=Restrictions)
    lockable: bool = False
    has_history: bool = False
    has_control_notes: bool = False
    statistic: StatisticInfo | None = None
    visualised: bool = True
    raw: Mapping[str, JsonValue] = field(default=_EMPTY, repr=False, compare=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class Structure:
    """The parsed structure file; read-only, built by ``parse_structure``.

    ``controls`` are the top-level entries keyed by their file key, exactly
    what ``aioloxone.contract.Structure`` promises; ``all_controls`` adds the
    sub-controls (keyed the same way) so consumers never walk trees [O: a
    real project holds 36 top-level controls and 84 in total].
    ``operating_modes`` maps the documented ids (0-11, -1…-6 [O]) to their
    project text. ``last_modified`` is the ``lastModified`` marker used for
    ``jdev/sps/LoxAPPversion3`` comparisons and the structure diff [D];
    caching it is the integration's job (B.25).

    ``raw`` (the whole document) is excluded from ``repr`` and equality.
    """

    last_modified: str = ""
    ms_info: MsInfo = MsInfo()
    global_states: GlobalStates = GlobalStates()
    rooms: Mapping[str, Room] = _EMPTY
    categories: Mapping[str, Category] = _EMPTY
    operating_modes: Mapping[int, str] = _EMPTY_ANY
    controls: Mapping[str, Control] = _EMPTY
    all_controls: Mapping[str, Control] = _EMPTY
    weather_server: WeatherServerInfo | None = None
    message_center: Mapping[str, MessageCenterEntry] | None = None
    index: StructureIndex = field(default_factory=lambda: build_index(_EMPTY, ()))
    raw: Mapping[str, JsonValue] = field(default=_EMPTY, repr=False, compare=False)

    def to_jsonable(self) -> dict[str, Any]:
        """Plain-JSON view for contract snapshots and diagnostics.

        ``raw`` and the uuid index are left out (diagnostics only); nested
        dataclasses, enums and read-only mappings are converted recursively.
        """
        payload = _plain(self)
        if not isinstance(payload, dict):  # pragma: no cover - _plain(self) is always an object
            msg = "structure must serialise to a JSON object"
            raise TypeError(msg)
        return payload


def _plain(value: object) -> Any:
    """Recursive plain-data conversion used by :meth:`Structure.to_jsonable`."""
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _plain(getattr(value, f.name)) for f in fields(value) if not _skip_field(f.name)}
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, bool | int | float | str) or value is None:
        return value
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, Sequence):
        return [_plain(item) for item in value]
    return str(value)
