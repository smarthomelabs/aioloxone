"""The read-only ``aioloxone`` command line.

Subcommands: ``raw`` (one line per state and event), ``pretty`` (the room →
control → state tree), ``web`` (the same tree on a loopback web page),
``info`` (what the Miniserver is), ``discover`` (LoxLIVE probe) and
``record`` (an anonymised corpus entry, ``docs/corpus.md``).

**Read-only by construction.** No subcommand sends an ``io`` or ``ios``
command: nothing on this path calls ``MiniserverClient.command`` or
``MiniserverClient.secured_command``, and the parser offers no subcommand
that would.

**Credentials never come from argv** (argv is visible in ``ps``): the
password is read from ``LOXONE_PASSWORD`` or prompted for, and the parser
takes no positional argument at all. The anonymiser seed of ``record`` comes
from ``AIOLOXONE_RECORD_SEED`` or is drawn at random, never from argv.

The CLI is an application, so it owns its ``aiohttp.ClientSession`` (the
library itself never creates one, ``AGENTS.md`` rule 5); ``--no-verify`` is a
connector setting, so no ``SSLContext`` is built here either.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import getpass
import json
import os
import secrets
import selectors
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, TextIO

import aiohttp

from aioloxone.anonymise import AnonymiserError
from aioloxone.discovery import discover
from aioloxone.errors import LoxoneError
from aioloxone.transport import MiniserverClient

from . import formatters, record, web

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Sequence

    from aioloxone.contract import SessionEvent, StateValue
    from aioloxone.structure import Structure

__all__ = ["PASSWORD_ENV", "SEED_ENV", "SUBCOMMANDS", "USERNAME_ENV", "build_parser", "main", "run"]

#: Where the password comes from; there is no ``--password`` option.
PASSWORD_ENV: Final[str] = "LOXONE_PASSWORD"  # noqa: S105 - the variable name, not a password
#: An optional fallback for ``--username``.
USERNAME_ENV: Final[str] = "LOXONE_USERNAME"
#: An optional, secret anonymiser seed for ``record`` (stable pseudonyms across recordings).
SEED_ENV: Final[str] = "AIOLOXONE_RECORD_SEED"
#: The subcommands; every one of them is read-only.
SUBCOMMANDS: Final[tuple[str, ...]] = ("raw", "pretty", "web", "info", "discover", "record")
#: The ports a dial takes when ``--port`` is absent: plain HTTP, or HTTPS under ``--tls`` (m29).
_DEFAULT_PORT: Final[int] = 80
_DEFAULT_TLS_PORT: Final[int] = 443
_DEFAULT_RECORD_SECONDS: Final[float] = 600.0
_DEFAULT_WEB_PORT: Final[int] = 8099
_EXIT_ERROR: Final[int] = 1
#: ``discover`` found nothing; distinct from argparse's usage error (2).
_EXIT_NOT_FOUND: Final[int] = 3
_EXIT_INTERRUPTED: Final[int] = 130
#: How often the hangup watcher re-checks the output pipe (m29, L.5b item 1).
_HANGUP_POLL_SECONDS: Final[float] = 0.1


def _connection_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--host", required=True, help="Miniserver address (name or IP), without scheme")
    parser.add_argument("--port", type=int, default=None, help="HTTP(S) port (default 80, or 443 with --tls)")
    parser.add_argument(
        "--username",
        default=os.environ.get(USERNAME_ENV),
        help=f"Miniserver user (default: ${USERNAME_ENV}); the password comes from ${PASSWORD_ENV} or a prompt",
    )
    parser.add_argument(
        "--tls",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="force HTTPS/WSS (--tls) or plain (--no-tls); default: the Miniserver's probe decides",
    )
    parser.add_argument(
        "--verify",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="verify the TLS certificate (default); --no-verify for a self-signed Miniserver",
    )


def _filter_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--uuid", action="append", default=[], metavar="UUID", help="only this control or state (repeatable)"
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser: read-only subcommands, no positional arguments."""
    parser = argparse.ArgumentParser(
        prog="aioloxone",
        description="Read-only command line for a Loxone Miniserver. No subcommand sends a control command.",
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="{" + ",".join(SUBCOMMANDS) + "}")

    raw = commands.add_parser("raw", help="print every state update and event, one per line")
    _connection_options(raw)
    _filter_option(raw)
    raw.add_argument("--format", choices=("json", "text"), default="json")
    raw.add_argument("--duration", type=float, default=0.0, help="seconds to listen (default: until Ctrl-C)")

    pretty = commands.add_parser("pretty", help="print the room/control/state tree with current values")
    _connection_options(pretty)
    _filter_option(pretty)
    pretty.add_argument("--format", choices=("text", "json"), default="text")

    web_view = commands.add_parser("web", help="serve the live tree on http://127.0.0.1 (loopback only)")
    _connection_options(web_view)
    _filter_option(web_view)
    web_view.add_argument("--web-port", type=int, default=_DEFAULT_WEB_PORT, help="loopback port to serve on")
    web_view.add_argument("--duration", type=float, default=0.0, help="seconds to serve (default: until Ctrl-C)")

    info = commands.add_parser("info", help="print firmware, generation and counts (personal fields redacted)")
    _connection_options(info)
    info.add_argument("--format", choices=("text", "json"), default="text")

    find = commands.add_parser("discover", help="find a Miniserver on this LAN with the LoxLIVE probe")
    find.add_argument("--timeout", type=float, default=2.0, help="seconds to wait for a reply (default 2)")
    find.add_argument("--format", choices=("text", "json"), default="text")

    capture = commands.add_parser("record", help="record an anonymised, redacted corpus entry (read-only)")
    _connection_options(capture)
    capture.add_argument("--duration", type=float, default=_DEFAULT_RECORD_SECONDS, help="seconds (default 600)")
    capture.add_argument("--out", type=Path, required=True, help="the new corpus entry directory")
    return parser


def _password(stdin: TextIO) -> str:
    """Return the password from the environment, or prompt for it (never from argv)."""
    value = os.environ.get(PASSWORD_ENV)
    if value:
        return value
    if not stdin.isatty():
        message = f"set {PASSWORD_ENV}; the password is never taken from the command line"
        raise SystemExit(message)
    return getpass.getpass("Miniserver password: ")


def _host(args: argparse.Namespace) -> tuple[str, bool | None]:
    """Return the client's ``host`` argument and its ``ssl`` choice for the TLS flags.

    A bare ``--tls`` dials 443, not 80 (review m29); an explicit ``--port``
    always wins.  Without ``--tls`` the port stays the plain-HTTP 80 and the
    Miniserver's probe still decides the scheme.
    """
    if args.tls is True:
        port = args.port if args.port is not None else _DEFAULT_TLS_PORT
        return f"https://{args.host}:{port}", None
    port = args.port if args.port is not None else _DEFAULT_PORT
    return f"{args.host}:{port}", (False if args.tls is False else None)


@contextlib.asynccontextmanager
async def _http(args: argparse.Namespace, **session_options: Any) -> AsyncIterator[aiohttp.ClientSession]:
    connector = aiohttp.TCPConnector(ssl=False) if not args.verify else None
    async with aiohttp.ClientSession(connector=connector, **session_options) as http:
        yield http


def _client(http: aiohttp.ClientSession, args: argparse.Namespace, stdin: TextIO) -> MiniserverClient:
    if not args.username:
        message = f"--username (or ${USERNAME_ENV}) is required"
        raise SystemExit(message)
    host, ssl = _host(args)
    return MiniserverClient(http, host, user=args.username, password=_password(stdin), ssl=ssl)


def _structure(client: MiniserverClient) -> Structure:
    """Return the applied structure model — the contract names this one type."""
    return client.structure


async def _wait(duration: float) -> None:
    if duration > 0:
        await asyncio.sleep(duration)
    else:
        await asyncio.Event().wait()


def _state_uuids(structure: Structure, selected: frozenset[str] | None) -> list[str]:
    uuids = {uuid.lower() for control in structure.all_controls.values() for uuid in control.states.values()}
    uuids.update(uuid.lower() for uuid in structure.global_states.states.values())
    return sorted(uuids if selected is None else uuids & selected)


def _silence_closed_pipe(stream: TextIO) -> None:
    """Point the stream's descriptor at devnull after its reader closed (m29).

    Buffered text would otherwise make the interpreter's shutdown flush fail
    on the closed pipe, and a failed exit-time flush is reported on stderr
    and changes the exit status.  Only the console entry point calls this,
    for the process's own stdout (L.5c item 1): the library's ``run`` never
    rewrites a stream's descriptor, so a caller's ``run(out=…)`` stream —
    a ``redirect_stdout`` writer included — keeps its descriptor (L.5b
    item 6).  A stream with no file descriptor (a test ``StringIO``) raises
    and is left as it is.
    """
    with contextlib.suppress(OSError, ValueError):
        devnull = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(devnull, stream.fileno())
        finally:
            os.close(devnull)


def _watched_pipe_fd(stream: TextIO) -> int | None:
    """Return the stream's descriptor when it is a pipe whose hangup is watchable.

    Only a FIFO hangs up when its reader goes away; a regular file is always
    "readable" to a readiness poll and a terminal reports input, so neither
    is watched.  A stream without a descriptor (a test ``StringIO``) raises
    and is not watched either.
    """
    try:
        fd = stream.fileno()
        if stat.S_ISFIFO(os.fstat(fd).st_mode):
            return fd
    except (OSError, ValueError, AttributeError):
        return None
    return None


def _silence_dead_stdout() -> None:
    """Point the process's own stdout at devnull once its reader is gone.

    Called by the console entry point when the run is over (m29): buffered
    text would otherwise make the interpreter's shutdown flush fail on the
    closed pipe, and a failed exit-time flush is reported on stderr and
    changes the exit status.  Only the process's own stdout is rewritten,
    and only when its reader is really gone — ``run`` never touches a
    stream's descriptor, so a caller's ``out=`` stream keeps its own (L.5b
    item 6, review L.5c item 1).  A stream without a file descriptor (a
    test ``StringIO``) is left as it is.
    """
    fd = _watched_pipe_fd(sys.stdout)
    if fd is not None and _pipe_reader_gone(fd):
        _silence_closed_pipe(sys.stdout)


def _pipe_reader_gone(fd: int) -> bool:
    """Return whether the pipe's read end has hung up on ``fd`` right now.

    POSIX reports the hangup on the write end as read readiness (Linux
    POLLERR, macOS EV_EOF), which a zero-timeout poll sees without writing
    anything.  The poll is a ``selectors`` one, not a ``select`` call:
    ``kqueue`` and ``epoll`` carry no ``FD_SETSIZE`` cap, so a FIFO
    duplicated to any descriptor number is watched (review L.5c item 3).
    An error reads as no hangup: the detection falls to the write path.
    """
    try:
        with selectors.DefaultSelector() as watcher:
            watcher.register(fd, selectors.EVENT_READ)
            return bool(watcher.select(0))
    except (OSError, ValueError):
        return False


async def _watch_pipe_hangup(fd: int, pipe_closed: asyncio.Event) -> None:
    """Set ``pipe_closed`` when the output pipe's reader hangs up (m29, L.5b item 1).

    ``| head`` closes the pipe after its lines and a healthy keepalive
    produces no event, so the closed reader cannot be waited for at the next
    write — the hangup is watched on the descriptor instead, a zero-timeout
    poll every :data:`_HANGUP_POLL_SECONDS` until it reports.
    """
    while not pipe_closed.is_set():
        if _pipe_reader_gone(fd):
            pipe_closed.set()
            return
        await asyncio.sleep(_HANGUP_POLL_SECONDS)


def _subscribe_formatters(
    client: MiniserverClient,
    structure: Structure,
    selected: frozenset[str] | None,
    args: argparse.Namespace,
    emit: Callable[[str], None],
) -> None:
    """Print every selected state and event, one flushed line each (m29).

    ``| head`` closes the pipe after its lines; the next print then raises
    ``BrokenPipeError`` inside the subscriber, where the session's callback
    guard would swallow it and the CLI would listen forever — so the error
    sets ``pipe_closed`` instead.  A stream that stays quiet after its last
    line is covered by the hangup watcher (L.5b item 1) — a healthy
    keepalive produces no event to print.  The flush makes every line
    visible before the reader goes.
    """

    def on_state(uuid: str) -> Callable[[StateValue], None]:
        return lambda state: emit(formatters.state_line(structure, uuid, state, args.format))

    def on_event(event: SessionEvent) -> None:
        uuid = getattr(event, "uuid", None)
        if selected is not None and isinstance(uuid, str) and uuid.lower() not in selected:
            return
        emit(formatters.event_line(structure, event, args.format))

    for uuid in _state_uuids(structure, selected):
        client.subscribe(uuid, on_state(uuid))
    client.subscribe_events(on_event)


async def _listen_until_closed(args: argparse.Namespace, out: TextIO, pipe_closed: asyncio.Event) -> None:
    """Wait for the duration to end, or for the reader to go (m29, L.5b item 1).

    The hangup watcher runs beside the wait: a quiet stream emits nothing
    after its last line, so the closed pipe of ``| head`` is detected on the
    descriptor itself, not at the next write.  The watcher is cancelled on
    every way out of here.
    """
    hangup_fd = _watched_pipe_fd(out)
    watcher: asyncio.Task[None] | None = None
    if hangup_fd is not None:
        watcher = asyncio.create_task(_watch_pipe_hangup(hangup_fd, pipe_closed))
    try:
        if args.duration > 0:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(pipe_closed.wait(), args.duration)
        else:
            await pipe_closed.wait()
    finally:
        if watcher is not None:
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher


async def _raw(args: argparse.Namespace, out: TextIO, stdin: TextIO) -> int:
    async with _http(args) as http:
        client = _client(http, args, stdin)
        pipe_closed = asyncio.Event()

        def emit(line: str) -> None:
            """Print one line and flush it; a closed reader ends the listen (m29)."""
            try:
                print(line, file=out, flush=True)
            except BrokenPipeError:
                pipe_closed.set()

        try:
            await client.connect()
            structure = _structure(client)
            selected = formatters.selected_states(structure, args.uuid)
            _subscribe_formatters(client, structure, selected, args, emit)
            await client.start_updates()
            await _listen_until_closed(args, out, pipe_closed)
        finally:
            await record.end_session(client)
    return 0


async def _pretty(args: argparse.Namespace, out: TextIO, stdin: TextIO) -> int:
    async with _http(args) as http:
        client = _client(http, args, stdin)
        try:
            await client.connect()
            await client.start_updates()
            snapshot = client.snapshot()
            structure = _structure(client)
            states = snapshot.states if snapshot is not None else {}
            values = {uuid.lower(): state for uuid, state in states.items()}
            tree = formatters.control_tree(structure, values, selected=formatters.selected_states(structure, args.uuid))
            print(formatters.render_tree(tree, args.format), file=out)
        finally:
            await record.end_session(client)
    return 0


async def _info(args: argparse.Namespace, out: TextIO, stdin: TextIO) -> int:
    async with _http(args) as http:
        client = _client(http, args, stdin)
        try:
            await client.connect()
            block = formatters.info_block(
                _structure(client),
                firmware=client.probe.version if client.probe is not None else None,
                https_status=client.https_status,
                token_rights=client.token_rights,
            )
            print(formatters.render_info(block, args.format), file=out)
        finally:
            await record.end_session(client)
    return 0


async def _web(args: argparse.Namespace, out: TextIO, stdin: TextIO) -> int:
    async with _http(args) as http:
        client = _client(http, args, stdin)
        try:
            await client.connect()
            structure = _structure(client)
            view = web.LiveView(structure, selected=formatters.selected_states(structure, args.uuid))
            for uuid in _state_uuids(structure, view.selected):
                client.subscribe(uuid, view.updater(uuid))
            await client.start_updates()
            runner = await web.serve(view, args.web_port)
            try:
                print(f"serving http://127.0.0.1:{web.bound_port(runner)}/ (Ctrl-C to stop)", file=out)
                await _wait(args.duration)
            finally:
                await runner.cleanup()
        finally:
            await record.end_session(client)
    return 0


async def _discover(args: argparse.Namespace, out: TextIO, _stdin: TextIO) -> int:
    found = await discover(args.timeout)
    if found is None:
        print("no Miniserver answered the LoxLIVE probe", file=out)
        return _EXIT_NOT_FOUND
    if args.format == "json":
        print(json.dumps({"ip": found.ip, "port": found.port, "mac": found.mac}), file=out)
    else:
        print(f"{found.ip}:{found.port}" + (f"  mac {found.mac}" if found.mac else ""), file=out)
    return 0


async def _record(args: argparse.Namespace, out: TextIO, stdin: TextIO) -> int:
    if args.out.exists() and any(args.out.iterdir()):
        print(f"{args.out} exists and is not empty; a recording never overwrites an entry", file=out)
        return _EXIT_ERROR
    tap = record.FrameTap()
    async with _http(args, ws_response_class=record.tapped_ws_response_class(tap)) as http:
        client = _client(http, args, stdin)
        document, firmware, generation = await record.record_session(client, tap, duration=args.duration)
    entry = record.build_entry(
        structure=document,
        frames=tap.frames,
        seed=os.environ.get(SEED_ENV) or secrets.token_hex(16),
        firmware=firmware,
        generation=generation,
        duration=args.duration,
        today=record.capture_date(),
    )
    try:
        written = record.write_entry(entry, args.out)
    except FileExistsError as exc:
        print(str(exc), file=out)
        return _EXIT_ERROR
    print(f"anonymised: {', '.join(f'{k}={v}' for k, v in entry.report.items())}", file=out)
    print(f"dropped: {', '.join(f'{k}={v}' for k, v in sorted(entry.dropped.items())) or 'nothing'}", file=out)
    for path in written:
        print(f"wrote {path}", file=out)
    print(
        "next: review the entry with scripts/record-checklist.md before sharing it; never commit a hardware recording",
        file=out,
    )
    return 0


_HANDLERS: Final = {
    "raw": _raw,
    "pretty": _pretty,
    "web": _web,
    "info": _info,
    "discover": _discover,
    "record": _record,
}


async def run(argv: Sequence[str], *, out: TextIO | None = None, stdin: TextIO | None = None) -> int:
    """Parse ``argv`` and run one subcommand on the running loop.

    Args:
        argv: The arguments without the program name.
        out: Where results go (default ``sys.stdout``).
        stdin: Where an interactive prompt would read (default ``sys.stdin``).

    Returns:
        The exit status: ``0`` success, ``1`` an error, ``2`` a usage error (argparse), ``3`` nothing discovered.
    """
    args = build_parser().parse_args(list(argv))
    target = out if out is not None else sys.stdout
    try:
        return await _HANDLERS[args.command](args, target, stdin if stdin is not None else sys.stdin)
    except (LoxoneError, AnonymiserError, OSError) as exc:
        # The library's messages carry no secret (transport §9); the class name tells what failed.
        sys.stderr.write(f"aioloxone {args.command}: {type(exc).__name__}: {exc}\n")
        return _EXIT_ERROR


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``aioloxone`` console script (also ``python -m aioloxone``).

    The process's own stdout is this entry point's to protect: when the run
    ended with the pipe's reader gone (``| head``), stdout is pointed at
    devnull here, before the interpreter's shutdown flush would fail on it
    (m29).  ``run`` itself never rewrites a stream's descriptor, so a
    library caller's ``out=`` — a ``redirect_stdout`` writer included, even
    when it *is* ``sys.stdout`` — keeps its descriptor (review L.5c item 1).
    """
    try:
        status = asyncio.run(run(sys.argv[1:] if argv is None else argv))
    except KeyboardInterrupt:
        return _EXIT_INTERRUPTED
    _silence_dead_stdout()
    return status
