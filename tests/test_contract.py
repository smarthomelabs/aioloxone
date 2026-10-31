"""Contract shape tests (WP-A.2): types, guards, immutability, JSON conversion."""

from __future__ import annotations

import ast
import dataclasses
import re
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from aioloxone.contract import (
    AuthRequired,
    Command,
    CommandResult,
    ConnectionChanged,
    ConnectionState,
    DaytimerEntry,
    DaytimerEvent,
    MiniserverSession,
    OutOfService,
    SessionStats,
    SlotsExhausted,
    Snapshot,
    StateValue,
    Structure,
    StructureChanged,
    TextStateEvent,
    TokenChanged,
    TokenData,
    Unsubscribe,
    VerifySpec,
    WeatherEntry,
    WeatherEvent,
    iter_expected_types,
    to_jsonable,
)

TS = datetime(2026, 10, 31, 12, 0, tzinfo=UTC)
UUID = "c0ffee00-0001-0002-030405060708090a"


class DummyStructure:
    """Structurally satisfies the ``Structure`` protocol placeholder."""

    @property
    def last_modified(self) -> str:
        return "2026-10-31T11:59:00Z"

    @property
    def controls(self) -> Mapping[str, object]:
        return {UUID: object()}

    def to_jsonable(self) -> Mapping[str, Any]:
        return {"last_modified": self.last_modified, "controls": {}}


class DummySession:
    """Structurally satisfies ``MiniserverSession`` without inheriting it."""

    def __init__(self) -> None:
        self._state = ConnectionState.CLOSED

    @property
    def state(self) -> ConnectionState:
        return self._state

    @property
    def structure(self) -> Structure:
        return DummyStructure()

    @property
    def stats(self) -> SessionStats:
        return SessionStats()

    async def connect(self) -> None:
        self._state = ConnectionState.CONNECTED

    async def close(self) -> None:
        self._state = ConnectionState.CLOSED

    def snapshot(self) -> Snapshot | None:
        return Snapshot(structure=self.structure, states={UUID: StateValue(value=1.0, ts=TS, confirmed=True)})

    def subscribe(self, uuid: str, cb: Callable[[StateValue], None]) -> Unsubscribe:
        return lambda: None

    def subscribe_events(self, cb: Callable[[Any], None]) -> Unsubscribe:
        return lambda: None

    def subscribe_connection(self, cb: Callable[[ConnectionChanged], None]) -> Unsubscribe:
        return lambda: None

    def subscribe_structure_changed(self, cb: Callable[[StructureChanged], None]) -> Unsubscribe:
        return lambda: None

    async def command(self, cmd: Command) -> CommandResult:
        return CommandResult(code=200, value="1")

    async def secured_command(self, cmd: Command, code: str) -> CommandResult:
        return CommandResult(code=200, value="1")

    async def secured_details(self, uuid: str) -> Mapping[str, Any]:
        return {}


def test_dummy_session_satisfies_protocol() -> None:
    """A consumer-side dummy passes the runtime isinstance check."""
    typed: MiniserverSession = DummySession()  # mypy structural check
    assert typed.state is ConnectionState.CLOSED
    assert isinstance(DummySession(), MiniserverSession)
    assert not isinstance(object(), MiniserverSession)
    assert isinstance(DummyStructure(), Structure)


def test_contract_and_errors_import_no_io() -> None:
    """No I/O imports in contract.py and errors.py (WP-A.2 rules).

    AST walk: the contract modules may not import asyncio, aiohttp, socket,
    ssl, time or logging — implementations arrive in A.3-A.7, not here.
    """
    forbidden = {"asyncio", "aiohttp", "socket", "ssl", "time", "logging", "homeassistant"}
    for name in ("contract.py", "errors.py"):
        tree = ast.parse(Path("src/aioloxone", name).read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                imported.add(node.module.split(".")[0])
        assert not imported & forbidden, f"{name} imports {imported & forbidden}"


def test_connection_state_values() -> None:
    """The enum matches the schema's enum exactly (docs/contract.md)."""
    assert [s.value for s in ConnectionState] == [
        "connecting",
        "connected",
        "reconnecting",
        "auth_required",
        "closed",
    ]


def test_state_value_rejects_naive_datetime() -> None:
    """A local-time bug cannot enter the contract (schema format: date-time)."""
    with pytest.raises(ValueError, match="aware UTC"):
        StateValue(value=1.0, ts=datetime(2026, 10, 31, 12, 0))
    value = StateValue(value=1.0, ts=TS)
    assert value.confirmed is False


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"state_uuid": "", "predicate": "== 1"}, "state_uuid"),
        ({"state_uuid": UUID, "predicate": ""}, "predicate"),
        ({"state_uuid": UUID, "predicate": "=="}, "predicate"),
        ({"state_uuid": UUID, "predicate": "~ 1"}, "predicate"),
        ({"state_uuid": UUID, "predicate": ">=1"}, "predicate"),
        ({"state_uuid": UUID, "predicate": "== 1", "timeout": 0}, "timeout"),
    ],
)
def test_verify_spec_rejects_bad_input(kwargs: dict[str, Any], match: str) -> None:
    """Only the documented 'OP LITERAL' mini-language survives construction."""
    with pytest.raises(ValueError, match=match):
        VerifySpec(**kwargs)


@pytest.mark.parametrize("predicate", ["== 1", "!= 0", "< 5.5", ">= -1", '> "auto"'])
def test_verify_spec_accepts_mini_language(predicate: str) -> None:
    spec = VerifySpec(state_uuid=UUID, predicate=predicate)
    assert spec.timeout == 10.0


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"uuid": "", "action": "on"}, "uuid"),
        ({"uuid": UUID, "action": ""}, "action"),
    ],
)
def test_command_rejects_empty_identity(kwargs: dict[str, Any], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        Command(**kwargs)


def test_contract_dataclasses_are_frozen_and_hashable() -> None:
    """Subscribers receive immutable objects; hashing keeps them shareable."""
    objects = [
        StateValue(value=1.0, ts=TS),
        VerifySpec(state_uuid=UUID, predicate="== 1"),
        Command(uuid=UUID, action="on"),
        CommandResult(code=200, value="1", verified=True),
        TokenData(token="t", valid_until=5, hash_alg="sha256"),
        ConnectionChanged(state=ConnectionState.CONNECTED),
        StructureChanged(last_modified="x"),
        AuthRequired(reason="token-invalid"),
        TokenChanged(token=TokenData(token="t", valid_until=5, hash_alg="sha256")),
        TextStateEvent(uuid=UUID, icon_uuid=UUID, text="a"),
        DaytimerEvent(
            uuid=UUID,
            default_value=0.0,
            entries=(DaytimerEntry(mode=1, from_minutes=0, to_minutes=60, need_activate=0, value=1.0),),
        ),
        WeatherEvent(uuid=UUID, last_update=TS, entries=()),
        SlotsExhausted(code=4008),
        OutOfService(),
        SessionStats(),
    ]
    for obj in objects:
        hash(obj)
    with pytest.raises(dataclasses.FrozenInstanceError):
        StateValue(value=1.0, ts=TS).value = 2.0  # type: ignore[misc]


def test_token_data_field_set_is_exact() -> None:
    """Tripwire: a ``password`` field on TokenData is a secret-leak regression.

    The persisted token carries the unsecurePass *flag*, never the password
    itself; adding any password-like field breaks this test on purpose.
    """
    import dataclasses

    names = {f.name for f in dataclasses.fields(TokenData)}
    assert names == {"token", "valid_until", "hash_alg", "unsecure_password"}
    assert not any("pass" in n and n != "unsecure_password" for n in names)


def test_token_data_is_secret_free_in_repr() -> None:
    """The token value never shows up in repr/str (AGENTS.md rule 2)."""
    token = TokenData(token="jwt placeholder value", valid_until=555_555, hash_alg="sha1", unsecure_password=True)
    text = repr(token) + str(token)
    assert "placeholder" not in text
    assert "'***'" in text
    assert "555555" in text


def test_token_data_mapping_roundtrip() -> None:
    token = TokenData(token="t", valid_until=5, hash_alg="sha256", unsecure_password=True)
    assert TokenData.from_mapping(token.to_mapping()) == token
    partial = token.to_mapping()
    del partial["hash_alg"]
    with pytest.raises(ValueError, match="hash_alg"):
        TokenData.from_mapping(partial)


def test_event_type_tags_cover_the_union() -> None:
    """Every contract event serialises with its documented type tag."""
    assert set(iter_expected_types()) == {
        "connection",
        "structure_changed",
        "auth_required",
        "token_changed",
        "text_state",
        "daytimer",
        "weather",
        "slots_exhausted",
        "out_of_service",
    }


def test_to_jsonable_events_carry_type_tag() -> None:
    out = to_jsonable(ConnectionChanged(state=ConnectionState.RECONNECTING, close_code=4001))
    assert out == {"type": "connection", "state": "reconnecting", "reason": None, "close_code": 4001}
    out = to_jsonable(OutOfService())
    assert out == {"type": "out_of_service"}


def test_to_jsonable_plain_shapes() -> None:
    assert to_jsonable(None) is None
    assert to_jsonable(obj=True) is True
    assert to_jsonable(3) == 3
    assert to_jsonable(1.5) == 1.5
    assert to_jsonable("x") == "x"
    assert to_jsonable(ConnectionState.CLOSED) == "closed"
    assert to_jsonable(TS) == "2026-10-31T12:00:00+00:00"
    assert to_jsonable((1, 2)) == [1, 2]
    assert sorted(to_jsonable({1, 2})) == [1, 2]
    assert to_jsonable({UUID: StateValue(value=1.0, ts=TS)}) == {
        UUID: {"value": 1.0, "ts": "2026-10-31T12:00:00+00:00", "confirmed": False}
    }


def test_to_jsonable_non_contract_object_raises() -> None:
    """A leaking object fails loudly instead of serialising to garbage."""
    with pytest.raises(TypeError, match="not part of the contract"):
        to_jsonable(object())
    with pytest.raises(TypeError, match="not part of the contract"):
        to_jsonable(b"bytes")
    with pytest.raises(TypeError, match="aware"):
        to_jsonable(datetime(2026, 10, 31))


def test_to_jsonable_nested_contract_objects() -> None:
    cmd = Command(uuid=UUID, action="on", verify=VerifySpec(state_uuid=UUID, predicate='== "auto"'))
    assert to_jsonable(cmd) == {
        "uuid": UUID,
        "action": "on",
        "verify": {"state_uuid": UUID, "predicate": '== "auto"', "timeout": 10.0},
    }
    event = TokenChanged(token=TokenData(token="t", valid_until=5, hash_alg="sha1"))
    assert to_jsonable(event) == {
        "type": "token_changed",
        "token": {"token": "t", "valid_until": 5, "hash_alg": "sha1", "unsecure_password": False},
    }


def test_snapshot_json_shape() -> None:
    snap = Snapshot(structure=DummyStructure(), states={UUID: StateValue(value="auto", ts=TS, confirmed=True)})
    out = to_jsonable(snap)
    assert out["states"][UUID]["value"] == "auto"
    assert set(out["structure"]) == {"last_modified", "controls"}


def test_daytimer_and_weather_shapes() -> None:
    dt = DaytimerEvent(
        uuid=UUID,
        default_value=1.0,
        entries=(DaytimerEntry(mode=2, from_minutes=420, to_minutes=480, need_activate=1, value=21.0),),
    )
    assert to_jsonable(dt) == {
        "type": "daytimer",
        "uuid": UUID,
        "default_value": 1.0,
        "entries": [{"mode": 2, "from_minutes": 420, "to_minutes": 480, "need_activate": 1, "value": 21.0}],
    }
    entry = WeatherEntry(
        timestamp_raw=536_870_912,
        weather_type=4,
        wind_direction=180,
        solar_radiation=100,
        relative_humidity=60,
        temperature=15.0,
        perceived_temperature=14.0,
        dew_point=9.0,
        precipitation=0.0,
        wind_speed=2.5,
        barometric_pressure=101_300.0,
    )
    wx = WeatherEvent(uuid=UUID, last_update=TS, entries=(entry,))
    out = to_jsonable(wx)
    assert out["type"] == "weather"
    assert out["last_update"] == "2026-10-31T12:00:00+00:00"
    # verification debt 4: the raw int32 stays raw, no epoch is asserted here
    assert out["entries"][0]["timestamp_raw"] == 536_870_912


def test_session_stats_defaults_are_zeroed() -> None:
    assert to_jsonable(SessionStats()) == {
        "messages_in": 0,
        "messages_out": 0,
        "bytes_in": 0,
        "bytes_out": 0,
        "reconnects": 0,
        "refresh_failures": 0,
        "seconds_since_keepalive": None,
    }


def test_package_exports_every_public_name() -> None:
    """Everything in contract/errors __all__ is importable from the package."""
    import aioloxone
    from aioloxone import contract, errors

    for module in (contract, errors):
        for name in module.__all__:
            assert hasattr(aioloxone, name), name
    assert set(aioloxone.__all__) >= set(contract.__all__) | set(errors.__all__)
    assert aioloxone.__version__ != ""


def test_no_secrets_pattern_in_module_source() -> None:
    """Guard: no plausible secret literal sneaks into the contract module."""
    import inspect

    from aioloxone import contract as contract_module

    source = inspect.getsource(contract_module)
    assert not re.search(r"eyJ[A-Za-z0-9_-]{10,}", source)  # no JWT-looking literal
