# WP-B.28: Services

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.28-services` off `main` |
| Depends on | WP-B.5 (command path), WP-B.8 (cover entity methods), WP-B.21 (audio-zone entity methods), WP-B.4 (merged) |
| Runs in parallel with | WP-B.26, WP-B.27, C.2/C.3 (this WP owns `services.py`, `services.yaml`, `strings/*/services.json`, `icons/services.json`) |
| Size | S–M (≈ 1.5 days) |
| Owner | none |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.28 -b wp/B.28-services main
cd ~/github/wt/ha-loxone-miniserver-B.28
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`; in the fork
(`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/07-platinum-gap-audit.md` §2.1 `action-setup`,
§2.2 `action-exceptions`, §7.2 (Bronze/Silver rows);
`docs/rework/research/02-ha-best-practices.md` §2.8;
`docs/rework/research/08-domain-switch-workplan.md` §1.1 (service rows),
§4.1 (legacy aliases C.6 will register on top of these services);
`docs/rework/research/01-current-state-audit.md` §4.4.

## Goal

1. All actions are registered once in `async_setup` (never in
   `async_setup_entry`, never removed on unload, R7 `action-setup`) from
   `services.py: async_setup_services(hass)`.
2. Hub-wide actions take a `config_entry_id` (or resolve the entry from a
   `device_id`/entity target), check that the entry is **loaded**, and
   raise translated `ServiceValidationError` otherwise.
3. Every action awaits the Miniserver's reply through the B.5 command
   path and raises translated `HomeAssistantError` on failure: no
   fire-and-forget (R7 `action-exceptions`).
4. Entity services are registered through
   `service.async_register_platform_entity_service` in `async_setup`, not
   per platform (R7 §7.2 row `action-setup`).
5. `services.yaml` with selectors, `strings` with names/descriptions,
   `icons.json` service icons.
6. A constant `LEGACY_SERVICE_MAP` for C.6, mapping each fork service to
   its new action.

### Actions

| New action | Kind | Fields | Replaces (fork) |
|---|---|---|---|
| `send_command` | hub | `config_entry_id` (optional when the target is a device), `uuid` xor `device_id`, `value` | `loxone.event_websocket_command` (`uuid` xor `device`) |
| `send_secured_command` | hub, admin (`async_register_admin_service`) | as above + `code` (password selector, never logged) | `loxone.event_secured_websocket_command` |
| `sync_areas` | hub | `config_entry_id`, `create_areas` (bool) | `loxone.sync_areas` |
| `enable_sun_automation`, `disable_sun_automation`, `quick_shade` | cover entity | – | same names, `required_features` from B.8's feature constants |
| `play_favorite`, `say` (TTS) | media_player entity (AudioZoneV2) | `favorite_id`; `message`, `volume` | new (R4 §4 Audioserver phase 1); only if B.21 implemented the methods, else leave out and report |

`loxone.reload` is **not** recreated: Home Assistant's
`homeassistant.reload_config_entry` does the same; C.6 aliases it.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/__init__.py:236-351`:
  `_loxone_coordinator_by_uuid` `:236`, `_resolve_outbound_target`
  `:245-289` (the routing contract: a uuid must belong to the entry's
  structure; `device` resolves to the control uuid), handlers `:304-327`,
  `sync_areas_with_loxone` `:361-399`, registration `:290-302`, removal on
  last unload `:224-232` (do **not** port the removal).
- `custom_components/loxone/services.yaml` (97 lines; fields and
  selectors), `const.py:160-170` (feature bits, names),
  `cover.py:185-209` (entity-service registration per platform, to move).
- Fork tests: `tests/test_service_smoke.py`,
  `tests/test_no_sync_service_handlers.py` (all handlers async).

### Code from earlier WPs

B.5 `commands.async_send`, error keys; B.8 `SUPPORT_SUN_AUTOMATION`,
`SUPPORT_QUICK_SHADE` (or the names B.8 used) and entity methods; B.21
media-player methods; B.3 runtime (structure for uuid ownership).

## Deliverables

- `services.py`: `async_setup_services(hass)`, handlers, schemas,
  `LEGACY_SERVICE_MAP = {"event_websocket_command": ("loxone_miniserver",
  "send_command", {"device": "device_id"}), ...,
  "reload": ("homeassistant", "reload_config_entry", {"entry_id":
  "entry_id"})}` (field renames included).
- `__init__.py`: `async_setup` calls `async_setup_services`.
- `services.yaml`, `strings/en/services.json`, `icons/services.json`.
- `strings/en/exceptions.json` additions: `entry_not_loaded`,
  `uuid_not_in_structure`, `device_not_loxone`, `ambiguous_target`.
- Remove any per-platform entity-service registration left in `cover.py`
  (coordinate: B.8 is merged; edit only the registration lines).
- `quality_scale.yaml`: flip `action-setup`, `action-exceptions`.
- `tests/services/`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| A raw command reply `Code 200` proves nothing; the raw `send_command` cannot verify a state it does not know | [O] | R4 §2.8 | `send_command` returns the LL code as service response (`SupportsResponse.OPTIONAL`) and documents that it is not proof | – |
| Secured command: Code 500 = wrong visualisation password | [D] | R4 §2.6 | B.5 `secured_code_wrong` | – |
| Only uuids of this Miniserver's structure are accepted | [O] fork | `__init__.py:245-289` | `_resolve_target` | – |
| Service registration must survive unloading the last entry | [D] rule page | R7 `action-setup` | `async_setup` | – |

## Tests (real `hass`, fake Miniserver, `hass.services.async_call(..., blocking=True)`)

- Every action happy path; `send_command` with `return_response=True`
  returns the code.
- Entry not loaded → `ServiceValidationError entry_not_loaded`; unknown
  uuid → `uuid_not_in_structure`; both `uuid` and `device_id` → schema
  error; a device of another integration → `device_not_loxone`.
- Fake replies `Code 500` to a secured command →
  `HomeAssistantError secured_code_wrong`; the code never appears in
  `caplog`.
- Unload the only entry → services still registered.
- Cover entity services only target Jalousies with the feature (Gate and
  Window entities are rejected by `required_features`).
- `sync_areas` assigns areas from Loxone rooms; `create_areas=False`
  leaves unknown rooms alone.
- All handlers are coroutines (port `test_no_sync_service_handlers.py`).
- **Non-vacuity proof:** register services in `async_setup_entry` and
  remove them on unload; swallow a command error; drop the
  uuid-ownership check. Each must fail a named test; record in commit
  bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: actions with their fork names in prose
  voice ("`loxone.event_websocket_command` is now
  `loxone_miniserver.send_command`").
- `docs/integration.md` "Actions": one subsection per action (C.9
  polishes; `docs-actions`).

## Out of scope

The legacy `loxone.*` aliases and their deprecation (C.6), new actions
beyond the table, integration triggers (`triggers.yaml`).

## Rules

- Do not push, tag, publish or open anything on GitHub; never contact the
  Miniserver or the owner's Home Assistant; never use `mcp__loxone__*`.
- Small commits (`feat(services): …`), no `Signed-off-by`, each ending
  with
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
uv run python scripts/check_coverage.py --report
L=~/github/aioloxone/src
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q          # HA 2026.11.0b0
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # HA 2026.9.1, only if D2 floor <= 2026.9
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q   # HA 2026.8.1, only if D2 floor <= 2026.8
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker runs
```

## Report

README §4.8, plus: the final `LEGACY_SERVICE_MAP` (C.6 consumes it),
whether the media actions shipped, and every action's response support.
