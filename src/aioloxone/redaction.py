"""The one redaction rule set (CG-3, `structure.md` SR-7.5/SR-7.6, CG-G10-6).

Personal and secret data has exactly one place in the library that decides
what it is: this module. The serialiser (:func:`aioloxone.contract.to_jsonable`)
asks the rules here and holds no rule of its own, and a field outside these
sets is not "personal by feel" (CG-G10-6 rule 1, T-45: exactly one such set
exists library-wide).

Two sets, deliberately different in meaning:

``PERSONAL_FIELDS``
    `structure.md` SR-7.5 — the personal fields *of the structure file*,
    grouped by where they sit: the serial number, Miniserver name, project
    name, local and remote URLs, hostname, location address,
    latitude/longitude/altitude, currency, the current user's name and uuid,
    media-server MAC/hosts, and every project-chosen name (rooms,
    categories, controls, operating-mode names) — plus the user name of an
    NFC access-history entry, read outside the file and personal the same
    way (owner ruling 2026-12-06). This set **is** SR-7.5's list, and it is
    the only rule set this module exports (CG-G10-6 rule 1, T-45: exactly
    one such set exists library-wide); the structure-model view of it is
    pinned for the whole library by vector
    ``SI-31-personal-field-marks-pinned`` of
    `docs/spec/vectors/structure-index.json`, and ``tests/test_redaction.py``
    loads that vector rather than restating its values.

The secret values are held in the module-private ``_SECRET_FIELDS`` table:
the persisted token value (`docs/contract.md` §TokenData — "The token value
is a secret ... it never enters a log line"), the address members of the
resolved target record (`docs/contract.md` §Target — "Its members are
personal data ... never safe to log or serialise unredacted") and of the
transport's dial record, the session key and the visusalt hash, and the
serial the API-key probe reports (owner ruling 2026-12-06: the payload may
not print what a record's debug repr hides). That table is not a second
rule set and is deliberately not exported: ``PERSONAL_FIELDS`` stays
SR-7.5's list field for field, a caller's one question is
:func:`is_marked`, and the table still lives here and nowhere else so a
leak hunt has one file to read.

Threat model (orchestrator decision, fix round P.5e; `docs/contract.md`
§Serialisation): redaction protects against **accidental** exposure of
Miniserver and account data that flows through the library's own types and
documented paths — diagnostics, recordings, logs and reprs. It is not a
sandbox against consumer code written to defeat it. Within that model the
shareable walk is fail-closed and cheap: a record is published only when its
exact class is one of the library's registered record classes (by identity,
never by a module label), any other scalar or container type than the exact
built-ins — a ``@dataclass`` one included — is refused before its data is
read, so is any mapping key that is not exactly a ``str`` or an ``int``
before it is formatted, a ``to_jsonable`` is looked up without running a
descriptor and without falling back to the declared object's fields when it
is not one, and every refusal names only the class.
Refusal applies to values the serialiser would otherwise publish; a value
under an already-marked field or a raw personal section is marked or dropped,
not refused.

The behaviour these rules feed:

* :func:`redacted_payload` keeps the shapes and field names of
  ``to_jsonable(obj)`` and puts :data:`REDACTION_MARKER` where a marked value
  was, so a schema-validating consumer sees one document redacted or not
  (`docs/contract.md` §Serialisation; SR-7.6).
* Default-deny (owner ruling 2026-12-06, the anonymiser's principle): under
  ``redact=True`` a dataclass with no registered owner is **refused**, and a
  registered owner that publishes by allow-list emits only its listed
  fields. A dataclass field named on the never-shown floor — a ``name``,
  ``title``, ``message``, ``user``, ``ip``, ``mac``, ``host``, ``serial``,
  ``snr`` — is marked under every owner. The floor is about the fields of
  records; the keys of plain JSON data keep the owner-hint rules
  (orchestrator ruling (a), fix round P.5b).
* ``to_jsonable(obj, *, redact=None)`` keeps today's output by default — a
  general caller opts in (CG-3 as accepted 2026-11-01, with the owner's one
  change: the recorder in :mod:`aioloxone.testing` and the integration's
  diagnostics export never opt out).
* The whole-document payload — ``Structure.raw``, a control's ``details`` —
  is **never** serialised: ``to_jsonable`` refuses it rather than emitting a
  copy that happens to look clean, and ``redacted_payload`` leaves it out
  (SR-1.8, CG-G10-6 rule 3).
* Credential-state values are `structure.md` SR-7.1/SR-7.2's rule, replaced
  once at the structure index with the same marker text. They are not in the
  sets below, which are about the structure *file* and about secrets
  (CG-G10-6 rule 5).

This module is sans-I/O: no ``asyncio``, ``aiohttp``, sockets, files, clocks
or logging — it returns values and the caller's layer logs.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

__all__ = [
    "PERSONAL_FIELDS",
    "REDACTION_MARKER",
    "has_allow_list",
    "has_registered_owner",
    "hidden_repr",
    "holds_entries",
    "holds_keyed_entries",
    "is_allowed_field",
    "is_marked",
    "is_never_shown_field",
    "is_personal_field",
    "is_personal_section",
    "is_raw_block",
    "mapping_values_are_marked",
    "owner_hint",
    "owner_of",
    "redacted_payload",
    "refuses_serialisation",
    "refuses_unredacted",
]

#: The fixed replacement text (`structure.md` SR-7.2, `docs/contract.md`
#: §Ordering guarantees 5). One constant, so a marker-shaped string in a
#: payload always means one thing.
REDACTION_MARKER: Final[str] = "[redacted]"

#: SR-7.5's personal fields of the structure file, grouped by where they sit.
#: A group key is the snake_case name of the object the field sits on, except
#: ``project_names`` (every project-chosen name, spelled ``<holder>.<field>``)
#: and ``raw_personal_sections`` (a raw document section whose whole content
#: is personal: the media-server section carries the MAC addresses and hosts).
#: Pinned by vector ``SI-31`` — do not extend it from a hunch.
PERSONAL_FIELDS: Final[Mapping[str, frozenset[str]]] = {
    "ms_info": frozenset(
        {
            "altitude",
            "cat_title",
            "currency",
            "hostname",
            "latitude",
            "local_url",
            "location",
            "longitude",
            "ms_name",
            "project_name",
            "remote_url",
            "room_title",
            "serial_nr",
        }
    ),
    "current_user": frozenset({"name", "uuid"}),
    "project_names": frozenset(
        {
            "category.name",
            "control.name",
            "message_center.name",
            # The message-center entry is the same text as seen through the
            # MessageCenterEntry class instead of the section key.
            "message_center_entry.name",
            "operating_mode.text",
            "room.name",
            # The statistic block's display name is project text too; the key
            # path reaches it through the control, the class path through
            # StatisticOutput.
            "statistic_output.name",
        }
    ),
    # The NFC access-history user name: read outside the structure file, but
    # the same kind of personal text as `current_user.name` (owner ruling
    # 2026-12-06). Its debug repr hides it too; the payload must not be the
    # looser of the two paths.
    "nfc_access_event": frozenset({"user"}),
    "raw_personal_sections": frozenset({"mediaServer"}),
}

#: Credentials, crypto material and device addresses: the private half of
#: this module's marks, not a second exported rule set (see the module
#: docstring and CG-G10-6 rule 1). The token value; the address members of
#: the resolved target and of the transport's dial record (owner ruling
#: 2026-12-06: the debug reprs of `DialTarget` and `ApiKeyInfo` hide these,
#: and the shareable payload may not print what the debug view refuses to);
#: the session key and the visusalt hash; and the serial the API-key probe
#: reports.
_SECRET_FIELDS: Final[Mapping[str, frozenset[str]]] = {
    "command": frozenset({"action"}),
    "secured_request": frozenset({"action", "code"}),
    "token_data": frozenset({"token"}),
    "target": frozenset({"cloud_domain", "host", "port", "serial"}),
    "dial_target": frozenset({"cloud_domain", "host", "port"}),
    "api_key_info": frozenset({"serial"}),
    "session_key": frozenset({"iv", "key"}),
    "salt": frozenset({"hex"}),
}

#: Field names that hold a whole-document payload — never serialised
#: (`docs/contract.md` §Serialisation, SR-1.8).
_RAW_BLOCK_FIELDS: Final[frozenset[str]] = frozenset({"details", "raw"})

#: Container fields whose *values* are the marked leaf. ``operating_modes`` is
#: a mapping of mode number to mode name, so the ``project_names`` entry
#: ``operating_mode.text`` marks the values of that mapping, not a field of an
#: object; the value names the entry it instantiates, and the test asserts
#: every one of them is in :data:`PERSONAL_FIELDS`.
_MARKED_MAPPING_VALUES: Final[Mapping[str, str]] = {"operating_modes": "operating_mode.text"}

#: The ``project_names`` group, indexed once. A missing key is an import-time
#: failure, not a silent decision to stop redacting a project-chosen name.
_PROJECT_NAMES: Final[frozenset[str]] = PERSONAL_FIELDS["project_names"]

#: Owners named only by a ``project_names`` entry (``control.name`` ->
#: ``control``), so a payload's plain dicts resolve to them too.
_PROJECT_OWNERS: Final[frozenset[str]] = frozenset(leaf.split(".", 1)[0] for leaf in _PROJECT_NAMES)

#: Group keys of both sets: what an object's own fields are looked up under.
_OWNERS: Final[frozenset[str]] = frozenset(PERSONAL_FIELDS) | frozenset(_SECRET_FIELDS) | _PROJECT_OWNERS

#: Field names no owner may ever show (owner ruling 2026-12-06): a name,
#: title, message or user is project or personal text wherever it sits, and
#: an ip/mac/host/serial/snr is a device address or identity. This is a
#: floor under every owner, not a second field list — an allow-list entry
#: cannot re-allow one of these names. It applies to the **fields of a
#: dataclass** only: a plain mapping key spelled like one is the caller's own
#: data, judged by :func:`owner_hint` and the marks like any other key
#: (orchestrator ruling (a), fix round P.5b — a shape-only snippet's ``name``
#: key holds a JSON type name, not project text).
_NEVER_SHOWN_FIELD_NAMES: Final[frozenset[str]] = frozenset(
    {"host", "ip", "mac", "message", "name", "serial", "snr", "title", "user"}
)

#: The allow-list half of default-deny (owner ruling 2026-12-06, the same
#: principle as the anonymiser): under ``redact=True`` a dataclass with no
#: registered owner is **refused** outright, and a record whose owner is
#: allow-listed here emits **only what is listed** — anything else carries
#: the marker, so a field added later is hidden until its owner lists it.
#: The owners listed here are the records the recorder
#: (:mod:`aioloxone.testing`) and the integration's diagnostics export
#: consume, plus the credential and address records of `_SECRET_FIELDS`
#: and the NFC access record; everything else has no payload until someone
#: registers one and a reviewer says which of its fields may travel. Marked fields of a
#: listed owner still print as the marker (``control.name`` stays marked
#: although ``control`` lists what it shows).
_ALLOWED_FIELDS: Final[Mapping[str, frozenset[str]]] = {
    # The contract-v1 shapes: identities and numbers, plus the reason strings
    # and state texts the contract itself publishes. `schema/contract-v1.json`
    # pins these field sets; the lists match it leaf for leaf.
    "auth_required": frozenset({"reason"}),
    "command": frozenset({"action", "uuid", "verify"}),
    "command_result": frozenset({"code", "value", "verified"}),
    "connection_changed": frozenset({"close_code", "reason", "state"}),
    "daytimer_entry": frozenset({"from_minutes", "mode", "need_activate", "to_minutes", "value"}),
    "daytimer_event": frozenset({"default_value", "entries", "uuid"}),
    "out_of_service": frozenset(),
    "session_stats": frozenset(
        {
            "bytes_in",
            "bytes_out",
            "messages_in",
            "messages_out",
            "reconnects",
            "refresh_failures",
            "seconds_since_keepalive",
        }
    ),
    "slots_exhausted": frozenset({"code"}),
    "snapshot": frozenset({"states", "structure"}),
    "state_value": frozenset({"confirmed", "ts", "value"}),
    "structure_changed": frozenset({"last_modified"}),
    "text_state_event": frozenset({"icon_uuid", "text", "uuid"}),
    "token_changed": frozenset({"token"}),
    "verify_spec": frozenset({"predicate", "state_uuid", "timeout"}),
    "weather_entry": frozenset(
        {
            "barometric_pressure",
            "dew_point",
            "perceived_temperature",
            "precipitation",
            "relative_humidity",
            "solar_radiation",
            "temperature",
            "timestamp_raw",
            "weather_type",
            "wind_direction",
            "wind_speed",
        }
    ),
    "weather_event": frozenset({"entries", "last_update", "uuid"}),
    # The parsed structure itself (fix round P.5c): its lean view's fields
    # (SR-1.8), walked as typed records under ``redact=True`` so every room,
    # category and control is judged by its own class. ``raw`` and ``index``
    # are not listed because the lean view never publishes them.
    "structure": frozenset(
        {
            "all_controls",
            "categories",
            "controls",
            "global_states",
            "last_modified",
            "message_center",
            "ms_info",
            "operating_modes",
            "rooms",
            "weather_server",
        }
    ),
    "global_states": frozenset({"states"}),
    # The structure-model records whose redacted payload the integration's
    # diagnostics read: shown = the record's own wiring view (what its repr
    # shows); the SR-7.5 personal fields keep carrying markers.
    "control": frozenset(
        {
            "category",
            "has_control_notes",
            "has_history",
            "is_secured",
            "lockable",
            "parent",
            "restrictions",
            "room",
            "statistic",
            "states",
            "sub_controls",
            "type",
            "uuid",
            "uuid_action",
            "visualised",
        }
    ),
    "room": frozenset({"default_rating", "image", "uuid"}),
    "category": frozenset({"color", "color_shade", "default_rating", "type", "uuid"}),
    "current_user": frozenset({"change_password", "is_admin", "user_rights"}),
    "ms_info": frozenset(
        {"current_user", "generation", "language_code", "sort_by_rating", "square_measure", "temp_unit"}
    ),
    "statistic_info": frozenset({"frequency", "outputs"}),
    "statistic_output": frozenset({"format", "id", "uuid", "visu_type"}),
    "message_center_entry": frozenset({"states", "uuid", "uuid_action"}),
    "restrictions": frozenset({"bits"}),
    "format_info": frozenset({"kind", "precision", "unit"}),
    "weather_server_info": frozenset({"formats", "states"}),
    # The records whose secrets and addresses `_SECRET_FIELDS` and the NFC
    # group mark (fix round P.5b, G4): each lists exactly what its own debug
    # repr shows, so a field a subclass adds — a password, a code, an
    # address — carries the marker instead of travelling verbatim. The marks
    # stay: they are how `is_marked` answers for these owners.
    "token_data": frozenset({"client_uuid", "hash_alg", "token_rights", "unsecure_password", "valid_until"}),
    "api_key_info": frozenset({"https_status", "is_in_trust", "local", "version"}),
    "dial_target": frozenset({"scheme"}),
    "nfc_access_event": frozenset({"output", "ts", "type"}),
    "salt": frozenset({"created", "uses"}),
    "secured_request": frozenset({"uuid", "created"}),
    "session_key": frozenset(),
}


def _snake(name: str) -> str:
    """Snake-case a class name: ``WeatherServerInfo`` -> ``weather_server_info``."""
    out: list[str] = []
    for index, char in enumerate(name):
        if char.isupper() and index and not name[index - 1].isupper():
            out.append("_")
        out.append(char.lower())
    return "".join(out)


def hidden_repr(obj: Any, shown: Iterable[str], *, hidden: str = "'***'") -> str:
    """Render a dataclass like its default ``repr``, showing only what is listed.

    This is the one implementation of a hiding ``repr`` in the library. A
    class hands over the field names it says are safe to print; **every
    other field renders as ``hidden``**, so a field added later is hidden
    until its owner lists it — the safe-by-default rule the per-class
    literal ``repr``s were asked to keep (AGENTS rule 2). A field declared
    ``repr=False`` stays absent from the text entirely, exactly as the
    default ``repr`` omits it.

    Args:
        obj: The dataclass instance to render.
        shown: The field names whose values may appear; anything else, and
            anything added later, is replaced by the mark.
        hidden: The replacement text for one hidden field.

    Returns:
        The rendered text: ``ClassName(field=value, ...)`` in field order.

    Raises:
        TypeError: If ``obj`` is not a dataclass instance.
    """
    shown_names = frozenset(shown)
    parts = [
        f"{field_.name}={getattr(obj, field_.name)!r}" if field_.name in shown_names else f"{field_.name}={hidden}"
        for field_ in fields(obj)
        if field_.repr
    ]
    return f"{type(obj).__name__}({', '.join(parts)})"


#: Records whose every member is a device address or an identity, so an
#: unredacted serialisation is refused outright: `docs/contract.md` §Target —
#: "the record is safe to *hold* and to pass to a hostname builder but never
#: safe to log or serialise unredacted". This is not a second personal-field
#: set: it names which *record* cannot be published, not which field is personal.
_UNREDACTABLE_OWNERS: Final[frozenset[str]] = frozenset({"target"})

#: Records carrying a credential this library must never publish in any
#: form — refused with ``redact=False`` *and* with ``redact=True``, because
#: a marker-shaped payload of them would still advertise which channel holds
#: a usable pair (SR-7.4: "secured details are never serialised"; AGENTS
#: rule 2). Owner names are what :func:`owner_of` derives from the class
#: names — including the doubled underscore of the private pair class.
_NEVER_SERIALISED_OWNERS: Final[frozenset[str]] = frozenset({"secured_details", "__channel_credentials"})

#: Both refusal sets. Their names join :func:`owner_of`'s **class** lookup so
#: a ``@dataclass`` subclass of a refused record resolves to the refused
#: ancestor's owner instead of its own class name: the decorator hands the
#: subclass a fresh name, and judging it by that name would answer with a
#: full payload of what its base exists to hide. They deliberately do **not**
#: join :func:`owner_hint`'s key lookup — a plain document key names no
#: refused record, and inheriting the parent's owner is the fail-safe.
_REFUSAL_OWNERS: Final[frozenset[str]] = _UNREDACTABLE_OWNERS | _NEVER_SERIALISED_OWNERS

#: What a **class** name is matched against in :func:`owner_of`. The
#: allow-listed owners join it (fix round P.5c) so the library's own
#: per-type subclasses — every registered control type is a ``Control`` —
#: are judged by their base's list. A consumer's subclass resolves the same
#: way, but the redacted walk refuses it before its owner is asked (fix
#: rounds P.5d and P.5e: only the library's own record classes, by identity,
#: are published).
_CLASS_OWNERS: Final[frozenset[str]] = _OWNERS | _REFUSAL_OWNERS | frozenset(_ALLOWED_FIELDS)


def refuses_unredacted(owner: str) -> bool:
    """Return whether an object of ``owner`` may not be serialised unredacted.

    A caller that needs a payload of it passes ``redact=True`` (or calls
    :func:`redacted_payload`), which produces the same shape with markers.

    Args:
        owner: The redaction owner of the object about to be serialised.

    Returns:
        True when only a redacted payload of it is allowed.
    """
    return owner in _UNREDACTABLE_OWNERS


def refuses_serialisation(owner: str) -> bool:
    """Return whether an object of ``owner`` may not be serialised at all.

    A record listed here carries a credential whose *presence and shape* is
    already a disclosure, so unlike :func:`refuses_unredacted` a redacted
    payload of it does not exist either: both serialisation modes raise
    (SR-7.4, AGENTS rule 2).

    Args:
        owner: The redaction owner of the object about to be serialised.

    Returns:
        True when no payload of it is allowed in either mode.
    """
    return owner in _NEVER_SERIALISED_OWNERS


def owner_of(node: object) -> str:
    """Return the group key a node's own fields are looked up under.

    The leaf class's snake_case name is the owner when it is a registered
    one; otherwise the nearest base class whose name is, matched in MRO
    order. A registered per-type control (``IRoomControllerV2``) is a
    subclass of ``Control`` and carries the *same* ``name`` field, so
    SR-7.5's ``control.name`` mark applies to it — judging it by its own
    class name would let a real control's name reach a shareable payload.
    The refused owners are part of this lookup too, so a subclass of a
    refused record inherits its refusal. This mirrors `structure/model.py`'s
    ``_serialisable_field``, which already matches ``raw``/``details``
    across the whole hierarchy.

    Args:
        node: Any value being serialised.

    Returns:
        The snake_case name of the node's own class or nearest owner
        base; the leaf's own name when no class in the hierarchy is a
        registered owner; ``""`` for anything that is not a dataclass
        instance — the empty owner never matches a marked field, so plain
        JSON data is judged by :func:`owner_hint` instead.
    """
    if not (is_dataclass(node) and not isinstance(node, type)):
        return ""
    leaf = _snake(type(node).__name__)
    if leaf in _CLASS_OWNERS:
        return leaf
    for base in type(node).__mro__[1:]:
        owner = _snake(base.__name__)
        if owner in _CLASS_OWNERS:
            return owner
    return leaf


def is_personal_field(owner: str, key: str) -> bool:
    """Return whether SR-7.5 marks ``owner.key`` as project or personal data."""
    if key in PERSONAL_FIELDS.get(owner, frozenset()):
        return True
    return f"{owner}.{key}" in _PROJECT_NAMES


def _is_secret_field(owner: str, key: str) -> bool:
    """Return whether ``owner.key`` carries a credential or a device address."""
    return key in _SECRET_FIELDS.get(owner, frozenset())


def is_raw_block(owner: str, key: str) -> bool:
    """Return whether ``owner.key`` is a whole-document payload.

    The owner is part of the signature so the serialiser can ask the same
    question for a dataclass field and for a plain document key; the answer
    depends on the name alone, because a raw block is raw wherever it sits.
    """
    del owner
    return key in _RAW_BLOCK_FIELDS


def mapping_values_are_marked(container_key: str) -> bool:
    """Return whether the values of ``container_key`` are themselves marked.

    This is how an operating-mode name — a bare string in a mapping of mode
    number to text — is recognised without a second field list.
    """
    return container_key in _MARKED_MAPPING_VALUES


def is_personal_section(key: str) -> bool:
    """Return whether the section behind ``key`` is personal *as a whole*.

    The media-server section of the raw document carries MAC addresses and
    hosts, so SR-7.5 marks it by section rather than by enumerating its keys —
    which is also how vector ``SI-31`` pins it.
    """
    return key in PERSONAL_FIELDS["raw_personal_sections"]


def owner_hint(key: str, parent_owner: str) -> str:
    """Return the owner a mapping reached through ``key`` is judged under.

    A payload of plain dicts carries no class names, so the key that led to a
    mapping names its owner: ``rooms`` holds rooms, ``all_controls`` holds
    controls, ``ms_info`` holds the ms-info fields. A key that names no owner
    — a uuid, an operating-mode number — inherits the parent's owner, which is
    the fail-safe direction: an unrecognised key cannot un-mark a field.

    Args:
        key: The mapping key that led here.
        parent_owner: The owner in force for the enclosing object.

    Returns:
        The owner in force for the value behind ``key``.
    """
    if key in _OWNERS:
        return key
    for candidate in (key, _singular(key)):
        if candidate in _OWNERS:
            return candidate
        if candidate.startswith("all_") and candidate[4:] in _OWNERS:
            return candidate[4:]
    return parent_owner


#: The structure sections that hold **entries** keyed by uuid or file key —
#: the typed ``Mapping[str, <record>]`` fields of the structure model. An
#: entry key is an identity the project chose, never a field name, so it
#: cannot switch the owner its section put in force (fix round P.5c: a room
#: filed under ``token_data`` stayed a room).
_ENTRY_CONTAINERS: Final[frozenset[str]] = frozenset(
    {"all_controls", "categories", "controls", "message_center", "rooms"}
)


def holds_entries(container: str) -> bool:
    """Return whether the mapping behind ``container`` holds keyed entries.

    The keys of such a mapping are identities, not fields: the walk judges
    every entry under the section's own owner instead of asking
    :func:`owner_hint` about the key, so a key spelled like another owner
    cannot drop the section's marks.

    Args:
        container: The field or key that led to the mapping.

    Returns:
        True when the mapping's keys name entries rather than fields.
    """
    return container in _ENTRY_CONTAINERS


#: The typed record fields whose mapping keys are data — keyed identities
#: (uuids, file keys) or Loxone state names whose values are state uuids —
#: by owner (fix round P.5d). Every other mapping-valued field is an ordinary
#: mapping and keeps the owner and container rules of :func:`owner_hint`.
_KEYED_FIELDS: Final[Mapping[str, frozenset[str]]] = {
    "structure": _ENTRY_CONTAINERS,
    "control": frozenset({"states"}),
    "global_states": frozenset({"states"}),
    "message_center_entry": frozenset({"states"}),
    "weather_server_info": frozenset({"states"}),
    "snapshot": frozenset({"states"}),
}


def holds_keyed_entries(owner: str, field_name: str) -> bool:
    """Return whether the record field ``owner.field_name`` maps data keys to entries.

    Args:
        owner: The redaction owner of the record.
        field_name: The mapping-valued field.

    Returns:
        True when the field's keys are identities or state names; False for an
        ordinary mapping field, whose keys keep naming owners.
    """
    return field_name in _KEYED_FIELDS.get(owner, frozenset())


def _singular(key: str) -> str:
    """Singularise a container key: ``controls`` -> ``control``, ``categories`` -> ``category``."""
    if key.endswith("ies"):
        return f"{key[:-3]}y"
    if key.endswith("s"):
        return key[:-1]
    return key


def is_marked(owner: str, key: str) -> bool:
    """Return whether the value behind ``owner.key`` must carry the marker.

    This is the one question a caller asks of a key. It joins the exported
    personal field set and the module-private secret table, so no consumer
    has to know how many tables sit behind it and no second rule set is
    published. A dataclass field also answers to the never-shown floor,
    :func:`is_never_shown_field`, which plain mapping keys do not.
    """
    return is_personal_field(owner, key) or _is_secret_field(owner, key)


def is_never_shown_field(name: str) -> bool:
    """Return whether a dataclass field called ``name`` is always marked.

    The floor under every owner (owner ruling 2026-12-06): a record field
    named like personal text or a device address carries the marker in a
    shareable payload whatever its owner lists. It is asked for the fields
    of a dataclass only; plain JSON keys are judged by :func:`is_marked`
    alone (orchestrator ruling (a), fix round P.5b).

    Args:
        name: The dataclass field about to be published.

    Returns:
        True when the field's value must be the marker.
    """
    return name in _NEVER_SHOWN_FIELD_NAMES


def has_registered_owner(owner: str) -> bool:
    """Return whether ``owner`` is a record this rule set knows.

    Default-deny under ``redact=True`` (owner ruling 2026-12-06): a
    dataclass whose owner is registered nowhere — not in the personal or
    secret tables, not refused, not allow-listed — has no redacted payload;
    the serialiser refuses it instead of passing its fields through
    verbatim. Registration is the decision that a record's remaining
    fields may travel; :data:`_ALLOWED_FIELDS` says which ones.

    Args:
        owner: The redaction owner derived from the record's class.

    Returns:
        True when the record has a registered owner.
    """
    return owner in _CLASS_OWNERS or owner in _ALLOWED_FIELDS


def has_allow_list(owner: str) -> bool:
    """Return whether ``owner`` publishes by allow-list rather than by marks.

    Args:
        owner: The redaction owner of the record being serialised.

    Returns:
        True when only :func:`is_allowed_field` fields may carry values.
    """
    return owner in _ALLOWED_FIELDS


def is_allowed_field(owner: str, key: str) -> bool:
    """Return whether the allow-listed ``owner`` may show ``key`` with a value.

    Args:
        owner: The redaction owner of the record being serialised.
        key: The field or key about to be published.

    Returns:
        True when ``owner.key`` is on the allow-list; False (marker) for
        anything unlisted, including a field the record grows later.
    """
    return key in _ALLOWED_FIELDS.get(owner, frozenset())


def redacted_payload(obj: object) -> object:
    """Return ``obj`` as shareable JSON data: same shapes, same names, markers.

    Equivalent to ``to_jsonable(obj, redact=True)``. The shapes and field
    names are preserved so one schema validates a redacted payload and an
    unredacted one alike; a marked value becomes :data:`REDACTION_MARKER`, a
    whole-document block is left out, and every value behind a raw personal
    section is marked (`docs/contract.md` §Serialisation, SR-7.6, CG-G10-6).

    Args:
        obj: Anything the contract serialises — a contract object, an event, a
            snapshot, a structure, or plain JSON data.

    Returns:
        The payload with every personal and secret value replaced.

    Raises:
        TypeError: If ``obj`` holds something outside the contract's shapes
            (`docs/contract.md` §Serialisation: "anything outside the contract
            raises ``TypeError``").
    """
    from aioloxone.contract import to_jsonable  # noqa: PLC0415 - one-way import graph, see the module docstring

    return to_jsonable(obj, redact=True)
