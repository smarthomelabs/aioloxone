"""The aioloxone error hierarchy.

Every failure the library raises derives from :class:`LoxoneError`. Messages
and structured fields are safe to log: they never carry a secret, a host, a
serial or a token — those stay inside the library (``redaction.py`` owns the
one rule set). ``__str__`` renders the message plus the numeric context, so
``str(exc)`` can go into a log line or a Home Assistant repair as-is.

The integration-side mapping (which HA exception each class becomes) lives in
``docs/contract.md``; this module is Home-Assistant-free.
"""

from __future__ import annotations

from enum import StrEnum, unique

__all__ = [
    "ErrorReason",
    "LoxoneArgumentError",
    "LoxoneAuthError",
    "LoxoneCommandError",
    "LoxoneCommandRejected",
    "LoxoneConnectionError",
    "LoxoneError",
    "LoxoneInvalidCredentialsError",
    "LoxoneLockedError",
    "LoxoneOutOfServiceError",
    "LoxoneProtocolError",
    "LoxoneSecuredCodeError",
    "LoxoneSlotsExhaustedError",
    "LoxoneTimeoutError",
    "LoxoneTokenError",
    "LoxoneUnsupportedError",
    "LoxoneUserBlockedError",
    "LoxoneUserDisabledError",
]


@unique
class ErrorReason(StrEnum):
    """Fixed machine-readable reasons emitted by aioloxone errors and events.

    Members compare equal to their string values. Close-policy members also
    appear on ``ConnectionChanged.reason`` and ``AuthRequired.reason``.
    Some error reasons are generated at runtime, such as
    ``remote-status-<status>`` for a Remote Connect HTTP status and
    ``truncated-table:<table>`` for a named binary table. ``LoxoneError.reason``
    also accepts caller-supplied strings, including feature names used by
    ``LoxoneUnsupportedError``, or may be ``None``.
    """

    ARGUMENT_OUT_OF_RANGE = "argument_out_of_range"
    AUTH_DEADLINE = "auth-deadline"
    BODY_OVERRUN = "body-overrun"
    BODY_WITHOUT_HEADER = "body-without-header"
    CONNECTION_LOST = "connection-lost"
    CREDENTIALS_REJECTED = "credentials-rejected"
    DYNDNS_HOST_FORM = "dyndns-host-form"
    FENC_REPLY_UNUSABLE = "fenc-reply-unusable"
    FIRMWARE_BELOW_FLOOR = "firmware-below-floor"
    FIRMWARE_UPDATE = "firmware-update"
    HASH_ALG_UNSUPPORTED = "hash-alg-unsupported"
    HEADER_BYTE_0 = "header-byte-0"
    HEADER_IDENTIFIER = "header-identifier"
    HEADER_LENGTH = "header-length"
    INVALID_CREDENTIALS = "invalid-credentials"
    J_LOCKED = "jLocked"
    KEYEXCHANGE_REJECTED = "keyexchange-rejected"
    KEY_REQUEST_REJECTED = "key-request-rejected"
    LL_REFUSAL = "ll-refusal"
    LL_UNPARSABLE = "ll-unparsable"
    MINUTES_OUT_OF_RANGE = "minutes-out-of-range"
    NETWORK = "network"
    NOT_AN_OBJECT = "not_an_object"
    NOT_XML = "not_xml"
    NO_SUCH_COMMAND = "no_such_command"
    OVERSIZE_BODY = "oversize-body"
    OVERSIZE_MESSAGE = "oversize-message"
    PROBE_REPLY_UNPARSABLE = "probe-reply-unparsable"
    PUBLIC_KEY_NOT_SPKI = "public-key-not-spki"
    PUBLIC_KEY_STALE = "public-key-stale"
    READ_ONLY = "read-only"
    REMOTE_PORT_CLOSED = "remote-port-closed"
    ROUTE_UNKNOWN = "route-unknown"
    SALT_REJECTED = "salt-rejected"
    SALT_UNUSABLE = "salt-unusable"
    SECURED_CONTROL = "secured-control"
    SECURED_QUEUE_EXPIRY = "secured-queue-expiry"
    SERIAL_MISMATCH = "serial-mismatch"
    STRUCTURE_FILE = "structure file"
    TEXT_NOT_UTF8 = "text-not-utf8"
    TIMEOUT = "timeout"
    TLS_TARGET_NO_SERIAL = "tls-target-no-serial"
    # These values describe token failures.
    TOKEN_ACQUISITION_REFUSED = "token-acquisition-refused"  # noqa: S105
    TOKEN_COMMAND_REFUSED = "token-command-refused"  # noqa: S105
    TOKEN_INVALID = "token-invalid"  # noqa: S105
    TOKEN_REFRESH_FAILED = "token-refresh-failed"  # noqa: S105
    TOKEN_RIGHTS_DENIED = "token-rights-denied"  # noqa: S105
    TOO_LARGE = "too-large"
    UNKNOWN_CLOSE_CODE = "unknown-close-code"
    UNROUTABLE_CONTROL = "unroutable-control"
    URL_CHOICE = "url-choice"
    URL_HOST = "url-host"
    URL_SCHEME = "url-scheme"
    USER_BLOCKED = "user-blocked"
    USER_DISABLED = "user-disabled"
    UUID_LENGTH = "uuid-length"
    WATCHDOG = "watchdog"


class LoxoneError(Exception):
    """Base class for every aioloxone failure; never raised directly.

    Args:
        message: Human-readable, secret-free description.
        close_code: Websocket close code when the failure came from one
            ([D] the 4003-4008 table, docs/contract.md).
        code: Numeric protocol-level code (LL ``Code``, HTTP code or close
            code, depending on the subclass) when one applies.
        reason: Short machine-readable cause for consumers to branch on.
    """

    def __init__(
        self,
        message: str = "Loxone operation failed",
        *,
        close_code: int | None = None,
        code: int | None = None,
        reason: str | None = None,
    ) -> None:
        """Store the secret-free context and the message."""
        super().__init__(message)
        self.close_code = close_code
        self.code = code
        self.reason = reason

    def __str__(self) -> str:
        """Render message plus numeric context; contains no secret value."""
        parts = [super().__str__()]
        if self.code is not None:
            parts.append(f"code={self.code}")
        if self.close_code is not None:
            parts.append(f"close={self.close_code}")
        if self.reason is not None:
            parts.append(f"reason={self.reason}")
        return " ".join(parts)


class LoxoneConnectionError(LoxoneError):
    """The Miniserver is unreachable or the session broke in a recoverable way.

    Covers connection refused / DNS / TLS failures, timeouts, 503 and the
    out-of-service header, and the retryable close codes. Consumers map this
    to "retry later" (Home Assistant: ``ConfigEntryNotReady`` /
    ``cannot_connect``).
    """


class LoxoneTimeoutError(LoxoneConnectionError):
    """A reply or keepalive did not arrive in time.

    The Miniserver closes a silent socket after 5 minutes [D v16 p. 32]; the
    library's keepalive (30 s) and read watchdog (90 s) surface violations of
    that as this error [P] (``docs/spec/transport.md`` 6.1-6.3; the cadence
    and the window are tuning constants).
    """


class LoxoneOutOfServiceError(LoxoneConnectionError):
    """The Miniserver announced a restart and is not serving requests.

    Signalled by the out-of-service header (identifier 5, no payload) or by
    ``Code 503`` [D]. Reconnect with backoff; do **not** reauthenticate.
    """


class LoxoneSlotsExhaustedError(LoxoneConnectionError):
    """No event slot is free, or the concurrent-connection limit is hit.

    Carries ``code``: HTTP/LL 901 (maximum concurrent connections [D]) or
    websocket close 4008 (no event slot free [D]). Back off and reconnect
    [I]; consumers should surface a repair (another client holds a slot).
    """


class LoxoneProtocolError(LoxoneConnectionError):
    """The frame stream violated the documented framing or envelope rules [D/O].

    Raised by the sans-I/O decoders (``protocol/framing.py``,
    ``protocol/ll.py``, WP-A.3): a body frame without a pending header, a
    body longer than its header declares, an unknown header identifier or
    byte, or a text reply that is neither an LL envelope, bare JSON nor an
    HTML error page. Every violation means the stream is desynchronised or
    the peer is not a Miniserver, so the recoverable action is the same as
    for any connection error: reconnect (never a blind retry of one frame).
    Messages carry frame sizes and codes only — never payload bytes.
    """


class LoxoneAuthError(LoxoneError):
    """Authentication or authorisation failed.

    Retrying with the same credentials will not help; consumers start a
    reauthentication flow.
    """


class LoxoneInvalidCredentialsError(LoxoneAuthError):
    """The username/password combination was rejected.

    Raised on ``401`` after a real ``getkey2`` challenge for a known user:
    ``getkey2``/``getvisusalt`` never reject an unknown or mis-cased user and
    answer with a fabricated salt instead [O], so the library discriminates
    before raising this (two calls: salt changes and ``hashAlg`` is SHA256 →
    unknown user, still reported here as invalid credentials).
    """


class LoxoneTokenError(LoxoneAuthError):
    """Token authentication, refresh or validation failed.

    The Miniserver answers ``477`` (invalid token) per lxcommunicator [X];
    whether a fw 17 device ever sends it is unverified (LC-A.2-1 in
    ``LIVE-CHECKS.md``). Policy [D]/[X]: treat 477 like 401 and
    reauthenticate when a password is available. Token-only sessions raise
    this error on a dead token [P, auth §4.7]. A *refresh* that fails for
    connection reasons never kills the stored token.
    """


class LoxoneUserBlockedError(LoxoneAuthError):
    """The user is blocked after too many failed logins.

    Close code 4003 [D v16 p. 9]: blocked after too many failed logins, and
    the socket closes right after it opens. Fatal: never retried [P] —
    retrying extends the lockout (``docs/spec/auth.md`` 8.1,
    ``docs/contract.md`` Errors).
    """

    def __init__(
        self,
        message: str = "user blocked after failed logins",
        *,
        code: int | None = None,
        reason: str | None = None,
    ) -> None:
        """Record the failure with its fixed close code 4003."""
        super().__init__(message, close_code=4003, code=code, reason=reason)


class LoxoneUserDisabledError(LoxoneAuthError):
    """The connecting user was disabled on the Miniserver.

    Close code 4006 [D v16 p. 35]: the connecting user is disabled on the
    Miniserver. Fatal: never retried [P] (``docs/spec/auth.md`` 8.1,
    ``docs/contract.md`` Errors).
    """

    def __init__(
        self,
        message: str = "connecting user is disabled",
        *,
        code: int | None = None,
        reason: str | None = None,
    ) -> None:
        """Record the failure with its fixed close code 4006."""
        super().__init__(message, close_code=4006, code=code, reason=reason)


class LoxoneCommandError(LoxoneError):
    """A command was not accepted, timed out, or could not be sent.

    A ``Code 200`` reply never raises this — and never proves the write
    either; verification happens through the state stream
    (:attr:`aioloxone.contract.CommandResult.verified`) [O].
    """


class LoxoneArgumentError(LoxoneCommandError, ValueError):
    """A command refused **before sending**: a bad argument or no such command.

    CG-G10-8 (`docs/spec/contract-pending.md`, applied in `docs/contract.md`
    §Errors) gives the refusal words their class. ``reason`` is required and
    is the machine word a consumer branches on — `argument_out_of_range` when
    an enumeration argument (mode, mood, timer, scene, view word, table id) is
    outside its documented set, `no_such_command` when the action word does not
    exist for that control type. Both are checked before any byte is written
    (`docs/spec/controls/README.md` §Arguments out of range).

    It is also a ``ValueError`` so a caller that already guards on built-in
    argument errors keeps working, and it is deliberately **not** raised by a
    decoder: random or hostile bytes on the wire raise only
    :class:`LoxoneProtocolError` (`docs/spec/protocol.md` §10.2). Continuous
    scales clamp instead of raising this.
    """

    def __init__(self, message: str, *, reason: str) -> None:
        """Carry the refusal word; the command never reached the wire."""
        super().__init__(message, reason=reason)


class LoxoneCommandRejected(LoxoneCommandError):
    """The Miniserver answered the command with a non-success code.

    Carries ``code`` (the LL ``Code``). Note [O]: ``Code 404`` means the
    command is unknown, ``Code 500`` means the command name exists but the
    call failed, and bare HTML ``<errorcode>404`` means the route is unknown.
    """

    def __init__(
        self,
        code: int,
        message: str = "command rejected",
        *,
        reason: str | None = None,
    ) -> None:
        """Carry the numeric LL code that rejected the command."""
        super().__init__(message, code=code, reason=reason)


class LoxoneSecuredCodeError(LoxoneCommandError):
    """A secured command (``jdev/sps/ios``) failed the visualisation password check.

    ``Code 500`` [D]; carries ``code=500``. The password itself never
    appears in the message.
    """

    def __init__(
        self,
        message: str = "visualisation password rejected",
        *,
        reason: str | None = None,
    ) -> None:
        """Carry the fixed rejection code 500."""
        super().__init__(message, code=500, reason=reason)


class LoxoneLockedError(LoxoneCommandError):
    """The control refuses commands: its ``restrictions``/``jLocked`` flag is set [D].

    Whether a locked control rejects a command on the wire was never
    observed (verification debt 13 in skill ``loxone-protocol``), so the
    library checks the flag from the structure file and raises *before*
    sending. ``reason`` names the lock (e.g. ``"jLocked"``, ``"read-only"``).
    """

    def __init__(self, reason: str, message: str = "control is locked or read-only") -> None:
        """Carry the lock reason consumers show in a validation error."""
        super().__init__(message, reason=reason)


class LoxoneUnsupportedError(LoxoneError):
    """A control type, command or feature is not supported.

    Firmware too old, or a type/command unknown to the library. Consumers
    surface a repair issue rather than a retry.
    """

    def __init__(
        self,
        feature: str,
        message: str = "not supported",
        *,
        reason: str | None = None,
    ) -> None:
        """Carry the refusal word in ``reason``, defaulting to the feature name.

        Args:
            feature: The unsupported feature, type or command (the shipped
                first positional argument, kept).
            message: Human-readable, secret-free description.
            reason: CG-G10-8's widening: the machine-readable refusal word
                (``secured-control``, ``hash-alg-unsupported``, …). When the
                caller names none, the feature name is the reason, so a word
                always travels for a consumer to branch on.
        """
        super().__init__(message, reason=feature if reason is None else reason)
