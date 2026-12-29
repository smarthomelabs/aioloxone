"""Format recognition, the unit text, the temperature decision, and rendering (§5).

``structure-units.json`` pins the parse side (SR-5.1 to SR-5.5 and §5.3) and
``cfmt-render.json`` the render side (SR-5.7, SR-5.8); both run here through
the projections their notes name.  The property tests then attack the two
mistakes this section exists to prevent: a renderer that conflates the caller's
``unit`` with a ``°`` it expanded itself, and a classifier that reads a
template token as a value slot.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, MutableMapping
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.structure import units
from aioloxone.structure.model import MsInfo

_ROOT = Path(__file__).resolve().parents[2]
UNIT_CASES: list[dict[str, Any]] = json.loads(
    (_ROOT / "docs" / "spec" / "vectors" / "structure-units.json").read_text(encoding="utf-8")
)["cases"]
RENDER_CASES: list[dict[str, Any]] = json.loads(
    (_ROOT / "docs" / "spec" / "vectors" / "cfmt-render.json").read_text(encoding="utf-8")
)["cases"]

PARSE = [case for case in UNIT_CASES if "parse" in case["given"]]
TEMPERATURE = [case for case in UNIT_CASES if "parse" not in case["given"]]

_FORMATS = st.sampled_from(
    [
        "%.1f",
        "%.1f°",
        "%.0f%%",
        "%dms",
        "%5.2f€",
        "<v.2>m3/h",
        "<v> Wh",
        "<v.t> <v.1>",
        "%%",
        "%%d",
        "%a/%a",
        "%.f",
        "%*.*f",
        "plain text",
        "",
        "%.1f°C Fußboden",
    ]
)
_VALUES = st.one_of(
    st.integers(min_value=-10000, max_value=10000),
    st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
    st.sampled_from([float("nan"), float("inf"), float("-inf"), "NaN", "Infinity", "-Infinity", None, "text", True]),
)


def ids(cases: list[dict[str, Any]]) -> list[str]:
    """Vector ids, so a failing case names itself."""
    return [case["id"] for case in cases]


def ms_info(name: str | None) -> MsInfo | None:
    """The vector's ``ms_temp_unit`` token as an ``MsInfo`` (§5.3's device default)."""
    return None if name is None else MsInfo(temp_unit=units.TemperatureUnit[name.upper()])


def test_every_units_case_is_dispatched() -> None:
    """The harness dispatches every case — an undispatched key would pass silently."""
    assert len(PARSE) + len(TEMPERATURE) == len(UNIT_CASES)


@pytest.mark.parametrize("case", PARSE, ids=ids(PARSE))
def test_parse_format_vector(case: dict[str, Any]) -> None:
    """SR-5.1 to SR-5.5: unit text, precision and value kind of one format."""
    info = units.parse_format(case["given"]["parse"])
    got = {"unit": info.unit, "precision": info.precision, "kind": info.kind.value}
    assert {key: got[key] for key in case["expect"]} == case["expect"]


@pytest.mark.parametrize("case", TEMPERATURE, ids=ids(TEMPERATURE))
def test_temperature_unit_vector(case: dict[str, Any]) -> None:
    """§5.3: whole tokens of the *raw* unit text decide, then the device follows."""
    given = case["given"]
    decided = units.temperature_unit(ms_info(given["ms_temp_unit"]), given["temperature"])
    assert decided.name.lower() == case["expect"]


@pytest.mark.parametrize("case", RENDER_CASES, ids=ids(RENDER_CASES))
def test_render_vector(case: dict[str, Any]) -> None:
    """SR-5.7/SR-5.8: first slot only, literal text kept, unit appended only if none."""
    given = case["given"]
    lox_format = given.get("format", given.get("placeholder"))
    rendered = units.render_value(
        given["value"],
        lox_format,
        unit=given.get("unit", ""),
        temperature_unit=given.get("temperature_unit", units.TemperatureUnit.CELSIUS),
    )
    assert rendered == case["expect"]


def test_clean_unit_resolves_a_bare_degree_for_the_caller() -> None:
    """SR-5.3: a bare ``°`` is the caller's temperature text; ``°C`` never re-maps."""
    assert units.clean_unit("%.1f°", "°F") == "°F"
    assert units.clean_unit("%.1f°C") == "°C"
    assert units.clean_unit("%.1f") == ""
    assert units.clean_unit("plain text") == "plain text"  # not a format at all


def test_parse_format_of_a_lone_percent() -> None:
    """SR-5.5: a lone ``%%`` is kind ``none`` with unit ``%`` — a percent, not a slot."""
    info = units.parse_format("%%")
    assert (info.kind.value, info.unit, info.precision) == ("none", "%", None)


def test_render_never_expands_a_template_token() -> None:
    """SR-5.2: only ``<v>`` and ``<v.N>`` are slots; other tokens stay verbatim."""
    assert units.render_value(21.5, "<v.t> <v.1>") == "<v.t> 21.5"
    assert units.parse_format("<v.pr>").kind.value == "none"


def test_temperature_unit_of_a_missing_section_is_celsius() -> None:
    """§5.3 step 3: no ``msInfo`` and no token is Celsius [D v17 p. 9]."""
    assert units.temperature_unit(None, None) is units.TemperatureUnit.CELSIUS
    assert units.temperature_unit(None, "%.1f°") is units.TemperatureUnit.CELSIUS


def test_enum_values_are_the_documented_spellings() -> None:
    """§5.3: the unit enum spells °C and °F, the two names the model hands out."""
    assert units.TemperatureUnit.CELSIUS.value == "°C"
    assert units.TemperatureUnit.FAHRENHEIT.value == "°F"


@given(value=_VALUES, lox_format=_FORMATS)
def test_rendering_never_raises(value: object, lox_format: str) -> None:
    """SR-5.7: a non-number under a numeric conversion renders empty, never raises."""
    assert isinstance(units.render_value(value, lox_format, unit="X"), str)


@given(
    value=st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
    precision=st.integers(min_value=1, max_value=8),
    unit=st.sampled_from(["", "€", "kWh"]),
)
def test_the_format_precision_wins_and_the_append_only_fires_without_a_unit(
    value: float, precision: int, unit: str
) -> None:
    """SR-5.4/SR-5.7 step 4: ``%.Nf`` prints N decimals and carries its own unit."""
    decimals = units.render_value(value, f"%.{precision}f").partition(".")[2]
    assert len(decimals) == precision  # SR-5.8: no precision means six, this one means N
    carried = f"%.{precision}f%"
    assert units.render_value(value, carried, unit=unit) == units.render_value(value, carried)
    bare = f"%.{precision}f"
    assert units.render_value(value, bare, unit=unit) == f"{units.render_value(value, bare)}{unit}"


@given(lox_format=_FORMATS, temperature_unit=st.sampled_from(["°C", "°F"]))
def test_the_unit_text_holds_no_template_token(lox_format: str, temperature_unit: str) -> None:
    """SR-5.3: every template token and the first specifier are gone from the text."""
    text = units.clean_unit(lox_format, temperature_unit)
    assert "<" not in text
    assert text == text.strip()


#: Formats whose *raw* unit text carries a whole temperature token (§5.3 steps 1-2).
_TOKEN_FORMATS = st.sampled_from(
    [
        "%d°F",
        "%.0fF",
        "°F",
        "%.1f°F meter",
        "x °F",
        "%.1f°C",
        "%.1f°C Fußboden",
        "℃",
        "%dC",
    ]
)


@given(
    ms=st.sampled_from([MsInfo(), MsInfo(temp_unit=units.TemperatureUnit.FAHRENHEIT)]),
    lox_format=_TOKEN_FORMATS,
)
def test_an_explicit_token_decides_whatever_the_device_says(ms: MsInfo, lox_format: str) -> None:
    """§5.3 steps 1-2: a whole ``°F``/``F``/``°C``/``C``/``℃`` token outranks ``tempUnit``.

    The pairing is what matters: a label around the unit never flips the
    decision (``%.1f°C Fußboden`` is Celsius, not Fahrenheit for the capital F
    of the German word), and the decision runs on the raw text, so a bare ``°``
    elsewhere in the format cannot feed the decision its own answer (``S-48``).
    """
    expected = (
        units.TemperatureUnit.FAHRENHEIT
        if {"°F", "F"}.intersection(units.clean_unit(lox_format, "°C").split())
        else units.TemperatureUnit.CELSIUS
    )
    assert units.temperature_unit(ms, lox_format) is expected


@given(
    ms=st.sampled_from([MsInfo(), MsInfo(temp_unit=units.TemperatureUnit.FAHRENHEIT)]),
    lox_format=st.sampled_from(["%.1f", "%.1f°", "%d", ""]),
)
def test_no_token_follows_the_device_and_a_bare_degree_is_not_a_decision(ms: MsInfo, lox_format: str) -> None:
    """§5.3 step 3: a bare ``°`` is never a decision of its own — it means the device."""
    assert units.temperature_unit(ms, lox_format) is ms.temp_unit


@pytest.mark.parametrize(
    ("lox_format", "unit", "precision", "kind"),
    [
        ("%.2f °C", "°C", 2, "float"),
        ("%.f", "", 0, "float"),  # C's bare "." is precision zero
        ("%.*f", "", None, "float"),  # a "*" precision is no precision
        ("<v>", "", None, "value"),
        ("<v.3>", "", 3, "value"),
        ("%d lx", "lx", None, "integer"),
        ("%s", "", None, "text"),
        ("plain text", "plain text", None, "none"),
    ],
)
def test_the_precision_comes_from_the_slot_that_is_the_slot(
    lox_format: str, unit: str, precision: int | None, kind: str
) -> None:
    """SR-5.4: digits after the dot, or the digits of ``<v.N>``; nothing else is a precision."""
    info = units.parse_format(lox_format)
    assert info.unit == unit
    assert info.precision is precision
    assert info.kind == kind


def test_the_slot_is_the_earliest_of_specifier_and_placeholder() -> None:
    """SR-5.7 step 1: whichever comes first is *the* slot, and it decides the kind."""
    assert units.parse_format("%.1f <v>").kind == "float"
    assert units.parse_format("<v> %.1f").kind == "value"
    assert units.parse_format("<v> %.1f").precision is None  # the later specifier is literal text
    # The later specifier is literal text; the value placeholder carries no
    # precision, and "no precision on a fixed conversion" is six decimals (SR-5.8).
    assert units.render_value(20.5, "<v> %.1f") == "20.500000 %.1f"


def test_a_literal_percent_is_skipped_before_the_first_specifier() -> None:
    """SR-5.1: ``%%`` is a literal, so the search continues past it."""
    assert units.parse_format("100%% %.1f °C").precision == 1
    assert units.render_value(21.0, "100%% %.1f") == "100% 21.0"
    assert units.parse_format("100%: %.1f").precision == 1  # a "%" that is no specifier at all


def test_a_literal_nul_in_the_template_is_never_the_slot_marker() -> None:
    """Review L.5b item 3 (m24): the slot holds no in-band marker.

    JSON permits an escaped NUL in a format string, and SR-5.7 step 3
    preserves literal text around the slot, so a NUL carried by the template
    itself must survive rendering, with a conversion and without one.
    """
    assert units.render_value("data", "A\x00B %s") == "A\x00B data"
    assert units.render_value("data", "A\x00B") == "A\x00B"


@pytest.mark.parametrize(
    "text",
    [
        "12.5",  # numeric text: a string in the document, not a JSON number
        "1e3",  # exponent notation is still text
        " 7 ",  # a padded number is still text — the renderer strips nothing
        "7",
        "0x10",
        "nan",  # only the three exact spellings below are a number
        "Infinity ",
        "-infinity",
    ],
)
def test_numeric_text_is_not_a_number_and_renders_empty(text: str) -> None:
    """SR-5.7 step 2: only a JSON number (or an exact non-finite spelling) is a number.

    A format never re-interprets a display string as a quantity, so the render
    of ``"12.5"`` at ``%.1f`` is empty — the defect this pins is a reader that
    calls ``float()`` on whatever text the document carried.
    """
    assert units.render_value(text, "%.1f") == ""
    assert units.render_value(text, "<v.2>") == ""


def test_the_three_non_finite_spellings_are_the_only_text_that_counts() -> None:
    """SR-5.8 with ``CR-26``/``CR-27``/``CR-28``: JSON has no non-finite literal, so these do."""
    assert units.render_value("NaN", "%.1f") == "nan"
    assert units.render_value("Infinity", "%.1f") == "inf"
    assert units.render_value("-Infinity", "%.1f") == "-inf"


def test_the_non_finite_spelling_table_cannot_be_rewritten_at_runtime() -> None:
    """SR-5.7 step 2: that table decides what counts as a number, so it is read-only.

    ``Final[Mapping]`` is a promise, not an enforcement; the module binds a
    ``MappingProxyType``, so no caller can widen the accepted spellings (and
    therefore the rendered text) by mutating it.  A plain dict fails here.
    """
    table = units._NON_FINITE_VALUES  # noqa: SLF001 - the module's own table is the subject
    assert list(table) == ["NaN", "Infinity", "-Infinity"]
    assert math.isnan(table["NaN"])
    assert table["Infinity"] == math.inf
    assert table["-Infinity"] == -math.inf
    assert isinstance(table, Mapping)  # the annotation is true at runtime, not only to mypy
    assert not isinstance(table, MutableMapping), "the accepted-spelling table is writable"


def test_a_value_placeholder_uses_the_same_number_rule() -> None:
    """SR-5.4/SR-5.7: the ``<v.N>`` slot and the conversion specifier agree on "a number"."""
    assert units.render_value("12.5", "<v.1>") == ""
    assert units.render_value(12.5, "<v.1>") == "12.5"


def test_an_oversized_spec_is_literal_and_bounded() -> None:
    """[P] Width and precision have a two-digit budget; an invalid spec has no slot."""
    spec = "%99999999999999999999.2f"
    assert units.parse_format(spec).kind.value == "none"
    assert units.render_value(3.5, spec) == spec


@pytest.mark.parametrize("spec", ["%5000000d", "%.5000000f"])
def test_oversized_width_and_precision_have_no_slot(spec: str) -> None:
    """[P] The numeric scan cannot build a multi-megabyte format field."""
    assert units.parse_format(spec).kind.value == "none"
    assert len(units.render_value(3.5, spec)) <= 256


def test_a_long_format_is_a_bounded_literal() -> None:
    """[P] The format-length budget applies before parsing or rendering."""
    long_format = "x" * 300
    assert units.parse_format(long_format).kind.value == "none"
    assert len(units.parse_format(long_format).unit) <= 256
    assert len(units.render_value(3.5, long_format)) <= 256


@pytest.mark.parametrize("spec", ["%d" + " " * 255, "°" * 257, "<v>%%°%d" + "x" * 256])
def test_overlong_format_is_literal_in_both_paths(spec: str) -> None:
    """[P] SR-5.7 never interprets the prefix or appends a unit to it."""
    assert units.render_value(3.5, spec, unit="U") == spec[:256]
    assert units.parse_format(spec).unit == spec[:256]
    assert units.clean_unit(spec) == spec[:256]


def test_rendered_output_has_a_budget() -> None:
    """[P] Even a caller-supplied value cannot produce an unbounded display string."""
    assert len(units.render_value("x" * 5000, "%s")) == 1024


@pytest.mark.parametrize("value", [["x"], {"a": 1}, object(), ()])
def test_a_value_that_is_not_a_number_renders_empty_under_a_numeric_conversion(value: object) -> None:
    """SR-5.7 step 2: a non-number under a numeric conversion renders empty, never raises."""
    assert units.render_value(value, "%.1f") == ""


def test_a_literal_percent_that_starts_a_conversion_is_still_a_literal() -> None:
    """SR-5.1: ``%%`` is a literal, so ``%%s`` is a percent and an ``s``, never ``%s``."""
    info = units.parse_format("%%s 5")
    assert info.kind == "none"
    assert info.unit == "%s 5"
    assert units.render_value(1.0, "%%s 5") == "%s 5"


def test_a_literal_percent_glued_to_a_conversion_is_a_percent_then_a_conversion() -> None:
    """SR-5.1: the scan steps over exactly ``%%`` — the text behind it is a new specifier."""
    assert units.render_value(21.0, "%%%.1f") == "%21.0"
    assert units.parse_format("100%%%s").kind == "text"
    assert units.parse_format("100%%%s").unit == "100%"


def test_flags_and_widths_survive_to_the_conversion() -> None:
    """SR-5.4/SR-5.8: the flag and width text of the specifier is kept, not re-derived."""
    assert units.render_value(1.5, "%-10.2f|") == "1.50      |"
    assert units.render_value(1.5, "%05.1f|") == "001.5|"
    assert units.render_value(1.5, "%+d|") == "+1|"  # an integer conversion truncates toward zero (SR-5.8)


@pytest.mark.parametrize("value", [True, False, None, [1], {"a": 1}])
def test_a_boolean_is_not_a_number_at_a_numeric_conversion(value: object) -> None:
    """SR-2.2 policy applied to display: ``true`` is not the number ``1`` [policy]."""
    assert units.render_value(value, "%.1f") == ""


#: The §5.4 unit-category table, restricted to the rows this layer decides, and
#: with the spec's source tags carried per row so prose and code cannot drift
#: (WP-R §5 improvement 2).  A row marked ``[I]`` has no allowed non-code source
#: for its spelling: ``LC-R.2b-3`` (a read-only format census) settles all of
#: them at once.  The structure layer holds **no copy** of this table — units
#: come out of the format text — so the pin lives here, in the test.
UNIT_CATEGORIES: tuple[tuple[str, str, str, str], ...] = (
    ("temperature", "<v.1>°C", "°C", "[D p. 9] + [R literals] + [O device formats]"),
    ("temperature", "%.1f°F", "°F", "[D p. 9] + [R literals]"),
    ("percentage", "%.0f%%", "%", "[R %.3f%%] + [O weather %.0f%%]"),
    ("volume", "<v.1>l/h", "l/h", "[R documented unit-template set]"),
    ("volume", "<v.2>m3", "m3", "[R documented unit-template set]"),
    ("power", "%.3fkW", "kW", "[R <v.3>kW] + [O device %.3fkW]"),
    ("energy", "%.1fkWh", "kWh", "[R <v.3>kWh] + [O device %.1fkWh]"),
    ("energy", "%.1fMWh", "MWh", "[I, LC-R.2b-3] no allowed source spells MWh"),
    ("illuminance", "%.0flx", "lx", "[I, LC-R.2b-3] no observed format carries it"),
    ("irradiance", "%.1fW/m²", "W/m²", "[I, LC-R.2b-3]"),
    ("time", "%.0fmin", "min", "[I, LC-R.2b-3] for the suffix; the bases are [D]"),
    ("plain integers", "%d", "", "[D v17 p. 142-143 counts, p. 88 codes]"),
)


@pytest.mark.parametrize(("category", "lox_format", "unit", "source"), UNIT_CATEGORIES)
def test_the_unit_category_table_is_pinned_once_for_both_layers(
    category: str, lox_format: str, unit: str, source: str
) -> None:
    """§5.4 / improvement 2: the unit text of each category, read off the format text."""
    assert source  # every row carries its tag or LC id, so an unsourced cell is a test failure
    assert units.parse_format(lox_format).unit == unit, f"{category}: {lox_format!r}"


def test_a_bare_degree_on_a_non_temperature_value_follows_the_device_and_asks_a_question() -> None:
    """§5.3 replaces a bare ``°`` with the caller's temperature unit — even on a coordinate.

    The §5.4 coordinate row wants a bare ``°`` and marks it ``[I, LC-R.2b-3]``: no
    allowed source shows a coordinate format, so the census decides whether such
    a format exists at all.  This test pins today's pinned rule and names the
    tension, so a census that finds ``%.5f°`` on a longitude format reopens SR-5.3
    instead of silently shipping ``47.61528°C`` for a location.
    """
    assert units.clean_unit("%.5f°", units.TemperatureUnit.CELSIUS) == "°C"
