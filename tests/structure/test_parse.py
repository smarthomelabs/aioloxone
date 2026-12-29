"""The parse contract, the section models and control typing (§1, §3, §4).

Every case of ``structure-parse.json`` runs through the projection that file's
note names, then the shipped structure fixtures and the synthetic house pin the
same model on a document with every section present.  The tolerance rules are
the point of the property tests: an undocumented key, a wrong-typed field or a
section of the wrong shape must never reach a consumer as an exception
(SR-1.3, SR-1.4), and the input mapping must come back unchanged (SR-1.5).
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.errors import LoxoneUnsupportedError
from aioloxone.structure import parse_structure
from aioloxone.structure.model import Control, Structure
from aioloxone.structure.parse import check_and_decode_if_needed, clean_up_control

_ROOT = Path(__file__).resolve().parents[2]
CASES: list[dict[str, Any]] = json.loads(
    (_ROOT / "docs" / "spec" / "vectors" / "structure-parse.json").read_text(encoding="utf-8")
)["cases"]

#: The JSON keys a vector may ask to see, mapped onto the model view.
_MS_FIELDS = frozenset({"generation", "temp_unit", "square_measure", "serial_nr", "current_user"})


#: The vector's ``given`` forms, each mapped onto the input shape it names.
def document_of(given: Mapping[str, Any]) -> Any:
    if "document" in given:
        return given["document"]
    if "text" in given:
        return given["text"]
    if "bytes" in given:
        return bytes.fromhex(given["bytes"])
    problem = f"no input shape in {given!r}"
    raise AssertionError(problem)


def control_view(control: Control, wanted: Mapping[str, Any]) -> dict[str, Any]:
    """Project one control onto the keys a vector lists (partial projection).

    The candidate set is the projection table of ``structure-parse.json``:
    ``command_address`` is ``Control.uuid_action`` (the effective address, file
    key included when defaulted), ``secured`` is ``Control.is_secured``, and
    ``rating`` is the *internal* ``defaultRating`` view SR-4.1 keeps private —
    an unknown key here is a harness gap, so it raises rather than passing.
    """
    available = {
        "name": control.name,
        "type": control.type,
        "room": None if control.room is None else {"uuid": control.room.uuid, "name": control.room.name},
        "category": None
        if control.category is None
        else {"uuid": control.category.uuid, "name": control.category.name},
        "rating": control._rating,  # noqa: SLF001 - SR-4.1 keeps the parsed rating private until the owner rules
        "command_address": control.uuid_action,
        "visualised": control.visualised,
        "is_secured": control.is_secured,
        "secured": control.is_secured,
        "lockable": control.lockable,
        "states": dict(control.states),
        "sub_controls": [{"uuid": sub.uuid, "parent": sub.parent} for sub in control.sub_controls],
    }
    return {key: available[key] for key in wanted}


def ms_view(ms_info: Any, wanted: Mapping[str, Any]) -> dict[str, Any]:
    """Project ``msInfo`` onto the keys a vector lists."""
    user = ms_info.current_user
    got = {
        "generation": ms_info.generation.value,
        "temp_unit": ms_info.temp_unit.name.lower(),
        "square_measure": ms_info.square_measure,
        "serial_nr": ms_info.serial_nr,
        "current_user": None
        if user is None
        else {
            "uuid": user.uuid,
            "name": user.name,
            "is_admin": user.is_admin,
            "change_password": user.change_password,
            "user_rights": list(user.user_rights) if isinstance(user.user_rights, tuple) else user.user_rights,
        },
    }
    return {key: got[key] for key in wanted if key in _MS_FIELDS}


def run_case(case: dict[str, Any]) -> Any:
    """Project a parse of the case's document onto exactly the keys it expects."""
    given, expect = case["given"], case["expect"]
    if "error" in expect:
        with pytest.raises(LoxoneUnsupportedError):
            parse_structure(document_of(given))
        return {"error": "unsupported-document"}
    parsed = parse_structure(document_of(given))
    got: dict[str, Any] = {}
    if "last_modified" in expect:
        got["last_modified"] = parsed.last_modified
    if "ms_info" in expect:
        got["ms_info"] = ms_view(parsed.ms_info, expect["ms_info"])
    if "controls" in expect:
        got["controls"] = {
            key: control_view(parsed.controls[key], wanted) for key, wanted in expect["controls"].items()
        }
    if "all_control_keys" in expect:
        got["all_control_keys"] = sorted(parsed.all_controls)
    if "all_controls" in expect:
        got["all_controls"] = {
            key: control_view(parsed.all_controls[key], wanted) for key, wanted in expect["all_controls"].items()
        }
    if "operating_modes" in expect:
        got["operating_modes"] = {str(key): value for key, value in parsed.operating_modes.items()}
    return got


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_parse_vector(case: dict[str, Any]) -> None:
    """``structure-parse.json``: the tolerant parse, section by section."""
    assert run_case(case) == case["expect"]


def test_the_three_input_shapes_agree(house_document: dict[str, Any]) -> None:
    """SR-1: bytes, text and an already-loaded object give one model."""
    text = json.dumps(house_document, ensure_ascii=False)
    from_text = parse_structure(text)
    from_bytes = parse_structure(text.encode("utf-8"))
    from_object = parse_structure(house_document)
    assert from_text.last_modified == from_bytes.last_modified == from_object.last_modified
    assert sorted(from_text.all_controls) == sorted(from_bytes.all_controls) == sorted(from_object.all_controls)
    assert from_text.to_jsonable() == from_object.to_jsonable()


@pytest.mark.parametrize("leading", [b"\xef\xbb\xbf", "\ufeff"])
def test_a_leading_bom_parses_like_any_other_document(leading: Any) -> None:
    """SR-1.11 [policy]: the byte BOM goes before the decode, the text one before the parse."""
    body = '{"lastModified": "m1", "controls": {}}'
    document = leading + (body.encode() if isinstance(leading, bytes) else body)
    assert parse_structure(document).last_modified == "m1"


def test_non_utf8_bytes_fall_back_to_latin_one() -> None:
    """SR-1.10 [policy]: the fallback cannot fail, so decoding itself never raises."""
    raw = (
        '{"lastModified": "m1", "controls": {"a1000000-0000-0000-ffff000000000001": '
        '{"name": "Caf\u00e9", "type": "Switch"}}}'
    )
    parsed = parse_structure(raw.encode("latin-1"))
    assert parsed.controls["a1000000-0000-0000-ffff000000000001"].name == "Café"


def test_decode_helper_returns_text_unchanged_apart_from_the_bom() -> None:
    """``check_and_decode_if_needed`` is the decode rule, in one place."""
    assert check_and_decode_if_needed("plain") == "plain"
    assert check_and_decode_if_needed(b"plain") == "plain"
    assert check_and_decode_if_needed(b"\xef\xbb\xbfplain") == "plain"
    assert check_and_decode_if_needed("\ufeffplain") == "plain"
    assert check_and_decode_if_needed(b"caf\xe9") == "café"


def test_clean_up_control_decodes_and_trims_only() -> None:
    """The name is snapshot-bound; no rule of the spec orders more than this."""
    assert clean_up_control(b"  data/LoxAPP3.json\r\n") == "data/LoxAPP3.json"
    assert clean_up_control("\ufeff jdev/js ") == "jdev/js"


@pytest.mark.parametrize(
    "document",
    [
        "[1, 2, 3]",
        '"text"',
        "42",
        "null",
        "{not json",
        "",
        b"[1]",
        b"\x00\x01\x02{",
    ],
    ids=["json-array", "json-string", "json-number", "json-null", "garbage", "empty", "bytes-array", "bytes-junk"],
)
def test_a_document_that_is_not_an_object_is_the_one_fatal_case(document: Any) -> None:
    """SR-1.4: unsupported-document, naming the structure file as the feature."""
    with pytest.raises(LoxoneUnsupportedError) as raised:
        parse_structure(document)
    assert "structure file" in str(raised.value)
    assert raised.value.reason == "structure file"


def test_nesting_deeper_than_the_parser_holds_is_the_typed_error() -> None:
    """Review m20: a RecursionError from the JSON parse is not the library's answer.

    Depth is past the point the C scanner survives on the floor interpreter;
    the transport treats ``LoxoneError`` as a rejected document and keeps the
    pass (session.py ``_parse_matching``), where a ``RecursionError`` would
    read as a library defect.
    """
    with pytest.raises(LoxoneUnsupportedError) as raised:
        parse_structure("[" * 1_000_000 + "]" * 1_000_000)
    assert raised.value.reason == "structure file"
    assert "nesting" in str(raised.value)


@pytest.mark.parametrize("value", [10**400, float("nan"), float("inf")])
def test_an_unreadable_ms_info_number_is_absent(value: object) -> None:
    """[P] Numeric conversion validates type, finiteness and float range before conversion."""
    parsed = parse_structure({"msInfo": {"altitude": value}})
    assert parsed.ms_info is not None
    assert parsed.ms_info.altitude is None


def test_a_deep_already_decoded_structure_is_the_typed_error() -> None:
    """[P] One depth policy covers mappings as well as JSON text."""
    document: dict[str, Any] = {}
    current = document
    for _ in range(2_000):
        current["nested"] = {}
        current = current["nested"]
    with pytest.raises(LoxoneUnsupportedError) as raised:
        parse_structure(document)
    assert raised.value.reason == "structure file"
    assert "nesting" in str(raised.value)


def test_a_control_key_that_is_not_text_is_skipped() -> None:
    """SR-1.4: a malformed entry is skipped; its text-keyed neighbours survive."""
    parsed = parse_structure(
        {"controls": {7: {"name": "x", "type": "Switch"}, "switch": {"name": "y", "type": "Switch"}}}
    )
    assert set(parsed.all_controls) == {"switch"}


def test_the_input_object_is_never_mutated(house_document: dict[str, Any]) -> None:
    """SR-1.5: the parse is pure — the caller's document comes back unchanged."""
    before = copy.deepcopy(house_document)
    parse_structure(house_document)
    assert house_document == before


def test_every_exposed_mapping_is_read_only(house: Structure) -> None:
    """SR-1.5: no consumer writes through the model."""
    for mapping in (
        house.raw,
        house.controls,
        house.all_controls,
        house.rooms,
        house.categories,
        house.operating_modes,
    ):
        with pytest.raises(TypeError):
            mapping["nope"] = 1  # type: ignore[index]
    control = next(iter(house.all_controls.values()))
    for mapping in (control.states, control.details, control.raw):
        with pytest.raises(TypeError):
            mapping["nope"] = 1  # type: ignore[index]


def test_house_sections_are_typed(house: Structure) -> None:
    """§3 on the wave-0 house: the typed view exists, the raw sections stay raw."""
    assert house.ms_info.generation.value == "Miniserver (Gen 2)"
    assert house.ms_info.sort_by_rating is False
    ms_info = _raw_section(house.raw, "msInfo")  # SR-1.9: the real spelling is read first
    assert house.ms_info.square_measure == ms_info["squareMeasure"]
    assert house.rooms
    assert all(room.name for room in house.rooms.values())
    assert house.categories
    assert all(category.name for category in house.categories.values())
    assert set(house.operating_modes) == {-6, -1, 0, 1, 2, 3}
    assert house.message_center is not None
    assert len(house.message_center) == 1
    assert house.weather_server is not None
    assert house.weather_server.formats["temperature"] == "%.1f°"
    assert "weatherFieldTypes" in _raw_section(house.raw, "weatherServer")  # SR-3.6: shape stays raw


def _raw_section(raw: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    """Return one raw document section, narrowing the JSON union for the checker."""
    section = raw[key]
    assert isinstance(section, Mapping)
    return section


def test_house_marker_and_current_user(house: Structure) -> None:
    """SR-1.9 and SR-3.1: the marker is a string and the delivered rights value survives."""
    assert isinstance(house.last_modified, str)
    assert house.last_modified
    user = house.ms_info.current_user
    assert user is not None
    assert user.user_rights == 2147483647  # the delivered integer, undecoded (LC-R.2b-7)
    assert user.is_admin is True


def test_house_sub_controls_keep_both_file_shapes(house: Structure) -> None:
    """SR-4.5: nested ``subControls`` and flat ``<parent>/<suffix>`` siblings merge."""
    parent_uuid = "da1ef7db-0f74-a786-1b516938b99468e4"
    parent = house.controls[parent_uuid]
    identities = [sub.uuid for sub in parent.sub_controls]
    assert f"{parent_uuid}/AI1" in identities  # nested, verbatim key
    assert f"{parent_uuid}/AI2" in identities  # the flat sibling joined the parent
    assert all(sub.parent == parent_uuid for sub in parent.sub_controls)
    assert len(house.all_controls) > len(house.controls)
    for sub in parent.sub_controls:
        assert house.all_controls[sub.uuid] is sub
        assert sub.room is None  # sub-controls inherit nothing
        assert sub.category is None


def test_house_control_flags_and_statistic(house: Structure) -> None:
    """SR-4.1: the flags come from the entry and its ``details``; §5.6 types the block."""
    noted = house.controls["3c1e2959-f299-0dfd-14681f2502ed3999"]
    assert noted.has_control_notes is True
    assert noted.lockable is False
    assert noted.states
    assert all(isinstance(uuid, str) for uuid in noted.states.values())
    meter = next(control for control in house.all_controls.values() if control.statistic is not None)
    statistic = meter.statistic
    assert statistic is not None
    assert [output.uuid for output in statistic.outputs]
    assert statistic.frequency == 0  # SR-5.6: the code is delivered raw


def test_house_sun_times_are_uuids_only(house: Structure) -> None:
    """SR-3.3: the two sunrise/sunset uuids, and no conversion of their values."""
    sun = house.global_states.sun_times()
    assert sun.sunrise == house.global_states.states["sunrise"]
    assert sun.sunset == house.global_states.states["sunset"]
    assert "hasInternet" in house.global_states.states  # SR-1.3: undocumented names pass through


def test_sections_fixture_types_every_section(structure_fixture: Any) -> None:
    """SR-3.4 to SR-3.8 on the shipped ``sections`` fixture."""
    document = structure_fixture("sections")
    parsed = parse_structure(document)
    assert parsed.ms_info.serial_nr == document["msInfo"]["serialNr"]
    assert parsed.operating_modes == {-1: "Always off", 0: "Public Holiday", 1: "Holiday"}
    assert parsed.weather_server is not None
    assert set(parsed.weather_server.states) >= {"actual", "forecast"}
    assert parsed.message_center is not None
    for key, entry in parsed.message_center.items():
        expected = document["messageCenter"][key]
        assert entry.uuid_action == expected.get("uuidAction", key)  # SR-3.7: uuidAction, else the key
        assert "changed" in entry.states  # the one documented member of that states map


def test_minimal_fixture_reads_the_capital_marker_and_rights_list(structure_fixture: Any) -> None:
    """SR-1.9's defensive spelling and SR-3.1's documented list shape."""
    document = structure_fixture("minimal")
    parsed = parse_structure(document)
    assert parsed.last_modified == document["LastModified"]
    user = parsed.ms_info.current_user
    assert user is not None
    assert user.user_rights == ("visualisation", "config")


def test_edge_fixture_falls_back_per_field(structure_fixture: Any) -> None:
    """SR-1.4: a wrong-typed field takes its default, and the rest still parses."""
    document = structure_fixture("edge-cases")
    parsed = parse_structure(document)
    assert parsed.ms_info.generation.value == "Miniserver Compact"
    assert parsed.ms_info.latitude == 48.2
    assert parsed.rooms
    assert next(iter(parsed.rooms.values())).image is not None
    assert parsed.categories
    assert next(iter(parsed.categories.values())).color_shade == 2


def test_flat_subcontrols_fixture_completes_bare_keys(structure_fixture: Any) -> None:
    """SR-4.5 on the fixture built for it: bare keys complete against ``uuidAction``."""
    document = structure_fixture("flat-subcontrols")
    parsed = parse_structure(document)
    parent_uuid, entry = next(iter(document["controls"].items()))
    prefix = entry["uuidAction"]
    for key in entry["subControls"]:
        identity = key if "/" in key else f"{prefix}/{key}"
        assert identity in parsed.all_controls
        assert parsed.all_controls[identity].parent == parent_uuid


def test_statistic_block_reads_both_documented_output_spellings() -> None:
    """SR-5.6: the member list is documented, the container spelling is not [I]."""
    for container in ("output", "outputs"):
        document = {
            "controls": {
                "a1000000-0000-0000-ffff000000000001": {
                    "name": "Meter",
                    "type": "Meter",
                    "statistic": {
                        "frequency": 1,
                        container: [{"id": 0, "name": "Power", "format": "%.3fkW", "visuType": 1}],
                    },
                }
            }
        }
        control = parse_structure(document).controls["a1000000-0000-0000-ffff000000000001"]
        assert control.statistic is not None
        assert control.statistic.frequency == 1
        assert control.statistic.outputs[0].format == "%.3fkW"
        assert control.statistic.outputs[0].visu_type == 1


def test_statistic_block_of_the_wrong_shape_is_no_block() -> None:
    """SR-1.4: a malformed block is skipped, not fatal."""
    document = {"controls": {"a1000000-0000-0000-ffff000000000001": {"name": "X", "type": "Meter", "statistic": 7}}}
    assert parse_structure(document).controls["a1000000-0000-0000-ffff000000000001"].statistic is None


def test_empty_type_is_not_visualised_and_unknown_type_is(house: Structure) -> None:
    """SR-3.9: ``visualised`` is exactly "the type string is not empty" [D v17 p. 15]."""
    hidden = parse_structure({"controls": {"a1000000-0000-0000-ffff000000000001": {"name": "X", "type": ""}}})
    control = hidden.controls["a1000000-0000-0000-ffff000000000001"]
    assert control.visualised is False
    assert control.type == ""
    assert all(parent.visualised is True for parent in house.controls.values())


@given(
    document=st.fixed_dictionaries(
        {
            "lastModified": st.one_of(st.none(), st.text(max_size=8), st.integers()),
            "msInfo": st.one_of(
                st.dictionaries(st.text(max_size=8), st.integers() | st.text(max_size=4), max_size=4), st.integers()
            ),
            "controls": st.one_of(
                st.dictionaries(
                    st.text(max_size=12),
                    st.one_of(
                        st.fixed_dictionaries(
                            {
                                "name": st.one_of(st.text(max_size=6), st.integers()),
                                "type": st.one_of(st.text(max_size=6), st.booleans()),
                                "states": st.dictionaries(
                                    st.text(max_size=4), st.text(max_size=8) | st.integers(), max_size=3
                                ),
                            }
                        ),
                        st.text(max_size=4),
                    ),
                    max_size=3,
                ),
                st.text(max_size=4),
            ),
        }
    )
)
def test_any_shape_of_document_parses_or_is_the_one_fatal_error(document: dict[str, Any]) -> None:
    """SR-1.3/SR-1.4 as a property: no input reaches a consumer as an unexpected error."""
    parsed = parse_structure(copy.deepcopy(document))
    assert isinstance(parsed, Structure)
    assert parsed.last_modified == (document["lastModified"] if isinstance(document["lastModified"], str) else "")
    assert isinstance(parsed.controls, Mapping)


@given(
    document=st.fixed_dictionaries(
        {"controls": st.dictionaries(st.text(max_size=10), st.fixed_dictionaries({}), max_size=3)}
    )
)
def test_parsing_the_same_document_twice_gives_the_same_view(document: dict[str, Any]) -> None:
    """SR-1.7: the typed data is complete at parse time, so a second parse is identical."""
    assert parse_structure(document).to_jsonable() == parse_structure(document).to_jsonable()


@pytest.mark.parametrize("rights", [True, 1.5, object()])
def test_user_rights_that_are_neither_an_integer_nor_a_list_are_empty(rights: object) -> None:
    """CG-G10-12 interim: an integer is kept whole, a list is filtered, anything else is empty."""
    parsed = parse_structure({"msInfo": {"currentUser": {"uuid": "u", "userRights": rights}}})
    assert parsed.ms_info.current_user is not None
    assert parsed.ms_info.current_user.user_rights == ()


def test_sections_that_hold_entries_that_are_not_objects_are_skipped_entry_by_entry() -> None:
    """SR-1.3/SR-1.4: one unusable entry skips that entry, never the whole parse."""
    parsed = parse_structure(
        {"rooms": {"r1": "not an object"}, "cats": {"c1": 5}, "messageCenter": {"m1": "x", "m2": {"name": "Ok"}}}
    )
    assert parsed.rooms == {}
    assert parsed.categories == {}
    assert parsed.message_center is not None
    assert tuple(parsed.message_center) == ("m2",)  # the usable block still lands


def test_operating_mode_keys_that_are_not_canonical_integers_are_skipped() -> None:
    """SR-3.5: the key is the id, so a key that does not spell one id has no entry."""
    parsed = parse_structure(
        {
            "operatingModes": {
                "007": "leading zeros",
                "1" * 40: "absurdly long",
                1: "a key that is not text",
                "2": "Ok",
            }
        }
    )
    assert dict(parsed.operating_modes) == {2: "Ok"}


def test_sub_controls_that_are_not_objects_or_carry_an_empty_key_are_dropped() -> None:
    """SR-4.2: an entry that cannot be a control is not a control; the parent still parses."""
    parsed = parse_structure(
        {
            "controls": {
                "a1000000-0000-0000-ffff000000000001": {
                    "name": "Parent",
                    "type": "PushBehaviour",
                    "subControls": {"": {"name": "Empty key"}, "ok": 5, "fine": {"name": "Child"}},
                }
            }
        }
    )
    parent = parsed.controls["a1000000-0000-0000-ffff000000000001"]
    assert [child.name for child in parent.sub_controls] == ["Child"]


def test_an_integer_field_is_a_json_integer_and_never_a_bool() -> None:
    """SR-1.4: the exact type test for every integer field of the control entry.

    One rule, one spelling: an integer field is a **JSON integer**.  ``true``
    is not the number ``1``, and ``3.0`` is a JSON *float* — SR-1.4 gives a
    wrong-typed field its default (``0``/absent for integers), so neither a bool
    nor an integral float reaches the model, and no ladder of coercions exists
    to re-derive.
    """
    parsed = parse_structure(
        {
            "controls": {
                "a1000000-0000-0000-ffff000000000001": {
                    "name": "Gate",
                    "type": "DoorController",
                    "restrictions": True,
                    "defaultRating": 3.0,
                }
            }
        }
    )
    control = parsed.controls["a1000000-0000-0000-ffff000000000001"]
    assert control.restrictions.bits == 0  # a bool is no bit map
    assert control._rating is None  # noqa: SLF001 - the internal view is what SR-4.1 pins here


@pytest.mark.parametrize(
    ("default_rating", "expected"),
    [(3, 3), (0, 0), (-2, -2), (True, None), (False, None), (3.0, None), (3.5, None), ("3", None), (None, None)],
)
def test_the_rating_type_ladder_is_one_test_not_a_coercion_chain(default_rating: object, expected: int | None) -> None:
    """SR-1.4: the integer view in one table — JSON integers pass, everything else is absent."""
    document: dict[str, Any] = {
        "controls": {
            "a1000000-0000-0000-ffff000000000001": {
                "name": "Rating",
                "type": "Switch",
                "defaultRating": default_rating,
            }
        }
    }
    control = parse_structure(document).controls["a1000000-0000-0000-ffff000000000001"]
    assert control._rating == expected  # noqa: SLF001 - SR-4.1 keeps the rating internal


def test_a_mapping_that_is_not_a_dict_is_snapshotted_into_raw() -> None:
    """SR-4.4: the live view is a dict identity; any other mapping is copied, not aliased."""
    document = MappingProxyType({"controls": {"a1000000-0000-0000-ffff000000000001": {"name": "X", "type": "Switch"}}})
    parsed = parse_structure(document)
    assert set(_raw_section(parsed.raw, "controls")) == set(document["controls"])  # the content survives
    assert isinstance(parsed.raw, Mapping)


def _large_house(controls: int, states_per_control: int) -> dict[str, Any]:
    """A synthetic house of ``controls`` blocks with ``states_per_control`` states each.

    Invented ids and names only (rule 2); the shape is SR-3.10's, big enough for
    the WP-R §5.5 baseline (≥ 5,000 states).
    """
    blocks: dict[str, Any] = {}
    for index in range(controls):
        key = f"a{index:026x}"
        blocks[key] = {
            "name": f"Block {index}",
            "type": "Switch",
            "uuidAction": key,
            "states": {f"s{n}": f"b{index * states_per_control + n:030x}" for n in range(states_per_control)},
        }
    return {"lastModified": "2026-02-03T04:05:06", "controls": blocks}


def test_the_large_house_baseline_parses_indexes_and_diffs_once() -> None:
    """WP-R §5 improvement 4: one parse, one index build, one diff for a ≥ 5,000-state house.

    The ceiling is deliberately far above the measured time (the lane records the
    measurement in its report); the point is that a regression that turns the
    index into a per-query walk shows up here as a red test.
    """
    from time import perf_counter

    from aioloxone.structure import diff

    document = _large_house(controls=600, states_per_control=10)
    start = perf_counter()
    parsed = parse_structure(document)
    parse_seconds = perf_counter() - start
    assert len(parsed.index.all_uuids) >= 6_000

    changed = json.loads(json.dumps(document))
    key = next(iter(changed["controls"]))
    changed["controls"][key]["name"] = "Renamed"
    changed["controls"][key]["states"]["s0"] = "b1000000-0000-0000-ffff000000000000"
    start = perf_counter()
    delta = diff(parsed, parse_structure(changed))
    diff_seconds = perf_counter() - start
    assert delta.changed == (key,)
    assert not delta.added
    assert not delta.removed

    assert parse_seconds < 5.0, f"parse of a 6,000-state house took {parse_seconds:.3f} s"
    assert diff_seconds < 5.0, f"parse-and-diff of a 6,000-state house took {diff_seconds:.3f} s"


def test_the_operating_mode_key_bound_is_the_int32_text_it_has_to_carry() -> None:
    """SR-3.5: the longest accepted key is the text of ``-2147483648``; longer is no id."""
    parsed = parse_structure({"operatingModes": {"-2147483648": "Min", "123456789012": "Too long", "0": "Zero"}})
    assert dict(parsed.operating_modes) == {-2147483648: "Min", 0: "Zero"}


def test_a_message_center_block_defaults_its_identity_to_the_section_key() -> None:
    """SR-3.7: the key is the block; ``uuid`` and ``uuidAction`` may be absent."""
    parsed = parse_structure({"messageCenter": {"mc1": {}}})
    assert parsed.message_center is not None
    entry = parsed.message_center["mc1"]
    assert entry.uuid == "mc1"
    assert entry.name == ""
    assert entry.uuid_action == "mc1"  # the effective command address of a block is its key
    assert entry.states == {}


def test_a_statistic_output_that_carries_only_a_format_still_has_the_documented_zero() -> None:
    """SR-5.6: a missing id is ``0``, a missing name or uuid is the empty string."""
    parsed = parse_structure(
        {
            "controls": {
                "a1000000-0000-0000-ffff000000000001": {
                    "name": "Meter",
                    "type": "EnergyController",
                    "statistic": {"output": [{"format": "%.1f"}]},
                }
            }
        }
    )
    statistic = parsed.controls["a1000000-0000-0000-ffff000000000001"].statistic
    assert statistic is not None
    assert statistic.frequency == 0  # a missing frequency is the documented zero, not None
    assert len(statistic.outputs) == 1
    output = statistic.outputs[0]
    assert output.id == 0
    assert output.name == ""
    assert output.uuid == ""
    assert output.format == "%.1f"
    assert output.visu_type is None


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (0, "Miniserver"),
        (1, "Miniserver Go"),
        (2, "Miniserver (Gen 2)"),
        (3, "Miniserver Go (Gen 2)"),
        (4, "Miniserver Compact"),
    ],
)
def test_the_generation_code_table_is_read_whole(code: int, expected: str) -> None:
    """SR-3.1 [D Structure File v17 p. 10]: the five codes and nothing else."""
    from aioloxone.structure.model import MiniserverType

    assert MiniserverType.from_code(code).value.startswith(expected)


@pytest.mark.parametrize("code", [5, -1, None, True, "2", 2.0])
def test_a_code_outside_the_table_is_unknown_and_never_a_guess(code: object) -> None:
    """SR-3.1/SR-1.9: an unmapped or wrong-typed code is *unknown*, not the nearest entry."""
    from aioloxone.structure.model import MiniserverType

    assert MiniserverType.from_code(code) is MiniserverType.UNKNOWN
