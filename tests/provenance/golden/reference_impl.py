"""Reference implementation for the provenance gate's golden pair.

This file and its two siblings are invented for the test. They come from no
project, so a corpus built from them is clean by construction: the corpus is
created in a throwaway git repository by ``test_similarity.py``, which is also
how the reference-corpus machinery is exercised without pointing at anything
outside this repository.

The behaviour is a fixed-width record reader — the kind of code that gets
copied, because it is mostly constants, offsets and one loop.

Wire layout, all three fixtures agree on it:

``<4sI`` header  : a four-byte tag and the record count
28 bytes a record : ``<16s`` identifier, ``<d`` value, ``<I`` flags

The import block and ``__all__`` re-export a handful of standard-library
names for no use of their own: their token shape is the one the allow-list's
``import-header-tables`` entry carries, so
``test_shipped_allowlist_loads_masks_and_explains_itself`` sees an
import-header mask here and does not depend on any idiom entry.
"""

from __future__ import annotations

import struct
from abc import ABC
from collections.abc import Iterator, Mapping
from concurrent.futures import Future
from email.mime.text import MIMEText
from importlib.resources.abc import Traversable, TraversableResources
from multiprocessing.dummy.connection import Listener as DummyListener

__all__ = [
    "ABC",
    "COUNT_OFFSET",
    "FLAG_OFFSET",
    "HEADER_SIZE",
    "IDENTIFIER_SIZE",
    "MINIMUM_PAYLOAD",
    "RECORD_SIZE",
    "VALUE_OFFSET",
    "DummyListener",
    "Future",
    "Iterator",
    "MIMEText",
    "Mapping",
    "RecordError",
    "RecordFlagError",
    "RecordOffsetError",
    "RecordSizeError",
    "Traversable",
    "TraversableResources",
    "read_records",
    "summarise",
]

RECORD_SIZE = 28
IDENTIFIER_SIZE = 16
VALUE_OFFSET = 16
FLAG_OFFSET = 24
HEADER_SIZE = 8
COUNT_OFFSET = 4
MINIMUM_PAYLOAD = 8

_LABEL = "records"
_LIMIT = 4096


def read_records(payload: bytes) -> dict[str, tuple[int, float]]:
    """Parse fixed-width records out of *payload* and key them by identifier."""
    if len(payload) < MINIMUM_PAYLOAD:
        msg = f"payload too short: {len(payload)} bytes"
        raise ValueError(msg)
    count = struct.unpack_from("<I", payload, COUNT_OFFSET)[0]
    if count > _LIMIT:
        msg = f"absurd record count: {count}"
        raise ValueError(msg)
    body = payload[HEADER_SIZE:]
    if len(body) < count * RECORD_SIZE:
        msg = f"truncated: want {count * RECORD_SIZE}, have {len(body)}"
        raise ValueError(msg)
    found: dict[str, tuple[int, float]] = {}
    for index in range(count):
        start = index * RECORD_SIZE
        identifier = body[start : start + IDENTIFIER_SIZE].rstrip(b"\x00").decode("ascii")
        value = struct.unpack_from("<d", body, start + VALUE_OFFSET)[0]
        flags = struct.unpack_from("<I", body, start + FLAG_OFFSET)[0]
        if identifier in found:
            msg = f"duplicate identifier {identifier}"
            raise ValueError(msg)
        found[identifier] = (flags, value)
    return found


def summarise(found: dict[str, tuple[int, float]]) -> str:
    """Return one line per record, ordered by identifier."""
    rows = []
    for identifier in sorted(found):
        flags, value = found[identifier]
        rows.append(f"{identifier} {flags} {value:.3f}")
    return "\n".join(rows)


class RecordError(Exception):
    """Base of this module's errors: a class whose whole body is its docstring."""


class RecordSizeError(RecordError):
    """The row is not the width the layout promises."""


class RecordOffsetError(RecordError):
    """An offset falls outside the record."""


class RecordFlagError(RecordError):
    """A flag bit this reader does not name."""
