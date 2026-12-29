"""Token persistence across a supervised session (transport §8, auth §4.6-§4.8).

The transport never stores a token: every issued or refreshed token leaves the
session exactly once as ``TokenChanged``; a reconnect reuses the session's token
through ``authwithtoken`` (never a pre-auth ``checktoken``); ``close()`` never
kills it and only ``kill_token()`` does; a refresh that failed for connection
reasons keeps it.
"""

from __future__ import annotations

from typing import Any

import aiohttp
import pytest

from aioloxone.contract import ConnectionState, TokenChanged
from aioloxone.errors import LoxoneTokenError
from aioloxone.testing import FakeMiniserver, Fault, LlCode401
from aioloxone.transport import MiniserverClient

from .conftest import FACTOR, USER, ManualClock, eventually, finish, make_client, start_live

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")


def _tokens(events: list[Any]) -> list[TokenChanged]:
    return [event for event in events if isinstance(event, TokenChanged)]


async def test_a_refresh_during_a_long_session_emits_token_changed_and_the_reconnect_uses_it(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(fake, http, clients)
    first = live.client.token
    assert first is not None
    await live.clock.jump_wall(14 * 24 * 3600.0)  # past the computed refresh point (auth §4.6)
    await eventually(lambda: len(_tokens(live.events)) == 1)
    (changed,) = _tokens(live.events)
    assert changed.token.token != first.token
    assert changed.token.client_uuid == live.client.client_uuid  # persist it with the token (CG-G10-10)
    assert live.client.token == changed.token
    # The old token is dead on the device: a reconnect that presented it would be
    # refused twice and fall back to the password. It presents the refreshed one.
    fake.revoke_token(first.token)  # testing §5.5 (K4)
    await live.end_pass_with(Fault.CLOSE_1011)
    mark = live.mark()
    await live.back_off(1 * FACTOR)
    await live.connected()
    routes = live.routes_since(mark)
    assert routes[:3] == ["jdev/sys/keyexchange", "jdev/sys/getkey", "authwithtoken"]
    assert routes.count("authwithtoken") == 1
    assert "jdev/sys/getjwt" not in routes
    assert "jdev/sys/checktoken" not in routes  # never before authentication (auth §4.4)
    assert len(_tokens(live.events)) == 1  # the unchanged token is not re-announced
    await finish(live)


async def test_close_never_kills_the_token_and_kill_token_does(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)
    await live.back_off(1 * FACTOR)
    await live.connected()
    await finish(live)  # close() during a supervised session
    routes = [sent.route for sent in fake.sent]
    assert "jdev/sys/killtoken" not in routes
    assert not fake.revoked_tokens
    assert not [event for event in live.events if isinstance(event, TokenChanged)]  # never on close

    removed = make_client(fake, http, clock=ManualClock())
    clients.append(removed)
    await removed.connect()
    issued = removed.token
    assert issued is not None
    await removed.kill_token()  # the entry-removal path, before close()
    assert "jdev/sys/killtoken" in [sent.route for sent in fake.sent]
    assert issued.token in fake.revoked_tokens
    assert removed.token is None


async def test_a_refresh_lost_to_a_close_keeps_the_token(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Auth §4.6/§8.3: a refresh that failed for connection reasons never drops or kills the token."""
    live = await start_live(fake, http, clients)
    token = live.client.token
    fake.inject(Fault.CLOSE_1011)  # the refresh's own getkey is the next command: the socket closes
    await live.clock.jump_wall(14 * 24 * 3600.0)
    await eventually(lambda: live.client.state is ConnectionState.RECONNECTING)
    assert live.client.token == token
    mark = live.mark()
    await live.back_off(1 * FACTOR)
    await live.connected()
    routes = live.routes_since(mark)
    assert "authwithtoken" in routes
    assert "jdev/sys/getjwt" not in routes
    assert "jdev/sys/killtoken" not in [sent.route for sent in fake.sent]
    assert not [item for item in live.seen if item[0] == "auth_required"]
    await finish(live)


async def test_the_constructor_token_is_adopted_once(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A token the machine dropped as dead is never re-adopted from the constructor on a later pass."""
    seed = make_client(fake, http)
    clients.append(seed)
    await seed.connect()
    persisted = seed.token
    assert persisted is not None
    await seed.close()

    live = await start_live(fake, http, clients, token=persisted)
    await live.end_pass_with(Fault.CLOSE_1011)
    fake.inject(Fault.LL_CODE_477, route="authwithtoken")  # the token is dead now ...
    fake.config.ll_code_401 = LlCode401(count=1)  # ... and the booting device refuses the password once
    await live.back_off(1 * FACTOR)  # this pass drops the token, then its login is refused
    await eventually(lambda: live.sleeping(2 * FACTOR))
    mark = live.mark()
    await live.clock.advance(2 * FACTOR)
    await live.connected()
    routes = live.routes_since(mark)
    assert "authwithtoken" not in routes  # not the dead constructor token again
    assert routes[:3] == ["jdev/sys/keyexchange", "jdev/sys/getkey2", "jdev/sys/getjwt"]
    assert "jdev/sys/killtoken" not in [sent.route for sent in fake.sent]  # dropped, never killed
    assert _tokens(live.events)[-1].token == live.client.token
    await finish(live)


@pytest.mark.parametrize("refused", [False, True])
async def test_token_only_revocation_uses_only_the_stored_login(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], *, refused: bool
) -> None:
    """[P] Validate the fake's revocation state and the complete route history (§8.2)."""
    original = make_client(fake, http)
    clients.append(original)
    await original.connect()
    stored = original.token
    assert stored is not None
    await original.close()
    mark = len(fake.sent)
    if refused:
        fake.inject(Fault.LL_CODE_477, route="authwithtoken")
    cleanup = MiniserverClient.token_only(http, fake.url, user=USER, token=stored, expected_serial=fake.config.serial)
    clients.append(cleanup)
    if refused:
        with pytest.raises(LoxoneTokenError) as caught:
            await cleanup.connect()
        assert caught.value.reason == "token-invalid"
        assert cleanup.token is None
    else:
        await cleanup.connect()
        await cleanup.kill_token()
    await cleanup.close()
    routes = [sent.route for sent in fake.sent[mark:]]
    assert "authwithtoken" in routes
    assert "jdev/sys/getkey2" not in routes
    assert "jdev/sys/getjwt" not in routes
    assert ("jdev/sys/killtoken" in routes) is not refused
    assert (stored.token in fake.revoked_tokens) is not refused
