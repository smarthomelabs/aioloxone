"""The pure decisions of one connection pass (transport §2.5, §3.5, §5.2; auth §7.7).

Each function is a value-in/value-out rule the session calls at exactly one
point, so a test pins it without a socket and a change to a rule is one edit:

* :func:`plan_dial` — where the websocket goes, from the caller's address and
  TLS value, the probe and the redirect (transport §2.3, §2.5, §2.6);
* :func:`initial_tables_complete` — the single source of the pass-success
  decision (transport §3.5, vectors ``initial-*``);
* :func:`evaluate_predicate` — the read-back of contract §"State is unknown
  until confirmed" (transport §5.2, vectors ``verify-*``);
* :func:`fenc_value` — what an ``fenc`` reply value decrypts to (auth §7.7);
* :func:`ll_envelope_prefix`, :func:`refuses_file_request` and
  :func:`opens_a_document` — what a text body in the structure-file window is
  (transport §3.4, review m2, P.7b, P.7c).
"""

from __future__ import annotations

import json
import operator
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from aioloxone.errors import ErrorReason, LoxoneConnectionError
from aioloxone.protocol.ll import Dialect, LLResponse, ReplyValue
from aioloxone.transport.cloud import DialTarget, ParsedUrl, apply_redirect_target, tls_dial_target
from aioloxone.transport.http import ApiKeyInfo, check_firmware_floor, decide_tls

__all__ = [
    "TEXT_TABLE_ID",
    "VALUE_TABLE_ID",
    "DialPlan",
    "evaluate_predicate",
    "fenc_reply",
    "fenc_value",
    "initial_tables_complete",
    "ll_envelope_prefix",
    "opens_a_document",
    "plan_dial",
    "refuses_file_request",
    "tls_port_for_upgrade",
]

#: The two tables the first ``CONNECTED`` waits for (transport §3.5) [D v16 p. 20].
VALUE_TABLE_ID: Final[int] = 2
TEXT_TABLE_ID: Final[int] = 3

_HTTPS_DEFAULT_PORT: Final[int] = 443


_OPERATORS: Final[Mapping[str, Callable[[Any, Any], bool]]] = {
    "==": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    ">": operator.gt,
    "<=": operator.le,
    ">=": operator.ge,
}


def initial_tables_complete(*, acked: bool, arrived: Mapping[int, float], now: float, window: float) -> bool:
    """Return whether the pass may report ``CONNECTED`` (transport §3.5) [P].

    Args:
        acked: The ``enablebinstatusupdate`` acknowledgement arrived; without
            it nothing completes (vector ``initial-005``).
        arrived: Table identifier → seconds after the acknowledgement it
            completed, negative for a table that completed after the send but
            before the acknowledgement, which counts (owner ruling 2026-11-11,
            GAP-12; vector ``initial-008``); an announced-empty table counts.
        now: Seconds since the acknowledgement.
        window: ``INITIAL_TABLES_WINDOW``.

    Returns:
        ``True`` once the value table (2) **and** the text table (3) each
        completed strictly inside the window and no later than ``now``;
        daytimer (4) and weather (7) are never waited for [D v16 p. 22]. The
        order of acknowledgement and tables is [I] **LC-A.5-2**.
    """
    if not acked:
        return False
    for identifier in (VALUE_TABLE_ID, TEXT_TABLE_ID):
        at = arrived.get(identifier)
        if at is None or at >= window or at > now:
            return False
    return True


def _literal(text: str) -> float | str:
    """Read the literal half of an ``'OP LITERAL'`` predicate."""
    if text.startswith('"'):
        return text[1:-1]
    return float(text)


def evaluate_predicate(predicate: str, value: float | str) -> bool:
    """Evaluate a :class:`aioloxone.contract.VerifySpec` predicate against one value (transport §5.2).

    The predicate is the contract's ``'OP LITERAL'`` mini-language, already
    validated by ``VerifySpec``. A number literal compares numerically, a string
    literal compares as text; a value of the other kind never matches (the
    honest answer is ``False``, never an exception) [P].
    """
    op_text, _, literal_text = predicate.partition(" ")
    literal = _literal(literal_text)
    compare = _OPERATORS[op_text]
    if isinstance(literal, str):
        return isinstance(value, str) and compare(value, literal)
    if isinstance(value, str):
        try:
            number = float(value)
        except ValueError:
            return False
        return compare(number, literal)
    return compare(float(value), literal)


def tls_port_for_upgrade(port: int) -> int:
    """Return the port a no-choice TLS upgrade dials (transport §2.3) [I — **LC-A.6-3**].

    When the caller typed no scheme and the probe over plain HTTP reports TLS
    available (``httpsStatus`` 1), the device's HTTPS port is not in the probe.
    This library dials the HTTPS default, 443, whatever plain port answered
    the probe; whether a port-forwarded installation serves TLS elsewhere is
    the open check. One helper, so the answer flips in one place.
    """
    del port
    return _HTTPS_DEFAULT_PORT


@dataclass(frozen=True, slots=True, kw_only=True)
class DialPlan:
    """Where one pass dials, and what the caller is told about it.

    Args:
        target: The final dial target, rebuilt for TLS at an IP (§2.6).
        warn_expired_certificate: The no-choice branch met ``httpsStatus`` 2
            and stays plain (§2.3).
    """

    target: DialTarget
    warn_expired_certificate: bool = False


def plan_dial(  # noqa: PLR0913 - each input is one named fact of §2.3/§2.5/§2.6
    *,
    address: ParsedUrl,
    ssl: object,
    probed: DialTarget,
    probe: ApiKeyInfo,
    final_url: str,
    serial: str | None,
    resolved: bool,
) -> DialPlan:
    """Decide the websocket's target from the address, the probe and its redirect.

    Args:
        address: The caller's parsed address (§2.1).
        ssl: The caller's TLS value (§1.2).
        probed: The target the probe was sent to.
        probe: The probe result (§2.7).
        final_url: The probe's URL after redirects (§2.5).
        serial: The configured serial, else ``None``. The probe cannot supply
            a trusted certificate identity (§2.6) [P].
        resolved: The probed target came from Remote Connect resolution, whose
            scheme is the service's, not a caller choice (§2.6).

    Returns:
        The plan. A resolved device keeps its origin (§2.5). For direct connections
        :func:`aioloxone.transport.http.decide_tls` decides, and a
        no-choice TLS upgrade over a plain probe dials :func:`tls_port_for_upgrade`.
        The last step is always :func:`aioloxone.transport.cloud.tls_dial_target`.

    Raises:
        LoxoneConnectionError: ``serial-mismatch``, ``url-choice`` or ``tls-target-no-serial``.
        LoxoneUnsupportedError: firmware below the floor after identity
            verification and before dial selection (§3.6 row 11) [P].
    """
    if not resolved:
        probe.check_serial(serial)
    check_firmware_floor(probe)
    adopted = apply_redirect_target(final_url)
    adopted = DialTarget(scheme=adopted.scheme, host=adopted.host, port=adopted.port, cloud_domain=probed.cloud_domain)
    redirected = (adopted.scheme, adopted.host, adopted.port) != (probed.scheme, probed.host, probed.port)
    warn = False
    if redirected:
        message = "the probe changed origin"
        raise LoxoneConnectionError(message, reason=ErrorReason.URL_CHOICE)
    if resolved:
        decide_tls(adopted.scheme, True if probed.tls else ssl, None)
    else:
        typed = address.scheme if address.scheme_given else None
        decision = decide_tls(typed, ssl, probe.https_status)
        warn = decision.warn
        if decision.tls and not adopted.tls:
            adopted = DialTarget(
                scheme="https",
                host=adopted.host,
                port=tls_port_for_upgrade(adopted.port),
                cloud_domain=adopted.cloud_domain,
            )
    return DialPlan(target=tls_dial_target(adopted, serial), warn_expired_certificate=warn)


def fenc_value(text: str) -> ReplyValue:
    """Read the plaintext of an ``fenc`` reply value (auth §7.7) [I — **LC-R.2a-1**].

    The plaintext is "the very value the command would have answered in
    clear": an object or array value is JSON text and parses back to it, so an
    object value stays an object value; any other plaintext is the string value
    itself. One helper, so the reading flips in one place when the live check
    records the real shape.
    """
    stripped = text.strip()
    if stripped.startswith(("{", "[")):
        try:
            document = json.loads(stripped)
        except ValueError:
            return text
        if isinstance(document, dict | list):
            return document
    return text


def fenc_reply(reply: LLResponse, value: ReplyValue) -> LLResponse:
    """Return ``reply`` carrying its decrypted ``value``, the dialect kept honest (protocol §6.5a)."""
    upper = reply.dialect in (Dialect.UPPER_CODE_STRING, Dialect.UPPER_CODE_OBJECT)
    if isinstance(value, Mapping):
        dialect = Dialect.UPPER_CODE_OBJECT if upper else Dialect.LOWER_CODE_OBJECT
    else:
        dialect = Dialect.UPPER_CODE_STRING if upper else Dialect.LOWER_CODE_STRING
    return LLResponse(control=reply.control, code=reply.code, value=value, dialect=dialect)


def ll_envelope_prefix(text: str) -> bool:
    """Return whether a text body opens as an ``LL`` envelope: the cheap test, no JSON decode.

    While the structure-file request is outstanding, a text body under
    identifier 0 is either the file itself — a document of up to
    ``MAX_MESSAGE_SIZE`` bytes (transport §6.5) — or a small ``LL`` envelope
    (protocol §6.1). Only the envelope is parsed on the event loop; the file is
    decoded once, off the loop, by the structure parser (transport §3.4,
    P.7b review item 4). The test is the prefix the receive pump has always
    read (protocol §6.1's envelope opens with its one ``LL`` key).
    """
    return text.lstrip().startswith('{"LL"')


def opens_a_document(text: str) -> bool:
    """Return whether a text body opens as a JSON document: the cheap test before it is decrypted.

    A structure file is a JSON object and an ``LL`` envelope is one too
    (protocol §6.1), while a whole-cipher ``fenc`` reply is base64 and an
    answer that is none of the three is not a document to keep from the file
    (P.7c review item 1). The body is read as text with its byte-order mark and
    leading whitespace taken off, never decoded — the whole file is not parsed
    on the loop (P.7b review item 4).
    """
    return text.lstrip("\ufeff \t\r\n").startswith("{")


def refuses_file_request(control: str, request: str) -> bool:
    """Return whether an ``LL`` envelope's ``control`` echoes the outstanding file ``request``.

    An envelope answering the file request is the Miniserver refusing it — the
    file is never an envelope — so the pass fails at once instead of waiting
    out ``FILE_TIMEOUT`` (transport §3.4, P.7b review item 7). The echo is
    compared case-insensitively without leading or trailing slashes, and an
    echo that ends in the request path matches too: which prefix firmware puts
    in front of a ``data/`` path is not recorded here [I — LC-F.8-1 covers the
    file answer]. Any other unmatched envelope is a late reply of some other
    command and answers nothing.
    """
    echo = control.strip().strip("/").lower()
    path = request.strip().strip("/").lower()
    return bool(path) and (echo == path or echo.endswith(f"/{path}"))
