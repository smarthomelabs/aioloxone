"""End-to-end auth against the fake, driven by the real A.4 ``AuthMachine``.

These tests are the proof that the fake and the library agree on the wire: the
client side is :class:`aioloxone.protocol.auth.AuthMachine` plus the A.4 crypto
primitives, not a re-implementation.  Protocol claims cite ``docs/protocol/auth.md``.
"""

from __future__ import annotations

import asyncio
import base64
import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from aioloxone.contract import TokenChanged
from aioloxone.errors import LoxoneInvalidCredentialsError
from aioloxone.protocol import commands
from aioloxone.protocol.auth import Authenticated, Token, parse_key_salt, unknown_user_suspected
from aioloxone.protocol.crypto import (
    HashAlg,
    Salt,
    SessionKey,
    decrypt_control,
    encrypt_command,
    hmac_hex,
    load_miniserver_public_key,
    strip_salt_prefix,
)
from aioloxone.protocol.ll import BareJson, LLResponse, is_auth_response
from aioloxone.testing import FakeMiniserverConfig, FakeMiniserverFactory, UserAccount

if TYPE_CHECKING:
    from aioloxone.testing import FakeMiniserver

from .harness import DEFAULT_PW, Driver, DriverFactory

#: One of the fake's synthetic state uuids (``aioloxone.testing.structures``).
_LAMP_UUID = "3e2a1c44-0001-4a5b-9a52-4f48bf5a0001"

#: A credential the fake has never heard of, for the negative login test.
WRONG_PW = "wrong-for-this-account"

#: A synthetic token-shaped string, the fake's own credential shape (never real).
STALE_VALUE = "synthetic-stale-value"


async def test_full_login_authenticates_and_issues_a_token(driver: Driver) -> None:
    """keyexchange -> getkey2 -> getjwt, and the machine reports authenticated."""
    await driver.authenticate(datetime.now(UTC), http=driver.http)
    assert driver.machine.state.name == "AUTHENTICATED"
    assert driver.token is not None
    assert any(isinstance(event, Authenticated) for event in driver.events)
    assert any(isinstance(event, TokenChanged) for event in driver.events)
    routes = [record.route for record in driver.fake.sent]
    assert routes == ["jdev/sys/keyexchange", "jdev/sys/getkey2", "jdev/sys/getjwt"]
    login = next(record for record in driver.fake.sent if record.route == "jdev/sys/getjwt")
    assert login.encrypted  # a plain getjwt is declined [D p. 30]
    assert not login.secured


async def test_token_expiry_uses_the_2009_epoch(driver: Driver) -> None:
    """``validUntil`` travels as seconds since 2009-01-01 UTC [D p. 30]."""
    await driver.authenticate(datetime.now(UTC), http=driver.http)
    assert driver.machine.token is not None
    assert driver.machine.token.valid_until > datetime.now(UTC)
    assert driver.machine.token.rights == 4  # permission 4 = app, decision D7


async def test_plain_getjwt_is_declined(fake_miniserver: FakeMiniserver, driver: Driver) -> None:
    """A plain ``getjwt`` answers ``400`` [D p. 30] - the fake is not soft here."""
    await driver.keyexchange_with(load_miniserver_public_key(fake_miniserver.public_key_pem))
    reply = await driver.send(commands.getjwt("deadbeef", "loxone", 4, "client-uuid", "aioloxone"))
    assert isinstance(reply, LLResponse)
    assert reply.code == 400


async def test_wrong_password_raises_invalid_credentials(
    fake_miniserver: FakeMiniserver, driver_factory: DriverFactory
) -> None:
    """A wrong secret ends the attempt with ``LoxoneInvalidCredentialsError``."""
    wrong = await driver_factory.create(fake_miniserver, secret=WRONG_PW)
    with pytest.raises(LoxoneInvalidCredentialsError):
        await wrong.authenticate(datetime.now(UTC), http=wrong.http)
    assert [record.route for record in fake_miniserver.sent][-1] == "jdev/sys/getjwt"


async def test_unknown_user_gets_a_fabricated_sha256_salt(driver: Driver) -> None:
    """``getkey2`` never rejects a user; it invents SHA256 + a fresh salt [O]."""
    first = parse_key_salt(await driver.send(commands.getkey2("ghost-user")))
    second = parse_key_salt(await driver.send(commands.getkey2("ghost-user")))
    assert first.hash_alg is HashAlg.SHA256
    assert first.salt != second.salt
    assert unknown_user_suspected(first, second)


async def test_known_user_gets_a_stable_salt(driver: Driver) -> None:
    """A known user's salt does not churn between challenges [O R4 SS2.5]."""
    first = parse_key_salt(await driver.send(commands.getkey2("loxone")))
    second = parse_key_salt(await driver.send(commands.getkey2("loxone")))
    assert first.salt == second.salt
    assert not unknown_user_suspected(first, second)


async def test_getkey2_dialect_is_lowercase_code(driver: Driver) -> None:
    """``getkey2`` answers lowercase ``code`` with an object ``value`` [O]."""
    reply = await driver.send(commands.getkey2("loxone"))
    assert isinstance(reply, LLResponse)
    assert reply.control == "jdev/sys/getkey2/loxone"
    assert set(reply.value) == {"key", "salt", "hashAlg"}


async def test_sha1_account_uses_the_configured_algorithm(
    fake_miniserver_factory: FakeMiniserverFactory, driver_factory: DriverFactory
) -> None:
    """A SHA1 account exercises the other hash branch of the same login flow."""
    fake = await fake_miniserver_factory.create(
        FakeMiniserverConfig(users={"loxone": UserAccount(password=DEFAULT_PW, hash_alg=HashAlg.SHA1)})
    )
    driver = await driver_factory.create(fake)
    await driver.authenticate(datetime.now(UTC), http=driver.http)
    assert driver.machine.token is not None
    assert driver.machine.token.hash_alg is HashAlg.SHA1


async def test_token_reuse_checks_then_authenticates(
    fake_miniserver: FakeMiniserver, driver_factory: DriverFactory
) -> None:
    """A stored token runs ``checktoken`` -> ``authwithtoken`` [D p. 31-32]."""
    first = await driver_factory.create(fake_miniserver)
    await first.authenticate(datetime.now(UTC), http=first.http)
    token = first.token
    assert token is not None
    await driver_factory.close(first)
    fake_miniserver.accept_token(token.token)
    second = await driver_factory.create(fake_miniserver)
    await second.authenticate(datetime.now(UTC), token=token, http=second.http)
    routes = [record.route for record in fake_miniserver.sent]
    assert routes.count("jdev/sys/checktoken") == 1
    assert routes.count("authwithtoken") == 1
    assert second.machine.state.name == "AUTHENTICATED"


async def test_auth_with_token_can_answer_as_bare_json(
    fake_miniserver_factory: FakeMiniserverFactory, driver_factory: DriverFactory
) -> None:
    """``authwithtoken`` may answer a bare token string instead of ``LL`` [O]."""
    fake = await fake_miniserver_factory.create(FakeMiniserverConfig(auth_with_token_bare=True))
    first = await driver_factory.create(fake)
    await first.authenticate(datetime.now(UTC), http=first.http)
    token = first.token
    assert token is not None
    await driver_factory.close(first)
    fake.accept_token(token.token)
    second = await driver_factory.create(fake)
    await second.authenticate(datetime.now(UTC), token=token, http=second.http)
    bare = next(reply for reply in second.texts if isinstance(reply, BareJson))
    assert bare.is_auth_token
    assert is_auth_response(bare)


async def test_ll_reply_form_for_auth_with_token(
    fake_miniserver_factory: FakeMiniserverFactory, driver_factory: DriverFactory
) -> None:
    """The other accepted shape: an ``LL Code 200`` envelope [D p. 31]."""
    fake = await fake_miniserver_factory.create(FakeMiniserverConfig(auth_with_token_bare=False))
    first = await driver_factory.create(fake)
    await first.authenticate(datetime.now(UTC), http=first.http)
    token = first.token
    assert token is not None
    await driver_factory.close(first)
    fake.accept_token(token.token)
    second = await driver_factory.create(fake)
    await second.authenticate(datetime.now(UTC), token=token, http=second.http)
    assert second.machine.state.name == "AUTHENTICATED"


async def test_dead_token_falls_back_to_one_password_login(
    fake_miniserver: FakeMiniserver, driver_factory: DriverFactory
) -> None:
    """An unknown token gets ``401``: drop it, one password login, never kill."""
    stale = Token(token=STALE_VALUE, valid_until=datetime(2027, 1, 1, tzinfo=UTC))
    driver = await driver_factory.create(fake_miniserver)
    await driver.authenticate(datetime.now(UTC), token=stale, http=driver.http)
    routes = [record.route for record in fake_miniserver.sent]
    assert "authwithtoken" not in routes
    assert "jdev/sys/killtoken" not in routes
    assert routes[-1] == "jdev/sys/getjwt"


async def test_refreshjwt_reissues_a_token(driver: Driver) -> None:
    """A due refresh runs ``refreshjwt`` and emits ``TokenChanged`` [D p. 31]."""
    now = datetime.now(UTC)
    await driver.authenticate(now, http=driver.http)
    before = driver.machine.token
    assert before is not None
    await driver.refresh(now + timedelta(days=3))
    assert driver.machine.token is not None
    assert driver.machine.token.token != before.token
    assert [record.route for record in driver.fake.sent].count("jdev/sys/refreshjwt") == 1
    assert sum(isinstance(event, TokenChanged) for event in driver.events) == 2


async def test_legacy_refreshtoken_is_used_on_old_firmware(driver: Driver) -> None:
    """Pre-10.2 firmware refreshes through ``jdev/sys/refreshtoken/`` [D p. 29]."""
    driver.use_firmware((10, 1))
    now = datetime.now(UTC)
    await driver.authenticate(now, http=driver.http)
    await driver.refresh(now + timedelta(days=3))
    assert any(record.route == "jdev/sys/refreshtoken" for record in driver.fake.sent)


async def test_killtoken_revokes_the_credential(
    fake_miniserver: FakeMiniserver, driver: Driver, driver_factory: DriverFactory
) -> None:
    """``killtoken`` records the revocation, and the token stops authenticating."""
    await driver.authenticate(datetime.now(UTC), http=driver.http)
    issued = fake_miniserver.tokens_issued[-1]
    assert driver.machine.token is not None
    reply = await driver.send(commands.killtoken("some-hash", "loxone"), encrypted=True)
    assert isinstance(reply, LLResponse)
    assert issued in fake_miniserver.revoked_tokens

    stale = Token(token=issued, valid_until=datetime(2027, 1, 1, tzinfo=UTC))
    reused = await driver_factory.create(fake_miniserver)
    await reused.authenticate(datetime.now(UTC), token=stale, http=reused.http)
    assert reused.machine.state.name == "AUTHENTICATED"  # it fell back to the password
    assert not any(record.route == "authwithtoken" for record in fake_miniserver.sent[-4:])


async def test_auth_deadline_answers_420_and_closes(
    fake_miniserver_factory: FakeMiniserverFactory, driver_factory: DriverFactory
) -> None:
    """An unauthenticated socket is answered ``420`` and closed [D R4 SS2.1]."""
    fake = await fake_miniserver_factory.create(FakeMiniserverConfig(auth_deadline=0.2))
    driver = await driver_factory.create(fake)
    assert await driver.wait_closed(3.0)
    assert any(isinstance(reply, LLResponse) and reply.code == 420 for reply in driver.texts)


async def test_fenc_encrypts_the_reply(fake_miniserver: FakeMiniserver, driver: Driver) -> None:
    """With ``fenc`` the reply's control carries the ciphertext [O R]."""
    await driver.authenticate(datetime.now(UTC), http=driver.http)
    reply = await driver.send(commands.getkey2("loxone"), fenc=True)
    assert isinstance(reply, LLResponse)
    assert reply.control.startswith("jdev/sys/enc/")
    assert driver.session is not None
    plain = decrypt_control(driver.session, reply.control)
    assert strip_salt_prefix(plain).startswith('{"LL"')


async def test_unregistered_salt_can_be_refused(
    fake_miniserver_factory: FakeMiniserverFactory, driver_factory: DriverFactory
) -> None:
    """[I] LC-A.5-1 knob: an unannounced salt is declined when configured."""
    fake = await fake_miniserver_factory.create(FakeMiniserverConfig(enforce_salt_registration=True))
    driver = await driver_factory.create(fake)
    await driver.keyexchange_with(load_miniserver_public_key(fake.public_key_pem))
    reply = await driver.send(commands.getkey2("loxone"), encrypted=True)
    assert isinstance(reply, LLResponse)
    assert reply.code == 401


async def test_nextsalt_rotation_is_accepted(driver: Driver) -> None:
    """The rotation envelope ``nextSalt/{old}/{new}/{cmd}`` works [D p. 9]."""
    await driver.authenticate(datetime.now(UTC), http=driver.http)
    driver.rotate_next(label="rotation-test")
    reply = await driver.send(commands.getkey2("loxone"), encrypted=True)
    assert isinstance(reply, LLResponse)
    assert reply.code == 200
    rotated = [record for record in driver.fake.sent if record.route == "jdev/sys/getkey2"]
    assert rotated[-1].encrypted


async def test_unkeyed_enc_command_is_declined(driver: Driver) -> None:
    """An ``enc`` command before any key exchange cannot be answered."""
    session = SessionKey.generate()
    salt = Salt(hex="01" * 16, created=datetime.now(UTC), uses=0)
    reply = await driver.send(encrypt_command(commands.getkey2(_LAMP_UUID), salt, session))
    assert isinstance(reply, LLResponse)
    assert reply.code == 401


async def test_keyexchange_without_or_with_a_foreign_payload_is_declined(driver: Driver) -> None:
    """``keyexchange`` needs a blob *this* fake's key can open. [D p. 25-27]

    Both halves matter: an empty payload is refused before the RSA call, and a
    well-formed base64 blob that this key did not encrypt is refused after it.
    Either way the socket survives — a refused exchange is not a disconnect.
    """
    empty = await driver.send("jdev/sys/keyexchange/")
    assert isinstance(empty, LLResponse)
    assert (empty.code, empty.value) == (400, "0")
    foreign = "jdev/sys/keyexchange/" + base64.b64encode(b"not-encrypted-with-this-key").decode()
    reply = await driver.send(foreign)
    assert isinstance(reply, LLResponse)
    assert reply.code == 400
    assert driver.ws.closed is False


async def test_getjwt_for_an_unknown_user_is_declined(driver: Driver) -> None:
    """[O R4 §2.5] an unknown user is answered like a wrong password, never "no user"."""
    await driver.keyexchange_with(load_miniserver_public_key(driver.fake.public_key_pem))
    reply = await driver.send(commands.getjwt("00" * 32, "ghost-user", 4, "client-uuid", "aioloxone"), encrypted=True)
    assert isinstance(reply, LLResponse)
    assert reply.code == 401
    assert driver.fake.tokens_issued == ()


async def test_token_replays_are_declined_when_no_token_matches(driver: Driver) -> None:
    """``authwithtoken``, ``checktoken`` and ``refreshjwt`` share one gate [D p. 31-32].

    The fake holds a challenge (so there is something to compare against) but
    no token that hashes to what the client presents: all three answer ``401``,
    and none of them authenticates the socket.
    """
    await driver.keyexchange_with(load_miniserver_public_key(driver.fake.public_key_pem))
    await driver.send(commands.getkey2("loxone"))
    nobody = "00" * 32
    for command in (
        commands.authwithtoken(nobody, "loxone"),
        commands.checktoken(nobody, "loxone"),
        commands.refreshjwt(nobody, "loxone"),
    ):
        reply = await driver.send(command, encrypted=True)
        assert isinstance(reply, LLResponse)
        assert reply.code == 401, command
        assert reply.control.endswith(command), command  # the answer belongs to this command


async def test_checktoken_without_a_challenge_is_declined(driver: Driver) -> None:
    """Nothing to verify against means no answer but ``401``. [I] LC-A.5-1"""
    await driver.keyexchange_with(load_miniserver_public_key(driver.fake.public_key_pem))
    reply = await driver.send(commands.checktoken("00" * 32, "loxone"), encrypted=True)
    assert isinstance(reply, LLResponse)
    assert reply.code == 401


async def test_a_revoked_token_is_skipped_even_when_others_are_accepted(
    fake_miniserver: FakeMiniserver, driver_factory: DriverFactory
) -> None:
    """``killtoken`` removes a token from the candidate list for good. [D p. 32]

    The interesting case is a fake that knows *two* tokens: the revoked one
    must not be the one that authenticates a later socket.
    """
    first = await driver_factory.create(fake_miniserver)
    await first.authenticate(datetime.now(UTC), http=first.http)
    issued = fake_miniserver.tokens_issued[-1]
    await first.send(commands.killtoken("some-hash", "loxone"), encrypted=True)
    assert issued in fake_miniserver.revoked_tokens
    fake_miniserver.accept_token(issued)
    assert issued in fake_miniserver.revoked_tokens

    second = await driver_factory.create(fake_miniserver)
    await second.keyexchange_with(load_miniserver_public_key(fake_miniserver.public_key_pem))
    challenge = parse_key_salt(await second.send(commands.getkey2("loxone")))
    digest = hmac_hex(challenge.hash_alg, challenge.key, issued)
    reply = await second.send(commands.authwithtoken(digest, "loxone"), encrypted=True)
    assert isinstance(reply, LLResponse)
    assert reply.code == 401


async def test_a_bare_token_reply_can_travel_fenc_encrypted(
    fake_miniserver: FakeMiniserver, driver_factory: DriverFactory
) -> None:
    """The bare JSON token is a *value*: ``fenc`` moves it into the control field.

    ``parse_ll`` sees an ordinary ``LL Code 200``; only the session key turns
    the control back into the token string the client needs [O ll.py, R].
    """
    first = await driver_factory.create(fake_miniserver)
    await first.authenticate(datetime.now(UTC), http=first.http)
    token = first.token
    assert token is not None
    await driver_factory.close(first)
    fake_miniserver.accept_token(token.token)

    second = await driver_factory.create(fake_miniserver)
    await second.keyexchange_with(load_miniserver_public_key(fake_miniserver.public_key_pem))
    challenge = parse_key_salt(await second.send(commands.getkey2("loxone")))
    digest = hmac_hex(challenge.hash_alg, challenge.key, token.token)
    reply = await second.send(commands.authwithtoken(digest, "loxone"), fenc=True)
    assert isinstance(reply, LLResponse)
    assert reply.control.startswith("jdev/sys/enc/")
    assert second.session is not None
    plain = strip_salt_prefix(decrypt_control(second.session, reply.control))
    assert json.loads(plain) == token.token


async def test_a_half_formed_salt_envelope_is_a_plain_command(driver: Driver) -> None:
    """A text that *looks* like a salt envelope is not one — and is not a crash.

    ``salt/`` and ``nextSalt/`` need their full shape [D p. 9]; anything
    shorter is served as the command it is, which the fake answers the way it
    answers any unknown command.
    """
    for text in ("salt/only-one-part", "nextSalt/a/b", "salt/"):
        reply = await driver.send(text)
        assert isinstance(reply, LLResponse)
        assert (reply.code, reply.value) == (200, "0"), text


async def test_the_auth_deadline_spares_a_logged_in_socket(
    fake_miniserver_factory: FakeMiniserverFactory, driver_factory: DriverFactory
) -> None:
    """The ``420`` timer is about *authentication*; after login it is disarmed. [D R4 §2.1]"""
    fake = await fake_miniserver_factory.create(FakeMiniserverConfig(auth_deadline=0.15))
    driver = await driver_factory.create(fake)
    await driver.authenticate(datetime.now(UTC), http=driver.http)
    await asyncio.sleep(0.4)
    assert driver.ws.closed is False
    reply = await driver.send(commands.loxappversion3())
    assert isinstance(reply, LLResponse)
    assert reply.code == 200


async def test_a_rotated_salt_is_announced_and_therefore_accepted(
    fake_miniserver_factory: FakeMiniserverFactory, driver_factory: DriverFactory
) -> None:
    """The knob refuses a salt the client never announced, and only that. [I] LC-A.5-1

    ``nextSalt/{old}/{new}/{cmd}`` *is* the announcement [D p. 9], so the
    rotation command and everything after it with that salt is served — the
    refusal cannot lock a client out of its own connection.
    """
    fake = await fake_miniserver_factory.create(FakeMiniserverConfig(enforce_salt_registration=True))
    driver = await driver_factory.create(fake)
    await driver.keyexchange_with(load_miniserver_public_key(fake.public_key_pem))
    driver.use_fresh_salt(label="unannounced-salt")
    refused = await driver.send(commands.getkey2("loxone"), encrypted=True)
    assert isinstance(refused, LLResponse)
    assert refused.code == 401

    driver.rotate_next(label="salt-announced-by-rotation")
    for step in range(2):
        accepted = await driver.send(commands.getkey2("loxone"), encrypted=True)
        assert isinstance(accepted, LLResponse)
        assert accepted.code == 200, step


async def test_issued_tokens_are_readable_for_a_test(driver: Driver, fake_miniserver: FakeMiniserver) -> None:
    """``issued_tokens`` and ``tokens_issued`` are the same evidence, both named."""
    await driver.authenticate(datetime.now(UTC), http=driver.http)
    assert fake_miniserver.issued_tokens == fake_miniserver.tokens_issued
    assert len(fake_miniserver.issued_tokens) == 1
