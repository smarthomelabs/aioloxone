"""``enablebinstatusupdate``, the initial tables and the per-message header (testing §2, §3).

The vector-pinned knobs of §9.3 load their pins from ``docs/spec/vectors``:
``announce_empty_tables`` sends exactly the frames of
``stream-exact-header-2-empty-value-table`` / ``stream-exact-header-3-empty-text-table``,
and ``file_identifier`` exactly the header shapes of ``stream-header-1-text-file``
/ ``stream-header-0-text-reply``, whose decoded message
``msg-text-file-produces-none`` maps to no event.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest

from aioloxone.protocol import commands
from aioloxone.protocol.framing import MessageType, parse_header
from aioloxone.protocol.ll import LLResponse, parse_ll
from aioloxone.protocol.messages import (
    DaytimerTable,
    KeepaliveReply,
    TextFile,
    TextReply,
    TextTable,
    ValueTable,
    WeatherTable,
    to_contract_events,
)
from aioloxone.structure.parse import parse_structure
from aioloxone.testing import AuthMode

from .conftest import RawClient

Connect = Callable[..., Awaitable[RawClient]]
VECTORS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors"


def _case(name: str, case_id: str) -> dict[str, Any]:
    cases: list[dict[str, Any]] = json.loads((VECTORS / name).read_text(encoding="utf-8"))["cases"]
    return next(case for case in cases if case["id"] == case_id)


def _binary(case: dict[str, Any]) -> list[bytes]:
    return [bytes.fromhex(frame["binary"]) for frame in case["given"]["frames"] if "binary" in frame]


async def _ready(raw: Connect, **config: object) -> RawClient:
    client = await raw(**config)
    await client.authenticate()
    return client


async def test_the_default_answer_is_ack_then_value_then_text(raw: Connect) -> None:
    client = await _ready(raw)
    start = len(client.frames)
    messages = await client.enable_status()
    assert isinstance(messages[0], TextReply)
    ack = parse_ll(messages[0].text)
    assert isinstance(ack, LLResponse)
    assert ack.code == 200
    assert isinstance(messages[1], ValueTable)
    assert isinstance(messages[2], TextTable)
    # Every message is its own exact header followed by its body: six frames.
    frames = client.frames[start:]
    assert [type(frame) for frame in frames] == [bytes, str, bytes, bytes, bytes, bytes]
    for header, body in ((frames[0], frames[1]), (frames[2], frames[3]), (frames[4], frames[5])):
        assert isinstance(header, bytes)
        parsed = parse_header(header)
        assert parsed.estimated is False
        size = len(body.encode()) if isinstance(body, str) else len(body)
        assert parsed.length == size


async def test_initial_tables_accepts_a_subset_in_any_order(raw: Connect) -> None:
    client = await _ready(raw, initial_tables=(MessageType.TEXT_TABLE,))
    messages = await client.enable_status()
    assert [type(message) for message in messages] == [TextReply, TextTable]


async def test_ack_after_tables_puts_the_ack_after_the_first_table(raw: Connect) -> None:
    """Pin ``kit-ack-after-tables`` (fake side): the ``Code 200`` sits after the first table frame."""
    client = await _ready(raw, ack_after_tables=True)
    messages = await client.enable_status()
    assert [type(message) for message in messages] == [ValueTable, TextReply, TextTable]


async def test_ack_after_tables_with_nothing_to_send_still_acks(raw: Connect) -> None:
    client = await _ready(raw, ack_after_tables=True, initial_tables=())
    assert [type(message) for message in await client.enable_status()] == [TextReply]


async def test_announce_empty_tables_sends_the_vector_pinned_zero_length_header(raw: Connect) -> None:
    """Pin ``stream-exact-header-2-empty-value-table`` and ``-3-empty-text-table`` (LC-A.5-2)."""
    client = await _ready(
        raw,
        states={},
        announce_empty_tables=True,
        initial_tables=(
            MessageType.VALUE_TABLE,
            MessageType.TEXT_TABLE,
            MessageType.DAYTIMER_TABLE,
            MessageType.WEATHER_TABLE,
        ),
    )
    start = len(client.frames)
    await client.send(commands.enablebinstatusupdate())
    messages = [await client.message() for _ in range(5)]
    assert [type(message) for message in messages] == [TextReply, ValueTable, TextTable, DaytimerTable, WeatherTable]
    assert all(not message.entries for message in messages[1:])  # type: ignore[union-attr]
    announced = client.frames[start + 2 :]
    expected = [
        *_binary(_case("framing.json", "stream-exact-header-2-empty-value-table")),
        *_binary(_case("framing.json", "stream-exact-header-3-empty-text-table")),
    ]
    assert announced[:2] == expected
    assert len(announced) == 4  # header alone, no body frame, for every empty table


async def test_an_empty_table_is_not_announced_by_default(raw: Connect) -> None:
    client = await _ready(raw, states={}, initial_tables=(MessageType.VALUE_TABLE, MessageType.WEATHER_TABLE))
    await client.send(commands.enablebinstatusupdate())
    assert isinstance(await client.message(), TextReply)
    await client.send(commands.keepalive())
    assert isinstance(await client.message(), KeepaliveReply)  # nothing came in between


@pytest.mark.parametrize(
    ("identifier", "vector"), [(1, "stream-header-1-text-file"), (0, "stream-header-0-text-reply")]
)
async def test_file_identifier_selects_the_structure_file_header(raw: Connect, identifier: int, vector: str) -> None:
    """Pin ``kit-file-identifier-0`` (fake side): the file rides identifier 0 or 1, bytes intact."""
    client = await _ready(raw, file_identifier=identifier)
    start = len(client.frames)
    message = await client.file("data/LoxAPP3.json")
    assert isinstance(message, TextFile if identifier == 1 else TextReply)
    header, body = client.frames[start], client.frames[start + 1]
    assert isinstance(header, bytes)
    assert isinstance(body, str)
    pinned = _binary(_case("framing.json", vector))[0]
    assert header[:4] == pinned[:4]  # same identifier, same exact-header shape
    assert parse_header(header).length == len(body.encode())
    structure = parse_structure(body)
    assert structure.last_modified == client.fake.last_modified
    if isinstance(message, TextFile):
        pin = _case("messages.json", "msg-text-file-produces-none")
        assert to_contract_events(message) == tuple(pin["expect"]["events"])


def test_file_identifier_is_0_or_1() -> None:
    from aioloxone.testing import FakeMiniserverConfig

    with pytest.raises(ValueError, match="0 or 1"):
        FakeMiniserverConfig(file_identifier=2)


async def test_an_unauthenticated_structure_request_is_refused_400(raw: Connect) -> None:
    client = await raw()
    await client.key_exchange()
    for line in ("data/LoxAPP3.json", commands.loxappversion3(), commands.enablebinstatusupdate()):
        assert (await client.ll(line)).code == 400


async def test_with_the_gate_off_the_structure_answers_without_authentication(raw: Connect) -> None:
    client = await raw(auth_mode=AuthMode.NONE)
    assert isinstance(await client.file("data/LoxAPP3.json"), TextFile)


async def test_keepalive_answers_identifier_6_without_a_body(raw: Connect) -> None:
    client = await raw()
    start = len(client.frames)
    await client.send(commands.keepalive())
    assert isinstance(await client.message(), KeepaliveReply)
    assert client.frames[start:] == [bytes.fromhex("0306000000000000")]
    assert client.fake.sent[-1].route == "keepalive"


async def test_bootstrap_routes_are_recorded_in_order(raw: Connect) -> None:
    """Pin ``kit-bootstrap-routes`` (fake side, raw client): order recorded, no getcertificate, no POST."""
    client = await raw()
    async with client.session.get(f"{client.fake.url}/jdev/cfg/apiKey") as response:
        assert response.status == 200
    await client.authenticate()
    await client.ll(commands.loxappversion3())
    await client.file("data/LoxAPP3.json")
    await client.enable_status()
    routes = [command.route for command in client.fake.sent]
    assert routes == [
        "jdev/cfg/apiKey",
        "jdev/sys/getPublicKey",
        "jdev/sys/keyexchange",
        "jdev/sys/getkey2",
        "jdev/sys/getjwt",
        "jdev/sps/LoxAPPversion3",
        "data",
        "jdev/sps/enablebinstatusupdate",
    ]
    assert all(not command.route.endswith("getcertificate") for command in client.fake.sent)


@pytest.mark.parametrize("identifier", [0, 1])
async def test_kit_structure_text(raw: Connect, identifier: int) -> None:
    """``kit-structure-text`` (K5): exactly that text under the file header; the version token unchanged."""
    text = "garbage, not JSON — ünïcode"
    client = await _ready(raw, structure_text=text, file_identifier=identifier)
    assert (await client.ll(commands.loxappversion3())).value == client.fake.last_modified
    start = len(client.frames)
    await client.file("data/LoxAPP3.json")
    header, body = client.frames[start], client.frames[start + 1]
    assert body == text
    assert isinstance(header, bytes)
    assert int(parse_header(header).type) == identifier
    assert parse_header(header).length == len(text.encode())
    client.fake.config.structure_text = None  # unset: the structure is served again
    message = await client.file("data/LoxAPP3.json")
    assert parse_structure(message.text).last_modified == client.fake.last_modified  # type: ignore[union-attr]
