# WP-C.3: Adoption engine

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/C.3-adoption-engine` off `main` |
| Depends on | WP-C.2 merged (and therefore C.1, B.3, B.4) |
| Runs in parallel with | platform WPs, B.25–B.29; must not run with C.2, C.4–C.6 |
| Size | M (≈ 2–2.5 days; R8 §7.1 step 4 is on the critical path) |
| Owner | none |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-C.3 -b wp/C.3-adoption-engine main
cd ~/github/wt/ha-loxone-miniserver-C.3
```

Read first: `AGENTS.md`, `.agents/skills/takeover-migration/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, and in the fork
`docs/rework/research/08-domain-switch-workplan.md` §2.1 (all four sharp
edges), §2.2 (Marketplace pattern), §2.3 "Adoption" steps 1–7 and
"Idempotency", §2.4, §3 (decision A: verbatim ids).

## Goal

When a taken-over `loxone_miniserver` entry sets up, **before** its
platforms are forwarded, every device and entity registry record of the
legacy entry is moved to the new entry and platform, keeping entity_id,
registry id, area, name, icon, labels, aliases, categories, options,
hidden state, user-disabled state, device id, device area, `name_by_user`
and device labels. History and statistics are untouched because entity_ids
do not change. The engine is idempotent and survives a crash at any step.

## Inputs

### Research (R8; core paths are `home-assistant/core` at 2026.11.0b2 = dev `6c90c2b`)

- `EntityRegistry.async_update_entity_platform(entity_id, new_platform, *,
  new_config_entry_id, new_config_subentry_id, new_unique_id, new_device_id)`
  (`core:homeassistant/helpers/entity_registry.py:2309-2340`): entity must
  not be in `entity_sources` (`ValueError`); `new_config_entry_id` mandatory;
  `attr.evolve` keeps every other field (`:2163`); `disabled_by` re-derived
  for `CONFIG_ENTRY`/`DEVICE`/`None` (`_DERIVED_DISABLED_BY`, `:151-169`,
  applied `:2060-2080`), `USER`/`INTEGRATION` kept; **no collision check
  under the new platform** (`:2146-2153`), so pre-check with
  `async_get_entity_id(domain, DOMAIN, uid)` as Marketplace does
  (`core:homeassistant/components/marketplace/migration.py:131-141`).
- `DeviceRegistry.async_update_device(device_id, *, new_config_entry_id,
  new_identifiers, …)` (`core:homeassistant/helpers/device_registry.py:3949-4130`):
  one entry per device; `new_identifiers` replaces the set and raises
  `DeviceIdentifierCollisionError` (`_validate_identifiers`, `:4284`);
  `disabled_by` `CONFIG_ENTRY` → `None` when the target entry is enabled
  (`:3684-3692`); "Can't move device …: it has child devices" (`:3508`,
  `:3577`); use `async_get_device_by_identifier(identifier, config_entry_id)`
  (`:2237`), never `async_get_device` (`:2206-2214`) or the
  `add_/remove_config_entry_id`/`merge_*` arguments (deprecated, 2027.8/9).
- `Store(hass, 1, key)` for the snapshot; registry saves are delayed writes
  (R8 §2.3 "Idempotency").
- Marketplace adoption, `core:homeassistant/components/marketplace/migration.py`
  (`async_adopt_legacy_install`, called first in `async_setup_entry`,
  `marketplace/__init__.py:180`), and its double-boot test
  `core:tests/components/marketplace/test_takeover.py:198-271`.
- TrueNAS CE scaffolding to reuse (snapshot before mutation, reverse map on
  the entry, rollback gate) but **not** its delete-and-recreate core (R8 §2.2).

### Code from earlier WPs

- `takeover/__init__.py` stub `async_adopt_if_needed(hass, entry)` called by
  `entry.py` before `async_forward_entry_setups` (B.3); `takeover/legacy.py`
  (C.1); `data.takeover` written by C.2; `unique_ids.py` (B.5) for the id
  formats; C.1 fixtures and `tests/takeover/conftest.py`.

## Deliverables

1. `takeover/store.py`: `snapshot_key(old_id) =
   f"{DOMAIN}.takeover.{old_id}"`; `async_write_snapshot_once(hass, old_id,
   records)` never overwrites an existing snapshot (R8 §2.3 step 2);
   `async_load_snapshot`. Records are `as_partial_dict`-style dicts of every
   entity and device linked to `old_id` plus the legacy issue ids; **no
   secrets** (no config-entry data).
2. `takeover/adopt.py`:
   - `map_unique_id(variant, uid) -> str`: identity (R8 §3 decision A),
     with a test table over every format in R8 §3.
   - `async_adopt_if_needed(hass, entry) -> AdoptionResult` (replace the
     B.3 stub's body; keep the signature):
     1. **Guard**: no `takeover` or `phase == "done"` → return; legacy entry
        gone → phase done; legacy entry `LOADED` → create issue
        `takeover_blocked` (config_entry_id=new entry) and return without
        adopting.
     2. **Snapshot** (once).
     3. **Devices first**: for each `dr.async_entries_for_config_entry(dev_reg,
        old_id)`: `new_ids = {(DOMAIN, x) for (LEGACY_DOMAIN, x)} | foreign`;
        if any `new_id` already belongs to a device of the new entry, re-point
        the legacy device's entities to it (`async_update_entity(device_id=…)`)
        and remove the legacy device; otherwise
        `async_update_device(dev.id, new_config_entry_id=…, new_identifiers=new_ids)`.
        A device with child devices is reported in the result, not moved.
     4. **Entities**: for each `er.async_entries_for_config_entry(ent_reg,
        old_id)` with `platform == LEGACY_DOMAIN`: pre-check
        `async_get_entity_id(e.domain, DOMAIN, uid_new)`; on a hit apply the
        **conflict rule: the legacy record wins** (remove the fresh
        new-platform duplicate first, typically a `…_2`); then
        `async_update_entity_platform(e.entity_id, DOMAIN,
        new_config_entry_id=…, new_unique_id=uid_new if uid_new != uid else UNDEFINED)`.
     5. **Legacy issues**: `ir.async_delete_issue(hass, LEGACY_DOMAIN, id)` for
        every legacy issue whose id embeds `old_id`, plus `yaml_config_present`
        (fork issue ids: R8 §1.1 "Repair issues" row).
     6. **Persist**: `phase = "adopted"` via `async_update_entry`; create the
        `takeover_review` issue (C.5 fills its content; here create it with
        placeholders from a `scanner` stub) and `takeover_finish` (C.4 owns the
        fix flow; here only the issue).
   - `async_finish_after_platforms(hass, entry)` (called by `entry.py` after
     forwarding; add the one-line call): moved entities that no loaded entity
     claims are recorded as **not continued** in the entry data and listed in
     `takeover_review` (R8 §2.3 step 7; examples: upstream intercom `switch`
     records the new code creates as `button`, YAML sensors); they are **not**
     deleted. Then `phase = "done"`.
3. `strings/en/takeover.json`: issue texts `takeover_blocked`,
   `takeover_review`, `takeover_finish` (title + description with
   placeholders).
4. `takeover/adopt.py` logs at info once per adoption (counts only, no ids of
   people, no credentials).

## Semantics and evidence

| Rule | Tag | Source | Helper |
|---|---|---|---|
| Entity must be unloaded before a platform move | [D] core | `entity_registry.py:2309-2340` | guard + C.2 order |
| No collision check under the new platform → mandatory pre-check | [D] core | `entity_registry.py:2146-2153`; Marketplace `migration.py:131-141` | step 4 |
| Devices before entities so `disabled_by` derives `None` | [D] core | `device_registry.py:3684-3692`; `entity_registry.py:2060-2080` | order |
| Legacy record wins a collision (opposite of Marketplace) | decision | R8 §2.3 conflict rule | step 4 |
| Unique ids verbatim | decision D16 | R8 §3 | `map_unique_id` |
| Child devices cannot be moved; create children only after the move | [D] core | `device_registry.py:3508, 3577, 2910` | step 3 |

## Tests (real `hass`, `hass_storage` + `load_registries=False`)

Per variant (`fork_v5`, `upstream_v4`, `two_miniservers`, each also with
`customise`): boot with the C.1 storage, create the taken-over entry as C.2
would (call the flow, not a hand-made entry, for at least one variant), set
up against `fake_miniserver` serving the same `LoxAPP3.json`, then assert:

- every field of R8 §6's entity and device tables unchanged except
  `platform`, `config_entry_id`, identifiers (and `modified_at`);
- user-disabled stays `user`; `config_entry`-derived becomes `None`;
- device ids unchanged; legacy entry disabled; legacy issues deleted;
- snapshot written once with the pre-takeover content;
- **second boot changes nothing** (compare registries before/after);
- a fresh `…_2` duplicate created before the takeover is removed and the
  legacy entity_id survives;
- a device identifier already claimed → entities re-pointed, legacy device
  removed;
- legacy entry `LOADED` (re-enabled by hand) → no adoption,
  `takeover_blocked` raised;
- "not continued": an upstream intercom `switch` record is listed and kept.
- **Crash test**: patch `er.EntityRegistry.async_update_entity_platform` to
  raise after N calls (the one permitted patch, to simulate a crash), restart
  (new `hass` from the flushed `hass_storage`), assert completion and an
  unchanged snapshot.
- **Non-vacuity proof:** move entities before devices (expect
  `disabled_by=DEVICE` failures), drop the pre-check (expect a duplicate
  index entry test to fail), overwrite the snapshot on re-run, let the fresh
  duplicate win. Record each in the commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: what moves and what stays, prose.
- `docs/decisions/C.3-adoption-order-and-conflicts.md`: device-first order,
  legacy-wins rule, verbatim ids, crash model.

## Out of scope

Finish and rollback flows (C.4), scanner content (C.5), shims (C.6), the
1:1 parity suite (C.7), smartmacherei best effort (1.1).

## Rules

- Do not push, tag, open PRs or post. No contact with the live Miniserver
  or the owner's HA.
- Only public registry APIs; no writes to `.storage` files directly except
  through `Store`.
- Commits `feat(takeover): …`, `test(takeover): …`, bodies cite R8 and core
  paths; end with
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
uv run python scripts/check_coverage.py
L=~/github/aioloxone/src; D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q
```

## Report

README §4.8, plus: counts moved per variant, any core behaviour that
differed from R8 §2.1 (with the exact log line), the "not continued" list
per variant, and whether the 2026.10-format fixture adopted cleanly.
