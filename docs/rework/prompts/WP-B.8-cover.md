# WP-B.8: cover (Jalousie, Gate, Window)

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.8-cover` off `main` |
| Depends on | WP-B.5, WP-A.10 (merged) |
| Runs in parallel with | all other platform WPs; WP-B.28 waits for this one (it registers the cover entity services) |
| Size | M (≈ 1.5 days) |
| Owner | hardware, after merge: F#34 (Gate stop) and `LC-B.8-*` on the house (one Gate, one Jalousie); writes need the owner's explicit permission at the time |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.8 -b wp/B.8-cover main
cd ~/github/wt/ha-loxone-miniserver-B.8
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`,
the prompts README §2/§4, R4 §3.2 (Jalousie, Gate, Window), R1 §3.2 rows
"Jalousie position inversion" and "Window stop".

## Goal

1. The 4 fork covers reappear with identical unique ids and entity ids.
2. Jalousie: position (Loxone 0 = up, 1 = down → HA 100 = open,
   inverted, live-verified), tilt from `shadePosition`, open/close/stop,
   set position (`manualPosition`), set tilt (`manualLamelle`, with the
   fork's jitter workaround behind the A.10 helper), device class from
   `details.animation` (blind/shutter/awning/curtain).
3. Gate: position 1 = open, `active` −1/0/1 → opening/closing, `open`,
   `close`, `stop` behind `gate_stop_command` (F#34 open), set position
   only where the fork supported it, device class garage/gate from
   `animation`.
4. Window: `fullopen`, `fullclose`, `moveToPosition/…`, unconditional
   `stop` (fork decision), opening/closing from `direction`.
5. Entity methods `async_enable_sun_automation`,
   `async_disable_sun_automation`, `async_quick_shade` on the Jalousie
   entity; WP-B.28 registers the services that call them (do not register
   services here).
6. Moving state and position are unknown until the Miniserver reports
   them; no optimistic position after a command.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/cover.py:50-134` helpers (`_lamelle_command`,
  `gate_stop_command`, `gate_set_position_command`, `gate_device_class`,
  `jalousie_device_class`; these are in `aioloxone.controls.shading`
  after A.10), `:151-209` setup and the entity-service registration
  (`:189-209`, moves to B.28), `:211-335` `LoxoneGate`, `:336-455`
  `LoxoneWindow`, `:456-745` `LoxoneJalousie`.
- `custom_components/loxone/helpers.py:251-266`
  `jalousie_auto_state_uuid`, `jalousie_auto_text_uuid` (sun automation
  state for attributes).
- Fork tests: `tests/test_cover.py` (562 lines), `tests/test_cover_flags.py`,
  `tests/test_cov_climate_cover.py` (cover parts),
  `tests/test_jalousie_auto_states.py`.

### Code from earlier WPs

`aioloxone.controls.shading` (`Jalousie`, `Gate`, `Window` and their
builders), B.5 `registry.py`/`entity.py`/`commands.py`, the `cover.py`
stub, B.3 harness.

## Deliverables

- `custom_components/loxone_miniserver/cover.py`: `SCHEMAS`, entity
  classes for Jalousie, Gate, Window; the three entity methods above;
  `PARALLEL_UPDATES = 1` (or `0` per B.5).
- `strings/en/cover.json` (exceptions, e.g. `sun_automation_unsupported`),
  `icons/cover.json` only if needed.
- `tests/platforms/test_cover.py` + snapshot; delete
  `tests/parity/pending/cover.txt`.

## Parity target (domain `cover`: 4)

All `<uuidAction>`: Gate `63746c3a-017f-…`, Window `63746c3a-017b-…`,
Jalousie `63746c3a-0172-…` and `63746c3a-019b-…` (one fixture Jalousie
has `animation: true`, the other `0`; keep the device class each one had
in the fork).

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Jalousie position inverted (Loxone 1.0 = closed) | [O] live-verified | R1 §3.2 | A.10 `jalousie_position_to_percent` (or the name A.10 chose) | – |
| Lamelle command with jitter | [O] fork workaround | fork `cover.py:50-73` | `_lamelle_command` (A.10) | – |
| Gate `stop` stops a moving gate | [I] | F#34, upstream `a802e1b` | `gate_stop_command` | F#34 |
| Gate position command | [I] | fork `cover.py:88` | `gate_set_position_command` | LC-B.8-1 |
| Window `stop` unconditional | fork decision [I] | fork `cover.py:75` comment | A.10 window builder | LC-B.8-2 (volunteer with a Window) |
| Device class from `animation` | [D] details, [I] mapping | fork `cover.py:111-134` | A.10 | – |
| Sun automation via `auto` / `NoAuto`; quick shade via `shade` | [D] | R4 §3.2 Jalousie commands | A.10 builders | LC-B.8-3 |

## Tests

- Parity: 4 unique ids, entity ids, device classes.
- Jalousie: feed `position` 0.25 → `current_cover_position` 75; tilt from
  `shadePosition`; `cover.set_cover_position` 30 sends
  `manualPosition/70`; open/close/stop strings; position unchanged until
  the fake pushes a new value.
- Gate: `active` 1 → opening, −1 → closing; `stop` sends the helper's
  command.
- Window: open/close/set position/stop strings; direction → opening/closing.
- Entity methods: calling them on the entity (through
  `hass.services.async_call` once B.28 exists; until then via the entity
  object obtained from the platform in a test helper) sends `auto`,
  `NoAuto`, `shade`.
- Locked Jalousie refuses commands with the translated error.
- Snapshot.
- **Non-vacuity:** drop the inversion; make `stop` conditional again on
  the Window; record failing tests.

## Documentation

CHANGELOG; `LIVE-CHECKS.md`: carry F#34, add LC-B.8-1..3.

## Out of scope

Service registration (B.28), the sun-automation select (B.17), safety /
locked / problem binary sensors (B.13), central covers, `PartiallyOpen`
button (post-1.0, R4 §3.2).

## Rules

No push/PR/tag/posting; no device contact; no `mcp__loxone__*`. Commits
`feat(cover): …` ending with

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
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # only if D2 floor <= 2026.9
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q   # only if D2 floor <= 2026.8
```

## Report

README §4.8, plus the entity-method names B.28 must call and the live
checks the owner may run on the Gate and Jalousie.
