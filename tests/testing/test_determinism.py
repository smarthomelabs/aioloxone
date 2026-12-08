"""Determinism under a seed (``docs/spec/testing.md`` §1.4).

Every salt, key pair, token and key the fake mints comes from the injectable
seed, so two runs with one seed (and the fixed clock) produce byte-identical
frames — asserted against the raw websocket bytes, not decoded values. The
async construction paths mint the key pair on a worker thread, never on the
caller's event loop, and one instance never holds two pairs (L.7b review
item 1, L.7c review item 2).
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Awaitable, Callable

import aiohttp
import pytest
from aiohttp import web
from cryptography.hazmat.primitives.asymmetric import rsa

from aioloxone.protocol import commands
from aioloxone.testing import FakeMiniserver, FakeMiniserverConfig
from aioloxone.testing.server import _build_rsa_key, _rsa_key, _SeededStream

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
        await client.encrypted(commands.getvisusalt("loxone"))
        await client.close()
        # The key-exchange reply echoes the client's RSA blob, which PKCS#1 v1.5
        # randomises on the client side; everything the fake minted follows it.
        return client.frames[exchange_frames:], fake
    finally:
        await fake.stop()


async def test_one_seed_gives_byte_identical_frames(miniserver_client_session: aiohttp.ClientSession) -> None:
    first, fake_one = await _session_frames(miniserver_client_session, 7)
    second, fake_two = await _session_frames(miniserver_client_session, 7)
    assert first == second
    assert fake_one.public_key_pem == fake_two.public_key_pem
    assert fake_one.issued_tokens == fake_two.issued_tokens


async def test_another_seed_mints_other_values(miniserver_client_session: aiohttp.ClientSession) -> None:
    first, fake_one = await _session_frames(miniserver_client_session, 7)
    second, fake_two = await _session_frames(miniserver_client_session, 8)
    assert first != second
    assert fake_one.public_key_pem != fake_two.public_key_pem
    assert fake_one.issued_tokens != fake_two.issued_tokens


async def test_without_a_seed_two_fakes_differ(make_fake: Callable[..., Awaitable[FakeMiniserver]]) -> None:
    one, two = await make_fake(seed=None), await make_fake(seed=None)
    assert one.public_key_pem != two.public_key_pem


def test_the_rsa_key_pair_is_generated_once_per_seed() -> None:
    """§1.4 stays a pure function of the seed, but the mint is cached (m28).

    One seed yields one key pair — so one seed pays the 50-200 ms
    generation once per cache window, not once per fake (bounded by the
    cache size, see ``_cached_rsa_key``); no seed is never cached, because
    §1.4's point is that an unseeded fake mints fresh values every time.
    """
    assert _rsa_key(_SeededStream(7)) is _rsa_key(_SeededStream(7))
    assert _rsa_key(_SeededStream(7)) is not _rsa_key(_SeededStream(8))
    assert _rsa_key(_SeededStream(None)) is not _rsa_key(_SeededStream(None))


async def test_the_constructor_never_calls_the_generator_under_a_running_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """L.7b item 1, socket-free: constructing a fake calls no key generator, period.

    Under a running event loop — the situation every async construction path
    reaches the constructor in — the spy sees no mint at all: the constructor
    path never calls the generator synchronously (or at all).
    """
    mints: list[threading.Thread] = []
    real_build = _build_rsa_key

    def spy(stream: _SeededStream) -> rsa.RSAPrivateKey:
        mints.append(threading.current_thread())
        return real_build(stream)

    monkeypatch.setattr("aioloxone.testing.server._build_rsa_key", spy)
    FakeMiniserver(FakeMiniserverConfig(seed=20261206))
    FakeMiniserver(FakeMiniserverConfig(seed=20261207))
    FakeMiniserver()
    assert mints == []  # three constructions, zero generator calls, no socket touched


async def test_start_mints_the_key_once_per_seed_off_the_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cold mint costs tens of milliseconds of CPU — the loop thread never pays it.

    The spy records the thread that minted. ``start()`` mints on a worker
    thread, exactly once per cold seed; the second same-seed fake proves the
    per-seed cache still holds on this path (§1.4).
    """
    mints: list[threading.Thread] = []
    real_build = _build_rsa_key

    def spy(stream: _SeededStream) -> rsa.RSAPrivateKey:
        mints.append(threading.current_thread())
        return real_build(stream)

    monkeypatch.setattr("aioloxone.testing.server._build_rsa_key", spy)
    loop_thread = threading.current_thread()
    seed = 20261206
    fake = FakeMiniserver(FakeMiniserverConfig(seed=seed))
    await fake.start()
    other = FakeMiniserver(FakeMiniserverConfig(seed=seed))
    await other.start()
    try:
        assert len(mints) == 1  # one mint per seed: the second start hit the cache
        assert mints[0] is not loop_thread  # and it ran off the event loop
        assert other.public_key_pem == fake.public_key_pem
    finally:
        await fake.stop()
        await other.stop()


async def test_an_unseeded_start_still_mints_a_fresh_pair_off_the_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No seed: fresh key pairs per fake, minted off the loop like any other."""
    mints: list[threading.Thread] = []
    real_build = _build_rsa_key

    def spy(stream: _SeededStream) -> rsa.RSAPrivateKey:
        mints.append(threading.current_thread())
        return real_build(stream)

    monkeypatch.setattr("aioloxone.testing.server._build_rsa_key", spy)
    loop_thread = threading.current_thread()
    fake = FakeMiniserver()
    await fake.start()
    other = FakeMiniserver()
    await other.start()
    try:
        assert len(mints) == 2  # never cached: the whole point of no seed
        assert all(thread is not loop_thread for thread in mints)
        assert other.public_key_pem != fake.public_key_pem
    finally:
        await fake.stop()
        await other.stop()


async def test_a_key_read_before_start_mints_once_and_start_keeps_the_pair() -> None:
    """Synchronous kit may read the key of a never-started fake: that mints it once.

    The fallback is the only place a key is minted on the calling thread, and
    ``start()`` must then keep that pair rather than mint a second one — one
    instance, one pair (§1.4).
    """
    fake = FakeMiniserver(FakeMiniserverConfig(seed=20261208))
    pem_before_start = fake.public_key_pem
    await fake.start()
    try:
        assert fake.public_key_pem == pem_before_start
    finally:
        await fake.stop()


async def test_a_key_read_overlapping_start_gets_the_pair_start_installs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """L.7c item 2, socket-free: a key read during a cold start waits, it mints nothing.

    The worker is held inside the mint (the gate stands in for the tens of
    milliseconds of prime search) while a synchronous read asks for the key.
    One unseeded instance must end with one pair, minted once and off the
    loop: the L.7b ``start`` awaited the worker with ``_key_pair`` unset, so
    this read minted a second pair on the event loop and the worker result
    then replaced it.
    """
    mints: list[threading.Thread] = []
    minting = threading.Event()
    release = threading.Event()
    real_build = _build_rsa_key

    def spy(stream: _SeededStream) -> rsa.RSAPrivateKey:
        mints.append(threading.current_thread())
        minting.set()
        release.wait(timeout=30)
        return real_build(stream)

    monkeypatch.setattr("aioloxone.testing.server._build_rsa_key", spy)
    loop_thread = threading.current_thread()
    fake = FakeMiniserver()  # unseeded: a second mint could change the key
    start = asyncio.create_task(fake.start())
    await asyncio.to_thread(minting.wait, 30.0)
    threading.Timer(0.05, release.set).start()
    pem_during_start = fake.public_key_pem  # waits on the key lock for the worker's pair
    await start
    try:
        assert len(mints) == 1  # the read waited for the pair the worker minted
        assert mints[0] is not loop_thread  # nothing minted on the event loop
        assert fake.public_key_pem == pem_during_start  # and start keeps that pair
    finally:
        await fake.stop()


async def test_an_app_served_without_start_prepares_the_key_off_the_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """L.7c item 2, socket-free: an app served through an AppRunner prepares the key during setup.

    ``runner.setup()`` runs the app's startup hooks; the pair must be minted
    there, on a worker thread, so the first ``getpublickey`` handler never
    pays the mint on the loop — which is what the L.7b direct-``build_app``
    path did.
    """
    mints: list[threading.Thread] = []
    real_build = _build_rsa_key

    def spy(stream: _SeededStream) -> rsa.RSAPrivateKey:
        mints.append(threading.current_thread())
        return real_build(stream)

    monkeypatch.setattr("aioloxone.testing.server._build_rsa_key", spy)
    loop_thread = threading.current_thread()
    fake = FakeMiniserver()
    runner = web.AppRunner(fake.build_app(), handle_signals=False, access_log=None)
    await runner.setup()
    try:
        assert len(mints) == 1  # prepared during setup, not by the first handler
        assert mints[0] is not loop_thread
        assert fake.public_key_pem  # the first key read takes nothing
        assert len(mints) == 1
    finally:
        await runner.cleanup()
