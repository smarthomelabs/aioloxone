"""The HTTP half of the fake_miniserver: bootstrap endpoints, command URLs, error shapes.

Everything here talks to the running fake_miniserver with a plain ``aiohttp`` session and
parses the reply with :func:`aioloxone.protocol.ll.parse_ll`, the function the
transport uses — so a wrong reply *shape* (not just a wrong value) fails.
"""

from __future__ import annotations

import base64
import json
from datetime import datetime
from typing import TYPE_CHECKING, Final
from xml.etree import ElementTree as ET

import aiohttp

from aioloxone.protocol.crypto import load_miniserver_public_key
from aioloxone.protocol.ll import BareJson, HtmlError, LLResponse, ParsedReply, parse_ll
from aioloxone.testing import (
    SWITCH_ACTION_UUID,
    SWITCH_STATE_UUID,
    SWITCH_UUID,
    AuthMode,
    FakeMiniserverConfig,
    Fault,
    default_structure,
)

if TYPE_CHECKING:
    from aioloxone.testing import FakeMiniserver, FakeMiniserverFactory


async def _fetch(device: FakeMiniserver, path: str) -> str:
    """GET one path and hand back the raw body."""
    async with aiohttp.ClientSession() as session, session.get(f"{device.url}{path}") as response:
        return await response.text()


async def _get(device: FakeMiniserver, path: str) -> ParsedReply:
    """GET one path and parse the reply the way the library would."""
    return parse_ll(await _fetch(device, path))


async def test_api_key_carries_the_bootstrap_fields(fake_miniserver: FakeMiniserver) -> None:
    """[O R4 §2.4] ``/jdev/cfg/apiKey`` answers the object the config flow reads.

    An object payload means the lowercase ``code`` dialect [O], which is what
    the structure-file fetch and the config flow rely on.
    """
    reply = await _get(fake_miniserver, "/jdev/cfg/apiKey")
    assert isinstance(reply, LLResponse)
    assert reply.dialect.name == "LOWER_CODE_OBJECT"
    value = reply.value
    assert isinstance(value, dict)
    assert value["snr"] == "TEST-FAKE-0001"
    assert value["Version"] == "17.0.9.42"
    int(str(value["key"]), 16)  # the API key is hex
    assert value["httpsStatus"] == "valid"
    assert value["local"] is True
    assert value["isInTrust"] is True


async def test_cfg_api_reports_api_version_and_event_slots(fake_miniserver: FakeMiniserver) -> None:
    """[O R4 §2.4] ``/jdev/cfg/api`` is the api-version and event-slot probe."""
    reply = await _get(fake_miniserver, "/jdev/cfg/api")
    assert isinstance(reply, LLResponse)
    value = reply.value
    assert isinstance(value, dict)
    assert value["Loxone::Version"] == "10.2.0.1"
    assert value["hasEventSlots"] is True


async def test_public_key_is_spki_the_crypto_layer_accepts(fake_miniserver: FakeMiniserver) -> None:
    """[O R4 §2.4] the key is base64 SPKI between CERTIFICATE markers."""
    reply = await _get(fake_miniserver, "/jdev/sys/getPublicKey")
    assert isinstance(reply, LLResponse)
    pem = str(reply.value)
    assert pem.startswith("-----BEGIN CERTIFICATE-----")
    assert pem.rstrip().endswith("-----END CERTIFICATE-----")
    assert load_miniserver_public_key(pem).key_size >= 2048


async def test_sys_info_is_xml_with_the_documented_children(fake_miniserver: FakeMiniserver) -> None:
    """[D v16.0 §16, R4 §2.12] ``/jdev/sys/info`` answers status XML, not LL."""
    assert isinstance(await _get(fake_miniserver, "/jdev/sys/info"), HtmlError)  # XML is not JSON
    # S314: the document is the fake_miniserver's own XML, and defusedxml is not a
    # dependency of this repository.
    root = ET.fromstring(await _fetch(fake_miniserver, "/jdev/sys/info"))  # noqa: S314
    assert root.tag == "information"
    names = {child.tag for child in root.iter()}
    assert {"about", "status"} <= names
    assert {"Version", "ContentVersion", "Boot", "Load", "IP", "Name"} <= names
    assert {"WatchdogWarnings", "RebootReason", "SDerrors", "MaxHeap"} <= names
    assert root.findtext("about/Name") == "FakeMiniserver"
    assert root.findtext("about/Serial") == "TEST-FAKE-0001"


async def test_structure_is_the_synthetic_document_with_a_stamp(fake_miniserver: FakeMiniserver) -> None:
    """The structure ships with a ``lastModified`` the version probe repeats."""
    document = json.loads(await _fetch(fake_miniserver, "/data/LoxAPP3.json"))
    assert document["lastModified"] == fake_miniserver.last_modified
    switch = document["controls"][SWITCH_UUID]
    assert switch["type"] == "Switch"
    assert switch["uuidAction"] == SWITCH_ACTION_UUID
    assert switch["states"]["value"] == SWITCH_STATE_UUID
    assert document["msInfo"]["serialNr"] == "TEST-FAKE-0001"


async def test_lox_app_version_is_bare_json_on_both_paths(fake_miniserver: FakeMiniserver) -> None:
    """[O] the version probe has no ``LL`` envelope, on either URL."""
    for path in ("/data/LoxAPPversion3.json", "/jdev/sps/LoxAPPversion3"):
        reply = await _get(fake_miniserver, path)
        assert isinstance(reply, BareJson), path
        assert reply.data["Loxone::Version"] == fake_miniserver.last_modified


async def test_home_http_answers_the_state_map(fake_miniserver: FakeMiniserver) -> None:
    """``/jdev/sps/home`` is the non-pushing read path for states."""
    reply = await _get(fake_miniserver, "/jdev/sps/home")
    assert isinstance(reply, LLResponse)
    value = reply.value
    assert isinstance(value, dict)
    assert value[SWITCH_STATE_UUID] == 0.0


async def test_http_write_is_visible_on_read_back(fake_miniserver: FakeMiniserver) -> None:
    """A command URL changes state only when an echo rule is registered for it.

    Hard rule 7: the ``Code 200`` reply proves nothing, so the assertion is on
    the state read back afterwards.
    """
    fake_miniserver.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID)
    write = await _get(fake_miniserver, f"/jdev/sps/io/{SWITCH_ACTION_UUID}/on")
    assert isinstance(write, LLResponse)
    assert write.code == 200
    states = await _get(fake_miniserver, "/jdev/sps/home")
    assert isinstance(states, LLResponse)
    assert isinstance(states.value, dict)
    assert states.value[SWITCH_STATE_UUID] == 1.0
    # Both calls are commands, so both are in the log, oldest first.
    assert [record.command for record in fake_miniserver.sent] == [
        f"jdev/sps/io/{SWITCH_ACTION_UUID}/on",
        "jdev/sps/home",
    ]
    assert [record.transport for record in fake_miniserver.sent] == ["http", "http"]


async def test_unknown_command_answers_the_zero_trap(fake_miniserver: FakeMiniserver) -> None:
    """[O R4 §2.8] an unknown *command* is ``Code 200`` with ``"0"``."""
    reply = await _get(fake_miniserver, "/jdev/sps/io/no-such-uuid/on")
    assert isinstance(reply, LLResponse)
    assert (reply.code, reply.value) == (200, "0")


async def test_unknown_route_answers_html_not_ll(fake_miniserver: FakeMiniserver) -> None:
    """[O R4 §2.8] an unknown *route* answers an HTML error page with no ``LL``."""
    for path in ("/jdev/cfg/nonsense", "/data/nope.json"):
        reply = await _get(fake_miniserver, path)
        assert isinstance(reply, HtmlError), path
        assert reply.code == 404


async def test_post_is_refused(fake_miniserver: FakeMiniserver) -> None:
    """[O R4 §2.1] the protocol is GET and websocket only."""
    async with aiohttp.ClientSession() as session, session.post(f"{fake_miniserver.url}/jdev/sps/io/x/on") as response:
        assert response.status == 501


async def test_plain_getjwt_is_declined_over_http_too(fake_miniserver: FakeMiniserver) -> None:
    """[D p. 30] the encrypted-only rule belongs to the command engine, not the socket."""
    reply = await _get(fake_miniserver, "/jdev/sys/getjwt/deadbeef/loxone/4/client-uuid/aioloxone")
    assert isinstance(reply, LLResponse)
    assert reply.code == 400


async def test_listening_probe_answers_a_slot_list(fake_miniserver: FakeMiniserver) -> None:
    """[R fork] the fork asks ``io/listening`` before trusting event slots."""
    reply = await _get(fake_miniserver, "/jdev/sps/io/listening")
    assert isinstance(reply, LLResponse)
    assert reply.value == "[]"  # a list payload travels as a string, Code dialect [O]
    assert reply.dialect.name == "UPPER_CODE_STRING"


#: Every route the fake guards with HTTP Basic when ``auth_mode=BASIC``.  The
#: catch-all ``/jdev/...`` and ``/data/...`` routes are deliberately *not* in the
#: list: an unknown route answers an HTML 404 whatever the credentials are.
GUARDED_PATHS: Final = (
    "/jdev/cfg/apiKey",
    "/jdev/cfg/api",
    "/jdev/sys/getPublicKey",
    "/jdev/sys/info",
    "/data/LoxAPP3.json",
    "/data/LoxAPPversion3.json",
    "/jdev/sps/LoxAPPversion3",
    "/jdev/sps/home",
    "/jdev/sps/io/listening",
    f"/jdev/sps/io/{SWITCH_ACTION_UUID}/on",
    "/jdev/sps/something-the-router-does-not-know",
    "/jdev/sys/neither-does-this",
)


async def test_basic_auth_guards_every_route(fake_miniserver_factory: FakeMiniserverFactory) -> None:
    """[design] knob: ``auth_mode=BASIC`` gates ``/jdev`` and ``/data``."""
    fake_miniserver = await fake_miniserver_factory.create(FakeMiniserverConfig(auth_mode=AuthMode.BASIC))
    async with aiohttp.ClientSession() as anonymous:
        for path in GUARDED_PATHS:
            async with anonymous.get(f"{fake_miniserver.url}{path}") as response:
                assert response.status == 401, path
                assert response.headers["WWW-Authenticate"].startswith("Basic realm=")
    headers = {"Authorization": aiohttp.encode_basic_auth("loxone", "fake-password")}
    async with aiohttp.ClientSession(headers=headers) as session:
        for path in GUARDED_PATHS:
            async with session.get(f"{fake_miniserver.url}{path}") as response:
                assert response.status == 200, path
    assert fake_miniserver.sent  # the guarded routes are commands, not just status pages


async def test_a_malformed_basic_header_refuses_like_a_wrong_one(
    fake_miniserver_factory: FakeMiniserverFactory,
) -> None:
    """Base64 that is not base64, or not text, is a refusal — never a crash."""
    fake_miniserver = await fake_miniserver_factory.create(FakeMiniserverConfig(auth_mode=AuthMode.BASIC))
    garbage = {"Authorization": "Basic not-base64-at-all!!"}
    undecodable = {"Authorization": f"Basic {base64.b64encode(b'\\xff\\xfe').decode()}"}
    async with aiohttp.ClientSession() as session:
        for headers in (garbage, undecodable):
            async with session.get(f"{fake_miniserver.url}/jdev/cfg/api", headers=headers) as response:
                assert response.status == 401, headers
    assert fake_miniserver.sent == ()


async def test_any_sps_path_is_a_command(fake_miniserver: FakeMiniserver) -> None:
    """``/jdev/sps/...`` the router has no handler for still reaches the engine.

    [D p. 33] the URL path *is* the command, so a route the kit does not model
    behaves like the unknown command it is: ``Code 200`` with ``"0"``, and a
    line in :attr:`FakeMiniserver.sent`.
    """
    reply = await _get(fake_miniserver, "/jdev/sps/something-the-router-does-not-know")
    assert isinstance(reply, LLResponse)
    assert (reply.code, reply.value) == (200, "0")
    assert fake_miniserver.sent[-1].command == "jdev/sps/something-the-router-does-not-know"


async def test_a_stamp_that_is_not_a_date_is_replaced_by_the_clock(
    fake_miniserver_factory: FakeMiniserverFactory,
) -> None:
    """``CHANGE_LAST_MODIFIED`` on a structure with a junk stamp still moves it on."""
    junk = "sometime last spring"
    fake = await fake_miniserver_factory.create(FakeMiniserverConfig(structure=default_structure(last_modified=junk)))
    fake.inject(Fault.CHANGE_LAST_MODIFIED)
    await _fetch(fake, "/data/LoxAPP3.json")

    assert fake.last_modified != junk
    datetime.fromisoformat(fake.last_modified)  # the fallback is a stamp a client can read


async def test_wrong_basic_credential_is_refused(fake_miniserver_factory: FakeMiniserverFactory) -> None:
    """A wrong HTTP credential does not reach the command engine."""
    fake_miniserver = await fake_miniserver_factory.create(FakeMiniserverConfig(auth_mode=AuthMode.BASIC))
    headers = {"Authorization": aiohttp.encode_basic_auth("loxone", "not-the-account-value")}
    async with (
        aiohttp.ClientSession(headers=headers) as session,
        session.get(f"{fake_miniserver.url}/jdev/cfg/api") as response,
    ):
        assert response.status == 401
    assert fake_miniserver.sent == ()
