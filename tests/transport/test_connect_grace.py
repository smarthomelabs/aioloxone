"""The §7.5 grace window on the bare ``connect()`` (owner ruling 2026-11-11, WP-A.7b).

Home Assistant sets up with ``connect()`` then ``start_updates()`` and builds a
**new** client for every setup retry. A Miniserver that is still booting
answers ``401`` to a valid stored token (the 2026-09-02 incident), so with a
stored token a ``401`` from ``connect()`` is judged by the supervisor's line
(at least 5 failures **and** at least 300 s): below it the call raises a
retryable ``LoxoneConnectionError`` (``code=401``), and only the rejection that
crosses it raises ``LoxoneInvalidCredentialsError``. The history lives in an
:class:`~aioloxone.transport.policy.AuthFailureLedger` the caller owns and
hands to each new client; every client here shares it and one manual clock.

Every test talks to the shipped fake over loopback: the booting device is its
``ll_code_401`` knob, the fatal endings its ``inject`` faults (testing §3,
§4.1a). A stored-token pass that is refused sends ``authwithtoken`` twice (the
fresh-key retry, auth §4.4a) and then the one password login (§4.7), so one
refused ``connect()`` uses three of the knob's answers.
"""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp
import pytest

from aioloxone.contract import ConnectionState, SessionEvent, TokenData
from aioloxone.errors import (
    LoxoneAuthError,
    LoxoneConnectionError,
    LoxoneError,
    LoxoneInvalidCredentialsError,
    LoxoneUserBlockedError,
    LoxoneUserDisabledError,
)
from aioloxone.testing import FakeMiniserver, Fault, LlCode401
from aioloxone.transport import AuthFailureLedger, MiniserverClient

from .conftest import FACTOR, FixedRng, Live, ManualClock, RequestLog, finish, make_client

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")

#: More refusals than any test here uses: the device stays "booting" until a test disarms it.
BOOTING = LlCode401(count=1000)


async def _stored_token(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]) -> TokenData:
    """Log in once with the password and return the token a consumer would have persisted."""
    seed = make_client(fake, http)
    clients.append(seed)
    await seed.connect()
    token = seed.token
    assert token is not None
    await seed.close()
    return token


class Setup:
    """The consumer's side of the ruling: one ledger, one clock, a new client per setup attempt."""

    def __init__(
        self, fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], token: TokenData | None
    ) -> None:
        self.fake = fake
        self.http = http
        self.clients = clients
        self.token = token
        self.ledger = AuthFailureLedger()
        self.clock = ManualClock()
        self.events: list[SessionEvent] = []
        self.last: MiniserverClient | None = None

    def client(self) -> MiniserverClient:
        """Build the next attempt's client, as Home Assistant does on every setup retry."""
        client = make_client(
            self.fake, self.http, token=self.token, auth_failures=self.ledger, clock=self.clock, rng=FixedRng()
        )
        client.subscribe_events(self.events.append)
        self.clients.append(client)
        self.last = client
        return client

    async def attempt(self) -> LoxoneError | None:
        """Run one setup attempt on a fresh client; return what ``connect()`` raised."""
        client = self.client()
        try:
            await client.connect()
        except LoxoneError as exc:
            assert client.state is ConnectionState.CONNECTING  # interim rule 4: nothing emitted, nothing runs
            return exc
        return None

    async def at(self, monotonic: float) -> LoxoneError | None:
        """Move the shared clock to ``monotonic`` and run one attempt there."""
        await self.clock.advance(monotonic - self.clock.monotonic())
        return await self.attempt()


def _pending(error: LoxoneError | None) -> bool:
    """Whether ``error`` is the below-the-line answer: retryable, ``code=401``, the 401 as its cause."""
    return (
        isinstance(error, LoxoneConnectionError)
        and not isinstance(error, LoxoneAuthError)
        and error.code == 401
        and isinstance(error.__cause__, LoxoneInvalidCredentialsError)
    )


async def test_401s_below_the_line_are_retryable_and_count_across_clients(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Six refusals inside 50 s: past the count bound, not the time bound — every one is retryable."""
    setup = Setup(fake, http, clients, await _stored_token(fake, http, clients))
    fake.config.ll_code_401 = BOOTING
    for n in range(6):
        error = await setup.at(10.0 * n)
        assert _pending(error), (n, error)
        assert (setup.ledger.failures, setup.ledger.first_failure) == (n + 1, 0.0)
        assert "refused the stored login" in str(error)
    assert setup.events == []  # no AuthRequired, no ConnectionChanged from any attempt
    assert len({id(client) for client in clients}) == 7  # the seed plus six separate clients


async def test_the_refusal_that_crosses_the_line_is_invalid_credentials_once(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Four refusals in 225 s stay retryable; the fifth, 300 s after the first, escalates — once."""
    setup = Setup(fake, http, clients, await _stored_token(fake, http, clients))
    fake.config.ll_code_401 = BOOTING
    for when in (0.0, 75.0, 150.0, 225.0):
        assert _pending(await setup.at(when))
    assert setup.ledger.failures == 4
    crossing = await setup.at(300.0)
    assert type(crossing) is LoxoneInvalidCredentialsError
    assert setup.events == []  # connect() emits no AuthRequired; the caller maps the error
    # The escalation was reported: the ledger starts over, and the next refusal is
    # the first of a new run, not a second escalation.
    assert (setup.ledger.failures, setup.ledger.first_failure) == (0, None)
    after = await setup.at(301.0)
    assert _pending(after)
    assert (setup.ledger.failures, setup.ledger.first_failure) == (1, 301.0)


async def test_a_successful_login_clears_the_ledger(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    setup = Setup(fake, http, clients, await _stored_token(fake, http, clients))
    fake.config.ll_code_401 = BOOTING
    for when in (0.0, 100.0, 200.0):
        assert _pending(await setup.at(when))
    fake.config.ll_code_401 = None  # the Miniserver finished booting
    assert await setup.at(250.0) is None
    assert (setup.ledger.failures, setup.ledger.first_failure) == (0, None)
    assert setup.last is not None
    await setup.last.close()
    # A later boot starts a fresh run: four refusals long after the first one stay retryable.
    fake.config.ll_code_401 = LlCode401(count=1000)
    for when in (400.0, 500.0, 600.0, 700.0):
        assert _pending(await setup.at(when))


async def test_without_a_stored_token_a_401_is_immediate(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A password login has no stored credential that a boot could explain: the 401 is raised at once."""
    setup = Setup(fake, http, clients, token=None)
    fake.config.ll_code_401 = BOOTING
    error = await setup.attempt()
    assert type(error) is LoxoneInvalidCredentialsError
    assert (setup.ledger.failures, setup.ledger.first_failure) == (0, None)


async def test_a_client_without_a_ledger_keeps_its_own(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """``auth_failures=None``: the window still applies, with the history kept in that one client."""
    token = await _stored_token(fake, http, clients)
    fake.config.ll_code_401 = BOOTING
    client = make_client(fake, http, token=token, clock=ManualClock(), rng=FixedRng())
    clients.append(client)
    with pytest.raises(LoxoneConnectionError) as first:
        await client.connect()
    assert _pending(first.value)
    with pytest.raises(LoxoneConnectionError) as second:
        await client.connect()  # the same client tries again: the count goes on
    assert "2 time(s)" in str(second.value)


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        (Fault.CLOSE_4003, LoxoneUserBlockedError),
        (Fault.CLOSE_4006, LoxoneUserDisabledError),
        (Fault.LL_CODE_423, LoxoneUserDisabledError),
    ],
)
async def test_fatal_endings_stay_immediate(
    fault: Fault,
    error: type[LoxoneError],
    fake: FakeMiniserver,
    http: aiohttp.ClientSession,
    clients: list[Any],
) -> None:
    """4003, 4006 and LL 423 are never judged by the window, even with a run already in the ledger."""
    setup = Setup(fake, http, clients, await _stored_token(fake, http, clients))
    fake.config.ll_code_401 = BOOTING
    for when in (0.0, 75.0):
        assert _pending(await setup.at(when))
    fake.config.ll_code_401 = None
    fake.inject(fault, route="authwithtoken")  # the stored token's command meets the fatal answer
    raised = await setup.at(80.0)
    assert type(raised) is error
    assert (setup.ledger.failures, setup.ledger.first_failure) == (0, None)  # "consecutive" is broken


async def test_another_ending_breaks_the_run(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A dropped connection between refusals starts the count over, as on the supervisor (§7.5)."""
    setup = Setup(fake, http, clients, await _stored_token(fake, http, clients))
    fake.config.ll_code_401 = BOOTING
    for when in (0.0, 75.0, 150.0, 225.0):
        assert _pending(await setup.at(when))
    fake.config.ll_code_401 = None
    fake.inject(Fault.CLOSE_1011, route="authwithtoken")
    dropped = await setup.at(250.0)
    assert type(dropped) is LoxoneConnectionError
    assert dropped is not None
    assert dropped.code != 401
    assert (setup.ledger.failures, setup.ledger.first_failure) == (0, None)
    fake.config.ll_code_401 = LlCode401(count=1000)
    assert _pending(await setup.at(300.0))  # would have been the fifth refusal past 300 s


async def test_run_keeps_its_own_window_and_ignores_the_ledger(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], request_log: RequestLog
) -> None:
    """``run()`` is unchanged: its first-pass 401 goes to the supervisor's window, not to the caller's ledger.

    The ledger is primed so that one more ``connect()`` refusal would escalate;
    ``run()`` still retries quietly and connects, and leaves the ledger alone.
    """
    token = await _stored_token(fake, http, clients)
    primed = AuthFailureLedger(failures=4, first_failure=-1000.0)
    clock = ManualClock()
    client = make_client(fake, http, token=token, auth_failures=primed, clock=clock, rng=FixedRng())
    clients.append(client)
    live = Live(client, clock, fake)
    fake.config.ll_code_401 = LlCode401(count=3)  # one refused pass: token, fresh-key retry, password
    opened = request_log.paths.count("/ws/rfc6455")
    live.task = asyncio.create_task(client.run())
    await live.back_off(FACTOR)
    await live.connected()
    assert live.seen == [("flip", ConnectionState.CONNECTED.value, None, None)]
    assert request_log.paths.count("/ws/rfc6455") == opened + 2
    assert (primed.failures, primed.first_failure) == (4, -1000.0)
    await finish(live)
