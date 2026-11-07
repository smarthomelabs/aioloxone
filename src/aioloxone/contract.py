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

SessionEvent: object = None  # stub placeholder: snapshot references it but binds nothing (WP-H.2)
iter_expected_types: object = None  # stub placeholder: snapshot references it but binds nothing (WP-H.2)

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar, Protocol

__all__ = ['CONTRACT_VERSION', 'Unsubscribe', 'ConnectionState', 'StateValue', 'Structure', 'Snapshot', 'VerifySpec', 'Command', 'CommandResult', 'TokenData', 'StructureStore', 'ConnectionChanged', 'StructureChanged', 'AuthRequired', 'TokenChanged', 'TextStateEvent', 'DaytimerEntry', 'DaytimerEvent', 'WeatherEntry', 'WeatherEvent', 'SlotsExhausted', 'OutOfService', 'SessionEvent', 'SessionStats', 'Target', 'MiniserverSession', 'to_jsonable']

CONTRACT_VERSION: int = 0
Unsubscribe = Callable[[], None]

class ConnectionState(StrEnum):
    CONNECTING = 'connecting'
    CONNECTED = 'connected'
    RECONNECTING = 'reconnecting'
    AUTH_REQUIRED = 'auth_required'
    CLOSED = 'closed'

@dataclass(frozen=True, slots=True, kw_only=True)
class StateValue:
    value: float | str
    ts: datetime
    confirmed: bool = ...
    def __post_init__(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class Structure(Protocol):
    @property
    def last_modified(self) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def controls(self) -> Mapping[str, object]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class Snapshot:
    structure: Structure
    states: Mapping[str, StateValue]

@dataclass(frozen=True, slots=True, kw_only=True)
class VerifySpec:
    state_uuid: str
    predicate: str
    timeout: float = ...
    def __post_init__(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    uuid: str
    action: str
    verify: VerifySpec | None = ...
    def __post_init__(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class CommandResult:
    code: int
    value: str | None
    verified: bool | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class TokenData:
    token: str
    valid_until: int
    hash_alg: str
    unsecure_password: bool = ...
    token_rights: int | None = ...
    client_uuid: str | None = ...
    def to_mapping(self) -> dict[str, object]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> TokenData: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class StructureStore(Protocol):
    async def load(self) -> tuple[bytes, str] | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def save(self, body: bytes, last_modified: str) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectionChanged:
    state: ConnectionState
    reason: str | None = ...
    close_code: int | None = ...
    event_type: ClassVar[str] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class StructureChanged:
    last_modified: str
    event_type: ClassVar[str] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class AuthRequired:
    reason: str
    event_type: ClassVar[str] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class TokenChanged:
    token: TokenData
    event_type: ClassVar[str] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class TextStateEvent:
    uuid: str
    icon_uuid: str
    text: str
    event_type: ClassVar[str] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerEntry:
    mode: int
    from_minutes: int
    to_minutes: int
    need_activate: int
    value: float

@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerEvent:
    uuid: str
    default_value: float
    entries: tuple[DaytimerEntry, ...]
    event_type: ClassVar[str] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherEntry:
    timestamp_raw: int
    weather_type: int
    wind_direction: int
    solar_radiation: int
    relative_humidity: int
    temperature: float
    perceived_temperature: float
    dew_point: float
    precipitation: float
    wind_speed: float
    barometric_pressure: float

@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherEvent:
    uuid: str
    last_update: datetime
    entries: tuple[WeatherEntry, ...]
    event_type: ClassVar[str] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class SlotsExhausted:
    code: int
    event_type: ClassVar[str] = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class OutOfService:
    event_type: ClassVar[str] = ...
type SessionEvent = ConnectionChanged | StructureChanged | AuthRequired | TokenChanged | TextStateEvent | DaytimerEvent | WeatherEvent | SlotsExhausted | OutOfService

@dataclass(frozen=True, slots=True, kw_only=True)
class Target:
    host: str
    port: int
    serial: int | None = ...
    cloud_domain: str | None = ...

@dataclass(frozen=True, slots=True, kw_only=True)
class SessionStats:
    messages_in: int = ...
    messages_out: int = ...
    bytes_in: int = ...
    bytes_out: int = ...
    reconnects: int = ...
    refresh_failures: int = ...
    seconds_since_keepalive: float | None = ...

class MiniserverSession(Protocol):
    @property
    def state(self) -> ConnectionState: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def structure(self) -> Structure: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def stats(self) -> SessionStats: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def token_rights(self) -> int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def https_status(self) -> int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def target(self) -> Target: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def connect(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def start_updates(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def close(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def snapshot(self) -> Snapshot | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def subscribe(self, uuid: str, cb: Callable[[StateValue], None]) -> Unsubscribe: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def subscribe_events(self, cb: Callable[[SessionEvent], None]) -> Unsubscribe: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def subscribe_connection(self, cb: Callable[[ConnectionChanged], None]) -> Unsubscribe: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def subscribe_structure_changed(self, cb: Callable[[StructureChanged], None]) -> Unsubscribe: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def command(self, cmd: Command) -> CommandResult: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def secured_command(self, cmd: Command, code: str) -> CommandResult: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    async def secured_details(self, uuid: str) -> Mapping[str, Any]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def to_jsonable(obj: object) -> Any: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
