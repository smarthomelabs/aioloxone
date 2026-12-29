"""Formatters: every view the CLI prints, and never an NFC credential value in any of them."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from aioloxone.cli import formatters
from aioloxone.contract import (
    ConnectionChanged,
    ConnectionState,
    StateValue,
    StructureChanged,
    TextStateEvent,
    TokenChanged,
    TokenData,
    WeatherEvent,
)
from aioloxone.redaction import REDACTION_MARKER
from aioloxone.structure import Structure, parse_structure

from .conftest import NFC_CODE, NFC_TAG, NFC_UUID, PERSONAL, house_states, nfc_state

TS = datetime(2026, 11, 11, 12, 30, 5, tzinfo=UTC)


def values() -> dict[str, object]:
    return {uuid.lower(): value for uuid, value in house_states().items()}


@pytest.mark.parametrize("fmt", ["json", "text"])
@pytest.mark.parametrize("state", ["lastcode", "lasttag"])
def test_a_credential_state_line_never_shows_its_value(structure: Structure, fmt: str, state: str) -> None:
    uuid = nfc_state(state)
    line = formatters.state_line(structure, uuid, StateValue(value=NFC_CODE, ts=TS), fmt)  # type: ignore[arg-type]

    assert NFC_CODE not in line
    assert REDACTION_MARKER in line


def test_text_formats_escape_non_printable_device_text(structure: Structure) -> None:
    """[P] Terminal text cannot forge lines or emit device control sequences."""
    uuid = structure.all_controls[NFC_UUID].states["codeDate"]
    state = StateValue(value="first\n\x1b[31msecond", ts=TS)
    line = formatters.state_line(structure, uuid, state, "text")
    assert "\\n" in line
    assert "\\x1b" in line
    assert "\x1b" not in line

    event = TextStateEvent(uuid=uuid, icon_uuid=uuid, text="hello\n\x1b")
    event_text = formatters.event_line(structure, event, "text")
    assert "hello\\n\\x1b" in event_text
    assert "\x1b" not in event_text

    control_uuid = "0b0c0d0e-0f10-1112-1314151617181901"
    state_uuid = "0b0c0d0e-0f10-1112-1314151617181903"
    small = parse_structure(
        {
            "controls": {
                control_uuid: {
                    "name": "Control\n\x1b",
                    "type": "Switch",
                    "states": {"active": state_uuid},
                }
            }
        }
    )
    rendered = formatters.render_tree(formatters.control_tree(small, {state_uuid: "value\n\x1b"}), "text")
    assert "Control\\n\\x1b" in rendered
    assert "value\\n\\x1b" in rendered


def test_an_ordinary_state_line_in_both_formats(structure: Structure) -> None:
    control = structure.all_controls[NFC_UUID]
    uuid = control.states["codeDate"]

    as_json = json.loads(formatters.state_line(structure, uuid, StateValue(value=21.5, ts=TS), "json"))
    as_text = formatters.state_line(structure, uuid, StateValue(value=21.5, ts=TS), "text")
    unknown = formatters.state_line(
        structure, "0b0c0d0e-0f10-1112-1314151617181999", StateValue(value=1.0, ts=TS), "text"
    )

    assert as_json == {"type": "state", "uuid": uuid, "value": 21.5, "ts": TS.isoformat()}
    assert as_text == f"12:30:05  {control.name} / codeDate = 21.5"
    assert unknown == "12:30:05  0b0c0d0e-0f10-1112-1314151617181999 = 1.0"


@pytest.mark.parametrize("fmt", ["json", "text"])
def test_a_credential_text_event_never_shows_its_value(structure: Structure, fmt: str) -> None:
    event = TextStateEvent(uuid=nfc_state("lasttag"), icon_uuid=NFC_UUID, text=NFC_TAG)

    line = formatters.event_line(structure, event, fmt)  # type: ignore[arg-type]

    assert NFC_TAG not in line
    assert REDACTION_MARKER in line


def test_structure_change_stays_on_one_terminal_line(structure: Structure) -> None:
    """[P] Printable Unicode survives in text and JSON preserves the original marker."""
    marker = "été\u0085b\u2028c"
    event = StructureChanged(last_modified=marker)
    line = formatters.event_line(structure, event, "text")
    assert line.isprintable()
    assert "été\\x85b\\u2028c" in line
    assert json.loads(formatters.event_line(structure, event, "json"))["last_modified"] == marker


def test_event_lines_for_text_weather_connection_and_token(structure: Structure) -> None:
    uuid = structure.all_controls[NFC_UUID].states["codeDate"]
    text = formatters.event_line(structure, TextStateEvent(uuid=uuid, icon_uuid=uuid, text="hello"), "text")
    weather = formatters.event_line(structure, WeatherEvent(uuid=uuid, last_update=TS, entries=()), "text")
    connected = formatters.event_line(structure, ConnectionChanged(state=ConnectionState.CONNECTED), "text")
    token = TokenChanged(token=TokenData(token="synthetic-token-value", valid_until=1, hash_alg="SHA256"))

    assert text.startswith("text_state  ")
    assert text.endswith("/ codeDate = hello")
    assert weather.startswith("weather  ")
    assert '"entries": []' in weather
    assert connected.startswith("connection  ")
    assert '"connected"' in connected
    for fmt in ("json", "text"):
        assert "synthetic-token-value" not in formatters.event_line(structure, token, fmt)


@pytest.mark.parametrize("fmt", ["json", "text"])
def test_the_pretty_tree_never_contains_an_nfc_code(structure: Structure, fmt: str) -> None:
    tree = formatters.control_tree(structure, values())
    rendered = formatters.render_tree(tree, fmt)  # type: ignore[arg-type]

    assert NFC_CODE not in rendered
    assert NFC_TAG not in rendered
    assert REDACTION_MARKER in rendered


def test_the_tree_groups_by_room_and_puts_roomless_controls_last(structure: Structure) -> None:
    tree = formatters.control_tree(structure, values())

    rooms = [room["room"] for room in tree]
    assert PERSONAL["room"] in rooms
    named = [room for room in rooms if room != "(no room)"]
    assert named == sorted(named)
    reader = next(c for room in tree for c in room["controls"] if c["uuid"] == NFC_UUID)
    by_name = {state["name"]: state["value"] for state in reader["states"]}
    assert by_name["lastcode"] == REDACTION_MARKER
    assert by_name["codeDate"] == 1.0


def test_a_tree_with_sub_controls_and_state_values_renders_them(structure: Structure) -> None:
    parent = next(c for c in structure.controls.values() if c.sub_controls)
    sub_state = next(iter(parent.sub_controls[0].states.values()))
    tree = formatters.control_tree(
        structure, {sub_state.lower(): StateValue(value=7.0, ts=TS)}, selected=frozenset({sub_state.lower()})
    )

    assert len(tree) == 1
    node = tree[0]["controls"][0]
    assert node["uuid"] == parent.uuid
    assert node["states"] == []
    assert node["sub_controls"][0]["states"][0]["value"] == 7.0
    text = formatters.render_tree(tree, "text")
    assert "    " + node["sub_controls"][0]["states"][0]["name"] + " = 7.0" in text.replace("  " * 3, "    ", 1)


def test_selected_states_resolves_controls_actions_and_states(structure: Structure) -> None:
    reader = structure.all_controls[NFC_UUID]
    state = nfc_state("codeDate")

    assert formatters.selected_states(structure, []) is None
    by_control = formatters.selected_states(structure, [NFC_UUID.upper()])
    assert by_control == frozenset(uuid.lower() for uuid in reader.states.values())
    assert formatters.selected_states(structure, [state]) == frozenset({state.lower()})
    assert formatters.selected_states(structure, ["0b0c0d0e-0f10-1112-1314151617181999"]) == frozenset()
    small = parse_structure(
        {
            "controls": {
                "0b0c0d0e-0f10-1112-1314151617181901": {
                    "name": "A",
                    "type": "Switch",
                    "uuidAction": "0b0c0d0e-0f10-1112-1314151617181902",
                    "states": {"active": "0b0c0d0e-0f10-1112-1314151617181903"},
                }
            }
        }
    )
    assert formatters.selected_states(small, ["0b0c0d0e-0f10-1112-1314151617181902"]) == frozenset(
        {"0b0c0d0e-0f10-1112-1314151617181903"}
    )


def test_a_filter_that_selects_nothing_gives_an_empty_tree(structure: Structure) -> None:
    assert formatters.control_tree(structure, values(), selected=frozenset()) == []


@pytest.mark.parametrize("fmt", ["json", "text"])
def test_info_redacts_every_personal_field(structure: Structure, fmt: str) -> None:
    block = formatters.info_block(structure, firmware="17.0.0.0", https_status=1, token_rights=4)
    rendered = formatters.render_info(block, fmt)  # type: ignore[arg-type]

    for value in PERSONAL.values():
        assert value not in rendered
    assert "17.0.0.0" in rendered
    assert block["controls"] == len(structure.controls)
    assert block["ms_info"]["serial_nr"] == REDACTION_MARKER
    assert block["ms_info"]["cat_title"] == REDACTION_MARKER, "SR-7.5 owner ruling 2026-11-26"
    assert block["ms_info"]["room_title"] == REDACTION_MARKER
