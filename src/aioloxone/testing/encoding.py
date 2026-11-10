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

from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.tables import DaytimerTableEntry, StateEntry, TextEntry, WeatherTableEntry
from collections.abc import Iterable

__all__ = ['uuid_to_bytes_le', 'encode_header', 'encode_value_table', 'encode_text_table', 'encode_daytimer_table', 'encode_weather_table']

def uuid_to_bytes_le(value: str) -> bytes: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def encode_header(message_type: MessageType, payload: bytes, *, estimated: bool = False, declare: int | None = None) -> bytes: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def encode_value_table(entries: Iterable[StateEntry]) -> bytes: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def encode_text_table(entries: Iterable[TextEntry]) -> bytes: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def encode_daytimer_table(entries: Iterable[DaytimerTableEntry]) -> bytes: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def encode_weather_table(entries: Iterable[WeatherTableEntry]) -> bytes: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
