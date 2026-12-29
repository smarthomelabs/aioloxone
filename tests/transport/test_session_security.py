"""Offline pass boundaries for the security policies in transport §§2.6 and 7.2 [P]."""

# ruff: noqa: SLF001 - exercise the supervisor without opening a socket

from __future__ import annotations

import asyncio

import aiohttp
import pytest

from aioloxone.contract import ConnectionChanged, ConnectionState, TokenData
from aioloxone.errors import ErrorReason, LoxoneConnectionError, LoxoneTokenError
from aioloxone.transport import ApiKeyInfo, MiniserverClient
from aioloxone.transport.http import HttpApi
from aioloxone.transport.supervisor import PassEnding

from .conftest import PASSWORD, USER, InstantClock


@pytest.mark.parametrize("reconnect", [False, True])
async def test_identity_mismatch_ends_the_session_before_key_retrieval(
    http: aiohttp.ClientSession, monkeypatch: pytest.MonkeyPatch, clients: list[MiniserverClient], *, reconnect: bool
) -> None:
    attempts = 0

    async def mismatch(_api: HttpApi) -> tuple[ApiKeyInfo, str]:
        nonlocal attempts
        attempts += 1
        assert attempts == 1, "a different device must never be retried"
        return ApiKeyInfo(serial="other", version="17.0"), "http://device.invalid/"

    async def unexpected_key(_api: HttpApi) -> str:
        pytest.fail("the mismatch must stop the pass before any key or login traffic")

    monkeypatch.setattr(HttpApi, "probe_api_key", mismatch)
    monkeypatch.setattr(HttpApi, "get_public_key", unexpected_key)
    client = MiniserverClient(
        http, "device.invalid", user=USER, password=PASSWORD, expected_serial="trusted", clock=InstantClock()
    )
    clients.append(client)
    events: list[ConnectionChanged] = []
    client.subscribe_connection(events.append)

    async def connect() -> None:
        if reconnect:
            client._done = asyncio.get_running_loop().create_future()
            client._ever_connected = True
            await client._set_state(ConnectionState.CONNECTED)
            await client._supervise(PassEnding(error=LoxoneConnectionError(), connected=True))
            await client._done
        else:
            await client.connect()

    with pytest.raises(LoxoneConnectionError) as caught:
        await connect()
    await client._barrier()
    assert caught.value.reason == "serial-mismatch"
    assert attempts == 1
    assert client.state is ConnectionState.CLOSED
    assert events[-1] == ConnectionChanged(state=ConnectionState.CLOSED, reason="serial-mismatch")


async def test_token_only_session_cannot_retry_a_dead_token(
    http: aiohttp.ClientSession, clients: list[MiniserverClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    data = TokenData(token=USER, valid_until=0, hash_alg="SHA1")
    client = MiniserverClient.token_only(http, "device.invalid", user=USER, token=data, expected_serial="trusted")
    clients.append(client)
    assert client._password is None
    assert client._expected_serial == "trusted"
    assert client.token is data

    async def refused() -> None:
        raise LoxoneTokenError(reason=ErrorReason.TOKEN_INVALID, code=477)

    monkeypatch.setattr(client, "_http_phase", refused)
    with pytest.raises(LoxoneTokenError):
        await client.connect()
    assert client.token is None
    client._done = asyncio.get_running_loop().create_future()
    async with asyncio.timeout(1):
        await client._supervise(PassEnding(error=LoxoneTokenError(reason=ErrorReason.TOKEN_INVALID), connected=True))
    with pytest.raises(LoxoneTokenError):
        await client._done
    assert client.state is ConnectionState.AUTH_REQUIRED
