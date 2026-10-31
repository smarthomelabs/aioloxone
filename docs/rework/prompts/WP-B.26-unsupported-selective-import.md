# WP-B.26: Unsupported controls, selective import, supported-blocks page

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.26-unsupported-selective-import` off `main` |
| Depends on | WP-B.4, WP-B.5 (merged); best after most platform WPs, so the generated page is meaningful (it regenerates anyway) |
| Runs in parallel with | WP-B.27 (B.27 owns `subentry_flow.py`; this WP owns the options step), WP-B.28, C.2/C.3 |
| Size | M (≈ 2 days) |
| Owner | **D18** selective-import default (if unanswered: import everything; the preview offers exclusions) |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.26 -b wp/B.26-unsupported-selective-import main
cd ~/github/wt/ha-loxone-miniserver-B.26
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`; in the fork
(`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/00-rework-proposal.md` §5.1 items 14–15;
`docs/rework/research/05-community-and-competitors.md` (differentiators 4
and 6; `grep -n "differentiator" …`);
`docs/rework/research/04-loxone-protocol-and-features.md` §3.8 ("stay
tolerant of unknown types"), §3 (the catalogue: what is supported);
`docs/rework/research/07-platinum-gap-audit.md` §2.3 `docs-supported-functions`;
`docs/rework/research/02-ha-best-practices.md` §2.3 (generated docs).

## Goal

1. **Unsupported controls are visible, not dropped.** Every control (and
   visualised sub-control) whose type has no schema gets one diagnostic
   sensor, **disabled by default**, named by translation key
   (`unsupported_control`, placeholder `type`), with state = the Loxone
   type and attributes listing its state names (not values). Controls with
   `type == ""` (do not visualise, R4 §2.9) are skipped silently.
2. **One repair issue per entry** (`unsupported_controls`, not fixable,
   severity warning, `config_entry_id=`) listing the unsupported types with
   counts, and a link to a **copyable, redacted structure snippet** per type
   (states names, details keys and value types, no names, rooms, uuids or
   values beyond enums) so a user can paste it into a "new control type"
   issue.
3. **Selective import with a preview** (options step `import`): a list of
   the Miniserver's controls grouped by room and type, with counts of the
   entities each would create; the user unchecks rooms, types or single
   controls; the exclusion set is stored in options; excluded controls get
   no entities and their existing devices are removed on reload; nothing
   is excluded by default (D18).
4. **Generated supported-blocks page**: `scripts/gen_supported.py` writes
   `docs/supported-controls.md` from the registry (type → platforms,
   entity names, notes, evidence/live-check status), and a test fails when
   the committed page is stale.

## Inputs

### Port from (fork at `d266d8e`)

- No fork code: the fork drops unknown types silently (R5 differentiator
  6). Use the fork's README "Supported functions" table
  (`README.md:162-210`) and `docs/fork-vs-upstream.md` only as wording
  references.
- `custom_components/loxone/diagnostics.py:34-57` (`REDACT_KEYS`,
  `_jsononly`): the redaction idea for the snippet; the new snippet comes
  from the library anonymiser (A.15) if exported, else build a shape-only
  summary here.

### Code from earlier WPs

B.5 `registry.unmatched_controls`, `platform_setup`, `ControlSchema`;
B.4 `options_flow.OPTION_STEPS`; B.25 `dynamic.py` (must respect the
exclusion set: add one call `selective.is_excluded(entry, control)` where
B.25 builds entities; if B.25 is not merged yet, add the check to
`platform_setup` only and note it); A.8 `Structure` (rooms, categories),
A.15 anonymiser (`aioloxone.cli.anonymise` or as exported).

## Deliverables

- `unsupported.py`: schema `UNSUPPORTED_SCHEMA` (platform sensor,
  `entity_category=DIAGNOSTIC`, `entity_registry_enabled_default=False`,
  unique id `<uuidAction>` — check it cannot collide with a supported
  entity of the same platform: unsupported types have no sensor schema by
  definition, but a type that later gains a sensor schema would reuse the
  id; document that this is intended: the entity is adopted by the real
  schema and its registry entry kept), `async_update_unsupported_issue(hass,
  entry, structure)`, `structure_snippet(control) -> str` (JSON, shape only).
  `sensor.py` imports `unsupported.SCHEMAS` the same way it imports
  `energy`/`health` (one line; B.11 owns `sensor.py` otherwise).
- `selective.py`: option key `excluded` (`{"rooms": [...], "types":
  [...], "controls": [...]}` of uuids/type names), `is_excluded(entry,
  control) -> bool`, `preview(structure, schemas) -> list[PreviewRow]`.
- `options_flow.py`: register step `import` in `OPTION_STEPS`; a
  multi-select per room and per type, plus a "single controls" step for
  controls inside included rooms/types (keep it to two pages); the preview
  text lists entity counts.
- `scripts/gen_supported.py` and `docs/supported-controls.md`; table
  columns: Loxone type, HA platforms, entities (translation-key names),
  since version, evidence (D/O/I) and open live checks (read
  `LIVE-CHECKS.md` IDs from the schema's `live_checks` field: add an
  optional `live_checks: tuple[str, ...] = ()` and `notes: str = ""` to
  `ControlSchema`, a small edit to B.5's dataclass, documented).
- `strings/en/unsupported.json`, `strings/en/options.json` additions for
  the `import` step (B.4 owns the file: add only the `import` subtree),
  `icons/unsupported.json`.
- `tests/unsupported/`, `tests/selective/`, `tests/docs/test_supported_page.py`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Unknown types must be tolerated, logged once at debug, never crash setup | [R] + design | R4 §3.8 | `unmatched_controls` | – |
| `type == ""` means "do not visualise" | [D] Structure File | R4 §2.9 | skip in `unsupported.py` | – |
| User value: see what is unsupported and file a precise request | user need | R5 differentiators 4 and 6 | issue + snippet | – |
| The snippet must not leak names, rooms, uuids, serial, users | security | proposal §3 rule 5 | `structure_snippet` | – |

## Tests (real `hass`, fake Miniserver)

- Fixture overlay with two unknown types (`Sauna`, `MyFutureType`) and one
  `type: ""`: two disabled diagnostic sensors exist, none for `""`; the
  issue lists both types with counts; the snippet contains no uuid, name,
  room or serial (regex over the snippet against the fixture values).
- Options `import`: exclude a room → reload → its controls have no
  entities and their devices are gone; include it again → back; the
  preview counts match the entities created (compare with the entity
  registry).
- `docs/supported-controls.md` up to date (`gen_supported.py --check`).
- **Non-vacuity proof:** create entities for `type == ""`; leave the room
  name in the snippet; ignore the exclusion set in `platform_setup`;
  hand-edit the generated page. Each must fail a named test; record in
  commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: unsupported blocks show up as disabled
  diagnostics with a repair; choose which blocks to import; prose voice.
- `docs/integration.md`: "Supported functionality" links
  `supported-controls.md`; "Configuration options" gains the import step.

## Out of scope

Implementing support for any new type; the docs site build (C.9);
excluding single entities of a control (users disable entities in HA).

## Rules

- Do not push, tag, publish or open anything on GitHub; never contact the
  Miniserver or the owner's Home Assistant; never use `mcp__loxone__*`.
- No content from the owner's private structure file in tests or docs.
- Small commits (`feat(unsupported): …`, `feat(options): …`, `docs: …`),
  no `Signed-off-by`, each ending with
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
uv run python scripts/gen_supported.py --check
uv run python scripts/check_coverage.py --report
L=~/github/aioloxone/src
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q          # HA 2026.11.0b0
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # HA 2026.9.1, only if D2 floor <= 2026.9
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q   # HA 2026.8.1, only if D2 floor <= 2026.8
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker runs
```

## Report

README §4.8, plus: the D18 answer used, a sample redacted snippet, the
generated page's row count, and whether B.25 was merged (exclusion check
location).
