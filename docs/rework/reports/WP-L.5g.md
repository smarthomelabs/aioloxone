# WP L.5g — library edge-case errors: every public refusal is an aioloxone exception

Branch `wp/L.5g-edge-errors` from main `881ef5f`, worktree `L.5g/aioloxone`.
Brief: `opencode/L.5g-prompt.md`. This session **resumed** after item 1 was
already committed (`61d3967`); items 2–4 were done here, one test-first
commit each. `src/aioloxone/transport/`, the root `__init__.py` and
`docs/contract.md` were not touched. Every public error below is a
`LoxoneArgumentError` carrying the layer's existing reason word
`argument_out_of_range` — never a bare `ValueError`, `OverflowError`,
`AttributeError` or `TypeError`.

## Item 1 — `contract.to_jsonable` aware-datetime UTC overflow (already done before this session)

Commit `61d3967` (contract: publish an aware datetime whose UTC shift
overflows in its own offset). Not redone here; its tests live in
`tests/test_contract.py` and were re-run green with every targeted suite
below.

## Item 2 — `SmokeAlarm.service_mode_command` f-strings an unspellable integer

- **Failing before** (test written first, both red on the unfixed tree):
  - `tests/controls/test_security.py::test_service_mode_refuses_an_integer_past_the_string_limit`
    → `E ValueError: Exceeds the limit (4300 digits) for integer string
    conversion; use sys.set_int_max_str_digits() to increase the limit` at
    `src/aioloxone/controls/security.py:594` (the `f"servicemode/{value}"`).
  - `tests/controls/test_beyond_float_range.py::test_the_counted_gate_refuses_an_integer_past_the_string_limit_in_both_signs`
    → `E Failed: DID NOT RAISE LoxoneArgumentError` (`whole_number_argument`
    returned the unspellable integer as it stood).
- **Changed**: new `_refuse_unspellable_integer` in
  `src/aioloxone/controls/_shared.py` — one implementation of the
  integer-string-limit refusal, now used by `_refuse_non_finite` (its inline
  check moved there unchanged) and by `whole_number_argument`, which refuses
  an integer past `sys.get_int_max_str_digits()` in **either sign** with
  `argument_out_of_range`. `SmokeAlarm.service_mode_command` spells its
  duration through `format_wire_number` like every other counted builder, so
  the gate refusal and the wire spelling both go through the layer.
- **Commit**: `a29617b` (controls: refuse an unspellable duration at the
  counted gate). CHANGELOG line under Unreleased.
- **Non-vacuous**: reverting the `_refuse_unspellable_integer(whole)` call in
  `whole_number_argument` fails
  `test_the_counted_gate_refuses_an_integer_past_the_string_limit_in_both_signs`;
  reverting that call **and** the `format_wire_number` spelling fails
  `test_service_mode_refuses_an_integer_past_the_string_limit` with the bare
  `ValueError` again.

## Item 3 — a negative integer past the string limit refused cleanly everywhere

- **Failing before**:
  `tests/controls/test_beyond_float_range.py::test_an_integer_past_the_string_limit_refuses_at_every_public_caller_in_either_sign`
  (the 26-caller sweep of item L.5e re-run with `±10**limit`) →
  `E ValueError: Exceeds the limit (4300 digits) …` from
  `src/aioloxone/controls/_shared.py:191`: the continuous gate's **own
  refusal message** `repr()`ed the value, so building the
  `argument_out_of_range` message raised the bare `ValueError`. After the
  first fix the sweep exposed two more spelling sites, both fixed in the
  same commit: `Radio.command_select`'s miss message
  (`src/aioloxone/controls/inputs.py:1041`) and `climate._refuse`'s
  `… is not an accepted value: {value!r}`.
- **Changed**: `_command_number` refuses an unspellable integer up front, in
  either sign, before `as_number` and before any message can spell it. New
  `_spellable` in `_shared.py` returns a message-safe spelling (an unspellable
  integer is named by sign and digit count); `climate._refuse` uses it, and
  `Radio.command_select` refuses through the shared gate before its miss
  message. `format_wire_number` itself already refused both signs (its check
  is the moved `_refuse_unspellable_integer`); the sweep now pins that no
  public caller leaks for either sign.
- **Commit**: `ebaefb3` (controls: refuse an unspellable integer in the
  negative sign cleanly). CHANGELOG line under Unreleased.
- **Non-vacuous**: removing the `_refuse_unspellable_integer(value)` call in
  `_command_number` fails
  `test_an_integer_past_the_string_limit_refuses_at_every_public_caller_in_either_sign`.

## Item 4 — `lightscene_scene_command_by_name(10**400)` raised `AttributeError`

- **Failing before**:
  `tests/controls/test_lighting_classes.py::test_lightscene_by_name_refuses_a_non_text_name`
  → `E AttributeError: 'int' object has no attribute 'strip'` at
  `src/aioloxone/controls/lighting.py:826` — the builder read `.strip()` off
  whatever it was handed.
- **Changed**: the builder refuses a name that is not text before anything
  reads it, with `LoxoneArgumentError` and `argument_out_of_range` — the
  brief's "invalid argument type" has no reason word of its own in the
  spec's refusal table (`docs/spec/controls/README.md` §Refusal words), and
  `argument_out_of_range` is the existing word every enumeration miss on
  this layer already carries; the message names the type, so it can never
  spell an unspellable value either. The docstring records the refusal.
- **Commit**: `a509b87` (lighting: refuse a non-text scene name before the
  builder reads it). CHANGELOG line under Unreleased.
- **Non-vacuous**: removing the `isinstance(name, str)` guard fails
  `test_lightscene_by_name_refuses_a_non_text_name` with the bare
  `AttributeError` again.

## Targeted runs after each item

`uv run --frozen --no-sync pytest -q -p no:cacheprovider --no-cov
tests/controls tests/test_contract.py` — 1132 passed after item 2, 1133
after item 3, 1134 after item 4 (`tests/test_contract.py` is the only
`tests/test_contract*` module in the repository).

## Gates (all run from outside the repository via `uv --directory`)

```
uv --directory <worktree> run --frozen --no-sync pytest -q -p no:cacheprovider
4648 passed in 318.31s (0:05:18)
uv --directory <worktree> run --frozen --no-sync pytest -q -p no:cacheprovider
4648 passed in 316.94s (0:05:16)
uv --directory <worktree> run --frozen --no-sync python scripts/check_coverage.py
check_coverage: OK - all 65 modules are above 95.00 %.
uv --directory <worktree> run --frozen --no-sync mypy
Success: no issues found in 194 source files
uv --directory <worktree> run --frozen --no-sync ruff check .
All checks passed!
uv --directory <worktree> run --frozen --no-sync ruff format --check .
195 files already formatted
PROVENANCE_ALLOWLIST=<P.1>/prov/allowlist-final.toml PROVENANCE_JSON_DIR=<tmp>/l5gprov \
  PROVENANCE_TARGETS="src tests" uv --directory <worktree> run --frozen --no-sync scripts/provenance/run_gate.sh
  scan similarity: ran (1 of 3 refs), flagged 0
  skipped ref reference-current=…PyLoxone@upstream/master:custom_components/loxone: not readable here, nothing from it was judged
  skipped ref reference=…PyLoxone@d266d8e:custom_components/loxone: not readable here, nothing from it was judged
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
```

Provenance note, measured: the similarity scan — the brief's flagged-0
requirement — reports **flagged 0** (0 flagged files of the scanned corpus
against the one readable ref; "1 of 3 refs" is the excluded `HEAD:legacy`
corpus and two PyLoxone references not readable in this worktree, not a
verdict). The **18 citation hits are all pre-existing** and byte-identical
to the WP-L.5e baseline run: 13 in
`tests/r3/test_guard_patch21_false_positives.py`, 3 in `tests/r3/r3_support.py`,
1 in `tests/r3/test_guard_patch17.py`, 1 in `tests/meta/test_guard_budget.py`
— R.3-harness files that name the forbidden references by design. No file
this work package touched contributes a hit; the gate is report-only until
R.4.

## Questions

None. The one judgement call — item 4's reason word — is recorded under
item 4: the spec's refusal table has no invalid-type word, and
`argument_out_of_range` is the existing word for an argument this block
cannot address.

## Not done

Nothing from the brief was skipped. Item 1 was already committed before this
session resumed and was not redone, per the resume instruction. No
protected-path change was needed, so there are no proposed patches.
