"""Private helpers shared by the A.10 area modules (shading, security, intercom).

Why this module exists (and why ``shading.py`` is not the shared home):
``structure/parse.py`` (WP-A.8) imported ``aioloxone.controls`` at module
level, and ``controls/__init__.py`` imports the area modules in
alphabetical order — so the first chain loaded is ``intercom -> shading``.
A module-level import of the registry deadlocked when
``aioloxone.controls`` was imported before ``aioloxone.structure``
(WP-A.10 fixed parse.py to import the registry lazily). Keeping the
shared decoders in this leaf module still gives one import graph with no
cross-area edges at module level, which keeps A.9's and this package's
area modules independent of each other's load order.

All helpers are tolerant by the parser policy: unreadable streamed values
never raise, they read as ``None`` so a consumer keeps its last known
value.
"""

from __future__ import annotations


def raw_number(value: object) -> float | None:
    """Decode a streamed value to a float, or ``None`` when unreadable.

    Streamed states arrive as strings [O]; ``bool`` is rejected because a
    flag state is not a number (as in the fork's ``window_monitor.py:90-96``).
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def raw_bool(value: object) -> bool | None:
    """Decode a streamed 0/1, true/false or JSON ``bool`` flag, or ``None`` when unreadable.

    A JSON ``true``/``false`` decodes to :class:`bool` itself (as the
    websocket framing hands it over [O]); numeric flags decode by
    ``!= 0``. Unreadable input stays ``None`` so the caller keeps its last
    known value.
    """
    if isinstance(value, bool):
        return value
    number = raw_number(value)
    if number is not None:
        return number != 0
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"true", "on", "yes"}:
            return True
        if text in {"false", "off", "no"}:
            return False
    return None


def bits_of(value: object) -> int | None:
    """Non-negative integer bitmask from any sane scalar, else ``None``."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    number = raw_number(value) if isinstance(value, str | float) else None
    if number is None or number < 0:
        return None
    return int(number)
