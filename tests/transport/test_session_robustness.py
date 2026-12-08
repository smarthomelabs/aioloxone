"""Session robustness: the store seam, the frame bound, the kill, the back-off reset (review L-m1, m2, M4, M5, M7, M8).

Every test runs against the fake Miniserver on loopback, or is a pure unit test
of one helper. The findings are those of the aioloxone review (WP-P.7's scope):

* **M5** — a raising ``StructureStore`` never reaches ``connect()`` raw and never
  ends a supervised session for good (transport §3.4);
* **M4** — the frame bound is sized for the structure file and a client-side
  oversize is a ``LoxoneProtocolError(reason="oversize-message")`` naming the
  bound, never close 1009 reported as the Miniserver's doing (transport §6.5);
* **m1** — a cached structure whose marker equals the applied one is neither
  parsed nor applied again (transport §3.4, §7.7);
* **m2** — during a file request, a timed-out command's late LL reply never
  becomes the structure, a refusal fails at once, the file is decoded once
  off the loop and must carry the announced marker (transport §3.4, §4.2);
* **M7** — ``kill_token()`` takes the auth lock, forgets a token it could not
  send a kill for, and reports whether the entry is gone (transport §8.2);
* **M8** — the back-off resets only after a pass stayed connected for a minimum
  time (transport §7.3).
"""

# ruff: noqa: SLF001 - a few tests read the client's counters and the supervisor's schedule

from __future__ import annotations

import asyncio
import base64
import json
import logging
import threading
from collections.abc import Callable
from typing import Any, cast

import aiohttp
import pytest

from aioloxone.contract import Command, ConnectionState, TokenChanged
from aioloxone.errors import LoxoneConnectionError, LoxoneProtocolError, LoxoneTimeoutError
from aioloxone.protocol.auth import AuthMachine
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.ll import BareJson, LLResponse, parse_ll
from aioloxone.protocol.messages import Message, TextReply
from aioloxone.structure import parse_structure
from aioloxone.testing import (
    DIMMER_UUID,
    SECURED_ACTION_UUID,
    SWITCH_ACTION_UUID,
    FakeMiniserver,
    Fault,
    default_states,
    default_structure,
)
from aioloxone.testing.encoding import encode_header
from aioloxone.transport import MiniserverClient, tuning
from aioloxone.transport import session as session_module
from aioloxone.transport.rules import ll_envelope_prefix, opens_a_document, refuses_file_request
from aioloxone.transport.websocket import WebsocketChannel

from .conftest import (
    FACTOR,
    USER,
    ManualClock,
    eventually,
    finish,
    make_client,
    settle,
    spec_config,
    start_live,
)

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")

#: Every awaited body runs under this bound, so a regression fails instead of hanging.
LIMIT = 10.0

#: The file the re-check test asks for: any route answers the window's request (the fake takes the text).
CONTROL_FILE = "data/LoxAPP3.json"

#: The fake's ``modifications`` global state (structure SR-3.3), pushed by the re-check test.
MODIFICATIONS_UUID = "0a0b0c0d-0001-0002-01020304050607ff"

#: The old structure bound the review measured a 6.28 MB file against (M4).
OLD_BOUND = 5 * 1024 * 1024


def _padded_structure(size: int) -> str:
    """Return the default structure as one text body of exactly ``size`` bytes.

    The padding sits in ``msInfo.padding``, a key the parser never reads, so the
    body stays a valid structure whose ``lastModified`` is the default one.
    """
    document = default_structure()
    document["msInfo"]["padding"] = ""
    skeleton = json.dumps(document, separators=(",", ":"))
    room = size - len(skeleton)
    assert room > 0
    document["msInfo"]["padding"] = "x" * room
    body = json.dumps(document, separators=(",", ":"))
    assert len(body.encode()) == size, (len(body.encode()), size)
    return body


class FlakyStore:
    """A structure store whose ``load`` or ``save`` raises the caller's error (the CG-G10-3 seam)."""

    def __init__(self, *, load: BaseException | None = None, save: BaseException | None = None) -> None:
        self.load_error = load
        self.save_error = save
        self.saved: list[tuple[bytes, str]] = []

    async def load(self) -> tuple[bytes, str] | None:
        if self.load_error is not None:
            raise self.load_error
        return None

    async def save(self, body: bytes, last_modified: str) -> None:
        if self.save_error is not None:
            raise self.save_error
        self.saved.append((body, last_modified))


def _ws_routes(fake: FakeMiniserver, since: int = 0) -> list[str]:
    """The websocket routes since ``since`` (the fake records the HTTP probe too, testing §5.1)."""
    return [sent.route for sent in fake.sent[since:] if sent.transport == "ws" and sent.route != "keepalive"]


#: A ``getvisusalt`` answer in the lowercase-``code`` object dialect (auth §3.1); synthetic values.
_SALT_OBJECT = json.dumps(
    {"key": "aaaa1111bbbb2222cccc3333dddd4444", "salt": "5555eeee6666ffff7777888899990000", "hashAlg": "SHA256"}
)


def _whole_fenc_answer(control: str, value: str) -> str:
    """Return the LL reply ``control`` gives ``value`` in the lowercase-``code`` object form (protocol §6.2)."""
    return json.dumps({"LL": {"control": control, "value": json.loads(value), "code": 200}})


def _sent_after(fake: FakeMiniserver, mark: int, route: str) -> list[Any]:
    """The fake's record from ``mark`` whose route is ``route`` (testing §5.1)."""
    return [sent for sent in fake.sent[mark:] if sent.route == route]


def _routes(fake: FakeMiniserver) -> list[str]:
    return [sent.route for sent in fake.sent if sent.route != "keepalive"]


async def _reconnect(live: Any) -> None:
    """Let the supervisor's back-off pass and wait for the next CONNECTED."""
    if live.client.state is ConnectionState.CONNECTED:
        return
    await eventually(lambda: live.client._supervisor.next_delay is not None)
    await live.clock.advance(live.client._supervisor.next_delay)
    await live.connected()


# ---------------------------------------------------------------- M5: the store never decides the session


async def test_m5_a_raising_store_save_never_leaves_connect_raw(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """``connect()`` raises only ``LoxoneError`` classes: a store's save failure is logged and skipped."""
    async with asyncio.timeout(LIMIT):
        store = FlakyStore(save=OSError("disk full"))
        client = make_client(fake, http, structure_store=store)
        clients.append(client)
        with caplog.at_level(logging.WARNING, logger="aioloxone"):
            await client.connect()  # must not raise OSError
        assert client.structure.last_modified == fake.last_modified
        assert not store.saved
        assert "structure store" in caplog.text
        assert "disk full" not in caplog.text  # the type only, never the store's text


async def test_m5_a_raising_store_load_neither_fails_nor_surfaces(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """A store whose load fails is skipped: the download happens, the pass succeeds, the text stays out."""
    async with asyncio.timeout(LIMIT):
        store = FlakyStore(load=RuntimeError("consumer text that must not be logged"))
        client = make_client(fake, http, structure_store=store)
        clients.append(client)
        with caplog.at_level(logging.WARNING, logger="aioloxone"):
            await client.connect()
        assert client.structure.last_modified == fake.last_modified
        assert [sent.route for sent in fake.sent].count("data") == 1
        assert "structure store" in caplog.text
        assert "consumer text" not in caplog.text


async def test_m5_a_raising_store_survives_a_supervised_change(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Structure changed while disconnected and the save fails: the session keeps reconnecting."""
    async with asyncio.timeout(LIMIT * 4):
        store = FlakyStore(save=OSError("disk full"))
        live = await start_live(fake, http, clients, structure_store=store)
        await live.end_pass_with(Fault.CLOSE_1011)
        fake.set_last_modified(f"{fake.last_modified}+1")  # the next pass downloads and saves
        await live.back_off(1 * FACTOR)
        await live.connected()  # a store failure would have closed the session for good
        assert live.client.state is ConnectionState.CONNECTED
        assert live.client.structure.last_modified == fake.last_modified
        assert not store.saved
        await finish(live)


async def test_m5_a_raising_store_write_during_a_live_recheck_keeps_the_session(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A live re-check saves the changed document in the pass itself: its store failure ends nothing."""
    async with asyncio.timeout(LIMIT * 4):
        structure = default_structure()
        structure["globalStates"] = {"modifications": MODIFICATIONS_UUID}
        states = {**default_states(), MODIFICATIONS_UUID: 0.0}
        fake: FakeMiniserver = await fake_factory(spec_config(structure=structure, states=states))
        store = FlakyStore(save=OSError("disk full"))
        live = await start_live(fake, http, clients, structure_store=store)
        document = fake.config.resolved_structure()
        document["lastModified"] = "2026-02-02T02:02:02"
        fake.config.structure_text = json.dumps(document)
        fake.set_last_modified("2026-02-02T02:02:02")
        fake.push(MODIFICATIONS_UUID, 1.0)  # the signal arrives on the live socket
        # Synchronised on what the test asserts: the event follows the applied structure (P.7b item 9).
        await eventually(lambda: ("structure_changed",) in live.seen)
        assert live.client.state is ConnectionState.CONNECTED  # the store failure ended nothing
        assert live.client.structure.last_modified == "2026-02-02T02:02:02"
        assert not store.saved
        await finish(live)


# ---------------------------------------------------------------- M4: the frame bound is sized for the file


async def test_m4_a_structure_above_the_old_bound_loads(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """A structure file over 5 MiB (the old bound) is a valid answer now."""
    async with asyncio.timeout(LIMIT * 3):
        body = _padded_structure(OLD_BOUND + 64 * 1024)
        fake: FakeMiniserver = await fake_factory(spec_config(structure_text=body))
        client = make_client(fake, http)
        clients.append(client)
        with caplog.at_level(logging.DEBUG, logger="aioloxone.transport.session"):
            await client.connect()
        assert client.structure.last_modified == fake.last_modified
        # LC-P.7-1's observation: the byte count, and nothing of the content (§9.1).
        assert f"structure file downloaded: {len(body.encode())} bytes" in caplog.messages
        assert not any("padding" in line or "xxxx" in line for line in caplog.messages)


async def test_m4_an_oversize_structure_is_our_error_not_a_close(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Above our own bound ``connect()`` says so: ``LoxoneProtocolError``, reason, and the limit in the text."""
    async with asyncio.timeout(LIMIT * 3):
        body = _padded_structure(tuning.MAX_MESSAGE_SIZE + 1024 * 1024)
        fake: FakeMiniserver = await fake_factory(spec_config(structure_text=body))
        client = make_client(fake, http)
        clients.append(client)
        with pytest.raises(LoxoneProtocolError) as raised:
            await client.connect()
        assert raised.value.reason == "oversize-message"
        assert str(tuning.MAX_MESSAGE_SIZE) in str(raised.value)
        assert raised.value.close_code is None  # not a server close: the bound is ours


class _StubSocket:
    """An ended aiohttp websocket: the messages its iterator still yields, then its final ``close_code``."""

    def __init__(self, messages: list[aiohttp.WSMessage], close_code: int | None) -> None:
        self._messages = messages
        self.close_code = close_code
        self.closed = True

    def __aiter__(self) -> _StubSocket:
        return self

    async def __anext__(self) -> aiohttp.WSMessage:
        if not self._messages:
            raise StopAsyncIteration  # aiohttp ends the iteration on CLOSE, CLOSING and CLOSED
        return self._messages.pop(0)


async def _receive_ending(messages: list[aiohttp.WSMessage], close_code: int | None) -> BaseException:
    """Run the channel's receive loop over a stub socket and return what ended it."""
    channel = WebsocketChannel(
        cast("aiohttp.ClientWebSocketResponse", _StubSocket(messages, close_code)), clock=ManualClock()
    )

    async def on_frame(_: bytes | str) -> None:
        return None

    with pytest.raises((LoxoneConnectionError, LoxoneProtocolError)) as ended:
        await channel.receive_loop(on_frame)
    return ended.value


def _parser_refusal() -> aiohttp.WSMessage:
    """What pinned aiohttp 3.14.5 yields when its own reader refuses a message over ``max_msg_size``."""
    error = aiohttp.WebSocketError(aiohttp.WSCloseCode.MESSAGE_TOO_BIG, "Message size exceeds limit")
    return aiohttp.WSMessage(aiohttp.WSMsgType.ERROR, error, None)


@pytest.mark.parametrize("close_code", [1009, 1006], ids=["close-sent", "close-write-failed"])
async def test_m4_the_local_parser_refusal_is_our_oversize_error(close_code: int) -> None:
    """The ERROR carrier decides, not the close code a failed close write overwrites with 1006 (P.7b item 5)."""
    ending = await _receive_ending([_parser_refusal()], close_code)
    assert isinstance(ending, LoxoneProtocolError)
    assert ending.reason == "oversize-message"
    assert ending.close_code is None


async def test_m4_a_peer_close_1009_is_the_miniservers_close() -> None:
    """A close 1009 the Miniserver sends keeps its code: it is not this client's size bound (P.7b item 5)."""
    ending = await _receive_ending([], 1009)
    assert type(ending) is LoxoneConnectionError
    assert ending.close_code == 1009


async def test_m4_another_parser_error_is_a_connection_ending() -> None:
    """Only the 1009 refusal is ours to name; another reader error keeps the socket's close code."""
    error = aiohttp.WebSocketError(aiohttp.WSCloseCode.PROTOCOL_ERROR, "bad frame")
    ending = await _receive_ending([aiohttp.WSMessage(aiohttp.WSMsgType.ERROR, error, None)], 1002)
    assert type(ending) is LoxoneConnectionError
    assert ending.close_code == 1002


# ---------------------------------------------------------------- m1: an unchanged marker is not re-parsed


async def test_m1_an_unchanged_marker_is_neither_parsed_nor_reapplied(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reconnect whose version token equals the applied marker keeps the parsed structure."""
    async with asyncio.timeout(LIMIT * 4):
        live = await start_live(fake, http, clients)
        applied = live.client.structure
        calls: list[int] = []
        real = parse_structure

        def counting(body: Any) -> Any:
            calls.append(1)
            return real(body)

        monkeypatch.setattr(session_module, "parse_structure", counting)
        await live.end_pass_with(Fault.CLOSE_1011)
        await live.clock.advance(tuning.BACKOFF_RESET_MIN_SECONDS)  # a long pass; the schedule resets (§7.3)
        mark = live.mark()
        await _reconnect(live)
        assert live.client.structure is applied
        assert _ws_routes(fake, mark).count("data") == 0
        assert calls == []
        await finish(live)


# ---------------------------------------------------------------- m2: an envelope is never the file


class _FileWindow:
    """Open the session's file window around one request, answered through the real pump (review m2).

    The window is ``_fetch_file``'s own: it creates the waiter, sets
    ``_file_waiter``, sends and awaits. A stalled fake keeps the send from
    completing, so the window is observed between its two steps without
    touching a private name of the test.
    """

    def __init__(self, client: MiniserverClient) -> None:
        self.client = client
        self.request = asyncio.create_task(client._fetch_file(CONTROL_FILE))

    async def open(self) -> None:
        await eventually(lambda: self.client._file_waiter is not None)  # the waiter exists beside the request task
        await asyncio.sleep(0)  # the request task took its send step and waits on the stalled socket

    async def deliver(self, text: str) -> list[Message]:
        body = text.encode()
        frame = encode_header(MessageType.TEXT, body) + body  # the header declares its own body's length
        completed = self.client._decoder.feed(frame)  # header and body in one message, as the fake sends them
        for message in completed:
            await self.client._handle_message(message)  # the pump's one routing step
        return completed


async def test_m2_an_envelope_carrying_structure_keys_never_becomes_the_structure(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A text body carrying an ``LL`` key is a reply, never the file, whatever else it carries (transport §3.4)."""
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        fake.inject(Fault.STALL)  # the request's own send never completes: the window is held open
        window = _FileWindow(client)
        await window.open()
        # A body a helper that only reads the marker would take as the file.
        envelope = (
            '{"LL": {"control": "dev/sps/io/abc/on", "value": "", "Code": "200"}, '
            f'"lastModified": "{fake.last_modified}"}}'
        )
        completed = await window.deliver(envelope)
        assert [type(message).__name__ for message in completed] == ["TextReply"]  # the pump did see it
        seen = completed[0]
        assert isinstance(seen, TextReply)
        assert "lastModified" in seen.text  # it carried the marker the wrong reading would trust
        assert not window.request.done()  # the late reply of a timed-out command is not the file (review m2)
        await window.deliver(f'{{"lastModified": "{fake.last_modified}", "controls": {{}}, "msInfo": {{}}}}')
        assert (await window.request).startswith('{"lastModified"')


async def test_m2_a_whole_cipher_fenc_reply_inside_the_window_answers_its_command(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A whole-cipher ``fenc`` reply in the file window is that command's reply, never the file (P.7c item 1).

    A real Miniserver encrypts an ``fenc`` reply as one base64 cipher of the
    whole envelope ([O] LC-R.2a-1), so the body carries no ``{"LL"`` prefix. The
    window took every such body for the file, the secured command timed out and
    the download failed the pass. Here the cipher carries a real ``getvisusalt``
    answer: decrypted with the session key and routed to that command, the
    secured command goes on to its own encrypted write, and the window stays
    open for the real file.
    """
    async with asyncio.timeout(LIMIT):
        fake: FakeMiniserver = await fake_factory(spec_config(fenc_whole_reply=True))
        client = make_client(fake, http, command_timeout=2.0)
        clients.append(client)
        await client.connect()
        key = client._artifacts.session_key
        assert key is not None
        fake.inject(Fault.STALL)  # nothing is answered from here: the test delivers every reply itself
        window = _FileWindow(client)
        await window.open()
        secured = asyncio.create_task(
            client.secured_command(Command(uuid=SECURED_ACTION_UUID, action="on"), fake.config.visu_code)
        )
        await eventually(lambda: any(entry.word == "getvisusalt" for entry in client._router._outstanding))
        whole = _whole_fenc_answer(f"jdev/sps/getvisusalt/{USER}", _SALT_OBJECT)
        await window.deliver(base64.b64encode(key.aes_encrypt(whole)).decode())
        # The salt was read and accepted, so the secured command put its own encrypted
        # write on the socket. The cipher is not the file, and the window stays open.
        await eventually(lambda: any(entry.word == "ios" for entry in client._router._outstanding))
        assert not window.request.done()
        await window.deliver(_structure_text(fake.last_modified))
        assert json.loads(await window.request)["lastModified"] == fake.last_modified
        outcome = await asyncio.wait_for(asyncio.gather(secured, return_exceptions=True), LIMIT)
        # The write itself is never answered: the stalled fake holds it.
        assert isinstance(outcome[0], LoxoneTimeoutError)


async def test_p7c_a_file_body_carrying_an_ll_key_never_becomes_the_structure() -> None:
    """A body that parses with the announced marker but carries an ``LL`` key is no file (P.7b minor 3).

    The guard is read once the body has parsed, so only a valid document can
    reach it: a structure-shaped body with an extra ``LL`` key and the
    announced marker is refused like a mismatching one. Parsing a document off
    the loop takes a worker thread, so this needs no fake.
    """
    document = default_structure()
    marker = document["lastModified"]
    assert isinstance(marker, str)
    document["LL"] = {"control": "x"}
    assert await session_module._parse_matching(json.dumps(document), marker) is None
    clean = default_structure()
    matched = await session_module._parse_matching(json.dumps(clean), marker)
    assert matched is not None
    assert matched[1].last_modified == marker


async def test_p7c_a_cipher_this_session_cannot_read_never_becomes_the_structure(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A cipher this session cannot read goes to the file step as it always has, and fails it at once (P.7c item 1).

    The window tries a body that opens no ``{`` as a whole cipher, but with no
    ``fenc`` command outstanding there is nothing to decrypt it for, so the
    body reaches the file waiter unchanged — the ``c2a4264`` path, not a drop.
    The request then completes with that text, ``_parse_matching`` refuses it
    off the loop (it is no document and carries no announced marker), and
    ``_load_structure`` fails the pass at once instead of waiting out
    ``FILE_TIMEOUT``. What this test pins is that the body is not dropped as
    unsolicited: that reading — P.7c's own docstring, corrected in P.7d —
    would leave the download to time out.
    """
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        fake.inject(Fault.STALL)  # no answer reaches the socket: the waiter is held open by the fake
        window = _FileWindow(client)
        await window.open()
        cipher = "bm90IGEgY2lwaGVyIG9mIHRoaXMgc2Vzc2lvbiBhdCBhbGw="
        delivered = await window.deliver(cipher)
        assert [type(message).__name__ for message in delivered] == ["TextReply"]  # the pump did see it
        await asyncio.sleep(0)  # the request task resumes on the waiter ``deliver`` settled
        assert window.request.done()  # the cipher is the file step's answer, exactly as on c2a4264
        assert await window.request == cipher
        assert await session_module._parse_matching(cipher, fake.last_modified) is None  # and it fails at once


# ---------------------------------------------------------------- M7: the kill takes the lock and reports


async def test_m7_a_kill_under_the_auth_lock_sends_the_kill_and_reports(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """The kill runs inside the lock a refresh holds: it waits, sends ``killtoken`` and reports ``True``."""
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        issued = client.token
        assert issued is not None
        started = asyncio.Event()
        real = AuthMachine.request_kill

        def watched(machine: AuthMachine, now: Any) -> list[Any]:
            started.set()
            return real(machine, now)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(AuthMachine, "request_kill", watched)
            async with client._auth_lock:  # a refresh holds the lock
                kill = asyncio.create_task(client.kill_token())
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                assert not kill.done()
                assert not started.is_set()  # requested only once the lock is free (review M7)
            assert await kill is True
        assert "jdev/sys/killtoken" in _routes(fake)
        assert issued.token in fake.revoked_tokens
        assert client.token is None


async def test_m7_a_kill_without_a_socket_forgets_the_token_and_reports(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """No socket to carry the kill: the token is forgotten locally, and a later connect() does not present it."""
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()  # stops right after the structure: no keepalive, no watchdog
        issued = client.token
        assert issued is not None
        mark = len(fake.sent)
        fake.inject(Fault.DROP_TCP)  # the kill's own command meets a dead socket: the machine keeps AUTHENTICATED
        assert await client.kill_token() is False
        assert client.token is None  # never presented as revoked while the machine still held it
        assert "jdev/sys/killtoken" not in _routes(fake)
        assert "jdev/sys/killtoken" not in [sent.route for sent in fake.sent[mark:]]
        sent = len(fake.sent)
        await client.connect()  # a session whose machine was forgotten logs in anew, never with the old token
        routes = [item.route for item in fake.sent[sent:] if item.route != "keepalive"]
        assert "authwithtoken" not in routes
        assert "jdev/sys/getjwt" in routes
        assert fake.issued_tokens[-1] != issued.token
        assert client.token is not None
        assert client.token.token != issued.token
        await client.close()


# ---------------------------------------------------------------- M8: the back-off resets after a minimum time


async def _next_delay(live: Any, previous: float | None) -> float:
    """Wait until the supervisor decided a delay different from ``previous`` and sleeps it; return it."""
    await eventually(lambda: _sleeping_now(live) and live.client._supervisor.next_delay != previous)
    return cast("float", live.client._supervisor.next_delay)


def _sleeping_now(live: Any) -> bool:
    """Whether the supervisor is asleep on a delay it just decided."""
    delay = live.client._supervisor.next_delay
    return delay is not None and live.sleeping(delay)


async def _flap(fake: FakeMiniserver, live: Any, times: int, *, stay: float) -> list[float]:
    """End ``times`` passes right after CONNECTED; return the delay each one decided."""
    delays: list[float] = []
    previous = live.client._supervisor.next_delay
    for _ in range(times):
        fake.inject(Fault.CLOSE_1011)
        delay = await _next_delay(live, previous)
        delays.append(delay)
        previous = delay
        await live.clock.advance(max(delay, stay))  # the back-off, and the pass stays up for ``stay``
        await live.connected()
    return delays


async def test_m8_a_flapping_pass_never_resets_the_schedule(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A pass that drops right after CONNECTED keeps advancing the schedule (no one login per second)."""
    async with asyncio.timeout(LIMIT * 8):
        live = await start_live(fake, http, clients)
        delays = await _flap(fake, live, 4, stay=1.0)
        expected = [min(300.0, 2.0**attempt) * FACTOR for attempt in range(4)]
        assert delays == pytest.approx(expected)
        await finish(live)


async def test_m8_a_pass_that_stayed_connected_resets_the_schedule(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A pass connected for at least the minimum time ends the outage: the next delay starts over."""
    async with asyncio.timeout(LIMIT * 8):
        live = await start_live(fake, http, clients)
        await _flap(fake, live, 2, stay=1.0)  # the schedule has advanced
        await live.clock.advance(tuning.BACKOFF_RESET_MIN_SECONDS)  # this pass has been up long enough
        previous = live.client._supervisor.next_delay
        fake.inject(Fault.CLOSE_1011)
        assert await _next_delay(live, previous) == pytest.approx(1.0 * FACTOR)
        await live.clock.advance(1.0 * FACTOR)
        await live.connected()
        await finish(live)


# ---------------------------------------------------------------- m2: the ANNOUNCED marker (P.7b item 1)


class RecordingStore:
    """A structure store that records every save (the CG-G10-3 seam)."""

    def __init__(self) -> None:
        self.saved: list[tuple[bytes, str]] = []

    async def load(self) -> tuple[bytes, str] | None:
        return None

    async def save(self, body: bytes, last_modified: str) -> None:
        self.saved.append((body, last_modified))


#: A marker the version token never announces: the file the fake serves carries it instead.
DOWNLOADED_MARKER = "2030-03-03 03:03:03"


def _structure_text(marker: str, **extra: Any) -> str:
    """Return the default structure as text, with ``marker`` as its own ``lastModified``."""
    document = default_structure()
    document["lastModified"] = marker
    document.update(extra)
    return json.dumps(document)


async def test_m2_a_file_with_another_marker_than_announced_fails_the_first_pass(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """The file is compared with the version token's marker, never with its own (transport §3.4)."""
    async with asyncio.timeout(LIMIT):
        fake: FakeMiniserver = await fake_factory(spec_config(structure_text=_structure_text(DOWNLOADED_MARKER)))
        assert fake.last_modified != DOWNLOADED_MARKER  # the version token announces the default marker
        store = RecordingStore()
        client = make_client(fake, http, structure_store=store)
        clients.append(client)
        with pytest.raises(LoxoneConnectionError) as caught:
            await client.connect()
        assert not isinstance(caught.value, LoxoneTimeoutError)
        assert store.saved == []  # never saved under the announced marker
        with pytest.raises(LoxoneConnectionError):
            _ = client.structure


async def test_m2_a_live_recheck_never_applies_a_file_with_another_marker(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """On a live re-check a mismatching file ends the pass: nothing applied, saved or announced."""
    async with asyncio.timeout(LIMIT * 4):
        structure = default_structure()
        structure["globalStates"] = {"modifications": MODIFICATIONS_UUID}
        states = {**default_states(), MODIFICATIONS_UUID: 0.0}
        fake: FakeMiniserver = await fake_factory(spec_config(structure=structure, states=states))
        store = RecordingStore()
        live = await start_live(fake, http, clients, structure_store=store)
        applied = live.client.structure
        saved_before = list(store.saved)
        document = fake.config.resolved_structure()
        document["lastModified"] = DOWNLOADED_MARKER
        fake.config.structure_text = json.dumps(document)
        fake.set_last_modified("2026-02-02T02:02:02")  # the announced marker differs from the file's own
        mark = live.mark()
        fake.push(MODIFICATIONS_UUID, 1.0)
        await eventually(lambda: live.client.state is not ConnectionState.CONNECTED)  # the pass ended on it
        assert "data" in live.routes_since(mark)
        assert live.client.structure is applied
        assert store.saved == saved_before
        await live.client._barrier()
        assert ("structure_changed",) not in live.seen
        await finish(live)


# ---------------------------------------------------------------- m2: one decode, off the loop (P.7b item 4)


def _count_decodes(monkeypatch: pytest.MonkeyPatch, needle: str) -> list[bool]:
    """Record, for every ``json.loads`` of a text holding ``needle``, whether it ran on the loop's thread."""
    loop_thread = threading.get_ident()
    real = json.loads
    seen: list[bool] = []

    def counting(text: Any, *args: Any, **kwargs: Any) -> Any:
        probe = text if isinstance(text, str) else bytes(text).decode(errors="replace")
        if needle in probe:
            seen.append(threading.get_ident() == loop_thread)
        return real(text, *args, **kwargs)

    monkeypatch.setattr(json, "loads", counting)
    return seen


async def test_m2_the_downloaded_structure_is_decoded_once_and_off_the_loop(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """One JSON decode of the file per download, in the worker thread: the pump never decodes it (review m2)."""
    async with asyncio.timeout(LIMIT):
        needle = "decode-once-needle"
        text = _structure_text(default_structure()["lastModified"], decodeProbe=needle)
        fake: FakeMiniserver = await fake_factory(spec_config(structure_text=text))
        client = make_client(fake, http)
        clients.append(client)
        on_loop = _count_decodes(monkeypatch, needle)
        await client.connect()
        assert client.structure.last_modified == fake.last_modified
        assert on_loop == [False]  # exactly one decode, and not on the event loop's thread


@pytest.mark.parametrize(
    "shape",
    ["bom", "capital-last-modified", "leading-whitespace"],
)
async def test_m2_every_structure_shape_the_parser_reads_still_loads(
    shape: str, fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """The file answer accepts what the structure parser accepts (SR-1.9, SR-1.11): no second, narrower gate."""
    async with asyncio.timeout(LIMIT):
        marker = default_structure()["lastModified"]
        document = default_structure()
        if shape == "capital-last-modified":
            del document["lastModified"]
            document["LastModified"] = marker
        text = json.dumps(document)
        if shape == "bom":
            text = "﻿" + text
        elif shape == "leading-whitespace":
            text = "\n  " + text
        fake: FakeMiniserver = await fake_factory(spec_config(structure_text=text))
        assert fake.last_modified == marker
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        assert client.structure.last_modified == marker
        assert len(client.structure.controls) > 0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"LL": {"control": "x", "value": "", "Code": "200"}}', True),
        ('  {"LL": {"control": "x", "value": "", "Code": "200"}}', True),
        ('{"lastModified": "1", "LL": {}}', False),
        ('{"lastModified": "1"}', False),
        ("﻿{}", False),
        ("not json", False),
    ],
    ids=["envelope", "envelope-after-whitespace", "ll-key-not-first", "structure", "bom", "unparsable"],
)
def test_m2_ll_envelope_prefix_is_the_cheap_test(text: str, *, expected: bool) -> None:
    """The pump's one envelope test reads a prefix, never the body (transport §3.4)."""
    assert ll_envelope_prefix(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"lastModified": "1", "controls": {}}', True),
        ('  {"lastModified": "1"}', True),
        ("\ufeff{}", True),
        ('{"LL": {"control": "x", "value": "", "Code": "200"}}', True),
        ("MZ+dGhpcyBpcyBvbmUgYmFzZTY0IGNpcGhlci8=", False),
        ("not json", False),
        ("", False),
        ("[1, 2]", False),
    ],
    ids=["structure", "whitespace", "bom", "envelope", "cipher", "text", "empty", "array"],
)
def test_m2_opens_a_document_reads_the_prefix(text: str, *, expected: bool) -> None:
    """A body opens a document when its first character, past a BOM and whitespace, is ``{`` (P.7c item 1)."""
    assert opens_a_document(text) is expected


@pytest.mark.parametrize(
    ("control", "expected"),
    [
        ("data/LoxAPP3.json", True),
        ("/data/LoxAPP3.json/", True),
        ("DATA/loxapp3.JSON", True),
        ("dev/data/LoxAPP3.json", True),
        ("dev/sps/io/abc/on", False),
        ("data/LoxAPP3.jsonx", False),
        ("", False),
    ],
    ids=["echo", "slashes", "case", "prefixed-echo", "other-command", "other-path", "empty"],
)
def test_m2_refuses_file_request_reads_the_echo(control: str, *, expected: bool) -> None:
    """An envelope echoing the file request is its refusal; any other envelope is not (transport §3.4)."""
    assert refuses_file_request(control, CONTROL_FILE) is expected


# ---------------------------------------------------------------- m2: a real late reply in the window (P.7b item 9)


async def test_m2_a_timed_out_commands_late_reply_never_answers_the_file_request(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A command that really timed out answers late inside the file window: not the file, not the other command.

    The fake answers one socket's commands in order, so a late reply can only
    land inside the window when the test delivers it through the real pump
    (``_FileWindow``); the timeout itself is the client's own (``command_timeout``).
    A second command outstanding in the same window still gets its own reply.
    """
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http, command_timeout=0.5)
        clients.append(client)
        await client.connect()
        fake.inject(Fault.STALL)  # nothing is answered from here: the test delivers every reply itself
        with pytest.raises(LoxoneTimeoutError):
            await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))  # a real timeout
        window = _FileWindow(client)
        await window.open()
        matched = asyncio.create_task(client.command(Command(uuid=DIMMER_UUID, action="50")))
        await eventually(lambda: any(entry.key == f"io:{DIMMER_UUID}" for entry in client._router._outstanding))
        late = f'{{"LL": {{"control": "dev/sps/io/{SWITCH_ACTION_UUID}/on", "value": "1", "Code": "200"}}}}'
        await window.deliver(late)
        assert not window.request.done()  # the late reply is not the file
        assert not matched.done()  # nor the reply of the other command (another key)
        await window.deliver(f'{{"LL": {{"control": "dev/sps/io/{DIMMER_UUID}/50", "value": "50", "Code": "200"}}}}')
        result = await matched  # matched inside the window, routed to its own command
        assert result is not None
        assert not window.request.done()
        await window.deliver(_structure_text(fake.last_modified))
        assert json.loads(await window.request)["lastModified"] == fake.last_modified


@pytest.mark.parametrize(("stay", "resets"), [(59.0, False), (61.0, True)], ids=["below-minimum", "above-minimum"])
async def test_m8_the_connected_time_ends_before_the_teardown(  # noqa: PLR0913 - the fixtures and the two parameters
    stay: float,
    *,
    resets: bool,
    fake: FakeMiniserver,
    http: aiohttp.ClientSession,
    clients: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A slow websocket close is not connected time: 59 s up plus a 2 s close never resets (P.7b item 6)."""
    async with asyncio.timeout(LIMIT * 8):
        live = await start_live(fake, http, clients)
        real_close = WebsocketChannel.close

        async def slow_close(channel: WebsocketChannel) -> None:
            live.clock._t += 2.0  # the close handshake takes two seconds on the session's clock
            await real_close(channel)

        monkeypatch.setattr(WebsocketChannel, "close", slow_close)
        await _flap(fake, live, 2, stay=1.0)  # the schedule has advanced twice
        await live.clock.advance(stay)  # this pass stays up for ``stay`` seconds, then drops
        previous = live.client._supervisor.next_delay
        fake.inject(Fault.CLOSE_1011)
        expected = 1.0 * FACTOR if resets else 4.0 * FACTOR
        assert await _next_delay(live, previous) == pytest.approx(expected)
        await live.clock.advance(expected)
        await live.connected()
        await finish(live)


# ---------------------------------------------------------------- M7: the kill reports what it saw (P.7b items 2-3)


def _record_lock(monkeypatch: pytest.MonkeyPatch, client: MiniserverClient, name: str) -> list[bool]:
    """Record, at every call of the auth machine's ``name`` input, whether ``_auth_lock`` was held."""
    held: list[bool] = []
    real = getattr(AuthMachine, name)

    def watched(machine: AuthMachine, *args: Any, **kwargs: Any) -> Any:
        held.append(client._auth_lock.locked())
        return real(machine, *args, **kwargs)

    monkeypatch.setattr(AuthMachine, name, watched)
    return held


def _gate(fake: FakeMiniserver, prefix: str) -> asyncio.Event:
    """Hold the fake's answer to commands starting with ``prefix`` until the returned event is set."""
    release = asyncio.Event()

    async def held(command: str, args: tuple[str, ...], device: Any) -> None:
        del command, args, device
        await release.wait()  # the core answer follows (testing §5.4)

    fake.add_handler(prefix, held)
    return release


async def test_m7_a_kill_waits_for_a_running_refresh_and_kills_the_refreshed_token(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real refresh holds the machine: the kill waits, then removes the token the refresh issued."""
    async with asyncio.timeout(LIMIT):
        clock = ManualClock()
        client = make_client(fake, http, clock=clock)
        clients.append(client)
        tokens: list[str] = []
        client.subscribe_events(
            lambda event: tokens.append(event.token.token) if isinstance(event, TokenChanged) else None
        )
        await client.connect()
        await client.start_updates()
        ticks = _record_lock(monkeypatch, client, "on_tick")
        release = _gate(fake, "jdev/sys/refreshjwt")
        await clock.jump_wall(14 * 24 * 3600.0)  # past the refresh point
        await eventually(lambda: "jdev/sys/refreshjwt" in _routes(fake))
        kill = asyncio.create_task(client.kill_token())
        await settle()
        assert not kill.done()  # the refresh holds the machine
        assert "jdev/sys/killtoken" not in _routes(fake)
        release.set()
        assert await kill is True
        await client._barrier()
        assert len(tokens) == 2  # the refresh finished first and issued the second token
        assert tokens[-1] in fake.revoked_tokens  # the kill removed the refreshed token
        assert tokens[0] not in fake.revoked_tokens
        assert client.token is None
        assert ticks
        assert all(ticks)  # every tick was read under the auth lock


@pytest.mark.parametrize("ending", [Fault.CLOSE_1011, Fault.GARBAGE_HEADER], ids=["close-1011", "no-close-code"])
async def test_m7_a_kill_before_the_next_pass_authenticated_sends_nothing(
    ending: Fault,
    fake: FakeMiniserver,
    http: aiohttp.ClientSession,
    clients: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Between a new socket and its key exchange the kill carries nothing; the pass then logs in anew.

    An ending without a close code (a lost stream) leaves the machine
    ``AUTHENTICATED``: only the pass binding keeps the kill off the new socket.
    """
    async with asyncio.timeout(LIMIT * 4):
        live = await start_live(fake, http, clients)
        client = live.client
        starts = _record_lock(monkeypatch, client, "start")
        paused = asyncio.Event()
        resume = asyncio.Event()
        real = MiniserverClient._authenticate

        async def held(self: MiniserverClient) -> None:
            paused.set()
            await resume.wait()  # the new socket is open; its key exchange waits
            await real(self)

        monkeypatch.setattr(MiniserverClient, "_authenticate", held)
        await live.end_pass_with(ending)
        mark = live.mark()
        await live.back_off(1 * FACTOR)
        await eventually(paused.is_set)
        assert await client.kill_token() is False  # nothing was sent: no authenticated pass
        assert live.routes_since(mark) == []  # no getkey on a socket before its key exchange
        assert client.token is None
        resume.set()
        await live.connected()
        routes = live.routes_since(mark)
        assert "jdev/sys/killtoken" not in routes
        assert "jdev/sys/getjwt" in routes  # the forgotten token is never presented again
        assert "authwithtoken" not in [route.rsplit("/", 1)[-1] for route in routes]
        assert starts == [True]  # the pass started the machine under the auth lock
        await finish(live)


async def test_m7_a_pass_ending_mid_kill_frees_the_lock_for_the_next_pass(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The kill holds the lock on its key reply; the pass ends; the kill fails and the next pass proceeds."""
    async with asyncio.timeout(LIMIT * 4):
        live = await start_live(fake, http, clients)
        client = live.client
        starts = _record_lock(monkeypatch, client, "start")
        fake.add_handler("jdev/sys/getkey2", lambda *_: None)  # the password login's key is not held
        release = _gate(fake, "jdev/sys/getkey")
        mark = live.mark()
        kill = asyncio.create_task(client.kill_token())
        await eventually(lambda: "jdev/sys/getkey" in live.routes_since(mark))
        assert client._auth_lock.locked()
        fake.inject(Fault.CLOSE_1011)  # the pass ends while the kill waits for its key
        assert await kill is False
        assert client.token is None
        release.set()
        await live.back_off(1 * FACTOR)
        await live.connected()  # no deadlock: the next pass took the lock the kill released
        routes = live.routes_since(mark)
        assert "jdev/sys/killtoken" not in routes
        assert "jdev/sys/getjwt" in routes
        assert starts == [True]
        await finish(live)


async def test_m7_a_second_kill_sends_nothing_and_reports_false(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A machine with no token left carries no kill: ``False``, and no command at all."""
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        assert await client.kill_token() is True
        mark = len(fake.sent)
        assert await client.kill_token() is False
        assert _ws_routes(fake, mark) == []


async def test_m7_a_refused_kill_reports_false_and_forgets_the_token(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """``killtoken`` answered with another code than 200 is no acknowledgement (auth §4.8)."""
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        issued = client.token
        assert issued is not None
        fake.inject(Fault.LL_CODE_503, route="jdev/sys/killtoken")
        assert await client.kill_token() is False
        assert "jdev/sys/killtoken" in _routes(fake)  # it was sent, and refused
        assert issued.token not in fake.revoked_tokens
        assert client.token is None


class _KillConnection:
    """The fake's one open websocket, wrapped so that the test writes one frame in the fake's place.

    The frame matching ``predicate`` (the fake's answer to the command under
    test) is held back; ``write`` sends the test's own body instead, so the
    client reads a body the fake never built, over the real socket and through
    the real pump. Every other frame goes out unchanged.
    """

    def __init__(self, fake: FakeMiniserver, predicate: Callable[[str], bool]) -> None:
        connections = list(fake._open)
        assert len(connections) == 1
        self.written = asyncio.Event()
        self._predicate = predicate
        self._socket = connections[0].ws
        self._send = self._socket.send_str
        self._socket.send_str = self._write_instead  # type: ignore[method-assign, assignment]

    async def _write_instead(self, text: str) -> None:
        if not self.written.is_set() and self._predicate(text):
            self.written.set()  # the answer under test is written by the test instead
            return
        await self._send(text)

    async def write(self, body: str) -> None:
        """Send ``body`` as one websocket text message, in the fake's place."""
        await self._send(body)

    def release(self) -> None:
        """Hand the socket back: every later frame goes out as it comes."""
        self._socket.send_str = self._send  # type: ignore[method-assign]


def _is_kill_answer(text: str) -> bool:
    """Whether ``text`` is the fake's answer to ``killtoken`` (its envelope echoes the control)."""
    return '"LL"' in text and "killtoken" in text


async def _kill_reports(client: MiniserverClient, fake: FakeMiniserver, body: str) -> bool:
    """Report what ``kill_token()`` returns when the fake's ``killtoken`` answer is replaced by ``body``."""
    mark = len(fake.sent)
    socket = _KillConnection(fake, _is_kill_answer)
    try:
        kill = asyncio.create_task(client.kill_token())
        await asyncio.wait_for(socket.written.wait(), LIMIT)  # the kill went out; its answer is the test's
        await eventually(lambda: "jdev/sys/killtoken" in [sent.route for sent in fake.sent[mark:]])
        await socket.write(body)
        return await asyncio.wait_for(kill, LIMIT)
    finally:
        socket.release()


async def test_m7_a_kill_answered_without_an_envelope_is_no_acknowledgement(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A body without an envelope answering ``killtoken`` reports ``False``: only an LL code acknowledges (P.7c item 2).

    The pump routes an envelope-less reply to the oldest outstanding command, so
    a JSON document with no code reaches the kill as the answer to its
    ``killtoken``. Here the fake's own answer to that command is replaced by one,
    on the wire and through the real pump. ``_code_of`` reads a body without a
    code as ``200``; that default is no acknowledgement, so the kill reports
    ``False`` and still forgets the token.
    """
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        issued = client.token
        assert issued is not None
        mark = len(fake.sent)
        socket = _KillConnection(fake, _is_kill_answer)
        try:
            kill = asyncio.create_task(client.kill_token())
            await asyncio.wait_for(socket.written.wait(), LIMIT)  # the kill went out; its answer is the test's
            await eventually(lambda: "jdev/sys/killtoken" in [sent.route for sent in fake.sent[mark:]])
            await socket.write('{"probe": "not an acknowledgement"}')
            assert await asyncio.wait_for(kill, LIMIT) is False
        finally:
            socket.release()
        assert client.token is None  # the token is forgotten either way


async def test_m7_a_kill_answered_by_an_ll_reply_without_code_is_no_acknowledgement(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """An ``LL`` object whose envelope carries no code is no acknowledgement: the kill reports ``False`` (P.7c item 2).

    The reviewer's probe (b2) shape. ``parse_ll`` reads an envelope with a
    control and no ``Code``/``code`` key as an ``LLResponse`` whose code is
    ``0`` (§6.7: a present control makes it decidable) — not, as the P.7c
    report claimed, as a bare JSON object; the sibling test above delivers a
    body that really is one. Code ``0`` is no acknowledgement, so the kill
    reports ``False`` and still forgets the token. Reverting the guard does
    not change this shape's answer; the sibling test below is the one that
    pins the guard.
    """
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        assert client.token is not None
        body = '{"LL": {"control": "jdev/sys/killtoken", "value": ""}}'
        reply = parse_ll(body)
        assert isinstance(reply, LLResponse)
        assert reply.code == 0  # no code field: the envelope's code is zero, not 200
        assert await _kill_reports(client, fake, body) is False
        assert client.token is None  # the token is forgotten either way


async def test_m7_a_kill_answered_by_ll_keyed_bare_json_is_no_acknowledgement(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A body carrying an ``LL`` key but no envelope is no acknowledgement: only the LL guard reads that (P.7c item 2).

    ``parse_ll`` reads a document whose ``LL`` value is not an object as bare
    JSON (§6.3), and ``_code_of`` reads every bare body as ``200`` — so this
    is the shape in which ``isinstance(reply, LLResponse)`` is the whole
    answer: without it the kill reports an acknowledgement it never had.
    """
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        assert client.token is not None
        body = '{"LL": null, "control": "jdev/sys/killtoken"}'
        bare = parse_ll(body)
        assert isinstance(bare, BareJson)  # no usable envelope: the router settles it on the oldest entry
        assert session_module._code_of(bare) == 200  # the reading the guard has to overrule
        assert await _kill_reports(client, fake, body) is False
        assert client.token is None  # the token is forgotten either way


async def test_m7_a_kill_before_connect_forgets_the_constructor_token(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """No pass, no kill: the token handed to the constructor is forgotten and never presented."""
    async with asyncio.timeout(LIMIT):
        seed = make_client(fake, http)
        await seed.connect()
        stored = seed.token
        assert stored is not None
        await seed.close()
        client = make_client(fake, http, token=stored)
        clients.append(client)
        assert await client.kill_token() is False
        assert client.token is None
        mark = len(fake.sent)
        await client.connect()
        routes = _ws_routes(fake, mark)
        assert "jdev/sys/getjwt" in routes  # a password login, never the forgotten token
        assert not any(route.endswith("authwithtoken") for route in routes)
