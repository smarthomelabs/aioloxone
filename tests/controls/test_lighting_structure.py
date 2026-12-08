"""How the lighting and input classes arrive through the structure layer.

Spec: ``docs/spec/controls/README.md`` §Registration (each family module
registers its own type names through the shared hook), with
``docs/spec/structure.md`` §4 (controls, sub-controls, the uuid index) and §9
(the typed view the model exposes).  Everything here runs on documents built
by ``tests/controls/fixtures.py`` and, for the integration rows, on the
synthetic house through :func:`fixtures.load_synthetic_house`.
"""

from __future__ import annotations

import sys
from typing import Any, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.controls import AREA_MODULES, CONTROL_TYPES, _shared, build_registry
from aioloxone.controls import inputs as inputs_family
from aioloxone.controls import lighting as lighting_family
from aioloxone.controls.inputs import Radio, Switch, TimedSwitch
from aioloxone.controls.lighting import (
    CentralLightController,
    ColorPickerV2,
    Dimmer,
    EIBDimmer,
    LightControllerSwitch,
    LightControllerV2,
    LightsceneRGB,
)
from aioloxone.errors import LoxoneArgumentError
from aioloxone.structure import parse_structure
from aioloxone.structure.model import Control
from fixtures import load_synthetic_house, make_control

#: The interpreter's integer-string limit, read once: ``10**limit`` costs a 4301-digit build.
STRING_LIMIT: Final[int] = sys.get_int_max_str_digits()

#: The shortest integer past that limit (``0`` when the interpreter sets no limit).
UNSPELLABLE_INTEGER: Final[int] = 10**STRING_LIMIT if STRING_LIMIT else 0

#: Every wire name the two modules of this lane own, and the class it resolves to.
REGISTERED: Final[dict[str, type[Control]]] = {
    "LightControllerV2": LightControllerV2,
    "Dimmer": Dimmer,
    "EIBDimmer": EIBDimmer,
    "ColorPickerV2": ColorPickerV2,
    "LightsceneRGB": LightsceneRGB,
    "CentralLightController": CentralLightController,
    "Switch": Switch,
    "TimedSwitch": TimedSwitch,
    "Radio": Radio,
}


def document(**controls: dict[str, Any]) -> dict[str, Any]:
    """A one-room structure document carrying the given control entries."""
    return {"controls": dict(controls)}


# ---------------------------------------------------------------------------
# §Registration: importing a family module is what makes its types resolvable
# ---------------------------------------------------------------------------


def test_this_lane_owns_every_name_in_the_registry_it_shares() -> None:
    """The registry maps each wire name to the class of this lane's two modules."""
    for name, klass in REGISTERED.items():
        assert CONTROL_TYPES[name] is klass
    declared = [klass.loxone_type for klass in (*lighting_family.TYPES, *inputs_family.TYPES)]
    assert len(declared) == len(set(declared))  # no name declared twice in this lane
    assert set(declared) <= set(CONTROL_TYPES)
    assert all(
        CONTROL_TYPES[name] is klass
        for name, klass in zip(declared, [*lighting_family.TYPES, *inputs_family.TYPES], strict=True)
    )


def test_the_two_family_modules_are_the_ones_the_registry_reads() -> None:
    """The area modules this lane owns are the source of its registry rows."""
    assert lighting_family in AREA_MODULES
    assert inputs_family in AREA_MODULES
    from_our_two = build_registry([lighting_family, inputs_family])
    assert from_our_two["Dimmer"] is Dimmer
    assert from_our_two["TextState"] is inputs_family.TextState
    assert len(from_our_two) == len(lighting_family.TYPES) + len(inputs_family.TYPES)


def test_the_family_modules_export_a_plain_types_tuple() -> None:
    """README §Registration: a family module registers by exporting ``TYPES``.

    Exporting the tuple is the whole mechanism — importing the module is what
    makes its types resolvable, and no lane edits another lane's file to add a
    row.  A hook of our own would be a second way to register, so there is none.
    """
    assert isinstance(lighting_family.TYPES, tuple)
    assert isinstance(inputs_family.TYPES, tuple)
    assert not hasattr(_shared, "declare_types")  # registration lives in one place


def test_the_shared_module_ships_the_primitives_and_nothing_else() -> None:
    """The shared module is the value reads, the two argument gates and the
    number format — and no more.

    A family module that grew its own number formatter or its own truthiness
    rule is how ``"0"`` ends up meaning different things in two files, so the
    surface of this module is pinned rather than left to grow.
    """
    assert _shared.__all__ == [
        "bits_of",
        "format_wire_number",
        "number_argument",
        "raw_bool",
        "raw_number",
        "whole_number",
        "whole_number_argument",
    ]


def test_build_registry_refuses_an_empty_type_name() -> None:
    """An empty type name means *do not visualise* — it must not become a row."""

    class _Nameless:
        TYPES = (LightControllerSwitch,)

    with pytest.raises(ValueError, match="empty loxone_type"):
        build_registry([_Nameless])


def test_build_registry_refuses_a_duplicate_inside_one_module() -> None:
    """One module naming a type twice would silently shadow itself."""

    class _Doubled:
        TYPES = (Dimmer, EIBDimmer, Dimmer)

    with pytest.raises(ValueError, match="registered twice"):
        build_registry([_Doubled])


def test_build_registry_refuses_a_type_two_modules_both_claim() -> None:
    """The registry, not a family module, is where a cross-module clash surfaces."""

    class _Other:
        TYPES = (Dimmer,)

    with pytest.raises(ValueError, match="registered twice"):
        build_registry([lighting_family, _Other])


def test_an_unregistered_type_keeps_the_generic_shape() -> None:
    """A name the registry does not hold stays the plain base control (structure §3.9)."""
    parsed = parse_structure(document(c1=make_control("NoSuchFamilyInThisProtocol")))
    control = parsed.controls["c1"]
    assert type(control) is Control
    assert not isinstance(control, Switch | Dimmer)


# ---------------------------------------------------------------------------
# The parser hands out the typed classes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("name", "klass"), sorted(REGISTERED.items()))
def test_the_parser_instantiates_the_registered_class(name: str, klass: type[Control]) -> None:
    """A control of that Loxone type arrives as the class this lane declares."""
    parsed = parse_structure(document(c1=make_control(name)))
    assert isinstance(parsed.controls["c1"], klass)


def test_subclass_rows_are_reached_through_their_own_names() -> None:
    """``EIBDimmer`` resolves to the Dimmer subclass, not to ``Dimmer`` itself."""
    parsed = parse_structure(document(c1=make_control("EIBDimmer"), c2=make_control("Dimmer")))
    assert type(parsed.controls["c1"]) is EIBDimmer
    assert type(parsed.controls["c2"]) is Dimmer
    assert isinstance(parsed.controls["c1"], Dimmer)


# ---------------------------------------------------------------------------
# LightControllerV2 sub-controls through the real parser (§LCV2 Subcontrols)
# ---------------------------------------------------------------------------


def lcv2_document() -> dict[str, Any]:
    """An LCV2 with two circuits, a master brightness and a master colour."""
    parent = make_control("LightControllerV2", label="lcv2")
    address = parent["uuidAction"]

    def circuit(suffix: str, loxone_type: str) -> dict[str, Any]:
        return make_control(loxone_type, label=f"lcv2-{suffix}", uuid=f"{address}/{suffix}")

    parent["details"] = {"masterValue": f"{address}/mv", "masterColor": f"{address}/mc"}
    parent["subControls"] = {
        "c1": circuit("c1", "Dimmer"),
        "c2": circuit("c2", "ColorPickerV2"),
        "c3": circuit("c3", "Switch"),
        "mv": circuit("mv", "Dimmer"),
        "mc": circuit("mc", "ColorPickerV2"),
    }
    return document(c1=parent)


def parsed_controller() -> LightControllerV2:
    """The controller of :func:`lcv2_document`, as the parser built it."""
    parsed = parse_structure(lcv2_document())
    control = parsed.controls["c1"]
    assert isinstance(control, LightControllerV2)
    return control


def test_master_references_resolve_to_typed_sub_controls() -> None:
    """``masterValue``/``masterColor`` name sub-controls, and resolve through them."""
    control = parsed_controller()
    address = control.uuid_action
    assert control.typed_details.master_value == f"{address}/mv"
    master = control.master_control
    assert isinstance(master, Dimmer)
    colour = control.master_color_control
    assert isinstance(colour, ColorPickerV2)
    assert master.uuid != colour.uuid


def test_circuits_keep_structure_order_and_exclude_the_masters() -> None:
    """Circuits are the light circuits in file order, masters aside [D §LCV2 4218-4235]."""
    control = parsed_controller()
    assert [sub.type for sub in control.circuit_controls] == ["Dimmer", "ColorPickerV2", "Switch"]


def test_a_switch_circuit_is_a_switch_control() -> None:
    """The wire type string of a Switch circuit **is** ``Switch`` [D §LCV2 Subcontrols]."""
    control = parsed_controller()
    circuit = control.circuit_controls[-1]
    assert isinstance(circuit, Switch)
    assert not isinstance(circuit, LightControllerSwitch)


def test_unresolved_references_and_missing_details_are_silently_absent() -> None:
    """A reference to nothing is *no master*, not a partial one [O LC-A.9-1]."""
    parsed = parse_structure(document(c1=make_control("LightControllerV2", details={"masterValue": "nowhere"})))
    control = parsed.controls["c1"]
    assert isinstance(control, LightControllerV2)
    assert control.master_control is None
    assert control.master_color_control is None
    assert control.circuit_controls == ()


def test_an_eib_dimmer_circuit_is_a_circuit_with_a_position_level() -> None:
    """A controller lit through an ``EIBDimmer`` circuit has that circuit (§LCV2 Sub-controls).

    ``EIBDimmer`` is exactly a ``Dimmer`` under another name (§Dimmer), so it
    counts as a circuit and its ``position`` carries the level: a controller
    whose only circuit is EIB-wired decides its on-state on the circuit axis
    instead of reading unknown.
    """
    parent = make_control("LightControllerV2", label="lcv2-eib")
    address = parent["uuidAction"]
    parent["subControls"] = {
        "e1": make_control("EIBDimmer", label="lcv2-e1", uuid=f"{address}/e1", states=("position",)),
    }
    control = parse_structure(document(c1=parent)).controls["c1"]
    assert isinstance(control, LightControllerV2)
    circuits = control.circuit_controls
    assert [sub.type for sub in circuits] == ["EIBDimmer"]
    assert isinstance(circuits[0], EIBDimmer)
    level = lighting_family.lcv2_circuit_level(circuits[0].type, "40")
    assert level == 40.0
    assert lighting_family.lcv2_is_on([], None, [level]) is True
    assert lighting_family.lcv2_is_on([], None, [lighting_family.lcv2_circuit_level("EIBDimmer", "0")]) is False


def test_a_foreign_sub_control_is_not_a_circuit() -> None:
    """A sub-control of another family contributes no level (§States and details)."""
    parent = make_control("LightControllerV2", label="lcv2-foreign")
    address = parent["uuidAction"]
    parent["subControls"] = {"j1": make_control("Jalousie", label="j1", uuid=f"{address}/j1")}
    control = parse_structure(document(c1=parent)).controls["c1"]
    assert isinstance(control, LightControllerV2)
    assert control.circuit_controls == ()


# ---------------------------------------------------------------------------
# CentralLightController: member references, driven by the consumer
# ---------------------------------------------------------------------------


def test_central_members_are_uuids_the_consumer_can_resolve() -> None:
    """Each ``{uuid, id}`` names a control the session can look up (§CentralLightController)."""
    member_id = "00000000-0000-4000-8000-0000000000mbr1"
    member = make_control("LightControllerV2", label="member", uuid=member_id)
    central = make_control(
        "CentralLightController",
        label="central",
        details={"controls": [{"uuid": member_id, "id": 1}]},
    )
    parsed = parse_structure(document(**{member_id: member, "c2": central}))
    central_control = parsed.controls["c2"]
    assert isinstance(central_control, CentralLightController)
    reference = central_control.typed_details.controls[0]
    assert isinstance(parsed.all_controls[reference.uuid], LightControllerV2)


# ---------------------------------------------------------------------------
# The synthetic house: the fixtures this lane must agree with
# ---------------------------------------------------------------------------

HOUSE = load_synthetic_house()
PARSED_HOUSE = parse_structure(HOUSE)
LIGHTING_TYPES_IN_HOUSE: Final[tuple[str, ...]] = (
    "LightControllerV2",
    "Dimmer",
    "ColorPickerV2",
    "LightsceneRGB",
)


def house_controls(loxone_type: str) -> list[Control]:
    """Every control of one Loxone type in the synthetic house."""
    return [control for control in PARSED_HOUSE.all_controls.values() if control.type == loxone_type]


@pytest.mark.parametrize("loxone_type", LIGHTING_TYPES_IN_HOUSE)
def test_the_house_controls_of_each_lighting_type_are_typed(loxone_type: str) -> None:
    """The house carries each type, and none of them arrives as the generic control."""
    found = house_controls(loxone_type)
    assert found, f"the synthetic house no longer carries {loxone_type}"
    assert all(isinstance(control, REGISTERED[loxone_type]) for control in found)


def test_the_house_controller_resolves_its_own_sub_controls() -> None:
    """The house's LCV2 names its master brightness and colour as sub-control ids."""
    controller = house_controls("LightControllerV2")[0]
    assert isinstance(controller, LightControllerV2)
    master = controller.master_control
    colour = controller.master_color_control
    assert isinstance(master, Control)
    assert master.type == "Dimmer"
    assert isinstance(colour, ColorPickerV2)
    circuits = controller.circuit_controls
    assert circuits
    assert master not in circuits
    # The house names its colour circuit as the master colour too, so the master
    # reference is excluded from the circuit list rather than counted twice.
    assert all(
        sub.uuid not in {controller.typed_details.master_value, controller.typed_details.master_color}
        for sub in circuits
    )


def test_the_house_scene_block_lists_its_scenes_by_position() -> None:
    """An array of scene names is numbered from one, in the order given [D §LightsceneRGB 4255-4256]."""
    scene_block = house_controls("LightsceneRGB")[0]
    assert isinstance(scene_block, LightsceneRGB)
    numbers, labels = scene_block.scene_options()
    assert numbers == tuple(str(index) for index in range(1, len(labels) + 1))
    assert labels
    assert all(isinstance(label, str) and label for label in labels)


def test_the_house_picker_reports_its_kelvin_range() -> None:
    """The house's picker carries ``TWMin``/``TWMax``, so its range is not the default."""
    picker = house_controls("ColorPickerV2")[0]
    assert isinstance(picker, ColorPickerV2)
    low, high = picker.color_temp_range
    assert low < high


# ---------------------------------------------------------------------------
# The registry is built from modules, not from a hand-kept list
# ---------------------------------------------------------------------------


@given(st.lists(st.sampled_from(sorted(REGISTERED)), max_size=4, unique=True))
def test_every_registered_name_parses_to_its_class(names: list[str]) -> None:
    """No name of this lane resolves to the generic control, whatever the subset."""
    entries = {f"c{index}": make_control(name) for index, name in enumerate(names)}
    parsed = parse_structure(document(**entries))
    for key, name in ((f"c{index}", name) for index, name in enumerate(names)):
        assert isinstance(parsed.controls[key], REGISTERED[name])


def test_the_registry_is_a_read_only_mapping() -> None:
    """Consumers cannot add a type behind the family modules' backs."""
    with pytest.raises(TypeError):
        CONTROL_TYPES["Sneaky"] = Dimmer  # type: ignore[index]


# ---------------------------------------------------------------------------
# The shared primitives every family reads through (controls/_shared.py)
# ---------------------------------------------------------------------------


def test_raw_number_separates_zero_from_missing() -> None:
    """README §Value reading rules 1-4: 0 is a value, a boolean is not a number."""
    assert _shared.raw_number(0) == 0.0
    assert _shared.raw_number("0") == 0.0
    assert _shared.raw_number(" -1 ") == -1.0
    assert _shared.raw_number("1e3") == 1000.0
    # A non-finite number is not a reading (README §Value reading rule 3) — spelled
    # here so the rule holds without relying on a generated example.
    for not_a_reading in ("inf", "-inf", "nan", "Infinity", float("inf"), float("nan")):
        assert _shared.raw_number(not_a_reading) is None
    not_a_number: object = True  # a bool is an int, so this is the rule that matters
    assert _shared.raw_number(not_a_number) is None
    assert _shared.raw_number("") is None
    assert _shared.raw_number(None) is None


def test_raw_bool_is_the_digital_read_of_the_shared_layer() -> None:
    """Booleans pass, numbers go by positivity, the words mean what they say."""
    on_flag: object = True
    off_flag: object = False
    assert _shared.raw_bool(on_flag) is True
    assert _shared.raw_bool(off_flag) is False
    assert _shared.raw_bool(1) is True
    assert _shared.raw_bool(0) is False
    assert _shared.raw_bool("0") is False
    assert _shared.raw_bool("ON") is True
    assert _shared.raw_bool(" off ") is False
    assert _shared.raw_bool("true") is None  # only on/off are this decoder's words
    assert _shared.raw_bool(None) is None


def test_bits_of_reads_a_mask_and_nothing_else() -> None:
    """A mask is an integer; a fraction, a word and a missing state are no mask."""
    assert _shared.bits_of(3) == 3
    assert _shared.bits_of("5") == 5
    assert _shared.bits_of(2.0) == 2
    assert _shared.bits_of(1.5) is None
    assert _shared.bits_of("junk") is None
    assert _shared.bits_of(None) is None
    bool_mask: object = True
    assert _shared.bits_of(bool_mask) is None


def test_wire_numbers_are_the_shortest_plain_decimal() -> None:
    """README §Numbers on the wire: dot, no trailing ``.0``, no exponent, no ``-0``."""
    assert _shared.format_wire_number(75.0) == "75"
    assert _shared.format_wire_number(75.5) == "75.5"
    assert _shared.format_wire_number(0) == "0"
    assert _shared.format_wire_number(-0.0) == "0"
    assert _shared.format_wire_number(1e-11) == "0.00000000001"  # plain decimal, no exponent
    assert _shared.format_wire_number(1e22) == "1" + "0" * 22
    assert _shared.format_wire_number(21.500000000000004) == "21.5"  # float noise gone
    assert _shared.format_wire_number(0.1 + 0.2) == "0.3"


def test_an_integer_beyond_the_float_range_is_spelled_from_its_digits() -> None:
    """An ``int`` is always finite, so the last gate never asks ``math.isfinite`` about it.

    Backlog L.5e / review P.11b item 2: ``math.isfinite(10**400)`` raises
    ``OverflowError`` (and the earlier float read refused it), so a whole
    number a float cannot hold could not reach the wire at all, while one
    inside the float range was spelled from its own digits.
    """
    huge = 10**400
    assert _shared.format_wire_number(huge) == str(huge)
    assert _shared.format_wire_number(-huge) == str(-huge)
    assert _shared.format_wire_number(2**53 + 1) == "9007199254740993"


def test_an_integer_past_the_string_limit_is_refused_not_a_bare_value_error() -> None:
    """Review P.11e item 2: ``str()`` of an integer past the interpreter's limit raises ``ValueError``.

    The last gate refuses it with the layer's own ``argument_out_of_range``
    instead; an integer of exactly the limit's length is still spelled.
    """
    if not STRING_LIMIT:
        pytest.skip("this interpreter sets no integer-string limit")
    longest = UNSPELLABLE_INTEGER - 1
    assert _shared.format_wire_number(longest) == str(longest)
    with pytest.raises(LoxoneArgumentError) as excinfo:
        _shared.format_wire_number(UNSPELLABLE_INTEGER)
    assert excinfo.value.reason == "argument_out_of_range"
