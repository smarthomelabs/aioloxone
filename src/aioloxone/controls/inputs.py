"""Inputs, switching and info controls.

Families: ``Switch``, ``TimedSwitch``, ``Pushbutton``, ``UpDownDigital``,
``UpDownAnalog``, ``Slider``, ``ValueSelector``, ``Radio``, ``TextInput``,
``InfoOnlyAnalog``, ``InfoOnlyDigital``, ``InfoOnlyText``, ``TextState``.
Behaviour comes from ``docs/spec/controls/inputs.md`` and the shared rules of
``docs/spec/controls/README.md``; source anchors (Structure File v17 section
and line ranges) are quoted per rule.
A command builder returns the **action segment only** — ``on``, ``reset``,
``5``, the escaped text of a ``TextInput`` — never a route
(README §Command construction); the transport prepends
``jdev/sps/io/{uuidAction}/``.  An argument outside its documented domain
refuses with ``LoxoneArgumentError(reason="argument_out_of_range")`` and
never reaches the wire (README §Arguments out of range).
``typed_states`` carries, per documented state, the **uuid** the block
reports it under (``None`` when the block reports that state not at all) —
the id a consumer subscribes with.  ``typed_details`` carries the parsed
detail values.  ``decode(state_name, raw)`` turns a streamed raw value into
the typed reading, and answers ``None`` — no information — for a value it
cannot read and for a state this family does not model.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum, StrEnum
from types import MappingProxyType
from typing import ClassVar, Final

from aioloxone._reading import parse_json_text, text_or_none
from aioloxone.errors import ErrorReason, LoxoneArgumentError
from aioloxone.redaction import hidden_repr
from aioloxone.structure.model import Control

from ._shared import (
    _refuse_unspellable_integer,
    _spellable,
    format_wire_number,
    number_argument,
    raw_bool,
    raw_number,
    whole_number,
)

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

#: Deprecated and unused — kept only because the interface snapshot names it.
#: The general analog decoder carries **no** "-1 means no reading" marker:
#: ``docs/spec/controls/inputs.md`` §Analog values retires the rule (a genuine
#: -1 °C on a frost, soil or rain sensor is a reading, and a marker would
#: delete it silently), and each named state owns its own marker table
#: (``deactivationDelay`` here, ``sequenceColorIdx`` in
#: ``aioloxone.controls.lighting``, ``direction`` in shading, the price and
#: empty-register readings in energy, ``currentZone`` in irrigation).  Nothing
#: in this library reads this constant; its removal is the owner's snapshot
#: step under the CG-G10 "keep, deprecate, do not remove" ruling.
LOXONE_ERROR_VALUE: Final[float] = -1.0

#: Presentation-side display length for a ``TextState`` text.  Kept only
#: because the interface snapshot names it; **no document states a length**
#: [D absence] and nothing in this library truncates — a ``TextInput`` or
#: ``TextState`` text is delivered exactly as received
#: (``docs/spec/controls/inputs.md`` §TextInput: "No truncation happens
#: library-side").  A consumer that renders into a fixed-width field applies
#: its own cap.
MAX_TEXT_STATE_LENGTH: Final[int] = 255

#: Characters a ``TextInput`` payload escapes, in order — ``%`` first so an
#: escape sequence already in the text cannot masquerade as one produced here.
#: Everything else (spaces, non-ASCII, ``;`` and parentheses) goes raw.  This
#: table is the single flip point for **LC-A.9-5** (minimal escaping versus the
#: blanket percent-encoding the audio ``tts`` builder deliberately applies).
_TEXT_INPUT_ESCAPES: Final[tuple[tuple[str, str], ...]] = (
    ("%", "%25"),
    ("/", "%2F"),
    ("?", "%3F"),
    ("#", "%23"),
)


def digital_value_is_on(value: object) -> bool | None:
    """Decode a digital on/off state: ``True``, ``False`` or ``None``.

    This table **is** the decoder's contract
    (``docs/spec/controls/inputs.md`` §Digital on/off — the shared primitive
    lives in :func:`aioloxone.controls._shared.raw_bool`, so every family
    reads a digital state the same way):
    * ``True``/``False`` pass through;
    * a number greater than 0 is on, a number ≤ 0 (0 and -1 included) is off —
      the documented value tables are 0/1;
    * a string that parses as a number follows the number rule, so ``"0"`` is
      **off** (the historically shipped "any string that is not ``off`` is on"
      reading is a defect, not a requirement);
    * ``"on"``/``"off"`` mean what they say, any case, trimmed;
    * the empty string, junk and every other shape are ``None``: no
      information, so the consumer keeps its previous state.
    """
    return raw_bool(value)


def analog_value(value: object) -> float | None:
    """Decode an analog state as a reading, or ``None`` for no reading.

    Every number passes — negatives, zero and ``-1.0`` included, because
    -1 on an analog value **is a reading, not "no reading"**
    (``docs/spec/controls/inputs.md`` §Analog values; the document reserves no
    number for "no value" and reports a bad analog reading in a *second*
    state, ``error``, where it wants one flagged).  A string that parses as a
    number becomes that number, trimmed (``" -1 "`` → ``-1.0``); the result is
    always a float, so an integer input widens.  ``None``, a boolean, a
    container, a blank or non-numeric string, and a non-finite number are
    ``None`` — README §Value reading rules 1-4.
    """
    return raw_number(value)


def timed_switch_is_on(deactivation_delay: float | None) -> bool | None:
    """Decide a ``TimedSwitch`` from its countdown alone.

    ``0`` → off, ``-1`` → permanently on, any other value → counting down
    (active) [D §TimedSwitch 5787-5791]; ``None`` (no value reported) →
    ``None``.  Each of the three numeric readings is a fact — none of them is
    "missing".
    """
    if deactivation_delay is None:
        return None
    if deactivation_delay == 0:
        return False
    if deactivation_delay == -1:
        return True
    return True


class DigitalKind(StrEnum):
    """What an ``InfoOnlyDigital`` block appears to sense (best effort)."""

    OPENING = "opening"
    """The pair's phrase is a bare opening/closing with nothing more specific [I — LC-A.9-6]."""
    DOOR = "door"
    """The pair's phrase names a door [I — LC-A.9-6]."""
    WINDOW = "window"
    """The pair's phrase names a window [I — LC-A.9-6]."""
    MOTION = "motion"
    """The pair's phrase names motion [I — LC-A.9-6]."""
    MOVING = "moving"
    """The pair's phrase names a moving object [I — LC-A.9-6]."""
    SMOKE = "smoke"
    """The pair's phrase names smoke [I — LC-A.9-6]."""
    GAS = "gas"
    """The pair's phrase names gas [I — LC-A.9-6]."""
    MOISTURE = "moisture"
    """The pair's phrase names moisture [I — LC-A.9-6]."""
    VIBRATION = "vibration"
    """The pair's phrase names vibration [I — LC-A.9-6]."""
    POWER = "power"
    """The pair's phrase names power [I — LC-A.9-6]."""


#: Classification table for :func:`infer_digital_kind`: most specific first, so
#: a "Door open / Door closed" pair reads as a door and not as a bare opening.
#: English phrases only — the table is data, not control flow, and it is the
#: single flip point for **LC-A.9-6** (the real on/off phrase inventory).
_KIND_BY_PHRASE: Final[tuple[tuple[DigitalKind, tuple[str, ...]], ...]] = (
    (DigitalKind.DOOR, ("door",)),
    (DigitalKind.WINDOW, ("window",)),
    (DigitalKind.SMOKE, ("smoke",)),
    (DigitalKind.GAS, ("gas",)),
    (DigitalKind.MOISTURE, ("moisture", "wet", "dry", "water leak")),
    (DigitalKind.VIBRATION, ("vibration",)),
    (DigitalKind.MOTION, ("motion", "movement detected")),
    (DigitalKind.MOVING, ("moving", "standstill")),
    (DigitalKind.POWER, ("power", "mains")),
    (DigitalKind.OPENING, ("open", "closed", "opening", "contact")),
)

#: Category names that name a kind outright, same specificity order.
_KIND_BY_CATEGORY: Final[tuple[tuple[DigitalKind, str], ...]] = (
    (DigitalKind.DOOR, "door"),
    (DigitalKind.WINDOW, "window"),
    (DigitalKind.SMOKE, "smoke"),
    (DigitalKind.GAS, "gas"),
    (DigitalKind.MOISTURE, "moisture"),
    (DigitalKind.VIBRATION, "vibration"),
    (DigitalKind.MOTION, "motion"),
    (DigitalKind.MOVING, "moving"),
    (DigitalKind.POWER, "power"),
    (DigitalKind.OPENING, "opening"),
)


def _whole_word(phrase: str) -> re.Pattern[str]:
    """Compile one table phrase as a whole-word match with an optional plural.

    Word-boundary lookarounds keep the phrase out of other words (the review
    m22 false reads); ``s?`` keeps the pinned plurals ("Windows", "Doors")
    reading.  Casefolded input, so lower-case patterns suffice.
    """
    return re.compile(rf"(?<!\w)(?:{re.escape(phrase)})s?(?!\w)")


#: The tables above compiled to word matchers; the tables stay the flip data.
_KIND_BY_PHRASE_WORD: Final = tuple(
    (kind, tuple(_whole_word(phrase) for phrase in phrases)) for kind, phrases in _KIND_BY_PHRASE
)
_KIND_BY_CATEGORY_WORD: Final = tuple((kind, _whole_word(name)) for kind, name in _KIND_BY_CATEGORY)


def infer_digital_kind(details: Mapping[str, object] | None, category: str | None) -> DigitalKind | None:
    """Guess what an ``InfoOnlyDigital`` senses from its display pair.

    The block itself only reports ``text.on`` / ``text.off`` and a category;
    the reading is a best-effort English table
    (``docs/spec/controls/inputs.md`` §InfoOnly…, **LC-A.9-6**): every unknown
    phrase yields *no kind* and the caller decides.  On/off texts are checked
    before the category, most specific phrase first.

    A phrase matches as a **whole word**, with an optional English plural
    ``s`` — never as a substring (review m22): "Wetter gut" is not moisture,
    "Gast da" is not gas and "Outdoor lights" is not a door, and this reading
    drives the consumer's device class.  The word rule is [I — **LC-A.9-6**];
    the phrase inventory itself is that entry's question.
    """
    texts: list[str] = []
    if isinstance(details, Mapping):
        display = details.get("text")
        if isinstance(display, Mapping):
            texts.extend(text for key in ("on", "off") if isinstance((text := display.get(key)), str))
    normalised = [text.strip().casefold() for text in texts]
    for kind, matchers in _KIND_BY_PHRASE_WORD:
        if any(matcher.search(text) for matcher in matchers for text in normalised):
            return kind
    if isinstance(category, str):
        name = category.strip().casefold()
        for kind, matcher in _KIND_BY_CATEGORY_WORD:
            if matcher.search(name):
                return kind
    return None


def text_state_icon_and_color(raw: object) -> Mapping[str, str]:
    """Read a ``TextState`` ``iconAndColor`` object, never raising.

    The state is a JSON object shaped ``{"icon": "...", "color": "#rrggbb"}``
    [D §TextState 5748-5757; its exact contents are **LC-A.9-7**].  Accept the
    streamed JSON text or an already-parsed mapping; keep the string-valued
    entries.  Anything absent, malformed or of another shape is the **empty
    mapping** — an unreadable icon descriptor is a display gap, never an error
    and never a fabricated icon.
    """
    parsed = parse_json_text(raw)
    if not isinstance(parsed, Mapping):
        return MappingProxyType({})
    entries = {key: value for key, value in parsed.items() if isinstance(key, str) and isinstance(value, str)}
    return MappingProxyType(entries)


def text_input_command(value: str) -> str:
    """Build the ``TextInput`` action segment: the new text, escaped.

    Escape exactly ``%``, ``/``, ``?`` and ``#`` — ``%`` first — and send
    everything else raw, spaces, non-ASCII and punctuation like ``SET(Ap;Fav;4)``
    included [I — **LC-A.9-5**; the vector ``ctl-in-008`` pins this family's
    rule, and the blanket percent-encoding the audio ``tts`` builder applies is
    the alternative reading].  The result is the final segment: the transport
    inserts it verbatim and never re-escapes (README §Command construction).
    Nothing is truncated library-side.  The empty text is a value, so clearing
    the input is the empty segment ``""`` — a sendable action, not "no
    command" [README §Command construction]. Whether **firmware** clears the
    input on the trailing-slash route is not established here: it is
    [I] and stays open as **LC-A.9-9**. What is demonstrated is the
    construction and the read-back against the fake Miniserver, never a
    device.
    """
    escaped = value
    for character, replacement in _TEXT_INPUT_ESCAPES:
        escaped = escaped.replace(character, replacement)
    return escaped


@dataclass(frozen=True, slots=True, kw_only=True)
class RadioOption:
    """One selectable Radio entry: its output id and its project label."""

    number: int
    label: str

    def __repr__(self) -> str:
        """Print the number; the label is project text (never shown)."""
        return hidden_repr(self, ("number",))


def radio_options(details: Mapping[str, object]) -> tuple[RadioOption, ...]:
    """Build the selectable list of a ``Radio`` block from its details.

    The id → label map is :func:`_radio_outputs`, read once; the list it returns
    is then spelled out with the one choice the details add on top of it.
    The "all off" option (id 0) is offered **only when ``allOff`` is a
    non-empty label** — an empty ``allOff`` means the choice does not exist,
    and no fallback label is invented [D §Radio 4857-4859 + S] — and the
    remaining ids follow in ascending order, gaps included, because the
    document's own numbering is the id [D §Radio 4860-4862].
    """
    options: list[RadioOption] = []
    all_off = details.get("allOff")
    if isinstance(all_off, str) and all_off:
        options.append(RadioOption(number=0, label=all_off))
    outputs = _radio_outputs(details)
    options.extend(RadioOption(number=number, label=outputs[number]) for number in sorted(outputs))
    return tuple(options)


#: The map handed back when the details hold no usable ``outputs`` object: one
#: pinned read-only empty mapping instead of a fresh proxy per read.
_NO_OUTPUTS: Final[Mapping[int, str]] = MappingProxyType({})


def _radio_output(pair: tuple[object, object]) -> tuple[int, str] | None:
    """Read one ``outputs`` row as ``id → label``, or ``None`` when it is not one.

    The key must read as a whole number (:func:`whole_number`, the one
    whole-number read of this layer — an output id is counted, never
    fractional) and the value must be text.  A row that fails either half is
    not an output and contributes nothing: guessing a label would offer a
    choice the project never made [D §Radio 4860-4862, [S] for the skip].
    """
    key, label = pair
    number = whole_number(key)
    if number is None or not isinstance(label, str):
        return None
    return number, label


def _radio_outputs(details: Mapping[str, object]) -> Mapping[int, str]:
    """Read ``details.outputs`` once: whole-number output id → label text.

    ``outputs`` is an id → name map with ids 1-16 and gaps allowed [D §Radio
    4860-4862]; every row goes through :func:`_radio_output` and the survivors
    keep the order of the document.  A missing or non-object ``outputs`` is
    :data:`_NO_OUTPUTS`.  The result is read-only, and it is the same map
    :func:`radio_options` builds its list from and
    :meth:`Radio.typed_details` publishes.
    """
    raw = details.get("outputs")
    if not isinstance(raw, Mapping):
        return _NO_OUTPUTS
    rows = (_radio_output(pair) for pair in raw.items())
    return MappingProxyType(dict(row for row in rows if row is not None))


class UpDownDirection(StrEnum):
    """Which half of a rocker input a command addresses."""

    UP = "up"
    DOWN = "down"


#: The six documented rocker command words, keyed by the output they address
#: and the action they ask for: ``UpOn``/``UpOff`` and ``DownOn``/``DownOff``
#: activate and deactivate the two outputs, ``PulseUp``/``PulseDown`` are the
#: one-shot impulses (Config 8.0+) [D §UpDown digital 5828-5848].  Both builders
#: read this table, so the whole vocabulary of the type is one block of data
#: with one citation.  It is also the single flip point for **LC-A.9-4**: which
#: spelling a UI press should actually send is open, and the answer changes
#: rows of this table (or the consumer's choice of action), never a builder.
_UPDOWN_WORDS: Final[Mapping[tuple[UpDownDirection, str], str]] = MappingProxyType(
    {
        (UpDownDirection.UP, "activate"): "UpOn",
        (UpDownDirection.UP, "deactivate"): "UpOff",
        (UpDownDirection.UP, "pulse"): "PulseUp",
        (UpDownDirection.DOWN, "activate"): "DownOn",
        (UpDownDirection.DOWN, "deactivate"): "DownOff",
        (UpDownDirection.DOWN, "pulse"): "PulseDown",
    }
)


def _updown_word(direction: UpDownDirection, action: str) -> str:
    """Look one rocker command word up in :data:`_UPDOWN_WORDS`."""
    try:
        return _UPDOWN_WORDS[direction, action]
    except KeyError:
        # A miss is a typed refusal, never a bare ``KeyError``: the table key
        # carries the caller's direction, and a ``KeyError`` built from it
        # cannot even be spelled — ``repr()`` of an int past the
        # interpreter's digit limit raises a bare ``ValueError``, so
        # ``str(exc)`` itself raises (review L.5g Major 1). Spell the
        # direction message-safe and refuse with the enumeration word, as
        # ``Radio.command_select`` does (README §Arguments out of range).
        msg = f"unknown rocker direction ({_spellable(direction)}) for action {action!r}"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE) from None


def updown_pulse_command(direction: UpDownDirection) -> str:
    """One-shot impulse on one rocker output (``PulseUp`` / ``PulseDown``).

    [D §UpDown digital 5844-5848, Config 8.0+.]  Which spelling a UI press
    should actually send is **LC-A.9-4**; the ``pulse`` rows of
    :data:`_UPDOWN_WORDS` carry the documented one-shot pair, and that table is
    the single flip point for the open half.
    """
    return _updown_word(direction, "pulse")


def updown_hold_command(direction: UpDownDirection, *, active: bool = True) -> str:
    """Activate (``UpOn``/``DownOn``) or deactivate (``UpOff``/``DownOff``).

    [D §UpDown digital 5828-5843.]  ``active`` picks the action, ``direction``
    the output, and the pair selects a row of :data:`_UPDOWN_WORDS` — the same
    table :func:`updown_pulse_command` reads.
    """
    return _updown_word(direction, "activate" if active else "deactivate")


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchStates:
    """State uuids of a ``Switch`` block (``None`` = state not reported)."""

    active: str | None = None
    locked_on: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchDetails:
    """No modelled details on ``Switch``."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TimedSwitchStates:
    """State uuids of a ``TimedSwitch`` block."""

    deactivation_delay: str | None = None
    deactivation_delay_total: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TimedSwitchDetails:
    """``isStairwayLs``: ``True`` stairwell light, ``False`` comfort switch.

    ``None`` means the detail was not published — and then ``pulse`` must
    never be presented as "start the countdown" [D §TimedSwitch 5778-5781].
    """

    is_stairway_ls: bool | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PushbuttonStates:
    """State uuids of a ``Pushbutton`` block."""

    active: str | None = None


class PushbuttonKind(IntEnum):
    """``details.type`` of a ``Pushbutton`` block [D §Pushbutton 4763-4767]."""

    SCENE = 511
    VIRTUAL_INPUT = 71
    PUSH_BUTTON = -1


@dataclass(frozen=True, slots=True, kw_only=True)
class PushbuttonDetails:
    """What kind of button the block is; unknown is a plain push button."""

    kind: PushbuttonKind = PushbuttonKind.PUSH_BUTTON


@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownDigitalStates:
    """No state streams are documented for the digital rocker — none invented.

    A press echo was never observed [D absence + O], so this family publishes
    commands only.  **LC-A.9-4** keeps the question open.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownDigitalDetails:
    """No modelled details on the digital rocker."""


@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownAnalogStates:
    """State uuids of the analog rocker: ``value`` and the ``error`` flag."""

    value: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class UpDownAnalogDetails:
    """Display format and the block's own number domain."""

    format: str | None = None
    min: float | None = None
    max: float | None = None
    step: float | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SliderStates:
    """State uuids of a ``Slider`` block."""

    value: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SliderDetails:
    """Display format and bounds; missing bounds stay ``None`` [S]."""

    format: str | None = None
    min: float | None = None
    max: float | None = None
    step: float | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ValueSelectorStates:
    """State uuids of a ``ValueSelector`` — its range arrives as *states*."""

    min: str | None = None
    max: str | None = None
    step: str | None = None
    value: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ValueSelectorDetails:
    """``increaseOnly`` and the display format [D §ValueSelector 5878-5893]."""

    increase_only: bool = False
    format: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RadioStates:
    """State uuids of a ``Radio`` block."""

    active_output: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RadioDetails:
    """The ``allOff`` label and the id → output-name map."""

    all_off: str | None = None
    outputs: Mapping[int, str] = MappingProxyType({})

    def __repr__(self) -> str:
        """Print nothing: all_off is a label and outputs maps numbers to option names."""
        return hidden_repr(self, ())


@dataclass(frozen=True, slots=True, kw_only=True)
class TextInputStates:
    """State uuids of a ``TextInput`` block."""

    text: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TextInputDetails:
    """``maxLength`` and ``retain`` — both optional [R control-types.json]."""

    max_length: int | None = None
    retain: bool | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyAnalogStates:
    """State uuids of an ``InfoOnlyAnalog`` block."""

    value: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyAnalogDetails:
    """The printf-style display format; units and precision are the view."""

    format: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyDigitalStates:
    """State uuids of an ``InfoOnlyDigital`` block."""

    active: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyDigitalDetails:
    """The on/off display pair [D §InfoOnlyDigital 2955-2960]."""

    on_text: str | None = None
    off_text: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyTextStates:
    """State uuids of an ``InfoOnlyText`` block."""

    text: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoOnlyTextDetails:
    """The display format."""

    format: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TextStateStates:
    """State uuids of a ``TextState`` block (``iconAndColor`` is 13.1+)."""

    text_and_icon: str | None = None
    icon_and_color: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TextStateDetails:
    """No modelled details on ``TextState``."""


def _clamped_value(value: float, minimum: float | None, maximum: float | None) -> str:
    """Format a number-valued setter argument (continuous scale).

    Clamped into ``[min, max]`` **when both bounds are known**; with an
    unknown bound the value goes out unclamped — the bounds are documented
    fields, not preconditions, and a clamp against a half-known domain would
    invent one (``docs/spec/controls/inputs.md`` §Slider / ValueSelector).
    A ``nan`` or ``±inf`` argument is refused by the shared clamp before any
    bound is consulted, so it can neither be laundered into a bound nor be
    spelled onto the wire (README §Arguments out of range).
    """
    if minimum is None or maximum is None:
        return format_wire_number(number_argument(value))
    return format_wire_number(number_argument(value, minimum=minimum, maximum=maximum))


class Switch(Control):
    """A digital switch: ``active`` plus the ``lockedOn`` flag.

    States ``active`` and ``lockedOn`` [D §Switch 5708-5712]; commands ``on``
    and ``off`` [D §Switch 5713-5717].  The same class serves
    ``LightControllerV2`` circuits — the wire type string there is ``Switch``
    itself [D §LightControllerV2 Subcontrols].
    """

    loxone_type: ClassVar[str] = "Switch"

    @property
    def typed_states(self) -> SwitchStates:
        """State uuids of this block (``lockedOn`` is optional)."""
        return SwitchStates(
            active=self.states.get("active"),
            locked_on=self.states.get("lockedOn"),
        )

    @property
    def typed_details(self) -> SwitchDetails:
        """No modelled details on this type."""
        return SwitchDetails()

    def decode(self, state_name: str, raw: object) -> bool | None:
        """Decode ``active`` or ``lockedOn`` as a digital value."""
        if state_name in ("active", "lockedOn"):
            return digital_value_is_on(raw)
        return None

    def command_on(self) -> str:
        """Turn the switch on [D §Switch 5713-5714]."""
        return "on"

    def command_off(self) -> str:
        """Turn the switch off [D §Switch 5715-5717]."""
        return "off"


class TimedSwitch(Control):
    """A stairwell-light or comfort switch with a countdown.

    v17 documents no ``active`` state for this type — the countdown *is* the
    state [D §TimedSwitch 5782-5794].  Commands: ``on`` (permanently on, delay
    → -1), ``off`` (delay → 0), ``pulse`` (stairwell: no effect while
    permanently on, restarts a running countdown; comfort switch: turns off)
    [D §TimedSwitch 5795-5810].
    """

    loxone_type: ClassVar[str] = "TimedSwitch"

    @property
    def typed_states(self) -> TimedSwitchStates:
        """State uuids of this block."""
        return TimedSwitchStates(
            deactivation_delay=self.states.get("deactivationDelay"),
            deactivation_delay_total=self.states.get("deactivationDelayTotal"),
        )

    @property
    def typed_details(self) -> TimedSwitchDetails:
        """``isStairwayLs``, ``None`` when the block does not publish it."""
        return TimedSwitchDetails(is_stairway_ls=raw_bool(self.details.get("isStairwayLs")))

    @property
    def is_stairway_light(self) -> bool | None:
        """``True`` stairwell light, ``False`` comfort switch, ``None`` unknown."""
        return self.typed_details.is_stairway_ls

    def decode(self, state_name: str, raw: object) -> float | None:
        """Decode a countdown state as seconds."""
        if state_name in ("deactivationDelay", "deactivationDelayTotal"):
            return analog_value(raw)
        return None

    def command_on(self) -> str:
        """Permanently on; the countdown goes to -1 [D §TimedSwitch 5795-5798]."""
        return "on"

    def command_off(self) -> str:
        """Off; the countdown goes to 0 [D §TimedSwitch 5799-5801]."""
        return "off"

    def command_pulse(self) -> str:
        """Return the impulse command [D §TimedSwitch 5802-5810].

        What an impulse *does* depends on ``is_stairway_light`` — on a comfort
        switch it turns off — so a caller must not present it as "start the
        countdown" while that detail is unknown [D].
        """
        return "pulse"


class Pushbutton(Control):
    """A push button input: the press echo plus its three commands."""

    loxone_type: ClassVar[str] = "Pushbutton"

    @property
    def typed_states(self) -> PushbuttonStates:
        """State uuids of this block."""
        return PushbuttonStates(active=self.states.get("active"))

    @property
    def typed_details(self) -> PushbuttonDetails:
        """The button kind read from ``details.type``."""
        return PushbuttonDetails(kind=self.kind)

    @property
    def kind(self) -> PushbuttonKind:
        """Scene button, virtual input shown as a button, or plain button.

        ``details.type`` 511 = scene, 71 = virtual input; a missing or other
        type is a plain push button — never "scene" [D §Pushbutton 4763-4767].
        """
        raw_type = whole_number(self.details.get("type"))
        if raw_type is None:
            return PushbuttonKind.PUSH_BUTTON
        try:
            return PushbuttonKind(raw_type)
        except ValueError:
            return PushbuttonKind.PUSH_BUTTON

    @property
    def is_scene(self) -> bool:
        """Whether consumers should route this block's press to scene handling."""
        return self.kind is PushbuttonKind.SCENE

    def decode(self, state_name: str, raw: object) -> bool | None:
        """Decode the ``active`` press echo [D §Pushbutton 4770-4771]."""
        if state_name == "active":
            return digital_value_is_on(raw)
        return None

    def command_pulse(self) -> str:
        """Return a short tap [D §Pushbutton 4772-4773]."""
        return "pulse"

    def command_on(self) -> str:
        """Held [D §Pushbutton 4774-4775]."""
        return "on"

    def command_off(self) -> str:
        """Release after :meth:`command_on` [D §Pushbutton 4776-4777]."""
        return "off"


class UpDownDigital(Control):
    """A rocker input with commands only — no documented state streams.

    The v17 section title is "UpDownLeftRight digital"; the registered name is
    the shorter one seen on the wire, and the alias question rides on
    **LC-A.9-4** together with which spelling a UI press should send.
    """

    loxone_type: ClassVar[str] = "UpDownDigital"

    @property
    def typed_states(self) -> UpDownDigitalStates:
        """No states are documented for this type, so none are published."""
        return UpDownDigitalStates()

    @property
    def typed_details(self) -> UpDownDigitalDetails:
        """No modelled details on this type."""
        return UpDownDigitalDetails()

    def decode(self, state_name: str, raw: object) -> object:  # noqa: ARG002 - the shared decode signature; this family has no state to read
        """Nothing: this family models no state, and invents none [D absence]."""
        return None

    def command_pulse(self, direction: UpDownDirection) -> str:
        """One-shot impulse on one output [D §UpDown digital 5844-5848]."""
        return updown_pulse_command(direction)

    def command_hold(self, direction: UpDownDirection, *, active: bool = True) -> str:
        """Activate or deactivate one output [D §UpDown digital 5828-5843]."""
        return updown_hold_command(direction, active=active)


_NUMBER_STATES: Final[frozenset[str]] = frozenset({"value", "min", "max", "step"})
_ERROR_STATES: Final[frozenset[str]] = frozenset({"error"})


def _decode_number_or_flag(state_name: str, raw: object) -> float | bool | None:
    """Decode the number states of a setpoint block, or its ``error`` flag.

    ``UpDownAnalog``, ``Slider`` and ``ValueSelector`` share the shape: a
    ``value`` with a companion ``error`` that says the value is invalid
    [D §UpDown analog 5864-5867, §Slider 5206-5210, §ValueSelector 5878-5893].
    """
    if state_name in _NUMBER_STATES:
        return analog_value(raw)
    if state_name in _ERROR_STATES:
        return digital_value_is_on(raw)
    return None


class UpDownAnalog(Control):
    """The virtual rocker input with an analog value."""

    loxone_type: ClassVar[str] = "UpDownAnalog"

    @property
    def typed_states(self) -> UpDownAnalogStates:
        """State uuids of this block."""
        return UpDownAnalogStates(
            value=self.states.get("value"),
            error=self.states.get("error"),
        )

    @property
    def typed_details(self) -> UpDownAnalogDetails:
        """``format``, ``min``, ``max``, ``step`` [D §UpDown analog 5855-5862]."""
        return UpDownAnalogDetails(
            format=text_or_none(self.details.get("format")),
            min=raw_number(self.details.get("min")),
            max=raw_number(self.details.get("max")),
            step=raw_number(self.details.get("step")),
        )

    def decode(self, state_name: str, raw: object) -> float | bool | None:
        """Decode ``value`` (or ``error`` as a boolean flag)."""
        return _decode_number_or_flag(state_name, raw)

    def command_set_value(self, value: float) -> str:
        """Send ``{value}`` between ``min`` and ``max`` [D §UpDown analog 5868-5872]."""
        details = self.typed_details
        return _clamped_value(value, details.min, details.max)


class Slider(Control):
    """A slider input: ``value`` and ``error``, bounds in the details."""

    loxone_type: ClassVar[str] = "Slider"

    @property
    def typed_states(self) -> SliderStates:
        """State uuids of this block."""
        return SliderStates(
            value=self.states.get("value"),
            error=self.states.get("error"),
        )

    @property
    def typed_details(self) -> SliderDetails:
        """``format``, ``min``, ``max``, ``step``; absent bounds stay ``None``."""
        return SliderDetails(
            format=text_or_none(self.details.get("format")),
            min=raw_number(self.details.get("min")),
            max=raw_number(self.details.get("max")),
            step=raw_number(self.details.get("step")),
        )

    def decode(self, state_name: str, raw: object) -> float | bool | None:
        """Decode ``value`` (or ``error`` as a boolean flag)."""
        return _decode_number_or_flag(state_name, raw)

    def command_set_value(self, value: float) -> str:
        """Send ``{value}`` between ``min`` and ``max`` [D §UpDown analog 5868-5872]."""
        details = self.typed_details
        return _clamped_value(value, details.min, details.max)


class ValueSelector(Control):
    """A push-button ``+/-`` selector: its range arrives as *states*.

    Details carry only ``increaseOnly`` and ``format`` [D §ValueSelector
    5878-5893], so the clamp of :meth:`command_set_value` cannot use a
    details pair — the domain is what the block streams, and a structure-only
    block sends the value unclamped [S].
    """

    loxone_type: ClassVar[str] = "ValueSelector"

    @property
    def typed_states(self) -> ValueSelectorStates:
        """State uuids of this block, including its ``min``/``max``/``step``."""
        return ValueSelectorStates(
            min=self.states.get("min"),
            max=self.states.get("max"),
            step=self.states.get("step"),
            value=self.states.get("value"),
        )

    @property
    def typed_details(self) -> ValueSelectorDetails:
        """``increaseOnly`` (default ``False``) and ``format``."""
        increase_only = raw_bool(self.details.get("increaseOnly"))
        return ValueSelectorDetails(
            increase_only=bool(increase_only),
            format=text_or_none(self.details.get("format")),
        )

    def decode(self, state_name: str, raw: object) -> float | None:
        """Decode one of the four number states this block reports.

        A non-numeric feed is *no information* and the consumer decides what
        an unknown number means [S]; this type has no ``error`` state — that
        companion belongs to ``Slider`` and ``UpDownAnalog`` [D §ValueSelector
        5878-5893].
        """
        if state_name in _NUMBER_STATES:
            return analog_value(raw)
        return None

    def command_set_value(self, value: float) -> str:
        """Send ``{value}`` [D §ValueSelector 5894].

        The block's range lives in *states*, not details, so a structure-only
        block has no domain to clamp against and the value goes out as given
        — clamping against a half-known domain would invent one [S].
        """
        return _clamped_value(value, None, None)


class Radio(Control):
    """A ``Radio`` output block: one active id, ``reset``/``next``/``prev``."""

    loxone_type: ClassVar[str] = "Radio"

    @property
    def typed_states(self) -> RadioStates:
        """State uuids of this block."""
        return RadioStates(active_output=self.states.get("activeOutput"))

    @property
    def typed_details(self) -> RadioDetails:
        """The ``allOff`` label and the id → name map with integer ids."""
        return RadioDetails(all_off=text_or_none(self.details.get("allOff")), outputs=_radio_outputs(self.details))

    @property
    def options(self) -> tuple[RadioOption, ...]:
        """The selectable list, id 0 first and only when ``allOff`` labels it."""
        return radio_options(self.details)

    def decode(self, state_name: str, raw: object) -> int | None:
        """Decode ``activeOutput`` as the active id; ``0`` is nothing selected."""
        if state_name == "activeOutput":
            return whole_number(raw)
        return None

    def command_select(self, output_id: int) -> str:
        """Activate one output [D §Radio 4868-4872].

        ``0`` cannot be selected directly — it routes to ``reset`` [D §Radio
        4873-4876].  An id this block does not offer is an enumeration miss:
        it refuses with ``argument_out_of_range`` and never reaches the wire,
        because a typo'd id is indistinguishable from success without a
        read-back (README §Arguments out of range, ``ctl-in-007``).  A boolean
        is refused on the same ground: ``True`` would compare equal to output
        ``1`` and ``False`` to ``0``, so a flag accidentally passed here would
        select, or reset, on a value that is not an id at all.
        """
        if isinstance(output_id, bool):
            msg = f"radio control {self.uuid_action} cannot select the boolean {output_id!r}"
            raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
        # An integer the interpreter cannot spell refuses before the miss
        # message below would spell it (backlog L.5g item 3).
        _refuse_unspellable_integer(output_id)
        if output_id == 0:
            return "reset"
        if output_id in self.typed_details.outputs:
            return format_wire_number(output_id)
        msg = f"radio control {self.uuid_action} has no output {output_id}"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)

    def command_reset(self) -> str:
        """Deselect everything: ``activeOutput`` goes to 0 [D §Radio 4873-4876]."""
        return "reset"

    def command_next(self) -> str:
        """Next output, honouring the project's skip-0 parameter [D §Radio 4877-4881]."""
        return "next"

    def command_prev(self) -> str:
        """Previous output, honouring the project's skip-0 parameter [D §Radio 4882-4886]."""
        return "prev"


class TextInput(Control):
    """A text input: the text is both its state and its command payload."""

    loxone_type: ClassVar[str] = "TextInput"

    @property
    def typed_states(self) -> TextInputStates:
        """State uuids of this block."""
        return TextInputStates(text=self.states.get("text"))

    @property
    def typed_details(self) -> TextInputDetails:
        """``maxLength`` and ``retain``, both optional."""
        return TextInputDetails(
            max_length=whole_number(self.details.get("maxLength")),
            retain=raw_bool(self.details.get("retain")),
        )

    def decode(self, state_name: str, raw: object) -> str | None:
        """Decode the ``text`` state — text passes as text.

        An empty string is a legitimate text value (a cleared input); a
        payload that is not text is *no information*, not ``""``.
        """
        if state_name == "text":
            return raw if isinstance(raw, str) else None
        return None

    def command_set_text(self, text: str) -> str:
        """Send new text, escaped by this family's rule [D §TextInput 5765-5773]."""
        return text_input_command(text)


class InfoOnlyAnalog(Control):
    """A read-only analog value with a display format."""

    loxone_type: ClassVar[str] = "InfoOnlyAnalog"

    @property
    def typed_states(self) -> InfoOnlyAnalogStates:
        """State uuids of this block."""
        return InfoOnlyAnalogStates(value=self.states.get("value"))

    @property
    def typed_details(self) -> InfoOnlyAnalogDetails:
        """The printf-style ``format``; unit and precision are the view."""
        return InfoOnlyAnalogDetails(format=text_or_none(self.details.get("format")))

    def decode(self, state_name: str, raw: object) -> object:
        """Decode ``value`` with the generic analog read — no -1 marker here."""
        if state_name == "value":
            return analog_value(raw)
        return None


class InfoOnlyDigital(Control):
    """A read-only digital value with an on/off display pair."""

    loxone_type: ClassVar[str] = "InfoOnlyDigital"

    @property
    def typed_states(self) -> InfoOnlyDigitalStates:
        """State uuids of this block."""
        return InfoOnlyDigitalStates(active=self.states.get("active"))

    @property
    def typed_details(self) -> InfoOnlyDigitalDetails:
        """``text.on`` and ``text.off`` [D §InfoOnlyDigital 2955-2960]."""
        display = self.details.get("text")
        on_text: str | None = None
        off_text: str | None = None
        if isinstance(display, Mapping):
            on_text = text_or_none(display.get("on"))
            off_text = text_or_none(display.get("off"))
        return InfoOnlyDigitalDetails(on_text=on_text, off_text=off_text)

    def infer_kind(self, category: str | None = None) -> DigitalKind | None:
        """Best-effort guess at what this block senses (**LC-A.9-6**).

        ``category`` overrides the block's own category name; unknown phrases
        and an absent category both give *no kind*.
        """
        resolved = category if category is not None else (self.category.name if self.category is not None else None)

        return infer_digital_kind(self.details, resolved)

    def decode(self, state_name: str, raw: object) -> bool | None:
        """Decode ``active`` as a digital value."""
        if state_name == "active":
            return digital_value_is_on(raw)
        return None


class InfoOnlyText(Control):
    """A read-only text value."""

    loxone_type: ClassVar[str] = "InfoOnlyText"

    @property
    def typed_states(self) -> InfoOnlyTextStates:
        """State uuids of this block."""
        return InfoOnlyTextStates(text=self.states.get("text"))

    @property
    def typed_details(self) -> InfoOnlyTextDetails:
        """The display ``format``."""
        return InfoOnlyTextDetails(format=text_or_none(self.details.get("format")))

    def decode(self, state_name: str, raw: object) -> str | None:
        """Decode ``text`` — text passes as text, junk is no information."""
        if state_name == "text":
            return raw if isinstance(raw, str) else None
        return None


class TextState(Control):
    """A text state with an optional icon and colour descriptor."""

    loxone_type: ClassVar[str] = "TextState"

    @property
    def typed_states(self) -> TextStateStates:
        """State uuids of this block (``iconAndColor`` is 13.1+)."""
        return TextStateStates(
            text_and_icon=self.states.get("textAndIcon"),
            icon_and_color=self.states.get("iconAndColor"),
        )

    @property
    def typed_details(self) -> TextStateDetails:
        """No modelled details on this type."""
        return TextStateDetails()

    def decode(self, state_name: str, raw: object) -> str | Mapping[str, str] | None:
        """Decode ``textAndIcon`` as text or ``iconAndColor`` as a mapping.

        A malformed icon descriptor decodes to the empty mapping, never an
        error (:func:`text_state_icon_and_color`); an unknown state name is
        *no information*.
        """
        if state_name == "textAndIcon":
            return raw if isinstance(raw, str) else None
        if state_name == "iconAndColor":
            return text_state_icon_and_color(raw)
        return None


#: The classes this module registers [D §Switch … §TextState].  The registry is
#: the shared module's :func:`aioloxone.controls.build_registry`, which raises
#: when a Loxone type name arrives twice (README §Registration); registering an
#: input type here is also what makes the light controller's Switch-typed
#: circuits resolve (§LCV2 Subcontrols), and that needs no edit in the lighting
#: module.
#: The classes this module registers.  Registration is the package's
#: :func:`aioloxone.controls.build_registry` over ``AREA_MODULES``: a name
#: registered twice, by this module or any other, is a build error raised
#: there (README §Registration), so exporting this tuple is the whole mechanism
#: and no lane edits another lane's file to add a row.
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
