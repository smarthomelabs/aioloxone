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

from datetime import datetime
from typing import Final

__all__ = ['LOXONE_EPOCH_SECONDS', 'MINIMUM_SUPPORTED_FIRMWARE', 'software_version_string', 'parse_firmware_version', 'meets_minimum_firmware', 'loxone_timestamp']

LOXONE_EPOCH_SECONDS: Final[int] = 0
MINIMUM_SUPPORTED_FIRMWARE: Final[tuple[int, ...]] = ()

def software_version_string(version: object) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def parse_firmware_version(version: object) -> tuple[int, ...] | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def meets_minimum_firmware(version: object, minimum: tuple[int, ...] = ...) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def loxone_timestamp(value: object) -> datetime | None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
