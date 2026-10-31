# WP-A.8: Typed structure model, units, locks, structure diff

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.8-structure-model` off `main` |
| Depends on | WP-A.2 (merged; contract reviewed) |
| Runs in parallel with | WP-A.3 … A.7 (file-disjoint: this WP owns `structure/` and `controls/__init__.py`) |
| Size | M (≈ 2 days) |
| Owner | none |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.8 -b wp/A.8-structure-model main
cd ~/github/wt/aioloxone-A.8
```

Read first: `AGENTS.md`, `.agents/skills/loxone-protocol/SKILL.md`,
`.agents/skills/aioloxone-lib/SKILL.md`, `docs/contract.md`, and

- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/04-loxone-protocol-and-features.md` §2.9 (structure file essentials: `msInfo`, `globalStates`, sections, control fields, restrictions, jLocked, hasHistory), §2.10 (statistic blocks), §2.13 (time bases), §3.8 (tolerate unknown types)
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/01-current-state-audit.md` §2.2 items 1 and 3 (raw dicts, shared-structure mutation), §2.3 (two uuid walkers), §3.2 rows "Control locks", "Temperature unit", §6.1
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/00-rework-proposal.md` §3 design rule 1 ("Parse once"), rule 5 (secrets)
- Structure File v17: `~/Library/Caches/pyloxone/StructureFile-v17.txt` (sections on msInfo, globalStates, control attributes, locking, restrictions)

## Goal

1. The structure file becomes frozen, typed dataclasses in one pure parse
   step; nothing downstream touches the raw dict (it is kept only as
   `raw` for diagnostics and the unsupported-control snippet).
2. Generic control facts every consumer needs are typed: room and
   category resolved, sub-controls inline, `restrictions` bits, lock state
   (`jLockable` + `jLocked`), `hasHistory`, statistic blocks, units and
   formats, the server's temperature unit.
3. One uuid index for the whole structure (replacing the fork's two
   walkers), including the set of **credential state uuids** that must never
   leave the library unredacted.
4. A `diff(old, new)` that A.7 and the integration's dynamic devices (B.25)
   use.
5. The control-type registry skeleton that A.9–A.12 fill without touching
   each other's files.

## Inputs

### Port from (fork at `d266d8e`)

Paths relative to `/Users/alexandergeeraerts/github/PyLoxone/`:

- `custom_components/loxone/helpers.py`: `structure_ids` `:33`,
  `leading_loxone_id` `:59`, `get_room_name_from_room_uuid` `:341`,
  `get_cat_name_from_cat_uuid` `:357` (and why they became idempotent,
  R1 §2.2 item 3), `get_miniserver_type` `:378`, `software_version_string`
  `:392`, `loxone_timestamp` `:423`, `parse_firmware_version` `:457`,
  `meets_minimum_firmware` `:483`, `get_all` / `iter_controls` `:502-590`
  (behaviour only: recursive walk incl. sub-controls),
  `parse_control_lock` `:591-620`, `miniserver_temperature_unit` `:622`,
  `clean_unit` `:635-654`.
- `custom_components/loxone/coordinator.py:39-74` (`_collect_structure_uuids`).
- `custom_components/loxone/pyloxone_api/redaction.py` (92 lines):
  `REDACTED_CONTROL_TYPES`, `REDACTED_STATE_KEYS` (`lastcode`, `lasttag`,
  `events`), `redacted_state_uuids` `:70`, `redact_states` `:57`.
- `custom_components/loxone/pyloxone_api/message.py:143`
  (`clean_up_control`) and `:21` (`check_and_decode_if_needed`).
- `custom_components/loxone/climate.py:72` (`temperature_unit_from_format`:
  whole unit tokens, not `"F" in fmt`; deliberately differs from upstream
  `e9f0c71`).
- Tests to mine: `tests/test_units_from_formats.py` (73),
  `tests/test_control_lock.py` (97), `tests/test_stale_entries.py`
  (structure ids), `tests/test_111_nfc_credential_leak.py` (credential uuids).
- Fixture: `tests/fixtures/LoxAPP3.json` (hand-written, synthetic, serial
  `TEST-SERIAL-0001`, 41 control types). Copy it into
  `tests/fixtures/structure/fork-synthetic.json` (it contains no private
  data; say so in the commit body after checking it).

### Research

R4 §2.9: `msInfo` fields (`serialNr`, `msName`, `projectName`,
`localUrl`, `remoteUrl`, `hostname`, `tempUnit` 0 °C / 1 °F, `currency`,
`location`, `latitude/longitude/altitude`, `miniserverType` 0–4,
`currentUser`, `languageCode`); `globalStates` (`sunrise` seconds,
`sunset` minutes — inconsistent in the document itself, `notifications`,
`modifications`, …); control fields `type == ""` (do not visualise),
`restrictions` (0/4 referenced only, 1/5 read-only), `hasControlNotes`,
`preset`, `links`, `details.jLockable` + state `jLocked` JSON
`{locked: 0|1|2, reason}`, `details.hasHistory`. Device counts [O]: 36
top-level controls, 84 with sub-controls; sub-controls are inline under
keys like `<uuid>/AI1`, `<uuid>/masterValue`.

### Code from earlier WPs

A.2: `contract.py` (the `Snapshot.structure` forward reference), errors.

## Deliverables

- `src/aioloxone/structure/model.py` (frozen, slotted dataclasses):
  `Structure` (`last_modified`, `ms_info: MsInfo`, `global_states:
  GlobalStates`, `rooms: Mapping[str, Room]`, `categories: Mapping[str,
  Category]`, `operating_modes`, `controls: Mapping[str, Control]`
  (top-level), `all_controls` (incl. sub-controls, keyed by uuid),
  `weather_server: WeatherServerInfo | None`, `message_center` uuid info,
  `raw` excluded from `repr`/`eq`), `MsInfo` (typed fields above,
  `generation: MiniserverType` enum), `Control` (`uuid`, `uuid_action`,
  `name`, `type: str`, `room: Room | None`, `category: Category | None`,
  `states: Mapping[str, str]` (state name → state uuid), `details:
  Mapping[str, JsonValue]`, `sub_controls: tuple[Control, ...]`, `parent:
  str | None`, `is_secured`, `restrictions: Restrictions`, `lockable`,
  `has_history`, `has_control_notes`, `statistic: StatisticInfo | None`,
  `visualised: bool` (`type != ""`), `raw`). Controls of known types are
  instances of the subclass registered by A.9–A.12; unknown types stay
  `Control` (logged once at DEBUG, never raised).
- `src/aioloxone/structure/parse.py`: `parse_structure(data: bytes |
  Mapping) -> Structure` (pure; JSON decode included; tolerant of missing
  optional sections; never mutates its input, R1 §2.2 item 3).
- `src/aioloxone/structure/locks.py`: `Restrictions` (bits →
  `referenced_only`, `read_only`, `external`), `parse_lock(value) ->
  LockState(locked: LockSource NONE|VISU|LOGIC, reason)` ported from
  `parse_control_lock`, `is_writable(control, lock_state) -> bool`.
- `src/aioloxone/structure/units.py`: `parse_format(fmt) -> FormatInfo
  (unit, precision, kind)`, `clean_unit` ported, `temperature_unit(ms_info,
  fmt) -> TemperatureUnit` (whole tokens, then `msInfo.tempUnit`).
- `src/aioloxone/structure/index.py`: `StructureIndex` with
  `all_uuids`, `state_owner(state_uuid) -> (Control, state_name)`,
  `credential_state_uuids` (from the redaction rule: `NfcCodeTouch`
  `lastcode`/`lasttag`/`events`; keep the rule data-driven so A.10 can add
  types), `redact_value(state_uuid, value)`; `leading_loxone_id` ported for
  the integration's stale-entry rule.
- `src/aioloxone/structure/diff.py`: `diff(old, new) -> StructureDiff
  (added, removed, changed: tuple[str, ...], last_modified_changed)`;
  "changed" means type, name, room, category, states or details differ.
- `src/aioloxone/structure/firmware.py`: `parse_firmware_version`,
  `meets_minimum_firmware`, `software_version_string`.
- `src/aioloxone/controls/__init__.py`: `CONTROL_TYPES: Mapping[str,
  type[Control]]` built from `lighting.TYPES`, `inputs.TYPES`,
  `shading.TYPES`, `security.TYPES`, `intercom.TYPES`, `climate.TYPES`,
  `daytimer.TYPES`, `energy.TYPES`, `media.TYPES`, `weather.TYPES`,
  `system.TYPES`; create each of those modules as a stub with `TYPES:
  tuple[type[Control], ...] = ()` and a module docstring naming the WP that
  fills it (A.9: lighting, inputs; A.10: shading, security, intercom; A.11:
  climate, daytimer; A.12: energy, media, weather, system). A test asserts
  no two modules register the same type name.
- `tests/structure/`: tests as below, plus synthetic edge-case fixtures in
  `tests/fixtures/structure/`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| `restrictions` bits 0/4 referenced only, 1/5 read-only | D | R4 §2.9 | `Restrictions` | LC-A.8-1 (volunteer: a control marked read-only for the integration user; confirm the bit) |
| `jLocked` JSON `{locked 0/1/2, reason}`, empty = unlocked; unreadable = unlocked | D (v16) / policy | fork `helpers.py:591`, R4 §2.9 | `parse_lock` | F#28 (ported, open: never observed locked) |
| Temperature unit from whole tokens, then `msInfo.tempUnit` | D/O | fork `climate.py:72`, `helpers.py:622-654` | `temperature_unit` | – |
| `type == ""` means "do not visualise" | D | R4 §2.9 | `Control.visualised` | – |
| Sub-controls inline, keys `<uuid>/AI<n>`, `/masterValue`, `/masterColor` | O | R4 §2.9 device counts, WP-7.1 facts | `parse_structure` | – |
| Unknown types tolerated, logged once | policy | R4 §3.8 | `parse_structure` | – |
| `NfcCodeTouch` `lastcode`/`lasttag`/`events` values are credentials | O/I | fork `redaction.py`, PS-27, proposal §9 | `credential_state_uuids` | F#21 (ported, partly confirmed) |
| `sunrise` seconds vs `sunset` minutes | D (inconsistent) | R4 §2.9 | `GlobalStates.sun_times()` (raw values only; no conversion until confirmed) | LC-A.8-2 (read-only: compare both with the Loxone app on the house) |
| `msInfo` has no firmware field on fw 17 | O | R4 §2.4 | `MsInfo` (no firmware attribute) | – |

## Tests

- Parse the copied fork fixture: counts of controls and sub-controls,
  every control's room/category resolved, no `dict` reachable from public
  attributes except `details`/`raw` (walk with `dataclasses.fields`).
- The input mapping is unchanged after parsing (deep-copy compare).
- Unknown type and `type == ""` cases; missing optional sections
  (`weatherServer`, `messageCenter`, `operatingModes`).
- `parse_lock` table ported from `tests/test_control_lock.py`; units table
  from `tests/test_units_from_formats.py`; `temperature_unit` cases incl.
  `"%.1f°F"`, `"°"` with `tempUnit: 1`, and a format containing "F" in a
  word (must not read as Fahrenheit).
- `credential_state_uuids` covers nested sub-controls and only the listed
  states; `redact_value` returns the marker for those uuids only.
- `diff`: added, removed, changed (name, room, a state uuid), unchanged,
  and `last_modified` only.
- Registry: duplicate type registration raises at import (test with a
  temporary module).
- **Non-vacuity proof:** (1) mutate the input in `parse_structure` (rooms
  overwritten in place, as the fork did), (2) read `"F" in fmt` for the
  unit, (3) drop sub-controls from `credential_state_uuids`, (4) let
  `diff` ignore room changes; each must fail named tests. Record in the
  commit bodies.

## Documentation

- `docs/structure.md`: the model, what is typed and what stays raw, the
  credential-state rule, the diff semantics.
- `CHANGELOG.md` `## Unreleased`; `LIVE-CHECKS.md`: LC-A.8-1, LC-A.8-2;
  F#21 and F#28 ported.

## Out of scope

Per-type state and command semantics (A.9–A.12), statistics data (A.13),
caching the structure on disk (the integration's B.25 owns persistence;
the library only exposes `last_modified`), the anonymiser (A.15).

## Rules

- Pure code: no I/O in `structure/`. Frozen dataclasses; no `setattr`
  tricks, no `__init_subclass__` rewriting.
- Never copy the owner's private structure file
  (`~/github/loxone-mac/Tests/LoxoneKitTests/Fixtures/LoxAPP3.device.json`);
  you may read it for **shapes only** (keys, nesting, counts) and must not
  quote names, uuids or values.
- Do not push, tag, publish, open PRs or issues. Do not contact the live
  Miniserver or Home Assistant; no `mcp__loxone__*` tools.
- Conventional commits (`feat(structure): …`), bodies citing fork lines
  and R4 §2.9, ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.

## Verification

```
cd ~/github/wt/aioloxone-A.8
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
```

## Report

README §4.8, plus: the public names of the model (one list), every
structure fact you confirmed in `StructureFile-v17.txt` (section names),
the shapes you checked against the private file (keys only), and anything
the fork fixture contains that the v17 document does not know (candidate
"fixture fiction" for A.9–A.12).
