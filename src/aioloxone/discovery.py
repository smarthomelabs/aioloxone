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

Discovery runs on the caller's event loop through
:meth:`asyncio.loop.create_datagram_endpoint`, so it never blocks the loop and
a cancelled search closes its socket promptly. Nothing here logs an address:
a host address is personal data (``AGENTS.md`` rule 2).
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import socket
from dataclasses import dataclass
from typing import Final

from aioloxone.redaction import hidden_repr

__all__ = [
    "BROADCAST_ADDRESS",
    "DISCOVERY_PORT",
    "PROBE",
    "REPLY_PORT",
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


class _Collector(asyncio.DatagramProtocol):
    """Hand every received datagram, with its true sender address, to the queue."""

    def __init__(self, sink: asyncio.Queue[tuple[bytes, tuple[str, int]]]) -> None:
        self._sink = sink

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self._sink.put_nowait((data, addr))

    def error_received(self, exc: Exception) -> None:
        _LOGGER.debug("LoxLIVE discovery: UDP error %s", type(exc).__name__)


async def discover(
    timeout: float = DEFAULT_TIMEOUT,  # noqa: ASYNC109 - `discover(timeout)` is the API the integration's prefill calls
    *,
    target: tuple[str, int] = (BROADCAST_ADDRESS, DISCOVERY_PORT),
    bind: tuple[str, int] = ("0.0.0.0", REPLY_PORT),  # noqa: S104 - the reply arrives on every IPv4 interface
) -> DiscoveredMiniserver | None:
    """Broadcast the LoxLIVE probe and return the first Miniserver that answers.

    The probe runs on the running event loop through
    :meth:`asyncio.loop.create_datagram_endpoint` (finding L-m27): it never
    blocks the loop, a cancellation closes the socket promptly instead of
    holding UDP ``7071`` until the worker thread finishes its ``recvfrom``,
    and the accepted reply is checked against its true sender address — anyone
    on the network can forge the *text* of a LoxLIVE reply, so the library
    accepts only a reply that claims the very address it arrived from. This is
    a library security policy, not a claim about firmware.

    The reply socket is created with an explicit IPv4 wildcard address and
    :data:`socket.AF_INET` (finding P.11b-1): a blank host lets the resolver
    choose, and it answers a loopback address — or ``::1`` first — so the
    default probe would never hear a Miniserver's reply to the host's own
    address. The probe itself is IPv4 only (R4 §2.2), so a search that has to
    hear every interface says so.

    Args:
        timeout: Seconds to wait for a reply.
        target: Where the probe goes; tests aim it at loopback so no real
            broadcast is ever sent.
        bind: The local reply socket to bind; the default is every IPv4
            interface on :data:`REPLY_PORT`.

    Returns:
        The first Miniserver that answered from the address it claims, or
        ``None`` when nothing acceptable arrived in time or the probe could
        not run on this network (port taken, no permission, network down —
        discovery stays best-effort).
    """
    loop = asyncio.get_running_loop()
    arrivals: asyncio.Queue[tuple[bytes, tuple[str, int]]] = asyncio.Queue()
    try:
        transport, _protocol = await loop.create_datagram_endpoint(
            lambda: _Collector(arrivals),
            local_addr=bind,
            family=socket.AF_INET,
            allow_broadcast=True,
        )
    except OSError:
        _LOGGER.debug("LoxLIVE discovery: the probe could not run on this network")
        return None
    try:
        transport.sendto(PROBE, target)
        deadline = loop.time() + timeout
        while (remaining := deadline - loop.time()) > 0:
            try:
                data, sender = await asyncio.wait_for(arrivals.get(), remaining)
            except TimeoutError:
                break
            found = parse_discovery_response(data)
            # A reply only counts when it claims the address it arrived from.
            if found is not None and found.ip == sender[0]:
                return found
            _LOGGER.debug("LoxLIVE discovery: ignored a datagram that is not a self-named reply from its sender")
    except OSError:
        # The socket died under us (e.g. ICMP-driven connect errors): best-effort.
        _LOGGER.debug("LoxLIVE discovery: the probe could not finish on this network")
    finally:
        transport.close()
    return None
