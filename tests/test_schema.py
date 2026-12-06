"""The JSON Schema mirror validates everything ``to_jsonable`` produces.

This is the language-neutral half of the contract (schema/contract-v1.json):
if Python and schema drift, a non-Python consumer (Go daemon, loxone-mcp)
breaks silently, so every contract object is serialised and validated here.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from aioloxone.contract import (
    AuthRequired,
    Command,
    CommandResult,
    ConnectionChanged,
    ConnectionState,
    DaytimerEntry,
    DaytimerEvent,
    OutOfService,
    SessionStats,
    SlotsExhausted,
    StateValue,
    StructureChanged,
    TextStateEvent,
    TokenChanged,
    TokenData,
    VerifySpec,
    WeatherEntry,
    WeatherEvent,
    to_jsonable,
)

SCHEMA = Path("schema/contract-v1.json")
TS = "2026-10-31T12:00:00+00:00"
TS_DT = datetime(2026, 10, 31, 12, 0, tzinfo=UTC)
UUID = "c0ffee00-0001-0002-030405060708090a"


@pytest.fixture(scope="module")
def validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def sample_objects() -> list[Any]:
    token = TokenData(token="jwt placeholder value", valid_until=505_555_555, hash_alg="sha256")
    return [
        StateValue(value=23.5, ts=TS_DT, confirmed=True),
        StateValue(value="auto", ts=TS_DT),
        Command(uuid=UUID, action="dim/50/1"),
        Command(uuid=UUID, action=""),  # the cleared-text segment (P.11b-4)
        Command(uuid=UUID, action="on", verify=VerifySpec(state_uuid=UUID, predicate='== "auto"')),
        CommandResult(code=200, value="1", verified=None),
        CommandResult(code=200, value="1", verified=True),
        token,
        SessionStats(
            messages_in=10,
            messages_out=4,
            bytes_in=240,
            bytes_out=96,
            reconnects=1,
            refresh_failures=0,
            seconds_since_keepalive=12.5,
        ),
        ConnectionChanged(state=ConnectionState.CONNECTED),
        ConnectionChanged(state=ConnectionState.RECONNECTING, reason="socket closed", close_code=4001),
        StructureChanged(last_modified="2026-10-31T11:59:00Z"),
        AuthRequired(reason="token-invalid"),
        TokenChanged(token=token),
        TextStateEvent(uuid=UUID, icon_uuid="deadbeef-0001-0002-030405060708090c", text="synthetic text"),
        DaytimerEvent(
            uuid=UUID,
            default_value=1.0,
            entries=(DaytimerEntry(mode=2, from_minutes=420, to_minutes=480, need_activate=1, value=21.0),),
        ),
        WeatherEvent(
            uuid=UUID,
            last_update=TS_DT,
            entries=(
                WeatherEntry(
                    timestamp_raw=1,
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
                ),
            ),
        ),
        SlotsExhausted(code=4008),
        OutOfService(),
    ]


@pytest.mark.parametrize("obj", sample_objects(), ids=lambda o: type(o).__name__)
def test_contract_objects_validate_against_schema(validator: Draft202012Validator, obj: Any) -> None:
    payload = to_jsonable(obj)
    errors = sorted(validator.iter_errors(payload), key=str)
    assert not errors, payload


def test_corpus_schema_file_is_valid() -> None:
    schema = json.loads(Path("schema/corpus-v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)


@pytest.mark.parametrize(
    "payload",
    [
        {"value": 1, "ts": "not-a-date", "confirmed": True},  # bad date-time format
        {"value": 1, "ts": TS, "confirmed": "yes"},  # wrong type
        {"value": 1, "ts": TS},  # missing required
        {"value": 1, "ts": TS, "confirmed": True, "extra": 1},  # additionalProperties
        {"type": "connection", "state": "exploded", "reason": None, "close_code": None},  # bad enum
        {"type": "made_up", "x": 1},  # unknown event tag
        {"uuid": UUID, "action": "on", "verify": {"state_uuid": UUID, "predicate": "LIKE x", "timeout": 1}},
        {"token": "", "valid_until": 1, "hash_alg": "sha1", "unsecure_password": False},  # empty token
        {"token": "t", "valid_until": 1, "hash_alg": "sha1", "unsecure_password": False, "password": "s"},
    ],
)
def test_schema_rejects_invalid_documents(payload: dict[str, object]) -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    assert not validator.is_valid(payload)
