# WP-C.2: Takeover config-flow steps

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/C.2-takeover-flow` off `main` |
| Depends on | WP-C.1 (legacy reader, fixtures), WP-B.4 (config flow with the `TakeoverFlowMixin` extension point), both merged |
| Runs in parallel with | platform WPs, B.25, B.29; must not run with C.1, C.3, B.26, B.27 (all touch flow modules) |
| Size | M (≈ 1.5 days) |
| Owner | none |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-C.2 -b wp/C.2-takeover-flow main
cd ~/github/wt/ha-loxone-miniserver-C.2
```

Read first: `AGENTS.md`, `.agents/skills/takeover-migration/SKILL.md`,
`.agents/skills/ha-integration-dev/SKILL.md`, `.agents/skills/ha-testing/SKILL.md`,
and in the fork `docs/rework/research/08-domain-switch-workplan.md` §2.1
("Disabling vs removing", "Discovery card from the bridge"), §2.3 "Config
flow", §7.1 step 3.

## Goal

A user with an existing `loxone` installation can start the takeover from
**Add integration → Loxone Miniserver**, or from the "Discovered" card the
fork bridge (C.8) raises, and ends with:

1. a new `loxone_miniserver` entry with the copied credentials, validated by
   a real connection, unique id = Miniserver serial;
2. the legacy entry **disabled by the user** (`ConfigEntryDisabler.USER`),
   so it unloads and its entities leave `entity_sources`;
3. `entry.data["takeover"] = {"legacy_entry_id", "variant", "phase": "pending"}`,
   which C.3's adoption reads at setup;
4. no token copied, ever.

## Inputs

### Fork / upstream behaviour to respect

- Fork token keys `const.py:63` (`TOKEN_DATA_KEYS`) are never copied (R8 §2.3:
  a token is issued to a client UUID; `aioloxone` uses its own).
- The fork entry title / host formats: fork `config_flow.py:181`
  (`_entry_title`).

### Research

- R8 §2.3 "Config flow": `user` menu, `takeover_select`, `takeover_confirm`,
  `integration_discovery`.
- R8 §2.1: both `import` and `integration_discovery` are discovery sources
  (`core:homeassistant/config_entries.py:199-213`); use
  `SOURCE_INTEGRATION_DISCOVERY`; `discovery_flow.async_create_flow`
  queues until started and de-duplicates (`core:homeassistant/helpers/discovery_flow.py:38-82`);
  starting a flow loads only `config_flow` (`config_entries.py:4423-4445`).
- R8 §2.1 "Disabling vs removing": `async_set_disabled_by(old_id, USER)`
  unloads and re-derives `disabled_by=CONFIG_ENTRY` on the old entities
  (`config_entries.py:2696-2731`).
- R2 §2.5: `step_id` always passed (mandatory in 2027.5); central abort
  reasons not duplicated.

### Code from earlier WPs

- `takeover/legacy.py` (`read_legacy_entries`, `LegacyEntry`, `Variant`,
  `refusal_reason`) from C.1; `takeover/flow.py` stub `TakeoverFlowMixin`
  and the connection test helper from B.4 (`config_flow.py`), the
  credential-encoding check, `async_set_unique_id` + abort logic.

## Deliverables

1. `takeover/flow.py`, `TakeoverFlowMixin` (mixed into the config flow by B.4):
   - `async_step_user` becomes a **menu** (`async_show_menu`,
     `menu_options=["setup", "takeover_select"]`) only when
     `read_legacy_entries` is non-empty; otherwise B.4's form is shown as
     today. Keep B.4's step id for the form (`setup` delegating to it).
   - `async_step_takeover_select`: a `SelectSelector` of legacy entries
     (title, host, variant label). Entries already taken over (a
     `loxone_miniserver` entry whose `data.takeover.legacy_entry_id` matches)
     are listed as unavailable.
   - `async_step_takeover_confirm`: refuse smartmacherei with
     `async_abort(reason="smartmacherei_not_supported")`; connect with the
     copied credentials through B.4's test helper; on failure show the
     credentials form pre-filled (`takeover_credentials` step) and retry;
     on success `async_set_unique_id(serial)`; if a `loxone_miniserver`
     entry with that serial exists **without** `takeover`, offer the
     "merge into existing entry" path (`takeover_merge` step: write
     `data.takeover` into the existing entry with `async_update_entry` and
     reload it; R8 §2.3 conflict rule, collisions resolved by C.3); if it
     exists **with** the same takeover, abort `already_configured`.
   - The confirm form shows placeholders: number of entities and devices
     that will move (from the registries), the legacy variant, and the
     scanner dry-run count from `takeover.scanner.async_count_findings(hass)`.
     C.5 implements it; create the stub here returning `None`, and render
     "unknown" when it is `None`.
   - On submit: `await hass.config_entries.async_set_disabled_by(old_id,
     ConfigEntryDisabler.USER)`, then `async_create_entry(title=…,
     data={host, port, username, password, verify_ssl, "takeover": {…}})`.
     Order matters: disable first, so the entities are unloaded before C.3
     runs in the new entry's setup.
   - `async_step_integration_discovery(discovery_info)`: data
     `{"legacy_entry_id": …}`; set `title_placeholders` to the legacy
     entry's title; `async_set_unique_id(f"takeover_{legacy_entry_id}")`
     only for de-duplication of the discovery card, then switch to the serial
     in confirm (call `async_set_unique_id(serial, raise_on_progress=False)`);
     continue into `takeover_confirm`.
2. `strings/en/config_takeover.json`: every step title, description,
   `data` and `data_description`, the menu options, the abort reasons
   (`smartmacherei_not_supported`, `legacy_entry_missing`,
   `legacy_entry_loaded_elsewhere`), with the warnings about services,
   events and device triggers (R8 §2.3 "Warn about …").
3. Regenerate `translations/en.json` with `scripts/build_strings.py`.
4. `quality_scale.yaml`: none of the takeover steps changes a rule; do not
   flip anything.

## Semantics and evidence

| Rule | Tag | Source | Where |
|---|---|---|---|
| Disable, not remove, the legacy entry | [D] core | R8 §2.1, `core:homeassistant/config_entries.py:2696-2731` | confirm |
| Discovery card via `integration_discovery`, not `import` | [D] core | `config_entries.py:199-213`, `:1671`; `discovery_flow.py:38-82` | discovery step |
| Never copy the token | [I]→ decision | R8 §2.3, §7.2 R5 | confirm |
| smartmacherei refused in 1.0 | decision | R8 §2.3 | confirm |
| `step_id` on every result | [D] | R2 §2.5, §2.11 (2027.5) | all steps |

## Tests (real `hass`, 100 % of `takeover/flow.py`)

Use the C.1 fixtures (`hass_storage`, `load_registries=False`) plus the
`fake_miniserver` fixture so the connection test is real.

- No legacy entry → the plain user form (no menu).
- Fork v5 and upstream v4: menu → select → confirm → `CREATE_ENTRY`; the
  created entry has the credentials, `takeover` data with variant and phase
  `pending`, unique id = fake serial, **no** token keys; the legacy entry is
  `disabled_by=USER` and `NOT_LOADED`.
- Wrong copied password (fake Miniserver rejects) → credentials form with
  `invalid_auth`, then success → `CREATE_ENTRY` (every error recovers).
- Unreachable host → `cannot_connect`, recover.
- smartmacherei → abort `smartmacherei_not_supported`.
- Existing `loxone_miniserver` entry for the serial without takeover → merge
  path writes `data.takeover` and reloads; with takeover → `already_configured`.
- `integration_discovery` with `legacy_entry_id` → card shows the title,
  confirm works; a second discovery for the same legacy entry is
  de-duplicated (`already_in_progress`).
- Every `FlowResult` has a `step_id` where HA requires one.
- **Non-vacuity proof:** create the entry before disabling the legacy one
  (assert on the order via the legacy entities still in `entity_sources`
  at create time); copy `token` into `data`; drop the smartmacherei check.
  Each must fail a named test; record in the commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: "Add integration offers to take over an
  existing Loxone configuration…", prose voice.
- `docs/integration.md`: no section yet (C.9 writes the guide); add a
  `TODO(C.9)` comment only if the headings test allows it, otherwise nothing.

## Out of scope

Moving entities or devices (C.3), the scanner (C.5, stub only), rollback
(C.4), the bridge side (C.8).

## Rules

- Do not push, tag, open PRs or post. No contact with the live Miniserver or
  the owner's HA; the fake Miniserver only.
- Commits `feat(takeover): …`, `test(takeover): …`; cite R8 sections and
  core paths; end with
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
uv run python scripts/check_coverage.py      # takeover/flow.py and config_flow.py at 100 %
L=~/github/aioloxone/src; D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q
```

## Report

README §4.8, plus: screenshots are not possible, so paste the rendered
English texts of each step; how the menu behaves with two legacy entries;
any core behaviour that differed from R8 §2.1.
