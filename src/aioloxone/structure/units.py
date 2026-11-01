"""Format specifiers, units and the temperature-unit decision.

Loxone Config writes printf-style formats with optional ``<v...>`` value
placeholders (``<v>``, ``<v.1>``, ``<v.pr>``, ``<vn>``) in place of or beside
the conversion [D/O, fork ``helpers.py:622-654``]. Loxone's own temperature
formats are ``%.1f°`` and ``%d°`` — a bare ``°`` is *the Miniserver's* unit,
which ``msInfo.tempUnit`` names (0 = °C, 1 = °F [D Structure File v17]).

Ported from the fork at ``d266d8e``: the ``cfmt`` regex (``const.py:202-215``),
``clean_unit`` (``helpers.py:635-654``) and ``temperature_unit_from_format``
(``climate.py:72-99``, deliberately against upstream ``e9f0c71``: the unit is
matched as whole whitespace-separated tokens, never by ``"F" in fmt`` — any
capital F in a label such as ``%.1f°C Fußboden`` read as Fahrenheit there).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Literal

if TYPE_CHECKING:
    from .model import MsInfo

__all__ = ["FormatInfo", "TemperatureUnit", "clean_unit", "parse_format", "temperature_unit"]

#: C-style conversion spec as Home Assistant core and the fork match them
#: (``cfmt`` in fork ``const.py:202-215``).
_CFMT_RE: Final = re.compile(
    r"%(?:[-+0 #]{0,5})(?:\d+|\*)?(?:\.(?:\d+|\*))?(?:h|l|ll|w|I|I32|I64)?[cCdiouxXeEfgGaAnpsSZ]|%%"
)

#: Loxone Config's value placeholders (``<v>``, ``<v.1>``, ``<v.pr>``, ``<vn>``) [O].
_VALUE_PLACEHOLDER_RE: Final = re.compile(r"<v[^<>]*>")
_PLACEHOLDER_PRECISION_RE: Final = re.compile(r"<v\.(\d+)[^<>]*>")

_ConversionKind = Literal["integer", "float", "text", "value", "none"]
_INTEGER_CONV: Final = frozenset("diuxXn")
_FLOAT_CONV: Final = frozenset("eEfgGaA")
_TEXT_CONV: Final = frozenset("csp")


class TemperatureUnit(StrEnum):
    """The two temperature units a Miniserver project uses [D ``tempUnit``]."""

    CELSIUS = "°C"
    FAHRENHEIT = "°F"


@dataclass(frozen=True, slots=True, kw_only=True)
class FormatInfo:
    """What a Loxone format string says about the value it decorates.

    ``unit`` is the unit text after stripping the conversion and the
    ``<v...>`` placeholders (a bare ``°`` is already resolved to the
    Miniserver's unit by :func:`clean_unit` when a temperature unit is
    passed in). ``precision`` is the printf precision or the ``<v.N>``
    digit, ``None`` when the format carries neither. ``kind`` classifies the
    conversion: ``integer``/``float``/``text`` from the printf conversion
    character, ``value`` for a bare ``<v...>`` placeholder and ``none`` for
    a format without either.
    """

    unit: str
    precision: int | None
    kind: _ConversionKind


def clean_unit(lox_format: str, temperature_unit: str = TemperatureUnit.CELSIUS) -> str:
    """Extract the unit text from a Loxone format like ``%.1f °C``.

    Ported from fork ``helpers.py:635-654``: ``<v...>`` placeholders are not
    part of the unit; a bare ``°`` (Loxone Config's own ``%.1f°`` / ``%d°``)
    is the caller's ``temperature_unit``; ``%%`` collapses to ``%``; a
    format with no conversion at all is returned unchanged.
    """
    stripped = _VALUE_PLACEHOLDER_RE.sub("", lox_format)
    search = _CFMT_RE.search(stripped)
    if search:
        unit = stripped.replace(search.group(0).strip(), "").strip()
        if unit == "%%":
            unit = "%"
    elif stripped != lox_format:
        unit = stripped.strip()
    else:
        return lox_format
    return temperature_unit if unit == "°" else unit


def parse_format(lox_format: str) -> FormatInfo:
    """Split a Loxone format into unit, precision and value kind.

    Pure parsing of [D] printf specifiers and [O] ``<v...>`` placeholders;
    no hardware semantics. The unit resolution matches :func:`clean_unit`
    with the default (Celsius) temperature unit.
    """
    unit = clean_unit(lox_format)
    placeholder = _VALUE_PLACEHOLDER_RE.search(lox_format)
    match = _CFMT_RE.search(lox_format)
    precision: int | None = None
    if match and match.group(0) != "%%":
        precision_match = re.search(r"\.(\d+|\*)", match.group(0))
        if precision_match and precision_match.group(1) != "*":
            precision = int(precision_match.group(1))
    elif placeholder is not None:
        precision_match = _PLACEHOLDER_PRECISION_RE.search(lox_format)
        if precision_match is not None:
            precision = int(precision_match.group(1))
    kind: _ConversionKind
    if match and match.group(0) != "%%":
        conversion = match.group(0)[-1]
        if conversion in _INTEGER_CONV:
            kind = "integer"
        elif conversion in _FLOAT_CONV:
            kind = "float"
        else:
            kind = "text"
    elif placeholder is not None:
        kind = "value"
    else:
        kind = "none"
    return FormatInfo(unit=unit, precision=precision, kind=kind)


def temperature_unit(ms_info: MsInfo | None, lox_format: str | None) -> TemperatureUnit:
    """Return the temperature unit to show for a control (PC-23, WP-7.4 port).

    Whole whitespace-separated unit tokens decide, in this order
    [D/O, fork ``climate.py:72``]: an explicit ``°F``/``F`` token is
    Fahrenheit, ``°C``/``C``/``℃`` is Celsius, anything else (``%.1f°``,
    ``%.1f``, empty, missing) falls back to the Miniserver's
    ``msInfo.tempUnit`` [D] (Celsius when the whole ``msInfo`` is absent).
    A label around the unit never flips it: ``%.1f°C Fußboden`` is Celsius
    (the substring test of upstream ``e9f0c71`` got this wrong).
    """
    fallback = ms_info.temp_unit if ms_info is not None else TemperatureUnit.CELSIUS
    if lox_format is None:
        return fallback
    tokens = clean_unit(lox_format, temperature_unit=fallback.value).split()
    if any(token in ("°F", "F") for token in tokens):
        return TemperatureUnit.FAHRENHEIT
    if any(token in ("°C", "C", "℃") for token in tokens):
        return TemperatureUnit.CELSIUS
    return fallback
