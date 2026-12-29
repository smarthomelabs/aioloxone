"""``MiniserverClient``: the asyncio Miniserver session (transport §3-§8).

The two-phase public shape of transport §3.7 (CG-G10-1's interim rule):

1. :meth:`MiniserverClient.connect` — the HTTP phase (API-key probe, public
   key) on the caller's injected session, then the websocket: the key exchange
   as the first act on the socket (§3.2), authentication through the
   :class:`~aioloxone.protocol.auth.AuthMachine`, the version token and the
   cache-gated structure download on the authenticated socket (§3.4). It
   returns with :attr:`~MiniserverClient.structure` readable, no
   ``enablebinstatusupdate`` sent and no ``ConnectionChanged`` emitted.
2. :meth:`MiniserverClient.start_updates` — ``enablebinstatusupdate``, then
   the first ``ConnectionChanged(CONNECTED)`` once §3.5's predicate holds. It
   also arms the :class:`~aioloxone.transport.supervisor.Supervisor` (§7.1):
   from then on every pass that ends is followed by another one — the whole
   sequence again, ``enablebinstatusupdate`` included — until :meth:`close`
   or a fatal row of the policy table.

:meth:`MiniserverClient.run` is exactly ``connect()`` then ``start_updates()``
(CG-G10-1 interim rule 6), and then waits until the session ends.

Task layout (transport §1.3): one session task runs the passes and, between
them, the supervisor. Each pass runs **inline** in that task and owns an
``asyncio.TaskGroup`` whose children are the receive loop, the watchdog, the
keepalive loop and the token-refresh loop (plus a live structure re-check when
the ``modifications`` state moves). Subscriber callbacks run in a third kind
of task, the **dispatcher** (transport §4.4): a sibling of the session task
that drains one FIFO queue, so no callback ever runs inside a pass. ``close()``
runs one shared teardown task that cancels the session task (the group cancels
its children); the dispatcher returns once its queue is empty and no session
task is alive, and nothing is left behind (§7.6).

Logging (transport §9): command lines go through
:func:`aioloxone.protocol.commands.command_for_log` only; no host, serial,
token, key, salt, hash, secured detail or structure content is logged.
"""

from __future__ import annotations

import asyncio
import builtins
import contextlib
import contextvars
import functools
import inspect
import json
import logging
from collections import deque
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, NoReturn, Self, cast

from aioloxone import errors as _errors
from aioloxone._reading import parse_json_text
from aioloxone.contract import (
    Command,
    CommandResult,
    ConnectionChanged,
    ConnectionState,
    DaytimerEvent,
    SessionEvent,
    SessionStats,
    Snapshot,
    StateValue,
    StructureChanged,
    StructureStore,
    Target,
    TextStateEvent,
    TokenChanged,
    TokenData,
    Unsubscribe,
    VerifySpec,
    WeatherEvent,
)
from aioloxone.errors import (
    ErrorReason,
    LoxoneAuthError,
    LoxoneCommandRejected,
    LoxoneConnectionError,
    LoxoneError,
    LoxoneInvalidCredentialsError,
    LoxoneLockedError,
    LoxoneOutOfServiceError,
    LoxoneProtocolError,
    LoxoneTimeoutError,
    LoxoneUnsupportedError,
)
from aioloxone.protocol import commands
from aioloxone.protocol.auth import (
    Authenticated,
    AuthEvent,
    AuthMachine,
    Emit,
    Fail,
    SecuredCommandExpired,
    SecuredCommandQueue,
    SecuredRequest,
    Send,
    Token,
    TokenKilled,
    secured_reply_failure,
)
from aioloxone.protocol.crypto import (
    Salt,
    SessionKey,
    decrypt_control,
    encrypt_command,
    load_miniserver_public_key,
    rsa_encrypt_session_key,
)
from aioloxone.protocol.framing import FrameDecoder
from aioloxone.protocol.ll import AUTH_COMMANDS, BareJson, HtmlError, LLResponse, ParsedReply, parse_ll
from aioloxone.protocol.messages import (
    BinaryFile,
    DaytimerTable,
    KeepaliveReply,
    Message,
    TextFile,
    TextReply,
    TextTable,
    ValueTable,
    WeatherTable,
    to_contract_events,
)
from aioloxone.structure import Control, is_writable, parse_firmware_version, parse_lock, parse_structure
from aioloxone.structure.locks import UNLOCKED
from aioloxone.transport import reads, tuning
from aioloxone.transport.cloud import (
    CLOUDDNS_URL,
    REMOTE_CONNECT_URL,
    DialTarget,
    ParsedUrl,
    parse_url,
    resolve_remote,
    tls_dial_target,
    ws_url,
)
from aioloxone.transport.http import ApiKeyInfo, HttpApi, Sleep, decide_tls
from aioloxone.transport.policy import PASSWORD_REJECTED, AuthFailureLedger, classify
from aioloxone.transport.rules import (
    evaluate_predicate,
    fenc_reply,
    fenc_value,
    initial_tables_complete,
    ll_envelope_prefix,
    opens_a_document,
    plan_dial,
    refuses_file_request,
    tls_port_for_upgrade,
)
from aioloxone.transport.supervisor import PassEnding, Supervisor
from aioloxone.transport.websocket import Clock, Form, Outstanding, ReplyRouter, SystemClock, WebsocketChannel

if TYPE_CHECKING:
    import random
    import ssl as _ssl

    import aiohttp
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

    from aioloxone.structure.model import Structure

__all__ = ["STRUCTURE_FILE", "MiniserverClient", "probe"]

_LOGGER: Final = logging.getLogger(__name__)

#: The structure download request [D v16 p. 24-25]; plain, on the authenticated
#: socket (transport §3.4). Never sent under ``enc``/``fenc``.
STRUCTURE_FILE: Final[str] = "data/LoxAPP3.json"

_CODE_OK: Final[int] = 200
#: The credentials-rejection code a below-the-line connect() error carries (transport §7.5).
_LL_UNAUTHORISED: Final[int] = 401
_CALLBACK = Callable[[Any], Any]

#: The session whose dispatcher is running the current callback (transport §4.4.6).
#: Set around each callback call; every task a callback creates inherits it.
_DISPATCHING: Final[contextvars.ContextVar[object | None]] = contextvars.ContextVar(
    "aioloxone_dispatching", default=None
)


@dataclass(frozen=True, slots=True)
class _StateDelivery:
    """One queued state value; its subscribers are read when it is delivered (transport §4.4.2)."""

    uuid: str
    value: StateValue


#: One dispatch queue item: a state value, a contract event, or a barrier marker (transport §4.4.6).
type _Item = _StateDelivery | SessionEvent | asyncio.Future[None]


@dataclass(eq=False, slots=True)
class _Subscription:
    """One registration (transport §4.4.2): its callback, and the queue position its state values start after.

    Identity is the registration, never the callable: the same callable
    registered twice is two subscriptions, and an unsubscribe handle ends
    only its own.
    """

    callback: _CALLBACK
    since: int
    number: int = 0
    active: bool = True


@dataclass(eq=False, slots=True)
class _Bootstrap:
    """One first pass in progress, shared by every concurrent ``connect()`` and ``run()`` (transport §3.7).

    Attributes:
        outcome: The pass's own result: ``None``, or its unjudged error.
        delivered: The one barrier marker enqueued when the outcome was
            settled; every participant waits for it (§4.4.6).
        cancelled: The caller running the pass was cancelled.
        judged: ``connect()``'s §7.5 judgement already ran for this pass.
        verdict: What every ``connect()`` participant raises, once judged.
        runners: The ``run()`` calls taking part. While one does, a 401
            outcome keeps the bootstrap published until ``run()`` has handed
            it to the supervisor, so a ``connect()`` arriving in between joins
            it instead of starting a second first pass (review P.6b item 2).
    """

    outcome: asyncio.Future[None]
    delivered: asyncio.Future[None] | None = None
    cancelled: bool = False
    judged: bool = False
    verdict: BaseException | None = None
    runners: int = 0


@dataclass(slots=True)
class _PassArtifacts:
    """What one dial-and-login sequence resolves, kept as one unit.

    The dial phase fills in ``dial``, ``probe``, ``target`` and ``public_key``;
    the auth phase fills in ``session_key`` and rotates ``salt``. A reconnect
    installs a fresh instance instead of leaving the previous pass's material
    behind (the probe and target stay readable after the pass ends, which is
    what :attr:`MiniserverClient.probe` and :attr:`MiniserverClient.target`
    promise).
    """

    dial: DialTarget | None = None
    probe: ApiKeyInfo | None = None
    target: Target | None = None
    public_key: RSAPublicKey | None = None
    session_key: SessionKey | None = None
    salt: Salt | None = None


#: The ports a probe may name: one octet pair, refused outside the range (§2.1).
_PORT_FLOOR: Final[int] = 1
_PORT_CEILING: Final[int] = 65535


def _probe_target(address: ParsedUrl, ssl: object, expected_serial: str | None, port: int | None = None) -> DialTarget:
    """Apply the caller's §2.3 choice and §2.6 TLS name before either direct probe [P]."""
    decision = decide_tls(address.scheme if address.scheme_given else None, ssl, None)
    if port is None:
        port = tls_port_for_upgrade(address.port) if decision.tls and not address.scheme_given else address.port
    target = DialTarget(scheme="https" if decision.tls else "http", host=address.host, port=port)
    return tls_dial_target(target, expected_serial)


async def probe(  # noqa: PLR0913 - caller session, address, three connection options and the retry seam
    session: aiohttp.ClientSession,
    host: str,
    *,
    port: int | None = None,
    ssl: _ssl.SSLContext | bool | None = None,
    expected_serial: str | None = None,
    sleep: Sleep | None = None,
) -> ApiKeyInfo:
    """Read one Miniserver's API-key probe without building a session (transport §2.1-§2.7).

    The one call a discovery or configuration flow needs before it knows
    whether to build a session at all: reachability, the serial, the firmware
    version and the ``httpsStatus`` the TLS decision reads (§2.7). It sends
    exactly the probe — no key exchange, no websocket, no authentication, no
    token — and returns the typed result, whose ``repr`` hides the serial.

    The TLS value uses §2.3's decision, dialled directly: an explicit scheme in
    ``host`` or a context in ``ssl`` is the caller's TLS choice, ``ssl=False``
    is the plain choice, and only "no choice" — no scheme **and** ``ssl=None`` —
    lets the probe decide, which is why the no-choice branch probes over plain
    HTTP and reports the answer in ``ApiKeyInfo.https_status`` rather than
    guessing a port. The port follows the decided scheme: ``port`` when given,
    else the input's own, else the scheme's default — and a TLS choice on a
    scheme-less input dials the HTTPS default (§2.3's upgrade,
    :func:`tls_port_for_upgrade`). A direct session starts with the same
    probe and can then upgrade an automatic HTTP choice (§2.3) [P].

    Args:
        session: The caller's ``aiohttp.ClientSession`` (§1.2); the library
            never creates one.
        host: A bare host, or one URL as :func:`parse_url` accepts it (§2.1).
        port: The port to dial; ``None`` keeps the one the input names, else
            the decided scheme's default.
        ssl: ``False`` for plain, ``None`` for "no choice" (§2.3), or a
            caller-built ``SSLContext`` (built outside the loop).
        expected_serial: Trusted direct device identity, required for TLS at
            an IP. Comparison ignores colons and ASCII case (§2.6) [P].
        sleep: The retry back-off (a test seam, §3.3); the event loop's sleep
            when ``None``.

    Returns:
        The typed probe result (§2.7).

    Raises:
        LoxoneConnectionError: An unreachable device, bad address, conflicting
            choices (``url-choice``), identity mismatch (``serial-mismatch``), or TLS at an IP
            without a configured serial (``tls-target-no-serial``).
        LoxoneTimeoutError: the device did not answer inside the §3.3 budget.
        LoxoneError: the §3.6 class of an answered non-200 status, and
            ``probe-reply-unparsable`` (§2.7).
    """
    if port is not None and not _PORT_FLOOR <= port <= _PORT_CEILING:
        message = "the address carries an unusable port"
        raise LoxoneConnectionError(message, reason=ErrorReason.URL_HOST)
    target = _probe_target(parse_url(host), ssl, expected_serial, port)
    wait = sleep if sleep is not None else asyncio.sleep
    api = HttpApi(session, target, ssl=True if ssl is None else ssl, sleep=wait, serial=expected_serial)
    info, _final_url = await api.probe_api_key()
    info.check_serial(expected_serial)
    return info


class MiniserverClient:
    """One Miniserver session, implementing :class:`aioloxone.contract.MiniserverSession` for one pass.

    Args:
        session: The caller's ``aiohttp.ClientSession``; the library never creates
            one (transport §1.2). Home Assistant passes
            ``async_get_clientsession(hass, verify_ssl=…)``.
        host: ``host``, ``host:port`` or a full ``http``/``https`` URL (§2.1).
        user: The Miniserver user.
        password: Pass ``None`` with a stored token to disable password login (§4.7).
            Otherwise this is the login password and it never leaves the auth machine's hash
            chain and appears in no log or ``repr``.
        ssl: ``False`` for plain, ``None`` for "no choice" (the probe decides,
            §2.3), or a caller-built ``SSLContext`` (built outside the loop).
            A context starts the probe over HTTPS, using port 443 on a
            scheme-less input even if it includes a plain port [P].
        token: A token persisted from an earlier ``TokenChanged``.
        client_uuid: This installation's persisted client identity; a fresh one
            is drawn when ``None`` (persist it with the token, CG-G10-10).
        structure_store: The persistent structure cache seam (CG-G10-3).
        remote_serial: Dial through Remote Connect / CloudDNS for this serial
            (§2.6) instead of ``host``. Remote Connect requires TLS, so
            ``ssl=False`` is refused with ``url-choice`` before resolution [P].
        expected_serial: Trusted serial for a direct connection, required for
            TLS at an IP (§2.6). Every probe must match, ignoring colons
            and ASCII case. A mismatch ends the session with ``serial-mismatch``.
            Combining this with ``remote_serial`` raises ``url-choice`` [P].
        clock: The time source; tests inject one so nothing sleeps on the wall clock.
        rng: The reconnect jitter source (transport §7.3); a seeded one in tests.
        auth_failures: The caller-owned history of the transient-401 window for
            :meth:`connect` (transport §7.5, owner ruling 2026-11-11). Pass the
            same :class:`~aioloxone.transport.policy.AuthFailureLedger` to every
            client built for one Miniserver, so the count survives a client
            that is thrown away after a failed setup. ``None`` keeps the
            history in this client only. It is read only with a stored
            ``token``; all clients sharing it must share one monotonic clock.
        command_timeout: Seconds one command waits for its reply.
        initial_tables_window: ``INITIAL_TABLES_WINDOW`` (§3.5).
        remote_connect_url: The Remote Connect service base (a test seam).
        clouddns_url: The CloudDNS service base (a test seam).
    """

    def __init__(  # noqa: PLR0913, PLR0915 - the contract's construction surface, keyword-only; one assignment per field
        self,
        session: aiohttp.ClientSession,
        host: str,
        *,
        user: str,
        password: str | None,
        ssl: _ssl.SSLContext | bool | None = None,
        token: TokenData | None = None,
        client_uuid: str | None = None,
        structure_store: StructureStore | None = None,
        remote_serial: str | None = None,
        expected_serial: str | None = None,
        clock: Clock | None = None,
        rng: random.Random | None = None,
        auth_failures: AuthFailureLedger | None = None,
        command_timeout: float = tuning.COMMAND_TIMEOUT,
        initial_tables_window: float = tuning.INITIAL_TABLES_WINDOW,
        remote_connect_url: str | None = None,
        clouddns_url: str | None = None,
    ) -> None:
        """Store the configuration; no I/O happens until :meth:`connect`."""
        self._http = session
        self._host = host
        self._user = user
        self._password = password
        self._ssl = ssl
        self._initial_token = token
        # The connect() grace window applies to a client built with a stored token
        # (owner ruling 2026-11-11); the machine may drop that token mid-pass.
        self._stored_token = token is not None
        self._auth_failures = auth_failures if auth_failures is not None else AuthFailureLedger()
        resolved_uuid = client_uuid or (token.client_uuid if token is not None else "")
        self._client_uuid: str = resolved_uuid or commands.new_client_uuid()
        self._structure_store = structure_store
        self._remote_serial = remote_serial
        self._expected_serial = expected_serial
        self._clock: Clock = clock or SystemClock()
        self._command_timeout = command_timeout
        self._tables_window = initial_tables_window
        self._remote_connect_url = remote_connect_url or REMOTE_CONNECT_URL
        self._clouddns_url = clouddns_url or CLOUDDNS_URL
        # Lifecycle.
        self._state = ConnectionState.CONNECTING
        self._closed = False
        self._updates_latched = False
        self._arming: asyncio.Future[None] | None = None
        self._delivering = False
        self._ever_connected = False
        self._pass_connected = False
        self._connected_at: float | None = None
        self._main: asyncio.Task[None] | None = None
        # The first pass in progress, shared by every concurrent connect() and run() (transport §3.7).
        self._boot: _Bootstrap | None = None
        # The first-pass rejection run() handed to the supervisor (one hand-over per error).
        self._graced: BaseException | None = None
        # The barrier marker of the first CONNECTED; later start_updates() calls reuse it.
        self._armed: asyncio.Future[None] | None = None
        # The one teardown every close() awaits, shielded (transport §7.6 rule 1).
        self._teardown: asyncio.Task[None] | None = None
        self._done: asyncio.Future[None] | None = None
        self._ended: asyncio.Future[LoxoneError] | None = None
        self._supervisor = Supervisor(
            self._reconnect_pass, flip=self._set_state, emit=self._emit, clock=self._clock, rng=rng
        )
        self._supervising = False
        # The pass.
        self._channel: WebsocketChannel | None = None
        self._router = ReplyRouter()
        self._decoder = FrameDecoder()
        self._artifacts = _PassArtifacts()
        self._machine: AuthMachine | None = None
        self._pass_authenticated = False
        self._auth_lock = asyncio.Lock()
        self._secured_lock = asyncio.Lock()
        self._secured_queue = SecuredCommandQueue()
        self._file_waiter: asyncio.Future[str] | None = None
        self._file_request = STRUCTURE_FILE  # what the outstanding file request asked for (§3.4)
        self._sent_at: float | None = None
        self._ack_at: float | None = None
        self._arrived: dict[int, float] = {}
        self._tables_done = asyncio.Event()
        self._weak_password_logged = False
        self._group: asyncio.TaskGroup | None = None
        self._holding = False
        self._held: list[ValueTable | TextTable | DaytimerTable | WeatherTable] = []
        # Data.
        self._token_data: TokenData | None = token
        self._cache: tuple[bytes, str] | None = None
        self._structure: Structure | None = None
        self._controls: dict[str, Control] = {}
        self._states: dict[str, StateValue] = {}
        self._verify_waiters: dict[str, list[asyncio.Future[StateValue]]] = {}
        # Subscribers (CG-1).
        self._state_subscribers: dict[str, list[_Subscription]] = {}
        self._event_subscribers: list[_Subscription] = []
        self._connection_subscribers: list[_Subscription] = []
        self._structure_subscribers: list[_Subscription] = []
        self._failed_subscribers: set[int] = set()
        self._registrations = 0  # the subscriber number a failure log names (§4.4.4)
        # Delivery (transport §4.4): one FIFO queue, one dispatcher task. One
        # counter orders enqueues and registrations (§4.4.2).
        self._queue: deque[tuple[int, _Item]] = deque()
        self._position = 0
        self._dispatcher: asyncio.Task[None] | None = None
        # Dispatchers stopped without the latch that are still unwinding: the
        # next one waits for them before it delivers (review P.6b item 4).
        self._retired: set[asyncio.Task[None]] = set()
        self._wake: asyncio.Future[None] | None = None
        self._dispatch_stopped = False
        self._generation = 0
        self._backlog_warned = False
        # Counters of closed passes (the live channel holds the current pass's).
        self._archived = [0, 0, 0, 0]

    @classmethod
    def token_only(  # noqa: PLR0913 - the same direct and cloud options as the constructor
        cls,
        session: aiohttp.ClientSession,
        host: str,
        *,
        user: str,
        token: TokenData,
        ssl: _ssl.SSLContext | bool | None = None,
        expected_serial: str | None = None,
        remote_serial: str | None = None,
        client_uuid: str | None = None,
    ) -> Self:
        """Build a stored-token session with no password fallback [P, auth §§4.7-4.8].

        Await ``connect()``, then ``kill_token()`` for best-effort revocation of
        this client's superseded token. Always ``close()`` in a finally block.
        An invalid token raises ``LoxoneTokenError`` from ``connect()``.
        """
        return cls(
            session,
            host,
            user=user,
            password=None,
            token=token,
            ssl=ssl,
            expected_serial=expected_serial,
            remote_serial=remote_serial,
            client_uuid=client_uuid,
        )

    # ------------------------------------------------------------------ contract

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
        if self._structure is None:
            message = "no structure has been applied yet; await connect() first"
            raise LoxoneConnectionError(message)
        return self._structure

    @property
    def stats(self) -> SessionStats:
        """Return the session counters (contract §SessionStats)."""
        counts = list(self._archived)
        since: float | None = None
        channel = self._channel
        if channel is not None:
            counts = [
                counts[0] + channel.messages_in,
                counts[1] + channel.messages_out,
                counts[2] + channel.bytes_in,
                counts[3] + channel.bytes_out,
            ]
            if channel.last_keepalive_reply is not None:
                since = self._clock.monotonic() - channel.last_keepalive_reply
        return SessionStats(
            messages_in=counts[0],
            messages_out=counts[1],
            bytes_in=counts[2],
            bytes_out=counts[3],
            reconnects=self._supervisor.reconnects,
            refresh_failures=self._machine.refresh_failures if self._machine is not None else 0,
            seconds_since_keepalive=since,
        )

    @property
    def token_rights(self) -> int | None:
        """Return the current token's raw ``tokenRights`` (CG-G10-9), undecoded."""
        token = self.token
        return token.token_rights if token is not None else None

    @property
    def https_status(self) -> int | None:
        """Return the probe's ``httpsStatus`` of the latest pass (transport §5.7)."""
        probe = self.probe
        return probe.https_status if probe is not None else None

    @property
    def target(self) -> Target:
        """Return the resolved target the latest pass dialled (transport §5.7, CG-G10-13).

        ``serial`` carries the probe's ``snr`` verbatim — hex/MAC text, per
        the owner ruling of 2026-11-10 (``docs/spec/contract-pending.md``);
        the transport fills it from the probe.

        Raises:
            LoxoneConnectionError: no pass has resolved a target yet.
        """
        if self._artifacts.target is None:
            message = "no target has been resolved yet; await connect() first"
            raise LoxoneConnectionError(message)
        return self._artifacts.target

    @property
    def probe(self) -> ApiKeyInfo | None:
        """Return the typed API-key probe of the latest pass (transport §2.7)."""
        return self._artifacts.probe

    @property
    def token(self) -> TokenData | None:
        """Return the token the session currently holds (persist it on ``TokenChanged``)."""
        return self._token_data

    @property
    def client_uuid(self) -> str:
        """Return the client identity this session authenticates as (CG-G10-10)."""
        return self._client_uuid

    async def connect(self) -> None:
        """Run §3.1 up to and including the structure (transport §3.7 step 1).

        A ``TokenChanged`` from the login is delivered before this returns or
        raises (owner ruling 2026-11-08, transport §3.1/§8.1). A direct
        identity mismatch reports CLOSED before raising [P, §2.6].

        With a stored ``token`` and a password, a credentials rejection (401) is judged by the
        §7.5 line the supervisor uses (owner ruling 2026-11-11): it is recorded
        in the ``auth_failures`` ledger, and below the line it raises a
        retryable :class:`~aioloxone.errors.LoxoneConnectionError` with
        ``code=401`` — a Miniserver that is still booting refuses a valid
        token. Only the rejection that crosses the line raises
        :class:`~aioloxone.errors.LoxoneInvalidCredentialsError` (and empties
        the ledger). Any other outcome of a pass empties it as well. Without a
        stored token the 401 is raised at once.

        Raises:
            LoxoneTokenError: the stored token is invalid in token-only mode [P, auth §4.7].
            LoxoneAuthError: credentials were refused (with
                a stored token: only past the §7.5 line); 4003, 4006 and LL 423
                at once.
            LoxoneConnectionError: unreachable, refused, a configuration
                refusal (``url-*``, ``probe-reply-unparsable``, ``remote-*``,
                ``tls-target-no-serial``, ``serial-mismatch``) raised before any auth traffic, a
                session whose supervisor already ended, or a stored-token 401
                below the §7.5 line (``code=401``).
            LoxoneUnsupportedError: an unknown route, or firmware below the floor.

        After a raise nothing keeps running (unless a concurrent :meth:`run`
        keeps the session alive in its own §7.5 window).

        Concurrent calls share one first pass with each other and with
        :meth:`run` (transport §3.7): it runs once, its outcome is judged once
        for every ``connect()`` caller — one ledger update — and every caller
        returns, or raises the same exception object, after the same delivery
        barrier. A waiting call that is cancelled cancels only itself. If the
        running call is cancelled, the waiting calls raise
        :class:`~aioloxone.errors.LoxoneConnectionError`. A call on a session
        whose first pass already succeeded returns at once.
        """
        boot = await self._first_pass_outcome()
        if boot is None:
            return
        try:
            self._raise_connect_verdict(boot)
        finally:
            await self._await_marker(boot.delivered)

    async def _first_pass_outcome(self, *, runner: bool = False) -> _Bootstrap | None:
        """Run the first pass, or join the one in progress, and return it once its outcome is settled.

        Args:
            runner: The caller is :meth:`run`; it releases a 401 bootstrap
                with :meth:`_release_boot` once its grace handoff is published.

        Returns:
            The shared first pass (its outcome may be an error, never raised
            here), or ``None`` when a pass is already up and none is starting.

        Raises:
            LoxoneConnectionError: the session is closed, or its supervisor ended.
            asyncio.CancelledError: the caller was cancelled; when it ran the
                pass, the pass ended first and the waiters see
                ``LoxoneConnectionError("connect() was cancelled")``.
        """
        boot = self._boot
        if boot is not None:
            boot.runners += runner
            try:
                # asyncio.wait never cancels the shared future for a cancelled waiter.
                await asyncio.wait({boot.outcome})
            except asyncio.CancelledError:
                boot.runners -= runner
                raise
            return boot
        if not self._may_start_pass():
            return None
        boot = _Bootstrap(outcome=asyncio.get_running_loop().create_future(), runners=int(runner))
        self._boot = boot
        try:
            await self._first_pass()
        except BaseException as exc:
            boot.cancelled = not isinstance(exc, Exception)
            self._settle_boot(boot, LoxoneConnectionError("connect() was cancelled") if boot.cancelled else exc)
            if boot.cancelled:
                raise
        else:
            self._settle_boot(boot, None)
        return boot

    def _settle_boot(self, boot: _Bootstrap, failure: BaseException | None) -> None:
        """Publish a first pass's outcome, with the one delivery barrier every participant waits for.

        A credentials rejection that a :meth:`run` participant hands to the
        supervisor stays published until :meth:`_release_boot`: the boot has
        one owner through the handoff (review P.6b item 2).
        """
        handoff = boot.runners > 0 and isinstance(failure, LoxoneInvalidCredentialsError) and not self._closed
        if not handoff:
            self._boot = None
        boot.delivered = self._mark()
        if failure is None:
            boot.outcome.set_result(None)
        else:
            boot.outcome.set_exception(failure)
            boot.outcome.exception()  # retrieved: every participant reads it from the bootstrap

    def _release_boot(self, boot: _Bootstrap | None) -> None:
        """Unpublish ``boot`` once :meth:`run` has handed its 401 to the supervisor (or left); idempotent."""
        if boot is not None and self._boot is boot:
            self._boot = None

    def _raise_connect_verdict(self, boot: _Bootstrap) -> None:
        """Raise what :meth:`connect` reports for ``boot``; the §7.5 judgement runs once per pass.

        Raises:
            BaseException: the verdict — the pass's own error, or §7.5's reading of it.
        """
        if not boot.judged:
            boot.judged = True
            boot.verdict = self._judged(boot)
        if boot.verdict is not None:
            raise boot.verdict

    def _judged(self, boot: _Bootstrap) -> BaseException | None:
        """Return :meth:`connect`'s reading of a first pass's outcome, touching the ledger once (ruling 2026-11-11)."""
        error = boot.outcome.exception()
        if error is None:
            self._auth_failures.clear()
            return None
        if boot.cancelled or self._closed or not isinstance(error, LoxoneError):
            return error  # a cancelled runner, close(), or a defect: nothing to judge
        try:
            self._judge_first_pass(error)
        except LoxoneError as judged:
            return judged
        return None  # pragma: no cover - _judge_first_pass always raises

    def _judge_first_pass(self, error: LoxoneError) -> NoReturn:
        """Raise what :meth:`connect` reports for a failed first pass (transport §7.5, ruling 2026-11-11).

        Raises:
            LoxoneConnectionError: a stored-token 401 below the §7.5 line
                (``code=401``), recorded in the ledger.
            LoxoneError: ``error`` itself — every other ending (the ledger is
                emptied), a 401 without a stored token, or the 401 that crosses
                the line (the ledger is emptied: the escalation is reported once).
        """
        if classify(error).policy is not PASSWORD_REJECTED:
            self._auth_failures.clear()
            raise error
        if not self._stored_token:
            raise error
        if self._auth_failures.record(self._clock.monotonic()):
            self._auth_failures.clear()
            raise error
        message = f"the Miniserver refused the stored login {self._auth_failures.failures} time(s); retry later"
        raise LoxoneConnectionError(message, code=_LL_UNAUTHORISED) from error

    def _may_start_pass(self) -> bool:
        """Return whether a first pass may start now; ``False`` while one already runs.

        Raises:
            LoxoneConnectionError: the session is closed, or its supervisor ended.
        """
        if self._closed:
            message = "the session is closed"
            raise LoxoneConnectionError(message)
        if self._main is not None and not self._main.done():
            return False
        if self._supervising:
            message = "the session has ended; build a new one"
            raise LoxoneConnectionError(message)
        return True

    async def _first_pass(self) -> None:
        """Start the session task and wait until its first pass applied the structure.

        The caller owns the pass while it waits: its cancellation ends the pass.
        A pass that failed on its own ends by itself, and this waits for that
        ending without cancelling it a second time (review P.6 item 5).
        """
        loop = asyncio.get_running_loop()
        ready: asyncio.Future[None] = loop.create_future()
        self._done = loop.create_future()
        # The HTTP phase runs inside the session task, so close() cancels it like
        # any other step and nothing (no public-key GET, no upgrade) follows a
        # close (transport §7.6).
        self._start_main(self._session_main(ready))
        main = cast("asyncio.Task[None]", self._main)
        try:
            await asyncio.wait({ready})
        except asyncio.CancelledError:
            await self._end_pass()
            raise
        failure = ready.exception()
        if failure is not None:
            await asyncio.wait({main})
            raise failure

    async def start_updates(self) -> None:
        """Arm the push stream: ``enablebinstatusupdate``, then ``CONNECTED`` (transport §3.7 step 3).

        Idempotent and latching: a concurrent second call waits for the first
        and sends nothing; a later call is a no-op that returns at once. Once
        the first ``CONNECTED`` is out the supervisor is armed (§7.1), and every
        later pass re-arms itself from the latch without the caller.

        A first call that fails ends the pass and un-latches, so ``connect()``
        then ``start_updates()`` may try again. What the failed pass queued for
        subscribers is delivered before the raise; a cancelled call instead
        cancels the running callback and drops it (transport §3.7).

        Raises:
            LoxoneConnectionError: the session is closed or has no open pass, or
                the pass failed before the first ``CONNECTED``.
            LoxoneTimeoutError: the value and text tables did not both arrive
                inside ``INITIAL_TABLES_WINDOW`` (§3.5).
        """
        if self._closed:
            message = "start_updates() on a closed session"
            raise LoxoneConnectionError(message)
        arming = self._arming
        if arming is not None:
            await asyncio.wait({arming})
            await self._await_marker(self._armed)
            arming.result()
            return
        arming = asyncio.get_running_loop().create_future()
        self._arming = arming
        self._armed = None
        self._updates_latched = True
        self._delivering = True
        try:
            await self._arm_updates()
        except BaseException as exc:
            await self._fail_arming(arming, exc)
            raise
        self._armed = self._mark()
        arming.set_result(None)
        await self._await_marker(self._armed)  # the first CONNECTED is delivered before this returns (§3.7)

    async def _fail_arming(self, arming: asyncio.Future[None], exc: BaseException) -> None:
        """End a first pass whose ``start_updates()`` failed; nothing keeps running (CG-G10-1 interim rule 4)."""
        cancelled = not isinstance(exc, Exception)
        self._arming = None
        self._updates_latched = False
        self._delivering = False
        if cancelled and not self._in_dispatch():
            self._stop_dispatch(latch=self._closed)  # the caller asked to stop now: drop, as close() does
        self._armed = self._mark()
        arming.set_exception(exc if not cancelled else LoxoneConnectionError("start_updates() was cancelled"))
        arming.exception()  # retrieved: a concurrent caller re-raises it
        await self._end_pass()
        if not cancelled:
            await self._await_marker(self._armed)  # what the pass queued is delivered before the raise

    async def run(self) -> None:
        """Keep the session alive in place: ``connect()``, ``start_updates()``, then supervise (transport §7.1).

        Exactly ``connect()`` followed by ``start_updates()`` (CG-G10-1 interim
        rule 6), then it waits while the supervisor reconnects pass after pass.
        It returns after :meth:`close`; cancelling it closes the session.

        A credentials rejection (401) on the first pass is not raised at once:
        it enters the supervisor's §7.5 window like any later one (owner ruling
        2026-11-11), with the session ``CONNECTING`` and no ``AuthRequired``
        until the window's line is crossed. Concurrent ``run()`` calls share
        that one window, and a concurrent ``connect()`` judges the same pass by
        its own rule, whichever call came first (transport §3.7).

        Raises:
            LoxoneAuthError: a fatal first-pass ending (4003, 4006, LL 423, or
                any other auth error), or a fatal row of the policy table later
                (``LoxoneUserBlockedError`` for 4003, ``LoxoneUserDisabledError``
                for 4006 / LL 423, ``LoxoneInvalidCredentialsError`` past the
                §7.5 window — the first pass included).
            LoxoneConnectionError: the first pass failed or a reconnect found a different device.
            Exception: a defect in this library, unchanged (§7.2).
        """
        try:
            boot = await self._first_pass_outcome(runner=True)
            try:
                if boot is not None:
                    try:
                        boot.outcome.result()
                    finally:
                        await self._await_marker(boot.delivered)
                await self.start_updates()
            except LoxoneInvalidCredentialsError as exc:
                if self._closed:
                    raise
                self._grace_first_pass(exc)
            finally:
                self._release_boot(boot)  # the successor is published: a new connect() may start
            try:
                await asyncio.shield(cast("asyncio.Future[None]", self._done))
            except Exception:
                await self._barrier()  # a final row's AuthRequired is delivered before the raise (§3.7)
                raise
        except asyncio.CancelledError:
            await self.close()
            raise

    def _grace_first_pass(self, error: LoxoneInvalidCredentialsError) -> None:
        """Hand a first-pass credentials rejection to the supervisor, once (owner ruling 2026-11-11).

        A booting Miniserver answers 401 to valid credentials (the 2026-09-02
        incident), so under :meth:`run` the first pass follows the same §7.5
        window as every later one: retried with back-off while the session stays
        ``CONNECTING``, and surfaced as ``AuthRequired`` only past the line. The
        bare :meth:`connect` still raises its own pass's error. Every ``run()``
        that shared the pass sees the same error object; only the first hands
        it over, the others wait for the same supervisor (review P.6 item 2).
        """
        if self._graced is error:
            return
        self._graced = error
        self._updates_latched = True
        self._delivering = True
        loop = asyncio.get_running_loop()
        arming: asyncio.Future[None] = loop.create_future()
        arming.set_result(None)  # run() armed the session: a later start_updates() is a no-op
        self._arming = arming
        self._armed = None
        self._done = loop.create_future()
        self._start_main(self._supervise(PassEnding(error=error, connected=False)))

    def _start_main(self, body: Coroutine[Any, Any, None]) -> None:
        """Start the session task; when it ends, wake the dispatcher so it can return (transport §4.4.2)."""
        main = asyncio.create_task(body, name="aioloxone-session")
        main.add_done_callback(self._wake_dispatcher)
        self._main = main

    def _raise_if_ended(self) -> None:
        """Raise the pass's own error when it ended while the caller waited (CG-G10-1 interim rule 4).

        Raises:
            LoxoneError: the error that ended the pass (a 4003 stays the fatal
                ``LoxoneUserBlockedError``), or the propagated defect.
        """
        ended = self._ended
        if ended is not None and ended.done():
            if ended.exception() is not None:
                raise cast("BaseException", ended.exception())
            raise ended.result()

    async def close(self) -> None:
        """Close the session: idempotent and latching; sends no ``killtoken`` (transport §7.6, §8.2).

        During a back-off or a pass it ends the session within one tick; the
        final event is ``ConnectionChanged(CLOSED)``. The rules of §7.6:

        * The latch is set by the call itself: no pass starts after it, not
          even a reconnect whose back-off ended in the same tick.
        * Every call, first, second or concurrent, waits for the one teardown.
        * Outside a callback it returns once ``ConnectionChanged(CLOSED)`` has
          been delivered. Awaited from a callback (or a task it created) it
          returns once the connection is closed, and ``CLOSED`` is delivered
          after that callback returns.
        * When no delivery is in progress, the teardown delivers the final
          events itself, so once ``state`` reads ``CLOSED`` no task of the
          session is left.
        * It never swallows its caller's cancellation: the teardown still
          finishes, but the running callback is cancelled and every event not
          yet delivered, ``CLOSED`` included, is dropped.
        * It is the awaited shutdown (§7.6 rule 6): awaited outside a callback,
          it returns only after every task the session started has ended. A
          host whose shutdown cancels background tasks without awaiting them
          awaits this in its own stop hook; cancelling :meth:`run` is not an
          awaited shutdown.
        """
        teardown = self._teardown
        if teardown is None:
            self._closed = True
            self._supervisor.stop()
            teardown = asyncio.create_task(self._close_now(), name="aioloxone-close")
            self._teardown = teardown
        in_dispatch = self._in_dispatch()
        if in_dispatch and self._dispatcher is teardown:
            return  # a callback of the final delivery: the connection is already closed
        try:
            await asyncio.shield(teardown)
            if not in_dispatch:
                await self._dispatch_drained()
        except asyncio.CancelledError:
            if not in_dispatch:
                self._stop_dispatch()
            raise

    async def _close_now(self) -> None:
        """Run the one teardown (transport §7.6 rule 1); it never waits for another task's delivery.

        With no dispatcher alive it becomes the dispatcher for the final
        events: ``CLOSED`` is delivered in this task, so the session's tasks
        end with it.
        """
        await self._supervisor.close()
        await self._end_pass()
        task = cast("asyncio.Task[None]", asyncio.current_task())
        dispatcher = self._dispatcher
        if not self._dispatch_stopped and (dispatcher is None or dispatcher.done()):
            self._dispatcher = task
        await self._set_state(ConnectionState.CLOSED)
        done = self._done
        if done is not None and not done.done():
            done.set_result(None)
        if self._dispatcher is task:
            try:
                await self._dispatch(linger=False)
            except asyncio.CancelledError:
                if not self._dispatch_stopped:
                    raise
                task.uncancel()  # a cancelled close() dropped the final delivery (§7.6 rule 4)

    async def kill_token(self) -> bool:
        """Request revocation on removal, after validation or on supersession (auth §4.8, transport §8.2).

        The whole call runs under ``_auth_lock``, the lock every auth-machine
        input takes — a pass's start, a refresh tick, the kill and its failure
        handling — so it never interleaves with a refresh or a re-authentication
        (P.7b review items 2-3). ``killtoken`` is sent only on the current pass
        once that pass has authenticated; then its own ``getkey`` precedes it
        (auth §4.4a). In every case, sent or not, every local copy of the token
        is forgotten afterwards — the machine's, :attr:`token`, and a
        constructor token not adopted yet — so no later pass presents it.

        ``close()`` never calls this, and the session stays supervised: a later
        pass can log in anew only if a password was configured.

        Returns:
            ``True`` only when ``killtoken`` was sent and answered ``Code 200``
            **inside an ``LL`` envelope** — the shape ``docs/spec/transport.md``
            §8.2 requires: a reply without an envelope is no acknowledgement,
            whatever its body, because an envelope-less body carries no code and
            the value a bare body would be read as (``200``) is a default, not
            the Miniserver's answer. Even then it is an acknowledgement, not a
            verified removal (``Code 200`` proves nothing on its own [O], auth
            §4.8). ``False`` when nothing was sent — no authenticated pass, or no
            token — or the kill was answered with another code, answered without
            an envelope, timed out or met a dead socket; the server-side entry
            then ages out on its own (auth §4.8).
        """
        async with self._auth_lock:
            acknowledged = False
            try:
                acknowledged = await self._send_kill()
            except LoxoneError as exc:
                _LOGGER.info("the token kill did not complete (%s); the local copy is discarded", type(exc).__name__)
            finally:
                self._forget_tokens()
            return acknowledged

    async def _send_kill(self) -> bool:
        """Send ``killtoken`` on the current authenticated pass; return whether it was acknowledged.

        Called under ``_auth_lock``. A pass that has not authenticated — a new
        pass still before its key exchange, or none — carries no kill, so the
        machine is not asked (P.7b review item 3).
        """
        machine = self._machine
        if machine is None or self._channel is None or not self._pass_authenticated:
            return False
        actions = machine.request_kill(self._clock.now())
        if not any(isinstance(action, Send) for action in actions):
            return False  # no token, or a state that carries no kill: nothing goes out
        reply = await self._drive(actions, watch="killtoken")
        # Only an LL envelope carries a ``Code``: a body without one is no
        # acknowledgement, whatever ``_code_of``'s default says (P.7c item 2).
        return isinstance(reply, LLResponse) and reply.code == _CODE_OK

    def _forget_tokens(self) -> None:
        """Forget every local copy of the token: the machine's, :attr:`token` and the constructor's (§8.2)."""
        if self._machine is not None:
            self._machine.forget_token()
        self._initial_token = None
        self._token_data = None

    async def wait_ended(self) -> LoxoneError:
        """Wait for the current pass to end and return why (the supervisor's input).

        Raises:
            LoxoneConnectionError: no pass was started.
        """
        if self._ended is None:
            message = "no pass was started"
            raise LoxoneConnectionError(message)
        return await asyncio.shield(self._ended)

    def snapshot(self) -> Snapshot | None:
        """Return the structure and the confirmed states, ``None`` before the first ``CONNECTED``.

        It never goes backwards: while reconnecting it keeps the last known
        values (contract ordering guarantee 4).
        """
        if not self._ever_connected or self._structure is None:
            return None
        return Snapshot(structure=self._structure, states=MappingProxyType(dict(self._states)))

    def subscribe(self, uuid: str, cb: Callable[[StateValue], None | Awaitable[None]]) -> Unsubscribe:
        """Receive every value for ``uuid`` in arrival order (CG-1: sync or async).

        Values applied before this call are not delivered to it, even while
        they wait in the queue: seed from :meth:`snapshot`, which is never
        older than anything queued (transport §4.4.2).
        """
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

    def _register(self, listeners: list[_Subscription], cb: _CALLBACK) -> Unsubscribe:
        """Add one registration; it receives what is enqueued from now on (transport §4.4.2)."""
        self._position += 1
        self._registrations += 1
        subscription = _Subscription(callback=cb, since=self._position, number=self._registrations)
        listeners.append(subscription)
        return functools.partial(_remove, listeners, subscription)

    async def command(self, cmd: Command) -> CommandResult:
        """Send one ``io`` command, await its reply, read it back when asked (transport §5.1-§5.2).

        Raises:
            LoxoneUnsupportedError: the control is ``isSecured``
                (``reason="secured-control"``), before anything is sent.
            LoxoneLockedError: the control is locked or read-only, before sending.
            LoxoneCommandRejected: the reply carried a non-success ``Code``.
            LoxoneTimeoutError: no reply arrived in time.
            LoxoneConnectionError: no open pass.
        """
        control = self._controls.get(cmd.uuid)
        if control is not None and control.is_secured:
            message = "a secured control is written through secured_command()"
            raise LoxoneUnsupportedError(ErrorReason.SECURED_CONTROL, message)
        self._check_writable(control)
        return await self._send_write(commands.io(cmd.uuid, cmd.action), "plain", cmd.verify)

    async def secured_command(self, cmd: Command, code: str) -> CommandResult:
        """Send one command for an ``isSecured`` control (transport §5.3, auth §6).

        One ``getvisusalt`` round-trip per command, through the secured queue;
        commands are serialised so exactly one reply releases exactly one entry.
        ``code`` never enters a log line, a ``repr`` or a result.

        Raises:
            LoxoneSecuredCodeError: the visualisation password was wrong.
            LoxoneCommandRejected: another non-success ``Code``, or the salt
                reply failed (``reason`` ``salt-rejected``/``salt-unusable``).
            LoxoneTimeoutError: the entry reached ``SECURED_COMMAND_TIMEOUT``
                (``reason="secured-queue-expiry"``), or no reply arrived.
            LoxoneLockedError: the control is locked, before anything is sent.
            LoxoneConnectionError: no open pass.
        """
        self._check_writable(self._controls.get(cmd.uuid))
        async with self._secured_lock:
            self._secured_queue.push(
                SecuredRequest(uuid=cmd.uuid, action=cmd.action, code=code, created=self._clock.now())
            )
            try:
                salt_reply = await self._request(
                    commands.getvisusalt(commands.percent_encode_credential(self._user)), "fenc"
                )
                if not isinstance(salt_reply, LLResponse):
                    message = "the visualisation salt reply carries no envelope"
                    raise LoxoneProtocolError(message, reason=ErrorReason.LL_UNPARSABLE)
                outcomes = self._secured_queue.on_visusalt(salt_reply, self._clock.now())
            finally:
                self._secured_queue.clear()
            outcome = outcomes[0] if outcomes else None
            if isinstance(outcome, SecuredCommandExpired):
                if outcome.reason == "expired":
                    message = "the secured command expired before its salt arrived"
                    raise LoxoneTimeoutError(message, reason=ErrorReason.SECURED_QUEUE_EXPIRY)
                raise LoxoneCommandRejected(salt_reply.code, reason=outcome.reason)
            if not isinstance(outcome, Send):
                raise LoxoneCommandRejected(salt_reply.code)
            return await self._send_write(outcome.command, "enc", cmd.verify, secured=True)

    async def secured_details(self, uuid: str) -> Mapping[str, Any]:
        """Read ``securedDetails`` encrypted (transport §5.4, auth §6.6); never logged or cached.

        Raises:
            LoxoneCommandRejected: a non-success ``Code``.
            LoxoneProtocolError: the answer carries no object within the nesting budget.
        """
        reply = await self._request(commands.secured_details(uuid), "fenc")
        code = _code_of(reply)
        if code != _CODE_OK:
            raise LoxoneCommandRejected(code)
        value = parse_json_text(reply.value) if isinstance(reply, LLResponse) else None
        if not isinstance(value, Mapping):
            message = "the securedDetails answer carries no object"
            raise LoxoneProtocolError(message)
        return MappingProxyType(dict(value))

    # ------------------------------------------------------------- device reads (§5.7)

    def _device_dial(self) -> DialTarget:
        """Return the adopted dial target a device read rides, or refuse: no pass has resolved one.

        Raises:
            LoxoneConnectionError: no pass has adopted a target yet, so there is
                no base to address (transport §2.5, §5.7).
        """
        dial = self._artifacts.dial
        if dial is None:
            message = "no target has been resolved yet; await connect() first"
            raise LoxoneConnectionError(message)
        return dial

    async def fetch_file(self, path: str) -> tuple[bytes, str]:
        """Fetch one **finite** device file over the HTTP token form (transport §5.7).

        Two GETs on the caller's session against the adopted base: the plain
        ``jdev/sys/getkey`` (a fresh one-time key, auth §4.4a) then the file on
        ``{path}?autht={tokenHash}&user={user}`` (auth §3.2, §7.6's file-family
        exclusion — plain, never ``enc``). A body above ``MAX_FETCH_BYTES`` is
        refused **before it is read** (transport §5.7). The URL carries the
        credential, so neither it nor ``path`` is ever logged; the log line is
        the route word and the byte count (transport §9.1).

        Args:
            path: The device file path, e.g. ``camimage/{uuidAction}/{timestamp}``.

        Returns:
            The body and the reply's ``Content-Type``.

        Raises:
            LoxoneConnectionError: no resolved target, or unreachable.
            LoxoneAuthError: the token form was refused (HTTP 401/403, §3.6).
            LoxoneTimeoutError: a GET did not answer inside the request timeout.
            LoxoneProtocolError: ``reason="oversize-body"`` above the read bound.
        """
        dial = self._device_dial()
        token = self._token_data
        if token is None:  # pragma: no cover - a pass that resolved a target authenticated and holds a token
            message = "no token to sign the file request with; await connect() first"
            raise LoxoneConnectionError(message)
        return await reads.fetch_file(
            self._http,
            dial,
            ssl=self._aiohttp_ssl(),
            path=path,
            user=self._user,
            token=token,
        )

    async def sys_info(self) -> str:
        """Return the raw ``/jdev/sys/info`` text unchanged (transport §5.7).

        Rides the file family's HTTP token form: a plain ``jdev/sys/getkey``,
        then the route on ``reads.sys_info_url``'s authenticated form — the
        owner decision of 2026-11-20, pinned by **LC-L.1-1**.

        The size cap applies while the reply is read (``MAX_SYS_INFO_BYTES``,
        transport §5.7); no parsing and no BOM strip: those belong to the
        structure/control layer (``controls/system.md``). Nothing in the
        library polls it.

        Returns:
            The diagnostics text exactly as served.

        Raises:
            LoxoneProtocolError: the reply is over the diagnostics cap
                (``reason="oversize-body"``), refused before it is read.
            LoxoneConnectionError: no resolved target, or unreachable.
            LoxoneAuthError: the route refused (HTTP 401/403, §3.6).
            LoxoneTimeoutError: the request did not answer inside the timeout.
        """
        dial = self._device_dial()
        token = self._token_data
        if token is None:  # pragma: no cover - a pass that resolved a target authenticated and holds a token
            message = "no token to sign the sys_info request with; await connect() first"
            raise LoxoneConnectionError(message)
        return await reads.sys_info(self._http, dial, ssl=self._aiohttp_ssl(), user=self._user, token=token)

    # ------------------------------------------------------------- HTTP phase

    def _aiohttp_ssl(self) -> _ssl.SSLContext | bool:
        """Return aiohttp's ``ssl`` value for the caller's choice: ``None`` is the session default."""
        return True if self._ssl is None else self._ssl

    async def _http_phase(self) -> None:
        """Probe, decide the dial, fetch the public key (transport §2.3-§2.7, §3.1)."""
        serial = self._expected_serial
        if self._remote_serial is None:
            address = parse_url(self._host)
            probed = _probe_target(address, self._ssl, serial)
        else:
            if serial is not None:
                message = "expected_serial is only for direct connections"
                raise LoxoneConnectionError(message, reason=ErrorReason.URL_CHOICE)
            serial = self._remote_serial
            decide_tls("https", self._ssl, None)  # Remote Connect is TLS-only (§2.6) [D v16 p. 13].
            probed = await resolve_remote(
                self._http,
                serial,
                ssl=self._aiohttp_ssl(),
                remote_connect_url=self._remote_connect_url,
                clouddns_url=self._clouddns_url,
            )
            address = parse_url(f"{probed.scheme}://{probed.host}:{probed.port}")
            decide_tls(probed.scheme, self._ssl, None)
            _LOGGER.debug("the cloud service resolved the dial target")
        api = HttpApi(self._http, probed, ssl=self._aiohttp_ssl(), sleep=self._clock.sleep, serial=serial)
        probe, final_url = await api.probe_api_key()
        plan = plan_dial(
            address=address,
            ssl=self._ssl,
            probed=probed,
            probe=probe,
            final_url=final_url,
            serial=serial,
            resolved=self._remote_serial is not None,
        )
        if plan.warn_expired_certificate:
            _LOGGER.warning("the Miniserver certificate has expired; connecting without TLS")
        dial = plan.target
        if dial != probed:
            _LOGGER.debug("the probe adopted another dial target")
        key_api = HttpApi(self._http, dial, ssl=self._aiohttp_ssl(), sleep=self._clock.sleep, serial=serial)
        key_text = await key_api.get_public_key()
        self._artifacts = _PassArtifacts(
            dial=dial,
            probe=probe,
            target=Target(host=dial.host, port=dial.port, serial=probe.serial, cloud_domain=dial.cloud_domain),
            public_key=load_miniserver_public_key(key_text),
        )
        if self._machine is None:
            self._machine = AuthMachine(
                user=self._user,
                password=self._password,
                firmware_version=parse_firmware_version(probe.version),
                client_uuid=self._client_uuid,
            )

    # ------------------------------------------------------------- the pass

    async def _session_main(self, ready: asyncio.Future[None]) -> None:
        """Run the first pass; once ``start_updates()`` reached ``CONNECTED``, supervise (transport §7.1).

        A first pass that never reaches ``CONNECTED`` ends without supervision — its error
        already went to ``connect()``/``start_updates()``. The outcome of the
        supervised phase (a final row's error, a defect, or ``None`` after
        :meth:`close`) is what :meth:`run` returns or raises.
        """
        ending = await self._pass_or_report(ready)
        if ending is not None and ending.connected and not self._closed:
            await self._supervise(ending)
        else:
            self._settle_done(None)

    async def _pass_or_report(self, ready: asyncio.Future[None]) -> PassEnding | None:
        """Report a first-pass defect to subscribers once the pass reached CONNECTED [P, §7.2]."""
        try:
            return await self._pass(ready, arm=False)
        except Exception as exc:  # noqa: BLE001 - propagate the original defect through run() (§7.2)
            if self._pass_connected and not self._closed:
                self._closed = True
                await self._set_state(ConnectionState.CLOSED)
            self._settle_done(exc)
            return None

    async def _supervise(self, ending: PassEnding) -> None:
        """Run the supervisor from ``ending`` and settle what :meth:`run` waits for (transport §7.1)."""
        self._supervising = True
        outcome: BaseException | None = None
        try:
            await self._supervisor.run(ending)
        except LoxoneError as exc:  # a terminal refusal, already reported to subscribers
            outcome = exc
        except Exception as exc:  # a defect propagates to run() (§7.2)
            outcome = exc
            if self._supervising and not self._closed:
                # Nothing can reconnect a session whose own code failed: it closes,
                # so a consumer that does not await run() still sees it end.
                _LOGGER.exception("the supervisor stopped on a defect in aioloxone itself; the session is closed")
                self._closed = True
                await self._set_state(ConnectionState.CLOSED)
        finally:
            self._settle_done(outcome)

    def _settle_done(self, outcome: BaseException | None) -> None:
        """Resolve what :meth:`run` waits for: ``None`` (closed or ended quietly) or the error."""
        done = self._done
        if done is not None and not done.done():
            if outcome is None:
                done.set_result(None)
            else:
                done.set_exception(outcome)
                done.exception()  # retrieved: run() re-raises it to a caller that waits

    async def _reconnect_pass(self) -> PassEnding:
        """Run one supervised pass: the whole sequence, re-armed from the latch (transport §3.7, §7.1)."""
        return await self._pass(None, arm=self._updates_latched)

    async def _pass(self, ready: asyncio.Future[None] | None, *, arm: bool) -> PassEnding:
        """Run the HTTP phase, then the websocket phase, and listen until the pass ends (transport §3.1, §4).

        Args:
            ready: Resolved once the structure is applied (``connect()`` waits
                on it); ``None`` on a supervised pass.
            arm: Send ``enablebinstatusupdate`` and announce ``CONNECTED`` inside
                the pass (every supervised pass once the latch is set).

        Returns:
            Why the pass ended, and whether it had reached ``CONNECTED``.

        Raises:
            Exception: a defect of this library (transport §7.2's propagate row),
                after every waiter was failed with it.
        """
        self._ended = asyncio.get_running_loop().create_future()
        self._pass_connected = False
        self._connected_at = None
        error: LoxoneError = LoxoneConnectionError("the pass ended")
        defect: BaseException | None = None
        try:
            self._refuse_if_closed()
            await self._http_phase()
            dial = cast("DialTarget", self._artifacts.dial)
            self._channel = await WebsocketChannel.open(
                self._http, ws_url(dial.scheme, dial.host, dial.port), ssl=self._aiohttp_ssl(), clock=self._clock
            )
            self._reset_pass_state()
            async with asyncio.TaskGroup() as group:
                self._group = group
                group.create_task(self._channel.receive_loop(self._on_frame), name="aioloxone-receive")
                group.create_task(self._channel.watchdog_loop(), name="aioloxone-watchdog")
                await self._authenticate()
                group.create_task(self._channel.keepalive_loop(), name="aioloxone-keepalive")
                await self._load_structure()
                await self._release_held()
                # The refresh loop starts only after the structure: a refresh reply
                # can then never land while the file request is outstanding and be
                # taken for the file (protocol §3.5's widened file answer).
                group.create_task(self._refresh_loop(), name="aioloxone-refresh")
                if ready is not None:
                    ready.set_result(None)
                if arm:
                    await self._arm_updates()
                await self._forever()
        except LoxoneError as exc:
            error = exc
        except BaseExceptionGroup as group_error:
            error, defect = _pass_error(group_error)
        except Exception as exc:  # noqa: BLE001 - a defect outside the group still propagates (§7.2)
            defect = exc
        finally:
            # The connected time ends where the pass dropped, before the awaited
            # teardown: a slow websocket close is not time connected (§7.3, P.7b item 6).
            stayed = None if self._connected_at is None else self._clock.monotonic() - self._connected_at
            self._group = None
            error = self._fatal_close(error)
            await self._finish_pass(ready, error, defect)
        if defect is not None:
            raise defect
        if error.reason == ErrorReason.TOKEN_INVALID:
            # The machine already dropped the dead token under the auth lock (§4.7).
            self._token_data = None
        if error.reason == ErrorReason.SERIAL_MISMATCH:
            self._closed = True
            await self._set_state(ConnectionState.CLOSED, reason=error.reason)
            if ready is None:
                raise error  # Stop supervision before the network retry policy (§7.2).
        return PassEnding(error=error, connected=self._pass_connected, connected_seconds=stayed)

    def _refuse_if_closed(self) -> None:
        """Refuse a pass that would start after the close latch: no I/O follows ``close()`` (§7.6).

        Raises:
            LoxoneConnectionError: ``close()`` latched before the pass took its first step.
        """
        if self._closed:
            message = "the session is closed"
            raise LoxoneConnectionError(message)

    async def _arm_updates(self) -> None:
        """``enablebinstatusupdate``, §3.5's predicate, then the pass's ``CONNECTED`` (transport §3.5, §3.7).

        Raises:
            LoxoneConnectionError: the acknowledgement was refused or the pass ended.
            LoxoneTimeoutError: the value and text tables missed the window.
        """
        # Tables count from the send, not from the ack (transport §3.5, GAP-12).
        self._sent_at = self._clock.monotonic()
        _require_ok(await self._request(commands.enablebinstatusupdate(), "plain"), "enablebinstatusupdate")
        await self._wait_tables()
        self._raise_if_ended()
        self._pass_connected = True
        self._connected_at = self._clock.monotonic()  # how long this pass stays up (§7.3, review M8)
        self._ever_connected = True
        await self._set_state(ConnectionState.CONNECTED)

    async def _wait_tables(self) -> None:
        """Wait for §3.5's predicate inside ``INITIAL_TABLES_WINDOW``, on the injected clock.

        The window and the arrivals it judges are read from one clock — the
        session's — so a test that moves the clock moves both (transport §10).

        Raises:
            LoxoneTimeoutError: the window passed without both required tables.
        """
        done = self._tables_done
        if done.is_set():
            return
        waiter = asyncio.ensure_future(done.wait())
        expiry = asyncio.ensure_future(self._clock.sleep(self._tables_window))
        try:
            await asyncio.wait({waiter, expiry}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            waiter.cancel()
            expiry.cancel()
        if not done.is_set():
            message = "the initial value and text tables did not arrive in time"
            raise LoxoneTimeoutError(message)

    async def _set_state(
        self, state: ConnectionState, *, reason: str | None = None, close_code: int | None = None
    ) -> None:
        """Move to ``state``; emit ``ConnectionChanged`` only on a real flip (transport §1.4).

        The one place the lifecycle state changes, so retries inside one outage
        can never emit a second ``RECONNECTING`` and a recovery logs once.
        """
        previous = self._state
        if state is ConnectionState.RECONNECTING and not self._ever_connected:
            # Retries before the first CONNECTED (the first-pass 401 window) are
            # still the no-information branch: the session stays CONNECTING.
            state = ConnectionState.CONNECTING
        if state is previous:
            return
        self._state = state
        if state is ConnectionState.CONNECTED and previous is ConnectionState.RECONNECTING:
            _LOGGER.info("reconnected to the Miniserver")
        await self._emit(ConnectionChanged(state=state, reason=reason, close_code=close_code))

    async def _finish_pass(
        self, ready: asyncio.Future[None] | None, error: LoxoneError, defect: BaseException | None
    ) -> None:
        """Fail what waits on the pass, close the socket, and record why the pass ended.

        A ``defect`` — an exception that is no library error — is a bug in this
        library's own code; it propagates to whoever waits (transport §7.2's
        propagate row) instead of being dressed up as a connection failure.
        """
        failure: BaseException = defect if defect is not None else error
        self._router.fail_all(failure)
        if self._file_waiter is not None and not self._file_waiter.done():
            self._file_waiter.set_exception(failure)
        if ready is not None and not ready.done():
            ready.set_exception(failure)
        self._held = []  # held for a structure this pass will not validate any more (§7.7)
        # The ending is settled before the socket closes: a cancellation that
        # lands during the close can no longer leave wait_ended() pending (review P.6 item 5).
        ended = self._ended
        if ended is not None and not ended.done():
            if defect is None:
                ended.set_result(error)
            else:
                _LOGGER.error("the pass ended on a defect in aioloxone itself", exc_info=defect)
                ended.set_exception(defect)
                ended.exception()  # retrieved here: wait_ended() re-raises it to a caller that asks
        # Wake start_updates() if it waits on the initial tables: the pass is over,
        # and its error — not a window timeout — is what the caller must see.
        self._tables_done.set()
        await self._close_channel()

    async def _forever(self) -> NoReturn:
        """Hold the pass open until a child ends it or :meth:`close` cancels it."""
        await asyncio.get_running_loop().create_future()
        raise AssertionError  # pragma: no cover - the future above never resolves

    def _reset_pass_state(self) -> None:
        """Start a pass from a clean decoder, salt, initial-tables record and hold buffer.

        The pass holds its tables until :meth:`_load_structure` validated the
        structure: only that says which states are credentials, and whether a
        ``StructureChanged`` comes first (§7.7, contract guarantees 3 and 5).
        """
        self._decoder.reset()
        self._pass_authenticated = False
        self._sent_at = None
        self._ack_at = None
        self._arrived = {}
        self._tables_done = asyncio.Event()
        self._holding = True
        self._held = []

    def _fatal_close(self, error: LoxoneError) -> LoxoneError:
        """Let the auth machine read a close code: 4003/4006 become its fatal errors (auth §8.1).

        An auth error the machine already raised is not a close, although the
        fatal classes carry their close code as an attribute: an LL ``423`` stays
        the reply it was (transport §7.4 row LL 423, no close code on the flip).
        """
        machine = self._machine
        if machine is None or error.close_code is None or isinstance(error, LoxoneAuthError):
            return error
        for action in machine.on_close_code(error.close_code, self._clock.now()):
            if isinstance(action, Fail) and isinstance(action.error, LoxoneAuthError):
                return action.error
        return error

    async def _close_channel(self) -> None:
        """Close the websocket and archive its counters."""
        channel = self._channel
        if channel is None:
            return
        self._channel = None
        self._archived = [
            self._archived[0] + channel.messages_in,
            self._archived[1] + channel.messages_out,
            self._archived[2] + channel.bytes_in,
            self._archived[3] + channel.bytes_out,
        ]
        with contextlib.suppress(Exception):
            await channel.close()

    async def _end_pass(self) -> None:
        """Cancel the session task (and so the pass and every child) and wait for its teardown."""
        main = self._main
        if main is not None and not main.done():
            if main.cancelling() == 0:
                main.cancel()  # one cancellation per ending, whoever asks first (review P.6 item 5)
            # asyncio.wait never raises for the session task's own ending, so only the
            # caller's own cancellation can leave here (transport §7.6 rule 4).
            await asyncio.wait({main})
        await self._close_channel()

    # ------------------------------------------------------------- auth

    async def _authenticate(self) -> None:
        """Key exchange as the first act on the socket, then the auth machine (transport §3.1-§3.2)."""
        machine = cast("AuthMachine", self._machine)
        self._artifacts.session_key = SessionKey.generate()
        self._artifacts.salt = Salt.generate(self._clock.now())
        encrypted_key = rsa_encrypt_session_key(
            cast("RSAPublicKey", self._artifacts.public_key), self._artifacts.session_key
        )
        async with self._auth_lock:
            # Adoption and start belong to the serialised machine (P.7b review
            # item 3): a kill or refresh in flight finishes before the pass resets it.
            token = None
            if self._initial_token is not None and machine.token is None:
                # The constructor's token is adopted once. From then on the machine
                # holds the session's token across passes; a token it dropped as dead
                # (auth §4.7) is never re-adopted from the constructor on a later pass.
                token = Token.from_data(self._initial_token)
                self._initial_token = None
            actions = machine.start(self._clock.now(), token, keyexchange=commands.keyexchange(encrypted_key))
            await self._drive(actions)
        if not self._pass_authenticated:
            # Every §4.10 row that ends the auth phase without a Fail emits Authenticated;
            # a row that forgets it stops the bootstrap loudly instead of running on.
            message = "authentication did not complete"
            raise LoxoneConnectionError(message)

    async def _drive(self, actions: list[Send | Emit | Fail], *, watch: str | None = None) -> ParsedReply | None:
        """Run the machine's actions in order, feeding each reply back (auth §4.10).

        Called under ``_auth_lock`` only. ``watch`` names a command word whose
        last reply is returned (``None`` when it was never answered).

        Raises:
            LoxoneError: the error of a ``Fail`` action.
        """
        machine = cast("AuthMachine", self._machine)
        watched: ParsedReply | None = None
        queue: deque[Send | Emit | Fail] = deque(actions)
        while queue:
            action = queue.popleft()
            if isinstance(action, Fail):
                raise action.error
            if isinstance(action, Emit):
                await self._on_auth_event(action.event)
                continue
            try:
                reply = await self._request(action.command, self._form_of(action))
            except LoxoneTimeoutError:
                more = machine.on_timeout(self._clock.now())
            else:
                more = machine.on_reply(reply, self._clock.now())
                if watch is not None and commands.command_word_of_control(action.command) == watch:
                    watched = reply
            for diagnostic in machine.diagnostics:
                _LOGGER.debug("auth machine diagnostic: %s", diagnostic)
            queue.extendleft(reversed(more))
        if machine.weak_password and not self._weak_password_logged:
            self._weak_password_logged = True
            _LOGGER.warning("the Miniserver reports this user's password as weak; change it in Loxone Config")
        return watched

    @staticmethod
    def _form_of(action: Send) -> Form:
        """Return the wrapper a ``Send`` travels in: plain, or the §7.6 table's form."""
        if not action.encrypted:
            return "plain"
        return commands.command_encryption_form(commands.command_word_of_control(action.command))

    async def _on_auth_event(self, event: AuthEvent) -> None:
        """Handle one machine event: persist-and-forward a token, mark the pass authenticated."""
        if isinstance(event, TokenChanged):
            data = replace(event.token, client_uuid=self._client_uuid)
            self._token_data = data
            await self._emit(TokenChanged(token=data))
        elif isinstance(event, Authenticated):
            # Only the first ``Authenticated`` of a pass advances the bootstrap; a
            # later one (refresh, check) moves no step and is not forwarded (§3.1).
            # A metadata-only reply has no TokenChanged, so copy the machine's
            # current record here while preserving this session's client identity [P].
            machine = self._machine
            if machine is not None and machine.token is not None:
                self._token_data = replace(machine.token.to_data(), client_uuid=self._client_uuid)
            self._pass_authenticated = True
        elif isinstance(event, TokenKilled):
            self._token_data = None

    async def _refresh_loop(self) -> NoReturn:
        """Refresh the token at the machine's computed point (auth §4.6)."""
        machine = cast("AuthMachine", self._machine)
        while True:
            due = machine.next_refresh
            if due is None:
                await self._clock.sleep(tuning.KEEPALIVE_INTERVAL)
                continue
            delay = (due - self._clock.now()).total_seconds()
            if delay > 0:
                await self._clock.sleep(delay)
                continue
            async with self._auth_lock:
                # The tick is an input of the serialised machine (P.7b review item 3):
                # read under the lock, it can never land between a kill's two steps.
                await self._drive(machine.on_tick(self._clock.now()))
            if machine.next_refresh == due:
                await self._clock.sleep(tuning.KEEPALIVE_INTERVAL)

    # ------------------------------------------------------------- structure

    async def _load_structure(self) -> None:
        """Version token, then the cache-gated download, parsed off the loop (transport §3.4, §7.7).

        On a later pass (or a live re-check) whose marker differs from the
        applied structure's, the order is fixed: download, **apply**, then emit
        ``StructureChanged(last_modified)`` — so a subscriber reading
        :attr:`structure` inside the callback sees the structure the event
        announces — and only then are states dispatched (contract ordering
        guarantee 3).
        """
        previous = self._structure.last_modified if self._structure is not None else None
        cached = self._cache
        if cached is None:
            stored = await self._load_from_store()
            if stored is not None:
                cached = stored
        reply = _require_ok(await self._request(commands.loxappversion3(), "plain"), "LoxAPPversion3")
        marker = reply.value if isinstance(reply.value, str) else json.dumps(reply.value)
        structure = None
        if previous is not None and previous == marker:
            structure = self._structure  # unchanged: neither parsed nor applied again (review m1)
        elif cached is not None and cached[1] == marker:
            matched = await _parse_matching(cached[0], marker)
            structure = matched[1] if matched is not None else None
        if structure is None:
            matched = await _parse_matching(await self._fetch_file(STRUCTURE_FILE), marker)
            if matched is None:
                # An LL refusal or any other text answering the file request is not
                # the structure the version token announced: fail the pass, keep
                # nothing. §3.4 compares exactly these two markers — the one the
                # Miniserver announced and the file's own, never the file's marker
                # with itself (P.7b review item 1).
                message = "the structure file answer does not carry the announced lastModified"
                raise LoxoneConnectionError(message)
            body, structure = matched
            # The byte count only, never the content (§9.1): LC-P.7-1's observation.
            _LOGGER.debug("structure file downloaded: %d bytes", len(body))
            self._cache = (body, marker)
            await self._save_structure(body, marker)
        if previous is None or previous != marker:
            # An unchanged marker keeps the applied structure and its controls
            # (review m1): the same document parsed again would be a second
            # object graph and a needless re-index of a multi-megabyte file.
            self._apply_structure(structure)
        if previous is not None and previous != marker:
            _LOGGER.info("the Miniserver structure changed; the new one is applied")
            await self._emit(StructureChanged(last_modified=marker))

    async def _load_from_store(self) -> tuple[bytes, str] | None:
        """Return what the caller's store holds, or ``None``; a failure is logged by type and skipped.

        One guarded seam (review L-M5): the store runs consumer code, and its
        failure must neither reach ``connect()`` nor end a supervised pass. An
        empty body is never a valid stored document (transport §3.4).
        """
        store = self._structure_store
        if store is None:
            return None
        try:
            stored = await store.load()
        except Exception as exc:  # noqa: BLE001 - a cache failure never ends the pass (review L-M5)
            _LOGGER.warning(
                "the structure store could not load its document (%s); using no cache", _error_label(type(exc))
            )
            return None
        return stored if stored is not None and stored[0] else None

    async def _save_structure(self, body: bytes, marker: str) -> None:
        """Hand the downloaded document to the caller's store; a failure is logged by type and skipped.

        The cache never decides whether the session lives (review L-M5): the
        caller's ``save`` runs arbitrary consumer code — a full disk, a closed
        database — and ``connect()`` documents only ``LoxoneError`` classes. The
        line names the store, never the exception's text or traceback, which
        can carry a path (§9.1).
        """
        store = self._structure_store
        if store is None:
            return
        try:
            await store.save(body, marker)
        except Exception as exc:  # noqa: BLE001 - a cache failure never ends the pass (review L-M5)
            _LOGGER.warning(
                "the structure store could not save the document (%s); continuing without the cache",
                _error_label(type(exc)),
            )

    async def _recheck_structure(self) -> None:
        """Run §3.4's cache gate on the live socket after a ``modifications`` change (transport §7.7).

        Tables that arrive meanwhile are held and applied afterwards, in arrival
        order, so a state of a newly-appearing control never reaches a
        subscriber before its ``StructureChanged`` (contract ordering guarantee
        3). A failure here ends the pass like any other; the next pass re-checks.
        """
        await self._load_structure()
        await self._release_held()

    async def _release_held(self) -> None:
        """Apply the held tables in arrival order, then stop holding (transport §7.7)."""
        while self._held:
            await self._apply_table_now(self._held.pop(0))
        self._holding = False

    async def _fetch_file(self, request: str) -> str:
        """Send a file request and await the text body that answers it (protocol §3.5).

        While the request is outstanding a text body under identifier 0 **or** 1
        answers it ([I] **LC-F.8-1**); :meth:`_file_window` keeps a command's
        envelope out of it, and the body itself is decoded once, off the loop,
        by the structure step (transport §3.4, P.7b review item 4).

        Raises:
            LoxoneTimeoutError: no answer in ``FILE_TIMEOUT``.
            LoxoneConnectionError: the Miniserver refused the request with an
                envelope echoing it (P.7b review item 7), or the pass ended.
        """
        channel = self._live_channel()
        waiter: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self._file_waiter = waiter
        self._file_request = request
        try:
            await channel.send_text(request)
            async with asyncio.timeout(tuning.FILE_TIMEOUT):
                return await waiter
        except TimeoutError:
            message = "the structure file did not arrive in time"
            raise LoxoneTimeoutError(message) from None
        finally:
            self._file_waiter = None

    def _apply_structure(self, structure: Structure) -> None:
        """Apply a parsed structure and index its controls by both addresses.

        The structure decides which states are credentials, so the values cached
        under the previous one, or under none, are classified again. States and
        controls are built first and installed together with the structure, so a
        failure here leaves the previous three in place.
        """
        states = {uuid: _redacted(structure, uuid, value) for uuid, value in self._states.items()}
        index: dict[str, Control] = {}
        for control in structure.all_controls.values():
            index[control.uuid] = control
            if control.uuid_action:
                index[control.uuid_action] = control
        self._structure, self._controls, self._states = structure, index, states

    # ------------------------------------------------------------- receive pump

    async def _on_frame(self, frame: bytes | str) -> None:
        """Feed one websocket message to the framer and handle what completes (transport §4.1).

        Raises:
            LoxoneProtocolError: the framer lost the stream; the pass ends.
            LoxoneOutOfServiceError: the out-of-service header arrived.
        """
        messages = self._decoder.feed(frame)
        for diagnostic in self._decoder.drain_diagnostics():
            _LOGGER.debug("frame decoder diagnostic: %s %s", diagnostic.reason, diagnostic.detail)
        for message in messages:
            await self._handle_message(message)

    async def _handle_message(self, message: Message) -> None:
        """Route one completed message (protocol §3.5, transport §4.1-§4.2)."""
        waiter = self._file_waiter
        if waiter is not None and not waiter.done() and isinstance(message, TextReply | TextFile):
            self._file_window(message, waiter)
            return
        if isinstance(message, TextReply):
            self._route_text(message.text)
        elif isinstance(message, ValueTable | TextTable | DaytimerTable | WeatherTable):
            await self._apply_table(message)
        elif isinstance(message, KeepaliveReply):
            if self._channel is not None:
                self._channel.last_keepalive_reply = self._clock.monotonic()
        elif isinstance(message, TextFile | BinaryFile):
            _LOGGER.debug("unsolicited file body dropped (no file request outstanding)")
        else:
            # The OutOfService event is the policy table's to emit, once per outage
            # (transport §7.4 row LL 503 / identifier 5); the pump only ends the pass.
            message_text = "the Miniserver announced a restart (out of service)"
            raise LoxoneOutOfServiceError(message_text)

    def _file_window(self, message: TextReply | TextFile, waiter: asyncio.Future[str]) -> None:
        """Route a text body that arrives while the file request is outstanding (transport §3.4).

        A text body under identifier 0 or 1 answers the request (protocol §3.5,
        [I] **LC-F.8-1**), except an ``LL`` envelope under identifier 0, told by
        :func:`ll_envelope_prefix` without decoding the body: one an
        outstanding command waits for is that command's reply; one echoing the
        file request is the Miniserver refusing it, and the request fails at
        once (P.7b review item 7); any other is a late reply nobody waits for
        any more and answers nothing (review m2). A body that opens no document
        (:func:`opens_a_document`) is tried as a whole-cipher ``fenc`` reply
        first, so a secured command answered during the download is never the
        file (P.7c review item 1). Everything else goes to the waiter as it
        is — the multi-megabyte file is never decoded on the event loop (P.7b
        review item 4).
        """
        text = message.text
        if isinstance(message, TextReply) and not opens_a_document(text):
            whole = self._whole_fenc_reply(text)
            if whole is not None:
                # A whole-cipher reply to an fenc command ([O] LC-R.2a-1): the file is
                # never a cipher, so a body that opens no document and decrypts to an
                # LL envelope is that command's reply — a last-resort read of a body
                # that opens no ``{`` (P.7c review item 1). Every other body goes on
                # to the routing below — the ``LL`` envelope branch, then the file
                # waiter, exactly as ``c2a4264`` handed it there. Dropping such a body
                # instead would leave the download to time out (P.7d).
                entry = self._router.match(whole)
                if entry is not None:
                    self._resolve(whole, entry, decrypted=True)
                    return
                _LOGGER.debug("unsolicited reply: %s", _describe(whole))
                return
        if isinstance(message, TextReply) and ll_envelope_prefix(text):
            try:
                reply = parse_ll(text)
            except LoxoneProtocolError:
                reply = None
            if isinstance(reply, LLResponse):
                entry = self._router.match(reply)
                if entry is not None:
                    self._resolve(reply, entry)
                elif refuses_file_request(reply.control, self._file_request):
                    refusal = f"the Miniserver refused the structure file request (Code {reply.code})"
                    waiter.set_exception(LoxoneConnectionError(refusal))
                else:
                    _LOGGER.debug("unsolicited reply: %s", _describe(reply))
                return
        waiter.set_result(text)

    def _route_text(self, text: str) -> None:
        """Parse one text reply and resolve the command it answers (transport §4.2)."""
        try:
            reply = parse_ll(text)
        except LoxoneProtocolError:
            whole = self._whole_fenc_reply(text)
            if whole is None:
                _LOGGER.debug("unsolicited reply: unparsable text of %d bytes", len(text))
                return
            reply, decrypted = whole, True
        else:
            decrypted = False
        entry = self._router.match(reply)
        if entry is None:
            _LOGGER.debug("unsolicited reply: %s", _describe(reply))
            return
        self._resolve(reply, entry, decrypted=decrypted)

    def _whole_fenc_reply(self, text: str) -> ParsedReply | None:
        """Read a reply that is one cipher as a whole: the ``fenc`` shape a real Miniserver sends.

        Observed 2026-11-11 (owner's Miniserver, ``getkey2`` under ``fenc``): the
        answer was a 364-byte text that is not JSON, base64 of 17 AES blocks, so
        the **whole** LL reply is encrypted with the session key, not only its
        value [O — LC-R.2a-1]. The value-only shape stays accepted in
        :meth:`_decode_reply`. ``None`` when no ``fenc`` command waits, there is
        no session key, or the text is no cipher of an LL reply.
        """
        if self._artifacts.session_key is None or not self._router.awaits_fenc():
            return None
        try:
            return parse_ll(decrypt_control(self._artifacts.session_key, text.strip()))
        except LoxoneProtocolError:
            return None

    def _resolve(self, reply: ParsedReply, entry: Outstanding, *, decrypted: bool = False) -> None:
        """Decode a routed reply and settle the command that waits for it.

        ``decrypted`` says the reply was one cipher as a whole and is already
        plaintext, so its value is not decrypted a second time.
        """
        try:
            decoded = reply if decrypted else self._decode_reply(reply, entry)
        except LoxoneProtocolError as exc:
            if not entry.future.done():  # a late reply after the command's own timeout
                entry.future.set_exception(exc)
            return
        if entry.word == "enablebinstatusupdate" and _code_of(decoded) == _CODE_OK:
            self._ack_at = self._clock.monotonic()
            self._check_tables()  # tables that completed before the ack count (§3.5, GAP-12)
        if not entry.future.done():
            entry.future.set_result(decoded)

    def _decode_reply(self, reply: ParsedReply, entry: Outstanding) -> ParsedReply:
        """Read a routed reply with the request side's knowledge (auth §7.5, §7.7).

        An ``fenc`` reply value is decrypted with the session key; an envelope-less
        reply to an auth command is flagged as auth traffic (protocol §6.4).
        """
        if isinstance(reply, BareJson):
            if entry.word in AUTH_COMMANDS and isinstance(reply.data, str):
                return BareJson(data=reply.data, is_auth_token=True)
            return reply
        if not isinstance(reply, LLResponse) or entry.form != "fenc":
            return reply
        if not isinstance(reply.value, str) or not reply.value or self._artifacts.session_key is None:
            return reply
        try:
            text = decrypt_control(self._artifacts.session_key, reply.value)
        except LoxoneProtocolError:
            if reply.code == _CODE_OK:
                raise
            return reply
        return fenc_reply(reply, fenc_value(text))

    async def _apply_table(self, table: ValueTable | TextTable | DaytimerTable | WeatherTable) -> None:
        """Apply one event table — or hold it while the structure is being checked (transport §7.7)."""
        if self._holding:
            self._held.append(table)
            return
        if self._signals_modification(table):
            self._holding = True
            self._held.append(table)
            cast("asyncio.TaskGroup", self._group).create_task(self._recheck_structure(), name="aioloxone-recheck")
            return
        await self._apply_table_now(table)

    def _signals_modification(self, table: ValueTable | TextTable | DaytimerTable | WeatherTable) -> bool:
        """Return whether ``table`` moves the structure's ``modifications`` global state (transport §7.7).

        The uuid is the structure's (``globalStates.modifications``, structure
        SR-3.3). Only a change of a value already known on a pass that reached
        ``CONNECTED`` counts: the pass's own bootstrap has just compared the
        version token, and the initial tables merely restate the current value.
        """
        if not self._pass_connected or self._group is None or self._structure is None:
            return False
        uuid = self._structure.global_states.states.get("modifications")
        if uuid is None or not isinstance(table, ValueTable | TextTable):
            return False
        known = self._states.get(uuid)
        if known is None:
            return False
        if isinstance(table, ValueTable):
            return any(entry.uuid == uuid and entry.value != known.value for entry in table.entries)
        return any(entry.uuid == uuid and entry.text != known.value for entry in table.entries)

    async def _apply_table_now(self, table: ValueTable | TextTable | DaytimerTable | WeatherTable) -> None:
        """Apply one event table; count it toward §3.5's predicate; deliver when armed."""
        self._record_arrival(table)
        received = self._clock.now()
        events = to_contract_events(table)
        if isinstance(table, ValueTable):
            for entry, event in zip(table.entries, events, strict=True):
                value = cast("StateValue", event)
                await self._apply_state(entry.uuid, replace(value, ts=received))
            return
        if isinstance(table, TextTable):
            for text_entry, event in zip(table.entries, events, strict=True):
                value = StateValue(value=text_entry.text, ts=received, confirmed=True)
                applied = await self._apply_state(text_entry.uuid, value)
                if self._delivering:
                    await self._emit(replace(cast("TextStateEvent", event), text=cast("str", applied.value)))
            return
        # These records have no redacted form, so a credential's record is dropped
        # (contract ordering guarantee 5); the rest of its table is delivered.
        credentials = self._structure.index.credential_state_uuids if self._structure is not None else frozenset()
        if self._delivering:
            for event in events:
                record = cast("DaytimerEvent | WeatherEvent", event)
                if record.uuid.lower() not in credentials:
                    await self._emit(record)

    def _record_arrival(self, table: ValueTable | TextTable | DaytimerTable | WeatherTable) -> None:
        """Record a table that completed after ``enablebinstatusupdate`` was sent (transport §3.5).

        Owner ruling 2026-11-11, GAP-12: a table only has to follow the *send*;
        one that completes before the acknowledgement counts, as a negative
        offset from it (vector ``initial-008``).
        """
        if self._sent_at is None or self._tables_done.is_set():
            return
        identifier = {ValueTable: 2, TextTable: 3, DaytimerTable: 4, WeatherTable: 7}[type(table)]
        self._arrived.setdefault(identifier, self._clock.monotonic())
        self._check_tables()

    def _check_tables(self) -> None:
        """Evaluate §3.5's predicate on the arrivals so far, as offsets from the acknowledgement."""
        if self._ack_at is None or self._tables_done.is_set():
            return
        ack_at = self._ack_at
        arrived = {identifier: at - ack_at for identifier, at in self._arrived.items()}
        now = self._clock.monotonic() - ack_at
        if initial_tables_complete(acked=True, arrived=arrived, now=now, window=self._tables_window):
            self._tables_done.set()

    async def _apply_state(self, uuid: str, value: StateValue) -> StateValue:
        """Store a confirmed value, settle read-backs, queue it for subscribers when armed (transport §4.4.1).

        Every state passes here, so this is where a credential value is redacted
        (contract ordering guarantee 5). Returns the value as it was stored.
        """
        value = _redacted(self._structure, uuid, value)
        self._states[uuid] = value
        for waiter in self._verify_waiters.pop(uuid, []):
            if not waiter.done():
                waiter.set_result(value)
        if self._delivering:
            self._enqueue(_StateDelivery(uuid, value))
        return value

    # ------------------------------------------------------------- dispatch (transport §4.4)

    async def _emit(self, event: SessionEvent) -> None:
        """Queue one event for the event subscribers and its filtered views; never waits (§4.4.1)."""
        self._enqueue(event)

    def _enqueue(self, item: _Item) -> None:
        """Append one item and make sure a dispatcher will take it (transport §4.4.1-§4.4.2, §4.4.7)."""
        if self._dispatch_stopped:
            # A cancelled close() dropped delivery for good (§7.6 rule 4).
            if isinstance(item, asyncio.Future) and not item.done():
                item.set_result(None)
            return
        self._position += 1
        self._queue.append((self._position, item))
        if len(self._queue) >= tuning.DISPATCH_BACKLOG_WARN and not self._backlog_warned:
            self._backlog_warned = True
            _LOGGER.warning("the subscriber backlog reached %d events; a callback is slow", len(self._queue))
        dispatcher = self._dispatcher
        if dispatcher is None or dispatcher.done():
            self._dispatcher = asyncio.create_task(self._dispatch(), name="aioloxone-dispatch")
        else:
            self._wake_dispatcher()

    def _wake_dispatcher(self, _: object = None) -> None:
        """Wake an idle dispatcher: an item arrived, or the session task ended."""
        wake = self._wake
        if wake is not None and not wake.done():
            wake.set_result(None)

    def _session_alive(self) -> bool:
        """Return whether a session task runs: the dispatcher stays while one does (§4.4.2)."""
        return self._main is not None and not self._main.done()

    def _delivers(self, generation: int) -> bool:
        """Return whether a dispatcher started at ``generation`` may still deliver (§7.6 rule 4, §3.7)."""
        return not self._dispatch_stopped and generation == self._generation

    async def _dispatch(self, *, linger: bool = True) -> None:
        """Deliver queued items in order (§4.4.2).

        Returns once the queue is empty and no session task is alive — at once
        on an empty queue without ``linger`` (the teardown's final delivery,
        §7.6 rule 1) — or as soon as delivery was stopped, even between two
        subscribers of one item. A dispatcher of the current generation that
        ends any other way releases every queued barrier marker, so no waiter is
        left hanging; a stopped one never touches the queue again.

        It first waits until every stopped dispatcher has unwound: the running
        callback it cancelled finishes its cleanup before the next delivery
        starts (§3.7, review P.6b item 4).
        """
        loop = asyncio.get_running_loop()
        generation = self._generation
        try:
            retired = self._retired - {asyncio.current_task()}
            if retired:
                await asyncio.wait(retired)
            while True:
                while self._queue and self._delivers(generation):
                    position, item = self._queue.popleft()
                    if not self._queue:
                        self._backlog_warned = False  # the warning re-arms once the queue is empty (§4.4.7)
                    await self._deliver_item(position, item, generation)
                if not linger or not self._delivers(generation) or not self._session_alive():
                    return
                wake: asyncio.Future[None] = loop.create_future()
                self._wake = wake
                try:
                    await wake
                finally:
                    self._wake = None
        except BaseException:
            if generation == self._generation:
                self._release_markers()  # a stopped dispatcher's markers were released by the stop
            raise

    async def _deliver_item(self, position: int, item: _Item, generation: int) -> None:
        """Deliver one taken item to its registrations, or resolve it when it is a barrier marker (§4.4.2)."""
        if isinstance(item, asyncio.Future):
            if not item.done():
                item.set_result(None)  # a barrier: everything before it was delivered
            return
        state = isinstance(item, _StateDelivery)
        payload = item.value if isinstance(item, _StateDelivery) else item
        for subscription in self._targets(item):
            if not self._delivers(generation):
                return  # stopped: the rest of this item's subscribers are dropped too
            # Still registered; for a state value, registered before it was queued: the
            # snapshot a subscriber seeds from already holds it (§4.4.2).
            if subscription.active and (not state or subscription.since < position):
                await self._deliver(subscription, payload)

    def _targets(self, item: _StateDelivery | SessionEvent) -> list[_Subscription]:
        """Return the registrations that may receive ``item``: a copy, so callbacks may (un)subscribe."""
        if isinstance(item, _StateDelivery):
            return list(self._state_subscribers.get(item.uuid, []))
        targets = list(self._event_subscribers)
        if isinstance(item, ConnectionChanged):
            targets += self._connection_subscribers
        elif isinstance(item, StructureChanged):
            targets += self._structure_subscribers
        return targets

    async def _deliver(self, subscription: _Subscription, payload: object) -> None:
        """Call one subscriber in dispatch context; await what it returns when awaitable (§4.4.3-§4.4.4, CG-1).

        The call is synchronous, so whatever it raises, and any cancellation of
        the delivering task it requests, is the callback's own failure. An
        awaitable result is awaited as its own task: a callback that cancels
        its current task cancels only that one. Only a cancellation of the
        delivering task itself — a stopped delivery (§7.6 rule 4) — stops it.

        Raises:
            asyncio.CancelledError: the delivering task was cancelled.
        """
        callback = subscription.callback
        task = cast("asyncio.Task[Any]", asyncio.current_task())
        before = task.cancelling()
        token = _DISPATCHING.set(self)
        try:
            try:
                result = callback(payload)
            except (Exception, asyncio.CancelledError) as exc:  # noqa: BLE001 - CG-1: never ends the session
                _restore_cancelling(task, before)
                self._log_failure(subscription, exc)
                return
            if task.cancelling() > before:
                _restore_cancelling(task, before)
                self._log_failure(subscription, asyncio.CancelledError())
                return
            if not inspect.isawaitable(result):
                return
            inner = (
                asyncio.create_task(result, name="aioloxone-callback")
                if asyncio.iscoroutine(result)
                else asyncio.ensure_future(result)
            )
            try:
                await inner
            except asyncio.CancelledError as exc:
                if task.cancelling() > before:
                    raise
                self._log_failure(subscription, exc)
            except Exception as exc:  # noqa: BLE001 - CG-1
                self._log_failure(subscription, exc)
            if task.cancelling() > before:
                # The callback absorbed the stop meant for the delivering task.
                raise asyncio.CancelledError
        finally:
            _DISPATCHING.reset(token)

    def _log_failure(self, subscription: _Subscription, error: BaseException) -> None:
        """Log a raising callback once per callback object, at WARNING, with no consumer text (§4.4.4, §9).

        The line names the subscriber by its registration number and the error
        by its type, only where that type is a built-in, an ``asyncio`` or an
        ``aioloxone`` exception, matched by identity. Nothing the consumer can
        write reaches it: not the exception's text, traceback or chain, and not
        a callback's or a consumer type's ``__module__``, ``__qualname__`` or
        ``__name__``, which consumer code can set to anything, the token
        included (P.6c review item 1). Describing the failure runs no consumer
        code either.
        """
        if id(subscription.callback) in self._failed_subscribers:
            return
        self._failed_subscribers.add(id(subscription.callback))
        _LOGGER.warning(
            "a subscriber callback raised; delivery continues (subscriber #%d raised %s)",
            subscription.number,
            _error_label(type(error)),
        )

    def _in_dispatch(self) -> bool:
        """Return whether the caller runs in this session's dispatch context (§4.4.6)."""
        return _DISPATCHING.get() is self

    def _mark(self) -> asyncio.Future[None]:
        """Enqueue one barrier marker; it resolves once everything queued before it was delivered (§4.4.6)."""
        marker: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._enqueue(marker)
        return marker

    async def _await_marker(self, marker: asyncio.Future[None] | None) -> None:
        """Wait for ``marker``, shielded so one cancelled waiter never cancels it for the others.

        Skipped in dispatch context (§4.4.6): waiting there would wait for the
        running callback.
        """
        if marker is None or marker.done() or self._in_dispatch():
            return
        await asyncio.shield(marker)

    async def _barrier(self) -> None:
        """Wait until everything queued so far was delivered; skipped in dispatch context (§4.4.6)."""
        if self._in_dispatch() or self._dispatch_stopped:
            return
        await self._await_marker(self._mark())

    async def _dispatch_drained(self) -> None:
        """Wait until the dispatcher delivered everything and returned: ``close()``'s barrier (§7.6 rule 2)."""
        self._wake_dispatcher()
        dispatcher = self._dispatcher
        if dispatcher is not None and not dispatcher.done():
            await asyncio.wait({dispatcher})

    def _stop_dispatch(self, *, latch: bool = True) -> None:
        """Cancel the running callback and drop what is queued (§7.6 rule 4, §3.7).

        Args:
            latch: Stop delivery for good (a cancelled ``close()``). Without it
                (a cancelled first ``start_updates()``) the next enqueue starts
                a fresh dispatcher.
        """
        self._dispatch_stopped = self._dispatch_stopped or latch
        self._generation += 1
        dispatcher = self._dispatcher
        if dispatcher is not None and not dispatcher.done():
            dispatcher.cancel()
            if not latch:
                self._retired.add(dispatcher)
                dispatcher.add_done_callback(self._retired.discard)
        if not latch:
            self._dispatcher = None
        self._release_markers()
        self._queue.clear()

    def _release_markers(self) -> None:
        """Resolve and remove every queued barrier marker: nothing is left waiting on a stopped delivery."""
        kept: deque[tuple[int, _Item]] = deque()
        for position, item in self._queue:
            if isinstance(item, asyncio.Future):
                if not item.done():
                    item.set_result(None)
            else:
                kept.append((position, item))
        self._queue = kept

    # ------------------------------------------------------------- sending

    def _live_channel(self) -> WebsocketChannel:
        """Return the open channel, or refuse: there is no open pass."""
        channel = self._channel
        if channel is None or channel.closed or self._closed:
            message = "no open pass"
            raise LoxoneConnectionError(message)
        return channel

    def _wire(self, command: str, form: Form) -> str:
        """Return the wire line: plain, or the salted ``enc``/``fenc`` cipher (auth §7.2, transport §5.5)."""
        if form == "plain":
            return command
        session_key = cast("SessionKey", self._artifacts.session_key)
        salt = cast("Salt", self._artifacts.salt)
        now = self._clock.now()
        if salt.needs_rotation(now):
            fresh = Salt.generate(now)
            line = encrypt_command(command, salt, session_key, rotate_to=fresh, fenc=form == "fenc")
            self._artifacts.salt = fresh
            return line
        self._artifacts.salt = salt.record_use()
        return encrypt_command(command, salt, session_key, fenc=form == "fenc")

    async def _request(self, command: str, form: Form) -> ParsedReply:
        """Send one command and await the reply routed to it (transport §4.2, §5.1).

        Raises:
            LoxoneTimeoutError: no reply in ``timeout``.
            LoxoneConnectionError: no open pass, or the pass ended meanwhile.
        """
        channel = self._live_channel()
        line = self._wire(command, form)
        entry = self._router.expect(command, form)
        try:
            await channel.send_text(line)
            _LOGGER.debug("sent %s (%s)", commands.command_for_log(command), form)
            async with asyncio.timeout(self._command_timeout):
                return await entry.future
        except TimeoutError:
            message = "no reply arrived in time"
            raise LoxoneTimeoutError(message) from None
        finally:
            self._router.discard(entry)

    def _check_writable(self, control: Control | None) -> None:
        """Refuse a locked or read-only control before anything is sent (contract §Errors)."""
        if control is None:
            return
        lock_uuid = control.states.get("jLocked")
        current = self._states.get(lock_uuid) if lock_uuid else None
        lock = parse_lock(current.value) if current is not None else UNLOCKED
        if not is_writable(control, lock):
            raise LoxoneLockedError(ErrorReason.J_LOCKED if lock.is_locked else ErrorReason.READ_ONLY)

    async def _send_write(
        self, command: str, form: Form, verify: VerifySpec | None, *, secured: bool = False
    ) -> CommandResult:
        """Send a write, map its reply, and read it back when asked (transport §5.1-§5.3)."""
        waiter = self._verify_waiter(verify) if verify is not None else None
        try:
            reply = await self._request(command, form)
            if secured and isinstance(reply, LLResponse) and (failure := secured_reply_failure(reply)) is not None:
                raise failure
            code = _code_of(reply)
            if code != _CODE_OK:
                raise LoxoneCommandRejected(code)
            verified = await self._read_back(cast("VerifySpec", verify), waiter) if waiter is not None else None
        finally:
            if waiter is not None and verify is not None:
                self._drop_waiter(verify.state_uuid, waiter)
        return CommandResult(code=code, value=_value_text(reply), verified=verified)

    def _verify_waiter(self, verify: VerifySpec) -> asyncio.Future[StateValue]:
        """Register for the next streamed value of the read-back state, before sending."""
        waiter: asyncio.Future[StateValue] = asyncio.get_running_loop().create_future()
        self._verify_waiters.setdefault(verify.state_uuid, []).append(waiter)
        return waiter

    def _drop_waiter(self, uuid: str, waiter: asyncio.Future[StateValue]) -> None:
        """Forget a read-back waiter that was settled, timed out or abandoned."""
        waiters = self._verify_waiters.get(uuid)
        if waiters is not None and waiter in waiters:
            waiters.remove(waiter)
            if not waiters:
                del self._verify_waiters[uuid]
        if not waiter.done():
            waiter.cancel()

    async def _read_back(self, verify: VerifySpec, waiter: asyncio.Future[StateValue]) -> bool:
        """Return whether the first streamed value satisfies the predicate (transport §5.2).

        No update inside the timeout, or a non-matching one, is ``False`` —
        debug-logged, never raised: ``Code 200`` proved nothing [O].
        """
        try:
            async with asyncio.timeout(verify.timeout):
                value = await waiter
        except TimeoutError:
            _LOGGER.debug("read-back: no update arrived within %.1f s", verify.timeout)
            return False
        matched = evaluate_predicate(verify.predicate, value.value)
        if not matched:
            _LOGGER.debug("read-back: the streamed value does not satisfy the predicate")
        return matched


async def _parse_matching(document: bytes | str, marker: str) -> tuple[bytes, Structure] | None:
    """Encode and parse ``document`` off the loop; return it only when it carries ``marker`` (transport §3.4).

    The one decode of the file, in a worker thread (P.7b review item 4), with
    the structure parser's own input rules — a byte-order mark, the
    ``LastModified`` spelling, nesting too deep to parse (SR-1.9 to SR-1.11).
    ``marker`` is the one the version token **announced**, never the
    document's own (P.7b review item 1). A document that does not parse, whose
    marker differs, or that carries an ``LL`` key — an envelope, whatever
    else it holds (review m2) — is no answer to the version just announced and
    returns ``None``.
    """
    return await asyncio.to_thread(_decode_matching, document, marker)


def _decode_matching(document: bytes | str, marker: str) -> tuple[bytes, Structure] | None:
    """Return the stored bytes and the parsed structure of a matching document, else ``None``.

    Runs in the worker thread of :func:`_parse_matching`, never on the loop.
    """
    body = document.encode() if isinstance(document, str) else document
    try:
        structure = parse_structure(body)
    except LoxoneError:
        return None
    if structure.last_modified != marker or "LL" in structure.raw:
        return None
    return body, structure


def _restore_cancelling(task: asyncio.Task[Any], count: int) -> None:
    """Withdraw the cancellation requests a callback made on the task delivering it (§4.4.4)."""
    while task.cancelling() > count:
        task.uncancel()


def _known_errors() -> dict[int, tuple[type[BaseException], str]]:
    """Name every built-in, ``asyncio`` and ``aioloxone`` exception type, keyed by identity (§4.4.4, §9).

    Read once, at import, from the two namespaces: a consumer type is never
    named, and the lookup in :func:`_error_label` compares ``id`` and
    identity only, so no metaclass ``__hash__``, ``__eq__`` or name property
    runs.
    """
    known: dict[int, tuple[type[BaseException], str]] = {}
    for namespace in (vars(builtins), vars(asyncio.exceptions), vars(_errors)):
        for name, value in namespace.items():
            if isinstance(value, type) and issubclass(value, BaseException) and not name.startswith("_"):
                known.setdefault(id(value), (value, name))
    return known


_KNOWN_ERRORS: Final = _known_errors()
#: The label of an exception type that is neither built in nor ``aioloxone``'s own.
_CONSUMER_ERROR: Final = "a consumer-defined exception type"


def _error_label(kind: type[BaseException]) -> str:
    """Return the name of a built-in, ``asyncio`` or ``aioloxone`` exception type; else a fixed label (§9)."""
    entry = _KNOWN_ERRORS.get(id(kind))
    return entry[1] if entry is not None and entry[0] is kind else _CONSUMER_ERROR


def _remove(listeners: list[_Subscription], subscription: _Subscription) -> None:
    """End one registration; safe to call twice (contract §The three operations, transport §4.4.2)."""
    subscription.active = False
    if subscription in listeners:
        listeners.remove(subscription)


def _pass_error(group: BaseExceptionGroup[BaseException]) -> tuple[LoxoneError, BaseException | None]:
    """Pick the error that ended the pass out of the task group's failures.

    Returns:
        The library error to report — the one carrying a close code first — and
        the first non-library exception, if any: a defect that propagates
        (transport §7.2's propagate row).
    """
    leaves = _leaves(group)
    defects = [leaf for leaf in leaves if not isinstance(leaf, LoxoneError | asyncio.CancelledError)]
    errors = [leaf for leaf in leaves if isinstance(leaf, LoxoneError)]
    closed = [leaf for leaf in errors if leaf.close_code is not None]
    chosen = (closed or errors or [LoxoneConnectionError("the pass ended")])[0]
    return chosen, defects[0] if defects else None


def _leaves(group: BaseExceptionGroup[BaseException]) -> list[BaseException]:
    """Flatten a (nested) exception group."""
    leaves: list[BaseException] = []
    for exc in group.exceptions:
        if isinstance(exc, BaseExceptionGroup):
            leaves.extend(_leaves(exc))
        else:
            leaves.append(exc)
    return leaves


def _require_ok(reply: ParsedReply, word: str) -> LLResponse:
    """Return ``reply`` as an LL ``Code 200`` reply, or refuse it as a connection failure."""
    code = _code_of(reply)
    if code != _CODE_OK or not isinstance(reply, LLResponse):
        message = f"the Miniserver did not accept {word}"
        raise LoxoneConnectionError(message, code=code)
    return reply


def _code_of(reply: ParsedReply) -> int:
    """Return the code a reply carries: the LL ``Code``, the HTML error number, 200 for bare JSON."""
    if isinstance(reply, LLResponse):
        return reply.code
    if isinstance(reply, HtmlError):
        return reply.code or 404
    return _CODE_OK


def _value_text(reply: ParsedReply) -> str | None:
    """Return a reply's value as the text :class:`CommandResult` carries."""
    value: object = reply.value if isinstance(reply, LLResponse) else getattr(reply, "data", None)
    if value is None:
        return None
    return value if isinstance(value, str) else json.dumps(value)


def _redacted(structure: Structure | None, uuid: str, state: StateValue) -> StateValue:
    """Return ``state`` with a credential value redacted, whichever table carried it.

    Owner ruling 2026-11-10: the transport is the step; the rule is the
    structure's (``StructureIndex.redact_value``, structure.md SR-7.1/SR-7.6),
    never a second rule set here. An element-wise redacted value (the NFC
    learn result) is delivered as its JSON text. Without a structure nothing
    is classified yet: ``_apply_structure`` redacts what was cached.
    """
    if structure is None:
        return state
    redacted = structure.index.redact_value(uuid, state.value)
    if redacted is state.value:
        return state
    return replace(state, value=redacted if isinstance(redacted, str) else json.dumps(redacted))


def _describe(reply: ParsedReply) -> str:
    """Describe an unsolicited reply for a log line: its command through the one log rule, and its code (§9.2)."""
    if isinstance(reply, LLResponse):
        try:
            commands.correlation_key(reply.control)
        except LoxoneProtocolError:
            return f"unroutable code {reply.code}"
        return f"{commands.command_for_log(reply.control)} code {reply.code}"
    return reply.dialect.value
