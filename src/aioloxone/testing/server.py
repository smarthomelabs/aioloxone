# Interface stub written by scripts/r3/build-lane-repo.sh (WP-H.2). The
# implementation is absent by design: this repository never held a derived
# body (WP-R R.3, red-team A-1/A-2). Signatures are the committed snapshot
# bytes; module-level constants bind a placeholder sentinel of their type
# (values the snapshot carries are kept verbatim) so package imports
# resolve; every function body raises so a stale cross-lane import fails
# loudly instead of answering None. Imports the snapshot needs only for
# annotations may sit under TYPE_CHECKING to keep the stub import graph
# acyclic (round 2: the snapshot import set is a superset of what the
# real modules execute at runtime, and that superset cycles). ruff: noqa

from __future__ import annotations

import asyncio
import contextlib
from .corpus import Corpus
from aiohttp import web
from aioloxone.protocol.crypto import HashAlg, Salt, SessionKey
from aioloxone.protocol.framing import MessageType
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any, Self

__all__ = ['AuthMode', 'Fault', 'SentCommand', 'FakeMiniserverConfig', 'FakeMiniserver', 'run_fake_miniserver']

CommandReply = str | None
CommandHandler = Callable[[str, tuple[str, ...], Any], CommandReply | Awaitable[CommandReply]]

class AuthMode(StrEnum):
    NONE = 'none'
    BASIC = 'basic'

class Fault(StrEnum):
    CLOSE_4003 = 'close_4003'
    CLOSE_4004 = 'close_4004'
    CLOSE_4005 = 'close_4005'
    CLOSE_4006 = 'close_4006'
    CLOSE_4007 = 'close_4007'
    CLOSE_4008 = 'close_4008'
    CLOSE_1011 = 'close_1011'
    CLOSE_1000 = 'close_1000'
    CLOSE_CODE = 'close_code'
    STALL = 'stall'
    DROP_TCP = 'drop_tcp'
    REFUSE_CONNECTIONS = 'refuse_connections'
    NO_REPLIES = 'no_replies'
    REPLY_DELAY = 'reply_delay'
    AUTH_TIMEOUT = 'auth_timeout'
    LL_CODE_503 = 'll_code_503'
    LL_CODE_901 = 'll_code_901'
    LL_CODE_477 = 'll_code_477'
    OUT_OF_SERVICE = 'out_of_service'
    ESTIMATED_HEADER = 'estimated_header'
    GARBAGE_HEADER = 'garbage_header'
    TRUNCATED_BODY = 'truncated_body'
    CHANGE_LAST_MODIFIED = 'change_last_modified'

@dataclass(frozen=True, slots=True, kw_only=True)
class SentCommand:
    command: str = field(repr=False)
    route: str
    args: tuple[str, ...] = ...
    encrypted: bool = ...
    secured: bool = ...
    authenticated: bool = ...
    user: str | None = ...
    transport: str = ...
    monotonic: float = ...
    received_at: datetime = field(default_factory=dict)

@dataclass(frozen=True, slots=True, kw_only=True)
class UserAccount:
    password: str = field(repr=False)
    hash_alg: HashAlg = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class EchoRule:
    action_uuid: str
    action: str | None
    state_uuid: str
    value: float | str | None

@dataclass(slots=True)
class FakeMiniserverConfig:
    structure: dict[str, Any] | None = ...
    states: dict[str, float | str] | None = ...
    users: dict[str, UserAccount] | None = ...
    visu_code: str = ...
    auth_mode: AuthMode = ...
    username: str = ...
    credential: str = ...
    api_version: str = ...
    firmware_version: str = ...
    serial: str = ...
    device_name: str = ...
    mac_address: str = ...
    api_key: str = ...
    tokens: tuple[str, ...] = ...
    token_ttl: timedelta | None = ...
    max_token_ttl: timedelta = ...
    auth_with_token_bare: bool = ...
    initial_tables: tuple[MessageType, ...] = ...
    auth_deadline: float = ...
    enforce_salt_registration: bool = ...
    require_visu_challenge: bool = ...
    seed: int | None = ...
    corpus: Corpus | None = ...
    def resolved_structure(self) -> dict[str, Any]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def resolved_states(self) -> dict[str, float | str]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def resolved_users(self) -> dict[str, UserAccount]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(slots=True)
class _Challenge:
    key: str
    salt: Salt
    hash_alg: HashAlg

@dataclass(slots=True)
class _Connection:
    ws: web.WebSocketResponse[bool] | _NullWebSocket
    request: web.Request
    session: SessionKey | None = ...
    user: str | None = ...
    token: str | None = ...
    token_valid_until: datetime | None = ...
    authenticated: bool = ...
    status_enabled: bool = ...
    pending_tables: bool = ...
    challenge: _Challenge | None = ...
    visu_challenges: deque[_Challenge] = field(default_factory=deque)
    known_salts: set[str] = field(default_factory=set)
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    deadline: asyncio.TimerHandle | None = ...
    closed: bool = ...
    writes: list[bytes | str] = field(default_factory=list)

@dataclass(slots=True, kw_only=True)
class _FaultState:
    kind: Fault
    remaining: int
    params: Mapping[str, Any] = field(default_factory=dict)

class FakeMiniserver:
    config: Incomplete
    states: dict[str, float | str]
    def __init__(self, config: FakeMiniserverConfig | None = None) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @classmethod
    def from_corpus(cls, path: str | Path, **overrides: Any) -> Self: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def sent(self) -> tuple[SentCommand, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def url(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def ws_url(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def last_modified(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def connections(self) -> int: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def issued_tokens(self) -> tuple[str, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def public_key_pem(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def feed(self, uuid: str, value: float | str) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def push(self, uuid: str, value: float | str) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def set_states(self, states: Mapping[str, float | str]) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def set_last_modified(self, stamp: str) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def echo(self, uuid: str, action: str | None, state_uuid: str, value: float | str | None = None) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def add_handler(self, prefix: str, handler: CommandHandler) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def inject(self, fault: Fault, **params: Any) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def clear_faults(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def start(self, *, host: str = '127.0.0.1', port: int = 0) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def stop(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def build_app(self) -> web.Application: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def revoked_tokens(self) -> tuple[str, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def tokens_issued(self) -> tuple[str, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def accept_token(self, token: str) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def assert_sent_matches_corpus(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class _NullWebSocket:
    closed: bool

class _SeededStream:
    seed: Incomplete
    label: Incomplete
    salts_issued: set[str]
    def __init__(self, seed: int | None) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def hex(self, chars: int) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def token(self, *, user: str, permission: int, client_uuid: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class FakeMiniserverFactory:
    def __init__(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def create(self, config: FakeMiniserverConfig | None = None, *, corpus: str | Path | None = None) -> FakeMiniserver: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def stop(self, fake: FakeMiniserver) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def aclose(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@contextlib.asynccontextmanager
async def run_fake_miniserver(config: FakeMiniserverConfig | None = None, *, host: str = '127.0.0.1', port: int = 0) -> AsyncIterator[FakeMiniserver]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
