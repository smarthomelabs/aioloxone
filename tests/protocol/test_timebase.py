"""Time base tests (WP-A.3): the single 2009-UTC epoch helpers.

[D] Seconds since 2009-01-01 00:00:00 UTC is the base of weather
``lastUpdate`` (and, from A.4, token ``validUntil``). Tested against a
fixed instant; the helpers never read a clock.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from aioloxone.protocol.timebase import (
    EPOCH_2009_UTC,
    from_loxone_local,
    from_loxone_utc,
    from_unix,
    from_unix_ms,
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


# --- WP-A.4: the remaining base doors -----------------------------------------
#
# The module docstring promises one named door per base. ``from_loxone_utc``
# is the token ``validUntil`` name; it must be the *same function* as the
# canonical A.3 helper, not a second implementation (orchestrator note).


def test_from_loxone_utc_is_the_same_helper_not_a_copy() -> None:
    assert from_loxone_utc is loxone_time_from_2009_epoch
    assert from_loxone_utc(0) == EPOCH_2009_UTC


def test_from_loxone_local_uses_zone_local_midnight_base() -> None:
    """[D] Daytimer-style bases count from 2009-01-01 00:00 *local* time."""
    vienna = ZoneInfo("Europe/Vienna")
    moment = from_loxone_local(0, vienna)
    assert moment.hour == 0
    assert moment.tzinfo == vienna
    # one hour later, across no DST boundary
    assert from_loxone_local(3600, vienna) == moment + timedelta(hours=1)
    # the same raw second lands at a different UTC instant per zone
    assert from_loxone_local(0, UTC) != from_loxone_local(0, vienna)


def test_from_loxone_local_rejects_bad_values() -> None:
    vienna = ZoneInfo("Europe/Vienna")
    with pytest.raises(ValueError, match="non-negative"):
        from_loxone_local(-1, vienna)
    with pytest.raises(ValueError, match="representable"):
        from_loxone_local(10**15, vienna)


def test_from_unix_and_milliseconds() -> None:
    assert from_unix(0) == datetime(1970, 1, 1, tzinfo=UTC)
    assert from_unix_ms(1_000) == datetime(1970, 1, 1, 0, 0, 1, tzinfo=UTC)
    assert from_unix(1_700_000_000) == datetime.fromtimestamp(1_700_000_000, UTC)


def test_from_unix_rejects_unrepresentable_values() -> None:
    with pytest.raises(ValueError, match="representable"):
        from_unix(10**15)
