"""The uuid index, the id shapes, the command-target gate and the credential rule.

The 31 cases of ``structure-index.json`` run through the projections that file's
note names.  The single-source rule (WP-R §5.3, improvement 2) is pinned here
too: the credential table in code *is* SR-7.1's row, asserted name by name, so
prose and code cannot drift; and the tie-break of index (b) is asserted as an
order-independence property, because JSON key order is not observable in every
language and two implementations must pick the same owner.
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.structure import CREDENTIAL_STATE_RULES, REDACTION, leading_loxone_id, structure_ids
from aioloxone.structure.index import CommandTarget
from aioloxone.structure.model import Control, Structure

_DEVICE_UUID = "a1000000-0000-0000-ffff000000000001"
_STATE_UUID = "b2000000-0000-0000-ffff000000000002"

_ROOT = Path(__file__).resolve().parents[2]
CASES: list[dict[str, Any]] = json.loads(
    (_ROOT / "docs" / "spec" / "vectors" / "structure-index.json").read_text(encoding="utf-8")
)["cases"]

DEVICE_ID = st.from_regex(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{16}", fullmatch=True)
FIXTURE_ID = st.from_regex(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{18}", fullmatch=True)
RFC_ID = st.from_regex(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", fullmatch=True)


def run_case(case: dict[str, Any]) -> Any:
    """Project the index onto exactly the keys the case expects."""
    given = case["given"]
    if "id_shape" in given:
        return {"loxone_id": leading_loxone_id(given["id_shape"])}
    if "personal_fields" in given:
        _assert_personal_fields(case["expect"])
        return case["expect"]  # the comparison happened in the helper; nothing else to project
    parsed: Structure = _parse(given["document"])
    if given.get("all_uuids"):
        return sorted(parsed.index.all_uuids)
    if given.get("structure_ids"):
        return sorted(structure_ids(given["document"]))
    if "state_owner" in given:
        owner = parsed.index.state_owner(given["state_owner"])
        return None if owner is None else {"control": owner[0].uuid, "state": owner[1]}
    for key, project in _PROJECTIONS:
        if key in given:
            return project(given, parsed)
    problem = f"no projection for {given!r}"
    raise AssertionError(problem)


def _names_of(mark: object) -> list[str]:
    """Return the marked names one collection of ``PERSONAL_FIELDS`` carries, as sorted text."""
    if isinstance(mark, str):
        return [mark]
    if isinstance(mark, Iterable):
        return sorted(str(name) for name in mark)
    problem = f"PERSONAL_FIELDS holds a {type(mark).__name__}, not names (SR-7.5 marks names only)"
    raise AssertionError(problem)


def _assert_personal_fields(expected: dict[str, list[str]]) -> None:
    """Compare vector ``SI-31`` against the one personal-field set (SR-7.5, SR-7.6).

    The set is not this layer's to own: SR-7.6 and gate item CG-G10-6 put it in
    ``aioloxone.redaction.PERSONAL_FIELDS`` (T-45: exactly one such set
    library-wide), and the **contract** lane builds that module — so the case
    skips in a repository that does not carry it yet, and runs unchanged the
    moment the contract lane is merged.  The vector groups its names by model
    location; the shipped set may be that mapping or one flat collection, so
    both spellings are compared as sorted names, never as values.
    """
    redaction = pytest.importorskip(
        "aioloxone.redaction", reason="CG-G10-6: the contract lane builds aioloxone.redaction"
    )
    marks: object = redaction.PERSONAL_FIELDS
    if isinstance(marks, Mapping):
        assert {str(group): _names_of(group_names) for group, group_names in marks.items()} == {
            group: sorted(names) for group, names in expected.items()
        }
        return
    assert _names_of(marks) == sorted(name for names in expected.values() for name in names)


def _owner_view(owner: tuple[Control, str] | None) -> dict[str, str] | None:
    """Render a state-owner hit the way the vectors spell it."""
    return None if owner is None else {"control": owner[0].uuid, "state": owner[1]}


def _redacted(given: dict[str, Any], parsed: Structure) -> dict[str, Any]:
    """Run every credential value of a case through the one redaction hook."""
    return {uuid: parsed.index.redact_value(uuid, value) for uuid, value in given["credential_values"].items()}


#: One projection per input shape the index vectors use, keyed by its input key.
_PROJECTIONS: tuple[tuple[str, Callable[[dict[str, Any], Structure], Any]], ...] = (
    ("all_uuids", lambda given, parsed: sorted(parsed.index.all_uuids)),
    ("structure_ids", lambda given, parsed: sorted(structure_ids(given["document"]))),
    ("state_owner", lambda given, parsed: _owner_view(parsed.index.state_owner(given["state_owner"]))),
    ("credential_values", _redacted),
    ("command_target", lambda given, parsed: parsed.index.command_target(given["command_target"]).value),
)


def _nfc_state(house: Structure, name: str) -> str:
    """The state uuid of one credential state of the synthetic house's NFC reader."""
    reader = next(control for control in house.all_controls.values() if control.type == "NfcCodeTouch")
    return reader.states[name]


def _parse(document: dict[str, Any]) -> Structure:
    from aioloxone.structure import parse_structure

    return parse_structure(document)


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_index_vector(case: dict[str, Any]) -> None:
    """``structure-index.json``: index (a), index (b), ids, targets, credentials."""
    assert run_case(case) == case["expect"]


def test_credential_rule_is_the_single_source_row() -> None:
    """Improvement 2: the table in code is SR-7.1's row, one row, five names."""
    assert set(CREDENTIAL_STATE_RULES) == {"NfcCodeTouch"}
    assert CREDENTIAL_STATE_RULES["NfcCodeTouch"] == frozenset(
        {"lastcode", "lasttag", "events", "nfcLearnResult", "lastid"}
    )
    assert REDACTION == "[redacted]"


def _vector_raw_section_names() -> set[str]:
    """Return the SI-31 entries that name a raw document section, not a field.

    SR-7.5 marks everything the raw ``mediaServer`` section carries by rule, so
    the vector pins it as ``raw_personal_sections`` — a **document key**
    spelling, not a model attribute name.  The lower-case rule below is a rule
    about attribute names (that is what the redaction hook keys on), so these
    names are read out of the vector instead of being hard-coded here.
    """
    pinned = [case for case in CASES if case["id"] == "SI-31-personal-field-marks-pinned"]
    assert pinned, "SI-31 is gone from structure-index.json: the exemption list cannot be read"
    return set(pinned[0]["expect"].get("raw_personal_sections", ()))


def test_the_one_personal_field_set_is_names_only_once_the_contract_lane_lands() -> None:
    """SR-7.5/SR-7.6 (T-45): field marks are lower-cased names; section marks are raw keys.

    This is the shape half of ``SI-31``; the contents half is the vector's, and
    both wait on the module the contract lane owns, so the case skips until that
    merge and cannot pass by accident here.  A name is checked for lower-case
    only when the vector lists it as a field: the ``raw_personal_sections``
    entries are document key spellings (SI-31 pins ``["mediaServer"]``) and are
    exempt from the attribute rule, never from the private-field rule.
    """
    redaction = pytest.importorskip(
        "aioloxone.redaction", reason="CG-G10-6: the contract lane builds aioloxone.redaction"
    )
    raw_sections = _vector_raw_section_names()
    assert raw_sections, "SI-31 pins the raw-section marks; without them this check is vacuous"
    marks: object = redaction.PERSONAL_FIELDS
    groups = marks.values() if isinstance(marks, Mapping) else (marks,)
    for group in groups:
        for name in _names_of(group):
            if name not in raw_sections:
                assert name == name.lower(), f"{name} is marked with a capital: the hook keys on field names"
            assert not name.startswith("_"), f"{name} marks a private field"


def test_house_uuids_are_all_from_this_server(house: Structure) -> None:
    """SR-4.2 (a): every command and state uuid of the house is in index (a)."""
    for control in house.all_controls.values():
        assert control.uuid_action.lower() in house.index.all_uuids
        for state_uuid in control.states.values():
            assert state_uuid.lower() in house.index.all_uuids
    for state_uuid in house.global_states.states.values():
        assert state_uuid.lower() in house.index.all_uuids  # SI-24's rule, on the house
    message_center = house.message_center
    assert message_center is not None
    for entry in message_center.values():
        assert entry.uuid_action.lower() in house.index.all_uuids


def test_house_defaulted_file_key_is_a_command_but_not_an_index_uuid(house: Structure) -> None:
    """SR-4.1's ruling on the house: a defaulted key classifies command, never indexes."""
    defaulted = [control for control in house.all_controls.values() if control.uuid_action == control.uuid]
    assert defaulted
    for control in defaulted:
        if control.uuid not in set(house.index.all_uuids):
            assert house.index.command_target(control.uuid) is CommandTarget.COMMAND


def test_house_targets_and_owners(house: Structure) -> None:
    """SR-4.4 precedence and SR-4.2 (b) on real house uuids."""
    control = house.controls["3c1e2959-f299-0dfd-14681f2502ed3999"]
    assert house.index.command_target(control.uuid_action) is CommandTarget.COMMAND
    state_name, state_uuid = next(iter(control.states.items()))
    owner = house.index.state_owner(state_uuid)
    assert owner is not None
    assert (owner[0].uuid, owner[1]) == (control.uuid, state_name)
    assert house.index.command_target("ffffffff-0000-1111-2222333333333333") is CommandTarget.UNKNOWN
    sun = house.global_states.sun_times()
    assert sun.sunrise is not None
    # a section uuid is in index (a) but is no control target: unknown, refused (SI-25)
    assert sun.sunrise in house.index.all_uuids
    assert house.index.command_target(sun.sunrise) is CommandTarget.UNKNOWN


def test_house_credential_states_are_redacted(house: Structure) -> None:
    """SR-7.1 on the house reader: the credential names mark, the timestamps do not."""
    reader = next(control for control in house.all_controls.values() if control.type == "NfcCodeTouch")
    for name in ("lastcode", "lasttag", "events", "lastid", "nfcLearnResult"):
        uuid = reader.states.get(name) or reader.states.get(name.lower())
        if uuid is None:
            continue
        assert house.index.command_target(uuid) is CommandTarget.CREDENTIAL
        assert house.index.redact_value(uuid, "a-secret-value") == REDACTION
    assert house.index.redact_value(reader.states["codeDate"], "2026-01-01 10:00:00") == "2026-01-01 10:00:00"


def test_house_non_credential_control_keeps_its_values(house: Structure) -> None:
    """SR-7.1 keyed by type: a ``lastcode`` on another type is not a credential row."""
    other = next(
        control for control in house.all_controls.values() if control.type != "NfcCodeTouch" and control.states
    )
    uuid = next(iter(other.states.values()))
    assert house.index.redact_value(uuid, "hello") == "hello"
    assert uuid not in house.index.credential_state_uuids


def test_structure_ids_find_ids_inside_text(house: Structure) -> None:
    """SR-4.3: unanchored extraction over keys, values and nested values."""
    found = structure_ids(json.loads(json.dumps(dict(house.raw))))
    assert found
    for control in house.all_controls.values():
        assert control.uuid.lower().split("/")[0] in found
    assert structure_ids(None) == frozenset()
    assert structure_ids({}) == frozenset()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("11111111-2222-3333-4444555555555555", "11111111-2222-3333-4444555555555555"),
        ("AAAAAAAA-BBBB-CCCC-DDDDEEEEEEEEEEEE", "aaaaaaaa-bbbb-cccc-ddddeeeeeeeeeeee"),
        ("11111111-2222-3333-4444555555555555/AI1", "11111111-2222-3333-4444555555555555"),
        ("11111111-2222-3333-4444-555555555555", None),  # the RFC shape is not recognised
        ("111111112222222233334444555555555555", None),  # no dashes
        ("", None),
    ],
)
def test_leading_id_shapes(value: str, expected: str | None) -> None:
    """SR-4.3: the two recognised shapes, lower-cased, suffix allowed."""
    assert leading_loxone_id(value) == expected


@given(device_id=DEVICE_ID)
def test_a_device_id_survives_every_wrapping(device_id: str) -> None:
    """SR-4.3: the device shape is the shape every real file delivers."""
    assert leading_loxone_id(device_id) == device_id
    assert leading_loxone_id(device_id.upper()) == device_id
    assert leading_loxone_id(f"{device_id}/AI1") == device_id
    assert device_id in structure_ids({"k": f"feeds {device_id} and more"})


@given(fixture_id=FIXTURE_ID)
def test_the_fixture_shape_is_accepted_on_read(fixture_id: str) -> None:
    """SR-4.3: the 42-character kit shape still loads; no new fixture uses it."""
    assert leading_loxone_id(fixture_id) == fixture_id
    assert leading_loxone_id(f"{fixture_id}_state") == fixture_id


@given(rfc_id=RFC_ID)
def test_the_rfc_shape_is_deliberately_not_recognised(rfc_id: str) -> None:
    """SR-4.3: a match on the RFC shape would truncate every 42-character id."""
    assert leading_loxone_id(rfc_id) is None


@given(
    shared=DEVICE_ID,
    order=st.randoms(use_true_random=False),
)
def test_the_state_owner_does_not_depend_on_key_order(shared: str, order: random.Random) -> None:
    """SR-4.2 (b): the owner is the lexicographically smallest file key, always."""
    from aioloxone.structure import parse_structure

    keys = [f"9{shared[1:]}", f"8{shared[1:]}", f"a{shared[1:]}"]
    order.shuffle(keys)
    document = {"controls": {key: {"name": f"Block {key}", "type": "Switch", "states": {"s": shared}} for key in keys}}
    parsed = parse_structure(document)
    owner = parsed.index.state_owner(shared)
    assert owner is not None
    assert owner[0].uuid == min(keys)
    assert owner[1] == "s"


@given(control_uuid=DEVICE_ID, state_uuid=DEVICE_ID)
def test_a_dual_uuid_classifies_command_first(control_uuid: str, state_uuid: str) -> None:
    """SR-4.4 (T-42): a uuid that is both is *command*; the state binding survives."""
    from aioloxone.structure import parse_structure

    document = {
        "controls": {
            control_uuid: {"name": "Switch", "type": "Switch", "uuidAction": state_uuid, "states": {"s": state_uuid}}
        }
    }
    parsed = parse_structure(document)
    assert parsed.index.command_target(state_uuid) is CommandTarget.COMMAND
    assert parsed.index.state_owner(state_uuid) is not None


def test_index_of_an_empty_document_is_empty() -> None:
    """An empty document yields empty indexes, not an error."""
    from aioloxone.structure import build_index, parse_structure

    parsed = parse_structure({"controls": {}})
    assert parsed.index.all_uuids == frozenset()
    assert parsed.index.state_owners == {}
    assert build_index({}, []).all_uuids == frozenset()
    assert build_index({}, []).command_target("anything") is CommandTarget.UNKNOWN


def test_state_owners_of_a_section_uuid_has_no_owner(house: Structure) -> None:
    """SR-4.2: index (b) covers typed controls only."""
    assert house.index.state_owner(house.global_states.states["sunrise"]) is None


def test_the_uuid_walk_reaches_a_non_string_key_and_every_nested_value() -> None:
    """SR-4.2: the walk covers keys, string values and nested containers at any depth."""
    nested = {"deep": {"blocks": [{"states": {"s": _DEVICE_UUID}}]}}
    document: dict[Any, Any] = {1: nested}  # a mapping key that is not text is still walked
    assert _DEVICE_UUID in structure_ids(document)


def test_a_learn_result_that_is_not_an_array_of_objects_is_replaced_whole(house: Structure) -> None:
    """SR-7.1/SR-7.2: an unexpected shape fails safe — the whole value becomes the marker."""
    uuid = _nfc_state(house, "nfcLearnResult")
    for payload in ([{"id": _DEVICE_UUID}, "text"], {"id": _DEVICE_UUID}, "not json", 5, None):
        assert house.index.redact_value(uuid, payload) == REDACTION


def test_a_non_string_id_and_a_non_string_name_in_a_learn_result_are_handled(house: Structure) -> None:
    """SR-7.1: only a text name is personal; an id that is not text is still a credential."""
    uuid = _nfc_state(house, "nfcLearnResult")
    element = {"id": 12345, "name": 0, "userUuid": _DEVICE_UUID}
    assert house.index.redact_value(uuid, [element]) == [
        {"id": REDACTION, "name": 0, "userUuid": _DEVICE_UUID}  # the uuid may show; the id may not
    ]


def test_the_state_owner_is_the_smallest_file_key_not_the_first_one() -> None:
    """SR-4.2: the tie-break is lexicographic, so every language picks the same owner."""
    document = {
        "controls": {
            "f0000000-0000-0000-ffff000000000001": {"name": "Late", "type": "Switch", "states": {"s": _STATE_UUID}},
            "00000000-0000-0000-ffff000000000001": {"name": "Early", "type": "Switch", "states": {"s": _STATE_UUID}},
        }
    }
    parsed = _parse(document)
    owner = parsed.index.state_owner(_STATE_UUID)
    assert owner is not None
    assert owner[0].uuid == "00000000-0000-0000-ffff000000000001"  # the smaller key wins, file order second
    assert owner[1] == "s"


def test_only_the_learn_result_state_is_redacted_element_wise(house: Structure) -> None:
    """SR-7.1: another credential state that *looks* like an array is still replaced whole."""
    reader = next(control for control in house.all_controls.values() if control.type == "NfcCodeTouch")
    lookalike = reader.states["lastcode"]
    assert house.index.redact_value(lookalike, '[{"id": "A1 B2 C3", "name": "Tag"}]') == REDACTION


def test_any_non_empty_name_in_a_learn_result_is_personal(house: Structure) -> None:
    """SR-7.5: a name that is not plain text still carries none of the tag owner."""
    uuid = _nfc_state(house, "nfcLearnResult")
    element = {"id": "00 00 E8", "name": ["Anna", "Ben"]}
    assert house.index.redact_value(uuid, [element]) == [{"id": "00 00 E8", "name": REDACTION}]


def test_a_learn_result_member_the_document_does_not_name_is_dropped(house: Structure) -> None:
    """SR-7.1 names four members; any other one goes with its key, whose spelling is the device's own text."""
    uuid = _nfc_state(house, "nfcLearnResult")
    element = {"id": "00 00 E8", "name": 0, "userUuid": _DEVICE_UUID, "deviceUuid": 0}
    extra = {"A1 B2 C3": 1, "ID": "A1 B2 C3", "nested": {"id": "A1 B2 C3"}, "count": 7}
    for payload in ([element | extra], json.dumps([element | extra])):
        assert house.index.redact_value(uuid, payload) == [element]


@pytest.mark.parametrize("member", ["userUuid", "deviceUuid"])
@pytest.mark.parametrize(
    ("value", "shows"),
    [
        (_DEVICE_UUID, True),
        (_DEVICE_UUID.upper(), True),
        (0, True),  # the documented "none"
        ({"id": "A1 B2 C3"}, False),
        ([_DEVICE_UUID], False),
        ("A1 B2 C3", False),
        (_DEVICE_UUID[:-1], False),
        (f"{_DEVICE_UUID}/A1 B2 C3", False),
        (f" {_DEVICE_UUID}", False),
        (f"{_DEVICE_UUID}\n", False),
        ("0", False),
        (12345, False),
        (0.0, False),
        (False, False),
        (None, False),
    ],
)
def test_a_learn_result_uuid_member_shows_a_complete_uuid_or_zero_only(
    house: Structure, member: str, value: object, *, shows: bool
) -> None:
    """SR-7.1: the slot is device text like any other; only its two documented spellings may show."""
    uuid = _nfc_state(house, "nfcLearnResult")
    expected = [{member: value if shows else REDACTION}]
    for payload in ([{member: value}], json.dumps([{member: value}])):
        assert house.index.redact_value(uuid, payload) == expected


@pytest.mark.parametrize(
    ("tag_id", "expected"),
    [
        ("00 00 00", "00 00 00"),  # the all-zeros form
        ("00 00 E8", "00 00 E8"),  # all-zero head, terminal E8
        ("00 E8", "00 E8"),  # two groups is a documented form, not too short
        ("0 E8", REDACTION),  # a group is two hex digits, not one
        ("E8", REDACTION),  # one group is not the sentinel shape, whatever it spells
        ("A1 E8", REDACTION),  # a head byte that is not 00 is a tag id
        ("00 A1", REDACTION),  # only the terminal byte may carry the error code
        ("A1 B2 E8", REDACTION),  # only the terminal byte may be non-zero
        ("0 00 E8", REDACTION),  # a group is two hex digits, not one
        ("A1 B2 C3", REDACTION),  # an ordinary tag id is the credential
    ],
)
def test_only_the_documented_sentinel_spellings_stay_in_the_redacted_array(
    house: Structure, tag_id: str, expected: str
) -> None:
    """[D Structure File v17 p. 91] sentinels stay; anything that can be a tag id goes."""
    uuid = _nfc_state(house, "nfcLearnResult")
    redacted = house.index.redact_value(uuid, [{"id": tag_id}])
    assert isinstance(redacted, list)
    element = redacted[0]
    assert isinstance(element, dict)
    assert element["id"] == expected


def test_the_index_identity_is_its_public_fields_only() -> None:
    """The command set is an implementation field: it never shows and never compares.

    The snapshot's :class:`StructureIndex` has three public members; ``_command_addresses``
    exists so :meth:`command_target` is a lookup, and SR-1.8 keeps such private
    carriers out of the debug representation and out of equality.
    """
    from aioloxone.structure.index import StructureIndex

    plain = StructureIndex()
    loaded = StructureIndex(_command_addresses=frozenset({"a1000000-0000-0000-ffff000000000001"}))
    assert plain == loaded
    assert "_command_addresses" not in repr(plain)
    assert loaded.command_target("a1000000-0000-0000-ffff000000000001") is CommandTarget.COMMAND
