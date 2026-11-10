"""Corpus replay and the ``{hash}`` wildcard (``docs/spec/testing.md`` §6, CG-4).

A fake built from a corpus entry sends the entry's ``dir: "in"`` frames after
``enablebinstatusupdate`` in the strict two-message wire form — text lines
behind a synthesised identifier-0 header — and a client fed that replay sees
the same message sequence :func:`aioloxone.testing.decode_frames` produces
(§6.1). The ``dir: "out"`` frames are expectations for
:meth:`FakeMiniserver.assert_sent_matches_corpus` (§6.3).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest

from aioloxone.protocol import commands
from aioloxone.protocol.framing import parse_header
from aioloxone.protocol.messages import TextReply
from aioloxone.testing import (
    Corpus,
    FakeMiniserver,
    FakeMiniserverConfig,
    FakeMiniserverFactory,
    decode_frames,
    default_structure,
    load_all_corpora,
    load_corpus,
)
from aioloxone.testing.corpus import HASH_PLACEHOLDER
from aioloxone.testing.server import _matches

from .conftest import RawClient

Connect = Callable[..., Awaitable[RawClient]]
CORPUS_ROOT = Path(__file__).resolve().parents[1] / "corpus"
CORPORA = load_all_corpora(CORPUS_ROOT)


@pytest.mark.parametrize("corpus", CORPORA, ids=[corpus.name for corpus in CORPORA])
async def test_a_replay_delivers_the_same_messages_as_the_split_wire_form(raw: Connect, corpus: Corpus) -> None:
    fake = FakeMiniserver.from_corpus(corpus.directory, seed=3)
    await fake.start()
    try:
        client = await raw(fake=fake)
        await client.authenticate()
        await client.send(commands.enablebinstatusupdate())
        assert isinstance(await client.message(), TextReply)  # the ack; the corpus brings no states
        start = len(client.frames)
        expected = decode_frames(corpus.frames, strict=True)
        received = [await client.message() for _ in expected]
        assert received == expected
        for index, frame in enumerate(client.frames[start:]):
            if isinstance(frame, str):  # every text line rides behind its own exact header
                header = client.frames[start + index - 1]
                assert isinstance(header, bytes)
                assert parse_header(header).length == len(frame.encode())
    finally:
        await fake.stop()


async def test_assert_sent_matches_corpus_checks_the_out_frames_in_order(raw: Connect) -> None:
    fake = FakeMiniserver.from_corpus(CORPUS_ROOT / "framing-keepalive")
    await fake.start()
    try:
        client = await raw(fake=fake)
        with pytest.raises(AssertionError, match="keepalive"):
            fake.assert_sent_matches_corpus()
        await client.key_exchange()  # another command before the expected one is skipped over
        await client.send(commands.keepalive())
        await client.message()
        fake.assert_sent_matches_corpus()
    finally:
        await fake.stop()


async def test_assert_sent_matches_corpus_needs_a_corpus(raw: Connect) -> None:
    client = await raw()
    with pytest.raises(AssertionError, match="not built from a corpus"):
        client.fake.assert_sent_matches_corpus()


def test_the_hash_placeholder_matches_any_hash_and_nothing_else() -> None:
    expected = f"jdev/sps/ios/{HASH_PLACEHOLDER}/0f1e5a17-6002-4a01-a1b2c3d4e5f66002/pulse"
    assert _matches(expected, "jdev/sps/ios/abcdef0123/0f1e5a17-6002-4a01-a1b2c3d4e5f66002/pulse")
    assert not _matches(expected, "jdev/sps/ios/abcdef0123/0f1e5a17-6002-4a01-a1b2c3d4e5f66002/on")
    assert not _matches(expected, "jdev/sps/ios/abcdef0123/0f1e0000-0000-0050-ffff000000000099/pulse")
    assert not _matches(expected, "jdev/sps/io/0f1e5a17-6002-4a01-a1b2c3d4e5f66002/pulse")


def test_the_login_lines_client_uuid_and_info_are_not_compared() -> None:
    expected = f"jdev/sys/getjwt/{HASH_PLACEHOLDER}/fake-user/4/0f1e0000-0000-00cc-ffff000000000001/recorder"
    assert _matches(expected, "jdev/sys/getjwt/ab12/fake-user/4/0f1e0000-0000-00cc-ffff000000000099/aioloxone")
    assert not _matches(expected, "jdev/sys/getjwt/ab12/other-user/4/x/y")
    assert not _matches(expected, "jdev/sys/getjwt/ab12/fake-user/2/x/y")


def test_a_corpus_beside_a_structure_or_states_is_refused() -> None:
    corpus = load_corpus(CORPUS_ROOT / "sample-minimal")
    with pytest.raises(ValueError, match="never both"):
        FakeMiniserverConfig(corpus=corpus, structure=default_structure())
    with pytest.raises(ValueError, match="never both"):
        FakeMiniserverConfig(corpus=corpus, states={})
    with pytest.raises(ValueError, match="never both"):
        FakeMiniserver.from_corpus(CORPUS_ROOT / "sample-minimal", structure=default_structure())


async def test_the_factory_refuses_a_config_and_a_corpus_together() -> None:
    factory = FakeMiniserverFactory()
    try:
        with pytest.raises(ValueError, match="never both"):
            await factory.create(FakeMiniserverConfig(), corpus=CORPUS_ROOT / "sample-minimal")
        fake = await factory(corpus=CORPUS_ROOT / "sample-minimal")
        assert fake.config.corpus is not None
        assert fake.states == {}
    finally:
        await factory.aclose()


def test_a_corpus_structure_is_served_with_the_configured_identity(tmp_path: Path) -> None:
    entry = tmp_path / "with-structure"
    entry.mkdir()
    source = CORPUS_ROOT / "sample-minimal"
    for name in ("meta.json", "frames.jsonl"):
        (entry / name).write_text((source / name).read_text(encoding="utf-8"), encoding="utf-8")
    (entry / "structure.json").write_text('{"lastModified": "corpus", "msInfo": {}}', encoding="utf-8")
    fake = FakeMiniserver.from_corpus(entry, serial="0000000000aa")
    assert fake.last_modified == "corpus"
    assert fake.config.resolved_structure()["msInfo"]["serialNr"] == "0000000000aa"
