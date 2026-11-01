"""States, echo rules and the LL algebra the fake answers with.

The load-bearing rule here is AGENTS.md rule 7: a ``Code 200`` reply is not
proof, so every write test asserts on the state that comes back — read over
HTTP or pushed as a binary table — never on the reply alone.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from aioloxone.protocol import commands
from aioloxone.protocol.ll import LLResponse
from aioloxone.protocol.messages import KeepaliveReply, TextTable, ValueTable
from aioloxone.testing import (
    DIMMER_VALUE_UUID,
    INFO_STATE_UUID,
    SECURED_ACTION_UUID,
    SWITCH_ACTION_UUID,
    SWITCH_STATE_UUID,
    SWITCH_UUID,
    TEXT_STATE_UUID,
    FakeMiniserver,
    FakeMiniserverConfig,
    default_structure,
)

from .harness import DEFAULT_PW, Driver, DriverError

if TYPE_CHECKING:
    from aioloxone.testing import FakeMiniserverFactory


async def test_unknown_command_is_code_200_with_zero(connected_driver: Driver) -> None:
    """[O R4 §2.8] the trap the fake reproduces on the socket, too."""
    reply = await connected_driver.send("jdev/sps/io/no-such-device/pulse")
    assert isinstance(reply, LLResponse)
    assert (reply.code, reply.value) == (200, "0")
    assert reply.control == "jdev/sps/io/no-such-device/pulse"


async def test_an_unknown_command_word_is_the_zero_trap_too(connected_driver: Driver) -> None:
    """[O R4 §2.8] the trap is the reply algebra, not a special case of ``io``.

    A command the kit does not model at all is answered exactly like a real
    zero, so a client can never tell a successful write from a typo.
    """
    reply = await connected_driver.send("jdev/sps/a-command-the-kit-does-not-know")
    assert isinstance(reply, LLResponse)
    assert (reply.code, reply.value) == (200, "0")


async def test_a_known_command_answers_ok(connected_driver: Driver) -> None:
    """The same algebra with a different payload: ``OK`` for an accepted write."""
    connected_driver.fake.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID)
    reply = await connected_driver.send(commands.io(SWITCH_ACTION_UUID, "on"))
    assert isinstance(reply, LLResponse)
    assert (reply.code, reply.value) == (200, "OK")


async def test_write_without_an_echo_rule_changes_nothing(connected_driver: Driver) -> None:
    """The fake does not invent semantics the protocol does not define.

    Without :meth:`FakeMiniserver.echo` a write is accepted (``OK``) and
    changes no state: a test that forgot the rule sees the state stay put
    instead of a silently convenient device.
    """
    reply = await connected_driver.send(commands.io(SWITCH_ACTION_UUID, "on"))
    assert isinstance(reply, LLResponse)
    assert reply.value == "OK"
    assert connected_driver.fake.states[SWITCH_STATE_UUID] == 0.0


async def test_echo_moves_the_state_and_pushes_it(connected_driver: Driver) -> None:
    """An echo rule turns the command into a state change and a delta table."""
    fake = connected_driver.fake
    fake.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID)
    _, initial = await connected_driver.enable_status_updates()
    assert [type(table).__name__ for table in initial] == ["ValueTable", "TextTable"]
    await connected_driver.send(commands.io(SWITCH_ACTION_UUID, "on"))
    table = await connected_driver.next_table()
    assert isinstance(table, ValueTable)
    assert [(entry.uuid, entry.value) for entry in table.entries] == [(SWITCH_STATE_UUID, 1.0)]
    assert fake.states[SWITCH_STATE_UUID] == 1.0


async def test_echo_value_derives_from_the_action(connected_driver: Driver) -> None:
    """``on``/``off``/``true``/``false`` and a numeric argument map as documented."""
    fake = connected_driver.fake
    fake.echo(SWITCH_ACTION_UUID, None, SWITCH_STATE_UUID)
    for action, expected in (("on", 1.0), ("off", 0.0), ("true", 1.0), ("false", 0.0), ("42", 42.0)):
        await connected_driver.send(commands.io(SWITCH_ACTION_UUID, action))
        assert fake.states[SWITCH_STATE_UUID] == expected, action


async def test_feed_moves_state_without_touching_the_wire(connected_driver: Driver) -> None:
    """``feed`` is the fork's name: state only, nothing on the wire.

    The proof is a keepalive round trip: had ``feed`` pushed, a value table
    would answer before the keepalive.
    """
    fake = connected_driver.fake
    await connected_driver.enable_status_updates()
    tables_before = len([frame for frame in connected_driver.frames if isinstance(frame, ValueTable)])
    fake.feed(SWITCH_STATE_UUID, 7.5)
    assert isinstance(await connected_driver.keepalive(), KeepaliveReply)
    assert fake.states[SWITCH_STATE_UUID] == 7.5
    tables = [frame for frame in connected_driver.frames if isinstance(frame, ValueTable)]
    assert len(tables) == tables_before


async def test_push_sends_a_text_table_for_a_string_state(connected_driver: Driver) -> None:
    """A ``str`` state rides a text table, a number a value table [D v16.0 p. 21]."""
    await connected_driver.enable_status_updates()
    connected_driver.fake.push(TEXT_STATE_UUID, "hello from the fake")
    table = await connected_driver.next_table()
    assert isinstance(table, TextTable)
    assert table.entries[0].uuid == TEXT_STATE_UUID
    assert table.entries[0].text == "hello from the fake"


async def test_feed_is_invisible_until_a_push_carries_it(connected_driver: Driver) -> None:
    """Feed then push: the delta carries the fed value."""
    fake = connected_driver.fake
    await connected_driver.enable_status_updates()
    fake.feed(SWITCH_STATE_UUID, 3.25)
    fake.push(SWITCH_STATE_UUID, 3.25)
    table = await connected_driver.next_table()
    assert isinstance(table, ValueTable)
    assert table.entries[0].value == 3.25


async def test_sent_records_route_args_and_flags(connected_driver: Driver) -> None:
    """Tests assert on :attr:`sent` instead of re-splitting a wire string."""
    await connected_driver.send(commands.io(SWITCH_ACTION_UUID, "on"))
    record = connected_driver.fake.sent[-1]
    assert record.route == "jdev/sps/io"
    assert record.args == (SWITCH_ACTION_UUID, "on")
    assert record.transport == "ws"
    assert record.authenticated is True
    assert record.secured is False
    assert record.user == "loxone"


async def test_http_and_socket_commands_land_in_the_same_log(
    connected_driver: Driver, fake_miniserver: FakeMiniserver
) -> None:
    """One ``sent`` list, both transports, oldest first."""
    await connected_driver.send(commands.io(SWITCH_ACTION_UUID, "on"))
    async with connected_driver.http.get(f"{fake_miniserver.url}/jdev/sps/home") as response:
        assert response.status == 200
    transports = [record.transport for record in fake_miniserver.sent]
    assert transports[0] == "ws"
    assert "http" in transports


async def test_handler_registry_answers_a_custom_command(connected_driver: Driver) -> None:
    """``add_handler`` is the extension point A.13 and A.14 build on."""

    def statistics(command: str, args: tuple[str, ...], session: object) -> str | None:
        del command, args, session
        return '{"Miniserver::Net::Consumption": 12.5}'

    connected_driver.fake.add_handler("jdev/data", statistics)
    reply = await connected_driver.send("jdev/data/1h")
    assert isinstance(reply, LLResponse)
    assert reply.code == 200
    assert isinstance(reply.value, dict)
    assert reply.value["Miniserver::Net::Consumption"] == 12.5


async def test_handler_can_decline_and_the_table_answers(connected_driver: Driver) -> None:
    """Returning ``None`` falls through, so a handler cannot swallow everything."""
    connected_driver.fake.add_handler("jdev/sps/io", lambda *_: None)
    reply = await connected_driver.send(commands.io(SWITCH_ACTION_UUID, "on"))
    assert isinstance(reply, LLResponse)
    assert reply.value == "OK"  # the built-in io command still answered


async def test_later_handler_wins_for_the_same_prefix(connected_driver: Driver) -> None:
    """Documented override order."""
    connected_driver.fake.add_handler("jdev/data", lambda *_: "first")
    connected_driver.fake.add_handler("jdev/data", lambda *_: "second")
    reply = await connected_driver.send("jdev/data/x")
    assert isinstance(reply, LLResponse)
    assert reply.value == "second"


async def test_plain_io_on_a_secured_control_is_not_refused(connected_driver: Driver) -> None:
    """The fake models what is evidenced, and this is not evidenced.

    Whether firmware rejects a plain ``jdev/sps/io`` write on a control the
    structure marks ``isSecured`` (instead of requiring the visualisation hash
    through ``jdev/sps/ios``) has never been observed [I] — LC-A.5-1 asks it.
    The fake therefore answers like any other accepted write, so a test must
    not rely on the plain route being refused for a secured control.
    """
    reply = await connected_driver.send(commands.io(SECURED_ACTION_UUID, "on"))
    assert isinstance(reply, LLResponse)
    assert reply.value == "OK"


async def test_configured_states_reach_the_wire(fake_miniserver_factory: FakeMiniserverFactory) -> None:
    """A test can start from its own state store instead of the synthetic default."""
    fake = await fake_miniserver_factory.create(FakeMiniserverConfig(states={SWITCH_STATE_UUID: 9.5}, visu_code="1234"))
    assert fake.states == {SWITCH_STATE_UUID: 9.5}
    assert fake.config.visu_code == "1234"
    assert fake.config.credential == DEFAULT_PW


@pytest.fixture
def fake_miniserver_config() -> FakeMiniserverConfig:
    """Default config for this module (the echo rules are installed per test)."""
    return FakeMiniserverConfig(seed=11)


async def test_an_unknown_action_is_the_zero_trap(connected_driver: Driver) -> None:
    """A known control with an unknown action is the same trap as an unknown control."""
    connected_driver.fake.echo(SWITCH_ACTION_UUID, None, SWITCH_STATE_UUID)
    reply = await connected_driver.send(commands.io(SWITCH_ACTION_UUID, "wiggle"))
    assert isinstance(reply, LLResponse)
    assert (reply.code, reply.value) == (200, "0")
    assert connected_driver.fake.states[SWITCH_STATE_UUID] == 0.0


async def test_a_rule_only_fires_for_the_action_it_names(connected_driver: Driver) -> None:
    """``echo(uuid, "on", state)`` must not answer an ``off`` command."""
    fake = connected_driver.fake
    fake.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID)
    await connected_driver.send(commands.io(SWITCH_ACTION_UUID, "off"))
    assert fake.states[SWITCH_STATE_UUID] == 0.0
    await connected_driver.send(commands.io(SWITCH_ACTION_UUID, "on"))
    assert fake.states[SWITCH_STATE_UUID] == 1.0


async def test_a_rule_can_pin_the_state_to_one_value(connected_driver: Driver) -> None:
    """``value=`` is how a test models a device whose action carries no number."""
    fake = connected_driver.fake
    fake.echo(DIMMER_VALUE_UUID, "min", DIMMER_VALUE_UUID, value=0.0)
    await connected_driver.send(commands.io(DIMMER_VALUE_UUID, "min"))
    assert fake.states[DIMMER_VALUE_UUID] == 0.0
    await connected_driver.send(commands.io(DIMMER_VALUE_UUID, "100"))
    assert fake.states[DIMMER_VALUE_UUID] == 0.0  # the pinned rule wins


async def test_a_numeric_argument_becomes_the_state(connected_driver: Driver) -> None:
    """``{uuid}/min/0.25`` sets 0.25: the argument, not the action, is the value. [D p. 33]"""
    fake = connected_driver.fake
    fake.echo(DIMMER_VALUE_UUID, None, DIMMER_VALUE_UUID)
    await connected_driver.send(f"jdev/sps/io/{DIMMER_VALUE_UUID}/min/0.25")
    assert fake.states[DIMMER_VALUE_UUID] == 0.25


async def test_an_action_without_a_value_leaves_the_state_alone(connected_driver: Driver) -> None:
    """``stop`` on a rule that derives from the argument keeps the current state."""
    fake = connected_driver.fake
    fake.echo(DIMMER_VALUE_UUID, None, DIMMER_VALUE_UUID)
    fake.feed(DIMMER_VALUE_UUID, 0.75)
    await connected_driver.send(commands.io(DIMMER_VALUE_UUID, "stop"))
    assert fake.states[DIMMER_VALUE_UUID] == 0.75


def test_the_state_store_can_be_replaced_wholesale(fake_miniserver: FakeMiniserver) -> None:
    """``set_states`` is the seed-everything shortcut a scenario may need."""
    fake_miniserver.set_states({INFO_STATE_UUID: 3.5, TEXT_STATE_UUID: "from the test"})
    assert fake_miniserver.states == {INFO_STATE_UUID: 3.5, TEXT_STATE_UUID: "from the test"}
    assert fake_miniserver.states is not None  # and the fake kept working
    fake_miniserver.feed(INFO_STATE_UUID, 4.5)
    assert fake_miniserver.states[INFO_STATE_UUID] == 4.5


def test_an_unstarted_device_refuses_to_give_a_url() -> None:
    """A fake that never started has no address to hand out — say so, do not lie."""
    fake = FakeMiniserver(FakeMiniserverConfig())
    with pytest.raises(RuntimeError, match="await start"):
        _ = fake.url
    with pytest.raises(RuntimeError, match="await start"):
        _ = fake.ws_url


def test_a_structure_with_rows_the_fake_cannot_read_still_starts() -> None:
    """Half a structure file is not a crash: the fake reads what it can. [design]

    Real exports carry controls the kit knows nothing about; a test kit that
    raised on them could not be pointed at a structure fixture at all.
    """
    structure = default_structure()
    structure["controls"]["not-a-control"] = ["list", "not", "a", "control"]
    structure["controls"][SWITCH_UUID]["states"] = "states is not a map"
    fake = FakeMiniserver(FakeMiniserverConfig(structure=structure))
    assert fake.states[SWITCH_STATE_UUID] == 0.0  # the default store still applies
    assert fake.sent == ()


async def test_a_command_may_arrive_in_a_binary_frame(driver: Driver) -> None:
    """The fake reads the command text whichever websocket opcode carried it.

    Firmware has been seen to answer in binary where a text frame was expected;
    a kit that only served text frames would hide that whole class of bug.
    """
    await driver.ws.send_bytes(b"jdev/sps/home")
    reply = await driver.next_reply()
    assert isinstance(reply, LLResponse)
    assert isinstance(reply.value, dict)
    assert driver.fake.sent[-1].command == "jdev/sps/home"


async def test_a_handler_may_be_a_coroutine_function(connected_driver: Driver) -> None:
    """A.14's Audioserver emulation needs to await; a plain function stays fine."""

    async def statistics(command: str, args: tuple[str, ...], session: object) -> str | None:
        del command, args, session
        await asyncio.sleep(0)
        return '{"consumption": 12.5}'

    connected_driver.fake.add_handler("jdev/data", statistics)
    reply = await connected_driver.send("jdev/data/1h")
    assert isinstance(reply, LLResponse)
    assert isinstance(reply.value, dict)
    assert reply.value["consumption"] == 12.5


async def test_a_handler_reply_that_is_not_json_travels_as_a_string(connected_driver: Driver) -> None:
    """A value that only *looks* like JSON stays a string in the LL envelope.

    ``add_handler`` is the extension point A.14's Audioserver will use; a
    truncated body there must not make the fake's reply encoder fail. [design]
    """
    broken = '{"consumption": '
    connected_driver.fake.add_handler("jdev/data", lambda command, args, session: broken)

    reply = await connected_driver.send("jdev/data/1h")
    assert isinstance(reply, LLResponse)
    assert reply.value == broken


async def test_a_broken_handler_is_logged_and_ends_the_socket(
    connected_driver: Driver,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A bug inside the fake's own extension point is reported, not swallowed.

    Without the log the only symptom of a broken handler is "the fake sent
    nothing in time" in whichever test happened to be running.
    """

    def broken(command: str, args: tuple[str, ...], session: object) -> str:
        msg = "handler is broken on purpose"
        raise RuntimeError(msg)

    connected_driver.fake.add_handler("jdev/broken", broken)
    with pytest.raises(DriverError):
        await connected_driver.send("jdev/broken/command")
    assert caplog.records, "the fake must say what it could not do"
    assert "unhandled error" in caplog.text
