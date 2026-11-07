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

from datetime import datetime, tzinfo

__all__ = ['EPOCH_2009_UTC', 'loxone_time_from_2009_epoch', 'loxone_time_to_2009_epoch', 'from_loxone_utc', 'from_loxone_local', 'from_unix', 'from_unix_ms']

EPOCH_2009_UTC: Incomplete = None

def loxone_time_from_2009_epoch(seconds: int) -> datetime: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def loxone_time_to_2009_epoch(moment: datetime) -> int: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
from_loxone_utc = loxone_time_from_2009_epoch

def from_loxone_local(seconds: int, tz: tzinfo) -> datetime: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def from_unix(seconds: float) -> datetime: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def from_unix_ms(milliseconds: float) -> datetime: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
