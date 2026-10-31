# WP-B.7: scene (LightControllerV2 moods, scene pushbuttons)

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.7-scene` off `main` |
| Depends on | WP-B.5, WP-A.9 (merged) |
| Runs in parallel with | all other platform WPs; bundle candidate with B.23 |
| Size | S (≈ 1 day) |
| Owner | none |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.7 -b wp/B.7-scene main
cd ~/github/wt/ha-loxone-miniserver-B.7
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, the prompts README §2/§4, R4 §3.1
(LightControllerV2) and §3.7 (Pushbutton `type 511`), R1 §2.2 item 5
(bus events as internal API).

## Goal

1. One `scene` entity per LCV2 mood, unique id `<lcv2 uuidAction>-<moodId>`
   (fork format, `scene.py:144`), on the LCV2's device. Activating it sends
   `changeTo/<moodId>` to the controller through the B.5 command path:
   **no bus event** (the fork fired `loxone_send`, `scene.py:153`).
2. The mood list comes from the LCV2's `moodList` **state** (runtime text
   state), not the structure file; moods that appear or disappear at runtime
   add or remove scene entities live (the fork created them by listening
   to `loxone_event`, `scene.py:127`). Off moods (0, 778) produce no scene.
3. Pushbuttons with `details.type == 511` additionally get a `scene`
   entity (`pulse`) [D] (R4 S10). Decide the unique id and write it down;
   it is new, so it must not collide with the pushbutton's `button`
   (`<uuidAction>` in another domain is allowed; prefer `<uuidAction>` and
   document why).
4. The option `generate_scenes` (fork default True) keeps its meaning
   (defined in B.4's options flow).

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/scene.py:22-41` `parse_mood_list` (now in
  `aioloxone.controls.lighting` after A.9), `:42-131` setup (mood
  discovery via the bus, `generate_scenes`), `:132-156` `Loxonelightscene`.
- Fork tests: `tests/test_lights.py` (scene parts), `tests/test_simple_platforms.py`
  (search for `scene`), `tests/test_wp66_controls.py` (Pushbutton).

### Code from earlier WPs

`aioloxone.controls.lighting.LightControllerV2` (mood list, off ids),
`Pushbutton` (type), B.5 `registry.py`, `entity.py`, `commands.py`,
`unique_ids.py`; `scene.py` stub; B.3 harness. The runtime "add entities
later" callback: if B.25 has merged, use its API; otherwise keep the
`async_add_entities` callback in the platform module and add a TODO naming
B.25.

## Deliverables

- `custom_components/loxone_miniserver/scene.py`: `SCHEMAS`, mood scene
  entity, scene-pushbutton entity, live add/remove on `moodList` change.
  `PARALLEL_UPDATES = 1` (or `0` per B.5's rule).
- `strings/en/scene.json` (exceptions only; scene names are project
  text: moods use the mood name with `has_entity_name` and
  `name=<mood name>` taken from the Miniserver, not translated).
- `tests/platforms/test_scene.py` + snapshot.
- `tests/parity/pending/scene.txt` deleted if B.5 created it (the fork snapshot has **0**
  scene records: its fixture carries no runtime `moodList`; parity here is
  the unique-id format, asserted by a unit test of the B.5 builder).

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| `moodList` is a runtime text state (JSON list of `{id, name, …}`) | [O] shape | R4 §3.1, fork `scene.py:22` | `parse_mood_list` (A.9) | – |
| Off moods 0 / 778 are not scenes | [I] 778 | F#29 | `OFF_MOOD_IDS` (A.9) | F#29 |
| Pushbutton `type 511` is a scene | [D] | Structure File v17 Pushbutton details | A.9 `Pushbutton.is_scene` | LC-B.7-1 (volunteer with a scene pushbutton) |

## Tests

- Feed a `moodList` text state → one scene per non-off mood, unique id
  `<uuid>-<id>`, on the LCV2 device; a second `moodList` without a mood
  removes that entity and its registry entry.
- `hass.services.async_call("scene", "turn_on", {"entity_id": …}, blocking=True)`
  sends `changeTo/<id>` to the controller uuid; no event fired on the bus
  (assert with a bus listener for `loxone_send` that stays silent).
- Option `generate_scenes = False` → no scene entities.
- Scene pushbutton: `scene.turn_on` sends `pulse`.
- Snapshot.
- **Non-vacuity:** reintroduce firing `loxone_send` instead of the
  command path, and drop the off-mood filter; record failing tests.

## Documentation

CHANGELOG (scenes no longer go through the event bus); `LIVE-CHECKS.md`
`LC-B.7-1`.

## Out of scope

The LCV2 `effect` list (B.6), LightsceneRGB scene select (B.17), central
`setMoods`, autopilot scenes, `addMood`/`removeMood`.

## Rules

No push/PR/tag/posting; no device contact; no `mcp__loxone__*`. Commits
`feat(scene): …` ending with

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

README §4.8, plus the unique id chosen for scene pushbuttons and how
runtime add/remove is wired (own callback or B.25 API).
