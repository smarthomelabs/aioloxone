"""Structure changes: on a reconnect pass and through the live ``modifications`` state (transport §7.7).

The order is fixed: download, **apply**, ``StructureChanged(last_modified)``,
then states — so a subscriber reading ``client.structure`` inside the callback
sees the structure the event announces, and no state of a newly-appearing
control reaches a subscriber before the event (contract ordering guarantee 3).
"""

# ruff: noqa: SLF001 - the tests read the client's file waiter and hold buffer

from __future__ import annotations

import asyncio
import json
from typing import Any

import aiohttp
import pytest

from aioloxone.contract import Command, ConnectionState, StateValue, StructureChanged, TextStateEvent
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.tables import TextEntry
from aioloxone.structure import REDACTION
from aioloxone.testing import (
    CATEGORY_UUID,
    ROOM_UUID,
    SWITCH_ACTION_UUID,
    FakeMiniserver,
    Fault,
    default_states,
    default_structure,
)
from aioloxone.testing.encoding import encode_header, encode_text_table

from .conftest import FACTOR, Live, eventually, finish, spec_config, start_live

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")

MODIFICATIONS_UUID = "0a0b0c0d-0001-0002-01020304050607ff"
NEW_CONTROL_UUID = "0a0b0c0d-0001-0002-0102030405060701"
NEW_STATE_UUID = "0a0b0c0d-0001-0002-0102030405060702"
NEW_MARKER = "2026-02-02T02:02:02"


@pytest.fixture
async def watched(fake_factory: Any) -> FakeMiniserver:
    """A fake whose structure publishes the ``modifications`` global state (structure SR-3.3)."""
    structure = default_structure()
    structure["globalStates"] = {"modifications": MODIFICATIONS_UUID}
    states = dict(default_states())
    states[MODIFICATIONS_UUID] = 0.0
    made: FakeMiniserver = await fake_factory(spec_config(structure=structure, states=states))
    return made


def _deploy(fake: FakeMiniserver) -> None:
    """Change the served structure the way a deploy would: a new control, a new marker.

    The new document is served verbatim through ``structure_text`` (testing §3,
    K5); ``set_last_modified`` moves the version token with it.
    """
    document = fake.config.resolved_structure()
    document["controls"][NEW_CONTROL_UUID] = {
        "name": "New Switch",
        "type": "Switch",
        "uuidAction": NEW_CONTROL_UUID,
        "room": ROOM_UUID,
        "cat": CATEGORY_UUID,
        "isSecured": False,
        "states": {"value": NEW_STATE_UUID},
    }
    document["lastModified"] = NEW_MARKER
    fake.config.structure_text = json.dumps(document)
    fake.feed(NEW_STATE_UUID, 1.0)
    fake.set_last_modified(NEW_MARKER)


def _watch(live: Live) -> list[str]:
    """Record, in one sequence, the event and the first states that matter for the ordering."""
    order: list[str] = []

    def on_structure(event: StructureChanged) -> None:
        # The structure the event announces is already applied (transport §7.7).
        assert live.client.structure.last_modified == event.last_modified
        assert NEW_CONTROL_UUID in live.client.structure.controls
        order.append("structure_changed")

    def on_new_state(value: StateValue) -> None:
        order.append("new-state")

    def on_modifications(value: StateValue) -> None:
        order.append("modifications")

    live.client.subscribe_structure_changed(on_structure)
    live.client.subscribe(NEW_STATE_UUID, on_new_state)
    live.client.subscribe(MODIFICATIONS_UUID, on_modifications)
    return order


def _downloads(fake: FakeMiniserver) -> int:
    return [sent.command for sent in fake.sent].count("data/LoxAPP3.json")


async def test_a_changed_structure_on_reconnect_is_applied_then_announced_then_its_states_flow(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(fake, http, clients)
    order = _watch(live)
    _deploy(fake)
    await live.end_pass_with(Fault.CLOSE_1011)
    await live.back_off(1 * FACTOR)
    await live.connected()
    assert _downloads(fake) == 2
    assert [item for item in live.seen if item[0] != "flip" or item[1] != "reconnecting"] == [
        ("structure_changed",),
        ("flip", "connected", None, None),
    ]
    assert order[:2] == ["structure_changed", "new-state"]
    (event,) = [event for event in live.events if isinstance(event, StructureChanged)]
    assert event.last_modified == NEW_MARKER
    await finish(live)


async def test_an_unchanged_structure_on_reconnect_is_neither_downloaded_nor_announced(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)
    await live.back_off(1 * FACTOR)
    await live.connected()
    assert _downloads(fake) == 1
    assert not [event for event in live.events if isinstance(event, StructureChanged)]
    await finish(live)


async def test_a_modifications_push_rechecks_on_the_live_socket(
    watched: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """The push triggers §3.4's gate at once, on the live socket; the push itself is held until after the event."""
    live = await start_live(watched, http, clients)
    order = _watch(live)
    _deploy(watched)
    mark = live.mark()
    watched.push(MODIFICATIONS_UUID, 1.0)
    await eventually(lambda: "modifications" in order)
    assert live.routes_since(mark) == ["jdev/sps/LoxAPPversion3", "data"]
    assert order[:2] == ["structure_changed", "modifications"]
    watched.push(NEW_STATE_UUID, 0.0)
    await eventually(lambda: "new-state" in order)
    assert order.index("structure_changed") < order.index("new-state")
    assert live.client.state is ConnectionState.CONNECTED
    assert live.client.stats.reconnects == 0  # no new pass: the live socket did it
    assert live.client.snapshot() is not None
    assert live.client.snapshot().states[MODIFICATIONS_UUID].value == 1.0  # type: ignore[union-attr]
    await finish(live)


async def test_an_unchanged_modifications_value_triggers_nothing(
    watched: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(watched, http, clients)
    order = _watch(live)
    mark = live.mark()
    watched.push(MODIFICATIONS_UUID, 0.0)  # the value the initial table already carried
    await eventually(lambda: "modifications" in order)
    assert "jdev/sps/LoxAPPversion3" not in live.routes_since(mark)
    await finish(live)


async def test_a_recheck_that_finds_no_change_announces_nothing(
    watched: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(watched, http, clients)
    order = _watch(live)
    mark = live.mark()
    watched.push(MODIFICATIONS_UUID, 2.0)  # an API change that left the structure's marker alone
    await eventually(lambda: "modifications" in order)
    assert live.routes_since(mark) == ["jdev/sps/LoxAPPversion3"]
    assert "structure_changed" not in order
    await finish(live)


async def test_a_command_reply_inside_the_file_window_is_not_taken_for_the_file(
    watched: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """On the live socket a command can be outstanding while the file is: its LL reply is its own."""
    live = await start_live(watched, http, clients)
    order = _watch(live)
    commands: list[asyncio.Task[Any]] = []
    gate = asyncio.Event()

    # The fake serves one frame at a time per socket (testing §5.4), so the frame
    # order is built with handlers that return None (the core answer follows):
    # version token, then the command, then the file request.
    async def version(command: str, args: tuple[str, ...], device: Any) -> None:
        del command, args, device
        sent = live.client.stats.messages_out
        commands.append(asyncio.create_task(live.client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))))
        await eventually(lambda: live.client.stats.messages_out > sent)  # on the wire before the version answer

    async def io(command: str, args: tuple[str, ...], device: Any) -> None:
        del command, args, device
        await eventually(lambda: live.client._file_waiter is not None)  # answer inside the file window

    async def structure_file(command: str, args: tuple[str, ...], device: Any) -> None:
        del command, args, device
        await gate.wait()  # the file waits for the test

    watched.add_handler("jdev/sps/LoxAPPversion3", version)
    watched.add_handler("jdev/sps/io", io)
    watched.add_handler("data/LoxAPP3.json", structure_file)
    _deploy(watched)
    watched.push(MODIFICATIONS_UUID, 1.0)
    await eventually(lambda: bool(commands))
    result = await asyncio.wait_for(commands[0], 5)  # its LL reply came while the file was outstanding
    assert result.code == 200
    assert _downloads(watched) == 2  # the live re-check's file request is outstanding
    assert live.client._file_waiter is not None
    assert not live.client._file_waiter.done()
    watched.push(NEW_STATE_UUID, 0.0)  # a state of the new control, pushed while the file is outstanding
    await eventually(lambda: len(live.client._held) == 2)  # held behind the re-check, in arrival order
    assert "new-state" not in order
    gate.set()
    await eventually(lambda: "new-state" in order)
    assert order == ["structure_changed", "modifications", "new-state"]
    assert live.client.structure.last_modified == NEW_MARKER
    assert live.client.state is ConnectionState.CONNECTED
    await finish(live)


async def test_a_failed_recheck_ends_the_pass_and_the_next_pass_rechecks(
    watched: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(watched, http, clients)
    order = _watch(live)
    _deploy(watched)
    watched.inject(Fault.CLOSE_1011, route="data/LoxAPP3.json")  # the live download is answered with a close
    watched.push(MODIFICATIONS_UUID, 1.0)
    await eventually(lambda: live.client.state is ConnectionState.RECONNECTING)
    assert "structure_changed" not in order
    assert _downloads(watched) == 2  # the fault fired on the file request and is spent (count 1)
    await live.back_off(1 * FACTOR)
    await live.connected()
    assert order.index("structure_changed") < order.index("new-state")
    await finish(live)


def _reader(document: dict[str, Any]) -> None:
    """Add an NFC reader whose ``lastcode`` is NEW_STATE_UUID to a structure document."""
    document["controls"][NEW_CONTROL_UUID] = {
        "name": "Reader",
        "type": "NfcCodeTouch",
        "uuidAction": NEW_CONTROL_UUID,
        "room": ROOM_UUID,
        "cat": CATEGORY_UUID,
        "isSecured": False,
        "states": {"lastcode": NEW_STATE_UUID},
    }


async def _text_frame(client: Any, text: str) -> None:
    """Feed one encoded text table for NEW_STATE_UUID through the receive pump."""
    body = encode_text_table([TextEntry(uuid=NEW_STATE_UUID, icon_uuid=NEW_STATE_UUID, text=text)])
    await client._on_frame(encode_header(MessageType.TEXT_TABLE, body))
    await client._on_frame(body)


async def test_a_table_before_the_structure_check_waits_for_the_structure(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Guarantees 3 and 5, §7.7: an early table on a reconnect is held until the new structure classified it."""
    live = await start_live(fake, http, clients)
    order = _watch(live)
    values: list[object] = []
    live.client.subscribe(NEW_STATE_UUID, lambda value: values.append(value.value))
    document = fake.config.resolved_structure()
    _reader(document)
    document["lastModified"] = NEW_MARKER
    fake.config.structure_text = json.dumps(document)
    fake.set_last_modified(NEW_MARKER)
    held: list[int] = []

    async def early(command: str, args: tuple[str, ...], device: Any) -> None:
        del command, args, device
        await _text_frame(live.client, "135790")
        held.append(len(live.client._held))

    fake.add_handler("jdev/sps/LoxAPPversion3", early)
    await live.end_pass_with(Fault.CLOSE_1011)
    await live.back_off(1 * FACTOR)
    await live.connected()
    await eventually(lambda: bool(values))
    assert values[0] == REDACTION
    assert "135790" not in map(str, values)
    texts = [event.text for event in live.events if isinstance(event, TextStateEvent) and event.uuid == NEW_STATE_UUID]
    assert texts[0] == REDACTION
    assert "135790" not in texts
    assert order[:2] == ["structure_changed", "new-state"]
    kinds = [type(event) for event in live.events]
    assert kinds.index(StructureChanged) < kinds.index(TextStateEvent)
    snapshot = live.client.snapshot()
    assert snapshot is not None
    assert snapshot.states[NEW_STATE_UUID].value == REDACTION
    assert held == [1]
    assert live.client._held == []
    await finish(live)


async def test_a_table_held_by_a_failed_pass_is_discarded(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """§7.7: a pass that never validated its structure delivers nothing it held, then or later."""
    live = await start_live(fake, http, clients)
    values: list[StateValue] = []
    live.client.subscribe(NEW_STATE_UUID, values.append)
    held: list[int] = []

    async def early(command: str, args: tuple[str, ...], device: Any) -> None:
        del command, args, device
        if not held:
            await _text_frame(live.client, "135790")
        held.append(len(live.client._held))

    fake.add_handler("jdev/sps/LoxAPPversion3", early)
    fake.set_last_modified(NEW_MARKER)
    await live.end_pass_with(Fault.CLOSE_1011)
    fake.inject(Fault.CLOSE_1011, route="data/LoxAPP3.json")  # the next pass dies on its download
    await live.back_off(1 * FACTOR)
    await eventually(lambda: live.sleeping(2 * FACTOR))
    after_failure = list(live.client._held)
    await live.back_off(2 * FACTOR)
    await live.connected()
    assert NEW_STATE_UUID not in live.client._states
    assert values == []
    assert not [event for event in live.events if isinstance(event, TextStateEvent) and event.uuid == NEW_STATE_UUID]
    assert (held, after_failure) == ([1, 0], [])
    await finish(live)
