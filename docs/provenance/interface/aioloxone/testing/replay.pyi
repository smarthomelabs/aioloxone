from .corpus import Corpus, CorpusFrame
from aioloxone.protocol.messages import Message
from collections.abc import Sequence
from typing import Any

__all__ = ['decode_frames', 'to_expected']

def decode_frames(frames: Sequence[CorpusFrame], *, strict: bool = True) -> list[Message]: ...
def to_expected(corpus: Corpus, *, strict: bool = True) -> list[dict[str, Any]]: ...
