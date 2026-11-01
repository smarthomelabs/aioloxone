"""Secured commands: the visualisation hash of ``getvisusalt``/``ios``.

The hash is always the A.4 primitive [D v16.0 p. 34]:

.. code-block:: text

    HMAC-SHA256(key = challenge.key, msg = UPPER(hash(code + ":" + challenge.salt)))

so a test proves the fake implements the *documented* algebra and not merely
its own.  Success is still judged on the state, never on the ``Code 200``
(AGENTS.md rule 7).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from aioloxone.protocol import commands
from aioloxone.protocol.crypto import HashAlg, hmac_hex, user_password_hash
from aioloxone.protocol.ll import LLResponse, parse_ll
from aioloxone.testing import SECURED_ACTION_UUID, FakeMiniserverConfig

from .harness import Driver, DriverFactory

if TYPE_CHECKING:
    from aioloxone.testing import FakeMiniserverFactory


def _visu_hash(challenge: dict[str, Any], code: str) -> str:
    """The hash a client presents for ``code`` given one ``getvisusalt`` reply."""
    alg = HashAlg.parse(str(challenge["hashAlg"]))
    return hmac_hex(alg, str(challenge["key"]), user_password_hash(alg, code, str(challenge["salt"])))


async def _challenge(driver: Driver, *, user: str = "loxone") -> dict[str, Any]:
    """Run ``getvisusalt`` and return its ``{key, salt, hashAlg}`` payload."""
    reply = await driver.send(commands.getvisusalt(user))
    assert isinstance(reply, LLResponse)
    assert reply.code == 200
    assert isinstance(reply.value, dict)
    return reply.value


async def test_getvisusalt_answers_a_challenge_on_an_unauthenticated_socket(
    driver: Driver,
) -> None:
    """[D p. 34] the challenge needs no token, and the fake never rejects a user.

    It is not one of the encrypted-only commands, so it travels in the clear
    like firmware answers it [O R4 §2.5].
    """
    challenge = await _challenge(driver)
    assert HashAlg.parse(str(challenge["hashAlg"])) is HashAlg.SHA256
    bytes.fromhex(str(challenge["key"]))
    bytes.fromhex(str(challenge["salt"]))


async def test_secured_write_with_the_right_code_moves_the_state(
    connected_driver: Driver,
) -> None:
    """getvisusalt → hash → ``jdev/sps/ios``, verified by reading the state back."""
    fake = connected_driver.fake
    fake.echo(SECURED_ACTION_UUID, "on", SECURED_ACTION_UUID)
    challenge = await _challenge(connected_driver)
    hash_value = _visu_hash(challenge, fake.config.visu_code)
    reply = await connected_driver.send(commands.ios(hash_value, SECURED_ACTION_UUID, "on"), encrypted=True)
    assert isinstance(reply, LLResponse)
    assert (reply.code, reply.value) == (200, "OK")
    assert fake.states[SECURED_ACTION_UUID] == 1.0
    record = fake.sent[-1]
    assert (record.route, record.secured, record.encrypted) == ("jdev/sps/ios", True, True)


async def test_wrong_visu_code_answers_500_and_changes_nothing(
    connected_driver: Driver,
) -> None:
    """[D p. 34] ``Code 500`` is the wrong-visualisation-password answer.

    The state is the proof: had the fake applied the command anyway, the
    reply code alone would have looked fine.
    """
    fake = connected_driver.fake
    fake.echo(SECURED_ACTION_UUID, "on", SECURED_ACTION_UUID)
    challenge = await _challenge(connected_driver)
    wrong = f"{fake.config.visu_code}-not-it"
    reply = await connected_driver.send(
        commands.ios(_visu_hash(challenge, wrong), SECURED_ACTION_UUID, "on"), encrypted=True
    )
    assert isinstance(reply, LLResponse)
    assert reply.code == 500
    assert fake.states[SECURED_ACTION_UUID] == 0.0


async def test_one_challenge_releases_exactly_one_command(
    connected_driver: Driver,
) -> None:
    """[D p. 34] the challenge is single-use: the replay of its hash is refused."""
    fake = connected_driver.fake
    fake.echo(SECURED_ACTION_UUID, "on", SECURED_ACTION_UUID)
    hash_value = _visu_hash(await _challenge(connected_driver), fake.config.visu_code)
    first = await connected_driver.send(commands.ios(hash_value, SECURED_ACTION_UUID, "on"), encrypted=True)
    second = await connected_driver.send(commands.ios(hash_value, SECURED_ACTION_UUID, "off"), encrypted=True)
    assert isinstance(first, LLResponse)
    assert first.code == 200
    assert isinstance(second, LLResponse)
    assert second.code == 500
    assert fake.states[SECURED_ACTION_UUID] == 1.0  # the "off" never landed


async def test_secured_write_without_a_challenge_is_refused(
    connected_driver: Driver,
) -> None:
    """The fake's [I] LC-A.5-1 stand-in for firmware's replay protection."""
    fake = connected_driver.fake
    hash_value = _visu_hash(await _challenge(connected_driver), fake.config.visu_code)
    await connected_driver.send(commands.ios(hash_value, SECURED_ACTION_UUID, "on"), encrypted=True)
    reply = await connected_driver.send(commands.ios(hash_value, SECURED_ACTION_UUID, "on"), encrypted=True)
    assert isinstance(reply, LLResponse)
    assert reply.code == 500


async def test_challenge_requirement_is_a_knob(
    driver_factory: DriverFactory,
    fake_miniserver_factory: FakeMiniserverFactory,
) -> None:
    """``require_visu_challenge=False`` lets a test skip the dance entirely."""
    fake = await fake_miniserver_factory.create(FakeMiniserverConfig(require_visu_challenge=False))
    fake.echo(SECURED_ACTION_UUID, "on", SECURED_ACTION_UUID)
    client = await driver_factory.create(fake)
    await client.keyexchange(client.http)
    reply = await client.send(commands.ios("0" * 64, SECURED_ACTION_UUID, "on"), encrypted=True)
    assert isinstance(reply, LLResponse)
    assert reply.code == 200
    assert fake.states[SECURED_ACTION_UUID] == 1.0


async def test_checkuservisupwd_accepts_the_right_code(connected_driver: Driver) -> None:
    """[D p. 34] the credential probe uses the same hash as a secured command."""
    fake = connected_driver.fake
    hash_value = _visu_hash(await _challenge(connected_driver), fake.config.visu_code)
    reply = await connected_driver.send(commands.checkuservisupwd(hash_value))
    assert isinstance(reply, LLResponse)
    assert (reply.code, reply.value) == (200, "OK")


async def test_checkuservisupwd_rejects_the_wrong_code(connected_driver: Driver) -> None:
    """A wrong code is ``401`` here and ``500`` on ``ios``: two commands, two codes."""
    fake = connected_driver.fake
    hash_value = _visu_hash(await _challenge(connected_driver), f"{fake.config.visu_code}-nope")
    reply = await connected_driver.send(commands.checkuservisupwd(hash_value))
    assert isinstance(reply, LLResponse)
    assert reply.code == 401


async def test_checkuservisupwd_without_a_challenge_is_refused(connected_driver: Driver) -> None:
    """No outstanding challenge means nothing to verify against [I] LC-A.5-1."""
    reply = await connected_driver.send(commands.checkuservisupwd("0" * 64))
    assert isinstance(reply, LLResponse)
    assert reply.code == 401


async def test_secured_command_over_http_is_declined_plain(
    connected_driver: Driver,
) -> None:
    """``jdev/sps/ios`` is encrypted-only on both transports. [D p. 34]

    The HTTP dialect sends the same command text over a URL; the fake answers
    ``Code 400`` rather than acting on an unencrypted visualisation hash, and
    the command still lands in ``sent`` marked unencrypted so a test can see
    which gate stopped it.
    """
    fake = connected_driver.fake
    url = f"{fake.url}/jdev/sps/ios/{'0' * 64}/{SECURED_ACTION_UUID}/on"
    async with connected_driver.http.get(url) as response:
        reply = parse_ll(await response.text())
    assert isinstance(reply, LLResponse)
    assert reply.code == 400
    assert fake.states[SECURED_ACTION_UUID] == 0.0
    assert (fake.sent[-1].secured, fake.sent[-1].encrypted) == (True, False)
