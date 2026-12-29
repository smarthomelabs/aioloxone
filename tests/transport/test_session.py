"""``MiniserverClient`` against the fake Miniserver over loopback (transport §3-§6, §8).

No mock of ``aiohttp``: the client runs on a real ``ClientSession`` the test
owns, against the shipped :class:`~aioloxone.testing.FakeMiniserver`, steered
through its public API only (``docs/spec/testing.md``).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp
import pytest

from aioloxone.contract import (
    Command,
    ConnectionChanged,
    ConnectionState,
    MiniserverSession,
    StateValue,
    TextStateEvent,
    TokenChanged,
    TokenData,
    VerifySpec,
)
from aioloxone.controls.inputs import text_input_command
from aioloxone.controls.intercom import parse_secured_details
from aioloxone.errors import (
    LoxoneCommandRejected,
    LoxoneConnectionError,
    LoxoneInvalidCredentialsError,
    LoxoneLockedError,
    LoxoneOutOfServiceError,
    LoxoneProtocolError,
    LoxoneSecuredCodeError,
    LoxoneTimeoutError,
    LoxoneUnsupportedError,
    LoxoneUserDisabledError,
)
from aioloxone.protocol.framing import MessageType
from aioloxone.testing import (
    DIMMER_VALUE_UUID,
    SECURED_ACTION_UUID,
    SWITCH_ACTION_UUID,
    SWITCH_STATE_UUID,
    TEXT_STATE_UUID,
    TEXT_UUID,
    FakeMiniserver,
    Fault,
    SentCommand,
    UserAccount,
    default_states,
    default_structure,
)
from aioloxone.transport import MiniserverClient, tuning

from .conftest import (
    PASSWORD,
    USER,
    InstantClock,
    ManualClock,
    RequestLog,
    eventually,
    make_client,
    settle,
    spec_config,
)

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning:aiohttp")


def _routes(fake: FakeMiniserver) -> list[str]:
    return [sent.route for sent in fake.sent if sent.route != "keepalive"]


def _ws(fake: FakeMiniserver, since: int = 0) -> list[SentCommand]:
    """The websocket commands from ``since`` on (the fake records the HTTP probe too, testing §5.1)."""
    return [sent for sent in fake.sent[since:] if sent.transport == "ws" and sent.route != "keepalive"]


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


async def _connected(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], **kw: Any) -> Any:
    client = make_client(fake, http, **kw)
    clients.append(client)
    await client.connect()
    await client.start_updates()
    return client


# ---------------------------------------------------------------- bootstrap


async def test_bootstrap_runs_in_the_documented_order(
    fake: FakeMiniserver, http: aiohttp.ClientSession, request_log: RequestLog, clients: list[Any]
) -> None:
    client = make_client(fake, http)
    clients.append(client)
    await client.connect()
    assert request_log.paths == ["/jdev/cfg/apiKey", "/jdev/sys/getPublicKey", "/ws/rfc6455"]
    # The fake records the two HTTP requests too (testing §9.3 kit-bootstrap-routes).
    assert [(sent.route, sent.transport) for sent in fake.sent] == [
        ("jdev/cfg/apiKey", "http"),
        ("jdev/sys/getPublicKey", "http"),
        ("jdev/sys/keyexchange", "ws"),
        ("jdev/sys/getkey2", "ws"),
        ("jdev/sys/getjwt", "ws"),
        ("jdev/sps/LoxAPPversion3", "ws"),
        ("data", "ws"),
    ]
    assert fake.sent[-1].command == "data/LoxAPP3.json"
    assert not fake.sent[-1].encrypted
    assert not _ws(fake)[3].encrypted  # the version token travels plain (transport §3.4)
    await client.start_updates()
    assert _routes(fake)[-1] == "jdev/sps/enablebinstatusupdate"
    assert "getcertificate" not in " ".join(request_log.paths)


async def test_the_injected_session_carries_every_request(
    fake: FakeMiniserver,
    http: aiohttp.ClientSession,
    request_log: RequestLog,
    clients: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[object] = []
    original = aiohttp.ClientSession.__init__

    def spy(self: aiohttp.ClientSession, *args: Any, **kwargs: Any) -> None:
        created.append(self)
        original(self, *args, **kwargs)

    monkeypatch.setattr(aiohttp.ClientSession, "__init__", spy)
    client = await _connected(fake, http, clients)
    await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert created == []
    assert len(request_log.paths) == 3  # probe, public key, websocket upgrade: nothing else exists


async def test_connect_returns_with_the_structure_and_nothing_delivered(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = make_client(fake, http)
    clients.append(client)
    states: list[StateValue] = []
    connection: list[ConnectionChanged] = []
    client.subscribe(SWITCH_STATE_UUID, states.append)
    client.subscribe_connection(connection.append)
    await client.connect()
    assert client.structure.last_modified == fake.last_modified
    assert SWITCH_ACTION_UUID in {
        getattr(control, "uuid_action", None) for control in client.structure.controls.values()
    }
    assert client.state is ConnectionState.CONNECTING
    assert client.snapshot() is None
    assert states == []
    assert connection == []
    assert isinstance(client, MiniserverSession)


async def test_connected_only_after_the_initial_tables(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = make_client(fake, http)
    clients.append(client)
    order: list[str] = []
    client.subscribe(SWITCH_STATE_UUID, lambda value: order.append("value"))
    client.subscribe_events(lambda event: order.append(type(event).__name__))
    await client.connect()
    order.clear()  # the TokenChanged of the login (persisted before the version token)
    await client.start_updates()
    assert order[-1] == "ConnectionChanged"
    assert "value" in order
    assert "TextStateEvent" in order
    assert order.index("value") < order.index("ConnectionChanged")
    assert client.state is ConnectionState.CONNECTED
    snapshot = client.snapshot()
    assert snapshot is not None
    assert snapshot.states[SWITCH_STATE_UUID].confirmed
    assert snapshot.states[TEXT_STATE_UUID].value == "test text"
    await client.start_updates()  # idempotent
    assert _routes(fake).count("jdev/sps/enablebinstatusupdate") == 1


async def test_a_table_completed_before_the_ack_counts(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """Transport §3.5 as amended by GAP-12 (vector ``initial-008``): a table only has to follow the send.

    ``ack_after_tables`` puts the acknowledgement after the value table (testing
    §3): the value table completes before the ack and still counts, so the pass
    completes instead of waiting out the window.
    """
    fake = await fake_factory(spec_config(ack_after_tables=True))
    client = make_client(fake, http, initial_tables_window=2.0)
    clients.append(client)
    connection: list[ConnectionChanged] = []
    client.subscribe_connection(connection.append)
    await client.connect()
    await client.start_updates()
    assert client.state is ConnectionState.CONNECTED
    assert connection == [ConnectionChanged(state=ConnectionState.CONNECTED)]
    snapshot = client.snapshot()
    assert snapshot is not None
    assert snapshot.states[SWITCH_STATE_UUID].confirmed  # the value table that came before the ack


async def test_the_initial_tables_window_ends_the_pass(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake = await fake_factory(spec_config(initial_tables=(MessageType.VALUE_TABLE,)))
    client = make_client(fake, http, initial_tables_window=0.2)
    clients.append(client)
    connection: list[ConnectionChanged] = []
    client.subscribe_connection(connection.append)
    await client.connect()
    with pytest.raises(LoxoneTimeoutError):
        await client.start_updates()
    assert connection == []
    assert client.snapshot() is None
    await eventually(lambda: fake.connections == 0)


async def test_the_text_file_may_arrive_under_identifier_0(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake = await fake_factory(spec_config(file_identifier=int(MessageType.TEXT)))
    client = make_client(fake, http)
    clients.append(client)
    await client.connect()
    assert client.structure.last_modified == fake.last_modified


async def test_a_cache_hit_skips_the_download(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    store = MemoryStore()
    first = make_client(fake, http, structure_store=store)
    clients.append(first)
    await first.connect()
    assert [marker for _, marker in store.saved] == [fake.last_modified]
    await first.close()
    downloads = _routes(fake).count("data")
    second = make_client(fake, http, structure_store=store)
    clients.append(second)
    await second.connect()
    assert _routes(fake).count("data") == downloads
    assert second.structure.last_modified == fake.last_modified
    assert len(store.saved) == 1


async def test_a_changed_marker_downloads_again(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    store = MemoryStore((b'{"lastModified": "old"}', "old"))
    client = make_client(fake, http, structure_store=store)
    clients.append(client)
    await client.connect()
    assert _routes(fake).count("data") == 1
    assert store.saved[0][1] == fake.last_modified


async def test_the_token_path_reuses_a_stored_token(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    tokens: list[TokenChanged] = []
    first = make_client(fake, http)
    clients.append(first)
    first.subscribe_events(lambda event: tokens.append(event) if isinstance(event, TokenChanged) else None)
    await first.connect()
    await first.close()
    (changed,) = tokens
    assert changed.token.client_uuid == first.client_uuid
    fake.accept_token(changed.token.token)
    before = len(fake.sent)
    second = make_client(fake, http, token=changed.token)
    clients.append(second)
    await second.connect()
    sent = _ws(fake, before)
    routes = [item.route for item in sent]
    assert routes[:3] == ["jdev/sys/keyexchange", "jdev/sys/getkey", "authwithtoken"]
    assert "jdev/sys/getjwt" not in routes
    assert not sent[1].encrypted  # the pre-auth getkey is plain (auth §7.6)
    assert second.client_uuid == first.client_uuid


async def test_a_wrong_password_is_the_credentials_error(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = make_client(fake, http, password="wrong")
    clients.append(client)
    with pytest.raises(LoxoneInvalidCredentialsError):
        await client.connect()
    await eventually(lambda: fake.connections == 0)


async def test_close_4006_on_open_is_the_user_disabled_error(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake.inject(Fault.CLOSE_4006)
    client = make_client(fake, http)
    clients.append(client)
    with pytest.raises(LoxoneUserDisabledError) as caught:
        await client.connect()
    assert caught.value.close_code == 4006
    assert isinstance(await client.wait_ended(), LoxoneUserDisabledError)


async def test_a_refused_upgrade_carries_the_status(
    fake: FakeMiniserver, http: aiohttp.ClientSession, request_log: RequestLog, clients: list[Any]
) -> None:
    fake.inject(Fault.HTTP_STATUS, code=503, path="/ws/rfc6455")  # only the upgrade is refused (testing §4.1a)
    client = make_client(fake, http)
    clients.append(client)
    with pytest.raises(LoxoneConnectionError) as caught:
        await client.connect()
    assert caught.value.code == 503
    assert request_log.paths == ["/jdev/cfg/apiKey", "/jdev/sys/getPublicKey", "/ws/rfc6455"]
    assert _ws(fake) == []


async def test_refused_connections_exhaust_the_bootstrap_budget(
    fake: FakeMiniserver, http: aiohttp.ClientSession, request_log: RequestLog, clients: list[Any]
) -> None:
    """``REFUSE_CONNECTIONS`` drops TCP with no status (testing §4.2): §3.3's budget, then §3.6 row 9."""
    # More refusals than the budget has tries: aiohttp may re-send a GET whose
    # connection dropped on its own, and that silent re-send spends a refusal too.
    fake.inject(Fault.REFUSE_CONNECTIONS, count=4 * tuning.HTTP_CONNECT_TRIES)
    clock = InstantClock()
    client = make_client(fake, http, clock=clock)
    clients.append(client)
    with pytest.raises(LoxoneConnectionError) as caught:
        await client.connect()
    assert caught.value.code is None  # no socket was ever answered: there is no status to carry
    assert request_log.paths == ["/jdev/cfg/apiKey"] * tuning.HTTP_CONNECT_TRIES
    assert clock.sleeps == [1.0, 2.0]
    assert fake.sent == ()


async def test_firmware_below_the_floor_is_refused_before_the_socket(
    fake_factory: Any, http: aiohttp.ClientSession, request_log: RequestLog, clients: list[Any]
) -> None:
    fake = await fake_factory(spec_config(firmware_version="9.3.2.20"))
    client = make_client(fake, http)
    clients.append(client)
    with pytest.raises(LoxoneUnsupportedError):
        await client.connect()
    assert request_log.paths == ["/jdev/cfg/apiKey"]
    assert [(sent.route, sent.transport) for sent in fake.sent] == [("jdev/cfg/apiKey", "http")]


async def test_a_configuration_refusal_comes_before_any_traffic(
    fake: FakeMiniserver, http: aiohttp.ClientSession, request_log: RequestLog, clients: list[Any]
) -> None:
    client = make_client(fake, http, host=fake.url.replace("http://", "https://"), ssl=False)
    clients.append(client)
    with pytest.raises(LoxoneConnectionError) as caught:
        await client.connect()
    assert caught.value.reason == "url-choice"
    assert request_log.paths == []


async def test_remote_plain_choice_is_refused_before_resolution(
    http: aiohttp.ClientSession, request_log: RequestLog, clients: list[Any]
) -> None:
    """[P] Remote Connect requires TLS (§2.6). Relative service URLs keep a regression offline."""
    client = MiniserverClient(
        http,
        "",
        user=USER,
        password=PASSWORD,
        ssl=False,
        remote_serial=spec_config().serial,
        remote_connect_url="/remote",
        clouddns_url="/cloud",
    )
    clients.append(client)
    with pytest.raises(LoxoneConnectionError) as caught:
        await client.connect()
    assert caught.value.reason == "url-choice"
    assert request_log.paths == []


async def test_remote_resolution_dials_the_resolved_device(
    fake: FakeMiniserver, http: aiohttp.ClientSession, serve: Any, clients: list[Any]
) -> None:
    from aiohttp import web

    port = int(fake.url.rsplit(":", 1)[1])

    async def refuse(_: web.Request) -> web.Response:
        return web.Response(status=404)

    async def clouddns(_: web.Request) -> web.Response:
        return web.json_response({"Code": 200, "IP": f"127.0.0.1:{port}", "PortOpen": 1})

    app = web.Application()
    app.router.add_get("/{serial}/getip", refuse)
    app.router.add_get("/{serial}", refuse)
    app.router.add_get("/", clouddns)
    target = await serve(app)
    base = f"http://127.0.0.1:{target.port}"
    client = make_client(
        fake, http, host="", ssl=None, remote_serial=fake.config.serial, remote_connect_url=base, clouddns_url=base
    )
    clients.append(client)
    await client.connect()
    assert (client.target.host, client.target.port) == ("127.0.0.1", port)


async def test_a_metadata_only_auth_reply_updates_the_public_token_snapshot(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """[P] Metadata-only authentication refreshes the snapshot without a rotation event."""
    token = "stored-token"  # noqa: S105 - synthetic token shape
    now = datetime.now(UTC).replace(microsecond=0)
    lifetime = timedelta(days=1)
    fake = await fake_factory(spec_config(tokens=(token,), clock=lambda: now, token_ttl=lifetime))
    client = make_client(
        fake,
        http,
        token=TokenData(token=token, valid_until=4_000_000_000, hash_alg="SHA256"),
    )
    clients.append(client)
    events: list[Any] = []
    client.subscribe_events(events.append)
    await client.connect()
    assert client.token is not None
    assert client.token.token == token
    assert client.token_rights == client.token.token_rights == 4
    assert client.token.valid_until == (now + lifetime - datetime(2009, 1, 1, tzinfo=UTC)).total_seconds()
    assert client.token.client_uuid == client.client_uuid
    assert not [event for event in events if isinstance(event, TokenChanged)]


async def test_the_session_reports_its_probe(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    fake = await fake_factory(spec_config(https_status=2))
    client = make_client(fake, http)
    clients.append(client)
    with pytest.raises(LoxoneConnectionError):
        _ = client.target
    with pytest.raises(LoxoneConnectionError):
        _ = client.structure
    with pytest.raises(LoxoneConnectionError):
        await client.wait_ended()
    await client.connect()
    assert client.https_status == 2
    assert client.probe is not None
    assert client.probe.version == fake.config.firmware_version
    assert client.token_rights == 4
    assert client.token is not None
    assert client.target.serial == fake.config.serial  # the transport fills it from the probe's snr


# ---------------------------------------------------------------- commands


async def test_two_concurrent_commands_are_correlated(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    # Echo rules give each command its own reply value; without them both answer
    # the "0" of the Code 200 algebra (testing §2), which proves no correlation.
    fake.echo(SWITCH_ACTION_UUID, None, SWITCH_STATE_UUID)
    fake.echo(DIMMER_VALUE_UUID, None, DIMMER_VALUE_UUID)
    first, second = await asyncio.gather(
        client.command(Command(uuid=SWITCH_ACTION_UUID, action="on")),
        client.command(Command(uuid=DIMMER_VALUE_UUID, action="42")),
    )
    assert (first.code, first.value, first.verified) == (200, "1", None)
    assert (second.code, second.value) == (200, "42")


async def test_code_200_zero_with_verify_is_not_verified(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    unknown = "c0ffee99-0001-0002-0304050607080999"
    result = await client.command(
        Command(
            uuid=unknown, action="on", verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1", timeout=0.2)
        )
    )
    assert (result.code, result.value, result.verified) == (200, "0", False)


async def test_the_echo_rule_verifies(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]) -> None:
    client = await _connected(fake, http, clients)
    fake.echo(SWITCH_ACTION_UUID, None, SWITCH_STATE_UUID)
    result = await client.command(
        Command(uuid=SWITCH_ACTION_UUID, action="on", verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1"))
    )
    assert result.verified is True


async def test_a_different_streamed_value_is_not_verified(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    fake.echo(SWITCH_ACTION_UUID, None, SWITCH_STATE_UUID, value=0.5)
    result = await client.command(
        Command(uuid=SWITCH_ACTION_UUID, action="on", verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1"))
    )
    assert result.verified is False


async def test_a_non_success_code_is_rejected(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    fake.inject(Fault.LL_CODE_503, route="jdev/sps/io")  # an LL fault hits token commands unless routed (§4.1a)
    with pytest.raises(LoxoneCommandRejected) as caught:
        await client.command(
            Command(
                uuid=SWITCH_ACTION_UUID, action="on", verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1")
            )
        )
    assert caught.value.code == 503


async def test_no_reply_is_the_timeout_error(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients, command_timeout=0.2)
    fake.inject(Fault.NO_REPLIES)
    with pytest.raises(LoxoneTimeoutError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))


async def test_a_secured_control_is_refused_before_sending(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    before = len(fake.sent)
    with pytest.raises(LoxoneUnsupportedError) as caught:
        await client.command(Command(uuid=SECURED_ACTION_UUID, action="on"))
    assert caught.value.reason == "secured-control"
    assert [sent.route for sent in fake.sent[before:] if sent.route != "keepalive"] == []


async def test_a_locked_control_is_refused_before_sending(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    lock_uuid = "c0ffee1d-0001-0002-030405060708090e"
    structure = default_structure()
    switch = next(c for c in structure["controls"].values() if c["uuidAction"] == SWITCH_ACTION_UUID)
    switch["states"]["jLocked"] = lock_uuid
    fake = await fake_factory(spec_config(structure=structure, states=default_states()))
    client = await _connected(fake, http, clients)
    fake.push(lock_uuid, '{"locked": 1, "reason": "maintenance"}')  # the lock streams as a text state
    await eventually(lambda: lock_uuid in client.snapshot().states)
    before = len(fake.sent)
    with pytest.raises(LoxoneLockedError) as caught:
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert caught.value.reason == "jLocked"
    with pytest.raises(LoxoneLockedError):
        await client.secured_command(Command(uuid=SWITCH_ACTION_UUID, action="on"), "0000")
    assert [sent.route for sent in fake.sent[before:] if sent.route != "keepalive"] == []


async def test_a_secured_command_succeeds_and_hides_its_code(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    client = await _connected(fake, http, clients)
    fake.echo(SECURED_ACTION_UUID, None, SECURED_ACTION_UUID)
    result = await client.secured_command(
        Command(
            uuid=SECURED_ACTION_UUID, action="on", verify=VerifySpec(state_uuid=SECURED_ACTION_UUID, predicate="== 1")
        ),
        fake.config.visu_code,
    )
    assert (result.code, result.verified) == (200, True)
    routes = _routes(fake)
    assert routes[-2:] == ["jdev/sys/getvisusalt", "jdev/sps/ios"]
    assert all(sent.encrypted for sent in fake.sent if sent.route in {"jdev/sys/getvisusalt", "jdev/sps/ios"})
    assert fake.config.visu_code not in caplog.text
    assert fake.config.visu_code not in repr(result)


async def test_no_command_argument_reaches_the_debug_log(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """auth §9.1, §4.3: the send line carries neither the user, nor the client identity, nor free text."""
    caplog.set_level(logging.DEBUG, logger="aioloxone")
    fake = await fake_factory(spec_config(username="jan-peeters"))
    client = await _connected(fake, http, clients, user="jan-peeters")
    await client.command(Command(uuid=SWITCH_ACTION_UUID, action="alarm code 4711"))
    lines = [record.getMessage() for record in caplog.records if record.getMessage().startswith("sent ")]
    assert f"sent jdev/sps/io/{SWITCH_ACTION_UUID}/*** (plain)" in lines
    assert any("getjwt" in line for line in lines)  # the login really was logged
    for personal in ("jan-peeters", "4711", client.client_uuid):
        assert personal not in caplog.text


async def test_a_wrong_visualisation_code_is_the_secured_code_error(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    with pytest.raises(LoxoneSecuredCodeError):
        await client.secured_command(Command(uuid=SECURED_ACTION_UUID, action="on"), "9999")
    result = await client.secured_command(Command(uuid=SECURED_ACTION_UUID, action="on"), fake.config.visu_code)
    assert result.code == 200


async def test_secured_command_expired(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]) -> None:
    clock = ManualClock()
    client = make_client(fake, http, clock=clock)
    clients.append(client)
    await client.connect()
    fake.inject(Fault.REPLY_DELAY, seconds=0.2)
    before = len(fake.sent)
    task = asyncio.create_task(client.secured_command(Command(uuid=SECURED_ACTION_UUID, action="on"), "0000"))
    await eventually(lambda: any(sent.route == "jdev/sys/getvisusalt" for sent in fake.sent[before:]))
    await clock.advance(30.0)
    with pytest.raises(LoxoneTimeoutError) as caught:
        await task
    assert caught.value.reason == "secured-queue-expiry"
    assert "jdev/sps/ios" not in [sent.route for sent in fake.sent[before:]]


async def test_a_refused_salt_fails_only_its_entry(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    fake.inject(Fault.LL_CODE_503, route="jdev/sys/getvisusalt")
    with pytest.raises(LoxoneCommandRejected) as caught:
        await client.secured_command(Command(uuid=SECURED_ACTION_UUID, action="on"), "0000")
    assert caught.value.reason == "salt-rejected"
    assert (await client.secured_command(Command(uuid=SECURED_ACTION_UUID, action="on"), "0000")).code == 200


async def test_secured_details_are_read_encrypted(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    secret = "sip-secret-value"  # noqa: S105 - a synthetic stream credential the test hunts for

    def details(command: str, args: tuple[str, ...], session: Any) -> str | None:
        del command, session
        if len(args) > 1 and args[1] == "securedDetails":
            return '{"videoInfo": {"pass": "' + secret + '"}}'
        return None

    fake.add_handler("jdev/sps/io", details)
    client = await _connected(fake, http, clients)
    result = await client.secured_details(SECURED_ACTION_UUID)
    assert result["videoInfo"]["pass"] == secret
    sent = [item for item in fake.sent if item.args[1:2] == ("securedDetails",)]
    assert sent
    assert sent[0].encrypted
    assert secret not in caplog.text


async def test_secured_details_without_an_object_is_refused(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    with pytest.raises(LoxoneProtocolError):
        await client.secured_details(SECURED_ACTION_UUID)
    fake.inject(Fault.LL_CODE_503, route=f"jdev/sps/io/{SECURED_ACTION_UUID}/securedDetails")
    with pytest.raises(LoxoneCommandRejected):
        await client.secured_details(SECURED_ACTION_UUID)


async def test_secured_details_feed_straight_into_the_parser(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """The session's answer composes with ``parse_secured_details`` without a copy step:
    the documented pair, end to end over the fake (WP-B.22)."""
    fake.add_handler(
        "jdev/sps/io",
        lambda command, args, session: (
            None
            if args[1:2] != ("securedDetails",)
            else '{"videoInfo": {"streamUrl": "http://192.0.2.1/mjpg/video.mjpg", "user": "u", "pass": "p"}}'
        ),
    )
    client = await _connected(fake, http, clients)
    details = parse_secured_details(await client.secured_details(SECURED_ACTION_UUID))
    assert details is not None
    assert details.stream_url == "http://192.0.2.1/mjpg/video.mjpg"
    assert details.credential("video") == ("u", "p")


async def test_commands_need_an_open_pass(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = make_client(fake, http)
    clients.append(client)
    with pytest.raises(LoxoneConnectionError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))


# ---------------------------------------------------------------- liveness


async def test_keepalive_is_sent_every_30_seconds(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    clock = ManualClock()
    client = make_client(fake, http, clock=clock)
    clients.append(client)
    await client.connect()

    def count() -> int:
        return sum(1 for sent in fake.sent if sent.route == "keepalive")

    assert count() == 0
    await clock.advance(29.9)
    assert count() == 0
    await clock.advance(0.1)
    await eventually(lambda: count() == 1)
    await clock.advance(30.0)
    await eventually(lambda: count() == 2)
    await eventually(lambda: client.stats.seconds_since_keepalive is not None)


async def test_the_watchdog_ends_a_stalled_pass(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    clock = ManualClock()
    client = make_client(fake, http, clock=clock)
    clients.append(client)
    await client.connect()
    for _ in range(5):
        fake.inject(Fault.STALL)  # swallow the keepalives: no frame comes back
    await clock.advance(60.0)
    await clock.advance(30.0)
    ended = await asyncio.wait_for(client.wait_ended(), 5)
    assert isinstance(ended, LoxoneTimeoutError)
    await eventually(lambda: fake.connections == 0)


async def test_out_of_service_ends_the_pass(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    events: list[object] = []
    client.subscribe_events(events.append)
    fake.inject(Fault.OUT_OF_SERVICE)
    fake.push(SWITCH_STATE_UUID, 1.0)
    ended = await asyncio.wait_for(client.wait_ended(), 5)
    assert isinstance(ended, LoxoneOutOfServiceError)
    assert any(type(event).__name__ == "OutOfService" for event in events)


async def test_a_server_close_is_surfaced_with_its_code(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    fake.inject(Fault.CLOSE_4007)
    with pytest.raises(LoxoneConnectionError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    ended = await asyncio.wait_for(client.wait_ended(), 5)
    assert ended.close_code == 4007


async def test_a_framing_error_ends_the_pass(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    fake.inject(Fault.GARBAGE_HEADER)
    fake.push(SWITCH_STATE_UUID, 1.0)
    ended = await asyncio.wait_for(client.wait_ended(), 5)
    assert isinstance(ended, LoxoneProtocolError)


# ---------------------------------------------------------------- delivery


async def test_a_raising_subscriber_never_stops_delivery(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    client = await _connected(fake, http, clients)
    received: list[float | str] = []

    def broken(value: StateValue) -> None:
        message = "subscriber bug"
        raise RuntimeError(message)

    async def healthy(value: StateValue) -> None:
        await asyncio.sleep(0)
        received.append(value.value)

    client.subscribe(SWITCH_STATE_UUID, broken)
    client.subscribe(SWITCH_STATE_UUID, healthy)
    fake.push(SWITCH_STATE_UUID, 1.0)
    await eventually(lambda: received == [1.0])
    fake.push(SWITCH_STATE_UUID, 0.0)
    await eventually(lambda: received == [1.0, 0.0])
    assert caplog.text.count("a subscriber callback raised") == 1
    result = await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert result.code == 200


async def test_unsubscribe_is_safe_twice(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]) -> None:
    client = await _connected(fake, http, clients)
    received: list[object] = []
    unsubscribe = client.subscribe(SWITCH_STATE_UUID, received.append)
    for subscribe in (client.subscribe_events, client.subscribe_connection, client.subscribe_structure_changed):
        handle = subscribe(received.append)
        handle()
        handle()
    unsubscribe()
    unsubscribe()
    fake.push(SWITCH_STATE_UUID, 1.0)
    await eventually(lambda: client.snapshot().states[SWITCH_STATE_UUID].value == 1.0)
    assert received == []


async def test_text_states_reach_both_streams(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    values: list[StateValue] = []
    events: list[object] = []
    client.subscribe(TEXT_STATE_UUID, values.append)
    client.subscribe_events(events.append)
    fake.push(TEXT_STATE_UUID, "new text")
    await eventually(lambda: bool(values))
    assert values[0].value == "new text"
    assert any(isinstance(event, TextStateEvent) and event.text == "new text" for event in events)


async def test_a_typed_empty_action_clears_the_text_state(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    """The cleared-text segment end to end, through the library's one write path.

    Finding P.11b-7: the earlier echo test sent ``commands.io(TEXT_UUID, "")``
    straight at the fake, so no ``Command`` was ever built and the contract
    change was not exercised. Here the action comes from the typed builder and
    travels as ``Command(uuid=…, action="")`` through ``session.command()``;
    the read-back is the fake's state and the push that follows it, because a
    ``Code 200`` proves nothing (`docs/contract.md`).
    """
    client = await _connected(fake, http, clients)
    values: list[StateValue] = []
    client.subscribe(TEXT_STATE_UUID, values.append)
    fake.push_text(TEXT_STATE_UUID, "to clear")
    await eventually(lambda: bool(values))
    fake.echo(TEXT_UUID, "", TEXT_STATE_UUID, "")
    action = text_input_command("")
    assert action == ""
    result = await client.command(Command(uuid=TEXT_UUID, action=action))
    assert result.code == 200
    assert fake.states[TEXT_STATE_UUID] == ""
    await eventually(lambda: values[-1].value == "")
    assert [value.value for value in values] == ["to clear", ""]


# ---------------------------------------------------------------- close and token


async def test_close_leaves_no_task_and_sends_no_killtoken(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    before = asyncio.all_tasks()
    client = await _connected(fake, http, clients)
    events: list[ConnectionChanged] = []
    client.subscribe_connection(events.append)
    await client.close()
    await client.close()
    await settle()
    assert asyncio.all_tasks() - before == set()
    assert client.state is ConnectionState.CLOSED
    assert events == [ConnectionChanged(state=ConnectionState.CLOSED)]
    assert "jdev/sys/killtoken" not in _routes(fake)
    await eventually(lambda: fake.connections == 0)
    with pytest.raises(LoxoneConnectionError):
        await client.start_updates()
    with pytest.raises(LoxoneConnectionError):
        await client.connect()


async def test_close_during_connect_leaves_nothing(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    before = asyncio.all_tasks()
    client = make_client(fake, http)
    clients.append(client)
    fake.inject(Fault.NO_REPLIES)
    task = asyncio.create_task(client.connect())
    await eventually(lambda: bool(fake.sent))
    await client.close()
    with pytest.raises((LoxoneConnectionError, asyncio.CancelledError)):
        await task
    await settle()
    assert asyncio.all_tasks() - before == set()


async def test_kill_token_is_explicit(fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]) -> None:
    client = await _connected(fake, http, clients)
    issued = fake.issued_tokens[-1]
    await client.kill_token()
    assert "jdev/sys/killtoken" in _routes(fake)
    assert issued in fake.revoked_tokens
    assert client.token is None


async def test_kill_token_without_a_pass_is_local(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = make_client(fake, http)
    clients.append(client)
    await client.kill_token()
    assert client.token is None
    connected = await _connected(fake, http, clients)
    await connected.close()
    await connected.kill_token()
    assert "jdev/sys/killtoken" not in _routes(fake)


async def test_stats_count_both_directions(
    fake: FakeMiniserver, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    client = await _connected(fake, http, clients)
    stats = client.stats
    assert stats.messages_in > 0
    assert stats.messages_out >= 6
    await client.close()
    assert client.stats.messages_out == stats.messages_out


async def test_a_second_user_account_logs_in(
    fake_factory: Any, http: aiohttp.ClientSession, clients: list[Any]
) -> None:
    users = {USER: UserAccount(password=PASSWORD), "second user": UserAccount(password="other")}
    fake = await fake_factory(spec_config(users=users))
    client = await _connected(fake, http, clients, user="second user", password="other")
    assert client.state is ConnectionState.CONNECTED
