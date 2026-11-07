"""Error hierarchy tests (WP-A.2): tree shape, codes, secret-free rendering."""

from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import Any, cast

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from aioloxone import errors

EXPECTED_TREE: dict[str, str | None] = {
    "LoxoneError": None,
    "LoxoneConnectionError": "LoxoneError",
    "LoxoneTimeoutError": "LoxoneConnectionError",
    "LoxoneOutOfServiceError": "LoxoneConnectionError",
    "LoxoneSlotsExhaustedError": "LoxoneConnectionError",
    "LoxoneProtocolError": "LoxoneConnectionError",
    "LoxoneAuthError": "LoxoneError",
    "LoxoneInvalidCredentialsError": "LoxoneAuthError",
    "LoxoneTokenError": "LoxoneAuthError",
    "LoxoneUserBlockedError": "LoxoneAuthError",
    "LoxoneUserDisabledError": "LoxoneAuthError",
    "LoxoneCommandError": "LoxoneError",
    "LoxoneCommandRejected": "LoxoneCommandError",
    "LoxoneSecuredCodeError": "LoxoneCommandError",
    "LoxoneLockedError": "LoxoneCommandError",
    "LoxoneUnsupportedError": "LoxoneError",
}


def test_hierarchy_matches_the_contract() -> None:
    """The inheritance table in docs/contract.md is the whole public tree."""
    assert set(errors.__all__) == set(EXPECTED_TREE)
    for name, parent in EXPECTED_TREE.items():
        cls = getattr(errors, name)
        assert issubclass(cls, errors.LoxoneError)
        if parent is None:
            assert cls is errors.LoxoneError
        else:
            assert cls.__bases__ == (getattr(errors, parent),), name


def test_base_defaults() -> None:
    exc = errors.LoxoneError()
    assert exc.close_code is None
    assert exc.code is None
    assert exc.reason is None
    assert str(exc) == "Loxone operation failed"


def test_str_renders_numeric_context() -> None:
    exc = errors.LoxoneError("boom", close_code=4001, code=500, reason="no-slot")
    assert str(exc) == "boom code=500 close=4001 reason=no-slot"


def test_fatal_close_codes_are_fixed() -> None:
    assert errors.LoxoneUserBlockedError().close_code == 4003
    assert errors.LoxoneUserDisabledError().close_code == 4006
    assert "close=4003" in str(errors.LoxoneUserBlockedError())


def test_rejected_command_carries_ll_code() -> None:
    exc = errors.LoxoneCommandRejected(404)
    assert exc.code == 404
    assert str(exc) == "command rejected code=404"


def test_secured_code_error_is_fixed_500() -> None:
    exc = errors.LoxoneSecuredCodeError()
    assert exc.code == 500
    assert exc.reason is None


def test_locked_and_unsupported_carry_reason() -> None:
    assert errors.LoxoneLockedError("jLocked").reason == "jLocked"
    assert errors.LoxoneUnsupportedError("audioserver").reason == "audioserver"


@pytest.mark.parametrize(
    "exc",
    [
        errors.LoxoneInvalidCredentialsError(),
        errors.LoxoneTokenError(),
        errors.LoxoneUserBlockedError(),
        errors.LoxoneUserDisabledError(),
        errors.LoxoneSecuredCodeError(),
        errors.LoxoneSlotsExhaustedError(code=4008, close_code=4008),
        errors.LoxoneOutOfServiceError(code=503),
        errors.LoxoneTimeoutError(),
    ],
)
def test_messages_look_secret_free(exc: Exception) -> None:
    """Default renderings hold no token/JWT/hash-shaped material (rule 2)."""
    text = str(exc)
    assert not re.search(r"eyJ[A-Za-z0-9_-]{10,}", text), text  # JWT shape
    assert not re.search(r"[0-9a-fA-F]{32,}", text), text  # hash/token shape
    assert "@" not in text  # no URL/user material
    assert "//" not in text
    for word in ("token=", "password=", "hash=", "secret="):  # field names, not values
        assert word not in text, text


def test_base_class_catches_every_library_failure() -> None:
    """Catching LoxoneError catches every library failure."""
    args: dict[str, tuple[Any, ...]] = {
        "LoxoneCommandRejected": (404,),
        "LoxoneLockedError": ("jLocked",),
        "LoxoneUnsupportedError": ("audioserver",),
    }
    for name in errors.__all__:
        cls = getattr(errors, name)
        with pytest.raises(errors.LoxoneError):
            raise cls(*args.get(name, ()))


# ---------------------------------------------------------------------------------------
# Contract v1: the documented table is the source, and the rendering stays secret-free.
# ---------------------------------------------------------------------------------------

CONTRACT = Path("docs/contract.md")

#: The one class `docs/contract.md` §Errors names that `errors.py` does not
#: define — reported as a BLOCKED item in `docs/rework/reports/WP-R.3-contract.md`.
#:
#: CG-G10-8's ruling (accepted 2026-11-04) puts the class in `errors.py` and
#: assigns it to the `contract` lane, and the interface snapshot carries it.
#: `RUN-R.3.md`'s `contract` row and this lane's `LANE.json` targets put
#: `errors.py` under "sentences only, no rebuild" and leave it out of the write
#: set, so a lane cannot resolve the contradiction and the class is not added
#: here. The test below pins the gap rather than hiding it: it fails when the
#: owner rules and the class lands (the gap line then goes away with the
#: ruling), and it fails the moment the table grows a second undocumented name.
DOCUMENTED_AND_MISSING: frozenset[str] = frozenset({"LoxoneArgumentError"})


#: The root of the tree, documented in the sentence above the table ("catch
#: ``LoxoneError`` to catch everything") rather than as a row of its own.
DOCUMENTED_IN_PROSE: frozenset[str] = frozenset({"LoxoneError"})


def contract_error_table() -> set[str]:
    """The exception classes named in `docs/contract.md` §Errors.

    Returns:
        Every ``Loxone*`` class named in the first column of an error-table row.
    """
    text = CONTRACT.read_text(encoding="utf-8")
    section = text.split("## Errors", 1)[1].split("\n## ", 1)[0]
    names: set[str] = set()
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        names.update(re.findall(r"`(Loxone\w+)`", line.split("|")[1]))
    return names


def test_the_documented_error_table_is_the_shipped_hierarchy() -> None:
    """The table a consumer reads and the tree a consumer catches are one list.

    The same pattern as the transport policy-table pin: the prose is the source,
    so a row added to the docs without the class — or a class shipped without
    the row — fails here rather than in an integration flow. The single known
    exception is :data:`DOCUMENTED_AND_MISSING`, a named gate item, not drift.
    """
    table = contract_error_table()
    assert table, "the error table in docs/contract.md must be parseable"
    assert table - set(errors.__all__) == DOCUMENTED_AND_MISSING
    assert set(errors.__all__) - table == DOCUMENTED_IN_PROSE


def test_the_shipped_tree_is_the_whole_public_tree() -> None:
    """No class ships that the hierarchy test above does not place in the tree."""
    assert set(EXPECTED_TREE) == set(errors.__all__)


@pytest.mark.parametrize("reason", ["not_xml", "not_an_object", "oversize-body", "configuration"])
def test_the_documented_refusal_words_travel_on_the_named_class(reason: str) -> None:
    """CG-G10-8: a consumer branches on ``exc.reason``, so the word must survive.

    The words belong to `protocol.md` §10.2 and `transport.md`; this layer only
    pins that the class the contract names for them can carry one and renders
    it, and that the wire words stay on the connection branch so a retry policy
    still catches them.
    """
    exc = errors.LoxoneProtocolError("reply rejected", reason=reason)
    assert exc.reason == reason
    assert f"reason={reason}" in str(exc)
    assert issubclass(errors.LoxoneProtocolError, errors.LoxoneConnectionError)


@given(
    message=st.text(max_size=60),
    code=st.one_of(st.none(), st.integers(min_value=-(2**31), max_value=2**31)),
    close_code=st.one_of(st.none(), st.integers(min_value=0, max_value=65535)),
    reason=st.one_of(st.none(), st.text(max_size=40)),
)
@example(message="boom", code=None, close_code=None, reason=None)
def test_rendering_is_message_plus_numeric_context_and_nothing_else(
    message: str,
    code: int | None,
    close_code: int | None,
    reason: str | None,
) -> None:
    """`docs/contract.md` §Errors: ``str(exc)`` is safe to log, exactly, every time.

    The rendering is the message and the numeric context — nothing else — so a
    property run over arbitrary field values cannot produce a line with an
    unexpected field in it, whatever a caller put in ``message``.
    """
    exc = errors.LoxoneError(message, code=code, close_code=close_code, reason=reason)
    parts = [message]
    if code is not None:
        parts.append(f"code={code}")
    if close_code is not None:
        parts.append(f"close={close_code}")
    if reason is not None:
        parts.append(f"reason={reason}")
    assert str(exc) == " ".join(parts)


#: Every attribute any error class may store: numbers, a boolean, or a short
#: machine word. Anything else — a device answer, a URL, a token — has nowhere
#: to live, which is what the test below checks.
STORED_FIELDS: frozenset[str] = frozenset(
    {
        "close_code",
        "code",
        "reason",
        "secured_code",
        "keepalive_timeout_ms",
        "miniserver_time",
        "allowed",
    }
)


def an_instance(cls: type) -> BaseException:
    """Build one instance of any error class with neutral arguments.

    Args:
        cls: The exception class to construct.

    Returns:
        An instance with every required positional argument filled with ``1``
        and every optional field left at its default.
    """
    required = [
        parameter.default if parameter.default is not inspect.Parameter.empty else 1
        for parameter in inspect.signature(cls).parameters.values()
        if parameter.default is inspect.Parameter.empty and parameter.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    ]
    return cast("BaseException", cls(*required))


SECRET_SHAPED_VALUES = [
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcdefghijklmnop",
    "0123456789abcdef0123456789abcdef0123456789abcdef",
    "https://user:pass@miniserver.invalid/jdev/sps/ios/uuid/on",
]


@pytest.mark.parametrize("value", SECRET_SHAPED_VALUES)
@pytest.mark.parametrize("name", sorted(EXPECTED_TREE))
def test_an_exception_holds_no_field_a_secret_could_hide_in(value: str, name: str) -> None:
    """Rule 2 (`AGENTS.md`): a rendered exception carries no secret, host or token.

    What a class stores is fixed: the message the caller passed, and the numeric
    and word context. A secret-shaped value therefore has nowhere to live in the
    object, and printing any instance of any class cannot surface one — this is
    the test that fails if a future field stores a device answer wholesale.
    """
    exc = an_instance(getattr(errors, name))
    assert set(vars(exc)) <= STORED_FIELDS
    for field in vars(exc).values():
        assert field != value
        assert field is None or isinstance(field, (int, bool)) or (isinstance(field, str) and len(field) <= 40)
    assert value not in str(exc)
    assert value not in repr(exc)
