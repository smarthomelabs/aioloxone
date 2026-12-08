"""The climate families, pinned by ``docs/spec/vectors/controls-climate.json``.

Every case this file claims is loaded from the vectors JSON: no expected wire
string is retyped here. The ventilation cases of the same file are asserted in
``test_ventilation.py``, and :func:`test_every_vector_case_is_claimed_by_a_test`
holds the two files together so a new case cannot arrive unclaimed.

Rules cite their spec sections (``docs/spec/controls/climate.md`` and the shared
``docs/spec/controls/README.md``) with the evidence tags the specs carry.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Callable
from dataclasses import fields, is_dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Final, Protocol, cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aioloxone.controls import CONTROL_TYPES
from aioloxone.controls import climate as climate_module
from aioloxone.controls.climate import (
    COOLING_ALLOWED_FLAG,
    CUSTOM_TEMPERATURE_FLAG,
    HEATING_ALLOWED_FLAG,
    OVERRIDE_UNTIL_OPEN,
    TEMPERATURE_SCALE,
    TEMPERATURE_STEP,
    TYPES,
    AcControl,
    AcControlMode,
    AcControlStates,
    ActiveMode,
    ActiveState,
    CapabilityBits,
    ClimateAction,
    ClimateController,
    ClimateControllerUS,
    ClimateMode,
    ClimateTargetState,
    CustomTemperature,
    IRoomController,
    IRoomControllerV2,
    IRoomControllerV2States,
    LegacyRoomMode,
    NamedMode,
    OperatingMode,
    OverrideEntry,
    SourceRef,
    Ventilation,
    ac_action,
    ac_climate_mode,
    active_state_from_raw,
    capability_modes,
    format_temperature,
    named_mode_id,
    named_mode_name,
    override_command,
    override_reason,
    packed_custom_temperature,
    parse_named_modes,
    parse_override_entries,
    schedule_preset_commands,
    set_temperature_plan,
    step_temperature_command,
    temperature_unit,
    unpack_custom_temperature,
    ventilation_modes,
    ventilation_presets,
    ventilation_timer_command,
)
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure.model import Control, MsInfo, Structure
from aioloxone.structure.parse import parse_structure
from aioloxone.structure.units import TemperatureUnit
from fixtures import (
    OBJECT_ID_RE,
    REPOSITORY_ROOT,
    load_synthetic_house,
    make_control,
    new_object_id,
)

_ROOT = REPOSITORY_ROOT
_STUB = _ROOT / "docs/provenance/interface/aioloxone/controls/climate.pyi"
_SOURCE = _ROOT / "src/aioloxone/controls/climate.py"
_VECTORS = json.loads((_ROOT / "docs/spec/vectors/controls-climate.json").read_text(encoding="utf-8"))
_CASES: dict[str, dict[str, Any]] = {case["id"]: case for case in _VECTORS["cases"]}
_FIXTURE = json.loads((_ROOT / "tests/fixtures/controls/A.11.json").read_text(encoding="utf-8"))

#: Synthetic object ids in Loxone's printable 8-4-4-16 device shape — the only
#: shape new synthetic material may use [SR-4.3, `fixtures.OBJECT_ID_RE`].
_UUID = new_object_id("climate/block")


#: A boolean is not a code and not a number anywhere in this family [README §Value reading].
_BOOL_IS_NOT_A_CODE: object = True

#: A digital payload that arrives as a real boolean [S inputs.md §Digital].
_BOOL_ON: object = True
_BOOL_OFF: object = False

#: Values a digital state has no row for: none of them says on or off
#: [S inputs.md §Digital, "empty string, everything else → None"].
_SAYS_NOTHING: Final[tuple[object, ...]] = ("true", "false", "yes", "", "   ", "warm", None, [], {}, b"on")


def _wrong(value: object) -> Any:
    """Hand a value of the wrong shape to a builder or reader that must refuse it [README §Refusal]."""
    return cast("Any", value)


#: The synthetic uuid this file places in role slots that need a state reference.
_SRC = new_object_id("climate/linked-source")
_AC = new_object_id("climate/linked-ac")

#: The cases ``test_ventilation.py`` asserts, kept here only so the partition of
#: the vector file is checked in both directions.
VENTILATION_CLAIMED = frozenset({"ctl-cl-025", "ctl-cl-026", "ctl-cl-027", "ctl-cl-028"})

_CONTROL_BY_TYPE: dict[str, type[Any]] = {
    "IRoomControllerV2": IRoomControllerV2,
    "IRoomController": IRoomController,
    "ClimateController": ClimateController,
    "ClimateControllerUS": ClimateControllerUS,
    "AcControl": AcControl,
}


def _case(case_id: str) -> dict[str, Any]:
    return _CASES[case_id]


def _parse_control(entry: dict[str, Any]) -> Any:
    """Parse one control entry through the real parser and return the model object.

    The house comes from ``tests/controls/fixtures.py`` so the rooms, categories
    and ``msInfo`` a control can be resolved against are the shared synthetic
    ones; only the ``controls`` section is replaced by the entry under test.
    """
    document = load_synthetic_house()
    document["controls"] = {entry["uuidAction"]: entry}
    parsed = parse_structure(document)
    return parsed.all_controls[entry["uuidAction"]]


def _block[T: Control](
    cls: type[T],
    *,
    states: dict[str, Any] | None = None,
    details: dict[str, Any] | None = None,
    raw: dict[str, Any] | None = None,
) -> T:
    """Build one control of ``cls`` through ``fixtures.make_control`` and the parser.

    ``states`` is the file's **role map** (role name → state uuid), never live
    values [D §IRCv2 3044-3224]; a test hands a wire value to the decoder
    directly. ``raw`` merges extra members verbatim, which is how an inline-JSON
    text state map or a missing member is built.
    """
    entry = make_control(
        cls.loxone_type,
        name=f"{cls.loxone_type} block",
        label=f"climate/{cls.loxone_type}",
        uuid=_UUID,
        uuid_action=_UUID,
        states=states or {},
        details=details or {},
        raw=raw,
    )
    return cast("T", _parse_control(entry))


def _fixture_control(name: str) -> Control:
    """Parse the package's ``A.11.json`` overlay and return one named block."""
    for control in _fixture_structure().all_controls.values():
        if control.name == name:
            return control
    missing = f"{name} is not in the A.11 overlay"
    raise AssertionError(missing)


@lru_cache(maxsize=1)
def _fixture_structure() -> Structure:
    """The overlay document parsed once through the real parser."""
    return parse_structure(_FIXTURE)


def _fixture_block[T: Control](cls: type[T], name: str) -> T:
    """Return one block of the package's ``A.11.json`` overlay, parsed for real."""
    control = _fixture_control(name)
    assert isinstance(control, cls), f"{name} parses as {type(control).__name__}, not {cls.__name__}"
    return control


def _role(name: str, key: str) -> Any:
    """The value the overlay's role map carries for one documented role."""
    return _fixture_control(name).states.get(key)


def _detail(name: str, key: str) -> Any:
    """The value the overlay's details map carries for one documented key."""
    return _fixture_control(name).details.get(key)


class _PrivateReader(Protocol):
    """The shape of a block's private state reader [interface: not a public name]."""

    def _decode(self, state_name: str, raw: object) -> object | None: ...


def _read(block: Control, state_name: str, raw: object) -> object | None:
    """Read one pushed value with a block's **private** state reader.

    The frozen interface of `aioloxone.controls.climate` declares the public
    `decode` for the v2 and ventilation blocks only, so the v1 and AcControl
    readers are private helpers reached by the shared state-reading path. This is
    the one place the private name appears, so the test still pins the reader
    without widening the module's public surface.
    """
    reader = cast("_PrivateReader", block)._decode  # noqa: SLF001 - pinned private by the interface
    return reader(state_name, raw)


def _refusal(call: Callable[..., object], word: str = "argument_out_of_range") -> LoxoneArgumentError:
    """Run a builder that must refuse, and return the refusal it raised."""
    with pytest.raises(LoxoneArgumentError) as caught:
        call()
    error = caught.value
    assert error.reason == word
    assert isinstance(error, ValueError)
    return error


# --- the vector file itself ------------------------------------------------


def test_vector_file_is_the_climate_group() -> None:
    assert _VECTORS["vectors_version"] == 1
    assert _VECTORS["layer"] == "controls"
    assert len(_CASES) == 35


def _stub_declarations(path: Path) -> tuple[dict[str, list[str]], set[str]]:
    """Read the frozen interface stub: fields per class, and every declared name."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    declared: dict[str, list[str]] = {}
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            names.add(node.name)
            declared[node.name] = [
                stmt.target.id
                for stmt in node.body
                if isinstance(stmt, ast.AnnAssign)
                and isinstance(stmt.target, ast.Name)
                and "ClassVar" not in ast.dump(stmt.annotation)
            ]
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            names.add(node.name)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return declared, names


#: ``docs/provenance/interface/`` is repository evidence - the frozen API
#: snapshots this package is compared against - and it does not ship in the
#: sdist (WP-P.9, finding L-M9). In a checkout these run; in an extracted sdist
#: they skip with a reason instead of failing on a missing file, so the archive's
#: own suite stays green for a packager.
_NEEDS_THE_SNAPSHOT = pytest.mark.skipif(
    not _STUB.exists(), reason="the interface snapshots are repository evidence and do not ship in the sdist"
)


@_NEEDS_THE_SNAPSHOT
def test_every_interface_name_exists() -> None:
    """The pinned snapshot names nothing that this lane dropped."""
    _, names = _stub_declarations(_STUB)
    assert names, "the stub snapshot must exist"
    missing = sorted(name for name in names if not hasattr(climate_module, name))
    assert missing == []


@_NEEDS_THE_SNAPSHOT
def test_view_field_names_match_the_frozen_interface() -> None:
    """`interface_check.py` pins functions; the view field names are pinned here."""
    declared, _ = _stub_declarations(_STUB)
    inherited = {field.name for field in fields(Control)}
    checked = 0
    for class_name, stub_fields in declared.items():
        declared_class = getattr(climate_module, class_name)
        if not is_dataclass(declared_class):
            continue
        checked += 1
        # Only a Control subclass inherits base field names; a plain view keeps
        # every one of its own, even when the base Control happens to use it too.
        skip = inherited if isinstance(declared_class, type) and issubclass(declared_class, Control) else set()
        own = [field.name for field in fields(declared_class) if field.name not in skip]
        assert own == stub_fields, class_name
    assert checked >= 15


@_NEEDS_THE_SNAPSHOT
def test_no_public_name_beyond_the_snapshot() -> None:
    """Every public name this module defines is one the frozen snapshot declares.

    The snapshot gives the public `decode` to the v2 and ventilation blocks only,
    so `AcControl` and `IRoomController` hold theirs as a private `_decode`; an
    extra public name here would be a signature no owner ruling has pinned.
    """
    _, names = _stub_declarations(_STUB)
    declared_names = names | _stub_all_names(_STUB)
    extra = sorted(_module_public_names(_SOURCE) - declared_names)
    assert extra == [], f"public names the snapshot does not declare: {extra}"
    assert set(climate_module.__all__) <= declared_names
    members = _stub_class_members(_STUB)
    for class_name, declared_members in members.items():
        declared_class = getattr(climate_module, class_name)
        inherited: set[str] = set()
        for parent in getattr(declared_class, "__mro__", ()):
            if parent.__module__ != climate_module.__name__:
                inherited |= {name for name in vars(parent) if not name.startswith("_")}
        own = {name for name in vars(declared_class) if not name.startswith("_")}
        assert own - declared_members - inherited == set(), class_name


def _stub_class_members(path: Path) -> dict[str, set[str]]:
    """The public members each class of the frozen snapshot declares."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    members: dict[str, set[str]] = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        found: set[str] = set()
        for statement in node.body:
            name: str | None = None
            if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
                name = statement.name
            elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
                name = statement.target.id
            elif isinstance(statement, ast.Assign):
                found.update(target.id for target in statement.targets if isinstance(target, ast.Name))
            if name is not None and not name.startswith("_"):
                found.add(name)
        members[node.name] = found
    return members


def _stub_all_names(path: Path) -> set[str]:
    """The snapshot's own ``__all__`` - the names it re-exports without declaring."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            values = (element for element in getattr(node.value, "elts", []) if isinstance(element, ast.Constant))
            return {element.value for element in values if isinstance(element.value, str)}
    return set()


def _module_public_names(path: Path) -> set[str]:
    """The names one module defines at top level and does not underscore."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            if not node.name.startswith("_"):
                found.add(node.name)
        elif isinstance(node, ast.Assign):
            found.update(
                target.id for target in node.targets if isinstance(target, ast.Name) and not target.id.startswith("_")
            )
        elif isinstance(node, ast.AnnAssign):
            target = node.target
            if isinstance(target, ast.Name) and not target.id.startswith("_"):
                found.add(target.id)
    return found


def _stub_annotations(path: Path) -> dict[str, str]:
    """The module-level annotations the snapshot carries, as source text."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.target.id: ast.unparse(node.annotation)
        for node in tree.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }


@_NEEDS_THE_SNAPSHOT
def test_module_annotations_match_the_snapshot() -> None:
    """A module-level constant keeps the snapshot's own annotation.

    The snapshot pins `TYPES` as a plain `tuple[type[Control], ...]` while the
    counts and flags are `Final[...]`: adding `Final` here would be a different
    declaration than the one the owner froze, and `interface_check.py` reads the
    annotation, not the value.
    """
    pinned = _stub_annotations(_STUB)
    written = _stub_annotations(_SOURCE)
    drift = {name: (pinned[name], written.get(name)) for name in pinned if written.get(name) != pinned[name]}
    assert drift == {}


def test_synthetic_ids_use_the_device_shape() -> None:
    """Every id this file mints is Loxone's printable 8-4-4-16 device shape [SR-4.3].

    A five-group id (8-4-4-4-16) is not a Loxone object id, and a test that hands
    one to a reader pins a shape no Miniserver sends.
    """
    minted = (_UUID, _SRC, _AC, _block(IRoomControllerV2).uuid, _block(AcControl).uuid_action)
    for identifier in minted:
        assert OBJECT_ID_RE.fullmatch(identifier), identifier


def test_no_given_key_is_named_current() -> None:
    """`current` is prose about the old library and must stay unambiguous [README §Vectors]."""
    for case in _CASES.values():
        assert "current" not in case["given"]


def test_every_vector_case_is_claimed_by_a_test() -> None:
    """The climate and ventilation handlers together own every case."""
    assert frozenset(_CASES) == frozenset(HANDLERS) | VENTILATION_CLAIMED
    assert not frozenset(HANDLERS) & VENTILATION_CLAIMED


# --- the vector cases ------------------------------------------------------


def _packed_case(case: dict[str, Any]) -> None:
    given = case["given"]
    packed = packed_custom_temperature(given["temperature"], heating=given["heating"], cooling=given["cooling"])
    assert packed == case["expect"]["value"]


def _unpack_case(case: dict[str, Any]) -> None:
    got = unpack_custom_temperature(case["given"]["raw"])
    expect = case["expect"]
    assert got.mode == expect["mode"]
    assert got.is_custom is expect["is_custom"]
    assert got.temperature == expect["temperature"]
    assert got.heating_allowed is expect.get("heating_allowed", False)
    assert got.cooling_allowed is expect.get("cooling_allowed", False)


def _active_state_case(case: dict[str, Any]) -> None:
    state = active_state_from_raw(case["given"]["raw"])
    expect = case["expect"]
    assert (state.mode.value if state.mode is not None else None) == expect["mode"]
    custom = expect["custom"]
    if custom is None:
        assert state.custom is None
    else:
        assert state.custom is not None
        assert state.custom.temperature == pytest.approx(custom["temperature"])
        assert state.custom.heating_allowed is custom["heating_allowed"]
        assert state.custom.cooling_allowed is custom["cooling_allowed"]
    assert state.is_known is expect["is_known"]


def _override_case(case: dict[str, Any]) -> None:
    given = case["given"]
    assert override_command(given["mode_id"], given["until"], given["temperature"]) == case["expect"]["action"]


def _format_case(case: dict[str, Any]) -> None:
    assert [format_temperature(value) for value in case["given"]["values"]] == case["expect"]["results"]


def _step_case(case: dict[str, Any]) -> None:
    expected = case["expect"]["action"]
    if expected is None:
        # `ctl-cl-016`'s null means "no command is sent". An empty action is a
        # sendable segment since L-M12, so the typed way to express "nothing to
        # send" is the builder refusing the zero delta, not returning "".
        with pytest.raises(LoxoneArgumentError) as refused:
            step_temperature_command(case["given"]["delta"])
        assert refused.value.reason == "argument_out_of_range"
    else:
        assert step_temperature_command(case["given"]["delta"]) == expected


def _comfort_temperature_case(case: dict[str, Any]) -> None:
    block = _block(IRoomControllerV2)
    given = case["given"]
    assert block.command_comfort_temperature(given["temperature"]) == case["expect"]["action"]


def _us_mode_case(case: dict[str, Any]) -> None:
    block = _block(ClimateControllerUS)
    given = case["given"]
    if "error" in case["expect"]:
        _refusal(lambda: block.command_mode(given["mode"]), case["expect"]["error"])
    else:
        assert block.command_mode(given["mode"]) == case["expect"]["action"]


def _us_mode_timer_case(case: dict[str, Any]) -> None:
    given = case["given"]
    block = _block(ClimateControllerUS)
    assert block.command_mode_timer(given["mode"], given["until"], given["mode_end"]) == case["expect"]["action"]


def _room_mode_case(case: dict[str, Any]) -> None:
    block = _block(IRoomController)
    assert block.command_mode(case["given"]["mode"]) == case["expect"]["action"]


def _room_timer_case(case: dict[str, Any]) -> None:
    given = case["given"]
    block = _block(IRoomController)
    assert block.command_start_timer(given["temperature_id"], given["seconds"]) == case["expect"]["action"]


def _room_set_temperature_case(case: dict[str, Any]) -> None:
    given = case["given"]
    block = _block(IRoomController)
    assert block.command_set_temperature(given["temperature_id"], given["temperature"]) == case["expect"]["action"]


def _tolerance_case(case: dict[str, Any]) -> None:
    block = _block(IRoomControllerV2)
    actions = [block.command_comfort_tolerance(value) for value in case["given"]["values"]]
    assert actions == case["expect"]["actions"]


def _capability_case(case: dict[str, Any]) -> None:
    expect = case["expect"]
    heat, cool, shading, ventilation, passive, range_capable = (
        expect["heat"],
        expect["cool"],
        expect["shading"],
        expect["ventilation"],
        expect["passive_cooling"],
        expect["range_capable"],
    )
    for position, raw in enumerate(case["given"]["raws"]):
        flags = CapabilityBits(raw)
        assert (CapabilityBits.ACTIVE_HEAT in flags) is heat[position]
        assert (CapabilityBits.ACTIVE_COOL in flags) is cool[position]
        assert (CapabilityBits.SHADING in flags) is shading[position]
        assert (CapabilityBits.VENTILATION in flags) is ventilation[position]
        assert (CapabilityBits.PASSIVE_COOLING in flags) is passive[position]
        block = _block(IRoomControllerV2, details={"possibleCapabilities": raw})
        assert block.range_possible is range_capable[position]
        modes = capability_modes(raw)
        assert (ClimateMode.HEAT in modes) is heat[position]
        assert (ClimateMode.COOL in modes) is cool[position]
        assert (ClimateMode.HEAT_COOL in modes) is (heat[position] and cool[position])


def _operating_mode_presentation_case(case: dict[str, Any]) -> None:
    """IRCv2: each code's neutral mode; codes 1 and 2 are automatic [S owner ruling 2026-11-11]."""
    modes = [OperatingMode(code).climate_mode for code in case["given"]["values"]]
    assert [mode.value for mode in modes] == case["expect"]["modes"]


def _room_climate_mode_case(case: dict[str, Any]) -> None:
    """IRC v1: each mode code's neutral mode under the given service mode [S owner ruling 2026-11-11]."""
    given = case["given"]
    block = _block(IRoomController)
    modes = [block.climate_mode(code, given["service_mode"]) for code in given["values"]]
    assert [mode.value for mode in modes] == case["expect"]["modes"]


HANDLERS: dict[str, Callable[[dict[str, Any]], None]] = {
    "ctl-cl-001": _packed_case,
    "ctl-cl-002": _packed_case,
    "ctl-cl-003": _packed_case,
    "ctl-cl-004": _packed_case,
    "ctl-cl-005": _packed_case,
    "ctl-cl-006": _unpack_case,
    "ctl-cl-007": _unpack_case,
    "ctl-cl-008": _active_state_case,
    "ctl-cl-009": _active_state_case,
    "ctl-cl-010": _active_state_case,
    "ctl-cl-011": _override_case,
    "ctl-cl-012": _override_case,
    "ctl-cl-013": _format_case,
    "ctl-cl-014": _step_case,
    "ctl-cl-015": _step_case,
    "ctl-cl-016": _step_case,
    "ctl-cl-017": _comfort_temperature_case,
    "ctl-cl-018": _us_mode_case,
    "ctl-cl-019": _us_mode_case,
    "ctl-cl-020": _us_mode_timer_case,
    "ctl-cl-021": _us_mode_timer_case,
    "ctl-cl-022": _room_mode_case,
    "ctl-cl-023": _room_timer_case,
    "ctl-cl-024": _room_set_temperature_case,
    "ctl-cl-029": _active_state_case,
    "ctl-cl-030": _active_state_case,
    "ctl-cl-031": _active_state_case,
    "ctl-cl-032": _capability_case,
    "ctl-cl-033": _tolerance_case,
    "ctl-cl-034": _operating_mode_presentation_case,
    "ctl-cl-035": _room_climate_mode_case,
}


@pytest.mark.parametrize("case_id", sorted(HANDLERS))
def test_climate_vector(case_id: str) -> None:
    case = _case(case_id)
    assert case["source"].startswith("["), case_id
    HANDLERS[case_id](case)


# --- the documented constants and the shared number encoding ---------------


def test_documented_constants() -> None:
    assert CUSTOM_TEMPERATURE_FLAG == 0x10
    assert HEATING_ALLOWED_FLAG == 0x20
    assert COOLING_ALLOWED_FLAG == 0x40
    assert TEMPERATURE_SCALE == 10
    assert OVERRIDE_UNTIL_OPEN == "-1"
    assert TEMPERATURE_STEP == 0.5


def test_temperature_formatter_shortest_form() -> None:
    """README §Numbers on the wire, and N7: an explicit 0 stays 0."""
    assert format_temperature(22.0) == "22"
    assert format_temperature(21.5) == "21.5"
    assert format_temperature(21.500000000000004) == "21.5"
    assert format_temperature(0) == "0"
    assert format_temperature(-0.0) == "0"
    assert format_temperature(0.0) == "0"
    assert format_temperature(-5) == "-5"
    assert format_temperature(_wrong("21.5")) == "21.5"
    _refusal(lambda: format_temperature(_wrong("warm")))


@pytest.mark.parametrize(
    ("not_a_number", "message"),
    [
        (float("nan"), "nan is not a finite number"),
        (float("inf"), "inf is not a finite number"),
        (float("-inf"), "-inf is not a finite number"),
        (True, "a boolean is not a command number: True"),
        (None, "None is not a finite number"),
        ("warm", "'warm' is not a finite number"),
    ],
)
def test_the_temperature_formatter_validates_through_the_shared_gate(not_a_number: object, message: str) -> None:
    """One refusal, one set of words — the layer's, not this family's.

    Finding P.11b-8: `format_temperature` carried its own check and its own
    "temperature is not an accepted value" message, so the family had a second
    validation path next to `_shared.number_argument`. It now calls that gate,
    which is why the text is the layer's.
    """
    with pytest.raises(LoxoneArgumentError) as caught:
        format_temperature(_wrong(not_a_number))
    assert caught.value.reason == "argument_out_of_range"
    assert caught.value.args[0] == message


def test_packed_custom_temperature_documented_example() -> None:
    """22.5 °C heating only is the document's own worked example: 57648 [D 2386-2415]."""
    assert packed_custom_temperature(22.5, heating=True, cooling=False) == 57648
    assert packed_custom_temperature(22.5, heating=True, cooling=True) == 57712
    assert packed_custom_temperature(0.0, heating=True, cooling=True) == 112
    assert unpack_custom_temperature(57648).temperature == 22.5
    assert unpack_custom_temperature(packed_custom_temperature(-5.0, heating=False, cooling=True)).temperature == -5.0
    _refusal(lambda: packed_custom_temperature(_wrong("cold"), heating=True, cooling=True))
    _refusal(lambda: unpack_custom_temperature(_wrong(None)))


def test_active_state_decodes_on_the_flag_not_a_size_threshold() -> None:
    """16, 48, 80 and 112 are custom temperatures of 0 °C [D §IRC Daytimer v2 2398]."""
    for raw in (16, 48, 80, 112):
        state = active_state_from_raw(raw)
        assert state.custom is not None
        assert state.mode is None
        assert state.is_known is True
    for code, mode in ((0, ActiveMode.ECONOMY), (1, ActiveMode.COMFORT), (4, ActiveMode.OFF)):
        assert active_state_from_raw(code).mode is mode
    assert active_state_from_raw(5).is_known is False
    assert active_state_from_raw(15).is_known is False


def test_active_state_reports_no_information_for_a_value_that_is_not_one() -> None:
    for raw in (_wrong(None), _wrong("not-a-value"), _wrong(_BOOL_IS_NOT_A_CODE), _wrong([]), -1):
        state = active_state_from_raw(raw)
        assert state.is_known is False


def test_override_reason_codes_and_the_unknown_word() -> None:
    """The code table is [D §IRCv2 3086-3106]; the slugs are ours [I LC-A.11-3]."""
    assert override_reason(0) == "none"
    assert override_reason("1") == "presence-comfort"
    assert override_reason(8) == "overridden-by-source"
    assert override_reason(20) == "different-from-central"
    for code in (21, -1, None, "reason-string", True):
        assert override_reason(code) == "unknown"


def test_override_entries_decode_tolerantly() -> None:
    """`end` 0 means still active; a broken record is skipped, never fatal [D 3079-3126]."""
    text = json.dumps(
        [
            {"start": 100, "end": 0, "reason": 11, "level": 2, "severity": 1, "source": "Owner", "isTimer": True},
            {"start": 5, "end": 9},
            "not a record",
            {"end": 7},
        ]
    )
    entries = parse_override_entries(text)
    assert len(entries) == 2
    first, second = entries
    assert isinstance(first, OverrideEntry)
    assert (first.start, first.end, first.reason_code, first.reason) == (100, 0, 11, "manual")
    assert (first.level, first.severity) == (2, 1)
    assert first.source == "Owner"
    assert first.is_timer is True
    assert second.reason == "unknown"
    assert second.reason_code is None
    assert second.source is None
    assert second.is_timer is None
    assert parse_override_entries({"not": "a list"}) == ()
    assert parse_override_entries([]) == ()
    assert parse_override_entries(None) == ()


def test_override_command_slots() -> None:
    """`{until}` never slides into `{temp}` [I LC-A.11-1]."""
    assert override_command(3) == "override/3"
    assert override_command("3", 12345) == "override/3/12345"
    assert override_command(57648, None, 22.5) == f"override/57648/{OVERRIDE_UNTIL_OPEN}/22.5"
    assert override_command(3, 12345, 21.0) == "override/3/12345/21"
    _refusal(lambda: override_command("Away"))
    _refusal(lambda: override_command(_wrong(None)))


def test_absolute_time_slots_are_exact_whole_seconds() -> None:
    """A `{until}` stamp is a whole epoch second, or the documented 0 / -1 sentinel.

    Finding P.11b-5: the slot went through the float-based integer reader, so
    `-10` was accepted as an instant and `2**53 + 1` lost its low bit on the
    way to the wire.
    """
    us = _block(ClimateControllerUS)
    exact = 2**53 + 1
    assert override_command(3, exact) == f"override/3/{exact}"
    assert us.command_mode_timer(2, exact, 0) == f"startmodetimer/2/{exact}/0"
    assert us.command_start_emergency_timer(exact) == f"startEmergencyTimer/{exact}"
    assert us.command_start_ventilation_timer(0) == "startVentilationTimer/0"
    assert override_command(3, 0) == "override/3/0", "0 stops a timer [D §ClimateControllerUS 2026-2036]"
    assert override_command(3, -1) == "override/3/-1", "-1 is the open/endless sentinel"
    for nothing_documented in (-10, -2):
        _refusal(lambda value=nothing_documented: override_command(3, value))
        _refusal(lambda value=nothing_documented: us.command_mode_timer(0, value, 0))
        _refusal(lambda value=nothing_documented: us.command_start_emergency_timer(value))
        _refusal(lambda value=nothing_documented: us.command_start_ventilation_timer(value))
    _refusal(lambda: override_command(3, _wrong(12.5)))


def test_schedule_preset_commands() -> None:
    """Back to the schedule: stop the override, else the automatic mode [I LC-A.11-5]."""
    assert schedule_preset_commands(is_overridden=True, operating_mode=OperatingMode.AUTO_HEAT) == ("stopOverride",)
    assert schedule_preset_commands(is_overridden=False, operating_mode=None) == ("setOperatingMode/0",)


def test_capability_modes_follow_the_mask() -> None:
    both = CapabilityBits.ACTIVE_HEAT | CapabilityBits.ACTIVE_COOL
    assert capability_modes(both) == (
        ClimateMode.OFF,
        ClimateMode.AUTO,
        ClimateMode.HEAT,
        ClimateMode.COOL,
        ClimateMode.HEAT_COOL,
    )
    assert capability_modes(both, range_allowed=False) == (
        ClimateMode.OFF,
        ClimateMode.AUTO,
        ClimateMode.HEAT,
        ClimateMode.COOL,
    )
    assert capability_modes(CapabilityBits.ACTIVE_HEAT) == (
        ClimateMode.OFF,
        ClimateMode.AUTO,
        ClimateMode.HEAT,
    )
    assert capability_modes(CapabilityBits.SHADING) == (ClimateMode.OFF,)
    assert capability_modes("not-a-mask") == ()


# --- the set-temperature plan ---------------------------------------------


def _plan_state(**overrides: Any) -> ClimateTargetState:
    values: dict[str, Any] = {
        "operating_mode": OperatingMode.AUTO_HEAT_COOL,
        "active_state": ActiveState(mode=ActiveMode.COMFORT, custom=None),
        "range_possible": True,
        "comfort_temperature": 22.0,
        "comfort_temperature_cool": 24.0,
        "absent_min_offset": 2.0,
        "absent_max_offset": 2.0,
    }
    values.update(overrides)
    return ClimateTargetState(**values)


def test_plan_custom_active_value_keeps_its_permission_bits() -> None:
    """22.0 heating-only packs to (220 << 8) | 0x30 = 56368 [D 2404-2415]."""
    custom = unpack_custom_temperature(packed_custom_temperature(21.0, heating=True, cooling=False))
    state = _plan_state(active_state=ActiveState(mode=None, custom=custom))
    assert set_temperature_plan(state, target_low=22.0) == ("override/56368/-1/22",)
    assert set_temperature_plan(state) == ()


def test_plan_manual_paths_write_the_manual_target() -> None:
    manual_active = _plan_state(active_state=ActiveState(mode=ActiveMode.MANUAL, custom=None))
    assert set_temperature_plan(manual_active, target=20.5) == ("setManualTemperature/20.5",)
    manual_operating = _plan_state(operating_mode=OperatingMode.MANUAL_HEAT)
    assert set_temperature_plan(manual_operating, target_low=20.0) == ("setManualTemperature/20",)
    single_comfort = _plan_state(range_possible=False)
    assert set_temperature_plan(single_comfort, target=0) == ("setManualTemperature/0",)
    assert set_temperature_plan(_plan_state(active_state=ActiveState(mode=ActiveMode.MANUAL, custom=None))) == ()


def test_plan_comfort_window_writes_both_comfort_values() -> None:
    assert set_temperature_plan(_plan_state(), target_low=21.5, target_high=25.0) == (
        "setComfortTemperature/21.5",
        "setComfortTemperatureCool/25",
    )


def test_plan_drops_a_command_the_state_already_reports() -> None:
    """`Code 200` proves nothing, so a redundant write is dropped [O + S]."""
    assert set_temperature_plan(_plan_state(), target_low=22.0, target_high=25.0) == ("setComfortTemperatureCool/25",)
    assert set_temperature_plan(_plan_state(), target_low=22.0, target_high=24.0) == ()


def test_plan_economy_window_writes_floored_offsets() -> None:
    """Comfort minus the target, onto the 0.5 step and never below 0 [D 3258-3271 + P floor].

    The Economy window is `activeMode` 0 - a falsy mode - so this also pins that
    the window is chosen by identity and not by truthiness
    [S climate.md §Improvements].
    """
    state = _plan_state(active_state=ActiveState(mode=ActiveMode.ECONOMY, custom=None))
    assert set_temperature_plan(state, target_low=19.2, target_high=26.4) == ("setAbsentMinTemperature/2.5",)
    assert set_temperature_plan(state, target_low=23.0, target_high=20.0) == (
        "setAbsentMinTemperature/0",
        "setAbsentMaxTemperature/0",
    )
    no_comfort = _plan_state(
        active_state=ActiveState(mode=ActiveMode.ECONOMY, custom=None),
        comfort_temperature=None,
        comfort_temperature_cool=None,
    )
    assert set_temperature_plan(no_comfort, target_low=18.0) == ("setComfortModeTemp/18",)
    cool_only = _plan_state(active_state=ActiveState(mode=ActiveMode.ECONOMY, custom=None), comfort_temperature=None)
    assert set_temperature_plan(cool_only, target_low=18.0, target_high=27.0) == ("setAbsentMaxTemperature/3",)


@pytest.mark.parametrize("not_a_temperature", [float("nan"), float("inf"), float("-inf"), True, False])
def test_plan_validates_every_target_before_it_computes_an_offset(not_a_temperature: object) -> None:
    """A supplied target refuses *before* plan selection and offset arithmetic.

    Finding P.11b-6: with comfort 21 °C and an Economy window, `target_low=nan`
    reached `math.floor` as a bare ``ValueError``, `±inf` reached the offset as
    an ``OverflowError``, and `True` produced `setAbsentMinTemperature/20` — a
    command built from 1 °C that nobody asked for. Both the module rule and the
    control's own method refuse them with the typed argument error.
    """
    state = _plan_state(
        active_state=ActiveState(mode=ActiveMode.ECONOMY, custom=None),
        comfort_temperature=21.0,
        comfort_temperature_cool=21.0,
    )
    with pytest.raises(LoxoneArgumentError) as caught:
        set_temperature_plan(state, target_low=_wrong(not_a_temperature))
    assert caught.value.reason == "argument_out_of_range"
    for kwargs in ({"target_high": not_a_temperature}, {"target": not_a_temperature}):
        with pytest.raises(LoxoneArgumentError):
            set_temperature_plan(state, **{key: _wrong(value) for key, value in kwargs.items()})
    with pytest.raises(LoxoneArgumentError):
        _block(IRoomControllerV2).command_set_temperature_plan(state, _wrong(not_a_temperature))
    assert set_temperature_plan(state, target_low=20.0) == ("setAbsentMinTemperature/1",)


@pytest.mark.parametrize(
    "extreme", [{"target_low": -1e308}, {"target_low": 1e308}, {"target_high": 1e308}, {"target_high": -1e308}]
)
def test_plan_refuses_an_economy_offset_no_float_can_hold(extreme: dict[str, float]) -> None:
    """A finite target whose 0.5-step offset overflows is a typed refusal (review P.11b item 4).

    Each operand is finite and passes the argument gate, but with comfort at
    21 °C ``(21 - -1e308) / 0.5`` is ``inf`` and ``math.floor`` raised a bare
    ``OverflowError``. The offset is refused with ``argument_out_of_range``
    at the arithmetic boundary instead.
    """
    state = _plan_state(
        active_state=ActiveState(mode=ActiveMode.ECONOMY, custom=None),
        comfort_temperature=21.0,
        comfort_temperature_cool=21.0,
    )
    with pytest.raises(LoxoneArgumentError) as caught:
        set_temperature_plan(state, **extreme)
    assert caught.value.reason == "argument_out_of_range"


def test_plan_building_protection_writes_the_eco_plus_limits() -> None:
    """[R Config command table; LC-A.11-7] - no reported Eco+ state to compare with."""
    state = _plan_state(active_state=ActiveState(mode=ActiveMode.BUILDING_PROTECT, custom=None))
    assert set_temperature_plan(state, target_low=16.0, target_high=27.5) == (
        "setecoplusmintemperature/16",
        "setecoplusmaxtemperature/27.5",
    )


def test_plan_falls_back_to_the_absolute_comfort_step() -> None:
    off_window = _plan_state(active_state=ActiveState(mode=ActiveMode.OFF, custom=None))
    assert set_temperature_plan(off_window, target=20.0) == ("setComfortModeTemp/20",)
    # A window the plan has no row for falls through to the single-number row even
    # when the request names both bounds (climate.md §The set-temperature plan).
    assert set_temperature_plan(off_window, target_low=20.0, target_high=24.0) == ("setComfortModeTemp/20",)
    not_automatic = _plan_state(operating_mode=OperatingMode.OFF)
    assert set_temperature_plan(not_automatic, target_low=20.0) == ("setComfortModeTemp/20",)
    assert set_temperature_plan(_plan_state()) == ()


def test_plan_refuses_to_guess_a_window_for_an_unknown_active_mode() -> None:
    """An `activeMode` the mode table does not name is **no window** [S climate.md §The set-temperature plan].

    The rule list has no "unknown activeMode" row, so such a request belongs to
    the "anything else with one number" row. Choosing Comfort here would write two
    absolute comfort temperatures the caller never asked for, and an
    out-of-range `activeMode` is exactly what a newer firmware can report
    [README §Value reading 3].
    """
    unknown = _plan_state(active_state=active_state_from_raw(99))
    assert unknown.active_state.mode is None, "99 names no mode, so there is no window"
    assert set_temperature_plan(unknown, target_low=20.0, target_high=24.0) == ("setComfortModeTemp/20",)
    # Only the heating-side number is "one number" for the absolute row: a lone
    # cool bound has no documented absolute command to become (the lane report
    # carries the wording question for climate.md §The set-temperature plan).
    assert set_temperature_plan(unknown, target_high=24.0) == ()
    assert set_temperature_plan(unknown, target=24.0) == ("setComfortModeTemp/24",)
    assert set_temperature_plan(unknown) == ()
    # The named windows still take their own rows.
    comfort = replace(unknown, active_state=active_state_from_raw(int(ActiveMode.COMFORT)))
    assert set_temperature_plan(comfort, target_low=20.0, target_high=25.0) == (
        "setComfortTemperature/20",
        "setComfortTemperatureCool/25",
    )


# --- the shared digital decode ---------------------------------------------


def test_digital_reader_follows_the_shared_table_row_by_row() -> None:
    """`inputs.md` §Digital is the decoder's contract — and it is not "not off" [S].

    The rows, on a real digital state (`openWindow`): a bool is itself; a number
    > 0 is on and a number <= 0 is off, -1 included; a numeric string follows the
    number rule, so `"0"` is **off**; only `on`/`off` are words (trimmed, any
    case); everything else says nothing [D 0/1 tables, e.g. §SmokeAlarm
    5255-5260 + S].
    """
    block = _block(IRoomControllerV2)
    assert block.decode("openWindow", _BOOL_ON) is True
    assert block.decode("openWindow", _BOOL_OFF) is False
    for on in (1, 2, 0.5, "1", "2", "0.5", " 1 ", "on", "ON", " On "):
        assert block.decode("openWindow", on) is True, on
    for off in (0, -1, -0.5, "0", "0.0", "-1", "off", "OFF", " Off "):
        assert block.decode("openWindow", off) is False, off
    for says_nothing in _SAYS_NOTHING:
        assert block.decode("openWindow", says_nothing) is None, says_nothing


def test_the_text_boolean_is_a_details_spelling_never_a_state_spelling() -> None:
    """`singleComfortTemperature: "true"` is the one text boolean the sources carry [O spelling].

    ``tests/fixtures/controls/A.11.json`` carries that details flag as `"true"`
    text and as a JSON boolean, so a *details* flag reads both; a live digital
    state reads neither, because §Digital admits only `on`/`off` there and every
    other text says "keep the previous state".
    """
    as_text = _block(IRoomControllerV2, details={"singleComfortTemperature": "true"})
    assert as_text.typed_details.single_comfort_temperature is True
    as_words = _block(IRoomControllerV2, details={"SingleComfortTemperature": "off"})
    assert as_words.typed_details.single_comfort_temperature is False
    unreadable = _block(IRoomControllerV2, details={"singleComfortTemperature": "warm"})
    # A details flag that says nothing is not enabled - the state rule (keep the
    # previous state) does not apply to a configuration read [S].
    assert unreadable.typed_details.single_comfort_temperature is False
    heat_only = _fixture_block(IRoomControllerV2, "A11 Heat Only Controller")
    assert heat_only.typed_details.single_comfort_temperature is True
    assert _block(IRoomControllerV2).decode("openWindow", "true") is None


def test_ac_status_minus_one_reads_off() -> None:
    """A negative `status` is off: §Digital puts every number <= 0 on the off row [S]."""
    assert ac_action(-1, 2) is ClimateAction.OFF
    assert ac_climate_mode(-1, 2) is ClimateMode.OFF
    assert ac_action("0", 2) is ClimateAction.OFF
    assert ac_action("true", 2) is ClimateAction.OFF, "a text boolean is not a power reading [S]"
    assert ac_action("off", 2) is ClimateAction.OFF
    assert ac_action(None, 2) is ClimateAction.OFF, "no information is not on [S README §Value reading 1]"
    assert ac_action(1, 2) is ClimateAction.HEATING


def test_step_command_spells_the_amount() -> None:
    assert step_temperature_command(0.5) == "increasetemperature/0.5"
    assert step_temperature_command(-1) == "decreasetemperature/1"
    # `ctl-cl-016` expects *no command* for a zero delta. An empty action is a
    # sendable segment since finding L-M12, so the builder refuses a zero delta
    # with the typed argument error instead of handing out "" as a "no command"
    # sentinel that a caller could put on the wire (review M12/M13 ruling).
    with pytest.raises(LoxoneArgumentError) as refused:
        step_temperature_command(0)
    assert refused.value.reason == "argument_out_of_range"
    with pytest.raises(LoxoneArgumentError) as refused:
        step_temperature_command(_wrong("still"))
    assert refused.value.reason == "argument_out_of_range"


# --- the temperature unit --------------------------------------------------


def test_temperature_unit_reads_a_whole_unit_token() -> None:
    """`%.1f°C Fußboden` is Celsius: a substring test would misread it [X]."""
    assert temperature_unit("%.1f°F", None) is TemperatureUnit.FAHRENHEIT
    assert temperature_unit("%.1f°C Fußboden", None) is TemperatureUnit.CELSIUS
    assert temperature_unit("%.1f°F Fußboden", None) is TemperatureUnit.FAHRENHEIT


def test_temperature_unit_falls_back_to_the_project_unit() -> None:
    fahrenheit = MsInfo(temp_unit=TemperatureUnit.FAHRENHEIT)
    celsius = MsInfo(temp_unit=TemperatureUnit.CELSIUS)
    for fmt in ("%.1f°", "%.1f", "", None):
        assert temperature_unit(fmt, fahrenheit) is TemperatureUnit.FAHRENHEIT
        assert temperature_unit(fmt, celsius) is TemperatureUnit.CELSIUS
    assert temperature_unit("%.1f°K", None) is TemperatureUnit.CELSIUS
    assert temperature_unit(None, MsInfo(temp_unit=TemperatureUnit.FAHRENHEIT)) is TemperatureUnit.FAHRENHEIT
    assert temperature_unit(None, MsInfo(temp_unit=TemperatureUnit.CELSIUS)) is TemperatureUnit.CELSIUS
    assert temperature_unit(None, None) is TemperatureUnit.CELSIUS
    assert temperature_unit(None, MsInfo()) is TemperatureUnit.CELSIUS


def test_temperature_unit_is_the_structure_rule_itself() -> None:
    """One source of truth: a bare `°` before a label is no unit token (§5.3).

    `%.1f° Fußboden` carries no `F` token — the label's initial letter must
    not flip the unit the way the deleted climate-side reading did; the
    project unit decides (structure.md §5.3, vector T53-01 family).
    """
    assert temperature_unit("%.1f° Fußboden", None) is TemperatureUnit.CELSIUS
    assert temperature_unit("%.1f° Fußboden", MsInfo(temp_unit=TemperatureUnit.CELSIUS)) is TemperatureUnit.CELSIUS
    assert (
        temperature_unit("%.1f° Fußboden", MsInfo(temp_unit=TemperatureUnit.FAHRENHEIT)) is TemperatureUnit.FAHRENHEIT
    )


# --- IRoomControllerV2 -----------------------------------------------------


def test_v2_states_name_the_documented_roles() -> None:
    """`states` is the role map: every role carries a uuid, and no value [D §IRCv2 3044-3224]."""
    name = "A11 Dual Controller"
    states = _fixture_block(IRoomControllerV2, name).typed_states
    for role, key in (
        (states.active_mode, "activeMode"),
        (states.operating_mode, "operatingMode"),
        (states.current_mode, "currentMode"),
        (states.override_reason, "overrideReason"),
        (states.prepare_state, "prepareState"),
        (states.temp_actual, "tempActual"),
        (states.temp_target, "tempTarget"),
        (states.comfort_temperature, "comfortTemperature"),
        (states.comfort_temperature_cool, "comfortTemperatureCool"),
        (states.comfort_tolerance, "comfortTolerance"),
        (states.open_window, "openWindow"),
        (states.capabilities, "capabilities"),
        (states.co2, "co2"),
        (states.humidity_actual, "humidityActual"),
        (states.fan, "fan"),
        (states.vent_mode, "ventMode"),
        (states.co2_target, "co2Target"),
    ):
        assert role == _role(name, key), key
        assert role != key, "a role carries the uuid of the state, not its name"
    assert states.active_mode is not None
    assert states.active_mode != _SRC, "each role carries its own state uuid"


def test_v2_states_on_a_block_without_information() -> None:
    """A role the file does not carry stays ``None`` — never a guessed 0 [S README §Value reading 1]."""
    states = _block(IRoomControllerV2).typed_states
    assert states == IRoomControllerV2States()
    assert all(getattr(states, name) is None for name in states.__dataclass_fields__)


def test_v2_details_read_the_configured_block() -> None:
    details = _fixture_block(IRoomControllerV2, "A11 Dual Controller").typed_details
    assert details.format == "%.1f °C"
    assert details.timer_modes == (
        NamedMode(id=0, name="Away"),
        NamedMode(id=1, name="Here"),
        NamedMode(id=2, name="Frost protect"),
        NamedMode(id=50, name="Party"),
    )
    assert details.connected_inputs == 5
    assert details.possible_capabilities == CapabilityBits(3)
    assert details.single_comfort_temperature is False
    overlay = "A11 Dual Controller"
    assert details.linked_ac_controls == (_detail(overlay, "linkedAcControls")[0],)
    assert details.linked_fancoils == ({**_detail(overlay, "linkedFancoils")[0]},)
    assert details.sources == (SourceRef(name="A11 Input Source", uuid=_detail(overlay, "sources")[0]["uuid"]),)


def test_v2_detail_defaults_and_inline_json_spellings() -> None:
    """The document's "Default if not defined" values, and both key spellings [D §IRCv2 2996-3043 + O shape]."""
    block = _block(
        IRoomControllerV2,
        details={
            "timerModes": '[{"id": 0, "name": "Economy"}, {"name": "No id"}, {"id": 6, "name": "Off"}]',
            "possibleCapabilities": "64",
            "singleComfortTemperature": "true",
            "linkedFancoils": "not-json",
            "sources": [{"name": "No uuid"}, {"uuid": _SRC, "name": "Source"}],
        },
    )
    details = block.typed_details
    assert details.format is None
    assert details.timer_modes == (NamedMode(id=0, name="Economy"), NamedMode(id=6, name="Off"))
    assert details.possible_capabilities == CapabilityBits(64)
    assert details.single_comfort_temperature is True
    assert details.linked_ac_controls == ()
    assert details.linked_fancoils == ()
    assert details.sources == (SourceRef(name="Source", uuid=_SRC),)


def test_v2_range_possible_and_capability_modes() -> None:
    """Range capable is the heat *and* cooling bit; a single-comfort block cannot hold one [D 3029-3043]."""
    both = _fixture_block(IRoomControllerV2, "A11 Dual Controller")
    assert both.range_possible is True
    heat_only = _fixture_block(IRoomControllerV2, "A11 Heat Only Controller")
    assert heat_only.range_possible is False
    assert capability_modes(3) == (
        ClimateMode.OFF,
        ClimateMode.AUTO,
        ClimateMode.HEAT,
        ClimateMode.COOL,
        ClimateMode.HEAT_COOL,
    )
    assert capability_modes(3, range_allowed=False) == (
        ClimateMode.OFF,
        ClimateMode.AUTO,
        ClimateMode.HEAT,
        ClimateMode.COOL,
    )
    assert capability_modes(1) == (ClimateMode.OFF, ClimateMode.AUTO, ClimateMode.HEAT)
    assert capability_modes(2) == (ClimateMode.OFF, ClimateMode.AUTO, ClimateMode.COOL)
    assert capability_modes(0) == (ClimateMode.OFF,)
    assert capability_modes("warm") == (), "an unreadable mask yields no modes, not a default [S]"


def test_v2_capabilities_fall_back_to_an_inline_runtime_mask() -> None:
    """`states.capabilities` is a role; only an inline number can serve as a mask [D 3193-3200]."""
    from_role = _block(IRoomControllerV2, states={"capabilities": _SRC})
    assert from_role.range_possible is False
    inline = _block(IRoomControllerV2, states={"capabilities": "3"})
    assert inline.range_possible is True


def test_v2_temperature_unit_method() -> None:
    block = _fixture_block(IRoomControllerV2, "A11 Dual Controller")
    assert block.temperature_unit() is TemperatureUnit.CELSIUS
    fahrenheit_info = MsInfo(temp_unit=TemperatureUnit.FAHRENHEIT)
    assert _block(IRoomControllerV2).temperature_unit(fahrenheit_info) is TemperatureUnit.FAHRENHEIT


def test_v2_override_and_stop_override_spellings() -> None:
    block = _block(IRoomControllerV2)
    assert block.override_command(3) == "override/3"
    assert block.override_command(57648, 12345, 21.0) == "override/57648/12345/21"
    assert block.override_command(57648, None, 21.0) == f"override/57648/{OVERRIDE_UNTIL_OPEN}/21"
    assert block.command_stop_override() == "stopOverride"
    _refusal(lambda: block.override_command(_wrong(None)))


def test_v2_command_spellings() -> None:
    """Every word the v17 command list names, with the temperature in shortest form [D §IRCv2 3226-3310]."""
    block = _block(IRoomControllerV2)
    assert block.command_manual_temperature(22.0) == "setManualTemperature/22"
    assert block.command_comfort_temperature(21.5) == "setComfortTemperature/21.5"
    assert block.command_comfort_temperature_cool(24) == "setComfortTemperatureCool/24"
    assert block.command_absent_min_temperature(2) == "setAbsentMinTemperature/2"
    assert block.command_absent_max_temperature(3.5) == "setAbsentMaxTemperature/3.5"
    assert block.command_comfort_mode_temp(20.5) == "setComfortModeTemp/20.5"
    assert block.command_eco_plus_min_temperature(16) == "setecoplusmintemperature/16"
    assert block.command_eco_plus_max_temperature(27.5) == "setecoplusmaxtemperature/27.5"
    assert block.command_heating_boundary(21) == "setHeatingBoundary/21"
    assert block.command_cooling_boundary(25.5) == "setCoolingBoundary/25.5"
    assert block.command_shading_temperature_heat(23) == "setshadingtemperatureheat/23"
    assert block.command_shading_temperature_cool(26) == "setshadingtemperaturecool/26"
    assert block.command_activate_presence_schedule() == "activatePresenceSchedule"
    assert block.command_set_fan(2) == "setFan/2"
    assert block.command_set_air_dir("3") == "setAirDir/3"
    assert block.command_step_temperature(0.5) == "increasetemperature/0.5"
    assert block.command_step_temperature(-1) == "decreasetemperature/1"
    assert block.command_schedule_preset(is_overridden=True, operating_mode=None) == ("stopOverride",)
    assert block.command_schedule_preset(is_overridden=False, operating_mode=OperatingMode.AUTO_HEAT) == (
        "setOperatingMode/0",
    )


def test_v2_operating_mode_is_validated_against_the_state_table() -> None:
    """-1 … 5 only: a wrong command still answers `Code 200`, so nothing unlisted goes out [O + S]."""
    block = _block(IRoomControllerV2)
    for mode in OperatingMode:
        assert block.command_set_operating_mode(mode) == f"setOperatingMode/{int(mode)}"
    assert block.command_set_operating_mode(-1) == "setOperatingMode/-1"
    for bad in (6, -2, "auto", None, True):
        _refusal(lambda value=bad: block.command_set_operating_mode(value))


def test_v2_id_arguments_refuse_rather_than_guess() -> None:
    block = _block(IRoomControllerV2)
    for bad in (None, True, "auto", ""):
        _refusal(lambda value=bad: block.command_set_fan(value))
        _refusal(lambda value=bad: block.command_set_air_dir(value))


def test_v2_temperature_arguments_never_emit_float_noise() -> None:
    """0 is sent as 0 (N7) and a float artefact is rounded off the wire [S README §Numbers]."""
    block = _block(IRoomControllerV2)
    assert block.command_comfort_temperature(0) == "setComfortTemperature/0"
    assert block.command_comfort_temperature(0.1 + 0.2) == "setComfortTemperature/0.3"
    assert block.command_manual_temperature(-18) == "setManualTemperature/-18"
    for bad in ("warm", None, True):
        _refusal(lambda value=bad: block.command_comfort_temperature(value))
        _refusal(lambda value=bad: block.command_comfort_mode_temp(value))


def test_v2_decodes_the_documented_states() -> None:
    block = _block(IRoomControllerV2)
    assert block.decode("activeMode", 57648) == active_state_from_raw(57648)
    timer_mode = block.decode("activeMode", 1)
    assert isinstance(timer_mode, ActiveState)
    assert timer_mode.mode is ActiveMode.COMFORT
    unreadable = block.decode("activeMode", _wrong("warm"))
    assert isinstance(unreadable, ActiveState)
    assert unreadable.is_known is False
    assert block.decode("operatingMode", 1) is OperatingMode.AUTO_HEAT
    assert block.decode("operatingMode", 7) is None
    assert block.decode("currentMode", -1) is OperatingMode.OFF
    assert block.decode("overrideReason", 0) == "none"
    assert block.decode("overrideReason", 99) == "unknown"
    assert block.decode("capabilities", 3) == CapabilityBits(3)
    assert block.decode("capabilities", -1) is None
    nothing_opens = block.decode("openWindow", "true")
    assert nothing_opens is None, "`true` is no word a digital state knows [S inputs.md §Digital]"
    assert block.decode("openWindow", "on") is True
    assert block.decode("openWindow", " Off ") is False
    assert block.decode("openWindow", 0) is False
    assert block.decode("openWindow", -1) is False, "a negative number is off, never on [S inputs.md §Digital]"
    assert block.decode("temperatureBoundaryInfo", "2") == 2
    assert block.decode("someFutureState", 1) is None, "a newer key decodes as no information"


def test_v2_prepare_state_reports_its_three_documented_codes() -> None:
    """-1 cooling down, 0 no action, 1 heating up; anything else is no reading [D §IRCv2 3127-3131]."""
    block = _block(IRoomControllerV2)
    assert block.decode("prepareState", -1) == -1
    assert block.decode("prepareState", 0) == 0
    assert block.decode("prepareState", 1) == 1
    for bad in (2, -2, "warm", None):
        assert block.decode("prepareState", bad) is None


def test_v2_zero_is_a_reading_on_every_temperature_state() -> None:
    """0 °C, 0 ppm and 0 % are readings; only an unparsable value is none [S README §Value reading 1]."""
    block = _block(IRoomControllerV2)
    for key in (
        "tempActual",
        "tempTarget",
        "comfortTemperature",
        "comfortTemperatureCool",
        "absentMinOffset",
        "absentMaxOffset",
        "frostProtectTemperature",
        "heatProtectTemperature",
        "comfortTemperatureOffset",
        "excessEnergyTempOffset",
        "actualOutdoorTemp",
        "averageOutdoorTemp",
        "shadingCoolTemp",
        "shadingHeatTemp",
        "co2",
        "co2Target",
        "humidityActual",
    ):
        assert block.decode(key, 0) == 0.0, key
        assert block.decode(key, "21.5") == 21.5, key
        assert block.decode(key, "warm") is None, key
        assert block.decode(key, raw=True) is None, key
    assert block.decode("shadingOut", 1) is True
    assert block.decode("fan", "3") == 3
    assert block.decode("ventMode", None) is None


def test_v2_comfort_tolerance_validates_rather_than_coerces() -> None:
    """The *state* read reports no information outside 0.5 … 3.0 while the command clamps [D 3252-3258]."""
    block = _block(IRoomControllerV2)
    assert block.decode("comfortTolerance", 1.5) == 1.5
    for bad in (0, -0.1, 3.5, "warm"):
        assert block.decode("comfortTolerance", bad) is None


def test_v2_override_entries_decode_tolerantly() -> None:
    block = _block(IRoomControllerV2)
    assert block.decode("overrideEntries", "[]") == ()
    assert block.decode("overrideEntries", "not-json") == ()
    payload = block.decode(
        "overrideEntries",
        '[{"start": 5, "end": 0, "reason": 2, "level": 3, "severity": 1, "source": "Window", "isTimer": false}, 7]',
    )
    assert isinstance(payload, tuple)
    (entry,) = _wrong(payload)
    assert entry.start == 5
    assert entry.end == 0, "end 0 means still active [D §IRCv2 3079-3126]"
    assert entry.reason == "window-eco"
    assert entry.reason_code == 2
    assert entry.level == 3
    assert entry.severity == 1
    assert entry.source == "Window"
    assert entry.is_timer is False


# --- IRoomController (v1) --------------------------------------------------


def test_irc_v1_views_read_roles_and_temperature_table() -> None:
    name = "A11 Legacy Controller"
    block = _fixture_block(IRoomController, name)
    states = block.typed_states
    for role, key in (
        (states.mode, "mode"),
        (states.service_mode, "serviceMode"),
        (states.curr_heat_temp_ix, "currHeatTempIx"),
        (states.curr_cool_temp_ix, "currCoolTempIx"),
        (states.temp_actual, "tempActual"),
        (states.temp_target, "tempTarget"),
        (states.error, "error"),
        (states.override, "override"),
        (states.override_total, "overrideTotal"),
        (states.open_window, "openWindow"),
        (states.manual_mode, "manualMode"),
        (states.stop, "stop"),
    ):
        assert role == _role(name, key), key
    details = block.typed_details
    assert details.restricted_to_mode == 0
    assert details.temperature_ids == (0, 1, 2, 3)
    assert details.heat_period_start == 31622400
    assert details.heat_period_end == 15811200
    assert details.cool_period_start == 15811200
    assert details.cool_period_end == 23673600


def test_irc_v1_temperature_uuids_come_from_the_raw_state_map() -> None:
    """`temperatures` is a list state: its uuids are read raw, not as a role [D §IRC v1 3360-3420]."""
    block = _fixture_block(IRoomController, "A11 Legacy Controller")
    listed = cast("dict[str, Any]", block.raw["states"])["temperatures"]
    assert block.temperature_uuids() == tuple(listed)
    assert _block(IRoomController).temperature_uuids() == ()
    single = _block(IRoomController, states={"temperatures": _SRC})
    assert single.temperature_uuids() == (_SRC,)
    inline = _block(IRoomController, raw={"states": f'{{"temperatures": "{_SRC}"}}'})
    assert inline.temperature_uuids() == (_SRC,)
    assert _block(IRoomController, raw={"states": "not-json"}).temperature_uuids() == ()
    assert _block(IRoomController, raw={}).temperature_uuids() == ()
    assert _block(IRoomController, states={"temperatures": 5}).temperature_uuids() == ()


def test_irc_v1_service_mode_off_wins_over_the_mode() -> None:
    """Service mode 1 is "heating and cooling off" and beats any mode value [D §IRC v1 3423-3425]."""
    block = _block(IRoomController)
    assert block.climate_mode(3, 1) is ClimateMode.OFF
    assert block.climate_mode(6, 1) is ClimateMode.OFF
    assert block.climate_mode(0, 0) is ClimateMode.AUTO
    assert block.climate_mode(1, 0) is ClimateMode.AUTO, "automatic, currently heating, is still automatic"
    assert block.climate_mode(2, 0) is ClimateMode.AUTO
    assert block.climate_mode(3, 3) is ClimateMode.HEAT
    assert block.climate_mode(4, 4) is ClimateMode.COOL
    assert block.climate_mode(5, 0) is ClimateMode.HEAT
    assert block.climate_mode(6, 0) is ClimateMode.COOL
    assert block.climate_mode(9, 0) is ClimateMode.OFF, "an unknown code reads as off, never a guess [S]"
    assert block.climate_mode(None, None) is ClimateMode.OFF
    assert block.climate_mode(mode=True, service_mode=0) is ClimateMode.OFF


def test_irc_v1_offered_modes_are_restricted() -> None:
    """Codes 1 and 2 are not selectable and the restriction drops the other side [D §IRC v1 3423-3425]."""
    assert _block(IRoomController).climate_modes() == (ClimateMode.AUTO, ClimateMode.HEAT, ClimateMode.COOL)
    cooling = _block(IRoomController, details={"restrictedToMode": IRoomController.RESTRICTED_COOLING_ONLY})
    assert cooling.climate_modes() == (ClimateMode.AUTO, ClimateMode.COOL)
    heating = _block(IRoomController, details={"restrictedToMode": IRoomController.RESTRICTED_HEATING_ONLY})
    assert heating.climate_modes() == (ClimateMode.AUTO, ClimateMode.HEAT)


def test_irc_v1_mode_commands() -> None:
    block = _block(IRoomController)
    for mode in (0, 3, 4, 5, 6):
        assert block.command_mode(mode) == f"mode/{mode}"
    for bad in (1, 2, -1, 7, "auto", None, True):
        _refusal(lambda value=bad: block.command_mode(value))
    assert block.command_for_mode(ClimateMode.AUTO) == "mode/0"
    assert block.command_for_mode(ClimateMode.HEAT) == "mode/3"
    assert block.command_for_mode(ClimateMode.COOL) == "mode/4"
    for unsupported in (ClimateMode.OFF, ClimateMode.DRY, ClimateMode.FAN_ONLY, ClimateMode.HEAT_COOL):
        _refusal(lambda value=unsupported: block.command_for_mode(value), "no_such_command")
    cooling_only = _block(IRoomController, details={"restrictedToMode": IRoomController.RESTRICTED_COOLING_ONLY})
    _refusal(lambda: cooling_only.command_for_mode(ClimateMode.HEAT))
    heating_only = _block(IRoomController, details={"restrictedToMode": IRoomController.RESTRICTED_HEATING_ONLY})
    _refusal(lambda: heating_only.command_for_mode(ClimateMode.COOL))


def test_irc_v1_service_and_timer_commands() -> None:
    """The slash forms are [I — **LC-A.11-4**]: the document names the words, not the syntax."""
    block = _block(IRoomController)
    for service in (0, 1, 2, 3, 4):
        assert block.command_service(service) == f"service/{service}"
    for bad in (-1, 5, "warm", None):
        _refusal(lambda value=bad: block.command_service(value))
    assert block.command_start_timer(3, 300) == "starttimer/3/300"
    assert block.command_start_timer(0, -5) == "starttimer/0/0", "a time span clamps to 0 [README §Arguments]"
    assert block.command_stop_timer() == "stoptimer"
    assert block.command_set_temperature(2, 21.5) == "settemp/2/21.5"
    assert block.command_set_temperature(0, 0) == "settemp/0/0", "an explicit 0 is sent as 0 (N7)"


def test_irc_v1_timer_id_must_exist_in_the_blocks_own_table() -> None:
    """An id the block's table has no row for is refused as an enumeration [README §Arguments]."""
    block = _fixture_block(IRoomController, "A11 Legacy Controller")
    assert block.command_start_timer(2, 60) == "starttimer/2/60"
    assert block.command_set_temperature(3, 20) == "settemp/3/20"
    _refusal(lambda: block.command_start_timer(4, 60))
    _refusal(lambda: block.command_start_timer(-1, 60))
    _refusal(lambda: block.command_start_timer(_wrong("warm"), 60))
    open_table = _block(IRoomController)
    assert open_table.command_start_timer(7, 60) == "starttimer/7/60"
    _refusal(lambda: open_table.command_start_timer(8, 60))


def test_irc_v1_temperature_index_follows_the_mode() -> None:
    """The cooling modes 2, 4 and 6 read the cooling index; every other mode the heating one [D 3340-3359]."""
    block = _block(IRoomController)
    heat, cool = "heat-index", "cool-index"
    for mode in (0, 1, 3, 5, 7, None, "warm"):
        assert block.temperature_id_for(mode, heat, cool) is None, "the indices are uuids, not ids [S]"
    assert block.temperature_id_for(2, 1, 2) == 2
    assert block.temperature_id_for(4, 1, 2) == 2
    assert block.temperature_id_for(6, 1, 2) == 2
    assert block.temperature_id_for(0, 1, 2) == 1
    assert block.temperature_id_for(3, 1, 2) == 1


def test_irc_v1_decode() -> None:
    block = _block(IRoomController)
    assert _read(block, "mode", "2") == 2
    assert _read(block, "mode", raw=True) is None
    assert _read(block, "serviceMode", 3) == 3
    assert _read(block, "currHeatTempIx", "1") == 1
    assert _read(block, "currCoolTempIx", None) is None
    assert _read(block, "manualMode", 4) == 4
    assert _read(block, "tempActual", 0) == 0.0
    assert _read(block, "tempTarget", "21.5") == 21.5
    assert _read(block, "override", 0) == 0, "0 means no override timer, and it is a fact [D §IRC v1]"
    assert _read(block, "overrideTotal", 30) == 30
    assert _read(block, "openWindow", 1) is True
    assert _read(block, "stop", "true") is None, "a text boolean is not a digital value [S inputs.md §Digital]"
    assert _read(block, "stop", "on") is True
    assert _read(block, "error", "2") == 2
    assert _read(block, "temperatures", 1) is None, "a list state has no single-value decoder"


# --- ClimateController -----------------------------------------------------


def test_climate_controller_details_and_commands() -> None:
    block = _fixture_block(ClimateController, "A11 Climate Controller")
    details = block.typed_details
    assert details.capabilities == 7
    assert details.connected_parameters == 2
    assert details.connected_inputs == 1
    assert block.typed_states.auto_mode == _role("A11 Climate Controller", "autoMode")
    assert block.typed_states.service_mode == _role("A11 Climate Controller", "serviceMode")
    assert block.typed_states.ventilation == _role("A11 Climate Controller", "ventilation")
    assert block.command_auto_mode(-1) == "autoMode/-1"
    assert block.command_auto_mode(2) == "autoMode/2"
    assert block.command_service_mode(2) == "setServiceMode/2"
    assert block.command_ventilation(active=True) == "ventilation/1"
    assert block.command_ventilation(active=False) == "ventilation/0"
    assert block.command_heating_boundary(21.5) == "setHeatingBoundary/21.5"
    assert block.command_cooling_boundary(25) == "setCoolingBoundary/25"
    assert block.command_reset_maintenance() == "resetMaintenance"


def test_climate_controller_auto_mode_uses_its_own_table() -> None:
    """`autoMode` counts from -1 and never shares the US `setMode` table [D §ClimateController 1836-1842]."""
    block = _block(ClimateController)
    for mode in (-1, 0, 1, 2):
        assert block.command_auto_mode(mode) == f"autoMode/{mode}"
    for bad in (3, -2, "warm", None, True):
        _refusal(lambda value=bad: block.command_auto_mode(value))
    for bad in (-1, 5, None):
        _refusal(lambda value=bad: block.command_service_mode(value))
    _refusal(lambda: block.command_auto_mode(True))  # noqa: FBT003 - a bool is not a mode id


# --- ClimateControllerUS ---------------------------------------------------


def test_climate_controller_us_details_and_commands() -> None:
    block = _fixture_block(ClimateControllerUS, "A11 HVAC Controller")
    details = block.typed_details
    assert details.capabilities == 3
    assert details.type == 1
    assert details.ctype == 2
    assert details.connected_outputs == 4
    assert details.connected_inputs == 1
    assert details.connected_parameters == 0
    assert block.typed_states.mode == _role("A11 HVAC Controller", "mode")
    assert block.typed_states.mode_timer_until == _role("A11 HVAC Controller", "modeTimerUntil")
    assert block.typed_states.service_mode == _role("A11 HVAC Controller", "serviceMode")
    assert block.command_mode(0) == "setMode/0"
    assert block.command_mode(3) == "setMode/3"
    assert block.command_mode_timer(1, 0, 0) == "startmodetimer/1/0/0"
    assert block.command_mode_timer(2, -1, 0) == "startmodetimer/2/-1/0"
    assert block.command_ventilation(active=True) == "ventilation/1"
    assert block.command_start_ventilation_timer(0) == "startVentilationTimer/0"
    assert block.command_start_emergency_timer(-1) == "startEmergencyTimer/-1"
    assert block.command_use_emergency(active=True) == "useEmergency/1"
    assert block.command_use_emergency(active=False) == "useEmergency/0"
    assert block.command_minimum_temp_cooling(24.5) == "setMinimumTempCooling/24.5"
    assert block.command_maximum_temp_heating(18) == "setMaximumTempHeating/18"
    assert block.command_service_mode(4) == "setServiceMode/4"


def test_climate_controller_us_mode_tables_stay_apart() -> None:
    """`setMode` counts from 0: -1 (the European Off) is refused here [D §ClimateControllerUS 2018-2025]."""
    us = _block(ClimateControllerUS)
    european = _block(ClimateController)
    _refusal(lambda: us.command_mode(-1))
    assert european.command_auto_mode(-1) == "autoMode/-1"
    for bad in (4, "warm", None, True):
        _refusal(lambda value=bad: us.command_mode(value))
    _refusal(lambda: us.command_mode_timer(0, _wrong("warm"), 0))
    _refusal(lambda: us.command_mode_timer(0, 0, 4))
    _refusal(lambda: us.command_start_ventilation_timer(_wrong(None)))
    _refusal(lambda: us.command_start_emergency_timer(_wrong(None)))
    for bad in (-1, 5, None):
        _refusal(lambda value=bad: us.command_service_mode(value))


# --- AcControl -------------------------------------------------------------


def test_ac_views_read_the_documented_state_and_detail_shapes() -> None:
    name = "A11 AC Unit"
    block = _fixture_block(AcControl, name)
    states = block.typed_states
    for role, key in (
        (states.status, "status"),
        (states.mode, "mode"),
        (states.fan, "fan"),
        (states.default_fan, "defaultFan"),
        (states.vent_mode, "ventMode"),
        (states.pause_until, "pauseUntil"),
        (states.pause_reason, "pauseReason"),
        (states.pause_time, "pauseTime"),
        (states.temperature, "temperature"),
        (states.target_temperature, "targetTemperature"),
        (states.silent_mode, "silentMode"),
        (states.override, "override"),
        (states.settings, "settings"),
        (states.min_temp, "minTemp"),
        (states.max_temp, "maxTemp"),
    ):
        assert role == _role(name, key), key
    details = block.typed_details
    assert details.type == "SyntheticSplit"
    assert details.modes == (
        NamedMode(id=1, name="Auto"),
        NamedMode(id=2, name="Heat"),
        NamedMode(id=3, name="Cool"),
        NamedMode(id=4, name="Dry"),
        NamedMode(id=5, name="Fan"),
    )
    assert details.airflow == (NamedMode(id=1, name="Auto"), NamedMode(id=2, name="Swing"))
    assert details.fanspeed == (
        NamedMode(id=1, name="Auto"),
        NamedMode(id=2, name="Quiet"),
        NamedMode(id=3, name="Turbo"),
    )
    assert details.connected_inputs == _detail(name, "connectedInputs")
    assert details.connected_parameters == _detail(name, "connectedParameters")
    assert details.external_controlled is True
    assert details.uuid_external == _detail(name, "UuidExternal")
    assert details.uuid_climate == _detail(name, "UuidClimate")
    assert set(block.inline_mode_lists) == {"operatingmodes", "fanspeeds", "airflows"}
    assert parse_named_modes(block.inline_mode_lists["operatingmodes"]) == (
        NamedMode(id=1, name="Auto"),
        NamedMode(id=2, name="Heat"),
    )
    assert block.inline_mode_lists["airflows"] == _role(name, "airflows")


def test_ac_views_on_a_bare_block_and_inline_lists() -> None:
    bare = _fixture_block(AcControl, "A11 Minimal AC Unit")
    assert isinstance(bare.typed_states, AcControlStates)
    assert _block(AcControl).typed_states == AcControlStates()
    assert bare.typed_states.status == _role("A11 Minimal AC Unit", "status")
    assert bare.typed_states.mode == _role("A11 Minimal AC Unit", "mode")
    assert bare.typed_states.override is None
    assert bare.typed_states.min_temp is None
    assert bare.typed_details.type is None
    assert bare.typed_details.modes == ()
    assert bare.typed_details.external_controlled is False
    assert bare.typed_details.uuid_external is None
    assert bare.inline_mode_lists == {}
    inline = _block(
        AcControl,
        states={
            "operatingmodes": '[{"id":1,"name":"Auto"}]',
            "fanspeeds": '{"id":0,"name":"Quiet"}',
            "airflows": _SRC,
        },
    )
    assert set(inline.inline_mode_lists) == {"operatingmodes", "fanspeeds"}
    assert parse_named_modes(inline.inline_mode_lists["operatingmodes"]) == (NamedMode(id=1, name="Auto"),)


def test_ac_power_and_mode_vocabularies() -> None:
    """The five mode numbers are a documented range and never named by Loxone [I — LC-A.11-2]."""
    assert [int(member) for member in AcControlMode] == [1, 2, 3, 4, 5]
    assert ac_action(0, 2) is ClimateAction.OFF, "off wins over any mode number [S]"
    assert ac_action(status=False, mode=5) is ClimateAction.OFF
    assert ac_action(None, 2) is ClimateAction.OFF
    assert ac_action(1, 1) is ClimateAction.IDLE
    assert ac_action(1, 2) is ClimateAction.HEATING
    assert ac_action(1, 3) is ClimateAction.COOLING
    assert ac_action(1, 4) is ClimateAction.DRYING
    assert ac_action(1, 5) is ClimateAction.FAN
    assert ac_action(1, 9) is ClimateAction.IDLE, "an unknown mode on an on unit reads idle [S]"
    assert ac_action(1, None) is ClimateAction.IDLE
    assert ac_climate_mode(1, 1) is ClimateMode.AUTO
    assert ac_climate_mode(1, 5) is ClimateMode.FAN_ONLY
    assert ac_climate_mode(1, 9) is ClimateMode.OFF
    assert ac_climate_mode(0, 3) is ClimateMode.OFF


def test_ac_command_spellings() -> None:
    block = _block(AcControl)
    assert block.command_toggle() == "toggle"
    assert block.command_on() == "on"
    assert block.command_off() == "off"
    assert block.command_set_target(21.5) == "setTarget/21.5"
    assert block.command_set_target(0) == "setTarget/0", "an explicit 0 is sent as 0 (N7)"
    assert block.command_set_mode(1) == "setMode/1"
    assert block.command_set_mode(5) == "setMode/5"
    assert block.command_set_fan(2) == "setFan/2"
    assert block.command_set_air_dir("1") == "setAirDir/1"
    assert block.command_start_pause(60) == "startpause/60"
    assert block.command_start_pause(-5) == "startpause/0", "a time span clamps [README §Arguments]"
    assert block.command_cancel_pause() == "cancelpause"
    assert block.command_stop_override() == "setoverride/0"


def test_ac_setoverride_slots() -> None:
    """0 in a non-duration slot keeps the current setting; a duration ≤ 0 is the stop form [D 6686-6720]."""
    block = _block(AcControl)
    assert block.command_set_override(300) == "setoverride/300/0/0/0/0"
    assert block.command_set_override(300, mode=2, fan=1, airflow=1, target=21.5) == "setoverride/300/2/1/1/21.5"
    assert block.command_set_override(0, mode=2) == "setoverride/0"
    assert block.command_set_override(-10) == "setoverride/0"
    _refusal(lambda: block.command_set_mode(0))
    _refusal(lambda: block.command_set_mode(6))
    _refusal(lambda: block.command_set_mode(_wrong("cool")))
    _refusal(lambda: block.command_set_override(300, mode=-1))
    _refusal(lambda: block.command_set_override(300, fan=_wrong("fast")))


@pytest.mark.parametrize("not_a_span", [float("nan"), float("inf"), float("-inf"), True])
def test_time_arguments_are_never_silently_retyped(not_a_span: float) -> None:
    """An `until` stamp or AC duration that is not a number refuses.

    Finding L-M13: `override/3/nan` dropped the slot, `starttimer/2/nan`
    became 0 and `setoverride/nan/...` became the stop form.
    """
    ac = _block(AcControl)
    irc = _block(IRoomController)
    _refusal(lambda: override_command(3, _wrong(not_a_span)))
    _refusal(lambda: ac.command_start_pause(_wrong(not_a_span)))
    _refusal(lambda: ac.command_set_override(_wrong(not_a_span)))
    _refusal(lambda: irc.command_start_timer(2, _wrong(not_a_span)))


def test_every_duration_is_whole_seconds() -> None:
    """A duration argument is seconds, and no firmware fraction is documented.

    Finding P.11b-2: the builders used to keep a fraction (`startpause/30.5`,
    `setTimer/90.5/…`), and a tiny positive (`1e-13`) collapsed onto the *stop*
    form on the wire. Each of these refusals is the typed argument error, not a
    rounded or truncated command.
    """
    ac = _block(AcControl)
    irc = _block(IRoomController)
    for fraction in (30.5, 90.25, 1e-13):
        _refusal(lambda value=fraction: ac.command_start_pause(_wrong(value)))
        _refusal(lambda value=fraction: ac.command_set_override(_wrong(value)))
        _refusal(lambda value=fraction: irc.command_start_timer(2, _wrong(value)))
        _refusal(lambda value=fraction: ventilation_timer_command(_wrong(value), 50, 2, 0))
    assert ac.command_start_pause(30) == "startpause/30"
    assert ac.command_set_override(90) == "setoverride/90/0/0/0/0"
    assert irc.command_start_timer(2, 60) == "starttimer/2/60"
    assert ac.command_start_pause(_wrong(30.0)) == "startpause/30", "a float with no fraction is 30"
    assert ac.command_start_pause(-5) == "startpause/0", "the documented floor still clamps"


def test_a_duration_keeps_every_digit_of_a_large_integer() -> None:
    """A whole number of seconds is not detoured through ``float``.

    Finding P.11b-2: ``10**400`` used to raise a bare ``OverflowError`` out of
    the shared formatter, and ``2**53 + 1`` would have lost its low bit to a
    float read. A duration longer than a float can count exactly is still the
    seconds the caller asked for.
    """
    ac = _block(AcControl)
    exact = 2**53 + 1
    assert ac.command_start_pause(exact) == f"startpause/{exact}"
    assert ac.command_start_pause(10**400) == f"startpause/{10**400}"


@pytest.mark.parametrize("exact", [2**53 + 1, 10**400], ids=["2**53+1", "10**400"])
def test_the_override_duration_keeps_every_digit_like_the_pause(exact: int) -> None:
    """`setoverride` spells a validated whole duration exactly as `startpause` does.

    Review P.11b item 2: the whole-number check kept every digit, then the
    override slot went back through the float formatter, so ``2**53 + 1`` was
    sent as ``9007199254740992`` and ``10**400`` refused with
    ``LoxoneArgumentError`` although it is a valid whole duration the pause
    builder accepts.
    """
    ac = _block(AcControl)
    assert ac.command_set_override(exact) == f"setoverride/{exact}/0/0/0/0"
    assert ac.command_start_pause(exact) == f"startpause/{exact}"


def test_ac_decode() -> None:
    block = _block(AcControl)
    assert _read(block, "status", 1) is True
    assert _read(block, "status", 0) is False
    assert _read(block, "mode", "3") == 3
    assert _read(block, "fan", 2) == 2
    assert _read(block, "defaultFan", 1) == 1
    assert _read(block, "ventMode", 4) == 4
    assert _read(block, "pauseUntil", 0) == 0, "0 = no pause, a fact [D §ACControl 6675-6677]"
    assert _read(block, "pauseUntil", -1) == -1, "-1 = constant pause"
    assert _read(block, "pauseUntil", 1_700_000_000) == 1_700_000_000
    assert _read(block, "pauseUntil", None) is None
    assert _read(block, "pauseReason", 3) == 3
    assert _read(block, "pauseTime", 60) == 60
    assert _read(block, "temperature", 0) == 0.0
    assert _read(block, "targetTemperature", "21.5") == 21.5
    assert _read(block, "silentMode", "true") is None, "only `on`/`off` are digital words [S inputs.md §Digital]"
    assert _read(block, "silentMode", "on") is True
    assert _read(block, "silentMode", -1) is False
    assert _read(block, "minTemp", 16) == 16.0
    assert _read(block, "maxTemp", "warm") is None
    assert _read(block, "settings", '{"a":1}') == {"a": 1}
    assert _read(block, "settings", 0) is None
    assert _read(block, "Override", 0) is None, "Override 0 means no override by documentation [D 6675-6677]"
    assert _read(block, "override", "false") is None
    assert _read(block, "Override", '{"mode":2}') == {"mode": 2}
    assert _read(block, "override", '{"mode":2}') == {"mode": 2}, "both spellings of the state name resolve"
    assert _read(block, "someFutureState", 1) is None


def test_v2_plan_method_delegates_to_the_module_plan() -> None:
    """The control's builder is the module rule with the block's own state [S climate.md §plan]."""
    block = _block(IRoomControllerV2)
    state = ClimateTargetState(operating_mode=OperatingMode.MANUAL_HEAT, range_possible=True)
    assert block.command_set_temperature_plan(state, 21.5) == set_temperature_plan(state, 21.5)
    assert block.command_set_temperature_plan(state, 21.5) == ("setManualTemperature/21.5",)


def test_operating_mode_presents_a_neutral_mode() -> None:
    """Each operating mode has exactly one neutral presentation [D §IRCv2 3064-3078]."""
    assert OperatingMode.OFF.climate_mode is ClimateMode.OFF
    assert OperatingMode.AUTO_HEAT_COOL.climate_mode is ClimateMode.AUTO
    assert OperatingMode.AUTO_HEAT.climate_mode is ClimateMode.AUTO
    assert OperatingMode.AUTO_COOL.climate_mode is ClimateMode.AUTO
    assert OperatingMode.MANUAL_HEAT_COOL.climate_mode is ClimateMode.HEAT_COOL
    assert OperatingMode.MANUAL_HEAT.climate_mode is ClimateMode.HEAT
    assert OperatingMode.MANUAL_COOL.climate_mode is ClimateMode.COOL


def test_active_mode_from_code_refuses_no_number_and_no_label() -> None:
    """A code with no table row yields no mode; 0 is Economy, not absence [D §IRCv2 3055-3063]."""
    assert ActiveMode.from_code(0) is ActiveMode.ECONOMY
    assert ActiveMode.from_code(4) is ActiveMode.OFF
    assert ActiveMode.from_code(5) is None
    assert ActiveMode.from_code(-1) is None
    assert ActiveMode.from_code("1") is ActiveMode.COMFORT
    assert ActiveMode.from_code(1.5) is None
    assert ActiveMode.from_code(_wrong("warm")) is None
    assert ActiveMode.from_code(_wrong(None)) is None
    assert ActiveMode.from_code(_wrong(_BOOL_IS_NOT_A_CODE)) is None


def test_linked_lists_accept_a_single_string() -> None:
    """A list detail that arrives as one string is still one entry [O shape]."""
    block = _block(IRoomControllerV2, details={"linkedAcControls": _AC, "linkedFancoils": "not-json"})
    assert block.typed_details.linked_ac_controls == (_AC,)
    assert block.typed_details.linked_fancoils == ()


def test_comfort_tolerance_command_refuses_only_a_non_number() -> None:
    """The scale clamps; a value that is not a number has no domain to clamp into [D 3252-3258]."""
    block = _block(IRoomControllerV2)
    _refusal(lambda: block.command_comfort_tolerance(_wrong("wide")))
    _refusal(lambda: block.command_comfort_tolerance(_wrong(None)))


def test_ac_climate_mode_off_and_unreadable() -> None:
    """Off and an unreadable mode both present as off, never as an invented mode [S]."""
    assert ac_climate_mode(status=0, mode=None) is ClimateMode.OFF
    assert ac_climate_mode(status=1, mode=None) is ClimateMode.OFF
    assert ac_climate_mode(status=1, mode="cool") is ClimateMode.OFF


# --- the registry this lane owns -------------------------------------------


def test_named_mode_lookups_match_project_text_exactly() -> None:
    """Ids and names of a block's own list are project data, matched exactly [S structure SR-4.3]."""
    modes = parse_named_modes('[{"id": 1, "name": "Auto"}, {"id": "quiet", "name": "Quiet"}]')
    assert named_mode_name(modes, 1) == "Auto"
    assert named_mode_name(modes, "1") == "Auto"
    assert named_mode_name(modes, "quiet") == "Quiet"
    assert named_mode_name(modes, 9) is None
    assert named_mode_id(modes, "Auto") == 1
    assert named_mode_id(modes, "Quiet") == "quiet"
    assert named_mode_id(modes, "quiet") is None, "project names are case-sensitive [S]"
    assert parse_named_modes([{"name": "No id"}, {"id": 3}]) == ()


def test_custom_temperature_is_the_only_carrier_of_the_permission_bits() -> None:
    """`unpack_custom_temperature` returns the record with the raw value kept [D 2383-2421]."""
    record = unpack_custom_temperature(57648)
    assert isinstance(record, CustomTemperature)
    assert record.raw == 57648
    assert record.mode == 48
    assert record.is_custom is True
    assert record.temperature == 22.5
    assert record.heating_allowed is True
    assert record.cooling_allowed is False


def test_irc_v1_mode_table_and_class_constants() -> None:
    """The v1 tables are capability data pinned here [D §IRC v1 3340-3420]."""
    pinned = {
        "SERVICE_OFF": IRoomController.SERVICE_OFF,
        "SERVICE_NORMAL": IRoomController.SERVICE_NORMAL,
        "RESTRICTED_COOLING_ONLY": IRoomController.RESTRICTED_COOLING_ONLY,
        "RESTRICTED_HEATING_ONLY": IRoomController.RESTRICTED_HEATING_ONLY,
        "COOLING_MODES": IRoomController.COOLING_MODES,
    }
    assert pinned == {
        "SERVICE_OFF": 1,
        "SERVICE_NORMAL": 0,
        "RESTRICTED_COOLING_ONLY": 1,
        "RESTRICTED_HEATING_ONLY": 2,
        "COOLING_MODES": frozenset({2, 4, 6}),
    }
    assert IRoomController.MODE_TO_CLIMATE[LegacyRoomMode.AUTOMATIC] is ClimateMode.AUTO
    assert IRoomController.MODE_TO_CLIMATE[LegacyRoomMode.AUTOMATIC_HEATING] is ClimateMode.AUTO
    assert IRoomController.MODE_TO_CLIMATE[LegacyRoomMode.AUTOMATIC_COOLING] is ClimateMode.AUTO
    assert IRoomController.MODE_TO_CLIMATE[LegacyRoomMode.MANUAL_COOL] is ClimateMode.COOL
    block = _block(IRoomController)
    assert block.command_mode(LegacyRoomMode.AUTOMATIC_HEAT) == "mode/3"
    assert block.command_mode(LegacyRoomMode.MANUAL_COOL) == "mode/6"


def test_types_are_registered_under_their_loxone_names() -> None:
    """README §Registration: the module owns its names through ``TYPES``."""
    assert list(TYPES) == [
        IRoomControllerV2,
        IRoomController,
        ClimateController,
        ClimateControllerUS,
        AcControl,
        Ventilation,
    ]
    for cls in TYPES:
        assert CONTROL_TYPES[cls.loxone_type] is cls


# --- properties ------------------------------------------------------------


@given(st.floats(min_value=-3276.7, max_value=3276.7))
def test_packed_temperature_round_trips(value: float) -> None:
    """Pack then unpack returns the target and both permission bits [D §IRC Daytimer v2 2383-2421].

    The target field is a signed int16 in tenths, so the round trip is asserted
    inside that domain and nowhere outside it.
    """
    target = round(value, 1)
    for heating, cooling in ((True, False), (False, True), (True, True), (False, False)):
        packed = packed_custom_temperature(target, heating=heating, cooling=cooling)
        unpacked = unpack_custom_temperature(packed)
        assert unpacked.is_custom is True
        assert unpacked.temperature == pytest.approx(target)
        assert unpacked.heating_allowed is heating
        assert unpacked.cooling_allowed is cooling


@given(st.floats(allow_nan=False, allow_infinity=False, width=32))
def test_temperature_formatter_never_emits_float_noise(value: float) -> None:
    text = format_temperature(value)
    assert "e" not in text
    assert "E" not in text
    assert float(text) == pytest.approx(value, abs=1e-6)
    assert not text.endswith(".")
    assert text != "-0"


@given(st.integers(min_value=0, max_value=0xFFFF_FFFF))
def test_active_mode_decodes_only_on_the_flag(raw: int) -> None:
    """No size threshold: 0x10 means custom, the timer table 0 … 4 a mode, else unknown [D 2398]."""
    state = active_state_from_raw(raw)
    if raw & CUSTOM_TEMPERATURE_FLAG:
        assert state.custom is not None
        assert state.mode is None
    elif raw <= int(ActiveMode.OFF):
        assert state.mode is not None
        assert state.custom is None
    else:
        assert state.is_known is False
    assert (state.mode is not None) or (state.custom is not None) is state.is_known


@given(st.booleans() | st.integers() | st.floats(allow_nan=False, allow_infinity=False) | st.text() | st.none())
@settings(max_examples=80)
def test_the_digital_decoder_is_total_and_never_invents_a_state(value: object) -> None:
    """§Digital is a total contract: True, False, or *no information* — never a guess [S]."""
    decoded = _block(IRoomControllerV2).decode("openWindow", value)
    assert decoded is True or decoded is False or decoded is None
    if isinstance(value, bool):
        assert decoded is value
    elif isinstance(value, (int, float)):
        assert decoded is (value > 0)


@given(st.binary(max_size=64) | st.text(max_size=64) | st.lists(st.none() | st.integers(), max_size=4))
@settings(max_examples=40)
def test_tolerant_readers_never_raise(raw: object) -> None:
    """A state payload can never crash a consumer: these readers return, they do not raise [S]."""
    parse_override_entries(raw)
    parse_named_modes(raw)
    ventilation_modes({"modes": raw})
    ventilation_presets({"timerProfiles": raw})
    _block(Ventilation).decode("controlInfo", raw)
    _block(IRoomControllerV2).decode("overrideEntries", raw)


@given(st.binary(max_size=32) | st.text(max_size=32) | st.floats(allow_nan=False, allow_infinity=False))
@settings(max_examples=40)
def test_builders_refuse_with_the_one_error_type(value: object) -> None:
    """Outside its domain a builder raises only `LoxoneArgumentError` and sends nothing [README §Refusal]."""
    block = _block(IRoomControllerV2)

    def refusal(call: Callable[[], object]) -> BaseException | None:
        try:
            call()
        except BaseException as exc:  # noqa: BLE001 - the type of the refusal is the assertion
            return exc
        return None

    for call in (
        lambda: block.command_set_fan(_wrong(value)),
        lambda: block.command_set_air_dir(_wrong(value)),
        lambda: block.command_set_operating_mode(_wrong(value)),
        lambda: block.override_command(_wrong(value)),
        lambda: block.command_comfort_temperature(_wrong(value)),
    ):
        error = refusal(call)
        if error is not None:
            assert isinstance(error, LoxoneArgumentError), type(error)
            assert error.reason == "argument_out_of_range"


def test_every_automatic_operating_mode_presents_as_auto() -> None:
    """IRCv2 automatic codes read ``auto`` on both sides; the manual codes keep their side.

    Codes 1 ("Automatic, only heating allowed") and 2 (the cooling equivalent)
    are the schedule with one side forbidden; heating right now is the action
    [D §IRCv2 3064-3078 + S owner ruling 2026-11-11, climate.md §IRoomControllerV2].
    """
    automatic = (OperatingMode.AUTO_HEAT_COOL, OperatingMode.AUTO_HEAT, OperatingMode.AUTO_COOL)
    for mode in automatic:
        assert mode.climate_mode is ClimateMode.AUTO, mode
    assert OperatingMode.AUTO_HEAT.climate_mode is not ClimateMode.HEAT, "the heating side is still automatic"
    assert OperatingMode.AUTO_COOL.climate_mode is not ClimateMode.COOL, "the cooling side is still automatic"
    assert OperatingMode.MANUAL_HEAT.climate_mode is ClimateMode.HEAT
    assert OperatingMode.MANUAL_COOL.climate_mode is ClimateMode.COOL


def test_an_automatic_operating_mode_written_reads_back_as_auto() -> None:
    """What is written is what is read: `setOperatingMode/1` and `/2` come back as ``auto``."""
    block = _block(IRoomControllerV2)
    for code in (0, 1, 2):
        assert block.command_set_operating_mode(code) == f"setOperatingMode/{code}"
        read_back = OperatingMode.from_code(code)
        assert read_back is not None
        assert read_back.climate_mode is ClimateMode.AUTO, code
    for code, expected in (
        (3, ClimateMode.HEAT_COOL),
        (4, ClimateMode.HEAT),
        (5, ClimateMode.COOL),
        (-1, ClimateMode.OFF),
    ):
        assert block.command_set_operating_mode(code) == f"setOperatingMode/{code}"
        read_back = OperatingMode.from_code(code)
        assert read_back is not None
        assert read_back.climate_mode is expected, code


def test_every_automatic_legacy_mode_presents_as_auto() -> None:
    """IRC v1 modes 0, 1 ("currently heating") and 2 ("currently cooling") read ``auto``.

    Service mode 1 still wins over every one of them, and the offered modes are
    unchanged — 1 and 2 are never selectable [D §IRC v1 3360-3425 + S owner
    ruling 2026-11-11, climate.md §IRoomController (v1)].
    """
    block = _block(IRoomController)
    for code in (LegacyRoomMode.AUTOMATIC, LegacyRoomMode.AUTOMATIC_HEATING, LegacyRoomMode.AUTOMATIC_COOLING):
        assert block.climate_mode(code, 0) is ClimateMode.AUTO, code
        assert block.climate_mode(int(code), None) is ClimateMode.AUTO, code
        assert block.climate_mode(code, 1) is ClimateMode.OFF, code
    assert block.climate_mode(LegacyRoomMode.AUTOMATIC_HEAT, 0) is ClimateMode.HEAT
    assert block.climate_mode(LegacyRoomMode.AUTOMATIC_COOL, 0) is ClimateMode.COOL
    assert block.climate_mode(LegacyRoomMode.MANUAL_HEAT, 0) is ClimateMode.HEAT
    assert block.climate_mode(LegacyRoomMode.MANUAL_COOL, 0) is ClimateMode.COOL
    assert block.climate_modes() == (ClimateMode.AUTO, ClimateMode.HEAT, ClimateMode.COOL)
    # The only automatic code a consumer may write reads back as what was written.
    assert block.command_mode(LegacyRoomMode.AUTOMATIC) == "mode/0"
    assert block.climate_mode(0, 0) is ClimateMode.AUTO
