# 07 - Platinum gap audit: the fork, rule by rule

Research stream 7 for the Loxone integration rework. Date: 2026-10-31.
Subject: `alxzndr/PyLoxone` master (release 1.1.0, commit `73750aa`), domain `loxone`.
Target: the new `loxone_miniserver` integration and the `aioloxone` library
([proposal](../00-rework-proposal.md)). This report does not repeat R2's explanation of
the scale ([02 §1](02-ha-best-practices.md)); it measures the fork against every rule and
turns the gaps into a build list.

**Sources.** The rule pages moved on 2026-10-16 from `developers.home-assistant.io` (now a 301)
to **contributors.home-assistant.io**. I read every rule page in the source repository
`home-assistant/contributors.home-assistant.io` at `3489c45` (2026-10-30), plus
`index`, `tiers`, `raise-tier` and `quality-scale-file`. The rule list per tier comes from
`tiers.json` of the archived `developers.home-assistant` repository (last commit `50b5188`) and
matches the new site. Code checks: `home-assistant/core` at `cde3969` (2026-10-28): `script/hassfest/`,
`homeassistant/loader.py`, `packages/pylint-home-assistant/`. Every rule links to
`https://contributors.home-assistant.io/core/quality-scale/<rule-id>/`.

**Measurements on the fork** (local, read-only):

| Measurement | Command | Result |
|---|---|---|
| Tests and coverage | `.venv/bin/python -m pytest -q` (HA 2026.8.1, phcc 0.13.355) | 1,294 passed. Total **90.99 %** (8,165 statements, 736 missed). Floor in `pytest.ini`: 85 |
| Config-flow coverage | same, `config_flow.py` row | **92.81 %** (153 statements, 11 missed: 230-231, 265, 267, 269, 286, 295-296, 332, 350, 383) |
| Modules at or below 95 % | coverage JSON | **21 of 40** |
| `mypy --strict`, integration + library | `uvx mypy 2.4.1 --strict --python-executable .venv/bin/python custom_components/loxone` | **1,286 errors**: 1,148 in the integration, 138 in `pyloxone_api` |
| `mypy` default settings | same, without `--strict` | 139 errors (38 in the library) |
| `py.typed` in `pyloxone_api` | `ls` | **absent** |
| MDI icons used in Python | checked against `MaterialDesign-SVG/meta.json` (7,447 icons) | 2 do not exist: `mdi:notifications` (`sensor.py:1913`), `mdi:dashboard` (`sensor.py:1958`) |

(mypy is not installed in `.venv` and not run in CI. I ran it through `uvx` against the venv's
packages, so nothing in the repository changed.)

---

## 1. What the scale means for a custom integration

This answers the brief's question and corrects one statement in R2.

| Question | Answer | Source |
|---|---|---|
| Can a custom integration claim a tier? | **No.** The loader forces `"custom"`, whatever the manifest says: `if not self.is_built_in or self.overwrites_built_in: return "custom"` | `homeassistant/loader.py:976-981` |
| Does hassfest accept `quality_scale` in a custom manifest? | The key is accepted. The schema allows `bronze…platinum, internal, legacy, custom, no_score`. Setting `silver` or higher only adds one check, that `codeowners` is not empty | `script/hassfest/manifest.py:33-47, 325, 561-571` |
| Does hassfest read a custom `quality_scale.yaml`? | **No.** `validate_iqs_file` starts with `if not integration.core: return`, so none of the rule validators run either. R2 §1 says "hassfest does read it"; that is wrong | `script/hassfest/quality_scale.py:2038-2041` |
| Does the core pylint plugin work on a custom repository? | Not usefully. `pylint-home-assistant` 1.0.0 lives in core (`packages/`), is not on PyPI, and its README says: "The checkers currently target Home Assistant Core's module names and repository layout. Installing the package separately does not add support for custom integration layouts." | `packages/pylint-home-assistant/README.md` |
| What does the Marketplace say? | "The integration quality scale has no tiers for custom integrations, but its rules are still a good guide." Its validation has a `brands` check (a `brand/icon.png` **or** images in the brands repository) and warns when `categories` is missing | [marketplace/guides/integrations](https://contributors.home-assistant.io/marketplace/guides/integrations/), [validation](https://contributors.home-assistant.io/marketplace/reference/validation/) |
| Is a tier shown anywhere for custom integrations? | Only as "Custom". The tier on home-assistant.io comes from core's manifest at release time | [raise-tier](https://contributors.home-assistant.io/core/quality-scale/raise-tier/) |

**Side finding for the proposal (§1, "I could not confirm that last part").** Confirmed
in HA core's code, not in its documentation: `homeassistant/components/marketplace/
repositories/integration.py`, `async_pre_install` (dev, 2026-10-30), raises
`MarketplaceError("integration_owned")`, shown as *"The {domain} directory belongs to
{owner}"*, when another installed repository already provides the same integration
domain. Neither the Marketplace user page nor the contributor page states this; an
earlier draft of this paragraph quoted a sentence that is not at the source.

**Conclusion.** "Platinum" for `loxone_miniserver` is a self-assessment until the integration
goes into core. To make the claim credible, the project has to rebuild the core-only checks
itself (§7).

---

## 2. Rule-by-rule audit (54 rules)

The scale has 54 rules: Bronze 20, Silver 10, Gold 21, Platinum 3. `docs-triggers` and
`docs-conditions` were added to Bronze on 2026-07-01 (developers.home-assistant PR #3205).
No other rule changed in 2026.

The tier descriptions also mention firmware updates (Gold), "data efficiency" and "code
comments" (Platinum), but no rule id exists for them. They are not audited here.

Status is the fork **today**. Effort is for the **new project** (S ≤ 1 day, M 2–4 days,
L ≥ 5 days of focused, agent-assisted work), counted on top of the functional build.
"Hassfest" or "pylint" in the Check column means core enforces the rule by tool. A custom
repository gets neither (§1).

### 2.1 Bronze (20)

| Rule | Fork status | Evidence (file:line) | What is missing | Check | Effort |
|---|---|---|---|---|---|
| [`action-setup`](https://contributors.home-assistant.io/core/quality-scale/action-setup/) | partial | Domain services are registered in `async_setup` (`__init__.py:400-426`, `_async_register_domain_services` `:290-351`) | Services are removed again when the last entry unloads (`__init__.py:224-231`), but the rule wants them to exist at all times. `reload` and `sync_areas` do not check that a target entry is loaded. The cover entity services are registered per platform (`cover.py:189-209`) instead of in `async_setup`. No `service.async_get_config_entry` | pylint (setup_entry only) | S |
| [`appropriate-polling`](https://contributors.home-assistant.io/core/quality-scale/appropriate-polling/) | exempt | Push over the websocket; `iot_class: local_push`; no `update_interval` or `SCAN_INTERVAL` anywhere | Exemption comment only | review | S |
| [`brands`](https://contributors.home-assistant.io/core/quality-scale/brands/) | missing | No `brand/` folder in `custom_components/loxone/`. The legacy images in `home-assistant/brands/custom_integrations/loxone/` (`icon.png` 256², `icon@2x.png` 512², `logo.png` 1050×234) only cover the domain `loxone` | A `brand/` folder for `loxone_miniserver` (§4) | Marketplace `brands` | S |
| [`common-modules`](https://contributors.home-assistant.io/core/quality-scale/common-modules/) | partial | `coordinator.py:75` holds `LoxoneCoordinator(DataUpdateCoordinator)` | The base entity `LoxoneEntity` is in `__init__.py:1250`, not `entity.py`. No `services.py`. `__init__.py` has 1,587 lines | pylint `enforce-class-module` | S (layout) |
| [`config-flow`](https://contributors.home-assistant.io/core/quality-scale/config-flow/) | partial | UI flow with selectors (`config_flow.py:301-445`); connection data in `data`, preferences in `options` (entry v5) | **No `data_description` at all**: `translations/en.json` `config.step.*` and `options.step.init` have `data` only. Some options belong in entities or should be dropped (`generate_scenes_delay` is documented as dead, README:142) | hassfest + pylint | S |
| [`config-flow-test-coverage`](https://contributors.home-assistant.io/core/quality-scale/config-flow-test-coverage/) | partial | 8 tests in `tests/test_config_flow.py`: unique id asserted (`:126`), duplicate abort (`:188-198`), reauth success (`:207-228`) | 92.81 %, not 100 %. The `cannot_connect` (`:135`) and `invalid_auth` (`:149`) tests never recover to `CREATE_ENTRY`. No error-path test for the options flow | Codecov + pylint | M |
| [`dependency-transparency`](https://contributors.home-assistant.io/core/quality-scale/dependency-transparency/) | partial | Requirements are OSI-licensed PyPI packages | The protocol code is **vendored** (`pyloxone_api/`, 3,967 lines): it is not on PyPI, has no release CI and no tags. Requirements use ranges (`websockets>=14,<16`, `pycryptodome>=3.20`), not `==`. The dev venv already runs websockets 17.1, outside that range | hassfest `==` (core) | M |
| [`docs-actions`](https://contributors.home-assistant.io/core/quality-scale/docs-actions/) | done | README:331-357 documents all 7 services with fields | In core: one `source/_actions/<domain>.<action>.markdown` per action | review | S |
| [`docs-triggers`](https://contributors.home-assistant.io/core/quality-scale/docs-triggers/) | exempt | No `triggers.yaml`; the `loxone_event` bus events are documented (README:284-330) | Applies once the new project adds integration triggers (R2 §0.3) | review | S |
| [`docs-conditions`](https://contributors.home-assistant.io/core/quality-scale/docs-conditions/) | exempt | No `conditions.yaml` | — | review | — |
| [`docs-high-level-description`](https://contributors.home-assistant.io/core/quality-scale/docs-high-level-description/) | done | README:7-18 | No link to loxone.com in the intro | review | S |
| [`docs-installation-instructions`](https://contributors.home-assistant.io/core/quality-scale/docs-installation-instructions/) | done | README:35-105 (requirements, HACS, manual, setup form) | — | review | S |
| [`docs-removal-instructions`](https://contributors.home-assistant.io/core/quality-scale/docs-removal-instructions/) | missing | No removal section (README only mentions "remove and re-add", :121, :449) | A section that also says what stays behind: the Miniserver user, tokens on the Miniserver, auto-groups | review | S |
| [`entity-event-setup`](https://contributors.home-assistant.io/core/quality-scale/entity-event-setup/) | done | `LoxoneEntity.async_added_to_hass` (`__init__.py:1334`) subscribes through `async_dispatcher_connect` and wraps every subscription in `async_on_remove` | — | review | free |
| [`entity-unique-id`](https://contributors.home-assistant.io/core/quality-scale/entity-unique-id/) | done (caveat) | `self._attr_unique_id = uuid` (`__init__.py:1308`) from `uuidAction` | The id is not namespaced by serial. Two Miniservers running a copied Loxone project can collide, because uniqueness is per integration and platform, not per entry. The takeover must keep the old ids or migrate them | pylint | free |
| [`has-entity-name`](https://contributors.home-assistant.io/core/quality-scale/has-entity-name/) | done | `_attr_has_entity_name = True` on the base entity (`__init__.py:1266`) | — | pylint | free |
| [`runtime-data`](https://contributors.home-assistant.io/core/quality-scale/runtime-data/) | partial | `config_entry.runtime_data = coordinator` (`__init__.py:1006`) | No typed `…ConfigEntry` alias (0 hits for `ConfigEntry[`). It is read untyped through `getattr(config_entry, "runtime_data", None)` at 7 call sites. `hass.data[DOMAIN]` is still used for the auth-failure counter (`__init__.py:635-638`), which pylint `use-runtime-data` flags. Ad-hoc attributes are stamped onto `ConfigEntry` (`loxone_via` :981, `loxone_via_device_id` :989) | hassfest + pylint | free |
| [`test-before-configure`](https://contributors.home-assistant.io/core/quality-scale/test-before-configure/) | done | `test_loxone_connection` runs the full bootstrap and always closes (`config_flow.py:233-297`); errors map to `cannot_connect`, `invalid_auth`, `invalid_host` | — | pylint | free |
| [`test-before-setup`](https://contributors.home-assistant.io/core/quality-scale/test-before-setup/) | partial | `async_config_entry_first_refresh` raises `ConfigEntryNotReady`; `ConfigEntryAuthFailed` at `__init__.py:934` | Logs before raising: `_LOGGER.exception` at `:922`, then `_LOGGER.warning` at `:937/:942/:947`, then `raise` at `:952`. That is pylint `log-and-raise`, and HA logs `ConfigEntryNotReady` itself on every retry | hassfest + pylint | free |
| [`unique-config-entry`](https://contributors.home-assistant.io/core/quality-scale/unique-config-entry/) | partial | `async_set_unique_id(serial)` and `_abort_if_unique_id_configured()` (`config_flow.py:380-381`) | Without a serial, the entry is created with no unique id (`:382-388`) and is stamped later at setup (`__init__.py:972-975`). The new flow must abort instead | hassfest | S |

### 2.2 Silver (10)

| Rule | Fork status | Evidence | What is missing | Check | Effort |
|---|---|---|---|---|---|
| [`action-exceptions`](https://contributors.home-assistant.io/core/quality-scale/action-exceptions/) | partial (weak) | Services raise `ServiceValidationError` (`__init__.py:304-312`); a locked control raises `HomeAssistantError` (`:1468`) | **Entity commands are fire-and-forget.** `_send` hands the coroutine to `async_create_background_task` (`__init__.py:1493`), so a failed send never reaches the caller. The library logs and re-raises inside the task (`connection.py:2076-2084`). With no live coordinator the command is fired silently on the bus (`:1480-1485`). The user sees success for a command that never left HA | pylint `action-swallowed-exception` | M |
| [`config-entry-unloading`](https://contributors.home-assistant.io/core/quality-scale/config-entry-unloading/) | done | `async_unload_entry` (`__init__.py:169-233`) unloads the platforms first, cancels the supervisor and closes the session | Use `async_unload_platforms_or_raise` instead of log-and-return | pylint | free |
| [`docs-configuration-parameters`](https://contributors.home-assistant.io/core/quality-scale/docs-configuration-parameters/) | done | README:131-146 | — | review | S |
| [`docs-installation-parameters`](https://contributors.home-assistant.io/core/quality-scale/docs-installation-parameters/) | done | README:93-99 | — | review | S |
| [`entity-unavailable`](https://contributors.home-assistant.io/core/quality-scale/entity-unavailable/) | done | `available` combines the connection state with the entity state (`__init__.py:1539-1549`); flips arrive by dispatcher | — | review | free |
| [`integration-owner`](https://contributors.home-assistant.io/core/quality-scale/integration-owner/) | done | `"codeowners": ["@alxzndr"]` | — | hassfest | free |
| [`log-when-unavailable`](https://contributors.home-assistant.io/core/quality-scale/log-when-unavailable/) | partial | Logs once per flip (`coordinator.py:240-259`) | The loss is logged at WARNING (`:258`), but the rule says info. Setup retries log a warning on every retry (`__init__.py:937-951`) | review | free |
| [`parallel-updates`](https://contributors.home-assistant.io/core/quality-scale/parallel-updates/) | missing | `PARALLEL_UPDATES` only in `media_player.py:26` | 14 of 15 platform modules lack it | pylint | S |
| [`reauthentication-flow`](https://contributors.home-assistant.io/core/quality-scale/reauthentication-flow/) | partial | `async_step_reauth` / `reauth_confirm` (`config_flow.py:415-445`), tested | Uses `context["entry_id"]` instead of `_get_reauth_entry()`. **No `_abort_if_unique_id_mismatch`**, although host and port are editable in reauth, so an entry can be pointed at another Miniserver. It is combined with an update listener (`__init__.py:999`), which HA reports as deprecated ("breaks in 2026.12.0", `config_entries.py` `async_update_reload_and_abort`), see §8 | pylint | S |
| [`test-coverage`](https://contributors.home-assistant.io/core/quality-scale/test-coverage/) | partial | 90.99 % total | The rule is **>95 % in every module**, and 21 of 40 modules miss it. Worst: `websocket_protocol.py` 63 %, `connection.py` 74 % (323 lines missed), `miniserver.py` 86 %, `coordinator.py` 89 %, `lights/dimmer.py` 90 %, `lights/lightcontroller.py` 90 %, `helpers.py` 91 %, `binary_sensor.py` 91 % | Codecov + review | L |

### 2.3 Gold (21)

| Rule | Fork status | Evidence | What is missing | Check | Effort |
|---|---|---|---|---|---|
| [`devices`](https://contributors.home-assistant.io/core/quality-scale/devices/) | partial | Host device with manufacturer, model, sw_version and configuration_url (`miniserver.py:107-138`); one device per control with `via_device_id` (`helpers.py:150-230`) | No `serial_number`, `hw_version`, `model_id` or MAC `connections`. `configuration_url` is built from `options["host"]` (`miniserver.py:126-131`), but entry v5 stores the host in `data`, so the URL is likely missing on migrated entries. The device cleanup reads `device.config_entries` (`__init__.py:1210`), deprecated in the 2026 device model | review | M |
| [`diagnostics`](https://contributors.home-assistant.io/core/quality-scale/diagnostics/) | done | `async_get_config_entry_diagnostics` (`diagnostics.py:93`) with `REDACT_KEYS`, tested | No device diagnostics, although README:368 says "device page > Download diagnostics". `system_health.py` shows serial, project name and URLs unredacted | pylint + Codecov | S |
| [`discovery`](https://contributors.home-assistant.io/core/quality-scale/discovery/) | missing | No `dhcp`/`zeroconf` key in the manifest. The user step only prefills the form from a LoxLIVE UDP broadcast (`config_flow.py:367-371`), which is not an HA discovery | DHCP matcher on `504F94*` plus `async_step_dhcp` and a confirm step (R2 §2.5) | hassfest | M |
| [`discovery-update-info`](https://contributors.home-assistant.io/core/quality-scale/discovery-update-info/) | missing | — | `_abort_if_unique_id_configured(updates={CONF_HOST: ip})`, `registered_devices: true`, and the MAC in `connections` | review | S |
| [`docs-data-update`](https://contributors.home-assistant.io/core/quality-scale/docs-data-update/) | partial | The intro says "no polling" (README:9) | A "Data updates" section: push, keepalive, reconnect and backoff, token refresh, the structure reload | review | S |
| [`docs-examples`](https://contributors.home-assistant.io/core/quality-scale/docs-examples/) | done | "Recipes" (README:451-556) | Mostly service recipes; add 3–4 UI-first automation examples | review | S |
| [`docs-known-limitations`](https://contributors.home-assistant.io/core/quality-scale/docs-known-limitations/) | done | README:266-282 | — | review | S |
| [`docs-supported-devices`](https://contributors.home-assistant.io/core/quality-scale/docs-supported-devices/) | partial | Firmware ≥ 7.0, "Gen 1 and Gen 2" (README:42-44) | Miniserver Go and Compact, an unsupported list, and the compatibility matrix (proposal §4) | review | M |
| [`docs-supported-functions`](https://contributors.home-assistant.io/core/quality-scale/docs-supported-functions/) | done | Table per control type (README:162-210) | In the new project, generate it from the control registry | review | S |
| [`docs-troubleshooting`](https://contributors.home-assistant.io/core/quality-scale/docs-troubleshooting/) | partial | README:438-449 | Most rows are "Fixed in 0.10.x, update", which is version history, not symptom → cause → resolution | review | S |
| [`docs-use-cases`](https://contributors.home-assistant.io/core/quality-scale/docs-use-cases/) | missing | — | A use-cases section | review | S |
| [`dynamic-devices`](https://contributors.home-assistant.io/core/quality-scale/dynamic-devices/) | missing | `known_uuids` is set once at setup (`coordinator.py:233`). A reconnect re-downloads the structure file, but new controls only appear after a reload. The exception: LightController moods create scenes at runtime | Diff the structure on `lastModified` and add entities live (R2 §1) | review | M |
| [`entity-category`](https://contributors.home-assistant.io/core/quality-scale/entity-category/) | done | 12 uses: diagnostic sensors (`sensor.py:810, 883, 1234, …`), config switches (`switch.py:328, 393`) | — | review | free |
| [`entity-device-class`](https://contributors.home-assistant.io/core/quality-scale/entity-device-class/) | done | Unit- and category-based detection (README:230-265; 53 hits) | — | review | free |
| [`entity-disabled-by-default`](https://contributors.home-assistant.io/core/quality-scale/entity-disabled-by-default/) | done | Keepalive (`sensor.py:1235`), LCV2 sub-controls, window-monitor counters (`window_monitor.py:443`) | — | review | free |
| [`entity-translations`](https://contributors.home-assistant.io/core/quality-scale/entity-translations/) | partial | 3 translation keys (`climate.py:671`, `sensor.py:1780`, `window_monitor.py:421`) | About 20 hardcoded English names: `sensor.py:817, 861, 888, 1228, 1278, 1331, 1919`; `switch.py:286, 335, 404`; `button.py:161, 216`; `select.py:260, 405`; `window_monitor.py:391, 409, 426`; `event.py:69`. Main entities named by the user in Loxone Config are exempt | hassfest + pylint | M |
| [`exception-translations`](https://contributors.home-assistant.io/core/quality-scale/exception-translations/) | missing | 0 uses of `translation_domain`; no `exceptions` section in `en.json`; 12 raises with English f-strings | Translate every user-facing raise | pylint | S |
| [`icon-translations`](https://contributors.home-assistant.io/core/quality-scale/icon-translations/) | missing | No `icons.json`; 13 `_attr_icon` assignments, 2 of them not real MDI icons (`sensor.py:1913, 1958`) | `icons.json` with state and range icons; service icons | hassfest + pylint | S |
| [`reconfiguration-flow`](https://contributors.home-assistant.io/core/quality-scale/reconfiguration-flow/) | missing | No `async_step_reconfigure`. README:115-123 tells users to delete and re-add the entry to change the address, losing customisations | Reconfigure host, port and TLS, with `_abort_if_unique_id_mismatch` | hassfest | S |
| [`repair-issues`](https://contributors.home-assistant.io/core/quality-scale/repair-issues/) | done | 6 issue keys: `yaml_config_present`, `auth_failed`, `unsupported_firmware`, `loxone_status`, `loxone_device_status`, `intercom_switches_replaced` (`__init__.py:416, 740, 781`; `intercom.py:164`; `sensor.py:2123`) | `auth_failed` duplicates HA's own reauth notice. Review whether the Message Center issues are actionable. Pass `config_entry_id=` (2026.11) | tests | S |
| [`stale-devices`](https://contributors.home-assistant.io/core/quality-scale/stale-devices/) | done | Removal against the structure file at setup, with a safety share (`__init__.py:1173-1215`); `async_remove_config_entry_device` (`:1219-1240`) | Run it on a live structure change too, together with `dynamic-devices` | review | S |

### 2.4 Platinum (3)

| Rule | Fork status | Evidence | What is missing | Check | Effort |
|---|---|---|---|---|---|
| [`async-dependency`](https://contributors.home-assistant.io/core/quality-scale/async-dependency/) | done | aiohttp plus `websockets` asyncio; the structure parse runs in the executor (`coordinator.py:211`); crypto is CPU-bound pycryptodome | — | review | free |
| [`inject-websession`](https://contributors.home-assistant.io/core/quality-scale/inject-websession/) | partial | HTTP uses HA's session (`coordinator.py:220`, `config_flow.py:282`) | The websocket uses the `websockets` library with its own TCP/TLS stack and its own `SSLContext` (`connection.py:28, 553-561, 1951`). `loxone_http_client.py:69` creates its own `aiohttp.ClientSession()` when none is passed | review | M |
| [`strict-typing`](https://contributors.home-assistant.io/core/quality-scale/strict-typing/) | missing | 1,286 `--strict` errors, no `py.typed`, no mypy in CI (`.github/workflows/ci.yaml` runs ruff, pytest, hassfest and HACS only) | Everything; see §5 | hassfest (`.strict-typing`, `py.typed`) + mypy | L (fork) / M (new, from day one) |

### 2.5 Totals

| Tier | done | exempt | partial | missing |
|---|---|---|---|---|
| Bronze (20) | 7 | 3 | 8 | 2 |
| Silver (10) | 5 | 0 | 4 | 1 |
| Gold (21) | 9 | 0 | 5 | 7 |
| Platinum (3) | 1 | 0 | 1 | 1 |
| **All (54)** | **22** | **3** | **18** | **11** |

The fork does not reach Bronze today. It fails on `brands`, `docs-removal-instructions`,
`config-flow` (`data_description`), `config-flow-test-coverage` and `dependency-transparency`.
The other partial Bronze rules would probably pass review with small fixes.

---

## 3. The `docs-*` rules: required page structure and the README

A core integration's documentation is a page on home-assistant.io built from the
[integration page template](https://github.com/home-assistant/home-assistant.io/blob/current/source/_integrations/_integration_docs_template.markdown),
with the order given in
[Integration page structure](https://contributors.home-assistant.io/writing/reference/integration-page/).
The rules check that the sections exist, in review. For a custom integration they apply to
whatever the `documentation` URL in the manifest points to.

| # | Template section (in order) | Rule it serves | In the fork's README | Gap |
|---|---|---|---|---|
| 1 | Introduction (no heading), with a link to the manufacturer | `docs-high-level-description` | Yes (README:7-18), no loxone.com link | Small |
| 2 | Supported devices (models, tested firmware) | `docs-supported-devices` | Partly, in "Requirements" (:42-44) | Generations, firmware matrix |
| 3 | Unsupported devices | `docs-supported-devices` | No | Missing |
| 4 | Prerequisites (numbered steps: Loxone user, rights) | `docs-installation-instructions` | Partly (:45-46) | Numbered steps for creating the Loxone user and its rights |
| 5 | Configuration (`{% include integrations/config_flow.md %}` + `configuration_basic`) | `docs-installation-instructions`, `docs-installation-parameters` | Yes (:86-129), as a table | — |
| 6 | Configuration options (`configuration_basic`) | `docs-configuration-parameters` | Yes (:131-146) | — |
| 7 | Supported functionality, per platform | `docs-supported-functions` | Yes, per control type (:162-265) | Regroup per platform, or keep per device (both allowed) |
| 8 | List of triggers / conditions / actions (generated includes) | `docs-triggers`, `docs-conditions`, `docs-actions` | Actions yes (:331-357); events (:284-330) | One page per action in core |
| 9 | Examples (UI first, YAML collapsible, or blueprints) | `docs-examples` | "Recipes" (:451-556) | UI-first automations |
| 10 | Data updates | `docs-data-update` | One sentence (:9) | Missing as a section |
| 11 | Known limitations | `docs-known-limitations` | Yes (:266-282) | — |
| 12 | Troubleshooting (symptom → description → resolution) | `docs-troubleshooting` | Table (:438-449), version history | Rewrite |
| 13 | Community notes (optional) | — | — | — |
| 14 | Removing the integration (`remove_device_service.md` + extras) | `docs-removal-instructions` | No | Missing |
| — | Use cases (in the intro or its own section) | `docs-use-cases` | No | Missing |

The fork's README also has sections the template does not: Logging, Recorder, Upgrading,
Contributing. In a core page they move to the repository or to "Community notes". Proposal
for the new project: keep a `docs/integration.md` in the template's section order, link it
from `manifest.json` `documentation`, and test that the headings exist (the fork already has
`tests/test_docs_readme.py` as a model). Effort: **M** (about 3 days for the full Gold set,
plus the compatibility matrix, which is ongoing).

---

## 4. `brands`: what the new integration must ship

Since HA 2026.3 a custom integration ships its own images in `custom_components/<domain>/brand/`.
Local images take precedence over the brands CDN, and the Marketplace serves them before
install from `brands.home-assistant.io/marketplace/<domain>/…`
([blog 2026-02-24](https://contributors.home-assistant.io/blog/2026/02/24/brands-proxy-api/),
[integration brands](https://contributors.home-assistant.io/core/integrations/brands/),
[brands README](https://github.com/home-assistant/brands/blob/master/README.md)). The
`custom_integrations/` folder of the brands repository is now "legacy".

| File in `custom_components/loxone_miniserver/brand/` | Size | Required? |
|---|---|---|
| `icon.png` | 256 × 256, square | **Yes** (the Marketplace `brands` check looks for it) |
| `icon@2x.png` | 512 × 512 | Recommended |
| `logo.png` | brand aspect ratio, landscape preferred; shortest side 128–256 px | Recommended (falls back to the icon) |
| `logo@2x.png` | shortest side 256–512 px | Recommended |
| `dark_icon.png`, `dark_icon@2x.png`, `dark_logo.png`, `dark_logo@2x.png` | as above | Only if the light versions do not work on a dark background |

Requirements: PNG, compressed (lossless, interlaced preferred), transparent background
preferred, trimmed with no padding, no Home Assistant branding, and no symlinks.

The existing `custom_integrations/loxone/` images (icon 256², icon@2x 512², logo 1050×234) meet
the size rules and can be reused under the new domain, if the Loxone logo may be used at all
(trademark question for R6). They have no `logo@2x.png` (would need a shortest side of 468)
and no dark variants. Also add `categories` to the manifest; the HACS action warns
without it. If the integration moves to core, delete `brand/` and open a brands PR to
`core_integrations/loxone_miniserver/`. Effort: **S**.

---

## 5. `test-coverage` and `strict-typing` in numbers

### 5.1 Coverage

| Threshold | Rule | Fork |
|---|---|---|
| 100 % of `config_flow.py`, **every** error path recovering to `CREATE_ENTRY` / `reauth_successful` / `reconfigure_successful`, a duplicate test, unique id asserted, options flow included | `config-flow-test-coverage` (Bronze) | 92.81 %; two error tests do not recover |
| **> 95 % in every module** ("not the integration on average … a rounded 95 % can be 94.7 %") | `test-coverage` (Silver), [raise-tier](https://contributors.home-assistant.io/core/quality-scale/raise-tier/#test-coverage) | 90.99 % total; 21/40 modules ≤ 95 % |
| 100 % of changed lines in `config_flow.py` and `diagnostics.py` | Codecov in core | n/a |

The brief's "Silver: >95 % of the integration" is slightly off: the bar is per module. The
library is not counted for core (it is a separate package), but the proposal wants it tested
to the same bar. In the fork, the library is the weakest part: `connection.py` 74 % with 323
missed lines, more than 40 % of all missed lines. This is the strongest argument for the
wire-level fake Miniserver: those lines are reconnect, close-code and token paths that mocks do
not reach. Effort: **L**, but part of the planned test kit.

### 5.2 Strict typing

| Scope | Lines | `--strict` errors | Per kLOC | Top error codes |
|---|---|---|---|---|
| Integration (`custom_components/loxone` minus library) | 13,368 | 1,148 | 86 | no-untyped-def 412, no-untyped-call 347, **attr-defined 205**, type-arg 53, arg-type 37 |
| Library (`pyloxone_api`) | 3,967 | 138 (28 in the `__main__` CLI) | 35 | no-untyped-def 42, type-arg 21, no-untyped-call 18, misc 17 |

`attr-defined` is not a missing annotation. It comes from the design: `LoxoneEntity.__init__`
copies every key of the raw control dict onto the instance (`setattr` loop, `__init__.py`
≈1310-1322, marked `@DynamicAttrs`), so mypy cannot know `self.states`, `self.details` and the
rest (top offenders: `LoxoneAlarm` 21, `LoxoneJalousie` 12, `LoxoneDigitalSensor` 12). Even in
default mode mypy reports 139 errors, real type mistakes among them.

**Verdict.**
- **Integration: rewrite.** Making it strict means replacing the kwargs-to-attribute model with
  typed control objects, which is the proposal's rewrite. Retrofitting it in the fork would cost
  more than the rewrite (estimate 15–20 days) and keep the structure the proposal wants to drop.
- **Library: incremental port.** Most of the 138 errors are missing annotations. Annotate while
  porting into `aioloxone` (1–2 days); the transport rewrite in §6 removes the websockets-specific
  ones anyway. Run mypy `--strict` in CI from the first commit, ship `py.typed` (absent today), and
  type `type LoxoneConfigEntry = ConfigEntry[LoxoneRuntime]` everywhere hassfest would look: all
  entry functions in `__init__.py`, every platform `async_setup_entry`, diagnostics and
  `async_get_options_flow`.

---

## 6. `inject-websession`: from `websockets` to aiohttp

The rule asks that the library accept HA's session and that **all** HTTP go through it. Its only
exception is "no HTTP requests (Modbus, Bluetooth, raw TCP)", which a websocket over HTTP(S)
does not meet. Today the bootstrap GETs use HA's session, but the long-lived websocket does not.

| Topic | Today (`websockets` 14–16) | With `session.ws_connect` (aiohttp, ships with HA) |
|---|---|---|
| Session / TLS | Own `SSLContext`, CERT_NONE when `verify_ssl` is off (`connection.py:553-561`) | `async_get_clientsession(hass, verify_ssl=…)`, or `async_create_clientsession` if Loxone cloud cookies must stay isolated; per-request `ssl=False` |
| Keepalive | `ping_interval=None`; the Loxone 30 s keepalive is the liveness signal (`connection.py:270-299`) | `heartbeat=None`, `autoping=True` (still answers server pings) |
| Size limits | `max_size=MAX_WEBSOCKET_MESSAGE_SIZE` | `max_msg_size=` (default 4 MiB; set it to at least today's value) |
| Compression | `compression=None` | `compress=0` |
| Timeouts | `open_timeout`, `close_timeout`, `asyncio.wait_for` | `ClientWSTimeout(ws_receive=None, ws_close=…)` plus `ClientTimeout` for the handshake |
| Receive loop | `await conn.recv()` returns str/bytes; `ConnectionClosed` | `async for msg in ws`: `WSMsgType.TEXT/BINARY/CLOSE/CLOSED/ERROR`; the close code is `ws.close_code` |
| Close-code policy | `raise_if_fatal_close(ConnectionClosed)` (`connection.py:137`), `ConnectionClosedOK/Error` branches (`:740, 1363, 1455`) | Rewrite over `ws.close_code` and `msg.type`; same table of fatal codes |
| Errors | `InvalidURI`, `WebSocketException`, `OSError` (`:1956-1960`, `:2041`) | `WSServerHandshakeError`, `ClientConnectorError`, `ClientError`, `TimeoutError` |
| Debug framing | `LoxoneClientConnection` subclass logs every frame (`websocket_protocol.py:28-44`) | Log in the receive loop; drop the subclass |
| Tests | — | `aiohttp.test_utils` / `aiohttp.web` gives the fake Miniserver the same stack the client uses |
| Requirements | `websockets>=14,<16` + `pycryptodome` | `websockets` goes away. HA also ships `cryptography==48.0.1`, so replacing pycryptodome (AES-CBC, RSA PKCS#1 v1.5, HMAC-SHA1/256) leaves **no** extra wheel to install |

Risks: Loxone frames come as a binary header followed by the payload frame, which aiohttp
delivers as separate messages, the same as today; there is no protocol change. The
`remotecontrol` subprotocol is not used today and is not needed. The real work is the
close-code and reconnect state machine, which is the library's most valuable and least tested
code (74 %). Effort: **M** (3–4 days, including the fake-server tests).

---

## 7. Build list for the new project

### 7.1 What the architecture gives for free

These follow from proposal §3 if the design is followed. They still need a test each.

| Rule | Delivered by |
|---|---|
| `appropriate-polling` (exempt), `async-dependency`, `entity-unavailable`, `log-when-unavailable` | Library supervisor with `subscribe_connection` that logs once at info |
| `common-modules`, `entity-event-setup`, `has-entity-name`, `entity-unique-id` | One generic `LoxoneEntity` in `entity.py`, with per-UUID library callbacks through `async_on_remove` |
| `runtime-data`, `test-before-setup`, `config-entry-unloading` | Typed `LoxoneRuntime` dataclass; the library's exceptions map to `ConfigEntry*`; `async_unload_platforms_or_raise` |
| `entity-category`, `entity-device-class`, `entity-disabled-by-default`, `parallel-updates` | Declarative `EntityDescription` registry; one `PARALLEL_UPDATES` line per platform |
| `docs-supported-functions` | Generated from the registry |
| `integration-owner` | Manifest |

### 7.2 What needs dedicated work, in order

| Tier | Work item | Rules | Effort |
|---|---|---|---|
| **Bronze** | Library repository: PyPI trusted publishing, tags equal versions, sdist, `aioloxone==x.y.z` pin | `dependency-transparency` | 1–2 d |
| | Config flow (user step with `data_description`, abort without a serial) and tests to 100 %, every error recovering | `config-flow`, `config-flow-test-coverage`, `unique-config-entry`, `test-before-configure` | 2 d |
| | `services.py` registered in `async_setup`, never removed, `service.async_get_config_entry`; entity services through `async_register_platform_entity_service` | `action-setup` | 0.5 d |
| | `brand/` folder, manifest `categories` | `brands` | 0.5 d |
| | Documentation skeleton in template order: intro, installation, removal, actions | `docs-high-level-description`, `docs-installation-instructions`, `docs-removal-instructions`, `docs-actions` (+ `docs-triggers` if triggers ship) | 1 d |
| | **Bronze total** | | **≈ 5–6 d** |
| **Silver** | Command path that awaits the Miniserver's `LL` reply and raises `HomeAssistantError` on failure, timeout or disconnect; no bus fallback | `action-exceptions` | 2 d |
| | Reauth with `_get_reauth_entry`, `_abort_if_unique_id_mismatch`, password-only form; **no update listener** (`OptionsFlowWithReload`) | `reauthentication-flow` | 0.5 d |
| | Fake Miniserver + per-module coverage > 95 % (library to the same bar) | `test-coverage` | 6–8 d |
| | Docs: setup fields and options | `docs-installation-parameters`, `docs-configuration-parameters` | 0.5 d |
| | **Silver total** | | **≈ 9–11 d** |
| **Gold** | DHCP discovery (`504F94*`, `registered_devices`), confirm step, `/jdev/cfg/apiKey` probe, host update | `discovery`, `discovery-update-info` | 1.5 d |
| | Reconfigure step | `reconfiguration-flow` | 0.5 d |
| | Full `DeviceInfo` (serial, MAC connection, model_id, hw/sw, configuration_url from `data`), child devices | `devices` | 1 d |
| | Structure-file diff on `lastModified`: add, remove and update entities live | `dynamic-devices`, `stale-devices` | 3 d |
| | `strings`/`en.json` entity names, `icons.json`, translated exceptions | `entity-translations`, `icon-translations`, `exception-translations` | 2–3 d |
| | Device diagnostics, redaction tests (incl. NFC codes); repairs reviewed for actionability, `config_entry_id=` | `diagnostics`, `repair-issues` | 1 d |
| | Docs: supported and unsupported devices, compatibility matrix, data updates, examples, use cases, troubleshooting, limitations | 7 `docs-*` rules | 3 d |
| | **Gold total** | | **≈ 13–15 d** |
| **Platinum** | aiohttp websocket transport, HA session for HTTP and WS (§6), cryptography instead of pycryptodome | `inject-websession` | 3–4 d |
| | `py.typed`, mypy `--strict` in CI for library and integration from day one, typed config entry everywhere | `strict-typing` | 2–3 d up front, then about 10 % on every feature (vs 15–20 d to retrofit) |
| | **Platinum total** | | **≈ 5–7 d** |

**Total IQS-specific work: about 32–39 working days (6½–8 weeks).** This is not on top of the
proposal's 8–11 weeks: most of it is the same work (config flows, test kit, transport,
translations), done to the rule's exact wording. The items the functional plan does not already
contain are `docs-*` (≈ 4 d), the Gold translation pass (≈ 3 d), and the self-check suite (§7.3,
≈ 2 d).

### 7.3 Rules that only core can enforce, and the custom substitute

Hassfest skips `quality_scale.yaml` for custom integrations, and the pylint plugin does not work
outside core (§1). The project should keep
`custom_components/loxone_miniserver/quality_scale.yaml` in core's format, copied from
`script/scaffold/templates/integration/integration/quality_scale.yaml`. The file is harmless for
users and ready for a core PR. A test module `tests/test_quality_scale.py` then re-implements
the checks:

| Core check | Custom substitute (pytest unless noted) |
|---|---|
| hassfest: file lists all 54 rules, valid statuses, `exempt` has a comment, the target tier's rules are all done or exempt | Vendored copy of `tiers.json`; assert the set of rule ids, statuses, and comments |
| hassfest `config-flow`, `discovery`, `reconfiguration-flow`, `unique-config-entry` | Manifest has `config_flow: true` and a `dhcp` key; AST check for `async_step_dhcp`, `async_step_reconfigure`, `async_set_unique_id` + `_abort_if_unique_id_configured` |
| hassfest `runtime-data` + `strict-typing` (typed entry) | AST: `async_setup_entry` assigns `entry.runtime_data`; every entry point, platform setup, diagnostics and options flow annotates `…ConfigEntry` |
| hassfest `strict-typing` (`.strict-typing`, `py.typed` of requirements) | CI job `mypy --strict` on both packages; a test that `importlib.resources.files("aioloxone") / "py.typed"` exists |
| hassfest `test-before-setup` | AST: raises a `ConfigEntry*` exception or awaits first refresh; plus behaviour tests |
| pylint `missing-parallel-updates` | AST: every platform module defines `PARALLEL_UPDATES` |
| pylint `exception-not-translated`, `…-translation-key-missing`, `…-placeholder-mismatch` | AST: every `HomeAssistantError`/`ServiceValidationError` raise has `translation_domain` + `translation_key` and no message; the key exists in `translations/en.json` with matching placeholders |
| pylint `mdi-icon-not-found`; hassfest `icons.json` validation | No `_attr_icon` in Python; every `mdi:` in `icons.json` is in a vendored MDI list. This would have caught `sensor.py:1913, 1958` |
| pylint `log-and-raise`, `use-runtime-data`, `missing-has-entity-name`, `missing-entity-unique-id`, `config-flow-field-not-translated`, `tests-config-flow-unique-id` / `-error-recovery` | AST tests; a translation test that every schema key has `data` and `data_description` |
| Codecov 100 % on `config_flow.py` / `diagnostics.py`; review > 95 % per module | A test reading `coverage.json`: fail if any module ≤ 95 % or the two files < 100 % |
| Review of the `docs-*` rules | Headings test against `docs/integration.md` in template order (§3) |
| Review of `brands` | Test that `brand/icon.png` exists and that its PNG header says 256×256 (and the @2x/logo bounds) |
| Hassfest manifest / translations, HACS validation | Keep `home-assistant/actions/hassfest` and `hacs/action` in CI (the fork already runs both) |

Optional: a CI job that checks out core, copies the integration to
`homeassistant/components/loxone_miniserver/` and runs
`python -m script.hassfest --integration-path …` plus pylint with the plugin. It gives the real
validators at the cost of a heavy job. Worth it before a core submission, not for every push.

---

## 8. Side findings that affect the fork now

1. **Reauth breaks in HA 2026.12.** The fork has an update listener (`__init__.py:999`) and calls
   `async_update_reload_and_abort` in reauth (`config_flow.py:445`). HA 2026.8 already calls
   `report_usage(... "has an update listener and should use it for scheduling a reload",
   breaks_in_ha_version="2026.12.0")`, and the same check is still in core `dev`
   ([blog 2026-05-07](https://contributors.home-assistant.io/blog/2026/05/07/config-entry-listener-together-with-reloading-methods/)).
   Fix in the fork: `async_update_and_abort` (the listener reloads), or drop the listener in favour
   of `OptionsFlowWithReload`.
2. **Two icons that do not exist** (`mdi:notifications` at `sensor.py:1913`, `mdi:dashboard` at
   `sensor.py:1958`) render as blanks.
3. **`configuration_url`** of the Miniserver device reads the host from `options`
   (`miniserver.py:126-131`), but entry v5 keeps it in `data`.
4. **Commands are fire-and-forget** (`__init__.py:1493`): a failed send is only logged, and the
   UI shows success. Relevant to users' top complaint, reliability (R5).
5. **Dependency range drift:** the manifest says `websockets>=14,<16`, but the dev venv runs 17.1,
   so CI and users test different versions.
6. **R2 correction:** hassfest does not read `quality_scale.yaml` for custom integrations
   (`quality_scale.py:2040`).
