"""Structure changes: on a reconnect pass and through the live ``modifications`` state (transport §7.7).

The order is fixed: download, **apply**, ``StructureChanged(last_modified)``,
then states — so a subscriber reading ``client.structure`` inside the callback
sees the structure the event announces, and no state of a newly-appearing
control reaches a subscriber before the event (contract ordering guarantee 3).
"""

# ruff: noqa: SLF001 - the tests add a control to the fake's served document

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp
import pytest

from aioloxone.contract import Command, ConnectionState, StateValue, StructureChanged
from aioloxone.testing import (
    CATEGORY_UUID,
    ROOM_UUID,
    SWITCH_ACTION_UUID,
    Fault,
    default_states,
    default_structure,
)

from .conftest import FACTOR, Live, SpecFake, eventually, finish, spec_config, start_live

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")

MODIFICATIONS_UUID = "0a0b0c0d-0001-0002-01020304050607ff"
NEW_CONTROL_UUID = "0a0b0c0d-0001-0002-0102030405060701"
NEW_STATE_UUID = "0a0b0c0d-0001-0002-0102030405060702"
NEW_MARKER = "2026-02-02T02:02:02"


@pytest.fixture
async def watched(fake_factory: Any) -> SpecFake:
    """A fake whose structure publishes the ``modifications`` global state (structure SR-3.3)."""
    structure = default_structure()
    structure["globalStates"] = {"modifications": MODIFICATIONS_UUID}
    states = dict(default_states())
    states[MODIFICATIONS_UUID] = 0.0
    made: SpecFake = await fake_factory(spec_config(structure=structure, states=states))
    return made


def _deploy(fake: SpecFake) -> None:
    """Change the served structure the way a deploy would: a new control, a new marker."""
    fake._structure["controls"][NEW_CONTROL_UUID] = {
        "name": "New Switch",
        "type": "Switch",
        "uuidAction": NEW_CONTROL_UUID,
        "room": ROOM_UUID,
        "cat": CATEGORY_UUID,
        "isSecured": False,
        "states": {"value": NEW_STATE_UUID},
    }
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


def _downloads(fake: SpecFake) -> int:
    return [sent.command for sent in fake.sent].count("data/LoxAPP3.json")


async def test_a_changed_structure_on_reconnect_is_applied_then_announced_then_its_states_flow(
    fake: SpecFake, http: aiohttp.ClientSession, clients: list[Any]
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
    fake: SpecFake, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(fake, http, clients)
    await live.end_pass_with(Fault.CLOSE_1011)
    await live.back_off(1 * FACTOR)
    await live.connected()
    assert _downloads(fake) == 1
    assert not [event for event in live.events if isinstance(event, StructureChanged)]
    await finish(live)


async def test_a_modifications_push_rechecks_on_the_live_socket(
    watched: SpecFake, http: aiohttp.ClientSession, clients: list[Any]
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
    watched: SpecFake, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(watched, http, clients)
    order = _watch(live)
    mark = live.mark()
    watched.push(MODIFICATIONS_UUID, 0.0)  # the value the initial table already carried
    await eventually(lambda: "modifications" in order)
    assert "jdev/sps/LoxAPPversion3" not in live.routes_since(mark)
    await finish(live)


async def test_a_recheck_that_finds_no_change_announces_nothing(
    watched: SpecFake, http: aiohttp.ClientSession, clients: list[Any]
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
    watched: SpecFake, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """On the live socket a command can be outstanding while the file is: its LL reply is its own."""
    live = await start_live(watched, http, clients)
    order = _watch(live)
    release = asyncio.Event()
    watched.held_replies["jdev/sps/io"] = release  # the command's reply waits ...
    gate = asyncio.Event()
    watched.file_gate = gate  # ... and so does the file
    command = asyncio.create_task(live.client.command(Command(uuid=SWITCH_ACTION_UUID, action="on")))
    await eventually(lambda: "jdev/sps/io" not in watched.held_replies)
    _deploy(watched)
    watched.push(MODIFICATIONS_UUID, 1.0)
    await eventually(lambda: _downloads(watched) == 2)  # the live re-check's file request is outstanding
    release.set()  # the command's LL reply now arrives inside the file window
    result = await asyncio.wait_for(command, 5)
    assert result.code == 200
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
    watched: SpecFake, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    live = await start_live(watched, http, clients)
    order = _watch(live)
    _deploy(watched)
    watched.file_close_code = 1011  # the live download is answered with a close
    watched.push(MODIFICATIONS_UUID, 1.0)
    await eventually(lambda: live.client.state is ConnectionState.RECONNECTING)
    assert "structure_changed" not in order
    watched.file_close_code = None
    await live.back_off(1 * FACTOR)
    await live.connected()
    assert order.index("structure_changed") < order.index("new-state")
    await finish(live)
