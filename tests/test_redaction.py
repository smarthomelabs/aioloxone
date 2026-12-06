"""The one redaction rule set: CG-3, SR-7.5/SR-7.6, CG-G10-6.

The tests here are the leak hunt CG-3's ruling asks for — "a test that fails
when a personal field survives" — plus the two pins that keep the set single
and honest: vector ``SI-31`` of
`docs/spec/vectors/structure-index.json` (loaded, never retyped) and the
dataclass fields of the structure model the names have to match.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, fields, is_dataclass
from enum import IntEnum
from pathlib import Path
from typing import Any, ClassVar, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone import redaction
from aioloxone.contract import Target, TokenChanged, TokenData, to_jsonable
from aioloxone.controls.climate import (
    IRoomControllerV2Details,
    NamedMode,
    SourceRef,
    VentilationDetails,
    VentilationPreset,
)
from aioloxone.controls.energy import WallboxSession
from aioloxone.controls.inputs import RadioDetails, RadioOption
from aioloxone.controls.intercom import IntercomOutput, StreamAddressParts
from aioloxone.controls.lighting import LightsceneRGBDetails, Mood
from aioloxone.controls.system import CfgApi, MessageEntry, Notification, SysInfo, SysInfoNode
from aioloxone.discovery import DiscoveredMiniserver
from aioloxone.redaction import (
    PERSONAL_FIELDS,
    REDACTION_MARKER,
    hidden_repr,
    is_marked,
    is_personal_field,
    is_personal_section,
    owner_hint,
    owner_of,
    redacted_payload,
    refuses_serialisation,
    refuses_unredacted,
)
from aioloxone.structure.model import Control
from aioloxone.structure.parse import parse_structure
from aioloxone.transport.cloud import ParsedUrl

VECTORS = Path("docs/spec/vectors/structure-index.json")
SCHEMA = Path("schema/contract-v1.json")
SENTINEL = "PERSONAL-SENTINEL-VALUE"
UUID = "c0ffee00-0001-0002-030405060708090a"


def vector_si31() -> dict[str, list[str]]:
    """The pinned structure-model view of SR-7.5's mark list.

    Returns:
        The ``expect`` of vector ``SI-31-personal-field-marks-pinned``, read
        from the vector file so a rename cannot pass by being written into both
        the module and this test.
    """
    doc = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases = [case for case in doc["cases"] if case["id"] == "SI-31-personal-field-marks-pinned"]
    assert len(cases) == 1, "the vector that pins the mark list must exist exactly once"
    return cast("dict[str, list[str]]", cases[0]["expect"])


def redact(payload: object) -> dict[str, Any]:
    """Redact a payload and return it as the dict the tests can index.

    Args:
        payload: The structure-shaped payload or contract object to redact.

    Returns:
        The redacted plain-data document.
    """
    return cast("dict[str, Any]", redacted_payload(payload))


def flat_marks() -> set[str]:
    """Every marked name in :data:`PERSONAL_FIELDS`, as ``holder.field``.

    Returns:
        The group's own names prefixed with the group key, and the
        ``project_names`` entries as written.
    """
    out: set[str] = set()
    for group, names in PERSONAL_FIELDS.items():
        if group == "raw_personal_sections":
            continue  # a whole raw section, pinned by name; is_personal_section covers it
        for name in names:
            out.add(name if "." in name else f"{group}.{name}")
    return out


# ---------------------------------------------------------------------------------------
# The one set, pinned
# ---------------------------------------------------------------------------------------


def test_personal_fields_is_the_pinned_mark_list() -> None:
    """SR-7.5's list, field for field, grouped exactly as vector ``SI-31`` pins it."""
    expect = vector_si31()
    assert {group: sorted(names) for group, names in PERSONAL_FIELDS.items()} == {
        group: sorted(names) for group, names in expect.items()
    }


def test_the_pinned_view_carries_no_extra_group() -> None:
    """T-45: exactly one personal-field set exists — no private fifth group."""
    assert set(PERSONAL_FIELDS) == set(vector_si31())


def test_marked_names_are_real_model_fields() -> None:
    """The names are model attribute names, and they still exist on the model.

    ``SI-31`` pins *model attribute names*, never document key spellings, so a
    rename in ``structure/model.py`` has to break here rather than quietly stop
    redacting a field.
    """
    from aioloxone import structure
    from aioloxone.controls.security import NfcAccessEvent

    model = _structure_model()
    holders = {
        "ms_info": model.MsInfo,
        "current_user": model.CurrentUser,
        "room": model.Room,
        "category": model.Category,
        "control": model.Control,
        "message_center": model.MessageCenterEntry,
        "message_center_entry": model.MessageCenterEntry,
        "statistic_output": model.StatisticOutput,
        "nfc_access_event": NfcAccessEvent,
    }
    for path in sorted(flat_marks()):
        holder_name, field_name = path.split(".", 1)
        if holder_name == "operating_mode":
            # Structure.operating_modes is a mapping of mode number to text: the
            # mark is on the values, so there is no attribute to name.
            assert field_name == "text"
            assert "operating_modes" in model_fields(model.Structure)
            continue
        holder = holders[holder_name]
        assert field_name in model_fields(holder), path
    assert structure is not None


def _structure_model() -> Any:
    """Import the structure model the mark names have to match.

    Returns:
        The ``aioloxone.structure.model`` module.
    """
    from aioloxone.structure import model

    return model


def model_fields(holder: type) -> set[str]:
    """Return the attribute names of a structure model dataclass.

    Args:
        holder: The dataclass to read.

    Returns:
        Its field names, in declaration order as a set.
    """
    return {field.name for field in fields(holder)}


def test_no_second_personal_field_set_exists_in_the_package() -> None:
    """CG-G10-6 rule 1: this module is the only place the set is written down."""
    offenders: list[str] = []
    for path in Path("src/aioloxone").rglob("*.py"):
        if path.name == "redaction.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Assign):
                names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names = [node.target.id]
            offenders.extend(f"{path}:{name}" for name in names if "PERSONAL" in name.upper())
    assert not offenders


def test_credential_states_are_not_personal_fields() -> None:
    """CG-G10-6 rule 5: the five credential names are SR-7.1's rule, not this set.

    They are replaced once at the structure index (`structure.md` SR-7.2), so a
    second copy of that list in the redaction set would be the "second, narrower
    list" the ruling forbids — and a drift between the two would leak.
    """
    credential_names = {"lastcode", "lasttag", "events", "nfcLearnResult", "lastid"}
    assert not credential_names & {name.split(".")[-1] for name in flat_marks()}


def test_the_pinned_raw_section_is_marked_by_name() -> None:
    """SR-7.5 marks the media-server section as a section, not by enumerating keys."""
    sections = vector_si31()["raw_personal_sections"]
    assert sorted(PERSONAL_FIELDS["raw_personal_sections"]) == sections
    assert all(is_personal_section(name) for name in sections)
    assert not is_personal_section("rooms")


def test_marker_text_is_the_documented_marker() -> None:
    """SR-7.2 and contract §Ordering guarantees 5: the fixed text ``[redacted]``."""
    assert REDACTION_MARKER == "[redacted]"


@pytest.mark.parametrize(
    ("key", "parent", "expected"),
    [
        pytest.param("rooms", "structure", "room", id="rooms"),
        pytest.param("categories", "structure", "category", id="categories"),
        pytest.param("controls", "structure", "control", id="controls"),
        pytest.param("all_controls", "structure", "control", id="all-controls"),
        pytest.param("message_center", "structure", "message_center", id="message-center"),
        pytest.param(UUID, "control", "control", id="uuid-key"),
        pytest.param("0", "structure", "structure", id="numeric-key"),
    ],
)
def test_owner_hint_resolves_a_payload_container_to_its_owner(key: str, parent: str, expected: str) -> None:
    """A plain-dict payload names its owner by the key that led to it."""
    assert owner_hint(key, parent) == expected


def test_an_unknown_key_cannot_unmark_a_field() -> None:
    """The fail-safe direction: an unrecognised key inherits, never clears."""
    assert owner_hint("unexpected_container", "room") == "room"
    assert is_personal_field("ms_info", "serial_nr")
    assert not is_personal_field("", "serial_nr")


# ---------------------------------------------------------------------------------------
# The leak hunt: no personal value survives
# ---------------------------------------------------------------------------------------


def lean_structure_payload() -> dict[str, Any]:
    """A structure payload shaped like the lean view of ``structure.md`` SR-1.8.

    Returns:
        A payload whose every personal field carries the same sentinel value, so
        a leak is one string comparison away.
    """
    return {
        "last_modified": "2026-11-07T00:00:00Z",
        "ms_info": dict.fromkeys(PERSONAL_FIELDS["ms_info"], SENTINEL) | {"temp_unit": "C"},
        "global_states": {"states": {"Auto": UUID}},
        "rooms": {UUID: {"uuid": UUID, "name": SENTINEL, "image": None}},
        "categories": {UUID: {"uuid": UUID, "name": SENTINEL}},
        "operating_modes": {0: SENTINEL, 1: SENTINEL},
        "controls": {UUID: {"uuid": UUID, "uuid_action": UUID, "name": SENTINEL, "type": "Light"}},
        "current_user": {"uuid": UUID, "name": SENTINEL, "is_admin": True},
        "mediaServer": {"1": {"macAddress": "00:aa:bb:cc:dd:ee", "hostName": "media"}},
    }


def test_no_personal_value_survives_redaction() -> None:
    """CG-3's ruling: the test that fails when a personal field survives."""
    payload = redact(lean_structure_payload())
    assert SENTINEL not in json.dumps(payload)


def test_redaction_keeps_the_shapes_and_field_names() -> None:
    """A schema-validating consumer sees one document, redacted or not."""
    plain = to_jsonable(lean_structure_payload())
    payload = redact(lean_structure_payload())
    assert payload.keys() == plain.keys()
    assert payload["rooms"].keys() == plain["rooms"].keys()
    assert payload["rooms"][UUID].keys() == plain["rooms"][UUID].keys()
    assert payload["controls"][UUID].keys() == plain["controls"][UUID].keys()
    assert payload["operating_modes"].keys() == plain["operating_modes"].keys()


def test_identity_and_state_names_stay_readable() -> None:
    """SR-7.2: only values are sensitive — uuids and state names may show.

    A redaction that swallowed uuids would break every consumer's identity, and
    the current user's uuid is the one exception SR-7.5 names explicitly.
    """
    payload = redact(lean_structure_payload())
    assert payload["rooms"][UUID]["uuid"] == UUID
    assert payload["controls"][UUID]["uuid_action"] == UUID
    assert payload["global_states"]["states"]["Auto"] == UUID
    assert payload["ms_info"]["temp_unit"] == "C"
    assert payload["last_modified"] == "2026-11-07T00:00:00Z"
    assert payload["current_user"]["uuid"] == REDACTION_MARKER


def test_every_pinned_field_is_actually_marked() -> None:
    """Each pinned name is marked where it sits — not just present in the set."""
    for name in PERSONAL_FIELDS["ms_info"]:
        assert redact({"ms_info": {name: SENTINEL}})["ms_info"][name] == REDACTION_MARKER, name
    for name in PERSONAL_FIELDS["current_user"]:
        assert redact({"current_user": {name: SENTINEL}})["current_user"][name] == REDACTION_MARKER, name
    for path in PERSONAL_FIELDS["project_names"]:
        holder, field = path.split(".", 1)
        container = f"{holder}s" if holder != "control" else "controls"
        if holder == "operating_mode":
            assert redact({"operating_modes": {0: SENTINEL}})["operating_modes"]["0"] == REDACTION_MARKER
            continue
        assert redact({container: {UUID: {field: SENTINEL}}})[container][UUID][field] == (REDACTION_MARKER), path


def test_the_section_display_titles_from_the_wire_are_marked() -> None:
    """SR-7.5 (owner ruling 2026-11-26): ``catTitle``/``roomTitle`` are project-chosen text.

    Vector ``SI-31`` pins the model attribute names; this test pins the wire-key
    spelling and the marker on the whole path: a parsed ``msInfo`` section with
    synthetic titles redacts both values. Synthetic titles, no real project.
    """
    parsed = parse_structure({"msInfo": {"catTitle": "Synthetic zones", "roomTitle": "Synthetic rooms"}})
    assert parsed.ms_info.cat_title == "Synthetic zones"
    assert parsed.ms_info.room_title == "Synthetic rooms"
    payload = redact(parsed.ms_info)
    assert payload["cat_title"] == REDACTION_MARKER
    assert payload["room_title"] == REDACTION_MARKER


def test_a_raw_personal_section_marks_every_leaf_of_any_shape() -> None:
    """A marked section marks every leaf, whatever nesting or type it carries."""
    payload = redact({"mediaServer": {"1": {"hosts": ["a", "b"], "map": {"port": 80}}}})
    assert payload == {
        "mediaServer": {"1": {"hosts": [REDACTION_MARKER, REDACTION_MARKER], "map": {"port": REDACTION_MARKER}}}
    }


def test_the_owner_name_follows_the_one_splitting_rule_it_documents() -> None:
    """An owner is derived by one rule: split before an uppercase after a lowercase.

    Every owner this package derives comes out right under that rule, and the
    group keys of SR-7.5 are written against it. A name with an embedded acronym
    is the rule's limit — ``MyJWTData`` is ``my_jwtdata``, not ``my_jwt_data`` —
    so the limit is pinned here: if the rule is ever changed, the derived owners
    shift and stop matching the pinned group keys, and this test says so instead
    of a field quietly losing its mark.
    """

    @dataclass(frozen=True, slots=True, kw_only=True)
    class MyJWTData:
        token: str

    assert owner_of(MyJWTData(token="x")) == "my_jwtdata"
    # The owners the sets actually key on, derived the same way.
    assert owner_of(TokenData(token="t", valid_until=1, hash_alg="sha1")) == "token_data"
    assert owner_of(Target(host="h.invalid", port=1900)) == "target"


def test_an_object_that_is_not_a_dataclass_has_no_owner() -> None:
    """A plain payload carries no class-derived owner; its keys do the work."""
    assert owner_of({"ms_info": {}}) == ""
    assert owner_of(7) == ""
    assert not refuses_unredacted("")


def test_the_whole_media_server_section_is_marked() -> None:
    """SR-7.5 marks the raw media-server section by section, not by key."""
    assert is_personal_section("mediaServer")
    payload = redact({"mediaServer": {"1": {"macAddress": "aa", "hostName": "h", "port": 80}}})
    assert payload["mediaServer"] == {
        "1": {"macAddress": REDACTION_MARKER, "hostName": REDACTION_MARKER, "port": REDACTION_MARKER}
    }


def test_the_default_keeps_todays_output() -> None:
    """CG-3: ``redact`` defaults to off, so a general caller sees today's payload."""
    plain = {"ms_info": {"serial_nr": "MS-1", "project_name": "House"}}
    assert to_jsonable(plain) == plain
    assert to_jsonable(plain, redact=False) == plain
    assert to_jsonable(plain, redact=None) == plain


def test_project_chosen_names_never_survive_a_shareable_payload() -> None:
    """SR-7.5 marks every project-chosen name — rooms, categories, controls.

    The integration's diagnostics hand the hook a registered per-type
    control (``IRoomControllerV2``, a subclass of ``Control``), not the
    generic one. SR-7.5's mark sits on the control's ``name`` whichever
    class carries it, so the payload resolves the subclass under its
    ``control`` base; the uuids, types and numbers the diagnostics need
    stay untouched.
    """
    from aioloxone.controls.climate import IRoomControllerV2
    from aioloxone.structure.model import Category, Control, Room

    typed = IRoomControllerV2(
        uuid="a/1",
        name="Esszimmer Decke",
        room=Room(uuid="r1", name="Kueche"),
        category=Category(uuid="c1", name="Gruppe Eins"),
    )
    generic = Control(uuid="b/2", name="Gang Licht", room=Room(uuid="r2", name="Gang"))
    assert owner_of(typed) == "control"  # the per-type class resolves to its base's owner
    for control in (typed, generic):
        payload = redact({"controls": {"x": control}})["controls"]["x"]
        direct = redact(control)
        assert payload["name"] == direct["name"] == REDACTION_MARKER
        assert payload["room"]["name"] == direct["room"]["name"] == REDACTION_MARKER
        assert payload["category"] is None or payload["category"]["name"] == REDACTION_MARKER
        text = json.dumps([payload, direct])
        for leaked in ("Esszimmer", "Kueche", "Gruppe Eins", "Gang Licht", "Gang"):
            assert leaked not in text
        # what the diagnostics need survives untouched
        assert payload["uuid"] == direct["uuid"]
        assert payload["type"] == direct["type"] == ""
        assert payload["is_secured"] is False
        assert payload["restrictions"] == {"bits": 0}


def test_the_token_value_is_marked_in_a_shareable_payload() -> None:
    """The token value is a secret (contract §TokenData): persistence keeps it, a report must not."""
    event = TokenChanged(token=TokenData(token=SENTINEL, valid_until=5, hash_alg="sha1"))
    assert to_jsonable(event)["token"]["token"] == SENTINEL
    assert redact(event)["token"]["token"] == REDACTION_MARKER
    assert SENTINEL not in json.dumps(redact(event))
    assert event.token.to_mapping()["token"] == SENTINEL  # persistence is not a report


def test_the_resolved_target_is_never_published_unredacted() -> None:
    """contract §Target: safe to hold, never safe to serialise unredacted."""
    target = Target(host="home.example.invalid", port=1900, serial="001122334455", cloud_domain="d.loxcloud")
    assert owner_of(target) == "target"
    assert refuses_unredacted("target")
    with pytest.raises(TypeError, match="never safe to serialise it unredacted"):
        to_jsonable(target)
    assert redact(target) == {
        "host": REDACTION_MARKER,
        "port": REDACTION_MARKER,
        "serial": REDACTION_MARKER,
        "cloud_domain": REDACTION_MARKER,
    }


def test_raw_document_blocks_are_never_copied() -> None:
    """CG-G10-6 rule 3: ``to_jsonable`` refuses them, ``redacted_payload`` leaves them out."""
    from aioloxone.structure import model

    with pytest.raises(TypeError, match="whole-document payload"):
        to_jsonable(model.Control(uuid=UUID, name="x", raw={"whole": "document"}, details={"d": 1}))
    payload = redact(model.Control(uuid=UUID, name="x", raw={"whole": "document"}, details={"d": SENTINEL}))
    # The blocks are left out; the name sits on the never-shown floor.
    assert "raw" not in payload
    assert "details" not in payload
    assert payload["name"] == REDACTION_MARKER
    assert SENTINEL not in json.dumps(payload)
    # A stand-in class spelled like the model's is not the model's record: refused.

    @dataclass(frozen=True, slots=True, kw_only=True)
    class Control:  # Owner resolution by class name alone would take this for the model's.
        name: str

    with pytest.raises(TypeError, match="no registered redaction owner"):
        redact(Control(name="x"))


@given(
    value=st.one_of(
        st.none(),
        st.booleans(),
        st.integers(),
        st.text(max_size=20),
        st.lists(st.text(max_size=8), max_size=3),
        st.dictionaries(st.text(max_size=8), st.text(max_size=8), max_size=3),
    )
)
def test_redaction_is_idempotent_and_never_leaves_a_marked_value(value: object) -> None:
    """Redacting twice changes nothing, and a marked field never keeps its value."""
    payload = {"ms_info": {"serial_nr": value, "currency": value}, "rooms": {UUID: {"name": value}}}
    once = redact(payload)
    assert redact(once) == once
    if value != REDACTION_MARKER:
        assert once["ms_info"]["serial_nr"] == REDACTION_MARKER
        assert once["rooms"][UUID]["name"] == REDACTION_MARKER


def test_the_module_exports_one_rule_set_and_keeps_the_secrets_private() -> None:
    """CG-G10-6 rule 1: ``PERSONAL_FIELDS`` is the only published set.

    The credential and address marks are the module's private table, so a
    consumer cannot pick the "other" list, and they stay out of
    ``PERSONAL_FIELDS``, which is SR-7.5's list field for field. What the
    public surface promises is one question — :func:`is_marked` — and one set.
    """
    published = [name for name in redaction.__all__ if name.upper().endswith("FIELDS")]
    assert published == ["PERSONAL_FIELDS"]
    assert not hasattr(redaction, "SECRET_FIELDS")
    # The secret marks still hold, reached through the one public question.
    assert is_marked("token_data", "token")
    assert is_marked("target", "host")
    assert is_marked("target", "serial")
    assert not is_personal_field("token_data", "token")
    assert not is_personal_field("target", "host")
    # …and no other module in the package publishes a rule set of its own.
    offenders: list[str] = []
    for path in Path("src/aioloxone").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                name = node.target.id
                if name.endswith("_FIELDS") and not name.startswith("_") and path.name != "redaction.py":
                    offenders.append(f"{path}:{name}")
    assert not offenders


def test_the_contract_event_enum_is_the_schema_event_enum() -> None:
    """The schema mirror is the source for the event tags the marker may replace."""
    doc = json.loads(SCHEMA.read_text(encoding="utf-8"))
    tags = {
        doc["$defs"][arm["$ref"].split("/")[-1]]["properties"]["type"]["const"]
        for arm in doc["$defs"]["Events"]["oneOf"]
    }
    from aioloxone.contract import iter_expected_types

    assert set(iter_expected_types()) == tags


def _personal_vocabulary() -> frozenset[str]:
    """Every field and section name the rule set marks, in both spellings.

    ``name`` and ``uuid`` are left out: they are on almost every object and say
    nothing about which list a literal belongs to.
    """
    words: set[str] = set()
    for owner, fields_ in PERSONAL_FIELDS.items():
        if owner == "project_names":
            continue
        for field in fields_:
            head, *rest = field.split("_")
            words.update({field, head + "".join(part.title() for part in rest)})
    return frozenset(words - {"name", "uuid"})


def _literal_strings(node: ast.AST) -> list[str]:
    """The string constants a collection literal (or a dict's keys) spells out."""
    if isinstance(node, ast.Dict):
        items: list[ast.expr | None] = list(node.keys)
    elif isinstance(node, ast.Set | ast.List | ast.Tuple):
        items = list(node.elts)
    else:
        return []
    return [item.value for item in items if isinstance(item, ast.Constant) and isinstance(item.value, str)]


def test_no_second_personal_field_list_exists_under_any_name() -> None:
    """CG-G10-6 rule 1, T-45: no literal outside ``redaction.py`` lists two marked fields.

    The name-based guard above catches ``*PERSONAL*`` identifiers only; this one
    reads every set, list, tuple and dict-key literal in the package, whatever
    it is called, and fails on any that names two or more of the rule set's
    fields (``serialNr`` and ``projectName``, ``local_url`` and ``hostname``, …).
    """
    vocabulary = _personal_vocabulary()
    offenders: list[str] = []
    for path in sorted(Path("src/aioloxone").rglob("*.py")):
        # redaction.py is the one set; testing/structures.py builds the synthetic
        # device's *document*, whose keys are the document's own fields, not a list.
        if path.name == "redaction.py" or path.as_posix().endswith("testing/structures.py"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            hits = sorted(set(_literal_strings(node)) & vocabulary)
            if len(hits) >= 2:
                offenders.append(f"{path}:{getattr(node, 'lineno', 0)}: {hits}")
    assert not offenders, offenders


def test_the_any_name_guard_sees_a_disguised_list() -> None:
    """Non-vacuity for the guard above: a list under an innocent name is found."""
    source = 'FIELDS = frozenset({"serialNr", "projectName"})\nOTHER = {"hostname": 1, "local_url": 2}\n'
    vocabulary = _personal_vocabulary()
    found = [node for node in ast.walk(ast.parse(source)) if len(set(_literal_strings(node)) & vocabulary) >= 2]
    assert len(found) == 2


# ---------------------------------------------------------------------------------------
# The one hiding repr and the records that are never serialised at all
# ---------------------------------------------------------------------------------------


def test_hidden_repr_shows_only_the_listed_fields() -> None:
    """A field not listed as shown renders as the mark — the safe-by-default rule."""
    rendered = hidden_repr(TokenData(token="leak-me", valid_until=7, hash_alg="sha1"), ("valid_until", "hash_alg"))
    assert rendered == (
        "TokenData(token='***', valid_until=7, hash_alg='sha1', unsecure_password='***', "
        "token_rights='***', client_uuid='***')"
    )


def test_hidden_repr_hides_a_field_the_class_never_listed() -> None:
    """A secret field of a record shown with an empty list never prints, whatever it is called."""

    @dataclass(frozen=True, slots=True)
    class Grown:
        known: str = "shown"
        added_later: str = "new-secret"

    assert hidden_repr(Grown(), ("known",)) == "Grown(known='shown', added_later='***')"


def test_hidden_repr_keeps_fields_declared_repr_false_absent() -> None:
    """A ``repr=False`` field stays out of the text entirely, as in the default ``repr``."""
    assert "serial" not in hidden_repr(Target(host="h.invalid", port=1), ())


def test_the_secured_details_pair_owners_refuse_any_payload() -> None:
    """The owner names :func:`owner_of` derives for the two records are the two refused owners."""
    from aioloxone.controls.intercom import SecuredDetails, _ChannelCredentials

    for record in (SecuredDetails(), _ChannelCredentials(user="u", password="p")):
        assert refuses_serialisation(owner_of(record)), type(record).__name__
    assert not refuses_serialisation("target")  # target refuses unredacted, and answers redacted


def test_private_model_fields_never_reach_a_payload() -> None:
    """The model's private internal views (SR-4.1's rating) are not part of the published shape."""
    control = Control(uuid=UUID, uuid_action=UUID, name=SENTINEL, _rating=7)
    payload = redact(control)
    assert not [key for key in payload if key.startswith("_")]
    assert payload["name"] == REDACTION_MARKER


# ---------------------------------------------------------------------------------------
# The two project-name owners the set was missing, and the two paths' parity
# ---------------------------------------------------------------------------------------


def _marked_names_document() -> dict[str, Any]:
    """A synthetic document placing the sentinel in every project-chosen name."""
    return {
        "lastModified": "2026-12-05T00:00:00Z",
        "rooms": {UUID: {"uuid": UUID, "name": SENTINEL}},
        "cats": {UUID: {"uuid": UUID, "name": SENTINEL}},
        "operatingModes": {"0": SENTINEL},
        "controls": {
            UUID: {
                "uuid": UUID,
                "uuidAction": UUID,
                "name": SENTINEL,
                "type": "Switch",
                "room": UUID,
                "cat": UUID,
                "states": {"Active": "a1000000-0000-0000-0000000000000001"},
                "statistic": {"frequency": 1, "outputs": [{"id": 0, "name": SENTINEL, "format": "%.1f"}]},
            }
        },
        "messageCenter": {"1": {"uuid": UUID, "name": SENTINEL}},
    }


def test_the_message_center_name_is_marked_on_both_paths() -> None:
    """The message-center display name is project text — key path and class path."""
    structure = parse_structure(_marked_names_document())
    assert structure.message_center is not None
    through_structure = redact(structure)["message_center"]["1"]
    assert through_structure["name"] == REDACTION_MARKER
    direct = redact(structure.message_center["1"])
    assert direct["name"] == REDACTION_MARKER
    assert direct["uuid"] == UUID  # identity stays (SR-7.2)


def test_the_statistic_output_name_is_marked_on_both_paths() -> None:
    """A statistic output's name was marked through the structure but not the control."""
    structure = parse_structure(_marked_names_document())
    control = structure.controls[UUID]
    through_structure = redact(structure)["controls"][UUID]["statistic"]["outputs"][0]
    direct = redact(control)["statistic"]["outputs"][0]
    assert through_structure["name"] == REDACTION_MARKER
    assert direct["name"] == REDACTION_MARKER
    assert direct["format"] == "%.1f"


def test_the_two_serialisation_paths_redact_identically() -> None:
    """One test, both paths, the same objects: a control alone and inside its structure."""
    structure = parse_structure(_marked_names_document())
    control = structure.controls[UUID]
    through_structure = redact(structure)["controls"][UUID]
    direct = redact(control)
    assert direct == through_structure
    assert SENTINEL not in json.dumps(direct)
    assert not [key for key in direct if key.startswith("_")]
    assert "details" not in direct  # SR-1.8: neither path emits the raw payload
    assert "details" not in through_structure


# ---------------------------------------------------------------------------------------
# The debug representation must not print what the payload refuses to
# ---------------------------------------------------------------------------------------


ROOM = "b0000000-0000-0000-0000-000000000001"
CAT = "c0000000-0000-0000-0000-000000000002"


def _leaf(name: str) -> str:
    """One unique piece of invented personal text per marked leaf."""
    return f"PERSONAL-{name}-LEAF"


#: The coordinates are marked numbers; a recognizable float leaks as its digits.
_REPR_NUMBERS = ("11.222333", "44.555666", "77.888999")


def _repr_document() -> dict[str, Any]:
    """A synthetic document placing a unique sentinel in every marked leaf."""
    return {
        "lastModified": "2026-12-05T00:00:00Z",
        "msInfo": {
            "serialNr": _leaf("serialnr"),
            "msName": _leaf("msname"),
            "projectName": _leaf("project"),
            "localUrl": _leaf("localurl"),
            "remoteUrl": _leaf("remoteurl"),
            "hostname": _leaf("hostname"),
            "tempUnit": 0,
            "currency": _leaf("currency"),
            "location": _leaf("location"),
            "latitude": 11.222333,
            "longitude": 44.555666,
            "altitude": 77.888999,
            "catTitle": _leaf("cattitle"),
            "roomTitle": _leaf("roomtitle"),
            "miniserverType": 0,
            "sortByRating": False,
            "currentUser": {
                "uuid": _leaf("useruuid"),
                "name": _leaf("username"),
                "isAdmin": True,
                "changePassword": False,
            },
            "languageCode": "EN",
        },
        "rooms": {ROOM: {"uuid": ROOM, "name": _leaf("room"), "defaultRating": 0}},
        "cats": {CAT: {"uuid": CAT, "name": _leaf("cat"), "type": 1}},
        "operatingModes": {"0": _leaf("opmode")},
        "controls": {
            UUID: {
                "uuid": UUID,
                "name": _leaf("control"),
                "type": "Switch",
                "room": ROOM,
                "cat": CAT,
                "statistic": {"frequency": 1, "outputs": [{"id": 0, "name": _leaf("statout"), "format": "%.1f"}]},
            }
        },
        "messageCenter": {"1": {"uuid": UUID, "name": _leaf("mc")}},
    }


def _repr_leaves() -> list[str]:
    names = [
        "serialnr",
        "msname",
        "project",
        "localurl",
        "remoteurl",
        "hostname",
        "currency",
        "location",
        "cattitle",
        "roomtitle",
        "useruuid",
        "username",
        "room",
        "cat",
        "opmode",
        "control",
        "statout",
        "mc",
    ]
    return [_leaf(name) for name in names] + list(_REPR_NUMBERS)


def test_no_personal_text_survives_any_model_repr() -> None:
    """Every model object's ``repr`` is as clean as its redacted payload."""
    structure = parse_structure(_repr_document())
    assert structure.ms_info.current_user is not None
    assert structure.message_center is not None
    # operating_modes is deliberately not a walked object: the mapping *is* the
    # mode texts; the record that holds it (Structure) hides it and the payload
    # marks it — a plain str-valued dict has no repr of its own to clean.
    objects: list[object] = [
        structure,
        structure.ms_info,
        structure.ms_info.current_user,
        structure.rooms,
        *structure.rooms.values(),
        *structure.categories.values(),
        *structure.all_controls.values(),
        *structure.message_center.values(),
    ]
    for control in structure.all_controls.values():
        assert control.statistic is not None
        objects.extend([control.statistic, *control.statistic.outputs])
    for obj in objects:
        text = repr(obj)
        leaked = [leaf for leaf in _repr_leaves() if leaf in text]
        assert not leaked, f"{type(obj).__name__} prints {leaked}"


def test_the_target_repr_prints_no_address_and_no_serial() -> None:
    """docs/contract.md §Target: never safe to log — host, port, domain and serial stay out."""
    target = Target(host=_leaf("targethost"), port=1900, serial="001122334455", cloud_domain=_leaf("targetdomain"))
    text = repr(target)
    assert _leaf("targethost") not in text
    assert _leaf("targetdomain") not in text
    assert "1900" not in text


# ---------------------------------------------------------------------------------
# The refusals and the hiding reprs hold across subclasses (fix round P.5a, F1)
# ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class _GrownTarget(Target):
    """A decorated subclass of a refused record: the decorator's generated
    ``__repr__`` and the leaf owner name could each undo a hardening."""

    extra: str = "grown"


def test_a_subclass_of_the_target_refuses_the_unredacted_mode_too() -> None:
    """``refuses_unredacted`` holds across the MRO like ``owner_of`` already does."""
    grown = _GrownTarget(host="h.invalid", port=1)
    assert owner_of(grown) == "target"
    assert refuses_unredacted(owner_of(grown))
    with pytest.raises(TypeError, match="never safe to serialise"):
        to_jsonable(grown)


def test_a_subclass_of_a_never_serialised_record_is_refused_too() -> None:
    """A subclass of a credential record must not regain a payload under its own name."""
    from aioloxone.controls.intercom import SecuredDetails, _ChannelCredentials

    @dataclass(frozen=True, slots=True, kw_only=True)
    class GrownSecuredDetails(SecuredDetails):
        extra: str = "extra"

    @dataclass(frozen=True, slots=True, kw_only=True)
    class GrownChannelCredentials(_ChannelCredentials):
        extra: str = "extra"

    for record in (GrownSecuredDetails(), GrownChannelCredentials()):
        assert refuses_serialisation(owner_of(record)), type(record).__name__
        with pytest.raises(TypeError, match="never serialised"):
            redacted_payload(record)


def _hiding_repr_records() -> list[type[object]]:
    """Every library dataclass whose ``__repr__`` is built on :func:`hidden_repr`.

    Returns:
        The hardened records: the class body's own ``__repr__`` that calls the
        shared hiding renderer. A hand-written ``__repr__`` that shows every
        field is not hardened, and a ``__repr__`` generated by ``@dataclass``
        lives in ``dataclasses`` and shows everything — regenerating one over
        a hardened record is what the guard test hunts for.
    """
    import dataclasses
    import importlib
    import pkgutil

    import aioloxone

    found: list[type[object]] = []
    for info in pkgutil.walk_packages(aioloxone.__path__, "aioloxone."):
        if "__main__" in info.name:
            continue
        module = importlib.import_module(info.name)
        for obj in vars(module).values():
            hiding = getattr(obj, "__dict__", {}).get("__repr__")
            if (
                isinstance(obj, type)
                and dataclasses.is_dataclass(obj)
                and obj.__module__ == module.__name__
                and hiding is not None
                and hiding.__module__ == module.__name__
                and "hidden_repr" in hiding.__code__.co_names
            ):
                found.append(obj)
    return found


def test_every_subclass_of_a_hardened_record_keeps_the_hiding_repr() -> None:
    """``@dataclass`` regenerates ``__repr__`` and prints everything; no subclass may.

    The claim in :meth:`Control.__repr__` and the CHANGELOG is that every field
    a subclass adds prints as ``***``; that is only true while the subclass
    keeps the base ``__repr__``, so the suite pins it for every hardened
    library record (tests may decorate a subclass on purpose — that is what
    the two refusal tests above do — but no library class may).
    """
    hardened = _hiding_repr_records()
    assert len(hardened) >= 15, f"the scan must see the hardened records, saw {len(hardened)}"
    for base in hardened:
        hiding = base.__dict__["__repr__"]
        stack: list[type[object]] = [sub for sub in base.__subclasses__() if sub.__module__.startswith("aioloxone")]
        while stack:
            sub = stack.pop()
            assert sub.__repr__ is hiding, f"{sub.__qualname__} replaces the hiding repr of {base.__qualname__}"
            stack.extend(s for s in sub.__subclasses__() if s.__module__.startswith("aioloxone"))


def test_a_hardened_record_hides_a_field_added_to_the_record_itself() -> None:
    """The record's own repr hides fields it never listed — the safe-by-default rule."""
    grown = _GrownTarget(host="h.invalid", port=1, extra="extra-secret")
    rendered = hidden_repr(grown, ())
    assert "extra-secret" not in rendered
    assert "extra='***'" in rendered


# ---------------------------------------------------------------------------------
# The repr and the payload hide the same fields (fix round P.5a, F2)
# ---------------------------------------------------------------------------------


def test_the_nfc_user_is_marked_in_the_payload() -> None:
    """The user name the repr hides is marked in the shareable payload too."""
    from aioloxone.controls.security import NfcAccessEvent, NfcHistoryType

    event = NfcAccessEvent(user=_leaf("nfcuser"), output=1, type=NfcHistoryType.CODE, ts=None)
    assert redact(event)["user"] == REDACTION_MARKER


def test_the_dial_target_addresses_are_marked_in_the_payload() -> None:
    """The dial record hides its host in the repr — the payload must not print it."""
    from aioloxone.transport.cloud import DialTarget

    payload = redact(DialTarget(scheme="https", host=_leaf("dialhost"), port=1234, cloud_domain=_leaf("dialdomain")))
    assert payload["host"] == REDACTION_MARKER
    assert payload["cloud_domain"] == REDACTION_MARKER
    assert payload["scheme"] == "https"


def test_the_api_key_serial_is_marked_in_the_payload() -> None:
    """The serial the API-key probe reports is personal: marked in both paths."""
    from aioloxone.transport.http import ApiKeyInfo

    payload = redact(
        ApiKeyInfo(serial=_leaf("keyserial"), version="17.0.0", https_status=False, local=True, is_in_trust=False)
    )
    assert payload["serial"] == REDACTION_MARKER
    assert payload["version"] == "17.0.0"


def _probe(cls: type[object]) -> Any:
    """An instance of ``cls`` whose every field carries its own unique sentinel.

    The instance is built without ``__init__`` so records with validating
    constructors (``SessionKey``) and frozen slots still answer to ``repr``
    and to the serialiser walk over plain sentinel strings.
    """
    obj = object.__new__(cls)
    for field_ in fields(cast("Any", cls)):
        sentinel = f"PERSONAL-{field_.name}-SENTINEL"
        annotation = field_.type if isinstance(field_.type, str) else getattr(field_.type, "__name__", "")
        value = {0: sentinel} if "Mapping" in annotation or "dict" in annotation else sentinel
        object.__setattr__(obj, field_.name, value)
    return obj


def _fully_marked(value: object) -> bool:
    """Whether a payload value is the marker, or a shape whose every leaf is."""
    if value == REDACTION_MARKER:
        return True
    if isinstance(value, dict):
        return bool(value) and all(_fully_marked(item) for item in value.values())
    if isinstance(value, list):
        return bool(value) and all(_fully_marked(item) for item in value)
    return False


@pytest.mark.parametrize("cls", _hiding_repr_records(), ids=lambda cls: cls.__name__)
def test_every_field_the_repr_hides_the_payload_hides(cls: type[object]) -> None:
    """One parity pin for every hardened record: the payload is never looser.

    Every field the class's own ``repr`` hides must be marked, left out, or
    refused with the whole record by ``redacted_payload`` — the debug view
    and the shareable path may disagree about the shown fields, but what the
    debug view refuses to print may never reach the payload.
    """
    probe = _probe(cls)
    rendered = repr(probe)
    try:
        payload: Any = redacted_payload(probe)
    except TypeError:
        payload = None  # refused outright: every field is hidden with it
    for field_ in fields(cast("Any", cls)):
        if field_.name.startswith("_"):
            continue  # private views never reach a payload (pinned separately)
        if f"PERSONAL-{field_.name}-SENTINEL" in rendered:
            continue  # the repr prints the field's value: no parity obligation on it
        if payload is None:
            continue
        assert isinstance(payload, dict), cls
        if field_.name in ("raw", "details", "index"):
            assert field_.name not in payload, f"{cls.__name__}.{field_.name}"
            continue
        assert _fully_marked(payload.get(field_.name)), f"{cls.__name__}.{field_.name}"


#: The records a 2026-12 review listed as printing personal or project text
#: through their default ``repr``: the class and the fields its hardened
#: ``repr`` must not print. A refused payload covers the other half of the
#: claim — these owners are registered nowhere, so nothing they hold is
#: published at all (default-deny).
_LEAKY_RECORDS: list[tuple[type[object], list[str]]] = [
    (SysInfo, ["ip", "name", "attributes", "children"]),
    (CfgApi, ["snr"]),
    (MessageEntry, ["title", "description", "affected_name"]),
    (Notification, ["title", "message"]),
    (SysInfoNode, ["attributes", "text"]),
    (NamedMode, ["name"]),
    (VentilationPreset, ["name", "use_case"]),
    (IRoomControllerV2Details, ["timer_modes", "sources", "linked_fancoils"]),
    (VentilationDetails, ["modes", "timer_profiles"]),
    (SourceRef, ["name"]),
    (Mood, ["name", "raw"]),
    (LightsceneRGBDetails, ["scene_list"]),
    (WallboxSession, ["user", "ext_authority"]),
    (RadioDetails, ["all_off", "outputs"]),
    (RadioOption, ["label"]),
    (IntercomOutput, ["name"]),
    (StreamAddressParts, ["resolved_ip", "remote_host", "remote_port"]),
    (ParsedUrl, ["host"]),
    (DiscoveredMiniserver, ["ip", "mac"]),
]


@pytest.mark.parametrize(
    ("cls", "hidden"),
    _LEAKY_RECORDS,
    ids=[cls.__name__ for cls, _ in _LEAKY_RECORDS],
)
def test_a_leaky_record_prints_nothing_personal_and_shares_nothing(cls: type[object], hidden: list[str]) -> None:
    """The review's leak list, pinned on both paths the review named.

    The ``repr`` names the hidden fields without printing them, and the
    shareable payload refuses the whole record: nobody has registered these
    owners, so default-deny holds their values back.
    """
    assert cls in _hiding_repr_records(), f"{cls.__name__} lost its hiding repr"
    probe = _probe(cls)
    rendered = repr(probe)
    for name in hidden:
        assert f"PERSONAL-{name}-SENTINEL" not in rendered, f"{cls.__name__}.{name}"
    with pytest.raises(TypeError, match="no registered redaction owner"):
        redact(probe)


def test_a_brand_new_unregistered_dataclass_is_refused_by_default() -> None:
    """Default-deny's whole point: a record nobody thought of is refused.

    A dataclass added tomorrow with one innocent-looking field still has no
    registered owner, and its field could be renamed to ``name`` the day
    after; the shareable payload refuses it until someone registers what
    may travel.
    """

    @dataclass(frozen=True, slots=True, kw_only=True)
    class BrandNew:
        note: str = "verbatim"

    with pytest.raises(TypeError, match="no registered redaction owner"):
        redact(BrandNew())
    # The unredacted mode is untouched: only the shareable path refuses.
    assert isinstance(to_jsonable(BrandNew()), dict)


# ---------------------------------------------------------------------------------
# Default-deny, pinned: the allow-list and the never-shown floor (fix round P.5b)
# ---------------------------------------------------------------------------------


def test_a_field_an_allow_listed_record_does_not_list_carries_the_marker(monkeypatch: pytest.MonkeyPatch) -> None:
    """An allow-listed owner publishes only what it lists — anything else gets the marker.

    The library's own ``Room`` lists ``image``; take it off the list and the
    same record must publish the marker there, while the listed identity next
    to it stays readable. This is what a field the record grows later meets.
    """
    from aioloxone.structure.model import Room

    room = Room(uuid=UUID, name="x", image="IMAGE-SENTINEL")
    assert redact(room)["image"] == "IMAGE-SENTINEL"
    monkeypatch.setitem(
        cast("dict[str, frozenset[str]]", redaction._ALLOWED_FIELDS),  # noqa: SLF001 - the test edits one rule table to isolate another rule
        "room",
        frozenset({"default_rating", "uuid"}),
    )
    payload = redact(room)
    assert payload["image"] == REDACTION_MARKER
    assert payload["uuid"] == UUID


def test_a_consumer_subclass_of_an_allow_listed_record_is_refused() -> None:
    """Fail-closed (fix round P.5d): only the library's exact record types are published.

    A consumer's subclass resolves to its base's owner, but it can add,
    substitute or filter any value, so the shareable payload refuses it whole
    and names only its class. The unredacted opt-out is unchanged.
    """
    from aioloxone.structure.model import Room

    @dataclass(frozen=True, slots=True, kw_only=True)
    class GrownRoom(Room):
        note: str = "GROWN-FIELD-SENTINEL"

    grown = GrownRoom(uuid=UUID, name=SENTINEL)
    assert owner_of(grown) == "room"
    _assert_refused_everywhere(grown, "GrownRoom")
    assert to_jsonable(grown)["note"] == "GROWN-FIELD-SENTINEL"


def _assert_refused_everywhere(record: object, name: str) -> None:
    """Both shareable APIs refuse ``record`` directly and inside dict, list and tuple wrappers."""
    for wrapped in (record, {"x": record}, [record], (record,)):
        for shareable in (redacted_payload, lambda obj: to_jsonable(obj, redact=True)):
            with pytest.raises(TypeError, match=f"{name} has no registered redaction owner") as refused:
                shareable(wrapped)
            message = str(refused.value)
            assert SENTINEL not in message
            assert "SENTINEL" not in message


#: Names on the never-shown floor that the ``target`` owner's own marks do not
#: cover; ``target`` publishes by marks, not by an allow-list, so only the
#: floor stands between these fields and a shareable payload.
_FLOOR_ONLY_FIELDS: tuple[str, ...] = ("ip", "mac", "message", "name", "snr", "title", "user")


def test_the_never_shown_floor_marks_a_field_no_table_marks(monkeypatch: pytest.MonkeyPatch) -> None:
    """A floor name is marked though no table marks it and the allow-list lists it.

    The floor sits under every owner: take ``room.name`` out of SR-7.5's
    project names and put ``name`` on the room's allow-list, and the library's
    own ``Room`` must still publish the marker for its name.
    """
    from aioloxone.structure.model import Room

    monkeypatch.setattr(redaction, "_PROJECT_NAMES", redaction._PROJECT_NAMES - {"room.name"})  # noqa: SLF001 - the test edits one rule table to isolate another rule
    monkeypatch.setitem(
        cast("dict[str, frozenset[str]]", redaction._ALLOWED_FIELDS),  # noqa: SLF001 - the test edits one rule table to isolate another rule
        "room",
        redaction._ALLOWED_FIELDS["room"] | {"name"},  # noqa: SLF001 - the test edits one rule table to isolate another rule
    )
    assert not is_marked("room", "name")  # no table marks it: only the floor does
    assert redaction.is_allowed_field("room", "name")
    payload = redact(Room(uuid=UUID, name=SENTINEL, image="not-on-the-floor"))
    assert payload["name"] == REDACTION_MARKER
    # The floor is a list of names, not a blanket: a field off it passes.
    assert payload["image"] == "not-on-the-floor"


@dataclass(frozen=True, slots=True, kw_only=True)
class FloorProbe:
    """A record with a floor-named field per text name; registered only inside the test."""

    uuid: str = UUID
    name: str = "PERSONAL-name-SENTINEL"
    message: str = "PERSONAL-message-SENTINEL"
    title: str = "PERSONAL-title-SENTINEL"


@pytest.mark.parametrize("floor_name", ["name", "message", "title"])
def test_the_never_shown_floor_marks_each_text_name_on_its_own(
    floor_name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each of ``name``, ``message`` and ``title`` is on the floor in its own right (fix round P.5e).

    The probe record is registered and allow-lists every field, and no table
    marks any of them, so only the floor stands between each value and the
    payload: removing any one name from the floor fails its own case.
    """
    from aioloxone import contract

    registry = contract._library_records() | {FloorProbe}  # noqa: SLF001 - the test registers one probe record
    monkeypatch.setattr(contract, "_library_records", lambda: registry)
    monkeypatch.setitem(
        cast("dict[str, frozenset[str]]", redaction._ALLOWED_FIELDS),  # noqa: SLF001 - the test edits one rule table to isolate another rule
        "floor_probe",
        frozenset({"uuid", "name", "message", "title"}),
    )
    assert not is_marked("floor_probe", floor_name)
    payload = redact(FloorProbe())
    assert payload[floor_name] == REDACTION_MARKER
    assert payload["uuid"] == UUID


def test_a_consumer_target_subclass_with_a_metadata_dict_is_refused() -> None:
    """P.5c finding 1's probe: a ``Target`` subclass carrying an ordinary mapping field.

    Its canaries sat under owner-named keys; the P.5c walk published them
    verbatim. A consumer subclass has no redacted payload at all now.
    """

    @dataclass(frozen=True, slots=True, kw_only=True)
    class MetadataTarget(Target):
        metadata: dict[str, Any]

    record = MetadataTarget(
        host="h.invalid",
        port=1,
        metadata={
            "token_data": {"token": SENTINEL},
            "ms_info": {"project_name": SENTINEL},
            "current_user": {"name": SENTINEL},
            "operating_modes": {"0": SENTINEL},
        },
    )
    _assert_refused_everywhere(record, "MetadataTarget")
    with pytest.raises(TypeError, match="never safe to serialise"):
        to_jsonable(record)


def test_an_ordinary_mapping_field_keeps_the_owner_rules() -> None:
    """Only keyed-identity fields treat their keys as data (fix round P.5d, item 1).

    ``WeatherServerInfo.formats`` is an ordinary mapping field: a key under it
    that names an owner still puts that owner's marks in force, exactly as in
    a caller's plain dict. Its ``states`` field is keyed by state name and
    keeps its state uuids.
    """
    from aioloxone.structure.model import WeatherServerInfo

    record = WeatherServerInfo(
        formats=cast("Any", {"ms_info": {"project_name": SENTINEL}, "token_data": {"token": SENTINEL}}),
        states={"name": UUID, "token_data": UUID},
    )
    payload = redact(record)
    assert payload["formats"]["ms_info"]["project_name"] == REDACTION_MARKER
    assert payload["formats"]["token_data"]["token"] == REDACTION_MARKER
    assert payload["states"] == {"name": UUID, "token_data": UUID}
    assert SENTINEL not in json.dumps(payload)
    assert payload["formats"] == redact({"formats": record.formats})["formats"]


def test_the_never_shown_floor_applies_to_dataclass_fields_only() -> None:
    """Plain JSON data keeps the owner-hint rules; the floor does not reach its keys.

    The integration's unsupported-control snippet publishes a shape-only dict
    whose values are JSON type names; marking a ``name`` key there hides the
    one fact the snippet exists to carry (orchestrator ruling (a), P.5b). A
    control's state named like a floor word holds a state uuid, which stays
    readable too.
    """
    shape = {"detail_shape": {"name": "str", "host": "str", "outputs": {"title": "str"}, "url": "str"}}
    assert redact(shape) == shape
    states = {"controls": {UUID: {"uuid": UUID, "states": {"message": UUID, "user": UUID}}}}
    assert redact(states)["controls"][UUID]["states"] == {"message": UUID, "user": UUID}
    # SR-7.5's own marks still hold on plain data: the floor is not how they work.
    assert redact({"rooms": {UUID: {"name": SENTINEL}}})["rooms"][UUID]["name"] == REDACTION_MARKER


def _mark_table_records() -> list[type[object]]:
    """The six records that published by hide-list until fix round P.5b (G4)."""
    from aioloxone.controls.security import NfcAccessEvent
    from aioloxone.protocol.crypto import Salt, SessionKey
    from aioloxone.transport.cloud import DialTarget
    from aioloxone.transport.http import ApiKeyInfo

    return [TokenData, ApiKeyInfo, DialTarget, NfcAccessEvent, Salt, SessionKey]


#: What each of the six records may show in a shareable payload: the fields
#: its own debug repr prints, written out here rather than read back from the
#: allow-list under test (fix round P.5c, minor 2).
_VISIBLE_FIELDS: dict[str, frozenset[str]] = {
    "TokenData": frozenset({"client_uuid", "hash_alg", "token_rights", "unsecure_password", "valid_until"}),
    "ApiKeyInfo": frozenset({"https_status", "is_in_trust", "local", "version"}),
    "DialTarget": frozenset({"scheme"}),
    "NfcAccessEvent": frozenset({"output", "ts", "type"}),
    "Salt": frozenset({"created", "uses"}),
    "SessionKey": frozenset(),
}


@pytest.mark.parametrize("cls", _mark_table_records(), ids=lambda cls: cls.__name__)
def test_a_secret_record_publishes_exactly_its_visible_fields(cls: type[object]) -> None:
    """The six records of :func:`_mark_table_records` publish exactly their visible fields.

    The fields that carry a value are exactly the expected visible set: a
    field dropped from an allow-list fails this as surely as a field added to
    it. ``Target`` publishes by marks, not by an allow-list, and is not
    covered here.
    """
    probe = _probe(cls)
    # The record publishes by allow-list, not by its marks alone: deleting
    # its list would leave a field it grows later unmarked (fix round P.5e).
    assert redaction.has_allow_list(owner_of(probe)), cls.__name__
    payload = redact(probe)
    shown = {name for name, value in payload.items() if value != REDACTION_MARKER}
    assert shown == _VISIBLE_FIELDS[cls.__name__]
    # What the record's own repr shows is exactly what its payload shows.
    assert all(f"PERSONAL-{name}-SENTINEL" in repr(_probe(cls)) for name in shown), shown


@pytest.mark.parametrize("cls", _mark_table_records(), ids=lambda cls: cls.__name__)
def test_a_consumer_subclass_of_a_secret_record_is_refused(cls: type[object]) -> None:
    """A consumer's ``@dataclass`` subclass regenerates the repr and can add a password field.

    It resolves to its base's owner, yet it is not the library's record, so
    the shareable payload refuses it whole (fix round P.5d) instead of
    judging the field it added.
    """
    from dataclasses import field, make_dataclass

    params = cast("Any", cls).__dataclass_params__
    grown_cls = make_dataclass(
        f"Grown{cls.__name__}",
        [("grown", str, field(default="GROWN-SENTINEL"))],
        bases=(cls,),
        frozen=params.frozen,
    )
    probe = _probe(grown_cls)
    assert owner_of(probe) == owner_of(_probe(cls))
    _assert_refused_everywhere(probe, grown_cls.__name__)


def test_the_owner_resolution_helpers_stay_public() -> None:
    """The helpers the contract report lists as public stay in ``__all__``.

    P.5a dropped ``is_raw_block`` from the exports without a changelog line;
    the serialiser asks it for dataclass fields and plain keys alike, so it
    is part of the one rule set's public questions (fix round P.5b, G5).
    """
    for name in ("is_marked", "is_never_shown_field", "is_raw_block", "is_personal_section", "owner_hint", "owner_of"):
        assert name in redaction.__all__, name
        assert callable(getattr(redaction, name)), name


# ---------------------------------------------------------------------------------------
# Fix round P.5c: the structure's typed fields are redacted while their type is known
# ---------------------------------------------------------------------------------------

#: A file key spelled like a registered owner: the parser accepts any string
#: entry key, so a project can hand one over for a room and a control.
COLLIDING_KEY = "token_data"

#: State names spelled like the never-shown floor; each holds a state uuid.
FLOOR_STATES = {
    "active": "d0000000-0000-0000-0000000000000001",
    "name": "d0000000-0000-0000-0000000000000002",
    "title": "d0000000-0000-0000-0000000000000003",
    "message": "d0000000-0000-0000-0000000000000004",
    "user": "d0000000-0000-0000-0000000000000005",
    "host": "d0000000-0000-0000-0000000000000006",
}


def _colliding_document() -> dict[str, Any]:
    """A synthetic document whose room and control sit under an owner-named key."""
    return {
        "lastModified": "2026-12-06T00:00:00Z",
        "rooms": {COLLIDING_KEY: {"name": SENTINEL}},
        "cats": {COLLIDING_KEY: {"name": SENTINEL}},
        "controls": {
            COLLIDING_KEY: {
                "uuidAction": COLLIDING_KEY,
                "name": SENTINEL,
                "type": "Switch",
                "room": COLLIDING_KEY,
                "cat": COLLIDING_KEY,
                "states": FLOOR_STATES,
            }
        },
        "messageCenter": {COLLIDING_KEY: {"uuid": UUID, "name": SENTINEL}},
    }


def _titled_room_structure() -> Any:
    """A structure holding a room subclass that grew a floor-named field."""
    from aioloxone.structure.model import Room, Structure

    @dataclass(frozen=True, slots=True, kw_only=True)
    class TitledRoom(Room):
        title: str = SENTINEL

    return Structure(rooms={UUID: TitledRoom(uuid=UUID, name=SENTINEL)})


def test_a_room_subclass_inside_a_structure_is_refused() -> None:
    """P.5b's probe: a room subclass that grew ``title``, held by the library's structure.

    Until P.5c the structure's lean dict published the title as plain data;
    P.5c marked it. A consumer record is not the library's, so the structure
    holding one has no shareable payload (fix round P.5d).
    """
    _assert_refused_everywhere(_titled_room_structure(), "TitledRoom")


def test_a_room_subclass_inside_a_snapshot_structure_is_refused() -> None:
    """The same room, one level further down: a snapshot's structure."""
    from aioloxone.contract import Snapshot

    _assert_refused_everywhere(Snapshot(structure=_titled_room_structure(), states={}), "TitledRoom")


def test_the_library_room_inside_a_structure_and_a_snapshot_is_marked() -> None:
    """The library's own records publish by their fields at every depth.

    A room in a structure, the same structure in a snapshot and the snapshot's
    state map: names marked, uuids readable, state uuids kept as keys.
    """
    from datetime import UTC, datetime

    from aioloxone.contract import Snapshot, StateValue
    from aioloxone.structure.model import Room, Structure

    structure = Structure(rooms={UUID: Room(uuid=UUID, name=SENTINEL)}, operating_modes={0: SENTINEL})
    state = StateValue(value=1.0, ts=datetime(2026, 12, 6, tzinfo=UTC), confirmed=True)
    snapshot = Snapshot(structure=structure, states={UUID: state})
    for payload in (
        redact(structure),
        redact(snapshot)["structure"],
        cast("list[Any]", redacted_payload([snapshot]))[0]["structure"],
    ):
        assert payload["rooms"][UUID] == {"uuid": UUID, "name": REDACTION_MARKER, "image": None, "default_rating": None}
        assert payload["operating_modes"] == {"0": REDACTION_MARKER}
        assert "index" not in payload
        assert SENTINEL not in json.dumps(payload)
    assert redact(snapshot)["states"] == {UUID: to_jsonable(state)}


def test_a_room_subclass_whose_lean_view_substitutes_a_value_is_refused() -> None:
    """P.5c finding 2's first probe: a registered record with its own substituted view.

    The P.5c walk used the view's keys to read the original attributes and
    published the image the view replaced. The shareable payload never asks
    a consumer's view: it refuses the record.
    """
    from aioloxone.structure.model import Room

    @dataclass(frozen=True, slots=True, kw_only=True)
    class GenericImageRoom(Room):
        def to_jsonable(self) -> dict[str, Any]:
            return {"uuid": self.uuid, "image": "generic.svg"}

    room = GenericImageRoom(uuid=UUID, name="x", image=SENTINEL)
    _assert_refused_everywhere(room, "GenericImageRoom")
    # The unredacted mode keeps its projection.
    assert to_jsonable(room) == {"uuid": UUID, "image": "generic.svg"}


def test_a_structure_subclass_whose_lean_view_filters_rooms_is_refused() -> None:
    """P.5c finding 2's second probe: a structure view that deliberately drops its rooms."""
    from aioloxone.structure.model import Room, Structure

    @dataclass(frozen=True, slots=True, kw_only=True)
    class RoomlessStructure(Structure):
        def to_jsonable(self) -> dict[str, Any]:
            view = Structure.to_jsonable(self)
            view["rooms"] = {}
            return view

    structure = RoomlessStructure(rooms={UUID: Room(uuid=UUID, name="x", image=SENTINEL)})
    _assert_refused_everywhere(structure, "RoomlessStructure")
    assert to_jsonable(structure)["rooms"] == {}


def test_an_object_with_its_own_view_is_refused_under_redact() -> None:
    """A non-dataclass ``to_jsonable()`` the library does not own has no shareable payload."""

    class OwnView:
        def to_jsonable(self) -> dict[str, Any]:
            return {"image": SENTINEL}

    _assert_refused_everywhere(OwnView(), "OwnView")
    assert to_jsonable(OwnView()) == {"image": SENTINEL}


def test_parsed_names_under_a_colliding_key_never_reach_the_payload() -> None:
    """A file key that spells an owner cannot take over the entry it keys."""
    structure = parse_structure(_colliding_document())
    payload = redact(structure)
    assert SENTINEL not in json.dumps(payload)
    assert payload["rooms"][COLLIDING_KEY]["name"] == REDACTION_MARKER
    assert payload["categories"][COLLIDING_KEY]["name"] == REDACTION_MARKER
    assert payload["all_controls"][COLLIDING_KEY]["name"] == REDACTION_MARKER
    assert payload["message_center"][COLLIDING_KEY]["name"] == REDACTION_MARKER
    # The control alone and the control inside its structure agree.
    assert payload["all_controls"][COLLIDING_KEY] == redact(structure.all_controls[COLLIDING_KEY])


def test_a_lean_view_under_a_colliding_key_keeps_its_section_owner() -> None:
    """Caller dicts keep the owner-hint rules, but an entry key never overrides its section."""
    structure = parse_structure(_colliding_document())
    payload = redact(structure.to_jsonable())
    assert SENTINEL not in json.dumps(payload)
    assert payload["rooms"][COLLIDING_KEY]["name"] == REDACTION_MARKER
    assert payload["all_controls"][COLLIDING_KEY]["name"] == REDACTION_MARKER
    assert payload["message_center"][COLLIDING_KEY]["name"] == REDACTION_MARKER


def test_the_integration_device_entry_of_a_colliding_control_carries_no_project_text() -> None:
    """Mirror of the integration's device diagnostics: the control entry of the structure payload.

    ``ha-loxone-miniserver`` takes ``redacted_payload(structure)["all_controls"][uuid]``
    for one device; that entry must hold no project text and must keep the
    state uuids, including the ones under floor-spelled state names.
    """
    structure = parse_structure(_colliding_document())
    control = structure.all_controls[COLLIDING_KEY]
    entry = cast("dict[str, Any]", redacted_payload(structure))["all_controls"][control.uuid]
    assert SENTINEL not in json.dumps(entry)
    assert entry["name"] == REDACTION_MARKER
    assert entry["room"]["name"] == REDACTION_MARKER
    assert entry["category"]["name"] == REDACTION_MARKER
    assert entry["uuid_action"] == COLLIDING_KEY
    assert entry["states"] == FLOOR_STATES


def test_real_control_states_publish_their_uuids_under_floor_spelled_names() -> None:
    """A state map's keys are Loxone state names; their uuid values stay readable."""
    document = _colliding_document()
    document["controls"] = {UUID: {**document["controls"][COLLIDING_KEY], "uuidAction": UUID}}
    structure = parse_structure(document)
    assert redact(structure)["all_controls"][UUID]["states"] == FLOOR_STATES
    assert redact(structure.all_controls[UUID])["states"] == FLOOR_STATES


def test_the_redacted_structure_keeps_the_lean_view_shape() -> None:
    """Redacted or not, a structure publishes the lean view's fields and never its index."""
    structure = parse_structure(_marked_names_document())
    plain = to_jsonable(structure)
    payload = redact(structure)
    assert payload.keys() == plain.keys() == structure.to_jsonable().keys()
    assert "index" not in payload
    assert "raw" not in payload
    assert payload["all_controls"][UUID].keys() == plain["all_controls"][UUID].keys()
    assert payload["rooms"][UUID].keys() == plain["rooms"][UUID].keys()


def test_a_structure_subclass_is_refused() -> None:
    """A consumer subclass of the structure resolves to its base's owner, and is refused.

    P.5c judged it by the structure's allow-list; a subclass can still filter
    or substitute what it holds, so fail-closed refuses it (fix round P.5d).
    """
    from aioloxone.structure.model import Room, Structure

    @dataclass(frozen=True, slots=True, kw_only=True)
    class NotedStructure(Structure):
        note: str = SENTINEL

    structure = NotedStructure(rooms={UUID: Room(uuid=UUID, name=SENTINEL)})
    assert owner_of(structure) == "structure"
    _assert_refused_everywhere(structure, "NotedStructure")


def test_the_entry_sections_are_the_structure_record_maps() -> None:
    """``holds_entries`` names exactly the structure's ``Mapping[str, <record>]`` fields."""
    import dataclasses
    import typing

    from aioloxone.structure.model import Structure

    hints = typing.get_type_hints(Structure)
    record_maps: set[str] = set()
    for field_ in fields(Structure):
        for candidate in (hints[field_.name], *typing.get_args(hints[field_.name])):
            args = typing.get_args(candidate)
            if len(args) == 2 and args[0] is str and dataclasses.is_dataclass(args[1]):
                record_maps.add(field_.name)
    assert record_maps == {"rooms", "categories", "controls", "all_controls", "message_center"}
    for name in record_maps:
        assert redaction.holds_entries(name), name
    for name in ("states", "operating_modes", "ms_info", "global_states", "uuid"):
        assert not redaction.holds_entries(name), name


# ---------------------------------------------------------------------------------------
# Fix round P.5d: entry keys are data, judged before the raw and whole-section rules
# ---------------------------------------------------------------------------------------

#: File keys spelled like the raw media-server section and the whole-document
#: blocks; the parser accepts any string entry key.
_SECTION_SPELLED_KEYS = ("mediaServer", "raw", "details")


def _section_keyed_document(key: str) -> dict[str, Any]:
    """A synthetic document whose room, category and control sit under ``key``."""
    document = _colliding_document()
    for section in ("rooms", "cats", "messageCenter"):
        document[section] = {key: document[section][COLLIDING_KEY]}
    control = {**document["controls"][COLLIDING_KEY], "uuidAction": key, "room": key, "cat": key}
    document["controls"] = {key: control}
    return document


@pytest.mark.parametrize("key", _SECTION_SPELLED_KEYS)
def test_a_control_keyed_like_a_raw_section_stays_a_control(key: str) -> None:
    """Mirror of the integration's device diagnostics for a control filed under ``mediaServer``.

    ``redacted_payload(structure)["all_controls"][uuid]`` must be the control's
    dict — names marked, state uuids intact — not one marker and not dropped
    (P.5c finding 3). The raw media-server section itself stays marked whole.
    """
    structure = parse_structure(_section_keyed_document(key))
    control = structure.all_controls[key]
    payload = cast("dict[str, Any]", redacted_payload(structure))
    entry = payload["all_controls"][control.uuid]
    assert isinstance(entry, dict)
    assert entry["name"] == REDACTION_MARKER
    assert entry["room"]["name"] == REDACTION_MARKER
    assert entry["category"]["name"] == REDACTION_MARKER
    assert entry["uuid_action"] == key
    assert entry["states"] == FLOOR_STATES
    for section in ("rooms", "categories", "controls", "message_center"):
        assert isinstance(payload[section][key], dict), section
        assert payload[section][key]["name"] == REDACTION_MARKER, section
    assert SENTINEL not in json.dumps(payload)
    # The caller's lean dict of the same structure is a plain document: it has
    # no class to say the entry is a control, so the raw and whole-section
    # rules keep applying to it (fix round P.5e) — marked whole or left out,
    # never published.
    lean = redact(structure.to_jsonable())
    assert lean["all_controls"].get(key) == _PLAIN_SECTION_RESULT[key](structure.to_jsonable()["all_controls"][key])
    assert SENTINEL not in json.dumps(lean)


def _every_leaf_marked(value: object) -> object:
    """The test's own oracle for a raw personal section: same shape, every leaf the marker."""
    if isinstance(value, dict):
        return {key: _every_leaf_marked(item) for key, item in value.items() if key not in {"raw", "details"}}
    if isinstance(value, list):
        return [_every_leaf_marked(item) for item in value]
    return REDACTION_MARKER


#: What a plain document's entry under each section-spelled key becomes: the
#: media-server spelling marks every leaf, the raw-block spellings drop it.
_PLAIN_SECTION_RESULT: dict[str, Any] = {
    "mediaServer": _every_leaf_marked,
    "raw": lambda _entry: None,
    "details": lambda _entry: None,
}

#: Private hosts, one per section-spelled entry key of a plain document.
_PRIVATE_HOSTS = {key: f"PRIVATE-HOST-{key}-SENTINEL" for key in _SECTION_SPELLED_KEYS}


def _plain_section_keyed_document() -> dict[str, Any]:
    """P.5d review finding 1's probe: a raw document whose controls are keyed like raw sections."""
    return {
        "controls": {
            key: {"uuidAction": key, "name": SENTINEL, "type": "Switch", "host": host, "states": {"active": UUID}}
            for key, host in _PRIVATE_HOSTS.items()
        },
        "mediaServer": {"aa:bb": {"host": SENTINEL}},
    }


def test_a_plain_document_keeps_the_raw_section_rules_under_entry_keys() -> None:
    """P.5d review finding 1: plain documents keep P.5c's whole-section and raw-block rules.

    A raw recording is plain data. Under ``controls`` a key spelled
    ``mediaServer`` is still the media-server section (every leaf marked),
    and keys spelled ``raw`` or ``details`` are still left out. P.5d published
    all three private hosts verbatim through both serializers.
    """
    document = _plain_section_keyed_document()
    for shareable in (redacted_payload, lambda obj: to_jsonable(obj, redact=True)):
        payload = cast("dict[str, Any]", shareable(document))
        controls = payload["controls"]
        assert controls["mediaServer"] == _every_leaf_marked(document["controls"]["mediaServer"])
        assert "raw" not in controls
        assert "details" not in controls
        assert payload["mediaServer"] == {"aa:bb": {"host": REDACTION_MARKER}}
        rendered = json.dumps(payload)
        for host in _PRIVATE_HOSTS.values():
            assert host not in rendered
        assert SENTINEL not in rendered


def test_the_raw_media_server_section_is_still_marked_whole() -> None:
    """The whole-section rule keeps applying to the actual raw ``mediaServer`` section."""
    document = {"mediaServer": {"aa:bb": {"host": SENTINEL, "nested": [SENTINEL, {"x": SENTINEL}]}}}
    payload = redact(document)
    assert payload == {
        "mediaServer": {"aa:bb": {"host": REDACTION_MARKER, "nested": [REDACTION_MARKER, {"x": REDACTION_MARKER}]}}
    }


# ---------------------------------------------------------------------------------------
# Fix round P.5e: registration by class identity, exact built-ins, no descriptor runs
# ---------------------------------------------------------------------------------------


def test_a_consumer_target_subclass_labelled_with_the_library_module_is_refused() -> None:
    """P.5d review finding 2: a class's module label does not make it the library's.

    A consumer ``Target`` subclass whose ``__module__`` names the contract
    module went through as a target in P.5d and published its metadata.
    Registration is by class identity now.
    """

    @dataclass(frozen=True, slots=True, kw_only=True)
    class LabelledTarget(Target):
        metadata: dict[str, Any]

    LabelledTarget.__module__ = "aioloxone.contract"
    record = LabelledTarget(host="h.invalid", port=1, metadata={"private": SENTINEL})
    _assert_refused_everywhere(record, "LabelledTarget")


def test_a_consumer_room_labelled_with_the_library_module_is_refused_inside_a_snapshot() -> None:
    """P.5d review finding 2's second probe: a labelled room in a typed room map, in a snapshot."""
    from aioloxone.contract import Snapshot
    from aioloxone.structure.model import Room, Structure

    @dataclass(frozen=True, slots=True, kw_only=True)
    class LabelledRoom(Room):
        pass

    LabelledRoom.__module__ = "aioloxone.structure.model"
    LabelledRoom.__qualname__ = "Room"
    room = LabelledRoom(uuid=UUID, name="x", image=SENTINEL)
    snapshot = Snapshot(structure=Structure(rooms={UUID: room}), states={})
    _assert_refused_everywhere(snapshot, "LabelledRoom")


#: Consumer containers and scalars whose own view would leave the private value
#: out; the shareable walk published the value through the built-in data paths
#: until fix round P.5e (review finding 3).
class _ViewDict(dict[str, Any]):
    def to_jsonable(self) -> dict[str, Any]:
        return {}


class _ViewList(list[Any]):
    def to_jsonable(self) -> list[Any]:
        return []


class _ViewTuple(tuple[Any, ...]):
    __slots__ = ()

    def to_jsonable(self) -> list[Any]:
        return []


class _ViewStr(str):
    __slots__ = ()

    def to_jsonable(self) -> str:
        return ""


class _PlainSubDict(dict[str, Any]):
    """A dict subclass with no view at all: still not an exact built-in."""


class _ForeignMapping(Mapping[str, Any]):
    """A ``Mapping`` that is not a dict; its ``__getitem__`` must never run."""

    def __init__(self, inner: dict[str, Any]) -> None:
        self._inner = inner
        self.reads = 0

    def __getitem__(self, key: str) -> Any:
        self.reads += 1
        return self._inner[key]

    def __iter__(self) -> Iterator[str]:
        self.reads += 1
        return iter(self._inner)

    def __len__(self) -> int:
        return len(self._inner)


def _custom_value(name: str) -> object:
    """Build the consumer value ``name`` names, each holding the private sentinel."""
    from aioloxone.structure.model import Room

    values: dict[str, Any] = {
        "_ViewDict": lambda: _ViewDict(private=SENTINEL),
        "_ViewList": lambda: _ViewList([SENTINEL]),
        "_ViewTuple": lambda: _ViewTuple((SENTINEL,)),
        "_ViewStr": lambda: _ViewStr(SENTINEL),
        "_PlainSubDict": lambda: _PlainSubDict(private=SENTINEL),
        "_ForeignMapping": lambda: _ForeignMapping({UUID: Room(uuid=UUID, name=SENTINEL, image=SENTINEL)}),
    }
    return values[name]()


@pytest.mark.parametrize(
    "name", ["_ViewDict", "_ViewList", "_ViewTuple", "_ViewStr", "_PlainSubDict", "_ForeignMapping"]
)
def test_a_custom_container_or_scalar_is_refused_before_its_data_is_read(name: str) -> None:
    """P.5d review finding 3: exact built-ins only, refused before any data path."""
    value = _custom_value(name)
    _assert_refused_everywhere(value, name)
    if isinstance(value, _ForeignMapping):
        assert value.reads == 0


def test_the_exact_built_ins_and_the_parsers_read_only_views_still_publish() -> None:
    """The type check keeps plain wrappers and the model's own representations."""
    from types import MappingProxyType

    plain = {"a": [1, 2.5, True, None, "x"], "b": (1,), "c": MappingProxyType({"d": "e"})}
    assert redact(plain) == {"a": [1, 2.5, True, None, "x"], "b": [1], "c": {"d": "e"}}
    structure = parse_structure(_marked_names_document())
    assert isinstance(structure.rooms, MappingProxyType)
    assert SENTINEL not in json.dumps(redact(structure))


class _DescriptorView:
    """``to_jsonable`` behind a descriptor whose evaluation raises with a value in it."""

    runs = 0

    @property
    def to_jsonable(self) -> Any:
        type(self).runs += 1
        raise TypeError(SENTINEL)


def test_a_descriptor_backed_view_is_never_executed_and_never_quoted() -> None:
    """P.5d review finding 4: asking for a lean view runs no consumer descriptor.

    The redacted APIs refuse the class by name at every depth; the unredacted
    walk does not treat a descriptor as a view and refuses the object as
    outside the contract. The descriptor never runs, so its message — and
    the value in it — never reaches the error.
    """
    _DescriptorView.runs = 0
    _assert_refused_everywhere(_DescriptorView(), "_DescriptorView")
    for wrapped in (_DescriptorView(), {"x": [_DescriptorView()]}):
        with pytest.raises(TypeError, match="_DescriptorView is not part of the contract") as refused:
            to_jsonable(wrapped)
        assert SENTINEL not in str(refused.value)
        assert SENTINEL not in repr(refused.value.args)
    assert _DescriptorView.runs == 0


def test_the_record_registry_is_every_library_record_with_a_registered_owner() -> None:
    """The identity registry and the owner tables describe the same records.

    Every dataclass defined in an ``aioloxone`` module whose owner is
    registered — apart from the two refused in every mode — is in the
    registry, and the registry holds nothing else.
    """
    import importlib
    import inspect

    import aioloxone
    from aioloxone import contract

    root = Path(aioloxone.__file__).parent
    found: set[type] = set()
    for path in sorted(root.rglob("*.py")):
        parts = path.relative_to(root.parent).with_suffix("").parts
        if parts[-1] == "__main__":
            continue
        module = importlib.import_module(".".join(parts[:-1] if parts[-1] == "__init__" else parts))
        for value in vars(module).values():
            if inspect.isclass(value) and value.__module__ == module.__name__ and is_dataclass(value):
                owner = owner_of(object.__new__(value))
                if redaction.has_registered_owner(owner) and not redaction.refuses_serialisation(owner):
                    found.add(value)
    assert contract._library_records() == found  # noqa: SLF001 - the registry is private on purpose


def test_a_foreign_object_and_a_set_keep_their_own_refusals_under_redact() -> None:
    """The type check passes exact sets and unknown plain objects on to their own refusals.

    A set keeps CG-2's ordering message and an object outside the contract
    keeps the contract message, at depth too: the exact-type check only
    changes what it refuses, not those messages.
    """

    class Foreign:
        pass

    for shareable in (redacted_payload, lambda obj: to_jsonable(obj, redact=True)):
        with pytest.raises(TypeError, match="order is not deterministic"):
            shareable({"x": {SENTINEL}})
        with pytest.raises(TypeError, match="Foreign is not part of the contract") as refused:
            shareable([Foreign()])
        assert SENTINEL not in str(refused.value)


# Fix round L.8: dataclass data types, uncallable views and mapping keys
# -----------------------------------------------------------------------


@dataclass
class _DataclassDict(dict[str, Any]):
    """A ``@dataclass`` subclass of ``dict``: the decorator does not make it data."""


@dataclass
class _DataclassList(list[Any]):
    """A ``@dataclass`` subclass of ``list``."""


@dataclass
class _DataclassTuple(tuple[Any, ...]):
    """A ``@dataclass`` subclass of ``tuple``."""

    __slots__ = ()


@dataclass
class _DataclassStr(str):
    """A ``@dataclass`` subclass of ``str``."""

    __slots__ = ()


@dataclass
class _DataclassStates(Mapping[str, Any]):
    """A ``@dataclass`` ``Mapping`` whose ``__getitem__`` carries the state text."""

    inner: dict[str, Any]
    reads: int = 0

    def __getitem__(self, key: str) -> Any:
        self.reads += 1
        return self.inner[key]

    def __iter__(self) -> Iterator[str]:
        self.reads += 1
        return iter(self.inner)

    def __len__(self) -> int:
        return len(self.inner)


def _dataclass_data_types() -> dict[str, object]:
    """Build one ``@dataclass`` value per data base, each carrying the private sentinel."""
    as_dict = _DataclassDict()
    as_dict["private"] = SENTINEL
    as_list = _DataclassList()
    as_list.append(SENTINEL)
    return {
        "_DataclassDict": as_dict,
        "_DataclassList": as_list,
        "_DataclassTuple": tuple.__new__(_DataclassTuple, (SENTINEL,)),
        "_DataclassStr": str.__new__(_DataclassStr, SENTINEL),
    }


@pytest.mark.parametrize("name", ["_DataclassDict", "_DataclassList", "_DataclassTuple", "_DataclassStr"])
def test_a_dataclass_of_a_custom_data_type_is_refused_before_its_data_is_read(name: str) -> None:
    """L.8 item 1: ``@dataclass`` must not turn a custom container or scalar into data.

    ``is_dataclass`` used to answer before the exact-type check, so a dataclass
    ``dict``, ``list``, ``tuple`` or ``str`` fell through to the built-in data
    paths and published the value — in both shareable APIs, at any depth. A
    dataclass is one of the walk's record shapes only when it is also not a
    data type: the type check comes first now, whatever the decorator says.
    """
    _assert_refused_everywhere(_dataclass_data_types()[name], name)


def test_a_dataclass_mapping_inside_a_record_is_refused_before_its_getitem_runs() -> None:
    """L.8 item 1's second half: a dataclass ``Mapping`` as ``Snapshot.states``.

    The review's probe passed a dataclass with a routine cached state map as a
    snapshot's states, and the walk read ``__getitem__`` and published the
    state text. Nested inside a built-in record, the mapping is refused by
    class before any of its data is read.
    """
    from aioloxone.contract import Snapshot
    from aioloxone.structure.model import Structure

    states = _DataclassStates(inner={UUID: SENTINEL})
    snapshot = Snapshot(structure=Structure(), states=states)
    _assert_refused_everywhere(snapshot, "_DataclassStates")
    assert states.reads == 0


#: Views the walk could not call a second time: a property returns a fresh
#: callable on every read, so the unredacted walk published the dataclass's own
#: fields instead of the shape the property names (fix round L.8, item 2).
_VIEW_RUNS: list[str] = []


@dataclass(frozen=True)
class _PropertyViewRecord:
    """A dataclass whose ``to_jsonable`` is a property, not a plain method."""

    label: str

    @property
    def to_jsonable(self) -> Any:
        _VIEW_RUNS.append("property")
        return lambda: {"shape": "only"}


@pytest.mark.parametrize("wrapper", [lambda record: record, lambda record: {"x": record}, lambda record: [record]])
def test_a_declared_but_uncallable_view_is_refused_in_both_modes(wrapper: Any) -> None:
    """L.8 item 2: a property-backed view is refused before the dataclass fallback.

    The static lookup correctly never runs the descriptor, but returning "no
    view" let the unredacted walk treat the object as an ordinary dataclass and
    publish the field the view exists to keep out; redacted mode refused it.
    Both modes refuse it now, the property never runs, and the refusal names
    only the class.
    """
    _VIEW_RUNS.clear()
    record = _PropertyViewRecord(label=SENTINEL)
    _assert_refused_everywhere(wrapper(record), "_PropertyViewRecord")
    with pytest.raises(TypeError, match="_PropertyViewRecord is not part of the contract") as refused:
        to_jsonable(wrapper(record))
    assert SENTINEL not in str(refused.value)
    assert SENTINEL not in repr(refused.value.args)
    assert _VIEW_RUNS == []


@dataclass(frozen=True)
class _NoneViewRecord:
    """A dataclass that declares ``to_jsonable = None`` explicitly."""

    label: str
    to_jsonable: ClassVar[None] = None


@dataclass(frozen=True)
class _PlainRecord:
    """The control: an ordinary dataclass with no ``to_jsonable`` declaration."""

    label: str


def test_an_explicit_none_view_is_a_declaration_and_is_refused() -> None:
    """Review L.8: ``to_jsonable = None`` declares a view that cannot be called.

    The lookup's missing-attribute default used to be ``None`` too, so the
    explicit declaration took the absent path and the unredacted walk
    published the dataclass's fields. An ordinary dataclass is still walked.
    """
    record = _NoneViewRecord(label=SENTINEL)
    with pytest.raises(TypeError, match="_NoneViewRecord is not part of the contract") as by_default:
        to_jsonable(record)
    with pytest.raises(TypeError, match="_NoneViewRecord is not part of the contract") as unredacted:
        to_jsonable(record, redact=False)
    for refused in (by_default, unredacted):
        assert SENTINEL not in str(refused.value)
    assert to_jsonable(_PlainRecord(label="shown")) == {"label": "shown"}


#: Key display forms that are consumer code: each one records that the walk
#: asked it, so a leak can be told from a refusal that never formatted the key.
_KEY_FORMATS: list[str] = []


class _KeyStr(str):
    """A ``str`` subclass key whose display form is the private sentinel."""

    __slots__ = ()

    def __str__(self) -> str:
        _KEY_FORMATS.append("str")
        return SENTINEL


class _KeyIntEnum(IntEnum):
    """An ``int``-valued enum key with its own ``__str__`` and ``__format__``."""

    MODE = 1

    def __str__(self) -> str:
        _KEY_FORMATS.append("str")
        return SENTINEL

    def __format__(self, spec: str) -> str:
        _KEY_FORMATS.append("format")
        return SENTINEL


def test_a_published_mapping_key_takes_the_exact_type_check() -> None:
    """L.8 item 3: keys that will be published are judged by exact type too.

    A ``str`` subclass key travelled as itself, and an ``int`` enum key was
    formatted by the consumer's ``__format__`` — publishing a private label as
    the key of an otherwise marked payload. The same held for a typed record's
    entries map, for a mapping whose values are marked whole and for the raw
    personal section, which all format keys. Exact ``str`` and ``int`` keys
    behave as before.
    """
    from aioloxone.contract import Snapshot
    from aioloxone.structure.model import Structure

    _KEY_FORMATS.clear()
    keyed: dict[str, object] = {
        "_KeyStr as a plain key": {_KeyStr(UUID): 1},
        "_KeyIntEnum as a plain key": {_KeyIntEnum.MODE: SENTINEL},
        "_KeyStr in a snapshot's states": Snapshot(structure=Structure(), states={_KeyStr(UUID): 1}),  # type: ignore[dict-item]
        "_KeyIntEnum under operating_modes": {"operating_modes": {_KeyIntEnum.MODE: SENTINEL}},
        "_KeyStr in the raw personal section": {"mediaServer": {_KeyStr("host"): SENTINEL}},
    }
    for label, value in keyed.items():
        for shareable in (redacted_payload, lambda obj: to_jsonable(obj, redact=True)):
            with pytest.raises(TypeError, match="has no registered redaction owner") as refused:
                shareable(value)
            message = str(refused.value)
            assert SENTINEL not in message, label
            assert "_KeyStr" in message or "_KeyIntEnum" in message, label
    assert _KEY_FORMATS == []

    plain = {"a": 1, 2: [3], "b": {4: "x"}}
    published = cast("dict[str, Any]", redacted_payload(plain))
    assert published == {"a": 1, "2": [3], "b": {"4": "x"}}
    assert all(type(key) is str for key in published)
    assert redacted_payload({"operating_modes": {3: SENTINEL}}) == {"operating_modes": {"3": REDACTION_MARKER}}
