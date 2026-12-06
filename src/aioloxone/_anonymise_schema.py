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

#: The documented state words per control type: the back-quoted wire words of
#: each type's section of ``docs/spec/controls/*.md``, read by
#: ``tests/anonymise_spec_states.py`` and pinned to the spec by
#: ``tests/test_anonymise_schema.py`` (regenerate both together). ``jLocked``
#: (SR-6.3) is added for every type in :func:`documented_states`, not here.
CONTROL_STATES: Final[dict[str, frozenset[str]]] = {
    "AcControl": frozenset(
        {
            "airflow",
            "airflows",
            "cancelpause",
            "connectedInputs",
            "connectedParameters",
            "defaultFan",
            "externalControlled",
            "fan",
            "fanspeed",
            "fanspeeds",
            "maxTemp",
            "minTemp",
            "mode",
            "modes",
            "off",
            "on",
            "operatingmodes",
            "pauseReason",
            "pauseTime",
            "pauseUntil",
            "setmodename",
            "setsilentmode",
            "settings",
            "silentMode",
            "status",
            "targetTemperature",
            "temperature",
            "toggle",
            "type",
            "ventMode",
        }
    ),
    "Alarm": frozenset(
        {
            "alert",
            "armed",
            "armedAt",
            "delayedon",
            "disabledMove",
            "disarmed",
            "isSecured",
            "level",
            "nextLevel",
            "nextLevelAt",
            "off",
            "on",
            "presenceConnected",
            "quit",
            "startTime",
        }
    ),
    "AudioZoneV2": frozenset(
        {
            "alarmVolume",
            "available",
            "bellVolume",
            "bluetooth",
            "buzzerVolume",
            "clientState",
            "clientType",
            "defaultVolume",
            "groupName",
            "groupObjects",
            "isLocked",
            "maxVolume",
            "next",
            "pause",
            "play",
            "playState",
            "playerGroup",
            "playerid",
            "power",
            "presence",
            "presenceFrom",
            "presenceTo",
            "prev",
            "resetbluetoothpairings",
            "server",
            "serverState",
            "speakerConfig",
            "ttsVolume",
            "validOutputs",
            "volDown",
            "volUp",
            "volume",
            "volumeModes",
            "volumeStep",
        }
    ),
    "CentralAlarm": frozenset({"delayedon", "off", "on", "quit"}),
    "CentralGate": frozenset({}),
    "CentralJalousie": frozenset({}),
    "CentralLightController": frozenset({"setMoods"}),
    "CentralWindow": frozenset({}),
    "ClimateController": frozenset({"modeend", "resetMaintenance", "serviceMode", "until"}),
    "ClimateControllerUS": frozenset({"modeend", "resetMaintenance", "serviceMode", "until"}),
    "ColorPickerV2": frozenset(
        {
            "activeScene",
            "color",
            "colors",
            "daylight",
            "daylighttype",
            "interval",
            "maxKelvin",
            "minKelvin",
            "mode",
            "on",
            "sequence",
            "sequenceColorIdx",
            "setFav",
            "setFavSequence",
            "setSequence",
            "type",
            "v",
        }
    ),
    "Daytimer": frozenset(
        {
            "from",
            "mode",
            "modeList",
            "modeslist",
            "modeslistc",
            "needsActivation",
            "pulse",
            "setc",
            "stopOverride",
            "to",
        }
    ),
    "Dimmer": frozenset({"max", "min", "off", "on", "position", "step"}),
    "EnergyFlowMonitor": frozenset(
        {
            "actual",
            "actualEfmState",
            "actualFormat",
            "ctrlUuid",
            "getNodeValue",
            "icon",
            "nodeType",
            "nodes",
            "rest",
            "restIcon",
            "restName",
            "storageFormat",
            "title",
            "total",
            "totalFormat",
            "totalNeg",
            "uuid",
        }
    ),
    "EnergyManager": frozenset(
        {
            "activatedManually",
            "active",
            "activeDueToDailyRuntime",
            "activeUntil",
            "deactivatedManually",
            "hasActual",
            "icon",
            "id",
            "loads",
            "minOnTime",
            "minimumActiveUntil",
            "name",
            "ppwr",
            "prio",
            "pwr",
            "uuid",
        }
    ),
    "EnergyManager2": frozenset(
        {
            "activatedManually",
            "active",
            "activeDueToDailyRuntime",
            "activeUntil",
            "deactivatedManually",
            "hasActual",
            "icon",
            "id",
            "loads",
            "minOnTime",
            "minimumActiveUntil",
            "name",
            "ppwr",
            "prio",
            "pwr",
            "uuid",
        }
    ),
    "Gate": frozenset(
        {
            "active",
            "close",
            "forceClose",
            "forceOpen",
            "getState",
            "moveToPosition",
            "open",
            "position",
            "preventClose",
            "preventOpen",
            "stop",
        }
    ),
    "IRCDaytimer": frozenset(
        {
            "from",
            "mode",
            "modeList",
            "modeslist",
            "modeslistc",
            "needsActivation",
            "pulse",
            "setc",
            "stopOverride",
            "to",
        }
    ),
    "IRCV2Daytimer": frozenset(
        {
            "from",
            "mode",
            "modeList",
            "modeslist",
            "modeslistc",
            "needsActivation",
            "pulse",
            "setc",
            "stopOverride",
            "to",
        }
    ),
    "IRoomController": frozenset(
        {
            "auto",
            "cool",
            "currCoolTempIx",
            "currHeatTempIx",
            "error",
            "heat",
            "isAbsolute",
            "manualMode",
            "mode",
            "openWindow",
            "override",
            "overrideTotal",
            "restrictedToMode",
            "serviceMode",
            "stop",
            "stoptimer",
            "tempActual",
            "tempTarget",
            "temperatures",
        }
    ),
    "IRoomControllerV2": frozenset(
        {
            "absentMaxOffset",
            "absentMinOffset",
            "activatePresenceSchedule",
            "activeMode",
            "auto",
            "capabilities",
            "co2",
            "co2Target",
            "comfortTemperature",
            "comfortTemperatureCool",
            "comfortTemperatureOffset",
            "comfortTolerance",
            "cool",
            "currentMode",
            "end",
            "fan",
            "frostProtectTemperature",
            "heat",
            "heatProtectTemperature",
            "humidityActual",
            "isTimer",
            "level",
            "off",
            "openWindow",
            "operatingMode",
            "overrideEntries",
            "overrideReason",
            "prepareState",
            "setecoplusmaxtemperature",
            "setecoplusmintemperature",
            "severity",
            "shadingCoolTemp",
            "shadingHeatTemp",
            "source",
            "start",
            "startmodetimer",
            "stopOverride",
            "temp",
            "tempActual",
            "tempTarget",
            "until",
            "ventMode",
        }
    ),
    "InfoOnlyAnalog": frozenset({"active", "format", "iconAndColor", "text", "textAndIcon", "value"}),
    "InfoOnlyDigital": frozenset({"active", "format", "iconAndColor", "text", "textAndIcon", "value"}),
    "InfoOnlyText": frozenset({"active", "format", "iconAndColor", "text", "textAndIcon", "value"}),
    "Intercom": frozenset(
        {
            "address",
            "alertImage",
            "answer",
            "answers",
            "audioInfo",
            "bell",
            "cloudDNS",
            "details",
            "deviceState",
            "getnumberbellimages",
            "host",
            "isSecured",
            "lastBellEvents",
            "lastBellTimestamp",
            "muted",
            "on",
            "pass",
            "pulse",
            "remoteConnect",
            "securedDetails",
            "streamUrl",
            "type",
            "unknown",
            "user",
            "videoInfo",
        }
    ),
    "IntercomV2": frozenset(
        {
            "address",
            "alertImage",
            "answer",
            "answers",
            "audioInfo",
            "bell",
            "cloudDNS",
            "details",
            "deviceState",
            "getnumberbellimages",
            "host",
            "isSecured",
            "lastBellEvents",
            "lastBellTimestamp",
            "muted",
            "on",
            "pass",
            "pulse",
            "remoteConnect",
            "securedDetails",
            "streamUrl",
            "type",
            "unknown",
            "user",
            "videoInfo",
        }
    ),
    "Irrigation": frozenset(
        {
            "currentZone",
            "details",
            "duration",
            "expectedPrecipitation",
            "id",
            "isSecured",
            "maxExpectedPrecipitation",
            "name",
            "rainActive",
            "rainTime",
            "select",
            "setByLogic",
            "setDuration",
            "setDurations",
            "start",
            "startForce",
            "stop",
            "zones",
        }
    ),
    "Jalousie": frozenset(
        {
            "adjustingEndPos",
            "animation",
            "auto",
            "autoActive",
            "autoAllowed",
            "autoInfoText",
            "autoState",
            "current",
            "deviceState",
            "down",
            "endPosAdjustment",
            "infoText",
            "locked",
            "manualLamelle",
            "mode",
            "position",
            "safetyActive",
            "setAdjustingEndPos",
            "shade",
            "shadePosition",
            "stop",
            "targetPosition",
            "targetPositionLamelle",
            "up",
        }
    ),
    "LightControllerV2": frozenset(
        {
            "active",
            "activeMoods",
            "addMood",
            "additionalMoods",
            "circuitNames",
            "color",
            "daylightConfig",
            "delete",
            "favoriteMoods",
            "from",
            "id",
            "learn",
            "masterColor",
            "masterValue",
            "minus",
            "mode",
            "moodList",
            "name",
            "on",
            "plus",
            "position",
            "presence",
            "removeMood",
            "setcircuitnames",
            "setdaylightconfig",
            "setmoodid",
            "shortName",
            "static",
            "t5",
            "type",
            "until",
            "used",
        }
    ),
    "LightsceneRGB": frozenset({"activeScene", "blue", "color", "green", "off", "on", "red"}),
    "LoadManager": frozenset(
        {
            "availablePower",
            "currentPower",
            "hasStatus",
            "loads",
            "lockedLoads",
            "maxPower",
            "maxPowerExceeded",
            "maxTp",
            "mode",
            "peakOverloadPower",
            "statusLoads",
        }
    ),
    "Meter": frozenset(
        {
            "actual",
            "actualFormat",
            "bidirectional",
            "storage",
            "storageFormat",
            "total",
            "totalFormat",
            "totalFormatNeg",
            "totalNeg",
            "unidirectional",
        }
    ),
    "NfcCodeTouch": frozenset(
        {
            "codeDate",
            "codes",
            "description",
            "deviceState",
            "events",
            "history",
            "historyDate",
            "keyPadAuthType",
            "lastcode",
            "lastid",
            "lasttag",
            "nfcLearnResult",
            "output",
            "ts",
            "type",
            "user",
        }
    ),
    "PVProductionForecast": frozenset(
        {
            "after",
            "cycleFrom",
            "cycleUntil",
            "dayAfter",
            "errorInfo",
            "getForecasts",
            "hasPeriodAutomation",
            "hasReadyAutomation",
            "hasTodayAutomation",
            "hasTomorrowAutomation",
            "inputperiod",
            "maxPower",
            "period",
            "periodByLogic",
            "periodValue",
            "ready",
            "t",
            "timestamp",
            "today",
            "tomorrow",
            "v",
        }
    ),
    "PoolDaytimer": frozenset(
        {
            "from",
            "mode",
            "modeList",
            "modeslist",
            "modeslistc",
            "needsActivation",
            "pulse",
            "setc",
            "stopOverride",
            "to",
        }
    ),
    "PowerUnit": frozenset(
        {"batteryStateOfCharge", "deviceInfo", "fuse", "meterRefs", "outputPower", "supplyMode", "supplyTimeRemaining"}
    ),
    "PresenceDetector": frozenset(
        {"active", "activeSince", "infoText", "locked", "maxEntries", "parameterConnections", "time"}
    ),
    "Pushbutton": frozenset({"active", "off", "on", "pulse", "type"}),
    "Radio": frozenset({"activeOutput", "allOff", "next", "outputs", "prev", "reset"}),
    "Slider": frozenset({"error", "format", "increaseOnly", "max", "min", "reset", "step", "value"}),
    "SmokeAlarm": frozenset(
        {
            "acousticAlarm",
            "alarmCause",
            "areAlarmSignalsOff",
            "confirm",
            "level",
            "mute",
            "startDrill",
            "testAlarm",
            "timeServiceMode",
        }
    ),
    "SpotPriceOptimizer": frozenset(
        {
            "active",
            "current",
            "cycleFrom",
            "cycleUntil",
            "demand",
            "demandByLogic",
            "e",
            "forecastsTimestamp",
            "getForecasts",
            "hasAutomation",
            "manualMax",
            "minRuntime",
            "minRuntimeByLogic",
            "period",
            "periodByLogic",
            "s",
        }
    ),
    "Switch": frozenset({"active", "lockedOn", "off", "on"}),
    "TextInput": frozenset({"maxLength", "retain", "text", "tts"}),
    "TextState": frozenset({"active", "format", "iconAndColor", "text", "textAndIcon", "value"}),
    "TimedSwitch": frozenset(
        {"active", "deactivationDelay", "deactivationDelayTotal", "isStairwayLs", "off", "on", "pulse"}
    ),
    "Tracker": frozenset({"entries", "maxEntries"}),
    "UpDownAnalog": frozenset({"error", "format", "max", "min", "step", "value"}),
    "UpDownDigital": frozenset({"error", "format", "max", "min", "step", "value"}),
    "ValueSelector": frozenset({"error", "format", "increaseOnly", "max", "min", "reset", "step", "value"}),
    "Ventilation": frozenset(
        {
            "ackFilterChange",
            "activeTimerProfile",
            "airQualityIndoor",
            "airQualityMax",
            "cmd",
            "controlInfo",
            "defaultMode",
            "frostTemp",
            "hasAirQuality",
            "hasHeatExchanger",
            "hasHumidityMax",
            "hasIndorHumidity",
            "hasPresence",
            "heatExchanger",
            "humidityIndoor",
            "humidityMax",
            "interval",
            "mode",
            "modeId",
            "modes",
            "overwriteUntil",
            "presence",
            "setMode",
            "setTimer",
            "speed",
            "stoppedBy",
            "temperatureSupport",
            "timerProfiles",
            "type",
            "ventReason",
        }
    ),
    "Wallbox2": frozenset(
        {
            "active",
            "actual",
            "connected",
            "connectedInputs",
            "enabled",
            "extAuthority",
            "limit",
            "limitedBy",
            "loadshed",
            "manager",
            "max",
            "min",
            "mode",
            "modeUnplug",
            "modes",
            "ocpp",
            "phaseSwitching",
            "price",
            "pricePerHour",
            "pricePerkWh",
            "priority",
            "session",
            "total",
        }
    ),
    "WallboxManager": frozenset(
        {
            "active",
            "actual",
            "connected",
            "connectedInputs",
            "enabled",
            "extAuthority",
            "limit",
            "limitedBy",
            "loadshed",
            "manager",
            "max",
            "min",
            "mode",
            "modeUnplug",
            "modes",
            "ocpp",
            "phaseSwitching",
            "price",
            "pricePerHour",
            "pricePerkWh",
            "priority",
            "session",
            "total",
        }
    ),
    "Window": frozenset(
        {
            "direction",
            "fullclose",
            "fullopen",
            "lockedReason",
            "position",
            "slightlyOpen",
            "stop",
            "targetPosition",
            "type",
        }
    ),
    "WindowMonitor": frozenset(
        {"numClosed", "numLocked", "numOffline", "numOpen", "numTilted", "numUnlocked", "windowStates", "windows"}
    ),
}
#: Every documented state word of any control type: a kept sub-control suffix (``masterValue``).
EVERY_CONTROL_STATE: Final[frozenset[str]] = frozenset().union(*CONTROL_STATES.values()) | {LOCK_STATE}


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
