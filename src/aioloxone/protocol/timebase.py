"""Time-base conversions for the stream: the layer converts, it never reads a clock.

``docs/spec/protocol.md`` §9 lists the bases this stream carries and gives each
base exactly one named, tested conversion helper (§9.2). Nothing in this module
calls ``datetime.now``/``time.time`` or any other clock: every value arrives as
an argument (§1.4, ``AGENTS.md`` rule 4).

The bases are stated once here — §10.5 forbids restating an epoch constant
anywhere else in the library.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta, tzinfo
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from typing import NoReturn

from aioloxone.errors import ErrorReason, LoxoneProtocolError

__all__ = [
    "EPOCH_2009_UTC",
    "MINUTES_PER_DAY",
    "from_loxone_local",
    "from_loxone_utc",
    "from_unix",
    "from_unix_ms",
    "loxone_time_from_2009_epoch",
    "loxone_time_to_2009_epoch",
    "minutes_to_time_of_day",
    "time_of_day_to_minutes",
    "weather_entry_time",
]

#: The 2009 base as a Unix timestamp: 2009-01-01T00:00:00Z = 1230768000.
#:
#: Two distinct readings share the "seconds since 1.1.2009" wording and must
#: not be confused (§9, §9.1):
#:
#: * **2009-01-01 00:00 UTC**, unsigned — weather ``lastUpdate`` [D v16 p. 22]
#:   and, with the UTC reading still [I], the token field ``validUntil``
#:   [D v16 p. 30, **LC-G.11-1** settles the timezone].
#: * seconds since 1.1.2009 in **Miniserver-local** time, both signs — the
#:   v1-era statistics stream; that base is owned by ``structure.md`` SR-2.5
#:   and is reached here only through :func:`from_loxone_local`.
_SECONDS_2009_UTC: Final = 1_230_768_000

#: 2009-01-01T00:00:00Z as an aware UTC datetime — the single 2009-UTC base
#: (§9, §10.5). Un-annotated like the interface snapshot carries it: the
#: inferred type is ``datetime``, so nothing is lost, and this module adds no
#: annotation the snapshot does not grant (WP-R.3 round 2, item 6).
EPOCH_2009_UTC = datetime(2009, 1, 1, tzinfo=UTC)

#: Minutes in a day. The daytimer ``from``/``to`` domain is closed at
#: ``0 .. MINUTES_PER_DAY`` inclusive, where 1440 is the *end* of the day
#: (§9.4).
MINUTES_PER_DAY: Final[int] = 1440

_HH_MM = re.compile(r"(?P<hours>\d{1,2}):(?P<minutes>\d{2})\Z")


def loxone_time_from_2009_epoch(seconds: int) -> datetime:
    """Convert seconds since 2009-01-01 00:00 UTC to an aware UTC datetime.

    ``docs/spec/protocol.md`` §9 (2009-UTC base) and §9.3: the whole unsigned
    range is accepted, so a ``uint32`` field at its ceiling prints in 2145 and
    a device configured with a far-future clock produces a far-future
    datetime rather than an error. Negative values are legal too and print
    before the epoch — the token field's sign is not stated by the document
    (§9.3), and the statistics base genuinely carries both signs.

    Vector family ``from_2009_utc_seconds`` in ``docs/spec/vectors/timebase.json``.
    """
    return EPOCH_2009_UTC + timedelta(seconds=seconds)


def loxone_time_to_2009_epoch(moment: datetime) -> int:
    """Convert an aware datetime to whole seconds since 2009-01-01 00:00 UTC.

    The reverse of :func:`loxone_time_from_2009_epoch`; the result may be
    negative for an instant before the epoch (§9.3). A naive datetime has no
    answer — this layer never supplies a local time zone to stand in for the
    caller's, so it refuses the argument instead of guessing [P].

    Vector family ``to_2009_utc_seconds``.

    Raises:
        ValueError: ``moment`` is naive. A caller bug, not a wire failure —
            §10.2 reserves :class:`~aioloxone.errors.LoxoneProtocolError` for
            the wire path, and ``contract-pending.md`` CG-G10-8 puts the named
            refusal class ``LoxoneArgumentError`` on the *command* path. That
            class derives from ``ValueError``, which is what is raised here until
            the errors lane adds it to this tree (WP-R.3 protocol report,
            BLOCKED-argument-error-1).
    """
    if moment.tzinfo is None or moment.utcoffset() is None:
        message = "expected an aware datetime, got a naive one"
        raise ValueError(message)
    return int((moment - EPOCH_2009_UTC).total_seconds())


#: Historical alias of :func:`loxone_time_from_2009_epoch` (kept by the
#: shipped interface; the UTC reading of the base is the same rule).
from_loxone_utc = loxone_time_from_2009_epoch


def from_loxone_local(seconds: int, tz: tzinfo) -> datetime:
    """Convert seconds since 1.1.2009 **in a Miniserver-local zone** to an aware datetime.

    The statistics-stream base of §9's table, which carries both signs; the
    rule for the stream itself lives in ``structure.md`` SR-2.5, and this
    function exists so that base has exactly one conversion helper (§9.2,
    §10.5). ``tz`` is supplied by the caller — this layer never reads a time
    zone from the environment.
    """
    return datetime(2009, 1, 1, tzinfo=tz) + timedelta(seconds=seconds)


def from_unix(seconds: float) -> datetime:
    """Convert Unix seconds to an aware UTC datetime (§9, Unix-seconds base).

    Which control fields carry this base is control semantics, owned by the
    controls spec; the conversion lives here so one base has one helper.
    """
    return datetime.fromtimestamp(seconds, UTC)


def from_unix_ms(milliseconds: float) -> datetime:
    """Convert Unix milliseconds to an aware UTC datetime (§9, Unix-ms base)."""
    return datetime.fromtimestamp(milliseconds / 1000, UTC)


def weather_entry_time(
    seconds: int,
    *,
    base: datetime = EPOCH_2009_UTC,
) -> datetime:
    """Convert a weather forecast entry's raw ``timestamp`` to an aware UTC datetime.

    **This is the [I] helper of §9.1 and §5.5**: the entry field's epoch is not
    documented, and this conversion assumes the same 2009-UTC base as the
    record's ``lastUpdate``. ``docs/spec/protocol.md`` keeps the raw value
    beside it (``WeatherEntry.timestamp_raw``) and **LC-A.3-3** decides the
    base against wall time before any consumer surfaces forecast times; this
    function is the single switch-point, and :func:`aioloxone.protocol.tables.weather_entry_time`
    forwards here rather than restating the belief (§10.5).

    Vector family ``weather-entry-time-*`` pins the conversion, not the belief.
    """
    return base + timedelta(seconds=seconds)


def minutes_to_time_of_day(minutes: int) -> str:
    """Render daytimer minutes-since-midnight as ``HH:MM``.

    ``docs/spec/protocol.md`` §9.4: the domain is **closed at 0-1440**, and
    1440 is the end of the day, so it prints as ``24:00`` — a distinct form
    from ``00:00``, because a ``to`` bound of 1440 means "up to and including
    the last instant of this day".

    Raises:
        LoxoneProtocolError: ``minutes`` is outside ``0 .. 1440``; the value is
            never wrapped modulo a day and never clamped (§9.4, §10.6 reason
            ``minutes-out-of-range``).
    """
    if not 0 <= minutes <= MINUTES_PER_DAY:
        _raise_minutes_out_of_range(str(minutes))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def time_of_day_to_minutes(text: str) -> int:
    """Parse an ``HH:MM`` time of day back to minutes since midnight.

    The reverse of :func:`minutes_to_time_of_day` (§9.4), including the
    end-of-day form ``24:00`` → 1440.

    Raises:
        LoxoneProtocolError: the text is not ``HH:MM``, or the value falls
            outside the closed domain — reason ``minutes-out-of-range``. A
            malformed spelling has no valid rendering either, so it is reported
            the same way; §9.4 names only the out-of-domain case
            (WP-R.3 protocol report, BLOCKED-minutes-1).
    """
    match = _HH_MM.match(text.strip())
    if match is None:
        _raise_minutes_out_of_range(text)
    total = int(match["hours"]) * 60 + int(match["minutes"])
    if not 0 <= total <= MINUTES_PER_DAY:
        _raise_minutes_out_of_range(text)
    return total


def _raise_minutes_out_of_range(value: str) -> NoReturn:
    """Raise the single protocol error type for a value outside §9.4's domain."""
    message = f"minutes-since-midnight value {value!r} is outside the domain 0..{MINUTES_PER_DAY}"
    raise LoxoneProtocolError(message, reason=ErrorReason.MINUTES_OUT_OF_RANGE)
