# REVIEW-A.12 — Controls: energy, audio zone, weather, system

Branch `wp/A.12-controls-energy-media-system`, tip `1ea6a3a` (seven commits
`271a0af`..`1ea6a3a`, cut from `main@da59e10`). Reviewed detached in
`.wt/review-A.12`, merged in `.wt/main`.

**Verdict: MERGED** as `8d64732` (merge commit, `--no-ff`), with the
test-plumbing resolution commit `3045442` on top. See "merge race" for the
A.11 interaction.

## 1. Findings

1. `[PROBLEM]` → fixed during the merge (pre-authorized test-plumbing
   rule): `tests/controls/__init__.py` + `conftest.py` (A.12) collide with
   main's established `tests/controls/fixtures.py` layout (A.9/A.10). With
   an `__init__.py` present, pytest imports the controls tests as a
   package and A.10's `from fixtures import …` breaks; without it, a second
   top-level `conftest` module breaks `uv run mypy` (A.12's own finding 2).
   Resolution: dropped A.12's two files, moved the `a12_structure` fixture
   into `fixtures.py` (registered with an explicit pytest `name=` so the
   import alias avoids ruff F811 against the identically named test
   parameter) and added one import line to each of A.12's four test
   modules. No production code and no test logic touched.
2. `[SUGGESTION]` `src/aioloxone/controls/energy.py:803` — `_unix_required`
   re-imports `UTC, datetime` inside the function although the module
   already imports both at line 17; the inner import is dead weight.
3. `[NIT]` `src/aioloxone/controls/system.py:569-573` — the cfg/api
   token-swap regex also rewrites `true|false|null` occurring inside
   quoted string values (e.g. a serial containing "true" would gain a
   capital). Harmless for the five documented fields; if a future capture
   shows string values with those words, anchor the substitution outside
   quotes.
4. `[NIT][PRE-EXISTING]` `docs/rework/reports/REVIEW-A.10.md` (f1938b2)
   was committed without a final newline; `end-of-file-fixer` normalized it
   in `3045442`.
5. Brief-correction: the `presence_allowed` SF citation lives in
   `docs/controls/media.md:49` (an AudioZoneV2 detail), not `energy.md` as
   the review brief said. Citation reads "[D since V15.3, I bit order —
   LC-A.12-4]" — see §3.4.

No secrets, no trailers, no edited recorded fixtures, no HA imports, no new
dependencies.

## 2. Re-runs (fresh, in `.wt/review-A.12` on the branch, then on merged main)

- Branch: `uv sync --locked --all-extras`; `uv run pytest -q` → **557
  passed**; `check_coverage.py` → all 34 modules > 95 %; `mypy` → clean
  (65 files); `ruff check` / `format --check` → clean. Matches the runner
  report exactly.
- Non-vacuity re-run (my choice, the `totalFormatNeg` chain): dropped
  `"totalFormatNeg"` from the `totalNeg` fallback tuple in `energy.py` →
  `TestRegisters::test_bidirectional_registers_order_roles_and_formats` and
  `TestRegisters::test_total_neg_falls_back_to_total_format` **failed**
  (2 failed, 43 passed); restored → 45 passed. Matches the runner's claim
  (and their stale-`.pyc` warning — `touch` after reverting).
- Trailers: `git log main..HEAD` on the branch — no
  `Co-Authored-By`/`Assisted-by`/`Signed-off-by` (7 commits).
- Secret scan over the diff: only RFC 5737 doc IP `192.0.2.10`,
  `TESTSERIAL`, `TEST-SERIAL-0012`, `Synthetic MS/Test Miniserver`; the
  fixture's "Zone Kitchen" matches the existing synthetic naming precedent
  (`fork-synthetic.json`). `snr`/`ip`/`name` are flagged redact-before-log
  in their docstrings. Fixture is synthetic-only (recorded fixtures
  untouched).
- Post-merge on `main` (with A.9+A.10+A.11 + A.12 combined):
  `uv run pytest -q` → **1388 passed**; `check_coverage.py` → all 35
  modules > 95 %; `uv run mypy` → clean (76 files); `ruff check` +
  `format --check` → clean; `uv run prek run --all-files` → all 15 hooks
  passed (gitleaks included).
- Registry probe after the parse.py conflict resolution:
  `aioloxone.controls.CONTROL_TYPES` carries 46 types including all twelve
  A.12 energy types and `AudioZoneV2`; parsing `A.12.json` yields a typed
  `Meter` (see §3.2).

## 3. Runner-flagged items, judged

1. **AudioZoneV2 not split off — complete.** All package deliverables are
   in `media.py`: builders return action words, the `AudioZoneV2` methods
   wrap them as `Command(uuid_action, action)`; no `on`/`off`/`mute`/
   `source` anywhere (negative parametrized test
   `TestFictionRemoved::test_fork_fiction_commands_are_not_ported`);
   `PlayState`/`ZoneAvailability` decode garbage to unknown/offline-most;
   `volume_step_command` keeps `volume_modes` as the named LC-A.12-4 flip
   point; `tts_command` states its percent-encoding rule as [I, LC-A.12-4]
   in one helper. Accepting the full module in this run is right — the
   package's fallback clause only applies "if it runs long".
2. **Lazy-registry duplication — one seam after merge.** Main's `a9aa4d6`
   lazy import inside `_control_type` is kept verbatim; A.12's module-level
   `CONTROL_TYPES | None` seam and `_registry()` are dropped (they existed
   only because A.12 branched before `a9aa4d6`; nothing in A.12's own tests
   used the seam — only the old-base `tests/structure/test_registry.py`
   did, and main's version wins). Probe above proves self-registration.
3. **Tagging of the risky semantics — all satisfied.** `-1337` is the
   named `NO_PRICE_IDENTIFIER` constant with a [D since 15.1] tag; every
   "bit n" read is `1 << n` behind exactly three named decode sites
   (`device_info_flags`, `fuse_outputs`, `load_manager_mask`), each tagged
   `[D, I … LC-A.12-2]`; `PAUSE = "pause"` carries the
   document-spells-`Pause`/case-insensitive [O] note; `accepts_absolute_volume`
   is one helper tagged [D attached to mode 2; bit reading I, LC-A.12-4].
4. **`presence_allowed` — fix is correct.** `media.py:252` now reads
   `(raw & 0b011) == 0b011`; the original `bool(raw & 0b011) == 0b011`
   could never be true. Matches the citation in `docs/controls/media.md`
   (both DisP-input bit AND App-Setting bit, [D since V15.3], bit order
   [I] → LC-A.12-4). Fixture test asserts `True` for both bits, `False`
   for one.
5. **Weather epoch honesty — kept.** `ForecastEntry` stores the A.3
   `WeatherEntry` as `raw` and only converts through
   `protocol.tables.weather_entry_time` (base `EPOCH_2009_UTC`,
   keyword-overridable, `tables.py:297`); `LC-A.12-5` is explicitly a
   consumer-side pointer to `LC-A.3-3`, no second epoch question invented.
6. **cfg/api + sys/info hygiene — sane.** 1 MiB cap enforced before the
   XML parser sees anything (`MAX_SYS_INFO_BYTES`), `LoxoneProtocolError`
   on oversize/non-XML, `# noqa: S314` justified inline (stdlib-only
   policy, size-capped, no entities in observed replies); the cfg/api chain
   (LL envelope → inner value → JSON → token-swapped `ast.literal_eval`)
   keeps everything non-executing (`literal_eval`, not `eval`).
7. **Fixture synthetic** — verified (names, uuids under the `a12…` prefix,
   test serials).
8. **Post-merge full verification** — green, listed in §2.

## 4. Conflict resolutions (recorded)

| File | Rule | Resolution |
|---|---|---|
| `src/aioloxone/structure/parse.py` | keep main's lazy seam | main's `a9aa4d6` hunk verbatim; A.12's `CONTROL_TYPES` module seam + `_registry()` dropped; probe in §2 proves registration |
| `tests/structure/test_registry.py` | main's version | unchanged from main (A.12 never edited it; its old-base monkeypatch variant died with the seam) |
| `tests/controls/` plumbing | layout that makes mypy pass with both suites | main's `fixtures.py` pattern wins; `a12_structure` fixture moved there (explicit `name=`), `__init__.py`/`conftest.py` dropped, one import added to each of the four A.12 test modules; follow-up commit `3045442` fixes the ruff F811 the first conversion hit |
| `LIVE-CHECKS.md` | append-only | conflict at the F#15 anchor: kept LC-A.10-1…9 then LC-A.12-1…9, both sides byte-intact |
| `CHANGELOG.md` | append-only | auto-merged; both `## Unreleased` bullets kept |
| `docs/controls/*` | append-only | no conflict (disjoint new files) |

All nine `LC-A.12-<n>` entries exist in the merged `LIVE-CHECKS.md`, each
naming its flip-point helper; every `LC-A.12-*` reference in `src/` and
tests resolves to one of them.

## 5. Merge race (A.11) — disclosure

A.11 merged into `main` **in the same `.wt/main` checkout** while my
plumbing fix was still uncommitted: their merge `6f9cd29` landed on top of
my `8d64732`, and my follow-up `git commit --amend` (intended for my own
merge) rewrote their commit into `aa93efe`, folding my six plumbing files
into theirs. Untangled afterwards: my fix became its own commit `3045442`
and A.11's merge was rebuilt as **`11cc06d`** with a byte-identical tree
(`git diff aa93efe main` empty) and their unchanged message and parents —
one new parent edge now runs through `3045442`. **`6f9cd29` no longer
exists**: any REVIEW-A.11.md text should cite `11cc06d` as the A.11 merge
commit.

## 6. Post-merge state

`main` = `11cc06d` (+ this report): A.3, A.8, A.9, A.10, A.11, A.12 all
merged. 1388 tests, 35/35 modules above the coverage gate, mypy/ruff/prek
green. Known worktree churn restored, never committed:
`scripts/__pycache__/sync-agent-files.cpython-314.pyc`.

## 7. Notes carried to dependents

The runner's §7 hand-off notes (B.11/B.12/B.21/B.23/B.29) check out
against the source. One addition: B.12 must import the shared fixture
pattern (`from fixtures import _a12_structure_fixture`) if it adds
controls tests, and any future `tests/**` conftest must go into a
`fixtures.py`-style module or the directory needs the package treatment —
the module name `conftest` belongs to `tests/structure/`.
