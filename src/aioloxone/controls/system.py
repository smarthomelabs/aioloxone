"""The system surface of a Loxone Miniserver.

Families: Message Center blocks, push notifications, sun times, ``/jdev/sys/info`` and
``/jdev/cfg/api``.

Behaviour source: ``docs/spec/controls/system.md`` with the shared conventions of
``docs/spec/controls/README.md``.  Structure-file anchors: v17 §globalStates 309-345
and §Message Center 470-478; the two endpoints are undocumented in the *Structure
File* and are read from the observed behaviour of a firmware-17 device
[RE live run 2026-10-18 §11 (`/jdev/cfg/api`), §13 (`/jdev/sys/info`)].

Nothing here registers in the area registry: the Message Center blocks are structure
*sections*, not control types, and the endpoints are session routes.

The Message Center readings rest on another client's working literals and
hand-derived values, never on a capture in this repository — the ``getEntries/2``
argument, the severity class set and the timestamp base are all open on hardware:
**LC-A.12-9**.
"""

from __future__ import annotations

import ast
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from datetime import time as time_of_day
from enum import IntEnum
from typing import TYPE_CHECKING, Final
from xml.etree import ElementTree as ET

from aioloxone.contract import Command
from aioloxone.errors import LoxoneArgumentError, LoxoneProtocolError

from .energy import _decode_record, _decode_records, _RecordField

# The one record decoder of this layer lives in :mod:`aioloxone.controls.energy`.  The
# spec puts a cross-family helper in ``controls/_shared.py``, but that file is not this
# lane's to edit, and ``controls/README.md`` §Registration says a lane never edits
# another lane's file — so the lane's four modules share one implementation through the
# module that carries the most wire records.  A family importing another family is the
# shape this package already uses (daytimer/climate, lighting/inputs, security/shading).

if TYPE_CHECKING:
    from aioloxone.structure.model import Control, JsonValue, MessageCenterEntry, Structure

__all__ = [
    # additions this rebuild adds on top of the snapshot, all named by the spec:
    "KNOWN_SYS_INFO_CHILDREN",
    "MAX_SYS_INFO_BYTES",
    "MESSAGE_CENTER_GET_ENTRIES_COMMAND",
    "SUNRISE_UNIT_SECONDS",
    "SUNSET_UNIT_SECONDS",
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

#: The Message Center entries fetch — this literal, unchanged.  The meaning of the
#: ``/2`` argument is documented nowhere, so it is not "fixed" to another number;
#: **LC-A.12-9** asks [X another client's literal, settled-working in the field;
#: vector ``ctl-sy-013``].
MESSAGE_CENTER_GET_ENTRIES_COMMAND: Final[str] = "getEntries/2"

#: The documented push type; a payload with any other numeric type keeps it as-is
#: [D §globalStates 322-337].
NOTIFICATION_TYPE_MESSAGE: Final[int] = 10

#: Replies above this size are refused before the parser sees them [S, memory policy;
#: system.md §/jdev/sys/info].
MAX_SYS_INFO_BYTES: Final[int] = 1024 * 1024

#: Child element names seen on a firmware-17 device.  The set is firmware-specific
#: and its completeness is unverified — **LC-A.12-6** — so unknown children are
#: kept, never dropped [R live run 2026-10-18 §13 + research/04 §2.12].
KNOWN_SYS_INFO_CHILDREN: Final[frozenset[str]] = frozenset(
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

#: Root attributes of stable meaning, lifted to named fields; all of them stay on
#: :attr:`SysInfo.attributes` too [R live run 2026-10-18 §13].
_SYS_INFO_ROOT_KEYS: Final[tuple[str, ...]] = ("Version", "ContentVersion", "Boot", "Load", "IP", "Name")

#: The child tag whose counter is exposed as ``ntp_errors_n`` — that spelling only:
#: the earlier ``npe_errors_n`` is a typo that must not return [S; vector
#: ``ctl-sy-009``].
_NTP_ERRORS_TAG: Final[str] = "NTPErrors"

#: Counter attribute carrying an error count [R live run 2026-10-18 §13].
_COUNT_ATTRIBUTE: Final[str] = "n"

#: Refusal word for an oversized ``/jdev/sys/info`` reply.  README §Refusal words
#: carries no size word, so this is the word this rebuild uses and the R.3 report
#: files it as a spec gap [S; system.md §/jdev/sys/info — "refuse anything above
#: 1 MiB before the parser sees it"].
_TOO_LARGE_REASON: Final[str] = "too-large"

#: ``globalStates.sunrise`` is documented in **seconds** since local midnight and
#: ``globalStates.sunset`` in **minutes** — the asymmetry is in the document itself
#: [D §globalStates 309-345, field reading **LC-A.12-7**].  These two constants are
#: the reading, one line each to flip when hardware answers.
SUNRISE_UNIT_SECONDS: Final[float] = 1.0
SUNSET_UNIT_SECONDS: Final[float] = 60.0

#: A day in seconds: a sun value landing at or beyond it is out of range — "a clock
#: has no 25th hour" [S].
_SECONDS_PER_DAY: Final[int] = 24 * 60 * 60

#: JS tokens of the Python-repr-style ``/jdev/cfg/api`` reply and their Python
#: spellings [R live run 2026-10-18 §11].
_TOKEN_SWAPS: Final[Mapping[str, str]] = {"true": "True", "false": "False", "null": "None"}


def _number(value: object) -> float | None:
    """Read a value as a number, or nothing when it is not one.

    A boolean is not a number [README §Value reading rule 2], a numeric string is
    [rule 4], and an unreadable value is *no information* rather than a guess
    [rule 3].
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str):
        try:
            number = float(value.strip())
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


def _flag(value: object) -> bool:
    """Read a value as a flag, keeping ``false``/``0`` as a read fact."""
    if isinstance(value, bool):
        return value
    number = _number(value)
    return False if number is None else number != 0


def _text(value: object) -> str:
    """Return a value as text, or the empty string when it carries none."""
    if isinstance(value, str):
        return value
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    return ""


def _optional_text(value: object) -> str | None:
    """Return an optional text field, keeping "absent" apart from "empty".

    The empty string is not a uid, a serial or a control uuid, so it reads the same way
    as the missing key [README §Value reading rule 1].
    """
    return value if isinstance(value, str) and value else None


def _mapping(value: object) -> Mapping[str, object] | None:
    """Return a value as a JSON object, or nothing when it is not one."""
    return value if isinstance(value, Mapping) else None


def _items(value: object) -> Sequence[object] | None:
    """Return a value as a JSON list, or nothing when it is not one."""
    if isinstance(value, Sequence) and not isinstance(value, str | bytes):
        return value
    return None


def _loaded(payload: JsonValue | str) -> JsonValue:
    """Return the parsed payload; unreadable JSON is *no information* [S]."""
    if not isinstance(payload, str):
        return payload
    try:
        parsed: JsonValue = json.loads(payload)
    except (TypeError, ValueError):
        return None
    return parsed


def _unix(seconds: object) -> datetime | None:
    """Convert Unix seconds to an aware UTC datetime, or nothing when it is no stamp.

    Message Center ``timestamps`` and notification ``ts`` are Unix seconds
    [README §Timestamp bases; the Message Center base is open, **LC-A.12-9**]; an
    out-of-range value decodes to no timestamp and never raises [S].
    """
    number = _number(seconds)
    if number is None:
        return None
    try:
        return datetime.fromtimestamp(number, UTC)
    except (OverflowError, OSError, ValueError):
        return None


class Severity(IntEnum):
    """The severity buckets a Message Center entry falls into.

    The raw Loxone class set is undocumented; these buckets are another client's
    working boundaries, kept because they work, with class 0 deliberately *not* a
    problem-level entry [X + I, **LC-A.12-9**; vector ``ctl-sy-004``].
    """

    INFO = 0
    WARNING = 1
    ERROR = 2
    CRITICAL = 3

    @classmethod
    def from_entry_value(cls, value: object) -> Severity:
        """Return the bucket a raw entry severity falls into.

        Raw > 3 is critical, > 2 error, > 0 warning, else info — and junk coerces to
        0, so a corrupt value can never escalate the summary [S; ``ctl-sy-004``].
        """
        raw = coerce_severity(value)
        if raw > _CRITICAL_ABOVE:
            return cls.CRITICAL
        if raw > _ERROR_ABOVE:
            return cls.ERROR
        if raw > 0:
            return cls.WARNING
        return cls.INFO


#: Raw severity boundaries of the shipped buckets: > 3 critical, > 2 error, > 0
#: warning, else informational [X, kept; the class set itself is open, **LC-A.12-9**].
_CRITICAL_ABOVE: Final[int] = 3
_ERROR_ABOVE: Final[int] = 2


def coerce_severity(value: object) -> int:
    """Return the entry severity as an int: ints, integral floats and numeric strings.

    Anything else becomes 0 — the informational class — so a corrupt value cannot
    escalate a summary [S; system.md §Message Center].
    """
    return _whole_number(value) or 0


def message_center_entry_timestamp(timestamps: object) -> datetime | None:
    """Return the *occurred-at* moment of an entry: the **first** ``timestamps`` head.

    ``timestamps`` are Unix seconds and the first element is the moment the entry
    appeared — both the base and the pick are unverified [X another client, mirrored
    from its hand-derived tests; **LC-A.12-9**].  An out-of-range or non-numeric head
    decodes ``None`` and never raises [S].
    """
    items = _items(timestamps)
    if items is None or len(items) == 0:
        return None
    return _unix(items[0])


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageEntry:
    """One Message Center entry [O shape, system.md §Message Center].

    Only ``entryUuid``, ``severity``, ``timestamps`` and ``isHistoric`` carry a stated
    reading; the text fields keep the documented camel-case spelling of the field name
    and are reported as a spec gap by the R.3 report [system.md §Message Center].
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
        """Return the bucket this entry's raw severity falls into."""
        return Severity.from_entry_value(self.severity)

    @property
    def occurred_at(self) -> datetime | None:
        """Return when this entry appeared, or nothing when that is not decodable."""
        return message_center_entry_timestamp(self.timestamps)


def _stamps(value: object) -> tuple[int, ...]:
    """Return the ``timestamps`` of an entry as integers, up to the first unreadable one.

    The elements are Unix seconds and the **first** is the moment the entry appeared, so
    the head keeps its position here: a head that is not a number leaves the tuple empty,
    which is how "that moment is not decodable" reaches :attr:`MessageEntry.occurred_at`.
    Dropping an unreadable head and keeping the second stamp would report a moment the
    device never claimed [S system.md §Message Center; **LC-A.12-9**].  A head that *is*
    a number but lands outside the convertible range still decodes ``None`` in
    :func:`message_center_entry_timestamp`, and never falls through to the next element.
    """
    stamps: list[int] = []
    for element in _items(value) or ():
        if (stamp := _whole_number(element)) is None:
            break
        stamps.append(stamp)
    return tuple(stamps)


def _text_list(value: object) -> tuple[str, ...]:
    """Return the text of a JSON list, dropping the elements that carry none."""
    return tuple(text for element in _items(value) or () if (text := _text(element)))


#: :class:`MessageEntry`: model field → wire key → reader [O shape, system.md §Message
#: Center].  ``entryUuid`` is the entry's address, so an item without one is skipped and
#: one corrupt entry never aborts the sync [S, policy; vector ``ctl-sy-008``].
_MESSAGE_ENTRY_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("entry_uuid", "entryUuid", _optional_text, required=True),
    _RecordField("severity", "severity", coerce_severity),
    _RecordField("title", "title", _text),
    _RecordField("description", "description", _text),
    _RecordField("affected_name", "affectedName", _text),
    _RecordField("affected_uuids", "affectedUuids", _text_list),
    _RecordField("timestamps", "timestamps", _stamps),
    _RecordField("is_historic", "isHistoric", _flag),
    _RecordField("help_link", "helpLink", _optional_text),
)


def parse_message_entries(payload: JsonValue | str) -> tuple[MessageEntry, ...]:
    """Parse a Message Center entries reply into entries.

    The reply is ``{"entries": [...]}`` or a bare list, JSON text or already loaded
    [O shape].  An item without a non-empty string ``entryUuid`` is **skipped**: one
    corrupt entry must never abort the sync [S, policy; vector ``ctl-sy-008``].
    ``isHistoric`` marks resolved entries — they are kept, and never counted [X].

    Wire keys: ``entryUuid``, ``severity``, ``timestamps``, ``isHistoric`` carry the
    stated reading above; ``title``, ``description``, ``affectedName``,
    ``affectedUuids`` and ``helpLink`` are the documented camel-case spellings of the
    model's field names, no more than that [O shape, gap reported].
    """
    loaded = _loaded(payload)
    entry = _mapping(loaded)
    items = _items(loaded) if entry is None else _items(entry.get("entries"))
    return _decode_records(MessageEntry, items or (), _MESSAGE_ENTRY_FIELDS)


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageCenterSummary:
    """How many open entries fall into each severity bucket, and the worst of them.

    The empty summary is *no counts, max = info* [system.md §Message Center].
    """

    counts: Mapping[Severity, int]
    max_severity: Severity

    @property
    def total(self) -> int:
        """Return how many counted (non-historic) entries the summary covers."""
        return sum(self.counts.values())


def message_center_summary(entries: Iterable[MessageEntry]) -> MessageCenterSummary:
    """Tally open entries by severity bucket.

    Historic (resolved) entries are kept by the parser but **never counted** here, so
    the summary answers "what is open" [X, boundaries; vector ``ctl-sy-008``].  A
    bucket nobody falls into carries no entry at all, so an empty summary carries no
    counts and max = info [S].
    """
    counts: dict[Severity, int] = {}
    for entry in entries:
        if entry.is_historic:
            continue
        bucket = entry.severity_class
        counts[bucket] = counts.get(bucket, 0) + 1
    max_severity = max(counts) if counts else Severity.INFO
    return MessageCenterSummary(counts=counts, max_severity=max_severity)


def message_center_issue_id(entry_uuid: str, *, namespace: str = "") -> str:
    """Return the stable repair-issue identifier for one Message Center entry.

    The same ``entryUuid`` always yields the same id, and two consumers reading the
    same device into different namespaces stay apart.  **No spec rule states this
    shape** — system.md §Message Center names the helper in its frozen-name list and
    gives it no behaviour, so this is the smallest reading of the name and it is
    reported as a spec gap [system.md §Message Center, BLOCKED item of the R.3
    report].  It refuses an empty entry uuid rather than minting an id that would
    collide for every corrupt entry [README §Arguments out of range].
    """
    if not entry_uuid:
        msg = "message_center_issue_id needs a non-empty entry uuid"
        raise LoxoneArgumentError(msg, reason="argument_out_of_range")
    return f"{namespace}:{entry_uuid}" if namespace else entry_uuid


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageCenter:
    """One Message Center block of the structure's ``messageCenter`` section.

    The section exists from Miniserver 10.0; below that it is simply absent — an
    empty list of blocks, not an error [D §Message Center 470-478].
    """

    uuid: str
    name: str = ""
    uuid_action: str = ""
    changed_state_uuid: str | None = None

    @classmethod
    def from_section_entry(cls, entry: MessageCenterEntry) -> MessageCenter:
        """Return the typed block for one parsed section entry."""
        return cls(
            uuid=entry.uuid,
            name=entry.name,
            uuid_action=entry.uuid_action or entry.uuid,
            changed_state_uuid=entry.states.get("changed"),
        )

    @classmethod
    def all_from_structure(cls, structure: Structure) -> tuple[MessageCenter, ...]:
        """Return every Message Center block of a parsed structure, none when absent."""
        section = structure.message_center
        if not section:
            return ()
        return tuple(cls.from_section_entry(entry) for entry in section.values())

    def get_entries_command(self) -> Command:
        """Return the entries fetch for this block.

        ``changed`` is pushed when the entry list changed and says only "re-fetch" —
        the entries themselves are never in the state stream [D §Message Center
        470-478], so they are read with this command at the block's command address.
        """
        return Command(uuid=self.uuid_action, action=MESSAGE_CENTER_GET_ENTRIES_COMMAND)


class NotificationLevel(IntEnum):
    """The ``data.lvl`` values of a push notification [D §globalStates 322-337]."""

    INFO = 1
    ERROR = 2
    SYSTEM_ERROR = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class Notification:
    """One push notification carried by ``globalStates.notifications`` [D 322-337]."""

    uid: str
    timestamp: datetime | None = None
    title: str = ""
    message: str = ""
    level: NotificationLevel | None = None
    uuid: str | None = None
    type: int = NOTIFICATION_TYPE_MESSAGE


def _notification_level(value: object) -> NotificationLevel | None:
    """Return the ``data.lvl`` of a push notification, or nothing outside 1/2/3.

    A level outside the three documented values is **no level** — neither info nor an
    error [S system.md §Push notifications; vector ``ctl-sy-007``].
    """
    raw = _whole_number(value)
    if raw is None:
        return None
    try:
        return NotificationLevel(raw)
    except ValueError:
        return None


def _notification_type(value: object) -> int:
    """Return the push type: a numeric one is kept as it arrived, else the documented 10.

    ``type`` 10 is the only documented type; a missing or non-numeric one reads as 10
    [D §globalStates 322-337 + S].
    """
    raw = _whole_number(value)
    return NOTIFICATION_TYPE_MESSAGE if raw is None else raw


#: :class:`Notification`: model field → wire key → reader [D §globalStates 322-337].
#: ``lvl`` and the optional control uuid live inside ``data``, so those two rows are key
#: paths.
_NOTIFICATION_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("uid", "uid", _optional_text, required=True),
    _RecordField("timestamp", "ts", _unix),
    _RecordField("title", "title", _text),
    _RecordField("message", "message", _text),
    _RecordField("level", ("data", "lvl"), _notification_level),
    _RecordField("uuid", ("data", "uuid"), _optional_text),
    _RecordField("type", "type", _notification_type),
)


def parse_notification(payload: JsonValue | str) -> Notification | None:
    """Parse one push notification, or answer *no notification*.

    The documented shape is
    ``{"uid": …, "ts": <unix seconds>, "type": 10, "title": …, "message": …,
    "data": {"lvl": 1|2|3, "uuid": <optional control uuid>}}`` [D §globalStates
    322-337].  The state sometimes carries **plain text** instead of the object —
    that is not a parse failure, it is *no notification*, and the consumer decides
    what to show [O; vector ``ctl-sy-006``].  A missing or non-string ``uid`` means
    the object is not the documented shape either [D + S].

    ``ts`` is Unix seconds and an out-of-range stamp leaves the timestamp ``None``
    while the notification itself survives; ``type`` is kept as-is when numeric and
    reads as the documented type 10 when missing or non-numeric; a ``data.lvl``
    outside 1/2/3 is **no level** — neither info nor an error [S; vector
    ``ctl-sy-007``].
    """
    return _decode_record(Notification, _loaded(payload), _NOTIFICATION_FIELDS)


def _sun_time(raw: float | None, unit_seconds: float) -> time_of_day | None:
    """Convert one sun value into a time of day, or nothing when it is out of range.

    ``0`` is valid and means midnight — a value, not absence [S].  A negative value,
    or one landing at or beyond the next midnight after conversion, decodes ``None``:
    a clock has no 25th hour [S; vector ``ctl-sy-003``].
    """
    if raw is None:
        return None
    seconds = _number(raw)
    if seconds is None:
        return None
    whole = int(seconds * unit_seconds)
    if whole < 0 or whole >= _SECONDS_PER_DAY:
        return None
    return time_of_day(whole // 3600, whole % 3600 // 60, whole % 60)


def sun_times(
    sunrise_raw: float | None,
    sunset_raw: float | None,
) -> tuple[time_of_day | None, time_of_day | None]:
    """Return the ``(sunrise, sunset)`` times of day from the two global states.

    The document states sunrise in **seconds** since local midnight and sunset in
    **minutes** — the asymmetry is in the document itself, and exactly that reading
    is applied here through :data:`SUNRISE_UNIT_SECONDS` and
    :data:`SUNSET_UNIT_SECONDS`, one line each to flip [D §globalStates 309-345;
    **LC-A.12-7**, with the state-stream side under **LC-A.8-2**; vectors
    ``ctl-sy-001`` to ``ctl-sy-003``].
    """
    return _sun_time(sunrise_raw, SUNRISE_UNIT_SECONDS), _sun_time(sunset_raw, SUNSET_UNIT_SECONDS)


@dataclass(frozen=True, slots=True, kw_only=True)
class SysInfoNode:
    """One child element of the ``/jdev/sys/info`` reply: its tag, attributes, text."""

    tag: str
    attributes: Mapping[str, str]
    text: str

    def counter(self, attribute: str) -> int | None:
        """Return an integer attribute of this node, or nothing when it carries none."""
        return _whole_number(self.attributes.get(attribute))


@dataclass(frozen=True, slots=True, kw_only=True)
class SysInfo:
    """The parsed ``/jdev/sys/info`` diagnostics reply [R live run 2026-10-18 §13].

    ``ip`` and ``name`` are personal data: redact them before logging [S, AGENTS.md
    rule 2].  ``content_version`` is a **counter**, not a schema version — never cache
    a parsed tree on it [R].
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
        """Return the children whose names are known for this firmware [LC-A.12-6]."""
        return {tag: nodes for tag, nodes in self.children.items() if tag in KNOWN_SYS_INFO_CHILDREN}

    @property
    def unknown_children(self) -> Mapping[str, tuple[SysInfoNode, ...]]:
        """Return the children this build has never seen — **kept, never dropped**."""
        return {tag: nodes for tag, nodes in self.children.items() if tag not in KNOWN_SYS_INFO_CHILDREN}

    def counters(self, tag: str) -> Mapping[str, str]:
        """Return the attribute map of the first node with this tag, or nothing."""
        nodes = self.children.get(tag)
        return nodes[0].attributes if nodes else {}

    @property
    def ntp_errors_n(self) -> int | None:
        """Return the ``NTPErrors`` counter — exposed under **that** spelling only.

        The earlier ``npe_errors_n`` is a typo that must not return [S; vector
        ``ctl-sy-009``].
        """
        return _whole_number(self.counters(_NTP_ERRORS_TAG).get(_COUNT_ATTRIBUTE))


def _decode_sys_info_text(payload: bytes | str) -> str:
    """Return the sys/info reply text with its UTF-8 BOM stripped [R §13]."""
    if isinstance(payload, bytes):
        if len(payload) > MAX_SYS_INFO_BYTES:
            msg = f"/jdev/sys/info reply of {len(payload)} bytes exceeds the {MAX_SYS_INFO_BYTES} byte limit"
            raise LoxoneProtocolError(msg, reason=_TOO_LARGE_REASON)
        return payload.decode("utf-8-sig", errors="replace")
    if len(encoded := payload.encode()) > MAX_SYS_INFO_BYTES:
        msg = f"/jdev/sys/info reply of {len(encoded)} bytes exceeds the {MAX_SYS_INFO_BYTES} byte limit"
        raise LoxoneProtocolError(msg, reason=_TOO_LARGE_REASON)
    return payload.lstrip("\ufeff")


def parse_sys_info(payload: bytes | str) -> SysInfo:
    """Parse the ``/jdev/sys/info`` reply.

    The reply is UTF-8 XML prefixed by a BOM, which is stripped before parsing; the
    root attributes of stable meaning (``Version``, ``ContentVersion``, ``Boot``,
    ``Load``, ``IP``, ``Name``) are lifted to named fields while **all** attributes
    stay on :attr:`SysInfo.attributes`; the direct children are the counters, grouped
    by tag, each with its attribute map and text [R live run 2026-10-18 §13].  A
    reply the XML parser cannot read raises ``not_xml``: a peer that answers this
    route with non-XML is not a Miniserver [S; vector ``ctl-sy-010``].
    """
    text = _decode_sys_info_text(payload)
    try:
        # Stdlib ElementTree, the parser the spec assumes for this reply; no new
        # dependency is added for it (S314).  The reply is bounded by
        # MAX_SYS_INFO_BYTES before the parser ever sees it, and the Miniserver
        # answers this route with a plain counter dump carrying no entities.
        root = ET.fromstring(text)  # noqa: S314
    except ET.ParseError as error:
        msg = f"/jdev/sys/info reply is not XML: {error}"
        raise LoxoneProtocolError(msg, reason="not_xml") from error
    attributes = dict(root.attrib)
    nodes = tuple(SysInfoNode(tag=child.tag, attributes=dict(child.attrib), text=child.text or "") for child in root)
    # One entry per tag, in the order the tags first appear, each holding that tag's
    # nodes in document order [R §13].  ``dict.fromkeys`` yields the first-seen tag order
    # without a mutable accumulator, and the reply is already bounded by
    # :data:`MAX_SYS_INFO_BYTES` before this parser sees it.
    children = {
        tag: tuple(node for node in nodes if node.tag == tag) for tag in dict.fromkeys(node.tag for node in nodes)
    }
    lifted = {key: _optional_text(attributes.get(key)) for key in _SYS_INFO_ROOT_KEYS}
    return SysInfo(
        version=lifted["Version"],
        content_version=lifted["ContentVersion"],
        boot=lifted["Boot"],
        load=lifted["Load"],
        ip=lifted["IP"],
        name=lifted["Name"],
        attributes=attributes,
        children=children,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class CfgApi:
    """The ``/jdev/cfg/api`` firmware and capability flags [R live run 2026-10-18 §11].

    ``snr`` is the device serial: **secret**, redaction material, never logged
    [AGENTS.md rule 2].  The flag meanings belong to the auth layer's spec, not here.
    """

    snr: str | None = None
    version: str | None = None
    has_event_slots: bool = False
    is_in_trust: bool = False
    local: bool = False


def _unwrap_ll(entry: Mapping[str, object]) -> Mapping[str, object]:
    """Unwrap the ``{"LL": {"value": …}}`` envelope at either depth [O + S]."""
    for _ in range(2):  # the envelope appears at one or two layers of depth [O + S]
        for key in ("LL", "value"):
            nested = _mapping(entry.get(key))
            if nested is not None:
                entry = nested
                break
        else:
            break
    return entry


#: :class:`CfgApi`: model field → wire key → reader [R live run 2026-10-18 §11].  The
#: three capability flags are capability bits, so an absent key reads false [S].
_CFG_API_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("snr", "snr", _optional_text),
    _RecordField("version", "version", _optional_text),
    _RecordField("has_event_slots", "hasEventSlots", _flag),
    _RecordField("is_in_trust", "isInTrust", _flag),
    _RecordField("local", "local", _flag),
)


def parse_cfg_api(payload: str | Mapping[str, object]) -> CfgApi:
    """Parse the ``/jdev/cfg/api`` reply.

    The reply text is **either** plain JSON **or** a Python-repr-style object literal
    carrying the JS tokens ``true``/``false``/``null``; the parse order is fixed —
    plain JSON first, then the token swap read as a literal — and anything that is
    still not an object raises ``not_an_object`` [R live run 2026-10-18 §11 + S;
    vectors ``ctl-sy-011``/``ctl-sy-012``].  The LL envelope is unwrapped at either
    depth, and the three capability flags coerce to booleans with an absent key
    reading false, because they are capability bits [S].
    """
    entry: Mapping[str, object] = payload if isinstance(payload, Mapping) else _object_from_text(_text(payload))
    # ``_unwrap_ll`` answers an object on every path here — a text reply that is not one
    # raised ``not_an_object`` above — so the one record of this reply exists.
    return _decode_records(CfgApi, [_unwrap_ll(entry)], _CFG_API_FIELDS)[0]


def _object_from_text(text: str) -> Mapping[str, object]:
    """Read the ``/jdev/cfg/api`` reply text as an object, in the fixed order."""
    try:
        loaded = _mapping(json.loads(text))
    except (TypeError, ValueError):
        loaded = None
    if loaded is not None:
        return loaded
    swapped = text
    for token, spelling in _TOKEN_SWAPS.items():
        swapped = swapped.replace(token, spelling)
    try:
        literal = _mapping(ast.literal_eval(swapped))
    except (SyntaxError, TypeError, ValueError):
        literal = None
    if literal is None:
        msg = "/jdev/cfg/api reply is not a readable object"
        raise LoxoneProtocolError(msg, reason="not_an_object")
    return literal


#: Nothing registers: the Message Center is a structure section and the two endpoints
#: are session routes, not control types [system.md §header; snapshot ``TYPES`` empty].
TYPES: tuple[type[Control], ...] = ()
