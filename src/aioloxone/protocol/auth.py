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

Action: object = None  # stub placeholder: snapshot references it but binds nothing (WP-H.2)
AuthEvent: object = None  # stub placeholder: snapshot references it but binds nothing (WP-H.2)
SecuredOutcome: object = None  # stub placeholder: snapshot references it but binds nothing (WP-H.2)

from aioloxone.contract import TokenChanged, TokenData
from aioloxone.errors import LoxoneError, LoxoneSecuredCodeError
from aioloxone.protocol.crypto import HashAlg
from aioloxone.protocol.ll import LLResponse, ParsedReply
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

__all__ = ['AuthState', 'Token', 'KeySalt', 'Send', 'Emit', 'Fail', 'Authenticated', 'TokenKilled', 'AuthEvent', 'Action', 'refresh_delay', 'parse_key_salt', 'unknown_user_suspected', 'AuthMachine', 'SecuredRequest', 'SecuredCommandExpired', 'SecuredOutcome', 'SecuredCommandQueue', 'secured_reply_failure']

class AuthState(StrEnum):
    IDLE = 'idle'
    KEY_EXCHANGE = 'key_exchange'
    TOKEN_CHECK = ''  # stub placeholder: snapshot binds ... (WP-H.2)
    GET_KEY = 'get_key'
    AUTHENTICATED = 'authenticated'
    REFRESHING = 'refreshing'
    FAILED = 'failed'

@dataclass(frozen=True, slots=True, kw_only=True)
class Token:
    token: str = field(repr=False)
    key: str = field(repr=False, default='')
    valid_until: datetime
    rights: int = ...
    unsecure_password: bool = ...
    hash_alg: HashAlg = ...
    def to_data(self) -> TokenData: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @classmethod
    def from_data(cls, data: TokenData) -> Token: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def remaining(self, now: datetime) -> timedelta: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class KeySalt:
    key: str = field(repr=False)
    salt: str = field(repr=False)
    hash_alg: HashAlg = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class Send:
    command: str
    encrypted: bool

@dataclass(frozen=True, slots=True, kw_only=True)
class Emit:
    event: AuthEvent

@dataclass(frozen=True, slots=True, kw_only=True)
class Fail:
    error: LoxoneError

@dataclass(frozen=True, slots=True, kw_only=True)
class Authenticated: ...
@dataclass(frozen=True, slots=True, kw_only=True)
class TokenKilled: ...
type AuthEvent = TokenChanged | Authenticated | TokenKilled
type Action = Send | Emit | Fail

def refresh_delay(remaining: timedelta) -> timedelta: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def parse_key_salt(reply: LLResponse) -> KeySalt: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def unknown_user_suspected(first: KeySalt, second: KeySalt) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class AuthMachine:
    def __init__(self, *, user: str, password: str, firmware_version: tuple[int, ...] | None = None, permission: int = ..., client_uuid: str = ..., client_info: str = ...) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def state(self) -> AuthState: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def token(self) -> Token | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def refresh_failures(self) -> int: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def next_refresh(self) -> datetime | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def start(self, now: datetime, token: Token | None = None, *, keyexchange: str) -> list[Action]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def on_reply(self, reply: ParsedReply, now: datetime) -> list[Action]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def on_tick(self, now: datetime) -> list[Action]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def on_close(self, now: datetime) -> list[Action]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def request_kill(self, now: datetime) -> list[Action]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class SecuredRequest:
    uuid: str
    action: str
    code: str = field(repr=False)
    created: datetime

@dataclass(frozen=True, slots=True, kw_only=True)
class SecuredCommandExpired:
    request: SecuredRequest
    reason: str
type SecuredOutcome = Send | SecuredCommandExpired

class SecuredCommandQueue:
    def __init__(self, timeout: timedelta = ...) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def __len__(self) -> int: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def pending(self) -> tuple[SecuredRequest, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def push(self, request: SecuredRequest) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def clear(self) -> list[SecuredRequest]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def on_visusalt(self, reply: LLResponse, now: datetime) -> list[SecuredOutcome]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def secured_reply_failure(reply: LLResponse) -> LoxoneSecuredCodeError | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
