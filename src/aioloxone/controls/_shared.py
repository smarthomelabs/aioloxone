"""Shared primitives for every controls family.

Three value readers, one argument check and one formatter, each owned here so a
family file never re-invents them:

* :func:`raw_number` and :func:`raw_bool` implement
  ``docs/spec/controls/README.md`` §Value reading rules 1-4 — missing and
  zero are different facts, a boolean is not a number, an unreadable value
  is *no information* (never a guess, never zero), and a numeric string is
  the number it spells.
* :func:`whole_number` is the one read for anything a block counts in whole
  units — an output id, a scene number, a sequence index, a bit mask — and
  :func:`bits_of` is its mask spelling.  The "Bit n" numbering itself is
  README §Bit bases (a 1-based list decodes ``1 << (n - 1)``, open as
  **LC-A.12-2**) and belongs to the family that owns the mask, not to this
  read.
* :func:`number_argument` is the argument side of the same discipline:
  README §Arguments out of range puts continuous scales on the *clamping*
  side, so one function does the clamping for the whole layer — into whichever
  bounds the block published — and refuses a value that is not a finite number
  at all.
* :func:`format_wire_number` is the single number-formatting site of this
  layer — README §Numbers on the wire: decimal dot, shortest plain decimal,
  no exponent, no trailing ``.0``, no float noise. It is the flip point for
  **LC-R.2c-2** (whether every firmware accepts the dot, and the accepted
  separator inside ``hsv(...)``/``temp(...)`` arguments): one function, one
  edit, every builder in the layer follows.

The refusal of a non-finite argument is written **once**, in
:func:`_refuse_non_finite`, and both gates a wire-bound number passes through
call it: :func:`number_argument` on the way in (before a clamp can rewrite
``inf`` into a domain bound) and :func:`format_wire_number` on the way out (so
no builder can spell ``nan`` into a command even if it forgets the clamp).

Registration is *not* here.  README §Registration wants each family module to
register its own type names through one shared registry hook rather than edit a
list that another lane owns; the committed interface puts that hook in the
package — ``build_registry`` and ``AREA_MODULES`` in
``aioloxone/controls/__init__.py`` — and a family module registers by exporting
its ``TYPES`` tuple and nothing else.  One README sentence places the hook in
this file instead; that wording difference is with the owner (the lane report
carries it as a spec gap) and does not move the code.  What stays true either
way is the reason for the rule: this file holds value reads and the number
format, and nothing that decides which classes exist — so one family's
decoders never depend on another family's list.
"""

from __future__ import annotations

import math

from aioloxone._reading import as_number, as_whole_number
from aioloxone.errors import LoxoneArgumentError

__all__ = [
    "bits_of",
    "format_wire_number",
    "number_argument",
    "raw_bool",
    "raw_number",
    "whole_number",
]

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

    The rule itself is implemented once, in :func:`aioloxone._reading.as_number`.
    """
    return as_number(value)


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


def whole_number(value: object) -> int | None:
    """Read ``value`` as a whole number, or ``None`` when it carries none.

    The one read for every quantity a block counts in whole units — an output
    id, a scene number, a sequence index, a bit mask — so no family file can
    round an id or accept ``2.5`` as the third something.  The number rule is
    :func:`raw_number`'s, and a non-integral number is *no information* rather
    than a truncation (README §Value reading rule 3).  A negative integer is
    kept as sent — some states use ``-1`` as their own documented reading, and
    reinterpreting it here would delete that fact.

    The rule itself is implemented once, in :func:`aioloxone._reading.as_whole_number`.
    """
    return as_whole_number(value)


def bits_of(value: object) -> int | None:
    """Read ``value`` as a bit-mask integer, or ``None`` when it carries none.

    This is :func:`whole_number` under its mask name: a mask is a whole number
    and nothing more.  Which bit a mask position is (1-based ``1 << (n - 1)``
    by README §Bit bases, the single flip being **LC-A.12-2**) is decided by
    the family that owns the mask, not by this read.
    """
    return whole_number(value)


def _refuse_non_finite(value: float) -> float:
    """Return ``value`` when the wire can carry it, and refuse everything else.

    ``nan``, ``inf`` and ``-inf`` are not points on any documented domain:
    README §Value reading rule 3 already calls a non-finite number *no
    information* on the read side, and a command argument that is not a number
    is not a request the consumer can honour.  A clamp cannot rescue one
    either — ``nan`` compares false against every bound, so clamping hands it
    through unchanged, and ``±inf`` is silently rewritten into whichever bound
    it happens to hit.  A boolean is refused on the same ground: README
    §Value reading rule 2 says a boolean is not a number, and the wire must
    never see Python's spelling of one (``presence/True``).  So this refuses
    with ``LoxoneArgumentError`` and the spec's own word for "this argument is
    not in the domain", ``argument_out_of_range`` (README §Arguments out of
    range).

    This is the only place that refusal is written; :func:`number_argument`
    and :func:`format_wire_number` both call it, so it cannot be bypassed from
    either side.
    """
    if isinstance(value, bool):
        msg = f"a boolean is not a command number: {value!r}"
        raise LoxoneArgumentError(msg, reason="argument_out_of_range")
    if not math.isfinite(value):
        msg = f"{value!r} is not a finite number"
        raise LoxoneArgumentError(msg, reason="argument_out_of_range")
    return value


def number_argument(value: float, *, minimum: float | None = None, maximum: float | None = None) -> float:
    """Return one continuous-scale command argument, clamped into its domain.

    README §Arguments out of range splits command arguments in two and puts a
    scale — percent, position, brightness, hue — on the clamping side: the wire
    value is always inside the domain the document states, and an explicit
    ``0`` survives the clamp as ``0`` (owner decision N7).  Each family names
    its own domain and passes it in here, so the clamp is written once for the
    layer.

    A bound of ``None`` means the block never published that half of its
    domain, and the value passes that side unclamped — inventing a bound the
    block did not report would be a guess about hardware
    (``docs/spec/controls/inputs.md`` §Slider / ValueSelector).  A value that
    is not a finite number never reaches the clamp at all:
    :func:`_refuse_non_finite` refuses it first.
    """
    argument = _refuse_non_finite(value)
    if minimum is not None:
        argument = max(argument, minimum)
    if maximum is not None:
        argument = min(argument, maximum)
    return argument


def format_wire_number(value: float) -> str:
    """Format ``value`` for a command argument (README §Numbers on the wire).

    Decimal dot, shortest plain decimal: no exponent, no trailing ``.0``
    (``22.0`` → ``22``) and no float noise (``21.500000000000004`` →
    ``21.5``).  An integer argument inside the float range is spelled from
    its own digits, not through the float format — a scene or output id past
    ``2**53`` keeps its exact integer on the wire, where the general format
    would round it into its neighbour (review L.5c item 2).  The finiteness
    check before it still goes through :func:`math.isfinite`, so an integer
    beyond the float range is not covered.  This is the only place this layer turns a number
    into wire text, so it is the one-line flip for **LC-R.2c-2** — and the
    last gate a number passes on its way to the wire, which is why it refuses
    a non-finite argument too: a builder that skipped :func:`number_argument`
    must still never spell ``nan`` or ``inf`` into a command.
    """
    number = _refuse_non_finite(value)
    if isinstance(number, int):
        # An integer is already exact and finite; the general format below
        # spells it through a float and rounds the id (L.5c item 2).
        return str(number)
    if number == 0:
        # A signed zero must not reach the wire as "-0".
        return "0"
    shortest = f"{number:.{_WIRE_SIGNIFICANT_DIGITS}g}"
    if "e" in shortest or "E" in shortest:
        # Plain decimals only: widen a magnitude the general format writes
        # in exponent form, then trim the padding the fixed format adds.
        shortest = f"{number:.{_WIRE_SIGNIFICANT_DIGITS}f}".rstrip("0").rstrip(".")
    return shortest
