"""The close-code and error policy table, and the pure reconnect decisions (transport §7.2-§7.5).

One mapping decides, for every signal that can end a pass, what the supervisor
does next. Every row has the one schema of `docs/spec/transport.md` §7.4 —
``retry``, ``fatal``, ``min_delay``, ``reset_backoff``, ``password_login``,
``event``, ``reason``, ``error``, ``log_level`` — and
``docs/spec/vectors/transport.json`` (``close-*``, ``code-*``) pins them with
exact matching. The close-code *meanings* are Loxone's and live in
`docs/spec/auth.md` §8.1 [D v16 p. 9, 35]; the *actions* are this library's
decisions [P], and none of the 4004/4005/4007/4008 actions has been exercised
on hardware (LC-A.7-1 … LC-A.7-3).

There is deliberately no ``check_token`` column (transport §7.4, T-29): the
next pass always runs the stored-token path (``authwithtoken``), and a
password login happens only through the auth machine's dead-token branch
(`auth.md` §4.7).

The back-off schedule, the jitter bounds and the transient-401 escalation
predicate are pure functions of their arguments, so the supervisor holds no
second copy of them (transport §10) and no test sleeps on the wall clock.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Literal

from aioloxone.errors import (
    ErrorReason,
    LoxoneError,
    LoxoneInvalidCredentialsError,
    LoxoneOutOfServiceError,
    LoxoneSlotsExhaustedError,
    LoxoneTokenError,
    LoxoneUserBlockedError,
    LoxoneUserDisabledError,
)
from aioloxone.transport import tuning

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "AUTH_DEADLINE",
    "CLOSE_POLICY",
    "CONNECTION_LOST",
    "CREDENTIALS_ESCALATED",
    "FATAL_CLOSE_CODES",
    "FIRMWARE_UPDATE",
    "INVALID_TOKEN",
    "LL_POLICY",
    "MESSAGE_TOO_BIG",
    "OUT_OF_SERVICE",
    "PASSWORD_REJECTED",
    "POLICY_ROWS",
    "PROMPT_RECONNECT",
    "PROPAGATE",
    "SERVER_RESTART",
    "SLOTS_EXHAUSTED",
    "TOKEN_REJECTED",
    "UNKNOWN_CLOSE_CODE",
    "USER_BLOCKED",
    "USER_DISABLED",
    "USER_DISABLED_REPLY",
    "AuthFailureLedger",
    "ClosePolicy",
    "Decision",
    "EventKind",
    "LogLevel",
    "classify",
    "close_policy",
    "jitter_bounds",
    "reconnect_backoff_seconds",
    "reconnect_delay",
    "should_escalate_auth_failure",
]

type EventKind = Literal["auth_required", "slots_exhausted", "out_of_service", "connection_changed"]
type LogLevel = Literal["info", "debug"]

#: The never-retried close codes [D v16 p. 9, 35 + P — AGENTS.md]: 4003 (blocked
#: after failed logins; retrying extends the lockout) and 4006 (user disabled).
FATAL_CLOSE_CODES: Final[frozenset[int]] = frozenset({4003, 4006})

_LL_UNAUTHORISED: Final = 401
_LL_AUTH_DEADLINE: Final = 420
_LL_USER_DISABLED: Final = 423
_LL_INVALID_TOKEN: Final = 477
_LL_RESTARTING: Final = 503
_LL_SLOTS_FULL: Final = 901


@dataclass(frozen=True, slots=True, kw_only=True)
class ClosePolicy:
    """One row of the policy table (transport §7.4): what the supervisor does for one signal.

    Attributes:
        signal: The row's name, as the logs and the documentation table print it.
        retry: The supervisor schedules another pass; ``False`` ends ``run()``.
        fatal: The never-retried set; ``retry`` is ``False`` exactly when this is ``True``.
        min_delay: A floor in seconds applied after the schedule and the jitter;
            ``0`` means the plain schedule governs; ``None`` only on rows that
            never schedule a pass.
        reset_backoff: The attempt counter returns to 0 before the next schedule
            is computed (the outage is over).
        password_login: The signal authorises the one password login of
            `auth.md` §4.7 **in the current pass** — never on a later one.
        event: The contract event emitted beyond the standard
            ``ConnectionChanged`` flip, or ``connection_changed`` when the row
            names a reason on the flip itself.
        reason: The event's reason word (transport §10's closed list).
        error: The contract exception carried out of ``run()``.
        log_level: The level of the one log line per outage.
    """

    signal: str
    retry: bool
    fatal: bool
    min_delay: float | None
    reset_backoff: bool
    password_login: bool
    event: EventKind | None
    reason: str | None
    error: type[LoxoneError] | None
    log_level: LogLevel

    def __post_init__(self) -> None:
        """Refuse a row that breaks the schema's two pinned pairings (transport §7.4).

        Raises:
            ValueError: ``retry`` and ``fatal`` agree, or ``min_delay`` is
                missing on a scheduling row or present on a final one.
        """
        if self.retry == self.fatal:
            message = f"{self.signal}: retry must be the negation of fatal"
            raise ValueError(message)
        if (self.min_delay is None) == self.retry:
            message = f"{self.signal}: min_delay is given exactly on the rows that schedule a pass"
            raise ValueError(message)

    def as_row(self) -> dict[str, object]:
        """Return the nine-column row of transport §7.4, the vectors' exact shape."""
        delay: float | int | None = self.min_delay
        if delay is not None and float(delay).is_integer():
            delay = int(delay)
        return {
            "retry": self.retry,
            "fatal": self.fatal,
            "min_delay": delay,
            "reset_backoff": self.reset_backoff,
            "password_login": self.password_login,
            "event": self.event,
            "reason": self.reason,
            "error": self.error.__name__ if self.error is not None else None,
            "log_level": self.log_level,
        }


def _retry(  # noqa: PLR0913 - one keyword per column a retryable row may change
    signal: str,
    *,
    min_delay: float = 0.0,
    reset_backoff: bool = False,
    password_login: bool = False,
    event: EventKind | None = None,
    reason: str | None = None,
    log_level: LogLevel = "info",
) -> ClosePolicy:
    """Build a retryable row: by default the plain schedule, the standard flip, one INFO line."""
    return ClosePolicy(
        signal=signal,
        retry=True,
        fatal=False,
        min_delay=min_delay,
        reset_backoff=reset_backoff,
        password_login=password_login,
        event=event,
        reason=reason,
        error=None,
        log_level=log_level,
    )


def _final(signal: str, *, event: EventKind | None, reason: str | None, error: type[LoxoneError] | None) -> ClosePolicy:
    """Build a row that ends ``run()``: never retried, nothing scheduled."""
    return ClosePolicy(
        signal=signal,
        retry=False,
        fatal=True,
        min_delay=None,
        reset_backoff=False,
        password_login=False,
        event=event,
        reason=reason,
        error=error,
        log_level="info",
    )


#: close 4003 — blocked after failed logins; fatal, retrying extends the lockout [D + P].
USER_BLOCKED: Final = _final(
    "close 4003", event="auth_required", reason=ErrorReason.USER_BLOCKED, error=LoxoneUserBlockedError
)
#: close 4006 — the connecting user is disabled; fatal [D + P].
USER_DISABLED: Final = _final(
    "close 4006", event="auth_required", reason=ErrorReason.USER_DISABLED, error=LoxoneUserDisabledError
)
#: LL 423 on a token command — the same user fact as close 4006, one meaning per
#: carrier (auth §4.7/§8.2, T-31).
USER_DISABLED_REPLY: Final = _final(
    "LL 423", event="auth_required", reason=ErrorReason.USER_DISABLED, error=LoxoneUserDisabledError
)
_TOKEN_ONLY_REFUSED: Final = _final(
    "token-only refusal", event="auth_required", reason=ErrorReason.TOKEN_INVALID, error=LoxoneTokenError
)
#: close 4004 / 4005 — a user changed: reconnect promptly from attempt 0; the
#: next pass runs the stored-token path [D + P; I — LC-A.7-1].
PROMPT_RECONNECT: Final = _retry("close 4004/4005", reset_backoff=True)
#: close 4007 — firmware update: back off with a 60 s floor, no extra
#: reauthentication [D + P; I — LC-A.7-2].
FIRMWARE_UPDATE: Final = _retry(
    "close 4007", min_delay=60.0, event="connection_changed", reason=ErrorReason.FIRMWARE_UPDATE
)
#: close 4008 / LL 901 — no event slot / connection limit: keep trying,
#: ``SlotsExhausted`` once per outage [D + P; I — LC-A.7-3].
SLOTS_EXHAUSTED: Final = _retry("close 4008 / LL 901", event="slots_exhausted")
#: LL 420 — the authentication deadline passed [D v16 p. 9 + P].
AUTH_DEADLINE: Final = _retry("LL 420")
#: LL 503 / the out-of-service header (identifier 5) — restart announced; no
#: different reauthentication (auth §8.3) [D + P].
OUT_OF_SERVICE: Final = _retry("LL 503 / out-of-service", event="out_of_service")
#: LL 477 — invalid token [X; LC-A.2-1]: the machine drops the token (never kills
#: it) and runs the one password login in this pass (T-29).
INVALID_TOKEN: Final = _retry("LL 477", password_login=True)
#: LL 401 on a token command — a machine signal: the first is one fresh-key
#: retry, the second the dead-token branch (auth §4.4a/§4.7); no supervisor action.
TOKEN_REJECTED: Final = _retry("LL 401 (stored token)", log_level="debug")
#: LL 401 during password login below §7.5's bounds — a booting Miniserver;
#: retried quietly [P; I — LC-R.2d-2].
PASSWORD_REJECTED: Final = _retry("LL 401 (password, below the window)", log_level="debug")
#: A credentials rejection the §7.5 predicate escalated [P].
CREDENTIALS_ESCALATED: Final = _final(
    "LL 401 (password, escalated)",
    event="auth_required",
    reason=ErrorReason.INVALID_CREDENTIALS,
    error=LoxoneInvalidCredentialsError,
)
#: close 1000 / 1001 / 1006 / 1011, TCP/network errors, the watchdog timeout.
CONNECTION_LOST: Final = _retry("close 1000/1001/1006/1011, network, watchdog")
#: close 1009 — message too big, after transport §6.5's frame bound.
MESSAGE_TOO_BIG: Final = _retry("close 1009")
#: close 1012 (restart) / 1013 (try again later).
SERVER_RESTART: Final = _retry("close 1012/1013")
#: Any other server-sent close code: survive a code invented after the spec; no
#: auth action, no token decision, no login (transport §7.2).
UNKNOWN_CLOSE_CODE: Final = _retry(
    "close (unlisted)", event="connection_changed", reason=ErrorReason.UNKNOWN_CLOSE_CODE
)
#: An exception raised by this library's own code — propagate (transport §7.2).
PROPAGATE: Final = _final("defect in aioloxone", event=None, reason=None, error=None)

#: Every close code the table names (transport §7.4). An unlisted code falls to
#: :data:`UNKNOWN_CLOSE_CODE` through :func:`close_policy`, never to a stop.
CLOSE_POLICY: Final[Mapping[int, ClosePolicy]] = MappingProxyType(
    {
        4003: USER_BLOCKED,
        4004: PROMPT_RECONNECT,
        4005: PROMPT_RECONNECT,
        4006: USER_DISABLED,
        4007: FIRMWARE_UPDATE,
        4008: SLOTS_EXHAUSTED,
        1000: CONNECTION_LOST,
        1001: CONNECTION_LOST,
        1006: CONNECTION_LOST,
        1011: CONNECTION_LOST,
        1009: MESSAGE_TOO_BIG,
        1012: SERVER_RESTART,
        1013: SERVER_RESTART,
    }
)

#: Every LL/HTTP code the table names (transport §7.4). ``401`` is the
#: password-login row below the escalation window; the escalated and the
#: stored-token readings are :data:`CREDENTIALS_ESCALATED` and :data:`TOKEN_REJECTED`.
LL_POLICY: Final[Mapping[int, ClosePolicy]] = MappingProxyType(
    {
        _LL_UNAUTHORISED: PASSWORD_REJECTED,
        _LL_AUTH_DEADLINE: AUTH_DEADLINE,
        _LL_USER_DISABLED: USER_DISABLED_REPLY,
        _LL_INVALID_TOKEN: INVALID_TOKEN,
        _LL_RESTARTING: OUT_OF_SERVICE,
        _LL_SLOTS_FULL: SLOTS_EXHAUSTED,
    }
)

#: §7.4's table by section: fatal user states, then act-and-continue rows, then
#: transient connection rows, then the two catch-alls. Concatenated in document
#: order; the documentation table in ``docs/transport.md`` is compared with the
#: result by a test.
_FATAL_ROWS: Final[tuple[ClosePolicy, ...]] = (USER_BLOCKED, USER_DISABLED, USER_DISABLED_REPLY, _TOKEN_ONLY_REFUSED)
_ACT_ROWS: Final[tuple[ClosePolicy, ...]] = (
    PROMPT_RECONNECT,
    FIRMWARE_UPDATE,
    SLOTS_EXHAUSTED,
    AUTH_DEADLINE,
    OUT_OF_SERVICE,
    INVALID_TOKEN,
    TOKEN_REJECTED,
    PASSWORD_REJECTED,
    CREDENTIALS_ESCALATED,
)
_TRANSIENT_ROWS: Final[tuple[ClosePolicy, ...]] = (CONNECTION_LOST, MESSAGE_TOO_BIG, SERVER_RESTART)
_CATCH_ALL_ROWS: Final[tuple[ClosePolicy, ...]] = (UNKNOWN_CLOSE_CODE, PROPAGATE)

#: Every row once, in the order of transport §7.4's table.
POLICY_ROWS: Final[tuple[ClosePolicy, ...]] = _FATAL_ROWS + _ACT_ROWS + _TRANSIENT_ROWS + _CATCH_ALL_ROWS


def close_policy(code: int) -> ClosePolicy:
    """Return the row for a server-sent close code; an unlisted one is retryable (transport §7.2)."""
    return CLOSE_POLICY.get(code, UNKNOWN_CLOSE_CODE)


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    """The row one pass ending maps to, plus the codes its events carry.

    Attributes:
        policy: The row.
        close_code: The websocket close code, when a close caused the ending
            (``ConnectionChanged.close_code`` carries exactly this).
        code: The LL/HTTP code, when a reply carried one (``SlotsExhausted.code``).
    """

    policy: ClosePolicy
    close_code: int | None = None
    code: int | None = None


def classify(error: BaseException) -> Decision:  # noqa: PLR0911 - one return per row family
    """Map what ended a pass to its policy row (transport §7.2, §7.4).

    The transient-401 window is not decided here: a credentials rejection maps
    to :data:`PASSWORD_REJECTED`, and the supervisor upgrades it to
    :data:`CREDENTIALS_ESCALATED` when :func:`should_escalate_auth_failure`
    says so. An exception that is no :class:`LoxoneError` is a defect of this
    library and maps to :data:`PROPAGATE`. A library error the table does not
    name — a refusal such as ``token-rights-denied`` or an unsupported answer
    seen on a *reconnect* — is a fact about the server, so it is retried like a
    lost connection rather than stopping the supervisor [P — §7.2's rationale].
    """
    if not isinstance(error, LoxoneError):
        return Decision(policy=PROPAGATE)
    auth = _classify_auth(error)
    if auth is not None:
        return auth
    if error.close_code is not None:
        return Decision(policy=close_policy(error.close_code), close_code=error.close_code, code=error.code)
    if isinstance(error, LoxoneOutOfServiceError) or error.code == _LL_RESTARTING:
        return Decision(policy=OUT_OF_SERVICE, code=error.code)
    if isinstance(error, LoxoneSlotsExhaustedError) or error.code == _LL_SLOTS_FULL:
        return Decision(policy=SLOTS_EXHAUSTED, code=error.code if error.code is not None else _LL_SLOTS_FULL)
    if error.code == _LL_AUTH_DEADLINE:
        return Decision(policy=AUTH_DEADLINE, code=error.code)
    return Decision(policy=CONNECTION_LOST, code=error.code)


def _classify_auth(error: LoxoneError) -> Decision | None:
    """Return the row of an auth-class ending the table names, else ``None``.

    The class decides before the close code: the auth machine turns a 4003/4006
    close into its fatal error (auth §4.10 ``any.close-fatal``), and an LL 423
    carries the user-disabled class with no close at all (T-31), so its flip
    must not claim a close code.
    """
    if isinstance(error, LoxoneUserBlockedError):
        return Decision(policy=USER_BLOCKED, close_code=4003, code=error.code)
    if isinstance(error, LoxoneUserDisabledError):
        if error.code == _LL_USER_DISABLED:
            return Decision(policy=USER_DISABLED_REPLY, code=_LL_USER_DISABLED)
        return Decision(policy=USER_DISABLED, close_code=4006, code=error.code)
    if isinstance(error, LoxoneInvalidCredentialsError):
        return Decision(policy=PASSWORD_REJECTED, code=error.code)
    if isinstance(error, LoxoneTokenError):
        policy = _TOKEN_ONLY_REFUSED if error.reason == ErrorReason.TOKEN_INVALID else INVALID_TOKEN
        return Decision(policy=policy, code=error.code)
    return None


# ------------------------------------------------------------------ pure decisions


def reconnect_backoff_seconds(attempt: int) -> float:
    """Return the unscheduled delay before reconnect attempt ``attempt`` (0-based) (transport §7.3).

    ``min(300, 1 · 2ⁿ)``: 1, 2, 4, … 256, then 300 forever. The caller scales it
    by a jitter factor in [0.5, 1.0]; vectors ``backoff-*``.

    Raises:
        ValueError: ``attempt`` is negative.
    """
    if attempt < 0:
        message = "the attempt count is never negative"
        raise ValueError(message)
    cap = tuning.BACKOFF_CAP_SECONDS
    base = tuning.BACKOFF_BASE_SECONDS
    # 2**n overflows a float near n = 1024; the cap is reached long before that.
    if attempt >= 64:  # noqa: PLR2004 - far past any cap a float base can need
        return cap
    return min(cap, base * 2.0**attempt)


def jitter_bounds(delay: float) -> tuple[float, float]:
    """Return the range the caller's jitter can scale ``delay`` into (transport §7.3, ``jitter-*``)."""
    return delay * tuning.JITTER_MIN, delay * tuning.JITTER_MAX


def reconnect_delay(attempt: int, factor: float, policy: ClosePolicy) -> float:
    """Return the delay before the next pass: the jittered schedule, then the row's floor (§7.3-§7.4).

    Args:
        attempt: The 0-based attempt count after the row's ``reset_backoff``.
        factor: The jitter factor drawn from the injected RNG, in [0.5, 1.0].
        policy: The row that decided the retry.

    Raises:
        ValueError: ``factor`` lies outside the jitter bounds, or the row never
            schedules a pass.
    """
    if not tuning.JITTER_MIN <= factor <= tuning.JITTER_MAX:
        message = "the jitter factor lies outside [0.5, 1.0]"
        raise ValueError(message)
    if policy.min_delay is None:
        message = f"{policy.signal} never schedules a pass"
        raise ValueError(message)
    return max(reconnect_backoff_seconds(attempt) * factor, policy.min_delay)


def should_escalate_auth_failure(consecutive: int, first_failure: float, now: float) -> bool:
    """Return whether consecutive password-login rejections escalate to ``AUTH_REQUIRED`` (transport §7.5).

    Both bounds must hold: at least ``AUTH_ESCALATION_MIN_FAILURES`` consecutive
    rejections **and** at least ``AUTH_ESCALATION_MIN_SECONDS`` since the first
    of them. Below either bound the answer is "keep retrying" — a booting
    Miniserver answers 401 for a while (the 2026-09-02 incident). The thresholds
    are [I], **LC-R.2d-2**; vectors ``escalate-*``.

    Args:
        consecutive: Rejections in a row, this one included.
        first_failure: The clock reading of the first rejection of the run.
        now: The clock reading of this rejection, on the same clock.
    """
    return (
        consecutive >= tuning.AUTH_ESCALATION_MIN_FAILURES and now - first_failure >= tuning.AUTH_ESCALATION_MIN_SECONDS
    )


@dataclass(slots=True)
class AuthFailureLedger:
    """The running count of the transient-401 window (transport §7.5), one per outage or per entry.

    It holds the history :func:`should_escalate_auth_failure` judges and nothing
    else: how many credentials rejections came in a row, and when the first of
    them came. The supervisor keeps one per session for its own passes. A
    caller that builds a **new** client for every setup attempt (Home
    Assistant does) owns one and hands the same object to each client
    (``MiniserverClient(auth_failures=...)``), so the count survives the client
    that saw it; ``connect()`` then applies the same line as the supervisor
    (owner ruling 2026-11-11, contract-pending).

    Every reading passed in must come from one monotonic clock: a ledger
    shared by several clients needs clients that share a clock (the default
    :class:`~aioloxone.transport.websocket.SystemClock` does).

    Attributes:
        failures: Consecutive credentials rejections recorded so far.
        first_failure: The monotonic reading of the first of them, ``None``
            while the ledger is empty.
    """

    failures: int = 0
    first_failure: float | None = None

    def record(self, now: float) -> bool:
        """Record one rejection at monotonic ``now``; return whether it crosses the §7.5 line.

        The answer is :func:`should_escalate_auth_failure` over the updated
        count and the first failure's reading — the one rule, never a copy.
        """
        if self.first_failure is None:
            self.first_failure = now
        self.failures += 1
        return should_escalate_auth_failure(self.failures, self.first_failure, now)

    def clear(self) -> None:
        """Forget the run: a success, or any other ending, breaks "consecutive" (transport §7.5)."""
        self.failures = 0
        self.first_failure = None
