"""The pytest plugin and its pairing (``docs/spec/testing.md`` §7, owner decision N1).

§7.1: the fixtures are opt-in. The distribution declares no ``pytest11`` entry
point (finding L-M19, WP-P.9): installing ``aioloxone`` adds nothing to anyone
else's pytest run, and a consumer names
``aioloxone.testing.pytest_plugin`` in its own ``conftest.py`` to get
``fake_miniserver``, ``fake_miniserver_config``, ``fake_miniserver_factory``,
``miniserver_client_session`` and ``miniserver_harness``.
§7.2: this repository's own suite loads the plugin the way a consumer does, from
the root conftest, so the plugin is imported after ``pytest-cov`` starts
measuring and the shipped kit's coverage is the real one.
§1.2: importing the package imports no pytest.
"""

from __future__ import annotations

import ast
import importlib.metadata
import os
import re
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

#: The patch that removes the entry point. While it is still pending the tree's
#: ``pyproject.toml`` declares one, and the tests below read the state *with* it
#: applied, so they hold before and after the owner applies it.
REMOVAL_PATCH = ROOT / "docs" / "provenance" / "proposed-patches" / "57-p9-pytest11-entry-point.patch"

#: What a consumer project's own files contain. The child run is the answer to
#: "does installing aioloxone change someone else's pytest run?".
_CONSUMER_TEST = """\
import sys


def test_the_kit_is_not_loaded():
    assert "aioloxone.testing.pytest_plugin" not in sys.modules
"""

#: No ``asyncio_mode``: pytest-asyncio's default *strict* mode is the harsher
#: consumer, and the one the kit's ``pytest_asyncio.fixture`` declarations exist
#: for. The consumer marks its own async test, which is its business.
_OPT_IN_PYTEST_INI = """\
[pytest]
"""

_OPT_IN_TEST = """\
import sys

import pytest


def test_the_named_plugin_is_loaded():
    assert "aioloxone.testing.pytest_plugin" in sys.modules


@pytest.mark.asyncio
async def test_a_kit_fixture_runs(fake_miniserver):
    assert fake_miniserver.url.startswith("http://127.0.0.1:")
"""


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


def _materialize(tmp_path: Path) -> None:
    """Write the files ``REMOVAL_PATCH`` patches into *tmp_path*, from ``HEAD``."""
    text = REMOVAL_PATCH.read_text(encoding="utf-8")
    for relative in re.findall(r"^diff --git a/(\S+) b/", text, re.MULTILINE):
        shown = subprocess.run(
            ["git", "show", f"HEAD:{relative}"],  # noqa: S607 - git is the patch tool the repository uses
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        )
        assert shown.returncode == 0, f"{relative} is not in HEAD: {shown.stderr}"
        (tmp_path / relative).write_text(shown.stdout, encoding="utf-8")


def _release_pyproject(tmp_path: Path) -> dict[str, object]:
    """The pyproject this release will ship: the tree's, plus the pending removal patch.

    Finding L-M19 is fixed in ``pyproject.toml``, an owner-only path, so the fix
    arrives as ``57-p9-pytest11-entry-point.patch``. This reads the state *after*
    it: on today's tree that means applying the patch to a copy of what the tree
    holds, and after the owner applied it the tree itself answers. A tree that
    declares an entry point and has no patch to remove it fails here, which is
    the regression this test exists for.

    Non-vacuous: a re-roll of the patch that leaves the ``[project.entry-points
    .pytest11]`` block in place fails ``test_the_release_declares_no_pytest11_entry_point``.
    """
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    if "[project.entry-points.pytest11]" not in text:
        return tomllib.loads(text)
    assert REMOVAL_PATCH.is_file(), (
        "pyproject.toml still declares a pytest11 entry point and no delivered patch removes it (L-M19)"
    )
    copy = tmp_path / "pyproject.toml"
    copy.write_text(text, encoding="utf-8")
    _materialize(tmp_path)
    copy.write_text(text, encoding="utf-8")  # the tree's own copy wins over HEAD's
    applied = subprocess.run(
        ["git", "apply", str(REMOVAL_PATCH)],  # noqa: S607 - git is the patch tool the repository uses
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    )
    assert applied.returncode == 0, f"the removal patch does not apply: {applied.stderr}"
    return tomllib.loads(copy.read_text(encoding="utf-8"))


def test_the_release_declares_no_pytest11_entry_point(tmp_path: Path) -> None:
    """L-M19: installing the library registers no pytest plugin."""
    project = _release_pyproject(tmp_path)["project"]
    assert isinstance(project, dict)
    entry_points = project.get("entry-points", {})
    assert isinstance(entry_points, dict)
    assert "pytest11" not in entry_points, f"the release still declares {entry_points['pytest11']}"


def test_the_suites_own_loading_is_a_consumers(tmp_path: Path) -> None:
    """§7.2: the root conftest names the plugin, and no ``-p no:aioloxone`` is needed any more."""
    tree = ast.parse((ROOT / "conftest.py").read_text(encoding="utf-8"))
    declared = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "pytest_plugins" for t in node.targets)
    ]
    assert len(declared) == 1
    assert ast.literal_eval(declared[0]) == ["aioloxone.testing.pytest_plugin"]
    tool = _release_pyproject(tmp_path)["tool"]
    assert isinstance(tool, dict)
    addopts = tool["pytest"]["ini_options"]["addopts"]
    assert "-p no:aioloxone" not in addopts, "the addopts switch off a plugin that is no longer registered"


def _installed_pytest11() -> dict[str, str]:
    """The ``pytest11`` entry points *this* installation declares, if any."""
    return {
        entry.name: entry.value
        for entry in importlib.metadata.distribution("aioloxone").entry_points
        if entry.group == "pytest11"
    }


def _consumer_run(project: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run pytest in *project* as that project, with this checkout importable."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT / "src"), env.get("PYTHONPATH")]))
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *arguments],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def _without_the_entry_point() -> list[str]:
    """The arguments that make a child run look like the world after patch 57.

    While the patch is pending the *installed* distribution still declares the
    entry point, and a consumer that also names the plugin gets pytest's
    "plugin already registered under a different name". Switching that
    registration off here is the state the patch produces, so the opt-in half is
    proved on today's tree as well.
    """
    return ["-p", "no:aioloxone"] if _installed_pytest11() else []


def test_a_consumers_run_does_not_load_the_kit(tmp_path: Path) -> None:
    """L-M19 in the shape a consumer sees it: a temp project, ``aioloxone`` installed, no opt-in.

    While the removal patch is still pending the installed distribution declares
    the entry point, so this run *does* load the plugin by the tree's own
    definition; the skip is the pre-apply state, and it needs the patch to be
    pending, so a tree that reintroduces the entry point cannot hide here.
    """
    declared = _installed_pytest11()
    if declared:
        assert REMOVAL_PATCH.is_file(), (
            f"the installed distribution declares {declared} and no delivered patch removes it (L-M19)"
        )
        pytest.skip("owner patch 57 is not applied yet: the installed distribution still declares the entry point")
    (tmp_path / "test_consumer.py").write_text(_CONSUMER_TEST, encoding="utf-8")
    result = _consumer_run(tmp_path, "test_consumer.py")
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_consumers_run_reaches_the_kit_when_it_names_the_plugin(tmp_path: Path) -> None:
    """The other half of L-M19: naming the plugin is the opt-in, and it is enough.

    ``pytest_asyncio.fixture`` is what makes it enough: the child runs in
    pytest-asyncio's default *strict* mode, where a bare ``@pytest.fixture`` over
    an ``async def`` is refused. Non-vacuous: reverting the decorators to
    ``@pytest.fixture`` fails this test.
    """
    (tmp_path / "conftest.py").write_text('pytest_plugins = ["aioloxone.testing.pytest_plugin"]\n', encoding="utf-8")
    (tmp_path / "pytest.ini").write_text(_OPT_IN_PYTEST_INI, encoding="utf-8")
    (tmp_path / "test_consumer.py").write_text(_OPT_IN_TEST, encoding="utf-8")
    result = _consumer_run(tmp_path, *_without_the_entry_point(), "test_consumer.py")
    assert result.returncode == 0, result.stdout + result.stderr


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
        "miniserver_client_session",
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
    """§8.6: the text ``ClientSession(`` occurs once in ``src/``, in the kit's session fixture."""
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
    assert owner.name == "miniserver_client_session"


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


async def test_the_plugin_client_session_is_open_during_the_test(
    miniserver_client_session: aiohttp.ClientSession,
) -> None:
    assert isinstance(miniserver_client_session, aiohttp.ClientSession)
    assert not miniserver_client_session.closed


class TestAConsumerOverridesClientSession:
    """§8.6: a consumer's own ``miniserver_client_session`` reaches the harness, and the kit never closes it."""

    sessions: ClassVar[list[aiohttp.ClientSession]] = []

    @pytest.fixture
    async def miniserver_client_session(self) -> AsyncIterator[aiohttp.ClientSession]:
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
