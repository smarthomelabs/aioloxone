"""LoxLIVE UDP discovery: find a Miniserver on the local network.

The Miniserver does not advertise itself over mDNS (R4 §2.2 [R]). What
answers is the LoxLIVE probe: a single ``0x00`` byte broadcast to UDP
``255.255.255.255:7070``, answered on UDP port 7071 with one text line of the
form ``LoxLIVE: … <ip>:<port> … (Mac <mac>) …`` (R4 §2.2 [O older captures /
R]). Whether current firmware still answers in exactly this form is the open
live check **F#20**, re-run as **LC-A.15-1**; until it lands, the reply format
is [X] and every byte of it is interpreted in one place,
:func:`parse_discovery_response`.

Discovery is best-effort by design: a network that drops broadcasts (Docker
bridge networking, Wi-Fi client isolation, a VLAN boundary) simply yields
``None`` after the timeout. It is a convenience for prefilling a setup form,
never a dependency of a connection.

The blocking socket work runs in a worker thread (:func:`asyncio.to_thread`),
so the event loop never blocks on ``recvfrom``. Nothing here logs an address:
a host address is personal data (``AGENTS.md`` rule 2).
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import socket
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol

from aioloxone.redaction import hidden_repr

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "BROADCAST_ADDRESS",
    "DISCOVERY_PORT",
    "PROBE",
    "REPLY_PORT",
    "DatagramSocket",
    "DiscoveredMiniserver",
    "discover",
    "parse_discovery_response",
]

_LOGGER: Final = logging.getLogger(__name__)

#: Where the probe goes: the limited broadcast address (R4 §2.2 [O/R]).
BROADCAST_ADDRESS: Final[str] = "255.255.255.255"
#: The UDP port the Miniserver listens on for the probe (R4 §2.2 [O/R]).
DISCOVERY_PORT: Final[int] = 7070
#: The UDP port the reply arrives on (R4 §2.2 [O/R]).
REPLY_PORT: Final[int] = 7071
#: The probe payload: one zero byte (R4 §2.2 [O/R]).
PROBE: Final[bytes] = b"\x00"
#: The default time to wait for a reply; F#20's pass line is "empty within ~2 s".
DEFAULT_TIMEOUT: Final[float] = 2.0

#: The reply's fixed prefix (R4 §2.2, F#20 doubt 1 [X]).
_PREFIX: Final[str] = "LoxLIVE:"
#: The first ``<ipv4>:<port>`` pair in the reply.
_ADDRESS: Final = re.compile(r"(?<![\d.])(?P<ip>\d{1,3}(?:\.\d{1,3}){3}):(?P<port>\d{1,5})(?!\d)")
#: The MAC after the word ``Mac``, with or without separators.
_MAC: Final = re.compile(
    r"\bMac\s*:?\s*(?P<mac>[0-9A-Fa-f]{2}(?:[:-]?[0-9A-Fa-f]{2}){5})(?![0-9A-Fa-f])",
    re.IGNORECASE,
)
_MAX_PORT: Final[int] = 65535
#: A reply line is short; anything beyond this is not a LoxLIVE reply.
_MAX_REPLY: Final[int] = 1024


@dataclass(frozen=True, slots=True)
class DiscoveredMiniserver:
    """One Miniserver that answered the LoxLIVE probe.

    Attributes:
        ip: The IPv4 address the reply names.
        port: The HTTP port the reply names (F#20 doubt 3: whether this is
            always the service port is open, [X]).
        mac: The MAC as twelve upper-case hex digits without separators — the
            spelling of ``msInfo.serialNr`` (R4 §2.2 [O]) — or ``None`` when
            the reply carries none.
    """

    ip: str
    port: int
    mac: str | None = None

    def __repr__(self) -> str:
        """Print the port only: ip and MAC address are device addresses (SR-7.5)."""
        return hidden_repr(self, ("port",))


class DatagramSocket(Protocol):
    """The part of :class:`socket.socket` the probe uses (an injection seam for tests)."""

    def setsockopt(self, level: int, optname: int, value: int, /) -> None:
        """Set a socket option."""

    def bind(self, address: tuple[str, int], /) -> None:
        """Bind the local reply port."""

    def sendto(self, data: bytes, address: tuple[str, int], /) -> int:
        """Send the probe."""

    def settimeout(self, value: float | None, /) -> None:
        """Bound the next receive."""

    def recvfrom(self, bufsize: int, /) -> tuple[bytes, tuple[str, int]]:
        """Receive one datagram."""

    def close(self) -> None:
        """Release the socket."""


def parse_discovery_response(data: bytes | str) -> DiscoveredMiniserver | None:
    """Parse one LoxLIVE reply datagram; the single place the reply format lives.

    The accepted form is a line starting with ``LoxLIVE:`` that names an
    ``<ipv4>:<port>`` pair and, optionally, ``Mac <mac>`` (R4 §2.2 [O/R];
    the exact layout is F#20 / LC-A.15-1 [X]). The first address pair wins.

    Args:
        data: The datagram as received, or already decoded.

    Returns:
        The Miniserver the reply names, or ``None`` for anything else — a
        foreign datagram, an invalid address, a port outside 1-65535. A
        malformed reply is never an exception: discovery is best-effort.
    """
    if isinstance(data, bytes):
        if len(data) > _MAX_REPLY:
            return None
        text = data.decode("utf-8", errors="replace")
    else:
        text = data
    text = text.strip("\x00 \t\r\n")
    if not text.startswith(_PREFIX):
        return None
    match = _ADDRESS.search(text, len(_PREFIX))
    if match is None:
        return None
    try:
        address = ipaddress.IPv4Address(match["ip"])
    except ValueError:
        return None
    port = int(match["port"])
    if not 0 < port <= _MAX_PORT:
        return None
    mac_match = _MAC.search(text, match.end())
    mac = re.sub(r"[:-]", "", mac_match["mac"]).upper() if mac_match is not None else None
    return DiscoveredMiniserver(ip=str(address), port=port, mac=mac)


def _default_socket() -> DatagramSocket:
    """Open the real UDP socket (never used by the test suite)."""
    return socket.socket(socket.AF_INET, socket.SOCK_DGRAM)


def _probe(
    timeout: float,
    socket_factory: Callable[[], DatagramSocket],
    monotonic: Callable[[], float],
) -> DiscoveredMiniserver | None:
    """Broadcast the probe and wait for the first parseable reply (blocking; runs in a thread)."""
    try:
        sock = socket_factory()
    except OSError:
        _LOGGER.debug("LoxLIVE discovery: no UDP socket available")
        return None
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind(("", REPLY_PORT))
        sock.sendto(PROBE, (BROADCAST_ADDRESS, DISCOVERY_PORT))
        deadline = monotonic() + timeout
        while (remaining := deadline - monotonic()) > 0:
            sock.settimeout(remaining)
            try:
                data, _sender = sock.recvfrom(_MAX_REPLY + 1)
            except TimeoutError:
                break
            found = parse_discovery_response(data)
            if found is not None:
                return found
            _LOGGER.debug("LoxLIVE discovery: ignored a datagram that is not a LoxLIVE reply")
    except OSError:
        # Port 7071 taken, broadcast not permitted, network down: best-effort.
        _LOGGER.debug("LoxLIVE discovery: the probe could not run on this network")
    finally:
        sock.close()
    return None


async def discover(
    timeout: float = DEFAULT_TIMEOUT,  # noqa: ASYNC109 - `discover(timeout)` is the API the integration's prefill calls
    *,
    socket_factory: Callable[[], DatagramSocket] | None = None,
    monotonic: Callable[[], float] = time.monotonic,
) -> DiscoveredMiniserver | None:
    """Broadcast the LoxLIVE probe and return the first Miniserver that answers.

    The socket work runs in a worker thread; the coroutine returns after the
    first parseable reply or after ``timeout`` seconds, whichever is first.

    Args:
        timeout: Seconds to wait for a reply.
        socket_factory: Builds the UDP socket; tests inject a fake so no real
            broadcast is ever sent.
        monotonic: The clock the deadline is measured on (a test seam).

    Returns:
        The first Miniserver that answered, or ``None`` when nothing parseable
        arrived in time or the probe could not run on this network.
    """
    factory = socket_factory if socket_factory is not None else _default_socket
    return await asyncio.to_thread(_probe, timeout, factory, monotonic)
