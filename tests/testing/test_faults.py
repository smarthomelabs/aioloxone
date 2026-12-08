"""Fault injection (``docs/spec/testing.md`` §4).

§4.4: a test walks **every** :class:`Fault` member and injects it, so a fault
added later cannot go untested — :func:`test_every_fault_member_has_a_trigger_check`
fails on a member :data:`TRIGGERS` does not name. Each check asserts what the
device does on the wire (the trigger); the client-side row of §4.2 each one
ends in is the supervisor package's scenario, not the kit's.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import aiohttp
import pytest

from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol import commands
from aioloxone.protocol.framing import MessageType, parse_header
from aioloxone.protocol.ll import HtmlError, LLResponse, parse_ll
from aioloxone.protocol.messages import KeepaliveReply, OutOfService, ValueTable
from aioloxone.testing import INFO_STATE_UUID, FakeMiniserver, Fault, LlCode401

from .conftest import RawClient, basic

Connect = Callable[..., Awaitable[RawClient]]
Check = Callable[[Connect, aiohttp.ClientSession], Awaitable[None]]


async def _close_code(client: RawClient) -> int | None:
    assert client.ws is not None
    while await client.frame() is not None:
        pass
    return client.ws.close_code


async def _streaming(raw: Connect, fake: FakeMiniserver | None = None) -> RawClient:
    client = await raw(fake=fake) if fake is not None else await raw()
    await client.authenticate()
    await client.enable_status()
    return client


def _close_check(fault: Fault, code: int) -> Check:
    async def check(raw: Connect, _session: aiohttp.ClientSession) -> None:
        client = await _streaming(raw)
        client.fake.inject(fault)
        assert await _close_code(client) == code
        # With no socket open the fault waits for the next one, right after its handshake.
        client.fake.inject(fault)
        late = await raw(fake=client.fake)
        assert await _close_code(late) == code
        fresh = await raw(fake=client.fake)  # one-shot: the third socket is left alone
        assert isinstance(await _keepalive(fresh), KeepaliveReply)

    return check


async def _keepalive(client: RawClient) -> object:
    await client.send(commands.keepalive())
    return await client.message()


async def _close_code_any(raw: Connect, _session: aiohttp.ClientSession) -> None:
    for code in (4999, 1012):
        client = await _streaming(raw)
        client.fake.inject(Fault.CLOSE_CODE, code=code)
        assert await _close_code(client) == code
    client = await _streaming(raw)
    client.fake.inject(Fault.CLOSE_CODE, code=1006)  # abnormal: no close frame, the TCP dies
    assert client.ws is not None
    assert await client.frame() is None
    assert client.ws.close_code in (1006, None)


async def _drop_tcp(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await _streaming(raw)
    client.fake.inject(Fault.DROP_TCP)
    assert await client.frame() is None
    client.fake.inject(Fault.DROP_TCP)
    late = await raw(fake=client.fake)
    assert await late.frame() is None


async def _stall(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await _streaming(raw)
    seen = len(client.fake.sent)
    client.fake.inject(Fault.STALL)
    await client.send(commands.keepalive())
    client.fake.push(INFO_STATE_UUID, 5.0)
    assert client.ws is not None
    with pytest.raises(asyncio.TimeoutError):
        await client.ws.receive(timeout=0.2)
    assert len(client.fake.sent) == seen  # a half-open socket sees nothing
    client.fake.clear_faults()
    assert isinstance(await _keepalive(client), KeepaliveReply)


async def _no_replies(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await _streaming(raw)
    client.fake.inject(Fault.NO_REPLIES)
    await client.send(commands.keepalive())
    assert client.ws is not None
    with pytest.raises(asyncio.TimeoutError):
        await client.ws.receive(timeout=0.2)
    assert client.fake.sent[-1].route == "keepalive"  # accepted, recorded, unanswered
    client.fake.push(INFO_STATE_UUID, 5.0)  # pushes still flow
    assert isinstance(await client.message(), ValueTable)


async def _reply_delay(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await _streaming(raw)
    client.fake.inject(Fault.REPLY_DELAY, seconds=0.2)
    loop = asyncio.get_running_loop()
    started = loop.time()
    assert isinstance(await _keepalive(client), KeepaliveReply)  # late but correct
    assert loop.time() - started >= 0.2


async def _refuse_connections(raw: Connect, session: aiohttp.ClientSession) -> None:
    """``count`` refusals at connect; aiohttp may retry a dropped GET once on its own, spending one."""
    client = await raw()

    async def probe() -> None:
        async with session.get(f"{client.fake.url}/jdev/cfg/apiKey") as response:
            assert response.status == 200

    async def socket() -> None:
        await _keepalive(await raw(fake=client.fake))

    for attempt in (probe, socket):
        client.fake.inject(Fault.REFUSE_CONNECTIONS, count=2)
        failures = 0
        while True:
            try:
                await attempt()
                break
            except aiohttp.ClientError:
                failures += 1
        assert 1 <= failures <= 2


async def _auth_timeout(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await raw(auth_deadline=0.1)
    await client.authenticate()
    client.fake.inject(Fault.AUTH_TIMEOUT)  # forced: even an authenticated socket gets 420
    reply = await client.reply()
    assert isinstance(reply, LLResponse)
    assert reply.code == 420
    assert await client.frame() is None
    late = await raw(fake=client.fake)
    await late.authenticate()
    assert isinstance(await late.reply(), LLResponse)


def _ll_code_check(fault: Fault, code: int) -> Check:
    async def check(raw: Connect, _session: aiohttp.ClientSession) -> None:
        client = await raw()
        client.fake.inject(fault)  # without route=: the next token or password command (§4.1a)
        await client.key_exchange()  # the key exchange and getkey2 pass untouched
        assert (await client.login()).code == code  # getjwt answered with the code
        assert (await client.login()).code == 200  # count defaults to one
        client.fake.inject(fault, route="jdev/sps/LoxAPPversion3")  # route=: exactly that command
        assert (await client.ll(commands.loxappversion3())).code == code
        assert (await client.ll(commands.loxappversion3())).code == 200

    return check


async def _out_of_service(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await _streaming(raw)
    client.fake.inject(Fault.OUT_OF_SERVICE)
    assert isinstance(await client.message(), OutOfService)
    assert client.frames[-1] == bytes.fromhex("0305000000000000")
    assert await client.frame() is None


async def _estimated_header(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await _streaming(raw)
    client.fake.inject(Fault.ESTIMATED_HEADER)
    header = await client.frame()
    assert isinstance(header, bytes)
    assert parse_header(header).estimated is True
    body = await client.frame()
    assert isinstance(body, bytes)
    assert len(body) != parse_header(header).length  # the exact header never came
    for frame in (header, body):
        client.decoder.feed(frame)
    assert [diagnostic.reason for diagnostic in client.decoder.drain_diagnostics()] == ["mid-body-resync"]


async def _garbage_header(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await _streaming(raw)
    client.fake.inject(Fault.GARBAGE_HEADER)
    with pytest.raises(LoxoneProtocolError) as broken:
        await client.message()
    assert broken.value.reason == "header-byte-0"


async def _truncated_body(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await _streaming(raw)
    client.fake.inject(Fault.TRUNCATED_BODY)
    header, body = await client.frame(), await client.frame()
    assert isinstance(header, bytes)
    assert isinstance(body, bytes)
    assert len(body) < parse_header(header).length
    assert client.decoder.feed(header) == []
    assert client.decoder.feed(body) == []  # still waiting: never a silent partial message


async def _change_last_modified(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await raw()
    await client.authenticate()
    client.fake.inject(Fault.CHANGE_LAST_MODIFIED, last_modified="2026-06-06 06:06:06")
    assert (await client.ll(commands.loxappversion3())).value == "2026-06-06 06:06:06"
    before = client.fake.last_modified
    client.fake.inject(Fault.CHANGE_LAST_MODIFIED)
    assert client.fake.last_modified != before


async def _oversized_frame(raw: Connect, _session: aiohttp.ClientSession) -> None:
    client = await _streaming(raw)
    client.fake.inject(Fault.OVERSIZED_FRAME)
    # The raw client keeps aiohttp's default 4 MiB bound, under transport §6.5's
    # 5 MiB: the frame is refused as too big (1009), never truncated.
    assert await client.frame() is None
    assert client.ws is not None
    assert client.ws.close_code == 1009
    big = await raw(fake=client.fake)
    assert big.ws is not None
    await big.ws.close()
    big.ws = await big.session.ws_connect(big.fake.ws_url, protocols=("remotecontrol",), max_msg_size=0)
    big.fake.inject(Fault.OVERSIZED_FRAME, size=5 * 1024 * 1024 + 8)
    frame = await big.frame()
    assert isinstance(frame, bytes)
    assert len(frame) > 5 * 1024 * 1024  # one message frame over transport §6.5's bound
    assert parse_header(frame[:8]).type is MessageType.VALUE_TABLE


async def _http_status(raw: Connect, session: aiohttp.ClientSession) -> None:
    client = await raw()
    url = f"{client.fake.url}/jdev/cfg/apiKey"
    for code in (401, 403, 423, 429, 477, 500, 503, 901):
        client.fake.inject(Fault.HTTP_STATUS, code=code)
        async with session.get(url) as response:
            assert response.status == code
    client.fake.inject(Fault.HTTP_STATUS, code=404)
    async with session.get(url, headers=basic()) as response:
        assert response.status == 404
        assert isinstance(parse_ll(await response.text()), HtmlError)
    async with session.get(url) as response:
        assert response.status == 200  # count defaults to one


TRIGGERS: dict[Fault, Check] = {
    Fault.CLOSE_4003: _close_check(Fault.CLOSE_4003, 4003),
    Fault.CLOSE_4004: _close_check(Fault.CLOSE_4004, 4004),
    Fault.CLOSE_4005: _close_check(Fault.CLOSE_4005, 4005),
    Fault.CLOSE_4006: _close_check(Fault.CLOSE_4006, 4006),
    Fault.CLOSE_4007: _close_check(Fault.CLOSE_4007, 4007),
    Fault.CLOSE_4008: _close_check(Fault.CLOSE_4008, 4008),
    Fault.CLOSE_1000: _close_check(Fault.CLOSE_1000, 1000),
    Fault.CLOSE_1011: _close_check(Fault.CLOSE_1011, 1011),
    Fault.CLOSE_CODE: _close_code_any,
    Fault.STALL: _stall,
    Fault.DROP_TCP: _drop_tcp,
    Fault.REFUSE_CONNECTIONS: _refuse_connections,
    Fault.NO_REPLIES: _no_replies,
    Fault.REPLY_DELAY: _reply_delay,
    Fault.AUTH_TIMEOUT: _auth_timeout,
    Fault.LL_CODE_423: _ll_code_check(Fault.LL_CODE_423, 423),
    Fault.LL_CODE_477: _ll_code_check(Fault.LL_CODE_477, 477),
    Fault.LL_CODE_503: _ll_code_check(Fault.LL_CODE_503, 503),
    Fault.LL_CODE_901: _ll_code_check(Fault.LL_CODE_901, 901),
    Fault.OUT_OF_SERVICE: _out_of_service,
    Fault.ESTIMATED_HEADER: _estimated_header,
    Fault.GARBAGE_HEADER: _garbage_header,
    Fault.TRUNCATED_BODY: _truncated_body,
    Fault.CHANGE_LAST_MODIFIED: _change_last_modified,
    Fault.OVERSIZED_FRAME: _oversized_frame,
    Fault.HTTP_STATUS: _http_status,
}


def test_every_fault_member_has_a_trigger_check() -> None:
    """Testing §4.4: the enum is the enumeration; an unnamed member fails here."""
    assert set(TRIGGERS) == set(Fault)


@pytest.mark.parametrize("fault", list(Fault), ids=[fault.value for fault in Fault])
async def test_walk_every_fault(fault: Fault, raw: Connect, miniserver_client_session: aiohttp.ClientSession) -> None:
    await TRIGGERS[fault](raw, miniserver_client_session)


@pytest.mark.parametrize(
    ("fault", "param"), [(Fault.CLOSE_CODE, "code"), (Fault.HTTP_STATUS, "code"), (Fault.REPLY_DELAY, "seconds")]
)
async def test_a_fault_without_its_parameter_is_refused(raw: Connect, fault: Fault, param: str) -> None:
    client = await raw()
    with pytest.raises(ValueError, match=param):
        client.fake.inject(fault)


async def test_clear_faults_disarms_everything(raw: Connect) -> None:
    client = await raw()
    client.fake.inject(Fault.NO_REPLIES)
    client.fake.inject(Fault.LL_CODE_503, count=5)
    client.fake.clear_faults()
    assert isinstance(await _keepalive(client), KeepaliveReply)
    await client.key_exchange()
    assert (await client.login()).code == 200


async def test_the_401_family_lives_in_knobs_not_faults() -> None:
    """Testing §4.2: ``ll_code_401``, ``stale_key_401_after`` and ``keyexchange_401`` are §3 knobs."""
    names = {fault.value for fault in Fault}
    assert not {"ll_code_401", "stale_key_401_after", "keyexchange_401"} & names


# -- §4.1a: route=, path=, the token-command target, re-arming (raw self-tests) -------------


async def test_kit_fault_route(raw: Connect, miniserver_client_session: aiohttp.ClientSession) -> None:
    """``kit-fault-route`` (K1): ``route=`` fires on the matching command; ``path=`` on the matching request."""
    client = await raw()
    await client.authenticate()
    fake = client.fake
    fake.inject(Fault.CLOSE_4004, route="/DATA/loxapp3.json")  # a prefix, case-insensitive, leading / ignored
    assert (await client.ll(commands.loxappversion3())).code == 200  # an unmatched command answers normally
    await client.send("data/LoxAPP3.json")
    assert await _close_code(client) == 4004  # closed while the file is outstanding; never answered
    assert fake.sent[-1].route == "data"  # still recorded (§4.1a)
    assert not [frame for frame in client.frames if isinstance(frame, str) and "lastModified" in frame]

    second = await raw(fake=fake)
    await second.authenticate()
    fake.inject(Fault.LL_CODE_503, route="data/LoxAPP3.json")
    reply = await second.ll("data/LoxAPP3.json")
    assert (reply.code, reply.control) == (503, "data/LoxAPP3.json")

    fake.inject(Fault.LL_CODE_503, route="jdev/sps/LoxAPPversion3")  # over HTTP too: the LL envelope
    async with miniserver_client_session.get(f"{fake.url}/jdev/sps/io/x/on", headers=basic()) as response:
        untouched = parse_ll(await response.text())  # another HTTP route passes the armed fault by
    assert isinstance(untouched, LLResponse)
    assert untouched.code == 200
    async with miniserver_client_session.get(f"{fake.url}/jdev/sps/LoxAPPversion3") as response:
        http_reply = parse_ll(await response.text())
    assert isinstance(http_reply, LLResponse)
    assert http_reply.code == 503

    fake.inject(Fault.HTTP_STATUS, code=503, path="/ws/rfc6455")
    async with miniserver_client_session.get(f"{fake.url}/jdev/cfg/apiKey") as response:
        assert response.status == 200  # the probe still answers
    with pytest.raises(aiohttp.WSServerHandshakeError) as refused:
        await raw(fake=fake)
    assert refused.value.status == 503
    third = await raw(fake=fake)  # spent: the next upgrade succeeds

    await third.authenticate()
    fake.inject(Fault.LL_CODE_901, route="jdev/sps/LoxAPPversion3", count=5)
    fake.inject(Fault.LL_CODE_901, route="jdev/sps/LoxAPPversion3", count=3)  # re-arming replaces
    codes = [(await third.ll(commands.loxappversion3())).code for _ in range(4)]
    assert codes == [901, 901, 901, 200]


async def test_kit_ll_code_target(raw: Connect) -> None:
    """``kit-ll-code-target``: armed between passes, the fault answers the token command, not the key requests."""
    client = await raw(ll_code_401=LlCode401(count=1))
    client.fake.inject(Fault.LL_CODE_477)
    await client.key_exchange()  # the key exchange passes untouched
    challenge = await client.getkey2()  # so does the key request
    assert challenge["key"]
    assert (await client.login()).code == 477  # the fault answers first ...
    assert (await client.login()).code == 401  # ... and did not spend the knob's count
    assert (await client.login()).code == 200
    routes = [command.route for command in client.fake.sent]
    assert routes.count("jdev/sys/getjwt") == 3  # every answered command is recorded


async def test_a_socket_fault_with_route_waits_for_its_command(raw: Connect) -> None:
    """A routed socket fault never fires at the handshake, only on its command (§4.1a)."""
    client = await raw()
    client.fake.inject(Fault.DROP_TCP, route="jdev/sps/enablebinstatusupdate")
    late = await raw(fake=client.fake)
    assert isinstance(await _keepalive(late), KeepaliveReply)
    await late.authenticate()
    await late.send(commands.enablebinstatusupdate())
    assert await late.frame() is None
