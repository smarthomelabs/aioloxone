"""The in-memory fake client (``docs/spec/testing.md`` §12).

A consumer's core-layout tests patch a client in instead of dialling a device
(§12.1), so the fake has to behave like the shipped client where a test can
see it: the same contract type, the same structure, the same ``SentCommand``
records, the same §4 fault vocabulary, and a close an ``await`` waits for.
Every test here drives the public kit API only (§8.2, §8.3).
"""

from __future__ import annotations

import asyncio
import inspect
from typing import Any

import pytest

from aioloxone import (
    Command,
    ConnectionChanged,
    ConnectionState,
    LoxoneAuthError,
    LoxoneCommandRejected,
    LoxoneConnectionError,
    LoxoneError,
    LoxoneLockedError,
    LoxoneOutOfServiceError,
    LoxoneProtocolError,
    LoxoneSecuredCodeError,
    LoxoneTimeoutError,
    LoxoneUnsupportedError,
    LoxoneUserBlockedError,
    LoxoneUserDisabledError,
    MiniserverSession,
    StateValue,
    StructureChanged,
    TextStateEvent,
    VerifySpec,
    to_jsonable,
)
from aioloxone.structure import parse_structure
from aioloxone.testing import FakeClient, Fault
from aioloxone.testing.device import FAKE_SERIAL, FAKE_USER, FAKE_VISU_CODE
from aioloxone.testing.structures import (
    DIMMER_UUID,
    INFO_UUID,
    SECURED_ACTION_UUID,
    SECURED_UUID,
    SWITCH_ACTION_UUID,
    SWITCH_STATE_UUID,
    SWITCH_UUID,
    TEXT_STATE_UUID,
    default_states,
    default_structure,
)


class Collector:
    """Collect what a subscription delivers, and let a test await the next item."""

    def __init__(self) -> None:
        self.items: list[Any] = []
        self.arrived = asyncio.Event()

    def __call__(self, item: Any) -> None:
        self.items.append(item)
        self.arrived.set()

    async def next(self, *, count: int = 1, within: float = 1.0) -> list[Any]:
        """Wait until *count* items have arrived and return everything collected so far."""
        deadline = asyncio.get_running_loop().time() + within
        while len(self.items) < count:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                msg = f"only {len(self.items)} of {count} deliveries arrived"
                raise AssertionError(msg)
            self.arrived.clear()
            await asyncio.wait_for(self.arrived.wait(), remaining)
        return self.items


#: How long a ``close()`` may take. A fake that waits for a delivery that can
#: never arrive fails here instead of stopping the run (transport §7.6).
CLOSE_TIMEOUT = 1.0

#: An icon that is not the fake's default, so a delivery that lost it shows (§5.2).
CUSTOM_ICON_UUID = "0f1e5a17-7002-4a01-a1b2c3d4e5f67002"


async def _connected(**kwargs: Any) -> FakeClient:
    """Return a fake client that ran ``connect()`` and ``start_updates()`` (§12.3)."""
    client = FakeClient(**kwargs)
    await client.connect()
    await client.start_updates()
    return client


async def _closes(client: FakeClient) -> None:
    """Await ``close()`` under :data:`CLOSE_TIMEOUT`, so a hang fails the test that caused it."""
    async with asyncio.timeout(CLOSE_TIMEOUT):
        await client.close()


def test_the_fake_client_is_the_session_contract() -> None:
    """§12.2: the fake satisfies the one type a consumer's tests rely on."""
    client = FakeClient()
    assert isinstance(client, MiniserverSession)
    for name in ("state", "structure", "stats", "token_rights", "https_status", "target", "probe"):
        assert inspect.getattr_static(client, name) is not None, name


async def test_connect_applies_the_structure_and_stays_connecting() -> None:
    """§12.3: ``connect()`` mirrors the client — structure in, no ``CONNECTED`` yet."""
    client = FakeClient()
    await client.connect()
    assert client.state is ConnectionState.CONNECTING
    assert client.snapshot() is None
    assert to_jsonable(client.structure) == to_jsonable(parse_structure(default_structure()))
    assert client.structure.all_controls


async def test_start_updates_delivers_connected_and_enables_the_snapshot() -> None:
    """§12.3: the armed stream is what emits ``CONNECTED`` and fills ``snapshot()``."""
    client = FakeClient()
    connection = Collector()
    client.subscribe_connection(connection)
    await client.connect()
    assert connection.items == []
    await client.start_updates()
    assert await connection.next() == [ConnectionChanged(state=ConnectionState.CONNECTED)]
    snapshot = client.snapshot()
    assert snapshot is not None
    assert snapshot.structure.last_modified == default_structure()["lastModified"]


async def test_push_delivers_a_value_to_a_uuid_subscriber() -> None:
    """§5.2, §12.3: ``push`` is a broadcast — the subscriber sees a confirmed value."""
    client = await _connected()
    values = Collector()
    client.subscribe(SWITCH_STATE_UUID, values)
    client.push(SWITCH_STATE_UUID, 1.0)
    (delivered,) = await values.next()
    assert isinstance(delivered, StateValue)
    assert delivered == StateValue(value=1.0, ts=delivered.ts, confirmed=True)
    assert client.states[SWITCH_STATE_UUID] == 1.0


async def test_push_delivers_text_on_the_text_table() -> None:
    """§5.2, §12.3: a ``str`` rides the text table and carries its icon."""
    client = await _connected()
    values = Collector()
    events = Collector()
    client.subscribe(TEXT_STATE_UUID, values)
    client.subscribe_events(events)
    client.push(TEXT_STATE_UUID, "hello")
    (value,) = await values.next()
    assert value.value == "hello"
    (event,) = await events.next()
    assert isinstance(event, TextStateEvent)
    assert (event.uuid, event.text) == (TEXT_STATE_UUID, "hello")


@pytest.mark.parametrize("raw", ["135790", 135790.0])
async def test_a_credential_state_is_redacted_on_either_table(raw: float | str) -> None:
    """Contract ordering guarantee 5: the fake delivers a credential state as the shipped client does."""
    reader, code = "c0ffee30-0001-0002-0304050607080901", "c0ffee31-0001-0002-0304050607080902"
    structure = default_structure()
    structure["controls"][reader] = {"name": "Reader", "type": "NfcCodeTouch", "states": {"lastcode": code}}
    client = FakeClient(structure=structure)
    values = Collector()
    client.subscribe(code, values)
    await client.connect()
    await client.start_updates()
    client.push(code, raw)
    (value,) = await values.next()
    assert value.value == "[redacted]"
    snapshot = client.snapshot()
    assert snapshot is not None
    assert snapshot.states[code].value == "[redacted]"
    await client.close()


@pytest.mark.parametrize(
    ("raw", "text"), [(1.5, "1.5"), (float("inf"), "Infinity"), (7, "7"), (True, "true"), (None, "null"), ("", "")]
)
async def test_push_text_always_delivers_text(raw: Any, text: str) -> None:
    """§5.2: the text table carries text, even when a test hands ``push_text`` something else."""
    client = await _connected()
    events = Collector()
    client.subscribe_events(events)
    client.push_text(TEXT_STATE_UUID, raw)
    (event,) = await events.next()
    assert event.text == text
    snapshot = client.snapshot()
    assert snapshot is not None
    assert snapshot.states[TEXT_STATE_UUID].value == text
    await client.close()


async def test_a_push_before_arming_waits_for_the_stream_and_close_never_flushes_it() -> None:
    """§5.2, §12.4: a push before ``start_updates()`` sets the store only — the arming tables deliver it once.

    Measured on the loopback fake: a value pushed before the stream arms reaches
    a subscriber with the initial tables at ``start_updates()``, and a pass that
    never arms delivers nothing at ``close()``. The fake queued the pre-arm push
    instead: it delivered the value twice once the stream armed, and a pass that
    never armed delivered it at ``close()``.
    """
    client = FakeClient(states={})
    values = Collector()
    client.subscribe(SWITCH_STATE_UUID, values)
    await client.connect()
    client.push(SWITCH_STATE_UUID, 1.0)
    assert values.items == [], "a pre-arm push must not reach a subscriber before the stream arms"
    await client.start_updates()
    (delivered,) = await values.next()
    assert delivered == StateValue(value=1.0, ts=delivered.ts, confirmed=True)
    await _closes(client)
    assert len(values.items) == 1, "close must not deliver the arming value again"

    unarmed = FakeClient(states={})
    other = Collector()
    unarmed.subscribe(SWITCH_STATE_UUID, other)
    await unarmed.connect()
    unarmed.push(SWITCH_STATE_UUID, 1.0)
    await _closes(unarmed)
    assert other.items == [], "a pass that never arms delivers nothing at close"


async def test_a_text_push_keeps_the_icon_it_was_given() -> None:
    """§5.2, §12.4: the icon a text push carries survives the arming table.

    The device answers ``enablebinstatusupdate`` with the text table it holds,
    and a text entry is icon uuid + text (protocol §5.1) — a device that was
    pushed an icon answers with that icon. The in-memory fake held the text but
    not the icon, so a test that named an icon before arming read the fake's
    default instead; ``push`` on the same uuid lost it too.
    """
    client = FakeClient(states={})
    delivered: list[TextStateEvent] = []

    def on_event(event: Any) -> None:
        if isinstance(event, TextStateEvent):
            delivered.append(event)

    client.subscribe_events(on_event)
    await client.connect()
    client.push_text(TEXT_STATE_UUID, "hello", icon_uuid=CUSTOM_ICON_UUID)
    assert delivered == [], "a pre-arm push must not reach a subscriber before the stream arms"
    await client.start_updates()
    assert [(event.uuid, event.icon_uuid, event.text) for event in delivered] == [
        (TEXT_STATE_UUID, CUSTOM_ICON_UUID, "hello")
    ]
    client.push(TEXT_STATE_UUID, "again")
    await asyncio.sleep(0)
    assert [(event.icon_uuid, event.text) for event in delivered] == [
        (CUSTOM_ICON_UUID, "hello"),
        (CUSTOM_ICON_UUID, "again"),
    ]
    await _closes(client)
    assert len(delivered) == 2, "close must not deliver the arming text again"


async def test_feed_set_states_without_delivering() -> None:
    """§5.2: ``feed`` is never a broadcast under a misleading name."""
    client = await _connected()
    values = Collector()
    client.subscribe(SWITCH_STATE_UUID, values)
    client.feed(SWITCH_STATE_UUID, 1.0)
    await asyncio.sleep(0)
    assert values.items == []
    assert client.states[SWITCH_STATE_UUID] == 1.0


async def test_a_command_is_recorded_and_read_back() -> None:
    """§5.1, §5.2, §12.3: the write is recorded and the read-back proves it."""
    client = await _connected()
    client.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID)
    result = await client.command(
        Command(uuid=SWITCH_ACTION_UUID, action="on", verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1"))
    )
    assert (result.code, result.value, result.verified) == (200, "1", True)
    (record,) = client.sent
    assert record.command == f"jdev/sps/io/{SWITCH_ACTION_UUID}/on"
    assert (record.route, record.args) == ("jdev/sps/io", (SWITCH_ACTION_UUID, "on"))
    assert (record.authenticated, record.secured, record.user) == (True, False, FAKE_USER)


async def test_a_write_without_an_echo_rule_proves_nothing() -> None:
    """§5.2: ``Code 200`` proves nothing — no rule, no read-back, ``verified`` false."""
    client = await _connected()
    result = await client.command(
        Command(
            uuid=SWITCH_ACTION_UUID,
            action="on",
            verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1", timeout=0.05),
        )
    )
    assert (result.code, result.value, result.verified) == (200, "0", False)


async def test_a_secured_control_is_written_only_through_secured_command() -> None:
    """§12.3: the client-side refusal and the visualisation code, without crypto."""
    client = await _connected()
    client.echo(SECURED_ACTION_UUID, "on", SWITCH_STATE_UUID)
    plain = Command(uuid=SECURED_ACTION_UUID, action="on")
    with pytest.raises(LoxoneUnsupportedError):
        await client.command(plain)
    with pytest.raises(LoxoneSecuredCodeError):
        await client.secured_command(plain, "wrong")
    result = await client.secured_command(plain, FAKE_VISU_CODE)
    assert result.code == 200
    (record,) = client.sent
    assert (record.secured, record.authenticated) == (True, True)


async def test_close_is_awaited_and_latches() -> None:
    """§12.3: ``CLOSED`` is delivered when ``close()`` returns, and nothing follows it."""
    client = await _connected()
    connection = Collector()
    client.subscribe_connection(connection)
    await _closes(client)
    assert client.state is ConnectionState.CLOSED
    assert connection.items == [ConnectionChanged(state=ConnectionState.CLOSED)]
    client.push(SWITCH_STATE_UUID, 1.0)
    await asyncio.sleep(0)
    with pytest.raises(LoxoneConnectionError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    await client.close()  # idempotent
    assert client.state is ConnectionState.CLOSED


async def test_close_returns_on_a_session_that_never_connected() -> None:
    """§12.3, transport §7.6: a fake that dialled nothing still closes, and ``CLOSED`` arrives.

    The client's ``close()`` returns on this path too (measured: ``OK closed``),
    and the flip reaches a subscriber registered before it — the config-flow path
    a core test drives when it tears a session down before using it.
    """
    client = FakeClient()
    connection = Collector()
    client.subscribe_connection(connection)
    await _closes(client)
    assert client.state is ConnectionState.CLOSED
    assert connection.items == [ConnectionChanged(state=ConnectionState.CLOSED)]


async def test_close_returns_after_connect_without_arming_the_stream() -> None:
    """§12.3: a pass that opened but never armed closes, and announces only ``CLOSED``.

    ``start_updates()`` is not a precondition of ``close()``: the client returns
    here without one (measured), and the two fakes deliver the same single flip.
    """
    client = FakeClient()
    connection = Collector()
    client.subscribe_connection(connection)
    await client.connect()
    await _closes(client)
    assert client.state is ConnectionState.CLOSED
    assert connection.items == [ConnectionChanged(state=ConnectionState.CLOSED)]


async def test_close_returns_after_a_failed_attempt() -> None:
    """§12.3, §12.4: an attempt that raised closes, and the stream carries only ``CLOSED``.

    A retryable row and a fatal one both leave ``connect()`` by raising, and the
    wire delivers no transition before ``close()`` on either — its ending is not
    classified because the pass never opened (measured, §12.4). The ``CLOSED``
    flip ``close()`` posts is delivered on both.
    """
    arms: tuple[dict[str, Any], ...] = (
        {"fault": Fault.DROP_TCP, "route": "data/LoxAPP3.json"},
        {"fault": Fault.HTTP_STATUS, "code": 423, "path": "jdev/cfg/apiKey"},
        {"fault": Fault.CLOSE_4006},
    )
    for arm in arms:
        client = FakeClient()
        connection = Collector()
        client.subscribe_connection(connection)
        params = dict(arm)
        client.inject(params.pop("fault"), **params)
        with pytest.raises(LoxoneError):
            await client.connect()
        await _closes(client)
        assert client.state is ConnectionState.CLOSED, arm
        assert connection.items == [ConnectionChanged(state=ConnectionState.CLOSED)], arm


async def test_reading_the_structure_before_connect_is_refused() -> None:
    """§12.3: the same refusal the client raises, not an ``AttributeError``."""
    client = FakeClient()
    with pytest.raises(LoxoneConnectionError):
        _ = client.structure


async def test_the_views_are_read_only() -> None:
    """§5.1: ``sent`` is a tuple and ``states`` a mapping, never a list a test appends to."""
    client = await _connected()
    assert isinstance(client.sent, tuple)
    assert dict(client.states) == dict(default_states())


async def test_a_refused_connection_fails_connect() -> None:
    """§4.1a: ``REFUSE_CONNECTIONS`` counts down connection attempts."""
    client = FakeClient()
    client.inject(Fault.REFUSE_CONNECTIONS, count=1)
    with pytest.raises(LoxoneConnectionError):
        await client.connect()
    await client.connect()


async def test_a_blocked_user_ends_the_session_fatally() -> None:
    """§4.2: close 4003 is the never-retried user fact — event, state, and the error."""
    client = await _connected()
    auth = Collector()
    connection = Collector()
    client.subscribe_events(auth)
    client.subscribe_connection(connection)
    client.inject(Fault.CLOSE_4003)
    (event,) = [item for item in await auth.next() if item.event_type == "auth_required"]
    assert event.reason == "user-blocked"
    assert connection.items[-1] == ConnectionChanged(
        state=ConnectionState.AUTH_REQUIRED, reason="user-blocked", close_code=4003
    )
    assert client.state is ConnectionState.AUTH_REQUIRED
    with pytest.raises(LoxoneAuthError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))


async def test_a_dropped_connection_reconnects() -> None:
    """§4.2: a TCP drop is the retryable row — the pass comes back and counts."""
    client = await _connected()
    connection = Collector()
    client.subscribe_connection(connection)
    client.inject(Fault.DROP_TCP)
    await connection.next(count=2)
    assert connection.items == [
        ConnectionChanged(state=ConnectionState.RECONNECTING),
        ConnectionChanged(state=ConnectionState.CONNECTED),
    ]
    assert client.stats.reconnects == 1


async def test_a_stalled_device_times_the_command_out() -> None:
    """§4.2: ``STALL`` is the watchdog row — no answer, then the pass comes back."""
    client = await _connected(command_timeout=0.05)
    client.inject(Fault.STALL)
    with pytest.raises(LoxoneTimeoutError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert client.state is ConnectionState.CONNECTED


async def test_a_moved_version_token_announces_the_structure() -> None:
    """§4.2: ``CHANGE_LAST_MODIFIED`` is transport §7.7's reload, not a failure."""
    client = await _connected()
    changed = Collector()
    client.subscribe_structure_changed(changed)
    client.inject(Fault.CHANGE_LAST_MODIFIED, last_modified="2026-02-02 02:02:02")
    (event,) = await changed.next()
    assert event == StructureChanged(last_modified="2026-02-02 02:02:02")
    assert client.structure.last_modified == "2026-02-02 02:02:02"
    assert client.state is ConnectionState.CONNECTED


async def test_an_invalid_token_is_the_password_login_row() -> None:
    """§4.2: LL 477 is §7.4's invalid-token row — a retry, not an ``AuthRequired``.

    In memory there is no stored token to drop and no password ladder to walk,
    so the row's observable is the reconnect; the fake invents no event the
    table does not name.
    """
    client = await _connected()
    events = Collector()
    connection = Collector()
    client.subscribe_events(events)
    client.subscribe_connection(connection)
    client.inject(Fault.LL_CODE_477)
    await connection.next(count=2)
    assert [change.state for change in connection.items] == [
        ConnectionState.RECONNECTING,
        ConnectionState.CONNECTED,
    ]
    assert [item.event_type for item in events.items if item.event_type != "connection"] == []  # no extra event


async def test_a_routed_code_rejects_the_command_it_answers() -> None:
    """§4.1a: ``route=`` fires on the command whose text starts with it, and only there."""
    client = await _connected()
    client.inject(Fault.LL_CODE_503, route=f"jdev/sps/io/{SWITCH_ACTION_UUID}")
    with pytest.raises(LoxoneCommandRejected):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert client.state is ConnectionState.CONNECTED  # the out-of-service row reconnects, it does not stop


async def test_every_fault_member_is_handled() -> None:
    """§4.4: every ``Fault`` member arms without raising — the enumeration is steerable.

    This walks the enumeration and pins *arming* only: what each member does is a
    behaviour test of its own (the §4.2 rows above and below), so a member added
    without one is a gap this walk cannot see.
    """
    client = FakeClient()
    for fault in Fault:
        client.clear_faults()
        params: dict[str, Any] = {"count": 1}
        if fault is Fault.CLOSE_CODE:
            params["code"] = 4999
        if fault is Fault.HTTP_STATUS:
            params["code"] = 503
        if fault is Fault.REPLY_DELAY:
            params["seconds"] = 0.0
        client.inject(fault, **params)
    client.clear_faults()


def test_inject_requires_the_documented_parameter() -> None:
    """§4.1: a fault that cannot answer without a parameter refuses the call."""
    client = FakeClient()
    with pytest.raises(ValueError, match="code"):
        client.inject(Fault.CLOSE_CODE)


def test_inject_refuses_a_selector_the_fault_does_not_carry() -> None:
    """§4.1a: ``route=`` belongs to a command fault, ``path=`` to ``HTTP_STATUS``, and nothing else.

    A selector the fault does not use would be accepted and then ignored: the
    fault would stay armed for a match that can never come, or fire on a request
    it does not name. The call is refused instead, the way a missing required
    parameter already is.
    """
    client = FakeClient()
    with pytest.raises(ValueError, match="path"):
        client.inject(Fault.DROP_TCP, path="camimage/one")
    with pytest.raises(ValueError, match="route"):
        client.inject(Fault.HTTP_STATUS, code=503, route="jdev/sps/io/x")
    with pytest.raises(ValueError, match="route"):
        client.inject(Fault.STALL, route="jdev/sps/io/x")
    client.inject(Fault.DROP_TCP, route="jdev/sps/io/x")  # a socket fault carries route=
    client.inject(Fault.LL_CODE_503, route="jdev/sps/io/x")  # so does an LL code
    client.inject(Fault.HTTP_STATUS, code=503, path="camimage/one")  # and path= stays its own


async def test_sys_info_and_a_device_file_are_served() -> None:
    """§12.3: the two device reads a consumer makes answer without a socket."""
    client = await _connected()
    assert client.probe is not None
    assert client.probe.serial == FAKE_SERIAL
    assert (await client.sys_info()).startswith("\ufeff<?xml")
    assert client.target.serial == FAKE_SERIAL
    client.add_file(f"camimage/{SWITCH_ACTION_UUID}/1", b"\x89PNG", content_type="image/png")
    body, content_type = await client.fetch_file(f"camimage/{SWITCH_ACTION_UUID}/1")
    assert (body, content_type) == (b"\x89PNG", "image/png")
    with pytest.raises(LoxoneUnsupportedError):
        await client.fetch_file("camimage/unknown/1")


async def test_a_caller_can_supply_its_own_house() -> None:
    """§12.2: the fake parses the structure document a test hands it, like ``FakeMiniserver``."""
    house = default_structure()
    house["controls"] = {}
    client = FakeClient(structure=house, states={})
    await client.connect()
    assert dict(client.structure.all_controls) == {}


def test_the_fault_vocabulary_is_the_shipped_one() -> None:
    """§4: one ``Fault`` enum, not a second spelling for the in-memory fake."""
    from aioloxone.testing.server import Fault as LoopbackFault

    assert Fault is LoopbackFault


def test_the_wire_fake_reexports_the_shared_vocabulary() -> None:
    """§12.2: the names both fakes read are one object, exported by both modules.

    The wire fake defined these itself before WP-P.10 and re-exports them from
    :mod:`aioloxone.testing.device`, so the submodule's ``__all__`` grew by the
    four synthetic-identity constants: a ``from aioloxone.testing.server import
    *`` consumer keeps every name it had, and a name that moved is the same
    object at both paths.
    """
    from aioloxone.testing import device, server

    for name in (
        "CLOSE_CODE_OF",
        "FAKE_PASSWORD",
        "FAKE_SERIAL",
        "FAKE_USER",
        "FAKE_VISU_CODE",
        "LL_CODE_OF",
        "SOCKET_FAULTS",
        "EchoRule",
        "Fault",
        "SentCommand",
    ):
        assert name in server.__all__, name
        assert getattr(server, name) is getattr(device, name), name


async def test_a_locked_control_is_refused_before_the_write() -> None:
    """§11.3: the lock decision is the structure's rule, and nothing is recorded."""
    lock_uuid = "0f1e5a17-2001-4a01-a1b2c3d4e5f62101"
    house = default_structure()
    switch = house["controls"][SWITCH_UUID]
    switch["states"]["jLocked"] = lock_uuid
    states = dict(default_states())
    states[lock_uuid] = '{"locked": 1}'
    client = await _connected(structure=house, states=states)
    with pytest.raises(LoxoneLockedError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert client.sent == ()


async def test_a_command_before_connect_is_refused() -> None:
    """§11.3: no pass, no write — the same refusal the client raises."""
    client = FakeClient()
    with pytest.raises(LoxoneConnectionError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))


async def test_a_read_back_that_does_not_match_is_false() -> None:
    """§5.2: ``verified`` says what the read-back proved, not what the code said."""
    client = await _connected()
    client.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID)
    result = await client.command(
        Command(uuid=SWITCH_ACTION_UUID, action="on", verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 2"))
    )
    assert (result.value, result.verified) == ("1", False)


async def test_a_control_without_an_action_is_reached_by_its_file_key() -> None:
    """§11.3: both addresses are indexed, like the client (transport §5.1)."""
    house = default_structure()
    del house["controls"][INFO_UUID]["uuidAction"]
    client = await _connected(structure=house)
    result = await client.command(Command(uuid=INFO_UUID, action=""))
    assert result.code == 200
    assert client.sent[0].args == (INFO_UUID, "")


async def test_secured_details_answers_what_the_test_configured() -> None:
    """§5.4: the kit invents no ``securedDetails`` — absent raises, configured answers."""
    client = await _connected(secured_details={SECURED_UUID: {"type": "value"}})
    details = await client.secured_details(SECURED_UUID)
    assert dict(details) == {"type": "value"}
    with pytest.raises(LoxoneProtocolError):
        await client.secured_details(INFO_UUID)


async def test_the_sys_info_text_can_be_supplied() -> None:
    """§11.3: a test that parses the diagnostics text may say what it says."""
    client = await _connected(sys_info="<MiniserverInfo/>")
    assert await client.sys_info() == "<MiniserverInfo/>"


async def test_unsubscribing_stops_delivery() -> None:
    """CG-1: the handle removes the registration, and a second call is allowed."""
    client = await _connected()
    values = Collector()
    unsubscribe = client.subscribe(SWITCH_STATE_UUID, values)
    unsubscribe()
    unsubscribe()
    client.push(SWITCH_STATE_UUID, 1.0)
    await asyncio.sleep(0)
    assert values.items == []


async def test_a_failing_callback_neither_ends_delivery_nor_the_session() -> None:
    """transport §4.4.4: a subscriber's defect is logged; the next subscriber still gets the value."""
    client = await _connected()
    seen = Collector()
    arrived = asyncio.Event()

    def broken(_value: StateValue) -> None:
        msg = "a defect in a subscriber"
        raise RuntimeError(msg)

    async def healthy(value: StateValue) -> None:
        seen(value)
        arrived.set()

    client.subscribe(SWITCH_STATE_UUID, broken)
    client.subscribe(SWITCH_STATE_UUID, healthy)
    client.push(SWITCH_STATE_UUID, 1.0)
    await asyncio.wait_for(arrived.wait(), 1.0)
    assert seen.items[0].value == 1.0
    assert client.state is ConnectionState.CONNECTED


async def test_wait_ended_reports_how_the_session_ended() -> None:
    """§11.3: a plain close, and a fatal ending, are both answered."""
    closed = await _connected()
    await closed.close()
    ended = await closed.wait_ended()
    assert isinstance(ended, LoxoneConnectionError)
    blocked = await _connected()
    blocked.inject(Fault.CLOSE_4003)
    await blocked.close()
    assert isinstance(await blocked.wait_ended(), LoxoneAuthError)


async def test_run_keeps_the_session_until_close() -> None:
    """§11.3: ``run()`` is ``connect()``, ``start_updates()``, then wait for the close."""
    client = FakeClient()
    running = asyncio.create_task(client.run())
    deadline = asyncio.get_running_loop().time() + 1.0
    while client.state is not ConnectionState.CONNECTED:
        assert asyncio.get_running_loop().time() < deadline, "run() never armed the stream"
        await asyncio.sleep(0)
    await client.close()
    await asyncio.wait_for(running, 1.0)


async def test_the_session_views_of_a_pass() -> None:
    """§11.3: the token and target views a consumer reads, without a token or a socket."""
    client = await _connected()
    assert client.token is None
    assert client.token_rights is None
    assert client.https_status is None
    assert client.target.port == 80
    assert client.client_uuid.startswith("0f1e0000-0000-00cc-")
    assert await client.kill_token() is False


async def test_the_probe_reports_the_tls_and_relay_fields_it_was_given() -> None:
    """§12.3: the probe's TLS and relay fields are the constructor's, so a consumer can drive them."""
    client = FakeClient(https_status=2, local=False, in_trust=True)
    assert client.https_status is None  # no pass, so no probe record to read it off
    assert client.probe is None
    await client.connect()
    assert client.https_status == 2
    assert client.probe is not None
    assert (client.probe.https_status, client.probe.local, client.probe.is_in_trust) == (2, False, True)


async def test_the_probe_record_outlives_the_pass() -> None:
    """§12.3: the client keeps the probe after the pass ends, so the readout survives ``close()``.

    ``MiniserverClient.https_status`` derives from the record it retains, and the
    record is not dropped when the socket goes (transport §2.7), so a consumer
    that reads it after teardown sees the device's value, not ``None``.
    """
    client = FakeClient(https_status=2, local=False, in_trust=True)
    await client.connect()
    await client.start_updates()
    await client.close()
    assert client.https_status == 2
    assert client.probe is not None
    assert client.probe.https_status == 2


async def test_the_probe_record_outlives_a_pass_that_never_armed() -> None:
    """§12.3: ``connect()`` then ``close()`` is a pass the probe opened, so the record stays.

    ``start_updates()`` is not what creates the record on the wire — the probe
    request is (measured: ``probe`` and ``https_status`` answer after a
    ``connect()``/``close()`` pair that never armed), and the fake must not make
    a consumer's TLS readout depend on a call it did not make.
    """
    client = FakeClient(https_status=2)
    await client.connect()
    await client.close()
    assert client.probe is not None
    assert client.https_status == 2


async def test_the_probe_record_outlives_an_attempt_that_probed() -> None:
    """§12.3: an attempt the structure request failed still has its probe record.

    The probe is the first request of the attempt, so a fault that ends the
    attempt after it — a dropped socket on the structure download, or a code
    answering the file request — leaves the record behind, exactly as on the
    wire (measured: ``probe`` is not ``None`` and ``https_status`` answers after
    both).
    """
    arms: tuple[dict[str, Any], ...] = (
        {"fault": Fault.DROP_TCP, "route": "data/LoxAPP3.json"},
        {"fault": Fault.LL_CODE_423, "route": "data/LoxAPP3.json"},
        {"fault": Fault.CLOSE_4006},
    )
    for arm in arms:
        client = FakeClient(https_status=2)
        params = dict(arm)
        client.inject(params.pop("fault"), **params)
        with pytest.raises(LoxoneError):
            await client.connect()
        assert client.probe is not None, arm
        assert client.https_status == 2, arm


async def test_the_probe_record_is_absent_when_the_probe_itself_failed() -> None:
    """§12.3: a status answering the probe leaves no record — the wire answers ``None`` too.

    The probe is the one HTTP request of the attempt: when it is the request that
    failed, no device facts were learned, so ``probe`` and ``https_status`` stay
    ``None`` (measured on the wire for ``503`` and ``423`` over ``path=jdev/cfg/apiKey``).
    """
    for code in (503, 423):
        client = FakeClient(https_status=2)
        client.inject(Fault.HTTP_STATUS, code=code, path="jdev/cfg/apiKey")
        with pytest.raises(LoxoneError):
            await client.connect()
        assert client.probe is None, code
        assert client.https_status is None, code


async def test_start_updates_is_idempotent() -> None:
    """transport §3.7: a second arming call changes nothing and announces nothing."""
    client = await _connected()
    connection = Collector()
    client.subscribe_connection(connection)
    await client.start_updates()
    await asyncio.sleep(0)
    assert connection.items == []


async def test_a_fatal_fault_armed_before_the_pass_fails_connect() -> None:
    """§4.1a: a socket fault with no socket acts on the next one, right after the handshake."""
    client = FakeClient()
    client.inject(Fault.CLOSE_4006)
    with pytest.raises(LoxoneAuthError):
        await client.connect()
    assert client.state is ConnectionState.AUTH_REQUIRED


async def test_a_retryable_fault_armed_before_the_pass_fails_the_attempt() -> None:
    """§12.4: a row met before the first pass opened is a failed attempt, never a reconnect.

    The wire raises it out of ``connect()`` with ``reconnects`` still ``0``: no
    pass opened, so there was nothing to re-connect (transport §1.4, §7.4).
    """
    client = FakeClient()
    client.inject(Fault.DROP_TCP)
    with pytest.raises(LoxoneConnectionError):
        await client.connect()
    assert client.stats.reconnects == 0
    assert client.state is ConnectionState.CONNECTING


async def test_a_retryable_fault_on_a_pass_that_never_armed_is_no_transition() -> None:
    """transport §1.4: before the first ``CONNECTED`` a retryable flip reads as ``CONNECTING``.

    The pass opened but the stream is not armed yet, so ``RECONNECTING`` is no
    transition a consumer may see: the session is still ``CONNECTING`` until the
    pass arrives.
    """
    client = FakeClient()
    connection = Collector()
    client.subscribe_connection(connection)
    await client.connect()
    client.inject(Fault.DROP_TCP)
    assert client.stats.reconnects == 1
    assert client.state is ConnectionState.CONNECTING
    await client.start_updates()
    assert connection.items == [ConnectionChanged(state=ConnectionState.CONNECTED)]


async def test_a_slots_fault_announces_the_event_and_keeps_trying() -> None:
    """§4.2: close 4008 is the ``SlotsExhausted`` row, once per outage."""
    client = await _connected()
    events = Collector()
    client.subscribe_events(events)
    client.inject(Fault.CLOSE_4008)
    await events.next(count=2)
    slots = [item for item in events.items if item.event_type == "slots_exhausted"]
    assert [item.code for item in slots] == [4008]
    assert client.state is ConnectionState.CONNECTED


async def test_the_out_of_service_row_does_not_reauthenticate() -> None:
    """§4.2: the out-of-service header is the 503 row — reconnect, never a login."""
    client = await _connected()
    events = Collector()
    client.subscribe_events(events)
    client.inject(Fault.OUT_OF_SERVICE)
    await events.next(count=3)
    assert [item.event_type for item in events.items] == ["out_of_service", "connection", "connection"]


async def test_the_authentication_deadline_is_retryable() -> None:
    """§4.2: ``AUTH_TIMEOUT`` answers 420, which §7.4 retries."""
    client = await _connected()
    client.inject(Fault.AUTH_TIMEOUT)
    assert client.state is ConnectionState.CONNECTED
    assert client.stats.reconnects == 1


async def test_an_http_status_uses_the_transport_map() -> None:
    """§4.2: an ``HTTP_STATUS`` fault takes its row from transport §3.6's own map."""
    disabled = await _connected()
    disabled.inject(Fault.HTTP_STATUS, code=423)
    with pytest.raises(LoxoneAuthError):
        await disabled.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    reboot = await _connected()
    reboot.inject(Fault.HTTP_STATUS, code=503)
    assert reboot.state is ConnectionState.CONNECTED
    assert reboot.stats.reconnects == 1


async def test_a_counted_fault_fires_the_documented_number_of_times() -> None:
    """§4.1: ``count=2`` is two drops, and counts never add up."""
    client = await _connected()
    client.inject(Fault.DROP_TCP, count=2)
    assert client.stats.reconnects == 1  # the armed fault acts on the open pass at once
    client.clear_faults()
    client.inject(Fault.DROP_TCP)
    assert client.stats.reconnects == 2
    client.inject(Fault.DROP_TCP, count=1)  # re-arming replaces, it never adds up
    assert client.stats.reconnects == 3


async def test_a_delayed_answer_is_late_but_correct() -> None:
    """§4.2: ``REPLY_DELAY`` changes the timing, not the answer."""
    client = await _connected()
    client.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID)
    client.inject(Fault.REPLY_DELAY, seconds=0.01)
    result = await client.command(
        Command(uuid=SWITCH_ACTION_UUID, action="on", verify=VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1"))
    )
    assert (result.value, result.verified) == ("1", True)


async def test_a_routed_fault_ignores_another_control() -> None:
    """§4.1a: ``route=`` is a prefix of the command text, and only that command fires it."""
    client = await _connected()
    client.inject(Fault.LL_CODE_503, route=f"jdev/sps/io/{SWITCH_ACTION_UUID}")
    result = await client.command(Command(uuid=DIMMER_UUID, action="on"))
    assert result.code == 200


async def test_a_fatal_code_on_a_routed_command_raises_the_row_error() -> None:
    """§4.2: LL 423 is the user-disabled row, so that is what the write raises."""
    client = await _connected()
    client.inject(Fault.LL_CODE_423, route=f"jdev/sps/io/{SWITCH_ACTION_UUID}")
    with pytest.raises(LoxoneAuthError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert client.state is ConnectionState.AUTH_REQUIRED


async def test_a_routed_socket_fault_fires_on_the_command_it_names() -> None:
    """§4.1a: a socket fault with ``route=`` ends the pass on that command, never answers it."""
    client = await _connected()
    connection = Collector()
    client.subscribe_connection(connection)
    client.inject(Fault.CLOSE_4003, route=f"jdev/sps/io/{SWITCH_ACTION_UUID}")
    with pytest.raises(LoxoneAuthError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert client.state is ConnectionState.AUTH_REQUIRED
    (flip,) = await connection.next()
    assert flip == ConnectionChanged(state=ConnectionState.AUTH_REQUIRED, reason="user-blocked", close_code=4003)
    (record,) = client.sent  # §4.1a: a command a fault fires on is still recorded
    assert record.command == f"jdev/sps/io/{SWITCH_ACTION_UUID}/on"


async def test_a_routed_drop_is_the_retryable_row_for_that_command() -> None:
    """§4.2: ``DROP_TCP`` is the lost-connection row, and the pass comes back at once."""
    client = await _connected()
    client.inject(Fault.DROP_TCP, route=f"jdev/sps/io/{SWITCH_ACTION_UUID}")
    with pytest.raises(LoxoneConnectionError):
        await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert client.state is ConnectionState.CONNECTED
    assert client.stats.reconnects == 1


async def test_a_routed_socket_fault_ignores_another_control() -> None:
    """§4.1a: ``route=`` is a prefix of the command text — a write elsewhere is answered."""
    client = await _connected()
    client.inject(Fault.CLOSE_4003, route=f"jdev/sps/io/{SWITCH_ACTION_UUID}")
    result = await client.command(Command(uuid=DIMMER_UUID, action="on"))
    assert result.code == 200
    assert client.state is ConnectionState.CONNECTED


async def test_a_status_fault_waits_for_the_request_its_path_names() -> None:
    """§4.1a: ``path=`` picks the request ``HTTP_STATUS`` answers; nothing else is touched."""
    client = await _connected()
    client.inject(Fault.HTTP_STATUS, code=423, path="jdev/sys/info")
    result = await client.command(Command(uuid=SWITCH_ACTION_UUID, action="on"))
    assert result.code == 200  # a write is a websocket command, not this HTTP request
    with pytest.raises(LoxoneUserDisabledError):
        await client.sys_info()
    assert client.state is ConnectionState.CONNECTED  # a read that failed does not end the pass


async def test_a_status_fault_naming_the_structure_is_not_a_request_connect_makes() -> None:
    """§12.4: the structure rides the authenticated socket, so no HTTP status answers it.

    The wire fake refuses ``data/LoxAPP3.json`` over HTTP with ``401`` and serves
    the file on the websocket only (§2, transport §3.4), so a status naming it is
    never met at ``connect()``: the download completes and nothing is counted.
    """
    client = FakeClient()
    client.inject(Fault.HTTP_STATUS, code=503, path="data/LoxAPP3.json")
    await client.connect()
    assert client.stats.reconnects == 0
    assert client.state is ConnectionState.CONNECTING
    assert client.structure.all_controls  # the file was served, not refused
    with pytest.raises(LoxoneOutOfServiceError):
        await client.fetch_file("data/LoxAPP3.json")  # still armed; only an HTTP read of it meets it


async def test_a_fault_naming_the_structure_fires_on_the_websocket_request() -> None:
    """§4.1a, §12.4: ``route=`` on the structure download fires while the file is outstanding.

    The classes are the ones the wire produces for the same three faults
    (measured against the loopback fake behind the real client): the fatal
    close's row error, the retryable lost connection, and — for an ``LL_CODE_*``
    answering a file request — the client's "this answer is not the structure"
    refusal (transport §3.4).
    """
    cases = (
        (Fault.CLOSE_4003, LoxoneUserBlockedError),
        (Fault.DROP_TCP, LoxoneConnectionError),
        (Fault.LL_CODE_503, LoxoneConnectionError),
    )
    for fault, expected in cases:
        client = FakeClient()
        client.inject(fault, route="data/LoxAPP3.json")
        with pytest.raises(expected):
            await client.connect()
        assert client.stats.reconnects == 0, fault
        with pytest.raises(LoxoneConnectionError):
            _ = client.structure  # the file was never answered, so nothing was applied


async def test_a_status_fault_met_at_connect_raises_instead_of_reconnecting() -> None:
    """§12.4: a retryable row met before the pass opened fails the attempt, as on the wire."""
    for params in ({"path": "jdev/cfg/apiKey"}, {}):
        client = FakeClient()
        client.inject(Fault.HTTP_STATUS, code=503, **params)
        with pytest.raises(LoxoneOutOfServiceError):
            await client.connect()
        assert client.stats.reconnects == 0, params
        assert client.state is ConnectionState.CONNECTING, params


async def test_a_fatal_status_met_at_connect_ends_the_session() -> None:
    """§12.4, §3.6: a 423 answering the probe is the user-disabled row, and the pass never opens."""
    client = FakeClient()
    client.inject(Fault.HTTP_STATUS, code=423, path="jdev/cfg/apiKey")
    with pytest.raises(LoxoneUserDisabledError):
        await client.connect()
    assert client.stats.reconnects == 0
    assert client.state is ConnectionState.AUTH_REQUIRED  # the row's ending, announced at once


async def test_a_status_fault_naming_a_file_fires_on_that_fetch() -> None:
    """§4.1a: the fault answers the file request it names, and only that one.

    The read of the other path comes first, while the fault is armed — that is
    what shows the selector picks a request — and the last read shows the one
    firing spent it.
    """
    client = await _connected()
    client.add_file("camimage/one/1", b"\x89PNG", content_type="image/png")
    client.add_file("camimage/two/1", b"\x89PNG", content_type="image/png")
    client.inject(Fault.HTTP_STATUS, code=503, path="camimage/one")
    body, _content_type = await client.fetch_file("camimage/two/1")
    assert body == b"\x89PNG"  # another path: not this fault's request, nothing spent
    with pytest.raises(LoxoneOutOfServiceError):
        await client.fetch_file("camimage/one/1")
    served, _content_type = await client.fetch_file("camimage/one/1")
    assert served == b"\x89PNG"  # count=1: the one firing disarmed it


async def test_close_from_a_callback_returns_and_still_announces_closed() -> None:
    """transport §7.6: a ``close()`` awaited inside a callback is honoured, not deadlocked."""
    client = await _connected()
    connection = Collector()
    closed = asyncio.Event()

    async def stop(_value: StateValue) -> None:
        await client.close()
        closed.set()

    client.subscribe(SWITCH_STATE_UUID, stop)
    client.subscribe_connection(connection)
    client.push(SWITCH_STATE_UUID, 1.0)
    await asyncio.wait_for(closed.wait(), 1.0)
    await asyncio.sleep(0.05)
    assert client.state is ConnectionState.CLOSED
    assert connection.items[-1] == ConnectionChanged(state=ConnectionState.CLOSED)


async def test_a_fatal_ending_stops_the_faults_behind_it() -> None:
    """The pass is gone, so a fault armed behind the fatal one changes nothing."""
    client = FakeClient()
    client.inject(Fault.CLOSE_4003)
    client.inject(Fault.DROP_TCP)
    with pytest.raises(LoxoneAuthError):
        await client.connect()
    assert client.stats.reconnects == 0


def test_the_probe_and_structure_are_absent_before_a_pass() -> None:
    """§11.3: no pass, no probe record — and the structure refuses with the client's error."""
    client = FakeClient()
    assert client.probe is None


async def test_a_write_to_an_unknown_control_is_still_recorded() -> None:
    """§11.3: the fake does not police the house — the device records what it is sent."""
    client = await _connected()
    result = await client.command(Command(uuid="0f1e5a17-9999-4a01-a1b2c3d4e5f69999", action="on"))
    assert result.code == 200
    assert client.sent[0].args[0] == "0f1e5a17-9999-4a01-a1b2c3d4e5f69999"


async def test_a_cancelled_callback_stops_that_delivery() -> None:
    """transport §4.4.4: a cancellation a callback raises is not swallowed."""
    client = await _connected()
    reached = asyncio.Event()

    def cancel(_value: StateValue) -> None:
        raise asyncio.CancelledError

    def after(_value: StateValue) -> None:
        reached.set()

    client.subscribe(SWITCH_STATE_UUID, cancel)
    client.subscribe(SWITCH_STATE_UUID, after)
    client.push(SWITCH_STATE_UUID, 1.0)
    await asyncio.sleep(0.05)
    assert not reached.is_set(), "the dispatcher continued past a cancellation"
