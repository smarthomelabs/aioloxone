"""The synthetic house against ``docs/spec`` — the structure ↔ controls mapping.

What this file pins, and why it reads the spec instead of the library:
the R.3 lanes carry the structure and controls modules as **interface stubs**
(``raise NotImplementedError``, WP-H.2), so a wave-0 test that called
``aioloxone.structure.parse`` would only prove the stub raises.  Everything
here is therefore a claim about the authored document and the specs that
authorised it — the two artefacts this lane owns.  When the structure lane's
body lands, its own suite re-reads this same fixture and the claims below stay
true of it: they are the fixture's contract, not a second parse.

Sources, all under ``docs/spec``: ``structure.md`` §3 (section shapes, the
SR-3.10 key tables), §4 (controls, rooms, the uuid index, sub-control
identity), §5 (``cfmt``), §6 (locks and restrictions), §7 (credential
safety); ``controls/*.md`` (the type names and the wire keys each family
documents); ``docs/spec/vectors/structure-*.json`` and ``cfmt-render.json``
(loaded, never retyped).  Ids, names and addresses are invented
(AGENTS.md rule 2).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fixtures import (
    MANDATORY_CONTROL_FIELDS,
    OBJECT_ID_RE,
    REPOSITORY_ROOT,
    SYNTHETIC_HOUSE,
    all_controls,
    load_synthetic_house,
    make_control,
    new_object_id,
    sub_control_identity,
)

REPO: Final[Path] = REPOSITORY_ROOT
SPEC: Final[Path] = REPO / "docs" / "spec"
STRUCTURE_SPEC: Final[Path] = SPEC / "structure.md"
CONTROLS_SPEC: Final[Path] = SPEC / "controls"
VECTORS: Final[Path] = SPEC / "vectors"

# Which family spec registers each type the house carries.  Each value is the
# file whose §heading names the type; the test asserts the file really does.
CONTROL_TYPE_FAMILIES: Final[dict[str, str]] = {
    "LightControllerV2": "lighting.md",  # "Registered type name: LightControllerV2"
    "Dimmer": "lighting.md",  # §Dimmer, "Registered name `Dimmer`"
    "ColorPickerV2": "lighting.md",  # §ColorPickerV2
    "LightsceneRGB": "lighting.md",  # §LightsceneRGB
    "Switch": "inputs.md",  # §Switch, "Registered name `Switch`"
    "TimedSwitch": "inputs.md",  # §TimedSwitch
    "Pushbutton": "inputs.md",  # §Pushbutton
    "Slider": "inputs.md",  # §Slider / ValueSelector
    "UpDownDigital": "inputs.md",  # §UpDownDigital / UpDownAnalog (commands only)
    "Radio": "inputs.md",  # §Radio
    "TextInput": "inputs.md",  # §TextInput
    "InfoOnlyAnalog": "inputs.md",  # §InfoOnlyAnalog / InfoOnlyDigital / ...
    "Jalousie": "shading.md",  # §Jalousie
    "Meter": "energy.md",  # §Meter
    "IRoomControllerV2": "climate.md",  # §IRoomControllerV2
    "Ventilation": "ventilation.md",  # family file, §States
    "AudioZoneV2": "audio.md",  # family file, §States
    "NfcCodeTouch": "access-security.md",  # §NfcCodeTouch
    "Alarm": "access-security.md",  # §Alarm
    "Tracker": "access-security.md",  # §Tracker
    "IntercomV2": "intercom.md",  # family file, §States
}

#: Keys a family spec documents only in *shorthand* — a stem printed once with
#: its suffixes: ``totalDay/Week/Month/Year`` and
#: ``totalNeg{Day,Week,Month,Year}`` [D Structure File v17 §Meter 4398-4430,]
#: quoted by docs/spec/controls/energy.md §Meter, and
#: ``presenceMin/Max``, ``absenceMin/Max``,
#: ``temperatureIndoor/Outdoor/Target`` [D §Ventilation 6073-6097] quoted by
#: docs/spec/controls/ventilation.md §States. An identifier scan of the prose
#: cannot read a stem-with-suffix list out of backticks, so the expansion lives
#: here, one row per type, instead of being invented inside the checker.
SHORTHAND_DOCUMENTED: Final[dict[str, frozenset[str]]] = {
    "Meter": frozenset(
        {
            "totalDay",
            "totalWeek",
            "totalMonth",
            "totalYear",
            "totalNegDay",
            "totalNegWeek",
            "totalNegMonth",
            "totalNegYear",
        }
    ),
    "Ventilation": frozenset(
        {
            "presenceMin",
            "presenceMax",
            "absenceMin",
            "absenceMax",
            "temperatureIndoor",
            "temperatureOutdoor",
            "temperatureTarget",
        }
    ),
}

#: Cross-family members the structure file carries on a control [SR-3.10].
STRUCTURE_CONTROL_MEMBERS: Final[frozenset[str]] = frozenset(
    {
        "name",
        "type",
        "uuidAction",
        "defaultRating",
        "isSecured",
        "room",
        "cat",
        "states",
        "details",
        "statistic",
        "restrictions",
        "securedDetails",
        "hasControlNotes",
        "subControls",
    }
)

#: The states and detail keys the house carries per Loxone type, as a union over
#: every control of that type.  This is the fixture side of the mapping: the
#: family spec says which wire keys exist (the test above proves that), this
#: table says which of them the house actually exercises, so a lane can rely on
#: finding them and a silent removal or an accidental addition is a failure
#: here rather than a missing parametrisation two lanes later.  Each row cites
#: the section the names come from.
HOUSE_STATES: Final[dict[str, frozenset[str]]] = {
    "LightControllerV2": frozenset(  # §LCV2 states table
        {"activeMoods", "moodList", "favoriteMoods", "additionalMoods", "circuitNames", "daylightConfig", "presence"}
    ),
    "Dimmer": frozenset({"position"}),  # §Dimmer states table
    "ColorPickerV2": frozenset({"color", "sequence"}),  # §ColorPickerV2 states table
    "LightsceneRGB": frozenset({"color", "red", "green", "blue"}),  # §LightsceneRGB
    "Switch": frozenset({"active", "lockedOn"}),  # §Switch [D 5708-5712]
    "TimedSwitch": frozenset({"deactivationDelay", "deactivationDelayTotal"}),  # §TimedSwitch [D 5782-5794]
    "Pushbutton": frozenset({"active"}),  # §Pushbutton [D 4770-4771]
    "UpDownDigital": frozenset(),  # commands only — the house must not invent a state [D absence]
    "Slider": frozenset({"value", "error"}),  # §Slider [D 5206-5210]
    "Radio": frozenset({"activeOutput"}),  # §Radio [D 4864-4866]
    "TextInput": frozenset({"text"}),  # §TextInput [D 5765-5773]
    "InfoOnlyAnalog": frozenset({"value"}),  # §InfoOnlyAnalog / ... table
    "Jalousie": frozenset(  # §Jalousie states table + ``jLocked`` [SR-6.3]
        {
            "position",
            "shadePosition",
            "up",
            "down",
            "targetPosition",
            "targetPositionLamelle",
            "autoAllowed",
            "autoActive",
            "safetyActive",
            "locked",
            "deviceState",
            "infoText",
            "jLocked",
        }
    ),
    "Meter": frozenset({"actual", "total", "totalNeg", "storage", "totalDay", "totalWeek"}),  # §Meter [D 4398-4430]
    "IRoomControllerV2": frozenset(  # §IRCv2 states table
        {
            "activeMode",
            "operatingMode",
            "currentMode",
            "overrideReason",
            "overrideEntries",
            "tempActual",
            "tempTarget",
            "comfortTemperature",
            "comfortTemperatureCool",
            "comfortTolerance",
            "absentMinOffset",
            "absentMaxOffset",
            "frostProtectTemperature",
            "heatProtectTemperature",
            "prepareState",
            "openWindow",
            "capabilities",
            "fan",
            "humidityActual",
        }
    ),
    "Ventilation": frozenset(  # §Ventilation states table
        {
            "speed",
            "mode",
            "ventReason",
            "activeTimerProfile",
            "overwriteUntil",
            "stoppedBy",
            "controlInfo",
            "temperatureSupport",
            "humidityIndoor",
            "temperatureIndoor",
        }
    ),
    "AudioZoneV2": frozenset(  # §audio States table
        {
            "serverState",
            "clientState",
            "playState",
            "power",
            "volumeStep",
            "volume",
            "defaultVolume",
            "alarmVolume",
            "maxVolume",
            "isLocked",
            "bluetooth",
        }
    ),
    "NfcCodeTouch": frozenset(  # §NfcCodeTouch + the credential row [SR-7.1]
        {
            "deviceState",
            "codes",
            "codeDate",
            "history",
            "historyDate",
            "keyPadAuthType",
            "lastcode",
            "lasttag",
            "events",
            "lastid",
            "nfcLearnResult",
        }
    ),
    "Alarm": frozenset(  # §Alarm states table
        {"armed", "disabledMove", "armedAt", "nextLevelAt", "level", "nextLevel", "startTime"}
    ),
    "Tracker": frozenset({"entries"}),  # §Tracker [D 5817-5822]
    "IntercomV2": frozenset({"bell", "address", "answers", "muted", "deviceState"}),  # §intercom States
}

#: The detail keys per type; a type absent from this table carries no ``details``
#: block in the house, which is asserted too.
HOUSE_DETAILS: Final[dict[str, frozenset[str]]] = {
    "LightControllerV2": frozenset({"masterValue", "masterColor"}),
    "ColorPickerV2": frozenset({"pickerType", "TWMin", "TWMax"}),
    "LightsceneRGB": frozenset({"sceneList"}),
    "Pushbutton": frozenset({"type"}),
    "TimedSwitch": frozenset({"isStairwayLs"}),
    "Slider": frozenset({"format", "min", "max", "step"}),
    "Radio": frozenset({"allOff", "outputs"}),
    "InfoOnlyAnalog": frozenset({"format"}),
    "Jalousie": frozenset({"jLockable"}),
    "Meter": frozenset({"type", "actualFormat", "totalFormat", "totalFormatNeg", "storageFormat"}),
    "IRoomControllerV2": frozenset({"SingleComfortTemperature", "timerModes"}),
    "Ventilation": frozenset({"type", "hasPresence", "modes", "timerProfiles"}),
    "AudioZoneV2": frozenset({"server", "playerid", "clientType", "validOutputs"}),
    "NfcCodeTouch": frozenset({"type"}),
    "Tracker": frozenset({"maxEntries"}),
    "IntercomV2": frozenset({"lastBellEventImages"}),
}

#: State names whose values are credentials [SR-7.1: NfcCodeTouch is the only row].
CREDENTIAL_STATES: Final[frozenset[str]] = frozenset({"lastcode", "lasttag", "events", "lastid", "nfcLearnResult"})

#: The fields §5 names as carrying a display format [SR-5 preamble].
FORMAT_FIELDS: Final[frozenset[str]] = frozenset(
    {"format", "actualFormat", "totalFormat", "totalFormatNeg", "storageFormat"}
)

ID_OR_SUFFIX: Final[re.Pattern[str]] = re.compile(rf"{OBJECT_ID_RE.pattern}(/[A-Za-z0-9_]+)?$", re.ASCII)
KIT_ID: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{18}")
RFC_ID: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
CANONICAL_INT: Final[re.Pattern[str]] = re.compile(r"-?(?:0|[1-9][0-9]*)$")
IDENTIFIER: Final[re.Pattern[str]] = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
BACKTICKED: Final[re.Pattern[str]] = re.compile(r"`([^`\n]+)`")


@pytest.fixture
def house() -> dict[str, Any]:
    """The authored synthetic house, freshly parsed for each test."""
    return load_synthetic_house()


# --------------------------------------------------------------- document walk


def walk_strings(node: Any) -> list[tuple[str, str]]:
    """Yield ``(kind, string)`` for every key and string value, at any depth.

    The walk mirrors what ``structure_ids`` reads [SR-4.2, SR-4.3]: all keys,
    all string values, nested values at any depth.
    """
    found: list[tuple[str, str]] = []
    if isinstance(node, dict):
        for key, value in node.items():
            found.append(("key", key))
            found.extend(walk_strings(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(walk_strings(item))
    elif isinstance(node, str):
        found.append(("value", node))
    return found


def sections_of(path: Path) -> dict[str, str]:
    """Split a spec file on its level-2 ``## `` headings (``###`` stays inside)."""
    text = path.read_text(encoding="utf-8")
    parts: dict[str, str] = {}
    heading = "(preamble)"
    body: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            parts[heading] = "\n".join(body)
            heading = line[3:].strip()
            body = []
        else:
            body.append(line)
    parts[heading] = "\n".join(body)
    return parts


def identifier_tokens(text: str) -> set[str]:
    """Every backticked bare identifier a spec text carries (``details.x`` counts as ``x``)."""
    tokens: set[str] = set()
    for span in BACKTICKED.findall(text):
        candidate = span.rsplit(".", 1)[-1].strip()
        if IDENTIFIER.match(candidate):
            tokens.add(candidate)
    return tokens


def documented_for_type(loxone_type: str, family_file: str) -> set[str]:
    """The identifiers the family spec carries for a type: its own section when
    a heading names it, otherwise the whole family file, plus the shared rules
    of ``controls/README.md`` and the lock and credential rules of
    ``structure.md`` §6/§7 [SR-6.2, SR-6.3, SR-7.1]."""
    body = None
    for heading, text in sections_of(CONTROLS_SPEC / family_file).items():
        if re.search(rf"\b{re.escape(loxone_type)}\b", heading):
            body = text if body is None else f"{body}\n{text}"
    if body is None:
        body = (CONTROLS_SPEC / family_file).read_text(encoding="utf-8")
    shared = identifier_tokens((CONTROLS_SPEC / "README.md").read_text(encoding="utf-8"))
    locks_and_credentials = identifier_tokens(sections_of(STRUCTURE_SPEC).get("6. Locks and restrictions", ""))
    locks_and_credentials |= identifier_tokens(sections_of(STRUCTURE_SPEC).get("7. Credential safety", ""))
    return identifier_tokens(body) | shared | locks_and_credentials


def vector_formats() -> tuple[set[str], set[str]]:
    """Return ``(formats pinned by a vector, all formats the spec §5 lists)``.

    The first set is loaded from ``cfmt-render.json`` and ``structure-units.json``
    (``given.format`` / ``given.parse`` / ``given.placeholder``); the second is
    every ``%``- or ``<``-spellings §5 prints as observed [SR-5 preamble].
    """
    pinned: set[str] = set()
    for name in ("cfmt-render.json", "structure-units.json"):
        cases = json.loads((VECTORS / name).read_text(encoding="utf-8"))["cases"]
        for case in cases:
            for key in ("format", "parse", "placeholder"):
                value = case["given"].get(key)
                if isinstance(value, str):
                    pinned.add(value)
    body = sections_of(STRUCTURE_SPEC)["5. Units and `cfmt` formats"]
    literals = {span for span in BACKTICKED.findall(body) if "%" in span or span.startswith("<")}
    return pinned, literals


def formats_in(node: Any) -> set[str]:
    """Every display-format string the document carries, wherever it sits."""
    found: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, str) and key in FORMAT_FIELDS:
                found.add(value)
            found |= formats_in(value)
    elif isinstance(node, list):
        for item in node:
            found |= formats_in(item)
    return found


def entries_of(house: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Every control entry the document spells, keyed the way the file spells it."""
    return [(key, entry) for key, entry in house["controls"].items() if isinstance(entry, dict)]


def nested_entries(house: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """``(parent key, subControls key, entry)`` for every nested sub-control."""
    out: list[tuple[str, str, dict[str, Any]]] = []
    for key, entry in entries_of(house):
        for sub_key, sub in (entry.get("subControls") or {}).items():
            out.append((key, sub_key, sub))
    return out


def states_of(entry: dict[str, Any]) -> dict[str, str]:
    return entry.get("states") or {}


def control_named(house: dict[str, Any], name: str) -> dict[str, Any]:
    matches = [entry for _, entry in entries_of(house) if entry.get("name") == name]
    assert matches, f"no control called {name!r} in the house"
    return matches[0]


# ---------------------------------------------------- §3 section shapes (§3.10)


def test_house_carries_the_wave_zero_floor(house: dict[str, Any]) -> None:
    """The §3.10 "minimal synthetic house" floor, plus what joins it [SR-3.10]."""
    assert isinstance(house["lastModified"], str)
    ms_info = house["msInfo"]
    assert ms_info["tempUnit"] == 0  # 0 = °C [SR-3.1]
    assert ms_info["miniserverType"] == 2  # Miniserver Gen 2 [SR-3.2]
    assert {"sunrise", "sunset"} <= set(house["globalStates"])
    assert house["rooms"]
    assert house["cats"]
    assert house["controls"]
    assert "operatingModes" in house
    assert "messageCenter" in house
    assert "weatherServer" in house
    types = {entry["type"] for _, entry in entries_of(house)}
    assert "NfcCodeTouch" in types  # the credential carrier [SR-7.1]
    assert any("restrictions" in entry for _, entry in entries_of(house))
    assert any(entry.get("subControls") for _, entry in entries_of(house))
    assert any("/" in key for key, _ in entries_of(house))  # a flat <parent>/<suffix> key


def test_every_object_id_uses_the_35_character_device_shape(house: dict[str, Any]) -> None:
    """New synthetic material carries device-shaped ids only [SR-4.3 kit rule].

    The id part is lowercase (real files are [O capture 2026-10-18]); a
    ``<id>/<suffix>`` key keeps the suffix's project spelling, which the
    document prints upper-case for sub-controls (`AI1`, `AI2`).
    """
    ids: set[str] = set()
    for kind, text in walk_strings(house):
        if not re.search(r"[0-9a-f]{8}-", text):
            continue
        assert ID_OR_SUFFIX.fullmatch(text), f"{kind} {text!r} is not <id> or <id>/<suffix>"
        assert not KIT_ID.search(text), f"{kind} {text!r} carries the 42-character kit shape"
        assert not RFC_ID.search(text), f"{kind} {text!r} carries the RFC 4122 shape"
        head = text.split("/", 1)[0]
        assert head == head.lower(), f"{kind} {text!r} id part is not lowercase"
        ids.add(head)
    assert len(ids) > 100, "the walk found too few ids to prove anything"
    assert all(len(candidate) == 35 for candidate in ids)


def test_rooms_and_categories_are_keyed_by_their_own_uuid(house: dict[str, Any]) -> None:
    """``rooms`` and ``cats`` are uuid-keyed objects [SR-3.4, D v17 p. 12]."""
    for key, room in house["rooms"].items():
        assert key == room["uuid"]
        assert OBJECT_ID_RE.fullmatch(key), f"room key {key!r} is not a device id"
        assert isinstance(room["name"], str)
        assert isinstance(room["image"], str)
        assert isinstance(room["defaultRating"], (int, float))
    for key, cat in house["cats"].items():
        assert key == cat["uuid"]
        assert isinstance(cat["name"], str)
        assert isinstance(cat["type"], str)
        assert isinstance(cat["color"], int)
    shades = [cat for cat in house["cats"].values() if "colorShade" in cat]
    assert shades, "no category carries the since-V17.0 colour shade"
    assert any("defaultRating" not in cat for cat in house["cats"].values()), (
        "the house must show the missing-rating reading too [SR-3.4]"
    )


def test_global_states_name_state_uuids_including_undocumented_names(house: dict[str, Any]) -> None:
    """``globalStates`` is name → uuid, undocumented names pass through [SR-3.3, SR-1.3]."""
    documented = {
        "sunrise",
        "sunset",
        "notifications",
        "miniserverTime",
        "favColors",
        "favColorSequences",
        "liveSearch",
        "modifications",
    }
    assert documented <= set(house["globalStates"])
    undocumented = set(house["globalStates"]) - documented
    assert undocumented, "the house carries no undocumented global state [SR-1.3]"
    for name, value in house["globalStates"].items():
        assert OBJECT_ID_RE.fullmatch(value), f"globalStates[{name!r}] is not a device id"


def test_operating_mode_keys_are_canonical_decimal_integers(house: dict[str, Any]) -> None:
    """``operatingModes`` keys are canonical decimals; names are project text [SR-3.5]."""
    for key, title in house["operatingModes"].items():
        assert CANONICAL_INT.fullmatch(key), f"{key!r} is not canonical decimal text"
        assert isinstance(title, str)
    assert any(key.startswith("-") for key in house["operatingModes"]), "no negative id in the house"


def test_weather_server_carries_states_formats_texts_and_field_types(house: dict[str, Any]) -> None:
    """Both ``weatherServer`` sub-sections sit **inside** the section [SR-3.6, SR-3.10]."""
    server = house["weatherServer"]
    assert {"actual", "forecast"} == set(server["states"])
    assert all(OBJECT_ID_RE.fullmatch(v) for v in server["states"].values())
    documented_formats = {"relativeHumidity", "temperature", "windSpeed", "precipitation", "barometricPressure"}
    assert set(server["format"]) <= documented_formats
    assert set(server["weatherTypeTexts"]), "no weather type texts"
    for code, text in server["weatherTypeTexts"].items():
        assert CANONICAL_INT.fullmatch(code)
        assert isinstance(text, str)
    fields = server["weatherFieldTypes"]
    assert isinstance(fields, list)
    assert fields
    for field in fields:
        assert {"id", "name", "analog"} <= set(field), f"field entry {field!r} misses a member"
    assert any("unit" in field for field in fields), "no field carries the explicit unit [SR-3.6]"


def test_message_center_block_carries_the_changed_state(house: dict[str, Any]) -> None:
    """``messageCenter`` blocks carry uuid, name, uuidAction and ``states.changed`` [SR-3.7]."""
    for key, block in house["messageCenter"].items():
        assert key == block["uuid"] == block["uuidAction"]
        assert isinstance(block["name"], str)
        assert OBJECT_ID_RE.fullmatch(block["states"]["changed"])


def test_untyped_sections_stay_present_and_raw(house: dict[str, Any]) -> None:
    """Sections the model does not type are delivered as delivered [SR-3.8]."""
    for section in ("times", "roomGroups", "modes"):
        assert section in house, f"{section} is one of the untyped sections [SR-3.8]"
        assert isinstance(house[section], dict)


# ---------------------------------------------------- §4 controls and identity


def test_every_control_carries_the_mandatory_members(house: dict[str, Any]) -> None:
    """``name``, ``type``, ``uuidAction``, ``defaultRating``, ``isSecured`` [SR-4.1, D v17 p. 15]."""
    entries = entries_of(house) + [(sub["uuidAction"], sub) for _, _, sub in nested_entries(house)]
    assert entries
    for key, entry in entries:
        missing = [member for member in MANDATORY_CONTROL_FIELDS if member not in entry]
        assert not missing, f"{key} misses {missing}"
        assert isinstance(entry["name"], str)
        assert isinstance(entry["type"], str)
        assert isinstance(entry["isSecured"], bool)


def test_control_type_names_are_the_names_a_family_spec_registers(house: dict[str, Any]) -> None:
    """Every type in the house is registered by the family spec this table names."""
    used = {entry["type"] for _, entry in entries_of(house)}
    used |= {sub["type"] for _, _, sub in nested_entries(house)}
    assert used == set(CONTROL_TYPE_FAMILIES), "the house and the family table must name the same types"
    for loxone_type, family_file in CONTROL_TYPE_FAMILIES.items():
        text = (CONTROLS_SPEC / family_file).read_text(encoding="utf-8")
        assert re.search(rf"`{re.escape(loxone_type)}`|## .*{re.escape(loxone_type)}", text), (
            f"{family_file} never names {loxone_type}"
        )


def test_state_and_detail_keys_are_documented_for_their_type(house: dict[str, Any]) -> None:
    """No state or detail key in the house is invented: each is a spec identifier [SR-1.1, §3.10]."""
    entries = entries_of(house) + [(sub["uuidAction"], sub) for _, _, sub in nested_entries(house)]
    for key, entry in entries:
        family = CONTROL_TYPE_FAMILIES[entry["type"]]
        documented = documented_for_type(entry["type"], family) | SHORTHAND_DOCUMENTED.get(entry["type"], frozenset())
        for state in states_of(entry):
            assert state in documented, f"{entry['type']} state {state!r} is not documented in {family}"
        for detail in entry.get("details") or {}:
            assert detail in documented, f"{entry['type']} details.{detail} is not documented in {family}"
        assert key != ""


def test_house_covers_exactly_the_states_and_details_the_lanes_rely_on(house: dict[str, Any]) -> None:
    """Per type the table bounds the house, and one control of the type carries all of it.

    Two halves: no control of a type carries a wire key outside the table, and
    one control per type — its exemplar — carries every key in it. A second
    control of the same type may carry a subset (the cellar blind has fewer
    states than the living-room one); nothing may carry more.
    """
    entries = entries_of(house) + [(sub["uuidAction"], sub) for _, _, sub in nested_entries(house)]
    by_type: dict[str, list[dict[str, Any]]] = {}
    for _, entry in entries:
        by_type.setdefault(entry["type"], []).append(entry)
    assert set(by_type) == set(HOUSE_STATES), "the house and the state table name different types"
    for loxone_type, expected in HOUSE_STATES.items():
        for entry in by_type[loxone_type]:
            assert set(states_of(entry)) <= set(expected), f"{entry['name']} carries an out-of-table state"
        assert any(set(states_of(entry)) == set(expected) for entry in by_type[loxone_type]), (
            f"no {loxone_type} in the house exercises the full documented role set"
        )
    detailed = {t: [e for e in group if e.get("details")] for t, group in by_type.items()}
    assert {t for t, group in detailed.items() if group} == set(HOUSE_DETAILS), (
        "a type gained or lost its details block"
    )
    for loxone_type, expected in HOUSE_DETAILS.items():
        for entry in detailed[loxone_type]:
            assert set(entry["details"]) <= set(expected), f"{entry['name']} carries an out-of-table detail key"
        assert any(set(entry["details"]) == set(expected) for entry in detailed[loxone_type]), (
            f"no {loxone_type} in the house carries the full detail set"
        )


def test_control_entries_are_exactly_what_the_builder_produces(house: dict[str, Any]) -> None:
    """Each parent entry re-derives from the builder: no hand-edited payload.

    The builder derives ``uuidAction`` from the control name and each state
    uuid from ``<name>#<state>`` (``tests/controls/fixtures.py``), so the
    document can be re-generated from what a reader already sees in it.
    """
    for key, entry in entries_of(house):
        if "/" in key:  # flat sibling key: its identity is the key, not a fresh id
            continue
        assert entry["uuidAction"] == new_object_id(f"control/{entry['name']}")
        for state, uuid in states_of(entry).items():
            assert uuid == new_object_id(f"{entry['name']}#{state}")


def test_sub_control_identities_and_the_flat_sibling_dedup(house: dict[str, Any]) -> None:
    """Both sub-control id forms, and the nested entry wins the dedup [SR-4.5]."""
    for parent_key, sub_key, sub in nested_entries(house):
        parent = house["controls"][parent_key]
        assert sub["uuidAction"] == sub_control_identity(parent["uuidAction"], sub_key)
    index = all_controls(house)
    parents = {key for key, _ in entries_of(house) if "/" not in key}
    controller = control_named(house, "Demo Scene Controller")
    assert len(index) == len(parents) + len(nested_entries(house))
    assert index[f"{controller['uuidAction']}/AI2"]["name"] == "Demo Circuit Two", (
        "the flat sibling key must not displace the nested entry (nested first)"
    )
    assert f"{controller['uuidAction']}/masterValue" in index, "the flat masterValue sibling joined"
    assert f"{controller['uuidAction']}/AI2" in index, "the completed bare key must be an index key"
    assert "AI2" not in index, "bare key must complete to <parent>/AI2"


def test_room_and_category_references_resolve(house: dict[str, Any]) -> None:
    """A control's ``room``/``cat`` are uuids of sections that exist [SR-4.1]."""
    for key, entry in entries_of(house):
        for field, section in (("room", house["rooms"]), ("cat", house["cats"])):
            value = entry.get(field)
            if value is not None:
                assert value in section, f"{key} points {field}={value} at nothing"
    assert any("room" not in entry for _, entry in entries_of(house)), (
        "every control has a room; nothing tests the missing case"
    )


def test_states_map_names_to_uuids_only(house: dict[str, Any]) -> None:
    """Every ``states`` value is a uuid — the structure file carries no values [SR-1.1]."""
    entries = entries_of(house) + [(sub["uuidAction"], sub) for _, _, sub in nested_entries(house)]
    for key, entry in entries:
        for state, value in states_of(entry).items():
            assert OBJECT_ID_RE.fullmatch(value), f"{key}.{state} is not a bare uuid: {value!r}"


# --------------------------------------------------------------- §5 and §6/§7


def test_every_format_string_is_pinned_by_the_spec(house: dict[str, Any]) -> None:
    """No format appears in the house that §5 or a vector does not pin [SR-5.1, SR-5.2]."""
    pinned, literals = vector_formats()
    vocabulary = pinned | literals
    used = formats_in(house)
    assert used, "the house carries no display format at all"
    unknown = sorted(used - vocabulary)
    assert not unknown, f"formats not in the spec vocabulary: {unknown}"


def test_house_formats_reach_the_render_and_parse_vectors(house: dict[str, Any]) -> None:
    """Most house formats are exercised by a vector case, not just named in prose."""
    pinned, _ = vector_formats()
    used = formats_in(house)
    hit = sorted(used & pinned)
    assert len(hit) >= 5, f"only {hit} of {sorted(used)} formats are pinned by a vector case"


def test_restriction_bitmaps_cover_both_connection_sides(house: dict[str, Any]) -> None:
    """Bits 0/1 are the internal pair, 4/5 the external pair [SR-6.1, SR-6.4]."""
    values = sorted({entry["restrictions"] for _, entry in entries_of(house) if "restrictions" in entry})
    assert values, "no control carries a restriction"
    for value in values:
        assert value >> 6 == 0, f"{value} sets bits outside the documented map"
        assert value & 0b1100 == 0, f"{value} sets a reserved bit [SR-6.1 bits 2-3]"
    internal = [v for v in values if v & 0b11]
    external = [v for v in values if v & 0b110000]
    assert internal, "no control is restricted for a local connection"
    assert external, "no control is restricted for an external connection"
    assert any(v & 0b100000 and not v & 0b10 for v in values), (
        "no control is read-only externally but writable locally [SR-6.4]"
    )


def test_lock_capable_controls_carry_the_lock_flag_and_state(house: dict[str, Any]) -> None:
    """``jLockable`` in details decides capability; the state is ``jLocked`` [SR-6.2, SR-6.3]."""
    lockable = [entry for _, entry in entries_of(house) if "jLockable" in (entry.get("details") or {})]
    assert lockable, "no control carries the lock-capability flag"
    for entry in lockable:
        assert isinstance(entry["details"]["jLockable"], bool)
        assert "jLocked" in states_of(entry) or not entry["details"]["jLockable"]


def test_credential_states_are_uuids_only(house: dict[str, Any]) -> None:
    """The NFC reader is the credential carrier; the house keeps uuids, never values [SR-7.1, AGENTS rule 2]."""
    reader = control_named(house, "Demo Door Reader")
    assert set(states_of(reader)) >= CREDENTIAL_STATES
    for state in CREDENTIAL_STATES:
        assert OBJECT_ID_RE.fullmatch(states_of(reader)[state])


def test_secured_controls_are_flagged_without_payload(house: dict[str, Any]) -> None:
    """``isSecured`` and the ``securedDetails`` flag are booleans [D v17 p. 15, controls/intercom.md]."""
    secured = [entry for _, entry in entries_of(house) if entry["isSecured"]]
    assert secured, "no secured control in the house"
    for entry in secured:
        assert entry.get("securedDetails") is True


# ------------------------------------------------------- the builder as a spec


def build_bulk_house(controls: int, states: int = 10) -> dict[str, Any]:
    """Compose ``controls`` controls of ``states`` states each with the builder."""
    section = {
        new_object_id(f"control/Bulk {index:05d}"): make_control(
            "InfoOnlyAnalog",
            name=f"Bulk {index:05d}",
            states=tuple(f"state {slot}" for slot in range(states)),
            details={"format": "%.1f°"},
        )
        for index in range(controls)
    }
    return {"controls": section}


def test_house_builder_scales_to_the_large_house_baseline() -> None:
    """The structure layer's performance baseline needs ≥ 5,000 states [structure.md Improvements 4]."""
    big = build_bulk_house(600)
    total = sum(len(states_of(entry)) for entry in big["controls"].values())
    assert total >= 5000
    ids = [uuid for entry in big["controls"].values() for uuid in states_of(entry).values()]
    assert len(set(ids)) == len(ids), "two bulk states collided — the id derivation is not unique"


def test_building_the_large_house_is_measurable(benchmark: Any) -> None:
    """A pytest-benchmark baseline for composing the large house (structure.md Improvements 4)."""
    result = benchmark(lambda: build_bulk_house(600))
    assert len(result["controls"]) == 600


def test_loader_returns_an_independent_document() -> None:
    """Two loads never share a mutable document [the loader's own contract]."""
    first = load_synthetic_house()
    second = load_synthetic_house()
    assert first is not second, "the loader handed out one object twice"
    assert first["controls"] is not second["controls"], "the loader shared the controls section"
    key = next(iter(first["controls"]))
    first["controls"][key]["name"] = "Mutated by this test"
    fresh = load_synthetic_house()
    assert fresh["controls"][key]["name"] != "Mutated by this test", "a write leaked into the next load"
    assert SYNTHETIC_HOUSE.is_file()


# --------------------------------------------------------------- properties


LABEL = st.text(alphabet=st.characters(max_codepoint=0x2FFF), max_size=48)
TYPE_NAME = st.text(alphabet=st.characters(max_codepoint=0x2FFF), max_size=24)


@given(label=LABEL)
def test_object_ids_always_take_the_device_shape(label: str) -> None:
    """Whatever the label, the id is 35 lowercase hex characters ``8-4-4-16`` [SR-4.3]."""
    candidate = new_object_id(label)
    assert OBJECT_ID_RE.fullmatch(candidate)
    assert len(candidate) == 35
    assert new_object_id(label) == candidate, "the same label must yield the same id"


@given(loxone_type=TYPE_NAME, name=LABEL, restrictions=st.integers(0, 63), rating=st.one_of(st.none(), st.integers()))
def test_builder_always_writes_the_mandatory_members(
    loxone_type: str, name: str, restrictions: int, rating: int | None
) -> None:
    """The builder emits the mandatory members and nothing invented [SR-4.1]."""
    entry = make_control(loxone_type, name=name, restrictions=restrictions, default_rating=rating, states=("a", "b"))
    expected = set(MANDATORY_CONTROL_FIELDS) - ({"defaultRating"} if rating is None else set())
    assert set(entry) == expected | {"states", "restrictions"}
    assert entry["type"] == loxone_type
    assert OBJECT_ID_RE.fullmatch(entry["uuidAction"])
    assert set(entry["states"]) == {"a", "b"}


@given(details=st.dictionaries(st.text(max_size=8), st.integers(), max_size=3))
def test_builder_never_aliases_the_callers_payloads(details: dict[str, int]) -> None:
    """The entry owns its ``details``: a later write to the caller's dict is not visible [SR-1.5]."""
    entry = make_control("Meter", name="Property Meter", details=details)
    details["late"] = 1
    assert "late" not in entry["details"]


@given(parent=LABEL, key=LABEL)
def test_sub_control_identity_rules(parent: str, key: str) -> None:
    """A slashed key is verbatim; a bare key is completed to ``<parent>/<key>`` [SR-4.5]."""
    identity = sub_control_identity(parent, key)
    if "/" in key:
        assert identity == key
    else:
        assert identity == f"{parent}/{key}"
        assert sub_control_identity(f"{parent}x", key) != identity, "two parents must not share one identity"


@st.composite
def small_house(draw: st.DrawFn, /) -> dict[str, Any]:
    """A house with one parent, a mix of nested key forms, and optional flat keys."""
    parent_name = draw(st.text(alphabet="abcdefghij0123456789 ", max_size=10))
    parent = make_control("Switch", name=f"prop {parent_name}", states=("active",))
    section: dict[str, Any] = {parent["uuidAction"]: parent}
    suffixes = draw(st.lists(st.text(alphabet="ABC/12", max_size=6), max_size=4, unique=True))
    nested: dict[str, Any] = {}
    for index, suffix in enumerate(suffixes):
        name = f"prop sub {index} {parent_name}"
        entry = make_control("Switch", name=name, states=("active",))
        nested[suffix] = entry
        if "/" in suffix:
            entry["uuidAction"] = suffix
        else:
            entry["uuidAction"] = f"{parent['uuidAction']}/{suffix}"
    if draw(st.booleans()):
        parent["subControls"] = nested
    if draw(st.booleans()):
        # A flat sibling of this parent; it may or may not duplicate a nested
        # identity, and both branches are defined by SR-4.5.
        flat_suffix = draw(st.text(alphabet="AB12", min_size=1, max_size=4))
        section[f"{parent['uuidAction']}/{flat_suffix}"] = make_control(
            "Switch", name=f"prop flat {parent_name}", states=("active",)
        )
    if draw(st.booleans()):
        section[f"{new_object_id('control/Absent Parent')}/AI9"] = make_control(
            "Switch", name="prop orphan", states=("active",)
        )
    return {"controls": section}


@given(house=small_house())
def test_all_controls_keeps_every_identity_and_prefers_nested(house: dict[str, Any]) -> None:
    """No entry vanishes; nested beats flat; an orphan flat key stays top-level [SR-4.5]."""
    index = all_controls(house)
    section = house["controls"]
    parents = {key: entry for key, entry in section.items() if "/" not in key}
    nested_identities: set[str] = set()
    for key, entry in parents.items():
        assert index[key] is entry, "a parent disappeared from the all-controls index"
        for suffix, sub in (entry.get("subControls") or {}).items():
            identity = sub_control_identity(entry["uuidAction"], suffix)
            nested_identities.add(identity)
            assert index[identity] is sub, f"{identity} is missing"
    for key, entry in section.items():
        if "/" not in key:
            continue
        parent_key = key.rsplit("/", 1)[0]
        if parent_key not in parents or key not in nested_identities:
            assert index[key] is entry, f"{key} vanished from the all-controls index [SR-4.5]"
        else:
            assert index[key] is not entry, "a flat sibling must not displace the nested entry"
