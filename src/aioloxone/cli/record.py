"""``aioloxone record``: capture a read-only session as an anonymised corpus entry.

The recorder connects like any client, stores the structure and the frames of
a fixed number of seconds, and writes one corpus entry in the format of
``docs/corpus.md`` (``schema/corpus-v1.json``): ``meta.json``,
``structure.json`` and ``frames.jsonl``.

What it guarantees, in order:

1. **Read-only.** It sends what a session sends to connect and to stay
   connected — nothing else. No ``io``/``ios`` command exists on this path.
2. **Nothing raw touches the disk.** Every frame and the structure pass
   through :class:`~aioloxone.anonymise.Anonymiser` in memory; then *every*
   payload — ``structure.json``, each ``frames.jsonl`` line and
   ``meta.json`` — passes through :func:`redact_for_disk`, the one CG-3 hook
   built on :func:`aioloxone.redaction.redacted_payload` (owner ruling CG-3,
   2026-11-01: the recorder always redacts; there is no flag that turns
   either step off). Then the anonymiser's self-check scans all of it, and
   only when it passes is anything written.
3. **What is kept of the wire.** Recording starts with
   ``enablebinstatusupdate``. Kept: the event tables and header-only frames
   the Miniserver sends (the stream a fake replays after
   ``enablebinstatusupdate``, testing §6.1), and the two plain commands a
   reader sends, ``keepalive`` and ``enablebinstatusupdate``. Dropped: every
   text reply (auth replies carry keys, salts and tokens; a replayed reply
   to a command the replaying client never sent would be noise), every
   other command (they are encrypted or carry a hash), and every file
   (the structure is stored once, as ``structure.json``). The counts of
   what was dropped land in ``meta.json``'s notes.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from struct import Struct
from typing import TYPE_CHECKING, Any, Final, Literal

import aiohttp

from aioloxone.anonymise import ANONYMISER_TOOL, ANONYMISER_VERSION, Anonymiser, AnonymiserError
from aioloxone.protocol.framing import MessageType
from aioloxone.redaction import is_personal_section, redacted_payload
from aioloxone.structure import MiniserverType

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from pathlib import Path

    from aioloxone.transport import MiniserverClient

__all__ = [
    "FrameTap",
    "Recording",
    "TappedFrame",
    "build_entry",
    "end_session",
    "record_session",
    "redact_for_disk",
    "tapped_ws_response_class",
    "write_entry",
]

_HEADER: Final = Struct("<BBBBI")
_HEADER_SIZE: Final[int] = 8
_HEADER_BYTE: Final[int] = 0x03
#: Identifiers whose header announces no body (protocol §2.2).
_BODYLESS: Final[frozenset[int]] = frozenset({MessageType.OUT_OF_SERVICE, MessageType.KEEPALIVE})
#: The two plain commands a reading client sends after the stream is armed.
_KEPT_COMMANDS: Final[frozenset[str]] = frozenset({"keepalive", "jdev/sps/enablebinstatusupdate"})
#: ``meta.json``'s generation enum (``schema/corpus-v1.json``) per structure generation.
_GENERATIONS: Final[Mapping[MiniserverType, str]] = {
    MiniserverType.GEN1: "gen1",
    MiniserverType.GEN2: "gen2",
    MiniserverType.GO_GEN1: "go",
    MiniserverType.GO_GEN2: "go",
    MiniserverType.COMPACT: "compact",
}
#: A camelCase identifier key of the raw document (``serialNr``, ``currentUser``).
_CAMEL_KEY: Final = re.compile(r"[a-z][a-z0-9]*(?:[A-Z][a-z0-9]*)+")
#: The one section whose raw name is not its rule-set name spelled in snake_case.
_SECTION_ALIASES: Final[Mapping[str, str]] = {"cats": "categories"}

#: The reservation and permission modes of one recording entry [P].
_RESERVATION_NAME: Final[str] = ".recording"
_DIRECTORY_MODE: Final[int] = 0o700
_FILE_MODE: Final[int] = 0o600


@dataclass(frozen=True, slots=True)
class TappedFrame:
    """One logical frame seen on the socket.

    Attributes:
        t: Seconds since recording started.
        direction: ``in`` from the Miniserver, ``out`` from the client.
        data: A text message, or a header with its body (the corpus's logical form).
            Not anonymised yet, so it is left out of the ``repr``.
        file: The frame is a file body (header identifier 1); never kept.
    """

    t: float
    direction: Literal["in", "out"]
    data: bytes | str = field(repr=False)
    file: bool = False


@dataclass(slots=True)
class FrameTap:
    """Collects the frames of one websocket into the corpus's logical form.

    The Miniserver sends every message as a header message followed by its
    body (protocol §1.1); the tap joins the two into one logical frame, the
    form ``frames.jsonl`` stores (``docs/corpus.md``). A header that announces
    no body (keepalive, out-of-service, an estimated header replaced by the
    exact one) is a frame of its own. The frames are raw until the recording is
    anonymised, so neither they nor the pending header are in the ``repr``.
    """

    monotonic: Callable[[], float] = time.monotonic
    frames: list[TappedFrame] = field(default_factory=list, repr=False)
    _armed: bool = False
    _start: float = 0.0
    _pending: bytes | None = field(default=None, repr=False)

    def arm(self) -> None:
        """Start keeping frames; ``t`` counts from now."""
        self._armed = True
        self._start = self.monotonic()

    def disarm(self) -> None:
        """Stop keeping frames."""
        self._armed = False

    def _now(self) -> float:
        return round(max(0.0, self.monotonic() - self._start), 3)

    def _keep(self, direction: Literal["in", "out"], data: bytes | str, *, file: bool = False) -> None:
        if self._armed:
            self.frames.append(TappedFrame(t=self._now(), direction=direction, data=data, file=file))

    def received(self, kind: aiohttp.WSMsgType, data: object) -> None:
        """Feed one message the socket delivered (text or binary; control frames are ignored)."""
        if kind is aiohttp.WSMsgType.BINARY and isinstance(data, bytes):
            self._binary(data)
        elif kind is aiohttp.WSMsgType.TEXT and isinstance(data, str):
            header, self._pending = self._pending, None
            self._keep("in", data, file=header is not None and header[1] == MessageType.BINARY_FILE)

    def _binary(self, data: bytes) -> None:
        if len(data) == _HEADER_SIZE and data[0] == _HEADER_BYTE:
            if self._pending is not None:
                self._keep("in", self._pending)  # a header nothing followed: estimated, or bodyless
            _, identifier, _, _, length = _HEADER.unpack(data)
            if length == 0 or identifier in _BODYLESS:
                self._pending = None
                self._keep("in", data)
            else:
                self._pending = data
            return
        header, self._pending = self._pending, None
        if header is None:
            self._keep("in", data)  # not preceded by a header: the anonymiser refuses it
            return
        self._keep("in", header + data, file=header[1] == MessageType.BINARY_FILE)

    def sent(self, text: str) -> None:
        """Feed one text message the client sent."""
        self._keep("out", text)


def tapped_ws_response_class(tap: FrameTap) -> type[aiohttp.ClientWebSocketResponse]:
    """Return a websocket response class that copies every message into ``tap``.

    Passed as ``ws_response_class`` to the recorder's own
    ``aiohttp.ClientSession``: the session and the transport stay untouched,
    and the copy happens below them, exactly where the wire is.
    """

    class _TappedResponse(aiohttp.ClientWebSocketResponse):
        async def receive(self, timeout: float | None = None) -> aiohttp.WSMessage:  # noqa: ASYNC109 - aiohttp's signature
            message = await super().receive(timeout)
            tap.received(message.type, message.data)
            return message

        async def send_str(self, data: str, compress: int | None = None) -> None:
            tap.sent(data)
            await super().send_str(data, compress=compress)

    return _TappedResponse


def _rule_spelling(key: str) -> str:
    """Spell one raw key the way the rule set does, without a list of fields.

    ``serialNr`` becomes ``serial_nr`` because every camelCase key is spelled
    in snake_case — the rule set decides what is marked, this only aligns the
    spelling. A raw personal section (``mediaServer``) keeps its raw name,
    which is how the rule set names it.
    """
    if key in _SECTION_ALIASES:
        return _SECTION_ALIASES[key]
    if is_personal_section(key) or _CAMEL_KEY.fullmatch(key) is None:
        return key
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", key).lower()


def _to_rule(node: object) -> object:
    """Copy ``node`` with every key in the rule set's spelling."""
    match node:
        case dict():
            pairs = [(_rule_spelling(key), _to_rule(child)) for key, child in node.items()]
            return dict(pairs)
        case list():
            return list(map(_to_rule, node))
        case _:
            return node


def _to_raw(original: object, redacted: object) -> object:
    """Put the raw key spelling back, walking the original beside its redacted copy.

    A key the hook left out (a whole-document block) stays out.
    """
    match original, redacted:
        case dict(), dict():
            kept = [(key, _rule_spelling(key)) for key in original]
            return {key: _to_raw(original[key], redacted[alias]) for key, alias in kept if alias in redacted}
        case list(), list():
            return list(map(_to_raw, original, redacted))
        case _:
            return redacted


def redact_for_disk(payload: object) -> Any:
    """Return ``payload`` redacted by the one rule set: the CG-3 hook every written payload passes.

    The raw structure document spells the personal fields in camelCase
    (``serialNr``, ``projectName``, ``currentUser``); the rule set
    (:data:`aioloxone.redaction.PERSONAL_FIELDS`) names them in snake_case. The
    hook aliases the keys to the rule set's spelling, calls
    :func:`~aioloxone.redaction.redacted_payload` — which marks every personal
    field and leaves every whole-document block (a control's ``details``) out —
    and restores the raw spelling. No caller can skip it: :func:`write_entry`
    is the only writer and calls it on every payload.
    """
    return _to_raw(payload, redacted_payload(_to_rule(payload)))


@dataclass(slots=True)
class Recording:
    """An anonymised, redacted corpus entry held in memory, ready to write.

    Attributes:
        meta: The ``meta.json`` object.
        structure: The ``structure.json`` object.
        frames: The ``frames.jsonl`` lines.
        report: The anonymiser's counts (for the operator; never an original).
        dropped: Frames not kept, by reason.
    """

    meta: dict[str, Any]
    structure: dict[str, Any]
    frames: list[dict[str, Any]]
    report: dict[str, int]
    dropped: dict[str, int]


def _frame_line(frame: TappedFrame, data: bytes | str) -> dict[str, Any]:
    import base64  # noqa: PLC0415 - only the writer needs it

    line: dict[str, Any] = {"t": frame.t, "dir": frame.direction}
    if isinstance(data, str):
        line.update(kind="text", text=data)
        return line
    line.update(kind="binary", header_b64=base64.b64encode(data[:_HEADER_SIZE]).decode())
    if len(data) > _HEADER_SIZE:
        line["payload_b64"] = base64.b64encode(data[_HEADER_SIZE:]).decode()
    return line


def _keep_reason(frame: TappedFrame) -> str | None:
    """Return why a frame is dropped, or ``None`` when it is kept (module docstring, point 3)."""
    if frame.file:
        return "files"
    if frame.direction == "out":
        return None if frame.data in _KEPT_COMMANDS else "commands"
    if isinstance(frame.data, str) or _logical_identifier(frame.data) == MessageType.TEXT:
        # Identifier 0 is a text message whatever websocket type carried its body
        # (protocol §3.4): a binary body behind a text header is a text reply too
        # (review P.11c item 4).
        return "text_replies"
    return None


def _logical_identifier(data: bytes) -> int | None:
    """Return the identifier of a logical binary frame's header, or ``None`` without one."""
    return data[1] if len(data) >= _HEADER_SIZE and data[0] == _HEADER_BYTE else None


def build_entry(  # noqa: PLR0913 - one argument per meta.json field the session knows
    *,
    structure: Mapping[str, Any],
    frames: list[TappedFrame],
    seed: int | str | bytes,
    firmware: str,
    generation: MiniserverType,
    duration: float,
    today: str,
) -> Recording:
    """Anonymise, redact and self-check one recording in memory.

    Args:
        structure: The raw structure document the session applied.
        frames: What the tap kept.
        seed: The anonymiser seed (never written).
        firmware: The firmware version text of the probe.
        generation: The Miniserver generation of the structure.
        duration: Seconds recorded.
        today: The capture date, ``YYYY-MM-DD``.

    Returns:
        The entry, every payload already through :func:`redact_for_disk`.

    Raises:
        AnonymiserError: the generation is unknown (a recorded entry must name it).
        AnonymiserLeakError: the self-check found an original value.
    """
    gen = _GENERATIONS.get(generation)
    if gen is None:
        message = "the structure names no known Miniserver generation; a recorded entry must name one"
        raise AnonymiserError(message)
    anonymiser = Anonymiser(seed, firmware=firmware)
    document = redact_for_disk(anonymiser.structure(structure))
    lines: list[dict[str, Any]] = []
    raw_frames: list[bytes | str] = []
    dropped: dict[str, int] = {}
    for frame in frames:
        reason = _keep_reason(frame)
        if reason is None:
            try:
                data = anonymiser.frame(frame.data)
            except AnonymiserError:
                reason = "unrewritable"
            else:
                raw_frames.append(data)
                lines.append(redact_for_disk(_frame_line(frame, data)))
                continue
        dropped[reason] = dropped.get(reason, 0) + 1
    report = anonymiser.report().as_dict()
    notes = (
        f"Recorded read-only with `aioloxone record` for {duration:g} s from enablebinstatusupdate; "
        f"anonymised ({anonymiser.report().summary()}); "
        f"dropped ({', '.join(f'{k}={v}' for k, v in sorted(dropped.items())) or 'nothing'})."
    )
    meta = redact_for_disk(
        {
            "schema": 1,
            "source": "recorded",
            "firmware": firmware,
            "generation": gen,
            "date": today,
            "evidence": "O",
            "redaction": {"tool": ANONYMISER_TOOL, "version": ANONYMISER_VERSION},
            "notes": notes,
        }
    )
    anonymiser.self_check(meta, *raw_frames, structure=document)
    return Recording(meta=meta, structure=document, frames=lines, report=report, dropped=dropped)


def write_entry(recording: Recording, out: Path) -> list[Path]:
    """Write one entry; the only place the recorder touches the disk.

    Every payload passes :func:`redact_for_disk` once more on its way out, so
    an entry built without :func:`build_entry` is still redacted.

    Args:
        recording: The entry built by :func:`build_entry`.
        out: The entry directory; it must not exist or be empty.

    Returns:
        The files written.

    Raises:
        FileExistsError: ``out`` exists and is not empty (a recording never
            overwrites evidence).
    """
    reservation = _reserve_destination(out)
    meta = out / "meta.json"
    structure = out / "structure.json"
    frames = out / "frames.jsonl"
    # Write the completion marker last. A failed write leaves the reservation [P].
    _write_exclusive(structure, _dump(redact_for_disk(recording.structure), indent=1))
    _write_exclusive(frames, "".join(_dump(redact_for_disk(line)) for line in recording.frames))
    _write_exclusive(meta, _dump(redact_for_disk(recording.meta), indent=2))
    reservation.unlink(missing_ok=True)
    return [meta, structure, frames]


def _reserve_destination(out: Path) -> Path:
    """Reserve one empty destination, returning its exclusive lock file [P]."""
    if out.exists() and any(out.iterdir()):
        raise _existing_entry(out)
    out.mkdir(mode=_DIRECTORY_MODE, parents=True, exist_ok=True)
    out.chmod(_DIRECTORY_MODE)
    reservation = out / _RESERVATION_NAME
    try:
        with reservation.open("x"):
            pass
    except FileExistsError as error:
        raise _existing_entry(out) from error
    # A writer that passed the first check before another finished must not
    # enter a directory which now contains a complete entry [P].
    if any(path.name != _RESERVATION_NAME for path in out.iterdir()):
        reservation.unlink(missing_ok=True)
        raise _existing_entry(out)
    return reservation


def _existing_entry(out: Path) -> FileExistsError:
    """Build the refusal shared by the pre-check and the atomic reservation."""
    return FileExistsError(f"{out} exists and is not empty; a recording never overwrites an entry")


def _write_exclusive(path: Path, text: str) -> None:
    """Write one new payload without replacing an existing file [P]."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _FILE_MODE)
    try:
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(descriptor, _FILE_MODE)
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                descriptor = -1  # the context manager now owns the descriptor
                stream.write(text)
        finally:
            if descriptor >= 0:
                os.close(descriptor)
    except BaseException:
        # Only a successful exclusive open above gives us a file to remove [P].
        path.unlink(missing_ok=True)
        raise


def _dump(payload: object, *, indent: int | None = None) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=indent, sort_keys=indent is not None) + "\n"


async def record_session(
    client: MiniserverClient,
    tap: FrameTap,
    *,
    duration: float,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> tuple[dict[str, Any], str, MiniserverType]:
    """Connect read-only, arm the tap, keep the stream for ``duration`` seconds, close.

    Args:
        client: A client built on a session whose websocket class is
            :func:`tapped_ws_response_class` of ``tap``.
        tap: The tap that collects the frames.
        duration: Seconds to record after the stream is armed.
        sleep: The wait (a test seam).

    Returns:
        The raw structure document, the firmware text and the generation —
        held in memory only; :func:`build_entry` anonymises them.
    """
    try:
        await client.connect()
        structure = client.structure
        document = json.loads(json.dumps(dict(structure.raw)))
        firmware = client.probe.version if client.probe is not None else ""
        generation = structure.ms_info.generation
        tap.arm()
        await client.start_updates()
        await sleep(duration)
        tap.disarm()
    finally:
        await end_session(client)
    return document, firmware, generation


async def end_session(client: MiniserverClient) -> None:
    """End a one-shot session: kill its token on the Miniserver, then close.

    A CLI run acquires a fresh token and never stores it, so a plain
    ``close()`` (which by design sends no ``killtoken``) would leave one
    orphaned token on the Miniserver per run. ``kill_token`` is best-effort
    and does nothing when no pass authenticated.
    """
    try:
        await client.kill_token()
    finally:
        await client.close()


def capture_date() -> str:
    """Return today's date in UTC, the ``meta.json`` ``date``."""
    return datetime.now(tz=UTC).strftime("%Y-%m-%d")
