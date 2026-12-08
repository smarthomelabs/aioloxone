# WP L.5g — library edge-case errors: four edge-case refusals now raise the typed word

Branch `wp/L.5g-edge-errors` from main `881ef5f`, worktree `L.5g/aioloxone`.
Brief: `opencode/L.5g-prompt.md`. This session **resumed** after item 1 was
already committed (`61d3967`); items 2–4 were done here, one test-first
commit each. `src/aioloxone/transport/`, the root `__init__.py` and
`docs/contract.md` were not touched. Each of the four errors below is now a
`LoxoneArgumentError` carrying the layer's existing reason word
`argument_out_of_range` — never a bare `ValueError`, `OverflowError`,
`AttributeError` or `TypeError`. Not library-wide: eight other public
callables (climate `_id_segment` callers, `alarm_arm_command`,
`alarm_command`, `jalousie_auto_command`, `secured_details_request`,
`totals_command`, `command_action`, the up/down pulse and hold builders)
still raise the interpreter's `ValueError` for an integer past the string
limit, unchanged from base. They are backlog, WP L.5h.

## Item 1 — `contract.to_jsonable` aware-datetime UTC overflow (already done before this session)

- **Failing before**: `tests/test_contract.py::test_aware_datetimes_are_published_in_utc`
  → `E OverflowError: date value out of range` from `node.astimezone(UTC)`
  at `contract.py:1369` of the base `src` export (`881ef5f`; the same
  expression is at `:1373` on this branch), failing case
  `datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=1)))`.
- Commit `61d3967` (contract: publish an aware datetime whose UTC shift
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
  duration through `format_wire_number` like the other counted builders that
  go through the shared gate, so the gate refusal and the wire spelling both
  go through the layer.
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

## Backlog

- **WP L.5h — the same integer at eight other public callables.** Climate's
  `_id_segment` callers (which `str()` any int), `alarm_arm_command`,
  `alarm_command`, `jalousie_auto_command`, `secured_details_request`,
  `totals_command`, `command_action`, and the up/down pulse and hold builders
  still raise the interpreter's `ValueError` for
  `10**sys.get_int_max_str_digits()`, unchanged from base. This package fixes
  four call sites, not the layer.
- **The gate's threshold is rebuilt on every call.**
  `_refuse_unspellable_integer` and `_spellable` compute `10**limit` each time
  they run; measured on the head tree, `whole_number_argument(900)` goes from
  0.37 µs to 65.9 µs. Memoise the threshold against
  `sys.get_int_max_str_digits()`, or compare `value.bit_length()` against a
  cheap bound first. Not user-visible.

## Questions

None. The one judgement call — item 4's reason word — is recorded under
item 4: the spec's refusal table has no invalid-type word, and
`argument_out_of_range` is the existing word for an argument this block
cannot address.

## Not done

Nothing from the brief was skipped. Item 1 was already committed before this
session resumed and was not redone, per the resume instruction. No
protected-path change was needed, so there are no proposed patches.

## Proposed follow-up outside this work package

`docs/contract.md:355` still says "aware datetimes become ISO 8601 UTC
strings". Item 1 qualifies that at the calendar range ends, and the brief for
this package forbids touching `docs/contract.md`, so the contract work
package needs to add: "except at the datetime range ends, where the UTC shift
would overflow and the value keeps its own offset".

## L.5g2 — fix round 1 (review `L.5g-final-review.md`, FIX FIRST)

### Blocker 1 — the clamp runs before the unspellable-integer refusal now

Commit `4ceb49b` (controls: clamp a duration before refusing an unspellable
integer). `whole_number_argument` refused an integer past
`sys.get_int_max_str_digits()` **before** the documented floor, so every
duration builder that clamps took away a command that built on base:
`-(10**limit)` is a negative span, and the duration rule says a negative span
is its own zero (README §Arguments out of range, the duration rule). The gate
now clamps first and refuses only the value that would reach the wire; the
below-minimum message goes through `_spellable`, so building a refusal can no
longer raise the interpreter's `ValueError` itself.

Measured on the trees (`<tmp>` probe; base = `git archive 881ef5f src`):

| Call | base `881ef5f` | head `2b2d5e6` | `4ceb49b` |
|---|---|---|---|
| `whole_number_argument(-(10**4300), minimum=0, clamp=True)` | `0` | refuses | `0` |
| `PresenceDetector.presence_command(-(10**4300))` (`_clamped_span`) | `0` | refuses | `0` |
| `start_override_command(20, -(10**4300))` (daytimer) | `startOverride/20/0` | refuses | `startOverride/20/0` |
| `ventilation_timer_command(-(10**4300), 50, 2, 0)` | `setTimer/0/50/2/0` | refuses | `setTimer/0/50/2/0` |
| `AcControl.command_start_pause(-(10**4300))` | `startpause/0` | refuses | `startpause/0` |
| `whole_number_argument(-(10**4300), minimum=0)` (no clamp) | bare `ValueError` | refuses | refuses |
| `whole_number_argument(10**4300, minimum=0, clamp=True)` | bare `ValueError` | refuses | refuses |

- **Failing first**: the new test
  `tests/controls/test_beyond_float_range.py::test_a_clamping_duration_builds_its_floor_for_an_unspellable_negative`
  (the gate answer plus the five clamping families: presence
  overrun/presence/deactivate, daytimer `startOverride`, ventilation
  `setTimer`, AC `startpause`/`setoverride`, room controller `starttimer`)
  failed on `2b2d5e6` with `E aioloxone.errors.LoxoneArgumentError: an integer
  argument longer than the interpreter's integer-string limit` raised at
  `src/aioloxone/controls/_shared.py:213`, reached through
  `climate.py:2582` (`command_start_pause`).
- **Item-3 sweep updated**:
  `test_an_integer_past_the_string_limit_refuses_at_every_public_caller_in_either_sign`
  now expects the four clamping callers (`AcControl.command_start_pause`,
  `AcControl.command_set_override`, `IRoomController.command_start_timer`,
  `ventilation_timer_command interval` — table `FLOOR_FORMS`) to **build
  their floor form** for `-(10**limit)`, and keeps refusing every other caller
  in both signs. `10**limit` still refuses at all 26 callers.
  `test_the_counted_gate_refuses_an_integer_past_the_string_limit_in_both_signs`
  uses only the non-clamping shapes and is unchanged.
- **Non-vacuous**: reintroducing the old ordering (refuse, then clamp) fails
  `test_a_clamping_duration_builds_its_floor_for_an_unspellable_negative` and
  `test_an_integer_past_the_string_limit_refuses_at_every_public_caller_in_either_sign`,
  both with the `argument_out_of_range` refusal above; restored and rerun
  green.

### Major 2 — the claims now match the four items

- Report title and intro: "every public refusal is an aioloxone exception" →
  "four edge-case refusals now raise the typed word", and "Every public error
  below is a `LoxoneArgumentError`" → "Each of the four errors below is now a
  `LoxoneArgumentError`", plus the sentence naming the eight callables that
  still leak and the `WP L.5h` backlog entry above.
- Item 2 "Changed": `format_wire_number` "like every other counted builder" →
  "like the other counted builders that go through the shared gate"
  (`_id_segment` does not).
- `CHANGELOG.md`, third L.5g bullet: "so every public caller now answers" →
  "so every builder that goes through the shared number gates now answers".
- `CHANGELOG.md`, second L.5g bullet: the negative side now says why it did
  not change for a clamping duration — "refuses an integer past the
  interpreter's integer-string limit (a negative duration that clamps to its
  floor still builds the floor)".

### Minors

- **3 — item 1's failing-before line** is under item 1, measured against the
  base `src` export: `OverflowError: date value out of range` from
  `node.astimezone(UTC)` at `contract.py:1369`. Commit `61d3967` has no body;
  left as it is, because adding one means rewriting a commit.
- **4 — `docs/contract.md:355`** not edited, the brief forbids it; the
  suggested hand-off line is under "Proposed follow-up outside this work
  package" above.
- **5 — `10**limit` per call**: commit `98b0478` reads the limit once per
  module (`STRING_LIMIT`, `UNSPELLABLE_INTEGER`) in
  `tests/controls/test_security.py` and
  `tests/controls/test_lighting_structure.py`; `tests/controls/test_beyond_float_range.py`
  got the same constants in commit `4ceb49b`, `UNSPELLABLE_IN_EITHER_SIGN`
  included. The source-side cost is backlog (above); it is not user-visible.
- **6 — "-an integer"**: commit `b59cf9c` names the sign in words, "a
  negative integer of more than 4300 digits", still spelling no digit of the
  value. Test:
  `tests/controls/test_beyond_float_range.py::test_a_refusal_names_an_unspellable_negative_in_words`,
  which fails on `4ceb49b` with
  `'mode is not an accepted value: -an integer of more than 4300 digits'`.
  Non-vacuous: restoring the prefixed sign fails it again.
- **7 — item 1's oracle**: unchanged, per the review — the round-trip
  assertions after the overflow branch are the independent oracle.

### Targeted runs in this round

`uv run --frozen --no-sync pytest -q -p no:cacheprovider --no-cov
tests/controls tests/test_contract.py` — 1135 passed after the blocker fix,
1136 after the wording test. `tests/controls/test_beyond_float_range.py`
alone: 2 failed, 12 passed on head before the fix; 15 passed after.

No protected path was touched in this round either, so there are no proposed
patches.

### Gates in this round (each `uv run --frozen`, from the worktree, head `25e2704`)

```
uv run --frozen pytest -q -p no:cacheprovider
4650 passed in 318.68s (0:05:18)
uv run --frozen pytest -q -p no:cacheprovider
4650 passed in 317.87s (0:05:17)
uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 65 modules are above 95.00 %.
uv run --frozen mypy
Success: no issues found in 194 source files
uv run --frozen ruff check
All checks passed!
uv run --frozen ruff format --check
195 files already formatted
uv run --frozen prek run --all-files
check for added large files.....................................................Passed
detect private key............................................................Passed
fix end of files..............................................................Passed
trim trailing whitespace......................................................Passed
ruff check....................................................................Passed
ruff format...................................................................Passed
Detect hardcoded secrets......................................................Passed
mypy --strict.................................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG)........Passed
guard parity (scripts/guard/* against PARITY.sha256)..........................Passed
agent files in sync with AGENTS.md............................................Passed
agent files meta test.........................................................Passed
provenance gate (report-only until WP-R R.3)..................................Passed
pytest (fast subset, no network)..............................................Passed
```

The suite goes from 4648 to 4650 tests: the clamping-floor test and the
refusal-wording test are the two additions; the item-3 sweep's expectation
for the four clamping callers changed from a refusal to their floor form for
`-(10**limit)`.
