"""The bootstrap HTTP phase against a real local ``aiohttp`` server (transport §2.7, §3.3, §3.6)."""

from __future__ import annotations

import asyncio
import json
import traceback
from collections.abc import Callable
from ipaddress import IPv4Address
from typing import Any

import aiohttp
import pytest
from aiohttp import web

from aioloxone import errors
from aioloxone.errors import (
    LoxoneConnectionError,
    LoxoneProtocolError,
    LoxoneTimeoutError,
    LoxoneUnsupportedError,
)
from aioloxone.transport import tuning
from aioloxone.transport.cloud import DialTarget, http_url
from aioloxone.transport.http import ApiKeyInfo, HttpApi, _redirect_url, check_firmware_floor, parse_probe

from .conftest import InstantClock, RequestLog

_PROBE = "{'snr': '001122334455', 'version': '17.2.8.28', 'httpsStatus': 1}"


def _ll(control: str, value: Any, code: int = 200) -> str:
    return json.dumps({"LL": {"control": control, "Code": code, "value": value}})


def _answer(text: str, *, status: int = 200, content_type: str = "text/plain") -> Any:
    """Return an async handler that answers ``text`` (aiohttp deprecates bare functions)."""

    async def handler(_: web.Request) -> web.Response:
        return web.Response(text=text, status=status, content_type=content_type)

    return handler


async def _api(serve: Callable[..., Any], http: aiohttp.ClientSession, app: web.Application, **kw: Any) -> HttpApi:
    target = await serve(app)
    clock = kw.pop("clock", InstantClock())
    return HttpApi(http, target, ssl=False, sleep=clock.sleep, **kw)


async def test_probe_reads_the_pseudo_json_and_the_final_url(serve: Any, http: aiohttp.ClientSession) -> None:
    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", _answer(_ll("dev/cfg/apiKey", _PROBE)))
    api = await _api(serve, http, app)
    info, final_url = await api.probe_api_key()
    assert info == ApiKeyInfo(serial="001122334455", version="17.2.8.28", https_status=1)
    assert final_url.endswith("/jdev/cfg/apiKey")
    assert "001122334455" not in repr(info)


def test_serial_comparison_preserves_the_probe_spelling() -> None:
    """[P] Compare both forms on any transport. Probe spelling unverified (LC-SECFIX-L1-1)."""
    info = ApiKeyInfo(serial="AB:cd", version="17.0")
    info.check_serial("abCD")
    assert info.serial == "AB:cd"
    with pytest.raises(LoxoneConnectionError) as caught:
        info.check_serial("AB:ce")
    assert caught.value.reason == "url-choice"


def test_bootstrap_tls_redirects_check_each_hop() -> None:
    """[P] A later HTTPS hop cannot undo an intervening downgrade (§2.3)."""
    base = "https://device.invalid/jdev/cfg/apiKey"
    second = _redirect_url(base, "//relay.invalid/next", tls=True)
    assert second == "https://relay.invalid/next"
    assert _redirect_url(second, "/last", tls=True) == "https://relay.invalid/last"
    with pytest.raises(LoxoneConnectionError) as caught:
        _redirect_url(second, "http://device.invalid/last", tls=True)
    assert caught.value.reason == "url-choice"


def test_redirect_to_tls_ip_needs_the_configured_serial_before_following() -> None:
    """[P] An automatic redirect can be the first secure GET (§2.6)."""
    base = "http://device.invalid/"
    location = f"https://{IPv4Address(0)}:8443/next?x=1"
    with pytest.raises(LoxoneConnectionError) as caught:
        _redirect_url(base, location, tls=None)
    assert caught.value.reason == "tls-target-no-serial"
    assert _redirect_url(base, location, tls=None, serial="trusted") == (
        "https://0-0-0-0.trusted.dyndns.loxonecloud.com:8443/next?x=1"
    )
    with pytest.raises(LoxoneConnectionError) as invalid:
        _redirect_url(base, location, tls=True, serial="two.labels")
    assert invalid.value.reason == "url-choice"


@pytest.mark.parametrize("location", ["https://[", "file:///local", "https://user@device.invalid"])
def test_unusable_bootstrap_redirect_is_refused(location: str) -> None:
    with pytest.raises(LoxoneConnectionError) as caught:
        _redirect_url("https://device.invalid/", location, tls=True)
    assert caught.value.reason == "url-host"


@pytest.mark.parametrize("path", ["jdev/cfg/apiKey", "jdev/sys/getPublicKey"])
@pytest.mark.parametrize("header", ["Authorization", "Cookie", "Proxy-Authorization"])
async def test_default_authorization_stops_at_an_origin_change(
    serve: Any, http: aiohttp.ClientSession, request_log: RequestLog, path: str, header: str
) -> None:
    """[P] A new port is a new origin even after a same-origin redirect (§2.5)."""
    other = web.Application()
    other.router.add_get("/last", _answer("unexpected"))
    destination = await serve(other)

    async def first(_: web.Request) -> web.Response:
        raise web.HTTPFound(location="/second")

    async def second(request: web.Request) -> web.Response:
        assert header in request.headers
        raise web.HTTPFound(location=http_url(destination, "last"))

    app = web.Application()
    app.router.add_get(f"/{path}", first)
    app.router.add_get("/second", second)
    api = await _api(serve, http, app)
    http.headers[header.lower()] = "synthetic"
    with pytest.raises(LoxoneConnectionError) as caught:
        await api.get_text(path)
    assert caught.value.reason == "url-choice"
    assert request_log.paths == [f"/{path}", "/second"]
    assert http.headers[header] == "synthetic"


@pytest.mark.parametrize("path", ["jdev/cfg/apiKey", "jdev/sys/getPublicKey"])
async def test_plain_mode_refuses_a_tls_redirect_before_following_it(
    serve: Any, http: aiohttp.ClientSession, request_log: RequestLog, path: str
) -> None:
    """[P] Each hop must respect §2.3, even after a relative redirect."""

    async def first(_: web.Request) -> web.Response:
        raise web.HTTPFound(location="/second")

    async def second(request: web.Request) -> web.Response:
        raise web.HTTPTemporaryRedirect(str(request.url.with_scheme("https")))

    app = web.Application()
    app.router.add_get(f"/{path}", first)
    app.router.add_get("/second", second)
    api = await _api(serve, http, app)
    with pytest.raises(LoxoneConnectionError) as caught:
        await api.get_text(path)
    assert caught.value.reason == "url-choice"
    assert request_log.paths == [f"/{path}", "/second"]


async def test_a_transport_failure_is_retried_then_succeeds(serve: Any, http: aiohttp.ClientSession) -> None:
    calls: list[int] = []

    async def flaky(_: web.Request) -> web.Response:
        calls.append(1)
        if len(calls) == 1:
            await asyncio.sleep(0.5)  # past the per-request timeout: a transport-level failure
        return web.Response(text=_ll("dev/cfg/apiKey", _PROBE))

    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", flaky)
    clock = InstantClock()
    api = await _api(serve, http, app, clock=clock, timeout=0.1)
    info, _ = await api.probe_api_key()
    assert info.serial == "001122334455"
    assert len(calls) == 2
    assert clock.sleeps == [1.0]


async def test_the_budget_is_three_tries_with_exponential_delays(serve: Any, http: aiohttp.ClientSession) -> None:
    async def drop(request: web.Request) -> web.StreamResponse:
        assert request.transport is not None
        request.transport.close()
        return web.Response()

    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", drop)
    clock = InstantClock()
    api = await _api(serve, http, app, clock=clock)
    with pytest.raises(LoxoneConnectionError) as caught:
        await api.probe_api_key()
    assert type(caught.value) is LoxoneConnectionError
    assert clock.sleeps == [1.0, 2.0]


async def test_timeouts_exhaust_into_the_timeout_error(serve: Any, http: aiohttp.ClientSession) -> None:
    async def slow(_: web.Request) -> web.Response:
        await asyncio.sleep(1)
        return web.Response(text="late")

    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", slow)
    api = await _api(serve, http, app, timeout=0.05)
    with pytest.raises(LoxoneTimeoutError):
        await api.probe_api_key()


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, "LoxoneInvalidCredentialsError"),
        (403, "LoxoneAuthError"),
        (423, "LoxoneUserDisabledError"),
        (429, "LoxoneAuthError"),
        (477, "LoxoneTokenError"),
        (500, "LoxoneConnectionError"),
        (503, "LoxoneOutOfServiceError"),
        (901, "LoxoneSlotsExhaustedError"),
    ],
)
async def test_each_answered_status_maps_once_and_is_never_retried(
    serve: Any, http: aiohttp.ClientSession, status: int, expected: str
) -> None:
    calls: list[int] = []

    async def answer(_: web.Request) -> web.Response:
        calls.append(1)
        return web.Response(status=status, text="refused")

    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", answer)
    clock = InstantClock()
    api = await _api(serve, http, app, clock=clock)
    with pytest.raises(errors.LoxoneError) as caught:
        await api.probe_api_key()
    assert type(caught.value) is getattr(errors, expected)
    assert caught.value.code == status
    assert calls == [1]
    assert clock.sleeps == []


async def test_an_ll_code_inside_a_200_maps_through_the_same_table(serve: Any, http: aiohttp.ClientSession) -> None:
    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", _answer(_ll("dev/cfg/apiKey", "0", code=423)))
    api = await _api(serve, http, app)
    with pytest.raises(errors.LoxoneUserDisabledError):
        await api.probe_api_key()


async def test_the_html_404_page_is_unsupported(serve: Any, http: aiohttp.ClientSession) -> None:
    page = "<html><head></head><body><errorcode>404</errorcode></body></html>"
    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", _answer(page, status=404, content_type="text/html"))
    api = await _api(serve, http, app)
    with pytest.raises(LoxoneUnsupportedError) as caught:
        await api.probe_api_key()
    assert caught.value.reason == "route-unknown"


async def test_an_html_page_with_200_is_unsupported_too(serve: Any, http: aiohttp.ClientSession) -> None:
    page = "<html><body><errorcode>404</errorcode></body></html>"
    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", _answer(page, content_type="text/html"))
    api = await _api(serve, http, app)
    with pytest.raises(LoxoneUnsupportedError):
        await api.probe_api_key()


async def test_a_bare_json_body_is_no_ll_reply(serve: Any, http: aiohttp.ClientSession) -> None:
    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", _answer(json.dumps({"snr": "x"}), content_type="application/json"))
    api = await _api(serve, http, app)
    with pytest.raises(LoxoneProtocolError):
        await api.probe_api_key()


async def test_the_public_key_is_returned_verbatim(serve: Any, http: aiohttp.ClientSession) -> None:
    app = web.Application()
    app.router.add_get("/jdev/sys/getPublicKey", _answer(_ll("dev/sys/getPublicKey", "KEY")))
    api = await _api(serve, http, app)
    assert await api.get_public_key() == "KEY"


async def test_a_tls_traceback_does_not_name_the_host(serve: Any, http: aiohttp.ClientSession) -> None:
    """[P] The chained aiohttp error cannot leak the dial host into a traceback."""
    plain = await serve(web.Application())
    api = HttpApi(
        http,
        DialTarget(scheme="https", host=plain.host, port=plain.port),
        ssl=True,
        sleep=InstantClock().sleep,
    )
    with pytest.raises(LoxoneConnectionError) as caught:
        await api.get_text("jdev/cfg/apiKey")
    assert plain.host not in "".join(traceback.format_exception(caught.value))


async def test_a_bootstrap_metadata_body_over_the_limit_is_refused(
    serve: Any, http: aiohttp.ClientSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """[P] The metadata read is bounded before its body is buffered."""
    monkeypatch.setattr(tuning, "MAX_FETCH_BYTES", 16)
    app = web.Application()
    app.router.add_get("/jdev/sys/getPublicKey", _answer(_ll("dev/sys/getPublicKey", "K" * 100)))
    api = await _api(serve, http, app)
    with pytest.raises(LoxoneProtocolError) as caught:
        await api.get_public_key()
    assert caught.value.reason == "oversize-body"


async def test_an_empty_public_key_is_refused(serve: Any, http: aiohttp.ClientSession) -> None:
    app = web.Application()
    app.router.add_get("/jdev/sys/getPublicKey", _answer(_ll("dev/sys/getPublicKey", "")))
    api = await _api(serve, http, app)
    with pytest.raises(LoxoneProtocolError) as caught:
        await api.get_public_key()
    assert caught.value.reason == "public-key-not-spki"


def test_the_firmware_floor_is_checked_from_the_probe() -> None:
    check_firmware_floor(ApiKeyInfo(serial="s", version="10.2.0.0"))
    with pytest.raises(LoxoneUnsupportedError) as caught:
        check_firmware_floor(ApiKeyInfo(serial="s", version="9.3.2.20"))
    assert caught.value.reason == "firmware-below-floor"
    assert "9.3.2.20" in str(caught.value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ({"snr": "s", "version": "17.0"}, ApiKeyInfo(serial="s", version="17.0")),
        (
            "{'snr': 's', 'version': '17.0', 'httpsStatus': null, 'local': true}",
            ApiKeyInfo(serial="s", version="17.0", local=True),
        ),
        ("{'snr': 's', 'version': '17.0', 'httpsStatus': true}", ApiKeyInfo(serial="s", version="17.0")),
        ("{'snr': 's', 'version': '17.0', 'isInTrust': 'yes'}", ApiKeyInfo(serial="s", version="17.0")),
    ],
)
def test_probe_optional_fields(value: object, expected: ApiKeyInfo) -> None:
    assert parse_probe(value) == expected


@pytest.mark.parametrize("value", [42, "{'snr': '', 'version': '1'}", "{'snr': 's', 'version': 17}"])
def test_probe_required_fields(value: object) -> None:
    with pytest.raises(LoxoneConnectionError) as caught:
        parse_probe(value)
    assert caught.value.reason == "probe-reply-unparsable"


def test_a_deep_probe_value_is_the_typed_error() -> None:
    """[P] JSON nesting failures stay in the probe's connection-error hierarchy."""
    with pytest.raises(LoxoneConnectionError) as caught:
        parse_probe('{"snr":"s","version":"17.0","extra":' + "[" * 1_001 + "]" * 1_001 + "}")
    assert caught.value.reason == "probe-reply-unparsable"


def test_a_decoded_probe_obeys_the_same_depth_limit() -> None:
    """[P] The root has depth zero, including when a caller supplies a mapping."""
    extra: object = 0
    for _ in range(999):
        extra = [extra]
    probe = {"snr": "s", "version": "17.0", "extra": extra}
    assert parse_probe(probe).version == "17.0"
    with pytest.raises(LoxoneConnectionError) as caught:
        parse_probe({**probe, "extra": [extra]})
    assert caught.value.reason == "probe-reply-unparsable"
