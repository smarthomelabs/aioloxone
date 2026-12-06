"""The frozen, read-only model of one ``LoxAPP3.json`` structure document.

Every shape here is a row of ``docs/spec/structure.md`` §3 (section models),
§4 (controls), §7 (what the model marks as personal) and §9 (the typed view the
model must expose).  The parse that fills them lives in
:mod:`aioloxone.structure.parse`; nothing in this module reads a socket, a
file or a clock — the model is complete at parse time and never re-reads the
document it came from (SR-1.7).

Personal data (SR-7.5): the serial number, Miniserver name, project name,
URLs, hostname, location, coordinates, currency, the current user's name and
uuid, and every project-chosen name are project or personal data.  They are
**marked** and never logged by this layer; the one mark list lives in
:mod:`aioloxone.redaction` as ``PERSONAL_FIELDS`` (SR-7.6, T-45: exactly one
such set library-wide), and vector ``SI-31`` pins its contents.  Synthetic
fixtures use invented names and ids only [AGENTS rule 2].
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any, ClassVar, Final

from aioloxone.redaction import hidden_repr

from .index import StructureIndex
from .locks import Restrictions
from .units import TemperatureUnit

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

type JsonValue = str | int | float | bool | None | list[JsonValue] | dict[str, JsonValue]
type JsonObject = dict[str, Any]

#: The read-only empty mapping every absent mapping defaults to.  The key type
#: is ``Any`` on purpose: one empty view serves the uuid-keyed collections and
#: the operating-mode map, which is keyed by integer.
_EMPTY: Final[Mapping[Any, Any]] = MappingProxyType({})


class MiniserverType(StrEnum):
    """Miniserver generation, classified from ``msInfo.miniserverType`` (SR-3.2).

    The five documented names [D Structure File v17 p. 10] are the five values
    verbatim; generation classification comes from this code and **never**
    from a firmware version number (SR-2.4).
    """

    GEN1 = "Miniserver (Gen 1)"
    GO_GEN1 = "Miniserver Go (Gen 1)"
    GEN2 = "Miniserver (Gen 2)"
    GO_GEN2 = "Miniserver Go (Gen 2)"
    COMPACT = "Miniserver Compact"
    UNKNOWN = "Unknown type"

    @classmethod
    def from_code(cls, code: object) -> MiniserverType:
        """Map the delivered ``miniserverType`` code to a generation (SR-3.2).

        Args:
            code: Anything the section carried.  A boolean is not a code
                [policy], and so is any value outside ``0`` to ``4``.

        Returns:
            The matching member, or :attr:`MiniserverType.UNKNOWN` — the label
            ``SP-05``, ``SP-08`` and ``SP-09`` expect, kept by the CG-G10-12
            default.
        """
        return (
            _GENERATIONS.get(code, cls.UNKNOWN) if isinstance(code, int) and not isinstance(code, bool) else cls.UNKNOWN
        )


#: SR-3.2 [D Structure File v17 p. 10]: the documented code table.
_GENERATIONS: Final[dict[int, MiniserverType]] = {
    0: MiniserverType.GEN1,
    1: MiniserverType.GO_GEN1,
    2: MiniserverType.GEN2,
    3: MiniserverType.GO_GEN2,
    4: MiniserverType.COMPACT,
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Room:
    """One ``rooms`` entry (SR-3.4 [D Structure File v17 p. 12]).

    Attributes:
        uuid: The room uuid — the key the section is keyed by.
        name: Project-chosen display name (personal, SR-7.5).
        image: Icon name as delivered.
        default_rating: The room's rating number, ``None`` when absent.
    """

    uuid: str
    name: str = ""
    image: str | None = None
    default_rating: int | None = None

    def __repr__(self) -> str:
        """Print identity and settings; the room name is project text (SR-7.5, L-M14)."""
        return hidden_repr(self, ("uuid", "image", "default_rating"))


@dataclass(frozen=True, slots=True, kw_only=True)
class Category:
    """One ``cats`` entry (SR-3.4 [D Structure File v17 p. 12]).

    Attributes:
        uuid: The category uuid — the key the section is keyed by.
        name: Project-chosen display name (personal, SR-7.5).
        type: Semantic text (`lights`, `indoortemperature`, `shading`, `media`
            or free text [O capture]); ``None`` when absent.
        color: Colour number as delivered.
        color_shade: Colour shade number, since firmware 17.0.
        default_rating: The category's rating number, ``None`` when absent.
            Rooms and categories are rated — the Controls chapter says so for
            both [D Structure File v17, "just like rooms and categories,
            controls can also be rated"]; the p. 12 member list simply omits
            the key (SR-3.4).
    """

    uuid: str
    name: str = ""
    type: str | None = None
    color: int | None = None
    color_shade: int | None = None
    default_rating: int | None = None

    def __repr__(self) -> str:
        """Print identity and style; the category name is project text (SR-7.5, L-M14)."""
        return hidden_repr(self, ("uuid", "type", "color", "color_shade", "default_rating"))


@dataclass(frozen=True, slots=True, kw_only=True)
class CurrentUser:
    """The ``msInfo.currentUser`` entry (SR-3.1 [D Structure File v17 p. 10]).

    Attributes:
        uuid: The user uuid (personal, SR-7.5).
        name: The user name (personal, SR-7.5).
        is_admin: The ``isAdmin`` flag.
        change_password: The ``changePassword`` flag.
        user_rights: The delivered ``userRights`` value, preserved: the
            document lists a permission-string list, the captured device
            delivers an integer bitmap — a contradiction no document mentions
            [O capture 2026-10-18].  An integer is kept whole and **not**
            decoded; a list is filtered to its string members; anything else
            is empty.  Which generation delivers which shape, and what the
            bits mean, is ``LC-R.2b-7`` (the CG-G10-12 interim binds this
            union, vectors ``SP-25``/``SP-29``).
    """

    uuid: str = ""
    name: str = ""
    is_admin: bool = False
    change_password: bool = False
    user_rights: int | tuple[str, ...] = ()

    def __repr__(self) -> str:
        """Print the capability flags; uuid and name identify a person (SR-7.5, L-M14)."""
        return hidden_repr(self, ("is_admin", "change_password", "user_rights"))


@dataclass(frozen=True, slots=True, kw_only=True)
class MsInfo:
    """The ``msInfo`` section (SR-3.1 [D Structure File v17 p. 9-11]).

    The deprecated heating/cooling-period fields are not modelled: the
    document marks them DEPRECATED and names replacement commands
    [D Structure File v17 p. 10].  The document carries **no firmware
    version field** here (§2) — generation comes from :attr:`generation`.

    Attributes:
        serial_nr: ``serialNr`` (personal, SR-7.5).
        ms_name: ``msName`` (personal).
        project_name: ``projectName`` (personal).
        local_url: ``localUrl`` (personal).
        remote_url: ``remoteUrl`` (personal).
        hostname: ``hostname``, present only when the device is on DHCP,
            since firmware 13.3 (personal).
        temp_unit: The temperature unit: 0 = Celsius, 1 = Fahrenheit, anything
            else Celsius [D Structure File v17 p. 9].
        currency: Currency symbol text (personal).
        square_measure: Area unit, read real-spelling-first: ``squareMeasure``
            then the documented mis-spelling ``squareMeasureligh`` (SR-1.9).
        location: Address text (personal).
        latitude: Since firmware 12.16.14 (personal).
        longitude: Since firmware 12.16.14 (personal).
        altitude: Since firmware 12.16.14 (personal).
        cat_title: The category section's display title ("Zone" for "Category").
        room_title: The room section's display title.
        generation: The generation from ``miniserverType`` (SR-3.2).
        sort_by_rating: The ``sortByRating`` flag.
        current_user: The current user, ``None`` when the entry is absent.
        language_code: ``languageCode`` — undocumented but delivered
            [O research note].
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

    def __repr__(self) -> str:
        """Print the unit settings only: every other field is personal (SR-7.5, L-M14)."""
        return hidden_repr(
            self, ("temp_unit", "square_measure", "generation", "sort_by_rating", "current_user", "language_code")
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SunTimes:
    """The two sunrise/sunset **state uuids** (SR-3.3).

    This layer hands out the uuids and deliberately resolves nothing else: the
    document contradicts itself on the units of the streamed values — sunrise
    in seconds since midnight, sunset in minutes since midnight, one base each
    in the same list, almost certainly one wrong [D Structure File v17 p. 11]
    — and ``LC-A.8-2`` (re-asked as ``LC-A.12-7``) names the base per state.
    """

    sunrise: str | None = None
    sunset: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class GlobalStates:
    """The ``globalStates`` name → state-uuid map, kept as delivered (SR-3.3).

    Undocumented names pass through (SR-1.3) and every value is counted by the
    uuid index (SR-4.2), because these uuids stream on the event tables.

    Attributes:
        states: State name → state uuid; a non-string value is skipped.
    """

    states: Mapping[str, str] = _EMPTY

    def sun_times(self) -> SunTimes:
        """Return the sunrise/sunset uuids by name (SR-3.3, no unit conversion)."""
        return SunTimes(sunrise=self.states.get("sunrise"), sunset=self.states.get("sunset"))


@dataclass(frozen=True, slots=True, kw_only=True)
class StatisticOutput:
    """One output of a v1 statistic block (SR-5.6 [D Structure File v17 p. 17-19]).

    Attributes:
        id: The output id, documented range 0-6; the number of outputs is the
            value-count of the control's binary statistic stream.
        name: Display name (project text).
        format: The printf-style display format of this output (SR-5.1).
        uuid: The output's uuid when the entry carries one.
        visu_type: 0 line chart, 1 digital, 2 bar chart [D v17 p. 17-19].
    """

    id: int
    name: str = ""
    format: str = ""
    uuid: str = ""
    visu_type: int | None = None

    def __repr__(self) -> str:
        """Print the output wiring; the display name is project text (SR-7.5, L-M14)."""
        return hidden_repr(self, ("id", "format", "uuid", "visu_type"))


@dataclass(frozen=True, slots=True, kw_only=True)
class StatisticInfo:
    """A control's v1 statistic block (SR-5.6).

    Attributes:
        frequency: The frequency code **as delivered** — 0 none, 1 every
            change, 2-6 average per 1/5/10/30/60 min (deprecated as of 12.0),
            7 reserved, 8/9/10/11 interval 5/10/30/60 min, 12 interval 15 min
            [D Structure File v17 p. 17-18].  It is a code, not a unit.
        outputs: The outputs, in file order.

    ``statisticV2`` stays raw at this layer until the statistics package types
    it; its formats feed the same unit rules (SR-5.6).
    """

    frequency: int = 0
    outputs: tuple[StatisticOutput, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherServerInfo:
    """The typed half of ``weatherServer`` (SR-3.6 [D Structure File v17 p. 12-13]).

    Attributes:
        states: The section's state-name → uuid map (`actual`, `forecast`, …).
        formats: Quantity name → C-style format string (SR-5.1).
        raw: The rest of the section — `weatherFieldTypes` and
            `weatherTypeTexts` carry documented **names** but no documented
            **shape** [O capture 2026-10-18] — kept as plain JSON for
            diagnostics, never serialised as a model view (SR-1.6) and
            excluded from equality and the debug representation.
    """

    states: Mapping[str, str] = _EMPTY
    formats: Mapping[str, str] = _EMPTY
    raw: Mapping[str, JsonValue] = field(default=_EMPTY, repr=False, compare=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageCenterEntry:
    """One ``messageCenter`` block (SR-3.7).

    Attributes:
        uuid: The block uuid [O capture 2026-10-18 shapes].
        name: Display name (project text).
        uuid_action: The command uuid, falling back to the section key
            [O capture 2026-10-18 shapes].
        states: State-name → uuid map.  Its one documented member is
            ``changed``: "Unixtimestamp when the the Systemstate entries have
            been modified the last time" — Unix **seconds**, converted by
            :func:`aioloxone.structure.firmware.unix_timestamp`
            [D Structure File v17 p. 14-15].  Entry fetching is extras
            territory, not this model.
    """

    uuid: str
    name: str = ""
    uuid_action: str = ""
    states: Mapping[str, str] = _EMPTY

    def __repr__(self) -> str:
        """Print identity and states; the display name is project text (SR-7.5, L-M14)."""
        return hidden_repr(self, ("uuid", "uuid_action", "states"))


@dataclass(frozen=True, slots=True, kw_only=True)
class Control:
    """One operating unit — the generic control of SR-4.1.

    Type-specific behaviour (state names, commands, ranges) is the controls
    layer's (``docs/spec/controls/README.md``); this layer hands out the
    generic shape plus the registry hook a subclass declares:
    :attr:`loxone_type`.  An unknown or empty type
    name yields this generic shape, and an empty type means *do not
    visualise* [D Structure File v17 p. 15] — so :attr:`visualised` is exactly
    "the type string is not empty" (SR-3.9).

    Attributes:
        uuid: The **file key** — for a sub-control that is the
            ``<parent>/<suffix>`` identity of SR-4.5.
        uuid_action: The effective command address: ``uuidAction``, defaulting
            to the file key.  The default is a property of this typed view and
            is never injected into the whole-document uuid index (SR-4.1's
            ruling, vector ``SI-21``).
        name: Display name (project text, SR-7.5).
        type: The Loxone type string verbatim; ``""`` when the file carries
            none or a non-string.
        room: The resolved room, ``None`` when the field is missing or the
            uuid dangles.  Sub-controls carry neither field and inherit
            nothing — consumers fall back to the parent [O capture].
        category: The resolved category, same rule.
        states: State-name → uuid map; a non-string value is never placed here
            (SR-1.2) though its uuids are still counted by the index.
        details: The type-specific visualisation payload, raw by policy
            (SR-1.6) and never handed out as the serialisable model view
            (SR-1.8); unlike :attr:`raw` it is a plain field, so it counts in
            equality — while the debug representation prints none of it,
            because project text hides in the payload too (review L-M14).
        sub_controls: The control's sub-controls, nested first then flat
            (SR-4.5), in file order.
        parent: The **parent's file key** for a sub-control, ``None`` for a
            top-level control.
        is_secured: ``isSecured`` — the visualisation password is required to
            command it [D Structure File v17 p. 15].
        restrictions: The restriction bit map decoded by
            :class:`~aioloxone.structure.locks.Restrictions` (SR-6.1).
        lockable: ``details.jLockable`` — whether API locking applies at all.
            The lock-capable set is the set of controls whose details carry
            the flag; there is no per-type list to hard-code (SR-6.2).
        has_history: ``details.hasHistory``.
        has_control_notes: ``hasControlNotes`` [D Structure File v17 p. 16].
        statistic: The v1 statistic block, ``None`` when absent (SR-5.6).
        visualised: Whether the type string is non-empty (SR-3.9).
        raw: The control entry as delivered, for diagnostics only (SR-1.6),
            excluded from equality and the debug representation and never
            serialised (SR-1.8).
    """

    loxone_type: ClassVar[str] = ""

    uuid: str
    uuid_action: str = ""
    name: str = ""
    type: str = ""
    room: Room | None = None
    category: Category | None = None
    states: Mapping[str, str] = _EMPTY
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

    #: SR-4.1: the parsed ``defaultRating`` (number, or ``None`` when missing
    #: or not a number; a boolean is not a rating [policy]).  It is a
    #: *documented mandatory* control field [D Structure File v17 p. 15] and
    #: the model keeps the parsed value, but exposing it on the public
    #: ``Control`` is the proposed contract-gate item of SR-4.1 (WP-F.9 S-41),
    #: deferred until the owner rules — so this layer keeps it private, and
    #: vector ``SP-23`` pins this internal view.  It never reaches the lean
    #: serialisable view (``_lean`` skips private fields).
    _rating: int | None = field(default=None, repr=False, compare=False)

    def __repr__(self) -> str:
        """Print the wiring, never the name or the raw payload (SR-7.5).

        Subclasses inherit this repr — the suite pins that no library
        subclass of a hardened record replaces it, because a regenerated
        ``@dataclass`` repr prints everything — so the subclass prints under
        its own type name and every field it adds renders as ``***``:
        nothing a subclass grows is shown until the owner lists it here.
        """
        return hidden_repr(
            self,
            (
                "uuid",
                "uuid_action",
                "type",
                "room",
                "category",
                "states",
                "sub_controls",
                "parent",
                "is_secured",
                "restrictions",
                "lockable",
                "has_history",
                "has_control_notes",
                "statistic",
                "visualised",
            ),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Structure:
    """One parsed structure document (SR-1, §3, §9).

    Frozen and read-only; the input it was parsed from is never mutated
    (SR-1.5), and nothing here re-reads :attr:`raw` — the typed data is
    complete at parse time (SR-1.7).

    Attributes:
        last_modified: The ``lastModified`` reload marker, ``""`` when absent
            (SR-1.9, SR-8.4).
        ms_info: The ``msInfo`` section, defaulting field-by-field when the
            section is missing (SR-3.1).
        global_states: The ``globalStates`` map (SR-3.3).
        rooms: Room objects keyed by uuid (SR-3.4).
        categories: Category objects keyed by uuid (SR-3.4).
        operating_modes: Operating-mode id → display text (SR-3.5); keys that
            are not canonical decimal integers, and values that are not
            strings, are skipped.
        controls: The top-level controls keyed by file key — exactly what the
            session contract's structure protocol promises.
        all_controls: Parents plus sub-controls (SR-4.5); a real project holds
            36 top-level controls and 84 in total, so the parents alone
            under-count by more than half [O capture 2026-10-18 shapes].
        weather_server: The typed weather section, or ``None`` (SR-3.6).
        message_center: The message-center blocks keyed by section key, or
            ``None`` when the section is absent (SR-3.7).
        index: The uuid, state-owner and credential indexes (SR-4.2, SR-7.1).
        raw: The whole document, excluded from equality and the debug
            representation and **never serialised** by anything this layer
            offers (SR-1.6, SR-1.8, gate item CG-G10-6).
    """

    last_modified: str = ""
    ms_info: MsInfo = MsInfo()
    global_states: GlobalStates = GlobalStates()
    rooms: Mapping[str, Room] = _EMPTY
    categories: Mapping[str, Category] = _EMPTY
    operating_modes: Mapping[int, str] = _EMPTY
    controls: Mapping[str, Control] = _EMPTY
    all_controls: Mapping[str, Control] = _EMPTY
    weather_server: WeatherServerInfo | None = None
    message_center: Mapping[str, MessageCenterEntry] | None = None
    # The snapshot spells this default `field(default_factory=Incomplete)`, which is what
    # stubgen writes for a lambda: the factory is a lambda here, not a named function.
    index: StructureIndex = field(default_factory=lambda: StructureIndex())  # noqa: PLW0108
    raw: Mapping[str, JsonValue] = field(default=_EMPTY, repr=False, compare=False)

    def __repr__(self) -> str:
        """Print the document shape; the operating-mode texts are project text (L-M14)."""
        return hidden_repr(
            self,
            (
                "last_modified",
                "ms_info",
                "global_states",
                "rooms",
                "categories",
                "controls",
                "all_controls",
                "weather_server",
                "message_center",
                "index",
            ),
        )

    def to_jsonable(self) -> dict[str, Any]:
        """Return the lean serialisable view (SR-1.8).

        The dataclass fields minus :attr:`raw` and :attr:`index`; on a control
        the type-specific ``details`` payload is excluded too, so no raw
        payload reaches a serialised view (SR-1.6).  Personal fields stay in
        the output until a caller asks the single redaction hook for the
        redacted payload (SR-7.6, gate item CG-G10-6): this view is for
        snapshots and diagnostics, not for export.

        Returns:
            Plain JSON data — mappings, lists, strings, numbers, booleans and
            ``None`` only.  Mapping keys that are not strings (the
            operating-mode ids) are rendered as their decimal text so the
            result round-trips through a JSON encoder unchanged.
        """
        return _lean_fields(self)


def _lean_fields(owner: Any) -> dict[str, Any]:
    """Return the lean dict of one dataclass: its public fields, leaned (SR-1.8).

    ``owner`` is loosely typed because ``dataclasses.fields`` is only annotated
    against the ``DataclassInstance`` protocol ``dataclasses`` does not re-export;
    every caller here passes a real dataclass.
    """
    return {
        f.name: _lean(getattr(owner, f.name))
        for f in fields(owner)
        if not f.name.startswith("_") and _serialisable_field(owner, f.name)
    }


def _lean(value: object) -> Any:
    """Convert one model value to plain JSON data (SR-1.8)."""
    owner = value
    # Every enum in this model is a StrEnum, so its own value already *is* the
    # text the view needs; a separate enum branch would be unreachable code
    # (WP-R §5 improvement 3: no dead model fields).
    if owner is None or isinstance(owner, str | int | float | bool):
        return value
    if is_dataclass(owner) and not isinstance(owner, type):
        return _lean_fields(owner)
    if isinstance(value, Mapping):
        return {str(key) if isinstance(key, int) else key: _lean(item) for key, item in value.items()}
    if isinstance(value, tuple | list):
        return [_lean(item) for item in value]
    message = f"{type(value).__name__} is outside the serialisable contract"
    raise TypeError(message)


def _serialisable_field(owner: object, name: str) -> bool:
    """Return whether one dataclass field belongs in the lean view (SR-1.6/SR-1.8).

    The exclusion is matched on the whole class hierarchy, not on the exact
    type: SR-1.6 excludes ``raw`` (and the ``details`` payload) from *every*
    control, and a registered per-type control is a subclass of ``Control``, so
    a lookup by exact type would hand every subclass its raw payload.
    """
    return not any(name in _NEVER_SERIALISED.get(klass, frozenset()) for klass in type(owner).__mro__)


#: Raw payloads and the index are never serialised: neither the lean view nor
#: the redaction hook emits them (SR-1.6, SR-1.8, gate item CG-G10-6).
_NEVER_SERIALISED: Final[dict[type, frozenset[str]]] = {
    Structure: frozenset({"raw", "index"}),
    Control: frozenset({"raw", "details"}),
    WeatherServerInfo: frozenset({"raw"}),
}
