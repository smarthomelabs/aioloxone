# WP L.5h — the public command builders the L.5g review named refuse an unspellable integer with the typed word

Branch `wp/L.5h-bare-errors` from the L.5g head `2b2d5e6`, worktree
`L.5h/aioloxone`. Brief: `opencode/L.5h-prompt.md`; sites reviewed in
`P.0/reports/L.5g-review-ds.md` section **Major 1** only. This WP is the
review's follow-through: L.5g made four edge-case refusals typed; its review
listed nine more callables (nine names, seven bullets — see below) that still
leaked the interpreter's bare `ValueError` — or, for one, an unspellable
`KeyError` — for an integer past `sys.get_int_max_str_digits()`.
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
That survey read refusal *messages* only. It never read the strings the
builders write **to the wire**, and four of those spell an absolute time —
which is why the claim above was too wide; fix round 2 swept those too and
found the five leaks (section **L.5h3** below).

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

One more pre-existing defect the round-2 sweep measured, also not this WP's:
`Ventilation.command_preset("nope")` refuses with the right word
(`argument_out_of_range`) but the message spells a bound method —
`preset is not an accepted value: <built-in method index of str object at
0x…>` — because `climate.py:2731` calls `_refuse("preset", preset.index)` and
`preset` is not a profile there. Suggested follow-up: pass the value, not the
method (review L.5h final, Minor 3).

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

## L.5h3 — fix round 2 (`P.0/reports/L.5h-final-review.md`, FIX FIRST)

Rounds 1 and 2 asserted one sweep row per callable, and no row handed an
unspellable integer to an **absolute-time** slot. Five builders spell that
slot after reading it, so they passed the sweep and kept raising the
interpreter's own `ValueError`. The sentence above saying the survey "found no
other leak" is amended for the same reason: it surveyed refusal messages, not
the strings written to the wire. Both are dealt with here.

### Blocker 1 — the `until` slot of `override_command` and the three US timers

- **Failing before** (`d024f5e`), `5 failed, 16 passed in 0.26s`, every
  failure the bare `ValueError: Exceeds the limit (4300 digits) for integer
  string conversion; use sys.set_int_max_str_digits() …`, never
  `LoxoneArgumentError`:

  | Row | Site |
  |---|---|
  | `[override_command until]` | `climate.py:730` |
  | `[IRoomControllerV2.override_command until]` | `climate.py:730` |
  | `[ClimateControllerUS.command_mode_timer until]` | `climate.py:2397` |
  | `[ClimateControllerUS.command_start_ventilation_timer until]` | `climate.py:2405` |
  | `[ClimateControllerUS.command_start_emergency_timer until]` | `climate.py:2413` |

  The negative side was already typed: `_absolute_time` refuses anything
  below `-1` through `climate._refuse`, which spells message-safe. The
  positive side passed `as_count` and was spelled afterwards.
- **Changed**: `_absolute_time` ends with `_refuse_unspellable_integer(whole)`
  — the one line the review measured — with the import and a docstring
  sentence saying why. The single function that decides an absolute time now
  decides whether the interpreter can spell it, in either sign, so all four
  callers are covered once and no caller can forget the slot again. Nothing
  that works today changes: the reader still returns an `int` as it stands
  and the gate refuses only what `str()` cannot print.
- **Commit**: `7ea89b7` (controls: refuse an unspellable absolute time before
  it is spelled). The four rows, one helper per control type and the fix are
  one commit because this repository's own pre-commit hook runs the fast
  suite: a red test cannot be committed on its own, and `SKIP=` and
  `--no-verify` are not options (AGENTS.md, herdr-worker). The red run above
  is this session's, on the tree before the fix.
- **Green**: `21 passed in 0.15s` for
  `tests/controls/test_unspellable_integers.py` (16 cases before, 5 new), and
  `1159 passed in 4.93s` for `tests/controls tests/test_contract.py` against
  the review's `1154 passed` at `d024f5e` — the five new cases are the whole
  difference. No existing test was edited: the additions are four rows, two
  control-building helpers and one import.
- **Non-vacuous**: `Non-vacuous: reverting _refuse_unspellable_integer(whole)
  in climate._absolute_time fails
  test_an_unspellable_integer_refuses_typed_at_every_remaining_public_caller`
  for the five cases `[override_command until]`,
  `[IRoomControllerV2.override_command until]`,
  `[ClimateControllerUS.command_mode_timer until]`,
  `[ClimateControllerUS.command_start_ventilation_timer until]` and
  `[ClimateControllerUS.command_start_emergency_timer until]`, each with the
  bare `ValueError` at `climate.py:730`, `:730`, `:2397`, `:2405` and
  `:2413`.

### Text edits (review Minor 1, 2, 3 and 4)

| Review item | Where | What changed |
|---|---|---|
| Minor 1 | this report's intro | "L.5g established that every public refusal is an aioloxone exception, but nine callables … still leaked" → "L.5g made four edge-case refusals typed; its review listed nine more callables … that still leaked". Anchored in `WP-L.5g.md`'s own title ("four edge-case refusals") and its "Not library-wide" paragraph. |
| Minor 2 | `tests/controls/test_unspellable_integers.py:3` | "the invariant L.5g established — every public refusal is an aioloxone exception — was wider than what L.5g fixed" → "the L.5g review listed public callables that L.5g did not fix". |
| Minor 3 | backlog above | One paragraph added for `Ventilation.command_preset`, measured at this head: `command_preset("nope")` refuses with the right word but the message reads `preset is not an accepted value: <built-in method index of str object at 0x…>`, because `climate.py:2731` passes `preset.index` (the bound `str.index`) where `preset` is not a profile. Pre-existing, not fixed here. |
| Minor 4 | `CHANGELOG.md` + the round-1 survey paragraph | The L.5h bullet now names the `until` slot of `override_command` and the three `ClimateControllerUS` timers, so the claim it already made is true rather than withdrawn; and the survey sentence now says it read refusal messages only, with the wire spellings swept in this round. |

`grep` for the struck phrase leaves no third occurrence: the only other one,
report line 126, quotes the L.5h review's own invariant as the scope argument
for item 6, which is a claim about that review and not the L.5g one.

### Gates (this round, all `uv run --frozen`, pytest `-p no:cacheprovider`)

```
uv run --frozen pytest -q -p no:cacheprovider
4807 passed in 337.76s (0:05:37)
uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 67 modules are above 95.00 %.
uv run --frozen mypy
Success: no issues found in 203 source files
uv run --frozen ruff check
All checks passed!
uv run --frozen ruff format --check
204 files already formatted
```

All five gates ran in this session on this round's tree. `4807` is the
previous `4802` plus the five cases; the full suite ran once, before
`check_coverage.py` read its data. The commit `7ea89b7` also ran the full
pre-commit hook set through the shared git directory (the worktree's `.venv`
on `PATH` so the hook could find `prek`): yaml / json / toml checks, large
files, private key, end-of-files, trailing whitespace, ruff check, ruff
format, secrets, mypy strict, protected files, guard parity, provenance gate
(report-only) and the fast pytest subset, nothing skipped and nothing
bypassed. `prek run --all-files` was not run as a separate command; the
per-commit run plus the repo-wide ruff and mypy gates above are the same
hooks.

### What the PR text should say about scope

The earlier sentence stands, with one addition: "... and the `until` slot of
`override_command` (module and `IRoomControllerV2`) and the three
`ClimateControllerUS` timer builders refuse it too, through the shared
absolute-time reader (fix round 2)." The decode helpers
`message_center_issue_id` and `parse_cfg_api`, and the `command_preset`
message, remain follow-up.

### Not done in this round

Nothing the brief asked for was skipped. No protected path changed, so there
are no proposed patches. The decode-side leaks and the `command_preset`
message are reported and backlogged, not fixed: they are outside the L.5h
sentence and outside this round's brief. `ff8c92a`'s commit subject stays as
it is (L.5h2 Major 2). No commit in this round carries a trailer.

## L.5h4 — the sweep module's import header (merge blocker, test-only)

Commit `7f4859e`. This round touches one test file and nothing else: the
module the previous rounds grew, `tests/controls/test_unspellable_integers.py`,
must stop matching the reference corpus in its import header. No `src/` file
changed, no public name moved, no test changed meaning — the module still
collects the same 21 tests (19 parametrised rows plus the two standalone
tests) and all 1082 tests under `tests/controls` pass.

### What the scan judged, before the change

The shape pass flagged the block of per-module imports at the top of the
module. Measured on the merged-onto-main tree with the old header in place,
one target so the verdict is the file's own:

```
  targets: tests/controls/test_unspellable_integers.py
-- scan similarity --
provenance similarity scan  (window 8, exact k=20, shape k=30)
FLAG tests/controls/test_unspellable_integers.py
      exact   0.00 % (0/231) lines -
      shape   2.60 % (5/192) lines 27-32
1 file(s) scanned, 1 over threshold (exact > 0.00 %, shape > 1.00 %).
  scan similarity: ran, flagged 1
```

`2.60 %` and `lines 27-32` are the figures the brief named. The region is the
eight `from aioloxone.controls.<module> import <name>, <name>` lines: an
import header, not copied logic, but the header is what the shape pass sees.

### What changed

One import statement replaces the eight:

```python
from aioloxone.controls import climate, energy, inputs, intercom, lighting, media, security, shading
```

Every callable is now reached through its module — `climate.override_command`,
`energy.totals_command`, `security.alarm_arm_command`,
`lighting.LightControllerV2.loxone_type` and so on. Two things deliberately
did not move: the method call on a parsed control
(`_room_controller_v2().override_command(...)`) stays unqualified because it
is a method and not the module function, and the table's label strings and
the docstrings keep their wording, so the report's own rows still name the
same callers. `aioloxone/controls/__init__.py` already re-exports the eight
submodules (`from . import climate, daytimer, energy, ...`), so no `__init__`
needed a line either.

`ruff format` re-wrapped one assertion at the module's line 228: qualifying
`command_action` pushed it to 126 columns, past the 120 limit. That is the
only formatting in the diff.

Non-vacuity, measured, not argued: restoring `e6d69b2`'s import block on the
same tree brings the flag straight back — `shape 2.60 % (5/192) lines 27-32`,
`flagged 1`, the output above. With the module imports the same file scores

```
exact share 0.0   hits 0   grams 224
shape share 0.0   hits 0   grams 188
violated False
```

from `similarity.json` of the merged-tree run: zero shape grams hit, not
merely a share under the 1 % threshold.

### The merge, and why it is not committed

The brief asked for `git merge --no-ff main` first, with a CHANGELOG-only
conflict resolved by keeping both sides, main's entries first. Resolving it
is mechanical and I did it twice — main's two `WP-P.10e` bullets above this
branch's single `WP L.5h` bullet, then `git diff main -- CHANGELOG.md` shows
this branch's bullet as the only addition and `git diff e6d69b2` shows main's
bullets as the only addition. The merge commit itself is refused, at
`e6d69b2` and again at `7f4859e`, by the protected-files hook:

```
protected files (owner-only list, licence, policy, released CHANGELOG)....Failed
- hook id: protected-files
- exit code: 1
protected-files: AGENTS.md: owner-only (AGENTS.md); commit with ALLOW_PROTECTED_EDIT=1 if the owner intends it
protected-files: pyproject.toml: owner-only (pyproject.toml); commit with ALLOW_PROTECTED_EDIT=1 if the owner intends it
protected-files: .github/workflows/ci.yaml: owner-only (.github/workflows/); ...
protected-files: .github/workflows/release.yaml: owner-only (.github/workflows/); ...
protected-files: .agents/skills/release/SKILL.md: owner-only (.agents/skills/release/SKILL.md); ...
protected-files: docs/provenance/interface/aioloxone/controls/climate.pyi: owner-only (docs/provenance/interface/); ...
protected-files: docs/provenance/interface/aioloxone/controls/intercom.pyi: owner-only (docs/provenance/interface/); ...
protected-files: scripts/guard/PARITY.sha256: owner-only (scripts/guard/); ...
protected-files: scripts/guard/_policy.py: owner-only (scripts/guard/); ...
protected-files: scripts/provenance/allowlist.toml: owner-only (scripts/provenance/); ...
protected-files: scripts/provenance/similarity.py: owner-only (scripts/provenance/); ...
```

Those eleven paths are main's owner patch `137717d`, not this branch's: the
hook judges the index against the first parent, so a merge that carries them
reads as this branch editing them. `ALLOW_PROTECTED_EDIT` is the owner's
switch and agents are denied it, and `--no-verify` is out, so the merge is
left for the owner or the orchestrator. The earlier merge on this branch
(`92e3577`) passed only because main carried no protected path then. The
worktree is back on `7f4859e` with a clean status and the merge aborted; the
branch merges onto main exactly as before.

What the brief wanted the merge for — judging the tree as it will be after
the merge — I did without committing it: `git merge --no-ff --no-commit main`,
CHANGELOG resolved as above, gate and test gates run on that tree, then the
merge aborted. The numbers below are from that merged tree.

### Gates (all `uv run --frozen`, on the merged tree)

```
PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
-- scan similarity --
provenance similarity scan  (window 8, exact k=20, shape k=30)
  reference reference@d266d8e:custom_components/loxone at d266d8ef0fa2
  reference reference-current@upstream/master:custom_components/loxone at e2a8b202b597
  reference history@HEAD:legacy at 7f4859eb9d2b
  corpus: 95 file(s), 22843 fingerprint(s)
194 file(s) scanned, 3 over threshold (exact > 0.00 %, shape > 1.00 %).
flagged: src/aioloxone/__init__.py, src/aioloxone/testing/__init__.py, tests/transport/test_probe.py
-- scan citations --
citations: 18 hit(s) in 4 file(s) under src, tests
provenance gate: summary
  scan similarity: ran, flagged 3
  scan citations: ran, flagged 18
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
```

The similarity scan is **not** `flagged 0`, and the three flags are not this
round's. All three files are byte-identical to `main`
(`git diff main -- <the three paths>` is empty) and the allow-list and
`similarity.py` this run used are main's own, so main reports the same three
today; `tests/controls/test_unspellable_integers.py` is not among them, and
it is the only file this round changed. A `[[allow]]` entry masks one exact
token sequence, not a line range, and the two `__init__.py` entries
(`reexport-header-src-aioloxone`, `reexport-header-aioloxone-testing`) no
longer match the headers they name — the run reports `excused: 0` for both —
while `tests/transport/test_probe.py` has no entry at all. Those are main-side
gaps, in files this round did not touch. The previous round's `flagged 0` was
measured on **1 of 3 refs**; this run resolved all three, which is why the
corpus grew from the pinned commit alone to 95 files.

```
uv run --frozen pytest -q -p no:cacheprovider tests/controls
1082 passed in 7.28s
uv run --frozen mypy
Success: no issues found in 203 source files
uv run --frozen ruff check
All checks passed!
uv run --frozen ruff format --check
204 files already formatted
```

The same four gates also ran on the pre-merge tree with the change committed
(`1082 passed in 7.10s`, `203 source files`, `All checks passed!`,
`204 files already formatted`), and the commit `7f4859e` passed the whole
pre-commit hook set through the shared git directory (the worktree's `.venv`
on `PATH` so the hook could find `prek`), provenance gate report included.

### Not done in this round

- The full suite was not run: the brief named `pytest -q tests/controls`, and
  `tests/test_anonymise_p11c.py` is outside it. That test's known pre-existing
  failure (an anonymiser bug on main, WP L.5l) was therefore not hit and not
  re-measured here.
- No `CHANGELOG.md` entry: a test-only change of reference style has no user
  impact. `## Unreleased` is unchanged by this round.
- No protected path, no proposed patch, no trailer in `7f4859e`.
- The merge commit is the one thing left, and it needs a human:
  `git merge --no-ff main`, keep both CHANGELOG sides with main's entries
  first, then commit with `ALLOW_PROTECTED_EDIT=1` (owner) — or merge the
  branch from the main side.
