"""Bounded HTTP response reads shared by bootstrap and device metadata.

Every successful response is checked against its declared length and then
accumulated piece by piece, so an oversized body is refused before the parser
sees it. Non-200 responses contribute only a bounded head for HTML recognition
(transport §3.6 and §5.7) [P].
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from aioloxone.errors import ErrorReason, LoxoneProtocolError

if TYPE_CHECKING:
    from collections.abc import Callable

    import aiohttp

_CODE_OK: Final[int] = 200
_READ_CHUNK: Final[int] = 64 * 1024
_ERROR_BODY_PREFIX: Final[int] = 64 * 1024
_DEFAULT_CHARSET: Final[str] = "utf-8"


async def _read_bounded(
    response: aiohttp.ClientResponse,
    max_bytes: int,
    *,
    progress: Callable[[int], None] | None = None,
) -> bytes:
    """Read one response within ``max_bytes``, or only the head of an error."""
    if response.status != _CODE_OK:
        return await response.content.read(_ERROR_BODY_PREFIX)
    declared = response.content_length
    if declared is not None and declared > max_bytes:
        if progress is not None:
            progress(declared)
        raise _oversize()
    body = bytearray()
    async for chunk in response.content.iter_chunked(_READ_CHUNK):
        observed = len(body) + len(chunk)
        if progress is not None:
            progress(observed)
        if observed > max_bytes:
            raise _oversize()
        body += chunk
    return bytes(body)


def _decode_text(response: aiohttp.ClientResponse, body: bytes) -> str:
    """Decode a bounded body with aiohttp's charset fallback."""
    charset = response.charset or _DEFAULT_CHARSET
    try:
        return body.decode(charset, errors="replace")
    except LookupError:
        return body.decode(_DEFAULT_CHARSET, errors="replace")


def _oversize() -> LoxoneProtocolError:
    """Refuse a body over the read bound before appending the excess chunk."""
    return LoxoneProtocolError("the HTTP reply is larger than the read limit", reason=ErrorReason.OVERSIZE_BODY)
