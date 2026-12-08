# WP L.5k — the decode-side readers answer an unspellable integer, never a bare interpreter error

Branch `wp/L.5k-render-text` from main `f570346`, worktree `L.5k/aioloxone`.
Brief: `opencode/L.5k-prompt.md`. This closes the review of WP L.5i, "Left
for a follow-up": the last two decode-side leaks of integers the interpreter
cannot render. `src/aioloxone/transport/`, the root `__init__.py` and
`docs/contract.md` were not touched. An unreadable value is *no information*
[README §Value reading rule 3]: the shared text reader now answers the empty
text for an unspellable integer, exactly like its other unreadable values,
and the IRC daytimer's temperature reader answers `None`, the L.5i daytimer
pattern. No value that renders today changes its rendering.

## What leaked on main `f570346` (measured)

Seven decode-side readers leaked the interpreter's bare errors:

| Site | Value | Bare error on main |
|---|---|---|
| `_reading.render_text` | `10**sys.get_int_max_str_digits()` (and the negative) | `ValueError: Exceeds the limit (4300 digits) for integer string conversion` — `str(whole)` at `_reading.py:135` |
| `system._text_list([10**limit])` | same | the same `ValueError`, through `render_text` |
| `energy.meter_format({"totalFormat": 10**limit}, "total")` | same | the same `ValueError`, through `render_text` |
| `energy._load_definition({"id": 1, "name": 10**limit})` | same | the same `ValueError`, through `render_text` |
| `energy._managed_load_definition({"id": 1, "name": 10**limit})` | same | the same `ValueError`, through `render_text` |
| `energy.PowerUnit.outputs` with `[10**limit]` | same | the same `ValueError`, through `render_text` |
| `IRCDaytimer.temperature_id_at`, entry `value=10**400` | beyond the float range | `OverflowError: int too large to convert to float` — `float(value)` at `daytimer.py:485` |

## Test first

`tests/controls/test_unspellable_integers.py` — one parametrised test over
all seven sites, plus ten "keeps" rows pinning the values that render today
to keep their rendering (int, text, `None`, mixed lists, an ordinary
temperature id). The leak rows read the interpreter's limit once per module
(`STRING_LIMIT` / `UNSPELLABLE_INTEGER`, the L.5g pattern) and skip when the
interpreter sets no limit.

Red on main before the fix:

```
uv run --frozen pytest -q -p no:cacheprovider tests/controls/test_unspellable_integers.py
8 failed, 9 passed in 7.53s
```

The 8 failures are the seven leak rows — `render_text`,
`render_text-negative`, `system._text_list`, `energy.meter_format`,
`energy._load_definition`, `energy.PowerUnit.outputs`,
`energy._managed_load_definition` — each with the bare `ValueError` above,
and `daytimer.temperature_id_at` with the `OverflowError`. The 9 passes are
the keeps rows.

## The fix

- `src/aioloxone/_reading.py` — `render_text` spells the integer through
  `str()` inside `try/except ValueError` and answers the empty text, the
  module's answer for an unreadable value. The six caller leaks are fixed by
  this one change; no caller was touched.
- `src/aioloxone/controls/daytimer.py` — `IRCDaytimer.temperature_id_at`
  reads `float(value).is_integer()` inside `try/except OverflowError` and
  answers `None`. This mirrors the unmerged `wp/L.5i-decode-errors`
  `cycle_id` pattern (same shape, comment included); that branch is not an
  ancestor of this one and was not merged or cherry-picked.

Commit `e13c989` (reading: an unspellable integer reads as no information,
not a bare error) carries the test and both fixes in one commit: the
pre-commit hook runs the fast pytest subset for every commit, so a red-only
commit cannot pass it, and `--no-verify` and `SKIP=` are forbidden. The red
state above was measured and recorded before the fix was written.

## Non-vacuity

- Reverting the `render_text` hunk fails exactly the seven leak rows
  (`7 failed, 10 passed`); the daytimer row keeps passing.
- Reverting the `temperature_id_at` hunk fails exactly the daytimer row
  (`1 failed, 16 passed`).
- Both hunks restored: `17 passed`.

## Gates (each `uv run --frozen`, from the worktree, after the fix)

```
uv run --frozen pytest -q -p no:cacheprovider tests/controls
1078 passed in 6.59s
uv run --frozen mypy
Success: no issues found in 203 source files
uv run --frozen ruff check .
All checks passed!
uv run --frozen ruff format --check .
204 files already formatted
uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 67 modules are above 95.00 %.
```

The commit hook's own gate run on `e13c989` (ruff, mypy strict, gitleaks,
protected files, guard parity, provenance, fast pytest subset) passed in
full. The full suite:

```
uv run --frozen pytest -q -p no:cacheprovider
4803 passed in 325.98s (0:05:25)
```

## Scope notes

- `PoolDaytimer.cycle_id` and `_minute_of_day` are the unmerged
  `wp/L.5i-decode-errors` work; this branch does not touch them.
- `docs/contract.md`, `src/aioloxone/transport/` and the root `__init__.py`
  are untouched, per the brief.

## Changelog

One line under `## Unreleased` → `### Fixed`, ending "(Backlog L.5k.)".
