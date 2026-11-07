"""Time-base vectors, property round trips and the §9.4 domain rules.

Every case of ``docs/spec/vectors/timebase.json`` is loaded from the file and
run — no expected value is retyped here (§10.3). On top of the vectors,
``hypothesis`` drives the two round trips (§10.3: "for every encoder there is a
decoder and both are pinned") and the error contract of §9.4.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol.timebase import (
    EPOCH_2009_UTC,
    MINUTES_PER_DAY,
    from_loxone_local,
    from_unix,
    from_unix_ms,
    loxone_time_from_2009_epoch,
    loxone_time_to_2009_epoch,
    minutes_to_time_of_day,
    time_of_day_to_minutes,
    weather_entry_time,
)

VECTORS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors" / "timebase.json"


def _cases() -> list[dict[str, Any]]:
    """Every case of the timebase vector file."""
    document: dict[str, Any] = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = document["cases"]
    return cases


def _case_ids() -> list[str]:
    """Vector case ids, so a missing or renamed case fails by name."""
    return [str(case["id"]) for case in _cases()]


def _iso(moment: datetime) -> str:
    """Print an aware datetime the way the vector file prints instants."""
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _raises(reason: str, call: Any) -> None:
    """Assert a call raises the single protocol error type with this reason (§10.2)."""
    with pytest.raises(LoxoneProtocolError) as caught:
        call()
    assert caught.value.reason == reason


def test_vector_file_is_loaded_whole() -> None:
    """The suite runs the file, not a hand-picked subset — and names its families."""
    cases = _cases()
    assert len(cases) == len(_case_ids())
    families = {key for case in cases for key in case["given"]}
    assert families == {
        "from_2009_utc_seconds",
        "to_2009_utc_seconds",
        "minutes_since_midnight",
        "to_minutes_since_midnight",
        "unix_seconds",
        "weather_entry_time",
    }


@pytest.mark.parametrize("case_id", _case_ids())
def test_timebase_vector(case_id: str) -> None:
    """One vector case, run exactly as the file states it (§9, §9.2, §9.4)."""
    case = next(entry for entry in _cases() if entry["id"] == case_id)
    given: dict[str, Any] = case["given"]
    expect: Any = case["expect"]
    error = expect["error"] if isinstance(expect, dict) and "error" in expect else None

    if "from_2009_utc_seconds" in given:
        _check(lambda: _iso(loxone_time_from_2009_epoch(given["from_2009_utc_seconds"])), expect, error)
    elif "to_2009_utc_seconds" in given:
        moment = datetime.fromisoformat(given["to_2009_utc_seconds"])
        _check(lambda: loxone_time_to_2009_epoch(moment), expect, error)
    elif "minutes_since_midnight" in given:
        _check(lambda: minutes_to_time_of_day(given["minutes_since_midnight"]), expect, error)
    elif "to_minutes_since_midnight" in given:
        _check(lambda: time_of_day_to_minutes(given["to_minutes_since_midnight"]), expect, error)
    elif "unix_seconds" in given:
        _check(lambda: _iso(from_unix(given["unix_seconds"])), expect, error)
    elif "weather_entry_time" in given:
        _check(lambda: _iso(weather_entry_time(given["weather_entry_time"])), expect, error)
    else:  # pragma: no cover - guarded by test_vector_file_is_loaded_whole
        pytest.fail(f"unhandled vector family in {case_id}")


def _check(call: Any, expect: Any, error: str | None) -> None:
    """Compare a helper's result with the vector, or assert the vector's raise."""
    if error is not None:
        _raises(error, call)
        return
    assert call() == expect


def test_2009_epoch_is_the_utc_instant_of_the_base() -> None:
    """§9's base row: the helper's epoch is 2009-01-0T00:00:00Z, aware."""
    assert datetime(2009, 1, 1, tzinfo=UTC) == EPOCH_2009_UTC
    assert loxone_time_from_2009_epoch(0) == EPOCH_2009_UTC


def test_int32_and_uint32_ceilings_of_the_2009_base_are_reachable() -> None:
    """§9.1: the helper does not stop at the int32 line — the uint32 ceiling prints in 2145."""
    assert loxone_time_from_2009_epoch(2**31 - 1).year == 2077
    assert loxone_time_from_2009_epoch(2**32 - 1) == datetime(2145, 2, 7, 6, 28, 15, tzinfo=UTC)


def test_from_loxone_local_places_the_base_in_the_callers_zone() -> None:
    """§9's statistics row: seconds since 1.1.2009 **local**, both signs, caller-supplied zone."""
    east = timezone(timedelta(hours=2))
    assert from_loxone_local(0, east) == datetime(2009, 1, 1, tzinfo=east)
    assert from_loxone_local(-3600, east) == datetime(2008, 12, 31, 23, 0, tzinfo=east)


def test_unix_milliseconds_base() -> None:
    """§9's Unix-ms row (NFC dates): milliseconds, not seconds."""
    assert from_unix_ms(1_735_689_600_000) == datetime(2025, 1, 1, tzinfo=UTC)


def test_to_2009_epoch_refuses_a_naive_moment() -> None:
    """§9.2 pairs the conversion over *aware* datetimes; a naive one is refused (see §10.2)."""
    with pytest.raises(ValueError, match="aware"):
        loxone_time_to_2009_epoch(datetime(2025, 1, 1))


def test_minutes_out_of_range_names_the_value() -> None:
    """§9.4: the raise names the offending value; nothing is wrapped or clamped."""
    with pytest.raises(LoxoneProtocolError, match="1441"):
        minutes_to_time_of_day(1441)


def test_end_of_day_is_not_midnight() -> None:
    """§9.4: 1440 is the end of the day, so ``24:00`` and ``00:00`` are distinct renderings."""
    assert minutes_to_time_of_day(MINUTES_PER_DAY) == "24:00" != minutes_to_time_of_day(0)


@pytest.mark.parametrize("bad", ["25:00", "8:5", "abc", "", "08:00:30", "12-30"])
def test_malformed_time_of_day_raises_the_protocol_error(bad: str) -> None:
    """§9.4's reverse side accepts ``HH:MM`` only; anything else raises, never guesses."""
    _raises("minutes-out-of-range", lambda: time_of_day_to_minutes(bad))


@given(minutes=st.integers(min_value=0, max_value=MINUTES_PER_DAY))
def test_minutes_round_trip(minutes: int) -> None:
    """§10.3 round trip: every minute of the closed domain survives the pair."""
    assert time_of_day_to_minutes(minutes_to_time_of_day(minutes)) == minutes


@given(seconds=st.integers(min_value=-(2**31), max_value=2**32))
def test_2009_round_trip(seconds: int) -> None:
    """§10.3 round trip: the 2009-UTC pair is exact over the signed and unsigned ranges."""
    assert loxone_time_to_2009_epoch(loxone_time_from_2009_epoch(seconds)) == seconds


@given(seconds=st.integers(min_value=0, max_value=2**31))
def test_weather_entry_time_assumes_the_2009_base(seconds: int) -> None:
    """§9.1: the [I] helper is the 2009-UTC reading; the raw value stays raw elsewhere."""
    assert weather_entry_time(seconds) == loxone_time_from_2009_epoch(seconds)


@given(seconds=st.integers(min_value=0, max_value=2**32))
def test_from_2009_never_raises_on_the_unsigned_range(seconds: int) -> None:
    """§9.3: a far-future clock produces a far-future datetime, not an error."""
    assert loxone_time_from_2009_epoch(seconds) > EPOCH_2009_UTC - timedelta(seconds=1)


#: Every raise site of this module: call, machine reason, message opening (§9.4).
RAISES: list[tuple[Any, str, str]] = [
    (lambda: minutes_to_time_of_day(1441), "minutes-out-of-range", "minutes-since-midnight value '1441'"),
    (lambda: minutes_to_time_of_day(-1), "minutes-out-of-range", "minutes-since-midnight value '-1'"),
    (lambda: time_of_day_to_minutes("25:00"), "minutes-out-of-range", "minutes-since-midnight value '25:00'"),
    (lambda: time_of_day_to_minutes("8.30"), "minutes-out-of-range", "minutes-since-midnight value '8.30'"),
]


@pytest.mark.parametrize(("call", "reason", "message_prefix"), RAISES, ids=lambda v: str(v)[:32])
def test_every_raise_carries_a_reason_and_a_readable_message(call: Any, reason: str, message_prefix: str) -> None:
    """§9.4 + §10.2: the raise names the offending value, with a machine reason."""
    with pytest.raises(LoxoneProtocolError) as caught:
        call()
    assert caught.value.reason == reason
    assert str(caught.value).startswith(message_prefix)


#: Every converter that hands back a datetime, with a value that lands on a whole hour.
AWARE: list[tuple[str, Any, Any]] = [
    ("from_unix", from_unix, 315_532_800),
    ("from_unix_ms", from_unix_ms, 315_532_800_000),
    ("loxone_time_from_2009_epoch", loxone_time_from_2009_epoch, 3_600),
    ("from_loxone_local", lambda seconds: from_loxone_local(seconds, UTC), 3_600),
    ("weather_entry_time", weather_entry_time, 3_600),
]


@pytest.mark.parametrize(("name", "call", "value"), AWARE, ids=[name for name, _, _ in AWARE])
def test_every_datetime_that_leaves_this_module_is_aware_in_utc(name: str, call: Any, value: int) -> None:
    """§9.2 + §9.3: the layer never hands out a naive timestamp.

    A naive datetime is the one value a caller cannot place in time, and on a
    machine whose local zone is UTC a naive result still prints the same clock
    reading — so this pins the offset itself, not the string.
    """
    del name
    moment = call(value)
    assert moment.utcoffset() == timedelta(0)
    assert moment.tzinfo is not None


def test_a_naive_datetime_is_refused_by_name() -> None:
    """§9.4 + §10.2: the refusal says what arrived, because the caller has to fix their own value."""
    with pytest.raises(ValueError, match=r"^expected an aware datetime, got a naive one$"):
        loxone_time_to_2009_epoch(datetime(2009, 1, 1, 1, 0))


def test_the_weather_base_is_the_one_switch_point() -> None:
    """§9.1 + LC-A.3-3: a non-default base has to reach the conversion, not be restated.

    ``weather_entry_time`` is the single place the forecast epoch belief lives;
    if a caller-supplied base were dropped on the way, changing the belief for
    hardware would change nothing and LC-A.3-3 would look settled when it is not.
    """
    other_base = EPOCH_2009_UTC + timedelta(days=1)
    assert weather_entry_time(3_600) == EPOCH_2009_UTC + timedelta(hours=1)
    assert weather_entry_time(3_600, base=other_base) == other_base + timedelta(hours=1)
