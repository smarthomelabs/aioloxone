"""The uuid, state-owner, command-target and credential indexes.

Built once per document at parse time (SR-4.2) so no consumer ever walks the
raw document again.  Three flat views and two queries:

* :attr:`StructureIndex.all_uuids` — "does this uuid come from this
  Miniserver", over the *literal string values* of the document (SR-4.2 (a));
* :attr:`StructureIndex.state_owners` — state uuid → (control, state name)
  over the typed controls (SR-4.2 (b));
* :attr:`StructureIndex.credential_state_uuids` — the states whose **values**
  are credentials (SR-7.1), the reason :meth:`StructureIndex.redact_value`
  exists: the replacement happens once, here, not in callers (SR-7.2).

Spec: ``docs/spec/structure.md`` SR-4.2 (index), SR-4.3 (the two recognised
id shapes and the case rule), SR-4.4 (the command-target gate), SR-7.1/SR-7.2
(the credential rule and the marker).  Vectors: ``structure-index.json``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

from aioloxone._reading import parse_json_text

if TYPE_CHECKING:  # annotation-only: model imports index, so index must not import model at runtime
    from .model import Control

__all__ = [
    "CREDENTIAL_STATE_RULES",
    "REDACTION",
    "CommandTarget",
    "StructureIndex",
    "build_index",
    "leading_loxone_id",
    "structure_ids",
]
#: SR-7.2 [O + policy]: the fixed marker that replaces a credential value
#: wherever it would be published, logged, serialised or used as a target.
#: It is the marker the CG-G10-5 wording carries, and credential values are
#: delivered **only** redacted with it — never raw.
REDACTION: Final[str] = "[redacted]"

# SR-7.1 [O + T + I, F#21 + LC-R.2b-6]: the one data-driven row, kept as data
# so a later package extends the table instead of the logic.  The NFC reader is
# the credential carrier.  `lastcode`/`lasttag`/`events` are the observed trio;
# `nfcLearnResult` is a documented *state* of the reader whose array carries the
# tag id [D Structure File v17 p. 91], and `lastid` is the raw tag id another
# client's reader-state list names [X] — a name in this table costs nothing and
# a missing name leaks a tag id into every diagnostic.  The [T] tag on the rule
# waits on the F#21 live observation; the row is never relaxed before it lands.
CREDENTIAL_STATE_RULES: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        "NfcCodeTouch": frozenset({"lastcode", "lasttag", "events", "nfcLearnResult", "lastid"}),
    }
)

#: SR-7.2: the one credential state whose value is structured JSON, so its
#: redaction is element-wise instead of a whole-value marker (SR-7.1).
_LEARN_RESULT_STATE = "nfclearnresult"

#: SR-7.1 [D Structure File v17 p. 91]: the four documented learn-result
#: members. Any other key is device text and leaves the redacted element.
_LEARN_RESULT_MEMBERS = frozenset({"name", "id", "userUuid", "deviceUuid"})

#: SR-7.2 [D Structure File v17 p. 91]: the documented learn-result error
#: sentinels stay in the redacted array so a failed-learn diagnostic keeps its
#: meaning — the all-zeros id and the ``E8``/``EE``/``EF`` terminal bytes.
_SENTINEL_TERMINALS = frozenset({"00", "e8", "ee", "ef"})

#: The hexadecimal digits a sentinel byte group is spelled from.
_HEX_DIGITS = "0123456789abcdefABCDEF"

# SR-4.3 [D + O + policy]: the two recognised printable id shapes, and only
# these.  Real files deliver the 35-character device shape `8-4-4-16` (all ids
# in the captured device file have it); the 42-character kit shape `8-4-4-4-18`
# is accepted on read only, so corpora written with it keep loading.  RFC 4122's
# `8-4-4-4-12` is deliberately NOT recognised: no allowed source delivers it and
# a leading match on it would truncate every 42-character id to a 36-character
# prefix.  The shapes are mutually exclusive — the device shape needs a hex
# digit exactly where the kit shape carries its fourth dash.
_ID_SHAPES: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"(?<![0-9a-f])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{16}(?![0-9a-f-])"),
    re.compile(r"(?<![0-9a-f])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{18}(?![0-9a-f-])"),
)


class CommandTarget(StrEnum):
    """What a uuid is addressable as (SR-4.4).

    A gate accepts a target **only** for :attr:`COMMAND`: *state*,
    *credential* and *unknown* are all refused — fail closed, a uuid the
    document never mentions has no business being commanded.
    """

    COMMAND = "command"
    STATE = "state"
    CREDENTIAL = "credential"
    UNKNOWN = "unknown"


def _match_id_shape(text: str, *, anchored: bool) -> str | None:
    """Return the first complete recognised id inside ``text``, lower-cased.

    SR-4.3's case rule: uuid arguments compare case-insensitively and results
    are lower-cased, backed by the 2026-10-18 capture's upper/lower-case
    command-path test and by real files being lowercase.

    Args:
        text: Any string from the document or from a caller.
        anchored: When ``True`` the shape must start at position 0
            (:func:`leading_loxone_id`); when ``False`` it may sit anywhere in
            the string (:func:`structure_ids`).
    """
    lowered = text.lower()
    for shape in _ID_SHAPES:
        found = shape.match(lowered) if anchored else shape.search(lowered)
        if found is not None:
            return found.group(0)
    return None


def leading_loxone_id(value: str) -> str | None:
    """Return the complete recognised id **at position 0** of ``value`` (SR-4.3).

    Used by the stale-entry rule of a later package: a string whose id only
    appears further in (`"feeds <id> too"`, ``SI-27``) yields no *leading* id
    even though :func:`structure_ids` finds one inside it.

    Args:
        value: Any string, e.g. a command path or a state key.

    Returns:
        The lower-cased id, or ``None`` when no complete recognised shape
        starts at position 0.  A suffix after the id is allowed
        (``<id>_state``, ``<id>/AI1``).
    """
    return _match_id_shape(value, anchored=True)


def structure_ids(lox_config: Mapping[str, Any] | None) -> frozenset[str]:
    """Return every complete recognised id anywhere in a document (SR-4.3).

    Walks **all keys, all string values and nested values at any depth** and
    extracts every complete recognised shape found anywhere inside each string
    — unanchored, because a key ``<id>/AI1`` contributes ``<id>`` and ids occur
    as data inside free text (linked lists [D Structure File v17 p. 16]).

    Args:
        lox_config: The parsed document, or ``None`` for "no document".

    Returns:
        The lower-cased, de-duplicated id set.
    """
    found: set[str] = set()
    if lox_config is not None:
        _collect_ids(lox_config, found)
    return frozenset(found)


def _collect_ids(node: object, found: set[str]) -> None:
    """Add every id in ``node``'s keys, string values and nested values."""
    if isinstance(node, Mapping):
        for key, value in node.items():
            if isinstance(key, str):
                _collect_ids_from_text(key, found)
            _collect_ids(value, found)
    elif isinstance(node, list | tuple):
        for item in node:
            _collect_ids(item, found)
    elif isinstance(node, str):
        _collect_ids_from_text(node, found)


def _collect_ids_from_text(text: str, found: set[str]) -> None:
    """Add every complete recognised id inside one string."""
    lowered = text.lower()
    for shape in _ID_SHAPES:
        found.update(match.group(0) for match in shape.finditer(lowered))


@dataclass(frozen=True, slots=True, kw_only=True)
class StructureIndex:
    """The three flat indexes over one document, plus the two safety queries.

    Attributes:
        all_uuids: Index (a) — every command uuid and every state-uuid string
            of every block-like object at any depth of any section (**[I,
            LC-R.2b-6]**: the generalisation is inferred from the two sections
            where it was observed, controls and message center), plus every
            string value of the top-level ``globalStates`` map.  **Literal
            document strings only**: the file-key default of a control's
            ``uuidAction`` is a property of the typed control and is never
            injected here (SR-4.1's ruling).  Lower-cased (SR-4.3's case rule).
        credential_state_uuids: The uuids bound to a credential-bearing state
            name of a control whose type the SR-7.1 row names.
        state_owners: Index (b) — state uuid to ``(control, state name)`` over
            the typed controls, sub-controls included.  When two controls bind
            the same uuid the owner is the one whose file key sorts first in
            plain lexicographic order of the key text, so every language picks
            the same owner (SR-4.2).
    """

    all_uuids: frozenset[str] = frozenset()
    credential_state_uuids: frozenset[str] = frozenset()
    state_owners: Mapping[str, tuple[Control, str]] = field(default_factory=lambda: MappingProxyType({}))
    #: The effective command addresses of the typed controls — the command
    #: class of SR-4.4.  Private because the public surface of this dataclass
    #: is the snapshot's three fields; :meth:`command_target` is the query.
    _command_addresses: frozenset[str] = field(default=frozenset(), repr=False, compare=False)

    def state_owner(self, state_uuid: str) -> tuple[Control, str] | None:
        """Return ``(control, state name)`` for a state uuid, or ``None``.

        A section-level uuid (a ``globalStates`` member, a message-center
        ``changed``) has no owner: index (b) covers typed controls only
        (SR-4.2).

        Args:
            state_uuid: The uuid to look up; compared case-insensitively.
        """
        return self.state_owners.get(state_uuid.lower())

    def command_target(self, uuid: str) -> CommandTarget:
        """Classify one uuid for the command-target gate (SR-4.4).

        Precedence is **command first** — a uuid that is both some control's
        effective command address and some other control's state uuid is
        *command* (vector ``SI-28``; the state binding stays visible to
        :meth:`state_owner`) — then credential, then state, then unknown.

        Args:
            uuid: The prospective command target; compared case-insensitively.

        Returns:
            :attr:`CommandTarget.COMMAND` only for a control's effective
            command address (a ``uuidAction`` value or a defaulted file key);
            a gate refuses the other three classes alike.
        """
        key = uuid.lower()
        if key in self._command_addresses:
            return CommandTarget.COMMAND
        if key in self.credential_state_uuids:
            return CommandTarget.CREDENTIAL
        if key in self.state_owners:
            return CommandTarget.STATE
        return CommandTarget.UNKNOWN

    def redact_value(self, state_uuid: str, value: object) -> object:
        """Replace a credential state's **value** with the marker (SR-7.2).

        Only values are sensitive: state names and uuids may show.  The
        structured learn result is redacted element-wise and identically
        whether it arrives as an already-parsed array or as JSON text; text
        that claims to be the learn result but does not parse, and any other
        credential value, is replaced whole (fail-safe).

        Args:
            state_uuid: The state the value arrived on; compared
                case-insensitively.
            value: The value as delivered.

        Returns:
            :data:`REDACTION` (or the element-wise redacted array) for a
            credential state, otherwise ``value`` unchanged.
        """
        key = state_uuid.lower()
        if key not in self.credential_state_uuids:
            return value
        owner = self.state_owners.get(key)
        if owner is not None and _is_learn_result(*owner):
            return _redact_learn_result(value)
        return REDACTION


def _is_learn_result(control: Control, state_name: str) -> bool:
    """Return whether this binding is the structured learn-result state."""
    names = {name.lower() for name in _credential_names(control)}
    return state_name.lower() == _LEARN_RESULT_STATE and _LEARN_RESULT_STATE in names


def _credential_names(control: Control) -> frozenset[str]:
    """Return the SR-7.1 row that applies to ``control``, if any.

    The type name is matched case-insensitively [policy]: an unexpected
    spelling of the reader's type must not silently disable redaction.
    """
    row = CREDENTIAL_STATE_RULES.get(control.type)
    if row is not None:
        return row
    lowered = control.type.lower()
    return next((names for name, names in CREDENTIAL_STATE_RULES.items() if name.lower() == lowered), frozenset())


def _is_credential_state(control: Control, state_name: str) -> bool:
    """Return whether this control's state name carries a credential (SR-7.1).

    Matching is case-insensitive on the state name: ``lastCode``, ``lasttag``
    and ``EVENTS`` all hit the row (vector ``SI-12``), while a name the row
    does not name — ``codeDate``, a timestamp — stays untouched.
    """
    return state_name.lower() in {name.lower() for name in _credential_names(control)}


def _redact_learn_result(value: object) -> object:
    """Redact the NFC learn result element-wise, or whole when it is not one.

    Each element keeps a complete uuid or ``0`` under ``userUuid``/``deviceUuid``
    (uuids may show) and its documented error sentinels, loses its ``id`` (the
    tag id, "Tag Id, always given" [D Structure File v17 p. 91]) and its
    user-chosen ``name`` (personal data under SR-7.5; a ``0`` carrying none
    stays). Any other member is dropped.
    """
    payload = parse_json_text(value)
    if payload is None:
        return REDACTION  # SR-7.2: text that claims to be the result but does not parse, however it fails
    if not isinstance(payload, list) or not all(isinstance(element, Mapping) for element in payload):
        return REDACTION  # SR-7.1: not a JSON array of objects — fail safe, replace whole
    return [_redact_element(element) for element in payload]


def _redact_element(element: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy of one learn-result element that shows only what SR-7.1 lets show.

    An allow-list: a member the document does not name is dropped, key and all,
    so neither a member a later firmware adds nor its spelling is published.
    """
    return {
        key: value if _may_show(key, value) else REDACTION
        for key, value in element.items()
        if key in _LEARN_RESULT_MEMBERS
    }


def _may_show(member: str, value: object) -> bool:
    """Return whether one learn-result member is publishable as it is (SR-7.1)."""
    if member == "id":
        return _is_sentinel(value)
    if member == "name":
        return not value  # any non-empty name is user-chosen text (0, "" and null carry none)
    if isinstance(value, str):
        return leading_loxone_id(value) == value.lower()  # the whole text is one recognised id (SR-4.3)
    return type(value) is int and value == 0  # the documented "none"; False and 0.0 are not it


#: The printed length of one hexadecimal byte group in a learn-result sentinel.
_BYTE_TEXT_LENGTH = 2


def _is_sentinel(value: object) -> bool:
    """Return whether an ``id`` is one of the documented all-zero/error forms.

    [D Structure File v17 p. 91] documents the failed-learn sentinels: byte
    groups that are all ``00`` with a terminal ``E8``, ``EE`` or ``EF``, plus
    the all-zeros form.  They stay in the redacted array so a failed-learn
    diagnostic keeps its meaning; anything else that could be a tag id goes.
    """
    if not isinstance(value, str):
        return False
    groups = value.split()
    if len(groups) < _BYTE_TEXT_LENGTH or not all(_is_hex_byte(group) for group in groups):
        return False
    return all(group == "00" for group in groups[:-1]) and groups[-1].lower() in _SENTINEL_TERMINALS


def _is_hex_byte(group: str) -> bool:
    """Return whether ``group`` is one space-separated hexadecimal byte."""
    return len(group) == _BYTE_TEXT_LENGTH and all(character in _HEX_DIGITS for character in group)


def build_index(raw: Mapping[str, Any], controls: Iterable[Control]) -> StructureIndex:
    """Build the indexes of one document (SR-4.2, SR-7.1).

    Args:
        raw: The parsed document, walked for block-like objects at any depth.
        controls: The typed controls — parents **and** sub-controls, so a
            nested reader's credential states are covered (``SI-13``).

    Returns:
        The frozen :class:`StructureIndex`.
    """
    owners: dict[str, tuple[Control, str]] = {}
    credentials: set[str] = set()
    commands: set[str] = set()
    for control in controls:
        commands.add(control.uuid_action.lower() or control.uuid.lower())
        for state_name, state_uuid in control.states.items():
            key = state_uuid.lower()
            current = owners.get(key)
            if current is None or control.uuid < current[0].uuid:
                owners[key] = (control, state_name)
            if _is_credential_state(control, state_name):
                credentials.add(key)
    return StructureIndex(
        all_uuids=_collect_uuids(raw),
        credential_state_uuids=frozenset(credentials),
        state_owners=MappingProxyType(owners),
        _command_addresses=frozenset(commands),
    )


def _collect_uuids(document: Mapping[str, Any]) -> frozenset[str]:
    """Collect index (a): command and state uuid strings, at any depth."""
    found: set[str] = set()
    global_states = document.get("globalStates")
    if isinstance(global_states, Mapping):
        # SR-4.2 (T-42): globalStates is a name -> uuid map, not a block; its
        # uuids stream on the event tables, so "from this Miniserver" says yes.
        found.update(_strings_of(global_states))
    _walk_blocks(document, found)
    return frozenset(found)


def _walk_blocks(node: object, found: set[str]) -> None:
    """Add every block-like object's command and state strings, at any depth."""
    pending: list[object] = [node]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if not isinstance(current, Mapping | list | tuple):
            continue
        identity = id(current)
        if identity in seen:
            continue
        seen.add(identity)
        if isinstance(current, Mapping):
            if _is_block_like(current):
                command = current.get("uuidAction")
                if isinstance(command, str):
                    found.add(command.lower())
                states = current.get("states")
                if isinstance(states, Mapping):
                    found.update(_strings_of(states))
            pending.extend(current.values())
        else:
            pending.extend(current)


def _is_block_like(node: Mapping[str, Any]) -> bool:
    """Return whether an object is *block-like* (SR-4.2, WP-G.13 T-42).

    A block-like object carries a ``uuidAction`` string **or** a ``states``
    object; it contributes its command string and every string inside its
    ``states`` object — values only, never the state names.
    """
    return isinstance(node.get("uuidAction"), str) or isinstance(node.get("states"), Mapping)


def _strings_of(node: object) -> Iterable[str]:
    """Yield every string inside a ``states`` object, lists included (SR-1.2)."""
    pending: list[object] = [node]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if isinstance(current, str):
            yield current.lower()
        elif isinstance(current, Mapping | list | tuple):
            identity = id(current)
            if identity in seen:
                continue
            seen.add(identity)
            children = current.values() if isinstance(current, Mapping) else current
            pending.extend(children)
