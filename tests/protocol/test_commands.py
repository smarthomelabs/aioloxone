"""Command builder and log-redaction tests (WP-A.4).

Exact wire strings per builder plus the property-style redaction loop:
with random secrets in every builder position, no secret substring may
survive :func:`command_for_log`.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable

import pytest

from aioloxone.protocol import commands

UUID = "c0976d53-0011-a4db-ffff0a0b0c0d0e0f"
FAKE_HASH = "f" * 40
FAKE_USER = "test-user"


def test_builders_exact_strings() -> None:
    """One wire form per row of docs/protocol/auth.md (each builder tested)."""
    assert commands.io(UUID, "On") == f"jdev/sps/io/{UUID}/On"
    assert commands.ios(FAKE_HASH, UUID, "Off") == f"jdev/sps/ios/{FAKE_HASH}/{UUID}/Off"
    assert commands.keyexchange("AB+/=") == "jdev/sys/keyexchange/AB+/="
    assert commands.getkey2(FAKE_USER) == "jdev/sys/getkey2/test-user"
    assert (
        commands.getjwt(FAKE_HASH, FAKE_USER, 4, "9e107d9d-372b-4d4a-8f3c-0a0b0c0d0e0f", "aioloxone")
        == f"jdev/sys/getjwt/{FAKE_HASH}/test-user/4/9e107d9d-372b-4d4a-8f3c-0a0b0c0d0e0f/aioloxone"
    )
    assert commands.authwithtoken(FAKE_HASH, FAKE_USER) == f"authwithtoken/{FAKE_HASH}/test-user"
    assert commands.refreshjwt(FAKE_HASH, FAKE_USER) == f"jdev/sys/refreshjwt/{FAKE_HASH}/test-user"
    assert commands.refreshtoken_legacy(FAKE_HASH, FAKE_USER) == f"jdev/sys/refreshtoken/{FAKE_HASH}/test-user"
    assert commands.checktoken(FAKE_HASH, FAKE_USER) == f"jdev/sys/checktoken/{FAKE_HASH}/test-user"
    assert commands.killtoken(FAKE_HASH, FAKE_USER) == f"jdev/sys/killtoken/{FAKE_HASH}/test-user"
    assert commands.getvisusalt(FAKE_USER) == "jdev/sys/getvisusalt/test-user"
    assert commands.checkuservisupwd(FAKE_HASH) == f"jdev/sps/checkuservisupwd/{FAKE_HASH}"
    assert commands.enablebinstatusupdate() == "jdev/sps/enablebinstatusupdate"
    assert commands.loxappversion3() == "jdev/sps/LoxAPPversion3"
    assert commands.keepalive() == "keepalive"
    assert commands.secured_details(UUID) == f"jdev/sps/io/{UUID}/securedDetails"


def test_refreshtoken_legacy_has_load_bearing_slash() -> None:
    """Fork const.py:75 lacked the trailing slash and glued the hash on."""
    text = commands.refreshtoken_legacy(FAKE_HASH, FAKE_USER)
    assert "/refreshtoken/" in text
    assert not text.removeprefix("jdev/sys/").startswith(f"refreshtoken{FAKE_HASH}")


# --- command_for_log ----------------------------------------------------------


def test_command_for_log_redacts_auth_secrets_but_keeps_paths() -> None:
    """Port of the fork rule (connection.py:108-128): keep path, drop args."""
    assert commands.command_for_log(commands.killtoken(FAKE_HASH, FAKE_USER)) == "jdev/sys/killtoken/…"
    assert commands.command_for_log(commands.getjwt(FAKE_HASH, FAKE_USER, 4, "u-u-i-d", "info")) == "jdev/sys/getjwt/…"
    assert commands.command_for_log(commands.authwithtoken(FAKE_HASH, FAKE_USER)) == "authwithtoken/…"
    assert commands.command_for_log("jdev/sys/enc/someVeryLongBase64Blob") == "jdev/sys/enc/…"
    assert commands.command_for_log("dev/sys/getkey2/x") == "dev/sys/getkey2/…"


def test_command_for_log_keeps_plain_io_commands() -> None:
    """Plain io carries no secret — that is what a debug log is for [O]."""
    cmd = commands.io(UUID, "Pulse")
    assert commands.command_for_log(cmd) == cmd
    details = commands.secured_details(UUID)
    assert commands.command_for_log(details) == details


@pytest.mark.parametrize(
    "builder",
    [
        lambda s: commands.ios(s, UUID, "On"),
        lambda s: commands.getjwt(s, FAKE_USER, 4, s, "aioloxone"),
        lambda s: commands.authwithtoken(s, FAKE_USER),
        lambda s: commands.refreshjwt(s, FAKE_USER),
        lambda s: commands.refreshtoken_legacy(s, FAKE_USER),
        lambda s: commands.checktoken(s, FAKE_USER),
        lambda s: commands.killtoken(s, FAKE_USER),
        commands.checkuservisupwd,
        commands.keyexchange,
        lambda s: f"jdev/sys/enc/{s}",
        commands.getvisusalt,
    ],
    ids=[
        "ios",
        "getjwt",
        "authwithtoken",
        "refreshjwt",
        "refreshtoken",
        "checktoken",
        "killtoken",
        "checkuservisupwd",
        "keyexchange",
        "enc",
        "getvisusalt-user",
    ],
)
def test_command_for_log_drops_every_secret(builder: Callable[[str], str]) -> None:
    """Property-style loop: random secret in, secret gone out."""
    secret = secrets.token_hex(16)
    redacted = commands.command_for_log(builder(secret))
    assert secret not in redacted


# --- credential encoding --------------------------------------------------------


def test_percent_encode_credential_encodes_all_path_breakers_utf8() -> None:
    """Fork API-12 rule; F#8 keeps UTF-8-vs-latin-1 open (docstring points there)."""
    assert commands.percent_encode_credential("Ége") == "%C3%89ge"
    assert commands.percent_encode_credential("a/b?c#d%e") == "a%2Fb%3Fc%23d%25e"
    assert commands.percent_encode_credential("plain user") == "plain%20user"


def test_text_input_value_encodes_only_path_breakers() -> None:
    """F#31 / fork text.py: only % / ? # are encoded, non-ASCII stays raw."""
    assert commands.text_input_value("Küche 21°C") == "Küche 21°C"
    assert commands.text_input_value("open?now") == "open%3Fnow"
    assert commands.text_input_value("a/b#c") == "a%2Fb%23c"


def test_text_input_value_encodes_percent_first() -> None:
    """An existing escape must not pass for one: '%2F' → '%252F'."""
    assert commands.text_input_value("50%") == "50%25"
    assert commands.text_input_value("%2F") == "%252F"
