"""Pushbuttons, sliders, text/radio/value inputs and info-only blocks (WP-A.9).

Typed :class:`~aioloxone.structure.model.Control` subclasses and pure helpers for the input/sensor block family:
Switch, TimedSwitch, Pushbutton, UpDownDigital, UpDownAnalog, Slider, ValueSelector, Radio, TextInput,
InfoOnlyAnalog, InfoOnlyDigital, InfoOnlyText and TextState.

Ported behaviour comes from the PyLoxone fork at ``d266d8e`` (``switch.py``, ``button.py``, ``select.py``,
``number.py``, ``text.py``, ``binary_sensor.py``, ``sensor.py``), working on the A.8 typed model in neutral types —
no Home Assistant import, no HA device classes (the device class mapping is the integration's, B.13).

Evidence tags follow skill ``loxone-protocol``: [D] *Structure File* v17, [O] observed (fork ``F#<n>``), [I]
inferred behind a named helper with a ``LC-A.9-<n>`` entry in ``LIVE- CHECKS.md``. Command builders return the
command part for ``jdev/sps/io/<uuidAction>/<command>`` — ``aioloxone.protocol.commands.io()`` (A.4) wraps it; it
does not exist on this branch yet.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, fields
from enum import IntEnum, StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, ClassVar, Final, cast

from aioloxone.structure.model import Control

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

__all__ = [
    "LOXONE_ERROR_VALUE",
    "MAX_TEXT_STATE_LENGTH",
    "TYPES",
    "DigitalKind",
    "InfoOnlyAnalog",
    "InfoOnlyAnalogDetails",
    "InfoOnlyAnalogStates",
    "InfoOnlyDigital",
    "InfoOnlyDigitalDetails",
    "InfoOnlyDigitalStates",
    "InfoOnlyText",
    "InfoOnlyTextDetails",
    "InfoOnlyTextStates",
    "Pushbutton",
    "PushbuttonDetails",
    "PushbuttonKind",
    "PushbuttonStates",
    "Radio",
    "RadioDetails",
    "RadioOption",
    "RadioStates",
    "Slider",
    "SliderDetails",
    "SliderStates",
    "Switch",
    "SwitchDetails",
    "SwitchStates",
    "TextInput",
    "TextInputDetails",
    "TextInputStates",
    "TextState",
    "TextStateDetails",
    "TextStateStates",
    "TimedSwitch",
    "TimedSwitchDetails",
    "TimedSwitchStates",
    "UpDownAnalog",
    "UpDownAnalogDetails",
    "UpDownAnalogStates",
    "UpDownDigital",
    "UpDownDigitalStates",
    "UpDownDirection",
    "ValueSelector",
    "ValueSelectorDetails",
    "ValueSelectorStates",
    "analog_value",
    "digital_value_is_on",
    "infer_digital_kind",
    "radio_options",
    "text_input_command",
    "text_state_icon_and_color",
    "timed_switch_is_on",
    "updown_hold_command",
    "updown_pulse_command",
]

#: The Miniserver's "no reading" sentinel on analog streams: the fork's
#: ``ERROR_VALUE`` == -1, which the fork mapped to *no value* (PS-09) [O].
#: Whether a real -1 reading can occur on an InfoOnlyAnalog is not
#: documented — same open question as the fork, kept in one place.
LOXONE_ERROR_VALUE: Final = -1.0

#: Cap of a text state value (the fork's ``MAX_TEXT_LENGTH``; HA rejects
#: longer states — the constant is neutral so B can import it) [X fork].
MAX_TEXT_STATE_LENGTH: Final = 255


# ---------------------------------------------------------------------------
# pure helpers
# ---------------------------------------------------------------------------


def _strict_number(value: object) -> float | None:
    """Numeric value or numeric string (finite); ``bool`` is not a number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            return None
    if not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def _opt_int(value: object) -> int | None:
    number = _strict_number(value)
    if number is None or not number.is_integer():
        return None
    return int(number)


def digital_value_is_on(value: object) -> bool | None:
    """Decode a digital sensor value from the wire [O/I], fork ``binary_sensor.py:95`` (WP-7.3).

    ``None`` means *no information* — the caller keeps its previous state (and stays unknown
    before the first value):

    * ``bool``: as it is.
    * number: above zero is on (a smoke level of 0.5 or 2 is an alarm) [O].
    * string that parses as a number: the number rule — ``"0"`` and ``"0.0"`` are off (the
      shared upstream bug read every non-``"off"`` string, ``"0"`` included, as on [X]).
    * ``"on"`` / ``"off"`` in any case: as they say.
    * empty string or anything else: no information.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return value > 0
    if isinstance(value, str):
        text = value.strip().lower()
        try:
            number = float(text)
        except ValueError:
            if text == "on":
                return True
            if text == "off":
                return False
        else:
            return number > 0
    return None


class DigitalKind(StrEnum):
    """Neutral kind vocabulary an ``InfoOnlyDigital`` may represent [I].

    This is the inference result before any Home Assistant device class mapping (which
    stays in B.13).
    """

    OPENING = "opening"
    DOOR = "door"
    WINDOW = "window"
    MOTION = "motion"
    MOVING = "moving"
    SMOKE = "smoke"
    GAS = "gas"
    MOISTURE = "moisture"
    VIBRATION = "vibration"
    POWER = "power"


def _normalize_label(label: object) -> str | None:
    """Normalise a text label to its canonical lowercase space-normalised form [O fork ``binary_sensor.py:129``].

    ``None`` for non-strings.
    """
    if not isinstance(label, str):
        return None
    normalized = " ".join(label.split())
    return normalized.casefold() or None


#: on/off text phrase → kind. Both sources are user data in any language,
#: so the table carries the common EN/DE spellings; unknown text degrades
#: to ``None`` [I, fork ``binary_sensor.py:55``, unverified LC-A.9-6].
_DIGITAL_TEXT_PHRASES: Mapping[str, DigitalKind] = MappingProxyType(
    {
        "open": DigitalKind.OPENING,
        "closed": DigitalKind.OPENING,
        "offen": DigitalKind.OPENING,
        "zugefallen": DigitalKind.OPENING,
        "door open": DigitalKind.DOOR,
        "door closed": DigitalKind.DOOR,
        "tür offen": DigitalKind.DOOR,
        "tür zu": DigitalKind.DOOR,
        "moving": DigitalKind.MOVING,
        "motion": DigitalKind.MOTION,
        "bewegung": DigitalKind.MOTION,
        "bewegung erkannt": DigitalKind.MOTION,
        "smoke": DigitalKind.SMOKE,
        "rauch": DigitalKind.SMOKE,
        "gas": DigitalKind.GAS,
        "water leak": DigitalKind.MOISTURE,
        "flood": DigitalKind.MOISTURE,
        "water": DigitalKind.MOISTURE,
        "wasserschaden": DigitalKind.MOISTURE,
        "vibration": DigitalKind.VIBRATION,
        "window open": DigitalKind.WINDOW,
        "window closed": DigitalKind.WINDOW,
        "fenster offen": DigitalKind.WINDOW,
        "fenster zu": DigitalKind.WINDOW,
    }
)

#: category name substring → kind (EN/DE, lowercase) [I, fork
#: ``binary_sensor.py:83``, unverified LC-A.9-6].
_DIGITAL_CATEGORY_KEYWORDS: tuple[tuple[tuple[str, ...], DigitalKind], ...] = (
    (("door", "tür"), DigitalKind.DOOR),
    (("window", "fenster"), DigitalKind.WINDOW),
    (("motion", "bewegung"), DigitalKind.MOTION),
    (("smoke", "rauch"), DigitalKind.SMOKE),
    (("gas",), DigitalKind.GAS),
    (("water", "leak", "flood", "wasserschaden"), DigitalKind.MOISTURE),
    (("vibration",), DigitalKind.VIBRATION),
    (("energy", "power"), DigitalKind.POWER),
)


def infer_digital_kind(details: Mapping[str, object] | None, category: str | None) -> DigitalKind | None:
    """Infer what an ``InfoOnlyDigital`` represents [I, fork ``binary_sensor.py:152``; live check F#16].

    Unverified (LC-A.9-6). The control's own on/off text (``details.text.{on,off}`` [D
    InfoOnlyDigital Details]) wins over the category name; both are user data in any
    language, everything is ``.get``-guarded, and unknown inputs degrade to ``None``
    instead of aborting the caller. The result is the neutral :class:`DigitalKind`; the
    Home Assistant device class mapping stays in B.13.
    """
    text = details.get("text") if isinstance(details, Mapping) else None
    if isinstance(text, Mapping):
        for label in (text.get("on"), text.get("off")):
            phrase = _normalize_label(label)
            if phrase is not None and (kind := _DIGITAL_TEXT_PHRASES.get(phrase)) is not None:
                return kind
    if isinstance(category, str):
        needle = category.casefold()
        for keywords, kind in _DIGITAL_CATEGORY_KEYWORDS:
            if any(keyword in needle for keyword in keywords):
                return kind
    return None


def analog_value(value: object) -> object:
    """Normalise an ``InfoOnlyAnalog`` stream value [O, fork ``sensor.py:361`` ``_analog_value`` (PS-09)].

    ``None`` and the sentinel :data:`LOXONE_ERROR_VALUE` mean "no reading" and map to
    ``None``; everything else passes through unchanged (the format string decides the
    display).
    """
    if value is None:
        return None
    if isinstance(value, int | float) and not isinstance(value, bool) and float(value) == LOXONE_ERROR_VALUE:
        return None
    return value


def text_state_icon_and_color(raw: object) -> Mapping[str, str]:
    """Parse a TextState ``iconAndColor`` payload [D TextState States, since 13.1].

    The payload is JSON ``{"icon": "Icons/….svg", "color": "#45864A"}``; anything that is
    not a JSON object with non-blank string values yields an empty mapping (fork
    ``sensor.py:1449``; payload shape seen live, F#25 [O/I], unverified LC-A.9-7).
    """
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    if not isinstance(raw, Mapping):
        return {}
    parsed: dict[str, str] = {}
    for key in ("icon", "color"):
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            parsed[key] = value.strip()
    return parsed


def text_input_command(value: str) -> str:
    """Build the wire payload for a TextInput command [D TextInput Commands ``{text}``].

    The new text goes out as one path segment.

    Only what breaks that path is percent-encoded — ``%`` (first, so an existing ``%2F``
    cannot pass for an escape), ``/``, ``?``, ``#``; everything else goes out raw, including
    non-ASCII text and ``SET(Ap;Fav;4)``, which the README recipe sends raw on real hardware
    [I, fork ``text.py:25`` WP-7.3/WP-7.8; not ``quote()``, which always encodes non-ASCII].
    Unverified: LC-A.9-5 (F#31).

    Lives here, not in ``protocol/commands`` (A.4), because that module does not exist yet
    on this branch (WP-A.9 §"Code from earlier WPs").
    """
    escaped = value.replace("%", "%25")
    for char, code in (("/", "%2F"), ("?", "%3F"), ("#", "%23")):
        escaped = escaped.replace(char, code)
    return escaped


@dataclass(frozen=True, slots=True, kw_only=True)
class RadioOption:
    """One option of a Radio block [D Radio Details ``outputs``].

    ``number`` is the Loxone output id sent as the bare ``{id}`` command; the all-off entry uses number ``0`` (only
    selectable via ``reset``) [D].
    """

    number: int
    label: str


#: Fallback label of the all-off option when ``details.allOff`` names it
#: only vaguely (fork ``select.py:25``) [I].
_ALL_OFF_DEFAULT_LABEL: Final = "All off"


def _dedupe_label(label: str, used: set[str]) -> str:
    """Disambiguate duplicate labels with `` (2)``, `` (3)`` … [O fork ``select.py:60``].

    Loxone does not enforce unique output names.
    """
    candidate = label
    index = 2
    while candidate in used:
        candidate = f"{label} ({index})"
        index += 1
    used.add(candidate)
    return candidate


def radio_options(details: Mapping[str, object]) -> tuple[RadioOption, ...]:
    """Build the option list of a Radio block from its details (port of fork ``select.py:72`` ``build_option_maps``).

    [D Radio Details]: ``outputs`` maps output ids (1-16, possibly with gaps) to names; the
    options come out sorted by id, duplicate labels get a numeric suffix [O fork]. The all-
    off option (number 0) is included **only when ``allOff`` carries a non-empty label** [D:
    "Empty string if selecting neither one of the outputs is not an option"] — the fork also
    offered it for an empty ``allOff`` string with a fallback label; the document wins (see
    the report).
    """
    mapping = details if isinstance(details, Mapping) else {}
    options: list[RadioOption] = []
    used: set[str] = set()
    all_off = mapping.get("allOff")
    if isinstance(all_off, str) and all_off.strip():
        options.append(RadioOption(number=0, label=_dedupe_label(all_off.strip(), used)))
    outputs = mapping.get("outputs")
    if isinstance(outputs, Mapping):
        numbered: list[tuple[int, str]] = []
        for key, label in outputs.items():
            number = _opt_int(key)
            if number is not None and isinstance(label, str) and label.strip():
                numbered.append((number, label.strip()))
        for number, label in sorted(numbered):
            options.append(RadioOption(number=number, label=_dedupe_label(label, used)))
    return tuple(options)


class UpDownDirection(StrEnum):
    """One side of an UpDown rocker input."""

    UP = "up"
    DOWN = "down"


def updown_pulse_command(direction: UpDownDirection) -> str:
    """Return the documented pulse command for one rocker side: ``PulseUp`` / ``PulseDown`` [D].

    Documented under UpDownLeftRight digital, "since Config 8.0".
    The fork sent ``UpOn``/``DownOn`` instead (F#18) — verification debt 7 asks which one a
    press should use; see LC-A.9-4 and :func:`updown_hold_command`.
    """
    return "PulseUp" if direction is UpDownDirection.UP else "PulseDown"


def updown_hold_command(direction: UpDownDirection, *, active: bool = True) -> str:
    """Return the hold commands ``UpOn``/``UpOff``/``DownOn``/``DownOff`` [D UpDownLeftRight digital].

    The fork pressed with these [O F#18]; which spelling a press wants is LC-A.9-4.
    """
    side = "Up" if direction is UpDownDirection.UP else "Down"
    return f"{side}{'On' if active else 'Off'}"


def timed_switch_is_on(deactivation_delay: float | None) -> bool | None:
    """On/off of a TimedSwitch derived from ``deactivationDelay``.

    [D TimedSwitch States]: ``0`` = the output is turned off, ``-1`` = permanently on, anything else counts down
    (output active). Unknown until the first value → ``None``.
    """
    if deactivation_delay is None:
        return None
    return deactivation_delay != 0.0


# ---------------------------------------------------------------------------
# typed states/details dataclasses
# ---------------------------------------------------------------------------


def _build[T](cls: type[T], mapping: Mapping[str, str]) -> T:
    """Instantiate an all-optional states dataclass from a state-uuid mapping.

    Absent wire names become ``None``, never ``KeyError`` (WP-7.1 lesson).
    """
    return cls(**{f.name: mapping.get(_camel(f.name)) for f in fields(cast("DataclassInstance", cls))})


def _camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in rest)


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchStates:
    """State uuids of a Switch [D Switch: ``active``, ``lockedOn``]."""

    active: str | None = None
    locked_on: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchDetails:
    """The v17 Switch section documents no details [D]."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TimedSwitchStates:
    """State uuids of a TimedSwitch [D TimedSwitch]."""

    deactivation_delay: str | None = None
    deactivation_delay_total: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TimedSwitchDetails:
    """Typed ``details`` of a TimedSwitch [D ``isStairwayLs``]."""

    is_stairway_ls: bool | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PushbuttonStates:
    """State uuids of a Pushbutton [D Pushbutton: ``active``]."""

    active: str | None = None


class PushbuttonKind(IntEnum):
    """``details.type`` of a Pushbutton [D: ``511`` scene, ``71`` virtual input, missing = push button].

    :attr:`PUSH_BUTTON` carries the sentinel ``-1`` because the wire has no value for it — absence *is* the signal
    [D].
    """

    SCENE = 511
    VIRTUAL_INPUT = 71
    PUSH_BUTTON = -1


@dataclass(frozen=True, slots=True, kw_only=True)
class PushbuttonDetails:
    """Typed ``details`` of a Pushbutton [D type 511/71/missing]."""

    kind: PushbuttonKind = PushbuttonKind.PUSH_BUTTON


@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownDigitalStates:
    """The UpDownLeftRight-digital block documents commands only [D].

    The empty type keeps the ``typed_states`` contract uniform.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownDigitalDetails:
    """The v17 UpDownLeftRight-digital section documents no details [D]."""


@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownAnalogStates:
    """State uuids of an UpDownLeftRight-analog block [D: ``value``, ``error``]."""

    value: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownAnalogDetails:
    """Typed ``details`` of an analog rocker [D: format, min, max, step]."""

    format: str | None = None
    min: float | None = None
    max: float | None = None
    step: float | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SliderStates:
    """State uuids of a Slider [D Slider: ``value``, ``error``]."""

    value: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SliderDetails:
    """Typed ``details`` of a Slider [D: format, min, max, step]."""

    format: str | None = None
    min: float | None = None
    max: float | None = None
    step: float | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ValueSelectorStates:
    """State uuids of a ValueSelector [D: ``min``, ``max``, ``step``, ``value``].

    The range arrives as *states*, not details [O fork #522].
    """

    min: str | None = None
    max: str | None = None
    step: str | None = None
    value: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ValueSelectorDetails:
    """Typed ``details`` of a ValueSelector [D: ``increaseOnly``, ``format``]."""

    increase_only: bool = False
    format: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RadioStates:
    """State uuids of a Radio block [D: ``activeOutput``]."""

    active_output: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RadioDetails:
    """Typed ``details`` of a Radio block [D: ``allOff``, ``outputs``]."""

    all_off: str | None = None
    outputs: Mapping[int, str] = MappingProxyType({})


@dataclass(frozen=True, slots=True, kw_only=True)
class TextInputStates:
    """State uuids of a TextInput [D: ``text``]."""

    text: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TextInputDetails:
    """Typed ``details`` of a TextInput.

    ``maxLength``/``retain`` appear on real blocks and in the fork fixture but are not
    listed in the v17 section [O].
    """

    max_length: int | None = None
    retain: bool | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyAnalogStates:
    """State uuids of an InfoOnlyAnalog [D: ``value``]."""

    value: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyAnalogDetails:
    """Typed ``details`` of an InfoOnlyAnalog [D: ``format``]."""

    format: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyDigitalStates:
    """State uuids of an InfoOnlyDigital [D: ``active``]."""

    active: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyDigitalDetails:
    """Typed ``details`` of an InfoOnlyDigital [D: ``text.on``/``text.off``]."""

    on_text: str | None = None
    off_text: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyTextStates:
    """State uuids of an InfoOnlyText [D: ``text``]."""

    text: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyTextDetails:
    """Typed ``details`` of an InfoOnlyText [D: ``format``]."""

    format: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TextStateStates:
    """State uuids of a TextState ("Status" block) [D: ``textAndIcon``, ``iconAndColor`` (since 13.1)]."""

    text_and_icon: str | None = None
    icon_and_color: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TextStateDetails:
    """The v17 TextState section documents no details [D]."""


# ---------------------------------------------------------------------------
# control classes
# ---------------------------------------------------------------------------


class Switch(Control):
    """Switch block (also the LightControllerV2 ``Switch`` circuit).

    See :class:`~aioloxone.controls.lighting.LightControllerSwitch`.
    [D Switch: states ``active``, ``lockedOn``; commands ``on``, ``off``.] ``active``
    decodes through :func:`digital_value_is_on` — unknown until the first value [O fork
    PS-02: the circuit must not read as the string "unknown" = truthy].
    """

    loxone_type: ClassVar[str] = "Switch"

    @property
    def typed_states(self) -> SwitchStates:
        """The state uuids of this switch (missing states ``None``)."""
        return _build(SwitchStates, self.states)

    @property
    def typed_details(self) -> SwitchDetails:
        """The v17 Switch section documents no details [D]."""
        return SwitchDetails()

    def decode(self, state_name: str, raw: object) -> bool | None:
        """Decode ``active``/``lockedOn`` to ``bool | None`` [D state meanings].

        Decoding rule :func:`digital_value_is_on` [O].
        """
        if state_name in ("active", "lockedOn"):
            return digital_value_is_on(raw)
        return None

    def command_on(self) -> str:
        """Activate the switch [D ``on``]."""
        return "on"

    def command_off(self) -> str:
        """Deactivate the switch [D ``off``]."""
        return "off"


class TimedSwitch(Control):
    """TimedSwitch: stairwell light / comfort switch.

    [D TimedSwitch: states ``deactivationDelay``/``deactivationDelayTotal``; commands ``on``
    (permanent), ``off``, ``pulse`` (countdown — semantics of ``pulse`` depend on
    ``isStairwayLs`` [D], consumers must not assume "start countdown" for a comfort switch).
    """

    loxone_type: ClassVar[str] = "TimedSwitch"

    @property
    def typed_states(self) -> TimedSwitchStates:
        """The state uuids of this timed switch (missing states ``None``)."""
        return _build(TimedSwitchStates, self.states)

    @property
    def typed_details(self) -> TimedSwitchDetails:
        """``isStairwayLs`` [D]; ``None`` when the block carries none."""
        raw = self.details.get("isStairwayLs")
        return TimedSwitchDetails(is_stairway_ls=raw if isinstance(raw, bool) else None)

    @property
    def is_stairway_light(self) -> bool | None:
        """Return the configured switch kind [D ``isStairwayLs``].

        True = stairwell light switch, False = comfort/multifunction, ``None`` = not
        published.
        """
        return self.typed_details.is_stairway_ls

    def decode(self, state_name: str, raw: object) -> float | None:
        """Decode ``deactivationDelay``/``deactivationDelayTotal`` to seconds [D]; unknown names → ``None``.

        Derive on/off with :func:`timed_switch_is_on`.
        """
        if state_name in ("deactivationDelay", "deactivationDelayTotal"):
            return _strict_number(raw)
        return None

    def command_on(self) -> str:
        """Activate permanently (``deactivationDelay`` → -1) [D ``on``]."""
        return "on"

    def command_off(self) -> str:
        """Turn off (``deactivationDelay`` → 0) [D ``off``]."""
        return "off"

    def command_pulse(self) -> str:
        """Pulse: starts/restarts the countdown on a stairwell switch, turns off on a comfort switch [D ``pulse``]."""
        return "pulse"


class Pushbutton(Control):
    """Pushbutton / virtual input / scene trigger.

    [D Pushbutton: state ``active`` (press echo); commands ``pulse`` (use for a short tap), ``on``/``off`` (hold).]
    ``details.type`` says what the block is — 511 scene, 71 visualised virtual input, missing = push button [D]; a
    scene pushbutton becomes an HA scene in B.7.
    """

    loxone_type: ClassVar[str] = "Pushbutton"

    @property
    def typed_states(self) -> PushbuttonStates:
        """The state uuids of this pushbutton (missing states ``None``)."""
        return _build(PushbuttonStates, self.states)

    @property
    def typed_details(self) -> PushbuttonDetails:
        """``details.type`` normalised [D 511/71/missing]."""
        raw = self.details.get("type")
        value = _opt_int(raw)
        if value is None:
            return PushbuttonDetails()
        try:
            return PushbuttonDetails(kind=PushbuttonKind(value))
        except ValueError:
            return PushbuttonDetails()

    @property
    def kind(self) -> PushbuttonKind:
        """What this block is [D].

        :attr:`PushbuttonKind.SCENE` → B.7 scene, :attr:`PushbuttonKind.VIRTUAL_INPUT` /
        :attr:`PushbuttonKind.PUSH_BUTTON` → B.15 button.
        """
        return self.typed_details.kind

    @property
    def is_scene(self) -> bool:
        """True when this pushbutton triggers a Loxone scene (``type`` 511) [D]."""
        return self.kind is PushbuttonKind.SCENE

    def decode(self, state_name: str, raw: object) -> bool | None:
        """Decode the ``active`` press echo [D; decoding rule :func:`digital_value_is_on` [O]]."""
        if state_name == "active":
            return digital_value_is_on(raw)
        return None

    def command_pulse(self) -> str:
        """Short press [D ``pulse`` — the recommended form for a tap]."""
        return "pulse"

    def command_on(self) -> str:
        """Press and hold [D ``on``]."""
        return "on"

    def command_off(self) -> str:
        """Release after ``on`` [D ``off``]."""
        return "off"


class UpDownDigital(Control):
    """UpDownLeftRight *digital* rocker: commands only, no state streams [D UpDownLeftRight digital].

    The wire type name ``UpDownDigital`` is the fork's, seen nowhere in v17 — LC-A.9-4
    tracks the spelling [O fork].
    There is no press echo [O fork PS-26]: callers must not expect a state change.
    """

    loxone_type: ClassVar[str] = "UpDownDigital"

    @property
    def typed_states(self) -> UpDownDigitalStates:
        """This type documents no states [D]."""
        return UpDownDigitalStates()

    @property
    def typed_details(self) -> UpDownDigitalDetails:
        """This type documents no details [D]."""
        return UpDownDigitalDetails()

    def decode(
        self,
        state_name: str,  # noqa: ARG002 - documents no state streams [D]
        raw: object,  # noqa: ARG002
    ) -> object:
        """No documented state streams — everything stays unknown [D]."""
        return None

    def command_pulse(self, direction: UpDownDirection) -> str:
        """Pulse one side: ``PulseUp``/``PulseDown`` [D; the fork used the hold commands — LC-A.9-4]."""
        return updown_pulse_command(direction)

    def command_hold(self, direction: UpDownDirection, *, active: bool = True) -> str:
        """Hold one side [D ``UpOn``/``UpOff``/``DownOn``/``DownOff``]."""
        return updown_hold_command(direction, active=active)


class UpDownAnalog(Control):
    """UpDownLeftRight *analog* rocker: a virtual input whose ``value`` moves in ``step`` increments.

    New in this package — the old fork missed it [R4 §3.7].
    [D UpDownLeftRight analog: details format/min/max/step; states ``value``, ``error``; command ``{value}`` between
    min and max.]
    """

    loxone_type: ClassVar[str] = "UpDownAnalog"

    @property
    def typed_states(self) -> UpDownAnalogStates:
        """The state uuids of this rocker (missing states ``None``)."""
        return _build(UpDownAnalogStates, self.states)

    @property
    def typed_details(self) -> UpDownAnalogDetails:
        """format/min/max/step [D]."""
        details = self.details
        raw_format = details.get("format")
        return UpDownAnalogDetails(
            format=raw_format if isinstance(raw_format, str) else None,
            min=_strict_number(details.get("min")),
            max=_strict_number(details.get("max")),
            step=_strict_number(details.get("step")),
        )

    def decode(self, state_name: str, raw: object) -> float | bool | None:
        """Decode one rocker state.

        ``value`` → finite float [D]; ``error`` → ``bool | None`` ("indicates an invalid
        value" [D], decoded with :func:`digital_value_is_on` [I]); unknown names →
        ``None``.
        """
        if state_name == "value":
            return _strict_number(raw)
        if state_name == "error":
            return digital_value_is_on(raw)
        return None

    def command_set_value(self, value: float) -> str:
        """Set the value [D ``{value}`` "between min and max"]."""
        return f"{value:g}"


class Slider(Control):
    """Slider (virtual input slider).

    Same state and command shape as :class:`UpDownAnalog` [D Slider: ``value``/``error``, command ``{number}``
    between min and max; range in ``details`` (unlike a ValueSelector, where the range is states) [D/O].
    """

    loxone_type: ClassVar[str] = "Slider"

    @property
    def typed_states(self) -> SliderStates:
        """The state uuids of this slider (missing states ``None``)."""
        return _build(SliderStates, self.states)

    @property
    def typed_details(self) -> SliderDetails:
        """Return format/min/max/step [D].

        The fork treated missing min/max as fatal — here they stay ``None`` and the
        consumer decides [O fork ``number.py:93``].
        """
        details = self.details
        raw_format = details.get("format")
        return SliderDetails(
            format=raw_format if isinstance(raw_format, str) else None,
            min=_strict_number(details.get("min")),
            max=_strict_number(details.get("max")),
            step=_strict_number(details.get("step")),
        )

    def decode(self, state_name: str, raw: object) -> float | bool | None:
        """Decode one Slider state.

        ``value`` → finite float [D]; ``error`` → ``bool | None`` ("indicates an invalid
        value" [D], decoded with :func:`digital_value_is_on` [I]); unknown names →
        ``None``.
        """
        if state_name == "value":
            return _strict_number(raw)
        if state_name == "error":
            return digital_value_is_on(raw)
        return None

    def command_set_value(self, value: float) -> str:
        """Set the value [D ``{number}`` "between min and max"]."""
        return f"{value:g}"


class ValueSelector(Control):
    """ValueSelector ("Push-button +/-"): like a Slider with the range as *states*.

    Its range arrives as states ``min``/``max``/``step``, and ``details`` carries only
    ``increaseOnly`` and ``format`` [D ValueSelector; [O fork #522]]. The command is the
    bare ``{value}`` [D].
    """

    loxone_type: ClassVar[str] = "ValueSelector"

    @property
    def typed_states(self) -> ValueSelectorStates:
        """The state uuids (``min``/``max``/``step``/``value``)."""
        return _build(ValueSelectorStates, self.states)

    @property
    def typed_details(self) -> ValueSelectorDetails:
        """``increaseOnly``/``format`` [D]."""
        details = self.details
        increase = details.get("increaseOnly")
        raw_format = details.get("format")
        return ValueSelectorDetails(
            increase_only=bool(increase) if isinstance(increase, bool) else False,
            format=raw_format if isinstance(raw_format, str) else None,
        )

    def decode(self, state_name: str, raw: object) -> float | None:
        """Decode ``min``/``max``/``step``/``value`` to a finite float [D]; unknown names → ``None``.

        A non-numeric feed stays ``None`` (the fork kept its last value — the consumer decides) [O fork
        ``number.py:150``].
        """
        if state_name in ("min", "max", "step", "value"):
            return _strict_number(raw)
        return None

    def command_set_value(self, value: float) -> str:
        """Set the value [D ``{value}`` "between min and max"]."""
        return f"{value:g}"


class Radio(Control):
    """Radio block: mutually exclusive outputs.

    [D Radio: state ``activeOutput`` (0 = none selected); commands the bare output ``{id}`` (0 is not directly
    selectable), ``reset``, ``next``, ``prev`` (next/prev since 13.3.1.10).] Options come from
    :func:`radio_options`.
    """

    loxone_type: ClassVar[str] = "Radio"

    @property
    def typed_states(self) -> RadioStates:
        """The state uuids of this radio (missing states ``None``)."""
        return _build(RadioStates, self.states)

    @property
    def typed_details(self) -> RadioDetails:
        """``allOff``/``outputs`` [D]; keys of ``outputs`` stay raw."""
        details = self.details
        all_off = details.get("allOff")
        return RadioDetails(
            all_off=all_off if isinstance(all_off, str) and all_off.strip() else None,
            outputs=_typed_outputs(details.get("outputs")),
        )

    @property
    def options(self) -> tuple[RadioOption, ...]:
        """This block's options [D details; :func:`radio_options`]."""
        return radio_options(self.details)

    def decode(self, state_name: str, raw: object) -> int | None:
        """Decode ``activeOutput`` to its output id [D]; 0 means "no output selected" [D].

        Unknown names → ``None``.
        """
        if state_name == "activeOutput":
            return _opt_int(raw)
        return None

    def command_select(self, output_id: int) -> str:
        """Activate one output by id [D "Send '1' for the first output"; 0 only via ``reset``]."""
        return str(output_id)

    def command_reset(self) -> str:
        """Deselect the current output (``activeOutput`` → 0) [D ``reset``]."""
        return "reset"

    def command_next(self) -> str:
        """Select the next output [D ``next``, since 13.3.1.10]."""
        return "next"

    def command_prev(self) -> str:
        """Select the previous output [D ``prev``, since 13.3.1.10]."""
        return "prev"


def _typed_outputs(raw: object) -> Mapping[int, str]:
    """Return ``details.outputs`` with int keys [D "set of output names with their ID as key"].

    Entries the document does not vouch for are skipped.
    """
    if not isinstance(raw, dict):
        return MappingProxyType({})
    typed: dict[int, str] = {}
    for key, label in raw.items():
        number = _opt_int(key)
        if number is not None and isinstance(label, str):
            typed[number] = label
    return MappingProxyType(typed)


class TextInput(Control):
    """TextInput: virtual text input (HA ``text`` entity, B.19).

    [D TextInput: state ``text``; command ``{text}`` — the new value as one path segment; encoding rule in
    :func:`text_input_command` [I, LC-A.9-5].]
    """

    loxone_type: ClassVar[str] = "TextInput"

    @property
    def typed_states(self) -> TextInputStates:
        """The state uuids of this text input (missing states ``None``)."""
        return _build(TextInputStates, self.states)

    @property
    def typed_details(self) -> TextInputDetails:
        """``maxLength``/``retain`` as seen on real blocks [O]."""
        details = self.details
        retain = details.get("retain")
        return TextInputDetails(
            max_length=_opt_int(details.get("maxLength")),
            retain=retain if isinstance(retain, bool) else None,
        )

    def decode(self, state_name: str, raw: object) -> str | None:
        """Decode the ``text`` TextEvent to a string [D]; non-strings and unknown names → ``None``."""
        if state_name == "text":
            return raw if isinstance(raw, str) else None
        return None

    def command_set_text(self, text: str) -> str:
        """Set the text [D ``{text}``; :func:`text_input_command`]."""
        return text_input_command(text)


class InfoOnlyAnalog(Control):
    """InfoOnlyAnalog: a virtual analog state feeding an HA sensor (B.11).

    [D InfoOnlyAnalog: state ``value``, details ``format``.] The numeric question (may this
    be advertised as a numeric sensor?) is answered by
    ``aioloxone.structure.units.parse_format(details["format"]).kind`` (A.8 already ports
    the fork's ``_is_numeric_format`` rule as ``kind != "text"``) — no second implementation
    here.
    """

    loxone_type: ClassVar[str] = "InfoOnlyAnalog"

    @property
    def typed_states(self) -> InfoOnlyAnalogStates:
        """The state uuids of this sensor (missing states ``None``)."""
        return _build(InfoOnlyAnalogStates, self.states)

    @property
    def typed_details(self) -> InfoOnlyAnalogDetails:
        """``format`` [D]."""
        raw = self.details.get("format")
        return InfoOnlyAnalogDetails(format=raw if isinstance(raw, str) else None)

    def decode(self, state_name: str, raw: object) -> object:
        """Decode the ``value`` stream via :func:`analog_value` [O].

        Sentinel -1 and ``None`` → ``None``; unknown names → ``None``.
        """
        if state_name == "value":
            return analog_value(raw)
        return None


class InfoOnlyDigital(Control):
    """InfoOnlyDigital: a virtual digital state feeding an HA binary_sensor (B.13).

    [D InfoOnlyDigital: state ``active``, details ``text.on``/``text.off``.] What the block represents is inferred
    with :func:`infer_digital_kind` [I, LC-A.9-6].
    """

    loxone_type: ClassVar[str] = "InfoOnlyDigital"

    @property
    def typed_states(self) -> InfoOnlyDigitalStates:
        """The state uuids of this sensor (missing states ``None``)."""
        return _build(InfoOnlyDigitalStates, self.states)

    @property
    def typed_details(self) -> InfoOnlyDigitalDetails:
        """``text.on``/``text.off`` [D]."""
        text = self.details.get("text")
        if not isinstance(text, Mapping):
            return InfoOnlyDigitalDetails()
        on_text = text.get("on")
        off_text = text.get("off")
        return InfoOnlyDigitalDetails(
            on_text=on_text if isinstance(on_text, str) else None,
            off_text=off_text if isinstance(off_text, str) else None,
        )

    def infer_kind(self, category: str | None = None) -> DigitalKind | None:
        """Infer what this digital state represents [I, :func:`infer_digital_kind`; unverified LC-A.9-6]."""
        return infer_digital_kind(self.details, category)

    def decode(self, state_name: str, raw: object) -> bool | None:
        """Decode the ``active`` stream [D; decoding rule :func:`digital_value_is_on` [O]]."""
        if state_name == "active":
            return digital_value_is_on(raw)
        return None


class InfoOnlyText(Control):
    """InfoOnlyText: a virtual text state feeding an HA sensor (B.11).

    [D InfoOnlyText: state ``text`` (TextEvent), details ``format``.] States longer than
    :data:`MAX_TEXT_STATE_LENGTH` need consumer-side truncation (HA constraint, B.11) [X fork].
    """

    loxone_type: ClassVar[str] = "InfoOnlyText"

    @property
    def typed_states(self) -> InfoOnlyTextStates:
        """The state uuids of this sensor (missing states ``None``)."""
        return _build(InfoOnlyTextStates, self.states)

    @property
    def typed_details(self) -> InfoOnlyTextDetails:
        """``format`` [D]."""
        raw = self.details.get("format")
        return InfoOnlyTextDetails(format=raw if isinstance(raw, str) else None)

    def decode(self, state_name: str, raw: object) -> str | None:
        """Decode the ``text`` TextEvent to a string [D]; non-strings and unknown names → ``None``."""
        if state_name == "text":
            return raw if isinstance(raw, str) else None
        return None


class TextState(Control):
    """TextState ("Status" block): read-only text with optional icon.

    [D TextState: states ``textAndIcon`` (TextEvent) and ``iconAndColor`` (JSON, since
    13.1).]
    """

    loxone_type: ClassVar[str] = "TextState"

    @property
    def typed_states(self) -> TextStateStates:
        """The state uuids of this status block (missing states ``None``)."""
        return _build(TextStateStates, self.states)

    @property
    def typed_details(self) -> TextStateDetails:
        """The v17 TextState section documents no details [D]."""
        return TextStateDetails()

    def decode(self, state_name: str, raw: object) -> str | Mapping[str, str] | None:
        """Decode one TextState stream.

        ``textAndIcon`` → the text string [D]; ``iconAndColor`` →
        ``{"icon": …, "color": …}`` via :func:`text_state_icon_and_color` (empty mapping
        when absent/malformed) [D/I, LC-A.9-7]; unknown names → ``None``.
        """
        if state_name == "textAndIcon":
            return raw if isinstance(raw, str) else None
        if state_name == "iconAndColor":
            return text_state_icon_and_color(raw)
        return None


TYPES: tuple[type[Control], ...] = (
    Switch,
    TimedSwitch,
    Pushbutton,
    UpDownDigital,
    UpDownAnalog,
    Slider,
    ValueSelector,
    Radio,
    TextInput,
    InfoOnlyAnalog,
    InfoOnlyDigital,
    InfoOnlyText,
    TextState,
)
"""The Loxone types this module registers.

    ``Switch`` doubles as the LightControllerV2 circuit type — skill ``loxone-protocol``
    catalogue and [D LightControllerV2 Subcontrols].
    """
