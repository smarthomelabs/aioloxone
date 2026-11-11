"""The web view: loopback only, foreign Host headers refused, no NFC value in the JSON."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime

import aiohttp
import pytest
from aiohttp.test_utils import TestClient, TestServer

from aioloxone.cli import web
from aioloxone.contract import StateValue
from aioloxone.redaction import REDACTION_MARKER
from aioloxone.structure import Structure

from .conftest import NFC_CODE, NFC_TAG, house_states, nfc_state


@pytest.mark.parametrize(
    ("host", "allowed"),
    [
        ("localhost:8099", True),
        ("127.0.0.1:8099", True),
        ("[::1]:8099", True),
        ("LOCALHOST", True),
        ("localhost", True),
        ("[::1]", True),
        ("localhost:8100", False),  # another port
        ("localhost:abc", False),
        ("evil.example", False),
        ("evil.example:8099", False),
        ("127.0.0.1.evil.example:8099", False),
        ("", False),
        (None, False),
    ],
)
def test_host_allowed(host: str | None, *, allowed: bool) -> None:
    assert web.host_allowed(host, 8099) is allowed


@pytest.fixture
def view(structure: Structure) -> web.LiveView:
    return web.LiveView(structure, values={uuid.lower(): value for uuid, value in house_states().items()})


@pytest.fixture
async def client(view: web.LiveView) -> AsyncIterator[TestClient[aiohttp.web.Request, aiohttp.web.Application]]:
    server = TestServer(web.create_app(view), host="127.0.0.1")
    async with TestClient(server) as test_client:
        yield test_client


async def test_a_foreign_host_header_is_refused(
    client: TestClient[aiohttp.web.Request, aiohttp.web.Application],
) -> None:
    for path in ("/", "/app.js", "/api/tree"):
        response = await client.get(path, headers={"Host": "evil.example"})
        assert response.status == 400
        assert NFC_CODE not in await response.text()


async def test_the_own_loopback_host_is_served_with_security_headers(
    client: TestClient[aiohttp.web.Request, aiohttp.web.Application],
) -> None:
    port = client.server.port
    for host in (f"localhost:{port}", f"127.0.0.1:{port}"):
        response = await client.get("/", headers={"Host": host})
        assert response.status == 200
        assert response.headers["Content-Security-Policy"] == "default-src 'self'"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
    script = await client.get("/app.js", headers={"Host": f"localhost:{port}"})
    assert script.status == 200
    assert "fetch('/api/tree')" in await script.text()


async def test_the_tree_json_never_carries_an_nfc_value(
    client: TestClient[aiohttp.web.Request, aiohttp.web.Application],
) -> None:
    response = await client.get("/api/tree", headers={"Host": f"localhost:{client.server.port}"})

    assert response.status == 200
    body = await response.text()
    assert NFC_CODE not in body
    assert NFC_TAG not in body
    assert REDACTION_MARKER in body
    rooms = await response.json()
    assert rooms
    assert all({"room", "controls"} <= set(room) for room in rooms)


def test_the_updater_stores_the_latest_value(structure: Structure) -> None:
    live = web.LiveView(structure)
    uuid = nfc_state("codeDate")
    live.updater(uuid.upper())(StateValue(value=3.0, ts=datetime(2026, 1, 1, tzinfo=UTC)))

    assert live.values == {uuid.lower(): 3.0}


async def test_serve_binds_loopback_only(view: web.LiveView) -> None:
    runner = await web.serve(view, 0)
    try:
        host, port = runner.addresses[0][:2]
        assert host == web.LOOPBACK == "127.0.0.1"
        assert web.bound_port(runner) == port
        async with aiohttp.ClientSession() as http:
            ok = await http.get(f"http://127.0.0.1:{port}/api/tree")
            assert ok.status == 200
            refused = await http.get(f"http://127.0.0.1:{port}/api/tree", headers={"Host": "evil.example"})
            assert refused.status == 400
    finally:
        await runner.cleanup()
