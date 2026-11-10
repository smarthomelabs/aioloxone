"""Determinism under a seed (``docs/spec/testing.md`` §1.4).

Every salt, key pair, token and key the fake mints comes from the injectable
seed, so two runs with one seed (and the fixed clock) produce byte-identical
frames — asserted against the raw websocket bytes, not decoded values.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import aiohttp

from aioloxone.protocol import commands
from aioloxone.testing import FakeMiniserver, FakeMiniserverConfig

from .conftest import RawClient, fixed_clock


async def _session_frames(session: aiohttp.ClientSession, seed: int) -> tuple[list[bytes | str], FakeMiniserver]:
    fake = FakeMiniserver(FakeMiniserverConfig(seed=seed, clock=fixed_clock))
    await fake.start()
    try:
        client = await RawClient(session, fake, seed=11).open()
        await client.key_exchange()
        exchange_frames = len(client.frames)
        await client.login()
        await client.token_command(commands.refreshjwt)
        await client.ll(commands.loxappversion3())
        await client.file("data/LoxAPP3.json")
        await client.enable_status()
        await client.encrypted(commands.getvisusalt("fake-user"))
        await client.close()
        # The key-exchange reply echoes the client's RSA blob, which PKCS#1 v1.5
        # randomises on the client side; everything the fake minted follows it.
        return client.frames[exchange_frames:], fake
    finally:
        await fake.stop()


async def test_one_seed_gives_byte_identical_frames(client_session: aiohttp.ClientSession) -> None:
    first, fake_one = await _session_frames(client_session, 7)
    second, fake_two = await _session_frames(client_session, 7)
    assert first == second
    assert fake_one.public_key_pem == fake_two.public_key_pem
    assert fake_one.issued_tokens == fake_two.issued_tokens


async def test_another_seed_mints_other_values(client_session: aiohttp.ClientSession) -> None:
    first, fake_one = await _session_frames(client_session, 7)
    second, fake_two = await _session_frames(client_session, 8)
    assert first != second
    assert fake_one.public_key_pem != fake_two.public_key_pem
    assert fake_one.issued_tokens != fake_two.issued_tokens


async def test_without_a_seed_two_fakes_differ(make_fake: Callable[..., Awaitable[FakeMiniserver]]) -> None:
    one, two = await make_fake(seed=None), await make_fake(seed=None)
    assert one.public_key_pem != two.public_key_pem
