"""Error hierarchy tests (WP-A.2): tree shape, codes, secret-free rendering."""

from __future__ import annotations

import re
from typing import Any

import pytest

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
