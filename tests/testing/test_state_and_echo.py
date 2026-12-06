"""State movement on the fake: push, push_text, feed, echo and the zero trap (testing §5.2, §5.3).

A test asserts on ``fake.states`` or on a pushed table, never on the ack
alone: an unknown command, control or action answers ``Code 200`` with
``"0"`` exactly like a real zero (protocol preamble).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from aioloxone.protocol import commands, messages, tables
from aioloxone.structure import parse
from aioloxone.testing import (
    CATEGORY_UUID,
    DEFAULT_ICON_UUID,
    DEFAULT_LAST_MODIFIED,
    DIMMER_UUID,
    DIMMER_VALUE_UUID,
    INFO_STATE_UUID,
    INFO_UUID,
    ROOM_UUID,
    SECURED_ACTION_UUID,
    SECURED_UUID,
    SWITCH_ACTION_UUID,
    SWITCH_STATE_UUID,
    SWITCH_UUID,
    TEXT_STATE_UUID,
    TEXT_UUID,
    default_states,
    default_structure,
)

from .conftest import RawClient

Connect = Callable[..., Awaitable[RawClient]]


async def _streaming(raw: Connect, **config: object) -> RawClient:
    client = await raw(**config)
    await client.authenticate()
    await client.enable_status()
    return client


def test_the_default_structure_parses_and_names_every_constant() -> None:
    structure = parse.parse_structure(default_structure())
    assert structure.last_modified == DEFAULT_LAST_MODIFIED
    controls = structure.controls
    assert set(controls) == {SWITCH_UUID, DIMMER_UUID, INFO_UUID, TEXT_UUID, SECURED_UUID}
    assert controls[SWITCH_UUID].uuid_action == SWITCH_ACTION_UUID
    assert controls[SECURED_UUID].uuid_action == SECURED_ACTION_UUID
    assert controls[SECURED_UUID].is_secured is True
    assert controls[TEXT_UUID].states["textAndIcon"] == TEXT_STATE_UUID
    assert controls[DIMMER_UUID].states["position"] == DIMMER_VALUE_UUID
    assert controls[INFO_UUID].states["value"] == INFO_STATE_UUID
    document = default_structure(last_modified="2026-02-02 02:02:02")
    assert document["lastModified"] == "2026-02-02 02:02:02"
    assert ROOM_UUID in document["rooms"]
    assert CATEGORY_UUID in document["cats"]


def test_default_structure_and_states_are_fresh_copies() -> None:
    one, two = default_structure(), default_structure()
    one["controls"].clear()
    assert two["controls"]
    states = default_states()
    states[SWITCH_STATE_UUID] = 9.0
    assert default_states()[SWITCH_STATE_UUID] == 0.0
    assert isinstance(default_states()[TEXT_STATE_UUID], str)
    assert DEFAULT_ICON_UUID not in default_states()


async def test_an_io_write_without_an_echo_rule_changes_nothing(raw: Connect) -> None:
    """The ``Code 200`` trap applied to the fake: accepted, ``"0"``, no state moved."""
    client = await raw()
    await client.authenticate()
    before = dict(client.fake.states)
    for line in (
        commands.io(SWITCH_ACTION_UUID, "on"),
        commands.io("0f1e0000-0000-0099-ffff000000000001", "on"),
        "jdev/sps/io",
        "jdev/sys/nosuchword",
    ):
        reply = await client.ll(line)
        assert (reply.code, reply.value) == (200, "0")
    assert client.fake.states == before


async def test_an_echo_rule_moves_the_state_and_pushes_it(raw: Connect) -> None:
    client = await _streaming(raw)
    client.fake.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID, 1.0)
    reply = await client.ll(commands.io(SWITCH_ACTION_UUID, "on"))
    assert (reply.code, reply.value) == (200, "1")
    assert client.fake.states[SWITCH_STATE_UUID] == 1.0
    assert await client.message() == messages.ValueTable(
        entries=(tables.StateEntry(uuid=SWITCH_STATE_UUID, value=1.0),)
    )
    # Another action of the same control does not match the rule.
    assert (await client.ll(commands.io(SWITCH_ACTION_UUID, "off"))).value == "0"


async def test_an_echo_without_a_value_takes_the_actions_number(raw: Connect) -> None:
    client = await raw()
    await client.authenticate()
    client.fake.echo(DIMMER_UUID, None, DIMMER_VALUE_UUID)
    assert (await client.ll(commands.io(DIMMER_UUID, "42.5"))).value == "42.5"
    assert client.fake.states[DIMMER_VALUE_UUID] == 42.5
    for action in ("up", "inf"):
        assert (await client.ll(commands.io(DIMMER_UUID, action))).value == "0"
    assert client.fake.states[DIMMER_VALUE_UUID] == 42.5
    assert (await client.ll(commands.io(DIMMER_UUID, "on"))).value == "1"
    assert (await client.ll(commands.io(DIMMER_UUID, "Off"))).value == "0"
    assert client.fake.states[DIMMER_VALUE_UUID] == 0.0


async def test_an_echo_with_a_text_value_moves_a_text_state(raw: Connect) -> None:
    client = await _streaming(raw)
    client.fake.echo(TEXT_UUID, "set", TEXT_STATE_UUID, "hello")
    assert (await client.ll(commands.io(TEXT_UUID, "set"))).value == "hello"
    pushed = await client.message()
    assert pushed == messages.TextTable(
        entries=(tables.TextEntry(uuid=TEXT_STATE_UUID, icon_uuid=DEFAULT_ICON_UUID, text="hello"),)
    )


async def test_an_empty_action_segment_clears_a_text_state(raw: Connect) -> None:
    """The cleared-text wire form: ``jdev/sps/io/{uuid}/`` with an empty segment.

    The empty text value travels as the empty final segment (README §Command
    construction; [I — **LC-A.9-9**] for firmware acceptance). Proof is the
    read-back: the text state moves to ``""`` and the push carries it — the
    ``Code 200`` alone proves nothing (protocol preamble).
    """
    client = await _streaming(raw)
    client.fake.push_text(TEXT_STATE_UUID, "to clear")
    await client.message()
    client.fake.echo(TEXT_UUID, "", TEXT_STATE_UUID, "")
    assert (await client.ll(commands.io(TEXT_UUID, ""))).code == 200
    assert client.fake.states[TEXT_STATE_UUID] == ""
    assert await client.message() == messages.TextTable(
        entries=(tables.TextEntry(uuid=TEXT_STATE_UUID, icon_uuid=DEFAULT_ICON_UUID, text=""),)
    )


async def test_push_picks_the_table_by_type_and_push_text_names_the_icon(raw: Connect) -> None:
    client = await _streaming(raw)
    client.fake.push(INFO_STATE_UUID, 3)
    assert await client.message() == messages.ValueTable(entries=(tables.StateEntry(uuid=INFO_STATE_UUID, value=3.0),))
    icon = "0f1e0000-0000-00ff-ffff000000000002"
    client.fake.push_text(TEXT_STATE_UUID, "a", icon_uuid=icon)
    assert await client.message() == messages.TextTable(
        entries=(tables.TextEntry(uuid=TEXT_STATE_UUID, icon_uuid=icon, text="a"),)
    )
    client.fake.push(TEXT_STATE_UUID, "b")  # a str keeps the icon the state last carried
    assert await client.message() == messages.TextTable(
        entries=(tables.TextEntry(uuid=TEXT_STATE_UUID, icon_uuid=icon, text="b"),)
    )
    assert client.fake.states[TEXT_STATE_UUID] == "b"


async def test_feed_and_set_states_never_broadcast(raw: Connect) -> None:
    client = await _streaming(raw)
    seen = len(client.messages)
    client.fake.feed(INFO_STATE_UUID, 7.0)
    client.fake.set_states({SWITCH_STATE_UUID: 1.0})
    client.fake.set_last_modified("2026-03-03 03:03:03")
    assert (await client.ll(commands.loxappversion3())).value == "2026-03-03 03:03:03"
    assert client.fake.last_modified == "2026-03-03 03:03:03"
    assert client.fake.states[INFO_STATE_UUID] == 7.0
    assert client.fake.states[SWITCH_STATE_UUID] == 1.0
    assert not [
        message for message in client.messages[seen:] if isinstance(message, (messages.ValueTable, messages.TextTable))
    ]


async def test_pushes_only_reach_sockets_that_enabled_status_updates(raw: Connect) -> None:
    listening = await _streaming(raw)
    quiet = await raw(fake=listening.fake)
    await quiet.authenticate()
    listening.fake.push(INFO_STATE_UUID, 1.0)
    assert isinstance(await listening.message(), messages.ValueTable)
    assert (await quiet.ll(commands.loxappversion3())).code == 200
    assert not [message for message in quiet.messages if isinstance(message, messages.ValueTable)]


async def test_a_custom_structure_and_states_are_served(raw: Connect) -> None:
    structure = default_structure(last_modified="custom")
    structure["controls"] = {}
    client = await raw(structure=structure, states={"0f1e0000-0000-0099-ffff000000000002": 2.0})
    await client.authenticate()
    assert (await client.ll(commands.loxappversion3())).value == "custom"
    status_messages = await client.enable_status()
    assert status_messages[1] == messages.ValueTable(
        entries=(tables.StateEntry(uuid="0f1e0000-0000-0099-ffff000000000002", value=2.0),)
    )
    # A structure without controls: nothing is secured, the write answers the zero.
    assert (await client.ll(commands.io(SECURED_ACTION_UUID, "pulse"))).value == "0"


async def test_a_structure_without_ms_info_or_controls_section_is_served_as_is(raw: Connect) -> None:
    client = await raw(structure={"lastModified": "bare", "controls": []})
    await client.authenticate()
    assert (await client.ll(commands.io(SECURED_ACTION_UUID, "pulse"))).value == "0"
    message = await client.file("data/LoxAPP3.json")
    assert message.text == '{"lastModified":"bare","controls":[]}'  # type: ignore[union-attr]
