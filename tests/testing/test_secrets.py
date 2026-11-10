"""Synthetic-only and no secrets in the clear (``docs/spec/testing.md`` §1.2; ``auth.md`` §9.1).

The kit's own values are invented, its recorded commands keep their text out
of ``repr``, a user's password never prints, nothing the fake does writes a
credential to a log, and a token travels only inside an ``fenc`` reply value —
never in a clear frame.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable

import pytest

from aioloxone.protocol import commands
from aioloxone.testing import UserAccount, default_structure
from aioloxone.testing import structures as synthetic
from aioloxone.testing.server import FAKE_PASSWORD, SentCommand

from .conftest import RawClient

Connect = Callable[..., Awaitable[RawClient]]
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{16}")


def test_every_id_of_the_default_house_is_a_synthetic_constant() -> None:
    constants = {value for name, value in vars(synthetic).items() if name.isupper() and isinstance(value, str)}
    ids = set(_UUID.findall(str(default_structure())))
    assert ids
    assert ids <= constants
    assert all(value.startswith("0f1e5a17-") for value in ids)


def test_reprs_hide_command_text_and_passwords() -> None:
    sent = SentCommand(command="jdev/sps/ios/abcdef/x/y", route="jdev/sps/ios")
    assert "abcdef" not in repr(sent)
    assert FAKE_PASSWORD not in repr(UserAccount(password=FAKE_PASSWORD))


async def test_a_full_pass_logs_no_credential_and_sends_no_token_in_clear(
    raw: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    visu_code = "fake-distinct-visu"
    client = await raw(visu_code=visu_code)
    await client.authenticate()
    await client.token_command(commands.refreshjwt)
    assert (await client.secured("0f1e5a17-6002-4a01-a1b2c3d4e5f66002", "pulse", code=visu_code)).code == 200
    await client.enable_status()
    tokens = client.fake.issued_tokens
    assert len(tokens) == 2
    clear = [frame for frame in client.frames if isinstance(frame, str)]
    for secret in (*tokens, FAKE_PASSWORD, visu_code):
        assert all(secret not in frame for frame in clear)
        assert secret not in caplog.text
