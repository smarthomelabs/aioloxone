"""The reply router (transport §4.2, auth §7.4a) and the pure pass decisions (transport §2.3-§2.5, §5.2)."""

from __future__ import annotations

from ipaddress import IPv4Address

import pytest

from aioloxone.errors import LoxoneConnectionError, LoxoneUnsupportedError
from aioloxone.protocol.ll import BareJson, Dialect, HtmlError, LLResponse
from aioloxone.transport.cloud import DialTarget, parse_url
from aioloxone.transport.http import ApiKeyInfo
from aioloxone.transport.rules import (
    evaluate_predicate,
    fenc_reply,
    fenc_value,
    plan_dial,
    tls_port_for_upgrade,
)
from aioloxone.transport.websocket import ReplyRouter

UUID_A = "c0ffee13-0001-0002-0304050607080904"
UUID_B = "c0ffee16-0001-0002-0304050607080907"


def _ll(control: str, code: int = 200, value: object = "0") -> LLResponse:
    dialect = Dialect.UPPER_CODE_OBJECT if isinstance(value, dict) else Dialect.UPPER_CODE_STRING
    return LLResponse(control=control, code=code, value=value, dialect=dialect)  # type: ignore[arg-type]


async def test_two_commands_of_one_key_resolve_in_send_order() -> None:
    router = ReplyRouter()
    first = router.expect(f"jdev/sps/io/{UUID_A}/on", "plain")
    second = router.expect(f"jdev/sps/io/{UUID_A}/off", "plain")
    assert router.match(_ll(f"dev/sps/io/{UUID_A}/on")) is first
    assert router.match(_ll(f"dev/sps/io/{UUID_A}/off")) is second
    assert len(router) == 0


async def test_replies_route_by_uuid_whichever_spelling_arrives() -> None:
    router = ReplyRouter()
    a = router.expect(f"jdev/sps/io/{UUID_A}/on", "plain")
    b = router.expect(f"jdev/sps/io/{UUID_B}/on", "plain")
    assert router.match(_ll(f"jdev/sps/io/{UUID_B}/on")) is b
    assert router.match(_ll(f"dev/sps/io/{UUID_A.upper()}/on")) is a


async def test_the_outer_echo_resolves_the_oldest_encrypted_command() -> None:
    router = ReplyRouter()
    plain = router.expect(f"jdev/sps/io/{UUID_A}/on", "plain")
    secret = router.expect("jdev/sys/getkey2/user", "fenc")
    assert router.match(_ll("dev/sys/fenc/abcd")) is secret
    assert router.match(_ll("dev/sys/enc/abcd")) is None
    assert len(router) == 1
    router.discard(plain)
    router.discard(plain)
    assert len(router) == 0


async def test_an_envelope_less_reply_resolves_the_oldest_command() -> None:
    router = ReplyRouter()
    assert router.match(BareJson(data="token")) is None
    oldest = router.expect("authwithtoken/hash/user", "fenc")
    router.expect(f"jdev/sps/io/{UUID_A}/on", "plain")
    assert router.match(BareJson(data="token")) is oldest
    assert router.match(HtmlError(code=404, text="<html></html>")) is not None


async def test_unroutable_and_unknown_replies_address_nothing() -> None:
    router = ReplyRouter()
    router.expect(f"jdev/sps/io/{UUID_A}/on", "plain")
    assert router.match(_ll("")) is None
    assert router.match(_ll("dev/sps/enablebinstatusupdate")) is None


async def test_an_empty_uuid_slot_does_not_answer_a_valid_command() -> None:
    """§7.4a positional slot: the malformed echo leaves the valid command pending (L.7c)."""
    router = ReplyRouter()
    pending = router.expect(f"jdev/sps/io/{UUID_A}/on", "plain")
    assert router.match(_ll(f"dev/sps/io//{UUID_A}")) is None
    assert len(router) == 1
    assert router.match(_ll(f"dev/sps/io/{UUID_A}/on")) is pending


async def test_fail_all_fails_every_outstanding_future() -> None:
    router = ReplyRouter()
    entries = [router.expect(f"jdev/sps/io/{UUID_A}/on", "plain") for _ in range(2)]
    entries[0].future.set_result(_ll("x"))
    error = LoxoneConnectionError("gone")
    router.fail_all(error)
    assert entries[1].future.exception() is error
    assert len(router) == 0


@pytest.mark.parametrize(
    ("predicate", "value", "expected"),
    [
        ("== 1", 1.0, True),
        ("== 1", 0.0, False),
        ("!= 0", 1.0, True),
        ("< 5", 4.5, True),
        (">= 5", 4.5, False),
        ("<= 1.5", "1.5", True),
        ("> 1", "high", False),
        ('== "on"', "on", True),
        ('== "on"', 1.0, False),
    ],
)
def test_evaluate_predicate(predicate: str, value: float | str, *, expected: bool) -> None:
    assert evaluate_predicate(predicate, value) is expected


def _probe(https_status: int | None = None) -> ApiKeyInfo:
    return ApiKeyInfo(serial="001122334455", version="17.0", https_status=https_status)


def _plan(
    text: str, ssl: object, https_status: int | None, final_url: str | None = None, *, serial: str | None = None
) -> DialTarget:
    address = parse_url(text)
    probed = DialTarget(scheme=address.scheme, host=address.host, port=address.port)
    final = final_url or f"{address.scheme}://{address.host}:{address.port}/jdev/cfg/apiKey"
    plan = plan_dial(
        address=address,
        ssl=ssl,
        probed=probed,
        probe=_probe(https_status),
        final_url=final,
        serial=serial,
        resolved=False,
    )
    return plan.target


def test_port_443_without_a_scheme_and_no_probe_signal_stays_plain() -> None:
    assert _plan("192.0.2.10:443", None, None) == DialTarget(scheme="http", host="192.0.2.10", port=443)


def test_plain_probe_cannot_choose_the_tls_name() -> None:
    """[P] A plain reply cannot provide the serial for a TLS upgrade (§2.6)."""
    address = "192.0.2.10"
    with pytest.raises(LoxoneConnectionError) as caught:
        _plan(address, None, 1)
    assert caught.value.reason == "tls-target-no-serial"
    target = _plan(address, None, 1, serial=_probe().serial)
    assert target == DialTarget(scheme="https", host="192-0-2-10.001122334455.dyndns.loxonecloud.com", port=443)


def test_a_mismatched_serial_is_refused_without_echoing_either_value() -> None:
    expected = "different"
    with pytest.raises(LoxoneConnectionError) as caught:
        _plan("device.invalid", None, 1, serial=expected)
    assert caught.value.reason == "url-choice"
    assert expected not in str(caught.value)
    assert _probe().serial not in str(caught.value)


def test_identity_then_firmware_before_a_tls_upgrade() -> None:
    """[P] Report unsupported firmware before a missing TLS label (§3.6 row 11)."""
    address = parse_url(str(IPv4Address(0)))

    def dial(serial: str | None) -> None:
        plan_dial(
            address=address,
            ssl=None,
            probed=DialTarget(scheme="http", host=address.host, port=address.port),
            probe=ApiKeyInfo(serial="reported", version="9.0.0.0", https_status=1),
            final_url=f"http://{address.host}/jdev/cfg/apiKey",
            serial=serial,
            resolved=False,
        )

    with pytest.raises(LoxoneConnectionError) as mismatch:
        dial("different")
    assert mismatch.value.reason == "url-choice"
    with pytest.raises(LoxoneUnsupportedError) as unsupported:
        dial(None)
    assert unsupported.value.reason == "firmware-below-floor"


def test_an_explicit_plain_choice_overrides_the_probe() -> None:
    assert _plan("192.0.2.10", ssl=False, https_status=1).scheme == "http"
    assert _plan("http://192.0.2.10", None, 1).scheme == "http"


def test_an_explicit_https_scheme_is_tls_whatever_the_probe_says() -> None:
    assert _plan("https://house.example.invalid", None, None).scheme == "https"


def test_an_expired_certificate_warns_and_stays_plain() -> None:
    address = parse_url("192.0.2.10")
    probed = DialTarget(scheme="http", host="192.0.2.10", port=80)
    plan = plan_dial(
        address=address,
        ssl=None,
        probed=probed,
        probe=_probe(2),
        final_url="http://192.0.2.10:80/jdev/cfg/apiKey",
        serial=None,
        resolved=False,
    )
    assert plan.warn_expired_certificate
    assert plan.target.scheme == "http"


def test_a_redirect_is_adopted_and_its_scheme_decides() -> None:
    target = _plan("192.0.2.10", None, 1, final_url="http://192.0.2.55:1900/jdev/cfg/apiKey")
    assert target == DialTarget(scheme="http", host="192.0.2.55", port=1900)
    redirected = "https://198.51.100.7:443/jdev/cfg/apiKey"
    with pytest.raises(LoxoneConnectionError) as caught:
        _plan("device.invalid", None, None, final_url=redirected)
    assert caught.value.reason == "tls-target-no-serial"
    tls = _plan("device.invalid", None, None, final_url=redirected, serial=_probe().serial)
    assert tls.host == "198-51-100-7.001122334455.dyndns.loxonecloud.com"


@pytest.mark.parametrize(("address", "ssl"), [("https://device.invalid", None), ("device.invalid", True)])
def test_a_plain_redirect_cannot_override_explicit_tls(address: str, *, ssl: bool | None) -> None:
    """[P] Apply §2.3 before adopting the redirect under §2.5."""
    with pytest.raises(LoxoneConnectionError) as caught:
        _plan(address, ssl, None, final_url="http://other.invalid/jdev/cfg/apiKey")
    assert caught.value.reason == "url-choice"


def test_the_tls_upgrade_port_is_the_https_default() -> None:
    assert tls_port_for_upgrade(1900) == 443


def test_fenc_value_reads_objects_and_keeps_text() -> None:
    assert fenc_value('{"key": "00"}') == {"key": "00"}
    assert fenc_value("[1, 2]") == [1, 2]
    assert fenc_value("{not json") == "{not json"
    assert fenc_value("plain text") == "plain text"


def test_a_deep_fenc_value_keeps_the_original_text() -> None:
    """[P] A nesting failure is a fallback, not a raw RecursionError."""
    text = "[" * 2_000 + "]" * 2_000
    assert fenc_value(text) == text


def test_fenc_reply_keeps_the_dialect_honest() -> None:
    upper = _ll("dev/sys/fenc/x", value="cipher")
    assert fenc_reply(upper, {"a": 1}).dialect is Dialect.UPPER_CODE_OBJECT
    lower = LLResponse(control="c", code=200, value="cipher", dialect=Dialect.LOWER_CODE_STRING)
    assert fenc_reply(lower, {"a": 1}).dialect is Dialect.LOWER_CODE_OBJECT
    assert fenc_reply(lower, "text").dialect is Dialect.LOWER_CODE_STRING
