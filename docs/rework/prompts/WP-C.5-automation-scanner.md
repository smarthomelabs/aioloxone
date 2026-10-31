# WP-C.5: Automation and script scanner, `takeover_review`

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/C.5-automation-scanner` off `main` |
| Depends on | WP-C.3 merged |
| Runs in parallel with | C.4, C.6, C.9 (file-disjoint: this WP owns `takeover/scanner.py` and its strings) |
| Size | M (≈ 1.5 days) |
| Owner | decision **D8** (auto-groups). If unanswered, use the recommendation: the groups are dropped and every `group.loxone_*` reference is a finding; say so in the report |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-C.5 -b wp/C.5-automation-scanner main
cd ~/github/wt/ha-loxone-miniserver-C.5
```

Read first: `AGENTS.md`, `.agents/skills/takeover-migration/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`; in the fork
`docs/rework/research/08-domain-switch-workplan.md` §1.1 (what is keyed on
`loxone`), §2.4, §4.3 (the scanner, authoritative), §7.3 step 5.

## Goal

After a takeover, one fixable repair issue `takeover_review` lists every
automation, script and template that still depends on the old integration,
each with a link, so the user knows exactly what to edit. The scan is
read-only and repeats when automations or scripts reload. The fix flow
re-scans and closes the issue when nothing remains.

## Inputs

### Research

- R8 §4.3 "Read the loaded components, not files": UI automations live in
  `automations.yaml`/`scripts.yaml` (`core:homeassistant/components/config/automation.py:44`,
  `script.py:41`); packages and `!include` make file parsing unreliable;
  use `hass.data[automation.DATA_COMPONENT].entities`
  (`core:homeassistant/components/automation/const.py:20`) and
  `hass.data["script"].entities`; each has `raw_config`
  (`automation/entity.py:89,160`); blueprint automations carry the
  substituted config and `referenced_blueprint`
  (`automation/config.py:175-215`); failed automations remain as
  `UnavailableAutomationEntity` with `raw_config`.
- Timing: `async_at_started`, then again on `automation_reloaded` /
  `script_reloaded`.
- Pattern table (R8 §4.3), all of them:
  service calls `action`/`service` starting with `loxone.` (also inside
  template text); event triggers with `event_type` in `{loxone_event,
  loxone_nfc_auth, loxone_send, loxone_send_secured}`; fired events
  `event: loxone_send[_secured]`; any `domain: loxone` key (device
  automations; neither upstream nor the fork ships them, kept for third-party
  forks); templates containing `integration_entities('loxone')` /
  `("loxone")` or reading the `platform` attribute of Loxone entities
  (fork `__init__.py:1325`); `group.loxone_*` references (D8; fork
  `__init__.py:551-565`); legacy YAML sensors = registry entries with
  `platform == "loxone"` and `config_entry_id is None`
  (fork `sensor.py:92,950,1197`).
- Also listed as text (no scan possible): `logger:` keys
  `custom_components.loxone` → `custom_components.loxone_miniserver` and
  `aioloxone`; the `recorder: exclude: event_types: [loxone_event]` advice
  (fork README:424-431) stays valid while the C.6 shim fires `loxone_event`.
- Not findings: device ids and entity ids (they survive).
- "Not continued" entities from C.3 (`takeover/adopt.py`) are included in
  the same issue.
- `loxone.refresh_token` (upstream only, `__init__.py:341` upstream) is
  reported, never aliased (R8 §4.1).

### Code from earlier WPs

- C.2 stub `takeover.scanner.async_count_findings(hass) -> int | None`
  (used by the confirm step's dry run); C.3 creates `takeover_review` with
  placeholders from a stub; B.29 `repairs.py` registry.

## Deliverables

1. `takeover/scanner.py`:
   - `@dataclass(frozen=True) class Finding`: `kind` (enum: `service`,
     `event_trigger`, `event_fire`, `device_automation`, `template`,
     `group`, `yaml_sensor`, `not_continued`), `source` (`automation` /
     `script` / `registry`), `item_id`, `alias`, `path` (JSON path inside
     `raw_config`), `detail` (e.g. the service name), `link`
     (`/config/automation/edit/<id>` for UI automations with an `id`,
     `/config/script/edit/<object_id>` for scripts, `None` for YAML-only
     with the alias and file shown instead).
   - `scan_config(raw_config) -> list[Finding]`: pure, recursive walk of
     dicts/lists/strings; unit-testable without `hass`.
   - `async_scan(hass) -> list[Finding]`: automations, scripts, registry
     YAML sensors, C.3's not-continued list; read-only.
   - `async_count_findings(hass)` (replace the C.2 stub).
   - `async_setup_scanner(hass, entry)`: run with `async_at_started` and on
     `automation_reloaded` / `script_reloaded` (`hass.bus.async_listen`,
     unsubscribed via `entry.async_on_unload`); only for entries with
     `data.takeover`.
2. Issue `takeover_review_<entry_id>` (fixable, `config_entry_id=`):
   description lists the findings as Markdown links grouped by kind, capped
   at 50 with "and N more"; removed when the list is empty.
   `TakeoverReviewFlow` (registered with B.29) re-scans and either closes or
   shows the remaining list.
3. `strings/en/takeover.json` additions for the issue and flow; per-kind
   short explanations with the replacement (e.g. `loxone.event_websocket_command`
   → `loxone_miniserver.send_command` as named by B.28).

## Semantics and evidence

All patterns are [D] HA behaviour (core paths above) or [O] fork/upstream
code (fork paths above). The auto-group handling is decision D8.

One extra pattern beyond R8 §4.3, from B.17: the Jalousie sun-automation
`select` changes its option values from the fork's `Off`/`Auto`/`Shade` to
the translated keys `off`/`auto`/`shade`. Report any `select.select_option`
call or state condition/trigger on a `select.*` entity taken over from
`loxone` whose option/state literal is one of the old capitalised values
(take the exact old→new map from B.17's `select.py` constant).

## Tests (real `hass`)

- Pure `scan_config` table tests: every pattern in R8 §4.3, nested in
  `choose`/`if`/`repeat`/`parallel`, the old `service:` key and the new
  `action:` key, a templated service name containing `loxone.`, a
  false-positive guard (`loxone_miniserver.send_command` is **not** a
  finding; an entity id containing `loxone` is not a finding).
- Integration test with fixture `automations.yaml` / `scripts.yaml` written
  into `hass.config.config_dir`, `automation`/`script` set up through
  `async_setup_component`, including a blueprint automation (fixture
  blueprint under `blueprints/automation/test/`), and one automation that
  fails validation (it must still be scanned through `raw_config`). Assert
  the exact findings list and links.
- Reload: edit the YAML, fire `automation.reload` via
  `hass.services.async_call(..., blocking=True)`, findings update; fix flow
  closes the issue when the last finding is removed.
- YAML sensor registry record from C.1's `customise` fixture is reported.
- Never writes: assert file mtimes of the YAML files unchanged.
- **Non-vacuity proof:** stop descending into lists; only check `service:`
  (not `action:`); ignore `UnavailableAutomationEntity`. Each must fail a
  named test.

## Documentation

- `CHANGELOG.md` `## Unreleased`.
- `docs/decisions/C.5-scanner.md` with the D8 outcome.

## Out of scope

Rewriting any automation (never), shims (C.6), dashboards/Lovelace scan
(entity ids survive; out of scope).

## Rules

- Read-only towards user configuration. No live Miniserver or owner HA.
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

README §4.8, plus: the D8 choice used, the rendered issue text for the
fixture set, and any core attribute (`raw_config`, `referenced_blueprint`)
that behaved differently on 2026.11b than R8 §4.3 says.
