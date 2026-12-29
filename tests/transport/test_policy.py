"""The policy table and the pure reconnect decisions (transport §7.2-§7.5, §10).

The vector families ``close-*``, ``code-*``, ``backoff-*``, ``jitter-*`` and
``escalate-*`` of ``docs/spec/vectors/transport.json`` are matched exactly: every
``close-*``/``code-*`` case carries all nine keys of the §7.4 row schema, and a
row that gains or loses a column fails here, not in a reviewer's memory.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from aioloxone.errors import (
    LoxoneAuthError,
    LoxoneConnectionError,
    LoxoneInvalidCredentialsError,
    LoxoneOutOfServiceError,
    LoxoneProtocolError,
    LoxoneSlotsExhaustedError,
    LoxoneTimeoutError,
    LoxoneTokenError,
    LoxoneUnsupportedError,
    LoxoneUserBlockedError,
    LoxoneUserDisabledError,
)
from aioloxone.transport import policy
from aioloxone.transport.policy import (
    CLOSE_POLICY,
    FATAL_CLOSE_CODES,
    LL_POLICY,
    POLICY_ROWS,
    AuthFailureLedger,
    ClosePolicy,
    classify,
    close_policy,
    jitter_bounds,
    reconnect_backoff_seconds,
    reconnect_delay,
    should_escalate_auth_failure,
)

_ROOT = Path(__file__).resolve().parents[2]
_CASES: list[dict[str, Any]] = json.loads((_ROOT / "docs/spec/vectors/transport.json").read_text(encoding="utf-8"))[
    "cases"
]
_ROW_KEYS = {
    "retry",
    "fatal",
    "min_delay",
    "reset_backoff",
    "password_login",
    "event",
    "reason",
    "error",
    "log_level",
}


def _family(*names: str) -> list[dict[str, Any]]:
    return [case for case in _CASES if case["id"].rsplit("-", 1)[0] in names]


def _row_for(action: int | str) -> ClosePolicy:
    """The row a vector's ``close_action`` names: a close code, or ``ll-<code>``."""
    if isinstance(action, int):
        return close_policy(action)
    return LL_POLICY[int(action.removeprefix("ll-"))]


_ROW_CASES = _family("close", "code")


@pytest.mark.parametrize("case", _ROW_CASES, ids=[case["id"] for case in _ROW_CASES])
def test_every_close_and_code_vector_matches_its_row_exactly(case: dict[str, Any]) -> None:
    assert set(case["expect"]) == _ROW_KEYS  # the vector itself is complete (§7.4 "matching is exact")
    assert _row_for(case["given"]["close_action"]).as_row() == case["expect"]


_BACKOFF = _family("backoff")


@pytest.mark.parametrize("case", _BACKOFF, ids=[case["id"] for case in _BACKOFF])
def test_the_backoff_schedule(case: dict[str, Any]) -> None:
    assert reconnect_backoff_seconds(case["given"]["backoff_attempt"]) == case["expect"]


_JITTER = _family("jitter")


@pytest.mark.parametrize("case", _JITTER, ids=[case["id"] for case in _JITTER])
def test_the_jitter_bounds(case: dict[str, Any]) -> None:
    assert list(jitter_bounds(case["given"]["jitter_bounds"])) == case["expect"]


_ESCALATE = _family("escalate")


@pytest.mark.parametrize("case", _ESCALATE, ids=[case["id"] for case in _ESCALATE])
def test_the_escalation_window(case: dict[str, Any]) -> None:
    given = case["given"]["escalate"]
    assert should_escalate_auth_failure(given["consecutive"], given["first_failure"], given["now"]) is case["expect"]


def test_the_escalation_needs_both_bounds() -> None:
    """The conjunction of §7.5: five failures in one second, or one failure over an hour, never escalate."""
    assert not should_escalate_auth_failure(50, 0.0, 1.0)
    assert not should_escalate_auth_failure(1, 0.0, 3600.0)
    assert should_escalate_auth_failure(5, 0.0, 300.0)


@pytest.mark.parametrize("case", _ESCALATE, ids=[case["id"] for case in _ESCALATE])
def test_the_ledger_answers_the_escalation_vectors(case: dict[str, Any]) -> None:
    """The ledger holds the history; the answer is the one predicate's (transport §7.5, ruling 2026-11-11)."""
    given = case["given"]["escalate"]
    ledger = AuthFailureLedger(failures=given["consecutive"] - 1, first_failure=given["first_failure"])
    assert ledger.record(given["now"]) is case["expect"]
    assert ledger.failures == given["consecutive"]


def test_the_ledger_keeps_the_first_reading_and_clears() -> None:
    ledger = AuthFailureLedger()
    verdicts = [ledger.record(now) for now in (10.0, 20.0, 30.0, 40.0)]
    assert verdicts == [False] * 4
    assert (ledger.failures, ledger.first_failure) == (4, 10.0)
    assert ledger.record(309.0) is False  # five failures, but 299 s since the first
    assert ledger.record(310.0) is True  # six failures spanning 300 s
    ledger.clear()
    assert (ledger.failures, ledger.first_failure) == (0, None)
    assert ledger.record(1000.0) is False
    assert (ledger.failures, ledger.first_failure) == (1, 1000.0)


def test_the_schedule_doubles_to_the_cap_and_stays_there() -> None:
    assert [reconnect_backoff_seconds(n) for n in range(11)] == [1, 2, 4, 8, 16, 32, 64, 128, 256, 300, 300]
    assert reconnect_backoff_seconds(10_000) == 300  # no float overflow far past the cap
    with pytest.raises(ValueError, match="negative"):
        reconnect_backoff_seconds(-1)


def test_the_delay_applies_the_jitter_then_the_floor() -> None:
    assert reconnect_delay(3, 0.5, policy.CONNECTION_LOST) == 4.0
    assert reconnect_delay(3, 1.0, policy.CONNECTION_LOST) == 8.0
    assert reconnect_delay(0, 0.5, policy.FIRMWARE_UPDATE) == 60.0  # the 4007 floor wins
    assert reconnect_delay(9, 1.0, policy.FIRMWARE_UPDATE) == 300.0  # the schedule wins past the floor
    with pytest.raises(ValueError, match="jitter"):
        reconnect_delay(0, 0.4, policy.CONNECTION_LOST)
    with pytest.raises(ValueError, match="jitter"):
        reconnect_delay(0, 1.01, policy.CONNECTION_LOST)
    with pytest.raises(ValueError, match="never schedules"):
        reconnect_delay(0, 1.0, policy.USER_BLOCKED)


# ---------------------------------------------------------------- the table's invariants


def test_the_fatal_set_is_exactly_4003_and_4006_and_no_retry_path_reaches_it() -> None:
    """AGENTS.md: never retry 4003/4006 — the unreachability test of transport §Improvements."""
    assert frozenset({4003, 4006}) == FATAL_CLOSE_CODES
    for code in FATAL_CLOSE_CODES:
        row = close_policy(code)
        assert row.fatal
        assert not row.retry
        assert row.min_delay is None
        assert classify(LoxoneConnectionError(close_code=code)).policy is row
    retryable = {code for code, row in CLOSE_POLICY.items() if row.retry}
    assert not retryable & FATAL_CLOSE_CODES


def test_an_unlisted_close_code_is_retryable_never_a_stop() -> None:
    for code in (4009, 4999, 1002, 1014, 3000):
        assert code not in CLOSE_POLICY
        decision = classify(LoxoneConnectionError(close_code=code))
        assert decision.policy is policy.UNKNOWN_CLOSE_CODE
        assert decision.policy.retry
        assert decision.close_code == code


def test_a_row_refuses_an_inconsistent_schema() -> None:
    with pytest.raises(ValueError, match="negation"):
        ClosePolicy(
            signal="x",
            retry=True,
            fatal=True,
            min_delay=0.0,
            reset_backoff=False,
            password_login=False,
            event=None,
            reason=None,
            error=None,
            log_level="info",
        )
    with pytest.raises(ValueError, match="min_delay"):
        ClosePolicy(
            signal="x",
            retry=False,
            fatal=True,
            min_delay=0.0,
            reset_backoff=False,
            password_login=False,
            event=None,
            reason=None,
            error=None,
            log_level="info",
        )


def test_reason_words_are_the_closed_list() -> None:
    """Transport §10: the reason column is part of the closed word list."""
    allowed = {
        "user-blocked",
        "user-disabled",
        "firmware-update",
        "invalid-credentials",
        "token-invalid",
        "unknown-close-code",
    }
    assert {row.reason for row in POLICY_ROWS if row.reason is not None} == allowed


def test_every_row_is_listed_once_and_every_mapped_row_is_listed() -> None:
    assert len(set(map(id, POLICY_ROWS))) == len(POLICY_ROWS)
    listed = set(map(id, POLICY_ROWS))
    assert {id(row) for row in [*CLOSE_POLICY.values(), *LL_POLICY.values()]} <= listed


# ---------------------------------------------------------------- classification


@pytest.mark.parametrize(
    ("error", "row", "close_code", "code"),
    [
        (LoxoneUserBlockedError(reason="user-blocked"), policy.USER_BLOCKED, 4003, None),
        (LoxoneUserDisabledError(reason="user-disabled", code=4006), policy.USER_DISABLED, 4006, 4006),
        (LoxoneUserDisabledError(reason="user-disabled", code=423), policy.USER_DISABLED_REPLY, None, 423),
        (LoxoneInvalidCredentialsError(code=401), policy.PASSWORD_REJECTED, None, 401),
        (LoxoneTokenError(code=477), policy.INVALID_TOKEN, None, 477),
        (LoxoneConnectionError(close_code=4004), policy.PROMPT_RECONNECT, 4004, None),
        (LoxoneConnectionError(close_code=4005), policy.PROMPT_RECONNECT, 4005, None),
        (LoxoneConnectionError(close_code=4007), policy.FIRMWARE_UPDATE, 4007, None),
        (LoxoneConnectionError(close_code=4008), policy.SLOTS_EXHAUSTED, 4008, None),
        (LoxoneConnectionError(close_code=1009), policy.MESSAGE_TOO_BIG, 1009, None),
        (LoxoneConnectionError(close_code=1012), policy.SERVER_RESTART, 1012, None),
        (LoxoneOutOfServiceError(), policy.OUT_OF_SERVICE, None, None),
        (LoxoneConnectionError(reason="keyexchange-rejected", code=503), policy.OUT_OF_SERVICE, None, 503),
        (LoxoneSlotsExhaustedError(code=901), policy.SLOTS_EXHAUSTED, None, 901),
        (LoxoneSlotsExhaustedError(), policy.SLOTS_EXHAUSTED, None, 901),
        (LoxoneConnectionError(reason="token-command-refused", code=901), policy.SLOTS_EXHAUSTED, None, 901),
        (LoxoneConnectionError(reason="auth-deadline", code=420), policy.AUTH_DEADLINE, None, 420),
        (LoxoneTimeoutError(), policy.CONNECTION_LOST, None, None),
        (LoxoneProtocolError(), policy.CONNECTION_LOST, None, None),
        (LoxoneConnectionError(reason="token-refresh-failed"), policy.CONNECTION_LOST, None, None),
        (LoxoneAuthError(reason="token-rights-denied", code=403), policy.CONNECTION_LOST, None, 403),
        (LoxoneUnsupportedError("route", reason="route-unknown"), policy.CONNECTION_LOST, None, None),
        (TypeError("a defect"), policy.PROPAGATE, None, None),
    ],
)
def test_each_ending_maps_to_its_row(
    error: BaseException, row: ClosePolicy, close_code: int | None, code: int | None
) -> None:
    decision = classify(error)
    assert decision.policy is row
    assert decision.close_code == close_code
    assert decision.code == code


# ---------------------------------------------------------------- the docs table is the code's


def _rendered_table() -> str:
    header = (
        "| Signal | retry | fatal | min_delay | reset_backoff | password_login | event | reason | error | log_level |\n"
        "|---|---|---|---|---|---|---|---|---|---|"
    )
    lines = [header]
    for row in POLICY_ROWS:
        cells = [row.signal] + [_cell(value) for value in row.as_row().values()]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _cell(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return f"`{value}`" if isinstance(value, str) else str(value)


@pytest.mark.skipif(
    not (_ROOT / "docs/transport.md").exists(),
    reason="docs/transport.md is repository documentation and does not ship in the sdist (finding L-M9)",
)
def test_the_documentation_table_is_the_policy_table() -> None:
    """Transport §10: the consumer documentation table cannot drift from ``POLICY_ROWS``."""
    text = (_ROOT / "docs/transport.md").read_text(encoding="utf-8")
    found = re.search(r"<!-- policy-table:start -->\n(.*?)\n<!-- policy-table:end -->", text, re.DOTALL)
    assert found is not None, "docs/transport.md lost its policy-table markers"
    assert found.group(1) == _rendered_table(), "regenerate the table:\n" + _rendered_table()
