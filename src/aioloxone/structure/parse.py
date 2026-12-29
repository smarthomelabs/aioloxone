"""Parse one structure document into the frozen model — the only entry point.

The input is the document the Miniserver serves at ``data/LoxAPP3.json``
[D Structure File v17 p. 2]: bytes, text, or an already-loaded JSON object in;
a frozen, typed, read-only model out (SR-1).  The parse is pure — no socket,
no file, no clock, no logging above debug — and tolerant: unknown keys and
undocumented sections are kept and ignored, malformed entries are skipped, and
the one fatal case is a document that is not a JSON object at all (SR-1.3,
SR-1.4).

Spec: ``docs/spec/structure.md`` §1 (parsing contract), §3 (sections), §4
(controls, rooms resolution, sub-control identity).  Vectors:
``structure-parse.json``.
"""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Any, Final

from aioloxone._reading import json_depth_exceeded, text_or_none
from aioloxone.errors import ErrorReason, LoxoneUnsupportedError

from .index import build_index
from .locks import Restrictions
from .model import (
    Category,
    Control,
    CurrentUser,
    GlobalStates,
    MessageCenterEntry,
    MiniserverType,
    MsInfo,
    Room,
    StatisticInfo,
    StatisticOutput,
    Structure,
    WeatherServerInfo,
)
from .units import TemperatureUnit

__all__ = ["check_and_decode_if_needed", "clean_up_control", "parse_structure"]

_LOGGER = logging.getLogger(__name__)

#: SR-1.11: the byte and text spellings of a byte-order mark.
_BOM_BYTES: Final[bytes] = b"\xef\xbb\xbf"
_BOM_TEXT: Final[str] = "\ufeff"

#: SR-1.10 [O + policy]: UTF-8 first, latin-1 as the fallback that cannot fail.
_FALLBACK_ENCODING: Final[str] = "latin-1"

#: SR-3.5 [policy, WP-G.13 T-79]: an operating-mode key is canonical decimal
#: integer text — ``0`` and ``-3`` are ids, ``01``, ``-0``, ``+3`` and ``1.0``
#: are not, so one id can never arrive under two spellings.
_MODE_KEY_MAX_LENGTH: Final[int] = 11  # len("-2147483648")

#: SR-3.9: one debug line per distinct type string per process (noise control).
#: See :func:`_note_generic_type` for why this layer cannot call a type known.
_LOGGED_TYPES: set[str] = set()


def check_and_decode_if_needed(message: bytes | str) -> str:
    """Return ``message`` as text, decoding and de-BOMming it if needed.

    SR-1.10/SR-1.11 in one place: a leading ``EF BB BF`` goes from a byte
    input before the decode, a leading U+FEFF goes from a text input before
    the JSON parse, and the decode is UTF-8 with a latin-1 fallback (latin-1
    cannot fail) so decoding itself never raises.  Which code page the
    Miniserver writes for non-UTF-8 project text is not settled by any allowed
    source; the fallback stands on policy alone and no rule depends on it.

    Args:
        message: Raw bytes or text.

    Returns:
        The text without a leading byte-order mark.
    """
    if isinstance(message, bytes):
        if message.startswith(_BOM_BYTES):
            message = message.removeprefix(_BOM_BYTES)
        try:
            return message.decode()
        except UnicodeDecodeError:
            return message.decode(_FALLBACK_ENCODING)
    return message.removeprefix(_BOM_TEXT)


def clean_up_control(control: bytes | str) -> str:
    """Return one control-path text value as clean text.

    **Spec gap (reported by this lane):** no rule of ``docs/spec/structure.md``
    states what cleaning a control path means; the name is kept from the
    interface snapshot, which binds removals and changes.  This does the only
    two steps any rule here supports — the SR-1.10/SR-1.11 decode and a trim of
    surrounding whitespace — and nothing else: no quoting, no escaping, no
    command rewriting belongs to this layer (the command builders and the
    transport own the path).

    Args:
        control: The path text, raw bytes or text.

    Returns:
        The decoded text, stripped of surrounding whitespace.
    """
    return check_and_decode_if_needed(control).strip()


def parse_structure(data: bytes | str | Mapping[str, Any]) -> Structure:
    """Parse one structure document into the frozen model (SR-1, §3, §4).

    Args:
        data: The document as bytes, as text, or already loaded as a mapping.
            An input mapping is never mutated; nested raw payloads may be
            shared by reference because nothing here writes into them (SR-1.5,
            SR-1.7).

    Returns:
        The typed :class:`~aioloxone.structure.model.Structure`, with its
        indexes built.

    Raises:
        LoxoneUnsupportedError: The document as a whole is not a JSON object —
            undecodable text, or a JSON array or atom.  That is the one fatal
            case, because there is nothing to model (SR-1.4); every other
            defect degrades to a default.
    """
    document = _load_document(data)
    lookup = _Lookup(rooms=_rooms(_section(document, "rooms")), categories=_categories(_section(document, "cats")))
    controls, all_controls = _controls(_section(document, "controls"), lookup)
    parsed = Structure(
        last_modified=_last_modified(document),
        ms_info=_ms_info(_section(document, "msInfo")),
        global_states=GlobalStates(states=_string_map(document.get("globalStates"))),
        rooms=lookup.rooms,
        categories=lookup.categories,
        operating_modes=_operating_modes(_section(document, "operatingModes")),
        controls=controls,
        all_controls=all_controls,
        weather_server=_weather_server(document.get("weatherServer")),
        message_center=_message_center(document.get("messageCenter")),
        raw=_read_only(document),
    )
    try:
        return _with_index(parsed)
    except RecursionError as error:
        raise _nesting_error() from error


def _with_index(parsed: Structure) -> Structure:
    """Attach the indexes built over the document and its controls (SR-4.2)."""
    index = build_index(parsed.raw, parsed.all_controls.values())
    # One field to add, so one field to change: a copy-with keeps the eleven
    # untouched fields from drifting out of this call the day the model grows.
    return replace(parsed, index=index)


def _nesting_error() -> LoxoneUnsupportedError:
    """Build the one typed refusal for excessive JSON nesting [P]."""
    message = f"{ErrorReason.STRUCTURE_FILE}: JSON nesting too deep to parse"
    return LoxoneUnsupportedError(ErrorReason.STRUCTURE_FILE, message)


def _load_document(data: bytes | str | Mapping[str, Any]) -> Mapping[str, Any]:
    """Return the document as a mapping, or raise the one fatal error (SR-1.4)."""
    if isinstance(data, Mapping):
        if json_depth_exceeded(data):
            raise _nesting_error()
        return data
    try:
        loaded = json.loads(check_and_decode_if_needed(data))
    except RecursionError as error:
        # Review m20: nesting past the JSON parser's stack is a document the
        # library refuses, told with the feature's own word — a raw
        # RecursionError escaping here would read as a library defect.
        raise _nesting_error() from error
    except (json.JSONDecodeError, ValueError) as error:
        message = f"{ErrorReason.STRUCTURE_FILE}: not parsable as JSON ({error})"
        raise LoxoneUnsupportedError(ErrorReason.STRUCTURE_FILE, message) from error
    if not isinstance(loaded, dict):
        message = f"{ErrorReason.STRUCTURE_FILE}: not a JSON object"
        raise LoxoneUnsupportedError(ErrorReason.STRUCTURE_FILE, message)
    if json_depth_exceeded(loaded):
        raise _nesting_error()
    return loaded


def _last_modified(document: Mapping[str, Any]) -> str:
    """Return the reload marker, real spelling first (SR-1.9, SR-8.4).

    Lowercase ``lastModified`` is the documented marker and the spelling a real
    device sends; the all-initial-capital variant is old-code-only defensive
    tolerance ``[I, LC-R.2b-2]`` that costs nothing and stays, checked *after*
    the lowercase name so the lowercase value wins when both appear
    (vector ``SP-03``).
    """
    for key in ("lastModified", "LastModified"):
        value = document.get(key)
        if isinstance(value, str):
            return value
    return ""


def _ms_info(section: Mapping[str, Any]) -> MsInfo:
    """Build the ``msInfo`` view (SR-3.1, SR-3.2)."""
    user = section.get("currentUser")
    return MsInfo(
        serial_nr=text_or_none(section.get("serialNr")),
        ms_name=text_or_none(section.get("msName")),
        project_name=text_or_none(section.get("projectName")),
        local_url=text_or_none(section.get("localUrl")),
        remote_url=text_or_none(section.get("remoteUrl")),
        hostname=text_or_none(section.get("hostname")),
        temp_unit=_temp_unit(section.get("tempUnit")),
        currency=text_or_none(section.get("currency")),
        square_measure=_square_measure(section),
        location=text_or_none(section.get("location")),
        latitude=_number(section.get("latitude")),
        longitude=_number(section.get("longitude")),
        altitude=_number(section.get("altitude")),
        cat_title=text_or_none(section.get("catTitle")),
        room_title=text_or_none(section.get("roomTitle")),
        generation=MiniserverType.from_code(section.get("miniserverType")),
        sort_by_rating=_flag(section.get("sortByRating")),
        current_user=_current_user(user) if isinstance(user, Mapping) else None,
        language_code=text_or_none(section.get("languageCode")),
    )


def _temp_unit(code: object) -> TemperatureUnit:
    """Map ``tempUnit``: 0 Celsius, 1 Fahrenheit, anything else Celsius (SR-3.1)."""
    if isinstance(code, bool) or not isinstance(code, int):
        return TemperatureUnit.CELSIUS  # a boolean is not a code [policy]
    return TemperatureUnit.FAHRENHEIT if code == 1 else TemperatureUnit.CELSIUS


def _square_measure(section: Mapping[str, Any]) -> str | None:
    """Return the area unit, real spelling first (SR-1.9).

    The *documented* key is the mis-spelling ``squareMeasureligh``
    [D Structure File v17 p. 9] while the real device sends ``squareMeasure``
    [O capture 2026-10-18], so the real spelling is read first and the
    documented one is the fallback.
    """
    for key in ("squareMeasure", "squareMeasureligh"):
        value = section.get(key)
        if isinstance(value, str):
            return value
    return None


def _current_user(entry: Mapping[str, Any]) -> CurrentUser:
    """Build the ``currentUser`` view (SR-3.1)."""
    return CurrentUser(
        uuid=text_or_none(entry.get("uuid")) or "",
        name=text_or_none(entry.get("name")) or "",
        is_admin=_flag(entry.get("isAdmin")),
        change_password=_flag(entry.get("changePassword")),
        user_rights=_user_rights(entry.get("userRights")),
    )


def _user_rights(rights: object) -> int | tuple[str, ...]:
    """Keep the delivered ``userRights`` value whole (SR-3.1, CG-G10-12 interim).

    The document lists a permission-string list [D Structure File v17 p. 10],
    the captured device delivers an integer bitmap [O capture 2026-10-18] — a
    contradiction no document mentions.  An integer is preserved **whole and
    undecoded**, a list is filtered to its string members, anything else is
    empty; which generation delivers which shape is ``LC-R.2b-7``.
    """
    if isinstance(rights, bool) or not isinstance(rights, int | Iterable):
        return ()
    if isinstance(rights, int):
        return rights
    return tuple(item for item in rights if isinstance(item, str))


def _rooms(section: Mapping[str, Any]) -> Mapping[str, Room]:
    """Build the uuid → :class:`Room` map (SR-3.4)."""
    rooms: dict[str, Room] = {}
    for key, entry in section.items():
        if isinstance(entry, Mapping):
            rooms[key] = Room(
                uuid=text_or_none(entry.get("uuid")) or key,
                name=text_or_none(entry.get("name")) or "",
                image=text_or_none(entry.get("image")),
                default_rating=_whole_number(entry.get("defaultRating")),
            )
    return _read_only(rooms)


def _categories(section: Mapping[str, Any]) -> Mapping[str, Category]:
    """Build the uuid → :class:`Category` map (SR-3.4)."""
    categories: dict[str, Category] = {}
    for key, entry in section.items():
        if isinstance(entry, Mapping):
            categories[key] = Category(
                uuid=text_or_none(entry.get("uuid")) or key,
                name=text_or_none(entry.get("name")) or "",
                type=text_or_none(entry.get("type")),
                color=_whole_number(entry.get("color")),
                color_shade=_whole_number(entry.get("colorShade")),
                default_rating=_whole_number(entry.get("defaultRating")),
            )
    return _read_only(categories)


def _operating_modes(section: Mapping[str, Any]) -> Mapping[int, str]:
    """Build the id → display-name map, skipping unusable entries (SR-3.5)."""
    modes: dict[int, str] = {}
    for key, value in section.items():
        mode_id = _mode_id(key)
        if mode_id is not None and isinstance(value, str):
            modes[mode_id] = value
    return _read_only(modes)


def _mode_id(key: object) -> int | None:
    """Return the canonical operating-mode id a key spells, or ``None``."""
    if not isinstance(key, str) or len(key) > _MODE_KEY_MAX_LENGTH:
        return None
    body = key.removeprefix("-")
    if not body or not body.isascii() or not body.isdigit():
        return None
    if len(body) > 1 and body[0] == "0":
        return None  # a leading zero would let one id arrive under two spellings
    if key == "-0":
        return None
    return int(key)


def _weather_server(section: object) -> WeatherServerInfo | None:
    """Build the typed weather section, or ``None`` (SR-3.6)."""
    if not isinstance(section, Mapping):
        return None
    return WeatherServerInfo(
        states=_string_map(section.get("states")),
        formats=_string_map(section.get("format")),
        raw=_read_only(section),
    )


def _message_center(section: object) -> Mapping[str, MessageCenterEntry] | None:
    """Build the message-center blocks, or ``None`` when the section is absent (SR-3.7)."""
    if not isinstance(section, Mapping):
        return None
    entries: dict[str, MessageCenterEntry] = {}
    for key, entry in section.items():
        if isinstance(entry, Mapping):
            entries[key] = MessageCenterEntry(
                uuid=text_or_none(entry.get("uuid")) or key,
                name=text_or_none(entry.get("name")) or "",
                uuid_action=text_or_none(entry.get("uuidAction")) or key,
                states=_string_map(entry.get("states")),
            )
    return _read_only(entries)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Lookup:
    """The resolved room and category tables a control entry points into (SR-4.1).

    Carried as one value so a control builder takes one table argument instead
    of one per section — and so a sub-control, which resolves nothing, cannot be
    handed a half-filled table by accident.
    """

    rooms: Mapping[str, Room]
    categories: Mapping[str, Category]


def _controls(section: Mapping[str, Any], lookup: _Lookup) -> tuple[Mapping[str, Control], Mapping[str, Control]]:
    """Build the top-level and all-controls maps (SR-4.1, SR-4.5).

    A key that is not text is a malformed entry, skipped with a debug log
    (SR-1.4; review L.5b item 5): a control's identity is built by text
    operations on its key, and only an already-loaded mapping can deliver a
    non-text key — a JSON object's keys are text.  The document's one fatal
    case stays the document as a whole (SR-1.4), and nesting beyond the
    parser's depth stays the typed error (m20).

    Returns:
        ``(controls, all_controls)``: the top-level entries keyed by file key,
        and parents plus sub-controls — a captured real project holds 36
        top-level controls and 84 in total, so the parents alone under-count by
        more than half [O capture 2026-10-18 shapes].
    """
    entries = {}
    for key, entry in section.items():
        if not isinstance(key, str):
            _LOGGER.debug("controls section holds a non-text control key (%s); skipped", type(key).__name__)
            continue  # SR-1.4: a malformed entry is skipped, not fatal
        if isinstance(entry, Mapping):
            entries[key] = entry
    children = _flat_children(entries)
    flat_keys = _flat_keys(children)
    parents: dict[str, Control] = {}
    all_controls: dict[str, Control] = {}
    for key, entry in entries.items():
        if key in flat_keys:
            continue  # a flat ``<parent>/<suffix>`` key is its parent's sub-control
        sub_controls = _sub_controls(key, entry, children.get(key, {}), lookup)
        control = _control(key, entry, lookup, sub_controls=sub_controls)
        parents[key] = control
        all_controls.setdefault(key, control)
        for sub_control in sub_controls:
            all_controls.setdefault(sub_control.uuid, sub_control)
    return _read_only(parents), _read_only(all_controls)


def _flat_keys(children: Mapping[str, Mapping[str, Any]]) -> frozenset[str]:
    """Return every flat sub-control key, so the parent loop can skip them."""
    return frozenset(key for entries in children.values() for key in entries)


def _flat_children(entries: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Group the flat ``<parent>/<suffix>`` entries under the parent they name (SR-4.5).

    A key whose prefix is not a top-level entry of the same section is an
    **orphan**: it stays a top-level entry instead of vanishing
    (vector ``SP-19``).

    Returns:
        Parent file key to the flat entries naming it, in section order.
    """
    children: dict[str, dict[str, Any]] = {}
    for key, entry in entries.items():
        parent, separator, _suffix = key.partition("/")
        if separator and parent in entries:
            children.setdefault(parent, {})[key] = entry
    return children


def _sub_controls(
    parent_key: str,
    entry: Mapping[str, Any],
    flat_entries: Mapping[str, Any],
    lookup: _Lookup,
) -> tuple[Control, ...]:
    """Return the parent's sub-controls, nested first then flat (SR-4.5).

    Identity per SR-4.5 (WP-G.13 T-18): a ``subControls`` key containing ``/``
    is the identity **verbatim**; a bare key completes to
    ``<parent's effective command address>/<key>`` — the parent's
    ``uuidAction``, or its file key when that is missing.  A flat sibling key is
    its own identity, and it dedups against a nested entry of the same identity
    with the **nested entry first** (vector ``SP-35``).  Each entry keeps its own
    payload and its parent's file key, so one identity claimed under two parents
    stays listed under both (vector ``SP-34``).
    """
    ordered: dict[str, Control] = {}
    prefix = text_or_none(entry.get("uuidAction")) or parent_key
    nested = entry.get("subControls")
    if isinstance(nested, Mapping):
        for key, sub_entry in nested.items():
            if isinstance(sub_entry, Mapping) and isinstance(key, str) and key:
                identity = key if "/" in key else f"{prefix}/{key}"
                ordered.setdefault(identity, _control(identity, sub_entry, lookup, parent=parent_key))
    for flat_key, flat_entry in flat_entries.items():
        ordered.setdefault(flat_key, _control(flat_key, flat_entry, lookup, parent=parent_key))
    return tuple(ordered.values())


def _control(
    key: str,
    entry: Mapping[str, Any],
    lookup: _Lookup,
    *,
    parent: str | None = None,
    sub_controls: tuple[Control, ...] = (),
) -> Control:
    """Build one generic control from its file entry (SR-4.1)."""
    details = entry.get("details")
    details = details if isinstance(details, Mapping) else {}
    control_type = text_or_none(entry.get("type")) or ""
    control_class = _control_class(control_type)
    return control_class(
        uuid=key,
        uuid_action=text_or_none(entry.get("uuidAction")) or key,
        name=text_or_none(entry.get("name")) or "",
        type=control_type,
        room=_resolve(entry.get("room"), lookup.rooms),
        category=_resolve(entry.get("cat"), lookup.categories),
        states=_string_map(entry.get("states")),
        details=_read_only(details),
        sub_controls=sub_controls,
        parent=parent,
        is_secured=_flag(entry.get("isSecured")),
        restrictions=Restrictions(bits=_whole_number(entry.get("restrictions")) or 0),
        lockable=_flag(details.get("jLockable")),
        has_history=_flag(details.get("hasHistory")),
        has_control_notes=_flag(entry.get("hasControlNotes")),
        statistic=_statistic(entry.get("statistic")),
        visualised=bool(control_type),  # SR-3.9: an empty type means "do not visualise"
        raw=_read_only(entry),
        _rating=_whole_number(entry.get("defaultRating")),
    )


def _resolve(key: object, resolved: Mapping[str, Any]) -> Any:
    """Resolve a room or category uuid, ``None`` when missing or dangling (SR-4.1)."""
    return resolved.get(key) if isinstance(key, str) else None


def _statistic(block: object) -> StatisticInfo | None:
    """Build the v1 statistic block, or ``None`` (SR-5.6).

    The frequency code is delivered raw — it is a code, not a unit.  The
    outputs container key and container shape are not pinned by any allowed
    source (the document lists the members, not the spelling of the list), so
    ``output`` and ``outputs`` are both read, as a list or as a keyed object,
    **[I]** and named in this lane's report as the open shape question.
    ``statisticV2`` stays raw (SR-5.6).
    """
    if not isinstance(block, Mapping):
        return None
    container = block.get("output")
    if not isinstance(container, Mapping | list):
        container = block.get("outputs")
    members = container.values() if isinstance(container, Mapping) else container if isinstance(container, list) else ()
    outputs = tuple(_statistic_output(member) for member in members if isinstance(member, Mapping))
    return StatisticInfo(frequency=_whole_number(block.get("frequency")) or 0, outputs=outputs)


def _statistic_output(member: Mapping[str, Any]) -> StatisticOutput:
    """Build one output of a v1 statistic block (SR-5.6)."""
    return StatisticOutput(
        id=_whole_number(member.get("id")) or 0,
        name=text_or_none(member.get("name")) or "",
        format=text_or_none(member.get("format")) or "",
        uuid=text_or_none(member.get("uuid")) or "",
        visu_type=_whole_number(member.get("visuType")),
    )


def _control_class(control_type: str) -> type[Control]:
    """Return the registered class for a Loxone type name, or the generic control (SR-3.9).

    SR-3.9 hands this layer the registry hook and `docs/spec/controls/README.md`
    §Registration says where the table lives: ``aioloxone.controls.CONTROL_TYPES``,
    filled by each family module through the shared module.  That package
    imports this layer, so the table is read **at parse time** through a
    function-local import — a module-level import would make
    ``import aioloxone.controls`` fail on a cycle whenever the controls package
    is the entry point.

    An empty type string means *do not visualise* [D Structure File v17 p. 15],
    not "unknown", so it takes the generic shape without a word about it; a
    name the table does not hold is unknown and is noted once per process at
    debug level (SR-3.9's noise control), by its length only and no project text.
    """
    if not control_type:
        return Control
    from aioloxone.controls import CONTROL_TYPES  # noqa: PLC0415 - parse-time on purpose: controls imports this layer

    control_class = CONTROL_TYPES.get(control_type)
    if control_class is not None:
        return control_class
    _note_unknown_type(control_type)
    return Control


def _note_unknown_type(control_type: str) -> None:
    """Log each distinct unknown type string once per process at debug level (SR-3.9).

    The type string itself is never logged: an unvalidated string in a raw
    document can carry anything, an identifier-shaped name included (reviews
    P.11c item 9 and P.11d item 1). The line names its length only.
    """
    if control_type not in _LOGGED_TYPES:
        _LOGGED_TYPES.add(control_type)
        _LOGGER.debug(
            "a control type with no registered class (%d characters): generic control",
            len(control_type),
        )


def _string_map(states: object) -> Mapping[str, str]:
    """Return the state-name → uuid map, dropping anything not a string (SR-1.2)."""
    if not isinstance(states, Mapping):
        return MappingProxyType({})
    return _read_only({key: value for key, value in states.items() if isinstance(key, str) and isinstance(value, str)})


def _section(document: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    """Return a section as a mapping; a section of the wrong shape is empty (SR-1.4)."""
    section = document.get(key)
    return section if isinstance(section, Mapping) else {}


def _flag(value: object) -> bool:
    """Return a boolean field; anything but a JSON ``true`` is false."""
    return value is True


def _number(value: object) -> float | None:
    """Return a finite, float-representable number field [policy]."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _whole_number(value: object) -> int | None:
    """Return an integer field: a JSON integer and never a bool, else ``None`` (SR-1.4).

    SR-1.4 gives a wrong-typed field one answer — fall back to the field's
    default — and states the integer default as ``0``/absent.  A JSON integer
    is what an integer field *is*; ``true`` is not the number ``1`` [policy]
    and ``3.0`` is a different JSON type, not a spelling of ``3``, so neither
    reaches the model.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _read_only[K, V](values: Mapping[K, V]) -> Mapping[K, V]:
    """Return a read-only view of ``values`` (SR-1.5, SR-4.4).

    The view is *live* for the plain dict a parsed document is made of: SR-4.4
    pins that ``raw`` is the mapping you passed, mutations included.  A
    :class:`~collections.abc.Mapping` that is not a dict has no such identity, so
    it is snapshotted instead.
    """
    if not isinstance(values, dict):
        return MappingProxyType(dict(values))
    return MappingProxyType(values)
