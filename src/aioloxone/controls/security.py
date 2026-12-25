"""Access and security controls: alarm, smoke alarm, presence, NFC, tracker.

Behaviour source: ``docs/spec/controls/access-security.md`` with the shared
rules of ``docs/spec/controls/README.md``. Line anchors are the *Structure
File* v17 text export: §Alarm 1044-1128, §SmokeAlarm 5216-5291,
§PresenceDetector 4887-4925, §NFC Code Touch 3833-4036, §Tracker 5811-5822,
§Central Objects 1736-1766.

Every write here moves something security-relevant and a ``Code 200`` proves
nothing, so each builder names the state to read back (AGENTS rule 7). No
builder takes a visualisation password: the action segment is identical on the
plain and the secured route, only the route differs (README §Secured controls).
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, Final

from aioloxone._reading import as_number, as_whole_number, digital_state
from aioloxone.controls._shared import (
    _refuse_unspellable_integer,
    _spellable,
    format_wire_number,
    whole_number_argument,
)
from aioloxone.errors import ErrorReason, LoxoneArgumentError
from aioloxone.redaction import hidden_repr
from aioloxone.structure.index import CREDENTIAL_STATE_RULES
from aioloxone.structure.model import Control

from .shading import CentralMember, central_members

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "CREDENTIAL_STATES",
    "TYPES",
    "Alarm",
    "AlarmAction",
    "AlarmArmMode",
    "AlarmMode",
    "CentralAlarm",
    "NfcAccessEvent",
    "NfcCodeTouch",
    "NfcHistoryType",
    "PresenceDetector",
    "SmokeAlarm",
    "SmokeCause",
    "Tracker",
    "alarm_ack_command",
    "alarm_arm_command",
    "alarm_command",
    "alarm_delay",
    "alarm_disarm_command",
    "alarm_mode_from_states",
    "nfc_access_events",
    "nfc_timestamp",
    "requires_code",
    "smoke_causes",
    "tracker_entries",
    "unix_timestamp",
]

_TRACKER_ENTRIES_STATE: Final[str] = "entries"
_TRACKER_LINE_BREAK: Final[str] = "\x14"
_ALARM_ARMED_STATE: Final[str] = "armed"
_ALARM_DISABLED_MOVE_STATE: Final[str] = "disabledMove"
_ALARM_ARMED_AT_STATE: Final[str] = "armedAt"
_ALARM_NEXT_LEVEL_AT_STATE: Final[str] = "nextLevelAt"
_SMOKE_ACOUSTIC_DETAIL: Final[str] = "hasAcousticAlarm"
_SMOKE_INFINITE_SERVICE_MODE: Final[int] = 99999
_PRESENCE_ACTIVE_STATE: Final[str] = "active"
_PRESENCE_TIME_STATE: Final[str] = "time"
_NFC_OUTPUT_FIRST: Final[int] = 1
_NFC_OUTPUT_LAST: Final[int] = 6
_SECONDS_PER_MILLISECOND: Final[float] = 1000.0

#: The NFC state whose uuid reports which trigger authenticated. Neither the
#: v17 nor the v16 export names it; the spelling follows the camel-case rule of
#: README §Command construction and the key is the single flip point for
#: **LC-R.3-1**.
NFC_AUTH_TRIGGER_STATE: Final[str] = "authTrigger"

#: Observed runtime state carrying the name of the last authenticating user
#: [O, ``loxone-protocol`` skill live-verified states].
NFC_LAST_USER_STATE: Final[str] = "lastuser"


class AlarmArmMode(StrEnum):
    """How the alarm is armed: inside with movement disabled, or away."""

    HOME = "home"
    """Armed inside with movement detection disabled [access-security.md §Alarm; D §Alarm 1100-1113]."""
    AWAY = "away"
    """Armed with everything watched [access-security.md §Alarm; D §Alarm 1100-1113]."""


class AlarmMode(StrEnum):
    """The alarm mode as *read* from its two streamed states."""

    DISARMED = "disarmed"
    """The ``armed`` state is off — disarmed, whatever the movement state reads.

    [D §Alarm 1053-1054 + O 2026-09-13 (LC-F.10-1)].
    """
    ARMED_HOME = "armed_home"
    """Armed with movement disabled [D §Alarm 1100-1113 + access-security.md]."""
    ARMED_AWAY = "armed_away"
    """Armed with movement enabled [D §Alarm 1100-1113 + access-security.md]."""


class AlarmAction(StrEnum):
    """The five actions the modelled Alarm surface offers."""

    ARM = "arm"
    """Arm the area through the exit delay: ``delayedon/0`` (home), ``delayedon/1`` (away).

    A plain ``on`` is never sent [D §Alarm 1102-1113 + O LC-F.10-1].
    """
    DISARM = "disarm"
    """Disarm: ``off`` [D §Alarm 1120-1121]."""
    ACKNOWLEDGE = "acknowledge"
    """Acknowledge the alarm — the ``quit`` command [D §Alarm 1122-1123]."""
    MOTION_ON = "motion_on"
    """Enable movement detection: ``dismv/1`` [D §Alarm 1124-1128; polarity I — LC-R.2c-1]."""
    MOTION_OFF = "motion_off"
    """Disable movement detection: ``dismv/0`` [D §Alarm 1124-1128; polarity I — LC-R.2c-1]."""


class SmokeCause(StrEnum):
    """A smoke-detector cause bit [D §SmokeAlarm 5261-5266, 5228-5233]."""

    SMOKE = "smoke"
    WATER = "water"
    TEMPERATURE = "temperature"
    ARC_FAULT = "arc_fault"


class NfcHistoryType(StrEnum):
    """An NFC history entry type [D §NFC 3916-3931].

    The wire name reads as morphemes: an optional permission prefix
    (``denied_``/``allowed_``), the presenting thing (``code``, ``nfc``,
    ``app``, ``external``) and an outcome suffix (``_named``,
    ``_ambiguous``, ``_disabled``).
    """

    CODE = "code"
    CODE_NAMED = "code_named"
    CODE_AMBIGUOUS = "code_ambiguous"
    NFC = "nfc"
    NFC_NAMED = "nfc_named"
    NFC_AMBIGUOUS = "nfc_ambiguous"
    APP = "app"
    """A use via the app [D §NFC 3916-3931; access-security.md §NfcCodeTouch]."""
    DENIED_CODE = "denied_code"
    """A denied code [D §NFC 3916-3931; access-security.md §NfcCodeTouch]."""
    DENIED_NFC = "denied_nfc"
    """A denied nfc use [D §NFC 3916-3931; access-security.md §NfcCodeTouch]."""
    DENIED_APP = "denied_app"
    """A denied app use [D §NFC 3916-3931; access-security.md §NfcCodeTouch]."""
    ALLOWED_EXTERNAL = "allowed_external"
    """An allowed external trigger [D §NFC 3916-3931; access-security.md §NfcCodeTouch]."""
    DENIED_EXTERNAL = "denied_external"
    """A denied external trigger [D §NFC 3916-3931; access-security.md §NfcCodeTouch]."""
    CODE_DISABLED = "code_disabled"
    """A disabled keycode [D §NFC 3916-3931; access-security.md §NfcCodeTouch]."""
    NFC_DISABLED = "nfc_disabled"
    """A disabled nfc [D §NFC 3916-3931; access-security.md §NfcCodeTouch]."""


#: Wire ``type`` -> history type [D §NFC 3916-3931]: the document numbers the
#: types densely from 0 to 13 in exactly the declaration order above, so the
#: enum's own iteration order is the code table — one list, no drift.
NFC_HISTORY_TYPES: Final[dict[int, NfcHistoryType]] = dict(enumerate(NfcHistoryType))

#: The wire codes that grant passage [D §NFC 3916-3931]: the seven recognised
#: identifications (0-6) and the external allow (10). Anything else — including
#: a code this table does not name — is a denial, because permission is never
#: assumed [S].
_NFC_ALLOWED_CODES: Final[frozenset[int]] = frozenset(range(7)) | {10}

#: The allowed half of the table, read off the code table so the two can
#: never disagree about a type.
NFC_ALLOWED_HISTORY_TYPES: Final[frozenset[NfcHistoryType]] = frozenset(
    NFC_HISTORY_TYPES[code] for code in sorted(_NFC_ALLOWED_CODES)
)

#: Smoke-alarm cause bitmask [D §SmokeAlarm 5261-5266].
SMOKE_CAUSE_BITS: Final[dict[SmokeCause, int]] = {
    SmokeCause.SMOKE: 0x01,
    SmokeCause.WATER: 0x02,
    SmokeCause.TEMPERATURE: 0x04,
    SmokeCause.ARC_FAULT: 0x08,
}

#: ``dismv`` argument that *enables* movement [D §Alarm 1124-1128]. The
#: document and the pre-rewrite library disagree here; this one constant is the
#: flip point for **LC-R.2c-1** (access-security §Alarm, movement enable row).
ALARM_MOVEMENT_ENABLE_ARGUMENT: Final[int] = 1


def _refuse(detail: str) -> LoxoneArgumentError:
    """Build the one refusal this module raises for an out-of-domain argument."""
    return LoxoneArgumentError(detail, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)


def alarm_arm_command(mode: AlarmArmMode | str) -> str:
    """Build the delayed arm command for a mode: ``delayedon/0`` or ``delayedon/1``.

    The argument of ``delayedon`` is the *movement* flag, 0 = without movement
    and 1 = with movement [D §Alarm 1102-1113], and the owner's 2026-09-13
    read-back run settled which mode each spelling reaches (LC-F.10-1):
    ``delayedon/0`` arms home, ``delayedon/1`` arms away.
    """
    wanted = _arm_mode(mode)
    movement = 1 if wanted is AlarmArmMode.AWAY else 0
    return f"delayedon/{movement}"


def alarm_disarm_command() -> str:
    """Return the disarm word [D §Alarm 1120-1121]."""
    return "off"


def alarm_ack_command() -> str:
    """Return the acknowledge word [D §Alarm 1122-1123]."""
    return "quit"


def _arm_mode(mode: AlarmArmMode | str) -> AlarmArmMode:
    """Validate an arm mode; an unknown word is an enumeration refusal.

    A value that cannot spell itself cannot name a mode either: the ``str()``
    conversion is guarded and such a value is refused with the same
    ``argument_out_of_range`` word, named by ``_spellable``, which never runs
    the value's own ``str`` (review L.5m follow-up).
    """
    # An int past the interpreter's digit limit would raise a bare
    # ``ValueError`` from ``str()`` below; refuse it typed first (review
    # L.5g Major 1, README §Arguments out of range).
    _refuse_unspellable_integer(mode)
    if isinstance(mode, AlarmArmMode):
        return mode
    try:
        text = str(mode).strip()
    except Exception:  # noqa: BLE001 - a caller's own ``str`` may raise anything; the refusal must not leak it (review L.5m follow-up)
        msg = f"unknown alarm arm mode {_spellable(mode)}"
        raise _refuse(msg) from None
    try:
        return AlarmArmMode(text)
    except ValueError:
        msg = f"unknown alarm arm mode {text!r}"
        raise _refuse(msg) from None


def _alarm_action(action: AlarmAction | str) -> AlarmAction:
    """Validate an alarm action word; an unknown word is an enumeration refusal.

    A value that cannot spell itself cannot name an action either: the
    ``str()`` conversion is guarded and such a value is refused with the same
    ``argument_out_of_range`` word, named by ``_spellable``, which never runs
    the value's own ``str`` (review L.5m follow-up).
    """
    # An int past the interpreter's digit limit would raise a bare
    # ``ValueError`` from ``str()`` below; refuse it typed first (review
    # L.5g Major 1, README §Arguments out of range).
    _refuse_unspellable_integer(action)
    if isinstance(action, AlarmAction):
        return action
    try:
        text = str(action).strip()
    except Exception:  # noqa: BLE001 - a caller's own ``str`` may raise anything; the refusal must not leak it (review L.5m follow-up)
        msg = f"unknown alarm action {_spellable(action)}"
        raise _refuse(msg) from None
    try:
        return AlarmAction(text)
    except ValueError:
        msg = f"unknown alarm action {text!r}"
        raise _refuse(msg) from None


def alarm_command(action: AlarmAction | str, mode: AlarmArmMode | str | None = None) -> str:
    """Build any of the five modelled alarm actions in one call.

    ``ARM`` needs a mode; without one it is refused before anything is sent,
    because the two arm spellings differ by exactly that argument
    [D §Alarm 1102-1113].
    """
    wanted = _alarm_action(action)
    if wanted is AlarmAction.ARM:
        return alarm_arm_command(_arm_mode(_require_mode(mode)))
    if wanted is AlarmAction.DISARM:
        return alarm_disarm_command()
    if wanted is AlarmAction.ACKNOWLEDGE:
        return alarm_ack_command()
    movement = ALARM_MOVEMENT_ENABLE_ARGUMENT if wanted is AlarmAction.MOTION_ON else 0
    return f"dismv/{movement}"


def _require_mode(mode: AlarmArmMode | str | None) -> AlarmArmMode | str:
    """Require the arm mode that ``ARM`` cannot do without."""
    if mode is None:
        msg = "arming needs an arm mode: home or away"
        raise _refuse(msg)
    return mode


#: The decision table of §Alarm: the pair of decoded states decides the mode.
#: Every key that carries a ``None`` is absent on purpose — a missing ``armed``
#: state is *no mode*, not "disarmed", and an armed alarm with no movement state
#: cannot tell home from away, so it has no mode rather than an assumed one
#: [D §Alarm 1053-1054, 1095-1096 + O, the owner's 2026-09-13 read-back run
#: (LC-F.10-1); vector ctl-se-016].
ALARM_MODE_BY_STATES: Final[dict[tuple[bool | None, bool | None], AlarmMode]] = {
    (False, True): AlarmMode.DISARMED,
    (False, False): AlarmMode.DISARMED,
    (False, None): AlarmMode.DISARMED,
    (True, True): AlarmMode.ARMED_HOME,
    (True, False): AlarmMode.ARMED_AWAY,
}


def alarm_mode_from_states(armed: object, disabled_move: object) -> AlarmMode | None:
    """Read the alarm mode from the pair of states; never assume it.

    Both states are decoded first and the pair is looked up in
    :data:`ALARM_MODE_BY_STATES`, which is the decision table of §Alarm written
    out: disarmed when ``armed`` is off, armed-home when armed with movement
    disabled, armed-away when armed with movement enabled
    [D §Alarm 1053-1054, 1095-1096 + O, the owner's 2026-09-13 read-back run
    (LC-F.10-1)]. A pair the table does not carry — because a state is missing —
    has no mode; the lookup answers ``None`` and no mode is invented.
    """
    return ALARM_MODE_BY_STATES.get((digital_state(armed), digital_state(disabled_move)))


def unix_timestamp(value: object, *, unit: str = "s") -> dt.datetime | None:
    """Convert a Unix stamp to an aware UTC datetime, or *no information*.

    Both documented bases are reachable: seconds (the default) and
    ``unit="ms"`` [D §NFC Code Touch 3855-3861 for milliseconds, §Alarm
    1088-1090 for seconds]. ``0`` is the documented "nothing yet" marker, not
    a moment, and an ISO-8601 text is accepted as a fallback because the raw
    stamp format has never been captured unredacted [I — LC-A.10-4 / F#21];
    this function's ``unit`` argument is the flip point for LC-A.10-4.
    """
    number = as_number(value)
    if number is not None:
        if not number:
            return None
        seconds = number / _SECONDS_PER_MILLISECOND if unit == "ms" else number
        try:
            return dt.datetime.fromtimestamp(seconds, dt.UTC)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        return _iso_timestamp(value)
    return None


def _iso_timestamp(text: str) -> dt.datetime | None:
    """Parse an ISO-8601 stamp, assuming UTC when the text carries no offset."""
    try:
        parsed = dt.datetime.fromisoformat(text.strip())
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=dt.UTC)
    return parsed.astimezone(dt.UTC)


def nfc_timestamp(ms: object) -> dt.datetime | None:
    """Convert an NFC ``codeDate``/``historyDate`` millisecond stamp to UTC.

    [D §NFC Code Touch 3855-3861; the seconds reading of the history *entry*
    ``ts`` is the other half of LC-A.10-4.]
    """
    return unix_timestamp(ms, unit="ms")


@dataclass(frozen=True, slots=True, kw_only=True)
class NfcAccessEvent:
    """One decoded access-history entry.

    It carries **no** text besides the user name: a history ``description``
    may echo a typed code, so the record keeps none [S — access-security
    §Credentials]. The user name is personal text itself (SR-7.5): the
    :meth:`__repr__` prints the decision, never the name.
    """

    user: str | None
    output: int | None
    type: NfcHistoryType | None
    ts: dt.datetime | None

    def __repr__(self) -> str:
        """Print when and whether, never who: the user name stays out (SR-7.5)."""
        return hidden_repr(self, ("output", "type", "ts"))

    @property
    def allowed(self) -> bool:
        """Report whether the entry's type is one of the allowed forms.

        An unknown or missing type is a denial: permission is never assumed
        [D §NFC 3905-3931 + S].
        """
        return self.type in NFC_ALLOWED_HISTORY_TYPES


def _history_type(value: object) -> NfcHistoryType | None:
    """Map an entry ``type`` code; a code the table does not name is nothing."""
    code = as_whole_number(value)
    if code is None:
        return None
    return NFC_HISTORY_TYPES.get(code)


def _entry_user(entry: Mapping[str, object]) -> str | None:
    """Return the user name of a history row; an empty name is no name.

    The record carries no other text: a history ``description`` may echo a
    typed code, so none is kept [S — access-security §Credentials].
    """
    name = entry.get("user")
    return name if isinstance(name, str) and name else None


def _history_rows(history_json: object) -> tuple[object, ...]:
    """Return the rows of a ``history`` payload.

    The payload is a JSON array of entry objects [D §NFC 3901-3931]; it is
    accepted as text or already parsed. Text that is not a JSON array, and any
    payload that is no array, yields no rows rather than a guess [S].
    """
    payload = history_json
    if isinstance(payload, str):
        text = payload.strip()
        if not text:
            return ()
        try:
            payload = json.loads(text)
        except ValueError:
            return ()
    return tuple(payload) if isinstance(payload, list) else ()


def _access_event(entry: object) -> NfcAccessEvent | None:
    """Read one history row as an access record; a row that is no object is not one.

    ``output`` is read without defaulting it: ``-1`` is the denied-access
    marker and ``0`` the first factor of two-factor authentication, so an
    absent output decodes to ``None`` and never to 0
    [D §NFC 3905-3908 + README §Value reading rule 1].
    """
    if not isinstance(entry, dict):
        return None
    return NfcAccessEvent(
        user=_entry_user(entry),
        output=as_whole_number(entry.get("output")),
        type=_history_type(entry.get("type")),
        ts=unix_timestamp(entry.get("ts")),
    )


def nfc_access_events(history_json: object) -> tuple[NfcAccessEvent, ...]:
    """Decode the ``history`` payload into access records, one reader per row."""
    return tuple(event for event in (_access_event(row) for row in _history_rows(history_json)) if event is not None)


def smoke_causes(bits: object) -> frozenset[SmokeCause]:
    """Decode the ``alarmCause`` bitmask.

    An unreadable value claims **no** cause, never a guess [D §SmokeAlarm
    5261-5266, 5228-5233].
    """
    code = as_whole_number(bits)
    if code is None:
        return frozenset()
    return frozenset(cause for cause, bit in SMOKE_CAUSE_BITS.items() if code & bit)


def requires_code(*, is_secured: bool) -> bool:
    """Report whether a control needs the visualisation password [D §Controls 497-498].

    The refusal itself belongs to the session's command path, which raises
    ``LoxoneUnsupportedError(reason="secured-control")`` before sending
    (README §Secured controls, CG-G10-4 interim rule); builders never see a
    code and produce the identical segment on both routes.
    """
    return bool(is_secured)


def tracker_entries(raw: object) -> tuple[str, ...] | None:
    """Split a Tracker ``entries`` payload into its entries.

    Entries are separated by ``|`` and the control character 0x14 marks a
    newline inside one entry [D §Tracker 5817-5822]. A JSON-array payload is accepted too [X;
    I — LC-A.10-5: which shapes firmware 17 streams]; an empty payload is the
    empty list and an unusable payload is *no information*, so the consumer
    keeps its last known list [S].
    """
    payload = raw
    if isinstance(payload, str):
        text = payload.strip()
        if not text:
            return ()
        if text.startswith("["):
            try:
                payload = json.loads(text)
            except ValueError:
                return _split_entries(text)
        else:
            return _split_entries(text)
    if isinstance(payload, list):
        return tuple(entry.replace(_TRACKER_LINE_BREAK, "\n") for entry in payload if isinstance(entry, str))
    return None


def _split_entries(text: str) -> tuple[str, ...]:
    """Split the documented pipe form and turn 0x14 back into a newline."""
    return tuple(entry.replace(_TRACKER_LINE_BREAK, "\n") for entry in text.split("|") if entry)


class Alarm(Control):
    """The alarm block [D §Alarm 1044-1128]."""

    loxone_type: ClassVar[str] = "Alarm"

    @property
    def armed_state_uuid(self) -> str | None:
        """Return the uuid of the ``armed`` digital state [D §Alarm 1053-1054]."""
        return self.states.get(_ALARM_ARMED_STATE) or None

    @property
    def disabled_move_state_uuid(self) -> str | None:
        """Return the uuid of the ``disabledMove`` state [D §Alarm 1095-1096]."""
        return self.states.get(_ALARM_DISABLED_MOVE_STATE) or None

    def arm(self, mode: AlarmArmMode | str) -> str:
        """Build the delayed arm command for a mode (see :func:`alarm_arm_command`)."""
        return alarm_arm_command(mode)

    def disarm(self) -> str:
        """Return the disarm word."""
        return alarm_disarm_command()

    def acknowledge(self) -> str:
        """Return the acknowledge word."""
        return alarm_ack_command()

    def motion_command(self, *, enabled: bool) -> str:
        """Build ``dismv/{n}`` for the motion detector.

        The document pairs ``1`` with "enable movement" [D §Alarm 1124-1128];
        the polarity is **LC-R.2c-1** and :data:`ALARM_MOVEMENT_ENABLE_ARGUMENT`
        is the flip. Read ``disabledMove`` back before trusting the write.
        """
        return alarm_command(AlarmAction.MOTION_ON if enabled else AlarmAction.MOTION_OFF)

    @staticmethod
    def mode_from_states(armed: object, disabled_move: object) -> AlarmMode | None:
        """Read the mode from the two streamed states (see :func:`alarm_mode_from_states`)."""
        return alarm_mode_from_states(armed, disabled_move)

    @staticmethod
    def delay(armed_at: object, next_level_at: object) -> dt.timedelta | None:
        """Return the delay between arming and the next level (see :func:`alarm_delay`)."""
        return alarm_delay(armed_at, next_level_at)

    def requires_code(self) -> bool:
        """Report whether this alarm needs the visualisation password [D §Controls 497-498]."""
        return requires_code(is_secured=self.is_secured)


def alarm_delay(armed_at: object, next_level_at: object) -> dt.timedelta | None:
    """Return ``nextLevelAt - armedAt`` as a duration.

    Both stamps are Unix seconds and ``0`` is the documented initial value, so
    either one missing, unreadable or zero gives *no delay* [D §Alarm
    1088-1090, 1072-1074 + README §Value reading rule 1].
    """
    armed = unix_timestamp(armed_at)
    next_level = unix_timestamp(next_level_at)
    if armed is None or next_level is None:
        return None
    return next_level - armed


class SmokeAlarm(Control):
    """The smoke detector block [D §SmokeAlarm 5216-5291]."""

    loxone_type: ClassVar[str] = "SmokeAlarm"

    @property
    def has_acoustic_alarm(self) -> bool:
        """Report whether a Qh device is wired, from ``details.hasAcousticAlarm`` [D §SmokeAlarm 5220-5227]."""
        return digital_state(self.details.get(_SMOKE_ACOUSTIC_DETAIL)) is True

    @staticmethod
    def causes(alarm_cause: object) -> frozenset[SmokeCause]:
        """Decode the cause bitmask (see :func:`smoke_causes`)."""
        return smoke_causes(alarm_cause)

    def mute_command(self) -> str:
        """Return the siren-mute word [D §SmokeAlarm 5282-5283]."""
        return "mute"

    def confirm_command(self) -> str:
        """Return the acknowledge word [D §SmokeAlarm 5284-5285]."""
        return "confirm"

    def service_mode_command(self, seconds: int) -> str:
        """Build ``servicemode/{n}``: 0 off, 1 infinite, above 1 a duration.

        A negative or fractional duration is **refused** rather than clamped:
        a silent clamp would arm or silence a siren for a time nobody asked
        for [P — README §Arguments out of range, the duration rule; D
        §SmokeAlarm 5286-5289]. ``1`` is the documented infinite service mode,
        which streams back as ``timeServiceMode`` 99999.  An integer past the
        interpreter's integer-string limit refuses with ``argument_out_of_range``
        at the counted gate, and the wire spelling goes through the layer's
        last number gate, so no bare ``ValueError`` escapes (backlog L.5g item 2).
        """
        value = whole_number_argument(seconds)
        if value < 0:
            msg = "service mode seconds cannot be negative"
            raise _refuse(msg)
        return f"servicemode/{format_wire_number(value)}"

    def drill_command(self) -> str:
        """Return the test-alarm word ``startDrill``, 10.3+ [D §SmokeAlarm 5290-5291]."""
        return "startDrill"


class PresenceDetector(Control):
    """The presence detector block [D §PresenceDetector 4887-4925]."""

    loxone_type: ClassVar[str] = "PresenceDetector"

    @property
    def active_state_uuid(self) -> str | None:
        """Return the uuid of the ``active`` presence state [D §PresenceDetector 4896]."""
        return self.states.get(_PRESENCE_ACTIVE_STATE) or None

    @property
    def overrun_time_state_uuid(self) -> str | None:
        """Return the uuid of the ``time`` overrun state [D §PresenceDetector 4905-4907]."""
        return self.states.get(_PRESENCE_TIME_STATE) or None

    def overrun_time_command(self, seconds: int) -> str:
        """Build ``time/{s}`` for the overrun time [D §PresenceDetector 4908-4910]."""
        return f"time/{_clamped_span(seconds)}"

    def presence_command(self, seconds: int) -> str:
        """Build ``presence/{s}``: force presence for a duration [D §PresenceDetector 4911-4913]."""
        return f"presence/{_clamped_span(seconds)}"

    def deactivate_command(self, seconds: int) -> str:
        """Build ``deactivate/{s}``: suppress presence for a duration [D §PresenceDetector 4920-4921]."""
        return f"deactivate/{_clamped_span(seconds)}"


def _clamped_span(seconds: object) -> str:
    """Return the wire spelling of a presence time span, floored at zero seconds.

    The three presence durations are whole seconds with a documented floor of
    0 [README §Arguments out of range, the duration rule; access-security
    §PresenceDetector]. A negative value clamps to that floor; a fraction,
    ``nan``, an infinity, a boolean and anything that is not a number at all
    refuse instead of reaching the wire through the shared duration check
    (findings L-M13 and P.11b-2).
    """
    return str(whole_number_argument(seconds, minimum=0, clamp=True))


def _output_number(value: object) -> int | None:
    """Return the ``output/{1-6}`` member an argument names, or nothing.

    Membership is on the number itself: numeric text is a *reading* rule
    (README §Value reading), not a rule about who belongs to an enumeration, and
    a boolean or a fraction would reach the wire wearing Python's own spelling —
    ``output/3.0`` is not a documented command [D §NFC 3895-3896 +
    README §Arguments out of range].
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if _NFC_OUTPUT_FIRST <= value <= _NFC_OUTPUT_LAST else None


class NfcCodeTouch(Control):
    """The NFC code touch reader [D §NFC Code Touch 3833-4036].

    The credential states (``lastcode``, ``lasttag``, ``events``, ``lastid``,
    ``nfcLearnResult``) are exposed by the structure layer only through the
    redaction rule set (:data:`CREDENTIAL_STATES`); nothing here reads them.
    """

    loxone_type: ClassVar[str] = "NfcCodeTouch"

    @property
    def auth_trigger_state_uuid(self) -> str | None:
        """Return the uuid of the authentication-trigger state.

        [I — **LC-R.3-1**: no structure-file export names this state, so the
        key is the single flip point; a control that does not wire it yields
        ``None``.]
        """
        return self.states.get(NFC_AUTH_TRIGGER_STATE) or None

    @property
    def last_user_state_uuid(self) -> str | None:
        """Return the uuid of the observed ``lastuser`` state [O]."""
        return self.states.get(NFC_LAST_USER_STATE) or None

    @staticmethod
    def timestamp(value: object) -> dt.datetime | None:
        """Convert a millisecond stamp (see :func:`nfc_timestamp`)."""
        return nfc_timestamp(value)

    @staticmethod
    def access_events(history_json: object) -> tuple[NfcAccessEvent, ...]:
        """Decode the ``history`` payload (see :func:`nfc_access_events`)."""
        return nfc_access_events(history_json)

    def output_command(self, output: int) -> str:
        """Build ``output/{n}`` for one of the six outputs [D §NFC 3893-3898].

        The output number is an **enumeration**: ``1`` … ``6`` and nothing else,
        so anything else refuses with ``argument_out_of_range`` and never
        reaches the wire (README §Arguments out of range). Text, a boolean and a
        fraction are not members of it and refuse the same way — the refusal is
        this library's, not a ``TypeError`` from a comparison, and the rendered
        command is the member itself, never the argument's own text.
        A ``Code 423`` reply means the user is not permitted at the moment
        [D §NFC 3897-3898].
        """
        member = _output_number(output)
        if member is None:
            msg = "nfc output must be one of 1 to 6"
            raise _refuse(msg)
        return f"output/{member}"

    def history_command(self) -> str:
        """Return the history list command [D §NFC 3899-3901]."""
        return "history"

    def codes_command(self) -> str:
        """Return the code list command [D §NFC 3945]."""
        return "codes"

    def start_learn_command(self) -> str:
        """Return the NFC learn start word, 10.2+ [D §NFC 4029-4033]."""
        return "nfc/startlearn"

    def stop_learn_command(self) -> str:
        """Return the NFC learn stop word, 10.2+ [D §NFC 4034-4036]."""
        return "nfc/stoplearn"


class Tracker(Control):
    """The tracker block whose ``entries`` state carries the note list [D §Tracker 5811-5822]."""

    loxone_type: ClassVar[str] = "Tracker"

    @property
    def entries_state_uuid(self) -> str | None:
        """Return the uuid of the ``entries`` text state [D §Tracker 5818]."""
        return self.states.get(_TRACKER_ENTRIES_STATE) or None

    @staticmethod
    def entries(raw: object) -> tuple[str, ...] | None:
        """Split an ``entries`` payload (see :func:`tracker_entries`)."""
        return tracker_entries(raw)


class CentralAlarm(Control):
    """The alarm central object: members only [D §Central Objects 1736-1766].

    It is an ordinary :class:`Control` — the structure lists its members in
    ``details.controls`` and nothing else; there is no central command and no
    aggregate state to decode.
    """

    loxone_type: ClassVar[str] = "CentralAlarm"

    @property
    def members(self) -> tuple[CentralMember, ...]:
        """Return the members listed in ``details.controls`` [D §Central Objects 1746-1749]."""
        return central_members(self.details)


#: Control type -> state names whose values are credentials. One list, owned by
#: the structure layer, shared with :mod:`aioloxone.structure.index` so the two
#: cannot drift (access-security §Credentials, structure SR-7.1).
CREDENTIAL_STATES: Mapping[str, frozenset[str]] = CREDENTIAL_STATE_RULES

#: The security types this module registers with the area registry.
TYPES: tuple[type[Control], ...] = (
    Alarm,
    SmokeAlarm,
    PresenceDetector,
    NfcCodeTouch,
    Tracker,
    CentralAlarm,
)
