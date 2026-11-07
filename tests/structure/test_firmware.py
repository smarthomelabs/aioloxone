"""Firmware normalisation and the two clock bases (``docs/spec/structure.md`` §2).

Every case of ``structure-firmware.json`` runs here through the projection the
vector file's own note names, plus the property tests that make the rules hard
rather than example-shaped: the ``software_version_string`` →
``parse_firmware_version`` round trip, the floor comparison against the same
tuple arithmetic the spec states, and the identity between the two clock
helpers that pins ``LOXONE_EPOCH_SECONDS`` as the only difference between them.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.structure import firmware

CASES: list[dict[str, Any]] = json.loads(
    (Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors" / "structure-firmware.json").read_text(
        encoding="utf-8"
    )
)["cases"]

NORMALISE = [case for case in CASES if "normalise" in case["given"]]
PARTS = [case for case in CASES if "parts" in case["given"]]
AT_LEAST = [case for case in CASES if "at_least" in case["given"]]
CONSTANT = [case for case in CASES if "minimum_constant" in case["given"]]
UNIX = [case for case in CASES if "unix_seconds" in case["given"]]

#: SR-2.5's fixed bound, widened a little so the property stays inside it.
_IN_BOUND = st.integers(min_value=-62135596000, max_value=253402300000)


def ids(cases: list[dict[str, Any]]) -> list[str]:
    """Vector ids, so a failing case names itself."""
    return [case["id"] for case in cases]


def test_every_vector_case_is_dispatched() -> None:
    """The harness dispatches every case — an undispatched key would pass silently."""
    assert len(NORMALISE) + len(PARTS) + len(AT_LEAST) + len(CONSTANT) + len(UNIX) == len(CASES)


def test_loxone_epoch_constant() -> None:
    """SR-2.5 item 1: the Loxone clock base is 2009-01-01T00:00:00Z [D v17 p. 19]."""
    assert firmware.LOXONE_EPOCH_SECONDS == 1230768000
    assert datetime.fromtimestamp(firmware.LOXONE_EPOCH_SECONDS, UTC).year == 2009


def test_minimum_floor_constant_is_three_parts() -> None:
    """SR-2.3: the floor is one named constant, ``(10, 2, 0)`` — not ``(7, 0, 0)``."""
    assert firmware.MINIMUM_SUPPORTED_FIRMWARE == (10, 2, 0)


@given(parts=st.lists(st.integers(min_value=0, max_value=99), max_size=5))
def test_normalised_list_parses_back_to_the_same_parts(parts: list[int]) -> None:
    """SR-2.1 and SR-2.2 are inverses for a list of non-negative integer parts."""
    text = firmware.software_version_string(parts)
    if parts:
        assert firmware.parse_firmware_version(text) == tuple(parts)
    else:
        assert text == ""
        assert firmware.parse_firmware_version(text) is None


@given(
    major=st.integers(min_value=0, max_value=40),
    minor=st.integers(min_value=0, max_value=20),
    patch=st.integers(min_value=0, max_value=20),
)
def test_floor_is_the_documented_tuple_comparison(major: int, minor: int, patch: int) -> None:
    """SR-2.3: at-or-above the floor is the first-three-part comparison, nothing else."""
    version = (major, minor, patch)
    assert firmware.meets_minimum_firmware(version) is (version >= firmware.MINIMUM_SUPPORTED_FIRMWARE)


@given(seconds=_IN_BOUND)
def test_loxone_timestamp_is_the_unix_helper_on_the_2009_base(seconds: int) -> None:
    """SR-2.5's name map: ``loxone_timestamp`` is the 2009 base, never the Unix one."""
    assert firmware.loxone_timestamp(seconds) == firmware.unix_timestamp(seconds + firmware.LOXONE_EPOCH_SECONDS)


@given(seconds=st.one_of(st.booleans(), st.none(), st.text(), st.floats(allow_nan=False, allow_infinity=False)))
def test_the_guards_return_nothing_never_an_error(seconds: object) -> None:
    """SR-2.5: guards return *nothing* — a corrupt value cannot take a consumer down."""
    result = firmware.unix_timestamp(seconds)
    assert result is None or isinstance(result, datetime)


@pytest.mark.parametrize("case", NORMALISE, ids=ids(NORMALISE))
def test_normalise_vector(case: dict[str, Any]) -> None:
    """SR-2.1: normalise a version value to a dotted string."""
    assert firmware.software_version_string(case["given"]["normalise"]) == case["expect"]


@pytest.mark.parametrize("case", PARTS, ids=ids(PARTS))
def test_parts_vector(case: dict[str, Any]) -> None:
    """SR-2.2: numeric parts, or *not checkable*."""
    parts = firmware.parse_firmware_version(case["given"]["parts"])
    assert (None if parts is None else list(parts)) == case["expect"]


@pytest.mark.parametrize("case", AT_LEAST, ids=ids(AT_LEAST))
def test_floor_vector(case: dict[str, Any]) -> None:
    """SR-2.3: the floor comparison, with and without an explicit floor."""
    given: Mapping[str, Any] = case["given"]
    floor = given.get("floor")
    result = (
        firmware.meets_minimum_firmware(given["at_least"], tuple(floor))
        if floor is not None
        else firmware.meets_minimum_firmware(given["at_least"])
    )
    assert result is case["expect"]


@pytest.mark.parametrize("case", CONSTANT, ids=ids(CONSTANT))
def test_floor_constant_vector(case: dict[str, Any]) -> None:
    """SR-2.3: ``SR23-09`` pins the constant itself."""
    assert list(firmware.MINIMUM_SUPPORTED_FIRMWARE) == case["expect"]


@pytest.mark.parametrize("case", UNIX, ids=ids(UNIX))
def test_unix_timestamp_vector(case: dict[str, Any]) -> None:
    """SR-2.5 item 2: the Message Center ``changed`` value is Unix seconds."""
    stamp = firmware.unix_timestamp(case["given"]["unix_seconds"])
    assert (None if stamp is None else stamp.isoformat()) == case["expect"]


def test_unix_timestamp_keeps_the_fraction() -> None:
    """SR-2.5: fractional seconds keep their fraction where representable."""
    assert firmware.unix_timestamp(1.5) == datetime.fromtimestamp(1.5, UTC)


def test_unix_timestamp_is_aware_utc() -> None:
    """SR-2.5: the result is an aware UTC datetime, compared as an instant."""
    stamp = firmware.unix_timestamp(1766016000)
    assert stamp is not None
    offset = stamp.utcoffset()
    assert offset is not None
    assert offset.total_seconds() == 0


def test_loxone_timestamp_beyond_the_bound_is_no_value() -> None:
    """The bound is shared: a counter that lands outside it returns nothing."""
    assert firmware.loxone_timestamp(253402300799) is None
    assert firmware.loxone_timestamp(True) is None  # noqa: FBT003 - the point is the bool


def test_meets_minimum_firmware_fails_open_only_because_it_cannot_verify() -> None:
    """SR-2.3: an unparsable value is *supported*; a parseable low one is not."""
    assert firmware.meets_minimum_firmware("10.2.0.beta") is True
    assert firmware.meets_minimum_firmware("9.9.9") is False


def test_a_number_version_part_is_kept_and_a_float_part_contributes_nothing() -> None:
    """SR-2.1: the list shape carries numbers; a float part is platform text and drops out."""
    assert firmware.software_version_string([14, 3, 9, 0]) == "14.3.9.0"
    assert firmware.software_version_string([14, 3, None]) == "14.3"
    # A part with no text is skipped, exactly as an empty part is (SR-2.1): the
    # float and the bool contribute nothing, they do not poison their neighbours.
    assert firmware.software_version_string([14, 3.5]) == "14"  # a float's text is platform-dependent
    assert firmware.software_version_string([14, True]) == "14"  # a bool is not a version part
    assert firmware.software_version_string([3.5, True]) == ""  # nothing left to join


def test_a_boolean_part_makes_the_version_uncheckable() -> None:
    """SR-2.2: ``True`` is not the part ``1``; one bad part makes the whole value uncheckable."""
    assert firmware.parse_firmware_version(["10", True]) is None
    assert firmware.parse_firmware_version(("14", 3, 9, 0)) == (14, 3, 9, 0)


@pytest.mark.parametrize("value", [None, True, "1766016000", [1766016000], float("nan"), float("inf")])
def test_a_value_that_is_no_counter_has_no_timestamp(value: object) -> None:
    """SR-2.5: a no-value is a guard, not an error — neither side of the epoch converts it."""
    assert firmware.unix_timestamp(value) is None
    assert firmware.loxone_timestamp(value) is None


def test_a_missing_part_is_zero_and_never_one() -> None:
    """SR-2.3: the floor compares the first three parts, **zero**-padded."""
    assert firmware.meets_minimum_firmware("9.9", minimum=(9, 9, 1)) is False
    assert firmware.meets_minimum_firmware("9.9.1", minimum=(9, 9, 1)) is True
    assert firmware.meets_minimum_firmware("10", minimum=(10, 2, 0)) is False


def test_only_the_first_three_parts_of_the_floor_enter_the_comparison() -> None:
    """SR-2.3: the floor is ``10.2.0`` — a fourth part of either side never decides."""
    assert firmware.meets_minimum_firmware("10.2.0.5", minimum=(10, 2, 0, 6)) is True
    assert firmware.meets_minimum_firmware("10.2", minimum=(10, 2, 0, 0)) is True
    assert firmware.meets_minimum_firmware("10.1.9.9", minimum=(10, 2, 0, 0)) is False
