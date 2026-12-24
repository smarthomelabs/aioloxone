"""Shared primitives for every controls family.

Three value readers, two argument gates and one formatter, each owned here so a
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
* :func:`whole_number_argument` is the counted side: a duration in seconds
  and a favourite-id slot are whole numbers, refused when they carry a
  fraction or name no number at all, and clamped only at their documented
  floor, so nothing is rounded into a value nobody asked for.
* :func:`format_wire_number` is the single number-formatting site of this
  layer — README §Numbers on the wire: decimal dot, shortest plain decimal,
  no exponent, no trailing ``.0``, no float noise. It is the flip point for
  **LC-R.2c-2** (whether every firmware accepts the dot, and the accepted
  separator inside ``hsv(...)``/``temp(...)`` arguments): one function, one
  edit, every builder in the layer follows.

The refusal of an argument that is not a number is written **once**, in
:func:`_command_number`, and every gate a wire-bound number passes through
calls it: :func:`number_argument` on the way in (before a clamp can rewrite
``inf`` into a domain bound), :func:`format_wire_number` on the way out (so no
builder can spell ``nan`` into a command even if it forgets the clamp), and
the families' own temperature and percent formatters, which validate by
calling :func:`number_argument` rather than by re-writing the check.
:func:`whole_number_argument` refuses on the same word with its own gate,
because a whole number of seconds must not detour through ``float`` at all.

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

import functools
import sys

from aioloxone._reading import as_number, as_whole_number, instant_number
from aioloxone.errors import ErrorReason, LoxoneArgumentError

__all__ = [
    "bits_of",
    "format_wire_number",
    "number_argument",
    "raw_bool",
    "raw_number",
    "whole_number",
    "whole_number_argument",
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


def _refuse_boolean(value: object) -> None:
    """Refuse a boolean argument, the one Python value that reads as a number.

    README §Value reading rule 2 says a boolean is not a number, and the wire
    must never see Python's spelling of one (``presence/True``).  Both command
    gates — :func:`number_argument` and :func:`whole_seconds_argument` — call
    this first, so the message and the refusal word are written once.
    """
    if isinstance(value, bool):
        msg = f"a boolean is not a command number: {value!r}"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)


def _command_number(value: object) -> float:
    """Return one command argument as a finite number, or refuse it.

    This is the single gate a wire-bound number passes on its way *in*, and it
    answers three questions at once: is this a number at all (a boolean is not
    one, numeric text is the number it spells — README §Value reading rules 2
    and 4, the same read the decoders use), can a float hold it (a magnitude
    beyond the float range names no domain), and is it finite?  ``nan``,
    ``±inf``, a container, ``None`` and junk text all refuse with
    ``LoxoneArgumentError`` and the spec's own word for "this argument is not
    in the domain", ``argument_out_of_range`` (README §Arguments out of
    range).

    A clamp cannot rescue a non-number — ``nan`` compares false against every
    bound, so clamping hands it through unchanged, and ``±inf`` is silently
    rewritten into whichever bound it happens to hit — which is why the check
    runs before any bound, never inside one.  An integer past the
    interpreter's integer-string limit is refused there too, in either sign:
    the refusal message below must never spell a value the interpreter cannot
    spell (backlog L.5g item 3).
    """
    _refuse_boolean(value)
    _refuse_unspellable_integer(value)
    number = as_number(value)
    if number is None:
        msg = f"{_spellable(value)} is not a finite number"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
    return number


@functools.cache
def _digit_limit_threshold(limit: int) -> int:
    """Return ``10**limit``, the shortest integer the interpreter cannot spell.

    Both the gate that refuses such an integer and :func:`_spellable` compare
    a value against it, and building it costs an exponentiation of ``limit + 1``
    digits on every call — 58 µs of a command that carries an integer id, and
    the only measurable cost the L.5h changes add (review L.5h minor 5).  The
    limit itself is mutable (``sys.set_int_max_str_digits``), so the value is
    cached per limit rather than read once at import.
    """
    # ``int.__pow__`` answers Any (a negative exponent is a float), so the type
    # of the threshold is stated here rather than inferred.
    threshold: int = 10**limit
    return threshold


def _refuse_unspellable_integer(value: object) -> None:
    """Refuse an integer the interpreter cannot spell, in either sign.

    ``str()`` of an integer longer than ``sys.get_int_max_str_digits()``
    raises a bare ``ValueError``, so every gate that could hand such an
    integer to a builder's f-string refuses it here first, with the layer's
    own ``argument_out_of_range`` (review P.11e item 2, backlog L.5g item 2).
    A limit of ``0`` means the interpreter sets none, and nothing is refused.
    """
    if isinstance(value, int) and not isinstance(value, bool):
        limit = sys.get_int_max_str_digits()
        if limit and abs(value) >= _digit_limit_threshold(limit):
            msg = "an integer argument longer than the interpreter's integer-string limit"
            raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)


def _spellable(value: object) -> str:
    """Return a message-safe ``repr`` of *value* for refusal text.

    ``repr()`` of an integer past the interpreter's integer-string limit
    raises a bare ``ValueError``, so a refusal message never spells one: it
    names the value by its digit count and, when it is negative, by the sign
    in words rather than as a prefix on the same sentence, and spells anything
    else as ``repr`` (backlog L.5g item 3, review L.5g minor 6).  The
    threshold it compares against is built once per limit
    (:func:`_digit_limit_threshold`). A ``repr`` of its own may raise —
    nothing pins a class's ``__repr__`` — and a refusal must not leak that
    either: such a value is named by its type instead (backlog L.5m item 1).
    """
    if isinstance(value, int) and not isinstance(value, bool):
        limit = sys.get_int_max_str_digits()
        if limit and abs(value) >= _digit_limit_threshold(limit):
            name = "a negative integer" if value < 0 else "an integer"
            return f"{name} of more than {limit} digits"
    try:
        return repr(value)
    except Exception:  # noqa: BLE001 - a caller's own ``__repr__`` may raise anything; the refusal must not leak (backlog L.5m item 1)
        return f"<unprintable {type(value).__name__}>"


def _refuse_non_finite(value: float) -> float:
    """Return ``value`` when the wire can carry it, and refuse everything else.

    The refusal itself is written once, in :func:`_command_number`; this is its
    last-gate form, used by :func:`format_wire_number` so that a builder which
    skipped :func:`number_argument` still cannot spell ``nan``, ``inf`` or a
    boolean into a command.

    An ``int`` comes back as the ``int`` it is, so :func:`format_wire_number`
    can spell it from its own digits (review L.5c item 2). An integer is
    always finite, so it is never handed to :func:`math.isfinite`, which
    raises ``OverflowError`` for one beyond the float range (backlog L.5e,
    review P.11b item 2). An integer longer than the interpreter's
    integer-string limit (:func:`sys.get_int_max_str_digits`) cannot be
    spelled at all and is refused with ``argument_out_of_range`` instead of
    the bare ``ValueError`` ``str()`` would raise, in :func:`_refuse_unspellable_integer`
    (review P.11e item 2).
    """
    _refuse_boolean(value)
    _refuse_unspellable_integer(value)
    if isinstance(value, int):
        return value
    return _command_number(value)


def number_argument(value: object, *, minimum: float | None = None, maximum: float | None = None) -> float:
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
    :func:`_command_number` refuses it first.
    """
    argument = _command_number(value)
    if minimum is not None:
        argument = max(argument, minimum)
    if maximum is not None:
        argument = min(argument, maximum)
    return argument


def whole_number_argument(value: object, *, minimum: int | None = None, clamp: bool = False) -> int:
    """Return one whole-number command argument, clamped into its domain.

    A **duration** in a command path is seconds, and no family document states
    a fraction for one: the firmwares the live checks ran against take whole
    seconds, and a builder that rounded or truncated one would send a duration
    nobody asked for — ``90.5`` becoming ``90``, ``1e-13`` becoming the *stop*
    form ``0`` (README §Arguments out of range, the duration rule).  A counted
    slot is the same discipline: a favourite id, a mask or a sequence index has
    no fraction either, so ``playZoneFav/0.5`` must never be built.

    A value that is not a whole number — a fraction, ``nan``, both infinities,
    a boolean, text, a container, ``None`` — refuses with
    ``LoxoneArgumentError`` and ``argument_out_of_range``; nothing is
    converted silently.

    ``minimum`` is the documented floor, and ``clamp`` says what a value below
    it does: ``True`` moves it onto the floor, which is the documented
    behaviour of a duration's sign — a negative span *is* 0, `setTimer/0` is
    the stop form [D §Ventilation 6106-6107] — and ``False`` refuses, which is
    what a counted id below its range does: no caller may be handed
    `playZoneFav/1` when it asked for id 0 [README §Arguments out of range:
    scales clamp, enumerations refuse].

    An ``int`` is returned as it stands rather than through ``float``: a value
    larger than a float can count exactly keeps every digit, so ``2**53 + 1``
    does not lose its low bit on the way to the wire.  An ``int`` longer than
    the interpreter's integer-string limit refuses with ``argument_out_of_range``
    — but the clamp runs first, so a value the floor takes is never spelled:
    ``-(10**4300)`` is the floor, which is the stop form the duration rule
    asks for, and only what would reach the wire is refused (backlog L.5g
    items 2 and 3, review L.5g blocker 1).
    """
    _refuse_boolean(value)
    number = instant_number(value)
    if number is None or (isinstance(number, float) and not number.is_integer()):
        msg = f"{_spellable(value)} is not a whole number"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
    whole = int(number)
    if clamp and minimum is not None:
        whole = max(whole, minimum)
    _refuse_unspellable_integer(whole)
    if minimum is None or clamp:
        return whole
    if whole < minimum:
        msg = f"{_spellable(value)} is below {minimum}"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
    return whole


def format_wire_number(value: float) -> str:
    """Format ``value`` for a command argument (README §Numbers on the wire).

    Decimal dot, shortest plain decimal: no exponent, no trailing ``.0``
    (``22.0`` → ``22``) and no float noise (``21.500000000000004`` →
    ``21.5``).  An integer argument inside the float range is spelled from
    its own digits, not through the float format — a scene or output id past
    ``2**53`` keeps its exact integer on the wire, where the general format
    would round it into its neighbour (review L.5c item 2), and so does one
    beyond the float range, up to the interpreter's integer-string limit
    (longer is refused), which no finiteness check is asked about (backlog
    L.5e).  This is the only place this layer turns a number into wire text,
    so it is the one-line flip for **LC-R.2c-2** — and the last gate a number
    passes on its way to the wire, which is why it refuses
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
