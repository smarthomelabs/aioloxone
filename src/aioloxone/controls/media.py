"""Audio zone controls (``AudioZoneV2``): the Music Server Zone Gen. 2.

Filled by work package A.12 (prompts README §2 file ownership). The state and
command sets below are the ones *Structure File* v17 documents for
``AudioZoneV2`` [D]. The fork's ``on``/``off``/``mute``/``source`` commands and
``active``/``mute``/``source``/``sourceList``/``favouriteList``/``metadata``
states are fiction — real Miniservers send neither, and track metadata lives in
the separate Audioserver API (A.14), not on the Miniserver [D; R4 §1 item 6;
fork LIVE-CHECKS #5-#7, #14]. None of them is ported. Builders return the Loxone
action *word* (``str``) for ``aioloxone.contract.Command(uuid, action)``; the
:class:`AudioZoneV2` methods wrap them with the control's ``uuid_action``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import ClassVar, Final

from aioloxone.contract import Command
from aioloxone.structure.model import Control

__all__ = [
    "PAUSE",
    "PLAY",
    "RESET_BLUETOOTH_PAIRINGS",
    "TYPES",
    "AudioZoneV2",
    "PlayState",
    "ZoneAvailability",
    "accepts_absolute_volume",
    "bluetooth_command",
    "favourite_command",
    "next_command",
    "presence_command",
    "previous_command",
    "tts_command",
    "volume_command",
    "volume_step_command",
]

#: [D] SF AudioZoneV2 commands. The document spells pause ``Pause``;
#: command words are case-insensitive [O], and the WP-A.12 contract uses
#: the lower-case word.
PLAY: Final = "play"  # turns the client on if needed [D]
PAUSE: Final = "pause"
PREVIOUS: Final = "prev"  # previous track [D]
NEXT: Final = "next"  # next track [D]
RESET_BLUETOOTH_PAIRINGS: Final = "resetbluetoothpairings"  # [D since V15.0]


_STATE_ONLINE: Final = 2
_STATE_REBOOTING: Final = -5
_STATE_UPDATING: Final = -4
_PRESENCE_BITS_REQUIRED: Final = 0b011


class PlayState(IntEnum):
    """``playState`` of an AudioZoneV2 [D: -1 unknown, 0 stopped, 1 paused, 2 playing]."""

    UNKNOWN = -1
    STOPPED = 0
    PAUSED = 1
    PLAYING = 2

    @classmethod
    def from_value(cls, value: object) -> PlayState:
        """Decode a pushed state value; anything unrecognised is :attr:`UNKNOWN`.

        Never a crash — the server may add values [D, ported fallback policy
        from fork ``media_player.py:55``].
        """
        if isinstance(value, bool):
            return cls.UNKNOWN
        if isinstance(value, int):
            try:
                return cls(value)
            except ValueError:
                return cls.UNKNOWN
        return cls.UNKNOWN


@dataclass(frozen=True, slots=True, kw_only=True)
class ZoneAvailability:
    """The two connection states of an AudioZoneV2 [D].

    ``server_state`` (``serverState``): -5 server rebooting, -2 not reachable, -1 unknown, 0 offline, 1 initializing,
    2 online. ``client_state`` (``clientState``): -5 rebooting, -4 updating, -2 not reachable, 0 offline, 1
    initializing, 2 online.
    """

    client_state: int
    server_state: int

    @property
    def server_online(self) -> bool:
        """``serverState == 2`` [D]."""
        return self.server_state == _STATE_ONLINE

    @property
    def client_online(self) -> bool:
        """``clientState == 2`` [D]."""
        return self.client_state == _STATE_ONLINE

    @property
    def server_rebooting(self) -> bool:
        """``serverState == -5`` [D]."""
        return self.server_state == _STATE_REBOOTING

    @property
    def client_rebooting(self) -> bool:
        """``clientState == -5`` [D]."""
        return self.client_state == _STATE_REBOOTING

    @property
    def client_updating(self) -> bool:
        """``clientState == -4`` [D]."""
        return self.client_state == _STATE_UPDATING

    @property
    def available(self) -> bool:
        """Both states online.

        Which single state the app needs before it accepts playback is not documented: [I], LC-A.12-4.
        """
        return self.server_online and self.client_online


VOLUME_MODE_AUDIO: Final = 1 << 0
""" [D] ``details.volumeModes`` mode 0 "Audioserver" — read as bit 0 [I, LC-A.12-4: the document lists the modes as
values 0/1/2 under a bitmask].
"""

VOLUME_MODE_EXTERNAL_ABSOLUTE: Final = 1 << 1
"""[D] mode 1 "External Absolute Value" — read as bit 1 [I, LC-A.12-4]."""

VOLUME_MODE_EXTERNAL_PULSES: Final = 1 << 2
"""[D] mode 2 "External up/down pulses" — read as bit 2 [I, LC-A.12-4]."""


def volume_command(value: float) -> str:
    """``volume/{value}`` — absolute volume [D]."""
    return f"volume/{value}"


def volume_step_command(*, up: bool, volume_modes: int) -> str:
    """Return the ``volUp``/``volDown`` step command [D].

    ``volume_modes`` is ``details.volumeModes`` [D]. The document attaches the sentence "volup/voldown commands are
    to be sent instead of absolute values or volume step changes" to the External-up/down-pulses mode; both step words
    themselves are documented unconditionally, so the action does not depend on the mask today — the parameter is the
    one line to change when hardware disagrees [I, LC-A.12-4].
    """
    del volume_modes  # carried for the LC-A.12-4 flip point, see above
    return "volUp" if up else "volDown"


def accepts_absolute_volume(volume_modes: int) -> bool:
    """Whether ``volume/{v}`` is the right control for such a zone.

    A zone whose only used mode is External up/down pulses must be driven with ``volUp``/``volDown`` instead of
    absolute values [D, attached to mode 2; the bit reading is [I], LC-A.12-4]. A mask of 0 (or any other combination)
    keeps absolute volume [I].
    """
    if volume_modes & VOLUME_MODE_EXTERNAL_PULSES:
        return bool(volume_modes & VOLUME_MODE_EXTERNAL_ABSOLUTE)
    return True


def tts_command(text: str, volume: float | None = None) -> str:
    """``tts/{text}/{volume}`` with the volume segment optional [D].

    Encoding rule [I, LC-A.12-4]: the text becomes a URL path segment, so every character outside the RFC 3986
    unreserved set is percent-encoded (UTF-8, spaces to ``%20``); the ``/`` inside the text must not split the path.
    The Miniserver's accepted encoding is unverified on hardware — this one call is the flip point.
    """
    from urllib.parse import quote  # noqa: PLC0415 - encoding lives in exactly this helper

    encoded = quote(text, safe="", encoding="utf-8", errors="replace")
    if volume is None:
        return f"tts/{encoded}"
    return f"tts/{encoded}/{volume}"


def favourite_command(favourite_id: int) -> str:
    """``playZoneFav/{id}`` — play a zone favourite [D]."""
    return f"playZoneFav/{favourite_id}"


def bluetooth_command(*, enabled: bool) -> str:
    """Return ``bluetooth/1`` or ``bluetooth/0`` [D since V15.0].

    Errors when the parameter is driven by logic — check the ``bluetooth``
    state first.
    """
    return "bluetooth/1" if enabled else "bluetooth/0"


def presence_command(*, enabled: bool) -> str:
    """``presence/on`` / ``presence/off`` [D]."""
    return "presence/on" if enabled else "presence/off"


def previous_command() -> str:
    """``prev`` — previous track [D]."""
    return PREVIOUS


def next_command() -> str:
    """``next`` — next track [D]."""
    return NEXT


class AudioZoneV2(Control):
    """``AudioZoneV2`` (Music Server Zone Gen. 2) [D].

    States (``states`` mapping): ``serverState``, ``playState``, ``clientState``, ``power``, ``volumeStep``,
    ``defaultVolume``, ``volume``, ``alarmVolume``, ``bellVolume``, ``buzzerVolume``, ``ttsVolume``, ``maxVolume``
    (V16.1), ``presenceFrom``, ``presenceTo``, ``isLocked``, ``bluetooth`` (V15.0).
    """

    loxone_type: ClassVar[str] = "AudioZoneV2"

    @property
    def server_uuid(self) -> str | None:
        """``details.server``: the Music Server this zone belongs to [D]."""
        raw = self.details.get("server")
        return raw if isinstance(raw, str) else None

    @property
    def player_id(self) -> int | None:
        """``details.playerid``: the zone id within the Music Server [D]."""
        raw = self.details.get("playerid")
        return raw if isinstance(raw, int) and not isinstance(raw, bool) else None

    @property
    def volume_modes(self) -> int:
        """``details.volumeModes`` bitmask, 0 when absent [D since 12.2]."""
        raw = self.details.get("volumeModes")
        return raw if isinstance(raw, int) and not isinstance(raw, bool) else 0

    @property
    def presence_allowed(self) -> bool:
        """``details.presence``: allowed when the DisP-input bit *and* the App-Setting bit are set [D since V15.3].

        The bit order (0 = DisP, 1 = App) is the documented order read as
        bits — [I], LC-A.12-4.
        """
        raw = self.details.get("presence")
        if not isinstance(raw, int) or isinstance(raw, bool):
            return False
        return (raw & _PRESENCE_BITS_REQUIRED) == _PRESENCE_BITS_REQUIRED

    def availability(
        self,
        client_state: object,
        server_state: object,
    ) -> ZoneAvailability:
        """Combine the two pushed connection-state values [D].

        A missing (``None``) or non-numeric value decodes as *unknown* (``-1`` for the server state, the offline-most
        value for the client): never crash on a gap in the stream [policy].
        """
        client = client_state if isinstance(client_state, int) and not isinstance(client_state, bool) else -2
        server = server_state if isinstance(server_state, int) and not isinstance(server_state, bool) else -1
        return ZoneAvailability(client_state=client, server_state=server)

    def play(self) -> Command:
        """``play`` — also turns the client on if needed [D]."""
        return Command(uuid=self.uuid_action, action=PLAY)

    def pause(self) -> Command:
        """``pause`` [D]."""
        return Command(uuid=self.uuid_action, action=PAUSE)

    def previous(self) -> Command:
        """``prev`` [D]."""
        return Command(uuid=self.uuid_action, action=PREVIOUS)

    def next_track(self) -> Command:
        """``next`` [D]."""
        return Command(uuid=self.uuid_action, action=NEXT)

    def set_volume(self, value: float) -> Command:
        """``volume/{value}`` [D]; check :func:`accepts_absolute_volume`."""
        return Command(uuid=self.uuid_action, action=volume_command(value))

    def step_volume(self, *, up: bool = True) -> Command:
        """``volUp`` / ``volDown`` [D]."""
        return Command(uuid=self.uuid_action, action=volume_step_command(up=up, volume_modes=self.volume_modes))

    def speak(self, text: str, volume: float | None = None) -> Command:
        """``tts/{text}[/{volume}]`` [D, encoding [I] LC-A.12-4]."""
        return Command(uuid=self.uuid_action, action=tts_command(text, volume))

    def play_favourite(self, favourite_id: int) -> Command:
        """``playZoneFav/{id}`` [D]."""
        return Command(uuid=self.uuid_action, action=favourite_command(favourite_id))

    def bluetooth(self, *, enabled: bool) -> Command:
        """``bluetooth/1`` / ``bluetooth/0`` [D since V15.0]."""
        return Command(uuid=self.uuid_action, action=bluetooth_command(enabled=enabled))

    def presence(self, *, enabled: bool) -> Command:
        """``presence/on`` / ``presence/off`` [D]."""
        return Command(uuid=self.uuid_action, action=presence_command(enabled=enabled))

    def reset_bluetooth_pairings(self) -> Command:
        """``resetbluetoothpairings`` [D since V15.0]."""
        return Command(uuid=self.uuid_action, action=RESET_BLUETOOTH_PAIRINGS)


#: Control classes this module registers in the area registry.
TYPES: tuple[type[Control], ...] = (AudioZoneV2,)
