"""The 8-byte message header and the framing state machine.

Normative source: ``docs/spec/protocol.md`` §§1-3 — §2.1's layout, §2.2's
identifier table, §2.4's estimated flag, §2.5's replacement rule, and §3.2.1's
per-state decision table, which is the lookup implemented here.

Three properties the rest of the library depends on:

* **sans-I/O** — a pure state machine over the frame sequence the transport
  hands it, verbatim, in arrival order: no socket, no clock, no logging
  (§1.4, §10.1, ``AGENTS.md`` rule 4);
* **one error type** — a stream this decoder cannot trust raises
  :class:`aioloxone.errors.LoxoneProtocolError` with a machine-readable
  ``reason`` and nothing else ever (§10.2);
* **diagnostics as values** — what it survives comes back from
  :meth:`FrameDecoder.drain_diagnostics` (§10.1, owner decision N5).

Both frame forms are accepted and must yield identical messages: the wire form,
where the header is its own binary message and the payload follows (§1.1,
[D v16 p. 19]), and the corpus's *logical* frame, where the two are concatenated
(§1.2, [O]).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum, StrEnum
from struct import Struct
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable

from aioloxone.errors import ErrorReason, LoxoneProtocolError
from aioloxone.protocol.const import _MAX_MESSAGE_SIZE, ProtocolDiagnostic
from aioloxone.protocol.messages import (
    BinaryFile,
    DaytimerTable,
    KeepaliveReply,
    Message,
    OutOfService,
    TextFile,
    TextReply,
    TextTable,
    ValueTable,
    WeatherTable,
)
from aioloxone.protocol.tables import (
    decode_daytimer_records,
    decode_text_records,
    decode_value_records,
    decode_weather_records,
)

__all__ = [
    "HEADER_LENGTH",
    "IDENTIFIER_BYTE",
    "FrameDecoder",
    "FrameState",
    "MessageHeader",
    "MessageType",
    "decode_frame_text",
    "header_carries_body",
    "header_is_estimated",
    "parse_header",
]

#: ``cBinType``, byte 0 of every header: always ``0x03`` (§2.1, [D v16 p. 19]).
#:
#: Deliberately un-annotated beyond the inferred ``int``: the committed interface
#: snapshot fixes these two names as plain ``int``, so re-annotating them here
#: would be an interface change no CG ruling grants (WP-R.3 round 2, item 6).
IDENTIFIER_BYTE = 0x03

#: The header is exactly 8 bytes (§2.1, [D v16 p. 19]). Snapshot annotation kept.
HEADER_LENGTH = 8

#: The packed header: ``cBinType``, ``cIdentifier``, ``cInfo``, ``cReserved``,
#: ``nLen`` (uint32 LE) — ``<BBBBI`` (§2.1, [D v16 p. 19]).
_HEADER = Struct("<BBBBI")

#: ``cInfo`` bit 0 marks an estimated length (§2.4, [D v16 p. 20]). One earlier
#: client read bit 7 instead; this library reads bit 0, and **LC-A.3-1** stays
#: open on the observation of the bit on a gateway, not on the reading.
_ESTIMATED_FLAG: Final[int] = 0x01

#: The largest identifier the document names (§2.2, [D v16 p. 20]).
_MAX_IDENTIFIER: Final[int] = 7


class MessageType(IntEnum):
    """Header identifiers 0-7 (§2.2, [D v16 p. 20]).

    There is deliberately no ``UNKNOWN`` member: §2.3 forbids inventing a type
    for an identifier outside the table, and forbids guessing a kind from a
    length. §2.2's table is the single source the behaviour below is read off
    (§10.5).
    """

    TEXT = 0
    BINARY_FILE = 1
    VALUE_TABLE = 2
    TEXT_TABLE = 3
    DAYTIMER_TABLE = 4
    OUT_OF_SERVICE = 5
    KEEPALIVE = 6
    WEATHER_TABLE = 7


def header_is_estimated(info: int) -> bool:
    """Say whether a ``cInfo`` byte marks the header's length as estimated (§2.4)."""
    return bool(info & _ESTIMATED_FLAG)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Row:
    """The one column of §2.2's table that every identifier shares: its number."""

    type: MessageType


@dataclass(frozen=True, slots=True, kw_only=True)
class _BodylessRow(_Row):
    """An identifier that carries no payload: 5 (out-of-service) and 6 (keepalive).

    Its message is built from the header alone, which is why no body rules exist
    for it — the type says so, so no branch downstream has to guess (§2.2).
    """

    message: Callable[[], Message]


@dataclass(frozen=True, slots=True, kw_only=True)
class _BodyRow(_Row):
    """An identifier a body follows: 0-4 and 7 (§2.2's third column).

    §10.5 requires the identifier table to state each identifier's body type
    **once**: what a *binary* body completes to, what a *text* frame completes
    to, and what a declared length of zero completes to. The §3.5 message kinds
    and the §3 state machine are read off these rows; neither restates the table.
    """

    binary_body: Callable[[bytes, list[ProtocolDiagnostic]], Message]
    """What a binary body under this identifier completes to."""

    empty_body: Callable[[], Message]
    """What an exact header with ``nLen = 0`` completes to, at once (§3.1)."""

    text_body: Callable[[str], Message] | None = None
    """What a text frame under this identifier completes to.

    ``None`` means a text frame is **not** body material here, so §3.2's
    resynchronisation row applies instead (event bodies are binary [O]).
    """


#: One row of §2.2's table: either an identifier with a body or one without.
type _IdentifierRule = _BodylessRow | _BodyRow


def _value_table(body: bytes, diagnostics: list[ProtocolDiagnostic]) -> Message:
    """Complete identifier 2: value records plus any truncation diagnostic (§5.1, §5.6)."""
    records, found = decode_value_records(body)
    diagnostics.extend(found)
    return ValueTable(entries=tuple(records))


def _text_table(body: bytes, diagnostics: list[ProtocolDiagnostic]) -> Message:
    """Complete identifier 3: text records (§5.2)."""
    records, found = decode_text_records(body)
    diagnostics.extend(found)
    return TextTable(entries=tuple(records))


def _daytimer_table(body: bytes, diagnostics: list[ProtocolDiagnostic]) -> Message:
    """Complete identifier 4: daytimer records (§5.3)."""
    records, found = decode_daytimer_records(body)
    diagnostics.extend(found)
    return DaytimerTable(entries=tuple(records))


def _weather_table(body: bytes, diagnostics: list[ProtocolDiagnostic]) -> Message:
    """Complete identifier 7: weather records (§5.4)."""
    records, found = decode_weather_records(body)
    diagnostics.extend(found)
    return WeatherTable(entries=tuple(records))


def _text_reply(body: bytes, diagnostics: list[ProtocolDiagnostic]) -> Message:
    """Complete identifier 0 from a *binary* body, decoding it as text (§2.2, §3.2, §3.4).

    The frame type carries no meaning under identifier 0 and no record shows
    firmware behaviour there, so the bytes go through the §3.4 fallback [P].
    """
    del diagnostics  # a text body carries no table to truncate
    return TextReply(text=decode_frame_text(body))


def _text_reply_from_text(text: str) -> Message:
    """Complete identifier 0 from a *text* body (§3.2's third bullet)."""
    return TextReply(text=text)


def _text_file_from_text(text: str) -> Message:
    """Complete identifier 1 from a *text* body: a file, not a reply (§1.1, §3.5)."""
    return TextFile(text=text)


def _binary_file(body: bytes, diagnostics: list[ProtocolDiagnostic]) -> Message:
    """Complete identifier 1 from a *binary* body: a binary file (§2.2)."""
    del diagnostics  # a file body is opaque bytes
    return BinaryFile(data=body)


#: §2.2's identifier table, stated once (§10.5). Identifier 1 splits on the
#: *frame type*, not on the identifier: a binary body is a binary file, a text
#: body is a text file (§2.2's [I] note; §3.5's file-answer rule closes the gap
#: above this layer, and **LC-F.8-1** observes the identifier firmware really
#: uses for a text-content file).
_IDENTIFIER_RULES: Final[dict[MessageType, _IdentifierRule]] = {
    rule.type: rule
    for rule in (
        _BodyRow(
            type=MessageType.TEXT,
            binary_body=_text_reply,
            text_body=_text_reply_from_text,
            empty_body=lambda: TextReply(text=""),
        ),
        _BodyRow(
            type=MessageType.BINARY_FILE,
            binary_body=_binary_file,
            text_body=_text_file_from_text,
            empty_body=lambda: TextFile(text=""),
        ),
        _BodyRow(
            type=MessageType.VALUE_TABLE,
            binary_body=_value_table,
            empty_body=lambda: ValueTable(entries=()),
        ),
        _BodyRow(
            type=MessageType.TEXT_TABLE,
            binary_body=_text_table,
            empty_body=lambda: TextTable(entries=()),
        ),
        _BodyRow(
            type=MessageType.DAYTIMER_TABLE,
            binary_body=_daytimer_table,
            empty_body=lambda: DaytimerTable(entries=()),
        ),
        _BodylessRow(type=MessageType.OUT_OF_SERVICE, message=OutOfService),
        _BodylessRow(type=MessageType.KEEPALIVE, message=KeepaliveReply),
        _BodyRow(
            type=MessageType.WEATHER_TABLE,
            binary_body=_weather_table,
            empty_body=lambda: WeatherTable(entries=()),
        ),
    )
}


def _rule(message_type: MessageType) -> _IdentifierRule:
    """Look up the one row of §2.2's table that governs ``message_type``."""
    return _IDENTIFIER_RULES[message_type]


def header_carries_body(message_type: MessageType) -> bool:
    """Say whether a body follows this identifier (§2.2's third column).

    Identifiers 5 (out-of-service) and 6 (keepalive) do not: no payload follows
    them, and the Miniserver closes the socket after identifier 5, so the client
    may reconnect [D v16 p. 20].
    """
    return isinstance(_rule(message_type), _BodyRow)


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageHeader:
    """A parsed 8-byte header (§2.1).

    ``info`` keeps the raw ``cInfo`` byte, ``estimated`` is §2.4's bit-0 reading
    of it, and ``length`` is ``nLen``. ``cReserved`` is deliberately absent:
    §2.1 records it as "not used right now" and forbids validating it [D + P].
    """

    type: MessageType
    info: int
    estimated: bool
    length: int

    @property
    def carries_body(self) -> bool:
        """Whether a body follows this header (§2.2)."""
        return header_carries_body(self.type)


def parse_header(data: bytes) -> MessageHeader:
    """Parse one 8-byte header, strictly (§2.1, §2.3).

    Raises:
        LoxoneProtocolError: reason ``header-length`` when ``data`` is not
            exactly 8 bytes, ``header-byte-0`` when it does not open with
            ``0x03``, or ``header-identifier`` when the identifier is outside
            0-7. No "unknown" type is invented and no kind is guessed from a
            length (§2.3).
    """
    if len(data) != HEADER_LENGTH:
        message = f"a message header is {HEADER_LENGTH} bytes, got {len(data)}"
        raise LoxoneProtocolError(message, reason=ErrorReason.HEADER_LENGTH)
    bin_type, identifier, info, _reserved, length = _HEADER.unpack(data)
    if bin_type != IDENTIFIER_BYTE:
        message = f"header opens with 0x{bin_type:02x}, not the message-type byte 0x{IDENTIFIER_BYTE:02x}"
        raise LoxoneProtocolError(message, reason=ErrorReason.HEADER_BYTE_0)
    if not 0 <= identifier <= _MAX_IDENTIFIER:
        message = f"unknown message identifier {identifier}"
        raise LoxoneProtocolError(message, reason=ErrorReason.HEADER_IDENTIFIER)
    return MessageHeader(
        type=MessageType(identifier),
        info=info,
        estimated=header_is_estimated(info),
        length=int(length),
    )


def decode_frame_text(frame: bytes | str) -> str:
    """Decode a frame's payload as text (§3.4).

    A ``str`` arrives already decoded. Bytes decode as UTF-8 when that succeeds
    and as **latin-1** otherwise; latin-1 maps every byte, so this helper never
    raises. Delivering a one-byte binary frame as text is a tolerance of this
    client, not a hardware claim — whether firmware ever sends such frames is
    the open observation **F#9** [P].
    """
    if isinstance(frame, str):
        return frame
    try:
        return frame.decode()
    except UnicodeDecodeError:
        return frame.decode("latin-1")


@dataclass(frozen=True, slots=True, kw_only=True)
class _PendingBody:
    """The body being awaited: its header, and the §2.2 row that says what it means.

    Only the body-carrying identifiers ever get here, so the pair carries the row
    as a :class:`_BodyRow` and the state machine never has to ask whether an
    identifier that is mid-body could be one of the two that carry no payload.
    """

    header: MessageHeader
    rule: _BodyRow


class FrameState(StrEnum):
    """The decoder's two states (§3)."""

    AWAIT_HEADER = "await_header"
    AWAIT_BODY = "await_body"


def _check_body_size(size: int) -> None:
    """Refuse a declared or accumulated body over the websocket ceiling [P]."""
    if size > _MAX_MESSAGE_SIZE:
        message = f"body of {size} bytes exceeds the client limit of {_MAX_MESSAGE_SIZE} bytes"
        raise LoxoneProtocolError(message, reason=ErrorReason.OVERSIZE_MESSAGE)


class FrameDecoder:
    """The framing state machine of §3, driven by :meth:`feed`.

    Feed it **every** websocket message in arrival order, verbatim (§1.4). Each
    call returns the messages that completed on that frame; what the decoder
    survived rather than failed on is read from :meth:`drain_diagnostics`
    (§10.1). A frame that leaves the stream position unknown raises
    :class:`~aioloxone.errors.LoxoneProtocolError`, and the transport's decision
    is then to reconnect rather than keep feeding (§3.2's ``body-overrun`` and
    ``body-without-header`` rows).
    """

    def __init__(self) -> None:
        """Start in :attr:`FrameState.AWAIT_HEADER` with nothing collected."""
        self._pending: _PendingBody | None = None
        self._collected = bytearray()
        self._diagnostics: list[ProtocolDiagnostic] = []

    @property
    def state(self) -> FrameState:
        """The current state of the machine (§3)."""
        return FrameState.AWAIT_BODY if self._pending is not None else FrameState.AWAIT_HEADER

    def reset(self) -> None:
        """Drop any partial body and every buffered diagnostic; return to :attr:`~FrameState.AWAIT_HEADER`.

        The transport calls this on reconnect: the stream position of the old
        socket means nothing to the new one.
        """
        self._pending = None
        self._collected = bytearray()
        self._diagnostics = []

    def drain_diagnostics(self) -> list[ProtocolDiagnostic]:
        """Return the diagnostics collected since this call, and clear them (§10.1).

        The protocol layer never logs; the transport reads them here and decides
        what to log and how to redact (owner decision N5).
        """
        drained = self._diagnostics
        self._diagnostics = []
        return drained

    def feed(self, frame: bytes | str) -> list[Message]:
        """Advance the machine by one websocket message and return what completed.

        The rows of §3.2.1's decision table are consulted in that section's
        order: a text frame first (§3.1's tolerance row, then §3.2's text rows),
        then the header-shaped and body-material rows for binary frames.

        Raises:
            LoxoneProtocolError: ``header-length``, ``header-byte-0`` or
                ``header-identifier`` for a header that does not parse;
                ``body-without-header`` for a binary message that can be neither
                a header nor body data; ``body-overrun`` when collected bytes
                pass the declared length, or ``oversize-message`` when the declared
                or cumulative body exceeds the client limit (§10.2) [P].
        """
        if isinstance(frame, str):
            pending = self._pending
            if pending is None:
                return [TextReply(text=frame)]
            return self._complete_text(pending, frame)
        pending = self._pending
        if pending is None:
            return self._start_of_message(frame)
        return self._continue_body(pending, frame)

    # -- AWAIT_HEADER -------------------------------------------------------

    def _start_of_message(self, frame: bytes) -> list[Message]:
        """Apply §3.1's rows to a binary frame that arrives with no body pending."""
        if len(frame) == HEADER_LENGTH:
            return self._install(parse_header(frame))
        if len(frame) == 1:
            return [TextReply(text=decode_frame_text(frame))]
        if len(frame) > HEADER_LENGTH and frame[0] == IDENTIFIER_BYTE:
            return self._install(parse_header(frame[:HEADER_LENGTH]), tail=frame[HEADER_LENGTH:])
        message = f"{len(frame)} binary bytes without a pending header"
        raise LoxoneProtocolError(message, reason=ErrorReason.BODY_WITHOUT_HEADER)

    # -- AWAIT_BODY ---------------------------------------------------------

    def _continue_body(self, pending: _PendingBody, frame: bytes) -> list[Message]:
        """Apply §3.2's binary rows, in the section's order, to a frame with a body pending."""
        header = pending.header
        if header.estimated and len(frame) >= HEADER_LENGTH and frame[0] == IDENTIFIER_BYTE:
            return self._install(parse_header(frame[:HEADER_LENGTH]), tail=frame[HEADER_LENGTH:])
        if header.estimated:
            return self._estimated_without_exact(pending, frame)
        if len(frame) == HEADER_LENGTH and frame[0] == IDENTIFIER_BYTE:
            return self._replace_exact(pending, frame)
        return self._append_body(pending, frame)

    def _estimated_without_exact(self, pending: _PendingBody, frame: bytes) -> list[Message]:
        """Apply §3.2's second bullet: the exact header [D v16 p. 20] promises never came.

        A frame whose size matches the estimate on the nose **is** the payload —
        the message completes and the decoder reports ``estimated-without-exact``.
        Any other size cannot be trusted: the pending header is dropped, the
        decoder resynchronises and reports ``mid-body-resync`` [X —
        ``vendor/WebSocketWrapper.js`` accepts a payload directly after an
        estimated header only when the sizes are exactly equal; + **LC-A.3-1**,
        estimated headers being unobserved in this repository].
        """
        header = pending.header
        declared = header.length
        _check_body_size(len(self._collected) + len(frame))
        collected = bytes(self._collected) + frame
        self._pending = None
        self._collected = bytearray()
        if len(collected) == declared:
            messages = self._complete(pending.rule, collected)
            self._diagnostics.append(
                ProtocolDiagnostic(
                    reason="estimated-without-exact",
                    subject="FrameDecoder.feed",
                    detail={"identifier": int(header.type), "declared_bytes": declared},
                )
            )
            return messages
        self._diagnostics.append(
            ProtocolDiagnostic(
                reason="mid-body-resync",
                subject="FrameDecoder.feed",
                detail={
                    "identifier": int(header.type),
                    "declared_bytes": declared,
                    "collected_bytes": len(collected),
                },
            )
        )
        return []

    def _replace_exact(self, pending: _PendingBody, frame: bytes) -> list[Message]:
        """Apply §3.2's fifth bullet: a standalone header interrupts an exact pending body.

        The interrupted body is abandoned — its partial bytes are dropped — and
        the decoder reports ``header-replaced`` with the replaced type and the
        collected/declared byte counts (§3.2). Note that this fires even when the
        pending length was exactly 8: a header-shaped 8-byte frame is a header,
        never the last body bytes (§3.2.1).
        """
        self._diagnostics.append(
            ProtocolDiagnostic(
                reason="header-replaced",
                subject="FrameDecoder.feed",
                detail={
                    "replaced_type": int(pending.header.type),
                    "collected_bytes": len(self._collected),
                    "declared_bytes": pending.header.length,
                },
            )
        )
        return self._install(parse_header(frame))

    def _append_body(self, pending: _PendingBody, frame: bytes) -> list[Message]:
        """Apply §3.2's append and overrun rows: a binary frame is body data (§3.2.1).

        A frame longer than 8 bytes that merely *starts* with ``0x03`` is body
        data under an exact pending header — only a standalone exact header may
        interrupt an exact body (§3.2's fourth bullet).
        """
        _check_body_size(len(self._collected) + len(frame))
        self._collected += frame
        declared = pending.header.length
        if len(self._collected) > declared:
            message = (
                f"body of {len(self._collected)} bytes overruns the declared {declared} "
                f"for identifier {int(pending.header.type)}"
            )
            raise LoxoneProtocolError(message, reason=ErrorReason.BODY_OVERRUN)
        if len(self._collected) < declared:
            return []
        body = bytes(self._collected)
        self._pending = None
        self._collected = bytearray()
        return self._complete(pending.rule, body)

    def _complete_text(self, pending: _PendingBody, frame: str) -> list[Message]:
        """Apply §3.2's text rows to a text frame that arrives with a body pending.

        Under identifier 0 or 1 the text **is** the body: the message completes
        regardless of its UTF-8 byte length, and a length difference is reported
        as ``text-length-mismatch`` — delivered, never raised on (§3.2's third
        bullet). Under a table identifier the text must not be misread as body
        content: the pending body *and* the text message are dropped and the
        decoder resynchronises, reporting ``mid-body-resync`` (§3.2's last
        bullet, a resynchronisation policy rather than a hardware claim).
        """
        text_body = pending.rule.text_body
        declared = pending.header.length
        identifier = int(pending.header.type)
        dropped = len(self._collected)
        self._pending = None
        self._collected = bytearray()
        if text_body is None:
            self._diagnostics.append(
                ProtocolDiagnostic(
                    reason="mid-body-resync",
                    subject="FrameDecoder.feed",
                    detail={"identifier": identifier, "dropped_bytes": dropped},
                )
            )
            return []
        actual = len(frame.encode())
        if actual != declared:
            self._diagnostics.append(
                ProtocolDiagnostic(
                    reason="text-length-mismatch",
                    subject="FrameDecoder.feed",
                    detail={"declared_bytes": declared, "actual_bytes": actual},
                )
            )
        return [text_body(frame)]

    # -- shared -------------------------------------------------------------

    def _install(self, header: MessageHeader, tail: bytes = b"") -> list[Message]:
        """Install ``header`` and emit whatever it completes at once (§3.1, §3.2, §2.5).

        An identifier that carries no body emits its message from the header
        alone; an **exact** header with ``nLen = 0`` completes its empty message
        without ever entering :attr:`FrameState.AWAIT_BODY` (§3.1); anything
        else starts a body, seeded with ``tail`` when the header arrived glued to
        its payload — the corpus's logical frame (§1.2). Installing over a
        pending **estimated** header is §2.5's documented replacement and yields
        no diagnostic; the caller has already diagnosed a replacement of an exact
        header (§3.2).
        """
        self._pending = None
        self._collected = bytearray()
        rule = _rule(header.type)
        if isinstance(rule, _BodylessRow):
            self._reject_tail(header, tail)
            return [rule.message()]
        if header.length == 0 and not header.estimated:
            self._reject_tail(header, tail)
            return [rule.empty_body()]
        _check_body_size(header.length)
        _check_body_size(len(tail))
        self._pending = _PendingBody(header=header, rule=rule)
        self._collected = bytearray(tail)
        if len(self._collected) > header.length:
            message = (
                f"body of {len(self._collected)} bytes overruns the declared {header.length} "
                f"for identifier {int(header.type)}"
            )
            raise LoxoneProtocolError(message, reason=ErrorReason.BODY_OVERRUN)
        if header.estimated or len(self._collected) < header.length:
            return []
        body = bytes(self._collected)
        self._pending = None
        self._collected = bytearray()
        return self._complete(rule, body)

    def _reject_tail(self, header: MessageHeader, tail: bytes) -> None:
        """Refuse payload bytes that followed an identifier which carries no body (§2.2)."""
        if tail:
            message = (
                f"{len(tail)} bytes followed identifier {int(header.type)}, "
                "which carries no payload, or a zero-length header"
            )
            raise LoxoneProtocolError(message, reason=ErrorReason.BODY_OVERRUN)

    def _complete(self, rule: _BodyRow, body: bytes) -> list[Message]:
        """Build the completed message for ``rule`` and collect its table diagnostics."""
        diagnostics: list[ProtocolDiagnostic] = []
        message = rule.binary_body(body, diagnostics)
        self._diagnostics.extend(diagnostics)
        return [message]
