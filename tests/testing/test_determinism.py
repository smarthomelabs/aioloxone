"""A seeded fake produces the same bytes; an unseeded one does not.

Determinism is what makes a recorded expectation reviewable: with
``FakeMiniserverConfig(seed=n)`` the salts, challenge keys and tokens come from
a labelled stream instead of ``secrets``, so two runs of the same command
script send byte-identical frames.  Without a seed they must *not* match, or
the seed would be decorative.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

import aiohttp

from aioloxone.protocol import commands
from aioloxone.testing import FakeMiniserverConfig

from .harness import record_raw_frames

if TYPE_CHECKING:
    from aioloxone.testing import FakeMiniserverFactory


#: Plain (never encrypted) commands only: the client's own RSA padding and AES
#: session key are fresh every run, so an encrypted command could not be
#: compared byte for byte even with both sides seeded.
_SCRIPT: Final = (
    (commands.getkey2("loxone"), "text"),
    (commands.getvisusalt("loxone"), "text"),
    ("jdev/sps/home", "text"),
    (commands.loxappversion3(), "text"),
    (commands.enablebinstatusupdate(), "text"),
    (commands.keepalive(), "binary"),
)


async def test_the_same_seed_produces_the_same_frames(
    fake_miniserver_factory: FakeMiniserverFactory,
    client_session: aiohttp.ClientSession,
) -> None:
    """Two fakes, one seed, one script: identical bytes out."""
    first = await fake_miniserver_factory.create(FakeMiniserverConfig(seed=7))
    second = await fake_miniserver_factory.create(FakeMiniserverConfig(seed=7))
    sent_first = await record_raw_frames(first, client_session, _SCRIPT)
    sent_second = await record_raw_frames(second, client_session, _SCRIPT)
    assert sent_first == sent_second
    assert len(sent_first) >= 6, "the script must actually have produced frames"


async def test_a_different_seed_changes_the_challenge(
    fake_miniserver_factory: FakeMiniserverFactory,
    client_session: aiohttp.ClientSession,
) -> None:
    """Non-vacuity for the test above: the frames differ when the seed does."""
    seven = await fake_miniserver_factory.create(FakeMiniserverConfig(seed=7))
    eight = await fake_miniserver_factory.create(FakeMiniserverConfig(seed=8))
    assert await record_raw_frames(seven, client_session, _SCRIPT) != await record_raw_frames(
        eight, client_session, _SCRIPT
    )


async def test_without_a_seed_nothing_repeats(
    fake_miniserver_factory: FakeMiniserverFactory,
    client_session: aiohttp.ClientSession,
) -> None:
    """The default is a real random device: a second fake answers differently.

    This is why a test that compares recorded bytes has to name a seed.
    """
    first = await fake_miniserver_factory.create()
    second = await fake_miniserver_factory.create()
    assert await record_raw_frames(first, client_session, _SCRIPT) != await record_raw_frames(
        second, client_session, _SCRIPT
    )


async def test_a_seeded_fake_reuses_its_own_challenge_shape(
    fake_miniserver_factory: FakeMiniserverFactory,
    client_session: aiohttp.ClientSession,
) -> None:
    """The stream is per-purpose, so two commands never share a salt.

    Same seed, but ``getkey2`` and ``getvisusalt`` must not answer the same
    challenge — a client that mixed them up would then go unnoticed.
    """
    fake = await fake_miniserver_factory.create(FakeMiniserverConfig(seed=7))
    async with client_session.ws_connect(fake.ws_url) as ws:
        await ws.send_str(commands.getkey2("loxone"))
        key = await ws.receive_json()
        await ws.send_str(commands.getvisusalt("loxone"))
        visu = await ws.receive_json()
    assert key["LL"]["value"] != visu["LL"]["value"]
    assert key["LL"]["value"]["salt"] != visu["LL"]["value"]["salt"]
