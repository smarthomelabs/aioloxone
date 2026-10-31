# WP-C.4: Finish, rollback, "Miniserver replaced", duplicate-uuid guard

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/C.4-finish-rollback-rekey` off `main` |
| Depends on | WP-C.3 (adoption), WP-B.29 (`repairs.py` with the fix-flow registry), both merged |
| Runs in parallel with | C.5, C.9 (file-disjoint); must not run with C.6 at the same time only if both edit `takeover/shims.py` (C.4 calls its API, C.6 implements it; see below) |
| Size | M (≈ 2 days) |
| Owner | none |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-C.4 -b wp/C.4-finish-rollback-rekey main
cd ~/github/wt/ha-loxone-miniserver-C.4
```

Read first: `AGENTS.md`, `.agents/skills/takeover-migration/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`; in the fork
`docs/rework/research/08-domain-switch-workplan.md` §2.1 ("Old entries when
the old code is uninstalled", "Disabling vs removing"), §2.5, §3 (the two
guards), §7.2 R2/R4; R6 §6.5.

## Goal

1. **Finish**: a fixable issue `takeover_finish` whose fix flow removes the
   disabled legacy entry (nothing is linked to it any more), optionally
   deletes the snapshot after a second confirmation, and tells the user to
   uninstall the old integration.
2. **Rollback**: a fixable issue `takeover_rollback`, offered only while the
   legacy entry exists **and** its code is installed, that restores the exact
   pre-takeover registries.
3. **Miniserver replaced**: a reconfigure path that re-keys the hub when the
   connected serial differs from the entry's unique id (R8 §3 guard 2).
4. **Duplicate uuid across Miniservers**: an entity whose
   `(domain, loxone_miniserver, uid)` is registered to another config entry
   is skipped and the issue `duplicate_uuid_across_miniservers` is raised
   (R8 §3 guard 1, copied Loxone projects).

## Inputs

### Research and core behaviour

- R8 §2.5 rollback order, exactly:
  1. remove the `loxone.*` service aliases and legacy event listeners
     (otherwise the old integration's `has_service` guard, fork
     `custom_components/loxone/__init__.py:301`, keeps our aliases and its
     own services never register);
  2. `async_set_disabled_by(new_id, USER)` (unloads; entities leave
     `entity_sources`);
  3. devices back: `new_identifiers={(LEGACY_DOMAIN, x)}`,
     `new_config_entry_id=old_id`;
  4. entities back: `async_update_entity_platform(eid, "loxone",
     new_config_entry_id=old_id, new_unique_id=snapshot_uid if changed)`;
  5. `async_set_disabled_by(old_id, None)`;
  6. `async_remove(new_id)` (removes only entities new since the takeover).
- Gate: `loader.async_get_integration(hass, "loxone")` succeeds
  (TrueNAS `async_legacy_code_installed()` probe, R8 §2.2).
- Removing an entry deletes still-linked records
  (`core:homeassistant/config_entries.py:2421-2437`, `_async_clean_up`);
  after the move nothing is linked, so finish is safe.
- A diagnostic button cannot host rollback (it would belong to the entry
  being rolled back): use a repair fix flow (R8 §2.5).
- R8 §3 "Miniserver replaced": rewrite the hub identifier
  `(DOMAIN, old_serial)` → `(DOMAIN, new_serial)` and the three diagnostic
  unique ids `<serial>-loxone_keep_alive_sensor_uuid`,
  `<serial>-loxone_software_version_uuid`,
  `<serial>-loxone_traffic_inbound/outbound` with
  `async_update_entity(new_unique_id=…)`; update the entry unique id.

### Code from earlier WPs

- `takeover/store.py`, `takeover/adopt.py` (C.3), `repairs.py` fix-flow
  registry keyed by issue-id prefix (B.29), `config_flow.py` reconfigure
  step (B.4), `unique_ids.py` (B.5: serial-prefixed diagnostic ids),
  `entity.py` creation path with the duplicate-uuid hook (B.5 left a stub).
- `takeover/shims.py`: C.6 implements `async_remove_legacy_aliases(hass)` and
  `async_remove_legacy_event_bridge(hass, entry)`. If C.6 is not merged yet,
  create the two functions as no-ops in `takeover/shims.py` here (C.6
  replaces the bodies; keep the signatures).

## Deliverables

1. `takeover/repairs.py`, registered with B.29's registry for the prefixes
   `takeover_finish_` and `takeover_rollback_` (issue ids embed the new
   entry id):
   - `TakeoverFinishFlow` (`RepairsFlow`): step `confirm`, then `delete_snapshot`
     (second confirmation, default keep), then the final "uninstall the old
     integration in Settings → Marketplace" message; calls
     `hass.config_entries.async_remove(old_id)`; sets
     `data.takeover.phase = "finished"`.
   - `TakeoverRollbackFlow`: step `confirm` lists counts; performs the six
     steps above from the snapshot; idempotent on retry (each step a function
     of current registry state); finishes with the old entry loaded.
2. `takeover/rollback.py`: `async_rollback(hass, new_entry, snapshot)` holding
   the algorithm, separate from the flow for testability. Before step 5
   (re-enabling the legacy entry) set `data.takeover.phase = "rollback"` on
   the new entry: the fork bridge 1.2.0 (C.8) refuses to set up a legacy
   entry that a `loxone_miniserver` entry has taken over unless that phase
   is `"rollback"`. Keep the exact string; C.8 matches it.
3. Issue lifecycle (in `takeover/adopt.py` or `takeover/issues.py`):
   `takeover_finish` exists while `phase == "done"` and the legacy entry
   exists; `takeover_rollback` exists while the legacy entry exists and the
   code probe succeeds; both pass `config_entry_id=` and are refreshed with
   `ir.async_refresh_issues` on setup.
4. Reconfigure "Miniserver replaced" in `config_flow.py` (B.4's reconfigure
   step): when the probed serial differs, show a `replaced_confirm` step
   instead of aborting `unique_id_mismatch`, then re-key as above. Keep the
   mismatch abort for reauth.
5. Duplicate-uuid guard in the entity-creation path (B.5 hook): skip, raise
   `duplicate_uuid_across_miniservers` (config_entry_id=…) with the control
   name and the other entry's title as placeholders; log once at warning.
6. `strings/en/takeover.json` and `strings/en/config_reconfigure.json`
   fragments for every new step and issue.

## Semantics and evidence

| Rule | Tag | Source |
|---|---|---|
| Rollback order (aliases first, then disable new, devices, entities, enable old, remove new) | [D] core + design | R8 §2.5 |
| Rollback only while legacy code is installed | design | R8 §2.5, R6 §6.5 |
| Removing a legacy entry after the move deletes nothing user-visible | [D] core | `config_entries.py:2421-2437` |
| Unique ids belong to the project, the serial to the hardware | [O]/design | R8 §3 table |

## Tests (real `hass`, C.1 fixtures)

- Finish: after adoption the issue exists; running the fix flow removes the
  legacy entry, every moved entity and device still exists with the same
  ids, the snapshot is kept unless the second step says delete.
- Rollback round trip per variant: registries equal the C.1 fixture except
  `modified_at` (compare full dicts); the legacy entry loads with the fork
  code present in `custom_components/loxone` of the test config (copy the
  fork at `d266d8e` into a tmp `custom_components` via `hass.config.config_dir`
  fixture, or a minimal stub integration with domain `loxone` that registers
  `event_websocket_command` with the same `has_service` guard); aliases are
  removed **before** the old services register (assert
  `hass.services.has_service("loxone", "event_websocket_command")` is
  served by the legacy handler, not ours).
- Rollback not offered when `async_get_integration("loxone")` raises
  `IntegrationNotFound`.
- Rollback crash halfway, rerun → completes.
- Replaced Miniserver: fake serial changes; reconfigure → re-key; hub
  device id unchanged; the three diagnostic unique ids carry the new serial;
  entity_ids unchanged.
- Duplicate uuid: two entries serving fixtures that share one uuid (C.1
  `two_miniservers`) → the second entry skips that entity and raises the
  issue; the first entry's entity is untouched.
- **Non-vacuity proof:** remove aliases after re-enabling the old entry;
  move entities back before devices; abort on any serial mismatch in
  reconfigure; let the duplicate through. Each must fail named tests.

## Documentation

- `CHANGELOG.md` `## Unreleased` (finish, rollback, replaced Miniserver,
  duplicate uuid), prose.
- `docs/decisions/C.4-rollback.md`.
- Hand C.9 the user-facing wording (put it in the ADR's last section).

## Out of scope

Scanner (C.5), alias implementation (C.6), the full e2e matrix (C.7),
rebuilding from `deleted_entities` (stretch for 1.1, R8 §7.2 R2).

## Rules

- Do not push, tag, open PRs or post. No live Miniserver or owner HA.
- Commits `feat(takeover): …`, `feat(config_flow): …`, `test(…)`; end with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```

## Verification

```
uv sync --locked
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_strings.py --check
uv run python scripts/check_coverage.py      # config_flow.py stays at 100 %
L=~/github/aioloxone/src; D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q
```

## Report

README §4.8, plus: the registry diff after a rollback (should be empty
except `modified_at`), whether the legacy stub or the real fork code was
used in the rollback test and why, and the exact repair texts.
