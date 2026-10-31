# WP-C.7: Takeover end-to-end suite

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/C.7-takeover-e2e` off `main` |
| Depends on | WP-C.4, C.5, C.6 and WP-B.30 (all platforms; parity pending dir gone), merged |
| Runs in parallel with | C.8, C.9 |
| Size | M (≈ 2 days; R8 §7.1 step 9, on the critical path) |
| Owner | none |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-C.7 -b wp/C.7-takeover-e2e main
cd ~/github/wt/ha-loxone-miniserver-C.7
```

Read first: `AGENTS.md`, `.agents/skills/takeover-migration/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`; in the fork
`docs/rework/research/08-domain-switch-workplan.md` §6 (tests 1–10, the
authority), §2.1 "Statistics and history", §7.2 R1/R3.

## Goal

Prove, against recorded installs and real HA, that a takeover keeps
everything users care about, on the minimum, latest and beta HA. C.3–C.6
tested their parts; this WP closes the gaps listed in R8 §6 and makes the
suite the release gate for the migration.

## Inputs

- C.1 fixtures (`tests/fixtures/takeover/<variant>/`, `customise`), C.3
  engine, C.4 rollback, C.5 scanner, C.6 shims.
- `tests/parity/entity_names.json` and the extended contract
  `tests/parity/entity_contract.json` (unit, state_class, device_class) from
  B.30, the source of truth for test 7.
- The fork's `tests/fixtures/LoxAPP3.json` served by `fake_miniserver`.
- Core references: `core:tests/components/marketplace/test_takeover.py:196-271`
  (double boot), recorder `core:homeassistant/components/recorder/entity_registry.py:24-44`
  (reacts only to entity_id changes).

## Deliverables

`tests/takeover/test_e2e.py` (and helpers in `tests/takeover/`) covering R8
§6, item by item; reuse the existing tests where C.3–C.6 already cover an
item and reference them in a coverage table in the module docstring instead
of duplicating:

1. **End-to-end per variant** (`upstream_v4`, `fork_v5`, `two_miniservers`,
   each plain and `customise`d): boot, flow, setup; every snapshot field of
   R8 §6's tables unchanged except platform, config entry, identifiers;
   user-disabled stays `user`, config-entry-derived becomes `None`; device ids
   unchanged; legacy entry disabled; legacy issues deleted; **second boot
   changes nothing**.
2. **Statistics**: with `recorder_mock`, `async_import_statistics` for a
   Meter energy sensor and a temperature sensor before the takeover; after it,
   `statistics_during_period` and `list_statistic_ids` are identical, and
   **no** "units changed / state class removed" issue is raised by the
   sensor statistics validator (R8 §2.1 residual risk).
3. **Idempotency and crash**: crash after N moves for N in {1, half, all-1};
   snapshot not overwritten; running the flow twice for the same serial
   aborts `already_configured`.
4. **Collisions**: fresh `loxone_miniserver` entry first (`…_2` entities)
   → legacy wins; identifier already claimed → re-pointed.
5. **Guards**: legacy `LOADED` → no adoption + `takeover_blocked`; legacy
   code uninstalled → takeover works and rollback is not offered.
6. **Rollback** round trip: registries equal the fixture (except
   `modified_at`); aliases removed first, old services register afterwards.
7. **1:1 mapping**: build a v5 registry from `tests/parity/entity_names.json`
   (110 records) into `hass_storage`, take over, set up against the same
   `LoxAPP3.json`; every `(domain, unique_id)` is claimed by a **loaded**
   entity with the identical entity_id; no entity_id ends in `_2`; the "not
   continued" list is empty or exactly the declared exceptions (list them in
   `tests/takeover/not_continued_allowlist.txt` with one reason per line,
   e.g. upstream intercom `switch` → fork `button`), and for the fork_v5
   variant it must equal the union of `tests/parity/declared_exceptions/*.yaml`
   (B.5/B.30); unit, state class and
   device class equal `entity_contract.json`.
8. **Scanner**: covered by C.5; add the full-fixture run here (all variants
   with the C.5 YAML set) and assert the issue placeholder text.
9. **Shims**: covered by C.6; add the combined case "taken over + rollback +
   re-takeover" to prove aliases/listeners never leak.
10. **Matrix**: the suite runs in CI on min/latest/beta (B.1 matrix) and
    locally in the 2026.11b venv; mark nothing as skipped by HA version
    without a reason string.

Also: `scripts/takeover_dry_run.py` for C.10: given a path to a **copy** of
a `.storage` folder, boots a throwaway HA in a temp dir with the new
integration and a fake Miniserver serving a structure file the user points
to, runs the takeover, and prints a diff report (moved, collisions, not
continued, scanner findings). It never writes to the given path: it copies
it into its own temp dir first, and it refuses to start unless the
`--i-made-a-copy` flag is passed.

## Semantics and evidence

All expectations are core behaviour already cited in R8 §2.1 ([D]) or the
fork's recorded registry formats ([O], C.1). No new inference.

## Tests

The deliverable is tests. **Non-vacuity proof** for the new cases: give one
taken-over sensor a different unit in its description (test 2 and 7 must
fail), skip one entity in adoption (test 7 fails with that unique id named),
make the second boot re-run the snapshot write (test 1 fails). Record in the
commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: one line (no user-visible change).
- `docs/decisions/C.7-not-continued.md`: the allowlist and why each entry
  cannot be continued.
- Hand C.9/C.10 the dry-run script usage (docstring + a section in
  `docs/release/takeover-dry-run.md` if C.10 has not created the folder yet,
  create it with only that page).

## Out of scope

New takeover behaviour (fix it in a follow-up WP if a test finds a bug;
report it instead of silently patching C.3–C.6 beyond a minimal fix),
running the dry run on the owner's real storage (C.10, owner).

## Rules

- No push, tag, PR or posting. No live Miniserver or owner HA.
- Commits `test(takeover): …`; a bug fix found here is its own `fix(takeover): …`
  commit with the failing test named; end with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```

## Verification

```
uv sync --locked
uv run pytest -q
uv run pytest -q tests/takeover -p no:randomly     # the suite alone, deterministic order
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
L=~/github/aioloxone/src; D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q
```

## Report

README §4.8, plus: the R8 §6 coverage table (test → test id), the
not-continued allowlist, every bug found and fixed (with its failing test),
and the run time of the takeover suite.
