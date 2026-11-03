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
    TOKEN_CHECK = ...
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
    def to_data(self) -> TokenData: ...
    @classmethod
    def from_data(cls, data: TokenData) -> Token: ...
    def remaining(self, now: datetime) -> timedelta: ...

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

def refresh_delay(remaining: timedelta) -> timedelta: ...
def parse_key_salt(reply: LLResponse) -> KeySalt: ...
def unknown_user_suspected(first: KeySalt, second: KeySalt) -> bool: ...

class AuthMachine:
    def __init__(self, *, user: str, password: str, firmware_version: tuple[int, ...] | None = None, permission: int = ..., client_uuid: str = ..., client_info: str = ...) -> None: ...
    @property
    def state(self) -> AuthState: ...
    @property
    def token(self) -> Token | None: ...
    @property
    def refresh_failures(self) -> int: ...
    @property
    def next_refresh(self) -> datetime | None: ...
    def start(self, now: datetime, token: Token | None = None, *, keyexchange: str) -> list[Action]: ...
    def on_reply(self, reply: ParsedReply, now: datetime) -> list[Action]: ...
    def on_tick(self, now: datetime) -> list[Action]: ...
    def on_close(self, now: datetime) -> list[Action]: ...
    def request_kill(self, now: datetime) -> list[Action]: ...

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
    def __init__(self, timeout: timedelta = ...) -> None: ...
    def __len__(self) -> int: ...
    @property
    def pending(self) -> tuple[SecuredRequest, ...]: ...
    def push(self, request: SecuredRequest) -> None: ...
    def clear(self) -> list[SecuredRequest]: ...
    def on_visusalt(self, reply: LLResponse, now: datetime) -> list[SecuredOutcome]: ...

def secured_reply_failure(reply: LLResponse) -> LoxoneSecuredCodeError | None: ...
