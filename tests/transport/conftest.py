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

The overrides reach into the kit's private hooks on purpose: that is the
"smallest test-local stub" the dispatch allows until the testing lane lands,
and it is deleted then.
"""

from __future__ import annotations

import asyncio
import base64
import json
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp
import pytest
from aiohttp import web

from aioloxone.protocol.framing import MessageType
from aioloxone.testing import FakeMiniserver, FakeMiniserverConfig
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

    def _issue_token(self, connection: Any, args: tuple[str, ...]) -> str:
        value = json.loads(super()._issue_token(connection, args))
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
