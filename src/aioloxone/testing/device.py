"""What the two fakes share: the synthetic device's vocabulary and its §5.2 rules.

The kit ships two fakes — the loopback device (:mod:`aioloxone.testing.server`)
and the in-memory client (:mod:`aioloxone.testing.client`, §12) — and a test
must be able to steer either one with the **same** words: the ``Fault``
enumeration of §4, the ``SentCommand`` record of §5.1, the echo rule of §5.2
and the synthetic identity of §1.2. One definition lives here, so a fault a
test arms against one fake is the fault it arms against the other, and a
command one records is the record the other compares with.

This module is deliberately weightless: no ``aiohttp``, no ``cryptography`` and
no ``pytest`` (§1.2's import rules, and §12.2's fresh-interpreter check). The
device in :mod:`aioloxone.testing.server` imports it and re-exports every name
it used to define itself, so ``aioloxone.testing.server.Fault`` is the same
object as ``aioloxone.testing.device.Fault`` and no import path a consumer
already uses changes.

Every statement here is the kit's own design decision and carries [P] in
``docs/spec/testing.md``; the behaviour a fault must end in on the client side
belongs to §4.2 and is not restated here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = [
    "CLOSE_CODE_OF",
    "FAKE_DEVICE_NAME",
    "FAKE_FIRMWARE_VERSION",
    "FAKE_PASSWORD",
    "FAKE_SERIAL",
    "FAKE_USER",
    "FAKE_VISU_CODE",
    "LL_CODE_OF",
    "REQUIRED_PARAMETERS",
    "SOCKET_FAULTS",
    "EchoRule",
    "Fault",
    "SentCommand",
    "format_reply_value",
    "matching_echo",
]

# Synthetic identity (AGENTS.md rule 2): invented, never a real value. The two
# fakes serve the same device, so the words a test sees come from one place.
FAKE_USER: Final[str] = "loxone"  # the generic default name; no real account
FAKE_PASSWORD: Final[str] = "fake-password"  # noqa: S105 - synthetic fixture credential
FAKE_VISU_CODE: Final[str] = "0000"
FAKE_SERIAL: Final[str] = "001122334455"
#: The firmware ``version`` of ``jdev/cfg/apiKey`` (transport §2.7) — the value
#: ``FakeMiniserverConfig`` defaults to (§3).
FAKE_FIRMWARE_VERSION: Final[str] = "17.0.0.0"
FAKE_DEVICE_NAME: Final[str] = "Synthetic Miniserver"

#: The synthetic ``/jdev/sys/info`` document (controls/system.md): BOM-prefixed
#: XML with the device's own version and name, never an ``LL`` reply.
_SYS_INFO_XML: Final[str] = (
    '\ufeff<?xml version="1.0" encoding="utf-8"?>'
    '<MiniserverInfo Version="{version}" ContentVersion="1" Boot="0" Load="0" IP="127.0.0.1" Name="{name}">'
    '<WatchdogWarnings n="0"/><AuthErrors n="0"/></MiniserverInfo>'
)


def sys_info_xml(*, version: str, name: str) -> str:
    """Return the synthetic diagnostics text for a device with ``version`` and ``name``.

    Both fakes answer ``/jdev/sys/info`` with this one document, so a consumer
    that parses it sees the same shape in memory and on the wire. Every value
    is synthetic (``AGENTS.md`` rule 2).
    """
    return _SYS_INFO_XML.format(version=version, name=name)


class Fault(StrEnum):
    """Every fault either fake can inject — the enumeration of testing §4.

    One call style (§4.1): ``fake.inject(Fault.CLOSE_CODE, code=4999)`` arms a
    fault, ``fake.clear_faults()`` disarms every one. The row each fault must
    end in on the client side lives only in ``docs/spec/testing.md`` §4.2.

    When a fault fires is §4.1a's, exactly:

    * socket faults (every ``CLOSE_*``, ``CLOSE_CODE``, ``DROP_TCP``,
      ``OVERSIZED_FRAME``, ``OUT_OF_SERVICE``, ``ESTIMATED_HEADER``,
      ``GARBAGE_HEADER``, ``TRUNCATED_BODY``) without ``route=`` act on every
      open socket at the moment of ``inject``; with no socket open, on the
      next ``count`` (default 1) sockets right after the handshake;
    * ``LL_CODE_*`` without ``route=`` answer the next token or password
      command (``getjwt``, ``gettoken``, ``authwithtoken``, ``refreshjwt``,
      ``checktoken``) with ``Code <n>``, before the ``ll_code_401`` knob;
    * ``route=`` (``LL_CODE_*`` and socket faults) fires on the first command
      whose decrypted text starts with it — a socket fault on the websocket the
      command came on, an ``LL_CODE_*`` fault over HTTP too;
    * ``HTTP_STATUS`` answers the next HTTP request whose path starts with
      ``path=`` (any path without it), the ``/ws/rfc6455`` upgrade included;
    * ``STALL``, ``NO_REPLIES``, ``REPLY_DELAY`` and ``AUTH_TIMEOUT`` hold until
      cleared; ``REFUSE_CONNECTIONS`` counts down connection attempts;
      ``CHANGE_LAST_MODIFIED`` moves the version token at once.

    Arming an armed fault replaces it; counts never add up. A fault answers
    before any ``add_handler`` handler, and its command is still recorded.
    """

    CLOSE_4003 = "close_4003"
    """Close 4003: the user is blocked after too many failed logins; fatal, never retried [D auth.md §8.1]."""
    CLOSE_4004 = "close_4004"
    """Close 4004: some user was changed [D auth.md §8.1]."""
    CLOSE_4005 = "close_4005"
    """Close 4005: the connected user was changed [D auth.md §8.1]."""
    CLOSE_4006 = "close_4006"
    """Close 4006: the user was disabled (fatal, no retry)."""
    CLOSE_4007 = "close_4007"
    """Close 4007: a firmware update is running [D auth.md §8.1]."""
    CLOSE_4008 = "close_4008"
    """Close 4008: no event slot is free for this session [D auth.md §8.1]."""
    CLOSE_1011 = "close_1011"
    """Close 1011: an internal server error ended the socket."""
    CLOSE_1000 = "close_1000"
    """Close 1000: an ordinary server-side close."""
    CLOSE_CODE = "close_code"
    """Close with the ``code=`` parameter the caller passed."""
    STALL = "stall"
    """Accept the socket but never answer while armed."""
    DROP_TCP = "drop_tcp"
    """Cut the TCP connection without a close frame."""
    REFUSE_CONNECTIONS = "refuse_connections"
    """Refuse the next ``count`` connection attempts outright."""
    NO_REPLIES = "no_replies"
    """Accept requests and answer none of them.

    The websocket stays silent; pushes and HTTP keep flowing [P testing.md §4.2].
    """
    REPLY_DELAY = "reply_delay"
    """Delay each websocket answer by the ``seconds`` parameter: late, but correct [P testing.md §4.2]."""
    AUTH_TIMEOUT = "auth_timeout"
    """At the auth deadline answer ``420`` and close the socket, authenticated or not [P testing.md §4.2]."""
    LL_CODE_503 = "ll_code_503"
    """Answer ``LL Code 503`` to the next token or password command.

    Or to the ``route=`` command. Without ``route=`` it never answers ``getkey2``
    or the key exchange [P testing.md §4.2, §4.1a].
    """
    LL_CODE_901 = "ll_code_901"
    """Answer ``LL Code 901`` (connection limit) to the next token or password command.

    Or to the ``route=`` command. Without ``route=`` it never answers ``getkey2``
    or the key exchange [P testing.md §4.2, §4.1a].
    """
    LL_CODE_477 = "ll_code_477"
    """Answer ``LL Code 477`` (invalid token) to the next token or password command.

    Or to the ``route=`` command. Without ``route=`` it never answers ``getkey2``
    or the key exchange [P testing.md §4.2, §4.1a].
    """
    OUT_OF_SERVICE = "out_of_service"
    """Push the identifier-5 out-of-service event."""
    ESTIMATED_HEADER = "estimated_header"
    """Push a header whose size is estimated and never replace it [P testing.md §4.2]."""
    GARBAGE_HEADER = "garbage_header"
    """Push bytes that decode to no header at all [P testing.md §4.2]."""
    TRUNCATED_BODY = "truncated_body"
    """Announce a body longer than the frame carries."""
    CHANGE_LAST_MODIFIED = "change_last_modified"
    """Move the structure version token at once."""
    OVERSIZED_FRAME = "oversized_frame"
    """Push a websocket frame over the client's read bound [P testing.md §4.2]."""
    LL_CODE_423 = "ll_code_423"
    """Answer ``LL Code 423`` (requesting user disabled) to the next token or password command.

    Or to the ``route=`` command. Without ``route=`` it never answers ``getkey2``
    or the key exchange [P testing.md §4.2, §4.1a].
    """
    HTTP_STATUS = "http_status"
    """Answer the next HTTP request with the ``code=`` status."""


#: The close code each ``CLOSE_*`` member closes with (testing §2, §4.2). One
#: table: the device writes the code, and the in-memory client reads it to apply
#: the same row of transport §7.4 the wire would.
CLOSE_CODE_OF: Final[dict[Fault, int]] = {
    Fault.CLOSE_4003: 4003,
    Fault.CLOSE_4004: 4004,
    Fault.CLOSE_4005: 4005,
    Fault.CLOSE_4006: 4006,
    Fault.CLOSE_4007: 4007,
    Fault.CLOSE_4008: 4008,
    Fault.CLOSE_1000: 1000,
    Fault.CLOSE_1011: 1011,
}

#: The ``Code`` each ``LL_CODE_*`` member answers with (§4.2, §4.1a).
LL_CODE_OF: Final[dict[Fault, int]] = {
    Fault.LL_CODE_423: 423,
    Fault.LL_CODE_477: 477,
    Fault.LL_CODE_503: 503,
    Fault.LL_CODE_901: 901,
}

#: The faults that act on a socket rather than on a reply (§4.1a).
SOCKET_FAULTS: Final[frozenset[Fault]] = frozenset(CLOSE_CODE_OF) | {
    Fault.CLOSE_CODE,
    Fault.DROP_TCP,
    Fault.OVERSIZED_FRAME,
    Fault.OUT_OF_SERVICE,
    Fault.ESTIMATED_HEADER,
    Fault.GARBAGE_HEADER,
    Fault.TRUNCATED_BODY,
}

#: The parameters one fault cannot be armed without (§4.1): the member is a
#: value, the parameters belong to the call.
REQUIRED_PARAMETERS: Final[dict[Fault, str]] = {
    Fault.CLOSE_CODE: "code",
    Fault.HTTP_STATUS: "code",
    Fault.REPLY_DELAY: "seconds",
}


def _now() -> datetime:
    """Return the wall-clock instant, aware UTC (the default ``clock``)."""
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True, kw_only=True)
class SentCommand:
    """One command a fake accepted (testing §5.1).

    ``command`` is the **decrypted** command text (no query string: an
    ``?autht=`` credential is never kept); ``route`` its route — the first
    three segments of a ``jdev/…`` path, the first segment of any other path
    (``data`` for ``data/LoxAPP3.json``) — and ``args`` the segments after it.
    ``encrypted`` says it arrived through ``enc``/``fenc``, ``secured`` that it
    was an ``ios``/``checkuservisupwd`` command, ``authenticated`` that the
    socket (or HTTP request) was authenticated when it arrived.
    """

    command: str = field(repr=False)
    route: str
    args: tuple[str, ...] = ()
    encrypted: bool = False
    secured: bool = False
    authenticated: bool = False
    user: str | None = None
    transport: str = "ws"
    monotonic: float = 0.0
    received_at: datetime = field(default_factory=_now)


@dataclass(frozen=True, slots=True, kw_only=True)
class EchoRule:
    """A write that moves a state (testing §5.2).

    An ``io`` (or released ``ios``) write to ``action_uuid`` with ``action``
    (``None`` matches any action) sets ``state_uuid`` to ``value`` and pushes
    it. ``value=None`` takes the action's own number (``…/50`` → ``50.0``); a
    rule with ``value=None`` never fires for an action that is not a number.
    """

    action_uuid: str
    action: str | None
    state_uuid: str
    value: float | str | None


#: The switch words an echo rule without a value reads as numbers (testing §5.2).
_SWITCH_ACTIONS: Final[dict[str, float]] = {"on": 1.0, "off": 0.0}


def _action_number(action: str) -> float | None:
    """Return the number an action carries (``…/50`` → 50.0, ``on``/``off`` → 1/0), else ``None``."""
    known = _SWITCH_ACTIONS.get(action.lower())
    if known is not None:
        return known
    try:
        value = float(action)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def matching_echo(rules: Sequence[EchoRule], action_uuid: str, action: str) -> tuple[str, float | str] | None:
    """Return ``(state_uuid, value)`` of the first matching echo rule, or ``None`` (§5.2).

    Both fakes read echo rules through this one function, so "a write the
    device honours" means the same thing in memory and on the wire: the first
    rule whose ``action_uuid`` matches (case-insensitively) and whose
    ``action`` is ``None`` or the action itself wins, with its ``value`` or the
    action's own number. No match means the write changes nothing — the
    ``Code 200`` trap §5.2 keeps.
    """
    for rule in rules:
        if rule.action_uuid.lower() != action_uuid.lower() or rule.action not in (None, action):
            continue
        value = rule.value if rule.value is not None else _action_number(action)
        if value is None:
            continue
        return rule.state_uuid, value
    return None


def format_reply_value(value: float | str) -> str:
    """Return a state value as reply text: a whole number without a fraction."""
    if isinstance(value, str):
        return value
    return str(int(value)) if value.is_integer() else repr(value)
