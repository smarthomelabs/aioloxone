"""Loxone time bases — every conversion lives in exactly one named helper here.

The protocol mixes several epochs ([D] skill ``loxone-protocol``,
reference/framing-and-codes.md "Time bases"). This module is sans-I/O: it
never reads a clock — callers pass raw values in and get values out, so the
helpers are deterministic from recorded frames (AGENTS.md rule 4).

A.4 extends this module with the token ``validUntil`` base (the same 2009
UTC epoch) and the per-base helpers it needs.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

__all__ = ["EPOCH_2009_UTC", "loxone_time_from_2009_epoch", "loxone_time_to_2009_epoch"]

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
