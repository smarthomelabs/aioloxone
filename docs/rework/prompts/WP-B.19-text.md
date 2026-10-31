# WP-B.19: text platform (TextInput)

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.19-text` off `main` |
| Depends on | WP-B.5, WP-A.9 (merged) |
| Runs in parallel with | every other platform WP; must not run with B.3/B.4/B.5 |
| Size | S (≈ 0.5 day); run bundle with B.14 and B.15 is fine |
| Owner | none |

You work in a git worktree of `ha-loxone-miniserver`:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.19 -b wp/B.19-text main
cd ~/github/wt/ha-loxone-miniserver-B.19
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`; in the fork
(`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/review/prompts/2026-10/WP-7.3-entity-state-correctness.md` and
`WP-7.8-review-fixes.md` §1–2 (the two rounds that settled this control),
`docs/review/LIVE-MINISERVER-CHECKS.md` #31, and the Structure File v17
TextInput section (p.132).

## Goal

1. Parity: one writable `text` entity per `TextInput`, unique id
   `<uuidAction>` (the read-only sensor with the **same** unique id in the
   `sensor` domain is B.11's; the registry key differs by domain).
2. The value comes from the `text` state uuid (fallback `uuidAction` only
   when the control has no `text` state); `None` until reported.
3. `native_max` from `details.maxLength` when it is a positive int, capped
   at 255; incoming values are truncated to `native_max` (HA raises on a
   longer state, fork WP-7.8 §2).
4. Writes go through A.9's `text_input_command`, which encodes only the
   characters that break the command path (`%`, `/`, `?`, `#`; fork
   WP-7.8 §1), and through the B.5 command decorator.
5. `tests/parity/pending/text.txt` (1 record) is empty and deleted.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/text.py:22` `MAX_TEXT_LENGTH`; `:25-47`
  `text_input_command`; `:48-70` setup; `:71-164` `LoxoneText`
  (send at `:163`).
- Fork tests to mine: `tests/test_wp73_entity_state.py`,
  `tests/test_entity_state.py`.

### Code from earlier WPs

`aioloxone.controls.inputs.TextInput` and `text_input_command` (A.9);
B.5's registry, entity and command decorator.

## Deliverables

- `custom_components/loxone_miniserver/text.py`: `SCHEMAS`,
  `LoxoneTextEntity`; `PARALLEL_UPDATES = 1`.
- `strings/en/text.json` only if a translated name is needed (the main
  entity is named by the device, `name=None`).
- `tests/platforms/test_text.py` + snapshot; delete
  `tests/parity/pending/text.txt`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| State `text`; command is the text itself; details `maxLength` | D | Structure File v17 p.132 | A.9 | – |
| Encode only `% / ? #` | I | fork WP-7.8 §1 (no "uriEncoded" in the TextInput section) | `text_input_command` (A.9) | F#31 carried |
| A write is confirmed by the next `text` value | O | R4 §2.8 | entity base | – |

The owner's house has no TextInput (F#31 needs a volunteer).

## Tests (real `hass` + fake Miniserver)

- After setup the entity is `unknown`; feeding the `text` uuid sets it;
  feeding `uuidAction` does not.
- `hass.services.async_call("text", "set_value", {"entity_id": …, "value":
  "SET(Ap;Fav;4)"}, blocking=True)` sends it unchanged; `"a/b%c"` goes out
  encoded.
- A value longer than `maxLength` (fixture TextInput has 20) is stored
  truncated with no error logged.
- `snapshot_platform`.
- **Non-vacuity proof:** subscribe to `uuidAction`, encode with
  `quote(value, safe="")`, truncate at 255 instead of `maxLength`. Each must
  fail a named test.

## Documentation

`CHANGELOG.md` one line; F#31 reference kept in `LIVE-CHECKS.md`.

## Out of scope

The read-only TextInput sensor (B.11), `TextState` (B.11), the value picker
(B.27).

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools.
- Conventional commits (`feat(text): …`), ending with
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

README §4.8.
