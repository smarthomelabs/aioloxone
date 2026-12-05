"""The weather section of a structure file and the weather table streams.

Behaviour source: ``docs/spec/controls/weather.md`` with the shared conventions of
``docs/spec/controls/README.md``.  Wire facts: Loxone *Structure File* v17
§weatherServer (388-420) for the section, and the observed identifier-7 table shape
owned by ``docs/spec/protocol.md`` §5 for the values.

This family is **not** a control type — nothing here registers in the area registry
[snapshot: no ``TYPES``].  Weather values do not arrive as ordinary per-uuid state
pushes but as an identifier-7 *table* on two stream uuids, ``actual`` (the situation
right now) and ``forecast`` (the next 96 hours) [D §weatherServer 397-404 + O].  The
section exists **only** when a (cloud) weather service is configured [D 389], so
"no weatherServer section" is a normal configuration: every accessor tolerates its
absence and answers *no information* rather than an empty-but-broken view
[vector ``ctl-we-004``].

The `weatherStation` hardware blocks are not part of this family and deliver no
values here; a project may feed the section from the cloud or from a station and the
decoding above is identical either way [D].
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import IntEnum
from typing import TYPE_CHECKING, Final

from aioloxone._reading import instant_number
from aioloxone._reading import non_empty_text as _optional_text
from aioloxone._reading import text_or_empty as _text
from aioloxone.protocol.tables import WeatherEntry, WeatherTableEntry, weather_entry_time

from .energy import _decode_records, _RecordField

# The one record decoder of this layer lives in :mod:`aioloxone.controls.energy` — the
# spec's home for a cross-family helper is ``controls/_shared.py``, which is not this
# lane's file to edit [controls/README.md §Registration].

if TYPE_CHECKING:
    from datetime import datetime

    from aioloxone.structure.model import WeatherServerInfo

__all__ = [
    # addition this rebuild adds on top of the snapshot, named by the spec:
    "STREAM_NAMES",
    "ForecastEntry",
    "WeatherCondition",
    "WeatherField",
    "WeatherServer",
    "WeatherSnapshot",
    "decode_weather_table",
]

#: The two documented weather stream names [D §weatherServer 397-404].  A missing
#: weather section is *no subscription*, which is a different fact from an empty
#: table and from a decoded 0 [weather.md §Improvements].
STREAM_NAMES: Final[tuple[str, ...]] = ("actual", "forecast")

#: Ids the device list marks "not in use"; they decode as unknown like any id
#: outside the table [O LC-A.12-8 gap].
_NOT_IN_USE: Final[frozenset[int]] = frozenset({8, 9})


class WeatherCondition(IntEnum):
    """The condition ids a Miniserver weather entry can carry.

    The entry's ``weatherType`` is a numeric **id**, never text [D], and the ids are
    the wire fact: they come from the device's own ``weatherTypeTexts`` list
    [O — firmware-17 device list, **LC-A.12-8**].  The member names spell the device
    English wording; ids 8 and 9 are documented "not in use", and every id outside
    this table decodes as :attr:`UNKNOWN` rather than a guess for a future firmware
    [S; vectors ``ctl-we-001``/``ctl-we-002``].

    The public Loxone knowledge base words ids 4-7 differently.  On that conflict the
    **device text wins**, because it is what this Miniserver means; **LC-A.12-8** asks
    for the read-only ``weatherTypeTexts`` dump that settles it — and a rename can
    never move an id [weather.md §Condition decoding].
    """

    UNKNOWN = 0
    """Fallback for any id outside the table.

    Ids 8 and 9, documented "not in use", decode here too
    [S; weather.md §Condition decoding].
    """
    CLEAR_SKY = 1
    """Device text ``Clear Sky`` [O — LC-A.12-8]."""
    CLEAR = 2
    """Device text ``Clear`` [O — LC-A.12-8]."""
    PARTLY_CLOUDY = 3
    """Device text ``Partly Cloudy`` [O — LC-A.12-8]."""
    HEAVY_CLOUD_COVER = 4
    """Device text ``Heavy Cloud Cover``.

    The public knowledge base words this id differently; the device wins
    [O — LC-A.12-8].
    """
    CLOUDY = 5
    """Device text ``Cloudy`` [O — LC-A.12-8]."""
    FOG = 6
    """Device text ``Fog`` [O — LC-A.12-8]."""
    OVERCAST = 7
    """Device text ``Overcast``; same wording-conflict note as id 4 [O — LC-A.12-8]."""
    LIGHT_RAIN = 10
    """Device text ``Light rain``; ids 8 and 9 are documented "not in use" [O — LC-A.12-8]."""
    RAIN = 11
    """Device text ``Rain`` [O — LC-A.12-8]."""
    HEAVY_RAIN = 12
    """Device text ``Heavy rain`` [O — LC-A.12-8]."""
    DRIZZLE = 13
    """Device text ``Drizzle`` [O — LC-A.12-8]."""
    SLEET = 14
    """Device text ``Sleet`` [O — LC-A.12-8]."""
    HEAVY_FREEZING_RAIN = 15
    """Device text ``heavy freezing rain``, wording carried by the member name [O — LC-A.12-8]."""
    LIGHT_SHOWER = 16
    """Device text ``light shower``, wording carried by the member name [O — LC-A.12-8]."""
    HEAVY_RAIN_SHOWERS = 17
    """Device text ``heavy rain showers``, wording carried by the member name [O — LC-A.12-8]."""
    THUNDERSTORMS = 18
    """Device text ``Thunderstorms``, verbatim in a field fixture [O — LC-A.12-8]."""
    STRONG_THUNDERSTORMS = 19
    """Device text ``strong thunderstorms``, wording carried by the member name [O — LC-A.12-8]."""
    LIGHT_SNOW = 20
    """Device text ``light snow``, wording carried by the member name [O — LC-A.12-8]."""
    SNOW = 21
    """Device text ``snow``, wording carried by the member name [O — LC-A.12-8]."""
    HEAVY_SNOW = 22
    """Device text ``heavy snow``, wording carried by the member name [O — LC-A.12-8]."""
    LIGHT_SNOW_SHOWERS = 23
    """Device text ``light snow showers``, wording carried by the member name [O — LC-A.12-8]."""
    HEAVY_SNOW_SHOWERS = 24
    """Device text ``heavy snow showers``, wording carried by the member name [O — LC-A.12-8]."""
    LIGHT_SLEET = 25
    """Device text ``light sleet``, wording carried by the member name [O — LC-A.12-8]."""
    SLEET_WET = 26
    """Device text ``sleet, wet`` — the one wording the name cannot reconstruct.

    The comma form is [I]; the display text is device-delivered anyway.
    """
    HEAVY_SLEET = 27
    """Device text ``heavy sleet``, wording carried by the member name [O — LC-A.12-8]."""
    LIGHT_SLEET_SHOWERS = 28
    """Device text ``light sleet showers``, wording carried by the member name [O — LC-A.12-8]."""
    HEAVY_SLEET_SHOWERS = 29
    """Device text ``heavy sleet showers``, wording carried by the member name [O — LC-A.12-8]."""

    @classmethod
    def from_type_id(cls, type_id: object) -> WeatherCondition:
        """Return the condition a ``weatherType`` value names, or *unknown*.

        Ids 8 and 9 are the documented gap, and a boolean, a container or an
        unparsable value decodes the same way: never guess a condition
        [README §Value reading rules 1-4; S].
        """
        if isinstance(type_id, bool) or type_id is None:
            return cls.UNKNOWN
        candidate = _whole(type_id)
        if candidate is None or candidate in _NOT_IN_USE:
            return cls.UNKNOWN
        try:
            return cls(int(candidate))
        except ValueError:
            return cls.UNKNOWN


def _int_text(value: object) -> int | None:
    """Return the integer a numeric string carries, or nothing when it is not one."""
    if not isinstance(value, str):
        return None
    try:
        return int(value.strip())
    except ValueError:
        return None


def _whole(value: object) -> int | None:
    """Return the integral number a value carries.

    A numeric string counts — a state stream carries numbers as text
    [README §Value reading rule 4] — and a non-integral number names no id.
    Booleans are rejected by the only caller, which must keep them apart from 0
    and 1 [README §Value reading rule 2].
    """
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            return None
        return int(value)
    return _int_text(value)


def _flag(value: object) -> bool:
    """Read a value as a flag, keeping ``false``/``0`` as the fact that it is off.

    A numeric reading counts only when it is finite; the text spellings this
    stream uses are exactly ``"0"`` and ``"1"``; anything else reads as off
    [README §Value reading rules 2 and 3].
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip() in ("0", "1") and value.strip() == "1"
    reading = instant_number(value)
    return reading is not None and math.isfinite(float(reading)) and float(reading) != 0


def _field_id(value: object) -> int | None:
    """Return the **int** id of a field entry, or nothing when it is not one.

    The device list carries ids as integers, and a boolean is never one [D §weatherServer
    415-417 + S; README §Value reading rule 2].
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _entries_of(raw: object) -> Sequence[object]:
    """Return the items of a section list that arrives as an array **or** as an object.

    ``weatherFieldTypes`` is documented as a list of entries; a structure file also
    carries it as an object keyed per entry, and then its values are the entries
    [D §weatherServer 415-417].
    """
    if isinstance(raw, Mapping):
        return tuple(raw.values())
    if isinstance(raw, Sequence) and not isinstance(raw, str | bytes):
        return raw
    return ()


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherField:
    """One entry of ``weatherFieldTypes`` — labelling material, never a decoding input.

    A field without ``unit`` is *unknown-unit*, not unitless-by-declaration
    [weather.md §Improvements; D §weatherServer 415-417].
    """

    id: int
    name: str = ""
    analog: bool = False
    unit: str | None = None
    format: str | None = None


def _field_types(raw: object) -> tuple[WeatherField, ...]:
    """Return ``weatherFieldTypes`` as typed fields, in **id order**.

    JSON object order carries no meaning, so the consumer-visible order is sorted by id
    and an entry without an int ``id`` carries no field at all [D §weatherServer 415-417
    + S; vector ``ctl-we-003``].
    """
    return tuple(
        sorted(_decode_records(WeatherField, _entries_of(raw), _WEATHER_FIELD_FIELDS), key=lambda entry: entry.id)
    )


#: :class:`WeatherField`: model field → wire key → reader [D §weatherServer 415-417].
#: ``unit`` and ``format`` stay ``None`` when absent — a field without a unit is
#: unknown-unit, not unitless by declaration.
_WEATHER_FIELD_FIELDS: Final[tuple[_RecordField, ...]] = (
    _RecordField("id", "id", _field_id, required=True),
    _RecordField("name", "name", _text),
    _RecordField("analog", "analog", _flag),
    _RecordField("unit", "unit", _optional_text),
    _RecordField("format", "format", _optional_text),
)


def _condition_texts(raw: object) -> Mapping[int, str]:
    """Return ``weatherTypeTexts`` as condition id → project-language text [D 412-414].

    Keys are decimal-integer strings; anything that is not an integer key or a text
    value is skipped [D §weatherServer 412-414 + structure.md SR-3.6].
    """
    if not isinstance(raw, Mapping):
        return {}
    return {
        condition: text
        for key, text in raw.items()
        if (condition := _type_text_id(key)) is not None and isinstance(text, str)
    }


def _type_text_id(key: str) -> int | None:
    """Return the condition id a ``weatherTypeTexts`` key spells, or nothing.

    Keys are decimal-integer strings in a parsed document [D §weatherServer 412-414 +
    structure.md SR-3.6], so a key like ``"later"`` or ``""`` simply names no id.
    """
    return _int_text(key)


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherServer:
    """The typed view of the ``weatherServer`` section of a structure file."""

    states: Mapping[str, str]
    formats: Mapping[str, str]
    fields: tuple[WeatherField, ...] = ()
    type_texts: Mapping[int, str] = field(default_factory=dict)

    @classmethod
    def from_info(cls, info: WeatherServerInfo | None) -> WeatherServer | None:
        """Return the typed view of a parsed section, or nothing when there is none.

        Absence is a normal configuration — no (cloud) weather service is configured
        — so this answers ``None`` instead of an empty view [D §weatherServer 389;
        vector ``ctl-we-004``].
        """
        if info is None:
            return None
        raw = info.raw
        return cls(
            states=info.states,
            formats=info.formats,
            fields=_field_types(raw.get("weatherFieldTypes")),
            type_texts=_condition_texts(raw.get("weatherTypeTexts")),
        )

    @property
    def actual_uuid(self) -> str | None:
        """Return the uuid of the ``actual`` stream, or nothing when it is absent."""
        return self.states.get("actual")

    @property
    def forecast_uuid(self) -> str | None:
        """Return the uuid of the ``forecast`` stream, or nothing when it is absent."""
        return self.states.get("forecast")

    def state_name(self, uuid: str) -> str | None:
        """Invert the section's stream map: the name a state uuid belongs to, or none."""
        for name, state_uuid in self.states.items():
            if state_uuid == uuid:
                return name
        return None

    def stream_of(self, uuid: str) -> str | None:
        """Return which documented stream (``actual``/``forecast``) a uuid names.

        A weather table on its own does not say which stream it came from, so this is
        how a decoded :class:`WeatherSnapshot` gets its ``kind`` [D §weatherServer
        397-404].
        """
        name = self.state_name(uuid)
        return name if name in STREAM_NAMES else None

    def condition_text(self, condition: WeatherCondition) -> str | None:
        """Return the section's project-language text for a condition, or nothing.

        Display fallback is the consumer's job [D §weatherServer 412-414].
        """
        return self.type_texts.get(int(condition))

    def field(self, field_id: int) -> WeatherField | None:
        """Return the field type with this Loxone field id, or nothing."""
        for entry in self.fields:
            if entry.id == field_id:
                return entry
        return None

    def snapshot(self, table: WeatherTableEntry) -> WeatherSnapshot:
        """Decode a weather table and label it with the stream it arrived on.

        Field types ride along so a consumer can label and unit-check values by Loxone
        field id; **no entry value depends on them** — an unknown field id still
        yields its number [D + O].
        """
        decoded = decode_weather_table(table, self.fields)
        return replace(decoded, kind=self.stream_of(decoded.uuid))


@dataclass(frozen=True, slots=True, kw_only=True)
class ForecastEntry:
    """One decoded entry of a weather table.

    The raw protocol entry stays next to the converted values so the open epoch
    question is a flip, not a rewrite [I — **LC-A.3-3** / **LC-A.12-5**].
    """

    raw: WeatherEntry

    @property
    def time(self) -> datetime:
        """Return the entry's timestamp, converted by the protocol layer's helper.

        Whether the raw int32 is Unix or Loxone-2009 based is unverified
        [I — **LC-A.3-3** / **LC-A.12-5**]; :func:`weather_entry_time` is the single
        flip, and a consumer that must not be wrong compares entries to each other
        (spacing, ordering) instead of trusting the absolute wall clock [S].
        """
        return weather_entry_time(self.raw.timestamp_raw)

    @property
    def condition(self) -> WeatherCondition:
        """Return the condition this entry's numeric ``weatherType`` names."""
        return WeatherCondition.from_type_id(self.raw.weather_type)


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherSnapshot:
    """A decoded weather table: its stream uuid, its entries and their field types."""

    uuid: str
    last_update: datetime
    entries: tuple[ForecastEntry, ...]
    fields: Mapping[int, WeatherField]
    kind: str | None = None

    @property
    def first(self) -> ForecastEntry | None:
        """Return the first entry — the current situation on the ``actual`` stream [O]."""
        return self.entries[0] if self.entries else None


def _fields_by_id(fields: Sequence[WeatherField] | Mapping[int, WeatherField]) -> Mapping[int, WeatherField]:
    """Index the field types a caller supplied by their Loxone field id."""
    if isinstance(fields, Mapping):
        return fields
    return {entry.id: entry for entry in fields}


def decode_weather_table(
    table: WeatherTableEntry,
    fields: Sequence[WeatherField] | Mapping[int, WeatherField] = (),
) -> WeatherSnapshot:
    """Map a protocol-layer weather table onto typed entries.

    The protocol layer decodes the identifier-7 table; this family names the streams,
    decodes the condition id and attaches the field types a caller knows
    [D §weatherServer + docs/spec/protocol.md §5].  ``kind`` stays ``None`` here: a
    table carries no stream name of its own, so label it with
    :meth:`WeatherServer.stream_of` when the caller knows which stream it read
    [weather.md §The model, in one paragraph].
    """
    return WeatherSnapshot(
        uuid=table.uuid,
        last_update=table.last_update,
        entries=tuple(ForecastEntry(raw=entry) for entry in table.forecasts),
        fields=_fields_by_id(fields),
    )
