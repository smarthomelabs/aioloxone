"""Loxone time bases — every conversion lives in exactly one named helper here.

The protocol mixes several epochs ([D] skill ``loxone-protocol``,
reference/framing-and-codes.md "Time bases"). This module is sans-I/O: it
never reads a clock — callers pass raw values in and get values out, so the
helpers are deterministic from recorded frames (AGENTS.md rule 4).

A.4 extended this module with the remaining base conversions —
:func:`from_loxone_utc` (the token ``validUntil`` base, an alias of
:func:`loxone_time_from_2009_epoch`, which stays the canonical
implementation), :func:`from_loxone_local` (seconds since 2009-01-01
*local* midnight), :func:`from_unix` and :func:`from_unix_ms`. They exist
so every base has exactly one named door; none of them re-implements a
conversion another helper already does.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, tzinfo

__all__ = [
    "EPOCH_2009_UTC",
    "from_loxone_local",
    "from_loxone_utc",
    "from_unix",
    "from_unix_ms",
    "loxone_time_from_2009_epoch",
    "loxone_time_to_2009_epoch",
]

#: [D] Seconds since 2009-01-01 00:00:00 UTC is the base of token
#: ``validUntil``, weather ``lastUpdate``, SpotPrice ``cycleFrom``, IRCv2
#: ``overrideEntries`` and Wallbox ``activeUntil`` (Communicating with the
#: Miniserver v16.0 / Structure File v17; R4 §2.7, §2.13).
EPOCH_2009_UTC = datetime(2009, 1, 1, tzinfo=UTC)


def loxone_time_from_2009_epoch(seconds: int) -> datetime:
    """Convert raw seconds since 2009-01-01 UTC to an aware UTC datetime. [D].

    Raises ``ValueError`` for a value outside the range ``datetime`` can
    represent (negative raw values are refused: Loxone sends unsigned
    seconds).
    """
    if seconds < 0:
        msg = f"loxone time must be non-negative, got {seconds}"
        raise ValueError(msg)
    try:
        return EPOCH_2009_UTC + timedelta(seconds=seconds)
    except OverflowError as exc:
        msg = f"loxone time {seconds} is outside the representable datetime range"
        raise ValueError(msg) from exc


def loxone_time_to_2009_epoch(moment: datetime) -> int:
    """Convert an aware datetime to whole seconds since 2009-01-01 UTC. [D].

    Raises ``ValueError`` for a naive datetime or one before the epoch.
    """
    if moment.tzinfo is None or moment.utcoffset() is None:
        msg = "loxone time conversion needs an aware datetime"
        raise ValueError(msg)
    delta = moment.astimezone(UTC) - EPOCH_2009_UTC
    seconds = int(delta.total_seconds())
    if seconds < 0:
        msg = "datetime is before the 2009-01-01 UTC epoch"
        raise ValueError(msg)
    return seconds


#: [D] Token ``validUntil`` counts seconds since 2009-01-01 UTC — the
#: same base :func:`loxone_time_from_2009_epoch` implements. The alias
#: exists so the base has the short, discoverable name next to the other
#: ``from_*`` doors; it is not a second implementation (WP-A.4).
from_loxone_utc = loxone_time_from_2009_epoch


def from_loxone_local(seconds: int, tz: tzinfo) -> datetime:
    """Convert seconds since 2009-01-01 00:00 *local* to an aware datetime. [D].

    Daytimer and schedule values use the Miniserver's local midnight on
    2009-01-01 as their base, unlike the UTC-based values (skill
    ``loxone-protocol``, reference/framing-and-codes.md "Time bases").
    ``tz`` is the Miniserver's zone (from the structure file); callers
    pass the clock value in, this module never reads one. Raises
    ``ValueError`` for negative or unrepresentable values.
    """
    if seconds < 0:
        msg = f"loxone local time must be non-negative, got {seconds}"
        raise ValueError(msg)
    epoch = datetime(2009, 1, 1, tzinfo=tz)
    try:
        return epoch + timedelta(seconds=seconds)
    except OverflowError as exc:
        msg = f"loxone local time {seconds} is outside the representable datetime range"
        raise ValueError(msg) from exc


def from_unix(seconds: float) -> datetime:
    """Convert Unix epoch seconds to an aware UTC datetime. [D].

    Raises ``ValueError`` for values ``datetime`` cannot represent.
    """
    try:
        return datetime.fromtimestamp(seconds, UTC)
    except (OverflowError, OSError, ValueError) as exc:
        msg = f"unix timestamp {seconds} is outside the representable datetime range"
        raise ValueError(msg) from exc


def from_unix_ms(milliseconds: float) -> datetime:
    """Convert Unix epoch milliseconds to an aware UTC datetime. [D].

    Some fields mix the two resolutions into one stream (skill
    ``loxone-protocol`` "Time bases"); the caller names which one it saw.
    """
    return from_unix(milliseconds / 1000)
