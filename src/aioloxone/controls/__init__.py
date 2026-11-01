"""Typed controls per Loxone type: the area registry.

One module per functional area (``lighting``, ``inputs``, ``shading``,
``security``, ``intercom``, ``climate``, ``daytimer``, ``energy``, ``media``,
``weather``, ``system``); each exports ``TYPES`` — the frozen
:class:`~aioloxone.structure.model.Control` subclasses of that area.
:class:`CONTROL_TYPES` is the single ``Loxone type name -> class`` mapping
the parser uses to instantiate the right subclass.

File ownership (prompts README §2): this file is written by WP-A.8. The
area modules are stubs until their packages fill them — A.9 fills
``lighting`` and ``inputs``, A.10 ``shading``, ``security`` and
``intercom``, A.11 ``climate`` and ``daytimer``, A.12 ``energy``, ``media``,
``weather`` and ``system``. Each WP edits only its own modules; a type name
registered by two modules is a build error raised here at import.

Subclass contract: behaviour only (properties/methods over the frozen base
fields, never extra ``__init__`` fields) and one ``loxone_type`` ClassVar
naming the Loxone type it implements.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable

    from aioloxone.structure.model import Control
from . import climate, daytimer, energy, inputs, intercom, lighting, media, security, shading, system, weather

__all__ = ["AREA_MODULES", "CONTROL_TYPES", "build_registry"]

#: Every area module in import order; each contributes ``TYPES``.
AREA_MODULES: Final = (
    lighting,
    inputs,
    shading,
    security,
    intercom,
    climate,
    daytimer,
    energy,
    media,
    weather,
    system,
)


def build_registry(modules: Iterable[object]) -> dict[str, type[Control]]:
    """Collect ``loxone_type -> class`` from the ``TYPES`` of each module.

    Raises ``ValueError`` when one Loxone type name is registered twice —
    two areas owning one type means one of them silently shadows the other
    (a test asserts the real modules never collide).
    """
    registry: dict[str, type[Control]] = {}
    for module in modules:
        for control_class in getattr(module, "TYPES", ()):
            name = control_class.loxone_type
            if not name:
                msg = f"control class {control_class.__name__} has an empty loxone_type"
                raise ValueError(msg)
            if name in registry:
                msg = f"control type {name!r} registered twice ({registry[name].__name__}, {control_class.__name__})"
                raise ValueError(msg)
            registry[name] = control_class
    return registry


#: The single control-type registry [policy R4 §3.8: unknown types stay the
#: plain base class, logged once at DEBUG by the parser].
CONTROL_TYPES: Final[MappingProxyType[str, type[Control]]] = MappingProxyType(build_registry(AREA_MODULES))
