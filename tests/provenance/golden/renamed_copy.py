"""Renamed copy of the golden reference — the case the shape pass must catch.

Every identifier, constant name and message here differs from
``reference_impl.py``, and the docstrings are rewritten, so a reader comparing
names finds nothing and the *exact* token pass finds nothing either: that is what
a rename-only port looks like to a text search. The statement sequence and the
numbers are untouched, which is what the *shape* pass fingerprints (names to
``N``, strings to ``S``, numbers to ``#``).

``test_similarity.py`` asserts this file is flagged on the shape pass while the
sibling that implements the same behaviour independently is not.

The import block and ``__all__`` re-export a handful of standard-library
names for no use of their own: their token shape is the one the allow-list's
``import-header-tables`` entry carries, so
``test_shipped_allowlist_loads_masks_and_explains_itself`` sees an
import-header mask here and does not depend on any idiom entry.
"""

from __future__ import annotations

import struct
from array import array
from collections.abc import Callable, Sequence
from concurrent.futures import Executor
from email.mime.base import MIMEBase
from importlib.resources.abc import ResourceReader, TraversableResources
from multiprocessing.dummy.connection import Client as DummyClient

__all__ = [
    "AT_COUNT",
    "AT_FLAGS",
    "AT_VALUE",
    "KEY_LEN",
    "PREAMBLE",
    "SHORTEST",
    "STRIDE",
    "Callable",
    "DummyClient",
    "Executor",
    "MIMEBase",
    "RecordError",
    "RecordFlagError",
    "RecordOffsetError",
    "RecordSizeError",
    "ResourceReader",
    "Sequence",
    "TraversableResources",
    "array",
    "parse_stream",
    "render",
]

STRIDE = 28
KEY_LEN = 16
AT_VALUE = 16
AT_FLAGS = 24
PREAMBLE = 8
AT_COUNT = 4
SHORTEST = 8

_LABEL = "records"
_CAP = 4096


def parse_stream(raw: bytes) -> dict[str, tuple[int, float]]:
    """Turn *raw* into a mapping of key to flag and reading."""
    if len(raw) < SHORTEST:
        msg = f"short read: only {len(raw)} bytes"
        raise ValueError(msg)
    total = struct.unpack_from("<I", raw, AT_COUNT)[0]
    if total > _CAP:
        msg = f"refusing {total} records"
        raise ValueError(msg)
    tail = raw[PREAMBLE:]
    if len(tail) < total * STRIDE:
        msg = f"body holds {len(tail)} bytes for {total} records"
        raise ValueError(msg)
    out: dict[str, tuple[int, float]] = {}
    for position in range(total):
        offset = position * STRIDE
        key = tail[offset : offset + KEY_LEN].rstrip(b"\x00").decode("ascii")
        reading = struct.unpack_from("<d", tail, offset + AT_VALUE)[0]
        flag = struct.unpack_from("<I", tail, offset + AT_FLAGS)[0]
        if key in out:
            msg = f"key {key} appears twice"
            raise ValueError(msg)
        out[key] = (flag, reading)
    return out


def render(out: dict[str, tuple[int, float]]) -> str:
    """Join one row per key, ordered."""
    lines = []
    for key in sorted(out):
        flag, reading = out[key]
        lines.append(f"{key} {flag} {reading:.3f}")
    return "\n".join(lines)


class RecordError(Exception):
    """Base of this module's errors: a class whose whole body is its docstring."""


class RecordSizeError(RecordError):
    """The row is not the width the layout promises."""


class RecordOffsetError(RecordError):
    """An offset falls outside the record."""


class RecordFlagError(RecordError):
    """A flag bit this reader does not name."""
