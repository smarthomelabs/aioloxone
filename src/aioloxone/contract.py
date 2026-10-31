"""The session contract: what a Miniserver session offers, emits and raises.

This module is the *contract* between the protocol library and every
consumer (the Home Assistant integration first, later a Go daemon or
loxone-mcp). It contains no I/O: the implementations arrive with the
transport work packages (A.6/A.7), the structure model with A.8. The prose,
lifecycle rules and ordering guarantees live in ``docs/contract.md``;
``schema/contract-v1.json`` is the language-neutral mirror of these shapes.

Callback rule: subscriber callbacks are plain callables run in the event
loop; they must not block, and an exception in one is logged and never kills
the session.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, fields, is_dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, ClassVar, Protocol, runtime_checkable

__all__ = [
    "CONTRACT_VERSION",
    "AuthRequired",
    "Command",
    "CommandResult",
    "ConnectionChanged",
    "ConnectionState",
    "DaytimerEntry",
    "DaytimerEvent",
    "MiniserverSession",
    "OutOfService",
    "SessionEvent",
    "SessionStats",
    "SlotsExhausted",
    "Snapshot",
    "StateValue",
    "Structure",
    "StructureChanged",
    "TextStateEvent",
    "TokenChanged",
    "TokenData",
    "Unsubscribe",
    "VerifySpec",
    "WeatherEntry",
    "WeatherEvent",
    "to_jsonable",
]

#: Bumped on any breaking change to these shapes (semver rules in
#: ``docs/contract.md``); mirrors ``schema/contract-v1.json``.
CONTRACT_VERSION = 1

#: A subscription handle: call it to stop receiving callbacks.
Unsubscribe = Callable[[], None]


class ConnectionState(StrEnum):
    """Lifecycle states of a session; carried by :class:`ConnectionChanged`.

    ``CLOSED`` is final (an explicit ``close()`` latches it); every other
    state may follow any transition the supervisor decides.
    """

    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    AUTH_REQUIRED = "auth_required"
    CLOSED = "closed"


@dataclass(frozen=True, slots=True, kw_only=True)
class StateValue:
    """One state value as the Miniserver reported it.

    ``ts`` is the library-side reception time (aware UTC). ``confirmed`` is
    True only after the Miniserver reported this value on the event stream;
    it is never set from a command reply [D/policy: state is unknown until
    confirmed, proposal §3 rule 3].
    """

    value: float | str
    ts: datetime
    confirmed: bool = False

    def __post_init__(self) -> None:
        """Reject naive datetimes so a local-time bug cannot enter the contract."""
        if self.ts.tzinfo is None or self.ts.utcoffset() is None:
            msg = "StateValue.ts must be an aware UTC datetime"
            raise ValueError(msg)


@runtime_checkable
class Structure(Protocol):
    """Read-only view of the parsed LoxAPP3 structure file.

    A placeholder protocol so this contract can be typed before A.8 ships
    the real ``aioloxone.structure.Structure``; the concrete class will
    structurally satisfy this (and expose ``controls`` as ``Control[T]``
    objects). Members here are only what the contract itself needs. A
    concrete Structure gains a ``to_jsonable()`` method so snapshots can be
    serialised (see :func:`to_jsonable`).
    """

    @property
    def last_modified(self) -> str:
        """The ``LastModified`` marker of the structure file as delivered."""
        ...

    @property
    def controls(self) -> Mapping[str, object]:
        """Controls by uuid; typed objects from A.8, opaque until then."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Snapshot:
    """Everything a consumer needs to (re)build its view of the device.

    ``states`` is keyed by *state* uuid. A fresh ``Snapshot`` is available
    from the moment the session first reports ``CONNECTED`` (initial tables
    applied, ``docs/contract.md``); while reconnecting it keeps the last
    known values, each marked by its own ``confirmed``/``ts``.
    """

    structure: Structure
    states: Mapping[str, StateValue]


@dataclass(frozen=True, slots=True, kw_only=True)
class VerifySpec:
    """How to verify one :class:`Command` by reading a state back.

    ``predicate`` is a *restricted expression* the library evaluates against
    the state value, so the spec survives a JSON boundary: ``OP LITERAL``
    with ``OP`` in ``== != < <= > >=`` and LITERAL a number or a
    double-quoted string, e.g. ``'== 1'`` or ``'== "auto"'``. Any other
    grammar is rejected at construction. ``state_uuid`` is the *state* uuid
    to watch; ``timeout`` is seconds to wait for a matching, confirmed value.
    """

    state_uuid: str
    predicate: str
    timeout: float = 10.0

    _OPERATORS: ClassVar[tuple[str, ...]] = ("==", "!=", "<=", ">=", "<", ">")

    def __post_init__(self) -> None:
        """Reject predicates outside the documented mini-language."""
        if not self.state_uuid:
            msg = "VerifySpec.state_uuid must be non-empty"
            raise ValueError(msg)
        if self.timeout <= 0:
            msg = "VerifySpec.timeout must be positive"
            raise ValueError(msg)
        op, _, literal = self.predicate.partition(" ")
        if op not in self._OPERATORS or not literal:
            msg = f"VerifySpec.predicate {self.predicate!r} must be 'OP LITERAL' with OP in {self._OPERATORS}"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    """A command to one control.

    ``action`` is the Loxone command word or value including its slash-joined
    arguments, exactly as it goes into ``jdev/sps/io/<uuid>/<action>`` — e.g.
    ``"on"``, ``"off"``, ``"changeTo/0"``, ``"dim/50/1"`` [D]. ``verify`` is
    optional: with it, :meth:`MiniserverSession.command` waits for the read-
    back; without it, the caller verifies through the event stream itself.
    """

    uuid: str
    action: str
    verify: VerifySpec | None = None

    def __post_init__(self) -> None:
        """Reject empty identity fields early (they are wiring bugs)."""
        if not self.uuid:
            msg = "Command.uuid must be non-empty"
            raise ValueError(msg)
        if not self.action:
            msg = "Command.action must be non-empty"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class CommandResult:
    """The Miniserver's reply to one command.

    A ``Code 200`` reply never proves a write worked: an unknown command
    answers ``Code 200`` with value ``"0"`` just like a real zero [O]
    (docs/contract.md, R4 §2.8). ``verified`` is the result of the optional
    read-back: True only after a confirmed matching state arrived within
    ``Command.verify.timeout``; ``None`` means verification was not requested
    or the control has no state to read back.
    """

    code: int
    value: str | None
    verified: bool | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenData:
    """The persisted token: opaque to consumers, persistable as a mapping.

    Field set mirrors what the fork persisted (``token``, ``valid_until``,
    ``hash_alg``, ``unsecure_password``); there is deliberately **no**
    password field — ``unsecure_password`` is the ``unsecurePass`` flag from
    ``getjwt`` [D], not a credential. The token value is a secret: it is in
    the data (persistence needs it) but never in ``repr``/``str``.
    ``valid_until`` is raw Loxone time (seconds since 2009-01-01 UTC [D]);
    conversion lives in one named helper in ``protocol/`` (A.4).
    """

    token: str
    valid_until: int
    hash_alg: str
    unsecure_password: bool = False

    def __repr__(self) -> str:
        """Secret-free representation: the token value is never shown."""
        return (
            f"TokenData(token='***', valid_until={self.valid_until!r}, "
            f"hash_alg={self.hash_alg!r}, unsecure_password={self.unsecure_password!r})"
        )

    __str__ = __repr__

    def to_mapping(self) -> dict[str, object]:
        """Return a persistable plain-data mapping (the input of a token store)."""
        return {
            "token": self.token,
            "valid_until": self.valid_until,
            "hash_alg": self.hash_alg,
            "unsecure_password": self.unsecure_password,
        }

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> TokenData:
        """Rebuild from :meth:`to_mapping` output; raises ValueError when incomplete."""
        try:
            return cls(
                token=str(data["token"]),
                valid_until=int(data["valid_until"]),
                hash_alg=str(data["hash_alg"]),
                unsecure_password=bool(data["unsecure_password"]),
            )
        except KeyError as exc:
            msg = f"token mapping is missing the {exc.args[0]!r} key"
            raise ValueError(msg) from exc


@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectionChanged:
    """The session changed lifecycle state.

    The first ``CONNECTED`` of a session arrives only after the initial
    value/text/daytimer/weather tables were applied (docs/contract.md)
    [D + O, old fork]. ``close_code`` is set when a websocket close caused
    the transition [D table 4003-4008].
    """

    state: ConnectionState
    reason: str | None = None
    close_code: int | None = None

    event_type: ClassVar[str] = "connection"


@dataclass(frozen=True, slots=True, kw_only=True)
class StructureChanged:
    """The structure file changed on the Miniserver.

    Always precedes state events for controls that only exist in the new
    structure (docs/contract.md ordering guarantees) [policy: the library
    applies the reload before dispatching states].
    """

    last_modified: str

    event_type: ClassVar[str] = "structure_changed"


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthRequired:
    """The stored credentials/token can no longer work: reauthenticate.

    ``reason`` is machine-readable (``"invalid-credentials"``,
    ``"token-invalid"``, ``"user-blocked"``, ``"user-disabled"`` — see the
    errors each maps to in docs/contract.md).
    """

    reason: str

    event_type: ClassVar[str] = "auth_required"


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenChanged:
    """A fresh token was issued or refreshed: persist it now.

    Emitted on every change (issue, refresh); never on close and never with
    a password. Consumers persist :class:`TokenData` verbatim.
    """

    token: TokenData

    event_type: ClassVar[str] = "token_changed"


@dataclass(frozen=True, slots=True, kw_only=True)
class TextStateEvent:
    """One text-state table entry (binary identifier 3) [D].

    Layout parsed by A.3: UUID + icon UUID + uint32 length + UTF-8 text.
    """

    uuid: str
    icon_uuid: str
    text: str

    event_type: ClassVar[str] = "text_state"


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerEntry:
    """One timer of a daytimer table entry (binary identifier 4) [D].

    ``from_minutes``/``to_minutes`` count minutes since local midnight.
    """

    mode: int
    from_minutes: int
    to_minutes: int
    need_activate: int
    value: float


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerEvent:
    """A daytimer table entry: a control uuid and its timers [D]."""

    uuid: str
    default_value: float
    entries: tuple[DaytimerEntry, ...]

    event_type: ClassVar[str] = "daytimer"


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherEntry:
    """One forecast entry of a weather table (binary identifier 7) [D].

    ``timestamp_raw`` is the entry's raw int32; its epoch is *unverified*
    (verification debt 4 in skill ``loxone-protocol``), so the contract keeps
    it raw and A.3/A.12 convert through one named helper.
    """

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
    """A weather table entry: a control uuid and its forecast entries [D].

    ``last_update`` is the table's uint32 seconds-since-2009-UTC converted
    to aware UTC by the named epoch helper (A.3).
    """

    uuid: str
    last_update: datetime
    entries: tuple[WeatherEntry, ...]

    event_type: ClassVar[str] = "weather"


@dataclass(frozen=True, slots=True, kw_only=True)
class SlotsExhausted:
    """No event slot / connection capacity (HTTP 901 or close 4008) [D].

    ``code`` carries which one. Informational: the supervisor keeps trying;
    consumers surface a repair (close another client).
    """

    code: int

    event_type: ClassVar[str] = "slots_exhausted"


@dataclass(frozen=True, slots=True, kw_only=True)
class OutOfService:
    """The Miniserver announced a restart (header identifier 5) [D].

    The socket closes; the session reconnects with backoff without
    reauthenticating.
    """

    event_type: ClassVar[str] = "out_of_service"


#: Everything ``subscribe_events`` delivers. State changes themselves are
#: delivered per-uuid through :meth:`MiniserverSession.subscribe`, not here.
type SessionEvent = (
    ConnectionChanged
    | StructureChanged
    | AuthRequired
    | TokenChanged
    | TextStateEvent
    | DaytimerEvent
    | WeatherEvent
    | SlotsExhausted
    | OutOfService
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionStats:
    """Public session counters, safe for diagnostics.

    Replaces the fork's private attributes (the integration read
    ``_refresh_failures`` straight off the connection object;
    ``diagnostics.py:86``). Counters reset when the session object is
    created, not per connection, unless the name says ``since_connect``.
    """

    messages_in: int = 0
    messages_out: int = 0
    bytes_in: int = 0
    bytes_out: int = 0
    reconnects: int = 0
    refresh_failures: int = 0
    seconds_since_keepalive: float | None = None


@runtime_checkable
class MiniserverSession(Protocol):
    """One live session against one Miniserver.

    Implementations (A.6/A.7) own reconnection, keepalive, token refresh and
    state re-sync; consumers only ever see ``ConnectionState`` transitions
    and ``SessionEvent`` objects, never raw socket errors. Construction
    (injected ``aiohttp.ClientSession``, host, credentials, ``ssl``,
    ``token_store``) is defined by A.6; this Protocol covers what a session
    *does*.

    Callback rule: every ``cb`` below is a plain callable run in the event
    loop; it must not block, and exceptions it raises are logged (redacted)
    and never kill the session. Callbacks must not mutate what they receive:
    all contract objects are immutable.
    """

    @property
    def state(self) -> ConnectionState:
        """Current lifecycle state (also announced via events)."""
        ...

    @property
    def structure(self) -> Structure:
        """The parsed structure file; raises ``LookupError`` before the first load."""
        ...

    @property
    def stats(self) -> SessionStats:
        """Public counters for diagnostics; never secrets."""
        ...

    async def connect(self) -> None:
        """Bootstrap once: probe, key exchange, auth, structure, enable updates.

        Raises ``LoxoneAuthError`` / ``LoxoneConnectionError``; after a raise
        nothing keeps running.
        """
        ...

    async def close(self) -> None:
        """Idempotent, latching close; cancels everything the session owns."""
        ...

    def snapshot(self) -> Snapshot | None:
        """Full current view, or None until the first tables were applied."""
        ...

    def subscribe(self, uuid: str, cb: Callable[[StateValue], None]) -> Unsubscribe:
        """Receive every state update for one state uuid, in arrival order."""
        ...

    def subscribe_events(self, cb: Callable[[SessionEvent], None]) -> Unsubscribe:
        """Receive every :data:`SessionEvent` in emission order."""
        ...

    def subscribe_connection(self, cb: Callable[[ConnectionChanged], None]) -> Unsubscribe:
        """Receive every ``ConnectionChanged``.

        Convenience over ``subscribe_events`` filtered to that type
        (AGENTS.md push API).
        """
        ...

    def subscribe_structure_changed(self, cb: Callable[[StructureChanged], None]) -> Unsubscribe:
        """Receive every ``StructureChanged``.

        Convenience over ``subscribe_events`` filtered to that type
        (AGENTS.md push API).
        """
        ...

    async def command(self, cmd: Command) -> CommandResult:
        """Send one command, await the LL reply, optionally verify by read-back.

        Raises ``LoxoneCommandError`` on a rejected reply, timeout or
        disconnect; ``CommandResult.verified`` reports the read-back.
        """
        ...

    async def secured_command(self, cmd: Command, code: str) -> CommandResult:
        """Send one secured command (``jdev/sps/ios``).

        ``code`` is the visualisation password for the session's user; it
        never enters logs or exception messages. Raises
        ``LoxoneSecuredCodeError`` on a wrong password (``Code 500`` [D]).
        Parameters are queued and expire after 30 s so a gate never opens
        late [O, old fork].
        """
        ...

    async def secured_details(self, uuid: str) -> Mapping[str, Any]:
        """Return secured control details (``securedDetails``).

        Intercom ``videoInfo``/``audioInfo`` requested encrypted [D]. Stream
        credentials are redacted by the library before the mapping is
        returned.
        """
        ...


def to_jsonable(obj: object) -> Any:
    """Convert contract objects to plain JSON data (the schema's input).

    Dataclasses become dicts (events gain their ``"type"`` tag from the
    ``event_type`` ClassVar); aware datetimes become ISO 8601 strings
    (normalized to UTC); enums, mappings, sequences and tuples map to their
    JSON counterparts. Raises ``TypeError`` for anything else, so a consumer
    learns immediately when a non-contract object leaks into a payload.
    """
    if obj is None or isinstance(obj, bool | int | float | str | StrEnum):
        return obj.value if isinstance(obj, StrEnum) else obj
    if isinstance(obj, datetime):
        if obj.tzinfo is None or obj.utcoffset() is None:
            msg = "contract datetimes must be aware (UTC)"
            raise TypeError(msg)
        return obj.astimezone(UTC).isoformat()
    if is_dataclass(obj) and not isinstance(obj, type):
        payload = {f.name: to_jsonable(getattr(obj, f.name)) for f in fields(obj)}
        event_type = getattr(obj, "event_type", None)
        if isinstance(event_type, str):
            payload = {"type": event_type, **payload}
        return payload
    if isinstance(obj, Mapping):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, Sequence | frozenset | set) and not isinstance(obj, str | bytes | bytearray):
        return [to_jsonable(item) for item in obj]
    converter = getattr(obj, "to_jsonable", None)
    if callable(converter):
        return to_jsonable(converter())
    msg = f"object of type {type(obj).__name__} is not part of the contract"
    raise TypeError(msg)


def iter_expected_types() -> Iterator[str]:
    """Every ``"type"`` tag a contract event serialises to (schema/tests helper)."""
    for event_cls in (
        ConnectionChanged,
        StructureChanged,
        AuthRequired,
        TokenChanged,
        TextStateEvent,
        DaytimerEvent,
        WeatherEvent,
        SlotsExhausted,
        OutOfService,
    ):
        yield event_cls.event_type
