# ruff: noqa: INP001 - standalone script outside the installed package
"""Measure synthetic hot paths offline with uv run --frozen python scripts/bench/run_bench.py."""

from __future__ import annotations

import asyncio
import cProfile
import gc
import json
import math
import pstats
import statistics
import tracemalloc
from functools import partial
from pathlib import Path
from time import perf_counter_ns
from typing import TYPE_CHECKING
from unittest.mock import NonCallableMock

from aioloxone import MiniserverClient
from aioloxone.protocol import tables
from aioloxone.protocol.messages import ValueTable
from aioloxone.structure import Structure, parse_structure

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from aioloxone.contract import StateValue

VECTORS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors"
TABLE_SIZES = (1, 100, 2_000, 20_000)
CONTROL_SIZES = (50, 500, 5_000)
DISPATCH_SIZE = 1_000
REPETITIONS = 21

type Operation = Callable[[], Sequence[object] | Structure | int]


def _records() -> dict[str, bytes]:
    """Take one complete record per type from protocol §5 [D] vectors."""
    cases = json.loads((VECTORS / "tables.json").read_bytes())["cases"]
    bodies = {case["id"]: bytes.fromhex(case["given"]["body_hex"]) for case in cases}
    return {
        "value": bodies["value-uuid-printable-844-16"],
        # The last record has a 36-byte header, seven UTF-8 bytes and a pad byte [D §5.2].
        "text": bodies["text-padding-cases-0-5-7"][-44:],
        "daytimer": bodies["daytimer-two-entries"],
        "weather": bodies["weather-two-entries-68-byte"],
    }


def _body(record: bytes, size: int) -> bytes:
    """Vary the first UUID field [D protocol §4.1] across one table."""
    tail = record[4:]
    return b"".join(i.to_bytes(4, "little") + tail for i in range(1, size + 1))


def _document(size: int) -> bytes:
    """Expand SP-16's resolved Switch with two state bindings [D inputs §Switch]."""
    cases = json.loads((VECTORS / "structure-parse.json").read_bytes())["cases"]
    doc = next(case["given"]["document"] for case in cases if case["id"] == "SP-16-room-resolved-and-dangling")
    template = next(iter(doc["controls"].values()))
    controls = {}
    for i in range(1, size + 1):
        key = f"{i:08x}-2222-3333-4444555555555555"
        controls[key] = {
            **template,
            "name": f"Switch {i}",
            "uuidAction": key,
            "states": {
                "active": f"{i:08x}-2222-3333-4444555555555556",
                "lockedOn": f"{i:08x}-2222-3333-4444555555555557",
            },
        }
    return json.dumps({"rooms": doc["rooms"], "controls": controls}, separators=(",", ":")).encode()


def _dispatch(runner: asyncio.Runner, table: ValueTable, subscribers: int) -> Operation:
    """Exercise the session dispatcher with no connection [P transport §4.4]."""
    client = MiniserverClient(NonCallableMock(), "", user="", password="")
    client._delivering = True  # noqa: SLF001 - arm delivery without a network handshake
    calls = 0

    def receive(_: StateValue) -> None:
        nonlocal calls
        calls += 1

    for _ in range(subscribers):
        client.subscribe(table.entries[0].uuid, receive)

    async def deliver() -> int:
        nonlocal calls
        calls = 0
        await client._apply_table_now(table)  # noqa: SLF001 - inject a decoded table
        await client._barrier()  # noqa: SLF001 - include all callbacks
        if calls != subscribers * len(table.entries):
            message = f"unexpected callback count: {calls}"
            raise RuntimeError(message)
        return calls

    return lambda: runner.run(deliver())


def _cases(runner: asyncio.Runner) -> Iterator[tuple[str, int, Operation, bool]]:
    records = _records()
    for name, decode in (
        ("value", tables.decode_value_table),
        ("text", tables.decode_text_table),
        ("daytimer", tables.decode_daytimer_table),
        ("weather", tables.decode_weather_table),
    ):
        for size in TABLE_SIZES:
            yield name, size, partial(decode, _body(records[name], size)), size == max(TABLE_SIZES)
    for count in CONTROL_SIZES:
        yield "structure", count, partial(parse_structure, _document(count)), count == max(CONTROL_SIZES)
    table = ValueTable(entries=tuple(tables.decode_value_table(records["value"] * DISPATCH_SIZE)))
    for subscribers in (1, 50):
        yield f"dispatch ({subscribers})", DISPATCH_SIZE, _dispatch(runner, table, subscribers), False


def _warm_up(operation: Operation, size: int) -> None:
    result = operation()
    if isinstance(result, int):
        return  # Dispatch verifies the callback count on each run.
    if len(result.controls if isinstance(result, Structure) else result) != size:
        message = f"expected {size} results"
        raise RuntimeError(message)


def _sample(operation: Operation) -> int:
    start = perf_counter_ns()
    result = operation()
    elapsed = perf_counter_ns() - start
    del result
    return elapsed


def _peak(operation: Operation) -> int:
    gc.collect()
    tracemalloc.start()
    try:
        operation()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def main() -> None:
    """Print timings, peak allocations and cumulative profiles for the two highest medians."""
    print("| Path | Items | N | Median (ms) | p95 (ms) | Median (µs/item) | Peak (MiB) |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    ranked = []
    with asyncio.Runner() as runner:
        for name, size, operation, trace in _cases(runner):
            _warm_up(operation, size)
            samples = sorted(_sample(operation) for _ in range(REPETITIONS))
            median = statistics.median(samples)
            p95 = samples[math.ceil(0.95 * len(samples)) - 1]
            peak = f"{_peak(operation) / 2**20:.2f}" if trace else "—"
            print(
                f"| {name} | {size} | {REPETITIONS} | {median / 1e6:.6f} | {p95 / 1e6:.6f} |"
                f" {median / size / 1e3:.3f} | {peak} |"
            )
            ranked.append((median, name, size, operation))

        for _, name, size, operation in sorted(ranked, key=lambda row: row[0], reverse=True)[:2]:
            print(f"\n### {name} ({size})\n\n```text")
            profile = cProfile.Profile()
            profile.runcall(operation)
            pstats.Stats(profile).strip_dirs().sort_stats("cumulative").print_stats(10)
            print("```")


if __name__ == "__main__":
    main()
