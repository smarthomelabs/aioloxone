"""System surface: Message Center, push notifications, ``/jdev/sys/info`` and ``/jdev/cfg/api``.

 Filled by work package A.12 (prompts README §2 file ownership). The Message Center *section* (uuids, ``changed``
state) is typed by :mod:`aioloxone.structure`; this module models the entries the Miniserver returns for the
``getEntries`` command, the ``globalStates.notifications`` payload, and the two system-information replies (R4 §2.9,
§2.12).
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from datetime import time as time_of_day
from enum import IntEnum
from typing import TYPE_CHECKING, Final
from xml.etree import ElementTree as ET

from aioloxone.contract import Command
from aioloxone.errors import LoxoneProtocolError

if TYPE_CHECKING:
    from aioloxone.structure.model import (
        Control,
        JsonValue,
        MessageCenterEntry,
        Structure,
    )

__all__ = [
    "MAX_SYS_INFO_BYTES",
    "MESSAGE_CENTER_GET_ENTRIES_COMMAND",
    "TYPES",
    "CfgApi",
    "MessageCenter",
    "MessageCenterSummary",
    "MessageEntry",
    "Notification",
    "NotificationLevel",
    "Severity",
    "SysInfo",
    "SysInfoNode",
    "coerce_severity",
    "message_center_entry_timestamp",
    "message_center_issue_id",
    "message_center_summary",
    "parse_cfg_api",
    "parse_message_entries",
    "parse_notification",
    "parse_sys_info",
    "sun_times",
]

#: [X fork ``sensor.py:226``] The literal command the upstream port sends
#: at a Message Center control's ``uuidAction`` to fetch the entries; the
#: ``/2`` suffix is the upstream's literal and its meaning (a version
#: counter?) is unverified: LC-A.12-9.
MESSAGE_CENTER_GET_ENTRIES_COMMAND: Final = "getEntries/2"


def coerce_severity(value: object) -> int:
    """Normalise a Message Center ``severity`` to the int the classes are defined on.

    Accepts an int, integral float or numeric string; non-numeric junk maps to
    0 so a corrupt entry can never escalate the summary [X fork
    ``sensor.py:384-399``].
    """
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return 0


class Severity(IntEnum):
    """Neutral severity classes for Message Center entries.

    The library replacement for the fork's HA repair-severity mapping (fork
    ``sensor.py:425-437``: ``> 3`` critical, ``> 2`` error, else warning) [X].
    The raw Loxone severity class set is not documented; the bucket boundaries
    are ported, class 0 is *informational* per the fork's own comment ("0 =
    informational is not a repair") [X, I — LC-A.12-9]. The integration maps
    these to its repair severities (B.29).
    """

    INFO = 0
    WARNING = 1
    ERROR = 2
    CRITICAL = 3

    @classmethod
    def from_entry_value(cls, value: object) -> Severity:
        """Bucket a raw entry severity [X fork mapping, boundaries kept]."""
        raw = coerce_severity(value)
        if raw > cls.CRITICAL.value:
            return cls.CRITICAL
        if raw > cls.ERROR.value:
            return cls.ERROR
        if raw > cls.INFO.value:
            return cls.WARNING
        return cls.INFO


def message_center_entry_timestamp(timestamps: object) -> datetime | None:
    """Return the *occurred at* moment of a Message Center entry.

    That is the first element of the entry's Unix-seconds list [X fork
    ``sensor.py:440-459``, hand-derived expected values — the field base is
    unverified: LC-A.12-9]. Guards (non-list, empty, non-numeric head,
    out-of-range) return ``None`` instead of raising.
    """
    if not isinstance(timestamps, list | tuple) or not timestamps:
        return None
    value = timestamps[0]
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        return datetime.fromtimestamp(value, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageEntry:
    """One ``getEntries`` entry of a Message Center [O shape: fields as the fork's repair mirror consumed them].

    Fork ``sensor.py:2060-2135``. ``severity`` stays raw;
    :attr:`severity_class` buckets it. ``timestamps`` holds Unix epoch seconds
    [X fork, LC-A.12-9].
    """

    entry_uuid: str
    severity: int = 0
    title: str = ""
    description: str = ""
    affected_name: str = ""
    affected_uuids: tuple[str, ...] = ()
    timestamps: tuple[int, ...] = ()
    is_historic: bool = False
    help_link: str | None = None

    @property
    def severity_class(self) -> Severity:
        """The neutral severity class of this entry."""
        return Severity.from_entry_value(self.severity)

    @property
    def occurred_at(self) -> datetime | None:
        """When the entry first occurred, if the payload says so."""
        return message_center_entry_timestamp(self.timestamps)


def _text(value: object, default: str = "") -> str:
    """Return the value when it is a string, else the default."""
    return value if isinstance(value, str) else default


def _entries_list(payload: JsonValue | str) -> list[JsonValue]:
    value = payload
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (json.JSONDecodeError, ValueError):
            return []
    if isinstance(value, Mapping):
        inner = value.get("entries")
        return list(inner) if isinstance(inner, list) else []
    return list(value) if isinstance(value, list) else []


def parse_message_entries(payload: JsonValue | str) -> tuple[MessageEntry, ...]:
    """Parse a ``getEntries`` reply (``{"entries": [...]}`` or a bare list; JSON text or already-loaded) [O].

    Entries without a usable ``entryUuid`` and malformed items are skipped (corrupt entries never abort the sync
    [policy, fork]).
    """
    entries: list[MessageEntry] = []
    for item in _entries_list(payload):
        if not isinstance(item, Mapping):
            continue
        entry_uuid = item.get("entryUuid")
        if not isinstance(entry_uuid, str) or not entry_uuid:
            continue
        timestamps = item.get("timestamps")
        raw_stamps = timestamps if isinstance(timestamps, list) else []
        affected = item.get("affectedUuids")
        help_link = item.get("helpLink")
        description = item.get("desc")
        entries.append(
            MessageEntry(
                entry_uuid=entry_uuid,
                severity=coerce_severity(item.get("severity")),
                title=_text(item.get("title")),
                description="" if description is None else _text(description) or str(description),
                affected_name=_text(item.get("affectedName")),
                affected_uuids=tuple(u for u in affected if isinstance(u, str)) if isinstance(affected, list) else (),
                timestamps=tuple(
                    int(stamp) for stamp in raw_stamps if isinstance(stamp, int | float) and not isinstance(stamp, bool)
                ),
                is_historic=bool(item.get("isHistoric")),
                help_link=help_link if isinstance(help_link, str) else None,
            )
        )
    return tuple(entries)


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageCenterSummary:
    """Severity tally of the *active* Message Center entries.

    Historic entries are resolved and never counted [X fork
    ``sensor.py:402-422``].
    """

    counts: Mapping[Severity, int]
    max_severity: Severity

    @property
    def total(self) -> int:
        """Number of active entries."""
        return sum(self.counts.values())


def message_center_summary(entries: Iterable[MessageEntry]) -> MessageCenterSummary:
    """Tally ``(severity class → count)`` over active entries plus the highest class present.

    The empty summary is ``({}, INFO)`` [X fork ``message_center_summary``,
    neutral enum instead of HA severities].
    """
    counts: dict[Severity, int] = {}
    maximum = Severity.INFO
    seen_any = False
    for entry in entries:
        if entry.is_historic:
            continue
        severity = entry.severity_class
        counts[severity] = counts.get(severity, 0) + 1
        if not seen_any or severity.value > maximum.value:
            maximum = severity
            seen_any = True
    return MessageCenterSummary(counts=counts, max_severity=maximum)


def message_center_issue_id(entry_uuid: str, *, namespace: str = "") -> str:
    """Return a stable repair-issue id for one Message Center entry [X fork ``sensor.py:478``].

    ``namespace`` keeps two Miniservers on one consumer apart (the integration passes its config-entry id); with the
    default the id is entry-scoped only.
    """
    prefix = f"message_center_{namespace}_" if namespace else "message_center_"
    return f"{prefix}{entry_uuid}"


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageCenter:
    """One Message Center block of the structure's ``messageCenter`` section [D since Miniserver 10.0].

    Identity, its ``changed`` state and the entries-fetch command.
    """

    uuid: str
    name: str = ""
    uuid_action: str = ""
    changed_state_uuid: str | None = None

    @classmethod
    def from_section_entry(cls, entry: MessageCenterEntry) -> MessageCenter:
        """Lift one parsed :class:`~aioloxone.structure.model.MessageCenterEntry`."""
        return cls(
            uuid=entry.uuid,
            name=entry.name,
            uuid_action=entry.uuid_action or entry.uuid,
            changed_state_uuid=entry.states.get("changed"),
        )

    @classmethod
    def all_from_structure(cls, structure: Structure) -> tuple[MessageCenter, ...]:
        """Return every Message Center block of a parsed structure.

        Empty tuple below firmware 10, which has no such section [D].
        """
        if not structure.message_center:
            return ()
        return tuple(cls.from_section_entry(entry) for entry in structure.message_center.values())

    def get_entries_command(self) -> Command:
        """``getEntries/2`` at this control's command address [X fork ``sensor.py:226``, LC-A.12-9]."""
        return Command(uuid=self.uuid_action, action=MESSAGE_CENTER_GET_ENTRIES_COMMAND)


class NotificationLevel(IntEnum):
    """``data.lvl`` of a push notification [D globalStates: 1 = Info, 2 = Error, 3 = SystemError]."""

    INFO = 1
    ERROR = 2
    SYSTEM_ERROR = 3


#: [D globalStates] the only documented notification ``type``.
NOTIFICATION_TYPE_MESSAGE: Final = 10


@dataclass(frozen=True, slots=True, kw_only=True)
class Notification:
    """One ``globalStates.notifications`` payload [D shape].

    ``{"uid": …, "ts": unix s, "type": 10, "title": …, "message": …,
    "data": {"lvl": 1|2|3, "uuid": optional control uuid}}``.
    """

    uid: str
    timestamp: datetime | None = None
    title: str = ""
    message: str = ""
    level: NotificationLevel | None = None
    uuid: str | None = None
    type: int = NOTIFICATION_TYPE_MESSAGE


def parse_notification(payload: JsonValue | str) -> Notification | None:
    """Parse one notifications push (JSON text or mapping) [D shape].

    Returns ``None`` when the payload is not a usable object — the state sometimes carries plain text [X fork
    mirrored it as a string sensor], and the caller decides what to show. Optional fields degrade to defaults; an
    out-of-contract ``lvl`` stays ``None``.
    """
    value: object = payload
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (json.JSONDecodeError, ValueError):
            return None
    if not isinstance(value, Mapping):
        return None
    uid = value.get("uid")
    if not isinstance(uid, str):
        return None
    data = value.get("data")
    data = data if isinstance(data, Mapping) else {}
    level_value = data.get("lvl")
    level: NotificationLevel | None = None
    if isinstance(level_value, int) and not isinstance(level_value, bool):
        try:
            level = NotificationLevel(level_value)
        except ValueError:
            level = None
    timestamp: datetime | None = None
    raw_ts = value.get("ts")
    if isinstance(raw_ts, int | float) and not isinstance(raw_ts, bool):
        try:
            timestamp = datetime.fromtimestamp(raw_ts, tz=UTC)
        except (OverflowError, OSError, ValueError):
            timestamp = None
    uuid_value = data.get("uuid")
    raw_type = value.get("type")
    title = value.get("title")
    message = value.get("message")
    return Notification(
        uid=uid,
        timestamp=timestamp,
        title=title if isinstance(title, str) else "",
        message=message if isinstance(message, str) else "",
        level=level,
        uuid=uuid_value if isinstance(uuid_value, str) else None,
        type=raw_type if isinstance(raw_type, int) and not isinstance(raw_type, bool) else NOTIFICATION_TYPE_MESSAGE,
    )


def sun_times(sunrise_raw: float | None, sunset_raw: float | None) -> tuple[time_of_day | None, time_of_day | None]:
    """Decode the ``globalStates`` sunrise/sunset *values* to times of day [D, inconsistent source].

    The structure-file document states sunrise in *seconds* since midnight and sunset in *minutes* since midnight —
    the inconsistency is in the document itself [D, R4 §2.9]. This helper applies exactly that reading; which unit the
    state stream really carries is unresolved (LC-A.12-7, and LC-A.8-2 for the uuid side) — flip the two unit
    constants below and nothing else. Out-of-range values decode to ``None`` (a clock has no 25th hour) [I, same
    check].
    """
    sunrise_seconds_per_unit = 1  # [D] sunrise: seconds since midnight
    sunset_seconds_per_unit = 60  # [D] sunset: minutes since midnight

    def convert(raw: float | None, seconds_per_unit: int) -> time_of_day | None:
        if raw is None or raw < 0:
            return None
        total = int(raw * seconds_per_unit)
        if total >= _SECONDS_PER_DAY:
            return None
        return time_of_day(hour=total // 3600, minute=total % 3600 // 60, second=total % 60)

    return convert(sunrise_raw, sunrise_seconds_per_unit), convert(sunset_raw, sunset_seconds_per_unit)


#: [policy, WP-A.12] ``/jdev/sys/info`` replies are small; anything above
#: this is refused before the XML parser sees it (unbounded input is a
#: memory risk, and the tree is never large).
MAX_SYS_INFO_BYTES: Final = 1024 * 1024

_SECONDS_PER_DAY: Final = 86400

#: [O R4 §2.12, live capture element names] the children a firmware-17
#: ``/jdev/sys/info`` tree is known to carry. The endpoint is undocumented
#: and the set may be firmware-specific — completeness unverified:
#: LC-A.12-6; names outside this set stay in :attr:`SysInfo.unknown_children`.
KNOWN_SYS_INFO_CHILDREN: Final = frozenset(
    {
        "WatchdogWarnings",
        "RebootReason",
        "CrashedPicoC",
        "CarrierErrors",
        "SdUsage",
        "Suspicious",
        "AuthErrors",
        "SocketErrors",
        "ResolvErrors",
        "MissingFileErrors",
        "BootAreaErrors",
        "TooLessMemoryErrors",
        "WeatherErrors",
        "FilesystemErrors",
        "ProtocolErrors",
        "NTPErrors",
        "MailErrors",
        "SiaErrors",
        "LastTimeChanged",
        "SDerrors",
        "SDlocks",
        "MaxHeap",
        "RdPerf",
        "WrPerf",
        "Link",
        "LAN",
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SysInfoNode:
    """One child element of the diagnostics tree [O].

    Its attributes (the live capture shows counters as attributes) and text.
    """

    tag: str
    attributes: Mapping[str, str]
    text: str

    def counter(self, attribute: str) -> int | None:
        """One numeric attribute, ``None`` when absent or non-numeric."""
        raw = self.attributes.get(attribute)
        if raw is None:
            return None
        try:
            return int(raw)
        except ValueError:
            return None


@dataclass(frozen=True, slots=True, kw_only=True)
class SysInfo:
    """The parsed ``/jdev/sys/info`` tree — undocumented diagnostics [O].

    Root attributes are lifted to named fields where they have stable meaning; ``ContentVersion`` is a counter, not a
    schema version — never cache on it [O]. ``ip``/``name`` are personal data: redact before logging (skill
    ``untrusted-input``).
    """

    version: str | None = None
    content_version: str | None = None
    boot: str | None = None
    load: str | None = None
    ip: str | None = None
    name: str | None = None
    attributes: Mapping[str, str]
    children: Mapping[str, tuple[SysInfoNode, ...]]

    @property
    def known_children(self) -> Mapping[str, tuple[SysInfoNode, ...]]:
        """Children with names seen in the live captures [O]."""
        return {tag: nodes for tag, nodes in self.children.items() if tag in KNOWN_SYS_INFO_CHILDREN}

    @property
    def unknown_children(self) -> Mapping[str, tuple[SysInfoNode, ...]]:
        """Children no capture has shown before — kept, never dropped."""
        return {tag: nodes for tag, nodes in self.children.items() if tag not in KNOWN_SYS_INFO_CHILDREN}

    def counters(self, tag: str) -> Mapping[str, str]:
        """Return the attributes of the first ``tag`` child (error counters, ``SdUsage``, ``MaxHeap``, …).

        Empty when the tree has none.
        """
        nodes = self.children.get(tag)
        return nodes[0].attributes if nodes else {}


def parse_sys_info(payload: bytes | str) -> SysInfo:
    """Parse the ``/jdev/sys/info`` XML reply [O undocumented].

    Rejects input above :data:`MAX_SYS_INFO_BYTES` and anything the XML parser cannot read with
    :class:`~aioloxone.errors.LoxoneProtocolError` (a non-XML reply means the peer is not answering like a
    Miniserver). A UTF-8 BOM is stripped before parsing [O the live reply carries one].
    """
    data = payload.decode("utf-8-sig") if isinstance(payload, bytes) else payload
    if len(data.encode("utf-8", errors="replace")) > MAX_SYS_INFO_BYTES:
        msg = f"sys/info reply is {len(data)} characters, above the {MAX_SYS_INFO_BYTES} byte limit"
        raise LoxoneProtocolError(msg)
    try:
        root = ET.fromstring(data)  # noqa: S314 - stdlib-only policy; input is size-capped above, no entities in replies
    except ET.ParseError as exc:
        msg = f"sys/info reply is not readable XML (line {exc.position[0]}, column {exc.position[1]})"
        raise LoxoneProtocolError(msg) from exc
    attributes = dict(root.attrib)
    children: dict[str, list[SysInfoNode]] = {}
    for child in root:
        children.setdefault(child.tag, []).append(
            SysInfoNode(tag=child.tag, attributes=dict(child.attrib), text=(child.text or "").strip())
        )
    return SysInfo(
        version=attributes.get("Version"),
        content_version=attributes.get("ContentVersion"),
        boot=attributes.get("Boot"),
        load=attributes.get("Load"),
        ip=attributes.get("IP"),
        name=attributes.get("Name"),
        attributes=attributes,
        children={tag: tuple(nodes) for tag, nodes in children.items()},
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class CfgApi:
    """The ``/jdev/cfg/api`` reply [D/O R4 §2.12]: firmware version and capability flags.

    ``snr`` is the device serial (MAC-derived) — a secret: redact before anything logs it (skill
    ``untrusted-input``).
    """

    snr: str | None = None
    version: str | None = None
    has_event_slots: bool = False
    is_in_trust: bool = False
    local: bool = False


def _coerce_mapping(value: object) -> Mapping[str, object]:
    """Return the ``cfg/api`` value as a mapping, trying two readings in order.

    The value arrives either as JSON or as a *Python-repr-like* string with
    JS-style ``true``/``false`` tokens [O live capture]: plain JSON first,
    then Python literal syntax with the tokens swapped.
    """
    if isinstance(value, Mapping):
        return value
    if not isinstance(value, str):
        msg = "cfg/api value is neither an object nor text"
        raise LoxoneProtocolError(msg)
    text = value.strip()
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        # [O live capture] the repr carries JS tokens: re-try as Python
        # literal syntax with the tokens swapped before giving up.
        pythonish = re.sub(
            r"\b(true|false|null)\b",
            lambda m: {"true": "True", "false": "False", "null": "None"}[m[0]],
            text,
        )
        try:
            parsed = ast.literal_eval(pythonish)
        except (ValueError, SyntaxError) as exc:
            msg = "cfg/api value is not a readable object"
            raise LoxoneProtocolError(msg) from exc
    if not isinstance(parsed, Mapping):
        msg = "cfg/api value is not an object"
        raise LoxoneProtocolError(msg)
    return parsed


def parse_cfg_api(payload: str | Mapping[str, object]) -> CfgApi:
    """Parse ``/jdev/cfg/api`` [D/O]: accepts the raw LL envelope, the inner ``LL`` object, or the value mapping.

    Raises :class:`~aioloxone.errors.LoxoneProtocolError` on anything else.
    Command words and routes are case-insensitive but the reply keys keep the
    documented camel-case spellings [O].
    """
    value: object = payload
    if isinstance(value, str):
        text = value.lstrip("\ufeff").strip()
        with suppress(json.JSONDecodeError, ValueError):
            value = json.loads(text)  # a non-JSON text flows on to _coerce_mapping
    if isinstance(value, Mapping) and "LL" in value:
        inner = value["LL"]
        value = inner["value"] if isinstance(inner, Mapping) and "value" in inner else inner
    fields = _coerce_mapping(value)
    snr = fields.get("snr")
    version = fields.get("version")
    return CfgApi(
        snr=snr if isinstance(snr, str) else None,
        version=version if isinstance(version, str) else None,
        has_event_slots=bool(fields.get("hasEventSlots")),
        is_in_trust=bool(fields.get("isInTrust")),
        local=bool(fields.get("local")),
    )


#: The system surface parses sections and endpoints, not control types:
#: nothing to register in the area registry.
TYPES: tuple[type[Control], ...] = ()
