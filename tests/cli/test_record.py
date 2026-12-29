"""``aioloxone record`` against the fake Miniserver: valid, anonymised, redacted, replayable.

The CG-3 leak test (owner ruling 2026-11-01) is
:func:`test_cg3_no_personal_field_reaches_any_written_file`: a recording of a
house carrying synthetic personal fields must not write any of them, byte for
byte, in any file — and every personal field position must carry the marker
the one redaction hook writes, so a recorder that skipped the hook fails here
even though the anonymiser alone already hides the originals.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import re
import stat
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from jsonschema import Draft202012Validator

from aioloxone import contract, structure
from aioloxone.anonymise import Anonymiser, AnonymiserError, AnonymiserLeakError
from aioloxone.cli import PASSWORD_ENV, SEED_ENV, record, run
from aioloxone.redaction import REDACTION_MARKER
from aioloxone.testing import FakeMiniserver, load_corpus, server, to_expected
from aioloxone.transport import MiniserverClient

from .conftest import NFC_UUID, cli_args, house, nfc_state, personal_strings

SCHEMA = json.loads((Path(__file__).parents[2] / "schema" / "corpus-v1.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(PASSWORD_ENV, server.FAKE_PASSWORD)
    monkeypatch.setenv(SEED_ENV, "synthetic-test-seed")


async def record_house(fake: FakeMiniserver, out: Path, *, duration: float = 0.3) -> str:
    """Record ``fake`` for ``duration`` seconds while it pushes a few updates."""

    async def push_later() -> None:
        await asyncio.sleep(0.1)
        fake.push(nfc_state("codeDate"), 42.0)
        fake.push(nfc_state("lastcode"), "135791")  # a new credential while recording

    pusher = asyncio.create_task(push_later())
    output = io.StringIO()
    status = await run(cli_args(fake, "record", "--duration", str(duration), "--out", str(out)), out=output)
    await pusher
    assert status == 0, output.getvalue()
    return output.getvalue()


async def test_a_recording_is_a_valid_recorded_corpus_entry(house_fake: FakeMiniserver, tmp_path: Path) -> None:
    out = tmp_path / "entry"
    printed = await record_house(house_fake, out)

    assert sorted(path.name for path in out.iterdir()) == ["frames.jsonl", "meta.json", "structure.json"]
    validator = Draft202012Validator(SCHEMA)
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    validator.validate(meta)
    lines = [json.loads(line) for line in (out / "frames.jsonl").read_text(encoding="utf-8").splitlines()]
    for line in lines:
        validator.validate(line)
    corpus = load_corpus(out)
    assert corpus.meta.recorded
    assert meta["evidence"] == "O"
    assert meta["generation"] == "gen2"
    assert meta["firmware"] == house_fake.config.firmware_version
    assert meta["redaction"] == {"tool": "aioloxone.anonymise", "version": "8"}
    assert "0.3 s" in meta["notes"]
    assert [line["text"] for line in lines if line["dir"] == "out"][:1] == ["jdev/sps/enablebinstatusupdate"]
    assert any(line["kind"] == "binary" for line in lines)
    assert "wrote" in printed
    assert "record-checklist" in printed
    assert "never commit a hardware recording" in printed


async def test_cg3_no_personal_field_reaches_any_written_file(house_fake: FakeMiniserver, tmp_path: Path) -> None:
    out = tmp_path / "entry"
    printed = await record_house(house_fake, out)

    written = [path.read_bytes() for path in sorted(out.iterdir())]
    for original in personal_strings():
        for content in (*written, printed.encode()):
            assert original.encode() not in content, "a personal value reached the disk or the terminal"
    document = json.loads((out / "structure.json").read_text(encoding="utf-8"))
    info = document["msInfo"]
    for field in ("serialNr", "projectName", "location", "msName", "localUrl", "catTitle", "roomTitle"):
        assert info[field] == REDACTION_MARKER, field
    assert info["currentUser"]["name"] == REDACTION_MARKER
    assert all(room["name"] == REDACTION_MARKER for room in document["rooms"].values())
    assert all(control["name"] == REDACTION_MARKER for control in document["controls"].values())
    assert all("details" not in control for control in document["controls"].values())


async def test_no_credential_record_is_written(house_fake: FakeMiniserver, tmp_path: Path) -> None:
    out = tmp_path / "entry"
    await record_house(house_fake, out)

    corpus = load_corpus(out)
    events = to_expected(corpus)
    # The credential state names are not spec state-table words, so the written structure
    # carries them under pseudonyms (review P.11c item 1); the uuid mapping is a function of
    # the seed alone, so the written uuids are recomputed from the originals.
    mapping = Anonymiser("synthetic-test-seed")
    credential_uuids = {mapping.uuid(nfc_state(name)).lower() for name in ("lastcode", "lasttag", "events")}
    written = json.loads((out / "structure.json").read_text(encoding="utf-8"))["controls"]
    reader = next(control for control in written.values() if control["type"] == "NfcCodeTouch")
    assert credential_uuids <= {str(uuid).lower() for uuid in reader["states"].values()}
    assert not {"lastcode", "lasttag", "events"} & set(reader["states"])
    assert events
    assert not {event.get("uuid", "").lower() for event in events} & credential_uuids
    assert NFC_UUID not in (out / "frames.jsonl").read_text(encoding="utf-8")


async def test_the_recording_replays_in_the_fake_and_decodes_to_the_same_events(
    house_fake: FakeMiniserver, tmp_path: Path
) -> None:
    out = tmp_path / "entry"
    await record_house(house_fake, out)
    expected = to_expected(load_corpus(out))
    state_events = [event for event in expected if event["type"] in {"state", "text_state"}]

    replay = FakeMiniserver.from_corpus(out, seed=3)
    await replay.start()
    received: list[contract.StateValue] = []
    try:
        async with aiohttp.ClientSession() as http:
            client = MiniserverClient(
                http, replay.url, user=replay.config.username, password=replay.config.credential, ssl=False
            )
            try:
                await client.connect()
                for uuid in {event["uuid"] for event in state_events}:
                    client.subscribe(uuid, received.append)
                await client.start_updates()
                for _ in range(200):
                    if len(received) >= len(state_events):
                        break
                    await asyncio.sleep(0.01)
            finally:
                await client.close()
    finally:
        await replay.stop()

    assert len(received) == len(state_events)


async def test_a_recording_never_overwrites_an_entry(house_fake: FakeMiniserver, tmp_path: Path) -> None:
    out = tmp_path / "entry"
    out.mkdir()
    (out / "meta.json").write_text("{}", encoding="utf-8")
    output = io.StringIO()

    status = await run(cli_args(house_fake, "record", "--duration", "0.1", "--out", str(out)), out=output)

    assert status == 1
    assert "never overwrites" in output.getvalue()
    assert (out / "meta.json").read_text(encoding="utf-8") == "{}"
    assert not house_fake.sent  # refused before any connection


# --------------------------------------------------------------------------- units


def _empty_recording() -> record.Recording:
    return record.Recording(meta={}, structure={}, frames=[], report={}, dropped={})


@pytest.mark.skipif(os.name != "posix", reason="POSIX mode bits")
def test_write_entry_uses_owner_only_files(tmp_path: Path) -> None:
    """[P] The destination and every payload are private to their owner."""
    out = tmp_path / "entry"
    record.write_entry(_empty_recording(), out)
    assert stat.S_IMODE(out.stat().st_mode) == 0o700
    for name in ("meta.json", "structure.json", "frames.jsonl"):
        assert stat.S_IMODE((out / name).stat().st_mode) == 0o600
    assert not (out / ".recording").exists()


def test_write_entry_preserves_competing_metadata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """[P] A failed exclusive open gives the recorder no ownership of the marker."""
    out = tmp_path / "entry"
    marker = out / "meta.json"
    original_open = os.open

    def collide(path: Path, flags: int, mode: int) -> int:
        if path == marker:
            marker.write_bytes(b"other writer")
        return original_open(path, flags, mode)

    monkeypatch.setattr(os, "open", collide)
    with pytest.raises(FileExistsError):
        record.write_entry(_empty_recording(), out)
    assert marker.read_bytes() == b"other writer"


def test_write_entry_removes_its_failed_metadata(tmp_path: Path) -> None:
    """[P] An encoding failure after exclusive creation leaves no completion marker."""
    out = tmp_path / "entry"
    recording = _empty_recording()
    recording.meta["notes"] = "\ud800"
    with pytest.raises(UnicodeEncodeError):
        record.write_entry(recording, out)
    assert (out / "frames.jsonl").exists()
    assert not (out / "meta.json").exists()


def test_write_entry_without_fchmod(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """[P] Exclusive creation requests private permissions even without fchmod."""
    monkeypatch.delattr(os, "fchmod", raising=False)
    original_open = os.open
    modes: list[int] = []

    def observe_open(path: Path, flags: int, mode: int) -> int:
        assert flags & os.O_EXCL
        modes.append(mode)
        return original_open(path, flags, mode)

    monkeypatch.setattr(os, "open", observe_open)
    out = tmp_path / "entry"
    paths = record.write_entry(_empty_recording(), out)
    assert modes == [0o600] * 3
    assert all(path.is_file() for path in paths)
    if os.name == "posix":
        assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in paths)
    assert not (out / ".recording").exists()


def test_write_entry_reserves_the_destination_exclusively(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """[P] Two writers cannot both turn the same empty directory into an entry."""
    out = tmp_path / "entry"
    barrier = threading.Barrier(2)
    original_mkdir = Path.mkdir

    def synchronized_mkdir(self: Path, *args: Any, **kwargs: Any) -> None:
        result = original_mkdir(self, *args, **kwargs)
        if self == out:
            barrier.wait(timeout=5)
        return result

    monkeypatch.setattr(Path, "mkdir", synchronized_mkdir)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(record.write_entry, _empty_recording(), out) for _ in range(2)]
        outcomes: list[str] = []
        for future in futures:
            try:
                future.result()
            except FileExistsError:
                outcomes.append("refused")
            else:
                outcomes.append("written")
    assert sorted(outcomes) == ["refused", "written"]


def test_a_failed_write_does_not_leave_a_complete_entry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """[P] ``meta.json`` is written last, so a failed payload write is incomplete."""
    out = tmp_path / "entry"
    recording = record.Recording(meta={}, structure={}, frames=[{"payload": 1}], report={}, dropped={})
    original_dump = record._dump  # noqa: SLF001 - the writer's serialization seam

    def fail_on_frames(payload: object, *, indent: int | None = None) -> str:
        if isinstance(payload, dict) and payload.get("payload") == 1:
            message = "synthetic write failure"
            raise OSError(message)
        return original_dump(payload, indent=indent)

    monkeypatch.setattr(record, "_dump", fail_on_frames)
    with pytest.raises(OSError, match="synthetic write failure"):
        record.write_entry(recording, out)
    assert not (out / "meta.json").exists()


def entry_frames() -> list[record.TappedFrame]:
    keepalive = b"\x03\x06\x00\x00\x00\x00\x00\x00"
    return [
        record.TappedFrame(t=0.0, direction="out", data="jdev/sps/enablebinstatusupdate"),
        record.TappedFrame(t=0.1, direction="in", data='{"LL": {"control": "x", "value": "1", "Code": "200"}}'),
        record.TappedFrame(t=0.2, direction="out", data="jdev/sys/enc/c2VjcmV0"),
        record.TappedFrame(t=0.3, direction="in", data="{}", file=True),
        record.TappedFrame(t=0.4, direction="in", data=b"\x04\x02\x00\x00\x00\x00\x00\x00"),
        record.TappedFrame(t=0.5, direction="in", data=keepalive),
    ]


def test_build_entry_keeps_tables_and_plain_commands_and_counts_the_rest() -> None:
    entry = record.build_entry(
        structure=house(),
        frames=entry_frames(),
        seed=1,
        firmware="17.0.0.0",
        generation=structure.MiniserverType.GEN2,
        duration=1.0,
        today="2026-11-11",
    )

    assert [line["dir"] for line in entry.frames] == ["out", "in"]
    assert entry.dropped == {"commands": 1, "files": 1, "text_replies": 1, "unrewritable": 1}
    assert "dropped (commands=1, files=1, text_replies=1, unrewritable=1)" in entry.meta["notes"]
    assert entry.report["uuids"] > 0


def test_build_entry_refuses_an_unknown_generation() -> None:
    with pytest.raises(AnonymiserError):
        record.build_entry(
            structure=house(),
            frames=[],
            seed=1,
            firmware="",
            generation=structure.MiniserverType.UNKNOWN,
            duration=1.0,
            today="2026-11-11",
        )


def test_build_entry_fails_loudly_when_an_original_would_be_written(monkeypatch: pytest.MonkeyPatch) -> None:
    learn = Anonymiser.structure

    def leaky(self: Any, document: Any) -> Any:
        learn(self, document)
        return document  # learns the originals, then hands the raw document back

    monkeypatch.setattr(Anonymiser, "structure", leaky)
    monkeypatch.setattr(record, "redact_for_disk", lambda payload: payload)

    with pytest.raises(AnonymiserLeakError):
        record.build_entry(
            structure=house(),
            frames=[],
            seed=1,
            firmware="",
            generation=structure.MiniserverType.GEN2,
            duration=1.0,
            today="2026-11-11",
        )


def test_redact_for_disk_marks_raw_spellings_and_keeps_them() -> None:
    redacted = record.redact_for_disk(
        {"msInfo": {"serialNr": "x", "projectName": "y", "currentUser": {"name": "z"}}, "cats": {"c": {"name": "n"}}}
    )

    assert redacted == {
        "msInfo": {
            "serialNr": REDACTION_MARKER,
            "projectName": REDACTION_MARKER,
            "currentUser": {"name": REDACTION_MARKER},
        },
        "cats": {"c": {"name": REDACTION_MARKER}},
    }


def test_a_recording_never_writes_a_host_filed_under_a_raw_section_key(tmp_path: Path) -> None:
    """P.5d review finding 1, end to end: build an entry, write it, read the files back.

    A raw document is plain data, so a control keyed ``mediaServer`` is the
    media-server section (marked whole) and controls keyed ``raw`` or
    ``details`` are left out. P.5d wrote all three private hosts to
    ``structure.json``.
    """
    document = house()
    template = next(iter(document["controls"].values()))
    hosts = {key: f"PRIVATE-HOST-{key}-SENTINEL" for key in ("mediaServer", "raw", "details")}
    for key, host in hosts.items():
        document["controls"][key] = {**template, "uuidAction": key, "host": host}
    entry = record.build_entry(
        structure=document,
        frames=[],
        seed=1,
        firmware="17.0.0.0",
        generation=structure.MiniserverType.GEN2,
        duration=1.0,
        today="2026-11-11",
    )
    out = tmp_path / "entry"
    record.write_entry(entry, out)

    written = b"".join(path.read_bytes() for path in sorted(out.iterdir()))
    for host in hosts.values():
        assert host.encode() not in written
    controls = json.loads((out / "structure.json").read_text(encoding="utf-8"))["controls"]
    # Since P.11 the schema-driven anonymiser pseudonymises every non-uuid
    # control key, so the raw-section-named key may not survive under its own
    # name at all; where it does, its host and id are marked.
    media_server = controls.get("mediaServer")
    if media_server is not None:
        assert media_server["host"] == REDACTION_MARKER
        assert media_server["uuidAction"] == REDACTION_MARKER
    assert "raw" not in controls
    assert "details" not in controls


def test_the_tap_joins_headers_and_bodies_into_logical_frames() -> None:
    ticks = iter(10.0 + step / 2 for step in range(100))
    tap = record.FrameTap(monotonic=lambda: next(ticks))
    value_header = b"\x03\x02\x00\x00\x18\x00\x00\x00"
    estimated = b"\x03\x02\x01\x00\xff\x00\x00\x00"
    text_header = b"\x03\x00\x00\x00\x02\x00\x00\x00"
    file_header = b"\x03\x01\x00\x00\x02\x00\x00\x00"

    tap.received(aiohttp.WSMsgType.BINARY, value_header)  # before arming: tracked, not kept
    tap.arm()
    tap.received(aiohttp.WSMsgType.BINARY, bytes(24))
    tap.received(aiohttp.WSMsgType.BINARY, estimated)
    tap.received(aiohttp.WSMsgType.BINARY, value_header)  # the exact header replaces the estimated one
    tap.received(aiohttp.WSMsgType.BINARY, bytes(24))
    tap.received(aiohttp.WSMsgType.BINARY, text_header)
    tap.received(aiohttp.WSMsgType.TEXT, "{}")
    tap.received(aiohttp.WSMsgType.BINARY, file_header)
    tap.received(aiohttp.WSMsgType.TEXT, "{}")
    tap.received(aiohttp.WSMsgType.BINARY, b"\x03\x06\x00\x00\x00\x00\x00\x00")
    tap.received(aiohttp.WSMsgType.BINARY, b"stray")
    tap.received(aiohttp.WSMsgType.PING, b"")
    tap.sent("keepalive")
    tap.disarm()
    tap.sent("keepalive")

    kinds = [
        (frame.direction, frame.data if isinstance(frame.data, str) else len(frame.data), frame.file)
        for frame in tap.frames
    ]
    assert kinds == [
        ("in", 32, False),
        ("in", 8, False),
        ("in", 32, False),
        ("in", "{}", False),
        ("in", "{}", True),
        ("in", 8, False),
        ("in", 5, False),
        ("out", "keepalive", False),
    ]
    assert tap.frames[0].t == 0.5


def test_the_tap_never_prints_a_raw_frame() -> None:
    """auth §9.1: what the tap holds is not anonymised yet, so no ``repr`` shows it."""
    tap = record.FrameTap()
    tap.arm()
    tap.sent("MARKER-out")
    tap.received(aiohttp.WSMsgType.BINARY, b"MARKER-in")
    tap.received(aiohttp.WSMsgType.BINARY, b"\x03\x00MARKER")  # eight bytes: a header still pending
    assert tap._pending is not None  # noqa: SLF001 - the pending header is what must not print
    assert len(tap.frames) == 2
    for rendered in (repr(tap), repr(tap.frames)):
        assert "MARKER" not in rendered


async def test_the_tapped_response_class_copies_both_directions(house_fake: FakeMiniserver) -> None:
    tap = record.FrameTap()
    tap.arm()
    async with (
        aiohttp.ClientSession(ws_response_class=record.tapped_ws_response_class(tap)) as http,
        http.ws_connect(house_fake.ws_url, protocols=("remotecontrol",)) as ws,
    ):
        await ws.send_str("keepalive")
        await ws.receive()

    assert ("out", "keepalive") in [(frame.direction, frame.data) for frame in tap.frames]
    assert any(frame.direction == "in" for frame in tap.frames)


async def test_review_p9_values_the_structure_never_names_do_not_reach_the_disk(
    house_fake: FakeMiniserver, tmp_path: Path
) -> None:
    intercom = house()["controls"]["9c2aa5d3-067d-6729-7aaba4624e2e7072"]["states"]["address"]
    pushed = {
        intercom: "192.168.178.23",
        nfc_state("history"): "4711",
        nfc_state("codeDate"): "+32 475 12 34 56",
        nfc_state("deviceState"): "Anna",
    }

    async def push_later() -> None:
        await asyncio.sleep(0.1)
        for uuid, value in pushed.items():
            house_fake.push(uuid, value)

    out = tmp_path / "entry"
    pusher = asyncio.create_task(push_later())
    status = await run(cli_args(house_fake, "record", "--duration", "0.3", "--out", str(out)), out=io.StringIO())
    await pusher

    assert status == 0
    written = b"".join(path.read_bytes() for path in out.iterdir())
    frames = b"".join(
        base64.b64decode(json.loads(line).get("payload_b64", ""))
        for line in (out / "frames.jsonl").read_text(encoding="utf-8").splitlines()
    )
    # A remapped uuid is hex and may hold four digits of a planted value by
    # chance (anonymiser version 3 maps one to ``…4711…``): read the text around them.
    written_text = re.sub(rb"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{16}", b"<uuid>", written)
    for value in pushed.values():
        assert value.encode() not in written_text
        assert value.encode() not in frames


async def test_a_recording_kills_the_token_it_was_issued(house_fake: FakeMiniserver, tmp_path: Path) -> None:
    await record_house(house_fake, tmp_path / "entry", duration=0.1)

    assert house_fake.issued_tokens
    assert set(house_fake.issued_tokens) <= set(house_fake.revoked_tokens)


async def test_hardening_every_new_shape_stays_off_the_disk(tmp_path: Path) -> None:
    """WP-A.15b end to end: national phones, Unicode e-mails, a bad languageCode, a TextInput."""
    from aioloxone.testing import FakeMiniserverConfig

    from .conftest import SERIAL, house_states

    document = house()
    document["msInfo"]["languageCode"] = "0475 12 34 56"
    document["msInfo"]["swVersion"] = "17.2 jörg@müller.de"
    message_center = next(iter(document["messageCenter"]))
    document["messageCenter"][message_center]["note"] = "bel (03) 123 45 67"
    document["weatherServer"]["provider"] = "élodie.dupont@exämple.be"
    reader = document["controls"]["aa07525c-0d31-908a-2d2e8a7793a22f69"]
    reader["installerNote"] = "0032 475 12 34 56"
    text_input = document["controls"]["4f311aa2-a187-66b5-97b6355aeed8bc0d"]["states"]["text"]
    pushed = {
        text_input: "Hi Jo, door open",
        nfc_state("codeDate"): "0475/12.34.56",
        nfc_state("deviceState"): "jörg@müller.de",
    }
    shapes = [
        "0475 12 34 56",
        "jörg@müller.de",
        "(03) 123 45 67",
        "élodie.dupont@exämple.be",
        "0032 475 12 34 56",
        *pushed.values(),
    ]
    fake = FakeMiniserver(FakeMiniserverConfig(structure=document, states=house_states(), serial=SERIAL, seed=12))
    await fake.start()
    try:

        async def push_later() -> None:
            await asyncio.sleep(0.1)
            for uuid, value in pushed.items():
                fake.push(uuid, value)

        out = tmp_path / "entry"
        pusher = asyncio.create_task(push_later())
        status = await run(cli_args(fake, "record", "--duration", "0.3", "--out", str(out)), out=io.StringIO())
        await pusher
    finally:
        await fake.stop()

    assert status == 0
    written = b"".join(path.read_bytes() for path in out.iterdir())
    frames = b"".join(
        base64.b64decode(json.loads(line).get("payload_b64", ""))
        for line in (out / "frames.jsonl").read_text(encoding="utf-8").splitlines()
    )
    for shape in shapes:
        assert shape.encode() not in written, shape
        assert shape.encode() not in frames, shape
        assert json.dumps(shape).encode() not in written, shape  # the JSON-escaped spelling too


#: WP-A.15c: every new shape, as it would sit in a sentence (the review's L1, L2, L3, L7, L8, L10).
A15C_SHAPES = [
    ("cam is 10.9.8.77.", "10.9.8.77"),
    ("bel 0475\u00a012\u00a034\u00a056", "0475\u00a012\u00a034\u00a056"),
    ("bel 0475\u201312\u201334\u201356", "0475\u201312\u201334\u201356"),
    ("Tel.0475 12 34 56", "0475 12 34 56"),
    ("GSM:0475/12.34.56", "0475/12.34.56"),
    ("rekening BE71096123456769", "BE71096123456769"),
    ("rr 85.07.30-033.28", "85.07.30-033.28"),
    ("router A483E71B2C3D", "A483E71B2C3D"),
    ("switch 504f.9412.3456", "504f.9412.3456"),
]


@pytest.mark.parametrize(("probe", "original"), A15C_SHAPES)
async def test_a15c_each_new_shape_stays_off_the_disk_wherever_it_sits(
    tmp_path: Path, probe: str, original: str
) -> None:
    """A room's, a category's and a sub-control's extra field, messageCenter, and a pushed text state."""
    from aioloxone.testing import FakeMiniserverConfig

    from .conftest import SERIAL, house_states

    document = house()
    room = next(iter(document["rooms"]))
    document["rooms"][room]["note"] = probe
    cat = next(iter(document["cats"]))
    document["cats"][cat]["note"] = probe
    controller = document["controls"]["da1ef7db-0f74-a786-1b516938b99468e4"]
    next(iter(controller["subControls"].values()))["installerNote"] = probe
    document["messageCenter"][next(iter(document["messageCenter"]))]["note"] = probe
    document["msInfo"]["phoneNumber"] = 475123456
    fake = FakeMiniserver(FakeMiniserverConfig(structure=document, states=house_states(), serial=SERIAL, seed=13))
    await fake.start()
    try:

        async def push_later() -> None:
            await asyncio.sleep(0.1)
            fake.push(nfc_state("codeDate"), probe)

        out = tmp_path / "entry"
        pusher = asyncio.create_task(push_later())
        status = await run(cli_args(fake, "record", "--duration", "0.3", "--out", str(out)), out=io.StringIO())
        await pusher
    finally:
        await fake.stop()

    assert status == 0
    written = b"".join(path.read_bytes() for path in out.iterdir())
    frames = b"".join(
        base64.b64decode(json.loads(line).get("payload_b64", ""))
        for line in (out / "frames.jsonl").read_text(encoding="utf-8").splitlines()
    )
    for spelling in (original, json.dumps(original)[1:-1]):
        assert spelling.encode() not in written
        assert spelling.encode() not in frames
    assert b"475123456" not in written
