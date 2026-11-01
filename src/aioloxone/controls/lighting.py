"""Lights, dimmers, switches, scenes and colour controls.

Typed :class:`~aioloxone.structure.model.Control` subclasses and pure,
neutral-typed semantics helpers for the lighting block family filled by
work package A.9: LightControllerV2, Dimmer, EIBDimmer, ColorPickerV2
(Rgb / TunableWhite / Lumitech via ``details.pickerType``), the
LightControllerV2 ``Switch`` circuit, LightsceneRGB and
CentralLightController.

Behaviour is ported from the PyLoxone fork at ``d266d8e``
(``lights/lightcontroller.py``, ``lights/dimmer.py``,
``lights/colorpickers.py``, ``scene.py``, ``helpers.py:279-340``) but
works on the A.8 typed model. The helpers speak Loxone semantics in
neutral types (percent 0-100, Kelvin, :class:`bool` | ``None``) — no
Home Assistant scale, no HA import (WP-A.9 goal 2).

Evidence tags follow skill ``loxone-protocol``: [D] *Structure File* v17
(cited by section), [O] observed on the maintainer's Miniserver (fork
live checks ``F#<n>``), [I] inferred — every [I] rule sits behind a
named helper and a ``LC-A.9-<n>`` entry in ``LIVE-CHECKS.md``.

Command builders return the **command part** (the ``J``/``Data`` action
word) for ``jdev/sps/io/<uuidAction>/<command>`` — e.g.
``"changeTo/3"``. ``aioloxone.protocol.commands.io()`` (A.4) wraps it
into the wire command; it does not exist on this branch yet, so builders
are tested as plain strings (WP-A.9 §"Code from earlier WPs").
"""

from __future__ import annotations

import ast
import json
import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, fields
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, ClassVar, Final, cast

from aioloxone.structure.model import Control

from .inputs import Switch

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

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

#: Mood ids that mean "off" (fork ``lights/lightcontroller.py:34``,
#: WP-7.1).
#:
#: * ``0`` — documented: *Structure File* v16/v17, LightControllerV2
#:   Commands: "The moodID 0 is always 'off'" [D].
#: * ``778`` — the static off mood observed on two real installations
#:   (upstream ``466ea0e``, fork WP-7.1b) but named by no Structure File
#:   version [I].  Unverified: LC-A.9-1.
OFF_MOOD_IDS: Final[frozenset[int]] = frozenset({0, 778})

#: The static "all on" mood id a plain turn-on prefers, observed on the
#: maintainer's installation ("alles aan" / "bright" / "on", fork
#: ``lightcontroller.py:44``); named by no Structure File version [I].
#: Unverified: LC-A.9-1.
ALL_ON_MOOD_ID: Final[int] = 777

#: The one state per circuit sub-control type that says how bright the
#: circuit is [D LightControllerV2 Subcontrols: Dimmer / ColorPickerV2 /
#: Switch; the ``EIBDimmer`` entry is [R], not in v17].
CIRCUIT_LEVEL_STATES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "Dimmer": "position",
        "EIBDimmer": "position",
        "Switch": "active",
        "ColorPickerV2": "color",
    }
)

#: Default colour-temperature bounds of a ColorPickerV2 [D ColorPickerV2
#: Details: ``TWMin`` default 2700, ``TWMax`` default 6500].
DEFAULT_MIN_KELVIN: Final[int] = 2700
DEFAULT_MAX_KELVIN: Final[int] = 6500

#: Kelvin sent when a picker turn-on needs a temperature but none has
#: ever been reported; always clamped into the picker's own range first
#: (fork ``colorpickers.py:23``, upstream ``7cc7c77``) [I].
#: Unverified: LC-A.9-2.
DEFAULT_TURN_ON_KELVIN: Final[int] = 4000

# Tuple arities of the documented colour grammar (PLR2004 constants).
_HSV_PARTS: Final = 3
_TEMP_PARTS: Final = 2

#: ``hsv(...)`` / ``temp(...)`` state grammar [D ColorPickerV2 States];
#: the square-bracket variant is what the fork's decoders also accepted
#: (``helpers.py:116-127`` docstring example ``temp[0.85, 2700]``) [O].
_COLOR_RE: Final = re.compile(r"^(hsv|temp)\s*[(\[]\s*([^)\]]*?)\s*[)\]]$", re.IGNORECASE)


# ---------------------------------------------------------------------------
# pure helpers
# ---------------------------------------------------------------------------


def _number(value: object) -> float | None:
    """Return a plain numeric level (number or numeric string), or ``None``.

    Port of fork ``lightcontroller.py:164`` ``_numeric_level``; a ``bool`` counts as 0/1 there [O] and that quirk is
    kept for the circuit feed.
    """
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            return None
    if not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def _strict_number(value: object) -> float | None:
    """Return a numeric value or numeric string; ``bool`` is not a number."""
    if isinstance(value, bool):
        return None
    return _number(value)


def _opt_int(value: object) -> int | None:
    """Return an integer from an int or digit string, else ``None``."""
    number = _strict_number(value)
    if number is None or not number.is_integer():
        return None
    return int(number)


def _mood_id(mood: Mood | Mapping[str, object]) -> int | None:
    """Return the mood id of a :class:`Mood` or a raw mood mapping [D moodList]."""
    if isinstance(mood, Mood):
        return mood.id
    return lcv2_mood_id(mood.get("id"))


def lcv2_mood_id(value: object) -> int | None:
    """Normalise a mood id from a streamed state to an ``int`` [D moodList id].

    ``activeMoods`` and ``moodList`` carry ids as numbers; numeric strings are accepted too because Loxone streams
    both shapes [O]. Port of fork ``lightcontroller.py:57``.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def lcv2_mood_is_off(mood_id: object) -> bool:
    """Report whether this mood id (int or numeric string) is an off mood.

    The ``778`` half of the rule is inferred: :data:`OFF_MOOD_IDS`, unverified (LC-A.9-1).
    """
    return lcv2_mood_id(mood_id) in OFF_MOOD_IDS


def lcv2_is_on(
    active_moods: Iterable[object] | None,
    master_position: float | None,
    circuit_levels: Iterable[float | None],
) -> bool | None:
    """Derive the LightControllerV2 on/off state [I], unverified (LC-A.9-1).

    Port of fork ``lightcontroller.py:82`` (WP-7.1 redesign of the
    upstream "do not copy" items):

    * ``active_moods is None`` — the state has not been received yet:
      ``None``. Nothing else may guess here.
    * any mood id outside :data:`OFF_MOOD_IDS` — on.
    * only off ids — off.
    * ``activeMoods == []`` — manual mode: moving the master clears the
      mood list while the circuits stay lit (upstream observation [O]), so
      the real outputs decide — any known circuit level above 0 is on;
      only while no circuit level is known does the master position
      decide (``master_position > 0``); with nothing known at all:
      ``None``. A missing master is ``None``, never ``0`` — the fork's
      ``master or 0`` read 13 of the maintainer's 20 masterless
      controllers as off while their circuits were lit [O, fork WP-7.1b].
    """
    if active_moods is None:
        return None
    moods = list(active_moods)
    if any(not lcv2_mood_is_off(mood_id) for mood_id in moods):
        return True
    if moods:
        return False  # only off ids
    # Manual mode: the circuits are the real outputs and decide first; the
    # master position is the fallback when no circuit level is known [O].
    known = [level for level in circuit_levels if level is not None]
    if known:
        return any(level > 0 for level in known)
    if master_position is not None:
        return master_position > 0
    return None


def lcv2_plain_turn_on_command(mood_list: Iterable[Mood | Mapping[str, object]] | None) -> str:
    """Build the command for a plain turn-on — no brightness, no effect [I].

    Unverified (LC-A.9-1). The Structure File (v16 and v17) lists no "on"
    command for LightControllerV2 — moods are the only on/off vocabulary
    [D]. So (fork ``lightcontroller.py:126``, WP-7.1/WP-7.1b):

    1. play :data:`ALL_ON_MOOD_ID` when the mood list holds it,
    2. otherwise the first non-off mood of the list,
    3. when the list is missing, empty or only off moods, ``plus``
       [D LightControllerV2 Commands: "Changes to the next mood"].

    The old fork's ``changeTo/99`` is documented nowhere and a `Code 200`
    reply would not prove it worked (AGENTS.md rule 7) — removed.
    """
    first_non_off: int | None = None
    for mood in mood_list or ():
        mood_id = _mood_id(mood)
        if mood_id is None or lcv2_mood_is_off(mood_id):
            continue
        if mood_id == ALL_ON_MOOD_ID:
            return f"changeTo/{mood_id}"
        if first_non_off is None:
            first_non_off = mood_id
    if first_non_off is not None:
        return f"changeTo/{first_non_off}"
    return "plus"


@dataclass(frozen=True, slots=True, kw_only=True)
class Mood:
    """One entry of a LightControllerV2 ``moodList`` [D moodList].

    ``id`` uniquely identifies the mood (used by ``activeMoods`` and ``changeTo/{id}``); ``name`` is the
    user-visible mood name. The other documented fields (``shortName``, ``t5``, ``static``, ``used``) stay in
    :attr:`raw` — consumers that need them read the mapping.
    """

    id: int
    name: str
    raw: Mapping[str, object] = field(default=MappingProxyType({}), compare=False, repr=False)


def parse_mood_list(raw: object) -> tuple[Mood, ...]:
    """Return the moods of a ``moodList`` state value, or ``()``.

    Port of fork ``scene.py:22``: accepts the streamed JSON string
    (``'[{"id": "107", "name": "Cozy"}, ...]'``) or an already-parsed
    list; anything else (e.g. a state uuid that is not a mood list) and
    every entry without a numeric ``id`` or a ``name`` is ignored [D].
    """
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return ()
    if not isinstance(raw, list):
        return ()
    moods: list[Mood] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        mood_id = lcv2_mood_id(entry.get("id"))
        name = entry.get("name")
        if mood_id is None or not isinstance(name, str):
            continue
        moods.append(Mood(id=mood_id, name=name, raw=MappingProxyType(dict(entry))))
    return tuple(moods)


def _map_range(value: float, in_min: float, in_max: float, out_min: float, out_max: float) -> float:
    """Map ``value`` linearly from one range onto another [fork helpers.py:279].

    A degenerate input range maps to ``out_min`` instead of dividing by zero (CORE-32) [O].
    """
    if in_max == in_min:
        return out_min
    return out_min + ((value - in_min) / (in_max - in_min)) * (out_max - out_min)


def percent_to_position(percent: float, min_value: float, max_value: float) -> float:
    """Map a brightness percent (0-100) onto a dimmer's min/max span.

    Neutral port of fork ``hass_to_lox_range`` (``helpers.py:328``); the 0-255 step stays in the integration. [O
    live-verified 2026-09-10, skill ``loxone-protocol``]: the rescale both ways, and a non-zero request never rounds
    to 0 = off (PC-18) — 1 % on a 0-100 span maps to 1, and HA 128 (about 50 %) on a 50-100 span maps to 75. ``0``
    means off and maps to ``0``; a degenerate span (max <= min) sits at one fixed value and maps to that value; a
    non-zero result is floored at 1.
    """
    if percent <= 0:
        return 0.0
    if max_value <= min_value:
        return max_value
    return max(1.0, float(round(_map_range(percent, 0.0, 100.0, min_value, max_value))))


def position_to_percent(position: float, min_value: float, max_value: float) -> float:
    """Map a dimmer position back to a brightness percent (0-100).

    Neutral port of fork ``lox_to_hass_range`` (``helpers.py:307``). The full span maps to 0-100 [O]; any non-zero
    result is floored at 1 so a position above the minimum never reads off (PC-18); a degenerate span reads 100
    at/above it and 0 below.
    """
    if max_value <= min_value:
        return 100.0 if position >= min_value else 0.0
    if position <= min_value:
        return 0.0
    return min(100.0, max(1.0, float(round(_map_range(position, min_value, max_value, 0.0, 100.0)))))


@dataclass(frozen=True, slots=True, kw_only=True)
class HsvColor:
    """An ``hsv(hue, saturation, value)`` colour [D ColorPickerV2 States].

    Hue 0-360; saturation and value are percentages 0-100.
    """

    hue: float
    saturation: float
    value: float


@dataclass(frozen=True, slots=True, kw_only=True)
class TempColor:
    """A ``temp(brightness, kelvin)`` colour [D ColorPickerV2 States].

    ``brightness`` is a percentage 0-100, ``kelvin`` the colour temperature.
    """

    brightness: float
    kelvin: int


def parse_color(raw: object) -> HsvColor | TempColor | None:  # noqa: PLR0911 - one branch per documented colour form
    """Parse a ColorPickerV2 ``color`` state string, or ``None`` when malformed.

    [D grammar ``hsv(0,100,100)`` / ``temp(100,4483)``.] Port of the ``TunableWhiteLight``/``RGBColorPicker`` event
    decoding (fork ``colorpickers.py:128``/``:240``): the word is stripped and the tuple literal evaluated with
    :func:`ast.literal_eval` (the fork's ``literal_decoder``, ``helpers.py:116``) — no code execution. The
    square-bracket variant seen in the wild is accepted as well [O]. Ranges are *not* validated (the Miniserver is
    the authority, the fork never validated).
    """
    if not isinstance(raw, str):
        return None
    match = _COLOR_RE.match(raw.strip())
    if match is None:
        return None
    word, body = match.group(1).lower(), match.group(2)
    try:
        parsed = ast.literal_eval(f"[{body}]") if body else None
    except (ValueError, SyntaxError):  # malformed tuple literal [O fork]
        return None
    if not isinstance(parsed, list | tuple):
        return None
    if word == "hsv" and len(parsed) == _HSV_PARTS:
        parts = [_strict_number(item) for item in parsed]
        if all(part is not None for part in parts):
            hue, saturation, value = (cast("float", p) for p in parts)
            return HsvColor(hue=hue, saturation=saturation, value=value)
        return None
    if word == "temp" and len(parsed) == _TEMP_PARTS:
        brightness = _strict_number(parsed[0])
        kelvin = _opt_int(parsed[1])
        if brightness is not None and kelvin is not None:
            return TempColor(brightness=brightness, kelvin=kelvin)
    return None


def color_temp_range(details: Mapping[str, object]) -> tuple[int, int]:
    """Return the colour-temperature range a picker supports, from details.

    Fork ``colorpickers.py:33`` (upstream ``7cc7c77``). ``TWMin``/``TWMax``
    [D ColorPickerV2 Details, "available since 15.0"]; Structure File v16
    documents the same pair as ``minKelvin``/``maxKelvin``, so each end
    falls back to that name [D v16]. A missing, null, non-numeric or
    non-positive end falls back to the documented default (2700/6500
    [D]); a nonsensical pair (min >= max) falls back to the default pair
    [I]. Unverified: LC-A.9-2.
    """
    mapping = details if isinstance(details, Mapping) else {}

    def _kelvin(value: object, default: int) -> int:
        parsed = _opt_int(value)
        return parsed if parsed is not None and parsed > 0 else default

    lo = _kelvin(mapping.get("TWMin", mapping.get("minKelvin")), DEFAULT_MIN_KELVIN)
    hi = _kelvin(mapping.get("TWMax", mapping.get("maxKelvin")), DEFAULT_MAX_KELVIN)
    if lo >= hi:
        return DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN
    return lo, hi


def hsv_command(hue: float, saturation: float, value: float) -> str:
    """Build the ``hsv({hue},{saturation},{value})`` command [D ColorPickerV2].

    The spaced spelling is what the fork sent live (``colorpickers.py:79``) [O].
    """
    return f"hsv({hue}, {saturation}, {value})"


def temp_command(brightness: float, kelvin: int) -> str:
    """Build the ``temp({brightness},{temperature})`` command [D ColorPickerV2].

    Spaced spelling as sent live by the fork [O].
    """
    return f"temp({brightness}, {kelvin})"


def lcv2_circuit_level(circuit_type: str, raw: object) -> float | None:
    """Normalise one circuit's level state to a float (0 is dark), or ``None``.

    [I], unverified (LC-A.9-1). Port of fork ``lightcontroller.py:178``: Dimmer ``position`` and switch ``active``
    (anything >= 1 counts as on) are numbers; the ColorPickerV2 ``color`` contributes its brightness component via
    :func:`parse_color` — no second parser.
    """
    if circuit_type == "ColorPickerV2":
        color = parse_color(raw)
        if isinstance(color, HsvColor):
            return color.value
        if isinstance(color, TempColor):
            return color.brightness
        return None
    level = _number(raw)
    if level is None:
        return None
    if circuit_type == "Switch":
        return 1.0 if level >= 1 else 0.0
    return level


def _dedupe_label(label: str, used: set[str]) -> str:
    """Disambiguate duplicate labels with a numeric suffix [O fork select.py:60].

    ``Stand 1`` twice becomes ``Stand 1 (2)`` — Loxone does not enforce unique user labels.
    """
    candidate = label
    index = 2
    while candidate in used:
        candidate = f"{label} ({index})"
        index += 1
    used.add(candidate)
    return candidate


def plan_turn_on(
    *,
    current: HsvColor | TempColor | None = None,
    brightness_pct: float | None = None,
    request_hsv: HsvColor | None = None,
    request_kelvin: int | None = None,
    request_brightness_pct: float | None = None,
) -> str:
    """Build exactly one outgoing command for an RGB picker turn-on.

    Neutral port of fork ``colorpickers.py:65`` ``plan_turn_on`` (PC-03: a brightness-only request must never emit
    nothing). Precedence [O fork]: explicit request wins (colour, then temperature), otherwise the current colour
    keeps its coordinate system, otherwise ``setBrightness`` so a brightness-only call always emits something. The
    brightness on the wire is the requested one, or the last known one, or 100 % when nothing was ever reported
    (percent port of the fork's 255) [I], unverified (LC-A.9-2).
    """
    level = request_brightness_pct or brightness_pct
    if level is None and current is not None:
        level = current.value if isinstance(current, HsvColor) else current.brightness
    level = level or 100.0
    if request_hsv is not None:
        return hsv_command(request_hsv.hue, request_hsv.saturation, level)
    if request_kelvin is not None:
        return temp_command(level, request_kelvin)
    if isinstance(current, HsvColor):
        return hsv_command(current.hue, current.saturation, level)
    if isinstance(current, TempColor):
        return temp_command(level, current.kelvin)
    return f"setBrightness/{level:g}"


def plan_temp_turn_on(
    *,
    current: TempColor | None = None,
    brightness_pct: float | None = None,
    request_kelvin: int | None = None,
    request_brightness_pct: float | None = None,
    kelvin_range: tuple[int, int] = (DEFAULT_MIN_KELVIN, DEFAULT_MAX_KELVIN),
) -> str:
    """Build the outgoing command for a TunableWhite picker turn-on.

    Neutral port of fork ``colorpickers.py:95`` ``plan_temp_turn_on``. A plain turn-on (no request at all) sends
    ``setBrightness/<last known percent>`` — never ``On``: the ColorPickerV2 command list documents
    ``setBrightness``/``hsv()``/``temp()`` but no ``on`` [D, absence], and an unknown command is still answered with
    200 [O, AGENTS.md rule 7]. A missing temperature falls back to :data:`DEFAULT_TURN_ON_KELVIN` clamped into the
    picker's own range [I] (a 2200-3000 K block must never be sent 4000, upstream ``7cc7c77``), unverified
    (LC-A.9-2).
    """
    level = request_brightness_pct or brightness_pct
    if level is None and current is not None:
        level = current.brightness
    level = level or 100.0
    if request_kelvin is None and request_brightness_pct is None:
        return f"setBrightness/{level:g}"
    kelvin = request_kelvin if request_kelvin is not None else (current.kelvin if current else None)
    if kelvin is None:
        min_kelvin, max_kelvin = kelvin_range
        kelvin = min(max(DEFAULT_TURN_ON_KELVIN, min_kelvin), max_kelvin)
    return temp_command(level, kelvin)


def lightscene_scene_lookup(details: Mapping[str, object]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return the scene labels of a LightsceneRGB as ``(options, raw_labels)``.

    [D LightsceneRGB Details: ``sceneList`` is "An array of scene names".
    The fork (``select.py:175``, live check F#22 inconclusive) also saw a
    ``{number: name}`` dict shape, so a dict is accepted too — sorted by
    key, names as labels, non-blank strings only; a list entry that is
    not a non-blank string is skipped, a dict entry falls back to its key
    [I]. A missing or empty ``sceneList`` yields ``([], [])``: the PS-27
    degrade rule — a zero-option select is never created. Unverified:
    LC-A.9-3.
    """
    if not isinstance(details, Mapping):
        return (), ()
    scene_list = details.get("sceneList")
    raw: list[str] = []
    if isinstance(scene_list, Mapping):
        raw = [
            value.strip() if isinstance(value, str) and value.strip() else str(key)
            for key, value in sorted(scene_list.items(), key=lambda item: str(item[0]))
        ]
    elif isinstance(scene_list, list | tuple):
        raw = [item.strip() for item in scene_list if isinstance(item, str) and item.strip()]
    used: set[str] = set()
    return tuple(_dedupe_label(label, used) for label in raw), tuple(raw)


def lightscene_active_scene_option(
    value: object,
    options: tuple[str, ...],
    raw_labels: tuple[str, ...],
) -> str | None:
    """Map an ``activeScene`` stream value to one of ``options`` [I], unverified.

    (LC-A.9-3.) [D LightsceneRGB States: ``activeScene`` is "the current
    active scene number", so a number indexes the option list; the fork
    also matched the scene *name* (``select.py:207``, F#22 inconclusive)
    and that is kept: unknown values — renamed scenes, out-of-range
    indexes, non-scalars — return ``None`` so the consumer keeps its last
    option.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        index = int(value)
        return options[index] if 0 <= index < len(options) else None
    if isinstance(value, str):
        text = value.strip()
        if text in raw_labels:
            return options[list(raw_labels).index(text)]
        if text.lstrip("-").isdigit() and 0 <= int(text) < len(options):
            return options[int(text)]
    return None


def lightscene_scene_command(scene_number: int) -> str:
    """Build the command that activates one scene by number: ``{sceneNumber}``.

    [D LightsceneRGB Commands.]
    """
    return f"{scene_number}"


def lightscene_scene_command_by_name(name: str) -> str:
    """Build the fork's name-addressed scene command ``scene/{name}`` [I].

    Kept behind its own helper because the documented command addresses scenes by number [D]. Which form a
    Miniserver executes is unverified: LC-A.9-3.
    """
    return f"scene/{name}"


# ---------------------------------------------------------------------------
# typed states/details dataclasses
# ---------------------------------------------------------------------------


def _camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in rest)


def _build[T](cls: type[T], mapping: Mapping[str, str]) -> T:
    """Instantiate an all-optional states dataclass from a state-uuid mapping.

    Every field defaults to ``None`` when its camelCase wire name is absent — never ``KeyError`` (the WP-7.1 lesson,
    fork ``lightcontroller.py:287``).
    """
    wire = cast("DataclassInstance", cls)
    return cls(**{f.name: mapping.get(_camel(f.name)) for f in fields(wire)})


@dataclass(frozen=True, slots=True, kw_only=True)
class LightControllerV2States:
    """State uuids of a LightControllerV2 [D].

    Every state is optional per structure variant — missing is ``None``, never
    ``KeyError`` [O].
    """

    active_moods: str | None = None
    mood_list: str | None = None
    favorite_moods: str | None = None
    additional_moods: str | None = None
    circuit_names: str | None = None
    daylight_config: str | None = None
    presence: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class LightControllerV2Details:
    """Typed ``details`` of a LightControllerV2.

    [D] documents ``masterValue`` ("will always be present") and
    ``masterColor`` (only with colour sub-controls); in the wild
    ``masterValue`` is **missing on 13 of 20 controllers** [O, fork
    WP-7.1b] — the contradiction is part of LC-A.9-1, so both ends are
    optional here.
    """

    master_value: str | None = None
    master_color: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DimmerStates:
    """State uuids of a Dimmer / EIBDimmer [D Dimmer: position, min, max, step]; all optional [O]."""

    position: str | None = None
    min: str | None = None
    max: str | None = None
    step: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DimmerDetails:
    """Typed ``details`` of a Dimmer — the v17 section documents none [D, nothing else].

    ``layout`` strings appear in the wild and stay in :attr:`Control.raw`.
    """


class PickerType(StrEnum):
    """``details.pickerType`` of a ColorPickerV2 [D]."""

    RGB = "Rgb"
    LUMITECH = "Lumitech"
    TUNABLE_WHITE = "TunableWhite"

    @classmethod
    def from_value(cls, value: object) -> PickerType | None:
        """Map the documented spellings; anything else is ``None``.

        The fork fixture's numeric 0/1/2 is fixture fiction, not the wire [D/O].
        """
        if isinstance(value, str):
            try:
                return cls(value)
            except ValueError:
                return None
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class ColorPickerV2States:
    """State uuids of a ColorPickerV2 [D color/sequence/sequenceColorIdx]."""

    color: str | None = None
    sequence: str | None = None
    sequence_color_idx: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ColorPickerV2Details:
    """Typed ``details`` of a ColorPickerV2 [D pickerType/TWMin/TWMax]."""

    picker_type: PickerType | None = None
    tw_min: int | None = None
    tw_max: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class LightsceneRGBStates:
    """State uuids of a LightsceneRGB.

    ``active_scene`` and ``color`` are documented [D]; ``red``/``green``/ ``blue`` are observed on real blocks [O]
    but in no document.
    """

    active_scene: str | None = None
    color: str | None = None
    red: str | None = None
    green: str | None = None
    blue: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class LightsceneRGBDetails:
    """Typed ``details`` of a LightsceneRGB [D sceneList].

    ``scene_list`` keeps the raw value — use :func:`lightscene_scene_lookup` to read it.
    """

    scene_list: Mapping[str, object] | tuple[object, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class CentralControlRef:
    """One entry of a central object's ``details.controls`` [D Central Objects].

    ``uuid`` is the control's uuid, ``id`` the id for the selectedcontrols command.
    """

    uuid: str
    id: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CentralLightControllerDetails:
    """Typed ``details`` of a CentralLightController [D Central Objects]."""

    controls: tuple[CentralControlRef, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class CentralLightControllerStates:
    """Central objects carry no own states in the v17 section [D].

    The empty type keeps the ``typed_states`` contract uniform.
    """


# ---------------------------------------------------------------------------
# control classes
# ---------------------------------------------------------------------------


class LightControllerV2(Control):
    """LightControllerV2: light scenes ("moods") over circuit sub-controls.

    [D LightControllerV2.] On/off is derived, not streamed: use
    :func:`lcv2_is_on` with the decoded ``activeMoods``, the master
    position and the decoded circuit levels. Moods double as HA effects
    and scenes (B.6/B.7).
    """

    loxone_type: ClassVar[str] = "LightControllerV2"

    @property
    def typed_states(self) -> LightControllerV2States:
        """The state uuids of this controller (missing states ``None``)."""
        return _build(LightControllerV2States, self.states)

    @property
    def typed_details(self) -> LightControllerV2Details:
        """``masterValue``/``masterColor``; ``None`` ends are normal [O]."""
        details = self.details
        master_value = details.get("masterValue")
        master_color = details.get("masterColor")
        return LightControllerV2Details(
            master_value=master_value if isinstance(master_value, str) else None,
            master_color=master_color if isinstance(master_color, str) else None,
        )

    @property
    def master_control(self) -> Control | None:
        """The master-brightness sub-control, or ``None`` when there is none.

        13 of the maintainer's 20 controllers have none [O]. Found by the fork rule [O ``lightcontroller.py:239``]:
        a sub-control whose file key contains ``masterValue`` and whose type is Dimmer or EIBDimmer.
        """
        for sub in self.sub_controls:
            if "masterValue" in sub.uuid and sub.type in ("Dimmer", "EIBDimmer"):
                return sub
        return None

    @property
    def master_color_control(self) -> Control | None:
        """The master-colour (ColorPickerV2) sub-control, or ``None``.

        [D masterColor only with colour circuits.]
        """
        for sub in self.sub_controls:
            if "masterColor" in sub.uuid:
                return sub
        return None

    @property
    def circuit_controls(self) -> tuple[Control, ...]:
        """The circuit sub-controls (Dimmer / Switch / ColorPickerV2).

        Masters excluded — the masters are not circuits [O fork ``lightcontroller.py:245``]. Sub-controls of unknown
        types stay plain :class:`~aioloxone.structure.model.Control` instances [D policy R4 §3.8].
        """
        return tuple(
            sub for sub in self.sub_controls if "masterValue" not in sub.uuid and "masterColor" not in sub.uuid
        )

    def decode(self, state_name: str, raw: object) -> object | None:
        """Decode one streamed state value [D LightControllerV2 States].

        ``activeMoods``/``favoriteMoods``/``additionalMoods`` → ``tuple[int, ...] | None``; ``moodList`` →
        ``tuple[Mood, ...]``; ``presence`` → ``int | None`` (bitmask); ``circuitNames``/``daylightConfig`` → the
        parsed JSON value or ``None``. Unknown names → ``None``.
        """
        decoded: object | None
        match state_name:
            case "activeMoods" | "favoriteMoods" | "additionalMoods":
                decoded = self._decode_mood_ids(raw)
            case "moodList":
                decoded = parse_mood_list(raw)
            case "presence":
                value = _strict_number(raw)
                decoded = int(value) if value is not None and value.is_integer() else None
            case "circuitNames" | "daylightConfig":
                decoded = _decode_json_state(raw)
            case _:
                decoded = None
        return decoded

    @staticmethod
    def _decode_mood_ids(raw: object) -> tuple[int, ...] | None:
        """Return the mood ids of a JSON array (string or parsed), or ``None``.

        [D activeMoods "a list of mood ids".]
        """
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                return None
        if not isinstance(raw, list):
            return None
        ids = [lcv2_mood_id(entry) for entry in raw]
        return tuple(entry for entry in ids if entry is not None)

    def command_turn_on(self, mood_list: Iterable[Mood | Mapping[str, object]] | None = None) -> str:
        """Build the plain turn-on command [I].

        Prefers the all-on mood, then the first non-off mood, then ``plus`` — :func:`lcv2_plain_turn_on_command`,
        unverified (LC-A.9-1).
        """
        return lcv2_plain_turn_on_command(mood_list)

    def command_turn_off(self) -> str:
        """Build the turn-off command: ``changeTo/0`` [D "moodID 0 is always off"]."""
        return "changeTo/0"

    def command_change_mood(self, mood_id: int) -> str:
        """Build the command that activates one mood, deactivating the rest [D]."""
        return f"changeTo/{mood_id}"

    def command_plus(self) -> str:
        """Build the next-mood command [D ``plus``]."""
        return "plus"

    def command_minus(self) -> str:
        """Build the previous-mood command [D ``minus``]."""
        return "minus"

    def command_learn(self, mood_id: int, name: str) -> str:
        """Build the command that learns current outputs into a mood [D]."""
        return f"learn/{mood_id}/{name}"

    def command_presence(self, *, enabled: bool) -> str:
        """Build the presence enable/disable command [D ``presence/{on,off}``]."""
        return "presence/on" if enabled else "presence/off"


def _decode_json_state(raw: object) -> object | None:
    """Return the parsed JSON of a streamed object/array state, or ``None``."""
    if isinstance(raw, str):
        try:
            parsed: object = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None
        return parsed
    return raw if isinstance(raw, dict | list) else None


class Dimmer(Control):
    """Dimmer circuit or standalone dimmer block.

    [D Dimmer: states ``position``/``min``/``max``/``step``; commands ``on`` (last known position), ``off``,
    ``{pos}``. Brightness rescales to the streamed min/max span — see :func:`percent_to_position` [O live-verified].
    """

    loxone_type: ClassVar[str] = "Dimmer"

    @property
    def typed_states(self) -> DimmerStates:
        """The state uuids of this dimmer (missing states ``None``)."""
        return _build(DimmerStates, self.states)

    @property
    def typed_details(self) -> DimmerDetails:
        """The v17 Dimmer section documents no details."""
        return DimmerDetails()

    def decode(self, state_name: str, raw: object) -> float | None:
        """Decode a position/min/max/step stream to a finite float [D].

        ``None`` for a non-numeric feed or an unknown state name.
        """
        if state_name in self.typed_states.__dataclass_fields__:
            return _strict_number(raw)
        return None

    def command_on(self) -> str:
        """Build the switch-on command (last known position) [D ``on``]."""
        return "on"

    def command_off(self) -> str:
        """Build the switch-off command (position goes to 0) [D ``off``]."""
        return "off"

    def command_set_position(self, position: float) -> str:
        """Build the absolute-position command [D ``{pos}``, clamped server-side]."""
        return f"{position:g}"


class EIBDimmer(Dimmer):
    """An ``EIBDimmer`` — handled by the fork like a Dimmer.

    Named by no Structure File version [R, R4 §3.8 / skill controls.md]; it behaves like a Dimmer [O via the fork].
    """

    loxone_type: ClassVar[str] = "EIBDimmer"


class ColorPickerV2(Control):
    """ColorPickerV2 circuit or standalone picker: RGB, TunableWhite or Lumitech.

    The variant comes from ``details.pickerType`` [D ColorPickerV2]. The ``color`` state carries either an
    ``hsv(...)`` or a ``temp(...)`` string [D]; the picker's documented commands are ``hsv()``, ``temp()``,
    ``setBrightness/{value}``, ``daylight()`` and the sequence commands — there is **no** ``on`` command [D], and an
    unknown command still answers ``Code 200`` (AGENTS.md rule 7), so off is ``setBrightness/0`` [O fork].
    """

    loxone_type: ClassVar[str] = "ColorPickerV2"

    @property
    def typed_states(self) -> ColorPickerV2States:
        """The state uuids of this picker (missing states ``None``)."""
        return _build(ColorPickerV2States, self.states)

    @property
    def typed_details(self) -> ColorPickerV2Details:
        """``pickerType`` / ``TWMin`` / ``TWMax`` [D]."""
        details = self.details
        return ColorPickerV2Details(
            picker_type=PickerType.from_value(details.get("pickerType")),
            tw_min=_opt_int(details.get("TWMin", details.get("minKelvin"))),
            tw_max=_opt_int(details.get("TWMax", details.get("maxKelvin"))),
        )

    @property
    def color_temp_range(self) -> tuple[int, int]:
        """This picker's colour-temperature range.

        [D/I, :func:`color_temp_range`, unverified LC-A.9-2].
        """
        return color_temp_range(self.details)

    def decode(self, state_name: str, raw: object) -> HsvColor | TempColor | int | None:
        """Decode ``color`` via :func:`parse_color`.

        ``sequenceColorIdx`` → ``int`` (-1 = no sequence active [D]); ``sequence`` (a JSON object) and unknown names
        → ``None`` (stays raw).
        """
        if state_name == "color":
            return parse_color(raw)
        if state_name == "sequenceColorIdx":
            value = _strict_number(raw)
            return int(value) if value is not None and value.is_integer() else None
        return None

    def command_hsv(self, hue: float, saturation: float, value: float) -> str:
        """Build the set-RGB-colour command [D ``hsv({hue},{saturation},{value})``]."""
        return hsv_command(hue, saturation, value)

    def command_temp(self, brightness: float, kelvin: int) -> str:
        """Build the set-temperature command [D ``temp({brightness},{temperature})``]."""
        return temp_command(brightness, kelvin)

    def command_set_brightness(self, value: float) -> str:
        """Build the set-brightness command [D ``setBrightness/{value}``, 0 = off]."""
        return f"setBrightness/{value:g}"

    def command_turn_off(self) -> str:
        """Build the off command as ``setBrightness/0``.

        The documented vocabulary [D]; there is no ``on``/``off`` command list entry [D, absence].
        """
        return "setBrightness/0"


class LightControllerSwitch(Switch):
    """The Loxone ``Switch`` circuit of a LightControllerV2.

    The circuit shares its Loxone type with the standalone ``Switch`` block, so the registry resolves both to
    :class:`~aioloxone.controls.inputs.Switch` (one name per type, ``aioloxone.controls.build_registry``). This
    documented alias exists for consumers (B.6) that want to name the light-entity view of an LCV2 switch circuit
    distinctly; behaviour is identical [D Switch states and commands, D LightControllerV2 Subcontrols].
    """

    loxone_type: ClassVar[str] = "Switch"


class LightsceneRGB(Control):
    """LightsceneRGB: an RGB scene controller.

    [D LightsceneRGB: states ``activeScene``/``color``, commands ``on`` (all on), ``off`` (scene 0),
    ``{sceneNumber}``, ``{sceneNumber}/learn``; **no colour-set command is documented** [D, absence].
    ``red``/``green``/``blue`` states are observed [O]. The fork's write path (``scene/{name}``) matched nothing
    documented and the 2026-09-10 live check was inconclusive (F#22) — see :func:`lightscene_scene_command_by_name`
    and LC-A.9-3.
    """

    loxone_type: ClassVar[str] = "LightsceneRGB"

    @property
    def typed_states(self) -> LightsceneRGBStates:
        """The state uuids of this block (missing states ``None``)."""
        return _build(LightsceneRGBStates, self.states)

    @property
    def typed_details(self) -> LightsceneRGBDetails:
        """``sceneList`` raw [D]; read it with :func:`lightscene_scene_lookup`."""
        scene_list = self.details.get("sceneList")
        if isinstance(scene_list, list | tuple):
            return LightsceneRGBDetails(scene_list=tuple(scene_list))
        if isinstance(scene_list, Mapping):
            return LightsceneRGBDetails(scene_list=MappingProxyType(dict(scene_list)))
        return LightsceneRGBDetails()

    def scene_options(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """Return this block's ``(options, raw_labels)`` [I].

        See :func:`lightscene_scene_lookup`, unverified (LC-A.9-3).
        """
        return lightscene_scene_lookup(self.details)

    def decode(self, state_name: str, raw: object) -> HsvColor | TempColor | int | None:
        """Decode ``color`` via :func:`parse_color`.

        ``activeScene`` and the observed ``red``/``green``/``blue`` → ``int`` [O]; unknown names → ``None``.
        """
        if state_name == "color":
            return parse_color(raw)
        if state_name in ("activeScene", "red", "green", "blue"):
            value = _strict_number(raw)
            return int(value) if value is not None and value.is_integer() else None
        return None

    def command_on(self) -> str:
        """Build the all-on command [D ``on``: "All on"]."""
        return "on"

    def command_off(self) -> str:
        """Build the command that enables lightscene 0 ("All off") [D ``off``]."""
        return "off"

    def command_scene(self, scene_number: int) -> str:
        """Build the activate-scene command [D ``{sceneNumber}``]."""
        return lightscene_scene_command(scene_number)

    def command_learn(self, scene_number: int) -> str:
        """Build the override-scene-with-current-colour command [D].

        (``{sceneNumber}/learn``; no new scene is created.)
        """
        return f"{scene_number}/learn"


class CentralLightController(Control):
    """CentralLightController: a cross-project group of light controls.

    Model only for 1.0 (WP-A.9): [D Central Objects] types it through ``details.controls``; the
    ``selectedcontrols/{ids}/{command}`` and ``setMoods/...`` commands stay unmodelled until a consumer needs them.
    """

    loxone_type: ClassVar[str] = "CentralLightController"

    @property
    def typed_states(self) -> CentralLightControllerStates:
        """Central objects carry no own documented states [D]."""
        return CentralLightControllerStates()

    @property
    def typed_details(self) -> CentralLightControllerDetails:
        """The referenced controls [D Central Objects ``controls``]."""
        refs: list[CentralControlRef] = []
        entries = self.details.get("controls")
        if isinstance(entries, list):
            for entry in entries:
                if not isinstance(entry, Mapping):
                    continue
                uuid = entry.get("uuid")
                control_id = _opt_int(entry.get("id"))
                if isinstance(uuid, str) and uuid and control_id is not None:
                    refs.append(CentralControlRef(uuid=uuid, id=control_id))
        return CentralLightControllerDetails(controls=tuple(refs))


TYPES: tuple[type[Control], ...] = (
    LightControllerV2,
    Dimmer,
    EIBDimmer,
    ColorPickerV2,
    LightsceneRGB,
    CentralLightController,
)
"""The Loxone types this module registers.

``Switch`` (the LCV2 circuit type) is registered by
:mod:`aioloxone.controls.inputs` — one name may only be registered once
(``build_registry`` raises otherwise) — see :class:`LightControllerSwitch`.
"""
