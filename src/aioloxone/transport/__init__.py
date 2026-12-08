"""Asyncio transport over the caller's ``aiohttp.ClientSession`` (`docs/spec/transport.md`).

:class:`MiniserverClient` is the session (WP-A.6's pass, WP-A.7's
supervision): the bootstrap HTTP helpers, the websocket channel with its
keepalive and watchdog, Remote Connect resolution, and the
:class:`Supervisor` with back-off and the close-code policy table
(:mod:`aioloxone.transport.policy`; its rows are read-only values), and the
caller-owned :class:`AuthFailureLedger` that carries the transient-401 window
across the clients a consumer builds for one Miniserver.

The package root (:mod:`aioloxone`) re-exports the names a consumer of the
client needs — :class:`MiniserverClient`, its probe result
:class:`ApiKeyInfo`, :class:`AuthFailureLedger` and the one-call
:func:`probe` (WP-P.8) — so a consumer imports those one way; everything
else stays under ``aioloxone.transport``.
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
from aioloxone.transport.policy import CLOSE_POLICY, FATAL_CLOSE_CODES, LL_POLICY, AuthFailureLedger, ClosePolicy
from aioloxone.transport.session import MiniserverClient, probe
from aioloxone.transport.supervisor import PassEnding, Supervisor
from aioloxone.transport.websocket import Clock, ReplyRouter, SystemClock, WebsocketChannel

__all__ = [
    "CLOSE_POLICY",
    "FATAL_CLOSE_CODES",
    "LL_POLICY",
    "ApiKeyInfo",
    "AuthFailureLedger",
    "Clock",
    "ClosePolicy",
    "DialTarget",
    "HttpApi",
    "MiniserverClient",
    "ParsedUrl",
    "PassEnding",
    "ReplyRouter",
    "Supervisor",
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
    "probe",
    "resolve_remote",
    "tls_dial_target",
    "ws_url",
]
