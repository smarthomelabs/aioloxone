"""Corpus loader and corpus-schema tests (WP-A.2).

The loader (``aioloxone.testing.corpus``) must give readable ``<entry>:
<file>:<line>: reason`` errors for every way an entry can be wrong — the
owner's A.15 recording step reads exactly this output — and every shipped
corpus must validate against ``schema/corpus-v1.json``.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

import pytest
from jsonschema import Draft202012Validator

from aioloxone.testing.corpus import (
    Corpus,
    CorpusError,
    load_all_corpora,
    load_corpus,
)

UUID = "c0ffee00-0001-0002-030405060708090a"
# header 0x03 ident 0x02, payload length 24; payload uuid+float64 (see the sample entry)
GOOD_FRAME = {"t": 0.0, "dir": "in", "kind": "binary", "header_b64": "AwIAABgAAAA="}
META = {
    "schema": 1,
    "source": "synthetic",
    "date": "2026-10-31",
    "evidence": "D",
    "firmware": None,
    "generation": None,
    "redaction": {"tool": "hand-built", "version": "n/a"},
}


_USE_META: Final = "use-meta"


def make_entry(
    tmp_path: Path,
    *,
    meta: Any = _USE_META,  # None skips meta.json entirely
    frames: Sequence[Any] | None = (GOOD_FRAME,),
    expected: Sequence[Any] | None = ({"type": "state", "uuid": UUID, "value": 1.0},),
    commands: Sequence[Any] | None = None,
) -> Path:
    """Write a corpus entry directory for loader tests."""
    entry = tmp_path
    entry.mkdir(exist_ok=True)
    if meta is not None:
        payload = META if meta is _USE_META else meta
        # a str meta is written raw, to exercise malformed files
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        (entry / "meta.json").write_text(raw)
    if frames is not None:
        (entry / "frames.jsonl").write_text("".join(json.dumps(r) + "\n" for r in frames))
    if expected is not None:
        (entry / "expected.jsonl").write_text("".join(json.dumps(r) + "\n" for r in expected))
    if commands is not None:
        (entry / "commands.jsonl").write_text("".join(json.dumps(r) + "\n" for r in commands))
    return entry


# ---------------------------------------------------------------- loading


def test_sample_entry_loads() -> None:
    """The shipped sample corpus is the loader's golden input."""
    corpus = load_corpus("tests/corpus/sample-minimal")
    assert corpus.name == "sample-minimal"
    assert corpus.meta.source == "synthetic"
    assert corpus.meta.recorded is False
    assert corpus.meta.evidence == "D"
    assert len(corpus.frames) == 3
    value, text, keepalive = corpus.frames
    assert value.header_bytes()[1] == 2  # identifier 2: value table [D]
    assert len(value.payload_bytes()) == 24
    assert text.header_bytes()[1] == 3
    assert keepalive.header_bytes()[1] == 6  # identifier 6: keepalive reply [D]
    assert keepalive.payload_bytes() == b""
    assert text.text is None  # binary frames carry no text field
    events = list(corpus.iter_expected())
    assert [e.type for e in events] == ["state", "text_state"]
    assert events[0].uuid == UUID
    assert events[1].payload["text"] == "synthetic text"
    commands = list(corpus.iter_commands())
    assert commands[0].uuid == UUID
    assert commands[0].action == "on"
    assert commands[0].wire == f"jdev/sps/io/{UUID}/on"
    assert corpus.structure is None


def test_load_all_corpora_finds_the_sample() -> None:
    corpora = load_all_corpora("tests/corpus")
    names = [c.name for c in corpora]
    assert "sample-minimal" in names
    # the loader only picks up entry directories (dirs with a meta.json)
    expected = sorted(p.name for p in Path("tests/corpus").iterdir() if p.is_dir() and (p / "meta.json").is_file())
    assert names == expected


def test_load_all_missing_root_is_empty() -> None:
    assert load_all_corpora("tests/does-not-exist") == ()


def test_load_all_skips_underscore_directories(tmp_path: Path) -> None:
    make_entry(tmp_path / "real")
    (tmp_path / "_wip").mkdir()
    assert [c.name for c in load_all_corpora(tmp_path)] == ["real"]


def test_optional_files_may_be_absent(tmp_path: Path) -> None:
    entry = make_entry(tmp_path, expected=None, commands=None)
    corpus = load_corpus(entry)
    assert corpus.expected == ()
    assert corpus.commands == ()
    assert tuple(corpus.iter_frames()) == corpus.frames


def test_structure_json_loads(tmp_path: Path) -> None:
    entry = make_entry(tmp_path)
    (entry / "structure.json").write_text(json.dumps({"LastModified": "x"}))
    corpus = load_corpus(entry)
    assert corpus.structure == {"LastModified": "x"}


def test_text_frame_payload_encodes(tmp_path: Path) -> None:
    entry = make_entry(tmp_path, frames=[{"t": 0.5, "dir": "out", "kind": "text", "text": "jdev/sys/getkey2/x"}])
    frame = load_corpus(entry).frames[0]
    assert frame.payload_bytes() == b"jdev/sys/getkey2/x"
    assert frame.header_bytes() == b""


# ---------------------------------------------------------------- errors


def test_not_a_directory(tmp_path: Path) -> None:
    with pytest.raises(CorpusError, match="not a directory"):
        load_corpus(tmp_path / "nope")


def test_frames_file_is_required(tmp_path: Path) -> None:
    entry = make_entry(tmp_path, frames=None)
    with pytest.raises(CorpusError, match=r"cannot read frames\.jsonl"):
        load_corpus(entry)


@pytest.mark.parametrize(
    ("meta", "match"),
    [
        (None, "meta.json is required"),
        ("not json {", "unreadable"),
        ([1], "must be an object"),
        ({**META, "schema": 2}, "unsupported corpus schema"),
        ({**META, "source": "captured"}, "source must be one of"),
        ({**META, "evidence": "I"}, "evidence must be one of"),
        ({k: v for k, v in META.items() if k != "date"}, "missing 'date'"),
        ({**META, "generation": "gen3"}, "generation must be one of"),
        ({**META, "redaction": "hand-built"}, "redaction must be an object"),
        ({**META, "source": "recorded"}, "must name firmware and generation"),
        ({**META, "source": "recorded", "firmware": "17.2.8.28"}, "must name firmware and generation"),
    ],
)
def test_meta_rejections(tmp_path: Path, meta: Any, match: str) -> None:
    with pytest.raises(CorpusError, match=match):
        load_corpus(make_entry(tmp_path, meta=meta))


def test_recorded_meta_loads(tmp_path: Path) -> None:
    meta = {**META, "source": "recorded", "firmware": "17.2.8.28", "generation": "gen1"}
    corpus = load_corpus(make_entry(tmp_path, meta=meta))
    assert corpus.meta.recorded is True
    assert corpus.meta.firmware == "17.2.8.28"
    assert corpus.meta.generation == "gen1"


@pytest.mark.parametrize(
    ("frame", "match"),
    [
        ({"dir": "in", "kind": "binary", "header_b64": "AwI="}, "missing 't'"),
        ({**GOOD_FRAME, "t": "soon"}, "t must be a non-negative number"),
        ({**GOOD_FRAME, "t": True}, "t must be a non-negative number"),
        ({**GOOD_FRAME, "t": -1}, "t must be a non-negative number"),
        ({**GOOD_FRAME, "dir": "sideways"}, "dir must be one of"),
        ({**GOOD_FRAME, "kind": "zebra"}, "kind must be one of"),
        ({"t": 0, "dir": "in", "kind": "text"}, "kind=text requires a string 'text'"),
        ({"t": 0, "dir": "in", "kind": "binary"}, "kind=binary requires 'header_b64'"),
        ({**GOOD_FRAME, "header_b64": "!!!"}, "invalid base64"),
        ({**GOOD_FRAME, "payload_b64": "###"}, "invalid base64"),
    ],
)
def test_frame_rejections(tmp_path: Path, frame: dict[str, object], match: str) -> None:
    with pytest.raises(CorpusError, match=match):
        load_corpus(make_entry(tmp_path, frames=[frame]))


def test_frame_errors_name_the_line(tmp_path: Path) -> None:
    entry = make_entry(tmp_path, frames=[GOOD_FRAME, GOOD_FRAME, {**GOOD_FRAME, "dir": "?"}])
    with pytest.raises(CorpusError, match=r"frames\.jsonl:3: dir"):
        load_corpus(entry)


def test_blank_lines_are_skipped(tmp_path: Path) -> None:
    entry = make_entry(tmp_path, frames=[GOOD_FRAME])
    text = (entry / "frames.jsonl").read_text()
    (entry / "frames.jsonl").write_text("\n" + text + "\n")
    assert len(load_corpus(entry).frames) == 1


def test_jsonl_must_hold_objects(tmp_path: Path) -> None:
    entry = make_entry(tmp_path, frames=[42])
    with pytest.raises(CorpusError, match="expected an object"):
        load_corpus(entry)


def test_bad_json_line(tmp_path: Path) -> None:
    entry = make_entry(tmp_path)
    (entry / "expected.jsonl").write_text("{oops\n")
    with pytest.raises(CorpusError, match=r"expected\.jsonl:1: not JSON"):
        load_corpus(entry)


@pytest.mark.parametrize(
    ("event", "match"),
    [
        ({"type": "frame"}, "unknown expected event type"),
        ({"type": "state"}, "requires 'uuid' and 'value'"),
        ({"type": "state", "uuid": UUID}, "requires 'uuid' and 'value'"),
    ],
)
def test_expected_rejections(tmp_path: Path, event: dict[str, object], match: str) -> None:
    with pytest.raises(CorpusError, match=match):
        load_corpus(make_entry(tmp_path, expected=[event]))


@pytest.mark.parametrize(
    ("command", "match"),
    [
        ({"wire": "jdev/sps/io/x/on"}, "missing 'call'"),
        ({"call": None, "wire": "x"}, "call must be an object"),
        ({"call": {"uuid": UUID}, "wire": "x"}, "call must be an object"),
        ({"call": {"uuid": UUID, "action": "on"}, "wire": 5}, "wire must be a string"),
        ({"call": {"uuid": UUID, "action": "on"}, "wire": "jdev/sps/io/other/on"}, "does not address"),
        (
            {"call": {"uuid": UUID, "action": "on"}, "wire": f"jdev/sps/io/{UUID}/on", "secured": "yes"},
            "wire must be a string",
        ),
    ],
)
def test_command_rejections(tmp_path: Path, command: dict[str, object], match: str) -> None:
    with pytest.raises(CorpusError, match=match):
        load_corpus(make_entry(tmp_path, commands=[command]))


def test_secured_command_loads(tmp_path: Path) -> None:
    command = {
        "call": {"uuid": UUID, "action": "on"},
        "wire": f"jdev/sps/ios/{{hash}}/{UUID}/on",
        "secured": True,
    }
    corpus = load_corpus(make_entry(tmp_path, commands=[command]))
    assert corpus.commands[0].secured is True


def test_structure_json_rejections(tmp_path: Path) -> None:
    entry = make_entry(tmp_path)
    (entry / "structure.json").write_text("{oops")
    with pytest.raises(CorpusError, match="not valid JSON"):
        load_corpus(entry)
    (entry / "structure.json").write_text("[1, 2]")
    with pytest.raises(CorpusError, match="must be an object"):
        load_corpus(entry)


def test_corpus_is_frozen() -> None:
    corpus = load_corpus("tests/corpus/sample-minimal")
    assert isinstance(corpus, Corpus)
    with pytest.raises(dataclasses.FrozenInstanceError):
        corpus.name = "other"  # type: ignore[misc]


# ---------------------------------------------------------------- schema


def corpus_validator() -> Draft202012Validator:
    schema = json.loads(Path("schema/corpus-v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _shipped_corpus_entries() -> list[Path]:
    """Entry directories under tests/corpus (dirs with a meta.json only)."""
    return sorted(p for p in Path("tests/corpus").iterdir() if p.is_dir() and (p / "meta.json").is_file())


@pytest.mark.parametrize("entry_dir", _shipped_corpus_entries())
def test_shipped_corpora_validate_against_schema(entry_dir: Path) -> None:
    """Every file of every shipped entry must pass schema v1 (CI conformance)."""
    schema = json.loads(Path("schema/corpus-v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    defs = schema["$defs"]

    def validate(def_name: str, doc: Any, where: str) -> None:
        sub = Draft202012Validator({**defs[def_name], "$defs": defs})
        errors = sorted(sub.iter_errors(doc), key=str)
        assert not errors, f"{where}: {errors}"

    validate("Meta", json.loads((entry_dir / "meta.json").read_text()), "meta.json")
    for name, def_name in [
        ("frames.jsonl", "Frame"),
        ("expected.jsonl", "Expected"),
        ("commands.jsonl", "CommandRecord"),
    ]:
        path = entry_dir / name
        if not path.is_file():
            continue
        for number, line in enumerate(path.read_text().splitlines(), start=1):
            if line.strip():
                validate(def_name, json.loads(line), f"{name}:{number}")


@pytest.mark.parametrize(
    ("def_name", "doc"),
    [
        (
            "Meta",
            {"schema": 2, "source": "synthetic", "date": "2026-10-31", "evidence": "D", "redaction": {"tool": "x"}},
        ),
        (
            "Meta",
            {"schema": 1, "source": "recorded", "date": "31-10-2026", "evidence": "D", "redaction": {"tool": "x"}},
        ),
        ("Frame", {"t": 0, "dir": "in"}),  # missing kind (non-vacuity guard)
        ("Frame", {"t": 0, "dir": "in", "kind": "text"}),  # missing text
        ("Frame", {"t": 0, "dir": "in", "kind": "binary"}),  # missing header
        ("Frame", {"t": 0, "dir": "in", "kind": "text", "text": "x", "header_b64": "AwI="}),  # mixed kinds
        ("Frame", {"t": -1, "dir": "in", "kind": "binary", "header_b64": "AwI="}),
        ("Expected", {"no_type": True}),
        ("Expected", {"type": "state", "uuid": UUID}),  # value missing
        ("CommandRecord", {"wire": "x"}),  # call missing
        ("CommandRecord", {"call": {"uuid": UUID, "action": "on"}}),  # wire missing
    ],
)
def test_corpus_schema_rejects(def_name: str, doc: dict[str, object]) -> None:
    schema = json.loads(Path("schema/corpus-v1.json").read_text(encoding="utf-8"))
    sub = Draft202012Validator({**schema["$defs"][def_name], "$defs": schema["$defs"]})
    assert not sub.is_valid(doc)
