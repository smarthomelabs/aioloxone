"""The ``pytest`` plugin that hands tests a running fake Miniserver.

A consumer opts in; nothing is installed into the pytest run of everyone who
happens to have ``aioloxone`` in a virtualenv::

    # conftest.py
    pytest_plugins = ["aioloxone.testing.pytest_plugin"]

Until 0.2.0 this module was registered as a ``pytest11`` entry point, so
installing the library put the fixtures into every pytest run on the machine —
Home Assistant core's own suite included, where a kit fixture named the generic
``client_session`` can collide with the harness the host suite owns (finding
L-M19). There is no entry point any more and no ``client_session`` fixture: the
session fixture is ``miniserver_client_session``, so a host's own
``client_session`` is never shadowed. Naming the module is the whole opt-in.

The fixtures are declared with :func:`pytest_asyncio.fixture` rather than a bare
``@pytest.fixture`` over an ``async def``, so they work in pytest-asyncio's
``strict`` mode as well as in ``auto`` — the mode a consumer happens to run is
not the kit's business, and a consumer that installs nothing but ``pytest`` and
``pytest-asyncio`` gets the fixtures either way.

This module is the only place in :mod:`aioloxone.testing` that imports
``pytest``; the package itself stays free of test dependencies at import time
(see its ``__init__``).  ``pytest_asyncio`` is imported here for the same
reason: only a consumer that opted in reaches this file.  Everything here is
function-scoped and loopback-only: the fake is started on an ephemeral
127.0.0.1 port inside the running event loop and stopped in the fixture's
teardown, which also closes the sockets, connections and tasks it opened.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import aiohttp
import pytest
import pytest_asyncio

from .harness import MiniserverHarness, run_harness
from .server import FakeMiniserver, FakeMiniserverConfig, FakeMiniserverFactory

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

__all__ = [
    "FakeMiniserverFactory",
    "fake_miniserver",
    "fake_miniserver_config",
    "fake_miniserver_factory",
    "miniserver_client_session",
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


@pytest_asyncio.fixture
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


@pytest_asyncio.fixture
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


@pytest_asyncio.fixture
async def miniserver_client_session() -> AsyncIterator[aiohttp.ClientSession]:
    """Open the test's ``aiohttp.ClientSession`` and close it after the harness (testing §8.6).

    The one place in ``src/`` that creates a session: a fixture has no caller
    to borrow one from. Overridable — a consumer that defines its own
    ``miniserver_client_session`` fixture hands the harness its own session, and
    owns it. The name carries the kit's prefix on purpose: a consumer's own
    ``client_session`` (Home Assistant's, pytest-aiohttp's) is left alone.
    """
    async with aiohttp.ClientSession() as session:
        yield session


@pytest_asyncio.fixture
async def miniserver_harness(
    request: pytest.FixtureRequest, miniserver_client_session: aiohttp.ClientSession
) -> AsyncIterator[MiniserverHarness]:
    """Yield a :class:`~aioloxone.testing.MiniserverHarness`, already set up and torn down (testing §8.4).

    The device is built from the ``fake_miniserver_config`` fixture; the client
    has run ``connect()`` and ``start_updates()`` on the
    ``miniserver_client_session`` fixture's session, which this fixture never
    opens or closes (§8.6). Extend it by requesting it under your own fixture
    name — redefining this name in a ``conftest.py`` replaces the kit's teardown
    (testing §8.4, "Extending the fixture without shadowing it").
    """
    config: FakeMiniserverConfig = request.getfixturevalue("fake_miniserver_config")
    async with run_harness(client_session=miniserver_client_session, config=config) as harness:
        await harness.setup()
        yield harness
