# WP-B.15: button platform

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.15-button` off `main` |
| Depends on | WP-B.5, WP-A.9, WP-A.10, WP-A.11 (merged) |
| Runs in parallel with | every other platform WP; must not run with B.3/B.4/B.5 |
| Size | S (≈ 1 day); may run as a bundle with B.14 and B.19 |
| Owner | none |

You work in a git worktree of `ha-loxone-miniserver`:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.15 -b wp/B.15-button main
cd ~/github/wt/ha-loxone-miniserver-B.15
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`;
in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/04-loxone-protocol-and-features.md` §3.5–§3.7,
`docs/rework/research/01-current-state-audit.md` §4.3.

## Goal

The `button` platform owns **every** press-only action, whatever feature it
belongs to, so that feature WPs never edit `button.py`:

1. Parity: `Pushbutton`, the two `UpDownDigital` sides (`/up`, `/down`),
   intercom outputs (one per output sub-control, named by Loxone) and the
   intercom `Answer` button (`/answer`), for `Intercom` and `IntercomV2`.
2. New, from documented commands: Alarm acknowledge (`quit`), SmokeAlarm
   mute and confirm, Ventilation filter acknowledge (`ackFilterChange`).
   New unique ids use the fork's `<uuidAction>/<key>` convention.
3. A press awaits the Miniserver reply through the B.5 decorator and raises
   a translated error on failure; a locked or read-only control offers no
   button (or refuses, per B.5's rule).
4. `tests/parity/pending/button.txt` (7 records) is empty and deleted.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/button.py:24-67` setup; `:68-137`
  `LoxoneButton` (Pushbutton, `pulse` at `:122`); `:138-185`
  `LoxoneUpDownDigitalButton` (unique id `<uuid>/<direction>` at `:158`,
  sends `UpOn`/`DownOn` at `:173`); `:186-208`
  `LoxoneIntercomOutputButton`; `:209-237` `LoxoneIntercomAnswerButton`
  (`<uuid>/answer`, `answer`).
- `custom_components/loxone/intercom.py:47-125` device info and
  `intercom_output_kwargs`; `:130-176` the obsolete intercom-switch
  migration (not ported: the new domain has no old switches; C.3 lists
  upstream intercom switches as "not continued").
- Fork tests to mine: `tests/test_simple_platforms.py`,
  `tests/test_intercom.py`, `tests/test_wp66_controls.py`.

### Parity records (fork `tests/snapshots/entity_names.json`)

7 buttons: Pushbutton `<uuidAction>` (name `None`), UpDownDigital
`<uuid>/up` and `<uuid>/down` (names "Up"/"Down"), Intercom and IntercomV2
`<uuid>/answer` ("Answer"), and one output each with the output
sub-control's own `uuidAction` (names "Door Lock", "Door Opener", taken
from Loxone, so not translated).

### Code from earlier WPs

`aioloxone.controls.inputs` (Pushbutton, UpDownDigital), 
`aioloxone.controls.intercom` (outputs, answer),
`aioloxone.controls.security` (Alarm `quit`, SmokeAlarm `mute`/`confirm`),
`aioloxone.controls.climate` (Ventilation `ackFilterChange`); B.5's
`registry.py`, `entity.py`, `commands.py`, `unique_ids.py`, `devices.py`.

## Deliverables

- `custom_components/loxone_miniserver/button.py`: `SCHEMAS` and one
  `LoxoneButtonEntity` with `press_cmd` in the description;
  `PARALLEL_UPDATES = 1`.
- Unique-id builders for the new keys in `unique_ids.py` only if B.5 did
  not provide a generic `sub_uid(uuid, key)`; otherwise use it.
- `strings/en/button.json` (`answer`, `up`, `down`, `acknowledge_alarm`,
  `mute_smoke_alarm`, `confirm_smoke_alarm`, `acknowledge_filter`),
  `icons/button.json`.
- `tests/platforms/test_button.py` + snapshot; delete
  `tests/parity/pending/button.txt`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Pushbutton press = `pulse` ("if the button was only tapped") | D | Structure File v17 p.110 | `Pushbutton` builder | – |
| UpDownDigital: `PulseUp`/`PulseDown` exist since Config 8.0; the fork sends `UpOn`/`DownOn` and never `…Off` | D / O (fork) | Structure File v17 p.134 (`UpDownLeftRight digital`); fork F#18 | `updown_press_command(side)` in A.9 | Carry F#18. Recommended: `PulseUp`/`PulseDown` (a held `UpOn` never releases). If A.9 chose otherwise, follow A.9 and say so |
| Intercom outputs are Pushbutton sub-controls: press = `pulse` on the output's uuid | D / O | fork `button.py:186-208`, R4 §3.6 | A.10 | F#17 carried |
| Intercom answer = `answer` | D | R4 §2.13 | A.10 | F#17 |
| Alarm `quit` acknowledges | D | R4 §3.5 | A.10 | `LC-B.15-1` (unsecured alarm in the house: press after a test alarm only with the owner present; read `level` back) |
| SmokeAlarm `mute`, `confirm` | D | R4 §3.5 | A.10 | volunteer hardware |
| Ventilation `ackFilterChange` | D | R4 §3.3 | A.11 | `LC-B.15-2` (read-only first: is there a filter-change state on the house's Ventilation?) |
| A `Code 200` reply does not prove the press happened | O | R4 §2.8 | – | – |

Buttons have no state to read back; do not invent one.

## Tests (real `hass` + fake Miniserver)

- Each parity button exists with the snapshot's entity id; `button.press`
  via `hass.services.async_call("button", "press", {...}, blocking=True)`
  sends the exact wire command to the exact uuid (output sub-control uuid,
  not the intercom's).
- New buttons appear only for controls that have the command (overlay
  `tests/fixtures/controls/B.15.json` with a SmokeAlarm, an Alarm and a
  Ventilation if the frozen fixture lacks what you need).
- A rejected command raises translated `HomeAssistantError`; a locked
  control raises translated `ServiceValidationError`.
- A secured Alarm `quit`: decide from the Structure File whether it needs
  the code; if it does, the button is not created (no code UI on a button)
  and the report says so.
- `snapshot_platform` for the button platform alone.
- **Non-vacuity proof:** send `on` instead of `pulse`, send to the intercom
  uuid instead of the output uuid, drop the `/answer` suffix. Each must
  fail a named test.

## Documentation

`CHANGELOG.md` (new acknowledge/mute buttons); `LIVE-CHECKS.md`
`LC-B.15-1`, `LC-B.15-2`, and F#18 updated with the chosen command.

## Out of scope

NfcCodeTouch output buttons (secured, post-1.0, R4 S11), central-object
buttons (post-1.0), event entities for pushbutton presses (B.16),
LightsceneRGB scenes (B.17), ClimateController `resetMaintenance`.

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools.
- Parity unique ids byte-for-byte; never set `entity_id`; no `_attr_icon`.
- Conventional commits (`feat(button): …`), ending with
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

README §4.8, plus: the UpDownDigital command used and why, the secured
`quit` decision, and the list of new unique-id keys.
