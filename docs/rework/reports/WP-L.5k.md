# WP L.5k — the decode-side readers answer an unspellable integer, never a bare interpreter error

Branch `wp/L.5k-render-text` from main `f570346`, worktree `L.5k/aioloxone`.
Brief: `opencode/L.5k-prompt.md`. This closes the review of WP L.5i, "Left
for a follow-up": the last two decode-side leaks on that review's own list.
Two spell leaks stay open on this branch until L.5h and L.5i merge (scope
notes below), so "the last two" is a count of this brief's list, not a claim
that nothing else leaks. `src/aioloxone/transport/`, the root `__init__.py` and
`docs/contract.md` were not touched. An unreadable value is *no information*
[README §Value reading rule 3]: the shared text reader now answers the empty
text for an unspellable integer, exactly like its other unreadable values,
and the IRC daytimer's temperature reader answers `None`, the L.5i daytimer
pattern. No value that renders today changes its rendering.

## What leaked on main `f570346` (measured)

Seven decode-side readers leaked the interpreter's bare errors:

| Site | Value | Bare error on main |
|---|---|---|
| `_reading.render_text` | `10**sys.get_int_max_str_digits()` (and the negative) | `ValueError: Exceeds the limit (4300 digits) for integer string conversion` — `str(whole)` at `_reading.py:135` |
| `system._text_list([10**limit])` | same | the same `ValueError`, through `render_text` |
| `energy.meter_format({"totalFormat": 10**limit}, "total")` | same | the same `ValueError`, through `render_text` |
| `energy._load_definition({"id": 1, "name": 10**limit})` | same | the same `ValueError`, through `render_text` |
| `energy._managed_load_definition({"id": 1, "name": 10**limit})` | same | the same `ValueError`, through `render_text` |
| `energy.PowerUnit.outputs` with `[10**limit]` | same | the same `ValueError`, through `render_text` |
| `IRCDaytimer.temperature_id_at`, entry `value=10**400` | beyond the float range | `OverflowError: int too large to convert to float` — `float(value)` at `daytimer.py:485` |

## Test first

`tests/controls/test_unspellable_decoding.py` — one parametrised test over
all seven sites, plus nine "keeps" rows pinning the values that render today
to keep their rendering (int, text, `None`, mixed lists, an ordinary
temperature id). Seventeen rows in `ROWS`: eight leak rows and nine keeps
rows. The leak rows read the interpreter's limit once per module
(`STRING_LIMIT` / `UNSPELLABLE_INTEGER`, the L.5g pattern) and skip when the
interpreter sets no limit.

Red on main before the fix:

```
uv run --frozen pytest -q -p no:cacheprovider tests/controls/test_unspellable_decoding.py
8 failed, 9 passed in 7.53s
```

The 8 failures are the seven leak rows — `render_text`,
`render_text-negative`, `system._text_list`, `energy.meter_format`,
`energy._load_definition`, `energy.PowerUnit.outputs`,
`energy._managed_load_definition` — each with the bare `ValueError` above,
and `daytimer.temperature_id_at` with the `OverflowError`. The 9 passes are
the keeps rows.

## The fix

- `src/aioloxone/_reading.py` — `render_text` spells the integer through
  `str()` inside `try/except ValueError` and answers the empty text, the
  module's answer for an unreadable value. The six caller leaks are fixed by
  this one change; no caller was touched.
- `src/aioloxone/controls/daytimer.py` — `IRCDaytimer.temperature_id_at`
  reads `float(value).is_integer()` inside `try/except OverflowError` and
  answers `None`. This mirrors the unmerged `wp/L.5i-decode-errors`
  `cycle_id` pattern (same shape, comment included); that branch is not an
  ancestor of this one and was not merged or cherry-picked.

Commit `e13c989` (reading: an unspellable integer reads as no information,
not a bare error) carries the test and both fixes in one commit: the
pre-commit hook runs the fast pytest subset for every commit, so a red-only
commit cannot pass it, and `--no-verify` and `SKIP=` are forbidden. The red
state above was measured and recorded before the fix was written.

## Non-vacuity

- Reverting the `render_text` hunk fails exactly the seven leak rows
  (`7 failed, 10 passed`); the daytimer row keeps passing.
- Reverting the `temperature_id_at` hunk fails exactly the daytimer row
  (`1 failed, 16 passed`).
- Both hunks restored: `17 passed`.

## Gates (each `uv run --frozen`, from the worktree, after the fix)

```
uv run --frozen pytest -q -p no:cacheprovider tests/controls
1078 passed in 6.59s
uv run --frozen mypy
Success: no issues found in 203 source files
uv run --frozen ruff check .
All checks passed!
uv run --frozen ruff format --check .
204 files already formatted
uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 67 modules are above 95.00 %.
```

The commit hook's own gate run on `e13c989` (ruff, mypy strict, gitleaks,
protected files, guard parity, provenance, fast pytest subset) passed in
full, but "passed" is not the whole story for the provenance hook: it runs in
report mode and exits 0 whatever it flags. See "Provenance: the flag this
branch raises" below for the numbers it actually printed. The full suite:

```
uv run --frozen pytest -q -p no:cacheprovider
4803 passed in 325.98s (0:05:25)
```

## Provenance: the flag this branch raises (owner ruling: allow-listed)

`PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh`
is report-only and exits 0, so a green hook run says nothing about its flags.
For this branch it prints, for the new daytimer block:

```
FLAG src/aioloxone/controls/daytimer.py
      exact   0.26 % (1/390) lines 483-485
      shape   0.00 % (0/289) lines -
      reference: reference:custom_components/loxone/sensor.py

1 file(s) scanned, 1 over threshold (exact > 0.00 %, shape > 1.00 %).
flagged: src/aioloxone/controls/daytimer.py
...
  scan similarity: ran, flagged 1
  scan citations: ran, flagged 18
```

So: one exact twenty-token window of that file's 390 grams, share 0.26 %, in
the new `try: integral = float(value).is_integer()` / `except OverflowError:`
guard of `IRCDaytimer.temperature_id_at`; the shape pass finds nothing (0 of
289 grams); the window opens on lines 483-485 of the file and `--show-shapes`
names its fingerprint `2069370409499158683`. The 18 citation hits are
`tests/r3/**` and `tests/provenance/**`, which are exempt by design.

The window itself is
`value , bool ) or not isinstance ( value , ( int , float ) ) : return None try`
— it opens on the pre-existing `isinstance` guard and closes on the new `try`,
so the match is the idiom, not this package's wording: the same fifteen-token
run `try : integral = float ( value ) . is_integer ( ) except OverflowError :`
sits in `PoolDaytimer.cycle_id` on `wp/L.5i-decode-errors`, and that branch
flags for the same reason with different comment text.

Owner ruling 2026-12-09: the idiom is allow-listed, not reshaped. Reshaping to
move a similarity flag is what the `lib-builder` skill forbids ("Never reshape
code to get past the provenance gate ... If clear code matches the gate, keep
the clear code and ask"), and one entry covers both branches.

Proposed patch
`docs/provenance/proposed-patches/58-l5k-l5i-allowlist-isinteger-overflow.patch`
(one `[[allow]]` entry, `pass = "exact"`, tokens dumped from this repository's
own `tokenise(source, "exact")` stream over `daytimer.py` lines 485-487):

| | |
|---|---|
| sha256 | `3d2049700ead18cc258e26584f2755d4fc62e4245ff9c1209e67934a3cc3a005` |
| base | `allowlist-final.toml` after patches 55 and 56: 363 lines, blob `9510570`, sha256 `719b79935f62b00190730da30a5037bf1caeaad8468fd4bde4bbcd69acbe7817` |
| apply order | 55, then 56, then 58 — all three append at the same end-of-file anchor |
| proof | `git apply --check` on a fresh copy of that base: exit 0, re-checked from the committed patch file |
| effect | the same gate on `src tests` goes from `flagged 1` to `flagged 0`; no other file changes flagged status |

With that copy applied and passed as `PROVENANCE_ALLOWLIST`, the same run
prints:

```
194 file(s) scanned, 0 over threshold (exact > 0.00 %, shape > 1.00 %).
...
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
```

The patch is not applied here; it is the owner's to apply.

## Scope notes

This package closes the two leaks its brief names. It does not close every
integer the interpreter cannot spell; measured on this branch at `df24dfc`:

| Site | Input | Still raises here | Closed by |
|---|---|---|---|
| `PoolDaytimer.cycle_id` | `10**400` | `OverflowError: int too large to convert to float` | `wp/L.5i-decode-errors` |
| `_minute_of_day` | `float("inf")` | `OverflowError: cannot convert float infinity to integer` | `wp/L.5i-decode-errors` |
| `climate._id_segment` | `10**4300` | `ValueError: Exceeds the limit (4300 digits) ...` | `wp/L.5h-bare-errors`, item 1 |

- `PoolDaytimer.cycle_id` and `_minute_of_day` are the unmerged
  `wp/L.5i-decode-errors` work, which fixes both with the same idiom; this
  branch does not touch them, and that branch's `daytimer.py` patch applies
  clean on this one, so the two merge without conflict and this class of leak
  closes there.
- `climate._id_segment` is the encode side, outside this brief, and item 1 of
  the unmerged `wp/L.5h-bare-errors`.
- `docs/contract.md`, `src/aioloxone/transport/` and the root `__init__.py`
  are untouched, per the brief.

## Changelog

One line under `## Unreleased` → `### Fixed`, ending "(Backlog L.5k.)".

## L.5k2 — fix round 1

Review: the L.5k review run (`L.5k-review-ds`), verdict FIX FIRST on disclosure
only.
No behaviour changes this round beyond one docstring clause; the code, the test
and the four gates the review measured stay as they were.

### Major 1 — the provenance flag, disclosed

The review is right: the hook "passed" (report mode exits 0) while the gate
flagged this package's own new source line. "## Provenance: the flag this
branch raises" above now quotes the real summary
(`scan similarity: ran, flagged 1`, the file, the window, the reference, 1 of
390 grams, 0 shape hits) instead of the bare "passed in full".

Owner ruling 2026-12-09: allow-list the idiom, do not reshape either block. The
entry is proposed as patch 58, described above with its sha256, base, apply
order and proof. The `lib-builder` rule the review quotes ("keep the clear code
and ask") is what the patch follows: `daytimer.py` is unchanged this round.

### Minor 1 — the keep-row count

"ten keeps rows" is nine. Seventeen rows in `ROWS`: eight leak rows (including
`render_text-negative`) and nine keeps rows, which is what the red run's
`8 failed, 9 passed` and the restored `17 passed` already said. Measured:

```
sed -n '/^ROWS/,/^)/p' tests/controls/test_unspellable_decoding.py | grep -c '^    ('
17
uv run --frozen pytest -q -p no:cacheprovider tests/controls/test_unspellable_decoding.py --collect-only | grep -c keeps
9
```

### Minor 2 — the `render_text` docstring names the new case

The brief allows the docstring edit, so `src/aioloxone/_reading.py` grew one
clause (no code change):

```
    Numbers render through :func:`str`, except an integer past the interpreter's
    integer-string limit, which is unreadable and renders empty; everything that
    is not text or a number carries no text at all
    [README §Value reading rules 1-3].
```

### Minor 3 and 4 — the leaks that stay open

"## Scope notes" above now carries the measured table: `PoolDaytimer.cycle_id`
and `_minute_of_day` raise on this branch and close in `wp/L.5i-decode-errors`;
`climate._id_segment` raises on the encode side and is item 1 of
`wp/L.5h-bare-errors`. Measured here, not read:

```
PoolDaytimer.cycle_id(10**400): raised OverflowError: int too large to convert to float
_minute_of_day(float('inf')): raised OverflowError: cannot convert float infinity to integer
climate._id_segment(10**4300, argument='mode_id'): raised ValueError: Exceeds the limit (4300 digits) ...
IRCDaytimer.temperature_id_at(10**400): ok None
```

L.5i's `daytimer.py` fix applies clean on this branch, re-checked here, so the
two merge without conflict:

```
git diff main..wp/L.5i-decode-errors -- src/aioloxone/controls/daytimer.py > /tmp/l5i-daytimer.patch
git apply --check /tmp/l5i-daytimer.patch   # exit 0
```

### Gates after the docstring edit (each `uv run --frozen`, from the worktree)

```
uv run --frozen pytest -q -p no:cacheprovider tests/controls
1078 passed in 7.17s
uv run --frozen mypy
Success: no issues found in 203 source files
uv run --frozen ruff check .
All checks passed!
uv run --frozen ruff format --check .
204 files already formatted
```

Provenance, both sides of the proposed entry, `PROVENANCE_TARGETS="src tests"`:

```
owner's file as given:  194 file(s) scanned, 1 over threshold -> scan similarity: ran, flagged 1
                         (FLAG src/aioloxone/controls/daytimer.py, as quoted above)
same file + patch 58:   194 file(s) scanned, 0 over threshold -> scan similarity: ran, flagged 0
                         scan citations: ran, flagged 18  (tests/r3/** and tests/provenance/**, exempt)
```

### Non-vacuity for this round

Nothing in this round changes behaviour, so no new regression test is owed and
no existing expectation was touched. The docstring clause is text: the same
seventeen rows describe it, and `1078 passed` above is the unchanged suite. The
patch changes no scanned file either way; the before/after gate runs above are
its proof.

### Not done here

- Patch 58 is not applied: `allowlist-final.toml` and `scripts/provenance/` are
  the owner's. Nothing under `docs/provenance/owner-patches/` was touched.
- The full suite (`4803 passed`) and `prek run --all-files` were not re-run this
  round: the brief's gate list is the four commands above, and the only source
  change is a docstring. The provenance runs above were run in this session.
- `docs/provenance/proposed-patches/README.md` is the orchestrator's table and
  was not edited.
- No `CHANGELOG.md` line this round: nothing a caller sees changes (a docstring
  clause, a report, and a patch the owner applies). L.5k's own line stands.

At merge the test module was renamed to `tests/controls/test_unspellable_decoding.py`: WP L.5h added a different module under the old name.
