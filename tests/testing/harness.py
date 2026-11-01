"""A raw client for the fake Miniserver, built only on ``aioloxone.protocol``.

This is what the real transport (A.6/A.7) will do later, written here in the
simplest form that is still *real*: an ``aiohttp`` websocket, the A.4 crypto
primitives for ``keyexchange``/``enc``/``fenc``, the A.4
:class:`~aioloxone.protocol.auth.AuthMachine` for the auth flow and the A.3
:class:`~aioloxone.protocol.framing.FrameDecoder` for binary frames.  Nothing
here imitates the fake — if the two sides disagree about the wire, a test in
this directory fails, which is the point.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Final, TypeIs

import aiohttp

from aioloxone.contract import TokenChanged
from aioloxone.protocol import commands
from aioloxone.protocol.auth import AuthMachine, Emit, Fail, Send, Token
from aioloxone.protocol.crypto import (
    Salt,
    SessionKey,
    encrypt_command,
    load_miniserver_public_key,
    rsa_encrypt_session_key,
)
from aioloxone.protocol.framing import FrameDecoder
from aioloxone.protocol.ll import (
    BareJson,
    HtmlError,
    LLResponse,
    ParsedReply,
    is_auth_response,
    parse_ll,
)
from aioloxone.protocol.messages import KeepaliveReply, Message, TextReply

if TYPE_CHECKING:
    from collections.abc import Sequence

    from aioloxone.testing import FakeMiniserver

#: How long a helper waits for one websocket message before declaring the fake
#: silent.  Generous: the fake is local, but CI boxes are slow.
TIMEOUT: float = 5.0

#: One decoded item on the receive side: a binary/text :class:`Message` from the
#: frame decoder, with a text reply already parsed into its :data:`ParsedReply`.
type Item = Message | ParsedReply

#: How long :meth:`Driver.is_silent` waits to conclude "the fake is quiet".
#: Short because it proves an absence: a real answer arrives in milliseconds on
#: loopback, so anything slower than this is the fault the test armed.
SILENCE_WINDOW: float = 0.25

#: ``authwithtoken`` is the one command with no ``jdev/sys/`` prefix [D p. 31].
_AUTH_WITH_WORD: Final = "authwithtoken"

#: The fake's synthetic account credential — the default on both sides [design].
#: Imported by the tests so a configured account and its client cannot drift.
DEFAULT_PW: Final = "fake-password"

__all__ = ["DEFAULT_PW", "TIMEOUT", "Driver", "DriverError", "DriverFactory", "record_raw_frames"]


class DriverError(RuntimeError):
    """The socket did not deliver what the test asked it to."""


@dataclass
class Driver:
    """One raw websocket connection to a :class:`FakeMiniserver`.

    Obtain one with :meth:`connect` and always :meth:`close` it (the
    ``driver`` fixture does): the driver owns a reader task that decodes
    frames into :attr:`texts` (parsed replies) and :attr:`frames` (binary
    tables, keepalive answers).
    """

    fake: FakeMiniserver
    http: aiohttp.ClientSession
    ws: aiohttp.ClientWebSocketResponse
    machine: AuthMachine
    user: str = "loxone"
    secret: str = field(default="", repr=False)
    session: SessionKey | None = None
    salt: Salt | None = None
    rotate_to: Salt | None = None
    token: Token | None = None
    events: list[Any] = field(default_factory=list)
    texts: deque[ParsedReply] = field(default_factory=deque)
    frames: list[Item] = field(default_factory=list)
    errors: list[Exception] = field(default_factory=list)
    #: Exceptions from the fire-and-forget sends the machine's actions triggered.
    send_errors: list[BaseException] = field(default_factory=list)
    keepalives: int = 0
    #: Decoded items the reader received and no helper has taken yet.
    inbox: deque[Item | None] = field(default_factory=deque)
    #: Set while an ``authwithtoken`` is in flight: the next bare JSON reply is
    #: that command's answer and carries the token, so it is flagged as one
    #: (``parse_ll`` cannot know — the transport marks it, and so does this).
    expect_bare_token: bool = False
    #: A refresh ends on ``TokenChanged``; a login ends on ``Authenticated``.
    _stop_on_token: bool = False
    _tasks: set[asyncio.Task[None]] = field(default_factory=set)
    _reader: asyncio.Task[None] | None = None
    _auth_wanted: bool = False
    _ready: asyncio.Event = field(default_factory=asyncio.Event, repr=False)

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------

    @classmethod
    async def connect(
        cls,
        fake: FakeMiniserver,
        http: aiohttp.ClientSession,
        *,
        user: str = "loxone",
        secret: str = DEFAULT_PW,
        firmware: tuple[int, ...] | None = None,
    ) -> Driver:
        """Open ``/ws/rfc6455`` on the fake and start reading frames."""
        ws = await http.ws_connect(fake.ws_url, timeout=aiohttp.ClientWSTimeout(ws_close=TIMEOUT))
        driver = cls(
            fake=fake,
            http=http,
            ws=ws,
            user=user,
            secret=secret,
            machine=AuthMachine(user=user, password=secret, firmware_version=firmware),
        )
        driver._reader = asyncio.create_task(driver._read_loop())
        return driver

    async def close(self) -> None:
        """Close the socket and stop the reader task (and any queued send)."""
        await self.ws.close()
        for task in list(self._tasks):
            task.cancel()
        self._tasks.clear()
        if self._reader is not None:
            self._reader.cancel()
            await asyncio.gather(self._reader, return_exceptions=True)
            self._reader = None

    @property
    def protocol_errors(self) -> list[Exception]:
        """Frame-decoder errors the fake provoked (fault tests assert on these)."""
        return list(self.errors)

    # ------------------------------------------------------------------
    # key exchange and auth
    # ------------------------------------------------------------------

    async def keyexchange_command(self, http: aiohttp.ClientSession) -> str:
        """Fetch the fake's SPKI public key and build (not send) ``keyexchange``. [D p. 25-27]

        The A.4 primitives verbatim: fresh :class:`SessionKey`, RSA-encrypt
        ``"{hexkey}:{hexiv}"`` into ``jdev/sys/keyexchange/{b64}``.
        """
        async with http.get(f"{self.fake.url}/jdev/sys/getPublicKey") as response:
            pem = _ll_value(await response.text())
        return self.build_keyexchange(load_miniserver_public_key(pem))

    async def keyexchange(self, http: aiohttp.ClientSession) -> str:
        """Build and send ``keyexchange``; returns the command that went out."""
        command = await self.keyexchange_command(http)
        await self.send(command)
        return command

    def build_keyexchange(self, public_key: Any) -> str:
        """Prepare a key exchange against a loaded public key; send nothing.

        :meth:`authenticate` needs the command as text so it can hand it to the
        machine, which sends it in its own order [D p. 25-27].
        """
        self.session = SessionKey.generate()
        self.salt = Salt(hex=_hex(f"salt-{id(self)}", 32), created=datetime.now(UTC), uses=0)
        return commands.keyexchange(rsa_encrypt_session_key(public_key, self.session))

    async def keyexchange_with(self, public_key: Any) -> str:
        """Key exchange against an already-loaded public key; returns the command sent."""
        command = self.build_keyexchange(public_key)
        await self.send(command)
        return command

    async def authenticate(
        self,
        now: datetime,
        *,
        token: Token | None = None,
        keyexchange: str | None = None,
        http: aiohttp.ClientSession | None = None,
    ) -> None:
        """Drive the real :class:`AuthMachine` until it reports authenticated.

        Provide ``keyexchange`` as a finished command string, or pass the
        ``http`` session so the driver fetches the public key itself.
        """
        if keyexchange is None:
            if http is None:
                msg = "authenticate() needs a keyexchange command or the http session"
                raise DriverError(msg)
            keyexchange = await self.keyexchange_command(http)
        self._auth_wanted = True
        self._stop_on_token = False
        self._run_actions(self.machine.start(now, token=token, keyexchange=keyexchange))
        await self._finish_auth(now)

    async def _finish_auth(self, now: datetime) -> None:
        """Consume auth replies until the machine stops asking for commands.

        A reply that answers some other command, and any binary frame, is put
        back at the head of the inbox in arrival order, so a test still
        receives a status table or a keepalive answer that arrived mid-login.
        """
        deadline = asyncio.get_running_loop().time() + TIMEOUT
        parked: list[Item] = []
        try:
            while self._auth_wanted:
                item = await self._take(deadline, "the fake stopped answering the auth flow")
                if _is_reply(item) and _is_auth_reply(item):
                    self._run_actions(self.machine.on_reply(item, now))
                    continue
                parked.append(item)
        finally:
            self._park(parked)

    def _run_actions(self, actions: Sequence[Any]) -> None:
        for action in actions:
            match action:
                case Send(command=command, encrypted=encrypted):
                    self._queue(command, encrypted=encrypted)
                case Emit(event=event):
                    self._capture_event(event)
                case Fail(error=error):
                    self._auth_wanted = False
                    raise error

    def _capture_event(self, event: Any) -> None:
        """Record a machine event and stop waiting when the flow is complete.

        ``Authenticated`` ends a login or a token reuse.  A scheduled refresh
        never emits it — it ends when the new token arrives [D p. 31], so
        :meth:`refresh` arms :attr:`_stop_on_token`.
        """
        self.events.append(event)
        if isinstance(event, TokenChanged):
            self.token = Token.from_data(event.token)
            if self._stop_on_token:
                self._auth_wanted = False
        elif type(event).__name__ == "Authenticated":
            self._auth_wanted = False

    async def _take(self, deadline: float, complaint: str) -> Item:
        """The next decoded item, or a :class:`DriverError` with ``complaint``.

        ``None`` on the inbox means the fake closed the socket; that is reported
        as a :class:`DriverError` too, because every caller wants a frame.
        """
        timeout = deadline - asyncio.get_running_loop().time()
        if timeout <= 0:
            raise DriverError(complaint)
        try:
            item = await asyncio.wait_for(self._next_inbox_item(), timeout)
        except TimeoutError as exc:
            if self.send_errors:
                cause = self.send_errors[-1]
                msg = f"{complaint}: the client's own queued send failed: {cause!r}"
                raise DriverError(msg) from cause
            raise DriverError(complaint) from exc
        if item is None:
            msg = "the fake closed the socket"
            raise DriverError(msg)
        self.frames.append(item)
        return item

    def _park(self, items: Sequence[Item | None]) -> None:
        """Hand items back at the head of the inbox, in arrival order.

        A helper that reads ahead (the auth driver, the keepalive answer) parks
        what it did not need here.  The inbox is the only queue, deliberately:
        parking into a second queue the same loop also drains would hand back
        the very item it just read and spin forever.
        """
        for item in reversed(items):
            self.inbox.appendleft(item)
        if items:
            self._ready.set()

    async def _next_inbox_item(self) -> Item | None:
        """The next queued item; ``None`` is the reader's close sentinel.

        The event mirrors "the inbox is non-empty": it is cleared as soon as it
        is observed, so a drained inbox suspends instead of spinning at 100 % CPU.
        """
        while not self.inbox:
            await self._ready.wait()
            self._ready.clear()
        item = self.inbox.popleft()
        if not self.inbox:
            self._ready.clear()
        return item

    # ------------------------------------------------------------------
    # commands
    # ------------------------------------------------------------------

    async def send(self, command: str, *, encrypted: bool = False, fenc: bool = False) -> Any:
        """Send a command and return the text reply that answers it.

        Binary frames that arrive on the way (a status table the fake pushed
        while this command was in flight) are recorded in :attr:`frames` and
        skipped; read them with :meth:`next_table` before sending instead if the
        test needs them in order.
        """
        await self.send_now(command, encrypted=encrypted, fenc=fenc)
        return await self.next_reply()

    async def send_now(self, command: str, *, encrypted: bool = False, fenc: bool = False) -> None:
        """Put one text message on the socket, encrypted or plain."""
        text = self._encrypt(command, fenc=fenc) if encrypted or fenc else command
        self.expect_bare_token = command.split("/", 1)[0] == _AUTH_WITH_WORD
        await self.ws.send_str(text)

    def _queue(self, command: str, *, encrypted: bool = False) -> None:
        """Send from inside a synchronous action runner (the machine has no awaits)."""
        task = asyncio.create_task(self.send_now(command, encrypted=encrypted))
        self._tasks.add(task)
        task.add_done_callback(self._note_send_failure)

    def _note_send_failure(self, task: asyncio.Task[None]) -> None:
        """Keep a failed queued send visible instead of swallowing it.

        The machine's actions are fire-and-forget from a synchronous callback,
        so without this a send that raised looked like a silent fake.
        """
        self._tasks.discard(task)
        if not task.cancelled() and (exc := task.exception()) is not None:
            self.send_errors.append(exc)

    def _encrypt(self, command: str, *, fenc: bool = False) -> str:
        if self.session is None or self.salt is None:
            msg = "cannot encrypt before keyexchange"
            raise DriverError(msg)
        text = encrypt_command(command, self.salt, self.session, rotate_to=self.rotate_to, fenc=fenc)
        if self.rotate_to is not None:
            self.salt, self.rotate_to = self.rotate_to, None
        self.salt = self.salt.record_use()
        return text

    def rotate_next(self, *, label: str = "rotate") -> None:
        """Ask for a salt rotation on the next encrypted command. [D p. 9]"""
        self.rotate_to = Salt(hex=_hex(label, 32), created=datetime.now(UTC), uses=0)

    def use_fresh_salt(self, *, label: str = "fresh") -> None:
        """Replace the salt outright (the client's own rotation bookkeeping)."""
        self.salt = Salt(hex=_hex(label, 32), created=datetime.now(UTC), uses=0)

    def use_firmware(self, firmware: tuple[int, ...]) -> None:
        """Rebuild the machine as a client that reported ``firmware``. [D p. 29]

        The transport learns the firmware from ``/jdev/cfg/api`` and hands it to
        the machine; a test switches it to exercise the legacy refresh command.
        """
        self.machine = AuthMachine(user=self.user, password=self.secret, firmware_version=firmware)

    async def enable_status_updates(self, *, tables: int = 2) -> tuple[ParsedReply, list[Message]]:
        """Subscribe to binary tables and return the ack plus the initial tables.

        The fake puts the acknowledgement on the wire before the tables stream
        [I] LC-A.5-2, so the count is what the configured tables (or the corpus
        frames a replay sends) decode to — the value and text table by default.
        """
        ack = await self.send(commands.enablebinstatusupdate())
        return ack, [await self.next_table() for _ in range(tables)]

    async def keepalive(self) -> KeepaliveReply:
        """Send the plain ``keepalive`` ping and await the identifier-6 answer."""
        await self.ws.send_str(commands.keepalive())
        deadline = asyncio.get_running_loop().time() + TIMEOUT
        parked: list[Item] = []
        try:
            while True:
                item = await self._next_frame(deadline)
                if isinstance(item, KeepaliveReply):
                    self.keepalives += 1
                    return item
                parked.append(item)
        finally:
            self._park(parked)

    # ------------------------------------------------------------------
    # receiving
    # ------------------------------------------------------------------

    async def refresh(self, now: datetime) -> None:
        """Drive the machine's scheduled token refresh (``on_tick``) [D p. 31]."""
        self._auth_wanted = True
        self._stop_on_token = True
        self._run_actions(self.machine.on_tick(now))
        await self._finish_auth(now)

    async def wait_closed(self, seconds: float = TIMEOUT) -> bool:
        """Wait up to ``seconds`` for the socket to close; ``False`` on a timeout."""
        deadline = asyncio.get_running_loop().time() + seconds
        while not self.ws.closed:
            if asyncio.get_running_loop().time() > deadline:
                return False
            await asyncio.sleep(0.01)
        return True

    async def next_frame(self) -> Item:
        """The next decoded item the fake sends (a table or a keepalive answer)."""
        return await self._next_frame(asyncio.get_running_loop().time() + TIMEOUT)

    async def next_reply(self) -> ParsedReply:
        """The next parsed text reply; anything binary along the way is recorded."""
        deadline = asyncio.get_running_loop().time() + TIMEOUT
        while True:
            item = await self._next_frame(deadline)
            if _is_reply(item):
                return item

    async def next_table(self) -> Message:
        """The next binary table, skipping keepalive answers and text replies."""
        deadline = asyncio.get_running_loop().time() + TIMEOUT
        while True:
            item = await self._next_frame(deadline)
            if not _is_reply(item) and not isinstance(item, KeepaliveReply):
                return item

    async def is_silent(self, window: float = SILENCE_WINDOW) -> bool:
        """Whether the fake sends nothing for ``window`` seconds.

        This is how a test proves a *negative* (no reply, no push) without
        waiting out the five-second :data:`TIMEOUT`.  Anything that does
        arrive inside the window is parked, so the test can still read it.
        """
        try:
            item = await asyncio.wait_for(self._next_inbox_item(), window)
        except TimeoutError:
            return True
        self._park([item])
        return False

    async def _next_frame(self, deadline: float) -> Item:
        return await self._take(deadline, "the fake sent nothing in time")

    async def _read_loop(self) -> None:
        """Decode every frame the fake sends and route it."""
        decoder = FrameDecoder()
        try:
            async for message in self.ws:
                if message.type.name in {"CLOSE", "CLOSING", "CLOSED", "ERROR"}:
                    return
                raw: Any = message.data if message.type.name == "TEXT" else bytes(message.data)
                try:
                    decoded = decoder.feed(raw)
                except Exception as exc:  # noqa: BLE001 - provoking these is a test case
                    self.errors.append(exc)
                    decoder.reset()
                    continue
                for item in decoded:
                    self._route(item)
        finally:
            self.inbox.append(None)
            self._ready.set()

    def _route(self, message: Message) -> None:
        """Parse a text reply once, record it, and queue the result."""
        item: Item = message
        if isinstance(message, TextReply):
            item = self._parse(message.text)
            self.texts.append(item)
        self.inbox.append(item)
        self._ready.set()

    def _parse(self, text: str) -> ParsedReply:
        """Parse one text reply, flagging the ``authwithtoken`` token string.

        ``parse_ll`` cannot tell a bare token from any other bare JSON — only
        the sender knows which command is in flight — so the driver marks it
        here, exactly as the transport (A.6) has to.  [O ``ll.py``, D p. 31]
        """
        reply = parse_ll(text)
        if self.expect_bare_token and isinstance(reply, BareJson):
            self.expect_bare_token = False
            return BareJson.token_reply(str(reply.data))
        return reply


async def record_raw_frames(
    fake: FakeMiniserver,
    http: aiohttp.ClientSession,
    script: Sequence[tuple[str, str]],
) -> list[bytes | str]:
    """Drive one socket with fixed commands and collect what the fake sent, undecoded.

    Deliberately dumber than :class:`Driver`: nothing is parsed, so a test can
    compare the *bytes* two fakes produced.  Each step reads until the first
    frame of the announced kind (``"text"`` or ``"binary"``), which is what
    makes the collected sequence repeatable.
    """
    collected: list[bytes | str] = []
    async with http.ws_connect(fake.ws_url, timeout=aiohttp.ClientWSTimeout(ws_close=TIMEOUT)) as ws:
        for command, kind in script:
            await ws.send_str(command)
            while True:
                message = await ws.receive(timeout=TIMEOUT)
                if message.type is aiohttp.WSMsgType.TEXT:
                    collected.append(str(message.data))
                elif message.type is aiohttp.WSMsgType.BINARY:
                    collected.append(bytes(message.data))
                else:
                    msg = f"the fake closed the socket during {command!r}"
                    raise DriverError(msg)
                if message.type is aiohttp.WSMsgType.TEXT and kind == "text":
                    break
                if message.type is aiohttp.WSMsgType.BINARY and kind == "binary":
                    break
    return collected


class DriverFactory:
    """Opens raw clients against one session and closes every one of them again.

    The ``driver_factory`` fixture hands one of these to each test, so a test
    that needs a second socket (token reuse) or different credentials never
    leaks a connection: the fixture closes what the factory opened.
    """

    def __init__(self, http: aiohttp.ClientSession) -> None:
        self._http = http
        self._opened: list[Driver] = []

    async def create(self, fake: FakeMiniserver, **options: Any) -> Driver:
        """Connect one client to ``fake``; ``user=``/``secret=``/``firmware=`` vary it."""
        driver = await Driver.connect(fake, self._http, **options)
        self._opened.append(driver)
        return driver

    async def close(self, driver: Driver) -> None:
        """Close one client early — a token test reuses a credential on a new socket."""
        if driver in self._opened:
            self._opened.remove(driver)
        await driver.close()

    async def aclose(self) -> None:
        """Close everything this factory opened."""
        for driver in list(self._opened):
            await driver.close()
        self._opened.clear()


def _is_auth_reply(reply: ParsedReply) -> bool:
    """Whether a reply answers an auth command, so it never reaches a test."""
    return is_auth_response(reply)


#: The parsed text-reply shapes :func:`aioloxone.protocol.ll.parse_ll` returns.
_REPLY_TYPES: Final = (LLResponse, BareJson, HtmlError)


def _is_reply(item: Item) -> TypeIs[ParsedReply]:
    """Whether a decoded item is a parsed text reply rather than a frame."""
    return isinstance(item, _REPLY_TYPES)


def _hex(label: str, chars: int) -> str:
    """A deterministic hex blob for test-side salts and keys."""
    return hashlib.sha256(label.encode()).hexdigest()[:chars]


def _ll_value(text: str) -> str:
    """The ``value`` of an LL reply body (the HTTP bootstrap endpoints answer LL)."""
    return str(json.loads(text)["LL"]["value"])
