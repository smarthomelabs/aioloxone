# WP-C.8: Fork bridge release 1.2.0

| | |
|---|---|
| Repository | **the fork** `alxzndr/PyLoxone` (`~/github/PyLoxone`), domain `loxone` |
| Branch | `release/1.2.0-bridge` off `master` (`d266d8e`, release 1.1.1, or later) |
| Depends on | WP-C.2 merged in `ha-loxone-miniserver` (the `integration_discovery` contract: data `{"legacy_entry_id": …}` and `data.takeover.legacy_entry_id`/`phase` on new entries) |
| Runs in parallel with | C.7, C.9 (different repository) |
| Size | M (≈ 1.5 days) |
| Owner | ships the **same day** as `loxone_miniserver` 1.0, never before (R8 §7.1 "Order"); the owner tags and publishes |

You work in a git worktree of `alxzndr/PyLoxone` (a maintained fork of
`JoDehli/PyLoxone`):

```
F=~/github/PyLoxone
git -C $F fetch --all --prune
git -C $F worktree add ~/github/wt/PyLoxone-C.8 -b release/1.2.0-bridge master
cd ~/github/wt/PyLoxone-C.8
```

Read first: this repository's `CHANGELOG.md` (voice), `docs/fork-vs-upstream.md`,
and `docs/rework/research/08-domain-switch-workplan.md` §2.1 "Discovery card
from the bridge", §2.5 (rollback relies on step 4 below), **§2.6 (the
authority for this WP)**, §7.2 R2/R4; R6 §6.3 step 4, §7.3 (banner text).

## Goal

The fork's last feature-frozen release points users to Loxone Miniserver
and makes the takeover safe, with **no data changes**:

1. A non-fixable repair issue `moved_to_loxone_miniserver` linking the
   migration guide, created for every loaded entry.
2. A "Discovered: Loxone Miniserver" card when the new integration is
   installed (`integration_discovery` flow per legacy entry).
3. Refuse to set up an entry that has been taken over (unless rolled back),
   so a hand-re-enabled old entry cannot create `…_2` duplicates and a second
   websocket session (R8 §7.2 R4).
4. Register the domain services unconditionally, so a rollback always gets
   real services even if an alias lingered (R8 §2.5 step 1, §2.6 item 4).
5. README banner, release note, CHANGELOG.

## Current fork code

- `custom_components/loxone/__init__.py:400-426` `async_setup` (YAML issue,
  then `_async_register_domain_services`); `:290-351`
  `_async_register_domain_services` with the early return
  `if hass.services.has_service(DOMAIN, "event_websocket_command"): return`
  at `:301` (CORE-04); `:224-232` removes the services when the last entry
  unloads; `:857` `async_setup_entry` (first refresh at `:907`, auth
  escalation at `:934`).
- Repair issues and their translations: `__init__.py:409-418, 721-786`;
  `translations/{en,de,cs}.json` `"issues"` (en.json:174); tests
  `tests/test_repairs.py` (checks every language has every issue key).
- `manifest.json` `"version": "1.1.1"`; `CHANGELOG.md` header explains the
  release flow (`release` action turns the tagged section into notes).
- Test harness: `tests/conftest.py` `mock_connection` / `mock_entry` (real
  `hass`, real coordinator).

## What to build

1. **Issue** `moved_to_loxone_miniserver` in `async_setup_entry` (after a
   successful setup, `is_fixable=False`, `is_persistent=False`, severity
   warning, `learn_more_url` = the migration guide URL; use a constant
   `MIGRATION_GUIDE_URL` with the URL from the owner, default to the
   integration repository's `docs/migration.md` on GitHub under `<org>` (D3)
   and say in the report that the owner must confirm it). One issue for the
   domain (issue id without entry id), deleted when the last entry is
   removed.
2. **Discovery card**: in `async_setup_entry`, `try: await
   loader.async_get_integration(hass, "loxone_miniserver")`; on success
   `discovery_flow.async_create_flow(hass, "loxone_miniserver",
   {"source": SOURCE_INTEGRATION_DISCOVERY}, {"legacy_entry_id":
   entry.entry_id})`; `except IntegrationNotFound: pass`. Starting the flow
   loads only the new integration's `config_flow`
   (`core:homeassistant/config_entries.py:4423-4445`); the helper queues
   until HA has started and de-duplicates
   (`core:homeassistant/helpers/discovery_flow.py:38-82`). Nothing changes
   without the user's click.
3. **Refuse taken-over entries**: at the top of `async_setup_entry`, if any
   `hass.config_entries.async_entries("loxone_miniserver")` entry has
   `data.get("takeover", {}).get("legacy_entry_id") == entry.entry_id` and
   `phase` is not `"rollback"` (the value C.4 sets before it re-enables the
   legacy entry; confirm against the merged C.4 code), raise
   `ConfigEntryError(translation_domain=DOMAIN,
   translation_key="taken_over")`. Do this before any connection is opened.
4. **Unconditional services**: remove the `has_service` early return at
   `:301` and make registration idempotent another way: track registration
   in a module flag set in `async_setup` (which runs once per HA start) and
   use `hass.services.async_register` which replaces an existing handler
   (core semantics: re-registering overwrites; confirm in
   `core:homeassistant/core.py` `ServiceRegistry.async_register` and cite the
   line). Keep the unload removal behaviour at `:224-232`.
5. **Translations**: `issues.moved_to_loxone_miniserver` and
   `exceptions.taken_over` in `en`, `de`, `cs`.
6. **Version** `1.2.0` in `manifest.json`; `CHANGELOG.md` section `## 1.2.0 -
   <date left as YYYY-MM-DD>` (the owner sets the date when tagging): what
   users see, the migration guide link, that nothing changes in their data,
   and the sunset (security fixes for six months, then archived; proposal
   §7).
7. **README banner** at the top (R6 §7.3 text adapted to the final names):
   "This fork continues as **Loxone Miniserver** (`loxone_miniserver`). It
   takes over your existing setup and keeps entity ids and history: see the
   migration guide. This repository receives security fixes until <date> and
   will then be archived."; plus a line in `docs/fork-vs-upstream.md`.

## Facts

- Disabled entries are never set up (`core:homeassistant/config_entries.py:2290-2301`),
  so the refusal only matters for a user who re-enables by hand.
- Upstream v4 users get no card unless JoDehli ships the same hook; the guide
  makes the user-step menu the primary path (R8 §2.6 last paragraph). Do not
  open anything upstream.

## Tests (real `hass`, fork harness)

- The issue exists after setup and is gone after the entry is removed.
- With a stub `loxone_miniserver` integration available (a minimal
  `custom_components/loxone_miniserver/` in the test config dir with a
  `config_flow.py` that records `async_step_integration_discovery`), a flow
  with source `integration_discovery` and the right data is started once
  per entry; without it, nothing happens and nothing is logged above debug.
- A `MockConfigEntry(domain="loxone_miniserver", data={"takeover":
  {"legacy_entry_id": <id>, "phase": "done"}})` makes the fork entry fail
  with `ConfigEntryError` and state `SETUP_ERROR`, without any connection
  attempt (`mock_connection.open` not awaited); with the rollback phase the
  entry sets up normally.
- Services are registered even when a foreign handler for
  `loxone.event_websocket_command` already exists, and the fork's handler is
  the one that runs.
- Translation tests (`tests/test_repairs.py` pattern) cover the new keys in
  every language.
- **Non-vacuity proof:** restore the `has_service` early return; drop the
  takeover check; drop the `IntegrationNotFound` catch. Each must fail a named
  test; record in the commit bodies.

## Out of scope

Any data migration, any change to entities, the takeover itself (new
integration), upstream changes, a new feature.

## Rules

- Do not push, tag, open a PR or post anything. Do not contact the live
  Miniserver or Home Assistant.
- Small commits, conventional subjects as in `git log` (`feat(bridge): …`,
  `docs: …`, `release: 1.2.0` prepared but **not tagged**), bodies citing R8
  §2.6 and the core paths, ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
- `ruff.toml` targets py313 on purpose; leave it. Keep `scripts/lint --check`
  clean.

## Verification

Run from the worktree root with the main checkout's venv:

```
V=/Users/alexandergeeraerts/github/PyLoxone/.venv
$V/bin/python -m pytest -q                               # HA 2026.8.1
PATH="$V/bin:$PATH" scripts/lint --check
D=~/Library/Caches/pyloxone
[ -x $D/pytest-ha2026.9 ] && $D/pytest-ha2026.9 -q        # HA 2026.9.1
[ -x $D/pytest-ha2026.11b ] && $D/pytest-ha2026.11b -q    # HA 2026.11.0b0
```

`discovery_flow.async_create_flow` and `ConfigEntryError` with translation
keys must work on all three; if an API differs on 2026.8, guard it and say so.

## Report

What changed, the non-vacuity evidence, the migration-guide URL used and
whether the owner must change it, the rollback phase value matched against
C.4, and the exact release steps the owner runs (tag `v1.2.0` on the same
day as `loxone_miniserver` 1.0).
