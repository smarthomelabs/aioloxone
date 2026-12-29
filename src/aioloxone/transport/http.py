"""The bootstrap HTTP phase: the API-key probe, the public key, the error map (transport §2.3, §2.7, §3).

Every request rides the caller's injected ``aiohttp.ClientSession`` with the
TLS value the caller decided outside the event loop (transport §1.2): this
module never creates a session and never builds an ``SSLContext``. Each GET is
bounded by the transport §3.3 budget — a per-request timeout and at most two
retries with an exponential base of 1 s — and only a transport-level failure
(refused, DNS, reset, timeout) is retried, never an answered status [P].

The one HTTP-side error map of transport §3.6 lives here as
:data:`HTTP_STATUS_ERRORS` and :func:`http_error`; the API-key probe has
exactly one parser, :func:`parse_probe`, feeding the typed
:class:`ApiKeyInfo` and the TLS decision :func:`decide_tls` (transport §10).
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import urljoin, urlsplit

import aiohttp

from aioloxone._reading import parse_json_text
from aioloxone.errors import (
    ErrorReason,
    LoxoneAuthError,
    LoxoneConnectionError,
    LoxoneError,
    LoxoneInvalidCredentialsError,
    LoxoneOutOfServiceError,
    LoxoneProtocolError,
    LoxoneSlotsExhaustedError,
    LoxoneTimeoutError,
    LoxoneTokenError,
    LoxoneUnsupportedError,
    LoxoneUserDisabledError,
)
from aioloxone.protocol.ll import HtmlError, LLResponse, parse_ll, recognise_html_error
from aioloxone.redaction import hidden_repr
from aioloxone.structure import meets_minimum_firmware
from aioloxone.transport import tuning
from aioloxone.transport.body import _decode_text, _read_bounded
from aioloxone.transport.cloud import (
    REDIRECT_STATUSES,
    DialTarget,
    _normalise_serial,
    apply_redirect_target,
    http_url,
    parse_url,
    tls_dial_target,
)

if TYPE_CHECKING:
    import ssl as _ssl

__all__ = [
    "HTTP_STATUS_ERRORS",
    "ApiKeyInfo",
    "HttpApi",
    "Sleep",
    "TlsDecision",
    "check_firmware_floor",
    "decide_tls",
    "http_error",
    "parse_probe",
]

_LOGGER: Final = logging.getLogger(__name__)

_CODE_OK: Final[int] = 200
_MAX_REDIRECTS: Final[int] = 10  # aiohttp's default limit
_CREDENTIAL_HEADERS: Final = ("Authorization", "Cookie", "Proxy-Authorization")

#: transport §3.6 rows 1-8: one class per status, the single place this layer
#: names a class for an HTTP reply [P on D v16 p. 9, 34]. Row 9 (transport
#: failures) is :meth:`HttpApi._get`'s, row 10 (the HTML 404 page) is
#: :func:`http_error`'s ``html_404`` branch, row 11 is :func:`check_firmware_floor`.
HTTP_STATUS_ERRORS: Final[Mapping[int, type[LoxoneError]]] = {
    401: LoxoneInvalidCredentialsError,
    403: LoxoneAuthError,
    423: LoxoneUserDisabledError,
    429: LoxoneAuthError,
    477: LoxoneTokenError,
    500: LoxoneConnectionError,
    503: LoxoneOutOfServiceError,
    901: LoxoneSlotsExhaustedError,
}

#: An unescaped single quote: the probe value's pseudo-JSON quote (transport §2.7).
_UNESCAPED_QUOTE: Final = re.compile(r"(?<!\\)'")

#: The no-choice TLS answers of transport §2.3 [D + O R4 §2.1].
_HTTPS_AVAILABLE: Final[int] = 1
_HTTPS_EXPIRED: Final[int] = 2

#: A value aiohttp takes for its ``ssl`` argument.
type SslArgument = _ssl.SSLContext | bool


def http_error(status: int, *, html_404: bool = False) -> LoxoneError:
    """Return the contract error transport §3.6 names for an HTTP-side signal.

    Args:
        status: The HTTP status, or the LL ``Code`` an HTTP reply carried.
        html_404: ``True`` when the answer was the HTML error page of an
            unknown route (row 10) — :class:`LoxoneUnsupportedError`.

    Returns:
        The error, carrying ``code``. A status outside the table is a
        connection error carrying the code: an unlisted answer is a fact about
        the server, not a credential fact.
    """
    if html_404:
        return LoxoneUnsupportedError(ErrorReason.ROUTE_UNKNOWN, "the Miniserver does not know this route")
    kind = HTTP_STATUS_ERRORS.get(status, LoxoneConnectionError)
    message = f"the Miniserver answered HTTP {status}"
    if kind is LoxoneUserDisabledError:
        return LoxoneUserDisabledError(message, code=status)
    return kind(message, code=status)


#: What :class:`ApiKeyInfo` shows in its ``repr``: every field except the serial.
_API_KEY_INFO_REPR_SHOWN: Final[frozenset[str]] = frozenset({"version", "https_status", "local", "is_in_trust"})


@dataclass(frozen=True, slots=True, kw_only=True)
class ApiKeyInfo:
    """The typed ``jdev/cfg/apiKey`` probe result (transport §2.7) [R + O + P].

    The integration's config flow consumes it (DHCP discovery, B.4).

    Args:
        serial: ``snr`` — personal data: never logged (transport §9.2).
        version: The firmware version text; firmware 17's ``msInfo`` has no
            version field, so this probe is the version source [O R4 §2.4].
        https_status: ``1`` TLS available, ``2`` certificate expired, ``None``
            absent (the Gen 1 shape).
        local: ``False`` when the request arrived through a cloud relay.
        is_in_trust: The trust flag; no rule keys on it.
    """

    serial: str
    version: str
    https_status: int | None = None
    local: bool | None = None
    is_in_trust: bool | None = None

    def __repr__(self) -> str:
        """Hide the serial: it is personal data (transport §9.2)."""
        return hidden_repr(self, _API_KEY_INFO_REPR_SHOWN)

    def check_serial(self, expected_serial: str | None) -> None:
        """Raise ``url-choice`` on a direct probe identity mismatch (§2.6) [P]."""
        if expected_serial is None:
            return
        expected = _normalise_serial(expected_serial)
        if not expected or _normalise_serial(self.serial) != expected:
            message = "the Miniserver does not match the configured serial"
            raise LoxoneConnectionError(message, reason=ErrorReason.URL_CHOICE)


def _probe_unparsable() -> LoxoneConnectionError:
    """Build the probe refusal, which carries no reply bytes (transport §2.7)."""
    message = "the API-key probe answer cannot be read"
    return LoxoneConnectionError(message, reason=ErrorReason.PROBE_REPLY_UNPARSABLE)


def _optional(document: Mapping[str, Any], key: str, kind: type) -> Any:
    """Read one optional probe field: ``null`` and a wrong type read as absent [P]."""
    value = document.get(key)
    if value is None or not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        return None
    return value


def parse_probe(value: object) -> ApiKeyInfo:
    """Parse the API-key probe's LL value (transport §2.7) [R + X].

    The value is a string holding **single-quoted** pseudo-JSON: unescaped
    single quotes are swapped for double quotes and the result parsed as JSON.
    A real JSON document passes unchanged, and an already decoded object value
    is read as it is.

    Raises:
        LoxoneConnectionError: ``reason="probe-reply-unparsable"`` when the
            value is not a key/value mapping after the swap, or lacks ``snr``
            or ``version``.
    """
    document: object = value
    if isinstance(value, str):
        document = parse_json_text(_UNESCAPED_QUOTE.sub('"', value))
        if document is None:
            raise _probe_unparsable()
    if not isinstance(document, Mapping):
        raise _probe_unparsable()
    serial = document.get("snr")
    version = document.get("version")
    if not isinstance(serial, str) or not serial or not isinstance(version, str) or not version:
        raise _probe_unparsable()
    return ApiKeyInfo(
        serial=serial,
        version=version,
        https_status=_optional(document, "httpsStatus", int),
        local=_optional(document, "local", bool),
        is_in_trust=_optional(document, "isInTrust", bool),
    )


def check_firmware_floor(info: ApiKeyInfo) -> None:
    """Refuse a firmware below the floor before the socket opens (transport §3.6 row 11).

    The floor and its evidence are ``auth.md`` §4.9's (read through
    :func:`aioloxone.structure.meets_minimum_firmware`), never re-derived here.

    Raises:
        LoxoneUnsupportedError: ``reason="firmware-below-floor"``, the version in
            the message.
    """
    if not meets_minimum_firmware(info.version):
        message = f"firmware {info.version} is below the supported floor"
        raise LoxoneUnsupportedError(ErrorReason.FIRMWARE_BELOW_FLOOR, message)


@dataclass(frozen=True, slots=True, kw_only=True)
class TlsDecision:
    """The TLS answer of transport §2.3: dial TLS or not, and whether to warn."""

    tls: bool
    warn: bool = False


def decide_tls(scheme: str | None, ssl: object, https_status: int | None) -> TlsDecision:
    """Decide TLS from the caller's choice and the probe — never from the port (transport §2.3).

    Args:
        scheme: The scheme the caller **typed** (``http``/``https``/``ws``/``wss``),
            or ``None`` when the input carried none.
        ssl: The caller's TLS value: ``False`` (plain), ``None`` (no choice) or a
            caller-built context (TLS).
        https_status: The probe's ``httpsStatus``.

    Returns:
        TLS when the caller chose it, plain when the caller chose that, and only
        in the no-choice branch (no scheme **and** ``ssl=None``) the probe's
        answer: ``1`` TLS, ``2`` plain with a warning, absent plain [D + O R4 §2.1].

    Raises:
        LoxoneConnectionError: ``reason="url-choice"`` for a contradiction — a
            TLS scheme with ``ssl=False``, or a plain scheme with a context [P].
    """
    typed = scheme.lower() if scheme is not None else None
    tls_scheme = typed in {"https", "wss"}
    plain_scheme = typed in {"http", "ws"}
    if (tls_scheme and ssl is False) or (plain_scheme and ssl not in (None, False)):
        message = "the address and the TLS setting contradict each other"
        raise LoxoneConnectionError(message, reason=ErrorReason.URL_CHOICE)
    if tls_scheme or ssl not in (None, False):
        return TlsDecision(tls=True)
    if plain_scheme or ssl is False:
        return TlsDecision(tls=False)
    if https_status == _HTTPS_AVAILABLE:
        return TlsDecision(tls=True)
    return TlsDecision(tls=False, warn=https_status == _HTTPS_EXPIRED)


#: An injectable sleep, so the retry back-off is tested without wall-clock time.
type Sleep = Callable[[float], Awaitable[None]]


def _redirect_url(
    base: str, location: str, *, tls: bool | None, serial: str | None = None, cloud_domain: str | None = None
) -> str:
    """Apply §2.3 and §2.6 to each hop before sending the GET [P]."""
    try:
        url = urljoin(base, location)
        target = urlsplit(url)
        if target.scheme in {"http", "https"} and target.hostname and target.username is None:
            decide_tls(target.scheme, tls, None)
            parsed = parse_url(url)
            hop = DialTarget(scheme=parsed.scheme, host=parsed.host, port=parsed.port, cloud_domain=cloud_domain)
            dial = tls_dial_target(hop, serial)
            if dial.host == hop.host:
                return url
            return target._replace(netloc=f"{dial.host}:{dial.port}").geturl()
    except ValueError:
        pass
    message = "the bootstrap redirect has no usable HTTP address"
    raise LoxoneConnectionError(message, reason=ErrorReason.URL_HOST)


class HttpApi:
    """The bootstrap GETs on the injected session (transport §3.1, §3.3).

    Args:
        session: The caller's ``aiohttp.ClientSession``.
        target: Where to send the requests.
        ssl: The aiohttp ``ssl`` value the caller decided (``False``, ``True`` for
            the session default, or a caller-built context).
        sleep: The back-off sleep.
        serial: Configured identity for TLS redirects to IP addresses (§2.6) [P].
        tries: Total tries per GET (``HTTP_CONNECT_TRIES``).
        timeout: Per-request timeout (``HTTP_REQUEST_TIMEOUT``).
        base_delay: Exponential base of the retry delay (``HTTP_RETRY_BASE_DELAY``).
    """

    def __init__(  # noqa: PLR0913 - the §3.3 budget triple is three keyword seams
        self,
        session: aiohttp.ClientSession,
        target: DialTarget,
        *,
        ssl: SslArgument,
        sleep: Sleep,
        serial: str | None = None,
        tries: int = tuning.HTTP_CONNECT_TRIES,
        timeout: float = tuning.HTTP_REQUEST_TIMEOUT,
        base_delay: float = tuning.HTTP_RETRY_BASE_DELAY,
    ) -> None:
        """Hold the session and the budget; nothing is sent here."""
        self._session = session
        self.target = target
        self._ssl = ssl
        self._serial = serial
        self._redirect_tls: bool | None = None
        if target.tls:
            self._redirect_tls = True
        elif ssl is False:
            self._redirect_tls = False
        self._sleep = sleep
        self._tries = tries
        self._timeout = timeout
        self._base_delay = base_delay

    async def _get_once(self, path: str) -> tuple[int, str, str]:
        """One GET: status, body text and the final URL after redirects."""
        url = http_url(self.target, path)
        timeout = aiohttp.ClientTimeout(total=self._timeout)
        tls = self._redirect_tls
        # One §3.3 budget across all hops. Even automatic discovery must
        # check the certificate name before following a TLS redirect [P].
        async with asyncio.timeout(self._timeout):
            for _ in range(_MAX_REDIRECTS):
                async with self._session.get(url, ssl=self._ssl, timeout=timeout, allow_redirects=False) as response:
                    location = response.headers.get("Location") or response.headers.get("URI")
                    if response.status not in REDIRECT_STATUSES or not location:
                        body = await _read_bounded(response, tuning.MAX_FETCH_BYTES)
                        return response.status, _decode_text(response, body), str(response.url)
                    base = str(response.url)
                    url = _redirect_url(
                        base, location, tls=tls, serial=self._serial, cloud_domain=self.target.cloud_domain
                    )
                    # A fresh GET reapplies session defaults. Never mutate the caller's headers (§2.5) [P].
                    has_credentials = self._session.auth is not None or any(
                        name in self._session.headers for name in _CREDENTIAL_HEADERS
                    )
                    if has_credentials and apply_redirect_target(base) != apply_redirect_target(url):
                        message = "cannot follow a bootstrap redirect with session credentials across origins"
                        raise LoxoneConnectionError(message, reason=ErrorReason.URL_CHOICE)
        message = "too many bootstrap redirects"
        raise aiohttp.ClientError(message)

    async def get_text(self, path: str) -> tuple[str, str]:
        """GET ``path`` with the §3.3 budget; return the body text and the final URL.

        Raises:
            LoxoneTimeoutError: every try timed out.
            LoxoneConnectionError: every try failed at the transport level.
            LoxoneError: the §3.6 class of an answered non-200 status.
        """
        last: LoxoneConnectionError = LoxoneConnectionError("the Miniserver is unreachable")
        for attempt in range(self._tries):
            if attempt:
                await self._sleep(self._base_delay * 2 ** (attempt - 1))
            failure: LoxoneError | None = None
            try:
                status, text, final_url = await self._get_once(path)
            except TimeoutError:
                last = LoxoneTimeoutError("the Miniserver did not answer in time")
                _LOGGER.debug("bootstrap GET try %d of %d timed out", attempt + 1, self._tries)
                continue
            except aiohttp.ClientSSLError:
                # A certificate or handshake failure is no refused/DNS/timeout failure:
                # the §3.3 budget does not retry it, and the next try would fail alike.
                message = "the TLS handshake with the Miniserver failed"
                failure = LoxoneConnectionError(message)
            except aiohttp.ClientError as exc:
                last = LoxoneConnectionError("the Miniserver is unreachable")
                _LOGGER.debug("bootstrap GET try %d of %d failed: %s", attempt + 1, self._tries, type(exc).__name__)
                continue
            if failure is not None:
                # Raise after the handler: the aiohttp cause names the host (§9).
                raise failure
            if status != _CODE_OK:
                raise http_error(status, html_404=recognise_html_error(text) is not None and status == 404)  # noqa: PLR2004 - row 10's status
            return text, final_url
        raise last

    async def get_ll(self, path: str) -> tuple[LLResponse, str]:
        """GET ``path`` and read its LL reply; map a non-200 ``Code`` through §3.6.

        Raises:
            LoxoneUnsupportedError: the answer is the HTML page of an unknown route.
            LoxoneProtocolError: the body is no LL envelope.
            LoxoneError: as :meth:`get_text`, and the §3.6 class of a non-200 ``Code``.
        """
        text, final_url = await self.get_text(path)
        reply = parse_ll(text)
        if isinstance(reply, HtmlError):
            raise http_error(reply.code, html_404=True)
        if not isinstance(reply, LLResponse):
            message = "the Miniserver answered without an LL envelope"
            raise LoxoneProtocolError(message, reason=ErrorReason.LL_UNPARSABLE)
        if reply.code != _CODE_OK:
            raise http_error(reply.code)
        return reply, final_url

    async def probe_api_key(self) -> tuple[ApiKeyInfo, str]:
        """``GET /jdev/cfg/apiKey``: reachability, firmware version, ``httpsStatus`` (transport §2.7).

        Returns:
            The typed probe and the final URL after any redirect (§2.5's input).
        """
        reply, final_url = await self.get_ll("jdev/cfg/apiKey")
        return parse_probe(reply.value), final_url

    async def get_public_key(self) -> str:
        """``GET /jdev/sys/getPublicKey`` — the one key endpoint (transport §3.1, auth §2.3).

        Returns:
            The key text exactly as served; :func:`aioloxone.protocol.crypto.load_miniserver_public_key`
            reads it. ``getcertificate`` is never requested.
        """
        reply, _ = await self.get_ll("jdev/sys/getPublicKey")
        if not isinstance(reply.value, str) or not reply.value:
            message = "the public key answer carries no key"
            raise LoxoneProtocolError(message, reason=ErrorReason.PUBLIC_KEY_NOT_SPKI)
        return reply.value
