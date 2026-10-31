# WP-C.1: Takeover fixtures and legacy-entry reader

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/C.1-takeover-fixtures-and-reader` off `main` |
| Depends on | WP-B.3 (entry, `takeover/__init__.py` stub, harness), WP-A.5 (`aioloxone.testing.FakeMiniserver`), both merged |
| Runs in parallel with | every platform WP (B.6–B.24), B.25, B.29, A.16; must not run with C.2 |
| Size | M (≈ 2 days) |
| Owner | none |

You work in a git worktree of the integration repository:

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-C.1 -b wp/C.1-takeover-fixtures-and-reader main
cd ~/github/wt/ha-loxone-miniserver-C.1
```

Read first: `AGENTS.md`, `.agents/skills/takeover-migration/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, and in the fork
`/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/08-domain-switch-workplan.md`
§1 (inventory), §2.1 (core APIs), §2.3 "Detect and classify", §3 and §6
(fixtures and variants). R8 is the authority for this WP; cite its sections
in commit bodies.

## Goal

The takeover (C.2–C.7) needs two things before any registry is touched:

1. **Recorded registry fixtures** of real `loxone` installs, in the storage
   format HA 2026.11 writes, so every later test starts from what users
   actually have on disk, not from hand-written guesses.
2. **A reader that classifies every legacy `loxone` config entry** (upstream
   v1–v4, fork v5, smartmacherei) and extracts its credentials and serial,
   without loading the old integration.

## Inputs

### Port from / read in the fork (`d266d8e`, read-only)

- Fork entry shape: `custom_components/loxone/config_flow.py:301-305`
  (`VERSION = 5`, `MINOR_VERSION = 1`), `__init__.py:429-484`
  (`async_migrate_entry` v1→v5; v4→v5 moved host/port/username/password/
  verify_ssl from `options` to `data`), `const.py:63` (`TOKEN_DATA_KEYS`:
  `token`, `hash_alg`, `valid_until`, `unsecure_password`).
- Unique-id and identifier formats: R1 §4.3 and R8 §3 (table).
- Upstream 0.10.2 source: `git -C /Users/alexandergeeraerts/github/PyLoxone show 0.10.2:custom_components/loxone/config_flow.py`
  (SchemaConfigFlow, `version == 4`, `data == {}`, everything in `options`).
  `upstream/master` is `e2a8b20`.
- smartmacherei 1.8.x markers (R8 §2.3 table): options `udp_port` /
  `auto_configure_udp`; entities `…-udp_status`, `…-ha_connected`; device
  identifiers are hardware `dev_key` values, not control uuids.
- Fork fixture `tests/fixtures/LoxAPP3.json` (synthetic, 41 types) and the
  multi-instance shifted fixture idea in `tests/test_multi_instance.py`.

### Research

- R8 §2.1: `async_entries("loxone")` returns entries whose code is gone
  (`core:homeassistant/config_entries.py:2455-2531`); state `NOT_LOADED`.
- R8 §6 "Fixtures": storage versions `core.config_entries` 1.5,
  `core.entity_registry` 1.24, `core.device_registry` 3.4; one extra variant
  in the 2026.10 device-registry format (1.x, with a `config_entries` list).
- R6 §6.2, §6.6 (smartmacherei).

### Code from earlier WPs

- `custom_components/loxone_miniserver/const.py` (`DOMAIN`), the
  `takeover/__init__.py` stub from B.3, `tests/conftest.py` (`fake_miniserver`,
  `setup_integration`), `aioloxone.testing.FakeMiniserver`.

## Deliverables

1. `custom_components/loxone_miniserver/takeover/legacy.py`:
   - `LEGACY_DOMAIN = "loxone"` (also re-exported from `const.py`).
   - `class Variant(StrEnum)`: `UPSTREAM_V1_V3`, `UPSTREAM_V4`, `FORK_V5`,
     `SMARTMACHEREI`, `UNKNOWN`.
   - `@dataclass(frozen=True) class LegacyEntry`: `entry_id`, `title`,
     `variant`, `host`, `port`, `username`, `password`, `verify_ssl`,
     `serial: str | None`, `disabled_by`, `state`. `__repr__` redacts the
     password.
   - `classify(entry: ConfigEntry, ent_reg, dev_reg) -> Variant` following
     the R8 §2.3 table: `version == 5` → fork; `version == 4` and `data == {}`
     → upstream v4 unless smartmacherei markers are present; `version < 4` →
     v1–v3; smartmacherei detected by option keys **or** registry entities
     whose unique id ends in `-udp_status` / `-ha_connected`.
   - `read_legacy_entries(hass) -> list[LegacyEntry]`: all entries of
     `LEGACY_DOMAIN`, credentials from `data` (v5) or `options` (≤ v4);
     serial from `entry.unique_id` (v5), else from the device
     `(loxone, <serial>)` linked to the entry
     (`dr.async_get_device_by_identifier`, never the deprecated
     `async_get_device`), else `None` ("read when connecting", C.2).
   - Token keys are never read into `LegacyEntry` (R8 §2.3: do not copy
     the token; R8 §7.2 R5).
   - `refusal_reason(variant) -> str | None` returns the translation key
     `smartmacherei_not_supported` for smartmacherei (refuse in 1.0, R8 §2.3).
2. `scripts/record_takeover_fixtures.py` (dev tool, not shipped): boots a
   **throwaway** Home Assistant in a temp config dir with
   `~/Library/Caches/pyloxone/venv-ha202611b/bin/python -m homeassistant -c <tmp>`
   (HA 2026.11.0b0), installs the legacy code into `<tmp>/custom_components/loxone`
   (fork: copy of `custom_components/loxone` at `d266d8e`; upstream: `git archive 0.10.2`),
   starts `aioloxone.testing.FakeMiniserver` on localhost serving the fork's
   test `LoxAPP3.json`, creates the entry through the config-flow REST API
   (`/api/config/config_entries/flow`, onboarding a throwaway owner user),
   waits for the entities, stops HA, and copies the three `.storage` files.
   It must refuse any host other than `127.0.0.1`. Document every step in
   the module docstring; it is re-runnable when HA's storage versions bump.
3. `tests/fixtures/takeover/<variant>/{core.config_entries,core.entity_registry,core.device_registry}`
   for `upstream_v4`, `fork_v5`, `two_miniservers` (two fork entries, the
   second built from a uuid-shifted copy of the fixture, plus one deliberate
   shared uuid), `smartmacherei` (hand-built from the R8 markers; say so in a
   `README.md` in that folder), and `fork_v5_dr2026_10` (device registry in
   the 2026.10 1.x format with a `config_entries` list, to exercise core's own
   migration on load). Each folder carries `meta.json`: how it was produced
   (command, HA version, legacy code version, date), and that it contains no
   real credentials (the fake Miniserver's test user only).
4. `tests/takeover/customise.py`: `customise(storage: dict) -> dict`, the
   Marketplace-style `_customize` (R8 §6 "customised"): a renamed entity_id,
   a user-disabled entity, a hidden entity with labels, aliases, an entity
   area, a device area, a device `name_by_user`, the voice exposure option
   `conversation.should_expose`, a unit override `sensor.unit_of_measurement`,
   and a YAML `platform: loxone` sensor record (`config_entry_id: None`).
5. `tests/takeover/conftest.py`: a fixture `legacy_storage(variant, customised)`
   that loads a fixture into `hass_storage`, and a helper
   `boot(hass_storage, variant)`; the pattern is
   `@pytest.mark.parametrize("load_registries", [False])` +
   `hass_storage` as in `core:tests/components/marketplace/test_takeover.py:196-271`.
6. Translation fragment `strings/en/takeover.json` with the refusal text.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Stored entries load without their integration; state `NOT_LOADED` | [D] core | `core:homeassistant/config_entries.py:2455-2531` | `read_legacy_entries` | – |
| Fork v5 keeps credentials in `data`, unique id = serial | [O] fork code | fork `config_flow.py:301-305`, `__init__.py:429-484`, `:972-975` | `classify` | – |
| Upstream v4 keeps everything in `options`, `unique_id` null | [O] upstream code | `0.10.2:custom_components/loxone/config_flow.py` | `classify` | – |
| smartmacherei markers | [X] | R8 §2.3, smartmacherei 1.8.4 | `classify` | LC-C.1-1 (a volunteer's smartmacherei `.storage`, anonymised, confirms the markers) |
| Serial from device `(loxone, serial)` | [O] fork `miniserver.py:135` | R1 §4.2 | `read_legacy_entries` | – |
| `async_get_device()` reports an error since 2026.11; use `async_get_device_by_identifier(identifier, config_entry_id)` | [D] core | `core:homeassistant/helpers/device_registry.py:2206-2214, 2237` | – | – |

## Tests

Real `hass` fixture, no patched registry APIs.

- `classify` for each fixture variant and for hand-made `MockConfigEntry`s
  (v1, v2, v3, v4, v4 + smartmacherei options, v4 + smartmacherei entities
  only, v5, an unknown v6 → `UNKNOWN`).
- `read_legacy_entries`: credentials from `data` vs `options`; serial from
  unique id, from the device, and `None`; token keys absent from the result
  and from `repr`.
- Each fixture boots: `hass_storage` + `load_registries=False`, then
  `er.async_load` / `dr.async_load`; assert entity and device counts, and
  that `fork_v5_dr2026_10` is migrated by core to one config entry per device
  without errors in the log.
- `customise` is idempotent and every customised field is present after a
  boot.
- **Non-vacuity proof:** swap the `version == 5` and `data == {}` checks,
  read credentials only from `data`, drop the smartmacherei entity marker:
  each must fail a named test. Record the commands and failing test names in
  the commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: one prose line ("The integration can now
  recognise existing Loxone installations from PyLoxone and this fork; the
  takeover itself follows.").
- `docs/decisions/C.1-takeover-fixtures.md`: why recorded fixtures, how to
  re-record, the storage versions pinned, and the smartmacherei refusal.
- `LIVE-CHECKS.md`: `LC-C.1-1` as above (no hardware of the owner; needs a
  volunteer's anonymised storage).

## Out of scope

The config-flow steps (C.2), any registry mutation (C.3), the scanner (C.5),
best-effort smartmacherei support (1.1), recording from the owner's real HA
(C.10 dry run only, never here).

## Rules

- Do not push, tag, open a PR or post anything. Never contact the live
  Miniserver or the owner's Home Assistant; the throwaway HA
  runs in a temp dir on localhost against the fake Miniserver only, and is
  stopped and deleted at the end.
- No real credentials, serials or names in fixtures; the fake Miniserver's
  serial and the fork's synthetic `LoxAPP3.json` only.
- Commits: `test(takeover): …`, `feat(takeover): …`; bodies cite R8 sections
  and core paths; end with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.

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
# below-floor venvs only if D2 allows (README §4.6); otherwise report "skipped: below floor"
```

## Report

README §4.8, plus: the exact command each fixture was recorded with, the
storage versions found in the files, whether core's 2026.10→2026.11
device-registry migration ran cleanly, and any field from R8 §6's table that
the recorded files do not contain.
