# WP-B.3: entry.py, typed runtime_data, hub device, availability, test harness

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.3-entry-runtime-harness` off `main` |
| Depends on | WP-B.1, WP-A.7, WP-A.8 (merged; `aioloxone.MiniserverClient`, `aioloxone.testing.FakeMiniserver`, `aioloxone.structure.Structure`) |
| Runs in parallel with | WP-B.2, WP-A.13, WP-A.14, WP-A.15; must not run with WP-B.4 or WP-B.5 (they build on this harness) |
| Size | M (≈ 2 days) |
| Owner | none |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.3 -b wp/B.3-entry-runtime-harness main
cd ~/github/wt/ha-loxone-miniserver-B.3
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`; the library's `docs/contract.md`
(`~/github/aioloxone/docs/contract.md`, WP-A.2); in the fork
(`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/02-ha-best-practices.md` §2.2, §2.5 (migrations,
return `None`), §2.6, §2.7, §3; `docs/rework/research/07-platinum-gap-audit.md`
§2 rows `runtime-data`, `test-before-setup`, `config-entry-unloading`,
`log-when-unavailable`, `devices`, `inject-websession`, and §8.1, §8.3;
`docs/rework/research/01-current-state-audit.md` §1.2, §1.4, §2.2 items 7–8,
§2.4, §3.3; `docs/incidents/2026-09-02-401-during-miniserver-reboot.md`.

## Goal

The integration connects to a Miniserver through `aioloxone`, exposes the
connection as typed runtime data, registers the hub device, and gives
every later WP a wire-level test harness on the real `hass` fixture.

1. `async_setup_entry` builds an `aioloxone.MiniserverClient` on Home
   Assistant's aiohttp session, runs the HTTP bootstrap (structure
   loaded), maps library errors to `ConfigEntryNotReady`,
   `ConfigEntryAuthFailed` (reauth starts) and `ConfigEntryError`, all with
   translation keys and **no log before raising**.
2. The websocket session starts only after the platforms are forwarded
   (fork #527 behaviour), as a background task owned by the entry.
3. `entry.runtime_data` is a `LoxoneRuntime` dataclass; the alias
   `type LoxoneConfigEntry = ConfigEntry[LoxoneRuntime]` is used in every
   signature. Nothing goes into `hass.data[DOMAIN]`; nothing is stamped
   onto the `ConfigEntry` object.
4. Availability comes from one connection signal; the loss is logged once
   at **info** and the recovery once (R7 `log-when-unavailable`; the fork
   logs at warning, `coordinator.py:250-269`).
5. Token changes are persisted into `entry.data` without a reload; there
   is **no update listener** at all (the fork's listener plus
   `async_update_reload_and_abort` breaks in 2026.12, R7 §8.1). Unload
   never kills the token.
6. The hub device has full `DeviceInfo` (dataclass, 2026.11).
7. A test harness every later B-WP uses (below), plus stub hooks for
   takeover (C.3) and dynamic devices (B.25).

## Inputs

### Port from (fork at `d266d8e`; port behaviour, not structure)

- `custom_components/loxone/__init__.py`: `async_setup_entry` `:857-1072`
  (order of steps, unique-id stamping `:972-975` must become an abort in
  the flow instead, B.4), `run_loxone_session` `:1020`,
  `async_unload_entry` `:169-233`, `_persist_token_and_close` `:796`,
  `_entry_config_snapshot` `:841` (the token-only-write rule becomes "no
  listener"), the auth-failure tracker `:634-720` (the bounded escalation
  now lives in the library, A.7; the integration only reacts to
  `AuthRequired`), firmware repair `:759-795` (keep the check, B.29 owns
  the issue text).
- `custom_components/loxone/coordinator.py`: `_on_token_changed` /
  `_persist_token_data` `:135-195`, `_async_setup` `:196-244`,
  `set_connected_state` `:250-269`, `handle_message` `:271-322` (the bus
  firehose is **not** ported; entities subscribe per uuid, B.5).
- `custom_components/loxone/miniserver.py:56-138`: hub device fields;
  `configuration_url` must read the host from `entry.data` (R7 §8.3 bug).
- `custom_components/loxone/helpers.py:140-230`: `loxone_via*` attributes
  on the entry (do not port; use `runtime_data.hub_device_id`).
- `custom_components/loxone/system_health.py` (B.29 owns the new one).
- Fork tests to mine for cases: `tests/conftest.py:29-215`
  (`mock_connection.feed`, `drop`, `sent`), `tests/test_init.py`,
  `tests/test_setup_retry.py`, `tests/test_reconnect.py`,
  `tests/test_runtime_data.py`, `tests/test_multi_instance.py` (shifted
  second fixture), `tests/test_connection_lifecycle.py`,
  `tests/test_ha_2026_11_compat.py`.
- Fixture: `tests/fixtures/LoxAPP3.json` (hand-written, synthetic, 41
  control types; copy verbatim to `tests/fixtures/LoxAPP3.json` here and
  freeze it, README §2).

### Code from earlier WPs

- A.2 `aioloxone.contract` (`MiniserverSession`, `ConnectionState`,
  events `ConnectionEvent`, `StructureChanged`, `AuthRequired`,
  `TokenChanged`), `aioloxone.errors`.
- A.6/A.7 `aioloxone.MiniserverClient(session, host, port, username,
  password, *, use_tls, ssl_context, token, token_callback)` (use the
  names A.6/A.7 actually exported; read their docs).
- A.5 `aioloxone.testing.FakeMiniserver` and its pytest fixture.
- A.8 `aioloxone.structure.Structure`, `MsInfo`.
- B.1 `const.py`, `strings/`, `scripts/build_strings.py`.

## Deliverables

- `custom_components/loxone_miniserver/runtime.py`:
  `@dataclass class LoxoneRuntime` with `client`, `structure`,
  `hub_device_id: str`, `serial: str`, `connected: bool`,
  `add_entities: dict[Platform, AddEntitiesCallback]` (filled by platform
  setups, used by B.25), `unsubs: list[CALLBACK_TYPE]`;
  `type LoxoneConfigEntry = ConfigEntry[LoxoneRuntime]`; helper
  `signal_connection(entry_id) -> str` (dispatcher signal name, internal)
  or a small listener list on the runtime; pick one and document it.
- `custom_components/loxone_miniserver/entry.py`:
  `async_setup_entry`, `async_unload_entry`, `async_migrate_entry`
  (VERSION 1: only minor-version steps; raise `ConfigEntryError` with a
  translation key for unknown future versions), all returning `None` and
  raising on failure (R2 §2.5, 2026.11).
  - Session: `async_get_clientsession(hass, verify_ssl=entry.data["verify_ssl"])`;
    if the library needs an isolated cookie jar for cloud access, use
    `async_create_clientsession` and say why in a comment. SSL contexts
    come from `homeassistant.util.ssl` (never built in the loop).
  - Order: build client → `await client.bootstrap()` (HTTP only) →
    `await takeover.async_adopt_if_needed(hass, entry)` → register hub
    device → `entry.runtime_data = …` → `async_forward_entry_setups` →
    `await dynamic.async_watch_structure(hass, entry)` → start the session
    with `entry.async_create_background_task(hass, client.run(), name=…)`.
  - Library events: `ConnectionEvent` → update `runtime.connected`, log
    once per flip at info, notify entities; `AuthRequired` →
    `entry.async_start_reauth(hass)`; `TokenChanged` →
    `hass.config_entries.async_update_entry(entry, data={**entry.data,
    **token_fields})` (keys: `token`, `token_valid_until`,
    `token_hash_alg`; never logged); `StructureChanged` → forwarded to
    `dynamic` (stub).
  - Unload: `await hass.config_entries.async_unload_platforms_or_raise(...)`
    (or the equivalent current API), then `await client.close()` (no token
    kill), run `unsubs`.
- `custom_components/loxone_miniserver/__init__.py`: thin; delegates to
  `entry.py`; `async_setup` stays (B.28 adds services there).
- `custom_components/loxone_miniserver/devices.py` (B.5 extends it):
  `hub_device_info(structure, api_info, entry) -> DeviceInfo` with
  identifiers `{(DOMAIN, serial)}`, connections
  `{(CONNECTION_NETWORK_MAC, mac)}` (serial = MAC without colons, R4 §2.2),
  manufacturer `Loxone`, `model` from `msInfo.miniserverType` (0 Gen 1,
  1 Go Gen 1, 2 Gen 2, 3 Go Gen 2, 4 Compact), `model_id`, `sw_version`
  from `/jdev/cfg/apiKey` `version` (msInfo has no firmware on 17, R4
  §2.4), `serial_number`, `name` from `msInfo.msName`,
  `configuration_url` built from `entry.data` host/port/TLS.
- `custom_components/loxone_miniserver/takeover/__init__.py`:
  `async def async_adopt_if_needed(hass, entry) -> None: return None`
  with a docstring "filled by WP-C.3". `custom_components/loxone_miniserver/dynamic.py`:
  `async def async_watch_structure(hass, entry) -> None` and
  `async def async_handle_structure_changed(hass, entry, event) -> None`,
  both no-ops with "filled by WP-B.25".
- Exceptions in `strings/en/exceptions.json`: `cannot_connect`,
  `invalid_auth`, `user_blocked`, `user_disabled`, `firmware_unsupported`,
  `unknown_entry_version`, `not_implemented` removed.
- `tests/conftest.py` (owned by this WP; later WPs only add fixtures in
  their own `tests/<area>/conftest.py`):
  - `loxapp3` (session-scoped, deep-copied per test) loaded from
    `tests/fixtures/LoxAPP3.json`;
  - `loxapp3_with(*overlays: str | dict) -> dict`: deep-merges
    `tests/fixtures/controls/<name>.json` files (or dicts) into
    `controls`, the way the fork's WP-7.3 module overrides did;
  - `fake_miniserver`: the `aioloxone.testing.FakeMiniserver` on
    `aiohttp`'s test server with the fixture structure, credentials
    `test`/`test`, serial `504F94000001` (synthetic);
  - `mock_config_entry` (`MockConfigEntry` with `data` pointing at the
    fake server's host/port, `unique_id` = serial);
  - `setup_integration(hass, entry, *, platforms=None)`: patches
    `PLATFORMS` when a test wants one platform (bosch_alarm pattern, R2 §3),
    sets up, waits for the session to reach `CONNECTED`;
  - `feed(uuid, value)` and `feed_text(uuid, text)`: push a value/text
    event **through the fake server's websocket**, then
    `await hass.async_block_till_done()`;
  - `sent_commands()`: the commands the fake server received, decrypted,
    secrets redacted;
  - `drop_connection(close_code=None)` / `stall_connection()`: fault
    injection passthroughs.
- `tests/test_entry.py` and `tests/test_runtime.py` (cases below).
- `quality_scale.yaml`: flip `runtime-data`, `test-before-setup`,
  `config-entry-unloading`, `log-when-unavailable`, `async-dependency`,
  `inject-websession` to `done` (B.2 table) once their checks pass.

## Semantics and evidence

| Rule | Tag | Source | Where | Live check |
|---|---|---|---|---|
| Open the websocket only after platforms are ready | [O] fork | upstream #527, R1 §3.1 bootstrap row | `entry.py` order | – |
| Token persisted on every change, not killed on reload | [O] fork | R1 §3.1 token row, `coordinator.py:135-195` | `TokenChanged` handler | – |
| Transient 401 during a Miniserver reboot must not start reauth at once | [O] incident | `docs/incidents/2026-09-02-…`; A.7 owns the window | only react to `AuthRequired` | – |
| Firmware version from `/jdev/cfg/apiKey`, not msInfo | [O] | R4 §2.4 | `hub_device_info` | – |
| serial = MAC without colons | [O] | R4 §2.2 | hub connections | `LC-B.3-1` read-only: compare the house's `msInfo.serialNr` with the router's MAC (owner, ipscope) |
| HA logs `ConfigEntryNotReady` itself; log-and-raise is a violation | [D] rule | R7 `test-before-setup` | `entry.py` | – |
| Options listener + reload helpers break in 2026.12 | [D] blog | R7 §8.1 | no listener; options via `OptionsFlowWithReload` (B.4) | – |

## Tests (real `hass`, fake Miniserver, no patched HA APIs)

- Setup succeeds; `entry.runtime_data` is a `LoxoneRuntime`; hub device
  fields (identifier, MAC connection, model from `miniserverType`,
  `configuration_url` from `entry.data`).
- Fake server unreachable → `ConfigEntryState.SETUP_RETRY`; no
  `ERROR`/`WARNING` record from this integration during the attempt
  (assert `caplog`).
- Wrong password → `SETUP_ERROR` with reauth flow in progress
  (`hass.config_entries.flow.async_progress()`).
- User blocked (fake closes 4003) after setup → reauth started, entities
  stay unavailable, no reconnect storm (count connection attempts).
- `drop_connection()` → `runtime.connected` false, one info log; the fake
  accepts the reconnect → true, one info log; exactly two log lines.
- Token refresh on the fake → `entry.data["token"]` updated, entry not
  reloaded (track `async_setup_entry` call count), no token in any log.
- Unload → `NOT_LOADED`, websocket closed, no `killtoken` sent, no pending
  tasks (`hass.async_block_till_done` and assert the session task done).
- Two entries against two fake servers with disjoint structures
  (`loxapp3_with` + uuid shift, fork `tests/test_multi_instance.py`
  idea): unloading one leaves the other connected.
- Migration: an entry at `VERSION 2` → `MIGRATION_ERROR` with translated
  reason.
- Harness self-tests: `feed()` reaches a subscriber registered on
  `runtime.client`; `sent_commands()` sees a command sent through the
  client.
- **Non-vacuity proof:** (1) start the session before forwarding the
  platforms and run a test that asserts no value is pushed before the
  platforms are set up; (2) add a `_LOGGER.warning` before the
  `ConfigEntryNotReady` raise; (3) log the loss at warning; (4) reload on
  token change. Each must fail a test; restore; record in commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: "Connects to the Miniserver; the
  Miniserver appears as a device" in prose voice.
- `docs/development.md`: a "Test harness" section documenting every
  fixture above with a 10-line example; later prompts point here.
- `LIVE-CHECKS.md`: `LC-B.3-1`.

## Out of scope

Entities and the registry (B.5), the config flow (B.4), services (B.28),
diagnostics/system health/repairs (B.29), structure diff (B.25), takeover
(C.*). Do not implement any platform.

## Rules

- Do not push, tag, publish or open anything on GitHub; never contact the
  Miniserver or the owner's Home Assistant; never use `mcp__loxone__*`.
- No workaround for a library bug in the integration (R9 §6.4): if
  `aioloxone` lacks something, stop and report the exact gap.
- Secrets never in logs, events or test output.
- Small commits (`feat(entry): …`, `test(harness): …`), no
  `Signed-off-by`, each ending with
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

README §4.8, plus: the library API names you used (so B.4/B.5 can rely
on them), any library gap found, the harness fixture list, which
quality-scale rules you flipped.
