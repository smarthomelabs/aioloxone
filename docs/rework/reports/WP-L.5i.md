# WP L.5i — decode-side readers that leak bare interpreter errors

Branch `wp/L.5i-decode-errors` from main `f570346`. Four named callables leaked a
bare interpreter error for hand-built values; each now answers with the module's
own unreadable value or its existing typed decode error. Test-first per site, one
commit per site, no behaviour changed for any value that decoded before.

## Sites

### 1. `PoolDaytimer.cycle_id` — `src/aioloxone/controls/daytimer.py`

- **Leak measured:** `PoolDaytimer.cycle_id(_entry(value=10**400))` raised
  `OverflowError: int too large to convert to float` from the `float(value).is_integer()`
  detour.
- **Change:** the float detour is wrapped; `OverflowError` means the value names no
  cycle, so the reader returns `None` — the module's unreadable value (the existing
  tests already pin `None` for `-1`, `1.5`, `"2"`, `True`).
- **Commit:** `d3a0a51`
- **Test:** `tests/controls/test_daytimer.py::test_pool_daytimer_entry_values_name_a_cycle`
  (rows added: `10**400`, `-10**400` → `None`; `10**308` still decodes with every digit).
- **Non-vacuous:** reverting the src hunk of `d3a0a51` fails
  `test_pool_daytimer_entry_values_name_a_cycle` (`OverflowError`), restored clean.
- **Kept:** `10**308` and `2**63` still decode; inf/nan floats still `None`.

### 2. `_minute_of_day` — `src/aioloxone/controls/daytimer.py`

- **Leak measured:** `_minute_of_day(float("inf"))` raised
  `OverflowError: cannot convert float infinity to integer` from `int(minute)`; the
  except caught only `(TypeError, ValueError)`. `-inf` leaks identically.
- **Change:** `OverflowError` joins the except tuple — an infinity sits outside the
  protocol's 0-1440 domain like any other unreadable minute, so it reads as `None`.
- **Commit:** `e9f7892`
- **Test:** `tests/controls/test_daytimer.py::test_minutes_domain_is_the_protocols_closed_one`
  (rows added: `float("inf")`, `float("-inf")` cover nothing).
- **Non-vacuous:** reverting the src hunk of `e9f7892` fails
  `test_minutes_domain_is_the_protocols_closed_one` (`OverflowError`), restored clean.
- **Kept:** nan still `None`; 720 still 720; the 0-1440 domain untouched.

### 3. `message_center_issue_id` — `src/aioloxone/controls/system.py`

- **Leak measured:** `message_center_issue_id("u", namespace=10**4300)` raised
  `ValueError: Exceeds the limit (4300 digits) for integer string conversion` from
  the id's f-string; `message_center_issue_id(10**4300, namespace="ns")` leaks
  identically through the entry uuid.
- **Change:** inside the namespaced branch, both parts go through
  `_refuse_unspellable_integer` (imported from `._shared`, the same guard
  `inputs.py` uses) before the f-string spells them: a hand-built integer past the
  interpreter's integer-string limit refuses with `LoxoneArgumentError`
  reason `argument_out_of_range` — the same word the function already raises for an
  empty uuid (README §Arguments out of range). No new exception invented.
- **Commit:** `92d06c9`
- **Test:** `tests/controls/test_system.py::test_issue_id_is_stable_and_namespaced`
  (rows added: both leak shapes refuse with `argument_out_of_range`; a spellable
  integer namespace `123` still decodes as `"123:entry-1"`).
- **Non-vacuous:** reverting the src hunk of `92d06c9` fails
  `test_issue_id_is_stable_and_namespaced` (`ValueError`), restored clean.
- **Kept:** `message_center_issue_id(10**4300)` with an empty namespace still
  returns the value unchanged — no f-string runs there, so nothing leaks and the
  behaviour stays.

### 4. `parse_cfg_api` — `src/aioloxone/controls/system.py`

- **Leak measured:** `parse_cfg_api(10**4300)` raised the same 4300-digit
  `ValueError`, this time from `str(whole)` inside `render_text`
  (`src/aioloxone/_reading.py`), reached through the reply-render one-liner.
- **Change:** the render call is wrapped at this one call site; `ValueError` means
  an integer the interpreter cannot spell, which this reader treats as no text,
  the reading `render_text` gives every other unreadable value (`render_text`
  itself still raises for it). The empty text then meets the existing
  `_object_from_text("")` refusal, so the reply answers `LoxoneProtocolError`
  reason `not_an_object` like every other non-object reply. No new raise site, no
  duplicated message.
- **Commit:** `dfb502d`
- **Test (new):** `tests/controls/test_system.py::test_unspellable_cfg_api_integer_is_an_unreadable_reply`
- **Non-vacuous:** reverting the src hunk of `dfb502d` fails
  `test_unspellable_cfg_api_integer_is_an_unreadable_reply` (`ValueError`), restored clean.
- **Kept:** `123`, `1.5`, `None`, `10**400` all still answer `not_an_object`
  exactly as before; the JSON-first-then-literal parse order untouched.

## CHANGELOG

One entry appended to `## Unreleased` → `### Fixed` (the decode/error section),
user impact first, cited `(WP-L.5i).` — commit `bef4edf`.

## Gates

All five run with `uv run --frozen` on the final tree (after the four site commits
and the CHANGELOG commit; the report commit follows them).

1. `uv run --frozen pytest -q -p no:cacheprovider`

   ```
   4787 passed in 322.33s (0:05:22)
   ```

2. `uv run --frozen python scripts/check_coverage.py`

   ```
   check_coverage: OK - all 67 modules are above 95.00 %.
   ```

3. `uv run --frozen mypy`

   ```
   Success: no issues found in 202 source files
   ```

4. `uv run --frozen ruff check`

   ```
   All checks passed!
   ```

5. `uv run --frozen ruff format --check`

   ```
   203 files already formatted
   ```

## What was not done

- The room-temperature reader in `src/aioloxone/controls/daytimer.py` (the
  `unpack` path near `_MIN_ROOM_TEMPERATURE_ID`) carries the same
  `float(value).is_integer()` shape as site 1 and would leak the same
  `OverflowError` for a hand-built `10**400` entry value. It is not a named site
  of this work package, so it is left untouched and reported here instead.
- `render_text` itself still raises `ValueError` for an integer past the
  interpreter's limit; its other callers in `controls/system.py` (`_text_list`)
  and `controls/energy.py` (`meter_format`, `_load_definition`,
  `PowerUnit.outputs`, `_managed_load_definition`) are not named sites and are
  left for a follow-up.
- `transport/`, the root `__init__.py` and `docs/contract.md` were not touched
  (brief rule).
- Signatures were not widened: the hand-built values are out-of-contract inputs;
  the fix is that the readers stop leaking, not that the contract grows.
- Every commit ran the repository's prek hook suite (ruff, mypy, gitleaks,
  provenance, protected-files, guard parity, commit-trailers); no hook was
  skipped or bypassed.
