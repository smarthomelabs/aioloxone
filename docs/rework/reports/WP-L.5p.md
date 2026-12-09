# WP L.5p — refusals that still leak a raising `__repr__` or an `AttributeError`

Branch `wp/L.5p-unprintable-refusals`, base main `cb1fc4a`. Code `419af42`, report on top of it.
Work done fresh on main; no hunks of `wp/L.5o-spellable-refusals` were applied (its test idea and
review B1's measurement were reused as background only).

## Summary

1. Measured every named site on main first: all seven shapes leak (six raise the value's own
   `RuntimeError`, `command_learn` raises `AttributeError`, `credential` also raises a bare
   `ValueError` on an unspellable integer).
2. One parametrised test row per site (8 rows incl. the learn-name type refusal and the
   secured-details integer limit), all 8 shown red on main before the fix.
3. Each fixed through the existing `_spellable`; `command_learn` now refuses a non-text name for
   its type before `strip()`. Exception types, refusal words and all normal-input outputs are
   unchanged (17-call before/after probe byte-identical).
4. Gates green: `pytest tests/controls` 1110, full suite 4848, mypy clean, ruff check and format
   clean; the pre-commit hooks (incl. provenance gate) also passed on the commit.
5. CHANGELOG `Unreleased → Fixed`: one entry naming exactly the six refusals fixed here.

## What was measured on main (probe, `cb1fc4a`)

A value `U` whose `__repr__` raises (no `__str__`, so `str()` raises too) and a `str` subclass `S`
whose `__repr__` raises were handed to each refusal; `10**sys.get_int_max_str_digits()` both signs;
`object()`. Results (verbatim from the probe):

| site | main |
|---|---|
| `alarm_arm_command(U())` (`security._arm_mode`) | `RuntimeError` from `str(mode)` |
| `alarm_command(U())` (`security._alarm_action`) | `RuntimeError` from `str(action)` |
| `jalousie_auto_command(U())` | `RuntimeError` from `str(mode)` |
| `SecuredDetails().credential(U())` / `credential(S("fax"))` | `RuntimeError` from the message's `{channel!r}` |
| `credential(±10**limit)` | bare `ValueError` (integer-string limit) |
| `lc.command_learn(3, S("a/b"))` / `command_learn(3, S(""))` | `RuntimeError` from the message's `{name!r}` |
| `lc.command_learn(3, U())` / `(3, object())` / `(3, 10**limit)` | `AttributeError: … has no attribute 'strip'` |
| `lightscene_scene_command_by_name(S("a/b"))` / `S("")` | `RuntimeError` from the message's `{name!r}` |

Two probes refined the shape versus the review: `str(x).strip()` returns an exact `str` (the enum
validators' `{text!r}` messages cannot leak — only the `str()` conversion can), and
`lightscene_scene_command_by_name` refuses a plain non-text value by type first, so only a raising
`str` subclass leaks there. `credential` has no strip, so the subclass leaks there too.

## Per item

Test file for every row: `tests/controls/test_ventilation.py`,
`test_these_refusals_name_a_value_they_cannot_spell[<site>]` plus
`test_secured_details_names_an_integer_the_interpreter_cannot_spell`. New helpers:
`_UnprintableText` (a `str` subclass whose `repr` raises) and `_light_controller()`.

| row | fix | file |
|---|---|---|
| alarm arm mode | guard `str(mode)`; refuse with `unknown alarm arm mode {_spellable(mode)}` | `src/aioloxone/controls/security.py` (`_arm_mode`) |
| alarm action | same guard on `str(action)` | `security.py` (`_alarm_action`) |
| jalousie auto mode | same guard on `str(mode)` | `src/aioloxone/controls/shading.py` (`jalousie_auto_command`) |
| secured-details channel | `{channel!r}` → `{_spellable(channel)}` (also turns the bare `ValueError` of `±10**limit` into the typed refusal) | `src/aioloxone/controls/intercom.py` (`SecuredDetails.credential`) |
| learned mood name | `{name!r}` → `{_spellable(name)}` | `src/aioloxone/controls/lighting.py` (`command_learn`) |
| learned mood name that is not text | refuse `not isinstance(name, str)` with `a mood name must be text, not <type>` before `strip()`, the same rule `lightscene_scene_command_by_name` states | `lighting.py` (`command_learn`) |
| scene name by name | `{name!r}` → `{_spellable(name)}` | `lighting.py` (`lightscene_scene_command_by_name`) |

Design notes:

- The `_refuse_unspellable_integer` guards main already carries on the two security validators and
  the jalousie one are kept, so `±10**limit` keeps its existing main wording there (unchanged
  behaviour); only the new `str()` guard is added. The secured-details channel had no integer
  guard on main — the `_spellable` message supplies the digit-count naming instead.
- The non-text `command_learn` name check sits after `lcv2_mood_id(mood_id)`, so a bad mood id
  still wins the refusal exactly as on main (`command_learn("a/b", 5)` unchanged).
- Exception type (`LoxoneArgumentError`) and refusal word (`argument_out_of_range`) are unchanged
  at every site; `_spellable(value) == repr(value)` for plain strings, so every refusal message a
  normal value produces is byte-identical.

## Red first, then green

`uv run --frozen pytest -q -p no:cacheprovider tests/controls/test_ventilation.py -k "name_a_value_they_cannot_spell or secured_details_names_an_integer"` on main:

```
FAILED …[alarm arm mode] - RuntimeError: a refusal message must not repr() the refused value
FAILED …[alarm action] - RuntimeError: …
FAILED …[jalousie auto mode] - RuntimeError: …
FAILED …[secured-details channel] - RuntimeError: …
FAILED …[learned mood name] - RuntimeError: …
FAILED …[scene name by name] - RuntimeError: …
FAILED …[learned mood name that is not text] - AttributeError: 'object' object has no attribute 'strip'
FAILED …test_secured_details_names_an_integer_the_interpreter_cannot_spell - ValueError: Exceeds the limit (4300 digits) …
8 failed, 43 deselected
```

After the fix: `8 passed, 43 deselected`.

**Non-vacuous: reverting the src hunk (`git restore -- src`, tests kept) fails all 8 rows** —
the same 8 lines above, each with the site's own leaked exception — `git apply` of the saved
`src` diff restores green.

## Normal inputs unchanged

A 17-call probe (valid + invalid per site: `arm home`/enum/`" nope "`, `arm away`, unknown action,
`auto`/`""`/unknown mode, scene `Reading`/`a/b`/blank/`5`, channel `video`/`fax`, learn
`3,"Cozy"`/`3,"a/b"`/bad id) run before and after: **no diff on any `n/` line** (byte-identical
output, exception type, reason and message).

## Gates (all `uv run --frozen`, run in this session)

```
uv run --frozen pytest -q -p no:cacheprovider tests/controls   → 1110 passed in 8.63s
uv run --frozen pytest -q -p no:cacheprovider                  → 4848 passed in 318.48s (extra, whole suite)
uv run --frozen mypy                                           → Success: no issues found in 204 source files
uv run --frozen ruff check                                     → All checks passed!
uv run --frozen ruff format --check                            → 205 files already formatted
```

Not run: `scripts/check_coverage.py` and `prek run --all-files` (not in the brief's gate list;
the commit's pre-commit hooks did run mypy --strict, ruff, gitleaks, the report-only provenance
gate and the fast pytest subset — all passed).

## Not done / notes

- The four sites L.5o listed as already fixed on main (mood id, EFM view, audio command,
  learn mood **id**) were left untouched; no CHANGELOG claim covers them.
- No protected paths touched; no owner patch needed. No attribution trailers; nothing pushed.
