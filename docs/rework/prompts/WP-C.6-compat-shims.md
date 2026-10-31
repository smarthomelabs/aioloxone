# WP-C.6: Compatibility shims: service aliases and legacy events

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/C.6-compat-shims` off `main` |
| Depends on | WP-C.3 (taken-over entries exist), WP-B.28 (the new services the aliases forward to), both merged |
| Runs in parallel with | C.4 (C.4 calls this WP's removal API; if C.4 merged first, replace its no-op bodies in `takeover/shims.py`), C.5, C.9 |
| Size | M (≈ 1.5 days) |
| Owner | decision **D11** (default on for taken-over entries, one minor release, then a deprecation issue). If unanswered, use it and say so |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-C.6 -b wp/C.6-compat-shims main
cd ~/github/wt/ha-loxone-miniserver-C.6
```

Read first: `AGENTS.md`, `.agents/skills/takeover-migration/SKILL.md`,
`.agents/skills/ha-integration-dev/SKILL.md`, `.agents/skills/ha-testing/SKILL.md`;
in the fork `docs/rework/research/08-domain-switch-workplan.md` §1.1 (rows
for services and events), §4.1, §4.2, §2.5 step 1; R6 §6.4.

## Goal

Taken-over users' automations keep working for one minor release while the
`takeover_review` issue (C.5) tells them what to change:

1. `loxone.<service>` aliases forward to the new services, only when no
   `loxone` entry is loaded and nobody else owns the service.
2. An opt-in (default on for taken-over entries, unavailable for fresh ones)
   fires the legacy `loxone_event` and `loxone_nfc_auth` events, never with
   NFC credential states.
3. User-fired `loxone_send` / `loxone_send_secured` events are honoured for
   uuids of this Miniserver, while no `loxone` entry is loaded.
4. All of it can be removed cleanly (rollback, option off) and raises a
   deprecation issue after 3 months.

## Inputs

### Port from the fork (`d266d8e`)

- Services and their fields: `custom_components/loxone/services.yaml`;
  routing contract (`uuid` xor `device`) `__init__.py:246-283`
  (`_resolve_outbound_target`); domain services `:290-351` with the
  `has_service` guard at `:301`; cover entity services `cover.py:189-203`,
  names in `const.py:168-170`.
- Event payloads (R1 §4.4): `loxone_event` = `{<uuid>: value, …, entry_id}`
  plus `keep_alive`; `loxone_nfc_auth` = `uuid, name, user, code_date,
  entry_id` (fork `sensor.py:688` `nfc_auth_event_payload`, fired at `:782`).
- Inbound listener filtered by known uuids: fork `__init__.py:1086-1129`.
- Credential stripping (1.1.1 hotfix): fork `pyloxone_api/redaction.py:57-92`
  (`redact_states`, `redacted_state_uuids`) and
  `tests/test_111_nfc_credential_leak.py`; in the new stack the redacted set
  comes from `aioloxone` structure (A.8).

### Research

- R8 §4.1 code sketch (`LEGACY_SERVICES`, gating with
  `hass.config_entries.async_loaded_entries` (`core:homeassistant/config_entries.py:2362`)
  and `hass.services.has_service` (`core:homeassistant/core.py:2741`),
  descriptions with `service.async_set_service_schema`
  (`core:homeassistant/helpers/service.py:611`), `context` forwarded,
  `blocking=True`).
- No alias for `loxone.refresh_token` (upstream only); listed by C.5.
- R8 §4.2: reuse the **same** event type so users' `recorder: exclude:
  event_types: [loxone_event]` keeps working (fork README:424-431).

### Code from earlier WPs

- `services.py` (B.28) service names and schemas; `takeover/adopt.py` (C.3)
  phase; C.4's calls `async_remove_legacy_aliases(hass)` and
  `async_remove_legacy_event_bridge(hass, entry)`; aioloxone subscription
  API (`subscribe_events` / per-uuid subscribe) through the entry's runtime.

## Deliverables

1. `takeover/shims.py`:
   - `LEGACY_SERVICES` mapping each old name to the new service (domain
     services `event_websocket_command`, `event_secured_websocket_command`,
     `sync_areas`, `reload`; cover entity services `enable_sun_automation`,
     `disable_sun_automation`, `quick_shade`), built from B.28's
     `services.LEGACY_SERVICE_MAP` (B.28 renamed the actions, e.g.
     `event_websocket_command` → `send_command`, `reload` →
     `homeassistant.reload_config_entry`, and some fields); never hard-code
     a second copy of the map.
   - `async_register_legacy_aliases(hass)`: skip entirely if any `loxone`
     entry is loaded; per service skip if `has_service("loxone", svc)`;
     forwarder awaits `hass.services.async_call(DOMAIN, new, data,
     blocking=True, context=call.context)`; `async_set_service_schema` with
     the old descriptions; called from `async_setup` **and** re-evaluated
     when any `loxone` entry unloads/loads (listen to
     `EVENT_COMPONENT_LOADED` / config-entry state changes is not available
     for foreign domains, so re-check on our own entry setup and on
     `homeassistant_started`).
   - `async_remove_legacy_aliases(hass)`: removes only the aliases this
     module registered (track them).
   - `LegacyEventBridge`: per taken-over entry with the option on, fires
     `loxone_event` with the fork payload shape and `entry_id`, and
     `loxone_nfc_auth` with the fork payload; **drops credential state uuids
     before firing** (proposal §3 rule 5, §9); listens to `loxone_send` /
     `loxone_send_secured` while no `loxone` entry is loaded and only for
     uuids in this Miniserver's structure; secured sends go through the
     secured-command path.
   - `async_remove_legacy_event_bridge(hass, entry)`.
2. Option `legacy_compat` (boolean) in `options_flow.py` (B.4 owns the
   module; add only this field and its strings): shown only for entries with
   `data.takeover`; default on (D11).
3. Deprecation: a `takeover_shims_deprecated` issue created when
   `now - takeover.adopted_at > 90 days` (store `adopted_at` in C.3's phase
   update if missing: add it here), with `breaks_in_ha_version` unset and a
   link to the migration guide.
4. Strings fragments for the option, the issue and the alias service
   descriptions.

## Semantics and evidence

| Rule | Tag | Source |
|---|---|---|
| Aliases only when no `loxone` entry is loaded and the service is free | design | R8 §4.1; fork `__init__.py:301` guard explains the collision |
| Reuse `loxone_event` type | design | R8 §4.2 |
| Never fire `lastcode`/`lasttag` | [O] fork 1.1.1 fix | fork `redaction.py`, `tests/test_111_nfc_credential_leak.py` |
| `loxone_send` only for known uuids | [O] fork | fork `__init__.py:1086-1129` |

## Tests (real `hass`, fake Miniserver, C.1 fixtures)

- Alias registered for a taken-over entry; calling
  `hass.services.async_call("loxone", "event_websocket_command", {"uuid": …,
  "value": "on"}, blocking=True)` reaches the fake Miniserver as the right
  `io` command; `context` is preserved (assert on the forwarded call's
  context id via a `call_service` event listener).
- Not registered when a stub `loxone` integration entry is loaded, or when
  `loxone.event_websocket_command` already exists.
- Cover alias calls the entity method on the right entity.
- Legacy events fired only for taken-over entries with the option on;
  payload shape equals the fork's; an `NfcCodeTouch` update with
  `lastcode`/`lasttag` never appears in any captured `loxone_event` (port
  the assertions of fork `tests/test_111_nfc_credential_leak.py`).
- `loxone_send` for a known uuid is sent; for an unknown uuid it is
  ignored; ignored while a `loxone` entry is loaded.
- Removal APIs leave no alias and no listener (`hass.bus.async_listeners()`
  counts).
- Deprecation issue appears with frozen time after 90 days (`freezer`).
- **Non-vacuity proof:** drop the credential filter; drop the loaded-entry
  gate; forward without `context`. Each fails a named test.

## Documentation

- `CHANGELOG.md` `## Unreleased`: the compatibility switch and when it goes
  away.
- `docs/decisions/C.6-shims.md` (D11 outcome, removal plan: deleted in the
  next minor release after the deprecation issue).

## Out of scope

Device-trigger aliases (none exist upstream or in the fork, R8 §0),
`loxone.refresh_token`, auto-group recreation, the fork bridge (C.8).

## Rules

- No push, tag, PR or posting. No live Miniserver or owner HA.
- Commits `feat(takeover): …`; end with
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

README §4.8, plus: the D11 default used, the alias/new-service field map,
and any old service whose fields could not be forwarded one to one.
