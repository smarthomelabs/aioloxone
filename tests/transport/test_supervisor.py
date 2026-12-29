"""The supervisor against the fake Miniserver: one test per policy row, flips, back-off, close (transport §7).

Every row test drives the fake's fault injection (testing §4.1a, ``route=``
included) or its ``ll_code_401`` knob (testing §3), and asserts three things: the exact event sequence, the
back-off the supervisor scheduled on the injected clock (the jitter source is a
fixed factor, so the schedule is exact), and what the fake recorded. No test
sleeps on the wall clock: the back-off is passed by advancing a
:class:`ManualClock`.
"""

# ruff: noqa: SLF001 - the tests read the supervisor's counters

from __future__ import annotations

import asyncio
import functools
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp
import pytest

from aioloxone.contract import (
    AuthRequired,
    ConnectionChanged,
    ConnectionState,
    SessionEvent,
    TokenChanged,
)
from aioloxone.errors import (
    LoxoneConnectionError,
    LoxoneError,
    LoxoneInvalidCredentialsError,
    LoxoneTimeoutError,
    LoxoneUserBlockedError,
    LoxoneUserDisabledError,
)
from aioloxone.protocol.framing import MessageType
from aioloxone.testing import SWITCH_STATE_UUID, FakeMiniserver, Fault, LlCode401
from aioloxone.transport import tuning
from aioloxone.transport.supervisor import PassEnding, Supervisor

from .conftest import (
    FACTOR,
    FixedRng,
    ManualClock,
    RequestLog,
    eventually,
    finish,
    make_client,
    settle,
    spec_config,
    start_first_pass,
    start_live,
)

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")

RECONNECTING = ConnectionState.RECONNECTING.value
CONNECTED = ConnectionState.CONNECTED.value
AUTH_REQUIRED = ConnectionState.AUTH_REQUIRED.value


# ---------------------------------------------------------------- the retryable close rows


@pytest.mark.parametrize("code", [1000, 1001, 1011, 1009, 1012, 1013])
async def test_an_ordinary_close_reconnects_on_the_schedule(
    code: int, fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Rows close 1000/1001/1006/1011, close 1009 and close 1012/1013: the plain schedule, the standard flip.

    A close 1009 the Miniserver sends is its close and the flip carries it;
    only this client's own parser refusal is ``oversize-message`` with no
    close code (transport §6.5, P.7b review item 5).
    """
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_CODE, code=code)
    mark = live.mark()
    await live.back_off(1 * FACTOR)
    await live.connected()
    assert live.seen == [("flip", RECONNECTING, None, code), ("flip", CONNECTED, None, None)]
    routes = live.routes_since(mark)
    assert "authwithtoken" in routes  # the stored-token path: no password login on a reconnect
    assert "jdev/sys/getjwt" not in routes
    assert routes[-1] == "jdev/sps/enablebinstatusupdate"  # every pass re-arms from the latch
    assert live.client.stats.reconnects == 1
    await finish(live)


async def test_an_abrupt_tcp_drop_is_the_network_row(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.DROP_TCP)
    await live.back_off(1 * FACTOR)
    await live.connected()
    assert [item[:2] for item in live.seen] == [("flip", RECONNECTING), ("flip", CONNECTED)]
    await finish(live)


async def test_the_watchdog_ending_is_the_network_row(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(fake, http, clients)
    for _ in range(5):
        fake.inject(Fault.STALL)  # swallow the keepalives: no frame comes back
    await live.clock.advance(60.0)
    await live.clock.advance(30.0)
    await eventually(lambda: live.client.state is ConnectionState.RECONNECTING)
    fake.clear_faults()  # the stalls left over must not swallow the next pass's key exchange
    await live.back_off(1 * FACTOR)
    await live.connected()
    assert live.seen == [("flip", RECONNECTING, None, None), ("flip", CONNECTED, None, None)]
    await finish(live)


async def test_an_unlisted_close_code_reconnects_with_its_reason(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Row "any other server-sent close code": survive it, name it on the flip, no auth action."""
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_CODE, code=4999)
    mark = live.mark()
    await live.back_off(1 * FACTOR)
    await live.connected()
    assert live.seen == [("flip", RECONNECTING, "unknown-close-code", 4999), ("flip", CONNECTED, None, None)]
    assert "jdev/sys/getjwt" not in live.routes_since(mark)
    await finish(live)


async def test_a_firmware_update_backs_off_at_least_a_minute(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Row close 4007: the 60 s floor, the reason on the flip, no extra reauthentication."""
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_4007)
    mark = live.mark()
    await live.back_off(60.0)
    await live.connected()
    assert live.seen == [("flip", RECONNECTING, "firmware-update", 4007), ("flip", CONNECTED, None, None)]
    assert "jdev/sys/getjwt" not in live.routes_since(mark)
    await finish(live)


@pytest.mark.parametrize("fault", [Fault.CLOSE_4004, Fault.CLOSE_4005])
async def test_a_user_change_reconnects_promptly_from_attempt_zero(
    fault: Fault, fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Row close 4004/4005: ``reset_backoff`` — after two failed attempts the next delay is attempt 0's again."""
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)  # attempt 0 → 0.75 s
    fake.inject(Fault.DROP_TCP)  # the next pass dies on its key exchange → attempt 1
    await live.back_off(1 * FACTOR)
    await eventually(lambda: live.sleeping(2 * FACTOR))
    fake.inject(fault)  # the pass after that is closed with the user-change code
    await live.clock.advance(2 * FACTOR)
    mark = live.mark()
    await live.back_off(1 * FACTOR)  # not 4 · 0.75: the outage is over (reset_backoff)
    await live.connected()
    assert [item[:2] for item in live.seen] == [("flip", RECONNECTING), ("flip", CONNECTED)]
    routes = live.routes_since(mark)
    assert "authwithtoken" in routes  # the stored-token path; the machine decides any login (T-29)
    assert "jdev/sys/getjwt" not in routes
    assert "jdev/sys/checktoken" not in routes  # no pre-auth token check (auth §4.4)
    await finish(live)


async def test_slots_exhausted_is_reported_once_per_outage(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Row close 4008 / LL 901: keep trying, one ``SlotsExhausted`` for the whole outage."""
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_4008)
    fake.inject(Fault.LL_CODE_901)  # the next pass's token command is answered 901 (testing §4.1a)
    await live.back_off(1 * FACTOR)
    await live.back_off(2 * FACTOR)
    await live.connected()
    assert live.seen == [
        ("flip", RECONNECTING, None, 4008),
        ("slots_exhausted", 4008),
        ("flip", CONNECTED, None, None),
    ]
    await finish(live)


async def test_out_of_service_is_reported_once_per_outage(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Row LL 503 / out-of-service header: back off, one ``OutOfService``, the token path unchanged."""
    live = await start_live(fake, http, clients)
    fake.inject(Fault.OUT_OF_SERVICE)
    fake.push(SWITCH_STATE_UUID, 1.0)  # the next binary message carries the header instead
    fake.inject(Fault.LL_CODE_503)  # the next pass's token command is answered 503 (testing §4.1a)
    await live.back_off(1 * FACTOR)
    mark = live.mark()
    await live.back_off(2 * FACTOR)
    await live.connected()
    assert live.seen == [("flip", RECONNECTING, None, None), ("out_of_service",), ("flip", CONNECTED, None, None)]
    assert "jdev/sys/getjwt" not in live.routes_since(mark)  # do not reauthenticate differently (auth §8.3)
    await finish(live)


async def test_the_auth_deadline_is_retried(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Row LL 420: an ordinary retry on the schedule.

    ``AUTH_TIMEOUT`` is testing §4.2's trigger for the row: the fake answers
    ``420`` and closes at ``auth_deadline`` (zero here: right after the
    handshake). It holds until cleared, so it is cleared before the next pass.
    """
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)
    fake.config.auth_deadline = 0.0
    fake.inject(Fault.AUTH_TIMEOUT)
    opened = fake.connections_opened
    await live.back_off(1 * FACTOR)
    await eventually(lambda: live.sleeping(2 * FACTOR))  # the 420 pass failed; the schedule advanced
    assert fake.connections_opened == opened + 1
    fake.clear_faults()
    fake.config.auth_deadline = 5.0
    await live.clock.advance(2 * FACTOR)
    await live.connected()
    assert [item[:2] for item in live.seen] == [("flip", RECONNECTING), ("flip", CONNECTED)]
    await finish(live)


# ---------------------------------------------------------------- the token rows (decided inside the pass)


async def test_an_invalid_token_logs_in_with_the_password_in_the_same_pass(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Row LL 477: drop the token (never kill it), one password login in this pass, no second reconnect."""
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)
    fake.inject(Fault.LL_CODE_477, route="authwithtoken")
    mark = live.mark()
    await live.back_off(1 * FACTOR)
    await live.connected()
    routes = live.routes_since(mark)
    assert routes.index("authwithtoken") < routes.index("jdev/sys/getkey2") < routes.index("jdev/sys/getjwt")
    assert routes.count("jdev/sys/keyexchange") == 1  # one pass
    assert "jdev/sys/killtoken" not in routes
    assert any(isinstance(event, TokenChanged) for event in live.events)
    assert live.client.stats.reconnects == 1
    await finish(live)


async def test_a_first_401_on_the_stored_token_retries_with_a_fresh_key(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Row LL 401 (stored token): a machine signal — a fresh key and the same command, no supervisor action."""
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)
    fake.config.ll_code_401 = LlCode401(count=1)  # re-armed between passes: the next token command (K2)
    mark = live.mark()
    await live.back_off(1 * FACTOR)
    await live.connected()
    routes = live.routes_since(mark)
    assert routes.count("authwithtoken") == 2
    assert routes.count("jdev/sys/getkey") == 2
    assert "jdev/sys/getjwt" not in routes
    assert [item[:2] for item in live.seen] == [("flip", RECONNECTING), ("flip", CONNECTED)]
    await finish(live)


# ---------------------------------------------------------------- the final rows


@pytest.mark.parametrize(
    ("code", "reason", "error"),
    [(4003, "user-blocked", LoxoneUserBlockedError), (4006, "user-disabled", LoxoneUserDisabledError)],
)
async def test_a_fatal_close_is_never_retried(  # noqa: PLR0913 - three parameters and three fixtures
    code: int,
    reason: str,
    error: type[LoxoneError],
    fake: FakeMiniserver,
    http: aiohttp.ClientSession,
    clients: list[Any],
    request_log: RequestLog,
) -> None:
    """Rows close 4003 / 4006: ``AUTH_REQUIRED`` with the reason, the error out of ``run()``, no further pass."""
    live = await start_live(fake, http, clients)
    opened = request_log.paths.count("/ws/rfc6455")
    await live.end_pass_with(Fault.CLOSE_CODE, code=code)
    assert live.task is not None
    with pytest.raises(error):
        await asyncio.wait_for(live.task, 5)
    assert live.seen == [("flip", AUTH_REQUIRED, reason, code), ("auth_required", reason)]
    assert live.client.state is ConnectionState.AUTH_REQUIRED
    with pytest.raises(LoxoneConnectionError, match="build a new one"):
        await live.client.connect()  # an ended session is not re-opened by hand
    await live.clock.advance(3600.0)
    await settle()
    assert request_log.paths.count("/ws/rfc6455") == opened  # never retried: retrying extends a block
    assert "jdev/sys/killtoken" not in [sent.route for sent in fake.sent]


async def test_a_4003_at_the_reconnect_open_ends_the_supervisor(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], request_log: RequestLog
) -> None:
    """The blocked socket "closes right after it opens" [D v16 p. 9] — on a reconnect, that is fatal too."""
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)
    fake.inject(Fault.CLOSE_4003)
    await live.back_off(1 * FACTOR)
    assert live.task is not None
    with pytest.raises(LoxoneUserBlockedError):
        await asyncio.wait_for(live.task, 5)
    assert live.seen == [
        ("flip", RECONNECTING, None, 1011),
        ("flip", AUTH_REQUIRED, "user-blocked", 4003),
        ("auth_required", "user-blocked"),
    ]
    opened = request_log.paths.count("/ws/rfc6455")
    await live.clock.advance(3600.0)
    await settle()
    assert request_log.paths.count("/ws/rfc6455") == opened


async def test_a_423_on_the_token_command_is_the_user_disabled_fatal(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Row LL 423: the same user fact as 4006 — fatal, no close code on the flip, the token kept."""
    live = await start_live(fake, http, clients)
    token = live.client.token
    await live.end_pass_with(Fault.CLOSE_1011)
    fake.inject(Fault.LL_CODE_423, route="authwithtoken")
    await live.back_off(1 * FACTOR)
    assert live.task is not None
    with pytest.raises(LoxoneUserDisabledError):
        await asyncio.wait_for(live.task, 5)
    assert live.seen == [
        ("flip", RECONNECTING, None, 1011),
        ("flip", AUTH_REQUIRED, "user-disabled", None),
        ("auth_required", "user-disabled"),
    ]
    assert live.client.token == token  # a user fact, not a token fact
    assert "jdev/sys/killtoken" not in [sent.route for sent in fake.sent]


async def test_a_booting_miniservers_401s_escalate_only_after_five_failures_and_300_seconds(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Rows LL 401 (password) below and past the §7.5 window — the 2026-09-02 incident.

    The stored token is refused (477), so every pass logs in with the password,
    and the booting device answers each login 401. With the factor 0.75 the
    failures land at 0, 0.75, 2.25, 5.25, 11.25, … s after the first: the fifth
    is far inside 300 s and stays quiet; the first failure past 300 s escalates.
    """
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)
    fake.inject(Fault.LL_CODE_477, route="authwithtoken")  # answers before the 401 knob (testing §4.1a)
    fake.config.ll_code_401 = LlCode401(count=20)
    delays = [FACTOR * 2**n for n in range(10)]
    elapsed = [sum(delays[1:n]) for n in range(1, 11)]  # failure n happens this long after failure 1
    escalating = next(n for n, span in enumerate(elapsed) if n >= 4 and span >= 300)
    for delay in delays[: escalating + 1]:
        await live.back_off(delay)
    assert live.task is not None
    with pytest.raises(LoxoneInvalidCredentialsError):
        await asyncio.wait_for(live.task, 5)
    assert live.seen == [
        ("flip", RECONNECTING, None, 1011),
        ("flip", AUTH_REQUIRED, "invalid-credentials", None),
        ("auth_required", "invalid-credentials"),
    ]
    logins = [sent.route for sent in fake.sent].count("jdev/sys/getjwt")
    assert logins == escalating + 2  # the first connect's login, then one per failed pass
    assert escalating > 4  # the fifth failure alone did not escalate: the 300 s bound held


# ---------------------------------------------------------------- flips, close, defects


async def test_three_failed_attempts_emit_no_extra_events(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """One outage, four passes: exactly one RECONNECTING and one CONNECTED; the schedule advances."""
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)
    fake.inject(Fault.DROP_TCP, count=3)  # re-arming replaces: three drops are one call (testing §4.1)
    for n in range(4):
        await live.back_off(FACTOR * 2**n)
    await live.connected()
    assert live.seen == [("flip", RECONNECTING, None, 1011), ("flip", CONNECTED, None, None)]
    assert live.client.stats.reconnects == 4
    await finish(live)


async def test_close_during_backoff_returns_within_one_tick(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_4007)
    await eventually(lambda: live.sleeping(60.0))
    loop = asyncio.get_running_loop()
    started = loop.time()
    await live.client.close()
    assert live.task is not None
    await asyncio.wait_for(live.task, 1)  # run() returns; it does not raise
    assert loop.time() - started < 0.5
    assert live.seen[-1] == ("flip", ConnectionState.CLOSED.value, None, None)
    assert live.client.state is ConnectionState.CLOSED
    assert not [task for task in asyncio.all_tasks() if task.get_name().startswith("aioloxone-")]


async def test_close_during_a_reconnect_pass_ends_it(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)
    fake.inject(Fault.REPLY_DELAY, seconds=0.5)  # the next pass hangs on its key exchange
    await live.back_off(1 * FACTOR)
    await eventually(lambda: live.client._channel is not None)
    await live.client.close()
    assert live.task is not None
    await asyncio.wait_for(live.task, 1)
    assert live.client.state is ConnectionState.CLOSED
    await eventually(lambda: fake.connections == 0)


async def test_cancelling_run_closes_the_session(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(fake, http, clients)
    assert live.task is not None
    live.task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await live.task
    assert live.client.state is ConnectionState.CLOSED
    with pytest.raises(LoxoneConnectionError):
        await live.client.start_updates()


async def test_a_defect_in_the_pass_factory_propagates_out_of_run(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """Transport §7.2's propagate row: a programming error is not retried and not dressed up."""
    live = await start_live(fake, http, clients)

    async def broken() -> None:
        message = "a bug in the library"
        raise TypeError(message)

    live.client._http_phase = broken  # type: ignore[method-assign]
    await live.end_pass_with(Fault.CLOSE_1011)
    await live.back_off(1 * FACTOR)
    assert live.task is not None
    with pytest.raises(TypeError, match="a bug in the library"):
        await asyncio.wait_for(live.task, 5)
    assert live.client.state is ConnectionState.CLOSED
    assert live.seen == [("flip", RECONNECTING, None, 1011), ("flip", ConnectionState.CLOSED.value, None, None)]
    assert "defect" in caplog.text


async def test_a_subscriber_error_is_no_defect(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """CG-1: a raising subscriber never ends the session, so it never reaches the propagate row."""
    live = await start_live(fake, http, clients)

    def bad(event: ConnectionChanged) -> None:
        message = "the consumer's bug"
        raise TypeError(message)

    live.client.subscribe_connection(bad)
    await live.end_pass_with(Fault.CLOSE_1011)
    await live.back_off(1 * FACTOR)
    await live.connected()
    assert live.task is not None
    assert not live.task.done()
    await finish(live)


async def test_two_hundred_reconnect_cycles_leave_nothing_behind(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A short soak (the long one is A.16): no task, no socket, no event left over."""
    live = await start_live(fake, http, clients)
    for _ in range(200):
        await live.end_pass_with(Fault.CLOSE_1011)
        # A pass that drops right after CONNECTED keeps advancing the schedule
        # (review M8); every 300 s this loop lets it stay up long enough to reset.
        await live.back_off(live.client._supervisor.next_delay or 1 * FACTOR)
        await live.clock.advance(tuning.BACKOFF_RESET_MIN_SECONDS)
        await live.connected()
    assert live.client.stats.reconnects == 200
    flips = [item for item in live.seen if item[0] == "flip"]
    assert flips == [("flip", RECONNECTING, None, 1011), ("flip", CONNECTED, None, None)] * 200
    await finish(live)
    assert not [task for task in asyncio.all_tasks() if task.get_name().startswith("aioloxone-")]
    await eventually(lambda: fake.connections == 0)


# ---------------------------------------------------------------- the supervisor alone


def _scheduled(supervisor: Supervisor, delay: float) -> bool:
    return supervisor.next_delay == delay


def _ending(*, connected: bool = False, error: LoxoneError | None = None) -> PassEnding:
    return PassEnding(error=error or LoxoneConnectionError(close_code=1006), connected=connected)


def _supervisor(run_pass: Callable[[], Awaitable[PassEnding]], clock: ManualClock) -> tuple[Supervisor, list[Any]]:
    record: list[Any] = []

    async def flip(state: ConnectionState, *, reason: str | None = None, close_code: int | None = None) -> None:
        record.append((state.value, reason, close_code))

    async def emit(event: SessionEvent) -> None:
        record.append(event)

    return Supervisor(run_pass, flip=flip, emit=emit, clock=clock, rng=FixedRng()), record


async def test_the_supervisor_alone_propagates_a_defect_of_its_first_pass() -> None:
    async def run_pass() -> PassEnding:
        message = "factory bug"
        raise TypeError(message)

    supervisor, record = _supervisor(run_pass, ManualClock())
    with pytest.raises(TypeError, match="factory bug"):
        await supervisor.run()
    assert record == []


async def test_the_supervisor_alone_closes_promptly_and_stays_closed() -> None:
    clock = ManualClock()
    passes = 0

    async def run_pass() -> PassEnding:
        nonlocal passes
        passes += 1
        return _ending()

    supervisor, _ = _supervisor(run_pass, clock)
    task = asyncio.create_task(supervisor.run(_ending(connected=True)))
    await eventually(lambda: supervisor.next_delay == FACTOR)
    await supervisor.close()
    # close() itself ends the back-off: run() is over now, without anyone else
    # cancelling it. (A wait_for here would cancel the task on its own timeout and
    # hide a close() that never cancelled.) The manual clock never moves, so only
    # close() can end the sleep.
    await asyncio.wait({task}, timeout=0.2)
    done = task.done()
    if not done:
        task.cancel()
        await asyncio.wait({task})
    assert done, "close() left run() sleeping in its back-off"
    assert task.result() is None
    assert passes == 0
    await supervisor.close()  # idempotent
    await supervisor.run()  # a closed supervisor runs nothing
    assert passes == 0


async def test_the_supervisor_alone_hands_every_decision_to_the_flip_point() -> None:
    """The session's flip point drops the repeats; the supervisor decides each attempt afresh."""
    clock = ManualClock()
    endings = [_ending(error=LoxoneConnectionError(close_code=4007)), _ending(error=LoxoneConnectionError())]

    async def run_pass() -> PassEnding:
        if endings:
            return endings.pop(0)
        await asyncio.get_running_loop().create_future()
        raise AssertionError

    supervisor, record = _supervisor(run_pass, clock)
    task = asyncio.create_task(supervisor.run(_ending(connected=True)))
    await eventually(lambda: supervisor.next_delay == FACTOR)
    await clock.advance(FACTOR)
    await eventually(lambda: supervisor.next_delay == 60.0)  # the 4007 floor
    await clock.advance(60.0)
    await eventually(lambda: supervisor.next_delay == 4 * FACTOR)  # the schedule kept advancing
    await clock.advance(4 * FACTOR)
    await eventually(lambda: supervisor.reconnects == 3)
    await supervisor.close()
    await asyncio.wait_for(task, 1)
    assert record == [
        ("reconnecting", None, 1006),
        ("reconnecting", "firmware-update", 4007),
        ("reconnecting", None, None),
    ]


async def test_a_connected_pass_starts_a_new_401_window() -> None:
    """Five rejections spanning 300 s escalate only when they are consecutive within one outage.

    Four quiet rejections, then a pass that reached ``CONNECTED`` and later
    ended on a rejection itself: that rejection is the first of a new run, so
    nothing escalates although five rejections now span more than 300 s.
    """
    clock = ManualClock()
    rejected = LoxoneInvalidCredentialsError(code=401)
    endings = [_ending(error=rejected) for _ in range(3)]
    # A pass that stayed up past the reset minimum is a new outage (transport §7.3, review M8).
    endings.append(PassEnding(error=rejected, connected=True, connected_seconds=tuning.BACKOFF_RESET_MIN_SECONDS))

    async def run_pass() -> PassEnding:
        if endings:
            return endings.pop(0)
        await asyncio.get_running_loop().create_future()
        raise AssertionError

    supervisor, record = _supervisor(run_pass, clock)
    task = asyncio.create_task(supervisor.run(_ending(error=rejected)))
    for delay in (FACTOR, 2 * FACTOR, 4 * FACTOR):
        await eventually(functools.partial(_scheduled, supervisor, delay))
        await clock.advance(delay)
    await eventually(lambda: supervisor.next_delay == 8 * FACTOR)  # four quiet rejections so far
    await clock.advance(400.0)  # the next pass connects and holds for a while, then is rejected
    await eventually(lambda: supervisor.reconnects == 4 and supervisor.next_delay == FACTOR)
    assert not task.done()  # not escalated: the connected pass started a new run (and a new outage)
    assert all(entry[0] == "reconnecting" for entry in record)
    await supervisor.close()
    await asyncio.wait_for(task, 1)


# ---------------------------------------------------------------- the WP-A.6 notes this package resolves


async def test_two_concurrent_start_updates_send_one_enablebinstatusupdate(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = make_client(fake, http, clock=ManualClock(), rng=FixedRng())
    clients.append(client)
    await client.connect()
    await asyncio.wait_for(asyncio.gather(client.start_updates(), client.start_updates()), 5)
    await client.start_updates()  # and a later call is a no-op
    assert [sent.route for sent in fake.sent].count("jdev/sps/enablebinstatusupdate") == 1
    assert client.state is ConnectionState.CONNECTED


async def test_the_table_window_runs_on_the_session_clock(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """One clock for the window and the arrivals: moving the session's clock expires the window."""
    fake = await fake_factory(spec_config(initial_tables=(MessageType.VALUE_TABLE,)))  # the text table never comes
    clock = ManualClock()
    client = make_client(fake, http, clock=clock, initial_tables_window=5.0)
    clients.append(client)
    await client.connect()
    task = asyncio.create_task(client.start_updates())
    await eventually(lambda: client._ack_at is not None)
    await settle()
    assert not task.done()
    await clock.advance(5.0)
    with pytest.raises(LoxoneTimeoutError):
        await asyncio.wait_for(task, 1)


async def test_an_interleaved_close_restarts_the_401_count() -> None:
    """Transport §7.5 "consecutive": a non-401 ending between rejections starts the count over.

    Four rejections (t = 0 … 300 s), a 1006 at 400 s, then four more (500 … 800 s).
    Nine rejections spanning 800 s, but never five in a row: nothing escalates.
    """
    clock = ManualClock()
    rejected = LoxoneInvalidCredentialsError(code=401)
    endings = [_ending(error=rejected) for _ in range(3)]
    endings.append(_ending(error=LoxoneConnectionError(close_code=1006)))
    endings += [_ending(error=rejected) for _ in range(4)]

    async def run_pass() -> PassEnding:
        if endings:
            return endings.pop(0)
        await asyncio.get_running_loop().create_future()
        raise AssertionError

    supervisor, record = _supervisor(run_pass, clock)
    task = asyncio.create_task(supervisor.run(_ending(error=rejected)))
    await eventually(lambda: supervisor.next_delay is not None)
    for passes in range(1, 9):
        await clock.advance(100.0)  # past every scheduled delay: one pass per step
        await eventually(functools.partial(_passes_started, supervisor, passes))
        assert not task.done(), f"escalated after pass {passes}"
    assert not any(isinstance(entry, AuthRequired) for entry in record)
    await supervisor.close()
    await asyncio.wait_for(task, 1)


def _passes_started(supervisor: Supervisor, count: int) -> bool:
    return supervisor.reconnects == count


# ---------------------------------------------------------------- the first pass under run() (ruling 2026-11-11)


async def test_first_pass_401s_below_the_line_keep_retrying_quietly(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], request_log: RequestLog
) -> None:
    """A booting Miniserver refuses the first login: run() retries, CONNECTING, no AuthRequired."""
    fake.config.ll_code_401 = LlCode401(count=4)
    live = await start_first_pass(fake, http, clients)
    for n in range(4):  # failures at 0, 0.75, 2.25, 5.25 s: below both bounds
        await live.back_off(FACTOR * 2**n)
    await live.connected()
    assert live.seen == [("flip", CONNECTED, None, None)]  # no RECONNECTING, no AUTH_REQUIRED
    assert request_log.paths.count("/ws/rfc6455") == 5
    assert [sent.route for sent in fake.sent].count("jdev/sps/enablebinstatusupdate") == 1
    await live.client.start_updates()  # run() armed the session: a no-op
    await finish(live)


async def test_first_pass_401s_past_the_line_raise_auth_required_once(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake.config.ll_code_401 = LlCode401(count=20)
    live = await start_first_pass(fake, http, clients)
    delays = [FACTOR * 2**n for n in range(10)]
    elapsed = [sum(delays[:n]) for n in range(10)]  # failure n+1 happens this long after failure 1
    escalating = next(n for n, span in enumerate(elapsed) if n >= 4 and span >= 300)
    for delay in delays[:escalating]:
        await live.back_off(delay)
    assert live.task is not None
    with pytest.raises(LoxoneInvalidCredentialsError):
        await asyncio.wait_for(live.task, 5)
    assert live.seen == [
        ("flip", AUTH_REQUIRED, "invalid-credentials", None),
        ("auth_required", "invalid-credentials"),
    ]
    assert live.client.state is ConnectionState.AUTH_REQUIRED
    assert [sent.route for sent in fake.sent].count("jdev/sys/getjwt") == escalating + 1


async def test_a_first_pass_401_then_success_connects_without_auth_required(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake.config.ll_code_401 = LlCode401(count=1)
    live = await start_first_pass(fake, http, clients)
    await live.back_off(FACTOR)
    await live.connected()
    assert live.seen == [("flip", CONNECTED, None, None)]
    assert any(isinstance(event, TokenChanged) for event in live.events)
    # The session is supervised from here like any other: a later pass reconnects.
    await live.clock.advance(tuning.BACKOFF_RESET_MIN_SECONDS)  # the first pass stayed up (§7.3, M8)
    await live.end_pass_with(Fault.CLOSE_1011)
    await live.back_off(FACTOR)
    await live.connected()
    assert live.seen[-2:] == [("flip", RECONNECTING, None, 1011), ("flip", CONNECTED, None, None)]
    await finish(live)


@pytest.mark.parametrize(
    ("trigger", "error"),
    [
        ("close-4003", LoxoneUserBlockedError),
        ("close-4006", LoxoneUserDisabledError),
        ("ll-423", LoxoneUserDisabledError),
    ],
)
async def test_a_fatal_first_pass_is_immediate(  # noqa: PLR0913 - two parameters and four fixtures
    trigger: str,
    error: type[LoxoneError],
    fake: FakeMiniserver,
    http: aiohttp.ClientSession,
    clients: list[Any],
    request_log: RequestLog,
) -> None:
    """The §7.5 grace window is for 401s only: a fatal first pass is raised at once, never retried.

    The LL 423 case answers ``authwithtoken``, so the session is built with a
    stored token: a 423 on ``getjwt`` is ``token-acquisition-refused``, another
    row (auth §4.10), not the user-disabled fatal.
    """
    token = None
    if trigger == "ll-423":
        seed = make_client(fake, http)
        clients.append(seed)
        await seed.connect()
        token = seed.token
        assert token is not None
        await seed.close()
        fake.inject(Fault.LL_CODE_423, route="authwithtoken")
    else:
        fake.inject(Fault.CLOSE_4003 if trigger == "close-4003" else Fault.CLOSE_4006)
    opened = request_log.paths.count("/ws/rfc6455")
    mark = len(fake.sent)
    live = await start_first_pass(fake, http, clients, token=token)
    assert live.task is not None
    with pytest.raises(error):
        await asyncio.wait_for(live.task, 5)
    await live.clock.advance(3600.0)
    await settle()
    assert request_log.paths.count("/ws/rfc6455") == opened + 1  # one socket, never retried
    if trigger == "ll-423":
        routes = live.routes_since(mark)
        assert routes[-1] == "authwithtoken"  # the fault answered the stored token's command ...
        assert "jdev/sys/getjwt" not in routes  # ... and no password login followed
    # Interim rule 4 unchanged for fatal endings: the error carries out of the call,
    # nothing is emitted and nothing is handed to the supervisor.
    assert live.events == []
    assert live.client.state is ConnectionState.CONNECTING


async def test_bare_connect_still_raises_its_own_401(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """The grace window belongs to the supervisor: connect() outside run() gets that pass's error."""
    fake.config.ll_code_401 = LlCode401(count=1)
    client = make_client(fake, http, clock=ManualClock(), rng=FixedRng())
    clients.append(client)
    with pytest.raises(LoxoneInvalidCredentialsError):
        await client.connect()
    assert client.state is ConnectionState.CONNECTING


async def test_close_during_the_first_pass_window_ends_run(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake.config.ll_code_401 = LlCode401(count=20)
    live = await start_first_pass(fake, http, clients)
    await eventually(lambda: live.sleeping(FACTOR))
    await live.client.close()
    assert live.task is not None
    await asyncio.wait_for(live.task, 1)  # run() returns; nothing raised
    assert live.seen == [("flip", ConnectionState.CLOSED.value, None, None)]


async def test_first_connected_pass_defect_closes_once_before_run_raises(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """[P] A defect after the first CONNECTED terminates delivery visibly (§7.2)."""
    live = await start_live(fake, http, clients)
    changes: list[ConnectionChanged] = []
    live.client.subscribe_connection(changes.append)

    async def broken(_: object) -> None:
        message = "first pass defect"
        raise RuntimeError(message)

    monkeypatch.setattr(live.client, "_handle_message", broken)
    fake.push(SWITCH_STATE_UUID, 1.0)
    assert live.task is not None
    with pytest.raises(RuntimeError, match="first pass defect"):
        await asyncio.wait_for(live.task, 5)
    assert live.client.state is ConnectionState.CLOSED
    assert changes == [ConnectionChanged(state=ConnectionState.CLOSED)]
    assert live.client.stats.reconnects == 0
    await live.client.close()
    assert len(changes) == 1


async def test_serial_swap_on_reconnect_sends_only_a_probe(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """[P] A previously authenticated session must stop at a changed identity (§2.6)."""
    live = await start_live(fake, http, clients, expected_serial=fake.config.serial)
    await live.end_pass_with(Fault.CLOSE_1011)
    mark = live.mark()
    fake.config.serial = "other"
    await live.back_off(FACTOR)
    assert live.task is not None
    with pytest.raises(LoxoneConnectionError) as caught:
        await asyncio.wait_for(live.task, 5)
    assert caught.value.reason == "serial-mismatch"
    assert live.seen == [("flip", RECONNECTING, None, 1011), ("flip", "closed", "serial-mismatch", None)]
    assert [sent.route for sent in fake.sent[mark:]] == ["jdev/cfg/apiKey"]
