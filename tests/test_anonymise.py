"""The anonymiser: deterministic, shape-keeping, and loud when an original survives.

Every input here is synthetic: the shipped synthetic house plus personal
fields invented for this file. No real structure file, capture, serial,
address or name is used (``AGENTS.md`` rule 2).
"""

from __future__ import annotations

import copy
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from aioloxone.anonymise import ANONYMISER_TOOL, ANONYMISER_VERSION, Anonymiser, AnonymiserError, AnonymiserLeakError
from aioloxone.controls import CONTROL_TYPES
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.tables import (
    DaytimerTableEntry,
    StateEntry,
    TextEntry,
    WeatherTableEntry,
    decode_text_table,
    decode_value_table,
)
from aioloxone.redaction import REDACTION_MARKER
from aioloxone.testing.encoding import (
    encode_daytimer_table,
    encode_header,
    encode_text_table,
    encode_value_table,
    encode_weather_table,
    uuid_to_bytes_le,
)
from anonymise_spec_states import documented_states as spec_states

HOUSE = Path(__file__).parent / "fixtures" / "structure" / "synthetic-house.json"
DEVICE_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{16}$")

# Synthetic personal data: invented for this file, never a real value.
SERIAL = "504F94C0FFEE"
MAC_UUID = "0a0b0c0d-0e0f-1011-ffff504f94c0ffee"
PERSONAL = {
    "project": "Villa Synthetica",
    "location": "Synthstraat 7, 9999 Nergens",
    "ms_name": "Synthserver Kelder",
    "user": "alice-synthetica",
    "room": "Keuken Synthetica",
    "category": "Verlichting Synthetica",
    "control": "Plafondlamp Synthetica",
    "mode": "Vakantie Synthetica",
    "local_ip": "10.77.0.42",
    "email": "alice@synthetica.invalid",
}
NFC_UUID = "aa07525c-0d31-908a-2d2e8a7793a22f69"
PARENT_UUID = "0b0c0d0e-0f10-1112-1314151617181920"
#: The top-level sections SR-3.10 describes; every other one is dropped (WP-P.11c).
DOCUMENTED_SECTIONS = frozenset(
    {
        "lastModified",
        "msInfo",
        "globalStates",
        "operatingModes",
        "rooms",
        "cats",
        "controls",
        "messageCenter",
        "weatherServer",
    }
)
#: The documented globalStates members (SR-3.3).
DOCUMENTED_GLOBALS = frozenset(
    {
        "sunrise",
        "sunset",
        "favColorSequences",
        "favColors",
        "notifications",
        "miniserverTime",
        "liveSearch",
        "modifications",
    }
)
#: The documented state words per control type, read from the controls spec itself (the test's own oracle).
SPEC_STATES = spec_states(Path(__file__).resolve().parents[1] / "docs" / "spec" / "controls", CONTROL_TYPES)


def house() -> dict[str, Any]:
    """The shipped synthetic house with this file's personal fields on top."""
    document: dict[str, Any] = json.loads(HOUSE.read_text(encoding="utf-8"))
    info = document["msInfo"]
    info.update(
        {
            "serialNr": SERIAL,
            "projectName": PERSONAL["project"],
            "location": PERSONAL["location"],
            "msName": PERSONAL["ms_name"],
            "localUrl": f"http://{PERSONAL['local_ip']}:80",
            "remoteUrl": f"https://dns.loxonecloud.com/{SERIAL}",
            "hostname": "synthserver-kelder",
            "swVersion": "17.2.8.28",
        }
    )
    info["currentUser"].update({"name": PERSONAL["user"], "uuid": MAC_UUID})
    room_uuid = next(iter(document["rooms"]))
    document["rooms"][room_uuid]["name"] = PERSONAL["room"]
    cat_uuid = next(iter(document["cats"]))
    document["cats"][cat_uuid]["name"] = PERSONAL["category"]
    document["operatingModes"] = {"0": PERSONAL["mode"]}
    document["controls"][PARENT_UUID] = {
        "name": PERSONAL["control"],
        "type": "LightControllerV2",
        "uuidAction": PARENT_UUID,
        "room": room_uuid,
        "cat": cat_uuid,
        "defaultRating": 0,
        "isSecured": False,
        "details": {"note": f"mail {PERSONAL['email']} or 50:4F:94:C0:FF:EE in {PERSONAL['room']}"},
        "states": {"activeMoods": "0b0c0d0e-0f10-1112-1314151617181921"},
        "subControls": {
            f"{PARENT_UUID}/AI1": {
                "name": "Sub Synthetica",
                "type": "Dimmer",
                "uuidAction": f"{PARENT_UUID}/AI1",
                "states": {"position": "0b0c0d0e-0f10-1112-1314151617181922"},
            }
        },
    }
    return document


def originals() -> list[str]:
    return [*PERSONAL.values(), SERIAL, SERIAL.lower(), "50:4F:94:C0:FF:EE", "synthserver-kelder", MAC_UUID]


def all_uuids(document: object) -> set[str]:
    return set(re.findall(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{16}", json.dumps(document)))


def table(message_type: MessageType, body: bytes) -> bytes:
    return encode_header(message_type, body) + body


# --------------------------------------------------------------------------- structure


def test_the_same_seed_gives_byte_identical_output_and_another_seed_does_not() -> None:
    first = json.dumps(Anonymiser(7).structure(house()))
    second = json.dumps(Anonymiser(7).structure(house()))
    other = json.dumps(Anonymiser(8).structure(house()))

    assert first == second
    assert first != other
    assert json.dumps(Anonymiser("7").structure(house())) != first  # the seed's type is part of the key


def test_the_input_document_is_never_mutated() -> None:
    document = house()
    before = copy.deepcopy(document)

    Anonymiser(1).structure(document)

    assert document == before


def test_no_personal_field_survives_and_the_self_check_agrees() -> None:
    anonymiser = Anonymiser(1, firmware="17.2.8.28")
    out = anonymiser.structure(house())
    text = json.dumps(out, ensure_ascii=False)

    for original in originals():
        assert original not in text
    assert "synthetica" not in text.lower()
    info = out["msInfo"]
    assert info["latitude"] == 0
    assert info["longitude"] == 0
    assert info["altitude"] == 0
    assert info["localUrl"].endswith(".example.invalid")
    assert info["swVersion"] == "17.2.8.28"  # the probe's own firmware text is not an address
    anonymiser.self_check(out)


def test_names_become_pseudonyms_of_their_kind() -> None:
    out = Anonymiser(1).structure(house())

    room_names = {room["name"] for room in out["rooms"].values()}
    cat_names = {cat["name"] for cat in out["cats"].values()}
    assert all(name.startswith("Room ") for name in room_names)
    assert all(name.startswith("Category ") for name in cat_names)
    assert all(control["name"].startswith("Control ") for control in out["controls"].values())
    assert out["msInfo"]["projectName"].startswith("Project ")
    assert out["msInfo"]["location"].startswith("Location ")
    assert out["msInfo"]["msName"].startswith("Miniserver ")
    assert out["msInfo"]["currentUser"]["name"].startswith("User ")
    assert out["operatingModes"]["0"].startswith("Mode ")


def test_every_uuid_keeps_the_loxone_shape_and_no_original_uuid_survives() -> None:
    document = house()
    out = Anonymiser(1).structure(document)

    for control in document["controls"].values():  # a details block is left out (WP-P.11a)
        control.pop("details", None)
        for sub in control.get("subControls", {}).values():
            sub.pop("details", None)
    before = {uuid.lower() for uuid in all_uuids(document)}
    after = {uuid.lower() for uuid in all_uuids(out)}
    assert after
    assert all(DEVICE_UUID.match(uuid) for uuid in after)
    assert not before & after
    assert len(after) == len(before)  # one-to-one


def test_sub_control_keys_stay_attached_to_their_remapped_parent() -> None:
    anonymiser = Anonymiser(1)
    out = anonymiser.structure(house())

    parent = anonymiser.uuid(PARENT_UUID)
    control = out["controls"][parent]
    assert control["uuidAction"] == parent
    assert list(control["subControls"]) == [f"{parent}/AI1"]
    assert control["subControls"][f"{parent}/AI1"]["uuidAction"] == f"{parent}/AI1"


def test_the_mac_block_of_a_uuid_keeps_its_prefix_and_follows_the_serial() -> None:
    anonymiser = Anonymiser(1)
    out = anonymiser.structure(house())

    mapped = anonymiser.uuid(MAC_UUID)
    fake_serial = out["msInfo"]["serialNr"]
    assert re.fullmatch(r"504F94[0-9A-F]{6}", fake_serial)
    assert fake_serial != SERIAL
    assert mapped.endswith("ffff" + fake_serial.lower())


@pytest.mark.parametrize(
    "value",
    [
        "0f1e5a17-1001-4a01-a1b2c3d4e5f61001",  # Loxone device shape
        "0f1e5a17-1001-4a01-a1b2-c3d4e5f61001",  # RFC 4122 shape
        "0f1e5a17-1001-4a01-a1b2-c3d4e5f61001ab12cd",  # the kit's 8-4-4-4-18 shape
        "0F1E5A17-1001-4A01-A1B2C3D4E5F61001",
    ],
)
def test_uuid_keeps_the_shape_it_was_given(value: str) -> None:
    mapped = Anonymiser(1).uuid(value)

    assert [len(group) for group in mapped.split("-")] == [len(group) for group in value.split("-")]
    assert mapped != value.lower()
    assert mapped == mapped.lower()


def test_uuid_is_case_insensitive_and_the_nil_uuid_stays() -> None:
    anonymiser = Anonymiser(1)
    lower = "0f1e5a17-1001-4a01-a1b2c3d4e5f61001"

    assert anonymiser.uuid(lower.upper()) == anonymiser.uuid(lower)
    assert anonymiser.uuid("00000000-0000-0000-0000000000000000") == "00000000-0000-0000-0000000000000000"


@pytest.mark.parametrize("value", ["", "not-a-uuid", "0f1e5a17-1001-4a01-a1b2c3d4e5f6100"])
def test_uuid_refuses_what_is_not_a_uuid(value: str) -> None:
    with pytest.raises(AnonymiserError):
        Anonymiser(1).uuid(value)


def test_free_text_loses_emails_macs_cloud_hosts_and_known_names() -> None:
    anonymiser = Anonymiser(1)
    document = house()
    out = anonymiser.structure(document)
    assert "details" not in out["controls"][anonymiser.uuid(PARENT_UUID)]  # WP-P.11a: left out whole

    reply = anonymiser.frame(ll("jdev/sps/io/x/info", document["controls"][PARENT_UUID]["details"]["note"]))
    assert isinstance(reply, str)
    note = json.loads(reply)["LL"]["value"]
    assert "@example.invalid" in note
    assert re.search(r"50:4F:94:[0-9A-F]{2}:[0-9A-F]{2}:[0-9A-F]{2}", note)
    assert "Room " in note
    assert "C0:FF:EE" not in note


def test_the_report_counts_and_never_names_an_original() -> None:
    anonymiser = Anonymiser(1)
    anonymiser.structure(house())

    report = anonymiser.report()
    counts = report.as_dict()
    assert counts["uuids"] > 0
    assert counts["names"] > 0
    assert counts["serials"] >= 1
    assert counts["coordinates"] == 3
    rendered = report.summary() + json.dumps(counts)
    for original in originals():
        assert original not in rendered
    assert ANONYMISER_TOOL == "aioloxone.anonymise"
    assert ANONYMISER_VERSION


def test_an_empty_report_says_so() -> None:
    assert Anonymiser(1).report().summary() == "nothing replaced"


# --------------------------------------------------------------------------- self-check


def test_the_self_check_fails_loudly_on_the_raw_input_without_printing_it() -> None:
    anonymiser = Anonymiser(1)
    anonymiser.structure(house())

    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(house())

    message = str(caught.value)
    assert "name" in caught.value.hits
    assert "uuid" in caught.value.hits
    assert "serial" in caught.value.hits
    for original in originals():
        assert original not in message


@pytest.mark.parametrize(
    ("leak", "kind"),
    [
        ({"note": "near Keuken Synthetica"}, "name"),
        ({"name": "Vakantie Synthetica"}, "name"),
        ({"ip": "see 10.77.0.42"}, "ip"),
        ({"link": "50-4f-94-c0-ff-ee"}, "mac"),
        ({"mail": "alice@synthetica.invalid"}, "email"),
        ({"ref": "0b0c0d0e-0f10-1112-1314151617181920/AI1"}, "uuid"),
        ('{"text": "Plafondlamp Synthetica"}', "name"),
        ("not json: synthserver-kelder", "host"),
    ],
)
def test_the_self_check_finds_each_kind_of_original(leak: object, kind: str) -> None:
    anonymiser = Anonymiser(1)
    anonymiser.structure(house())

    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(leak)
    assert kind in caught.value.hits


def test_a_name_that_is_also_a_protocol_word_is_not_a_false_alarm() -> None:
    document = house()
    room_uuid = next(iter(document["rooms"]))
    document["rooms"][room_uuid]["name"] = "Switch"  # also a control type
    anonymiser = Anonymiser(1)
    out = anonymiser.structure(document)

    assert out["rooms"][anonymiser.uuid(room_uuid)]["name"].startswith("Room ")
    anonymiser.self_check(out)  # the type value "Switch" is vocabulary, not a leak
    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check({"rooms": {"x": {"name": "Switch"}}})  # but never in a name position


def test_a_short_name_is_only_a_leak_as_a_whole_value() -> None:
    document = house()
    room_uuid = next(iter(document["rooms"]))
    document["rooms"][room_uuid]["name"] = "WC"
    anonymiser = Anonymiser(1)
    anonymiser.structure(document)

    anonymiser.self_check({"note": "AWCB"})
    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check({"note": "WC"})


# --------------------------------------------------------------------------- binary frames


def anonymised_house() -> tuple[Anonymiser, dict[str, Any]]:
    anonymiser = Anonymiser(3)
    document = house()
    anonymiser.structure(document)
    return anonymiser, document


def nfc_state(document: dict[str, Any], name: str) -> str:
    state: str = document["controls"][NFC_UUID]["states"][name]
    return state


def test_a_value_table_is_remapped_and_drops_credential_records() -> None:
    anonymiser, document = anonymised_house()
    credential = nfc_state(document, "lastcode")
    plain = "0b0c0d0e-0f10-1112-1314151617181922"
    frame = table(
        MessageType.VALUE_TABLE,
        encode_value_table([StateEntry(uuid=plain, value=42.5), StateEntry(uuid=credential, value=1234.0)]),
    )

    out = anonymiser.frame(frame)

    assert isinstance(out, bytes)
    assert out[1] == MessageType.VALUE_TABLE
    assert int.from_bytes(out[4:8], "little") == len(out) - 8 == 24
    assert decode_value_table(out[8:]) == [StateEntry(uuid=anonymiser.uuid(plain), value=42.5)]
    assert anonymiser.report().as_dict()["credential_records"] == 1
    anonymiser.self_check(out)


def test_a_text_table_drops_nfc_codes_keeps_numbers_and_hides_free_text() -> None:
    anonymiser, document = anonymised_house()
    code, tag = nfc_state(document, "lastcode"), nfc_state(document, "lasttag")
    first, second = "0b0c0d0e-0f10-1112-1314151617181922", "0b0c0d0e-0f10-1112-1314151617181921"
    icon = "0f1e5a17-1001-4a01-a1b2c3d4e5f61001"
    body = encode_text_table(
        [
            TextEntry(uuid=code, icon_uuid=icon, text="975310"),
            TextEntry(uuid=tag, icon_uuid=icon, text="04A1B2C3D4"),
            TextEntry(uuid=first, icon_uuid=icon, text="21.5°C"),
            TextEntry(uuid=second, icon_uuid=icon, text="Alice came home to Keuken Synthetica"),
        ]
    )

    out = anonymiser.frame(table(MessageType.TEXT_TABLE, body))

    assert isinstance(out, bytes)
    entries = decode_text_table(out[8:])
    assert [entry.uuid for entry in entries] == [anonymiser.uuid(first), anonymiser.uuid(second)]
    assert entries[0].text == "21.5°C"
    assert entries[0].icon_uuid == anonymiser.uuid(icon)
    assert entries[1].text.startswith("Text ")
    assert b"975310" not in out
    assert b"Synthetica" not in out
    anonymiser.self_check(out)


@pytest.mark.parametrize("text", ["", "21", "21.5°C", "3 kWh", "12:30", "-4.0 %", "1.013 hPa", "230 V", "1,5 m³/h"])
def test_short_unit_texts_are_kept(text: str) -> None:
    anonymiser, _ = anonymised_house()
    # WP-P.11c: a text is kept only for a documented state (the sub-control Dimmer's ``position``).
    body = encode_text_table([TextEntry(uuid=PLAIN_STATE, icon_uuid=PARENT_UUID, text=text)])

    out = anonymiser.frame(table(MessageType.TEXT_TABLE, body))

    assert isinstance(out, bytes)
    assert decode_text_table(out[8:])[0].text == text


def test_daytimer_and_weather_tables_are_remapped_value_for_value() -> None:
    anonymiser, _ = anonymised_house()
    daytimer = encode_daytimer_table([DaytimerTableEntry(uuid=PARENT_UUID, default_value=1.5, timers=())])
    weather = encode_weather_table(
        [WeatherTableEntry(uuid=PARENT_UUID, last_update=datetime(2026, 1, 1, tzinfo=UTC), forecasts=())]
    )
    mapped = uuid_to_bytes_le(anonymiser.uuid(PARENT_UUID))

    for message_type, body in ((MessageType.DAYTIMER_TABLE, daytimer), (MessageType.WEATHER_TABLE, weather)):
        out = anonymiser.frame(table(message_type, body))
        assert isinstance(out, bytes)
        assert out[8:24] == mapped
        assert out[24:] == body[16:]
        anonymiser.self_check(out)


def test_header_only_frames_pass_unchanged() -> None:
    anonymiser, _ = anonymised_house()
    keepalive = encode_header(MessageType.KEEPALIVE, b"")
    estimated = encode_header(MessageType.VALUE_TABLE, b"", estimated=True, declare=999)

    assert anonymiser.frame(keepalive) == keepalive
    assert anonymiser.frame(estimated) == estimated


@pytest.mark.parametrize(
    "frame",
    [
        b"\x03\x02",  # shorter than a header
        b"\x04\x02\x00\x00\x18\x00\x00\x00" + bytes(24),  # not a Loxone header
        encode_header(MessageType.BINARY_FILE, b"{}") + b"{}",  # a file: never passed through
        encode_header(MessageType.VALUE_TABLE, bytes(20)) + bytes(20),  # a truncated value record
    ],
)
def test_frames_that_cannot_be_rewritten_record_by_record_are_refused(frame: bytes) -> None:
    anonymiser, _ = anonymised_house()

    with pytest.raises(AnonymiserError):
        anonymiser.frame(frame)


def test_the_self_check_catches_an_original_uuid_and_a_credential_record_in_a_binary_frame() -> None:
    anonymiser, document = anonymised_house()
    raw_uuid = table(MessageType.VALUE_TABLE, encode_value_table([StateEntry(uuid=PARENT_UUID, value=1.0)]))
    leaked_code = table(
        MessageType.TEXT_TABLE,
        encode_text_table([TextEntry(uuid=nfc_state(document, "lastcode"), icon_uuid=PARENT_UUID, text="1")]),
    )

    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(raw_uuid)
    assert "uuid" in caught.value.hits
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(leaked_code)
    assert "credential" in caught.value.hits


def test_the_self_check_reads_text_frames_and_flags_unknown_binary_frames() -> None:
    anonymiser, _ = anonymised_house()
    text_body = b'{"note": "Keuken Synthetica"}'

    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check(encode_header(MessageType.TEXT, text_body) + text_body)
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(encode_header(MessageType.BINARY_FILE, b"xx") + b"xx")
    assert "undecodable" in caught.value.hits
    anonymiser.self_check(b"\x03\x06\x00\x00\x00\x00\x00\x00")  # a header alone carries nothing


# --------------------------------------------------------------------------- text frames


def ll(control: str, value: object, code: int = 200) -> str:
    return json.dumps({"LL": {"control": control, "value": value, "Code": str(code)}})


@pytest.mark.parametrize(
    "control",
    [
        "jdev/sys/getkey2/alice-synthetica",
        "dev/sys/getjwt/abc/alice-synthetica/4/x/y",
        "jdev/sys/refreshjwt/abc/alice-synthetica",
        "jdev/sps/io/0b0c0d0e-0f10-1112-1314151617181920/securedDetails",
    ],
)
def test_auth_and_secured_detail_reply_values_become_the_marker(control: str) -> None:
    anonymiser, _ = anonymised_house()

    out = anonymiser.frame(ll(control, {"key": "6b6579", "salt": "73616c74"}))

    assert isinstance(out, str)
    reply = json.loads(out)["LL"]
    assert reply["value"] == REDACTION_MARKER
    assert "alice-synthetica" not in out
    assert "0b0c0d0e-0f10-1112-1314151617181920" not in out


def test_encrypted_command_echoes_and_secured_hashes_are_cut() -> None:
    anonymiser, _ = anonymised_house()

    encrypted = json.loads(str(anonymiser.frame(ll("jdev/sys/enc/c2VjcmV0", "1"))))["LL"]
    secured = json.loads(str(anonymiser.frame(ll(f"jdev/sps/ios/{'ab' * 20}/{PARENT_UUID}/on", "1"))))["LL"]

    assert encrypted["control"] == f"jdev/sys/enc/{REDACTION_MARKER}"
    assert encrypted["value"] == REDACTION_MARKER
    assert secured["control"] == f"jdev/sps/ios/{{hash}}/{anonymiser.uuid(PARENT_UUID)}/on"


def test_an_ordinary_reply_keeps_its_value_but_loses_names_and_uuids() -> None:
    anonymiser, _ = anonymised_house()

    out = anonymiser.frame(ll(f"jdev/sps/io/{PARENT_UUID}/state", "Keuken Synthetica 10.77.0.42"))

    assert isinstance(out, str)
    reply = json.loads(out)["LL"]
    assert reply["control"] == f"jdev/sps/io/{anonymiser.uuid(PARENT_UUID)}/state"
    assert "Synthetica" not in reply["value"]
    assert "10.77.0.42" not in reply["value"]
    anonymiser.self_check(out)


def test_bare_json_strings_and_plain_text_are_handled() -> None:
    anonymiser, _ = anonymised_house()

    assert anonymiser.frame('"eyJ.synthetic.jwt"') == json.dumps(REDACTION_MARKER)
    plain = anonymiser.frame("<html>Keuken Synthetica at 10.77.0.42</html>")
    assert isinstance(plain, str)
    assert "Synthetica" not in plain
    assert "10.77.0.42" not in plain
    reply_without_control = anonymiser.frame(json.dumps({"LL": {"value": "1"}}))
    assert json.loads(str(reply_without_control)) == {"LL": {"value": "1"}}
    assert json.loads(str(anonymiser.frame("[1, 2]"))) == [1, 2]


def test_a_text_frame_inside_a_binary_frame_is_scrubbed_and_reframed() -> None:
    anonymiser, _ = anonymised_house()
    body = ll("jdev/sys/getkey2/alice-synthetica", {"key": "6b"}).encode()

    out = anonymiser.frame(encode_header(MessageType.TEXT, body) + body)

    assert isinstance(out, bytes)
    assert int.from_bytes(out[4:8], "little") == len(out) - 8
    assert b"alice-synthetica" not in out
    assert REDACTION_MARKER.encode() in out


# --------------------------------------------------------------------------- edges


def test_anonymising_an_output_again_with_the_same_anonymiser_changes_nothing() -> None:
    anonymiser = Anonymiser(1)
    out = anonymiser.structure(house())

    assert anonymiser.structure(out) == out


def test_bytes_seeds_and_odd_fields_are_handled() -> None:
    document = house()
    info = document["msInfo"]
    info.update(
        {
            "serialNr": "SYNTH-1",  # not MAC-shaped
            "latitude": "51.0",  # a coordinate delivered as text
            "macAddress": "50-4f-94-c0-ff-ee",  # not a field the schema describes: dropped
            "hostname": "http://10.77.0.43/x",
        }
    )
    info["currentUser"]["name"] = MAC_UUID  # a uuid where a name was expected
    anonymiser = Anonymiser(b"seed")
    out = anonymiser.structure(document)

    assert re.fullmatch(r"504f94[0-9a-f]{6}", out["msInfo"]["serialNr"].lower())
    assert out["msInfo"]["latitude"] == "0"
    assert "macAddress" not in out["msInfo"]  # WP-P.11c: an undescribed key is dropped
    assert out["msInfo"]["hostname"].startswith("http://host-")
    assert out["msInfo"]["currentUser"]["name"] == anonymiser.uuid(MAC_UUID)
    anonymiser.self_check(out, "", [])


def test_replies_without_a_value_or_a_hash_segment_keep_their_shape() -> None:
    anonymiser, _ = anonymised_house()

    no_value = json.loads(str(anonymiser.frame(json.dumps({"LL": {"control": "jdev/sys/getkey2/u", "Code": "200"}}))))
    no_hash = json.loads(str(anonymiser.frame(ll("jdev/sps/ios", "1"))))
    numeric_control = json.loads(str(anonymiser.frame(json.dumps({"LL": {"control": 5, "value": "1"}}))))

    assert no_value == {"LL": {"control": "jdev/sys/getkey2/u", "Code": "200"}}
    assert no_hash["LL"]["control"] == "jdev/sps/ios"
    assert numeric_control == {"LL": {"control": 5, "value": "1"}}


def test_special_addresses_are_not_personal() -> None:
    anonymiser, _ = anonymised_house()

    assert anonymiser.scrub_text("0.0.0.0 127.0.0.1 255.255.255.255 999.1.1.1") == (
        "0.0.0.0 127.0.0.1 255.255.255.255 999.1.1.1"
    )


# --------------------------------------------------------------------------- round 2: review probes

INTERCOM_UUID = "9c2aa5d3-067d-6729-7aaba4624e2e7072"


def text_frame(uuid: str, text: str) -> bytes:
    icon = "0f1e5a17-1001-4a01-a1b2c3d4e5f61001"
    return table(MessageType.TEXT_TABLE, encode_text_table([TextEntry(uuid=uuid, icon_uuid=icon, text=text)]))


@pytest.mark.parametrize(
    "text",
    [
        "84.195.12.34",  # a public IPv4 the structure never names
        "10.9.8.80",  # a private one
        "fd00::1234",  # an IPv6 address
        "+32 475 12 34 56",  # a phone number
        "0475123456",  # an unformatted one
        "Anna",  # a short name
        "4711",  # a code
        "50:4F:94:12:34:56",  # a MAC
        "anna@example.org",  # an e-mail address
        "Jan 07:30",  # a word next to a time
    ],
)
def test_review_p1_unknown_text_state_values_never_survive(text: str) -> None:
    anonymiser, _ = anonymised_house()
    plain = "0b0c0d0e-0f10-1112-1314151617181922"

    out = anonymiser.frame(text_frame(plain, text))

    assert isinstance(out, bytes)
    kept = decode_text_table(out[8:])[0].text
    assert kept.startswith("Text ")
    assert text.encode() not in out
    anonymiser.self_check(out)


@pytest.mark.parametrize("state", ["codes", "history"])
def test_free_text_states_of_the_nfc_reader_are_always_pseudonymised(state: str) -> None:
    anonymiser, document = anonymised_house()

    out = anonymiser.frame(text_frame(nfc_state(document, state), "12"))  # even a harmless-looking value

    assert isinstance(out, bytes)
    assert decode_text_table(out[8:])[0].text.startswith("Text ")


def test_an_intercom_address_is_always_pseudonymised() -> None:
    anonymiser, document = anonymised_house()
    address = document["controls"][INTERCOM_UUID]["states"]["address"]

    out = anonymiser.frame(text_frame(address, "192.168.178.23"))

    assert isinstance(out, bytes)
    assert b"192.168.178.23" not in out
    assert decode_text_table(out[8:])[0].text.startswith("Text ")


@pytest.mark.parametrize(
    ("leak", "kind"),
    [
        ({"note": "call 84.195.12.34"}, "ip_shape"),
        ({"note": "fd00::1234"}, "ip_shape"),
        ({"note": "+32 475 12 34 56"}, "phone_shape"),
        ({"note": "account 123456789012"}, "digits_shape"),
        ({"note": "50:4F:94:12:34:56"}, "mac_shape"),
        ({"note": "504F94123456"}, "serial_shape"),
        ({"note": "bob@example.org"}, "email_shape"),
    ],
)
def test_the_self_check_refuses_unlearned_shapes(leak: object, kind: str) -> None:
    anonymiser, _ = anonymised_house()

    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(leak)
    assert kind in caught.value.hits


def test_the_shape_scan_accepts_pseudonyms_documentation_addresses_and_versions() -> None:
    anonymiser = Anonymiser(3, firmware="17.2.8.28")
    anonymiser.structure(house())

    anonymiser.self_check(
        {
            "swVersion": "17.2.8.28",  # the trusted firmware text (review P.11c item 9)
            "firmware": "16.1.11",  # a version no IPv4 address can be
            "note": "192.0.2.7 127.0.0.1 2001:db8::1 ::1 user-abc@example.invalid 12:30:45",
            "ref": "0b0c0d0e-0f10-1112-1314151617181999",
        }
    )


def test_review_p3_names_like_control_types_do_not_corrupt_types() -> None:
    document = house()
    jalousie = "5b16ec14-5ff5-ebd9-4c9e133282990e92"
    document["controls"][jalousie]["name"] = "Jalousie"
    room_uuid = next(iter(document["rooms"]))
    document["rooms"][room_uuid]["name"] = "Light"
    types_before = sorted(control["type"] for control in document["controls"].values())
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)

    assert sorted(control["type"] for control in out["controls"].values()) == types_before
    assert out["controls"][anonymiser.uuid(jalousie)]["name"].startswith("Control ")
    reply = anonymiser.frame(ll("jdev/sps/io/x/info", "Light on, LightControllerV2 stays"))
    assert isinstance(reply, str)
    note = json.loads(reply)["LL"]["value"]
    assert note.startswith("Room ")
    assert note.endswith(", LightControllerV2 stays")
    controller = out["controls"][anonymiser.uuid("da1ef7db-0f74-a786-1b516938b99468e4")]
    assert controller["type"] == "LightControllerV2"
    anonymiser.self_check(out)


def test_review_p5_unknown_fields_and_sections_are_pseudonymised() -> None:
    document = house()
    document["msInfo"]["phone"] = "+32 475 12 34 56"
    document["msInfo"]["owner"] = "Anna Synthetica"
    document["msInfo"]["currentUser"]["email"] = "anna@example.org"
    document["installer"] = {"company": "Synth Installers", "contact": {"tel": "0475123456"}}
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)
    text = json.dumps(out)

    for original in ("+32 475 12 34 56", "Anna Synthetica", "anna@example.org", "Synth Installers", "0475123456"):
        assert original not in text
    # WP-P.11c: fields and sections the schema does not describe are dropped, keys and values.
    assert {"phone", "owner"}.isdisjoint(out["msInfo"])
    assert "email" not in out["msInfo"]["currentUser"]
    assert sorted(out) == sorted(key for key in document if key in DOCUMENTED_SECTIONS)
    anonymiser.self_check(out)


def test_the_personal_ms_info_fields_come_from_the_one_rule_set() -> None:
    from aioloxone.redaction import PERSONAL_FIELDS

    document = house()
    anonymiser = Anonymiser(1)
    out = anonymiser.structure(document)

    for field in PERSONAL_FIELDS["ms_info"]:
        head, *rest = field.split("_")
        raw = head + "".join(part.title() for part in rest)
        if raw in document["msInfo"]:
            assert out["msInfo"][raw] != document["msInfo"][raw], raw


def test_a_name_that_equals_a_state_name_leaves_the_keys_alone() -> None:
    document = house()
    room_uuid = next(iter(document["rooms"]))
    document["rooms"][room_uuid]["name"] = "position"

    named = Anonymiser(1).structure(document)
    plain = Anonymiser(1).structure(house())

    # WP-P.11c: which state keys stay depends on the control's type alone, never on a house name.
    def keys(out: dict[str, Any]) -> list[str]:
        return sorted(name for control in out["controls"].values() for name in control.get("states", {}))

    assert keys(named) == keys(plain)


# --------------------------------------------------------------------------- WP-A.15b: hardening

TEXT_INPUT_UUID = "4f311aa2-a187-66b5-97b6355aeed8bc0d"
MESSAGE_CENTER = "2d17e611-257a-3108-a32bcec35d1ad29a"
PLAIN_STATE = "0b0c0d0e-0f10-1112-1314151617181922"

#: National phone formats and Unicode e-mail addresses: the reviewer's failing
#: probes first, then this package's own.
HIDDEN_SHAPES = [
    "0475 12 34 56",  # review
    "(03) 123 45 67",  # review
    "jörg@müller.de",  # review
    "0475/12.34.56",  # brief
    "0032 475 12 34 56",  # brief
    "0475/123456",  # review: "call Anna at 0475/123456"
    "02-123.45.67",  # own: Brussels landline, mixed separators
    "12 34 56 78",  # own: no leading 0, four digit groups
    "élodie.dupont@exämple.be",  # own: accents on both sides
    "+32 (0)475 12 34 56",  # own: international with a trunk zero
]


def sentence(shape: str) -> str:
    return f"bel {shape} vandaag"


@pytest.mark.parametrize("shape", HIDDEN_SHAPES)
def test_scrub_text_replaces_national_phones_and_unicode_emails(shape: str) -> None:
    anonymiser, _ = anonymised_house()

    out = anonymiser.scrub_text(sentence(shape))

    assert shape not in out
    assert out.startswith("bel ")
    assert out.endswith(" vandaag")
    anonymiser.self_check({"note": out})


@pytest.mark.parametrize("shape", HIDDEN_SHAPES)
def test_the_shape_scan_refuses_national_phones_and_unicode_emails(shape: str) -> None:
    anonymiser, _ = anonymised_house()

    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check({"note": sentence(shape)})
    assert {"phone_shape", "email_shape"} & set(caught.value.hits)


@pytest.mark.parametrize("place", ["messageCenter", "weatherServer", "control"])
@pytest.mark.parametrize("shape", HIDDEN_SHAPES)
def test_strings_in_structural_sections_lose_every_shape(place: str, shape: str) -> None:
    document = house()
    if place == "messageCenter":
        document["messageCenter"][MESSAGE_CENTER]["note"] = sentence(shape)
    elif place == "weatherServer":
        document["weatherServer"]["provider"] = sentence(shape)
    else:
        document["controls"][PARENT_UUID]["installerNote"] = sentence(shape)
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)

    assert shape not in json.dumps(out, ensure_ascii=False)
    anonymiser.self_check(out)


@pytest.mark.parametrize("shape", HIDDEN_SHAPES)
def test_text_states_with_a_national_phone_or_unicode_email_are_pseudonymised(shape: str) -> None:
    anonymiser, _ = anonymised_house()

    out = anonymiser.frame(text_frame(PLAIN_STATE, shape))

    assert isinstance(out, bytes)
    assert shape.encode() not in out
    assert decode_text_table(out[8:])[0].text.startswith("Text ")


@pytest.mark.parametrize(
    "text",
    [
        "4711 W",
        "12:34",
        "07:50:12",
        "21.5",
        "21.5 °C",
        "1013 hPa",
        "0.0000",
        # Deliberate call: a comma is not a phone separator, because in Belgium it
        # is the decimal mark; "0475,1234" is a measurement and is kept.
        "0475,1234",
        "1234567,8 €",
    ],
)
def test_measurements_and_clock_times_are_still_kept(text: str) -> None:
    anonymiser, _ = anonymised_house()

    out = anonymiser.frame(text_frame(PLAIN_STATE, text))

    assert isinstance(out, bytes)
    assert decode_text_table(out[8:])[0].text == text
    anonymiser.self_check(out)


def test_a_coordinate_written_as_a_measurement_is_not_kept() -> None:
    # The P.11a reviewer's probe (MI-4, owner ruling 2026-12-06): a latitude in
    # an innocent text state is no measurement.
    anonymiser, _ = anonymised_house()

    out = anonymiser.frame(text_frame(PLAIN_STATE, "51.0543"))

    assert isinstance(out, bytes)
    assert decode_text_table(out[8:])[0].text.startswith("Text ")
    anonymiser.self_check(out)


# "123,4567" left this list in WP-P.11b: it is a longitude's shape (owner ruling on MI-4).
@pytest.mark.parametrize("text", ["2026-01-01 00:00:00", "11.11.2026", "17.2.8.28", "10.9.8.80", "1234,5678"])
def test_dates_versions_and_addresses_are_not_phone_numbers(text: str) -> None:
    anonymiser, _ = anonymised_house()

    assert "num-" not in anonymiser.scrub_text(text, version=True)


@pytest.mark.parametrize(
    ("field", "value", "kept"),
    [
        ("languageCode", "en", True),
        ("languageCode", "nl-BE", True),
        ("languageCode", "DEU", True),
        ("languageCode", "0475 12 34 56", False),  # review
        ("languageCode", "+32 475 12 34 56", False),  # review
        ("languageCode", "alice@gmail.com", False),  # review
        ("languageCode", "10.9.8.5", False),  # review
        ("languageCode", "Anna", False),  # own: a short name
        ("languageCode", "nl BE", False),  # own: not a code
        ("swVersion", "17.2.8.28", True),  # the trusted firmware text
        ("swVersion", "10.9.8.77", False),  # review P.11c item 9: IPv4-shaped, not the firmware
        ("swVersion", "17.0", True),
        ("swVersion", "17.2 Anna", False),  # own
        ("swVersion", "0475 12 34 56", False),  # own
    ],
)
def test_kept_ms_info_fields_must_have_their_own_shape(field: str, value: str, *, kept: bool) -> None:
    document = house()
    document["msInfo"][field] = value
    anonymiser = Anonymiser(1, firmware="17.2.8.28")

    out = anonymiser.structure(document)

    assert (out["msInfo"][field] == value) is kept
    if not kept:
        assert out["msInfo"][field].startswith("Value ")
    anonymiser.self_check(out)


@pytest.mark.parametrize("text", ["Hi Jo, door open", "21", "Pa", "12:34"])
def test_a_text_input_is_free_text_and_always_pseudonymised(text: str) -> None:
    anonymiser, document = anonymised_house()
    state = document["controls"][TEXT_INPUT_UUID]["states"]["text"]

    out = anonymiser.frame(text_frame(state, text))

    assert isinstance(out, bytes)
    assert decode_text_table(out[8:])[0].text.startswith("Text ")


# --------------------------------------------------------------------------- WP-A.15c: shapes from review A.15b

#: (probe, the original that must disappear). The reviewer's leaks L1, L2, L3,
#: L7, L8 and L10 first, then this package's own probes.
A15C_SHAPES = [
    ("cam is 10.9.8.77.", "10.9.8.77"),  # L1
    ("0475\u00a012\u00a034\u00a056", "0475\u00a012\u00a034\u00a056"),  # L2: NBSP
    ("0475\u200912\u200934\u200956", "0475\u200912\u200934\u200956"),  # L2: thin space
    ("0475\u201312\u201334\u201356", "0475\u201312\u201334\u201356"),  # L2: en dash
    ("tel:0475 12 34 56", "0475 12 34 56"),  # L3
    ("GSM:0475/12.34.56", "0475/12.34.56"),  # L3
    ("Tel.0475 12 34 56", "0475 12 34 56"),  # L3
    ("Anna/0475 12 34 56", "0475 12 34 56"),  # L3
    ("BE71096123456769", "BE71096123456769"),  # L7
    ("85.07.30-033.28", "85.07.30-033.28"),  # L8
    ("A483E71B2C3D", "A483E71B2C3D"),  # L10
    ("504f.9412.3456", "504f.9412.3456"),  # L10: Cisco dots
    # own probes
    ("gw 192.168.1.1. then", "192.168.1.1"),
    ("fax:02\u2011123\u201145\u201167", "02\u2011123\u201145\u201167"),  # non-breaking hyphen
    ("IBAN NL91 ABNA 0417 1643 00", "NL91 ABNA 0417 1643 00"),
    ("rr 850730 033 28", "850730 033 28"),
    ("mac a4:83:e7:1b:2c:3d en a483.e71b.2c3d", "a483.e71b.2c3d"),
]


@pytest.mark.parametrize(("probe", "original"), A15C_SHAPES)
def test_a15c_scrub_text_replaces_the_new_shapes(probe: str, original: str) -> None:
    anonymiser, _ = anonymised_house()

    out = anonymiser.scrub_text(probe)

    assert original not in out
    anonymiser.self_check({"note": out})


@pytest.mark.parametrize(("probe", "original"), A15C_SHAPES)
def test_a15c_the_shape_scan_refuses_the_new_shapes(probe: str, original: str) -> None:
    anonymiser, _ = anonymised_house()

    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check({"note": probe})


@pytest.mark.parametrize(
    "kept",
    [
        "2026-11-11 08:00:00",
        "11.11.2026",
        "1234,56 kWh on 11.11.2026",
        "12345678 kWh",
        "21,5 °C",
        "0475,1234",  # the comma-decimal rule is unchanged
        "deadbeef",  # 8 hex digits: not a MAC
        "IRoomControllerV2",
        "IconsFilled/light.svg",
        "sentence ends at 12:34.",
    ],
)
def test_a15c_the_new_shapes_do_not_over_redact(kept: str) -> None:
    anonymiser, _ = anonymised_house()

    assert anonymiser.scrub_text(kept) == kept
    anonymiser.self_check({"note": kept})


def test_a15c_unknown_ms_info_numbers_are_replaced_and_known_codes_kept() -> None:
    document = house()
    document["msInfo"]["phoneNumber"] = 475123456
    document["msInfo"]["houseNumber"] = 12.5
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)

    # WP-P.11c: an msInfo number the schema does not describe is dropped with its key.
    assert {"phoneNumber", "houseNumber"}.isdisjoint(out["msInfo"])
    assert out["msInfo"]["miniserverType"] == document["msInfo"]["miniserverType"]
    assert out["msInfo"]["tempUnit"] == document["msInfo"]["tempUnit"]
    assert out["msInfo"]["sortByRating"] == document["msInfo"]["sortByRating"]


def test_a15c_a_firmware_field_is_a_version_not_an_address() -> None:
    document = house()
    document["controls"][PARENT_UUID]["firmware"] = "17.2.8.28"
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)

    # WP-P.11c: a control field the schema does not describe is dropped,
    # and a version is never rewritten into a documentation address.
    assert "firmware" not in out["controls"][anonymiser.uuid(PARENT_UUID)]
    assert "192.0.2." not in json.dumps(out)
    assert anonymiser.scrub_text("firmware 17.2.8.28", version=True) == "firmware 17.2.8.28"
    anonymiser.self_check(out)


def test_a15c_weather_field_type_names_are_protocol_labels() -> None:
    document = house()
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)

    names = [field["name"] for field in out["weatherServer"]["weatherFieldTypes"]]
    originals = [field["name"] for field in document["weatherServer"]["weatherFieldTypes"]]
    # WP-P.11b (review MI-2): only the documented quantities stay; the fixture's
    # ``condition`` and ``humidity`` are not among them and become pseudonyms.
    documented = {"temperature", "windSpeed", "precipitation", "barometricPressure"}
    for original, written in zip(originals, names, strict=True):
        assert written == original if original in documented else written.startswith("Value "), original
    assert "temperature" in names
    anonymiser.self_check(out)


# --------------------------------------------------------------------------- WP-P.11a: M10, location values

#: A control state whose name is astronomical (invented control, invented uuids).
SUN_CONTROL = "0b0c0d0e-0f10-1112-1314151617181a00"
SUN_AZIMUTH = "0b0c0d0e-0f10-1112-1314151617181a01"


def house_with_a_sun_control() -> dict[str, Any]:
    document = house()
    document["controls"][SUN_CONTROL] = {
        "name": "Zon Synthetica",
        "type": "InfoOnlyAnalog",
        "uuidAction": SUN_CONTROL,
        "defaultRating": 0,
        "isSecured": False,
        "states": {"sunAzimuth": SUN_AZIMUTH},
    }
    return document


def global_state(document: dict[str, Any], name: str) -> str:
    state: str = document["globalStates"][name]
    return state


@pytest.mark.parametrize("name", ["sunrise", "sunset", "miniserverTime"])
def test_p11a_location_values_in_the_value_table_are_replaced(name: str) -> None:
    anonymiser = Anonymiser(3)
    document = house_with_a_sun_control()
    anonymiser.structure(document)
    location = global_state(document, name)
    frame = table(
        MessageType.VALUE_TABLE,
        encode_value_table(
            [
                StateEntry(uuid=PLAIN_STATE, value=42.5),
                StateEntry(uuid=location, value=470.0),
                StateEntry(uuid=SUN_AZIMUTH, value=187.25),
            ]
        ),
    )

    out = anonymiser.frame(frame)

    assert isinstance(out, bytes)
    assert decode_value_table(out[8:]) == [
        StateEntry(uuid=anonymiser.uuid(PLAIN_STATE), value=42.5),
        StateEntry(uuid=anonymiser.uuid(location), value=0.0),
        StateEntry(uuid=anonymiser.uuid(SUN_AZIMUTH), value=0.0),
    ]
    assert anonymiser.report().as_dict()["location_values"] == 2
    anonymiser.self_check(out)


def test_p11a_a_location_value_in_the_text_table_is_pseudonymised() -> None:
    anonymiser = Anonymiser(3)
    document = house_with_a_sun_control()
    anonymiser.structure(document)

    out = anonymiser.frame(text_frame(global_state(document, "sunset"), "16:54"))

    assert isinstance(out, bytes)
    assert decode_text_table(out[8:])[0].text.startswith("Text ")
    anonymiser.self_check(out)


@pytest.mark.parametrize("name", ["sunrise", "sunset"])
def test_p11a_the_self_check_refuses_a_surviving_location_value(name: str) -> None:
    anonymiser = Anonymiser(3)
    document = house_with_a_sun_control()
    anonymiser.structure(document)
    remapped = anonymiser.uuid(global_state(document, name))
    value_frame = table(MessageType.VALUE_TABLE, encode_value_table([StateEntry(uuid=remapped, value=470.0)]))
    text_table_frame = text_frame(remapped, "07:50")

    for frame in (value_frame, text_table_frame):
        with pytest.raises(AnonymiserLeakError) as caught:
            anonymiser.self_check(frame)
        assert caught.value.hits == {"location": 1}
    anonymiser.self_check(table(MessageType.VALUE_TABLE, encode_value_table([StateEntry(uuid=remapped, value=0.0)])))


# --------------------------------------------------------------------------- WP-P.11a: M11, default-deny

#: Invented values, one per shape the review planted (finding L-M11).
JWT = "eyJhbGciOiJub25lIn0.PLACEHOLDER.SYNTHETICA"  # the repository's placeholder token shape
LEAKS: dict[str, str] = {
    "person": "Anna Pieters-Synthetica",
    "host": "nas.synthetica.lan",
    "jwt": JWT,
    "credentials": "user=synthadmin pass=Geheim-Synth-7",
    "street": "Kerkstraat 12, 9999 Synthdorp",
}
#: The part of each leak that must not survive on its own either.
FRAGMENTS: dict[str, tuple[str, ...]] = {
    "person": ("Pieters",),
    "host": ("nas.synthetica", "synthetica.lan"),
    "jwt": ("eyJhbGciOiJub25lIn0", "PLACEHOLDER.SYNTHETICA"),
    "credentials": ("synthadmin", "Geheim-Synth-7"),
    "street": ("Kerkstraat", "Synthdorp"),
}
MESSAGE_CENTER_BLOCK = MESSAGE_CENTER


def leak_places(document: dict[str, Any], value: object) -> None:
    """Plant ``value`` in a control field, a room field, a nested message-centre object and a states map."""
    room_uuid = next(iter(document["rooms"]))
    document["controls"][PARENT_UUID]["installerNote"] = value
    document["rooms"][room_uuid]["remark"] = value
    document["messageCenter"][MESSAGE_CENTER_BLOCK]["auth"] = {"session": {"token": value}}
    document["controls"][PARENT_UUID]["states"]["extra"] = value
    document["times"] = {"233": {"id": 233, "name": "Timer Synthetica", "analog": True, "where": value}}


@pytest.mark.parametrize("shape", sorted(LEAKS))
def test_p11a_free_text_in_structural_sections_is_pseudonymised(shape: str) -> None:
    document = house()
    leak_places(document, LEAKS[shape])
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)
    text = json.dumps(out, ensure_ascii=False)

    assert LEAKS[shape] not in text
    for fragment in FRAGMENTS[shape]:
        assert fragment not in text, fragment
    parent = out["controls"][anonymiser.uuid(PARENT_UUID)]
    assert "installerNote" not in parent  # WP-P.11c: an undescribed key is dropped
    assert "extra" not in parent["states"]  # a states value must be a uuid, or the entry goes
    assert "times" not in out  # an untyped section (SR-3.8) is dropped whole
    anonymiser.self_check(out)


@pytest.mark.parametrize("shape", sorted(LEAKS))
def test_p11a_the_self_check_refuses_free_text_the_rewrite_would_replace(shape: str) -> None:
    anonymiser = Anonymiser(1)
    out = anonymiser.structure(house())
    room_uuid = anonymiser.uuid(next(iter(house()["rooms"])))
    out["rooms"][room_uuid]["image"] = LEAKS[shape]  # a protocol key, but not an icon's shape

    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(out)
    assert "unreviewed_text" in caught.value.hits


def test_p11a_numbers_outside_the_schema_are_dropped() -> None:
    document = house()
    room_uuid = next(iter(document["rooms"]))
    document["controls"][PARENT_UUID]["phone"] = 32475123456
    document["rooms"][room_uuid]["latitude"] = 51.0543
    document["rooms"][room_uuid]["defaultRating"] = 3
    document["cats"][next(iter(document["cats"]))]["color"] = 7
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)
    text = json.dumps(out)

    assert "32475123456" not in text
    assert "51.0543" not in text
    room = out["rooms"][anonymiser.uuid(room_uuid)]
    assert "latitude" not in room  # WP-P.11c: dropped, not zeroed
    assert "phone" not in out["controls"][anonymiser.uuid(PARENT_UUID)]
    assert room["defaultRating"] == 3  # a documented number in its shape is kept
    assert out["cats"][anonymiser.uuid(next(iter(document["cats"])))]["color"] == 7
    anonymiser.self_check(out)

    out["rooms"][anonymiser.uuid(room_uuid)]["defaultIcon"] = 51.0543
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(out)
    assert caught.value.hits == {"unreviewed_key": 1}


def test_p11a_an_unknown_section_is_dropped_whole() -> None:
    document = house()
    document["installer"] = {"Anna Pieters": {"since": 2019, "gsm": 32475123456, "zip": "9999"}}
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)
    text = json.dumps(out)

    assert "installer" not in out
    for original in ("Anna Pieters", "32475123456", "since"):
        assert original not in text
    # The year is searched as its own number: a bare substring reads any room
    # pseudonym whose digest happens to open with the same digits (WP-L.5n: the
    # version-7 key put 201963 in one of them).
    assert re.search(r"(?<!\d)2019(?!\d)", text) is None
    assert sorted(out) == sorted(key for key in document if key in DOCUMENTED_SECTIONS)
    anonymiser.self_check(out)

    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check({**out, "installer": {"since": 2019}})
    assert caught.value.hits["unreviewed_key"] == 1


@pytest.mark.parametrize("spelling", ["keuken synthetica", "KEUKEN SYNTHETICA", "Keuken synthetica"])
def test_p11a_a_name_in_another_case_is_found(spelling: str) -> None:
    anonymiser, _ = anonymised_house()

    out = anonymiser.frame(ll("jdev/sps/io/x/info", f"{spelling} is warm"))

    assert isinstance(out, str)
    assert spelling not in out
    assert "Room " in out
    anonymiser.self_check(out)
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check({"note": f"{spelling} is warm"})
    assert caught.value.hits == {"name": 1}


def test_p11a_a_two_letter_name_is_found_as_a_word_and_a_one_letter_one_as_a_value() -> None:
    document = house()
    rooms = iter(document["rooms"])
    document["rooms"][next(rooms)]["name"] = "WC"
    document["rooms"][next(rooms)]["name"] = "Q"
    anonymiser = Anonymiser(1)
    anonymiser.structure(document)

    out = anonymiser.frame(ll("jdev/sps/io/x/info", "the wc door is open"))

    assert isinstance(out, str)
    assert " wc " not in out
    anonymiser.self_check(out, {"note": "AWCB"}, {"note": "a Q b"})
    for leak in ({"note": "the WC door"}, {"note": "q"}):
        with pytest.raises(AnonymiserLeakError):
            anonymiser.self_check(leak)


def test_p11a_control_details_with_credentials_are_left_out_by_the_anonymiser_itself() -> None:
    document = house()
    camera = {"user": "synthadmin", "pass": "Geheim-Synth-7", "server": "nas.synthetica.lan"}
    document["controls"][PARENT_UUID]["details"] = camera
    document["controls"][PARENT_UUID]["subControls"][f"{PARENT_UUID}/AI1"]["details"] = dict(camera)
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)
    text = json.dumps(out)

    for secret in camera.values():
        assert secret not in text
    parent = out["controls"][anonymiser.uuid(PARENT_UUID)]
    assert "details" not in parent
    assert "details" not in parent["subControls"][anonymiser.uuid(f"{PARENT_UUID}/AI1")]
    assert anonymiser.report().as_dict()["details_blocks"] >= 2
    anonymiser.self_check(out)

    parent["details"] = {"user": "x"}
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(out)
    assert caught.value.hits["details"] == 1


def test_p11a_protocol_keys_and_shapes_survive_the_default_deny() -> None:
    from aioloxone.structure import parse_structure

    document = house()
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)

    before = parse_structure(document)
    after = parse_structure(out)
    assert len(after.controls) == len(before.controls)
    assert sorted(control.type for control in after.controls.values()) == sorted(
        control.type for control in before.controls.values()
    )
    for uuid, control in document["controls"].items():
        kept = out["controls"][anonymiser.uuid(uuid)]
        # WP-P.11c: a documented state name stays, any other becomes a ``Key`` pseudonym.
        documented = SPEC_STATES.get(control["type"], frozenset()) | {"jLocked"}
        assert {name for name in kept.get("states", {}) if not name.startswith("Key ")} == {
            name for name in control.get("states", {}) if name in documented
        }
        assert len(kept.get("states", {})) == len(control.get("states", {}))
        assert kept["defaultRating"] == control["defaultRating"]
        assert kept["isSecured"] == control["isSecured"]
    assert out["weatherServer"]["format"] == document["weatherServer"]["format"]
    assert {name for name in out["globalStates"] if not name.startswith("Key ")} == (
        set(document["globalStates"]) & DOCUMENTED_GLOBALS
    )
    assert len(out["globalStates"]) == len(document["globalStates"])
    assert sorted(out["operatingModes"]) == sorted(document["operatingModes"])
    assert out["lastModified"] == document["lastModified"]
    for uuid, room in document["rooms"].items():
        # SR-3.4 documents no icon vocabulary, so a built-in icon name becomes a pseudonym (design §5).
        assert out["rooms"][anonymiser.uuid(uuid)]["image"].startswith("Value ")
        assert room["image"] not in json.dumps(out)
    anonymiser.self_check(out)


# --------------------------------------------------------------------------- WP-P.11b: review fixes

PHONE = 32475123456
LATITUDE = 51.0543
LONGITUDE = 3.71935
#: Invented state uuids for the planted keys below.
PLANTED_STATE = "0b0c0d0e-0f10-1112-1314151617181aa1"
PLANTED_SUB = "0b0c0d0e-0f10-1112-1314151617181aa2"


def statistic_control(document: dict[str, Any]) -> str:
    controls: dict[str, dict[str, Any]] = document["controls"]
    return next(uuid for uuid, control in controls.items() if "statistic" in control)


def test_p11b_a_number_is_kept_only_at_a_documented_path_in_its_documented_shape() -> None:
    document = house()
    room_uuid, cat_uuid = next(iter(document["rooms"])), next(iter(document["cats"]))
    metered = statistic_control(document)
    document["controls"][metered]["statistic"]["frequency"] = 5
    document["controls"][metered]["statistic"]["outputs"][1]["visuType"] = 2
    document["controls"][PARENT_UUID]["restrictions"] = 3
    document["cats"][cat_uuid]["color"] = 7
    document["times"] = {"233": {"id": 233}}
    # Documented key names, but not at a path the schema gives them (MA-1).
    document["controls"][PARENT_UUID]["id"] = PHONE
    document["rooms"][room_uuid]["frequency"] = LATITUDE
    document["cats"][cat_uuid]["default"] = LONGITUDE
    document["weatherServer"]["id"] = LATITUDE
    document["installer"] = {"a": {"id": PHONE, "restrictions": LATITUDE, "color": LONGITUDE}}
    document["caller"] = {"1": {"id": PHONE, "restrictions": LATITUDE}}
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)
    text = json.dumps(out)

    for planted in (PHONE, LATITUDE, LONGITUDE):
        assert str(planted) not in text, planted
    parent = out["controls"][anonymiser.uuid(PARENT_UUID)]
    assert "id" not in parent
    assert parent["restrictions"] == 3
    statistic = out["controls"][anonymiser.uuid(metered)]["statistic"]
    assert statistic["frequency"] == 5
    assert [(output["id"], output["visuType"]) for output in statistic["outputs"]] == [(0, 0), (1, 2)]
    cat = out["cats"][anonymiser.uuid(cat_uuid)]
    assert cat["color"] == 7
    assert "default" not in cat
    assert "frequency" not in out["rooms"][anonymiser.uuid(room_uuid)]
    assert "id" not in out["weatherServer"]
    assert {"times", "caller", "installer"}.isdisjoint(out)
    anonymiser.self_check(out)

    for record, key in ((parent, "id"), (out["weatherServer"], "id"), (cat, "default")):
        record[key] = PHONE
        with pytest.raises(AnonymiserLeakError) as caught:
            anonymiser.self_check(out)
        assert caught.value.hits == {"unreviewed_key": 1}, key
        del record[key]
    # A documented key outside its documented shape fails the check too.
    for value in (PHONE, LATITUDE, -1, True):
        parent["restrictions"] = value
        with pytest.raises(AnonymiserLeakError) as caught:
            anonymiser.self_check(out)
        assert caught.value.hits == {"unreviewed_value": 1}, value
    parent["restrictions"] = 3
    anonymiser.self_check(out)


def test_p11b_a_kept_key_that_holds_a_known_name_is_pseudonymised() -> None:
    document = house()
    room_uuid = next(iter(document["rooms"]))
    document["rooms"][room_uuid]["name"] = "Zolder"
    states = document["controls"][PARENT_UUID]["states"]
    states["Zolder"] = PLANTED_STATE
    states["zolderTemp"] = PLANTED_SUB
    document["globalStates"]["ZOLDER"] = PLANTED_STATE
    document["weatherServer"]["format"]["zolder_humidity"] = "%.0f%%"
    document["controls"][PARENT_UUID]["subControls"]["Zolder"] = {"type": "Dimmer", "uuidAction": PLANTED_SUB}
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)
    text = json.dumps(out)

    assert "zolder" not in text.lower()
    parent = out["controls"][anonymiser.uuid(PARENT_UUID)]
    planted = {"Zolder", "zolderTemp"}
    originals = set(document["controls"][PARENT_UUID]["states"]) - planted
    assert originals <= set(parent["states"])
    assert len(set(parent["states"]) - originals) == len(planted)
    assert "temperature" in out["weatherServer"]["format"]  # a protocol key without a name stays
    anonymiser.self_check(out)

    parent["states"]["Zolder"] = anonymiser.uuid(PLANTED_STATE)
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(out)
    assert caught.value.hits["unreviewed_key"] == 1


ICON_UUID = "0f1e5a17-1001-4a01-a1b2c3d4e5f61001"


@pytest.mark.parametrize(
    ("field", "value", "kept"),
    [
        # WP-P.11c (review P.11b item 3): no built-in icon vocabulary is documented, so only
        # the exact custom form ``Icons/<uuid>.png`` stays.
        ("image", f"Icons/{ICON_UUID}.png", True),
        ("image", "IconsFilled/lightbulb-3.svg", False),
        ("image", "Icons/house_kitchen", False),
        ("image", f"{ICON_UUID}.svg", False),
        ("image", f"Icons/{ICON_UUID}-private.png", False),
        ("image", "unknownperson", False),
        ("image", "invented-lower-pass", False),
        ("image", "Icons/invented-lower-pass.png", False),
        ("image", "Gx7-synth-Pw", False),
        ("image", "Pieters", False),
        ("image", "Icons/AnnaPieters/x.svg", False),
        ("image", "Icons/annapieters/x.svg", False),
        ("image", "Private/lightbulb.svg", False),
        ("cat_type", "lights", True),
        ("cat_type", "AnnaPieters", False),
        ("cat_type", "zolder", False),
        ("control_type", "Dimmer", True),
        ("control_type", "AnnaPieters", False),
        ("control_type", "Zolder", False),
        ("weather_name", "temperature", True),
        ("weather_name", "Wind Speed", True),
        ("weather_name", "Pieters", False),
    ],
)
def test_p11b_icons_types_and_weather_labels_keep_only_their_documented_forms(
    field: str, value: str, *, kept: bool
) -> None:
    document = house()
    room_uuid, cat_uuid = next(iter(document["rooms"])), next(iter(document["cats"]))
    fields = {
        "image": (document["rooms"][room_uuid], "image"),
        "cat_type": (document["cats"][cat_uuid], "type"),
        "control_type": (document["controls"][PARENT_UUID], "type"),
        "weather_name": (document["weatherServer"]["weatherFieldTypes"][0], "name"),
    }
    record, key = fields[field]
    record[key] = value
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)

    written = {
        "image": out["rooms"][anonymiser.uuid(room_uuid)]["image"],
        "cat_type": out["cats"][anonymiser.uuid(cat_uuid)]["type"],
        "control_type": out["controls"][anonymiser.uuid(PARENT_UUID)]["type"],
        "weather_name": out["weatherServer"]["weatherFieldTypes"][0]["name"],
    }[field]
    if kept:
        assert written == value.replace(ICON_UUID, anonymiser.uuid(ICON_UUID))
    else:
        assert written.startswith("Value ")
        assert value.replace(ICON_UUID, anonymiser.uuid(ICON_UUID)) not in json.dumps(out)
    anonymiser.self_check(out)
    if not kept:
        record_out = {
            "image": out["rooms"][anonymiser.uuid(room_uuid)],
            "cat_type": out["cats"][anonymiser.uuid(cat_uuid)],
            "control_type": out["controls"][anonymiser.uuid(PARENT_UUID)],
            "weather_name": out["weatherServer"]["weatherFieldTypes"][0],
        }[field]
        record_out[key] = value
        with pytest.raises(AnonymiserLeakError) as caught:
            anonymiser.self_check(out)
        assert "unreviewed_text" in caught.value.hits


#: Astronomical and local-time state names the first round's rule missed (review MI-3), invented spellings.
MORE_LOCATION_NAMES = [
    "sun_rise",
    "sunRiseTime",
    "dayLength",
    "daylength",
    "solarNoon",
    "astroNoon",
    "sunPos",
    "localTime",
    "gmtOffset",
    "dstOffset",
    "lat",
    "LON",
    "geoLat",
    "sonnenaufgang",
    "Sonnenuntergang",
    "zonsopgang",
    "Zonsondergang",
]


@pytest.mark.parametrize("name", MORE_LOCATION_NAMES)
def test_p11b_location_state_names_are_matched_by_spelling_and_synonym(name: str) -> None:
    document = house()
    document["globalStates"][name] = PLANTED_STATE
    anonymiser = Anonymiser(3)
    anonymiser.structure(document)
    frame = table(MessageType.VALUE_TABLE, encode_value_table([StateEntry(uuid=PLANTED_STATE, value=470.5)]))

    out = anonymiser.frame(frame)

    assert isinstance(out, bytes)
    assert decode_value_table(out[8:]) == [StateEntry(uuid=anonymiser.uuid(PLANTED_STATE), value=0.0)]
    anonymiser.self_check(out)
    remapped = anonymiser.uuid(PLANTED_STATE)
    leak = table(MessageType.VALUE_TABLE, encode_value_table([StateEntry(uuid=remapped, value=470.5)]))
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(leak)
    assert caught.value.hits == {"location": 1}


@pytest.mark.parametrize("name", ["temperature", "solarRadiation", "isLatched", "flatRate", "position", "longPress"])
def test_p11b_ordinary_state_names_keep_their_values(name: str) -> None:
    # The location rule does not misread these names. WP-P.11c: a value is kept only for a
    # documented state, so each name is planted as the documented state of an invented control.
    document = house()
    document["controls"][PARENT_UUID]["type"] = "Jalousie" if name == "position" else "InfoOnlyAnalog"
    document["controls"][PARENT_UUID]["states"] = {"position" if name == "position" else "value": PLANTED_STATE}
    document["globalStates"][name] = PLANTED_SUB
    anonymiser = Anonymiser(3)
    anonymiser.structure(document)

    entries = [StateEntry(uuid=PLANTED_STATE, value=470.5), StateEntry(uuid=PLANTED_SUB, value=470.5)]
    out = anonymiser.frame(table(MessageType.VALUE_TABLE, encode_value_table(entries)))

    assert isinstance(out, bytes)
    assert [entry.value for entry in decode_value_table(out[8:])] == [470.5, 0.0]
    counts = anonymiser.report().as_dict()
    assert "location_values" not in counts  # the undocumented global state is zeroed as undescribed
    assert counts["undescribed_values"] == 1


#: Coordinate-like text (owner ruling on review MI-4), invented values.
COORDINATE_TEXTS = ["51.0543", "51,0543", "-3.71935", "51.0543, 3.7193", "51.05 3.72", "32475123456", "+51.054312"]


@pytest.mark.parametrize("text", COORDINATE_TEXTS)
def test_p11b_coordinate_like_text_is_pseudonymised_in_the_text_table(text: str) -> None:
    anonymiser, _ = anonymised_house()

    out = anonymiser.frame(text_frame(PLAIN_STATE, text))

    assert isinstance(out, bytes)
    assert decode_text_table(out[8:])[0].text.startswith("Text ")
    anonymiser.self_check(out)
    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check(text_frame(anonymiser.uuid(PLAIN_STATE), text))


@pytest.mark.parametrize("text", ["51.0543", "51.0543, 3.7193", "-3.71935"])
def test_p11b_coordinate_like_text_is_scrubbed_everywhere(text: str) -> None:
    anonymiser, _ = anonymised_house()

    out = anonymiser.frame(ll("jdev/sps/io/x/info", f"at {text} now"))

    assert isinstance(out, str)
    assert text not in out
    anonymiser.self_check(out)
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check({"note": f"at {text} now"})
    assert caught.value.hits["coordinate_shape"] == 1
    fresh, _ = anonymised_house()  # never saw the value: the shape alone refuses it
    with pytest.raises(AnonymiserLeakError) as caught:
        fresh.self_check({"note": f"at {text} now"})
    assert caught.value.hits == {"coordinate_shape": 1}


@pytest.mark.parametrize("text", ["0.0000", "1.0000", "475.1234", "0475,1234", "1234567,8 €", "21.5", "1013"])
def test_p11b_numbers_that_cannot_be_a_coordinate_are_not_one(text: str) -> None:
    anonymiser, _ = anonymised_house()

    assert anonymiser.scrub_text(text) == text
    anonymiser.self_check({"note": text})


#: A 200 kB token-like run for the linear-time guard (review L.5n B2): the
#: first is one unbroken run of scheme characters with no ``://`` anywhere (the
#: shape ``_URL`` must not rescan from every position), the second base64
#: alphabet with its ``/`` and ``=`` breaks. On the reviewed head, which had
#: dropped the run-start anchor, 160 kB of the first shape took ~22 s.
LONG_SCHEME_RUNS = [
    ("Ab3+" * 50_000),
    ("aB3d/9xQ+Lm2=" * 20_000)[:200_000],
]


@pytest.mark.parametrize("text", LONG_SCHEME_RUNS)
def test_l5n2_scrubbing_a_long_token_like_run_stays_linear(text: str) -> None:
    anonymiser = Anonymiser(1)

    started = time.perf_counter()
    out = anonymiser.scrub_text(text)
    elapsed = time.perf_counter() - started

    assert out == text  # a run without "://" holds no URL: nothing is scrubbed
    assert elapsed < 1.0, f"scrubbing {len(text)} characters took {elapsed:.2f} s"


#: The two percent-encoded shapes of review L.5n N1, about 400 kB each: the
#: first is a written ``%3A%2F%2F`` followed by a token-like run that holds no
#: ``%40``, the second an encoded authority whose tail is one long run of
#: ``%3A`` port characters. An unanchored ``.*%40`` retries from every position
#: of such a run: on the reviewed head the first shape took about 65 s and the
#: second about 207 s, where main (before the encoded forms existed) needed
#: about 0.11 s and 0.18 s.
LONG_ENCODED_RUNS = [
    "http%3A%2F%2F" + "A" * 400_000,
    "%3a%2f%2fa" + "%3a" * 133_331,
]


@pytest.mark.parametrize("text", LONG_ENCODED_RUNS)
def test_l5n3_scrubbing_a_long_encoded_url_run_stays_linear(text: str) -> None:
    anonymiser = Anonymiser(1)

    started = time.perf_counter()
    out = anonymiser.scrub_text(text)
    elapsed = time.perf_counter() - started

    # The run is an encoded authority and its host is rewritten: the timing is
    # measured over the scrubbing path, not over a text nothing matches.
    assert ".example.invalid" in out
    assert elapsed < 1.0, f"scrubbing {len(text)} characters took {elapsed:.2f} s"
