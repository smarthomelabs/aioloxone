"""The wire-level fake Miniserver: an aiohttp app that speaks the Loxone protocol.

:class:`FakeMiniserver` is the test double the library's tests — and from B.3
onwards the Home Assistant integration's tests — drive instead of mocks.  It
serves real HTTP and a real ``/ws/rfc6455`` websocket on 127.0.0.1, performs
the RSA/AES key exchange, token auth and secured commands with the same
primitives the client uses (:mod:`aioloxone.protocol.crypto`), frames binary
messages exactly as :mod:`aioloxone.protocol.framing` reads them, and can
inject every fault the supervisor (A.7) must survive.

Trust model: the fake is the *server* of the exchange.  It holds its own RSA
private key, invents salts and issues synthetic tokens.  Everything it serves
is invented (:func:`aioloxone.testing.structures.default_structure`); it never
talks to a real Miniserver and never replays the owner's structure file.

Evidence tags follow ``docs/rework/prompts/README.md`` §4.2 and
``docs/testing/fake-miniserver.md`` holds the full table.  In short: [D]
*Communicating with the Miniserver* v16.0/v17.0, [O] an observed capture or
the fork's production code, [R] the fork at ``d266d8e``, [X] lxcommunicator,
[I] inferred — every [I] behaviour sits behind a named knob with a
``LIVE-CHECKS.md`` entry (LC-A.5-1, LC-A.5-2).

Fork-parity API (B.3 migrates the integration's tests onto it):
:meth:`FakeMiniserver.feed`, :meth:`FakeMiniserver.drop`,
:attr:`FakeMiniserver.sent`.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import secrets
import time
import urllib.parse
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final, Self

from aiohttp import WSMsgType, web
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.padding import PKCS1v15

from aioloxone.protocol.commands import command_for_log
from aioloxone.protocol.crypto import HashAlg, Salt, SessionKey, hmac_hex, user_password_hash
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.tables import StateEntry, TextEntry
from aioloxone.protocol.timebase import loxone_time_to_2009_epoch

from .corpus import Corpus, CorpusFrame, load_corpus
from .encoding import encode_header, encode_text_table, encode_value_table
from .structures import (
    DEFAULT_ICON_UUID,
    DEFAULT_LAST_MODIFIED,
    default_states,
    default_structure,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

__all__ = [
    "AuthMode",
    "FakeMiniserver",
    "FakeMiniserverConfig",
    "Fault",
    "SentCommand",
    "run_fake_miniserver",
]

logger = logging.getLogger(__name__)

#: [D v16.0 p. 26] The AES key the client still holds when it sends
#: ``keyexchange`` — the payload is RSA-encrypted, the socket is not yet keyed.
_BOOTSTRAP_IV: Final = b"\x00" * 16

#: [D p. 30] Permission the fake records from a ``getjwt`` request (4 = app).
_DEFAULT_PERMISSION: Final = 4

#: Fallback token lifetime when the fake is asked for a token without a
#: configured TTL.  [I] LC-A.5-1: what firmware 17 hands out unasked is
#: unsettled; the fake answers the requested lifetime, else this.
_DEFAULT_TOKEN_TTL_SECONDS: Final = 14 * 24 * 3600

#: The connection count past which the fake reports ``hasEventSlots: false``. [design]
_MAX_EVENT_SLOTS: Final = 8

#: [D] Loxone's own "no event slot free" LL code.
_CODE_SLOTS_FULL: Final = 901

#: [D] Loxone's authentication timeout (LL code on the unauthenticated socket).
_CODE_AUTH_TIMEOUT: Final = 420

#: [X lxcommunicator] invalid token — treated like 401 by the client.
_CODE_INVALID_TOKEN: Final = 477

#: Argument index of the permission in ``getjwt/{hash}/{user}/{perm}/{uuid}/{info}``.
_GETJWT_PERMISSION_ARG: Final = 2

#: Argument index of the client uuid in the same command. [D p. 30]
_GETJWT_CLIENT_UUID_ARG: Final = 3

#: Argument index of the app name the client sends in the same command. [D p. 30]
_GETJWT_INFO_ARG: Final = 4

#: Command word that carries the client's own identity: its uuid and app name.
#: A corpus entry recorded from one client stays replayable by another because
#: :func:`_command_matches` does not compare those two arguments — the user and
#: the permission still have to match. [design]
_CLIENT_OWNED_ARGS: Final = frozenset({"jdev/sys/getjwt"})
_LOGIN_CLIENT_ARGS: Final = frozenset({_GETJWT_CLIENT_UUID_ARG, _GETJWT_INFO_ARG})

#: Argument index of the action in ``jdev/sps/ios/{hash}/{uuid}/{action}``.
_IOS_ACTION_ARG: Final = 2

#: Parts a complete salt envelope has (``salt``, the salt, then the command).
_SALT_ENVELOPE_PARTS: Final = 3

#: Default pause for :attr:`Fault.REPLY_DELAY` when the test names no duration.
_DEFAULT_REPLY_DELAY: Final = 0.05

#: Prefix marking a reply value that goes out as **bare JSON**, with no ``LL``
#: envelope: the ``authwithtoken`` token string is exactly that shape [O ll.py,
#: old fork].  Internal to the fake; it never reaches the wire.
BARE_REPLY: Final = "\x00bare/"

#: [D p. 31] ``authwithtoken`` has no ``jdev/sys/`` prefix on the wire.  The name
#: avoids "token"/"key" so the secret scanners do not flag a command word.
_AUTH_WITH_WORD: Final = "authwithtoken"

#: The segment a corpus entry writes where a per-run hash travels, so the entry
#: carries no credential (docs/corpus.md).  It matches any hash — see
#: :func:`_command_matches`.
_HASH_PLACEHOLDER: Final = "{hash}"

#: [D p. 30, R4 §2.5] Command words the firmware only answers over an
#: encrypted socket.  ``getkey2`` and ``getvisusalt`` are deliberately **not**
#: listed: they are the challenges that create the credentials and the fork
#: sends them plain [R].  A plain ``getjwt`` is declined with ``400`` [D p. 30].
#: ``authwithtoken`` appears without its ``jdev/sys/`` prefix [D p. 31].
_ENCRYPTED_ONLY: Final = frozenset(
    {
        "jdev/sys/getjwt",
        "jdev/sys/checktoken",
        "jdev/sys/refreshjwt",
        "jdev/sys/refreshtoken",
        "jdev/sys/killtoken",
        _AUTH_WITH_WORD,
        "jdev/sps/ios",
    }
)

#: The order the initial tables go out after ``enablebinstatusupdate``.
#: [I] LC-A.5-2 — the document lists the tables but not their order.
_INITIAL_TABLE_ORDER: Final = (
    MessageType.VALUE_TABLE,
    MessageType.TEXT_TABLE,
    MessageType.DAYTIMER_TABLE,
    MessageType.WEATHER_TABLE,
)

#: ``jdev/sps/io/listening``: PyLoxone's event-slot probe, answered with an
#: empty list because the fake never holds a slot. [R]
_LISTENING_PROBE: Final = "listening"

#: The reply value a handler produces: the reply string, or ``None`` to fall
#: through to the built-in behaviour.
CommandReply = str | None
#: A handler registered with :meth:`FakeMiniserver.add_handler` answers
#: ``(command, args, session)``.  A plain function is fine — only a handler
#: that needs to await (an Audioserver emulating a device) must be a coroutine
#: function, so a test author is never forced to write ``async def``.
CommandHandler = Callable[[str, tuple[str, ...], Any], CommandReply | Awaitable[CommandReply]]


class AuthMode(StrEnum):
    """How the fake guards its HTTP routes. [design]."""

    #: No HTTP credential check at all (the fork never sends one [R]).
    NONE = "none"
    #: HTTP basic auth against :attr:`FakeMiniserverConfig.username` /
    #: :attr:`~FakeMiniserverConfig.password` on every ``/jdev`` and ``/data``
    #: route (what a Gen 2 with "only via HTTPS + auth" is expected to want;
    #: **[I]** LC-A.5-1 — whether Gen 1 enforces it at all is unsettled).
    BASIC = "basic"


class Fault(StrEnum):
    """A misbehaviour the fake can inject; see :meth:`FakeMiniserver.inject`.

    Members are grouped by where they fire, because "inject a fault" means
    "arm the next thing that passes this point":

    * **on the next websocket accept** — :attr:`CLOSE_4003`,
      :attr:`CLOSE_4006`, :attr:`REFUSE_CONNECTIONS`, :attr:`AUTH_TIMEOUT`
    * **on the next command** — :attr:`CLOSE_4004`, :attr:`CLOSE_4005`,
      :attr:`CLOSE_4007`, :attr:`CLOSE_4008`, :attr:`CLOSE_1011`,
      :attr:`CLOSE_1000`, :attr:`DROP_TCP`, :attr:`STALL`, :attr:`NO_REPLIES`,
      :attr:`REPLY_DELAY`, :attr:`LL_CODE_503`, :attr:`LL_CODE_901`,
      :attr:`LL_CODE_477`
    * **on the next binary message** — :attr:`OUT_OF_SERVICE`,
      :attr:`ESTIMATED_HEADER`, :attr:`GARBAGE_HEADER`, :attr:`TRUNCATED_BODY`
    * **on the next structure request** — :attr:`CHANGE_LAST_MODIFIED`

    Parameters come from ``inject(fault, **kw)`` (``code=`` for a generic
    close, ``count=`` for refusals, ``seconds=`` for a delay,
    ``last_modified=`` for the structure stamp).
    """

    # -- close codes [D R4 §2.8] -----------------------------------------
    #: 4003 blocked after too many failed logins: closes right after open.
    CLOSE_4003 = "close_4003"
    #: 4004 some user changed.
    CLOSE_4004 = "close_4004"
    #: 4005 the connected user changed.
    CLOSE_4005 = "close_4005"
    #: 4006 the connecting user is disabled.
    CLOSE_4006 = "close_4006"
    #: 4007 firmware update running.
    CLOSE_4007 = "close_4007"
    #: 4008 no event slot free.
    CLOSE_4008 = "close_4008"
    #: 1011 unexpected server condition (generic abnormal close).
    CLOSE_1011 = "close_1011"
    #: 1000 clean close, initiated by the server.
    CLOSE_1000 = "close_1000"
    #: Close with an arbitrary code (``inject(Fault.CLOSE_CODE, code=…)``).
    CLOSE_CODE = "close_code"
    # -- transport faults --------------------------------------------------
    #: Stop responding and stop pushing; the socket stays open (half-open).
    STALL = "stall"
    #: Kill the TCP transport with no close frame (the abrupt case A.7 must
    #: distinguish from a polite close).
    DROP_TCP = "drop_tcp"
    #: Answer the next ``count`` websocket upgrade attempts with ``503``.
    REFUSE_CONNECTIONS = "refuse_connections"
    #: Reply to nothing (the client's own timeout decides).
    NO_REPLIES = "no_replies"
    #: Sleep ``seconds`` (default 0.05) before the next reply.
    REPLY_DELAY = "reply_delay"
    #: [D] 420 authentication timeout on the next unauthenticated command,
    #: then close.
    AUTH_TIMEOUT = "auth_timeout"
    # -- LL-level faults ---------------------------------------------------
    #: [D] 503 restarting on the next command.
    LL_CODE_503 = "ll_code_503"
    #: [D] 901 maximum concurrent connections on the next command.
    LL_CODE_901 = "ll_code_901"
    #: [X lxcommunicator] 477 invalid token on the next token-bound command.
    LL_CODE_477 = "ll_code_477"
    # -- framing faults ----------------------------------------------------
    #: [D p. 20] out-of-service header (identifier 5), then the socket closes.
    OUT_OF_SERVICE = "out_of_service"
    #: [D p. 20] an estimated-size header in front of the exact one.
    ESTIMATED_HEADER = "estimated_header"
    #: Send a frame whose first byte is not ``0x03``.
    GARBAGE_HEADER = "garbage_header"
    #: Announce a body longer than the one that follows (a desynchronised
    #: stream that never completes).
    TRUNCATED_BODY = "truncated_body"
    # -- data faults -------------------------------------------------------
    #: Serve a new ``lastModified`` from the next structure request on
    #: (drives the ``structure_changed`` path).
    CHANGE_LAST_MODIFIED = "change_last_modified"


@dataclass(frozen=True, slots=True, kw_only=True)
class SentCommand:
    """One command the fake received, after decryption. [design].

    ``command`` is the decrypted command text; ``route`` is its command word
    (``jdev/sps/io``, ``getjwt``, …) and ``args`` the remaining path parts, so
    tests never re-split a wire string.  ``secured`` marks an
    ``jdev/sps/ios`` command, ``encrypted`` one that arrived over
    ``enc``/``fenc``, ``authenticated`` the socket's auth state at the time.
    ``repr`` redacts: a command may carry a token or a visu hash.
    """

    command: str = field(repr=False)
    route: str
    args: tuple[str, ...] = ()
    encrypted: bool = False
    secured: bool = False
    authenticated: bool = False
    user: str | None = None
    transport: str = "ws"
    monotonic: float = 0.0
    received_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __repr__(self) -> str:
        """Secret-free view of the command."""
        return (
            f"SentCommand(command={command_for_log(self.command)!r}, route={self.route!r}, "
            f"secured={self.secured!r}, authenticated={self.authenticated!r})"
        )

    __str__ = __repr__


@dataclass(frozen=True, slots=True, kw_only=True)
class UserAccount:
    """One synthetic user of the fake. [design].

    ``password`` is a secret and stays out of the ``repr``.  ``hash_alg`` is
    the algorithm the fake uses in the challenge for *this* user — a test can
    give one user SHA1 and another SHA256 to exercise both login paths.
    """

    password: str = field(repr=False)
    hash_alg: HashAlg = HashAlg.SHA256

    def __repr__(self) -> str:
        """Secret-free representation."""
        return f"UserAccount(password='***', hash_alg={self.hash_alg.value!r})"

    __str__ = __repr__


@dataclass(frozen=True, slots=True, kw_only=True)
class EchoRule:
    """A rule turning one accepted command into a state change. [design].

    Built by :meth:`FakeMiniserver.echo`; ``value=None`` means "1.0 for
    on/true, 0.0 for off/false, else the numeric argument".
    """

    action_uuid: str
    action: str | None
    state_uuid: str
    value: float | str | None


@dataclass(slots=True)
class FakeMiniserverConfig:
    """Everything a :class:`FakeMiniserver` serves, as plain data. [design]."""

    structure: dict[str, Any] | None = None
    """Synthetic ``LoxAPP3`` document; ``None`` = :func:`default_structure`."""

    states: dict[str, float | str] | None = None
    """Initial state store; ``None`` = :func:`default_states`."""

    users: dict[str, UserAccount] | None = None
    """Synthetic accounts.  ``None`` = one ``"loxone"`` user, SHA256."""

    visu_code: str = "0000"
    """Synthetic visualisation password for secured commands (a secret)."""

    auth_mode: AuthMode = AuthMode.NONE
    """HTTP credential gate; see :class:`AuthMode`. [design] — the kit's own
    gate, not a claim about how firmware guards its HTTP."""

    username: str = "loxone"
    """Basic-auth user when :attr:`auth_mode` is :attr:`AuthMode.BASIC`."""

    credential: str = "fake-password"
    """Basic-auth password (a synthetic secret; never logged, never persisted)."""

    api_version: str = "10.2.0.1"
    """Answer of ``GET /jdev/cfg/api`` and the structure's API version."""

    firmware_version: str = "17.0.9.42"
    """Advertised firmware (``/jdev/sys/info``, ``LoxAPPversion3``)."""

    serial: str = "TEST-FAKE-0001"
    """Synthetic serial; never a real one (AGENTS.md rule 2)."""

    device_name: str = "FakeMiniserver"

    mac_address: str = "00:00:00:00:00:00"
    """Synthetic MAC; the ``/jdev/sys/info`` ``IP`` child carries a literal
    ``127.0.0.1``, which is the fake's own address, not a real host."""

    api_key: str = "0123456789abcdef0123456789abcdef"
    """Answer of ``GET /jdev/cfg/apiKey``'s ``key`` field (synthetic)."""

    tokens: tuple[str, ...] = ()
    """Tokens the fake accepts on a fresh socket (a persisted-token restart).
    See :meth:`FakeMiniserver.accept_token`."""

    token_ttl: timedelta | None = None
    """Lifetime the fake puts into ``validUntil``.  ``None`` =
    :data:`_DEFAULT_TOKEN_TTL_SECONDS`. **[I]** LC-A.5-1: firmware clamps
    long lifetimes; the fake clamps to :attr:`max_token_ttl` and echoes the
    rest (the A.4 client caps its own request at 7 days)."""

    max_token_ttl: timedelta = timedelta(days=7)
    """Clamp applied to a requested lifetime. [I] LC-A.5-1"""

    auth_with_token_bare: bool = True
    """Answer ``authwithtoken`` with the bare JSON token string [O ll.py];
    ``False`` answers an ``LL Code 200`` envelope instead (both are accepted
    by :class:`~aioloxone.protocol.auth.AuthMachine`)."""

    initial_tables: tuple[MessageType, ...] = _INITIAL_TABLE_ORDER
    """Which tables :meth:`FakeMiniserver.enable_status_updates` sends, in
    order.  [I] LC-A.5-2 for the order; empty = send nothing."""

    auth_deadline: float = 10.0
    """Seconds a socket may stay unauthenticated before the fake answers
    ``420`` and closes. [D R4 §2.1] (the *number* is [I] — LC-A.5-1)."""

    enforce_salt_registration: bool = False
    """Refuse an ``enc`` command whose salt the client never announced to the
    fake.  [I] LC-A.5-1: whether firmware keeps a salt counter at all is
    unobserved; the client-side rotation is A.4's."""

    require_visu_challenge: bool = True
    """Refuse ``jdev/sps/ios`` with ``Code 500`` when no ``getvisusalt``
    challenge is outstanding for that connection. [D p. 34] (the hash is
    meaningless without the salt the challenge carried).  ``False`` accepts
    such a command without checking the hash, so a test can drive a secured
    control without the challenge dance."""

    seed: int | None = None
    """Deterministic stream for salts, keys and tokens → byte-identical
    frames across two runs (see ``tests/testing/test_determinism.py``)."""

    corpus: Corpus | None = None
    """Corpus entry to replay; see :meth:`FakeMiniserver.from_corpus`."""

    def resolved_structure(self) -> dict[str, Any]:
        """Return the structure document to serve (a private copy).

        An explicit ``structure`` wins; else a corpus entry's own
        ``structure.json``, so a fake built from an entry serves what was
        recorded; else the synthetic default.
        """
        source: dict[str, Any] = default_structure()
        if self.structure is not None:
            source = self.structure
        elif self.corpus is not None and self.corpus.structure is not None:
            source = dict(self.corpus.structure)
        document: dict[str, Any] = json.loads(json.dumps(source))
        return document

    def resolved_states(self) -> dict[str, float | str]:
        """Return the initial state store.

        The store matches the structure that is actually served: an entry's own
        structure zeroes its states, the synthetic default comes with the
        sample values the docs describe.
        """
        if self.states is not None:
            return dict(self.states)
        if self.structure is None and self.corpus is not None and self.corpus.structure is not None:
            return _states_from_structure(self.corpus.structure)
        return default_states()

    def resolved_users(self) -> dict[str, UserAccount]:
        """Return the accounts the fake knows."""
        if self.users is not None:
            return dict(self.users)
        return {self.username: UserAccount(password=self.credential)}


@dataclass(slots=True)
class _Challenge:
    """One issued ``getkey2``/``getvisusalt`` challenge. [design]."""

    key: str
    salt: Salt
    hash_alg: HashAlg


@dataclass(slots=True)
class _Connection:
    """Per-socket state of the fake (server side, not the client machine)."""

    #: A real aiohttp websocket, or the HTTP-path stand-in (it never writes).
    ws: web.WebSocketResponse[bool] | _NullWebSocket
    request: web.Request
    session: SessionKey | None = None
    user: str | None = None
    token: str | None = None
    token_valid_until: datetime | None = None
    authenticated: bool = False
    status_enabled: bool = False
    #: Set by ``enablebinstatusupdate`` and cleared when the initial tables have
    #: gone out, so they follow the acknowledgement instead of racing it.
    pending_tables: bool = False
    challenge: _Challenge | None = None
    visu_challenges: deque[_Challenge] = field(default_factory=deque)
    known_salts: set[str] = field(default_factory=set)
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    deadline: asyncio.TimerHandle | None = None
    closed: bool = False
    writes: list[bytes | str] = field(default_factory=list)


@dataclass(slots=True, kw_only=True)
class _FaultState:
    """Armed faults with their parameters. [design].

    Mutable on purpose: :meth:`FakeMiniserver._take` decrements
    :attr:`remaining` as a fault is consumed.
    """

    kind: Fault
    remaining: int
    params: Mapping[str, Any] = field(default_factory=dict)


class FakeMiniserver:
    """A wire-level Loxone Miniserver test double (HTTP + ``/ws/rfc6455``).

    Start it with the ``fake_miniserver`` fixture, or outside pytest with
    :func:`run_fake_miniserver`; both bind an ephemeral port on 127.0.0.1 and
    tear everything down afterwards.  Drive it with a raw ``aiohttp`` client,
    the ``aioloxone.protocol`` primitives or (from B.x) the client session —
    nothing here simulates the client side.

    What it holds:

    * :attr:`states` — the unit states; :meth:`feed` moves one,
      :meth:`push` moves one *and* sends a delta table.
    * :meth:`echo` — a rule so a command produces a state change (read-back
      tests need the write to be visible on the wire, hard rule 7).
    * :attr:`sent` — every command it received, decrypted.
    * :meth:`inject` — a :class:`Fault`, armed for the next matching point.
    * :meth:`add_handler` — a reply builder for a command prefix, so A.13 and
      A.14 extend the fake without editing this module.
    """

    def __init__(self, config: FakeMiniserverConfig | None = None) -> None:
        """Create the fake (no socket yet); ``config`` defaults to all-defaults."""
        self.config = config or FakeMiniserverConfig()
        self._rng = _SeededStream(self.config.seed)
        self._structure = self.config.resolved_structure()
        self._last_modified: str = str(self._structure.get("lastModified", DEFAULT_LAST_MODIFIED))
        self.states: dict[str, float | str] = self.config.resolved_states()
        self._users = self.config.resolved_users()
        self._private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._public_spki_b64 = base64.b64encode(
            self._private_key.public_key().public_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        ).decode("ascii")
        self._text_rows = self._scan_text_rows()
        self._state_of_action = self._scan_actions()
        self._handlers: dict[str, CommandHandler] = {}
        self._echo_rules: list[EchoRule] = []
        self._sent: list[SentCommand] = []
        self._armed: list[_FaultState] = []
        self._revoked_tokens: set[str] = set()
        self._accepted_tokens: set[str] = set(self.config.tokens)
        self._issued: list[str] = []
        self._corpus_frames: tuple[CorpusFrame, ...] = ()
        self._corpus_commands: tuple[str, ...] = ()
        self._runner: web.AppRunner | None = None
        self._site: web.TCPSite | None = None
        self._port: int | None = None
        self._connections: list[_Connection] = []
        self._tasks: set[asyncio.Task[None]] = set()
        if self.config.corpus is not None:
            self._load_corpus(self.config.corpus)

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------

    @classmethod
    def from_corpus(cls, path: str | Path, **overrides: Any) -> Self:
        """Build a fake that replays a corpus entry. [design].

        Serves the entry's ``structure.json`` when it carries one (the synthetic
        default otherwise), sends its ``"in"`` frames in order once the client
        enables status updates, and keeps the recorded commands as expectations
        for :meth:`assert_sent_matches_corpus`.  Passing
        ``FakeMiniserverConfig(corpus=…`` directly is equivalent.
        """
        return cls(FakeMiniserverConfig(corpus=load_corpus(path), **overrides))

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    @property
    def sent(self) -> tuple[SentCommand, ...]:
        """Return every command the fake received, oldest first. [design] [fork-parity].

        Includes ``keepalive`` pings.  The fork's ``mock_connection`` exposed
        a mutable list under this name; here it is a snapshot so a test cannot
        rewrite its own evidence.
        """
        return tuple(self._sent)

    @property
    def url(self) -> str:
        """``http://127.0.0.1:<port>`` once started."""
        return f"http://127.0.0.1:{self._listening_port()}"

    @property
    def ws_url(self) -> str:
        """``ws://127.0.0.1:<port>/ws/rfc6455`` once started."""
        return f"ws://127.0.0.1:{self._listening_port()}/ws/rfc6455"

    def _listening_port(self) -> int:
        """Return the bound port; an unstarted fake has no address to hand out."""
        if self._port is None:
            message = "the fake Miniserver is not listening; await start() or run_fake_miniserver()"
            raise RuntimeError(message)
        return self._port

    @property
    def last_modified(self) -> str:
        """The ``lastModified`` stamp currently served. [design]."""
        return self._last_modified

    @property
    def connections(self) -> int:
        """Websocket connections the fake currently holds open."""
        return sum(1 for connection in self._connections if not connection.closed)

    @property
    def issued_tokens(self) -> tuple[str, ...]:
        """Tokens this fake has handed out.

        A fake's tokens are synthetic, so a test may inspect them; they must
        still never reach a log, a fixture or a commit (AGENTS.md rule 2).
        """
        return tuple(self._issued)

    @property
    def public_key_pem(self) -> str:
        """Return the SPKI blob with ``CERTIFICATE`` markers on **one line**. [O R4 §2.4].

        One line is what firmware 17 serves; a wrapped base64 blob is the
        browser-client shape, not the socket shape.
        """
        return f"-----BEGIN CERTIFICATE-----\n{self._public_spki_b64}\n-----END CERTIFICATE-----"

    # ------------------------------------------------------------------
    # State control
    # ------------------------------------------------------------------

    def feed(self, uuid: str, value: float | str) -> None:
        """Move one unit's state; nothing goes out on the wire. [fork-parity].

        The fork's ``mock_connection.feed``.  Use :meth:`push` to also send a
        delta table right now.
        """
        self.states[uuid] = value

    def push(self, uuid: str, value: float | str) -> None:
        """Set a state and push it to every status-enabled connection now.

        A ``str`` rides a text table (identifier 3), a number a value table
        (identifier 2) — the same split the wire makes [D v16.0 p. 21].
        """
        self.feed(uuid, value)
        self._spawn(self._broadcast(uuid))

    def set_states(self, states: Mapping[str, float | str]) -> None:
        """Replace the whole state store (used by corpus replay)."""
        self.states = dict(states)

    def set_last_modified(self, stamp: str) -> None:
        """Change the served ``lastModified`` stamp.

        This is what :attr:`Fault.CHANGE_LAST_MODIFIED` arms.
        """
        self._last_modified = stamp
        self._structure["lastModified"] = stamp
        self._structure["LastModified"] = stamp

    def echo(
        self,
        uuid: str,
        action: str | None,
        state_uuid: str,
        value: float | str | None = None,
    ) -> None:
        """Make an accepted command change ``state_uuid`` and push it. [design].

        ``uuid`` is the *action* uuid the client addresses (a switch's
        ``uuidAction``), ``action`` the command word to match (``"on"``,
        ``"off"``, a bare ``"1"`` …) or ``None`` for any accepted action.
        ``value=None`` derives the state from the action: 1.0 for ``on``/
        ``true``, 0.0 for ``off``/``false``, the numeric argument otherwise —
        which is exactly what a read-back test asserts (hard rule 7: a reply
        proves nothing, the pushed state does).
        """
        self._echo_rules.append(EchoRule(action_uuid=uuid, action=action, state_uuid=state_uuid, value=value))

    # ------------------------------------------------------------------
    # Commands and handlers
    # ------------------------------------------------------------------

    def add_handler(self, prefix: str, handler: CommandHandler) -> None:
        """Answer commands starting with ``prefix`` using ``handler``. [design].

        ``handler(command, args, session)`` returns the reply *value* string,
        or ``None`` to fall through.  Later registrations win for the same
        prefix.  This is how ``testing/statistics.py`` (A.13) and
        ``testing/audioserver.py`` (A.14) extend the fake without touching
        this module.
        """
        self._handlers[prefix] = handler

    # ------------------------------------------------------------------
    # Faults
    # ------------------------------------------------------------------

    def inject(self, fault: Fault, **params: Any) -> None:
        """Arm ``fault`` for its next matching point (see :class:`Fault`).

        Repeated calls arm repeatedly; a fault with a ``count`` parameter
        (refusals, closes) consumes that many events.  Unknown parameters are
        an error rather than a silently ignored knob — a fault that does not
        do what its name says is worse than no fault. [design]
        """
        allowed = _FAULT_PARAMS[fault]
        unknown = sorted(set(params) - set(allowed))
        if unknown:
            msg = f"{fault.value} takes {sorted(allowed) or 'no'} parameters, got {unknown}"
            raise TypeError(msg)
        self._armed.append(_FaultState(kind=fault, remaining=int(params.get("count", 1)), params=dict(params)))

    def clear_faults(self) -> None:
        """Disarm every armed fault."""
        self._armed.clear()

    def _take(self, fault: Fault, **defaults: Any) -> Mapping[str, Any] | None:
        """Consume one arming of ``fault`` and return its parameters.

        ``None`` when the fault is not armed.  Defaults fill parameters the
        caller did not pass to :meth:`inject`.
        """
        for index, armed in enumerate(self._armed):
            if armed.kind is not fault:
                continue
            params = {**defaults, **armed.params}
            armed.remaining -= 1
            if armed.remaining <= 0:
                del self._armed[index]
            return params
        return None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self, *, host: str = "127.0.0.1", port: int = 0) -> None:
        """Serve on ``host``:``port`` (port 0 = ephemeral).  Loopback only.

        Refuses a non-loopback host outright: a test kit that listens on a
        LAN interface would expose the whole house network to whatever the
        test injects (AGENTS.md rule 1).
        """
        if host not in {"127.0.0.1", "::1", "localhost"}:
            msg = f"the fake Miniserver refuses to listen on {host!r}; loopback only"
            raise ValueError(msg)
        runner = web.AppRunner(self.build_app(), handle_signals=False)
        await runner.setup()
        site = web.TCPSite(runner, host=host, port=port)
        await site.start()
        addresses = runner.addresses
        self._port = int(addresses[0][1]) if addresses else port
        self._runner = runner
        self._site = site

    async def stop(self) -> None:
        """Close every connection, socket and task the fake opened.  Idempotent.

        The pushed-table tasks are cancelled *first*: they hold sockets the
        teardown is about to close, and awaiting the close first would let them
        run on and write to a socket that is already gone.
        """
        pending = [task for task in self._tasks if not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self._tasks.clear()
        for connection in list(self._connections):
            if connection.deadline is not None:
                connection.deadline.cancel()
                connection.deadline = None
            if not isinstance(connection.ws, _NullWebSocket):  # every listed one is a real socket
                with contextlib.suppress(Exception):
                    await connection.ws.close()
        self._connections.clear()
        if self._site is not None:
            with contextlib.suppress(Exception):
                await self._site.stop()
            self._site = None
        if self._runner is not None:
            with contextlib.suppress(Exception):
                await self._runner.cleanup()
            self._runner = None
        self._port = None

    def build_app(self) -> web.Application:
        """Build the aiohttp app (for embedding in another runner or a test client)."""
        app = web.Application()
        app.router.add_get("/jdev/cfg/apiKey", self._handle_api_key)
        app.router.add_get("/jdev/cfg/api", self._handle_cfg_api)
        app.router.add_get("/jdev/sys/getPublicKey", self._handle_public_key)
        app.router.add_get("/jdev/sys/info", self._handle_sys_info)
        app.router.add_get("/data/LoxAPP3.json", self._handle_structure)
        app.router.add_get("/data/LoxAPPversion3.json", self._handle_version_json)
        app.router.add_get("/jdev/sps/LoxAPPversion3", self._handle_version_json)
        app.router.add_get("/jdev/sps/home", self._handle_home_http)
        app.router.add_get("/jdev/sps/io/listening", self._handle_listening)
        app.router.add_get("/jdev/sps/io/{command:.*}", self._handle_command_http)
        app.router.add_get("/jdev/sps/ios/{command:.*}", self._handle_command_http)
        app.router.add_get("/jdev/sps/{command:.*}", self._handle_jdev_sps)
        app.router.add_get("/jdev/sys/{command:.*}", self._handle_command_http)
        app.router.add_get("/jdev/{command:.*}", self._handle_unknown_route)
        app.router.add_get("/data/{command:.*}", self._handle_unknown_route)
        app.router.add_post("/{tail:.*}", self._handle_not_implemented)
        app.router.add_get("/ws/rfc6455", self._handle_websocket)
        return app

    # ------------------------------------------------------------------
    # HTTP: bootstrap endpoints
    # ------------------------------------------------------------------

    async def _handle_api_key(self, request: web.Request) -> web.Response:
        """``GET /jdev/cfg/apiKey`` — the first bootstrap call. [O R4 §2.4].

        The value is a JSON *string* whose fields the client reads: ``snr``,
        ``version``, ``key``, ``httpsStatus``, ``local``, ``isInTrust``.
        """
        if (denied := self._deny(request)) is not None:
            return denied
        value = {
            "snr": self.config.serial,
            "Version": self.config.firmware_version,
            "key": self.config.api_key,
            "httpsStatus": "valid",
            "local": True,
            "isInTrust": True,
        }
        return self._ll_http("jdev/cfg/apiKey", json.dumps(value, separators=(",", ":")))

    async def _handle_cfg_api(self, request: web.Request) -> web.Response:
        """``GET /jdev/cfg/api`` — api version and event-slot report. [O R4 §2.4]]."""
        if (denied := self._deny(request)) is not None:
            return denied
        value = {"Loxone::Version": self.config.api_version, "hasEventSlots": self._has_event_slots()}
        return self._ll_http("jdev/cfg/api", json.dumps(value, separators=(",", ":")))

    async def _handle_public_key(self, request: web.Request) -> web.Response:
        """``GET /jdev/sys/getPublicKey`` — SPKI in CERTIFICATE markers. [O R4 §2.4]]."""
        if (denied := self._deny(request)) is not None:
            return denied
        return self._ll_http("jdev/sys/getPublicKey", self.public_key_pem)

    async def _handle_sys_info(self, request: web.Request) -> web.Response:
        """``GET /jdev/sys/info`` — the status XML. [O R4 §2.12].

        The children a client actually reads, plus the counters the rework
        research names (``WatchdogWarnings``, ``RebootReason``, ``SDerrors``,
        ``MaxHeap``); values are synthetic and configurable through
        :attr:`FakeMiniserverConfig`.
        """
        if (denied := self._deny(request)) is not None:
            return denied
        xml = (
            "<information><about>"
            f"<Version>{self.config.firmware_version}</Version>"
            f"<ContentVersion>0</ContentVersion>"
            "<Boot>0</Boot><Load>0</Load><IP>127.0.0.1</IP>"
            f"<Name>{self.config.device_name}</Name>"
            f"<Serial>{self.config.serial}</Serial>"
            f"<MacAddress>{self.config.mac_address}</MacAddress>"
            "</about><status>"
            "<WatchdogWarnings>0</WatchdogWarnings>"
            "<RebootReason>0</RebootReason>"
            "<SDerrors>0</SDerrors>"
            "<MaxHeap>51600</MaxHeap>"
            "</status></information>"
        )
        return web.Response(text=xml, content_type="text/xml")

    async def _handle_version_json(self, request: web.Request) -> web.Response:
        """Answer ``LoxAPPversion3`` as bare JSON, no LL envelope. [O].

        The client compares this with the structure's ``lastModified``.
        """
        if (denied := self._deny(request)) is not None:
            return denied
        return web.json_response({"Loxone::Version": self._last_modified})

    async def _handle_structure(self, request: web.Request) -> web.Response:
        """``GET /data/LoxAPP3.json`` — the (synthetic) structure document."""
        if (denied := self._deny(request)) is not None:
            return denied
        if (modified := self._take(Fault.CHANGE_LAST_MODIFIED, last_modified=None)) is not None:
            stamp = modified.get("last_modified")
            self.set_last_modified(str(stamp) if stamp else _next_stamp(self._last_modified))
        return web.json_response(text=json.dumps(self._structure, separators=(",", ":")))

    async def _handle_home_http(self, request: web.Request) -> web.Response:
        """``GET /jdev/sps/home`` — the current states as a JSON map. [design].

        Runs through the command engine so the read lands in :attr:`sent` like
        any other command, whichever transport it arrived on.
        """
        if (denied := self._deny(request)) is not None:
            return denied
        return await self._answer_http(request, "jdev/sps/home")

    async def _handle_listening(self, request: web.Request) -> web.Response:
        """``GET /jdev/sps/io/listening`` — the fork's event-slot probe. [R]].

        The generic ``/jdev/sps/io/...`` route answers this command too; the
        explicit route exists so the probe is visible in :meth:`build_app`.
        """
        if (denied := self._deny(request)) is not None:
            return denied
        return await self._answer_http(request, f"jdev/sps/io/{_LISTENING_PROBE}")

    async def _answer_http(self, request: web.Request, command: str) -> web.Response:
        """Run one fixed command for a dedicated route and render its reply."""
        route, args = _split_route(command)
        value, code = await self._execute(self._http_connection(request), command, route, args, transport="http")
        return self._ll_http(command, value, code=code)

    async def _handle_jdev_sps(self, request: web.Request) -> web.Response:
        """Other ``/jdev/sps/...`` GETs are commands too (``checkuservisupwd``)."""
        return await self._handle_command_http(request)

    async def _handle_command_http(self, request: web.Request) -> web.Response:
        """Serve a ``/jdev/...`` command URL with Loxone reply shapes.

        Same command engine as the websocket, on an unkeyed, unauthenticated
        connection: the encrypted-only commands are declined exactly as on the
        socket, so an HTTP test sees the same LL algebra.
        """
        if (denied := self._deny(request)) is not None:
            return denied
        # The URL path *is* the command: /jdev/sps/io/<uuid>/on is the same
        # command as the websocket text "jdev/sps/io/<uuid>/on" [D p. 33], so
        # it is rebuilt from the path rather than from the captured tail.
        command = request.path.lstrip("/")
        connection = self._http_connection(request)
        route, args = _split_route(command)
        value, code = await self._execute(connection, command, route, args, transport="http")
        return self._ll_http(command, value, code=code)

    async def _handle_unknown_route(self, request: web.Request) -> web.Response:
        """Any other ``/jdev`` or ``/data`` path: HTML ``<errorcode>404``.

        [O R4 §2.8] An unknown *route* answers an HTML error page with no
        ``LL`` key — which is how a client tells it apart from an unknown
        *command* (``LL Code 404``).
        """
        del request  # the route is unknown, its details do not matter
        return self._html_error(404)

    async def _handle_not_implemented(self, request: web.Request) -> web.Response:
        """Serve ``501``: ``POST`` is not part of the protocol. [O R4 §2.1]]."""
        del request  # the body of a POST is not read, the method itself is refused
        return web.Response(status=501, text="Not Implemented", reason="Not Implemented")

    def _deny(self, request: web.Request) -> web.Response | None:
        """Return ``None`` when the request may proceed, else the ``401`` response."""
        if self.config.auth_mode is AuthMode.NONE or self._basic_auth_ok(request):
            return None
        return web.Response(status=401, headers={"WWW-Authenticate": 'Basic realm="FakeMiniserver"'})

    def _basic_auth_ok(self, request: web.Request) -> bool:
        header = request.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            raw = base64.b64decode(header[6:], validate=True).decode()
        except (ValueError, UnicodeDecodeError):
            return False
        user, _, password = raw.partition(":")
        return secrets.compare_digest(user, self.config.username) and secrets.compare_digest(
            password, self.config.credential
        )

    # ------------------------------------------------------------------
    # Websocket
    # ------------------------------------------------------------------

    async def _handle_websocket(self, request: web.Request) -> web.StreamResponse:
        """Serve the ``/ws/rfc6455`` command socket, or refuse it with ``503``."""
        if self._take(Fault.REFUSE_CONNECTIONS) is not None:
            # ``count=N`` arms N refusals (the arming's own remaining count),
            # so each refused upgrade consumes one and no second counter is
            # needed — a second one refused N+1 upgrades.
            return web.Response(status=503, text="no slot free")
        ws = web.WebSocketResponse(heartbeat=None, autoclose=False)
        await ws.prepare(request)
        connection = _Connection(ws=ws, request=request)
        self._connections.append(connection)
        self._arm_auth_deadline(connection)
        for fault in (Fault.CLOSE_4003, Fault.CLOSE_4006):
            if self._take(fault) is not None:
                await self._close_with(connection, _CLOSE_CODES[fault])
                return ws
        try:
            async for message in ws:
                if message.type is WSMsgType.TEXT:
                    await self._serve_frame(connection, str(message.data))
                elif message.type is WSMsgType.BINARY:
                    await self._serve_frame(connection, bytes(message.data).decode("utf-8", "replace"))
                else:
                    break
        finally:
            connection.closed = True
            if connection.deadline is not None:
                connection.deadline.cancel()
                connection.deadline = None
            with contextlib.suppress(ValueError):
                self._connections.remove(connection)
        return ws

    def _arm_auth_deadline(self, connection: _Connection) -> None:
        """[D R4 §2.1] An unauthenticated socket is closed with ``420``.

        The *deadline length* is :attr:`FakeMiniserverConfig.auth_deadline`;
        how long real firmware waits is [I] LC-A.5-1.
        """
        loop = asyncio.get_running_loop()
        connection.deadline = loop.call_later(self.config.auth_deadline, self._start_auth_expiry, connection)

    def _start_auth_expiry(self, connection: _Connection) -> None:
        """Build the expiry coroutine when the timer fires, not when it is armed.

        Creating it early and cancelling the handle would leak a coroutine that
        is never awaited (and ``RuntimeWarning`` in every fault test).
        """
        self._spawn(self._expire_auth(connection))

    async def _expire_auth(self, connection: _Connection) -> None:
        if connection.closed or connection.authenticated:
            return
        await self._send_ll(connection, "jdev/sys/keepalive", _CODE_AUTH_TIMEOUT, "0")
        await self._close_with(connection, 1011)

    async def _serve_frame(self, connection: _Connection, raw: str) -> None:
        """One inbound frame, with a fake-side bug logged before it closes the socket.

        Without this, a defect inside the fake surfaced only as "the fake sent
        nothing in time" in whichever test happened to be running.
        """
        try:
            await self._handle_frame(connection, raw)
        except Exception:
            logger.exception("fake: unhandled error while serving a command")
            raise

    async def _handle_frame(self, connection: _Connection, raw: str) -> None:
        """Handle one websocket text message from the client."""
        unwrapped = self._unwrap_encrypted(connection, raw)
        if unwrapped is None:
            return
        plain, fenc, encrypted = unwrapped
        self._register_salt(connection, plain)
        command, salt_prefix = _strip_salt(plain)
        if self._rejects_unregistered_salt(connection, command, encrypted=encrypted, salt=salt_prefix):
            return
        route, args = _split_route(command)
        if self._take(Fault.STALL) is not None:
            return
        if await self._apply_connection_faults(connection):
            return
        if await self._apply_auth_timeout_fault(connection, command):
            return
        if route == "keepalive":
            await self._answer_keepalive(connection, encrypted=encrypted)
            return
        if route.startswith("jdev/sys/refreshtoken"):
            # [D p. 29] the legacy form has a load-bearing trailing slash.
            route = "jdev/sys/refreshtoken"
        await self._answer_command(connection, command, route, args, encrypted=encrypted, fenc=fenc, salt=salt_prefix)

    def _rejects_unregistered_salt(self, connection: _Connection, command: str, *, encrypted: bool, salt: str) -> bool:
        """[I] LC-A.5-1: refuse an ``enc`` command whose salt was never announced.

        Whether firmware keeps a salt counter at all is unobserved, so the
        behaviour is a config knob, off by default.
        """
        if not self.config.enforce_salt_registration or not encrypted:
            return False
        if salt in connection.known_salts:
            return False
        self._spawn(self._send_ll(connection, command, 401, "0"))
        return True

    async def _answer_keepalive(self, connection: _Connection, *, encrypted: bool) -> None:
        """Answer ``keepalive`` with header identifier 6 and no body. [D R4 §2.1]]."""
        self._record(connection, "keepalive", "keepalive", (), encrypted=encrypted, transport="ws")
        await self._send_binary(connection, MessageType.KEEPALIVE, b"")

    async def _answer_command(  # noqa: PLR0913 - one command envelope
        self,
        connection: _Connection,
        command: str,
        route: str,
        args: tuple[str, ...],
        *,
        encrypted: bool,
        fenc: bool,
        salt: str,
    ) -> None:
        """Run one command and send its reply, unless a fault swallows it."""
        reply = await self._execute(connection, command, route, args, transport="ws", encrypted=encrypted)
        tables_wanted = connection.pending_tables
        connection.pending_tables = False
        value, code = reply
        if self._take(Fault.NO_REPLIES) is not None:
            return
        if (delay := self._take(Fault.REPLY_DELAY, seconds=_DEFAULT_REPLY_DELAY)) is not None:
            await asyncio.sleep(float(delay["seconds"]))
        control = f"salt/{salt}/{command}" if salt else command
        await self._send_ll(connection, control, code, value, fenc=fenc, salt_prefix=salt)
        if tables_wanted:
            # [I] LC-A.5-2 the acknowledgement is on the wire before the tables.
            await self._send_initial_tables(connection)

    async def _apply_auth_timeout_fault(self, connection: _Connection, route: str) -> bool:
        """[D] Answer 420 on an unauthenticated socket and close it."""
        if self._take(Fault.AUTH_TIMEOUT) is None:
            return False
        if connection.authenticated:
            return False
        await self._send_ll(connection, route, _CODE_AUTH_TIMEOUT, "0")
        await self._close_with(connection, 1011)
        return True

    async def _apply_connection_faults(self, connection: _Connection) -> bool:
        """Consume a fault that ends the socket; ``True`` when it did."""
        for fault, code in _CLOSE_CODES.items():
            if fault in _OPEN_ONLY_FAULTS:
                continue
            if self._take(fault) is not None:
                await self._close_with(connection, code)
                return True
        if (params := self._take(Fault.CLOSE_CODE, code=1011)) is not None:
            await self._close_with(connection, int(params["code"]))
            return True
        if self._take(Fault.DROP_TCP) is not None:
            transport = connection.request.transport
            if transport is not None:
                transport.abort()
            connection.closed = True
            return True
        return False

    async def _close_with(self, connection: _Connection, code: int) -> None:
        """Close one socket with ``code``; a socket already gone is not an error."""
        connection.closed = True
        if isinstance(connection.ws, _NullWebSocket):
            return
        with contextlib.suppress(Exception):
            await connection.ws.close(code=code)

    # ------------------------------------------------------------------
    # Encryption plumbing
    # ------------------------------------------------------------------

    def _unwrap_encrypted(self, connection: _Connection, raw: str) -> tuple[str, bool, bool] | None:
        """Return ``(plain_command, fenc, encrypted)`` for an inbound text message.

        ``enc``/``fenc`` bodies are ``urlenc(base64(cipher))`` [D p. 26]; the
        plaintext carries the salt envelope — ``salt/{salt}/{cmd}`` [D p. 26
        step 4] or ``nextSalt/{old}/{new}/{cmd}`` [D p. 9] — which stays on the
        returned string for :func:`_strip_salt` to split.  ``None`` means the
        message was not answerable (an ``enc`` body before ``keyexchange``).
        """
        if not raw.startswith("jdev/sys/enc/") and not raw.startswith("jdev/sys/fenc/"):
            return raw, False, False
        fenc = raw.startswith("jdev/sys/fenc/")
        body = raw.split("/sys/fenc/", 1)[1] if fenc else raw.split("/sys/enc/", 1)[1]
        if connection.session is None:
            self._record(connection, "unkeyed enc command", "jdev/sys/enc", (), encrypted=True, transport="ws")
            self._spawn(self._send_ll(connection, "jdev/sys/enc", 401, "0"))
            return None
        cipher = base64.b64decode(urllib.parse.unquote(body), validate=False)
        return connection.session.aes_decrypt(cipher).decode("utf-8", "replace"), fenc, True

    def _register_salt(self, connection: _Connection, plain: str) -> None:
        """Remember the salt a ``nextSalt`` rotation introduces. [design]."""
        if plain.startswith("nextSalt/"):
            parts = plain.removeprefix("nextSalt/").split("/")
            if parts:
                connection.known_salts.add(parts[1])

    # ------------------------------------------------------------------
    # The command engine (shared by HTTP and websocket)
    # ------------------------------------------------------------------

    async def _execute(  # noqa: PLR0913 - one command envelope
        self,
        connection: _Connection,
        command: str,
        route: str,
        args: tuple[str, ...],
        *,
        transport: str,
        encrypted: bool = False,
    ) -> tuple[str, int]:
        """Produce ``(value, code)`` for one command.

        A command the fake does not know is *not* an error: it answers the
        documented ``Code 200`` with ``"0"`` [O R4 §2.8], so there is always a
        reply.  A fault that swallows the reply is armed separately.
        """
        secured = route == "jdev/sps/ios"
        self._record(connection, command, route, args, encrypted=encrypted, secured=secured, transport=transport)
        if (fault_reply := self._fault_reply()) is not None:
            return fault_reply
        handler = self._match_handler(route)
        if handler is not None:
            produced = handler(command, args, connection)
            if isinstance(produced, Awaitable):
                produced = await produced
            if produced is not None:
                return produced, 200
        if route in _ENCRYPTED_ONLY and not encrypted:
            return "0", 400
        return await self._command(connection, command, route, args)

    def _fault_reply(self) -> tuple[str, int] | None:
        """Return the LL-code reply an armed fault demands, if any."""
        if self._take(Fault.LL_CODE_503) is not None:
            return "0", 503
        if self._take(Fault.LL_CODE_901) is not None:
            return "0", _CODE_SLOTS_FULL
        if self._take(Fault.LL_CODE_477) is not None:
            return "0", _CODE_INVALID_TOKEN
        return None

    def _match_handler(self, route: str) -> CommandHandler | None:
        best: CommandHandler | None = None
        best_len = -1
        for prefix, handler in self._handlers.items():
            if route.startswith(prefix) and len(prefix) > best_len:
                best, best_len = handler, len(prefix)
        return best

    async def _command(
        self, connection: _Connection, command: str, route: str, args: tuple[str, ...]
    ) -> tuple[str, int]:
        """Dispatch one command through the built-in table. [design]]."""
        auth = await self._auth_command(connection, command, route, args)
        if auth is not None:
            return auth
        match route:
            case "jdev/sps/ios":
                return await self._secured_command(connection, args)
            case "jdev/sps/io":
                return await self._io_command(command, args)
            case "jdev/sps/enablebinstatusupdate":
                return await self._enable_status_updates(connection)
            case "jdev/sps/home":
                return json.dumps(self.states, separators=(",", ":")), 200
            case _:
                # [O R4 §2.8] the trap: an unknown command answers Code 200
                # with "0", exactly like a real zero.
                return "0", 200

    # one return per command word: a table, not branching logic
    async def _auth_command(  # noqa: PLR0911
        self, connection: _Connection, command: str, route: str, args: tuple[str, ...]
    ) -> tuple[str, int] | None:
        """Dispatch the auth/token half of the table; ``None`` = not an auth word."""
        if route == _AUTH_WITH_WORD:  # [D p. 31] no ``jdev/sys/`` prefix
            return self._auth_with_token(connection, args)
        match route:
            case "jdev/sys/keyexchange":
                return self._keyexchange(connection, command)
            case "jdev/sys/getkey2":
                return self._getkey2(connection, args), 200
            case "jdev/sys/getvisusalt":
                return self._getvisusalt(connection, args), 200
            case "jdev/sys/getjwt":
                return self._getjwt(connection, args)
            case "jdev/sys/checktoken":
                return self._checktoken(connection, args)
            case "jdev/sys/refreshjwt" | "jdev/sys/refreshtoken":
                return self._refresh_token(connection, args)
            case "jdev/sys/killtoken":
                return self._killtoken(connection, args)
            case "jdev/sps/checkuservisupwd":
                return self._checkuservisupwd(connection, args)
            case _:
                return None

    # -- auth commands ----------------------------------------------------

    def _keyexchange(self, connection: _Connection, command: str) -> tuple[str, int]:
        """RSA-decrypt ``keyexchange/{b64}`` and hold the session key. [D p. 25-27].

        The payload is ``"{hexkey}:{hexiv}"`` under PKCS#1 v1.5 [D p. 27].  The
        base64 carries ``/`` characters, so the payload is everything behind the
        command word rather than one ``/``-separated argument.  The fake answers
        ``Code 200`` with ``"OK"`` — a client must not treat that as proof of
        anything but a well-formed key [O].
        """
        payload_b64 = command.removeprefix("jdev/sys/keyexchange/")
        if not payload_b64 or payload_b64 == command:
            return "0", 400
        try:
            payload = self._private_key.decrypt(base64.b64decode(payload_b64, validate=False), PKCS1v15())
            key_hex, _, iv_hex = payload.decode("ascii").partition(":")
            connection.session = SessionKey(key=bytes.fromhex(key_hex), iv=bytes.fromhex(iv_hex))
        except (ValueError, UnicodeDecodeError, IndexError) as exc:
            logger.debug("fake: key exchange refused (%s)", type(exc).__name__)
            return "0", 400
        return "OK", 200

    def _getkey2(self, connection: _Connection, args: tuple[str, ...]) -> str:
        """Issue a ``{key, salt, hashAlg}`` challenge. [D p. 29].

        An unknown user is *not* rejected: the fake fabricates a fresh salt
        and answers SHA256, so the failure only shows later as a wrong
        password — the pitfall the client's :func:`unknown_user_suspected`
        discriminates. [O R4 §2.5]
        """
        user = urllib.parse.unquote(args[0]) if args else ""
        account = self._users.get(user)
        connection.user = user
        if account is None:
            challenge = _Challenge(key=self._rng.hex(32), salt=self._new_salt(), hash_alg=HashAlg.SHA256)
        else:
            challenge = _Challenge(
                key=self._rng.hex(32),
                salt=Salt(
                    hex=_stable_hex(f"{self._rng.label}:{user}", 32),
                    created=datetime.now(UTC),
                    uses=0,
                ),
                hash_alg=account.hash_alg,
            )
        connection.challenge = challenge
        connection.known_salts.add(challenge.salt.hex)
        return _lower_code_value(
            {"key": challenge.key, "salt": challenge.salt.hex, "hashAlg": challenge.hash_alg.value}
        )

    def _getvisusalt(self, connection: _Connection, args: tuple[str, ...]) -> str:
        """Issue a visu challenge; one per queued secured command. [D p. 34].

        Like ``getkey2`` it never rejects a user [O R4 §2.5] — it invents a
        salt for anyone who asks.
        """
        del args
        challenge = _Challenge(key=self._rng.hex(32), salt=self._new_salt(), hash_alg=HashAlg.SHA256)
        connection.visu_challenges.append(challenge)
        return _lower_code_value(
            {"key": challenge.key, "salt": challenge.salt.hex, "hashAlg": challenge.hash_alg.value}
        )

    def _getjwt(self, connection: _Connection, args: tuple[str, ...]) -> tuple[str, int]:
        """Verify the login hash and issue a token. [D p. 30].

        ``getjwt/{loginHash}/{user}/{permission}/{clientUuid}/{info}``.  A
        wrong password (or an unknown user, whose salt the fake fabricated)
        answers ``401`` with an empty token, which the client maps to
        ``LoxoneInvalidCredentialsError``. [D R4 §2.5]
        """
        login_hash = args[0] if args else ""
        user = urllib.parse.unquote(args[1]) if len(args) > 1 else ""
        account = self._users.get(user)
        challenge = connection.challenge
        if account is None or challenge is None:
            return _token_value(token=""), 401
        expected = _login_hash(account, user, challenge)
        if not secrets.compare_digest(expected, login_hash):
            return _token_value(token=""), 401
        connection.user = user
        return self._issue_token(connection, args), 200

    def _issue_token(self, connection: _Connection, args: tuple[str, ...]) -> str:
        ttl = self.config.token_ttl or timedelta(seconds=_DEFAULT_TOKEN_TTL_SECONDS)
        ttl = min(ttl, self.config.max_token_ttl)
        permission = _int_or(_arg(args, _GETJWT_PERMISSION_ARG), _DEFAULT_PERMISSION)
        client_uuid = _arg(args, _GETJWT_CLIENT_UUID_ARG)
        token = self._rng.token(user=connection.user or "", permission=permission, client_uuid=client_uuid)
        valid_until = datetime.now(UTC) + ttl
        connection.token = token
        connection.token_valid_until = valid_until
        connection.authenticated = True
        self._issued.append(token)
        return _token_value(token=token, valid_until=valid_until, rights=permission)

    def _checktoken(self, connection: _Connection, args: tuple[str, ...]) -> tuple[str, int]:
        """Answer ``checktoken/{tokenHash}/{user}``: is the presented token alive? [D p. 31-32]]."""
        return ("OK", 200) if self._token_hash_ok(connection, args) else (_token_value(token=""), 401)

    def _auth_with_token(self, connection: _Connection, args: tuple[str, ...]) -> tuple[str, int]:
        """``authwithtoken/{tokenHash}/{user}`` — no ``jdev/sys`` prefix. [D p. 31].

        Success is answered either with the bare JSON token string [O ll.py,
        the old fork] or an ``LL Code 200`` envelope, per
        :attr:`FakeMiniserverConfig.auth_with_token_bare`; both authenticate
        the socket here.
        """
        if not self._token_hash_ok(connection, args):
            return _token_value(token=""), 401
        connection.authenticated = True
        token = connection.token or ""
        if self.config.auth_with_token_bare:
            return f"{BARE_REPLY}{json.dumps(token)}", 200
        return "OK", 200

    def _refresh_token(self, connection: _Connection, args: tuple[str, ...]) -> tuple[str, int]:
        """Answer ``refreshjwt``/legacy ``refreshtoken``: reissue for a live token. [D p. 31]]."""
        if not self._token_hash_ok(connection, args):
            return _token_value(token=""), 401
        connection.token = None
        return self._issue_token(connection, args), 200

    def _killtoken(self, connection: _Connection, args: tuple[str, ...]) -> tuple[str, int]:
        """Answer ``killtoken/{tokenHash}/{user}``: revoke and record. [D p. 32]]."""
        del args
        if connection.token is not None:
            self._revoked_tokens.add(connection.token)
        connection.token = None
        connection.authenticated = False
        return "Token invalidiert", 200

    def _token_hash_ok(self, connection: _Connection, args: tuple[str, ...]) -> bool:
        """Compare a presented ``tokenHash`` with ``HMAC(key, token)``. [D p. 29].

        Candidates are the token this connection was issued plus the tokens the
        fake was told to accept (:meth:`accept_token`,
        :attr:`FakeMiniserverConfig.tokens`) — that is how a token persisted
        across a Home Assistant restart authenticates on a brand-new socket.
        """
        challenge = connection.challenge
        presented = args[0] if args else ""
        if challenge is None or not presented:
            return False
        for token in self._candidate_tokens(connection):
            if token in self._revoked_tokens:
                continue
            expected = hmac_hex(challenge.hash_alg, challenge.key, token)
            if secrets.compare_digest(expected, presented):
                connection.token = token
                return True
        return False

    def _candidate_tokens(self, connection: _Connection) -> tuple[str, ...]:
        """Return the tokens this socket may authenticate with (issued, then accepted)."""
        candidates = tuple(self._accepted_tokens)
        if connection.token is not None:
            candidates += (connection.token,)
        return candidates

    @property
    def revoked_tokens(self) -> tuple[str, ...]:
        """Return the tokens a ``killtoken`` revoked on this fake."""
        return tuple(self._revoked_tokens)

    @property
    def tokens_issued(self) -> tuple[str, ...]:
        """Return every token this fake has ever issued (newest last)."""
        return tuple(self._issued)

    def accept_token(self, token: str) -> None:
        """Pre-load a token the fake should accept on any new socket. [design].

        A token is bound to the client it was issued to [D p. 30], so this is
        the fake's way of modelling a *reused* token: the integration restarts,
        presents ``HMAC(key, token)`` and the fake must recognise it.  A test
        that survives a fake restart must seed the token here.
        """
        self._accepted_tokens.add(token)

    def _checkuservisupwd(self, connection: _Connection, args: tuple[str, ...]) -> tuple[str, int]:
        """Answer ``checkuservisupwd/{hash}``: the config-flow credential probe. [D p. 34]].

        The hash is built from the ``getvisusalt`` challenge the client just
        received, so the probe consumes one challenge exactly like a secured
        command does.  A probe with no challenge outstanding is refused
        ``401``: what firmware answers then is unobserved [I] LC-A.5-1.
        """
        presented = args[0] if args else ""
        challenge = connection.visu_challenges.popleft() if connection.visu_challenges else None
        if challenge is None:
            return "0", 401
        expected = hmac_hex(
            challenge.hash_alg,
            challenge.key,
            user_password_hash(challenge.hash_alg, self.config.visu_code, challenge.salt.hex),
        )
        return ("OK", 200) if secrets.compare_digest(expected, presented) else ("0", 401)

    # -- state commands ----------------------------------------------------

    async def _secured_command(self, connection: _Connection, args: tuple[str, ...]) -> tuple[str, int]:
        """``jdev/sps/ios/{hash}/{uuid}/{action}`` — a secured write. [D p. 34].

        ``Code 500`` means the visualisation password was wrong [D]; a fresh
        ``getvisusalt`` challenge is required for each command (one reply
        releases exactly one queued request, which is why the fake pops one).
        """
        presented = args[0] if args else ""
        uuid = _arg(args, 1)
        action = _arg(args, _IOS_ACTION_ARG)
        challenge = connection.visu_challenges.popleft() if connection.visu_challenges else None
        if challenge is None:
            if self.config.require_visu_challenge:
                return "0", 500
            # Knob off: there is no challenge to verify against, so the hash is
            # not checked at all.  A test uses this to drive a secured control
            # without the challenge dance.
            return await self._apply_state(uuid, action)
        expected = hmac_hex(
            challenge.hash_alg,
            challenge.key,
            user_password_hash(challenge.hash_alg, self.config.visu_code, challenge.salt.hex),
        )
        if not secrets.compare_digest(expected, presented):
            return "0", 500
        return await self._apply_state(uuid, action)

    async def _io_command(self, command: str, args: tuple[str, ...]) -> tuple[str, int]:
        """``jdev/sps/io/{uuid}/{action}[/{value}]`` — a plain write. [D p. 33].

        An unknown uuid or action answers ``Code 200`` with ``"0"``: the
        documented trap that makes a reply worthless as proof. [O]
        """
        uuid = args[0] if args else ""
        action = args[1] if len(args) > 1 else ""
        if uuid == _LISTENING_PROBE:
            # [R] PyLoxone polls "jdev/sps/io/listening" for event slots; the
            # fake never holds one, so the list is always empty.
            return "[]", 200
        if uuid not in self._state_of_action and uuid not in self.states:
            return "0", 200
        if not self._known_action(action):
            return "0", 200
        del command
        return await self._apply_state(uuid, "/".join(args[1:]) or action)

    async def _apply_state(self, uuid: str, action: str) -> tuple[str, int]:
        """Apply an accepted action and push the resulting state. [design].

        The delta carries the *state* uuid the echo rule moved, which is what a
        client subscribes to — not the action uuid the command named (they
        differ for most Loxone types).
        """
        changed = self._apply_echo(uuid, action)
        if not changed:
            return "OK", 200
        for state_uuid in changed:
            self._spawn(self._broadcast(state_uuid))
        return "OK", 200

    def _apply_echo(self, uuid: str, action: str) -> tuple[str, ...]:
        """Run the echo rules for one command; the state uuids they moved."""
        head, _, argument = action.partition("/")
        changed: list[str] = []
        for rule in self._echo_rules:
            if rule.action_uuid != uuid or (rule.action is not None and rule.action != head):
                continue
            self.states[rule.state_uuid] = _echo_value(rule, head, argument, self.states.get(rule.state_uuid, 0.0))
            changed.append(rule.state_uuid)
        return tuple(changed)

    @staticmethod
    def _known_action(action: str) -> bool:
        head = action.partition("/")[0]
        return head in {"on", "off", "true", "false", "min", "max", "stop"} or head.replace(".", "", 1).isdigit()

    async def _enable_status_updates(self, connection: _Connection) -> tuple[str, int]:
        """``enablebinstatusupdate``: acknowledge, then send the initial tables.

        [D p. 22] the tables exist; **[I]** LC-A.5-2 their *order* and count.
        The tables are only *requested* here: :meth:`_answer_command` sends them
        once the acknowledgement is on the wire, so a client can always match
        the reply to its command before the tables arrive. A spawned task would
        have raced that reply, because the task starts at the ack's first await.
        """
        connection.status_enabled = True
        connection.pending_tables = True
        return "OK", 200

    # ------------------------------------------------------------------
    # Outbound framing
    # ------------------------------------------------------------------

    async def _send_initial_tables(self, connection: _Connection) -> None:
        """Send the corpus frames, else the configured initial tables. [design].

        A table the fake has no data for (daytimer, weather) is skipped rather
        than announced empty, so the number of tables a client counts is the
        number that carry entries. [I] LC-A.5-2
        """
        if self._corpus_frames:
            await self._send_corpus_frames(connection)
            return
        bodies = {
            MessageType.VALUE_TABLE: encode_value_table(self._value_entries()),
            MessageType.TEXT_TABLE: encode_text_table(self._text_entries()),
        }
        for kind in self.config.initial_tables:
            await self._send_table(connection, kind, bodies.get(kind, b""))

    async def _send_corpus_frames(self, connection: _Connection) -> None:
        """Replay the corpus' inbound frames as the real socket would. [D p. 19-20].

        Header frame first, then the payload frame, per message.
        """
        for frame in self._corpus_frames:
            if frame.kind == "text":
                await self._send_raw(connection, frame.text or "")
                continue
            payload = frame.payload_bytes()
            await self._send_raw(connection, frame.header_bytes())
            if payload:
                await self._send_raw(connection, payload)

    async def _broadcast(self, uuid: str) -> None:
        for connection in list(self._connections):
            if connection.closed or not connection.status_enabled or not connection.authenticated:
                continue
            if isinstance(self.states.get(uuid), str):
                await self._send_table(connection, MessageType.TEXT_TABLE, encode_text_table([self._text_entry(uuid)]))
            else:
                await self._send_table(
                    connection, MessageType.VALUE_TABLE, encode_value_table([self._value_entry(uuid)])
                )

    async def _send_table(self, connection: _Connection, kind: MessageType, body: bytes) -> None:
        if not body:
            return
        await self._send_binary(connection, kind, body)

    async def _send_binary(self, connection: _Connection, kind: MessageType, body: bytes) -> None:
        """Send ``header`` then ``body`` as two messages, with framing faults. [D]].

        A message with no payload — the keepalive answer, identifier 6 — is the
        header alone [D R4 §2.1], so the empty body is not sent as a frame.
        """
        if self._take(Fault.OUT_OF_SERVICE) is not None:
            await self._send_raw(connection, encode_header(MessageType.OUT_OF_SERVICE, b""))
            await self._close_with(connection, 1000)
            return
        if self._take(Fault.GARBAGE_HEADER) is not None:
            await self._send_raw(connection, b"\x04\x00\x00\x00\x00\x00\x00\x00")
            return
        header = encode_header(kind, body)
        if self._take(Fault.ESTIMATED_HEADER) is not None:
            # [D p. 20] an estimated header announces a guessed size and the
            # exact header follows it.
            await self._send_raw(connection, encode_header(kind, body, estimated=True, declare=len(body) + 16))
        if self._take(Fault.TRUNCATED_BODY) is not None:
            await self._send_raw(connection, encode_header(kind, body, declare=len(body) + 8))
            await self._send_raw(connection, body[: max(len(body) - 8, 1)])
            return
        await self._send_raw(connection, header)
        if body:
            await self._send_raw(connection, body)

    async def _send_raw(self, connection: _Connection, payload: bytes | str) -> None:
        """One outbound websocket message, tracked for the determinism test."""
        ws = connection.ws
        if connection.closed or isinstance(ws, _NullWebSocket) or ws.closed:
            return
        async with connection.send_lock:
            connection.writes.append(payload)
            try:
                if isinstance(payload, bytes):
                    await ws.send_bytes(payload)
                else:
                    await ws.send_str(payload)
            except (ConnectionError, RuntimeError):
                connection.closed = True
                logger.debug("fake: peer gone while sending")

    async def _send_ll(  # noqa: PLR0913 - one reply envelope
        self,
        connection: _Connection,
        control: str,
        code: int,
        value: str,
        *,
        fenc: bool = False,
        salt_prefix: str = "",
    ) -> None:
        """Send one text reply, as an ``LL`` envelope or a bare JSON value.

        [O] the reply key spelling depends on the endpoint, not the transport:
        object payloads carry lowercase ``code`` (``getkey2``, ``getvisusalt``,
        token replies), string payloads ``Code``.  A value built with
        :data:`BARE_REPLY` is sent as bare JSON with no envelope at all — the
        ``authwithtoken`` token string [O ll.py].  With ``fenc`` the *control*
        field carries the ciphertext, as
        :func:`~aioloxone.protocol.crypto.decrypt_control` expects [O R].
        """
        text = self._render_ll(control, code, value, salt_prefix=salt_prefix)
        if fenc and connection.session is not None:
            if value.startswith(BARE_REPLY):
                text = value.removeprefix(BARE_REPLY)
            plain = f"salt/{salt_prefix}/{text}" if salt_prefix else text
            cipher = connection.session.aes_encrypt(plain)
            control_cipher = "jdev/sys/enc/" + base64.b64encode(cipher).decode("ascii")
            text = self._render_ll(control_cipher, code, "OK")
        await self._send_raw(connection, text)

    def _render_ll(self, control: str, code: int, value: str, *, salt_prefix: str = "") -> str:
        """Render one reply text: the bare form, or the ``LL`` envelope. [O]]."""
        if value.startswith(BARE_REPLY):
            return value.removeprefix(BARE_REPLY)
        payload: Any = json.loads(value) if _is_json(value) else value
        key = "code" if isinstance(payload, dict) else "Code"
        del salt_prefix
        return json.dumps({"LL": {"control": control, key: code, "value": payload}}, separators=(",", ":"))

    # ------------------------------------------------------------------
    # Corpus replay expectations
    # ------------------------------------------------------------------

    def _load_corpus(self, corpus: Corpus) -> None:
        """Index the entry's inbound frames and recorded commands."""
        self._corpus_frames = tuple(frame for frame in corpus.frames if frame.direction == "in")
        self._corpus_commands = tuple(record.wire for record in corpus.commands)

    def assert_sent_matches_corpus(self) -> None:
        """Assert every command the corpus recorded was actually sent. [design].

        Matching is on the decrypted command text (the corpus records the
        logical command, the wire carries it inside the salt envelope) and treats
        the entry's ``{hash}`` segment as the per-run hash it stands for — see
        :func:`_command_matches`.
        """
        sent = [item.command for item in self._sent]
        missing = [
            expected
            for expected in self._corpus_commands
            if not any(_command_matches(expected, actual) for actual in sent)
        ]
        if missing:
            msg = f"corpus commands never received: {missing}"
            raise AssertionError(msg)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _new_salt(self) -> Salt:
        return Salt(hex=self._rng.hex(32), created=datetime.now(UTC), uses=0)

    def _value_entries(self) -> list[StateEntry]:
        return [
            StateEntry(uuid=uuid, value=float(value))
            for uuid, value in self.states.items()
            if not isinstance(value, str)
        ]

    def _value_entry(self, uuid: str) -> StateEntry:
        return StateEntry(uuid=uuid, value=float(self.states.get(uuid, 0.0)))

    def _text_entries(self) -> list[TextEntry]:
        return [self._text_entry(uuid) for uuid in self._text_rows if isinstance(self.states.get(uuid), str)]

    def _text_entry(self, uuid: str) -> TextEntry:
        text = self.states.get(uuid, "")
        return TextEntry(
            uuid=uuid,
            icon_uuid=self._text_rows.get(uuid, DEFAULT_ICON_UUID),
            text=text if isinstance(text, str) else str(text),
        )

    def _scan_text_rows(self) -> dict[str, str]:
        """Map text-state uuid to its icon uuid from the served structure. [design].

        The text table always carries an icon uuid [D v16.0 p. 21]; the
        synthetic structure names it per control, and states not named there
        get :data:`~aioloxone.testing.structures.DEFAULT_ICON_UUID`.
        """
        rows: dict[str, str] = {}
        for control in self._structure.get("controls", {}).values():
            if not isinstance(control, dict):
                continue
            states = control.get("states", {})
            if not isinstance(states, dict):
                continue
            for name, uuid in states.items():
                if isinstance(uuid, str) and name.startswith("text"):
                    rows[uuid] = str(control.get("icon", DEFAULT_ICON_UUID))
        return rows

    def _scan_actions(self) -> dict[str, str]:
        """Map an action uuid to the control that owns it. [design]]."""
        actions: dict[str, str] = {}
        for uuid, control in self._structure.get("controls", {}).items():
            if isinstance(control, dict) and isinstance(control.get("uuidAction"), str):
                actions[str(control["uuidAction"])] = str(uuid)
                actions.setdefault(str(uuid), str(uuid))
        return actions

    def _ll_http(self, control: str, value: str, *, code: int = 200) -> web.Response:
        """Send an LL reply as an HTTP JSON response, dialect included. [O]]."""
        return web.json_response(text=self._render_ll(control, code, value))

    def _html_error(self, code: int) -> web.Response:
        """Serve the HTML error page an unknown *route* answers. [O R4 §2.8]]."""
        return web.Response(
            status=code,
            text=f"<html><head><errorcode>{code}</errorcode></head><body>unknown route</body></html>",
            content_type="text/html",
        )

    def _has_event_slots(self) -> bool:
        return self.connections < _MAX_EVENT_SLOTS

    def _http_connection(self, request: web.Request) -> _Connection:
        """Return a stand-in connection for HTTP commands (never keyed, never authed)."""
        return _Connection(ws=_NULL_WS, request=request)

    def _record(  # noqa: PLR0913 - one record per sent command
        self,
        connection: _Connection,
        command: str,
        route: str,
        args: tuple[str, ...],
        *,
        encrypted: bool = False,
        secured: bool = False,
        transport: str = "ws",
    ) -> None:
        self._sent.append(
            SentCommand(
                command=command,
                route=route,
                args=args,
                encrypted=encrypted,
                secured=secured,
                authenticated=connection.authenticated,
                user=connection.user,
                transport=transport,
                monotonic=time.monotonic(),
            )
        )

    def _spawn(self, awaitable: Awaitable[None]) -> None:
        task = asyncio.ensure_future(awaitable)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)


_CLOSE_CODES: Final = {
    Fault.CLOSE_4003: 4003,
    Fault.CLOSE_4004: 4004,
    Fault.CLOSE_4005: 4005,
    Fault.CLOSE_4006: 4006,
    Fault.CLOSE_4007: 4007,
    Fault.CLOSE_4008: 4008,
    Fault.CLOSE_1011: 1011,
    Fault.CLOSE_1000: 1000,
}

#: Close faults that fire on the socket *accept*, before any command.
_OPEN_ONLY_FAULTS: Final = frozenset({Fault.CLOSE_4003, Fault.CLOSE_4006})

#: Which ``inject(fault, **kw)`` keywords each fault accepts.
_FAULT_PARAMS: Final = {
    fault: ()
    for fault in Fault
    if fault
    not in {
        Fault.CLOSE_CODE,
        Fault.REFUSE_CONNECTIONS,
        Fault.REPLY_DELAY,
        Fault.CHANGE_LAST_MODIFIED,
    }
} | {
    Fault.CLOSE_CODE: ("code",),
    Fault.REFUSE_CONNECTIONS: ("count",),
    Fault.REPLY_DELAY: ("seconds",),
    Fault.CHANGE_LAST_MODIFIED: ("last_modified",),
}


class _NullWebSocket:
    """Stand-in for a websocket on the HTTP path: never opened, never sends. [design].

    Only :attr:`closed` is ever read on it — every outbound helper returns
    straight away on a closed socket — so the null object fakes nothing else.
    """

    closed = True


_NULL_WS: Final = _NullWebSocket()


class _SeededStream:
    """Deterministic stream of salts, challenge keys and tokens. [design].

    Seeded, the fake produces byte-identical frames across runs, which is how
    the determinism self-test works.  Unseeded it wraps the operating-system
    source.  Nothing here is a secret the fake must protect — it *is* the
    server — but the values are synthetic by construction.
    """

    def __init__(self, seed: int | None) -> None:
        self.seed = seed
        self.label = _stable_hex(f"aioloxone-fake-{seed if seed is not None else secrets.token_hex(8)}", 32)
        self._counter = 0
        self.salts_issued: set[str] = set()

    def _digest(self, label: str) -> str:
        import hashlib  # noqa: PLC0415 — local so the module's import surface stays small

        return hashlib.sha256(f"{self.label}/{label}".encode()).hexdigest()

    def hex(self, chars: int) -> str:
        """Return a deterministic-per-stream hex blob of ``chars`` characters."""
        self._counter += 1
        return self._digest(f"hex/{self._counter}")[:chars]

    def token(self, *, user: str, permission: int, client_uuid: str) -> str:
        """Return a synthetic JWT-shaped token (header.payload.signature). [I] LC-A.5-1.

        Structurally a compact JWS so a client can read its claims; signed
        with a fake HMAC key the fake never verifies.  Real firmware signs its
        own claims and clamps lifetimes — LC-A.5-1.
        """
        import hashlib  # noqa: PLC0415

        self._counter += 1
        body = f"{user}/{permission}/{client_uuid}/{self._counter}"
        digest = hashlib.sha256(f"{self.label}/{body}".encode()).digest()
        blob = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
        return f"eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJmYWtlZCJ9.{blob}"


def _stable_hex(label: str, chars: int) -> str:
    import hashlib  # noqa: PLC0415

    return hashlib.sha256(label.encode()).hexdigest()[:chars]


def _split_route(command: str) -> tuple[str, tuple[str, ...]]:
    """``jdev/sps/io/<uuid>/on`` → ``("jdev/sps/io", ("<uuid>", "on"))``."""
    parts = command.split("/")
    if len(parts) <= 1:
        return command, ()
    keep = 3 if parts[0] == "jdev" else 1
    return "/".join(parts[:keep]), tuple(parts[keep:])


def _strip_salt(plain: str) -> tuple[str, str]:
    """Split a salt envelope off a decrypted command. [D p. 9, p. 26].

    Handles both shapes the client can send: ``salt/{salt}/{cmd}`` and the
    rotation form ``nextSalt/{old}/{new}/{cmd}`` (whose introduced salt is
    registered separately).  A trailing NUL — the terminator the protocol does
    not document but requires [O fork] — is dropped.
    """
    text = plain.rstrip("\0")
    if text.startswith("nextSalt/"):
        parts = text.split("/")
        if len(parts) > _SALT_ENVELOPE_PARTS:
            return "/".join(parts[_SALT_ENVELOPE_PARTS:]), parts[2]
        return text, ""
    if not text.startswith("salt/"):
        return text, ""
    parts = text.split("/")
    if len(parts) < _SALT_ENVELOPE_PARTS:
        return text, ""
    return "/".join(parts[2:]), parts[1]


def _command_matches(expected: str, actual: str) -> bool:
    """Report whether a sent command satisfies a corpus-recorded one. [design].

    The entry records the *logical* command and writes the per-run hash as the
    ``{hash}`` placeholder (an entry never carries a credential, docs/corpus.md),
    so that argument matches any hash and every other one must match exactly:
    a near miss — right control, wrong action — stays red.  The login command
    additionally carries the *client's* own uuid and app name, which a replay by
    another client cannot pin, so those two arguments are not compared.
    """
    if expected == actual:
        return True
    expected_word, expected_args = _split_route(expected)
    actual_word, actual_args = _split_route(actual)
    if expected_word != actual_word or len(expected_args) != len(actual_args):
        return False
    client_owned = expected_word in _CLIENT_OWNED_ARGS
    for index, (wanted, got) in enumerate(zip(expected_args, actual_args, strict=True)):
        if wanted in (_HASH_PLACEHOLDER, got):
            continue
        if client_owned and index in _LOGIN_CLIENT_ARGS:
            continue
        return False
    return True


def _lower_code_value(payload: Mapping[str, Any]) -> str:
    """Render an auth-challenge ``value`` object (lowercase ``code`` dialect). [O]]."""
    return json.dumps(dict(payload), separators=(",", ":"))


def _token_value(*, token: str, valid_until: datetime | None = None, rights: int = _DEFAULT_PERMISSION) -> str:
    """Render the ``getjwt``/``refreshjwt`` value object. [D p. 30]]."""
    value = {
        "token": token,
        "key": "",
        "validUntil": 0 if valid_until is None else loxone_time_to_2009_epoch(valid_until),
        "tokenRights": rights,
        "unsecurePass": False,
    }
    return json.dumps(value, separators=(",", ":"))


def _login_hash(account: UserAccount, user: str, challenge: _Challenge) -> str:
    """``HMAC(key, "{user}:{UPPER(hashAlg(pw:salt))}")`` — the ``getjwt`` hash. [D p. 29].

    The hash is taken over the **raw** user name; only the command path is
    percent-encoded [R API-12], which is why the caller unquotes the argument
    before handing it here.
    """
    password_hash = user_password_hash(challenge.hash_alg, account.password, challenge.salt.hex)
    return hmac_hex(challenge.hash_alg, challenge.key, f"{user}:{password_hash}")


def _echo_value(rule: EchoRule, action: str, argument: str, current: float | str) -> float | str:
    if rule.value is not None:
        return rule.value
    if action in {"on", "true"}:
        return 1.0
    if action in {"off", "false"}:
        return 0.0
    if argument and _is_number(argument):
        return float(argument)
    if _is_number(action):
        return float(action)
    return current


def _is_number(text: str) -> bool:
    return text.replace(".", "", 1).replace("-", "", 1).isdigit()


def _is_json(text: str) -> bool:
    """Report whether a reply value is a JSON document (and so goes out parsed). [O]]."""
    return text.startswith(("{", "[", '"')) and _parses(text)


def _parses(text: str) -> bool:
    try:
        json.loads(text)
    except ValueError:
        return False
    return True


def _arg(args: tuple[str, ...], index: int) -> str:
    """Return the ``index``-th command argument, or ``""``. [design]."""
    return args[index] if len(args) > index else ""


def _int_or(raw: str | None, default: int) -> int:
    try:
        return int(raw) if raw is not None else default
    except ValueError:
        return default


def _next_stamp(current: str) -> str:
    """Return a ``lastModified`` one day later than ``current`` (ISO string). [design]]."""
    try:
        moment = datetime.fromisoformat(current)
    except ValueError:
        return datetime.now(UTC).isoformat(timespec="seconds")
    return (moment + timedelta(days=1)).isoformat(timespec="seconds")


def _states_from_structure(structure: Mapping[str, Any]) -> dict[str, float | str]:
    """Zero every state the structure names; text states start empty. [design]."""
    states: dict[str, float | str] = {}
    for control in structure.get("controls", {}).values():
        if not isinstance(control, dict):
            continue
        states_blob = control.get("states", {})
        if not isinstance(states_blob, dict):
            continue
        for name, uuid in states_blob.items():
            if isinstance(uuid, str):
                states[uuid] = "" if name.startswith("text") else 0.0
    return states


class FakeMiniserverFactory:
    """Starts fake Miniservers and stops every one of them again.

    The pytest fixture :func:`aioloxone.testing.pytest_plugin.fake_miniserver_factory`
    hands out one of these per test, so a test that needs a second device (or a
    corpus entry) never has to remember to shut it down.  Usable without pytest
    too: ``factory = FakeMiniserverFactory()`` and ``await factory.aclose()``.
    """

    def __init__(self) -> None:
        self._created: list[FakeMiniserver] = []

    async def create(
        self,
        config: FakeMiniserverConfig | None = None,
        *,
        corpus: str | Path | None = None,
    ) -> FakeMiniserver:
        """Start and return one fake on its own ephemeral loopback port.

        Pass either a :class:`FakeMiniserverConfig` or the path of a corpus
        entry directory — never both, because the corpus already carries the
        structure and states and a silently ignored config would be a trap.
        """
        if config is not None and corpus is not None:
            msg = "create() takes a config or a corpus path, not both"
            raise TypeError(msg)
        fake = FakeMiniserver.from_corpus(corpus) if corpus is not None else FakeMiniserver(config)
        await fake.start()
        self._created.append(fake)
        return fake

    async def stop(self, fake: FakeMiniserver) -> None:
        """Stop one fake early (a reconnect test drops a specific device)."""
        if fake in self._created:
            self._created.remove(fake)
        await fake.stop()

    async def aclose(self) -> None:
        """Stop everything still running."""
        for fake in list(self._created):
            await fake.stop()
        self._created.clear()


@contextlib.asynccontextmanager
async def run_fake_miniserver(
    config: FakeMiniserverConfig | None = None, *, host: str = "127.0.0.1", port: int = 0
) -> AsyncIterator[FakeMiniserver]:
    """Serve a fake on an ephemeral loopback port for the duration of the block.

    The outside-pytest entry point (the fixtures live in
    :mod:`aioloxone.testing.pytest_plugin`).  Everything the fake opened is
    closed on exit, including client-side faults that left a socket half-open.
    """
    fake = FakeMiniserver(config)
    await fake.start(host=host, port=port)
    try:
        yield fake
    finally:
        await fake.stop()
