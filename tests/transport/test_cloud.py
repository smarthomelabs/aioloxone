"""Remote Connect resolution against a local stand-in for the Loxone cloud (transport §2.6).

The stand-in is a small ``aiohttp`` app on loopback serving the three
resolution shapes; nothing here touches the network beyond 127.0.0.1, and every
serial and address is synthetic (RFC 5737 documentation ranges).
"""

from __future__ import annotations

import json
from typing import Any

import aiohttp
import pytest
from aiohttp import web

from aioloxone.errors import LoxoneConnectionError, LoxoneProtocolError
from aioloxone.transport import tuning
from aioloxone.transport.cloud import (
    DialTarget,
    _get,
    _json_object,
    clouddns_target,
    dyndns_hostname,
    http_url,
    parse_url,
    resolve_remote,
    split_host_port,
)

SERIAL = "001122334455"


class CloudStandIn:
    """Answers ``/{snr}/getip``, ``/{snr}`` and ``/?getip`` the way transport §2.6 describes."""

    def __init__(self) -> None:
        """Default: every step refuses with 404."""
        self.getip: tuple[int, Any] = (404, None)
        self.redirect: tuple[int, str | None] = (404, None)
        self.clouddns: tuple[int, Any] = (404, None)
        self.seen: list[str] = []

    def app(self) -> web.Application:
        """Build the stand-in app."""
        app = web.Application()
        app.router.add_get("/{serial}/getip", self._getip)
        app.router.add_get("/{serial}", self._redirect)
        app.router.add_get("/", self._clouddns)
        return app

    async def _getip(self, request: web.Request) -> web.Response:
        self.seen.append("getip")
        assert request.query["snr"] == request.match_info["serial"]
        status, body = self.getip
        return web.Response(status=status, text=json.dumps(body) if body is not None else "")

    async def _redirect(self, request: web.Request) -> web.Response:
        del request
        self.seen.append("redirect")
        status, location = self.redirect
        headers = {"Location": location} if location else {}
        return web.Response(status=status, headers=headers)

    async def _clouddns(self, request: web.Request) -> web.Response:
        self.seen.append("clouddns")
        assert "getip" in request.query
        assert request.query["json"] == "true"
        status, body = self.clouddns
        return web.Response(status=status, text=json.dumps(body) if body is not None else "not json")


@pytest.fixture
async def cloud(serve: Any) -> tuple[CloudStandIn, str]:
    stand_in = CloudStandIn()
    target: DialTarget = await serve(stand_in.app())
    return stand_in, http_url(target, "").rstrip("/")


async def _resolve(http: aiohttp.ClientSession, base: str, **kw: Any) -> DialTarget:
    return await resolve_remote(http, SERIAL, ssl=False, remote_connect_url=base, clouddns_url=base, **kw)


async def test_getip_json_is_the_first_step(cloud: tuple[CloudStandIn, str], http: aiohttp.ClientSession) -> None:
    stand_in, base = cloud
    stand_in.getip = (200, {"url": "https://198.51.100.7:12345"})
    target = await _resolve(http, base)
    assert target == DialTarget(scheme="https", host=dyndns_hostname("198.51.100.7", SERIAL), port=12345)
    assert stand_in.seen == ["getip"]


async def test_the_307_form_follows_a_getip_refusal(
    cloud: tuple[CloudStandIn, str], http: aiohttp.ClientSession
) -> None:
    stand_in, base = cloud
    stand_in.redirect = (307, "https://198.51.100.7:443/")
    target = await _resolve(http, base)
    assert target.host == "198-51-100-7.001122334455.dyndns.loxonecloud.com"
    assert target.port == 443
    assert stand_in.seen == ["getip", "redirect"]


async def test_clouddns_is_the_fallback(cloud: tuple[CloudStandIn, str], http: aiohttp.ClientSession) -> None:
    stand_in, base = cloud
    stand_in.clouddns = (200, {"Code": 200, "IP": "192.0.2.55:1900", "PortOpen": 1})
    target = await _resolve(http, base, prefer_https=False)
    assert target == DialTarget(scheme="http", host="192.0.2.55", port=1900)
    assert stand_in.seen == ["getip", "redirect", "clouddns"]


async def test_every_step_refused_raises_the_last_word(
    cloud: tuple[CloudStandIn, str], http: aiohttp.ClientSession
) -> None:
    stand_in, base = cloud
    stand_in.clouddns = (200, {"Code": 403})
    with pytest.raises(LoxoneConnectionError) as caught:
        await _resolve(http, base)
    assert caught.value.reason == "remote-status-403"


async def test_a_non_json_clouddns_answer_is_a_status_refusal(
    cloud: tuple[CloudStandIn, str], http: aiohttp.ClientSession
) -> None:
    _, base = cloud
    with pytest.raises(LoxoneConnectionError) as caught:
        await _resolve(http, base)
    assert caught.value.reason == "remote-status-404"


async def test_a_cloud_metadata_body_over_the_limit_is_refused(
    http: aiohttp.ClientSession, serve: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """[P] Remote Connect metadata uses the same bounded reader as bootstrap GETs."""
    monkeypatch.setattr(tuning, "MAX_FETCH_BYTES", 16)
    app = web.Application()

    async def metadata(_request: web.Request) -> web.Response:
        return web.Response(text=json.dumps({"url": "https://198.51.100.7:12345", "padding": "x" * 100}))

    app.router.add_get("/metadata", metadata)
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneProtocolError) as caught:
        await _get(http, http_url(target, "metadata"), ssl=False, request_timeout=1.0)
    assert caught.value.reason == "oversize-body"


async def test_an_unreachable_service_is_a_connection_error(http: aiohttp.ClientSession) -> None:
    with pytest.raises(LoxoneConnectionError) as caught:
        await _resolve(http, "http://127.0.0.1:9", request_timeout=1.0)
    assert caught.value.reason is None


async def test_a_getip_answer_without_url_hands_over(
    cloud: tuple[CloudStandIn, str], http: aiohttp.ClientSession
) -> None:
    stand_in, base = cloud
    stand_in.getip = (200, {"something": "else"})
    stand_in.redirect = (307, "https://house.example.invalid/")
    target = await _resolve(http, base)
    assert target == DialTarget(scheme="https", host="house.example.invalid", port=443)


def test_a_plain_remote_connect_target_is_still_a_tls_dial() -> None:
    from aioloxone.transport.cloud import remote_connect_getip_target

    target = remote_connect_getip_target(200, {"url": "http://house.example.invalid:80"})
    assert target == DialTarget(scheme="https", host="house.example.invalid", port=443)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("192.0.2.55:1900", ("192.0.2.55", 1900)),
        ("192.0.2.55", ("192.0.2.55", 80)),
        ("[2001:db8::1]:443", ("2001:db8::1", 443)),
        ("2001:db8::1", ("2001:db8::1", 80)),
        ("house.example.invalid", ("house.example.invalid", 80)),
    ],
)
def test_split_host_port(text: str, expected: tuple[str, int]) -> None:
    assert split_host_port(text, 80) == expected


@pytest.mark.parametrize("text", ["", "192.0.2.55:port", ":443"])
def test_split_host_port_refuses_garbage(text: str) -> None:
    with pytest.raises(LoxoneConnectionError):
        split_host_port(text, 80)


@pytest.mark.parametrize("flag", [True, "1", "true", 1.0])
def test_clouddns_open_flags(flag: object) -> None:
    target = clouddns_target({"Code": 200, "IP": "192.0.2.55:1900", "PortOpen": flag}, prefer_https=False)
    assert target.port == 1900


@pytest.mark.parametrize("flag", [False, "0", None, [1]])
def test_clouddns_closed_flags(flag: object) -> None:
    with pytest.raises(LoxoneConnectionError) as caught:
        clouddns_target({"Code": 200, "IP": "192.0.2.55:1900", "PortOpen": flag}, prefer_https=False)
    assert caught.value.reason == "remote-port-closed"


def test_clouddns_without_an_address_is_a_status_refusal() -> None:
    with pytest.raises(LoxoneConnectionError) as caught:
        clouddns_target({"Code": 200}, prefer_https=True)
    assert caught.value.reason == "remote-status-200"


def test_a_deep_cloud_json_object_is_absent() -> None:
    """[P] The cloud decoder applies the same nesting fallback as the other readers."""
    prefix = '{"Code":200,"IP":"device.invalid","PortOpen":1,"extra":'
    assert _json_object(prefix + "[]}") is not None
    assert _json_object(prefix + "[" * 1_001 + "]" * 1_001 + "}") is None


@pytest.mark.parametrize("port", ["9" * 4500, "65536", "0"], ids=["long", "out-of-range", "zero"])
def test_clouddns_refuses_unusable_ports(port: str) -> None:
    """[P] Unusable ports are address errors even beyond the decimal conversion limit."""
    with pytest.raises(LoxoneConnectionError) as caught:
        clouddns_target({"Code": 200, "IP": f"device.invalid:{port}", "PortOpen": 1}, prefer_https=False)
    assert caught.value.reason == "url-host"


def test_prefer_https_without_an_https_pair_uses_the_plain_pair() -> None:
    target = clouddns_target({"Code": 200, "IP": "192.0.2.55:1900", "PortOpen": 1}, prefer_https=True)
    assert target.scheme == "http"


@pytest.mark.parametrize("text", ["http://host:port", "http://[::1"])
def test_parse_url_refuses_an_unusable_port(text: str) -> None:
    with pytest.raises(LoxoneConnectionError) as caught:
        parse_url(text)
    assert caught.value.reason == "url-host"


def test_parse_url_reads_a_bare_ipv6_literal_as_a_host() -> None:
    parsed = parse_url("2001:db8::1")
    assert (parsed.host, parsed.port, parsed.scheme_given) == ("2001:db8::1", 80, False)


def test_dial_target_repr_hides_the_address() -> None:
    """The record reaches logs through ``%r``: host, domain and port stay out (SR-7.5)."""
    target = DialTarget(scheme="https", host="PERSONAL-host.invalid", port=1900, cloud_domain="PERSONAL-domain")
    text = repr(target)
    assert "PERSONAL" not in text
    assert "1900" not in text  # the port pins a service on a personal host: hidden, like Target's
    assert "https" in text  # the scheme is not personal: a reader still sees how it dials


@pytest.mark.parametrize(
    "location", ["http://device.invalid/", "//device.invalid/", "https://user@device.invalid/", "https://["]
)
def test_remote_redirect_requires_an_absolute_https_device_url(location: str) -> None:
    from aioloxone.transport.cloud import remote_connect_redirect_target

    with pytest.raises(LoxoneConnectionError) as caught:
        remote_connect_redirect_target(307, location)
    assert caught.value.reason == "url-choice"
