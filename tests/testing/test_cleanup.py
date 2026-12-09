"""Lifecycle and cleanup (``docs/spec/testing.md`` §1.2, §1.4).

``stop()`` is idempotent, cancels every task the fake started and frees the
port: the task count returns to baseline and the port refuses connections
again. The fake binds ``127.0.0.1`` only.
"""

from __future__ import annotations

import asyncio
import socket

import aiohttp
import pytest

from aioloxone.testing import (
    INFO_STATE_UUID,
    FakeMiniserver,
    FakeMiniserverConfig,
    FakeMiniserverFactory,
    Fault,
    run_fake_miniserver,
)
from aioloxone.testing.server import _NullWebSocket

from .conftest import RawClient


def _refuses(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) != 0


async def test_stop_frees_the_port_and_returns_the_task_count_to_baseline(
    miniserver_client_session: aiohttp.ClientSession,
) -> None:
    baseline = len(asyncio.all_tasks())
    fake = FakeMiniserver(FakeMiniserverConfig(seed=1, auth_deadline=30))
    await fake.start()
    port = int(fake.url.rsplit(":", 1)[1])
    client = await RawClient(miniserver_client_session, fake).open()
    await client.authenticate()
    await client.enable_status()
    fake.inject(Fault.REPLY_DELAY, seconds=30)
    fake.push(INFO_STATE_UUID, 1.0)  # a push task in flight
    await client.send("keepalive")  # a delayed reply in flight
    await asyncio.sleep(0.05)
    await fake.stop()
    await fake.stop()  # idempotent
    while await client.frame() is not None:
        pass  # whatever was in flight, the socket ends
    await client.close()
    await asyncio.sleep(0)
    assert len(asyncio.all_tasks()) <= baseline
    assert _refuses(port)
    with pytest.raises(RuntimeError, match="not running"):
        _ = fake.url
    with pytest.raises(RuntimeError, match="not running"):
        _ = fake.ws_url


async def test_start_twice_is_a_no_op_and_only_loopback_binds() -> None:
    fake = FakeMiniserver()
    with pytest.raises(ValueError, match=r"127\.0\.0\.1"):
        await fake.start(host="0.0.0.0")  # noqa: S104 - the refusal under test
    await fake.start()
    url = fake.url
    await fake.start()
    assert fake.url == url
    await fake.stop()


async def test_run_fake_miniserver_stops_on_exit() -> None:
    async with run_fake_miniserver(FakeMiniserverConfig(seed=2)) as fake:
        port = int(fake.url.rsplit(":", 1)[1])
        assert fake.connections == 0
    assert _refuses(port)


async def test_the_factory_stops_every_fake() -> None:
    factory = FakeMiniserverFactory()
    first = await factory.create(FakeMiniserverConfig(seed=1))
    second = await factory(FakeMiniserverConfig(seed=2))
    ports = [int(fake.url.rsplit(":", 1)[1]) for fake in (first, second)]
    await factory.stop(first)
    await factory.stop(first)  # a fake already stopped is fine
    assert _refuses(ports[0])
    await factory.aclose()
    assert _refuses(ports[1])
    await factory.aclose()


async def test_the_connection_counter_counts_websockets(miniserver_client_session: aiohttp.ClientSession) -> None:
    async with run_fake_miniserver(FakeMiniserverConfig(seed=4)) as fake:
        for _ in range(2):
            client = await RawClient(miniserver_client_session, fake).open()
            await client.close()
        assert fake.connections_opened == 2
        await asyncio.sleep(0.05)
        assert fake.connections == 0  # the counter of open sockets


async def test_the_http_reply_sink_closes_quietly() -> None:
    sink = _NullWebSocket()
    await sink.send_bytes(b"\x03")
    await sink.send_str("text")
    assert await sink.close(code=1000, drain=False) is True
    assert (sink.closed, sink.texts) == (True, ["text"])


async def test_the_default_fixture_serves_the_synthetic_device(fake_miniserver: FakeMiniserver) -> None:
    """Testing §7.1: ``fake_miniserver`` runs the default config — the synthetic house, gate on."""
    assert fake_miniserver.config == FakeMiniserverConfig()
    assert fake_miniserver.states[INFO_STATE_UUID] == 21.5


async def test_a_frame_for_a_closed_socket_is_dropped(miniserver_client_session: aiohttp.ClientSession) -> None:
    async with run_fake_miniserver(FakeMiniserverConfig(seed=5)) as fake:
        client = await RawClient(miniserver_client_session, fake).open()
        await client.authenticate()
        await client.enable_status()
        fake.inject(Fault.CLOSE_4004)
        fake.push(INFO_STATE_UUID, 9.0)  # queued behind the close: never written
        frames = []
        while (frame := await client.frame()) is not None:
            frames.append(frame)
        assert frames == []
        assert client.ws is not None
        assert client.ws.close_code == 4004


async def test_a_binary_frame_from_a_client_is_ignored(miniserver_client_session: aiohttp.ClientSession) -> None:
    async with run_fake_miniserver(FakeMiniserverConfig(seed=6)) as fake:
        client = await RawClient(miniserver_client_session, fake).open()
        assert client.ws is not None
        await client.ws.send_bytes(b"\x03\x00")
        await client.send("keepalive")
        assert await client.frame() == bytes.fromhex("0306000000000000")
        assert [command.route for command in fake.sent] == ["keepalive"]
