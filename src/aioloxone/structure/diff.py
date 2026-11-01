"""Structure diff between two parses (for A.7 reload and B.25 dynamic devices).

``diff(old, new)`` compares two parsed structures by control uuid and
reports added, removed and changed controls plus whether ``lastModified``
moved. "Changed" means what a consumer must re-read or rebuild for:
``type``, ``name``, room, category, ``states`` or ``details`` differ [D:
these are exactly the fields that drive entity identity, areas and state
wiring]. Purely cosmetic drift (``raw`` only) is not "changed".

Compared are the *typed* fields, so a control whose ``raw`` grew a new
undocumented key but whose typed facts are equal is unchanged; consumers
needing byte-level equality compare ``last_modified``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .model import Control, Structure

__all__ = ["StructureDiff", "diff"]


@dataclass(frozen=True, slots=True, kw_only=True)
class StructureDiff:
    """What changed between two structure files; uuid tuples are sorted."""

    added: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()
    last_modified_changed: bool = False

    @property
    def has_changes(self) -> bool:
        """Whether anything at all moved (including the marker alone)."""
        return bool(self.added or self.removed or self.changed or self.last_modified_changed)


def _identity(control: Control) -> tuple[object, ...]:
    """Return the fields whose difference makes a control "changed" (see module doc)."""
    return (
        control.type,
        control.name,
        control.room.uuid if control.room is not None else "",
        control.category.uuid if control.category is not None else "",
        dict(control.states),
        dict(control.details),
    )


def diff(old: Structure, new: Structure) -> StructureDiff:
    """Diff two parsed structures over ``all_controls`` (sub-controls included)."""
    old_controls = old.all_controls
    new_controls = new.all_controls
    added = sorted(set(new_controls) - set(old_controls))
    removed = sorted(set(old_controls) - set(new_controls))
    changed = sorted(
        uuid
        for uuid in set(old_controls) & set(new_controls)
        if _identity(old_controls[uuid]) != _identity(new_controls[uuid])
    )
    return StructureDiff(
        added=tuple(added),
        removed=tuple(removed),
        changed=tuple(changed),
        last_modified_changed=old.last_modified != new.last_modified,
    )
