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

def raw_number(value: object) -> float | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def raw_bool(value: object) -> bool | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def bits_of(value: object) -> int | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
