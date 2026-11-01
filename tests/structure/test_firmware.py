"""Firmware version helpers and the Loxone epoch (ported tables, WP-A.8).

Fork sources: ``software_version_string`` (``helpers.py:392-405``, CORE-16),
``parse_firmware_version``/``meets_minimum_firmware`` (``helpers.py:457-500``,
CORE-30) and ``loxone_timestamp`` (``helpers.py:423-445``). The version
arrives as a part list or a finished string depending on the generation
[O]; the structure file itself has no firmware field on firmware 17 [O].
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from aioloxone.structure import (
    LOXONE_EPOCH_SECONDS,
    MINIMUM_SUPPORTED_FIRMWARE,
    loxone_timestamp,
    meets_minimum_firmware,
    parse_firmware_version,
    software_version_string,
)


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("7.1.0.28", (7, 1, 0, 28)),
        (["7", "1", "0", "28"], (7, 1, 0, 28)),
        ([7, 1], (7, 1)),
        ("7", (7,)),
        ("7.1.0.beta", None),
        ("", None),
        ([], None),
        (None, None),
        (5, None),  # not a version shape at all
    ],
)
def test_parse_firmware_version(version: object, expected: tuple[int, ...] | None) -> None:
    assert parse_firmware_version(version) == expected


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("7.0.0", True),
        (["7", "0", "0"], True),
        ("7.0", True),  # padded with zero
        ("6.9.9", False),
        ("6", False),
        ("8.0.0", True),  # newer majors are supported
        (None, True),  # cannot verify: do not fire the repair
        ("7.1.0.beta", True),
    ],
)
def test_meets_minimum_firmware(version: object, expected: bool) -> None:  # noqa: FBT001 - pytest parametrisation
    assert meets_minimum_firmware(version) is expected
    assert meets_minimum_firmware(version, MINIMUM_SUPPORTED_FIRMWARE) is expected


def test_software_version_string() -> None:
    assert software_version_string(["7", "1", "0", "28"]) == "7.1.0.28"
    assert software_version_string("7.1.0") == "7.1.0"  # CORE-16: NOT re-split into chars
    assert software_version_string(" 7.1.0 ") == "7.1.0"
    assert software_version_string(None) == ""
    assert software_version_string(["7", None, "1"]) == "7.1"
    assert software_version_string(170028) == "170028"


def test_loxone_timestamp() -> None:
    assert loxone_timestamp(0) == datetime(2009, 1, 1, tzinfo=UTC)
    assert LOXONE_EPOCH_SECONDS == 1230768000
    one_hour = datetime(2009, 1, 1, 1, tzinfo=UTC)
    assert loxone_timestamp(3_600_000) == one_hour
    assert loxone_timestamp(True) is None  # noqa: FBT003 - the bool guard IS the test
    assert loxone_timestamp("123") is None
    assert loxone_timestamp(float("inf")) is None
    assert loxone_timestamp(10**30) is None  # overflows the platform range
