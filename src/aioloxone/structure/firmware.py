"""Firmware version normalisation and the supported floor.

Ported from the PyLoxone fork at ``d266d8e`` (``helpers.py:392-500``):
the version arrives either as a list of numeric parts (``["7", "1", "0",
"28"]``) or as the finished string (``"7.1.0"``), depending on Miniserver
generation [O]. The structure file itself carries no firmware field on
firmware 17 [O, R4 §2.4] — the top-level ``softwareVersion`` is legacy [O,
old forks] and ``jdev/cfg/apiKey`` is the live source; these helpers accept
whatever a caller hands them and never guess.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Final

__all__ = [
    "LOXONE_EPOCH_SECONDS",
    "MINIMUM_SUPPORTED_FIRMWARE",
    "loxone_timestamp",
    "meets_minimum_firmware",
    "parse_firmware_version",
    "software_version_string",
]

#: Loxone's internal epoch: 2009-01-01T00:00:00Z, in Unix seconds [O].
#: The Message Center's ``changed`` state counts *milliseconds* since it,
#: unlike entry timestamps which are plain Unix seconds (fork ``helpers.py:407-414``).
LOXONE_EPOCH_SECONDS: Final = 1230768000

#: Floor of the JSON websocket protocol (public-key tokens,
#: ``jdev/websocket/api/*``, token commands): introduced with firmware
#: 7.0.0 [O, fork CORE-30; whether 7.0.x exactly serves everything the
#: library uses is unverified — the fork flagged it, kept as a comment].
MINIMUM_SUPPORTED_FIRMWARE: Final[tuple[int, ...]] = (7, 0, 0)


def software_version_string(version: object) -> str:
    """Normalise a Loxone ``softwareVersion`` to a dot-joined string (CORE-16).

    ``None`` and empty stay ``""``; a string is stripped, a list is joined
    (the fork's old ``"".join``-over-a-string bug turned ``"7.1.0"`` into
    ``"7.1.0"`` with dots between every character — ``helpers.py:392-405``).
    """
    if version is None:
        return ""
    if isinstance(version, str):
        return version.strip()
    if isinstance(version, list | tuple):
        return ".".join(str(part) for part in version if part is not None and str(part) != "")
    return str(version)


def parse_firmware_version(version: object) -> tuple[int, ...] | None:
    """Normalise a ``softwareVersion`` to its numeric parts, or ``None``.

    Accepts the string form (``"7.1.0.28"``) and the list form
    (``["7", "1", "0", "28"]``) [O]. ``None`` — missing or any non-numeric
    part (``"7.1.0.beta"``) — lets callers tell "checked and fine" from
    "could not check at all" (fork ``helpers.py:457-481``).
    """
    parts: list[str]
    if isinstance(version, str):
        parts = version.split(".")
    elif isinstance(version, list | tuple):
        parts = [str(part) for part in version]
    else:
        return None
    if not parts:
        return None
    values: list[int] = []
    for part in parts:
        if not part.isdigit():
            return None
        values.append(int(part))
    return tuple(values)


def meets_minimum_firmware(
    version: object,
    minimum: tuple[int, ...] = MINIMUM_SUPPORTED_FIRMWARE,
) -> bool:
    """Whether ``version`` is at or above the supported floor (CORE-30).

    Compares the first three parts, padding missing ones with zero; newer
    majors count as supported. Unparseable or missing versions return
    ``True``: a repair must not fire for a version the caller could not
    verify (fork ``helpers.py:483-500``).
    """
    parsed = parse_firmware_version(version)
    if parsed is None:
        return True
    head = list(parsed[: len(minimum)])
    head.extend([0] * (len(minimum) - len(head)))
    return tuple(head) >= minimum


def loxone_timestamp(value: object) -> datetime | None:
    """Convert a Loxone-epoch millisecond counter to an aware UTC datetime.

    ``value`` counts milliseconds since :data:`LOXONE_EPOCH_SECONDS` [O, the
    Message Center's ``changed`` state]. Guards return ``None`` so a corrupt
    stream value cannot take a consumer down: non-numbers, bools,
    non-finite floats and values overflowing the platform range (fork
    ``helpers.py:423-445``).
    """
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not math.isfinite(value):
        return None
    try:
        return datetime.fromtimestamp(value / 1000 + LOXONE_EPOCH_SECONDS, UTC)
    except (OverflowError, OSError, ValueError):
        return None
