# Interface stub written by scripts/r3/build-lane-repo.sh (WP-H.2). The
# implementation is absent by design: this repository never held a derived
# body (WP-R R.3, red-team A-1/A-2). Signatures are the committed snapshot
# bytes; module-level constants bind a placeholder sentinel of their type
# (values the snapshot carries are kept verbatim) so package imports
# resolve; every function body raises so a stale cross-lane import fails
# loudly instead of answering None. Imports the snapshot needs only for
# annotations may sit under TYPE_CHECKING to keep the stub import graph
# acyclic (round 2: the snapshot import set is a superset of what the
# real modules execute at runtime, and that superset cycles). ruff: noqa

from __future__ import annotations

from .messages import Message
from dataclasses import dataclass
from enum import IntEnum, StrEnum

__all__ = ['IDENTIFIER_BYTE', 'HEADER_LENGTH', 'MessageType', 'header_is_estimated', 'header_carries_body', 'MessageHeader', 'parse_header', 'decode_frame_text', 'FrameState', 'FrameDecoder']

IDENTIFIER_BYTE: int = 0
HEADER_LENGTH: int = 0

class MessageType(IntEnum):
    TEXT = 0
    BINARY_FILE = 1
    VALUE_TABLE = 2
    TEXT_TABLE = 3
    DAYTIMER_TABLE = 4
    OUT_OF_SERVICE = 5
    KEEPALIVE = 6
    WEATHER_TABLE = 7

def header_is_estimated(info: int) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def header_carries_body(message_type: MessageType) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class MessageHeader:
    type: MessageType
    info: int
    estimated: bool
    length: int
    @property
    def carries_body(self) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def parse_header(data: bytes) -> MessageHeader: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def decode_frame_text(frame: bytes | str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

class FrameState(StrEnum):
    AWAIT_HEADER = 'await_header'
    AWAIT_BODY = 'await_body'

class FrameDecoder:
    def __init__(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def state(self) -> FrameState: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def reset(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def feed(self, frame: bytes | str) -> list[Message]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
