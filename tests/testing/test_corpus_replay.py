"""Corpus replay: a recorded (or synthetic) session drives the fake as-is.

``FakeMiniserver.from_corpus`` is how a conformance entry becomes a runnable
device: the entry's ``structure.json`` is served, its ``"in"`` frames go out
after ``enablebinstatusupdate``, and its ``commands.jsonl`` becomes the
expectation :meth:`FakeMiniserver.assert_sent_matches_corpus` checks.

``tests/corpus/sample-minimal`` is the fixture — one value table, one text
table and one keepalive, all synthetic — ``ll-dialects`` covers the replay of
recorded *text* frames, and a temporary entry with a ``structure.json`` covers
the half the shipped entries do not have.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final

import aiohttp
import pytest

from aioloxone.protocol import commands
from aioloxone.protocol.ll import BareJson, HtmlError, LLResponse
from aioloxone.protocol.messages import KeepaliveReply, TextTable, ValueTable
from aioloxone.protocol.tables import TextEntry, decode_text_table, decode_value_table
from aioloxone.testing import (
    SWITCH_STATE_UUID,
    FakeMiniserver,
    FakeMiniserverConfig,
    default_structure,
    load_corpus,
    run_fake_miniserver,
)

from .harness import DriverFactory

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Any

    from aioloxone.testing import FakeMiniserverFactory


SAMPLE: Final = Path(__file__).parents[1] / "corpus" / "sample-minimal"

#: The entry that recorded the LL reply dialects, for text-frame replay.
LL_DIALECTS: Final = Path(__file__).parents[1] / "corpus" / "ll-dialects"

#: The state the one command of ``sample-minimal`` addresses.
SAMPLE_UUID: Final = "c0ffee00-0001-0002-030405060708090a"

#: A control the entry never mentions.
OTHER_UUID: Final = "c0ffee99-0001-0002-030405060708090f"

#: How a secured login command is recorded: the hash is a placeholder.
JWT_WIRE: Final = "jdev/sys/getjwt/{hash}/loxone/4/client-uuid/aioloxone"

#: The one command ``sample-minimal/commands.jsonl`` records.
SAMPLE_WIRE: Final = commands.io(SAMPLE_UUID, "on")


async def test_the_recorded_frames_go_out_after_subscribing(
    fake_miniserver_factory: FakeMiniserverFactory,
    driver_factory: DriverFactory,
) -> None:
    """[D p. 19-20] header frame then payload frame, per recorded message.

    The point of the test is that splitting one logical message over two
    websocket frames still decodes to the message the entry recorded — which is
    what a replayer that sends one frame per message gets wrong.
    """
    fake = await fake_miniserver_factory.create(corpus=SAMPLE)
    client = await driver_factory.create(fake)
    await client.keyexchange(client.http)
    ack, tables = await client.enable_status_updates(tables=2)
    assert isinstance(ack, LLResponse)
    assert [type(table) for table in tables] == [ValueTable, TextTable]
    values, texts = tables
    assert isinstance(values, ValueTable)
    assert values.entries[0].uuid == "c0ffee00-0001-0002-030405060708090a"
    assert values.entries[0].value == 23.5
    assert isinstance(texts, TextTable)
    assert texts.entries[0].text == "synthetic text"
    assert isinstance(await client.next_frame(), KeepaliveReply)  # the third recorded frame


async def test_the_replayed_frames_are_the_recorded_ones(
    fake_miniserver_factory: FakeMiniserverFactory,
    driver_factory: DriverFactory,
) -> None:
    """Byte-level: each replayed message decodes to the entry's own payload."""
    corpus = load_corpus(SAMPLE)
    fake = await fake_miniserver_factory.create(corpus=SAMPLE)
    client = await driver_factory.create(fake)
    await client.keyexchange(client.http)
    _, tables = await client.enable_status_updates(tables=2)
    recorded = [frame for frame in corpus.frames if frame.direction == "in"]
    assert len(recorded) >= 2
    values, texts = tables
    assert isinstance(values, ValueTable)
    assert isinstance(texts, TextTable)
    assert values.entries == tuple(decode_value_table(recorded[0].payload_bytes()))
    assert texts.entries == tuple(decode_text_table(recorded[1].payload_bytes()))


async def test_assert_sent_matches_corpus_passes_once_the_command_was_sent(
    fake_miniserver_factory: FakeMiniserverFactory,
    driver_factory: DriverFactory,
) -> None:
    """The recorded session is reproducible: send it, and the check is satisfied."""
    fake = await fake_miniserver_factory.create(corpus=SAMPLE)
    client = await driver_factory.create(fake)
    await client.keyexchange(client.http)
    with pytest.raises(AssertionError, match=SAMPLE_WIRE):
        fake.assert_sent_matches_corpus()
    await client.send(SAMPLE_WIRE)
    fake.assert_sent_matches_corpus()


async def test_assert_sent_matches_corpus_names_what_is_missing(
    fake_miniserver_factory: FakeMiniserverFactory,
) -> None:
    """A failing expectation points at the command, not at the fake's internals."""
    fake = await fake_miniserver_factory.create(corpus=SAMPLE)
    with pytest.raises(AssertionError) as error:
        fake.assert_sent_matches_corpus()
    assert SAMPLE_WIRE in str(error.value)


async def test_an_encrypted_command_satisfies_the_plain_expectation(
    fake_miniserver_factory: FakeMiniserverFactory,
    driver_factory: DriverFactory,
) -> None:
    """The corpus records the *logical* command; the wire carries the envelope.

    Matching happens on the decrypted text, so a client that encrypts (which
    the real one always does for some commands) still satisfies the entry.
    """
    fake = await fake_miniserver_factory.create(corpus=SAMPLE)
    client = await driver_factory.create(fake)
    await client.keyexchange(client.http)
    await client.send(SAMPLE_WIRE, encrypted=True)
    fake.assert_sent_matches_corpus()
    assert fake.sent[-1].encrypted is True


async def test_create_refuses_a_config_and_a_corpus_together(
    fake_miniserver_factory: FakeMiniserverFactory,
) -> None:
    """The corpus carries its own structure and states: silently ignoring a
    config next to it would be a trap."""
    with pytest.raises(TypeError, match="not both"):
        await fake_miniserver_factory.create(FakeMiniserverConfig(), corpus=SAMPLE)


def test_from_corpus_falls_back_to_the_synthetic_structure(tmp_path: Path) -> None:
    """An entry without ``structure.json`` still runs — on the synthetic device."""
    fake = FakeMiniserver.from_corpus(SAMPLE)
    assert fake.config.structure is None
    assert fake.config.corpus is not None
    assert fake.config.corpus.name == "sample-minimal"


def test_an_entry_with_a_structure_serves_it(tmp_path: Path) -> None:
    """``structure.json`` wins over the synthetic default, states and all."""
    entry = _write_corpus_entry(tmp_path)
    fake = FakeMiniserver.from_corpus(entry)
    assert fake.last_modified == "2026-02-02T00:00:00"
    assert set(fake.states) == {"c0ffee20-0001-0002-030405060708090e"}
    assert fake.states["c0ffee20-0001-0002-030405060708090e"] == 0.0


def test_an_explicit_structure_still_wins_over_the_corpus(tmp_path: Path) -> None:
    """The config is the last word, so a test can override an entry."""
    entry = _write_corpus_entry(tmp_path)
    fake = FakeMiniserver.from_corpus(entry, structure=default_structure(last_modified="2026-03-03T00:00:00"))
    assert fake.last_modified == "2026-03-03T00:00:00"
    assert SWITCH_STATE_UUID in fake.states


async def test_the_recorded_structure_is_the_one_served(tmp_path: Path) -> None:
    """A client fetching the structure file gets the entry's document back."""
    entry = _write_corpus_entry(tmp_path)
    async with (
        run_fake_miniserver(FakeMiniserverConfig(corpus=load_corpus(entry))) as fake,
        aiohttp.ClientSession() as session,
        session.get(f"{fake.url}/data/LoxAPP3.json") as response,
    ):
        served = await response.json()
    assert served["lastModified"] == "2026-02-02T00:00:00"
    assert served["controls"]["c0ffee21-0001-0002-030405060708090f"]["type"] == "Switch"


def _write_corpus_entry(tmp_path: Path) -> Path:
    """Build the one corpus entry the shipped entries lack: with a structure."""
    return _entry(
        tmp_path,
        "with-structure",
        structure={
            "lastModified": "2026-02-02T00:00:00",
            "LastModified": "2026-02-02T00:00:00",
            "controls": {
                "c0ffee21-0001-0002-030405060708090f": {
                    "name": "Corpus Switch",
                    "type": "Switch",
                    "uuidAction": "c0ffee22-0001-0002-0304050607080910",
                    "states": {"value": "c0ffee20-0001-0002-030405060708090e"},
                }
            },
        },
    )


async def test_replay_does_not_invent_states_of_its_own(
    fake_miniserver_factory: FakeMiniserverFactory,
    driver_factory: DriverFactory,
) -> None:
    """A replay answers with the recorded frames, not the synthetic snapshot.

    Otherwise a conformance test would see extra events the entry never
    recorded and blame the client for consuming them.
    """
    fake = await fake_miniserver_factory.create(corpus=SAMPLE)
    client = await driver_factory.create(fake)
    await client.keyexchange(client.http)
    _, tables = await client.enable_status_updates(tables=2)
    values = tables[0]
    assert isinstance(values, ValueTable)
    assert [entry.uuid for entry in values.entries] == ["c0ffee00-0001-0002-030405060708090a"]
    assert isinstance(await client.next_frame(), KeepaliveReply)
    assert await client.is_silent() is True


async def test_another_command_does_not_satisfy_the_expectation(
    fake_miniserver_factory: FakeMiniserverFactory,
    driver_factory: DriverFactory,
) -> None:
    """Near misses are misses: the check compares the control *and* the action.

    Both commands are answered ``Code 200`` like the recorded one, so a fake
    that only counted replies would call the session reproducible.
    """
    fake = await fake_miniserver_factory.create(corpus=SAMPLE)
    client = await driver_factory.create(fake)
    await client.keyexchange(client.http)
    wrong_action = commands.io(SAMPLE_UUID, "off")  # right control, wrong action
    wrong_control = commands.io(OTHER_UUID, "on")  # right action, wrong control
    await client.send(wrong_action)
    await client.send(wrong_control)
    assert [entry.command for entry in fake.sent[-2:]] == [wrong_action, wrong_control]

    with pytest.raises(AssertionError, match=SAMPLE_WIRE):
        fake.assert_sent_matches_corpus()


async def test_the_recorded_text_frames_are_replayed_verbatim(
    fake_miniserver_factory: FakeMiniserverFactory,
    driver_factory: DriverFactory,
) -> None:
    """A ``kind=text`` frame goes out as one websocket message, unparsed. [D p. 19-20]

    ``ll-dialects`` recorded the reply dialects of fw 17; replaying them through
    a socket and parsing them again with A.4's parser must give the same replies
    the unit tests decode straight from the file — the fake is a transport, not
    a re-encoder.
    """
    fake = await fake_miniserver_factory.create(corpus=LL_DIALECTS)
    client = await driver_factory.create(fake)
    await client.keyexchange(client.http)
    ack, tables = await client.enable_status_updates(tables=0)
    assert isinstance(ack, LLResponse)  # the ack, before anything was replayed
    assert tables == []  # the entry records no binary frames

    replayed = [await client.next_reply() for _ in range(5)]
    assert [type(reply) for reply in replayed] == [LLResponse, LLResponse, BareJson, HtmlError, BareJson]
    io_reply = replayed[1]
    assert isinstance(io_reply, LLResponse)
    assert io_reply.control == "jdev/sps/io/c0ffee60-0001-0002-030405060708090b/on"
    assert io_reply.value == "1.0"
    missing_route = replayed[3]
    assert isinstance(missing_route, HtmlError)
    assert missing_route.code == 404


async def test_unreadable_controls_are_skipped_not_fatal(
    tmp_path: Path,
    fake_miniserver_factory: FakeMiniserverFactory,
    driver_factory: DriverFactory,
) -> None:
    """A structure the fake cannot fully read still runs the device.

    A hand-authored corpus entry carries typos; the fake zeroes the states it
    understands, ignores the rest instead of refusing to start, and takes the
    text row's icon from the control that named it. [D v16.0 p. 21]
    """
    fake = await fake_miniserver_factory.create(corpus=_ragged_structure_entry(tmp_path))
    client = await driver_factory.create(fake)
    await client.keyexchange(client.http)
    assert fake.states == {STATE_READABLE: 0.0, STATE_TEXT: ""}

    _, tables = await client.enable_status_updates(tables=2)
    values, texts = tables
    assert isinstance(values, ValueTable)
    assert [(entry.uuid, entry.value) for entry in values.entries] == [(STATE_READABLE, 0.0)]
    assert isinstance(texts, TextTable)
    assert texts.entries == (TextEntry(uuid=STATE_TEXT, icon_uuid=STATE_ICON, text=""),)


def _ragged_structure_entry(tmp_path: Path) -> Path:
    """An entry whose structure names two states and three broken controls."""
    return _entry(
        tmp_path,
        "ragged-structure",
        structure={
            "lastModified": "2026-02-02T00:00:00",
            "controls": {
                "readable": {"name": "Switch", "type": "Switch", "states": {"value": STATE_READABLE}},
                "textual": {
                    "name": "Status",
                    "type": "InfoOnlyAnalog",
                    "icon": STATE_ICON,
                    "states": {"textState": STATE_TEXT},
                },
                "not-a-control": "just a string",
                "no-states": {"name": "States as a string", "type": "Switch", "states": "nope"},
                "odd-state": {"name": "Numeric uuid", "type": "Switch", "states": {"value": 7}},
            },
        },
    )


async def test_a_recorded_secured_command_matches_the_real_wire(
    tmp_path: Path,
    fake_miniserver_factory: FakeMiniserverFactory,
    driver_factory: DriverFactory,
) -> None:
    """``commands.jsonl`` writes ``{hash}``; the wire carries the real one.

    The placeholder exists so an entry never records a credential (docs/corpus.md),
    so the auth commands are matched on their command word instead [design].
    """
    entry = _entry(
        tmp_path,
        "auth-session",
        commands=json.dumps({"call": {"uuid": "loxone", "action": "jwt"}, "wire": JWT_WIRE, "secured": True}) + "\n",
    )
    fake = await fake_miniserver_factory.create(corpus=entry)
    with pytest.raises(AssertionError, match="getjwt"):
        fake.assert_sent_matches_corpus()

    client = await driver_factory.create(fake)
    await client.authenticate(datetime.now(UTC), http=client.http)
    fake.assert_sent_matches_corpus()
    assert any(entry_.route == "jdev/sys/getjwt" for entry_ in fake.sent)

    # the placeholder only excuses the hash: another user in the record stays red
    other = await fake_miniserver_factory.create(
        corpus=_entry(
            tmp_path,
            "wrong-user",
            commands=(
                json.dumps(
                    {
                        "call": {"uuid": "someone-else", "action": "jwt"},
                        "wire": JWT_WIRE.replace("loxone", "someone-else"),
                        "secured": True,
                    }
                )
                + "\n"
            ),
        )
    )
    wrong = await driver_factory.create(other)
    await wrong.authenticate(datetime.now(UTC), http=client.http)
    with pytest.raises(AssertionError, match="someone-else"):
        other.assert_sent_matches_corpus()


def _entry(
    tmp_path: Path,
    name: str,
    *,
    frames: str = "",
    commands: str = "",
    structure: Mapping[str, Any] | None = None,
) -> Path:
    """Write a synthetic corpus entry directory and return its path."""
    directory = tmp_path / name
    directory.mkdir()
    (directory / "meta.json").write_text(json.dumps(_META))
    (directory / "frames.jsonl").write_text(frames)
    if commands:
        (directory / "commands.jsonl").write_text(commands)
    if structure is not None:
        (directory / "structure.json").write_text(json.dumps(structure))
    return directory


_META: Final = {
    "schema": 1,
    "source": "synthetic",
    "date": "2026-02-02",
    "evidence": "D",
    "redaction": {"tool": "hand-built", "version": "n/a"},
}


STATE_READABLE: Final = "c0ffee30-0001-0002-0304050607080911"
STATE_TEXT: Final = "c0ffee31-0001-0002-0304050607080912"
#: Named by the entry's text control, so the default icon cannot mask it.
STATE_ICON: Final = "c0ffee32-0001-0002-0304050607080913"
