"""The command line: read-only by construction, no credential in argv, every subcommand against the fake."""

from __future__ import annotations

import asyncio
import contextlib
import fcntl
import importlib
import io
import json
import os
import stat
import subprocess
import sys
from ipaddress import IPv4Address
from pathlib import Path
from typing import TextIO, cast

import pytest

from aioloxone import cli
from aioloxone.cli import PASSWORD_ENV, SUBCOMMANDS, USERNAME_ENV, build_parser, main, run
from aioloxone.discovery import DiscoveredMiniserver
from aioloxone.redaction import REDACTION_MARKER
from aioloxone.testing import FakeMiniserver
from aioloxone.testing.server import FAKE_PASSWORD

from .conftest import NFC_CODE, NFC_TAG, PERSONAL, cli_args

#: Words a write subcommand would carry; none may appear as a subcommand.
WRITE_WORDS = ("io", "ios", "send", "set", "command", "write", "pulse", "on", "off", "shell")


class _BreaksAfterFirst:
    """A caller stream over the pipe's write end; the second write finds no reader.

    The first line goes through, so the run has emitted when the pipe
    closes; every later write finds no reader, the way ``| head`` leaves the
    pipe.
    """

    def __init__(self, stream: TextIO) -> None:
        self._stream = stream
        self._writes = 0

    def write(self, text: str) -> int:
        self._writes += 1
        if self._writes > 1:
            raise BrokenPipeError(32, "Broken pipe")
        return self._stream.write(text)

    def flush(self) -> None:
        self._stream.flush()

    def fileno(self) -> int:
        return self._stream.fileno()


@pytest.fixture
def password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(PASSWORD_ENV, FAKE_PASSWORD)


# --------------------------------------------------------------------------- the parser


def test_help_lists_only_the_read_only_subcommands(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exited:
        build_parser().parse_args(["--help"])
    assert exited.value.code == 0
    text = capsys.readouterr().out
    listed = text.split("{", 1)[1].split("}", 1)[0].split(",")
    assert tuple(listed) == SUBCOMMANDS
    for word in WRITE_WORDS:
        assert word not in listed


@pytest.mark.parametrize("command", [c for c in SUBCOMMANDS if c != "discover"])
def test_a_credential_is_never_accepted_as_a_positional_argument(command: str) -> None:
    args = [command, "--host", "192.0.2.10", "--username", "u", "synthetic-password"]
    if command == "record":
        args += ["--out", "x"]
    with pytest.raises(SystemExit) as exited:
        build_parser().parse_args(args)
    assert exited.value.code == 2


@pytest.mark.parametrize("command", SUBCOMMANDS)
def test_there_is_no_password_option(command: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args([command, "--help"])
    assert "--password" not in capsys.readouterr().out
    with pytest.raises(SystemExit):
        build_parser().parse_args([command, "--password", "synthetic-password"])


def test_the_tls_flags_choose_the_scheme_and_the_ssl_argument() -> None:
    parser = build_parser()

    def host(*flags: str) -> tuple[str, bool | None]:
        return cli._host(parser.parse_args(["info", "--host", "192.0.2.10", *flags]))  # noqa: SLF001

    assert host() == ("192.0.2.10:80", None)
    assert host("--tls", "--port", "443") == ("https://192.0.2.10:443", None)
    assert host("--no-tls") == ("192.0.2.10:80", False)
    assert host("--tls") == ("https://192.0.2.10:443", None)  # m29: --tls without --port means 443
    assert host("--no-tls", "--port", "8080") == ("192.0.2.10:8080", False)


def test_cli_breaking_notice() -> None:
    """[P] Keep the CLI migration warning with the TLS change, including after release."""
    changelog = (Path(__file__).resolve().parents[2] / "CHANGELOG.md").read_text(encoding="utf-8")
    terms = ("Breaking", "CLI", "--tls --host <ip>", "--no-verify", "tls-target-no-serial")
    assert any(all(term in item for term in terms) for item in changelog.split("\n- "))


@pytest.mark.parametrize("verify", ["--verify", "--no-verify"])
async def test_cli_tls_at_an_ip_requires_a_serial(
    password: None, capsys: pytest.CaptureFixture[str], verify: str
) -> None:
    """[P] The CLI has no serial option, even with certificate verification off (§2.6)."""
    status = await run(["info", "--host", str(IPv4Address(0)), "--username", "u", "--tls", verify])
    assert status == 1
    assert "tls-target-no-serial" in capsys.readouterr().err


def test_the_username_falls_back_to_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(USERNAME_ENV, "env-user")

    assert build_parser().parse_args(["info", "--host", "h"]).username == "env-user"


# --------------------------------------------------------------------------- credentials


async def test_a_missing_password_on_a_non_terminal_is_refused(
    house_fake: FakeMiniserver, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(PASSWORD_ENV, raising=False)

    with pytest.raises(SystemExit, match=PASSWORD_ENV):
        await run(cli_args(house_fake, "info"), out=io.StringIO(), stdin=io.StringIO())
    assert not house_fake.sent


async def test_the_password_is_prompted_for_on_a_terminal(
    house_fake: FakeMiniserver, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Terminal(io.StringIO):
        def isatty(self) -> bool:
            return True

    monkeypatch.delenv(PASSWORD_ENV, raising=False)
    monkeypatch.setattr("aioloxone.cli.getpass.getpass", lambda _prompt: FAKE_PASSWORD)
    out = io.StringIO()

    assert await run(cli_args(house_fake, "info"), out=out, stdin=Terminal()) == 0


async def test_a_missing_username_is_refused(house_fake: FakeMiniserver, password: None) -> None:
    args = cli_args(house_fake, "info")
    position = args.index("--username")
    del args[position : position + 2]

    with pytest.raises(SystemExit, match="username"):
        await run(args, out=io.StringIO())


# --------------------------------------------------------------------------- subcommands


async def test_info_prints_no_personal_field(house_fake: FakeMiniserver, password: None) -> None:
    for fmt in ("text", "json"):
        out = io.StringIO()
        assert await run(cli_args(house_fake, "info", "--format", fmt), out=out) == 0
        printed = out.getvalue()
        for value in PERSONAL.values():
            assert value not in printed
        assert house_fake.config.firmware_version in printed
    assert json.loads(out.getvalue())["ms_info"]["serial_nr"] == REDACTION_MARKER


async def test_pretty_prints_the_tree_without_nfc_codes(house_fake: FakeMiniserver, password: None) -> None:
    for fmt in ("text", "json"):
        out = io.StringIO()
        assert await run(cli_args(house_fake, "pretty", "--format", fmt), out=out) == 0
        printed = out.getvalue()
        assert NFC_CODE not in printed
        assert NFC_TAG not in printed
        assert REDACTION_MARKER in printed
        assert PERSONAL["room"] in printed  # your own terminal shows your own room names


async def test_raw_prints_states_and_events_without_nfc_codes(house_fake: FakeMiniserver, password: None) -> None:
    out = io.StringIO()

    assert await run(cli_args(house_fake, "raw", "--duration", "0.2"), out=out) == 0
    lines = [json.loads(line) for line in out.getvalue().splitlines()]
    assert lines
    assert {line["type"] for line in lines} >= {"state", "connection"}
    assert NFC_CODE not in out.getvalue()
    assert NFC_TAG not in out.getvalue()
    commands = [sent.command for sent in house_fake.sent]
    assert not [command for command in commands if "/io/" in command or "/ios/" in command]


async def test_raw_honours_the_uuid_filter_and_the_text_format(house_fake: FakeMiniserver, password: None) -> None:
    from .conftest import nfc_state

    wanted = nfc_state("codeDate")
    out = io.StringIO()

    status = await run(cli_args(house_fake, "raw", "--duration", "0.2", "--format", "text", "--uuid", wanted), out=out)

    assert status == 0
    state_lines = [line for line in out.getvalue().splitlines() if " / " in line]
    assert state_lines
    assert all("codeDate" in line for line in state_lines)


#: How long a drained pipe must stay quiet before the reader may close.
_QUIET_SECONDS = 0.05


async def _drain_until_quiet(read_fd: int, loop: asyncio.AbstractEventLoop) -> None:
    """Read until the stream stays quiet for a moment (L.5c item 6).

    Replaces a fixed sleep: every remaining line is read out, and the reader
    closes only after the source has gone quiet, so the run's exit comes
    from the hangup watcher, not from a write error racing the close.
    """
    while True:
        readable = asyncio.Event()
        loop.add_reader(read_fd, readable.set)
        try:
            await asyncio.wait_for(readable.wait(), _QUIET_SECONDS)
        except TimeoutError:
            return  # nothing more arrived: the stream is quiet from here
        finally:
            loop.remove_reader(read_fd)
        os.read(read_fd, 65536)


class _ReadEnd:
    """The one owner of a pipe's read end: closed exactly once (review L.5c item 3).

    Two cleanups closing the same number let a descriptor the event loop or
    another task opened in between — and was handed that number — be closed
    under it; every probe closes the read end through this owner instead.
    """

    def __init__(self, fd: int) -> None:
        self.fd = fd
        self._open = True

    def close(self) -> None:
        if self._open:
            self._open = False
            os.close(self.fd)


async def _listen_until_reader_closes(listen: asyncio.Task[int], read_end: _ReadEnd) -> int:
    """The ``| head`` choreography, under the caller's single timeout (L.5c item 6).

    The first line is awaited beside the listener, so a run that returns
    before emitting (a startup regression) fails here instead of hanging in
    a blocked read; the rest is drained until the stream stays quiet; then
    the reader closes and the run's exit status is awaited.
    """
    loop = asyncio.get_running_loop()
    readable = asyncio.Event()
    loop.add_reader(read_end.fd, readable.set)
    first_line = asyncio.ensure_future(readable.wait())
    try:
        await asyncio.wait({first_line, listen}, return_when=asyncio.FIRST_COMPLETED)
        if not first_line.done():
            await listen  # a startup error surfaces as itself, not as this probe's timeout
            msg = "run returned before the first line was emitted"
            raise AssertionError(msg)
        await _drain_until_quiet(read_end.fd, loop)
    finally:
        loop.remove_reader(read_end.fd)
        first_line.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await first_line
    read_end.close()  # head exits; the stream stays quiet from here
    return await listen


async def test_raw_exits_when_the_output_pipe_is_closed(house_fake: FakeMiniserver, password: None) -> None:
    """m29: ``aioloxone raw | head`` must exit once the reader is gone.

    Without the fix the ``BrokenPipeError`` from the print is swallowed by
    the session's subscriber guard and the CLI listens forever.
    """

    class _ClosedPipe(io.StringIO):
        def write(self, text: str) -> int:
            raise BrokenPipeError(32, "Broken pipe")

    status = await asyncio.wait_for(
        run(cli_args(house_fake, "raw"), out=_ClosedPipe(), stdin=io.StringIO()), timeout=15
    )
    assert status == 0
    # the token is still killed on this exit path (docs/cli.md: success and error alike)
    commands = [sent.command for sent in house_fake.sent]
    assert commands
    assert "killtoken" in commands[-1]


#: The descriptor a FIFO is duplicated to, past ``select``'s own cap.
_HIGH_FD = 1100


def _high_fd_pipe() -> tuple[int, int] | None:
    """Return ``(read_fd, high_fd)`` with the write end duplicated above the cap.

    ``None`` when the platform does not allow a descriptor that high; the
    caller skips, the way the review's "where the platform allows" puts it.
    """
    read_fd, write_fd = os.pipe()
    try:
        high_fd = fcntl.fcntl(write_fd, fcntl.F_DUPFD, _HIGH_FD)
    except OSError:
        os.close(read_fd)
        os.close(write_fd)
        return None
    os.close(write_fd)
    return read_fd, high_fd


async def test_the_hangup_watcher_sees_a_high_descriptor() -> None:
    """Review L.5c item 3: the readiness poll carries no ``select`` descriptor cap.

    A FIFO duplicated above ``FD_SETSIZE`` hung the watcher's ``select`` —
    the run kept listening past the reader's exit.  The poll is
    ``selectors``-based now: no hangup while the reader is open, one when it
    closes.  Skipped where the platform cannot raise that many descriptors.
    """
    fds = _high_fd_pipe()
    if fds is None:
        pytest.skip("the platform does not allow a descriptor that high")
    read_fd, high_fd = fds
    read_end = _ReadEnd(read_fd)
    pipe_closed = asyncio.Event()
    watcher = asyncio.create_task(cli._watch_pipe_hangup(high_fd, pipe_closed))  # noqa: SLF001
    try:
        await asyncio.sleep(0.3)
        assert not pipe_closed.is_set()  # the reader is open: no hangup invented

        read_end.close()  # head exits
        await asyncio.wait_for(watcher, timeout=5)
    finally:
        if not watcher.done():
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher
        read_end.close()
        os.close(high_fd)
    assert pipe_closed.is_set()


async def test_raw_exits_when_the_reader_closes_on_a_high_descriptor(
    house_fake: FakeMiniserver, password: None
) -> None:
    """Review L.5c item 3: the closed-pipe exit works for any descriptor number.

    The quiet-stream choreography of the test above, with the write end
    duplicated to a descriptor ``select`` cannot watch: the run used to stay
    pending past the reader's exit, and the ``ValueError`` the ``select``
    raised silenced the watcher for good.
    """
    from .conftest import nfc_state

    fds = _high_fd_pipe()
    if fds is None:
        pytest.skip("the platform does not allow a descriptor that high")
    read_fd, high_fd = fds
    read_end = _ReadEnd(read_fd)
    writer = os.fdopen(high_fd, "w")
    listen = asyncio.create_task(
        run(cli_args(house_fake, "raw", "--uuid", nfc_state("codeDate")), out=writer, stdin=io.StringIO())
    )
    try:
        status = await asyncio.wait_for(_listen_until_reader_closes(listen, read_end), timeout=5)
    finally:
        if not listen.done():
            listen.cancel()
        with contextlib.suppress(BrokenPipeError):
            writer.close()
        read_end.close()
    assert status == 0
    commands = [sent.command for sent in house_fake.sent]
    assert commands
    assert "killtoken" in commands[-1]


async def test_raw_exits_when_the_reader_closes_on_a_quiet_stream(house_fake: FakeMiniserver, password: None) -> None:
    """L.5b item 1 (m29): the reader going away ends the listen without a next line.

    ``| head`` closes the pipe after its lines and a healthy keepalive
    produces no event, so the closed pipe must be watched on the descriptor
    itself; the write-path ``BrokenPipeError`` alone leaves a quiet stream
    listening forever.  The whole choreography sits under the one
    ``wait_for`` from the start (L.5c item 6): the first line is awaited
    beside the listener, so a run that returns before emitting fails the
    probe promptly instead of hanging in a blocked read.
    """
    from .conftest import nfc_state

    read_fd, write_fd = os.pipe()
    read_end = _ReadEnd(read_fd)
    writer = os.fdopen(write_fd, "w")
    listen = asyncio.create_task(
        run(cli_args(house_fake, "raw", "--uuid", nfc_state("codeDate")), out=writer, stdin=io.StringIO())
    )
    try:
        status = await asyncio.wait_for(_listen_until_reader_closes(listen, read_end), timeout=15)
    finally:
        if not listen.done():
            listen.cancel()
        # The caller's own cleanup: a line that raced the reader's close sits
        # unflushed in the buffer, and closing the stream reports it — the
        # library must not have rewritten the descriptor to hide this.
        with contextlib.suppress(BrokenPipeError):
            writer.close()
        read_end.close()
    assert status == 0
    commands = [sent.command for sent in house_fake.sent]
    assert commands
    assert "killtoken" in commands[-1]


async def test_the_pipe_probe_fails_fast_when_the_run_returns_early() -> None:
    """Review L.5c item 6: a startup regression fails the probe at once.

    A ``run`` that returns before emitting a line — a refused connection,
    say — used to leave the probe blocked in its first read with nothing to
    read and the timer not started; the choreography waits for the
    listener's early exit beside the read, so this probe fails here in well
    under its timeout.
    """
    read_fd, write_fd = os.pipe()
    read_end = _ReadEnd(read_fd)
    loop = asyncio.get_running_loop()

    async def early_exit() -> int:
        return 1

    listen = asyncio.create_task(early_exit())
    started = loop.time()
    try:
        with pytest.raises(AssertionError, match="before the first line"):
            await asyncio.wait_for(_listen_until_reader_closes(listen, read_end), timeout=15)
    finally:
        read_end.close()
        os.close(write_fd)
    assert loop.time() - started < 5


async def test_run_never_rewrites_a_caller_stream_descriptor(house_fake: FakeMiniserver, password: None) -> None:
    """L.5b item 6 (m29): cleanup points only the process's own stdout at devnull.

    A caller's ``run(out=…)`` stream keeps its descriptor: the pipe's write
    end is the same FIFO after the run, where the old code left a character
    device behind (``dup2`` over a descriptor this library does not own).
    """
    read_fd, write_fd = os.pipe()
    writer = os.fdopen(write_fd, "w")
    mode_before = os.fstat(write_fd).st_mode

    status = await asyncio.wait_for(
        run(cli_args(house_fake, "raw"), out=cast("TextIO", _BreaksAfterFirst(writer)), stdin=io.StringIO()),
        timeout=15,
    )

    assert status == 0
    commands = [sent.command for sent in house_fake.sent]
    assert commands
    assert "killtoken" in commands[-1]
    assert os.fstat(write_fd).st_mode == mode_before  # FIFO stays FIFO, never a devnull char device
    with contextlib.suppress(BrokenPipeError):
        writer.close()
    os.close(read_fd)


async def test_run_with_sys_stdout_keeps_the_descriptor_under_redirect_stdout(
    house_fake: FakeMiniserver, password: None
) -> None:
    """Review L.5c item 1: ``run(out=sys.stdout)`` never rewrites the stream either.

    ``redirect_stdout`` makes the caller's writer *be* ``sys.stdout``; the
    old ``out is sys.stdout`` check read that caller-owned stream as the
    console's own and pointed devnull over its descriptor once the pipe
    closed.  Only the console entry point rewrites stdout now, so even this
    spelling leaves the caller's FIFO a FIFO.
    """
    read_fd, write_fd = os.pipe()
    writer = os.fdopen(write_fd, "w")
    mode_before = os.fstat(write_fd).st_mode

    with contextlib.redirect_stdout(cast("TextIO", _BreaksAfterFirst(writer))):
        status = await asyncio.wait_for(
            run(cli_args(house_fake, "raw"), out=sys.stdout, stdin=io.StringIO()), timeout=15
        )

    assert status == 0
    commands = [sent.command for sent in house_fake.sent]
    assert commands
    assert "killtoken" in commands[-1]
    assert os.fstat(write_fd).st_mode == mode_before  # the caller's descriptor, untouched
    with contextlib.suppress(BrokenPipeError):
        writer.close()
    os.close(read_fd)


def test_the_console_entry_point_silences_only_its_dead_own_stdout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review L.5c item 1: the stdout rewrite lives at the console entry point.

    m29's protection survives the move out of ``run``: a process stdout
    whose reader is gone is pointed at devnull here, and a stdout whose
    reader is still open keeps its descriptor.
    """
    read_fd, write_fd = os.pipe()
    read_end = _ReadEnd(read_fd)
    writer = os.fdopen(write_fd, "w")
    monkeypatch.setattr(sys, "stdout", writer)
    try:
        cli._silence_dead_stdout()  # noqa: SLF001 - the entry point's own cleanup
        assert stat.S_ISFIFO(os.fstat(write_fd).st_mode)  # the reader is open: nothing rewritten

        read_end.close()  # the reader goes away, as ``| head`` leaves the pipe
        cli._silence_dead_stdout()  # noqa: SLF001 - the entry point's own cleanup
        assert stat.S_ISCHR(os.fstat(write_fd).st_mode)  # devnull took over the descriptor
    finally:
        read_end.close()
        with contextlib.suppress(OSError, ValueError):
            writer.close()


def test_the_console_entry_point_leaves_a_descriptor_less_stdout_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stdout without a descriptor (a test ``StringIO``) is not touched."""
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)

    cli._silence_dead_stdout()  # noqa: SLF001

    assert stream.getvalue() == ""


async def test_web_serves_until_its_duration_ends(house_fake: FakeMiniserver, password: None) -> None:
    out = io.StringIO()

    assert await run(cli_args(house_fake, "web", "--web-port", "0", "--duration", "0.2"), out=out) == 0
    assert out.getvalue().startswith("serving http://127.0.0.1:")


async def test_a_connection_error_is_reported_without_a_traceback(
    password: None, capsys: pytest.CaptureFixture[str]
) -> None:
    status = await run(["info", "--host", "127.0.0.1", "--port", "9", "--username", "u", "--no-tls", "--no-verify"])

    assert status == 1
    assert "aioloxone info:" in capsys.readouterr().err


async def test_discover_prints_what_answered(monkeypatch: pytest.MonkeyPatch) -> None:
    found = DiscoveredMiniserver("192.0.2.10", 80, "504F94000001")

    async def fake_discover(timeout: float) -> DiscoveredMiniserver | None:  # noqa: ASYNC109 - discover's signature
        return found if timeout > 1 else None

    monkeypatch.setattr(cli, "discover", fake_discover)
    text, as_json, nothing = io.StringIO(), io.StringIO(), io.StringIO()

    assert await run(["discover"], out=text) == 0
    assert await run(["discover", "--format", "json"], out=as_json) == 0
    assert await run(["discover", "--timeout", "0.5"], out=nothing) == 3  # not 2: that is a usage error
    assert text.getvalue() == "192.0.2.10:80  mac 504F94000001\n"
    assert json.loads(as_json.getvalue()) == {"ip": "192.0.2.10", "port": 80, "mac": "504F94000001"}
    assert "no Miniserver answered" in nothing.getvalue()


def test_main_runs_a_subcommand_and_maps_ctrl_c(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_discover(timeout: float) -> DiscoveredMiniserver | None:  # noqa: ASYNC109 - discover's signature
        return DiscoveredMiniserver("192.0.2.10", 80)

    monkeypatch.setattr(cli, "discover", fake_discover)
    assert main(["discover"]) == 0

    def interrupted(coroutine: object) -> int:
        coroutine.close()  # type: ignore[attr-defined]
        raise KeyboardInterrupt

    monkeypatch.setattr("aioloxone.cli.asyncio.run", interrupted)
    monkeypatch.setattr(sys, "argv", ["aioloxone", "discover"])
    assert main() == 130


@pytest.mark.parametrize("module", ["aioloxone", "aioloxone.cli"])
def test_python_dash_m_runs_the_cli(module: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", module, "--help"], capture_output=True, text=True, check=False, cwd=Path.cwd()
    )

    assert result.returncode == 0
    assert "usage: aioloxone" in result.stdout


async def test_wait_without_a_duration_waits_until_cancelled() -> None:
    waiter = asyncio.create_task(cli._wait(0))  # noqa: SLF001
    await asyncio.sleep(0.01)
    assert not waiter.done()
    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter


@pytest.mark.parametrize("module", ["aioloxone.__main__", "aioloxone.cli.__main__"])
def test_the_module_entry_points_exit_with_mains_status(module: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", [module, "--help"])
    monkeypatch.delitem(sys.modules, module, raising=False)
    with pytest.raises(SystemExit) as exited:
        importlib.import_module(module)
    assert exited.value.code == 0


@pytest.mark.parametrize(
    "extra",
    [
        ("info",),
        ("pretty",),
        ("raw", "--duration", "0.1"),
        ("web", "--web-port", "0", "--duration", "0.1"),
    ],
)
async def test_every_session_command_kills_the_token_it_was_issued(
    house_fake: FakeMiniserver, password: None, extra: tuple[str, ...]
) -> None:
    assert await run(cli_args(house_fake, *extra), out=io.StringIO()) == 0

    assert house_fake.issued_tokens
    assert set(house_fake.issued_tokens) <= set(house_fake.revoked_tokens)


async def test_the_token_is_killed_when_the_command_fails_after_login(
    house_fake: FakeMiniserver, password: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object, **_kwargs: object) -> str:
        raise OSError

    monkeypatch.setattr("aioloxone.cli.formatters.render_info", broken)

    assert await run(cli_args(house_fake, "info"), out=io.StringIO()) == 1
    assert house_fake.issued_tokens
    assert set(house_fake.issued_tokens) <= set(house_fake.revoked_tokens)


def test_nothing_discovered_and_a_usage_error_have_different_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    async def nothing(timeout: float) -> None:  # noqa: ASYNC109 - discover's signature
        return None

    monkeypatch.setattr(cli, "discover", nothing)
    with pytest.raises(SystemExit) as usage:
        build_parser().parse_args(["discover", "--bogus"])

    assert main(["discover"]) == 3
    assert usage.value.code == 2


def test_a_read_end_closes_once_and_never_a_reused_number() -> None:
    """Review L.5c-final item 3: a second cleanup never closes a reused descriptor.

    POSIX hands out the lowest free number, so a file opened after the first
    close takes the read end's old number; the owner's second ``close`` must
    leave it open.
    """
    read_fd, write_fd = os.pipe()
    read_end = _ReadEnd(read_fd)
    read_end.close()
    reused = os.open(os.devnull, os.O_RDONLY)
    try:
        assert reused == read_fd
        read_end.close()
        os.fstat(reused)  # still open: the second close was a no-op
    finally:
        os.close(reused)
        os.close(write_fd)
