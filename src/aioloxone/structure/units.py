"""Units, `cfmt` format recognition and display-side rendering.

Loxone decorates values with format strings written into detail fields: the
document calls them "(C-Style) formats" [D Structure File v17 p. 13,
weatherServer] and, beside printf, Config writes an angle-bracket template
language [R units/formats notes].  There is **no unit enum** anywhere in the
protocol — the unit lives inside the (user-editable) format string — so this
module classifies text and never executes a format on the wire.

Spec: ``docs/spec/structure.md`` §5 — SR-5.1 (specifier grammar), SR-5.2
(template tokens versus the closed value-placeholder set), SR-5.3 (unit text
and the bare ``°``), SR-5.4 (precision), SR-5.5 (value kind), §5.3
(temperature-unit decision), SR-5.7/SR-5.8 (rendering).  Vectors:
``structure-units.json`` (parse side) and ``cfmt-render.json`` (render side).

This module keeps **no copy** of the §5.4 unit-category table: a unit is text
inside the format string, so there is no table to drift.  The table is pinned
once, in ``tests/structure/test_units.py``, with its source tags; the rows the
spec marks ``[I]`` (``MWh``, ``lx``, ``W/m²``, a bare ``°`` on a coordinate, the
single-letter time suffixes) wait on the format census ``LC-R.2b-3``.

Three notions stay apart here: a **template token** is any ``<…>``; a **value
placeholder** is exactly ``<v>`` or ``<v.N>`` — the only tokens this layer
treats as a value slot (WP-G.13 T-44); a **conversion specifier** is the
C-family grammar of SR-5.1.  Everything else is literal text.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from aioloxone._reading import instant_number

if TYPE_CHECKING:  # annotation-only: model imports units, so units must not import model at runtime
    from collections.abc import Mapping

    from .model import MsInfo

__all__ = ["FormatInfo", "TemperatureUnit", "clean_unit", "parse_format", "render_value", "temperature_unit"]

# SR-5.1 [D v17 p. 13 + policy]: flags, width, precision, length modifier,
# conversion character.  The flag and modifier set is the full C-family form
# (C99 plus the Windows extensions) — a prescriptive superset of everything
# Config was observed to write, and harmless because classification never
# executes a format.  ``%%`` is handled by the scanner, not the pattern, so it
# can be skipped without ending the scan (vector CR-30).
_SPEC_RE = re.compile(
    r"%[-+ 0#]*(?:\d{1,2}|\*)?(?:\.(?:\d{0,2}|\*))?(?:hh|ll|h|l|L|j|z|t|w|I32|I64|I)?[cCdiousxXeEfgGaAnpCSZ]"
)

# SR-5.2 [R + policy]: a template token is "<" plus any run of characters
# other than "<" and ">" plus ">".
_TOKEN_RE = re.compile(r"<[^<>]*>")

# SR-5.2 (WP-G.13 T-44): the closed value-placeholder set.  "<v.t>", "<v.u>",
# "<v.pr>", "<v1>", "<vn>" and namespaced tokens are template syntax, never
# slots, so they cannot make a format numeric or carry precision.
_PLACEHOLDER_RE = re.compile(r"<v(?:\.\d{1,2})?>")

#: [P] Display-side budgets from SECFIX-L4 SL-10. The format scanner never
#: sees a longer string, and no rendering helper returns more output.
_MAX_FORMAT_LENGTH: Final[int] = 256
_MAX_OUTPUT_LENGTH: Final[int] = 1024

#: The digit run that is a precision, at the start of whatever follows the dot.
_DIGITS_RE = re.compile(r"\d+")

# SR-5.3: a "°" is bare when it does not sit immediately before a letter —
# "°C"/"°F"/"°E" carry their own letter, "℃" is its own character.
_BARE_DEGREE_RE = re.compile("°(?![^\\W\\d_])")

# SR-5.5 [policy] with WP-F.9 S-47's four additions: the conversion families.
# Only the integer, float and value kinds carry a number.
_INTEGER_CONVERSIONS = frozenset("diuxXnoZ")
_FLOAT_CONVERSIONS = frozenset("eEfgGaA")
_TEXT_CONVERSIONS = frozenset("cspCS")

# SR-5.8 [policy]: the fixed platform-neutral non-finite spellings, used for
# every conversion with precision and width ignored.
#: SR-5.8 [policy]: the fixed renderings of a non-finite value, one spelling
#: per value for every conversion.
_NAN = "nan"
_INF = "inf"
_NEG_INF = "-inf"

#: SR-5.7 step 2: the input spellings of those three values, and the only text
#: this module reads as a number (JSON has no non-finite literal, so the
#: vectors name them this way).
_NON_FINITE_VALUES: Final[Mapping[str, float]] = MappingProxyType(
    {
        "NaN": math.nan,
        "Infinity": math.inf,
        "-Infinity": -math.inf,
    }
)

# SR-5.8: a floating conversion carrying no precision prints six decimals.
_DEFAULT_PRECISION = 6

# §5.3 steps 1-2: the whole-token spellings that decide a temperature unit.
_FAHRENHEIT_TOKENS = frozenset(("°F", "F"))
_CELSIUS_TOKENS = frozenset(("°C", "C", "℃"))

#: SR-5.1/SR-5.5: conversions Python's printf-style operator has no letter for.
# Each maps to the C letter that behaves alike for the values these formats
# carry; the mapping never reaches the wire (display side only).
_CONVERSION_ALIASES = str.maketrans({"a": "f", "A": "f", "C": "c", "S": "s", "Z": "d", "n": "d", "p": "s"})


class TemperatureUnit(StrEnum):
    """Temperature unit as the model spells it (SR-3.1, §5.3).

    ``msInfo.tempUnit`` is 0 = Celsius and 1 = Fahrenheit; anything else is
    Celsius [D Structure File v17 p. 9].
    """

    CELSIUS = "°C"
    FAHRENHEIT = "°F"


class _ConversionKind(StrEnum):
    """SR-5.5: the kind of value a format carries.

    ``integer``, ``float`` and ``value`` are the numeric kinds — the ones a
    consumer may attach a numeric state class to.  ``text`` is never coerced
    [policy: the state's stream type is set by the event table] and ``none``
    means the format has no value slot at all.
    """

    INTEGER = "integer"
    FLOAT = "float"
    TEXT = "text"
    VALUE = "value"
    NONE = "none"


@dataclass(frozen=True, slots=True, kw_only=True)
class FormatInfo:
    """Classified view of one Loxone format string (SR-5.1 to SR-5.5).

    Attributes:
        unit: The SR-5.3 unit text, with a bare ``°`` resolved to the default
            temperature unit; ``""`` when the format carries none.
        precision: The SR-5.4 precision — ``0`` for a bare ``.`` (``%.f`` is
            C precision zero), ``None`` when the format carries none.
        kind: The SR-5.5 value kind of the format's first slot.
    """

    unit: str
    precision: int | None
    kind: _ConversionKind


def _first_specifier(text: str) -> re.Match[str] | None:
    """Return the match for the first conversion specifier, or ``None``.

    ``%%`` is a literal percent — never a slot, never a unit anchor — so the
    scan skips it and keeps scanning (SR-5.1, vector ``CR-30``: ``"%%d"``
    carries a literal percent then a plain letter, and has no specifier).
    """
    index = 0
    while True:
        index = text.find("%", index)
        if index < 0:
            return None
        if text.startswith("%%", index):
            index += 2
            continue
        match = _SPEC_RE.match(text, index)
        if match is not None:
            return match
        index += 1


def _first_slot(text: str) -> tuple[re.Match[str] | None, re.Match[str] | None]:
    """Return the format's single value slot as ``(specifier, placeholder)``.

    SR-5.7 step 1: the slot is the *earliest* of the first conversion
    specifier and the first value placeholder; both are ``None`` when the
    format has neither, in which case the value is unused.
    """
    specifier = _first_specifier(text)
    placeholder = _PLACEHOLDER_RE.search(text)
    if specifier is None or placeholder is None:
        return specifier, placeholder
    if specifier.start() <= placeholder.start():
        return specifier, None
    return None, placeholder


def _slot_precision(specifier: re.Match[str] | None, placeholder: re.Match[str] | None) -> int | None:
    """Return the SR-5.4 precision of the slot, or ``None`` when it has none."""
    if placeholder is not None:
        digits = _DIGITS_RE.match(placeholder.group(0)[3:-1])  # "<v.2>" -> "2"; "<v>" -> ""
        return int(digits.group(0)) if digits else None
    if specifier is None:
        return None
    _, dot, after = specifier.group(0)[1:].partition(".")
    if not dot:
        return None
    digits = _DIGITS_RE.match(after)
    if digits is not None:
        return int(digits.group(0))
    # A "*" precision yields none (SR-5.4, vector SR54-13); a bare "." is C's
    # precision zero (SR-5.1, vector SR54-21).
    return None if "*" in after else 0


def _slot_kind(specifier: re.Match[str] | None, placeholder: re.Match[str] | None) -> _ConversionKind:
    """Return the SR-5.5 value kind of the slot."""
    if placeholder is not None:
        return _ConversionKind.VALUE
    if specifier is None:
        return _ConversionKind.NONE
    conversion = specifier.group(0)[-1]
    if conversion in _INTEGER_CONVERSIONS:
        return _ConversionKind.INTEGER
    if conversion in _FLOAT_CONVERSIONS:
        return _ConversionKind.FLOAT
    return _ConversionKind.TEXT


def _raw_unit(lox_format: str) -> str:
    """Return the SR-5.3 unit text *before* the bare-``°`` substitution.

    Every template token goes (value placeholders and non-slot tokens alike),
    then every occurrence of the first conversion specifier's exact text, a
    leftover ``%%`` collapses to ``%``, and outer whitespace is trimmed.
    §5.3's temperature decision runs on exactly this raw text so a bare ``°``
    cannot feed the decision its own answer (WP-F.9 S-48), and SR-5.7 step 4's
    "carries a unit" test is this text being non-empty.
    """
    if len(lox_format) > _MAX_FORMAT_LENGTH:
        return lox_format[:_MAX_FORMAT_LENGTH]
    text = _TOKEN_RE.sub("", lox_format)
    specifier = _first_specifier(text)
    if specifier is not None:
        text = text.replace(specifier.group(0), "")
    return text.replace("%%", "%").strip()


def parse_format(lox_format: str) -> FormatInfo:
    """Classify one Loxone format string (SR-5.1 to SR-5.5).

    Args:
        lox_format: The raw format text, e.g. ``"%.1f°"`` or ``"<v.2>m3/h"``.

    Returns:
        Unit text, precision and value kind.  A string carrying neither a
        conversion specifier nor a template token is not a format: it comes
        back as its own unit text with kind ``none`` (SR-5.3, vector
        ``SR53-11``).
    """
    if len(lox_format) > _MAX_FORMAT_LENGTH:
        return FormatInfo(unit=clean_unit(lox_format), precision=None, kind=_ConversionKind.NONE)
    specifier, placeholder = _first_slot(lox_format)
    return FormatInfo(
        unit=clean_unit(lox_format),
        precision=_slot_precision(specifier, placeholder),
        kind=_slot_kind(specifier, placeholder),
    )


def clean_unit(lox_format: str, temperature_unit: str = TemperatureUnit.CELSIUS) -> str:
    """Return the SR-5.3 unit text of a format.

    Template tokens and every occurrence of the first conversion specifier are
    removed, a leftover ``%%`` collapses to ``%``, and a **bare** ``°``
    resolves to ``temperature_unit`` — the caller's §5.3 outcome, resolved
    from ``msInfo.tempUnit`` [D Structure File v17 p. 9].  That keyword is the
    same input split the renderer uses: the text a caller appends and the text
    a bare ``°`` means are different inputs (WP-G.13 T-44).

    Args:
        lox_format: The raw format text.
        temperature_unit: Text that replaces every bare ``°``; defaults to
            :attr:`TemperatureUnit.CELSIUS`.

    Returns:
        The unit text, ``""`` when the format carries none.
    """
    raw = _raw_unit(lox_format)
    if len(lox_format) > _MAX_FORMAT_LENGTH:
        return raw
    return _BARE_DEGREE_RE.sub(temperature_unit, raw)[:_MAX_OUTPUT_LENGTH]


def temperature_unit(ms_info: MsInfo | None, lox_format: str | None) -> TemperatureUnit:
    """Decide which temperature unit a format means (§5.3).

    Whole whitespace-separated tokens of the **raw** unit text decide, in this
    order: a ``°F`` or ``F`` token is Fahrenheit; a ``°C``, ``C`` or ``℃``
    token is Celsius; anything else — a bare ``°`` included, because a bare
    ``°`` means "follow the device" and is never a decision of its own —
    follows ``msInfo.tempUnit``, Celsius when the whole section is absent
    [D Structure File v17 p. 9].  Detection runs before the ``°``
    substitution, so a free-text label around the unit never flips it (vector
    ``T53-01``) and a Fahrenheit device whose format carries only a bare ``°``
    is not read as Celsius (vector ``T53-10``).

    Args:
        ms_info: The parsed ``msInfo`` section, or ``None`` when absent.
        lox_format: The format text, or ``None`` / ``""`` when there is none.

    Returns:
        The decided :class:`TemperatureUnit`.
    """
    tokens = _raw_unit(lox_format or "").split()
    if _FAHRENHEIT_TOKENS.intersection(tokens):
        return TemperatureUnit.FAHRENHEIT
    if _CELSIUS_TOKENS.intersection(tokens):
        return TemperatureUnit.CELSIUS
    return ms_info.temp_unit if ms_info is not None else TemperatureUnit.CELSIUS


def render_value(
    value: object,
    lox_format: str,
    *,
    unit: str = "",
    temperature_unit: str = TemperatureUnit.CELSIUS,
) -> str:
    """Render one value with its format (SR-5.7, SR-5.8).

    Display behaviour only — it never reaches the wire.  The **first value
    slot** takes the value; the literal text around it is kept, with ``%%``
    collapsed to ``%`` and a bare ``°`` expanded to ``temperature_unit``; and
    the caller's ``unit`` is appended **only when the format carries none of
    its own** — that is what renders ``%.1f°`` as ``21.5°C`` instead of the
    old ``21.5°°C``, and ``%.0f%%`` as ``12%`` (WP-F.9 S-37, WP-G.13 T-44).
    Every further occurrence of the slot's exact text takes the same
    formatted value, mirroring SR-5.3's remove-every-occurrence rule.

    Both literal steps run over the template's literal text, never over the
    substituted value, and a ``%%`` escape never hosts the slot (WP-L.5
    m24, CR-34…CR-37): the format is scanned left to right, an escaped
    ``%%`` is literal, a slot occurrence is the formatted value, and the
    ``°`` decision sees the template (slot text is not a letter, so a ``°``
    before the slot is bare).

    Args:
        value: The value to render.  A non-number under a numeric conversion
            renders empty and never raises; the non-finite values keep their
            fixed lowercase spellings for every conversion (SR-5.8).
        lox_format: The format text.
        unit: Text appended only when the format carries no unit of its own.
        temperature_unit: Text that a bare ``°`` expands to.

    Returns:
        The display text. A format longer than 256 characters returns
        its literal first 256 characters without appending a unit [P].
    """
    if len(lox_format) > _MAX_FORMAT_LENGTH:
        return lox_format[:_MAX_FORMAT_LENGTH]
    specifier, placeholder = _first_slot(lox_format)
    kind = _slot_kind(specifier, placeholder)
    precision = _slot_precision(specifier, placeholder)
    if specifier is not None:
        slot, formatted = specifier.group(0), _format_number(value, specifier.group(0), kind, precision)
    elif placeholder is not None:
        slot, formatted = placeholder.group(0), _format_float(value, precision)
    else:
        slot, formatted = "", ""
    # SR-5.7 step 3, without an in-band marker (review L.5b item 3, m24): the
    # scan keeps the literal runs and the formatted value apart as typed
    # pieces, so the ° decision sees the template — the whole run a ``°``
    # sits in, never one character of it — and no character of the template,
    # not even an escaped NUL, can be mistaken for the slot.
    parts: list[str] = []
    literal: list[str] = []

    def keep_literal() -> None:
        """Flush the literal run so the ° decision sees it whole."""
        if literal:
            parts.append(_BARE_DEGREE_RE.sub(temperature_unit, "".join(literal)))
            literal.clear()

    index = 0
    while index < len(lox_format):
        if lox_format.startswith("%%", index):
            literal.append("%")  # SR-5.1: the escape is literal, never a slot host
            index += 2
        elif slot and lox_format.startswith(slot, index):
            keep_literal()
            parts.append(formatted)  # the ° decision saw the template, never the value
            index += len(slot)
        else:
            literal.append(lox_format[index])
            index += 1
    keep_literal()
    text = "".join(parts)
    if _raw_unit(lox_format):
        return text[:_MAX_OUTPUT_LENGTH]
    return (text + unit[:_MAX_OUTPUT_LENGTH])[:_MAX_OUTPUT_LENGTH]


def _format_number(value: object, specifier: str, kind: _ConversionKind, precision: int | None) -> str:
    """Format ``value`` for one conversion specifier (SR-5.5, SR-5.7, SR-5.8)."""
    if kind is _ConversionKind.TEXT:
        return ("" if value is None else str(value))[:_MAX_OUTPUT_LENGTH]  # SR-5.7 step 2
    number = _as_float(value)
    if number is None:
        return ""  # SR-5.7 step 2: a non-number under a numeric conversion renders empty
    if not math.isfinite(number):
        return _non_finite_text(number)  # SR-5.8: precision and width ignored
    layout = _layout(specifier[1:-1])
    conversion = specifier[-1].translate(_CONVERSION_ALIASES)
    if kind is _ConversionKind.INTEGER:
        # SR-5.8: integer conversions truncate toward zero (C's implicit cast),
        # which also drops the sign of a negative zero.
        return _printf(f"%{layout}{conversion}", int(number))
    # SR-5.8: a floating conversion with no precision prints six decimals.
    return _printf(f"%{layout}.{_DEFAULT_PRECISION if precision is None else precision}{conversion}", number)


def _layout(body: str) -> str:
    """Return the flags-and-width part of a specifier body.

    The precision and the length modifiers are dropped: the precision is
    re-applied from :func:`_slot_precision` (so ``%.f`` and ``%*.*f`` land on
    the value SR-5.4 pins), and a C length modifier such as ``z`` or ``I64``
    is decoration that Python's printf-style operator does not accept.
    """
    end = 0
    while end < len(body) and body[end] in "-+ 0#":
        end += 1
    flags = body[:end]
    while end < len(body) and body[end].isdigit():
        end += 1
    return f"{flags}{body[len(flags) : end]}"


def _format_float(value: object, precision: int | None) -> str:
    """Format a value at a ``<v.N>`` value placeholder (SR-5.4, SR-5.8)."""
    number = _as_float(value)
    if number is None:
        return ""
    if not math.isfinite(number):
        return _non_finite_text(number)
    return _printf(f"%.{_DEFAULT_PRECISION if precision is None else precision}f", number)


def _printf(specifier: str, value: float) -> str:
    """Apply one printf-style specifier to a number, never raising.

    Python's ``%`` operator carries the C-family semantics SR-5.8 pins —
    half-to-even rounding on the exact binary value, a zero that keeps its
    sign, integer truncation — and reproduces every ``cfmt-render.json``
    expectation the vectors derived from ``printf(1)`` under ``LC_ALL=C``.
    """
    try:
        return (specifier % value)[:_MAX_OUTPUT_LENGTH]
    except (TypeError, ValueError):
        return ""  # a spec this helper cannot execute renders empty (SR-5.7 step 2)


def _non_finite_text(number: float) -> str:
    """Return the fixed SR-5.8 spelling of a non-finite value."""
    if math.isnan(number):
        return _NAN
    return _NEG_INF if number < 0 else _INF


def _as_float(value: object) -> float | None:
    """Return ``value`` as a float, or ``None`` when it is not a number (SR-5.7 step 2).

    SR-5.7 step 2 makes a numeric conversion of a non-number render empty, and
    a number here is exactly what JSON can carry as one — an ``int`` or a
    ``float``, and never a ``bool``, the same policy SR-2.1, SR-3.2 and SR-6.3
    apply to version parts, generation codes and lock codes.  The three
    non-finite values are the one exception, because JSON has no literal for
    them and ``cfmt-render.json`` names them by these exact spellings
    (``CR-26``, ``CR-27``, ``CR-28``).

    Numeric *text* is not a number: ``"12.5"``, ``"1e3"`` and ``" 7 "`` are
    project text under SR-5.7 step 2 and render empty, so a format never
    re-interprets a display string as a quantity.
    """
    reading = instant_number(value)
    if reading is not None:
        try:
            return float(reading)
        except (ValueError, OverflowError):
            return None
    return _NON_FINITE_VALUES.get(value) if isinstance(value, str) else None
