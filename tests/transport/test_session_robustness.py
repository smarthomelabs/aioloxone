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
* **m2** — during a file request, only a structure-shaped body answers it; a
  timed-out command's late LL reply never becomes the structure (transport
  §3.4, §4.2);
* **M7** — ``kill_token()`` takes the auth lock, forgets a token it could not
  send a kill for, and reports whether the entry is gone (transport §8.2);
* **M8** — the back-off resets only after a pass stayed connected for a minimum
  time (transport §7.3).
"""

# ruff: noqa: SLF001 - a few tests read the client's counters and the supervisor's schedule

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, cast

import aiohttp
import pytest

from aioloxone.contract import ConnectionState
from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol.messages import TextReply
from aioloxone.structure import parse_structure
from aioloxone.testing import FakeMiniserver, Fault, default_structure
from aioloxone.transport import MiniserverClient, tuning
from aioloxone.transport import session as session_module
from aioloxone.transport.rules import structure_answer_marker

from .conftest import (
    FACTOR,
    eventually,
    finish,
    make_client,
    spec_config,
    start_live,
)

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")

#: Every awaited body runs under this bound, so a regression fails instead of hanging.
LIMIT = 10.0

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


# ---------------------------------------------------------------- M4: the frame bound is sized for the file


async def test_m4_a_structure_above_the_old_bound_loads(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """A structure file over 5 MiB (the old bound) is a valid answer now."""
    async with asyncio.timeout(LIMIT * 3):
        body = _padded_structure(OLD_BOUND + 64 * 1024)
        fake: FakeMiniserver = await fake_factory(spec_config(structure_text=body))
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        assert client.structure.last_modified == fake.last_modified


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


# ---------------------------------------------------------------- m2: only a structure-shaped body answers


class _FileReplyProbe:
    """Drive the pump's file window directly: a text body arrives while a file request is outstanding."""

    def __init__(self, client: MiniserverClient) -> None:
        self.client = client
        self.waiter: asyncio.Future[str] = asyncio.get_running_loop().create_future()

    async def answer(self, text: str) -> None:
        self.client._file_waiter = self.waiter
        try:
            await self.client._handle_message(TextReply(text=text))
        finally:
            self.client._file_waiter = None


async def test_m2_a_late_missed_reply_never_becomes_the_structure(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """An LL reply nobody waits for does not answer the file request; a structure-shaped body does."""
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        probe = _FileReplyProbe(client)
        await probe.answer('{"LL": {"control": "dev/sps/io/abc/on", "value": "0", "Code": "200"}}')
        assert not probe.waiter.done()  # a late reply of a timed-out command is not the file
        await probe.answer(f'{{"lastModified": "{fake.last_modified}", "controls": {{}}, "msInfo": {{}}}}')
        assert probe.waiter.done()
        assert "lastModified" in probe.waiter.result()


@pytest.mark.parametrize(
    ("text", "marker"),
    [
        ('{"lastModified": "1", "msInfo": {}}', "1"),
        ('{"controls": {}}', None),
        ('{"LL": {"control": "", "value": "x", "Code": "200"}}', None),
        ("not json", None),
    ],
    ids=["structure", "no-marker", "ll-envelope", "unparsable"],
)
def test_m2_structure_answer_marker_is_the_one_rule(text: str, marker: str | None) -> None:
    """One pure helper decides what answers a file request (§3.4); these vectors pin the four shapes."""
    assert structure_answer_marker(text) == marker


# ---------------------------------------------------------------- M7: the kill takes the lock and reports


async def test_m7_a_kill_while_a_refresh_is_in_flight_is_not_a_false_success(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Kill during a refresh waits for the auth lock, sends the kill and reports it."""
    async with asyncio.timeout(LIMIT):
        client = make_client(fake, http)
        clients.append(client)
        await client.connect()
        issued = client.token
        assert issued is not None
        async with client._auth_lock:  # a refresh holds the lock
            kill = asyncio.create_task(client.kill_token())
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            assert not kill.done()
        assert await kill is True
        assert "jdev/sys/killtoken" in _routes(fake)
        assert issued.token in fake.revoked_tokens
        assert client.token is None


async def test_m7_a_kill_without_a_socket_forgets_the_token_and_reports(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """No socket to carry the kill: the token is forgotten locally and the result says it was not sent."""
    async with asyncio.timeout(LIMIT):
        live = await start_live(fake, http, clients)
        issued = live.client.token
        assert issued is not None
        fake.inject(Fault.NO_REPLIES)
        await live.clock.advance(tuning.KEEPALIVE_INTERVAL * 4)  # the watchdog ends the pass: no close code
        await eventually(lambda: live.client.state is ConnectionState.RECONNECTING)
        assert live.client.token is not None  # auth §8.3: a lost pass keeps the stored token
        result = await live.client.kill_token()  # the machine still holds it; there is no open socket for a pass
        assert result is False
        assert live.client.token is None  # never presented as revoked while the machine still held it
        assert "jdev/sys/killtoken" not in _routes(fake)
        assert issued.token not in fake.revoked_tokens
        await finish(live)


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
