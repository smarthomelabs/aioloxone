"""The reconnect supervisor: one pass after another, the policy table, back-off (transport §7).

The supervisor owns reconnection completely (transport §7.1): it waits for a
pass to end, looks the ending up in the one policy table
(:func:`aioloxone.transport.policy.classify`), emits the contract events the
row names, sleeps the jittered back-off on the injected clock and runs the next
pass — the whole documented sequence again (open → key exchange → auth →
``enablebinstatusupdate`` → listen). It holds no copy of the schedule or of the
escalation predicate; both are pure functions of the policy module.

Events (transport §1.4, §7.4): the ``ConnectionChanged`` flip goes through the
session's single flip point, which emits only on a real change, so retries
inside one outage emit nothing more. ``SlotsExhausted`` and ``OutOfService``
fire once per outage. A fatal row flips to ``AUTH_REQUIRED``, emits
``AuthRequired(reason)`` and ends :meth:`Supervisor.run` with the contract
error. A defect — an exception that is no library error — propagates
unchanged.

Logging (transport §9.1): one line per outage per row at the row's level,
per-attempt detail at DEBUG. No host, serial, token or credential.
"""

from __future__ import annotations

import asyncio
import logging
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol

from aioloxone.contract import AuthRequired, ConnectionState, OutOfService, SlotsExhausted
from aioloxone.transport.policy import (
    CREDENTIALS_ESCALATED,
    PASSWORD_REJECTED,
    AuthFailureLedger,
    ClosePolicy,
    Decision,
    classify,
    reconnect_delay,
)
from aioloxone.transport.tuning import BACKOFF_RESET_MIN_SECONDS, JITTER_MAX, JITTER_MIN

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aioloxone.contract import SessionEvent
    from aioloxone.errors import LoxoneError
    from aioloxone.transport.websocket import Clock

__all__ = ["Flip", "PassEnding", "Supervisor"]

_LOGGER: Final = logging.getLogger(__name__)
_LEVELS: Final = {"info": logging.INFO, "debug": logging.DEBUG}


@dataclass(frozen=True, slots=True, kw_only=True)
class PassEnding:
    """Why one pass ended, as the supervisor's input.

    Attributes:
        error: The library error that ended the pass (with its ``close_code``).
        connected: Whether the pass reached ``CONNECTED`` before it ended.
        connected_seconds: How long it then stayed connected, on the
            supervisor's clock; ``None`` when it never reached ``CONNECTED``.
            Only a pass connected for at least ``reset_min_seconds`` ends the
            previous outage and starts the schedule over (review M8, §7.3).
    """

    error: LoxoneError
    connected: bool
    connected_seconds: float | None = None


class Flip(Protocol):
    """The session's single ``ConnectionChanged`` point: it emits only on a real change."""

    def __call__(
        self, state: ConnectionState, *, reason: str | None = None, close_code: int | None = None
    ) -> Awaitable[None]:
        """Move the session to ``state`` and emit the flip when it is a change."""
        ...


class Supervisor:
    """Keep a session alive in place: pass after pass, with back-off (transport §7).

    Args:
        run_pass: Runs one whole pass — bootstrap, ``enablebinstatusupdate``,
            listen — and returns its :class:`PassEnding` when it ends. An
            exception it raises is a defect and propagates out of :meth:`run`.
            The session object stays the same across passes, so its
            subscriptions, its structure cache and the auth machine's
            per-session counters carry over (`auth.md` §4.10, T-70).
        flip: The session's flip point (see :class:`Flip`).
        emit: Delivers one contract event to the session's subscribers.
        clock: The time source; the back-off sleeps on it and the 401 window
            reads its monotonic value.
        rng: The jitter source (transport §7.3): ``uniform(0.5, 1.0)`` scales
            each scheduled delay. Inject a seeded one in tests.
        reset_min_seconds: Seconds a pass must stay connected before its ending
            is a new outage that starts the schedule over (§7.3, review M8).
    """

    def __init__(  # noqa: PLR0913 - the hooks are each one seam
        self,
        run_pass: Callable[[], Awaitable[PassEnding]],
        *,
        flip: Flip,
        emit: Callable[[SessionEvent], Awaitable[None]],
        clock: Clock,
        rng: random.Random | None = None,
        reset_min_seconds: float = BACKOFF_RESET_MIN_SECONDS,
    ) -> None:
        """Hold the hooks; nothing runs until :meth:`run`."""
        self._run_pass = run_pass
        self._flip = flip
        self._emit = emit
        self._clock = clock
        self._rng = rng or random.Random()  # noqa: S311 - jitter spreads reconnects; it guards no secret
        self._reset_min_seconds = reset_min_seconds
        self._task: asyncio.Task[object] | None = None
        self._closed = False
        self._stopped = False
        self._attempt = 0
        self._reconnects = 0
        self._next_delay: float | None = None
        # Per outage: which rows were logged at their level, which events fired.
        self._logged: set[str] = set()
        self._slots_reported = False
        self._out_of_service_reported = False
        # The transient-401 window (transport §7.5): the supervisor's own ledger,
        # never the caller's connect() ledger (contract-pending, ruling 2026-11-11).
        self._auth_window = AuthFailureLedger()

    @property
    def reconnects(self) -> int:
        """Return the reconnect passes this supervisor started (``SessionStats.reconnects``)."""
        return self._reconnects

    @property
    def next_delay(self) -> float | None:
        """Return the delay the latest decision scheduled, in seconds (a diagnostics readout)."""
        return self._next_delay

    async def run(self, ending: PassEnding | None = None) -> None:
        """Supervise until :meth:`close` or a final row (transport §7.1-§7.6).

        Args:
            ending: The ending of a pass that already ran (the session's first
                pass, armed by ``start_updates()``); ``None`` runs a pass first.

        Raises:
            LoxoneError: A fatal row's contract error (4003, 4006, LL 423, an
                escalated credentials rejection), after ``AUTH_REQUIRED``.
            Exception: A defect from ``run_pass``, unchanged.
        """
        if self._closed or self._stopped:
            return
        self._task = asyncio.current_task()
        try:
            if ending is None:
                ending = await self._run_pass()
            while True:
                delay = await self._decide(ending)
                _LOGGER.debug("next pass in %.1f s (attempt %d)", delay, self._attempt)
                await self._clock.sleep(delay)
                if self._stopped:
                    return  # stopped while the back-off ended: no pass after the latch (§7.6)
                self._reconnects += 1
                ending = await self._run_pass()
        except asyncio.CancelledError:
            if not self._closed:
                raise
            task = asyncio.current_task()
            if task is not None:
                task.uncancel()
        finally:
            self._task = None

    def stop(self) -> None:
        """Latch: no pass starts after this call, even one whose back-off already ended (transport §7.6).

        Synchronous, so the session's ``close()`` sets it in the same tick as
        its own latch; :meth:`close` then ends what is running.
        """
        self._stopped = True

    async def close(self) -> None:
        """Stop supervising: during a back-off or a pass, within one tick (transport §7.6). Idempotent."""
        self._stopped = True
        if self._closed:
            return
        self._closed = True
        task = self._task
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            await asyncio.wait({task})

    async def _decide(self, ending: PassEnding) -> float:
        """Apply the row of ``ending``: events, then the delay before the next pass.

        Raises:
            LoxoneError: the row is final; ``AUTH_REQUIRED`` was emitted first.
        """
        if ending.connected and (ending.connected_seconds or 0.0) >= self._reset_min_seconds:
            self._start_outage()
        decision = self._escalate(classify(ending.error))
        policy = decision.policy
        self._log(policy, decision, ending.error)
        if not policy.retry:
            await self._flip(ConnectionState.AUTH_REQUIRED, reason=policy.reason, close_code=decision.close_code)
            if policy.event == "auth_required" and policy.reason is not None:
                await self._emit(AuthRequired(reason=policy.reason))
            raise ending.error
        flip_reason = policy.reason if policy.event == "connection_changed" else None
        await self._flip(ConnectionState.RECONNECTING, reason=flip_reason, close_code=decision.close_code)
        await self._once_per_outage(policy, decision)
        if policy.reset_backoff:
            self._attempt = 0
        delay = reconnect_delay(self._attempt, self._rng.uniform(JITTER_MIN, JITTER_MAX), policy)
        self._attempt += 1
        self._next_delay = delay
        return delay

    def _start_outage(self) -> None:
        """Start a new outage: the schedule, the once-per-outage flags and the log set start over.

        Only a pass connected for ``reset_min_seconds`` is a new outage (§7.3,
        review M8): a pass that flaps right after ``CONNECTED`` is the same
        outage continuing, so its row still fires once and the schedule keeps
        advancing.
        """
        self._attempt = 0
        self._logged = set()
        self._slots_reported = False
        self._out_of_service_reported = False
        self._auth_window.clear()  # "consecutive" (transport §7.5) never spans a connected pass

    def _escalate(self, decision: Decision) -> Decision:
        """Count a password-login rejection and escalate it past the §7.5 window; reset on anything else."""
        if decision.policy is not PASSWORD_REJECTED:
            self._auth_window.clear()
            return decision
        if self._auth_window.record(self._clock.monotonic()):
            return Decision(policy=CREDENTIALS_ESCALATED, close_code=decision.close_code, code=decision.code)
        return decision

    async def _once_per_outage(self, policy: ClosePolicy, decision: Decision) -> None:
        """Emit the row's informational event the first time the outage meets it."""
        if policy.event == "slots_exhausted" and not self._slots_reported:
            self._slots_reported = True
            code = decision.close_code if decision.close_code is not None else decision.code
            await self._emit(SlotsExhausted(code=code if code is not None else 0))
        elif policy.event == "out_of_service" and not self._out_of_service_reported:
            self._out_of_service_reported = True
            await self._emit(OutOfService())

    def _log(self, policy: ClosePolicy, decision: Decision, error: LoxoneError) -> None:
        """One line per row per outage at the row's level; every repeat at DEBUG (transport §9.1)."""
        level = _LEVELS[policy.log_level] if policy.signal not in self._logged else logging.DEBUG
        self._logged.add(policy.signal)
        action = "reconnecting" if policy.retry else "giving up"
        _LOGGER.log(
            level,
            "Miniserver pass ended (%s: %s, close code %s); %s",
            policy.signal,
            type(error).__name__,
            decision.close_code,
            action,
        )
