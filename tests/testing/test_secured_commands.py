"""Secured (visualisation-password) commands on the fake (testing §2, §3; auth §6).

One ``getvisusalt`` challenge releases one ``ios`` command; a wrong hash or no
challenge answers ``Code 500`` (``checkuservisupwd``: ``401`` without a
challenge); a plain ``io`` write to a control marked ``isSecured`` is accepted
and changes nothing (LC-A.5-1 item 6).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from aioloxone.protocol import commands
from aioloxone.protocol.crypto import HashAlg, hmac_hex, user_password_hash
from aioloxone.testing import SECURED_ACTION_UUID, SECURED_UUID, SWITCH_STATE_UUID
from aioloxone.testing.server import FAKE_USER, FAKE_VISU_CODE

from .conftest import RawClient

Connect = Callable[..., Awaitable[RawClient]]
_SECURED_STATE = "0f1e5a17-6003-4a01-a1b2c3d4e5f66003"


async def _authenticated(raw: Connect, **config: object) -> RawClient:
    client = await raw(**config)
    await client.authenticate()
    return client


async def test_one_challenge_releases_one_secured_command(raw: Connect) -> None:
    client = await _authenticated(raw)
    client.fake.echo(SECURED_ACTION_UUID, "pulse", SWITCH_STATE_UUID, 1.0)
    reply = await client.secured(SECURED_ACTION_UUID, "pulse")
    assert (reply.code, reply.value) == (200, "1")
    assert client.fake.states[SWITCH_STATE_UUID] == 1.0
    ios = client.fake.sent[-1]
    assert (ios.route, ios.secured, ios.encrypted) == ("jdev/sps/ios", True, True)


async def test_a_wrong_visualisation_password_answers_500(raw: Connect) -> None:
    client = await _authenticated(raw)
    assert (await client.secured(SECURED_ACTION_UUID, "pulse", code="wrong")).code == 500


async def test_without_a_challenge_ios_answers_500(raw: Connect) -> None:
    client = await _authenticated(raw)
    assert (await client.secured(SECURED_ACTION_UUID, "pulse", challenge=False)).code == 500
    assert (await client.encrypted(f"jdev/sps/ios/{'00' * 20}", fenc=False)).code == 500


async def test_a_challenge_is_spent_by_its_command(raw: Connect) -> None:
    """The named historical defect (auth §6.4): one reply must never release two commands."""
    client = await _authenticated(raw)
    visu = await client.encrypted(commands.getvisusalt(FAKE_USER))
    assert isinstance(visu.value, dict)
    sec_hash = hmac_hex(
        HashAlg(visu.value["hashAlg"]),
        visu.value["key"],
        user_password_hash(HashAlg(visu.value["hashAlg"]), FAKE_VISU_CODE, visu.value["salt"]),
    )
    line = commands.ios(sec_hash, SECURED_ACTION_UUID, "pulse")
    assert (await client.encrypted(line, fenc=False)).code == 200
    assert (await client.encrypted(line, fenc=False)).code == 500


async def test_require_visu_challenge_off_lets_one_challenge_serve_many(raw: Connect) -> None:
    client = await _authenticated(raw, require_visu_challenge=False)
    assert (await client.secured(SECURED_ACTION_UUID, "pulse", challenge=False)).code == 500
    visu = await client.encrypted(commands.getvisusalt(FAKE_USER))
    assert isinstance(visu.value, dict)
    alg = HashAlg(visu.value["hashAlg"])
    sec_hash = hmac_hex(alg, visu.value["key"], user_password_hash(alg, FAKE_VISU_CODE, visu.value["salt"]))
    line = commands.ios(sec_hash, SECURED_ACTION_UUID, "pulse")
    assert (await client.encrypted(line, fenc=False)).code == 200
    assert (await client.encrypted(line, fenc=False)).code == 200


async def test_checkuservisupwd_answers_401_without_a_challenge_then_200_or_500(raw: Connect) -> None:
    client = await _authenticated(raw)
    assert (await client.encrypted(commands.checkuservisupwd("00"), fenc=False)).code == 401
    assert (await client.encrypted("jdev/sps/checkuservisupwd", fenc=False)).code == 401
    for code, expected in ((FAKE_VISU_CODE, 200), ("wrong", 500)):
        visu = await client.encrypted(commands.getvisusalt(FAKE_USER))
        assert isinstance(visu.value, dict)
        alg = HashAlg(visu.value["hashAlg"])
        sec_hash = hmac_hex(alg, visu.value["key"], user_password_hash(alg, code, visu.value["salt"]))
        reply = await client.encrypted(commands.checkuservisupwd(sec_hash), fenc=False)
        assert reply.code == expected
    assert client.fake.sent[-1].secured is True


async def test_a_plain_io_write_to_a_secured_control_is_accepted_and_changes_nothing(raw: Connect) -> None:
    """LC-A.5-1 item 6: no test may rely on a device refusal; the refusal under test is the client's."""
    client = await _authenticated(raw)
    client.fake.echo(SECURED_ACTION_UUID, None, _SECURED_STATE, 1.0)
    for uuid in (SECURED_ACTION_UUID, SECURED_UUID.upper()):
        reply = await client.ll(commands.io(uuid, "pulse"))
        assert (reply.code, reply.value) == (200, "0")
    assert client.fake.states[_SECURED_STATE] == 0.0


async def test_getvisusalt_is_refused_before_authentication(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    assert (await client.encrypted(commands.getvisusalt(FAKE_USER))).code == 400


async def test_secured_details_answers_only_on_the_encrypted_path(raw: Connect) -> None:
    """Auth §6.6: the route exists on the encrypted path; its content is the test's to supply."""
    client = await _authenticated(raw)
    assert (await client.ll(commands.secured_details(SECURED_UUID))).code == 400
    bare = await client.encrypted(commands.secured_details(SECURED_UUID))
    assert (bare.code, bare.value) == (200, "0")  # the kit invents no stream credentials

    def details(_command: str, args: tuple[str, ...], _fake: object) -> str | None:
        return '{"videoInfo": {"streamUrl": "x"}}' if args[1:] == ("securedDetails",) else None

    client.fake.add_handler("jdev/sps/io", details)
    reply = await client.encrypted(commands.secured_details(SECURED_UUID))
    assert reply.code == 200
    assert reply.value == {"videoInfo": {"streamUrl": "x"}}
    # Other io commands pass the handler and keep the core answer.
    assert (await client.ll(commands.io(SECURED_ACTION_UUID, "pulse"))).value == "0"
