# 02 - State of the art for a model Home Assistant integration (late 2026)

Research stream 2 of 6 for the Loxone integration rework.
Date: 2026-10-28. Home Assistant (HA) baseline: Core 2026.10 stable, 2026.11 in beta.
Sources: contributors.home-assistant.io (docs and dev blog), `home-assistant/core` at
`dev` (sparse clone, commit `cde3969`, 2026-10-28), HACS / Marketplace docs, PyPI.

> Housekeeping. On 2026-10-16 the developer docs moved: `developers.home-assistant.io`
> now 301-redirects to **contributors.home-assistant.io** (core docs under `/core/`,
> blog under `/blog/`) ([announcement](https://contributors.home-assistant.io/blog/2026/10/16/a-new-home-for-every-contributor/)).
> Old links in our docs will keep working through the redirect, but new links should use the new host.

---

## 0. Six things that changed in 2026 and shape the rework

1. **HACS is now built into HA as the "Marketplace"** (2026.11). Standalone HACS is blocked
   from 2026.11; existing installs migrate. Publishers change nothing for now; catalog
   submissions still go to `hacs/default`
   ([frenck.dev](https://frenck.dev/hacs-is-now-the-home-assistant-marketplace/),
   [hacs/integration#5590](https://github.com/hacs/integration/issues/5590),
   [Marketplace docs](https://next.home-assistant.io/integrations/marketplace/)).
2. **The device model was rebuilt.** A device belongs to exactly one config entry and at most
   one subentry (2026.8, with deprecations until 2027.8)
   ([blog](https://contributors.home-assistant.io/blog/2026/07/21/device-registry-single-config-entry/)).
   `via_device` became `via_device_id`
   ([blog](https://contributors.home-assistant.io/blog/2026/08/24/device-registry-follow-up-changes/)).
   **Child devices** (2026.9) are the new way to model parts of one product
   ([blog](https://contributors.home-assistant.io/blog/2026/10/22/child-devices/)). `DeviceInfo` is a
   **dataclass** from 2026.11 ([blog](https://contributors.home-assistant.io/blog/2026/10/13/device-info-class/)).
3. **Device automations (device triggers, conditions and actions) accept no new implementations.**
   Use event entities and the new integration triggers and conditions (`trigger.py` + `triggers.yaml`)
   instead ([docs](https://contributors.home-assistant.io/core/integrations/triggers-and-conditions/)).
4. **Climate uses `native_*` temperatures** from 2026.11; the old names are removed in 2027.11
   ([blog](https://contributors.home-assistant.io/blog/2026/10/08/climate-native-temperature/)).
   Water heater gets the same change.
5. **Config entry functions return `None`.** Signal failures with exceptions. A flow result must
   always carry `step_id`; this becomes mandatory in 2027.5
   ([blog 1](https://contributors.home-assistant.io/blog/2026/10/23/config-entry-methods-return-none/),
   [blog 2](https://contributors.home-assistant.io/blog/2026/10/23/flow-results-require-step-id/)).
6. **The official test plugin is coming in-tree.** `home-assistant/core` now contains
   `packages/pytest-home-assistant` (import path `pytest_homeassistant`, version `0.0.0`, not on
   PyPI yet). Core tests already import `from pytest_homeassistant.common import MockConfigEntry,
   snapshot_platform`. The README says not to install it next to
   `pytest-homeassistant-custom-component`, which is still the package to use today (0.13.375,
   2026-10-25, tracking HA 2026.10.4).

---

## 1. The Integration Quality Scale (IQS)

Index: <https://contributors.home-assistant.io/core/quality-scale/>. Rules:
<https://contributors.home-assistant.io/core/quality-scale/rules/>. Each rule has its own page at
`/core/quality-scale/<rule-id>/`. There are 54 rules (Bronze 20, Silver 10, Gold 21, Platinum 3).
The tier goes in `manifest.json` as `"quality_scale"`, and every rule is tracked in
`quality_scale.yaml` as `done`, `todo` or `exempt` with a `comment`. Hassfest fails when a rule
required by the claimed tier is neither `done` nor `exempt`, and a core member approves the tier.
A **new core integration must reach Bronze**. Custom integrations have no official tier, but the
YAML file is the cheapest way to track our own conformance, and hassfest does read it.

Below, every rule is listed with what it means for a **local-push hub (one Miniserver per config
entry, hundreds of controls, websocket)**.

### Bronze (20)

| Rule | Concrete requirement | Loxone application |
|---|---|---|
| `action-setup` | Register service actions in `async_setup`, not `async_setup_entry`, and validate the target entry inside the handler | `services.py: async_setup_services(hass)` called from `async_setup` (bosch_alarm pattern). Raise `ServiceValidationError` if the entry is not loaded |
| `appropriate-polling` | A sensible polling interval | **exempt**: "push via websocket" (unifiprotect and knx exempt it the same way) |
| `brands` | Logo and icon exist | Core: a `home-assistant/brands` PR. Custom: from 2026.3 a `brand/` folder inside the integration (`icon.png`, `logo.png`, `dark_*`, `@2x`) ([blog](https://contributors.home-assistant.io/blog/2026/02/24/brands-proxy-api/)). Brands already holds `custom_integrations/loxone/` |
| `common-modules` | Coordinator in `coordinator.py`, base entity in `entity.py` | Also `services.py`, `diagnostics.py`, `repairs.py` |
| `config-flow` | UI setup; `data_description` for every field; selectors | user step: host, username, password, verify-TLS |
| `config-flow-test-coverage` | 100% of `config_flow.py`, including each error recovering to `create_entry` and duplicate abort | One test per error path, each ending in a successful entry |
| `dependency-transparency` | Library is OSI-licensed, on PyPI, **built and published by public CI (trusted publishing)**, every PyPI version matches a tag, has an sdist, exact pin `lib==x.y.z` ([rule](https://contributors.home-assistant.io/core/quality-scale/dependency-transparency/)) | **The vendored `pyloxone_api/` fails this**: it must become its own repository and PyPI package |
| `docs-actions`, `docs-conditions`, `docs-triggers` | Document each one, or mark it exempt | |
| `docs-high-level-description`, `docs-installation-instructions`, `docs-removal-instructions` | User docs | |
| `entity-event-setup` | Subscribe in `async_added_to_hass` and unsubscribe through `async_on_remove` | Per-UUID callback registration in the library |
| `entity-unique-id` | Stable unique id | `f"{serial}_{control_uuid}[_{sub_key}]"`. The Loxone UUID alone is not globally unique across Miniservers |
| `has-entity-name` | `_attr_has_entity_name = True` | |
| `runtime-data` | Typed `ConfigEntry[...]` with `entry.runtime_data` | `type LoxoneConfigEntry = ConfigEntry[LoxoneRuntime]` |
| `test-before-configure` | The flow connects and authenticates before creating the entry | Fetch `jdev/cfg/apiKey` and authenticate |
| `test-before-setup` | Map failures to `ConfigEntryNotReady` / `ConfigEntryAuthFailed` / `ConfigEntryError`. Don't log before raising ([rule](https://contributors.home-assistant.io/core/quality-scale/test-before-setup/)) | |
| `unique-config-entry` | `async_set_unique_id(serial)` + `_abort_if_unique_id_configured()` | Unique id = Miniserver serial (MAC) |

### Silver (10)

| Rule | Requirement | Loxone |
|---|---|---|
| `action-exceptions` | Raise `ServiceValidationError` for wrong input, `HomeAssistantError` (translated) for device failures | Wrap library command errors in a decorator, like Shelly's `rpc_call` (`shelly/entity.py`) |
| `config-entry-unloading` | `async_unload_entry` releases everything | Use `async_unload_platforms_or_raise`, then close the websocket |
| `docs-configuration-parameters`, `docs-installation-parameters` | Document every option and every setup field | |
| `entity-unavailable` | Entities become unavailable when the connection drops | One connection-state signal per entry |
| `integration-owner` | `codeowners` | |
| `log-when-unavailable` | Log once at info on loss and once on recovery | unifiprotect `_async_update_change` (`data.py`) |
| `parallel-updates` | Every platform module defines `PARALLEL_UPDATES`, checked by pylint ([rule](https://contributors.home-assistant.io/core/quality-scale/parallel-updates/)) | Read-only platforms `0`. Command platforms `1`, or `0` if the library serialises commands itself |
| `reauthentication-flow` | `async_step_reauth` / `reauth_confirm`, using `_get_reauth_entry()` and `async_update_reload_and_abort` | Token expired or password changed |
| `test-coverage` | At least 95% per module | |

### Gold (21)

| Rule | Requirement | Loxone |
|---|---|---|
| `devices` | Full `DeviceInfo` (identifiers, connections, manufacturer, model, `model_id`, sw/hw version, serial) set in a shared base entity; hub children use `via_device_id` ([rule](https://contributors.home-assistant.io/core/quality-scale/devices/)) | Miniserver device with MAC connection. Extensions, Tree and Air devices use `via_device_id`. Function blocks: see section 2.6 |
| `diagnostics` | Config-entry diagnostics (and device diagnostics) with redaction | Redact credentials, token, `lastcode`/`lasttag`, user names, and cloud DNS / remote URLs |
| `discovery` | Discovery through any mechanism HA supports ([rule](https://contributors.home-assistant.io/core/quality-scale/discovery/)) | **DHCP** on the Loxone OUI `50:4F:94` ([maclookup](https://maclookup.app/macaddress/504f94)). Loxone's own UDP 7070/7071 discovery is not a HA discovery source |
| `discovery-update-info` | Discovery updates the host of an existing entry | `_abort_if_unique_id_configured(updates={CONF_HOST: ip})` |
| `docs-data-update`, `docs-examples`, `docs-known-limitations`, `docs-supported-devices`, `docs-supported-functions`, `docs-troubleshooting`, `docs-use-cases` | User docs | A control-type support matrix |
| `dynamic-devices` | New devices appear without a reload ([rule](https://contributors.home-assistant.io/core/quality-scale/dynamic-devices/)) | When `LoxAPP3.json` changes (`lastModified`), diff the structure and add the new controls live |
| `entity-category` | `CONFIG` / `DIAGNOSTIC` where it fits | Battery, signal and similar entities are diagnostic |
| `entity-device-class` | Device classes wherever possible | |
| `entity-disabled-by-default` | Noisy or rarely used entities start disabled | |
| `entity-translations` | Names come from `strings.json` via `translation_key` | Sub-entities (for example "Target temperature"). The main entity of a control has `name=None` and takes the device name |
| `exception-translations` | Every user-facing exception uses `translation_domain` / `translation_key` | |
| `icon-translations` | `icons.json`, including state- and range-based icons | |
| `reconfiguration-flow` | `async_step_reconfigure` with `_get_reconfigure_entry()` and `_abort_if_unique_id_mismatch()` | Change host or port |
| `repair-issues` | Issues only for problems the user can fix themselves | Old firmware, deprecated YAML, missing user rights. From 2026.11 pass `config_entry_id=` and use `ir.async_refresh_issues` ([blog](https://contributors.home-assistant.io/blog/2026/10/28/issue-registry-refresh/)) |
| `stale-devices` | Remove a device automatically once it is certainly gone; otherwise implement `async_remove_config_entry_device` ([rule](https://contributors.home-assistant.io/core/quality-scale/stale-devices/)) | The structure file is the complete list, so remove automatically on a structure diff |

### Platinum (3)

| Rule | Requirement | Loxone |
|---|---|---|
| `async-dependency` | The library is asyncio-native | Already true |
| `inject-websession` | The library accepts HA's `aiohttp.ClientSession` ([rule](https://contributors.home-assistant.io/core/quality-scale/inject-websession/)) | Use aiohttp for **both** HTTP and the websocket (`session.ws_connect`), so the rule is `done` rather than exempt. If the Miniserver's self-signed TLS needs its own cookie or SSL context, use `async_create_clientsession` |
| `strict-typing` | Entry in `.strict-typing`, the library ships `py.typed`, typed config entries everywhere, mypy strict passes. No exemptions ([rule](https://contributors.home-assistant.io/core/quality-scale/strict-typing/)) | |

### quality_scale.yaml for the new integration (target: Platinum)

```yaml
rules:
  # Bronze
  action-setup: done
  appropriate-polling:
    status: exempt
    comment: Push via the Miniserver websocket (iot_class local_push); no polling.
  brands: done
  common-modules: done
  config-flow: done
  config-flow-test-coverage: done
  dependency-transparency: done        # requires the standalone PyPI library
  docs-actions: done
  docs-conditions:
    status: exempt
    comment: The integration provides no conditions.
  docs-high-level-description: done
  docs-installation-instructions: done
  docs-removal-instructions: done
  docs-triggers: done                  # or exempt if only event entities are used
  entity-event-setup: done
  entity-unique-id: done
  has-entity-name: done
  runtime-data: done
  test-before-configure: done
  test-before-setup: done
  unique-config-entry: done
  # Silver
  action-exceptions: done
  config-entry-unloading: done
  docs-configuration-parameters: done
  docs-installation-parameters: done
  entity-unavailable: done
  integration-owner: done
  log-when-unavailable: done
  parallel-updates: done
  reauthentication-flow: done
  test-coverage: done
  # Gold
  devices: done
  diagnostics: done
  discovery: done                      # DHCP on OUI 50:4F:94
  discovery-update-info: done
  docs-data-update: done
  docs-examples: done
  docs-known-limitations: done
  docs-supported-devices: done
  docs-supported-functions: done
  docs-troubleshooting: done
  docs-use-cases: done
  dynamic-devices: done                # structure-file diff on lastModified change
  entity-category: done
  entity-device-class: done
  entity-disabled-by-default: done
  entity-translations: done
  exception-translations: done
  icon-translations: done
  reconfiguration-flow: done
  repair-issues: done
  stale-devices: done
  # Platinum
  async-dependency: done
  inject-websession: done              # aiohttp session + ws_connect
  strict-typing: done
```

Real-world references:
[bosch_alarm](https://github.com/home-assistant/core/blob/dev/homeassistant/components/bosch_alarm/quality_scale.yaml)
(a small, clean, Platinum local-push integration),
[knx](https://github.com/home-assistant/core/blob/dev/homeassistant/components/knx/quality_scale.yaml)
(Platinum, a building-automation hub, many exemptions with good reasons),
[unifiprotect](https://github.com/home-assistant/core/blob/dev/homeassistant/components/unifiprotect/quality_scale.yaml),
[shelly](https://github.com/home-assistant/core/blob/dev/homeassistant/components/shelly/quality_scale.yaml).

---

## 2. Architecture best practices

### 2.1 Separate protocol library

Core requires that "all protocol and API code lives in a separate Python library, published on
PyPI", and that the integration contains no protocol code
([create an integration](https://contributors.home-assistant.io/core/integrations/create/),
[checklist](https://contributors.home-assistant.io/core/development/checklist/)). Library rules,
whether core or custom:

- **No `homeassistant` imports.** The library is asyncio-native and typed (`py.typed`, mypy
  strict). It has an sdist on PyPI, is published from GitHub Actions with trusted publishing, and
  keeps tags equal to versions.
- Its constructor takes `aiohttp.ClientSession` (inject-websession) and host, credentials and
  options. It exposes `async connect()`, `async close()` and typed models (dataclasses or
  mashumaro/pydantic) for the structure file, controls and states.
- It ends in **its own exception hierarchy** (`LoxoneError`, `LoxoneConnectionError`,
  `LoxoneAuthError`, `LoxoneCommandError`), which the integration maps to the `ConfigEntry*` and
  `HomeAssistantError` exceptions.
- **It owns reconnection.** Use backoff with jitter, re-authenticate with the token, refresh the
  token before it expires, re-sync state after a reconnect (`enablebinstatusupdate`), and report
  `ConnectionState` callbacks. The model is aioesphomeapi's `ReconnectLogic`, used in
  [esphome/manager.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/esphome/manager.py),
  and uiprotect's `WebsocketState` in
  [unifiprotect/data.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/unifiprotect/data.py).
- **Push API.** Offer `subscribe(uuid, callback) -> unsubscribe`, plus
  `subscribe_connection(callback)` and `subscribe_structure_changed(callback)`, the same shape as
  aiohue's `controller.subscribe(cb, id_filter, event_filter)`
  ([hue/v2/entity.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/hue/v2/entity.py)).
- Ship a **CLI and fixtures** in the library (the fork's `pyloxone-cli`), so maintainers can record
  real `LoxAPP3.json` files and state dumps that the integration tests then use.
- Name: `pyloxone-api` on PyPI is owned by JoDehli (last release 0.2.4, 2021). `loxone-api` and
  `loxwebsocket` also exist. Choose an unclaimed name (for example `aioloxone`, which is free on
  PyPI today) or coordinate with JoDehli.

### 2.2 runtime_data, coordinator or push

- `entry.runtime_data` holds a typed dataclass (client, structure, signal helpers). Do not use
  `hass.data[DOMAIN]`. KNX is exempt only because it needs a module reachable from websocket and
  device-trigger code.
- **When to use `DataUpdateCoordinator`:** for polling, or for push where you want a single
  `async_set_updated_data()` fan-out. Shelly uses a coordinator *with push*: `update_interval=None`
  and `async_set_updated_data` from the device callback
  ([shelly/coordinator.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/shelly/coordinator.py)).
  For a hub with hundreds of entities and per-UUID events, a coordinator fan-out wakes every entity
  on every event. **Prefer per-entity subscriptions to library callbacks** (bosch_alarm, Hue v2,
  UniFi Protect). Keep the connection and availability state in one small object, or a coordinator
  with no data, that entities listen to.
- Write state only when something changed. UniFi Protect compares `_state_attrs` before and after
  and calls `async_write_ha_state()` only on a difference
  ([unifiprotect/entity.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/unifiprotect/entity.py)).
  This matters for the Loxone event volume (energy meters).
- Callbacks run in the event loop. Mark them `@callback` and never block.

### 2.3 Entity descriptions and the discovery-schema pattern

- Use frozen `EntityDescription` subclasses with `kw_only=True` that carry `value_fn`,
  `available_fn`, `supported_fn` and a `state_key`. The examples are Shelly's
  `RpcEntityDescription(key=..., sub_key=..., value=..., removal_condition=...)` and UniFi
  Protect's `ProtectEntityDescription(ufp_value=..., ufp_set_method=..., ufp_required_field=...)`.
- **Use a discovery schema for "protocol type to platform".** Z-Wave JS
  ([discovery.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/zwave_js/discovery.py))
  and Matter
  ([discovery.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/matter/discovery.py),
  `MatterDiscoverySchema` in `models.py`) hold a declarative list of schemas: required
  clusters or command classes lead to a platform, an entity class and a description. For Loxone
  the equivalent is a table keyed by control `type` (with `details` predicates), listing one or
  more `(platform, description, entity_class)`. It replaces scattered `if control.type ==` code,
  makes support for each control type testable from fixtures, and generates the
  supported-devices documentation.

### 2.4 Naming, translations and icons

- `_attr_has_entity_name = True`. The **main** entity of a device has `name=None`, so its entity is
  named after the device. Secondary entities use `translation_key` with entries under
  `entity.<platform>.<key>.name` in `strings.json`. Use `translation_placeholders` for numbered
  outputs. Never hardcode English names, and never set `entity_id` yourself: a mismatched domain
  stops working in 2027.5
  ([blog](https://contributors.home-assistant.io/blog/2026/04/07/entity-id-mismatched-domain-deprecated/)).
- `icons.json`: `entity.<platform>.<key>.default` plus `state` and `range` maps; service icons
  under `services`. Remove `_attr_icon` from the code.
- Exceptions: `HomeAssistantError(translation_domain=DOMAIN, translation_key="command_failed",
  translation_placeholders={...})`, with the text under `exceptions` in `strings.json`.
- The common abort reasons (`already_in_progress`, `reauth_successful`, `reconfigure_successful`
  and others) have been translated centrally in the `homeassistant` domain since 2026.10. Drop the
  local copies ([blog](https://contributors.home-assistant.io/blog/2026/09/28/central-config-flow-abort-reasons/)).

### 2.5 Config flow, discovery, reauth, reconfigure, options, subentries

- **user** step: host (with `data_description`), username, password, and an SSL option. From
  2026.11 a field can depend on another with `visible={"field": ..., "value": ...}`
  ([blog](https://contributors.home-assistant.io/blog/2026/10/21/form-fields-visible/)).
- **dhcp** step: the manifest gets `"dhcp": [{"macaddress": "504F94*"}]`. Set the unique id to the
  MAC/serial, call `_abort_if_unique_id_configured(updates={CONF_HOST: ip})`, then a
  `discovery_confirm` step that asks only for credentials. Some Loxone devices other than the
  Miniserver share the OUI (Intercom, Audioserver). Probe `/jdev/cfg/apiKey` and abort with
  `not_loxone_miniserver` when that fails.
- **reauth**: `reauth_confirm` asks for the password only and finishes with
  `async_update_reload_and_abort(self._get_reauth_entry(), data_updates=...)`.
- **reconfigure**: `_get_reconfigure_entry()` then `_abort_if_unique_id_mismatch()`.
- **Options flow**: use `OptionsFlowWithReload` instead of an update listener. Combining a listener
  with the reloading flow helpers is deprecated and breaks in 2026.12
  ([blog](https://contributors.home-assistant.io/blog/2026/05/07/config-entry-listener-together-with-reloading-methods/)).
  Keep options few: the IQS and core reviewers push back on options that should be entities.
- **Always pass `step_id`** to `async_show_form` and the other flow results; it becomes mandatory in
  2027.5. Advanced mode in data entry flows is deprecated (2026.05).
- **Subentries** (since 2025.3) fit "several things under one account". A Miniserver is one entry.
  A possible use is per-Miniserver *client gateways* or opt-in feature groups, but they are not
  needed in v1.
- Migrations: `async_migrate_entry` may raise `ConfigEntryNotReady`, which retries, or
  `ConfigEntryError` plus a repair issue and `async_retry_migration`
  ([blog](https://contributors.home-assistant.io/blog/2026/09/17/Use-config-entry-exc-in-migration/)).
  Use `minor_version` for compatible changes.
- `async_setup_entry`, `async_unload_entry` and `async_migrate_entry` **return `None`** and raise to
  signal failure (2026.11). Booleans are still accepted for custom integrations.

### 2.6 Device registry in the 2026 model

- Every device belongs to one config entry. Look devices up with
  `dr.async_get_device_by_identifier((DOMAIN, id), entry.entry_id)`; `async_get_device(...)`,
  `DeviceEntry.config_entries`, `merge_*`, `default_*` and `via_device` are deprecated (removal
  2027.8/2027.9). `DeviceInfo` must have `identifiers` or `connections`. From 2026.11 it is a
  **dataclass**: use attribute access, unset fields read as `UNDEFINED` (which is truthy), and
  `as_dict()` for storage.
- **Connectivity versus composition.**
  - `via_device_id` means "talks through". Use it for Extensions, Tree and Air devices and, if
    modelled, for Rooms-as-devices to the Miniserver. Get the parent id with
    `dr.async_get_device_id_by_identifier(hass, (DOMAIN, serial), config_entry_id=...)`, the
    bosch_alarm pattern
    ([entity.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/bosch_alarm/entity.py)).
  - `ChildDeviceInfo(identifiers, name, parent_device_id, suggested_area, translation_key)` (2026.9)
    means "part of the same product". A child shares the parent's entry and area, cannot carry
    model or firmware, is deleted with the parent, and has only one level. This suits logical
    sub-units of one function block, for example the circuits of a `LightControllerV2` or the
    outputs of an Intercom. Child devices are new; check frontend support before relying on them.
    `async_remove_config_entry_device` now receives `dr.AnyDeviceEntry` (see unifiprotect).
- **Deciding device granularity is the main modelling decision.** Loxone *controls* (function
  blocks) are what users think in. The pattern in comparable hubs is one HA device per controllable
  unit (Hue light, Protect camera, Z-Wave node), linked through `via_device_id` to the hub. Set
  `suggested_area` from the Loxone room.

### 2.7 Entities: lifecycle, availability, events

- Subscribe in `async_added_to_hass` with `self.async_on_remove(unsub)`. 2026.10 adds
  `async_prepare_to_add_to_hass`. From 2026.11 an entity_id change updates the entity **in place**,
  and custom integrations opt in by implementing `async_entity_id_changed` (required by 2027.11)
  ([blog](https://contributors.home-assistant.io/blog/2026/10/12/new-entity-lifecycle-hooks/)).
- Availability = connected AND the control is present in the structure. Log the loss once and the
  recovery once.
- **Event entities** for push buttons, Intercom bell and NFC/Code-Touch events. For buttons use the
  standard `ButtonEventType` (`PRESS_START`, `PRESS_END`, `LONG_PRESS_*`, `MULTI_PRESS_*` with
  `ATTR_MULTI_PRESS_COUNT`) and `EventDeviceClass.BUTTON`
  ([blog](https://contributors.home-assistant.io/blog/2026/07/22/button-standard-event-types/)); the
  doorbell has its own standard type (2026-04). **Do not build device triggers**: the mechanism is
  closed to new implementations. For automation sugar, use integration triggers in `trigger.py` and
  `triggers.yaml` (see KNX `trigger.py`). The docs call that API "young and still changes often".
- Use **`RestoreEntity`** only for values the Miniserver does not resend after a reconnect, which
  is rare because the Miniserver pushes full state on `enablebinstatusupdate`.

### 2.8 Services

- Prefer **entity services** registered once in `async_setup`, through the platform-entity-service
  helper (`service.async_register_platform_entity_service`) rather than per platform setup, or
  plain `hass.services.async_register` with a `config_entry_id` field for hub-wide actions such as
  "send raw command" or "set virtual input". Validate that the entry is loaded, raise translated
  `ServiceValidationError`, and give every action an icon in `icons.json` and fields in
  `services.yaml`.

### 2.9 Diagnostics and repairs

- `async_get_config_entry_diagnostics` and `async_get_device_diagnostics`. Use
  `async_redact_data(data, TO_REDACT)` together with a library-level anonymiser, as unifiprotect
  does with `uiprotect.anonymize`
  ([diagnostics.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/unifiprotect/diagnostics.py)).
  Include the structure-file summary, firmware, connection stats and the last N errors. Snapshot it.
- Repairs: firmware too old, a user without the needed rights, deprecated YAML, entities removed by
  a migration. Pass `config_entry_id=` (2026.11) so the issues disappear with the entry.

### 2.10 Typing, logging, async, blocking I/O

- **mypy strict** (core pins mypy 2.4.0), Ruff, and prek, which replaced pre-commit in core in
  January 2026 ([blog](https://contributors.home-assistant.io/blog/2026/01/13/replace-pre-commit-with-prek/)).
  HA 2026.x runs on Python 3.14. `typing.override` is now used throughout core.
- Logging: `_LOGGER = logging.getLogger(__name__)`. List the library logger in `manifest.loggers`.
  No log-and-raise, no f-strings in log calls, nothing above debug in hot paths, no credentials in
  logs. Use `_LOGGER.isEnabledFor(DEBUG)` around expensive formatting.
- Async: no `time.sleep` and no synchronous file or SSL calls in the loop. HA detects blocking calls
  (`open`, `ssl.load_verify_locations`, `import_module`, `time.sleep`) and reports them.
  **Building an `SSLContext` blocks**, so use `homeassistant.util.ssl.get_default_context()` or
  `client_context_no_verify()` and pass it in. RSA and AES with pycryptodome are CPU-bound but
  short, so run them in the loop or in the executor for big payloads. Load the structure file
  through aiohttp, never synchronously. Track background tasks with
  `entry.async_create_background_task`.
- Voluptuous was replaced by **Probatio** in 2026.9 (same API, aliased), with stricter
  validation, so test the schemas
  ([blog](https://contributors.home-assistant.io/blog/2026/09/30/probatio-validation-engine/)).

### 2.11 Deprecation calendar relevant to Loxone

| When | What |
|---|---|
| 2026.11 | `DeviceInfo` dataclass; climate and water_heater `native_*`; config entry functions return `None`; issues with `config_entry_id`; `visible` form fields; entity_id change in place (opt-in hook) |
| 2026.12 | Options listener plus reloading-flow helpers breaks |
| 2027.5 | `step_id` mandatory; entity_id with the wrong domain rejected |
| 2027.8 | `via_device`, `DeviceEntry.config_entries` / `primary_config_entry` removed; deprecated `DeviceInfo` fields removed (2027.8-9) |
| 2027.9 | `merge_*`, `default_*`, dict access to `registry.devices`, `deleted_devices` removed |
| 2027.11 | Climate old temperature properties removed; `async_entity_id_changed` opt-in requirement ends |
| Already removed (2026.3) | Light `color_temp`/mireds/`ATTR_KELVIN`; explicit `supported_color_modes` required ([blog](https://contributors.home-assistant.io/blog/2026/02/23/remove-deprecate-light-features/)) |

Other 2026 items: the manifest `categories` key (2026.10; required in core, optional for custom,
warned by the HACS action). KNX uses `hubs_protocols.building_automation`, the right category for
Loxone ([blog](https://contributors.home-assistant.io/blog/2026/10/20/integration-categories/)).

---

## 3. Testing best practices

- **Harness.** Today: `pytest-homeassistant-custom-component` pinned to the HA version under test
  (it is released daily and follows betas). Watch `pytest-home-assistant` from core
  (`packages/pytest-home-assistant`) and switch once it is on PyPI. **Never install both.**
  Configure `asyncio_mode = "auto"`.
- **Use the real `hass`.** Set up through `MockConfigEntry.add_to_hass` and
  `hass.config_entries.async_setup`, and patch only the **library client** (a `mock_client`
  fixture returning a typed fake loaded from recorded JSON fixtures). That is the bosch_alarm
  `conftest.py` pattern. Drive push updates by calling the stored callback, as in bosch_alarm's
  `call_observable` helper, then `await hass.async_block_till_done()`. Call services through
  `hass.services.async_call(..., blocking=True)` and assert on the library mock calls. Our memory
  note "mocks hid 4 real bugs" agrees with this.
- **Snapshots with syrupy.** Use `snapshot_platform(hass, entity_registry, snapshot, entry_id)` per
  platform, patching `PLATFORMS` to one platform at a time
  ([bosch_alarm test_sensor.py](https://github.com/home-assistant/core/blob/dev/tests/components/bosch_alarm/test_sensor.py)).
  This snapshots the registry entry and the state of every entity, so naming, unique ids, device
  classes and translation keys are pinned. Add a diagnostics snapshot
  (`get_diagnostics_for_config_entry`) and a device-registry snapshot. Update with
  `pytest --snapshot-update` and review the `.ambr` diffs in pull requests.
- **Config flow, 100%.** Test every step (user, dhcp, reauth, reconfigure, options). Each error
  (`cannot_connect`, `invalid_auth`, `unknown`) must recover to `CREATE_ENTRY` in the same test.
  Test the `already_configured` abort and the host update through discovery. Patch
  `async_setup_entry` with `return_value=None` (2026.11 style).
- **Init.** Cover the setup paths for NotReady, AuthFailed (reauth flow started) and Error; unload;
  reconnect leading to unavailable then available with the log asserted once; structure change
  adding and removing devices (dynamic and stale); migration of every old version.
- **The library has its own test suite**, against a fake Miniserver: a websocket server built on
  aiohttp's test server that speaks the binary header protocol and token auth. That is where
  protocol edge cases belong.
- **CI matrix.** Lint with ruff, mypy strict and prek. Run pytest on the minimum supported HA,
  current stable and **beta/dev** (allowed to fail, with notification). Run
  `home-assistant/actions/hassfest@master` and `hacs/action@main` (category integration). Use
  `freezegun` for token expiry and backoff. Enforce coverage with `--cov-fail-under=95` and 100%
  for `config_flow.py`.

---

## 4. Exemplary integrations: what to copy

All links are `home-assistant/core` `dev`, `homeassistant/components/<x>/`.

| Integration | Tier / IoT | Library | What to copy |
|---|---|---|---|
| **[bosch_alarm](https://github.com/home-assistant/core/tree/dev/homeassistant/components/bosch_alarm)** | Platinum, local_push, panel + areas + points | `bosch-alarm-mode2` (observer pattern) | Smallest clean Platinum hub: `types.py` for the typed entry, setup mapping exceptions to `ConfigEntryAuthFailed` / `NotReady` with translation keys, `async_unload_platforms_or_raise`, sub-devices via `via_device_id`, observers attached and detached in the lifecycle, `services.py` in `async_setup`, a per-platform snapshot test |
| **[unifiprotect](https://github.com/home-assistant/core/tree/dev/homeassistant/components/unifiprotect)** | Platinum, local_push websocket hub, many device types | `uiprotect` | `ProtectEntityDescription` with value and setter accessors; `data.py` owning websocket state and dispatch per device MAC; changed-only state writes; connection loss and restore logged once; `migrate.py`; `repairs.py`; diagnostics through a library anonymiser; `async_remove_config_entry_device` |
| **[shelly](https://github.com/home-assistant/core/tree/dev/homeassistant/components/shelly)** | Platinum, local_push, zeroconf + bluetooth | `aioshelly` | Coordinator used for push (`update_interval=None` + `async_set_updated_data`); description tables keyed by component (`RpcEntityDescription` with `removal_condition`); the `rpc_call` decorator mapping library errors to translated `HomeAssistantError`; firmware repair issue (`repairs.py`); event entities and logbook |
| **[esphome](https://github.com/home-assistant/core/tree/dev/homeassistant/components/esphome)** | Platinum, local_push, dhcp + zeroconf | `aioesphomeapi` | Reconnect logic inside the library (`ReconnectLogic` with on_connect / on_disconnect); entry data rebuilt from a device-reported entity list (the analogue of our structure file); dynamic entity add and remove on reconnect; encryption-key reauth |
| **[knx](https://github.com/home-assistant/core/tree/dev/homeassistant/components/knx)** | Platinum, local_push building-automation hub | `xknx`, `xknxproject` | Closest domain (wired building automation); new-style `trigger.py` + `triggers.yaml`; honest exemptions in `quality_scale.yaml`; project-file import (compare with LoxAPP3); its own frontend panel (`knx-frontend`); telegram store |
| **[zwave_js](https://github.com/home-assistant/core/tree/dev/homeassistant/components/zwave_js)** / **[matter](https://github.com/home-assistant/core/tree/dev/homeassistant/components/matter)** | no tier (legacy), local_push hub over websocket | `zwave-js-server-python`, `matter-python-client` | **Declarative discovery schemas** (`discovery.py`, `MatterDiscoverySchema`) that map protocol primitives to platform and entity class; this is the pattern for Loxone control types. Also a websocket client with schema version negotiation and a large fixture-based test suite (one JSON node dump per device) |
| **[hue](https://github.com/home-assistant/core/tree/dev/homeassistant/components/hue)** (v2) | no tier, local_push over an SSE event stream | `aiohue` | Per-resource subscription `controller.subscribe(cb, id, (RESOURCE_UPDATED, RESOURCE_DELETED))`, separate availability from zigbee_connectivity, deletes handled by removing the entity and device; v1 and v2 split |
| **[home_connect](https://github.com/home-assistant/core/tree/dev/homeassistant/components/home_connect)** | Platinum, cloud_push (SSE) | `aiohomeconnect` | A background event-listener task with reconnect inside the coordinator (`start_event_listener` / `_event_listener`); per-appliance coordinators; extensive exception translations |
| Custom: **[homematicip_local](https://github.com/SukramJ/homematicip_local)** | HACS, local hub | `aiohomematic` | The best custom-integration precedent: a separate library repository with the docs site and the issue tracker, the integration as a thin wrapper, a GitHub Pages docs site, a high release cadence |

Patterns worth copying, in short: the library owns the transport, reconnection and models.
Declarative description and discovery tables. Per-object subscriptions with changed-only writes.
One connection-state source drives availability. Translated exceptions from a single decorator.
Fixture dumps of real systems feed snapshot tests. Exemptions are explicit and justified.

Hue, Z-Wave JS and Matter carry no tier because they predate the scale and nobody has audited them.
Their test suites and models are still exemplary. The Platinum ones earn it by being typed end to
end, using an async injected session, and documenting everything.

---

## 5. Becoming an official core integration, or staying custom

**Verified:** HA core has **no `loxone` integration**. `homeassistant/components/loxone/manifest.json`
does not exist on `dev`. Brands has `custom_integrations/loxone/` only, no `core_integrations/loxone`.
Community threads (October 2026) confirm that only custom options (JoDehli PyLoxone, forks) exist,
besides Loxone's experimental Matter bridge
([forum](https://community.home-assistant.io/t/i-want-to-integrate-loxone-with-my-home-assistant/949630)).

**Requirements for core** ([create](https://contributors.home-assistant.io/core/integrations/create/),
[checklist](https://contributors.home-assistant.io/core/development/checklist/)):
- The product is available and has a user base (Loxone qualifies).
- A separate PyPI library that meets dependency-transparency: public CI publishing, sdist, OSI
  license compatible with Apache 2.0, an issue tracker.
- Bronze at minimum. The **first PR contains one platform only**, with no diagnostics, custom
  actions, reauth, reconfigure or options. Every later feature is its own PR.
- A docs PR to `home-assistant.io`, a brands PR, a `CODEOWNERS` entry, `requirements_all.txt`.
- **Open Home Foundation AI policy** (2026-07): AI may assist, but autonomous agents may not open
  PRs or issues, and the contributor must understand and personally answer for every line
  ([blog](https://contributors.home-assistant.io/blog/2026/07/20/ai-policy/)). This matters for an
  AI-heavy workflow like ours.
- The recommended path is "publish it in the Marketplace first, as a custom integration".
- Domain: if core ever gets `loxone`, the HACS/Marketplace check "core domain conflict" would hit
  every custom `loxone` integration. Conversely, the custom integrations' use of `loxone` does not
  block core, which wins and overrides them.

**Pros of core:** reaches every HA user with no Marketplace step; review by core maintainers;
automatic fixes when HA APIs change (the deprecation churn in section 2.11 is real); analytics and
visibility; docs on home-assistant.io.
**Cons:** a slow incremental review (one platform per PR, so a full Loxone surface takes months);
release cadence tied to monthly HA releases; options and custom services face pushback; protocol
code must leave the integration; long-term ownership and responsiveness expected; fewer
experimental features (CLI web views, raw commands); coordination with JoDehli and the upstream
community, given that `pyloxone-api` and the "PyLoxone" name are his.

**Recommendation for this project:** build to the core standard (standalone library, Platinum
`quality_scale.yaml`, core-style tests) but **ship as a custom integration through the Marketplace
first**. Treat core submission as a later, deliberate decision made together with upstream. That
keeps the option open at no extra cost.

---

## 6. Distribution and operations

- **Marketplace / HACS.** Requirements: a public GitHub repository with a description, topics and
  issues enabled; a README; exactly one `custom_components/<domain>/`; manifest keys `domain`,
  `name`, `version`, `documentation`, `issue_tracker` and `codeowners`; `hacs.json` with at least
  `name` (optional keys: `homeassistant` minimum version, `zip_release`, `hide_default_branch`,
  `country`, `persistent_directory`); a **`brand/icon.png`** inside the integration or a brands
  entry; at least one full GitHub release; an OSI license; passing `hacs/action` and `hassfest`
  ([publish](https://hacs.xyz/docs/publish/integration/),
  [include](https://hacs.xyz/docs/publish/include/),
  [start](https://hacs.xyz/docs/publish/start/)). The Marketplace shows releases and offers
  pre-releases only to users who opt in. It checks custom repositories every 48 hours. The default
  catalog needs no GitHub login, custom repositories do.
- **Fork in the catalog.** JoDehli/PyLoxone already sits in the default list under the same
  domain. A rework that wants catalog presence needs either a different domain (for example
  `loxone_ws`, which breaks the entity-registry continuity users rely on) or an agreed handover or
  merge with upstream. Decide this early.
- **Versioning.** SemVer for the integration and the library, separately. Pin the library exactly
  in `manifest.json` (`"requirements": ["aioloxone==1.4.2"]`) so a release is reproducible. Use the
  tag as the manifest `version` and set it from the tag in the release workflow.
- **Release automation.** release-drafter or release-please from Conventional Commits. The
  workflow on tag builds `custom_components/loxone` as a zip (`zip_release: true` plus `filename`),
  attaches it, and publishes the library to PyPI through **trusted publishing** with attestations.
  Use the GitHub "pre-release" flag for betas. Run CI against the HA beta every week (scheduled)
  so the 2026.12 and 2027.x breakages surface early.
- **Documentation site.** Follow the homematicip_local / aiohomematic model: MkDocs Material on
  GitHub Pages, with installation, setup fields (docs-installation-parameters), options, supported
  control types (generated from the discovery table), entities per control, data update model
  (push and reconnect behaviour), actions, events and triggers, examples or blueprints, known
  limitations, troubleshooting (diagnostics download, debug logging via `loggers`), removal. That
  is exactly the Gold `docs-*` list, so the docs double as IQS evidence. Point the manifest
  `documentation` key at the site.
- **Ops.** Issue templates that require the diagnostics file; a `SECURITY.md`; a stale bot; a
  CODEOWNERS file; Dependabot or Renovate for library pins and actions; a codecov badge.

---

## 7. Checklist for the new project

**Library (separate repository, PyPI)**
- [ ] New package name free on PyPI (not `pyloxone-api` without agreement). MIT or Apache-2.0, sdist + wheel, trusted publishing from GitHub Actions, tag = version.
- [ ] Zero `homeassistant` imports. asyncio only. `py.typed`. mypy strict. Python 3.14 (and 3.13 if cheap).
- [ ] Accepts an injected `aiohttp.ClientSession`. HTTP and websocket (`ws_connect`) both go through it. The SSL context is passed in.
- [ ] Typed models for LoxAPP3 (controls, rooms, categories, details, states). Typed exceptions (`Connection`, `Auth`, `Command`, `Unsupported`).
- [ ] Owns token auth, token refresh, keepalive, reconnect with backoff, full state re-sync, connection-state callbacks.
- [ ] Push API: `subscribe(uuid, cb) -> unsub`, structure-changed callback, event-table callbacks for text, daytimer and weather.
- [ ] A fake-Miniserver test server, recorded fixtures, CLI for dumping structure and state with redaction.

**Integration skeleton**
- [ ] `manifest.json`: `integration_type: hub`, `iot_class: local_push`, `config_flow`, `dhcp: [{"macaddress": "504F94*"}]`, `loggers`, exact `requirements`, `categories: ["hubs_protocols.building_automation"]`, `quality_scale` (custom: informational).
- [ ] `quality_scale.yaml` with all 54 rules, each exemption justified.
- [ ] Modules: `__init__.py`, `config_flow.py`, `const.py`, `coordinator.py` (connection state), `entity.py`, `discovery.py` (control-type schema table), platforms, `services.py`, `diagnostics.py`, `repairs.py`, `icons.json`, `strings.json`, `services.yaml`, `brand/`.
- [ ] `type LoxoneConfigEntry = ConfigEntry[LoxoneRuntime]`. `runtime_data` only. Setup, unload and migrate return `None` and raise `ConfigEntryNotReady` / `ConfigEntryAuthFailed` / `ConfigEntryError` with translation keys.
- [ ] Unload through `async_unload_platforms_or_raise`, then close the client. Background tasks through `entry.async_create_background_task`.

**Config flow**
- [ ] user, dhcp (+ `discovery_confirm`), reauth, reconfigure, `OptionsFlowWithReload`. `step_id` always passed. `data_description` for every field. Selectors and `visible=` conditions.
- [ ] Unique id = Miniserver serial. `_abort_if_unique_id_configured(updates={host})`. `_abort_if_unique_id_mismatch` on reconfigure and reauth.
- [ ] Central abort reasons not duplicated in `strings.json`.

**Entities and devices**
- [ ] `has_entity_name`. Main entity `name=None`, others `translation_key`. No hardcoded names, no `_attr_icon`, never set `entity_id`.
- [ ] Unique id `serial_uuid[_subkey]`, stable across versions, with a migration test for every change.
- [ ] Frozen kw-only `EntityDescription`s with value, available and supported functions. A declarative control-type schema table (Z-Wave JS / Matter pattern).
- [ ] Device per control (or per decided granularity) with `via_device_id` to the Miniserver and Extensions; `ChildDeviceInfo` only for real sub-units; `suggested_area` from the Loxone room; `DeviceInfo` as a dataclass (2026.11), never dict access.
- [ ] Per-UUID subscriptions in `async_added_to_hass` via `async_on_remove`. Changed-only `async_write_ha_state`. `async_entity_id_changed` implemented.
- [ ] Availability from one connection signal. Loss and recovery logged once each.
- [ ] Climate `native_*` properties; light kelvin and explicit color modes; `entity_category`, `device_class`, `state_class` and disabled-by-default chosen deliberately.
- [ ] Event entities with `ButtonEventType` and the doorbell standard type. No device triggers. New-style triggers only if needed.
- [ ] Dynamic devices on structure change, automatic stale-device removal, `async_remove_config_entry_device`.
- [ ] `PARALLEL_UPDATES` in every platform.

**Actions, errors, repairs, diagnostics**
- [ ] Actions registered in `async_setup`, with `config_entry_id` or entity targets, `services.yaml` and icons.
- [ ] One command decorator mapping library errors to translated `HomeAssistantError` / `ServiceValidationError`.
- [ ] Repairs with `config_entry_id=` for firmware, permissions and migrations; `ir.async_refresh_issues`.
- [ ] Entry and device diagnostics, redacted (credentials, token, `lastcode`/`lasttag`, users, cloud URLs), snapshot-tested.

**Quality gates**
- [ ] Ruff, mypy strict, prek. Coverage at least 95% overall and 100% for `config_flow.py`.
- [ ] Real `hass` fixture, only the library mocked, push driven through the stored callbacks, services called via `hass.services.async_call`.
- [ ] `snapshot_platform` per platform, device-registry and diagnostics snapshots from real-system fixtures.
- [ ] CI matrix: minimum HA, stable, beta (weekly schedule). hassfest + `hacs/action`. Move to `pytest-home-assistant` once it is published, and never install it together with pytest-homeassistant-custom-component.
- [ ] No blocking I/O in the loop. SSL context from `homeassistant.util.ssl`.

**Distribution**
- [ ] `hacs.json` (`name`, `homeassistant` minimum, `zip_release`). `brand/` icons. Repository description and topics. OSI license.
- [ ] Release automation: tag, then zip, GitHub release and PyPI (library). Pre-releases for betas.
- [ ] Docs site covering every Gold `docs-*` rule. Supported-controls page generated from the schema table.
- [ ] Decide the domain and catalog strategy with upstream (JoDehli) before the first release. Keep the code core-ready (library, Platinum YAML, AI-policy-compliant contribution practice) so a core submission stays possible.
