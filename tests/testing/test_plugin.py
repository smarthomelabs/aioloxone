"""The pytest plugin and its pairing (``docs/spec/testing.md`` §7, owner decision N1).

§7.1: the ``pytest11`` entry point ``aioloxone`` ships the fixtures
``fake_miniserver``, ``fake_miniserver_config`` and ``fake_miniserver_factory``.
§7.2: this repository's own suite loads the plugin from the root conftest and
switches the entry point off with ``-p no:aioloxone`` — both halves together,
or the shipped kit's coverage silently reads zero; the meta-test below fails
when only one half is present. §1.2: importing the package imports no pytest.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from aioloxone.testing import FakeMiniserver, FakeMiniserverConfig, FakeMiniserverFactory

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def fake_miniserver_config() -> FakeMiniserverConfig:
    """Steer this module's ``fake_miniserver`` (the documented override, §7.1)."""
    return FakeMiniserverConfig(seed=7, device_name="Plugin Steered")


async def test_fake_miniserver_is_running_with_the_steered_config(fake_miniserver: FakeMiniserver) -> None:
    assert fake_miniserver.config.device_name == "Plugin Steered"
    assert fake_miniserver.url.startswith("http://127.0.0.1:")
    assert fake_miniserver.ws_url.endswith("/ws/rfc6455")


async def test_fake_miniserver_factory_builds_more_devices(fake_miniserver_factory: FakeMiniserverFactory) -> None:
    first = await fake_miniserver_factory(FakeMiniserverConfig(seed=1))
    second = await fake_miniserver_factory.create(FakeMiniserverConfig(seed=2))
    assert first.url != second.url
    await fake_miniserver_factory.stop(second)


def _pyproject() -> dict[str, object]:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_the_entry_point_is_registered() -> None:
    project = _pyproject()["project"]
    assert isinstance(project, dict)
    assert project["entry-points"]["pytest11"] == {"aioloxone": "aioloxone.testing.pytest_plugin"}


def test_the_plugin_pairing_keeps_both_halves() -> None:
    """§7.2: the root conftest declares the plugin **and** the addopts switch the entry point off."""
    tree = ast.parse((ROOT / "conftest.py").read_text(encoding="utf-8"))
    declared = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "pytest_plugins" for t in node.targets)
    ]
    assert len(declared) == 1
    assert ast.literal_eval(declared[0]) == ["aioloxone.testing.pytest_plugin"]
    tool = _pyproject()["tool"]
    assert isinstance(tool, dict)
    addopts = tool["pytest"]["ini_options"]["addopts"]
    assert "-p no:aioloxone" in addopts


def test_importing_the_kit_imports_no_pytest() -> None:
    """§1.2: only the plugin module imports pytest."""
    code = (
        "import sys, aioloxone.testing, aioloxone.testing.server; "
        "assert 'pytest' not in sys.modules, 'pytest imported'; "
        "assert 'aioloxone.testing.pytest_plugin' not in sys.modules"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT / "src"), env.get("PYTHONPATH")]))
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=False)
    assert result.returncode == 0, result.stderr


def test_the_plugin_exports_its_fixture_names() -> None:
    from aioloxone.testing import pytest_plugin

    assert set(pytest_plugin.__all__) == {
        "FakeMiniserverFactory",
        "fake_miniserver",
        "fake_miniserver_config",
        "fake_miniserver_factory",
    }
