# The structure model (`LoxAPP3.json`)

Source of truth: Loxone *Structure File* v17 (v16 where noted) [D], the
local research note R4 §2.9, and read-only observations on the maintainer's
Miniserver (Gen 1, fw 17.2.8.28) [O]. Every claim below carries its tag;
skill `loxone-protocol` keeps the fact table, this document explains the
model. Work package A.8 built it; A.9-A.12 add per-type behaviour in
`aioloxone/controls/`.

## One parse, frozen data

`aioloxone.structure.parse_structure(data)` accepts the response bytes,
text or an already-loaded mapping and returns a `Structure` of frozen,
slotted dataclasses. The parse is pure — the input mapping is never
mutated (the fork shared one dict across platforms that wrote rooms and
category names back into it, R1 §2.2 item 3) — and tolerant: missing
optional sections come back empty, malformed entries are skipped instead
of raising (CORE-32), and unknown control types stay plain `Control`
instances logged once at DEBUG [policy, R4 §3.8]. Only a document that is
not a JSON object raises (`LoxoneUnsupportedError`).

## What is typed

| Part | Model | Evidence |
|---|---|---|
| `lastModified` | `Structure.last_modified` (the `LastModified` spelling is accepted too [O]); the reload marker for `jdev/sps/LoxAPPversion3` and the diff | [D] |
| `msInfo` | `MsInfo` — serial, names, URLs, `temp_unit` (0 °C / 1 °F), currency, location, coordinates, `generation` (`MiniserverType` from `miniserverType` 0-4), `current_user`. **No firmware field**: fw 17 carries none here [O, R4 §2.4] | [D] |
| `globalStates` | `GlobalStates.states` (name → uuid); `sun_times()` returns the sunrise/sunset *uuids* — the document contradicts itself on their unit (seconds vs minutes), unresolved until LC-A.8-2 | [D, inconsistent] |
| `rooms`, `cats` | `Room` / `Category` objects; every control's `room`/`cat` uuid is resolved to the object (`None` when missing or dangling). Sub-controls carry neither field [O] — fall back to the parent | [D/O] |
| `operatingModes` | `Structure.operating_modes` keyed by the int id (0-11, -1…-6) [O] | [O] |
| controls | `Control`: `uuid` (its file key), `uuid_action`, `name`, `type`, resolved room/category, `states` (name → uuid), `details`, `sub_controls` (with `parent`), `is_secured`, `restrictions`, `lockable` (`details.jLockable`), `has_history` (`details.hasHistory`), `has_control_notes`, `statistic`, `visualised` (`type != ""` = do not visualise [D]) | [D] |
| `statistic` (v1) | `StatisticInfo` / `StatisticOutput`; `statisticV2` stays in `raw` until A.13 | [D] |
| `weatherServer`, `messageCenter` | `WeatherServerInfo` (states, formats), `MessageCenterEntry` per block; other sections (`autopilot`, `mediaServer`, …) stay in `raw` | [D] |

Sub-controls appear in two file shapes, both parsed into the parent's
`sub_controls` [O, R4 §2.9]: nested under the control's `subControls` dict,
and as flat sibling keys `<uuid>/AI1`, `<uuid>/masterValue` in the
`controls` section. `all_controls` indexes everything (a real project: 36
top-level, 84 total [O]).

## What stays raw

`details` (type-specific payloads) and `Structure.raw` / `Control.raw`
(the whole document) keep plain JSON — for diagnostics and the
unsupported-control snippet (B.26) only. Nothing in `structure/` writes
into them. `raw` is excluded from `repr` and equality; the model exposes
`to_jsonable()` for the lean serialised view (drops `raw` and the uuid
index; `aioloxone.contract.to_jsonable` keeps everything).

A state whose value is a JSON *list* (rare, e.g. a `Tracker`'s sensor list
[X fork]) is not in `Control.states`; its uuids are still in
`Structure.index.all_uuids` and the value stays in `Control.raw`.

## Locks and restrictions

`Restrictions` decodes the bitmap [D]: bits 0/4 referenced-only
(internal/external), 1/5 read-only, 2-3 reserved. `parse_lock` decodes the
`jLocked` text state [D v16]: JSON `{locked: 0|1 visu|2 logic, reason}`;
empty or unreadable means unlocked (policy: a parse problem never blocks a
control). `is_writable(control, lock_state)` judges exactly these
structure-file flags and the streamed state; the library raises
`LoxoneLockedError` *before* sending because wire behaviour behind a lock
was never observed (F#28, verification debt 13). A locked control also
carries its `states["jLocked"]` uuid so consumers can subscribe to lock
changes.

## Units

`clean_unit` / `parse_format` split Loxone's printf-plus-`<v…>` formats
into unit, precision and kind. `temperature_unit(ms_info, fmt)` matches
whole unit tokens — `%.1f°C Fußboden` is Celsius, never Fahrenheit (the
upstream `e9f0c71` substring bug) — and a bare `°` means the Miniserver's
`msInfo.tempUnit` [D/O].

## The uuid index and credential states

`Structure.index` (built during parsing) replaces the fork's two walkers:

- `all_uuids`: every `uuidAction` and every `states` value at any depth
  (message center and autopilot included) — "does this uuid belong to this
  Miniserver" (fork `coordinator.py:39-74`).
- `state_owner(uuid)`: the control and state name behind a state uuid.
- `credential_state_uuids` / `redact_value(uuid, value)`: the PS-27 rule.
  `CREDENTIAL_STATE_RULES` maps control type → credential state names
  (today `NfcCodeTouch`: `lastcode`, `lasttag`, `events`, matched
  case-insensitively) and the walk covers sub-controls. Only *values* are
  sensitive [O fork, F#21 partly confirmed]; the rule is data-driven so
  A.10 can extend it. A.15 will merge this rule with `redaction.py` when
  that module arrives.

`structure_ids` / `leading_loxone_id` (fork `helpers.py:33-63`) serve the
integration's stale-entry rule (B.25).

## Diff

`diff(old, new)` compares two parses over `all_controls` and reports
`added`, `removed`, `changed` and `last_modified_changed`. "Changed" means
`type`, `name`, room, category, `states` or `details` differ — the fields
that drive entity identity, areas and state wiring. Raw-only drift is not
"changed"; byte-level equality is `last_modified`. A.7 uses it on reload,
B.25 for dynamic devices.

## Registry

`aioloxone.controls.CONTROL_TYPES` maps Loxone type names to `Control`
subclasses, built from one module per area (`lighting`, `inputs`,
`shading`, `security`, `intercom`, `climate`, `daytimer`, `energy`,
`media`, `weather`, `system`). A.8 ships the skeleton; A.9-A.12 fill their
modules only. Subclasses declare `loxone_type` and add behaviour, never
`__init__` fields; a duplicate type name raises at import.
