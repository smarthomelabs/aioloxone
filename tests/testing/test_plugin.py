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
from collections.abc import AsyncIterator
from pathlib import Path
from typing import ClassVar, Final

import aiohttp
import pytest

from aioloxone.testing import FakeMiniserver, FakeMiniserverConfig, FakeMiniserverFactory, MiniserverHarness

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
        "client_session",
        "fake_miniserver",
        "fake_miniserver_config",
        "fake_miniserver_factory",
        "miniserver_harness",
    }


# -- the integration harness (§8) -----------------------------------------------------------


def test_every_section_8_4_name_imports() -> None:
    """Testing §10: one test imports every name of the §8.4 table — a rename fails here."""
    from aioloxone.testing import (
        DEFAULT_ICON_UUID,
        FakeMiniserver,
        Fault,
        MiniserverHarness,
        SentCommand,
        run_harness,
    )
    from aioloxone.testing.pytest_plugin import (
        fake_miniserver,
        fake_miniserver_config,
        fake_miniserver_factory,
        miniserver_harness,
    )

    assert {fake_miniserver, fake_miniserver_config, fake_miniserver_factory, miniserver_harness}
    assert {FakeMiniserver, SentCommand, DEFAULT_ICON_UUID, run_harness}
    for member in ("DROP_TCP", "STALL", "CLOSE_4003", "CLOSE_4004", "CLOSE_4005", "CLOSE_4006", "CLOSE_4007"):
        assert member in Fault.__members__
    assert {"CLOSE_4008", "CLOSE_CODE"} <= set(Fault.__members__)
    for attribute in ("setup", "push", "push_text", "feed", "echo", "inject", "clear_faults", "sent"):
        assert hasattr(MiniserverHarness, attribute)


async def test_the_harness_fixture_is_set_up_and_steerable(miniserver_harness: MiniserverHarness) -> None:
    """§8.2: events flowing and commands recorded, not sockets."""
    from aioloxone.contract import Command, ConnectionState, VerifySpec
    from aioloxone.testing import SWITCH_ACTION_UUID, SWITCH_STATE_UUID

    harness = miniserver_harness
    assert harness.session.state is ConnectionState.CONNECTED
    assert harness.fake.config.device_name == "Plugin Steered"  # this module's fake_miniserver_config
    harness.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID, 1.0)
    verify = VerifySpec(state_uuid=SWITCH_STATE_UUID, predicate="== 1", timeout=2.0)
    result = await harness.session.command(Command(uuid=SWITCH_ACTION_UUID, action="on", verify=verify))
    assert result.verified is True
    assert harness.sent[-1].route == "jdev/sps/io"
    assert isinstance(harness.sent, tuple)  # a read-only view (§5.1)


async def test_the_harness_steers_states_and_faults_through_the_client() -> None:
    import asyncio

    import aiohttp

    from aioloxone.contract import StateValue, TextStateEvent
    from aioloxone.errors import LoxoneConnectionError
    from aioloxone.testing import INFO_STATE_UUID, TEXT_STATE_UUID, Fault, run_harness

    async with aiohttp.ClientSession() as session, run_harness(client_session=session) as harness:
        values: list[StateValue] = []
        texts: list[object] = []
        harness.session.subscribe(INFO_STATE_UUID, values.append)
        harness.session.subscribe_events(
            lambda event: texts.append(event) if isinstance(event, TextStateEvent) else None
        )
        await harness.setup()
        harness.feed(INFO_STATE_UUID, 9.0)  # no broadcast
        harness.push(INFO_STATE_UUID, 3.0)
        harness.push_text(TEXT_STATE_UUID, "hello", icon_uuid="0f1e5a17-7002-4a01-a1b2c3d4e5f67002")
        for _ in range(200):
            if values[-1:] and values[-1].value == 3.0 and texts:
                break
            await asyncio.sleep(0.01)
        assert values[-1].value == 3.0
        assert all(value.value != 9.0 for value in values)
        assert any(getattr(event, "text", None) == "hello" for event in texts)
        harness.inject(Fault.NO_REPLIES)
        harness.clear_faults()
        harness.inject(Fault.CLOSE_4007)
        ended = await asyncio.wait_for(harness.session.wait_ended(), 5)
        assert isinstance(ended, LoxoneConnectionError)
        assert ended.close_code == 4007
    assert session.closed  # closed by our own ``async with``, not by the harness


async def test_run_harness_owns_teardown_and_never_closes_the_callers_session() -> None:
    import asyncio

    import aiohttp

    from aioloxone.contract import ConnectionState
    from aioloxone.testing import FakeMiniserver, FakeMiniserverConfig, run_harness

    baseline = len(asyncio.all_tasks())
    async with aiohttp.ClientSession() as session:
        async with run_harness(client_session=session, config=FakeMiniserverConfig(seed=3)) as harness:
            await harness.setup()
            built = harness.fake
        assert harness.session.state is ConnectionState.CLOSED
        assert built.connections == 0
        with pytest.raises(RuntimeError, match="not running"):
            _ = built.url  # the harness stopped the device it built
        assert not session.closed
        mine = FakeMiniserver(FakeMiniserverConfig(seed=4))
        await mine.start()
        async with run_harness(client_session=session, fake=mine) as harness:
            assert harness.fake is mine
            await harness.setup()
        assert mine.url  # a running device the caller brought stays the caller's
        await mine.stop()
        stopped = FakeMiniserver(FakeMiniserverConfig(seed=5))
        async with run_harness(client_session=session, fake=stopped) as harness:
            await harness.setup()
        with pytest.raises(RuntimeError, match="not running"):
            _ = stopped.url  # started by the harness, so stopped by it
        with pytest.raises(ValueError, match="never both"):
            async with run_harness(client_session=session, fake=mine, config=FakeMiniserverConfig()):
                pass
    await asyncio.sleep(0.05)
    assert len(asyncio.all_tasks()) <= baseline


async def test_the_harness_logs_in_as_the_devices_configured_user() -> None:
    import aiohttp

    from aioloxone.testing import FakeMiniserverConfig, UserAccount, run_harness

    users = {"second user": UserAccount(password="other")}
    config = FakeMiniserverConfig(seed=6, users=users, username="second user")
    async with aiohttp.ClientSession() as session, run_harness(client_session=session, config=config) as harness:
        await harness.setup()
        assert harness.sent[-1].user == "second user"
    # A username without an account falls back to ``credential``: the client is built, nothing is sent.
    lonely = FakeMiniserverConfig(seed=7, users=users, username="nobody")
    async with aiohttp.ClientSession() as session, run_harness(client_session=session, config=lonely) as harness:
        assert harness.sent == ()


# -- §8.5 / §8.6 guards ---------------------------------------------------------------------


def test_the_fake_never_imports_the_client() -> None:
    """§8.5: importing ``aioloxone.testing.server`` in a fresh interpreter leaves the transport out."""
    code = (
        "import sys, aioloxone.testing.server; "
        "assert 'aioloxone.transport' not in sys.modules, sorted(m for m in sys.modules if 'transport' in m)"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT / "src"), env.get("PYTHONPATH")]))
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=False)
    assert result.returncode == 0, result.stderr


#: The CLI is an application, not library code: it has no caller to borrow a
#: session from (WP-A.15). This second carve-out awaits the owner's ruling on
#: testing §8.6 / AGENTS.md rule 5; until then it is pinned to one function.
_CLI_APPLICATION: Final = ROOT / "src" / "aioloxone" / "cli" / "__init__.py"


def test_client_session_is_created_exactly_once_in_src() -> None:
    """§8.6: the text ``ClientSession(`` occurs once in ``src/``, in the plugin's ``client_session`` fixture."""
    hits = [
        (path, number, line)
        for path in sorted((ROOT / "src").rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if "ClientSession(" in line and path != _CLI_APPLICATION
    ]
    assert len(hits) == 1, hits
    path, number, _ = hits[0]
    assert path == ROOT / "src" / "aioloxone" / "testing" / "pytest_plugin.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    owner = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.lineno <= number <= (node.end_lineno or node.lineno)
    )
    assert owner.name == "client_session"


def test_the_cli_application_creates_its_session_in_one_function_only() -> None:
    """The CLI's one session (WP-A.15, pending an owner ruling on §8.6): only in ``_http``."""
    text = _CLI_APPLICATION.read_text(encoding="utf-8")
    numbers = [number for number, line in enumerate(text.splitlines(), start=1) if "ClientSession(" in line]
    assert len(numbers) == 1, numbers
    owner = next(
        node
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.AsyncFunctionDef) and node.lineno <= numbers[0] <= (node.end_lineno or node.lineno)
    )
    assert owner.name == "_http"


async def test_the_plugin_client_session_is_open_during_the_test(client_session: aiohttp.ClientSession) -> None:
    assert isinstance(client_session, aiohttp.ClientSession)
    assert not client_session.closed


class TestAConsumerOverridesClientSession:
    """§8.6: a consumer's own ``client_session`` reaches the harness, and the kit never closes it."""

    sessions: ClassVar[list[aiohttp.ClientSession]] = []

    @pytest.fixture
    async def client_session(self) -> AsyncIterator[aiohttp.ClientSession]:
        session = aiohttp.ClientSession()
        self.sessions.append(session)
        yield session
        assert not session.closed  # the harness and its fixture left it alone
        await session.close()

    async def test_the_harness_uses_the_consumers_session(self, miniserver_harness: MiniserverHarness) -> None:
        assert len(self.sessions) == 1
        assert miniserver_harness.session.state.value == "connected"


def test_the_package_names_only_what_it_exports() -> None:
    import aioloxone.testing as kit

    assert kit.run_harness is __import__("aioloxone.testing.harness", fromlist=["run_harness"]).run_harness
    with pytest.raises(AttributeError, match="no attribute"):
        _ = kit.not_a_kit_name
