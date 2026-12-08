"""Unspellable integers read as *no information* at every decode-side reader.

Backlog L.5k (review L.5i, "Left for a follow-up"): ``str()`` of an integer
past ``sys.get_int_max_str_digits()`` raises a bare ``ValueError``, and
``float()`` of an integer beyond the float range raises a bare
``OverflowError``.  :func:`~aioloxone._reading.render_text` handed such an
integer to ``str`` and leaked, with it every caller that renders through it;
the IRC daytimer's temperature reader handed it to ``float`` and leaked the
same way (the L.5i daytimer pattern: an
unreadable value answers ``None``, never a bare interpreter error).  An
unreadable value is *no information* [README §Value reading rule 3], so an
unspellable integer renders as the empty text like every other unreadable
value, and the values that render today keep their rendering.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any, Final

import pytest

from aioloxone._reading import render_text
from aioloxone.controls.daytimer import DaytimerEntry, IRCDaytimer
from aioloxone.controls.energy import (
    DEFAULT_FORMAT,
    PowerUnit,
    _load_definition,
    _managed_load_definition,
    meter_format,
)
from aioloxone.controls.system import _text_list
from aioloxone.structure.parse import parse_structure
from fixtures import make_control, new_object_id

#: The interpreter's integer-string limit, read once: ``10**limit`` costs a 4301-digit build.
STRING_LIMIT: Final[int] = sys.get_int_max_str_digits()

#: The shortest integer past that limit (``0`` when the interpreter sets no limit).
UNSPELLABLE_INTEGER: Final[int] = 10**STRING_LIMIT if STRING_LIMIT else 0

#: An integer beyond the float range: exact in Python, unspellable as a ``float``.
BEYOND_FLOAT: Final[int] = 10**400


def _power_unit_outputs(outputs: list[Any]) -> tuple[str, ...]:
    """Build one PowerUnit whose ``Outputs`` list carries *outputs*, and read the names."""
    file_uuid = new_object_id("lane/PowerUnit")
    entry = make_control("PowerUnit", name="lane", label="PowerUnit-lane", uuid=file_uuid, details={"Outputs": outputs})
    control = parse_structure({"controls": {file_uuid: entry}}).controls[file_uuid]
    assert isinstance(control, PowerUnit)
    return control.outputs


def _temperature_entry(value: Any) -> DaytimerEntry:
    """One decoded identifier-4 entry carrying *value*, the shape ``temperature_id_at`` reads."""
    return DaytimerEntry(mode=5, from_minutes=480, to_minutes=540, need_activate=0, value=value)


#: (site, the read, the module's unreadable answer, whether the row needs an integer-string limit)
ROWS: Final[tuple[tuple[str, Callable[[], object], object, bool], ...]] = (
    # The leak itself: render_text spells the integer and leaks the bare ValueError.
    ("render_text", lambda: render_text(UNSPELLABLE_INTEGER), "", True),
    ("render_text-negative", lambda: render_text(-UNSPELLABLE_INTEGER), "", True),
    # The callers, fixed by render_text alone.
    ("system._text_list", lambda: _text_list([UNSPELLABLE_INTEGER]), (), True),
    ("energy.meter_format", lambda: meter_format({"totalFormat": UNSPELLABLE_INTEGER}, "total"), DEFAULT_FORMAT, True),
    (
        "energy._load_definition",
        lambda: _load_definition({"id": 1, "name": UNSPELLABLE_INTEGER}),
        (1, "", 0),
        True,
    ),
    ("energy.PowerUnit.outputs", lambda: _power_unit_outputs([UNSPELLABLE_INTEGER]), ("",), True),
    (
        "energy._managed_load_definition",
        lambda: _managed_load_definition({"id": 1, "name": UNSPELLABLE_INTEGER}),
        (1, "", None, False),
        True,
    ),
    # The daytimer leak: float(10**400) raises OverflowError; the module's unreadable answer is None.
    (
        "daytimer.temperature_id_at",
        lambda: IRCDaytimer.temperature_id_at(_temperature_entry(BEYOND_FLOAT)),
        None,
        False,
    ),
    # The values that render today keep their rendering: no change for anything readable.
    ("render_text-keeps-int", lambda: render_text(21), "21", False),
    ("render_text-keeps-text", lambda: render_text("text"), "text", False),
    ("render_text-keeps-empty", lambda: render_text(None), "", False),
    ("system._text_list-keeps", lambda: _text_list(["a", 5]), ("a", "5"), False),
    ("energy.meter_format-keeps", lambda: meter_format({"actualFormat": 21}, "actual"), "21", False),
    (
        "energy.PowerUnit.outputs-keeps",
        lambda: _power_unit_outputs(["East (1)", ""]),
        ("East (1)", ""),
        False,
    ),
    (
        "energy._load_definition-keeps",
        lambda: _load_definition({"id": 1, "name": "Boiler"}),
        (1, "Boiler", 0),
        False,
    ),
    (
        "energy._managed_load_definition-keeps",
        lambda: _managed_load_definition({"id": 1, "name": "Boiler", "power": 2.3, "hasStatus": True}),
        (1, "Boiler", 2.3, True),
        False,
    ),
    ("daytimer.temperature_id_at-keeps", lambda: IRCDaytimer.temperature_id_at(_temperature_entry(3)), 3, False),
)


@pytest.mark.parametrize(("site", "read", "expected", "needs_limit"), ROWS, ids=[row[0] for row in ROWS])
def test_an_unspellable_integer_reads_as_no_information(
    site: str,
    read: Callable[[], object],
    expected: object,
    needs_limit: bool,  # noqa: FBT001
) -> None:
    """WP L.5k: every decode-side reader answers like the rest of its module, in words or empty text."""
    if needs_limit and not STRING_LIMIT:
        pytest.skip("this interpreter sets no integer-string limit")
    assert read() == expected, site
