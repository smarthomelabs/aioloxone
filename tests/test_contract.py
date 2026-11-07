"""Contract shape tests (WP-A.2): types, guards, immutability, JSON conversion."""

from __future__ import annotations

import ast
import dataclasses
import inspect
import json
import re
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast, get_args, get_origin, get_type_hints

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from hypothesis.strategies import composite

import aioloxone
from aioloxone import contract as contract_module
from aioloxone import errors
from aioloxone import redaction as redaction_module
from aioloxone.contract import (
    CONTRACT_VERSION,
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
    StructureStore,
    Target,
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

    @property
    def token_rights(self) -> int | None:
        return None

    @property
    def https_status(self) -> int | None:
        return None

    @property
    def target(self) -> Target:
        return Target(host="miniserver.invalid", port=1900)

    async def connect(self) -> None:
        self._state = ConnectionState.CONNECTED

    async def start_updates(self) -> None:
        """The dummy has no push stream to arm."""

    async def close(self) -> None:
        self._state = ConnectionState.CLOSED

    def snapshot(self) -> Snapshot | None:
        return Snapshot(structure=self.structure, states={UUID: StateValue(value=1.0, ts=TS, confirmed=True)})

    def subscribe(self, uuid: str, cb: Callable[[StateValue], None | Awaitable[None]]) -> Unsubscribe:
        return lambda: None

    def subscribe_events(self, cb: Callable[[Any], None | Awaitable[None]]) -> Unsubscribe:
        return lambda: None

    def subscribe_connection(self, cb: Callable[[ConnectionChanged], None | Awaitable[None]]) -> Unsubscribe:
        return lambda: None

    def subscribe_structure_changed(self, cb: Callable[[StructureChanged], None | Awaitable[None]]) -> Unsubscribe:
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


def test_state_value_refuses_a_value_that_is_not_a_reading() -> None:
    """A boolean or a container is not a state value (contract §StateValue).

    The schema's union is ``number | string``; JSON would happily carry ``true``
    for an analogue sensor, and a consumer would then multiply a boolean.
    """
    for bad in (None, True, [1], {"v": 1}, object(), TS):
        with pytest.raises(TypeError, match="must be a float or a str"):
            StateValue(value=bad, ts=TS)  # type: ignore[arg-type]


def test_from_mapping_refuses_a_wrong_type_under_a_required_key() -> None:
    """A store that wrote the wrong JSON type fails loudly, not at first use."""
    base = {"token": "t", "valid_until": 5, "hash_alg": "sha1"}
    for key, bad in (("token", 1), ("valid_until", "5"), ("hash_alg", None)):
        with pytest.raises(TypeError, match=f"{key!r} must be a"):
            TokenData.from_mapping({**base, key: bad})
    for key, bad, word in (
        ("unsecure_password", "true", "unsecure_password must be a bool"),
        ("token_rights", "31", "token_rights must be an int or absent"),
        ("token_rights", True, "token_rights must be an int or absent"),
        ("client_uuid", 7, "client_uuid must be a str or absent"),
    ):
        with pytest.raises(TypeError, match=word):
            TokenData.from_mapping({**base, key: bad})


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
    itself; adding any password-like field breaks this test on purpose. The
    field set is the one the owner accepted in CG-G10-9 and CG-G10-10: the raw
    ``tokenRights`` bitmap kept undecoded, and the per-session client identity,
    both persisted and neither guessed at.
    """
    import dataclasses

    names = {f.name for f in dataclasses.fields(TokenData)}
    assert names == {"token", "valid_until", "hash_alg", "unsecure_password", "token_rights", "client_uuid"}
    assert not any("pass" in n and n != "unsecure_password" for n in names)


def test_token_data_optional_fields_round_trip_and_stay_absent() -> None:
    """CG-G10-9 and CG-G10-10: present values round-trip, absent ones stay absent.

    A token store written before the two fields existed must load unchanged and
    must never gain a guessed value, so an absent field is *absent* in the
    stored mapping as well as ``None`` on the object.
    """
    shipped = TokenData(token="t", valid_until=5, hash_alg="sha256")
    assert TokenData.from_mapping(shipped.to_mapping()) == shipped
    assert "token_rights" not in shipped.to_mapping()
    assert "client_uuid" not in shipped.to_mapping()

    widened = TokenData(
        token="t",
        valid_until=5,
        hash_alg="sha256",
        token_rights=0x11,
        client_uuid="11111111-2222-3333-4444555555555555",
    )
    assert TokenData.from_mapping(widened.to_mapping()) == widened
    assert widened.to_mapping()["token_rights"] == 0x11
    assert widened.to_mapping()["client_uuid"] == "11111111-2222-3333-4444555555555555"

    # A store written before the fields existed: it loads, and nothing is invented.
    old = {"token": "t", "valid_until": 5, "hash_alg": "sha256", "unsecure_password": False}
    loaded = TokenData.from_mapping(old)
    assert loaded.token_rights is None
    assert loaded.client_uuid is None
    assert loaded.to_mapping() == old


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
    assert to_jsonable({UUID: StateValue(value=1.0, ts=TS)}) == {
        UUID: {"value": 1.0, "ts": "2026-10-31T12:00:00+00:00", "confirmed": False}
    }


@pytest.mark.parametrize("payload", [{1, 2}, frozenset({"a"})])
def test_to_jsonable_rejects_sets(payload: object) -> None:
    """CG-2, accepted: a set is refused, not emitted as a list in arbitrary order.

    The old behaviour serialised ``set`` through ``list(obj)``, so two runs of
    the same program could write two different payloads — a payload a consumer
    cannot compare or replay is not a contract payload.
    """
    with pytest.raises(TypeError, match="not deterministic"):
        to_jsonable(payload)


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
    from aioloxone import contract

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


# -------------------------------------------------------------------------------------------
# Contract v1 corrections and the CG rulings (WP-R.3 lane `contract`).
#
# The section above is the A.2 shape suite. Everything below pins what changed
# between A.2 and contract v1: the CG-G10 items the owner accepted on 2026-11-04
# (the two TokenData fields, the resolved target, the two-phase bootstrap
# member), the CG rulings of 2026-11-01 (async callbacks, the set rejection, the
# redaction keyword), and the mirror relationship to schema/contract-v1.json.
# -------------------------------------------------------------------------------------------

SCHEMA = Path("schema/contract-v1.json")


def schema_event_tags() -> list[str]:
    """The ``type`` consts of ``$defs/Events``, in schema order.

    Returns:
        The schema's event tags, read from the file rather than restated here.
    """
    doc = json.loads(SCHEMA.read_text(encoding="utf-8"))
    tags: list[str] = []
    for arm in doc["$defs"]["Events"]["oneOf"]:
        ref = arm["$ref"].split("/")[-1]
        tags.append(doc["$defs"][ref]["properties"]["type"]["const"])
    return tags


def test_iter_expected_types_is_the_schema_event_enum() -> None:
    """The corpus loader's expected-type list is the schema enum, in order.

    REVIEW-A.2 finding 2: the loader's list and the schema drift silently, so a
    corpus entry the schema accepts could be refused by the loader. The schema
    file is the source; this test reads it, so a rename cannot pass by moving to
    both places at once.
    """
    assert list(iter_expected_types()) == schema_event_tags()


def test_session_event_union_covers_the_schema_events() -> None:
    """``SessionEvent`` is exactly the union the schema's ``Events`` describes."""
    from aioloxone import contract as contract_module

    declared = {
        ConnectionChanged,
        StructureChanged,
        AuthRequired,
        TokenChanged,
        TextStateEvent,
        DaytimerEvent,
        WeatherEvent,
        SlotsExhausted,
        OutOfService,
    }
    in_union = set(get_args(contract_module.SessionEvent.__value__))
    assert in_union == declared


def test_contract_version_matches_the_schema_mirror() -> None:
    """CONTRACT_VERSION mirrors `schema/contract-v1.json` (§Versioning)."""
    assert CONTRACT_VERSION == 1
    assert "contract-v1" in json.loads(SCHEMA.read_text(encoding="utf-8"))["$id"]


def test_connection_state_matches_the_schema_enum() -> None:
    """The lifecycle vocabulary is the schema's enum, item for item."""
    doc = json.loads(SCHEMA.read_text(encoding="utf-8"))
    states = doc["$defs"]["ConnectionChanged"]["properties"]["state"]["enum"]
    assert [state.value for state in ConnectionState] == states


def test_package_exports_the_contract_v1_names() -> None:
    """``Target`` and ``StructureStore`` reach consumers through the package.

    Both are contract v1 names (CG-G10-13, CG-G10-3): a consumer that only
    imports ``aioloxone`` must be able to name them, and the package ``__all__``
    is what the integration imports.
    """
    import aioloxone

    assert aioloxone.Target is Target
    assert aioloxone.StructureStore is StructureStore
    assert {"Target", "StructureStore"} <= set(aioloxone.__all__)


def test_target_carries_the_resolved_target_and_nothing_secret() -> None:
    """CG-G10-13: the four members a hostname builder needs, no credential."""
    target = Target(host="cloud.example.invalid", port=1900, serial=123456, cloud_domain="abc.loxcloud")
    assert (target.host, target.port, target.serial, target.cloud_domain) == (
        "cloud.example.invalid",
        1900,
        123456,
        "abc.loxcloud",
    )
    assert isinstance(hash(target), int)
    for secret in ("token", "password", "pass"):
        assert secret not in repr(target)


def test_target_is_never_serialised_unredacted() -> None:
    """docs/contract.md §Target: "never safe to log or serialise unredacted"."""
    target = Target(host="cloud.example.invalid", port=1900, serial=123456, cloud_domain="abc.loxcloud")
    with pytest.raises(TypeError, match="never safe to serialise it unredacted"):
        to_jsonable(target)


def test_session_protocol_carries_the_accepted_members() -> None:
    """CG-G10-1/9/10/13: ``start_updates`` and the three new read-outs are contract."""
    for name in ("start_updates", "token_rights", "https_status", "target"):
        assert hasattr(MiniserverSession, name), name
    members = cast("set[str]", getattr(MiniserverSession, "__protocol_attrs__", set()))
    assert members <= {
        "state",
        "structure",
        "stats",
        "token_rights",
        "https_status",
        "target",
        "connect",
        "start_updates",
        "close",
        "snapshot",
        "subscribe",
        "subscribe_events",
        "subscribe_connection",
        "subscribe_structure_changed",
        "command",
        "secured_command",
        "secured_details",
    }


@pytest.mark.parametrize(
    "method",
    ["subscribe", "subscribe_events", "subscribe_connection", "subscribe_structure_changed"],
)
def test_callbacks_may_return_an_awaitable(method: str) -> None:
    """CG-1, accepted: all four callback annotations accept a coroutine function.

    The annotation is the whole ruling for this layer — awaiting is the
    transport's job. A consumer passing ``async def`` must type-check, and a
    strict mypy user passing a callback that returns something other than
    ``None`` or an awaitable must still be refused, so the widened return type is
    that union and not ``object``.
    """
    hints = get_type_hints(getattr(MiniserverSession, method))
    arguments, result = get_args(hints["cb"])
    assert get_origin(hints["cb"]) is Callable
    assert get_args(result) == (type(None), Awaitable[None])
    assert len(arguments) == 1


def test_per_uuid_callback_still_takes_one_state_value() -> None:
    """CG-1 widened the return type only: the delivered payload type is unchanged."""
    arguments = get_args(get_type_hints(MiniserverSession.subscribe)["cb"])[0]
    assert arguments == [StateValue]


def test_structure_store_seam_shape() -> None:
    """CG-G10-3: the one cache seam, bytes plus marker, ``None`` when nothing is stored."""
    hints = get_type_hints(StructureStore.load)
    assert hints["return"] == tuple[bytes, str] | None
    assert inspect.iscoroutinefunction(StructureStore.load)
    assert inspect.iscoroutinefunction(StructureStore.save)


def test_snapshot_structure_uses_the_lean_view_only() -> None:
    """SR-1.8 / CG-G10-6: a lean view carrying a raw block is refused, not copied."""

    class LeakyStructure:
        @property
        def last_modified(self) -> str:
            return "2026-11-07T00:00:00Z"

        @property
        def controls(self) -> Mapping[str, object]:
            return {}

        def to_jsonable(self) -> Mapping[str, Any]:
            return {"last_modified": self.last_modified, "controls": {}, "raw": {"whole": "document"}}

    snap = Snapshot(structure=LeakyStructure(), states={})
    with pytest.raises(TypeError, match="whole-document payload"):
        to_jsonable(snap)

    redacted = to_jsonable(snap, redact=True)
    assert "raw" not in redacted["structure"]
    assert redacted["structure"]["last_modified"] == "2026-11-07T00:00:00Z"


def test_int_payload_keys_are_spelled_as_json_keys() -> None:
    """``Structure.operating_modes`` is a mapping of int to text; JSON has no int key."""
    assert to_jsonable({0: "Home", 1: "Away"}) == {"0": "Home", "1": "Away"}
    with pytest.raises(TypeError, match="payload key"):
        to_jsonable({1.5: "no"})


# -------------------------------------------------------------------------------------------
# Property tests (WP-R §5.4): every encoder/decoder pair, and the error surface.
# -------------------------------------------------------------------------------------------


@composite
def token_data(draw: st.DrawFn) -> TokenData:
    """Build an arbitrary token, with the two optional members sometimes absent."""
    rights = draw(st.one_of(st.none(), st.integers(min_value=0, max_value=2**31 - 1)))
    client = draw(
        st.one_of(
            st.none(),
            st.from_regex(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{16}", fullmatch=True),
        )
    )
    return TokenData(
        token=draw(st.text(alphabet="abcdefghij0123456789", min_size=12, max_size=60)),
        valid_until=draw(st.integers(min_value=-(2**40), max_value=2**40)),
        hash_alg=draw(st.sampled_from(["sha1", "sha256", "md5"])),
        unsecure_password=draw(st.booleans()),
        token_rights=rights,
        client_uuid=client,
    )


@given(token=token_data())
@example(TokenData(token="t", valid_until=0, hash_alg="sha1"))
def test_token_mapping_round_trips(token: TokenData) -> None:
    """``to_mapping`` and ``from_mapping`` are inverses — the persistence seam."""
    assert TokenData.from_mapping(token.to_mapping()) == token
    stored = json.dumps(token.to_mapping())
    assert TokenData.from_mapping(json.loads(stored)) == token
    # The value is masked, not merely hidden behind a short-string accident.
    assert "token='***'" in repr(token)
    assert f"token={token.token!r}" not in repr(token)


@given(token=token_data())
def test_token_mapping_carries_a_present_member_and_omits_an_absent_one(token: TokenData) -> None:
    """The stored shape says nothing about a member the token does not carry."""
    stored = token.to_mapping()
    assert ("token_rights" in stored) is (token.token_rights is not None)
    assert ("client_uuid" in stored) is (token.client_uuid is not None)


@given(
    value=st.one_of(st.floats(allow_nan=False, allow_infinity=False), st.text(max_size=40)),
    ts=st.datetimes(timezones=st.just(UTC)),
    confirmed=st.booleans(),
)
def test_state_value_survives_serialisation(value: float | str, ts: datetime, *, confirmed: bool) -> None:
    """Every valid state value serialises to schema-shaped data, and a naive ts is refused."""
    payload = to_jsonable(StateValue(value=value, ts=ts, confirmed=confirmed))
    assert payload["confirmed"] is confirmed
    assert datetime.fromisoformat(payload["ts"]) == ts.astimezone(UTC)
    json.dumps(payload)
    with pytest.raises(ValueError, match="aware UTC"):
        StateValue(value=value, ts=ts.replace(tzinfo=None))


@st.composite
def payloads(draw: st.DrawFn) -> object:
    """Arbitrary Python data, including the types the contract refuses."""
    return draw(
        st.one_of(
            st.none(),
            st.booleans(),
            st.integers(),
            st.floats(allow_nan=False, allow_infinity=False),
            st.binary(max_size=32),
            st.text(max_size=32),
            st.sets(st.integers(), max_size=4),
            st.frozensets(st.text(max_size=4), max_size=4),
            st.builds(object),
            st.datetimes(),
            st.dictionaries(st.text(max_size=8), st.integers(), max_size=4),
            st.lists(st.one_of(st.integers(), st.text(max_size=8)), max_size=4),
        )
    )


@given(node=payloads())
def test_only_typeerror_escapes_the_serialiser(node: object) -> None:
    """Arbitrary data either converts or raises ``TypeError`` — nothing else.

    WP-R §5.4's "arbitrary bytes raise only the protocol error type", applied to
    this layer's entry point: a payload that cannot be published fails with the
    one error the contract documents (§Serialisation: "anything outside the
    contract raises ``TypeError``"), and never with a ``KeyError``, an
    ``AttributeError`` or a crash mid-walk.
    """
    try:
        out = to_jsonable(node)
    except TypeError:
        return
    json.dumps(out)


@given(ts=st.datetimes(timezones=st.one_of(st.just(UTC), st.timezones())))
def test_aware_datetimes_are_published_in_utc(ts: datetime) -> None:
    """§Serialisation: aware datetimes become ISO 8601 UTC strings."""
    payload = to_jsonable(ts)
    assert payload.endswith("+00:00")
    assert datetime.fromisoformat(payload) == ts.astimezone(UTC)


# ---------------------------------------------------------------------------------------
# Interface conformance (WP-R §3): the committed snapshot is the binding shape
# ---------------------------------------------------------------------------------------

INTERFACE_DIR = Path("docs/provenance/interface/aioloxone")


def _snapshot_tree(name: str) -> ast.Module:
    """Parse one committed interface snapshot.

    Args:
        name: The file under ``docs/provenance/interface/aioloxone``.

    Returns:
        The parsed module.
    """
    return ast.parse((INTERFACE_DIR / name).read_text(encoding="utf-8"))


def _is_class_var(node: ast.AnnAssign) -> bool:
    """Return whether an annotated snapshot member is a ``ClassVar``."""
    return "ClassVar" in ast.unparse(node.annotation)


def _snapshot_classes(tree: ast.Module) -> dict[str, tuple[list[str], list[str]]]:
    """Read each snapshot class as its attributes and its method signatures.

    Args:
        tree: The parsed snapshot.

    Returns:
        A mapping of class name to ``(attribute names in order, "method(param,
        ...)" for each plain method in order)``. A ``@property`` counts as an
        attribute, because that is what a consumer sees on the live class.
    """
    out: dict[str, tuple[list[str], list[str]]] = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        attrs: list[str] = []
        methods: list[str] = []
        for stmt in node.body:
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and not _is_class_var(stmt):
                attrs.append(stmt.target.id)
            elif isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef):
                decorators = {ast.unparse(d).lstrip("@") for d in stmt.decorator_list}
                if decorators & {"property", "cached_property"}:
                    attrs.append(stmt.name)
                else:
                    args = [a.arg for a in stmt.args.args if a.arg not in ("self", "cls")]
                    methods.append(f"{stmt.name}({', '.join(args)})")
        out[node.name] = (attrs, methods)
    return out


def _snapshot_functions(tree: ast.Module) -> dict[str, list[str]]:
    """Read each snapshot function's parameter names.

    Args:
        tree: The parsed snapshot.

    Returns:
        A mapping of function name to parameter names in snapshot order.
    """
    return {
        node.name: [a.arg for a in node.args.args if a.arg != "self"]
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    }


def _live_params(fn: object) -> list[str] | None:
    """Return the parameter names of a live callable, without ``self``.

    Args:
        fn: The callable to inspect.

    Returns:
        Its parameter names in order, or None when the object has no inspectable
        Python signature (an inherited C method on an enum, for instance).
    """
    try:
        signature = inspect.signature(cast("Callable[..., Any]", fn))
    except (TypeError, ValueError):
        return None
    return [
        name
        for name, param in signature.parameters.items()
        if name not in ("self", "cls") and param.kind is not param.VAR_KEYWORD
    ]


def _extra_parameters(fn: object, taken: int) -> list[str]:
    """Describe the parameters a live callable has beyond the snapshot's.

    Args:
        fn: The live callable.
        taken: How many leading snapshot parameters are already matched.

    Returns:
        A description of each extra parameter, empty when there is none. A
        keyword-only parameter with a default is the one additive shape §5 of
        the interface note allows, so it is reported as ``name=keyword-only``.
    """
    signature = inspect.signature(cast("Callable[..., Any]", fn))
    out: list[str] = []
    for name, param in list(signature.parameters.items())[taken:]:
        if param.kind is param.KEYWORD_ONLY and param.default is not param.empty:
            out.append(f"{name}=keyword-only")
        else:
            out.append(f"{name}=not-allowed")
    return out


def _live_methods(live: type) -> set[str]:
    """Return the methods of a class rendered like the snapshot renders them.

    Args:
        live: The class to read.

    Returns:
        One ``name(param, ...)`` string per Python-defined method.
    """
    out: set[str] = set()
    for attr in vars(live):
        if attr.startswith("_") and attr != "__post_init__":
            continue
        member = inspect.getattr_static(live, attr)
        if isinstance(member, classmethod | staticmethod):
            member = member.__func__
        if not callable(member) or not getattr(member, "__module__", "").startswith("aioloxone"):
            continue
        params = _live_params(member)
        if params is not None:
            out.add(f"{attr}({', '.join(params)})")
    return out


#: The names R.3 adds to ``aioloxone.__all__`` beyond the committed snapshot, each
#: with the ruling that authorises it. §5 allows an additive change and asks for
#: the delta to be named, so the delta is pinned rather than left open.
#:
#: * ``Target`` — CG-G10-13: "``Target`` is exported and ``__all__`` is regenerated".
#: * ``StructureStore`` — SR-1.8: the store is part of the session surface a
#:   consumer receives, so it has to be reachable from the package root.
#: * ``PERSONAL_FIELDS``, ``REDACTION_MARKER``, ``SECRET_FIELDS``,
#:   ``redacted_payload`` — CG-3: one set, one helper, and the integration may
#:   not redefine them, so they are exported from the package root too.
AUTHORED___ALL___DELTA: frozenset[str] = frozenset(
    {"Target", "StructureStore", "PERSONAL_FIELDS", "REDACTION_MARKER", "SECRET_FIELDS", "redacted_payload"}
)


def test_the_contract_module_matches_the_committed_interface_snapshot() -> None:
    """Every public name, field and signature in the snapshot exists here, in order.

    This is the lane's own conformance test required by ``RUN-R.3.md`` §3: the
    committed snapshot under ``docs/provenance/interface`` is the binding shape
    and the pruned ``src/`` must fail it. Additive changes are allowed by §5 — a
    keyword-only parameter with a default (CG-3's ``redact``) — so the snapshot's
    parameters must be a prefix of the live ones; nothing may be dropped, renamed
    or reordered.
    """
    tree = _snapshot_tree("contract.pyi")
    classes = _snapshot_classes(tree)
    functions = _snapshot_functions(tree)
    assert classes, "the snapshot must describe the classes, not only __all__"
    assert functions, "the snapshot must describe the module functions too"

    for name, (snap_attrs, snap_methods) in classes.items():
        live = getattr(contract_module, name, None)
        assert live is not None, f"{name} is in the snapshot and not in the module"
        if dataclasses.is_dataclass(live):
            assert [f.name for f in dataclasses.fields(live)] == snap_attrs, f"{name} fields drifted"
        else:
            for attr in snap_attrs:
                assert hasattr(live, attr), f"{name}.{attr} is in the snapshot and not in the module"
        live_methods = _live_methods(live)
        for method in snap_methods:
            assert method in live_methods, f"{name}.{method} is in the snapshot and not in the module"

    for name, snap_params in functions.items():
        live = getattr(contract_module, name, None)
        assert live is not None, f"{name} is in the snapshot and not in the module"
        live_params = _live_params(live)
        assert live_params is not None
        assert live_params[: len(snap_params)] == snap_params, f"{name} parameters drifted"
        extra = _extra_parameters(live, len(snap_params))
        bad = [item for item in extra if item.endswith("=not-allowed")]
        assert not bad, f"{name} grew a non-additive parameter: {bad}"


def test_the_package_exports_the_snapshot_list_plus_the_ruled_delta() -> None:
    """``aioloxone.__all__`` holds the snapshot's list, and grows only as ruled."""
    tree = _snapshot_tree("__init__.pyi")
    snap_all: list[str] = []
    for node in tree.body:
        if not isinstance(node, ast.Assign) or not any(getattr(t, "id", "") == "__all__" for t in node.targets):
            continue
        value = node.value
        assert isinstance(value, ast.List), "the snapshot writes __all__ as a list literal"
        snap_all = [ast.literal_eval(element) for element in value.elts]
    assert snap_all, "the snapshot must carry __init__.__all__"
    live = set(aioloxone.__all__)
    dropped = set(snap_all) - live
    assert not dropped, f"dropped exports: {sorted(dropped)}"
    assert live - set(snap_all) == AUTHORED___ALL___DELTA


def test_the_redaction_names_the_contract_needs_are_exported() -> None:
    """CG-3's single set and its two entry points are public, not buried.

    The package's snapshot list predates R.3, so this pins the addition the
    ruling asks for: ``PERSONAL_FIELDS``, ``redacted_payload`` and
    ``to_jsonable`` reachable from ``aioloxone`` itself, in one place.
    """
    assert "PERSONAL_FIELDS" in aioloxone.__all__
    assert "redacted_payload" in aioloxone.__all__
    assert "to_jsonable" in aioloxone.__all__
    assert aioloxone.PERSONAL_FIELDS is redaction_module.PERSONAL_FIELDS
    assert aioloxone.redacted_payload is redaction_module.redacted_payload
