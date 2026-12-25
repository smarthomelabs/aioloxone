"""Contract shape tests (WP-A.2): types, guards, immutability, JSON conversion."""

from __future__ import annotations

import ast
import dataclasses
import inspect
import json
import re
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime, timedelta, timezone
from functools import cache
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
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure import Structure, parse_structure

TS = datetime(2026, 10, 31, 12, 0, tzinfo=UTC)
UUID = "c0ffee00-0001-0002-030405060708090a"


#: The synthetic house (invented ids and names only), the parsed view the
#: contract hands out: since WP-P.8 there is one ``Structure`` type, the
#: structure layer's model, so a test stands in with a real one.
HOUSE_DOCUMENT = Path(__file__).resolve().parent / "fixtures" / "structure" / "synthetic-house.json"


@cache
def parsed_house() -> Structure:
    """Return the parsed synthetic house, parsed once for the module."""
    document = json.loads(HOUSE_DOCUMENT.read_text(encoding="utf-8"))
    return parse_structure(document)


class DummySession:
    """Structurally satisfies ``MiniserverSession`` without inheriting it."""

    def __init__(self) -> None:
        self._state = ConnectionState.CLOSED

    @property
    def state(self) -> ConnectionState:
        return self._state

    @property
    def structure(self) -> Structure:
        return parsed_house()

    @property
    def stats(self) -> SessionStats:
        return SessionStats()

    #: The dummy holds no token and never probed: these reads answer the
    #: contract's "nothing yet" values as plain data, not as behaviour.
    token_rights: int | None = None
    https_status: int | None = None
    target: Target = Target(host="miniserver.invalid", port=1900)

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

    async def fetch_file(self, path: str) -> tuple[bytes, str]:
        return b"", ""

    async def sys_info(self) -> str:
        return ""


def test_dummy_session_satisfies_protocol() -> None:
    """A consumer-side dummy passes the runtime isinstance check."""
    typed: MiniserverSession = DummySession()  # mypy structural check
    assert typed.state is ConnectionState.CLOSED
    assert isinstance(DummySession(), MiniserverSession)
    assert not isinstance(object(), MiniserverSession)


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
    ],
)
def test_command_rejects_empty_identity(kwargs: dict[str, Any], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        Command(**kwargs)


def test_an_empty_action_is_a_sendable_segment() -> None:
    """A cleared TextInput sends the empty action segment; ``Command`` accepts it.

    README §Command construction: ``""`` is itself a sendable segment — the
    empty text value is carried by the empty segment, not refused as "no
    command" [I — **LC-A.9-9**]. The JSON Schema mirror agrees: its ``action``
    carries no ``minLength`` any more (finding P.11b-4).
    """
    assert Command(uuid=UUID, action="").action == ""


@pytest.mark.parametrize("not_text", [None, False, True, 0, 1.5, b"on"])
def test_command_refuses_an_action_that_is_not_text(not_text: object) -> None:
    """Only a string segment may travel; a bare type error later is not a refusal.

    Finding P.11b-4: nothing checked the action's type, so ``None``, ``False``
    and ``0`` got past the constructor and failed inside the command builder
    with a ``TypeError``. An empty *string* stays legal — only the shape is
    refused.
    """
    with pytest.raises(LoxoneArgumentError) as caught:
        Command(uuid=UUID, action=cast("str", not_text))
    assert caught.value.reason == "argument_out_of_range"
    assert isinstance(caught.value, ValueError), "a caller guarding on ValueError keeps working"


#: A synthetic secret planted inside rejected action data; it must never reach exception text.
PLANTED_MARKER = "synthetic-planted-token-7f3a"


@pytest.mark.parametrize(
    ("rejected", "type_name"),
    [
        ({"token": PLANTED_MARKER}, "dict"),
        (PLANTED_MARKER.encode(), "bytes"),
        ([PLANTED_MARKER], "list"),
    ],
)
def test_the_action_refusal_never_echoes_the_rejected_value(rejected: object, type_name: str) -> None:
    """The refusal names the input *type* only, never its contents (review P.11b item 1).

    ``Command`` is built for secured writes too, so an action that is not text
    may be a caller's mistake carrying a code or a token; ``repr`` of it in the
    message would copy that into every log line the exception reaches.
    """
    with pytest.raises(LoxoneArgumentError) as caught:
        Command(uuid=UUID, action=cast("str", rejected))
    surfaces = [str(caught.value), repr(caught.value), *map(str, caught.value.args)]
    assert all(PLANTED_MARKER not in text for text in surfaces)
    assert caught.value.args[0] == f"Command.action must be text, got {type_name}"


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


def test_token_data_store_key_set_is_pinned() -> None:
    """The store's key set IS the format: a new dataclass field must show up here.

    ``to_mapping`` renders the dataclass's own fields, so without this pin a
    field added to ``TokenData`` would silently change the persisted format.
    """
    shipped = TokenData(token="t", valid_until=5, hash_alg="sha256")
    assert set(shipped.to_mapping()) == {"token", "valid_until", "hash_alg", "unsecure_password"}
    widened = TokenData(token="t", valid_until=5, hash_alg="sha256", token_rights=0x11, client_uuid="u")
    assert set(widened.to_mapping()) == {
        "token",
        "valid_until",
        "hash_alg",
        "unsecure_password",
        "token_rights",
        "client_uuid",
    }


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
    """A snapshot carries the applied structure through its lean view (SR-1.8)."""
    house = parsed_house()
    snap = Snapshot(structure=house, states={UUID: StateValue(value="auto", ts=TS, confirmed=True)})
    out = to_jsonable(snap)
    assert out["states"][UUID]["value"] == "auto"
    assert out["structure"]["last_modified"] == house.last_modified
    assert "raw" not in out["structure"]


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
    target = Target(host="cloud.example.invalid", port=1900, serial="001122334455", cloud_domain="abc.loxcloud")
    assert (target.host, target.port, target.serial, target.cloud_domain) == (
        "cloud.example.invalid",
        1900,
        "001122334455",
        "abc.loxcloud",
    )
    assert isinstance(hash(target), int)
    for secret in ("token", "password", "pass"):
        assert secret not in repr(target)


def test_the_target_repr_never_prints_the_serial() -> None:
    """The serial is personal data (SR-7.5, transport §9.2) and the record is held,
    logged through ``%r`` and shown in pytest assertion diffs: the repr keeps the
    value out, the way :class:`ApiKeyInfo` already does (review F4)."""
    target = Target(host="cloud.example.invalid", port=1900, serial="001122334455", cloud_domain="abc.loxcloud")
    assert "001122334455" not in repr(target)
    assert "serial" not in repr(target)


def test_target_is_never_serialised_unredacted() -> None:
    """docs/contract.md §Target: "never safe to log or serialise unredacted"."""
    target = Target(host="cloud.example.invalid", port=1900, serial="001122334455", cloud_domain="abc.loxcloud")
    with pytest.raises(TypeError, match="never safe to serialise it unredacted"):
        to_jsonable(target)


def test_session_protocol_carries_the_accepted_members() -> None:
    """CG-G10-1/9/10/13: ``start_updates`` and the three new read-outs are contract.

    CG-F12-3/CG-G10-11 (WP-L.1): the two §5.7 device reads, ``fetch_file`` and
    ``sys_info``, are accepted contract members too (docs/contract.md, operations table).
    """
    for name in ("start_updates", "token_rights", "https_status", "target", "fetch_file", "sys_info"):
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
        "fetch_file",
        "sys_info",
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

    snap = Snapshot(structure=cast("Structure", LeakyStructure()), states={})
    with pytest.raises(TypeError, match="whole-document payload"):
        to_jsonable(snap)

    # Fail-closed (fix round P.5d): a lean view the library does not own has
    # no redacted payload at all, so its raw block cannot travel either.
    with pytest.raises(TypeError, match="no registered redaction owner") as refused:
        to_jsonable(snap, redact=True)
    assert "document" not in str(refused.value)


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


_AWARE_UTC_OVERFLOW_EDGES = (
    # Shifting either of these to UTC lands outside the datetime range:
    # the first below ``datetime.min``, the second above ``datetime.max``.
    datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=1))),
    datetime(9999, 12, 31, 23, 59, 59, 999999, tzinfo=timezone(timedelta(hours=-1))),
)


@given(ts=st.one_of(st.datetimes(timezones=st.timezones()), st.sampled_from(_AWARE_UTC_OVERFLOW_EDGES)))
def test_aware_datetimes_are_published_in_utc(ts: datetime) -> None:
    """§Serialisation: aware datetimes become ISO 8601 UTC strings.

    An aware datetime hugging the range ends whose UTC conversion would
    leave it keeps its own offset instead — the schema's ``date-time``
    accepts one — so every aware datetime publishes a string, never an
    overflow.
    """
    payload = to_jsonable(ts)
    json.dumps(payload)
    try:
        expected = ts.astimezone(UTC)
    except OverflowError:
        # The published string keeps ts's own wall clock and offset, so it
        # round-trips to the same instant.  (Wall clock and offset are
        # compared apart on purpose: ``==`` between datetimes of different
        # tzinfo kinds is unreliable at a DST-ambiguous wall clock.)
        assert payload == ts.isoformat()
        again = datetime.fromisoformat(payload)
        assert again.utcoffset() == ts.utcoffset()
        assert again.replace(tzinfo=None) == ts.replace(tzinfo=None)
    else:
        assert payload.endswith("+00:00")
        assert datetime.fromisoformat(payload) == expected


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


def _normalise(text: str) -> str:
    """Return the canonical spelling of one annotation, snapshot or live alike.

    Args:
        text: The annotation as written in the snapshot or in the live source.

    Returns:
        The re-unparsed expression, so spacing and bracket style cannot make a
        difference that is not one.
    """
    return ast.unparse(ast.parse(text, mode="eval").body)


def _live_annotations(fn: object) -> dict[str, str]:
    """Return a callable's annotations, normalised, ``return`` included.

    Args:
        fn: The callable to read.

    Returns:
        Its ``__annotations__`` with every string value re-unparsed. The live
        modules use ``from __future__ import annotations``, so the values are
        the source text and the comparison is text to text.
    """
    raw = cast("dict[str, object]", getattr(fn, "__annotations__", {}))
    return {name: _normalise(value) for name, value in raw.items() if isinstance(value, str)}


#: Public annotations that differ from the committed interface snapshot, each
#: with the ruling that authorised the difference. The snapshot has not been
#: regenerated since CG-1 was accepted on 2026-11-01, so the ruled shape and the
#: snapshot disagree; a lane never regenerates the snapshot (CG-G10-12), so the
#: disagreement is pinned here by name. A new difference fails the test below,
#: and one of these that has gone away fails it too — that is the owner's signal
#: that the snapshot has caught up and the entry can go. The third pending item,
#: CG-3's ``redact=`` keyword, is an added parameter rather than a changed
#: annotation, so :func:`_extra_parameters` is what pins it.
AUTHORED_ANNOTATION_DELTA: dict[str, str] = {
    "contract.MiniserverSession.subscribe(cb)": "CG-1: the per-uuid callback may return an awaitable",
    "contract.MiniserverSession.subscribe_events(cb)": "CG-1: the event callback may return an awaitable",
    "contract.MiniserverSession.subscribe_connection(cb)": "CG-1: the lifecycle callback may return an awaitable",
    "contract.MiniserverSession.subscribe_structure_changed(cb)": (
        "CG-1: the structure-reload callback may return an awaitable"
    ),
}

#: The snapshot rows WP-P.8 **retires**, with the ruling behind each one. P.8
#: (finding M16, core plan row P.8) gives the contract **one** structure type —
#: the structure layer's model — so ``contract.Structure``, the two-member
#: ``Structure`` protocol, is gone and ``aioloxone.Structure`` *is*
#: ``aioloxone.structure.Structure``. A lane never regenerates the snapshot
#: (``docs/provenance/interface/`` is an owner path), so the row is retired
#: here by name and carried to the owner as the proposed patch
#: ``54-p8-one-structure-type.patch``; the test below fails the day the
#: snapshot catches up, which is the owner's signal that this set can go.
AUTHORED_RETIRED_ROWS: frozenset[str] = frozenset({"Structure"})

Drift = dict[str, tuple[str, str | None]]


def _record(drift: Drift, path: str, key: str, node: ast.expr, annotations: dict[str, str]) -> None:
    """Add one annotation difference to ``drift``.

    Args:
        drift: The differences found so far, keyed by snapshot path.
        path: The snapshot path, addressed as ``contract.member``,
            ``contract.Class.member``, ``contract.Class.method(param)`` or
            ``contract.Class.method -> return``.
        key: The name to look up in ``annotations``.
        node: The snapshot's annotation expression.
        annotations: The live annotations, normalised.
    """
    expected = ast.unparse(node)
    live = annotations.get(key)
    if _normalise(expected) != live:
        drift[path] = (expected, live)


def _callable_drift(path: str, node: ast.FunctionDef | ast.AsyncFunctionDef, live: object | None) -> Drift:
    """Return the annotation differences of one callable.

    Args:
        path: The snapshot path of the callable.
        node: Its snapshot definition.
        live: The live callable, or ``None`` when the module has no such name.

    Returns:
        One entry per parameter annotation and the return annotation that
        differs.
    """
    if live is None:
        return {path: ("the snapshot declares it", None)}
    annotations = _live_annotations(live)
    drift: Drift = {}
    for arg in [*node.args.args, *node.args.kwonlyargs]:
        if arg.arg not in ("self", "cls") and arg.annotation is not None:
            _record(drift, f"{path}({arg.arg})", arg.arg, arg.annotation, annotations)
    if node.returns is not None:
        _record(drift, f"{path} -> return", "return", node.returns, annotations)
    return drift


def _class_drift(node: ast.ClassDef) -> Drift:
    """Return the annotation differences of one snapshot class and its methods.

    Args:
        node: The snapshot's class definition.

    Returns:
        One entry per attribute, parameter and return annotation that differs.
    """
    if node.name in AUTHORED_RETIRED_ROWS:
        return {}
    live_class = getattr(contract_module, node.name, None)
    if live_class is None:
        return {f"contract.{node.name}": ("the snapshot declares it", None)}
    annotations = _live_annotations(live_class)
    drift: Drift = {}
    for stmt in node.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            _record(drift, f"contract.{node.name}.{stmt.target.id}", stmt.target.id, stmt.annotation, annotations)
        elif isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef):
            live_member = _live_member(live_class, stmt.name)
            drift.update(_callable_drift(f"contract.{node.name}.{stmt.name}", stmt, live_member))
    return drift


def _annotation_drift(tree: ast.Module) -> Drift:
    """Compare every annotation the snapshot spells out against the live module.

    Args:
        tree: The parsed snapshot.

    Returns:
        A mapping of snapshot path to ``(snapshot text, live annotation or
        None)`` for every difference — module constants, class attributes and
        ``ClassVar`` members, dataclass fields, parameters and return types.
    """
    module_annotations = _live_annotations(contract_module)
    drift: Drift = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            _record(drift, f"contract.{node.target.id}", node.target.id, node.annotation, module_annotations)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            drift.update(_callable_drift(f"contract.{node.name}", node, getattr(contract_module, node.name, None)))
        elif isinstance(node, ast.ClassDef):
            drift.update(_class_drift(node))
    return drift


def _live_member(live_class: type, name: str) -> object | None:
    """Return the live callable behind a snapshot method, unwrapped.

    Args:
        live_class: The live class the snapshot describes.
        name: The member name.

    Returns:
        The function, with a property reduced to its getter and a classmethod or
        staticmethod to its function, or ``None`` when the class has no such
        member.
    """
    member = inspect.getattr_static(live_class, name, None)
    if member is None:
        return None
    if isinstance(member, property):
        return cast("object", member.fget)
    if isinstance(member, classmethod | staticmethod):
        return cast("object", member.__func__)
    return cast("object", member)


_SNAPSHOT_DIR = Path("docs/provenance/interface")

#: ``docs/provenance/interface/`` is repository evidence - the frozen API
#: snapshots this package is compared against - and it does not ship in the
#: sdist (WP-P.9, finding L-M9). In a checkout these run; in an extracted sdist
#: they skip with a reason instead of failing on a missing file, so the archive's
#: own suite stays green for a packager.
_NEEDS_THE_SNAPSHOT = pytest.mark.skipif(
    not _SNAPSHOT_DIR.exists(), reason="the interface snapshots are repository evidence and do not ship in the sdist"
)


@_NEEDS_THE_SNAPSHOT
def test_the_public_annotations_match_the_committed_snapshot() -> None:
    """The snapshot's annotations are compared, not only its names.

    A field that keeps its name and changes its type is the drift a consumer
    cannot see coming: ``TokenData.token_rights`` becoming a ``str`` would leave
    every name-only check green. So every annotation the snapshot spells out is
    compared with the live one, and the only differences allowed are the named,
    ruled entries in :data:`AUTHORED_ANNOTATION_DELTA`.
    """
    drift = _annotation_drift(_snapshot_tree("contract.pyi"))
    unexpected = {path: pair for path, pair in drift.items() if path not in AUTHORED_ANNOTATION_DELTA}
    stale = {path: drift[path] for path in AUTHORED_ANNOTATION_DELTA if path not in drift}
    assert not unexpected, f"annotation drift with no ruling behind it: {unexpected}"
    assert not stale, f"ruled annotation delta no longer needed (snapshot regenerated?): {stale}"


@_NEEDS_THE_SNAPSHOT
def test_the_ruled_widening_is_what_the_snapshot_still_lacks() -> None:
    """Every ruled delta is implemented in the ruled shape, and the snapshot still lacks it.

    The second half of the pin above: it fails if a ruled annotation reverts to
    the snapshot's shape — the accepted ruling would be unimplemented — and, per
    ruling, if the live shape drifts to anything else (F6), so the delta list
    cannot quietly hollow out in either direction.
    """
    live = _annotation_drift(_snapshot_tree("contract.pyi"))
    for path, ruling in AUTHORED_ANNOTATION_DELTA.items():
        assert path in live, f"{path}: {ruling}"
        snapshot_text, live_text = live[path]
        assert live_text is not None
        if ruling.startswith("CG-1:"):
            # The Awaitable shape is this ruling's specific widening; other
            # ruled deltas (e.g. Target.serial) carry their own shapes.
            assert "Awaitable" in live_text
            assert "Awaitable" not in snapshot_text
        elif path == "contract.Target.serial":
            # The ruling's exact shapes (owner ruling of 2026-11-10): live is
            # str | None, the committed snapshot still says int | None. A drift
            # of the live member to any other type must fail here too (F6), not
            # merely keep the difference-list non-empty.
            assert live_text == "str | None"
            assert snapshot_text == "int | None"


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


#: The names the root ``aioloxone.__all__`` carries beyond the committed
#: snapshot, each with the ruling that authorises it. §5 allows an additive
#: change and asks for the delta to be named, so the delta is pinned rather
#: than left open.
#:
#: * R.3's three — every one a public name of a module the root re-exports, and
#:   listed in that module's own ``__all__`` in the snapshot, so leaving it off
#:   the root would make the root an incomplete view:
#:   ``Target`` (CG-G10-13), ``StructureStore`` (CG-G10-3) and
#:   ``LoxoneArgumentError`` (CG-G10-8).
#: * WP-P.8's five (finding M16, core plan row P.8): the client and the two
#:   records a consumer of it needs — ``MiniserverClient``, ``ApiKeyInfo``,
#:   ``AuthFailureLedger`` — plus the one-call probe ``probe`` and the raw
#:   command-path gate ``validate_command_path``. Each is a public name of the
#:   module that defines it (``aioloxone.transport``, ``aioloxone.controls``)
#:   and is exported from the root so a consumer imports it one way.
#: * WP-L.12's ``ErrorReason`` gives consumers names for fixed error reasons.
#:
#: The redaction names are **not** here: CG-3 and CG-G10-6 name them as members
#: of ``aioloxone.redaction``, and ``PERSONAL_FIELDS`` is that module's single
#: published set.
AUTHORED___ALL___DELTA: frozenset[str] = frozenset(
    {
        "Target",
        "StructureStore",
        "LoxoneArgumentError",
        "MiniserverClient",
        "ApiKeyInfo",
        "AuthFailureLedger",
        "probe",
        "validate_command_path",
        "ErrorReason",
    }
)


@_NEEDS_THE_SNAPSHOT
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
        if name in AUTHORED_RETIRED_ROWS:
            continue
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


def test_the_retired_structure_row_became_the_one_model_type() -> None:
    """P.8: the snapshot's ``Structure`` protocol is gone and the model is the type.

    The row is retired for one reason — ``Snapshot.structure`` and
    ``MiniserverSession.structure`` name :class:`aioloxone.structure.Structure`
    — so this test fails if a second shape of the structure comes back into the
    contract, which is exactly what the retirement must not allow.
    """
    assert not hasattr(contract_module, "Structure"), "the contract defines no structure type of its own"
    assert "Structure" not in contract_module.__all__
    assert aioloxone.Structure is Structure
    assert "Structure" in aioloxone.__all__


@_NEEDS_THE_SNAPSHOT
def test_every_retired_snapshot_row_is_still_in_the_snapshot() -> None:
    """The owner's signal: once the snapshot drops the row, the entry here goes.

    Fails after proposed patch ``54-p8-one-structure-type.patch`` is applied, on
    purpose: the retired entry has then done its job and is deleted in the same
    commit (the rule :data:`AUTHORED_ANNOTATION_DELTA` already follows).
    """
    declared = {node.name for node in _snapshot_tree("contract.pyi").body if isinstance(node, ast.ClassDef)}
    stale = sorted(AUTHORED_RETIRED_ROWS - declared)
    assert not stale, f"the snapshot no longer declares {stale}; drop them from AUTHORED_RETIRED_ROWS"


@_NEEDS_THE_SNAPSHOT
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


def test_the_redaction_surface_stays_in_the_module_cg_3_names() -> None:
    """CG-3 and CG-G10-6 put the rule set in ``aioloxone.redaction`` — not here.

    The serialiser's entry point ``to_jsonable`` is a contract name and stays on
    the package root; the redaction names are reached through the module the
    ruling names, so ``PERSONAL_FIELDS`` has exactly one address in the library
    and the root grows no redaction alias for it.
    """
    assert "to_jsonable" in aioloxone.__all__
    for name in ("PERSONAL_FIELDS", "REDACTION_MARKER", "redacted_payload"):
        assert name not in aioloxone.__all__, name
        assert hasattr(redaction_module, name), name
    assert redaction_module.redacted_payload.__module__ == "aioloxone.redaction"


def test_an_object_with_a_lean_view_is_asked_before_its_fields_are_walked() -> None:
    """R1 regression: a parsed ``Structure`` is a dataclass *and* has a lean view.

    The structure model is a dataclass, and it holds the raw document, tag sets
    and details no consumer may see. Walking its fields first made
    :func:`to_jsonable` and :func:`redacted_payload` raise on exactly the
    members their own lean view exists to leave out, so a snapshot of a real
    parsed structure could not be serialised at all. The object's own view is
    asked first (`structure.md` SR-1.8).
    """

    @dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
    class ParsedStructure:
        """A stand-in for the structure layer's model object."""

        last_modified: str
        tag_names: frozenset[str]
        details: Mapping[str, object]

        def to_jsonable(self) -> Mapping[str, object]:
            return {"last_modified": self.last_modified, "ms_info": {"serial_nr": "12345678"}}

    parsed = ParsedStructure(last_modified="2026-11-07T00:00:00Z", tag_names=frozenset({"heat"}), details={"raw": {}})
    assert to_jsonable(parsed) == {
        "last_modified": "2026-11-07T00:00:00Z",
        "ms_info": {"serial_nr": "12345678"},
    }

    snap = Snapshot(structure=parsed, states={})  # type: ignore[arg-type]
    assert to_jsonable(snap)["structure"] == {
        "last_modified": "2026-11-07T00:00:00Z",
        "ms_info": {"serial_nr": "12345678"},
    }
    # Under redact=True the view is never asked (fix round P.5d): a view the
    # library does not own can substitute or drop anything, so the shareable
    # payload refuses it — directly and at depth — naming only the class.
    for shareable in (
        lambda: to_jsonable(snap, redact=True),
        lambda: redaction_module.redacted_payload(snap),
        lambda: to_jsonable([snap], redact=True),
    ):
        with pytest.raises(TypeError, match="ParsedStructure has no registered redaction owner") as refused:
            shareable()
        assert "12345678" not in str(refused.value)

    @dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
    class SameMembersNoView:
        """The same three members with no lean view: now the walk must refuse."""

        last_modified: str
        tag_names: frozenset[str]
        details: Mapping[str, object]

    bare = SameMembersNoView(last_modified="x", tag_names=frozenset({"heat"}), details={"raw": {}})
    with pytest.raises(TypeError, match="frozenset"):
        to_jsonable(bare)


def test_a_lean_view_that_returns_itself_is_refused() -> None:
    """A ``to_jsonable()`` that says "me" says nothing, and the walk must not spin.

    The contract's answer to anything it cannot express is one ``TypeError``
    (`docs/contract.md` §Serialisation), so a self-returning view raises that
    rather than reaching ``RecursionError`` in a consumer's log line.
    """

    class Circular:
        def to_jsonable(self) -> object:
            return self

    with pytest.raises(TypeError, match="returned the object itself"):
        to_jsonable(Circular())
