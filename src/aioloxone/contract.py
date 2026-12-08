"""The aioloxone session contract: every shape a consumer sees (contract v1).

Source of truth: `docs/contract.md` (contract v1, ruled unreleased on
2026-11-04) and `schema/contract-v1.json`, the language-neutral mirror of the
same shapes. `aioloxone.contract.CONTRACT_VERSION == 1` mirrors that file, and
a document from a newer contract is rejected rather than guessed at.

The contract is three operations and one ordered event stream
(`docs/contract.md` §The three operations): :meth:`MiniserverSession.snapshot`,
the per-uuid ``StateValue`` deliveries plus :class:`SessionEvent` objects, and
:meth:`MiniserverSession.command` / :meth:`MiniserverSession.secured_command`.
The behaviour of those calls — the two-phase bootstrap, the ordering
guarantees, the auth-reason mapping, the close-code policy — belongs to the
transport layer; this module holds the shapes, their guards and the one
serialiser, and nothing else: it imports no ``asyncio``, no ``aiohttp``, no
socket, no clock and no logger, and it never logs (rule 4's discipline,
enforced for this file by ``tests/test_contract.py``).

Every object that leaves the library through a callback or the snapshot is a
frozen dataclass with slots, so a consumer cannot mutate what a later
callback would read. Frozen does not mean hashable: the scalar events
(`StateValue`, `ConnectionChanged`, `StructureChanged`, `AuthRequired`, …)
hash fine, but `Snapshot`, the applied `Structure` and `Control` carry
mapping fields, so ``hash()`` raises ``TypeError`` on them — key your own
registries by the uuid or the event's scalar fields, not by these objects.
"""

from __future__ import annotations

import inspect
import re
import sys
from collections.abc import Awaitable, Callable, Iterator, Mapping
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from datetime import UTC, datetime
from enum import Enum, StrEnum
from functools import cache, partial
from types import MappingProxyType
from typing import Any, ClassVar, Final, Protocol, cast, get_args, runtime_checkable

from aioloxone import redaction
from aioloxone.errors import LoxoneArgumentError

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
    "StructureStore",
    "Target",
    "TextStateEvent",
    "TokenChanged",
    "TokenData",
    "Unsubscribe",
    "VerifySpec",
    "WeatherEntry",
    "WeatherEvent",
    "to_jsonable",
]

#: The contract this build speaks, mirroring `schema/contract-v1.json`.
#: The annotation is the interface snapshot's (`int`), not ``Final[int]``: the
#: committed snapshot is the binding shape and `interface_check.py` compares
#: annotations.
CONTRACT_VERSION: int = 1

#: An unsubscribe handle: a plain callable, safe to call twice (the second
#: call does nothing) — `docs/contract.md` §The three operations.
Unsubscribe = Callable[[], None]

#: A callback that may be sync or async. CG-1, accepted 2026-11-01: the
#: transport awaits what returns an awaitable and never awaits a plain
#: function (`docs/contract.md` §Callback rule); invoking that check is the
#: transport's job, this is the type a consumer may satisfy.
_Callback = Callable[[Any], Any]

#: The serialisation guard for the ``'OP LITERAL'`` mini-language of
#: `docs/contract.md` §State is unknown until confirmed: one operator, one
#: space, one literal (a signed number or a double-quoted string). A predicate
#: outside it cannot be expressed in `schema/contract-v1.json`, so it cannot
#: be expressed here either.
_PREDICATE_RE: Final = re.compile(r"^(==|!=|<=|>=|<|>) (-?\d+(?:\.\d+)?|\"[^\"]*\")$")

#: Fields whose ``None`` means "absent" rather than "null", so a payload keeps
#: the shape it had before the field existed (CG-G10-9, CG-G10-10: a store or
#: a consumer written before them is unchanged).
_ABSENT_IS_HOLES: Final[Mapping[str, frozenset[str]]] = {
    "TokenData": frozenset({"client_uuid", "token_rights"}),
}


class ConnectionState(StrEnum):
    """The only availability vocabulary a consumer sees (`docs/contract.md` §Lifecycle).

    Members and values match the schema enum exactly: ``CLOSED`` is reached
    from ``connect()`` never and from ``close()`` always, and
    ``AUTH_REQUIRED`` means a reauthentication flow, not a retry.
    """

    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    AUTH_REQUIRED = "auth_required"
    CLOSED = "closed"


@dataclass(frozen=True, slots=True, kw_only=True)
class StateValue:
    """One state value as received on the event stream.

    Args:
        value: The reading — a number, or the text of a text state [D].
        ts: Reception time, an aware ``datetime``; naive times would let a
            local-clock bug into a shared payload, so they are refused.
        confirmed: True only after the Miniserver reported this value on the
            event stream [O R4 §2.8] — never set from a command reply.
    """

    value: float | str
    ts: datetime
    confirmed: bool = False

    def __post_init__(self) -> None:
        """Refuse a non-reading value and a naive timestamp (`schema/contract-v1.json` date-time)."""
        if not isinstance(self.value, (str, int, float)) or isinstance(self.value, bool):
            msg = f"StateValue.value must be a float or a str, not {type(self.value).__name__}"
            raise TypeError(msg)
        if not isinstance(self.ts, datetime) or self.ts.tzinfo is None or self.ts.tzinfo.utcoffset(self.ts) is None:
            msg = "StateValue.ts must be an aware UTC datetime, not a naive one"
            raise ValueError(msg)


@runtime_checkable
class Structure(Protocol):
    """The applied structure file, as the contract needs to see it.

    The typed model arrives with the structure layer (`docs/structure.md`);
    the contract only ever asks for the reload marker and the controls, and
    serialises the object through its own ``to_jsonable()`` lean view
    (`structure.md` SR-1.8), which excludes the raw document.
    """

    @property
    def last_modified(self) -> str:
        """Return the reload marker of the applied document [D v17 p. 9].

        Returns:
            The ``lastModified`` marker as the device sent it, ``""` when the
            document carried none.
        """
        ...

    @property
    def controls(self) -> Mapping[str, object]:
        """Return the controls of the applied document, keyed by file-key uuid.

        Returns:
            A mapping of uuid to the typed control object; the contract never
            reads past the uuid.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Snapshot:
    """Everything needed to rebuild a consumer's view after a restart.

    Args:
        structure: The structure the session has applied.
        states: ``{state_uuid: StateValue}``, each carrying its own
            ``confirmed`` flag and reception ``ts``; ``snapshot()`` never goes
            backwards, so these are the last known values
            (`docs/contract.md` §Ordering guarantees 4).
    """

    structure: Structure
    states: Mapping[str, StateValue]


@dataclass(frozen=True, slots=True, kw_only=True)
class VerifySpec:
    """A declarative read-back for a write (`docs/contract.md` §State is unknown until confirmed).

    Args:
        state_uuid: The state to read back.
        predicate: The restricted ``'OP LITERAL'`` mini-language — ``==``,
            ``!=``, ``<``, ``>``, ``<=``, ``>=`` then one space then a signed
            number or a double-quoted string. Nothing else is expressible in
            `schema/contract-v1.json`, so a non-Python implementation verifies
            the same way.
        timeout: Seconds to wait for the predicate; must be positive.
    """

    state_uuid: str
    predicate: str
    timeout: float = 10.0

    def __post_init__(self) -> None:
        """Refuse an empty identity, a predicate outside the mini-language, or a zero timeout."""
        if not self.state_uuid:
            msg = "VerifySpec.state_uuid must not be empty"
            raise ValueError(msg)
        if not self.predicate or not _PREDICATE_RE.fullmatch(self.predicate):
            msg = f"VerifySpec.predicate must be 'OP LITERAL', for example '== 1', got {self.predicate!r}"
            raise ValueError(msg)
        if self.timeout <= 0:
            msg = f"VerifySpec.timeout must be greater than zero, got {self.timeout}"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    """One write to one control (`docs/contract.md` decision 3: the only write path).

    Args:
        uuid: The control's command uuid.
        action: The action word, built by the typed command builders. The
            empty string is a legal action: it is the whole action segment of
            a *cleared* ``TextInput`` — the value itself is the segment, and
            ``""`` is a sendable segment, not "no command"
            (`docs/spec/controls/README.md` §Command construction; [I —
            **LC-A.9-9**] asks firmware to confirm the trailing-slash route).
            A builder that sends nothing returns no command at all; it never
            hands ``""`` to this class as a stand-in for one.
        verify: The read-back to perform, or ``None`` for a write whose result
            is honestly ``verified=None``.
    """

    uuid: str
    action: str
    verify: VerifySpec | None = None

    def __post_init__(self) -> None:
        """Refuse an empty uuid and an action that is not text.

        The action is a *string segment*: the empty one is legal (a cleared
        TextInput travels exactly that way), ``None``, a boolean and a number
        are not, and letting them through would fail much later inside the
        command builder with a bare ``TypeError`` (finding P.11b-4).

        The refusal names the input's *type* and nothing else: a command may
        be meant for a secured write, and the rejected value can carry a code
        or a token that must not reach a log line through the exception text
        (review P.11b item 1).
        """
        if not self.uuid:
            msg = "Command.uuid must not be empty"
            raise ValueError(msg)
        if not isinstance(self.action, str):
            msg = f"Command.action must be text, got {type(self.action).__name__}"
            raise LoxoneArgumentError(msg, reason="argument_out_of_range")


@dataclass(frozen=True, slots=True, kw_only=True)
class CommandResult:
    """The reply to one command.

    Args:
        code: The LL ``Code`` of the reply [D].
        value: The reply value, when the reply carried one.
        verified: ``None`` when no read-back was requested or the control has
            no state to read back; otherwise whether the read-back satisfied
            :attr:`VerifySpec.predicate`. A ``Code 200`` reply never proves the
            write worked [O R4 §2.8] — this field is the honest answer.
    """

    code: int
    value: str | None
    verified: bool | None = None


#: What :class:`TokenData` shows in its ``repr``: every field except the token value.
_TOKEN_DATA_REPR_SHOWN: Final[frozenset[str]] = frozenset(
    {"valid_until", "hash_alg", "unsecure_password", "token_rights", "client_uuid"}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenData:
    """The persistable token — with no password field, deliberately.

    Args:
        token: The token value. It is a secret: :meth:`__repr__` shows ``***``
            and it never enters a log line.
        valid_until: Loxone seconds since 2009-01-01 UTC [D].
        hash_alg: The hash algorithm the token was issued for.
        unsecure_password: The ``unsecurePass`` **flag** from ``getjwt`` [D],
            not a credential.
        token_rights: The raw ``tokenRights`` bitmap of the ``getjwt`` reply
            [D v16 p. 16-17, p. 30], kept **undecoded**: the document names
            the bits that gate access, and no rule in the library needs one,
            so none is invented and none is interpreted (CG-G10-9).
        client_uuid: The client identity the token was issued for, the 16-byte
            id in Loxone's 8-4-4-16 printed form (`auth.md` §4.1). It is a
            per-session value, persisted with the token (CG-G10-10).
    """

    token: str
    valid_until: int
    hash_alg: str
    unsecure_password: bool = False
    token_rights: int | None = None
    client_uuid: str | None = None

    def __repr__(self) -> str:
        """Render the token as ``'***'``: the value stays in the data, never in text."""
        return redaction.hidden_repr(self, _TOKEN_DATA_REPR_SHOWN)

    def to_mapping(self) -> dict[str, object]:
        """Return the token-store form: the four shipped keys, plus what is present.

        Returns:
            A plain dict. ``token_rights`` and ``client_uuid`` are omitted when
            absent, so a store written before CG-G10-9/10 exists is unchanged
            and never gains a guessed value.
        """
        out: dict[str, object] = asdict(self)
        if self.token_rights is None:
            del out["token_rights"]
        if self.client_uuid is None:
            del out["client_uuid"]
        return out

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> TokenData:
        """Rebuild a token from its token-store form.

        Args:
            data: The dict a token store persisted.

        Returns:
            The token; absent optional fields come back as ``None``, never as
            an invented value.

        Raises:
            ValueError: If a required key is missing — a store is never
                guessed at.
            TypeError: If any key carries a type the contract does not carry.
        """
        token = _required(data, "token", str)
        valid_until = _required(data, "valid_until", int)
        hash_alg = _required(data, "hash_alg", str)
        unsecure = data.get("unsecure_password", False)
        if not isinstance(unsecure, bool):
            msg = f"TokenData.unsecure_password must be a bool, got {type(unsecure).__name__}"
            raise TypeError(msg)
        rights = data.get("token_rights")
        if rights is not None and (not isinstance(rights, int) or isinstance(rights, bool)):
            msg = f"TokenData.token_rights must be an int or absent, got {type(rights).__name__}"
            raise TypeError(msg)
        client = data.get("client_uuid")
        if client is not None and not isinstance(client, str):
            msg = f"TokenData.client_uuid must be a str or absent, got {type(client).__name__}"
            raise TypeError(msg)
        return cls(
            token=token,
            valid_until=valid_until,
            hash_alg=hash_alg,
            unsecure_password=unsecure,
            token_rights=rights,
            client_uuid=client,
        )


@runtime_checkable
class StructureStore(Protocol):
    """The persistent structure cache — one seam, like ``token_store``.

    A stored document is project data: never logged, never handed to a
    shareable payload except through the redaction hook
    (`docs/contract.md` §Lifecycle).
    """

    async def load(self) -> tuple[bytes, str] | None:
        """Return ``(body, last_modified marker)``, or ``None`` when nothing is stored.

        Returns:
            The cached document and its marker, or ``None``.
        """
        ...

    async def save(self, body: bytes, last_modified: str) -> None:
        """Store the document and the marker it was fetched with.

        Args:
            body: The structure file bytes.
            last_modified: The marker to compare before re-downloading [D].
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectionChanged:
    """A lifecycle transition (`docs/contract.md` §Events).

    Args:
        state: The state the session moved to.
        reason: Machine-readable cause, when one is known.
        close_code: The websocket close code that caused it, when a close did
            [D, the 4003-4008 table].
    """

    state: ConnectionState
    reason: str | None = None
    close_code: int | None = None

    event_type: ClassVar[str] = "connection"


@dataclass(frozen=True, slots=True, kw_only=True)
class StructureChanged:
    """The structure file changed on the Miniserver [D].

    Args:
        last_modified: The new reload marker; the event precedes any state of
            a newly-appearing control (`docs/contract.md` §Ordering
            guarantees 3).
    """

    last_modified: str

    event_type: ClassVar[str] = "structure_changed"


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthRequired:
    """Stored credentials or the token can no longer work.

    Args:
        reason: One of the contract's four — ``invalid-credentials``,
            ``token-invalid``, ``user-blocked``, ``user-disabled`` — reached
            only from the mapping of `auth.md` §8.4. Every other auth failure
            is a connection-class failure, never a reauthentication request.
    """

    reason: str

    event_type: ClassVar[str] = "auth_required"


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenChanged:
    """A token was issued or refreshed: persist it now.

    Args:
        token: The new token. Never emitted on close, never carries a password.
    """

    token: TokenData

    event_type: ClassVar[str] = "token_changed"


@dataclass(frozen=True, slots=True, kw_only=True)
class TextStateEvent:
    """A text-state table entry, binary identifier 3 [D].

    Args:
        uuid: The control the text belongs to.
        icon_uuid: The icon state's uuid.
        text: The text — a credential-bearing text state arrives already
            redacted with ``[redacted]``, never raw (`docs/contract.md`
            §Ordering guarantees 5).
    """

    uuid: str
    icon_uuid: str
    text: str

    event_type: ClassVar[str] = "text_state"


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerEntry:
    """One daytimer timer, identifier 4 [D, v16 p. 22].

    Args:
        mode: The mode the entry applies to.
        from_minutes: Start, minutes since local midnight.
        to_minutes: End, minutes since local midnight.
        need_activate: The documented activation flag, kept raw.
        value: The value the timer drives.
    """

    mode: int
    from_minutes: int
    to_minutes: int
    need_activate: int
    value: float


@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerEvent:
    """A daytimer table entry, identifier 4 [D].

    Args:
        uuid: The control the table belongs to.
        default_value: The value outside every timer.
        entries: The timers, in the order the table carried them.
    """

    uuid: str
    default_value: float
    entries: tuple[DaytimerEntry, ...]

    event_type: ClassVar[str] = "daytimer"


@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherEntry:
    """One weather forecast entry [D v16 p. 22-23].

    Args:
        timestamp_raw: The raw int32 as it arrived. Its epoch is unverified —
            verification debt 4, ``LC-A.3-3`` — so no conversion is guessed
            here and none is asserted by the tests.
        weather_type: Loxone weather type code.
        wind_direction: Degrees.
        solar_radiation: Raw radiation reading.
        relative_humidity: Percent.
        temperature: Degrees as the device unit says.
        perceived_temperature: Degrees.
        dew_point: Degrees.
        precipitation: Millimetres.
        wind_speed: Metres per second.
        barometric_pressure: Hectopascals.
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
    """A weather table entry, identifier 7 [D].

    Weather exists only with an active weather subscription [D], so the
    bootstrap never waits for this event.

    Args:
        uuid: The weather server's uuid.
        last_update: When the device last updated the table.
        entries: The forecast entries, oldest first.
    """

    uuid: str
    last_update: datetime
    entries: tuple[WeatherEntry, ...]

    event_type: ClassVar[str] = "weather"


@dataclass(frozen=True, slots=True, kw_only=True)
class SlotsExhausted:
    """No event slot, or the connection limit is reached [D].

    Args:
        code: Close 4008 (no event slot free) or HTTP/LL 901 (maximum
            concurrent connections). Informational: the supervisor keeps
            trying, and a repair hint for the consumer.
    """

    code: int

    event_type: ClassVar[str] = "slots_exhausted"


@dataclass(frozen=True, slots=True, kw_only=True)
class OutOfService:
    """The Miniserver announced a restart, identifier 5 [D].

    Reconnect with backoff; do not reauthenticate.
    """

    event_type: ClassVar[str] = "out_of_service"


#: Everything ``subscribe_events`` delivers: the nine tags of
#: `schema/contract-v1.json` `$defs/Events`, in that order.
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
class Target:
    """The resolved target the session dialled (`docs/contract.md` §Target).

    A consumer that must build a URL to the same device — an intercom stream,
    a still image — builds it from this record and from nothing else, so a
    hard-coded domain, the constructor's host string or a journalled address
    cannot become the answer. Refreshed every pass.

    Every member is project or personal data (`structure.md` SR-7.5: the
    addresses and the serial): the record is safe to hold and to hand to a
    hostname builder, and :func:`to_jsonable` refuses it unredacted — only
    ``redact=True`` (or :func:`aioloxone.redaction.redacted_payload`) produces
    a payload of it.

    Args:
        host: The adopted host, in the form the session dials.
        port: The adopted port.
        serial: The device serial as the API-key probe's ``snr`` carries it
            verbatim — hex/MAC text (owner ruling of 2026-11-10,
            ``docs/spec/contract-pending.md``); ``None`` when the pass
            resolved none. Hidden from the ``repr`` — like every member here —
            because a held record reaches ``%r`` logs and pytest assertion
            diffs, and the serial never may (transport §9.2).
        cloud_domain: The adopted DataCenter domain; ``None`` for a local target.
    """

    host: str
    port: int
    serial: str | None = field(default=None, repr=False)
    cloud_domain: str | None = None

    def __repr__(self) -> str:
        """Name the four members and print none of them (SR-7.5).

        The record is held, reaches ``%r`` logs and pytest assertion diffs,
        and every member is an address or the serial — so the hiding is
        total here, where the payload path marks all four too.
        """
        return redaction.hidden_repr(self, ())


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionStats:
    """The session counters a consumer may show, all zeroed at rest.

    Args:
        messages_in: Frames received.
        messages_out: Frames sent.
        bytes_in: Payload bytes received.
        bytes_out: Payload bytes sent.
        reconnects: Reconnect passes taken.
        refresh_failures: Token refreshes that failed.
        seconds_since_keepalive: ``None`` when no keepalive has been seen.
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
    """What a session does, not how you build one (`docs/contract.md`).

    Construction — the injected ``aiohttp.ClientSession``, host, credentials,
    ``ssl``, ``token_store``, ``structure_store`` — is the transport layer's
    signature; this protocol is what a consumer may rely on at runtime. A
    session is built once per device and never re-opened by hand: the
    supervisor owns reconnection, token refresh, the keepalive watchdog and
    state re-sync, and a consumer never sees a raw socket error.
    """

    @property
    def state(self) -> ConnectionState:
        """Return the lifecycle state the consumer may show.

        Returns:
            The current :class:`ConnectionState`.
        """
        ...

    @property
    def structure(self) -> Structure:
        """Return the structure the session has applied.

        Readable as soon as :meth:`connect` returns, and always the structure
        a :class:`StructureChanged` announces (`docs/contract.md`
        §`StructureChanged`).

        Returns:
            The applied structure.
        """
        ...

    @property
    def stats(self) -> SessionStats:
        """Return the session counters.

        Returns:
            The counters since the session was built.
        """
        ...

    @property
    def token_rights(self) -> int | None:
        """Return the current token's raw ``tokenRights`` bitmap [D].

        Returns:
            The undecoded value, or ``None`` before the first token. No rule in
            the library keys on its bits (CG-G10-9).
        """
        ...

    @property
    def https_status(self) -> int | None:
        """Return the probe's ``httpsStatus`` readout [O R4 §2.1].

        Returns:
            ``1`` when TLS is available, ``2`` when the certificate expired,
            ``None`` when the probe carried nothing. A readout for a repair
            flow: the TLS decision stays the constructor's ``ssl`` choice.
        """
        ...

    @property
    def target(self) -> Target:
        """Return the resolved target the session dialled.

        Returns:
            The per-pass :class:`Target`: no credential, no token, and the only
            way a consumer learns the adopted cloud domain.
        """
        ...

    async def connect(self) -> None:
        """Bootstrap once: probe, key exchange, authentication, the structure.

        Raises:
            LoxoneAuthError: Credentials or the stored token were refused.
            LoxoneConnectionError: The device is unreachable, or the
                configuration cannot be parsed (``reason="configuration"``).

        After a raise nothing keeps running. ``connect()`` sends no
        ``enablebinstatusupdate``, delivers nothing to any subscriber and
        emits no :class:`ConnectionChanged`.
        """
        ...

    async def start_updates(self) -> None:
        """Arm the push stream: ``enablebinstatusupdate``, then the first ``CONNECTED``.

        Raises:
            LoxoneConnectionError: The first pass failed after arming, which
                ends the session as :meth:`connect` does.

        Idempotent, and once called every later reconnect pass re-arms itself;
        ``close()`` does not un-latch it and calling it on a closed session is
        refused. A session that never got this call stays ``CONNECTING`` with
        :meth:`snapshot` returning ``None` — the documented no-information
        branch, not an error (CG-G10-1, CG-G10-2).
        """
        ...

    async def close(self) -> None:
        """Close the session: idempotent, and it latches — a closed session stays closed."""
        ...

    def snapshot(self) -> Snapshot | None:
        """Return the current structure and states.

        Returns:
            The :class:`Snapshot`, or ``None`` before the first
            :class:`ConnectionChanged` of the pass
            (`docs/contract.md` §Ordering guarantees 1).
        """
        ...

    def subscribe(self, uuid: str, cb: Callable[[StateValue], None | Awaitable[None]]) -> Unsubscribe:
        """Receive every value for one uuid, in the order the device sent them.

        Args:
            uuid: The state uuid.
            cb: Called in the event loop; may be sync or async (CG-1), must not
                block, and must not mutate what it receives. An exception it
                raises is logged redacted by the transport and never ends the
                session or stops delivery to other subscribers.

        Returns:
            An unsubscribe handle; calling it twice is allowed.
        """
        ...

    def subscribe_events(self, cb: Callable[[SessionEvent], None | Awaitable[None]]) -> Unsubscribe:
        """Receive everything that is not a per-uuid state value.

        Args:
            cb: Called in the event loop with a :class:`SessionEvent`; sync or
                async (CG-1).

        Returns:
            An unsubscribe handle.
        """
        ...

    def subscribe_connection(self, cb: Callable[[ConnectionChanged], None | Awaitable[None]]) -> Unsubscribe:
        """Receive the lifecycle transitions — a filtered view of :meth:`subscribe_events`.

        Args:
            cb: Called in the event loop with a :class:`ConnectionChanged`;
                sync or async (CG-1).

        Returns:
            An unsubscribe handle.
        """
        ...

    def subscribe_structure_changed(self, cb: Callable[[StructureChanged], None | Awaitable[None]]) -> Unsubscribe:
        """Receive structure reloads — a filtered view of :meth:`subscribe_events`.

        Args:
            cb: Called in the event loop with a :class:`StructureChanged`; sync
                or async (CG-1).

        Returns:
            An unsubscribe handle.
        """
        ...

    async def command(self, cmd: Command) -> CommandResult:
        """Send one command and return the reply.

        Args:
            cmd: The write, with its optional read-back.

        Returns:
            The reply; ``verified`` says what the read-back proved, and
            ``Code 200`` alone proves nothing [O R4 §2.8].

        Raises:
            LoxoneUnsupportedError: The control is marked ``isSecured`` —
                ``reason="secured-control"``, raised before anything is sent,
                never downgraded (CG-G10-4).
            LoxoneLockedError: The control is ``jLocked`` or read-only.
            LoxoneCommandRejected: The reply carried a non-success ``Code``.
            LoxoneTimeoutError: No reply arrived in time.
        """
        ...

    async def secured_command(self, cmd: Command, code: str) -> CommandResult:
        """Send one command for a control the project marked ``isSecured`` [D].

        Args:
            cmd: The write.
            code: The visualisation password. It never enters a log line, a
                ``repr``, a :class:`CommandResult` or a diagnostic.

        Returns:
            The reply, verified the same way :meth:`command` verifies.

        Raises:
            LoxoneSecuredCodeError: The code was wrong.
            LoxoneCommandRejected: Another non-success ``Code``.
            LoxoneTimeoutError: No release inside the secured-command window.
            LoxoneLockedError: The control is locked — before anything is sent.
            LoxoneConnectionError: No open pass.
        """
        ...

    async def secured_details(self, uuid: str) -> Mapping[str, Any]:
        """Read one control's ``securedDetails`` [D] (owner decision 1 of 2026-11-01).

        Args:
            uuid: The control's uuid.

        Returns:
            The details as a mapping. The result is never logged, never
            serialised by :func:`to_jsonable`, and never cached beyond the
            session.
        """
        ...

    async def fetch_file(self, path: str) -> tuple[bytes, str]:
        """Fetch one **finite** device file over the HTTP token form (`docs/contract.md`).

        A ``camimage/{uuidAction}/{timestamp}`` bell picture or an intercom
        still [D], over the session's adopted base and the HTTP token form. A
        body above ``MAX_FETCH_BYTES`` is refused before it is read. The URL
        carries the auth form, so neither it nor ``path`` is ever logged; the
        log line is the route word and the byte count (transport §9.1). Whether
        every generation serves these non-``/jdev`` routes with that form is
        unobserved (**LC-F.12-5**).

        Args:
            path: The device file path.

        Returns:
            The ``(body, content_type)`` pair.

        Raises:
            LoxoneConnectionError: No resolved target, or the device is unreachable.
            LoxoneAuthError: The token form was refused.
            LoxoneProtocolError: ``reason="oversize-body"``, above the read bound.
        """
        ...

    async def sys_info(self) -> str:
        """Return the raw ``/jdev/sys/info`` text [O R4 §2.12] (`docs/contract.md`).

        Rides the file family's HTTP token form (a plain ``jdev/sys/getkey``,
        then ``?autht=``) — the owner decision of 2026-11-20, pinned by
        **LC-L.1-1**. Parsing, the size cap and BOM handling belong to the
        structure/control layer, not here, and nothing in the library polls it.

        Returns:
            The diagnostics text exactly as served.

        Raises:
            LoxoneConnectionError: No resolved target, or the device is unreachable.
            LoxoneAuthError: The route refused.
        """
        ...


def iter_expected_types() -> Iterator[str]:
    """Yield the contract's event type tags, in schema order.

    The corpus loader pins its expected-event vocabulary to this list so the
    enum cannot drift from `schema/contract-v1.json` unnoticed; the pinning
    test reads the schema file itself.

    Returns:
        An iterator over the nine ``"type"`` tags of ``$defs/Events``.
    """
    return iter(_EVENT_TAGS)


#: The nine tags in `schema/contract-v1.json` order, read off the
#: :data:`SessionEvent` union itself: the union is the one place the nine
#: event classes are listed, so the vocabulary cannot drift from it.
_EVENT_TAGS: Final[tuple[str, ...]] = tuple(event.event_type for event in get_args(SessionEvent.__value__))


def _required(data: Mapping[str, Any], name: str, kind: type) -> Any:
    """Read one required key out of a stored mapping.

    Args:
        data: The stored mapping.
        name: The key.
        kind: The type it must carry.

    Returns:
        The value.

    Raises:
        ValueError: If a required key is absent — a token store is never
            guessed at.
        TypeError: If a required key carries another type.
    """
    if name not in data:
        msg = f"TokenData.from_mapping: missing required key {name!r}"
        raise ValueError(msg)
    value = data[name]
    if not isinstance(value, kind) or (isinstance(value, bool) and kind is not bool):
        msg = f"TokenData.from_mapping: {name!r} must be a {kind.__name__}, got {type(value).__name__}"
        raise TypeError(msg)
    return value


def to_jsonable(obj: object, *, redact: bool | None = None) -> Any:
    """Convert contract objects to plain JSON data (`docs/contract.md` §Serialisation).

    Dataclasses become dicts and events gain their ``"type"`` tag; aware
    datetimes become ISO 8601 UTC strings — or, when converting one that hugs
    the datetime range ends to UTC would leave that range, ISO 8601 strings
    in their own offset, which the schema accepts; unredacted, an object
    outside the contract that contributes its own lean ``to_jsonable()`` view
    is asked for it **before** anything is walked (`structure.md` SR-1.8), so a parsed
    structure publishes what it says it publishes and never its raw document;
    under ``redact=True`` no view is asked: only the library's own record
    classes, by identity, are published by their declared fields, and a
    consumer's subclass, dataclass, ``to_jsonable()`` or non-built-in scalar
    or container is refused (fix rounds P.5d and P.5e);
    anything outside the contract raises :class:`TypeError` rather than
    serialising to garbage. Every output validates against
    `schema/contract-v1.json`, and the field names are the Python field names,
    snake_case.

    One asymmetry to know before calling it on a part instead of the whole:
    ``to_jsonable(structure)`` leaves the raw document out and serialises in
    either mode (unredacted through its lean view, redacted by its fields);
    a bare ``to_jsonable(control)`` has no lean view, so the walk reaches
    its ``details`` and refuses the call unredacted — the same refusal the
    whole-document rule makes everywhere (CG-G10-6). Pass ``redact=True``
    for a single control, or take the control out of a structure view.

    Args:
        obj: A contract object, an event, a snapshot, a structure, or plain
            JSON data.
        redact: CG-3, accepted 2026-11-01: ``None`` or ``False`` keeps today's
            output, ``True`` replaces every personal and secret value with
            ``[redacted]`` using the one rule set in :mod:`aioloxone.redaction`
            and leaves the whole-document blocks out. The recorder in
            :mod:`aioloxone.testing` and the integration's diagnostics export
            always pass ``True`` and never reach the unredacted path.

    Returns:
        Plain JSON data: dicts, lists, strs, ints, floats, bools and ``None``.

    Raises:
        TypeError: If ``obj`` is not part of the contract — including a naive
            ``datetime``, a ``set`` or ``frozenset`` (CG-2: their order is not
            deterministic, so a payload built from one is not reproducible),
            ``bytes``, and a whole-document block such as ``Structure.raw`` or
            a control's ``details``, which is never serialised (CG-G10-6).
    """
    return _convert(obj, redact=bool(redact), owner="", container="")


class _Unset:
    """Sentinel: this node is not a scalar, so the walk continues."""

    def __repr__(self) -> str:  # pragma: no cover - debugging aid only
        """Return a fixed name; the sentinel carries no state."""
        return "_NOT_A_SCALAR"


_NOT_A_SCALAR: Final = _Unset()


def _convert(node: object, *, redact: bool, owner: str, container: str, entries: bool = False) -> Any:
    """Convert one node of the payload; the single walk of :func:`to_jsonable`.

    Args:
        node: The value to convert.
        redact: Whether marked values become the marker.
        owner: The redaction owner in force, from the class or the containing key.
        container: The field or key that led here, used for marked containers.
        entries: Whether a mapping here is a typed record's mapping field, whose
            keys are data (state names, uuids) rather than field names.

    Returns:
        Plain JSON data.

    Raises:
        TypeError: For anything outside the contract's shapes.
    """
    if redact and container and redaction.is_marked(owner, container):
        # One marker for the whole value: a marked field is marked whatever shape
        # it carries, and publishing part of an unexpected shape would leak it.
        return redaction.REDACTION_MARKER
    if redact:
        _refuse_custom_type(node)
    scalar = _convert_scalar(node)
    if scalar is not _NOT_A_SCALAR:
        return scalar
    if isinstance(node, Mapping):
        return _convert_mapping(node, redact=redact, owner=owner, container=container, entries=entries)
    if isinstance(node, (tuple, list)):
        return [_convert(item, redact=redact, owner=owner, container=container) for item in node]
    return _convert_object(node, redact=redact, owner=owner, container=container)


def _convert_object(node: object, *, redact: bool, owner: str, container: str) -> Any:
    """Convert an object: its own lean view, then its fields, then refuse.

    That order is the unredacted walk. The shareable walk (``redact=True``)
    never asks a view: :func:`_convert_owned_record` publishes the library's
    own records by their declared fields and refuses everything else.

    An object that says how it is published is asked **first**, before anything
    of it is walked: a parsed structure or a control carries the raw document,
    sets and unparsable details on purpose, and its lean view is the promise
    about what leaves the library (`structure.md` SR-1.8). Asking it later made
    a snapshot of a real parsed structure unserialisable, because the members
    the view exists to leave out were reached before the view was.

    Args:
        node: The object reached by the walk.
        redact: Whether marked values become the marker.
        owner: The redaction owner in force.
        container: The field or key that led here.

    Returns:
        Plain JSON data.

    Raises:
        TypeError: For anything outside the contract's shapes, including a
            ``to_jsonable()`` that returns the object itself.
    """
    if redact:
        return _convert_owned_record(node)
    lean = _own_lean_view(node)
    if lean is not None:
        view = lean()
        if view is node:
            _refuse_self_view(type(node).__name__)
        return _convert(view, redact=redact, owner=owner, container=container)
    if is_dataclass(node) and not isinstance(node, type):
        return _convert_dataclass(node, redact=redact)
    return _refuse_foreign(node)


def _convert_owned_record(node: object) -> Any:
    """Convert an object for the shareable payload: the library's own records only.

    Fail-closed and schema-driven (fix round P.5d): under ``redact=True`` the
    walk publishes a record only when its exact class is one of this
    library's own dataclasses with a registered owner, field by declared
    field — never through a ``to_jsonable()``, because a view's plain dicts
    have lost the class the allow-list and the floor judge. A consumer's
    subclass of a registered record, a dataclass of its own and any object
    offering its own lean view is refused whole, naming only its class: a
    subclass can substitute, filter or add any value, and nothing short of
    the declared fields says which.

    Args:
        node: The object reached by the redacted walk.

    Returns:
        The record's redacted payload.

    Raises:
        TypeError: For anything that is not one of the library's own
            registered record types.
    """
    cls = type(node)
    record = is_dataclass(node) and not isinstance(node, type)
    if record and cls in _library_records():
        return _convert_dataclass(node, redact=True)
    if record and redaction.refuses_serialisation(redaction.owner_of(node)):
        _refuse_never_serialised(cls.__name__)
    if record or _declares_lean_view(cls):
        _refuse_unregistered(cls.__name__)
    return _refuse_foreign(node)


#: The exact built-in types the shareable walk publishes as data (fix round
#: P.5e): JSON's scalars and containers, an aware ``datetime``, and the
#: read-only dict view the parser hands out. A subclass of any of them —
#: a ``str`` with a view, a ``dict`` that filters, a foreign ``Mapping`` —
#: is not on this list and is refused before any of its data is read.
_PLAIN_TYPES: Final[frozenset[type]] = frozenset(
    {type(None), bool, int, float, str, dict, list, tuple, MappingProxyType, datetime}
)

#: Exact built-ins the walk refuses with their own message further down
#: (CG-2's sets, undecoded bytes); they pass the type check unchanged so
#: their refusal still says why.
_OWN_REFUSAL_TYPES: Final[frozenset[type]] = frozenset({bytes, bytearray, memoryview, set, frozenset})

#: The built-in bases whose subclasses the shareable walk would otherwise
#: publish as plain data.
_DATA_BASES: Final[tuple[type, ...]] = (str, int, float, datetime, Mapping, list, tuple)


def _refuse_custom_type(node: object) -> None:
    """Refuse, under ``redact=True``, a value whose exact type is not one the walk knows.

    The threat model (`docs/contract.md` §Serialisation): redaction protects
    against **accidental** exposure of what flows through the library's own
    types and documented paths; it is not a sandbox against consumer code
    written to defeat it. Within that, the check is fail-closed and cheap: it
    reads only ``type(node)``, so no consumer method, property or
    ``__getitem__`` runs before the refusal, and the refusal names only the
    class.

    Args:
        node: A value the shareable walk is about to publish.

    Raises:
        TypeError: For a subclass of a built-in scalar or container — a
            ``@dataclass`` one too: the decorator is what let a dataclass
            ``dict``, ``list``, ``tuple``, ``str`` or ``Mapping`` past this
            check and into the built-in data paths (fix round L.8) — or an
            object declaring its own ``to_jsonable`` that is not one of the
            library's records. A dataclass that is neither falls through to
            :func:`_convert_owned_record`, which refuses it with the record or
            contract message.
    """
    cls = type(node)
    if cls in _PLAIN_TYPES or cls in _OWN_REFUSAL_TYPES or cls in _library_records() or cls in _library_enums():
        return
    if issubclass(cls, _DATA_BASES) or _declares_lean_view(cls):
        _refuse_unregistered(cls.__name__)


@cache
def _library_records() -> frozenset[type]:
    """Return the library's own record classes: the registry, by class identity.

    A record is registered only when ``type(obj)`` **is** one of these class
    objects (fix round P.5e) — never by its module name or any other label a
    class can carry. The contract's own dataclasses, the structure model's
    records, every registered control type with the two control classes
    outside that table (the central base and the light-controller circuit
    view), and the address and crypto
    records whose debug reprs hide fields. The secured-details records are not
    here: they are refused in every mode by owner.

    Imported on first use because those modules import this one.
    """
    from aioloxone.controls import CONTROL_TYPES  # noqa: PLC0415 - controls imports this module
    from aioloxone.controls.lighting import LightControllerSwitch  # noqa: PLC0415 - see above
    from aioloxone.controls.security import NfcAccessEvent  # noqa: PLC0415 - see above
    from aioloxone.controls.shading import Central  # noqa: PLC0415 - see above
    from aioloxone.controls.system import MessageCenter  # noqa: PLC0415 - see above
    from aioloxone.protocol.crypto import Salt, SessionKey  # noqa: PLC0415 - protocol imports this module
    from aioloxone.structure.locks import Restrictions  # noqa: PLC0415 - see above
    from aioloxone.structure.model import (  # noqa: PLC0415 - see above
        Category,
        Control,
        CurrentUser,
        GlobalStates,
        MessageCenterEntry,
        MsInfo,
        Room,
        StatisticInfo,
        StatisticOutput,
        Structure,
        WeatherServerInfo,
    )
    from aioloxone.structure.units import FormatInfo  # noqa: PLC0415 - see above
    from aioloxone.transport.cloud import DialTarget  # noqa: PLC0415 - transport imports this module
    from aioloxone.transport.http import ApiKeyInfo  # noqa: PLC0415 - see above

    return frozenset(
        {
            *_CONTRACT_RECORDS,
            *CONTROL_TYPES.values(),
            ApiKeyInfo,
            Category,
            Central,
            Control,
            CurrentUser,
            DialTarget,
            FormatInfo,
            GlobalStates,
            LightControllerSwitch,
            MessageCenter,
            MessageCenterEntry,
            MsInfo,
            NfcAccessEvent,
            Restrictions,
            Room,
            Salt,
            SessionKey,
            StatisticInfo,
            StatisticOutput,
            Structure,
            WeatherServerInfo,
        }
    )


@cache
def _library_enums() -> frozenset[type]:
    """Return the enums defined beside the registered records, by class identity.

    A record's field may hold one of the library's enums (a temperature
    unit, a Miniserver generation, a hash algorithm); its value is fixed in
    the library's code. The enums are read from the namespaces of the modules
    that define the registered records, so only the class object defined
    there counts.
    """
    found: set[type] = set()
    for record in _library_records():
        module = sys.modules[record.__module__]
        found.update(
            value
            for value in vars(module).values()
            if isinstance(value, type) and issubclass(value, Enum) and value.__module__ == module.__name__
        )
    return frozenset(found)


def _declares_lean_view(cls: type) -> bool:
    """Return whether ``cls`` declares a ``to_jsonable`` of any kind, without running it.

    :func:`inspect.getattr_static` reads the class dictionaries only: a
    property, a descriptor or a ``__getattr__`` is never executed by asking
    (fix round P.5e — a descriptor that raised put its message, and the value
    in it, into the refusal).
    """
    return inspect.getattr_static(cls, "to_jsonable", _NO_LEAN_VIEW) is not _NO_LEAN_VIEW


#: Marks an absent ``to_jsonable`` for :func:`inspect.getattr_static`, so an
#: explicit ``to_jsonable = None`` on a class counts as a declaration (review L.8).
_NO_LEAN_VIEW: Final = object()


def _own_lean_view(node: object) -> Callable[[], object] | None:
    """Return the node's own ``to_jsonable()`` when it contributes one.

    Only a plain function defined on the node's class counts, found without
    running anything (:func:`inspect.getattr_static`): a property or another
    descriptor spelled ``to_jsonable`` is not a view and is never executed by
    the lookup, so the object is refused as outside the contract instead
    (fix round P.5e). That refusal covers a dataclass too (fix round L.8):
    answering "no view" let the walk fall back to the dataclass's fields and
    publish what the declared view exists to keep out, in the unredacted mode.

    Args:
        node: The object reached by the walk.

    Returns:
        The bound method, or ``None`` when the object has no view of its own.
        The contract's own shapes are excluded, by class identity: their
        field names are the schema's field names, so they are walked by
        :func:`_convert_dataclass` and a ``to_jsonable`` added to one of them
        could not bypass the shape `schema/contract-v1.json` pins.

    Raises:
        TypeError: For an object that declares a ``to_jsonable`` the lookup
            cannot call, which is not a view and has no payload either.
    """
    cls = type(node)
    if cls in _CONTRACT_RECORDS:
        return None
    view = inspect.getattr_static(cls, "to_jsonable", _NO_LEAN_VIEW)
    if inspect.isfunction(view):
        return cast("Callable[[], object]", partial(view, node))
    if view is not _NO_LEAN_VIEW:
        _refuse_foreign(node)
    return None


def _convert_scalar(node: object) -> Any:
    """Return the JSON scalar ``node`` already is, or :data:`_NOT_A_SCALAR`.

    Args:
        node: The value to classify.

    Returns:
        ``node`` when it is a JSON scalar — including an aware ``datetime``,
        published as an ISO 8601 UTC string, or as an ISO 8601 string in its
        own offset when converting it to UTC would leave the datetime range —
        otherwise the sentinel that tells :func:`_convert` to keep walking.

    Raises:
        TypeError: For a naive ``datetime``, which cannot become an ISO 8601 UTC
            string without inventing an offset, and for ``bytes``, which the
            contract never publishes.
    """
    if isinstance(node, StrEnum):
        return str(node)
    if node is None or isinstance(node, (bool, int, float, str)):
        return node
    if isinstance(node, datetime):
        if node.tzinfo is None or node.tzinfo.utcoffset(node) is None:
            msg = "to_jsonable: a naive datetime would publish a local-clock reading; pass an aware UTC one"
            raise TypeError(msg)
        try:
            return node.astimezone(UTC).isoformat()
        except OverflowError:
            # An aware datetime hugging the range ends can convert to a UTC
            # instant outside the datetime range; its own offset's ISO 8601
            # stays schema-valid, so publish that instead of overflowing.
            return node.isoformat()
    if isinstance(node, (bytes, bytearray, memoryview)):
        msg = "to_jsonable: undecoded bytes are not part of the contract; decode them at the protocol layer"
        raise TypeError(msg)
    return _NOT_A_SCALAR


def _convert_mapping(
    node: Mapping[Any, Any], *, redact: bool, owner: str, container: str, entries: bool = False
) -> dict[str, Any]:
    """Convert a mapping, honouring marked containers and leaving raw blocks out.

    The keys of a typed record's mapping field (``entries``) and of a section
    that holds keyed entries (:func:`redaction.holds_entries`) are identities,
    not field names: every value stays under the owner already in force, so a
    key spelled like another owner cannot drop that owner's marks (fix round
    P.5c), and a state named like a marked field keeps its uuid.

    Only a **typed** record's mapping field is judged before the raw-block
    and whole-section rules: its class says what its values are. A plain
    document — a raw recording, a caller's dict — carries no class, so an
    entry keyed ``mediaServer`` is still the whole media-server section and
    an entry keyed ``raw`` or ``details`` is still left out (fix round P.5e:
    the P.5d shortcut published the private hosts of a raw document).
    """
    if redact and container and redaction.mapping_values_are_marked(container):
        return {_json_key(key, redact=True): redaction.REDACTION_MARKER for key in node}
    keyed_entries = entries or redaction.holds_entries(container)
    out: dict[str, Any] = {}
    for key, value in node.items():
        name = _json_key(key, redact=redact)
        if redact and entries:
            # A typed field's entry key is data — a uuid, a file key, a state
            # name — so it is judged before the raw-block and whole-section
            # rules, which are about field names (fix round P.5d: a parsed
            # control filed under ``mediaServer`` stays a control).
            out[name] = _convert(value, redact=True, owner=owner, container="")
            continue
        if redaction.is_raw_block(owner, name):
            if not redact:
                _refuse_raw(key)
            continue
        if redact and redaction.is_personal_section(name):
            out[name] = _mark_every_leaf(value)
            continue
        if keyed_entries:
            out[name] = _convert(value, redact=redact, owner=owner, container="")
            continue
        out[name] = _convert(value, redact=redact, owner=redaction.owner_hint(name, owner), container=name)
    return out


def _mark_every_leaf(value: object) -> Any:
    """Replace every value of a raw personal section with the marker, keeping its shape.

    Args:
        value: The section's content — the media-server section, whose every
            member is a MAC address or a host (SR-7.5).

    Returns:
        The same shapes with every leaf replaced by the marker; a raw block
        inside the section is left out rather than copied.
    """
    if isinstance(value, Mapping):
        marked: dict[str, Any] = {}
        for key, item in value.items():
            name = _json_key(key, redact=True)
            if not redaction.is_raw_block("", name):
                marked[name] = _mark_every_leaf(item)
        return marked
    if isinstance(value, (tuple, list)):
        return [_mark_every_leaf(item) for item in value]
    return redaction.REDACTION_MARKER


_OMIT_FIELD: Final = object()

#: Fields a library record's lean view leaves out that are not whole-document
#: blocks: the parsed structure's ``index`` (`structure.md` SR-1.8). The
#: redacted walk reads the record's fields instead of its view, so it keeps
#: the same exclusions here; ``raw`` and ``details`` are left out everywhere
#: by :func:`redaction.is_raw_block`.
_LEAN_OMITTED: Final[Mapping[str, frozenset[str]]] = {"structure": frozenset({"index"})}


def _convert_dataclass(node: object, *, redact: bool) -> dict[str, Any]:
    """Convert a contract dataclass (or a model dataclass) to a dict.

    Private fields (``_``-prefixed) are not part of the published shape —
    the model keeps internal views there (`structure.md` SR-4.1's rating,
    the secured-details pairs) — so the walk never emits them.

    Under ``redact=True`` the record also has to have a registered owner:
    default-deny (owner ruling 2026-12-06) refuses a dataclass the rule set
    does not know instead of passing its fields through verbatim, and an
    owner that publishes by allow-list emits only its listed fields;
    anything unlisted carries the marker.

    Under ``redact=True`` a record's lean-view exclusions hold as well
    (`structure.md` SR-1.8): a parsed structure's ``index`` stays out of the
    redacted payload exactly as it stays out of the lean view, and ``raw``
    and ``details`` are whole-document blocks wherever they sit.
    """
    owner = redaction.owner_of(node)
    if redaction.refuses_serialisation(owner):
        _refuse_never_serialised(type(node).__name__)
    if not redact:
        if redaction.refuses_unredacted(owner):
            _refuse_unredacted(type(node).__name__)
    elif not redaction.has_registered_owner(owner):
        _refuse_unregistered(type(node).__name__)
    out: dict[str, Any] = {}
    tag = getattr(type(node), "event_type", None)
    if isinstance(tag, str):
        out["type"] = tag
    for field_ in fields(cast("Any", node)):
        # ``event_type`` is a ClassVar, so it is never a field and needs no skip.
        if redact and field_.name in _LEAN_OMITTED.get(owner, frozenset()):
            continue
        value = _dataclass_field(node, field_, owner=owner, redact=redact)
        if value is not _OMIT_FIELD:
            out[field_.name] = value
    return out


def _dataclass_field(node: object, field_: Any, *, owner: str, redact: bool) -> Any:
    """Return what one dataclass field contributes to the payload.

    Args:
        node: The record the field belongs to.
        field_: The field descriptor.
        owner: The redaction owner of ``node``.
        redact: Whether the shareable, marker-carrying payload is built.

    Returns:
        The JSON value, the redaction marker, or ``_OMIT_FIELD`` when the
        field is left out of the shape entirely.
    """
    if field_.name.startswith("_"):
        return _OMIT_FIELD
    value = getattr(node, field_.name)
    if value is None and field_.name in _ABSENT_IS_HOLES.get(type(node).__name__, frozenset()):
        return _OMIT_FIELD
    allow_list = redaction.has_allow_list(owner)
    if redaction.is_raw_block(owner, field_.name):
        if not redact:
            _refuse_raw(field_.name)
        return _OMIT_FIELD
    if redact and redaction.is_never_shown_field(field_.name):
        # The floor is a rule about record fields, never about plain keys.
        return redaction.REDACTION_MARKER
    if redact and allow_list and not redaction.is_allowed_field(owner, field_.name):
        # Same shape, same names, marker: an unlisted field — including one
        # the record grows later — never carries a value onward.
        return redaction.REDACTION_MARKER
    # Only a field that stores keyed identities or state uuids has data keys;
    # an ordinary mapping field keeps the owner and container rules.
    keyed = redact and redaction.holds_keyed_entries(owner, field_.name)
    return _convert(value, redact=redact, owner=owner, container=field_.name, entries=keyed)


def _refuse_foreign(node: object) -> Any:
    """Refuse an object that contributes no view of its own.

    Args:
        node: The object the walk could not publish.

    Returns:
        Never; this function only raises.

    Raises:
        TypeError: Always — including for ``bytes`` (a payload of undecoded
            frames is not the contract), and for ``set`` or ``frozenset``,
            whose iteration order is not deterministic, so a payload built
            from one could not be reproduced or compared (CG-2, accepted
            2026-11-01).
    """
    if isinstance(node, (set, frozenset)):
        msg = (
            f"to_jsonable: {type(node).__name__} is not part of the contract because its order is"
            " not deterministic; pass the values in the order you mean (CG-2)"
        )
        raise TypeError(msg)
    msg = f"to_jsonable: {type(node).__name__} is not part of the contract; pass contract objects or plain JSON data"
    raise TypeError(msg)


def _refuse_self_view(name: str) -> None:
    """Refuse an object whose own lean view is the object itself.

    Raises:
        TypeError: Always — a ``to_jsonable()`` that returns its own object
            says nothing about how to publish it, and walking it again would
            not terminate. The contract's rule for anything it cannot express
            is one ``TypeError`` (`docs/contract.md` §Serialisation).
    """
    msg = f"to_jsonable: {name}.to_jsonable() returned the object itself; return plain JSON data"
    raise TypeError(msg)


def _refuse_unregistered(name: str) -> None:
    """Refuse a record the redaction rule set does not own.

    Raises:
        TypeError: Always — default-deny (owner ruling 2026-12-06, the
            same principle as the anonymiser): a record nobody registered
            is not known to be free of personal text, so the shareable
            payload refuses it instead of passing its fields through
            verbatim. The message names the record, never a value.
    """
    msg = (
        f"to_jsonable: a {name} has no registered redaction owner, so it has no redacted"
        " payload (default-deny, owner ruling 2026-12-06, docs/contract.md §Serialisation:"
        " only aioloxone's own record classes, exactly, are published, and a subclass, a"
        " custom to_jsonable() or a custom container or scalar is refused); pass the plain"
        " values you mean"
    )
    raise TypeError(msg)


def _json_key(key: Any, *, redact: bool = False) -> str:
    """Return a JSON object key for ``key``.

    A string key passes through unchanged. An ``int`` key is spelled as the
    decimal text a JSON encoder would write for it: that is the shape the
    structure model really carries (``Structure.operating_modes`` is a mapping
    of mode number to text), the rewrite is deterministic, and JSON has no
    other way to say it.

    A key is published like a value, so under ``redact=True`` it takes the
    shareable walk's exact-type check first (fix round L.8): a ``str`` or
    ``int`` subclass — including an ``IntEnum`` — is refused by class before
    it is formatted, because formatting it calls the consumer's own ``__str__``
    and can put a private label in the key of an otherwise marked payload. The
    exact built-ins behave as before; the unredacted mode keeps today's rule
    unchanged.

    Args:
        key: A mapping key reached by the walk.
        redact: Whether the shareable payload is being built.

    Returns:
        The key as a string.

    Raises:
        TypeError: Under ``redact=True`` for a key whose type is not exactly
            ``str`` or ``int``; in every mode for any other key type — a
            float, a bool or a tuple key would be rewritten in a way the
            reader cannot undo, which is the "copy that happens to look clean"
            failure the contract forbids.
    """
    if redact and type(key) not in (str, int):
        _refuse_unregistered(type(key).__name__)
    if isinstance(key, str):
        return key
    if isinstance(key, int) and not isinstance(key, bool):
        return str(key)
    msg = f"to_jsonable: a payload key must be a str or an int, got {type(key).__name__}"
    raise TypeError(msg)


def _refuse_unredacted(name: str) -> None:
    """Refuse to serialise a record whose every member is personal.

    Raises:
        TypeError: Always — `docs/contract.md` §Target states the resolved
            target record is never safe to log or serialise unredacted, so the
            caller asks for the redacted view instead of getting an address and
            a serial into a shareable payload.
    """
    msg = (
        f"to_jsonable: a {name} is never safe to serialise it unredacted (its members are the device"
        " address and serial, docs/contract.md §Target); pass redact=True or use"
        " aioloxone.redaction.redacted_payload"
    )
    raise TypeError(msg)


def _refuse_raw(key: object) -> None:
    """Refuse to serialise a whole-document payload block.

    Raises:
        TypeError: Always — `docs/contract.md` §Serialisation: the raw document
            and a control's ``details`` are never serialised, and a diagnostic
            comes from ``redacted_payload`` instead.
    """
    msg = (
        f"to_jsonable: {key!r} is the whole-document payload and is never serialised"
        " (docs/contract.md §Serialisation, structure.md SR-1.8);"
        " use aioloxone.redaction.redacted_payload for a shareable payload"
    )
    raise TypeError(msg)


def _refuse_never_serialised(name: str) -> None:
    """Refuse to serialise a record that carries a credential in any mode.

    Raises:
        TypeError: Always — `structure.md` SR-7.4: secured-details results are
            never serialised; a redaction of one would still publish which
            channel holds a usable pair. The message names the record, never
            a value (AGENTS rule 2).
    """
    msg = (
        f"to_jsonable: a {name} is never serialised, redacted or not — it carries stream"
        " credentials (structure.md SR-7.4, AGENTS rule 2); read a value through the"
        " record's own accessor and never publish it"
    )
    raise TypeError(msg)


#: The contract's own dataclasses, as class objects (fix round P.5e): the
#: classes defined in this module's namespace, so a consumer class that
#: merely names this module is not one of them.
_CONTRACT_RECORDS: Final[frozenset[type]] = frozenset(
    value
    for value in tuple(globals().values())
    if isinstance(value, type) and is_dataclass(value) and value.__module__ == __name__
)
