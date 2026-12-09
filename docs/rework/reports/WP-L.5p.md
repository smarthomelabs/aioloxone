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

## L.5p2 — provenance allow-list patch for the L.5p import header

Owner patch only; **no code changed** (head stays `48fd813`). The owner ruled
(2026-12-09): allow-list the import header of `src/aioloxone/controls/security.py`
like patches 55/56, do not reshape.

Reproduced on a `/tmp` clone merged onto main (fast-forward: main `cb1fc4a` is an
ancestor of `48fd813`, merged head `48fd813`), scanning `src tests` with the
owner's consolidated allow-list (`/tmp/l5k2-allowlist/allowlist-final.toml`,
blob `ccfdde4`, 370 lines = 55+56+58 applied):

```
FLAG src/aioloxone/controls/security.py
      exact   0.00 % (0/560) lines -
      shape   1.17 % (6/514) lines 24-33, 135-155
      reference: reference-current:custom_components/loxone/media_player.py, reference:custom_components/loxone/light.py
195 file(s) scanned, 1 over threshold (exact > 0.00 %, shape > 1.00 %).
  scan similarity: ran, flagged 1
```

`hit_shapes` (the repo's own reviewer tool, offline over the cached corpus) splits
the six: **four grams are the import header** (24-32/24-32/26-33/27-33, all against
`reference-current:.../media_player.py` — the new parenthesised
`from aioloxone.controls._shared import ( ... )` list plus the following import
lines) and **two grams are the `SmokeCause`/`NfcHistoryType` enum bodies**
(135-154/135-155, against `reference:.../light.py`).

Proposed patch `docs/provenance/proposed-patches/59-l5p-allowlist-security-import-header.patch`
(sha256 `1b9f4fecc08de066d4a99955c21101413725257b23120dd292507a5392029aa4`, base
commit `48fd813`): one `[[allow]]` entry, `id = "import-header-src-aioloxone-controls-security"`,
`pass = "shape"`, the 97-token sequence dumped from **this repository's own masked
token stream** (`tokenise(source, "shape")` over `security.py` lines 15-38 — the
contiguous import header through the `if TYPE_CHECKING` import; mask occurs once,
at tokens 0-96), never from a reference file; reason names it the import/re-export
header idiom. Format and header comment follow patches 56 and 58; base is the
post-58 file (blob `ccfdde4`, sha256 `672d7d272e8d15778c2c88123487f18f4dbafcf601ac0674dc84f0012322dfee`),
apply order 55 → 56 → 58 → 59, appended at the same end-of-file anchor.

Proved in this session (both on fresh scratch copies; the owner's file at
`/tmp/l5k2-allowlist` was only read, never edited):

```
$ git apply --check 59-l5p-allowlist-security-import-header.patch   # scratch copy of ccfdde4
(exit 0; applying yields blob df1e1f1, 377 lines, last line non-blank)

$ PROVENANCE_ALLOWLIST=<scratch copy with the patch> PROVENANCE_TARGETS="src tests" \
    uv run --frozen --no-sync scripts/provenance/run_gate.sh        # in the /tmp merge
ok   src/aioloxone/controls/security.py
      shape   0.41 % (2/488) lines 135-155
195 file(s) scanned, 0 over threshold (exact > 0.00 %, shape > 1.00 %).
  scan similarity: ran, flagged 0
```

Residue, stated exactly as measured: the header entry does **not** mask the
135-155 window — those two `class N ( N ) : N = S ...` enum-body grams stay as
hits at 0.41 % (2 of 488), below the 1 % threshold, so the file passes and the
gate reports `flagged 0`. No second entry was added; the ruling covered the
import header only, and the enum bodies are ordinary code the 55/56-style header
entry cannot excuse.

Gates: the provenance gate ran in full, twice (baseline and proof, above). Not
run: pytest/mypy/ruff/coverage/prek — this package changes no code and no test;
its only artifacts are the patch file and this report section.
