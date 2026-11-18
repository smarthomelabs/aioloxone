"""The integration harness (``docs/spec/testing.md`` §8): one fake device bound to one real client.

The integration's tests import :class:`MiniserverHarness` and :func:`run_harness`
from :mod:`aioloxone.testing` and never copy them (owner decision N2, §8.1).
This module is the one place the kit meets the client (§8.5): it imports the
fake (:mod:`aioloxone.testing.server`) and :class:`aioloxone.transport.MiniserverClient`,
and the import runs one way only — :mod:`aioloxone.testing.server` never imports
the client, so the device stays independent of the client it validates (§8.3).

The harness never creates an ``aiohttp.ClientSession``: ``client_session=`` is
the caller's, and it is never closed here (§8.4, §8.6).
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any

from aioloxone.transport import MiniserverClient

from .server import FakeMiniserver, FakeMiniserverConfig
from .structures import DEFAULT_ICON_UUID

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    import aiohttp

    from aioloxone.protocol.tables import WeatherTableEntry

    from .server import Fault, SentCommand

__all__ = ["MiniserverHarness", "run_harness"]


class MiniserverHarness:
    """One fake Miniserver bound to one contract-shaped client (testing §8.2, §8.4).

    Built by :func:`run_harness`, never directly by a consumer. ``fake`` is the
    :class:`FakeMiniserver`; ``session`` is the real
    :class:`aioloxone.transport.MiniserverClient` dialled at it with the fake's
    own synthetic credentials. The steering methods are the fake's, under the
    names §8.4 fixes; the harness adds no behaviour of its own and uses only
    the public kit API (§8.2).
    """

    def __init__(self, fake: FakeMiniserver, session: MiniserverClient) -> None:
        """Pair ``fake`` with ``session``; :func:`run_harness` owns both lifecycles."""
        self.fake = fake
        self.session = session

    async def setup(self) -> None:
        """Run the whole documented pass: ``connect()`` then ``start_updates()`` (transport §3.7)."""
        await self.session.connect()
        await self.session.start_updates()

    @property
    def sent(self) -> tuple[SentCommand, ...]:
        """Every command the device received, decrypted — a read-only view (§5.1)."""
        return self.fake.sent

    def push(self, uuid: str, value: float | str) -> None:
        """Broadcast a state; the table follows the value's type (§5.2)."""
        self.fake.push(uuid, value)

    def push_text(self, uuid: str, text: str, *, icon_uuid: str = DEFAULT_ICON_UUID) -> None:
        """Broadcast a text state with the icon its text entry carries (§5.2)."""
        self.fake.push_text(uuid, text, icon_uuid=icon_uuid)

    def push_weather(self, entry: WeatherTableEntry) -> None:
        """Broadcast one weather record on the weather table (§5.2)."""
        self.fake.push_weather(entry)

    def feed(self, uuid: str, value: float | str) -> None:
        """Set a state without broadcasting it (§5.2)."""
        self.fake.feed(uuid, value)

    def echo(self, action_uuid: str, action: str | None, state_uuid: str, value: float | str | None = None) -> None:
        """Teach the device that a write moves a state (§5.2)."""
        self.fake.echo(action_uuid, action, state_uuid, value)

    def inject(self, fault: Fault, **params: Any) -> None:
        """Arm a fault (§4.1)."""
        self.fake.inject(fault, **params)

    def clear_faults(self) -> None:
        """Disarm every fault (§4.1)."""
        self.fake.clear_faults()


@contextlib.asynccontextmanager
async def run_harness(
    *,
    client_session: aiohttp.ClientSession,
    fake: FakeMiniserver | None = None,
    config: FakeMiniserverConfig | None = None,
    **client_options: Any,
) -> AsyncIterator[MiniserverHarness]:
    """Build a device and a client on loopback, and tear both down afterwards (testing §8.4).

    ``client_session`` is the caller's ``aiohttp.ClientSession``; the harness
    never closes it (the kit mirror of ``AGENTS.md`` rule 5). ``config=`` builds
    a device from that config; ``fake=`` brings a device the caller already
    built (a running one is used as is, a stopped one is started); both together
    are refused, because a config beside a device it does not steer is the
    silently ignored config §6.1 refuses. ``client_options`` go to
    :class:`~aioloxone.transport.MiniserverClient` (a stored ``token``, a
    ``clock``, a ``structure_store`` …).

    Teardown is the harness's (§8.2): the client is closed, and every device the
    harness built or started is stopped, so no task, socket or fake outlives the
    block. The harness yields **before** :meth:`MiniserverHarness.setup`, so a
    consumer may drive the two steps itself.
    """
    if fake is not None and config is not None:
        message = "run_harness takes a fake or a config, never both (testing §8.4)"
        raise ValueError(message)
    device = fake if fake is not None else FakeMiniserver(config)
    owned = not device.running  # start only what is not running, stop only what we started
    if owned:
        await device.start()
    user = device.config.username
    account = device.config.resolved_users().get(user)
    password = account.password if account is not None else device.config.credential
    options: dict[str, Any] = {"user": user, "password": password, "ssl": False, **client_options}
    session = MiniserverClient(client_session, device.url, **options)
    try:
        yield MiniserverHarness(device, session)
    finally:
        await session.close()
        if owned:
            await device.stop()
