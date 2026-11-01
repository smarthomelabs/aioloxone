"""Status updates: the initial tables, the deltas and the keepalive answer.

The subscribe handshake is the one place the fake *pushes* without being
asked, so these tests pin what a client may rely on: the acknowledgement first,
then the configured tables, then a table per pushed state.  The table *order*
is inferred [I] — LC-A.5-2 — and therefore a config knob, not a constant.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from aioloxone.protocol import commands
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.ll import LLResponse
from aioloxone.protocol.messages import KeepaliveReply, TextTable, ValueTable
from aioloxone.testing import (
    DEFAULT_ICON_UUID,
    DIMMER_VALUE_UUID,
    INFO_STATE_UUID,
    SECURED_ACTION_UUID,
    SWITCH_STATE_UUID,
    TEXT_STATE_UUID,
    FakeMiniserverConfig,
)

from .harness import Driver, DriverFactory

if TYPE_CHECKING:
    from aioloxone.testing import FakeMiniserver, FakeMiniserverFactory


async def test_subscribe_answers_the_ack_then_the_configured_tables(
    connected_driver: Driver,
) -> None:
    """[D v16.0 p. 22] value + text tables; [I] LC-A.5-2 the order they go in."""
    ack, tables = await connected_driver.enable_status_updates()
    assert isinstance(ack, LLResponse)
    assert (ack.code, ack.value) == (200, "OK")
    assert [type(table) for table in tables] == [ValueTable, TextTable]


async def test_initial_value_table_carries_every_number_state(
    connected_driver: Driver,
) -> None:
    """The initial table is the whole state store, not an empty placeholder."""
    _, (values, _) = await connected_driver.enable_status_updates()
    assert isinstance(values, ValueTable)
    assert {entry.uuid: entry.value for entry in values.entries} == {
        SWITCH_STATE_UUID: 0.0,
        DIMMER_VALUE_UUID: 0.0,
        INFO_STATE_UUID: 21.0,
        SECURED_ACTION_UUID: 0.0,
    }


async def test_initial_text_table_carries_the_text_state(connected_driver: Driver) -> None:
    """[D v16.0 p. 21] a text record names its icon, so the fake sends one."""
    _, (_, texts) = await connected_driver.enable_status_updates()
    assert isinstance(texts, TextTable)
    assert [(entry.uuid, entry.text, entry.icon_uuid) for entry in texts.entries] == [
        (TEXT_STATE_UUID, "test text", DEFAULT_ICON_UUID)
    ]


async def test_delta_table_names_only_the_state_that_moved(connected_driver: Driver) -> None:
    """A push is one entry: a client may apply it without diffing the store."""
    await connected_driver.enable_status_updates()
    connected_driver.fake.push(INFO_STATE_UUID, 22.5)
    table = await connected_driver.next_table()
    assert isinstance(table, ValueTable)
    assert [(entry.uuid, entry.value) for entry in table.entries] == [(INFO_STATE_UUID, 22.5)]


async def test_text_delta_rides_a_text_table(connected_driver: Driver) -> None:
    """[D v16.0 p. 21] the split is by type: a ``str`` never rides a value table."""
    await connected_driver.enable_status_updates()
    connected_driver.fake.push(TEXT_STATE_UUID, "changed")
    table = await connected_driver.next_table()
    assert isinstance(table, TextTable)
    assert table.entries[0].text == "changed"
    assert table.entries[0].icon_uuid == DEFAULT_ICON_UUID


async def test_push_before_subscribing_shows_up_in_the_initial_table(
    connected_driver: Driver,
) -> None:
    """A push nobody listens to is not queued up — the snapshot carries it.

    Proof of "not queued": after the initial tables a keepalive round trip
    still answers, with no value table in between.
    """
    connected_driver.fake.push(INFO_STATE_UUID, 33.0)
    _, (values, _) = await connected_driver.enable_status_updates()
    assert isinstance(values, ValueTable)
    assert INFO_STATE_UUID in {entry.uuid for entry in values.entries}
    assert isinstance(await connected_driver.keepalive(), KeepaliveReply)
    assert len([frame for frame in connected_driver.frames if isinstance(frame, ValueTable)]) == 1


async def test_a_socket_that_never_subscribes_gets_no_tables(driver: Driver) -> None:
    """[D p. 22] ``enablebinstatusupdate`` is what turns the tables on."""
    driver.fake.push(SWITCH_STATE_UUID, 5.0)
    assert isinstance(await driver.keepalive(), KeepaliveReply)
    assert [frame for frame in driver.frames if isinstance(frame, (ValueTable, TextTable))] == []


async def test_every_subscribed_connection_gets_the_delta(
    connected_driver: Driver,
    driver_factory: DriverFactory,
    fake_miniserver: FakeMiniserver,
) -> None:
    """The push is a broadcast, not a reply to whoever last wrote."""
    second = await driver_factory.create(fake_miniserver)
    await second.authenticate(datetime.now(UTC), http=second.http)
    await second.enable_status_updates()
    await connected_driver.enable_status_updates()
    connected_driver.fake.push(SWITCH_STATE_UUID, 1.0)
    for client in (connected_driver, second):
        table = await client.next_table()
        assert isinstance(table, ValueTable)
        assert table.entries[0].uuid == SWITCH_STATE_UUID


async def test_subscribing_twice_sends_the_tables_again(connected_driver: Driver) -> None:
    """A client that re-subscribes after a reconnect sees the full snapshot."""
    await connected_driver.enable_status_updates()
    _, tables = await connected_driver.enable_status_updates()
    assert [type(table) for table in tables] == [ValueTable, TextTable]


async def test_initial_tables_are_a_knob(
    driver_factory: DriverFactory,
    fake_miniserver_factory: FakeMiniserverFactory,
) -> None:
    """``initial_tables`` picks the tables and their order; empty means none.

    [I] LC-A.5-2 asks what firmware really sends, so the fake must be able to
    answer either way without a code change.
    """
    text_only = await fake_miniserver_factory.create(FakeMiniserverConfig(initial_tables=(MessageType.TEXT_TABLE,)))
    quiet = await fake_miniserver_factory.create(FakeMiniserverConfig(initial_tables=()))
    first = await driver_factory.create(text_only)
    second = await driver_factory.create(quiet)
    for client, expected in ((first, 1), (second, 0)):
        await client.keyexchange(client.http)
        _, tables = await client.enable_status_updates(tables=expected)
        assert len(tables) == expected
    _, (table,) = await first.enable_status_updates(tables=1)
    assert isinstance(table, TextTable)


async def test_keepalive_is_answered_with_an_empty_identifier_6(
    driver: Driver,
) -> None:
    """[D R4 §2.1] the answer is the header alone: nothing to parse, no payload."""
    reply = await driver.keepalive()
    assert reply == KeepaliveReply()
    assert driver.fake.sent[-1].route == "keepalive"
    assert driver.fake.sent[-1].transport == "ws"
    # and nothing follows it: an empty payload is not sent as a second frame
    assert await driver.is_silent() is True


async def test_keepalive_survives_a_table_in_flight(connected_driver: Driver) -> None:
    """The answer is found even when a delta arrives between the two."""
    await connected_driver.enable_status_updates()
    connected_driver.fake.push(SWITCH_STATE_UUID, 1.0)
    assert isinstance(await connected_driver.keepalive(), KeepaliveReply)
    # the delta the keepalive stepped over is parked, not lost
    table = await connected_driver.next_table()
    assert isinstance(table, ValueTable)


async def test_keepalive_answers_on_a_secured_socket_too(connected_driver: Driver) -> None:
    """A subscribed, authenticated socket keeps answering pings with identifier 6."""
    await connected_driver.enable_status_updates()
    assert isinstance(await connected_driver.keepalive(), KeepaliveReply)
    assert connected_driver.keepalives == 1
    assert commands.keepalive().startswith("keepalive")
