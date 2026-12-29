"""``docs/spec/vectors/transport.json``: every one-pass family, case by case.

The supervisor families (``close-*``, ``code-*``, ``backoff-*``, ``jitter-*``,
``escalate-*``) are WP-A.7's; :func:`test_every_family_has_an_owner` keeps the
split honest, so a family added to the file cannot go unclaimed.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from aioloxone import errors
from aioloxone.errors import LoxoneConnectionError
from aioloxone.protocol.auth import SecuredCommandExpired, SecuredCommandQueue, SecuredRequest, Send
from aioloxone.protocol.ll import Dialect, LLResponse
from aioloxone.transport.cloud import (
    DialTarget,
    apply_redirect_target,
    build_base,
    clouddns_target,
    dyndns_hostname,
    parse_url,
    remote_connect_getip_target,
    remote_connect_redirect_target,
    tls_dial_target,
    ws_url,
)
from aioloxone.transport.http import ApiKeyInfo, decide_tls, http_error, parse_probe
from aioloxone.transport.rules import evaluate_predicate, initial_tables_complete, plan_dial
from aioloxone.transport.tuning import SECURED_COMMAND_TIMEOUT
from aioloxone.transport.websocket import keepalive_due, watchdog_expired

_VECTORS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors" / "transport.json"
_CASES: list[dict[str, Any]] = json.loads(_VECTORS.read_text(encoding="utf-8"))["cases"]

#: Families this package answers, and the ones the supervisor (WP-A.7) owns.
_ONE_PASS: tuple[str, ...] = ("url", "tls", "dyndns", "redirect", "remote", "tls-target", "probe", "initial")
_ONE_PASS += ("http", "watchdog", "keepalive", "verify", "secured", "direct")
_SUPERVISOR = ("close", "code", "backoff", "jitter", "escalate")


def _family(case_id: str) -> str:
    return case_id.rsplit("-", 1)[0]


def _cases(*families: str) -> list[dict[str, Any]]:
    return [case for case in _CASES if _family(case["id"]) in families]


def _ids(cases: list[dict[str, Any]]) -> list[str]:
    return [case["id"] for case in cases]


def test_url_choice_sections() -> None:
    """[P] Row 13 covers conflicting options, redirects and invalid TLS labels (§2.6)."""
    text = (_VECTORS.parents[1] / "transport.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| 13 | configuration refusals"))
    sections = row.split("`url-choice`", 1)[1].split(")", 1)[0]
    assert all(section in sections for section in ("§2.3", "§2.5", "§2.6"))


def test_every_family_has_an_owner() -> None:
    families = {_family(case["id"]) for case in _CASES}
    assert families == set(_ONE_PASS) | set(_SUPERVISOR)


def _triple(target: DialTarget) -> dict[str, Any]:
    out: dict[str, Any] = {"scheme": target.scheme, "host": target.host, "port": target.port}
    if target.cloud_domain is not None:
        out["cloud_domain"] = target.cloud_domain
    return out


def _error_word(call: Any) -> dict[str, Any]:
    with pytest.raises(LoxoneConnectionError) as caught:
        call()
    return {"error": caught.value.reason}


_URL = _cases("url")


@pytest.mark.parametrize("case", _URL, ids=_ids(_URL))
def test_url(case: dict[str, Any]) -> None:
    given, expect = case["given"], case["expect"]
    if "parse_url" in given:
        if isinstance(expect, dict) and "error" in expect:
            assert _error_word(lambda: parse_url(given["parse_url"])) == expect
            return
        parsed = parse_url(given["parse_url"])
        assert {"scheme": parsed.scheme, "host": parsed.host, "port": parsed.port, "path": parsed.path} == expect
    elif "build_base" in given:
        assert build_base(**given["build_base"]) == expect
    else:
        assert ws_url(**given["ws_url"]) == expect


_TLS = _cases("tls")


@pytest.mark.parametrize("case", _TLS, ids=_ids(_TLS))
def test_tls_decision(case: dict[str, Any]) -> None:
    given = dict(case["given"]["decide_tls"])
    ssl = given["ssl"]
    given["ssl"] = object() if ssl == "context" else ssl
    if "error" in case["expect"]:
        assert _error_word(lambda: decide_tls(**given)) == case["expect"]
        return
    decision = decide_tls(**given)
    assert {"tls": decision.tls, "warn": decision.warn} == case["expect"]


_DYNDNS = _cases("dyndns")


@pytest.mark.parametrize("case", _DYNDNS, ids=_ids(_DYNDNS))
def test_dyndns(case: dict[str, Any]) -> None:
    given = case["given"]["dyndns"]
    if isinstance(case["expect"], dict):
        assert _error_word(lambda: dyndns_hostname(**given)) == case["expect"]
        return
    assert dyndns_hostname(**given) == case["expect"]


_REDIRECT = _cases("redirect")


@pytest.mark.parametrize("case", _REDIRECT, ids=_ids(_REDIRECT))
def test_redirect_adopted_verbatim(case: dict[str, Any]) -> None:
    assert _triple(apply_redirect_target(case["given"]["adopt_redirect"]["final_url"])) == case["expect"]


def _resolve(given: dict[str, Any]) -> DialTarget:
    answer = given["resolve_remote"]
    serial = given.get("serial")
    if answer["kind"] == "getip_json":
        target = remote_connect_getip_target(answer.get("status", 200), answer.get("body"))
    elif answer["kind"] == "redirect307":
        target = remote_connect_redirect_target(307, answer["location"])
    else:
        target = clouddns_target(answer["body"], prefer_https=given.get("prefer_https", False))
    return tls_dial_target(target, serial)


_REMOTE = _cases("remote")


@pytest.mark.parametrize("case", _REMOTE, ids=_ids(_REMOTE))
def test_remote_resolution(case: dict[str, Any]) -> None:
    if "error" in case["expect"]:
        assert _error_word(lambda: _resolve(case["given"])) == case["expect"]
        return
    assert _triple(_resolve(case["given"])) == case["expect"]


_TLS_TARGET = _cases("tls-target")


@pytest.mark.parametrize("case", _TLS_TARGET, ids=_ids(_TLS_TARGET))
def test_tls_dial_target(case: dict[str, Any]) -> None:
    given = dict(case["given"]["tls_dial_target"])
    serial = given.pop("serial", None)
    target = DialTarget(**given)
    if "error" in case["expect"]:
        assert _error_word(lambda: tls_dial_target(target, serial)) == case["expect"]
        return
    result = _triple(tls_dial_target(target, serial))
    result.pop("cloud_domain", None)
    assert result == case["expect"]


_DIRECT = [case for case in _CASES if "plain_probe" in case["given"]]


@pytest.mark.parametrize("case", _DIRECT, ids=_ids(_DIRECT))
def test_direct_probe_plan(case: dict[str, Any]) -> None:
    given = case["given"]
    target = given.get("tls_dial_target", given)
    host = target["host"]
    serial = target.get("serial", given.get("expected_serial"))

    def dial() -> DialTarget:
        return plan_dial(
            address=parse_url(host),
            ssl=None,
            probed=DialTarget(scheme="http", host=host, port=80),
            probe=ApiKeyInfo(version="17.0", **given["plain_probe"]),
            final_url=f"http://{host}/jdev/cfg/apiKey",
            serial=serial,
            resolved=False,
        ).target

    if "error" in case["expect"]:
        assert _error_word(dial) == case["expect"]
    else:
        assert _triple(dial()) == case["expect"]


_PROBE = _cases("probe")


@pytest.mark.parametrize("case", _PROBE, ids=_ids(_PROBE))
def test_probe(case: dict[str, Any]) -> None:
    value = case["given"]["parse_probe"]
    if "error" in case["expect"]:
        assert _error_word(lambda: parse_probe(value)) == case["expect"]
        return
    info = parse_probe(value)
    assert {
        "serial": info.serial,
        "version": info.version,
        "https_status": info.https_status,
        "local": info.local,
        "in_trust": info.is_in_trust,
    } == case["expect"]


_INITIAL = _cases("initial")


@pytest.mark.parametrize("case", _INITIAL, ids=_ids(_INITIAL))
def test_initial_tables(case: dict[str, Any]) -> None:
    given = case["given"]["initial"]
    arrived = {int(key): float(value) for key, value in given["arrived"].items()}
    complete = initial_tables_complete(acked=given["acked"], arrived=arrived, now=given["now"], window=given["window"])
    assert complete is case["expect"]


def test_the_gap_12_vectors_are_loaded() -> None:
    """``initial-008`` (a table before the ack counts) and ``initial-005`` (no ack, no completion) stay pinned."""
    assert {"initial-005", "initial-008"} <= set(_ids(_INITIAL))


_HTTP = _cases("http")


@pytest.mark.parametrize("case", _HTTP, ids=_ids(_HTTP))
def test_http_error_map(case: dict[str, Any]) -> None:
    given = case["given"]
    if given.get("html_404_page"):
        error = http_error(404, html_404=True)
    else:
        error = http_error(given["http_status"])
        assert error.code == given["http_status"]
    assert type(error) is getattr(errors, case["expect"])


_TIMING = _cases("watchdog", "keepalive")


@pytest.mark.parametrize("case", _TIMING, ids=_ids(_TIMING))
def test_liveness_decisions(case: dict[str, Any]) -> None:
    given = case["given"]
    if "watchdog_gap" in given:
        assert watchdog_expired(given["watchdog_gap"]) is case["expect"]
    else:
        assert keepalive_due(given["keepalive_due"]) is case["expect"]


_VERIFY = _cases("verify")
_PREDICATE_OPS = {"eq": "=="}


def _verified(given: dict[str, Any] | None) -> bool | None:
    """Apply transport §5.2 to one vector: no request is None, no update is False."""
    if given is None:
        return None
    update = given.get("update")
    if update is None or (given.get("timed_out") and update is None):
        return False
    ((op, literal),) = given["predicate"].items()
    return evaluate_predicate(f"{_PREDICATE_OPS[op]} {literal}", update["value"])


@pytest.mark.parametrize("case", _VERIFY, ids=_ids(_VERIFY))
def test_verify(case: dict[str, Any]) -> None:
    assert {"verified": _verified(case["given"]["verify"])} == case["expect"]


_SECURED = _cases("secured")


@pytest.mark.parametrize("case", _SECURED, ids=_ids(_SECURED))
def test_secured_queue_age(case: dict[str, Any]) -> None:
    created = datetime(2026, 11, 1, tzinfo=UTC)
    queue = SecuredCommandQueue(timedelta(seconds=SECURED_COMMAND_TIMEOUT))
    queue.push(SecuredRequest(uuid="u", action="on", code="0000", created=created))
    reply = LLResponse(
        control="dev/sys/getvisusalt/user",
        code=200,
        value={"key": "00ff", "salt": "a1b2", "hashAlg": "SHA256"},
        dialect=Dialect.LOWER_CODE_OBJECT,
    )
    (outcome,) = queue.on_visusalt(reply, created + timedelta(seconds=case["given"]["secured_age"]))
    if case["expect"] == "release":
        assert isinstance(outcome, Send)
    else:
        # The session maps the queue's "expired" outcome to the contract word
        # (test_session.py::test_secured_command_expired pins the raised error).
        assert isinstance(outcome, SecuredCommandExpired)
        assert outcome.reason == "expired"
        assert case["expect"] == {"error": "secured-queue-expiry"}
