# WP-B.24: lock and valve platforms (post-1.0)

| | |
|---|---|
| Repository | `ha-loxone-miniserver` (plus one small library addition, see Deliverables) |
| Branch | `wp/B.24-lock-valve` off `main`; library part on `wp/B.24-irrigation-model` in `~/github/aioloxone` |
| Depends on | WP-B.5, WP-A.10, WP-A.12 (merged); not needed for 1.0 |
| Runs in parallel with | every other platform WP; must not run with B.3/B.4/B.5 |
| Size | S (≈ 1 day) |
| Owner | **post-1.0**: run only when the owner schedules it. Hardware: none in the house (volunteer with an Irrigation block) |

You work in two worktrees:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.24 -b wp/B.24-lock-valve main
git -C ~/github/aioloxone fetch --all --prune
git -C ~/github/aioloxone worktree add ~/github/wt/aioloxone-B.24 -b wp/B.24-irrigation-model main
```

Read first: both repos' `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/loxone-protocol/SKILL.md`; in the fork
(`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/04-loxone-protocol-and-features.md` §2.9 (control
fields: `jLockable`, `lockcontrol`), §3.7 (Irrigation), §5 C2 and C3; the
Structure File v17 Irrigation section and the lock commands (around line
586 of `~/Library/Caches/pyloxone/StructureFile-v17.txt`).

## Goal

The brief lists `lock` and `valve` "where applicable". This WP decides and
delivers:

1. **ADR** `docs/decisions/B.24-lock-and-valve.md`:
   - `lock`: Loxone's `lockcontrol`/`unlockcontrol` locks a *control*
     against operation (admin only), it is not a door lock. Recommended:
     **no `lock` entity** (it would show a padlock card that means something
     else and needs admin rights); the existing read-only "locked"
     diagnostic (B.13) stays, and an admin-only service
     `loxone_miniserver.lock_control` is a possible later addition. Door
     openers stay buttons (B.15). Record the decision and the alternative.
   - `valve`: one `valve` entity per Irrigation **zone** (R4 C2).
2. **Library**: `aioloxone.controls.irrigation` (`Irrigation` model: states
   `currentZone`, `zones` JSON, `rainActive`, `expectedPrecipitation`,
   `rainTime`; command builders `start`, `startForce`, `stop`,
   `select/{zone}`, `setDuration/{zone}={s}`), registered in
   `controls/__init__.py` (one import line), with unit tests. Separate
   commits in the library worktree; the owner merges it before the
   integration branch.
3. **Integration**: `valve.py` with one `ValveEntity` per zone (open =
   `select/{zone}`, close = `stop` only if this zone is the active one;
   `is_closed` from `currentZone`), `reports_position = False`,
   `ValveDeviceClass.WATER`, unique id `<uuidAction>/zone<id>`;
   `PARALLEL_UPDATES = 1`. `lock.py` stays a stub with an empty `SCHEMAS`
   and a comment pointing to the ADR.
4. No parity records for either platform (the fork had neither).

## Inputs

### Port from (fork at `d266d8e`)

Nothing to port: the fork has no Irrigation support and no lock platform.
`custom_components/loxone/helpers.py:591` `parse_control_lock` (already
ported in A.8) shows what "locked" means.

### Code from earlier WPs

`aioloxone.structure` (A.8: `jLocked`, restrictions), `aioloxone.controls`
registry; B.5's registry, entity, unique ids, devices; B.13's locked
diagnostic.

## Deliverables

- Library: `src/aioloxone/controls/irrigation.py`, tests, `CHANGELOG.md`
  line, `LIVE-CHECKS.md` entry `LC-B.24-1`.
- Integration: `custom_components/loxone_miniserver/valve.py`,
  `strings/en/valve.json` (zone name placeholder: the Loxone zone name is
  user text, so use `translation_placeholders`), `icons/valve.json`,
  `tests/platforms/test_valve.py` + snapshot, overlay
  `tests/fixtures/controls/B.24.json`, the ADR.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Irrigation states and commands as listed | D | Structure File v17 Irrigation | `aioloxone.controls.irrigation` | – |
| `currentZone` is 0-based (0 = zone 1, −1 off, 8 all) but `select/{id}` documents 0 = deactivate all, 9 = activate all: the id base of `select` is unclear | I | same section (inconsistent) | `irrigation_select_command(zone_id)` | `LC-B.24-1` (volunteer: select zone 1 and read `currentZone`) |
| `lockcontrol` is admin-only and locks operation, not a door | D | Structure File v17 line ~586; R4 §2.9 | – (ADR) | – |

## Tests

- Library: parametrised parsing of `zones` JSON (incl. `setByLogic`),
  command strings, `currentZone` mapping.
- Integration (real `hass` + fake Miniserver): one valve per zone;
  `valve.open_valve` / `close_valve` via `hass.services.async_call(...,
  blocking=True)` send the expected commands; state unknown until
  `currentZone`; closing a zone that is not active sends nothing and raises
  a translated `ServiceValidationError`; `snapshot_platform`.
- **Non-vacuity proof:** use 1-based zone ids in `is_closed`; send `stop`
  for an inactive zone. Each must fail a named test.

## Documentation

ADR; `CHANGELOG.md` in both repos; `LIVE-CHECKS.md` `LC-B.24-1`;
`docs/integration.md` row for Irrigation.

## Out of scope

A `lock` entity; the admin `lock_control` service (separate, if the owner
wants it); rain/precipitation sensors (follow-up for B.11); setting zone
durations from HA (`setDuration`, follow-up as a `number`).

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools.
- Library ruff targets py313, the integration py314.
- Conventional commits (`feat(controls): irrigation model`,
  `feat(valve): …`, `docs(adr): …`), ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.

## Verification

Library worktree:

```
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
```

Integration worktree (with `L` pointing at the library **worktree** until
it is merged):

```
uv sync --locked
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_strings.py --check
uv run python scripts/check_coverage.py
L=~/github/wt/aioloxone-B.24/src
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q
# below the recommended floor; only if D2 allows, else report "skipped: below floor"
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker is up
```

`uv run pytest` in the integration resolves `aioloxone` from
`~/github/aioloxone` (B.1's `[tool.uv.sources]`); until the library branch is
merged there, rely on the `PYTHONPATH` run and say so in the report.

## Report

README §4.8, plus: the ADR's decision for `lock` and the open zone-id
question for `LC-B.24-1`.
