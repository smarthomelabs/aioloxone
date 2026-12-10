"""WP-H.5 / A-11: the opencode patch parser must name every destination a patch writes.

``apply_patch`` renames with a ``*** Move to:`` line and many tools emit CRLF,
indentation or lower-case markers; the pre-patch parser read only
``*** Update|Add|Delete File:`` and an anchored ``--- a/…\\S+$``, so a
protected file moved into place (`*** Move to: scripts/guard/_policy.py`)
parsed as *nothing* and the write reached no path rule at all. It also left a
trailing ``\\r`` on every CRLF name, and refused git headers that carry a tab
and timestamp.

The tests drive the *shipped* parser: patch 22 exports ``patchPaths`` from
``.opencode/plugins/guard.ts`` and these tests import that module with node,
round-tripping generated apply_patch bodies (hypothesis) and real ``git diff``
output through it. Skipped when node is absent.
"""

from __future__ import annotations

import atexit
import json
import os
import select
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import IO, TYPE_CHECKING

import pytest
from hypothesis import HealthCheck, given, settings

if TYPE_CHECKING:
    from collections.abc import Callable
from hypothesis import strategies as st
from patch22_support import isolated_env, materialize

pytest.importorskip("hypothesis")

NODE = shutil.which("node")
if NODE is None:  # pragma: no cover - environment without node
    pytest.skip("node is required to import the plugin", allow_module_level=True)
NODE_BIN: str = NODE

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def patch22_tree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The shipped attachment applied to HEAD (see ``patch22_support``)."""
    return materialize(REPO_ROOT, tmp_path_factory.mktemp("patch22-parser"))


_DRIVER = """
import { patchPaths } from %s
import { createInterface } from "node:readline"
const lines = createInterface({ input: process.stdin, crlfDelay: Infinity })
for await (const line of lines) {
  if (!line.trim()) continue
  const text = JSON.parse(line).patchText
  process.stdout.write(JSON.stringify(patchPaths("apply_patch", { patchText: text })) + "\\n")
}
"""

#: A parser that sends half a reply, stalls past any deadline, and only then finishes it.
_STRANGLED_PLUGIN = """\
import { writeSync } from "node:fs"
export function patchPaths() {
  writeSync(1, '["src/a.py')
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 5000)
  return []
}
"""

#: A parser that will not answer until what it wrote to stderr has been read away.
_CHATTY_PLUGIN = """\
import { writeSync } from "node:fs"
export function patchPaths() {
  const noise = Buffer.from("noise line\\n".repeat(95000) + "chatty marker\\n")
  let written = 0
  while (written < noise.length) written += writeSync(2, noise, written)
  return ["src/a.py"]
}
"""


#: How much of the child's stderr a worker keeps for a failure message: the
#: tail only, so a long-lived worker does not hold every byte it ever wrote
#: (review L.9c item 2).
_STDERR_TAIL_BYTES = 4096


class _PluginError(AssertionError):
    """A failed parser request: the process behind it is closed and evicted."""


class _Plugin:
    """The shipped ``patchPaths`` behind one node process, asked one patch at a time.

    Starting node costs an order of magnitude more than the parse it performs —
    the plugin is a TypeScript module, so node strips types on import — and the
    property test below asks about forty patches plus one per regression row, so
    the module keeps one process and pipes each request into it. A request is
    one JSON line and its answer is one line back.

    The process is alive or it is gone, never half-used: a failed request closes
    it, and :func:`parse_through_plugin` drops it from the cache, so the next
    request starts a fresh one whatever order the tests run in. Every wait on
    the child answers to one deadline per request — the readiness check, the
    read of the reply line, and the reap at the end — so a parser that sends
    half a reply and stalls is a failed test, not a hang and not a half answer
    silently completed by a later one. A thread drains stderr as it comes, so a
    chatty child cannot fill its pipe and stall waiting for a reader, and what
    it said is kept for the failure message.
    """

    def __init__(self, plugin: Path) -> None:
        self.plugin = plugin
        self.deadline = _ANSWER_TIMEOUT_SECONDS
        self._deadline_at = 0.0
        self._stderr = bytearray()
        self._stderr_reader: threading.Thread | None = None
        self._closed = False
        driver = _DRIVER.replace("%s", json.dumps(plugin.resolve().as_uri()))
        self._proc = subprocess.Popen(  # the shipped parser is a TypeScript module run by node
            [NODE_BIN, "--input-type=module", "--no-warnings", "-e", driver],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=isolated_env(),
        )
        if self._proc.stderr is not None:
            self._stderr_reader = threading.Thread(target=self._drain_stderr, daemon=True)
            self._stderr_reader.start()

    def _drain_stderr(self) -> None:
        """Copy the child's stderr into ``_stderr`` until the child closes it."""
        reader = self._proc.stderr
        assert reader is not None, "the drain thread is only started for a child with stderr"
        while chunk := os.read(reader.fileno(), 65536):
            self._stderr.extend(chunk)
            del self._stderr[:-_STDERR_TAIL_BYTES]  # keep the tail only

    def _stderr_text(self) -> str:
        """The tail of what the child wrote to stderr, for a failure message."""
        return self._stderr.decode("utf-8", "replace")[-400:]

    def _wait_readable(self, stdout: IO[bytes]) -> bool:
        """Wait for *stdout* to hold a byte, within the request's deadline as a whole."""
        remaining = self._deadline_at - time.monotonic()
        if remaining <= 0:
            return False
        return bool(select.select([stdout], [], [], remaining)[0])

    def names(self, patch_text: str) -> list[str]:
        """Return the destinations ``patchPaths`` names for *patch_text*."""
        stdin, stdout = self._proc.stdin, self._proc.stdout
        assert stdin is not None, "the parser process has no stdin"
        assert stdout is not None, "the parser process has no stdout"
        try:
            stdin.write((json.dumps({"patchText": patch_text}) + "\n").encode())
            stdin.flush()
        except OSError as exc:
            self.close()
            msg = f"the plugin parser is not running ({self._proc.returncode}): {self._stderr_text()}"
            raise _PluginError(msg) from exc
        self._deadline_at = time.monotonic() + self.deadline  # one budget: readiness and the reply
        if not self._wait_readable(stdout):
            self.close()
            msg = f"the plugin parser did not answer within {self.deadline:.0f} s: {self.plugin}"
            raise _PluginError(msg)
        reply = self._readline(stdout)
        try:
            result: list[str] = json.loads(reply)
        except json.JSONDecodeError as exc:
            self.close()
            msg = f"the plugin parser answered with something that is not a list of names: {reply[:200]!r}"
            raise _PluginError(msg) from exc
        return result

    def _readline(self, stdout: IO[bytes]) -> str:
        """Read one complete reply line, within the request's deadline as a whole.

        The line is assembled one byte at a time straight from the file
        descriptor, so a byte that never arrives is a timeout like any other
        and no buffered read ahead can strand bytes where ``select`` cannot see
        them. EOF, and a partial line that stalls past the deadline, both end
        the request: the answer can never be completed, so the child is killed
        rather than left for a later request to pair its reply with.
        """
        reply = bytearray()
        while True:
            if not self._wait_readable(stdout):
                self.close()
                msg = (
                    f"the plugin parser sent {len(reply)} byte(s) of a reply and then "
                    f"nothing within {self.deadline:.0f} s: {self.plugin}"
                )
                raise _PluginError(msg)
            byte = os.read(stdout.fileno(), 1)
            if not byte:
                self.close()
                msg = f"the plugin parser exited ({self._proc.returncode}): {self._stderr_text()}"
                raise _PluginError(msg)
            if byte == b"\n":
                return reply.decode()
            reply.extend(byte)

    def close(self) -> None:
        """End the request loop: close stdin, reap the child, release every pipe.

        Idempotent, and it takes the worker's own ``atexit`` hook with it, so an
        evicted worker is not kept alive — process object, pipes and all —
        until the interpreter exits (review L.9c item 1).
        """
        if self._closed:
            return
        self._closed = True
        atexit.unregister(self.close)
        if self._proc.stdin is not None:
            self._proc.stdin.close()
        if self._proc.poll() is None:
            try:
                self._proc.wait(timeout=self.deadline)
            except subprocess.TimeoutExpired:  # a parser that ignores EOF is killed, not waited for
                self._proc.kill()
                self._proc.wait()
        if self._stderr_reader is not None:
            self._stderr_reader.join(timeout=self.deadline)
        if self._proc.stdout is not None:
            self._proc.stdout.close()
        if self._proc.stderr is not None and not (self._stderr_reader and self._stderr_reader.is_alive()):
            self._proc.stderr.close()


def parse_through_plugin(plugin: Path, patch_text: str) -> list[str]:
    """Run the shipped ``patchPaths`` over *patch_text* and return its names.

    The module keeps one parser process per plugin path, started on first use.
    A request that fails — a parser that died, a timeout, a reply that is not a
    list of names — closes that process and drops it from the cache, so the
    next request starts a fresh one and no later test inherits the failure,
    whatever order pytest runs them in.
    """
    key = plugin.resolve()
    worker = _parser(key)
    try:
        return worker.names(patch_text)
    except BaseException:
        worker.close()
        if _PARSERS.get(key) is worker:
            del _PARSERS[key]
        raise


#: How long one parse may take before the parser is declared dead rather than hung.
_ANSWER_TIMEOUT_SECONDS = 60.0

#: The parser processes this module has started, one per plugin path.
_PARSERS: dict[Path, _Plugin] = {}


def _parser(plugin: Path) -> _Plugin:
    """The module's one parser process for *plugin*, started on first use."""
    key = plugin.resolve()
    if key not in _PARSERS:
        _PARSERS[key] = _Plugin(key)
        atexit.register(_PARSERS[key].close)
    return _PARSERS[key]


def git_diff(tmp_path: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],  # noqa: S607
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
        env={**isolated_env(), "GIT_CONFIG_GLOBAL": "/dev/null"},
    )
    return proc.stdout


@pytest.fixture
def diff_repo(tmp_path: Path) -> Path:
    subprocess.run(
        ["git", "init", "-q", str(tmp_path)],  # noqa: S607
        check=True,
        env=isolated_env(),
    )
    return tmp_path


# --- targeted regressions (each pins one red-team A-11 spelling) -------------


def test_move_destination_is_named(patch22_tree: Path) -> None:
    body = (
        "*** Begin Patch\n"
        "*** Move to: scripts/guard/_policy.py\n"
        "*** Update File: notes/tmp.md\n"
        "@@\n"
        "-old\n"
        "+new\n"
        "*** End Patch\n"
    )
    names = parse_through_plugin(patch22_tree / ".opencode/plugins/guard.ts", body)
    assert "scripts/guard/_policy.py" in names
    assert "notes/tmp.md" in names


def test_crlf_patch_carries_no_trailing_cr(patch22_tree: Path) -> None:
    body = "*** Begin Patch\r\n*** Update File: src/a.py\r\n@@\r\n+x\r\n*** End Patch\r\n"
    assert parse_through_plugin(patch22_tree / ".opencode/plugins/guard.ts", body) == ["src/a.py"]


def test_indented_and_lowercase_markers_are_named(patch22_tree: Path) -> None:
    body = "   *** update file: docs/b.py\n"
    assert parse_through_plugin(patch22_tree / ".opencode/plugins/guard.ts", body) == ["docs/b.py"]


def test_git_header_with_tab_timestamp_is_named(patch22_tree: Path) -> None:
    body = (
        "--- scripts/guard/_policy.py\t2026-11-04 10:00:00 +0100\n"
        "+++ scripts/guard/_policy.py\t2026-11-05 09:00:00 +0100\n"
    )
    names = parse_through_plugin(patch22_tree / ".opencode/plugins/guard.ts", body)
    assert names == ["scripts/guard/_policy.py"]


def test_dev_null_headers_stay_out(patch22_tree: Path) -> None:
    body = "--- /dev/null\n+++ b/src/new.py\n"
    assert parse_through_plugin(patch22_tree / ".opencode/plugins/guard.ts", body) == ["src/new.py"]


# --- real git diffs round-trip -------------------------------------------------


def test_real_git_edit_diff(patch22_tree: Path, diff_repo: Path) -> None:
    (diff_repo / "src").mkdir()
    (diff_repo / "src" / "a.py").write_text("one\n", encoding="utf-8")
    git_diff(diff_repo, "add", "-A")
    git_diff(diff_repo, "-c", "user.name=t", "-c", "user.email=t@e.invalid", "commit", "-qm", "base")
    (diff_repo / "src" / "a.py").write_text("two\n", encoding="utf-8")
    diff = git_diff(diff_repo, "diff")
    assert parse_through_plugin(patch22_tree / ".opencode/plugins/guard.ts", diff) == ["src/a.py"]


def test_real_git_rename_diff(patch22_tree: Path, diff_repo: Path) -> None:
    (diff_repo / "src").mkdir()
    (diff_repo / "src" / "a.py").write_text("content\n", encoding="utf-8")
    git_diff(diff_repo, "add", "-A")
    git_diff(diff_repo, "-c", "user.name=t", "-c", "user.email=t@e.invalid", "commit", "-qm", "base")
    git_diff(diff_repo, "mv", "src/a.py", "src/b.py")
    diff = git_diff(diff_repo, "diff", "--cached", "-M", "--find-renames")
    names = parse_through_plugin(patch22_tree / ".opencode/plugins/guard.ts", diff)
    assert {"src/a.py", "src/b.py"} <= set(names)


# --- the parser process: a failure evicts it, a stall cannot hold the reply ---


def test_a_failed_parser_is_evicted_and_the_next_request_starts_fresh(
    patch22_tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A parser that dies mid-request is evicted and reaped; the next request starts a new one."""
    plugin = patch22_tree / ".opencode/plugins/guard.ts"
    key = plugin.resolve()
    body = (
        "*** Begin Patch\n"
        "*** Move to: scripts/guard/_policy.py\n"
        "*** Update File: notes/tmp.md\n"
        "@@\n"
        "-old\n"
        "+new\n"
        "*** End Patch\n"
    )
    worker = _parser(key)
    real_names = _Plugin.names

    def crash(self: _Plugin, patch_text: str) -> list[str]:
        """Only the first, poisoned worker dies; a fresh one answers for real."""
        if self is worker:
            self._proc.kill()
            self._proc.wait()
            failure = RuntimeError("synthetic parser failure")
            raise failure
        return real_names(self, patch_text)

    monkeypatch.setattr(_Plugin, "names", crash)
    with pytest.raises(RuntimeError, match="synthetic parser failure"):
        parse_through_plugin(plugin, body)
    assert key not in _PARSERS, "the failed worker is evicted, not kept for the next request"
    assert worker._proc.poll() is not None, "the failed worker is reaped"  # noqa: SLF001 - this module's own process
    assert set(parse_through_plugin(plugin, body)) == {"scripts/guard/_policy.py", "notes/tmp.md"}
    assert _PARSERS[key] is not worker, "the next request started a fresh parser"


def test_a_partial_reply_cannot_hold_the_request_past_the_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reply that starts and then stalls fails within the deadline; it is never waited for."""
    monkeypatch.setattr(sys.modules[__name__], "_ANSWER_TIMEOUT_SECONDS", 1.0)
    plugin = tmp_path / "strangled.mjs"
    plugin.write_text(_STRANGLED_PLUGIN, encoding="utf-8")
    worker = _Plugin(plugin)
    try:
        started = time.monotonic()
        with pytest.raises(_PluginError, match="the plugin parser"):
            worker.names("*** Update File: src/a.py\n@@\n+x\n")
        elapsed = time.monotonic() - started
        assert elapsed < 3.5, f"the deadline bounds the whole read, not the first readiness check ({elapsed:.1f} s)"
    finally:
        worker.close()
    assert worker._proc.poll() is not None, "the stalled worker is reaped, not left for a later request"  # noqa: SLF001


def test_a_chatty_parser_cannot_stall_the_reply(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A parser that will not answer until its stderr is read away still answers: stderr is drained."""
    monkeypatch.setattr(sys.modules[__name__], "_ANSWER_TIMEOUT_SECONDS", 5.0)
    plugin = tmp_path / "chatty.mjs"
    plugin.write_text(_CHATTY_PLUGIN, encoding="utf-8")
    worker = _Plugin(plugin)
    try:
        assert worker.names("*** Update File: src/a.py\n@@\n+x\n") == ["src/a.py"]
    finally:
        worker.close()
    assert "chatty marker" in worker._stderr_text(), "the drained stderr is kept for the failure message"  # noqa: SLF001


def test_a_long_lived_parser_keeps_only_a_stderr_tail(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Review L.9c item 2: the shared worker keeps a bounded tail, not every byte.

    Three requests to the chatty parser wrote about 3 MB of stderr, all of it
    retained for the worker's lifetime; the tail it keeps now is bounded and
    still ends with what the child said last.
    """
    monkeypatch.setattr(sys.modules[__name__], "_ANSWER_TIMEOUT_SECONDS", 5.0)
    plugin = tmp_path / "chatty.mjs"
    plugin.write_text(_CHATTY_PLUGIN, encoding="utf-8")
    worker = _Plugin(plugin)
    try:
        for _ in range(3):
            assert worker.names("*** Update File: src/a.py\n@@\n+x\n") == ["src/a.py"]
    finally:
        worker.close()
    kept = worker._stderr  # noqa: SLF001 - this module's own worker
    assert len(kept) <= _STDERR_TAIL_BYTES
    assert kept.endswith(b"chatty marker\n")


def test_closing_a_worker_releases_its_exit_hook_and_pipes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Review L.9c item 1: an evicted worker is released now, not at interpreter exit.

    Each replacement used to leave the old worker's bound ``close`` registered
    with ``atexit`` — keeping the worker and its pipes alive until pytest
    exited — and a child that had already exited kept stdout and stderr open.
    """
    monkeypatch.setattr(sys.modules[__name__], "_ANSWER_TIMEOUT_SECONDS", 5.0)
    # The exit hooks are observed through register/unregister, not through
    # CPython's private atexit._ncallbacks(): on 3.13 that count keeps the
    # unregistered slot (it only drops on 3.14), so it cannot show a release.
    # unregister drops every entry equal to the callable, as CPython's does.
    hooks: list[Callable[[], object]] = []

    def register(func: Callable[[], object]) -> Callable[[], object]:
        hooks.append(func)
        return func

    def unregister(func: Callable[[], object]) -> None:
        hooks[:] = [hook for hook in hooks if hook != func]

    monkeypatch.setattr(atexit, "register", register)
    monkeypatch.setattr(atexit, "unregister", unregister)
    plugin = tmp_path / "chatty.mjs"
    plugin.write_text(_CHATTY_PLUGIN, encoding="utf-8")
    worker = _parser(plugin)
    try:
        assert hooks == [worker.close]
        worker._proc.kill()  # noqa: SLF001 - the child exits before the worker is closed
        worker._proc.wait()  # noqa: SLF001
    finally:
        _PARSERS.pop(plugin.resolve(), None)
        worker.close()
    assert hooks == [], "the closed worker's exit hook is gone"
    proc = worker._proc  # noqa: SLF001
    assert proc.stdin is not None
    assert proc.stdin.closed
    assert proc.stdout is not None
    assert proc.stdout.closed
    assert proc.stderr is not None
    assert proc.stderr.closed
    worker.close()  # idempotent


# --- property: whatever the parser claims, it names exactly (hypothesis) ------

_SEG = st.from_regex(r"[A-Za-z0-9._-]{1,8}", fullmatch=True).filter(lambda s: s not in {".", ".."})
_PATH = st.lists(_SEG, min_size=1, max_size=3).map("/".join)
_OP = st.sampled_from(["Update File", "Add File", "Delete File", "Move to", "update file", "  MOVE TO"])


@st.composite
def apply_patch_body(draw: st.DrawFn, /) -> tuple[str, list[str]]:
    """A generated apply_patch body plus the destinations it names."""
    ops = draw(st.lists(_OP, min_size=1, max_size=4))
    paths = draw(st.lists(_PATH, min_size=len(ops), max_size=len(ops)))
    crlf = draw(st.booleans())
    eol = "\r\n" if crlf else "\n"
    lines = ["*** Begin Patch"]
    for op, path in zip(ops, paths, strict=True):
        lines.append(f"*** {op}: {path}")
        if not op.lower().startswith("move"):
            lines.extend(["@@", "+added line"])
    lines.append("*** End Patch")
    return eol.join(lines) + eol, paths


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(apply_patch_body())
def test_parser_names_every_generated_destination(patch22_tree: Path, case: tuple[str, list[str]]) -> None:
    body, paths = case
    names = parse_through_plugin(patch22_tree / ".opencode/plugins/guard.ts", body)
    assert set(names) == {p for p in paths if "*" not in p}
    assert all("\r" not in name for name in names)
