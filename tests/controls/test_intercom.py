"""WP-A.10 intercom tests: bell, missed rings, outputs, secured details.

Synthetic fixtures only (AGENTS.md rule 2): the sentinel credential values
below are placeholders, never real, and a test greps every formatted form
of ``SecuredDetails`` for them. Evidence tags in ``intercom.py``.
"""

from __future__ import annotations

import pytest

from aioloxone.controls.intercom import (
    INTERCOM_SECURED_DETAILS_ACTION,
    INTERCOM_TYPES,
    Intercom,
    IntercomDeviceState,
    IntercomOutput,
    IntercomV2,
    SecuredDetails,
    StreamAddressParts,
    bell_active,
    parse_last_bell_events,
    parse_secured_details,
    secured_details_request,
)
from aioloxone.structure import Control
from fixtures import a10_structure, control_of, fork_structure

# ---------------------------------------------------------------------------
# bell state
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0", False),
        ("1", True),
        (0, False),
        (1, True),
        ("0.6", True),  # [I fork event.py:45] threshold 0.5, LC-A.10-6
        ("", None),
        ("ringing", None),
        (None, None),
    ],
)
def test_bell_active_decodes(raw: object, expected: bool | None) -> None:  # noqa: FBT001 - pytest parametrisation
    """[D SF 3496-3497] 0 = idle, 1 = ringing; anything unreadable stays None."""
    assert bell_active(raw) is expected
    assert Intercom.bell_active(raw) is expected
    assert IntercomV2.bell_active(raw) is expected


# ---------------------------------------------------------------------------
# lastBellEvents
# ---------------------------------------------------------------------------


def test_last_bell_events_splits_and_validates() -> None:
    """[D SF 3498-3503] ``YYYYMMDDHHMMSS`` stamps separated by ``|``.

    The payload keeps the raw strings: the document gives no timezone [D]
    and whether the Miniserver stamps local time is [I] (LC-A.10-6), so
    converting here would bake a guess in.
    """
    raw = "20261101073012|20261101190559"
    assert parse_last_bell_events(raw) == ("20261101073012", "20261101190559")
    assert Intercom.last_bell_events(raw) == ("20261101073012", "20261101190559")


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "   ",
        "2026-11-01 07:30",  # wrong shape
        "20261301073012",  # month 13
        "20261100235959",  # day 00
        "202611O1073012",  # not all digits
        "20261101073012|junk|202611011905590",  # bad members dropped
    ],
)
def test_last_bell_events_unusable_gives_empty(raw: object) -> None:
    events = parse_last_bell_events(raw)
    if isinstance(raw, str) and "junk" in raw:
        assert events == ("20261101073012",)  # only the good member survives
    else:
        assert events == ()


# ---------------------------------------------------------------------------
# secured details request + reply parsing
# ---------------------------------------------------------------------------


def test_secured_details_request_path() -> None:
    """[D SF 3461, R4 §2.6] jdev/sps/io/{uuid}/securedDetails, uuid is not a secret."""
    assert (
        secured_details_request("63746c3a-0a10-9c7d-ffff-00000000000000000101")
        == "jdev/sps/io/63746c3a-0a10-9c7d-ffff-00000000000000000101/securedDetails"
    )
    assert INTERCOM_SECURED_DETAILS_ACTION in secured_details_request("u")
    assert Intercom.secured_details_request("u") == secured_details_request("u")
    with pytest.raises(ValueError, match="non-empty uuid"):
        secured_details_request("")


VIDEO_CRED_USER = "video-user-x1"
VIDEO_CRED_VALUE = "video-pass-x2"
AUDIO_CRED_USER = "audio-user-x3"
AUDIO_CRED_VALUE = "audio-pass-x4"

FULL_REPLY = {
    "videoInfo": {
        "alertImage": "alert.jpg",
        "streamUrl": "http://cloudDNS/mjpg/video.mjpg",
        "user": VIDEO_CRED_USER,
        "pass": VIDEO_CRED_VALUE,
    },
    "audioInfo": {
        "host": "sip.example.invalid",
        "user": AUDIO_CRED_USER,
        "pass": AUDIO_CRED_VALUE,
    },
}


def test_parse_secured_details_documented_shape() -> None:
    """[D SF 3461-3494] videoInfo{alertImage,streamUrl,user,pass} + audioInfo{host,user,pass}."""
    details = parse_secured_details(FULL_REPLY)
    assert details is not None
    assert details.alert_image == "alert.jpg"
    assert details.stream_url == "http://cloudDNS/mjpg/video.mjpg"
    assert details.sip_host == "sip.example.invalid"
    assert details.credential("video") == (VIDEO_CRED_USER, VIDEO_CRED_VALUE)
    assert details.credential("audio") == (AUDIO_CRED_USER, AUDIO_CRED_VALUE)
    assert details.has_video_credentials
    assert details.has_audio_credentials


def test_parse_secured_details_accepts_text_and_bytes() -> None:
    import json

    text = json.dumps(FULL_REPLY)
    assert parse_secured_details(text) == parse_secured_details(FULL_REPLY)
    assert parse_secured_details(text.encode()) == parse_secured_details(FULL_REPLY)


def test_parse_secured_details_flat_guess_lc_a10_6() -> None:
    """[I] reply envelope not captured (LC-A.10-6): a top-level streamUrl is read as the video info."""
    details = parse_secured_details({"streamUrl": "http://198.51.100.7/mjpg/video.mjpg"})
    assert details is not None
    assert details.stream_url == "http://198.51.100.7/mjpg/video.mjpg"
    assert not details.has_video_credentials


@pytest.mark.parametrize("raw", ["not json", 42, ["a"], None, b"\xff\xfe"])
def test_parse_secured_details_unusable_gives_none(raw: object) -> None:
    assert parse_secured_details(raw) is None


def test_parse_secured_details_wrong_shapes_are_empty() -> None:
    """videoInfo present but not a mapping, or absent without a streamUrl, gives empty fields."""
    empty = parse_secured_details({"videoInfo": "nope", "audioInfo": 3})
    assert empty is not None
    assert empty == SecuredDetails()
    assert not empty.has_video_credentials


def test_secured_details_credentials_hidden_in_repr_and_str() -> None:
    """AGENTS.md rule 2: the reply carries passwords; no formatted form may leak them."""
    details = parse_secured_details(FULL_REPLY)
    assert details is not None
    for text in (repr(details), str(details), f"{details}"):
        for secret in (VIDEO_CRED_USER, VIDEO_CRED_VALUE, AUDIO_CRED_USER, AUDIO_CRED_VALUE):
            assert secret not in text
    assert "video_credentials=set" in repr(details)
    assert "audio_credentials=set" in repr(details)
    assert Intercom.parse_secured_details(FULL_REPLY) == details


def test_secured_details_credential_channel_unknown() -> None:
    with pytest.raises(ValueError, match="unknown secured-details channel"):
        SecuredDetails().credential("siren")


# ---------------------------------------------------------------------------
# stream URL placeholder replacement
# ---------------------------------------------------------------------------


def test_resolve_stream_url_cloud_dns() -> None:
    """[D SF 3470-3472] ``cloudDNS`` becomes the resolved Miniserver IP."""
    details = SecuredDetails(stream_url="https://cloudDNS/mjpg/video.mjpg")
    resolved = details.resolve_stream_url(StreamAddressParts(resolved_ip="198.51.100.7"))
    assert resolved == "https://198.51.100.7/mjpg/video.mjpg"


def test_resolve_stream_url_remote_connect() -> None:
    """[D SF 3473-3479] ``remoteConnect`` becomes host:port from Remote Connect."""
    details = SecuredDetails(stream_url="https://remoteConnect/mjpg/video.mjpg")
    parts = StreamAddressParts(remote_host="adopted.snr.dyndns.loxonecloud.invalid", remote_port=1234)
    assert details.resolve_stream_url(parts) == "https://adopted.snr.dyndns.loxonecloud.invalid:1234/mjpg/video.mjpg"
    # missing parts leave the URL untouched (caller has no Remote Connect yet)
    assert details.resolve_stream_url(StreamAddressParts()) == "https://remoteConnect/mjpg/video.mjpg"
    assert (
        details.resolve_stream_url(StreamAddressParts(remote_host="h.invalid"))
        == "https://remoteConnect/mjpg/video.mjpg"
    )


def test_resolve_stream_url_plain_url_untouched() -> None:
    details = SecuredDetails(stream_url="http://198.51.100.7/mjpg/video.mjpg")
    parts = StreamAddressParts(resolved_ip="198.51.100.99", remote_host="h.invalid", remote_port=1)
    assert details.resolve_stream_url(parts) == "http://198.51.100.7/mjpg/video.mjpg"
    assert Intercom.resolve_stream_url(details, parts) == details.stream_url


# ---------------------------------------------------------------------------
# outputs (Pushbutton sub-controls)
# ---------------------------------------------------------------------------


def test_intercom_v1_outputs_from_fork_fixture() -> None:
    """[D SF 3524-3526] 0-3 Pushbutton sub-controls, structure order."""
    intercom = control_of(fork_structure(), "Intercom")
    assert isinstance(intercom, Intercom)
    (opener,) = intercom.outputs
    assert isinstance(opener, IntercomOutput)
    assert opener.name == "Door Opener"
    assert opener.uuid_action  # command target [D]
    assert opener.active_state_uuid  # wired in the fixture
    assert opener.pulse_command == "pulse"  # [D SF 3526] door-strike lesson (fork #466)


def test_intercom_v2_outputs_from_a10_fixture() -> None:
    v2 = control_of(a10_structure(), "IntercomV2")
    assert isinstance(v2, IntercomV2)
    opener, lights = v2.outputs
    assert (opener.name, lights.name) == ("Door opener", "Lights")
    assert opener.active_state_uuid is not None
    assert lights.active_state_uuid is None  # sub without an active state [O]


def test_intercom_outputs_skip_non_pushbutton_and_actionless() -> None:
    intercom = Intercom(
        uuid="p",
        sub_controls=(
            Control(uuid="p/light", type="Light", uuid_action="a-light"),
            Control(uuid="p/x", type="Pushbutton"),  # no uuidAction -> unusable
            Control(uuid="p/ok", type="Pushbutton", uuid_action="a-ok", states={"active": "s-active"}),
        ),
    )
    (ok,) = intercom.outputs
    # unnamed sub falls back to the uuid action as display name
    assert (ok.uuid_action, ok.name, ok.active_state_uuid) == ("a-ok", "a-ok", "s-active")


# ---------------------------------------------------------------------------
# Intercom (v1) class
# ---------------------------------------------------------------------------


def test_intercom_v1_fixture_shape() -> None:
    intercom = control_of(fork_structure(), "Intercom")
    assert isinstance(intercom, Intercom)
    assert intercom.loxone_type in INTERCOM_TYPES
    assert intercom.answer_command() == "answer"  # [D SF 3519-3520]
    assert not intercom.stores_bell_images  # fork fixture has no lastBellEventImages
    assert intercom.states["lastBellEvents"]  # state uuids wired [D SF 3498]
    assert intercom.states["lastBellTimestamp"]  # [D SF 3505-3511, since 12.2.9.14]


def test_intercom_stores_bell_images_flag() -> None:
    """[D SF 3453-3456, since 8.3] details.lastBellEventImages gates camimage/{uuid}/{ts}."""
    storing = Intercom(uuid="x", details={"lastBellEventImages": 1})
    assert storing.stores_bell_images is True


# ---------------------------------------------------------------------------
# IntercomV2 states and commands
# ---------------------------------------------------------------------------


def test_intercom_v2_fixture_shape() -> None:
    v2 = control_of(a10_structure(), "IntercomV2")
    assert isinstance(v2, IntercomV2)
    assert v2.answer_command() == "answer"  # [D SF 3603-3604]
    assert v2.mute_command(muted=True) == "mute/1"  # [D SF 3609-3610]
    assert v2.mute_command(muted=False) == "mute/0"
    assert v2.play_answer_command(1) == "playTts/1"  # [D SF 3606-3608]
    with pytest.raises(ValueError, match="index must be >= 0"):
        v2.play_answer_command(-1)
    assert v2.address_state_uuid == v2.states["address"]  # [D SF 3574-3576]
    assert v2.answers == ("Hello?", "Who is it?")  # [D SF 3584, details form]


def test_intercom_v2_answers_forms() -> None:
    """[D SF 3584] answers is documented under States but appears under details [O fork].

    A structure file offering only the state *uuid* (the fork base entry)
    yields the empty tuple: the texts arrive on the wire, not here.
    """
    fork_v2 = control_of(fork_structure(), "IntercomV2")
    assert isinstance(fork_v2, IntercomV2)
    assert fork_v2.answers == ()  # only a state uuid in the fixture entry
    assert fork_v2.address_state_uuid == fork_v2.states["address"]
    v2_json = IntercomV2(uuid="c", raw={"states": {"answers": '["Yes?"]'}})
    assert v2_json.answers == ("Yes?",)
    assert IntercomV2(uuid="c", raw={"states": {"answers": "not json"}}).answers == ()
    assert IntercomV2(uuid="c").address_state_uuid is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0", IntercomDeviceState.UNKNOWN),
        ("1", IntercomDeviceState.OK),
        ("2", IntercomDeviceState.REBOOTING),
        ("3", IntercomDeviceState.INITIALIZING),
        ("9", IntercomDeviceState.UNKNOWN),  # newer firmware codes [D SF 3596-3601]
        (None, None),
        ("offline", None),
    ],
)
def test_intercom_v2_device_state(raw: object, expected: IntercomDeviceState | None) -> None:
    assert IntercomV2.device_state(raw) is expected


def test_intercom_v2_muted() -> None:
    """[D SF 3586-3587] the Qb ``muted`` flag."""
    assert IntercomV2.muted("0") is False
    assert IntercomV2.muted("1") is True
    assert IntercomV2.muted("off") is False  # text forms decode like the websocket hands them
    assert IntercomV2.muted(True) is True  # noqa: FBT003 - the bool pass-through IS the test
    assert IntercomV2.muted(None) is None


def test_intercom_v2_stream_url_third_party_lc_a10_6() -> None:
    """[X homebridge-loxone-proxy] v2 stream path is not in the structure file — LC-A.10-6."""
    assert IntercomV2.stream_url_from_address("198.51.100.7") == "http://198.51.100.7/mjpg/video.mjpg"
