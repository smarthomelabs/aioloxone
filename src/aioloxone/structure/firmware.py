"""Firmware-version normalisation and the two clock bases this layer knows.

The structure document carries **no firmware field** on current firmware:
``msInfo`` is documented field-by-field and holds no version
[D Structure File v17 p. 9-11, absence, verified against v16], and a real
device file's ``msInfo`` carries none [O capture 2026-01-18].  The live
version source is the reachability reply of ``jdev/cfg/apiKey``
[D Communicating v16 p. 8, 10].  Generation classification comes from
``msInfo.miniserverType`` (SR-3.2), **never** from a version number (SR-2.4).

Spec: ``docs/spec/structure.md`` §2 — SR-2.1 (normalise a version value),
SR-2.2 (numeric parts), SR-2.3 (the supported floor, this library's own
decision), SR-2.4 (no version-based classification), SR-2.5 (the two clock
bases).  Vectors: ``structure-firmware.json``.

The two helpers over a counter are deliberately not interchangeable:
:func:`unix_timestamp` converts Unix seconds (the Message Center's
``changed`` state), and :func:`loxone_timestamp` converts a Loxone-epoch
counter — the seconds-since-2009 family [D Structure File v17 p. 19,
BinaryFormat].  SR-2.5's name map fixes that split in one place.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:  # annotations only: a version input is never iterated at runtime
    from collections.abc import Sequence

__all__ = [
    "LOXONE_EPOCH_SECONDS",
    "MINIMUM_SUPPORTED_FIRMWARE",
    "loxone_timestamp",
    "meets_minimum_firmware",
    "parse_firmware_version",
    "software_version_string",
    "unix_timestamp",
]

#: SR-2.5 item 1 [D Structure File v17 p. 19]: Loxone's internal clock base is
#: 2009-01-01T00:00:00Z, which is Unix second ``1230768000``.  The statistics
#: package owns the conversion of a stream value; this layer only keeps the
#: base named and single-sourced (§5.4's time-base list).
LOXONE_EPOCH_SECONDS: Final[int] = 1230768000

#: SR-2.3 [P built on D Communicating v16 p. 4, 29]: **this library's** floor,
#: not a Loxone statement.  JSON Web Tokens "have been introduced in version
#: 10.2", and JWT acquisition is the only token path ``docs/spec/auth.md``
#: §4.9 specifies, so the floor sits where JWT acquisition begins.  Earlier
#: milestones on the same page-sources (encryption since 7.4.4.14 [D p. 14],
#: command encryption since 8.1 [D p. 26], token authentication since 9.0 with
#: password authentication removed in 9.3 [D p. 4, 29]) sit below it and cannot
#: raise it.  Vectors: ``SR23-09`` pins the constant, ``SR23-10``/``SR23-11``
#: run the default-floor cases.
MINIMUM_SUPPORTED_FIRMWARE: Final[tuple[int, ...]] = (10, 2, 0)

#: SR-2.3: the comparison is on the first three parts of the version.
_FLOOR_PARTS = 3

#: SR-2.5 [policy, WP-F.9 S-49]: a fixed, platform-neutral accept/reject bound
#: so a corrupt stream value cannot take a consumer down — year 1 through the
#: end of year 9999 in Unix seconds.
_MIN_UNIX_SECONDS: Final[int] = -62135596800  # 0001-01-01T00:00:00+00:00
_MAX_UNIX_SECONDS: Final[int] = 253402300799  # 9999-12-31T23:59:59+00:00


def software_version_string(version: object) -> str:
    """Normalise a version value to a dotted string (SR-2.1).

    The shape claim is **[I, LC-R.2b-1]**: one generation is said to deliver
    the finished string and another the list of parts, but no allowed source
    carries a firmware field at all, so ``LC-R.2b-1`` names which generation
    sends which shape.

    Args:
        version: Anything a caller may have cached — ``None``, a string, a
            list or tuple of parts, or a single value.

    Returns:
        ``""`` for missing, empty, boolean and non-integer-number input; a
        string stripped of surrounding whitespace (never re-joined, which
        would interleave dots between characters); a list or tuple joined on
        ``.`` with ``None`` and empty parts skipped; an integer as plain
        base-10 text.  Float text is locale- and rounding-dependent, so a
        non-integer number is treated as *not a version* rather than rendered
        per-platform [policy, WP-F.9 S-49].
    """
    # SR-2.1 as one dispatch on the incoming shape. A bool must be refused
    # before the int case: bool is a subclass of int in Python (SR-2.2).
    match version:
        case None | bool():
            return ""
        case str():
            return version.strip()
        case list() | tuple():
            return ".".join(text for part in version if (text := _version_part(part)))
        case int():
            return str(version)
    return ""  # a float or any other object is not a version (SR-2.2, S-49)


def _version_part(part: object) -> str:
    """Return the text of one version part, ``""`` when it contributes none."""
    if part is None or isinstance(part, bool):
        return ""
    if isinstance(part, str):
        return part
    if isinstance(part, int):
        return str(part)
    return ""  # float text is platform-dependent, so such a part contributes nothing


def parse_firmware_version(version: object) -> tuple[int, ...] | None:
    """Return the numeric parts of a version value, or ``None`` (SR-2.2).

    Args:
        version: A dotted string, or a list/tuple of parts.  Any other input
            is *not checkable*.

    Returns:
        The integer tuple; ``None`` when the value is not checkable — empty
        input, a non-string non-list input, a part that is not pure ASCII
        digits, a boolean part, or a negative integer part.  A non-negative
        non-boolean integer part **is** an accepted part: the list shape of
        SR-2.1 carries numbers and a number part needs no text round trip
        [policy, WP-G.13 T-22].
    """
    parts: Sequence[object]
    if isinstance(version, str):
        parts = version.split(".") if version else ()
    elif isinstance(version, (list, tuple)):
        parts = version
    else:
        return None
    numbers: list[int] = []
    for part in parts:
        if isinstance(part, bool):
            return None
        if isinstance(part, int):
            if part < 0:  # a negative part fails the digits test: whole value unchecked
                return None
            numbers.append(part)
            continue
        if not isinstance(part, str) or not _is_digits(part):
            return None
        numbers.append(int(part))
    return tuple(numbers) if numbers else None


def _is_digits(text: str) -> bool:
    """Return whether ``text`` is a non-empty run of pure ASCII digits."""
    return bool(text) and all("0" <= char <= "9" for char in text)


def meets_minimum_firmware(version: object, minimum: tuple[int, ...] = MINIMUM_SUPPORTED_FIRMWARE) -> bool:
    """Return whether a version is at or above the supported floor (SR-2.3).

    The first three parts are compared, zero-padding the shorter side, and a
    newer major counts as supported.  **"Not checkable" counts as supported**
    — a repair must never fire for a version this layer could not verify.  A
    *missing* version never reaches this check: the transport requires the
    ``version`` field of the ``cfg/apiKey`` reply and fails the bootstrap
    before any floor decision (``docs/spec/transport.md`` §3.4).

    Args:
        version: The version value, in any shape SR-2.1 accepts.
        minimum: The floor to compare against; defaults to
            :data:`MINIMUM_SUPPORTED_FIRMWARE`.

    Returns:
        ``True`` when the version is at or above the floor or is not
        checkable.
    """
    parts = parse_firmware_version(version)
    if parts is None:
        return True  # SR-2.3: this layer fails open because it could not verify
    left = _padded(parts, len(minimum))
    right = _padded(minimum, len(parts[:_FLOOR_PARTS]))
    return left >= right


def _padded(parts: tuple[int, ...], length: int) -> tuple[int, ...]:
    """Return the first three parts of ``parts``, zero-padded to ``length``."""
    head = parts[:_FLOOR_PARTS]
    width = max(len(head), length)
    return head + (0,) * (width - len(head))


def loxone_timestamp(value: object) -> datetime | None:
    """Convert a Loxone-epoch counter to an aware UTC datetime (SR-2.5 item 1).

    The base is :data:`LOXONE_EPOCH_SECONDS` — 2009-01-01T00:00:00Z — the
    documented base of the binary statistics stream, "seconds since 1.1.2009
    in local Miniserver-time" [D Structure File v17 p. 19, BinaryFormat].
    This helper converts the *counter*; the "local Miniserver-time" half
    belongs to the statistics package, which owns the timezone question
    (``LC-A.8-2`` / ``LC-A.12-7``).  No vector pins this helper —
    ``structure-firmware.json`` pins the Unix-seconds side only — so the
    guard set and the bound are shared with :func:`unix_timestamp` [policy].

    Args:
        value: Seconds since the Loxone epoch.

    Returns:
        An aware UTC datetime, or ``None`` for a boolean, a non-number, a
        non-finite float, or a result outside the fixed bound of
        :func:`unix_timestamp`.
    """
    seconds = _guard_seconds(value)
    if seconds is None:
        return None
    return _to_datetime(LOXONE_EPOCH_SECONDS + seconds)


def unix_timestamp(value: object) -> datetime | None:
    """Convert Unix seconds to an aware UTC datetime (SR-2.5 item 2).

    The Message Center's ``changed`` state counts Unix seconds — the document
    says "Unixtimestamp when the the Systemstate entries have been modified
    the last time" [D Structure File v17 p. 14-15, same sentence in v16] — so
    this is the conversion of that value, not a 2009-base conversion (see
    :func:`loxone_timestamp` for that; SR-2.5's name map keeps the two apart,
    and the vector key ``unix_seconds`` maps here).

    Args:
        value: A numeric Unix-second value; fractional seconds keep their
            fraction where representable.

    Returns:
        An aware UTC datetime, or ``None`` — guards return *nothing*, never an
        error — for a boolean, a non-number, a non-finite float, or a value
        outside ``-62135596800`` to ``253402300799`` inclusive [policy: a
        fixed bound so every language renders the same accept/reject,
        replacing the earlier platform-dependent-datetime wording (WP-F.9
        S-49)].
    """
    seconds = _guard_seconds(value)
    if seconds is None:
        return None
    return _to_datetime(seconds)


def _guard_seconds(value: object) -> float | None:
    """Return ``value`` as finite seconds, or ``None`` when it is no value."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return None  # SR-2.5: booleans and non-numbers are guards, not errors
    if not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number


def _to_datetime(seconds: float) -> datetime | None:
    """Return an aware UTC datetime for in-bound Unix ``seconds``."""
    if not _MIN_UNIX_SECONDS <= seconds <= _MAX_UNIX_SECONDS:
        return None
    return datetime.fromtimestamp(seconds, UTC)
