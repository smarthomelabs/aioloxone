"""[P] Verify the negotiated websocket transport before authentication (§2.6)."""

from __future__ import annotations

import asyncio
import ssl
import traceback
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from aiohttp import web
from aiohttp.typedefs import Handler
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from aioloxone.errors import LoxoneConnectionError
from aioloxone.testing import FakeMiniserver
from aioloxone.transport import MiniserverClient
from aioloxone.transport.cloud import http_url, ws_url
from aioloxone.transport.websocket import WebsocketChannel

from .conftest import PASSWORD, USER, ManualClock


def _contexts(tmp_path: Path) -> tuple[ssl.SSLContext, ssl.SSLContext]:
    """Trust a fresh loopback certificate for this test alone."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .sign(key, algorithm=hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM)
    chain = tmp_path / "loopback.pem"
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    chain.write_bytes(
        pem
        + key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    try:
        server.load_cert_chain(chain)
    finally:
        chain.unlink()
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.load_verify_locations(cadata=pem.decode("ascii"))
    return server, client


async def test_a_websocket_traceback_does_not_name_the_host(
    serve: Any, http: aiohttp.ClientSession, tmp_path: Path
) -> None:
    """[P] The chained aiohttp error cannot leak the websocket host into a traceback."""
    _server, context = _contexts(tmp_path)
    plain = await serve(web.Application())
    with pytest.raises(LoxoneConnectionError) as caught:
        await WebsocketChannel.open(http, ws_url("https", plain.host, plain.port), ssl=context, clock=ManualClock())
    assert plain.host not in "".join(traceback.format_exception(caught.value))


async def test_websocket_downgrade_stops_before_key_exchange(
    serve: Any, http: aiohttp.ClientSession, clients: list[MiniserverClient], tmp_path: Path
) -> None:
    """[P] A trusted TLS bootstrap cannot redirect the websocket to a plain fake (§2.6)."""
    server, context = _contexts(tmp_path)
    fake = FakeMiniserver()
    plain = await serve(fake.build_app())

    @web.middleware
    async def redirect(request: web.Request, handler: Handler) -> web.StreamResponse:
        if request.path == "/ws/rfc6455":
            raise web.HTTPFound(location=http_url(plain, request.path))
        return await handler(request)

    app = fake.build_app()
    app.middlewares.append(redirect)
    tls = await serve(app, ssl_context=server)
    client = MiniserverClient(http, http_url(tls, ""), user=USER, password=PASSWORD, ssl=context)
    clients.append(client)
    with pytest.raises(LoxoneConnectionError) as caught:
        await client.connect()
    assert caught.value.reason == "url-choice"
    assert [sent.route for sent in fake.sent] == ["jdev/cfg/apiKey", "jdev/sys/getPublicKey"]


async def test_plain_websocket_refuses_a_tls_redirect(serve: Any, http: aiohttp.ClientSession, tmp_path: Path) -> None:
    """[P] A plain dial also requires a matching transport (§2.6)."""
    server, context = _contexts(tmp_path)
    tls = await serve(FakeMiniserver().build_app(), ssl_context=server)

    async def redirect(request: web.Request) -> web.Response:
        raise web.HTTPFound(location=http_url(tls, request.path))

    app = web.Application()
    app.router.add_get("/ws/rfc6455", redirect)
    plain = await serve(app)
    clock = ManualClock()
    secure = await WebsocketChannel.open(http, ws_url(tls.scheme, tls.host, tls.port), ssl=context, clock=clock)
    await secure.close()
    with pytest.raises(LoxoneConnectionError) as caught:
        await WebsocketChannel.open(http, ws_url(plain.scheme, plain.host, plain.port), ssl=context, clock=clock)
    assert caught.value.reason == "url-choice"


async def test_websocket_mismatch_does_not_wait_for_close_reply(
    serve: Any, http: aiohttp.ClientSession, tmp_path: Path
) -> None:
    """[P] A silent peer cannot delay the §2.6 refusal past the open timeout."""
    server, context = _contexts(tmp_path)
    received: asyncio.Future[aiohttp.WSMsgType] = asyncio.get_running_loop().create_future()
    release = asyncio.Event()

    async def silent(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(protocols=("remotecontrol",), autoclose=False)
        await ws.prepare(request)
        received.set_result((await ws.receive()).type)
        await release.wait()
        return ws

    peer = web.Application()
    peer.router.add_get("/ws/rfc6455", silent)
    plain = await serve(peer)

    async def redirect(request: web.Request) -> web.Response:
        raise web.HTTPFound(location=http_url(plain, request.path))

    app = web.Application()
    app.router.add_get("/ws/rfc6455", redirect)
    tls = await serve(app, ssl_context=server)
    try:
        async with asyncio.timeout(2):
            with pytest.raises(LoxoneConnectionError) as caught:
                await WebsocketChannel.open(
                    http, ws_url(tls.scheme, tls.host, tls.port), ssl=context, clock=ManualClock(), open_timeout=1
                )
            assert caught.value.reason == "url-choice"
            assert await received is aiohttp.WSMsgType.CLOSE
    finally:
        release.set()
