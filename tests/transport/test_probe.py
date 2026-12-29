"""The one-call API-key probe: ``aioloxone.probe`` (transport §2.1-§2.7, WP-P.8).

Finding M16: the integration's config flow built ``HttpApi`` and ``DialTarget``
by hand to read the probe. The rule is that a consumer asks the library for the
device facts; these tests pin the call against the shipped fake Miniserver and
pin every refusal it raises before a byte reaches the wire.
"""

from __future__ import annotations

import ssl
from collections.abc import AsyncIterator, Awaitable
from ipaddress import IPv4Address
from typing import Any

import aiohttp
import pytest

from aioloxone.errors import LoxoneConnectionError
from aioloxone.testing import FakeMiniserver
from aioloxone.transport import ApiKeyInfo, MiniserverClient
from aioloxone.transport.cloud import parse_url
from aioloxone.transport.session import probe

from .conftest import PASSWORD, USER, InstantClock, RequestLog, settle, spec_config


async def test_the_probe_answers_the_device_facts_with_no_session(
    fake: FakeMiniserver, http: aiohttp.ClientSession
) -> None:
    """§2.7: serial, firmware version and the trust facts, from one call."""
    address = parse_url(fake.url)
    info = await probe(http, address.host, port=address.port, ssl=False)
    assert isinstance(info, ApiKeyInfo)
    assert info.serial == fake.config.serial
    assert info.version == fake.config.firmware_version
    assert fake.config.serial not in repr(info)


async def test_the_no_choice_branch_probes_plain_and_reports_the_status(
    fake: FakeMiniserver, http: aiohttp.ClientSession
) -> None:
    """§2.3: ``ssl=None`` with no scheme asks the device instead of guessing a port."""
    address = parse_url(fake.url)
    info = await probe(http, address.host, port=address.port)
    assert info.serial == fake.config.serial
    assert info.https_status is None, "the fake serves no httpsStatus (§2.7's Gen 1 shape)"


async def test_the_inputs_own_port_is_dialled_when_no_port_is_named(
    fake: FakeMiniserver, http: aiohttp.ClientSession, request_log: RequestLog
) -> None:
    """§2.1/§2.3: with no ``port=`` the address's own port is kept, never a scheme default."""
    address = parse_url(fake.url)
    info = await probe(http, fake.url, ssl=False)
    assert info.serial == fake.config.serial
    dialled = [(url.scheme, url.port) for url in request_log.urls]
    assert dialled == [("http", address.port)], "the input's port, not the plain default"


@pytest.fixture
async def offline_http(request_log: RequestLog) -> AsyncIterator[aiohttp.ClientSession]:
    """Record the selected URL, then abort before DNS or socket I/O."""

    async def stop(_session: aiohttp.ClientSession, _context: Any, _params: aiohttp.TraceRequestStartParams) -> None:
        message = "stopped before DNS"
        raise LoxoneConnectionError(message)

    trace = aiohttp.TraceConfig()
    trace.on_request_start.extend([request_log.on_request_start, stop])
    async with aiohttp.ClientSession(trace_configs=[trace]) as session:
        yield session


@pytest.mark.parametrize("standalone", [False, True])
async def test_a_tls_choice_without_a_scheme_dials_the_https_default(
    offline_http: aiohttp.ClientSession, request_log: RequestLog, clients: list[MiniserverClient], *, standalone: bool
) -> None:
    """[P] Both entry points start with HTTPS on 443 even with an input port (§2.3)."""
    host = "device.invalid:1900"
    context = ssl.create_default_context()
    request: Awaitable[object]
    if standalone:
        request = probe(offline_http, host, ssl=context)
    else:
        client = MiniserverClient(offline_http, host, user=USER, password=PASSWORD, ssl=context)
        clients.append(client)
        request = client.connect()
    with pytest.raises(LoxoneConnectionError, match="stopped before DNS"):
        await request
    assert [(url.scheme, url.host, url.port) for url in request_log.urls] == [("https", "device.invalid", 443)]


@pytest.mark.parametrize("standalone", [False, True])
@pytest.mark.parametrize("pinned", [False, True])
async def test_tls_ip_requires_trusted_serial_before_first_request(
    offline_http: aiohttp.ClientSession,
    request_log: RequestLog,
    clients: list[MiniserverClient],
    *,
    standalone: bool,
    pinned: bool,
) -> None:
    """[P] A TLS probe at an IP needs its certificate hostname before the GET (§2.6)."""
    host = f"https://{IPv4Address(0)}:8443"
    serial = spec_config().serial if pinned else None
    request: Awaitable[object]
    if standalone:
        request = probe(offline_http, host, expected_serial=serial)
    else:
        client = MiniserverClient(offline_http, host, user=USER, password=PASSWORD, expected_serial=serial)
        clients.append(client)
        request = client.connect()
    with pytest.raises(LoxoneConnectionError) as caught:
        await request
    if pinned:
        assert [(url.scheme, url.host, url.port) for url in request_log.urls] == [
            ("https", f"0-0-0-0.{serial}.dyndns.loxonecloud.com".lower(), 8443)
        ]
    else:
        assert caught.value.reason == "tls-target-no-serial"
        assert request_log.urls == []


async def test_direct_and_remote_serial_choices_are_exclusive(
    offline_http: aiohttp.ClientSession, request_log: RequestLog, clients: list[MiniserverClient]
) -> None:
    client = MiniserverClient(
        offline_http, "", user=USER, password=PASSWORD, expected_serial="direct", remote_serial="remote"
    )
    clients.append(client)
    with pytest.raises(LoxoneConnectionError) as caught:
        await client.connect()
    assert caught.value.reason == "url-choice"
    assert request_log.urls == []


@pytest.mark.parametrize("standalone", [False, True])
async def test_serial_mismatch_stops_after_the_probe(
    fake: FakeMiniserver,
    http: aiohttp.ClientSession,
    request_log: RequestLog,
    clients: list[MiniserverClient],
    *,
    standalone: bool,
) -> None:
    request: Awaitable[object]
    if standalone:
        request = probe(http, fake.url, expected_serial="different")
    else:
        client = MiniserverClient(http, fake.url, user=USER, password=PASSWORD, expected_serial="different")
        clients.append(client)
        request = client.connect()
    with pytest.raises(LoxoneConnectionError) as caught:
        await request
    assert caught.value.reason == "serial-mismatch"
    assert request_log.paths == ["/jdev/cfg/apiKey"]


@pytest.mark.parametrize("port", [0, -1, 65536])
async def test_an_unusable_port_is_a_configuration_refusal_before_any_traffic(
    port: int, http: aiohttp.ClientSession, request_log: RequestLog
) -> None:
    """§2.1/§3.6 row 13: a port outside 1-65535 is a configuration refusal."""
    with pytest.raises(LoxoneConnectionError) as refused:
        await probe(http, "127.0.0.1", port=port, ssl=False)
    assert refused.value.reason == "url-host"
    assert request_log.paths == [], "nothing may reach the wire"


async def test_a_tls_scheme_with_a_plain_choice_is_refused_before_any_traffic(
    http: aiohttp.ClientSession, request_log: RequestLog
) -> None:
    """§2.3: the contradiction is refused before the probe, never dialled."""
    with pytest.raises(LoxoneConnectionError) as refused:
        await probe(http, "https://miniserver.invalid", ssl=False)
    assert refused.value.reason == "url-choice"
    assert request_log.paths == []


async def test_an_empty_host_is_refused_as_a_configuration_error(http: aiohttp.ClientSession) -> None:
    """§2.1: no usable host is ``url-host``, and no request is attempted."""
    with pytest.raises(LoxoneConnectionError) as refused:
        await probe(http, "  ", ssl=False)
    assert refused.value.reason == "url-host"


async def test_an_unreachable_device_is_a_connection_error_not_a_crash(
    http: aiohttp.ClientSession, unused_tcp_port: int
) -> None:
    """§3.6 row 9: a refused connection is the transport failure, retried then raised."""
    clock = InstantClock()
    with pytest.raises(LoxoneConnectionError):
        await probe(http, "127.0.0.1", port=unused_tcp_port, ssl=False, sleep=clock.sleep)
    assert clock.sleeps, "the §3.3 budget backs off between tries"
    await settle()


async def test_the_probe_sends_only_the_probe(
    fake: FakeMiniserver, http: aiohttp.ClientSession, request_log: RequestLog
) -> None:
    """The call is the probe: no public key, no socket, no login (§2.7, §3.1)."""
    address = parse_url(fake.url)
    await probe(http, address.host, port=address.port, ssl=False)
    assert request_log.paths == ["/jdev/cfg/apiKey"]
