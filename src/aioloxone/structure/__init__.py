"""Typed structure-file model (``LoxAPP3.json``): parse once, no I/O.

Public surface (WP-A.8; per-type semantics arrive with A.9-A.12):

* :func:`parse_structure` — the single pure parse step.
* :class:`Structure` and the frozen dataclasses of ``model`` — the one
  structure type the contract names (``Snapshot.structure``,
  ``MiniserverSession.structure``) and serialises via ``to_jsonable()``.
* ``locks`` — restriction bits, ``jLocked`` decoding, ``is_writable``.
* ``units`` — format/unit parsing and the temperature-unit decision.
* ``index`` — the one uuid index and the credential-state rule (PS-27).
* ``diff`` — structure diff for the reload path and dynamic devices.
* ``firmware`` — version normalisation and the supported floor.
"""

from .diff import StructureDiff, diff
from .firmware import (
    LOXONE_EPOCH_SECONDS,
    MINIMUM_SUPPORTED_FIRMWARE,
    loxone_timestamp,
    meets_minimum_firmware,
    parse_firmware_version,
    software_version_string,
    unix_timestamp,
)
from .index import (
    CREDENTIAL_STATE_RULES,
    REDACTION,
    CommandTarget,
    StructureIndex,
    build_index,
    leading_loxone_id,
    structure_ids,
)
from .locks import UNLOCKED, LockSource, LockState, Restrictions, is_writable, parse_lock
from .model import (
    Category,
    Control,
    CurrentUser,
    GlobalStates,
    JsonObject,
    JsonValue,
    MessageCenterEntry,
    MiniserverType,
    MsInfo,
    Room,
    StatisticInfo,
    StatisticOutput,
    Structure,
    SunTimes,
    WeatherServerInfo,
)
from .parse import check_and_decode_if_needed, clean_up_control, parse_structure
from .units import FormatInfo, TemperatureUnit, clean_unit, parse_format, render_value, temperature_unit

__all__ = [
    "CREDENTIAL_STATE_RULES",
    "LOXONE_EPOCH_SECONDS",
    "MINIMUM_SUPPORTED_FIRMWARE",
    "REDACTION",
    "UNLOCKED",
    "Category",
    "CommandTarget",
    "Control",
    "CurrentUser",
    "FormatInfo",
    "GlobalStates",
    "JsonObject",
    "JsonValue",
    "LockSource",
    "LockState",
    "MessageCenterEntry",
    "MiniserverType",
    "MsInfo",
    "Restrictions",
    "Room",
    "StatisticInfo",
    "StatisticOutput",
    "Structure",
    "StructureDiff",
    "StructureIndex",
    "SunTimes",
    "TemperatureUnit",
    "WeatherServerInfo",
    "build_index",
    "check_and_decode_if_needed",
    "clean_unit",
    "clean_up_control",
    "diff",
    "is_writable",
    "leading_loxone_id",
    "loxone_timestamp",
    "meets_minimum_firmware",
    "parse_firmware_version",
    "parse_format",
    "parse_lock",
    "parse_structure",
    "render_value",
    "software_version_string",
    "structure_ids",
    "temperature_unit",
    "unix_timestamp",
]
