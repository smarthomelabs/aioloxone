"""WP-P.11d: one regression per item of the P.11c review (``P.11c-review.md``).

Every probe is synthetic (``AGENTS.md`` rule 2) and goes through the recorder's
full path where the item is about the disk (:func:`test_anonymise_p11c.written`).
The anonymiser is a best-effort local tool (owner decision 2026-12-06); these
tests pin the shapes the last review found, not a completeness claim.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

import aiohttp
import pytest

from aioloxone._anonymise_schema import documented_states
from aioloxone.anonymise import Anonymiser, AnonymiserLeakError
from aioloxone.cli.record import FrameTap, build_entry, write_entry
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.tables import decode_text_table, decode_value_table
from aioloxone.structure import MiniserverType, parse_structure
from aioloxone.testing.encoding import encode_header
from test_anonymise import PARENT_UUID, house
from test_anonymise_p11c import DIMMER_POSITION, PHONE, S1, S2, text_frame, value_frame, written

if TYPE_CHECKING:
    from pathlib import Path

CLOCK = "07:50:12"


def one_control(control_type: str, states: dict[str, Any]) -> dict[str, Any]:
    """The synthetic house with one invented control of ``control_type`` bound to ``states``."""
    document = house()
    document["controls"] = {
        PARENT_UUID: {
            "name": "Probe Block",
            "type": control_type,
            "uuidAction": PARENT_UUID,
            "defaultRating": 0,
            "isSecured": False,
            "states": states,
        }
    }
    return document


# --------------------------------------------------------------------------- item 1


def test_p11d_1_command_and_detail_words_are_not_states() -> None:
    assert {"on", "off"}.isdisjoint(documented_states("Dimmer"))
    assert {"maxLength", "retain"}.isdisjoint(documented_states("TextInput"))
    document = one_control("Dimmer", {"position": S1, "on": S2})

    out = written(document, [value_frame([(S2, float(PHONE))]), text_frame([(S2, "21.5")])])

    assert str(PHONE) not in out
    assert '"on"' not in out
    assert "21.5" not in out  # an undocumented state's text is a pseudonym


# --------------------------------------------------------------------------- item 2


def test_p11d_2_a_listed_credential_alias_keeps_its_records_off_disk() -> None:
    document = one_control("NfcCodeTouch", {"lastcode": [S1], "jLocked": S1})

    out = written(document, [value_frame([(S1, float(PHONE))]), text_frame([(S1, CLOCK)])])

    assert str(PHONE) not in out
    assert CLOCK not in out


def test_p11d_2_a_listed_free_text_binding_is_never_a_reading() -> None:
    document = one_control("InfoOnlyText", {"text": [S1]})  # `text` is a documented state of this type

    assert CLOCK not in written(document, [text_frame([(S1, CLOCK)])])
    scalar = one_control("InfoOnlyText", {"text": S1})
    assert CLOCK in written(scalar, [text_frame([(S1, CLOCK)])])  # the scalar binding is a reading


def test_p11d_2_a_uuid_keeps_its_most_restrictive_role_across_aliases() -> None:
    document = one_control("InfoOnlyText", {"text": S1, "mirror": [S1]})  # one uuid, a scalar and a list alias

    assert CLOCK not in written(document, [text_frame([(S1, CLOCK)])])


# --------------------------------------------------------------------------- item 3


@pytest.mark.parametrize("text", ["51.00°", "51,00°", "51.0 °"])
def test_p11d_3_a_whole_decimal_degree_is_a_coordinate(text: str) -> None:
    assert text not in written(house(), [text_frame([(DIMMER_POSITION, text)])])
    anonymiser = Anonymiser(1)
    anonymiser.structure(house())
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(text_frame([(anonymiser.uuid(DIMMER_POSITION), text)]))
    assert "coordinate_shape" in caught.value.hits


@pytest.mark.parametrize("text", ["45°", "0.0000"])
def test_p11d_3_a_whole_angle_and_the_plain_zero_stay(text: str) -> None:
    assert text in written(house(), [text_frame([(DIMMER_POSITION, text)])])


# --------------------------------------------------------------------------- item 4


@pytest.mark.parametrize("kind", [aiohttp.WSMsgType.BINARY, aiohttp.WSMsgType.TEXT])
def test_p11d_4_an_identifier_0_reply_never_reaches_disk(kind: aiohttp.WSMsgType, tmp_path: Path) -> None:
    body = json.dumps({"LL": {"control": "dev/sps/x", "value": str(PHONE), "Code": "200"}, "Secret": "Anna"})
    tap = FrameTap(monotonic=lambda: 0.0)
    tap.arm()
    tap.received(aiohttp.WSMsgType.BINARY, encode_header(MessageType.TEXT, body.encode()))
    tap.received(kind, body.encode() if kind is aiohttp.WSMsgType.BINARY else body)

    entry = build_entry(
        structure=house(),
        frames=tap.frames,
        seed="probe",
        firmware="17.2.8.28",
        generation=MiniserverType.GEN2,
        duration=1.0,
        today="2026-11-11",
    )
    write_entry(entry, tmp_path / "entry")

    assert entry.dropped == {"text_replies": 1}
    on_disk = "".join(path.read_text(encoding="utf-8") for path in (tmp_path / "entry").iterdir())
    assert str(PHONE) not in on_disk
    assert "Secret" not in on_disk


# --------------------------------------------------------------------------- item 5


@pytest.mark.parametrize("fmt", ["%12345678901s", "%.1f%12345678901d", "%.12345678901f"])
def test_p11d_5_a_printf_width_cannot_carry_a_digit_run(fmt: str) -> None:
    document = house()
    document["weatherServer"]["format"]["temperature"] = fmt

    assert "12345678901" not in written(document)


def test_p11d_5_documented_formats_stay() -> None:
    out = Anonymiser(1).structure(house())
    assert out["weatherServer"]["format"]["relativeHumidity"] == "%.0f%%"
    assert out["weatherServer"]["format"]["temperature"] == "%.1f°"


# --------------------------------------------------------------------------- item 6


def test_p11d_6_an_unknown_only_structure_is_refused() -> None:
    anonymiser = Anonymiser(1)
    anonymiser.structure(house())

    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check(structure={"mysterySection": {"x": "y"}})
    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check(structure=json.dumps({"mysterySection": 1}))


@pytest.mark.parametrize(("field", "value"), [("isSecured", "[redacted]"), ("image", "0")])
def test_p11d_6_the_marker_and_zero_stand_only_where_the_rewrite_writes_them(field: str, value: str) -> None:
    anonymiser = Anonymiser(1)
    out = anonymiser.structure(house())
    target = (
        out["controls"][anonymiser.uuid(PARENT_UUID)] if field == "isSecured" else next(iter(out["rooms"].values()))
    )
    target[field] = value

    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check(structure=out)


@pytest.mark.parametrize(
    ("control_type", "state", "text"), [("Dimmer", "position", "arbitrary words"), ("TextInput", "text", CLOCK)]
)
def test_p11d_6_the_check_applies_the_rewrites_event_text_rule(control_type: str, state: str, text: str) -> None:
    anonymiser = Anonymiser(1)
    anonymiser.structure(one_control(control_type, {state: S1}))

    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check(text_frame([(anonymiser.uuid(S1), text)]))


# --------------------------------------------------------------------------- item 7


@pytest.mark.parametrize("text", ["21.5432 W", "21.5432W", "21.5432 s", "21.5432 °C", "21.5432 %", "21.5432 kWh"])
def test_p11d_7_a_unit_tagged_reading_is_kept(text: str) -> None:
    assert text in written(house(), [text_frame([(DIMMER_POSITION, text)])])
    anonymiser = Anonymiser(1)
    anonymiser.structure(house())
    anonymiser.self_check(text_frame([(anonymiser.uuid(DIMMER_POSITION), text)]))


# --------------------------------------------------------------------------- item 8


def test_p11d_8_a_dropped_subtree_cannot_change_a_kept_reading() -> None:
    document = house()
    document["mysteryRoot"] = {"deep": {"states": {"solarMidday": DIMMER_POSITION}}}
    anonymiser = Anonymiser(1)
    anonymiser.structure(document)

    out = anonymiser.frame(value_frame([(DIMMER_POSITION, 470.5)]))

    assert isinstance(out, bytes)
    assert [entry.value for entry in decode_value_table(out[8:])] == [470.5]


# --------------------------------------------------------------------------- item 9


def test_p11d_9_an_address_in_the_version_field_is_pseudonymised() -> None:
    document = house()
    document["msInfo"]["swVersion"] = "10.9.8.77"

    assert "10.9.8.77" not in written(document)
    trusted = house()
    trusted["msInfo"]["swVersion"] = "17.2.8.28"
    assert '"17.2.8.28"' in written(trusted)  # the probe's firmware text, passed by the recorder


def test_p11d_9_an_unvalidated_type_string_stays_out_of_the_debug_log(caplog: pytest.LogCaptureFixture) -> None:
    planted = "Anna Pieters +32 475 12 34 56"
    with caplog.at_level(logging.DEBUG, logger="aioloxone.structure.parse"):
        parse_structure(one_control(planted, {}))
    message = "\n".join(record.getMessage() for record in caplog.records)
    assert "Anna" not in message
    assert "475" not in message
    assert "no registered class" in message


def test_p11d_review_1_an_identifier_shaped_type_stays_out_of_the_debug_log(caplog: pytest.LogCaptureFixture) -> None:
    planted = "CedarLedger"  # the original P.11c probe: shaped like a type name, still private text
    with caplog.at_level(logging.DEBUG, logger="aioloxone.structure.parse"):
        parse_structure(one_control(planted, {}))
    message = "\n".join(record.getMessage() for record in caplog.records)
    assert planted not in message
    assert f"({len(planted)} characters)" in message


# --------------------------------------------------------------------------- item 10


def test_p11d_10_a_huge_integer_is_dropped_without_overflow() -> None:
    document = house()
    document["controls"][PARENT_UUID]["restrictions"] = 10**400

    out = Anonymiser(1).structure(document)

    assert "restrictions" not in next(iter(c for c in out["controls"].values() if c["type"] == "LightControllerV2"))
    assert "1" + "0" * 30 not in written(document)


# --------------------------------------------------------------------------- item 11 (first half)


def test_p11d_11_empty_location_text_does_not_abort_a_recording() -> None:
    document = house()
    sunrise = document["globalStates"]["sunrise"]

    out = written(document, [text_frame([(sunrise, "")])])

    assert out  # the self-check passed
    anonymiser = Anonymiser(1)
    anonymiser.structure(document)
    frame = anonymiser.frame(text_frame([(sunrise, "")]))
    assert isinstance(frame, bytes)
    assert decode_text_table(frame[8:])[0].text == ""
    anonymiser.self_check(frame)
