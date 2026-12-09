"""WP-P.11c: the schema-driven anonymiser, against every probe of the P.11a and P.11b reviews.

Each probe plants an invented value through ``aioloxone record``'s full path
(anonymise, redact for disk, self-check, then decode the written tables) and
asserts that it never reaches the entry. The P.11a probes are the reviewer's
``probe.py``/``probe2.py`` cases; the P.11b ones are the shapes of that
review's items 1-7. Every value here is synthetic (``AGENTS.md`` rule 2).
"""

from __future__ import annotations

import base64
import copy
import json
import re
from typing import TYPE_CHECKING, Any

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from aioloxone.anonymise import Anonymiser, AnonymiserLeakError
from aioloxone.cli.record import TappedFrame, build_entry
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.tables import StateEntry, TextEntry, decode_text_table, decode_value_table
from aioloxone.structure import MiniserverType, parse_structure
from aioloxone.testing.encoding import encode_header, encode_text_table, encode_value_table
from test_anonymise import PARENT_UUID, house

if TYPE_CHECKING:
    from collections.abc import Callable

JWT = "eyJhbGciOiJub25lIn0.PLACEHOLDER.SYNTHETICA"  # the repository's placeholder token shape
S1 = "0b0c0d0e-0f10-1112-1314151617181aa1"
S2 = "0b0c0d0e-0f10-1112-1314151617181aa2"
ICON = "0f1e5a17-1001-4a01-a1b2c3d4e5f61001"
PHONE = 32475123456
METERED = "aad60137-f16a-9841-7bdd0bec9d898319"  # the synthetic house's control with a statistic block
DIMMER_POSITION = "0b0c0d0e-0f10-1112-1314151617181922"  # the house() sub-control Dimmer's ``position``


def value_frame(entries: list[tuple[str, float]]) -> bytes:
    body = encode_value_table([StateEntry(uuid=uuid, value=value) for uuid, value in entries])
    return encode_header(MessageType.VALUE_TABLE, body) + body


def text_frame(entries: list[tuple[str, str]]) -> bytes:
    body = encode_text_table([TextEntry(uuid=uuid, icon_uuid=ICON, text=text) for uuid, text in entries])
    return encode_header(MessageType.TEXT_TABLE, body) + body


def written(document: dict[str, Any], frames: list[bytes] | None = None) -> str:
    """Return everything ``record`` would write, the tables decoded; the self-check has passed."""
    tapped = [TappedFrame(t=float(i), direction="in", data=frame) for i, frame in enumerate(frames or [])]
    entry = build_entry(
        structure=document,
        frames=tapped,
        seed="probe",
        firmware="17.2.8.28",
        generation=MiniserverType.GEN2,
        duration=1.0,
        today="2026-11-11",
    )
    parts = [json.dumps(entry.structure, ensure_ascii=False), json.dumps(entry.meta, ensure_ascii=False)]
    for line in entry.frames:
        parts.append(json.dumps(line))
        if "payload_b64" in line:
            payload, header = base64.b64decode(line["payload_b64"]), base64.b64decode(line["header_b64"])
            if header[1] == MessageType.VALUE_TABLE:
                parts.append(repr([(e.uuid, e.value) for e in decode_value_table(payload)]))
            elif header[1] == MessageType.TEXT_TABLE:
                parts.append(repr([(e.uuid, e.text) for e in decode_text_table(payload)]))
    return "\n".join(parts)


def room(document: dict[str, Any]) -> dict[str, Any]:
    rooms: dict[str, dict[str, Any]] = document["rooms"]
    return rooms[next(iter(rooms))]


def cat(document: dict[str, Any]) -> dict[str, Any]:
    cats: dict[str, dict[str, Any]] = document["cats"]
    return cats[next(iter(cats))]


def ctl(document: dict[str, Any]) -> dict[str, Any]:
    control: dict[str, Any] = document["controls"][PARENT_UUID]
    return control


def sub(document: dict[str, Any]) -> dict[str, Any]:
    control: dict[str, Any] = ctl(document)["subControls"][f"{PARENT_UUID}/AI1"]
    return control


def put(path: Callable[[dict[str, Any]], dict[str, Any]], key: str, value: object) -> Callable[..., list[bytes]]:
    def mutate(document: dict[str, Any]) -> list[bytes]:
        path(document)[key] = value
        return []

    return mutate


def top(document: dict[str, Any]) -> dict[str, Any]:
    return document


def states(document: dict[str, Any]) -> dict[str, Any]:
    control_states: dict[str, Any] = ctl(document)["states"]
    return control_states


def global_states(document: dict[str, Any]) -> dict[str, Any]:
    globals_: dict[str, Any] = document["globalStates"]
    return globals_


def sub_controls(document: dict[str, Any]) -> dict[str, Any]:
    subs: dict[str, Any] = ctl(document)["subControls"]
    return subs


def ms_info(document: dict[str, Any]) -> dict[str, Any]:
    info: dict[str, Any] = document["msInfo"]
    return info


def weather_types(document: dict[str, Any]) -> list[dict[str, Any]]:
    types: list[dict[str, Any]] = document["weatherServer"]["weatherFieldTypes"]
    return types


def add_weather_type(entry: dict[str, Any]) -> Callable[..., list[bytes]]:
    def mutate(document: dict[str, Any]) -> list[bytes]:
        weather_types(document).append(entry)
        return []

    return mutate


def both(*mutations: Callable[..., list[bytes]]) -> Callable[..., list[bytes]]:
    def mutate(document: dict[str, Any]) -> list[bytes]:
        frames: list[bytes] = []
        for mutation in mutations:
            frames.extend(mutation(document))
        return frames

    return mutate


def named_room(name: str) -> Callable[..., list[bytes]]:
    return put(room, "name", name)


def state_frame(where: str, name: str, frame: bytes) -> Callable[..., list[bytes]]:
    def mutate(document: dict[str, Any]) -> list[bytes]:
        (global_states if where == "global" else states)(document)[name] = S1
        return [frame]

    return mutate


# (id, mutation, needles that must not reach the entry)
P11A_PROBES: list[tuple[str, Callable[..., list[bytes]], list[str]]] = [
    ("person-in-control-field", put(ctl, "note", "Anna Pieters"), ["Pieters"]),
    ("host-in-room-field", put(room, "nas", "nas.synthetica.lan"), ["synthetica.lan"]),
    ("jwt-in-message-center", put(lambda d: d["messageCenter"], "x", [{"a": {"t": JWT}}]), ["eyJhbGci"]),
    ("user-pass-in-times", put(top, "times", {"1": {"id": 1, "w": "user=synthadm pass=Gx7-synth"}}), ["synthadm"]),
    ("street-in-modes", put(top, "modes", {"1": {"id": 1, "addr": "Kerkstraat 12, 9999 Synthdorp"}}), ["Kerkstraat"]),
    ("room-name-upper-case", put(ctl, "n", "in KEUKEN SYNTHETICA now"), ["KEUKEN SYNTHETICA"]),
    ("two-letter-room", both(named_room("Ka"), put(ctl, "n", "lamp Ka")), ["lamp ka"]),
    ("phone-number-unknown-key", put(ctl, "tel", PHONE), [str(PHONE)]),
    ("latitude-unknown-key", put(room, "lat", 51.0543), ["51.0543"]),
    ("unknown-section", put(top, "installerX", {"AnnaPieters": {"gsm": PHONE}}), ["AnnaPieters", str(PHONE)]),
    ("camera-details", put(sub, "details", {"user": "synthadm", "pass": "Gx7-synth"}), ["synthadm", "Gx7-synth"]),
    ("id-of-a-control", put(ctl, "id", PHONE), [str(PHONE)]),
    ("frequency-of-a-room", put(room, "frequency", 51.0543), ["51.0543"]),
    ("default-of-a-category", put(cat, "default", 3.71935), ["3.71935"]),
    ("id-in-unknown-section", put(top, "installerY", {"a": {"id": PHONE}}), [str(PHONE)]),
    ("id-in-caller", put(top, "caller", {"1": {"id": PHONE, "name": "x"}}), [str(PHONE)]),
    ("state-key-person", put(states, "AnnaPieters", S1), ["AnnaPieters"]),
    ("global-state-key-person", put(global_states, "AnnaPieters", S1), ["AnnaPieters"]),
    ("sub-control-key-word", put(sub_controls, "AnnaPieters", {"type": "Dimmer", "uuidAction": S1}), ["AnnaPieters"]),
    ("image-phone", put(room, "image", "0475123456"), ["0475123456"]),
    ("image-token", put(room, "image", "Gx7-synth-Pw"), ["Gx7-synth-Pw"]),
    ("image-surname", put(room, "image", "Pieters"), ["Pieters"]),
    ("icon-path-name", put(ctl, "icon", "Icons/AnnaPieters/x.svg"), ["AnnaPieters"]),
    ("category-type-person", put(cat, "type", "AnnaPieters"), ["AnnaPieters"]),
    ("control-type-person", put(ctl, "type", "AnnaPieters"), ["AnnaPieters"]),
    (
        "statistic-output-name",
        put(ctl, "statistic", {"frequency": 1, "outputs": [{"id": 0, "name": "Pieters", "uuid": S2}]}),
        ["Pieters"],
    ),
    (
        "weather-label-person",
        add_weather_type({"id": 99, "name": "Pieters", "analog": True, "format": "%.1f"}),
        ["Pieters"],
    ),
    ("format-name-tail", put(ctl, "format", "%.1f Pieters"), ["Pieters"]),
    ("unit-host", put(ctl, "unit", "nas.synthetica.lan"), ["synthetica.lan"]),
    ("color-ip", put(cat, "color", "10.77.0.99"), ["10.77.0.99"]),
    ("last-modified-free-text", put(top, "lastModified", "by Anna Pieters"), ["Pieters"]),
    ("details-in-rooms", put(room, "details", {"user": "synthadm", "pass": "Gx7-synth"}), ["synthadm"]),
    ("details-in-media", put(top, "mediaServer", {S1: {"name": "x", "details": {"user": "synthadm"}}}), ["synthadm"]),
    ("operating-mode-jwt", put(top, "operatingModes", {"5": JWT}), ["eyJhbGci"]),
    ("ms-info-time-zone", put(ms_info, "timeZone", "Europe/Brussels"), ["Europe/Brussels"]),
    ("ms-info-utc-offset", put(ms_info, "utcOffset", 3600), ['"utcOffset": 3600']),
    ("sub-control-host-name", put(sub, "name", "nas.synthetica.lan"), ["synthetica.lan"]),
    ("states-key-known-room", both(named_room("Keuken"), put(states, "Keuken", S1)), ['"Keuken"']),
    (
        "sub-control-key-known-room",
        both(named_room("Zolder"), put(sub_controls, "Zolder", {"type": "Dimmer", "uuidAction": S1})),
        ['"Zolder"'],
    ),
    ("control-type-room-name", both(named_room("Zolder"), put(ctl, "type", "Zolder")), ['"Zolder"']),
    ("unknown-section-numbers", put(top, "geoX", {"restrictions": 51.0543, "color": 3.71935}), ["51.0543", "3.71935"]),
    ("unknown-section-list", put(top, "geoY", [51.0543, 3.71935]), ["51.0543", "3.71935"]),
    ("weather-server-latitude", put(lambda d: d["weatherServer"], "lat", 51.0543), ["51.0543"]),
    ("weather-server-id", put(lambda d: d["weatherServer"], "id", 51.0543), ["51.0543"]),
    # Event tables (finding L-M10 and the text ruling), every spelling the review tried.
    *[
        (f"value-table-{name}", state_frame("global", name, value_frame([(S1, 470.5)])), [", 470.5)"])
        for name in (
            "sunrise",
            "sunset",
            "SUNRISE",
            "sunriseTime",
            "dawnStart",
            "civilDusk",
            "sunAzimuth",
            "sunElevation",
            "solarAltitude",
            "latitude",
            "timeZoneOffset",
            "utc_offset",
            "miniserverTime",
            "sun_rise",
            "sunRiseTime",
            "sonnenaufgang",
            "zonsopgang",
            "astroNoon",
            "solarNoon",
            "daylength",
            "dayLength",
            "sunPos",
            "geoLat",
            "lat",
            "lon",
            "gmtOffset",
            "localTime",
            "dstOffset",
            "sunAngle",
        )
    ],
    ("value-table-sun-position", state_frame("ctl", "sunPosition", value_frame([(S1, 187.25)])), [", 187.25)"]),
    ("text-table-sunset", state_frame("global", "sunset", text_frame([(S1, "16:54")])), ["16:54"]),
    ("text-coordinate", state_frame("ctl", "plain", text_frame([(S1, "51.0543")])), ["51.0543"]),
    ("text-coordinate-5", state_frame("ctl", "plain", text_frame([(S1, "3.71935")])), ["3.71935"]),
    ("text-coordinate-pair", state_frame("ctl", "plain", text_frame([(S1, "51.0543, 3.7193")])), ["51.0543"]),
    ("text-jwt", state_frame("ctl", "plain", text_frame([(S1, JWT)])), ["eyJhbGci"]),
    ("text-host", state_frame("ctl", "plain", text_frame([(S1, "nas.synthetica.lan")])), ["synthetica.lan"]),
    ("text-credentials", state_frame("ctl", "plain", text_frame([(S1, "user=synthadm pass=Gx7")])), ["synthadm"]),
    ("text-person", state_frame("ctl", "plain", text_frame([(S1, "Anna Pieters")])), ["Pieters"]),
    ("text-room-lower-case", state_frame("ctl", "plain", text_frame([(S1, "keuken synthetica")])), ["keuken synth"]),
    ("text-phone", state_frame("ctl", "plain", text_frame([(S1, "+32475123456")])), ["475123456"]),
    # The one shape the earlier rounds kept: a number of an undocumented state (P.11a §5).
    ("value-table-phone", state_frame("ctl", "plain", value_frame([(S1, float(PHONE))])), [f", {float(PHONE)})"]),
]


@pytest.mark.parametrize(("mutate", "needles"), [p[1:] for p in P11A_PROBES], ids=[p[0] for p in P11A_PROBES])
def test_p11c_every_p11a_probe_stays_off_disk(mutate: Callable[..., list[bytes]], needles: list[str]) -> None:
    document = house()
    frames = mutate(document)

    text = written(document, frames).lower()

    for needle in needles:
        assert needle.lower() not in text, needle


# --------------------------------------------------------------------------- review P.11b item 1 (MA-1)


@pytest.mark.parametrize(
    "mutate",
    [
        put(room, "statistic", {"frequency": PHONE}),
        put(ctl, "extraData", {"statistic": {"frequency": PHONE}}),
        put(ctl, "restrictions", [PHONE]),
        lambda d: (d["controls"][METERED]["statistic"].__setitem__("frequency", PHONE), [])[1],
        lambda d: (d["controls"][METERED]["statistic"]["outputs"][0].__setitem__("id", PHONE), [])[1],
    ],
    ids=["room-statistic", "nested-unknown-statistic", "restrictions-list", "frequency-off-range", "output-id"],
)
def test_p11c_a_number_reaches_disk_only_at_its_documented_path_and_shape(
    mutate: Callable[..., list[bytes]],
) -> None:
    document = house()
    mutate(document)

    assert str(PHONE) not in written(document)


def test_p11c_a_fractional_category_colour_is_dropped_and_refused() -> None:
    document = house()
    cat(document)["color"] = 3.71935
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)

    assert "color" not in out["cats"][anonymiser.uuid(next(iter(document["cats"])))]
    anonymiser.self_check(out)
    out["cats"][anonymiser.uuid(next(iter(document["cats"])))]["color"] = 3.71935
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(out)
    assert caught.value.hits == {"unreviewed_value": 1}


@pytest.mark.parametrize(
    ("where", "value"),
    [
        (("rooms", "statistic"), {"frequency": PHONE}),
        (("controls", "extraData"), {"statistic": {"frequency": PHONE}}),
        (("controls", "restrictions"), [PHONE]),
    ],
)
def test_p11c_the_self_check_refuses_a_misplaced_number(where: tuple[str, str], value: object) -> None:
    anonymiser = Anonymiser(1)
    out = anonymiser.structure(house())
    section, key = where
    record = next(iter(out[section].values()))
    record[key] = value

    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check(out)


# --------------------------------------------------------------------------- review P.11b items 2 and 5 (MI-1)


@pytest.mark.parametrize(
    "mutate",
    [
        both(named_room("Upperdeck"), put(global_states, "Upperdeck", S1), put(states, "Upperdeck", S2)),
        both(named_room("Upperdeck"), put(top, "caller", {"1": {"states": {"Upperdeck": S1}}})),
        both(named_room("UpperDeck"), put(states, "UpperDeck", S1)),
        both(named_room("Upperdeck"), put(sub_controls, f"{S1}/Upperdeck", {"type": "Dimmer", "uuidAction": S1})),
        put(sub_controls, f"{S1}/AnnaPieters", {"type": "Dimmer", "uuidAction": f"{S1}/AnnaPieters"}),
    ],
    ids=["repeated-key", "caller-state-map", "camel-case-name", "uuid-suffix-known-name", "uuid-suffix-unknown-name"],
)
def test_p11c_a_private_state_or_suffix_key_never_becomes_vocabulary(mutate: Callable[..., list[bytes]]) -> None:
    document = house()
    mutate(document)

    text = written(document).lower()

    assert "upperdeck" not in text
    assert "annapieters" not in text


def test_p11c_a_single_control_keeps_its_documented_state_beside_a_room_of_that_name() -> None:
    document = house()
    document["controls"] = {
        PARENT_UUID: {
            "name": "Plafond",
            "type": "Dimmer",
            "uuidAction": PARENT_UUID,
            "defaultRating": 0,
            "isSecured": False,
            "states": {"position": S1},
        }
    }
    room(document)["name"] = "position"
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)

    (control,) = parse_structure(out).controls.values()
    assert dict(control.states) == {"position": anonymiser.uuid(S1)}
    anonymiser.self_check(out)


def test_p11c_the_self_check_refuses_an_undocumented_state_key() -> None:
    anonymiser = Anonymiser(1)
    out = anonymiser.structure(house())
    out["controls"][anonymiser.uuid(PARENT_UUID)]["states"]["Upperdeck"] = anonymiser.uuid(S1)

    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(out)
    assert caught.value.hits == {"unreviewed_key": 1}


# --------------------------------------------------------------------------- review P.11b item 3 (MI-2)

PRIVATE_ICONS = ["unknownperson", "invented-lower-pass", "Icons/invented-lower-pass.png", f"Icons/{ICON}-private.png"]


@pytest.mark.parametrize("field", ["image", "icon", "defaultIcon"])
@pytest.mark.parametrize("icon", PRIVATE_ICONS)
def test_p11c_an_icon_outside_the_documented_forms_never_reaches_disk(field: str, icon: str) -> None:
    document = house()
    room(document)[field] = icon
    ctl(document)[field] = icon
    sub(document)[field] = icon

    text = written(document)

    assert "invented-lower-pass" not in text
    assert "unknownperson" not in text
    assert "-private" not in text


def test_p11c_the_self_check_refuses_an_icon_outside_the_documented_forms() -> None:
    anonymiser = Anonymiser(1)
    document = house()
    room(document)["image"] = f"Icons/{ICON}.png"
    out = anonymiser.structure(document)
    written_room = next(iter(out["rooms"].values()))
    assert written_room["image"] == f"Icons/{anonymiser.uuid(ICON)}.png"
    anonymiser.self_check(out)

    for icon in PRIVATE_ICONS:
        written_room["image"] = icon.replace(ICON, anonymiser.uuid(ICON))
        with pytest.raises(AnonymiserLeakError) as caught:
            anonymiser.self_check(out)
        assert caught.value.hits == {"unreviewed_text": 1}, icon


# --------------------------------------------------------------------------- review P.11b items 4 and 6 (MI-4)

COORDINATES = ["0013,1275", "0013,1275°", "53,26; 13,12", "53.26; 0.00", "51°3'15\"N", "51.05° N", "-003.71935"]


@pytest.mark.parametrize("text", COORDINATES)
def test_p11c_coordinates_in_every_spelling_leave_the_text_table(text: str) -> None:
    document = house()
    frames = [text_frame([(DIMMER_POSITION, text)])]

    out = written(document, frames)

    assert text not in out
    assert json.dumps(text)[1:-1] not in out


@pytest.mark.parametrize("text", COORDINATES)
def test_p11c_the_self_check_refuses_a_coordinate_it_never_saw(text: str) -> None:
    anonymiser = Anonymiser(1)
    anonymiser.structure(house())

    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check({"note": f"at {text} now"})
    assert caught.value.hits == {"coordinate_shape": 1}
    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check(text_frame([(anonymiser.uuid(DIMMER_POSITION), text)]))


@pytest.mark.parametrize("text", ["21.5432 °C", "21.5432°C", "-3.7193 %", "13.1275 kWh", "21.5", "1013 hPa"])
def test_p11c_a_measurement_with_an_explicit_unit_is_kept(text: str) -> None:
    anonymiser = Anonymiser(1)
    anonymiser.structure(house())

    out = anonymiser.frame(text_frame([(DIMMER_POSITION, text)]))

    assert isinstance(out, bytes)
    assert decode_text_table(out[8:])[0].text == text
    anonymiser.self_check(out, {"note": text})


# --------------------------------------------------------------------------- review P.11b item 7 (MI-3)

ALIASES = ["solarMidday", "sunTransit", "sunAlt", "zeitzone", "tijdzone", "zomertijdOffset"]


@pytest.mark.parametrize("name", ALIASES)
@pytest.mark.parametrize("where", ["global", "ctl"])
def test_p11c_the_review_aliases_lose_both_table_values(name: str, where: str) -> None:
    document = house()
    frames = state_frame(where, name, value_frame([(S1, 470.5)]))(document)
    frames.append(text_frame([(S1, "12:34")]))
    anonymiser = Anonymiser(1)
    anonymiser.structure(document)

    out_value, out_text = (anonymiser.frame(frame) for frame in frames)

    assert isinstance(out_value, bytes)
    assert isinstance(out_text, bytes)
    assert decode_value_table(out_value[8:])[0].value == 0.0
    assert decode_text_table(out_text[8:])[0].text.startswith("Text ")
    assert anonymiser.report().as_dict()["location_values"] == 2
    leak = value_frame([(anonymiser.uuid(S1), 470.5)])
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check(leak)
    assert caught.value.hits == {"location": 1}


# --------------------------------------------------------------------------- default-deny, as a property

_ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-./:@"
_MARKER = "zqx"
_leaf = st.one_of(
    st.text(_ALPHABET, min_size=1, max_size=12).map(lambda text: f"{_MARKER}{text}"),
    st.integers(min_value=7_000_000_001, max_value=7_999_999_999),
    st.floats(min_value=1.0001, max_value=89.9999, allow_nan=False).map(lambda number: round(number, 6) + 0.000001),
)
_planted = st.recursive(
    _leaf,
    lambda children: st.one_of(
        st.lists(children, max_size=3),
        st.dictionaries(st.text(_ALPHABET, min_size=1, max_size=8).map(lambda text: f"{_MARKER}{text}"), children),
    ),
    max_leaves=6,
)


def _needles(value: object) -> list[str]:
    if isinstance(value, dict):
        return [found for key, child in value.items() for found in [key, *_needles(child)]]
    if isinstance(value, list):
        return [found for child in value for found in _needles(child)]
    return [str(value)]


def _plant(document: dict[str, Any], path: list[int], key: str, value: object) -> None:
    """Walk ``path`` into the document (an index per level) and plant ``key: value`` where it stops."""
    node: object = document
    container: object = document
    for step in path:
        if isinstance(node, dict) and node:
            container = node
            node = list(node.values())[step % len(node)]
        elif isinstance(node, list) and node:
            container = node
            node = node[step % len(node)]
        else:
            break
    if isinstance(node, dict):
        container = node
    if isinstance(container, dict):
        container[key] = value
    elif isinstance(container, list):
        container.append({key: value})


_BASE = house()


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    path=st.lists(st.integers(min_value=0, max_value=60), max_size=7),
    key=st.text(_ALPHABET, min_size=1, max_size=10).map(lambda text: f"{_MARKER}K{text}"),
    value=_planted,
)
# WP-L.5l: the falsifying example of the property below, pinned so it runs whatever the
# Hypothesis database holds, with three neighbours of the same shape: a one-letter host,
# another unknown scheme with a port and a path, and a one-letter scheme.
@example(path=[], key="zqxK0", value="zqx://0")
@example(path=[], key="zqxK1", value="zqx://a")
@example(path=[], key="zqxK2", value="qqq://7:8080/api")
@example(path=[], key="zqxK3", value="z://0")
# WP-L.5n: the forms the L.5l review left open — a scheme glued to a word character
# (the pattern must not anchor the scheme to a word boundary) and a scheme longer
# than the 16 characters RFC 3986 §3.1 sets no limit on.
@example(path=[], key="zqxK4", value="x_http://nas.synthetica.lan")
@example(path=[], key="zqxK5", value="1z://nas.synthetica.lan")
@example(path=[], key="zqxK6", value="abcdefghijklmnopq://nas.synthetica.lan")
def test_p11c_random_unknown_keys_and_values_at_random_depths_never_reach_disk(
    path: list[int], key: str, value: object
) -> None:
    document = copy.deepcopy(_BASE)
    _plant(document, path, key, value)
    anonymiser = Anonymiser(1)

    out = anonymiser.structure(document)
    text = json.dumps(out, ensure_ascii=False)

    anonymiser.self_check(out)
    for needle in [key, *_needles(value)]:
        assert needle not in text, needle


#: Every ``scheme://host`` form of the pinned example and its neighbours, with the host
#: each one must keep as an original and whether the address field keeps the scheme:
#: the whole URL leaves the output, and the host alone is a needle that reads its own
#: name — never a year, and never hidden by a root dot. The next three are WP-L.5n: a
#: scheme glued to a word character (the old ``\b`` let these through, in both
#: spellings) and a scheme of 17 letters (the old ``{0,15}`` capped a scheme at 16
#: characters; RFC 3986 §3.1 sets no limit). The ``x_http`` spelling glued to an
#: underscore is the one form whose scrubbed value is not itself one registered
#: pseudonym (the ``x_`` stays outside the URL match), so review L.5n B1
#: replaces that field whole.
URL_FORMS = [
    ("zqx://0", "0", True),
    ("zqx://a", "a", True),
    ("qqq://7:8080/api", "7", True),
    ("z://0", "0", True),
    ("zqx://nas.synthetica.lan", "nas.synthetica.lan", True),
    ("zqx://nas.synthetica.lan:8080/x", "nas.synthetica.lan", True),
    ("zqx://user@nas.synthetica.lan:8080/x?q=1", "nas.synthetica.lan", True),
    ("zqx://nas.synthetica.lan#frag", "nas.synthetica.lan", True),
    ("zqx://nas.synthetica.lan./x", "nas.synthetica.lan", True),
    ("zqx://[2001:db8::1]:80/x", "2001:db8::1", True),
    ("zqx://2001:db8::1/x", "2001:db8::1", True),
    ("x_http://nas.synthetica.lan", "nas.synthetica.lan", False),
    ("1z://nas.synthetica.lan", "nas.synthetica.lan", True),
    ("abcdefghijklmnopq://nas.synthetica.lan", "nas.synthetica.lan", True),
]


@pytest.mark.parametrize(("value", "host", "keeps_scheme"), URL_FORMS)
def test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm(
    value: str, host: str, *, keeps_scheme: bool
) -> None:
    # ``msInfo.localUrl`` is a documented address field (SR-7.5) and the one place the
    # rewritten structure keeps a scrubbed URL, so the replacement itself is what is
    # asserted here: an undocumented key would drop the value without scrubbing it.
    anonymiser = Anonymiser(1)
    document = house()
    document["msInfo"]["localUrl"] = value
    out = anonymiser.structure(document)
    written = out["msInfo"]["localUrl"]
    scheme = value.split("://", 1)[0].lower()

    assert isinstance(written, str)
    assert written.startswith(f"{scheme}://host-" if keeps_scheme else "host-")
    assert written.endswith(".example.invalid")
    assert value not in json.dumps(out, ensure_ascii=False)
    anonymiser.self_check(out)
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check({"note": f"kept {value}"})
    assert caught.value.hits["url"] == 1
    if len(host) >= 3:  # a shorter host is no needle at all, so it hunts nothing
        with pytest.raises(AnonymiserLeakError) as caught:
            anonymiser.self_check({"note": f"kept {host}"})
        assert "host" in caught.value.hits


def test_p11c_a_bare_ipv6_url_authority_is_no_needle_for_its_first_hextet() -> None:
    """``zqx://2001:db8::1/x`` names one host; the ``2001`` before its first colon names nobody."""
    anonymiser = Anonymiser(1)
    document = house()
    document["msInfo"]["localUrl"] = "zqx://2001:db8::1/x"
    out = anonymiser.structure(document)

    anonymiser.self_check(out)
    anonymiser.self_check({"note": "a copyright from 2001"})  # a hextet is not a host
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check({"note": "the host 2001:db8::1 again"})
    assert caught.value.hits == {"host": 1}


#: URL-like forms with no plain ``://`` and the host each one must lose (WP-L.5n
#: item 3 and review L.5n M1 / minors 1 and 2): protocol-relative references, UNC
#: paths (with the Windows long-path prefixes and a mixed share separator),
#: percent-encoded and half-encoded ``://`` (either hex case), and an authority
#: written only in encoded form. All values synthetic.
SCHEMELESS_FORMS = [
    ("//nas.synthetica.lan/x", "nas.synthetica.lan"),
    ('src="//cdn.synthetica.lan/a.js"', "cdn.synthetica.lan"),
    ("\\\\nas.synthetica.lan\\share", "nas.synthetica.lan"),
    ("smb:\\\\nasbox\\share", "nasbox"),
    ("http%3A%2F%2Fnas.synthetica.lan", "nas.synthetica.lan"),
    ("http%3a%2f%2fnas.synthetica.lan%2Fx", "nas.synthetica.lan"),
    # review L.5n M1: after a written %3A%2F%2F the whole encoded authority is
    # an URL — no dot required, %40 user info and %3A port included.
    ("http%3A%2F%2Fnasbox%2Fx", "nasbox"),
    ("http%3A%2F%2Fnasbox%3A8080", "nasbox"),
    ("http%3A%2F%2Fuser%40nas.synthetica.lan", "nas.synthetica.lan"),
    ("http%3A%2F%2Fuser%3Apw%40nas.synthetica.lan", "nas.synthetica.lan"),
    ("http%3A%2F%2Fnas%2Esynth%2Elan", "nas%2Esynth%2Elan"),
    # half-encoded :// (one of the two halves encoded)
    ("http%3A//nas.synthetica.lan", "nas.synthetica.lan"),
    ("http:%2F%2Fnas.synthetica.lan", "nas.synthetica.lan"),
    # review L.5n minor 1: a host may start with a digit or an underscore and
    # may spell a non-ASCII name (RFC 1123, IDN).
    ("//1nas.synthetica.lan/x", "1nas.synthetica.lan"),
    ("//_svc.synthetica.lan", "_svc.synthetica.lan"),
    ("//nås.synthetica.lan/x", "nås.synthetica.lan"),
    ("\\\\1nasbox\\share", "1nasbox"),
    ("\\\\?\\UNC\\nasbox\\share", "nasbox"),
    ("\\\\nasbox/share", "nasbox"),
    # review L.5n minor 2: a colon the scheme rule did not consume
    ("://nas.synthetica.lan/x", "nas.synthetica.lan"),
]


@pytest.mark.parametrize(("value", "host"), SCHEMELESS_FORMS)
def test_l5n_a_url_like_form_without_a_scheme_loses_its_host(value: str, host: str) -> None:
    # The documented address field again for the structure row, plus the two other
    # ways such a value leaves a recording: as scrubbed free text and nested in a
    # JSON string inside a text frame (the frame path parses the JSON first, so the
    # host must die inside the string value, not only in the raw frame text).
    anonymiser = Anonymiser(1)
    document = house()
    document["msInfo"]["localUrl"] = value

    out = anonymiser.structure(document)
    text = json.dumps(out, ensure_ascii=False)
    frame = anonymiser.frame(json.dumps({"LL": {"control": "jdev/sps/keep", "value": value}}))
    scrubbed = anonymiser.scrub_text(value)

    assert host not in text
    assert isinstance(frame, str)
    assert host not in json.loads(frame)["LL"]["value"]
    assert host not in scrubbed
    anonymiser.self_check(out, frame)
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check({"note": f"kept {host}"})
    assert "host" in caught.value.hits


#: Ordinary values the L.5l review lists as must-not-change, plus the neighbours of
#: each new pattern: a lone ``//`` comment, a slash pair glued into a word, a Windows
#: path with one backslash, a bare server name without a share, ratios and versions,
#: and the all-digit and encoded look-alikes of the review L.5n patterns.
ORDINARY_URL_NEIGHBOURS = [
    "12:30",
    "07:50:12",
    "16:9",
    "the ratio a:b is 2:1",
    "C:\\x",
    "C:\\Users\\synth\\note.txt",
    "1.2.3",
    "Note: buy milk",
    "// this is a comment",
    "//fixme later",
    "a//b",
    "end//start",
    "4711 W",
    "21.5 °C",
    "\\\\nasbox",
    "//1.2.3",
    "//etc/passwd",
    "see :// later",
    "std::vector",
    "\\\\.\\pipe\\synth",
    "\\\\wsl$\\synth\\x",
    "\\\\?\\C:\\synth",
    "50%2F50",
    "%3A%2F%2F alone",
]


@pytest.mark.parametrize("text", ORDINARY_URL_NEIGHBOURS)
def test_l5n_ordinary_values_survive_every_url_rule(text: str) -> None:
    anonymiser = Anonymiser(1)

    assert anonymiser.scrub_text(text) == text
    frame = anonymiser.frame(json.dumps({"LL": {"control": "jdev/sps/keep", "value": text}}))
    assert isinstance(frame, str)
    assert json.loads(frame)["LL"]["value"] == text
    anonymiser.self_check({"note": text}, frame)


#: URL-like forms the rewrite still leaves alone — every one a documented limit in
#: the module docstring, pinned so a future change notices when one starts to
#: match (or stops to). A single-label ``//printer/jobs`` and an all-digit first
#: label have the shape of a ``//`` comment; ``1://`` puts only digits before
#: the colon, where a host after a letter-led scheme is taken by ``_URL``; a
#: ``\\server`` without its share and a ``scheme:/host`` with one slash are the
#: shapes the rules give up on purpose; double-encoding writes no ``%3A%2F%2F``.
DOCUMENTED_LIMIT_FORMS = [
    "//printer/jobs",
    "//1.2 upgrade",
    "1://nas.synthetica.lan",
    "\\\\nasbox",
    "scheme:/nas.synthetica.lan",
    "%253A%252F%252Fnas.synthetica.lan",
]


@pytest.mark.parametrize("text", DOCUMENTED_LIMIT_FORMS)
def test_l5n2_documented_limits_stay_ordinary(text: str) -> None:
    anonymiser = Anonymiser(1)

    assert anonymiser.scrub_text(text) == text
    anonymiser.self_check({"note": text})


def test_l5n3_a_scheme_less_reference_keeps_its_user_as_a_documented_limit() -> None:
    # Review L.5n minor 4, pinned as a documented limit (module docstring): in
    # a scheme-less "//user:pw@host" reference the e-mail rule rewrites
    # "pw@host" as an address, so the password and the host die and the user
    # before the colon survives. Closing it fully would run the scheme-less
    # rules before the e-mail rule and change every e-mail value.
    anonymiser = Anonymiser(1)
    value = "//user:pw@nas.synthetica.lan/x"

    out = anonymiser.scrub_text(value)

    assert re.fullmatch(r"//user:user-[0-9a-f]{6}@example\.invalid/x", out), out
    anonymiser.self_check({"note": out})
    with pytest.raises(AnonymiserLeakError):
        anonymiser.self_check({"note": value})


def test_l5n_a_plain_url_keeps_its_scrubbed_shape() -> None:
    # A value v6 already scrubbed must still be a scrubbed URL of the same shape:
    # the relaxation of ``_URL`` adds matches, it takes none away (fuzzed over the
    # old pattern; see the WP-L.5n report).
    anonymiser = Anonymiser(1)

    out = anonymiser.scrub_text("http://10.77.0.43:80")

    assert out.startswith("http://host-")
    assert out.endswith(".example.invalid")


#: Address values the patterns only *partly* scrub (review L.5n B1): the rows of
#: that review's B1 table. On main the rewritten value carried an unrecognised
#: host, the self-check saw an unsettled leaf and the recording was refused; the
#: ``_keep(scrubbed)`` hunk on the reviewed head settled such a value and wrote
#: it with a clean check. The rewrite must instead replace the field whole.
PARTLY_SCRUBBED_ADDRESSES = [
    ("nasbox.home.lan 10.0.0.5", "10.0.0.5"),
    ("10.0.0.5 via secret-router", "10.0.0.5"),
    ("http://10.0.0.5 nasbox.home.lan", "10.0.0.5"),
]


@pytest.mark.parametrize(("value", "needle"), PARTLY_SCRUBBED_ADDRESSES)
def test_l5n2_a_partly_scrubbed_address_is_replaced_whole(value: str, needle: str) -> None:
    # Whole replacement (one host pseudonym, nothing of the value kept) or a
    # refusal — a partly scrubbed value settled by the rewrite is the privacy
    # regression this test closes.
    anonymiser = Anonymiser(1)
    document = house()
    document["msInfo"]["localUrl"] = value

    out = anonymiser.structure(document)
    written = out["msInfo"]["localUrl"]

    assert isinstance(written, str)
    assert re.fullmatch(r"host-[0-9a-f]{6}\.example\.invalid", written), written
    assert value not in json.dumps(out, ensure_ascii=False)
    anonymiser.self_check(out)
    with pytest.raises(AnonymiserLeakError) as caught:
        anonymiser.self_check({"note": f"the address was {needle} before"})
    assert "ip" in caught.value.hits
