"""One pure parse step: the raw document in, frozen typed data out.

``parse_structure`` accepts the bytes/str body or an already-loaded mapping
and returns an :class:`~aioloxone.structure.model.Structure`. It is
tolerant by contract: missing optional sections are empty, malformed
entries are skipped instead of raising (CORE-32, fuzzed structure files
must not crash a consumer [O fork]), and unknown control types stay plain
``Control`` instances logged once at DEBUG [policy, R4 §3.8]. It never
mutates its input — the fork shared one parsed structure across setups and
platforms that wrote into it in place, poisoning every later consumer
(R1 §2.2 item 3), so here the model is frozen and the input untouched.

The raw document is kept on ``Structure.raw`` for diagnostics and the
unsupported-control snippet (A.26/B.26) only; nested values are shared with
the input, which nothing in this package writes.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping
from dataclasses import replace
from types import MappingProxyType
from typing import Any, Final

from aioloxone.errors import LoxoneUnsupportedError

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
    _freeze,
)
from .units import TemperatureUnit

__all__ = ["check_and_decode_if_needed", "clean_up_control", "parse_structure"]

_LOGGER: Final = logging.getLogger("aioloxone.structure")

#: Control-type registry seam (WP-A.12). The area modules of
#: ``aioloxone.controls`` subclass this module's ``Control``, so importing
#: the registry at parse *import* time is a cycle: whichever package is
#: imported first half-initialises the other (the stub area modules of
#: A.8 hid this). ``None`` means "resolve from ``aioloxone.controls`` when
#: parsing" — by then both packages are complete. Tests monkeypatch this
#: name to inject a temporary registry.
CONTROL_TYPES: Mapping[str, type[Control]] | None = None

#: ``reason`` carried by ``LoxoneUnsupportedError`` for undecidable documents.
_FEATURE: Final = "structure-file"

#: Unknown control types already logged (once each, per process) [policy R4 §3.8].
_logged_unknown_types: set[str] = set()

_SALT_PREFIX_RE: Final = re.compile(r"^salt/[0-9a-fA-F]+")


def check_and_decode_if_needed(message: bytes | str) -> str:
    """Decode a frame to text: UTF-8 with a latin-1 fallback [X, fork ``message.py:21-35``].

    latin-1 never fails (every byte maps to a code point) and is the safe
    last resort for the single-byte frames a Miniserver sends for non-UTF-8
    text states.
    """
    if isinstance(message, str):
        return message
    try:
        return message.decode("utf-8")
    except UnicodeDecodeError:
        return message.decode("latin-1")


def clean_up_control(control: bytes | str) -> str:
    """Strip the ``salt/<hex>`` prefix an encrypted LL reply puts before a path.

    [X, fork ``message.py:143-148``]: the library hands this to the transport

    (A.6) when a reply's ``control`` path must be matched against structure
    uuids.
    """
    text = check_and_decode_if_needed(control)
    return _SALT_PREFIX_RE.sub("", text)


def _opt_str(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _opt_int(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _opt_float(value: object) -> float | None:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    return None


def _str_mapping(value: object) -> Mapping[str, str]:
    if not isinstance(value, Mapping):
        return MappingProxyType({})
    return _freeze({key: text for key, text in value.items() if isinstance(text, str)})


def _load(data: bytes | str | Mapping[str, Any]) -> Mapping[str, Any]:
    """Decode/accept the document; anything but a JSON object is unsupported."""
    if isinstance(data, Mapping):
        return data
    text = check_and_decode_if_needed(data)
    try:
        loaded = json.loads(text)
    except ValueError as exc:
        msg = f"{_FEATURE} is not valid JSON"
        raise LoxoneUnsupportedError(_FEATURE, msg) from exc
    if not isinstance(loaded, Mapping):
        msg = f"{_FEATURE} must be a JSON object"
        raise LoxoneUnsupportedError(_FEATURE, msg)
    return loaded


def _parse_current_user(value: object) -> CurrentUser | None:
    if not isinstance(value, Mapping):
        return None
    rights = value.get("userRights")
    return CurrentUser(
        uuid=_opt_str(value.get("uuid")) or "",
        name=_opt_str(value.get("name")) or "",
        is_admin=bool(value.get("isAdmin")),
        change_password=bool(value.get("changePassword")),
        user_rights=tuple(item for item in rights if isinstance(item, str)) if isinstance(rights, list) else (),
    )


def _parse_ms_info(value: object) -> MsInfo:
    """``msInfo`` [D Structure File v17]; absent or malformed → defaults."""
    info: Mapping[str, Any] = value if isinstance(value, Mapping) else {}
    return MsInfo(
        serial_nr=_opt_str(info.get("serialNr")),
        ms_name=_opt_str(info.get("msName")),
        project_name=_opt_str(info.get("projectName")),
        local_url=_opt_str(info.get("localUrl")),
        remote_url=_opt_str(info.get("remoteUrl")),
        hostname=_opt_str(info.get("hostname")),
        temp_unit=(
            TemperatureUnit.FAHRENHEIT if info.get("tempUnit") == 1 else TemperatureUnit.CELSIUS
        ),  # 0 = °C, 1 = °F [D]; unknown stays °C (fork behaviour)
        currency=_opt_str(info.get("currency")),
        # v17 spells this "squareMeasureligh"; real files send "squareMeasure" [O].
        square_measure=_opt_str(info.get("squareMeasure")) or _opt_str(info.get("squareMeasureligh")),
        location=_opt_str(info.get("location")),
        latitude=_opt_float(info.get("latitude")),
        longitude=_opt_float(info.get("longitude")),
        altitude=_opt_float(info.get("altitude")),
        cat_title=_opt_str(info.get("catTitle")),
        room_title=_opt_str(info.get("roomTitle")),
        generation=MiniserverType.from_code(info.get("miniserverType")),
        sort_by_rating=bool(info.get("sortByRating")),
        current_user=_parse_current_user(info.get("currentUser")),
        language_code=_opt_str(info.get("languageCode")),
    )


def _parse_rooms(value: object) -> dict[str, Room]:
    rooms: dict[str, Room] = {}
    if isinstance(value, Mapping):
        for uuid, entry in value.items():
            if not isinstance(uuid, str) or not isinstance(entry, Mapping):
                continue
            rooms[uuid] = Room(
                uuid=uuid,
                name=_opt_str(entry.get("name")) or "",
                image=_opt_str(entry.get("image")),
                default_rating=_opt_int(entry.get("defaultRating")),
            )
    return rooms


def _parse_categories(value: object) -> dict[str, Category]:
    categories: dict[str, Category] = {}
    if isinstance(value, Mapping):
        for uuid, entry in value.items():
            if not isinstance(uuid, str) or not isinstance(entry, Mapping):
                continue
            categories[uuid] = Category(
                uuid=uuid,
                name=_opt_str(entry.get("name")) or "",
                type=_opt_str(entry.get("type")),
                color=_opt_int(entry.get("color")),
                color_shade=_opt_int(entry.get("colorShade")),
                default_rating=_opt_int(entry.get("defaultRating")),
            )
    return categories


def _parse_operating_modes(value: object) -> dict[int, str]:
    """Ids 0-11 and -1…-6 with project-text names [O]."""
    modes: dict[int, str] = {}
    if isinstance(value, Mapping):
        for key, name in value.items():
            if not isinstance(name, str):
                continue
            try:
                modes[int(key)] = name
            except (TypeError, ValueError):
                continue
    return modes


def _parse_statistic(value: object) -> StatisticInfo | None:
    if not isinstance(value, Mapping):
        return None
    outputs: list[StatisticOutput] = []
    raw_outputs = value.get("outputs")
    if isinstance(raw_outputs, list):
        for entry in raw_outputs:
            if not isinstance(entry, Mapping):
                continue
            outputs.append(
                StatisticOutput(
                    id=_opt_int(entry.get("id")) or 0,
                    name=_opt_str(entry.get("name")) or "",
                    format=_opt_str(entry.get("format")) or "",
                    uuid=_opt_str(entry.get("uuid")) or "",
                    visu_type=_opt_int(entry.get("visuType")),
                )
            )
    return StatisticInfo(frequency=_opt_int(value.get("frequency")) or 0, outputs=tuple(outputs))


def _registry() -> Mapping[str, type[Control]]:
    """Read the control-type registry, lazily resolving the seam.

    Uses the patched ``CONTROL_TYPES`` when a test set one, else imports
    the live ``aioloxone.controls`` registry (see the seam above,
    WP-A.12).
    """
    if CONTROL_TYPES is not None:
        return CONTROL_TYPES
    import aioloxone.controls  # noqa: PLC0415 - lazy: the registry seam above

    return aioloxone.controls.CONTROL_TYPES


def _control_type(type_name: str) -> type[Control]:
    registry = _registry()
    if type_name and type_name not in registry and type_name not in _logged_unknown_types:
        _logged_unknown_types.add(type_name)
        _LOGGER.debug("unknown control type %r: kept as plain Control", type_name)
    return registry.get(type_name, Control)


def _parse_control(
    key: str,
    entry: object,
    parent: str | None,
    rooms: Mapping[str, Room],
    categories: Mapping[str, Category],
) -> Control | None:
    """One control entry; malformed → ``None`` (skip, never raise)."""
    if not isinstance(entry, Mapping):
        return None
    raw_states = entry.get("states")
    states = _str_mapping(raw_states)
    raw_details = entry.get("details")
    details: Mapping[str, Any] = raw_details if isinstance(raw_details, Mapping) else {}
    sub_controls = _parse_sub_controls(entry.get("subControls"), key, rooms, categories)
    type_name = _opt_str(entry.get("type")) or ""
    room_uuid = _opt_str(entry.get("room"))
    category_uuid = _opt_str(entry.get("cat"))
    control_class = _control_type(type_name)
    return control_class(
        uuid=key,
        uuid_action=_opt_str(entry.get("uuidAction")) or key,
        name=_opt_str(entry.get("name")) or "",
        type=type_name,
        room=rooms.get(room_uuid) if room_uuid else None,
        category=categories.get(category_uuid) if category_uuid else None,
        states=states,
        details=_freeze(details),
        sub_controls=sub_controls,
        parent=parent,
        is_secured=bool(entry.get("isSecured")),
        restrictions=Restrictions(bits=_opt_int(entry.get("restrictions")) or 0),
        lockable=bool(details.get("jLockable")),
        has_history=bool(details.get("hasHistory")),
        has_control_notes=bool(entry.get("hasControlNotes")),
        statistic=_parse_statistic(entry.get("statistic")),
        visualised=type_name != "",  # empty type = do not visualise [D]
        raw=_freeze(entry),
    )


def _parse_sub_controls(
    value: object,
    parent: str,
    rooms: Mapping[str, Room],
    categories: Mapping[str, Category],
) -> tuple[Control, ...]:
    """Parse the nested ``subControls`` dict of one control.

    Keys look like ``<uuid>/AI1`` or ``<uuid>/masterValue`` [O].
    """
    if not isinstance(value, Mapping):
        return ()
    parsed: list[Control] = []
    for key, entry in value.items():
        if not isinstance(key, str):
            continue
        control = _parse_control(key, entry, parent, rooms, categories)
        if control is not None:
            parsed.append(control)
    return tuple(parsed)


def _parse_controls(
    section: object,
    rooms: Mapping[str, Room],
    categories: Mapping[str, Category],
) -> dict[str, Control]:
    """Parse the ``controls`` section, both file shapes [O].

    Sub-controls appear nested under a control's ``subControls`` dict and,
    on some generations, as flat sibling keys ``<uuid>/AI1`` [O, R4 §2.9];
    both are collected into the parent's ``sub_controls`` (deduplicated on
    the file key). Orphan flat keys stay top-level instead of vanishing.
    """
    entries: Mapping[str, Any] = section if isinstance(section, Mapping) else {}
    top: dict[str, Control] = {}
    flat: dict[str, list[tuple[str, Control]]] = {}
    for key, entry in entries.items():
        if not isinstance(key, str):
            continue
        if "/" in key:
            parent = key.split("/", 1)[0]
            control = _parse_control(key, entry, parent, rooms, categories)
            if control is not None:
                flat.setdefault(parent, []).append((key, control))
            continue
        control = _parse_control(key, entry, None, rooms, categories)
        if control is not None:
            top[key] = control
    for parent, children in flat.items():
        known = top.get(parent)
        if known is None:
            for key, control in children:
                top.setdefault(key, control)
            continue
        already = {sub.uuid for sub in known.sub_controls}
        extra = tuple(control for _, control in children if control.uuid not in already)
        top[parent] = replace(known, sub_controls=known.sub_controls + extra)
    return top


def _collect_all(controls: Mapping[str, Control], all_controls: dict[str, Control]) -> None:
    for control in controls.values():
        all_controls.setdefault(control.uuid, control)
        _collect_all({sub.uuid: sub for sub in control.sub_controls}, all_controls)


def _parse_weather_server(value: object) -> WeatherServerInfo | None:
    if not isinstance(value, Mapping):
        return None
    return WeatherServerInfo(
        states=_str_mapping(value.get("states")),
        formats=_str_mapping(value.get("format")),
        raw=_freeze(value),
    )


def _parse_message_center(value: object) -> Mapping[str, MessageCenterEntry] | None:
    if not isinstance(value, Mapping):
        return None
    entries: dict[str, MessageCenterEntry] = {}
    for uuid, entry in value.items():
        if not isinstance(uuid, str) or not isinstance(entry, Mapping):
            continue
        entries[uuid] = MessageCenterEntry(
            uuid=uuid,
            name=_opt_str(entry.get("name")) or "",
            uuid_action=_opt_str(entry.get("uuidAction")) or uuid,
            states=_str_mapping(entry.get("states")),
        )
    return MappingProxyType(entries)


def parse_structure(data: bytes | str | Mapping[str, Any]) -> Structure:
    """Parse a ``LoxAPP3.json`` (bytes, text or loaded mapping) [D].

    Pure: the input mapping is not mutated and the result shares no
    assignment with it at the level this package writes (nested raw values
    are shared, read-only). Missing optional sections
    (``weatherServer``, ``messageCenter``, ``operatingModes``, ``rooms``,
    ``cats``, ``globalStates``) come back empty; malformed entries are
    skipped; unknown control types are logged once at DEBUG and stay plain
    :class:`~aioloxone.structure.model.Control`. Raises
    ``aioloxone.errors.LoxoneUnsupportedError`` only when the document
    itself is not a JSON object.
    """
    raw = _load(data)
    rooms = _parse_rooms(raw.get("rooms"))
    categories = _parse_categories(raw.get("cats"))
    controls = _parse_controls(raw.get("controls"), rooms, categories)
    all_controls: dict[str, Control] = {}
    _collect_all(controls, all_controls)
    last_modified = _opt_str(raw.get("lastModified")) or _opt_str(raw.get("LastModified")) or ""
    return Structure(
        last_modified=last_modified,
        ms_info=_parse_ms_info(raw.get("msInfo")),
        global_states=GlobalStates(states=_str_mapping(raw.get("globalStates"))),
        rooms=_freeze(rooms),
        categories=_freeze(categories),
        operating_modes=_freeze(_parse_operating_modes(raw.get("operatingModes"))),
        controls=_freeze(controls),
        all_controls=_freeze(all_controls),
        weather_server=_parse_weather_server(raw.get("weatherServer")),
        message_center=_parse_message_center(raw.get("messageCenter")),
        index=build_index(raw, controls.values()),
        raw=_freeze(raw),
    )
