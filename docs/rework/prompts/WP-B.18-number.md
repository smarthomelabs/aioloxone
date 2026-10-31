# WP-B.18: number platform

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.18-number` off `main` |
| Depends on | WP-B.5, WP-A.9, WP-A.11 (merged) |
| Runs in parallel with | every other platform WP; must not run with B.3/B.4/B.5 |
| Size | S (≈ 1 day); run bundle with B.17 is fine |
| Owner | none |

You work in a git worktree of `ha-loxone-miniserver`:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.18 -b wp/B.18-number main
cd ~/github/wt/ha-loxone-miniserver-B.18
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`;
in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/04-loxone-protocol-and-features.md` §3.7 (Slider,
UpDownAnalog, ValueSelector) and the Structure File v17
(`~/Library/Caches/pyloxone/StructureFile-v17.txt`: Slider p.120,
"UpDownLeftRight analog" p.135, ValueSelector p.135).

## Goal

1. Parity: `Slider` and `ValueSelector` as number entities with unique id
   `<uuidAction>` and the snapshot's entity ids.
2. New: the analog up/down and left/right virtual inputs ("UpDownLeftRight
   analog", R4 S14 "UpDownAnalog") as numbers. Confirm the wire `type`
   strings in the Structure File (and in `~/github/loxone-mac/docs/pyloxone/control-types.json`,
   read-only); register every spelling it lists.
3. Range and step: Slider and the analog inputs from `details.min/max/step`
   (static); ValueSelector from its **states** `min`/`max`/`step` (dynamic,
   they can change at runtime). Unit from `details.format` through the A.8
   unit parser. Value `None` until the Miniserver reports it; a value
   outside the current range is shown, not clamped, but a write is clamped
   and rejected with a translated `ServiceValidationError` if out of range.
4. `error` state of the analog input → the entity is unavailable while it
   is set (document, test).
5. `tests/parity/pending/number.txt` (2 records) is empty and deleted.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/number.py:22` `DEFAULT_SLIDER_STEP`; `:25-45`
  setup; `:46-177` `LoxoneNumber` (Slider; sends the bare value at
  `:171`); `:178-234` `LoxoneValueSelector` (defaults `0/100` at
  `:178-179`, range from states).
- Fork tests to mine: `tests/test_value_selector.py`,
  `tests/test_simple_platforms.py`, `tests/test_units_from_formats.py`.

### Code from earlier WPs

`aioloxone.controls.inputs` (Slider, ValueSelector, UpDownAnalog / the
analog virtual inputs), `aioloxone.structure` units (A.8); B.5's registry,
entity and command decorator.

## Deliverables

- `custom_components/loxone_miniserver/number.py`: `SCHEMAS`, one
  `LoxoneNumberEntity` with `range_fn`, `value_fn`, `set_cmd`;
  `NumberMode.SLIDER` for Slider, `BOX` otherwise (document why);
  `PARALLEL_UPDATES = 1`.
- `strings/en/number.json`, `icons/number.json` (only if a non-default
  icon is justified).
- `tests/platforms/test_number.py` + snapshot; delete
  `tests/parity/pending/number.txt`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Slider: state `value`, details `min/max/step/format`, command `{value}` | D | Structure File v17 p.120 | A.9 | – |
| ValueSelector: range in **states** `min/max/step`, `increaseOnly` detail | D | p.135-136 | A.9 | – |
| Analog virtual input: `value`, `error`, `{value}` between min and max | D | p.135 | A.9 | – |
| Number formatting of the command (no exponent, `.` decimal, trailing zeros trimmed) | I | fork sends `f"{value}"` (`number.py:171`) | `number_command(value)` in A.9 | `LC-B.18-1` (volunteer: write 0.5 and 1e-07 style values to a Slider, read back) |
| A write is confirmed only by the next `value` | O | R4 §2.8 | entity base | – |

The owner's house has none of these blocks: everything here is fixture
fiction until a volunteer checks it; say so in the live-check entry.

## Tests (real `hass` + fake Miniserver)

- Slider and ValueSelector from the fork fixture: `unknown` after setup;
  `feed` → value; `hass.services.async_call("number", "set_value", {...},
  blocking=True)` sends the formatted value; state unchanged until fed.
- ValueSelector range follows fed `min`/`max`/`step` states.
- Out-of-range write → translated `ServiceValidationError`, nothing sent.
- Analog input (overlay `tests/fixtures/controls/B.18.json`): created,
  `error = 1` → unavailable, `0` → available.
- `snapshot_platform`.
- **Non-vacuity proof:** take the ValueSelector range from `details`
  instead of states; send `1e-07`; ignore `error`. Each must fail a named
  test.

## Documentation

`CHANGELOG.md` (analog virtual inputs are new); `LIVE-CHECKS.md`
`LC-B.18-1`; `docs/integration.md` supported-functions row.

## Out of scope

Configuration numbers for climate or ventilation (comfort temperatures,
presence min/max; post-1.0 or their own platform WPs), EnergyManager2
`MinSoc`/`MaxSpwr` writes (post-1.0), the value picker (B.27).

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools.
- Parity unique ids byte-for-byte; no `_attr_icon`; no hard-coded English.
- Conventional commits (`feat(number): …`), ending with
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

README §4.8, plus: the exact type strings registered for the analog inputs
and where they were confirmed.
