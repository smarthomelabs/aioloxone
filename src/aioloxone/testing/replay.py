"""Replay conformance-corpus frames through the WP-A.3 framing decoders.

A corpus entry records wire frames **logically** — header and payload of
one message per line (`docs/corpus.md`) — while the real websocket
delivers them as two messages [D]. :func:`decode_frames` feeds one
representation through :class:`aioloxone.protocol.framing.FrameDecoder`
either way:

* ``strict=True`` re-splits every binary frame into its header frame and
  payload frame, exactly what aiohttp hands the transport (this is also
  what A.5's fake Miniserver will send);
* ``strict=False`` feeds the logical line as one frame, which the decoder
    accepts as the recorded form.

Both must yield the same messages. :func:`to_expected` maps a message onto
its ``expected.jsonl`` lines. WP-A.3 ships this for the table/framing
corpus entries; A.16 reuses it for the conformance suite.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from aioloxone.protocol.framing import FrameDecoder
from aioloxone.protocol.messages import Message, expected_events

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .corpus import Corpus, CorpusFrame

__all__ = ["decode_frames", "to_expected"]


def _frame_bytes(frame: CorpusFrame) -> bytes | str:
    """One corpus frame as the websocket would have delivered it (text kept str)."""
    if frame.kind == "text":
        return frame.text or ""
    return frame.header_bytes() + frame.payload_bytes()


def decode_frames(frames: Sequence[CorpusFrame], *, strict: bool = True) -> list[Message]:
    """Decode ``frames.jsonl`` (``dir == "in"``) into typed messages.

    Client-to-Miniserver frames (``dir == "out"``) are not part of the
    inbound stream and are skipped. With ``strict=True`` each binary frame
    arrives as two websocket messages (header, then payload), the real
    wire form [D]; with ``strict=False`` as one logical frame.
    """
    decoder = FrameDecoder()
    messages: list[Message] = []
    for frame in frames:
        if frame.direction != "in":
            continue
        if strict and frame.kind == "binary":
            messages.extend(decoder.feed(frame.header_bytes()))
            payload = frame.payload_bytes()
            if payload:
                messages.extend(decoder.feed(payload))
        else:
            messages.extend(decoder.feed(_frame_bytes(frame)))
    return messages


def to_expected(corpus: Corpus, *, strict: bool = True) -> list[dict[str, Any]]:
    """All ``expected.jsonl`` lines the corpus frames must decode to, in order."""
    lines: list[dict[str, Any]] = []
    for message in decode_frames(corpus.frames, strict=strict):
        lines.extend(expected_events(message))
    return lines
