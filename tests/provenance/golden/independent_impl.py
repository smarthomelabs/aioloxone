"""Independent implementation of the same behaviour — the case the gate must pass.

Same record format, same results, same error cases as ``reference_impl.py``,
written without it in sight: the header and the row are compiled ``struct.Struct``
objects, the body is cut into slices before anything is decoded, the rows are
unpacked in a comprehension and the duplicate check runs over the collected keys
instead of inside the loop.

Two people who read one document and write this file should not produce each
other's token sequence, and the gate must not claim otherwise. ``test_similarity``
asserts all three fixtures agree on the same bytes, so this file cannot pass the
gate by being broken.
"""

from __future__ import annotations

from struct import Struct

HEADER = Struct("<4sI")
ROW = Struct("<16sdI")
MAX_ROWS = 4096


def _slices(body: bytes, width: int) -> list[bytes]:
    """Cut *body* into consecutive slices of *width* bytes; the last may be short."""
    return [body[begin : begin + width] for begin in range(0, len(body), width)]


def read_table(blob: bytes) -> dict[str, tuple[int, float]]:
    """Decode a header plus 28-byte rows into ``identifier -> (flags, value)``."""
    if len(blob) < HEADER.size:
        msg = "need at least a header"
        raise ValueError(msg)
    _, count = HEADER.unpack_from(blob)
    if count > MAX_ROWS:
        msg = f"{count} rows is past the {MAX_ROWS} ceiling"
        raise ValueError(msg)
    pieces = _slices(blob[HEADER.size :], ROW.size)
    if len(pieces) < count:
        msg = f"{len(pieces)} slice(s) for {count} row(s)"
        raise ValueError(msg)
    rows = [ROW.unpack_from(piece) for piece in pieces[:count]]
    keys = [raw.rstrip(b"\x00").decode("ascii") for raw, _, _ in rows]
    if len({*keys}) != len(keys):
        msg = "two rows share an identifier"
        raise ValueError(msg)
    return {
        key: (flags, value)
        for key, (flags, value) in zip(keys, ((flags, value) for _, value, flags in rows), strict=True)
    }


def report(rows: dict[str, tuple[int, float]]) -> str:
    """Render ``identifier flags value`` lines, sorted by identifier."""
    return "\n".join(f"{key} {flags} {value:.3f}" for key, (flags, value) in sorted(rows.items()))
