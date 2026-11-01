"""Shared fixtures for the fake-Miniserver self-tests.

The rule for this directory (``.agents/skills/aioloxone-lib/reference/testing.md``
rule 2): never mock ``aiohttp``, never patch the fake.  Everything here is a
*raw* client — an ``aiohttp`` session plus the ``aioloxone.protocol``
primitives — so the fake is tested against the same stack the real transport
(A.6/A.7) will use.  The client-side plumbing lives in :mod:`harness`; the
``fake_miniserver`` fixtures themselves come from the shipped pytest plugin
(:mod:`aioloxone.testing.pytest_plugin`), which this suite uses as any consumer
would.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import aiohttp
import pytest

if TYPE_CHECKING:
    from aioloxone.testing import FakeMiniserver

from .harness import Driver, DriverFactory

__all__ = ["client_session", "connected_driver", "driver", "driver_factory"]


@pytest.fixture
async def client_session() -> AsyncIterator[aiohttp.ClientSession]:
    """A caller-owned ``ClientSession`` (the library never creates one)."""
    async with aiohttp.ClientSession() as client:
        yield client


@pytest.fixture
async def driver(
    fake_miniserver: FakeMiniserver,
    client_session: aiohttp.ClientSession,
) -> AsyncIterator[Driver]:
    """A raw client connected to the fake, closed after the test."""
    client = await Driver.connect(fake_miniserver, client_session)
    try:
        yield client
    finally:
        await client.close()


@pytest.fixture
async def driver_factory(client_session: aiohttp.ClientSession) -> AsyncIterator[DriverFactory]:
    """Extra raw clients on the shared session, all closed after the test.

    Use it when a test needs a second socket (token reuse) or different
    credentials; the ``driver`` fixture is the single default client.
    """
    factory = DriverFactory(client_session)
    try:
        yield factory
    finally:
        await factory.aclose()


@pytest.fixture
async def connected_driver(
    fake_miniserver: FakeMiniserver,
    client_session: aiohttp.ClientSession,
) -> AsyncIterator[Driver]:
    """Like :func:`driver`, but already past keyexchange and password login."""
    client = await Driver.connect(fake_miniserver, client_session)
    await client.authenticate(datetime.now(UTC), http=client_session)
    try:
        yield client
    finally:
        await client.close()
