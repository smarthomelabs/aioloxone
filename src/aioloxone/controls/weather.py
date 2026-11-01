"""Weather: the ``weatherServer`` section and the identifier-7 tables.

 Filled by work package A.12 (prompts README §2 file ownership). Weather values arrive **only** through identifier-7
weather tables [O, R4 §2.11 — never on the plain value stream]; the binary decode is A.3's
:func:`aioloxone.protocol.tables.decode_weather_table`. This module maps the decoded entries onto the
``weatherServer`` structure section [aioloxone.structure.WeatherServerInfo, whose docstring hands
``weatherFieldTypes``/``weatherTypeTexts`` to A.12] into a typed snapshot. Conditions are keyed by the Loxone weather
type **id**, never by the localised ``weatherTypeTexts`` [D, R4 §2.11]: the ids are stable while the texts follow the
project language.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import IntEnum
from typing import TYPE_CHECKING, Final

from aioloxone.protocol.tables import WeatherEntry, WeatherTableEntry, weather_entry_time

if TYPE_CHECKING:
    from datetime import datetime

    from aioloxone.structure.model import Control, WeatherServerInfo

__all__ = [
    "ForecastEntry",
    "WeatherCondition",
    "WeatherField",
    "WeatherServer",
    "WeatherSnapshot",
    "decode_weather_table",
]


class WeatherCondition(IntEnum):
    """Weather condition keyed by the Loxone ``weatherType`` id.

    Ids and meanings follow the ``weatherTypeTexts`` a firmware-17
    Miniserver publishes in English [O, maintainer's device] — Loxone's own
    strings, not project text; Loxone's public *Weather Server* knowledge
    base lists the same id range but words ids 4-7 differently [D-public,
    LC-A.12-8] — the device texts win. Ids 8 and 9 are documented "not in
    use" and decode to :attr:`UNKNOWN`; anything the Miniserver adds later
    stays :attr:`UNKNOWN` (never guess a condition).
    """

    UNKNOWN = 0
    CLEAR_SKY = 1
    CLEAR = 2
    PARTLY_CLOUDY = 3
    HEAVY_CLOUD_COVER = 4
    CLOUDY = 5
    FOG = 6
    OVERCAST = 7
    LIGHT_RAIN = 10
    RAIN = 11
    HEAVY_RAIN = 12
    DRIZZLE = 13
    SLEET = 14
    HEAVY_FREEZING_RAIN = 15
    LIGHT_SHOWER = 16
    HEAVY_RAIN_SHOWERS = 17
    THUNDERSTORMS = 18
    STRONG_THUNDERSTORMS = 19
    LIGHT_SNOW = 20
    SNOW = 21
    HEAVY_SNOW = 22
    LIGHT_SNOW_SHOWERS = 23
    HEAVY_SNOW_SHOWERS = 24
    LIGHT_SLEET = 25
    SLEET_WET = 26
    HEAVY_SLEET = 27
    LIGHT_SLEET_SHOWERS = 28
    HEAVY_SLEET_SHOWERS = 29

    @classmethod
    def from_type_id(cls, type_id: object) -> WeatherCondition:
        """Map a raw ``weatherType`` int to a condition.

        Every id outside the enum (and the two documented "not in use" slots)
        is :attr:`UNKNOWN`.
        """
        if isinstance(type_id, bool) or not isinstance(type_id, int):
            return cls.UNKNOWN
        try:
            return cls(type_id)
        except ValueError:
            return cls.UNKNOWN


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherField:
    """One entry of ``weatherServer.weatherFieldTypes`` [D section, O shape: ``{id, name, analog, unit?, format?}``]."""

    id: int
    name: str = ""
    analog: bool = True
    unit: str | None = None
    format: str | None = None


def _text(value: object, default: str = "") -> str:
    """Return the value when it is a string, else the default."""
    return value if isinstance(value, str) else default


def _parse_fields(value: object) -> tuple[WeatherField, ...]:
    if not isinstance(value, Mapping):
        return ()
    fields: list[WeatherField] = []
    for raw in value.values():
        if not isinstance(raw, Mapping):
            continue
        field_id = raw.get("id")
        if not isinstance(field_id, int) or isinstance(field_id, bool):
            continue
        unit = raw.get("unit")
        fmt = raw.get("format")
        fields.append(
            WeatherField(
                id=field_id,
                name=_text(raw.get("name")),
                analog=bool(raw.get("analog", True)),
                unit=unit if isinstance(unit, str) else None,
                format=fmt if isinstance(fmt, str) else None,
            )
        )
    fields.sort(key=lambda field: field.id)
    return tuple(fields)


def _parse_type_texts(value: object) -> Mapping[int, str]:
    if not isinstance(value, Mapping):
        return {}
    texts: dict[int, str] = {}
    for key, text in value.items():
        try:
            type_id = int(key)
        except (TypeError, ValueError):
            continue
        if isinstance(text, str):
            texts[type_id] = text
    return texts


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherServer:
    """Typed view of the ``weatherServer`` structure section [D: only present with a cloud weather subscription]."""

    states: Mapping[str, str]  # "actual"/"forecast" state name -> state uuid [D]
    formats: Mapping[str, str]  # per-quantity printf formats [D]
    fields: tuple[WeatherField, ...] = ()
    type_texts: Mapping[int, str] = field(default_factory=dict)

    @classmethod
    def from_info(cls, info: WeatherServerInfo | None) -> WeatherServer | None:
        """Build from the A.8 model; ``None`` in → ``None`` out (no weather subscription) [D]."""
        if info is None:
            return None
        return cls(
            states=info.states,
            formats=info.formats,
            fields=_parse_fields(info.raw.get("weatherFieldTypes")),
            type_texts=_parse_type_texts(info.raw.get("weatherTypeTexts")),
        )

    @property
    def actual_uuid(self) -> str | None:
        """State uuid of the current-weather stream [D]."""
        return self.states.get("actual")

    @property
    def forecast_uuid(self) -> str | None:
        """State uuid of the forecast stream (next 96 h [D])."""
        return self.states.get("forecast")

    def state_name(self, uuid: str) -> str | None:
        """``"actual"``/``"forecast"`` for a stream uuid, else ``None``."""
        for name, state_uuid in self.states.items():
            if state_uuid == uuid:
                return name
        return None

    def condition_text(self, condition: WeatherCondition) -> str | None:
        """Return the project-language text for a condition id (display helper).

        ``None`` when the section carries no text for it.
        """
        return self.type_texts.get(condition.value)

    def field(self, field_id: int) -> WeatherField | None:
        """Return one ``weatherFieldTypes`` entry by id."""
        for candidate in self.fields:
            if candidate.id == field_id:
                return candidate
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class ForecastEntry:
    """One decoded weather-table entry [D layout via A.3].

    :attr:`time` converts the raw int32 timestamp through A.3's named epoch helper: the per-entry epoch is unverified
    ([I], live check LC-A.3-3 / LC-A.12-5) — the raw value stays on :attr:`raw`.
    """

    raw: WeatherEntry

    @property
    def time(self) -> datetime:
        """Return the entry timestamp as aware UTC via ``weather_entry_time``.

        The one line to flip when hardware disagrees [I, LC-A.12-5].
        """
        return weather_entry_time(self.raw.timestamp_raw)

    @property
    def condition(self) -> WeatherCondition:
        """Condition by type id [D: weatherType is an id, never text]."""
        return WeatherCondition.from_type_id(self.raw.weather_type)


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherSnapshot:
    """A decoded identifier-7 table: one stream uuid and its entries.

    ``kind`` (``"actual"``/``"forecast"``) is filled by the caller from
    :meth:`WeatherServer.state_name` (``None`` when the uuid is unknown to the
    structure) [D]; :func:`decode_weather_table` leaves it unset.
    """

    uuid: str
    last_update: datetime
    entries: tuple[ForecastEntry, ...]
    fields: Mapping[int, WeatherField]
    kind: str | None = None

    @property
    def first(self) -> ForecastEntry | None:
        """Return the leading entry, ``None`` when the table is empty.

        The actual table carries the current situation as its first entry
        [O, R4 §2.11].
        """
        return self.entries[0] if self.entries else None


#: ``weatherServer.states`` names the two streams [D].
STREAM_NAMES: Final = ("actual", "forecast")


def decode_weather_table(
    table: WeatherTableEntry,
    fields: Sequence[WeatherField] | Mapping[int, WeatherField] = (),
) -> WeatherSnapshot:
    """Map A.3's decoded :class:`~aioloxone.protocol.tables.WeatherTableEntry` onto this module's typed snapshot.

    ``fields`` (the ``weatherServer`` field types) ride along so consumers can label and unit-check values by the
    Loxone field id; the entry values themselves never depend on them [D/O].
    """
    field_map = dict(fields) if isinstance(fields, Mapping) else {candidate.id: candidate for candidate in fields}
    return WeatherSnapshot(
        uuid=table.uuid,
        last_update=table.last_update,
        entries=tuple(ForecastEntry(raw=entry) for entry in table.forecasts),
        fields=field_map,
    )


#: The weather server is a structure section, not a control type: nothing
#: to register in the area registry.
TYPES: tuple[type[Control], ...] = ()
