"""Round 2 of the WP-A.6 review: failure edges a pass must report, and the text-state redaction step.

* a file answer that is not the announced structure never becomes the structure
  and is never stored (transport §3.4);
* a pass ending while ``start_updates()`` waits raises that pass's error at once
  (CG-G10-1 interim rule 4);
* ``close()`` during the HTTP phase stops the pass (transport §7.6);
* the bootstrap budget never retries a TLS failure (transport §3.3);
* a token refresh never runs while the file request is outstanding;
* credential-bearing text states are redacted before the cache and before
  delivery (owner ruling 2026-11-10; structure.md SR-7.1, SR-7.6).
"""

# ruff: noqa: SLF001 - white-box tests of the pump's late-reply guard

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp
import pytest
from aiohttp import web

from aioloxone.contract import StateValue, TextStateEvent, TokenData
from aioloxone.errors import (
    LoxoneConnectionError,
    LoxoneProtocolError,
    LoxoneTimeoutError,
    LoxoneUnsupportedError,
    LoxoneUserBlockedError,
)
from aioloxone.protocol import auth as auth_module
from aioloxone.protocol.auth import Authenticated, AuthMachine, Emit
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.ll import Dialect, LLResponse
from aioloxone.structure import REDACTION, StructureIndex, parse_structure
from aioloxone.testing import FakeMiniserver, Fault, default_states, default_structure
from aioloxone.transport import MiniserverClient
from aioloxone.transport import session as session_module
from aioloxone.transport.http import ApiKeyInfo, HttpApi, check_firmware_floor
from aioloxone.transport.rules import fenc_value
from aioloxone.transport.websocket import WebsocketChannel

from .conftest import InstantClock, ManualClock, eventually, make_client, settle, spec_config

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")

NFC_UUID = "c0ffee30-0001-0002-0304050607080901"
NFC_CODE_UUID = "c0ffee31-0001-0002-0304050607080902"
NFC_LEARN_UUID = "c0ffee32-0001-0002-0304050607080903"


class MemoryStore:
    """A structure store kept in memory (the CG-G10-3 seam)."""

    def __init__(self, stored: tuple[bytes, str] | None = None) -> None:
        self.stored = stored
        self.saved: list[tuple[bytes, str]] = []

    async def load(self) -> tuple[bytes, str] | None:
        return self.stored

    async def save(self, body: bytes, last_modified: str) -> None:
        self.saved.append((body, last_modified))
        self.stored = (body, last_modified)


# ---------------------------------------------------------------- the structure answer


@pytest.mark.parametrize(
    "answer",
    [None, '["not", "a structure"]', "garbage, not JSON"],
    ids=["ll-refusal", "json-not-a-structure", "unparsable"],
)
async def test_a_file_answer_that_is_not_the_structure_fails_the_pass(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any], answer: str | None
) -> None:
    # ``structure_text`` serves raw text as the file (testing §3, K5); the LL
    # refusal is an LL fault routed to the file request (testing §4.1a).
    fake = await fake_factory(spec_config(structure_text=answer))
    if answer is None:
        fake.inject(Fault.LL_CODE_503, route="data/LoxAPP3.json")
    store = MemoryStore()
    client = make_client(fake, http, structure_store=store)
    clients.append(client)
    # Each answer fails the pass at once, never by waiting out the 60 s file
    # timeout: the refusal echoes the file request (P.7b review item 7).
    async with asyncio.timeout(10):
        with pytest.raises(LoxoneConnectionError) as caught:
            await client.connect()
    assert not isinstance(caught.value, LoxoneTimeoutError)
    assert store.saved == []
    with pytest.raises(LoxoneConnectionError):
        _ = client.structure
    assert [sent.command for sent in fake.sent if sent.route == "data"] == ["data/LoxAPP3.json"]
    await eventually(lambda: fake.connections == 0)


async def test_a_corrupt_cached_document_is_downloaded_again(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    store = MemoryStore((b'{"LL": {"control": "x", "Code": "500", "value": "0"}}', fake.last_modified))
    client = make_client(fake, http, structure_store=store)
    clients.append(client)
    await client.connect()
    assert [sent.command for sent in fake.sent].count("data/LoxAPP3.json") == 1
    assert client.structure.last_modified == fake.last_modified
    assert len(client.structure.controls) > 0
    assert store.saved[-1][1] == fake.last_modified


# ---------------------------------------------------------------- the table window


async def test_a_4003_close_during_the_table_window_is_the_fatal_error(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake = await fake_factory(spec_config(initial_tables=(MessageType.VALUE_TABLE,)))
    clock = ManualClock()
    # The window runs on the injected clock (WP-A.7: one clock for the window and
    # the arrivals), so it must outlast the 31 s this test advances.
    client = make_client(fake, http, clock=clock, initial_tables_window=60.0)
    clients.append(client)
    await client.connect()
    task = asyncio.create_task(client.start_updates())
    await eventually(lambda: any(sent.route == "jdev/sps/enablebinstatusupdate" for sent in fake.sent))
    await settle()
    fake.inject(Fault.CLOSE_CODE, code=4003)
    started = time.monotonic()
    await clock.advance(31)  # the keepalive is the next command: the server closes 4003
    with pytest.raises(LoxoneUserBlockedError):
        await task
    assert time.monotonic() - started < 1.0


async def test_close_during_the_table_window_returns_promptly(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake = await fake_factory(spec_config(initial_tables=(MessageType.VALUE_TABLE,)))
    client = make_client(fake, http, initial_tables_window=5.0)
    clients.append(client)
    await client.connect()
    task = asyncio.create_task(client.start_updates())
    await eventually(lambda: any(sent.route == "jdev/sps/enablebinstatusupdate" for sent in fake.sent))
    started = time.monotonic()
    await client.close()
    with pytest.raises(LoxoneConnectionError):
        await task
    assert time.monotonic() - started < 1.0


# ---------------------------------------------------------------- close, late replies, auth guard


async def test_close_during_the_http_phase_stops_the_pass(
    fake: FakeMiniserver, http: aiohttp.ClientSession, request_log: Any, clients: list[Any]
) -> None:
    async def slow(command: str, args: tuple[str, ...], device: Any) -> None:
        del command, args, device
        await asyncio.sleep(0.4)  # the probe takes a moment, so close() lands inside the HTTP phase
        # None: the core probe answer follows (testing §5.4)

    fake.add_handler("jdev/cfg/apiKey", slow)
    client = make_client(fake, http)
    clients.append(client)
    task = asyncio.create_task(client.connect())
    await eventually(lambda: request_log.paths == ["/jdev/cfg/apiKey"])
    await client.close()
    with pytest.raises(LoxoneConnectionError):
        await task
    await asyncio.sleep(0.5)  # past the slow probe: nothing may follow it
    assert request_log.paths == ["/jdev/cfg/apiKey"]
    # The fake records the probe itself (testing §5.1), and nothing after it.
    assert [(sent.route, sent.transport) for sent in fake.sent] == [("jdev/cfg/apiKey", "http")]


async def test_a_late_unreadable_reply_after_a_timeout_does_not_end_the_pass(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = make_client(fake, http)
    clients.append(client)
    await client.connect()
    entry = client._router.expect("jdev/sys/getvisusalt/user", "fenc")
    entry.future.cancel()  # the command's own timeout already gave up on it
    client._route_text('{"LL": {"control": "dev/sys/getvisusalt/user", "Code": "200", "value": "!!"}}')
    assert client._channel is not None
    assert not client._channel.closed


class SilentMachine(AuthMachine):
    """An auth machine that never says ``Authenticated`` (a §4.10 row that forgets it)."""

    def on_reply(self, reply: Any, now: Any) -> list[Any]:
        actions = super().on_reply(reply, now)
        return [
            action for action in actions if not (isinstance(action, Emit) and isinstance(action.event, Authenticated))
        ]


async def test_the_pass_learns_authentication_only_from_the_machine(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_module, "AuthMachine", SilentMachine)
    client = make_client(fake, http)
    clients.append(client)
    with pytest.raises(LoxoneConnectionError, match="authentication did not complete"):
        await client.connect()
    assert "jdev/sps/LoxAPPversion3" not in [sent.route for sent in fake.sent]


# ---------------------------------------------------------------- TLS, refresh ordering


async def test_a_tls_failure_is_not_retried(serve: Any, http: aiohttp.ClientSession) -> None:
    async def answer(_: web.Request) -> web.Response:
        return web.Response(text="plain HTTP only")

    app = web.Application()
    app.router.add_get("/jdev/cfg/apiKey", answer)
    plain = await serve(app)
    clock = InstantClock()
    tls_target = type(plain)(scheme="https", host=plain.host, port=plain.port)
    api = HttpApi(http, tls_target, ssl=True, sleep=clock.sleep)
    with pytest.raises(LoxoneConnectionError, match="TLS handshake"):
        await api.probe_api_key()
    assert clock.sleeps == []


async def test_no_refresh_runs_while_the_file_is_outstanding(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = await fake_factory(spec_config(token_ttl=timedelta(seconds=1)))
    file_answered: list[float] = []

    async def delayed(command: str, args: tuple[str, ...], device: Any) -> None:
        del command, args, device
        await asyncio.sleep(1.5)  # longer than the 1 s token's refresh point
        file_answered.append(time.monotonic())

    fake.add_handler("data/LoxAPP3.json", delayed)
    client = make_client(fake, http)
    clients.append(client)
    during_file: list[int] = []
    original = WebsocketChannel.send_text

    async def recording(channel: WebsocketChannel, text: str) -> None:
        waiter = client._file_waiter
        if waiter is not None and not waiter.done() and text != "data/LoxAPP3.json":
            during_file.append(len(text))  # anything sent while the file request is outstanding
        await original(channel, text)

    monkeypatch.setattr(WebsocketChannel, "send_text", recording)
    await client.connect()
    assert file_answered  # the file really was held past the refresh point
    await eventually(lambda: "jdev/sys/refreshjwt" in [sent.route for sent in fake.sent], rounds=600)
    assert during_file == []


# ---------------------------------------------------------------- credential text states


def _structure_with_reader() -> dict[str, Any]:
    """Return the default structure plus one NFC reader with a ``lastcode`` state."""
    structure = default_structure()
    room = next(iter(structure["rooms"]))
    structure["controls"][NFC_UUID] = {
        "name": "Test Reader",
        "type": "NfcCodeTouch",
        "uuidAction": NFC_UUID,
        "room": room,
        "isSecured": False,
        "states": {"lastcode": NFC_CODE_UUID},
    }
    return structure


async def test_credential_text_states_are_never_cached_or_delivered_raw(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake = await fake_factory(spec_config(structure=_structure_with_reader(), states=default_states()))
    client = make_client(fake, http)
    clients.append(client)
    values: list[StateValue] = []
    texts: list[str] = []
    client.subscribe(NFC_CODE_UUID, values.append)
    client.subscribe_events(lambda event: texts.append(event.text) if isinstance(event, TextStateEvent) else None)
    await client.connect()
    await client.start_updates()
    secret_code = "135790"  # noqa: S105 - a synthetic NFC code the test hunts for
    fake.push(NFC_CODE_UUID, secret_code)
    await eventually(lambda: bool(values))
    assert values[0].value == REDACTION
    snapshot = client.snapshot()
    assert snapshot is not None
    assert snapshot.states[NFC_CODE_UUID].value == REDACTION
    assert secret_code not in texts
    assert REDACTION in texts
    assert all(secret_code != str(state.value) for state in client._states.values())


async def test_a_credential_on_the_value_table_is_never_cached_or_delivered_raw(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Contract ordering guarantee 5: the rule is the state's, not the table's that carries it."""
    fake = await fake_factory(spec_config(structure=_structure_with_reader(), states=default_states()))
    client = make_client(fake, http)
    clients.append(client)
    values: list[StateValue] = []
    client.subscribe(NFC_CODE_UUID, values.append)
    await client.connect()
    await client.start_updates()
    fake.push(NFC_CODE_UUID, 135790.0)
    await eventually(lambda: bool(values))
    assert [value.value for value in values] == [REDACTION]
    assert values[0].confirmed
    snapshot = client.snapshot()
    assert snapshot is not None
    assert snapshot.states[NFC_CODE_UUID].value == REDACTION


@pytest.mark.parametrize("raw", ["135790", 135790.0])
async def test_a_value_cached_before_its_structure_is_redacted_when_the_structure_is_applied(
    http: aiohttp.ClientSession, raw: float | str
) -> None:
    """SR-7.1: the structure classifies a state, so applying one classifies what is cached already."""
    client = MiniserverClient(http, "http://miniserver.invalid", user="u", password="p", ssl=False)
    received = datetime.now(UTC)
    await client._apply_state(NFC_CODE_UUID, StateValue(value=raw, ts=received, confirmed=True))
    await client._apply_state(NFC_UUID, StateValue(value=1.5, ts=received, confirmed=True))
    client._apply_structure(parse_structure(_structure_with_reader()))
    assert client._states == {
        NFC_CODE_UUID: StateValue(value=REDACTION, ts=received, confirmed=True),
        NFC_UUID: StateValue(value=1.5, ts=received, confirmed=True),  # any other state stays as it was
    }


def _offline_client(http: aiohttp.ClientSession, *, token: TokenData | None = None) -> MiniserverClient:
    """Return a client that never connects and already applied the default structure."""
    client = MiniserverClient(http, "http://miniserver.invalid", user="u", password="p", ssl=False, token=token)
    client._apply_structure(parse_structure(default_structure()))
    return client


@pytest.mark.parametrize(
    ("fields", "rights", "expiry"),
    [
        ({}, None, 100),
        ({"validUntil": 123}, None, 123),
        ({"tokenRights": 0}, 0, 100),
        ({"tokenRights": 4}, 4, 100),
        ({"validUntil": 0}, None, 0),
    ],
)
async def test_partial_auth_preserves_absent_metadata(
    http: aiohttp.ClientSession, fields: dict[str, int], rights: int | None, expiry: int
) -> None:
    """[P] A pre-rights store gains only the fields supplied by auth §4.5."""
    stored = TokenData(token=__name__, valid_until=100, hash_alg="SHA256")
    client = _offline_client(http, token=stored)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    machine = client._machine = AuthMachine(user="u", password="", client_uuid=client.client_uuid)
    machine.start(now, auth_module.Token.from_data(stored), keyexchange="jdev/sys/keyexchange/x")
    for word in ("keyexchange", "getkey"):
        reply = LLResponse(
            control=f"dev/sys/{word}", code=200, value=bytes(16).hex(), dialect=Dialect.UPPER_CODE_STRING
        )
        machine.on_reply(reply, now)
    actions = machine.on_reply(
        LLResponse(control="authwithtoken", code=200, value=fields, dialect=Dialect.UPPER_CODE_OBJECT), now
    )
    assert actions == [Emit(event=Authenticated())]
    await client._drive(actions)
    assert client.token is not None
    assert client.token_rights == rights
    assert client.token.token_rights == rights
    assert client.token.valid_until == expiry
    assert client.token.client_uuid == client.client_uuid


@pytest.mark.parametrize("decoded", [False, True])
async def test_secured_details_refuses_excessive_depth(
    http: aiohttp.ClientSession, monkeypatch: pytest.MonkeyPatch, *, decoded: bool
) -> None:
    """[P] Decryption fallback cannot bypass the depth bound at the final object read."""
    client = _offline_client(http)
    text = '{"extra":' + "[" * 1002 + "]" * 1002 + "}"
    value = fenc_value(text)
    if decoded:
        extra: object = []
        for _ in range(1001):
            extra = [extra]
        value = {"extra": extra}

    async def answer(command: str, form: str) -> LLResponse:
        assert form == "fenc"
        dialect = Dialect.UPPER_CODE_OBJECT if decoded else Dialect.UPPER_CODE_STRING
        return LLResponse(control=command, code=200, value=value, dialect=dialect)

    monkeypatch.setattr(client, "_request", answer)
    with pytest.raises(LoxoneProtocolError, match="securedDetails"):
        await client.secured_details(NFC_UUID)


def _structure_with_learning_reader() -> dict[str, Any]:
    """Return the reader structure with a learn-result state beside its ``lastcode``."""
    structure = _structure_with_reader()
    structure["controls"][NFC_UUID]["states"]["nfcLearnResult"] = NFC_LEARN_UUID
    return structure


async def test_a_learn_result_nested_too_deep_neither_shows_nor_stops_the_reload(http: aiohttp.ClientSession) -> None:
    """SR-7.2: a cached value the decoder gives up on is marked whole; the reload completes."""
    client = _offline_client(http)
    received = datetime.now(UTC)
    deep = "[" * 100_000 + "]" * 100_000
    await client._apply_state(NFC_CODE_UUID, StateValue(value=135790.0, ts=received, confirmed=True))
    await client._apply_state(NFC_LEARN_UUID, StateValue(value=deep, ts=received, confirmed=True))
    structure = parse_structure(_structure_with_learning_reader())
    client._apply_structure(structure)
    assert client._states[NFC_CODE_UUID].value == REDACTION
    assert client._states[NFC_LEARN_UUID].value == REDACTION
    assert client.structure is structure
    assert client._controls[NFC_UUID] is structure.controls[NFC_UUID]


async def test_a_structure_that_cannot_be_applied_changes_nothing(
    http: aiohttp.ClientSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Structure, control index and states are installed together, or none of them is."""
    client = _offline_client(http)
    await client._apply_state(NFC_CODE_UUID, StateValue(value=1.5, ts=datetime.now(UTC), confirmed=True))
    before = (client._structure, client._controls, client._states)

    def broken(*_: object) -> object:
        raise RuntimeError

    monkeypatch.setattr(StructureIndex, "redact_value", broken)
    with pytest.raises(RuntimeError):
        client._apply_structure(parse_structure(_structure_with_reader()))
    after = (client._structure, client._controls, client._states)
    assert all(new is old for new, old in zip(after, before, strict=True))


# ---------------------------------------------------------------- one floor, two readers


@pytest.mark.parametrize("version", ["9.3.2.20", "10.1.9.0", "10.2.0.0", "17.0.9.42"])
def test_the_two_firmware_floor_refusals_agree(version: str) -> None:
    from aioloxone.structure import parse_firmware_version

    transport_refuses = False
    try:
        check_firmware_floor(ApiKeyInfo(serial="s", version=version))
    except LoxoneUnsupportedError as exc:
        transport_refuses = True
        transport_reason = exc.reason
    machine = AuthMachine(user="u", password="p", firmware_version=parse_firmware_version(version))
    actions = machine.start(datetime.now(UTC), keyexchange="jdev/sys/keyexchange/x")
    auth_refusals = [action.error for action in actions if isinstance(action, auth_module.Fail)]
    assert transport_refuses == bool(auth_refusals)
    if transport_refuses:
        assert transport_reason == auth_refusals[0].reason
