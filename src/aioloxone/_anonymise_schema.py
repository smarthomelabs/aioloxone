"""The declarative schema of the structure file that the anonymiser reads (WP-P.11c).

``docs/rework/design/P.11c-anonymiser-schema.md`` is the design. Every path of
a structure document (``LoxAPP3.json``) that the structure spec describes is a
node of :data:`DOCUMENT`; every leaf names the *kind* of value it may hold. The
anonymiser keeps a path only when this tree describes it and a value only when
it has its leaf's kind; :meth:`aioloxone.anonymise.Anonymiser.self_check`
validates an output against the same tree. Nothing here judges a value by its
key label alone or by a count: the record type of a value is the node the path
leads to.

This module is data only: no I/O, no clock, no logging.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

__all__ = [
    "CATEGORY_TYPES",
    "CONTROL",
    "CONTROL_STATES",
    "DOCUMENT",
    "EVERY_CONTROL_STATE",
    "GLOBAL_STATES",
    "LOCK_STATE",
    "MESSAGE_STATES",
    "NAMED",
    "SUBCONTROL_SUFFIXES",
    "WEATHER_FORMATS",
    "WEATHER_STATES",
    "ArrayOf",
    "Either",
    "IdMap",
    "Leaf",
    "NamedMap",
    "Node",
    "Record",
    "Ref",
    "StateMap",
    "documented_states",
]


@dataclass(frozen=True, slots=True)
class Leaf:
    """A scalar position and the kind of value it may hold.

    ``kind`` is one of the kinds of the design's §2.1 table; ``label`` is the
    pseudonym kind a ``name`` leaf writes (``Room``, ``Control``, ...). A
    ``number`` leaf carries its documented shape: ``integral`` and the closed
    range ``[low, high]``. An ``enum`` leaf lists its exact ``values``.
    """

    kind: str
    label: str = "Value"
    integral: bool = True
    low: float = 0
    high: float = 0
    values: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class Record:
    """An object with a fixed set of documented fields; any other key is dropped.

    ``omitted`` names documented fields that are left out on purpose (a
    control's ``details``: camera and intercom credentials) and counted.
    ``marked_by`` names the owner in the redaction rule set
    (:data:`aioloxone.redaction.PERSONAL_FIELDS`) whose marked fields this
    record also describes, as ``personal`` leaves: the schema never keeps a
    second list of personal fields (CG-G10-6).
    """

    fields: dict[str, Node]
    omitted: frozenset[str] = frozenset()
    marked_by: str = ""


@dataclass(frozen=True, slots=True)
class IdMap:
    """An object keyed by ids of one key kind (``uuid``, ``control``, ``subcontrol``, ``decimal``)."""

    key: str
    value: Node


@dataclass(frozen=True, slots=True)
class StateMap:
    """A state name -> state uuid map; ``vocabulary`` says whose documented names are kept.

    ``control`` reads the documented states of the record's own ``type``
    (:data:`CONTROL_STATES`); ``global``, ``message`` and ``weather`` are the
    fixed sets of SR-3.3, SR-3.7 and SR-3.6.
    """

    vocabulary: str


@dataclass(frozen=True, slots=True)
class NamedMap:
    """An object whose keys are a fixed documented set, each holding ``value``."""

    keys: frozenset[str]
    value: Node


@dataclass(frozen=True, slots=True)
class ArrayOf:
    """An array of ``item``: the only place an array is kept."""

    item: Node


@dataclass(frozen=True, slots=True)
class Either:
    """One position, several documented JSON types: the first option of the value's type decides."""

    options: tuple[Node, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class Ref:
    """A named node, for the recursion of a control's ``subControls``."""

    name: str


type Node = Leaf | Record | IdMap | StateMap | NamedMap | ArrayOf | Either | Ref


def _number(low: float, high: float) -> Leaf:
    return Leaf("number", low=low, high=high)


def _name(label: str) -> Leaf:
    return Leaf("name", label=label)


_UUID: Final = Leaf("uuid")
_BOOL: Final = Leaf("bool")
#: A rating (SR-3.4, SR-3.10); the upper bound is policy.
_RATING: Final = _number(0, 10)
_FORMAT: Final = Leaf("format")

#: The documented ``globalStates`` members (SR-3.3, SR-3.10 [D]).
GLOBAL_STATES: Final[frozenset[str]] = frozenset(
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
#: The one documented member of a message-center block's states (SR-3.7 [D]).
MESSAGE_STATES: Final[frozenset[str]] = frozenset({"changed"})
#: ``weatherServer.states`` (SR-3.6 [D]).
WEATHER_STATES: Final[frozenset[str]] = frozenset({"actual", "forecast"})
#: The documented ``weatherServer.format`` quantities (SR-3.10 [D]).
WEATHER_FORMATS: Final[frozenset[str]] = frozenset(
    {"relativeHumidity", "temperature", "windSpeed", "precipitation", "barometricPressure"}
)
#: The documented semantic category types (SR-3.4 [D]).
CATEGORY_TYPES: Final[frozenset[str]] = frozenset({"lights", "indoortemperature", "shading", "media"})
#: A control's lock state, documented for every control (SR-6.3 [D]).
LOCK_STATE: Final[str] = "jLocked"

#: The documented state words per control type: the ``Wire key`` (or
#: ``States``) cells of the state tables in each type's section of
#: ``docs/spec/controls/*.md`` — never a command word, a detail field or other
#: back-quoted prose (review P.11c item 1) — read by
#: ``tests/anonymise_spec_states.py`` and pinned to the spec by
#: ``tests/test_anonymise_schema.py`` (regenerate both together). ``jLocked``
#: (SR-6.3) is added for every type in :func:`documented_states`, not here.
CONTROL_STATES: Final[dict[str, frozenset[str]]] = {
    "Alarm": frozenset({"armed", "armedAt", "disabledMove", "level", "nextLevel", "nextLevelAt", "startTime"}),
    "AudioZoneV2": frozenset(
        {
            "alarmVolume",
            "bellVolume",
            "buzzerVolume",
            "clientState",
            "defaultVolume",
            "isLocked",
            "maxVolume",
            "playState",
            "power",
            "presenceFrom",
            "presenceTo",
            "serverState",
            "ttsVolume",
            "volume",
            "volumeStep",
        }
    ),
    "ColorPickerV2": frozenset({"color", "sequence", "sequenceColorIdx"}),
    "Dimmer": frozenset({"max", "min", "position", "step"}),
    "IRoomControllerV2": frozenset(
        {
            "absentMaxOffset",
            "absentMinOffset",
            "activeMode",
            "capabilities",
            "co2",
            "co2Target",
            "comfortTemperature",
            "comfortTemperatureCool",
            "comfortTemperatureOffset",
            "comfortTolerance",
            "currentMode",
            "fan",
            "frostProtectTemperature",
            "heatProtectTemperature",
            "humidityActual",
            "openWindow",
            "operatingMode",
            "overrideEntries",
            "overrideReason",
            "prepareState",
            "shadingCoolTemp",
            "shadingHeatTemp",
            "tempActual",
            "tempTarget",
            "ventMode",
        }
    ),
    "InfoOnlyAnalog": frozenset({"value"}),
    "InfoOnlyDigital": frozenset({"active"}),
    "InfoOnlyText": frozenset({"text"}),
    "Intercom": frozenset({"bell", "lastBellEvents", "lastBellTimestamp"}),
    "IntercomV2": frozenset({"address", "answers", "bell", "deviceState", "muted"}),
    "Irrigation": frozenset(
        {"currentZone", "expectedPrecipitation", "maxExpectedPrecipitation", "rainActive", "rainTime", "zones"}
    ),
    "Jalousie": frozenset(
        {
            "adjustingEndPos",
            "autoActive",
            "autoAllowed",
            "deviceState",
            "down",
            "infoText",
            "locked",
            "mode",
            "position",
            "safetyActive",
            "shadePosition",
            "targetPosition",
            "targetPositionLamelle",
            "up",
        }
    ),
    "LightControllerV2": frozenset(
        {"activeMoods", "additionalMoods", "circuitNames", "daylightConfig", "favoriteMoods", "moodList", "presence"}
    ),
    "LightsceneRGB": frozenset({"activeScene", "blue", "color", "green", "red"}),
    "NfcCodeTouch": frozenset({"codeDate", "deviceState", "historyDate", "keyPadAuthType", "nfcLearnResult"}),
    "PVProductionForecast": frozenset(
        {"after", "cycleFrom", "cycleUntil", "inputperiod", "period", "ready", "timestamp", "today", "tomorrow"}
    ),
    "SmokeAlarm": frozenset(
        {"acousticAlarm", "alarmCause", "areAlarmSignalsOff", "level", "testAlarm", "timeServiceMode"}
    ),
    "TextState": frozenset({"iconAndColor", "textAndIcon"}),
    "Ventilation": frozenset(
        {
            "activeTimerProfile",
            "airQualityIndoor",
            "airQualityMax",
            "controlInfo",
            "frostTemp",
            "humidityIndoor",
            "humidityMax",
            "mode",
            "overwriteUntil",
            "presence",
            "speed",
            "stoppedBy",
            "temperatureSupport",
            "ventReason",
        }
    ),
}
#: The documented sub-control suffixes that are not I/O tags: the captured
#: ``masterValue`` (structure §4 [O capture shapes]) and its sibling
#: ``masterColor`` (controls/lighting.md §LightControllerV2 [D §LCV2 4080-4086]).
SUBCONTROL_SUFFIXES: Final[frozenset[str]] = frozenset({"masterValue", "masterColor"})
#: Every kept sub-control suffix word: any documented state of any control type, and :data:`SUBCONTROL_SUFFIXES`.
EVERY_CONTROL_STATE: Final[frozenset[str]] = (
    frozenset().union(*CONTROL_STATES.values()) | {LOCK_STATE} | SUBCONTROL_SUFFIXES
)


def documented_states(control_type: str) -> frozenset[str]:
    """Return the state names kept in a control of ``control_type`` (only ``jLocked`` for an undocumented type)."""
    return CONTROL_STATES.get(control_type, frozenset()) | {LOCK_STATE}


_STATISTIC: Final = Record(
    {
        "frequency": _number(0, 12),
        "outputs": ArrayOf(
            Record(
                {
                    "id": _number(0, 6),
                    "name": Leaf("text"),
                    "format": _FORMAT,
                    "uuid": _UUID,
                    "visuType": _number(0, 2),
                }
            )
        ),
    }
)

#: A control or sub-control entry (SR-3.10 ``controls``, SR-4.5, SR-5.6, SR-6.1).
CONTROL: Final = Record(
    {
        "name": _name("Control"),
        "type": Leaf("control_type"),
        "uuidAction": _UUID,
        "defaultRating": _RATING,
        "isSecured": _BOOL,
        "room": _UUID,
        "cat": _UUID,
        "states": StateMap("control"),
        "securedDetails": _BOOL,
        "statistic": _STATISTIC,
        "restrictions": _number(0, 63),
        "hasControlNotes": _BOOL,
        "subControls": IdMap("subcontrol", Ref("control")),
    },
    omitted=frozenset({"details"}),
)

_CURRENT_USER: Final = Record(
    {
        "name": _name("User"),
        "uuid": _UUID,
        "isAdmin": _BOOL,
        "changePassword": _BOOL,
        "userRights": Either((_number(0, 2**32 - 1), ArrayOf(Leaf("text")))),
    }
)

#: ``msInfo`` (SR-3.1, SR-3.10's table; ``swVersion`` [O capture]). The
#: personal fields of SR-7.5 (serial, names, addresses, coordinates, titles)
#: are described by the redaction rule set itself (``marked_by``).
_MS_INFO: Final = Record(
    {
        "tempUnit": _number(0, 9),
        "squareMeasure": Leaf("text"),
        "squareMeasureligh": Leaf("text"),
        "miniserverType": _number(0, 9),
        "sortByRating": _BOOL,
        "currentUser": _CURRENT_USER,
        "languageCode": Leaf("language"),
        "swVersion": Leaf("version"),
    },
    marked_by="ms_info",
)

#: The whole document (SR-3.10). A top-level key not listed here is dropped.
DOCUMENT: Final = Record(
    {
        "lastModified": Leaf("timestamp"),
        "LastModified": Leaf("timestamp"),
        "msInfo": _MS_INFO,
        "globalStates": StateMap("global"),
        "operatingModes": IdMap("decimal", _name("Mode")),
        "rooms": IdMap(
            "uuid",
            Record({"uuid": _UUID, "name": _name("Room"), "image": Leaf("icon"), "defaultRating": _RATING}),
        ),
        "cats": IdMap(
            "uuid",
            Record(
                {
                    "uuid": _UUID,
                    "name": _name("Category"),
                    "type": Leaf("enum", values=CATEGORY_TYPES),
                    "color": Either((Leaf("color"), _number(0, 0xFFFFFF))),
                    "colorShade": _number(0, 100),
                    "defaultRating": _RATING,
                }
            ),
        ),
        "controls": IdMap("control", CONTROL),
        "messageCenter": IdMap(
            "uuid",
            Record({"uuid": _UUID, "name": _name("Message"), "uuidAction": _UUID, "states": StateMap("message")}),
        ),
        "weatherServer": Record(
            {
                "states": StateMap("weather"),
                "format": NamedMap(WEATHER_FORMATS, _FORMAT),
                "weatherTypeTexts": IdMap("decimal", Leaf("text")),
                "weatherFieldTypes": ArrayOf(
                    Record(
                        {
                            "id": _number(0, 999),
                            "name": Leaf("weather_label"),
                            "analog": Either((_BOOL, _number(0, 1))),
                            "unit": Leaf("unit"),
                            "format": _FORMAT,
                        }
                    )
                ),
            }
        ),
    }
)

#: The named nodes a :class:`Ref` points to.
NAMED: Final[dict[str, Node]] = {"control": CONTROL}
