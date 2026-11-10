"""Shared primitives for every controls family.

Three decoders and one formatter, each owned here so a family file never
re-invents them:

* :func:`raw_number` and :func:`raw_bool` implement
  ``docs/spec/controls/README.md`` §Value reading rules 1-4 — missing and
  zero are different facts, a boolean is not a number, an unreadable value
  is *no information* (never a guess, never zero), and a numeric string is
  the number it spells.
* :func:`bits_of` is the integer read behind a bit-mask state; the
  "Bit n" numbering itself is README §Bit bases (a 1-based list decodes
  ``1 << (n - 1)``, open as **LC-A.12-2**) and belongs to the family that
  owns the mask, not to this read.
* :func:`format_wire_number` is the single number-formatting site of this
  layer — README §Numbers on the wire: decimal dot, shortest plain decimal,
  no exponent, no trailing ``.0``, no float noise. It is the flip point for
  **LC-R.2c-2** (whether every firmware accepts the dot, and the accepted
  separator inside ``hsv(...)``/``temp(...)`` arguments): one function, one
  edit, every builder in the layer follows.

:func:`declare_types` is the registry hook of README §Registration: each
family module registers its own Loxone type names by calling it, so
importing a family module is what makes its types resolvable and no lane
ever edits another lane's file to add a line.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aioloxone.structure.model import Control

__all__ = ["bits_of", "declare_types", "format_wire_number", "raw_bool", "raw_number"]

#: Words a digital state may spell instead of a number.  This spelling is
#: the decoder's own contract; no Loxone document defines them [D absence],
#: so they live here once rather than in each family file.
_ON_WORDS = frozenset({"on"})
_OFF_WORDS = frozenset({"off"})

#: Decimal digits kept before a value is written to the wire.  Twelve is
#: fewer than ``float.__repr__`` keeps, so accumulated float noise
#: (``21.500000000000004``) collapses to the decimal the consumer meant
#: while every value a Loxone argument realistically carries still round
#: trips (README §Numbers on the wire).
_WIRE_SIGNIFICANT_DIGITS = 12


def raw_number(value: object) -> float | None:
    """Read ``value`` as a number, or ``None`` when it carries none.

    A number is returned as :class:`float`; a string that parses as one is
    the number it spells, trimmed of surrounding space (README §Value
    reading rule 4 — ``"0"`` is the number ``0``, not "no value").  A
    boolean is never a number (rule 2), ``None``, a container, a blank or
    non-numeric string and a non-finite number carry no information
    (rule 3), and the read never guesses and never answers ``0.0`` for a
    value it could not read (rule 1).
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        number = float(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            number = float(text)
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(number):
        return None
    return number


def raw_bool(value: object) -> bool | None:
    """Read ``value`` as an on/off fact, or ``None`` when it says nothing.

    ``True``/``False`` pass through; a number is on when it is positive —
    positivity is the rule, and the documented value tables are 0/1 (README
    §Value reading rule 4; ``docs/spec/controls/inputs.md`` §Digital
    on/off).
    A numeric string decodes by the same number rule, so ``"0"`` is *off*
    and not "on because it is a non-empty string".  The words ``on`` and
    ``off`` mean what they say, any case, trimmed.  An empty string, junk
    text and every other shape are *no information*: the consumer keeps its
    previous state.
    """
    if isinstance(value, bool):
        return value
    number = raw_number(value)
    if number is not None:
        return number > 0
    if isinstance(value, str):
        word = value.strip().casefold()
        if word in _ON_WORDS:
            return True
        if word in _OFF_WORDS:
            return False
    return None


def bits_of(value: object) -> int | None:
    """Read ``value`` as a bit-mask integer, or ``None`` when it carries none.

    The read itself is only the integer: which bit a mask position is
    (1-based ``1 << (n - 1)`` by README §Bit bases, the single flip being
    **LC-A.12-2**) is decided by the family that owns the mask.  Numbers
    and numeric strings decode by :func:`raw_number`; a mask is counted in
    whole bits, so a non-integral number is no information rather than a
    truncation (README §Value reading rule 3).  A negative integer is kept
    as sent — some states use ``-1`` as their own documented reading, and
    reinterpreting it here would delete that fact.
    """
    number = raw_number(value)
    if number is None:
        return None
    if not number.is_integer():
        return None
    return int(number)


def format_wire_number(value: float) -> str:
    """Format ``value`` for a command argument (README §Numbers on the wire).

    Decimal dot, shortest plain decimal: no exponent, no trailing ``.0``
    (``22.0`` → ``22``) and no float noise (``21.500000000000004`` →
    ``21.5``).  This is the only place this layer turns a number into wire
    text, so it is the one-line flip for **LC-R.2c-2**.
    """
    if value == 0:
        # A signed zero must not reach the wire as "-0".
        return "0"
    shortest = f"{value:.{_WIRE_SIGNIFICANT_DIGITS}g}"
    if "e" in shortest or "E" in shortest:
        # Plain decimals only: widen a magnitude the general format writes
        # in exponent form, then trim the padding the fixed format adds.
        shortest = f"{value:.{_WIRE_SIGNIFICANT_DIGITS}f}".rstrip("0").rstrip(".")
    return shortest


def declare_types(*control_classes: type[Control]) -> tuple[type[Control], ...]:
    """Return the classes one family module registers, as its ``TYPES``.

    README §Registration: *"Each family module registers its own type names
    through the registry hook the shared module exposes: importing the family
    module is what makes its types resolvable, and no lane ever edits another
    lane's file to add a line."*  A family file therefore ends with
    ``TYPES = declare_types(...)``; :func:`aioloxone.controls.build_registry`
    collects those tuples into the single ``Loxone type -> class`` map the
    parser uses.

    Two mistakes are caught here rather than at first use: a class with an
    empty :attr:`~aioloxone.structure.model.Control.loxone_type` would
    register under the empty name (which means *do not visualise* [D Structure
    File v17 p. 15]), and one name declared twice inside the same module would
    leave the last declaration silently shadowing the first.

    Raises:
        ValueError: A class declares no type name, or two classes in this
            module declare the same one.
    """
    seen: dict[str, str] = {}
    for control_class in control_classes:
        name = control_class.loxone_type
        if not name:
            msg = f"control class {control_class.__name__} declares no loxone_type"
            raise ValueError(msg)
        if name in seen:
            msg = f"control type {name!r} declared twice in this module ({seen[name]}, {control_class.__name__})"
            raise ValueError(msg)
        seen[name] = control_class.__name__
    return control_classes
