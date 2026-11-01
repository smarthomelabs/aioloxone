"""room controllers, climate and ventilation (IRoomController(V2), ClimateController, AcControl, Ventilation, ...).

Stub created by work package A.8 (registry skeleton, prompts README §2).
Filled by work package A.11: register frozen ``Control`` subclasses (with a
``loxone_type`` per class) in ``TYPES`` below and add their semantics with
evidence tags; touch no other area module.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aioloxone.structure.model import Control

__all__ = ["TYPES"]

TYPES: tuple[type[Control], ...] = ()
