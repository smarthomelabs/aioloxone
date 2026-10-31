# WP-B.14: switch platform

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.14-switch` off `main` |
| Depends on | WP-B.5 (registry, entity, parity scaffold), WP-A.9, WP-A.10, WP-A.11 (merged in `~/github/aioloxone`) |
| Runs in parallel with | every other platform WP (B.6–B.24); must not run with B.3/B.4/B.5 |
| Size | S (≈ 1 day); run bundle with B.15 and B.19 is fine |
| Owner | none |

You work in a git worktree of `ha-loxone-miniserver`:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.14 -b wp/B.14-switch main
cd ~/github/wt/ha-loxone-miniserver-B.14
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`,
and in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/01-current-state-audit.md` §1.3 and §4.3,
`docs/rework/research/04-loxone-protocol-and-features.md` §3.7 (Switch,
TimedSwitch) and §3.6 (IntercomV2).

## Goal

1. Every Loxone control that the fork exposed as a `switch` is a `switch`
   again, with the same unique id and entity id: `Switch`, `TimedSwitch`,
   the IntercomV2 mute, the IRoomControllerV2 comfort override and the
   LightControllerV2 presence switch.
2. State is `unknown` until the Miniserver reports it; a turn-on or
   turn-off never sets the state optimistically.
3. Commands go through the B.5 command decorator: a refused, locked or
   failed command raises a translated error to the caller.
4. `tests/parity/pending/switch.txt` is empty and deleted.

## Inputs

### Port from (fork at `d266d8e`)

Port behaviour, not structure.

- `custom_components/loxone/switch.py:27-70` setup; `:71-186`
  `LoxoneTimedSwitch` (`deactivationDelay`, `deactivationDelayTotal`,
  `pulse`); `:187-274` `LoxoneSwitch` (`active`, `on`/`off`); `:275-322`
  `LoxoneIntercomMuteSwitch` (`mute/1`, `mute/0`, unique id
  `<uuid>/mute`); `:323-389` `LoxoneRoomControllerOverride` (unique id
  `<uuid>_override`, `:340`); `:390-437` `LoxoneLightPresenceSwitch`
  (unique id = the `presence` state uuid).
- Fork tests to mine for cases: `tests/test_simple_platforms.py`,
  `tests/test_cov_event_handlers_switch.py`, `tests/test_intercom.py`,
  `tests/test_climate.py` (override switch), `tests/test_control_lock.py`.

### Research

- R1 §4.3 (unique-id formats), R8 §3 (keep them verbatim, D16).
- R4 §3.7: TimedSwitch `isStairwayLs`; a remaining-time sensor is a
  sensor (B.11), not part of this WP.

### Code from earlier WPs

- `aioloxone.controls.inputs` (A.9: `Switch`, `TimedSwitch`),
  `aioloxone.controls.lighting` (A.9: `LightControllerV2` presence state),
  `aioloxone.controls.intercom` (A.10: `IntercomV2` `muted`, mute command),
  `aioloxone.controls.climate` (A.11: `IRoomControllerV2` override
  commands).
- `custom_components/loxone_miniserver/registry.py`, `entity.py`,
  `commands.py`, `unique_ids.py`, `devices.py` (B.5).

## Deliverables

- `custom_components/loxone_miniserver/switch.py`: `SCHEMAS` entries and
  one `LoxoneSwitchEntity(LoxoneEntity, SwitchEntity)` driven by
  descriptions with `is_on_fn`, `turn_on_cmd`, `turn_off_cmd`;
  `PARALLEL_UPDATES = 1`.
- `strings/en/switch.json` (translation keys `comfort_override`,
  `presence_detection`, `mute`), `icons/switch.json`; run
  `scripts/build_strings.py`.
- `tests/platforms/test_switch.py` + `tests/platforms/snapshots/test_switch.ambr`.
- Delete `tests/parity/pending/switch.txt`.
- `quality_scale.yaml`: only the lines B.2 assigns to B.14 (none expected).

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Switch on/off by `on`/`off`, state `active` | D | Structure File v17, Switch | `aioloxone.controls.inputs.Switch` | – |
| TimedSwitch: `on` = permanently on (`deactivationDelay` −1), `pulse` = start the countdown, `off` = off; state on iff `deactivationDelay != 0`. The fork's `turn_on` sends `pulse` (`switch.py:116`); keep that for parity and document that a stairwell switch (`isStairwayLs`) ignores `pulse` while permanently on | D | Structure File v17 p.133 (TimedSwitch); fork `switch.py:71-186` | `TimedSwitch` builder in A.9 | – (`LC-B.14-1` only if you deviate from the fork's `pulse`) |
| IntercomV2 mute `mute/1` / `mute/0`, state `muted` | D | Structure File v17, IntercomV2 (R4 §2.13) | `IntercomV2` builder | fork F#17 (intercom outputs, mute) carried over |
| Comfort override switch semantics (fork `switch.py:323-389`) | I | fork only, no room controller in the house | `aioloxone.controls.climate` helper named in A.11 | carry fork F#26/F#27 reference |
| LCV2 `presence/on`/`presence/off` | D | R4 §3.1 | `LightControllerV2` builder | – |
| A command reply never proves the switch moved | O | R4 §2.8 | B.5 read-back | – |

## Tests (real `hass` + fake Miniserver)

Use the B.3 fixtures (`setup_integration`, `feed`, `sent_commands`) and the
frozen fork fixture.

- Each of the five fixture switches: `unknown` after setup; `feed` its state
  uuid → `on`/`off`; `hass.services.async_call("switch", "turn_on", {...},
  blocking=True)` sends the exact wire command; the state stays as it was
  until a fed value changes it.
- A locked control (`jLocked` with `locked: 1`, via an overlay
  `tests/fixtures/controls/B.14.json`) raises the translated
  `ServiceValidationError` and sends nothing.
- A command the fake rejects raises `HomeAssistantError` with
  `translation_key`.
- `snapshot_platform` for the switch platform alone.
- Parity: `tests/parity/test_parity.py` passes with the pending file gone.
- **Non-vacuity proof:** set the state optimistically in `turn_on`, swap
  `mute/1` and `mute/0`, and change the override unique-id suffix to
  `-override`; each must fail a named test. Record commands and failures
  in the commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: one prose line.
- `LIVE-CHECKS.md`: `LC-B.14-1` only if you change the TimedSwitch turn-on
  command from the fork's `pulse`. Note: the fork sends `On`/`Off`
  capitalised for `Switch` (`switch.py:223,232`); commands are
  case-insensitive [O] (R4 §2.1), so lower case is fine.

## Out of scope

The TimedSwitch remaining-time sensor (B.11), the alarm motion switch
(`dismv`, follow-up after B.20), Jalousie sun automation (B.17), any new
switch beyond parity.

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools.
- Unique ids byte-for-byte as in the fork; never set `entity_id`.
- No `_attr_icon`, no hard-coded English names.
- Conventional commits (`feat(switch): …`), bodies citing fork lines and
  the non-vacuity evidence, ending with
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

README §4.8, plus: the five parity unique ids and their entity ids as
produced. Note: the fork sends the override as `override/1` /
`stopOverride` (`switch.py:347,356`) and LCV2 presence to
`<uuid>/presence` (`:411-415`); say which library builders replaced them.
