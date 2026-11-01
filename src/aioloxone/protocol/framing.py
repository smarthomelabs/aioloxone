"""Websocket framing: the 8-byte binary header and the strict header→body state machine.

The Miniserver prefixes every binary message with an 8-byte header and
delivers header and payload as *separate* websocket messages [D]
(*Communicating with the Miniserver* v16.0 p. 19-20; R4 §2.7). Corpus
frames are recorded **logically** — header and payload of one message on
one line (`docs/corpus.md`) — so :class:`FrameDecoder` speaks both forms:
it recognises a complete ``header + payload`` frame and the strict
two-message sequence.

This module is sans-I/O: :meth:`FrameDecoder.feed` is a pure state machine
over frames the transport already received; it never reads a socket, a
clock or the log configuration beyond ``logging.getLogger`` (AGENTS.md
rule 4).
"""

from __future__ import annotations

import logging
import struct
from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import Final

from aioloxone.errors import LoxoneProtocolError

from .messages import (
    BinaryFile,
    DaytimerTable,
    KeepaliveReply,
    Message,
    OutOfService,
    TextReply,
    TextTable,
    ValueTable,
    WeatherTable,
)
from .tables import (
    decode_daytimer_table,
    decode_text_table,
    decode_value_table,
    decode_weather_table,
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

_LOGGER = logging.getLogger(__name__)

#: [D] Every binary header starts with this fixed first byte
#: (``WsBinHdr.cBinType``, Communicating v16.0 p. 19).
IDENTIFIER_BYTE = 0x03

#: [D] The header is an 8-byte message (v16.0 p. 19).
HEADER_LENGTH = 8

# cBinType, cIdentifier, cInfo, cReserved, nLen (uint32 LE) — 8 bytes [D]
_HEADER_STRUCT = struct.Struct("<BBBBI")


class MessageType(IntEnum):
    """The header identifier byte: what kind of data follows the header. [D].

    Values and meanings are the identifier table of *Communicating with the
    Miniserver* v16.0 p. 19-20 (R4 §2.7). Identifiers outside 0-7 do not
    parse (:class:`~aioloxone.errors.LoxoneProtocolError`).
    """

    TEXT = 0
    BINARY_FILE = 1
    VALUE_TABLE = 2
    TEXT_TABLE = 3
    DAYTIMER_TABLE = 4
    OUT_OF_SERVICE = 5
    KEEPALIVE = 6
    WEATHER_TABLE = 7


#: [D] Identifier 5 is followed by no message at all ("No message is going
#: to follow this header, the Miniserver closes the connection afterwards",
#: v16.0 p. 20) and identifier 6 is the keepalive response, which also
#: stands alone. Everything else carries a body.
_BODY_CARRIERS: Final = frozenset(
    {
        MessageType.TEXT,
        MessageType.BINARY_FILE,
        MessageType.VALUE_TABLE,
        MessageType.TEXT_TABLE,
        MessageType.DAYTIMER_TABLE,
        MessageType.WEATHER_TABLE,
    }
)

#: [D/I] Bit set in the header info byte that marks the declared length as
#: only estimated (gateway setups). The v16 PDF places it in the *first*
#: bit of the info byte ("1st Bit: Estimated", p. 20) and R4 §2.7 agrees;
#: the old fork read bit 7 instead (``message.py:125``,
#: ``ord(...) >> 7 == 1``). Whether fw 17 gateways use bit 0 is unverified:
#: LC-A.3-1 in ``LIVE-CHECKS.md``.
ESTIMATED_FLAG_BIT: Final = 0x01


def header_is_estimated(info: int) -> bool:
    """Whether the info byte marks the payload length as estimated. [D/I].

    Bit position per the v16 PDF (p. 20, "1st Bit: Estimated"); the fork's
    bit 7 reading is contradicted by the document. Which bit firmware 17
    gateways actually set is unverified — live check LC-A.3-1 (the
    maintainer's Gen 1 is not a gateway, so nobody has observed the flag).
    An estimated header is *always* followed by an exact header carrying
    the real length [D].
    """
    return bool(info & ESTIMATED_FLAG_BIT)


def header_carries_body(message_type: MessageType) -> bool:
    """Whether a payload frame follows this header. [D]."""
    return message_type in _BODY_CARRIERS


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageHeader:
    """One parsed 8-byte header. [D].

    ``type`` is the identifier byte, ``info`` the raw info byte,
    ``estimated`` the precomputed estimated-size flag (use
    :func:`header_is_estimated` to change the bit position in one place)
    and ``length`` the declared payload length in bytes.
    """

    type: MessageType
    info: int
    estimated: bool
    length: int

    @property
    def carries_body(self) -> bool:
        """Whether a payload frame follows this header. [D]."""
        return header_carries_body(self.type)


def parse_header(data: bytes) -> MessageHeader:
    """Parse one 8-byte header. [D].

    Raises :class:`~aioloxone.errors.LoxoneProtocolError` when ``data`` is
    not exactly 8 bytes, does not start with ``0x03``, or carries an
    identifier outside 0-7 (the decoders refuse unknown identifiers
    instead of inventing an ``UNKNOWN`` type the fork carried).
    """
    if len(data) != HEADER_LENGTH:
        msg = f"binary header must be {HEADER_LENGTH} bytes, got {len(data)}"
        raise LoxoneProtocolError(msg, reason="header-length")
    if data[0] != IDENTIFIER_BYTE:
        msg = f"binary header must start with 0x03, got 0x{data[0]:02x}"
        raise LoxoneProtocolError(msg, reason="header-byte-0")
    _bin_type, identifier, info, _reserved, length = _HEADER_STRUCT.unpack(data)
    try:
        message_type = MessageType(identifier)
    except ValueError as exc:
        msg = f"unknown header identifier {identifier}"
        raise LoxoneProtocolError(msg, reason="header-identifier", code=identifier) from exc
    return MessageHeader(type=message_type, info=info, estimated=header_is_estimated(info), length=length)


def _looks_like_header(frame: bytes) -> bool:
    """Frame starts with the header byte and is at least a full header.

    Covers both wire forms: the strict 8-byte header message [D] and the
    logical ``header + payload`` frame of the recorded corpus form
    (`docs/corpus.md`); callers distinguish the two by ``len(frame)``.
    """
    return len(frame) >= HEADER_LENGTH and frame[0] == IDENTIFIER_BYTE


def decode_frame_text(frame: bytes | str) -> str:
    """Decode a text-bearing frame to ``str``: UTF-8 with a latin-1 fallback.

    Ported from the fork's ``check_and_decode_if_needed``
    (``message.py:21``): the Miniserver occasionally sends single-byte
    latin-1 frames for non-UTF-8 text states, and latin-1 never fails.
    [O, old fork]
    """
    if isinstance(frame, str):
        return frame
    try:
        return frame.decode("utf-8")
    except UnicodeDecodeError:
        return frame.decode("latin-1")


class FrameState(StrEnum):
    """What the :class:`FrameDecoder` expects next (observable state)."""

    AWAIT_HEADER = "await_header"
    AWAIT_BODY = "await_body"


class FrameDecoder:
    """Pure header→body state machine over received websocket frames. [D/O].

    Feed it every frame the socket delivers, in order; each call returns
    the messages that completed. Wire rules it enforces:

    * a frame in :data:`FrameState.AWAIT_HEADER` is either an 8-byte
      header, a complete logical ``header + payload`` frame (the recorded
      corpus form, `docs/corpus.md`), or a text frame — a websocket text
      message without any header is an LL text reply [O, old fork];
    * a binary body frame in :data:`FrameState.AWAIT_BODY` without a
      pending header is a :class:`~aioloxone.errors.LoxoneProtocolError`
      — framing never guesses from message length (API-18, F#9);
    * an estimated header is always followed by an exact header, so the
      next 8-byte ``0x03`` frame *replaces* the pending header even when a
      real body is 8 bytes long [D]; any other header while a body is
      pending replaces it too, with a logged warning (exactly what the
      fork's ``_do_start_listening`` does);
    * identifiers 5 (out-of-service) and 6 (keepalive) carry no body [D];
      a 5 is emitted as :class:`~aioloxone.contract.OutOfService`
      (``messages.OutOfService``) and the socket closes after it;
    * a body that overruns its declared length is a
      :class:`~aioloxone.errors.LoxoneProtocolError` (the stream is
      desynchronised; the transport reconnects rather than dropping
      bytes).

    A text frame arriving mid-body is logged and the stream resyncs on the
    next header (fork behaviour: bodies are binary only).
    """

    def __init__(self) -> None:
        """Start in AWAIT_HEADER with no pending header or body."""
        self._state = FrameState.AWAIT_HEADER
        self._header: MessageHeader | None = None
        self._body = bytearray()

    @property
    def state(self) -> FrameState:
        """What the decoder expects next."""
        return self._state

    def reset(self) -> None:
        """Drop any pending header/body and resync on the next header."""
        self._state = FrameState.AWAIT_HEADER
        self._header = None
        self._body = bytearray()

    def feed(self, frame: bytes | str) -> list[Message]:
        """Consume one websocket frame; return the messages that completed."""
        if isinstance(frame, str):
            return self._feed_text(frame)
        if self._state is FrameState.AWAIT_BODY:
            return self._feed_body(frame)
        return self._feed_header_or_reply(frame)

    def _feed_text(self, text: str) -> list[Message]:
        if self._state is FrameState.AWAIT_BODY:
            # Only binary bodies exist on the wire [O, old fork]: log and
            # resync on the next header instead of misreading the text.
            _LOGGER.debug("text frame while awaiting a binary body — resyncing on the next header")
            self.reset()
            return []
        return [TextReply(text=text)]

    def _feed_header_or_reply(self, frame: bytes) -> list[Message]:
        if _looks_like_header(frame):
            if len(frame) == HEADER_LENGTH:
                return self._apply_header(parse_header(frame), payload=b"")
            # Logical corpus frame: header and payload of one message on
            # one line (docs/corpus.md); a replayer sends them as two [D].
            header = parse_header(frame[:HEADER_LENGTH])
            return self._apply_header(header, payload=frame[HEADER_LENGTH:])
        if len(frame) == 1:
            # Single-byte frames reach the fork's listener as (non-LL)
            # replies; hand them on decoded, never drop them silently.
            return [TextReply(text=decode_frame_text(frame))]
        msg = f"body frame ({len(frame)} bytes) received without a pending header"
        raise LoxoneProtocolError(msg, reason="body-without-header")

    def _feed_body(self, frame: bytes) -> list[Message]:
        header = self._header
        if header is None:  # pragma: no cover - AWAIT_BODY always has a header
            msg = "body frame received without a pending header"
            raise LoxoneProtocolError(msg, reason="body-without-header")
        if _looks_like_header(frame):
            new_header = parse_header(frame[:HEADER_LENGTH])
            if header.estimated:
                # [D] The frame after an estimated header is always the
                # exact header with the real payload length. On the strict
                # wire that frame is exactly 8 bytes; a recorded logical
                # frame carries its payload behind the same header, so
                # accept both.
                payload = frame[HEADER_LENGTH:] if len(frame) > HEADER_LENGTH else b""
                return self._apply_header(new_header, payload=payload)
            if len(frame) > HEADER_LENGTH:
                # A body frame that merely *starts* like a header is
                # still body data; only a standalone 8-byte header
                # frame may replace a pending exact header.
                self._body += frame
                return self._complete_body(header)
            _LOGGER.warning(
                "new %s header while %s body was pending (%d/%d bytes) — replacing it",
                new_header.type.name,
                header.type.name,
                len(self._body),
                header.length,
            )
            return self._apply_header(new_header, payload=b"")
        self._body += frame
        return self._complete_body(header)

    def _complete_body(self, header: MessageHeader) -> list[Message]:
        if len(self._body) < header.length:
            return []
        if len(self._body) > header.length:
            msg = (
                f"{header.type.name} body is {len(self._body)} bytes but the header declared "
                f"{header.length} — stream is desynchronised"
            )
            raise LoxoneProtocolError(msg, reason="body-overrun")
        payload = bytes(self._body)
        self.reset()
        return [self._emit(header, payload)]

    def _apply_header(self, header: MessageHeader, payload: bytes) -> list[Message]:
        """Process a freshly parsed header plus any same-frame payload."""
        if not header.carries_body:
            if header.type is MessageType.OUT_OF_SERVICE:
                return [OutOfService()]
            # [D] identifier 6: keepalive response, stands alone. A payload
            # is not expected; the fork's comment claims b'keepalive' — the
            # sample capture shows an empty one (tests/corpus/sample-minimal).
            return [KeepaliveReply()]
        self._header = header
        self._body = bytearray(payload)
        self._state = FrameState.AWAIT_BODY
        if len(self._body) < header.length:
            return []
        if len(self._body) > header.length:
            msg = (
                f"{header.type.name} logical frame carries {len(self._body)} bytes but the "
                f"header declared {header.length}"
            )
            raise LoxoneProtocolError(msg, reason="body-overrun")
        complete = self._emit(header, bytes(self._body))
        self.reset()
        return [complete]

    def _emit(self, header: MessageHeader, payload: bytes) -> Message:
        """Decode one complete header+payload pair into its typed message."""
        match header.type:
            case MessageType.TEXT:
                return TextReply(text=decode_frame_text(payload))
            case MessageType.BINARY_FILE:
                return BinaryFile(data=payload)
            case MessageType.VALUE_TABLE:
                return ValueTable(entries=tuple(decode_value_table(payload)))
            case MessageType.TEXT_TABLE:
                return TextTable(entries=tuple(decode_text_table(payload)))
            case MessageType.DAYTIMER_TABLE:
                return DaytimerTable(entries=tuple(decode_daytimer_table(payload)))
            case MessageType.WEATHER_TABLE:
                return WeatherTable(entries=tuple(decode_weather_table(payload)))
            case MessageType.OUT_OF_SERVICE | MessageType.KEEPALIVE:  # pragma: no cover - handled in _apply_header
                msg = f"{header.type.name} carries no body"
                raise LoxoneProtocolError(msg, reason="unexpected-body")
