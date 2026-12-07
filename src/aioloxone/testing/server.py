"""The fake Miniserver: a real aiohttp HTTP + ``/ws/rfc6455`` device on loopback.

Specification: ``docs/spec/testing.md`` (§1-§6). A test gets a *device*, not a
patched object: the fake speaks real HTTP and a real websocket through the
same aiohttp machinery a client uses, performs the RSA key exchange, the token
machine, encrypted and secured commands and the binary framing, injects faults
and replays a corpus entry. Every rule below names the spec row it honours;
the §2 table of ``testing.md`` is the source and this docstring is its one
second home (§10, "the §2 table lives in the kit's code docstrings").

What the device does (testing §2):

* **HTTP is GET-only**; any other method answers ``501`` and is still recorded
  (transport §3.6 row 12) [O R4 §2.1].
* **Unknown route** — a path outside the ``jdev/sys``, ``jdev/sps`` and
  ``jdev/cfg`` areas the fake models, over HTTP or the websocket — answers an
  HTML page carrying ``<errorcode>404</errorcode>`` and no ``LL`` (protocol
  §6.5) [O].
* **LL algebra**: an unknown command word inside a modelled area, an unknown
  control or an unknown action answers ``Code 200`` with value ``"0"`` —
  indistinguishable from a real zero (protocol preamble) [O].
* **Reply dialects**: ``getkey2``/``getvisusalt`` answer the lower-case
  ``code`` + object dialect; ordinary commands the ``Code``-string dialect;
  token commands answer an object value in the ``Code`` spelling, and
  ``authwithtoken`` the ``LL`` envelope with an object value by default — the
  bare JSON string is the ``auth_with_token_bare`` knob (protocol §6, §6.4;
  auth §4.5) [X + I → LC-F.6-1].
* **Challenges never reject a user name** (auth §3.4): a configured user gets
  a stable salt and its own ``hashAlg``; an unknown or mis-cased one a fresh
  salt per call and ``SHA256`` [O].
* **A plain ``getjwt`` is refused ``400``** (auth §1.1) [D v16 p. 30].
* ``jdev/sys/getPublicKey`` (HTTP, unauthenticated) answers the RSA public key
  in SPKI form between ``CERTIFICATE`` markers on one line (auth §2.3);
  ``jdev/sys/getcertificate`` answers a certificate **chain** (transport
  §3.1) [D v16 p. 30 + P].
* **Key exchange**: the session ``"{key}:{iv}"`` is RSA-decrypted (PKCS#1
  v1.5) and held per socket, with no per-message IV; ``keyexchange_401``
  makes it answer ``401`` (auth §2, §4.10 ``keyexchange.401``).
* **A session key is one-time**: every token-hash command — ``authwithtoken``,
  ``refreshjwt``, ``getjwt``'s login hash, ``checktoken``, ``killtoken`` and the
  ``?autht=`` HTTP form — must be preceded by its own key request; a key
  already spent, or a hash that does not match the key minted for it, is
  refused ``401`` on that command. ``stale_key_401_after`` is the single flip
  (auth §4.4a, §3.3; transport §5.7) [P; LC-F.7-3, LC-F.7-1].
* **``?autht={hash}&user={user}``** is accepted for the **file family only**
  (transport §5.7); the structure file is served on the authenticated
  websocket and nowhere else, so an HTTP request for it is refused (transport
  §3.4) [D v16 p. 26, 31 + I → LC-F.12-5].
* **Encrypted commands**: ``jdev/sys/enc/`` and ``jdev/sys/fenc/`` are
  decrypted with the socket's session key; the ``salt/…`` and
  ``nextSalt/…`` envelopes are tracked; ``fenc`` encrypts the reply value
  (auth §5, §7.2, §7.6, §7.7) [D v16 p. 26-27].
* **Token machine**: ``getjwt``, ``authwithtoken``, ``refreshjwt``,
  ``killtoken``, and ``checktoken`` only on an authenticated socket (auth §1,
  §4, §4.4a, §4.7). ``ll_code_401`` answers ``401`` for the next ``count``
  token/password commands or for ``seconds``, counted from the moment the
  knob is set (re-armable, K2); ``unsecure_pass`` sets every token reply's
  ``unsecurePass`` (K3); ``revoke_token`` forgets a token (K4).
* ``getvisusalt`` → ``ios/{hash}/…``: one challenge per command, a wrong hash
  answers ``Code 500``; with no challenge outstanding ``ios`` answers ``Code
  500`` and ``checkuservisupwd`` ``Code 401`` (auth §6.1-§6.3) [D v16 p. 14 +
  I → LC-A.5-1 item 5].
* A **plain ``io`` write to a control marked ``isSecured``** is accepted and
  changes nothing (LC-A.5-1 item 6): the refusal ever under test is the
  client's (transport §5.1/§5.3).
* **Every message is preceded by its own exact 8-byte header** as a separate
  websocket message: identifier 0 before a text reply, the ``file_identifier``
  knob (0 or 1) before the structure file, and the exact zero-length header
  alone for an announced-empty table (protocol §1.1, §1.2, §3.1, §3.5) [D +
  I → LC-F.8-1, LC-A.5-2].
* **``enablebinstatusupdate``**: the acknowledgement, then the initial tables
  as header + body pairs, value then text by default; deltas afterwards as
  one-table pushes (``initial_tables``; ``ack_after_tables`` sends the ack
  after the first table's header+body pair, before the next table's header;
  ``announce_empty_tables``) [D v16 p. 22 + I → LC-A.5-2].
* A ``str`` state rides the text table (icon uuid, ceil-4 padding), a number
  the value table (protocol §5.1-§5.2) [D v16 p. 21].
* ``keepalive`` answers a header with identifier 6 and no body (protocol §8.1).
* **Out of service**: header identifier 5, no body, then close (§2.2).
* **Close codes** 4003 (blocked) close right after the handshake; 4004-4008
  close at the moment the armed fault says (auth §8.1, transport §7.4).
* **Authentication deadline**: an unauthenticated socket is answered ``420``
  and closed after ``auth_deadline`` seconds (auth §1.2) [D v16 p. 9; the
  number → LC-A.5-1].
* The structure file carries ``lastModified`` and ``jdev/sps/LoxAPPversion3``
  answers it; both requests ride the **authenticated** websocket, and an
  unauthenticated one is refused ``400`` (transport §3.4). ``structure_text``
  answers the authenticated file request with exactly that text instead (K5).
* ``jdev/cfg/apiKey`` answers transport §2.7's shape: an LL string value of
  single-quoted pseudo-JSON with ``snr``, ``version``, ``key``, ``local``,
  ``isInTrust`` and ``httpsStatus`` only when the ``https_status`` knob says so.
* The **secured-details** route answers only on the encrypted path (auth §6.6).

The **authentication gate** of testing §3 rides :class:`AuthMode`:
:attr:`AuthMode.BASIC` (the default) enforces the authentication the real
device needs — no protected websocket command answers an unauthenticated
socket, and a protected HTTP route needs the HTTP basic credentials of a
configured user — while :attr:`AuthMode.NONE` switches the gate off for
hand-written kit tests only.

Nothing here contacts anything but ``127.0.0.1`` (testing §1.2), and every
salt, key pair, token and key the fake mints comes from the config's ``seed``
(§1.4).
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import inspect
import json
import math
import random
import threading
import time
from collections import deque
from collections.abc import Awaitable, Callable
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final, Self, cast
from urllib.parse import unquote

from aiohttp import WSMsgType, web
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.x509.oid import NameOID

from aioloxone.protocol.crypto import HashAlg, Salt, SessionKey, hmac_hex, user_password_hash
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.tables import StateEntry, TextEntry
from aioloxone.protocol.timebase import loxone_time_to_2009_epoch

from .corpus import HASH_PLACEHOLDER, Corpus, load_corpus
from .encoding import encode_header, encode_text_table, encode_value_table, encode_weather_table
from .structures import DEFAULT_ICON_UUID, DEFAULT_LAST_MODIFIED, default_states, default_structure

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping
    from pathlib import Path

    from aioloxone.protocol.tables import WeatherTableEntry


__all__ = [
    "AuthMode",
    "EchoRule",
    "FakeMiniserver",
    "FakeMiniserverConfig",
    "FakeMiniserverFactory",
    "Fault",
    "LlCode401",
    "SentCommand",
    "UserAccount",
    "run_fake_miniserver",
]

#: Any JSON value (testing §5.4).
type JSONValue = str | int | float | bool | list[JSONValue] | dict[str, JSONValue]
#: What a route handler returns: the ``Code 200`` value in its JSON type, or
#: ``None`` to pass the command on to the core answer (testing §5.4, GAP-14).
CommandReply = JSONValue | None
#: ``handler(command, args, fake)``: the command text without the matched
#: prefix's leading slash, the path segments after the prefix, and the fake.
CommandHandler = Callable[[str, tuple[str, ...], Any], CommandReply | Awaitable[CommandReply]]

# Synthetic credentials (AGENTS.md rule 2): invented, never a real value.
FAKE_USER: Final[str] = "loxone"  # the generic default name; no real account
FAKE_PASSWORD: Final[str] = "fake-password"  # noqa: S105 - synthetic fixture credential
FAKE_VISU_CODE: Final[str] = "0000"
FAKE_API_KEY: Final[str] = "00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff"
#: The fake's two routes, named so the upgrade path is spelled in one place.
_WEBSOCKET_PATH: Final[str] = "/ws/rfc6455"
_CATCH_ALL_PATH: Final[str] = "/{tail:.*}"

FAKE_SERIAL: Final[str] = "001122334455"
FAKE_MAC_ADDRESS: Final[str] = "00:11:22:33:44:55"

#: The token rights number the fake claims for every token it issues (auth
#: §4.1: a documented bitmap, v16 p. 16-17). A claim the fake makes about
#: itself, carried undecoded by the client.
_TOKEN_RIGHTS: Final[int] = 4
#: The permission the client requests; any other value is accepted too.
_RSA_BITS: Final[int] = 1024
_RSA_EXPONENT: Final[int] = 65537
_KEY_HEX_CHARS: Final[int] = 40
_SALT_HEX_CHARS: Final[int] = 32
_DEFAULT_TOKEN_TTL: Final = timedelta(days=7)
#: Transport §6.5's bound (the client's own 5 MiB constant); OVERSIZED_FRAME
#: sends one message frame larger than it.
_FRAME_BOUND: Final[int] = 5 * 1024 * 1024
_HEADER_ONLY_FAULT_BODY: Final[int] = 24
_CLOSE_ABNORMAL: Final[int] = 1006
_HTML_404: Final[str] = "<html><head><title>error</title></head><body><errorcode>404</errorcode></body></html>"
_SYS_INFO_XML: Final[str] = (
    '﻿<?xml version="1.0" encoding="utf-8"?>'
    '<MiniserverInfo Version="{version}" ContentVersion="1" Boot="0" Load="0" IP="127.0.0.1" Name="{name}">'
    '<WatchdogWarnings n="0"/><AuthErrors n="0"/></MiniserverInfo>'
)
#: The areas the fake models; a ``jdev`` path outside them is an unknown route.
_AREAS: Final = frozenset({"sys", "sps", "cfg"})
#: Words a socket may send before it authenticates (auth §1.2): the key
#: exchange, the key requests and the token/password acquisition commands.
_PRE_AUTH_WORDS: Final = frozenset(
    {"keyexchange", "getkey", "getkey2", "getjwt", "gettoken", "authwithtoken", "keepalive"}
)
#: Token-hash and password commands: the set ``ll_code_401`` and the LL code
#: faults answer (testing §3, §4.2).
_TOKEN_WORDS: Final = frozenset({"getjwt", "gettoken", "authwithtoken", "refreshjwt", "checktoken"})
#: The pre-JWT commands below the 10.2 floor (auth §4.9): refused, never served.
_LEGACY_WORDS: Final = frozenset({"gettoken", "refreshtoken"})


class AuthMode(StrEnum):
    """The kit's authentication gate (testing §3, "authentication gate").

    ``BASIC`` (default): the fake enforces the authentication the real device
    needs — a protected websocket command needs an authenticated socket and a
    protected HTTP route needs HTTP basic credentials of a configured user.
    ``NONE``: the gate is off; for hand-written kit tests only, never a
    conformance scenario's default.
    """

    NONE = "none"
    BASIC = "basic"


class Fault(StrEnum):
    """Every fault the fake can inject — the enumeration of testing §4.

    One call style (§4.1): ``fake.inject(Fault.CLOSE_CODE, code=4999)`` arms a
    fault, ``fake.clear_faults()`` disarms every one. The row each fault must
    end in on the client side lives only in ``docs/spec/testing.md`` §4.2.

    When a fault fires is §4.1a's, exactly:

    * socket faults (every ``CLOSE_*``, ``CLOSE_CODE``, ``DROP_TCP``,
      ``OVERSIZED_FRAME``, ``OUT_OF_SERVICE``, ``ESTIMATED_HEADER``,
      ``GARBAGE_HEADER``, ``TRUNCATED_BODY``) without ``route=`` act on every
      open socket at the moment of ``inject``; with no socket open, on the
      next ``count`` (default 1) sockets right after the handshake;
    * ``LL_CODE_*`` without ``route=`` answer the next token or password
      command (``getjwt``, ``gettoken``, ``authwithtoken``, ``refreshjwt``,
      ``checktoken``) with ``Code <n>``, before the ``ll_code_401`` knob;
    * ``route=`` (``LL_CODE_*`` and socket faults) fires on the first command
      whose decrypted text starts with it — a socket fault on the websocket the
      command came on, an ``LL_CODE_*`` fault over HTTP too;
    * ``HTTP_STATUS`` answers the next HTTP request whose path starts with
      ``path=`` (any path without it), the ``/ws/rfc6455`` upgrade included;
    * ``STALL``, ``NO_REPLIES``, ``REPLY_DELAY`` and ``AUTH_TIMEOUT`` hold until
      cleared; ``REFUSE_CONNECTIONS`` counts down connection attempts;
      ``CHANGE_LAST_MODIFIED`` moves the version token at once.

    Arming an armed fault replaces it; counts never add up. A fault answers
    before any ``add_handler`` handler, and its command is still recorded.
    """

    CLOSE_4003 = "close_4003"
    """Close 4003: the user is blocked after too many failed logins; fatal, never retried [D auth.md §8.1]."""
    CLOSE_4004 = "close_4004"
    """Close 4004: some user was changed [D auth.md §8.1]."""
    CLOSE_4005 = "close_4005"
    """Close 4005: the connected user was changed [D auth.md §8.1]."""
    CLOSE_4006 = "close_4006"
    """Close 4006: the user was disabled (fatal, no retry)."""
    CLOSE_4007 = "close_4007"
    """Close 4007: a firmware update is running [D auth.md §8.1]."""
    CLOSE_4008 = "close_4008"
    """Close 4008: no event slot is free for this session [D auth.md §8.1]."""
    CLOSE_1011 = "close_1011"
    """Close 1011: an internal server error ended the socket."""
    CLOSE_1000 = "close_1000"
    """Close 1000: an ordinary server-side close."""
    CLOSE_CODE = "close_code"
    """Close with the ``code=`` parameter the caller passed."""
    STALL = "stall"
    """Accept the socket but never answer while armed."""
    DROP_TCP = "drop_tcp"
    """Cut the TCP connection without a close frame."""
    REFUSE_CONNECTIONS = "refuse_connections"
    """Refuse the next ``count`` connection attempts outright."""
    NO_REPLIES = "no_replies"
    """Accept requests and answer none of them.

    The websocket stays silent; pushes and HTTP keep flowing [P testing.md §4.2].
    """
    REPLY_DELAY = "reply_delay"
    """Delay each websocket answer by the ``seconds`` parameter: late, but correct [P testing.md §4.2]."""
    AUTH_TIMEOUT = "auth_timeout"
    """At the auth deadline answer ``420`` and close the socket, authenticated or not [P testing.md §4.2]."""
    LL_CODE_503 = "ll_code_503"
    """Answer ``LL Code 503`` to the next token or password command.

    Or to the ``route=`` command. Without ``route=`` it never answers ``getkey2``
    or the key exchange [P testing.md §4.2, §4.1a].
    """
    LL_CODE_901 = "ll_code_901"
    """Answer ``LL Code 901`` (connection limit) to the next token or password command.

    Or to the ``route=`` command. Without ``route=`` it never answers ``getkey2``
    or the key exchange [P testing.md §4.2, §4.1a].
    """
    LL_CODE_477 = "ll_code_477"
    """Answer ``LL Code 477`` (invalid token) to the next token or password command.

    Or to the ``route=`` command. Without ``route=`` it never answers ``getkey2``
    or the key exchange [P testing.md §4.2, §4.1a].
    """
    OUT_OF_SERVICE = "out_of_service"
    """Push the identifier-5 out-of-service event."""
    ESTIMATED_HEADER = "estimated_header"
    """Push a header whose size is estimated and never replace it [P testing.md §4.2]."""
    GARBAGE_HEADER = "garbage_header"
    """Push bytes that decode to no header at all [P testing.md §4.2]."""
    TRUNCATED_BODY = "truncated_body"
    """Announce a body longer than the frame carries."""
    CHANGE_LAST_MODIFIED = "change_last_modified"
    """Move the structure version token at once."""
    OVERSIZED_FRAME = "oversized_frame"
    """Push a websocket frame over the client's read bound [P testing.md §4.2]."""
    LL_CODE_423 = "ll_code_423"
    """Answer ``LL Code 423`` (requesting user disabled) to the next token or password command.

    Or to the ``route=`` command. Without ``route=`` it never answers ``getkey2``
    or the key exchange [P testing.md §4.2, §4.1a].
    """
    HTTP_STATUS = "http_status"
    """Answer the next HTTP request with the ``code=`` status."""


_CLOSE_CODES: Final[dict[Fault, int]] = {
    Fault.CLOSE_4003: 4003,
    Fault.CLOSE_4004: 4004,
    Fault.CLOSE_4005: 4005,
    Fault.CLOSE_4006: 4006,
    Fault.CLOSE_4007: 4007,
    Fault.CLOSE_4008: 4008,
    Fault.CLOSE_1000: 1000,
    Fault.CLOSE_1011: 1011,
}
_SOCKET_FAULTS: Final = frozenset(_CLOSE_CODES) | {
    Fault.CLOSE_CODE,
    Fault.DROP_TCP,
    Fault.OVERSIZED_FRAME,
    Fault.OUT_OF_SERVICE,
    Fault.ESTIMATED_HEADER,
    Fault.GARBAGE_HEADER,
    Fault.TRUNCATED_BODY,
}
_LL_CODE_FAULTS: Final[dict[Fault, int]] = {
    Fault.LL_CODE_423: 423,
    Fault.LL_CODE_477: 477,
    Fault.LL_CODE_503: 503,
    Fault.LL_CODE_901: 901,
}
_REQUIRED_PARAMS: Final[dict[Fault, str]] = {
    Fault.CLOSE_CODE: "code",
    Fault.HTTP_STATUS: "code",
    Fault.REPLY_DELAY: "seconds",
}


def _now() -> datetime:
    """Return the wall-clock instant, aware UTC (the default ``clock``)."""
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True, kw_only=True)
class SentCommand:
    """One command the fake accepted (testing §5.1).

    ``command`` is the **decrypted** command text (no query string: an
    ``?autht=`` credential is never kept); ``route`` its route — the first
    three segments of a ``jdev/…`` path, the first segment of any other path
    (``data`` for ``data/LoxAPP3.json``) — and ``args`` the segments after it.
    ``encrypted`` says it arrived through ``enc``/``fenc``, ``secured`` that it
    was an ``ios``/``checkuservisupwd`` command, ``authenticated`` that the
    socket (or HTTP request) was authenticated when it arrived.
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
    received_at: datetime = field(default_factory=_now)


@dataclass(frozen=True, slots=True, kw_only=True)
class UserAccount:
    """A user the fake knows: its password and the ``hashAlg`` its challenge speaks (auth §3.1a, §3.4)."""

    password: str = field(repr=False)
    hash_alg: HashAlg = HashAlg.SHA256


@dataclass(frozen=True, slots=True, kw_only=True)
class EchoRule:
    """A write that moves a state (testing §5.2).

    An ``io`` (or released ``ios``) write to ``action_uuid`` with ``action``
    (``None`` matches any action) sets ``state_uuid`` to ``value`` and pushes
    it. ``value=None`` takes the action's own number (``…/50`` → ``50.0``); a
    rule with ``value=None`` never fires for an action that is not a number.
    """

    action_uuid: str
    action: str | None
    state_uuid: str
    value: float | str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class LlCode401:
    """The ``ll_code_401`` knob (testing §3): the booting-Miniserver stretch.

    ``count``: refuse the first ``count`` token/password commands the fake
    receives with ``401``. ``seconds``: refuse every such command arriving
    within ``seconds`` of its socket opening. Either or both may be set.
    """

    count: int = 0
    seconds: float = 0.0


@dataclass(slots=True)
class FakeMiniserverConfig:
    """Everything a test can steer before the fake starts (testing §3).

    Each knob that deviates from firmware on purpose is documented in
    ``docs/spec/testing.md`` §3, together with the live check that would settle
    it; the fields below carry their default and the pin of §9.3.

    A config carries **either** a ``corpus`` **or** a ``structure``/``states``
    pair, never both (§6.1): a silently ignored config beside a corpus is a
    trap, so the combination raises :class:`ValueError`.
    """

    structure: dict[str, Any] | None = None
    states: dict[str, float | str] | None = None
    users: dict[str, UserAccount] | None = None
    visu_code: str = FAKE_VISU_CODE
    auth_mode: AuthMode = AuthMode.BASIC
    username: str = FAKE_USER
    credential: str = FAKE_PASSWORD
    #: Carried for the interface; no spec row names a route that answers it.
    api_version: str = "17.0.0.0"
    #: The ``version`` of ``jdev/cfg/apiKey`` (transport §2.7).
    firmware_version: str = "17.0.0.0"
    serial: str = FAKE_SERIAL
    device_name: str = "Synthetic Miniserver"
    #: Carried for the interface; no spec row names a route that answers it.
    mac_address: str = FAKE_MAC_ADDRESS
    api_key: str = FAKE_API_KEY
    #: Tokens the fake accepts from the start (the persisted-token restart path, §5.5).
    tokens: tuple[str, ...] = ()
    token_ttl: timedelta | None = None
    max_token_ttl: timedelta = _DEFAULT_TOKEN_TTL
    auth_with_token_bare: bool = False
    initial_tables: tuple[MessageType, ...] = (MessageType.VALUE_TABLE, MessageType.TEXT_TABLE)
    auth_deadline: float = 5.0
    enforce_salt_registration: bool = False
    require_visu_challenge: bool = True
    seed: int | None = None
    corpus: Corpus | None = None
    announce_empty_tables: bool = False
    ack_after_tables: bool = False
    file_identifier: int = 1
    stale_key_401_after: int = 0
    keyexchange_401: bool = False
    ll_code_401: LlCode401 | None = None
    https_status: int | None = None
    #: Encrypt an ``fenc`` reply as one cipher, envelope included, as a real
    #: Miniserver does (observed 2026-11-11, LC-R.2a-1); ``False`` encrypts only
    #: the value.
    fenc_whole_reply: bool = False
    #: The ``unsecurePass`` flag every token reply carries (testing §3, K3).
    unsecure_pass: bool = False
    #: A raw text answer to the authenticated structure request instead of the
    #: serialised structure (testing §3, K5); ``None`` serves the structure.
    structure_text: str | None = None
    #: The raw ``/jdev/sys/info`` answer (transport §5.7); ``None`` serves a fixed
    #: synthetic XML tree. A test sets it to exercise the diagnostics read.
    sys_info_text: str | None = None
    #: Device files the ``?autht=`` token form serves (transport §5.7), keyed by
    #: the lower-cased path; the value is the ``(body, content_type)`` served.
    files: Mapping[str, tuple[bytes, str]] = field(default_factory=dict)
    #: The fake's clock (``validUntil``, ``received_at``, certificates); ``None``
    #: is the wall clock. Inject a fixed one for byte-identical runs (§1.4).
    clock: Callable[[], datetime] | None = None

    def __post_init__(self) -> None:
        """Refuse a corpus beside a structure or states (§6.1) and a bad identifier."""
        if self.corpus is not None and (self.structure is not None or self.states is not None):
            message = "a fake is built from a corpus or from a structure, never both (testing §6.1)"
            raise ValueError(message)
        if self.file_identifier not in (0, 1):
            message = "file_identifier is 0 or 1 (testing §3)"
            raise ValueError(message)

    def resolved_structure(self) -> dict[str, Any]:
        """Return the structure the fake serves: the corpus's, the config's, or the default house.

        ``msInfo.serialNr`` and ``msName`` follow ``serial`` and
        ``device_name`` when the document has an ``msInfo`` section.
        """
        if self.corpus is not None and self.corpus.structure is not None:
            document = json.loads(json.dumps(self.corpus.structure))
        elif self.structure is not None:
            document = json.loads(json.dumps(self.structure))
        else:
            document = default_structure()
        info = document.get("msInfo")
        if isinstance(info, dict):
            info["serialNr"] = self.serial
            info["msName"] = self.device_name
        return document  # type: ignore[no-any-return]

    def resolved_states(self) -> dict[str, float | str]:
        """Return the initial state store: the config's, empty beside a corpus, else the default house's."""
        if self.states is not None:
            return dict(self.states)
        if self.corpus is not None:
            return {}
        return default_states()

    def resolved_users(self) -> dict[str, UserAccount]:
        """Return the users: ``users`` when given, else ``username`` with ``credential`` and SHA256 (§3)."""
        if self.users is not None:
            return dict(self.users)
        return {self.username: UserAccount(password=self.credential)}


@dataclass(slots=True)
class _Challenge:
    key: str
    salt: Salt
    hash_alg: HashAlg
    user: str = ""


@dataclass(slots=True)
class _Connection:
    ws: web.WebSocketResponse[bool] | _NullWebSocket
    request: web.Request
    session: SessionKey | None = None
    user: str | None = None
    token: str | None = None
    token_valid_until: datetime | None = None
    authenticated: bool = False
    status_enabled: bool = False
    pending_tables: bool = False
    challenge: _Challenge | None = None
    visu_challenges: deque[_Challenge] = field(default_factory=deque)
    known_salts: set[str] = field(default_factory=set)
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    deadline: asyncio.TimerHandle | None = None
    closed: bool = False
    writes: list[bytes | str] = field(default_factory=list)
    key: str | None = None
    key_uses: int = 0
    current_salt: str | None = None
    opened: float = 0.0
    last_visu: _Challenge | None = None


@dataclass(slots=True, kw_only=True)
class _FaultState:
    kind: Fault
    remaining: int
    params: Mapping[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class _Token:
    user: str | None
    valid_until: datetime


class _NullWebSocket:
    """The websocket stand-in of an HTTP-carried command: it collects the reply text."""

    def __init__(self) -> None:
        self.closed = False
        self.texts: list[str] = []

    async def send_bytes(self, data: bytes) -> None:
        """Drop a header: HTTP carries the body alone."""

    async def send_str(self, data: str) -> None:
        """Keep the reply body."""
        self.texts.append(data)

    async def close(self, *, code: int = 1000, drain: bool = False) -> bool:
        """Close nothing: an HTTP exchange ends with its response."""
        del code, drain
        self.closed = True
        return True


class _SeededStream:
    """Every value the fake mints, from one injectable seed (testing §1.4).

    With a seed the stream is :class:`random.Random` — reproducible, which is
    the point; without one it is :class:`random.SystemRandom`. Either way the
    values are synthetic test material, never a real credential.
    """

    def __init__(self, seed: int | None) -> None:
        self.seed = seed
        self.label = "unseeded" if seed is None else f"seed-{seed}"
        # S311: the kit needs reproducible synthetic values, not secrets.
        self._rng: random.Random = random.SystemRandom() if seed is None else random.Random(seed)  # noqa: S311
        self.salts_issued: set[str] = set()

    def hex(self, chars: int) -> str:
        """Return ``chars`` lower-case hex digits."""
        return self._rng.randbytes((chars + 1) // 2).hex()[:chars]

    def bits(self, count: int) -> int:
        """Return a ``count``-bit random integer."""
        return self._rng.getrandbits(count)

    def salt(self) -> str:
        """Return a fresh challenge salt, remembered as issued."""
        value = self.hex(_SALT_HEX_CHARS)
        self.salts_issued.add(value)
        return value

    def token(self, *, user: str, permission: int, client_uuid: str) -> str:
        """Return a synthetic JWT-shaped token (three base64url parts) for ``user``."""
        head = _b64url({"alg": "HS256", "typ": "JWT"})
        body = _b64url({"user": user, "permission": permission, "client": client_uuid, "nonce": self.hex(16)})
        return f"{head}.{body}.{self.hex(43)}"


def _b64url(document: Mapping[str, Any]) -> str:
    """Return the unpadded base64url of a compact JSON document."""
    raw = json.dumps(document, separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


_SMALL_PRIMES: Final = (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97)
_MILLER_RABIN_ROUNDS: Final[int] = 24


def _is_probable_prime(candidate: int, stream: _SeededStream) -> bool:
    """Miller-Rabin over ``stream``-drawn bases (enough for a throw-away test key)."""
    if any(candidate % prime == 0 for prime in _SMALL_PRIMES):
        return False
    odd = candidate - 1
    shift = 0
    while odd % 2 == 0:
        odd //= 2
        shift += 1
    for _ in range(_MILLER_RABIN_ROUNDS):
        witness = pow(2 + stream.bits(candidate.bit_length() - 2) % (candidate - 3), odd, candidate)
        if witness in (1, candidate - 1):
            continue
        for _ in range(shift - 1):
            witness = pow(witness, 2, candidate)
            if witness == candidate - 1:
                break
        else:
            return False
    return True


def _prime(bits: int, stream: _SeededStream) -> int:
    """Return a ``bits``-bit prime whose top two bits are set and that suits exponent 65537."""
    while True:
        candidate = stream.bits(bits) | (3 << (bits - 2)) | 1
        if candidate % _RSA_EXPONENT != 1 and _is_probable_prime(candidate, stream):
            return candidate


def _await_mint(minted: Future[rsa.RSAPrivateKey]) -> Awaitable[rsa.RSAPrivateKey]:
    """Bridge a mint future onto the loop; a cancelled caller never cancels the mint."""
    return asyncio.shield(asyncio.wrap_future(minted))


class _ColdMint:
    """One seed's cold RSA mint, shared by every fake in the process.

    ``key`` holds the pair once minted; ``pending`` is the future every
    caller of the seed awaits or blocks on while a mint is in flight. The
    claim that created the pending future owns the mint and spawns its
    dedicated thread — never an executor worker, so a synchronous getter
    parked on the default executor cannot starve the mint it waits for —
    and the thread always completes the future it was spawned for, so a
    cancelled attempt cancels only its own wait and a retry shares the one
    signal that completes exactly when the pair is ready.
    """

    __slots__ = ("key", "lock", "pending")

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.key: rsa.RSAPrivateKey | None = None
        self.pending: Future[rsa.RSAPrivateKey] | None = None

    def claim(self, seed: int) -> Future[rsa.RSAPrivateKey]:
        """Return the seed's mint future, spawning the mint thread on the first claim."""
        with self.lock:
            if self.pending is None:
                if self.key is not None:
                    minted: Future[rsa.RSAPrivateKey] = Future()
                    minted.set_result(self.key)
                    return minted
                self.pending = minted = Future()
                owner = True
            else:
                minted = self.pending
                owner = False
        if owner:
            threading.Thread(
                target=_mint_seed_pair, args=(self, seed, minted), name=f"aioloxone-fake-mint-{seed}", daemon=True
            ).start()
        return minted


#: One cell per seed seen by this process. A test session uses a handful of
#: seeds; a cell keeps its pair for the process's lifetime, so every fake
#: of that seed reads the same object.
_SEED_MINTS: Final[dict[int, _ColdMint]] = {}
_SEED_MINTS_GUARD: Final = threading.Lock()


def _seed_mint(seed: int) -> _ColdMint:
    """Return the seed's shared mint cell, creating it on first use."""
    with _SEED_MINTS_GUARD:
        mint = _SEED_MINTS.get(seed)
        if mint is None:
            mint = _ColdMint()
            _SEED_MINTS[seed] = mint
        return mint


def _mint_seed_pair(mint: _ColdMint, seed: int, minted: Future[rsa.RSAPrivateKey]) -> None:
    """Build the seed's pair on the mint's own thread and complete ``minted``."""
    try:
        key = _build_rsa_key(_SeededStream(seed))
    except BaseException as error:  # noqa: BLE001 - the mint thread must complete the pending signal on any failure
        # pragma: no cover - a seeded mint is deterministic
        with mint.lock:
            if mint.pending is minted:
                mint.pending = None
        minted.set_exception(error)
        return
    with mint.lock:
        if mint.key is None:
            mint.key = key
        if mint.pending is minted:
            mint.pending = None
    minted.set_result(mint.key)


def _seeded_key(seed: int) -> rsa.RSAPrivateKey:
    """Return the pair minted for ``seed`` — one cold mint, shared across fakes.

    The mint's lock and cache live at module level (testing §1.4; L.7d
    review item 2), so however starts and key reads of same-seeded fakes
    overlap, one mint builds the pair and every caller ends with the same
    object. A synchronous caller whose seed's mint is claimed by a start-up
    blocks here while the pair is prepared: the shipped async paths never
    read the key before startup has prepared it, so in practice only
    synchronous kit waits, rather than minting a second pair on its own
    thread. A start that ends without its worker running (cancelled before
    the executor picked the mint up) withdraws its claim, so the next
    reader mints instead of waiting forever.
    """
    minted: Future[rsa.RSAPrivateKey]
    mint = _seed_mint(seed)
    with mint.lock:
        if mint.pending is None:
            if mint.key is not None:
                return mint.key
            mint.pending = minted = Future()
            owner = True
        else:
            minted = mint.pending
            owner = False
    if owner:
        _mint_seed_pair(mint, seed, minted)  # the documented fallback: mints on the calling thread
    return minted.result()


def _rsa_key(stream: _SeededStream) -> rsa.RSAPrivateKey:
    """Return the fake's RSA key pair, drawn from the seeded stream (testing §1.4).

    1024 bits, the size observed on a device (auth §2.3). The primes come
    from the stream so one seed yields one pair, and so byte-identical
    frames; a seeded stream reads the seed's shared cell (:func:`_seeded_key`),
    one cold mint per seed across every fake in the process. An unseeded
    stream is not routed there: it mints a fresh pair every time, the whole
    point of no seed.
    """
    if stream.seed is None:
        return _build_rsa_key(stream)
    return _seeded_key(stream.seed)


def _build_rsa_key(stream: _SeededStream) -> rsa.RSAPrivateKey:
    """Mint one 1024-bit key pair from ``stream``'s draws (testing §1.4)."""
    half = _RSA_BITS // 2
    first = _prime(half, stream)
    second = _prime(half, stream)
    while second == first:  # pragma: no cover - a 512-bit collision does not happen
        second = _prime(half, stream)
    modulus = first * second
    private = pow(_RSA_EXPONENT, -1, (first - 1) * (second - 1))
    numbers = rsa.RSAPrivateNumbers(
        p=first,
        q=second,
        d=private,
        dmp1=rsa.rsa_crt_dmp1(private, first),
        dmq1=rsa.rsa_crt_dmq1(private, second),
        iqmp=rsa.rsa_crt_iqmp(first, second),
        public_numbers=rsa.RSAPublicNumbers(_RSA_EXPONENT, modulus),
    )
    return numbers.private_key()


def _echo(command: str) -> str:
    """Return the ``control`` echo of a command: ``jdev/…`` echoes as ``dev/…`` (protocol §6.8)."""
    return command[1:] if command[:5].lower() == "jdev/" else command


def _ll(control: str, value: Any, code: int, *, lower: bool = False) -> str:
    """Return an ``LL`` envelope: ``Code`` as a string, or the lower-case ``code`` integer (protocol §6.1, §6.2)."""
    envelope: dict[str, Any] = {"control": control, "value": value}
    if lower:
        envelope["code"] = code
    else:
        envelope["Code"] = str(code)
    return json.dumps({"LL": envelope}, separators=(",", ":"))


#: The switch words an echo rule without a value reads as numbers (testing §5.2).
_SWITCH_ACTIONS: Final[dict[str, float]] = {"on": 1.0, "off": 0.0}


def _action_number(action: str) -> float | None:
    """Return the number an action carries (``…/50`` → 50.0, ``on``/``off`` → 1/0), else ``None``."""
    known = _SWITCH_ACTIONS.get(action.lower())
    if known is not None:
        return known
    try:
        value = float(action)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _format_value(value: float | str) -> str:
    """Return a state value as reply text: a whole number without a fraction."""
    if isinstance(value, str):
        return value
    return str(int(value)) if value.is_integer() else repr(value)


def _split(command: str) -> tuple[str, tuple[str, ...]]:
    """Return ``(route, args)`` of a command path (see :class:`SentCommand`)."""
    segments = command.split("/")
    first = segments[0].lower()
    if first in ("jdev", "dev") and len(segments) >= 3:  # noqa: PLR2004 - area/word prefix
        if segments[2].lower() == "keyexchange":
            # The base64 argument may itself hold "/" (auth §2.4a): one argument.
            return "/".join(segments[:3]), ("/".join(segments[3:]),)
        return "/".join(segments[:3]), tuple(segments[3:])
    return segments[0], tuple(segments[1:])


class FakeMiniserver:
    """A running fake Miniserver on ``127.0.0.1`` (testing §1-§6).

    Start it with :meth:`start` (or :func:`run_fake_miniserver`), reach it at
    :attr:`url` / :attr:`ws_url`, steer it with :meth:`push`,
    :meth:`push_text`, :meth:`feed`, :meth:`echo`, :meth:`inject`, and read
    what it received from :attr:`sent`. :meth:`stop` is idempotent, cancels
    every task the fake started and frees the port (§1.4).
    """

    def __init__(self, config: FakeMiniserverConfig | None = None) -> None:
        """Build a fake from ``config`` (the synthetic default device when ``None``)."""
        self.config = FakeMiniserverConfig() if config is None else config
        self._clock: Callable[[], datetime] = self.config.clock or _now
        self._stream = _SeededStream(self.config.seed)
        self._key_pair: rsa.RSAPrivateKey | None = None  # minted by start(), off the loop (§1.4)
        self._structure = self.config.resolved_structure()
        self.states: dict[str, float | str] = self.config.resolved_states()
        self._users = self.config.resolved_users()
        self._last_modified = str(self._structure.get("lastModified", DEFAULT_LAST_MODIFIED))
        self._icons: dict[str, str] = {}
        self._echo_rules: list[EchoRule] = []
        self._key_lock = threading.Lock()  # one pair across start() and key reads (§1.4, L.7c)
        self._handlers: dict[str, CommandHandler] = {}
        self._faults: dict[Fault, _FaultState] = {}
        self._sent: list[SentCommand] = []
        self._open: list[_Connection] = []
        self._connection_count = 0
        self._tokens: dict[str, _Token] = {}
        self._issued: list[str] = []
        self._revoked: list[str] = []
        self._http_keys: dict[str, int] = {}
        self._files: dict[str, tuple[bytes, str]] = {
            path.strip("/").lower(): (body, content_type) for path, (body, content_type) in self.config.files.items()
        }
        self._sys_info_text: str | None = self.config.sys_info_text  # instance-level: never mutate shared config
        self._read_refusal: int | None = None  # instance-level too: the refusal knob of §5.7 reads
        self._user_salts: dict[str, Salt] = {}
        self._visu_salts: dict[str, Salt] = {}
        self._ll401_knob: LlCode401 | None = self.config.ll_code_401
        self._ll401_used = 0
        self._ll401_since = time.monotonic()
        self._tasks: set[asyncio.Task[None]] = set()
        self._handler_tasks: set[asyncio.Task[Any]] = set()
        self._runner: web.AppRunner | None = None
        self._port: int | None = None
        self._certificate: str | None = None
        for token in self.config.tokens:
            self.accept_token(token)

    # -- construction --------------------------------------------------------------------------

    @classmethod
    def from_corpus(cls, path: str | Path, **overrides: Any) -> Self:
        """Build a fake that replays the corpus entry at ``path`` (testing §6.1).

        ``overrides`` are further :class:`FakeMiniserverConfig` fields (a seed, a
        knob). ``structure`` or ``states`` beside the corpus is refused: the
        entry's own ``structure.json`` is what the fake serves.
        """
        return cls(FakeMiniserverConfig(corpus=load_corpus(path), **overrides))

    def _ensure_key_pair(self) -> rsa.RSAPrivateKey:
        """Return the fake's one key pair, minting it here if nothing has yet (testing §1.4).

        Every path — :meth:`start`'s worker thread, the application's
        ``on_startup`` hook and the synchronous fallback in
        :attr:`_private_key` — goes through one lock, so a key read that
        overlaps a cold start waits for the pair the worker installs instead
        of minting a second pair the worker would then replace (L.7c). The
        mint itself is shared per seed at module level (L.7d item 2): for a
        seeded fake, :func:`_rsa_key` reads the seed's shared mint, so a key
        read can also wait while *another* fake's worker prepares the same
        seed's pair — a synchronous getter blocks while a cold pair is
        prepared, and the shipped async paths never read the key before
        startup has prepared it.
        """
        with self._key_lock:
            if self._key_pair is None:
                self._key_pair = _rsa_key(self._stream)
            return self._key_pair

    def _claim_cold_mint(self) -> Future[rsa.RSAPrivateKey] | None:
        """Register this fake's cold mint before its first yield (L.7d item 2).

        A key read that slips in after the claim sees a pending mint and
        waits for the start's worker instead of minting a second pair on
        its own thread — once a start has claimed the seed's mint, the
        event loop never pays the prime search either. Unseeded fakes keep
        the per-instance rule: no shared cell, a fresh pair per instance.
        """
        if self._key_pair is not None or self._stream.seed is None:
            return None
        return _seed_mint(self._stream.seed).claim(self._stream.seed)

    async def _mint_off_loop(self) -> None:
        """Prepare the key pair on the mint's own thread, claiming the mint first.

        The claim is registered before the first await (L.7d item 2), so a
        key read that slips in while the mint is only starting waits for it.
        The await holds no thread of its own: the mint runs on the claim's
        dedicated worker, so a synchronous getter parked on an executor slot
        cannot starve it, and a start cancelled while its mint is pending
        cancels only the wait — the mint thread completes the pair for the
        retry and for every later read (L.7e review items 1-2).
        """
        minted = self._claim_cold_mint()
        if minted is None:
            await asyncio.to_thread(self._ensure_key_pair)
            return
        key = await _await_mint(minted)
        with self._key_lock:
            if self._key_pair is None:
                self._key_pair = key

    @property
    def _private_key(self) -> rsa.RSAPrivateKey:
        """The fake's key pair, minted on demand — normally by startup, off the loop.

        Building a 1024-bit pair costs tens of milliseconds of CPU, so no
        event loop mints in the constructor (m28, L.7b): :meth:`start` and
        the application's startup hook mint it on a worker thread. Reading
        the key of a never-started fake falls back to the calling thread,
        under the instance lock and behind the seed's shared mint (L.7d):
        the reader can block while a cold pair is prepared, and ends on the
        same pair as every other fake of that seed.
        """
        return self._ensure_key_pair()

    # -- read-only views -----------------------------------------------------------------------

    @property
    def sent(self) -> tuple[SentCommand, ...]:
        """Every command the fake accepted, in arrival order, decrypted (§5.1)."""
        return tuple(self._sent)

    @property
    def url(self) -> str:
        """The HTTP base, ``http://127.0.0.1:{port}``."""
        return f"http://127.0.0.1:{self._require_port()}"

    @property
    def ws_url(self) -> str:
        """The websocket URL, ``ws://127.0.0.1:{port}/ws/rfc6455`` (transport §2.2)."""
        return f"ws://127.0.0.1:{self._require_port()}/ws/rfc6455"

    @property
    def last_modified(self) -> str:
        """The version token ``jdev/sps/LoxAPPversion3`` answers."""
        return self._last_modified

    @property
    def connections(self) -> int:
        """How many websockets are open right now (§5.1's device-side counter)."""
        return len(self._open)

    @property
    def connections_opened(self) -> int:
        """How many websockets were opened since the fake started."""
        return self._connection_count

    @property
    def issued_tokens(self) -> tuple[str, ...]:
        """Every token the fake minted (``getjwt``, ``refreshjwt``), in order."""
        return tuple(self._issued)

    @property
    def tokens_issued(self) -> tuple[str, ...]:
        """Alias of :attr:`issued_tokens` (the shipped interface carries both)."""
        return self.issued_tokens

    @property
    def revoked_tokens(self) -> tuple[str, ...]:
        """Every token ``killtoken`` revoked, in order."""
        return tuple(self._revoked)

    @property
    def public_key_pem(self) -> str:
        """The public key as ``jdev/sys/getPublicKey`` serves it: SPKI between ``CERTIFICATE`` markers, one line."""
        der = self._private_key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        return f"-----BEGIN CERTIFICATE-----{base64.b64encode(der).decode()}-----END CERTIFICATE-----"

    def _require_port(self) -> int:
        if self._port is None:
            message = "the fake Miniserver is not running"
            raise RuntimeError(message)
        return self._port

    # -- steering (testing §5) -----------------------------------------------------------------

    def feed(self, uuid: str, value: float | str) -> None:
        """Set a state **without** broadcasting it (§5.2)."""
        self.states[uuid] = value

    def push(self, uuid: str, value: float | str) -> None:
        """Set a state and broadcast it: a ``str`` on the text table, a number on the value table (§5.2)."""
        if isinstance(value, str):
            self.push_text(uuid, value, icon_uuid=self._icons.get(uuid, DEFAULT_ICON_UUID))
            return
        self.states[uuid] = float(value)
        body = encode_value_table([StateEntry(uuid=uuid, value=float(value))])
        self._broadcast(MessageType.VALUE_TABLE, body)

    def push_text(self, uuid: str, text: str, *, icon_uuid: str = DEFAULT_ICON_UUID) -> None:
        """Set a text state and broadcast it on the text table with ``icon_uuid`` (§5.2, protocol §5.1)."""
        self.states[uuid] = text
        self._icons[uuid] = icon_uuid
        body = encode_text_table([TextEntry(uuid=uuid, icon_uuid=icon_uuid, text=text)])
        self._broadcast(MessageType.TEXT_TABLE, body)

    def push_weather(self, entry: WeatherTableEntry) -> None:
        """Broadcast one weather record on the weather table: the identifier-7 weather event (§5.2, protocol §5.4)."""
        body = encode_weather_table([entry])
        self._broadcast(MessageType.WEATHER_TABLE, body)

    def set_states(self, states: Mapping[str, float | str]) -> None:
        """Replace values in the store without broadcasting (§5.2)."""
        self.states.update(states)

    def set_last_modified(self, stamp: str) -> None:
        """Move the structure's ``lastModified`` and the version token with it (§5.2)."""
        self._last_modified = stamp
        self._structure["lastModified"] = stamp

    def echo(self, uuid: str, action: str | None, state_uuid: str, value: float | str | None = None) -> None:
        """Teach the fake that a write to ``uuid`` with ``action`` moves ``state_uuid`` (§5.2).

        Without an echo rule an ``io`` write is accepted and changes nothing,
        exactly like the real trap (``Code 200`` proves nothing).
        """
        self._echo_rules.append(EchoRule(action_uuid=uuid, action=action, state_uuid=state_uuid, value=value))

    def add_handler(self, prefix: str, handler: CommandHandler) -> None:
        """Answer every command starting with ``prefix`` through ``handler`` (§5.4).

        ``handler(command, args, fake)`` sees the decrypted command (an HTTP
        request's path) and the segments after the prefix. The longest
        matching prefix wins; matching is case-insensitive and ignores a
        leading slash. A non-``None`` return is the ``Code 200`` value in its
        JSON type (encrypted under ``fenc``); ``None`` passes the command on
        to the core answer. A coroutine handler may wait as long as it likes:
        only its own socket (or HTTP request) waits, and ``stop()`` cancels it.
        An armed fault that matches the command answers before any handler.
        """
        self._handlers[prefix.strip("/").lower()] = handler

    def accept_token(self, token: str) -> None:
        """Accept ``token`` — captured earlier, maybe from another fake — for any configured user (§5.5)."""
        self._tokens[token] = _Token(user=None, valid_until=self._clock() + self._token_lifetime())

    def add_file(self, path: str, body: bytes, *, content_type: str) -> None:
        """Serve ``path`` over the ``?autht=`` token form with ``content_type`` (transport §5.7).

        ``path`` matches case-insensitively without a leading slash — the
        ``camimage/{uuidAction}/{timestamp}`` of a bell picture, an intercom
        still. A registered path answers the authenticated HTTP read with
        ``body`` and ``content_type``; an unauthenticated one is refused, and
        the structure file is never served here (transport §3.4).
        """
        self._files[path.strip("/").lower()] = (body, content_type)

    def set_sys_info(self, text: str | None) -> None:
        """Set the raw ``/jdev/sys/info`` answer (transport §5.7); ``None`` restores the default tree.

        The override lives on this instance, never on the (possibly shared)
        config, and answers both carriers: the HTTP route and the websocket
        command run through :meth:`_sys_info`.
        """
        self._sys_info_text = text

    def set_read_refusal(self, code: int | None) -> None:
        """Refuse the token-form §5.7 reads with ``Code <code>`` inside an HTTP 200; ``None`` restores.

        The refusal is the shape observed live on **LC-L.1-1** [O] (2026-11-25,
        Gen 1, firmware 17.3.11.10): the ``?autht=`` route answers HTTP 200 with
        ``{"LL": {"control": <echo>, "value": "", "Code": "<code>"}}`` — for
        ``jdev/sys/info`` the 66-byte body ``{"LL": {"control": "dev/sys/info",
        "value": "", "Code": "403"}}`` — instead of the diagnostics XML or the
        registered file. While armed it covers the token-form ``jdev/sys/info``
        read and every ``?autht=`` file read, and only those: the basic-auth
        read and the websocket command keep serving their body, as they did on
        the observed device. A consumer test arms it to drive the client's
        ``LoxoneCommandRejected`` handling without a Miniserver on the network.
        Instance-level, never on the (possibly shared) config, like
        :meth:`set_sys_info`.
        """
        self._read_refusal = code

    def revoke_token(self, token: str) -> None:
        """Forget ``token`` without a ``killtoken`` (§5.5, K4).

        From now on every token-hash command presenting it is answered ``401``
        on every socket; a socket already authenticated with it stays open.
        The token is listed in :attr:`revoked_tokens`; an unknown token is
        recorded too, and revoking twice changes nothing.
        """
        if token not in self._revoked:
            self._revoked.append(token)

    def inject(self, fault: Fault, **params: Any) -> None:
        """Arm ``fault`` with keyword parameters (testing §4.1); see :class:`Fault` for the timing."""
        required = _REQUIRED_PARAMS.get(fault)
        if required is not None and required not in params:
            message = f"{fault.value} needs {required}="
            raise ValueError(message)
        if fault is Fault.CHANGE_LAST_MODIFIED:
            stamp = params.get("last_modified", f"{self._last_modified}+1")
            self.set_last_modified(str(stamp))
            return
        count = int(params.get("count", 1))
        state = _FaultState(kind=fault, remaining=count, params=dict(params))
        self._faults[fault] = state  # re-arming replaces: counts never add up (§4.1)
        if fault in _SOCKET_FAULTS and "route" not in params and self._open:
            for conn in list(self._open):
                self._spawn(self._apply_socket_fault(conn, state))
            del self._faults[fault]
        elif fault is Fault.AUTH_TIMEOUT:
            for conn in list(self._open):
                self._arm_deadline(conn, forced=True)

    def clear_faults(self) -> None:
        """Disarm every fault (testing §4.1)."""
        self._faults.clear()

    # -- lifecycle -----------------------------------------------------------------------------

    def build_app(self) -> web.Application:
        """Return the aiohttp application: the websocket route and one catch-all HTTP route.

        The ``on_startup`` hook mints the key pair on a worker thread during
        :meth:`aiohttp.web.AppRunner.setup`, so an application served without
        :meth:`start` is also prepared off the loop before it can answer its
        first request (testing §1.4, L.7c).
        """
        app = web.Application()
        app.on_startup.append(self._prepare_key)
        router = app.router
        router.add_route("GET", _WEBSOCKET_PATH, self._websocket)
        router.add_route("*", _CATCH_ALL_PATH, self._http)
        return app

    async def _prepare_key(self, _app: web.Application) -> None:
        """Mint the key pair on a worker thread before the app can serve (L.7c)."""
        await self._mint_off_loop()

    async def start(self, *, host: str = "127.0.0.1", port: int = 0) -> None:
        """Serve on ``host:port`` — loopback only, a free port by default (testing §1.2).

        A cold RSA mint runs here on a worker thread, never on the caller's
        event loop (testing §1.4, L.7b); the mint is claimed per seed before
        the first yield and shared with every fake of the same seed (L.7d),
        so an overlapping read — here or on another fake — waits for the
        pair instead of minting a second one.
        """
        if host != "127.0.0.1":
            message = "the fake Miniserver binds 127.0.0.1 only (testing §1.2)"
            raise ValueError(message)
        if self._runner is not None:
            return
        if self._key_pair is None:  # minted once per seed, shared across fakes; a restart keeps the pair
            await self._mint_off_loop()
        # access_log=None: an ``?autht=`` URL carries a credential and is never
        # logged (testing §2, transport §5.7).
        runner = web.AppRunner(self.build_app(), handle_signals=False, access_log=None)
        await runner.setup()
        site = web.TCPSite(runner, host, port)
        await site.start()
        self._runner = runner
        self._port = int(runner.addresses[0][1])

    async def stop(self) -> None:
        """Close every socket, cancel every task, free the port; idempotent (§1.4)."""
        runner, self._runner = self._runner, None
        tasks = [*self._tasks, *self._handler_tasks]
        for task in tasks:
            task.cancel()
        # Cancelling a socket's handler ends it: its ``finally`` cancels the
        # deadline and leaves the open list, and aiohttp closes the transport.
        await asyncio.gather(*tasks, return_exceptions=True)
        self._open.clear()
        if runner is not None:
            await runner.cleanup()
        self._port = None

    # -- corpus --------------------------------------------------------------------------------

    def assert_sent_matches_corpus(self) -> None:
        """Assert the recorded commands contain the corpus's ``dir: "out"`` frames, in order (testing §6.3).

        Matching is on the decrypted command text: ``{hash}`` matches any hash
        segment, everything else byte-exacts, and the login command's client
        uuid and info slots are not compared.

        Raises:
            AssertionError: an expected frame is missing, or the fake has no corpus.
        """
        corpus = self.config.corpus
        if corpus is None:
            message = "this fake was not built from a corpus"
            raise AssertionError(message)
        expected = [frame.text or "" for frame in corpus.frames if frame.direction == "out" and frame.kind == "text"]
        recorded = [command.command for command in self._sent]
        cursor = 0
        for line in expected:
            while cursor < len(recorded) and not _matches(line, recorded[cursor]):
                cursor += 1
            if cursor == len(recorded):
                message = f"{corpus.name}: expected command {line!r} was not sent (in order)"
                raise AssertionError(message)
            cursor += 1

    # -- internals: tasks and sockets ----------------------------------------------------------

    def _spawn(self, coroutine: Awaitable[None]) -> None:
        task: asyncio.Task[None] = asyncio.ensure_future(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _token_lifetime(self) -> timedelta:
        wanted = self.config.token_ttl or self.config.max_token_ttl
        return min(wanted, self.config.max_token_ttl)

    def _fault(self, kind: Fault) -> _FaultState | None:
        return self._faults.get(kind)

    def _take(self, kind: Fault) -> _FaultState | None:
        """Return an armed counted fault and spend one of its uses, or ``None`` when it is not armed."""
        return None if kind not in self._faults else self._spend(kind)

    def _spend(self, kind: Fault) -> _FaultState:
        """Spend one use of the armed fault ``kind``; disarm it when none is left."""
        state = self._faults[kind]
        state.remaining -= 1
        if state.remaining <= 0:
            del self._faults[kind]
        return state

    async def _write(self, conn: _Connection, *frames: bytes | str, reply: bool = True) -> None:
        """Send ``frames`` in order as separate websocket messages, honouring the reply faults.

        ``STALL``, ``NO_REPLIES`` and ``REPLY_DELAY`` are socket faults (testing
        §4.2: a half-open socket, answers that never come): an HTTP exchange is
        answered regardless.
        """
        socket = not isinstance(conn.ws, _NullWebSocket)
        if socket and self._fault(Fault.STALL) is not None:
            return
        if socket and reply and self._fault(Fault.NO_REPLIES) is not None:
            return
        delay = self._fault(Fault.REPLY_DELAY)
        if socket and reply and delay is not None:
            await asyncio.sleep(float(delay.params["seconds"]))
        async with conn.send_lock:
            for frame in frames:
                if conn.closed or conn.ws.closed:
                    return
                conn.writes.append(frame)
                if isinstance(frame, bytes):
                    await conn.ws.send_bytes(frame)
                else:
                    await conn.ws.send_str(frame)

    def _text_frames(self, text: str, identifier: MessageType = MessageType.TEXT) -> tuple[bytes, str]:
        """Return the exact header plus the text body of one text message (protocol §1.1)."""
        return encode_header(identifier, text.encode()), text

    async def _reply(self, conn: _Connection, text: str) -> None:
        await self._write(conn, *self._text_frames(text))

    def _broadcast(self, table: MessageType, body: bytes) -> None:
        for conn in self._open:
            if conn.status_enabled:
                self._spawn(self._write(conn, encode_header(table, body), body, reply=False))

    async def _close(self, conn: _Connection, code: int) -> None:
        conn.closed = True
        if conn.deadline is not None:
            conn.deadline.cancel()
        if code == _CLOSE_ABNORMAL:
            self._abort(conn)
            return
        with contextlib.suppress(Exception):
            await conn.ws.close(code=code, drain=False)

    def _abort(self, conn: _Connection) -> None:
        conn.closed = True
        transport = conn.request.transport
        if transport is not None:  # pragma: no branch - aiohttp detaches it only once the connection is gone
            transport.abort()

    async def _apply_socket_fault(self, conn: _Connection, state: _FaultState) -> None:
        """Act out one socket fault on ``conn`` (testing §4.2)."""
        kind = state.kind
        if kind in _CLOSE_CODES:
            await self._close(conn, _CLOSE_CODES[kind])
        elif kind is Fault.CLOSE_CODE:
            await self._close(conn, int(state.params["code"]))
        elif kind is Fault.DROP_TCP:
            self._abort(conn)
        elif kind is Fault.OUT_OF_SERVICE:
            await self._write(conn, encode_header(MessageType.OUT_OF_SERVICE, b""), reply=False)
            await self._close(conn, 1000)
        elif kind is Fault.OVERSIZED_FRAME:
            body = bytes(int(state.params.get("size", _FRAME_BOUND + _HEADER_ONLY_FAULT_BODY)))
            await self._write(conn, encode_header(MessageType.VALUE_TABLE, body) + body, reply=False)
        elif kind is Fault.ESTIMATED_HEADER:
            # An estimated header whose exact replacement never comes, then a
            # body of another length: the decoder's resync branch (protocol §3.2).
            header = encode_header(MessageType.VALUE_TABLE, bytes(_HEADER_ONLY_FAULT_BODY), estimated=True)
            await self._write(conn, header, bytes(_HEADER_ONLY_FAULT_BODY // 2), reply=False)
        elif kind is Fault.GARBAGE_HEADER:
            await self._write(conn, b"\xff" * 8, reply=False)
        else:  # Fault.TRUNCATED_BODY: a body shorter than its nLen
            body = bytes(_HEADER_ONLY_FAULT_BODY)
            header = encode_header(MessageType.VALUE_TABLE, body, declare=2 * len(body))
            await self._write(conn, header, body, reply=False)

    def _arm_deadline(self, conn: _Connection, *, forced: bool = False) -> None:
        """Answer ``420`` and close after ``auth_deadline`` unless the socket authenticated (auth §1.2)."""
        if conn.deadline is not None:
            conn.deadline.cancel()
        loop = asyncio.get_running_loop()
        conn.deadline = loop.call_later(self.config.auth_deadline, self._deadline_due, conn, forced)

    def _deadline_due(self, conn: _Connection, forced: bool) -> None:  # noqa: FBT001 - call_later passes positionally
        conn.deadline = None
        if conn.closed or (conn.authenticated and not forced):
            return
        self._spawn(self._deadline_close(conn))

    async def _deadline_close(self, conn: _Connection) -> None:
        await self._write(conn, *self._text_frames(_ll("", "", 420)), reply=False)
        await self._close(conn, 1000)

    # -- the websocket -------------------------------------------------------------------------

    async def _websocket(self, request: web.Request) -> web.StreamResponse:
        refused = self._refuse(request)
        if refused is None:
            refused = self._http_status(request)  # the upgrade is an HTTP request too (§4.1a)
        if refused is not None:
            return refused
        ws = web.WebSocketResponse(protocols=("remotecontrol",), autoping=True, max_msg_size=0)
        await ws.prepare(request)
        conn = _Connection(ws=ws, request=request, opened=time.monotonic())
        self._connection_count += 1
        self._open.append(conn)
        handler = cast("asyncio.Task[Any]", asyncio.current_task())
        self._handler_tasks.add(handler)
        if self.config.auth_mode is AuthMode.BASIC or self._fault(Fault.AUTH_TIMEOUT) is not None:
            self._arm_deadline(conn, forced=self._fault(Fault.AUTH_TIMEOUT) is not None)
        for kind in sorted(_SOCKET_FAULTS & self._faults.keys()):
            if "route" not in self._faults[kind].params:
                await self._apply_socket_fault(conn, self._spend(kind))
        try:
            async for message in ws:
                # The device reads text commands only; a binary frame from a
                # client carries no command and is ignored.
                if message.type is WSMsgType.TEXT:
                    await self._on_text(conn, str(message.data))
        finally:
            if conn.deadline is not None:
                conn.deadline.cancel()
            conn.closed = True
            with contextlib.suppress(ValueError):
                self._open.remove(conn)
            self._handler_tasks.discard(handler)
        return ws

    def _refuse(self, request: web.Request) -> web.StreamResponse | None:
        """Drop the TCP connection while ``REFUSE_CONNECTIONS`` has uses left (testing §4.2)."""
        if self._take(Fault.REFUSE_CONNECTIONS) is None:
            return None
        transport = request.transport
        if transport is not None:  # pragma: no branch - aiohttp detaches it only once the connection is gone
            transport.abort()
        return web.Response(status=503)

    async def _on_text(self, conn: _Connection, text: str) -> None:
        if self._fault(Fault.STALL) is not None:
            return
        command = text.strip().lstrip("/")
        if command.lower() == "keepalive":
            self._record(conn, command, transport="ws")
            await self._write(conn, encode_header(MessageType.KEEPALIVE, b""))
            return
        lowered = command.lower()
        if lowered.startswith(("jdev/sys/enc/", "jdev/sys/fenc/")):
            fenc = lowered.startswith("jdev/sys/fenc/")
            inner = self._decrypt(conn, command.split("/", 3)[3])
            if inner is None:
                await self._reply(conn, _ll(_echo(command), "", 401))
                return
            await self._execute(conn, inner, encrypted=True, fenc=fenc, transport="ws")
            return
        await self._execute(conn, command, encrypted=False, fenc=False, transport="ws")

    def _decrypt(self, conn: _Connection, cipher: str) -> str | None:  # noqa: PLR0911 - one exit per envelope rule
        """Return the command inside an ``enc``/``fenc`` cipher, salt envelope removed (auth §7.2), or ``None``."""
        if conn.session is None:
            return None
        try:
            raw = base64.b64decode(unquote(cipher), validate=True)
            decryptor = Cipher(algorithms.AES(conn.session.key), modes.CBC(conn.session.iv)).decryptor()
            plain = (decryptor.update(raw) + decryptor.finalize()).rstrip(b"\x00").decode()
        except (binascii.Error, ValueError):
            return None
        segments = plain.split("/")
        if segments[0].lower() == "salt" and len(segments) > 2:  # noqa: PLR2004 - salt/{hex}/{cmd}
            if not self._use_salt(conn, segments[1], None):
                return None
            return "/".join(segments[2:])
        if segments[0].lower() == "nextsalt" and len(segments) > 3:  # noqa: PLR2004 - nextSalt/{prev}/{next}/{cmd}
            if not self._use_salt(conn, segments[1], segments[2]):
                return None
            return "/".join(segments[3:])
        return None

    def _use_salt(self, conn: _Connection, salt: str, rotate_to: str | None) -> bool:
        """Track the per-message salt (auth §5); refuse a stale one under ``enforce_salt_registration``."""
        strict = self.config.enforce_salt_registration
        if conn.current_salt is None:
            if strict and salt in conn.known_salts:
                return False
            conn.current_salt = salt
            conn.known_salts.add(salt)
        elif strict and salt != conn.current_salt:
            return False
        if rotate_to is not None:
            if strict and rotate_to in conn.known_salts:
                return False
            conn.current_salt = rotate_to
            conn.known_salts.add(rotate_to)
        return True

    def _record(
        self,
        conn: _Connection,
        command: str,
        *,
        transport: str,
        encrypted: bool = False,
        secured: bool = False,
    ) -> None:
        route, args = _split(command)
        self._sent.append(
            SentCommand(
                command=command,
                route=route,
                args=args,
                encrypted=encrypted,
                secured=secured,
                authenticated=conn.authenticated,
                user=conn.user,
                transport=transport,
                monotonic=time.monotonic(),
                received_at=self._clock(),
            )
        )

    # -- the command table ---------------------------------------------------------------------

    async def _execute(  # noqa: PLR0913 - the command plus how it arrived
        self,
        conn: _Connection,
        command: str,
        *,
        encrypted: bool,
        fenc: bool,
        transport: str,
        gate: bool = True,
    ) -> None:
        """Record and answer one command (decrypted when it arrived encrypted).

        ``gate=False`` marks an unauthenticated HTTP route (the probe and the
        two key endpoints, transport §3.1) that the authentication gate never
        guards.
        """
        segments = command.split("/")
        lowered = [segment.lower() for segment in segments]
        word = lowered[2] if lowered[0] == "jdev" and len(lowered) > 2 else lowered[0]  # noqa: PLR2004
        secured = word in ("ios", "checkuservisupwd")
        self._record(conn, command, transport=transport, encrypted=encrypted, secured=secured)
        if await self._fire_command_fault(conn, command, word, transport):
            return
        if gate and self._gate_on and not conn.authenticated and word not in _PRE_AUTH_WORDS:
            # Auth §1.2: before authentication anything outside the auth set is
            # answered 400 — the structure file and handler routes included.
            await self._reply(conn, _ll(_echo(command), "", 400))
            return
        handler = self._handler_for(command)
        if handler is not None and await self._run_handler(conn, command, handler, fenc=fenc):
            return
        if lowered[0] == "data" and lowered[1:] == ["loxapp3.json"]:
            await self._structure_file(conn)
            return
        known_area = lowered[0] == "jdev" and len(lowered) > 2 and lowered[1] in _AREAS  # noqa: PLR2004
        if not known_area and lowered[0] != "authwithtoken":
            await self._reply(conn, _HTML_404)
            return
        await self._answer(conn, command, segments, word, encrypted=encrypted, fenc=fenc)

    @property
    def running(self) -> bool:
        """Whether the fake is serving (between :meth:`start` and :meth:`stop`)."""
        return self._runner is not None

    @property
    def _gate_on(self) -> bool:
        return self.config.auth_mode is AuthMode.BASIC

    def _handler_for(self, command: str) -> CommandHandler | None:
        lowered = command.lower()
        best: str | None = None
        for prefix in self._handlers:
            if lowered.startswith(prefix) and (best is None or len(prefix) > len(best)):
                best = prefix
        return None if best is None else self._handlers[best]

    async def _run_handler(self, conn: _Connection, command: str, handler: CommandHandler, *, fenc: bool) -> bool:
        """Ask ``handler``; its text is the ``Code 200`` value (encrypted under ``fenc``), ``None`` passes on."""
        prefix = next(p for p in sorted(self._handlers, key=len, reverse=True) if command.lower().startswith(p))
        args = tuple(segment for segment in command[len(prefix) :].split("/") if segment)
        result = handler(command, args, self)
        reply = await result if inspect.isawaitable(result) else result
        if reply is None:
            return False
        await self._value_reply(conn, _echo(command), reply, fenc=fenc)
        return True

    async def _answer(  # noqa: C901, PLR0912, PLR0913 - one branch per documented command word
        self,
        conn: _Connection,
        command: str,
        segments: list[str],
        word: str,
        *,
        encrypted: bool,
        fenc: bool,
    ) -> None:
        control = _echo(command)
        args = segments[3:] if segments[0].lower() == "jdev" else segments[1:]
        if word in _TOKEN_WORDS:
            refusal = self._token_refusal()
            if refusal is not None:
                await self._reply(conn, _ll(control, "", refusal))
                return
        if word == "keyexchange":
            await self._reply(conn, _ll(control, "", self._key_exchange(conn, "/".join(args))))
        elif word == "getkey":
            conn.key, conn.key_uses = self._stream.hex(_KEY_HEX_CHARS), 0
            await self._value_reply(conn, control, conn.key, fenc=fenc)
        elif word in ("getkey2", "getvisusalt"):
            await self._challenge(conn, control, word, unquote(args[0]) if args else "", fenc=fenc)
        elif word == "getjwt":
            await self._getjwt(conn, control, args, encrypted=encrypted, fenc=fenc)
        elif word in ("authwithtoken", "checktoken", "refreshjwt", "killtoken"):
            await self._token_command(conn, control, word, args, fenc=fenc)
        elif word in _LEGACY_WORDS:
            await self._reply(conn, _ll(control, "", 400))
        elif word == "ios":
            await self._secured(conn, control, args)
        elif word == "checkuservisupwd":
            await self._check_visu(conn, control, args)
        elif word == "io":
            await self._io(conn, control, args, encrypted=encrypted, fenc=fenc)
        elif word == "loxappversion3":
            await self._reply(conn, _ll(control, self._last_modified, 200))
        elif word == "enablebinstatusupdate":
            await self._enable_status(conn, control)
        elif word == "info" and segments[1].lower() == "sys":
            await self._reply(conn, self._sys_info())
        elif word == "apikey":
            await self._reply(conn, self._api_key_reply())
        elif word == "getpublickey":
            await self._reply(conn, _ll(control, self.public_key_pem, 200))
        elif word == "getcertificate":
            await self._reply(conn, _ll(control, self._certificate_chain(), 200))
        else:
            await self._reply(conn, _ll(control, "0", 200))

    async def _value_reply(
        self,
        conn: _Connection,
        control: str,
        value: Any,
        *,
        fenc: bool,
        lower: bool = False,
    ) -> None:
        """Answer ``Code 200`` with ``value``; under ``fenc`` the value is encrypted (auth §7.7)."""
        if fenc and conn.session is not None and self.config.fenc_whole_reply:
            whole = _ll(control, value, 200, lower=lower)
            await self._reply(conn, base64.b64encode(conn.session.aes_encrypt(whole)).decode())
            return
        if fenc and conn.session is not None:
            plain = value if isinstance(value, str) else json.dumps(value, separators=(",", ":"))
            value = base64.b64encode(conn.session.aes_encrypt(plain)).decode()
        await self._reply(conn, _ll(control, value, 200, lower=lower))

    def _token_refusal(self) -> int | None:
        """Return ``401`` while the ``ll_code_401`` knob holds (testing §3, K2), else ``None``.

        The count and the clock run from the moment the knob was set: each
        assignment of a new value to ``config.ll_code_401`` restarts both, and
        ``None`` disarms it.
        """
        knob = self.config.ll_code_401
        if knob is not self._ll401_knob:
            self._ll401_knob, self._ll401_used, self._ll401_since = knob, 0, time.monotonic()
        if knob is None:
            return None
        if self._ll401_used < knob.count:
            self._ll401_used += 1
            return 401
        if time.monotonic() - self._ll401_since < knob.seconds:
            return 401
        return None

    async def _fire_command_fault(self, conn: _Connection, command: str, word: str, transport: str) -> bool:
        """Fire the armed fault that targets this command, if any (testing §4.1a); return whether one fired.

        An ``LL_CODE_*`` fault answers ``Code <n>`` in place of the normal
        answer — without ``route=`` only a token or password command, with
        ``route=`` the first command whose text starts with it (HTTP included).
        A socket fault with ``route=`` fires on the websocket the command
        arrived on, instead of answering it.
        """
        for kind, state in list(self._faults.items()):
            route = state.params.get("route")
            if kind in _LL_CODE_FAULTS:
                hit = word in _TOKEN_WORDS if route is None else _prefixed(command, str(route))
                if hit:
                    self._spend(kind)
                    await self._reply(conn, _ll(_echo(command), "", _LL_CODE_FAULTS[kind]))
                    return True
            elif route is not None and transport == "ws" and _prefixed(command, str(route)):
                await self._apply_socket_fault(conn, self._spend(kind))
                return True
        return False

    def _ll_route_fault(self, command: str) -> Fault | None:
        """Return an armed ``LL_CODE_*`` fault whose ``route=`` matches ``command``."""
        for kind, state in self._faults.items():
            route = state.params.get("route")
            if kind in _LL_CODE_FAULTS and route is not None and _prefixed(command, str(route)):
                return kind
        return None

    def _http_status(self, request: web.Request) -> web.StreamResponse | None:
        """Answer an armed ``HTTP_STATUS`` whose ``path=`` matches this request (testing §4.1a)."""
        state = self._faults.get(Fault.HTTP_STATUS)
        if state is None:
            return None
        path = state.params.get("path")
        if path is not None and not _prefixed(request.path, str(path)):
            return None
        self._spend(Fault.HTTP_STATUS)
        return _status_response(int(state.params["code"]))

    def _key_exchange(self, conn: _Connection, blob: str) -> int:
        """RSA-decrypt ``"{key}:{iv}"`` and hold it for the socket (auth §2.1, §2.5); return the code."""
        if self.config.keyexchange_401:
            return 401
        try:
            plain = self._private_key.decrypt(base64.b64decode(blob, validate=True), padding.PKCS1v15()).decode()
            key_hex, iv_hex = plain.split(":")
            conn.session = SessionKey(key=bytes.fromhex(key_hex), iv=bytes.fromhex(iv_hex))
        except ValueError:
            return 401
        conn.current_salt = None
        return 200

    def _user_salt(self, table: dict[str, Salt], user: str) -> tuple[Salt, HashAlg]:
        """Return a stable salt for a configured user, a fresh one and SHA256 otherwise (auth §3.4)."""
        account = self._users.get(user)
        if account is None:
            return Salt(hex=self._stream.salt(), created=self._clock()), HashAlg.SHA256
        if user not in table:
            table[user] = Salt(hex=self._stream.salt(), created=self._clock())
        return table[user], account.hash_alg

    async def _challenge(self, conn: _Connection, control: str, word: str, user: str, *, fenc: bool) -> None:
        """Answer ``getkey2``/``getvisusalt`` in the lower-case ``code`` + object dialect (auth §3.1, §6.1)."""
        visu = word == "getvisusalt"
        salt, alg = self._user_salt(self._visu_salts if visu else self._user_salts, user)
        challenge = _Challenge(key=self._stream.hex(_KEY_HEX_CHARS), salt=salt, hash_alg=alg, user=user)
        if visu:
            conn.visu_challenges.append(challenge)
            conn.last_visu = challenge
        else:
            conn.challenge = challenge
        value = {"key": challenge.key, "salt": salt.hex, "hashAlg": alg.value}
        await self._value_reply(conn, control, value, fenc=fenc, lower=True)

    def _token_fields(self, token: str) -> dict[str, Any]:
        record = self._tokens[token]
        return {
            "validUntil": loxone_time_to_2009_epoch(record.valid_until),
            "tokenRights": _TOKEN_RIGHTS,
            "unsecurePass": self.config.unsecure_pass,
        }

    def _mint(self, conn: _Connection, user: str, permission: int, client_uuid: str) -> str:
        token = self._stream.token(user=user, permission=permission, client_uuid=client_uuid)
        self._tokens[token] = _Token(user=user, valid_until=self._clock() + self._token_lifetime())
        self._issued.append(token)
        conn.authenticated, conn.user, conn.token = True, user, token
        conn.token_valid_until = self._tokens[token].valid_until
        return token

    async def _getjwt(self, conn: _Connection, control: str, args: list[str], *, encrypted: bool, fenc: bool) -> None:
        """``getjwt/{hash}/{user}/{perm}/{uuid}/{info}``: the password login (auth §3.2, §4.1)."""
        if not encrypted:
            await self._reply(conn, _ll(control, "", 400))
            return
        challenge, conn.challenge = conn.challenge, None
        if len(args) < 5 or challenge is None:  # noqa: PLR2004 - five documented slots
            await self._reply(conn, _ll(control, "", 401))
            return
        login_hash, user, permission = args[0], unquote(args[1]), args[2]
        account = self._users.get(user)
        if account is None or challenge.user != user:
            await self._reply(conn, _ll(control, "", 401))
            return
        pw_hash = user_password_hash(challenge.hash_alg, account.password, challenge.salt.hex)
        if hmac_hex(challenge.hash_alg, challenge.key, f"{user}:{pw_hash}") != login_hash:
            await self._reply(conn, _ll(control, "", 401))
            return
        token = self._mint(conn, user, int(permission) if permission.isdigit() else 0, args[3])
        value = {"token": token, **self._token_fields(token), "key": self._stream.hex(_KEY_HEX_CHARS)}
        await self._value_reply(conn, control, value, fenc=fenc)

    def _spend_key(self, conn: _Connection) -> str | None:
        """Return the socket's one-time key for one more use, or ``None`` when spent (auth §4.4a)."""
        allowed = max(1, self.config.stale_key_401_after)
        if conn.key is None or conn.key_uses >= allowed:
            return None
        conn.key_uses += 1
        return conn.key

    def _token_for(self, key: str, hashed: str, user: str) -> str | None:
        """Return the live token whose HMAC under ``key`` is ``hashed``, for ``user`` (auth §3.2)."""
        account = self._users.get(user)
        if account is None:
            return None
        now = self._clock()
        for token, record in self._tokens.items():
            if record.user not in (None, user) or record.valid_until <= now or token in self._revoked:
                continue
            if hmac_hex(account.hash_alg, key, token) == hashed:
                return token
        return None

    async def _token_command(self, conn: _Connection, control: str, word: str, args: list[str], *, fenc: bool) -> None:
        """``authwithtoken``/``checktoken``/``refreshjwt``/``killtoken`` (auth §4.4-§4.8)."""
        key = self._spend_key(conn)
        user = unquote(args[1]) if len(args) > 1 else ""
        token = None if key is None or not args else self._token_for(key, args[0], user)
        if token is None:
            await self._reply(conn, _ll(control, "", 401))
            return
        if word == "killtoken":
            self._revoked.append(token)
            await self._reply(conn, _ll(control, "", 200))
            return
        if word == "refreshjwt":
            token = self._mint(conn, user, _TOKEN_RIGHTS, "")
            await self._value_reply(conn, control, {"token": token, **self._token_fields(token)}, fenc=fenc)
            return
        conn.authenticated, conn.user, conn.token = True, user, token
        conn.token_valid_until = self._tokens[token].valid_until
        if word == "authwithtoken" and self.config.auth_with_token_bare:
            await self._reply(conn, json.dumps(token))
            return
        await self._value_reply(conn, control, self._token_fields(token), fenc=fenc)

    def _visu_ok(self, conn: _Connection, hashed: str) -> bool | None:
        """Check a visualisation hash against the outstanding challenge; ``None`` when there is none (auth §6.1)."""
        if self.config.require_visu_challenge:
            challenge = conn.visu_challenges.popleft() if conn.visu_challenges else None
        else:
            challenge = conn.last_visu
        if challenge is None:
            return None
        visu_hash = user_password_hash(challenge.hash_alg, self.config.visu_code, challenge.salt.hex)
        return hmac_hex(challenge.hash_alg, challenge.key, visu_hash) == hashed

    async def _secured(self, conn: _Connection, control: str, args: list[str]) -> None:
        """``ios/{hash}/{uuid}/{action}``: one challenge releases one command; wrong or none → ``500`` (auth §6.2)."""
        if len(args) < 3 or not self._visu_ok(conn, args[0]):  # noqa: PLR2004 - hash/uuid/action
            await self._reply(conn, _ll(control, "", 500))
            return
        moved = self._apply_echo(args[1], "/".join(args[2:]))
        await self._reply(conn, _ll(control, "0" if moved is None else _format_value(moved), 200))

    async def _check_visu(self, conn: _Connection, control: str, args: list[str]) -> None:
        """``checkuservisupwd/{hash}``: no challenge → ``401``, wrong → ``500``, right → ``200`` (auth §6.3)."""
        verdict = self._visu_ok(conn, args[0]) if args else None
        code = 401 if verdict is None else (200 if verdict else 500)
        await self._reply(conn, _ll(control, "", code))

    async def _io(self, conn: _Connection, control: str, args: list[str], *, encrypted: bool, fenc: bool) -> None:
        """``io/{uuid}/{action}``: echo rules move states; a secured control's plain write does nothing (§2)."""
        uuid = args[0] if args else ""
        action = "/".join(args[1:])
        if action.lower() == "secureddetails":
            if not encrypted:
                await self._reply(conn, _ll(control, "", 400))
                return
            # The route exists on the encrypted path (auth §6.6); its content is
            # a test's to supply through ``add_handler`` — the kit invents none.
            await self._value_reply(conn, control, "0", fenc=fenc)
            return
        if self._is_secured(uuid):
            await self._reply(conn, _ll(control, "0", 200))
            return
        moved = self._apply_echo(uuid, action)
        await self._reply(conn, _ll(control, "0" if moved is None else _format_value(moved), 200))

    def _is_secured(self, uuid: str) -> bool:
        controls = self._structure.get("controls")
        if not isinstance(controls, dict):
            return False
        for key, entry in controls.items():
            if isinstance(entry, dict) and uuid.lower() in (key.lower(), str(entry.get("uuidAction", "")).lower()):
                return bool(entry.get("isSecured"))
        return False

    def _apply_echo(self, uuid: str, action: str) -> float | str | None:
        """Apply the first matching echo rule and push its state; return the new value (§5.2)."""
        for rule in self._echo_rules:
            if rule.action_uuid.lower() != uuid.lower() or rule.action not in (None, action):
                continue
            value = rule.value if rule.value is not None else _action_number(action)
            if value is None:
                continue
            self.push(rule.state_uuid, value)
            return value
        return None

    async def _structure_file(self, conn: _Connection) -> None:
        """Serve ``LoxAPP3.json`` on the authenticated socket under ``file_identifier`` (transport §3.4).

        The authentication gate has already refused an unauthenticated socket
        (``400``, :meth:`_execute`).
        """
        text = self.config.structure_text
        if text is None:
            text = json.dumps(self._structure, separators=(",", ":"))
        await self._write(conn, *self._text_frames(text, MessageType(self.config.file_identifier)))

    def _table(self, table: MessageType) -> bytes:
        if table is MessageType.VALUE_TABLE:
            numbers = [StateEntry(uuid=u, value=float(v)) for u, v in self.states.items() if not isinstance(v, str)]
            return encode_value_table(numbers)
        if table is MessageType.TEXT_TABLE:
            texts = [
                TextEntry(uuid=u, icon_uuid=self._icons.get(u, DEFAULT_ICON_UUID), text=v)
                for u, v in self.states.items()
                if isinstance(v, str)
            ]
            return encode_text_table(texts)
        return b""  # the fake keeps no daytimer or weather data: those tables are only ever empty

    def _table_frames(self) -> list[list[bytes | str]]:
        frames: list[list[bytes | str]] = []
        for table in self.config.initial_tables:
            body = self._table(table)
            if body:
                frames.append([encode_header(table, body), body])
            elif self.config.announce_empty_tables:
                frames.append([encode_header(table, b"")])
        return frames

    async def _enable_status(self, conn: _Connection, control: str) -> None:
        """Acknowledge, then send the initial tables and the corpus's inbound frames (protocol §5, transport §3.5)."""
        conn.status_enabled = True
        ack: list[bytes | str] = list(self._text_frames(_ll(control, "1", 200)))
        groups = self._table_frames()
        if self.config.ack_after_tables and groups:
            groups.insert(1, ack)
        else:
            groups.insert(0, ack)
        groups.extend(self._corpus_frames())
        for group in groups:
            await self._write(conn, *group)

    def _corpus_frames(self) -> list[list[bytes | str]]:
        """Return the corpus's ``dir: "in"`` frames in the strict wire form (testing §6.1)."""
        corpus = self.config.corpus
        if corpus is None:
            return []
        frames: list[list[bytes | str]] = []
        for frame in corpus.frames:
            if frame.direction != "in":
                continue
            if frame.kind == "text":
                frames.append(list(self._text_frames(frame.text or "")))
                continue
            payload = frame.payload_bytes()
            frames.append([frame.header_bytes(), payload] if payload else [frame.header_bytes()])
        return frames

    def _api_key_reply(self) -> str:
        """``jdev/cfg/apiKey``: an LL string value of single-quoted pseudo-JSON (transport §2.7)."""
        fields_ = [
            f"'snr': '{self.config.serial}'",
            f"'version': '{self.config.firmware_version}'",
            f"'key': '{self.config.api_key}'",
            "'local': true",
            "'isInTrust': false",
        ]
        if self.config.https_status is not None:
            fields_.append(f"'httpsStatus': {int(self.config.https_status)}")
        return _ll("dev/cfg/apiKey", "{" + ", ".join(fields_) + "}", 200)

    def _sys_info(self) -> str:
        """``/jdev/sys/info``: synthetic BOM-prefixed XML, never an ``LL`` reply (controls/system.md).

        The instance override from :meth:`set_sys_info` answers both carriers —
        the HTTP route and the websocket command run through this one method.
        """
        if self._sys_info_text is not None:
            return self._sys_info_text
        return _SYS_INFO_XML.format(version=self.config.firmware_version, name=self.config.device_name)

    def _certificate_chain(self) -> str:
        """``jdev/sys/getcertificate``: a two-certificate chain built on the fake's key (auth §2.3)."""
        if self._certificate is None:
            name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "fake-miniserver.invalid")])
            now = self._clock()
            certificate = (
                x509.CertificateBuilder()
                .subject_name(name)
                .issuer_name(name)
                .public_key(self._private_key.public_key())
                .serial_number(self._stream.bits(64) | 1)
                .not_valid_before(now - timedelta(days=1))
                .not_valid_after(now + timedelta(days=365))
                .sign(self._private_key, hashes.SHA256())
            )
            self._certificate = certificate.public_bytes(serialization.Encoding.PEM).decode()
        return self._certificate * 2

    # -- HTTP ----------------------------------------------------------------------------------

    async def _http(self, request: web.Request) -> web.StreamResponse:
        """Answer one HTTP request (testing §2's HTTP rows)."""
        refused = self._refuse(request)
        if refused is not None:
            return refused
        path = request.match_info.get("tail", "").strip("/")
        sink = _NullWebSocket()
        conn = _Connection(ws=sink, request=request)
        if request.method != "GET":
            self._record(conn, path, transport="http")
            return web.Response(status=501)
        status = self._http_status(request)
        if status is not None:
            return status
        handler = cast("asyncio.Task[Any]", asyncio.current_task())
        self._handler_tasks.add(handler)  # a blocking route handler is cancelled by stop() (§5.4)
        try:
            early = await self._http_route(request, conn, path)
        finally:
            self._handler_tasks.discard(handler)
        if early is not None:
            return early
        body = sink.texts[-1]  # every executed route answers exactly once
        if body.lstrip().startswith("<html"):
            return _status_response(404)
        return web.Response(status=200, text=body)

    async def _http_route(  # noqa: PLR0911 - one exit per §2 HTTP row
        self, request: web.Request, conn: _Connection, path: str
    ) -> web.StreamResponse | None:
        """Route one GET; return a finished response, or ``None`` when the reply sits in the sink."""
        lowered = path.lower()
        if lowered in ("jdev/cfg/apikey", "jdev/sys/getpublickey", "jdev/sys/getcertificate"):
            await self._execute(conn, path, encrypted=False, fenc=False, transport="http", gate=False)
            return None
        if lowered == "jdev/sys/getkey":
            self._record(conn, path, transport="http")
            key = self._stream.hex(_KEY_HEX_CHARS)
            self._http_keys[key] = 0
            return web.Response(status=200, text=_ll("dev/sys/getkey", key, 200))
        if lowered.startswith(("jdev/", "data/")) and self._ll_route_fault(path) is not None:
            await self._execute(conn, path, encrypted=False, fenc=False, transport="http", gate=False)
            return None
        if lowered in ("data/loxapp3.json", "jdev/sps/enablebinstatusupdate"):
            # The structure rides the authenticated websocket only (transport
            # §3.4); the status command is websocket-only (transport §3.5).
            self._record(conn, path, transport="http")
            return web.Response(status=401) if lowered.startswith("data/") else _status_response(404)
        if "autht" in request.query and (not lowered.startswith("jdev/") or lowered == "jdev/sys/info"):
            # The token form carries the file family and, per the owner decision
            # of 2026-11-20 (LC-L.1-1), the jdev/sys/info diagnostics read.
            served = self._http_file(request, conn, path, lowered)
            if served is not None:
                return served
        else:
            user = self._basic_auth(request)
            if self._gate_on and user is None:
                self._record(conn, path, transport="http")
                return web.Response(status=401)
            conn.authenticated, conn.user = True, user
        await self._execute(conn, path, encrypted=False, fenc=False, transport="http")
        return None

    def _http_file(self, request: web.Request, conn: _Connection, path: str, lowered: str) -> web.StreamResponse | None:
        """Refuse or serve a read on the ``?autht=`` token form (transport §5.7).

        Returns a finished response to refuse (no valid token form) or to serve
        a registered file; ``None`` when the token form passed but the path is
        not a registered file — ``jdev/sys/info`` (owner decision 2026-11-20,
        LC-L.1-1) and any handler route then continue as a command.
        """
        if not self._file_auth(request):
            self._record(conn, path, transport="http")
            return web.Response(status=401)
        conn.authenticated, conn.user = True, request.query.get("user")
        entry = self._files.get(lowered)
        if self._read_refusal is not None:
            # The rights-side refusal of LC-L.1-1: an HTTP 200 carrying the LL
            # envelope, armed by set_read_refusal.
            self._record(conn, path, transport="http")
            return web.Response(status=200, text=_ll(_echo(path), "", self._read_refusal))
        if entry is None:
            return None  # _execute records the continued command once
        self._record(conn, path, transport="http")
        body, content_type = entry
        return web.Response(status=200, body=body, content_type=content_type)

    def _file_auth(self, request: web.Request) -> bool:
        """``?autht={hash}&user={user}`` under one HTTP-issued one-time key (transport §5.7, auth §4.4a)."""
        hashed = request.query.get("autht", "")
        user = request.query.get("user", "")
        allowed = max(1, self.config.stale_key_401_after)
        for key, uses in list(self._http_keys.items()):
            if uses >= allowed:
                continue
            if self._token_for(key, hashed, user) is not None:
                self._http_keys[key] = uses + 1
                return True
        return False

    def _basic_auth(self, request: web.Request) -> str | None:
        """Return the configured user whose HTTP basic credentials the request carries, else ``None``."""
        scheme, _, encoded = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "basic":
            return None
        try:
            user, _, password = base64.b64decode(encoded, validate=True).decode().partition(":")
        except (binascii.Error, ValueError):
            return None
        account = self._users.get(user)
        return user if account is not None and account.password == password else None


def _prefixed(text: str, prefix: str) -> bool:
    """Whether ``text`` starts with ``prefix``: case-insensitive, a leading ``/`` ignored on both."""
    return text.lstrip("/").lower().startswith(prefix.lstrip("/").lower())


def _status_response(code: int) -> web.Response:
    """Return an HTTP status; ``404`` carries the HTML error page (protocol §6.5)."""
    if code == 404:  # noqa: PLR2004 - the HTML page carrier
        return web.Response(status=404, text=_HTML_404, content_type="text/html")
    return web.Response(status=code)


def _matches(expected: str, sent: str) -> bool:
    """Compare a corpus command line with a recorded one (testing §6.2, §6.3)."""
    want = expected.split("/")
    got = sent.split("/")
    if len(want) != len(got):
        return False
    login = [segment.lower() for segment in want[:3]] == ["jdev", "sys", "getjwt"]
    for index, (left, right) in enumerate(zip(want, got, strict=True)):
        if left == HASH_PLACEHOLDER or (login and index >= 6):  # noqa: PLR2004 - getjwt client uuid + info slots
            continue
        if left != right:
            return False
    return True


class FakeMiniserverFactory:
    """Builds extra fakes and stops every one on :meth:`aclose` (testing §7.1)."""

    def __init__(self) -> None:
        """Start with no fakes."""
        self._fakes: list[FakeMiniserver] = []

    async def create(
        self,
        config: FakeMiniserverConfig | None = None,
        *,
        corpus: str | Path | None = None,
    ) -> FakeMiniserver:
        """Build and start a fake from ``config`` or from a ``corpus`` entry — never both (§6.1)."""
        if config is not None and corpus is not None:
            message = "a fake is built from a config or from a corpus, never both (testing §6.1)"
            raise ValueError(message)
        fake = FakeMiniserver.from_corpus(corpus) if corpus is not None else FakeMiniserver(config)
        await fake.start()
        self._fakes.append(fake)
        return fake

    async def __call__(
        self,
        config: FakeMiniserverConfig | None = None,
        *,
        corpus: str | Path | None = None,
    ) -> FakeMiniserver:
        """Call style of :meth:`create`."""
        return await self.create(config, corpus=corpus)

    async def stop(self, fake: FakeMiniserver) -> None:
        """Stop one fake mid-test."""
        await fake.stop()
        with contextlib.suppress(ValueError):
            self._fakes.remove(fake)

    async def aclose(self) -> None:
        """Stop every fake this factory built."""
        fakes, self._fakes = self._fakes, []
        for fake in fakes:
            await fake.stop()


@contextlib.asynccontextmanager
async def run_fake_miniserver(
    config: FakeMiniserverConfig | None = None,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
) -> AsyncIterator[FakeMiniserver]:
    """Run a fake for the ``async with`` block and stop it afterwards (testing §1.4)."""
    fake = FakeMiniserver(config)
    await fake.start(host=host, port=port)
    try:
        yield fake
    finally:
        await fake.stop()
