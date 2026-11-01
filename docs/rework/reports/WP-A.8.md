# WP-A.8 report — Typed structure model, units, locks, structure diff

Branch `wp/A.8-structure-model` (in-repo worktree `.wt/A.8`), cut from `main`
at `0503fb6` (after the A.2 merge `607714c`). Not merged; nothing pushed.
Live Miniserver never contacted; no MCP tools used.

## 1. What changed and why

### Commits (`git log --oneline main..`)

```
4a1d4e4 docs(structure): model guide, live-check entries and changelog
688cea5 test(structure): model, parse, locks, units, index, diff, registry tests
9faabf7 feat(structure): frozen typed model, tolerant parser and uuid index
```

This report ships as the fourth commit on the branch, `docs(rework): WP-A.8
run report` (its hash is `git log -1 --format=%H` on the branch tip).

True history (`git reflog show wp/A.8-structure-model`): branch created from
`main` at `0503fb6`, then the three commits above — no amend, no rebase. An
earlier circulated summary of this report claimed a base of `4d76c21`, a tip
of `14f81c5` and an amend of a base commit `430145a` to drop an
`Assisted-by:` trailer; that amend never happened and none of those three
objects exist in this repository. Hashes cited elsewhere in this report:
`607714c` is the A.2 merge commit (this repository); `d266d8e` (fork) and
`e9f0c71` (upstream) are PyLoxone commits, verified present in
`/Users/alexandergeeraerts/github/PyLoxone`, not objects of this repository.

### Files (one line each)

- `src/aioloxone/structure/model.py` — new: frozen, slotted dataclasses:
  `Structure` (`last_modified`, `ms_info`, `global_states`, `rooms`,
  `categories`, `operating_modes`, `controls`, `all_controls`,
  `weather_server`, `message_center`, `index`, `raw` excluded from
  `repr`/eq; `to_jsonable()`), `Control` (`loxone_type` ClassVar, uuid,
  uuid_action, name, type, resolved `room`/`category`, `states`,
  `details`, `sub_controls`, `parent`, `is_secured`, `restrictions`,
  `lockable`, `has_history`, `has_control_notes`, `statistic`,
  `visualised`, `raw`), `MsInfo` (+`MiniserverType`, `CurrentUser`),
  `GlobalStates` (+`sun_times()`→`SunTimes`), `Room`, `Category`,
  `StatisticInfo`/`StatisticOutput`, `WeatherServerInfo`,
  `MessageCenterEntry`, `JsonValue`/`JsonObject`.
- `src/aioloxone/structure/parse.py` — new: `parse_structure(bytes|str|
  Mapping)` (JSON decode included, pure, tolerant, never mutates input);
  both sub-control file shapes; ports `check_and_decode_if_needed` and
  `clean_up_control` (fork `message.py:21,143`).
- `src/aioloxone/structure/locks.py` — new: `Restrictions` (bits 0/4
  referenced-only, 1/5 read-only, 2-3 reserved [D]), `LockSource`/
  `LockState`/`parse_lock` (port of fork `helpers.py:591-620`),
  `is_writable` (structure-file flags only — see F#28).
- `src/aioloxone/structure/units.py` — new: `clean_unit` + `cfmt` regex
  port, `parse_format` → `FormatInfo(unit, precision, kind)`,
  `TemperatureUnit`, `temperature_unit(ms_info, fmt)` — whole tokens,
  then `msInfo.tempUnit`.
- `src/aioloxone/structure/index.py` — new: `StructureIndex`
  (`all_uuids`, `state_owner`, `credential_state_uuids`, `redact_value`,
  `REDACTION`), data-driven `CREDENTIAL_STATE_RULES`, `build_index`;
  `structure_ids` / `leading_loxone_id` ports (fork `helpers.py:33-63`).
- `src/aioloxone/structure/diff.py` — new: `diff(old, new) ->
  StructureDiff(added, removed, changed, last_modified_changed)`.
- `src/aioloxone/structure/firmware.py` — new: `software_version_string`,
  `parse_firmware_version`, `meets_minimum_firmware`
  (`MINIMUM_SUPPORTED_FIRMWARE=(7,0,0)`), `loxone_timestamp`
  (`LOXONE_EPOCH_SECONDS`), ports of fork `helpers.py:392-500`.
- `src/aioloxone/structure/__init__.py` — package exports (was placeholder).
- `src/aioloxone/controls/__init__.py` — `CONTROL_TYPES` registry,
  `AREA_MODULES`, `build_registry` (duplicate type name raises at import).
- `src/aioloxone/controls/{lighting,inputs,shading,security,intercom,climate,daytimer,energy,media,weather,system}.py`
  — stubs with `TYPES: tuple[type[Control], ...] = ()` and a docstring
  naming the WP (A.9-A.12) that fills each.
- `tests/fixtures/structure/fork-synthetic.json` — the fork's hand-written
  synthetic `LoxAPP3.json` (`d266d8e`), copied after checking: only
  synthetic markers (`TEST-SERIAL-0001`, `PyLoxone Test Miniserver`,
  placeholder MAC, invented room names); no private data.
- `tests/fixtures/structure/{minimal,edge-cases,flat-subcontrols,sections}.json`
  — new synthetic edge fixtures.
- `tests/structure/conftest.py` + `test_parse.py` `test_locks.py`
  `test_units.py` `test_index.py` `test_diff.py` `test_firmware.py`
  `test_registry.py` `test_contract_fit.py` — 124 new tests.
- `docs/structure.md` — new: the model, typed-vs-raw, credential rule,
  lock/restriction semantics, diff contract.
- `docs/contract.md` — one line: the snapshot row now points at the
  delivered `aioloxone.structure.Structure` (bookkeeping only).
- `LIVE-CHECKS.md` — appended F#21, F#28 (ported), LC-A.8-1, LC-A.8-2.
- `CHANGELOG.md` — one `## Unreleased` Added entry.

## 2. Verification (all from the worktree root)

| Command | Result |
|---|---|
| `uv sync --locked --all-extras` | pass (46 packages, lock untouched) |
| `uv run ruff check .` | pass (ALL rules, py313 target) |
| `uv run ruff format --check .` | pass (46 files) |
| `uv run mypy` | pass — no issues in 46 source files (strict) |
| `uv run pytest` | pass — 291 passed (was 167 on `main`; +124) |
| `uv run python scripts/check_coverage.py` | pass — gate line, every module above 95 %; new modules: `structure/parse.py` 98.85 %, `structure/index.py` 98.51 %, `model/locks/units/firmware/diff` and all `controls/*` 100 % |
| `uv run prek run --all-files` | pass — 15 hooks, 0 failed (incl. gitleaks, mypy, protected files, agent-file sync, fast pytest) |

`scripts/__pycache__/*.pyc` regenerated with local mtimes during runs
(known A.1 artifact); restored with `git checkout --` and **not**
committed. No protected path touched; `pyproject.toml`/`uv.lock` unchanged;
no new dependency.

## 3. Non-vacuity evidence (each defect reintroduced once, recorded, restored)

1. **Input mutation** — `_parse_control` writing `entry["room"] =
   room.name` (the fork's `add_room_and_cat_to_value_values` behaviour):
   `uv run pytest tests/structure/test_parse.py -q` →
   `FAILED test_parse_does_not_mutate_its_input`,
   `FAILED test_raw_excluded_from_repr_and_eq` (2 failed, 24 passed).
2. **`"F" in fmt` unit test** (upstream `e9f0c71`) in `temperature_unit`:
   `uv run pytest tests/structure/test_units.py -q` → 11 failing
   parametrizations of `test_temperature_unit` incl.
   `[%.1f°C Fußboden-1-°C]`, `[%.1f°C-1-°C]`, `<v.1>°C` (11 failed,
   23 passed).
3. **Credential walk not descending into `subControls`**:
   `uv run pytest tests/structure/test_index.py -q` →
   `FAILED test_credential_uuids_cover_nested_sub_controls`,
   `FAILED test_credential_rule_is_the_only_source` (2 failed, 8 passed).
4. **`diff` ignoring room** (room dropped from `_identity`):
   `uv run pytest tests/structure/test_diff.py -q` →
   `FAILED test_changed_name_room_category_state_and_details`
   (1 failed, 6 passed).

After each restore the full structure suite passed (124); final full
`uv run pytest` 291 passed.

## 4. Evidence

### Confirmed in `StructureFile-v17.txt` (section names) [D]

`lastModified`; `msInfo` (serialNr, msName, projectName, localUrl,
remoteUrl, hostname ≥13.3, tempUnit 0/1, currency, squareMeasureligh [sic],
location, latitude/longitude/altitude, deprecated heat/cool periods,
catTitle, roomTitle, miniserverType 0-4, sortByRating, currentUser incl.
userRights); `globalStates` (sunrise **seconds** vs sunset **minutes** —
inconsistent in the document itself; notifications shape; miniserverTime,
liveSearch, modifications); `operatingModes`; `rooms`/`cats` (type ∈
lights/indoortemperature/shading/media, colorShade ≥17.0); `weatherServer`
(states actual/forecast, format); `autopilot` (fw 8+, API not public);
`mediaServer`; `messageCenter` (fw 10+, state `changed`); Controls
mandatory/optional fields (`type==""` do-not-visualise, restrictions
bitmap 0/4 + 1/5, hasControlNotes, preset, links, isSecured,
securedDetails); "Locking and Unlocking Controls" (jLockable, jLocked
JSON 0/1/2 + reason, empty = unlocked, admin lock/unlock commands);
`Statistic` block (frequency 0-12, outputs{id,name,format,uuid,visuType});
`hasHistory` + `gethistory` (page 25 section).

### Confirmed against the private device file — shapes/keys only, nothing quoted

Top-level keys incl. `lastModified` (lower-case marker confirmed [O]),
`autopilot`, `modes`, `roomGroups`; `msInfo` keys (`squareMeasure`,
`languageCode`, `currentUser`); control field set; sub-controls nested
under `subControls` with `<parent-uuid>/AI1` and `/masterValue` keys [O];
state values all plain strings on that device; `restrictions: 0` on all 36
top-level controls (hence LC-A.8-1 needs a volunteer); 29 controls with a
`jLocked` state; statistic v1 shape; operatingModes ids 0-11 and −1…−6.

### Tags kept honest

`[D]` as above; `[O]` flat `<uuid>/AI1` sibling form, undocumented
globalStates names, no msInfo firmware field, fixture counts; `[X]`
latin-1 fallback / salt-prefix (fork message), list-valued states (fork
Tracker); `[I]`→helpers with entries: `parse_lock` wire behaviour (F#28),
credential rule for `events` (F#21), `sun_times()` unit unresolved
(LC-A.8-2), restriction bits in the wild (LC-A.8-1).

### Fixture fiction candidates (fork fixture vs v17 document) — for A.9-A.12

- `msInfo.firmware`, `msInfo.isOAuth`, `msInfo.mac` — not v17 fields
  (fw 17 carries no firmware in msInfo [O, R4 §2.4]).
- Top-level `softwareVersion` — legacy [O], no v17 section.
- Type names absent from v17 verbatim: `EIBDimmer`, `IRCV2Daytimer`,
  `IRoomControllerV2`, `UpDownDigital` (`AcControl`, `NfcCodeTouch` exist
  with spaced spellings); `EIBDimmer` is [R] per R4 §3.8.
- Control fields `compound`, `isHidden` — not documented.
- `messageCenter` keyed `"MessageCenter"` with `type`/`compound` fields;
  the device file keys entries by uuid.
- `rooms`/`cats` entries carry only `name` (the document also specifies
  uuid/image/defaultRating/type/color).
- No `lastModified` key at all in the fixture.
- The NFC state map (`codeDate`, `deviceState`, `historyDate`,
  `keyPadAuthType`, `lastid`, `lastuser`, `nfcLearnResult`) is the fork's
  observed assumption [O via F#21], not the v17 document (which documents
  only the reader's config states).

## 5. Deviations, assumed decisions, placeholders

- **`is_writable` reads structure-file flags only** (orchestrator note 2 /
  verification debt 13): it never claims wire behaviour; the wire claim
  lives in F#28. `LoxoneLockedError` raising is the consumer's (B.5/A.9+).
- **`Structure.index` field added** beyond the deliverable list so the
  index is reachable from the parsed object (`structure.index`); the A.2
  placeholder members (`last_modified`, `controls`) and `to_jsonable()`
  keep their names per the A.2 report.
- **`to_jsonable` duality** [deviation worth knowing]: `Structure.to_jsonable()`
  drops `raw`/`index`, but `contract.to_jsonable` treats every dataclass
  uniformly (A.2 design) and therefore serialises the model *including*
  `raw`. Kept as-is (contract frozen for A.8); flagged for A.16/B.29.
- **Credential rule lives in `structure/index.py`** because
  `src/aioloxone/redaction.py` does not exist yet (A.15 territory);
  `CREDENTIAL_STATE_RULES` is data-driven so it can be merged into
  `redaction.py` without touching consumers.
- **`Restrictions` numeric interpretation**: the document enumerates
  "0 = referenced only … 1 = read only … 4/5 external" as *bits* (as the
  WP semantics table and skill reference spell them), so bit1 → value 2,
  bit5 → value 32. No real observation contradicts this (all observed
  controls carry 0) — LC-A.8-1 pins it.
- **`squareMeasure` vs `squareMeasureligh`**: v17 prints
  `squareMeasureligh` (typo, "the unit of area"); device files send
  `squareMeasure` [O]. The parser accepts both.
- `loxone_timestamp`/`LOXONE_EPOCH_SECONDS` went into `firmware.py`
  (time-base helpers had no other home inside the WP's file ownership);
  A.13 may reuse them.
- `docs/contract.md` line 25 updated to point at the delivered model
  (pointer bookkeeping; `contract.py` untouched).
- Room `type`/`color` fields (present in device files) were left untyped
  on `Room` (not in the deliverable list); they stay in `Structure.raw`.

## 6. Out-of-scope findings (not in the diff)

- `contract.to_jsonable` reaches the dataclass branch before the
  `to_jsonable` hook, so any future "lean serialisation" need (corpus,
  diagnostics) must special-case it in the contract (A.16 owner question).
- The fork fixture's IntercomV2 sub-control has **no `uuidAction`**; the
  parser falls back to the file key. Real blocks always carry one [O];
  A.9-A.12 may rely on `uuid_action` being non-empty for real files.
- `aioloxone/__init__.py` still exports only the contract (A.2 ownership;
  this WP exports from submodules per the rule). Re-export decision is
  A.7/A.16's.
- The private device file shows a top-level `modes` section and
  `roomGroups`; neither is typed (floors are B-side later, `modes` belongs
  with A.11 daytimers).

## 7. Notes for dependent packages

- **A.9-A.12**: subclass `Control` in your area module (behaviour only, no
  new `__init__` fields), set `loxone_type`, add to `TYPES`; never edit
  `controls/__init__.py`. `parse_structure` instantiates your class
  (test_registry proves it). States are `name → uuid` strings;
  list-valued states (Tracker) are in `Control.raw` but their uuids are in
  `index.all_uuids`. `is_writable(control, parse_lock(states["jLocked"]
  value))` is the lock gate. The fixture-fiction list above tells you
  which fixture states are guesses, not [D].
- **A.13**: `StatisticInfo` covers v1; `statisticV2` stays in
  `Control.raw` for you; `loxone_timestamp`/`LOXONE_EPOCH_SECONDS` are in
  `structure/firmware.py`.
- **A.15**: merge `structure/index.py`'s `CREDENTIAL_STATE_RULES` +
  `REDACTION` into `redaction.py` when it lands; `redact_value` is the
  single applier.
- **A.16**: `Structure.raw` is included in `contract.to_jsonable` output —
  size the corpus expectations accordingly or special-case the hook.
- **B.3**: `structure.index.all_uuids` is the "uuid belongs to my
  Miniserver" set (superset of command-addressable uuids, fork-coordinator
  parity); `index.state_owner(uuid)` maps a state uuid back to
  `(Control, state_name)` for dispatching.
- **B.5**: `visualised == (type != "")`; sub-controls carry no
  room/category [O] — fall back to the parent's; `is_secured` is the
  secured-command path flag.
- **B.25**: `structure.diff()` + `last_modified` are the dynamic-device
  and stale-entry inputs (`leading_loxone_id` for unique-id judging);
  the library only exposes `last_modified`, caching stays yours.
- **B.26**: unsupported-control snippets render from `Control.raw`.

Live checks needing the owner/volunteer: **F#21** (date half),
**F#28**, **LC-A.8-1** (volunteer project with marked blocks),
**LC-A.8-2**.
