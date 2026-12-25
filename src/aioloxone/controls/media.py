"""The AudioZoneV2 control family: Music Server Zone Gen. 2.

Behaviour source: ``docs/spec/controls/audio.md`` with the shared conventions of
``docs/spec/controls/README.md``.  Wire facts are the Loxone *Structure File* v17
§Music Server Zone Gen. 2 (1528-1675).  The first-generation zone type is out of
scope: only the documented Gen. 2 surface is modelled, and the Audioserver's own API
is a separate listener, not a control family [D].

**Fiction this family must not re-add** [D absence, §Music Server Zone Gen. 2 command
list 1649-1675; the §5.3 negative pins]: commands ``on``, ``off``, ``mute``,
``mute/1``, ``source``, ``source/{n}`` and states ``active``, ``mute``, ``source``,
``sourceList``, ``favouriteList``, ``metadata``.  Power is *read* (``power`` state) and
changes as a side effect — ``play`` turns the client on if needed [D 1662-1663] — so
there is no power write; "stop" is ``pause``; the source cannot be listed or set from
the Miniserver; track metadata never arrives on the Miniserver push stream [D + O].  A
consumer that asks for one of those words is refused with ``no_such_command``
(:func:`command_action`), never silently mapped [vector ``ctl-au-008``].
"""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass
from enum import IntEnum
from typing import TYPE_CHECKING, ClassVar, Final

from aioloxone._reading import as_number
from aioloxone.contract import Command
from aioloxone.controls._shared import _spellable, format_wire_number, number_argument, whole_number_argument
from aioloxone.errors import ErrorReason, LoxoneArgumentError
from aioloxone.structure.model import Control

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    # additions this rebuild adds on top of the snapshot, both named by the spec:
    "COMMAND_WORDS",
    "PAUSE",
    "PLAY",
    "RESET_BLUETOOTH_PAIRINGS",
    "TYPES",
    "AudioZoneV2",
    "PlayState",
    "ZoneAvailability",
    "accepts_absolute_volume",
    "bluetooth_command",
    "command_action",
    "favourite_command",
    "next_command",
    "presence_command",
    "previous_command",
    "tts_command",
    "volume_command",
    "volume_step_command",
]

#: Transport word that starts playback — it also turns the client on if needed
#: [D §Music Server Zone Gen. 2 1662-1663].
PLAY: Final[str] = "play"

#: Transport word that pauses playback.  The document spells it ``Pause``; command
#: words are case-insensitive on the wire and the shipped word is lower-case
#: [D 1664 + O, the ``loxone-protocol`` case rule].
PAUSE: Final[str] = "pause"

#: Transport word wiping the bluetooth pairings of a zone (V15.0+).  Destructive:
#: UI confirmation is the consumer's job [S; D 1670-1672].
RESET_BLUETOOTH_PAIRINGS: Final[str] = "resetbluetoothpairings"

_VOL_UP: Final[str] = "volUp"
_VOL_DOWN: Final[str] = "volDown"
_PREV: Final[str] = "prev"
_NEXT: Final[str] = "next"

#: Volume mode bits of ``details.volumeModes`` ("bitmask of all used Volumemodes"),
#: one bit per documented mode value [D §Music Server Zone Gen. 2 1561-1568].  The
#: document lists the values 0/1/2 under a bitmask without spelling out the mapping,
#: so the one-bit-per-mode reading is [I] and these three constants are its flip
#: point: **LC-A.12-4**.
MODE_AUDIOSERVER: Final[int] = 1 << 0
MODE_EXTERNAL_ABSOLUTE: Final[int] = 1 << 1
MODE_EXTERNAL_PULSES: Final[int] = 1 << 2

#: Presence permission bits of ``details.presence`` (V15.3+): "Presence on the
#: control is allowed when both bits are active" — bit 0 the DisP input, bit 1 the
#: app setting [D 1595-1601].  The bit order is [I], **LC-A.12-4**.
_PRESENCE_DISP_INPUT: Final[int] = 1 << 0
_PRESENCE_APP_SETTING: Final[int] = 1 << 1
_PRESENCE_REQUIRED: Final[int] = _PRESENCE_DISP_INPUT | _PRESENCE_APP_SETTING

#: Documented connection values [D 1602-1621].
_SERVER_ONLINE: Final[int] = 2
_CLIENT_ONLINE: Final[int] = 2
_SERVER_UNKNOWN: Final[int] = -1
_CLIENT_UNREACHABLE: Final[int] = -2
_REBOOTING: Final[int] = -5
_CLIENT_UPDATING: Final[int] = -4

#: Domain of the ``volume/{v}`` argument — a continuous scale, so it clamps
#: [README §Arguments out of range; D §Music Server Zone Gen. 2 1652].
_VOLUME_MIN: Final[float] = 0.0
_VOLUME_MAX: Final[float] = 100.0

#: The lowest favourite id a zone command names. The protocol names the
#: ``playZoneFav/{id}`` command and leaves the starting id unspecified
#: [D §Music Server Zone Gen. 2 1657], so no id that could exist is refused:
#: 0 is accepted and the Miniserver answers for an id the project does not
#: have [owner decision 2026-12-07; the integration's §5 sends 0 too]. The
#: list itself is project data, so the id is only checked for shape and this
#: floor.
_FAVOURITE_MIN: Final[int] = 0

#: Number formatting lives in one place for the layer:
#: :func:`aioloxone.controls._shared.format_wire_number` (README §Numbers on
#: the wire, flip point **LC-R.2c-2**).


def _whole_number(value: object, default: int) -> int:
    """Read a value as an integral number, falling back to ``default``.

    A plain ``int`` is taken as it stands, so a large mask keeps its low bits,
    and a fractional reading is truncated rather than rejected — this is the
    argument-shaping reader, not a code decoder [README §Value reading].
    """
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    number = as_number(value)
    return default if number is None else int(number)


class PlayState(IntEnum):
    """The ``playState`` table of a zone [D §Music Server Zone Gen. 2 1610-1614]."""

    UNKNOWN = -1
    STOPPED = 0
    PAUSED = 1
    PLAYING = 2

    @classmethod
    def from_value(cls, value: object) -> PlayState:
        """Return the play state a pushed value means.

        0 is *stopped*, a streamed fact — not "no state" — and anything
        unrecognised, a boolean included (a boolean is not a number
        [README §Value reading rule 2]), decodes as *unknown*, never as stopped and
        never as a crash [D 1610-1614; vector ``ctl-au-003``].
        """
        number = as_number(value)
        if number is None or number != int(number):
            return cls.UNKNOWN  # a fractional or unreadable value names no state [S]
        try:
            return cls(int(number))
        except ValueError:
            return cls.UNKNOWN


@dataclass(frozen=True, slots=True, kw_only=True)
class ZoneAvailability:
    """The two connection states of a zone, read together.

    ``available`` means **both** ``serverState == 2`` and ``clientState == 2``
    [D §Music Server Zone Gen. 2 1602-1621].  Whether the Loxone app accepts
    playback with only one of them online is undocumented [I — **LC-A.12-4**], and
    :attr:`available` is the single property that flips.
    """

    client_state: int
    server_state: int

    @property
    def server_online(self) -> bool:
        """Return whether the Music Server itself reports online."""
        return self.server_state == _SERVER_ONLINE

    @property
    def client_online(self) -> bool:
        """Return whether the zone's client reports online."""
        return self.client_state == _CLIENT_ONLINE

    @property
    def server_rebooting(self) -> bool:
        """Return whether the server reports the waiting state *rebooting*."""
        return self.server_state == _REBOOTING

    @property
    def client_rebooting(self) -> bool:
        """Return whether the client reports the waiting state *rebooting*."""
        return self.client_state == _REBOOTING

    @property
    def client_updating(self) -> bool:
        """Return whether the client reports the waiting state *updating*."""
        return self.client_state == _CLIENT_UPDATING

    @property
    def available(self) -> bool:
        """Return whether both sides are online — the documented availability pair."""
        return self.server_online and self.client_online


def _connection_state(value: object, *, unknown: int) -> int:
    """Read one pushed connection state, keeping the negatives as facts.

    A missing or non-numeric value decodes to ``unknown`` — ``-1`` for the server and
    the offline-most ``-2`` for the client — so a stream gap never crashes a consumer
    [S; vector ``ctl-au-006``].
    """
    return _whole_number(value, unknown)


class AudioZoneV2(Control):
    """A Music Server Zone Gen. 2 control [D §Music Server Zone Gen. 2]."""

    loxone_type: ClassVar[str] = "AudioZoneV2"

    @property
    def server_uuid(self) -> str | None:
        """Return the uuid of the Music Server this zone belongs to [D 1532]."""
        server = self.details.get("server")
        return server if isinstance(server, str) and server else None

    @property
    def player_id(self) -> int | None:
        """Return the zone id inside its server; **id 0 is legitimate** [D 1533-1534]."""
        raw = as_number(self.details.get("playerid"))
        return None if raw is None else int(raw)

    @property
    def volume_modes(self) -> int:
        """Return the ``details.volumeModes`` bitmask; a mask of 0 means no bit seen."""
        return _whole_number(self.details.get("volumeModes"), 0)

    @property
    def presence_allowed(self) -> bool:
        """Return whether this zone may run the presence feature.

        "Presence on the control is allowed when both bits are active" — one bit
        alone is *denied*, so a consumer must not offer ``presence/on`` then
        [D §Music Server Zone Gen. 2 1595-1601; vector ``ctl-au-004``].
        """
        mask = _whole_number(self.details.get("presence"), 0)
        return (mask & _PRESENCE_REQUIRED) == _PRESENCE_REQUIRED

    def availability(self, client_state: object, server_state: object) -> ZoneAvailability:
        """Return the typed view of the two pushed connection states."""
        return ZoneAvailability(
            client_state=_connection_state(client_state, unknown=_CLIENT_UNREACHABLE),
            server_state=_connection_state(server_state, unknown=_SERVER_UNKNOWN),
        )

    def play(self) -> Command:
        """Return the command starting playback (turning the client on if needed)."""
        return Command(uuid=self.uuid_action, action=command_action("play"))

    def pause(self) -> Command:
        """Return the command pausing playback — "stop" on this family is pause."""
        return Command(uuid=self.uuid_action, action=command_action("pause"))

    def previous(self) -> Command:
        """Return the command skipping to the previous track."""
        return Command(uuid=self.uuid_action, action=previous_command())

    def next_track(self) -> Command:
        """Return the command skipping to the next track."""
        return Command(uuid=self.uuid_action, action=next_command())

    def set_volume(self, value: float) -> Command:
        """Return the absolute volume command, clamped into the documented domain.

        A zone driven by external up/down pulses does not take this word — check
        :func:`accepts_absolute_volume` first, the fault the document's mode-2
        sentence exists to prevent [D 1563-1567].
        """
        return Command(uuid=self.uuid_action, action=volume_command(value))

    def step_volume(self, *, up: bool = True) -> Command:
        """Return the volume step command this zone always accepts."""
        return Command(uuid=self.uuid_action, action=volume_step_command(up=up, volume_modes=self.volume_modes))

    def speak(self, text: str, volume: float | None = None) -> Command:
        """Return the text-to-speech command for ``text`` at an optional volume."""
        return Command(uuid=self.uuid_action, action=tts_command(text, volume))

    def play_favourite(self, favourite_id: int) -> Command:
        """Return the zone-favourite command; the list itself is project data [D 1657]."""
        return Command(uuid=self.uuid_action, action=favourite_command(favourite_id))

    def bluetooth(self, *, enabled: bool) -> Command:
        """Return the bluetooth on/off command (V15.0+).

        The ``bluetooth`` *parameter* is controlled by logic in some projects, and
        the command errors then — read the ``bluetooth`` state before sending
        [D 1646-1648, 1665-1669].
        """
        return Command(uuid=self.uuid_action, action=bluetooth_command(enabled=enabled))

    def presence(self, *, enabled: bool) -> Command:
        """Return the presence enable/disable command; check :attr:`presence_allowed`."""
        return Command(uuid=self.uuid_action, action=presence_command(enabled=enabled))

    def reset_bluetooth_pairings(self) -> Command:
        """Return the command wiping this zone's bluetooth pairings (V15.0+)."""
        return Command(uuid=self.uuid_action, action=command_action("reset_bluetooth_pairings"))


#: The command words of this family that carry no argument, keyed by the name a
#: consumer asks for.  Words this family does **not** model are absent by design —
#: ``on``, ``off``, ``mute``, ``source`` [D absence, §Music Server Zone Gen. 2
#: 1649-1675; audio.md §Fiction].
COMMAND_WORDS: Final[Mapping[str, str]] = {
    "play": PLAY,
    "pause": PAUSE,
    "previous": _PREV,
    "next": _NEXT,
    "reset_bluetooth_pairings": RESET_BLUETOOTH_PAIRINGS,
}


def command_action(name: str) -> str:
    """Return the action segment for one of this family's no-argument words.

    A word the family does not model refuses with ``no_such_command``: an unknown
    command still answers ``Code 200`` with ``"0"``, so a consumer that "worked"
    against ``mute`` was talking to nothing [O, contract; vector ``ctl-au-008``].
    """
    word = COMMAND_WORDS.get(name)
    if word is None:
        # The message never spells the refused value: ``repr()`` of an int
        # past the interpreter's digit limit raises a bare ``ValueError``,
        # so the refusal text names it by sign and digit count instead
        # (review L.5g Major 1, README §Arguments out of range).
        msg = f"AudioZoneV2 has no command named {_spellable(name)}"
        raise LoxoneArgumentError(msg, reason=ErrorReason.NO_SUCH_COMMAND)
    return word


def accepts_absolute_volume(volume_modes: int) -> bool:
    """Return whether ``volume/{v}`` may be sent to a zone with these volume modes.

    For a zone whose used volume mode is *External up/down pulses* the document is
    normative: "volup/voldown commands are to be sent instead of absolute values or
    volume step changes" [D §Music Server Zone Gen. 2 1563-1567].  So a mask with
    the pulses bit needs the External-Absolute bit as well; a mask without the
    pulses bit — including 0, which means *no bit observed*, not "pulses" — accepts
    absolute values [vector ``ctl-au-005``; I, **LC-A.12-4** for the bit reading].
    """
    mask = _whole_number(volume_modes, 0)
    if mask & MODE_EXTERNAL_PULSES:
        return bool(mask & MODE_EXTERNAL_ABSOLUTE)
    return True


def volume_command(value: float) -> str:
    """Return the ``volume/{v}`` action segment, clamped to 0-100.

    The volume argument is a continuous scale, so it clamps before formatting and an
    explicit 0 survives as 0 [README §Arguments out of range; D 1652].  A value
    that is not a real number — ``nan``, an infinity, a boolean — is refused by
    the shared argument check: clamping cannot place it inside the domain, and a
    builder must not put ``volume/nan`` on the wire for nobody [finding L-M13].
    Sending this word to a pulse-only zone is the fault
    :func:`accepts_absolute_volume` exists to prevent.
    """
    clamped = number_argument(value, minimum=_VOLUME_MIN, maximum=_VOLUME_MAX)
    return f"volume/{format_wire_number(clamped)}"


def volume_step_command(*, up: bool, volume_modes: int) -> str:
    """Return ``volUp`` or ``volDown`` — the fallback every zone accepts.

    The step words are documented unconditionally, so *which* word to send does not
    depend on the volume-mode mask today [D §Music Server Zone Gen. 2 1650-1652]; the
    mask decides only whether the absolute word may be sent at all, which is
    :func:`accepts_absolute_volume`'s job.  The argument stays in the signature
    because that is where a hardware answer to **LC-A.12-4** would make the word
    choice mask-aware.
    """
    del volume_modes  # documented above: the mask cannot change this word today
    return _VOL_UP if up else _VOL_DOWN


def tts_command(text: str, volume: float | None = None) -> str:
    """Return the ``tts/{text}[/{volume}]`` action segment, escaped for the wire.

    The text is a URL path segment, so every character outside the RFC 3986
    unreserved set is percent-encoded (UTF-8, space becomes ``%20``) — a ``/`` inside
    the text must not split the path [D §Music Server Zone Gen. 2 1653-1656;
    vectors ``ctl-au-001``/``ctl-au-002``].  This is the **final** escaped segment:
    nothing downstream re-escapes it [README §Command construction].  It differs from
    the TextInput escaper on purpose — each has its own rule and its own live check
    (**LC-A.12-4** here, **LC-A.9-5** there).  Whether the firmware accepts exactly
    this encoding is the open half of **LC-A.12-4**; :func:`urllib.parse.quote` is the flip point.
    The volume rides the zone's own continuous 0-100 volume scale: it clamps and
    a non-number refuses, through the same shared check as ``volume/{v}``
    [audio.md §Range classes; finding L-M13 — it used to spell ``nan``].
    """
    escaped = urllib.parse.quote(text, safe="", encoding="utf-8", errors="strict")
    if volume is None:
        return f"tts/{escaped}"
    level = number_argument(volume, minimum=_VOLUME_MIN, maximum=_VOLUME_MAX)
    return f"tts/{escaped}/{format_wire_number(level)}"


def favourite_command(favourite_id: int) -> str:
    """Return the ``playZoneFav/{id}`` action segment.

    The favourite list is project data with no state to validate against, so
    which ids exist stays the caller's business [D §Music Server Zone Gen. 2
    1657].  The *shape* is not: a favourite id is a non-negative whole number, and
    a boolean, a fraction, ``nan``, an infinity and anything that is not a
    number refuse with ``argument_out_of_range`` through the shared whole-number
    gate — ``playZoneFav/nan`` and ``playZoneFav/0.5`` used to reach the wire
    (findings L-M13 and P.11b-3; README §Arguments out of range).  Id 0 is
    accepted: the document leaves the starting id unspecified, so refusing it
    could refuse a real favourite [owner decision 2026-12-07].
    """
    identifier = whole_number_argument(favourite_id, minimum=_FAVOURITE_MIN)
    return f"playZoneFav/{identifier}"


def bluetooth_command(*, enabled: bool) -> str:
    """Return the ``bluetooth/1`` / ``bluetooth/0`` action segment (V15.0+)."""
    return f"bluetooth/{1 if enabled else 0}"


def presence_command(*, enabled: bool) -> str:
    """Return the ``presence/on`` / ``presence/off`` action segment [D 1673-1674]."""
    return "presence/on" if enabled else "presence/off"


def previous_command() -> str:
    """Return the previous-track action segment; the zone method is ``previous()``."""
    return _PREV


def next_command() -> str:
    """Return the next-track action segment; the zone method is ``next_track()``."""
    return _NEXT


#: Control classes this module registers in the area registry [README §Registration].
TYPES: tuple[type[Control], ...] = (AudioZoneV2,)
