"""Nothing the fake opens outlives it: ports, sockets, connections, tasks.

A test kit that leaks a listener is worse than one that fails: the next test
picks up a stray port, and a leaked task keeps a device alive for the whole
session.  These tests measure the process, not just the object, so a hidden
``create_task`` in the fake shows up here.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final

import aiohttp
import pytest

from aioloxone.protocol import commands
from aioloxone.testing import SWITCH_STATE_UUID, FakeMiniserver, FakeMiniserverConfig, run_fake_miniserver

from .harness import Driver

if TYPE_CHECKING:
    from aioloxone.testing import FakeMiniserverFactory

#: The errors "nobody is listening" arrives as, on this platform and the next.
_REFUSED: Final = (aiohttp.ClientConnectorError, aiohttp.ClientOSError, ConnectionError, TimeoutError)

#: A real route to probe the port with: the root path matches no GET route, so
#: aiohttp answers ``405`` there and would look "alive" after a stop too.
_PROBE_PATH: Final = "/jdev/cfg/apiKey"


async def _refused(url: str) -> bool:
    """Whether nothing listens on ``url`` any more."""
    try:
        async with (
            aiohttp.ClientSession() as probe,
            probe.get(f"{url}{_PROBE_PATH}", timeout=aiohttp.ClientTimeout(total=1)) as response,
        ):
            await response.read()
    except _REFUSED:
        return True
    return False


async def _wait_for(predicate: Callable[[], bool | Awaitable[bool]], *, attempts: int = 100) -> bool:
    """Poll a cheap predicate until it holds or the attempts run out.

    Teardown is asynchronous (the server notices a closed socket on its own
    schedule), so "eventually" needs a loop — but a bounded one that reports
    ``False`` instead of hanging the suite.
    """
    for _ in range(attempts):
        result = predicate()
        if inspect.isawaitable(result):
            result = await result
        if result:
            return True
        await asyncio.sleep(0.01)
    return False


async def test_stop_frees_the_port(fake_miniserver_factory: FakeMiniserverFactory) -> None:
    """After ``stop`` the port answers nothing — no half-listening socket."""
    fake = await fake_miniserver_factory.create()
    url = fake.url
    async with (
        aiohttp.ClientSession() as session,
        session.get(f"{url}{_PROBE_PATH}") as response,
    ):
        assert response.status == 200
    await fake_miniserver_factory.stop(fake)
    assert await _wait_for(lambda: _refused(url)) is True


async def test_stop_is_idempotent(fake_miniserver_factory: FakeMiniserverFactory) -> None:
    """A fixture that stops what the test already stopped must not raise."""
    fake = await fake_miniserver_factory.create()
    await fake.stop()
    await fake.stop()


async def test_start_refuses_a_non_loopback_host() -> None:
    """AGENTS.md rule 1: a test kit never listens on a reachable interface."""
    fake = FakeMiniserver(FakeMiniserverConfig())
    with pytest.raises(ValueError, match="loopback only"):
        await fake.start(host="0.0.0.0")  # noqa: S104


async def test_run_fake_miniserver_shuts_down_on_exit() -> None:
    """The pytest-free entry point closes what it opened, fault or no fault."""
    async with run_fake_miniserver(FakeMiniserverConfig(seed=3)) as fake:
        url = fake.url
        async with (
            aiohttp.ClientSession() as session,
            session.get(f"{url}{_PROBE_PATH}") as response,
        ):
            assert response.status == 200
    assert await _refused(url) is True


async def test_run_fake_miniserver_shuts_down_after_an_error() -> None:
    """An exception inside the block still stops the listener."""

    class BoomError(RuntimeError):
        """The point of this test."""

    urls: list[str] = []

    async def boom() -> None:
        async with run_fake_miniserver() as fake:
            urls.append(fake.url)
            raise BoomError

    with pytest.raises(BoomError):
        await boom()
    assert await _refused(urls[0]) is True


async def test_connections_count_follows_the_clients(
    fake_miniserver: FakeMiniserver,
    client_session: aiohttp.ClientSession,
) -> None:
    """A client that goes away is forgotten; the fake does not accumulate sockets."""
    assert fake_miniserver.connections == 0
    client = await Driver.connect(fake_miniserver, client_session)
    assert fake_miniserver.connections == 1
    await client.close()
    assert await _wait_for(lambda: fake_miniserver.connections == 0) is True


async def test_no_task_outlives_the_fake(client_session: aiohttp.ClientSession) -> None:
    """Start, log in, subscribe, push, disconnect, stop — and be even again.

    Compared with the task count *before* the fake existed, so the pytest and
    aiohttp tasks this session owns anyway do not matter; only a task the fake
    (or a driver) forgot to cancel shows up as a difference.
    """
    baseline = len(asyncio.all_tasks())
    fake = FakeMiniserver(FakeMiniserverConfig(seed=5))
    await fake.start()
    try:
        client = await Driver.connect(fake, client_session)
        await client.authenticate(datetime.now(UTC), http=client_session)
        await client.enable_status_updates()
        await client.send(commands.io(SWITCH_STATE_UUID, "on"))
        fake.push(SWITCH_STATE_UUID, 1.0)
        await client.close()
        await fake.stop()
    finally:
        await fake.stop()
    assert await _wait_for(lambda: len(asyncio.all_tasks()) <= baseline) is True


async def test_a_socket_left_open_is_closed_by_stop(
    fake_miniserver_factory: FakeMiniserverFactory,
    client_session: aiohttp.ClientSession,
) -> None:
    """The fault tests leave half-open sockets; ``stop`` must not leave them hanging."""
    fake = await fake_miniserver_factory.create()
    ws = await client_session.ws_connect(fake.ws_url)
    await ws.send_str(commands.keepalive())
    await fake.stop()
    # aiohttp has no background reader: the close frame is only seen when the
    # client reads, which is exactly what a client-side watchdog must do.
    message = await ws.receive(timeout=1.0)
    assert message.type is aiohttp.WSMsgType.CLOSE
    assert ws.closed is True


async def test_factory_stops_every_fake_it_created(
    fake_miniserver_factory: FakeMiniserverFactory,
) -> None:
    """Two devices, one teardown: both ports are gone afterwards."""
    first = await fake_miniserver_factory.create()
    second = await fake_miniserver_factory.create()
    urls = (first.url, second.url)
    await fake_miniserver_factory.aclose()
    assert urls[0] != urls[1], "each fake needs its own ephemeral port"
    for url in urls:
        assert await _refused(url) is True
