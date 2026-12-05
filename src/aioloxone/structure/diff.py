"""The structure diff the reload path and dynamic devices run (SR-8).

A structure document is static between reloads and ``lastModified`` is the
marker to compare against ``jdev/sps/LoxAPPversion3`` before re-downloading
[D Structure File v17 p. 9; D Communicating v16 p. 25].  This layer supplies
marker, diff and index; caching and re-fetching belong to a later layer
(SR-8.4).

Spec: ``docs/spec/structure.md`` §8 — SR-8.1 (identity is the file key, so a
rename is a change, never a remove plus an add), SR-8.2 (what counts as
changed), SR-8.3 (the four reported members).  Vectors:
``structure-diff.json``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # annotations only: the diff reads the model, it does not build it
    from .model import Control, Structure

__all__ = ["StructureDiff", "diff"]


@dataclass(frozen=True, slots=True, kw_only=True)
class StructureDiff:
    """What moved between two parses of one project (SR-8.3).

    Attributes:
        added: File keys present in the new structure only, sorted.
        removed: File keys present in the old structure only, sorted.
        changed: File keys the join matched but whose consumer-visible fields
            differ, sorted.
        last_modified_changed: Whether the ``lastModified`` reload marker
            moved.  The member is named for the *file key* it compares, not for
            the event, so a consumer cannot confuse it with the
            ``StructureChanged`` payload [P, integration review E-92].
    """

    added: tuple[str, ...] = ()
    """Uuids present now and absent in the previous parse."""
    removed: tuple[str, ...] = ()
    """Uuids the previous parse had and this one no longer has."""
    changed: tuple[str, ...] = ()
    """Uuids present in both whose tracked fields differ."""
    last_modified_changed: bool = False

    @property
    def has_changes(self) -> bool:
        """Whether anything at all moved — any of the four members."""
        return bool(self.added or self.removed or self.changed or self.last_modified_changed)


def diff(old: Structure, new: Structure) -> StructureDiff:
    """Join two structures over the file-key identity and report the delta.

    The join runs over ``all_controls`` — parents plus sub-controls — so a newly
    appearing sub-control is an addition (vector ``SD-11``).  A control counts
    as changed when its type, name, resolved-room uuid, resolved-category uuid,
    state-name map or ``details`` payload differ (SR-8.2): those are what drive
    consumer identity, areas and state wiring.  Purely raw-only drift — an
    undocumented extra key on the control itself — is not a change
    (vector ``SD-10``); byte-level equality is the marker's job (SR-8.4).

    Args:
        old: The previously applied structure.
        new: The freshly parsed structure.

    Returns:
        The sorted :class:`StructureDiff`.
    """
    before, after = old.all_controls, new.all_controls
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    changed = sorted(key for key in before.keys() & after.keys() if _changed(before[key], after[key]))
    return StructureDiff(
        added=tuple(added),
        removed=tuple(removed),
        changed=tuple(changed),
        last_modified_changed=old.last_modified != new.last_modified,
    )


def _changed(old: Control, new: Control) -> bool:
    """Return whether the consumer-visible view of one control moved (SR-8.2)."""
    return _visible(old) != _visible(new)


def _visible(control: Control) -> tuple[Any, ...]:
    """Return the comparable identity of one control — the raw payload excluded."""
    return (
        control.type,
        control.name,
        control.room.uuid if control.room is not None else "",
        control.category.uuid if control.category is not None else "",
        dict(control.states),
        dict(control.details),
    )
