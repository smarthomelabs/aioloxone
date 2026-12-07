"""Intercom family tests: the ``ctl-ic-*`` vectors plus the spec rules.

Spec: ``docs/spec/controls/intercom.md`` and
``docs/spec/controls/README.md``. Every vector of the intercom group in
``docs/spec/vectors/controls-shading-security-intercom.json`` is loaded from
the file and asserted here; expected values are never retyped (RUN-R.3 step 3).
"""

from __future__ import annotations

import inspect
import json
import textwrap
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.contract import MiniserverSession, StateValue, Unsubscribe, to_jsonable
from aioloxone.controls import CONTROL_TYPES
from aioloxone.controls.intercom import (
    BELL_RINGING_THRESHOLD,
    INTERCOM_SECURED_DETAILS_ACTION,
    INTERCOM_TYPES,
    TYPES,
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
from aioloxone.errors import LoxoneArgumentError, LoxoneProtocolError
from aioloxone.redaction import redacted_payload
from aioloxone.structure import parse_structure
from aioloxone.structure.model import Control
from fixtures import (
    REPOSITORY_ROOT,
    load_synthetic_house,
    make_control,
    new_object_id,
)

#: The committed vectors, resolved next to this file so the test runs from any
#: working directory.
VECTORS = REPOSITORY_ROOT / "docs/spec/vectors/controls-shading-security-intercom.json"
GROUP = json.loads(VECTORS.read_text(encoding="utf-8"))
CASES: dict[str, dict[str, Any]] = {case["id"]: case for case in GROUP["cases"] if case["id"].startswith("ctl-ic-")}

FAKE_STREAM_LABEL = "synthetic-stream-label"
FAKE_VIEWER_NAME = "synthetic-viewer"
FAKE_VIEWER_TEXT = "synthetic-token-value"
FAKE_SIP_HOST = "sip.example.invalid"
DEMO_UUID = "00000000-0000-0000-0000000000000001"
DEMO_IP = "192.0.2.10"
DEMO_SERIAL = "08669876"
DEMO_DOMAIN = "loxonecloud.cn"
#: A delivery timestamp; the shape of a live state, never a project fact.
TS = datetime(2026, 10, 31, 12, 0, tzinfo=UTC)


def control(
    loxone_type: str,
    *,
    states: dict[str, str] | None = None,
    details: dict[str, Any] | None = None,
    secured: bool = False,
    subs: dict[str, dict[str, Any]] | None = None,
) -> Any:
    """Return one control of a registered type, built and parsed the documented way.

    The entry and its sub-controls come from :func:`make_control` and are
    parsed inside the synthetic house, so a test holds exactly the
    :class:`Control` the structure layer hands a consumer — never a
    hand-assembled model object.

    The return is untyped on purpose: the area registry picks the concrete
    class from the type string at runtime, so each caller works with the
    attribute set of the type it asked for.
    """
    house = load_synthetic_house()
    key = new_object_id(f"controls-intercom/{loxone_type}")
    entry = make_control(loxone_type, states=states or {}, details=details, secured=secured, sub_controls=subs)
    house["controls"][key] = entry
    return parse_structure(house).controls[key]


def pushbutton(action: str, *, name: str = "Demo Output", active: str | None = "active-uuid") -> dict[str, Any]:
    """Return one ``Pushbutton`` sub-control entry of an intercom [D §Intercom 3527-3528]."""
    return make_control(
        "Pushbutton", name=name, uuid_action=action, states={} if active is None else {"active": active}
    )


def v2_with_answers(payload: object) -> tuple[str, ...]:
    """Decode ``payload`` the way the push API hands the ``answers`` state.

    ``answers`` is a static decoder (finding L-M15): it used to be a property
    reading the structure-file ``states`` map, which only ever holds
    ``name → uuid`` (structure §SR-4.1), so it could never see a payload.
    """
    return IntercomV2.answers(payload)


def dyndns_host(ip: str, serial: str, cloud_domain: str) -> str:
    """Build the adopted-domain host the transport hands to the resolver.

    The shape belongs to transport (``transport.md`` §2.4 owns
    ``dyndns_hostname``); this test builds it the documented way so the
    intercom layer is exercised with the value its caller really passes.
    """
    return f"{ip.replace('.', '-')}.{serial}.dyndns.{cloud_domain}"


# -------------------------------------------------------------------------------------------
# The vectors, one test case per case id
# -------------------------------------------------------------------------------------------


def test_vectors_are_loaded_and_grouped() -> None:
    """The intercom group of the committed vectors is loaded whole, with its ids."""
    assert GROUP["layer"] == "controls"
    assert len(CASES) == 7
    assert next(iter(CASES)) == "ctl-ic-001"


@pytest.mark.parametrize("case_id", sorted(CASES))
def test_intercom_vector(case_id: str) -> None:
    """Assert one vector of the intercom group against the rebuilt surface."""
    case = CASES[case_id]
    result = _run_intercom_case(case["given"])
    assert result == case["expect"], f"{case_id}: {result!r} != {case['expect']!r}"


def _run_intercom_case(given: dict[str, Any]) -> dict[str, Any]:
    """Apply the spec rule a vector names and return its ``expect`` shape."""
    op = given["op"]
    if op in {"command_answer", "command_mute", "command_tts", "output_pulse"}:
        subject = control(given["type"], subs={f"{given['type'].lower()}/0": pushbutton(f"{given['type'].lower()}/0")})
        return {"action": _command_segment(subject, given, op)}
    if op == "secured_details_request":
        return {"request": secured_details_request(given["uuid_action"])}
    if op == "bell_active":
        return {"results": [bell_active(value) for value in given["values"]]}
    return _resolve_stream_url_case(given)


def _resolve_stream_url_case(given: dict[str, Any]) -> dict[str, Any]:
    """Resolve the placeholders with the transport's own host shape."""
    details = SecuredDetails(stream_url=given["template"])
    parts = StreamAddressParts(
        resolved_ip=given["ip"],
        remote_host=dyndns_host(given["ip"], given["serial"], given["cloud_domain"]),
        remote_port=given["port"],
    )
    return {"url": Intercom.resolve_stream_url(details, parts)}


def _command_segment(subject: Any, given: dict[str, Any], op: str) -> Any:
    """Build the action segment one command vector asks for."""
    if op == "command_answer":
        return subject.answer_command()
    if op == "command_mute":
        return subject.mute_command(muted=given["muted"])
    if op == "command_tts":
        return subject.play_answer_command(given["index"])
    return subject.outputs[0].pulse_command


# -------------------------------------------------------------------------------------------
# Bell, stamps and outputs
# -------------------------------------------------------------------------------------------


def test_bell_threshold_is_one_constant() -> None:
    """The ringing threshold is the single flip point of LC-A.10-6 [I]."""
    assert BELL_RINGING_THRESHOLD == 0.5
    assert bell_active(0) is False
    assert bell_active("0") is False
    assert bell_active(1) is True
    assert bell_active(0.5) is True
    assert bell_active(0.49) is False


@pytest.mark.parametrize("junk", [None, "", "ringing", {}, True])
def test_bell_junk_is_no_information(junk: object) -> None:
    """An unreadable bell value is *no information*, so a falsy read clears ringing."""
    assert bell_active(junk) is None
    assert Intercom.bell_active(junk) is None
    assert IntercomV2.bell_active(junk) is None


def test_last_bell_events_keep_the_raw_order() -> None:
    """Stamps stay as delivered, in order, with no timezone invented [D §Intercom 3510-3513]."""
    stamps = "20151001074904|20151001075008|20151008171552"
    assert parse_last_bell_events(stamps) == ("20151001074904", "20151001075008", "20151008171552")
    assert Intercom.last_bell_events(stamps) == parse_last_bell_events(stamps)


def test_a_bell_member_must_be_digits_as_well_as_long() -> None:
    """A fourteen-character member that is not all digits is malformed [D §Intercom 3510-3513]."""
    assert parse_last_bell_events("2015100107490X") == ()
    assert parse_last_bell_events("2015100107490X|20151001074904") == ("20151001074904",)
    assert parse_last_bell_events("20151301074904") == ()


def test_last_bell_events_drop_malformed_members() -> None:
    """Malformed members are dropped; an unusable payload is the empty list."""
    assert parse_last_bell_events("20151001074904|junk|20151301074904|123") == ("20151001074904",)
    assert parse_last_bell_events("") == ()
    assert parse_last_bell_events(None) == ()
    assert parse_last_bell_events(20151001074904) == ()


def test_outputs_match_on_the_wire_type() -> None:
    """Outputs resolve without waiting for any other control class to load."""
    subject = control(
        "Intercom",
        subs={
            "act/0": pushbutton("act/0"),
            "act/1": pushbutton("act/1", name="Strike"),
            "relay": make_control("Relay", uuid_action="act/relay"),
        },
    )
    assert subject.outputs == (
        IntercomOutput(uuid_action="act/0", name="Demo Output", active_state_uuid="active-uuid"),
        IntercomOutput(uuid_action="act/1", name="Strike", active_state_uuid="active-uuid"),
    )
    assert subject.outputs[0].pulse_command == "pulse"
    assert control("IntercomV2", subs={"act/0": pushbutton("act/0", active=None)}).outputs == (
        IntercomOutput(uuid_action="act/0", name="Demo Output", active_state_uuid=None),
    )
    assert control("Intercom").outputs == ()


def test_an_output_after_another_kind_is_still_found() -> None:
    """A sub-control of another type is skipped, it does not end the scan."""
    mixed = control(
        "Intercom", subs={"relay": make_control("Relay", uuid_action="act/relay"), "late": pushbutton("act/late")}
    )
    assert [output.uuid_action for output in mixed.outputs] == ["act/late"]


def test_stores_bell_images_reads_the_detail() -> None:
    """``details.lastBellEventImages`` says whether images are fetchable [D §Intercom 3460-3463]."""
    assert control("Intercom", details={"lastBellEventImages": True}).stores_bell_images is True
    assert control("Intercom", details={"lastBellEventImages": False}).stores_bell_images is False
    assert control("Intercom").stores_bell_images is False


# -------------------------------------------------------------------------------------------
# Commands
# -------------------------------------------------------------------------------------------


def test_answer_and_mute_words() -> None:
    """``answer`` deactivates the bell; ``mute/1`` and ``mute/0`` are the v2 pair."""
    assert control("Intercom").answer_command() == "answer"
    assert control("IntercomV2").answer_command() == "answer"
    assert control("IntercomV2").mute_command(muted=True) == "mute/1"
    assert control("IntercomV2").mute_command(muted=False) == "mute/0"


def test_play_answer_index_is_an_enumeration() -> None:
    """An index that names no answer refuses before the wire."""
    subject = control("IntercomV2")
    assert subject.play_answer_command(0) == "playTts/0"
    assert subject.play_answer_command("2") == "playTts/2"
    for bad in (-1, 1.5, "two", None):
        with pytest.raises(LoxoneArgumentError) as excinfo:
            subject.play_answer_command(bad)
        assert excinfo.value.reason == "argument_out_of_range"


def test_v2_device_state_and_mute_decoders() -> None:
    """``deviceState`` decodes by table; 0 genuinely *is* unknown [D §IntercomV2 3591-3595]."""
    assert IntercomV2.device_state(0) is IntercomDeviceState.UNKNOWN
    assert IntercomV2.device_state(1) is IntercomDeviceState.OK
    assert IntercomV2.device_state(2) is IntercomDeviceState.REBOOTING
    assert IntercomV2.device_state(3) is IntercomDeviceState.INITIALIZING
    assert IntercomV2.device_state(9) is IntercomDeviceState.UNKNOWN
    assert IntercomV2.device_state("x") is None
    assert IntercomV2.muted(0) is False
    assert IntercomV2.muted(1) is True
    assert IntercomV2.muted(None) is None


def test_v2_address_state_and_direct_stream() -> None:
    """The direct stream path is its own constant [X — LC-A.10-6]."""
    subject = control("IntercomV2", states={"address": "addr"})
    assert subject.address_state_uuid == "addr"
    assert control("IntercomV2").address_state_uuid is None
    assert IntercomV2.stream_url_from_address(DEMO_IP) == f"http://{DEMO_IP}/mjpg/video.mjpg"


@pytest.mark.parametrize(
    "payload",
    [
        '["Welcome", "Come back later"]',
        ["Welcome", "Come back later"],
        {"answers": ["Welcome", "Come back later"]},
        [{"answer": "Welcome"}, {"text": "Come back later"}],
    ],
)
def test_v2_answers_accept_the_documented_and_tolerated_shapes(payload: object) -> None:
    """Every delivered shape yields the same two texts [I — LC-A.10-6]."""
    assert v2_with_answers(payload) == ("Welcome", "Come back later")


def test_v2_answers_yield_nothing_for_uuid_only_entries() -> None:
    """A uuid-only entry carries no text; a plain string is one answer."""
    uuid_entry = "5b16ec14-5ff5-ebd9-4c9e133282990e92"
    assert v2_with_answers([uuid_entry, "Hello"]) == ("Hello",)
    assert v2_with_answers("Hello there") == ("Hello there",)
    assert v2_with_answers("[broken") == ("[broken",)
    assert v2_with_answers({"value": "Only"}) == ("Only",)
    assert v2_with_answers("") == ()
    assert v2_with_answers([{"uuid": uuid_entry}]) == ()
    assert v2_with_answers(uuid_entry) == (), "a states-map uuid is not an answer payload (L-M15)"


def test_v2_answers_take_the_state_value_the_session_delivers() -> None:
    """The subscriber's argument is a ``StateValue``; its ``value`` is the payload.

    Finding P.11b-9: feeding a real text-table delivery through the session
    dispatch gave subscribers a ``StateValue``, and passing *that* to
    ``answers`` returned ``()`` while its ``.value`` decoded both answers — a
    seam a caller would have to know about. Both spellings now decode the
    same, so ``subscribe(answers_state_uuid, intercom.answers)`` works.
    """
    state = StateValue(value='["Welcome", "Come back later"]', ts=TS, confirmed=True)
    assert IntercomV2.answers(state) == ("Welcome", "Come back later")
    assert IntercomV2.answers(state) == IntercomV2.answers(state.value)
    number = StateValue(value=0.0, ts=TS, confirmed=True)
    assert IntercomV2.answers(number) == (), "a state that carries no answer text yields nothing"


def _subscribe_to_answers(
    client: MiniserverSession, intercom: IntercomV2, show: Callable[[tuple[str, ...]], None]
) -> None:
    """The subscription example of :meth:`IntercomV2.answers`, verbatim; strict mypy checks it here."""
    uuid = intercom.answers_state_uuid
    if uuid is not None:

        def on_answers(state: StateValue) -> None:
            show(intercom.answers(state))

        client.subscribe(uuid, on_answers)


class _Subscriptions:
    """The push API's ``subscribe`` and its CG-1 delivery: call, await an awaitable, ignore a return."""

    def __init__(self) -> None:
        self.callbacks: dict[str, list[Callable[[StateValue], None | Awaitable[None]]]] = {}

    def subscribe(self, uuid: str, cb: Callable[[StateValue], None | Awaitable[None]]) -> Unsubscribe:
        self.callbacks.setdefault(uuid, []).append(cb)
        return lambda: None

    def deliver(self, uuid: str, state: StateValue) -> None:
        for callback in self.callbacks.get(uuid, []):
            assert callback(state) is None, "a synchronous subscriber's return value is discarded"


def _literal_block(docstring: str) -> str:
    """Return the first ``::`` literal block of a cleaned docstring, dedented."""
    _, _, after = docstring.partition("::\n")
    block: list[str] = []
    for line in after.splitlines():
        if line and not line.startswith(" "):
            break
        block.append(line)
    return textwrap.dedent("\n".join(block)).strip()


def test_the_published_answers_example_is_the_one_that_runs() -> None:
    """The docstring example narrows the uuid and consumes the decoded tuple (review P.11b item 6).

    The old example, ``client.subscribe(intercom.answers_state_uuid,
    intercom.answers)``, failed strict mypy twice — an optional uuid and a
    callback returning a tuple — and the dispatcher ignores what a
    synchronous callback returns, so the decoded answers went nowhere. The
    example in the docstring is now the body of :func:`_subscribe_to_answers`
    (which the strict mypy gate checks), and running it hands the decoded
    answers to the caller. Receipt on the text table stays the open
    **LC-A.10-6**.
    """
    example_lines = _literal_block(inspect.getdoc(IntercomV2.answers) or "")
    source = textwrap.dedent(inspect.getsource(_subscribe_to_answers))
    body = textwrap.dedent(source.split('"""', 2)[2]).strip()
    assert example_lines == body

    uuid_value = "5b16ec14-5ff5-ebd9-4c9e133282990e92"
    intercom = control("IntercomV2", states={"answers": uuid_value})
    assert isinstance(intercom, IntercomV2)
    subscriptions = _Subscriptions()
    shown: list[tuple[str, ...]] = []
    _subscribe_to_answers(cast("MiniserverSession", subscriptions), intercom, shown.append)
    subscriptions.deliver(uuid_value, StateValue(value='["Welcome", "Come back later"]', ts=TS, confirmed=True))
    assert shown == [("Welcome", "Come back later")]

    without = control("IntercomV2")
    nothing = _Subscriptions()
    _subscribe_to_answers(cast("MiniserverSession", nothing), without, shown.append)
    assert nothing.callbacks == {}, "no answers state, no subscription"


def test_answers_state_uuid_names_the_live_state() -> None:
    """The control exposes the uuid of the answers state, not a payload
    (finding L-M15; [D §IntercomV2 3581-3582])."""
    uuid_value = "5b16ec14-5ff5-ebd9-4c9e133282990e92"
    assert control("IntercomV2", states={"answers": uuid_value}).answers_state_uuid == uuid_value
    assert control("IntercomV2", states={"answers": ""}).answers_state_uuid is None
    assert control("IntercomV2").answers_state_uuid is None


# -------------------------------------------------------------------------------------------
# Secured details
# -------------------------------------------------------------------------------------------


def test_secured_details_request_is_one_fixed_word() -> None:
    """The request is the documented read at the control address [D §Secured Details 933-935]."""
    assert INTERCOM_SECURED_DETAILS_ACTION == "securedDetails"
    assert secured_details_request(DEMO_UUID) == f"jdev/sps/io/{DEMO_UUID}/securedDetails"
    assert Intercom.secured_details_request(DEMO_UUID) == secured_details_request(DEMO_UUID)


def _reply() -> dict[str, Any]:
    """A v1-shaped secured-details reply with synthetic credentials."""
    return {
        "videoInfo": {
            "streamUrl": "https://remoteConnect/cgi-bin/viewer/video.jpg",
            "alertImage": "/cgi-bin/alertImage.jpg",
            "user": FAKE_VIEWER_NAME,
            "pass": FAKE_VIEWER_TEXT,
        },
        "audioInfo": {"host": FAKE_SIP_HOST, "user": FAKE_STREAM_LABEL, "pass": FAKE_VIEWER_TEXT},
    }


def test_parse_secured_details_keeps_the_public_fields() -> None:
    """The stream, alert image and SIP host are the fields a consumer may show."""
    details = parse_secured_details(_reply())
    assert details is not None
    assert details.stream_url.startswith("https://remoteConnect")
    assert details.alert_image == "/cgi-bin/alertImage.jpg"
    assert details.sip_host == FAKE_SIP_HOST
    assert details.has_video_credentials is True
    assert details.has_audio_credentials is True


def test_credentials_are_only_behind_the_accessor() -> None:
    """The pair never enters ``repr``/``str`` or equality [S — access-security §Credentials]."""
    details = parse_secured_details(json.dumps(_reply()))
    assert details is not None
    assert FAKE_VIEWER_TEXT not in repr(details)
    assert FAKE_VIEWER_TEXT not in str(details)
    assert FAKE_VIEWER_NAME not in repr(details)
    assert details.credential("video") == (FAKE_VIEWER_NAME, FAKE_VIEWER_TEXT)
    assert details.credential("audio") == (FAKE_STREAM_LABEL, FAKE_VIEWER_TEXT)
    assert Intercom.parse_secured_details(json.dumps(_reply())) == details


def test_equality_ignores_the_credential_fields() -> None:
    """Two records with the same public text are equal whether or not they carry credentials."""
    loaded = parse_secured_details(_reply())
    assert loaded is not None
    bare = SecuredDetails(stream_url=loaded.stream_url, alert_image=loaded.alert_image, sip_host=loaded.sip_host)
    assert loaded == bare
    assert loaded != SecuredDetails(stream_url="https://host/other")


def test_credential_channel_refuses_a_typo() -> None:
    """An unknown channel refuses instead of returning the other pair."""
    details = SecuredDetails()
    assert details.has_video_credentials is False
    assert details.has_audio_credentials is False
    assert details.credential("video") == ("", "")
    with pytest.raises(LoxoneArgumentError) as excinfo:
        details.credential("stream")
    assert excinfo.value.reason == "argument_out_of_range"


def test_parse_secured_details_accepts_the_unwrapped_guess() -> None:
    """A payload with a top-level streamUrl and no wrapper *is* the video info [I]."""
    details = parse_secured_details({"streamUrl": "http://192.0.2.1/mjpg/video.mjpg", "user": FAKE_VIEWER_NAME})
    assert details is not None
    assert details.stream_url == "http://192.0.2.1/mjpg/video.mjpg"
    assert details.sip_host == ""
    assert details.has_audio_credentials is False


def test_parse_secured_details_accepts_the_sessions_read_only_mapping() -> None:
    """``secured_details()`` answers a read-only mapping; feeding it back is the documented
    composition (WP-B.22 found the parser refused exactly that shape)."""
    details = parse_secured_details(MappingProxyType(_reply()))
    assert details is not None
    assert details.stream_url.startswith("https://remoteConnect")
    assert details.alert_image == "/cgi-bin/alertImage.jpg"
    assert details.credential("video") == (FAKE_VIEWER_NAME, FAKE_VIEWER_TEXT)


def test_parse_secured_details_reads_read_only_sections() -> None:
    """A read-only mapping inside the reply (each section) is a section, not an empty one."""
    reply = {section: MappingProxyType(body) for section, body in _reply().items()}
    details = parse_secured_details(reply)
    assert details is not None
    assert details.stream_url.startswith("https://remoteConnect")
    assert details.sip_host == FAKE_SIP_HOST
    assert details.credential("video") == (FAKE_VIEWER_NAME, FAKE_VIEWER_TEXT)


@pytest.mark.parametrize("junk", ['{"a": 1}', {"videoInfo": "junk"}, {"audioInfo": 5}])
def test_parse_secured_details_tolerates_bad_sections(junk: object) -> None:
    """A section that is not an object is absent, not an error."""
    details = parse_secured_details(junk)
    assert details is not None
    assert details.stream_url == ""


@pytest.mark.parametrize("empty", [None, "", "   "])
def test_parse_secured_details_reports_nothing_for_no_payload(empty: object) -> None:
    """An absent payload is *no information*."""
    assert parse_secured_details(empty) is None


@pytest.mark.parametrize("not_object", ["[]", '"text"', "5", '[{"a": 1}]', 5, ["a"]])
def test_parse_secured_details_refuses_a_non_object(not_object: object) -> None:
    """A reply that is not a JSON object refuses with the documented word [README]."""
    with pytest.raises(LoxoneProtocolError) as excinfo:
        parse_secured_details(not_object)
    assert excinfo.value.reason == "not_an_object"


def test_stream_url_placeholders_use_the_adopted_domain() -> None:
    """``remoteConnect`` carries the adopted data-centre domain, never a suffix."""
    details = SecuredDetails(stream_url="https://remoteConnect/cgi-bin/viewer/video.jpg")
    parts = StreamAddressParts(
        resolved_ip=DEMO_IP,
        remote_host=dyndns_host(DEMO_IP, DEMO_SERIAL, DEMO_DOMAIN),
        remote_port=443,
    )
    resolved = details.resolve_stream_url(parts)
    assert (
        resolved
        == f"https://{DEMO_IP.replace('.', '-')}.{DEMO_SERIAL}.dyndns.{DEMO_DOMAIN}:443/cgi-bin/viewer/video.jpg"
    )
    assert "loxonecloud.com" not in resolved


def test_stream_url_cloud_dns_placeholder_uses_the_resolved_ip() -> None:
    """``cloudDNS`` becomes the resolved Miniserver address [D §Intercom 3480-3481]."""
    details = SecuredDetails(stream_url="http://cloudDNS/cgi-bin/snapshot.jpg")
    assert (
        details.resolve_stream_url(StreamAddressParts(resolved_ip=DEMO_IP)) == f"http://{DEMO_IP}/cgi-bin/snapshot.jpg"
    )


def test_stream_url_without_a_port_carries_the_host_alone() -> None:
    """A lookup that returned no port does not invent a colon."""
    details = SecuredDetails(stream_url="https://remoteConnect/stream")
    resolved = details.resolve_stream_url(StreamAddressParts(remote_host="host.example.invalid"))
    assert resolved == "https://host.example.invalid/stream"


def test_no_placeholder_survives_a_resolve() -> None:
    """Both placeholders in one URL are replaced."""
    details = SecuredDetails(stream_url="https://remoteConnect/x?dns=cloudDNS")
    resolved = details.resolve_stream_url(
        StreamAddressParts(resolved_ip=DEMO_IP, remote_host="h.invalid", remote_port=1)
    )
    assert "remoteConnect" not in resolved
    assert "cloudDNS" not in resolved


# -------------------------------------------------------------------------------------------
# Registration and the frozen surface
# -------------------------------------------------------------------------------------------


def test_module_registers_the_intercom_types() -> None:
    """Importing the module is what makes its types resolvable."""
    assert {cls.loxone_type for cls in TYPES} == {"Intercom", "IntercomV2"}
    assert {"Intercom", "IntercomV2"} == INTERCOM_TYPES
    for cls in TYPES:
        assert CONTROL_TYPES[cls.loxone_type] is cls
    assert issubclass(Intercom, Control)
    assert issubclass(IntercomV2, Control)


def test_no_intercom_builder_takes_a_credential() -> None:
    """Builders stay code-free; only the secured-details read carries credentials."""
    subject = control("IntercomV2", secured=True)
    for name in ("answer_command", "mute_command", "play_answer_command"):
        taken = set(inspect.signature(getattr(subject, name)).parameters)
        assert taken.isdisjoint({"code", "password", "user", "pass", "hash"})


# -------------------------------------------------------------------------------------------
# Properties (RUN-R.3 step 3)
# -------------------------------------------------------------------------------------------


@given(st.one_of(st.none(), st.booleans(), st.integers(), st.floats(), st.text(), st.lists(st.text())))
def test_readers_never_raise_on_an_arbitrary_payload(value: object) -> None:
    """Every reader of this module reports *no information* instead of raising."""
    ringing = bell_active(value)
    assert ringing is None or isinstance(ringing, bool)
    assert isinstance(parse_last_bell_events(value), tuple)
    assert IntercomV2.device_state(value) is None or isinstance(IntercomV2.device_state(value), IntercomDeviceState)
    muted = IntercomV2.muted(value)
    assert muted is None or isinstance(muted, bool)


@given(
    st.one_of(
        st.none(), st.text(), st.lists(st.text(max_size=4)), st.dictionaries(st.text(max_size=4), st.text(max_size=4))
    )
)
def test_bell_events_never_raise_and_only_emit_stamps(payload: object) -> None:
    """Any payload becomes zero or more 14-digit stamps."""
    events = parse_last_bell_events(payload)
    assert all(len(event) == 14 and event.isdigit() for event in events)


@given(st.one_of(st.text(max_size=40), st.integers(), st.none(), st.lists(st.integers())))
def test_only_the_protocol_error_escapes_the_secured_details_read(payload: object) -> None:
    """A reply is either no information, a record, or the documented refusal."""
    outcome, value = _read_secured_details(payload)
    assert outcome in {"ok", "refused"}
    if outcome == "refused":
        assert value == "not_an_object"
    else:
        assert value is None or isinstance(value, SecuredDetails)


def _read_secured_details(payload: object) -> tuple[str, Any]:
    """Return ``(outcome, value)`` for one secured-details payload."""
    try:
        return "ok", parse_secured_details(payload)
    except LoxoneProtocolError as error:
        return "refused", error.reason


@given(st.text(max_size=60), st.one_of(st.none(), st.integers()))
def test_resolving_a_stream_url_keeps_it_a_url(template: str, port: int | None) -> None:
    """Resolving never raises and never leaves a placeholder behind."""
    details = SecuredDetails(stream_url=template)
    resolved = details.resolve_stream_url(
        StreamAddressParts(resolved_ip="192.0.2.1", remote_host="h.invalid", remote_port=port)
    )
    assert "remoteConnect" not in resolved
    assert "cloudDNS" not in resolved


# -------------------------------------------------------------------------------------------
# Reading edges the vectors do not reach (mutation baseline, RUN-R.3 step 3)
# -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("not_a_finite_number", [float("inf"), float("-inf"), float("nan")])
def test_an_infinite_number_is_no_information(not_a_finite_number: float) -> None:
    """A streamed value that is not finite decodes as *no information*, never as ringing."""
    assert bell_active(not_a_finite_number) is None
    assert IntercomV2.muted(not_a_finite_number) is None
    assert IntercomV2.device_state(not_a_finite_number) is None


@pytest.mark.parametrize(("reader", "raw", "expected"), [("Intercom", 1, True), ("IntercomV2", 0, False)])
def test_the_class_readers_pass_their_value_through(reader: str, raw: object, expected: object) -> None:
    """The class-level decoders forward the value, they do not discard it."""
    cls: Any = {"Intercom": Intercom, "IntercomV2": IntercomV2}[reader]
    assert cls.bell_active(raw) is expected


def test_a_video_section_wins_over_a_top_level_stream_url() -> None:
    """The wrapped reply is read from its section; the unwrap is only for an empty one."""
    details = parse_secured_details(
        {"videoInfo": {"streamUrl": "https://section/stream"}, "streamUrl": "https://top/stream"}
    )
    assert details is not None
    assert details.stream_url == "https://section/stream"


def test_an_object_delivered_as_text_is_parsed() -> None:
    """Answer text that arrives as a JSON object string is parsed, not echoed."""
    assert v2_with_answers('{"answer": "Hi"}') == ("Hi",)
    assert v2_with_answers("{not json") == ("{not json",)


def test_an_answer_text_must_be_text() -> None:
    """A non-text answer field carries no text and is skipped, not coerced."""
    assert v2_with_answers([{"answer": 5}, "ok"]) == ("ok",)


def test_only_the_id_shape_is_dropped_from_the_answers() -> None:
    """An entry is an id only when every group is hex of the documented width [structure §SR-4.3]."""
    hex_id = "5b16ec14-5ff5-ebd9-4c9e133282990e92"
    wrong_shape = "zzzzzzzz-1234-5678-9012345678901234"
    assert v2_with_answers([hex_id, wrong_shape]) == (wrong_shape,)


# ---------------------------------------------------------------------------------
# No serialisation path and no repr prints a secured-details credential
# ---------------------------------------------------------------------------------

#: Repro values: the pair sits in the channel fields *and* in the stream URL userinfo.
CAM_USER = "camuser"
CAM_PASS = "camsecret"  # noqa: S105 - a synthetic stream credential the test hunts for
SIP_USER = "sipuser"
SIP_PASS = "sipsecret"  # noqa: S105 - a synthetic SIP credential the test hunts for
CAM_STREAM_URL = f"http://{CAM_USER}:{CAM_PASS}@192.0.2.9/v"


def _credential_bearing_reply() -> dict[str, Any]:
    """A reply with credentials in the pair *and* in the URL."""
    return {
        "videoInfo": {"streamUrl": CAM_STREAM_URL, "user": CAM_USER, "pass": CAM_PASS},
        "audioInfo": {"host": FAKE_SIP_HOST, "user": SIP_USER, "pass": SIP_PASS},
    }


def _secrets() -> tuple[str, ...]:
    """Every credential text the reply carries."""
    return (CAM_USER, CAM_PASS, SIP_USER, SIP_PASS, CAM_STREAM_URL, FAKE_SIP_HOST)


@pytest.mark.parametrize("redact", [False, True, None])
def test_secured_details_is_never_serialised(redact: bool | None) -> None:  # noqa: FBT001
    """``to_jsonable`` refuses the record in both modes: a redaction of it does not exist [SR-7.4]."""
    details = parse_secured_details(_credential_bearing_reply())
    assert details is not None
    with pytest.raises(TypeError, match="never serialised") as excinfo:
        to_jsonable(details, redact=redact)
    for secret in _secrets():
        assert secret not in str(excinfo.value)


def test_redacted_payload_refuses_secured_details_too() -> None:
    """``redacted_payload`` is the documented safe path — here it must refuse, not mask."""
    details = parse_secured_details(_credential_bearing_reply())
    assert details is not None
    with pytest.raises(TypeError, match="never serialised") as excinfo:
        redacted_payload(details)
    for secret in _secrets():
        assert secret not in str(excinfo.value)


def test_channel_credentials_are_never_serialised_either() -> None:
    """The pair itself refuses both modes, not only when reached through the record."""
    details = parse_secured_details(_credential_bearing_reply())
    assert details is not None
    for channel in (details._video, details._audio):  # noqa: SLF001 - the owner check is the subject
        with pytest.raises(TypeError, match="never serialised") as excinfo:
            redacted_payload(channel)
        for secret in _secrets():
            assert secret not in str(excinfo.value)


def test_channel_credentials_repr_is_masked() -> None:
    """The pair's repr names both fields and prints neither value (AGENTS rule 2)."""
    details = parse_secured_details(_credential_bearing_reply())
    assert details is not None
    for channel in (details._video, details._audio):  # noqa: SLF001 - the repr is the subject
        text = repr(channel)
        assert text.startswith("_ChannelCredentials(user='***', password='***')")
        for secret in _secrets():
            assert secret not in text


def test_secured_details_repr_hides_the_addresses() -> None:
    """The stream URL can carry credentials in its userinfo, so no address is printed either."""
    details = parse_secured_details(_credential_bearing_reply())
    assert details is not None
    text = repr(details) + str(details)
    assert text.startswith("SecuredDetails(")
    for secret in _secrets():
        assert secret not in text
    assert "192.0.2.9" not in text
