"""Output formatting for the read-only CLI: event lines, the control tree, the info block.

Everything here is pure: a structure and state values go in, text or JSON
data comes out. The one safety rule every function obeys is that a
credential state's value is never shown in any format — the NFC reader's
``lastcode``/``lasttag``/``events`` and the rest of the structure's credential
row (`docs/contract.md` ordering guarantee 5, ``AGENTS.md`` rule 2). The
session already delivers those values redacted; :func:`shown_value` applies
the same structure rule once more at the edge, so a formatter is safe even
when it is handed a raw value.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, Literal

from aioloxone.contract import (
    DaytimerEvent,
    StateValue,
    TextStateEvent,
    WeatherEvent,
)
from aioloxone.redaction import redacted_payload

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping

    from aioloxone.contract import SessionEvent
    from aioloxone.structure import Control, Structure

__all__ = [
    "OutputFormat",
    "control_tree",
    "event_line",
    "info_block",
    "render_info",
    "render_tree",
    "selected_states",
    "shown_value",
    "state_line",
]

#: ``--format``: one JSON object per line, or human-readable text.
OutputFormat = Literal["json", "text"]
_NO_ROOM: Final[str] = "(no room)"


def _display_text(value: object) -> str:
    """Return display text with every non-printable character escaped [P]."""
    text = value if isinstance(value, str) else str(value)
    return "".join(char if char.isprintable() else repr(char)[1:-1] for char in text)


def shown_value(structure: Structure, uuid: str, value: object) -> object:
    """Return ``value`` as it may be shown: a credential state's value is redacted.

    Args:
        structure: The parsed structure whose credential row decides.
        uuid: The state uuid the value arrived on.
        value: The value as delivered.

    Returns:
        The value, or the redaction marker for a credential state (the NFC
        learn result is redacted element-wise, as the structure rule does).
    """
    return structure.index.redact_value(uuid, value)


def selected_states(structure: Structure, filters: Collection[str]) -> frozenset[str] | None:
    """Resolve ``--uuid`` filters to the state uuids they select.

    A filter naming a control (its file key or its ``uuidAction``) selects
    every state of that control and of its sub-controls; a filter naming a
    state selects that state. Comparison is case-insensitive.

    Args:
        structure: The parsed structure.
        filters: The ``--uuid`` values; empty means "everything".

    Returns:
        The selected state uuids (lower-cased), or ``None`` when no filter was given.
    """
    if not filters:
        return None
    wanted = {value.lower() for value in filters}
    selected: set[str] = set()
    for control in structure.all_controls.values():
        if control.uuid.lower() in wanted or (control.uuid_action and control.uuid_action.lower() in wanted):
            selected.update(_state_uuids(control))
    selected.update(wanted & {uuid.lower() for uuid in _all_state_uuids(structure)})
    return frozenset(selected)


def _state_uuids(control: Control) -> Iterable[str]:
    yield from (uuid.lower() for uuid in control.states.values())
    for sub in control.sub_controls:
        yield from _state_uuids(sub)


def _all_state_uuids(structure: Structure) -> Iterable[str]:
    for control in structure.all_controls.values():
        yield from control.states.values()
    yield from structure.global_states.states.values()


def _label(structure: Structure, uuid: str) -> str:
    owner = structure.index.state_owner(uuid)
    if owner is None:
        return uuid
    control, state = owner
    return f"{control.name or control.uuid} / {state}"


def state_line(structure: Structure, uuid: str, state: StateValue, fmt: OutputFormat) -> str:
    """Format one state update (what ``subscribe(uuid, …)`` delivers).

    Args:
        structure: The parsed structure (labels and the credential rule).
        uuid: The state uuid.
        state: The delivered value.
        fmt: ``json`` for one JSON object, ``text`` for a readable line.

    Returns:
        One line without a trailing newline.
    """
    value = shown_value(structure, uuid, state.value)
    if fmt == "json":
        return json.dumps(
            {"type": "state", "uuid": uuid, "value": value, "ts": state.ts.isoformat()},
            ensure_ascii=False,
        )
    return f"{state.ts.strftime('%H:%M:%S')}  {_display_text(_label(structure, uuid))} = {_display_text(value)}"


def event_line(structure: Structure, event: SessionEvent, fmt: OutputFormat) -> str:
    """Format one session event (text state, daytimer, weather, connection, …).

    A token event is never printed with its token: every event goes through
    the redaction hook before it is rendered.

    Args:
        structure: The parsed structure (labels and the credential rule).
        event: The delivered event.
        fmt: ``json`` or ``text``.

    Returns:
        One line without a trailing newline.
    """
    payload = redacted_payload(event)
    assert isinstance(payload, dict)  # noqa: S101 - every contract event serialises to an object
    if isinstance(event, TextStateEvent):
        payload["text"] = shown_value(structure, event.uuid, event.text)
    if fmt == "json":
        return json.dumps(payload, ensure_ascii=False)
    kind = payload.pop("type", "event")
    if isinstance(event, TextStateEvent | DaytimerEvent | WeatherEvent):
        label = _display_text(_label(structure, event.uuid))
        payload.pop("uuid", None)
        detail = payload.get("text") if isinstance(event, TextStateEvent) else json.dumps(payload, ensure_ascii=False)
        return f"{kind}  {label} = {_display_text(detail)}"
    return f"{kind}  {_display_text(json.dumps(payload, ensure_ascii=False))}"


@dataclass(frozen=True, slots=True)
class _Room:
    name: str
    controls: list[dict[str, Any]]


def _control_node(
    structure: Structure,
    control: Control,
    values: Mapping[str, object],
    selected: frozenset[str] | None,
) -> dict[str, Any] | None:
    states = [
        {"name": name, "uuid": uuid, "value": shown_value(structure, uuid, _plain(values.get(uuid.lower())))}
        for name, uuid in sorted(control.states.items())
        if selected is None or uuid.lower() in selected
    ]
    subs = [
        child for sub in control.sub_controls if (child := _control_node(structure, sub, values, selected)) is not None
    ]
    if selected is not None and not states and not subs:
        return None
    node: dict[str, Any] = {"name": control.name, "type": control.type, "uuid": control.uuid, "states": states}
    if subs:
        node["sub_controls"] = subs
    return node


def _plain(value: object) -> object:
    return value.value if isinstance(value, StateValue) else value


def control_tree(
    structure: Structure,
    values: Mapping[str, object],
    *,
    selected: frozenset[str] | None = None,
) -> list[dict[str, Any]]:
    """Build the room → control → state tree with current values.

    This is the ``pretty`` view and the web view's JSON; a credential state
    shows the redaction marker, never its value.

    Args:
        structure: The parsed structure.
        values: Current values keyed by lower-cased state uuid (a raw value or a
            :class:`~aioloxone.contract.StateValue`).
        selected: Only these state uuids (see :func:`selected_states`).

    Returns:
        A list of ``{"room": name, "controls": [...]}`` objects, rooms sorted by
        name, controls by name; controls without a room come last.
    """
    rooms: dict[str, _Room] = {}
    for control in structure.controls.values():
        node = _control_node(structure, control, values, selected)
        if node is None:
            continue
        key = control.room.uuid if control.room is not None else ""
        name = control.room.name if control.room is not None else _NO_ROOM
        rooms.setdefault(key, _Room(name=name, controls=[])).controls.append(node)
    ordered = sorted(rooms.items(), key=lambda item: (item[0] == "", item[1].name, item[0]))
    return [
        {"room": room.name, "controls": sorted(room.controls, key=lambda node: (node["name"], node["uuid"]))}
        for _, room in ordered
    ]


def render_tree(tree: list[dict[str, Any]], fmt: OutputFormat) -> str:
    """Render :func:`control_tree` as indented text or as one JSON document."""
    if fmt == "json":
        return json.dumps(tree, ensure_ascii=False, indent=2)
    lines: list[str] = []
    for room in tree:
        lines.append(_display_text(room["room"]))
        for control in room["controls"]:
            lines.extend(_control_lines(control, depth=1))
    return "\n".join(lines)


def _control_lines(control: dict[str, Any], *, depth: int) -> list[str]:
    indent = "  " * depth
    lines = [f"{indent}{_display_text(control['name'] or control['uuid'])} [{_display_text(control['type'])}]"]
    lines.extend(
        f"{indent}  {_display_text(state['name'])} = {_display_text(state['value'])}" for state in control["states"]
    )
    for sub in control.get("sub_controls", []):
        lines.extend(_control_lines(sub, depth=depth + 1))
    return lines


def info_block(
    structure: Structure,
    *,
    firmware: str | None,
    https_status: int | None,
    token_rights: int | None,
) -> dict[str, Any]:
    """Build the ``info`` view: what the Miniserver is, without who it belongs to.

    The ``msInfo`` section goes through the redaction hook, so serial, names,
    URLs and location show the marker; the counts and the generation do not
    identify a house.
    """
    return {
        "firmware": firmware,
        "generation": str(structure.ms_info.generation),
        "last_modified": structure.last_modified,
        "https_status": https_status,
        "token_rights": token_rights,
        "rooms": len(structure.rooms),
        "categories": len(structure.categories),
        "controls": len(structure.controls),
        "controls_with_sub_controls": len(structure.all_controls),
        "ms_info": redacted_payload(structure.ms_info),
    }


def render_info(info: Mapping[str, Any], fmt: OutputFormat) -> str:
    """Render :func:`info_block` as aligned text or as one JSON document."""
    if fmt == "json":
        return json.dumps(info, ensure_ascii=False, indent=2)
    lines = [f"{key:<28}{_display_text(value)}" for key, value in info.items() if key != "ms_info"]
    lines.extend(f"ms_info.{key:<20}{_display_text(value)}" for key, value in info["ms_info"].items())
    return "\n".join(lines)
