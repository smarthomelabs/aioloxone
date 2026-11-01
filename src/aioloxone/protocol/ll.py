"""LL envelope parsing — branch on the payload, not on the transport. [O].

An LL reply is the JSON envelope ``{"LL": {...}}`` most endpoints answer
commands with. The algebra below was verified on firmware 17 and is *not*
documented [O] (R4 §2.8; skill ``loxone-protocol``
reference/framing-and-codes.md "LL algebra"):

| Reply shape | Meaning |
|---|---|
| ``Code 200`` + ``"0"`` | an unknown command **or** a real zero — a reply never proves a write, read the state back |
| ``Code 500`` | the command name exists (the call itself failed) |
| ``LL Code 404`` | the command is unknown |
| HTML ``<errorcode>404`` with no ``LL`` | the route is unknown |
| Bare JSON (e.g. ``getReadings``) | success, no envelope |
| ``authwithtoken`` | a bare JSON *string*: the raw token, a secret [O, old fork] |

Key spelling depends on the endpoint, not the transport [O]:
``getkey2``/``getvisusalt`` use lowercase ``code`` with a JSON object
``value``; most other endpoints use ``Code`` with a string ``value``.
:func:`parse_ll` accepts both spellings and returns a typed result.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final

from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol.crypto import strip_salt_prefix

__all__ = [
    "AUTH_COMMANDS",
    "BareJson",
    "Dialect",
    "HtmlError",
    "LLResponse",
    "ParsedReply",
    "is_auth_response",
    "parse_ll",
]

#: [O] Commands whose replies carry authentication material (port of the
#: fork's ``_AUTH_COMMANDS``, ``connection.py:159-176``). Their replies are
#: protocol traffic for the connection itself — never state for a callback,
#: and their payloads are secrets (redaction.py owns the rule set).
#: ``checktoken`` is not in the fork's list because the fork never sent it;
#: this library does [D p. 31-32], and its reply answers a token probe, so it
#: belongs here — ``auth._COMMAND_WORDS`` already had it.
AUTH_COMMANDS: Final[frozenset[str]] = frozenset(
    {
        "keyexchange",
        "getkey",
        "getkey2",
        "getvisusalt",
        "getjwt",
        "gettoken",
        "checktoken",
        "refreshjwt",
        "refreshtoken",
        "authwithtoken",
        "killtoken",
    }
)

_ERRORCODE_RE = re.compile(r"<errorcode>\s*(\d+)\s*</errorcode>", re.IGNORECASE)


class Dialect(StrEnum):
    """Which LL spelling an envelope used, or the reply's non-LL form. [O]."""

    #: ``Code`` with a string ``value`` — most endpoints [O].
    UPPER_CODE_STRING = "upper_code_string"
    #: lowercase ``code`` with a JSON object ``value`` — ``getkey2``,
    #: ``getvisusalt`` [O].
    LOWER_CODE_OBJECT = "lower_code_object"
    #: valid JSON with no ``LL`` envelope (``getReadings``) [O].
    BARE_JSON = "bare_json"
    #: an HTML error page, e.g. ``<errorcode>404`` — unknown route [O].
    HTML_ERROR = "html_error"


@dataclass(frozen=True, slots=True, kw_only=True)
class LLResponse:
    """One parsed ``{"LL": ...}`` envelope. [O].

    ``control`` is the addressed path as the Miniserver spelled it (the
    ``salt/<hex>/`` prefix of encrypted replies is not stripped here —
    decryption is A.4's job). ``value`` is a ``Mapping`` for object
    payloads, otherwise the payload rendered as a string (the fork's
    ``str(value)`` behaviour, ``message.py:83``, kept for parity).
    """

    control: str
    code: int
    value: str | Mapping[str, Any]
    dialect: Dialect

    def __post_init__(self) -> None:
        """Reject empty identity fields early (they are wiring bugs)."""
        if not self.control:
            msg = "LLResponse.control must be non-empty"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class BareJson:
    """A valid JSON reply with no ``LL`` envelope (``BareJson``). [O].

    ``control`` is empty: there is no envelope to name one.
    ``is_auth_token`` marks the ``authwithtoken`` shape — a bare JSON
    *string* is the raw token, a secret: callbacks and logs must not see
    ``data`` when it is set [O, old fork].
    """

    data: Any = field(repr=False)
    is_auth_token: bool = False
    control: str = field(default="", compare=False, repr=False)

    @classmethod
    def token_reply(cls, token: str) -> BareJson:
        """Wrap an ``authwithtoken`` bare-string reply: ``data`` is a secret. [O]."""
        return cls(data=token, is_auth_token=True)

    @property
    def dialect(self) -> Dialect:
        """Always :attr:`Dialect.BARE_JSON`."""
        return Dialect.BARE_JSON


@dataclass(frozen=True, slots=True, kw_only=True)
class HtmlError:
    """An HTML error page with no ``LL`` envelope. [O].

    ``code`` is the ``<errorcode>`` value, or 0 when the page carries none.
    ``<errorcode>404`` means the *route* is unknown (vs ``LL Code 404``,
    the command being unknown) [O]. The page body is kept for the
    transport's error reporting but is never logged at INFO [D-docs].
    """

    code: int
    text: str

    @property
    def dialect(self) -> Dialect:
        """Always :attr:`Dialect.HTML_ERROR`."""
        return Dialect.HTML_ERROR


#: Whatever :func:`parse_ll` can return.
type ParsedReply = LLResponse | BareJson | HtmlError


def parse_ll(text: str) -> ParsedReply:
    """Parse one text reply into a typed result, branching on the payload. [O].

    Accepts both key spellings (``code``/``Code``) and raw control
    characters inside JSON strings — the Miniserver embeds literal
    newlines and tabs in notification texts, and strict JSON parsing
    killed the fork's websocket session over it (JoDehli/PyLoxone#517,
    fix in ``message.py:71-77``) [O].

    Raises :class:`~aioloxone.errors.LoxoneProtocolError` for text that is
    neither an LL envelope, nor bare JSON, nor an HTML error page (the
    fork logged these and dropped the frame). ``LL`` envelopes without a
    usable ``control`` or code raise too — a reply we cannot address is
    not state.
    """
    stripped = text.lstrip()
    if stripped.startswith("<"):
        match = _ERRORCODE_RE.search(text)
        return HtmlError(code=int(match.group(1)) if match else 0, text=text)
    try:
        # strict=False: raw control characters inside string values are
        # valid on the wire (see the docstring above). [O]
        parsed = json.loads(text, strict=False)
    except ValueError as exc:
        msg = f"text reply is neither an LL envelope, bare JSON nor an HTML error: {exc}"
        raise LoxoneProtocolError(msg, reason="ll-unparseable") from exc
    if not isinstance(parsed, Mapping) or "LL" not in parsed:
        return BareJson(data=parsed)
    envelope = parsed["LL"]
    if not isinstance(envelope, Mapping):
        msg = f"LL envelope is not an object: {_kind(envelope)}"
        raise LoxoneProtocolError(msg, reason="ll-envelope")
    code = _parse_code(envelope)
    control = envelope.get("control")
    if not isinstance(control, str) or not control:
        msg = "LL envelope has no usable 'control'"
        raise LoxoneProtocolError(msg, reason="ll-control")
    raw_value = envelope.get("value", "")
    value: str | Mapping[str, Any] = raw_value if isinstance(raw_value, Mapping) else str(raw_value)
    dialect = Dialect.LOWER_CODE_OBJECT if "code" in envelope else Dialect.UPPER_CODE_STRING
    return LLResponse(control=control, code=code, value=value, dialect=dialect)


def is_auth_response(reply: ParsedReply) -> bool:
    """Return whether a reply answers one of :data:`AUTH_COMMANDS` — never forward it.

    Ported from the fork's ``is_auth_response`` (``connection.py:179-188``)
    [O]: the command is the second path segment of ``jdev/sys/<cmd>/...``,
    ``dev/sys/<cmd>/...`` or a bare ``<cmd>/...`` (``authwithtoken``), after
    the ``salt/<hex>/`` envelope an encrypted reply carries [O].  Bare-JSON and
    HTML replies cannot carry auth material by shape, except the
    ``authwithtoken`` token string flagged at parse time.
    """
    if isinstance(reply, BareJson):
        return reply.is_auth_token
    if isinstance(reply, HtmlError):
        return False
    # An encrypted reply echoes the salt envelope in its control
    # (``salt/<hex>/jdev/sys/getjwt/...``) [O, fork message.py:143-148], so the
    # prefix has to come off before the command word is looked for.  Without it
    # a salt-prefixed auth reply looked non-auth and would have been forwarded.
    segments = strip_salt_prefix(reply.control).split("/")
    return not AUTH_COMMANDS.isdisjoint(segments[:3])


def _parse_code(envelope: Mapping[str, Any]) -> int:
    """Read the code from either spelling; a present-but-usable code is required. [O]."""
    for key in ("code", "Code"):
        raw = envelope.get(key)
        if raw is None:
            continue
        if isinstance(raw, bool):
            continue  # bool is an int subclass; a bool code is not a code
        try:
            return int(raw)
        except (TypeError, ValueError) as exc:
            msg = f"LL code {raw!r} is not a number"
            raise LoxoneProtocolError(msg, reason="ll-code") from exc
    msg = "LL envelope has no 'code' or 'Code'"
    raise LoxoneProtocolError(msg, reason="ll-code")


def _kind(value: Any) -> str:
    return type(value).__name__
