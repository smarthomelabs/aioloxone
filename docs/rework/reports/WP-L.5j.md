# WP L.5j — `Ventilation.command_preset`'s refusal names the argument, not a method

Branch `wp/L.5j-message-text` from main `f570346`, worktree `L.5j/aioloxone`.
Brief: `opencode/L.5j-prompt.md`. One text defect, one test-first fix, no
behaviour change.

## The defect

`Ventilation.command_preset` (`src/aioloxone/controls/climate.py:2715`)
refused an argument that is none of the block's profiles with
`_refuse("preset", preset.index)`. When the argument is no `VentilationPreset`
— the documented case a plain `str` — `preset.index` resolves to the
argument's own method, and `_spellable`'s `repr` prints that method out:

    preset is not an accepted value: <built-in method index of str object at 0x10576e010>

(review `L.5h-final-review.md` item 3, filed as backlog L.5j: "The refusal
spells a bound method instead of the value.")

## Test first

`tests/controls/test_ventilation.py::test_command_preset_refusal_spells_the_argument_not_a_method`
hands the builder a plain string `"Eco"` — through the file's existing
`_wrong` helper, the shape a refusal test uses for arguments that are not of
the builder's type — and asserts the refusal message contains neither
`"<bound method"` nor `"<built-in method"` and names the value the caller
passed. Red before the fix, on the built-in-method assertion:

    E AssertionError: the refusal must not spell a method
    E   '<built-in method' is contained here:
    E     preset is not an accepted value: <built-in method index of str object at 0x10c74ae20> reason=argument_out_of_range

## The fix

Text-only, one call site: `_refuse("preset", preset.index)` became
`_refuse("preset", preset)`. The refusal condition (`if preset.index not in
{known.index for known in self.presets}`), the argument name (`"preset"`) and
the reason word (`argument_out_of_range`) are untouched; only the value the
message spells changes. `VentilationPreset.__repr__` is the `hidden_repr`
form — project text stays hidden — so spelling the argument is message-safe
for every input that reaches the line:

    preset is not an accepted value: 'Eco'

for the string case, and the preset's hidden fields for a real profile whose
index the block does not carry. No behaviour change: the same inputs refuse
with the same word.

## Non-vacuity

Reintroducing the defect (`preset.index` at the call site) turns the new test
red again; restoring the fix turns it green. Checked twice — once before and
once after the test adopted the `_wrong` helper.

## Gates (each `uv run --frozen`)

- `pytest -q -p no:cacheprovider tests/controls` — 1062 passed
- `mypy` — Success: no issues found in 202 source files
- `ruff check` — All checks passed!
- `ruff format --check` — 203 files already formatted

## CHANGELOG

One `## Unreleased` `### Fixed` bullet, appended after the L.5g bullets in
the first Fixed section, ending `(Backlog L.5j.)`.
