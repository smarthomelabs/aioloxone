# Research 08: Work plan for the switch to `loxone_miniserver`

Date: 2026-10-31. Scope: the concrete engineering plan for moving existing
`loxone` installs (upstream JoDehli v4, this fork's v5, smartmacherei 1.8.x)
to the new integration "Loxone Miniserver" (domain `loxone_miniserver`,
library `aioloxone`). Builds on the proposal §1, §7, §8 and R6 §6.

**Sources checked, read-only:**

- HA core `dev` at `6c90c2b` (2026-10-30, version 2026.12.0.dev0) and tag
  `2026.11.0b2`, the newest 2026.11 tag; 2026.11.0 has not shipped yet. The
  registry, loader and config-entry code quoted here is identical in both
  (diffed).
- This fork at `73750aa` and `upstream/master` at `e2a8b20` (2026-10-31).
- `smartmacherei/Loxone-Integration` 1.8.4.
- `kayl-codes/homeassistant-truenas` at `9f88061`.
- `hacs/documentation` at `4f06a5b`.
- PyPI and GitHub name lookups on 2026-10-31.

File paths into HA core are given as `core:<path>`.

---

## 0. Summary

- **The registry move is feasible on HA 2026.11 with public APIs.**
  `EntityRegistry.async_update_entity_platform` and
  `DeviceRegistry.async_update_device(new_config_entry_id=…, new_identifiers=…)`
  keep everything that matters to users: entity_id, the registry `id`, area,
  name, icon, labels, aliases, categories, options (voice exposure, unit
  overrides), hidden/disabled-by-user state, device_id, device area,
  `name_by_user` and device labels. Statistics and history are keyed by
  entity_id and are never touched.
- **Four sharp edges in core must be coded around:**
  1. A platform move does **not** check for a unique_id collision under the
     new platform.
  2. `disabled_by` is now *derived*, so the order of the device and entity
     moves matters.
  3. A device that has child devices cannot be moved.
  4. `async_get_device()` and the `add_/remove_config_entry_id` arguments are
     deprecated (errors for core, warnings for custom integrations, removal
     in 2027.8).
- **Keep unique_ids verbatim** under the new platform; do not prefix them
  with the serial (§3). The decisive argument: Loxone UUIDs belong to the
  *project*, but the serial belongs to the *hardware*. Swapping a Miniserver
  (Gen 1 → Gen 2) would orphan every entity if the ids carried the serial.
- **Neither upstream nor the fork has device triggers,** so the feared
  `domain: loxone` device-trigger breakage does not exist. What breaks:
  - `loxone.*` service calls;
  - `loxone_event`, `loxone_nfc_auth`, and the user-fired `loxone_send` and
    `loxone_send_secured` events;
  - templates using `integration_entities('loxone')`;
  - the auto-groups `group.loxone_*`, if the new project drops them;
  - `logger:` keys.
- **Marketplace:** core's Marketplace refuses to install a repository whose
  domain an installed repository already owns
  (`core:homeassistant/components/marketplace/repositories/integration.py:172-188`,
  error `integration_owned`). That confirms the claim the proposal could not
  verify. The `replaced_by` loader hook is core-only. Admission to
  `hacs/default` takes months, so the beta and the 1.0 ship as a custom
  repository first.
- **Effort for the domain switch: 13–17 working days (2.5–3.5 weeks).** That
  is about a week more than the proposal's "1–1.5 weeks" for phase 3. The
  difference is the shims, the automation scan, the bridge release and the
  tests at Marketplace quality (§7).

---

## 1. Inventory: what is keyed on `loxone` or on the folder name

Search: `rg` over `custom_components/loxone` (without `pyloxone_api/`
unless noted), `tests/`, CI, docs and root files. The column "Change" means:

- **M** mechanical: rename with the domain constant;
- **D** needs a design decision;
- **T** relevant to the takeover.

### 1.1 Integration code

| What | Where (file:line) | Embeds the domain? | Change |
|---|---|---|---|
| `DOMAIN = "loxone"` | `const.py:53` | — | M (`loxone_miniserver`), plus a new `LEGACY_DOMAIN = "loxone"` for the takeover |
| Folder `custom_components/loxone`, manifest `"domain"`, `"name": "PyLoxone"`, `"loggers": ["custom_components.loxone"]` | `manifest.json:2,3,16` | yes | M; the loggers become `custom_components.loxone_miniserver` and `aioloxone` |
| Config flow `domain=DOMAIN`, `VERSION = 5`, `MINOR_VERSION = 1` | `config_flow.py:301,304-305` | yes | D: the new project starts at `VERSION = 1`; the legacy versions only matter in the takeover reader |
| Domain services `event_websocket_command`, `event_secured_websocket_command`, `sync_areas`, `reload` | `__init__.py:301-351` (`has_service` guard at 301) | service domain | **D/T**: shim (§4) |
| Removal of the domain services when the last entry unloads | `__init__.py:227-232` | yes | M |
| Entity services `enable_sun_automation`, `disable_sun_automation`, `quick_shade` (cover platform, registered under the integration domain) | `cover.py:189-203`, `const.py:168-170` | service domain | **D/T**: shim |
| Upstream-only service `loxone.refresh_token` | upstream `__init__.py:341` | service domain | T: scan only, no alias |
| Bus event `loxone_event` (every state value, plus `entry_id`) | `const.py:47`, `coordinator.py:288`; listeners in `scene.py:127`, `sensor.py:1761,1801`, `__init__.py:1350` | event type | **D/T**: the new project should not keep an unfiltered firehose; legacy alias opt-in (§4) |
| Bus event `loxone_nfc_auth` | `const.py:52`, `sensor.py:782` | event type | D/T |
| User-fired command events `loxone_send` / `loxone_send_secured` (documented, README:324) | `const.py:56-57`, listeners `__init__.py:1149-1150`, internal fires `__init__.py:1484-1486`, `scene.py:153` | event type | **T**: a legacy listener in the shim; the new code sends directly instead of through the bus |
| Dispatcher signals `loxone_{entry}_{uuid}`, `loxone_message_{entry}`, `…_demand`, `loxone_connected_{entry}` | `const.py:92,107,121`, `coordinator.py:35` | prefix only | M (internal) |
| Device identifiers `(DOMAIN, uuidAction)` per control, `(DOMAIN, serial)` for the Miniserver | `helpers.py:224`, `miniserver.py:135`, `__init__.py:981` | **yes** | **T**: rewritten to `(loxone_miniserver, …)` during the takeover (§2.3) |
| Registry lookups by platform (`async_get_entity_id(…, DOMAIN, …)`, `platform == DOMAIN`) | `intercom.py:148,154`, `binary_sensor.py:256`, `__init__.py:274,373,1205,1235` | yes | M |
| State attribute `"platform": "loxone"`, and the group scan filtering on it | `__init__.py:1325,580`, `select.py:387`, `number.py:166`, `switch.py:271,386` | value | D: drop it (the registry already knows the platform); the scanner (§4.3) reports templates that read it |
| Auto-groups `group.loxone_group`, `group.loxone_analog`, … (12 object_ids, opt-in option `generate_groups`) | `__init__.py:551-565`, created by `create_loxone_groups` | **entity_id** | **D**: if the new project drops them, those entity_ids break in dashboards and automations. Keep them, or list their references in the repair issue. |
| Repair issues `yaml_config_present`, `auth_failed_<entry>`, `unsupported_firmware_<entry>`, intercom `…_<entry>`, message-center `…_<entry>_<uuid>` | `__init__.py:409-418,721-786`, `intercom.py:126,164`, `sensor.py:487,2099-2188` | issue domain | M; **T**: delete the legacy ones on takeover (Marketplace pattern, §2.3 step 5) |
| Issue translation keys `loxone_status`, `loxone_device_status` | `sensor.py:2120`, `translations/*.json:113-117,187-191` | key | M |
| `hass.data[DOMAIN]` (auth-failure counter) | `__init__.py:635-691` | yes | M |
| Diagnostics `"domain": DOMAIN`; system health iterates `async_entries(DOMAIN)` | `diagnostics.py:102`, `system_health.py:33` | yes | M |
| Background task names `loxone-send-*`, `loxone-session` | `__init__.py:1128,1161,1493` | cosmetic | M |
| Config-entry attributes `loxone_via`, `loxone_via_device_id` | `helpers.py:140-141` | cosmetic | M (use `runtime_data` in the new code) |
| YAML platform `sensor: - platform: loxone` (`LoxoneCustomSensor`, unique_id `<uuid>-<name>`, **no config entry**) | `sensor.py:92,950,1197` | platform key | **D/T**: not carried over; listed in the repair issue (§2.4) |
| Token request client info `…/edfc5f9a-…/pyloxone_api` | `pyloxone_api/connection.py:2219-2221` | client id | **D**: `aioloxone` gets its own client UUID and info. Do **not** copy the old token; get a fresh one with the copied credentials (§2.2). |
| Library logger `pyloxone_api` | `pyloxone_api/__main__.py:49` | logger | M |

**Do unique_ids or entity_ids embed the domain?** No unique_id contains the
domain string. Only the three Miniserver diagnostics contain the *word*
`loxone` (`<serial>-loxone_keep_alive_sensor_uuid`,
`-loxone_software_version_uuid` and `-loxone_traffic_{inbound,outbound}`, at
`sensor.py:1243,1289,1333`). That is a literal, not the domain, so it stays
as it is. No entity_id is generated from the domain. Entity ids come from the
device name plus the entity name (`has_entity_name`). The only exception is
the auto-groups (`group.loxone_*`), which are object_ids chosen by the code.

### 1.2 Tests, CI, packaging, docs

| What | Where | Change |
|---|---|---|
| 67 test files import `custom_components.loxone`; 20 use `DOMAIN` | `tests/` | M (in the new repository the tests are rewritten anyway) |
| `tests/snapshots/entity_names.json` (110 entities: domain, entity_id, unique_id, names) | snapshot | **T**: the 1:1 mapping test input (§6) |
| Coverage path | `pytest.ini:14` | M |
| Per-file lint ignores for `pyloxone_api` | `ruff.toml:30,38` | M (moves to the `aioloxone` repo) |
| CI reads `custom_components/loxone/{manifest.json,services.yaml,translations}`; README check for `loxone.<service>` | `.github/workflows/ci.yaml:92-113,158-159,190`, `release.yaml:30` | M |
| HACS action `hacs/action@22.5.0` | `validate.yaml:17` | M |
| `hacs.json`: `"name": "PyLoxone"`, `"country": "DE"`, `"homeassistant": "2026.7.0"` | `hacs.json` | D: the name becomes "Loxone Miniserver". Drop `country` (Loxone is not a single-country product; HACS uses `country` to filter). The minimum becomes `2026.11.0`. |
| `brand/` folder | **absent** | new: `custom_components/loxone_miniserver/brand/icon.png` (+ `logo.png`, `dark_*`, `@2x`); core serves `brand/` from custom integrations (`core:homeassistant/components/brands/__init__.py:137-155`, allowed names in `brands/const.py:27-36`) |
| CLI wrapper | `scripts/pyloxone-cli` | moves to `aioloxone` as a console script |
| README: 86 lines mention Loxone, 18 `loxone.<service>` examples, `logger:` example with `custom_components.loxone` (378-386), `recorder: exclude: event_types: [loxone_event]` (424-431) | `README.md` | D: that recorder exclusion only works while the event type stays `loxone_event`, which matters for the shim (§4.2) |

---

## 2. The takeover, checked against HA core

### 2.1 Core APIs and their exact behaviour (2026.11.0b2 = dev)

**`EntityRegistry.async_update_entity_platform(entity_id, new_platform, *, new_config_entry_id, new_config_subentry_id, new_unique_id, new_device_id)`**
(`core:homeassistant/helpers/entity_registry.py:2309-2340`)

- **Precondition 1:** the entity must not be loaded:
  `if entity_id in entity_sources(hass): raise ValueError`. An entity leaves
  `entity_sources` when it is removed from its platform (`entity.py:1644`),
  so the old entry must be unloaded. The old entry also counts as unloaded
  when its code is gone and it never loaded.
- **Precondition 2:** `new_config_entry_id` is mandatory if the entity has a
  config entry.
- **Fields it changes:** only `platform`, `config_entry_id`,
  `config_subentry_id`, optionally `unique_id` (which also sets
  `previous_unique_id`) and `device_id`.
- **Fields that survive:** entity_id, `id`, area, name, icon, aliases,
  labels, categories, options, hidden_by and created_at. They survive because
  it is an `attr.evolve` of the same record (`:2163`).
- **`disabled_by`:** re-derived when the config entry changes and the old
  value is `CONFIG_ENTRY`, `DEVICE` or `None`
  (`_DERIVED_DISABLED_BY`, `:151-169`, applied at `:2060-2080`). `USER` and
  `INTEGRATION` are kept.
- **Pitfall:** there is **no collision check under the new platform.** The
  unique_id check at `:2146-2153` looks up `(old.domain, old.platform,
  new_unique_id)` and only runs when `new_unique_id` is given. So the caller
  must check `async_get_entity_id(domain, "loxone_miniserver", uid)` first,
  exactly as Marketplace does (`migration.py:131-141`).

**`DeviceRegistry.async_update_device(device_id, *, new_config_entry_id, new_identifiers, …)`**
(`core:homeassistant/helpers/device_registry.py:3949-4130`)

- 2026.11 models **one config entry per device.**
  - `new_config_entry_id` moves the device.
  - `add_config_entry_id`, `remove_config_entry_id`, `merge_identifiers`
    and `merge_connections` are deprecated. They log for custom
    integrations, raise for core, and break in 2027.8/2027.9.
- **`new_identifiers`** replaces the full set. It is validated per target
  entry and raises `DeviceIdentifierCollisionError` on a clash (`_validate_identifiers`, `:4284`).
- **Moving into a disabled or enabled entry** re-derives `disabled_by`:
  `CONFIG_ENTRY` → `None` when the target entry is enabled (`:3684-3692`).
- **"Can't move device …: it has child devices"** (`:3508`, `:3577`). Fork
  devices are plain devices linked with `via_device_id`, so they move.
  A *new* integration that wants child devices should create them **after**
  the move: `async_get_or_create_child` converts an existing main device into
  a child "preserving its id" (`:2910`).
- **Lookups:** `async_get_device()` now reports an error (`:2206-2214`), so
  use `async_get_device_by_identifier(identifier, config_entry_id)`
  (`:2237`).

**Statistics and history.** The recorder only reacts to an entity_id change
(`core:homeassistant/components/recorder/entity_registry.py:24-44`).
`statistics_meta.statistic_id` is the entity_id with source `recorder`. A
platform move changes no entity_id, so long-term statistics, states, the
energy dashboard and every entity_id reference are untouched.

One residual risk: if the new integration reports a different
`unit_of_measurement` or `state_class` for the same entity_id, the sensor
statistics validator raises "units changed / state class removed" issues.
That is not data loss, but the takeover tests must pin unit, state class and
device class (§6).

**Old entries when the old code is uninstalled.**

- `ConfigEntries.async_initialize` loads every stored entry without checking
  whether its integration exists (`core:config_entries.py:2455-2531`). So
  `async_entries("loxone")` always returns them. Their state is
  `NOT_LOADED`, and `async_unload`/`async_remove` handle `IntegrationNotFound`
  gracefully (`:1129-1137,1225-1233`).
- Bootstrap only sets up domains with **enabled** entries
  (`async_domains(include_disabled=False)`, `:2290-2301`; `bootstrap.py:754`).
  So:
  - **A disabled `loxone` entry with no code installed is silent.** TrueNAS
    still saw a "Unable to get manifest" log line (their #201).
  - **An enabled one** produces the fixable repair
    `homeassistant.integration_not_found.loxone` (`core:setup.py:285-300`).
    Its "Remove previous configurations" button calls
    `async_remove` → `_async_clean_up`, which deletes every registry entry
    still linked to that entry (`config_entries.py:2421-2437`). **This is
    the main way users lose their customisations** if they uninstall first
    and take over later (risk R2 in §7). The deleted records sit in
    `deleted_entities`, orphaned, for 30 days (`ORPHANED_ENTITY_KEEP_SECONDS`).

**Disabling vs removing the old entry.**

- `async_set_disabled_by(old_id, USER)` unloads the entry and re-derives
  `disabled_by=CONFIG_ENTRY` on its entities and devices
  (`config_entries.py:2696-2731`).
- Removing it deletes whatever is still linked.
- So the order is **disable → move → (later, on user request) remove.**
  After the move nothing is linked any more, so removal is harmless.

**Discovery card from the bridge.**

- Both `import` and `integration_discovery` are in `DISCOVERY_SOURCES`
  (`config_entries.py:199-213`), so either shows a "Discovered" card with an
  Ignore button.
- **Use `SOURCE_INTEGRATION_DISCOVERY`** through
  `homeassistant.helpers.discovery_flow.async_create_flow(hass,
  "loxone_miniserver", {"source": "integration_discovery"}, data)`. It
  queues until HA has started and de-duplicates matching flows
  (`discovery_flow.py:38-82`). `import` is meant for YAML import and gets
  special pending-import tracking (`config_entries.py:1671`).
- Starting a flow loads only the handler's `config_flow` platform, not the
  component (`_load_integration`, `config_entries.py:4423-4445`).
- A custom integration with no entries is never set up at boot. So the *new*
  integration cannot raise the card by itself: the card needs the bridge
  release or the user's own "Add integration".

### 2.2 Reusable pattern from `marketplace/migration.py`

Read in full (561 lines). The loader hands the config entry over
(`MIGRATED_CUSTOM_INTEGRATIONS`, `core:loader.py:130-191`,
`config_entries.py:2466-2510`), which is **core-only**, a hard-coded dict.
What carries over to a custom-to-custom move is
`async_adopt_legacy_install`, which is called first in `async_setup_entry`,
before the platforms are forwarded (`marketplace/__init__.py:180`):

1. Collect the entities with `platform == legacy`, the devices with any
   legacy identifier, and the legacy repair issues.
2. Entities:
   - if `async_get_entity_id(domain, NEW, uid)` already exists, remove the
     legacy one;
   - otherwise `async_update_entity_platform(entity_id, NEW, new_config_entry_id=…)`.
3. Devices: rewrite the identifiers to `(NEW, id)` and keep the foreign
   ones. If another device of the entry already claims an identifier,
   re-point the entities with `async_update_entity(device_id=existing.id)`
   and remove the legacy device.
4. `ir.async_delete_issue(hass, LEGACY, issue_id)` for every legacy issue.
5. Idempotent by construction: the second run finds nothing with the legacy
   platform. Their end-to-end test boots twice and asserts the second boot
   changes nothing (`tests/components/marketplace/test_takeover.py:198-271`).

Our case differs in one point: entities and devices change **config entry**,
not only platform. That makes the move order and `disabled_by` matter (§2.3).

**TrueNAS CE (`truenas` → `truenas_ce`, `custom_components/truenas_ce/migration.py`,
712 lines)** works differently:

- It **removes** the legacy entities, lets the new platform create fresh
  ones, renames them back to the freed entity_ids, and restores only name,
  icon, area, user-disabled state and the device area/name.
- That loses the registry `id` (which UI device actions reference), labels,
  aliases, categories, options and voice exposure.
- **Reuse its scaffolding, not its core:**
  - the safety snapshot in `.storage` written *before* any mutation;
  - the reverse map persisted on the new entry;
  - `async_legacy_code_installed()` (an `IntegrationNotFound` probe) as the
    gate for rollback;
  - rollback ordering: remove the new entry, re-enable the legacy entry,
    remap.
- **Use the Marketplace platform move for the core of it.**

### 2.3 Takeover algorithm for `loxone_miniserver`

**Detect and classify** (`takeover/legacy.py`) every entry from
`hass.config_entries.async_entries("loxone")`:

| Variant | Recognised by | Credentials | Serial |
|---|---|---|---|
| Fork v5 (alxzndr ≥ 0.10) | `version == 5` | `data[host, port, username, password, verify_ssl]` | `entry.unique_id` |
| Upstream v4 (JoDehli 0.10.x, SchemaConfigFlow) | `version == 4`, `data == {}` | `options[host, port, username, password, …]` | device `(loxone, serial)` of the entry, else read when connecting |
| Older upstream v1–v3 | `version < 4` | `options` | as v4 |
| smartmacherei 1.8.x | `version == 4` and options with `udp_port` / `auto_configure_udp`, or entities `…-udp_status`, `…-ha_connected` | `options` | device `(loxone, serial)` |

smartmacherei groups devices by hardware (`helpers.py:25-45` there:
identifiers are `dev_key` values, not control uuids), and its UDP entities
have no counterpart. **For 1.0, refuse with a clear message.** A best-effort
mode (move the matching control entities, let new devices be created, copy
the device area onto the entity when the entity has none) can follow in 1.1.

**Config flow** (`config_flow.py`):

- **`user`:** a menu with "Set up a Miniserver" and "Take over existing
  Loxone configuration". The second is shown only when legacy entries
  exist.
- **`takeover_select`:** pick the legacy entry (title, host, variant).
- **`takeover_confirm`:**
  - copy the credentials;
  - connect with `aioloxone` to validate them and read the serial (on
    failure, show the credentials form pre-filled);
  - `async_set_unique_id(serial)`, abort if already configured. A fresh
    `loxone_miniserver` entry for the same serial gets a separate
    "merge into existing entry" path; see the conflict rule below.
  - Warn about services, events and device triggers. Show a count from a
    dry run of the scanner (§4.3).
  - Then call `async_set_disabled_by(old_id, ConfigEntryDisabler.USER)` and
    `async_create_entry(data={…credentials…, "takeover": {"legacy_entry_id": old_id, "variant": "v5"}})`.
  - Do **not** copy the token (`token`, `hash_alg`, `valid_until`,
    `unsecure_password`): a token is issued to a client UUID, and
    `aioloxone` uses its own.
- **`integration_discovery`** (from the bridge): `data={"legacy_entry_id":
  …}`, with `title_placeholders` set to the Miniserver name, and then the
  same confirm step.

**Adoption** (`takeover/adopt.py`), called at the top of `async_setup_entry`
before `async_forward_entry_setups`:

1. **Guard.**
   - If `data["takeover"]` is missing, or `phase == "done"`, return.
   - If the legacy entry no longer exists, mark the phase done and return.
   - If the legacy entry is `LOADED` (the user re-enabled it), do not
     adopt. Raise the issue `takeover_blocked` and continue setup without
     adopting.
2. **Snapshot.** Unless `.storage/loxone_miniserver.takeover.<old_id>`
   already exists, write it with `Store(hass, 1, key)`. It holds the
   `as_partial_dict`-style record of every entity and device linked to
   `old_id`, plus the legacy issue ids. It holds no secrets. Never
   overwrite it: a re-run must keep the *original* pre-takeover snapshot.
3. **Devices first.** For each `dr.async_entries_for_config_entry(dev_reg,
   old_id)`:
   - compute `new_ids = {(NEW, x) for (LEGACY, x)} | foreign`;
   - if `async_get_device_by_identifier(i, new_entry_id)` already exists
     for any `i` in `new_ids`, re-point the entities to it and remove the
     legacy device (Marketplace rule);
   - otherwise `async_update_device(dev.id, new_config_entry_id=new_entry_id,
     new_identifiers=new_ids)`.

   Doing the devices first re-derives the device `disabled_by` from
   `CONFIG_ENTRY` to `None`. The entities moved next then derive `None` too,
   instead of `DEVICE`.
4. **Entities.** For each `er.async_entries_for_config_entry(ent_reg,
   old_id)` with `platform == "loxone"`:
   - `uid_new = map_unique_id(variant, uid)`: the identity mapping (§3);
   - if `ent_reg.async_get_entity_id(e.domain, NEW, uid_new)` exists,
     apply the conflict rule;
   - otherwise `async_update_entity_platform(e.entity_id, NEW,
     new_config_entry_id=new_entry_id, new_unique_id=uid_new if uid_new !=
     uid else UNDEFINED)`.

   **Conflict rule:** the *legacy* record wins (it carries the history and
   the user's customisations). Remove the fresh new-platform duplicate
   first; it was typically created as `…_2` by a user who added the new
   integration before taking over. This is the opposite of Marketplace,
   which keeps its own.
5. **Legacy issues.** `ir.async_delete_issue(hass, "loxone", id)` for every
   issue in the old domain whose id embeds `old_id`, plus
   `yaml_config_present`.
6. **Persist.** Set `data["takeover"]["phase"] = "adopted"` with
   `async_update_entry`, and create the issues `takeover_review` (§4.3) and
   `takeover_finish` (§2.5).
7. **After the platforms are forwarded:**
   - moved entities that no live entity claims are reported as "not
     continued" in `takeover_review`. Examples: upstream intercom `switch`
     entries the new code creates as `button`, or YAML sensors. They are
     **not** deleted; the user decides.
   - set `phase = "done"`.

**Idempotency.** Every step is a function of the current registry state, so
a crash between steps is repaired by the next setup. Registry and
config-entry saves are delayed writes, so after a crash the disk can hold
the pre-move state while the new entry exists. The next boot simply moves
again.

### 2.4 What is deliberately not carried over

- **YAML `platform: loxone` sensors** (no config entry, so not covered by
  `async_entries_for_config_entry`).
- **Old-style auto-groups** (not in the registry).
- **smartmacherei UDP and hardware entities.**
- **`logger:` keys.**

The review issue lists every one of them.

### 2.5 Finishing and rollback

**`takeover_finish`** is a fixable issue, shown when `phase == "done"` and
the legacy entry still exists. Its fix flow:

- removes the disabled legacy entry with
  `hass.config_entries.async_remove(old_id)`, which is safe because nothing
  is linked to it any more;
- deletes the snapshot after a second confirmation;
- tells the user to uninstall the old integration in the Marketplace.

**`takeover_rollback`** is a fix flow offered while the legacy entry exists
**and** `loader.async_get_integration(hass, "loxone")` succeeds. A diagnostic
button would not do: it would be an entity of the entry being rolled back.
The steps, in order:

1. Remove the `loxone.*` service aliases and the legacy event listeners
   (§4). Otherwise the old integration's own
   `if not hass.services.has_service(...)` guard
   (fork `__init__.py:301`, upstream `__init__.py:341,359`) keeps our
   aliases and the old services never register.
2. `async_set_disabled_by(new_id, USER)`: this unloads the new entry, and
   its entities leave `entity_sources`.
3. From the snapshot, move the devices back:
   `new_identifiers={(LEGACY, x)}`, `new_config_entry_id=old_id`.
4. Then move the entities back:
   `async_update_entity_platform(eid, "loxone", new_config_entry_id=old_id,
   new_unique_id=snapshot_uid if changed)`.
5. `async_set_disabled_by(old_id, None)`. The old entry loads and re-derives
   `disabled_by`.
6. `async_remove(new_id)`, which now only removes entities that are new
   since the takeover.

Entity ids never changed, so history is continuous both ways. Once the
legacy entry has been removed, the only way back is the HA backup (as in
R6 §6.5).

### 2.6 Bridge release (fork 1.2.0, feature-frozen, no data changes)

1. **A non-fixable issue `moved_to_loxone_miniserver`** that links the
   migration guide. It is created in `async_setup_entry` of every loaded
   entry.
2. **The discovery card.** If `async_get_integration(hass,
   "loxone_miniserver")` succeeds, call `discovery_flow.async_create_flow(…,
   {"source": "integration_discovery"}, {"legacy_entry_id": entry.entry_id})`.
   Catch `IntegrationNotFound` so nothing happens when the new integration
   is not installed.
3. **Refuse to set up an entry that was taken over:** when a
   `loxone_miniserver` entry has `data.takeover.legacy_entry_id ==
   entry.entry_id` and `phase != rollback`, raise `ConfigEntryError` with a
   translated message. Without this, a user who re-enables the old entry by
   hand gets every entity re-created as `…_2` and a second websocket session
   to the Miniserver.
4. **Register its services unconditionally** (drop the `has_service` early
   return), so a rollback always gets real services even if an alias
   lingered.
5. README banner, release note, and a CHANGELOG entry pointing to the guide.

Upstream v4 users only get the card if JoDehli ships the same hook. The
user-step menu is therefore the primary path, and the guide must say so.

---

## 3. Unique ids and device identifiers under the new domain

Formats in the fork (R1 §4.3, re-verified; upstream `master` is identical
for every format below, including the window monitor merged on 2026-10-31
and the serial-prefixed diagnostics, which upstream builds in a `unique_id`
property):

| Format | Examples |
|---|---|
| `<uuidAction>` | primary entity of every control; TextInput `text` **and** `sensor` (same id, different entity domain: fine, since the registry key is `(domain, platform, uid)`) |
| `<sub-control uuid>` (`…/AI1`, `<alarm>/sensors`) | LCV2 sub-lights, nested Tracker |
| `<state uuid>` | Meter registers, IRC override reason, presence illuminance, WindowMonitor counters, `globalStates.notifications` |
| `<uuid>/answer`, `/bell`, `/mute`, `/up`, `/down`, `/scene`, `/sun-auto` | intercom, doorbell event, UpDownDigital, LightsceneRGB, Jalousie auto |
| `<uuid>-code_date`, `-history_date`, `-device_state` | NfcCodeTouch diagnostics |
| `<contact uuid>-window`, `-lock`, `-state` | WindowMonitor |
| `<uuid>_override` | IRC v2 comfort override switch |
| `<lcv2 uuid>-<moodId>` (`…-777`) | mood scenes |
| `<serial>-loxone_keep_alive_sensor_uuid`, `-loxone_software_version_uuid`, `-loxone_traffic_inbound/outbound` | Miniserver diagnostics |
| `<uuid>-<name>` / `<uuid>` | YAML `LoxoneCustomSensor` (not carried over) |

Device identifiers are `(domain, uuidAction)` per control and
`(domain, serial)` for the Miniserver.

**Two options:**

- **A: keep them verbatim** (`new_unique_id` not passed).
- **B: prefix with the serial,** e.g. `f"{serial}_{uid}"`, passed as
  `new_unique_id`.

| Consequence | A: verbatim | B: serial prefix |
|---|---|---|
| Takeover code | platform move only | plus a unique_id map; the collision pre-check must use the new id |
| Rollback | trivial | must restore `previous_unique_id`, per record |
| Two independent Miniservers | safe in practice: a Loxone UUID's last block carries the MAC of the Miniserver the project was created on (`ffff504f94…`). It collides only if one project is copied onto a second Miniserver (a test bench). | always safe |
| **Miniserver hardware swapped (failure, Gen 1 → Gen 2), same project restored** | **nothing changes**: UUIDs belong to the project | **every unique_id changes**, so every entity is orphaned and re-created as `…_2` unless a re-key migration runs; the serial is also the entry unique_id |
| Client/gateway | one structure file, one entry; no issue | no issue |
| Device identifiers | `(loxone_miniserver, uuid)`; identifiers are unique *per config entry* since 2026.11 (`device_registry.py:2196,2240`), so cross-entry duplicates are allowed | same |
| Future HA core integration (`loxone`) | core would take over through `MIGRATED_CUSTOM_INTEGRATIONS` plus a Marketplace-style adoption, and can rename ids then if reviewers ask | already in core style, but the hardware-swap problem remains |
| Fork's "stale entity" heuristic (`leading_loxone_id`) | unchanged | must strip the prefix |

**Decision: A, verbatim, plus two guards:**

1. At entity creation, if `(domain, NEW, uid)` is registered to *another*
   config entry, skip the entity and raise the issue
   `duplicate_uuid_across_miniservers` (a copied project).
2. A reconfigure flow "Miniserver replaced": when the connected serial
   differs from the entry's unique_id, it rewrites the hub device identifier
   `(NEW, old_serial)` → `(NEW, new_serial)` and the three
   `<serial>-loxone_*` diagnostic unique_ids with
   `async_update_entity(new_unique_id=…)`.

No upstream-specific unique_id mapping is needed. The one known divergence is
intercom outputs: `switch` upstream, `button` in the fork (fork
`intercom.py:120-175`). It cannot be bridged by a move, because the entity
domain is part of the entity_id, so it lands in the "not continued" list.

---

## 4. Services, events, and the automation scan

### 4.1 Service aliases (opt-in, taken-over entries, one minor release)

```python
LEGACY_SERVICES = ("event_websocket_command", "event_secured_websocket_command",
                   "sync_areas", "reload",                       # domain services
                   "enable_sun_automation", "disable_sun_automation",
                   "quick_shade")                                 # cover entity services

@callback
def async_register_legacy_aliases(hass):
    if hass.config_entries.async_loaded_entries("loxone"):        # old integration live
        return
    for svc in LEGACY_SERVICES:
        if hass.services.has_service("loxone", svc):              # someone else owns it
            continue
        async def _forward(call, svc=svc):
            await hass.services.async_call(DOMAIN, svc, dict(call.data),
                                           blocking=True, context=call.context)
        hass.services.async_register("loxone", svc, _forward)     # schema enforced by target
        service.async_set_service_schema(hass, "loxone", svc, describe(svc))
```

Notes on the alias code:

- **Gating APIs** (both verified): `hass.config_entries.async_loaded_entries`
  (`config_entries.py:2362`) and `hass.services.has_service`
  (`core.py:2741`).
- **Descriptions:** `async_set_service_schema` (`helpers/service.py:611`)
  supplies one, because no `loxone/services.yaml` exists once the old code
  is gone.
- **Routing:** the new `event_websocket_command` keeps the `device`/`uuid`
  routing contract of fork `__init__.py:246-283`.
- **No alias for `loxone.refresh_token`** (upstream only, meaningless with
  the new token handling); the scanner lists it instead.
- **Removal:** in the rollback (§2.5) and when the option is switched off.
- **Deprecation:** a deprecation repair issue after 3 months, and the
  aliases are deleted in the next minor release.

### 4.2 Legacy events (opt-in option "Also fire legacy Loxone events")

- **Fire `loxone_event` and `loxone_nfc_auth` only for entries with
  `data.takeover`.** The default is on for taken-over entries and is
  unavailable for fresh ones.
- **Reuse the old event type.** Users followed README:424-431 and added
  `recorder: exclude: event_types: [loxone_event]`. Reusing the old type
  keeps that exclusion working; a new firehose type would silently fill the
  recorder database.
- **Strip `lastcode` and `lasttag` before firing** (proposal §9).
- **Listen for user-fired `loxone_send` / `loxone_send_secured`** with
  `hass.bus.async_listen` while no `loxone` entry is loaded. Accept only
  uuids from this Miniserver's structure file, as fork
  `__init__.py:1086-1129` does.

### 4.3 Repair issue `takeover_review`: scanning automations and scripts

**Read the loaded components, not files.**

- UI-created automations and scripts are **not** in `.storage`. The config
  panel writes them to `automations.yaml` / `scripts.yaml`
  (`AUTOMATION_CONFIG_PATH` and `SCRIPT_CONFIG_PATH`, used by
  `core:components/config/automation.py:44` and `script.py:41`).
- Packages and `!include` splits make file parsing unreliable.
- The merged truth is the entity components:
  - `hass.data[automation.DATA_COMPONENT].entities`
    (`core:components/automation/const.py:20`) and `hass.data["script"].entities`;
  - each entity has `raw_config` (`automation/entity.py:89,160`);
  - for a blueprint automation, `raw_config` is the *substituted* config,
    and `referenced_blueprint` names the blueprint (`automation/config.py:175-215`);
  - automations that failed validation are still there, as
    `UnavailableAutomationEntity` with `raw_config`.
- **Timing:** run the scan with `async_at_started` and again after an
  `automation_reloaded` or `script_reloaded` event.
- **Read-only:** never write to the configs.

**Walk `raw_config` recursively and report:**

| Pattern | Detection |
|---|---|
| Service call | key `action` or `service` whose value starts with `loxone.` (a templated service is flagged when the template text contains `loxone.`) |
| Event trigger | `trigger`/`platform: event` with `event_type` in `{loxone_event, loxone_nfc_auth, loxone_send, loxone_send_secured}` |
| Fired event | action `event: loxone_send[_secured]` |
| Device automation | any `domain: loxone` key (neither upstream nor the fork ships `device_trigger.py`, `device_condition.py` or `device_action.py`, so we expect none; kept for third-party forks) |
| Templates | strings containing `integration_entities('loxone')`, `integration_entities("loxone")`, or `'platform'` attribute reads of Loxone entities |
| Auto-groups | entity references `group.loxone_*` (only if the groups are dropped) |
| Legacy YAML sensors | registry entries `platform == "loxone"` with `config_entry_id is None` |

**Output:** one fixable issue. Its placeholders list each finding with a
markdown link: `/config/automation/edit/<id>` (UI automations only; YAML
ones show alias and file) and `/config/script/edit/<object_id>`. The fix
flow re-scans and closes the issue when nothing remains. Device ids and
entity ids are **not** findings, because they survive.

---

## 5. Ecosystem

**Marketplace and HACS.**

- **Install collision.** Install refuses a repository whose domain is owned
  by another installed repository (`integration_owned`). Different domains
  install side by side, which is what takeover and rollback rely on.
- **`replaced_by` is core-only:** `BLOCKED_CUSTOM_INTEGRATIONS` and
  `MIGRATED_CUSTOM_INTEGRATIONS` are hard-coded in `core:loader.py:138-191`;
  the only entry is `hacs → marketplace`.
- **Renames are followed by GitHub repository id.** The `renamed_repositories`
  map and `_async_take_over_catalog_entry` live in
  `marketplace/base.py:1131-1150`, and HACS docs (`publish/update.md`) say
  renames and transfers need no PR.
- **The catalog is still `data-v2.hacs.xyz`,** fed by `hacs/default`.

**`hacs/default` submission** (`publish/include.md`), all checks must pass:

- HACS action and hassfest green with no ignores;
- a full GitHub release, not just a tag;
- a `brand/icon.png` (otherwise home-assistant/brands);
- no core domain conflict (`loxone_miniserver` is free);
- a valid manifest; `hacs.json` with at least `name`;
- the repository is not archived and has at least one release;
- the submitter is the owner or a major contributor;
- an OSI license that GitHub identifies (Apache-2.0 is fine);
- a description, topics, and issues enabled;
- the PR must be **editable, so not opened from an organisation account**:
  open it from a personal fork even if the repository lives in an org;
- `country` only for single-country repositories;
- "new additions still take months to be reviewed".

So the plan is: beta and 1.0 as a custom repository, the PR filed on the
1.0 release day, and the guide covers both install paths.

**Brands.** Ship `custom_components/loxone_miniserver/brand/` with
`icon.png` (256×256), `icon@2x.png`, `logo.png`, and `dark_*` variants. The
icon must be original: no Loxone green, no HA logo (proposal §8).

**PyPI.**

- `aioloxone`, `loxone-miniserver` and `loxone_miniserver` all returned 404
  on 2026-10-31.
- A *pending* trusted publisher does **not** reserve a name; the project
  exists only after the first upload. So publish a real `0.0.1`, a minimal
  but honest package, from the `aioloxone` repository's release workflow:
  - `pypa/gh-action-pypi-publish`;
  - `id-token: write`;
  - a `pypi` environment with required reviewers.
- Then pin `aioloxone==x.y.z` in the manifest `requirements`.

**GitHub: new repositories, no rename.**

- `alxzndr/PyLoxone` is a GitHub fork of JoDehli's repository. It must keep
  serving the bridge and six months of security fixes to existing
  custom-repository installs.
- Renaming it would redirect those installs to a repository whose manifest
  has a different domain. The Marketplace would install `loxone_miniserver`
  and leave `custom_components/loxone` unmanaged.
- Create `aioloxone` and `ha-loxone-miniserver` fresh (not as forks, which
  GitHub search hides by default), under the chosen organisation.
- Preserve the protocol library's blame by importing
  `custom_components/loxone/pyloxone_api` history with
  `git filter-repo --path custom_components/loxone/pyloxone_api
  --path-rename …:src/aioloxone/` into `aioloxone`.
- GitHub redirects renamed repositories until the old name is reused, so do
  not create a new repository named `PyLoxone` in the same account later.

---

## 6. Tests the takeover needs

Use the real `hass` fixture (memory: mocks hid four real bugs). Pattern:
`hass_storage` plus `@pytest.mark.parametrize("load_registries", [False])`,
as `tests/components/marketplace/test_takeover.py:196-271` does.

**Fixtures.** Store them in `tests/fixtures/takeover/<variant>/` as the
three storage files, in the format HA 2026.11 writes:

- `core.config_entries` 1.5;
- `core.entity_registry` 1.24;
- `core.device_registry` 3.4.

Add one variant in the 2026.10 device-registry format (1.x, with a
`config_entries` list) to exercise core's own migration on the way in.
Prefer recording them from a throwaway HA instance running fork 1.1.0 and
upstream 0.10.2 against the fake Miniserver over hand-writing them. Fields
that matter:

| File | Fields |
|---|---|
| config entry | `entry_id`, `domain`, `version`/`minor_version`, `data`, `options`, `unique_id`, `title`, `source`, `disabled_by`, `pref_disable_new_entities` |
| entity | `entity_id`, `id`, `platform`, `unique_id`, `config_entry_id`, `device_id`, `area_id`, `name`, `icon`, `labels`, `aliases`, `categories`, `options` (incl. `conversation.should_expose`, `sensor.unit_of_measurement`), `disabled_by` (`user` / `integration` / `config_entry`), `hidden_by`, `has_entity_name`, `original_name`, `unit_of_measurement`, `device_class`, `previous_unique_id` |
| device | `id`, `identifiers`, `config_entry_id`, `via_device_id`, `area_id`, `name_by_user`, `labels`, `disabled_by` |

**Variants:**

| Variant | What it contains |
|---|---|
| `upstream_v4` | `data == {}`, credentials in `options`, `unique_id: null`, an intercom `switch` entry |
| `fork_v5` | credentials in `data`, `unique_id` = serial, token keys present |
| `two_miniservers` | two v5 entries with disjoint uuids (the fork's shifted fixture, `tests/test_multi_instance.py`), plus one deliberate shared uuid |
| `smartmacherei` | expects a refusal |
| `customised` | applied to each of the above, like Marketplace's `_customize`: renamed entity_id, user-disabled entity, hidden entity with labels, aliases, device area, device `name_by_user`, area on the entity, voice exposure option, a YAML `platform: loxone` sensor |

**Tests:**

1. **End-to-end per variant:**
   - boot, run the flow, setup;
   - assert every snapshot field above is unchanged except platform, config
     entry and identifiers;
   - user-disabled entities stay `user`; `config_entry`-derived ones become
     `None`;
   - device ids are unchanged; the legacy entry is disabled; legacy issues
     are deleted;
   - **second boot changes nothing.**
2. **Statistics:** with `recorder_mock`, `async_import_statistics` for
   `sensor.x` before; after the takeover, `statistics_during_period` and
   `list_statistic_ids` are identical.
3. **Idempotency and crash:**
   - patch `async_update_entity_platform` to raise after N moves, restart,
     and assert completion;
   - the snapshot file is not overwritten;
   - run the flow twice for the same serial: aborts `already_configured`.
4. **Collisions:** the user created a fresh `loxone_miniserver` entry first
   (`…_2` entities), so the legacy record wins and the duplicate is
   removed. A device identifier is already claimed: the entities are
   re-pointed.
5. **Guards:** the legacy entry is `LOADED` → no adoption, issue raised. The
   legacy code is uninstalled (no `custom_components/loxone`) → the takeover
   still works and rollback is not offered.
6. **Rollback:** the full round trip, after which the registries equal the
   fixture (except `modified_at`). The aliases are removed first and the old
   services register afterwards.
7. **1:1 mapping:**
   - build a v5 registry from `tests/snapshots/entity_names.json` (110
     records);
   - take over, then set up against the same `LoxAPP3.json` on the fake
     Miniserver;
   - assert that every `(domain, unique_id)` is claimed by a *loaded* entity
     with the identical entity_id;
   - assert that no entity_id ends in `_2`, and that the "not continued"
     list is empty or exactly the declared exceptions;
   - extend the snapshot with `unit_of_measurement`, `state_class` and
     `device_class` and require equality, to catch statistics breakage.
8. **Scanner:** fixture `automations.yaml` / `scripts.yaml` with each
   pattern in §4.3, including a blueprint-based automation and one that
   fails validation; assert the exact findings list.
9. **Shims:** alias registration is skipped when a `loxone` entry is loaded
   or the service exists; forwarding preserves `context`; `loxone_send`
   is honoured only for known uuids; the legacy event is fired only for
   taken-over entries and never carries `lastcode` or `lasttag`.
10. **Matrix:** run on the minimum (2026.11.x), the latest and the beta HA,
    as the proposal's phase 2 requires.

---

## 7. Work plan, risks, guide

### 7.1 Steps (S ≤ 1 day, M 1–2 days, L 3+ days)

| # | Step | Size | Days | Depends on |
|---|---|---|---|---|
| 1 | Reserve names: GitHub org and repos, `aioloxone` 0.0.1 on PyPI through trusted publishing, `hacs.json`/manifest skeleton, brand icons | S | 1 | — |
| 2 | Constants `DOMAIN` / `LEGACY_DOMAIN`, legacy entry reader and classifier (v1–v5, smartmacherei refusal) | M | 1.5 | 1 |
| 3 | Config flow: user menu, `takeover_select`, `takeover_confirm` (validation connect), `integration_discovery` | M | 1.5 | 2, library connect |
| 4 | Adoption engine: snapshot, device-then-entity moves, collision rule, issue cleanup, phases, "not continued" detection | M–L | 2.5 | 3 |
| 5 | `takeover_finish` and `takeover_rollback` fix flows | M | 1.5 | 4 |
| 6 | Automation/script scanner and `takeover_review` issue | M | 1.5 | 4 |
| 7 | Shims: service aliases with descriptions, legacy events, `loxone_send` listener, option, deprecation issue | M | 1.5 | 4 |
| 8 | Duplicate-uuid guard and "Miniserver replaced" reconfigure re-key | S | 1 | 4 |
| 9 | Fixtures (recorded) and the tests in §6 | L | 3 | 4–8 |
| 10 | Bridge release fork 1.2.0 (§2.6) and its tests | M | 1.5 | 3 |
| 11 | Migration guide with Marketplace screenshots, README banner | S | 1 | 10 |
| 12 | Dry run on a copy of the owner's `.storage` in a throwaway HA container, then live on the owner's house (after backup) and on Dave's | M | 1.5 | 9 |
| 13 | `hacs/default` PR on the 1.0 release day (then wait) | S | 0.5 | 1.0 |

**Total: 19 days of listed work.** Steps 1, 8 and 13 belong to phases 0, 2
and 5 of the proposal, so the domain switch proper is **about 13–17 days
(2.5–3.5 weeks)**, against the proposal's 1–1.5 weeks for phase 3.
Recommend updating §6 of the proposal.

**Order:**

- 1 → 2 → 3 → 4, then 5, 6, 7 and 8 in parallel, then 9 → 10 → 11 → 12.
- 4 and 9 are the critical path.
- 10 ships the same day as the new 1.0, never before: the bridge points to
  something users must be able to install.

### 7.2 Risks

| # | Risk | Mitigation |
|---|---|---|
| **R1** | **Registry sharp edges:** no collision check on a platform move (a silent duplicate index entry); `disabled_by` derivation depends on the move order; devices with child devices cannot move; deprecated device APIs break in 2027.8 | the pre-check is mandatory; move devices before entities; create child devices only after the move; only `async_get_device_by_identifier` and `new_*` arguments; the test matrix on min/latest/beta |
| **R2** | **Customisations lost before the takeover:** the user uninstalls the old integration and clicks core's "Remove previous configurations" (`integration_not_found` repair), or deletes the entry | the guide orders the steps (install new → take over → only then uninstall old); the bridge issue warns. Stretch for 1.1: rebuild from `entity_registry.deleted_entities` (kept 30 days; holds entity_id, area, labels, aliases, options) |
| **R3** | **Behaviour drift under the same entity_ids:** a changed unit or state_class (statistics issues), a changed entity domain (switch → button), dropped auto-groups; upstream v4 users get no bridge card; `hacs/default` admission takes months | the extended snapshot equality (test 7); the "not continued" list; a decision on the groups; the user-step menu as the primary path; custom-repository install documented |
| R4 | The old entry is re-enabled by hand, giving `…_2` duplicates and two sessions | the bridge refuses taken-over entries; upstream cannot, so it is documented |
| R5 | Token bound to the old client UUID | never copied; fresh token from the copied credentials |
| R6 | smartmacherei users | refuse in 1.0 with a message; best-effort mode later |

### 7.3 User-facing migration guide (outline)

1. **Before you start:**
   - full backup;
   - HA ≥ 2026.11;
   - which integration you run today (PyLoxone upstream, this fork,
     smartmacherei);
   - **do not uninstall the old integration yet.**
2. **Install** "Loxone Miniserver" from the Marketplace (or as a custom
   repository during the beta), then restart.
3. **Take over:** accept the "Discovered: Loxone Miniserver" card (fork
   1.2.0 users), or go to Add integration → Loxone Miniserver → "Take over
   existing Loxone configuration". Repeat once per Miniserver.
4. **What stays:** entity ids, history, statistics, energy dashboard,
   areas, names, labels, voice exposure, dashboards, device ids.
5. **What you must update:** the `takeover_review` repair lists every
   automation, script and template that uses:
   - `loxone.*` services;
   - `loxone_event` / `loxone_nfc_auth`, or fires `loxone_send`;
   - `integration_entities('loxone')`;
   - YAML `platform: loxone` sensors;
   - `logger: custom_components.loxone` (the new key is
     `custom_components.loxone_miniserver` plus `aioloxone`).

   The temporary compatibility switches and when they disappear.
6. **Watch for a few days,** then use the "Remove old Loxone entry" repair,
   then uninstall the old integration in the Marketplace.
7. **Roll back** while the old entry and code still exist, using the repair
   "Roll back takeover". After removal, restore the backup.
8. **Troubleshooting:**
   - two Miniservers with copied projects;
   - a Miniserver replaced (reconfigure);
   - smartmacherei;
   - "Integration loxone not found" (what *not* to click).
9. **Trademark disclaimer and credits** (PyLoxone, Joachim Dehli).
