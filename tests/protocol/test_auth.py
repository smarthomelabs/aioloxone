"""AuthMachine scenario tables, token type and secured-command queue (WP-A.4).

Scenarios are tables of (reply in → actions out) per the work package:
fresh login, token reuse with ``checktoken``, the 401/477 paths, refresh
success and failure counting, the pre-10.2 legacy refresh command and
kill-on-removal only. All secrets are obviously-fake test values.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest

from aioloxone.contract import TokenChanged, TokenData
from aioloxone.errors import (
    LoxoneAuthError,
    LoxoneInvalidCredentialsError,
    LoxoneProtocolError,
    LoxoneSecuredCodeError,
    LoxoneTokenError,
)
from aioloxone.protocol.auth import (
    Action,
    Authenticated,
    AuthMachine,
    AuthState,
    Emit,
    Fail,
    KeySalt,
    SecuredCommandExpired,
    SecuredCommandQueue,
    SecuredRequest,
    Send,
    Token,
    TokenKilled,
    parse_key_salt,
    refresh_delay,
    secured_reply_failure,
    unknown_user_suspected,
)
from aioloxone.protocol.const import CLIENT_UUID, TOKEN_PERMISSION
from aioloxone.protocol.crypto import HashAlg, hmac_hex
from aioloxone.protocol.ll import BareJson, LLResponse, parse_ll
from aioloxone.protocol.timebase import loxone_time_to_2009_epoch

NOW = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
FAKE_KEY = "00112233445566778899aabbccddeeff"
FAKE_SALT = "0011223344556677"
PW = "s3cr3t"  # the fork test-suite value; alias avoids a literal in a kwarg
OLD_TOK = "TOK1"
NEW_TOK = "TOK2"
KEYEX = "jdev/sys/keyexchange/ZmFrZQ=="


def ll(control: str, code: int = 200, value: object = "0", *, challenge: bool = False) -> LLResponse:
    """One LL reply; ``challenge=True`` uses the getkey2/getvisusalt dialect [O]."""
    key = "code" if challenge else "Code"
    return cast("LLResponse", parse_ll(json.dumps({"LL": {"control": control, key: code, "value": value}})))


def challenge_reply(code: int = 200, *, alg: str | None = "SHA1", salt: str = FAKE_SALT) -> LLResponse:
    value: dict[str, str] = {"key": FAKE_KEY, "salt": salt}
    if alg is not None:
        value["hashAlg"] = alg
    return ll("jdev/sys/getkey2/admin", code, value, challenge=True)


def token_reply(
    token: str,
    valid_until: int,
    code: int = 200,
    control: str = "jdev/sys/getjwt",
) -> LLResponse:
    return ll(
        f"{control}/hashvalue/admin",
        code,
        {"token": token, "validUntil": valid_until, "key": FAKE_KEY, "tokenRights": 4, "unsecurePass": False},
    )


def state_of(m: AuthMachine) -> AuthState:
    """State read without mypy's narrowing of the property."""
    return m.state


def machine(firmware_version: tuple[int, ...] | None = None) -> AuthMachine:
    return AuthMachine(user="admin", password=PW, firmware_version=firmware_version)


def live_token(minutes: int = 120) -> Token:
    return Token(token=OLD_TOK, key=FAKE_KEY, valid_until=NOW + timedelta(minutes=minutes))


def drive_login(m: AuthMachine, now: datetime = NOW) -> list[Action]:
    """start → keyexchange → getkey2; returns the actions so far."""
    actions = m.start(now, keyexchange=KEYEX)
    actions += m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ=="), now)
    actions += m.on_reply(challenge_reply(), now)
    return actions


# --- scenario: fresh password login ------------------------------------------


def test_fresh_login_requests_encrypted_jwt_with_d7_permission() -> None:
    m = machine()
    actions = drive_login(m)
    sends = [a for a in actions if isinstance(a, Send)]
    getjwt = [s for s in sends if "getjwt" in s.command]
    assert len(getjwt) == 1
    cmd = getjwt[0].command
    # [D p. 30] the request must be encrypted; permission 4 per decision D7
    assert getjwt[0].encrypted
    assert f"/4/{CLIENT_UUID}/aioloxone" in cmd
    assert TOKEN_PERMISSION == 4
    assert state_of(m) is AuthState.GET_KEY
    acts = m.on_reply(token_reply(NEW_TOK, loxone_time_to_2009_epoch(NOW + timedelta(hours=2))), NOW)
    assert m.token is not None
    assert acts == [Emit(event=TokenChanged(token=m.token.to_data())), Emit(event=Authenticated())]
    assert state_of(m) is AuthState.AUTHENTICATED
    assert m.token is not None
    assert m.token.unsecure_password is False


def test_getjwt_never_emitted_plain() -> None:
    """Regression (package test): a plain getjwt gets 400 [D] — never send one."""
    for fw in (None, (17, 2), (9, 3)):
        m = machine(firmware_version=fw)
        sends = [a for a in drive_login(m) if isinstance(a, Send) and "getjwt" in a.command]
        assert sends
    assert all(s.encrypted for s in sends)


def test_password_login_rejected_once_fails_invalid_credentials() -> None:
    m = machine()
    drive_login(m)
    acts = m.on_reply(token_reply("", 0, code=401), NOW)
    assert len(acts) == 1
    assert isinstance(acts[0], Fail)
    assert isinstance(acts[0].error, LoxoneInvalidCredentialsError)
    assert state_of(m) is AuthState.FAILED


def test_empty_token_in_ok_reply_fails() -> None:
    """The 200 reply carrying an empty token must not pass silently (API-13)."""
    m = machine()
    drive_login(m)
    acts = m.on_reply(token_reply("", 999999), NOW)
    assert isinstance(acts[0], Fail)
    assert isinstance(acts[0].error, LoxoneTokenError)


def test_challenge_rejected_maps_to_invalid_credentials() -> None:
    m = machine()
    m.start(NOW, keyexchange=KEYEX)
    m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ=="), NOW)
    acts = m.on_reply(challenge_reply(code=401), NOW)
    assert isinstance(acts[0], Fail)
    assert isinstance(acts[0].error, LoxoneInvalidCredentialsError)


def test_html_route_error_during_login_fails_protocol() -> None:
    m = machine()
    drive_login(m)
    acts = m.on_reply(parse_ll("<html><errorcode>404</errorcode></html>"), NOW)
    assert isinstance(acts[0], Fail)
    assert isinstance(acts[0].error, LoxoneProtocolError)


def test_getkey2_hash_alg_per_response_is_used() -> None:
    """[O] SHA256 challenge → login hash must be HMAC-SHA256."""
    m = machine()
    m.start(NOW, keyexchange=KEYEX)
    m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ=="), NOW)
    m.on_reply(challenge_reply(alg="SHA256"), NOW)
    acts = m.on_reply(token_reply(NEW_TOK, 999999), NOW)
    assert isinstance(acts[0], Emit)
    assert m.token is not None
    assert m.token.hash_alg is HashAlg.SHA256


def test_missing_hash_alg_defaults_to_sha1() -> None:
    """[O, #498] firmware without the field → SHA1."""
    m = machine()
    drive_login(m)
    m.on_reply(token_reply(NEW_TOK, 999999), NOW)
    assert m.token is not None
    assert m.token.hash_alg is HashAlg.SHA1


# --- scenario: token reuse with checktoken ------------------------------------


def test_token_reuse_uses_checktoken_then_authwithtoken() -> None:
    """[D p. 31-32] check at connect instead of a blind refresh (M11)."""
    m = machine()
    actions = m.start(NOW, live_token(), keyexchange=KEYEX)
    assert actions == [Send(command=KEYEX, encrypted=False)]
    actions += m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ=="), NOW)
    assert actions[-1] == Send(command="jdev/sys/getkey2/admin", encrypted=True)
    actions += m.on_reply(challenge_reply(), NOW)
    expected_hash = hmac_hex(HashAlg.SHA1, FAKE_KEY, OLD_TOK)
    check = [a for a in actions if isinstance(a, Send) and "checktoken" in a.command]
    assert check == [Send(command=f"jdev/sys/checktoken/{expected_hash}/admin", encrypted=True)]
    acts = m.on_reply(ll("jdev/sys/checktoken/hashvalue/admin"), NOW)
    assert acts == [Send(command=f"authwithtoken/{expected_hash}/admin", encrypted=True)]
    acts = m.on_reply(ll("authwithtoken/hashvalue/admin"), NOW)
    assert acts == [Emit(event=Authenticated())]
    assert state_of(m) is AuthState.AUTHENTICATED
    assert m.token is not None
    assert m.token.token == OLD_TOK  # unchanged: no TokenChanged


def test_checktoken_401_falls_back_to_password_login_without_killing() -> None:
    m = machine()
    m.start(NOW, live_token(), keyexchange=KEYEX)
    m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ=="), NOW)
    m.on_reply(challenge_reply(), NOW)
    acts = m.on_reply(ll("jdev/sys/checktoken/hashvalue/admin", 401), NOW)
    assert acts == [Send(command="jdev/sys/getkey2/admin", encrypted=True)]
    assert m.token is None
    assert state_of(m) is AuthState.GET_KEY
    # the password path then runs normally... and the machine never killed anything
    acts = m.on_reply(challenge_reply(), NOW)
    assert all("killtoken" not in a.command for a in acts if isinstance(a, Send))


def test_477_treated_exactly_like_401_on_authwithtoken() -> None:
    """[X, lxcommunicator; LC-A.2-1 policy] 477 = invalid token → password login."""
    m = machine()
    m.start(NOW, live_token(), keyexchange=KEYEX)
    m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ=="), NOW)
    m.on_reply(challenge_reply(), NOW)
    m.on_reply(ll("jdev/sys/checktoken/hashvalue/admin"), NOW)
    acts = m.on_reply(ll("authwithtoken/hashvalue/admin", 477), NOW)
    assert acts == [Send(command="jdev/sys/getkey2/admin", encrypted=True)]
    assert m.token is None


def test_authwithtoken_bare_token_string_counts_as_success() -> None:
    """[O, ll.py] some firmwares answer authwithtoken with a bare JSON string."""
    m = machine()
    m.start(NOW, live_token(), keyexchange=KEYEX)
    m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ=="), NOW)
    m.on_reply(challenge_reply(), NOW)
    m.on_reply(ll("jdev/sys/checktoken/hashvalue/admin"), NOW)
    acts = m.on_reply(BareJson.token_reply("raw"), NOW)
    assert acts == [Emit(event=Authenticated())]
    assert state_of(m) is AuthState.AUTHENTICATED


def test_start_drops_token_expiring_within_reuse_margin() -> None:
    """[O, fork :2203] < 100 s of life left → password login, no checktoken."""
    m = machine()
    soon = Token(token=OLD_TOK, key=FAKE_KEY, valid_until=NOW + timedelta(seconds=99))
    m.start(NOW, soon, keyexchange=KEYEX)
    assert m.token is None  # dropped at start, not at the challenge
    m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ=="), NOW)
    acts = m.on_reply(challenge_reply(), NOW)
    assert state_of(m) is AuthState.GET_KEY
    sends = [a for a in acts if isinstance(a, Send)]
    assert any("getjwt" in a.command for a in sends)
    assert not any("checktoken" in a.command for a in sends)


# --- scenario: refresh ----------------------------------------------------------


def authed_machine(firmware_version: tuple[int, ...] | None = None) -> AuthMachine:
    m = machine(firmware_version)
    drive_login(m)
    m.on_reply(token_reply(OLD_TOK, loxone_time_to_2009_epoch(NOW + timedelta(hours=2))), NOW)
    assert state_of(m) is AuthState.AUTHENTICATED
    return m


def test_refresh_scheduled_by_refresh_delay_and_emits_token_changed() -> None:
    m = authed_machine()
    due = NOW + refresh_delay(timedelta(hours=2))
    assert m.next_refresh == due
    assert m.on_tick(due - timedelta(seconds=1)) == []
    acts = m.on_tick(due)
    expected_hash = hmac_hex(HashAlg.SHA1, FAKE_KEY, OLD_TOK)
    assert acts == [Send(command=f"jdev/sys/refreshjwt/{expected_hash}/admin", encrypted=True)]
    assert state_of(m) is AuthState.REFRESHING
    due2 = m.next_refresh
    acts = m.on_reply(
        token_reply(NEW_TOK, loxone_time_to_2009_epoch(NOW + timedelta(hours=12)), control="jdev/sys/refreshjwt"),
        NOW,
    )
    assert due2 is not None
    assert m.token is not None
    assert acts == [Emit(event=TokenChanged(token=m.token.to_data()))]
    assert state_of(m) is AuthState.AUTHENTICATED
    assert m.refresh_failures == 0
    assert m.token.token == NEW_TOK


def test_three_failed_refreshes_fail_without_killtoken() -> None:
    """[policy] count failures; never kill; give up after three (fork parity)."""
    m = authed_machine()
    for _ in range(2):
        due = m.next_refresh
        assert due is not None
        assert m.on_tick(due)  # refresh in flight
        assert m.on_reply(ll("jdev/sys/refreshjwt/hashvalue/admin", 500), NOW) == []
        assert m.refresh_failures >= 1
    due = m.next_refresh
    assert due is not None
    assert m.on_tick(due)
    acts = m.on_reply(ll("jdev/sys/refreshjwt/hashvalue/admin", 500), NOW)
    assert m.refresh_failures == 3
    assert len(acts) == 1
    assert isinstance(acts[0], Fail)
    assert isinstance(acts[0].error, LoxoneTokenError)
    assert state_of(m) is AuthState.FAILED


def test_refresh_401_drops_token_and_logs_in_again_never_kills() -> None:
    m = authed_machine()
    due = m.next_refresh
    assert due is not None
    assert m.on_tick(due)
    acts = m.on_reply(ll("jdev/sys/refreshjwt/hashvalue/admin", 401), NOW)
    assert acts == [Send(command="jdev/sys/getkey2/admin", encrypted=True)]
    assert m.token is None
    assert state_of(m) is AuthState.GET_KEY


def test_legacy_firmware_uses_refreshtoken_with_trailing_slash() -> None:
    """[D] fw < 10.2 has no refreshjwt; the trailing slash is load-bearing."""
    m = authed_machine((9, 3))
    due = m.next_refresh
    assert due is not None
    acts = m.on_tick(due)
    expected_hash = hmac_hex(HashAlg.SHA1, FAKE_KEY, OLD_TOK)
    assert acts == [Send(command=f"jdev/sys/refreshtoken/{expected_hash}/admin", encrypted=True)]
    # the legacy reply lands on the same handler
    acts = m.on_reply(token_reply(NEW_TOK, 999999, control="jdev/sys/refreshtoken"), NOW)
    assert isinstance(acts[0], Emit)


def test_connection_loss_mid_refresh_counts_but_never_kills_token() -> None:
    """AGENTS rule: a refresh failing for connection reasons keeps the token."""
    m = authed_machine()
    due = m.next_refresh
    assert due is not None
    assert m.on_tick(due)
    assert m.on_close(NOW) == []
    assert m.refresh_failures == 1
    assert m.token is not None
    assert m.token.token == OLD_TOK
    assert state_of(m) is AuthState.IDLE
    # the next connection re-checks the SAME token with checktoken
    m.start(NOW + timedelta(minutes=5), m.token, keyexchange=KEYEX)
    m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ=="), NOW)
    m.on_reply(challenge_reply(), NOW)
    assert any(isinstance(a, Send) and "checktoken" in a.command for a in m.on_reply(challenge_reply(), NOW))


# --- scenario: kill on explicit removal only ------------------------------------


def test_request_kill_emits_encrypted_killtoken_with_documented_hash() -> None:
    """[D p. 32] ``killtoken/{tokenHash}/{user}`` encrypted; F#12 stays open."""
    m = authed_machine()
    expected_hash = hmac_hex(HashAlg.SHA1, FAKE_KEY, OLD_TOK)
    acts = m.request_kill(NOW)
    assert acts == [Send(command=f"jdev/sys/killtoken/{expected_hash}/admin", encrypted=True)]
    acts = m.on_reply(ll("jdev/sys/killtoken/hashvalue/admin"), NOW)
    assert acts == [Emit(event=TokenKilled())]
    assert m.token is None


def test_request_kill_after_reload_challenges_first() -> None:
    """Token from persistence has no key: one getkey2, then the kill."""
    data = live_token().to_data()
    m = machine()
    m.start(NOW, Token.from_data(data), keyexchange=KEYEX)
    # deliberately no getkey2 yet: machine lost the key on reload
    acts = m.request_kill(NOW)
    assert acts == [Send(command="jdev/sys/getkey2/admin", encrypted=True)]
    expected_hash = hmac_hex(HashAlg.SHA1, FAKE_KEY, OLD_TOK)
    acts = m.on_reply(challenge_reply(), NOW)  # the pending kill fires here
    assert acts == [Send(command=f"jdev/sys/killtoken/{expected_hash}/admin", encrypted=True)]
    acts = m.on_reply(ll("jdev/sys/killtoken/hashvalue/admin"), NOW)
    assert acts == [Emit(event=TokenKilled())]
    assert m.token is None


def test_request_kill_without_token_is_noop() -> None:
    m = machine()
    assert m.request_kill(NOW) == []


# --- token type ------------------------------------------------------------------


def test_token_roundtrip_with_contract_data() -> None:
    """Token <-> TokenData via the single timebase helper (A.8 note)."""
    token = live_token()
    data = token.to_data()
    assert isinstance(data, TokenData)
    assert data.valid_until == loxone_time_to_2009_epoch(token.valid_until)
    back = Token.from_data(data)
    assert back.valid_until == token.valid_until
    assert back.token == token.token
    assert back.key == ""  # the key is not persisted; getkey2 re-earns it
    assert repr(data).count("***") == 1


def test_token_repr_hides_secrets() -> None:
    text = repr(live_token())
    assert OLD_TOK not in text
    assert FAKE_KEY not in text


# --- helpers -----------------------------------------------------------------------


def test_refresh_delay_rule_min_09_remaining_or_one_day() -> None:
    """[X] lxcommunicator's rule; LC-A.4-1 observes it on the house."""
    assert refresh_delay(timedelta(hours=2)) == timedelta(hours=2) * 0.9  # 1.8 h < cap
    assert refresh_delay(timedelta(days=10)) == timedelta(days=1)  # capped at a day
    assert refresh_delay(timedelta(0)) == timedelta(0)
    assert refresh_delay(timedelta(seconds=-5)) == timedelta(0)


def test_unknown_user_suspected_only_with_sha256_and_changed_salt() -> None:
    """[O] R4 §2.5 pitfall: fabricated salt + SHA256 on both calls."""
    a = KeySalt(key=FAKE_KEY, salt="aa", hash_alg=HashAlg.SHA256)
    b = KeySalt(key=FAKE_KEY, salt="bb", hash_alg=HashAlg.SHA256)
    same = KeySalt(key=FAKE_KEY, salt="aa", hash_alg=HashAlg.SHA256)
    sha1a = KeySalt(key=FAKE_KEY, salt="aa", hash_alg=HashAlg.SHA1)
    sha1b = KeySalt(key=FAKE_KEY, salt="bb", hash_alg=HashAlg.SHA1)
    assert unknown_user_suspected(a, b)
    assert not unknown_user_suspected(a, same)  # salt unchanged
    assert not unknown_user_suspected(sha1a, sha1b)  # SHA1 pair: real user
    assert not unknown_user_suspected(sha1a, a)  # mixed algorithms


def test_parse_key_salt_defaults_and_errors() -> None:
    reply = ll("jdev/sys/getvisusalt/admin", 200, {"key": FAKE_KEY, "salt": FAKE_SALT}, challenge=True)
    assert parse_key_salt(reply).hash_alg is HashAlg.SHA1  # missing hashAlg [O]
    with pytest.raises(LoxoneProtocolError, match="key or salt"):
        parse_key_salt(ll("jdev/sys/getkey2/x", 200, {"key": "", "salt": FAKE_SALT}, challenge=True))
    with pytest.raises(LoxoneProtocolError, match="object value"):
        parse_key_salt(ll("jdev/sys/getkey2/x", 200, "plain"))


def test_machine_repr_and_errors_carry_no_secrets() -> None:
    m = authed_machine()
    due3 = m.next_refresh
    assert due3 is not None
    text = repr(m) + str(m.token) + str(list(m.on_tick(due3)))
    assert OLD_TOK not in text
    assert FAKE_KEY not in text
    assert PW not in text
    # user names are rule-2 secrets: the repr must not carry one, even
    # though the wire command legitimately does (REVIEW-A.4 finding 4).
    assert "admin" not in repr(m)


# --- secured command queue -----------------------------------------------------------


VISU = {"key": FAKE_KEY, "salt": FAKE_SALT, "hashAlg": "SHA1"}
CODE = "1234"


def visusalt_reply(code: int = 200, value: object | None = None) -> LLResponse:
    return ll("jdev/sys/getvisusalt/admin", code, VISU if value is None else value, challenge=True)


def request(seconds_ago: int, uuid: str, action: str) -> SecuredRequest:
    return SecuredRequest(uuid=uuid, action=action, code=CODE, created=NOW - timedelta(seconds=seconds_ago))


def secured_hash() -> str:
    """visuHash = UPPER(SHA1("1234:salt")); HMAC(key, visuHash) — fork §847-884."""
    import hashlib

    visu_hash = hashlib.sha1(f"{CODE}:{FAKE_SALT}".encode()).hexdigest().upper()  # noqa: S324 - protocol mandates SHA1
    return hmac_hex(HashAlg.SHA1, FAKE_KEY, visu_hash)


def test_secured_queue_fifo_one_reply_per_command() -> None:
    """Each getvisusalt reply releases exactly one entry, oldest first."""
    q = SecuredCommandQueue()
    q.push(request(5, "uuid-a", "On"))
    q.push(request(4, "uuid-b", "Off"))
    out1 = q.on_visusalt(visusalt_reply(), NOW)
    out2 = q.on_visusalt(visusalt_reply(), NOW)
    assert out1 == [Send(command=f"jdev/sps/ios/{secured_hash()}/uuid-a/On", encrypted=True)]
    assert out2 == [Send(command=f"jdev/sps/ios/{secured_hash()}/uuid-b/Off", encrypted=True)]
    assert q.on_visusalt(visusalt_reply(), NOW) == []  # stray reply
    assert len(q) == 0


def test_secured_queue_expiry_at_thirty_second_boundary() -> None:
    """[policy] 30 s horizon: exactly 30 s still sends; 30+1 s is dropped."""
    q = SecuredCommandQueue()
    q.push(request(30, "uuid-a", "On"))
    assert isinstance(q.on_visusalt(visusalt_reply(), NOW)[0], Send)
    q.push(request(31, "uuid-b", "On"))
    out = q.on_visusalt(visusalt_reply(), NOW)
    assert len(out) == 1
    assert isinstance(out[0], SecuredCommandExpired)
    assert out[0].reason == "expired"
    assert out[0].request.uuid == "uuid-b"
    assert len(q) == 0


def test_secured_queue_expired_never_sent_even_after_later_reply() -> None:
    """Safety property: a late reply must not resurrect the expired gate-open."""
    q = SecuredCommandQueue()
    q.push(request(45, "uuid-gate", "On"))  # already too old
    q.push(request(0, "uuid-light", "On"))
    out = q.on_visusalt(visusalt_reply(), NOW)
    assert [type(o).__name__ for o in out] == ["SecuredCommandExpired", "Send"]
    assert isinstance(out[1], Send)
    assert out[1].command.endswith("/uuid-light/On")


def test_secured_queue_rejected_and_unusable_salt_drop_only_their_own() -> None:
    q = SecuredCommandQueue()
    q.push(request(1, "uuid-a", "On"))
    q.push(request(1, "uuid-b", "On"))
    out = q.on_visusalt(visusalt_reply(code=401), NOW)
    assert len(out) == 1
    assert isinstance(out[0], SecuredCommandExpired)
    assert out[0].reason == "salt-rejected"
    assert len(q) == 1  # the next entry waits for its own round-trip
    out = q.on_visusalt(visusalt_reply(value={"key": "", "salt": ""}), NOW)
    assert isinstance(out[0], SecuredCommandExpired)
    assert out[0].reason == "salt-unusable"
    assert len(q) == 0


def test_secured_request_repr_hides_the_password() -> None:
    assert CODE not in repr(request(0, "u", "On"))


def test_secured_reply_failure_maps_code_500() -> None:
    """[D] Code 500 on ios = wrong visualisation password."""
    err = secured_reply_failure(ll("jdev/sps/ios/hashvalue/uuid/On", 500))
    assert isinstance(err, LoxoneSecuredCodeError)
    assert CODE not in str(err)
    assert secured_reply_failure(ll("jdev/sps/ios/hashvalue/uuid/On", 200)) is None
    assert secured_reply_failure(ll("jdev/sps/ios/hashvalue/uuid/On", 404)) is None


def test_secured_queue_clear_returns_dropped() -> None:
    q = SecuredCommandQueue()
    q.push(request(0, "uuid-a", "On"))
    dropped = q.clear()
    assert [r.uuid for r in dropped] == ["uuid-a"]
    assert len(q) == 0


# --- guard branches: stray replies, unmapped controls, odd codes ---------------------


def test_stray_and_unmapped_replies_are_ignored() -> None:
    m = machine()
    # HTML error before any attempt (IDLE): nothing to fail
    assert m.on_reply(parse_ll("<html><errorcode>404</errorcode></html>"), NOW) == []
    drive_login(m)
    m.on_reply(token_reply(NEW_TOK, 999999), NOW)
    assert state_of(m) is AuthState.AUTHENTICATED
    # bare JSON without the auth-token flag, an unmapped io control, a
    # stray challenge and a refresh reply outside a refresh: all ignored.
    assert m.on_reply(BareJson(data={"x": 1}), NOW) == []
    assert m.on_reply(ll("jdev/sps/io/uuid-1/On"), NOW) == []
    assert m.on_reply(challenge_reply(), NOW) == []
    assert m.on_reply(ll("jdev/sys/refreshjwt/hashvalue/admin"), NOW) == []
    # a checktoken reply while on the password path is not ours either
    m2 = machine()
    drive_login(m2)
    assert m2.on_reply(ll("jdev/sys/checktoken/hashvalue/admin"), NOW) == []
    # authwithtoken success while we hold no token
    assert m2.on_reply(ll("authwithtoken/hashvalue/admin"), NOW) == []
    # closing outside a refresh costs nothing
    assert m2.on_close(NOW) == []
    assert m2.refresh_failures == 0


def test_odd_codes_on_each_step_fail_loudly() -> None:
    # keyexchange rejected
    m = machine()
    m.start(NOW, keyexchange=KEYEX)
    acts = m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ==", 401), NOW)
    assert isinstance(acts[0], Fail)
    assert isinstance(acts[0].error, LoxoneAuthError)
    # getkey2 answers 200 but the challenge object is broken
    m = machine()
    m.start(NOW, keyexchange=KEYEX)
    m.on_reply(ll("jdev/sys/keyexchange/ZmFrZQ=="), NOW)
    acts = m.on_reply(ll("jdev/sys/getkey2/admin", 200, {"key": "k", "salt": ""}, challenge=True), NOW)
    assert isinstance(acts[0], Fail)
    assert isinstance(acts[0].error, LoxoneProtocolError)
    # getjwt with a non-token error code
    m = machine()
    drive_login(m)
    acts = m.on_reply(token_reply("x", 1, code=403), NOW)
    assert isinstance(acts[0], Fail)
    assert isinstance(acts[0].error, LoxoneAuthError)
    # getjwt 200 but the value is a plain string, not the token object
    m = machine()
    drive_login(m)
    acts = m.on_reply(ll("jdev/sys/getjwt/hashvalue/admin", 200, "no-object"), NOW)
    assert isinstance(acts[0], Fail)
    assert isinstance(acts[0].error, LoxoneTokenError)
    # authwithtoken with a strange code outside the token-check path
    m = authed_machine()
    acts = m.on_reply(ll("authwithtoken/hashvalue/admin", 403), NOW)
    assert isinstance(acts[0], Fail)
    assert isinstance(acts[0].error, LoxoneAuthError)


def test_refresh_ok_reply_without_token_counts_as_failure() -> None:
    m = authed_machine()
    due = m.next_refresh
    assert due is not None
    assert m.on_tick(due)
    acts = m.on_reply(ll("jdev/sys/refreshjwt/hashvalue/admin", 200, {"token": ""}), NOW)
    assert acts == []
    assert m.refresh_failures == 1
    assert state_of(m) is AuthState.AUTHENTICATED  # retries on the next tick


def test_token_hash_without_any_key_raises_named_error() -> None:
    """The guard behind request_kill: no key anywhere is a wiring bug."""
    m = machine()
    m._token = Token.from_data(live_token().to_data())  # persisted copy: key is empty  # noqa: SLF001
    m._token_hash = None  # noqa: SLF001
    with pytest.raises(LoxoneProtocolError, match="no key"):
        m._token_hash_value()  # noqa: SLF001


def test_key_salt_repr_hides_material() -> None:
    text = repr(KeySalt(key=FAKE_KEY, salt=FAKE_SALT, hash_alg=HashAlg.SHA1))
    assert FAKE_KEY not in text
    assert FAKE_SALT not in text
    assert "SHA1" in text


def test_secured_queue_pending_view_is_a_snapshot() -> None:
    q = SecuredCommandQueue()
    first = request(1, "uuid-a", "On")
    q.push(first)
    assert q.pending == (first,)
    q.clear()
    assert len(q.pending) == 0
