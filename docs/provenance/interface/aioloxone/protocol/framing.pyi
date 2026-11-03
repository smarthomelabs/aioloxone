from .messages import Message
from dataclasses import dataclass
from enum import IntEnum, StrEnum

__all__ = ['IDENTIFIER_BYTE', 'HEADER_LENGTH', 'MessageType', 'header_is_estimated', 'header_carries_body', 'MessageHeader', 'parse_header', 'decode_frame_text', 'FrameState', 'FrameDecoder']

IDENTIFIER_BYTE: int
HEADER_LENGTH: int

class MessageType(IntEnum):
    TEXT = 0
    BINARY_FILE = 1
    VALUE_TABLE = 2
    TEXT_TABLE = 3
    DAYTIMER_TABLE = 4
    OUT_OF_SERVICE = 5
    KEEPALIVE = 6
    WEATHER_TABLE = 7

def header_is_estimated(info: int) -> bool: ...
def header_carries_body(message_type: MessageType) -> bool: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class MessageHeader:
    type: MessageType
    info: int
    estimated: bool
    length: int
    @property
    def carries_body(self) -> bool: ...

def parse_header(data: bytes) -> MessageHeader: ...
def decode_frame_text(frame: bytes | str) -> str: ...

class FrameState(StrEnum):
    AWAIT_HEADER = 'await_header'
    AWAIT_BODY = 'await_body'

class FrameDecoder:
    def __init__(self) -> None: ...
    @property
    def state(self) -> FrameState: ...
    def reset(self) -> None: ...
    def feed(self, frame: bytes | str) -> list[Message]: ...
