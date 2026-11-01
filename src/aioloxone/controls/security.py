r"""Security and access: Alarm, SmokeAlarm, PresenceDetector, NFC, Tracker.

Typed :class:`~aioloxone.structure.model.Control` subclasses plus the pure
semantics helpers for alarms, smoke alarms, presence detectors, NFC Code
Touch readers, trackers and the central alarm object. Evidence tags per
skill ``loxone-protocol``: [D] *Structure File* v17 (line numbers of the
local text export), [O] observed on the maintainer's Miniserver fw
17.2.8.28, [X] the PyLoxone fork at ``d266d8e``, [I] inferred — behind a
named helper with a ``LIVE-CHECKS.md`` entry.

Facts this module rests on (SF v17 line numbers):

* Alarm (SF 1044-1128): states ``armed``, ``armedAt`` (Unix s, 0 until
  armed) [D SF ~1100], ``nextLevelAt`` (Unix s) [D SF ~1063], ``level``
  and ``nextLevel`` 1-6, ``disabledMove``, ``armedDelay``/
  ``armedDelayTotal`` [D SF ~1095-1110]; commands ``on[/0|1]``,
  ``delayedon[/0|1]``, ``off``, ``quit``, ``dismv/{0|1}`` [D SF
  1102-1128]. The ``/0|1`` argument is the *movement* flag, verified on
  hardware 2026-09-13 [O]: ``/0`` suppresses movement (armed home),
  ``/1`` leaves it on (armed away) — the inverse of the belief that made
  a 707-test suite ship an inverted alarm. Read path: ``armed`` and
  ``disabledMove`` both set → armed home [O].
* SmokeAlarm (SF 5216-5290): ``level`` 1 pre-alarm, 2 main alarm;
  ``alarmCause`` bitmask 1 smoke, 2 water, 4 temperature, 8 arc fault
  [D SF ~5262-5267]; commands ``mute``, ``confirm``,
  ``servicemode/{seconds}``, ``startDrill`` [D SF ~5278-5289].
* PresenceDetector (SF 4887-4924): states ``active``, ``activeSince``,
  ``locked``, ``infoText``, ``time`` [D]; commands ``{value}``,
  ``time/{s}``, ``presence/{s}``, ``deactivate/{s}`` [D]. **Fiction
  removed** [X fork ``sensor.py:207-212``, F#23]: the fork's
  ``illuminance``/``noise`` sub-sensor states exist only in its synthetic
  fixture — v17 documents neither, so this model has no such property.
* NFC Code Touch (SF 3833-3985): ``historyDate`` and ``codeDate`` are
  **Unix milliseconds** [D SF 3855-3861]; ``history`` replies with JSON
  entries ``{ts (Unix s), output, type 0-13, user, description}`` [D SF
  3897-3945]; commands ``output/{1-6}`` (423 = not permitted),
  ``history``, ``codes`` [D SF 3885-3896]. ``lastuser``/``lastcode``/
  ``lasttag``/``lastid``/``events`` are runtime states observed on real
  readers [O, F#21]; ``lastcode``/``lasttag``/``events`` carry
  credentials and never leave the library (PS-27).
* Tracker (SF 5811-5820): ``entries`` is a pipe-separated string,
  ``\\x14`` marks a new line [D SF 5818-5820] — the fork parsed a JSON
  array instead (F#17, LC-A.10-5).

The tolerant raw-value helpers (:func:`~aioloxone.controls._shared.raw_number`,
:func:`~aioloxone.controls._shared.raw_bool`) live in the private
``controls/_shared.py`` because the file ownership of prompts README §2
gives A.10 exactly three area modules; one decoding rule serves all of
them (see that module for the import-cycle reason).
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, Final

from aioloxone.structure.model import Control

# Submodule import, not the structure package: controls/_shared.py
# explains the parse <-> controls cycle this avoids.
from ._shared import raw_bool, raw_number

if TYPE_CHECKING:
    from .shading import CentralMember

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

# ---------------------------------------------------------------------------
# Alarms
# ---------------------------------------------------------------------------


class AlarmArmMode(StrEnum):
    """Arm direction the user asks for (neutral; HA maps its own modes)."""

    HOME = "home"
    AWAY = "away"


class AlarmMode(StrEnum):
    """Alarm mode as *read* from the streamed states."""

    DISARMED = "disarmed"
    ARMED_HOME = "armed_home"
    ARMED_AWAY = "armed_away"


class AlarmAction(StrEnum):
    """Alarm commands: the arm direction, the no-argument words and the motion switch."""

    ARM = "arm"
    DISARM = "disarm"
    ACKNOWLEDGE = "acknowledge"
    MOTION_ON = "motion_on"
    MOTION_OFF = "motion_off"


def alarm_arm_command(mode: AlarmArmMode | str) -> str:
    """Return the arm command for a direction: ``delayedon/0`` home, ``delayedon/1`` away.

    [O verified 2026-09-13 on the maintainer's Alarm] the ``delayedon/<x>``
    argument is the *movement* flag: ``/0`` suppresses movement (you are
    inside → armed home), ``/1`` leaves it on (house empty → armed away).
    An earlier belief had it inverted and a live check resolved it (fork
    ``alarm_control_panel.py:27-52``, "RESOLVED"); the ``delayedon`` prefix
    itself adds the configured exit delay, ``on`` would arm immediately
    [D SF 1102-1117]. Night/vacation are HOME/AWAY respectively [X fork
    ``alarm_control_panel.py:55-71``] — B.20 maps them here.
    """
    try:
        resolved = mode if isinstance(mode, AlarmArmMode) else AlarmArmMode(mode)
    except ValueError as exc:
        msg = f"{mode!r} is not an arm mode"
        raise ValueError(msg) from exc
    return "delayedon/0" if resolved is AlarmArmMode.HOME else "delayedon/1"


def alarm_disarm_command() -> str:
    """``off`` — disarm from any armed state [D SF ~1120, O 2026-09-13]."""
    return "off"


def alarm_ack_command() -> str:
    """``quit`` — acknowledge (quit) a running alarm [D SF ~1122]."""
    return "quit"


def alarm_command(action: AlarmAction | str, mode: AlarmArmMode | str | None = None) -> str:
    """Build any Alarm command from a neutral action [D SF 1102-1128].

    ``arm`` requires ``mode``; ``motion_on``/``motion_off`` map to
    ``dismv/1``/``dismv/0`` — note the inversion: ``dismv`` *disables*
    movement, so ``dismv/0`` enables it again [D SF 1124-1128].
    """
    try:
        resolved = action if isinstance(action, AlarmAction) else AlarmAction(action)
    except ValueError as exc:
        msg = f"{action!r} is not an alarm action"
        raise ValueError(msg) from exc
    match resolved:
        case AlarmAction.DISARM:
            return alarm_disarm_command()
        case AlarmAction.ACKNOWLEDGE:
            return alarm_ack_command()
        case AlarmAction.MOTION_ON:
            return "dismv/0"
        case AlarmAction.MOTION_OFF:
            return "dismv/1"
    # only AlarmAction.ARM. falls through to here
    if mode is None:
        msg = "arming needs a mode (home or away)"
        raise ValueError(msg)
    return alarm_arm_command(mode)


def alarm_mode_from_states(armed: object, disabled_move: object) -> AlarmMode | None:
    """Read the alarm mode from the ``armed`` and ``disabledMove`` values.

    [O verified 2026-09-13, raw states read back] armed with movement
    disabled is armed *home*; armed with movement enabled is armed *away*;
    not armed is disarmed. An unreadable value gives ``None`` (unknown) —
    a consumer keeps its last known mode (fork ``alarm_control_panel.py``
    read path; the old test suite had encoded the opposite guess).
    """
    armed_flag = raw_bool(armed)
    if armed_flag is None:
        return None
    if not armed_flag:
        return AlarmMode.DISARMED
    movement_disabled = raw_bool(disabled_move)
    if movement_disabled is None:
        return None
    return AlarmMode.ARMED_HOME if movement_disabled else AlarmMode.ARMED_AWAY


def alarm_delay(armed_at: object, next_level_at: object) -> dt.timedelta | None:
    """Exit delay still to run, from ``armedAt`` and ``nextLevelAt`` [D SF ~1063, ~1100].

    Both are Unix timestamps in seconds (0 while unset [D]). The alarm
    flips ``armed`` when ``armedAt`` is reached, so the countdown is
    ``nextLevelAt - armedAt``; ``None`` when either value is unreadable or
    still 0, a negative result when the point has passed. The block also
    streams ``armedDelay``/``armedDelayTotal`` [D SF ~1095-1110] — those
    are the cheaper source when present; this helper exists for structures
    without them. (Live cross-check rides along with LC-A.10-4.)
    """
    armed_seconds = _unix_seconds(armed_at)
    next_seconds = _unix_seconds(next_level_at)
    if armed_seconds is None or next_seconds is None or armed_seconds == 0 or next_seconds == 0:
        return None
    return dt.timedelta(seconds=next_seconds - armed_seconds)


def _unix_seconds(value: object) -> int | None:
    number = raw_number(value)
    return None if number is None else int(number)


def requires_code(*, is_secured: bool) -> bool:
    """Whether an alarm operation needs the visualisation password.

    [D] ``isSecured`` marks a control that demands the user's visualisation
    password (secured command path); an unsecured alarm asks for nothing
    [X fork ``alarm_control_panel.py:101-107``, PC-06]. Which input form
    (text vs numeric keypad) HA shows is the integration's choice — D14
    says ``text`` default, and that stays in B.20.
    """
    return bool(is_secured)


class SmokeCause(StrEnum):
    """Cause of a smoke alarm, decoded from ``alarmCause`` [D SF ~5262-5267]."""

    SMOKE = "smoke"
    WATER = "water"
    TEMPERATURE = "temperature"
    ARC_FAULT = "arc_fault"


_SMOKE_CAUSE_BITS: Final[tuple[tuple[int, SmokeCause], ...]] = (
    (0x01, SmokeCause.SMOKE),
    (0x02, SmokeCause.WATER),
    (0x04, SmokeCause.TEMPERATURE),
    (0x08, SmokeCause.ARC_FAULT),
)


def smoke_causes(bits: object) -> frozenset[SmokeCause]:
    """Decode the ``alarmCause`` bitmask (may combine causes) [D SF ~5262-5267].

    An unreadable value gives the empty set — no cause claimed. Unknown
    high bits are ignored (the document enumerates 1/2/4/8 only; arc fault
    needs Miniserver 9.3 [D]).
    """
    number = raw_number(bits)
    if number is None or number < 0:
        return frozenset()
    value = int(number)
    return frozenset(cause for mask, cause in _SMOKE_CAUSE_BITS if value & mask)


class Alarm(Control):
    """Burglar alarm block (SF v17 1044-1128)."""

    loxone_type: ClassVar[str] = "Alarm"

    @property
    def armed_state_uuid(self) -> str | None:
        """The ``armed`` state uuid [D SF ~1050]."""
        return self.states.get("armed") or None

    @property
    def disabled_move_state_uuid(self) -> str | None:
        """The ``disabledMove`` state uuid [D SF ~1111]."""
        return self.states.get("disabledMove") or None

    def arm(self, mode: AlarmArmMode | str) -> str:
        """Arm command — see :func:`alarm_arm_command` [O 2026-09-13]."""
        return alarm_arm_command(mode)

    def disarm(self) -> str:
        """``off`` — disarm [D SF ~1120]."""
        return alarm_disarm_command()

    def acknowledge(self) -> str:
        """``quit`` — acknowledge the alarm [D SF ~1122]."""
        return alarm_ack_command()

    def motion_command(self, *, enabled: bool) -> str:
        """``dismv/`` — the movement flag: ``dismv/0`` enables motion [D SF 1124-1128]."""
        return "dismv/0" if enabled else "dismv/1"

    @staticmethod
    def mode_from_states(armed: object, disabled_move: object) -> AlarmMode | None:
        """Read the mode — see :func:`alarm_mode_from_states` [O 2026-09-13]."""
        return alarm_mode_from_states(armed, disabled_move)

    @staticmethod
    def delay(armed_at: object, next_level_at: object) -> dt.timedelta | None:
        """Exit delay — see :func:`alarm_delay`."""
        return alarm_delay(armed_at, next_level_at)

    def requires_code(self) -> bool:
        """Whether arming this alarm needs the visualisation password [D ``isSecured``]."""
        return requires_code(is_secured=self.is_secured)


class SmokeAlarm(Control):
    """Fire/water smoke alarm block (SF v17 5216-5290)."""

    loxone_type: ClassVar[str] = "SmokeAlarm"

    @property
    def has_acoustic_alarm(self) -> bool:
        """``details.hasAcousticAlarm`` — a siren is connected [D SF ~5222]."""
        return bool(self.details.get("hasAcousticAlarm"))

    @staticmethod
    def causes(alarm_cause: object) -> frozenset[SmokeCause]:
        """Decode a pushed ``alarmCause`` value — see :func:`smoke_causes`."""
        return smoke_causes(alarm_cause)

    def mute_command(self) -> str:
        """``mute`` — silence the siren [D SF ~5278]."""
        return "mute"

    def confirm_command(self) -> str:
        """``confirm`` — acknowledge the alarm [D SF ~5280]."""
        return "confirm"

    def service_mode_command(self, seconds: int) -> str:
        """``servicemode/{seconds}`` — 1 means infinite (99999) [D SF ~5282-5286]."""
        return f"servicemode/{max(0, seconds)}"

    def drill_command(self) -> str:
        """``startDrill`` — run the test alarm [D SF ~5288]."""
        return "startDrill"


class PresenceDetector(Control):
    """Presence detector (SF v17 4887-4924).

    Fiction removed [X fork ``sensor.py:207-212``, F#23, D-absent v17]:
    the fork offered ``illuminance`` and ``noise`` sub-sensors whose
    states no real Miniserver sends — this class has no such property.
    """

    loxone_type: ClassVar[str] = "PresenceDetector"

    @property
    def active_state_uuid(self) -> str | None:
        """The ``active`` presence state uuid [D SF 4900-4901]."""
        return self.states.get("active") or None

    @property
    def overrun_time_state_uuid(self) -> str | None:
        """The ``time`` (overrun time TH) state uuid [D SF 4906-4907]."""
        return self.states.get("time") or None

    def overrun_time_command(self, seconds: int) -> str:
        """Set the overrun time: ``time/{s}`` [D SF 4914-4915]."""
        return f"time/{max(0, seconds)}"

    def presence_command(self, seconds: int) -> str:
        """``presence/{s}`` — force presence on for a duration [D SF 4916-4918]."""
        return f"presence/{max(0, seconds)}"

    def deactivate_command(self, seconds: int) -> str:
        """``deactivate/{s}`` — keep presence off for a duration [D SF 4919-4920]."""
        return f"deactivate/{max(0, seconds)}"


# ---------------------------------------------------------------------------
# NFC Code Touch
# ---------------------------------------------------------------------------


class NfcHistoryType(StrEnum):
    """``history`` entry ``type`` values [D SF 3909-3929]."""

    CODE = "code"
    CODE_NAMED = "code_named"
    CODE_AMBIGUOUS = "code_ambiguous"
    NFC = "nfc"
    NFC_NAMED = "nfc_named"
    NFC_AMBIGUOUS = "nfc_ambiguous"
    APP = "app"
    DENIED_CODE = "denied_code"
    DENIED_NFC = "denied_nfc"
    DENIED_APP = "denied_app"
    ALLOWED_EXTERNAL = "allowed_external"
    DENIED_EXTERNAL = "denied_external"
    CODE_DISABLED = "code_disabled"
    NFC_DISABLED = "nfc_disabled"


_NFC_TYPE_BY_ID: Final[Mapping[int, NfcHistoryType]] = {
    0: NfcHistoryType.CODE,
    1: NfcHistoryType.CODE_NAMED,
    2: NfcHistoryType.CODE_AMBIGUOUS,
    3: NfcHistoryType.NFC,
    4: NfcHistoryType.NFC_NAMED,
    5: NfcHistoryType.NFC_AMBIGUOUS,
    6: NfcHistoryType.APP,
    7: NfcHistoryType.DENIED_CODE,
    8: NfcHistoryType.DENIED_NFC,
    9: NfcHistoryType.DENIED_APP,
    10: NfcHistoryType.ALLOWED_EXTERNAL,
    11: NfcHistoryType.DENIED_EXTERNAL,
    12: NfcHistoryType.CODE_DISABLED,
    13: NfcHistoryType.NFC_DISABLED,
}

#: Types that record a *denial* rather than a granted access [D SF 3922-3929].
DENIED_NFC_TYPES: Final[frozenset[NfcHistoryType]] = frozenset(
    {
        NfcHistoryType.DENIED_CODE,
        NfcHistoryType.DENIED_NFC,
        NfcHistoryType.DENIED_APP,
        NfcHistoryType.DENIED_EXTERNAL,
        NfcHistoryType.CODE_DISABLED,
        NfcHistoryType.NFC_DISABLED,
    }
)


def unix_timestamp(value: object, *, unit: str = "s") -> dt.datetime | None:
    """Convert a numeric Unix timestamp in ``unit`` (``s``, ``ms``, ``us``) to aware UTC.

    [D SF time bases, R4 §2.13] Loxone mixes Unix seconds and Unix
    milliseconds across controls — this is the single conversion point.
    ``None`` when unreadable, non-finite or out of the platform's range.
    """
    number = raw_number(value)
    if number is None:
        return None
    scale = {"s": 1.0, "ms": 1e-3, "us": 1e-6}.get(unit)
    if scale is None:
        msg = f"unknown timestamp unit {unit!r}"
        raise ValueError(msg)
    try:
        return dt.datetime.fromtimestamp(number * scale, dt.UTC)
    except (OverflowError, OSError, ValueError):
        return None


def nfc_timestamp(ms: object) -> dt.datetime | None:
    """Normalise an NfcCodeTouch ``historyDate``/``codeDate`` value to aware UTC.

    [D SF 3855-3861] both states are Unix timestamps in **milliseconds**
    (0 = none → the epoch instant). [X fork ``sensor.py:652-683``] a
    numeric string is accepted, and a ``YYYY-MM-DD HH:MM:SS``/ISO text is
    still parsed (UTC when it carries no offset) as a defensive fallback
    for the format the fork originally assumed — the raw-format question
    rides on LC-A.10-4 (F#21). Unparseable input gives ``None``.
    """
    if isinstance(ms, bool) or ms is None:
        return None
    if isinstance(ms, str):
        text = ms.strip()
        if not text:
            return None
        if text.lstrip("-").isdigit():
            return unix_timestamp(int(text), unit="ms")
        try:
            parsed = dt.datetime.fromisoformat(text.replace(" ", "T"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.UTC)
        return parsed.astimezone(dt.UTC)
    return unix_timestamp(ms, unit="ms")


@dataclass(frozen=True, slots=True, kw_only=True)
class NfcAccessEvent:
    """One access event of an NfcCodeTouch ``history`` entry [D SF 3897-3945].

    Carries *who* (``user``, a display name, not a credential), *which*
    output, *how* (``type``) and *when* (``ts``, aware UTC — history ``ts``
    is Unix *seconds* [D SF 3900-3901]). It deliberately carries **no**
    code, tag id or ``description``: Loxone lets an installer name a code
    or action after the code itself, so the description can echo a
    credential (PS-27, F#21) — dropping it is the safe rule.
    """

    user: str | None
    output: int
    type: NfcHistoryType | None
    ts: dt.datetime | None

    @property
    def allowed(self) -> bool:
        """Whether the entry records a granted access (denied types → ``False``)."""
        return self.type is not None and self.type not in DENIED_NFC_TYPES


def nfc_access_events(history_json: object) -> tuple[NfcAccessEvent, ...]:
    """Parse a ``history`` reply (JSON text or loaded list) into access events.

    Tolerant like the parser policy: non-object entries and unreadable
    fields are skipped or defaulted (``output`` 0, ``ts``/``type``
    ``None``), a wholly unusable payload gives the empty tuple. Unknown
    type ids (newer firmware) keep ``type=None`` rather than guessing.
    """
    payload = history_json
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            return ()
    if not isinstance(payload, list):
        return ()
    events: list[NfcAccessEvent] = []
    for entry in payload:
        if not isinstance(entry, Mapping):
            continue
        type_id = raw_number(entry.get("type"))
        known = None if type_id is None else _NFC_TYPE_BY_ID.get(int(type_id))
        output = raw_number(entry.get("output"))
        user = entry.get("user")
        events.append(
            NfcAccessEvent(
                user=user if isinstance(user, str) and user else None,
                output=0 if output is None else int(output),
                type=known,
                ts=unix_timestamp(entry.get("ts"), unit="s"),
            )
        )
    return tuple(events)


#: Access outputs of an NFC Code Touch are q1-q6 [D SF 3886].
_MAX_NFC_OUTPUT: Final = 6


class NfcCodeTouch(Control):
    """NFC Code Touch reader (SF v17 3833-3985; runtime states [O F#21]).

    The credential states (``lastcode``, ``lasttag``, ``events`` — see
    :data:`CREDENTIAL_STATES`) are resolved into
    ``Structure.index.credential_state_uuids`` by A.8's rule; nothing here
    ever exposes their values.
    """

    loxone_type: ClassVar[str] = "NfcCodeTouch"

    @property
    def auth_trigger_state_uuid(self) -> str | None:
        """The state that marks a new authentication: ``historyDate``, fork fallback ``codeDate``.

        [D SF 3855-3861] ``historyDate`` updates on the latest history
        entry (an access) while ``codeDate`` updates when a *code is
        edited* — the fork fired on ``codeDate`` until 1.0 and missed the
        distinction (``sensor.py:713-726``). Which one reliably marks one
        authentication per access is unverified: LC-A.10-4 (F#21).
        """
        return self.states.get("historyDate") or self.states.get("codeDate") or None

    @property
    def last_user_state_uuid(self) -> str | None:
        """The ``lastuser`` state uuid (a display name, not a credential) [O F#21]."""
        return self.states.get("lastuser") or None

    @staticmethod
    def timestamp(value: object) -> dt.datetime | None:
        """``historyDate``/``codeDate`` value to aware UTC — see :func:`nfc_timestamp`."""
        return nfc_timestamp(value)

    @staticmethod
    def access_events(history_json: object) -> tuple[NfcAccessEvent, ...]:
        """``history`` reply to events — see :func:`nfc_access_events`."""
        return nfc_access_events(history_json)

    def output_command(self, output: int) -> str:
        """``output/{1-6}`` — pulse one access output [D SF 3885-3889].

        A reply of LL ``Code 423`` means the user is not permitted right
        now [D SF 3889-3891]; the *command* is correct either way
        (``Code 200`` proves nothing — AGENTS.md rule 7).
        """
        if not 1 <= output <= _MAX_NFC_OUTPUT:
            msg = f"output must be 1-6, got {output}"
            raise ValueError(msg)
        return f"output/{output}"

    def history_command(self) -> str:
        """``history`` — fetch the JSON access history [D SF 3893]."""
        return "history"

    def codes_command(self) -> str:
        """``codes`` — fetch the configured codes [D SF 3895] (values stay on the wire)."""
        return "codes"

    def start_learn_command(self) -> str:
        """``nfc/startlearn`` — open the NFC learn window [D SF ~3984]."""
        return "nfc/startlearn"

    def stop_learn_command(self) -> str:
        """``nfc/stoplearn`` — close the NFC learn window [D SF ~3985]."""
        return "nfc/stoplearn"


# ---------------------------------------------------------------------------
# Tracker
# ---------------------------------------------------------------------------


def tracker_entries(raw: object) -> tuple[str, ...] | None:
    r"""Split a Tracker ``entries`` value into its entries, or ``None`` when unusable.

    [D SF 5818-5820] entries are separated by ``|`` and the hex character
    ``\\x14`` marks a new line (multi-line names). ``None`` — missing or
    unusable payload — lets the caller keep its last known list [X fork
    ``sensor.py:1537-1559`` policy]. The fork instead parsed a JSON array
    (F#17): the JSON shape is accepted too (a real Tracker's list-valued
    ``states.entries`` arrives as a JSON string [X fork fixtures]), any
    other payload stays ``None``. Which shape firmware 17 really streams
    is LC-A.10-5 (fork F#17).
    """
    value: object = raw
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return ()
        if text.startswith("["):
            return _tracker_json_entries(text)
        return tuple(entry for part in text.split("|") if (entry := part.replace("\x14", "\n")))
    if isinstance(value, list | tuple):
        return tuple(str(item) for item in value if isinstance(item, str | int | float) and not isinstance(item, bool))
    return None


def _tracker_json_entries(text: str) -> tuple[str, ...] | None:
    try:
        loaded = json.loads(text)
    except ValueError:
        return None
    if not isinstance(loaded, list):
        return None
    return tuple(str(item) for item in loaded if isinstance(item, str | int | float) and not isinstance(item, bool))


class Tracker(Control):
    """Tracker block (SF v17 5811-5820), e.g. an Alarm's sensor list.

    ``entries`` may be a *list-valued* state: those stay in ``raw`` (the
    frozen model types string states only [O A.8]) while their uuid is
    still in ``Structure.index.all_uuids``.
    """

    loxone_type: ClassVar[str] = "Tracker"

    @property
    def entries_state_uuid(self) -> str | None:
        """The ``entries`` state uuid when the state carries a uuid string [D SF 5816]."""
        return self.states.get("entries") or None

    @staticmethod
    def entries(raw: object) -> tuple[str, ...] | None:
        """Split a pushed ``entries`` value — see :func:`tracker_entries`."""
        return tracker_entries(raw)


# ---------------------------------------------------------------------------
# Central alarm + credentials
# ---------------------------------------------------------------------------


class CentralAlarm(Control):
    """Central Alarm (model only).

    ``on``/``off``/``quit``/``delayedon`` via ``selectedcontrols``
    [D SF 1758-1759]. :attr:`members` reuses the central-object member
    parsing of ``shading.central_members`` (imported lazily: a module-level
    import between area modules would re-open the parse <-> controls cycle
    described in ``_shared.py``).
    """

    loxone_type: ClassVar[str] = "CentralAlarm"

    @property
    def members(self) -> tuple[CentralMember, ...]:
        """The member controls with their ``selectedcontrols`` ids [D SF 1748-1751]."""
        from .shading import central_members  # noqa: PLC0415 - cycle rule, see _shared.py

        return central_members(self.details)


#: State names per control type whose *values* are credentials and must be
#: redacted (PS-27). A.8's ``structure.index.CREDENTIAL_STATE_RULES`` is a
#: pinned *subset* of this data (a test pins the two together), not a copy:
#: every name the index rule carries is enforced through the structure
#: path, but a name listed only here — ``lastid`` (the raw tag id),
#: defensive extra [O fork: it identifies a held tag; the fork only ever
#: redacted ``lastcode``/``lasttag``/``events``] — is enforced solely for
#: consumers that read this mapping. Follow-up: fold ``lastid`` into the
#: index rule (A.8's file).
CREDENTIAL_STATES: Mapping[str, frozenset[str]] = {
    "NfcCodeTouch": frozenset({"lastcode", "lasttag", "events", "lastid"}),
}


TYPES: tuple[type[Control], ...] = (
    Alarm,
    SmokeAlarm,
    PresenceDetector,
    NfcCodeTouch,
    Tracker,
    CentralAlarm,
)
