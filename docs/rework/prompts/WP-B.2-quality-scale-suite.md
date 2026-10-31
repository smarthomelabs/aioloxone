# WP-B.2: Quality-scale file and the self-check suite

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.2-quality-scale-suite` off `main` |
| Depends on | WP-B.1 (merged) |
| Runs in parallel with | WP-A.3, WP-A.8 and any A-WP; also with WP-B.3 as long as this WP leaves `tests/conftest.py` alone (it must) |
| Size | M (≈ 2 days) |
| Owner | none |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.2 -b wp/B.2-quality-scale-suite main
cd ~/github/wt/ha-loxone-miniserver-B.2
```

Read first: the repository's `AGENTS.md` and
`.agents/skills/ha-quality-scale/SKILL.md`; in the fork
(`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/07-platinum-gap-audit.md` **in full** (§1 why
hassfest skips custom integrations, §2 every rule, §5 coverage, §7.3 the
custom substitutes), `docs/rework/research/02-ha-best-practices.md` §1
(the draft `quality_scale.yaml`), and `docs/rework/prompts/README.md` §2.

## Goal

Home Assistant's own quality-scale checks do not run for a custom
integration: hassfest returns early for non-core integrations and the
pylint plugin only knows core's layout (R7 §1). So "Platinum" is a
self-assessment unless the project rebuilds those checks. This WP:

1. Adds `custom_components/loxone_miniserver/quality_scale.yaml` in core's
   format with all 54 rules, every rule `todo` except the exemptions and
   the rules already satisfied by B.1.
2. Adds `tests/test_quality_scale.py` (and helpers under
   `tests/quality_scale/`) that re-implement the core checks listed in R7
   §7.3 as pytest tests that run on every push.
3. Adds `scripts/check_coverage.py`: per-module coverage gate (> 95 % for
   every module, 100 % for `config_flow.py`, `options_flow.py`,
   `subentry_flow.py`, `takeover/flow.py` and `diagnostics.py`).
4. Fixes the ownership of each rule: the table below says which WP flips
   it to `done`. README §2 points here.

Checks must be **conditional on the rule's status**: a check for a `todo`
rule is skipped with a reason (`pytest.skip("rule X is todo, owned by
WP-…")`), a check for a `done` rule is enforced. That way the suite lands
now and tightens itself as WPs flip their rules, and no WP can mark a rule
`done` without its check passing.

## Inputs

### Port from (fork at `d266d8e`)

- `tests/test_lint_ratchet.py` (61 lines): the ratchet idea.
- `tests/test_docs_readme.py` (152 lines): headings and documented-options
  checks; adapt to `docs/integration.md` in R7 §3 order.
- `tests/test_contracts.py`: table-vs-emitted contract style.
- `pytest.ini:11-16`: the coverage ratchet comment ("never lower it").

### Research

- R7 §2.1–§2.4: rule ids, what each requires, which check core uses.
- R7 §7.3 table: the substitute for each core-only check.
- R7 §4: brand image sizes. R7 §3: docs template headings.
- Rule ids and tiers: vendor them from R7 §2 into
  `tests/quality_scale/tiers.json` (54 ids with tier), with a header
  comment naming the source (`developers.home-assistant` `tiers.json`
  at `50b5188`, cross-checked with contributors.home-assistant.io on
  2026-10-30). If you can fetch core's
  `script/hassfest/quality_scale.py` (public GitHub, read-only), compare
  its `ALL_RULES` with the vendored list and report any difference.
- MDI icon names: vendor the name list from `@mdi/svg`'s `meta.json`
  (public npm package, read-only download) into
  `tests/quality_scale/mdi_icons.txt` with the version in the first line.

### Code from earlier WPs

B.1: `manifest.json`, `hacs.json`, `brand/`, `scripts/build_strings.py`,
`strings/`, `icons/`, `docs/integration.md`, CI `coverage` job uploading
`coverage.json`.

## Deliverables

- `custom_components/loxone_miniserver/quality_scale.yaml` (copy the
  shape of core's `script/scaffold/templates/integration/integration/quality_scale.yaml`):
  every rule with `status` and, for `exempt`, a `comment`. Initial `done`:
  `brands`, `integration-owner`; initial `exempt` (with comments):
  `docs-conditions` (no conditions), `docs-triggers` (no `triggers.yaml`;
  automation triggers are event entities; revisit if integration triggers
  are added). Everything else `todo`.
- `tests/quality_scale/tiers.json`, `tests/quality_scale/mdi_icons.txt`,
  `tests/quality_scale/ast_helpers.py` (parse every module under
  `custom_components/loxone_miniserver`, helpers to find raises, class
  attributes, decorated functions).
- `tests/test_quality_scale.py` with these checks (each gated on its rule):

  | Rule(s) | Check |
  |---|---|
  | file itself | all 54 ids present, no unknown id, status in `done/todo/exempt`, `exempt` has a non-empty `comment`; a test that lists `todo` rules (informational, never fails) |
  | `config-flow`, `discovery`, `reconfiguration-flow`, `unique-config-entry` | manifest `config_flow: true` and a `dhcp` key; AST: `async_step_dhcp`, `async_step_reconfigure`, `async_set_unique_id` followed by `_abort_if_unique_id_configured` |
  | `config-flow` (data_description) | every field of every flow schema (found by instantiating each step form through the real flow manager in a `hass` test) has `data` and `data_description` in `translations/en.json` |
  | `runtime-data`, `strict-typing` | AST: `async_setup_entry` assigns `entry.runtime_data`; every `async_setup_entry`, `async_unload_entry`, `async_migrate_entry`, platform setup, diagnostics function and `async_get_options_flow` annotates the entry as `LoxoneConfigEntry`; no `hass.data[DOMAIN]` |
  | `test-before-setup` | AST: setup raises a `ConfigEntry*` exception; no `_LOGGER.*` call in the same block before a `raise` (pylint `log-and-raise`) |
  | `parallel-updates` | every platform module defines module-level `PARALLEL_UPDATES` |
  | `has-entity-name`, `entity-unique-id` | every `Entity` subclass sets `_attr_has_entity_name = True` (directly or via `LoxoneEntity`) and a unique id |
  | `exception-translations` | every raise of `HomeAssistantError`/`ServiceValidationError`/`ConfigEntry*` passes `translation_domain=DOMAIN` and `translation_key`, no positional message; the key exists under `exceptions` in `en.json`; placeholders used in the string equal the `translation_placeholders` keys |
  | `entity-translations` | every `translation_key` used in code exists under `entity.<platform>`; no `_attr_name` string literal outside tests |
  | `icon-translations` | no `_attr_icon` and no `icon=` in descriptions; every `mdi:` in `icons.json` exists in `mdi_icons.txt` (this would have caught the fork's `mdi:notifications` and `mdi:dashboard`, R7 §8.2) |
  | `action-setup` | AST: services registered from `async_setup` (via `services.async_setup_services`), never in `async_setup_entry`, never removed on unload |
  | `brands` | `brand/icon.png` PNG header 256×256; `icon@2x.png` 512×512; `logo.png` shortest side 128–256; `logo@2x.png` 256–512; no symlinks |
  | `docs-*` | `docs/integration.md` contains the R7 §3 headings in template order; for a `done` docs rule its section has no `TODO` marker |
  | `test-coverage`, `config-flow-test-coverage` | implemented in `scripts/check_coverage.py` (below), not pytest |
  | `dependency-transparency` | manifest requirement `aioloxone==X.Y.Z` (exact pin) |
  | `common-modules` | `entity.py` exists and holds the base entity; `services.py`, `diagnostics.py`, `repairs.py` exist when their rules are done |
  | `config-entry-unloading` | AST: `async_unload_platforms_or_raise` used |
  | `appropriate-polling` | no `SCAN_INTERVAL` / `update_interval` except in modules listed in the rule's comment |

- `scripts/check_coverage.py`: reads `coverage.json`; fails if any module
  under `custom_components/loxone_miniserver` is at or below 95.0 % (not
  rounded; R7 §5.1 "a rounded 95 % can be 94.7 %"), or any of the 100 %
  files is below 100 %; `--report` prints the table. Gated: the per-module
  check fails only when `test-coverage` is `done`; until then it prints
  and exits 0. The 100 % files are enforced as soon as they exist with
  their rule `done`.
- CI: add `uv run python scripts/check_coverage.py` to the coverage job.
- `docs/quality-scale.md`: how the self-check works, how to flip a rule
  (status → run the suite → commit with the evidence), and the ownership
  table below. Optional section: a manual `workflow_dispatch` job that
  copies the integration into a core checkout and runs
  `python -m script.hassfest --integration-path …` plus pylint with the
  plugin (R7 §7.3 last paragraph); write the job file
  `.github/workflows/core-checks.yml`, manual only.

### Rule ownership (who flips each rule to `done`)

| Rule | Tier | Flipped by | Notes |
|---|---|---|---|
| action-setup | Bronze | B.28 | services in `async_setup`, never removed |
| appropriate-polling | Bronze | B.29 | push for all control state; `/jdev/sys/info` health sensors poll at a documented interval |
| brands | Bronze | B.2 | placeholder art from B.1; owner art (D10) before release |
| common-modules | Bronze | B.5 | `entity.py`, `runtime.py` |
| config-flow | Bronze | B.4 | incl. `data_description` |
| config-flow-test-coverage | Bronze | B.4 | 100 %, every error recovers |
| dependency-transparency | Bronze | C.10 | `aioloxone` on PyPI via trusted publishing, tag = version, exact pin |
| docs-actions | Bronze | C.9 | |
| docs-conditions | Bronze | exempt (B.2) | no conditions |
| docs-high-level-description | Bronze | C.9 | |
| docs-installation-instructions | Bronze | C.9 | |
| docs-removal-instructions | Bronze | C.9 | |
| docs-triggers | Bronze | exempt (B.2) | event entities only |
| entity-event-setup | Bronze | B.5 | |
| entity-unique-id | Bronze | B.5 | verbatim fork formats (D16) |
| has-entity-name | Bronze | B.5 | |
| runtime-data | Bronze | B.3 | |
| test-before-configure | Bronze | B.4 | |
| test-before-setup | Bronze | B.3 | |
| unique-config-entry | Bronze | B.4 | abort without a serial |
| action-exceptions | Silver | B.28 | command decorator from B.5 + service handlers |
| config-entry-unloading | Silver | B.3 | |
| docs-configuration-parameters | Silver | C.9 | |
| docs-installation-parameters | Silver | C.9 | |
| entity-unavailable | Silver | B.5 | |
| integration-owner | Silver | B.2 | codeowners from B.1 |
| log-when-unavailable | Silver | B.3 | info once on loss, once on recovery |
| parallel-updates | Silver | B.5 | stubs define it; platform WPs keep it |
| reauthentication-flow | Silver | B.4 | |
| test-coverage | Silver | B.30 | every module > 95 % |
| devices | Gold | B.5 | hub device from B.3 + control devices |
| diagnostics | Gold | B.29 | entry and device, redaction tests |
| discovery | Gold | B.4 | DHCP `504F94*` |
| discovery-update-info | Gold | B.4 | host update on discovery |
| docs-data-update | Gold | C.9 | |
| docs-examples | Gold | C.9 | |
| docs-known-limitations | Gold | C.9 | |
| docs-supported-devices | Gold | C.9 | with the compatibility matrix |
| docs-supported-functions | Gold | C.9 | generated by B.26 |
| docs-troubleshooting | Gold | C.9 | |
| docs-use-cases | Gold | C.9 | |
| dynamic-devices | Gold | B.25 | |
| entity-category | Gold | B.30 | after all platforms |
| entity-device-class | Gold | B.30 | |
| entity-disabled-by-default | Gold | B.30 | |
| entity-translations | Gold | B.30 | |
| exception-translations | Gold | B.30 | check is live from B.2 once flipped |
| icon-translations | Gold | B.30 | |
| reconfiguration-flow | Gold | B.4 | |
| repair-issues | Gold | B.29 | `config_entry_id=` on every issue |
| stale-devices | Gold | B.25 | |
| async-dependency | Platinum | B.3 | |
| inject-websession | Platinum | B.3 | HA session for HTTP and websocket |
| strict-typing | Platinum | B.30 | mypy strict in CI, `aioloxone` ships `py.typed` |

A platform WP may flip none of these; it must keep every `done` check
green.

## Semantics and evidence

| Rule | Tag | Source | Where | Live check |
|---|---|---|---|---|
| hassfest skips `quality_scale.yaml` for custom integrations (`if not integration.core: return`) | [O] core code | R7 §1, `script/hassfest/quality_scale.py:2038-2041` | this suite exists because of it | – |
| `test-coverage` is > 95 % **per module**, not on average | [D] rule page | R7 §5.1 | `check_coverage.py` | – |
| 54 rules: Bronze 20, Silver 10, Gold 21, Platinum 3; `docs-triggers`/`docs-conditions` added 2026-07-01 | [D] | R7 §2 | `tiers.json` | – |

## Tests

- The suite itself, run against the B.1 skeleton: rule-file checks pass,
  gated checks skip with the owner WP named.
- `tests/quality_scale/test_selftest.py`: each check function is tested on
  small synthetic source trees in `tmp_path` (a module without
  `PARALLEL_UPDATES`, a raise without `translation_key`, a log before a
  raise, an `_attr_icon`, an unknown `mdi:` icon, a 255×255 PNG, a missing
  `data_description`), so the checks are proven before any rule is `done`.
- `scripts/check_coverage.py` tests with a synthetic `coverage.json`
  (94.96 % fails, 95.01 % passes, `config_flow.py` at 99 % fails).
- **Non-vacuity proof:** flip `parallel-updates` to `done` while the B.1
  skeleton has a platform module without `PARALLEL_UPDATES` (add a scratch
  one), watch the check fail, restore; delete one rule from the YAML,
  watch the completeness test fail, restore. Record both in commit bodies.

## Documentation

- `docs/quality-scale.md` (above). `CHANGELOG.md` `## Unreleased`: one
  entry in prose voice.

## Out of scope

Making any rule `done` beyond `brands` and `integration-owner`; the docs
content (C.9); the actual coverage of later modules.

## Rules

- Do not push, tag, publish or open anything on GitHub; never contact the
  Miniserver or the owner's Home Assistant; never use `mcp__loxone__*`.
- Downloads are limited to the two public reference lists named above; do
  not add runtime dependencies (PyYAML is available through HA in tests).
- Do not touch `tests/conftest.py` (B.3 owns it from now on).
- Small commits (`test(quality-scale): …`, `build: …`), no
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

README §4.8, plus: differences between the vendored rule list and core's
`ALL_RULES` (if fetched), the MDI list version, the list of checks and
which are skipped today, and any R7 §7.3 substitute you could not build
(with the reason).
