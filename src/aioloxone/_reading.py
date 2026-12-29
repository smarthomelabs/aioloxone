"""The shared value-reading rules, implemented once.

Control families, the structure model and the format layer all read the same
kinds of wire and structure values. README §Value reading fixes the rules for
them; this module is that section as code, so a rule has exactly one
implementation instead of one per module. Every function here is private to
the library: the pinned public interfaces do not gain anything.

Two families of rule live here:

* **Numbers** — :func:`as_number` (anything that can name a number),
  :func:`instant_number` (only what JSON already carries as one), and the two
  integral readers :func:`as_whole_number` and :func:`as_count` (which keeps a
  Python ``int`` intact because a bitmask must not detour through ``float``).
* **Text and flags** — :func:`text_or_empty`, :func:`render_text`,
  :func:`non_empty_text`, :func:`digital_state` and :func:`digital_flag`.

A boolean is never a number [README §Value reading rule 2], an unreadable value
is *no information* and never a guess or a zero [rule 3], a numeric string is a
number [rule 4], and the empty string reads as absent [rule 1].
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from typing import Final

__all__ = [
    "as_count",
    "as_number",
    "as_whole_number",
    "digital_flag",
    "digital_state",
    "instant_number",
    "json_depth_exceeded",
    "non_empty_text",
    "parse_json_text",
    "render_text",
    "text_or_empty",
    "text_or_none",
]


def as_number(value: object) -> float | None:
    """Return *value* as a finite float, or ``None`` when it names no number.

    Only :class:`int`, :class:`float` and :class:`str` can carry one: a
    boolean is not a number, a numeric string (trimmed) is one, and anything
    else — containers, ``Decimal``, anything with ``__float__`` — is *no
    information*. A value too large for a float, or a non-finite reading, is
    *no information* too [README §Value reading rules 2-4].
    """
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        reading = float(value.strip() if isinstance(value, str) else value)
    except (ValueError, OverflowError):
        return None
    return reading if math.isfinite(reading) else None


def instant_number(value: object) -> int | float | None:
    """Return *value* itself when it already is a number, ``None`` otherwise.

    This is the bool-before-number guard every numeric reader in the library
    needs, kept as one function: ``bool`` is checked first because it is a
    subclass of ``int`` [README §Value reading rule 2]. No parsing happens:
    text is not an instant number.
    """
    if isinstance(value, bool):
        return None
    return value if isinstance(value, (int, float)) else None


def as_whole_number(value: object) -> int | None:
    """Return *value* as an integer code, or ``None`` when it is not integral.

    A numeric string names its number; a float with a fractional part names no
    code [README §Value reading rules 2-4].
    """
    reading = as_number(value)
    if reading is None or reading != int(reading):
        return None
    return int(reading)


def as_count(value: object) -> int | None:
    """Return an integral *value* with a real ``int`` kept exactly.

    Like :func:`as_whole_number`, but an ``int`` is taken as it stands: going
    through ``float`` would drop the low bits of a large mask or counter, and
    bitmasks are read bit by bit [README §Value reading rule 2].
    """
    whole = instant_number(value)
    if isinstance(whole, int):
        return whole
    return as_whole_number(value)


def digital_state(value: object) -> bool | None:
    """Decode a digital wire value: a boolean is itself, zero is off, else none.

    Any readable number that is not zero reads as on [S — README §Value reading
    rule 2; inputs.md §Digital]; an unreadable value is *no information*.
    """
    if isinstance(value, bool):
        return value
    reading = as_number(value)
    return None if reading is None else reading != 0


def digital_flag(value: object) -> bool:
    """Like :func:`digital_state`, with *no information* reading as off.

    For surfaces that carry no unknown state: a value that cannot be read is
    not on, while ``false`` and ``0`` stay the fact that it is off
    [README §Value reading rule 1].
    """
    return digital_state(value) is True


def text_or_empty(value: object) -> str:
    """Return *value* when it is text, and the empty string otherwise."""
    return value if isinstance(value, str) else ""


def render_text(value: object) -> str:
    """Render *value* as display text; bools and the unreadable render empty.

    Numbers render through :func:`str`, except an integer past the interpreter's
    integer-string limit, which is unreadable and renders empty; everything that
    is not text or a number carries no text at all
    [README §Value reading rules 1-3].
    """
    if isinstance(value, str):
        return value
    whole = instant_number(value)
    if whole is None:
        return ""
    try:
        return str(whole)
    except ValueError:
        # An integer past the interpreter's integer-string limit cannot be
        # spelled; that is an unreadable value, and the empty text is this
        # module's answer for one.
        return ""


def text_or_none(value: object) -> str | None:
    """Return *value* when it is text, and ``None`` when the key carries none.

    Unlike :func:`non_empty_text` the empty string is a readable answer here:
    it is the value itself, not an absent key.
    """
    return value if isinstance(value, str) else None


def non_empty_text(value: object) -> str | None:
    """Return an optional text field, keeping *absent* apart from *empty*.

    The empty string is not a uid, a serial or a uuid, so it reads like the
    missing key [README §Value reading rule 1].
    """
    return value if isinstance(value, str) and value else None


_MAX_JSON_DEPTH: Final[int] = 1000


def json_depth_exceeded(value: object) -> bool:
    """Return whether a decoded JSON value exceeds the one nesting budget [P].

    The walk is iterative and treats a container cycle as excessive depth, so
    caller-supplied mappings cannot turn the policy into an unbounded loop.
    """
    pending: list[tuple[object, int]] = [(value, 0)]
    while pending:
        current, depth = pending.pop()
        if depth > _MAX_JSON_DEPTH:
            return True
        if not isinstance(current, Mapping | list | tuple):
            continue
        children = current.values() if isinstance(current, Mapping) else current
        pending.extend((child, depth + 1) for child in children)
    return False


def parse_json_text(raw: object) -> object | None:
    """Parse a JSON-text payload, pass an already-parsed value through.

    Malformed text, excessive nesting and container cycles are *no information*
    (``None``), never a partial guess (``README §Value reading rule 3``) [P].
    """
    if not isinstance(raw, str):
        return None if json_depth_exceeded(raw) else raw
    try:
        parsed: object = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    return None if json_depth_exceeded(parsed) else parsed
