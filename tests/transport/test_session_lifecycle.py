"""Session lifecycle: the dispatcher, ``close()`` and the shared first pass (transport §1.3, §3.7, §4.4, §7.6).

The test plan of ``docs/rework/design/P.6-session-lifecycle.md`` §7, one test
(or one parametrised family) per row T-1 … T-25. Review findings L-M1, L-M2,
L-M3, L-M6 and L-m6; contract pending gate item CG-P6-1.

Every await a regression would turn into a hang runs under
``asyncio.timeout(LIMIT)``, so a regression **fails** instead of hanging the
suite. The fake Miniserver is steered through its public API only
(``tests/transport/conftest.py`` header).
"""

# ruff: noqa: SLF001 - a few tests read the client's dispatcher task to name it

from __future__ import annotations

import asyncio
import contextlib
import functools
import gc
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import aiohttp
import pytest

from aioloxone.contract import (
    AuthRequired,
    Command,
    CommandResult,
    ConnectionChanged,
    ConnectionState,
    SessionEvent,
    StateValue,
    StructureChanged,
    TextStateEvent,
    TokenChanged,
    VerifySpec,
)
from aioloxone.errors import LoxoneConnectionError, LoxoneError, LoxoneTimeoutError, LoxoneUserDisabledError
from aioloxone.protocol.framing import MessageType
from aioloxone.testing import (
    CATEGORY_UUID,
    DIMMER_VALUE_UUID,
    ROOM_UUID,
    SECURED_ACTION_UUID,
    SWITCH_ACTION_UUID,
    SWITCH_STATE_UUID,
    TEXT_STATE_UUID,
    FakeMiniserver,
    Fault,
    LlCode401,
)
from aioloxone.transport import AuthFailureLedger, MiniserverClient, tuning

from .conftest import (
    FACTOR,
    FixedRng,
    Live,
    ManualClock,
    eventually,
    make_client,
    settle,
    start_live,
    supervisor_sleeping,
)

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")

#: Seconds any test may take; a deadlock or a stall fails here instead of hanging CI.
LIMIT = 5.0
TRIGGERS = ["state", "events", "connection", "structure"]
NEW_MARKER = "2026-02-02T02:02:02"
NEW_CONTROL_UUID = "0a0b0c0d-0001-0002-0102030405060701"
NEW_STATE_UUID = "0a0b0c0d-0001-0002-0102030405060702"
FAILURE_LOG = "a subscriber callback raised"


@pytest.fixture
async def clients() -> AsyncIterator[list[MiniserverClient]]:
    """The conftest fixture, with the teardown close() time-limited too.

    A regression of these rules hangs ``close()``; without a limit here the
    test body would fail on its own ``LIMIT`` and the teardown would then hang.
    """
    built: list[MiniserverClient] = []
    try:
        yield built
    finally:
        async with asyncio.timeout(LIMIT):
            for client in built:
                await client.close()


async def _connected(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], **kw: Any) -> Any:
    client = make_client(fake, http, **kw)
    clients.append(client)
    await client.connect()
    await client.start_updates()
    return client


def _subscribe(client: MiniserverClient, how: str, cb: Callable[[Any], Awaitable[None]]) -> None:
    """Subscribe ``cb`` through the subscribe method ``how`` names; it sees only that method's trigger."""

    async def filtered(payload: Any) -> None:
        if how == "events" and not isinstance(payload, TextStateEvent):
            return
        if how == "connection" and payload.state is not ConnectionState.CONNECTED:
            return
        await cb(payload)

    if how == "state":
        client.subscribe(SWITCH_STATE_UUID, filtered)
    elif how == "events":
        client.subscribe_events(filtered)
    elif how == "connection":
        client.subscribe_connection(filtered)
    else:
        client.subscribe_structure_changed(filtered)


async def _fire(live: Live, how: str) -> None:
    """Make the subscribe method ``how`` deliver once (design note §7, "Ways to trigger")."""
    if how == "state":
        live.fake.push(SWITCH_STATE_UUID, 1.0)
    elif how == "events":
        live.fake.push_text(TEXT_STATE_UUID, "x")
    else:
        if how == "structure":
            live.fake.set_last_modified(NEW_MARKER)  # the reconnect pass downloads and announces it
        await live.end_pass_with(Fault.CLOSE_1011)
        await live.back_off(1 * FACTOR)


def _aioloxone_tasks(before: set[asyncio.Task[Any]]) -> set[asyncio.Task[Any]]:
    return {task for task in asyncio.all_tasks() - before if not task.done()}


async def _closed_cleanly(live: Live, before: set[asyncio.Task[Any]], caplog: pytest.LogCaptureFixture) -> None:
    """``state is CLOSED``, the socket is gone, ``run()`` ended and no task is left."""
    assert live.client.state is ConnectionState.CLOSED
    await eventually(lambda: live.fake.connections == 0)
    assert live.task is not None
    await live.task
    await settle()
    assert _aioloxone_tasks(before) == set()
    assert "Task was destroyed but it is pending" not in caplog.text


def _value(client: MiniserverClient, uuid: str) -> float | str | None:
    """The value the pump applied for ``uuid`` (the session's reads may be ahead of delivery, §4.4.5)."""
    snapshot = client.snapshot()
    return snapshot.states[uuid].value if snapshot is not None and uuid in snapshot.states else None


def _flips(events: list[SessionEvent]) -> list[ConnectionState]:
    return [event.state for event in events if isinstance(event, ConnectionChanged)]


# ---------------------------------------------------------------- T-1 … T-3: close() from a callback (L-M1)


@pytest.mark.parametrize("how", TRIGGERS)
async def test_t1_close_from_an_async_callback_returns(
    how: str, fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """T-1a…d: ``await client.close()`` inside a callback returns; ``CLOSED`` follows it, once, last."""
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        live = await start_live(fake, http, clients)
        order: list[str] = []

        async def closing(payload: Any) -> None:
            if "returned" in order:
                return
            await live.client.close()
            order.append("returned")

        def on_connection(event: ConnectionChanged) -> None:
            order.append(event.state.value)

        _subscribe(live.client, how, closing)
        live.client.subscribe_connection(on_connection)
        await _fire(live, how)
        await eventually(lambda: "closed" in order)
        await _closed_cleanly(live, before, caplog)
        assert order.count("closed") == 1
        assert order[-1] == "closed"
        assert order.index("returned") < order.index("closed")


async def test_t2_close_from_a_task_the_callback_awaits_returns(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """T-2: the second form of the deadlock — the callback awaits a task that calls ``close()``."""
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        live = await start_live(fake, http, clients)
        order: list[str] = []

        async def closing(value: StateValue) -> None:
            await asyncio.create_task(live.client.close())
            order.append("returned")

        live.client.subscribe(SWITCH_STATE_UUID, closing)
        live.client.subscribe_connection(lambda event: order.append(event.state.value))
        fake.push(SWITCH_STATE_UUID, 1.0)
        await eventually(lambda: "closed" in order)
        await _closed_cleanly(live, before, caplog)
        assert order == ["returned", "closed"]


async def test_t3_close_scheduled_by_a_sync_callback(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """T-3: today's integration pattern — a sync callback schedules ``close()``. No revert (a guard only)."""
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        live = await start_live(fake, http, clients)
        spawned: list[asyncio.Task[None]] = []
        flips: list[str] = []

        def schedule(value: StateValue) -> None:
            spawned.append(asyncio.get_running_loop().create_task(live.client.close()))

        live.client.subscribe(SWITCH_STATE_UUID, schedule)
        live.client.subscribe_connection(lambda event: flips.append(event.state.value))
        fake.push(SWITCH_STATE_UUID, 1.0)
        await eventually(lambda: bool(spawned) and spawned[0].done())
        await eventually(lambda: "closed" in flips)
        await _closed_cleanly(live, before, caplog)
        assert flips == ["closed"]


# ---------------------------------------------------------------- T-4 … T-6: commands from a callback (L-M2)


@pytest.mark.parametrize("how", TRIGGERS)
async def test_t4_command_from_an_async_callback_gets_its_reply(
    how: str, fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """T-4a…d: the pump keeps reading while a callback awaits ``command()``; no ``LoxoneTimeoutError``."""
    async with asyncio.timeout(LIMIT):
        live = await start_live(fake, http, clients, command_timeout=0.5)
        outcomes: list[CommandResult | BaseException] = []

        async def commanding(payload: Any) -> None:
            if outcomes:
                return
            try:
                outcomes.append(await live.client.command(Command(uuid=SWITCH_ACTION_UUID, action="on")))
            except LoxoneError as exc:
                outcomes.append(exc)

        _subscribe(live.client, how, commanding)
        await _fire(live, how)
        await eventually(lambda: bool(outcomes))
        assert isinstance(outcomes[0], CommandResult), outcomes[0]
        assert outcomes[0].code == 200
        await live.client.close()


async def test_t5_verified_command_from_a_callback_reads_back(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """T-5: the read-back value streams in while the callback waits for it."""
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients, command_timeout=0.5)
        fake.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID, 1.0)
        outcomes: list[CommandResult | BaseException] = []

        async def verifying(value: StateValue) -> None:
            verify = VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1", timeout=0.5)
            try:
                outcomes.append(await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on", verify=verify)))
            except LoxoneError as exc:
                outcomes.append(exc)

        client.subscribe(DIMMER_VALUE_UUID, verifying)
        fake.push(DIMMER_VALUE_UUID, 40.0)
        await eventually(lambda: bool(outcomes))
        assert isinstance(outcomes[0], CommandResult), outcomes[0]
        assert outcomes[0].verified is True


async def test_t6_secured_command_from_a_callback(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """T-6: the ``getvisusalt`` round-trip completes from inside a state callback."""
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients, command_timeout=0.5)
        outcomes: list[CommandResult | BaseException] = []

        async def securing(value: StateValue) -> None:
            try:
                outcomes.append(
                    await client.secured_command(Command(uuid=SECURED_ACTION_UUID, action="on"), fake.config.visu_code)
                )
            except LoxoneError as exc:
                outcomes.append(exc)

        client.subscribe(SWITCH_STATE_UUID, securing)
        fake.push(SWITCH_STATE_UUID, 1.0)
        await eventually(lambda: bool(outcomes))
        assert isinstance(outcomes[0], CommandResult), outcomes[0]
        assert outcomes[0].code == 200


# ---------------------------------------------------------------- T-7: a slow callback does not stall the pump


async def test_t7_a_slow_callback_never_stalls_the_pump(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients, command_timeout=0.5)
        gate = asyncio.Event()
        order: list[str] = []

        async def slow(value: StateValue) -> None:
            order.append("a-started")
            await gate.wait()
            order.append("a-returned")

        client.subscribe(DIMMER_VALUE_UUID, slow)
        client.subscribe(SWITCH_STATE_UUID, lambda value: order.append(f"b={value.value}"))
        fake.push(DIMMER_VALUE_UUID, 40.0)
        await eventually(lambda: "a-started" in order)
        fake.push(SWITCH_STATE_UUID, 42.0)
        await eventually(lambda: client.snapshot().states[SWITCH_STATE_UUID].value == 42.0)
        result = await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
        assert result.code == 200
        assert order == ["a-started"]  # B is queued behind A, not lost and not delivered early
        gate.set()
        await eventually(lambda: "b=42.0" in order)
        assert order == ["a-started", "a-returned", "b=42.0"]


# ---------------------------------------------------------------- T-8 … T-13: close() and cancellation (L-M3)


class Blocked:
    """A state callback that blocks on a gate and records the ``CancelledError`` it receives."""

    def __init__(self) -> None:
        self.gate = asyncio.Event()
        self.started = asyncio.Event()
        self.seen: list[str] = []

    async def __call__(self, value: object) -> None:
        self.started.set()
        try:
            await self.gate.wait()
        except asyncio.CancelledError:
            self.seen.append("cancelled")
            raise
        self.seen.append("returned")


async def _blocked_client(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> tuple[MiniserverClient, Blocked, list[ConnectionState]]:
    client = await _connected(fake, http, clients)
    blocked = Blocked()
    flips: list[ConnectionState] = []
    client.subscribe(SWITCH_STATE_UUID, blocked)
    client.subscribe_connection(lambda event: flips.append(event.state))
    fake.push(SWITCH_STATE_UUID, 1.0)
    await blocked.started.wait()
    return client, blocked, flips


async def test_t8_a_close_cancelled_by_a_timeout_raises_and_still_closes(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        client, blocked, flips = await _blocked_client(fake, http, clients)
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.2):
                await client.close()
        assert client.state is ConnectionState.CLOSED
        await settle()
        assert blocked.seen == ["cancelled"]
        assert ConnectionState.CLOSED not in flips  # dropped with the rest of the queue (owner answer Q2)
        await eventually(lambda: fake.connections == 0)
        assert _aioloxone_tasks(before) == set()


async def test_t9_a_close_cancelled_by_task_cancel_reraises(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        client, blocked, flips = await _blocked_client(fake, http, clients)
        closing = asyncio.create_task(client.close())
        await asyncio.sleep(0)
        closing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await closing
        await eventually(lambda: fake.connections == 0)
        assert client.state is ConnectionState.CLOSED
        await settle()
        assert blocked.seen == ["cancelled"]
        assert ConnectionState.CLOSED not in flips
        assert _aioloxone_tasks(before) == set()


async def test_t10_a_close_after_a_cancelled_one_returns_quietly(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        client, _, flips = await _blocked_client(fake, http, clients)
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.2):
                await client.close()
        await client.close()
        await settle()
        assert ConnectionState.CLOSED not in flips  # nothing new is delivered


async def test_t11_concurrent_closes_both_return_after_closed_was_delivered(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        flips: list[ConnectionState] = []

        async def slow_flip(event: ConnectionChanged) -> None:
            await asyncio.sleep(0.05)
            flips.append(event.state)

        client.subscribe_connection(slow_flip)

        async def close_and_look() -> list[ConnectionState]:
            await client.close()
            return list(flips)

        first, second = await asyncio.gather(close_and_look(), close_and_look())
        assert first == [ConnectionState.CLOSED]
        assert second == [ConnectionState.CLOSED]
        assert flips == [ConnectionState.CLOSED]


async def test_t12_close_from_a_callback_returns_before_closed_is_delivered(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        flips: list[ConnectionState] = []
        seen_on_return: list[list[ConnectionState]] = []

        async def closing(value: StateValue) -> None:
            await client.close()
            assert client.state is ConnectionState.CLOSED
            seen_on_return.append(list(flips))

        client.subscribe_connection(lambda event: flips.append(event.state))
        client.subscribe(SWITCH_STATE_UUID, closing)
        fake.push(SWITCH_STATE_UUID, 1.0)
        await eventually(lambda: bool(flips))
        assert seen_on_return == [[]]
        assert flips == [ConnectionState.CLOSED]


async def test_t13_cancelling_run_closes_and_delivers_closed(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        live = await start_live(fake, http, clients)
        assert live.task is not None
        live.task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await live.task
        assert live.client.state is ConnectionState.CLOSED
        assert live.seen[-1] == ("flip", "closed", None, None)  # delivered before run() re-raised
        await settle()
        assert _aioloxone_tasks(before) == set()


# ---------------------------------------------------------------- T-14 … T-18: one shared first pass (L-M6)


async def test_t14_a_concurrent_connect_returns_only_when_connected(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        first = asyncio.create_task(client.connect())
        await asyncio.sleep(0)
        await client.connect()
        assert client.structure.last_modified  # readable at once: no LoxoneConnectionError
        await first
        assert [sent.route for sent in fake.sent].count("jdev/sys/keyexchange") == 1


async def test_t15_concurrent_connects_raise_the_same_error(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        fake.inject(Fault.CLOSE_4006)  # the first socket closes right after its handshake
        results = await asyncio.gather(client.connect(), client.connect(), return_exceptions=True)
        assert isinstance(results[0], LoxoneUserDisabledError)
        assert results[1] is results[0]


async def test_t16_only_the_runner_touches_the_ledger(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        seed = make_client(fake, http)
        clients.append(seed)
        await seed.connect()
        token = seed.token
        await seed.close()
        clock = ManualClock()
        ledger = AuthFailureLedger()
        ledger.record(clock.monotonic())  # one earlier refusal, far below the §7.5 line
        fake.config.ll_code_401 = LlCode401(count=1000)
        client = make_client(fake, http, token=token, auth_failures=ledger, clock=clock, rng=FixedRng())
        clients.append(client)
        results = await asyncio.gather(client.connect(), client.connect(), return_exceptions=True)
        assert isinstance(results[0], LoxoneConnectionError)
        assert results[0].code == 401
        assert results[1] is results[0]
        assert ledger.failures == 2  # one new record: the waiter neither cleared nor recorded


async def test_t17_a_cancelled_waiter_leaves_the_pass_alone(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        runner = asyncio.create_task(client.connect())
        await asyncio.sleep(0)
        waiter = asyncio.create_task(client.connect())
        await asyncio.sleep(0)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        await runner
        assert client.structure.last_modified


async def test_t18_a_cancelled_runner_fails_the_waiter_and_leaves_nothing(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        client = make_client(fake, http)
        clients.append(client)
        runner = asyncio.create_task(client.connect())
        await asyncio.sleep(0)
        waiter = asyncio.create_task(client.connect())
        await asyncio.sleep(0)
        runner.cancel()
        with pytest.raises(asyncio.CancelledError):
            await runner
        with pytest.raises(LoxoneConnectionError, match="cancelled") as caught:
            await waiter
        assert (caught.value.reason, caught.value.code) == (None, None)
        await settle()
        assert _aioloxone_tasks(before) == set()
        await client.connect()  # a later connect() may try again
        assert client.structure.last_modified


# ---------------------------------------------------------------- T-19, T-20: CG-1 (exceptions, what is awaited)


async def test_t19_raising_callbacks_are_logged_once_and_never_starve_others(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        healthy: list[Any] = []

        def sync_raise(value: StateValue) -> None:
            message = "a sync consumer bug"
            raise ValueError(message)

        async def async_raise(value: StateValue) -> None:
            await asyncio.sleep(0)
            message = "an async consumer bug"
            raise ValueError(message)

        async def raises_cancelled(value: StateValue) -> None:
            await asyncio.sleep(0)
            raise asyncio.CancelledError

        for callback in (sync_raise, async_raise, raises_cancelled, lambda value: healthy.append(value.value)):
            client.subscribe(SWITCH_STATE_UUID, callback)
        fake.push(SWITCH_STATE_UUID, 1.0)
        fake.push(SWITCH_STATE_UUID, 2.0)
        await eventually(lambda: len(healthy) == 2)
        assert healthy == [1.0, 2.0]
        assert caplog.text.count(FAILURE_LOG) == 3
        assert client.state is ConnectionState.CONNECTED
        assert (await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))).code == 200


class _AsyncCallable:
    def __init__(self, ran: list[str]) -> None:
        self.ran = ran

    async def __call__(self, value: StateValue) -> None:
        await asyncio.sleep(0)
        self.ran.append("dunder-call")


async def test_t20_whatever_awaitable_a_callback_returns_is_awaited(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """CG-1 (owner answer Q1): the test is on the call's result, never on the callable (L-m6)."""
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        ran: list[str] = []
        held: asyncio.Future[None] = asyncio.get_running_loop().create_future()

        async def body(tag: str, value: StateValue) -> None:
            await asyncio.sleep(0)
            ran.append(tag)

        client.subscribe(SWITCH_STATE_UUID, lambda value: held)  # (a) a sync callback returning a future
        client.subscribe(SWITCH_STATE_UUID, lambda value: body("lambda", value))  # (b)
        client.subscribe(SWITCH_STATE_UUID, _AsyncCallable(ran))  # (c)
        client.subscribe(SWITCH_STATE_UUID, functools.partial(body, "partial"))  # (d)
        client.subscribe(SWITCH_STATE_UUID, lambda value: ran.append("plain"))  # (e)
        fake.push(SWITCH_STATE_UUID, 1.0)
        await eventually(lambda: client.snapshot().states[SWITCH_STATE_UUID].value == 1.0)
        await settle()
        assert ran == []  # (a): delivery waits for the returned future
        held.set_result(None)
        await eventually(lambda: len(ran) == 4)
        assert ran == ["lambda", "dunder-call", "partial", "plain"]
        assert FAILURE_LOG not in caplog.text


# ---------------------------------------------------------------- T-21, T-22: the queue


async def test_t21_an_unsubscribed_callback_never_starts_again(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        gate = asyncio.Event()

        async def blocking(value: StateValue) -> None:
            await gate.wait()

        received: list[float | str] = []
        client.subscribe(DIMMER_VALUE_UUID, blocking)
        unsubscribe = client.subscribe(SWITCH_STATE_UUID, lambda value: received.append(value.value))
        fake.push(DIMMER_VALUE_UUID, 40.0)
        for value in (1.0, 2.0, 3.0):
            fake.push(SWITCH_STATE_UUID, value)
        await eventually(lambda: client.snapshot().states[SWITCH_STATE_UUID].value == 3.0)
        unsubscribe()
        gate.set()
        await settle()
        assert received == []


async def test_t21b_a_callback_unsubscribed_during_delivery_is_not_started(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """T-21, second half: the subscriber list is a copy, but an unsubscribe handle still wins (§4.4.2)."""
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        received: list[str] = []
        handles: list[Callable[[], None]] = []

        def first(value: StateValue) -> None:
            received.append("first")
            handles[0]()

        client.subscribe(SWITCH_STATE_UUID, first)
        handles.append(client.subscribe(SWITCH_STATE_UUID, lambda value: received.append("second")))
        fake.push(SWITCH_STATE_UUID, 1.0)
        await eventually(lambda: client.snapshot().states[SWITCH_STATE_UUID].value == 1.0)
        await settle()
        assert received == ["first"]


async def test_t22_the_backlog_warning_fires_once_per_crossing(
    fake: FakeMiniserver,
    http: aiohttp.ClientSession,
    clients: list[Any],
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        # Lowered after the initial value table, whose burst would cross 3 on its own.
        monkeypatch.setattr(tuning, "DISPATCH_BACKLOG_WARN", 3)
        gate = asyncio.Event()

        async def blocking(value: StateValue) -> None:
            await gate.wait()

        client.subscribe(DIMMER_VALUE_UUID, blocking)
        for round_value in (1000.0, 2000.0):
            gate.clear()
            fake.push(DIMMER_VALUE_UUID, round_value)
            for step in range(1, 6):
                fake.push(SWITCH_STATE_UUID, round_value + step)
            last = round_value + 5

            def applied(last: float = last) -> bool:
                return bool(client.snapshot().states[SWITCH_STATE_UUID].value == last)

            await eventually(applied)
            gate.set()
            await settle()
        warnings = [record for record in caplog.records if "backlog" in record.getMessage()]
        assert len(warnings) == 2
        for record in warnings:
            assert record.levelno == logging.WARNING
            assert SWITCH_STATE_UUID not in record.getMessage()
            assert DIMMER_VALUE_UUID not in record.getMessage()
            assert "100" not in record.getMessage()
            assert "200" not in record.getMessage()


# ---------------------------------------------------------------- T-23: barriers


def _slow_recorder(events: list[SessionEvent]) -> Callable[[SessionEvent], Awaitable[None]]:
    """An events subscriber that is still busy when an unguarded operation would return."""

    async def record(event: SessionEvent) -> None:
        await asyncio.sleep(0.02)
        events.append(event)

    return record


async def test_t23_connect_start_updates_and_close_return_after_their_events(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        events: list[SessionEvent] = []
        client.subscribe_events(_slow_recorder(events))
        await client.connect()
        assert any(isinstance(event, TokenChanged) for event in events)  # (a)
        await client.start_updates()
        assert _flips(events)[-1:] == [ConnectionState.CONNECTED]  # (b)
        await client.close()
        assert _flips(events)[-1:] == [ConnectionState.CLOSED]  # (c)


async def test_t23d_run_delivers_auth_required_before_it_raises(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        live = await start_live(fake, http, clients)
        events: list[SessionEvent] = []
        live.client.subscribe_events(_slow_recorder(events))
        await live.end_pass_with(Fault.CLOSE_4006)
        assert live.task is not None
        with pytest.raises(LoxoneUserDisabledError):
            await live.task
        assert any(isinstance(event, AuthRequired) for event in events)  # (d)


# ---------------------------------------------------------------- T-24: ordering across the queue


def _deploy(fake: FakeMiniserver) -> None:
    """Serve a structure with one new control under a new marker (``test_structure_change`` pattern)."""
    document = fake.config.resolved_structure()
    document["controls"][NEW_CONTROL_UUID] = {
        "name": "New Switch",
        "type": "Switch",
        "uuidAction": NEW_CONTROL_UUID,
        "room": ROOM_UUID,
        "cat": CATEGORY_UUID,
        "isSecured": False,
        "states": {"value": NEW_STATE_UUID},
    }
    document["lastModified"] = NEW_MARKER
    fake.config.structure_text = json.dumps(document)
    fake.feed(NEW_STATE_UUID, 1.0)
    fake.set_last_modified(NEW_MARKER)


async def test_t24_one_fifo_keeps_value_order_and_structure_first(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        live = await start_live(fake, http, clients)
        values: list[float | str] = []
        order: list[str] = []

        async def uneven(value: StateValue) -> None:
            # A callback that takes longer on even values: one task per callback would reorder them.
            await asyncio.sleep(0.01 if int(value.value) % 2 == 0 else 0)
            values.append(value.value)

        async def on_structure(event: StructureChanged) -> None:
            await asyncio.sleep(0.01)
            assert live.client.structure.last_modified >= event.last_modified
            order.append("structure_changed")

        live.client.subscribe(SWITCH_STATE_UUID, uneven)
        live.client.subscribe_structure_changed(on_structure)
        live.client.subscribe(NEW_STATE_UUID, lambda value: order.append("new-state"))
        for value in range(10, 20):
            fake.push(SWITCH_STATE_UUID, float(value))
        await eventually(lambda: len(values) == 10)
        assert values == [float(value) for value in range(10, 20)]
        _deploy(fake)
        await live.end_pass_with(Fault.CLOSE_1011)
        await live.back_off(1 * FACTOR)
        await live.connected()
        await eventually(lambda: "new-state" in order)
        assert order[:2] == ["structure_changed", "new-state"]
        await live.client.close()


# ---------------------------------------------------------------- T-25: nothing keeps running after a failure


async def test_t25_a_failed_connect_delivers_its_token_and_leaves_nothing(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        client = make_client(fake, http)
        clients.append(client)
        events: list[SessionEvent] = []
        client.subscribe_events(_slow_recorder(events))
        fake.inject(Fault.LL_CODE_503, route="jdev/sps/LoxAPPversion3")  # fails after the login
        with pytest.raises(LoxoneConnectionError):
            await client.connect()
        assert any(isinstance(event, TokenChanged) for event in events)
        await settle()
        assert _aioloxone_tasks(before) == set()
        assert client._dispatcher is None or client._dispatcher.done()


# ---------------------------------------------------------------- T-26 … T-29: barrier edges (beyond the plan)


async def test_t26_connect_and_start_updates_from_a_callback_return(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """B-9: in dispatch context neither waits for delivery, which would wait for the running callback."""
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        done: list[str] = []

        async def again(value: StateValue) -> None:
            await client.connect()
            await client.start_updates()
            done.append("returned")

        client.subscribe(SWITCH_STATE_UUID, again)
        fake.push(SWITCH_STATE_UUID, 1.0)
        await eventually(lambda: done == ["returned"])


async def _arm_behind_a_held_flip(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> tuple[MiniserverClient, Blocked, asyncio.Task[None]]:
    """A first ``start_updates()`` whose own barrier waits behind a held ``CONNECTED`` callback."""
    client = make_client(fake, http)
    clients.append(client)
    await client.connect()
    blocked = Blocked()
    client.subscribe_connection(blocked)
    arming = asyncio.create_task(client.start_updates())
    await blocked.started.wait()
    await settle()
    assert not arming.done()  # a genuine first-operation marker, queued behind the held flip
    return client, blocked, arming


async def test_t27_a_cancelled_close_releases_a_waiting_barrier(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A first ``start_updates()`` waiting behind a stuck callback returns once a cancelled close() drops the queue."""
    async with asyncio.timeout(LIMIT):
        client, _, arming = await _arm_behind_a_held_flip(fake, http, clients)
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.2):
                await client.close()
        await arming


async def test_t28_a_cancelled_barrier_waiter_does_not_break_delivery(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """The dispatcher skips a barrier whose waiter was cancelled; later values still arrive."""
    async with asyncio.timeout(LIMIT):
        client, blocked, arming = await _arm_behind_a_held_flip(fake, http, clients)
        arming.cancel()
        with pytest.raises(asyncio.CancelledError):
            await arming
        received: list[float | str] = []
        client.subscribe(DIMMER_VALUE_UUID, lambda value: received.append(value.value))
        fake.push(DIMMER_VALUE_UUID, 40.0)  # queued behind the cancelled caller's marker
        await eventually(lambda: _value(client, DIMMER_VALUE_UUID) == 40.0)
        blocked.gate.set()
        await eventually(lambda: received == [40.0])


async def test_t29_a_close_cancelled_inside_a_callback_leaves_delivery_alone(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """§7.6 rule 4: only a cancelled close() outside dispatch context stops the dispatcher."""
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        flips: list[ConnectionState] = []
        outcome: list[str] = []

        async def cancels_its_close(value: StateValue) -> None:
            closing = asyncio.create_task(client.close())
            await asyncio.sleep(0)
            closing.cancel()
            try:
                await closing
            except asyncio.CancelledError:
                outcome.append("cancelled")

        client.subscribe(SWITCH_STATE_UUID, cancels_its_close)
        client.subscribe_connection(lambda event: flips.append(event.state))
        fake.push(SWITCH_STATE_UUID, 1.0)
        await eventually(lambda: flips == [ConnectionState.CLOSED])
        assert outcome == ["cancelled"]
        assert client.state is ConnectionState.CLOSED


# ---------------------------------------------------------------- P.6b: findings of the P.6 review (R-1 … R-15)


async def test_r1_a_failing_callback_is_logged_without_its_text(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """Review 1 (§4.4.4, §9): name and type only, never the message, the traceback or the chain.

    A ``TokenChanged`` subscriber can put the token into what it raises; both
    the ``CancelledError`` row and the ``Exception`` row must keep it out of the log.
    """
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        secrets: list[str] = []

        async def cancels_with_the_token(event: SessionEvent) -> None:
            if isinstance(event, TokenChanged):
                secrets.append(event.token.token)
                await asyncio.sleep(0)
                message = f"marker-cancelled {event.token.token}"
                raise asyncio.CancelledError(message)

        def raises_with_the_token(event: SessionEvent) -> None:
            if isinstance(event, TokenChanged):
                cause = RuntimeError(f"marker-cause {event.token.token}")
                message = f"marker-raised {event.token.token}"
                raise ValueError(message) from cause  # noqa: TRY004 - a consumer bug, not a type check

        client.subscribe_events(cancels_with_the_token)
        client.subscribe_events(raises_with_the_token)
        with caplog.at_level(logging.DEBUG):
            await client.connect()
        assert secrets
        failures = [record for record in caplog.records if FAILURE_LOG in record.getMessage()]
        assert len(failures) == 2
        for record in failures:
            assert record.levelno == logging.WARNING
            assert record.exc_info is None
        assert "marker-" not in caplog.text
        assert secrets[0] not in caplog.text
        messages = " ".join(record.getMessage() for record in failures)
        assert "subscriber #1 raised CancelledError" in messages
        assert "subscriber #2 raised ValueError" in messages


def _session_tasks() -> set[str]:
    """The names of the session's own tasks still running (``aioloxone-*``)."""
    return {
        task.get_name() for task in asyncio.all_tasks() if task.get_name().startswith("aioloxone-") and not task.done()
    }


def _wake_due(clock: ManualClock, seconds: float) -> None:
    """Move ``clock`` and wake its due sleepers **without yielding**: the same tick as the next statement."""
    clock._t += seconds
    for deadline, future in list(clock._sleepers):
        if deadline <= clock._t and not future.done():
            future.set_result(None)


async def _stored_token(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]) -> Any:
    seed = make_client(fake, http)
    clients.append(seed)
    await seed.connect()
    token = seed.token
    await seed.close()
    return token


async def test_r2_concurrent_runs_share_one_first_pass_grace(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 2 (§3.7, §7.5): two ``run()`` calls on a first-pass 401 hand it to **one** supervisor."""
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        fake.config.ll_code_401 = LlCode401(count=1000)
        clock = ManualClock()
        client = make_client(fake, http, clock=clock, rng=FixedRng())
        clients.append(client)
        runs = [asyncio.create_task(client.run()), asyncio.create_task(client.run())]
        # The handoff, not "something sleeps": an open pass sleeps its own 90 s
        # read timeout, so any-sleeper is true before the 401 even arrives (WP L.13).
        await eventually(lambda: supervisor_sleeping(client, clock, 1 * FACTOR))
        await settle()
        assert sum(1 for task in asyncio.all_tasks() if task.get_name() == "aioloxone-session") == 1
        assert client.state is ConnectionState.CONNECTING
        await client.close()
        await asyncio.gather(*runs)
        await settle()
        assert _aioloxone_tasks(before) == set()


async def test_r3_once_state_reads_closed_no_session_task_is_left(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 3 (§7.6 rule 1): with no delivery running, the teardown delivers ``CLOSED`` itself.

    The Home Assistant shutdown cancels ``run()`` and does not wait for it, so
    the session's tasks must be gone by the time ``state`` reads ``CLOSED``,
    not one loop tick later.
    """
    async with asyncio.timeout(LIMIT):
        live = await start_live(fake, http, clients)
        flips: list[ConnectionState] = []
        live.client.subscribe_connection(lambda event: flips.append(event.state))
        assert live.task is not None
        live.task.cancel()
        while live.client.state is not ConnectionState.CLOSED:  # noqa: ASYNC110 - checked in the flip's own tick
            await asyncio.sleep(0)
        assert _session_tasks() == set()
        assert flips == [ConnectionState.CLOSED]
        with pytest.raises(asyncio.CancelledError):
            await live.task


async def test_r3b_a_close_cancelled_during_the_teardowns_own_delivery(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """§7.6 rules 1 and 4: the teardown delivering ``CLOSED`` itself is stopped like the dispatcher."""
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        client = await _connected(fake, http, clients)
        blocked = Blocked()
        client.subscribe_connection(blocked)
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.2):
                await client.close()
        assert blocked.started.is_set()
        await settle()
        assert blocked.seen == ["cancelled"]
        await client.close()  # the teardown ended normally: a later close() returns quietly
        await settle()
        assert _aioloxone_tasks(before) == set()


async def test_r4_no_reconnect_starts_after_the_close_latch(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review 4 (§7.6): a back-off that ends in the tick ``close()`` is called starts no pass."""
    async with asyncio.timeout(LIMIT):
        live = await start_live(fake, http, clients)
        phases: list[bool] = []
        real = live.client._http_phase

        async def recording() -> None:
            phases.append(live.client._closed)
            await real()

        monkeypatch.setattr(live.client, "_http_phase", recording)
        await live.end_pass_with(Fault.CLOSE_1011)
        await eventually(lambda: live.sleeping(1 * FACTOR))
        _wake_due(live.clock, 1 * FACTOR)
        await live.client.close()
        assert live.task is not None
        await live.task
        await settle()
        assert phases == []


async def test_r5_competing_cleanup_cancels_a_pass_once_and_settles_its_ending(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review 5 (§7.6): close() during the bootstrap, two connect() callers, a slow socket close."""
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        client = make_client(fake, http)
        clients.append(client)

        async def held_login() -> None:
            await asyncio.Event().wait()  # the pass sits in its bootstrap, the socket open

        monkeypatch.setattr(client, "_authenticate", held_login)
        callers = [asyncio.create_task(client.connect()), asyncio.create_task(client.connect())]
        await eventually(lambda: client._channel is not None)
        channel = client._channel
        assert channel is not None
        gate = asyncio.Event()
        seen: list[str] = []
        real_close = channel.close

        async def slow_close(*args: Any, **kwargs: Any) -> None:
            try:
                await gate.wait()
            except asyncio.CancelledError:
                seen.append("cancelled")
                raise
            await real_close(*args, **kwargs)

        channel.close = slow_close  # type: ignore[method-assign]
        closing = asyncio.create_task(client.close())
        await eventually(lambda: client._ended is not None and client._ended.done())
        await settle()
        ending = await client.wait_ended()  # settled while the socket is still closing
        assert isinstance(ending, LoxoneError)
        gate.set()
        results = await asyncio.gather(*callers, return_exceptions=True)
        assert all(isinstance(result, LoxoneConnectionError) for result in results)
        await closing
        assert seen == []
        await settle()
        assert _aioloxone_tasks(before) == set()


async def test_r6_a_stopped_delivery_starts_no_further_subscriber_of_the_same_item(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 6 (§7.6 rule 4): a callback that absorbs the stop does not let its siblings run."""
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        started = asyncio.Event()
        later: list[float | str] = []

        async def absorbs(value: StateValue) -> None:
            started.set()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.Event().wait()

        client.subscribe(SWITCH_STATE_UUID, absorbs)
        client.subscribe(SWITCH_STATE_UUID, lambda value: later.append(value.value))
        fake.push(SWITCH_STATE_UUID, 1.0)
        await started.wait()
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.2):
                await client.close()
        await settle()
        assert later == []


@pytest.mark.parametrize("style", ["async", "sync"])
async def test_r7_a_callback_cancelling_its_own_task_fails_alone(
    style: str, fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """Review 7 (§4.4.4, CG-1): a self-cancelling callback is that callback's failure; delivery goes on."""
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        sibling: list[float | str] = []

        async def cancels_itself_async(value: StateValue) -> None:
            cast_task = asyncio.current_task()
            assert cast_task is not None
            cast_task.cancel()
            await asyncio.sleep(0)

        def cancels_itself_sync(value: StateValue) -> None:
            cast_task = asyncio.current_task()
            assert cast_task is not None
            cast_task.cancel()

        client.subscribe(SWITCH_STATE_UUID, cancels_itself_async if style == "async" else cancels_itself_sync)
        client.subscribe(SWITCH_STATE_UUID, lambda value: sibling.append(value.value))
        fake.push(SWITCH_STATE_UUID, 1.0)
        fake.push(SWITCH_STATE_UUID, 2.0)
        await eventually(lambda: _value(client, SWITCH_STATE_UUID) == 2.0)
        await client._barrier()  # a marker queued behind both values is reached
        assert sibling == [1.0, 2.0]
        assert caplog.text.count(FAILURE_LOG) == 1
        assert client.state is ConnectionState.CONNECTED


async def test_r8_a_connect_waiter_passes_the_failure_barrier_too(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 8 (§3.7): every participant raises only after the login's ``TokenChanged`` was delivered."""
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        client = make_client(fake, http)
        clients.append(client)
        gate = asyncio.Event()
        held = asyncio.Event()

        async def holds_the_token(event: SessionEvent) -> None:
            if isinstance(event, TokenChanged):
                held.set()
                await gate.wait()

        client.subscribe_events(holds_the_token)
        fake.inject(Fault.LL_CODE_503, route="jdev/sps/LoxAPPversion3")  # fails after the login
        callers = [asyncio.create_task(client.connect()), asyncio.create_task(client.connect())]
        await held.wait()
        await eventually(lambda: client._main is not None and client._main.done())
        await settle()
        assert [caller.done() for caller in callers] == [False, False]
        gate.set()
        results = await asyncio.gather(*callers, return_exceptions=True)
        assert isinstance(results[0], LoxoneConnectionError)
        assert results[1] is results[0]
        await settle()
        assert _aioloxone_tasks(before) == set()


def _without_text_table(fake: FakeMiniserver) -> None:
    fake.config.initial_tables = (MessageType.VALUE_TABLE,)  # §3.5's predicate never holds


async def _held_arm(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> tuple[MiniserverClient, Blocked, asyncio.Task[None]]:
    """A first ``start_updates()`` whose initial value is held by a subscriber, and whose text table never comes."""
    client = make_client(fake, http, initial_tables_window=0.3)
    clients.append(client)
    await client.connect()
    blocked = Blocked()
    client.subscribe(SWITCH_STATE_UUID, blocked)
    _without_text_table(fake)
    arming = asyncio.create_task(client.start_updates())
    await blocked.started.wait()
    return client, blocked, arming


async def _retry_works(fake: FakeMiniserver, client: MiniserverClient) -> None:
    fake.config.initial_tables = (MessageType.VALUE_TABLE, MessageType.TEXT_TABLE)
    await client.connect()
    await client.start_updates()
    assert client.state is ConnectionState.CONNECTED


async def test_r9a_a_failed_first_arm_delivers_its_values_before_it_raises(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 9 (§3.7): the failed pass's queued values reach subscribers, then the call raises, nothing runs."""
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        client, blocked, arming = await _held_arm(fake, http, clients)
        await eventually(lambda: client._main is not None and client._main.done())
        await settle()
        assert not arming.done()  # the held initial value is still being delivered
        blocked.gate.set()
        with pytest.raises(LoxoneTimeoutError):
            await arming
        assert blocked.seen == ["returned"]
        await settle()
        assert _aioloxone_tasks(before) == set()
        await _retry_works(fake, client)


async def test_r9b_a_cancelled_first_arm_cancels_the_running_callback(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 9 (§3.7): the caller asked to stop now — the callback is cancelled, the queue dropped, retry works."""
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        client, blocked, arming = await _held_arm(fake, http, clients)
        arming.cancel()
        with pytest.raises(asyncio.CancelledError):
            await arming
        await settle()
        assert blocked.seen == ["cancelled"]
        assert _aioloxone_tasks(before) == set()
        blocked.gate.set()  # it stays subscribed: let it pass the retry's initial value
        await _retry_works(fake, client)


async def test_r10_repeat_connect_and_start_updates_return_at_once(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 10 (§3.7): their events were delivered already; no new barrier behind a held callback."""
    async with asyncio.timeout(LIMIT):
        client, blocked, _ = await _blocked_client(fake, http, clients)
        async with asyncio.timeout(0.5):
            await client.connect()
            await client.start_updates()
        assert blocked.seen == []
        blocked.gate.set()


@pytest.mark.parametrize("first", ["run", "connect"])
async def test_r11_connect_and_run_judge_one_401_by_their_own_rule(
    first: str, fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 11 (§3.7, §7.5): whichever call comes first, connect() judges, run() enters its window."""
    async with asyncio.timeout(LIMIT):
        token = await _stored_token(fake, http, clients)
        fake.config.ll_code_401 = LlCode401(count=1000)
        clock = ManualClock()
        ledger = AuthFailureLedger()
        client = make_client(fake, http, token=token, auth_failures=ledger, clock=clock, rng=FixedRng())
        clients.append(client)
        if first == "run":
            running = asyncio.create_task(client.run())
            await asyncio.sleep(0)
            connecting = asyncio.create_task(client.connect())
        else:
            connecting = asyncio.create_task(client.connect())
            await asyncio.sleep(0)
            running = asyncio.create_task(client.run())
        with pytest.raises(LoxoneConnectionError) as caught:
            await connecting
        assert caught.value.code == 401
        assert ledger.failures == 1
        await eventually(lambda: supervisor_sleeping(client, clock, 1 * FACTOR))
        assert not running.done()  # in the supervisor's §7.5 window
        assert client.state is ConnectionState.CONNECTING
        await client.close()
        await running


async def test_r12_a_seeded_subscriber_never_receives_a_value_older_than_its_seed(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 12 (§4.4.2): seed from ``snapshot()``, subscribe — queued older values are not replayed."""
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        gate = asyncio.Event()

        async def holding(value: StateValue) -> None:
            await gate.wait()

        client.subscribe(DIMMER_VALUE_UUID, holding)
        fake.push(DIMMER_VALUE_UUID, 40.0)
        fake.push(SWITCH_STATE_UUID, 11.0)
        fake.push(SWITCH_STATE_UUID, 22.0)
        await eventually(lambda: _value(client, SWITCH_STATE_UUID) == 22.0)
        published: list[float | str | None] = [_value(client, SWITCH_STATE_UUID)]
        client.subscribe(SWITCH_STATE_UUID, lambda value: published.append(value.value))
        gate.set()
        fake.push(SWITCH_STATE_UUID, 33.0)
        await eventually(lambda: published[-1] == 33.0)
        assert published == [22.0, 33.0]


async def test_r12b_a_structure_rebind_with_a_queued_burst_publishes_no_stale_value(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 12: the integration's pattern — rebind on ``StructureChanged``, seed, subscribe."""
    async with asyncio.timeout(LIMIT):
        live = await start_live(fake, http, clients)
        gate = asyncio.Event()
        published: list[float | str] = []

        async def holding(value: StateValue) -> None:
            await gate.wait()

        def rebind(event: StructureChanged) -> None:
            snapshot = live.client.snapshot()
            assert snapshot is not None
            published.append(snapshot.states[NEW_STATE_UUID].value)
            live.client.subscribe(NEW_STATE_UUID, lambda value: published.append(value.value))

        live.client.subscribe(DIMMER_VALUE_UUID, holding)
        live.client.subscribe_structure_changed(rebind)
        fake.push(DIMMER_VALUE_UUID, 40.0)  # holds the dispatcher: everything below queues up
        _deploy(fake)
        await live.end_pass_with(Fault.CLOSE_1011)
        await live.back_off(1 * FACTOR)
        await eventually(lambda: _value(live.client, NEW_STATE_UUID) == 1.0)
        fake.push(NEW_STATE_UUID, 2.0)
        fake.push(NEW_STATE_UUID, 3.0)
        await eventually(lambda: _value(live.client, NEW_STATE_UUID) == 3.0)
        gate.set()
        await eventually(lambda: bool(published))
        fake.push(NEW_STATE_UUID, 4.0)
        await eventually(lambda: published[-1] == 4.0)
        assert published == [3.0, 4.0]
        await live.client.close()


async def test_r13_a_re_registered_callable_does_not_receive_the_item_in_delivery(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 13 (§4.4.2): membership is the registration, not the callable."""
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        got: list[float | str] = []
        handles: list[Callable[[], None]] = []

        def record(value: StateValue) -> None:
            got.append(value.value)

        def swap(value: StateValue) -> None:
            if len(handles) == 1:
                handles[0]()
                handles.append(client.subscribe(SWITCH_STATE_UUID, record))

        client.subscribe(SWITCH_STATE_UUID, swap)
        handles.append(client.subscribe(SWITCH_STATE_UUID, record))
        fake.push(SWITCH_STATE_UUID, 1.0)
        await eventually(lambda: len(handles) == 2)
        fake.push(SWITCH_STATE_UUID, 2.0)
        await eventually(lambda: 2.0 in got)
        assert got == [2.0]


async def test_r12c_an_event_subscriber_still_receives_what_was_queued_before_it(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Review 12, the other half: events keep FIFO for a late subscriber (§4.4.2).

    Events carry no snapshot to seed from; the integration adds its weather
    entity on the first table and the entity subscribes after the next
    table was queued.
    """
    async with asyncio.timeout(LIMIT):
        client = await _connected(fake, http, clients)
        gate = asyncio.Event()

        async def holding(value: StateValue) -> None:
            await gate.wait()

        client.subscribe(DIMMER_VALUE_UUID, holding)
        fake.push(DIMMER_VALUE_UUID, 40.0)
        fake.push_text(TEXT_STATE_UUID, "queued")
        await eventually(lambda: _value(client, TEXT_STATE_UUID) == "queued")
        texts: list[str] = []
        client.subscribe_events(lambda event: texts.append(event.text) if isinstance(event, TextStateEvent) else None)
        gate.set()
        await eventually(lambda: texts == ["queued"])


# ---------------------------------------------------------------- P.6c: findings 1-4 of the P.6b review (C-1 … C-4)


class _Metaclass(type):
    """A metaclass whose ``__qualname__`` lookup raises: a type name must not be read through it."""

    secret = ""

    def __getattribute__(cls, name: str) -> Any:
        if name in {"__qualname__", "__name__", "__module__"}:
            message = f"marker-type {_Metaclass.secret}"
            raise RuntimeError(message)
        return super().__getattribute__(name)


class _HostileError(Exception, metaclass=_Metaclass):
    """A consumer error type whose name lookup raises."""


class _HostileCallable:
    """A callable object whose metadata lookup raises with the token it received."""

    def __init__(self) -> None:
        self.token = ""

    def __getattr__(self, name: str) -> Any:
        message = f"marker-meta {self.token}"
        raise RuntimeError(message)

    def __call__(self, event: SessionEvent) -> None:
        if isinstance(event, TokenChanged):
            self.token = event.token.token
            _Metaclass.secret = event.token.token
            message = "a consumer bug"
            raise ValueError(message)  # noqa: TRY004 - a consumer bug, not a type check


async def test_c1_describing_a_failing_callback_never_calls_into_it(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """P.6b review 1 (§4.4.4, §9): the log label comes from static metadata, never from the callback.

    The callable's ``__getattr__`` and its error type's metaclass both raise
    with the token. Neither may run: no logger (the dispatcher's or asyncio's
    unhandled-task log) sees the marker, and the healthy sibling still gets the
    ``TokenChanged``.
    """
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        hostile = _HostileCallable()
        sibling: list[SessionEvent] = []

        def raises_a_hostile_type(event: SessionEvent) -> None:
            if isinstance(event, TokenChanged):
                raise _HostileError

        client.subscribe_events(hostile)
        client.subscribe_events(raises_a_hostile_type)
        client.subscribe_events(sibling.append)
        with caplog.at_level(logging.DEBUG):
            await client.connect()
            await client.start_updates()
            dispatcher = client._dispatcher
            fake.push_text(TEXT_STATE_UUID, "later")
            await eventually(lambda: any(isinstance(event, TextStateEvent) for event in sibling))
            assert client._dispatcher is dispatcher  # the dispatcher survived the failures
            await client.close()
            gc.collect()
            await settle()
        assert hostile.token
        assert any(isinstance(event, TokenChanged) for event in sibling)
        assert "marker-" not in caplog.text
        assert hostile.token not in caplog.text
        failures = [record.getMessage() for record in caplog.records if FAILURE_LOG in record.getMessage()]
        assert len(failures) == 2
        assert any("subscriber #1 raised ValueError" in message for message in failures)
        assert any("subscriber #2 raised a consumer-defined exception type" in message for message in failures)


async def test_p6d_no_consumer_written_name_reaches_the_failure_log(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """P.6c review 1 (§4.4.4, §9): a callback's ``__module__`` and an error type's ``__qualname__`` are consumer text.

    Both are writable, so the callback that receives the ``TokenChanged``
    writes the token into its own function's ``__module__`` and into its
    error class's ``__qualname__`` before it raises. The failure log names the
    subscriber by number and the error by a fixed label: the token never
    appears.
    """

    class ConsumerError(Exception):
        """A consumer error type; its ``__qualname__`` is rewritten at run time."""

    seen: list[str] = []

    def leaky(event: SessionEvent) -> None:
        if isinstance(event, TokenChanged):
            token = event.token.token
            seen.append(token)
            leaky.__module__ = token
            ConsumerError.__qualname__ = token
            raise ConsumerError

    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        client.subscribe_events(leaky)
        with caplog.at_level(logging.DEBUG):
            await client.connect()
            await client.start_updates()
            await eventually(lambda: bool(seen))
            await client.close()
            await settle()
        assert seen
        assert seen[0] not in caplog.text
        failures = [record.getMessage() for record in caplog.records if FAILURE_LOG in record.getMessage()]
        assert failures == [
            "a subscriber callback raised; delivery continues (subscriber #1 raised a consumer-defined exception type)"
        ]


async def test_c2_a_connect_in_the_401_handoff_joins_the_bootstrap(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """P.6b review 2 (§3.7): a ``connect()`` scheduled when ``run()``'s first-pass 401 is published.

    It must join that bootstrap and report its outcome — never start a second
    first pass that ``run()``'s grace handoff then overwrites.
    """
    async with asyncio.timeout(LIMIT):
        before = asyncio.all_tasks()
        fake.config.ll_code_401 = LlCode401(count=1000)
        clock = ManualClock()
        client = make_client(fake, http, clock=clock, rng=FixedRng())
        clients.append(client)
        phases: list[int] = []
        held = asyncio.Event()
        real_phase = client._http_phase

        async def gated_phase() -> None:
            phases.append(len(phases))
            if len(phases) > 1:
                await held.wait()  # a second bootstrap would sit here
            await real_phase()

        monkeypatch.setattr(client, "_http_phase", gated_phase)
        third: list[asyncio.Task[None]] = []
        real_settle = client._settle_boot

        def settle_and_schedule(boot: Any, failure: BaseException | None) -> None:
            real_settle(boot, failure)
            third.append(asyncio.create_task(client.connect()))  # runs at the outcome's publication

        monkeypatch.setattr(client, "_settle_boot", settle_and_schedule)
        running = asyncio.create_task(client.run())
        await eventually(lambda: bool(third) and third[0].done())
        await eventually(lambda: supervisor_sleeping(client, clock, 1 * FACTOR))
        with pytest.raises(LoxoneError):
            third[0].result()
        assert phases == [0]
        assert sum(1 for task in asyncio.all_tasks() if task.get_name() == "aioloxone-session") == 1
        assert client.state is ConnectionState.CONNECTING
        await client.close()
        await running
        await settle()
        assert _aioloxone_tasks(before) == set()


async def test_c3_an_awaited_close_is_the_shutdown_owner(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """P.6b review 3 (§7.6 rule 2, contract §Lifecycle): a host's stop hook awaits ``close()``.

    With the pass's socket close held, ``close()`` stays pending; once it
    returns, ``state`` reads ``CLOSED``, no session task is left and the
    background ``run()`` has ended — nothing is left for a host that does not
    await cancelled tasks.
    """
    async with asyncio.timeout(LIMIT):
        live = await start_live(fake, http, clients)
        channel = live.client._channel
        assert channel is not None
        gate = asyncio.Event()
        real_close = channel.close

        async def held_close(*args: Any, **kwargs: Any) -> None:
            await gate.wait()
            await real_close(*args, **kwargs)

        channel.close = held_close  # type: ignore[method-assign]
        stopping = asyncio.create_task(live.client.close())  # the host's awaited stop job
        await settle()
        assert not stopping.done()
        assert live.client.state is not ConnectionState.CLOSED
        gate.set()
        await stopping
        after: ConnectionState = live.client.state
        assert after is ConnectionState.CLOSED
        assert _session_tasks() == set()
        assert live.task is not None
        assert live.task.done()


async def test_c3b_close_awaits_a_stopped_dispatcher_still_unwinding(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """P.6b review 3 (§1.3, §7.6 rule 2): the awaited ``close()`` also outlasts a cancelled first arm's dispatcher.

    The first ``start_updates()`` is cancelled while its callback is held in
    its cancellation cleanup; a host's stop job then awaits ``close()``. It
    must not return while that dispatcher still runs.
    """
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http, initial_tables_window=0.3)
        clients.append(client)
        await client.connect()
        started = asyncio.Event()
        cleanup = asyncio.Event()

        async def unwinds_slowly(value: StateValue) -> None:
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                await cleanup.wait()
                raise

        client.subscribe(SWITCH_STATE_UUID, unwinds_slowly)
        _without_text_table(fake)
        arming = asyncio.create_task(client.start_updates())
        await started.wait()
        arming.cancel()
        with pytest.raises(asyncio.CancelledError):
            await arming
        stopping = asyncio.create_task(client.close())
        await settle()
        try:
            assert not stopping.done()  # the stopped dispatcher is still unwinding
        finally:
            cleanup.set()
        await stopping
        assert client.state is ConnectionState.CLOSED
        assert _session_tasks() == set()


async def test_c4_a_stopped_dispatcher_unwinds_before_the_retry_delivers(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """P.6b review 4 (§3.7, §4.4.2): the cancelled first arm's dispatcher never releases the retry's barrier.

    The old callback is held in its cancellation cleanup while the retry's
    ``connect()`` runs; the retry's first event waits until the old dispatcher
    has unwound, and ``connect()`` returns only after that event was delivered.
    """
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http, initial_tables_window=0.3)
        clients.append(client)
        await client.connect()
        order: list[str] = []
        started = asyncio.Event()
        cleanup = asyncio.Event()

        async def unwinds_slowly(value: StateValue) -> None:
            if started.is_set():
                return
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                await cleanup.wait()
                order.append("old unwound")
                raise

        held = asyncio.Event()
        retry_seen = asyncio.Event()

        async def holds_the_retry(event: SessionEvent) -> None:
            if isinstance(event, StructureChanged) and not retry_seen.is_set():
                retry_seen.set()
                order.append("retry delivery")
                await held.wait()

        client.subscribe(SWITCH_STATE_UUID, unwinds_slowly)
        _without_text_table(fake)
        arming = asyncio.create_task(client.start_updates())
        await started.wait()
        arming.cancel()
        with pytest.raises(asyncio.CancelledError):
            await arming
        client.subscribe_events(holds_the_retry)
        fake.config.initial_tables = (MessageType.VALUE_TABLE, MessageType.TEXT_TABLE)
        fake.set_last_modified(NEW_MARKER)  # the retry announces a new structure: one event to hold
        retry = asyncio.create_task(client.connect())
        await eventually(
            lambda: any(isinstance(item, StructureChanged) for _, item in client._queue) or retry_seen.is_set()
        )
        await settle()
        assert order == []  # the old dispatcher is still unwinding: nothing of the retry is delivered yet
        cleanup.set()
        await eventually(retry_seen.is_set)
        await settle()
        assert order == ["old unwound", "retry delivery"]
        assert not retry.done()  # its barrier sits behind the held delivery, never released by the old task
        held.set()
        await retry
        await client.start_updates()
        assert client.state is ConnectionState.CONNECTED
