"""No secret leaves the fake through a ``repr``, a log line or an error message.

AGENTS.md rule 2 is absolute, and the fake is the component that *holds* the
secrets of a test session: passwords, challenge salts and keys, HMACs and the
tokens it issues.  A test that debug-prints ``fake.sent`` — which is exactly
what a failing assertion does — must not therefore print a credential, and a CI
job run with ``--log-cli-level=DEBUG`` must not print one either.

The check is deliberately blunt: every blob of 32 or more characters that is
not a uuid, plus the configured credential, visualisation code, API key and
every issued token, must be absent from every ``repr`` and every log record.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from aioloxone.errors import LoxoneInvalidCredentialsError
from aioloxone.protocol import commands
from aioloxone.protocol.crypto import HashAlg, hmac_hex, user_password_hash
from aioloxone.protocol.ll import LLResponse
from aioloxone.testing import (
    SECURED_ACTION_UUID,
    SWITCH_ACTION_UUID,
    FakeMiniserver,
    Fault,
    UserAccount,
)

from .harness import DEFAULT_PW, DriverFactory

if TYPE_CHECKING:
    import aiohttp


#: Anything this long that is not a uuid is a key, hash or token.
_MIN_SECRET_LENGTH = 32


def _is_uuid(text: str) -> bool:
    try:
        uuid.UUID(text)
    except ValueError:
        return False
    return True


def _credential_shapes(text: str) -> set[str]:
    """Everything in a command-ish ``text`` that could be a key, hash or token."""
    return {
        part for part in text.replace("?", "/").split("/") if len(part) >= _MIN_SECRET_LENGTH and not _is_uuid(part)
    }


def _secrets_of(fake: FakeMiniserver) -> set[str]:
    """The values this device holds or has seen that must never surface."""
    secrets = {fake.config.credential, fake.config.visu_code, fake.config.api_key}
    secrets.update(fake.tokens_issued)
    for record in fake.sent:
        secrets.update(_credential_shapes(record.command))
    return {secret for secret in secrets if secret}


def _visu_hash(challenge: dict[str, object], code: str) -> str:
    """The visualisation hash a client presents for ``code``. [D v16.0 p. 34]"""
    alg = HashAlg.parse(str(challenge["hashAlg"]))
    return hmac_hex(alg, str(challenge["key"]), user_password_hash(alg, code, str(challenge["salt"])))


@pytest.fixture
async def busy_device(
    fake_miniserver: FakeMiniserver,
    client_session: aiohttp.ClientSession,
    driver_factory: DriverFactory,
) -> FakeMiniserver:
    """One device that saw a login, a refresh, a secured write and a wrong password."""
    now = datetime.now(UTC)
    driver = await driver_factory.create(fake_miniserver)
    await driver.authenticate(now, http=client_session)
    await driver.refresh(now + timedelta(days=3))  # three days in: the 7-day token is due

    challenge = await driver.send(commands.getvisusalt("loxone"))
    assert isinstance(challenge, LLResponse)
    assert isinstance(challenge.value, dict)
    hash_value = _visu_hash(challenge.value, fake_miniserver.config.visu_code)
    await driver.send(commands.ios(hash_value, SECURED_ACTION_UUID, "on"), encrypted=True)
    await driver.send(commands.checkuservisupwd(hash_value))
    await driver.send(f"authwithtoken/{hash_value}/loxone")
    await driver.send(commands.io(SWITCH_ACTION_UUID, "on"))

    mistaken = await driver_factory.create(fake_miniserver, secret=f"{DEFAULT_PW}-not-it")
    with pytest.raises(LoxoneInvalidCredentialsError):
        await mistaken.authenticate(datetime.now(UTC), http=client_session)
    return fake_miniserver


def test_no_command_repr_carries_a_secret(busy_device: FakeMiniserver) -> None:
    """``repr(fake.sent)`` is what a failing assertion prints — keep it clean."""
    secrets = _secrets_of(busy_device)
    assert secrets, "the scenario must have produced something worth hiding"
    rendered = "\n".join([repr(record) for record in busy_device.sent] + [str(busy_device.sent)])
    assert not [secret for secret in secrets if secret in rendered]


def test_a_command_repr_is_still_useful(busy_device: FakeMiniserver) -> None:
    """Redaction that hides everything is no redaction at all: keep the routing."""
    assert busy_device.sent, "the scenario must have left a log"
    rendered = "\n".join(repr(record) for record in busy_device.sent)
    assert "jdev/sys/getjwt" in rendered
    assert "authwithtoken" in rendered
    # ``command_for_log`` keeps plain io commands readable and truncates the
    # auth/secured ones, which is exactly the split this test asserts on.
    assert SWITCH_ACTION_UUID in rendered
    assert SECURED_ACTION_UUID not in rendered
    assert all(record.args for record in busy_device.sent if record.route == "authwithtoken")
    token_command = next(record for record in busy_device.sent if record.route == "authwithtoken")
    assert not [shape for shape in _credential_shapes(token_command.command) if shape in repr(token_command)]


async def test_no_log_record_carries_a_secret(
    busy_device: FakeMiniserver,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """``--log-cli-level=DEBUG`` on a test run has to be safe too. [rule 2]"""
    caplog.set_level(logging.DEBUG)
    busy_device.inject(Fault.STALL)
    busy_device.push(next(iter(busy_device.states)), 1.0)
    busy_device.inject(Fault.GARBAGE_HEADER)
    await busy_device.stop()
    secrets = _secrets_of(busy_device)
    text = "\n".join(
        [record.getMessage() for record in caplog.records]
        + [str(record.args) for record in caplog.records]
        + [f"{record.name}:{record.levelname}" for record in caplog.records]
    )
    assert not [secret for secret in secrets if secret in text]


def test_user_account_repr_hides_the_password() -> None:
    """The account object is the one place a credential lives in plain sight."""
    account = UserAccount(password=DEFAULT_PW)
    assert DEFAULT_PW not in repr(account)
    assert DEFAULT_PW not in str(account)
    assert "SHA256" in repr(account)


def test_the_fake_itself_has_a_neutral_repr(busy_device: FakeMiniserver) -> None:
    """No state store, no users, no secret in ``repr(fake)``."""
    rendered = repr(busy_device)
    assert busy_device.config.credential not in rendered
    assert "states=" not in rendered
    assert busy_device.tokens_issued
    assert busy_device.tokens_issued[-1] not in rendered
