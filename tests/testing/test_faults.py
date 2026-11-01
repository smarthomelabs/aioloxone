"""Every :class:`~aioloxone.testing.Fault` member, seen from the wire.

A fault is only worth having if the client-side symptom is what the real
Miniserver produces, so each test asserts on what the *decoder* and the socket
show, not on the fake's internals: which close code arrived, whether the
frame decoder errored, whether the command still landed in ``sent``.

The negative cases use :meth:`Driver.is_silent` (a quarter of a second on
loopback is a long time), so the whole module runs in about a second.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

import aiohttp
import pytest

from aioloxone.contract import OutOfService
from aioloxone.protocol import commands
from aioloxone.protocol.ll import LLResponse
from aioloxone.protocol.messages import KeepaliveReply, TextTable, ValueTable
from aioloxone.testing import Fault

from .harness import Driver, DriverError, DriverFactory

if TYPE_CHECKING:
    from aioloxone.testing import FakeMiniserver, FakeMiniserverFactory


#: [D R4 §2.8] the codes the server answers with right after the upgrade.
_CLOSE_AT_OPEN = [(Fault.CLOSE_4003, 4003), (Fault.CLOSE_4006, 4006)]

#: [D R4 §2.8] the codes that end an established command socket.
_CLOSE_ON_COMMAND = [
    (Fault.CLOSE_4004, 4004),
    (Fault.CLOSE_4005, 4005),
    (Fault.CLOSE_4007, 4007),
    (Fault.CLOSE_4008, 4008),
    (Fault.CLOSE_1011, 1011),
    (Fault.CLOSE_1000, 1000),
]


@pytest.mark.parametrize(("fault", "code"), _CLOSE_AT_OPEN)
async def test_close_at_open_ends_the_socket_before_any_command(
    fake_miniserver: FakeMiniserver,
    driver_factory: DriverFactory,
    fault: Fault,
    code: int,
) -> None:
    """4003/4006 are fatal: the socket is over before the first frame."""
    fake_miniserver.inject(fault)
    client = await driver_factory.create(fake_miniserver)
    assert await client.wait_closed(1.0) is True
    assert client.ws.close_code == code
    assert fake_miniserver.sent == ()  # nothing was ever served on it


@pytest.mark.parametrize(("fault", "code"), _CLOSE_ON_COMMAND)
async def test_close_on_command_ends_an_authenticated_socket(
    connected_driver: Driver,
    fault: Fault,
    code: int,
) -> None:
    """The command is swallowed by the close: no reply, and the code is the point."""
    connected_driver.fake.inject(fault)
    with pytest.raises(DriverError):
        await connected_driver.send(commands.loxappversion3())
    assert connected_driver.ws.close_code == code


async def test_close_code_takes_an_arbitrary_code(connected_driver: Driver) -> None:
    """``inject(Fault.CLOSE_CODE, code=…)`` covers a code the enum has not got."""
    connected_driver.fake.inject(Fault.CLOSE_CODE, code=4444)
    with pytest.raises(DriverError):
        await connected_driver.send(commands.loxappversion3())
    assert connected_driver.ws.close_code == 4444


async def test_drop_tcp_leaves_no_close_frame(connected_driver: Driver) -> None:
    """The half-open case A.7 must tell apart from a polite close: code 1006."""
    connected_driver.fake.inject(Fault.DROP_TCP)
    with pytest.raises(DriverError):
        await connected_driver.send(commands.loxappversion3())
    assert await connected_driver.wait_closed(1.0) is True
    assert connected_driver.ws.close_code == 1006  # CLOSE_ABNORMAL: no close frame


async def test_stall_silences_the_command_that_arms_it(driver: Driver) -> None:
    """Nothing answers, the socket stays open and the command is never executed.

    ``sent`` is the proof that ``STALL`` fires *before* the command engine: a
    fault that ran the command and then went quiet would look identical to the
    client but leave a different log.
    """
    driver.fake.inject(Fault.STALL)
    await driver.send_now("jdev/sps/home")
    assert await driver.is_silent() is True
    assert driver.ws.closed is False
    assert driver.fake.sent == ()
    reply = await driver.send("jdev/sps/home")  # the arming is spent
    assert isinstance(reply, LLResponse)


async def test_no_replies_runs_the_command_and_swallows_only_the_answer(
    driver: Driver,
) -> None:
    """The other quiet fault: the server did the work and forgot to answer."""
    driver.fake.inject(Fault.NO_REPLIES)
    await driver.send_now("jdev/sps/home")
    assert await driver.is_silent() is True
    assert [record.command for record in driver.fake.sent] == ["jdev/sps/home"]
    assert driver.ws.closed is False


async def test_reply_delay_holds_the_answer(driver: Driver) -> None:
    """A slow answer still answers — and only for the command that armed it."""
    driver.fake.inject(Fault.REPLY_DELAY, seconds=0.2)
    started = monotonic()
    reply = await driver.send("jdev/sps/home")
    elapsed = monotonic() - started
    assert isinstance(reply, LLResponse)
    assert elapsed >= 0.15
    started = monotonic()
    await driver.send("jdev/sps/home")
    assert monotonic() - started < 0.15


async def test_auth_timeout_answers_420_then_closes(driver: Driver) -> None:
    """[D R4 §2.1] the unauthenticated socket is expired with ``420``."""
    driver.fake.inject(Fault.AUTH_TIMEOUT)
    reply = await driver.send(commands.loxappversion3())
    assert isinstance(reply, LLResponse)
    assert reply.code == 420
    assert await driver.wait_closed(1.0) is True


async def test_auth_timeout_does_not_touch_an_authenticated_socket(
    connected_driver: Driver,
) -> None:
    """``420`` is the *authentication* timeout: a logged-in socket is exempt."""
    connected_driver.fake.inject(Fault.AUTH_TIMEOUT)
    reply = await connected_driver.send(commands.loxappversion3())
    assert isinstance(reply, LLResponse)
    assert reply.code == 200
    assert connected_driver.ws.closed is False


async def test_refuse_connections_answers_service_unavailable_n_times(
    fake_miniserver: FakeMiniserver,
    client_session: aiohttp.ClientSession,
) -> None:
    """The no-event-slot-refuses-upgrade case: ``503`` on the upgrade itself."""
    fake_miniserver.inject(Fault.REFUSE_CONNECTIONS, count=2)
    for _ in range(2):
        with pytest.raises(aiohttp.WSServerHandshakeError) as error:
            async with client_session.ws_connect(fake_miniserver.ws_url):
                pass  # pragma: no cover - the upgrade never completes
        assert error.value.status == 503
    async with client_session.ws_connect(fake_miniserver.ws_url) as ws:
        assert ws.closed is False


@pytest.mark.parametrize(("fault", "code"), [(Fault.LL_CODE_503, 503), (Fault.LL_CODE_901, 901)])
async def test_ll_code_faults_answer_a_plain_reply_with_an_error_code(
    connected_driver: Driver,
    fault: Fault,
    code: int,
) -> None:
    """[D] 503 restarting / 901 slots full ride the LL envelope, value ``"0"``."""
    connected_driver.fake.inject(fault)
    reply = await connected_driver.send(commands.loxappversion3())
    assert isinstance(reply, LLResponse)
    assert (reply.code, reply.value) == (code, "0")
    after = await connected_driver.send(commands.loxappversion3())
    assert isinstance(after, LLResponse)
    assert after.code == 200


async def test_invalid_token_code_477_answers_the_next_command(
    connected_driver: Driver,
) -> None:
    """[X lxcommunicator] 477 is how firmware rejects a dead token."""
    connected_driver.fake.inject(Fault.LL_CODE_477)
    reply = await connected_driver.send("authwithtoken/deadbeef/loxone")
    assert isinstance(reply, LLResponse)
    assert reply.code == 477


async def test_out_of_service_header_precedes_the_close(
    driver: Driver,
) -> None:
    """[D v16.0 p. 20] identifier 5, then the server closes the socket."""
    driver.fake.inject(Fault.OUT_OF_SERVICE)
    ack = await driver.send(commands.enablebinstatusupdate())
    assert isinstance(ack, LLResponse)
    assert isinstance(await driver.next_frame(), OutOfService)
    assert await driver.wait_closed(1.0) is True


async def test_estimated_header_is_followed_by_the_exact_one(
    driver: Driver,
) -> None:
    """[D v16.0 p. 20] the estimated header is a hint; each table still arrives once."""
    driver.fake.inject(Fault.ESTIMATED_HEADER)
    _, tables = await driver.enable_status_updates(tables=2)
    assert [type(table) for table in tables] == [ValueTable, TextTable]
    assert driver.protocol_errors == []
    assert await driver.is_silent() is True  # the estimated header sent no extra table


async def test_garbage_header_is_a_protocol_error(driver: Driver) -> None:
    """A header that does not start with ``0x03`` must be refused, not guessed.

    The keepalive is the vehicle: it is the smallest binary message the fake
    sends, so "nothing completes" can only mean the header was rejected.
    """
    driver.fake.inject(Fault.GARBAGE_HEADER)
    await driver.send_now(commands.keepalive())
    assert await driver.is_silent() is True
    assert driver.protocol_errors, "the frame decoder must report the bad header"
    assert isinstance(await driver.keepalive(), KeepaliveReply)  # resynced on the next header


async def test_truncated_body_never_completes_and_the_stream_resyncs(
    driver: Driver,
) -> None:
    """A body shorter than its header announced never completes — and is dropped.

    The decoder resyncs on the next header, so the *following* table still
    arrives and a keepalive still answers: A.7's reconnect decision has to tell
    "this one message never finished" apart from "the socket is dead".
    """
    driver.fake.inject(Fault.TRUNCATED_BODY)
    ack = await driver.send(commands.enablebinstatusupdate())
    assert isinstance(ack, LLResponse)
    table = await driver.next_table()
    assert isinstance(table, TextTable)  # the value table it replaced is gone
    assert [frame for frame in driver.frames if isinstance(frame, ValueTable)] == []
    assert driver.protocol_errors == []  # incomplete is not invalid
    assert isinstance(await driver.keepalive(), KeepaliveReply)


async def test_change_last_modified_moves_the_structure_stamp(
    fake_miniserver: FakeMiniserver,
    client_session: aiohttp.ClientSession,
) -> None:
    """The structure-changed path: one request answers a new ``lastModified``."""
    before = fake_miniserver.last_modified
    fake_miniserver.inject(Fault.CHANGE_LAST_MODIFIED)
    async with client_session.get(f"{fake_miniserver.url}/data/LoxAPP3.json") as response:
        structure = await response.json()
    assert structure["lastModified"] != before
    assert fake_miniserver.last_modified == structure["lastModified"]


async def test_change_last_modified_accepts_an_exact_stamp(
    fake_miniserver: FakeMiniserver,
    client_session: aiohttp.ClientSession,
) -> None:
    """A test that must land on one stamp asks for it (the ISO form the file uses)."""
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")
    fake_miniserver.inject(Fault.CHANGE_LAST_MODIFIED, last_modified=stamp)
    async with client_session.get(f"{fake_miniserver.url}/data/LoxAPP3.json") as response:
        structure = await response.json()
    assert structure["lastModified"] == stamp


async def test_inject_rejects_a_parameter_the_fault_does_not_take(
    fake_miniserver: FakeMiniserver,
) -> None:
    """A knob nobody reads is worse than no knob: raise instead of ignoring it."""
    with pytest.raises(TypeError, match="takes no parameters"):
        fake_miniserver.inject(Fault.STALL, seconds=1)


async def test_clear_faults_disarms_what_was_armed(connected_driver: Driver) -> None:
    """A test that armed a fault in a fixture can hand a clean socket onward."""
    connected_driver.fake.inject(Fault.LL_CODE_503)
    connected_driver.fake.clear_faults()
    reply = await connected_driver.send(commands.loxappversion3())
    assert isinstance(reply, LLResponse)
    assert reply.code == 200


async def test_repeated_arming_takes_effect_repeatedly(
    driver_factory: DriverFactory,
    fake_miniserver_factory: FakeMiniserverFactory,
) -> None:
    """Two armings mean two events — a supervisor backoff test needs that."""
    fake = await fake_miniserver_factory.create()
    fake.inject(Fault.CLOSE_4003)
    fake.inject(Fault.CLOSE_4003)
    for _ in range(2):
        client = await driver_factory.create(fake)
        assert await client.wait_closed(1.0) is True
    third = await driver_factory.create(fake)
    await third.keyexchange(third.http)  # the armings are spent: this one works
    assert third.ws.closed is False


def test_no_fault_member_is_left_unarmed() -> None:
    """A fault no self-test arms is a fault nobody will notice is wrong.

    The set is read from this module's own source, so extending
    :class:`~aioloxone.testing.Fault` without extending the suite fails here
    instead of quietly understating what the kit can do.
    """
    armed = set(re.findall(r"Fault\.([A-Z_0-9]+)", Path(__file__).read_text(encoding="utf-8")))
    assert {fault.name for fault in Fault} - armed == set()
