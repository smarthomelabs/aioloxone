# WP-B.17: select platform

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.17-select` off `main` |
| Depends on | WP-B.5, WP-A.9, WP-A.10 (merged) |
| Runs in parallel with | every other platform WP; must not run with B.3/B.4/B.5 |
| Size | S (≈ 1 day); run bundle with B.18 is fine |
| Owner | none (the sun-automation option rename is a user-visible change; the report must flag it) |

You work in a git worktree of `ha-loxone-miniserver`:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.17 -b wp/B.17-select main
cd ~/github/wt/ha-loxone-miniserver-B.17
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`;
in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/04-loxone-protocol-and-features.md` §3.1
(LightsceneRGB), §3.2 (Jalousie), §3.7 (Radio), §3.6 (IntercomV2 answers).

## Goal

1. Parity: `Radio` as a select (unique id `<uuidAction>`) and the Jalousie
   sun-automation select (`<uuidAction>/sun-auto`).
2. The LightsceneRGB scene select (`<uuidAction>/scene`) only when the
   control has a non-empty `sceneList` (the fixture's two have none, as
   on the owner's house; so it is not in the parity snapshot).
3. IntercomV2 "play answer" select, only if the Structure File documents
   `answers` and `playTts/{idx}` as A.10 models them; otherwise skip and
   say so.
4. Options are translation keys where the text is ours (`off`, `auto`,
   `shade`, the Radio "all off" fallback) and Loxone's own text where the
   user named it (Radio outputs, scene names). The current option is
   `None` until the Miniserver reports it.
5. `tests/parity/pending/select.txt` (2 records) is empty and deleted.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/select.py:22-25` `ALL_OFF_VALUE`,
  `ALL_OFF_DEFAULT_LABEL`; `:28-54` `jalousie_auto_command`
  (`NoAuto`/`auto`/`shade`), `jalousie_auto_option_from_state`; `:55-110`
  `_dedupe_label`, `build_option_maps` (Radio outputs, empty Radio is
  skipped, PS-19); `:111-174` setup (sun-auto only when the Jalousie has an
  `autoActive`/`autoState` stream); `:175-245` LightsceneRGB scene lookup
  and command; `:246-304` `LoxoneLightsceneRGBScene` (`/scene` at `:263`);
  `:305-391` `LoxoneSelect` (Radio: `reset` for all-off, number otherwise,
  `:375-377`); `:392-455` `LoxoneJalousieAuto` (`/sun-auto` at `:413`).
- `custom_components/loxone/helpers.py:251-266` `jalousie_auto_state_uuid`,
  `jalousie_auto_text_uuid`.
- Fork tests to mine: `tests/test_select_mapping.py`,
  `tests/test_jalousie_auto_states.py`, `tests/test_wp610_nfc_lightscene.py`.

### Code from earlier WPs

`aioloxone.controls.inputs` (Radio), `aioloxone.controls.lighting`
(LightsceneRGB), `aioloxone.controls.shading` (Jalousie auto states and
commands), `aioloxone.controls.intercom` (IntercomV2 answers); B.5's
registry and entity.

## Deliverables

- `custom_components/loxone_miniserver/select.py`: `SCHEMAS`, one
  `LoxoneSelectEntity` with `options_fn`, `current_fn`, `select_cmd`;
  `PARALLEL_UPDATES = 1`.
- `strings/en/select.json` (entity `sun_automation` with state keys `off`,
  `auto`, `shade`; `all_off`), `icons/select.json`.
- `tests/platforms/test_select.py` + snapshot; delete
  `tests/parity/pending/select.txt`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Radio: select output `{id}`, all off `reset`; state `activeOutput` (0 = all off) | D | Structure File v17 Radio | `Radio` in A.9 | – |
| Jalousie sun automation: `auto` / `NoAuto`; `shade` is a one-shot action | D | Structure File v17 Jalousie | A.10 | – |
| The state a `shade` leaves `autoActive` in | I | fork VERIFY `select.py:41-54` | `jalousie_auto_option(value)` | `LC-B.17-1`: on the house Jalousie, read `autoActive` before and after `shade` (owner present; it moves the blind) |
| LightsceneRGB scene select write path | I (inconclusive live, F#22) | fork `select.py:175-245` | A.9 `lightscene_scene_command` | F#22 carried |
| Read-back: the option changes only on the reported state | O | R4 §2.8 | entity base | – |

## Tests (real `hass` + fake Miniserver)

- Radio: options in the fixture order incl. the all-off label from
  `details` (or the translated fallback), `select_option` via
  `hass.services.async_call("select", "select_option", {...},
  blocking=True)` sends `{id}` or `reset`; current option follows
  `activeOutput`; empty Radio produces no entity and one debug log.
- Sun automation: options `off/auto/shade`, commands `NoAuto`/`auto`/`shade`;
  no entity for a Jalousie without the auto stream (overlay
  `tests/fixtures/controls/B.17.json`).
- LightsceneRGB with a populated `sceneList` (overlay) gets a select; the
  fixture ones do not.
- `snapshot_platform`.
- **Non-vacuity proof:** send `0` instead of `reset`, map `auto` to `Auto`
  state without the stream, create a zero-option Radio. Each must fail a
  named test.

## Documentation

- `CHANGELOG.md`, in a "Changed" line: the sun-automation select's options
  are now the translated keys `off`/`auto`/`shade` (the fork stored `Off`,
  `Auto`, `Shade`), so automations calling `select.select_option` with the
  old values must change. C.5's scanner should list them: add the pattern
  to the report for C.5.
- `LIVE-CHECKS.md`: `LC-B.17-1`; F#22 reference.

## Out of scope

The Jalousie cover entity and its entity services (B.8, B.28), ClimateController
mode select (post-1.0, R4 S14), LCV2 "active mood" select (moods are scenes and
light effects).

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools.
- Parity unique ids byte-for-byte; no `_attr_icon`; no hard-coded English.
- Conventional commits (`feat(select): …`), ending with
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
L=~/github/aioloxone/src
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q
# below the recommended floor; only if D2 allows, else report "skipped: below floor"
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker is up
```

## Report

README §4.8, plus: the option-value change for existing users (exact old
and new values), and whether the IntercomV2 answers select was built.
