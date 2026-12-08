"""The fake's HTTP side (testing §2's HTTP rows; transport §2.7, §3.1, §3.4, §5.7).

GET-only (POST answers 501 and is still recorded), the HTML 404 page for an
unknown route, the probe's single-quoted pseudo-JSON, the two key endpoints,
the structure refused over HTTP, the basic-auth gate, and the ``?autht=`` file
form under a one-time HTTP key whose URL never reaches a log line.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp
import pytest

from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol import commands
from aioloxone.protocol.crypto import HashAlg, hmac_hex, load_miniserver_public_key
from aioloxone.protocol.ll import HtmlError, LLResponse, parse_ll, recognise_html_error
from aioloxone.protocol.messages import KeepaliveReply, ValueTable
from aioloxone.testing import INFO_STATE_UUID, AuthMode, FakeMiniserver, Fault

from .conftest import RawClient, basic

Connect = Callable[..., Awaitable[RawClient]]
Make = Callable[..., Awaitable[FakeMiniserver]]


async def _get(session: aiohttp.ClientSession, url: str, **kwargs: Any) -> tuple[int, str]:
    async with session.get(url, **kwargs) as response:
        return response.status, await response.text()


def _probe(text: str) -> dict[str, Any]:
    """Transport §2.7's normaliser, applied to the probe value: swap the quotes, parse JSON."""
    reply = parse_ll(text)
    assert isinstance(reply, LLResponse)
    assert isinstance(reply.value, str)
    document: dict[str, Any] = json.loads(reply.value.replace("'", '"'))
    return document


async def test_api_key_answers_the_single_quoted_probe_shape(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make
) -> None:
    fake = await make_fake()
    status, text = await _get(miniserver_client_session, f"{fake.url}/jdev/cfg/apiKey")
    assert status == 200
    assert "'snr'" in text
    probe = _probe(text)
    assert set(probe) == {"snr", "version", "key", "local", "isInTrust"}  # Gen 1: no httpsStatus
    assert (probe["snr"], probe["version"]) == (fake.config.serial, fake.config.firmware_version)
    assert fake.sent[-1].authenticated is False


@pytest.mark.parametrize("https_status", [1, 2])
async def test_https_status_knob_adds_the_field(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make, https_status: int
) -> None:
    fake = await make_fake(https_status=https_status)
    _, text = await _get(miniserver_client_session, f"{fake.url}/jdev/cfg/apiKey")
    assert _probe(text)["httpsStatus"] == https_status


async def test_get_public_key_serves_spki_and_getcertificate_a_chain(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make
) -> None:
    fake = await make_fake()
    _, text = await _get(miniserver_client_session, f"{fake.url}/jdev/sys/getPublicKey")
    reply = parse_ll(text)
    assert isinstance(reply, LLResponse)
    assert reply.value == fake.public_key_pem
    assert "\n" not in fake.public_key_pem
    assert load_miniserver_public_key(fake.public_key_pem).key_size == 1024
    status, chain = await _get(miniserver_client_session, f"{fake.url}/jdev/sys/getcertificate")
    assert status == 200
    chain_reply = parse_ll(chain)
    assert isinstance(chain_reply, LLResponse)
    assert isinstance(chain_reply.value, str)
    assert chain_reply.value.count("BEGIN CERTIFICATE") == 2
    with pytest.raises(LoxoneProtocolError) as refused:
        load_miniserver_public_key(chain_reply.value)
    assert refused.value.reason == "public-key-not-spki"
    _, again = await _get(miniserver_client_session, f"{fake.url}/jdev/sys/getcertificate")
    assert again == chain


async def test_post_answers_501_and_is_recorded(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make
) -> None:
    fake = await make_fake()
    async with miniserver_client_session.post(f"{fake.url}/jdev/sps/io/x/on") as response:
        assert response.status == 501
    assert (fake.sent[-1].route, fake.sent[-1].transport) == ("jdev/sps/io", "http")


@pytest.mark.parametrize("path", ["nosuch/route", "jdev/nosuch/word", "jdev"])
async def test_an_unknown_route_answers_the_html_404_page(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make, path: str
) -> None:
    fake = await make_fake(auth_mode=AuthMode.NONE)
    status, text = await _get(miniserver_client_session, f"{fake.url}/{path}")
    assert status == 404
    page = parse_ll(text)
    assert isinstance(page, HtmlError)
    assert page.code == 404
    assert '"LL"' not in text


async def test_an_unknown_websocket_route_answers_the_html_page_too(raw: Connect) -> None:
    client = await raw()
    await client.authenticate()
    for line in ("nosuch/route", "jdev/xyz/word"):
        assert isinstance(await client.command(line), HtmlError)


async def test_enablebinstatusupdate_over_http_is_the_html_404(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make
) -> None:
    fake = await make_fake()
    status, text = await _get(miniserver_client_session, f"{fake.url}/jdev/sps/enablebinstatusupdate", headers=basic())
    assert status == 404
    assert recognise_html_error(text) is not None


async def test_the_structure_file_is_refused_over_http(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make
) -> None:
    """Transport §3.4: served on the authenticated websocket and nowhere else."""
    fake = await make_fake(auth_mode=AuthMode.NONE)
    status, text = await _get(miniserver_client_session, f"{fake.url}/data/LoxAPP3.json", headers=basic())
    assert status == 401
    assert "lastModified" not in text
    assert (fake.sent[-1].route, fake.sent[-1].args) == ("data", ("LoxAPP3.json",))


async def test_a_protected_http_route_needs_basic_credentials(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make
) -> None:
    fake = await make_fake()
    url = f"{fake.url}/jdev/sps/LoxAPPversion3"
    assert (await _get(miniserver_client_session, url))[0] == 401
    assert (await _get(miniserver_client_session, url, headers={"Authorization": "Bearer x"}))[0] == 401
    assert (await _get(miniserver_client_session, url, headers={"Authorization": "Basic !!!"}))[0] == 401
    assert (await _get(miniserver_client_session, url, headers=basic(password="wrong")))[0] == 401
    status, text = await _get(miniserver_client_session, url, headers=basic())
    assert status == 200
    reply = parse_ll(text)
    assert isinstance(reply, LLResponse)
    assert reply.value == fake.last_modified
    assert (fake.sent[-1].authenticated, fake.sent[-1].user) == (True, "loxone")


async def test_sys_info_is_xml_that_no_ll_parse_accepts(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make
) -> None:
    fake = await make_fake()
    status, text = await _get(miniserver_client_session, f"{fake.url}/jdev/sys/info", headers=basic())
    assert status == 200
    assert text.startswith("﻿<?xml")
    with pytest.raises(LoxoneProtocolError) as refused:
        parse_ll(text)
    assert refused.value.reason == "ll-unparsable"


async def test_sys_info_over_http_is_behind_the_gate(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make
) -> None:
    """Testing §3: the gate enforces what the device enforces — an unauthenticated ``sys/info`` is 401."""
    fake = await make_fake()
    assert (await _get(miniserver_client_session, f"{fake.url}/jdev/sys/info"))[0] == 401


async def test_sys_info_over_http_respects_handlers_and_route_faults(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make
) -> None:
    """A handler and an armed ``LL_CODE_*`` fault reach the HTTP ``sys/info`` like any other route (§5.4, §4.1)."""
    handled = await make_fake(auth_mode=AuthMode.NONE)
    handled.add_handler("jdev/sys/info", lambda _command, _args, _fake: "handler-was-here")
    status, text = await _get(miniserver_client_session, f"{handled.url}/jdev/sys/info")
    reply = parse_ll(text)
    assert (status, isinstance(reply, LLResponse), getattr(reply, "value", None)) == (200, True, "handler-was-here")

    faulted = await make_fake()
    faulted.inject(Fault.LL_CODE_423, route="jdev/sys/info")
    status, text = await _get(miniserver_client_session, f"{faulted.url}/jdev/sys/info", headers=basic())
    reply = parse_ll(text)
    assert status == 200  # the fault is an LL Code, not an HTTP status
    assert isinstance(reply, LLResponse)
    assert reply.code == 423


async def test_set_sys_info_answers_the_socket_too(raw: Connect) -> None:
    """The override answers both carriers: the HTTP route and the websocket command share one method."""
    client = await raw(auth_mode=AuthMode.NONE)
    client.fake.set_sys_info('<MiniserverInfo marker="l1r2"/>')
    await client.send("jdev/sys/info")
    for _ in range(4):
        frame = await client.frame()
        if isinstance(frame, str) and "l1r2" in frame:
            return
    pytest.fail("the websocket answer ignored the set_sys_info override")


async def test_sys_info_answers_the_token_form_and_refuses_a_wrong_hmac(
    raw: Connect, miniserver_client_session: aiohttp.ClientSession
) -> None:
    """The token form serves the diagnostics text exactly like the file family; a wrong HMAC is refused."""
    client = await _login_token(raw)
    fake = client.fake
    key = await _http_key(miniserver_client_session, fake)
    wrong = f"{fake.url}/jdev/sys/info?autht={hmac_hex(HashAlg.SHA256, key, 'not-the-token')}&user=loxone"
    assert (await _get(miniserver_client_session, wrong))[0] == 401
    fresh = await _http_key(miniserver_client_session, fake)
    good = f"{fake.url}/jdev/sys/info?autht={hmac_hex(HashAlg.SHA256, fresh, client.token or '')}&user=loxone"
    status, text = await _get(miniserver_client_session, good)
    assert status == 200
    assert text.startswith("﻿<?xml")  # the raw tree, BOM and all, not an LL reply


async def test_a_handler_without_a_reply_leaves_the_core_answer(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Make
) -> None:
    fake = await make_fake(auth_mode=AuthMode.NONE)
    fake.add_handler("jdev/sps/silent", lambda _command, _args, _fake: None)
    status, text = await _get(miniserver_client_session, f"{fake.url}/jdev/sps/silent")
    reply = parse_ll(text)
    assert isinstance(reply, LLResponse)
    assert (status, reply.code, reply.value) == (200, 200, "0")


async def _login_token(raw: Connect) -> RawClient:
    client = await raw()
    await client.authenticate()
    return client


async def _http_key(session: aiohttp.ClientSession, fake: FakeMiniserver) -> str:
    _, text = await _get(session, f"{fake.url}/jdev/sys/getkey")
    reply = parse_ll(text)
    assert isinstance(reply, LLResponse)
    return str(reply.value)


async def test_file_fetch_autht_succeeds_once_per_key_and_is_never_logged(
    raw: Connect, miniserver_client_session: aiohttp.ClientSession, caplog: pytest.LogCaptureFixture
) -> None:
    """Pin ``kit-file-fetch-autht`` (fake side): plain getkey, then ``?autht=…&user=…``."""
    caplog.set_level(logging.DEBUG)
    client = await _login_token(raw)
    fake = client.fake
    fake.add_handler("camimage", lambda command, args, _fake: f"image:{'/'.join(args)}")
    key = await _http_key(miniserver_client_session, fake)
    token_hash = hmac_hex(HashAlg.SHA256, key, client.token or "")
    url = f"{fake.url}/camimage/0f1e/123?autht={token_hash}&user=loxone"
    status, text = await _get(miniserver_client_session, url)
    reply = parse_ll(text)
    assert isinstance(reply, LLResponse)
    assert (status, reply.value) == (200, "image:0f1e/123")
    assert (fake.sent[-1].command, fake.sent[-1].transport) == ("camimage/0f1e/123", "http")
    assert (await _get(miniserver_client_session, url))[0] == 401  # the key is spent
    assert token_hash not in caplog.text
    assert "autht" not in caplog.text


async def test_file_fetch_with_a_wrong_hmac_is_refused(
    raw: Connect, miniserver_client_session: aiohttp.ClientSession
) -> None:
    client = await _login_token(raw)
    fake = client.fake
    key = await _http_key(miniserver_client_session, fake)
    wrong = hmac_hex(HashAlg.SHA256, key, "not-the-token")
    assert (await _get(miniserver_client_session, f"{fake.url}/camimage/x?autht={wrong}&user=loxone"))[0] == 401


async def test_stale_key_401_after_lets_one_http_key_serve_two_fetches(
    raw: Connect, miniserver_client_session: aiohttp.ClientSession
) -> None:
    client = await raw(stale_key_401_after=2)
    await client.authenticate()
    fake = client.fake
    fake.add_handler("camimage", lambda _command, _args, _fake: "image")
    key = await _http_key(miniserver_client_session, fake)
    url = f"{fake.url}/camimage/x?autht={hmac_hex(HashAlg.SHA256, key, client.token or '')}&user=loxone"
    assert [(await _get(miniserver_client_session, url))[0] for _ in range(3)] == [200, 200, 401]


async def test_a_file_route_nobody_handles_is_the_html_404(
    raw: Connect, miniserver_client_session: aiohttp.ClientSession
) -> None:
    client = await _login_token(raw)
    fake = client.fake
    key = await _http_key(miniserver_client_session, fake)
    url = f"{fake.url}/camimage/x?autht={hmac_hex(HashAlg.SHA256, key, client.token or '')}&user=loxone"
    assert (await _get(miniserver_client_session, url))[0] == 404


async def test_add_handler_longest_prefix_wins_and_awaitables_are_awaited(raw: Connect) -> None:
    """Testing §5.4: the longest prefix answers; its text is the ``Code 200`` value."""
    client = await raw()
    await client.authenticate()

    async def specific(command: str, args: tuple[str, ...], fake: Any) -> str:
        return "+".join(args)

    client.fake.add_handler("/jdev/sps/stat", lambda command, args, fake: "generic")
    client.fake.add_handler("jdev/sps/stats/day", specific)
    assert (await client.ll("jdev/sps/stats/day/a/b")).value == "a+b"
    assert (await client.ll("jdev/sps/statistics")).value == "generic"
    assert client.fake.sent[-1].route == "jdev/sps/statistics"
    encrypted = await client.encrypted("jdev/sps/stats/day/c")  # fenc: the value is encrypted too
    assert encrypted.value == "c"


async def test_a_handler_route_is_gated_like_every_other_command(raw: Connect) -> None:
    """Auth §1.2: before authentication a handler route answers 400 too — the gate comes first."""
    client = await raw()
    client.fake.add_handler("jdev/sps/stats", lambda _command, _args, _fake: '"never"')
    await client.key_exchange()
    assert (await client.ll("jdev/sps/stats/day")).code == 400


async def test_kit_handler_pass_through(raw: Connect, miniserver_client_session: aiohttp.ClientSession) -> None:
    """``kit-handler-pass-through`` (§5.4): JSON values, ``None`` falls through, a waiting handler holds one socket."""
    client = await raw()
    await client.authenticate()
    fake = client.fake
    values: dict[str, Any] = {"s": "text", "n": 42, "f": 1.5, "b": True, "a": ["a", 1], "o": {"k": [1, 2]}}
    fake.add_handler("jdev/sps/json", lambda _command, args, _fake: values[args[0]] if args else None)
    for name, value in values.items():
        assert (await client.ll(f"jdev/sps/json/{name}")).value == value  # its JSON type, not a string
        # Under fenc the value is encrypted: a string as it is, anything else as compact JSON (§2).
        plain = value if isinstance(value, str | list | dict) else json.dumps(value)
        assert (await client.encrypted(f"jdev/sps/json/{name}")).value == plain
    assert (await client.ll("jdev/sps/json")).value == "0"  # None: the core answer
    async with miniserver_client_session.get(f"{fake.url}/jdev/sps/json/a", headers=basic()) as response:
        http_reply = parse_ll(await response.text())
    assert isinstance(http_reply, LLResponse)
    assert http_reply.value == ["a", 1]

    gate = asyncio.Event()
    started = asyncio.Event()

    async def blocking(_command: str, _args: tuple[str, ...], _fake: Any) -> str:
        started.set()
        await gate.wait()
        return "released"

    fake.add_handler("jdev/sps/slow", blocking)
    other = await raw(fake=fake)
    await other.authenticate()
    await other.enable_status()
    await client.send("jdev/sps/slow")
    await started.wait()
    await client.send(commands.keepalive())  # held behind the waiting handler on this socket
    assert isinstance(await _keepalive(other), KeepaliveReply)  # another socket goes on
    fake.push(INFO_STATE_UUID, 2.0)  # and so does push
    assert isinstance(await other.message(), ValueTable)
    assert client.ws is not None
    with pytest.raises(TimeoutError):
        await client.ws.receive(timeout=0.1)
    gate.set()
    reply = await client.reply()
    assert isinstance(reply, LLResponse)
    assert reply.value == "released"  # replies leave in request order: the handler's first,
    assert isinstance(await client.message(), KeepaliveReply)  # then the held keepalive


async def test_stop_cancels_a_handler_that_never_returns(
    raw: Connect, miniserver_client_session: aiohttp.ClientSession
) -> None:
    client = await raw(auth_mode=AuthMode.NONE)
    fake = client.fake
    started = asyncio.Event()

    async def forever(_command: str, _args: tuple[str, ...], _fake: Any) -> str:
        started.set()
        await asyncio.Event().wait()
        return "never"

    fake.add_handler("jdev/sps/forever", forever)
    await client.send("jdev/sps/forever")
    pending = asyncio.ensure_future(miniserver_client_session.get(f"{fake.url}/jdev/sps/forever"))
    await started.wait()
    await asyncio.sleep(0.05)
    baseline = len(asyncio.all_tasks())
    await fake.stop()
    with pytest.raises(aiohttp.ClientError):
        await pending
    assert await client.frame() is None
    await asyncio.sleep(0.05)
    assert len(asyncio.all_tasks()) < baseline


async def _keepalive(client: RawClient) -> object:
    await client.send(commands.keepalive())
    return await client.message()
