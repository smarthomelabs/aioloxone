"""Lighting controls.

Families: ``LightControllerV2``, ``Dimmer``, ``EIBDimmer``, ``ColorPickerV2``,
``LightsceneRGB``, ``CentralLightController`` (plus
:class:`LightControllerSwitch`, the circuit-side view of the ``Switch``
sub-controls a light controller drives).  Behaviour comes from
``docs/spec/controls/lighting.md`` with the shared rules of
``docs/spec/controls/README.md``; anchors quote *Structure File* v17 (and v16
where a key changed spelling).
Three things hold across the whole file:
* A builder returns the **action segment only** (README §Command construction)
  — ``changeTo/ID12``, ``hsv(10,20,0)``, ``setBrightness/0`` — and clamps a
  continuous scale or refuses an enumeration miss, never both (README §Arguments
  out of range).
* A mood id is an opaque **text token** (§Mood ids are text tokens): every
  comparison runs on the normalised text, with no case folding and no ``int``
  coercion, and a command takes the token back verbatim.
* An explicit 0 % is a *value* — the brightness chain asks "was it supplied",
  never truthiness (owner decision N7, README §Value reading rule 1) — and it
  reaches the wire as 0, or as the documented ``off`` route where a bare 0
  would land inside the block's minimum dead-band.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from types import MappingProxyType
from typing import ClassVar, Final

from aioloxone._reading import parse_json_text
from aioloxone.errors import ErrorReason, LoxoneArgumentError
from aioloxone.redaction import hidden_repr
from aioloxone.structure.model import Control

from ._shared import (
    _spellable,
    bits_of,
    format_wire_number,
    number_argument,
    raw_number,
    whole_number,
    whole_number_argument,
)
from .inputs import Switch, digital_value_is_on

__all__ = [
    "ALL_ON_MOOD_ID",
    "CIRCUIT_LEVEL_STATES",
    "DEFAULT_MAX_KELVIN",
    "DEFAULT_MIN_KELVIN",
    "DEFAULT_TURN_ON_KELVIN",
    "OFF_MOOD_IDS",
    "TYPES",
    "CentralControlRef",
    "CentralLightController",
    "CentralLightControllerDetails",
    "CentralLightControllerStates",
    "ColorPickerV2",
    "ColorPickerV2Details",
    "ColorPickerV2States",
    "Dimmer",
    "DimmerDetails",
    "DimmerStates",
    "EIBDimmer",
    "HsvColor",
    "LightControllerSwitch",
    "LightControllerV2",
    "LightControllerV2Details",
    "LightControllerV2States",
    "LightsceneRGB",
    "LightsceneRGBDetails",
    "LightsceneRGBStates",
    "Mood",
    "PickerType",
    "TempColor",
    "color_temp_range",
    "hsv_command",
    "lcv2_circuit_level",
    "lcv2_is_on",
    "lcv2_mood_id",
    "lcv2_mood_is_off",
    "lcv2_plain_turn_on_command",
    "lightscene_active_scene_option",
    "lightscene_scene_command",
    "lightscene_scene_command_by_name",
    "lightscene_scene_lookup",
    "parse_color",
    "parse_mood_list",
    "percent_to_position",
    "plan_temp_turn_on",
    "plan_turn_on",
    "position_to_percent",
    "temp_command",
]

#: The bound on a scene id's canonical spelling when the interpreter sets no
#: integer-string limit of its own (``sys.get_int_max_str_digits() == 0``,
#: e.g. ``PYTHONINTMAXSTRDIGITS=0``): CPython's default limit, so an absurd
#: key is still skipped before its expansion (review L.5c-final item 1).
_UNLIMITED_SCENE_ID_DIGITS: Final[int] = 4300


def _scene_id_digit_limit() -> int:
    """Return the largest scene id spelling, in digits, read at call time.

    The interpreter's own integer-string conversion limit
    (:func:`sys.get_int_max_str_digits`, changeable at run time): an id
    spelled longer is no scene numbering this library addresses, and spelling
    it would raise exactly where reading the list must not — so the expansion
    is bounded before the conversion, not caught after (review L.5c item 4).
    ``0`` means the interpreter sets no limit; the bound then stays CPython's
    default instead of refusing every id.
    """
    return sys.get_int_max_str_digits() or _UNLIMITED_SCENE_ID_DIGITS


#: The documented off id ``"0"`` [D §LCV2 4161] and the field-known ``"778"``,
#: each **in both documented spellings** — the numeric text and the ``ID…``
#: token form the document uses for mood ids [D §LCV2 4104-4106].  A table
#: holding only the numeric spelling reads a project's ``ID0`` mood as *on*;
#: the ``ID`` forms and ``"778"`` are [I — **LC-A.9-1**, and **LC-F.12-3**
#: must record the real off/all-on tokens].
OFF_MOOD_IDS: Final[frozenset[str]] = frozenset({"0", "ID0", "778", "ID778"})

#: The "all on" mood: ``"777"``, compared together with its ``ID`` form the
#: same way the off table is (§Mood ids are text tokens) [I — LC-A.9-1; it
#: appears in real project mood lists and in no document].
ALL_ON_MOOD_ID: Final[str] = "777"

#: Which state carries a circuit's brightness, per circuit type [D §LCV2
#: Subcontrols 4218-4235].  ``EIBDimmer`` is a circuit with ``Dimmer``'s
#: ``position`` state: §Dimmer makes it exactly a ``Dimmer`` under another name
#: [R control-classes.md + I — the v17 list names only the three documented
#: types; **LC-A.9-8**].  A ``Switch`` circuit reads as 0 % or 100 %, ``Dimmer``,
#: ``EIBDimmer`` and ``ColorPickerV2`` pass their value through [S].  This
#: table is a capability table — pinned by test.
CIRCUIT_LEVEL_STATES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "Dimmer": "position",
        "EIBDimmer": "position",
        "ColorPickerV2": "color",
        "Switch": "active",
    }
)

#: Colour-temperature fallbacks: the documented v17 defaults [D §ColorPickerV2
#: 2185-2193].
DEFAULT_MIN_KELVIN: Final[int] = 2700
DEFAULT_MAX_KELVIN: Final[int] = 6500

#: The colour temperature to plan a turn-on with when neither the request nor
#: the block says [I default — **LC-A.9-2**].
DEFAULT_TURN_ON_KELVIN: Final[int] = 4000

#: The full-scale brightness used when no brightness was ever reported
#: [D §Turn-on planning; ``0 %`` is a value, so this fallback is reached only by
#: "nothing was reported", never by an explicit 0 (owner decision N7).
_DEFAULT_TURN_ON_BRIGHTNESS: Final[float] = 100.0

#: Prefix the export puts in front of a numeric mood id in its ``ID…`` tokens.
_ID_PREFIX: Final[str] = "ID"

_HSV_COMPONENTS: Final[int] = 3
_TEMP_COMPONENTS: Final[int] = 2

_HSV_RE: Final = re.compile(r"hsv\(([^)]*)\)", re.IGNORECASE)
_TEMP_RE: Final = re.compile(r"temp\(([^)]*)\)", re.IGNORECASE)


def _id_forms(token: str) -> frozenset[str]:
    """Return the two documented spellings of one mood id: ``7`` and ``ID7``.

    [D §LCV2 4104-4106 spells ids as ``ID…`` tokens while §LCV2 4161 and
    4198-4201 write the special ids as numbers; matching both is what keeps a
    token project from reading as *on* — **LC-A.9-1** / **LC-F.12-3**.]
    """
    return frozenset({token, f"{_ID_PREFIX}{token}"})


#: The off mood id the document names [D §LCV2 4161] — the light controller's
#: turn-off command is "changeTo/{this}".
_OFF_MOOD_ID: Final[str] = "0"


def lcv2_mood_id(value: object) -> str | None:
    """Normalise a mood id to its opaque **text token**, or ``None``.

    Mood ids are text, not numbers (§Mood ids are text tokens): the document
    spells them ``ID1, ID2..`` [D §LCV2 4104-4106] and reserves ``setmoodid``
    to renumber them [D §LCV2 4208-4210], while the special ids it writes as
    numbers (``0``, ``778``) mix into the same space.
    * a string passes through, trimmed, **case kept** (``" ID8 "`` → ``"ID8"``,
      ``"007"`` stays ``"007"`` — nothing coerces through ``int``, so a token
      cannot lose its identity inside the library);
    * an integer or an integral float becomes its shortest decimal text
      (``7``, ``7.0`` → ``"7"``), because the document's own off id is written
      as a number;
    * a boolean, a container, the empty or blank string, a non-integral float,
      ``None`` and anything else are **no information** [S — README §Value
      reading rules 1, 2 and 4].
    This is a type change from the merged ``int | None`` normaliser — the CG-G10
    ruling recorded in ``docs/spec/contract-pending.md``; the command side only
    widens (``int | str``).
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    number = whole_number(value)
    return None if number is None else str(number)


def lcv2_mood_is_off(mood_id: object) -> bool:
    """Whether a mood id is one of the off ids (:data:`OFF_MOOD_IDS`).

    The table is consulted on the normalised text, never arithmetic
    (§Mood ids are text tokens).  A token the table does not hold reads *not
    off* — unknown is unknown, never off and never a validation error.
    """
    token = lcv2_mood_id(mood_id)
    return token is not None and token in OFF_MOOD_IDS


def _levels_decide(levels: Iterable[float | None]) -> bool | None:
    """Decide on a brightness list: above zero is on, all-known-zero is off.

    An explicit ``0.0`` decides (README §Value reading rules 1 and 3); this
    is the shared rule of the circuit-level and master-level steps of
    :func:`lcv2_is_on`.
    """
    known = [level for level in levels if level is not None]
    return any(level > 0 for level in known) if known else None


def lcv2_is_on(
    active_moods: Iterable[object] | None,
    master_position: float | None,
    circuit_levels: Iterable[float | None],
) -> bool | None:
    """Decide a light controller's on-state, in this exact order (§On-state).

    1. **Mood axis** — a mood id outside the off set → on; a non-empty array
       holding only off ids → off.  The empty array ``[]`` and an array
       holding an id that will not normalise are both *no mood information*
       and fall through: ``[]`` is what the controller reports after the last
       mood ended, and an unreadable token must never assert "on".
    2. **Circuit levels** — any known level above 0 → on; at least one known
       level and all of them 0 → off (an explicit ``0.0`` decides, README
       §Value reading rules 1 and 3).
    3. **Master level** — the same rule on the master brightness.
    4. Nothing reported → ``None`` (no information).
    """
    if active_moods is not None:
        tokens = [lcv2_mood_id(mood_id) for mood_id in active_moods]
        if tokens and all(token is not None for token in tokens):
            return any(token not in OFF_MOOD_IDS for token in tokens)
    decision = _levels_decide(circuit_levels)
    if decision is None:
        decision = _levels_decide((master_position,))
    return decision


@dataclass(frozen=True, slots=True, kw_only=True)
class Mood:
    """One ``moodList`` entry: its id token, its name and the raw entry.

    ``raw`` keeps the remaining documented fields (``shortName``, ``t5``,
    ``static``, ``used``) [D §LCV2 4090-4124] without widening the public
    shape, and takes no part in equality or ``repr``.
    """

    id: str
    name: str
    raw: Mapping[str, object] = field(default=MappingProxyType({}), compare=False, repr=False)

    def __repr__(self) -> str:
        """Print the id; the name is project text and raw is a whole-document block."""
        return hidden_repr(self, ("id",))


def _mood_token_of(entry: object) -> str | None:
    """Return the id token of a mood list entry, a raw ``moodList`` mapping or a bare id."""
    if isinstance(entry, Mood):
        return entry.id
    if isinstance(entry, Mapping):
        return lcv2_mood_id(entry.get("id"))
    return lcv2_mood_id(entry)


def lcv2_plain_turn_on_command(mood_list: Iterable[Mood | Mapping[str, object]] | None) -> str:
    """Build the plain turn-on (no brightness, no colour requested).

    The document lists **no** ``on`` command for this type — moods are its only
    on/off vocabulary [D absence, §LCV2 Commands] — so the order is: play
    :data:`ALL_ON_MOOD_ID` (or that id's ``ID`` form, whichever the list
    actually holds) when the list has it; else the first mood outside the off
    table, in list order; else ``plus``, "Changes to the next mood"
    [I order — **LC-A.9-1**; the ``plus`` fallback itself is [D §LCV2
    4204-4207]].  A mood id the document never names (``99``) is not sent:
    only ids the list holds, or the documented fallback, leave this function.
    An element may be a :class:`Mood`, a raw ``moodList`` entry or a bare mood
    id — callers and the vectors hand over all three.
    """
    tokens = [token for entry in mood_list or () if (token := _mood_token_of(entry)) is not None]

    for spelling in sorted(_id_forms(ALL_ON_MOOD_ID)):
        # sorted() puts the documented numeric spelling ("777") before its
        # "ID777" token form, so a list holding both plays the numeric one.
        if spelling in tokens:
            return f"changeTo/{spelling}"
    for token in tokens:
        if token not in OFF_MOOD_IDS:
            return f"changeTo/{token}"
    return "plus"


def lcv2_change_mood_command(mood_ids: Iterable[object] | None, mood_id: int | str) -> str:
    """Build ``changeTo/{moodId}``, with the enumeration rule applied.

    ``changeTo/{moodId}`` is an **enumeration** (README §Arguments out of
    range): an id outside the block's mood list refuses with
    ``argument_out_of_range`` and never reaches the wire (`ctl-lt-025`),
    because an unknown id is indistinguishable from success without a
    read-back [O].  ``mood_ids`` is the block's mood list as the caller knows
    it (:meth:`parse_mood_list` of the ``moodList`` state, or the order lists);
    ``None`` means the caller has no list to check against, and then an
    otherwise valid token is allowed — unknown is unknown, never a validation
    error (§Mood ids are text tokens).
    A token is sent back **verbatim** (`ctl-lt-038`).  A token containing ``/``
    cannot come from the device's own list; rather than invent an escaping rule
    for a value no document shows, this refuses it [S].  The refusal spells the
    value message-safe, so an integer past the interpreter's integer-string
    limit refuses with the typed word instead of raising the interpreter's
    ``ValueError`` while writing its own message (review L.5h major 1).
    """
    token = lcv2_mood_id(mood_id)

    if token is None or "/" in token:
        msg = f"{_spellable(mood_id)} is not a mood id"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
    if mood_ids is not None and token not in {mood for entry in mood_ids if (mood := lcv2_mood_id(entry)) is not None}:
        msg = f"mood {token!r} is not in this controller's mood list"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
    return f"changeTo/{token}"


def _mood_entry(entry: object) -> Mood | None:
    """Read one ``moodList`` array element, or ``None`` when it is not a mood.

    An element survives when it is an object, its ``id`` normalises through
    :func:`lcv2_mood_id` **and** its ``name`` is text; a number, a list, a
    missing id, an id that is a boolean, and a nameless or number-named entry
    are all skipped rather than half-read [D §LCV2 4090-4124; the id and name
    requirement is [S] because the document describes the fields and never
    says what a partial entry means].
    """
    if not isinstance(entry, Mapping):
        return None
    token = lcv2_mood_id(entry.get("id"))
    name = entry.get("name")
    if token is None or not isinstance(name, str):
        return None
    return Mood(id=token, name=name, raw=MappingProxyType(dict(entry)))


def parse_mood_list(raw: object) -> tuple[Mood, ...]:
    """Parse the ``moodList`` JSON state into mood records, in list order.

    Accepts the streamed JSON text or an already-parsed list [D §LCV2
    4090-4124].  Every array element goes through :func:`_mood_entry`, and the
    tuple keeps the survivors **in array order** — the order is the list order,
    and the plain turn-on rule plays the first mood outside the off table
    (§Commands).  Unparseable JSON and a non-list are the empty tuple: no moods
    known, which the plain turn-on rule then answers with the documented
    ``plus`` fallback rather than a guess.
    """
    entries = parse_json_text(raw)

    if not isinstance(entries, list):
        return ()
    return tuple(mood for entry in entries if (mood := _mood_entry(entry)) is not None)


def _mood_ids_of(raw: object) -> tuple[str, ...] | None:
    """Parse a mood-id array state into tokens, or ``None`` for no information.

    One element that will not normalise drops the **whole** read: never one
    silently-dropped id, never an id that is not a token (§States and details).
    """
    entries = parse_json_text(raw)

    if not isinstance(entries, list):
        return None
    tokens: list[str] = []
    for entry in entries:
        token = lcv2_mood_id(entry)
        if token is None:
            return None
        tokens.append(token)
    return tuple(tokens)


def percent_to_position(percent: float, min_value: float, max_value: float) -> float:
    """Map a 0-100 percent request onto the block's own position scale.

    * ``percent == 0`` → ``0.0``: **zero is never rescaled**, so no 0 % request
      can land inside the block's minimum dead-band (owner decision N7); the
      builder then spells that 0 as ``off`` (§Dimmer) [I — **LC-G.14-1**];
    * otherwise ``min + percent x (max - min) / 100``, percent clamped to 0-100
      first, in exact arithmetic with **no rounding** in either direction — the
      shared shortest-form number rule is the only formatting step and rounding
      is the consumer's display concern [S];
    * an unusable ``min``/``max`` pair (the block reports one or neither, which
      the call site hands over as a degenerate range) passes the percent
      through unrescaled [S].

    A percent that is not a finite number is refused rather than mapped —
    :func:`number_argument` is that rule, shared with every other scale
    argument of this layer.
    """
    if percent == 0 and not isinstance(percent, bool):
        # The explicit-zero shortcut (N7) must not double as a bool bypass: a
        # boolean is not a number (README §Value reading rule 2) and reaches
        # the shared refusal below.
        return 0.0
    if max_value <= min_value:
        return number_argument(percent)
    clamped = number_argument(percent, minimum=0.0, maximum=100.0)
    return min_value + clamped * (max_value - min_value) / 100.0


def position_to_percent(position: float, min_value: float, max_value: float) -> float:
    """Map the block's position back onto 0-100 percent.

    * ``position <= min_value`` → ``0.0``: 0 % on the percent scale, **not an
      on/off verdict** — the on-state is ``position > 0`` (:func:`lcv2_is_on`),
      and a consumer that displays a level should floor a ``position > 0`` at
      its smallest non-zero step.  The rule rests on ``min`` being the smallest
      position the hardware reports while on (`ctl-lt-026`) [S + I —
      **LC-G.14-1**, the single flip point];
    * otherwise ``(position - min) x 100 / (max - min)``, clamped to 0-100, with
      no rounding;
    * an unusable ``min``/``max`` pair passes the position through [S].

    The read direction needs no argument check of its own: a ``position`` reaches
    here decoded, and :func:`~aioloxone.controls._shared.raw_number` already
    calls a non-finite number *no information* (README §Value reading rule 3),
    so there is no ``nan`` to refuse on this side of the rescale.
    """
    if position <= min_value:
        return 0.0
    if max_value <= min_value:
        return float(position)
    return min(max((position - min_value) * 100.0 / (max_value - min_value), 0.0), 100.0)


@dataclass(frozen=True, slots=True, kw_only=True)
class HsvColor:
    """A colour in the ``color`` state's own coordinates (hue 0-360, s/v 0-100)."""

    hue: float
    saturation: float
    value: float


@dataclass(frozen=True, slots=True, kw_only=True)
class TempColor:
    """A colour-temperature reading: brightness percent and kelvin."""

    brightness: float
    kelvin: int


def _color_parts(text: str, pattern: re.Pattern[str]) -> tuple[str, ...] | None:
    """Split a ``hsv(...)``/``temp(...)`` state into its comma-separated parts."""
    match = pattern.fullmatch(text.strip())
    if match is None:
        return None
    parts = tuple(part.strip() for part in match.group(1).split(","))
    return parts or None


def parse_color(raw: object) -> HsvColor | TempColor | None:
    """Parse a ``color`` state: ``hsv(h,s,v)`` or ``temp(brightness,kelvin)``.

    Spaces around the commas are tolerated on read — the document's own
    ``LightsceneRGB`` sample is spaced, ``hsv(0, 100, 100)``, while its command
    grammar is unspaced [D §ColorPickerV2 2203-2206, §LightsceneRGB 4260-4262].
    The read reports the numbers as sent; clamping belongs to the builders
    (README §Ranges and clamping: reads hide nothing).  Any other text, and any
    non-text payload, is no information.
    """
    if not isinstance(raw, str):
        return None
    hsv_parts = _color_parts(raw, _HSV_RE)
    if hsv_parts is not None:
        components = _numbers(hsv_parts, 3)
        if components is None:
            return None
        return HsvColor(hue=components[0], saturation=components[1], value=components[2])
    temp_parts = _color_parts(raw, _TEMP_RE)
    if temp_parts is not None and len(temp_parts) == _TEMP_COMPONENTS:
        brightness = raw_number(temp_parts[0])
        kelvin = whole_number(temp_parts[1])
        if brightness is not None and kelvin is not None:
            return TempColor(brightness=brightness, kelvin=kelvin)
    return None


def _numbers(parts: tuple[str, ...], count: int) -> tuple[float, ...] | None:
    """Every part as a number, or ``None`` unless there are exactly ``count``."""
    if len(parts) != count:
        return None
    found: list[float] = []
    for part in parts:
        number = raw_number(part)
        if number is None:
            return None
        found.append(number)
    return tuple(found)


def _kelvin_end(details: Mapping[str, object], keys: tuple[str, ...]) -> int | None:
    """First usable kelvin bound under ``keys`` in order, or ``None``.

    A bound is usable only as a whole number **above 0**: a zero, a negative,
    a fraction or a non-number under one key is no information, and the read
    falls through to the next key (§ColorPickerV2 kelvin range validity) [S].
    """
    for key in keys:
        number = whole_number(details.get(key))
        if number is not None and number > 0:
            return number
    return None


def _reported_kelvin_range(details: Mapping[str, object]) -> tuple[int | None, int | None]:
    """Return the usable reported kelvin bounds, ``None`` per end when none is usable.

    Each end reads ``TWMin``/``TWMax`` first, then the v16 ``minKelvin`` /
    ``maxKelvin`` (:func:`_kelvin_end`).  When the effective pair — each
    missing end standing in as its documented default — is not a range
    (``low >= high``), the whole report is rejected and both ends answer
    ``None``, so the consumer falls back to the defaults for both [S].
    """
    low = _kelvin_end(details, ("TWMin", "minKelvin"))
    high = _kelvin_end(details, ("TWMax", "maxKelvin"))
    effective_low = DEFAULT_MIN_KELVIN if low is None else low
    effective_high = DEFAULT_MAX_KELVIN if high is None else high
    if effective_low >= effective_high:
        return None, None
    return low, high


def color_temp_range(details: Mapping[str, object]) -> tuple[int, int]:
    """Return the picker's colour-temperature range, key fallbacks in this order.

    ``TWMin``/``TWMax`` (documented since 15.0) first, then the v16 spelling
    ``minKelvin``/``maxKelvin``, then the documented defaults 2700/6500 [D v17
    §ColorPickerV2 2185-2193; D v16 2175-2183; `ctl-lt-029`].  Which key a
    given firmware writes is unverified — **LC-A.9-2**, and reading both
    spellings is the reason that stays a field question rather than a bug.

    Validity (`ctl-lt-044`): each end accepts only a whole number above 0 and
    otherwise falls through to the next key, then to that end's default; a
    pair with ``low >= high`` is rejected and the defaults are used for both
    [S].  So the range this returns is always a real interval, and every kelvin
    clamped into it is a point on a picker's scale — clamping happens once,
    here.
    """
    low, high = _reported_kelvin_range(details)
    return (
        DEFAULT_MIN_KELVIN if low is None else low,
        DEFAULT_MAX_KELVIN if high is None else high,
    )


def _clamp_percent(value: float) -> float:
    """Clamp a 0-100 continuous scale, keeping an explicit 0 as 0.

    The clamp, the refusal of a non-finite argument and the "both bounds come
    from the document" rule are the shared layer's (:func:`number_argument`);
    this only names the domain README §Arguments out of range gives a percent.
    """
    return number_argument(value, minimum=0.0, maximum=100.0)


def _clamp_kelvin(kelvin: int, kelvin_range: tuple[int, int]) -> int:
    """Clamp a colour temperature into the picker's own reported range.

    Both bounds come from the document (:func:`color_temp_range`) and the
    shared clamp is the one that also refuses a non-finite argument: a clamp
    alone would rewrite ``+inf`` into the picker's maximum and hand ``nan``
    through untouched, so the picker would answer a value that is not a point
    on its scale (README §Arguments out of range).
    """
    low, high = kelvin_range
    return int(number_argument(kelvin, minimum=float(low), maximum=float(high)))


def hsv_command(hue: float, saturation: float, value: float) -> str:
    """Build ``hsv({hue},{saturation},{value})`` on the colour's own domain.

    Hue clamps to 0-360 and saturation and value each to 0-100 — the ``color``
    state's own domain, whose documented sample list carries
    ``hsv(200,100,100)`` [D §ColorPickerV2 2208, 2261-2262; `ctl-lt-039`].  The
    separator is the document's unspaced form; older field traffic with ``", "``
    is unverified as *required*, and the separator constant is the one-line flip
    under **LC-R.2c-2**.
    """
    return (
        f"hsv({format_wire_number(number_argument(hue, minimum=0.0, maximum=360.0))},"
        f"{format_wire_number(_clamp_percent(saturation))},"
        f"{format_wire_number(_clamp_percent(value))})"
    )


def temp_command(brightness: float, kelvin: int) -> str:
    """Build ``temp({brightness},{kelvin})`` [D §ColorPickerV2 2263-2264].

    Brightness clamps to 0-100; the kelvin argument is expected already clamped
    into the picker's range by the caller that knows it
    (:func:`color_temp_range` / :meth:`ColorPickerV2.command_temp`) — the
    document's own state example ``temp(100,4483)`` [D §ColorPickerV2 2203]
    carries no range of its own.  Both arguments are numbers on the way to the
    wire, so both pass the shared rules: a non-finite one is refused and the
    text is the shared shortest decimal.  Same separator note as
    :func:`hsv_command`.
    """
    argument = number_argument(kelvin)
    return f"temp({format_wire_number(_clamp_percent(brightness))},{format_wire_number(argument)})"


def _brightness_level(requested: float | None, last_known: float | None) -> float:
    """Return the brightness a turn-on carries: request → last known → full scale.

    The chain asks "was it supplied" — an explicitly requested **0 %** is kept
    and sent as 0, never dropped in favour of the last known brightness or the
    fallback (owner decision N7, README §Value reading rule 1; `ctl-lt-014`
    pins this) [I default — LC-A.9-2].
    """
    if requested is not None:
        return _clamp_percent(requested)
    if last_known is not None:
        return _clamp_percent(last_known)
    return _DEFAULT_TURN_ON_BRIGHTNESS


def plan_turn_on(
    *,
    current: HsvColor | TempColor | None = None,
    brightness_pct: float | None = None,
    request_hsv: HsvColor | None = None,
    request_kelvin: int | None = None,
    request_brightness_pct: float | None = None,
) -> str:
    """Build **exactly one** turn-on command for a colour circuit (§Turn-on).

    Precedence: an explicitly requested colour, then an explicitly requested
    temperature, then the current colour keeping its own coordinate system,
    then ``setBrightness/{level}`` — so a brightness-only call never emits
    nothing [I order — **LC-A.9-2**].  The brightness the command carries comes
    from :func:`_brightness_level` and **replaces the requested colour's own
    ``v``**; the brightness axis owns ``v`` in exactly one place (`ctl-lt-013`,
    `ctl-lt-014`).  Without a picker-specific range argument this clamps a
    temperature into the documented defaults.
    """
    level = _brightness_level(request_brightness_pct, brightness_pct)

    if request_hsv is not None:
        return hsv_command(request_hsv.hue, request_hsv.saturation, level)
    default_range = (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN)
    if request_kelvin is not None:
        return temp_command(level, _clamp_kelvin(request_kelvin, default_range))
    if isinstance(current, HsvColor):
        return hsv_command(current.hue, current.saturation, level)
    if isinstance(current, TempColor):
        return temp_command(level, _clamp_kelvin(current.kelvin, default_range))
    return f"setBrightness/{format_wire_number(level)}"


def plan_temp_turn_on(
    *,
    current: TempColor | None = None,
    brightness_pct: float | None = None,
    request_kelvin: int | None = None,
    request_brightness_pct: float | None = None,
    kelvin_range: tuple[int, int] = (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN),
) -> str:
    """Build a ``temp(...)`` turn-on, clamped into the picker's own range.

    The temperature is the requested kelvin, else the current temperature, else
    :data:`DEFAULT_TURN_ON_KELVIN`, and each is clamped into ``kelvin_range`` —
    a 2200-3000 K block must never receive 4000 (`ctl-lt-027`, `ctl-lt-028`)
    [I constant and clamp — **LC-A.9-2**; the clamp itself is [D]].  Brightness
    follows the same "was it supplied" chain as :func:`plan_turn_on`.
    """
    level = _brightness_level(request_brightness_pct, brightness_pct)

    if request_kelvin is not None:
        kelvin = request_kelvin
    elif current is not None:
        kelvin = current.kelvin
    else:
        kelvin = DEFAULT_TURN_ON_KELVIN
    return temp_command(level, _clamp_kelvin(kelvin, kelvin_range))


def _scene_number(value: object) -> int | None:
    """Read one ``sceneList`` key or ``activeScene`` value as a scene id, exactly.

    A scene id is a whole number, so it is read with exact integrality (review
    m23, L.5c item 2): no detour through a float may round a near-miss such as
    ``"1.0000000000000001"`` into scene 1, and a large id keeps its identity
    past ``2**53`` — every spelling is parsed through :class:`decimal.Decimal`,
    which carries an integer, a whole float and a whole-number text exactly.
    A value that is not a whole-number spelling names no scene, and one whose
    canonical spelling would exceed the interpreter's own integer-string limit
    is skipped before the conversion (L.5c item 4): reading the list must
    never raise on a key, however absurd.
    """
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        # ``from_float`` is the intentional exact conversion: the constructor
        # signals ``FloatOperation`` and raises where a caller's decimal
        # context traps it (review L.5c-final item 2).
        decimal = Decimal.from_float(value) if isinstance(value, float) else Decimal(value)
    except InvalidOperation:
        return None
    if not decimal.is_finite() or decimal != decimal.to_integral_value():
        return None
    if decimal.adjusted() + 1 > _scene_id_digit_limit():
        return None
    return int(decimal)


def _scene_lists(scene_list: object) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Split a ``sceneList`` into (ids, labels), order preserved.

    The document describes "an array of scene names" [D §LightsceneRGB
    4255-4256]; field deliveries have also carried an id → name mapping, so
    both shapes are accepted and the array is numbered from 1 in list order.
    Entries without a text label contribute nothing to either list.

    Mapping keys are read **with exact integrality** (review m23, L.5b
    item 2): a key that spells a whole number — ``"1.0"``, ``" 2"`` — is a
    tolerated spelling, not a delivery this library has observed, and is
    normalised to the canonical whole-number spelling the enumeration check
    of ``command_scene`` compares; a near-integer spelling such as
    ``"1.0000000000000001"`` is not exactly integral and names no scene, so
    it can never replace a valid scene's own label, and a key whose spelling
    would exceed the id limit is skipped before the conversion (L.5c item 4).
    Two spellings of one number keep the first label.
    """
    if isinstance(scene_list, Mapping):
        kept: dict[str, str] = {}
        for key, label in scene_list.items():
            number = _scene_number(key)
            if number is not None and isinstance(label, str):
                kept.setdefault(str(number), label)
        return tuple(kept), tuple(kept.values())
    if isinstance(scene_list, list | tuple):
        pairs = [(str(number), label) for number, label in enumerate(scene_list, start=1) if isinstance(label, str)]
        return tuple(str(number) for number, _ in pairs), tuple(label for _, label in pairs)
    return (), ()


def lightscene_scene_lookup(details: Mapping[str, object]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return the scene ids and labels a ``LightsceneRGB`` block offers, in order.

    Reads ``details.sceneList`` in either documented shape (see
    :func:`_scene_lists`); a missing or other-shaped list is two empty tuples,
    which is *no scenes known* rather than an error.
    """
    return _scene_lists(details.get("sceneList"))


def lightscene_active_scene_option(value: object, options: tuple[str, ...], raw_labels: tuple[str, ...]) -> str | None:
    """Return the label of the active scene, or ``None`` when it is not among them.

    ``value`` is the decoded ``activeScene`` number, ``options`` and
    ``raw_labels`` the parallel pair from :func:`lightscene_scene_lookup`.
    The number is read like a ``sceneList`` key, with exact integrality
    (review L.5c item 2): an id given as an integer or as text keeps its
    identity past ``2**53``, so the label of scene 9007199254740993 is not
    the label of the neighbour its float spelling rounds into.  A float
    input — a value-table state is one — carries only what the float holds.  An active scene the list does not name is
    *no information* — no label is invented for it.
    """
    number = _scene_number(value)

    if number is None:
        return None

    text = str(number)
    if text not in options:
        return None
    index = options.index(text)
    return raw_labels[index] if index < len(raw_labels) else None


def lightscene_scene_command(scene_number: int) -> str:
    """Activate a scene by **number** — the documented argument [D §LightsceneRGB 4268-4269].

    A scene id is an **enumeration** of whole numbers (README §Arguments out of
    range), so the argument passes the layer's counted gate before anything
    else looks at it: a value that is not a whole number — text, a fraction,
    ``nan``, an infinity, a boolean, a container — refuses with
    ``argument_out_of_range`` instead of reaching the wire, and a negative
    number belongs to no numbering this document knows, so it refuses on the
    same word (backlog L.5e: the bare sign check used to raise a ``TypeError``
    for a text argument and spell a fraction onto the wire).  The library does
    not know the block's scene list from ``details`` alone, so membership is
    the caller's view (:meth:`LightsceneRGB.scene_options`).
    """
    whole = whole_number_argument(scene_number, minimum=0)
    return format_wire_number(whole)


def lightscene_scene_command_by_name(name: str) -> str:
    """Return the by-name spelling of the same command — the flip side of LC-A.9-3.

    ``scene/{name}`` circulates in other clients [X] and which spellings a 14.x
    server accepts stayed inconclusive on hardware (**LC-A.9-3**), so the
    documented number builder stays primary and this second name exists only
    so a confirmed negative is a one-line switch in the consumer, not a
    rewrite.  A blank name or one carrying ``/`` (which would change the route)
    refuses with ``argument_out_of_range``; so does a name that is not text at
    all — the builder reads ``.strip()`` and ``in`` off the argument, so a
    non-text value refuses on the type before anything spells it (backlog
    L.5g item 4).
    """
    if not isinstance(name, str):
        msg = f"a scene name must be text, not {type(name).__name__}"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
    if not name.strip() or "/" in name:
        msg = f"{_spellable(name)} is not a scene name this block can address"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
    return f"scene/{name.strip()}"


@dataclass(frozen=True, slots=True, kw_only=True)
class LightControllerV2States:
    """State uuids of a ``LightControllerV2`` block, per documented state."""

    active_moods: str | None = None
    mood_list: str | None = None
    favorite_moods: str | None = None
    additional_moods: str | None = None
    circuit_names: str | None = None
    daylight_config: str | None = None
    presence: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class LightControllerV2Details:
    """The optional master sub-control references [D §LCV2 4080-4086].

    The document says ``masterValue`` "will always be present"; field reality
    disagrees (the key was missing on 13 of 20 surveyed controllers, [O]
    **LC-A.9-1**), so both are optional here and a missing key is ``None``,
    never a key error.  ``masterColor`` legitimately appears only when a
    ``ColorPickerV2`` sub-control exists.
    """

    master_value: str | None = None
    master_color: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DimmerStates:
    """State uuids of a ``Dimmer`` block: position plus its own scale."""

    position: str | None = None
    min: str | None = None
    max: str | None = None
    step: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DimmerDetails:
    """No modelled details on ``Dimmer`` — its scale arrives as states."""


class PickerType(StrEnum):
    """``details.pickerType`` [D §ColorPickerV2 2194-2199, 2282-2287]."""

    RGB = "Rgb"
    LUMITECH = "Lumitech"
    TUNABLE_WHITE = "TunableWhite"

    @classmethod
    def from_value(cls, value: object) -> PickerType | None:
        """Return the picker a detail names, or ``None`` for an unknown or absent one."""
        if not isinstance(value, str):
            return None
        for member in cls:
            if member.value == value:
                return member
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class ColorPickerV2States:
    """State uuids of a ``ColorPickerV2`` block.

    There is **no** ``activeScene`` state on this type in v16 or v17 — the
    ``activeScene`` listings there belong to Lightscene/LightsceneRGB [D
    absence], so no such field exists here and must not return.
    """

    color: str | None = None
    sequence: str | None = None
    sequence_color_idx: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ColorPickerV2Details:
    """Picker type and the two reported colour-temperature bounds."""

    picker_type: PickerType | None = None
    tw_min: int | None = None
    tw_max: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class LightsceneRGBStates:
    """State uuids of a ``LightsceneRGB`` block."""

    active_scene: str | None = None
    color: str | None = None
    red: str | None = None
    green: str | None = None
    blue: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class LightsceneRGBDetails:
    """The scene list, in either shape the field carries."""

    scene_list: Mapping[str, object] | tuple[object, ...] = MappingProxyType({})

    def __repr__(self) -> str:
        """Print nothing: the scene list carries project-chosen scene names."""
        return hidden_repr(self, ())


@dataclass(frozen=True, slots=True, kw_only=True)
class CentralControlRef:
    """One member of a ``CentralLightController`` [D §Central Objects 1748-1782]."""

    uuid: str
    id: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CentralLightControllerDetails:
    """The members of the central object; entries missing either field are skipped."""

    controls: tuple[CentralControlRef, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class CentralLightControllerStates:
    """No states are modelled for the central object in this scope."""


#: Presence permission bits of the ``presence`` state mask: bit0 is the DisP
#: input's permission, bit1 the App setting; both must be set [D §LCV2 4146-4152].
_PRESENCE_DIS_INPUT_BIT: Final[int] = 0b01
_PRESENCE_APP_SETTING_BIT: Final[int] = 0b10
_PRESENCE_REQUIRED_BITS: Final[int] = _PRESENCE_DIS_INPUT_BIT | _PRESENCE_APP_SETTING_BIT


def _presence_allowed(raw: object) -> bool:
    """Whether presence may drive the block [D §LCV2 4146-4152].

    Presence is allowed **iff both** bit0 (allowed by the DisP input) and bit1
    (allowed by the App setting) are set; bit2 (presence used on the control)
    does not grant permission, and a missing mask is *not allowed*
    (`ctl-lt-030`).
    """
    mask = bits_of(raw)
    if mask is None:
        return False
    return (mask & _PRESENCE_REQUIRED_BITS) == _PRESENCE_REQUIRED_BITS


class LightControllerV2(Control):
    """A ``LightControllerV2`` block: moods, circuits, master, presence."""

    loxone_type: ClassVar[str] = "LightControllerV2"

    @property
    def typed_states(self) -> LightControllerV2States:
        """State uuids of this block."""
        return LightControllerV2States(
            active_moods=self.states.get("activeMoods"),
            mood_list=self.states.get("moodList"),
            favorite_moods=self.states.get("favoriteMoods"),
            additional_moods=self.states.get("additionalMoods"),
            circuit_names=self.states.get("circuitNames"),
            daylight_config=self.states.get("daylightConfig"),
            presence=self.states.get("presence"),
        )

    @property
    def typed_details(self) -> LightControllerV2Details:
        """The master brightness / master colour references."""
        details = self.details
        return LightControllerV2Details(
            master_value=_reference(details.get("masterValue")),
            master_color=_reference(details.get("masterColor")),
        )

    def _sub_control_by_uuid(self, uuid: str | None) -> Control | None:
        """Find a sub-control by uuid; an absent or unmatched reference is ``None``."""
        if uuid is None:
            return None
        return next((sub for sub in self.sub_controls if sub.uuid == uuid), None)

    @property
    def master_control(self) -> Control | None:
        """The master brightness sub-control, when the block names one."""
        return self._sub_control_by_uuid(self.typed_details.master_value)

    @property
    def master_color_control(self) -> Control | None:
        """The master colour sub-control, present only with a colour circuit."""
        return self._sub_control_by_uuid(self.typed_details.master_color)

    @property
    def circuit_controls(self) -> tuple[Control, ...]:
        """The light circuits of this block, in structure order.

        Circuit types are ``Dimmer``, ``ColorPickerV2`` and ``Switch`` [D §LCV2
        Subcontrols 4218-4235], plus ``EIBDimmer``, which is a ``Dimmer`` under
        another name [R + I, §Dimmer], and the sub-controls are "one per light circuit
        plus optional master brightness and master colour" [D §LCV2 4218-4235] —
        the two master references are separate roles, so they are excluded here.
        That also keeps the two axes of §On-state apart: the circuit axis and the
        master axis are asked in that order, and counting the master's own
        sub-control as a circuit would collapse them.  A sub-control of any other
        type is not a circuit either — a fictional or unknown type contributes no
        level.  A project that points a master reference *at* one of its
        circuits therefore loses that circuit here and gains it on
        :attr:`master_control` / :attr:`master_color_control` [O — the synthetic
        house names its ``AI2`` picker as the master colour].
        """
        details = self.typed_details
        masters = {uuid for uuid in (details.master_value, details.master_color) if uuid is not None}

        return tuple(sub for sub in self.sub_controls if sub.type in CIRCUIT_LEVEL_STATES and sub.uuid not in masters)

    def decode(self, state_name: str, raw: object) -> object | None:
        """Decode one documented state of this block (§States and details).

        Mood states decode to tuples of mood-id **texts**; ``circuitNames`` and
        ``daylightConfig`` to their parsed JSON shape; ``presence`` to the
        boolean "may presence drive this block".  An unknown state name and an
        unreadable value are both ``None``.
        """
        if state_name in ("activeMoods", "favoriteMoods", "additionalMoods"):
            return _mood_ids_of(raw)

        if state_name == "moodList":
            return parse_mood_list(raw)
        if state_name in ("circuitNames", "daylightConfig"):
            parsed = parse_json_text(raw)
            return parsed if isinstance(parsed, Mapping) else None
        if state_name == "presence":
            return _presence_allowed(raw)
        return None

    def command_turn_on(self, mood_list: Iterable[Mood | Mapping[str, object]] | None = None) -> str:
        """Turn the block on with its mood vocabulary (§Commands) [D absence of ``on``]."""
        return lcv2_plain_turn_on_command(mood_list)

    def command_turn_off(self) -> str:
        """Deactivate every mood: the off mood id ``"0"`` [D §LCV2 4161]."""
        return f"changeTo/{_OFF_MOOD_ID}"

    def command_change_mood(self, mood_id: int | str) -> str:
        """Change to one mood [D §LCV2 4159-4160].

        The token goes out verbatim; a value that is not a mood id, or one
        carrying ``/``, refuses with ``argument_out_of_range``.  Membership of
        the block's mood list is the enumeration rule (`ctl-lt-025`) and lives
        in :func:`lcv2_change_mood_command`; a structure-only control has no
        streamed ``moodList`` to check against, so it passes ``None`` there —
        unknown is unknown, never a validation error.
        """
        return lcv2_change_mood_command(None, mood_id)

    def command_plus(self) -> str:
        """Next mood [D §LCV2 4204-4205]."""
        return "plus"

    def command_minus(self) -> str:
        """Previous mood [D §LCV2 4206-4207]."""
        return "minus"

    def command_learn(self, mood_id: int | str, name: str) -> str:
        """Learn the current outputs into a mood, or rename it [D §LCV2 4198-4201].

        Both arguments go out verbatim, and either carrying ``/`` would move
        the route rather than the mood, so it refuses with
        ``argument_out_of_range`` (the same reasoning as the mood token).  A
        name that is not text at all refuses on its type before anything
        calls ``strip()`` on it — the same rule
        :func:`lightscene_scene_command_by_name` states.  That "moodIds < 8
        are linked to the appropriate T5 Input" is a fact about the device,
        not a client-side refusal, and no builder consults it [S].  The
        refusal spells both arguments message-safe, so an integer past the
        interpreter's integer-string limit or a value whose own ``repr``
        raises refuses with the typed word (review L.5h major 1, review
        L.5m follow-up).
        """
        token = lcv2_mood_id(mood_id)
        if not isinstance(name, str):
            msg = f"a mood name must be text, not {type(name).__name__}"
            raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
        if token is None or "/" in token or not name.strip() or "/" in name:
            msg = f"cannot learn mood {_spellable(mood_id)} as {_spellable(name)}"
            raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
        return f"learn/{token}/{name}"

    def command_presence(self, *, enabled: bool) -> str:
        """Enable or disable presence on the block [D §LCV2 4227-4228]."""
        return "presence/on" if enabled else "presence/off"


def _reference(value: object) -> str | None:
    """Read a detail that names a sub-control by uuid.

    Text is returned trimmed, so the consumer can follow it.  An empty or blank
    string, a non-text value and a missing detail are all *no reference*: a
    whitespace uuid resolves to no control, and README §Value reading rule 3
    makes an unreadable value *no information* rather than a reference the
    consumer cannot chase [O LC-A.9-1 — the field hands over ``""`` and missing
    keys for the same absent master].
    """
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    return trimmed or None


def lcv2_circuit_level(circuit_type: str, raw: object) -> float | None:
    """Read one circuit's brightness as 0-100 percent (§States and details).

    ``Dimmer`` and ``EIBDimmer`` pass their ``position`` through, ``ColorPickerV2`` the brightness
    component of its ``color`` (``v`` of an ``hsv(...)``, brightness of a
    ``temp(...)``), and ``Switch`` reads as 0 % or 100 %.  A circuit type this
    map does not hold, and an unreadable value, are ``None`` — no level
    information, which is not the same fact as 0 % (`ctl-lt-008`).
    """
    state = CIRCUIT_LEVEL_STATES.get(circuit_type)
    if state is None:
        return None
    if state == "position":
        return raw_number(raw)
    if state == "color":
        return _color_level(raw)
    level = digital_value_is_on(raw)
    return None if level is None else (100.0 if level else 0.0)


def _color_level(raw: object) -> float | None:
    """Return the brightness component of a ``ColorPickerV2`` colour reading."""
    color = parse_color(raw)
    if isinstance(color, HsvColor):
        return color.value
    if isinstance(color, TempColor):
        return color.brightness
    return None


class Dimmer(Control):
    """A ``Dimmer`` circuit on its own ``min``/``max``/``step`` scale."""

    loxone_type: ClassVar[str] = "Dimmer"

    @property
    def typed_states(self) -> DimmerStates:
        """State uuids of this block."""
        return DimmerStates(
            position=self.states.get("position"),
            min=self.states.get("min"),
            max=self.states.get("max"),
            step=self.states.get("step"),
        )

    @property
    def typed_details(self) -> DimmerDetails:
        """No modelled details; the block's scale is streamed as states."""
        return DimmerDetails()

    def decode(self, state_name: str, raw: object) -> float | None:
        """Decode ``position``, ``min``, ``max`` or ``step`` as numbers.

        A boolean is not a number and any other unreadable payload is
        ``None`` — no information, never 0.0 (§Dimmer, README rule 2).
        """
        if state_name in ("position", "min", "max", "step"):
            return raw_number(raw)

        return None

    def command_on(self) -> str:
        """Last known position [D §Dimmer 2459-2460]."""
        return "on"

    def command_off(self) -> str:
        """Disable and set position to 0 [D §Dimmer 2461-2462]."""
        return "off"

    def command_set_position(self, position: float) -> str:
        """Set a position on this block's own scale — and reach 0 through ``off``.

        The argument is a position, not a percent: the ``position`` scale is
        the block's own units, the same domain as its ``min``/``max`` states
        [D §Dimmer 2450-2451; O LC-F.10-3].  The block's bounds are streamed
        state *values* a string builder cannot see, so no upper bound is
        invented here — a clamp at 100 rewrote full scale on a 0-255 circuit
        (review m17); the server clamps out-of-range positions to the block's
        own max [D §Dimmer 2465-2466] and percent clamping belongs to
        :func:`percent_to_position`.

        The documented clamp ("if position is over min [sic — the document's
        own misprint for *under*], min will be set") applies to every bare
        position [D §Dimmer 2465-2466], so a wire ``0`` on a min-above-zero
        circuit can come back lit; the documented route to 0 is ``off``
        [D §Dimmer 2461-2462].  **An explicit 0 is therefore honoured by the
        "was it provided" check and then sent as ``off``** (``ctl-lt-009``)
        [I — **LC-G.14-1** for the write direction; the ``off`` → position 0
        effect itself is [D]].  Owner decision N7 keeps its meaning: 0 never
        falls through to the last level or a default.
        """
        clamped = number_argument(position)
        if clamped <= 0:
            return "off"
        return format_wire_number(clamped)


class EIBDimmer(Dimmer):
    """An ``EIBDimmer``: exactly a ``Dimmer`` under another name.

    Same states, same commands [R control-classes.md + S].  The name is absent
    from both structure-file documents and present in the Config binary's type
    inventory [R wire-type census].
    """

    loxone_type: ClassVar[str] = "EIBDimmer"


class ColorPickerV2(Control):
    """A ``ColorPickerV2`` colour circuit (a ``LightControllerV2`` sub-control)."""

    loxone_type: ClassVar[str] = "ColorPickerV2"

    @property
    def typed_states(self) -> ColorPickerV2States:
        """State uuids of this block — no ``activeScene`` (that state is fiction)."""
        return ColorPickerV2States(
            color=self.states.get("color"),
            sequence=self.states.get("sequence"),
            sequence_color_idx=self.states.get("sequenceColorIdx"),
        )

    @property
    def typed_details(self) -> ColorPickerV2Details:
        """Picker type and the reported kelvin bounds (``None`` when unreported).

        The bounds pass the same validity rule as :func:`color_temp_range`: an
        end that is not a whole number above 0 is ``None``, and a pair that is
        not a range (``low >= high``, a missing end standing in as its default)
        is ``None`` for both ends.
        """
        low, high = _reported_kelvin_range(self.details)
        return ColorPickerV2Details(
            picker_type=PickerType.from_value(self.details.get("pickerType")),
            tw_min=low,
            tw_max=high,
        )

    @property
    def color_temp_range(self) -> tuple[int, int]:
        """This picker's kelvin range, with the documented key fallback."""
        return color_temp_range(self.details)

    def decode(self, state_name: str, raw: object) -> HsvColor | TempColor | int | None:
        """Decode ``color`` or ``sequenceColorIdx``.

        ``sequenceColorIdx`` ``-1`` means the sequence is inactive and decodes
        to ``None`` — no index — while ``0`` is a valid first index [D
        §ColorPickerV2 2225-2229; `ctl-lt-031`].  The ``sequence`` object is a
        display descriptor this model does not decode.
        """
        if state_name == "color":
            return parse_color(raw)

        if state_name == "sequenceColorIdx":
            index = whole_number(raw)
            return None if index is None or index == -1 else index
        return None

    def command_hsv(self, hue: float, saturation: float, value: float) -> str:
        """Set a colour on the documented domain, clamped before building."""
        return hsv_command(hue, saturation, value)

    def command_temp(self, brightness: float, kelvin: int) -> str:
        """Set a colour temperature, clamped into this picker's own range."""
        return temp_command(brightness, _clamp_kelvin(kelvin, self.color_temp_range))

    def command_set_brightness(self, value: float) -> str:
        """Set the brightness percent [D §ColorPickerV2 2259-2260].

        An explicit 0 % sends 0 % and does not drop the write (`ctl-lt-017`);
        whether the block then reads as *off* is field behaviour [I —
        **LC-A.9-2**] and does not change the segment.
        """
        return f"setBrightness/{format_wire_number(_clamp_percent(value))}"

    def command_turn_off(self) -> str:
        """Return the field's off route: ``setBrightness/0``.

        This type has **no** ``on`` and no documented ``off`` command [D
        absence]; an unknown command would still answer ``Code 200`` [O], so
        turning off never invents one and sends the zero-brightness write
        instead [I — **LC-A.9-2**].
        """
        return self.command_set_brightness(0.0)


class LightControllerSwitch(Switch):
    """The circuit-side view of a light controller's ``Switch`` circuit.

    The wire type string of a ``LightControllerV2`` circuit **is** ``Switch``,
    so the registry resolves that name to :class:`aioloxone.controls.inputs.Switch`
    and this class is deliberately **not** in :data:`TYPES`: registering the
    same wire name twice is a build error by ``controls/__init__.py``.  It
    exists so a consumer can name the circuit role and so a light-controller
    helper can accept ``Switch`` circuits without importing the inputs family.
    """

    loxone_type: ClassVar[str] = ""


class LightsceneRGB(Control):
    """A ``LightsceneRGB`` scene block: scenes by number, colour read-only."""

    loxone_type: ClassVar[str] = "LightsceneRGB"

    @property
    def typed_states(self) -> LightsceneRGBStates:
        """State uuids of this block.

        ``red``/``green``/``blue`` are absent from the v17 section and listed in
        the RE type inventory [R control-types.json]; they are optional, so a
        block that does not report them simply has ``None`` here.
        """
        return LightsceneRGBStates(
            active_scene=self.states.get("activeScene"),
            color=self.states.get("color"),
            red=self.states.get("red"),
            green=self.states.get("green"),
            blue=self.states.get("blue"),
        )

    @property
    def typed_details(self) -> LightsceneRGBDetails:
        """The scene list in whichever shape the project carries it."""
        scene_list = self.details.get("sceneList")
        kept: Mapping[str, object] | tuple[object, ...]
        if isinstance(scene_list, Mapping):
            kept = MappingProxyType(dict(scene_list))
        elif isinstance(scene_list, list | tuple):
            kept = tuple(scene_list)
        else:
            kept = MappingProxyType({})
        return LightsceneRGBDetails(scene_list=kept)

    def scene_options(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """Return this block's ``(scene ids, labels)`` pair (§LightsceneRGB)."""
        return lightscene_scene_lookup(self.details)

    def decode(self, state_name: str, raw: object) -> HsvColor | TempColor | int | None:
        """Decode ``activeScene``, ``color`` or a per-channel ``red``/``green``/``blue``.

        The colour grammar matches ColorPickerV2's, and reads tolerate the
        spaced spelling the document's own sample uses [D §LightsceneRGB
        4260-4262].  There is no colour-set command for this type [D absence].
        ``activeScene`` is read with the scene ids' own exact integrality
        (review L.5c item 2): a state value given as an integer or as text
        keeps its integer past ``2**53``, so the label join cannot alias it
        onto its neighbour.  A value-table state arrives as a binary64 float
        and carries only what that float holds.
        """
        if state_name == "activeScene":
            return _scene_number(raw)
        if state_name == "color":
            return parse_color(raw)

        if state_name in ("red", "green", "blue"):
            return whole_number(raw)
        return None

    def command_on(self) -> str:
        """All on [D §LightsceneRGB 4266-4267]."""
        return "on"

    def command_off(self) -> str:
        """Scene 0, "all off" [D §LightsceneRGB 4264-4265]."""
        return "off"

    def _scene_segment(self, scene_number: int) -> str:
        """Return the scene argument, with the enumeration rule applied to this block.

        Scene ids are an **enumeration** (README §Arguments out of range): when
        the block reports a ``sceneList`` in its details, a number outside it
        refuses with ``argument_out_of_range`` and never reaches the wire, for
        the same reason a mood id does (`ctl-lt-025`) — an unknown command also
        answers ``Code 200`` [O]. A block that reports no list has nothing to
        check against, so the documented number passes through.
        """
        segment = lightscene_scene_command(scene_number)
        options, _labels = self.scene_options()
        if options and segment not in options:
            allowed = ", ".join(options)
            msg = f"scene {scene_number} is not in this block's scene list ({allowed})"
            raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
        return segment

    def command_scene(self, scene_number: int) -> str:
        """Activate a scene by number — the documented spelling (`ctl-lt-018`)."""
        return self._scene_segment(scene_number)

    def command_learn(self, scene_number: int) -> str:
        """Overwrite a scene with the current colour [D §LightsceneRGB 4270-4273].

        It never creates a missing scene, and a scene the block does not list
        refuses with the same word as the activate command. The by-name spelling
        of both commands waits behind :func:`lightscene_scene_command_by_name`
        until **LC-A.9-3** answers what a 14.x server accepts.
        """
        return f"{self._scene_segment(scene_number)}/learn"


def _central_reference(entry: object) -> CentralControlRef | None:
    """Read one ``details.controls`` element, or ``None`` when it names nothing.

    A member needs **both** halves — a uuid the consumer can resolve and a
    whole-number id — so an entry that is not an object, or that carries one
    half and not the other, is skipped instead of becoming a reference that
    resolves to no control [D §Central Objects 1748-1782 ("skip entries missing
    either")].
    """
    if not isinstance(entry, Mapping):
        return None
    uuid = _reference(entry.get("uuid"))
    identifier = whole_number(entry.get("id"))
    if uuid is None or identifier is None:
        return None
    return CentralControlRef(uuid=uuid, id=identifier)


class CentralLightController(Control):
    """The central light object: a member list, and no commands of its own.

    Model-only, like every central object [D §Central Objects 1736-1784].  The
    documented ``selectedcontrols/…`` dispatch and ``setMoods`` are out of
    modelled scope (WP-R §5.6), so consumers drive the members directly.
    """

    loxone_type: ClassVar[str] = "CentralLightController"

    @property
    def typed_states(self) -> CentralLightControllerStates:
        """No states are modelled for this object."""
        return CentralLightControllerStates()

    @property
    def typed_details(self) -> CentralLightControllerDetails:
        """``details.controls`` → member references, skipping incomplete entries."""
        entries = self.details.get("controls")
        candidates = entries if isinstance(entries, list) else ()
        return CentralLightControllerDetails(
            controls=tuple(ref for entry in candidates if (ref := _central_reference(entry)) is not None),
        )


#: The classes this module registers [D §LCV2 control types].  The registry
#: itself is the package's :func:`aioloxone.controls.build_registry`: a
#: name registered twice, by this module or any other, is a build error raised
#: there (README §Registration), so this is a plain tuple and no lane edits
#: another lane's file to add a line.
TYPES: tuple[type[Control], ...] = (
    LightControllerV2,
    Dimmer,
    EIBDimmer,
    ColorPickerV2,
    LightsceneRGB,
    CentralLightController,
)
