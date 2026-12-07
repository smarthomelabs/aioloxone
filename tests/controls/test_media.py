"""AudioZoneV2: every ``ctl-au-*`` vector plus the rules the spec states around them.

Behaviour source: ``docs/spec/controls/audio.md`` (+ ``docs/spec/controls/README.md``).
The expected values come from
``docs/spec/vectors/controls-energy-audio-weather-system.json`` — this module never
retypes a vector value [WP-R §5.4, README §Vectors].

The zone the house carries is read from ``tests/fixtures/structure/synthetic-house.json``
and handed to the public ``Control`` model, so the fixture's own details and states
drive those assertions.
"""

from __future__ import annotations

import json
from typing import Any, cast
from urllib.parse import unquote

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.controls import CONTROL_TYPES
from aioloxone.controls.media import (
    COMMAND_WORDS,
    PAUSE,
    PLAY,
    RESET_BLUETOOTH_PAIRINGS,
    TYPES,
    AudioZoneV2,
    PlayState,
    ZoneAvailability,
    accepts_absolute_volume,
    bluetooth_command,
    command_action,
    favourite_command,
    next_command,
    presence_command,
    previous_command,
    tts_command,
    volume_command,
    volume_step_command,
)
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure.model import Control
from aioloxone.structure.parse import parse_structure
from fixtures import (
    REPOSITORY_ROOT,
    load_synthetic_house,
    make_control,
    new_object_id,
)

VECTOR_FILE = REPOSITORY_ROOT / "docs" / "spec" / "vectors" / "controls-energy-audio-weather-system.json"

#: The volume-mode bits, in the documented order of the mode values [D 1561-1568].
MODE_PULSES = 0b100
MODE_ABSOLUTE = 0b010


def lane_vectors() -> list[dict[str, Any]]:
    """Return this lane's audio cases from the shared vector file."""
    document = json.loads(VECTOR_FILE.read_text(encoding="utf-8"))
    return [case for case in document["cases"] if str(case["id"]).startswith("ctl-au-")]


LANE_VECTORS = lane_vectors()


def vector(case_id: str) -> dict[str, Any]:
    """Return one vector case by id."""
    return next(case for case in LANE_VECTORS if case["id"] == case_id)


def house_zone() -> AudioZoneV2:
    """Return the zone the structure test house carries, as the parser builds it.

    The house is loaded through ``tests/controls/fixtures.py`` and parsed by the real
    structure layer, so this is the object a consumer gets — the house's own details and
    states, nothing invented here.
    """
    zone_control = next(
        entry for entry in parse_structure(load_synthetic_house()).controls.values() if entry.type == "AudioZoneV2"
    )
    assert isinstance(zone_control, AudioZoneV2)
    return zone_control


def zone(details: dict[str, Any] | None = None) -> AudioZoneV2:
    """Build a zone through the fixture builder and the parser, with the details a rule
    is about and nothing else."""
    file_uuid = new_object_id("lane/AudioZoneV2")
    entry = make_control("AudioZoneV2", name="lane", label="AudioZoneV2-lane", uuid=file_uuid, details=details)
    built = parse_structure({"controls": {file_uuid: entry}}).controls[file_uuid]
    assert isinstance(built, AudioZoneV2)
    return built


def test_lane_owns_the_audio_vectors_of_the_shared_file() -> None:
    """Every ``ctl-au-*`` case of the shared vector file reaches a test below."""
    assert [case["id"] for case in LANE_VECTORS] == [f"ctl-au-{index:03d}" for index in range(1, 10)]


def test_tts_text_is_escaped_as_a_path_segment_vector() -> None:
    """``ctl-au-001``: only RFC 3986 unreserved characters survive; space becomes %20."""
    case = vector("ctl-au-001")
    assert tts_command(case["given"]["text"]) == case["expect"]["action"]


def test_tts_volume_segment_is_the_shortest_decimal_vector() -> None:
    """``ctl-au-002``: a '/' in the text is escaped, and 55.0 is written ``55``."""
    case = vector("ctl-au-002")
    given, expect = case["given"], case["expect"]
    assert tts_command(given["text"], given["volume"]) == expect["action"]
    assert not tts_command(given["text"], given["volume"]).endswith(".0")


def test_play_state_matrix_vector() -> None:
    """``ctl-au-003``: 0 is stopped (a fact); unknown numbers and booleans are unknown."""
    case = vector("ctl-au-003")
    got = [PlayState.from_value(value).value for value in case["given"]["values"]]
    assert got == [PlayState[name.upper()].value for name in case["expect"]["results"]]


def test_play_state_zero_is_a_fact_and_booleans_are_not_numbers() -> None:
    """The truthiness sweep: ``playState`` 0 is *stopped*, not "no state" [audio.md §Improvements]."""
    assert PlayState.from_value(0) is PlayState.STOPPED
    assert PlayState.from_value("0") is PlayState.STOPPED
    assert PlayState.from_value(-1) is PlayState.UNKNOWN
    for junk in (True, False, "stopped", None, [2], {"a": 1}, 3, -2, 2.5):
        assert PlayState.from_value(junk) is PlayState.UNKNOWN


def test_presence_needs_both_bits_vector() -> None:
    """``ctl-au-004``: one bit alone denies presence; both bits allow it [D 1595-1601]."""
    case = vector("ctl-au-004")
    results = [zone({"presence": value}).presence_allowed for value in case["given"]["details_presence"]]
    assert results == case["expect"]["results"]
    assert zone().presence_allowed is False  # no presence detail at all: not allowed
    assert zone({"presence": 7}).presence_allowed is True  # the used-on-block bit changes nothing


def test_absolute_volume_needs_the_absolute_bit_when_pulses_are_used_vector() -> None:
    """``ctl-au-005``: a pulse-only zone must be driven with volUp/volDown [D 1563-1567]."""
    case = vector("ctl-au-005")
    assert [accepts_absolute_volume(mask) for mask in case["given"]["masks"]] == case["expect"]["results"]


def test_mask_zero_means_no_bit_observed_not_pulses() -> None:
    """A mask of 0 keeps absolute volume allowed [audio.md §Improvements; LC-A.12-4]."""
    assert accepts_absolute_volume(0) is True
    assert zone().volume_modes == 0
    assert accepts_absolute_volume(MODE_ABSOLUTE) is True
    assert accepts_absolute_volume(MODE_ABSOLUTE | MODE_PULSES) is True
    assert accepts_absolute_volume(MODE_PULSES) is False


def test_availability_needs_both_connection_states_vector() -> None:
    """``ctl-au-006``: a garbage/missing push decodes to -1 server and -2 client."""
    case = vector("ctl-au-006")
    given, expect = case["given"], case["expect"]
    availability = zone().availability(given["client_state"], given["server_state"])
    assert availability.client_state == expect["client_state"]
    assert availability.server_state == expect["server_state"]
    assert availability.available is expect["available"]
    assert availability.available is False


def test_availability_waiting_states_are_distinct_from_offline() -> None:
    """Rebooting and updating are waiting states a UI may show, distinct from offline [D 1602-1621]."""
    rebooting = ZoneAvailability(client_state=-5, server_state=-5)
    assert rebooting.server_rebooting
    assert rebooting.client_rebooting
    assert not rebooting.available
    assert not rebooting.server_online
    updating = ZoneAvailability(client_state=-4, server_state=2)
    assert updating.client_updating
    assert updating.server_online
    assert not updating.client_online
    assert not updating.available
    both_online = ZoneAvailability(client_state=2, server_state=2)
    assert both_online.available
    assert both_online.server_online
    assert both_online.client_online


def test_numeric_connection_pushes_stay_numbers() -> None:
    """A numeric string on a state stream decodes as the number it carries [README rule 4]."""
    availability = zone().availability("2", "2")
    assert availability.available
    assert zone().availability(2, "garbage").server_state == -1
    assert zone().availability(client_state=True, server_state=2).client_state == -2  # a boolean is not a number


def test_play_and_pause_words_vector() -> None:
    """``ctl-au-007``: play is the transport word and turns the client on if needed."""
    case = vector("ctl-au-007")
    assert case["expect"]["action"] == PLAY
    command = zone().play()
    assert command.action == case["expect"]["action"]
    assert command.uuid == zone().uuid_action
    assert PAUSE == "pause"
    assert zone().pause().action == PAUSE
    assert RESET_BLUETOOTH_PAIRINGS == "resetbluetoothpairings"
    assert zone().reset_bluetooth_pairings().action == RESET_BLUETOOTH_PAIRINGS


def test_the_word_the_vector_names_is_refused_and_never_mapped() -> None:
    """``ctl-au-008``: the family answers no builder for the word the vector names.

    Both the refused word and the family come out of the vector case — the case says
    ``AudioZoneV2`` / ``mute`` / ``no_such_command``, and the family is looked up in the
    registry the structure parser uses.  A consumer that "worked" against ``mute`` was
    talking to nothing: an unknown command still answers ``Code 200`` with ``"0"``
    [O, contract; audio.md §Fiction; the §5.3 negative pin].
    """
    case = vector("ctl-au-008")
    word = case["given"]["op"]
    family = CONTROL_TYPES[case["given"]["type"]]
    with pytest.raises(LoxoneArgumentError) as caught:
        command_action(word)
    assert caught.value.reason == case["expect"]["error"]
    assert word not in COMMAND_WORDS.values()  # the word is not served under another name
    assert not hasattr(family, word)  # and the registered class carries no such builder


def test_command_action_serves_every_no_argument_word() -> None:
    """The five modelled words are the whole no-argument surface of this family."""
    assert dict(COMMAND_WORDS) == {
        "play": "play",
        "pause": "pause",
        "previous": "prev",
        "next": "next",
        "reset_bluetooth_pairings": "resetbluetoothpairings",
    }
    assert command_action("previous") == previous_command()
    assert command_action("next") == next_command()


def test_presence_command_words_vector() -> None:
    """``ctl-au-009``: presence/on and presence/off."""
    case = vector("ctl-au-009")
    given, expect = case["given"], case["expect"]
    assert presence_command(enabled=given["enabled"]) == expect["action"]
    assert presence_command(enabled=True) == "presence/on"
    assert zone().presence(enabled=False).action == expect["action"]


def test_step_volume_words_and_the_fallback_rule() -> None:
    """``volUp``/``volDown`` are the fallback every zone accepts [D 1650-1652]."""
    assert volume_step_command(up=True, volume_modes=0) == "volUp"
    assert volume_step_command(up=False, volume_modes=0) == "volDown"
    assert volume_step_command(up=True, volume_modes=MODE_PULSES) == "volUp"
    assert zone({"volumeModes": MODE_PULSES}).step_volume().action == "volUp"
    assert zone().step_volume(up=False).action == "volDown"


def test_volume_is_clamped_into_the_documented_domain() -> None:
    """``volume/{v}`` is a continuous scale: it clamps, and 0 survives as 0 [README §Arguments]."""
    assert volume_command(75.0) == "volume/75"
    assert volume_command(0) == "volume/0"
    assert volume_command(-20) == "volume/0"
    assert volume_command(140.5) == "volume/100"
    assert volume_command(21.500000000000004) == "volume/21.5"
    assert zone().set_volume(55.0).action == "volume/55"
    for unreadable in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(LoxoneArgumentError) as caught:
            volume_command(unreadable)
        assert caught.value.reason == "argument_out_of_range"


def test_bluetooth_favourite_and_skip_words() -> None:
    """The remaining builders emit the document's camel-case spellings."""
    assert bluetooth_command(enabled=True) == "bluetooth/1"
    assert bluetooth_command(enabled=False) == "bluetooth/0"
    assert zone().bluetooth(enabled=True).action == "bluetooth/1"
    assert favourite_command(3) == "playZoneFav/3"
    assert zone().play_favourite(3).action == "playZoneFav/3"
    assert zone().previous().action == "prev"
    assert zone().next_track().action == "next"
    assert zone().speak("hello world").action == "tts/hello%20world"
    assert zone().speak("hi", 30).action == "tts/hi/30"


def test_tts_volume_is_clamped_and_validated() -> None:
    """The ``tts`` volume is the same continuous 0-100 scale as ``volume/{v}``.

    Finding L-M13: it used to take ``nan`` and ``250`` verbatim onto the wire.
    [audio.md §Range classes; D 1652-1656]
    """
    assert tts_command("hi", 250) == "tts/hi/100"
    assert tts_command("hi", -5) == "tts/hi/0"
    assert tts_command("hi", 30.0) == "tts/hi/30"
    assert tts_command("hi", 21.5) == "tts/hi/21.5"
    for unreadable in (float("nan"), float("inf"), float("-inf"), True):
        with pytest.raises(LoxoneArgumentError) as caught:
            tts_command("hi", unreadable)
        assert caught.value.reason == "argument_out_of_range"


@pytest.mark.parametrize("not_an_id", [float("nan"), float("inf"), float("-inf"), 0.5, True, False, -1, -3, "12"])
def test_a_favourite_id_is_a_non_negative_whole_number(not_an_id: object) -> None:
    """The list is project data; the *shape* of an id is not.

    Finding P.11b-3: only a boolean was refused, so the pure builder and
    ``AudioZoneV2.play_favourite()`` both built ``playZoneFav/nan``,
    ``playZoneFav/inf`` and ``playZoneFav/0.5``. Both entry points now refuse
    through the shared whole-number gate. 0 is accepted (owner decision
    2026-12-07): the document leaves the starting id unspecified
    [D §Music Server Zone Gen. 2 1657], and the integration sends 0.
    """
    with pytest.raises(LoxoneArgumentError) as caught:
        favourite_command(cast("int", not_an_id))
    assert caught.value.reason == "argument_out_of_range"
    with pytest.raises(LoxoneArgumentError):
        zone().play_favourite(cast("int", not_an_id))
    assert favourite_command(12) == "playZoneFav/12"
    assert favourite_command(1) == "playZoneFav/1"
    assert favourite_command(0) == "playZoneFav/0"
    assert zone().play_favourite(0).action == "playZoneFav/0"
    assert zone().play_favourite(12).action == "playZoneFav/12"


def test_house_zone_reads_its_own_details_and_states() -> None:
    """The house zone's server, player id 0 and outputs come from the fixture entry."""
    raw = next(entry for entry in load_synthetic_house()["controls"].values() if entry.get("type") == "AudioZoneV2")
    kitchen = house_zone()
    assert kitchen.loxone_type == "AudioZoneV2"
    assert kitchen.server_uuid == raw["details"]["server"]
    assert kitchen.player_id == raw["details"]["playerid"] == 0
    assert kitchen.volume_modes == 0  # the fixture carries no volumeModes detail
    assert kitchen.presence_allowed is False
    assert "playState" in kitchen.states
    assert "serverState" in kitchen.states
    assert kitchen.uuid_action == raw["uuidAction"]


def test_zone_details_that_never_arrived_answer_no_information() -> None:
    """A missing server uuid or player id is ``None``, not "" and not 0 [README rule 1]."""
    bare = zone()
    assert bare.server_uuid is None
    assert bare.player_id is None
    assert zone({"server": "", "playerid": "no"}).server_uuid is None
    assert zone({"playerid": "no"}).player_id is None
    assert zone({"playerid": 2}).player_id == 2


def test_audio_zone_is_the_only_registered_media_type() -> None:
    """This lane registers the Gen. 2 zone name and nothing else [README §Registration]."""
    assert [cls.loxone_type for cls in TYPES] == ["AudioZoneV2"]
    assert issubclass(AudioZoneV2, Control)


# ---------------------------------------------------------------------------
# property tests


@given(
    text=st.text(max_size=40), volume=st.one_of(st.none(), st.floats(min_value=-1e3, max_value=1e3, allow_nan=False))
)
def test_tts_output_is_one_path_segment_and_round_trips(text: str, volume: float | None) -> None:
    """The escaped text cannot split the path, and decodes back to what was said."""
    action = tts_command(text, volume)
    assert action.startswith("tts/")
    segments = action.removeprefix("tts/").split("/")
    assert len(segments) == (2 if volume is not None else 1)
    assert unquote(segments[0]) == text
    for character in "/?# ":
        assert character not in segments[0]


@given(value=st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False))
def test_volume_command_always_lands_inside_the_documented_domain(value: float) -> None:
    """The clamped argument is inside 0-100 and written as a plain decimal."""
    action = volume_command(value)
    assert action.startswith("volume/")
    rendered = action.removeprefix("volume/")
    assert "e" not in rendered
    assert "E" not in rendered
    assert not rendered.endswith(".")
    assert 0.0 <= float(rendered) <= 100.0
    assert float(rendered) == pytest.approx(min(max(value, 0.0), 100.0), abs=1e-6)


@given(mask=st.integers(min_value=0, max_value=0b111))
def test_absolute_volume_permission_follows_the_two_bits(mask: int) -> None:
    """Only the pulses bit can deny the absolute word, and only without the absolute bit."""
    expected = True if not mask & MODE_PULSES else bool(mask & MODE_ABSOLUTE)
    assert accepts_absolute_volume(mask) is expected


@given(value=st.one_of(st.none(), st.booleans(), st.text(max_size=4), st.integers(), st.floats(allow_nan=False)))
def test_play_state_and_availability_read_any_push_without_raising(value: object) -> None:
    """A stream gap or a corrupt push decodes a state — never a crash [README rules 1-3]."""
    assert isinstance(PlayState.from_value(value), PlayState)
    availability = zone().availability(value, value)
    assert isinstance(availability.client_state, int)
    assert isinstance(availability.server_state, int)
    assert availability.available is (availability.client_state == 2 and availability.server_state == 2)
