"""Spec-derived test material for the structure/controls boundary (WP-R R.3, wave 0).

This module is the only supported way for a test to obtain a structure
document or a control entry.  Nothing here mirrors an older helper's API: the
names below are what ``docs/spec/structure.md`` says a test needs, and every
user calls them.

The API, in full
----------------

``SYNTHETIC_HOUSE`` / ``load_synthetic_house()``
    The authored synthetic house (``tests/fixtures/structure/``
    ``synthetic-house.json``) and a loader that returns a fresh parse on
    every call, so a test that writes into the document cannot leak the
    change into the next test — the read-only rule SR-1.5 is the model's,
    but the same hygiene applies to the raw JSON a test holds.

``new_object_id(label)``
    One Loxone object id in the printable device shape — 35 characters,
    ``8-4-4-16``, lowercase (SR-4.3).  Derived from a caller-chosen label,
    so ids are reproducible across runs and unique per label.  Every id in
    this repository's synthetic material is invented this way; no id, name,
    serial or address from any real project appears (AGENTS.md rule 2).

``make_control(loxone_type, ...)``
    **The** builder: one control entry as the structure file carries it,
    keyed by what the test cares about.  It always writes the five
    documented mandatory members — ``name``, ``type``, ``uuidAction``,
    ``defaultRating``, ``isSecured`` (SR-4.1, Structure File v17 p. 15) —
    and nothing else unless asked: the optional members (``room``, ``cat``,
    ``states``, ``details``, ``restrictions``, ``statistic``,
    ``securedDetails``, ``hasControlNotes``, ``subControls``) appear only
    when the caller passes them, because "missing → default" is itself a
    rule under test.

``sub_control_identity(parent_address, key)``
    SR-4.5's sub-control identity: a key that contains ``/`` is the
    identity verbatim; a bare key is completed to
    ``<parent's effective command address>/<key>``.

``all_controls(house)``
    The all-controls index SR-4.5 orders — parents plus sub-controls, flat
    ``<parent>/<suffix>`` sibling keys joined into their parent's list and
    deduplicated against the nested entry with the same identity, nested
    first.  This is the spec's projection written out once so a fixture
    assertion and the library's own view can be compared; it is not a
    second implementation of the structure layer, and it does no typing,
    indexing or redaction.

Evidence tags follow ``docs/spec/controls/README.md``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Final

__all__ = [
    "MANDATORY_CONTROL_FIELDS",
    "OBJECT_ID_RE",
    "SYNTHETIC_HOUSE",
    "all_controls",
    "load_synthetic_house",
    "make_control",
    "new_object_id",
    "sub_control_identity",
]

#: Where the authored synthetic house lives.  Section shapes §3, rooms and
#: uuid rules §4, ``cfmt`` strings §5, control types named in
#: ``docs/spec/controls/*.md``; names and ids invented (SR-7.5, AGENTS rule 2).
#: The repository root: every file in tests/controls sits two levels below it.
REPOSITORY_ROOT: Final[Path] = Path(__file__).resolve().parents[2]

#: The synthetic house document every controls test reads.
SYNTHETIC_HOUSE: Final[Path] = REPOSITORY_ROOT / "tests" / "fixtures" / "structure" / "synthetic-house.json"

#: The five mandatory control members [D Structure File v17 p. 15, listed by
#: SR-3.10 and read back by SR-4.1].
MANDATORY_CONTROL_FIELDS: Final[tuple[str, ...]] = ("name", "type", "uuidAction", "defaultRating", "isSecured")

#: One complete Loxone object id in the 35-character device shape, ``8-4-4-16``
#: [SR-4.3: the only shape new synthetic material may use].
OBJECT_ID_RE: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{16}")

_ID_SEED: Final[str] = "aioloxone-synthetic/"


def new_object_id(label: str) -> str:
    """Return the device-shape object id derived from ``label`` (SR-4.3).

    The derivation is ``md5("aioloxone-synthetic/" + label)`` re-cut into
    ``8-4-4-16``: deterministic, unique per label, lowercase, and carrying no
    value from any real device.  Labels should say what the id stands for
    (``"room-kitchen"``, ``"meter-total#total"``) so a reviewer can tell two
    ids apart in a diff.
    """
    digest = hashlib.md5((_ID_SEED + label).encode()).hexdigest()  # noqa: S324 - id decoration, not security
    return f"{digest[:8]}-{digest[8:12]}-{digest[12:16]}-{digest[16:32]}"


def load_synthetic_house() -> dict[str, Any]:
    """Return the synthetic structure document as a fresh, writable dict.

    Re-reads the JSON on every call: two callers never share a mutable
    document, so a test that pokes at the raw shape cannot change what the
    next test sees.
    """
    document: dict[str, Any] = json.loads(SYNTHETIC_HOUSE.read_text(encoding="utf-8"))
    return document


def make_control(  # noqa: PLR0913 - the optional members *are* the API surface
    loxone_type: str,
    *,
    name: str | None = None,
    label: str | None = None,
    uuid: str | None = None,
    uuid_action: str | None = None,
    omit_uuid_action: bool = False,
    room: str | None = None,
    cat: str | None = None,
    states: tuple[str, ...] | dict[str, str] = (),
    details: dict[str, Any] | None = None,
    restrictions: int | None = None,
    statistic: dict[str, Any] | None = None,
    secured: bool = False,
    secured_details: bool = False,
    has_control_notes: bool = False,
    default_rating: float | None = 0,
    sub_controls: dict[str, dict[str, Any]] | None = None,
    raw: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build one control entry of Loxone type ``loxone_type``.

    What the caller controls, and why each knob exists:

    ``loxone_type``
        Written verbatim into ``type``.  An empty string is legal and means
        "do not visualise", so ``visualised`` is exactly "the type string is
        not empty" [SR-3.9, D Structure File v17 p. 15]; nothing here
        rejects it.
    ``name``
        Display text.  Defaults to ``f"Synthetic {loxone_type}"`` — invented,
        never a real project name (AGENTS rule 2).
    ``label``
        Seed for the generated ids.  Defaults to ``name``; state uuids are
        derived from ``"<label>#<state name>"`` so the same control shape
        built twice yields the same ids, and two states of two controls never
        collide by accident.
    ``uuid`` / ``uuid_action``
        The file key and the command address.  Either can be replaced to
        build a specific topology; ``omit_uuid_action=True`` leaves the
        documented-mandatory ``uuidAction`` out, which is the only way to
        exercise SR-4.1's "effective command address falls back to the file
        key" rule.
    ``room`` / ``cat``
        Room and category uuids.  Left out by default: a missing reference
        resolves to ``None`` and sub-controls carry neither field [SR-4.1].
    ``states``
        State *names* (a tuple) become name → uuid, or pass an explicit
        name → value mapping to place a list value or a shared uuid in the
        block [SR-1.1, SR-1.2].
    ``details`` / ``restrictions`` / ``statistic``
        Raw payloads kept as delivered [SR-1.6]; ``restrictions`` is the
        bit map of SR-6.1 (bit 0 referenced-only internal, bit 1 read-only
        internal, bits 4/5 the same pair for external connections) and
        ``statistic`` is the v1 block of SR-5.6.
    ``secured`` / ``secured_details``
        ``isSecured`` (the visualisation password is required [D v17 p. 15])
        and the ``securedDetails`` flag that marks the control for the
        secured-details read [docs/spec/controls/intercom.md §Secured
        details].
    ``has_control_notes``
        ``hasControlNotes`` [D v17 p. 16].
    ``default_rating``
        ``defaultRating`` — documented mandatory, so it is written by
        default; pass ``None`` to omit it and test the "missing → none"
        reading [SR-4.1].
    ``sub_controls``
        A ``subControls`` object: keys are the file's own spelling, verbatim
        ``<parent>/<suffix>`` or bare suffix, and the identity rule is
        ``sub_control_identity`` [SR-4.5].
    ``raw``
        Extra members merged last — the escape hatch for an undocumented key
        the parse must keep and ignore [SR-1.3].  It never overwrites a
        member this builder already wrote unless the caller names it.

    The returned dict is a plain JSON-shaped dict: this module builds
    documents, never typed models.
    """
    entry_name = name if name is not None else f"Synthetic {loxone_type}"
    seed = label if label is not None else entry_name
    file_uuid = uuid if uuid is not None else new_object_id(f"control/{seed}")

    entry: dict[str, Any] = {
        "name": entry_name,
        "type": loxone_type,
        "isSecured": bool(secured),
    }
    if default_rating is not None:
        entry["defaultRating"] = default_rating
    if not omit_uuid_action:
        address = uuid_action if uuid_action is not None else file_uuid
        entry["uuidAction"] = address
    if states:
        named = states if isinstance(states, dict) else {s: new_object_id(f"{seed}#{s}") for s in states}
        entry["states"] = dict(named)
    scalars: tuple[tuple[str, Any], ...] = (
        ("room", room),
        ("cat", cat),
        ("restrictions", restrictions),
        ("securedDetails", True if secured_details else None),
        ("hasControlNotes", True if has_control_notes else None),
    )
    entry.update({key: value for key, value in scalars if value is not None})
    payloads: tuple[tuple[str, dict[str, Any] | None], ...] = (
        ("details", details),
        ("statistic", statistic),
        ("subControls", sub_controls),
    )
    for key, payload in payloads:
        if payload is not None:
            entry[key] = copy.deepcopy(payload)
    if raw is not None:
        entry.update(copy.deepcopy(raw))
    return entry


def sub_control_identity(parent_address: str, key: str) -> str:
    """Return SR-4.5's identity for a ``subControls`` key.

    A key containing ``/`` is already the identity and stays verbatim — a
    file that carries full ``<uuid>/<suffix>`` keys inside ``subControls``
    yields exactly those keys.  A bare key is completed to
    ``<parent's effective command address>/<key>``; ``parent_address`` is
    therefore the parent's ``uuidAction``, or its file key when the parent
    has none (SR-4.1's default).  Two parents with the same bare suffix get
    two distinct identities.
    """
    if "/" in key:
        return key
    return f"{parent_address}/{key}"


def all_controls(house: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the all-controls index SR-4.5 orders: parents plus sub-controls.

    Flat ``<parent>/<suffix>`` sibling keys of the ``controls`` section join
    their parent's list; when a flat key and a nested entry carry the same
    identity the nested one wins ("nested first"), and a flat key whose
    parent is absent stays a top-level entry.  Each entry gains nothing it
    did not carry — the index is a keying, not a transformation.
    """
    section = house.get("controls") or {}
    parents = {key: entry for key, entry in section.items() if isinstance(entry, dict) and "/" not in key}
    index: dict[str, dict[str, Any]] = dict(parents)

    flat_by_parent: dict[str, dict[str, dict[str, Any]]] = {}
    for key, entry in section.items():
        if "/" in key and isinstance(entry, dict):
            flat_by_parent.setdefault(key.rsplit("/", 1)[0], {})[key] = entry

    orphans = {
        key: entry
        for key, entry in section.items()
        if "/" in key and isinstance(entry, dict) and key.rsplit("/", 1)[0] not in parents
    }
    index.update(orphans)

    for parent_key, parent in parents.items():
        address = parent.get("uuidAction") or parent_key
        nested: dict[str, dict[str, Any]] = {}
        sub_section = parent.get("subControls") or {}
        for key, entry in sub_section.items():
            if isinstance(entry, dict):
                nested[sub_control_identity(address, key)] = entry
        index.update(nested)
        for identity, entry in flat_by_parent.get(parent_key, {}).items():
            index.setdefault(identity, entry)
    return index
