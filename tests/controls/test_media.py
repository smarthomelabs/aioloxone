"""AudioZoneV2 control and command builders (WP-A.12).

The fork's ``on``/``off``/``mute``/``source`` command words and
``active``/``mute``/``source``/``sourceList``/``favouriteList``/``metadata``
states are fiction [D; R4 §1 item 6] — the negative tests here pin that none
of them came back.
"""

from __future__ import annotations

import pytest

from aioloxone.contract import Command
from aioloxone.controls.media import (
    PAUSE,
    PLAY,
    RESET_BLUETOOTH_PAIRINGS,
    VOLUME_MODE_EXTERNAL_ABSOLUTE,
    VOLUME_MODE_EXTERNAL_PULSES,
    AudioZoneV2,
    PlayState,
    ZoneAvailability,
    accepts_absolute_volume,
    bluetooth_command,
    favourite_command,
    next_command,
    presence_command,
    previous_command,
    tts_command,
    volume_command,
    volume_step_command,
)
from aioloxone.structure import Structure
from fixtures import _a12_structure_fixture  # noqa: F401 - registers the a12_structure session fixture

ZONE = "a120000f-0000-0000-ffff00000000000f"
ZONE_ACTION = "a120000f-0000-0000-ffff0000000000ff"


def _zone(**kwargs: object) -> AudioZoneV2:
    return AudioZoneV2(uuid="zone-test", **kwargs)  # type: ignore[arg-type]


class TestFictionRemoved:
    @pytest.mark.parametrize("name", ["on", "off", "mute", "unmute", "source", "source_list"])
    def test_fork_fiction_commands_are_not_ported(self, name: str) -> None:
        assert not hasattr(AudioZoneV2, name)

    def test_pause_word_is_lowercase_contract_word(self) -> None:
        # [D] the document spells "Pause"; command words are case-insensitive
        # [O]; the WP contract fixes the lower-case word.
        assert PAUSE == "pause"
        assert PLAY == "play"
        assert RESET_BLUETOOTH_PAIRINGS == "resetbluetoothpairings"


class TestBuilders:
    def test_plain_words(self) -> None:
        assert previous_command() == "prev"
        assert next_command() == "next"
        assert volume_command(50.0) == "volume/50.0"
        assert favourite_command(3) == "playZoneFav/3"
        assert bluetooth_command(enabled=True) == "bluetooth/1"
        assert bluetooth_command(enabled=False) == "bluetooth/0"
        assert presence_command(enabled=True) == "presence/on"
        assert presence_command(enabled=False) == "presence/off"

    def test_step_words_work_regardless_of_mode(self) -> None:
        # The document attaches the "send steps instead of absolute values"
        # sentence to the External-pulses mode only, but both step words are
        # documented unconditionally [D]; the mask parameter is the one-line
        # flip point when hardware disagrees [I, LC-A.12-4].
        for modes in (0, VOLUME_MODE_EXTERNAL_PULSES, VOLUME_MODE_EXTERNAL_ABSOLUTE):
            assert volume_step_command(up=True, volume_modes=modes) == "volUp"
            assert volume_step_command(up=False, volume_modes=modes) == "volDown"

    def test_accepts_absolute_volume(self) -> None:
        assert accepts_absolute_volume(0) is True  # unknown mask keeps absolute [I]
        assert accepts_absolute_volume(VOLUME_MODE_EXTERNAL_PULSES) is False
        both = VOLUME_MODE_EXTERNAL_PULSES | VOLUME_MODE_EXTERNAL_ABSOLUTE
        assert accepts_absolute_volume(both) is True
        assert accepts_absolute_volume(VOLUME_MODE_EXTERNAL_ABSOLUTE) is True

    def test_tts_percent_encodes(self) -> None:
        # [I, LC-A.12-4] text becomes one URL path segment, "/" must not split.
        assert tts_command("Hello World") == "tts/Hello%20World"
        assert tts_command("stop/now") == "tts/stop%2Fnow"
        assert tts_command("Ärger") == "tts/%C3%84rger"
        assert tts_command("hi", 50.0) == "tts/hi/50.0"


class TestStateDecoding:
    def test_play_state(self) -> None:
        assert PlayState.from_value(2) is PlayState.PLAYING
        assert PlayState.from_value(1) is PlayState.PAUSED
        assert PlayState.from_value(0) is PlayState.STOPPED
        assert PlayState.from_value(-1) is PlayState.UNKNOWN
        assert PlayState.from_value(99) is PlayState.UNKNOWN  # server may add values [D]
        assert PlayState.from_value(True) is PlayState.UNKNOWN  # noqa: FBT003 - bool is not a state
        assert PlayState.from_value("2") is PlayState.UNKNOWN

    def test_availability_flags(self) -> None:
        zone = _zone()
        online = zone.availability(client_state=2, server_state=2)
        assert online.available is True
        assert online.server_online is True
        assert online.client_online is True
        rebooting = zone.availability(client_state=-5, server_state=-5)
        assert rebooting.server_rebooting is True
        assert rebooting.client_rebooting is True
        assert rebooting.available is False
        assert zone.availability(client_state=-4, server_state=2).client_updating is True

    def test_availability_missing_never_crashes(self) -> None:
        zone = _zone()
        gap = zone.availability(client_state=None, server_state=None)
        assert gap.available is False
        assert gap.server_state == -1  # unknown [D]
        assert gap.client_state == -2  # offline-most [policy]
        assert isinstance(ZoneAvailability(client_state=0, server_state=0).available, bool)


class TestZoneControl:
    def test_details(self, a12_structure: Structure) -> None:
        zone = a12_structure.controls[ZONE]
        assert isinstance(zone, AudioZoneV2)
        assert zone.server_uuid == "a1200010-0000-0000-ffff000000000010"
        assert zone.player_id == 3
        assert zone.volume_modes == 2
        assert zone.presence_allowed is True  # both DisP and App bits set [D since V15.3]

    def test_details_degrade(self) -> None:
        zone = _zone(details={"playerid": True, "volumeModes": "x", "presence": 1})
        assert zone.server_uuid is None
        assert zone.player_id is None  # bool is not an id
        assert zone.volume_modes == 0
        assert zone.presence_allowed is False  # one bit is not enough [D]

    def test_commands_carry_uuid_action(self, a12_structure: Structure) -> None:
        zone = a12_structure.controls[ZONE]
        assert isinstance(zone, AudioZoneV2)
        assert zone.play() == Command(uuid=ZONE_ACTION, action="play")
        assert zone.pause() == Command(uuid=ZONE_ACTION, action="pause")
        assert zone.previous() == Command(uuid=ZONE_ACTION, action="prev")
        assert zone.next_track() == Command(uuid=ZONE_ACTION, action="next")
        assert zone.set_volume(25.5) == Command(uuid=ZONE_ACTION, action="volume/25.5")
        assert zone.step_volume() == Command(uuid=ZONE_ACTION, action="volUp")
        assert zone.step_volume(up=False) == Command(uuid=ZONE_ACTION, action="volDown")
        assert zone.speak("hallo") == Command(uuid=ZONE_ACTION, action="tts/hallo")
        assert zone.play_favourite(2) == Command(uuid=ZONE_ACTION, action="playZoneFav/2")
        assert zone.bluetooth(enabled=True) == Command(uuid=ZONE_ACTION, action="bluetooth/1")
        assert zone.presence(enabled=False) == Command(uuid=ZONE_ACTION, action="presence/off")
        assert zone.reset_bluetooth_pairings() == Command(uuid=ZONE_ACTION, action="resetbluetoothpairings")
