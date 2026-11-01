"""One uuid index for the whole structure file, plus the credential rule.

The fork walked structure files twice with two hand-rolled walkers — the
coordinator's ``_collect_structure_uuids`` (``coordinator.py:39-74``,
"does this uuid belong to my Miniserver") and the redaction rule
``redacted_state_uuids`` (``pyloxone_api/redaction.py``, PS-27). This module
replaces both with one index built during parsing, and ports the id helpers
``structure_ids``/``leading_loxone_id`` (``helpers.py:33-63``) for the
integration's stale-entry rule.

The credential rule is **data-driven**: :data:`CREDENTIAL_STATE_RULES` maps
control type to the state names whose *values* are credentials, so work
package A.10 can add types without touching this file. Only values are
sensitive — the state names and uuids are not (PS-27, rework proposal §9.1).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from .model import Control

__all__ = [
    "CREDENTIAL_STATE_RULES",
    "REDACTION",
    "StructureIndex",
    "build_index",
    "leading_loxone_id",
    "structure_ids",
]

#: What a redacted credential value is replaced with (fork ``REDACTION``).
REDACTION: Final = "[redacted]"

#: Control types whose listed state names carry credentials in their
#: *values* [O fork ``redaction.py``; the Structure File documents only the
#: reader's config states]. ``NfcCodeTouch``'s ``lastcode``/``lasttag`` are
#: the PS-27 pair; ``events`` can echo the code because Loxone lets an
#: installer name an action after a code [I → live check F#21, partly
#: confirmed]. State-name matching is case-insensitive as in the fork.
CREDENTIAL_STATE_RULES: Mapping[str, frozenset[str]] = MappingProxyType(
    {"NfcCodeTouch": frozenset({"lastcode", "lasttag", "events"})}
)

#: A Loxone object id: 8-4-4-16 hex digits on real Miniservers (35
#: characters, not RFC 4122's 36). Synthetic fixture ids use 8-4-4-4-18;
#: both shapes are accepted, the longer one first [O fork ``helpers.py:26-31``].
LOXONE_ID_RE: Final = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-(?:[0-9a-f]{4}-[0-9a-f]{18}|[0-9a-f]{16})",
    re.IGNORECASE,
)


def structure_ids(lox_config: Mapping[str, Any] | None) -> frozenset[str]:
    """Every Loxone object id occurring anywhere in a structure file [O].

    Keys and values at any depth: control and state uuids, but also ids
    that are only data (e.g. the contacts of a ``WindowMonitor``). Lower
    case, for comparison. Ported from fork ``helpers.py:33-56``.
    """
    ids: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, Mapping):
            for key, value in node.items():
                if isinstance(key, str):
                    ids.update(m.lower() for m in LOXONE_ID_RE.findall(key))
                walk(value)
        elif isinstance(node, list | tuple):
            for item in node:
                walk(item)
        elif isinstance(node, str):
            ids.update(m.lower() for m in LOXONE_ID_RE.findall(node))

    walk(lox_config or {})
    return frozenset(ids)


def leading_loxone_id(value: str) -> str | None:
    """Return the Loxone id a unique id or device identifier starts with, if any.

    Ported from fork ``helpers.py:59-63``; the integration's stale-entry
    rule (B.25) judges only unique ids that carry one.
    """
    match = LOXONE_ID_RE.match(value) if isinstance(value, str) else None
    return match.group(0).lower() if match else None


def _state_strings(value: object) -> list[str]:
    """Return the uuid strings inside one ``states`` value (a str or a list)."""
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str) and item]
    return []


@dataclass(frozen=True, slots=True, kw_only=True)
class StructureIndex:
    """Every uuid the Miniserver can address or stream, plus credential states.

    ``all_uuids`` is the authority for "this uuid belongs to this structure"
    (fork ``coordinator.py:39-74``): the ``uuidAction`` of every block-like
    dict plus every ``states`` value — command-addressable and streamed
    uuids, at any depth (message center and autopilot included).
    ``credential_state_uuids`` holds the state uuids whose *values* must
    never leave the library unredacted (:data:`CREDENTIAL_STATE_RULES`).
    """

    all_uuids: frozenset[str] = frozenset()
    credential_state_uuids: frozenset[str] = frozenset()
    state_owners: Mapping[str, tuple[Control, str]] = field(default_factory=lambda: MappingProxyType({}))

    def state_owner(self, state_uuid: str) -> tuple[Control, str] | None:
        """Return the control and state name a state uuid belongs to, if any.

        Covers the typed ``states`` of parsed controls (sub-controls
        included); list-valued and section-level states are in
        :attr:`all_uuids` only.
        """
        return self.state_owners.get(state_uuid)

    def redact_value(self, state_uuid: str, value: object) -> object:
        """Replace a credential state's value with :data:`REDACTION` (PS-27).

        The state *name* still shows, so a log line proves the state exists
        without revealing it; non-credential values pass through.
        """
        return REDACTION if state_uuid in self.credential_state_uuids else value


def _collect_uuids(node: object, uuids: set[str]) -> None:
    """Walk any nesting: every ``uuidAction`` and every ``states`` value [O]."""
    if isinstance(node, Mapping):
        action = node.get("uuidAction")
        if isinstance(action, str) and action:
            uuids.add(action)
        states = node.get("states")
        if isinstance(states, Mapping):
            for value in states.values():
                uuids.update(_state_strings(value))
        for child in node.values():
            _collect_uuids(child, uuids)
    elif isinstance(node, list | tuple):
        for item in node:
            _collect_uuids(item, uuids)


def _collect_credentials(node: object, found: set[str]) -> None:
    """Walk any nesting applying :data:`CREDENTIAL_STATE_RULES` (PS-27, F#21).

    The fork walked the ``autopilot`` section and ``subControls`` too
    (``redaction.py``); walking the whole document covers both without
    hardcoding section names [I: nested credential blocks are assumed to
    appear wherever Loxone files them].
    """
    if isinstance(node, Mapping):
        rule = CREDENTIAL_STATE_RULES.get(str(node.get("type")))
        if rule is not None:
            states = node.get("states")
            if isinstance(states, Mapping):
                for name, value in states.items():
                    if str(name).lower() in rule:
                        found.update(_state_strings(value))
        for child in node.values():
            _collect_credentials(child, found)
    elif isinstance(node, list | tuple):
        for item in node:
            _collect_credentials(item, found)


def _collect_owners(controls: Iterable[Control], owners: dict[str, tuple[Control, str]]) -> None:
    for control in controls:
        for name, state_uuid in control.states.items():
            owners.setdefault(state_uuid, (control, name))
        _collect_owners(control.sub_controls, owners)


def build_index(raw: Mapping[str, Any], controls: Iterable[Control]) -> StructureIndex:
    """Build the one uuid index of a freshly parsed structure.

    ``raw`` is the whole parsed document (the fork's walkers descended into
    every section, not just ``controls``); ``controls`` are the parsed
    top-level controls — sub-controls are reached through the tree.
    """
    uuids: set[str] = set()
    _collect_uuids(raw, uuids)
    credentials: set[str] = set()
    _collect_credentials(raw, credentials)
    owners: dict[str, tuple[Control, str]] = {}
    _collect_owners(controls, owners)
    return StructureIndex(
        all_uuids=frozenset(uuids),
        credential_state_uuids=frozenset(credentials),
        state_owners=MappingProxyType(owners),
    )
