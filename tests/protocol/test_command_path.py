"""The raw-command gate: ``validate_command_path`` (WP-P.8, finding M16).

The rule set is the library's own and the device documents none of it, so every
arm of it is pinned here with the case that made it: the documented shapes that
must pass, the malformed ones that must refuse **before** the wire, and the one
refusal word and class the contract names for "an argument outside its domain".
"""

from __future__ import annotations

import pytest

from aioloxone import validate_command_path
from aioloxone.errors import LoxoneArgumentError
from aioloxone.protocol.commands import validate_command_path as from_commands

#: The command shapes the family documents spell (controls README §Command
#: construction, §Numbers on the wire); every one must pass unchanged.
DOCUMENTED = [
    "on",
    "off",
    "hsv(200,100,100)",
    "temp(100,4483)",
    "getNodeValue/1/a;b",
    "setTimer/1/2/0f1a/0",
    "text/Pause%20%2F%20play%20now",
    "manualPosition/50",
    "moveTo/0.5",
    "changeTo/-1",
]


def test_the_root_export_is_the_one_function() -> None:
    """One way to import it: the root name *is* the module's (finding M16)."""
    assert validate_command_path is from_commands


@pytest.mark.parametrize("path", DOCUMENTED)
def test_a_documented_command_shape_passes_unchanged(path: str) -> None:
    """The gate normalises nothing: the caller's text is what the wire sees."""
    assert validate_command_path(path) == path


@pytest.mark.parametrize(
    ("path", "why"),
    [
        ("", "an empty action segment is no command"),
        ("a//b", "an empty segment would end the route early"),
        ("a/../b", "a dot segment walks the route elsewhere"),
        ("a/%2e%2e/b", "an escaped dot segment is also caught by the escape rule"),
        ("a%2F..%2Fb", "a decoded '/' rebuilds a dot segment across the split"),
        ("..%2Fb", "a decoded '/' at the head rebuilds a dot segment"),
        ("a?x", "a query splices a second route into the path"),
        ("a#x", "a fragment pushes the credential into the fragment"),
        ("a@b", "userinfo is credential material"),
        ("a\\b", "a backslash is a separator on the server side"),
        ("a/b c", "a raw space is not part of a device path"),
        ("a/%zz", "a stray escape is not the route the caller named"),
        ("a/%2E/b", "an escape of a structural character rebuilds the split"),
        ("manualPosition/5O", "a number-shaped argument that is neither a number nor an id"),
        ("manualPosition/nan", "a non-finite number is never a command argument"),
        ("manualPosition/1e400", "an exponent that overflows to infinity is not finite"),
        ("a/b;", "an empty item in a ';' list names nothing"),
        ("a/" + "x" * 200, "past the length ceiling of one action segment"),
    ],
)
def test_a_malformed_path_refuses_before_the_wire(path: str, why: str) -> None:
    """Contract §Errors: the refusal class and word a caller can branch on."""
    with pytest.raises(LoxoneArgumentError) as refused:
        validate_command_path(path)
    assert refused.value.reason == "argument_out_of_range", why
    assert isinstance(refused.value, ValueError), "a refused command is a value error too"


def test_the_refusal_message_names_no_argument() -> None:
    """A credential-shaped argument must not reach a log line (AGENTS.md rule 2)."""
    with pytest.raises(LoxoneArgumentError) as refused:
        validate_command_path("text/secret-value?autht=deadbeef")
    assert "secret-value" not in str(refused.value)
    assert "deadbeef" not in str(refused.value)


def test_a_signed_and_a_hex_argument_both_pass() -> None:
    """The two shapes a digit-leading argument may take, kept apart."""
    assert validate_command_path("setTimer/-1/0f1a") == "setTimer/-1/0f1a"
    assert validate_command_path("moveTo/+0.5") == "moveTo/+0.5"
