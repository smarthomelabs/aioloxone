# WP-L.5e — integers beyond the float range: typed refusal at every caller

Branch `wp/L.5e-int-overflow` from main `983b240`, worktree
`~/github/wt/L.5e/aioloxone`. Brief: `~/github/wt/opencode/L.5e-prompt.md`;
background: `~/github/wt/P.0/reports/L.5c-review.md` item 5 (the scene
`"1e309"` that kept its command broken) and the WP-L.5 report's closing
"Not fixed (backlog L.5e)" note.

## What main already fixes

The named defect — `format_wire_number` / `_refuse_non_finite`
(`src/aioloxone/controls/_shared.py`) raising a bare `OverflowError` for an
integer beyond the float range — **is already fixed on main** (P.11f):
`_refuse_non_finite` returns a huge `int` before `math.isfinite` ever sees
it, refuses an `int` longer than `sys.get_int_max_str_digits()` with
`argument_out_of_range` instead of the bare `ValueError` `str()` would
raise, and `aioloxone._reading.as_number` catches `(ValueError,
OverflowError)` on its `float()` conversion. Existing tests already pin the
`int 10**400` form there.

Per the brief, the failing test was written first. The int, float-string
(`"1e309"`) and `Decimal("1e309")` forms already raise the typed refusal at
every caller **except the one below**, so for the shared layer they are added
as **regression guards**, and this is the statement the brief asks for: main
already fixes the named `OverflowError`.

## What the sweep found, and the one fix

The regression module sweeps **26 public command callers** (hsv, kelvin,
scene activate/learn, dimmer position, brightness, volume, tts, jalousie,
gate, lamelle, radio select, slider, value selector, up/down analog, AC
start-pause / set-override / set-target, room-controller timer and
temperature, ventilation timer interval and speed, …) against the three
forms. Every caller answers with a command or `LoxoneArgumentError`
(`argument_out_of_range`) — **except the scene path**:

- `lightscene_scene_command("1e309")` — and with it
  `LightsceneRGB.command_scene` / `command_learn` — raised a bare
  `TypeError: '<' not supported between instances of 'str' and 'int'` from
  the pre-validation `scene_number < 0` sign check, and a fraction (`1.5`)
  was spelled onto the wire as a scene number no numbering produces. Same
  input class, same bare-interpreter-error leak the brief names; the review's
  own item-5 scene (`sceneList` key `"1e309"`) could not be commanded by its
  offered id without one of the two leaks firing.
- Fix: the argument now passes the layer's counted gate
  (`whole_number_argument(scene_number, minimum=0)`) before the formatter,
  exactly as the other counted builders do. Text, fractions, booleans and
  negatives refuse with `argument_out_of_range`; an exact integer keeps every
  digit to the wire; a whole float (`2.0`) still spells the whole number it
  names. The existing negative-number test
  (`test_a_negative_scene_number_never_reaches_the_wire`) passes unchanged.

Committed: `1c6a526 lighting: refuse a scene argument that is not a whole
number` (fix, the 11-test module `tests/controls/test_beyond_float_range.py`,
and the CHANGELOG `## Unreleased` §Fixed line).

**Non-vacuity:** reverting the gate to the old bare sign check fails exactly
the four scene-touching tests and nothing else — observed
`4 failed, 7 passed`:

```
FAILED tests/controls/test_beyond_float_range.py::test_no_caller_leaks_a_bare_error_for_a_number_beyond_the_float_range[float-string]
FAILED tests/controls/test_beyond_float_range.py::test_a_counted_builder_keeps_the_exact_integer_and_refuses_text_and_decimal[float-string]
FAILED tests/controls/test_beyond_float_range.py::test_a_scene_listed_as_1e309_is_offered_and_commanded_by_its_exact_id
FAILED tests/controls/test_beyond_float_range.py::test_a_scene_number_that_is_not_a_whole_number_refuses
E  TypeError: '<' not supported between instances of 'str' and 'int'   (src/aioloxone/controls/lighting.py:807)
```

The sweep (`test_no_caller_leaks…`, `test_a_continuous_scale_refuses…`,
`test_a_counted_builder_keeps…`) is the guard for the shared layer's
already-fixed path. Removing P.11f's `int` branch from `_refuse_non_finite`
(verified, then restored) fails exactly the four exactness-and-limit tests —
`test_a_counted_builder_keeps_the_exact_integer_and_refuses_text_and_decimal`
for both forms, `test_a_scene_listed_as_1e309_is_offered_and_commanded_by_its_exact_id`
and `test_a_scene_number_past_the_integer_string_limit_refuses`
(`4 failed, 7 passed`, the bare `ValueError: Exceeds the limit (4300 digits)`
escaping `_shared.py`) — so the guards pin that fix too. The sweep's own
bare-error assertion keeps holding under that reintroduction because
`_command_number`'s `as_number` still types the refusal, which is the second
half of the same P.11f fix; the guards hold both halves in place.

## Observations left for the backlog (not fixed — outside this brief's named surface)

- `SmokeAlarm.service_mode_command(10**sys.get_int_max_str_digits())` raises
  a bare `ValueError`: that builder f-strings the `int` itself instead of
  going through `format_wire_number`, and `whole_number_argument` does not
  apply the digit limit (`10**400` works and keeps its digits; only ints
  past the interpreter's integer-string limit leak). It is not a caller of
  `format_wire_number`/`_refuse_non_finite`, so the brief does not name it.
- Decode-side readers can still leak bare errors on hand-built values only:
  `PoolDaytimer.cycle_id` (value `10**400` → `OverflowError` via `float()`)
  and `_minute_of_day(float("inf"))` (`OverflowError` from `int(inf)`). A
  wire value is a binary64 float, so neither form can arrive from a
  Miniserver; both are constructor-level paths, not command callers.
- `lightscene_scene_command_by_name(10**400)` raises `AttributeError`
  ('int' object has no attribute 'strip') — the name builder takes text; a
  non-text argument is an API-boundary type error, not a number beyond the
  float range.

## Gates (last line of each)

```
uv run --frozen pytest -q -p no:cacheprovider          # run 1
4585 passed in 328.68s (0:05:28)

uv run --frozen pytest -q -p no:cacheprovider          # run 2
4585 passed in 322.63s (0:05:22)

uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 65 modules are above 95.00 %.

uv run --frozen mypy
Success: no issues found in 193 source files

uv run --frozen ruff check
All checks passed!

uv run --frozen ruff format --check
194 files already formatted

uv run --frozen prek run --all-files
pytest (fast subset, no network).........................................Passed

PROVENANCE_ALLOWLIST=<owner-local allowlist.toml, path not recorded> \
PROVENANCE_JSON_DIR=/tmp/l5eprov PROVENANCE_TARGETS="src tests" \
uv run --frozen --no-sync scripts/provenance/run_gate.sh
  scan similarity: ran (1 of 3 refs), flagged 0
  scan citations: ran, flagged 18
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
```

Provenance note, same state as the previous L.5 round's run: the similarity
scan — the flagged-0 requirement — reports `0 over threshold (exact > 0.00
%, shape > 1.00 %)` across 184 files; "1 of 3 refs" is the excluded
`HEAD:legacy` corpus and two references not readable in this worktree, not a
verdict. The 18 citation hits are all pre-existing R.3-harness files that
name the forbidden references by design (`tests/meta/test_guard_budget.py`,
`tests/r3/r3_support.py`, `tests/r3/test_guard_patch17.py`,
`tests/r3/test_guard_patch21_false_positives.py`); none is in an L.5e file.

## Commits of this round (oldest first)

```
1c6a526 lighting: refuse a scene argument that is not a whole number
<next>  docs: report WP L.5e            (this file; the round's head)
```

## L.5f — doc-only fix round

Review `L.5e-review-ds.md` (verdict MERGE) left one Minor and one NIT, both in
documentation; this round fixes those two and changes nothing in `src/`.

- Minor 1: the guard module's docstring claimed all three forms used to raise a
  bare `OverflowError` out of `format_wire_number`. Only the integer form did.
  The float-string and `Decimal` forms were already refused there, typed as
  `argument_out_of_range`, and through the scene builder the bare error was a
  `TypeError` from the sign check. The docstring now says that.
- NIT 2: the changelog's "an exact integer keeps every digit" is now bounded by
  the interpreter's integer-string limit, the bound
  `test_a_scene_number_past_the_integer_string_limit_refuses` pins.
- The gate command pasted above carried the owner's allowlist path; it is a
  placeholder now, so this report holds no owner-local path.

Gates of this round, each `uv run --frozen --no-sync`:

```
pytest -q -p no:cacheprovider tests/controls    1055 passed in 6.69s
ruff check .                                    All checks passed!
ruff format --check .                           194 files already formatted
mypy                                            Success: no issues found in 193 source files
```

Minor 3 of the review (the `scene_options()` docstring pointing at text ids that
`command_scene()` refuses) is pre-existing and out of this round's scope: it is
a semantics question, not a docstring slip.

```
65e24d8 docs: state what each L.5e form did and the integer-string limit
<next>  docs: note the L.5f fix round in the L.5e report
```
