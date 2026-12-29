"""The transport §5.7 device reads: ``fetch_file`` and ``sys_info`` over HTTP.

Both are caller-initiated HTTP reads on the caller's injected ``aiohttp.Client-
Session`` (transport §1.2) against the session's adopted dial target (transport
§2.5-§2.7): this module never creates a session and never builds an
``SSLContext``. They are not bootstrap GETs, so they do not ride the §3.3 retry
budget — one GET each, bounded by the request timeout, no retry.

``fetch_file`` (transport §5.7, gate item CG-F12-3 / CG-G10-11) is the one place
the library assembles an authenticated device-file URL: two GETs — the plain
``jdev/sys/getkey`` (the one-time key of auth §4.4a, HTTP carrier, spent by the
one request that follows it) and then the file on the HTTP token form
``{path}?autht={tokenHash}&user={user}`` with ``tokenHash = HMAC-{hashAlg}(key,
token)`` per auth §3.2 and the persisted ``TokenData.hashAlg`` (auth §4.4a's rule
for a key that arrives without an algorithm). **Plain, never ``enc``**: the file
family is not encryptable (auth §7.6, v16 p. 26). The auth construction lives
behind :func:`file_fetch_url` alone because **LC-F.12-5** is open (whether every
generation serves these non-``/jdev`` routes with that form); the flip is local.

**The URL is never logged.** The token form puts a credential in the query
string, so the whole URL and the raw path are unloggable (transport §5.7, §9.1).
The only line this module writes is transport §9.1's one line per failed §5.7
read, carrying the *route word* (the leading path segment, the identifying
segments dropped), the refusal word and the byte count — at DEBUG, since the
failure is raised to the caller — never a URL. A successful read logs nothing.

The body of a file is refused **before it is read** when it exceeds
``MAX_FETCH_BYTES`` (transport §5.7, §6.4): a declared ``Content-Length`` over
the bound is refused outright, and a missing or lying length is caught while
the body is accumulated piece by piece to EOF — one ``read()`` returns only
what is buffered — both as ``LoxoneProtocolError`` with reason
``oversize-body`` (the CG-G10-8 refusal-word table). A non-200 reply is read only
as far as the head of its body — enough to spot the §3.6 HTML error page — so an
error body of any size is never waited for or accumulated either.

``sys_info`` hands out the raw ``/jdev/sys/info`` text [O R4 §2.12]: no parsing
and no BOM handling here — those belong to ``controls/system.md``. The read is
built on the same bounded reader as ``fetch_file``, capped at that file's
``MAX_SYS_INFO_BYTES`` ("refuse anything above 1 MiB before the parser sees
it", ``controls/system.md`` §1): the cap applies *while* the reply is read —
over a declared ``Content-Length`` or past a missing or lying one — so an
oversize body never accumulates in memory, let alone reaches the parser.
Its carrier is the file family's HTTP token form — the owner decision of
2026-11-20, [I] and pinned by **LC-L.1-1** — chosen in :func:`sys_info_url`
alone.

A Miniserver that will not serve a token-form route under the presented rights
can answer **HTTP 200 with an ``LL`` envelope whose ``Code`` refuses the
command** — observed live 2026-11-25 on a Gen 1 (firmware 17.3.11.10) for
``jdev/sys/info`` [O **LC-L.1-1**]. Such a body is a refusal, not reply data:
:func:`_ll_refusal` recognises it with the one §6 parser
(:func:`aioloxone.protocol.ll.parse_ll` — no second parser) and both reads
raise the contract's ``LoxoneCommandRejected`` carrying the code. An envelope
with a 2xx ``Code`` and every non-envelope body (the XML text, a camera
still) pass through unchanged, as §5.7 says the raw text is returned.

The HTTP status → error mapping is transport §3.6's one table, reused from
:func:`aioloxone.transport.http.http_error`; transport failures and timeouts are
wrapped at this boundary — with ``raise … from None``, because the cause of a
file-GET failure names the credential-carrying URL and §9.1 keeps that out of
every traceback, not only out of the log. Redirects are never followed: the
adopted base moves only through §2.6, so a 3xx is an error through the same
table.
"""

from __future__ import annotations

import codecs
import logging
from collections.abc import Mapping
from typing import TYPE_CHECKING, Final

import aiohttp

from aioloxone.errors import (
    ErrorReason,
    LoxoneArgumentError,
    LoxoneCommandRejected,
    LoxoneConnectionError,
    LoxoneError,
    LoxoneProtocolError,
    LoxoneTimeoutError,
)
from aioloxone.protocol import crypto
from aioloxone.protocol.commands import percent_encode_credential
from aioloxone.protocol.crypto import HashAlg
from aioloxone.protocol.ll import HtmlError, LLResponse, parse_ll, recognise_html_error
from aioloxone.transport import tuning
from aioloxone.transport.cloud import DialTarget, http_url
from aioloxone.transport.http import http_error

if TYPE_CHECKING:
    from aioloxone.contract import TokenData
    from aioloxone.transport.http import SslArgument

__all__ = ["fetch_file", "file_fetch_url", "sys_info", "sys_info_url"]

_LOGGER: Final = logging.getLogger(__name__)

_CODE_OK: Final[int] = 200
_HTTP_NOT_FOUND: Final[int] = 404
#: The first status above the 2xx band: an ``LL`` ``Code`` below this and at
#: or above :data:`_CODE_OK` is a success, every other value is a refusal.
_CODE_3XX: Final[int] = 300

#: The byte prefix an ``LL`` envelope can start with: whitespace and a UTF-8
#: BOM before the opening brace. Checked on the bytes so a device file (a
#: JPEG, a PNG) never goes near the JSON parser at all.
_ENVELOPE_LEAD: Final[bytes] = b" \t\r\n\x0b\x0c\xef\xbb\xbf"

#: The one-time key request of auth §4.4a, sent plain over HTTP before the file.
_GETKEY_PATH: Final[str] = "jdev/sys/getkey"
#: The undocumented diagnostics endpoint [O R4 §2.12].
_SYS_INFO_PATH: Final[str] = "jdev/sys/info"

#: The leading path segments §9.1's log line may name: the command routes, the
#: bell pictures and the structure file's directory (§5.7, §3.4).
_KNOWN_ROUTES: Final[frozenset[str]] = frozenset({"jdev", "dev", "camimage", "data"})

#: The control echoes a refusal's message may repeat, in both spellings
#: (protocol §6.8): the diagnostics read [O **LC-L.1-1**].
_KNOWN_CONTROLS: Final[frozenset[str]] = frozenset({_SYS_INFO_PATH, "dev/sys/info"})

#: The streaming read's piece size — bound-checked after every piece (§5.7).
_READ_CHUNK: Final[int] = 64 * 1024
#: How much of a non-200 body is ever read: enough to recognise the HTML error
#: page of §3.6; the rest of an error reply is never waited for or accumulated.
_ERROR_BODY_PREFIX: Final[int] = 64 * 1024
#: The fallback charset: of a reply that declares none, and of one that names a
#: codec this machine does not have — the default the unbounded decode path used
#: before this reader was bounded (aiohttp's fallback for this route).
_DEFAULT_REPLY_CHARSET: Final[str] = "utf-8"


def file_fetch_url(target: DialTarget, path: str, *, user: str, token_hash: str) -> str:
    """Return the authenticated device-file URL (transport §5.7, **LC-F.12-5**).

    ``{path}?autht={tokenHash}&user={user}`` against the adopted ``target``: the
    single place the file family's URL is assembled, so it is the single place
    to flip if **LC-F.12-5** finds another form. The result carries a
    credential — it is returned, never logged (transport §9.1).
    """
    return _token_form_url(target, path, user=user, token_hash=token_hash)


def sys_info_url(target: DialTarget, *, user: str, token_hash: str) -> str:
    """Return the authenticated ``/jdev/sys/info`` URL — the route-choice helper, [I] **LC-L.1-1**.

    The single place the diagnostics read's carrier and auth form are chosen.
    The spec names no form for this route (testing §2 limits ``?autht=`` to the
    file family, transport §3.4 rules basic auth out as a client path); the
    owner decision of 2026-11-20 rides it the file family's token form, pending
    **LC-L.1-1**. If hardware answers differently, this function is the flip.
    """
    return _token_form_url(target, _SYS_INFO_PATH, user=user, token_hash=token_hash)


def _token_form_url(target: DialTarget, path: str, *, user: str, token_hash: str) -> str:
    """Assemble ``{path}?autht={tokenHash}&user={user}`` — the one place the query is built.

    ``token_hash`` is lower-case hex (auth §3.2); the user rides auth §3.5's
    one credential encoder (F#8), not a form encoder, so a space is ``%20``
    and never ``+``.
    """
    query = f"autht={token_hash}&user={percent_encode_credential(user)}"
    return f"{http_url(target, path)}?{query}"


def _request_error(message: str, *, reason: str | None = None) -> LoxoneProtocolError:
    """Build a body-level protocol refusal carrying no URL, path or credential."""
    return LoxoneProtocolError(message, reason=reason)


def _checked_path(path: str) -> None:
    """Refuse a path that cannot ride the token form before any byte is sent.

    Contract §Errors, the `LoxoneArgumentError` row: a command refused **before
    sending** because an argument is outside its documented domain
    (``reason="argument_out_of_range"``), and it never reaches the wire. A
    ``?`` splices into the token query, a ``#`` pushes the credential into the
    fragment, a ``..`` segment walks the route elsewhere, a scheme or a leading
    ``//`` repoints the request at another host, a ``%`` escape could rebuild a
    ``..`` the segment check never sees (``%2e%2e``, review r2-4), and control
    characters are never part of a device path (review finding 7).
    """
    outside_domain = (
        any(char in path for char in "?#%")  # a percent escape could rebuild ``..`` (review r2-4)
        or ".." in path.split("/")
        or "://" in path
        or path.startswith("//")
        or any(not char.isprintable() for char in path)  # control characters and DEL
    )
    if outside_domain:
        message = "the device file path cannot ride the token form"
        raise LoxoneArgumentError(message, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)


def _oversize() -> LoxoneProtocolError:
    """Refuse a body over the read's bound before the caller sees it (§5.7).

    The bound is the caller's: ``MAX_FETCH_BYTES`` for the file family,
    ``MAX_SYS_INFO_BYTES`` for ``sys_info`` (``controls/system.md`` §1).
    """
    message = "the device reply is larger than the read limit"
    return _request_error(message, reason=ErrorReason.OVERSIZE_BODY)


def _ll_refusal(body: bytes) -> LLResponse | None:
    """Return the refusal inside an HTTP 200 body, or ``None`` when there is none.

    A Miniserver that will not serve a token-form route under the presented
    rights answers HTTP 200 with an ``LL`` envelope whose ``Code`` refuses the
    command — observed live 2026-11-25 on a Gen 1 (firmware 17.3.11.10) as the
    66-byte body ``{"LL": {"control": "dev/sys/info", "value": "",
    "Code": "403"}}`` [O **LC-L.1-1**]. The one §6 parser decides the shape and
    accepts every dialect and ``Code``/``code`` spelling (§6.5a); a body that
    parses to no envelope, parses to nothing at all, carries no code (the
    parser's synthetic ``0``), or carries a 2xx ``Code`` is ordinary reply
    data — the XML diagnostics text, a camera still — and passes through
    unchanged as §5.7 requires.
    """
    head = body.lstrip(_ENVELOPE_LEAD)
    if not head.startswith(b"{"):
        return None  # cheap byte gate: an image or an XML body never reaches the parser
    try:
        reply = parse_ll(head.decode(_DEFAULT_REPLY_CHARSET, errors="replace"))
    except LoxoneProtocolError:
        return None  # a brace-open body that is no envelope is reply data, not a refusal
    if isinstance(reply, LLResponse) and reply.code != 0 and not _CODE_OK <= reply.code < _CODE_3XX:
        return reply
    return None


def _refused(refusal: LLResponse) -> LoxoneCommandRejected:
    """Build the contract's error for a non-success ``LL Code`` inside an HTTP 200.

    Contract §Errors, the ``LoxoneCommandRejected`` row — the class named for a
    "non-success LL ``Code`` (carries ``code``)": the integration's plain
    ``HomeAssistantError``, never a reauth. The auth family is the wrong answer
    here [O **LC-L.1-1**]: the same user serves the XML over basic auth while
    the app token's rights refuse the route, so re-authenticating changes
    nothing (the same reading auth §8 gives ``token-rights-denied``). The
    message carries the code, and the control echo only when it is the one this
    layer knows — never any other text the device sent, nor the URL, path, user
    or token (AGENTS.md rule 2).
    """
    control = refusal.control if refusal.control.lower() in _KNOWN_CONTROLS else "the device read"
    message = f"the Miniserver refused {control} with Code {refusal.code}"
    return LoxoneCommandRejected(refusal.code, message, reason=ErrorReason.LL_REFUSAL)


def _route_word(path: str) -> str:
    """Return the leading path segment when it is a known route, else ``other``.

    The raw path (a ``camimage/{uuidAction}/{timestamp}`` carries an action uuid
    and a timestamp) is never logged; the route word names the route, not the
    file, and never a credential, which is transport §9.1's rule. A path of one
    segment is a file name, which can name a person, so the word comes from
    :data:`_KNOWN_ROUTES` and never from the path itself.
    """
    word = path.strip("/").split("/", 1)[0].lower()
    return word if word in _KNOWN_ROUTES else "other"


def _refusal_word(failure: LoxoneError) -> str:
    """Return the one word naming a failed read for §9.1's line: reason, code or class."""
    reason = getattr(failure, "reason", None)
    if reason:
        return str(reason)
    code = getattr(failure, "code", None)
    if code is not None:
        return f"http-{code}"
    return type(failure).__name__.removeprefix("Loxone").lower()


def _log_failed_read(path: str, failure: LoxoneError, count: int) -> None:
    """Write transport §9.1's one line for one failed §5.7 read, once.

    §9.1 asks for *"one line per failed §5.7 read carrying the route word and
    the byte count — never a URL, whose query carries a credential"*. The count
    is the body bytes seen — declared or streamed — and 0 when none were; the
    reason word is the error's own (review 4). DEBUG, not WARNING: the failure
    is raised to the caller and §9.1 keeps DEBUG detail / INFO summary for
    raised failures, reserving WARNING for callback exceptions (the level
    stands as an owner question in the WP-L.1 report).
    """
    _LOGGER.debug("device read failed (route %s): %s, %d bytes", _route_word(path), _refusal_word(failure), count)


class _BytesSeen:
    """The running count of body bytes of one read, for §9.1's line."""

    def __init__(self) -> None:
        self.count = 0


def _one_time_key(reply: LLResponse) -> str:
    """Return the key a ``getkey`` reply carries, in whichever shape it arrives.

    Whether that reply is a bare string or an object is unpinned (**LC-F.7-3**),
    so both shapes are read; anything else carries no key. The key is a secret:
    it never enters a message, ``repr`` or diagnostic (auth §9.1).
    """
    value: object = reply.value
    if isinstance(value, str):
        return value
    carried = value.get("key") if isinstance(value, Mapping) else None
    return carried if isinstance(carried, str) else ""


async def _get(
    session: aiohttp.ClientSession, url: str, *, ssl: SslArgument, request_timeout: float
) -> tuple[str, int]:
    """GET ``url`` once on the injected session; return the body text and status.

    Raises:
        LoxoneTimeoutError: the request did not answer inside ``timeout``.
        LoxoneConnectionError: a transport failure or a failed TLS handshake.
        LoxoneError: the transport §3.6 class of an answered non-200 status.
    """
    try:
        async with session.get(
            url,
            ssl=ssl,
            timeout=aiohttp.ClientTimeout(total=request_timeout),
            allow_redirects=False,
            raise_for_status=False,  # a caller session may set it; the status table decides (review r2-2)
        ) as response:
            text = await response.text(errors="replace")
            if response.status != _CODE_OK:
                html_404 = recognise_html_error(text) is not None and response.status == _HTTP_NOT_FOUND
                raise http_error(response.status, html_404=html_404)
            return text, response.status
    except TimeoutError:
        failure: LoxoneError = LoxoneTimeoutError("the Miniserver did not answer the device read in time")
    except aiohttp.ClientSSLError:
        failure = LoxoneConnectionError("the TLS handshake with the Miniserver failed")
    except aiohttp.ClientError:
        failure = LoxoneConnectionError("the Miniserver is unreachable")
    # Raised after the handler, not inside it: ``from None`` only hides the cause, while
    # ``__context__`` would still hold the aiohttp error whose text is the credential URL
    # (review r2-3).
    raise failure


async def _get_key(
    session: aiohttp.ClientSession, target: DialTarget, *, ssl: SslArgument, request_timeout: float
) -> str:
    """Fetch the one-time key from the plain ``jdev/sys/getkey`` (auth §4.4a, HTTP carrier).

    Raises:
        LoxoneProtocolError: the answer carries no LL envelope or no decodable key.
        LoxoneError: as :func:`_get`, and the §3.6 class of a non-200 ``Code``.
    """
    text, _ = await _get(session, http_url(target, _GETKEY_PATH), ssl=ssl, request_timeout=request_timeout)
    reply = parse_ll(text)
    if isinstance(reply, HtmlError):
        raise http_error(reply.code, html_404=True)
    if not isinstance(reply, LLResponse):
        message = "the getkey answer carries no LL envelope"
        raise _request_error(message, reason=ErrorReason.LL_UNPARSABLE)
    if reply.code != _CODE_OK:
        raise http_error(reply.code)
    key = _one_time_key(reply)
    if not key:
        message = "the getkey answer carries no usable key"
        raise _request_error(message, reason=ErrorReason.SALT_UNUSABLE)
    if not _is_hex(key):
        message = "the getkey answer carries a key that is not hex"
        raise _request_error(message, reason=ErrorReason.SALT_UNUSABLE)
    return key


def _is_hex(value: str) -> bool:
    """Whether the value is in ``bytes.fromhex``'s domain — the shape ``hmac_hex`` needs."""
    try:
        bytes.fromhex(value)
    except ValueError:
        return False
    return True


def _reply_charset(declared: str | None) -> str:
    """Return the codec name to decode a reply body with — never an unknown one.

    A reply may declare a charset this machine has no codec for. The name is
    resolved once with :func:`codecs.lookup`; a name that resolves to nothing
    falls back to :data:`_DEFAULT_REPLY_CHARSET`, which is what main's
    ``response.text()`` did through aiohttp's ``get_encoding``. Handing the
    unknown name to ``bytes.decode`` would raise a bare ``LookupError``,
    outside the contract's error hierarchy (contract §Errors).
    """
    if not declared:
        return _DEFAULT_REPLY_CHARSET
    try:
        return codecs.lookup(declared).name
    except (LookupError, ValueError):
        return _DEFAULT_REPLY_CHARSET


def _default_sys_info_bound() -> int:
    """Return the default ``sys_info`` bound, ``MAX_SYS_INFO_BYTES``.

    Imported on use: importing the transport (layer b) must not load the
    controls registry (layer c) — review F5. The constant's final home below
    both layers is the owner's call.
    """
    from aioloxone.controls.system import MAX_SYS_INFO_BYTES  # noqa: PLC0415 - layering: read lazily, see review F5

    return MAX_SYS_INFO_BYTES


async def _bounded_get(  # noqa: PLR0913 - the GET plus its bound, timeout and byte counter
    session: aiohttp.ClientSession,
    url: str,
    *,
    ssl: SslArgument,
    request_timeout: float,
    max_bytes: int,
    progress: _BytesSeen,
) -> tuple[bytes, str, str]:
    """GET the authenticated URL, refusing a body over ``max_bytes`` before it is read.

    The one bounded reader behind both §5.7 reads: ``fetch_file`` bounds the
    body by ``MAX_FETCH_BYTES``, ``sys_info`` by ``MAX_SYS_INFO_BYTES``.

    Returns:
        The body bytes, the reply's ``Content-Type`` (empty when the reply
        carries none) and the charset to decode the body with (the reply's
        declared charset when a codec for it exists, UTF-8 otherwise — see
        :func:`_reply_charset`).

    Raises:
        LoxoneProtocolError: ``reason="oversize-body"`` when the body exceeds
            ``max_bytes`` (a declared length, or the accumulation past a missing
            or lying one).
        LoxoneError: as :func:`_get`, and the §3.6 class of a non-200 status.
    """
    try:
        async with session.get(
            url,
            ssl=ssl,
            timeout=aiohttp.ClientTimeout(total=request_timeout),
            allow_redirects=False,
            raise_for_status=False,  # a caller session may set it; the status table decides (review r2-2)
        ) as response:
            content_type = response.headers.get("Content-Type", "")
            if response.status != _CODE_OK:
                # Only the head of an error body is read — a 64 MiB error page is
                # real (review F3); :data:`_ERROR_BODY_PREFIX` is enough to spot
                # the §3.6 HTML error page, and the rest is never accumulated.
                head = await response.content.read(_ERROR_BODY_PREFIX)
                text = head.decode(_reply_charset(response.charset), errors="replace")
                html_404 = recognise_html_error(text) is not None and response.status == _HTTP_NOT_FOUND
                raise http_error(response.status, html_404=html_404)
            declared = response.content_length
            if declared is not None and declared > max_bytes:
                progress.count = declared
                raise _oversize()
            buf = bytearray()  # read() returns one buffered chunk — accumulate until EOF
            async for chunk in response.content.iter_chunked(_READ_CHUNK):
                buf += chunk
                progress.count = len(buf)
                if len(buf) > max_bytes:  # a missing or lying length is caught as it trickles in
                    raise _oversize()
            body = bytes(buf)
            charset = _reply_charset(response.charset)
            return body, content_type, charset
    except TimeoutError:
        failure: LoxoneError = LoxoneTimeoutError("the Miniserver did not answer the device read in time")
    except aiohttp.ClientSSLError:
        failure = LoxoneConnectionError("the TLS handshake with the Miniserver failed")
    except aiohttp.ClientError:
        failure = LoxoneConnectionError("the Miniserver is unreachable")
    raise failure  # outside the handler: no ``__context__`` carries the URL (review r2-3)


async def fetch_file(  # noqa: PLR0913 - the injected GET surface: target, credentials and the read's bounds
    session: aiohttp.ClientSession,
    target: DialTarget,
    *,
    ssl: SslArgument,
    path: str,
    user: str,
    token: TokenData,
    request_timeout: float = tuning.HTTP_REQUEST_TIMEOUT,
    max_bytes: int = tuning.MAX_FETCH_BYTES,
) -> tuple[bytes, str]:
    """Fetch one finite device file over the HTTP token form (transport §5.7).

    Two GETs on the injected session: the plain ``jdev/sys/getkey`` (a fresh
    key, never reused) and then the file on :func:`file_fetch_url`'s authenticated
    form, hashing the token under that key with the token's persisted algorithm.

    Args:
        session: The caller's ``aiohttp.ClientSession``.
        target: The session's adopted dial target (transport §2.5).
        ssl: The aiohttp ``ssl`` value the caller decided (§1.2).
        path: The device file path, for example ``camimage/{uuid}/{timestamp}``.
            It is never logged (transport §9.1).
        user: The Miniserver user the token was issued for.
        token: The session's current token; its ``hash_alg`` hashes the request.
        request_timeout: Seconds each GET may take.
        max_bytes: The read bound (``MAX_FETCH_BYTES``).

    Returns:
        The body and the reply's ``Content-Type``.

    Raises:
        LoxoneArgumentError: ``path`` cannot ride the token form, refused
            before anything is sent (contract §Errors).
        LoxoneProtocolError: ``reason="oversize-body"`` when the body exceeds
            ``max_bytes``, refused before it is read.
        LoxoneAuthError: the token form was refused (HTTP 401/403 through §3.6).
        LoxoneCommandRejected: the HTTP 200 body is an ``LL`` envelope with a
            non-2xx ``Code`` (carries the code; **LC-L.1-1**).
        LoxoneTimeoutError: a GET did not answer inside ``timeout``.
        LoxoneConnectionError: unreachable, or a failed TLS handshake.
    """
    _checked_path(path)  # refused before sending: not even the getkey leaves (contract §Errors)
    seen = _BytesSeen()
    try:
        key = await _get_key(session, target, ssl=ssl, request_timeout=request_timeout)
        token_hash = crypto.hmac_hex(HashAlg.parse(token.hash_alg), key, token.token)
        url = file_fetch_url(target, path, user=user, token_hash=token_hash)
        body, content_type, _charset = await _bounded_get(
            session, url, ssl=ssl, request_timeout=request_timeout, max_bytes=max_bytes, progress=seen
        )
        refusal = _ll_refusal(body)
        if refusal is not None:
            raise _refused(refusal)  # an HTTP 200 carrying an LL refusal [O LC-L.1-1]
    except LoxoneError as failure:
        _log_failed_read(path, failure, seen.count)  # §9.1's one line, whichever step failed
        raise
    return body, content_type


async def sys_info(  # noqa: PLR0913 - the injected GET surface: target, credentials and the read's bound
    session: aiohttp.ClientSession,
    target: DialTarget,
    *,
    ssl: SslArgument,
    user: str,
    token: TokenData,
    request_timeout: float = tuning.HTTP_REQUEST_TIMEOUT,
    max_bytes: int | None = None,
) -> str:
    """Return the raw ``/jdev/sys/info`` text unchanged, BOM included (§5.7).

    Two GETs like ``fetch_file``: a plain ``jdev/sys/getkey``, then the route
    on :func:`sys_info_url`'s token form — the same carrier as the file family
    (owner decision of 2026-11-20, **LC-L.1-1**). The reply arrives through
    the one bounded reader: a body over ``max_bytes`` is refused before it is
    read, so the size cap of ``controls/system.md`` §1 ("refuse anything
    above 1 MiB before the parser sees it", ``MAX_SYS_INFO_BYTES``) applies
    while the reply streams, not after.

    Args:
        session: The caller's ``aiohttp.ClientSession``.
        target: The session's adopted dial target (transport §2.5).
        ssl: The aiohttp ``ssl`` value the caller decided (§1.2).
        user: The Miniserver user the token was issued for.
        token: The session's current token; its ``hash_alg`` hashes the request.
        request_timeout: Seconds each GET may take.
        max_bytes: The read bound; ``None`` takes ``MAX_SYS_INFO_BYTES``,
            imported on use — importing the transport (layer b) must not
            load the controls registry (layer c) (review F5).

    Raises:
        LoxoneProtocolError: ``reason="oversize-body"`` when the body exceeds
            ``max_bytes``, refused before it is read.
        LoxoneCommandRejected: the HTTP 200 body is an ``LL`` envelope with a
            non-2xx ``Code`` (carries the code; **LC-L.1-1**).
        LoxoneError: as :func:`_sys_info`; every failure writes §9.1's one
        DEBUG line for this read before it is raised.
    """
    seen = _BytesSeen()
    try:
        return await _sys_info(
            session,
            target,
            ssl=ssl,
            user=user,
            token=token,
            request_timeout=request_timeout,
            max_bytes=_default_sys_info_bound() if max_bytes is None else max_bytes,
            progress=seen,
        )
    except LoxoneError as failure:
        _log_failed_read(_SYS_INFO_PATH, failure, seen.count)  # §9.1's one line
        raise


async def _sys_info(  # noqa: PLR0913 - the same GET surface as sys_info, one step deeper
    session: aiohttp.ClientSession,
    target: DialTarget,
    *,
    ssl: SslArgument,
    user: str,
    token: TokenData,
    request_timeout: float,
    max_bytes: int,
    progress: _BytesSeen,
) -> str:
    """Do the two authenticated GETs behind :func:`sys_info`.

    No parsing and no BOM strip: those belong to ``controls/system.md``
    (``parse_sys_info``). The size cap applies here, through the same
    :func:`_bounded_get` the file family uses — the cap value,
    ``MAX_SYS_INFO_BYTES``, is the one ``controls/system.md`` §1 names. The
    decode uses the reply's declared charset — UTF-8 when it declares none or
    names an unknown codec (never ``utf-8-sig``) — so a leading byte-order
    mark survives untouched. An HTTP 200 whose body is an ``LL`` envelope with
    a non-2xx ``Code`` is a refusal, not the text: :func:`_ll_refusal` turns it
    into :func:`_refused`' error before any decode [O **LC-L.1-1**].

    Raises:
        LoxoneCommandRejected: the reply is an ``LL`` refusal envelope.
    """
    key = await _get_key(session, target, ssl=ssl, request_timeout=request_timeout)
    token_hash = crypto.hmac_hex(HashAlg.parse(token.hash_alg), key, token.token)
    url = sys_info_url(target, user=user, token_hash=token_hash)
    body, _content_type, charset = await _bounded_get(
        session, url, ssl=ssl, request_timeout=request_timeout, max_bytes=max_bytes, progress=progress
    )
    refusal = _ll_refusal(body)
    if refusal is not None:
        raise _refused(refusal)  # an HTTP 200 carrying an LL refusal [O LC-L.1-1]
    return body.decode(charset, errors="replace")
