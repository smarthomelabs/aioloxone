# WP L.5h — the public command builders the L.5g review named refuse an unspellable integer with the typed word

Branch `wp/L.5h-bare-errors` from the L.5g head `2b2d5e6`, worktree
`L.5h/aioloxone`. Brief: `opencode/L.5h-prompt.md`; sites reviewed in
`P.0/reports/L.5g-review-ds.md` section **Major 1** only. This WP is the
review's follow-through: L.5g established that every public refusal is an
aioloxone exception, but nine callables (nine names, seven bullets — see
below) still leaked the interpreter's bare `ValueError` — or, for one, an
unspellable `KeyError` — for an integer past `sys.get_int_max_str_digits()`.
Each item was done test-first, one small commit each, against one
parametrised module `tests/controls/test_unspellable_integers.py` that grows
one row per item and calls each public callable with
`10**sys.get_int_max_str_digits()`, expecting `LoxoneArgumentError` with the
builder's own refusal word. Every row was shown red on the unfixed tree
before its fix and green after; each fix was shown non-vacuous by reverting
the committed source and re-running. `src/aioloxone/transport/`, the root
`__init__.py` and `docs/contract.md` were not touched. The L.5g review
header says "eight public callables"; its bullets name nine — nine distinct
callables, one name each (`alarm_arm_command` + `alarm_command` and
`updown_pulse_command` + `updown_hold_command` are pairs sharing one helper
each, which is why the source list has seven bullets). "Eight" was the
header's miscount. All nine are covered, and fix round 1 (section
**L.5h2** at the end of this report) adds the light controller's two mood
builders, which the list never named.

## Item 1 — climate `_id_segment` spells an int id (`override_command`)

- **Failing before**:
  `tests/controls/test_unspellable_integers.py::test_an_unspellable_integer_refuses_typed_at_every_remaining_public_caller[override_command mode_id]`
  → `E ValueError: Exceeds the limit (4300 digits) for integer string
  conversion; use sys.set_int_max_str_digits() to increase the limit` at
  `src/aioloxone/controls/climate.py:295` (the `str(value)` in the int
  branch of `_id_segment`, the same shape L.5g item 2 fixed for
  `SmokeAlarm`).
- **Changed**: the int branch returns `str(whole_number_argument(value))`.
  The helper keeps an ordinary int unchanged (returned as it stands) and
  refuses an unspellable one with `argument_out_of_range` before anything
  spells it, so no value that works today changes behaviour.
- **Commit**: `1809487` (controls: refuse an unspellable integer in the
  climate override id). The sweep module starts here, one row.
- **Non-vacuous**: `git checkout HEAD^ -- src/aioloxone/controls/climate.py`
  → the row fails with the bare `ValueError` again (`1 failed in 0.20s`);
  restored from `HEAD`.

## Item 2 — security `_arm_mode` / `_alarm_action` (`alarm_arm_command`, `alarm_command`)

- **Failing before**: rows `[alarm_arm_command mode]` and
  `[alarm_command action]` → the same bare `ValueError` at
  `src/aioloxone/controls/security.py:233` and `:243`
  (`str(mode).strip()` / `str(action).strip()` before any check).
- **Changed**: both readers call
  `_refuse_unspellable_integer(mode)` / `_refuse_unspellable_integer(action)`
  before the `str()`; the module already raises `argument_out_of_range` for
  an unknown word, and the helper refuses with the same word before the
  value is spelled. Import added to the existing `aioloxone.controls._shared`
  import line.
- **Commit**: `174381e` (controls: refuse an unspellable alarm mode or
  action before it is spelled).
- **Non-vacuous**: reverting `security.py` → exactly the two new rows fail
  (`2 failed, 1 passed in 0.18s`); restored.

## Item 3 — shading `jalousie_auto_command` spells the mode

- **Failing before**: row `[jalousie_auto_command mode]` → the bare
  `ValueError` at `src/aioloxone/controls/shading.py:582`
  (`str(mode).strip()` before any check).
- **Changed**: same shape — `_refuse_unspellable_integer(mode)` before the
  `str()`, with `argument_out_of_range` (the word this builder already uses
  for an unknown mode). Import added to the existing `._shared` import line.
  The empty-mode `None` path is untouched: an unspellable int is not empty.
- **Commit**: `fce77f1` (controls: refuse an unspellable jalousie
  automation mode before it is spelled).
- **Non-vacuous**: reverting `shading.py` → the row fails again
  (`1 failed, 3 passed in 0.18s`); restored.

## Item 4 — intercom `secured_details_request` f-strings the uuid

- **Failing before**: row `[secured_details_request uuid]` → the bare
  `ValueError` at `src/aioloxone/controls/intercom.py:151`
  (`f"jdev/sps/io/{uuid}/…"` with no check before it).
- **Changed**: `_refuse_unspellable_integer(uuid)` before the f-string.
  The module had no `_shared` import yet; added in the file's existing
  absolute style (no cycle: `_shared` imports only `_reading` and `errors`;
  the module's own suite re-run green — 78 passed).
- **Commit**: `3b4d3c2` (controls: refuse an unspellable uuid in the
  secured-details request).
- **Non-vacuous**: reverting `intercom.py` → the row fails again
  (`1 failed, 4 passed in 0.17s`); restored.

## Item 5 — energy `_checked_view` and media `command_action` spell the value in the refusal message

- **Failing before**: rows `[totals_command view]` and
  `[command_action name]` → the bare `ValueError` at
  `src/aioloxone/controls/energy.py:946` (`{view!r}`) and
  `src/aioloxone/controls/media.py:329` (`{name!r}`). Both builders already
  refused with a typed word — the leak was the message itself, which spelled
  the refused value while building it.
- **Changed**: both messages spell the value through `_spellable`, which
  names an unspellable int by sign and digit count and reprs everything
  else unchanged — the message text for every value that works today is
  byte-identical, and the refusal words stay the builders' own
  (`argument_out_of_range` for the view, `no_such_command` for the audio
  command). `_shared` import added to energy (absolute style); media added
  it to its existing import line. Both module suites re-run green
  (100 passed).
- **Commit**: `5bdef6d` (controls: spell the refused value message-safe in
  the energy and audio builders).
- **Non-vacuous**: reverting both files → exactly the two rows fail
  (`2 failed, 5 passed in 0.18s`); restored.

## Item 6 — inputs `_updown_word` raises an unspellable `KeyError`

- **Failing before**: rows `[updown_pulse_command direction]` and
  `[updown_hold_command direction]` →
  `E KeyError: <exception str() failed>` raised from
  `src/aioloxone/controls/inputs.py:435` via `:446`/`:456`: the table key
  carries the caller-supplied direction, and for an int past the digit limit
  the `KeyError` cannot even be spelled, so `str(exc)` itself raises — the
  review's sharpest inputs shape.
- **Changed**: the lookup is wrapped; a miss is spelled message-safe
  (`_spellable(direction)`; `action` is always an internal literal) and
  refused with `LoxoneArgumentError(reason="argument_out_of_range")`
  `from None`, the enumeration word `Radio.command_select` already uses.
  Scope note: this also converts a non-integer miss (say a plain string
  direction, which raised a bare `KeyError` before) into the same typed
  refusal — that is the review's own invariant ("every public refusal is an
  aioloxone exception"), not a widening; unhashable directions still raise
  `TypeError` from the dict itself and were left alone. No existing test
  asserted the old `KeyError` shape; the module suite re-run green
  (147 passed with the sweep rows).
- **Commit**: `e8b674a` (controls: turn a rocker table miss into the typed
  refusal).
- **Non-vacuous**: reverting `inputs.py` → exactly the two rows fail
  (`2 failed, 7 passed in 0.18s`); restored.

## The sweep module

`tests/controls/test_unspellable_integers.py` — one parametrised test, nine
rows (one per public callable the review named, in review order), each row
building its call lazily and asserting the exception type and the refusal
word. `UNSPELLABLE = 10**sys.get_int_max_str_digits()`, computed at import;
the test skips when the interpreter sets no limit (`0`), matching
`tests/controls/test_beyond_float_range.py`. The full suite went 4648
(L.5g head) → 4657 (+9 rows).

## CHANGELOG

One bullet at the end of the first `### Fixed` block under `## Unreleased`,
after the L.5g entries, naming the nine callables and their words, ending
`(WP L.5h.)`. Committed together with this report. Fix round 1 scoped the
opening sentence to the callables the L.5g review named, added the light
controller's mood builders and the two callers the shared gates also fix, and
made the trailer `(WP L.5h, L.5h2.)` — see section **L.5h2** below.

## Gates

All run from the worktree with `uv run --frozen`; pytest with
`-p no:cacheprovider`. Real output:

```
uv run --frozen pytest -q -p no:cacheprovider
4657 passed in 316.74s (0:05:16)
uv run --frozen pytest -q -p no:cacheprovider
4657 passed in 314.22s (0:05:14)
uv run --frozen scripts/check_coverage.py
check_coverage: OK - all 65 modules are above 95.00 %.
uv run --frozen mypy
Success: no issues found in 195 source files
uv run --frozen ruff check
All checks passed!
uv run --frozen ruff format --check
196 files already formatted
PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
  scan similarity: ran (1 of 3 refs), flagged 0
  skipped ref reference-current=…PyLoxone@upstream/master:custom_components/loxone: not readable here, nothing from it was judged
  skipped ref reference=…PyLoxone@d266d8e:custom_components/loxone: not readable here, nothing from it was judged
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
uv run --frozen prek run --all-files
  (18 hooks, all Passed — check yaml/json/toml, symlinks, large files,
  private key, end-of-files, trailing whitespace, ruff check, ruff format,
  secrets, mypy --strict, protected files, guard parity, agent files ×2,
  provenance gate, pytest fast subset)
```

Provenance similarity detail, from `PROVENANCE_JSON_DIR` on a second run:
186 files scanned against the one readable ref `history@HEAD:legacy`
(`e8b674a`), exact k=20 / shape k=30, window 8 — **flagged 0**. The single
hit is a 0.2% shape share in `tests/test_import_weight.py`, under the 1%
shape flag threshold, so nothing is flagged. The two skipped refs are the
PyLoxone references not readable in this worktree. The 18 citation flags
are the same pre-existing R.3-harness hits the WP-L.5g gate recorded; no
file this WP touched contributes one.

Hook note: the repo's pre-commit hook hardcodes a `prek` path from a
since-deleted `P.5` worktree venv and falls back to `PATH`. Every commit
here was made with the worktree's own venv `prek` (0.5.9) on `PATH`, so all
hooks ran on every commit — nothing was skipped or bypassed.

## Questions

None. The two judgement calls are recorded inline: item 6's typed refusal
for a non-integer table miss (the review's invariant, not a widening), and
the review header's "eight" versus the nine callables its bullets name —
all nine are covered by the sweep.

## Not done

Nothing from the brief was skipped. No protected-path change was needed, so
there are no proposed patches.

---

## L.5h2 — fix round 1 (`P.0/reports/L.5h-review-ds.md`, FIX FIRST)

Base of this round: `92e3577`, the merge that carried `main` into the branch.
Commits: `39f71a2`, `40ded7d`, `c2188e6`, `c125f49`, then the docs commit that
carries this section and the scoped `CHANGELOG.md` bullet. Three review items
were code (major 1, minors 5 and 6), two were tests (minors 4 and 7) and two
were wording (major 2 and minor 3), and one more defect of the same shape
turned up inside the class the Major named.

The sweep module went from nine caller rows to fourteen — five added here — and
from one test to three, and the collected count of the suite went `4795` →
`4802` at this branch's tree (`92e3577` → this head).

### Major 1 — `LightControllerV2.command_change_mood` leaked the interpreter's `ValueError`

The review is right and the changelog sentence was false. Measured at
`92e3577`, with a control built from the repo's own fixture:

```
LightControllerV2.command_change_mood(10**4300)
  -> ValueError: Exceeds the limit (4300 digits) for integer string conversion
     at src/aioloxone/controls/lighting.py:334
```

- **Failing first**: three rows added to
  `tests/controls/test_unspellable_integers.py` and run before any source
  change — `[lcv2_change_mood_command mood_id]`,
  `[LightControllerV2.command_change_mood mood_id]`,
  `[LightControllerV2.command_learn mood_id]` → `3 failed, 9 passed in
  0.22s`, each with the bare `ValueError` above at `lighting.py:334` and,
  for the third, at `lighting.py:1110`.
- **Changed**: both refusals spell the value through `_spellable`, so the
  refusal is written from text that is always spellable; the word stays
  `argument_out_of_range`. `command_learn` is the same defect in the sibling
  method of the same class — the review's own sweep covered module-level
  functions and classmethods only, so it was not on the list.
- **Messages**: `an integer of more than 4300 digits is not a mood id`,
  `a negative integer of more than 4300 digits is not a mood id`. Every
  spellable value keeps its `repr` (`'1/2' is not a mood id`, `None is not a
  mood id`, `True is not a mood id` — unchanged).
- **Commit**: `39f71a2`.
- **Non-vacuous**: `git checkout 92e3577 -- src/aioloxone/controls/lighting.py`
  → `3 failed, 13 passed in 0.24s`, the three rows above with the bare
  `ValueError`; restored from `HEAD`.

### Major 2 — the claim, and the two sentences that repeated it

- `CHANGELOG.md` now opens "The **command builders the L.5g review named** no
  longer raise a bare Python `ValueError` …", then names them:
  `override_command`, `alarm_arm_command`, `alarm_command`,
  `jalousie_auto_command`, `secured_details_request`, `totals_command`,
  `command_action`, the rocker direction of `updown_pulse_command` /
  `updown_hold_command`, and — added by this round —
  `LightControllerV2.command_change_mood` and `command_learn`, with
  `ventilation_timer_command` and `node_value_command` named as reached by
  the same gates. Nothing in the bullet claims a scope the code does not
  hold.
- This report's H1 now reads "the public command builders the L.5g review
  named refuse an unspellable integer with the typed word".
- `ff8c92a`'s subject ("the last bare int errors are typed refusals") cannot
  be rewritten without rewriting the branch's history, so it stands; the
  scope sentence for the PR text is under **What the PR text should say**
  below, which is where the review put it.
- The remaining decode-side leaks are recorded as backlog below and are
  **not** claimed as fixed.

### Minor 3 — the count

`:7` now reads "nine callables (nine names, seven bullets — see below)":
nine distinct public callables, one name each, grouped into the seven bullets
of the L.5g list because `alarm_arm_command` + `alarm_command` and
`updown_pulse_command` + `updown_hold_command` share one helper each. "Eight"
was the L.5g review header's miscount, which the brief repeated and the first
draft inherited.

### Minor 4 — the two callers the shared hunks also fixed

`climate.ventilation_timer_command` and `energy.node_value_command` refuse
`10**limit` typed at this head through `_id_segment` and `_checked_view`, and
neither had a row. Both were added, so the table enumerates *callers* of the
gates rather than the helpers they live in:

```
ventilation_timer_command(10**4300, 50, 2, 0)
  -> LoxoneArgumentError: an integer argument longer than the interpreter's
     integer-string limit  reason=argument_out_of_range
node_value_command(10**4300, ["c1-node"])
  -> LoxoneArgumentError: unknown EnergyFlowMonitor view (an integer of more
     than 4300 digits), expected one of [...]  reason=argument_out_of_range
```

- **Commit**: `40ded7d`. These rows are green at this head by construction —
  the hunks that fix them are L.5h's own; what the rows add is the
  enumeration a later hunk cannot silently drop.

### Minor 5 — the 58 µs the integer-id path cost

`timeit`, 20 000 calls each, the worktree interpreter (3.14.8, limit 4300):

| Call | before this round | after |
|---|---|---|
| `override_command(900)` | **58.39 µs** | **0.95 µs** |
| `override_command("900")` | 0.34 µs | 0.42 µs |
| `alarm_arm_command("home")` | 0.58 µs | 0.67 µs |
| `jalousie_auto_command("auto")` | 0.45 µs | 0.55 µs |

- **Changed**: `_digit_limit_threshold(limit)` is `functools.cache`d, and both
  the gate and `_spellable` compare against it. The limit is mutable through
  `sys.set_int_max_str_digits`, so the cache is keyed by it rather than read
  once at import — a limit a test changes still takes effect. The threshold's
  type is stated on a local because `int.__pow__` answers `Any` (a negative
  exponent is a float), which strict mypy refuses in a typed return.
- **Commit**: `c125f49`.
- **Non-vacuous**: removing the `@functools.cache` line but keeping the
  function fails `test_the_digit_limit_threshold_is_built_once_per_limit` —
  `assert <int instance … at 0x…6000> is <int instance … at 0x…6800>`, i.e.
  two separately built 4301-digit integers; restored from `HEAD`.

### Minor 6 — three refusals that read badly

`_spellable` substitutes a noun phrase where a `repr` used to go, so a message
written around a `repr` broke once the phrase replaced one. Measured before:

```
AudioZoneV2 has no an integer of more than 4300 digits command
unknown rocker direction an integer of more than 4300 digits for action 'pulse'
unknown EnergyFlowMonitor view an integer of more than 4300 digits, expected one of [...]
```

- **Changed**: the audio word says `has no command named {value}`, and the
  view and the rocker direction put the value in parentheses. After:
  `AudioZoneV2 has no command named an integer of more than 4300 digits`,
  `unknown rocker direction (an integer of more than 4300 digits) for action
  'pulse'`, `unknown EnergyFlowMonitor view (an integer of more than 4300
  digits), expected one of [...]`. A spellable value keeps its `repr` in the
  same slot (`… has no command named 'nope'`, `… direction ('nope') …`),
  which the new test pins in both forms and in both signs.
- **Commit**: `c2188e6`.
- **Non-vacuous**: reverting the three message lines to `40ded7d` fails
  `test_a_substituted_value_reads_as_a_sentence` with the old text quoted
  above; restored from `HEAD`.

### Minor 7 — the sweep asserted the word only

`test_an_unspellable_integer_refuses_typed_at_every_remaining_public_caller`
now also asserts `len(str(excinfo.value)) < 400`, so a message that
interpolates the value with `{value}`, `{value!r}` or an f-string of the value
fails here instead of in a consumer's log. The longest message the table
produces is the energy view's, 169 characters; the shortest is the mood
refusal's, 81. Commit `40ded7d`.

### Found while fixing Major 1 — `LightControllerV2.command_learn`

`command_learn(10**4300, "Cozy")` raised the same bare `ValueError` from
`lighting.py:1110` (`cannot learn mood {mood_id!r} …`). It is not on the
review's list because that sweep covered module-level functions and
classmethods and this is an instance method; the fix is `_spellable` in the
same slot, and its row is in the same commit.

A survey of every refusal f-string in `src/aioloxone/controls/*.py` (25 of
them, listed by `grep 'msg = f"'`) found no other leak of an unspellable
integer: the rest either spell a value that has already passed a gate
(`Radio.command_select`, `LightsceneRGB._scene_segment`, `climate._refuse`),
spell a literal or a `str()`-normalised text (`security`, `shading`,
`inputs._updown_word`'s `action`), or interpolate a length, a type name or an
XML error (`system.parse_sys_info`, `lightscene_scene_command_by_name`).

### Backlog — public decode helpers that still leak, not fixed here

Review item 1 named three callables outside the L.5g list. One is fixed above;
these two are **decode-side** helpers in `aioloxone.controls.system` and are
**not** fixed by this round — recorded here so nothing claims them:

| Callable | Measured at this head |
|---|---|
| `message_center_issue_id("u", namespace=10**4300)` | bare `ValueError` at `system.py:393` — the f-string spells the namespace |
| `parse_cfg_api(10**4300)` | bare `ValueError` from `_reading.render_text`'s `str(whole)`, via `system.py:732` |

Neither is a command builder, so neither belongs to the L.5h sentence; both
are public (`system.__all__`) and should refuse with `argument_out_of_range`
the way the builders now do. Suggested follow-up: spell the namespace through
`_spellable` and give `render_text` the shared digit gate.

### Gates (this round, all `uv run --frozen`, pytest `-p no:cacheprovider`)

```
uv run --frozen pytest -q -p no:cacheprovider
4802 passed in 359.37s (0:05:59)
uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 67 modules are above 95.00 %.
uv run --frozen mypy
Success: no issues found in 203 source files
uv run --frozen ruff check
All checks passed!
uv run --frozen ruff format --check
204 files already formatted
```

All five gates ran in this session, in this order, on this round's code tree
(`c125f49`); the docs commit that follows touches `CHANGELOG.md` and this
report only. Each
of the four commits also ran the full pre-commit hook set (18 hooks: yaml /
json / toml checks, large files, private key, end-of-files, trailing
whitespace, ruff check, ruff format, secrets, mypy strict, protected files,
commit-message trailers, guard parity, agent files, provenance gate — flagged
0 similarity — and the fast pytest subset), all passed, nothing skipped and
nothing bypassed; `prek run --all-files` was not run as a separate command
because the per-commit run plus the repo-wide ruff/mypy gates above cover the
same hooks. The `check_coverage.py` run aborts if a module falls under 95 %;
`climate`, `energy`, `inputs`, `lighting`, `media`, `security`, `shading`,
`intercom` and `controls/_shared` are all at or above it, and the lines this
round adds are covered by the sweep rows, the grammar test and the memo test.

### What the PR text should say about scope

"The nine callables the L.5g review named, plus
`climate.ventilation_timer_command`, `energy.node_value_command`, and
`LightControllerV2.command_change_mood` / `command_learn` (both found in
review round 1 and fixed here). The decode helpers
`message_center_issue_id` and `parse_cfg_api` still raise the interpreter's
`ValueError` for such an integer; that is follow-up, not this change."

### Not done in this round

Nothing the review asked for was skipped. No protected path changed, so there
are no proposed patches. `ff8c92a`'s commit subject is left as it is, as
explained under Major 2. The two decode-side leaks are reported, not fixed.
