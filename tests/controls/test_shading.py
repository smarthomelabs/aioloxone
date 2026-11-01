"""Shading/opening controls: inversion, stops, window decoding, centrals (WP-A.10).

Evidence tags per skill ``loxone-protocol``; the fork line references are
the PyLoxone fork at ``d266d8e``. Live-check ids point at
``LIVE-CHECKS.md`` — tests marked "unverified" assert the *coded belief*,
not confirmed hardware behaviour.
"""

from __future__ import annotations

import pytest

from aioloxone.controls.shading import (
    CentralGate,
    CentralJalousie,
    CentralWindow,
    CoverKind,
    Gate,
    Jalousie,
    JalousieAutoMode,
    MotionDirection,
    Window,
    WindowMonitor,
    WindowPosition,
    central_members,
    cover_kind,
    gate_position_command,
    gate_stop_command,
    has_lock_info,
    jalousie_auto_command,
    jalousie_auto_mode,
    jalousie_open_percent,
    jalousie_position_command,
    lamelle_command,
    parse_window_states,
    window_open_command,
    window_position,
    window_stop_command,
    window_unlocked,
)
from fixtures import a10_structure, control_of, fork_structure


def test_jalousie_open_percent_inverts() -> None:
    """[O] Loxone position counts down: 1.0 = closed, 0 = up (fork cover.py:566-569)."""
    assert jalousie_open_percent("1.0") == 0.0
    assert jalousie_open_percent("0") == 100.0
    assert jalousie_open_percent("0.25") == 75.0


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (0.5, 50.0),
        ("0.5", 50.0),
        (1, 0.0),
        (0, 100.0),
        (2.0, 0.0),  # clamped into 0..1 first
        (-1.0, 100.0),
        (None, None),
        ("", None),
        ("half", None),
        (True, None),  # a flag is not a position
        ([1], None),
    ],
)
def test_jalousie_open_percent_tolerance(raw: object, expected: float | None) -> None:
    assert jalousie_open_percent(raw) == expected


@pytest.mark.parametrize(
    ("open_percent", "command"),
    [
        (100, "manualPosition/0.0"),  # fully open -> 0 (SF ~3802)
        (0, "manualPosition/100.0"),  # fully closed -> 100
        (30, "manualPosition/70.0"),
        (None, "manualPosition/100.0"),  # unknown -> treated as closed
        (150, "manualPosition/0.0"),
    ],
)
def test_jalousie_position_command_counts_down(open_percent: object, command: str) -> None:
    """[D SF ~3800-3805] the command is 0 = fully open, 100 = fully closed."""
    assert jalousie_position_command(open_percent) == command
    assert Jalousie(uuid="a").position_command(open_percent) == command


def test_lamelle_command_bounds_unverified_lc_a10_1() -> None:
    """[I fork PC-19 cover.py:45-69] sub-percent jitter keeps the meaning of the value."""
    for position in (0.0, 100.0, 50.0):
        command = lamelle_command(position)
        assert command.startswith("manualLamelle/")
        sent = float(command.removeprefix("manualLamelle/"))
        assert position < sent <= position + 0.009


def test_lamelle_command_without_jitter() -> None:
    assert lamelle_command(37.0, jitter=0.0) == "manualLamelle/37.000"
    assert lamelle_command(-5.0, jitter=0.0) == "manualLamelle/0.000"
    assert lamelle_command(150.0, jitter=0.0) == "manualLamelle/100.000"


def test_jalousie_lamelle_command_inverts_tilt() -> None:
    """Tilt is open-tilt on the consumer side; the command counts 0 = horizontal."""
    assert Jalousie(uuid="a").lamelle_command(0).removeprefix("manualLamelle/") == "100.005"
    assert Jalousie(uuid="a").lamelle_command(100).removeprefix("manualLamelle/") == "0.005"


@pytest.mark.parametrize(
    ("animation", "kind"),
    [
        (0, CoverKind.BLIND),
        (1, CoverKind.SHUTTER),
        (2, CoverKind.CURTAIN),
        (3, CoverKind.SHUTTER),  # "Not supported" in v17, shutter in the fork
        (4, CoverKind.CURTAIN),
        (5, CoverKind.CURTAIN),
        (6, CoverKind.AWNING),  # fork [X], not in the v17 Jalousie list
        (7, None),
        (None, None),
        ("true", None),  # bool is not an animation (fork fixture carried true)
    ],
)
def test_cover_kind_jalousie_table(animation: object, kind: CoverKind | None) -> None:
    assert cover_kind(animation) == kind


@pytest.mark.parametrize(
    ("animation", "kind"),
    [
        (0, CoverKind.GARAGE),
        (1, CoverKind.GATE),
        (2, CoverKind.GATE),
        (3, CoverKind.GATE),
        (4, CoverKind.DOOR),
        (5, CoverKind.DOOR),
        (6, None),
    ],
)
def test_cover_kind_gate_table(animation: object, kind: CoverKind | None) -> None:
    assert cover_kind(animation, gate=True) == kind


def test_jalousie_class_from_fixture() -> None:
    fork_structure_obj = fork_structure()
    jalousies = [c for c in fork_structure_obj.all_controls.values() if isinstance(c, Jalousie)]
    automatic = next(c for c in jalousies if "autoActive" in c.states)
    plain = next(c for c in jalousies if "autoActive" not in c.states)
    assert plain.cover_kind is None  # the fork fixture carries animation: true
    assert automatic.cover_kind is CoverKind.BLIND
    assert automatic.is_automatic is True
    assert automatic.auto_state_uuid == automatic.states["autoActive"]
    assert automatic.position_state_uuid == automatic.states["position"]
    assert automatic.shade_position_state_uuid == automatic.states["shadePosition"]
    assert automatic.auto_text_uuid == automatic.states["infoText"]


def test_jalousie_auto_state_uuid_falls_back_to_fork_name() -> None:
    """[O upstream #530] spec name autoActive/infoText, fork fallback autoState/autoInfoText."""
    fallback = Jalousie(
        uuid="a",
        states={"autoState": "u1", "autoInfoText": "u2"},
    )
    assert fallback.auto_state_uuid == "u1"
    assert fallback.auto_text_uuid == "u2"


def test_jalousie_flags_and_commands() -> None:
    jalousie = Jalousie(uuid="a")
    assert jalousie.open_command() == "FullUp"
    assert jalousie.close_command() == "FullDown"
    assert jalousie.stop_command() == "stop"
    assert jalousie.shade_command() == "shade"
    assert jalousie.motion("1", "0") is MotionDirection.OPENING
    assert jalousie.motion("0", "true") is MotionDirection.CLOSING
    assert jalousie.motion("0", "0") is MotionDirection.STOPPED
    assert jalousie.motion(None, "junk") is MotionDirection.STOPPED
    assert jalousie.safety_active("1") is True
    assert jalousie.movement_locked(None) is None
    assert jalousie.device_online("2") is True
    assert jalousie.device_online("1") is False
    assert jalousie.device_online(None) is None
    assert jalousie.open_percent("1") == 0.0
    assert jalousie.slat_percent("0") == 100.0


@pytest.mark.parametrize(
    ("raw", "mode"),
    [
        (0, JalousieAutoMode.OFF),
        ("0", JalousieAutoMode.OFF),
        ("1", JalousieAutoMode.AUTO),
        (2, JalousieAutoMode.AUTO),
        (True, JalousieAutoMode.AUTO),
        (None, JalousieAutoMode.OFF),
    ],
)
def test_jalousie_auto_mode(raw: object, mode: JalousieAutoMode) -> None:
    """[O fork select.py:41-54] non-zero autoActive means the automation is on."""
    assert jalousie_auto_mode(raw) is mode
    assert Jalousie(uuid="a").auto_mode(raw) is mode


@pytest.mark.parametrize(
    ("mode", "command"),
    [
        (JalousieAutoMode.OFF, "NoAuto"),
        (JalousieAutoMode.AUTO, "auto"),
        (JalousieAutoMode.SHADE, "shade"),
        ("off", "NoAuto"),
        ("nonsense", None),
    ],
)
def test_jalousie_auto_command(mode: object, command: str | None) -> None:
    """[D SF ~3783-3789, fork select.py:28-40]."""
    assert jalousie_auto_command(mode) == command  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------


def test_gate_stop_command_is_stop_unverified_lc_a10_1() -> None:
    """[I fork F#34, cover.py:75-86] a real stop, not the old opposite direction."""
    assert gate_stop_command() == "stop"
    assert Gate(uuid="a").stop_command() == "stop"


@pytest.mark.parametrize(
    ("position", "command"),
    [
        (0, "manualPosition/0.0"),
        (None, "manualPosition/0.0"),
        (100, "manualPosition/100.0"),
        (42.5, "manualPosition/42.5"),
        (-5, "manualPosition/0.0"),
        ("75", "manualPosition/75.0"),
    ],
)
def test_gate_position_command_no_inversion_unverified_lc_a10_1(position: object, command: str) -> None:
    """[I] Gate orientation is 1 = open [D SF 2841]; no inversion (fork cover.py:88-101)."""
    assert gate_position_command(position) == command
    assert Gate(uuid="a").position_command(position) == command


def test_gate_decoders() -> None:
    gate = Gate(uuid="a")
    assert gate.open_percent("1") == 100.0
    assert gate.open_percent("0.4") == 40.0
    assert gate.open_percent(None) is None
    assert gate.motion("-1") is MotionDirection.CLOSING
    assert gate.motion("1") is MotionDirection.OPENING
    assert gate.motion("0") is MotionDirection.STOPPED
    assert gate.motion("garbage") is MotionDirection.STOPPED
    assert gate.prevents_opening("1") is True
    assert gate.prevents_closing("0") is False
    assert gate.prevents_closing(None) is None
    assert gate.open_command() == "open"
    assert gate.close_command() == "close"
    assert gate.partially_open_command() == "PartiallyOpen"
    assert gate.state_command() == "getState"


def test_gate_class_from_fixture() -> None:
    gate = control_of(fork_structure(), "Gate")
    assert isinstance(gate, Gate)
    assert gate.cover_kind is CoverKind.GARAGE
    assert gate.position_state_uuid == gate.states["position"]


# ---------------------------------------------------------------------------
# Window
# ---------------------------------------------------------------------------


def test_window_stops_unconditionally_lc_a10_2() -> None:
    """[I fork cover.py:436-445, upstream #501] stop, never the opposite end."""
    assert window_stop_command() == "stop"
    assert Window(uuid="a").stop_command() == "stop"


def test_window_decoders_and_commands() -> None:
    window = Window(uuid="a")
    assert window.open_percent("1") == 100.0
    assert window.open_percent("junk") is None
    assert window.target_percent("0.5") == 50.0
    assert window.target_percent(None) is None
    assert window.motion("-1") is MotionDirection.CLOSING
    assert window.motion("1") is MotionDirection.OPENING
    assert window.motion(None) is MotionDirection.STOPPED
    assert window.open_command() == "fullopen"
    assert window.close_command() == "fullclose"
    assert window.position_command(80) == "moveToPosition/80.0"
    assert window.position_command("junk") == "moveToPosition/0.0"
    assert window.slightly_open_command() == "slightlyOpen"
    assert window.jog_open_command(start=True) == "open/on"
    assert window.jog_open_command(start=False) == "open/off"
    assert window.jog_close_command(start=True) == "close/on"
    assert window.jog_close_command(start=False) == "close/off"
    assert window_open_command() == "open/on"
    assert window.position_state_uuid is None
    assert window.target_position_state_uuid is None
    wired = Window(uuid="a", states={"position": "s-p", "targetPosition": "s-tp"})
    assert wired.position_state_uuid == "s-p"
    assert wired.target_position_state_uuid == "s-tp"


# ---------------------------------------------------------------------------
# WindowMonitor
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1,2,4", (1, 2, 4)),
        (" 8 , 16 ", (8, 16)),
        ("", ()),
        ("  ", ()),
        ("4,,4", (4, 0, 4)),  # empty field = "none"/offline [D SF 6226]
        ("4,x,4", (4, None, 4)),
        ("3", (3,)),
        (4, (4,)),
        (4.0, (4,)),
        ("-2", (None,)),
        (None, None),
        (True, None),
        (["1"], None),
    ],
)
def test_parse_window_states(raw: object, expected: tuple[int | None, ...] | None) -> None:
    """[D SF 6225-6235, X fork window_monitor.py:90-116]."""
    assert parse_window_states(raw) == expected
    assert WindowMonitor(uuid="a").parse_states(raw) == expected


@pytest.mark.parametrize(
    ("value", "position", "unlocked", "lock_info"),
    [
        (1, WindowPosition.CLOSED, None, False),
        (2, WindowPosition.TILTED, True, False),
        (4, WindowPosition.OPEN, True, False),
        (8, WindowPosition.CLOSED, False, True),
        (16, WindowPosition.CLOSED, True, True),
        (9, WindowPosition.CLOSED, False, True),  # closed + locked
        (17, WindowPosition.CLOSED, True, True),  # closed + unlocked
        (3, WindowPosition.TILTED, True, False),  # closed + tilted -> tilted wins
        (5, WindowPosition.OPEN, True, False),  # closed + open -> open wins
        (6, WindowPosition.OPEN, True, False),
        (0, None, None, False),
        (None, None, None, False),
        ("4", WindowPosition.OPEN, True, False),
        (True, None, None, False),
        (32, None, None, False),  # unknown bits alone: no known position
    ],
)
def test_window_contact_decoding(value: object, position: object, unlocked: object, *, lock_info: bool) -> None:
    """[D bits; I combined decoding, fork window_monitor.py:124-160] LC-A.10-3."""
    assert window_position(value) is position
    assert window_unlocked(value) is unlocked
    assert has_lock_info(value) is lock_info


def test_window_monitor_contacts() -> None:
    """[D SF 6211-6224] details.windows becomes typed WindowContact records."""
    monitor = control_of(a10_structure(), "WindowMonitor")
    assert isinstance(monitor, WindowMonitor)
    contacts = monitor.contacts
    assert [contact.name for contact in contacts] == ["Hall Window", "Hall Door"]
    assert [contact.index for contact in contacts] == [0, 1]  # the uuid-less entry is skipped
    assert contacts[0].install_place == "North"
    assert contacts[0].room == "726f6f6d-0101-9617-ffff-8726f6f6d726000001"
    fork_monitor = control_of(fork_structure(), "WindowMonitor")
    assert isinstance(fork_monitor, WindowMonitor)
    assert fork_monitor.contacts[0].name == "Fenster Bad"


def test_window_monitor_contacts_tolerant() -> None:
    monitor = WindowMonitor(
        uuid="a", details={"windows": ["junk", {"name": "x"}, {"uuid": "u", "name": "u2"}, {"uuid": "u"}]}
    )
    contacts = monitor.contacts
    assert [contact.uuid for contact in contacts] == ["u"]  # non-dict and uuid-less skipped, dupes collapse
    assert contacts[0].name == "u2"
    assert WindowMonitor(uuid="a").contacts == ()


# ---------------------------------------------------------------------------
# Central objects (model only)
# ---------------------------------------------------------------------------


def test_central_members() -> None:
    """[D SF 1748-1751] details.controls carries uuid + selectedcontrols id."""
    from aioloxone.controls.shading import CentralMember
    from aioloxone.structure.model import JsonValue

    details: dict[str, JsonValue] = {
        "controls": [
            {"uuid": "aa", "id": 3},
            {"uuid": "bb"},
            {"id": 1},
            "junk",
            {"uuid": "", "id": 2},
        ]
    }
    assert central_members(details) == (CentralMember(uuid="aa", id=3), CentralMember(uuid="bb", id=0))
    assert central_members({}) == ()


def test_central_classes_are_model_only() -> None:
    for cls in (CentralJalousie, CentralGate, CentralWindow):
        control = cls(uuid="a", details={"controls": [{"uuid": "m1", "id": 1}]})
        assert [m.uuid for m in control.members] == ["m1"]
