"""The shipped fixtures are the integration's whole entry into the kit.

``ha-loxone-miniserver`` must not import a test helper by path or copy one: it
installs ``aioloxone`` and gets ``fake_miniserver``.  That only holds while the
plugin is registered as an entry point, the fixtures stay function-scoped, and
``import aioloxone.testing`` stays free of ``pytest`` — all three are easy to
break by accident, so they are tested.
"""

from __future__ import annotations

import pathlib
import subprocess
import sys
from importlib.metadata import entry_points
from typing import TYPE_CHECKING

import aiohttp
import pytest

from aioloxone.testing import SWITCH_STATE_UUID, FakeMiniserver, FakeMiniserverConfig

if TYPE_CHECKING:
    from aioloxone.testing import FakeMiniserverFactory


#: Device ids seen in this module: two tests must never share one fake.
_SEEN: set[int] = set()

#: The module-wide override below proves the fixture is the seam it claims to
#: be: everything here runs against a device that is *not* the default one.
_MARKER_SERIAL = "TEST-OVERRIDE-0007"


@pytest.fixture
def fake_miniserver_config() -> FakeMiniserverConfig:
    """Override the shipped fixture's config for this module."""
    return FakeMiniserverConfig(seed=7, serial=_MARKER_SERIAL, api_version="9.9.9.9")


async def test_the_fixture_serves_the_module_config(fake_miniserver: FakeMiniserver) -> None:
    """``fake_miniserver_config`` is what ``fake_miniserver`` starts with."""
    assert fake_miniserver.config.serial == _MARKER_SERIAL
    async with aiohttp.ClientSession() as session, session.get(f"{fake_miniserver.url}/jdev/cfg/api") as response:
        assert "9.9.9.9" in await response.text()


async def test_the_device_is_a_started_loopback_socket(fake_miniserver: FakeMiniserver) -> None:
    """Started, loopback-only and reachable on both transports. [rule 1]"""
    assert fake_miniserver.url.startswith("http://127.0.0.1:")
    assert fake_miniserver.ws_url.startswith("ws://127.0.0.1:")
    async with aiohttp.ClientSession() as session, session.get(f"{fake_miniserver.url}/jdev/cfg/apiKey") as response:
        assert response.status == 200


async def test_every_test_gets_its_own_device(fake_miniserver: FakeMiniserver) -> None:
    """Function scope: no state travels between two tests."""
    assert id(fake_miniserver) not in _SEEN
    _SEEN.add(id(fake_miniserver))


async def test_every_test_gets_its_own_device_again(fake_miniserver: FakeMiniserver) -> None:
    """The same check as above, one test later — that is the point of the pair."""
    assert id(fake_miniserver) not in _SEEN
    _SEEN.add(id(fake_miniserver))


async def test_the_factory_hands_out_independent_devices(
    fake_miniserver: FakeMiniserver,
    fake_miniserver_factory: FakeMiniserverFactory,
) -> None:
    """A second device is really second: own port, own state store."""
    extra = await fake_miniserver_factory.create()
    assert extra.url != fake_miniserver.url
    extra.push(SWITCH_STATE_UUID, 1.0)
    assert extra.states[SWITCH_STATE_UUID] == 1.0
    assert fake_miniserver.states[SWITCH_STATE_UUID] == 0.0


def test_the_plugin_is_registered_as_a_pytest_entry_point() -> None:
    """``pip install aioloxone`` alone must be enough for the consumer. [design]"""
    names = {entry.name for entry in entry_points(group="pytest11")}
    assert "aioloxone" in names


def test_the_fixtures_are_not_redefined_locally() -> None:
    """The suite uses the shipped plugin, so it tests what the consumer gets."""
    conftest = (pathlib.Path(__file__).parent / "conftest.py").read_text()
    assert "def fake_miniserver" not in conftest
    assert "def fake_miniserver_config" not in conftest


def test_importing_the_test_kit_does_not_import_pytest() -> None:
    """A shipped helper module must not drag the test runner into a venv. [design]

    Checked in a fresh interpreter: inside this session ``pytest`` is of course
    already imported, so the assertion would be worthless here.
    """
    code = "import sys; import aioloxone.testing; print('pytest' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False"


def test_the_default_config_is_fully_synthetic() -> None:
    """No real device data in the defaults a stranger's CI will run. [rule 2]"""
    config = FakeMiniserverConfig()
    assert config.serial.startswith("TEST-")
    assert config.mac_address == "00:00:00:00:00:00"
    assert config.device_name == "FakeMiniserver"
    assert config.seed is None, "the default device is not reproducible unless asked"
