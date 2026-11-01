"""Time base tests (WP-A.3): the single 2009-UTC epoch helpers.

[D] Seconds since 2009-01-01 00:00:00 UTC is the base of weather
``lastUpdate`` (and, from A.4, token ``validUntil``). Tested against a
fixed instant; the helpers never read a clock.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from aioloxone.protocol.timebase import (
    EPOCH_2009_UTC,
    loxone_time_from_2009_epoch,
    loxone_time_to_2009_epoch,
)


def test_epoch_constant() -> None:
    assert datetime(2009, 1, 1, 0, 0, 0, tzinfo=UTC) == EPOCH_2009_UTC


def test_zero_is_the_epoch() -> None:
    assert loxone_time_from_2009_epoch(0) == EPOCH_2009_UTC


def test_fixed_instant() -> None:
    """1 000 000 000 s after 2009-01-01T00:00Z is 2040-09-09T01:46:40Z."""
    assert loxone_time_from_2009_epoch(1_000_000_000) == datetime(2040, 9, 9, 1, 46, 40, tzinfo=UTC)


def test_roundtrip() -> None:
    moment = datetime(2026, 11, 1, 7, 30, tzinfo=UTC)
    assert loxone_time_from_2009_epoch(loxone_time_to_2009_epoch(moment)) == moment


def test_negative_raw_rejected() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        loxone_time_from_2009_epoch(-1)


def test_out_of_range_raw_rejected_as_value_error() -> None:
    with pytest.raises(ValueError, match="representable"):
        loxone_time_from_2009_epoch(10**15)


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValueError, match="aware"):
        loxone_time_to_2009_epoch(datetime(2026, 11, 1))


def test_before_epoch_rejected() -> None:
    with pytest.raises(ValueError, match="before the 2009"):
        loxone_time_to_2009_epoch(EPOCH_2009_UTC - timedelta(seconds=1))
