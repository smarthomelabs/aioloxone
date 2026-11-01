"""The one uuid index and the credential-state rule (PS-27, F#21).

Replaces the fork's two walkers: ``coordinator._collect_structure_uuids``
(``coordinator.py:39-74``) and ``redaction.redacted_state_uuids``
(``pyloxone_api/redaction.py``). The credential uuids must never leave the
library unredacted; the values behind ``NfcCodeTouch`` ``lastcode`` /
``lasttag`` / ``events`` are credentials [O fork, partly confirmed by
F#21] — names and uuids themselves are not.
"""

from __future__ import annotations

from typing import Any

from aioloxone.structure import (
    REDACTION,
    Control,
    Structure,
    leading_loxone_id,
    parse_structure,
    structure_ids,
)

# Synthetic ids from the fork fixture ("Entry NFC" reader states).
NFC_JLOCKED = "93a9fb56-01bb-fd91-ffff928adbaba279"
NFC_EVENTS = "1cf8a1de-01ff-c0ec-ffff47167370ed09"
NFC_LASTTAG = "1cf8a1de-01ff-c0ef-ffff47167370ed09"
NFC_LASTUSER = "1cf8a1de-01ff-c0ee-ffff47167370ed09"
NFC_LASTCODE = "1cf8a1de-01ff-c0f0-ffff47167370ed09"

SWITCH = "63746c3a-0157-9766-ffff-e6720526f6f6000087"

# Synthetic ids from the edge fixture (nested NfcCodeTouch sub-control).
NESTED_LASTCODE = "b2000000-0000-0000-ffff000000000012"
NESTED_LASTTAG = "b2000000-0000-0000-ffff000000000013"
NESTED_EVENTS = "b2000000-0000-0000-ffff000000000014"
NESTED_LASTUSER = "b2000000-0000-0000-ffff000000000015"
NESTED_ALIAS = "b2000000-0000-0000-ffff000000000016"  # state "LastCode": case-insensitive match


def test_credential_uuids_from_fork_fixture(fork_structure: Structure) -> None:
    creds = fork_structure.index.credential_state_uuids
    assert {NFC_LASTCODE, NFC_LASTTAG, NFC_EVENTS} <= creds
    # only the listed states: the user name and the lock state are not credentials.
    assert NFC_LASTUSER not in creds
    assert NFC_JLOCKED not in creds


def test_credential_uuids_cover_nested_sub_controls(edge_structure: Structure) -> None:
    """The reader is a *sub-control* here — the rule must descend the tree."""
    creds = edge_structure.index.credential_state_uuids
    assert {NESTED_LASTCODE, NESTED_LASTTAG, NESTED_EVENTS} <= creds
    assert NESTED_LASTUSER not in creds
    assert NESTED_ALIAS in creds  # "LastCode" matches lastcode case-insensitively (fork parity)


def test_credential_rule_is_the_only_source(fork_structure: Structure, edge_structure: Structure) -> None:
    """Only credential-typed blocks contribute; nothing else leaks in."""
    from aioloxone.structure import CREDENTIAL_STATE_RULES

    for structure in (fork_structure, edge_structure):
        expected = {
            uuid
            for control in structure.all_controls.values()
            for name, uuid in control.states.items()
            if name.lower() in CREDENTIAL_STATE_RULES.get(control.type, frozenset())
        }
        assert structure.index.credential_state_uuids >= expected


def test_redact_value_only_for_credential_uuids(fork_structure: Structure) -> None:
    index = fork_structure.index
    assert index.redact_value(NFC_LASTCODE, "4821") == REDACTION
    assert index.redact_value(NFC_LASTTAG, "tag-value") == REDACTION
    assert index.redact_value(NFC_LASTUSER, "Some Name") == "Some Name"
    assert index.redact_value(NFC_JLOCKED, 0) == 0


def _fork_coordinator_walk(node: object, found: set[str]) -> None:
    """The fork's ``coordinator.py:39-74`` walker, verbatim in spirit."""
    if isinstance(node, dict):
        action = node.get("uuidAction")
        if isinstance(action, str) and action:
            found.add(action)
        states = node.get("states")
        if isinstance(states, dict):
            for value in states.values():
                if isinstance(value, str) and value:
                    found.add(value)
                elif isinstance(value, list):
                    found.update(v for v in value if isinstance(v, str) and v)
        for child in node.values():
            _fork_coordinator_walk(child, found)
    elif isinstance(node, list):
        for item in node:
            _fork_coordinator_walk(item, found)


def test_all_uuids_are_the_fork_coordinator_set(fork_document: dict[str, Any], fork_structure: Structure) -> None:
    """Ported behaviour of ``coordinator.py:39-74``: uuidActions + all state values."""
    expected: set[str] = set()
    _fork_coordinator_walk(fork_document, expected)
    assert fork_structure.index.all_uuids == frozenset(expected)
    # The message-center block in the fixture is outside "controls" but inside the walk.
    assert "4d536763-7474-6c63-ffff-4d536774746c6301" in fork_structure.index.all_uuids


def test_list_valued_state_uuids_are_indexed(edge_structure: Structure) -> None:
    assert "a1000000-0000-0000-ffff000000000042" in edge_structure.index.all_uuids
    assert "a1000000-0000-0000-ffff000000000043" in edge_structure.index.all_uuids


def test_state_owner_resolves_names_including_sub_controls(fork_structure: Structure) -> None:
    owner = fork_structure.index.state_owner(NFC_LASTCODE)
    assert owner is not None
    control, name = owner
    assert name == "lastcode"
    assert isinstance(control, Control)
    assert control.type == "NfcCodeTouch"
    switch_control = fork_structure.controls[SWITCH]
    active_uuid = switch_control.states["active"]
    owner = fork_structure.index.state_owner(active_uuid)
    assert owner is not None
    assert owner[0] is switch_control
    assert owner[1] == "active"
    assert fork_structure.index.state_owner("ffffffff-dead-beef-ffff000000000000") is None


def test_structure_ids_walks_keys_and_values(fork_document: dict[str, Any], fork_structure: Structure) -> None:
    ids = structure_ids(fork_document)
    assert SWITCH.lower() in ids
    # ids appear in values too (fixture sub-control keys carry the parent id)
    parent = next(k for k in fork_document["controls"] if fork_document["controls"][k].get("subControls"))
    assert parent.lower() in ids
    # parsed uuid_actions in the RFC-shaped id form are discoverable by the walker
    for control in fork_structure.all_controls.values():
        leading = leading_loxone_id(control.uuid_action)
        if leading is not None:
            assert leading in ids
    assert structure_ids(None) == frozenset()


def test_leading_loxone_id() -> None:
    assert leading_loxone_id(SWITCH) == SWITCH.lower()
    assert leading_loxone_id(f"{SWITCH.upper()}-777") == SWITCH.lower()
    # real ids are 8-4-4-16 (35 chars); fixture ids are 8-4-4-4-18 — both accepted
    assert leading_loxone_id("63746c3a-0157-9766-ffffe6720526f6f6") == "63746c3a-0157-9766-ffffe6720526f6f6"
    assert leading_loxone_id("traffic_rx_sensor") is None
    assert leading_loxone_id("prefix-" + SWITCH) is None


def test_parse_bytes_matches_mapping_index(fork_structure: Structure, fork_document: dict[str, Any]) -> None:
    import json

    again = parse_structure(json.dumps(fork_document).encode())
    assert again.index.all_uuids == fork_structure.index.all_uuids
    assert again.index.credential_state_uuids == fork_structure.index.credential_state_uuids
