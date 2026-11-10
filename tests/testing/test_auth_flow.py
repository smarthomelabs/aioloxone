"""The fake's authentication surface (``docs/spec/testing.md`` §2, §3; ``auth.md`` §1-§7).

Every test drives the fake with :class:`tests.testing.conftest.RawClient` —
raw aiohttp plus the protocol-layer primitives (§8.3) — and asserts what the
device answered and recorded.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Awaitable, Callable
from datetime import timedelta

import aiohttp
import pytest

from aioloxone.contract import TokenChanged, TokenData
from aioloxone.protocol import commands
from aioloxone.protocol.crypto import HashAlg, encrypt_command, hmac_hex, user_password_hash
from aioloxone.protocol.ll import BareJson, LLResponse, parse_ll
from aioloxone.protocol.timebase import loxone_time_to_2009_epoch
from aioloxone.testing import AuthMode, FakeMiniserver, LlCode401, UserAccount, run_harness
from aioloxone.testing.server import FAKE_PASSWORD, FAKE_USER

from .conftest import CLIENT_UUID, FIXED_NOW, RawClient

Connect = Callable[..., Awaitable[RawClient]]


async def test_key_exchange_holds_the_session_key_and_answers_200(raw: Connect) -> None:
    client = await raw()
    reply = await client.key_exchange()
    assert reply.code == 200
    assert reply.control.startswith("dev/sys/keyexchange/")
    blob = client.fake.sent[-1]
    assert (blob.route, len(blob.args)) == ("jdev/sys/keyexchange", 1)
    # The session key works: an encrypted command decrypts on the fake.
    assert (await client.encrypted(commands.getkey2(FAKE_USER))).code == 200
    assert client.fake.sent[-1].encrypted is True


async def test_keyexchange_401_knob_refuses_the_exchange(raw: Connect) -> None:
    client = await raw(keyexchange_401=True)
    assert (await client.key_exchange()).code == 401


async def test_an_undecryptable_key_blob_answers_401(raw: Connect) -> None:
    client = await raw()
    assert (await client.ll(commands.keyexchange(base64.b64encode(b"not rsa").decode()))).code == 401
    assert (await client.ll(commands.keyexchange("%%%"))).code == 401


async def test_an_encrypted_command_before_the_key_exchange_answers_401(raw: Connect) -> None:
    client = await raw()
    reply = await client.ll("jdev/sys/enc/AAAA")
    assert reply.code == 401
    assert client.fake.sent == ()  # nothing it could not decrypt counts as accepted


async def test_a_cipher_that_does_not_decrypt_answers_401(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    assert (await client.ll("jdev/sys/fenc/not-base64!")).code == 401
    assert client.key is not None
    no_envelope = base64.b64encode(client.key.aes_encrypt("jdev/sys/getkey")).decode()
    assert (await client.ll(f"jdev/sys/enc/{no_envelope}")).code == 401


async def test_known_user_gets_a_stable_salt_and_unknown_a_fresh_one(raw: Connect) -> None:
    """Auth §3.4: the challenge never rejects a user; the salt is the discriminator."""
    client = await raw(users={"alice": UserAccount(password="x", hash_alg=HashAlg.SHA1)})
    await client.key_exchange()
    first, second = await client.getkey2("alice"), await client.getkey2("alice")
    assert first["salt"] == second["salt"]
    assert first["key"] != second["key"]  # the key is the one-time value
    assert first["hashAlg"] == "SHA1"
    stranger_one, stranger_two = await client.getkey2("Alice"), await client.getkey2("Alice")
    assert stranger_one["salt"] != stranger_two["salt"]
    assert stranger_one["hashAlg"] == "SHA256"


async def test_challenge_answers_the_lower_case_code_object_dialect(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    reply = await client.ll(commands.getkey2(FAKE_USER))  # plain: the fake still answers
    assert reply.dialect.value == "lower_code_object"
    assert isinstance(reply.value, dict)
    assert set(reply.value) == {"key", "salt", "hashAlg"}


async def test_password_login_issues_a_token_with_the_documented_fields(raw: Connect) -> None:
    client = await raw(token_ttl=timedelta(hours=2))
    await client.key_exchange()
    reply = await client.login()
    assert reply.code == 200
    assert reply.dialect.value == "upper_code_object"
    assert isinstance(reply.value, dict)
    assert set(reply.value) == {"token", "validUntil", "tokenRights", "unsecurePass", "key"}
    assert reply.value["validUntil"] == loxone_time_to_2009_epoch(FIXED_NOW + timedelta(hours=2))
    assert client.fake.issued_tokens == (reply.value["token"],)
    assert client.fake.tokens_issued == client.fake.issued_tokens
    assert client.fake.sent[-1].route == "jdev/sys/getjwt"
    # The socket is authenticated now: a protected command answers.
    assert (await client.ll(commands.loxappversion3())).code == 200
    assert client.fake.sent[-1].authenticated is True
    assert client.fake.sent[-1].user == FAKE_USER


async def test_token_lifetime_is_clamped_at_max_token_ttl(raw: Connect) -> None:
    client = await raw(token_ttl=timedelta(days=30))
    await client.key_exchange()
    reply = await client.login()
    assert isinstance(reply.value, dict)
    assert reply.value["validUntil"] == loxone_time_to_2009_epoch(FIXED_NOW + timedelta(days=7))


async def test_a_plain_getjwt_is_refused_400(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    reply = await client.ll(commands.getjwt("00", FAKE_USER, 4, CLIENT_UUID, "aioloxone"))
    assert reply.code == 400


@pytest.mark.parametrize(
    ("user", "password", "challenge_user"),
    [
        (FAKE_USER, "wrong", FAKE_USER),
        ("nobody", FAKE_PASSWORD, "nobody"),
        (FAKE_USER, FAKE_PASSWORD, "someone-else"),
    ],
)
async def test_a_wrong_login_answers_401(raw: Connect, user: str, password: str, challenge_user: str) -> None:
    client = await raw()
    await client.key_exchange()
    challenge = await client.getkey2(challenge_user)
    pw_hash = user_password_hash(HashAlg(challenge["hashAlg"]), password, challenge["salt"])
    login = hmac_hex(HashAlg(challenge["hashAlg"]), challenge["key"], f"{user}:{pw_hash}")
    assert (await client.encrypted(commands.getjwt(login, user, 4, CLIENT_UUID, "x"))).code == 401


async def test_getjwt_without_a_challenge_or_with_missing_slots_answers_401(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    assert (await client.encrypted("jdev/sys/getjwt/00/fake-user/4/x/y")).code == 401
    await client.getkey2()
    assert (await client.encrypted("jdev/sys/getjwt/00")).code == 401


async def test_a_getkey2_challenge_serves_one_login_only(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    challenge = await client.getkey2()
    pw_hash = user_password_hash(HashAlg.SHA256, FAKE_PASSWORD, challenge["salt"])
    login = hmac_hex(HashAlg.SHA256, challenge["key"], f"{FAKE_USER}:{pw_hash}")
    line = commands.getjwt(login, FAKE_USER, 4, CLIENT_UUID, "aioloxone")
    assert (await client.encrypted(line)).code == 200
    assert (await client.encrypted(line)).code == 401


async def test_a_non_numeric_permission_still_logs_in(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    challenge = await client.getkey2()
    pw_hash = user_password_hash(HashAlg.SHA256, FAKE_PASSWORD, challenge["salt"])
    login = hmac_hex(HashAlg.SHA256, challenge["key"], f"{FAKE_USER}:{pw_hash}")
    assert (await client.encrypted(f"jdev/sys/getjwt/{login}/{FAKE_USER}/app/{CLIENT_UUID}/x")).code == 200


async def test_token_auth_rides_a_plain_getkey_then_fenc_authwithtoken(raw: Connect) -> None:
    """Auth §1's stored-token branch; the success shape is the LL envelope with an object (§4.5)."""
    first = await raw()
    await first.key_exchange()
    await first.login()
    token = first.token
    second = await raw(fake=first.fake)
    await second.key_exchange()
    reply = await second.token_command(commands.authwithtoken, token=token, key_fenc=False)
    assert reply.code == 200
    assert reply.dialect.value == "upper_code_object"
    assert isinstance(reply.value, dict)
    assert set(reply.value) == {"validUntil", "tokenRights", "unsecurePass"}
    assert (await second.ll(commands.loxappversion3())).code == 200
    getkey, auth = first.fake.sent[-3], first.fake.sent[-2]
    assert (getkey.route, getkey.encrypted) == ("jdev/sys/getkey", False)
    assert (auth.route, auth.encrypted) == ("authwithtoken", True)


async def test_auth_with_token_bare_answers_the_bare_json_string(raw: Connect) -> None:
    client = await raw(auth_with_token_bare=True)
    await client.key_exchange()
    await client.login()
    key = await client.fresh_key(fenc=True)
    assert client.key is not None
    assert client.salt is not None
    line = commands.authwithtoken(client.token_hash(key), FAKE_USER)
    reply = await client.command(encrypt_command(line, client.salt, client.key, fenc=True))
    assert isinstance(reply, BareJson)
    assert reply.dialect.value == "bare_json_string"
    assert reply.data == client.token


async def test_a_spent_key_is_refused_401(raw: Connect) -> None:
    """Testing §2's one-time-key row: one key serves exactly one token-hash command."""
    client = await raw()
    await client.key_exchange()
    await client.login()
    key = await client.fresh_key(fenc=True)
    assert (await client.token_command(commands.checktoken, key=key)).code == 200
    assert (await client.token_command(commands.checktoken, key=key)).code == 401


async def test_stale_key_401_after_makes_a_key_reusable(raw: Connect) -> None:
    client = await raw(stale_key_401_after=2)
    await client.key_exchange()
    await client.login()
    key = await client.fresh_key(fenc=True)
    assert (await client.token_command(commands.checktoken, key=key)).code == 200
    assert (await client.token_command(commands.checktoken, key=key)).code == 200
    assert (await client.token_command(commands.checktoken, key=key)).code == 401


async def test_a_token_command_without_any_key_or_with_a_wrong_hash_answers_401(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    await client.login()
    assert (await client.encrypted(commands.checktoken("00", FAKE_USER))).code == 401
    assert (await client.token_command(commands.checktoken, token="not-the-token")).code == 401
    assert (await client.token_command(commands.checktoken, user="stranger")).code == 401
    await client.fresh_key(fenc=True)
    assert (await client.encrypted("jdev/sys/checktoken")).code == 401


async def test_checktoken_is_refused_400_before_authentication(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    assert (await client.encrypted(commands.checktoken("00", FAKE_USER))).code == 400


async def test_refreshjwt_issues_a_new_token(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    await client.login()
    old = client.token
    reply = await client.token_command(commands.refreshjwt)
    assert reply.code == 200
    assert isinstance(reply.value, dict)
    assert reply.value["token"] != old
    assert client.fake.issued_tokens == (old, reply.value["token"])


async def test_killtoken_revokes_the_token(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    await client.login()
    token = client.token
    assert (await client.token_command(commands.killtoken)).code == 200
    assert client.fake.revoked_tokens == (token,)
    other = await raw(fake=client.fake)
    await other.key_exchange()
    assert (await other.token_command(commands.authwithtoken, token=token, key_fenc=False)).code == 401


async def test_an_expired_token_is_refused(raw: Connect) -> None:
    moments = [FIXED_NOW]
    client = await raw(clock=lambda: moments[-1], token_ttl=timedelta(minutes=1))
    await client.key_exchange()
    await client.login()
    moments.append(FIXED_NOW + timedelta(minutes=2))
    assert (await client.token_command(commands.checktoken)).code == 401


async def test_accept_token_and_config_tokens_serve_the_persisted_token_path(
    raw: Connect, make_fake: Callable[..., Awaitable[FakeMiniserver]]
) -> None:
    """Testing §5.5: a token captured earlier is accepted on a fresh fake."""
    first = await raw()
    await first.key_exchange()
    await first.login()
    token = first.token
    assert token is not None
    from_config = await make_fake(tokens=(token,))
    accepted = await make_fake()
    accepted.accept_token(token)
    for fake in (from_config, accepted):
        client = await raw(fake=fake)
        await client.key_exchange()
        assert (await client.token_command(commands.authwithtoken, token=token, key_fenc=False)).code == 200


async def test_the_legacy_token_commands_are_refused(raw: Connect) -> None:
    """Below the 10.2 floor (auth §4.9): refused, never served as working."""
    client = await raw()
    await client.key_exchange()
    await client.login()
    assert (await client.encrypted(commands.refreshtoken_legacy("00", FAKE_USER))).code == 400
    assert (await client.encrypted("jdev/sys/gettoken/00/fake-user/4/x/y")).code == 400


async def test_one_time_key_every_token_command_is_preceded_by_its_own_getkey(raw: Connect) -> None:
    """Pin ``kit-one-time-key`` (testing §9.3), fake side: a full pass records one key per command."""
    client = await raw()
    await client.key_exchange()
    await client.login()
    await client.token_command(commands.checktoken)
    await client.token_command(commands.refreshjwt)
    client.token = client.fake.issued_tokens[-1]
    await client.token_command(commands.killtoken)
    routes = [command.route for command in client.fake.sent if command.transport == "ws"]
    token_routes = {"jdev/sys/checktoken", "jdev/sys/refreshjwt", "jdev/sys/killtoken"}
    checked = [index for index, route in enumerate(routes) if route in token_routes]
    assert len(checked) == 3
    assert all(routes[index - 1] == "jdev/sys/getkey" for index in checked)


async def test_ll_code_401_count_refuses_the_first_token_commands(raw: Connect) -> None:
    client = await raw(ll_code_401=LlCode401(count=2))
    await client.key_exchange()
    assert (await client.login()).code == 401
    assert (await client.login()).code == 401
    assert (await client.login()).code == 200


async def test_ll_code_401_seconds_refuses_while_the_socket_is_young(raw: Connect) -> None:
    client = await raw(ll_code_401=LlCode401(seconds=60))
    await client.key_exchange()
    assert (await client.login()).code == 401
    client.fake.config.ll_code_401 = LlCode401(seconds=0.0)
    assert (await client.login()).code == 200


async def test_the_auth_deadline_answers_420_and_closes(raw: Connect) -> None:
    client = await raw(auth_deadline=0.05)
    reply = await client.reply()
    assert isinstance(reply, LLResponse)
    assert reply.code == 420
    assert await client.frame() is None


async def test_an_authenticated_socket_outlives_the_deadline(raw: Connect) -> None:
    client = await raw(auth_deadline=0.2)
    await client.key_exchange()
    await client.login()
    await asyncio.sleep(0.3)
    assert (await client.ll(commands.loxappversion3())).code == 200


async def test_salt_bookkeeping_tracks_rotation(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    await client.getkey2()
    assert (await client.encrypted(commands.getkey2(FAKE_USER), rotate=True)).code == 200
    assert (await client.encrypted(commands.getkey2(FAKE_USER))).code == 200


async def test_enforce_salt_registration_refuses_a_stale_salt(raw: Connect) -> None:
    client = await raw(enforce_salt_registration=True)
    await client.key_exchange()
    first_salt = client.salt
    await client.getkey2()
    assert (await client.encrypted(commands.getkey2(FAKE_USER), rotate=True)).code == 200
    client.salt = first_salt  # back to the retired salt
    assert (await client.encrypted(commands.getkey2(FAKE_USER))).code == 401


async def test_enforce_salt_registration_refuses_rotating_to_a_used_salt(raw: Connect) -> None:
    client = await raw(enforce_salt_registration=True)
    await client.key_exchange()
    assert client.key is not None
    assert client.salt is not None
    salt = client.salt
    await client.getkey2()
    line = encrypt_command(commands.getkey2(FAKE_USER), salt, client.key, rotate_to=salt)
    assert (await client.ll(line)).code == 401


async def test_a_second_exchange_may_not_reuse_a_retired_salt_under_strict_registration(raw: Connect) -> None:
    client = await raw(enforce_salt_registration=True)
    await client.key_exchange()
    salt = client.salt
    await client.getkey2()
    await client.key_exchange()  # a second exchange on the same socket resets the current salt
    client.salt = salt
    assert (await client.encrypted(commands.getkey2(FAKE_USER))).code == 401


async def test_a_pre_auth_protected_command_is_refused_400(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    switch = "0f1e5a17-2002-4a01-a1b2c3d4e5f62002"
    for line in (commands.loxappversion3(), commands.io(switch, "on"), "jdev/cfg/apiKey"):
        assert (await client.ll(line)).code == 400


async def test_auth_mode_none_switches_the_gate_off(raw: Connect, client_session: aiohttp.ClientSession) -> None:
    client = await raw(auth_mode=AuthMode.NONE)
    assert (await client.ll(commands.loxappversion3())).code == 200
    async with client_session.get(f"{client.fake.url}/jdev/sps/LoxAPPversion3") as response:
        assert response.status == 200
        reply = parse_ll(await response.text())
    assert isinstance(reply, LLResponse)
    assert reply.value == client.fake.last_modified


# -- client-side conformance scenarios (testing §9.3), through the harness ------------------
#
# The real MiniserverClient against the fake: conformance of the client with the
# fake as the device. The fake's own rows are proven above on raw aiohttp (§8.3).


async def _stored_token(client_session: aiohttp.ClientSession, fake: FakeMiniserver) -> TokenData:
    tokens: list[TokenData] = []
    async with run_harness(client_session=client_session, fake=fake) as harness:
        harness.session.subscribe_events(
            lambda event: tokens.append(event.token) if isinstance(event, TokenChanged) else None
        )
        await harness.session.connect()
    assert len(tokens) == 1
    return tokens[0]


def _token_routes(fake: FakeMiniserver, start: int) -> list[str]:
    return [
        command.route for command in fake.sent[start:] if command.transport == "ws" and command.route != "keepalive"
    ]


async def test_kit_stale_key_retry_strict(
    client_session: aiohttp.ClientSession, make_fake: Callable[..., Awaitable[FakeMiniserver]]
) -> None:
    """``kit-stale-key-retry`` (strict): the first 401 costs exactly one fresh-key retry; the token survives."""
    fake = await make_fake()
    token = await _stored_token(client_session, fake)
    fake.config.ll_code_401 = LlCode401(count=1)  # the one 401 the strict device answers
    start = len(fake.sent)
    async with run_harness(client_session=client_session, fake=fake, token=token) as harness:
        await harness.session.connect()
        assert harness.session.token is not None
        assert harness.session.token.token == token.token
    assert _token_routes(fake, start)[:5] == [
        "jdev/sys/keyexchange",
        "jdev/sys/getkey",
        "authwithtoken",
        "jdev/sys/getkey",
        "authwithtoken",
    ]
    assert "jdev/sys/getjwt" not in _token_routes(fake, start)


async def test_kit_stale_key_retry_reusable_key(
    client_session: aiohttp.ClientSession, make_fake: Callable[..., Awaitable[FakeMiniserver]]
) -> None:
    """``kit-stale-key-retry`` (``stale_key_401_after=2``): no retry is needed and none happens."""
    fake = await make_fake(stale_key_401_after=2)
    token = await _stored_token(client_session, fake)
    start = len(fake.sent)
    async with run_harness(client_session=client_session, fake=fake, token=token) as harness:
        await harness.session.connect()
    routes = _token_routes(fake, start)
    assert routes.count("authwithtoken") == 1
    assert routes.count("jdev/sys/getkey") == 1


async def test_kit_keyexchange_401(
    client_session: aiohttp.ClientSession, make_fake: Callable[..., Awaitable[FakeMiniserver]]
) -> None:
    """``kit-keyexchange-401``: connection class, ``public-key-stale``, no in-pass retry or re-fetch."""
    from aioloxone.errors import LoxoneAuthError, LoxoneConnectionError

    fake = await make_fake(keyexchange_401=True)
    async with run_harness(client_session=client_session, fake=fake) as harness:
        with pytest.raises(LoxoneConnectionError) as caught:
            await harness.session.connect()
    assert not isinstance(caught.value, LoxoneAuthError)
    assert caught.value.reason == "public-key-stale"
    routes = [command.route for command in fake.sent]
    assert routes.count("jdev/sys/keyexchange") == 1
    assert routes.count("jdev/sys/getPublicKey") == 1


async def test_kit_one_time_key_through_the_client(
    client_session: aiohttp.ClientSession, make_fake: Callable[..., Awaitable[FakeMiniserver]]
) -> None:
    """``kit-one-time-key``: every token-hash command of a pass rides its own key; none reuses one."""
    fake = await make_fake()
    token = await _stored_token(client_session, fake)
    start = len(fake.sent)
    async with run_harness(client_session=client_session, fake=fake, token=token) as harness:
        await harness.setup()
        await harness.session.kill_token()
    routes = _token_routes(fake, start)
    hashed = [index for index, route in enumerate(routes) if route in {"authwithtoken", "jdev/sys/killtoken"}]
    assert len(hashed) == 2
    assert all(routes[index - 1] == "jdev/sys/getkey" for index in hashed)
    assert token.token in fake.revoked_tokens
