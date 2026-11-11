"""LoxLIVE discovery: the reply parser and the async probe over a fake socket.

No test sends a real broadcast: every probe runs on :class:`FakeSocket`.
Addresses are documentation addresses (RFC 5737), MACs are synthetic.
"""

from __future__ import annotations

import socket
from collections import deque

import pytest

from aioloxone import discovery
from aioloxone.discovery import (
    BROADCAST_ADDRESS,
    DISCOVERY_PORT,
    PROBE,
    REPLY_PORT,
    DiscoveredMiniserver,
    discover,
    parse_discovery_response,
)

SYNTHETIC_MAC = "504F94000001"


class FakeSocket:
    """A datagram socket that records the probe and replays queued datagrams."""

    def __init__(self, replies: list[bytes] | None = None, *, fail_on: str | None = None) -> None:
        self.replies: deque[bytes] = deque(replies or [])
        self.fail_on = fail_on
        self.options: list[tuple[int, int, int]] = []
        self.bound: tuple[str, int] | None = None
        self.sent: list[tuple[bytes, tuple[str, int]]] = []
        self.timeouts: list[float | None] = []
        self.closed = False

    def _maybe_fail(self, name: str) -> None:
        if self.fail_on == name:
            raise OSError(name)

    def setsockopt(self, level: int, optname: int, value: int, /) -> None:
        self._maybe_fail("setsockopt")
        self.options.append((level, optname, value))

    def bind(self, address: tuple[str, int], /) -> None:
        self._maybe_fail("bind")
        self.bound = address

    def sendto(self, data: bytes, address: tuple[str, int], /) -> int:
        self._maybe_fail("sendto")
        self.sent.append((data, address))
        return len(data)

    def settimeout(self, value: float | None, /) -> None:
        self.timeouts.append(value)

    def recvfrom(self, bufsize: int, /) -> tuple[bytes, tuple[str, int]]:
        if not self.replies:
            raise TimeoutError
        return self.replies.popleft()[:bufsize], ("192.0.2.10", DISCOVERY_PORT)

    def close(self) -> None:
        self.closed = True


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


async def test_discover_sends_one_zero_byte_to_the_broadcast_port_and_parses_the_reply() -> None:
    fake = FakeSocket([b"LoxLIVE: Synthetic 192.0.2.10:80 (Mac 504F94000001)"])

    found = await discover(1.0, socket_factory=lambda: fake)

    assert found == DiscoveredMiniserver("192.0.2.10", 80, SYNTHETIC_MAC)
    assert fake.sent == [(PROBE, (BROADCAST_ADDRESS, DISCOVERY_PORT))]
    assert PROBE == b"\x00"
    assert fake.bound == ("", REPLY_PORT)
    assert (socket.SOL_SOCKET, socket.SO_BROADCAST, 1) in fake.options
    assert fake.closed


async def test_discover_skips_foreign_datagrams_until_a_reply_parses() -> None:
    fake = FakeSocket([b"noise", b"LoxLIVE: no address here", b"LoxLIVE: S 192.0.2.10:80"])

    found = await discover(1.0, socket_factory=lambda: fake)

    assert found == DiscoveredMiniserver("192.0.2.10", 80, None)
    assert len(fake.timeouts) == 3
    assert all(value is not None and 0 < value <= 1.0 for value in fake.timeouts)


async def test_discover_returns_none_when_nothing_answers() -> None:
    fake = FakeSocket([])

    assert await discover(0.5, socket_factory=lambda: fake) is None
    assert fake.closed


async def test_discover_stops_at_the_deadline_even_while_noise_keeps_arriving() -> None:
    ticks = iter([0.0, 0.1, 0.6, 0.7])
    fake = FakeSocket([b"noise", b"noise", b"LoxLIVE: S 192.0.2.10:80"])

    found = await discover(0.5, socket_factory=lambda: fake, monotonic=lambda: next(ticks))

    assert found is None
    assert len(fake.timeouts) == 1  # one receive inside the window, then the deadline passed


@pytest.mark.parametrize("step", ["setsockopt", "bind", "sendto"])
async def test_discover_is_silent_when_the_network_refuses_the_probe(step: str) -> None:
    fake = FakeSocket([b"LoxLIVE: S 192.0.2.10:80"], fail_on=step)

    assert await discover(0.5, socket_factory=lambda: fake) is None
    assert fake.closed


async def test_discover_is_silent_when_no_socket_can_be_opened() -> None:
    def refuse() -> FakeSocket:
        raise OSError

    assert await discover(0.5, socket_factory=refuse) is None


async def test_discover_runs_the_blocking_probe_in_a_worker_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    async def fake_to_thread(func, /, *args):  # type: ignore[no-untyped-def]
        calls.append(func.__name__)
        return func(*args)

    monkeypatch.setattr("aioloxone.discovery.asyncio.to_thread", fake_to_thread)
    fake = FakeSocket([b"LoxLIVE: S 192.0.2.10:80"])

    assert await discover(0.5, socket_factory=lambda: fake) is not None
    assert calls == ["_probe"]


def test_the_default_socket_is_a_udp_socket() -> None:
    sock = discovery._default_socket()  # noqa: SLF001 - the one real-socket seam, opened and closed, nothing sent
    try:
        assert isinstance(sock, socket.socket)
        assert sock.type == socket.SOCK_DGRAM
    finally:
        sock.close()
