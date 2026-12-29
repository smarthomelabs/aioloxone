"""Addresses, schemes, TLS hostnames and Remote Connect resolution (transport §2).

Everything here except :func:`resolve_remote` is a pure URL-in/URL-out
function pinned by ``docs/spec/vectors/transport.json`` (``url-*``,
``dyndns-*``, ``redirect-*``, ``remote-*``, ``tls-target-*``).
:func:`resolve_remote` adds the HTTP GETs, one per resolution step, and
always through the caller's injected ``aiohttp.ClientSession`` (transport
§1.2): this module never creates a session and never builds an
``SSLContext``.

Refusals are configuration-class connection errors carrying the sub-word of
transport §3.6 row 13 (``url-scheme``, ``url-host``, ``remote-status-<n>``,
``remote-port-closed``, ``tls-target-no-serial``) and raised before any auth
traffic [P]. Nothing in this module logs a host, a serial or a URL.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import urlsplit

import aiohttp

from aioloxone._reading import parse_json_text
from aioloxone.errors import ErrorReason, LoxoneConnectionError
from aioloxone.redaction import hidden_repr
from aioloxone.transport import tuning
from aioloxone.transport.body import _decode_text, _read_bounded

if TYPE_CHECKING:
    import ssl as _ssl
    from collections.abc import Mapping

__all__ = [
    "CLOUDDNS_URL",
    "DEFAULT_CLOUD_DOMAIN",
    "REMOTE_CONNECT_URL",
    "DialTarget",
    "ParsedUrl",
    "apply_redirect_target",
    "build_base",
    "clouddns_target",
    "dyndns_hostname",
    "http_url",
    "is_ip_address",
    "parse_url",
    "remote_connect_getip_target",
    "remote_connect_redirect_target",
    "resolve_remote",
    "split_host_port",
    "tls_dial_target",
    "ws_url",
]

#: The Loxone cloud domain a certificate hostname uses unless a CloudDNS answer
#: adopted a ``DataCenter`` (transport §2.4) [D v16 p. 13].
DEFAULT_CLOUD_DOMAIN: Final[str] = "loxonecloud.com"

#: Remote Connect, firmware 17 and later (transport §2.6 step 1) [D R4 §2.3].
REMOTE_CONNECT_URL: Final[str] = "https://connect.loxonecloud.com"

#: CloudDNS, deprecated in 2026 and supported "at least until end of 2026"
#: (transport §2.6 step 2) [D R4 §2.3].
CLOUDDNS_URL: Final[str] = "https://dns.loxonecloud.com"

_DEFAULT_PORTS: Final[dict[str, int]] = {"http": 80, "https": 443}
_TLS_SCHEMES: Final[frozenset[str]] = frozenset({"https", "wss"})
_SCHEME_PREFIX: Final = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_MAX_PORT: Final = 65535
_HOST_FORM_FORBIDDEN: Final = re.compile(r"[\s/\[\]]")
_CODE_OK: Final[int] = 200
#: HTTP redirects recognised during resolution and bootstrap (§2.5-§2.6) [P].
REDIRECT_STATUSES: Final[frozenset[int]] = frozenset({301, 302, 303, 307, 308})


@dataclass(frozen=True, slots=True, kw_only=True)
class ParsedUrl:
    """The accepted user input, normalised (transport §2.1).

    Args:
        scheme: ``http`` or ``https``, lower-cased.
        host: The host, brackets removed from an IPv6 literal.
        port: The explicit port, else the scheme's default.
        path: The path the input carried, ``""`` when none.
        scheme_given: Whether the caller typed a scheme. A missing scheme is
            the only input half of transport §2.3's "no choice" branch.
    """

    scheme: str
    host: str
    port: int
    path: str = ""
    scheme_given: bool = False

    def __repr__(self) -> str:
        """Print how the url was written; the host identifies the Miniserver (SR-7.5)."""
        return hidden_repr(self, ("scheme", "port", "path", "scheme_given"))


@dataclass(frozen=True, slots=True, kw_only=True)
class DialTarget:
    """A resolved place to dial: scheme, host, port and the adopted cloud domain.

    Every member is personal data (the device address, `structure.md` SR-7.5):
    the record is never logged (transport §9.1).

    Args:
        scheme: ``http`` or ``https``; the websocket scheme follows it (§2.2).
        host: A hostname or an IP literal without brackets.
        port: The port to dial.
        cloud_domain: The ``DataCenter`` a CloudDNS answer adopted, else ``None``.
    """

    scheme: str
    host: str
    port: int
    cloud_domain: str | None = None

    @property
    def tls(self) -> bool:
        """Whether this target is dialled over TLS."""
        return self.scheme in _TLS_SCHEMES

    def __repr__(self) -> str:
        """Print how it dials, not where: host, cloud domain and port stay out.

        The port pins a service on a personal host — the same call the
        resolved target makes (SR-7.5, `docs/contract.md` §Target).
        """
        return hidden_repr(self, ("scheme",))


def _configuration(message: str, *, reason: str) -> LoxoneConnectionError:
    """Build the configuration-class refusal of transport §3.6 row 13."""
    return LoxoneConnectionError(message, reason=reason)


def is_ip_address(host: str) -> bool:
    """Return whether ``host`` is an IPv4 or IPv6 literal (no brackets)."""
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def parse_url(text: str) -> ParsedUrl:
    """Parse ``host``, ``host:port`` or a full URL (transport §2.1) [P].

    A missing scheme means plain HTTP; a scheme other than http/https is
    refused, never downgraded; a missing port becomes the scheme default; an
    empty host or one with whitespace is a configuration error. A bare IPv6
    literal is read as an address first, so ``2001:db8::1`` is a host and not a
    ``host:port`` (the same rule as §2.4).

    Raises:
        LoxoneConnectionError: ``reason="url-scheme"`` or ``reason="url-host"``.
    """
    raw = text.strip()
    scheme_given = _SCHEME_PREFIX.match(raw) is not None
    if not scheme_given and is_ip_address(raw):
        raw = f"[{raw}]" if ":" in raw else raw
    try:
        split = urlsplit(raw if scheme_given else f"http://{raw}")
    except ValueError as exc:
        message = "the address cannot be parsed"
        raise _configuration(message, reason=ErrorReason.URL_HOST) from exc
    scheme = split.scheme.lower()
    if scheme not in _DEFAULT_PORTS:
        message = "only http and https addresses are accepted"
        raise _configuration(message, reason=ErrorReason.URL_SCHEME)
    host = split.hostname or ""
    if not host or any(character.isspace() for character in host):
        message = "the address carries no usable host"
        raise _configuration(message, reason=ErrorReason.URL_HOST)
    try:
        explicit = split.port
    except ValueError as exc:
        message = "the address carries an unusable port"
        raise _configuration(message, reason=ErrorReason.URL_HOST) from exc
    port = explicit if explicit is not None else _DEFAULT_PORTS[scheme]
    return ParsedUrl(scheme=scheme, host=host, port=port, path=split.path, scheme_given=scheme_given)


def _bracketed(host: str) -> str:
    """Return ``host`` ready for a URL authority: an IPv6 literal gets brackets."""
    return f"[{host}]" if ":" in host and not host.startswith("[") else host


def build_base(scheme: str, host: str, port: int) -> str:
    """Return ``host`` or ``host:port`` — the default port is omitted (transport §2.1) [P].

    Two spellings of one device never exist as two states: ``host:80`` over
    http and ``host:443`` over https both build ``host``.
    """
    authority = _bracketed(host)
    if _DEFAULT_PORTS.get(scheme.lower()) == port:
        return authority
    return f"{authority}:{port}"


def ws_url(scheme: str, host: str, port: int) -> str:
    """Return ``{ws|wss}://{host}:{port}/ws/rfc6455`` (transport §2.2) [D v16 p. 8 step 3].

    The websocket scheme follows the session's HTTP scheme and the port is
    always explicit.
    """
    ws_scheme = "wss" if scheme.lower() in _TLS_SCHEMES else "ws"
    return f"{ws_scheme}://{_bracketed(host)}:{port}/ws/rfc6455"


def http_url(target: DialTarget, path: str) -> str:
    """Return the HTTP URL of ``path`` on ``target``, port always explicit."""
    return f"{target.scheme}://{_bracketed(target.host)}:{target.port}/{path.lstrip('/')}"


def _normalise_serial(serial: str) -> str:
    """Ignore colons and ASCII case (§2.6) [P]. Probe spelling unverified (LC-SECFIX-L1-1)."""
    compact = serial.replace(":", "")
    return compact.lower() if compact.isascii() else compact


def dyndns_hostname(ip: str, serial: str, cloud_domain: str = DEFAULT_CLOUD_DOMAIN) -> str:
    """Build ``{ip-with-dashes}.{serial}.dyndns.{cloud_domain}`` (transport §2.4) [D v16 p. 11].

    The input is the **host alone**: a ``host:port`` string, brackets,
    whitespace or a slash is refused rather than dash-encoded, and an input
    that is not an IP literal is refused too — the builder exists for the
    address a certificate cannot cover. IPv4 dots and IPv6 colons become
    dashes, applied to the text as given, so ``2001:db8::1`` builds
    ``2001-db8--1`` [P — the document's replace rule, mechanically].

    Raises:
        LoxoneConnectionError: ``reason="dyndns-host-form"`` for a refused host,
            or ``url-choice`` for an invalid serial label after normalisation (§2.6) [P].
    """
    if _HOST_FORM_FORBIDDEN.search(ip) or not is_ip_address(ip):
        message = "the certificate hostname is built from a bare IP address only"
        raise _configuration(message, reason=ErrorReason.DYNDNS_HOST_FORM)
    serial = _normalise_serial(serial)
    if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", serial):
        message = "the configured serial cannot form a TLS hostname"
        raise _configuration(message, reason=ErrorReason.URL_CHOICE)
    dashed = ip.replace(".", "-").replace(":", "-")
    return f"{dashed}.{serial}.dyndns.{cloud_domain}"


def apply_redirect_target(final_url: str) -> DialTarget:
    """Extract the URL's scheme, host and port for origin checks [P, transport §2.5].

    The caller rejects a changed origin. The TLS hostname rebuild is a
    separate step in :func:`tls_dial_target` (§2.6).
    """
    parsed = parse_url(final_url)
    return DialTarget(scheme=parsed.scheme, host=parsed.host, port=parsed.port)


def tls_dial_target(
    target: DialTarget,
    serial: str | None,
) -> DialTarget:
    """Rebuild a TLS dial at a bare IP as the dyndns hostname (transport §2.6) [D v16 p. 10-11 + P].

    Only a configured serial may supply the DNS label [P]. A hostname passes through
    unchanged, a plain dial keeps its IP, and a TLS dial at a bare IP becomes
    ``dyndns_hostname(ip, serial, cloud_domain)`` under the adopted
    ``cloud_domain`` (or the default) — "certificates cannot be created for
    IP-Addresses" [D v16 p. 10].

    Raises:
        LoxoneConnectionError: ``reason="tls-target-no-serial"`` when the dial is
            TLS at an IP without a configured serial, or ``url-choice`` for
            a serial that cannot form one DNS label.
    """
    host = target.host.strip("[]")
    if not target.tls or not is_ip_address(host):
        return target
    if not serial:
        message = "a TLS dial at an IP address needs the device serial"
        raise _configuration(message, reason=ErrorReason.TLS_TARGET_NO_SERIAL)
    domain = target.cloud_domain or DEFAULT_CLOUD_DOMAIN
    return DialTarget(
        scheme=target.scheme,
        host=dyndns_hostname(host, serial, domain),
        port=target.port,
        cloud_domain=target.cloud_domain,
    )


def split_host_port(text: str, default_port: int) -> tuple[str, int]:
    """Split a CloudDNS ``host:port`` string (transport §2.6) [D v16 p. 12-13].

    ``[2001:db8::1]:443`` splits at the colon after the closing bracket and
    loses its brackets; a bare IP literal (IPv6 included) has no port part.

    Raises:
        LoxoneConnectionError: ``reason="url-host"`` for an empty or unusable value.
    """
    value = text.strip()
    if value.startswith("["):
        host, _, rest = value[1:].partition("]")
        port_text = rest.removeprefix(":")
    elif is_ip_address(value):
        host, port_text = value, ""
    else:
        host, _, port_text = value.rpartition(":") if ":" in value else (value, "", "")
    if not host or (port_text and (len(port_text) > len(str(_MAX_PORT)) or not port_text.isdecimal())):
        message = "the cloud service answered an unusable address"
        raise _configuration(message, reason=ErrorReason.URL_HOST)
    port = int(port_text) if port_text else default_port
    if not 1 <= port <= _MAX_PORT:
        message = "the cloud service answered an unusable port"
        raise _configuration(message, reason=ErrorReason.URL_HOST)
    return host, port


def _remote_status(status: int) -> LoxoneConnectionError:
    """Build the ``remote-status-<n>`` refusal (transport §2.6, §3.6 row 13)."""
    message = "the Loxone cloud service refused the resolution"
    return LoxoneConnectionError(message, reason=f"remote-status-{status}", code=status)


def _https_target(url: str) -> DialTarget:
    """Read a Remote Connect target: the service speaks TLS only (transport §2.6) [D v16 p. 13]."""
    parsed = parse_url(url)
    port = parsed.port if parsed.scheme == "https" else _DEFAULT_PORTS["https"]
    return DialTarget(scheme="https", host=parsed.host, port=port)


def remote_connect_getip_target(status: int, body: Mapping[str, Any] | None) -> DialTarget:
    """Read the Remote Connect ``getip`` answer: a JSON object whose ``url`` is the target.

    Not rebuilt here: :func:`tls_dial_target` is the later step (transport §2.6).

    Raises:
        LoxoneConnectionError: ``remote-status-<n>`` for a refusal status or an
            answer without a usable ``url``.
    """
    url = body.get("url") if body is not None else None
    if status != _CODE_OK or not isinstance(url, str) or not url:
        raise _remote_status(status)
    return _https_target(url)


def remote_connect_redirect_target(status: int, location: str | None) -> DialTarget:
    """Read the Remote Connect 307 answer: its ``Location`` is the device URL (transport §2.6).

    Raises:
        LoxoneConnectionError: ``remote-status-<n>`` for anything but a redirect
            carrying a ``Location``, or ``url-choice`` for an unsafe target [P].
    """
    if status not in REDIRECT_STATUSES or not location:
        raise _remote_status(status)
    try:
        target = urlsplit(location)
        if target.scheme == "https" and target.hostname and target.username is None:
            return _https_target(location)
    except ValueError:
        pass
    message = "Remote Connect requires an HTTPS device URL"
    raise _configuration(message, reason=ErrorReason.URL_CHOICE)


def _flag(value: object) -> bool:
    """Read a CloudDNS ``PortOpen``/``PortOpenHTTPS`` flag [D v16 p. 12] — a flag, never a port."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true"}
    return False


def clouddns_target(body: Mapping[str, Any], *, prefer_https: bool) -> DialTarget:
    """Read a CloudDNS answer (transport §2.6 step 2) [D v16 p. 11-13].

    ``Code`` other than 200 is ``remote-status-<code>``. ``prefer_https`` picks
    the ``IPHTTPS`` pair when the answer carries one; the chosen pair's open
    flag false is ``remote-port-closed`` — never a silent dial and never a
    scheme switch. ``DataCenter`` replaces the cloud domain.

    Raises:
        LoxoneConnectionError: ``remote-status-<code>``, ``remote-port-closed``
            or ``url-host``.
    """
    code = body.get("Code")
    status = code if isinstance(code, int) and not isinstance(code, bool) else 0
    if status != _CODE_OK:
        raise _remote_status(status)
    https_pair = body.get("IPHTTPS")
    use_https = prefer_https and isinstance(https_pair, str) and bool(https_pair)
    address = https_pair if use_https else body.get("IP")
    is_open = body.get("PortOpenHTTPS") if use_https else body.get("PortOpen")
    if not isinstance(address, str) or not address:
        raise _remote_status(status)
    if not _flag(is_open):
        message = "the cloud service reports the Miniserver port closed"
        raise LoxoneConnectionError(message, reason=ErrorReason.REMOTE_PORT_CLOSED)
    scheme = "https" if use_https else "http"
    host, port = split_host_port(address, _DEFAULT_PORTS[scheme])
    center = body.get("DataCenter")
    domain = center if isinstance(center, str) and center else None
    return DialTarget(scheme=scheme, host=host, port=port, cloud_domain=domain)


async def _get(
    session: aiohttp.ClientSession,
    url: str,
    *,
    ssl: _ssl.SSLContext | bool,
    request_timeout: float,
) -> tuple[int, str, str | None]:
    """GET ``url`` through the injected session; return status, body and ``Location``."""
    async with session.get(
        url,
        ssl=ssl,
        allow_redirects=False,
        timeout=aiohttp.ClientTimeout(total=request_timeout),
    ) as response:
        body = await _read_bounded(response, tuning.MAX_FETCH_BYTES)
        return response.status, _decode_text(response, body), response.headers.get("Location")


def _json_object(text: str) -> Mapping[str, Any] | None:
    """Return ``text`` as a JSON object, or ``None`` when it is not one."""
    document = parse_json_text(text)
    return document if isinstance(document, dict) else None


async def resolve_remote(  # noqa: PLR0913 - the injected services are keyword-only seams
    session: aiohttp.ClientSession,
    serial: str,
    *,
    prefer_https: bool = True,
    ssl: _ssl.SSLContext | bool = True,
    request_timeout: float = 10.0,
    remote_connect_url: str = REMOTE_CONNECT_URL,
    clouddns_url: str = CLOUDDNS_URL,
) -> DialTarget:
    """Resolve a serial to the address to dial, **before** the websocket (transport §2.6).

    The websocket follows no redirects [D R4 §2.3], so the target is resolved
    first, in order: Remote Connect's ``getip`` JSON, its 307 form, then
    CloudDNS. A step that answers a refusal or fails at the transport level
    hands over to the next; when every step fails, the last step's error is
    raised. The result went through :func:`tls_dial_target`, so a TLS target
    at an IP is already the dyndns hostname. The service URLs are seams for
    tests and for a data-center endpoint; the defaults are Loxone's.

    Raises:
        LoxoneConnectionError: the last step's refusal or transport failure.
    """
    last: LoxoneConnectionError = _remote_status(0)
    try:
        status, text, _ = await _get(
            session,
            f"{remote_connect_url}/{serial}/getip?snr={serial}",
            ssl=ssl,
            request_timeout=request_timeout,
        )
        return tls_dial_target(remote_connect_getip_target(status, _json_object(text)), serial)
    except LoxoneConnectionError as exc:
        last = exc
    except (aiohttp.ClientError, TimeoutError):
        last = LoxoneConnectionError("the Remote Connect service is unreachable")
    try:
        status, _, location = await _get(
            session, f"{remote_connect_url}/{serial}", ssl=ssl, request_timeout=request_timeout
        )
        return tls_dial_target(remote_connect_redirect_target(status, location), serial)
    except LoxoneConnectionError as exc:
        last = exc
    except (aiohttp.ClientError, TimeoutError):
        last = LoxoneConnectionError("the Remote Connect service is unreachable")
    cloud_tls = parse_url(clouddns_url).scheme == "https"
    if not cloud_tls and parse_url(remote_connect_url).scheme == "https":
        message = "an HTTPS lookup requires an HTTPS fallback resolver"
        raise _configuration(message, reason=ErrorReason.URL_CHOICE)
    try:
        status, text, _ = await _get(
            session,
            f"{clouddns_url}/?getip&snr={serial}&json=true",
            ssl=ssl,
            request_timeout=request_timeout,
        )
        body = _json_object(text)
        if status != _CODE_OK or body is None:
            raise _remote_status(status)
        target = clouddns_target(body, prefer_https=prefer_https)
        if not target.tls and cloud_tls:
            message = "CloudDNS cannot downgrade an HTTPS connection"
            raise _configuration(message, reason=ErrorReason.URL_CHOICE)
        return tls_dial_target(target, serial)
    except LoxoneConnectionError as exc:
        last = exc
    except (aiohttp.ClientError, TimeoutError):
        last = LoxoneConnectionError("the CloudDNS service is unreachable")
    raise last
