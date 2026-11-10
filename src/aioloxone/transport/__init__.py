"""Asyncio transport over the caller's ``aiohttp.ClientSession`` (`docs/spec/transport.md`).

WP-A.6 delivers one connection pass: :class:`MiniserverClient` (the session),
the bootstrap HTTP helpers, the websocket channel with its keepalive and
watchdog, and Remote Connect resolution. The supervisor with back-off and the
close-code policy is WP-A.7's.
"""

from aioloxone.transport.cloud import (
    DialTarget,
    ParsedUrl,
    apply_redirect_target,
    build_base,
    dyndns_hostname,
    parse_url,
    resolve_remote,
    tls_dial_target,
    ws_url,
)
from aioloxone.transport.http import ApiKeyInfo, HttpApi, TlsDecision, decide_tls, http_error, parse_probe
from aioloxone.transport.session import MiniserverClient
from aioloxone.transport.websocket import Clock, ReplyRouter, SystemClock, WebsocketChannel

__all__ = [
    "ApiKeyInfo",
    "Clock",
    "DialTarget",
    "HttpApi",
    "MiniserverClient",
    "ParsedUrl",
    "ReplyRouter",
    "SystemClock",
    "TlsDecision",
    "WebsocketChannel",
    "apply_redirect_target",
    "build_base",
    "decide_tls",
    "dyndns_hostname",
    "http_error",
    "parse_probe",
    "parse_url",
    "resolve_remote",
    "tls_dial_target",
    "ws_url",
]
