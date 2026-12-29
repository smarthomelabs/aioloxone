"""The less travelled paths of one pass: redirects, refreshes, rotations, stray frames, defects.

Some tests here are white-box on purpose: they hand the receive pump a frame
directly (``_on_frame``, ``_route_text``) because no fake can send a frame that
addresses nothing, or one whose ``fenc`` value is garbage, on demand.
"""

# ruff: noqa: SLF001

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp
import pytest
from aiohttp import web

from aioloxone.contract import (
    Command,
    ConnectionState,
    DaytimerEntry,
    DaytimerEvent,
    TokenChanged,
    VerifySpec,
    WeatherEvent,
)
from aioloxone.errors import LoxoneConnectionError, LoxoneProtocolError, LoxoneTimeoutError
from aioloxone.protocol.commands import correlation_key
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.ll import BareJson, Dialect, HtmlError, LLResponse
from aioloxone.protocol.tables import DaytimerTableEntry, WeatherTableEntry
from aioloxone.testing import (
    DIMMER_VALUE_UUID,
    SECURED_ACTION_UUID,
    SWITCH_ACTION_UUID,
    SWITCH_STATE_UUID,
    FakeMiniserver,
    Fault,
    default_structure,
)
from aioloxone.testing.encoding import encode_daytimer_table, encode_header, encode_weather_table
from aioloxone.transport import session as session_module
from aioloxone.transport import tuning
from aioloxone.transport.session import _code_of, _describe, _leaves, _pass_error, _value_text
from aioloxone.transport.websocket import WebsocketChannel

from .conftest import STRUCTURE_FILE, ManualClock, eventually, make_client, spec_config

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")

DAYTIMER_UUID = "c0ffee20-0001-0002-0304050607080901"


async def _connected(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], **kw: Any) -> Any:
    client = make_client(fake, http, **kw)
    clients.append(client)
    await client.connect()
    await client.start_updates()
    return client


async def test_a_direct_probe_refuses_a_relay(
    fake: FakeMiniserver, http: aiohttp.ClientSession, serve: Any, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    async def relay(_: web.Request) -> web.Response:
        location = f"{fake.url}/jdev/cfg/apiKey"
        raise web.HTTPTemporaryRedirect(location)

    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", relay)
    relay_target = await serve(app)
    client = make_client(fake, http, host=f"127.0.0.1:{relay_target.port}", ssl=None)
    clients.append(client)
    with pytest.raises(LoxoneConnectionError) as caught:
        await client.connect()
    assert caught.value.reason == "url-choice"
    assert not fake.sent
    ours = "\n".join(record.getMessage() for record in caplog.records if record.name.startswith("aioloxone"))
    assert "the probe adopted another dial target" not in ours
    assert "127.0.0.1" not in ours


async def test_an_expired_certificate_warns(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    fake = await fake_factory(spec_config(https_status=2))
    client = make_client(fake, http, host=fake.url.removeprefix("http://"), ssl=None)
    clients.append(client)
    await client.connect()
    assert "certificate has expired" in caplog.text


async def test_connect_twice_is_one_pass(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]) -> None:
    client = make_client(fake, http)
    clients.append(client)
    await client.connect()
    await client.connect()
    assert [sent.route for sent in fake.sent].count("jdev/sys/keyexchange") == 1


async def test_an_auth_timeout_fails_the_pass(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake.inject(Fault.NO_REPLIES)
    client = make_client(fake, http, command_timeout=0.2)
    clients.append(client)
    with pytest.raises(LoxoneTimeoutError):
        await client.connect()


async def test_a_refused_enablebinstatusupdate_ends_the_pass(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = make_client(fake, http)
    clients.append(client)
    await client.connect()
    fake.inject(Fault.LL_CODE_503, route="jdev/sps/enablebinstatusupdate")
    with pytest.raises(LoxoneConnectionError) as caught:
        await client.start_updates()
    assert caught.value.code == 503
    assert client.state is ConnectionState.CONNECTING


async def test_the_structure_file_timeout(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    never = asyncio.Event()

    async def withheld(command: str, args: tuple[str, ...], device: Any) -> None:
        del command, args, device
        await never.wait()  # the file never comes; stop() cancels the handler (testing §5.4)

    fake.add_handler(STRUCTURE_FILE, withheld)
    monkeypatch.setattr(tuning, "FILE_TIMEOUT", 0.2)
    client = make_client(fake, http)
    clients.append(client)
    with pytest.raises(LoxoneTimeoutError):
        await client.connect()
    assert [sent.command for sent in fake.sent][-1] == STRUCTURE_FILE


async def test_a_close_while_the_file_is_outstanding(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake.inject(Fault.CLOSE_4004, route=STRUCTURE_FILE)  # fires on the file request (testing §4.1a)
    client = make_client(fake, http)
    clients.append(client)
    with pytest.raises(LoxoneConnectionError) as caught:
        await client.connect()
    assert caught.value.close_code == 4004


async def test_the_token_is_refreshed_at_the_computed_point(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    clock = ManualClock()
    client = make_client(fake, http, clock=clock)
    clients.append(client)
    tokens: list[TokenChanged] = []
    client.subscribe_events(lambda event: tokens.append(event) if isinstance(event, TokenChanged) else None)
    await client.connect()
    await client.start_updates()
    first = client.token
    await clock.jump_wall(14 * 24 * 3600.0)
    await eventually(lambda: len(tokens) == 2)
    routes = [sent.route for sent in fake.sent]
    assert "jdev/sys/refreshjwt" in routes
    assert client.token != first
    assert client.state is ConnectionState.CONNECTED


async def test_the_salt_rotates_after_an_hour(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    clock = ManualClock()
    client = make_client(fake, http, clock=clock)
    clients.append(client)
    await client.connect()
    await client.start_updates()
    await clock.jump_wall(3600.0)
    with pytest.raises(LoxoneProtocolError):
        await client.secured_details(SECURED_ACTION_UUID)  # the fake answers no object; the line still went out
    assert any(sent.route == "jdev/sps/io" and sent.encrypted for sent in fake.sent)


async def test_a_weak_password_is_warned_once(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    fake = await fake_factory(spec_config(unsecure_pass=True))
    client = await _connected(fake, http, clients)
    await client.kill_token()
    assert caplog.text.count("password as weak") == 1


async def test_daytimer_and_weather_tables_are_delivered_never_waited_for(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    events: list[object] = []
    client.subscribe_events(events.append)
    timer = DaytimerEntry(mode=1, from_minutes=0, to_minutes=60, need_activate=0, value=21.5)
    daytimer = encode_daytimer_table([DaytimerTableEntry(uuid=DAYTIMER_UUID, default_value=20.0, timers=(timer,))])
    weather = encode_weather_table(
        [WeatherTableEntry(uuid=DAYTIMER_UUID, last_update=datetime(2026, 1, 1, tzinfo=UTC), forecasts=())]
    )
    for kind, body in ((MessageType.DAYTIMER_TABLE, daytimer), (MessageType.WEATHER_TABLE, weather)):
        await client._on_frame(encode_header(kind, body))
        await client._on_frame(body)
    await eventually(lambda: len(events) == 2)  # delivery runs in the dispatcher (transport §4.4.1)
    assert [type(event) for event in events] == [DaytimerEvent, WeatherEvent]


async def test_a_daytimer_or_weather_record_of_a_credential_is_dropped(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Contract ordering guarantee 5 covers event payloads: such a record goes, its neighbour stays."""
    reader, code = "c0ffee30-0001-0002-0304050607080901", "c0ffee31-0001-0002-0304050607080902"
    structure = default_structure()
    structure["controls"][reader] = {"name": "Reader", "type": "NfcCodeTouch", "states": {"lastcode": code.upper()}}
    fake = await fake_factory(spec_config(structure=structure))
    client = await _connected(fake, http, clients)
    events: list[Any] = []
    client.subscribe_events(events.append)
    timer = DaytimerEntry(mode=1, from_minutes=0, to_minutes=60, need_activate=0, value=135790.0)
    moment = datetime(2026, 1, 1, tzinfo=UTC)
    both = (code, DAYTIMER_UUID)
    daytimer = encode_daytimer_table(
        [DaytimerTableEntry(uuid=uuid, default_value=135790.0, timers=(timer,)) for uuid in both]
    )
    weather = encode_weather_table([WeatherTableEntry(uuid=uuid, last_update=moment, forecasts=()) for uuid in both])
    for kind, body in ((MessageType.DAYTIMER_TABLE, daytimer), (MessageType.WEATHER_TABLE, weather)):
        await client._on_frame(encode_header(kind, body))
        await client._on_frame(body)
    await client._barrier()
    assert [(type(event), event.uuid) for event in events] == [
        (DaytimerEvent, DAYTIMER_UUID),
        (WeatherEvent, DAYTIMER_UUID),
    ]


async def test_stray_frames_are_diagnosed_never_fatal(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    client = await _connected(fake, http, clients)
    await client._on_frame("neither LL nor JSON nor HTML")
    await client._on_frame('{"LL": {"control": "dev/sps/io/unknown/on", "Code": "200", "value": "1"}}')
    await client._on_frame('{"LL": {"control": "", "Code": "200", "value": "1"}}')
    await client._on_frame('"bare"')
    await client._on_frame(encode_header(MessageType.BINARY_FILE, b"{}"))
    await client._on_frame("{}")
    await client._on_frame(encode_header(MessageType.BINARY_FILE, b"\x01\x02"))
    await client._on_frame(b"\x01\x02")
    text = caplog.text
    assert text.count("unsolicited reply") == 4
    assert text.count("unsolicited file body") == 2
    assert "dev/sps/io/unknown" not in text
    result = await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert result.code == 200


async def test_decoder_diagnostics_are_logged(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    client = await _connected(fake, http, clients)
    await client._on_frame(encode_header(MessageType.VALUE_TABLE, b"\x00" * 48))
    await client._on_frame("a text frame in the middle of a table body")
    assert "frame decoder diagnostic: mid-body-resync" in caplog.text


async def test_an_unreadable_fenc_value_fails_only_its_command(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    entry = client._router.expect("jdev/sys/getvisusalt/user", "fenc")
    client._route_text('{"LL": {"control": "dev/sys/getvisusalt/user", "Code": "200", "value": "!!"}}')
    with pytest.raises(LoxoneProtocolError):
        await entry.future
    refused = client._router.expect("jdev/sys/getvisusalt/user", "fenc")
    client._route_text('{"LL": {"control": "dev/sys/getvisusalt/user", "Code": "500", "value": "!!"}}')
    assert getattr(await refused.future, "value", None) == "!!"
    plain = client._router.expect("jdev/sys/getvisusalt/user", "fenc")
    client._route_text('{"LL": {"control": "dev/sys/getvisusalt/user", "code": "200", "value": {"a": 1}}}')
    assert getattr(await plain.future, "value", None) == {"a": 1}
    bare = client._router.expect(f"jdev/sps/io/{SWITCH_ACTION_UUID}/on", "plain")
    client._route_text('{"x": 1}')
    assert isinstance(await bare.future, BareJson)
    token = client._router.expect("authwithtoken/hash/user", "fenc")
    client._route_text('"a-token"')
    reply = await token.future
    assert isinstance(reply, BareJson)
    assert reply.is_auth_token


async def test_two_read_backs_of_one_state(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    fake.echo(SWITCH_ACTION_UUID, None, SWITCH_STATE_UUID)
    verify = VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1", timeout=1.0)
    other = VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1", timeout=0.3)
    first, second = await asyncio.gather(
        client.command(Command(uuid=SWITCH_ACTION_UUID, action="on", verify=verify)),
        client.command(Command(uuid=DIMMER_VALUE_UUID, action="5", verify=other)),
    )
    assert first.verified is True
    assert second.verified is True  # the switch's update reached both read-backs of that state


async def test_a_defect_propagates_instead_of_posing_as_a_connection_error(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = await _connected(fake, http, clients)

    async def broken(_: object) -> None:
        message = "bug in the library"
        raise RuntimeError(message)

    monkeypatch.setattr(client, "_handle_message", broken)
    fake.push(SWITCH_STATE_UUID, 1.0)
    with pytest.raises(RuntimeError, match="bug in the library"):
        await asyncio.wait_for(client.wait_ended(), 5)


async def test_open_failures_are_connection_errors(http: aiohttp.ClientSession, serve: Any) -> None:
    with pytest.raises(LoxoneConnectionError):
        await WebsocketChannel.open(http, "ws://127.0.0.1:9/ws/rfc6455", ssl=False, clock=ManualClock())

    async def hang(_: web.Request) -> web.Response:
        await asyncio.sleep(0.5)
        return web.Response()

    app = web.Application()
    app.router.add_get("/ws/rfc6455", hang)
    target = await serve(app)
    with pytest.raises(LoxoneTimeoutError):
        await WebsocketChannel.open(
            http, f"ws://127.0.0.1:{target.port}/ws/rfc6455", ssl=False, clock=ManualClock(), open_timeout=0.1
        )


async def test_a_closed_channel_refuses_to_send(fake: FakeMiniserver, http: aiohttp.ClientSession) -> None:
    channel = await WebsocketChannel.open(http, fake.ws_url, ssl=False, clock=ManualClock())
    assert channel.close_code is None
    await channel.close()
    await channel.close()
    assert channel.closed
    with pytest.raises(LoxoneConnectionError):
        await channel.send_text("keepalive")


def test_reply_helpers() -> None:
    html = HtmlError(code=0, text="<html></html>")
    assert _code_of(html) == 404
    assert _code_of(BareJson(data={"a": 1})) == 200
    assert _value_text(BareJson(data={"a": 1})) == json.dumps({"a": 1})
    assert _value_text(LLResponse(control="c", code=200, value=None, dialect=Dialect.UPPER_CODE_STRING)) is None
    assert _describe(html) == "html_error"
    assert _describe(LLResponse(control="", code=200, value="0", dialect=Dialect.UPPER_CODE_STRING)) == (
        "unroutable code 200"
    )
    named = LLResponse(control="Jan Peeters/x", code=200, value="0", dialect=Dialect.UPPER_CODE_STRING)
    assert _describe(named) == "*** code 200"  # an unknown word is the device's own text (§9.2)
    routed = LLResponse(control="dev/sps/io/Jan Peeters/On", code=404, value="", dialect=Dialect.UPPER_CODE_STRING)
    assert _describe(routed) == "dev/sps/io/*** code 404"
    # A reply without its hash slot, and one whose slot is no uuid's grouping: routed as before, never printed (§9.1).
    for slots in (f"{SECURED_ACTION_UUID}/{SWITCH_ACTION_UUID}", f"HASH/---{'a' * 32}/On"):
        echo = LLResponse(control=f"dev/sps/ios/{slots}", code=200, value="0", dialect=Dialect.UPPER_CODE_STRING)
        assert correlation_key(echo.control) in {f"ios:{SWITCH_ACTION_UUID}", f"ios:---{'a' * 32}"}
        assert _describe(echo) == "dev/sps/ios/*** code 200"


def test_pass_error_prefers_a_close_code_and_flattens_groups() -> None:
    plain = LoxoneConnectionError("a")
    closed = LoxoneConnectionError("b", close_code=4004)
    group = BaseExceptionGroup("g", [plain, BaseExceptionGroup("h", [closed, asyncio.CancelledError()])])
    assert _leaves(group) == [plain, closed, group.exceptions[1].exceptions[1]]  # type: ignore[union-attr]
    assert _pass_error(group) == (closed, None)
    defect = ValueError("bug")
    assert _pass_error(BaseExceptionGroup("g", [defect, plain])) == (plain, defect)
    chosen, none = _pass_error(BaseExceptionGroup("g", [asyncio.CancelledError()]))
    assert isinstance(chosen, LoxoneConnectionError)
    assert none is None


def test_the_session_module_logs_through_its_own_logger() -> None:
    assert session_module._LOGGER.name == "aioloxone.transport.session"
    assert timedelta(seconds=tuning.SECURED_COMMAND_TIMEOUT) == timedelta(seconds=30)


async def test_an_fenc_reply_encrypted_as_a_whole_is_read(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A real Miniserver encrypts the whole ``fenc`` reply, envelope included (observed 2026-11-11, LC-R.2a-1).

    Before the fix the cipher was logged as an unparsable unsolicited reply and
    ``getkey2`` timed out, so no connection was possible.
    """
    fake = await fake_factory(spec_config(fenc_whole_reply=True))
    client = make_client(fake, http, command_timeout=2.0)
    clients.append(client)
    await client.connect()
    assert client.structure is not None
