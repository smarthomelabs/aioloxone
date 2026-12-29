"""Fixtures for the transport tests: the fake Miniserver, a recording session, a manual clock.

The rule of this directory: no mock of ``aiohttp`` and no patch of the shipped
fake. Every test talks to a real ``aiohttp`` server over loopback — the shipped
:class:`~aioloxone.testing.FakeMiniserver`, steered through its public API only
(``docs/spec/testing.md``): config knobs (§3), ``inject``/``clear_faults`` with
``route=``/``path=``/``count=`` (§4.1a), ``add_handler`` (§5.4),
``accept_token``/``revoke_token`` (§5.5) and the ``sent`` record (§5.1).
"""

from __future__ import annotations

import asyncio
import contextlib
import random
import ssl
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp
import pytest
import yarl
from aiohttp import web

from aioloxone.contract import (
    AuthRequired,
    Command,
    ConnectionChanged,
    ConnectionState,
    OutOfService,
    SessionEvent,
    SlotsExhausted,
    StructureChanged,
)
from aioloxone.errors import LoxoneError
from aioloxone.testing import SWITCH_ACTION_UUID, FakeMiniserver, FakeMiniserverConfig, Fault
from aioloxone.transport import MiniserverClient
from aioloxone.transport.cloud import DialTarget

USER = "loxone"
PASSWORD = "fake-password"  # noqa: S105 - the fake's synthetic default credential
STRUCTURE_FILE = "data/LoxAPP3.json"


def spec_config(**overrides: Any) -> FakeMiniserverConfig:
    """Return the fake's config for these tests: the LL ``authwithtoken`` form, a fixed seed."""
    values: dict[str, Any] = {"auth_with_token_bare": False, "seed": 6}
    values.update(overrides)
    return FakeMiniserverConfig(**values)


@pytest.fixture
async def fake_factory() -> AsyncIterator[Callable[..., Any]]:
    """Start :class:`FakeMiniserver` instances on loopback; stop them all afterwards."""
    started: list[FakeMiniserver] = []

    async def make(config: FakeMiniserverConfig | None = None) -> FakeMiniserver:
        fake = FakeMiniserver(config or spec_config())
        await fake.start()
        started.append(fake)
        return fake

    try:
        yield make
    finally:
        for fake in started:
            await fake.stop()


@pytest.fixture
async def fake(fake_factory: Callable[..., Any]) -> FakeMiniserver:
    """One started :class:`FakeMiniserver` with the default config."""
    made: FakeMiniserver = await fake_factory()
    return made


@dataclass
class RequestLog:
    """Every HTTP request and websocket upgrade the injected session's connector made."""

    paths: list[str] = field(default_factory=list)
    urls: list[yarl.URL] = field(default_factory=list)

    async def on_request_start(
        self, session: aiohttp.ClientSession, context: Any, params: aiohttp.TraceRequestStartParams
    ) -> None:
        """Record one request's path and URL (the trace hook of the injected session)."""
        del session, context
        self.paths.append(params.url.path)
        self.urls.append(params.url)


@pytest.fixture
def request_log() -> RequestLog:
    """The record of the injected session's requests."""
    return RequestLog()


@pytest.fixture
async def http(request_log: RequestLog) -> AsyncIterator[aiohttp.ClientSession]:
    """The caller-owned session the client is handed, with a request trace attached."""
    trace = aiohttp.TraceConfig()
    trace.on_request_start.append(request_log.on_request_start)
    async with aiohttp.ClientSession(trace_configs=[trace]) as session:
        yield session


class ManualClock:
    """A clock that moves only when a test says so: no test sleeps on the wall clock."""

    def __init__(self) -> None:
        """Start at monotonic 0 and the current wall time."""
        self._t = 0.0
        self._wall = datetime.now(UTC)
        self._sleepers: list[tuple[float, asyncio.Future[None]]] = []
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        """Return the wall time, moved by every advance."""
        return self._wall + timedelta(seconds=self._t)

    def monotonic(self) -> float:
        """Return the manual monotonic reading."""
        return self._t

    async def sleep(self, seconds: float) -> None:
        """Block until :meth:`advance` passes the deadline."""
        self.sleeps.append(seconds)
        future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._sleepers.append((self._t + seconds, future))
        await future

    async def jump_wall(self, seconds: float) -> None:
        """Move only the wall clock and wake every sleeper once (a spurious wake-up each loop tolerates)."""
        self._wall += timedelta(seconds=seconds)
        sleepers, self._sleepers = self._sleepers, []
        for _, future in sleepers:
            if not future.done():
                future.set_result(None)
        await settle()

    async def advance(self, seconds: float) -> None:
        """Move the clock and wake every sleeper whose deadline passed."""
        self._t += seconds
        due = [(deadline, future) for deadline, future in self._sleepers if deadline <= self._t]
        self._sleepers = [item for item in self._sleepers if item not in due]
        for _, future in due:
            if not future.done():
                future.set_result(None)
        await settle()


async def settle(rounds: int = 20) -> None:
    """Let ready callbacks run (loopback I/O included) without wall-clock sleeping."""
    for _ in range(rounds):
        await asyncio.sleep(0)


def supervisor_sleeping(client: MiniserverClient, clock: ManualClock, delay: float) -> bool:
    """Whether the *supervisor* sleeps exactly ``delay`` on the manual clock right now.

    Not "some sleeper is pending": an open pass sleeps its own keepalive and
    read-timeout gaps on the same clock, so a predicate that only counts
    sleepers is true while the first pass is still running and says nothing
    about the supervisor (WP L.13).
    """
    supervisor = client._supervisor  # noqa: SLF001 - the supervisor's own reading
    if supervisor is None or supervisor.next_delay != pytest.approx(delay):
        return False
    due = clock._t + delay  # noqa: SLF001 - the manual clock's own reading
    pending = [deadline for deadline, future in clock._sleepers if not future.done()]  # noqa: SLF001
    return any(abs(deadline - due) < 1e-9 for deadline in pending)


async def eventually(predicate: Callable[[], bool], *, rounds: int = 400) -> None:
    """Yield to the loop until ``predicate`` holds; fail after ``rounds`` short waits."""
    for _ in range(rounds):
        if predicate():
            return
        await asyncio.sleep(0.005)
    message = "condition never held"
    raise AssertionError(message)


def make_client(fake: FakeMiniserver, http: aiohttp.ClientSession, **overrides: Any) -> MiniserverClient:
    """Build a client for ``fake`` on the injected session."""
    values: dict[str, Any] = {"user": USER, "password": PASSWORD, "ssl": False}
    values.update(overrides)
    host = values.pop("host", fake.url)
    return MiniserverClient(http, host, **values)


@pytest.fixture
async def clients() -> AsyncIterator[list[MiniserverClient]]:
    """Clients a test built; every one is closed afterwards."""
    built: list[MiniserverClient] = []
    try:
        yield built
    finally:
        for client in built:
            await client.close()


@pytest.fixture
async def serve() -> AsyncIterator[Callable[..., Any]]:
    """Serve a small local ``aiohttp`` app on loopback (a stand-in for a cloud service or a device)."""
    runners: list[web.AppRunner] = []

    async def start(app: web.Application, *, ssl_context: ssl.SSLContext | None = None) -> DialTarget:
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, host="127.0.0.1", port=0, ssl_context=ssl_context)
        await site.start()
        runners.append(runner)
        port = int(runner.addresses[0][1])
        if ssl_context is not None:
            return DialTarget(scheme="https", host="localhost", port=port)
        return DialTarget(scheme="http", host="127.0.0.1", port=port)

    try:
        yield start
    finally:
        for runner in runners:
            await runner.cleanup()


class InstantClock(ManualClock):
    """A manual clock whose sleeps return at once, recording what was asked (HTTP back-off only)."""

    async def sleep(self, seconds: float) -> None:
        """Record the delay and advance past it."""
        self.sleeps.append(seconds)
        self._t += seconds
        await asyncio.sleep(0)


# ---------------------------------------------------------------- a supervised client (WP-A.7)

#: The fixed jitter factor: every scheduled delay is ``0.75 · 2ⁿ`` (or a row's floor).
FACTOR = 0.75


class FixedRng(random.Random):
    """A jitter source that always draws ``FACTOR`` (transport §7.3's injected RNG)."""

    def uniform(self, a: float, b: float) -> float:
        assert (a, b) == (0.5, 1.0)
        return FACTOR


def describe(event: SessionEvent) -> tuple[Any, ...] | None:
    """Reduce an event to what a row test asserts; states, tables and tokens are left out."""
    if isinstance(event, ConnectionChanged):
        return ("flip", event.state.value, event.reason, event.close_code)
    if isinstance(event, AuthRequired):
        return ("auth_required", event.reason)
    if isinstance(event, SlotsExhausted):
        return ("slots_exhausted", event.code)
    if isinstance(event, OutOfService):
        return ("out_of_service",)
    if isinstance(event, StructureChanged):
        return ("structure_changed",)
    return None


@dataclass
class Live:
    """A client started with ``run()`` on a manual clock, and what it emitted since it went live."""

    client: MiniserverClient
    clock: ManualClock
    fake: FakeMiniserver
    events: list[SessionEvent] = field(default_factory=list)
    task: asyncio.Task[None] | None = None

    def __post_init__(self) -> None:
        self.client.subscribe_events(self.events.append)

    @property
    def seen(self) -> list[tuple[Any, ...]]:
        return [described for event in self.events if (described := describe(event)) is not None]

    def mark(self) -> int:
        """Return the position in the fake's record; :meth:`routes_since` reads from there."""
        return len(self.fake.sent)

    def routes_since(self, mark: int) -> list[str]:
        """The websocket routes since ``mark`` (the fake records the HTTP probe too, testing §5.1)."""
        return [sent.route for sent in self.fake.sent[mark:] if sent.transport == "ws" and sent.route != "keepalive"]

    async def end_pass_with(self, fault: Fault, **params: Any) -> None:
        """Arm ``fault`` for the next command and send one, so the live pass ends on it."""
        self.fake.inject(fault, **params)
        with contextlib.suppress(LoxoneError):
            await self.client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))

    def sleeping(self, delay: float) -> bool:
        """Whether the supervisor sleeps exactly ``delay`` on the manual clock right now."""
        return supervisor_sleeping(self.client, self.clock, delay)

    async def back_off(self, delay: float) -> None:
        """Wait until the supervisor sleeps ``delay``, then move the clock past it."""
        await eventually(lambda: self.sleeping(delay))
        await self.clock.advance(delay)

    async def connected(self) -> None:
        await eventually(
            lambda: self.client.state is ConnectionState.CONNECTED and self.client._channel is not None  # noqa: SLF001
        )
        # The state is ahead of delivery (transport §4.4.5): wait until the flip reached ``events`` too.
        await self.client._barrier()  # noqa: SLF001


async def start_live(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], **kw: Any) -> Live:
    clock = ManualClock()
    client = make_client(fake, http, clock=clock, rng=FixedRng(), **kw)
    clients.append(client)
    live = Live(client, clock, fake)
    live.task = asyncio.create_task(client.run())
    await live.connected()
    live.events.clear()
    return live


async def finish(live: Live) -> None:
    await live.client.close()
    assert live.task is not None
    await asyncio.wait_for(live.task, 5)


async def start_first_pass(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], **kw: Any) -> Live:
    """Start ``run()`` and return at once: the first pass is the test's to observe (ruling 2026-11-11)."""
    clock = ManualClock()
    client = make_client(fake, http, clock=clock, rng=FixedRng(), **kw)
    clients.append(client)
    live = Live(client, clock, fake)
    live.task = asyncio.create_task(client.run())
    return live
