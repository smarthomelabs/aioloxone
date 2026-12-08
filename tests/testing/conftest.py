"""Shared helpers for the kit's self-tests (``docs/spec/testing.md`` §8.3).

The fake is validated against **raw aiohttp plus the protocol-layer
primitives** — never through the client it later proves. :class:`RawClient`
is that raw client: it opens the websocket, feeds every frame through
:class:`aioloxone.protocol.framing.FrameDecoder`, builds commands with
:mod:`aioloxone.protocol.commands`, hashes with
:mod:`aioloxone.protocol.crypto` and parses replies with
:func:`aioloxone.protocol.ll.parse_ll`. It keeps every raw frame it received,
so a test can assert on bytes (§1.4) as well as on decoded messages.
"""

from __future__ import annotations

import base64
import json
import random
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import aiohttp
import pytest

from aioloxone.protocol import commands
from aioloxone.protocol.crypto import (
    HashAlg,
    Salt,
    SessionKey,
    decrypt_control,
    encrypt_command,
    hmac_hex,
    load_miniserver_public_key,
    rsa_encrypt_session_key,
    user_password_hash,
)
from aioloxone.protocol.framing import FrameDecoder
from aioloxone.protocol.ll import LLResponse, ParsedReply, parse_ll
from aioloxone.protocol.messages import Message, TextFile, TextReply
from aioloxone.testing import FakeMiniserver, FakeMiniserverConfig
from aioloxone.testing.server import FAKE_PASSWORD, FAKE_USER, FAKE_VISU_CODE

#: A fixed instant for the fake's clock, so frames that carry a time are
#: byte-identical between runs (testing §1.4).
FIXED_NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)

#: The client identity a raw login sends (auth §4.1's 8-4-4-16 slot).
CLIENT_UUID = "0f1e0000-0000-00cc-ffff000000000001"

RECEIVE_TIMEOUT = 5.0


def fixed_clock() -> datetime:
    """Return :data:`FIXED_NOW` (the fake's injected clock)."""
    return FIXED_NOW


class RawClient:
    """A raw websocket client built only from aiohttp and the protocol layer."""

    def __init__(self, session: aiohttp.ClientSession, fake: FakeMiniserver, *, seed: int = 1) -> None:
        self.session = session
        self.fake = fake
        self.ws: aiohttp.ClientWebSocketResponse | None = None
        self.decoder = FrameDecoder()
        self.frames: list[bytes | str] = []
        self.messages: list[Message] = []
        self.rng = random.Random(seed)  # noqa: S311 - reproducible synthetic material
        self.key: SessionKey | None = None
        self.salt: Salt | None = None
        self.token: str | None = None
        self.hash_alg = HashAlg.SHA256

    async def open(self) -> RawClient:
        self.ws = await self.session.ws_connect(self.fake.ws_url, protocols=("remotecontrol",), autoping=True)
        return self

    async def close(self) -> None:
        if self.ws is not None:
            await self.ws.close()

    async def send(self, text: str) -> None:
        assert self.ws is not None
        await self.ws.send_str(text)

    async def frame(self) -> bytes | str | None:
        """Return the next raw frame, or ``None`` once the socket closed."""
        assert self.ws is not None
        message = await self.ws.receive(timeout=RECEIVE_TIMEOUT)
        if message.type == aiohttp.WSMsgType.BINARY:
            self.frames.append(bytes(message.data))
            return bytes(message.data)
        if message.type == aiohttp.WSMsgType.TEXT:
            self.frames.append(str(message.data))
            return str(message.data)
        return None

    async def message(self) -> Message:
        """Feed frames to the decoder until one message completes."""
        while True:
            frame = await self.frame()
            assert frame is not None, "socket closed before a message completed"
            done = self.decoder.feed(frame)
            if done:
                self.messages.extend(done)
                assert len(done) == 1
                return done[0]

    async def reply(self) -> ParsedReply:
        """Return the next text reply, parsed (skipping table pushes)."""
        while True:
            message = await self.message()
            if isinstance(message, TextReply):
                return parse_ll(message.text)

    async def command(self, text: str) -> ParsedReply:
        await self.send(text)
        return await self.reply()

    async def ll(self, text: str) -> LLResponse:
        reply = await self.command(text)
        assert isinstance(reply, LLResponse), reply
        return reply

    async def file(self, text: str) -> Message:
        await self.send(text)
        while True:
            message = await self.message()
            if isinstance(message, (TextFile, TextReply)):
                return message

    async def key_exchange(self) -> LLResponse:
        """GET the public key over HTTP and run the key exchange as the first act on the socket."""
        async with self.session.get(f"{self.fake.url}/jdev/sys/getPublicKey") as response:
            reply = parse_ll(await response.text())
        assert isinstance(reply, LLResponse)
        public_key = load_miniserver_public_key(str(reply.value))
        self.key = SessionKey.generate(rng=self.rng)
        self.salt = Salt.generate(FIXED_NOW, rng=self.rng)
        return await self.ll(commands.keyexchange(rsa_encrypt_session_key(public_key, self.key)))

    async def encrypted(self, command: str, *, fenc: bool = True, rotate: bool = False) -> LLResponse:
        """Send ``command`` through ``enc``/``fenc``; decrypt an ``fenc`` value (auth §7.7)."""
        assert self.key is not None
        assert self.salt is not None
        rotate_to = Salt.generate(FIXED_NOW, rng=self.rng) if rotate else None
        line = encrypt_command(command, self.salt, self.key, rotate_to=rotate_to, fenc=fenc)
        if rotate_to is not None:
            self.salt = rotate_to
        reply = await self.ll(line)
        if fenc and reply.code == 200 and isinstance(reply.value, str) and reply.value:
            text = decrypt_control(self.key, reply.value)
            value: Any = json.loads(text) if text.startswith(("{", "[")) else text
            spelling = "code" if reply.dialect.value.startswith("lower") else "Code"
            clear = parse_ll(json.dumps({"LL": {"control": reply.control, spelling: reply.code, "value": value}}))
            assert isinstance(clear, LLResponse)
            return clear
        return reply

    async def getkey2(self, user: str = FAKE_USER) -> dict[str, Any]:
        reply = await self.encrypted(commands.getkey2(user))
        assert reply.code == 200
        assert isinstance(reply.value, dict)
        return reply.value

    async def login(self, user: str = FAKE_USER, password: str = FAKE_PASSWORD) -> LLResponse:
        """Password login: ``getkey2`` then ``getjwt``, both ``fenc`` (auth §1, §3.2, §4.1)."""
        challenge = await self.getkey2(user)
        self.hash_alg = HashAlg(challenge["hashAlg"])
        pw_hash = user_password_hash(self.hash_alg, password, challenge["salt"])
        login_hash = hmac_hex(self.hash_alg, challenge["key"], f"{user}:{pw_hash}")
        reply = await self.encrypted(commands.getjwt(login_hash, user, 4, CLIENT_UUID, "aioloxone"))
        if reply.code == 200:
            assert isinstance(reply.value, dict)
            self.token = str(reply.value["token"])
        return reply

    async def fresh_key(self, *, fenc: bool = False) -> str:
        """``jdev/sys/getkey``: plain before authentication, ``fenc`` after (auth §7.6)."""
        reply = await self.encrypted(commands.getkey()) if fenc else await self.ll(commands.getkey())
        assert reply.code == 200
        return str(reply.value)

    def token_hash(self, key: str, token: str | None = None) -> str:
        value = token if token is not None else self.token
        assert value is not None
        return hmac_hex(self.hash_alg, key, value)

    async def token_command(
        self,
        build: Callable[[str, str], str],
        *,
        user: str = FAKE_USER,
        token: str | None = None,
        key: str | None = None,
        key_fenc: bool = True,
    ) -> LLResponse:
        """Fresh key, then the token-hash command on ``fenc`` (auth §4.4a)."""
        used = key if key is not None else await self.fresh_key(fenc=key_fenc)
        return await self.encrypted(build(self.token_hash(used, token), user))

    async def secured(
        self, uuid: str, action: str, *, code: str = FAKE_VISU_CODE, challenge: bool = True
    ) -> LLResponse:
        """``getvisusalt`` then ``ios`` on ``enc`` (auth §6.1)."""
        visu = await self.encrypted(commands.getvisusalt(FAKE_USER)) if challenge else None
        if visu is None:
            return await self.encrypted(commands.ios("00" * 20, uuid, action), fenc=False)
        assert isinstance(visu.value, dict)
        alg = HashAlg(visu.value["hashAlg"])
        visu_hash = user_password_hash(alg, code, visu.value["salt"])
        sec_hash = hmac_hex(alg, visu.value["key"], visu_hash)
        return await self.encrypted(commands.ios(sec_hash, uuid, action), fenc=False)

    async def authenticate(self) -> None:
        await self.key_exchange()
        reply = await self.login()
        assert reply.code == 200

    async def enable_status(self) -> list[Message]:
        """Send ``enablebinstatusupdate`` and collect the ack plus the initial tables."""
        await self.send(commands.enablebinstatusupdate())
        got: list[Message] = []
        tables = [t for t in self.fake.config.initial_tables if self.fake._table(t)]  # noqa: SLF001
        while len(got) < 1 + len(tables):
            got.append(await self.message())
        return got


def basic(user: str = FAKE_USER, password: str = FAKE_PASSWORD) -> dict[str, str]:
    """HTTP basic credentials for the gate (testing §3)."""
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


@pytest.fixture
async def make_fake() -> AsyncIterator[Callable[..., Awaitable[FakeMiniserver]]]:
    """Build and start fakes with ``seed=7`` and the fixed clock; stop them all afterwards."""
    fakes: list[FakeMiniserver] = []

    async def build(**config: Any) -> FakeMiniserver:
        config.setdefault("seed", 7)
        config.setdefault("clock", fixed_clock)
        fake = FakeMiniserver(FakeMiniserverConfig(**config))
        await fake.start()
        fakes.append(fake)
        return fake

    yield build
    for fake in fakes:
        await fake.stop()


# ``miniserver_client_session`` is the plugin's own fixture (testing §8.6): the kit's tests
# use it, so the shipped fixture is exercised rather than shadowed.


@pytest.fixture
async def raw(
    miniserver_client_session: aiohttp.ClientSession,
    make_fake: Callable[..., Awaitable[FakeMiniserver]],
) -> AsyncIterator[Callable[..., Awaitable[RawClient]]]:
    """Open raw clients against a fake (``fake=`` or built from the keyword config)."""
    clients: list[RawClient] = []

    async def connect(fake: FakeMiniserver | None = None, **config: Any) -> RawClient:
        target = fake if fake is not None else await make_fake(**config)
        client = await RawClient(miniserver_client_session, target).open()
        clients.append(client)
        return client

    yield connect
    for client in clients:
        await client.close()
