from aioloxone.contract import OutOfService as OutOfService
from aioloxone.protocol.tables import DaytimerTableEntry, StateEntry, TextEntry, WeatherTableEntry
from dataclasses import dataclass, field
from typing import Any

__all__ = ['OutOfService', 'TextReply', 'BinaryFile', 'ValueTable', 'TextTable', 'DaytimerTable', 'WeatherTable', 'KeepaliveReply', 'Message', 'to_contract_events', 'expected_events']

@dataclass(frozen=True, slots=True, kw_only=True)
class TextReply:
    text: str

@dataclass(frozen=True, slots=True, kw_only=True)
class BinaryFile:
    data: bytes = field(default=b'', repr=False)

@dataclass(frozen=True, slots=True, kw_only=True)
class ValueTable:
    entries: tuple[StateEntry, ...]

@dataclass(frozen=True, slots=True, kw_only=True)
class TextTable:
    entries: tuple[TextEntry, ...]

@dataclass(frozen=True, slots=True, kw_only=True)
class DaytimerTable:
    entries: tuple[DaytimerTableEntry, ...]

@dataclass(frozen=True, slots=True, kw_only=True)
class WeatherTable:
    entries: tuple[WeatherTableEntry, ...]

@dataclass(frozen=True, slots=True, kw_only=True)
class KeepaliveReply: ...
type Message = TextReply | BinaryFile | ValueTable | TextTable | DaytimerTable | WeatherTable | OutOfService | KeepaliveReply

def to_contract_events(message: Message) -> tuple[object, ...]: ...
def expected_events(message: Message) -> list[dict[str, Any]]: ...
