"""The transport §5.7 device reads: ``fetch_file`` bounds and ``sys_info`` passthrough.

The integration cases drive :mod:`aioloxone.transport.reads` against a real local
``aiohttp`` app on loopback (no mock): the bound is checked against the reply's
declared length and against a bounded streaming read for a missing or lying one,
both refused **before** the body reaches the caller, and the authenticated URL —
whose query carries the ``autht`` credential — never reaches a log line.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import logging
import socket
import subprocess
import sys
import time
import traceback
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest
from aiohttp import web

from aioloxone.contract import TokenData
from aioloxone.controls.system import MAX_SYS_INFO_BYTES
from aioloxone.errors import (
    LoxoneArgumentError,
    LoxoneAuthError,
    LoxoneCommandRejected,
    LoxoneConnectionError,
    LoxoneError,
    LoxoneInvalidCredentialsError,
    LoxoneProtocolError,
    LoxoneTimeoutError,
    LoxoneUnsupportedError,
)
from aioloxone.transport import body, reads, tuning
from aioloxone.transport.cloud import DialTarget

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    import aiohttp

_KEY = "aa" * 20
_TOKEN = "head.body.tail"  # noqa: S105 - a synthetic token shape the URL tests hunt for
#: A body large enough to arrive from the kernel in many pieces (review finding 1).
_PICTURE = b"j" * 300_000


def _token() -> TokenData:
    return TokenData(token=_TOKEN, valid_until=0, hash_alg="SHA256")


def test_the_user_name_rides_the_credential_encoder() -> None:
    """The query encodes the user with auth §3.5's one switch-point, not a form encoder (F#8)."""
    dial = DialTarget(scheme="http", host="127.0.0.1", port=1900)
    url = reads.file_fetch_url(dial, "camimage/x", user="Vision Air 1", token_hash="0f1e")
    assert "autht=0f1e&user=Vision%20Air%201" in url  # a space is %20, never a form-encoded +
    assert "+" not in url


def _ll_reply(value: Any) -> str:
    """The common ``Code``-string LL envelope the fake answers ``getkey`` with (protocol §6.1)."""
    return json.dumps({"LL": {"control": "dev/sys/getkey", "Code": "200", "value": value}})


def _reply(**kwargs: Any) -> Any:
    """Return an async handler answering with these ``web.Response`` kwargs (aiohttp deprecates bare functions)."""

    async def _handler(_request: web.Request) -> web.Response:
        return web.Response(**kwargs)

    return _handler


def _getkey_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/jdev/sys/getkey", _reply(text=_ll_reply(_KEY)))
    return app


def _file_app(handler: Callable[[web.Request], Any]) -> web.Application:
    app = _getkey_app()
    app.router.add_get("/camimage/{rest:.*}", handler)
    return app


def _sys_info_app(handler: Callable[[web.Request], Any]) -> web.Application:
    app = _getkey_app()
    app.router.add_get("/jdev/sys/info", handler)
    return app


@pytest.fixture
def dead_target() -> DialTarget:
    """A loopback port just released: nothing listens there, the classic refusal case."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return DialTarget(scheme="http", host="127.0.0.1", port=port)


@pytest.mark.parametrize("limit", [5, 6])
async def test_stream_checks_before_buffering(limit: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """[P] Count the crossing chunk for diagnostics but never retain it (§5.7)."""

    async def chunks(size: int) -> AsyncIterator[bytes]:
        assert size >= 4
        yield b"abcd"
        yield b"ef"

    response = cast(
        "aiohttp.ClientResponse",
        SimpleNamespace(status=200, content_length=None, content=SimpleNamespace(iter_chunked=chunks)),
    )
    retained = bytearray()
    monkeypatch.setattr(body, "bytearray", lambda: retained, raising=False)
    observed: list[int] = []
    read = body._read_bounded(response, limit, progress=observed.append)  # noqa: SLF001 - shared reader boundary
    if limit == 5:
        with pytest.raises(LoxoneProtocolError) as caught:
            await read
        assert caught.value.reason == "oversize-body"
        assert retained == b"abcd"
    else:
        assert await read == b"abcdef"
    assert observed == [4, 6]


async def test_declared_oversize_is_refused_before_the_body_is_read(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A ``Content-Length`` over the bound is refused without reading the body (transport §5.7)."""

    async def _file(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse()
        response.headers["Content-Length"] = "100000"  # a huge declared length, nothing written
        await response.prepare(request)
        return response

    target: DialTarget = await serve(_file_app(_file))
    with pytest.raises(LoxoneProtocolError) as refused:
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="loxone", token=_token(), max_bytes=10)
    assert refused.value.reason == "oversize-body"


async def test_declared_length_within_the_bound_is_read(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A declared length at the bound is read whole (the bound is ``>`` not ``>=``)."""

    async def _file(_request: web.Request) -> web.Response:
        return web.Response(body=b"0123456789", content_type="image/jpeg")

    target: DialTarget = await serve(_file_app(_file))
    body, content_type = await reads.fetch_file(
        http, target, ssl=False, path="camimage/x", user="loxone", token=_token(), max_bytes=10
    )
    assert (body, content_type) == (b"0123456789", "image/jpeg")


async def test_a_lying_or_missing_length_is_caught_by_the_bounded_read(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """No declared length: one bounded streaming read catches a body over the bound (§5.7)."""

    async def _file(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse()  # chunked: no Content-Length
        await response.prepare(request)
        await response.write(b"x" * 100)  # a "small" reply that turns out to run on
        await response.write_eof()
        return response

    target: DialTarget = await serve(_file_app(_file))
    with pytest.raises(LoxoneProtocolError) as refused:
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="loxone", token=_token(), max_bytes=10)
    assert refused.value.reason == "oversize-body"


async def test_the_authenticated_url_and_the_raw_path_are_never_logged(
    http: aiohttp.ClientSession,
    serve: Callable[[web.Application], Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The token form's URL (credential in the query) and the file path reach no log record (§9.1)."""
    caplog.set_level(logging.DEBUG)

    async def _file(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse()
        await response.prepare(request)
        await response.write(b"y" * 100)
        await response.write_eof()
        return response

    target: DialTarget = await serve(_file_app(_file))
    with pytest.raises(LoxoneProtocolError):
        await reads.fetch_file(
            http, target, ssl=False, path="camimage/some-uuid-123/456", user="loxone", token=_token(), max_bytes=10
        )
    # The library's own records: §9.1 constrains what aioloxone logs. (The loopback
    # test server's aiohttp.access lines echo its request line; that is not the library.)
    library_text = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("aioloxone"))
    assert "autht" not in library_text
    assert "some-uuid-123" not in library_text
    assert str(target.port) not in library_text
    # The refusal is logged once, as the route word and the byte count (transport §9.1).
    assert "camimage" in library_text


async def test_a_refused_token_form_maps_through_the_http_error_table(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A non-200 file answer is the transport §3.6 class carrying the code."""

    async def _file(_request: web.Request) -> web.Response:
        return web.Response(status=403)

    target: DialTarget = await serve(_file_app(_file))
    with pytest.raises(LoxoneAuthError) as refused:  # http_error(403) is LoxoneAuthError (§3.6)
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="loxone", token=_token())
    assert refused.value.code == 403


async def test_an_unknown_file_route_is_the_html_404(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """The HTML error page of an unknown route is the §3.6 route-unknown refusal."""
    app = _getkey_app()

    async def _html(_request: web.Request) -> web.Response:
        return web.Response(
            status=404,
            text="<html><errorcode>404</errorcode></html>",
            content_type="text/html",
        )

    app.router.add_get("/data/LoxAPP3.json", _html)
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneUnsupportedError) as refused:
        await reads.fetch_file(http, target, ssl=False, path="data/LoxAPP3.json", user="loxone", token=_token())
    assert refused.value.reason == "route-unknown"


async def test_an_unparsable_getkey_answer_refuses(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A getkey answer with no key carries the unusable-challenge refusal (auth §3.1a)."""
    app = web.Application()
    app.router.add_get("/jdev/sys/getkey", _reply(text=_ll_reply("")))
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneProtocolError) as refused:
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="loxone", token=_token())
    assert refused.value.reason == "salt-unusable"


async def test_a_getkey_timeout_raises_the_connection_timeout(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A getkey that never answers inside the request budget is a LoxoneTimeoutError."""
    app = web.Application()

    async def _slow(_request: web.Request) -> web.Response:
        await asyncio.sleep(1)
        return web.Response(text="never")

    app.router.add_get("/jdev/sys/getkey", _slow)
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneTimeoutError):
        await reads.fetch_file(
            http, target, ssl=False, path="camimage/x", user="loxone", token=_token(), request_timeout=0.05
        )


async def test_sys_info_returns_the_raw_text_bom_included(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """``sys_info`` decodes UTF-8 without stripping the BOM: the text passes through unchanged (§5.7)."""
    payload = '\ufeff<?xml version="1.0"?><MiniserverInfo/>'.encode()
    seen: dict[str, str] = {}

    async def _info(request: web.Request) -> web.Response:
        seen.update(request.query)
        return web.Response(body=payload)

    target: DialTarget = await serve(_sys_info_app(_info))
    text = await reads.sys_info(http, target, ssl=False, user="u", token=_token())
    assert text == '\ufeff<?xml version="1.0"?><MiniserverInfo/>'
    assert seen.get("user") == "u"
    assert len(seen.get("autht", "")) == 64  # the token form reaches the route (owner decision, LC-L.1-1)'


#: The exact 66-byte token-form ``/jdev/sys/info`` answer observed live
#: 2026-11-25 on the owner's Gen 1 (firmware 17.3.11.10): HTTP 200 carrying an
#: ``LL`` refusal, not the XML text (**LC-L.1-1**).
_REFUSAL_BODY = '{"LL": {"control": "dev/sys/info", "value": "", "Code": "403"}}'


async def test_the_observed_sys_info_refusal_in_an_http_200_is_a_rejected_command(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any], caplog: pytest.LogCaptureFixture
) -> None:
    """The LC-L.1-1 capture is a refusal, not text: ``LoxoneCommandRejected`` with the code.

    Contract §Errors, the ``LoxoneCommandRejected`` row ("non-success LL
    ``Code`` (carries ``code``)"), never an auth class: a reauth would heal
    nothing on a device whose token rights simply refuse the route. The §9.1
    DEBUG line names the refusal word; the message carries the control echo
    and no credential.
    """
    caplog.set_level(logging.DEBUG)

    async def _info(_request: web.Request) -> web.Response:
        return web.Response(text=_REFUSAL_BODY)

    target: DialTarget = await serve(_sys_info_app(_info))
    with pytest.raises(LoxoneCommandRejected) as refused:
        await reads.sys_info(http, target, ssl=False, user="u", token=_token())
    assert refused.value.code == 403
    assert refused.value.reason == "ll-refusal"
    assert "dev/sys/info" in str(refused.value)
    assert _TOKEN not in str(refused.value)
    lines = [r.getMessage() for r in caplog.records if r.name.startswith("aioloxone")]
    assert len(lines) == 1
    assert "route jdev" in lines[0]  # §9.1's route word for jdev/sys/info
    assert "ll-refusal" in lines[0]


async def test_a_failed_read_repeats_neither_the_file_name_nor_the_echo(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any], caplog: pytest.LogCaptureFixture
) -> None:
    """§9.1, contract §Errors: a file name and a device's echo are external text, so neither is printed."""
    caplog.set_level(logging.DEBUG, logger="aioloxone")

    async def _file(_request: web.Request) -> web.Response:
        return web.Response(text='{"LL": {"control": "jan-peeters.jpg?autht=HASH", "value": "", "Code": "403"}}')

    app = _getkey_app()
    app.router.add_get("/jan-peeters.jpg", _file)
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneCommandRejected) as refused:
        await reads.fetch_file(http, target, ssl=False, path="jan-peeters.jpg", user="u", token=_token())
    assert str(refused.value) == "the Miniserver refused the device read with Code 403 code=403 reason=ll-refusal"
    assert "peeters" not in caplog.text
    assert "device read failed (route other): ll-refusal" in caplog.text


async def test_an_ll_refusal_in_a_file_answer_is_a_rejected_command(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """``fetch_file`` recognises the same body the same way: no refused bytes reach the caller."""

    async def _file(_request: web.Request) -> web.Response:
        return web.Response(text=_REFUSAL_BODY)

    target: DialTarget = await serve(_file_app(_file))
    with pytest.raises(LoxoneCommandRejected) as refused:
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    assert refused.value.code == 403


@pytest.mark.parametrize(
    "body",
    [
        _REFUSAL_BODY,  # the ``Code``-string dialect (§6.1)
        '{"LL": {"control": "dev/sys/info", "value": "", "code": 403}}',  # the lower-case integer dialect (§6.2)
    ],
)
async def test_the_refusal_recognition_uses_the_one_ll_parser_over_every_dialect(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any], body: str
) -> None:
    """Every spelling the §6 parser accepts refuses alike — this layer adds no second parser."""

    async def _info(_request: web.Request) -> web.Response:
        return web.Response(text=body)

    target: DialTarget = await serve(_sys_info_app(_info))
    with pytest.raises(LoxoneCommandRejected) as refused:
        await reads.sys_info(http, target, ssl=False, user="u", token=_token())
    assert refused.value.code == 403


async def test_an_ll_envelope_with_code_200_is_still_returned_as_the_raw_text(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A ``Code 200`` envelope inside an HTTP 200 is reply data: §5.7 hands out the raw text."""
    envelope = '{"LL": {"control": "dev/sys/info", "value": "", "Code": "200"}}'

    async def _info(_request: web.Request) -> web.Response:
        return web.Response(text=envelope)

    target: DialTarget = await serve(_sys_info_app(_info))
    assert await reads.sys_info(http, target, ssl=False, user="u", token=_token()) == envelope


async def test_an_envelope_without_a_code_is_reply_data_not_a_refusal(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """The parser's synthetic code ``0`` of a code-less envelope (§6.7) names no refusal: the text stands."""
    body = '{"LL": {"control": "dev/sys/info", "value": ""}}'

    async def _info(_request: web.Request) -> web.Response:
        return web.Response(text=body)

    target: DialTarget = await serve(_sys_info_app(_info))
    assert await reads.sys_info(http, target, ssl=False, user="u", token=_token()) == body


async def test_a_body_that_opens_like_json_but_is_no_envelope_passes_through(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A file body that merely starts with ``{`` and will not parse is data, not a refusal to hunt in."""

    async def _file(_request: web.Request) -> web.Response:
        return web.Response(body=b"{ not json")

    target: DialTarget = await serve(_file_app(_file))
    body, _content_type = await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    assert body == b"{ not json"


async def test_an_unknown_declared_charset_falls_back_to_utf8(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A reply naming a codec this machine does not know decodes as UTF-8, never a bare
    ``LookupError``: every read failure stays a ``LoxoneError`` (contract §Errors). Main's
    ``response.text()`` did the same: aiohttp's ``get_encoding`` drops an unknown name."""

    async def _info(_request: web.Request) -> web.Response:
        return web.Response(
            body='\ufeff<?xml version="1.0"?><MiniserverInfo/>'.encode(),
            headers={"Content-Type": "text/xml; charset=bogus-xyz"},
        )

    target: DialTarget = await serve(_sys_info_app(_info))
    text = await reads.sys_info(http, target, ssl=False, user="u", token=_token())
    assert text == '\ufeff<?xml version="1.0"?><MiniserverInfo/>'


async def test_a_declared_charset_decodes_the_reply(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A reply that declares a charset this machine knows is decoded with it (§5.7)."""

    async def _info(_request: web.Request) -> web.Response:
        return web.Response(
            body="Miniserver caf\xe9".encode("latin-1"),
            headers={"Content-Type": "text/xml; charset=iso-8859-1"},
        )

    target: DialTarget = await serve(_sys_info_app(_info))
    assert await reads.sys_info(http, target, ssl=False, user="u", token=_token()) == "Miniserver caf\xe9"


@pytest.mark.parametrize("declared", [True, False], ids=["with-length", "without-length"])
async def test_an_oversize_sys_info_is_refused_before_the_body_is_read(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any], *, declared: bool
) -> None:
    """``sys_info`` applies its bound while reading: a declared length over it is refused
    outright and a missing one is caught as the body trickles in — **before EOF**, which
    this stream never sends: the refusal arrives far inside ``request_timeout``
    (transport §5.7, the same bounded read as ``fetch_file``)."""

    async def _info(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse()
        if declared:
            response.headers["Content-Length"] = "100000"  # a huge declared length, nothing written
            await response.prepare(request)
        else:
            response.enable_chunked_encoding()  # no length at all: the bounded read catches it
            await response.prepare(request)
            with contextlib.suppress(ConnectionError):  # the refusal drops the connection
                while True:  # never EOF: a reader that waits for it waits out the timeout
                    await response.write(b"x" * 100)
                    await asyncio.sleep(0.002)
        return response

    target: DialTarget = await serve(_sys_info_app(_info))
    started = time.monotonic()
    with pytest.raises(LoxoneProtocolError) as refused:
        await reads.sys_info(http, target, ssl=False, user="u", token=_token(), max_bytes=250, request_timeout=5.0)
    assert refused.value.reason == "oversize-body"
    assert time.monotonic() - started < 1.0  # refused while reading, not at EOF or at the timeout


async def test_sys_info_default_bound_is_the_diagnostics_cap(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """Without an explicit bound the read carries ``MAX_SYS_INFO_BYTES``: a body over the
    diagnostics cap is refused, one exactly at it arrives (controls/system.md's limit)."""

    async def _big(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse()
        response.headers["Content-Length"] = str(MAX_SYS_INFO_BYTES + 1)  # lying length, nothing written
        await response.prepare(request)
        return response

    target: DialTarget = await serve(_sys_info_app(_big))
    with pytest.raises(LoxoneProtocolError) as refused:
        await reads.sys_info(http, target, ssl=False, user="u", token=_token())
    assert refused.value.reason == "oversize-body"

    async def _at_bound(_request: web.Request) -> web.Response:
        return web.Response(body=b"x" * MAX_SYS_INFO_BYTES)  # the bound is `>`, not `>=`

    target = await serve(_sys_info_app(_at_bound))
    text = await reads.sys_info(http, target, ssl=False, user="u", token=_token())
    assert len(text) == MAX_SYS_INFO_BYTES


@pytest.mark.parametrize("declared", [True, False], ids=["with-length", "without-length"])
async def test_a_multi_chunk_body_arrives_whole(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any], *, declared: bool
) -> None:
    """A file that arrives in 1 000-byte pieces comes back complete — the read accumulates to EOF (§5.7)."""

    async def _file(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse()
        if declared:
            response.headers["Content-Length"] = str(len(_PICTURE))
        else:
            response.enable_chunked_encoding()  # no length at all: the read must still reach EOF
        await response.prepare(request)
        for start in range(0, len(_PICTURE), 1000):  # a real JPEG trickles over TCP in pieces
            await response.write(_PICTURE[start : start + 1000])
            await asyncio.sleep(0.002)
        await response.write_eof()
        return response

    target: DialTarget = await serve(_file_app(_file))
    body, _ = await reads.fetch_file(
        http, target, ssl=False, path="camimage/x", user="u", token=_token(), max_bytes=len(_PICTURE)
    )
    assert len(body) == len(_PICTURE)


async def test_a_chunked_oversize_body_trickling_in_is_refused(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """No declared length, small pieces past the bound and no EOF in sight: the bounded
    accumulation refuses while the body trickles in, far inside the request timeout
    — a reader that checked only after the full read would wait the 5 s out (§5.7)."""

    async def _file(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse()  # chunked: no Content-Length
        await response.prepare(request)
        with contextlib.suppress(ConnectionError):  # the refusal drops the connection
            while True:  # a "small" reply that turns out to run on, one drip at a time
                await response.write(b"x" * 100)
                await asyncio.sleep(0.002)
        return response

    target: DialTarget = await serve(_file_app(_file))
    started = time.monotonic()
    with pytest.raises(LoxoneProtocolError) as refused:
        await reads.fetch_file(
            http,
            target,
            ssl=False,
            path="camimage/x",
            user="u",
            token=_token(),
            max_bytes=250,
            request_timeout=5.0,
        )
    assert refused.value.reason == "oversize-body"
    assert time.monotonic() - started < 1.0  # the check runs inside the read loop, not after it


async def test_a_refused_file_read_writes_one_debug_line(
    http: aiohttp.ClientSession,
    serve: Callable[[web.Application], Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """§9.1's one line per failed §5.7 read covers a refused token form, at DEBUG (review 4)."""
    caplog.set_level(logging.DEBUG)
    app = _file_app(_reply(status=401))
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneInvalidCredentialsError):
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    lines = [r for r in caplog.records if r.name.startswith("aioloxone")]
    assert len(lines) == 1
    assert lines[0].levelno == logging.DEBUG  # the error is raised; WARNING is for callback failures (§9.1)
    assert "route camimage" in lines[0].getMessage()
    assert "http-401" in lines[0].getMessage()


async def test_a_timed_out_read_writes_one_debug_line(
    http: aiohttp.ClientSession,
    serve: Callable[[web.Application], Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A timeout is a failed read too: one DEBUG line, route word and reason (§9.1)."""
    caplog.set_level(logging.DEBUG)
    app = web.Application()

    async def _slow(_request: web.Request) -> web.Response:
        await asyncio.sleep(1)
        return web.Response(text="never")

    app.router.add_get("/jdev/sys/getkey", _slow)
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneTimeoutError):
        await reads.fetch_file(
            http, target, ssl=False, path="camimage/x", user="u", token=_token(), request_timeout=0.05
        )
    lines = [r.getMessage() for r in caplog.records if r.name.startswith("aioloxone")]
    assert len(lines) == 1
    assert "route camimage" in lines[0]
    assert "timeout" in lines[0]


async def test_an_oversize_refusal_names_the_byte_count_in_its_line(
    http: aiohttp.ClientSession,
    serve: Callable[[web.Application], Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """§9.1 names the byte count in the line; it stays in the oversize refusal's one line."""
    caplog.set_level(logging.DEBUG)

    async def _file(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse()
        await response.prepare(request)
        await response.write(b"y" * 100)
        await response.write_eof()
        return response

    target: DialTarget = await serve(_file_app(_file))
    with pytest.raises(LoxoneProtocolError):
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token(), max_bytes=10)
    lines = [r.getMessage() for r in caplog.records if r.name.startswith("aioloxone")]
    assert len(lines) == 1
    assert "route camimage" in lines[0]
    assert "oversize-body" in lines[0]
    assert "100 bytes" in lines[0]


async def test_a_failed_sys_info_writes_one_debug_line(
    http: aiohttp.ClientSession,
    serve: Callable[[web.Application], Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The other §5.7 read gets its own one line: every sys_info failure is logged once (§9.1)."""
    caplog.set_level(logging.DEBUG)
    target: DialTarget = await serve(_sys_info_app(_reply(status=401)))
    with pytest.raises(LoxoneInvalidCredentialsError):
        await reads.sys_info(http, target, ssl=False, user="u", token=_token())
    lines = [r.getMessage() for r in caplog.records if r.name.startswith("aioloxone")]
    assert len(lines) == 1
    assert "route jdev" in lines[0]
    assert "http-401" in lines[0]


async def test_a_successful_read_logs_nothing(
    http: aiohttp.ClientSession,
    serve: Callable[[web.Application], Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Success is silent: a fetch that works writes no aioloxone record at all (§9.1 log points)."""
    caplog.set_level(logging.DEBUG)
    target: DialTarget = await serve(_file_app(_reply(body=b"ok", content_type="image/jpeg")))
    body, _ = await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    assert body == b"ok"
    assert [r for r in caplog.records if r.name.startswith("aioloxone")] == []


@pytest.mark.parametrize(
    "path",
    [
        "camimage?x=1",  # would splice into the token query (review finding 7)
        "camimage#frag",  # would push autht into the fragment
        "camimage/../../etc/passwd",  # a traversal segment
        "http://evil.invalid/x",  # a scheme repoints at another host
        "//evil.invalid/x",  # a leading // does the same
        "camimage/\x01x",  # a control character is never part of a device path
        "camimage/%2e%2e/%2e%2e/x",  # an escaped traversal the segment check would not see (review r2-4)
    ],
)
async def test_a_path_that_cannot_ride_the_url_is_refused_before_anything_is_sent(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any], path: str
) -> None:
    """Contract §Errors, `LoxoneArgumentError` row: refused **before sending**, never reaches the wire."""
    hits: list[str] = []

    async def _seen(request: web.Request) -> web.Response:
        hits.append(request.path)
        return web.Response(text="never")

    app = _getkey_app()
    app.router.add_get("/{rest:.*}", _seen)
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneArgumentError) as refused:  # also a ValueError, per the contract row
        await reads.fetch_file(http, target, ssl=False, path=path, user="u", token=_token())
    assert refused.value.reason == "argument_out_of_range"
    assert isinstance(refused.value, ValueError)
    assert hits == []  # not even the getkey was sent


async def test_sys_info_maps_a_refusal_through_the_error_table(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A refused ``/jdev/sys/info`` is the transport §3.6 class, not a raw status."""
    target: DialTarget = await serve(_sys_info_app(_reply(status=401)))
    with pytest.raises(LoxoneInvalidCredentialsError) as refused:  # http_error(401): the password-rejected class
        await reads.sys_info(http, target, ssl=False, user="u", token=_token())
    assert refused.value.code == 401


async def test_a_non_200_body_is_read_only_as_a_bounded_prefix(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A 500 whose body streams on and on (a 64 MiB error page is real) is refused from
    the head of the body alone: the error path never waits for, or accumulates, the
    whole error body, so it answers with the §3.6 class of the status, not a timeout."""

    async def _boom(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse(status=500)
        response.enable_chunked_encoding()  # no length: the body runs on past any bound
        await response.prepare(request)
        with contextlib.suppress(ConnectionError):  # the refusal drops the connection
            while True:  # never EOF: a reader of the whole body waits out the timeout
                await response.write(b"e" * (64 * 1024))
        return response

    target: DialTarget = await serve(_sys_info_app(_boom))
    started = time.monotonic()
    with pytest.raises(LoxoneConnectionError) as refused:
        await reads.sys_info(http, target, ssl=False, user="u", token=_token(), request_timeout=5.0)
    assert refused.value.code == 500  # the status-table class, not a LoxoneTimeoutError
    assert time.monotonic() - started < 1.0  # the head was read, the stream was not


def test_importing_the_transport_loads_no_controls_registry() -> None:
    """Layering: the transport (layer b) must not pull the controls registry
    (layer c) in just by being imported. ``MAX_SYS_INFO_BYTES`` is read lazily;
    this counts ``aioloxone.controls`` modules in a fresh interpreter, where the
    test process's own imports cannot hide the answer (review F5)."""
    code = (
        "import sys; import aioloxone.transport.session;"
        "print(sum(1 for m in sys.modules if m.startswith('aioloxone.controls')))"
    )
    built = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
    )
    assert built.stdout.strip() == "0"


# ------------------------------------------------------------- the getkey answer shapes


async def test_a_getkey_answer_that_is_not_hex_refuses(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A key outside the hex domain is the unusable-challenge refusal, never a raw `ValueError`.

    auth.md §6.4's word: "a failed or unusable salt reply fails its own entry
    only (reasons `salt-rejected`, `salt-unusable`)" - the contract wraps
    transport exceptions at the boundary, and a `ValueError` from `fromhex`
    is a programming-visible escape (review finding 8).
    """
    app = web.Application()
    app.router.add_get("/jdev/sys/getkey", _reply(text=_ll_reply("not-a-hex-key!")))
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneProtocolError) as refused:
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    assert refused.value.reason == "salt-unusable"


async def test_a_dict_shaped_getkey_answer_carries_the_key(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A ``getkey`` answer carrying ``{"key": …}`` is the other unpinned shape (LC-F.7-3)."""
    app = web.Application()
    app.router.add_get("/jdev/sys/getkey", _reply(text=_ll_reply({"key": _KEY})))
    app.router.add_get("/camimage/{rest:.*}", _reply(body=b"still", content_type="image/jpeg"))
    target: DialTarget = await serve(app)
    body, content_type = await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    assert (body, content_type) == (b"still", "image/jpeg")


async def test_a_bare_json_getkey_answer_is_no_ll_envelope(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A JSON answer that is no LL envelope refuses with ``ll-unparsable`` (protocol §6.7)."""
    app = web.Application()
    app.router.add_get("/jdev/sys/getkey", _reply(text=json.dumps({"nope": 1})))
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneProtocolError) as refused:
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    assert refused.value.reason == "ll-unparsable"


async def test_an_html_page_at_the_getkey_route_is_the_route_unknown(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """An HTML error page inside a 200 answer is §3.6's route-unknown refusal."""
    app = web.Application()
    app.router.add_get("/jdev/sys/getkey", _reply(text="<html><errorcode>404</errorcode></html>"))
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneUnsupportedError) as refused:
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    assert refused.value.reason == "route-unknown"


async def test_a_refused_getkey_ll_code_maps_through_the_error_table(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A ``Code`` other than 200 on the getkey answer is its §3.6 class."""
    app = web.Application()
    refused_body = json.dumps({"LL": {"control": "dev/sys/getkey", "Code": "401", "value": ""}})
    app.router.add_get("/jdev/sys/getkey", _reply(text=refused_body))
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneInvalidCredentialsError):
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())


async def test_a_getkey_metadata_body_over_the_limit_is_refused(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """[P] The preliminary one-time-key GET is bounded too."""
    monkeypatch.setattr(tuning, "MAX_FETCH_BYTES", 16)
    app = web.Application()
    app.router.add_get("/jdev/sys/getkey", _reply(text=_ll_reply(_KEY + "x" * 100)))
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneProtocolError) as refused:
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    assert refused.value.reason == "oversize-body"


async def test_a_refused_getkey_http_status_maps_through_the_error_table(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A bare non-200 status on the getkey GET is its §3.6 class (403: the refused token)."""
    app = web.Application()
    app.router.add_get("/jdev/sys/getkey", _reply(status=403))
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneAuthError) as refused:
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    assert refused.value.code == 403


# ------------------------------------------------------------- the transport failures


# ------------------------------------------------------------- redirects and traceback hygiene


async def test_a_redirect_is_refused_and_not_followed(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """§2.5's adopted base is not left by following a redirect: a 3xx is the §3.6 error, once (review 3)."""
    followed: list[str] = []

    async def _bounce(request: web.Request) -> web.Response:
        return web.Response(status=302, headers={"Location": "/elsewhere"})

    async def _elsewhere(request: web.Request) -> web.Response:
        followed.append(request.path)
        return web.Response(body=b"elsewhere")

    app = _getkey_app()
    app.router.add_get("/camimage/{rest:.*}", _bounce)
    app.router.add_get("/elsewhere", _elsewhere)
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneConnectionError) as refused:  # http_error: an unlisted status is a connection error
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user="u", token=_token())
    assert refused.value.code == 302
    assert followed == []


#: A user name for the traceback-hygiene tests, named so no test source line spells it out.
_CAM_USER = "cam" + "user"


async def test_no_traceback_carries_the_credential(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A looping redirect must not reach the caller's log: no `autht` and no user in any traceback line.

    The token form puts the credential in the query, so a followed loop
    surfaces it through the cause chain (`TooManyRedirects` names the URL);
    §9.1's rule reaches tracebacks too, not only log records (review 3). The
    user rides a name so the test's own source line — frames show source text,
    where only the caller ever puts a value — stays clean as well.
    """

    async def _loop(request: web.Request) -> web.Response:
        return web.Response(status=302, headers={"Location": f"{request.path}"})

    app = _getkey_app()
    app.router.add_get("/camimage/{rest:.*}", _loop)
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneError) as refused:
        await reads.fetch_file(http, target, ssl=False, path="camimage/x", user=_CAM_USER, token=_token())
    text = "".join(traceback.format_exception(refused.value))
    assert "autht" not in text
    assert _CAM_USER not in text


async def test_a_file_request_to_a_tls_target_that_speaks_plain_refuses(
    http: aiohttp.ClientSession,
    serve: Callable[[web.Application], Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The file GET's failed TLS handshake is a connection refusal (§3.6), never a raw SSL error."""

    async def _key(*_args: Any, **_kw: Any) -> str:
        return _KEY

    monkeypatch.setattr(reads, "_get_key", _key)  # the TLS leg under test is the file's, not getkey's
    target: DialTarget = await serve(_file_app(_reply(body=b"x", content_type="image/jpeg")))
    tls = dataclasses.replace(target, scheme="https")
    with pytest.raises(LoxoneConnectionError, match="TLS handshake"):
        await reads.fetch_file(http, tls, ssl=True, path="camimage/x", user="u", token=_token())


async def test_a_file_request_to_an_unreachable_port_refuses(
    http: aiohttp.ClientSession,
    dead_target: DialTarget,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The file GET against nothing listening is the §3.6 connection refusal."""

    async def _key(*_args: Any, **_kw: Any) -> str:
        return _KEY

    monkeypatch.setattr(reads, "_get_key", _key)
    with pytest.raises(LoxoneConnectionError, match="unreachable"):
        await reads.fetch_file(http, dead_target, ssl=False, path="camimage/x", user="u", token=_token())


async def test_a_slow_file_request_times_out(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A file route that never answers inside the request budget is a LoxoneTimeoutError."""
    app = _getkey_app()

    async def _slow(_request: web.Request) -> web.Response:
        await asyncio.sleep(1)
        return web.Response(body=b"never")

    app.router.add_get("/camimage/{rest:.*}", _slow)
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneTimeoutError):
        await reads.fetch_file(
            http, target, ssl=False, path="camimage/x", user="u", token=_token(), request_timeout=0.05
        )


async def test_a_getkey_request_to_a_tls_target_that_speaks_plain_refuses(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """The getkey GET's failed TLS handshake is the §3.6 connection refusal."""
    target: DialTarget = await serve(_getkey_app())
    tls = dataclasses.replace(target, scheme="https")
    with pytest.raises(LoxoneConnectionError, match="TLS handshake"):
        await reads.fetch_file(http, tls, ssl=True, path="camimage/x", user="u", token=_token())


async def test_a_getkey_request_to_an_unreachable_port_refuses(
    http: aiohttp.ClientSession, dead_target: DialTarget
) -> None:
    """The getkey GET against nothing listening is the §3.6 connection refusal."""
    with pytest.raises(LoxoneConnectionError, match="unreachable"):
        await reads.fetch_file(http, dead_target, ssl=False, path="camimage/x", user="u", token=_token())


async def test_sys_info_to_a_tls_target_that_speaks_plain_refuses(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """A ``sys_info`` whose TLS handshake fails is a connection refusal, not a raw SSL error."""
    target: DialTarget = await serve(_sys_info_app(_reply(text="x")))
    tls = dataclasses.replace(target, scheme="https")
    with pytest.raises(LoxoneConnectionError, match="TLS handshake"):
        await reads.sys_info(http, tls, ssl=True, user="u", token=_token())


async def test_sys_info_to_an_unreachable_port_refuses(http: aiohttp.ClientSession, dead_target: DialTarget) -> None:
    """A ``sys_info`` against nothing listening is the §3.6 connection refusal."""
    with pytest.raises(LoxoneConnectionError, match="unreachable"):
        await reads.sys_info(http, dead_target, ssl=False, user="u", token=_token())


async def test_a_slow_sys_info_times_out(http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]) -> None:
    """A ``/jdev/sys/info`` that never answers inside the request budget is a LoxoneTimeoutError."""

    async def _slow(_request: web.Request) -> web.Response:
        await asyncio.sleep(1)
        return web.Response(text="never")

    target: DialTarget = await serve(_sys_info_app(_slow))
    with pytest.raises(LoxoneTimeoutError):
        await reads.sys_info(http, target, ssl=False, user="u", token=_token(), request_timeout=0.05)


async def test_a_raising_caller_session_keeps_the_status_table_and_the_credential_out(
    serve: Callable[[web.Application], Any],
) -> None:
    """A caller session built with ``raise_for_status=True`` changes nothing (review r2-1, r2-2).

    The 401 still maps through the §3.6 table (not to "unreachable"), and no
    exception in the whole chain — cause **or** context — names the token
    query or the user, because aiohttp's own errors carry the full URL.
    """
    import aiohttp as _aiohttp

    app = _getkey_app()
    app.router.add_get("/camimage/{rest:.*}", _reply(status=401, text="no"))
    target: DialTarget = await serve(app)
    async with _aiohttp.ClientSession(raise_for_status=True) as raising:
        with pytest.raises(LoxoneError) as refused:
            await reads.fetch_file(raising, target, ssl=False, path="camimage/x", user=_CAM_USER, token=_token())
    assert isinstance(refused.value, LoxoneInvalidCredentialsError)
    chain: list[BaseException] = []
    link: BaseException | None = refused.value
    while link is not None and link not in chain:
        chain.append(link)
        link = link.__cause__ or link.__context__
    text = "".join(traceback.format_exception(refused.value)) + "".join(repr(item) for item in chain)
    assert "autht" not in text
    assert _CAM_USER not in text


async def test_a_timed_out_read_carries_no_credential_in_its_exception_chain(
    http: aiohttp.ClientSession, serve: Callable[[web.Application], Any]
) -> None:
    """``from None`` hides only the cause: the context must not hold aiohttp's error either (review r2-1, r2-3).

    The timeout path is the one an ordinary session reaches with an aiohttp
    exception in flight; walk ``__cause__`` and ``__context__`` and look at
    every ``repr`` and every argument for the token query and the user.
    """
    app = _getkey_app()

    async def _slow(_request: web.Request) -> web.Response:
        await asyncio.sleep(1)
        return web.Response(body=b"never")

    app.router.add_get("/camimage/{rest:.*}", _slow)
    target: DialTarget = await serve(app)
    with pytest.raises(LoxoneTimeoutError) as refused:
        await reads.fetch_file(
            http, target, ssl=False, path="camimage/x", user=_CAM_USER, token=_token(), request_timeout=0.05
        )
    assert refused.value.__context__ is None  # raised after the handler, nothing in flight
    assert refused.value.__cause__ is None
