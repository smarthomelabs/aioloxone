"""A synthetic house with personal fields and NFC codes, served by the fake Miniserver.

Every value below is invented for these tests: no real structure, serial,
address, name or code (``AGENTS.md`` rule 2). The NFC values are what the
CLI must never print and the recorder must never write.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from aioloxone.structure import Structure, parse_structure
from aioloxone.testing import FakeMiniserver, FakeMiniserverConfig

HOUSE = Path(__file__).parent.parent / "fixtures" / "structure" / "synthetic-house.json"

SERIAL = "504F94C0FFEE"
NFC_UUID = "aa07525c-0d31-908a-2d2e8a7793a22f69"
NFC_CODE = "975310"
NFC_TAG = "04A1B2C3D4E5"
PERSONAL: dict[str, str] = {
    "serial_nr": SERIAL,
    "project_name": "Villa Synthetica",
    "location": "Synthstraat 7, 9999 Nergens",
    "ms_name": "Synthserver Kelder",
    "user": "alice-synthetica",
    "room": "Keuken Synthetica",
    "category": "Verlichting Synthetica",
    "local_url": "http://10.77.0.42",
    "cat_title": "Zones Synthetica",
    "room_title": "Ruimtes Synthetica",
}


def house() -> dict[str, Any]:
    """The shipped synthetic house with synthetic personal fields on top."""
    document: dict[str, Any] = json.loads(HOUSE.read_text(encoding="utf-8"))
    info = document["msInfo"]
    info.update(
        {
            "serialNr": SERIAL,
            "projectName": PERSONAL["project_name"],
            "location": PERSONAL["location"],
            "msName": PERSONAL["ms_name"],
            "localUrl": PERSONAL["local_url"],
            "catTitle": PERSONAL["cat_title"],
            "roomTitle": PERSONAL["room_title"],
        }
    )
    info["currentUser"]["name"] = PERSONAL["user"]
    room = next(iter(document["rooms"]))
    document["rooms"][room]["name"] = PERSONAL["room"]
    cat = next(iter(document["cats"]))
    document["cats"][cat]["name"] = PERSONAL["category"]
    return document


def nfc_state(name: str) -> str:
    state: str = house()["controls"][NFC_UUID]["states"][name]
    return state


def personal_strings() -> list[str]:
    """Every synthetic personal value and credential: none may reach a written file or an output."""
    return [*PERSONAL.values(), NFC_CODE, NFC_TAG, "10.77.0.42"]


def house_states() -> dict[str, float | str]:
    """Initial values: a few numbers, a text with a room name, and the NFC credential states."""
    document = house()
    states: dict[str, float | str] = {}
    for control in document["controls"].values():
        for name, uuid in control.get("states", {}).items():
            if isinstance(uuid, str):
                states[uuid] = 1.0 if name not in {"lastcode", "lasttag"} else ""
    states[nfc_state("lastcode")] = NFC_CODE
    states[nfc_state("lasttag")] = NFC_TAG
    return states


@pytest.fixture
def structure() -> Structure:
    return parse_structure(house())


@pytest.fixture
async def house_fake() -> AsyncIterator[FakeMiniserver]:
    """The fake Miniserver serving the synthetic house on loopback."""
    fake = FakeMiniserver(
        FakeMiniserverConfig(
            structure=house(),
            states=house_states(),
            serial=SERIAL,
            device_name=PERSONAL["ms_name"],
            seed=11,
        )
    )
    await fake.start()
    try:
        yield fake
    finally:
        await fake.stop()


def cli_args(fake: FakeMiniserver, command: str, *extra: str) -> list[str]:
    """The arguments for one subcommand against ``fake`` (plain HTTP, the fake's user)."""
    port = fake.url.rsplit(":", 1)[1]
    return [command, "--host", "127.0.0.1", "--port", port, "--username", fake.config.username, "--no-tls", *extra]
