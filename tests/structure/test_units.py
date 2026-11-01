"""Units from Loxone format strings, as Loxone Config actually writes them.

Fork sources ported: ``clean_unit`` table from
``tests/test_units_from_formats.py`` (fork ``helpers.py:635-654``) and
``temperature_unit_from_format`` (``climate.py:72-99``, PC-23). Loxone's own
temperature formats are ``%.1f°`` / ``%d°`` without C or F: the bare ``°``
means the *Miniserver's* unit, ``msInfo.tempUnit`` (0 °C / 1 °F [D]). The
unit is matched as whole tokens, never by ``"F" in fmt`` — upstream
``e9f0c71`` read ``%.1f°C Fußboden`` as Fahrenheit because of that
("do not copy" 4 of the 2026-10 gap review).
"""

from __future__ import annotations

import pytest

from aioloxone.structure import MsInfo, TemperatureUnit, clean_unit, parse_format, temperature_unit

C = TemperatureUnit.CELSIUS
F = TemperatureUnit.FAHRENHEIT


@pytest.mark.parametrize(
    ("fmt", "temperature_unit_default", "expected"),
    [
        ("%.1f°", "°C", "°C"),
        ("%d°", "°F", "°F"),
        ("%.1f °C", "°F", "°C"),  # an explicit unit wins
        ("<v.1>°C", "°C", "°C"),
        ("<v.1> kWh", "°C", "kWh"),
        ("%.3fkW", "°C", "kW"),
        ("%1.3fV", "°C", "V"),
        ("%fA", "°C", "A"),
        ("%.3f%%", "°C", "%"),
        ("plain text", "°C", "plain text"),  # no conversion at all: unchanged
    ],
)
def test_clean_unit_table(fmt: str, temperature_unit_default: str, expected: str) -> None:
    assert clean_unit(fmt, temperature_unit_default) == expected


@pytest.mark.parametrize(
    ("fmt", "temp_unit_code", "expected"),
    [
        ("%.1f°F", 0, F),  # explicit F beats the Miniserver unit
        ("F", 0, F),
        ("%.1f°C", 1, C),  # explicit C beats the Miniserver unit
        ("C", 1, C),
        ("℃", 1, C),
        ("%.1f°", 0, C),  # bare degree sign = the Miniserver's unit
        ("%.1f°", 1, F),
        ("%d°", 1, F),
        ("%.1f", 1, F),  # no unit at all: Miniserver unit
        ("", 1, F),
        (None, 1, F),
        (None, 0, C),
        ("%.1f°C Fußboden", 1, C),  # capital F in a label must NOT read as Fahrenheit
        ("%.1fF Fuß", 0, F),  # a whole F token is the unit even beside a label
        ("<v.1>°C", 1, C),
    ],
)
def test_temperature_unit(fmt: str | None, temp_unit_code: int, expected: TemperatureUnit) -> None:
    assert temperature_unit(MsInfo(temp_unit=C if temp_unit_code == 0 else F), fmt) == expected


def test_temperature_unit_without_ms_info() -> None:
    assert temperature_unit(None, "%.1f°") == C
    assert temperature_unit(None, None) == C


@pytest.mark.parametrize(
    ("fmt", "unit", "precision", "kind"),
    [
        ("%.1f °C", "°C", 1, "float"),
        ("%1.3fV", "V", 3, "float"),
        ("%d°", "°C", None, "integer"),  # bare ° resolved to the default unit
        ("%s", "", None, "text"),
        ("<v.1> kWh", "kWh", 1, "value"),
        ("<v> kWh", "kWh", None, "value"),
        ("%.3f%%", "%", 3, "float"),
        ("plain", "plain", None, "none"),
    ],
)
def test_parse_format(fmt: str, unit: str, precision: int | None, kind: str) -> None:
    info = parse_format(fmt)
    assert info.unit == unit
    assert info.precision == precision
    assert info.kind == kind
