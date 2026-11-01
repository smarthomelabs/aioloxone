"""Token/auth state machine, token type and secured-command queue (WP-A.4).

Sans-I/O: inputs are parsed LL replies, close events and an injected
clock; outputs are commands to send, events to emit and failures. The
state diagram, wire forms and evidence tags live in
``docs/protocol/auth.md`` — this docstring only states the contract.

Policy adopted from R4 §5 M11 / §6.1 (differences from the fork are
listed in ``docs/decisions/A.4-refresh-and-kill.md``):

* ``checktoken`` at connect instead of a blind refresh [D p. 31-32].
* refresh at ``min(0.9 * remaining, 1 day)`` :func:`refresh_delay` [X].
* a token is killed only on explicit removal (:meth:`AuthMachine
  .request_kill`), never after a failed refresh [X/policy].
* ``477`` (invalid token, lxcommunicator [X], open live check LC-A.2-1)
  is treated exactly like ``401``: drop the token, log in with the
  password once; a rejected password login raises
  :class:`~aioloxone.errors.LoxoneInvalidCredentialsError`.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum, auto

from aioloxone.contract import TokenChanged, TokenData
from aioloxone.errors import (
    LoxoneAuthError,
    LoxoneError,
    LoxoneInvalidCredentialsError,
    LoxoneProtocolError,
    LoxoneSecuredCodeError,
    LoxoneTokenError,
)
from aioloxone.protocol import commands
from aioloxone.protocol.const import (
    CLIENT_INFO,
    CLIENT_UUID,
    JSON_WEB_MIN_FIRMWARE,
    MAX_REFRESH_DELAY,
    SECURED_COMMAND_TIMEOUT,
    TOKEN_PERMISSION,
    TOKEN_REFRESH_MAX_FAILURES,
    TOKEN_REUSE_MIN_SECONDS,
)
from aioloxone.protocol.crypto import HashAlg, hmac_hex, strip_salt_prefix, user_password_hash
from aioloxone.protocol.ll import BareJson, HtmlError, LLResponse, ParsedReply
from aioloxone.protocol.timebase import from_loxone_utc, loxone_time_to_2009_epoch

__all__ = [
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

#: LL codes that mean "this worked" on auth endpoints. 0 appears on some
#: (fork ``connection.py:648`` treats ``None/0/200`` as ok) [O].
_OK_CODES = frozenset({0, 200})

#: 401 unauthorised [D p. 34] and 477 invalid token [X, lxcommunicator —
#: open live check LC-A.2-1]: both drop the token and re-login with the
#: password (LC-A.2-1 policy carried from A.2).
_TOKEN_DEAD_CODES = frozenset({401, 477})

#: Commands the machine routes replies by; mirrors
#: :data:`aioloxone.protocol.ll.AUTH_COMMANDS` plus ``keyexchange``.
_COMMAND_WORDS = frozenset(
    {
        "keyexchange",
        "getkey",
        "getkey2",
        "getvisusalt",
        "getjwt",
        "gettoken",
        "refreshjwt",
        "refreshtoken",
        "checktoken",
        "authwithtoken",
        "killtoken",
    }
)


class AuthState(StrEnum):
    """Machine states; the diagram with evidence is ``docs/protocol/auth.md``."""

    IDLE = "idle"
    KEY_EXCHANGE = "key_exchange"
    TOKEN_CHECK = auto()
    GET_KEY = "get_key"
    AUTHENTICATED = "authenticated"
    REFRESHING = "refreshing"
    FAILED = "failed"


@dataclass(frozen=True, slots=True, kw_only=True)
class Token:
    """An issued token with everything needed to use and refresh it. [D p. 30].

    ``valid_until`` is the ``validUntil`` field converted from seconds
    since 2009-01-01 UTC [D p. 30] via the single timebase helper.
    ``key`` is the ``key`` the same response ships ("can be used for
    subsequent commands, just like a getkey-Result" [D p. 30]); it is a
    secret and is **not** part of the persisted :class:`TokenData` —
    after a reload the machine re-requests a key with ``getkey2``, like
    the fork [O].
    """

    token: str = field(repr=False)
    key: str = field(repr=False, default="")
    valid_until: datetime
    rights: int = 0
    unsecure_password: bool = False
    hash_alg: HashAlg = HashAlg.SHA1

    def __repr__(self) -> str:
        """Secret-free representation."""
        return (
            f"Token(token='***', valid_until={self.valid_until!r}, "
            f"rights={self.rights!r}, unsecure_password={self.unsecure_password!r}, "
            f"hash_alg={self.hash_alg!r})"
        )

    __str__ = __repr__

    def to_data(self) -> TokenData:
        """Project to the persistable contract shape (drops key/rights)."""
        return TokenData(
            token=self.token,
            valid_until=loxone_time_to_2009_epoch(self.valid_until),
            hash_alg=self.hash_alg.value,
            unsecure_password=self.unsecure_password,
        )

    @classmethod
    def from_data(cls, data: TokenData) -> Token:
        """Rebuild a persisted :class:`TokenData`; the key must be re-earned."""
        return cls(
            token=data.token,
            valid_until=from_loxone_utc(data.valid_until),
            hash_alg=HashAlg.parse(data.hash_alg),
            unsecure_password=data.unsecure_password,
        )

    def remaining(self, now: datetime) -> timedelta:
        """Time until expiry (may be negative)."""
        return self.valid_until - now


@dataclass(frozen=True, slots=True, kw_only=True)
class KeySalt:
    """A ``getkey2``/``getvisusalt`` challenge: ``{key, salt, hashAlg}``. [D].

    The salt is a nonce — never cache it, never reuse it [O]. Both
    fields are secrets and stay out of the ``repr``.
    """

    key: str = field(repr=False)
    salt: str = field(repr=False)
    hash_alg: HashAlg = HashAlg.SHA1

    def __repr__(self) -> str:
        """Secret-free representation."""
        return f"KeySalt(key='***', salt='***', hash_alg={self.hash_alg!r})"

    __str__ = __repr__


@dataclass(frozen=True, slots=True, kw_only=True)
class Send:
    """Action: put ``command`` on the socket (the transport encrypts)."""

    command: str
    encrypted: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Emit:
    """Action: hand ``event`` to the session's subscribers."""

    event: AuthEvent


@dataclass(frozen=True, slots=True, kw_only=True)
class Fail:
    """Action: the attempt ended in ``error``; the transport stops here."""

    error: LoxoneError


@dataclass(frozen=True, slots=True, kw_only=True)
class Authenticated:
    """Event: the socket is authenticated — A.6 may bootstrap the session."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenKilled:
    """Event: the explicit kill we asked for was answered — forget the token.

    Emitted on *any* answer to our ``killtoken``: the copy we persisted
    is worthless to us either way (the token was killed, was already
    dead, or the hash form did not take — F#12 stays the open question).
    """


#: Events the machine emits. ``TokenChanged`` is the contract event A.7
#: persists; the others are session-internal lifecycle markers.
type AuthEvent = TokenChanged | Authenticated | TokenKilled

#: Whatever ``on_reply``/``on_tick``/``start``/``request_kill`` return.
type Action = Send | Emit | Fail


def refresh_delay(remaining: timedelta) -> timedelta:
    """When to refresh: ``min(0.9 * remaining, 1 day)`` after ``now``. [X].

    lxcommunicator's rule (R4 §5 M11 / §6.1); the fork instead waited
    half the lifetime. An already-expired (or missing) validity returns
    zero — refresh right away. The named helper is the single tuning
    knob; live check LC-A.4-1 observes the resulting refresh times.
    """
    if remaining <= timedelta(0):
        return timedelta(0)
    return min(remaining * 0.9, timedelta(seconds=MAX_REFRESH_DELAY))


def parse_key_salt(reply: LLResponse) -> KeySalt:
    """Extract the ``{key, salt, hashAlg}`` object from a challenge reply. [D/O].

    ``getkey2``/``getvisusalt`` answer lowercase ``code`` with an object
    ``value`` [O] (:class:`~aioloxone.protocol.ll.LLResponse` already
    parsed it). A missing ``hashAlg`` means SHA1 [O, #498]; an empty key
    or salt is the fork's hard error (``connection.py:2200-2203``).
    """
    value = reply.value
    if not isinstance(value, dict):
        msg = "challenge reply has no object value"
        raise LoxoneProtocolError(msg, reason="auth-value")
    key = str(value.get("key", ""))
    salt = str(value.get("salt", ""))
    if not key or not salt:
        msg = "challenge reply is missing key or salt"
        raise LoxoneProtocolError(msg, reason="auth-value")
    raw_alg = value.get("hashAlg")
    return KeySalt(key=key, salt=salt, hash_alg=HashAlg.parse(str(raw_alg) if raw_alg else None))


def unknown_user_suspected(first: KeySalt, second: KeySalt) -> bool:
    """Whether two consecutive challenges say "this user does not exist". [O].

    ``getkey2``/``getvisusalt`` never reject an unknown or mis-cased user
    — they fabricate a salt and the failure only shows later as a
    wrong-password 401, which would wrongly open a reauth flow after a
    *username* problem (R4 §2.5 pitfall; skill reference "Pitfall").
    Discriminator: two calls in a row; a changing salt **and** SHA256 on
    both means the user is unknown [O]. The machine does **not** call
    this on its own — the config flow (B.4) may, hence the named helper.
    """
    return first.salt != second.salt and first.hash_alg is HashAlg.SHA256 and second.hash_alg is HashAlg.SHA256


def _parse_token(reply: LLResponse, hash_alg: HashAlg) -> Token:
    """Build a :class:`Token` from a ``getjwt``/``refreshjwt`` value. [D p. 30]."""
    value = reply.value
    if not isinstance(value, dict):
        msg = "token reply has no object value"
        raise LoxoneTokenError(msg)
    raw = value.get("token", "")
    token = str(raw)
    if not token:
        # the 401 reply carries an empty token; the fork swallowed it (API-13)
        msg = "Miniserver returned an empty token"
        raise LoxoneTokenError(msg)
    valid_until = from_loxone_utc(int(value.get("validUntil", 0)))
    rights = int(value.get("tokenRights", 0))
    unsecure = bool(value.get("unsecurePass", False))
    return Token(
        token=token,
        key=str(value.get("key", "")),
        valid_until=valid_until,
        rights=rights,
        unsecure_password=unsecure,
        hash_alg=hash_alg,
    )


class AuthMachine:
    """Token login, reuse, refresh and kill as an explicit state machine.

    Feed it :meth:`start`, every auth reply via :meth:`on_reply`, the
    clock via :meth:`on_tick` and socket lifecycle via :meth:`on_close`;
    it returns the :data:`Action` list the transport must perform, in
    order. The machine never touches a socket, a clock or a log.

    One machine spans reconnects: :meth:`start` runs per connection, the
    refresh-failure counter survives them (it is surfaced, never used to
    kill a token).
    """

    def __init__(  # noqa: PLR0913 - full auth config in one place
        self,
        *,
        user: str,
        password: str,
        firmware_version: tuple[int, ...] | None = None,
        permission: int = TOKEN_PERMISSION,
        client_uuid: str = CLIENT_UUID,
        client_info: str = CLIENT_INFO,
    ) -> None:
        """Store secret-bearing config (user/password never leave via repr).

        ``firmware_version`` decides the refresh command: below
        :data:`~aioloxone.protocol.const.JSON_WEB_MIN_FIRMWARE` the
        legacy ``refreshtoken/`` is used [D]; ``None`` (unknown) is taken
        as modern firmware — every device the library supports in
        practice runs ≥ 10.2 [I].
        """
        self._user = user
        self._password = password
        self._legacy_refresh = firmware_version is not None and firmware_version < JSON_WEB_MIN_FIRMWARE
        self._permission = permission
        self._client_uuid = client_uuid
        self._client_info = client_info
        self._state = AuthState.IDLE
        self._token: Token | None = None
        self._key: str = ""  # HMAC key from the latest getkey2 reply (secret)
        self._hash_alg: HashAlg = HashAlg.SHA1  # [O] per response, from the challenge
        self._token_hash: str | None = None
        self._refresh_failures = 0
        self._next_refresh: datetime | None = None
        self._pending_kill = False

    def __repr__(self) -> str:
        """Secret-free representation — the user name is a secret too (rule 2)."""
        return f"AuthMachine(user='***', state={self._state!r}, token={self._token!r})"

    __str__ = __repr__

    @property
    def state(self) -> AuthState:
        """Current machine state (for the transport's diagnostics)."""
        return self._state

    @property
    def token(self) -> Token | None:
        """The token the machine holds, if any."""
        return self._token

    @property
    def refresh_failures(self) -> int:
        """Failed refresh attempts since the last successful authentication."""
        return self._refresh_failures

    @property
    def next_refresh(self) -> datetime | None:
        """When :meth:`on_tick` will next trigger a refresh, if scheduled."""
        return self._next_refresh

    def start(self, now: datetime, token: Token | None = None, *, keyexchange: str) -> list[Action]:
        """Begin one connection: returns the ``keyexchange`` command.

        ``keyexchange`` is the finished ``jdev/sys/keyexchange/{b64}``
        string the transport built with
        :func:`~aioloxone.protocol.crypto.rsa_encrypt_session_key` (the
        machine has no crypto state of its own). A token that expires
        within :data:`~aioloxone.protocol.const.TOKEN_REUSE_MIN_SECONDS`
        is dropped for a fresh password login [O, fork
        ``connection.py:2203``].
        """
        self._state = AuthState.KEY_EXCHANGE
        self._token_hash = None
        self._key = ""
        self._next_refresh = None
        if token is not None and token.remaining(now) > timedelta(seconds=TOKEN_REUSE_MIN_SECONDS):
            self._token = token
        else:
            self._token = None
        return [Send(command=keyexchange, encrypted=False)]

    def on_reply(self, reply: ParsedReply, now: datetime) -> list[Action]:
        """Route one parsed text reply; returns the actions it produced."""
        if isinstance(reply, HtmlError):
            if self._state is AuthState.IDLE:
                return []
            return [Fail(error=LoxoneProtocolError(f"route error {reply.code} during auth", code=reply.code))]
        if isinstance(reply, BareJson):
            if reply.is_auth_token and self._state is AuthState.TOKEN_CHECK:
                # authwithtoken answered as a bare token string [O, ll.py]
                return self._handle_authwithtoken(_OK_LL_CODE, now)
            return []
        name = _command_of(reply.control)
        handler = {
            "keyexchange": self._handle_keyexchange,
            "getkey2": self._handle_getkey2,
            "getjwt": self._handle_getjwt,
            "gettoken": self._handle_getjwt,
            "checktoken": self._handle_checktoken,
            "authwithtoken": self._handle_authwithtoken_reply,
            "refreshjwt": self._handle_refresh,
            "refreshtoken": self._handle_refresh,
            "killtoken": self._handle_killtoken,
        }.get(name or "")
        if handler is None:
            return []
        return handler(reply, now)

    def on_tick(self, now: datetime) -> list[Action]:
        """Refresh when due; harmless on every other tick."""
        if (
            self._state is AuthState.AUTHENTICATED
            and self._token is not None
            and self._next_refresh is not None
            and now >= self._next_refresh
        ):
            return self._send_refresh(now)
        return []

    def on_close(self, now: datetime) -> list[Action]:  # noqa: ARG002
        """Socket closed. A refresh that died mid-air is counted, not fatal.

        The stored token survives — killing a token after a refresh
        failed for *connection* reasons is forbidden (AGENTS.md "Never";
        R4 §6.1). The next :meth:`start` re-checks it with
        ``checktoken``.
        """
        if self._state is AuthState.REFRESHING:
            self._refresh_failures += 1
        self._state = AuthState.IDLE
        self._key = ""
        self._token_hash = None
        self._next_refresh = None
        return []

    def request_kill(self, now: datetime) -> list[Action]:  # noqa: ARG002
        """Kill the stored token (call only on entry removal, decision D7).

        If the machine lost its key (reload), one ``getkey2`` runs
        first — the documented kill needs ``HMAC(key, token)`` [D p. 32].
        Best-effort by contract: A.7 logs a failure and moves on.
        """
        if self._token is None:
            return []
        if not self._key and not (self._token and self._token.key):
            self._pending_kill = True
            return [Send(command=commands.getkey2(self._encoded_user()), encrypted=True)]
        return [
            Send(
                command=commands.killtoken(self._token_hash_value(), self._encoded_user()),
                encrypted=True,
            )
        ]

    # -- reply handlers ----------------------------------------------------

    def _handle_keyexchange(self, reply: LLResponse, _now: datetime) -> list[Action]:
        if reply.code not in _OK_CODES:
            return self._fail(LoxoneAuthError(f"key exchange rejected (code {reply.code})", code=reply.code))
        self._state = AuthState.TOKEN_CHECK if self._token is not None else AuthState.GET_KEY
        return [Send(command=commands.getkey2(self._encoded_user()), encrypted=True)]

    def _handle_getkey2(self, reply: LLResponse, _now: datetime) -> list[Action]:
        if reply.code not in _OK_CODES:
            error = (
                LoxoneInvalidCredentialsError(f"challenge rejected (code {reply.code})", code=reply.code)
                if reply.code in _TOKEN_DEAD_CODES
                else LoxoneAuthError(f"challenge failed (code {reply.code})", code=reply.code)
            )
            return self._fail(error)
        try:
            challenge = parse_key_salt(reply)
        except LoxoneProtocolError as exc:
            return self._fail(exc)
        self._key = challenge.key
        # [O] the fork assigns the challenge's hashAlg to the whole exchange
        # (connection.py:2197); our flow has one challenge per login.
        self._hash_alg = challenge.hash_alg
        if self._pending_kill:
            self._pending_kill = False
            return [
                Send(
                    command=commands.killtoken(self._token_hash_value(), self._encoded_user()),
                    encrypted=True,
                )
            ]
        if self._state is AuthState.TOKEN_CHECK and self._token is not None:
            self._token_hash = hmac_hex(challenge.hash_alg, challenge.key, self._token.token)
            return [
                Send(
                    command=commands.checktoken(self._token_hash, self._encoded_user()),
                    encrypted=True,
                )
            ]
        if self._state is AuthState.GET_KEY:
            pw_hash = user_password_hash(challenge.hash_alg, self._password, challenge.salt)
            login_hash = hmac_hex(challenge.hash_alg, challenge.key, f"{self._user}:{pw_hash}")
            return [
                Send(
                    command=commands.getjwt(
                        login_hash,
                        self._encoded_user(),
                        self._permission,
                        self._client_uuid,
                        self._client_info,
                    ),
                    encrypted=True,  # a plain getjwt gets 400 [D p. 30]
                )
            ]
        return []  # stray challenge outside a login attempt

    def _handle_checktoken(self, reply: LLResponse, _now: datetime) -> list[Action]:
        if self._state is not AuthState.TOKEN_CHECK or self._token is None:
            return []
        if reply.code in _OK_CODES:
            # token valid — authenticate this socket with it
            return [
                Send(
                    command=commands.authwithtoken(self._token_hash_value(), self._encoded_user()),
                    encrypted=True,
                )
            ]
        # 401/477 and every other code: the token cannot be trusted —
        # drop it (never kill it) and log in with the password once.
        self._drop_token()
        self._state = AuthState.GET_KEY
        return [Send(command=commands.getkey2(self._encoded_user()), encrypted=True)]

    def _handle_getjwt(self, reply: LLResponse, now: datetime) -> list[Action]:
        if reply.code in _TOKEN_DEAD_CODES:
            # password login failed once → the credentials are the problem
            return self._fail(
                LoxoneInvalidCredentialsError(
                    f"password login rejected (code {reply.code})",
                    code=reply.code,
                )
            )
        if reply.code not in _OK_CODES:
            return self._fail(LoxoneAuthError(f"token request failed (code {reply.code})", code=reply.code))
        try:
            token = _parse_token(reply, self._last_hash_alg())
        except (LoxoneTokenError, ValueError) as exc:
            error = exc if isinstance(exc, LoxoneTokenError) else LoxoneTokenError("token reply is unusable")
            return self._fail(error)
        self._token = token
        self._state = AuthState.AUTHENTICATED
        self._refresh_failures = 0
        self._next_refresh = now + refresh_delay(token.remaining(now))
        return [Emit(event=TokenChanged(token=token.to_data())), Emit(event=Authenticated())]

    def _handle_authwithtoken_reply(self, reply: LLResponse, _now: datetime) -> list[Action]:
        return self._handle_authwithtoken(reply.code, _now)

    def _handle_authwithtoken(self, code: int, now: datetime) -> list[Action]:
        if code in _OK_CODES:
            if self._token is None:
                return []
            self._state = AuthState.AUTHENTICATED
            self._refresh_failures = 0
            self._next_refresh = now + refresh_delay(self._token.remaining(now))
            return [Emit(event=Authenticated())]
        if code in _TOKEN_DEAD_CODES or self._state is AuthState.TOKEN_CHECK:
            # the *token* is no longer good (fork API-13/27): drop it,
            # password login once — control flow, not an auth error.
            self._drop_token()
            self._state = AuthState.GET_KEY
            return [Send(command=commands.getkey2(self._encoded_user()), encrypted=True)]
        return self._fail(LoxoneAuthError(f"token auth failed (code {code})", code=code))

    def _handle_refresh(self, reply: LLResponse, now: datetime) -> list[Action]:
        if self._state is not AuthState.REFRESHING:
            return []
        if reply.code in _TOKEN_DEAD_CODES:
            # the server-side token is gone: drop it (never kill), the
            # password logs in once more.
            self._drop_token()
            self._state = AuthState.GET_KEY
            return [Send(command=commands.getkey2(self._encoded_user()), encrypted=True)]
        if reply.code in _OK_CODES:
            try:
                token = _parse_token(reply, self._last_hash_alg())
            except (LoxoneTokenError, ValueError):
                return self._refresh_failed(now, code=reply.code)
            self._token = token
            self._state = AuthState.AUTHENTICATED
            self._refresh_failures = 0
            self._next_refresh = now + refresh_delay(token.remaining(now))
            return [Emit(event=TokenChanged(token=token.to_data()))]
        return self._refresh_failed(now, code=reply.code)

    def _refresh_failed(self, now: datetime, *, code: int | None) -> list[Action]:
        """Count one failed refresh; after the third, give up — never kill."""
        self._refresh_failures += 1
        if self._refresh_failures >= TOKEN_REFRESH_MAX_FAILURES:
            return self._fail(
                LoxoneTokenError(
                    f"token refresh failed {self._refresh_failures} times",
                    code=code,
                    reason="refresh-failed",
                )
            )
        # retry on the next tick; the token stays exactly as it is
        self._state = AuthState.AUTHENTICATED
        self._next_refresh = now
        return []

    def _handle_killtoken(self, _reply: LLResponse, _now: datetime) -> list[Action]:
        # Any answer completes the kill from our side; the token copy is
        # worthless now (see TokenKilled). Code 200 proves nothing [O].
        self._drop_token()
        if self._state in (AuthState.TOKEN_CHECK, AuthState.GET_KEY, AuthState.KEY_EXCHANGE):
            self._state = AuthState.IDLE
        return [Emit(event=TokenKilled())]

    # -- internals -----------------------------------------------------------

    def _fail(self, error: LoxoneError) -> list[Action]:
        self._state = AuthState.FAILED
        return [Fail(error=error)]

    def _drop_token(self) -> None:
        self._token = None
        self._token_hash = None

    def _encoded_user(self) -> str:
        return commands.percent_encode_credential(self._user)

    def _last_hash_alg(self) -> HashAlg:
        """Return the algorithm of the current login exchange (set by the challenge)."""
        return self._hash_alg

    def _token_hash_value(self) -> str:
        if self._token_hash is not None:
            return self._token_hash
        key = self._key or (self._token.key if self._token is not None else "")
        if self._token is None or not key:
            msg = "no key available to hash the token"
            raise LoxoneProtocolError(msg, reason="no-key")
        self._token_hash = hmac_hex(self._hash_alg, key, self._token.token)
        return self._token_hash

    def _send_refresh(self, now: datetime) -> list[Action]:
        assert self._token is not None  # noqa: S101 - guarded by on_tick
        token_hash = self._token_hash_value()
        user = self._encoded_user()
        command = (
            commands.refreshtoken_legacy(token_hash, user)
            if self._legacy_refresh
            else commands.refreshjwt(token_hash, user)
        )
        self._state = AuthState.REFRESHING
        del now  # part of the uniform handler signature, not needed here
        return [Send(command=command, encrypted=True)]


def _command_of(control: str) -> str | None:
    """Return the auth command a (possibly encrypted, salt-prefixed) control answers."""
    segments = strip_salt_prefix(control).split("/")
    for segment in segments[:3]:
        if segment in _COMMAND_WORDS:
            return segment
    return None


#: Synthetic success code for the bare-string ``authwithtoken`` reply [O].
_OK_LL_CODE = 200

#: [D] ``Code 500`` on ``jdev/sps/ios`` = wrong visualisation password.
_CODE_WRONG_VISUALISATION_PASSWORD = 500


# --------------------------------------------------------------------------- #
# Secured commands (visualisation password) — queue with expiry
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True, kw_only=True)
class SecuredRequest:
    """One queued secured state change (the fork's ``SecuredCommand`` API-15).

    The queue holds *parameters*, never half-built commands: the salt
    they hash with only exists once the ``getvisusalt`` reply lands.
    ``code`` is the visualisation password — a secret, kept out of the
    ``repr``. ``created`` is the injected clock value at push time.
    """

    uuid: str
    action: str
    code: str = field(repr=False)
    created: datetime

    def __repr__(self) -> str:
        """Secret-free representation."""
        return f"SecuredRequest(uuid={self.uuid!r}, action={self.action!r}, code='***')"

    __str__ = __repr__


@dataclass(frozen=True, slots=True, kw_only=True)
class SecuredCommandExpired:
    """Result: the request was dropped instead of sent (never late).

    ``reason`` is ``"expired"`` (older than
    :data:`~aioloxone.protocol.const.SECURED_COMMAND_TIMEOUT` — the
    safety property: a gate must not open long after the user gave up
    [O, fork design]) or ``"salt-rejected"`` / ``"salt-unusable"`` when
    the ``getvisusalt`` answer for this request failed.
    """

    request: SecuredRequest
    reason: str


#: Outcome of feeding a reply to the queue.
type SecuredOutcome = Send | SecuredCommandExpired


class SecuredCommandQueue:
    """FIFO of secured commands, one ``getvisusalt`` round-trip each. [D/O].

    Every secured command sends exactly one ``getvisusalt`` and the
    Miniserver answers them in order on the socket, so each reply
    releases exactly one entry (draining the queue on one reply sent a
    failed command together with the next one — a failed "open gate"
    running as a later "disarm"; fork ``connection.py:2250-2255``,
    upstream ``a61c502``).
    """

    def __init__(self, timeout: timedelta = timedelta(seconds=SECURED_COMMAND_TIMEOUT)) -> None:
        """Start empty; ``timeout`` is the late-send horizon (policy knob)."""
        self._timeout = timeout
        self._pending: deque[SecuredRequest] = deque()

    def __len__(self) -> int:
        """Return the number of queued requests."""
        return len(self._pending)

    @property
    def pending(self) -> tuple[SecuredRequest, ...]:
        """Queued requests, oldest first (for diagnostics)."""
        return tuple(self._pending)

    def push(self, request: SecuredRequest) -> None:
        """Queue one secured request (the caller sends the ``getvisusalt``)."""
        self._pending.append(request)

    def clear(self) -> list[SecuredRequest]:
        """Drop everything (socket closed); returns what was dropped."""
        dropped = list(self._pending)
        self._pending.clear()
        return dropped

    def on_visusalt(self, reply: LLResponse, now: datetime) -> list[SecuredOutcome]:
        """Release the request this reply belongs to; never send a late one.

        Entries older than the timeout are dropped with
        :class:`SecuredCommandExpired` (``"expired"``) before the reply
        is consumed — they belong to earlier, unanswered round-trips.
        A failed or unusable reply drops *this* entry with
        ``"salt-rejected"``/``"salt-unusable"`` and consumes nothing else.
        """
        outcomes: list[SecuredOutcome] = []
        while self._pending and (now - self._pending[0].created) > self._timeout:
            outcomes.append(SecuredCommandExpired(request=self._pending.popleft(), reason="expired"))
        if not self._pending:
            return outcomes
        request = self._pending.popleft()
        if reply.code not in _OK_CODES:
            outcomes.append(SecuredCommandExpired(request=request, reason="salt-rejected"))
            return outcomes
        try:
            challenge = parse_key_salt(reply)
        except LoxoneProtocolError:
            outcomes.append(SecuredCommandExpired(request=request, reason="salt-unusable"))
            return outcomes
        # visuHash = UPPER(hashAlg("{code}:{salt}")); hash = HMAC(key, visuHash) [D p. 34]
        visu_hash = user_password_hash(challenge.hash_alg, request.code, challenge.salt)
        hmac_hash = hmac_hex(challenge.hash_alg, challenge.key, visu_hash)
        outcomes.append(
            Send(
                command=commands.ios(hmac_hash, request.uuid, request.action),
                encrypted=True,
            )
        )
        return outcomes


def secured_reply_failure(reply: LLResponse) -> LoxoneSecuredCodeError | None:
    """Map a secured-command answer's code: ``Code 500`` = wrong password. [D].

    ``Code 200`` means accepted but proves nothing (read the state back
    [O]); anything else is passed through as ``None`` for the caller's
    generic error mapping. The password never enters the error.
    """
    if reply.code == _CODE_WRONG_VISUALISATION_PASSWORD:
        return LoxoneSecuredCodeError()
    return None
