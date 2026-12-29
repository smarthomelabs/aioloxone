"""An in-memory ``MiniserverClient`` for consumer tests (``docs/spec/testing.md`` §12).

A consumer's core-layout tests replace the session the integration's entry
builds — ``_build_session`` in ``loxone_miniserver/entry.py`` — instead of
dialling a device (owner decision N2, §8.1/§12.1). This is what they put there:
the public surface of :class:`aioloxone.contract.MiniserverSession` —
``connect``, ``structure``, ``probe``, the four ``subscribe*`` methods,
``command``, ``secured_command``, ``start_updates``, an awaited ``close`` and
the event stream — implemented in memory, with **no socket and no crypto**.

Patching the class name is not the seam: this constructor takes no host, user,
password or token (it dials nothing), and the fake is a ``MiniserverSession``,
never a ``MiniserverClient``. A consumer therefore patches the call that builds
the session and annotates the attribute that holds it as ``MiniserverSession``,
which is the contract this class implements (§12.1).

What it serves is the same synthetic device the wire fake serves (§12.2): the
structure document of :mod:`aioloxone.testing.structures` (or the one a test
hands the constructor), the same §5.1 ``SentCommand`` records, the same §5.2
``push``/``feed``/``echo`` vocabulary, and the same §4 ``Fault`` enumeration —
steering either fake is the same code.

Faults are honoured the way the client would observe them, not the way a device
would emit them: ``inject`` reads transport §7.4's policy table and applies the
row of the code the fault carries, so a test sees the ``AuthRequired``/state
flip/``SlotsExhausted`` a real device's close would produce (§12.4). The
structure download is the websocket request it is on the wire, and the faults a
bootstrap request or a read meets behave as they do there; the places where the
fake still differs are listed in §12.4 rather than left to be discovered.

The import is deliberately weightless: this module loads no ``aiohttp``, no
``cryptography`` and no ``pytest``, so importing the fake is free (§1.2, §12.2).
The two places that need more — fault rows and the probe record — read the
transport's tables on the call that needs them, never at import.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import json
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, cast

from aioloxone.contract import (
    AuthRequired,
    Command,
    CommandResult,
    ConnectionChanged,
    ConnectionState,
    MiniserverSession,
    OutOfService,
    SessionEvent,
    SessionStats,
    SlotsExhausted,
    Snapshot,
    StateValue,
    StructureChanged,
    Target,
    TextStateEvent,
    TokenData,
    Unsubscribe,
    VerifySpec,
)
from aioloxone.errors import (
    ErrorReason,
    LoxoneCommandRejected,
    LoxoneConnectionError,
    LoxoneError,
    LoxoneLockedError,
    LoxoneProtocolError,
    LoxoneSecuredCodeError,
    LoxoneTimeoutError,
    LoxoneUnsupportedError,
)
from aioloxone.structure import UNLOCKED, Control, Structure, is_writable, parse_lock, parse_structure

from .device import (
    CLOSE_CODE_OF,
    FAKE_DEVICE_NAME,
    FAKE_FIRMWARE_VERSION,
    FAKE_SERIAL,
    FAKE_USER,
    FAKE_VISU_CODE,
    LL_CODE_OF,
    REQUIRED_PARAMETERS,
    SOCKET_FAULTS,
    EchoRule,
    Fault,
    SentCommand,
    format_reply_value,
    matching_echo,
    sys_info_xml,
)
from .structures import DEFAULT_ICON_UUID, default_states, default_structure

if TYPE_CHECKING:
    from aioloxone.transport.http import ApiKeyInfo
    from aioloxone.transport.policy import ClosePolicy

__all__ = ["FakeClient"]

_LOGGER: Final = logging.getLogger(__name__)

#: The route of a plain write, spelled the way ``protocol.commands.io`` builds
#: it (protocol §6.8). Written out because importing the builder loads the crypto
#: backend, which this module may not do at import (§12.2).
_IO_ROUTE: Final[str] = "jdev/sps/io"

#: The paths of the HTTP requests the fake makes, spelled the way the client
#: asks for them: the probe ``connect()`` performs, and the diagnostics read
#: below (§12.3). Written out for the reason the route above is, and matched by
#: ``HTTP_STATUS``'s ``path=`` (§4.1a).
_PROBE_PATH: Final[str] = "jdev/cfg/apiKey"
_SYS_INFO_PATH: Final[str] = "jdev/sys/info"

#: The structure download ``connect()`` makes, spelled the way the client asks
#: for it: a request on the authenticated socket, never an HTTP path
#: (transport §3.4). A ``route=`` fault names it; ``HTTP_STATUS``'s ``path=``
#: never meets it (§4.1a, §12.4).
_STRUCTURE_REQUEST: Final[str] = "data/LoxAPP3.json"

#: What an ``LL_CODE_*`` fault answering the structure request raises: the file
#: request met an envelope, which is not the document the version token
#: announced, so the client refuses the answer as a connection error
#: (transport §3.4). Measured on the wire for all four codes (§12.4).
_NOT_THE_STRUCTURE_MESSAGE: Final[str] = "the answer to the file request is not the structure file"

#: What a routed socket fault raises to the command it fired on — the write was
#: never answered because the socket it arrived on is gone (§4.1a).
_SOCKET_FAULT_MESSAGE: Final[str] = "the fake device ended the pass this command arrived on"

#: The close code a fault without one of its own ends the pass with (§4.2): the
#: TCP/network half of the ``close 1000/1001/1006/1011`` row, and 1009 for a
#: frame over the read bound.
_CONNECTION_LOST_CODE: Final[int] = 1006
_NOT_FOUND: Final[int] = 404
_MESSAGE_TOO_BIG_CODE: Final[int] = 1009

#: What a fault the ``CLOSE_CODE_OF`` table does not name ends the pass with
#: (§4.2): the network half of the lost-connection row for a fault that sends no
#: close frame, and 1009 for a frame over the read bound.
_NO_FRAME: Final[frozenset[Fault]] = frozenset(
    {
        Fault.DROP_TCP,
        Fault.STALL,
        Fault.NO_REPLIES,
        Fault.ESTIMATED_HEADER,
        Fault.GARBAGE_HEADER,
        Fault.TRUNCATED_BODY,
    }
)

#: The faults that hold until :meth:`FakeClient.clear_faults` (§4.1a).
_HOLDS: Final[frozenset[Fault]] = frozenset({Fault.STALL, Fault.NO_REPLIES, Fault.REPLY_DELAY, Fault.AUTH_TIMEOUT})

_CLOSE_CODE_OF_FAULT: Final[dict[Fault, int]] = {
    Fault.DROP_TCP: _CONNECTION_LOST_CODE,
    Fault.STALL: _CONNECTION_LOST_CODE,
    Fault.NO_REPLIES: _CONNECTION_LOST_CODE,
    Fault.ESTIMATED_HEADER: _CONNECTION_LOST_CODE,
    Fault.GARBAGE_HEADER: _CONNECTION_LOST_CODE,
    Fault.TRUNCATED_BODY: _CONNECTION_LOST_CODE,
    Fault.OVERSIZED_FRAME: _MESSAGE_TOO_BIG_CODE,
}

#: The faults that act on the open pass at ``inject`` (or on the next
#: ``connect()``): the socket faults of §4.1a, the two silent ones whose row is
#: the watchdog, the authentication deadline, which closes the socket, and
#: ``HTTP_STATUS``, whose HTTP phase in memory is the pass itself.
_ACTS_ON_THE_PASS: Final[frozenset[Fault]] = SOCKET_FAULTS | {
    Fault.STALL,
    Fault.NO_REPLIES,
    Fault.AUTH_TIMEOUT,
    Fault.HTTP_STATUS,
}

#: What one subscriber callback looks like (CG-1: sync or async).
type _Callback = Callable[[Any], None | Awaitable[None]]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Armed:
    """One armed fault: how many firings are left and the parameters it was armed with (§4.1)."""

    count: int
    params: Mapping[str, Any] = field(default_factory=dict)


class FakeClient:
    """One in-memory Miniserver session, implementing ``MiniserverSession`` (testing §12).

    Args:
        structure: The structure document to serve — the shape
            :func:`aioloxone.testing.structures.default_structure` returns, as a
            mapping, its JSON text or its UTF-8 bytes. ``None`` serves the
            synthetic default device, the same house the wire fake serves.
        states: The device's initial state store; ``None`` takes
            :func:`aioloxone.testing.structures.default_states`.
        files: The device files :meth:`fetch_file` serves, ``{path: (body,
            content_type)}``; :meth:`add_file` adds one later.
        secured_details: What :meth:`secured_details` answers per control uuid.
            The kit invents none (§5.4): a uuid that is absent raises, exactly
            as a device that sends no object would.
        sys_info: The raw ``/jdev/sys/info`` text; ``None`` serves the synthetic
            document both fakes share.
        serial: The device serial a consumer reads off :attr:`probe` and
            :attr:`target` — synthetic, like every other value here (§1.2).
        version: The firmware version :attr:`probe` reports.
        host: The host :attr:`target` reports; nothing is ever dialled.
        port: The port :attr:`target` reports.
        visu_code: The visualisation password :meth:`secured_command` accepts,
            the same one the wire fake accepts by default.
        https_status: The probe's ``httpsStatus`` — ``1`` TLS available, ``2``
            certificate expired, ``None`` the Gen 1 shape that carries no field
            (transport §2.3, §2.7). A claim the fake makes about itself.
        local: The probe's ``local`` flag — ``False`` for a request that arrived
            through a cloud relay, ``None`` when the answer carries no field.
        in_trust: The probe's trust flag; no rule keys on it.
        command_timeout: Seconds a command waits for a state fault to clear
            before :meth:`command` raises ``LoxoneTimeoutError``. The read-back
            has its own budget: :attr:`VerifySpec.timeout`.
    """

    def __init__(  # noqa: PLR0913 - the device a test describes, keyword-only
        self,
        *,
        structure: Mapping[str, Any] | bytes | str | None = None,
        states: Mapping[str, float | str] | None = None,
        files: Mapping[str, tuple[bytes, str]] | None = None,
        secured_details: Mapping[str, Mapping[str, Any]] | None = None,
        sys_info: str | None = None,
        serial: str = FAKE_SERIAL,
        version: str = FAKE_FIRMWARE_VERSION,
        host: str = "127.0.0.1",
        port: int = 80,
        visu_code: str = FAKE_VISU_CODE,
        https_status: int | None = None,
        local: bool | None = None,
        in_trust: bool | None = None,
        command_timeout: float = 10.0,
    ) -> None:
        """Describe the device; nothing is connected and nothing has been delivered."""
        document = default_structure() if structure is None else structure
        self._parsed = parse_structure(document)
        self._applied: Structure | None = None
        self._controls: dict[str, Control] = {}
        self._device_states: dict[str, float | str] = dict(default_states() if states is None else states)
        # The icon each text state was pushed with: a text table entry is icon
        # uuid + text (protocol §5.1), so the device keeps it beside the text.
        self._text_icons: dict[str, str] = {}
        self._files: dict[str, tuple[bytes, str]] = {
            path.strip("/").lower(): entry for path, entry in (files or {}).items()
        }
        self._secured_details: dict[str, Mapping[str, Any]] = dict(secured_details or {})
        self._sys_info = sys_info
        self._serial = serial
        self._version = version
        self._device_name = FAKE_DEVICE_NAME
        self._host = host
        self._port = port
        self._visu_code = visu_code
        self._https_status = https_status
        self._local = local
        self._in_trust = in_trust
        self._command_timeout = command_timeout
        self._client_uuid = f"0f1e0000-0000-00cc-{serial[-12:].rjust(12, '0')}"
        # Lifecycle.
        self._state = ConnectionState.CONNECTING
        self._closed = False
        self._connected = False
        self._probed = False
        self._ever_connected = False
        self._stream_armed = False  # start_updates() has not armed the push stream yet (§12.4)
        self._reconnects = 0
        self._fatal: type[LoxoneError] | None = None
        self._fatal_reason: str | None = None
        self._closed_now = asyncio.Event()
        # The applied states and the read-back waiters.
        self._states: dict[str, StateValue] = {}
        self._verify_waiters: dict[str, list[asyncio.Future[StateValue]]] = {}
        # Steering (testing §5).
        self._echo_rules: list[EchoRule] = []
        self._faults: dict[Fault, _Armed] = {}
        self._sent: list[SentCommand] = []
        # Subscribers (CG-1) and delivery (transport §4.4's guarantees, in memory).
        self._state_subscribers: dict[str, list[_Callback]] = {}
        self._event_subscribers: list[_Callback] = []
        self._connection_subscribers: list[_Callback] = []
        self._structure_subscribers: list[_Callback] = []
        self._queue: deque[tuple[str, str | None, object]] = deque()
        self._wake = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._dispatcher: asyncio.Task[None] | None = None

    def _index_controls(self) -> None:
        """Index the applied controls by both addresses — the file key and ``uuidAction`` (§5.1)."""
        index: dict[str, Control] = {}
        for control in self._now_applied().all_controls.values():
            index[control.uuid] = control
            if control.uuid_action:
                index[control.uuid_action] = control
        self._controls = index

    def _now_applied(self) -> Structure:
        """Return the structure this session has applied."""
        return self._applied if self._applied is not None else self._parsed

    # ------------------------------------------------------------- read-only views

    @property
    def state(self) -> ConnectionState:
        """Return the lifecycle state (contract §Lifecycle)."""
        return self._state

    @property
    def structure(self) -> Structure:
        """Return the applied structure; readable once :meth:`connect` returned.

        Raises:
            LoxoneConnectionError: no structure has been applied yet.
        """
        if self._applied is None:
            message = "no structure has been applied yet; await connect() first"
            raise LoxoneConnectionError(message)
        return self._applied

    @property
    def stats(self) -> SessionStats:
        """Return the counters: nothing crossed a socket, so only reconnects move."""
        return SessionStats(reconnects=self._reconnects)

    @property
    def token_rights(self) -> int | None:
        """Return ``None``: an in-memory session holds no token (CG-G10-9)."""
        return None

    @property
    def https_status(self) -> int | None:
        """Return the probe's ``httpsStatus`` once the probe answered (transport §2.3, §2.7).

        The client reads the value off the probe record, and keeps that record
        once the probe request answered — a pass that later failed, or one that
        never armed, does not drop it — so the fake reports the value its
        constructor was given before **and** after ``close()``: ``None`` only
        until the probe answers, and ``None`` by default, the Gen 1 shape that
        carries no field.
        """
        return self._https_status if self._has_a_probe_record() else None

    @property
    def target(self) -> Target:
        """Return the target the session reports; nothing was ever dialled."""
        return Target(host=self._host, port=self._port, serial=self._serial)

    @property
    def probe(self) -> ApiKeyInfo | None:
        """Return the probe record once a pass has opened, the way the client holds it.

        The record's type lives in the transport, which imports ``aiohttp``: it
        is read on this call and never at import, so a bare kit import stays
        free of the client's stack (§12.2). ``https_status``, ``local`` and
        ``in_trust`` are the constructor's, so a consumer of the probe's TLS and
        relay fields is testable without a device; like the client, the fake
        keeps the record after the pass ends.
        """
        if not self._has_a_probe_record():
            return None
        from aioloxone.transport.http import ApiKeyInfo  # noqa: PLC0415 - see the docstring

        return ApiKeyInfo(
            serial=self._serial,
            version=self._version,
            https_status=self._https_status,
            local=self._local,
            is_in_trust=self._in_trust,
        )

    def _has_a_probe_record(self) -> bool:
        """Return whether the probe record exists: the probe request answered, whatever followed (§12.3)."""
        return self._probed

    @property
    def token(self) -> TokenData | None:
        """Return ``None``: no token exists without a device to issue one."""
        return None

    @property
    def client_uuid(self) -> str:
        """Return the synthetic client identity this session would present (CG-G10-10)."""
        return self._client_uuid

    @property
    def sent(self) -> tuple[SentCommand, ...]:
        """Every command this session accepted, in order — the decrypted text (§5.1)."""
        return tuple(self._sent)

    @property
    def states(self) -> Mapping[str, float | str]:
        """The device's state store, read-only: what a test asserts on instead of the ack (§5.3)."""
        return MappingProxyType(dict(self._device_states))

    # ------------------------------------------------------------- lifecycle

    async def connect(self) -> None:
        """Open the pass: probe, structure — no ``CONNECTED`` and no delivery (transport §3.7 step 1).

        Raises:
            LoxoneConnectionError: the session is closed, the fake was told to
                refuse the connection, or a fault the attempt meets ends it.
            LoxoneAuthError: a fatal fault was armed before the pass opened.
        """
        self._refuse_if_closed()
        refused = self._faults.get(Fault.REFUSE_CONNECTIONS)
        if refused is not None:
            self._spend(Fault.REFUSE_CONNECTIONS)
            message = "the fake device refused the connection"
            raise LoxoneConnectionError(message, reason=ErrorReason.NETWORK)
        self._applied = self._parsed
        self._index_controls()
        self._probed = True  # the probe is the request the attempt opens with (transport §3.1)
        self._connected = True
        self._fail_the_attempt()

    async def start_updates(self) -> None:
        """Arm the stream: ``CONNECTED`` is delivered before this returns (transport §3.7 step 3).

        The arming tables carry every state the device holds, including one
        pushed before this call (§12.4).

        Raises:
            LoxoneConnectionError: the session is closed, no pass is open, or a
                fatal fault ended it.
        """
        self._refuse_if_closed()
        self._refuse_without_a_pass()
        self._start_dispatcher()
        self._stream_armed = True
        self._initial_tables()
        self._set_state(ConnectionState.CONNECTED)
        await self._drained()

    def _initial_tables(self) -> None:
        """Deliver the states the device holds, the way ``enablebinstatusupdate`` does (transport §3.5).

        A device answers the arming command with the value and text tables it
        holds (protocol §5), and the client waits for them before it calls the
        pass connected (transport §3.5), so the tables reach a subscriber
        **before** ``CONNECTED``. The in-memory fake does the same in one tick:
        a core test that asserts an entity's state after setup sees what the
        loopback fake would have shown it.
        """
        for uuid, value in list(self._device_states.items()):
            self.push(uuid, value)

    async def run(self) -> None:
        """Keep the session alive: ``connect()``, ``start_updates()``, then wait for :meth:`close`."""
        await self.connect()
        await self.start_updates()
        await self._closed_now.wait()

    async def close(self) -> None:
        """Close the session: idempotent and latching; ``CLOSED`` is delivered before this returns."""
        if self._closed:
            return
        self._connected = False
        self._set_state(ConnectionState.CLOSED)  # posted while the session is still allowed to speak
        self._closed = True
        self._closed_now.set()
        await self._drained()
        await self._stop_dispatcher()

    async def wait_ended(self) -> LoxoneError:
        """Wait for the session to end and return why — the fatal error, or a plain close."""
        await self._closed_now.wait()
        if self._fatal is not None:
            return self._fatal(self._fatal_message(), reason=self._fatal_reason)
        return LoxoneConnectionError("the session was closed")

    async def kill_token(self) -> bool:
        """Return ``False``: an in-memory session never held a token to remove (transport §8.2)."""
        return False

    def snapshot(self) -> Snapshot | None:
        """Return the structure and the confirmed states, ``None`` before the first ``CONNECTED``."""
        if not self._ever_connected or self._applied is None:
            return None
        return Snapshot(structure=self._applied, states=MappingProxyType(dict(self._states)))

    # ------------------------------------------------------------- subscriptions

    def subscribe(self, uuid: str, cb: Callable[[StateValue], None | Awaitable[None]]) -> Unsubscribe:
        """Receive every value for ``uuid`` in delivery order (CG-1: sync or async)."""
        return self._register(self._state_subscribers.setdefault(uuid, []), cb)

    def subscribe_events(self, cb: Callable[[SessionEvent], None | Awaitable[None]]) -> Unsubscribe:
        """Receive every event that is not a per-uuid state value."""
        return self._register(self._event_subscribers, cb)

    def subscribe_connection(self, cb: Callable[[ConnectionChanged], None | Awaitable[None]]) -> Unsubscribe:
        """Receive the lifecycle transitions."""
        return self._register(self._connection_subscribers, cb)

    def subscribe_structure_changed(self, cb: Callable[[StructureChanged], None | Awaitable[None]]) -> Unsubscribe:
        """Receive structure reloads."""
        return self._register(self._structure_subscribers, cb)

    def _register(self, listeners: list[_Callback], cb: _Callback) -> Unsubscribe:
        """Add one registration and return the handle that removes it; the second call is a no-op."""
        listeners.append(cb)

        def unsubscribe() -> None:
            if cb in listeners:
                listeners.remove(cb)

        return unsubscribe

    # ------------------------------------------------------------- commands

    async def command(self, cmd: Command) -> CommandResult:
        """Send one ``io`` write and read it back when asked (transport §5.1-§5.2).

        Raises:
            LoxoneUnsupportedError: the control is ``isSecured`` — before anything is recorded.
            LoxoneLockedError: the control is locked or read-only, before sending.
            LoxoneCommandRejected: an armed ``LL_CODE_*`` fault answered this
                command with a non-success ``Code``.
            LoxoneTimeoutError: an armed ``STALL`` or ``NO_REPLIES`` held the answer.
            LoxoneConnectionError: no open pass, or a socket fault whose
                ``route=`` matched this command ended the pass on it.
            LoxoneAuthError: a fatal fault ended the session.
        """
        self._refuse_if_closed()
        self._refuse_without_a_pass()
        control = self._controls.get(cmd.uuid)
        if control is not None and control.is_secured:
            message = "a secured control is written through secured_command()"
            raise LoxoneUnsupportedError(ErrorReason.SECURED_CONTROL, message)
        self._check_writable(control)
        return await self._write(cmd, secured=False)

    async def secured_command(self, cmd: Command, code: str) -> CommandResult:
        """Send one write for an ``isSecured`` control, one visualisation password per call (transport §5.3).

        Raises:
            LoxoneSecuredCodeError: the code is not the one the fake device accepts.
            LoxoneLockedError: the control is locked, before anything is sent.
            LoxoneCommandRejected: an armed ``LL_CODE_*`` fault answered the write.
            LoxoneConnectionError: no open pass.
        """
        self._refuse_if_closed()
        self._refuse_without_a_pass()
        self._check_writable(self._controls.get(cmd.uuid))
        if code != self._visu_code:
            message = "the visualisation password was refused"
            raise LoxoneSecuredCodeError(message)
        return await self._write(cmd, secured=True)

    async def secured_details(self, uuid: str) -> Mapping[str, Any]:
        """Return the ``securedDetails`` a test configured for ``uuid`` (transport §5.4).

        Raises:
            LoxoneProtocolError: no details were configured — the answer carries
                no object, which is the case the client refuses.
        """
        self._refuse_without_a_pass()
        details = self._secured_details.get(uuid)
        if details is None:
            message = "the securedDetails answer carries no object"
            raise LoxoneProtocolError(message)
        return MappingProxyType(dict(details))

    async def fetch_file(self, path: str) -> tuple[bytes, str]:
        """Return one configured device file (transport §5.7).

        Raises:
            LoxoneUnsupportedError: the device serves no such path —
                ``reason="route-unknown"``, the client's reading of the HTML 404
                an unknown route answers.
            LoxoneConnectionError: an armed ``HTTP_STATUS`` whose ``path=``
                matched this request answered it, and the row is retryable.
            LoxoneAuthError: the row that status carries is fatal.
        """
        self._refuse_without_a_pass()
        self._fire_http_status(path)
        entry = self._files.get(path.strip("/").lower())
        if entry is None:
            message = "the Miniserver does not know this route"
            raise LoxoneUnsupportedError(ErrorReason.ROUTE_UNKNOWN, message)
        return entry

    async def sys_info(self) -> str:
        """Return the raw ``/jdev/sys/info`` text (transport §5.7, ``controls/system.md``).

        Raises:
            LoxoneConnectionError: no open pass, or an armed ``HTTP_STATUS``
                whose ``path=`` matched this read answered it with a retryable row.
            LoxoneAuthError: the row that status carries is fatal.
        """
        self._refuse_without_a_pass()
        self._fire_http_status(_SYS_INFO_PATH)
        if self._sys_info is not None:
            return self._sys_info
        return sys_info_xml(version=self._version, name=self._device_name)

    def _check_writable(self, control: Control | None) -> None:
        """Refuse a locked or read-only control before anything is sent (contract §Errors)."""
        if control is None:
            return
        lock_uuid = control.states.get("jLocked")
        current = self._states.get(lock_uuid) if lock_uuid else None
        lock = parse_lock(current.value) if current is not None else UNLOCKED
        if not is_writable(control, lock):
            raise LoxoneLockedError(ErrorReason.J_LOCKED if lock.is_locked else ErrorReason.READ_ONLY)

    async def _write(self, cmd: Command, *, secured: bool) -> CommandResult:
        """Record the write, apply an echo rule, and answer what the device would answer (§5.1-§5.2)."""
        text = f"{_IO_ROUTE}/{cmd.uuid}/{cmd.action}"
        self._record(text, args=(cmd.uuid, cmd.action), secured=secured)
        await self._answer_from_faults(text)
        verify = cmd.verify
        waiter = self._verify_waiter(verify) if verify is not None else None
        value = "0"
        moved = matching_echo(self._echo_rules, cmd.uuid, cmd.action)
        if moved is not None:
            state_uuid, new_value = moved
            self.push(state_uuid, new_value)
            value = format_reply_value(new_value)
        verified = await self._read_back(verify, waiter) if verify is not None and waiter is not None else None
        return CommandResult(code=200, value=value, verified=verified)

    def _record(self, command: str, *, args: tuple[str, ...], secured: bool) -> None:
        """Append one :class:`SentCommand` (§5.1).

        ``transport`` reads ``"ws"`` — the spelling the wire fake records for the
        socket a command arrives on — because that is the only transport a
        consumer's assertion distinguishes (§5.1's two values).
        """
        self._sent.append(
            SentCommand(
                command=command,
                route=_IO_ROUTE,
                args=args,
                secured=secured,
                authenticated=True,
                user=FAKE_USER,
                monotonic=time.monotonic(),
            )
        )

    def _verify_waiter(self, verify: VerifySpec) -> asyncio.Future[StateValue]:
        """Register for the next streamed value of the read-back state, before the write (§5.2)."""
        waiter: asyncio.Future[StateValue] = asyncio.get_running_loop().create_future()
        self._verify_waiters.setdefault(verify.state_uuid, []).append(waiter)
        return waiter

    async def _read_back(self, verify: VerifySpec, waiter: asyncio.Future[StateValue]) -> bool:
        """Return whether the value the write moved satisfies the predicate (§5.2, transport §5.2).

        No update inside the timeout is ``False``: ``Code 200`` proved nothing.
        """
        try:
            async with asyncio.timeout(verify.timeout):
                value = await waiter
        except TimeoutError:
            _LOGGER.debug("read-back: no update arrived within %.1f s", verify.timeout)
            return False
        finally:
            self._drop_waiter(verify.state_uuid, waiter)
        matched = _evaluate(verify.predicate, value.value)
        if not matched:
            _LOGGER.debug("read-back: the streamed value does not satisfy the predicate")
        return matched

    def _drop_waiter(self, uuid: str, waiter: asyncio.Future[StateValue]) -> None:
        """Forget a read-back waiter that was settled, timed out or abandoned."""
        waiters = self._verify_waiters.get(uuid)
        if waiters is not None and waiter in waiters:
            waiters.remove(waiter)
            if not waiters:
                del self._verify_waiters[uuid]
        if not waiter.done():
            waiter.cancel()

    # ------------------------------------------------------------- steering (testing §5)

    def push(self, uuid: str, value: float | str) -> None:
        """Set a state and deliver it: a ``str`` on the text table, a number on the value table (§5.2).

        Before ``start_updates()`` there is no stream to deliver on: the value
        sets the device store only, and the arming tables carry it then — what
        the wire does with a push before ``enablebinstatusupdate``, measured
        (§12.4).
        """
        if isinstance(value, str):
            self.push_text(uuid, value, icon_uuid=self._text_icons.get(uuid, DEFAULT_ICON_UUID))
            return
        self._device_states[uuid] = float(value)
        if not self._stream_armed:
            return
        self._apply_state(uuid, float(value))

    def push_text(self, uuid: str, text: str, *, icon_uuid: str = DEFAULT_ICON_UUID) -> None:
        """Set a text state and deliver it with ``icon_uuid`` (§5.2, protocol §5.1).

        The text event carries the value as it was stored, so a credential is
        redacted in both (:meth:`_apply_state`).

        Before ``start_updates()`` it sets the store and keeps the icon only,
        like :meth:`push` (§12.4); the arming text table then carries both.
        """
        self._device_states[uuid] = text
        self._text_icons[uuid] = icon_uuid
        if not self._stream_armed:
            return
        # A test may hand over a number: the text table still carries its text, not a float.
        applied = self._apply_state(uuid, text if isinstance(text, str) else json.dumps(text))
        self._post_event(TextStateEvent(uuid=uuid, icon_uuid=icon_uuid, text=cast("str", applied.value)))

    def feed(self, uuid: str, value: float | str) -> None:
        """Set a state **without** delivering it — never a broadcast under a misleading name (§5.2)."""
        self._device_states[uuid] = value

    def echo(self, action_uuid: str, action: str | None, state_uuid: str, value: float | str | None = None) -> None:
        """Teach the fake that a write to ``action_uuid`` moves ``state_uuid`` (§5.2).

        Without a rule a write is accepted and changes nothing, exactly like the
        real trap: ``Code 200`` proves nothing.
        """
        self._echo_rules.append(EchoRule(action_uuid=action_uuid, action=action, state_uuid=state_uuid, value=value))

    def add_file(self, path: str, body: bytes, *, content_type: str) -> None:
        """Serve ``path`` from :meth:`fetch_file` (§5.4's extension point, in memory)."""
        self._files[path.strip("/").lower()] = (body, content_type)

    def inject(self, fault: Fault, **params: Any) -> None:
        """Arm ``fault`` with keyword parameters, or fire it on the open pass (§4.1, §4.1a).

        The enumeration, the call style and the parameters are the wire fake's:
        the two fakes are steered by one vocabulary (§12.2). What the fake then
        does is what the client would observe — the §7.4 row of the code the
        fault carries — never what a socket would carry.

        ``route=`` and ``path=`` pick the moment they pick on the wire. A socket
        fault or an ``LL_CODE_*`` armed with ``route=`` waits for the first
        command whose text starts with it and fires on that command instead of
        answering it; naming the structure download — ``route="data/LoxAPP3.json"``
        — it fires on that request inside ``connect()``, which is the websocket
        request the client makes (transport §3.4). ``HTTP_STATUS`` takes
        ``path=`` and waits for the HTTP request it names: the probe
        ``connect()`` makes, or the ``sys_info``/``fetch_file`` read. The
        structure download is not an HTTP request, so a status naming
        ``data/LoxAPP3.json`` never fires; it stays armed, waiting for a request
        the fake never makes (§4.1a). Without ``path=`` an ``HTTP_STATUS`` acts
        on the pass at ``inject``, which in memory is the HTTP phase of the pass
        itself.

        Raises:
            ValueError: the fault cannot be armed without one of its parameters,
                or the call carries a selector this fault does not use.
        """
        required = REQUIRED_PARAMETERS.get(fault)
        if required is not None and required not in params:
            message = f"{fault.value} needs {required}="
            raise ValueError(message)
        self._refuse_a_stray_selector(fault, params)
        armed = _Armed(count=int(params.get("count", 1)), params=dict(params))
        self._faults[fault] = armed  # re-arming replaces: counts never add up (§4.1)
        if fault is Fault.CHANGE_LAST_MODIFIED:
            self._faults.pop(fault, None)
            self.set_last_modified(str(params.get("last_modified", f"{self._last_modified()}+1")))
            return
        if "route" in params or "path" in params:
            return  # fires on the matching command or request instead (§4.1a)
        if (fault in _ACTS_ON_THE_PASS and self._connected) or (fault in LL_CODE_OF and self._connected):
            self._fire(fault, armed)

    def _refuse_a_stray_selector(self, fault: Fault, params: Mapping[str, Any]) -> None:
        """Refuse a selector this fault never consults (§4.1a).

        ``route=`` belongs to a socket fault or an ``LL_CODE_*``, ``path=`` to
        ``HTTP_STATUS``. A selector on any other fault would be accepted and then
        ignored: the fault would stay armed for a match that can never come, or
        fire on a request it does not name.

        Raises:
            ValueError: the call carries ``route=`` or ``path=`` on a fault that
                does not use it.
        """
        if "route" in params and fault not in SOCKET_FAULTS and fault not in LL_CODE_OF:
            message = f"{fault.value} takes no route="
            raise ValueError(message)
        if "path" in params and fault is not Fault.HTTP_STATUS:
            message = f"{fault.value} takes no path="
            raise ValueError(message)

    def clear_faults(self) -> None:
        """Disarm every fault (testing §4.1)."""
        self._faults.clear()

    def set_last_modified(self, stamp: str) -> None:
        """Move the structure's marker and announce the reload (§4.2, transport §7.7)."""
        document = self._document_with(stamp)
        self._parsed = parse_structure(document)
        if self._applied is not None:
            self._applied = self._parsed
            self._index_controls()
        self._post_event(StructureChanged(last_modified=stamp))

    def _last_modified(self) -> str:
        """Return the marker the applied structure carries."""
        return self._parsed.last_modified

    def _document_with(self, stamp: str) -> Mapping[str, Any]:
        """Return the served document with its ``lastModified`` moved to ``stamp``."""
        document = dict(self._raw())
        document["lastModified"] = stamp
        return document

    def _raw(self) -> Mapping[str, Any]:
        """Return the raw document the parsed structure carries (SR-1.6, read-only)."""
        return self._parsed.raw

    # ------------------------------------------------------------- fault outcomes

    def _fail_the_attempt(self) -> None:
        """Raise what a fault armed before the pass opened makes this attempt meet (§4.1a, §12.4).

        The wire's ``connect()`` runs the probe and then the structure download,
        and raises out of it as soon as either meets a fault; the pass never
        opened, so nothing is counted as a reconnect (transport §1.4, §7.4). The
        probe is an HTTP request, the structure download is a request on the
        authenticated socket: a ``route=`` fault reaches the second and an
        ``HTTP_STATUS`` never does (§12.4).

        Raises:
            LoxoneError: the row of the fault this attempt met, or the client's
                refusal of an answer that is not the structure (transport §3.4).
        """
        met = next(
            ((fault, armed) for fault, armed in list(self._faults.items()) if self._meets_the_attempt(fault, armed)),
            None,
        )
        if met is None:
            return
        fault, armed = met
        self._spend(fault)
        # The probe is the request the attempt opens with: an HTTP status is the
        # only fault that can answer it, so any other fault met here ended the
        # attempt after the probe had answered and left its record behind (§12.3).
        self._probed = fault is not Fault.HTTP_STATUS
        self._abandon_the_attempt()
        raise self._attempt_error(fault, armed)

    def _meets_the_attempt(self, fault: Fault, armed: _Armed) -> bool:
        """Return whether the attempt ``connect()`` is making meets this armed fault (§4.1a, §12.4)."""
        route = armed.params.get("route")
        if route is not None:
            # The structure download is the one request of the attempt a route can
            # name (§4.1a); a route naming anything else waits for its command.
            return _starts_with(_STRUCTURE_REQUEST, str(route))
        if fault is Fault.HTTP_STATUS:
            return self._names_the_probe(armed)
        return fault in _ACTS_ON_THE_PASS

    def _names_the_probe(self, armed: _Armed) -> bool:
        """Return whether a ``path=`` names the probe, the one HTTP request ``connect()`` makes (§4.1a)."""
        path = armed.params.get("path")
        return path is None or _starts_with(_PROBE_PATH, str(path))

    def _attempt_error(self, fault: Fault, armed: _Armed) -> LoxoneError:
        """Return what the request this fault met raises, after the ending its row earns (§12.4)."""
        row, close_code = self._row_of(fault, armed)
        if fault is Fault.HTTP_STATUS:
            if not row.retry:
                self._end_fatally(row, None, announce=False)
            return self._http_error(int(armed.params["code"]))
        if fault in LL_CODE_OF:
            # A code where the structure should be is not the document the version
            # token announced, and the client refuses it as a connection error
            # (transport §3.4); no row of §7.4 is applied, because a reply is not
            # a signal.
            return LoxoneConnectionError(_NOT_THE_STRUCTURE_MESSAGE)
        if row.retry:
            return LoxoneConnectionError(_SOCKET_FAULT_MESSAGE, reason=row.reason)
        self._end_fatally(row, close_code, announce=False)
        return self._fatal_error()

    def _abandon_the_attempt(self) -> None:
        """Forget the pass this attempt was opening: no structure applied, no reconnect counted (§12.4)."""
        self._applied = None
        self._connected = False

    def _fire_http_status(self, path: str) -> None:
        """Answer ``path`` with the armed ``HTTP_STATUS`` that names it (§4.1a, §3.6).

        The read fails and nothing else does: the answer is the transport §3.6
        error that status maps to, which is the class the wire raises for the
        same request, and the pass stays as it was — a read that met an HTTP
        status is not a pass that ended (measured, §12.4).

        Raises:
            LoxoneConnectionError: the row retries an out-of-service 503, a 500,
                a 429.
            LoxoneAuthError: the row is fatal (423, 477).
            LoxoneUnsupportedError: 404, the HTML page of an unknown route.
        """
        armed = self._faults.get(Fault.HTTP_STATUS)
        if armed is None:
            return
        named = armed.params.get("path")
        if named is not None and not _starts_with(path, str(named)):
            return
        self._spend(Fault.HTTP_STATUS)
        raise self._http_error(int(armed.params["code"]))

    def _fire(self, fault: Fault, armed: _Armed) -> None:
        """Apply the §7.4 row of the code ``fault`` carries, then spend one firing (§4.2)."""
        self._spend(fault)
        row, close_code = self._row_of(fault, armed)
        if not row.retry:
            self._end_fatally(row, close_code)
            return
        if row.event == "slots_exhausted":
            self._post_event(SlotsExhausted(code=close_code or 4008))
        elif row.event == "out_of_service":
            self._post_event(OutOfService())
        self._reconnect(reason=row.reason, close_code=close_code)

    def _row_of(self, fault: Fault, armed: _Armed) -> tuple[ClosePolicy, int | None]:
        """Return the transport §7.4 row for ``fault`` and the close code it closes with, if any.

        The table is the transport's, read here rather than restated (§12.4): an
        ``LL_CODE_*`` fault lands in :data:`LL_POLICY`'s row for its code, the
        out-of-service and authentication-deadline faults land in the row of the
        signal they carry, and a ``CLOSE_*`` fault lands in
        :func:`close_policy`'s row for its code — an unlisted code in the
        unknown-close-code row, which is the point of ``CLOSE_CODE``.
        """
        from aioloxone.transport.policy import LL_POLICY, close_policy  # noqa: PLC0415 - see _row_of

        if fault in LL_CODE_OF:
            return LL_POLICY[LL_CODE_OF[fault]], None
        if fault is Fault.HTTP_STATUS:
            return self._http_row(int(armed.params["code"])), None
        if fault is Fault.OUT_OF_SERVICE:
            return LL_POLICY[503], None
        if fault is Fault.AUTH_TIMEOUT:
            return LL_POLICY[420], None
        default = CLOSE_CODE_OF.get(fault, _CLOSE_CODE_OF_FAULT.get(fault, _CONNECTION_LOST_CODE))
        code = int(armed.params.get("code", default))
        return close_policy(code), None if fault in _NO_FRAME else code

    def _http_row(self, status: int) -> ClosePolicy:
        """Return the §7.4 row of an HTTP status, through the transport's own error map (§3.6)."""
        from aioloxone.transport.policy import classify  # noqa: PLC0415 - reads aiohttp's package

        return classify(self._http_error(status)).policy

    def _http_error(self, status: int) -> LoxoneError:
        """Return the transport §3.6 error of an HTTP status, read from the transport (§3.6, §12.4)."""
        from aioloxone.transport.http import http_error  # noqa: PLC0415 - reads aiohttp's package

        return http_error(status, html_404=status == _NOT_FOUND)

    def _end_fatally(self, row: ClosePolicy, close_code: int | None, *, announce: bool = True) -> None:
        """Apply a never-retried row: the state, the ``AuthRequired`` event and the error (§4.2).

        The lifecycle flip is posted before the row's event, the order the wire's
        supervisor produces (a close is classified after the socket is gone), so a
        consumer reads the same sequence from either fake.

        ``announce=False`` is the ending a bootstrap attempt meets: no stream was
        ever armed, so there is nothing the flip could be delivered to — and the
        wire delivers nothing on that path either, its supervisor not having
        classified the close (§12.4). The state still carries the ending.
        """
        self._fatal = row.error
        self._fatal_reason = row.reason
        self._connected = False
        self._set_state(ConnectionState.AUTH_REQUIRED, reason=row.reason, close_code=close_code, announce=announce)
        if announce:
            self._post_event(AuthRequired(reason=row.reason or ""))

    def _reconnect(self, *, reason: str | None, close_code: int | None) -> None:
        """End the pass and come back at once: ``RECONNECTING`` then ``CONNECTED`` (§4.2, §7.4).

        The wire client waits out a back-off; the fake has nothing to wait for,
        so the two flips are delivered in order in one tick. The reason and the
        close code ride the ``RECONNECTING`` flip, where §7.4 puts them. A pass
        that never armed comes back to ``CONNECTING`` and no further: ``CONNECTED``
        is what arming announces (transport §1.4, §3.7 step 3), never a reconnect.
        """
        if not self._connected:
            return
        self._reconnects += 1
        self._set_state(ConnectionState.RECONNECTING, reason=reason, close_code=close_code)
        if self._ever_connected:
            self._set_state(ConnectionState.CONNECTED)

    def _spend(self, fault: Fault) -> None:
        """Count one firing off; the fault is disarmed when its count runs out (§4.1).

        The faults that hold until :meth:`clear_faults` never count down (§4.1a).
        """
        if fault in _HOLDS:
            return
        armed = self._faults.get(fault)
        if armed is None:  # pragma: no cover - every caller holds the armed record
            return
        if armed.count <= 1:
            self._faults.pop(fault, None)
            return
        self._faults[fault] = _Armed(count=armed.count - 1, params=armed.params)

    async def _answer_from_faults(self, text: str) -> None:
        """Answer a command out of the armed faults, before any echo rule (§4.1a, §5.4).

        Raises:
            LoxoneCommandRejected: an ``LL_CODE_*`` fault whose ``route=`` matches
                answered this command with its code.
            LoxoneAuthError: the row of the fault that fired is fatal (423: the
                user is disabled; 4003: blocked).
            LoxoneConnectionError: a socket fault whose ``route=`` matches ended
                the pass this command arrived on, and its row is retryable.
            LoxoneTimeoutError: ``STALL`` or ``NO_REPLIES`` is armed.
        """
        if self._faults.get(Fault.STALL) is not None or self._faults.get(Fault.NO_REPLIES) is not None:
            await asyncio.sleep(self._command_timeout)
            message = "the fake device answered nothing"
            raise LoxoneTimeoutError(message, reason=ErrorReason.WATCHDOG)
        delayed = self._faults.get(Fault.REPLY_DELAY)
        if delayed is not None:
            await asyncio.sleep(float(delayed.params["seconds"]))
        for fault, armed in list(self._faults.items()):
            if fault not in LL_CODE_OF and fault not in SOCKET_FAULTS:
                continue
            route = armed.params.get("route")
            if route is None or not _starts_with(text, str(route)):
                continue
            row, _close = self._row_of(fault, armed)
            self._fire(fault, armed)
            if self._fatal is not None:
                message = "the fake device answered a non-success code"
                raise self._fatal(message, reason=self._fatal_reason)
            if fault in SOCKET_FAULTS:
                # §4.1a: the socket the command arrived on is gone, so the command
                # is never answered — the write it carried met the row's error.
                raise LoxoneConnectionError(_SOCKET_FAULT_MESSAGE, reason=row.reason)
            raise LoxoneCommandRejected(LL_CODE_OF[fault])

    def _refuse_if_closed(self) -> None:
        """Refuse a call on a closed session (contract §Lifecycle)."""
        if self._closed:
            message = "the session is closed"
            raise LoxoneConnectionError(message)

    def _refuse_without_a_pass(self) -> None:
        """Refuse a call that needs an open pass, or raise the fatal error that ended it."""
        if self._fatal is not None:
            raise self._fatal(self._fatal_message(), reason=self._fatal_reason)
        if not self._connected:
            message = "no open pass; await connect() first"
            raise LoxoneConnectionError(message)

    def _fatal_message(self) -> str:
        """Return the secret-free message of the fatal ending the fake is replaying."""
        return f"the fake device ended the session ({self._fatal_reason or 'fatal'})"

    def _fatal_error(self) -> LoxoneError:
        """Return the error of the fatal ending this session replays, secret-free (§4.2)."""
        fatal = self._fatal
        if fatal is None:  # pragma: no cover - a fatal row carries its own class (§7.4)
            return LoxoneConnectionError(self._fatal_message())
        return fatal(self._fatal_message(), reason=self._fatal_reason)

    # ------------------------------------------------------------- state and delivery

    def _set_state(
        self,
        state: ConnectionState,
        *,
        reason: str | None = None,
        close_code: int | None = None,
        announce: bool = True,
    ) -> None:
        """Move to ``state`` and announce it only on a real flip (transport §1.4)."""
        if state is ConnectionState.RECONNECTING and not self._ever_connected:
            state = ConnectionState.CONNECTING
        if state is ConnectionState.CONNECTED:
            self._ever_connected = True
        if state is self._state:
            return
        self._state = state
        if announce:
            self._post_event(ConnectionChanged(state=state, reason=reason, close_code=close_code))

    def _apply_state(self, uuid: str, raw: float | str) -> StateValue:
        """Store one confirmed value, settle the read-backs waiting on it, and deliver it (§5.2).

        The value is redacted through the structure's own rule first (structure.md
        SR-7.2), exactly as the transport does it: a credential-bearing state is
        never delivered raw, on the text table or on the value table. Returns the
        value as it was stored.
        """
        shown = self._parsed.index.redact_value(uuid, raw)
        value = StateValue(
            value=shown if isinstance(shown, str | float) else json.dumps(shown), ts=datetime.now(UTC), confirmed=True
        )
        self._states[uuid] = value
        for waiter in self._verify_waiters.get(uuid, []):
            if not waiter.done():
                waiter.set_result(value)
        self._post("state", uuid, value)
        return value

    def _post_event(self, event: SessionEvent) -> None:
        """Queue one event for the event subscribers and its filtered view (transport §4.4.1)."""
        self._post("event", None, event)

    def _post(self, kind: str, uuid: str | None, payload: object) -> None:
        """Queue one delivery; a closed session delivers nothing."""
        if self._closed:
            return
        self._queue.append((kind, uuid, payload))
        self._idle.clear()
        self._wake.set()

    def _start_dispatcher(self) -> None:
        """Start the one delivery task, if it is not running."""
        if self._dispatcher is None or self._dispatcher.done():
            self._dispatcher = asyncio.create_task(self._dispatch(), name="aioloxone-fake-client-dispatch")

    async def _stop_dispatcher(self) -> None:
        """Stop the delivery task once everything it was given has been delivered."""
        dispatcher = self._dispatcher
        if dispatcher is None or dispatcher.done() or dispatcher is asyncio.current_task():
            return
        dispatcher.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await dispatcher
        self._dispatcher = None

    async def _dispatch(self) -> None:
        """Deliver everything queued, in order, until the session closes."""
        while True:
            await self._wake.wait()
            self._wake.clear()
            await self._deliver_queued()

    async def _deliver_queued(self) -> None:
        """Deliver everything in the queue, in order, then mark the session idle (§4.4)."""
        while self._queue:
            kind, uuid, payload = self._queue.popleft()
            await self._deliver(kind, uuid, payload)
        self._idle.set()

    async def _deliver(self, kind: str, uuid: str | None, payload: object) -> None:
        """Hand one item to its subscribers; a failing callback is logged and never ends delivery (§4.4.4)."""
        for callback in self._targets(kind, uuid, payload):
            try:
                result = callback(payload)
                if inspect.isawaitable(result):
                    await result
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - a subscriber's defect is logged, never fatal (§4.4.4)
                _LOGGER.warning("a subscriber callback raised %s; delivery continues", type(exc).__name__)

    def _targets(self, kind: str, uuid: str | None, payload: object) -> list[_Callback]:
        """Return the subscribers one item goes to: the uuid's, or the event's filtered views (§4.4.3)."""
        if kind == "state":
            return list(self._state_subscribers.get(uuid or "", []))
        targets = list(self._event_subscribers)
        if isinstance(payload, ConnectionChanged):
            targets += self._connection_subscribers
        elif isinstance(payload, StructureChanged):
            targets += self._structure_subscribers
        return targets

    async def _drained(self) -> None:
        """Wait until everything queued so far has been delivered (unless a callback asks).

        With no dispatcher running — a pass that never armed, or one the fake
        never opened — there is nothing to wait for and waiting would never end:
        this task delivers the queue itself, the way the client's teardown
        becomes the dispatcher for its final events (transport §7.6), so
        ``close()`` returns on every path the client returns on (§12.3).
        """
        dispatcher = self._dispatcher
        if dispatcher is None or dispatcher.done():
            await self._deliver_queued()
            return
        if dispatcher is asyncio.current_task():
            return
        await self._idle.wait()


def _starts_with(text: str, route: str) -> bool:
    """Return whether ``text`` starts with ``route``, a leading ``/`` ignored on both (§4.1a)."""
    return text.lstrip("/").lower().startswith(route.lstrip("/").lower())


def _evaluate(predicate: str, value: float | str) -> bool:
    """Return whether ``value`` satisfies one ``'OP LITERAL'`` predicate (`schema/contract-v1.json`).

    The mini-language is the record's, and the transport's reader is the one
    implementation of it: read here, never restated (§5.2).
    """
    from aioloxone.transport.rules import evaluate_predicate  # noqa: PLC0415 - aiohttp's package again

    return evaluate_predicate(predicate, value)


#: The static half of §12.2: the fake is assignable to the one type a consumer
#: relies on, so a member the contract grows and this class does not implement
#: fails ``mypy`` instead of failing a consumer's test run. A type-checking
#: block, because the assertion has no runtime meaning.
if TYPE_CHECKING:

    def _conforms_to_the_contract(client: FakeClient) -> MiniserverSession:
        """Hand the fake to a consumer that asked for a contract-shaped session (testing §12.2)."""
        return client
