"""The ``pytest`` plugin that hands tests a running fake Miniserver.

Installed through the ``pytest11`` entry point in ``pyproject.toml``, so
``pip install aioloxone`` is all the Home Assistant integration needs for the
``fake_miniserver`` fixtures — no import path to remember, no dev extra.

This module is the only place in :mod:`aioloxone.testing` that imports
``pytest``; the package itself stays free of test dependencies at import time
(see its ``__init__``).  Everything here is function-scoped and loopback-only:
the fake is started on an ephemeral 127.0.0.1 port inside the running event
loop and stopped in the fixture's teardown, which also closes the sockets,
connections and tasks it opened.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import aiohttp
import pytest

from .harness import MiniserverHarness, run_harness
from .server import FakeMiniserver, FakeMiniserverConfig, FakeMiniserverFactory

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

__all__ = [
    "FakeMiniserverFactory",
    "client_session",
    "fake_miniserver",
    "fake_miniserver_config",
    "fake_miniserver_factory",
    "miniserver_harness",
]


@pytest.fixture
def fake_miniserver_config() -> FakeMiniserverConfig:
    """Return the config ``fake_miniserver`` starts with.

    Override it in a test module to steer one test::

        @pytest.fixture
        def fake_miniserver_config() -> FakeMiniserverConfig:
            return FakeMiniserverConfig(seed=7, visu_code="1234")
    """
    return FakeMiniserverConfig()


@pytest.fixture
async def fake_miniserver_factory() -> AsyncIterator[FakeMiniserverFactory]:
    """Return a factory for extra fakes; every one is stopped on teardown.

    ``fake = await fake_miniserver_factory(config)`` (or ``corpus=…``) when a
    test needs a second device, and ``await fake_miniserver_factory.stop(fake)``
    to take one down mid-test.
    """
    factory = FakeMiniserverFactory()
    try:
        yield factory
    finally:
        await factory.aclose()


@pytest.fixture
async def fake_miniserver(request: pytest.FixtureRequest) -> AsyncIterator[FakeMiniserver]:
    """Serve a running :class:`~aioloxone.testing.FakeMiniserver` on ``127.0.0.1``.

    The fake serves the ``fake_miniserver_config`` fixture's structure and
    states (synthetic by default), is started inside the test's event loop and
    fully stopped afterwards.  Reach it through ``fake.url`` (HTTP) or
    ``fake.ws_url`` (websocket).
    """
    config: FakeMiniserverConfig = request.getfixturevalue("fake_miniserver_config")
    fake = FakeMiniserver(config)
    await fake.start()
    try:
        yield fake
    finally:
        await fake.stop()


@pytest.fixture
async def client_session() -> AsyncIterator[aiohttp.ClientSession]:
    """Open the test's ``aiohttp.ClientSession`` and close it after the harness (testing §8.6).

    The one place in ``src/`` that creates a session: a fixture has no caller
    to borrow one from. Overridable — a consumer that defines its own
    ``client_session`` fixture hands the harness its own session, and owns it.
    """
    async with aiohttp.ClientSession() as session:
        yield session


@pytest.fixture
async def miniserver_harness(
    request: pytest.FixtureRequest, client_session: aiohttp.ClientSession
) -> AsyncIterator[MiniserverHarness]:
    """Yield a :class:`~aioloxone.testing.MiniserverHarness`, already set up and torn down (testing §8.4).

    The device is built from the ``fake_miniserver_config`` fixture; the client
    has run ``connect()`` and ``start_updates()`` on the ``client_session``
    fixture's session, which this fixture never opens or closes (§8.6). Extend
    it by requesting it under your own fixture name — redefining this name in a
    ``conftest.py`` replaces the kit's teardown (testing §8.4, "Extending the
    fixture without shadowing it").
    """
    config: FakeMiniserverConfig = request.getfixturevalue("fake_miniserver_config")
    async with run_harness(client_session=client_session, config=config) as harness:
        await harness.setup()
        yield harness
