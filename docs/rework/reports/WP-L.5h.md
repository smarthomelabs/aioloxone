# WP L.5h — the remaining public callables refuse an unspellable integer with the typed word

Branch `wp/L.5h-bare-errors` from the L.5g head `2b2d5e6`, worktree
`L.5h/aioloxone`. Brief: `opencode/L.5h-prompt.md`; sites reviewed in
`P.0/reports/L.5g-review-ds.md` section **Major 1** only. This WP is the
review's follow-through: L.5g established that every public refusal is an
aioloxone exception, but eight callables (nine names, see below) still
leaked the interpreter's bare `ValueError` — or, for one, an unspellable
`KeyError` — for an integer past `sys.get_int_max_str_digits()`. Each item
was done test-first, one small commit each, against one parametrised module
`tests/controls/test_unspellable_integers.py` that grows one row per item
and calls each public callable with `10**sys.get_int_max_str_digits()`,
expecting `LoxoneArgumentError` with the builder's own refusal word. Every
row was shown red on the unfixed tree before its fix and green after; each
fix was shown non-vacuous by reverting the committed source and re-running.
`src/aioloxone/transport/`, the root `__init__.py` and `docs/contract.md`
were not touched. The review header says "eight public callables"; its
bullets name nine (`alarm_arm_command` + `alarm_command` and
`updown_pulse_command` + `updown_hold_command` are pairs sharing one helper
each). All nine are covered.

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
`(WP L.5h.)`. Committed together with this report.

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
