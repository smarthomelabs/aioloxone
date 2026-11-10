"""Fixtures for the transport tests: the fake Miniserver, a recording session, a manual clock.

The rule of this directory: no mock of ``aiohttp`` and no patch of the shipped
fake. Every test talks to a real ``aiohttp`` server over loopback.

**The bridge stub.** ``aioloxone.testing`` is still the pre-R.3 kit; the R.3
testing lane rebuilds it after this package (WP-G.10 §2.4). Four of its answers
predate the specs this transport is built from, so :class:`SpecFake` — a
test-local subclass, nothing shipped — answers them the way ``docs/spec/testing.md``
§2 states them, and nothing else:

* ``jdev/cfg/apiKey`` answers transport §2.7's single-quoted pseudo-JSON
  (testing §2, row "``jdev/cfg/apiKey`` answers exactly transport §2.7's shape");
* an ``fenc`` reply carries its **value** encrypted (auth §7.7; testing §2's
  "``fenc`` encrypts the reply value too");
* ``jdev/sys/getkey`` mints a one-time key (auth §4.4a; testing §2's one-time row);
* ``jdev/sps/LoxAPPversion3`` and ``data/LoxAPP3.json`` are answered on the
  authenticated websocket, the file as a header plus a text body under
  identifier 1 or 0 (transport §3.4; testing §2, §3 ``file_identifier``).

WP-A.7 adds one behaviour and one knob. A token the fake issues is accepted on
every later socket (``accept_token`` of testing §5.5, applied to the fake's own
tokens), as a device keeps the tokens it issued until they expire; the kit
forgets them with the socket, so a reconnect could never reuse its token. The
knobs are ``scripted_codes``: a route → queue of LL codes the fake
answers before it falls back to its normal answer (a booting Miniserver's 401s
on ``getjwt``, a 423 or 477 on ``authwithtoken``). The kit can inject 477, 503
and 901 on "the next command" only, which on a reconnect is the key exchange;
the policy rows need the code on one named command — and ``file_gate``, an
event the file answer waits for, and ``held_replies``, a route → event whose
command is answered only once the event is set (off the frame loop), so a test
can put a command's reply inside the file window deterministically.

The overrides reach into the kit's private hooks on purpose: that is the
"smallest test-local stub" the dispatch allows until the testing lane lands,
and it is deleted then.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import random
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp
import pytest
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
from aioloxone.protocol.framing import MessageType
from aioloxone.testing import SWITCH_ACTION_UUID, FakeMiniserver, FakeMiniserverConfig, Fault
from aioloxone.testing.encoding import encode_header
from aioloxone.transport import MiniserverClient
from aioloxone.transport.cloud import DialTarget

USER = "loxone"
PASSWORD = "fake-password"  # noqa: S105 - the fake's synthetic default credential
STRUCTURE_FILE = "data/LoxAPP3.json"


class SpecFake(FakeMiniserver):
    """The shipped fake with the four spec-shaped answers this package needs (see module doc)."""

    def __init__(self, config: FakeMiniserverConfig | None = None) -> None:
        """Build the fake; the knobs below are the stub's own."""
        super().__init__(config)
        self.https_status: int | None = None
        self.probe_version: str | None = None
        self.file_identifier: int = int(MessageType.BINARY_FILE)
        self.file_close_code: int | None = None
        self.file_delay: float = 0.0
        self.file_answer: str | None = None
        self.file_answered_at: float | None = None
        self.weak_password = False
        self.scripted_codes: dict[str, list[int]] = {}
        self.file_gate: asyncio.Event | None = None
        self.held_replies: dict[str, asyncio.Event] = {}

    def _issue_token(self, connection: Any, args: tuple[str, ...]) -> str:
        value = json.loads(super()._issue_token(connection, args))
        self.accept_token(value["token"])  # a device keeps what it issued across sockets
        value["unsecurePass"] = self.weak_password
        return json.dumps(value, separators=(",", ":"))

    async def _handle_api_key(self, request: Any) -> Any:
        fields = {
            "snr": self.config.serial,
            "version": self.probe_version or self.config.firmware_version,
            "key": self.config.api_key,
            "local": True,
            "isInTrust": False,
        }
        if self.https_status is not None:
            fields["httpsStatus"] = self.https_status
        value = "{" + ", ".join(f"'{key}': {_pseudo(item)}" for key, item in fields.items()) + "}"
        del request
        return self._ll_http("jdev/cfg/apiKey", value)

    async def _auth_command(self, connection: Any, command: str, route: str, args: tuple[str, ...]) -> Any:
        scripted = self.scripted_codes.get(route)
        if scripted:
            return "0", scripted.pop(0)
        if route == "jdev/sys/getkey":
            return self._getkey2(connection, (connection.user or self.config.username,)), 200
        return await super()._auth_command(connection, command, route, args)

    async def _command(self, connection: Any, command: str, route: str, args: tuple[str, ...]) -> Any:
        if route.lower() == "jdev/sps/loxappversion3":
            if not connection.authenticated:
                return "0", 400
            return self.last_modified, 200
        return await super()._command(connection, command, route, args)

    async def _answer_command(  # noqa: PLR0913 - the kit's own hook signature
        self,
        connection: Any,
        command: str,
        route: str,
        args: tuple[str, ...],
        *,
        encrypted: bool,
        fenc: bool,
        salt: str,
    ) -> None:
        held = self.held_replies.pop(route, None)
        if held is not None:
            # Answer this command later, off the frame loop, so the fake goes on
            # serving the next frames (the kit serves frames one at a time).
            answer = super()._answer_command

            async def later() -> None:
                await held.wait()
                await answer(connection, command, route, args, encrypted=encrypted, fenc=fenc, salt=salt)

            self._spawn(later())
            return
        if command != STRUCTURE_FILE:
            await super()._answer_command(connection, command, route, args, encrypted=encrypted, fenc=fenc, salt=salt)
            return
        self._record(connection, command, route, args, encrypted=encrypted, transport="ws")
        if not connection.authenticated:
            await self._send_ll(connection, command, 400, "0")
            return
        if self.file_close_code is not None:
            await self._close_with(connection, self.file_close_code)
            return
        if self.file_delay:
            await asyncio.sleep(self.file_delay)
        if self.file_gate is not None:
            await self.file_gate.wait()  # the test decides when the file answer goes out
        if self.file_answer is not None:
            await self._send_raw(connection, self.file_answer)  # a text answer that is not the file
            return
        body = json.dumps(self._structure, separators=(",", ":"))
        await self._send_raw(connection, encode_header(MessageType(self.file_identifier), body.encode()))
        await self._send_raw(connection, body)
        self.file_answered_at = time.monotonic()

    async def _send_ll(  # noqa: PLR0913 - the kit's own hook signature
        self,
        connection: Any,
        control: str,
        code: int,
        value: str,
        *,
        fenc: bool = False,
        salt_prefix: str = "",
    ) -> None:
        if not fenc or connection.session is None:
            await super()._send_ll(connection, control, code, value, salt_prefix=salt_prefix)
            return
        cipher = base64.b64encode(connection.session.aes_encrypt(value)).decode("ascii")
        key = "code" if value.startswith("{") else "Code"
        text = json.dumps({"LL": {"control": control, key: code, "value": cipher}}, separators=(",", ":"))
        await self._send_raw(connection, text)


def _pseudo(value: object) -> str:
    """Render one probe field the way transport §2.7 shows it: single quotes, bare literals."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    return f"'{value}'"


def spec_config(**overrides: Any) -> FakeMiniserverConfig:
    """Return the fake's config for these tests: the LL ``authwithtoken`` form, a fixed seed."""
    values: dict[str, Any] = {"auth_with_token_bare": False, "seed": 6}
    values.update(overrides)
    return FakeMiniserverConfig(**values)


@pytest.fixture
async def fake_factory() -> AsyncIterator[Callable[..., Any]]:
    """Start :class:`SpecFake` instances on loopback; stop them all afterwards."""
    started: list[SpecFake] = []

    async def make(config: FakeMiniserverConfig | None = None) -> SpecFake:
        fake = SpecFake(config or spec_config())
        await fake.start()
        started.append(fake)
        return fake

    try:
        yield make
    finally:
        for fake in started:
            await fake.stop()


@pytest.fixture
async def fake(fake_factory: Callable[..., Any]) -> SpecFake:
    """One started :class:`SpecFake` with the default config."""
    made: SpecFake = await fake_factory()
    return made


@dataclass
class RequestLog:
    """Every HTTP request and websocket upgrade the injected session's connector made."""

    paths: list[str] = field(default_factory=list)

    async def on_request_start(
        self, session: aiohttp.ClientSession, context: Any, params: aiohttp.TraceRequestStartParams
    ) -> None:
        """Record one request's path (the trace hook of the injected session)."""
        del session, context
        self.paths.append(params.url.path)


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


async def eventually(predicate: Callable[[], bool], *, rounds: int = 400) -> None:
    """Yield to the loop until ``predicate`` holds; fail after ``rounds`` short waits."""
    for _ in range(rounds):
        if predicate():
            return
        await asyncio.sleep(0.005)
    message = "condition never held"
    raise AssertionError(message)


def make_client(fake: SpecFake, http: aiohttp.ClientSession, **overrides: Any) -> MiniserverClient:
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

    async def start(app: web.Application) -> DialTarget:
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, host="127.0.0.1", port=0)
        await site.start()
        runners.append(runner)
        port = int(runner.addresses[0][1])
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


class Live:
    """A client started with ``run()`` on a manual clock, and what it emitted since it went live."""

    def __init__(self, client: MiniserverClient, clock: ManualClock, fake: SpecFake) -> None:
        self.client = client
        self.clock = clock
        self.fake = fake
        self.events: list[SessionEvent] = []
        self.task: asyncio.Task[None] | None = None
        client.subscribe_events(self.events.append)

    @property
    def seen(self) -> list[tuple[Any, ...]]:
        return [described for event in self.events if (described := describe(event)) is not None]

    def mark(self) -> int:
        """Return the position in the fake's record; :meth:`routes_since` reads from there."""
        return len(self.fake.sent)

    def routes_since(self, mark: int) -> list[str]:
        return [sent.route for sent in self.fake.sent[mark:] if sent.route != "keepalive"]

    async def end_pass_with(self, fault: Fault, **params: Any) -> None:
        """Arm ``fault`` for the next command and send one, so the live pass ends on it."""
        self.fake.inject(fault, **params)
        with contextlib.suppress(LoxoneError):
            await self.client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))

    def sleeping(self, delay: float) -> bool:
        """Whether the supervisor sleeps exactly ``delay`` on the manual clock right now."""
        due = self.clock._t + delay  # noqa: SLF001 - the manual clock's own reading
        pending = [deadline for deadline, future in self.clock._sleepers if not future.done()]  # noqa: SLF001
        return self.client._supervisor.next_delay == pytest.approx(delay) and any(  # noqa: SLF001
            abs(deadline - due) < 1e-9 for deadline in pending
        )

    async def back_off(self, delay: float) -> None:
        """Wait until the supervisor sleeps ``delay``, then move the clock past it."""
        await eventually(lambda: self.sleeping(delay))
        await self.clock.advance(delay)

    async def connected(self) -> None:
        await eventually(
            lambda: self.client.state is ConnectionState.CONNECTED and self.client._channel is not None  # noqa: SLF001
        )


async def start_live(fake: SpecFake, http: aiohttp.ClientSession, clients: list[Any], **kw: Any) -> Live:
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


async def start_first_pass(fake: SpecFake, http: aiohttp.ClientSession, clients: list[Any], **kw: Any) -> Live:
    """Start ``run()`` and return at once: the first pass is the test's to observe (ruling 2026-11-11)."""
    clock = ManualClock()
    client = make_client(fake, http, clock=clock, rng=FixedRng(), **kw)
    clients.append(client)
    live = Live(client, clock, fake)
    live.task = asyncio.create_task(client.run())
    return live
