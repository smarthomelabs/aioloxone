"""LoxLIVE discovery: the reply parser and the async probe over loopback UDP.

No test sends a real broadcast: the probe is aimed at a responder endpoint
on ``127.0.0.1`` (finding L-m27 moved the probe onto
:meth:`asyncio.loop.create_datagram_endpoint`). Addresses are documentation
addresses (RFC 5737) or loopback; MACs are synthetic.
"""

from __future__ import annotations

import asyncio
import socket
from typing import Any

import pytest

from aioloxone.discovery import (
    PROBE,
    REPLY_PORT,
    DiscoveredMiniserver,
    discover,
    parse_discovery_response,
)

SYNTHETIC_MAC = "504F94000001"
LOOPBACK = "127.0.0.1"
#: The IPv4 wildcard the default reply socket must bind (finding P.11b-1).
WILDCARD = "0.0.0.0"  # noqa: S104 - the expected bind address, not a socket this test opens


class _ResponderProtocol(asyncio.DatagramProtocol):
    """Answer the probe with queued datagrams from the loopback address."""

    def __init__(self, owner: _Responder) -> None:
        self._owner = owner

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self._owner.probes.append(data)
        if not self._owner.silent:
            for reply in self._owner.replies:
                self._owner.transport.sendto(reply, addr)  # type: ignore[union-attr]


class _Responder:
    """A fake Miniserver: one loopback UDP endpoint that replays fixed answers."""

    def __init__(self, replies: list[bytes], *, silent: bool = False) -> None:
        self.replies = replies
        self.silent = silent
        self.probes: list[bytes] = []
        self.transport: asyncio.DatagramTransport | None = None

    async def start(self) -> tuple[str, int]:
        loop = asyncio.get_running_loop()
        self.transport, _protocol = await loop.create_datagram_endpoint(
            lambda: _ResponderProtocol(self), local_addr=(LOOPBACK, 0)
        )
        socket = self.transport.get_extra_info("socket")
        return LOOPBACK, socket.getsockname()[1]

    def stop(self) -> None:
        if self.transport is not None:
            self.transport.close()


async def _free_loopback_port() -> int:
    transport, _protocol = await asyncio.get_running_loop().create_datagram_endpoint(
        asyncio.DatagramProtocol, local_addr=(LOOPBACK, 0)
    )
    port: int = transport.get_extra_info("socket").getsockname()[1]
    transport.close()
    await asyncio.sleep(0)
    return port


# --------------------------------------------------------------------------- parser


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (
            b"LoxLIVE: Synthetic Miniserver 192.0.2.10:80 504F94000001 (Mac 50:4F:94:00:00:01)",
            DiscoveredMiniserver("192.0.2.10", 80, SYNTHETIC_MAC),
        ),
        (
            b"LoxLIVE:17.0.0.0 192.0.2.11:8080 (Mac 504F94000001)",
            DiscoveredMiniserver("192.0.2.11", 8080, SYNTHETIC_MAC),
        ),
        (
            "LoxLIVE: Synthetic 192.0.2.12:443 (Mac 50-4f-94-00-00-01)",
            DiscoveredMiniserver("192.0.2.12", 443, SYNTHETIC_MAC),
        ),
        (b"LoxLIVE: Synthetic 192.0.2.13:80\x00\r\n", DiscoveredMiniserver("192.0.2.13", 80, None)),
        (
            b"\x00LoxLIVE: Synthetic 192.0.2.14:80 (Mac 504F94000001)\n",
            DiscoveredMiniserver("192.0.2.14", 80, SYNTHETIC_MAC),
        ),
    ],
)
def test_parse_good_replies(reply: bytes | str, expected: DiscoveredMiniserver) -> None:
    assert parse_discovery_response(reply) == expected


@pytest.mark.parametrize(
    "reply",
    [
        b"",
        b"\x00",
        b"HELLO 192.0.2.10:80",  # not a LoxLIVE line
        b"loxlive: 192.0.2.10:80",  # the prefix is case-sensitive
        b"LoxLIVE: Synthetic Miniserver (Mac 504F94000001)",  # no address
        b"LoxLIVE: Synthetic 192.0.2.300:80",  # octet out of range
        b"LoxLIVE: Synthetic 192.0.2.10:0",  # port out of range
        b"LoxLIVE: Synthetic 192.0.2.10:70000",  # port out of range
        b"LoxLIVE: " + b"x" * 2000 + b" 192.0.2.10:80",  # far too long for a reply line
        b"\xff\xfe\xfd",  # not text at all
    ],
)
def test_parse_bad_replies(reply: bytes) -> None:
    assert parse_discovery_response(reply) is None


def test_the_first_address_pair_wins_and_the_mac_must_follow_it() -> None:
    found = parse_discovery_response("LoxLIVE: 192.0.2.20:80 192.0.2.21:81 (Mac 504F94000001)")
    assert found == DiscoveredMiniserver("192.0.2.20", 80, SYNTHETIC_MAC)


def test_a_mac_shaped_word_that_is_not_a_mac_is_ignored() -> None:
    found = parse_discovery_response("LoxLIVE: 192.0.2.20:80 (Mac 504F9400000)")
    assert found == DiscoveredMiniserver("192.0.2.20", 80, None)


# --------------------------------------------------------------------------- the probe


async def test_discover_sends_one_zero_byte_and_parses_a_self_named_reply() -> None:
    responder = _Responder([b"LoxLIVE: Synthetic 127.0.0.1:80 (Mac 504F94000001)"])
    target = await responder.start()
    try:
        found = await discover(2.0, target=target, bind=(LOOPBACK, 0))
    finally:
        responder.stop()
    assert found == DiscoveredMiniserver(LOOPBACK, 80, SYNTHETIC_MAC)
    assert responder.probes == [PROBE], "exactly the one-byte probe reaches the target"


async def test_the_default_bind_is_the_ipv4_wildcard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Omitting ``bind=`` must bind every IPv4 interface, not the loopback only.

    Finding P.11b-1: ``local_addr=("", 7071)`` resolved without an explicit
    family or passive flag, so the default probe bound a loopback address and
    a real Miniserver's reply to the host's own address never arrived. This
    omits ``bind=``, aims the probe at a local responder and checks the request
    the loop received, so a default that resolves freely fails here.
    """
    responder = _Responder([b"LoxLIVE: Synthetic 127.0.0.1:80 (Mac 504F94000001)"])
    target = await responder.start()
    loop = asyncio.get_running_loop()
    create = loop.create_datagram_endpoint
    asked: list[dict[str, Any]] = []

    def spy(*args: Any, **kwargs: Any) -> Any:
        asked.append(kwargs)
        return create(*args, **kwargs)

    monkeypatch.setattr(loop, "create_datagram_endpoint", spy)
    try:
        found = await discover(2.0, target=target)
    finally:
        responder.stop()
    assert asked == [{"local_addr": (WILDCARD, REPLY_PORT), "family": socket.AF_INET, "allow_broadcast": True}], (
        "the default reply socket is an explicit IPv4 wildcard"
    )
    assert found == DiscoveredMiniserver(LOOPBACK, 80, SYNTHETIC_MAC)


async def test_a_reply_from_a_foreign_sender_is_ignored() -> None:
    """Anyone can forge the text; only the true sender address counts (finding L-m27).

    The forged reply claims 203.0.113.7 but arrives from 127.0.0.1, so the
    claimed address does not match the sender and the search ends in None.
    """
    responder = _Responder([b"LoxLIVE: Synthetic 203.0.113.7:80 (Mac 504F94000001)"])
    target = await responder.start()
    try:
        assert await discover(0.3, target=target, bind=(LOOPBACK, 0)) is None
    finally:
        responder.stop()


async def test_noise_is_skipped_until_a_reply_parses() -> None:
    responder = _Responder([b"noise", b"LoxLIVE: no address here", b"LoxLIVE: Synthetic 127.0.0.1:80"])
    target = await responder.start()
    try:
        assert await discover(2.0, target=target, bind=(LOOPBACK, 0)) == DiscoveredMiniserver(LOOPBACK, 80)
    finally:
        responder.stop()


async def test_discover_returns_none_when_nothing_answers() -> None:
    responder = _Responder([], silent=True)
    target = await responder.start()
    try:
        assert await discover(0.3, target=target, bind=(LOOPBACK, 0)) is None
        assert responder.probes == [PROBE]
    finally:
        responder.stop()


async def test_discover_is_silent_when_the_reply_socket_cannot_be_bound() -> None:
    # A non-local bind address fails the endpoint creation; discovery stays best-effort.
    assert await discover(0.3, bind=("240.0.0.1", 0)) is None


async def test_a_cancelled_discovery_closes_its_socket_promptly() -> None:
    """Finding L-m27: the old thread probe held UDP 7071 until its recvfrom ended."""
    responder = _Responder([], silent=True)
    target = await responder.start()
    port = await _free_loopback_port()
    try:
        task = asyncio.get_running_loop().create_task(discover(30.0, target=target, bind=(LOOPBACK, port)))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        # The port is free again immediately: a fresh bind succeeds.
        transport, _protocol = await asyncio.get_running_loop().create_datagram_endpoint(
            asyncio.DatagramProtocol, local_addr=(LOOPBACK, port)
        )
        transport.close()
    finally:
        responder.stop()
