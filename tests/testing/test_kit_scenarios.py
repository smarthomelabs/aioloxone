"""Client-side conformance scenarios of ``docs/spec/testing.md`` §9.3, through the harness.

These drive the real :class:`aioloxone.transport.MiniserverClient` (and its
supervisor, ``run()``) against the fake: conformance of the client with the
fake as the device. They are **not** self-tests of the fake — §8.3 keeps those
on raw aiohttp and the protocol primitives, in the other modules of this
package. Each test names the pin id it proves.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import aiohttp
import pytest

from aioloxone.contract import AuthRequired, ConnectionState, TokenChanged, TokenData, WeatherEntry, WeatherEvent
from aioloxone.errors import (
    LoxoneAuthError,
    LoxoneCommandRejected,
    LoxoneConnectionError,
    LoxoneInvalidCredentialsError,
    LoxoneTimeoutError,
)
from aioloxone.protocol.tables import WeatherTableEntry
from aioloxone.testing import (
    INFO_STATE_UUID,
    FakeMiniserver,
    FakeMiniserverConfig,
    Fault,
    LlCode401,
    MiniserverHarness,
    run_harness,
)
from aioloxone.transport.policy import should_escalate_auth_failure
from aioloxone.transport.rules import initial_tables_complete

VECTORS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors"


def _vectors(prefix: str) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = json.loads((VECTORS / "transport.json").read_text(encoding="utf-8"))["cases"]
    return [case for case in cases if case["id"].startswith(prefix)]


class ScaledClock:
    """A clock a thousand times faster than the wall: back-off and windows run in milliseconds.

    The supervisor's back-off (1 s, 2 s, … 300 s) and transport §7.5's 300-second
    escalation line become fractions of a second, while every relative order —
    keepalive before watchdog, back-off before the next pass — stays the one
    the client sees on real time.
    """

    def __init__(self, factor: float = 1000.0) -> None:
        self._factor = factor
        self._start = time.monotonic()
        self._wall = datetime.now(UTC)

    def monotonic(self) -> float:
        return (time.monotonic() - self._start) * self._factor

    def now(self) -> datetime:
        return self._wall + timedelta(seconds=self.monotonic())

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds / self._factor)


def _harnessed(
    miniserver_client_session: aiohttp.ClientSession, window: float = 2.0, **config: Any
) -> AbstractAsyncContextManager[MiniserverHarness]:
    return run_harness(
        client_session=miniserver_client_session,
        config=FakeMiniserverConfig(seed=9, **config),
        initial_tables_window=window,
    )


async def _until(predicate: Callable[[], bool], limit: float = 5.0) -> None:
    async with asyncio.timeout(limit):
        while not predicate():  # noqa: ASYNC110 - the predicate reads the fake and the client; no event to wait on
            await asyncio.sleep(0.01)


def _routes(fake: FakeMiniserver, start: int = 0) -> list[str]:
    sent = fake.sent[start:]
    return [command.route for command in sent if command.transport == "ws" and command.route != "keepalive"]


@pytest.fixture
async def make_fake() -> AsyncIterator[Callable[..., Awaitable[FakeMiniserver]]]:
    """Started fakes (seed 9); stopped afterwards."""
    fakes: list[FakeMiniserver] = []

    async def build(**config: Any) -> FakeMiniserver:
        fake = FakeMiniserver(FakeMiniserverConfig(seed=9, **config))
        await fake.start()
        fakes.append(fake)
        return fake

    yield build
    for fake in fakes:
        await fake.stop()


async def _stored_token(miniserver_client_session: aiohttp.ClientSession, fake: FakeMiniserver) -> TokenData:
    tokens: list[TokenData] = []
    async with run_harness(client_session=miniserver_client_session, fake=fake) as harness:
        harness.session.subscribe_events(
            lambda event: tokens.append(event.token) if isinstance(event, TokenChanged) else None
        )
        await harness.session.connect()
    assert len(tokens) == 1
    return tokens[0]


# -- the predicate vectors the table knobs feed (§3: initial_tables, ack_after_tables) ------


@pytest.mark.parametrize("case", _vectors("initial-"), ids=[case["id"] for case in _vectors("initial-")])
def test_initial_vectors(case: dict[str, Any]) -> None:
    given = case["given"]["initial"]
    arrived = {int(key): value for key, value in given["arrived"].items()}
    complete = initial_tables_complete(acked=given["acked"], arrived=arrived, now=given["now"], window=given["window"])
    assert complete is case["expect"]


@pytest.mark.parametrize("case", _vectors("escalate-"), ids=[case["id"] for case in _vectors("escalate-")])
def test_escalate_vectors(case: dict[str, Any]) -> None:
    """``escalate-*``: the helper the ``ll_code_401`` knob's quiet-retry scenario drives (§3 pin)."""
    given = case["given"]["escalate"]
    assert should_escalate_auth_failure(given["consecutive"], given["first_failure"], given["now"]) is case["expect"]


# -- tables and the structure ----------------------------------------------------------------


async def test_kit_empty_table_window(miniserver_client_session: aiohttp.ClientSession) -> None:
    """``kit-empty-table-window``: announced-empty value and text tables complete the pass; empty house."""
    async with _harnessed(miniserver_client_session, states={}, announce_empty_tables=True) as harness:
        await harness.setup()
        assert harness.session.state is ConnectionState.CONNECTED
        snapshot = harness.session.snapshot()
        assert snapshot is not None
        assert dict(snapshot.states) == {}


async def test_kit_empty_table_window_without_the_announcement_times_out(
    miniserver_client_session: aiohttp.ClientSession,
) -> None:
    async with _harnessed(miniserver_client_session, window=0.3, states={}) as harness:
        await harness.session.connect()
        with pytest.raises(LoxoneTimeoutError):
            await harness.session.start_updates()


async def test_kit_ack_after_tables(miniserver_client_session: aiohttp.ClientSession) -> None:
    """``kit-ack-after-tables``: the ack after the first table, and the pass **completes** (CONNECTED)."""
    async with _harnessed(miniserver_client_session, window=0.5, ack_after_tables=True) as harness:
        await harness.setup()
        assert harness.session.state is ConnectionState.CONNECTED
        snapshot = harness.session.snapshot()
        assert snapshot is not None
        assert snapshot.states[INFO_STATE_UUID].value == 21.5


async def test_harness_push_weather_arrives_as_a_weather_event(
    miniserver_client_session: aiohttp.ClientSession,
) -> None:
    """``push_weather``: the fake's identifier-7 table reaches the client as a ``WeatherEvent`` (testing §5.2).

    Subscribed before the push, so the wait is only satisfied by the pushed
    record.
    """
    weather_uuid = "0f1e0000-0000-0000-ffff0000000000aa"
    last_update = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    forecasts = tuple(
        WeatherEntry(
            timestamp_raw=1_000_000 + index,
            weather_type=index,
            wind_direction=10 * index,
            solar_radiation=200 + index,
            relative_humidity=40 + index,
            temperature=10.5 + index,
            perceived_temperature=9.5 + index,
            dew_point=5.5 + index,
            precipitation=0.5 + index,
            wind_speed=2.5 + index,
            barometric_pressure=1010.5 + index,
        )
        for index in range(3)
    )
    async with _harnessed(miniserver_client_session) as harness:
        events: list[WeatherEvent] = []
        harness.session.subscribe_events(
            lambda event: events.append(event) if isinstance(event, WeatherEvent) else None
        )
        await harness.setup()  # start_updates arms delivery; a push before it reaches no subscriber
        harness.push_weather(WeatherTableEntry(uuid=weather_uuid, last_update=last_update, forecasts=forecasts))
        await _until(lambda: bool(events))  # empty before the push: the wait is only true because of it
        assert events[0].uuid == weather_uuid
        assert events[0].last_update == last_update
        assert events[0].entries == forecasts  # the encode/decode round trip preserves every value


@pytest.mark.parametrize("identifier", [0, 1])
async def test_kit_file_identifier(miniserver_client_session: aiohttp.ClientSession, identifier: int) -> None:
    """``kit-file-identifier-0``: the download completes under identifier 0 or 1, bytes intact."""
    async with _harnessed(miniserver_client_session, file_identifier=identifier) as harness:
        await harness.session.connect()
        assert harness.session.structure.last_modified == harness.fake.last_modified
        assert len(harness.session.structure.controls) == 5


@pytest.mark.parametrize("text", ["garbage, not JSON", '["not", "a structure"]'])
async def test_kit_structure_text(miniserver_client_session: aiohttp.ClientSession, text: str) -> None:
    """``kit-structure-text``, client half: a file answer that is not the structure fails the pass."""
    async with _harnessed(miniserver_client_session, structure_text=text) as harness:
        with pytest.raises(LoxoneConnectionError):
            await harness.session.connect()
        assert "data" in _routes(harness.fake)


async def test_kit_bootstrap_routes(miniserver_client_session: aiohttp.ClientSession) -> None:
    """``kit-bootstrap-routes``: one ordinary setup() records the documented order and nothing else."""
    async with _harnessed(miniserver_client_session) as harness:
        await harness.setup()
        sent = [command for command in harness.sent if command.route != "keepalive"]
        assert [command.route for command in sent] == [
            "jdev/cfg/apiKey",
            "jdev/sys/getPublicKey",
            "jdev/sys/keyexchange",
            "jdev/sys/getkey2",
            "jdev/sys/getjwt",
            "jdev/sps/LoxAPPversion3",
            "data",
            "jdev/sps/enablebinstatusupdate",
        ]
        structure = next(command for command in sent if command.route == "data")
        assert structure.authenticated
        assert structure.transport == "ws"
        assert all(command.transport == "http" for command in sent[:2])
        assert not any("getcertificate" in command.route for command in harness.sent)


# -- tokens and keys -------------------------------------------------------------------------


async def test_kit_stale_key_retry_strict(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Callable[..., Awaitable[FakeMiniserver]]
) -> None:
    """``kit-stale-key-retry`` (strict): the first 401 costs exactly one fresh-key retry; the token survives."""
    fake = await make_fake()
    token = await _stored_token(miniserver_client_session, fake)
    fake.config.ll_code_401 = LlCode401(count=1)  # the one 401 the strict device answers
    start = len(fake.sent)
    async with run_harness(client_session=miniserver_client_session, fake=fake, token=token) as harness:
        await harness.session.connect()
        assert harness.session.token is not None
        assert harness.session.token.token == token.token
    assert _routes(fake, start)[:5] == [
        "jdev/sys/keyexchange",
        "jdev/sys/getkey",
        "authwithtoken",
        "jdev/sys/getkey",
        "authwithtoken",
    ]
    assert "jdev/sys/getjwt" not in _routes(fake, start)


async def test_kit_stale_key_retry_reusable_key(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Callable[..., Awaitable[FakeMiniserver]]
) -> None:
    """``kit-stale-key-retry`` (``stale_key_401_after=2``): no retry is needed and none happens."""
    fake = await make_fake(stale_key_401_after=2)
    token = await _stored_token(miniserver_client_session, fake)
    start = len(fake.sent)
    async with run_harness(client_session=miniserver_client_session, fake=fake, token=token) as harness:
        await harness.session.connect()
    routes = _routes(fake, start)
    assert routes.count("authwithtoken") == 1
    assert routes.count("jdev/sys/getkey") == 1


async def test_kit_one_time_key(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Callable[..., Awaitable[FakeMiniserver]]
) -> None:
    """``kit-one-time-key``: every token-hash command of a pass rides its own key; none reuses one."""
    fake = await make_fake()
    token = await _stored_token(miniserver_client_session, fake)
    start = len(fake.sent)
    async with run_harness(client_session=miniserver_client_session, fake=fake, token=token) as harness:
        await harness.setup()
        await harness.session.kill_token()
    routes = _routes(fake, start)
    hashed = [index for index, route in enumerate(routes) if route in {"authwithtoken", "jdev/sys/killtoken"}]
    assert len(hashed) == 2
    assert all(routes[index - 1] == "jdev/sys/getkey" for index in hashed)
    assert token.token in fake.revoked_tokens


# -- device reads: fetch_file and sys_info (transport §5.7) ------------------------------


async def test_kit_file_fetch_autht(
    miniserver_client_session: aiohttp.ClientSession,
    make_fake: Callable[..., Awaitable[FakeMiniserver]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """``kit-file-fetch-autht``, client half: plain getkey then ``?autht=…&user=…``, never logged.

    The real :class:`MiniserverClient` fetches a registered device file, gets
    back its bytes and content type, and neither the URL nor the raw path (the
    action uuid and timestamp) reaches a log line.
    """
    caplog.set_level(logging.DEBUG)
    fake = await make_fake()
    fake.add_file("camimage/0f1e/123", b"\xff\xd8fake-jpeg", content_type="image/jpeg")
    async with run_harness(client_session=miniserver_client_session, fake=fake) as harness:
        await harness.session.connect()
        body, content_type = await harness.session.fetch_file("camimage/0f1e/123")
    assert (body, content_type) == (b"\xff\xd8fake-jpeg", "image/jpeg")
    http_routes = [command.route for command in fake.sent if command.transport == "http"]
    assert http_routes.index("jdev/sys/getkey") < http_routes.index("camimage")
    # The credential and the raw path never appear in any log record (transport §9.1).
    assert "autht" not in caplog.text
    assert "0f1e" not in caplog.text
    assert "123" not in caplog.text


async def test_kit_sys_info_rides_the_token_form(miniserver_client_session: aiohttp.ClientSession) -> None:
    """The session authenticates ``sys_info`` like the file family: plain getkey, then ``?autht=`` (LC-L.1-1).

    Owner decision of 2026-11-20: the diagnostics read rides the same HTTP token
    form as ``fetch_file``; whether devices answer that form is **LC-L.1-1**.
    """
    async with _harnessed(miniserver_client_session) as harness:
        await harness.session.connect()
        await harness.session.sys_info()
        http_routes = [command.route for command in harness.fake.sent if command.transport == "http"]
    assert http_routes[-1] == "jdev/sys/info"
    assert http_routes[-2] == "jdev/sys/getkey"  # a fresh one-time key immediately before the read


async def test_kit_sys_info_returns_the_raw_text(miniserver_client_session: aiohttp.ClientSession) -> None:
    """``sys_info`` hands out the raw ``/jdev/sys/info`` text unchanged, BOM included (transport §5.7)."""
    payload = '﻿<?xml version="1.0"?><MiniserverInfo Version="17.0.0.0"/>'
    async with _harnessed(miniserver_client_session) as harness:
        await harness.session.connect()
        harness.fake.set_sys_info(payload)
        assert await harness.session.sys_info() == payload  # BOM (U+FEFF) preserved, unparsed


async def test_kit_sys_info_default_carries_a_bom(miniserver_client_session: aiohttp.ClientSession) -> None:
    """The fake's default diagnostics answer is the BOM-prefixed XML tree the client passes through."""
    async with _harnessed(miniserver_client_session) as harness:
        await harness.session.connect()
        text = await harness.session.sys_info()
    assert text.startswith("﻿")
    assert "MiniserverInfo" in text


async def test_kit_file_fetch_serves_the_registered_content_type(
    miniserver_client_session: aiohttp.ClientSession,
) -> None:
    """The fake answers a registered file with the content type it was registered with, not a fixed one (review 9)."""

    async with _harnessed(miniserver_client_session) as harness:
        await harness.session.connect()
        harness.fake.add_file("camimage/0f1e/ping", b"\x89PNG", content_type="image/png")
        body, content_type = await harness.session.fetch_file("camimage/0f1e/ping")
    assert (body, content_type) == (b"\x89PNG", "image/png")


async def test_kit_sys_info_refusal_knob_raises_command_rejected(
    miniserver_client_session: aiohttp.ClientSession,
) -> None:
    """``fake.set_read_refusal(403)`` makes the client see LC-L.1-1's refusal end to end.

    The fake answers the token-form read with the observed 66-byte HTTP 200
    envelope; the client turns it into ``LoxoneCommandRejected`` carrying the
    code, and clearing the knob restores the raw text.
    """
    async with _harnessed(miniserver_client_session) as harness:
        await harness.session.connect()
        harness.fake.set_read_refusal(403)
        with pytest.raises(LoxoneCommandRejected) as refused:
            await harness.session.sys_info()
        assert refused.value.code == 403
        assert "dev/sys/info" in str(refused.value)  # the fake echoes the route as the device does
        harness.fake.set_read_refusal(None)
        assert "MiniserverInfo" in await harness.session.sys_info()


async def test_kit_file_fetch_refusal_knob_raises_command_rejected(
    miniserver_client_session: aiohttp.ClientSession,
) -> None:
    """The same knob refuses a registered device file; clearing it serves the bytes again."""
    async with _harnessed(miniserver_client_session) as harness:
        await harness.session.connect()
        harness.fake.add_file("camimage/0f1e/456", b"\xff\xd8fake-jpeg", content_type="image/jpeg")
        harness.fake.set_read_refusal(403)
        with pytest.raises(LoxoneCommandRejected) as refused:
            await harness.session.fetch_file("camimage/0f1e/456")
        assert refused.value.code == 403
        harness.fake.set_read_refusal(None)
        body, _content_type = await harness.session.fetch_file("camimage/0f1e/456")
        assert body == b"\xff\xd8fake-jpeg"


async def test_kit_revoke_token(
    miniserver_client_session: aiohttp.ClientSession, make_fake: Callable[..., Awaitable[FakeMiniserver]]
) -> None:
    """``kit-revoke-token``, client half: a revoked stored token is refused; the pass falls back to the password."""
    fake = await make_fake()
    token = await _stored_token(miniserver_client_session, fake)
    fake.revoke_token(token.token)
    start = len(fake.sent)
    async with run_harness(client_session=miniserver_client_session, fake=fake, token=token) as harness:
        await harness.session.connect()
        assert harness.session.token is not None
        assert harness.session.token.token != token.token
    assert "jdev/sys/getjwt" in _routes(fake, start)


@pytest.mark.parametrize("weak", [True, False])
async def test_kit_unsecure_pass(
    miniserver_client_session: aiohttp.ClientSession, caplog: pytest.LogCaptureFixture, *, weak: bool
) -> None:
    """``kit-unsecure-pass``, client half: the weak-password warning once when on, never when off."""
    caplog.set_level(logging.DEBUG)
    async with _harnessed(miniserver_client_session, unsecure_pass=weak) as harness:
        await harness.setup()
        await harness.session.kill_token()
    assert caplog.text.count("password as weak") == (1 if weak else 0)


async def test_kit_ll_code_target(miniserver_client_session: aiohttp.ClientSession) -> None:
    """``kit-ll-code-target``, client half: a fault armed between passes answers the next pass's token command."""
    async with _harnessed(miniserver_client_session) as harness:
        harness.inject(Fault.LL_CODE_503)
        with pytest.raises(LoxoneConnectionError):
            await harness.session.connect()
        assert _routes(harness.fake)[:3] == ["jdev/sys/keyexchange", "jdev/sys/getkey2", "jdev/sys/getjwt"]


# -- the supervisor's half: run() under the harness ------------------------------------------


#: Clock factors for the supervisor scenarios.  ``ScaledClock()``'s 1000x turns the
#: keepalive watchdog's 90 s (``READ_TIMEOUT``, transport §6.3) into 90 ms of wall
#: time, and a CPU-loaded machine can stall a pass longer than that waiting for a
#: frame: the watchdog closes the socket, a first pass that never connects ends
#: ``run()`` (transport §3.7), and the scenario never happens.  A scenario that
#: must reach ``CONNECTED`` runs at 10x (a 9 s watchdog; the 1 s, 2 s, 4 s back-offs
#: it crosses stay under a second).  The escalation scenario must cross transport
#: §7.5's 300 s line inside its 20 s budget, so it runs at 100x (a 0.9 s watchdog,
#: the line at 3 s of wall time).
CONNECTING_CLOCK_FACTOR = 10.0
ESCALATION_CLOCK_FACTOR = 100.0


async def _run_until(harness: MiniserverHarness, predicate: Callable[[], bool], limit: float = 10.0) -> None:
    """Run the supervisor until ``predicate`` holds, then close it.

    ``run()`` ending first is a failure, not a success: the scenario never
    happened, and the caller's assertions would only see its absence.  The
    assertion names that cause, with ``run()``'s own outcome.
    """
    runner = asyncio.create_task(harness.session.run())
    held = False

    def settled() -> bool:
        nonlocal held
        held = held or predicate()
        return held or runner.done()

    try:
        await _until(settled, limit)
    finally:
        if not runner.done():
            await harness.session.close()
        outcome = await asyncio.gather(runner, return_exceptions=True)
    assert held, (
        f"run() ended before the scenario's condition held (state {harness.session.state}, outcome {outcome!r})"
    )


async def test_kit_401_quiet_retry_reconnects_without_escalating(
    miniserver_client_session: aiohttp.ClientSession,
) -> None:
    """``kit-401-quiet-retry``, first half: ``ll_code_401(count=3)`` is retried quietly, then CONNECTED."""
    config = FakeMiniserverConfig(seed=9, ll_code_401=LlCode401(count=3))
    async with run_harness(
        client_session=miniserver_client_session, config=config, clock=ScaledClock(CONNECTING_CLOCK_FACTOR)
    ) as harness:
        events: list[object] = []
        harness.session.subscribe_events(events.append)
        await _run_until(harness, lambda: harness.session.state is ConnectionState.CONNECTED)
        assert harness.session.state in (ConnectionState.CONNECTED, ConnectionState.CLOSED)
        assert _routes(harness.fake).count("jdev/sys/getjwt") == 4
        assert not [event for event in events if isinstance(event, AuthRequired)]


async def test_kit_401_quiet_retry_escalates_once_and_stops(miniserver_client_session: aiohttp.ClientSession) -> None:
    """``kit-401-quiet-retry``, second half: a stretch past 5 failures and 300 s escalates once and stops."""
    config = FakeMiniserverConfig(seed=9, ll_code_401=LlCode401(count=1000))
    async with run_harness(
        client_session=miniserver_client_session, config=config, clock=ScaledClock(ESCALATION_CLOCK_FACTOR)
    ) as harness:
        events: list[object] = []
        harness.session.subscribe_events(events.append)
        with pytest.raises(LoxoneInvalidCredentialsError):
            async with asyncio.timeout(20):
                await harness.session.run()
        logins = _routes(harness.fake).count("jdev/sys/getjwt")
        assert logins >= 5
        assert len([event for event in events if isinstance(event, AuthRequired)]) == 1
        await asyncio.sleep(0.5)  # 50 s on the 100x clock, longer than any back-off before the line
        assert _routes(harness.fake).count("jdev/sys/getjwt") == logins  # it stopped


async def test_kit_keyexchange_401_in_one_pass(miniserver_client_session: aiohttp.ClientSession) -> None:
    """``kit-keyexchange-401``: connection class, ``public-key-stale``, no in-pass retry or re-fetch."""
    async with _harnessed(miniserver_client_session, keyexchange_401=True) as harness:
        with pytest.raises(LoxoneConnectionError) as caught:
            await harness.session.connect()
        assert not isinstance(caught.value, LoxoneAuthError)
        assert caught.value.reason == "public-key-stale"
        routes = [command.route for command in harness.sent]
        assert routes.count("jdev/sys/keyexchange") == 1
        assert routes.count("jdev/sys/getPublicKey") == 1


async def test_kit_keyexchange_401_counts_across_passes(miniserver_client_session: aiohttp.ClientSession) -> None:
    """``kit-keyexchange-401``: repeated passes count against ``PUBLIC_KEY_FAILURE_LIMIT`` (auth §2.6, §4.10).

    The transport exposes no public read-out of the count, so the auth machine's
    own read-only flag is read through the session (a test-only private access).
    """
    from aioloxone.protocol.auth import PUBLIC_KEY_FAILURE_LIMIT

    config = FakeMiniserverConfig(seed=9)
    async with run_harness(
        client_session=miniserver_client_session, config=config, clock=ScaledClock(CONNECTING_CLOCK_FACTOR)
    ) as harness:

        def exchanges() -> int:
            return [command.route for command in harness.sent].count("jdev/sys/keyexchange")

        def reconnect_with_a_stale_key() -> bool:
            # A first pass that never connects ends run() at once (transport §3.7), so the
            # stale key arrives after the first CONNECTED: the device then loses the socket.
            if harness.session.state is ConnectionState.CONNECTED and not harness.fake.config.keyexchange_401:
                harness.fake.config.keyexchange_401 = True
                harness.inject(Fault.DROP_TCP)
            # Wait for the machine to have *judged* the last refusal too: the fourth
            # keyexchange can be on the wire while its 401 is still unprocessed.
            machine = harness.session._machine  # noqa: SLF001 - no public read-out of the §2.6 count exists
            judged = machine is not None and machine.public_key_failures >= PUBLIC_KEY_FAILURE_LIMIT
            return exchanges() > PUBLIC_KEY_FAILURE_LIMIT and judged

        await _run_until(harness, reconnect_with_a_stale_key)
        machine = harness.session._machine  # noqa: SLF001 - no public read-out of the §2.6 count exists
        assert machine is not None
        assert machine.public_key_failures >= PUBLIC_KEY_FAILURE_LIMIT
        assert machine.public_key_repair_hint is True
        routes = [command.route for command in harness.sent]
        # One fetch per *completed* pass: the next pass may already have fetched the
        # key when close() cancels it, before its own keyexchange (a timing race).
        last = len(routes) - 1 - routes[::-1].index("jdev/sys/keyexchange")
        done = routes[: last + 1]
        assert done.count("jdev/sys/getPublicKey") == done.count("jdev/sys/keyexchange")
