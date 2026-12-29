"""The websocket channel, its liveness loops and the reply router (transport §4, §6).

:class:`WebsocketChannel` uses aiohttp's websocket handshake on the caller's
injected ``aiohttp.ClientSession`` with the R7 §6 settings: no library ping
(``heartbeat=None``) because Loxone's ``keepalive`` is the single liveness
channel (transport §6.2, **F#10**), server pings still answered
(``autoping=True``), no compression, a bounded message size (§6.5), no
receive timeout of aiohttp's own (the watchdog owns that), and the
``remotecontrol`` subprotocol [D v16 p. 8 step 3].

Its three loops — :meth:`~WebsocketChannel.receive_loop`,
:meth:`~WebsocketChannel.keepalive_loop` and
:meth:`~WebsocketChannel.watchdog_loop` — are plain coroutines the session
starts as separate tasks inside one ``asyncio.TaskGroup``; none of them is a
nested closure, and each ends by raising, so the group ends the pass.

:class:`ReplyRouter` is the one in-flight correlation table (transport §4.2,
auth §7.4a): replies route by the correlation key of their ``control`` echo,
two commands of one key resolve FIFO, the outer ``enc``/``fenc`` echo resolves
the oldest outstanding encrypted command, and an envelope-less reply (bare
JSON, HTML) resolves the oldest outstanding command.

The timing decisions are pure (:func:`keepalive_due`, :func:`watchdog_expired`)
and the loops read a :class:`Clock`, so no test sleeps on the wall clock
(transport §Improvements).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Final, Literal, NoReturn, Protocol, cast
from urllib.parse import urlsplit

import aiohttp

from aioloxone.errors import ErrorReason, LoxoneConnectionError, LoxoneProtocolError, LoxoneTimeoutError
from aioloxone.protocol import commands
from aioloxone.protocol.ll import LLResponse, ParsedReply
from aioloxone.transport import tuning
from aioloxone.transport.cloud import REDIRECT_STATUSES

if TYPE_CHECKING:
    import ssl as _ssl

__all__ = [
    "SUBPROTOCOL",
    "Clock",
    "Outstanding",
    "ReplyRouter",
    "SystemClock",
    "WebsocketChannel",
    "keepalive_due",
    "watchdog_expired",
]

_LOGGER: Final = logging.getLogger(__name__)

#: The ``Sec-WebSocket-Protocol`` the document names [D v16 p. 8 step 3].
SUBPROTOCOL: Final[str] = "remotecontrol"

#: The encryption form a command was sent in (auth §7.6).
type Form = Literal["plain", "enc", "fenc"]


class Clock(Protocol):
    """The time source of the transport: wall clock, monotonic clock and sleep.

    Injected so the keepalive cadence, the watchdog, the initial-tables window
    and the secured-command expiry are driven by a test's clock rather than by
    real sleeping (transport §6.3, §Improvements).
    """

    def now(self) -> datetime:
        """Return the current aware UTC time (the auth machine's ``now``)."""
        ...

    def monotonic(self) -> float:
        """Return a monotonic reading in seconds."""
        ...

    async def sleep(self, seconds: float) -> None:
        """Sleep ``seconds`` on this clock."""
        ...


class SystemClock:
    """The production clock: UTC wall time, the event loop's time, ``asyncio.sleep``."""

    def now(self) -> datetime:
        """Return the current aware UTC time."""
        return datetime.now(UTC)

    def monotonic(self) -> float:
        """Return the running loop's monotonic time."""
        return asyncio.get_running_loop().time()

    async def sleep(self, seconds: float) -> None:
        """Sleep on the event loop."""
        await asyncio.sleep(seconds)


def keepalive_due(seconds_since_last: float, interval: float = tuning.KEEPALIVE_INTERVAL) -> bool:
    """Return whether the next ``keepalive`` is due (transport §6.2) [P]."""
    return seconds_since_last >= interval


def watchdog_expired(gap: float, read_timeout: float = tuning.READ_TIMEOUT) -> bool:
    """Return whether ``gap`` seconds without any frame end the socket (transport §6.3) [P]."""
    return gap >= read_timeout


@dataclass(slots=True, eq=False, kw_only=True)
class Outstanding:
    """One command waiting for its reply (transport §4.2).

    Args:
        command: The inner command text (the plaintext of an encrypted one). It
            can carry a secret slot and is never logged except through
            :func:`aioloxone.protocol.commands.command_for_log`.
        key: The correlation key of auth §7.4a.
        word: The command word.
        form: The encryption form it travelled in.
        future: Resolved with the routed reply.
    """

    command: str = field(repr=False)
    key: str
    word: str
    form: Form
    future: asyncio.Future[ParsedReply]


class ReplyRouter:
    """The one in-flight correlation table (transport §4.2, auth §7.4a)."""

    def __init__(self) -> None:
        """Start with nothing outstanding."""
        self._outstanding: list[Outstanding] = []

    def __len__(self) -> int:
        """Return how many commands await a reply."""
        return len(self._outstanding)

    def expect(self, command: str, form: Form) -> Outstanding:
        """Register ``command`` before it is sent and return its entry."""
        entry = Outstanding(
            command=command,
            key=commands.correlation_key(command),
            word=commands.command_word_of_control(command),
            form=form,
            future=asyncio.get_running_loop().create_future(),
        )
        self._outstanding.append(entry)
        return entry

    def awaits_fenc(self) -> bool:
        """Return whether an ``fenc`` command waits for its reply (a whole-reply cipher can only answer one)."""
        return any(entry.form == "fenc" for entry in self._outstanding)

    def discard(self, entry: Outstanding) -> None:
        """Forget ``entry`` (it was answered, timed out or cancelled)."""
        if entry in self._outstanding:
            self._outstanding.remove(entry)

    def match(self, reply: ParsedReply) -> Outstanding | None:
        """Return the outstanding command ``reply`` answers, and remove it.

        An LL reply routes by its correlation key, FIFO within one key; the outer
        ``enc``/``fenc`` echo names no inner command and resolves the oldest
        outstanding **encrypted** command (auth §7.4a, [I] **LC-F.7-2**); a bare
        JSON or HTML reply carries no control word and resolves the oldest
        outstanding command (transport §4.2, protocol §6.7). ``None`` means the
        reply addresses nothing outstanding: the caller's unsolicited-reply
        diagnostic.
        """
        if isinstance(reply, LLResponse):
            try:
                key = commands.correlation_key(reply.control)
            except LoxoneProtocolError:
                return None
            if key in ("enc", "fenc"):
                found = next((entry for entry in self._outstanding if entry.form != "plain"), None)
            else:
                found = next((entry for entry in self._outstanding if entry.key == key), None)
        else:
            found = self._outstanding[0] if self._outstanding else None
        if found is not None:
            self._outstanding.remove(found)
        return found

    def fail_all(self, error: BaseException) -> None:
        """Fail every outstanding command with ``error`` (the pass ended)."""
        pending, self._outstanding = self._outstanding, []
        for entry in pending:
            if not entry.future.done():
                entry.future.set_exception(error)


#: Called with every inbound websocket message, verbatim and in arrival order.
type FrameHandler = Callable[[bytes | str], Awaitable[None]]


class _Handshake:
    """Bind aiohttp's upgrade to one non-redirecting request [P, §2.6].

    Public ``ws_connect`` has no redirect switch. A preflight cannot bind the
    upgrade's response, and inspecting the socket would allow a second request.
    Run ``ClientSession._ws_connect`` with redirects disabled on the actual
    ``request`` without modifying the caller's shared session.

    Recheck ``_ws_connect``, ``_loop``, ``_ws_response_class`` and the call to
    ``request`` on aiohttp upgrades (checked on 3.13.2 and 3.14.5).
    """

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session
        self._loop = session._loop  # noqa: SLF001
        self._ws_response_class = session._ws_response_class  # noqa: SLF001

    async def request(self, method: str, url: str, **kwargs: Any) -> aiohttp.ClientResponse:
        """Disable automatic hops before the upgrade request leaves the session."""
        return await self._session.request(method, url, allow_redirects=False, **kwargs)


async def _verify_transport(ws: aiohttp.ClientWebSocketResponse, url: str) -> None:
    """Independently verify the negotiated transport before key exchange (§2.6) [P]."""
    if (ws.get_extra_info("ssl_object") is not None) != (urlsplit(url).scheme == "wss"):
        # Start the close frame, then cancel at the first suspension. aiohttp
        # closes the connection on cancellation without waiting for a reply.
        with suppress(TimeoutError):
            async with asyncio.timeout(0):
                await ws.close()
        message = "the websocket transport conflicts with the TLS choice"
        raise LoxoneConnectionError(message, reason=ErrorReason.URL_CHOICE)


class WebsocketChannel:
    """One open websocket to the Miniserver, and its liveness loops (transport §4.1, §6).

    Args:
        ws: The open websocket on the injected session.
        clock: The time source of the keepalive and watchdog loops.
        keepalive_interval: Seconds between two ``keepalive`` commands.
        read_timeout: Seconds without any frame before the watchdog fires.
    """

    def __init__(
        self,
        ws: aiohttp.ClientWebSocketResponse,
        *,
        clock: Clock,
        keepalive_interval: float = tuning.KEEPALIVE_INTERVAL,
        read_timeout: float = tuning.READ_TIMEOUT,
    ) -> None:
        """Wrap an open websocket; nothing runs until the loops are started."""
        self._ws = ws
        self._clock = clock
        self._keepalive_interval = keepalive_interval
        self._read_timeout = read_timeout
        self.last_frame_at = clock.monotonic()
        self.last_keepalive_sent = clock.monotonic()
        self.last_keepalive_reply: float | None = None
        self.messages_in = 0
        self.messages_out = 0
        self.bytes_in = 0
        self.bytes_out = 0

    @classmethod
    async def open(  # noqa: PLR0913 - the R7 §6 settings are each one seam
        cls,
        session: aiohttp.ClientSession,
        url: str,
        *,
        ssl: _ssl.SSLContext | bool,
        clock: Clock,
        open_timeout: float = tuning.OPEN_TIMEOUT,
        keepalive_interval: float = tuning.KEEPALIVE_INTERVAL,
        read_timeout: float = tuning.READ_TIMEOUT,
    ) -> WebsocketChannel:
        """Open the websocket with the R7 §6 settings (transport §2.2, §6.2, §6.5).

        Raises:
            LoxoneTimeoutError: the handshake did not finish in ``open_timeout``.
            LoxoneConnectionError: the handshake failed; ``code`` carries the
                HTTP status of a refused upgrade. A transport that differs
                from the dial raises ``url-choice`` (§2.6) [P].
        """
        failure: LoxoneConnectionError | None = None
        try:
            async with asyncio.timeout(open_timeout):
                ws = await aiohttp.ClientSession._ws_connect(  # noqa: SLF001 - see _Handshake
                    cast("aiohttp.ClientSession", _Handshake(session)),
                    url,
                    protocols=(SUBPROTOCOL,),
                    heartbeat=None,
                    autoping=True,
                    autoclose=True,
                    compress=0,
                    max_msg_size=tuning.MAX_MESSAGE_SIZE,
                    ssl=ssl,
                    timeout=aiohttp.ClientWSTimeout(ws_receive=None, ws_close=tuning.WS_CLOSE_TIMEOUT),
                )
        except TimeoutError:
            message = "the websocket handshake timed out"
            failure = LoxoneTimeoutError(message)
        except aiohttp.WSServerHandshakeError as exc:
            if exc.status in REDIRECT_STATUSES:
                message = "the websocket upgrade cannot redirect"
                raise LoxoneConnectionError(message, reason=ErrorReason.URL_CHOICE) from None
            message = "the Miniserver refused the websocket"
            failure = LoxoneConnectionError(message, code=exc.status)
        except aiohttp.ClientError:
            message = "the websocket could not be opened"
            failure = LoxoneConnectionError(message)
        if failure is not None:
            # Raise after the handler: the aiohttp cause names the host (§9).
            raise failure
        await _verify_transport(ws, url)
        return cls(ws, clock=clock, keepalive_interval=keepalive_interval, read_timeout=read_timeout)

    @property
    def closed(self) -> bool:
        """Whether the websocket is closed."""
        return self._ws.closed

    @property
    def close_code(self) -> int | None:
        """The close code of a closed websocket, surfaced to the caller (R7 §6)."""
        return self._ws.close_code

    async def send_text(self, text: str) -> None:
        """Send one text message; a socket already gone is a connection error.

        Raises:
            LoxoneConnectionError: the socket is closed or the send failed.
        """
        if self._ws.closed:
            message = "the websocket is closed"
            raise LoxoneConnectionError(message, close_code=self._ws.close_code)
        try:
            await self._ws.send_str(text)
        except (ConnectionError, RuntimeError, aiohttp.ClientError) as exc:
            message = "the websocket send failed"
            raise LoxoneConnectionError(message) from exc
        self.messages_out += 1
        self.bytes_out += len(text.encode())

    async def receive_loop(self, on_frame: FrameHandler) -> NoReturn:
        """Hand every inbound message to ``on_frame`` until the socket ends (transport §4.1).

        ``TEXT`` and ``BINARY`` go to the handler verbatim; ``CLOSE``,
        ``CLOSING``, ``CLOSED`` and ``ERROR`` end the loop.

        Raises:
            LoxoneConnectionError: the socket ended, carrying ``close_code`` —
                the code the Miniserver sent, a close 1009 included.
            LoxoneProtocolError: ``reason="oversize-message"`` — this client's
                own parser refused a message above ``MAX_MESSAGE_SIZE`` (§6.5).
        """
        async for received in self._ws:
            if received.type in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
                data: bytes | str = received.data
                self.last_frame_at = self._clock.monotonic()
                self.messages_in += 1
                self.bytes_in += len(data) if isinstance(data, bytes) else len(data.encode())
                await on_frame(data)
                continue
            if received.type is aiohttp.WSMsgType.ERROR and _local_oversize(received.data):
                # aiohttp's reader refused the message itself (§6.5): the carrier
                # is the ERROR message, not the close code, which a failed close
                # write can overwrite with 1006 and a Miniserver can send as
                # 1009 on its own (P.7b review item 5).
                message = (
                    f"a websocket message exceeded the client-side limit of {tuning.MAX_MESSAGE_SIZE} bytes; "
                    "the connection was dropped by this library (close 1009)"
                )
                raise LoxoneProtocolError(message, reason=ErrorReason.OVERSIZE_MESSAGE)
            break
        message = "the Miniserver closed the websocket"
        raise LoxoneConnectionError(message, close_code=self._ws.close_code)

    async def keepalive_loop(self) -> NoReturn:
        """Send ``keepalive`` on the cadence of transport §6.2 [D v16 p. 32].

        Raises:
            LoxoneConnectionError: when the send fails (the socket is gone).
        """
        while True:
            elapsed = self._clock.monotonic() - self.last_keepalive_sent
            if keepalive_due(elapsed, self._keepalive_interval):
                await self.send_text(commands.keepalive())
                self.last_keepalive_sent = self._clock.monotonic()
                continue
            await self._clock.sleep(self._keepalive_interval - elapsed)

    async def watchdog_loop(self) -> NoReturn:
        """End the pass when no frame at all arrived for the read timeout (transport §6.3).

        Raises:
            LoxoneTimeoutError: the window passed without any inbound frame.
        """
        while True:
            gap = self._clock.monotonic() - self.last_frame_at
            if watchdog_expired(gap, self._read_timeout):
                _LOGGER.info("no frame from the Miniserver for %.0f s; closing the websocket", gap)
                message = "no frame arrived within the read timeout"
                raise LoxoneTimeoutError(message)
            await self._clock.sleep(self._read_timeout - gap)

    async def close(self, code: int = aiohttp.WSCloseCode.OK) -> None:
        """Close the websocket; a socket already closed is not an error."""
        if not self._ws.closed:
            await self._ws.close(code=code)


def _local_oversize(data: object) -> bool:
    """Return whether an ``ERROR`` message is aiohttp's own refusal of an oversized message (§6.5).

    aiohttp (pinned 3.14.5) reports a message above ``max_msg_size`` as
    ``WSMsgType.ERROR`` carrying ``WebSocketError`` with code 1009
    ([O] the installed reader; P.7b review item 5). A close 1009 the peer
    sends arrives as ``CLOSE`` instead and is the Miniserver's close.
    """
    return isinstance(data, aiohttp.WebSocketError) and data.code == aiohttp.WSCloseCode.MESSAGE_TOO_BIG
