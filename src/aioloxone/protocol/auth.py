"""The authentication state machine, tokens, and the secured-command queue.

Sans-I/O (AGENTS.md rule 4): this module reads no clock, opens no socket and
runs no timer, and it never logs. It is a pure function over
(state, input, injected ``now``) that returns **actions** — send this command,
emit this event, fail with this error — plus recorded reasons and diagnostics
(auth.md §Improvements, "Diagnostics over logs", N5). Sockets, timers and token
persistence belong to ``docs/spec/transport.md``.

Rules cite ``docs/spec/auth.md`` by section and the Loxone *Communicating with
the Miniserver* document by page, tagged **[D]** documented, **[O]** observed,
**[R]** reverse-engineered, **[X]** another implementation, **[I]** inferred.
Every rule that rests on an unrun hardware check names that check:
``LC-A.2-1`` (does firmware 17 ever answer ``477``), ``LC-A.4-1`` (refresh
cadence and reply padding on the house device), ``LC-A.4-2`` (the restart path),
``LC-F.6-1`` (the bare-string ``authwithtoken`` reply), ``LC-F.7-1`` (the real
lifetime of a one-time key), ``LC-F.7-2`` (which route echo an encrypted reply
carries), ``LC-F.7-3`` (the shape of a ``getkey`` reply), ``LC-G.11-1`` (whether
``validUntil`` is UTC).

Two invariants hold structurally, not by comment:

* **never kill after a refresh or a connection failure.** Only the explicit
  revocation entry point :meth:`AuthMachine.request_kill` reaches
  :func:`aioloxone.protocol.commands.killtoken`; no failure branch does (§4.6,
  §4.8). A test walks every failure branch and asserts it (auth.md
  §Improvements: "a test of unreachability, not a comment").
* **the machine raises nothing past itself.** Every error a transition produces
  travels in a :class:`Fail` action or in :attr:`AuthMachine.recorded_error`;
  the transport raises what the §8.4 mapping names.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final, Literal

from aioloxone.contract import TokenChanged, TokenData
from aioloxone.errors import (
    ErrorReason,
    LoxoneAuthError,
    LoxoneConnectionError,
    LoxoneError,
    LoxoneInvalidCredentialsError,
    LoxoneProtocolError,
    LoxoneSecuredCodeError,
    LoxoneTimeoutError,
    LoxoneTokenError,
    LoxoneUnsupportedError,
    LoxoneUserBlockedError,
    LoxoneUserDisabledError,
)
from aioloxone.protocol import commands as command_builders
from aioloxone.protocol import const, crypto
from aioloxone.protocol.crypto import HashAlg
from aioloxone.protocol.ll import BareJson, HtmlError, LLResponse, ParsedReply
from aioloxone.protocol.timebase import loxone_time_from_2009_epoch, loxone_time_to_2009_epoch

__all__ = [
    "PUBLIC_KEY_FAILURE_LIMIT",
    "TOKEN_REFRESH_MIN_DELAY",
    "Action",
    "AuthEvent",
    "AuthMachine",
    "AuthState",
    "Authenticated",
    "Emit",
    "Fail",
    "KeySalt",
    "SecuredCommandExpired",
    "SecuredCommandQueue",
    "SecuredOutcome",
    "SecuredRequest",
    "Send",
    "Token",
    "TokenKilled",
    "parse_key_salt",
    "refresh_delay",
    "secured_reply_failure",
    "unknown_user_suspected",
]


#: The minimum refresh delay: an unknown lifespan is not a reason to stop
#: refreshing (§4.6). auth.md §10 places this constant in
#: ``aioloxone.protocol.const`` as additive surface (T-2); that module is outside
#: this lane's row, so it lives here until the lane that owns ``const.py`` moves
#: it — and nothing else in this package duplicates it.
TOKEN_REFRESH_MIN_DELAY: Final[timedelta] = timedelta(seconds=0.5)

#: Consecutive passes that failed as ``public-key-stale`` before the repair hint
#: (§2.6, T-34). Placement note as for :data:`TOKEN_REFRESH_MIN_DELAY`.
PUBLIC_KEY_FAILURE_LIMIT: Final[int] = 3

#: The firmware floor below which token acquisition over this transport does not
#: exist (§4.9) is :data:`aioloxone.protocol.const.JSON_WEB_MIN_FIRMWARE`: the §10
#: table is the only place that number is written (T-2), so this module reads it
#: and duplicates nothing. JSON Web Tokens arrived in 10.2 and ``gettoken``
#: acquisition is unspecified, so a lower floor would first need a specified
#: pre-JWT path.

#: No remaining lifetime at all — the value an unknown lifespan is represented
#: with, so :func:`refresh_delay` answers the named minimum (§4.6).
_ZERO: Final[timedelta] = timedelta(0)

#: The close codes that are fatal and never retried (§8.1, AGENTS.md hard rule).
#: Retrying ``4003`` extends the lockout; ``4006`` is a disabled user.
_FATAL_CLOSE_CODES: Final[dict[int, ErrorReason]] = {4003: ErrorReason.USER_BLOCKED, 4006: ErrorReason.USER_DISABLED}

#: ``Code 200`` means success, and proves nothing about the actuator or the
#: command's effect [O] - it is read here only to route a reply, never to confirm
#: an action (protocol spec §8).
#: The parsed-reply union of §6.4, spelled out for this module's private handlers.
#:
#: :data:`aioloxone.protocol.ll.ParsedReply` is the public name of this union, and
#: :meth:`AuthMachine.on_reply` is annotated with it because the interface snapshot
#: says so. The lane repository carries ``ll.py`` as an interface stub whose
#: placeholder shadows that alias, so the private readings below name the three
#: members directly; the union is the same three dataclasses §6.4 lists, and the
#: alias is used again the moment ``ll.py`` carries its body.
type _Reply = LLResponse | BareJson | HtmlError

_CODE_OK: Final[int] = 200

#: ``Code 401`` carries two readings across the token commands and one across the
#: login commands; which one applies is decided by the outstanding command, not by
#: the code (§4.7, §8.2).
_CODE_UNAUTHORIZED: Final[int] = 401

#: ``Code 403`` on ``getjwt`` is the §8.2 mapping's auth-class refusal:
#: "permission denied" in Loxone's own words [D v16 p. 14].
_CODE_FORBIDDEN: Final[int] = 403

#: ``Code 500`` on a secured command is the wrong **visualisation** password, not a
#: session failure (§6.2, §8.4).
_CODE_SECURED_PASSWORD_WRONG: Final[int] = 500

#: ``423`` is the requesting **user** disabled [D v16 p. 34] — fatal from either
#: carrier, exactly like close ``4006``, because it is a user fact and
#: re-authenticating changes nothing (T-31, §8.4).
_CODE_USER_DISABLED: Final[int] = 423

#: ``477`` means "invalid token" in Loxone's own client — which also *emits* that
#: code itself in its own handling, so even the **[X]** does not evidence the
#: device sending it. Whether firmware 17 ever answers it is **LC-A.2-1**, so this
#: member stays marked unverified and this constant is the single place to extend
#: it (§4.7).
_CODE_INVALID_TOKEN: Final[int] = 477

#: ``420`` is the authentication deadline of §1.2 (the number of seconds is not
#: documented — **[I]**, fake-server knob ``auth_deadline``, **LC-A.5-1**). The
#: machine reads no clock, so it reacts to this code instead of timing itself.
_CODE_AUTH_DEADLINE: Final[int] = 420

#: The command each key-request purpose issues once its fresh key lands (§4.4a).
#: Both arguments are the ``tokenHash`` of §3.2 and the encoded user name.
_PURPOSE_COMMAND: Final[Mapping[str, str]] = {
    "token-auth": "authwithtoken",
    "check": "checktoken",
    "refresh": "refreshjwt",
    "kill": "killtoken",
}

_PURPOSE_BUILDER: Final[Mapping[str, Callable[[str, str], str]]] = {
    "token-auth": command_builders.authwithtoken,
    "check": command_builders.checktoken,
    "refresh": command_builders.refreshjwt,
    "kill": command_builders.killtoken,
}

#: The one purpose whose key request travels plain: the pre-auth token-auth
#: branch of §7.6's last row. Everything else is the table's answer.
_PRE_AUTH_PURPOSE: Final[str] = "token-auth"

#: The word each state's outstanding command answers with (§7.4). ``enc`` and
#: ``fenc`` are never expected: they are the outer-echo fallback of §7.4a,
#: resolved against whatever is outstanding. States absent from this map
#: (``IDLE``, ``AUTHENTICATED``, ``FAILED``) have nothing outstanding.


class AuthState(StrEnum):
    """The machine's states (§4.10).

    Nine states: the R.2a draft's seven plus ``TOKEN_KEY`` (the fresh ``getkey``
    of §4.4a is outstanding, with its purpose and its issue instant) and
    ``ACQUIRING`` (``getjwt`` outstanding); ``TOKEN_CHECK`` now covers both token
    commands, ``checktoken`` and ``authwithtoken`` [P — WP-F.7 S-14 needs a state
    per key request]. ``TOKEN_KEY`` and ``ACQUIRING`` are additive over the
    interface snapshot, so their arrival removes nothing.
    """

    IDLE = "idle"
    KEY_EXCHANGE = "key_exchange"
    TOKEN_KEY = "token_key"  # noqa: S105 - a state name, not a credential
    TOKEN_CHECK = "token_check"  # noqa: S105 - a state name, not a credential
    GET_KEY = "get_key"
    ACQUIRING = "acquiring"
    AUTHENTICATED = "authenticated"
    REFRESHING = "refreshing"
    FAILED = "failed"


_STATE_COMMAND = {
    AuthState.KEY_EXCHANGE: "keyexchange",
    AuthState.TOKEN_KEY: "getkey",
    AuthState.GET_KEY: "getkey2",
    AuthState.ACQUIRING: "getjwt",
    AuthState.REFRESHING: "refreshjwt",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Token:
    """A token this client holds, with the fields the protocol needs (§4.1, §9.2).

    ``token``, ``valid_until``, ``hash_alg``, ``unsecure_password`` and
    ``rights`` are the persisted record (§9.2). Absent rights stay ``None`` [P].
    ``key`` is the exchange key used for the last acquisition or refresh.
    It is stored as diagnostic metadata and
    **read by no rule** (T-28 retired the age gate that read it), never persisted
    (``TokenData`` carries no key field), and marked ``repr=False`` so it cannot
    reach a log (§9.1).
    """

    token: str = field(repr=False)
    key: str = field(repr=False, default="")
    valid_until: datetime
    rights: int | None = None
    unsecure_password: bool = False
    hash_alg: HashAlg = HashAlg.SHA1

    def to_data(self) -> TokenData:
        """Return the contract record for persistence (§9.2).

        ``valid_until`` converts to the seconds-since-2009 the reply carried —
        through the timebase helper, because that helper owns the base
        (protocol spec §9); the UTC reading of the base is **[I]** and
        **LC-G.11-1** settles it. No password and no exchange key accompanies the
        record. The client identity persists beside it and the contract has not
        decided where (gate **CG-G10-10**), so ``client_uuid`` stays ``None``
        here: the transport writes it with the identity it holds.
        """
        return TokenData(
            token=self.token,
            valid_until=loxone_time_to_2009_epoch(self.valid_until),
            hash_alg=self.hash_alg.value,
            unsecure_password=self.unsecure_password,
            token_rights=self.rights,
            client_uuid=None,
        )

    @classmethod
    def from_data(cls, data: TokenData) -> Token:
        """Rebuild a token from its persisted record (§4.4, §9.2).

        The key is empty: a restarted client asks for a fresh key before any
        token command (§4.4a), which is exactly why the old "reuse the exchange
        key, or fetch a ``getkey2`` when it is gone" escape hatch is gone.
        """
        return cls(
            token=data.token,
            valid_until=loxone_time_from_2009_epoch(data.valid_until),
            rights=data.token_rights,
            unsecure_password=data.unsecure_password,
            hash_alg=HashAlg.parse(data.hash_alg),
        )

    def remaining(self, now: datetime) -> timedelta:
        """Return the time left before this token expires, at the instant ``now``."""
        return self.valid_until - now


@dataclass(frozen=True, slots=True, kw_only=True)
class KeySalt:
    """A challenge reply: the one-time key, the user's stable salt, the algorithm.

    All three are secrets (§9.1) and carry ``repr=False``. The salt is the user's
    ``userSalt`` — **stable per user** across exchanges and sessions, not a
    per-exchange nonce (§3.1) — so the value that makes one exchange fresh is the
    key. That is also why this pair is never cached across exchanges: §3.2's chain
    consumes the key of the same reply.
    """

    key: str = field(repr=False)
    salt: str = field(repr=False)
    hash_alg: HashAlg = HashAlg.SHA1


@dataclass(frozen=True, slots=True, kw_only=True)
class Send:
    """Action: put this command on the socket (§4.10).

    ``command`` is the command **text** — the inner path for a command that must
    be encrypted. ``encrypted`` says whether the transport wraps it per §7.2;
    which wrapper, ``enc`` or ``fenc``, is one read of
    :func:`aioloxone.protocol.commands.command_encryption_form`, so this action
    carries no second copy of that decision.

    The text can hold a secret slot (a login hash, a token hash, the ``ios``
    hash), so :meth:`__repr__` prints the redacted line (§9.1).
    """

    command: str
    encrypted: bool

    def __repr__(self) -> str:
        """Return a ``repr`` of the command line with every secret slot hidden (§9.1).

        ``command`` is a plain field because the interface pins it so, and a
        ``Send`` lives long enough to be formatted: the transport's reconnect
        report, a pytest assertion message and a debugger all print it. The
        ``getjwt`` login hash, the token hashes and the ``jdev/sps/ios`` hash are
        therefore hidden here by the same rule :func:`aioloxone.protocol.commands.command_for_log`
        applies to a log line (§9.1) — nothing in this class reimplements a second
        redaction rule.
        """
        return f"Send(command={command_builders.command_for_log(self.command)!r}, encrypted={self.encrypted!r})"


@dataclass(frozen=True, slots=True, kw_only=True)
class Emit:
    """Action: deliver this event to the consumer (§4.10)."""

    event: AuthEvent


@dataclass(frozen=True, slots=True, kw_only=True)
class Fail:
    """Action: this attempt failed with this error.

    The error is *returned*, never raised: the transport raises what the §8.4
    mapping names and decides the reconnect.
    """

    error: LoxoneError


@dataclass(frozen=True, slots=True, kw_only=True)
class Authenticated:
    """The socket reached ``AUTHENTICATED``.

    The field-less member of :data:`AuthEvent` the contract's event union names, and
    the action every row of §4.10 ends with whose next state is ``AUTHENTICATED``
    [P — owner ruling 2026-11-08, *Outputs* and *Order*]: it carries no token, so it
    can leak nothing, and a consumer that only watches the connection state can ignore
    it. :meth:`AuthMachine._enter_authenticated` is the single place that builds it.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenKilled:
    """The local token copy was discarded because the user removed the entry (§4.8)."""


type AuthEvent = TokenChanged | Authenticated | TokenKilled
type Action = Send | Emit | Fail


def refresh_delay(remaining: timedelta) -> timedelta:
    """Return how long to wait before refreshing a token with ``remaining`` life.

    ``min(0.9 * remaining, TOKEN_REFRESH_MAX_DELAY)``, the margin and the one-day
    cap Loxone's own client ships (``MAX_REFRESH_DELAY`` = 1 day, ``delta * 0.9``)
    [X, ``modules/TokenHandler.js``]. An unknown lifespan — a ``validUntil`` that
    is missing, already passed or not a number — arrives as a non-positive
    ``remaining`` and gives the named minimum :data:`TOKEN_REFRESH_MIN_DELAY`,
    that client's "lifespan unknown, try to refresh right away" case [X,
    ``_startKeepAlive``]. The delay is never negative and never a timer here: the
    transport arms it. Pinned by ``vectors/auth-machine.json``
    (``am-refresh-delay-*``).
    """
    if remaining <= _ZERO:
        return TOKEN_REFRESH_MIN_DELAY
    cap = timedelta(seconds=const.MAX_REFRESH_DELAY)
    return min(remaining * 0.9, cap)


def parse_key_salt(reply: LLResponse) -> KeySalt:
    """Return the challenge ``reply`` carries (§3.1, §3.1a).

    ``getkey2`` and ``getvisusalt`` answer ``{key, salt, hashAlg}`` in the
    lowercase-``code`` object dialect — a per-endpoint dialect (protocol spec
    §6.2) observed on firmware 17 rather than documented [O + R live run
    2026-10-18 §11]. A missing ``hashAlg`` means SHA1 [X + P]; any other value
    outside :class:`~aioloxone.protocol.crypto.HashAlg` raises
    ``hash-alg-unsupported``, because an unknown algorithm is never guessed at
    (§3.1a). A reply with no usable key or salt raises ``salt-unusable`` — the
    reason word §6.4 gives an unusable salt reply on the secured-command side,
    because it is the same defect on the login-side challenge.
    """
    value = reply.value
    if not isinstance(value, Mapping):
        raise _unusable_challenge()
    supplied_algorithm = value.get("hashAlg")
    if supplied_algorithm is not None and not isinstance(supplied_algorithm, str):
        # A field that is not a name at all is not a name this file can read
        # either: §3.1a refuses the challenge rather than guessing a shape.
        raise _unusable_challenge()
    algorithm = HashAlg.parse(supplied_algorithm)
    key = value.get("key")
    salt = value.get("salt")
    if not isinstance(key, str) or not key or not _is_hex(key):
        raise _unusable_challenge()
    if not isinstance(salt, str) or not salt:
        raise _unusable_challenge()
    return KeySalt(key=key, salt=salt, hash_alg=algorithm)


def _unusable_challenge() -> LoxoneProtocolError:
    """Return the error for a challenge reply that carries no key and salt."""
    message = "a key challenge reply carries no usable key and salt"
    return LoxoneProtocolError(message, reason=ErrorReason.SALT_UNUSABLE)


#: One base64url segment of a JWT text (protocol spec §6.4: the bare token reply
#: is ``eyJ...``, three dot-separated segments, no signature).
_JWT_SEGMENT: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9_-]+")


#: The number of segments a JWT text has: header, payload, signature — the last
#: empty for an unsigned token, but still a segment (:func:`_jwt_text`).
_JWT_SEGMENTS: Final[int] = 3


def _jwt_text(value: str) -> str | None:
    """Return ``value`` when it reads as a JWT text, else ``None`` (§4.5, §4.10).

    The renewal path of row ``token-check.200-check`` has to tell a token text
    from any other string a reply may carry, and no observation pins that shape
    (**LC-F.7-3**) — so the reading lives here, behind one name, rather than
    inline in a transition. The test is the shape a JWT has, not a guess at its
    contents: three non-empty base64url segments. The text is a secret either way
    and never enters a message or a diagnostic (§9.1).
    """
    segments = value.split(".")
    if len(segments) != _JWT_SEGMENTS:
        return None
    return value if all(_JWT_SEGMENT.fullmatch(segment) for segment in segments) else None


#: The hex text both chains decode: whole byte pairs of hex digits, nothing else.
_HEX_TEXT: Final[re.Pattern[str]] = re.compile(r"(?:[0-9a-fA-F]{2})+")


def _is_hex(value: str) -> bool:
    """Return whether ``value`` is the hex text both chains decode (§3.2, §6.1).

    A challenge key that is not hex cannot be decoded by either chain, so it is
    **no usable key** — the ``salt-unusable`` reading of §6.4 — rather than a
    ``ValueError`` escaping the machine, which raises nothing past itself (§4.10).

    Stricter than :meth:`bytes.fromhex` on purpose, in two ways the decode would
    otherwise forgive: ASCII spaces are ignored there, and an odd digit count decodes
    only to fail later. A key printed with a space in it, or with half a byte, is a
    malformed reply and answers no key.
    """
    return _HEX_TEXT.fullmatch(value) is not None


def unknown_user_suspected(first: KeySalt, second: KeySalt) -> bool:
    """Return whether two challenges suggest an unknown or mis-cased user (§3.4).

    Unknown users are never rejected at the challenge: ``getkey2`` and
    ``getvisusalt`` fabricate a salt for any name, and the failure surfaces later
    as a ``401`` [O]. The discriminator is the observation that a salt which
    **changes** between two calls, together with ``hashAlg = SHA256``, marks an
    unknown (or mis-cased) user, while real users get a stable salt and often
    SHA1 [O]. Username path segments are case-sensitive [O].

    This is a suspicion, not a verdict, and the only reading the observation
    supports: the caller surfaces it beside the eventual ``401``, and no
    transition of the machine acts on it.
    """
    if first.salt == second.salt:
        return False
    return HashAlg.SHA256 in (first.hash_alg, second.hash_alg)


class AuthMachine:
    """The authentication and token lifecycle machine of §4.10.

    Pure over (state, input, injected ``now``). Inputs are a parsed reply
    (:meth:`on_reply`), a clock tick (:meth:`on_tick`), a socket close
    (:meth:`on_close`, :meth:`on_close_code`), a command timeout
    (:meth:`on_timeout`) and the upper layer's requests (:meth:`start`,
    :meth:`request_check`, :meth:`request_kill`). It never reads a clock or a
    socket and never logs (§9).

    :meth:`on_timeout`, :meth:`on_close_code` and :meth:`request_check` are the
    three inputs §4.10 lists that the R.2a-era interface snapshot could not
    express — a close that carries its code, a timeout, a token-check request.
    They are additions, so nothing shipped changes shape: :meth:`on_close` stays
    the no-code close, and the state enum only gains members.

    ``client_info`` is the free-text description in §4.1's last ``getjwt`` slot
    and is interpolated verbatim: encode it once, where you build it.
    """

    # The configuration is six keyword-only values and each one is a distinct
    # protocol field of §4.2/§4.3; a config object would hide that mapping from the
    # §4.10 transition table for no gain.
    def __init__(  # noqa: PLR0913
        self,
        *,
        user: str,
        password: str | None,
        firmware_version: tuple[int, ...] | None = None,
        permission: int = const.TOKEN_PERMISSION,
        client_uuid: str = const.CLIENT_UUID,
        client_info: str = const.CLIENT_INFO,
    ) -> None:
        """Configure one client identity (§4.2, §4.3).

        ``None`` selects token-only authentication (§4.7) [P]. The password is held for the §3.2 hash chain, never
        leaving this object, appearing in no ``repr``, message or diagnostic
        (§9.1). ``permission`` is 4 = app permission, the fixed request value of
        owner decision D7 (§4.2); whether permission 4 keeps its documented
        weeks-long lifetime with *this* client's command shapes on firmware 17 is
        **LC-A.4-1**. ``client_uuid`` is this installation's identity in the
        Loxone 8-4-4-16 form (§4.3), persisted across restarts by the transport so
        a restart re-uses the stored token instead of piling up a new entry.
        """
        self._user = user
        self._password = password
        self._firmware_version = firmware_version
        self._permission = permission
        self._client_uuid = client_uuid
        self._client_info = client_info
        self._state = AuthState.IDLE
        self._token: Token | None = None
        self._hash_alg = HashAlg.SHA1
        self._purpose: str | None = None
        self._key_issued_at: datetime | None = None
        self._stale_retry_used = False
        self._refresh_failures = 0
        self._public_key_failures = 0
        self._password_logins = 0
        self._weak_password = False
        self._weak_password_reported = False
        self._recorded_error: LoxoneError | None = None
        self._diagnostics: tuple[str, ...] = ()
        self._next_refresh: datetime | None = None
        # One handler per state that can hold an outstanding command (§4.10). A
        # state absent from this map has nothing outstanding, so every reply it is
        # handed is ``reply-in-wrong-state``.
        self._reply_handlers: dict[AuthState, Callable[[_Reply, int, datetime], list[Action]]] = {
            AuthState.KEY_EXCHANGE: self._keyexchange_reply,
            AuthState.TOKEN_KEY: self._token_key_reply,
            AuthState.TOKEN_CHECK: self._token_check_reply,
            AuthState.GET_KEY: self._get_key_reply,
            AuthState.ACQUIRING: self._acquire_reply,
            AuthState.REFRESHING: self._refresh_reply,
        }

    # ------------------------------------------------------------------- surface

    @property
    def state(self) -> AuthState:
        """Return the machine's current state."""
        return self._state

    @property
    def token(self) -> Token | None:
        """Return the token this machine holds, or ``None`` when it holds none."""
        return self._token

    @property
    def refresh_failures(self) -> int:
        """Return the **per-session** count of failed refreshes (§4.6, T-70).

        Neither a reconnect nor a new pass resets it — only a successful refresh
        does — so the limit genuinely accumulates on a device that closes the
        socket before every pass, where a per-pass counter would never trip.
        """
        return self._refresh_failures

    @property
    def next_refresh(self) -> datetime | None:
        """Return the instant the next refresh is due, or ``None`` with no token."""
        return self._next_refresh

    @property
    def public_key_failures(self) -> int:
        """Return the consecutive passes that failed as ``public-key-stale`` (§2.6)."""
        return self._public_key_failures

    @property
    def public_key_repair_hint(self) -> bool:
        """Return whether the §2.6 repair hint applies: this many stale failures in a row.

        ``public-key-stale`` three passes running (§2.6, T-34) is the pattern that
        says "the key you hold is not the key the Miniserver is using". The machine
        reports it as a read-only flag for the transport's repair guidance — it is
        not an action, and it clears with the count on the next good exchange.
        """
        return self._public_key_failures >= PUBLIC_KEY_FAILURE_LIMIT

    @property
    def key_issued_at(self) -> datetime | None:
        """Return when the outstanding token key was **issued** (§4.4a).

        Stored by the ``token-key.200-*`` rows, on the reply that carries the key,
        never by the request that asked for it — which clears it, so the value never
        describes a key a later ``getkey`` superseded — and **read by no rule** since
        T-28 retired the age gate: diagnostic metadata only, kept so a repair
        conversation can say when a key was fetched.
        """
        return self._key_issued_at

    @property
    def stale_key_retry_used(self) -> bool:
        """Return whether this command chain already spent its fresh-key retry."""
        return self._stale_retry_used

    @property
    def password_logins(self) -> int:
        """Return how many password logins this pass has started (§4.7, at most one)."""
        return self._password_logins

    @property
    def weak_password(self) -> bool:
        """Return the stored ``unsecurePass`` flag (§4.1)."""
        return self._weak_password

    @property
    def weak_password_reported(self) -> bool:
        """Return whether a weak-password warning has been surfaced (§4.1, §4.5).

        Distinct from :attr:`weak_password`, which a ``checktoken`` reply also
        refreshes: only the rows that establish or renew a session — ``getjwt``,
        ``refreshjwt``, ``authwithtoken`` — surface the document's "prominent
        warning" [D v16 p. 30]; a periodic validity check stores the flag without
        repeating the warning (the difference between the §4.10 rows
        ``token-check.200-check`` and ``token-check.200-auth-envelope``).
        """
        return self._weak_password_reported

    @property
    def recorded_error(self) -> LoxoneError | None:
        """Return the last error recorded without failing the pass (§4.7)."""
        return self._recorded_error

    @property
    def diagnostics(self) -> tuple[str, ...]:
        """Return the reasons the most recent input recorded, newest last.

        A diagnostic is a value, never a log line and never an exception:
        ``reply-in-wrong-state`` (defence in depth for a transport that
        forwards), ``unroutable-control`` and ``input-in-wrong-state`` (§4.10).
        """
        return self._diagnostics

    # ------------------------------------------------------------------- inputs

    def start(self, now: datetime, token: Token | None = None, *, keyexchange: str) -> list[Action]:
        """Begin a pass: adopt the stored ``token`` and send the key exchange (§4.10).

        ``keyexchange`` is the **finished** key-exchange command —
        ``jdev/sys/keyexchange/{b64}``, the text
        :func:`aioloxone.protocol.commands.keyexchange` builds from
        :func:`aioloxone.protocol.crypto.rsa_encrypt_session_key` — and it is sent
        verbatim. This machine holds no public key and does no RSA, so it cannot
        build the route either: the transport fetches the Miniserver key (§2.6),
        encrypts the session key and hands the command here (§4.10 row
        ``idle.start``, which sends ``keyexchange`` plain).

        Per-pass counters reset here; :attr:`refresh_failures` and
        :attr:`public_key_failures` are per-session and carry over (T-16, T-70).
        A firmware below the 10.2 floor fails the attempt before a byte is sent
        (§4.9).
        """
        # The restart path compares no lifetimes (§4.4), so this row reads no
        # instant; every input of §4.10 carries ``now`` all the same.
        del now
        self._reset_pass()
        unsupported = self._firmware_refusal()
        if unsupported is not None:
            self._state = AuthState.FAILED
            return [Fail(error=unsupported)]
        if token is not None:
            self._adopt(token)
        if self._password is None and self._token is None:
            return self._fail_pass(LoxoneTokenError(reason=ErrorReason.TOKEN_INVALID))
        self._state = AuthState.KEY_EXCHANGE
        return [self._send("keyexchange", keyexchange)]

    def on_reply(self, reply: ParsedReply, now: datetime) -> list[Action]:
        """Feed one parsed reply and return the actions it triggers.

        A reply whose word is not the outstanding command changes nothing and is
        dropped with ``reply-in-wrong-state`` — one reply never fires another
        command's handler, whether it belongs to a different state's command or
        to nothing at all (§4.10). An encrypted reply that echoes only the outer
        ``enc``/``fenc`` route resolves against whatever is outstanding, because
        the outer echo names no inner command and a client must never *require*
        the inner one (§7.4a, **[I]** — **LC-F.7-2**).
        """
        self._diagnostics = ()
        word, code, diagnostic = _classify_reply(reply)
        if diagnostic is not None:
            return self._note(diagnostic)
        expected = self._expected_word()
        handler = self._reply_handlers.get(self._state)
        if expected is None or handler is None:
            # Nothing is outstanding in this state: an authenticated socket asks, it
            # does not answer (§4.10). The two readings are one decision — the state
            # that awaits no command has no handler for one either.
            return self._note("reply-in-wrong-state")
        if word in ("enc", "fenc"):
            word = expected
        if word != expected:
            return self._note("reply-in-wrong-state")
        return handler(reply, code, now)

    def on_tick(self, now: datetime) -> list[Action]:
        """Feed the clock; start a refresh when the computed point is reached (§4.6).

        A tick means nothing until the socket is authenticated with a token and a
        refresh point, so every other state returns nothing: ticks are routine, so
        an unactioned tick is not a diagnostic.
        """
        self._diagnostics = ()
        if self._state is not AuthState.AUTHENTICATED or self._next_refresh is None:
            return []
        if now < self._next_refresh:
            return []
        return self._request_key("refresh", now)

    def on_close(self, now: datetime) -> list[Action]:
        """Feed a socket close that carried no code (§4.10)."""
        del now  # no close row reads an instant — every input here is a value
        return self._close(None)

    def on_close_code(self, code: int, now: datetime) -> list[Action]:
        """Feed a socket close that carried ``code`` (§4.10, §8.1).

        ``4003`` (blocked after too many failed logins) and ``4006`` (connecting
        user disabled) are fatal **in every state**: the single any-state row
        ``any.close-fatal`` outranks every per-state close row, including the
        pre-auth ones, because v16 p. 9 says the blocked socket "closes right after
        it opens", so an ``IDLE`` or ``KEY_EXCHANGE`` machine is exactly where that
        close lands (T-15; AGENTS.md hard rule — never retry these two).
        """
        del now  # no close row reads an instant (§4.10)
        return self._close(code)

    def on_timeout(self, now: datetime) -> list[Action]:
        """Feed the timeout of the outstanding command (§4.10).

        Nothing is outstanding in ``IDLE``, ``AUTHENTICATED`` or ``FAILED``, so a
        timeout there is dropped with ``input-in-wrong-state``. A refresh timeout
        counts one failure, keeps the token and returns to ``AUTHENTICATED``
        (§4.6) — it never kills anything, and only the third counted failure ends
        the attempt, with the exhausted reason (§4.6, T-70).
        """
        self._diagnostics = ()
        if self._state is AuthState.REFRESHING:
            return self._refresh_failed(code=None, now=now)
        if self._state in _WAITING_STATES:
            return self._fail_pass(LoxoneTimeoutError(reason=ErrorReason.TIMEOUT))
        return self._note("input-in-wrong-state")

    def request_check(self, now: datetime) -> list[Action]:
        """Ask whether the held token is still valid (§4.4).

        Legal only on an already authenticated socket: ``checktoken`` is a
        verification command, and before authentication the Miniserver answers it
        ``400`` — which, under the old drop-on-any-other-code rule, threw a valid
        token away on every restart. Anywhere else it is dropped with
        ``input-in-wrong-state``.
        """
        self._diagnostics = ()
        if self._state is not AuthState.AUTHENTICATED or self._token is None:
            return self._note("input-in-wrong-state")
        return self._request_key("check", now)

    def request_kill(self, now: datetime) -> list[Action]:
        """Request best-effort revocation of this client's token (§4.8).

        The **only** door to ``killtoken``. On an authenticated socket it is a
        token command like any other, so its own ``getkey`` precedes it (§4.4a).
        With no socket to carry it — ``IDLE`` or ``FAILED`` — it sends nothing and
        discards the local copy, emitting :class:`TokenKilled`; the server-side
        entry ages out on its own (T-70). Kill is best-effort and any reply code
        completes it on our side, because ``Code 200`` proves nothing [O]. Reload,
        errors and failed refreshes never reach this method (§4.6, §4.8), and no
        failure branch calls it.
        """
        self._diagnostics = ()
        if self._state is AuthState.AUTHENTICATED and self._token is not None:
            return self._request_key("kill", now)
        if self._state in (AuthState.IDLE, AuthState.FAILED):
            if self._token is None:
                return []
            return self._kill_locally()
        return self._note("input-in-wrong-state")

    def forget_token(self) -> list[Action]:
        """Discard the machine's token copy: the last step of every kill (transport §8.2, review M7).

        The transport calls it after each kill, sent or not — no authenticated
        pass, a state that carries no kill, a refused or failed ``killtoken``
        — so the entry ages out on the server (auth §4.8) and the copy never
        survives as the next pass's ``authwithtoken`` credential, which would
        present a token the caller has removed. The state is left as it is. On
        a machine that already dropped its copy this is the no-op transition
        of ``idle.kill-requested``; otherwise it is ``failed.kill-requested``.

        Returns:
            The same actions as ``request_kill`` on a token-less machine: an
            ``Emit(TokenKilled)`` when a copy was discarded, else nothing.
        """
        self._diagnostics = ()
        if self._token is None:
            return []
        return self._kill_locally()

    # -------------------------------------------------------------- transitions

    def _keyexchange_reply(self, reply: _Reply, code: int, now: datetime) -> list[Action]:
        """Route ``keyexchange``: to the token path, the password path, or a failure."""
        del reply  # this row reads only the code
        if code == _CODE_OK:
            self._public_key_failures = 0
            if self._token is not None:
                return self._request_key("token-auth", now)
            if self._password is None:
                return self._fail_pass(LoxoneTokenError(reason=ErrorReason.TOKEN_INVALID))
            self._state = AuthState.GET_KEY
            return [self._send("getkey2", command_builders.getkey2(self._encoded_user()))]
        if code == _CODE_UNAUTHORIZED:
            # The server refuses a key we fetched from it: connection class, never
            # auth class, and no in-pass retry of keyexchange (§2.5). Counting the
            # consecutive passes is what turns into the repair hint of §2.6.
            self._public_key_failures += 1
            error: LoxoneError = LoxoneConnectionError(
                "a key exchange was refused; the Miniserver public key is the suspect",
                reason=ErrorReason.PUBLIC_KEY_STALE,
                code=code,
            )
            return self._fail_pass(error)
        return self._fail_pass(LoxoneConnectionError(reason=ErrorReason.KEYEXCHANGE_REJECTED, code=code))

    def _token_key_reply(self, reply: _Reply, code: int, now: datetime) -> list[Action]:
        """Issue the command the fresh key was fetched for (§4.4a, ``token-key.200-*``)."""
        if code != _CODE_OK:
            return self._fail_pass(LoxoneConnectionError(reason=ErrorReason.KEY_REQUEST_REJECTED, code=code))
        key = _key_from_value(reply)
        if key is None or not _is_hex(key):
            # Same reading as a ``getkey2`` challenge that carries no decodable key
            # (§3.1a, §6.1): a key neither chain can decode is no usable key, and it
            # must not escape this machine as the ``ValueError`` of the hex decode.
            return self._fail_pass(_unusable_challenge())
        # Rows ``token-key.200-*`` store the instant with the *issued* key, so the
        # stamp belongs to this reply, not to the request that fetched it (§4.4a).
        self._key_issued_at = now
        token = self._token
        if token is None:  # pragma: no cover - no §4.10 transition holds TOKEN_KEY
            # without a token: every key request is issued for a purpose that needs
            # one. Kept because the transport hands this method a reply it did not
            # ask for, and a command with no token to hash would travel anyway.
            return self._fail_pass(LoxoneConnectionError(reason=ErrorReason.TOKEN_COMMAND_REFUSED))
        purpose = self._purpose or _PRE_AUTH_PURPOSE
        word = _PURPOSE_COMMAND[purpose]
        command = _PURPOSE_BUILDER[purpose](crypto.hmac_hex(token.hash_alg, key, token.token), self._encoded_user())
        actions: list[Action] = [self._send(word, command, pre_auth=purpose == _PRE_AUTH_PURPOSE)]
        # ``stale_key_retry_used`` is deliberately **not** touched here: it describes
        # the command chain, and the re-issued command is still that chain, so the
        # second ``401`` on it finds the retry spent and drops the token (§4.7, and
        # §4.10's counter rule: a fresh chain clears the flag, spending it sets it).
        if purpose == "kill":
            self._state = AuthState.IDLE
            self._purpose = None
            return [*actions, *self._kill_locally()]
        self._state = AuthState.REFRESHING if purpose == "refresh" else AuthState.TOKEN_CHECK
        return actions

    def _token_check_reply(self, reply: _Reply, code: int, now: datetime) -> list[Action]:
        """Route the reply of ``authwithtoken`` or ``checktoken`` (§4.5, §4.7)."""
        failure = self._token_command_failure(code, now)
        if failure is not None:
            return failure
        if code != _CODE_OK:
            return self._fail_pass(LoxoneConnectionError(reason=ErrorReason.TOKEN_COMMAND_REFUSED, code=code))
        value = reply.value if isinstance(reply, LLResponse) else None
        word = _PURPOSE_COMMAND.get(self._purpose or _PRE_AUTH_PURPOSE, "")
        renewing = self._purpose == _PRE_AUTH_PURPOSE
        self._purpose = None
        # The transition itself belongs to :meth:`_enter_authenticated`, so a row that
        # enters ``AUTHENTICATED`` cannot forget the ``Authenticated`` event that ends
        # it (§4.10 Outputs, owner ruling 2026-11-08).
        if not isinstance(value, Mapping) or not value:
            # The bare-JSON-string variant of ``authwithtoken``: an accepted [I]
            # shape (LC-F.6-1) that carries nothing, so the stored expiry stands
            # and the next refresh point is computed from it (§4.5, §4.6). The
            # one reply shape that renews with a *string* value is ``checktoken``
            # (row ``token-check.200-check``), and that is :meth:`_renew_from_reply`.
            self._schedule_refresh(now)
            return self._enter_authenticated(self._renew_from_reply(value, word=word))
        self._store_reply_fields(value, now=now)
        if "validUntil" in value:
            self._schedule_refresh(now)
        else:
            # Keep the stored expiry (§4.5) and the unknown-lifespan delay (§4.6) [P].
            self._next_refresh = now + TOKEN_REFRESH_MIN_DELAY
        if renewing:
            self._surface_weak_password()
        return self._enter_authenticated(self._renew_from_reply(value, word=word))

    def _renew_from_reply(self, value: object, *, word: str) -> list[Action]:
        """Adopt a token text the reply handed back, and say so (§4.5, §4.6).

        Two shapes carry a new token text: the object value's own ``token``
        field, and — for ``checktoken`` alone — a plain string value that reads
        as a JWT, the renewal path of row ``token-check.200-check``.
        Whether that string shape ever appears is **LC-F.7-3**, so it is reached
        only through :func:`_jwt_text`, the named helper for the reading.

        ``TokenChanged`` fires **only when the text actually changed**: a
        re-authentication on the token already held persists nothing and must not
        look like a rotation (§4.5) [P]. Nothing is emitted for
        ``authwithtoken``'s bare-string variant for the same reason — the text it
        repeats is the one already stored (§4.5's third bullet). Either way the row
        that enters ``AUTHENTICATED`` still ends with ``Authenticated``, which
        :meth:`_enter_authenticated` appends after this list (§4.10).
        """
        text: str | None = None
        if isinstance(value, Mapping):
            supplied = value.get("token")
            text = supplied if isinstance(supplied, str) and supplied else None
        elif isinstance(value, str) and word == "checktoken":
            text = _jwt_text(value)
        token = self._token
        if text is None or token is None or text == token.token:
            return []
        self._token = replace(token, token=text)
        return [Emit(event=TokenChanged(token=self._token.to_data()))]

    def _get_key_reply(self, reply: _Reply, code: int, now: datetime) -> list[Action]:
        """Hash with the challenge and send ``getjwt`` (§3.2, ``get-key.200``)."""
        del now  # the login chain of §3.2 reads no instant
        if self._password is None:
            return self._fail_pass(LoxoneTokenError(reason=ErrorReason.TOKEN_INVALID))
        if code != _CODE_OK:
            return self._fail_pass(LoxoneConnectionError(reason=ErrorReason.KEY_REQUEST_REJECTED, code=code))
        if not isinstance(reply, LLResponse):  # pragma: no cover - §7.4 routes by the
            # control echo, and only an LL reply has one: a bare-JSON reply is read as
            # ``authwithtoken`` and never reaches this row. The challenge has to come
            # from a route-bearing reply, so there is nothing to parse here otherwise.
            return self._note("reply-in-wrong-state")
        try:
            challenge = parse_key_salt(reply)
        except LoxoneUnsupportedError as exc:
            # hash-alg-unsupported: a firmware fact, so no re-authentication
            # prompt (§3.1a, §8.4). It is returned, never raised past the machine.
            return self._fail_pass(exc)
        except LoxoneProtocolError as exc:
            # §8 keeps the class the failure arrived with: a reply whose key or salt
            # cannot be read is a protocol failure, and re-wrapping it as a connection
            # error would tell the consumer the socket failed when the bytes did not.
            return self._fail_pass(exc)
        self._hash_alg = challenge.hash_alg
        password_hash = crypto.user_password_hash(challenge.hash_alg, self._password, challenge.salt)
        login_hash = crypto.hmac_hex(challenge.hash_alg, challenge.key, f"{self._user}:{password_hash}")
        self._state = AuthState.ACQUIRING
        return [
            self._send(
                "getjwt",
                command_builders.getjwt(
                    login_hash,
                    self._encoded_user(),
                    self._permission,
                    self._client_uuid,
                    # The client description is a path segment too, so it is escaped
                    # here rather than shipped raw; §10 spells the shipped value
                    # "aioloxone" (owner ruling 2026-11-08), which is what
                    # ``const.CLIENT_INFO`` carries and ``vectors/auth-machine.json``
                    # pins in the ``get-key.200`` rows.
                    command_builders.percent_encode_credential(self._client_info),
                ),
            )
        ]

    def _acquire_reply(self, reply: _Reply, code: int, now: datetime) -> list[Action]:
        """Store the token ``getjwt`` granted, or fail as its code says (§4.1, §8.2)."""
        if code == _CODE_UNAUTHORIZED:
            # A 401 during a password login is the password itself: the password
            # error, never the token error (§4.7, §3.4's mis-cased-user trap).
            return self._fail_pass(LoxoneInvalidCredentialsError(reason=ErrorReason.CREDENTIALS_REJECTED, code=code))
        if code == _CODE_FORBIDDEN:
            return self._fail_pass(LoxoneAuthError(reason=ErrorReason.TOKEN_RIGHTS_DENIED, code=code))
        if code == _CODE_AUTH_DEADLINE:
            return self._fail_pass(LoxoneConnectionError(reason=ErrorReason.AUTH_DEADLINE, code=code))
        if code != _CODE_OK:
            return self._fail_pass(LoxoneConnectionError(reason=ErrorReason.TOKEN_ACQUISITION_REFUSED, code=code))
        value = reply.value if isinstance(reply, LLResponse) else None
        if not isinstance(value, Mapping) or not value.get("token"):
            return self._fail_pass(LoxoneProtocolError(reason=ErrorReason.SALT_UNUSABLE))
        self._store_new_token(value, now=now)
        self._purpose = None
        self._schedule_refresh(now)
        self._surface_weak_password()
        # A fresh acquisition always changes the token text, so the event is
        # unconditional here (§4.1, §4.6); ``Authenticated`` follows it, last (§4.10).
        token = self._token
        return self._enter_authenticated([Emit(event=TokenChanged(token=token.to_data()))] if token is not None else [])

    def _refresh_reply(self, reply: _Reply, code: int, now: datetime) -> list[Action]:
        """Route the reply of ``refreshjwt`` (§4.6 and §4.7 are one rule, not two)."""
        failure = self._token_command_failure(code, now)
        if failure is not None:
            return failure
        value = reply.value if isinstance(reply, LLResponse) else None
        if code != _CODE_OK or not isinstance(value, Mapping) or not value.get("token"):
            return self._refresh_failed(code=code, now=now)
        self._store_new_token(value, now=now)
        self._refresh_failures = 0  # the only reset of the per-session counter (T-70)
        self._purpose = None
        self._schedule_refresh(now)
        self._surface_weak_password()
        # The rotation first, the session event last (§4.5, §4.10 Outputs).
        token = self._token
        return self._enter_authenticated([Emit(event=TokenChanged(token=token.to_data()))] if token is not None else [])

    def _token_command_failure(self, code: int, now: datetime) -> list[Action] | None:
        """Return the §4.7 dead-token and fatal rows, shared by both token commands.

        ``None`` means the code is none of those rows and the caller routes the
        success and retryable codes of its own command. §4.7 is one table for
        ``authwithtoken``, ``checktoken`` and ``refreshjwt``; §4.6 must not
        contradict it (review F-1).
        """
        if code == _CODE_UNAUTHORIZED and not self._stale_retry_used:
            # Read as *the one-time key expired, not the token*: a fresh key, the
            # same command retried once, the token kept — whatever the age of the
            # key the hash used (§4.4a, T-28; LC-F.7-1 watches this hold).
            self._stale_retry_used = True
            return self._request_key(self._purpose or _PRE_AUTH_PURPOSE, now, retry=True)
        if code in (_CODE_UNAUTHORIZED, _CODE_INVALID_TOKEN):
            return self._drop_token_and_login(code)
        if code == _CODE_USER_DISABLED:
            # A user fact, not a token fact: the token is kept (dropping helps
            # nobody), the pass is over, never retried, and the mapping is
            # identical to close 4006 (T-31, §8.4).
            return self._fail_pass(LoxoneUserDisabledError(reason=ErrorReason.USER_DISABLED, code=code))
        return None

    def _drop_token_and_login(self, code: int) -> list[Action]:
        """Drop a dead token locally — never kill — and start the one login (§4.7)."""
        self._recorded_error = LoxoneTokenError(reason=ErrorReason.TOKEN_INVALID, code=code)
        self._token = None
        self._next_refresh = None
        if self._password is None:
            return self._fail_pass(self._recorded_error)
        self._password_logins += 1
        self._state = AuthState.GET_KEY
        self._purpose = None
        # The recorded error is not raised past the machine: a fallback login that
        # heals the dead token is not the user's problem (§8.4 row token-invalid).
        return [self._send("getkey2", command_builders.getkey2(self._encoded_user()))]

    def _close(self, code: int | None) -> list[Action]:
        """Route a close: fatal for ``4003``/``4006`` in any state, else ``IDLE``.

        A close during a refresh also counts one failure and can be the failure that
        exhausts the §4.6 limit, which fails the attempt instead of returning to
        ``IDLE``.
        """
        self._diagnostics = ()
        reason = _FATAL_CLOSE_CODES.get(code) if code is not None else None
        if reason is not None:
            error: LoxoneError = (
                LoxoneUserBlockedError(reason=reason, code=code)
                if reason == ErrorReason.USER_BLOCKED
                else LoxoneUserDisabledError(reason=reason, code=code)
            )
            return self._fail_pass(error)
        if self._state in (AuthState.IDLE, AuthState.FAILED):
            # Rows ``idle.*`` and ``failed.any-other`` own these: a close with
            # nothing outstanding changes neither the token nor the state.
            return self._note("input-in-wrong-state")
        counting = self._state is AuthState.REFRESHING
        if counting:
            self._refresh_failures += 1
        self._state = AuthState.IDLE
        self._purpose = None
        self._next_refresh = None
        # The token is kept in every non-fatal close (§4.10's ``*.close`` rows); a
        # close during a refresh additionally counts one failure (§4.6).
        if not counting or not self._refresh_exhausted():
            return [Fail(error=LoxoneConnectionError(reason=ErrorReason.CONNECTION_LOST, close_code=code))]
        # The close ended the third counted attempt, so row
        # ``refreshing.failures-exhausted`` outranks ``refreshing.fail-close``: §4.6
        # counts a close exactly as it counts a timeout or a refused code, and after
        # ``TOKEN_REFRESH_MAX_FAILURES`` of them the attempt fails with the token
        # still kept. The reason is the exhausted one, not ``connection-lost``,
        # because the transport maps the exhausted word to ``RECONNECTING`` (T-70).
        self._state = AuthState.FAILED
        return [Fail(error=LoxoneConnectionError(reason=ErrorReason.TOKEN_REFRESH_FAILED, close_code=code))]

    def _refresh_failed(self, *, code: int | None, now: datetime) -> list[Action]:
        """Count one refresh failure; exhaust the limit or wait for the next point.

        Every kind in this branch — an answered code that says nothing about the
        token, a 200 that carried no token, a timeout — **keeps the stored token**
        (§4.6). At ``TOKEN_REFRESH_MAX_FAILURES`` the attempt fails with the token
        still kept, and the reason is ``token-refresh-failed`` whatever ended the
        last attempt: §4.6 names one reason for the exhausted line, because the
        transport maps *that* word to ``RECONNECTING`` and must never map a
        timeout-shaped end to ``AUTH_REQUIRED`` — an auth prompt would invite the
        user to destroy a working credential (rows ``refreshing.failures-exhausted``,
        §8.4).
        """
        self._refresh_failures += 1
        if not self._refresh_exhausted():
            # Rows ``refreshing.fail-reply`` and ``refreshing.fail-timeout``: the token
            # is kept, the next refresh point is recomputed and no error is handed to
            # the consumer — the connection is healthy, so a refresh that will be
            # retried is not an error to report (review F-1). The row still re-enters
            # ``AUTHENTICATED``, so it still ends with ``Authenticated`` (§4.10,
            # owner ruling 2026-11-08): the session is usable again right now.
            self._purpose = None
            self._schedule_refresh(now)
            return self._enter_authenticated()
        self._state = AuthState.FAILED
        self._purpose = None
        return [Fail(error=LoxoneConnectionError(reason=ErrorReason.TOKEN_REFRESH_FAILED, code=code))]

    def _refresh_exhausted(self) -> bool:
        """Return whether the counted refresh failures have reached the §4.6 limit."""
        return self._refresh_failures >= const.TOKEN_REFRESH_MAX_FAILURES

    def _enter_authenticated(self, actions: Sequence[Action] = ()) -> list[Action]:
        """Enter ``AUTHENTICATED`` and end the row with ``Authenticated`` (§4.10).

        Every row whose next state is ``AUTHENTICATED`` emits the field-less
        :class:`Authenticated` **exactly once**, as its **last** action, after any
        ``TokenChanged`` the same row emits [P — owner ruling 2026-11-08, §4.10
        *Outputs*]. The seven rows that do — reached from the five call sites above —
        are ``token-check.200-check``,
        ``token-check.200-auth-envelope``, ``token-check.200-auth-bare-string``,
        ``acquire.200``, ``refreshing.200`` and the two counted refresh failures
        ``refreshing.fail-reply`` / ``refreshing.fail-timeout``; the exhausted line
        ends in ``FAILED`` and emits nothing, and ``authenticated.stray-reply``
        never leaves ``AUTHENTICATED``, so it emits nothing either.

        The transition and the event are one helper so a row cannot move to the
        state without saying so, and cannot say so twice. The transport reads its
        "this pass is authenticated" fact from this action and from nothing else
        (transport spec §3.1, same owner ruling), which is why a row that enters the
        state without emitting it would leave the bootstrap stuck rather than merely
        quiet.
        """
        self._state = AuthState.AUTHENTICATED
        return [*actions, Emit(event=Authenticated())]

    # ------------------------------------------------------------- transition parts

    def _request_key(self, purpose: str, now: datetime, *, retry: bool = False) -> list[Action]:
        """Send the ``getkey`` that must immediately precede a token command (§4.4a).

        :attr:`key_issued_at` is **not** stamped here — and the instant the previous
        key left behind is **cleared** here. One rule reads the other way round
        nowhere: the stamp is written only by the ``token-key.200-*`` rows, the reply
        that actually carries a key, so a row that only asks for one describes no
        issued key and stores no instant (§4.4a, §4.10 *Counters* — owner ruling
        2026-11-08; the first-``401`` rows ``token-check.401-first`` and
        ``refreshing.401-first`` re-request a key and are pinned ``false`` by
        ``vectors/auth-machine.json``). Nothing reads the value either way: T-28
        retired the age gate, so this is diagnostic metadata only.

        A request that is *not* the spent-retry re-issue begins a new command chain,
        and the fresh-key retry flag is per chain, not per token (§4.7); a retry keeps
        the flag set so the second ``401`` on the re-issued command drops the token.
        """
        del now  # this row stores no instant: the issue stamp belongs to the key reply (§4.4a)
        self._key_issued_at = None  # the key this request asks for has not arrived (§4.4a)
        self._purpose = purpose
        self._state = AuthState.TOKEN_KEY
        if not retry:
            self._stale_retry_used = False
        return [self._send("getkey", command_builders.getkey(), pre_auth=purpose == _PRE_AUTH_PURPOSE)]

    def _send(self, word: str, command: str, *, pre_auth: bool = False) -> Send:
        """Build a :class:`Send`, taking ``encrypted`` from the §7.6 table."""
        form = command_builders.command_encryption_form(word, pre_auth=pre_auth)
        return Send(command=command, encrypted=form != "plain")

    def _fail_pass(self, error: LoxoneError) -> list[Action]:
        """End this attempt in ``FAILED`` with ``error`` (§4.10's ``*.fail`` rows)."""
        self._state = AuthState.FAILED
        self._purpose = None
        return [Fail(error=error)]

    def _store_reply_fields(self, value: Mapping[str, object], *, now: datetime) -> None:
        """Refresh the held token's expiry, rights and weak-password flag (§4.5)."""
        if self._token is None:  # pragma: no cover - the states whose reply carries
            # these fields (TOKEN_CHECK, REFRESHING) are entered by sending a token
            # command, and no §4.10 row drops the token while one is outstanding.
            return
        rights = value.get("tokenRights")
        unsecure = value.get("unsecurePass")
        token = self._token
        self._token = Token(
            token=token.token,
            key=token.key,
            valid_until=_loxone_instant(value["validUntil"], now) if "validUntil" in value else token.valid_until,
            rights=token.rights if rights is None else _as_int(rights),
            unsecure_password=token.unsecure_password if unsecure is None else bool(unsecure),
            hash_alg=token.hash_alg,
        )
        if unsecure is not None:
            self._weak_password = bool(unsecure)

    def _store_new_token(self, value: Mapping[str, object], *, now: datetime) -> None:
        """Store the record a ``getjwt`` or ``refreshjwt`` reply granted (§4.1, §9.2)."""
        previous = self._token
        rights = value.get("tokenRights")
        unsecure = value.get("unsecurePass")
        key = value.get("key")
        hash_alg = self._hash_alg if previous is None else previous.hash_alg
        self._token = Token(
            token=str(value["token"]),
            key="" if not isinstance(key, str) else key,
            valid_until=_loxone_instant(value.get("validUntil"), now),
            rights=(previous.rights if previous is not None else None) if rights is None else _as_int(rights),
            unsecure_password=bool(unsecure),
            hash_alg=hash_alg,
        )
        self._hash_alg = hash_alg
        self._weak_password = bool(unsecure)

    def _surface_weak_password(self) -> None:
        """Surface the weak-password warning the reply flagged (§4.1, §4.5).

        ``unsecurePass`` is a **flag, not a credential** [D v16 p. 30] and a true
        value is a prominent warning; it is a state read, so it needs no event of
        its own in the contract's union, and it carries no secret (§9.1).
        """
        if self._weak_password:
            self._weak_password_reported = True

    def _schedule_refresh(self, now: datetime) -> None:
        """Recompute the refresh point from the stored token (§4.6)."""
        if self._token is None:  # pragma: no cover - every caller of this is a row
            # that has just stored or kept a token; with no token there is no point to
            # compute, and clearing it is the only honest answer (§4.6).
            self._next_refresh = None
            return
        self._next_refresh = now + refresh_delay(self._token.remaining(now))

    def _adopt(self, token: Token) -> None:
        """Take a token from the transport as the token of this pass (§4.4)."""
        self._token = token
        self._hash_alg = token.hash_alg
        self._weak_password = token.unsecure_password

    def _kill_locally(self) -> list[Action]:
        """Discard the local token copy and emit :class:`TokenKilled` (§4.8)."""
        self._token = None
        self._next_refresh = None
        self._purpose = None
        return [Emit(event=TokenKilled())]

    def _reset_pass(self) -> None:
        """Clear the per-pass counters and the outstanding-command state (§4.10)."""
        self._purpose = None
        self._stale_retry_used = False
        self._password_logins = 0
        self._key_issued_at = None
        self._diagnostics = ()

    def _firmware_refusal(self) -> LoxoneUnsupportedError | None:
        """Return the unsupported error when the reported firmware is below 10.2 (§4.9).

        ``None`` firmware information cannot prove a floor breach, so it proceeds;
        the floor is this library's decision and the transport reports it from the
        bootstrap version field (``jdev/cfg/apiKey``) before the socket opens.
        """
        version = self._firmware_version
        floor = const.JSON_WEB_MIN_FIRMWARE
        if version is None or version >= floor:
            return None
        text = ".".join(str(part) for part in version)
        message = (
            f"firmware {text} cannot acquire a token over this websocket; "
            f"{'.'.join(str(part) for part in floor)} is the floor"
        )
        return LoxoneUnsupportedError(ErrorReason.FIRMWARE_BELOW_FLOOR, message)

    def _encoded_user(self) -> str:
        """Return this user name as a path argument — encoded exactly once (§3.5)."""
        return command_builders.percent_encode_credential(self._user)

    def _expected_word(self) -> str | None:
        """Return the command word the current state waits for, if any."""
        if self._state is AuthState.TOKEN_CHECK:
            return _PURPOSE_COMMAND.get(self._purpose or _PRE_AUTH_PURPOSE)
        return _STATE_COMMAND.get(self._state)

    def _note(self, reason: str) -> list[Action]:
        """Record one diagnostic and change nothing (§4.10)."""
        self._diagnostics = (reason,)
        return []


#: The states in which a command is outstanding, so a timeout is their failure.
_WAITING_STATES: Final[frozenset[AuthState]] = frozenset(
    {
        AuthState.KEY_EXCHANGE,
        AuthState.TOKEN_KEY,
        AuthState.TOKEN_CHECK,
        AuthState.GET_KEY,
        AuthState.ACQUIRING,
    }
)


def _classify_reply(reply: _Reply) -> tuple[str | None, int, str | None]:
    """Return ``(word, code, diagnostic)`` for one parsed reply (§7.4, §7.5).

    A bare-JSON reply is classified by the parser's own auth-token flag: the
    machine consumes the bare-string ``authwithtoken`` variant but must not
    *require* it (§4.5, **LC-F.6-1**). An HTML error body carries no route and the
    transport resolves it through its own queue (protocol spec §6.7), so this
    machine has no HTML-error rule. An echo that addresses no command is
    ``unroutable-control`` — transport §4.2's unsolicited-reply diagnostic, never a
    silent drop (§7.4 step 5).
    """
    if isinstance(reply, LLResponse):
        try:
            return command_builders.command_word_of_control(reply.control), reply.code, None
        except LoxoneProtocolError:
            return None, 0, "unroutable-control"
    if isinstance(reply, BareJson):
        return ("authwithtoken" if reply.is_auth_token else None), 200, None
    return None, 0, "reply-in-wrong-state"


def _key_from_value(reply: _Reply) -> str | None:
    """Return the key a ``getkey`` reply carries, in whichever shape it arrives.

    Whether that reply is a bare string or an object is unpinned here —
    **LC-F.7-3** — so both shapes are read, and the answer is a key or nothing.
    The key never enters a message, a ``repr`` or a diagnostic (§9.1).
    """
    # The interface fixes ``LLResponse.value`` as ``str | Mapping[str, Any]``, so these
    # are the two shapes a parsed reply can carry and the two §7.4 leaves open
    # (**LC-F.7-3**). Anything that is not a readable key answers no key — never the
    # empty string, which would hash a credential against nothing (§9.1).
    value = reply.value if isinstance(reply, LLResponse) else None
    if isinstance(value, str):
        return value or None
    carried = value.get("key") if isinstance(value, Mapping) else None
    return carried if isinstance(carried, str) and carried else None


def _loxone_instant(value: object, now: datetime) -> datetime:
    """Convert a reply's seconds-since-2009 ``validUntil`` field (§4.1, §4.6).

    A value that is missing or not a number means an **unknown lifespan**, and
    §4.6 gives it the named minimum refresh delay: this represents it as ``now``,
    so :func:`refresh_delay` sees a non-positive remaining lifetime and answers the
    minimum. The UTC reading of the base is **[I]** and **LC-G.11-1** settles it,
    and the field is read as the unsigned count of seconds it describes (protocol
    spec §9.3).
    """
    if isinstance(value, bool) or not isinstance(value, int | float):
        return now
    if isinstance(value, float) and not math.isfinite(value):
        return now
    try:
        return loxone_time_from_2009_epoch(int(value))
    except (ValueError, OverflowError):
        return now


def _as_int(value: object) -> int:
    """Return ``value`` as the integer the reply gives (§9.2, T-32), 0 when it is not."""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        try:
            return int(value)
        except (ValueError, OverflowError):
            pass
    return 0


@dataclass(frozen=True, slots=True, kw_only=True)
class SecuredRequest:
    """A queued state change for a control flagged *secured* (§6.4).

    [P] The action and code are omitted from repr and marked in shareable payloads (§9.1).
    The queue stores *requests*, never half-built commands, because the hash
    exists only once the salt reply lands. ``code`` is the visualisation password
    — the *handle* the queue holds for it — and carries ``repr=False``: the
    password belongs to the **user** while the *secured* flag belongs to the
    control [R — the Config reverse-engineering note on secured controls,
    sections 1 and 3], and it never appears in a ``repr``, a log or an error.
    """

    uuid: str
    action: str = field(repr=False)
    code: str = field(repr=False)
    created: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class SecuredCommandExpired:
    """One queued request will not be sent, with the §6.4 reason.

    ``expired`` is the safety rule — a gate must not act long after the user gave
    up; ``salt-rejected`` and ``salt-unusable`` are the salt reply's own failure,
    which lands on **its entry only** and never on the queue.
    """

    request: SecuredRequest
    reason: ErrorReason | Literal["expired"]


type SecuredOutcome = Send | SecuredCommandExpired


class SecuredCommandQueue:
    """The secured-command FIFO rules of §6.4 — protocol behaviour, sans-I/O.

    The transport owns the socket and the ``getvisusalt`` request; this class owns
    the *rules*: one round-trip per command, **exactly one reply releases exactly
    one entry**, no late commands, and one entry's failure never fails the queue.
    Draining several entries on one reply is a named historical defect — a failed
    "open gate" replayed later as a "disarm" — so it fails a conformance test
    (:meth:`on_visusalt` takes one entry, structurally).
    """

    def __init__(self, timeout: timedelta = timedelta(seconds=const.SECURED_COMMAND_TIMEOUT)) -> None:
        """Set the no-late-commands bound: an entry at or past ``timeout`` is dropped (§6.4)."""
        self._timeout = timeout
        self._requests: list[SecuredRequest] = []

    def __len__(self) -> int:
        """Return how many requests are queued."""
        return len(self._requests)

    @property
    def pending(self) -> tuple[SecuredRequest, ...]:
        """Return the queued requests in send order (oldest first)."""
        return tuple(self._requests)

    def push(self, request: SecuredRequest) -> None:
        """Queue one state change (§6.4).

        Nothing is sent and no salt is fetched here: the transport pushes, then
        asks for a salt, and this queue releases one entry per salt reply.
        """
        self._requests.append(request)

    def clear(self) -> list[SecuredRequest]:
        """Empty the queue and return what it held (a disconnect drops the lot)."""
        dropped = list(self._requests)
        self._requests.clear()
        return dropped

    def on_visusalt(self, reply: LLResponse, now: datetime) -> list[SecuredOutcome]:
        """Release at most one queued entry against one ``getvisusalt`` reply (§6.1, §6.4).

        The head of the FIFO is the entry the round-trip belongs to; two
        outstanding commands sharing one correlation key resolve in send order
        (§7.4a). A reply that arrives with nothing queued releases nothing —
        draining a later entry on an earlier reply is precisely the defect this
        method cannot express.

        The chain is the document's own five steps (§6.1):
        ``visuHash = UPPER(hashAlg("{visuPassword}:{salt}"))`` then
        ``secHash = HMAC-{hashAlg}(key = bytes.fromhex(key), msg = visuHash)`` —
        note the HMAC message is the **bare** hash, unlike the login chain's
        ``user:hash`` [D v16 p. 14]. The built ``ios`` command rides ``enc``
        (§7.6): the secret is the hash in the request and the reply is a state
        value, not a credential.
        """
        if not self._requests:
            return []
        request = self._requests.pop(0)
        if now - request.created >= self._timeout:
            return [SecuredCommandExpired(request=request, reason="expired")]
        if reply.code != _CODE_OK:
            return [SecuredCommandExpired(request=request, reason=ErrorReason.SALT_REJECTED)]
        try:
            challenge = parse_key_salt(reply)
        except (LoxoneProtocolError, LoxoneAuthError):
            return [SecuredCommandExpired(request=request, reason=ErrorReason.SALT_UNUSABLE)]
        visu_hash = crypto.user_password_hash(challenge.hash_alg, request.code, challenge.salt)
        secured_hash = crypto.hmac_hex(challenge.hash_alg, challenge.key, visu_hash)
        command = command_builders.ios(secured_hash, request.uuid, request.action)
        return [Send(command=command, encrypted=True)]


def secured_reply_failure(reply: LLResponse) -> LoxoneSecuredCodeError | None:
    """Return the secured-password error for an ``ios`` reply, or ``None`` (§6.2).

    ``Code 500`` means the **visualisation** password was wrong — a different
    password than the login password, so the session stays authenticated and this
    is never an auth-required condition (§8.4). ``Code 200`` means the password was
    right and the command executed, and still proves nothing about the actuator
    state: read it back [O].
    """
    if reply.code != _CODE_SECURED_PASSWORD_WRONG:
        return None
    return LoxoneSecuredCodeError()
