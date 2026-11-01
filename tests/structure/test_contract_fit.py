"""The concrete Structure satisfies the A.2 session contract.

Contract.py keeps a placeholder ``Structure`` Protocol until A.8 ships; this
is the seam test: the parsed model satisfies it (runtime check *and* mypy —
``Snapshot(structure=parse_structure(...))`` must type-check in this file).

Serialisation has two levels: the model's own ``Structure.to_jsonable()``
drops ``raw`` and the index (diagnostics-only, would double every
payload), while ``aioloxone.contract.to_jsonable`` treats every dataclass
uniformly (A.2 design) and therefore serialises the model *including*
``raw`` — snapshots stay complete, the lean view is one method away.
"""

from __future__ import annotations

import json
from typing import assert_type

from aioloxone import contract
from aioloxone.structure import Structure, parse_structure

SWITCH = "63746c3a-0157-9766-ffff-e6720526f6f6000087"


def test_concrete_structure_is_a_contract_structure(fork_structure: Structure) -> None:
    assert isinstance(fork_structure, contract.Structure)
    assert_type(fork_structure.last_modified, str)


def test_snapshot_accepts_the_parsed_structure(fork_document: dict[str, object]) -> None:
    structure = parse_structure(fork_document)
    snapshot = contract.Snapshot(structure=structure, states={})
    assert snapshot.structure is structure


def test_model_to_jsonable_drops_raw_and_index(fork_structure: Structure) -> None:
    payload = fork_structure.to_jsonable()
    assert payload["last_modified"] == fork_structure.last_modified
    assert set(payload) >= {"ms_info", "rooms", "controls", "all_controls"}
    assert "raw" not in payload
    assert "index" not in payload
    switch = payload["controls"][SWITCH]
    assert switch["type"] == "Switch"
    assert switch["room"]["name"]  # resolved nested objects serialise
    assert switch["restrictions"] == {"bits": 0}
    assert payload["ms_info"]["generation"] == "Miniserver (Gen 2)"
    assert payload["message_center"] is not None
    assert payload["weather_server"] is None
    json.dumps(payload)  # plain data all the way down


def test_contract_to_jsonable_keeps_the_model_complete(fork_structure: Structure) -> None:
    payload = contract.to_jsonable(fork_structure)
    assert payload["controls"][SWITCH]["type"] == "Switch"
    assert payload["ms_info"]["generation"] == "Miniserver (Gen 2)"
    assert "raw" in payload  # the uniform dataclass walk keeps the diagnostics copy
    json.dumps(payload)


def test_snapshot_to_jsonable_with_structure(fork_structure: Structure) -> None:
    snapshot = contract.Snapshot(structure=fork_structure, states={})
    payload = contract.to_jsonable(snapshot)
    assert payload["structure"]["operating_modes"] == {}
    assert payload["states"] == {}
    json.dumps(payload)
