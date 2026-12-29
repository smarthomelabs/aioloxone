"""Check the offline benchmark without asserting machine-specific timings."""

# ruff: noqa: SLF001 - exercise the standalone script's input builders
from importlib import import_module
from pathlib import Path
from types import ModuleType

import pytest

from aioloxone.controls.inputs import Switch
from aioloxone.protocol import tables
from aioloxone.structure import parse_structure


@pytest.fixture
def bench(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts" / "bench"))
    return import_module("run_bench")


def test_synthetic_inputs(bench: ModuleType) -> None:
    bodies = bench._records()
    values = tables.decode_value_table(bench._body(bodies["value"], 3))
    assert [entry.value for entry in values] == [10.0] * 3
    assert len({entry.uuid for entry in values}) == 3
    assert [entry.text for entry in tables.decode_text_table(bench._body(bodies["text"], 3))] == ["Grüße"] * 3
    assert [len(entry.timers) for entry in tables.decode_daytimer_table(bench._body(bodies["daytimer"], 3))] == [2] * 3
    assert [len(entry.forecasts) for entry in tables.decode_weather_table(bench._body(bodies["weather"], 3))] == [2] * 3
    controls = parse_structure(bench._document(3)).controls
    assert len(controls) == 3
    assert all(isinstance(item, Switch) and item.room is not None for item in controls.values())
    assert len({item.states["active"] for item in controls.values()}) == 3


def test_benchmark_output(
    bench: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(bench, "TABLE_SIZES", (1, 3))
    monkeypatch.setattr(bench, "CONTROL_SIZES", (2,))
    monkeypatch.setattr(bench, "DISPATCH_SIZE", 4)
    bench.main()
    output = capsys.readouterr().out
    rows = [line.split(" | ") for line in output.splitlines() if line.startswith("| ")][1:]
    assert len(rows) == 11
    assert sum(row[-1] != "— |" for row in rows) == 5
    assert [row[0] for row in rows[-2:]] == ["| dispatch (1)", "| dispatch (50)"]
    assert output.count("Ordered by: cumulative time") == 2
