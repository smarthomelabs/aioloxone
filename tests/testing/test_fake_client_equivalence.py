"""The in-memory fake and the loopback fake agree (``docs/spec/testing.md`` §12.4).

One scenario — connect, structure, a command, a push, a close — runs twice: once
against :class:`aioloxone.testing.FakeClient`, once against the loopback
:class:`aioloxone.testing.FakeMiniserver` driven by the real
:class:`aioloxone.transport.MiniserverClient`. The projection each run produces
is the contract a consumer can observe, and the two must be equal, so a core
test that patches the fake in asserts the same things a transport test asserts
on the wire.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from aioloxone import Command, ConnectionChanged, StateValue, TextStateEvent, VerifySpec
from aioloxone.testing import FakeClient, FakeMiniserverConfig, run_harness
from aioloxone.testing.structures import (
    INFO_STATE_UUID,
    SWITCH_ACTION_UUID,
    SWITCH_STATE_UUID,
    TEXT_STATE_UUID,
)

if TYPE_CHECKING:
    import aiohttp

#: Long enough for a loopback delivery to arrive, short enough to fail the run.
DELIVERY_TIMEOUT = 5.0


class Watcher:
    """Collect deliveries of both fakes behind one interface and await counts."""

    def __init__(self) -> None:
        self.states: dict[str, StateValue] = {}
        self.events: list[Any] = []
        self.connection: list[ConnectionChanged] = []
        self._arrived = asyncio.Event()

    def on_state(self, uuid: str) -> Any:
        """Return the per-uuid callback a subscription takes."""

        def callback(value: StateValue) -> None:
            self.states[uuid] = value
            self._arrived.set()

        return callback

    def on_event(self, event: Any) -> None:
        """Record one non-state event."""
        self.events.append(event)
        self._arrived.set()

    def on_connection(self, change: ConnectionChanged) -> None:
        """Record one lifecycle transition."""
        self.connection.append(change)
        self._arrived.set()

    async def until(self, condition: Any) -> None:
        """Wait until *condition()* holds, failing after :data:`DELIVERY_TIMEOUT`."""
        deadline = asyncio.get_running_loop().time() + DELIVERY_TIMEOUT
        while not condition():
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                msg = "a delivery never arrived"
                raise AssertionError(msg)
            self._arrived.clear()
            await asyncio.wait_for(self._arrived.wait(), remaining)


def _structure_projection(structure: Any) -> list[tuple[str, str, bool, tuple[str, ...]]]:
    """Project a parsed structure onto what a consumer reads, in a stable order."""
    return sorted(
        (control.name, control.type, control.is_secured, tuple(sorted(control.states)))
        for control in structure.controls.values()
    )


def _records(records: Any) -> list[tuple[str, str, tuple[str, ...], bool, bool]]:
    """Project the writes onto the fields both fakes must agree on (§5.1).

    Only the writes: the loopback also records the bootstrap — the probe, the
    key exchange, the login, the version token and the arming command — and the
    in-memory fake has no handshake to record (§12.2).
    """
    writes = [item for item in records if item.route == "jdev/sps/io"]
    return [(item.command, item.route, item.args, item.secured, item.authenticated) for item in writes]


def _event_projection(events: list[Any]) -> list[tuple[str, str | None]]:
    """Project events onto their type tag and reason, in arrival order.

    ``token_changed`` is the one event a reader of this projection must not
    expect from both: a token exists only where a device issues one, so the
    in-memory fake emits none (§12.2).
    """
    return [
        (event.event_type, getattr(event, "reason", None)) for event in events if event.event_type != "token_changed"
    ]


async def _run_against_the_fake_client() -> dict[str, Any]:
    """Drive the whole §12.4 scenario against the in-memory client."""
    client = FakeClient()
    watcher = Watcher()
    client.subscribe_events(watcher.on_event)
    client.subscribe_connection(watcher.on_connection)
    await client.connect()
    before_updates = (client.state, client.snapshot())
    await client.start_updates()
    await watcher.until(lambda: watcher.connection)
    client.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID)
    client.subscribe(SWITCH_STATE_UUID, watcher.on_state(SWITCH_STATE_UUID))
    client.subscribe(INFO_STATE_UUID, watcher.on_state(INFO_STATE_UUID))
    client.subscribe(TEXT_STATE_UUID, watcher.on_state(TEXT_STATE_UUID))
    result = await client.command(
        Command(uuid=SWITCH_ACTION_UUID, action="on", verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1"))
    )
    client.push(INFO_STATE_UUID, 21.5)
    client.push(TEXT_STATE_UUID, "hello")
    await watcher.until(lambda: {SWITCH_STATE_UUID, INFO_STATE_UUID, TEXT_STATE_UUID} <= set(watcher.states))
    await watcher.until(lambda: any(event.event_type == "text_state" for event in watcher.events))
    projection: dict[str, Any] = {
        "state_before_updates": before_updates[0],
        "snapshot_before_updates": before_updates[1],
        "structure": _structure_projection(client.structure),
        "result": (result.code, result.value, result.verified),
        "sent": _records(client.sent),
        "states": {uuid: (value.value, value.confirmed) for uuid, value in watcher.states.items()},
        "text_event": [event.text for event in watcher.events if isinstance(event, TextStateEvent)],
        "events": _event_projection(watcher.events),
    }
    await client.close()
    projection["connection"] = watcher.connection
    projection["state_after_close"] = client.state
    return projection


async def _run_against_the_loopback(client_session: aiohttp.ClientSession) -> dict[str, Any]:
    """Drive the same scenario against the loopback fake and the real client."""
    watcher = Watcher()
    async with run_harness(client_session=client_session, config=FakeMiniserverConfig(seed=7)) as harness:
        client = harness.session
        client.subscribe_events(watcher.on_event)
        client.subscribe_connection(watcher.on_connection)
        await client.connect()
        before_updates = (client.state, client.snapshot())
        await client.start_updates()
        await watcher.until(lambda: watcher.connection)
        harness.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID)
        client.subscribe(SWITCH_STATE_UUID, watcher.on_state(SWITCH_STATE_UUID))
        client.subscribe(INFO_STATE_UUID, watcher.on_state(INFO_STATE_UUID))
        client.subscribe(TEXT_STATE_UUID, watcher.on_state(TEXT_STATE_UUID))
        result = await client.command(
            Command(
                uuid=SWITCH_ACTION_UUID,
                action="on",
                verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1"),
            )
        )
        harness.push(INFO_STATE_UUID, 21.5)
        harness.push(TEXT_STATE_UUID, "hello")
        await watcher.until(lambda: {SWITCH_STATE_UUID, INFO_STATE_UUID, TEXT_STATE_UUID} <= set(watcher.states))
        await watcher.until(lambda: any(event.event_type == "text_state" for event in watcher.events))
        projection: dict[str, Any] = {
            "state_before_updates": before_updates[0],
            "snapshot_before_updates": before_updates[1],
            "structure": _structure_projection(client.structure),
            "result": (result.code, result.value, result.verified),
            "sent": _records(harness.sent),
            "states": {uuid: (value.value, value.confirmed) for uuid, value in watcher.states.items()},
            "text_event": [event.text for event in watcher.events if isinstance(event, TextStateEvent)],
            "events": _event_projection(watcher.events),
        }
        await client.close()
        projection["connection"] = watcher.connection
        projection["state_after_close"] = client.state
    return projection


async def test_the_two_fakes_are_one_behaviour(client_session: aiohttp.ClientSession) -> None:
    """§12.4: one scenario, two fakes, one set of observable results."""
    in_memory = await _run_against_the_fake_client()
    over_loopback = await _run_against_the_loopback(client_session)
    assert in_memory == over_loopback


async def test_the_projection_carries_what_the_scenario_is_about() -> None:
    """The comparison would see a difference: the five synthetic controls, one secured."""
    client = FakeClient()
    await client.connect()
    house = _structure_projection(client.structure)
    assert [entry[0] for entry in house] == [
        "Synthetic Dimmer",
        "Synthetic Secured Button",
        "Synthetic Switch",
        "Synthetic Text",
        "Synthetic Value",
    ]
    assert [entry[2] for entry in house] == [False, True, False, False, False]


async def test_the_comparison_is_not_vacuous() -> None:
    """Drop the echo rule and the read-back changes — so the equality above can fail."""
    client = FakeClient()
    await client.connect()
    await client.start_updates()
    command = Command(
        uuid=SWITCH_ACTION_UUID,
        action="on",
        verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1", timeout=0.05),
    )
    unproven = await client.command(command)
    assert (unproven.value, unproven.verified) == ("0", False)
    client.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID)
    proven = await client.command(command)
    assert (proven.value, proven.verified) == ("1", True)
