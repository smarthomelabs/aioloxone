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

Message: object = None  # stub placeholder: snapshot references it but binds nothing (WP-H.2)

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

def to_contract_events(message: Message) -> tuple[object, ...]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def expected_events(message: Message) -> list[dict[str, Any]]: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
