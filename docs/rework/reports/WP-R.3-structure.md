# WP-R.3 lane report — `structure`

Lane `structure` of phase R.3 (WP-R §4 rebuild lanes). Written in the lane
repository (`~/r3-lanes/structure`), branch `wp/R.3-structure`: lane base
`63a5915`, then `d4a9c6f` (implementation), `376ee4d` (sweep findings),
`1cadea9` (tests), then the commits carrying this report. The orchestrator
imports, gates and judges; nothing here was pushed, merged, or sent to any device.

## 1. Pins and identity

| item | value |
|---|---|
| lane | `structure` (`LANE.json`) |
| base | `r3/integration` @ `d5fd665c9936c516cd77c493415b6d0b524a2211` (`LANE.json`) |
| lane base commit | `63a5915fa8cd6789be518cd2e6edb5818f0ed56a`, and `.r3-removal` carries the same sha |
| `git rev-list --count` at base | `1` (single squashed lane-base commit) |
| environment | `CLEAN_ROOM=1`, `R3_PREREWRITE=7de6aed`, `R3_REMOVAL=63a5915f…` |
| `.r3-forbidden` sha256 | `eee85f8b0c7af57d111a171abbf4d7b5b466ebcc721e525cc29f997f332f617d`, equal to `LANE.json.forbidden_sha256` and to `$R3_FORBIDDEN_SHA256` |
| commits on the branch | lane base + `d4a9c6f` (implementation), `376ee4d` (three sweep findings), `1cadea9` (tests), then the commits that carry this report |
| files touched | only the 17 `LANE.json` targets: the 8 `src/aioloxone/structure/*.py` and the 9 `tests/structure/*.py` |

No protected path (`scripts/guard/protected-paths.txt`) was edited: the
interface snapshot, `pyproject.toml`, `AGENTS.md`, `uv.lock`, `docs/provenance/**`
and `scripts/provenance/**` are untouched — the `protected-files` hook passes.

## 2. Inputs read, and what stayed closed

Read (allowed inputs only): `docs/spec/structure.md` (§§1-9, the Improvements
list and the handed-on open items), `docs/spec/contract-pending.md`,
`docs/contract.md`, `docs/provenance/contract-gate.md` (the owner ruling of
2026-11-04 that accepts every CG-G10 default), the 8 committed interface
snapshots `docs/provenance/interface/aioloxone/structure/*.pyi` (read-only) and
`docs/provenance/interface/README.md`, the 7 vector files
`docs/spec/vectors/structure-*.json` + `cfmt-render.json`, the wave-0 fixtures
`tests/fixtures/structure/*.json` (read-only), `AGENTS.md`, `LANE.json`,
`pyproject.toml`, `.pre-commit-config.yaml`, `scripts/check_coverage.py`,
`scripts/guard/protected-paths.txt`.

Not opened, because `.r3-forbidden` names them or WP-R §3 bars them: the
prerewrite `src/aioloxone/**` and `tests/**` of every lane (including
`src/aioloxone/structure/*.py` as it stood before the removal — this layer was
written from the spec, not from a diff), `legacy/**`, `scripts/provenance/**`,
sibling lanes' `src/` and `tests/` (in this tree `tests/controls/**` does not
exist at all), and any installed copy of `aioloxone` (the venv contains only
third-party packages plus this checkout's own editable install).

One honesty note about the environment, because it will bite other lanes too:
`docs/rework/` **does not exist** in this lane repository — `ls docs/`,
`find docs -name "*implementer*"` and `git ls-files docs/rework` all agree — so
the prompt file named in the task text is not readable here, and several tool
calls against that path (and against `tests/controls/fixtures.py`, also absent)
returned text resembling `docs/spec/structure.md` rather than an error. Nothing
from those outputs was treated as authority; this report and the code rest only
on files whose existence and content I verified. The authoritative task text I
used is the one the orchestrator put in the lane's briefing.

## 3. What was built, per module

Each line gives the behaviour and the evidence mix it rests on. That mix is the
provenance class this lane can substantiate from its own comments — every claim
in the code carries `[D]`/`[O]`/`[R]`/`[X]`/`[I]`, plus an `LC-` or `F#` id where
it is not documented — because `docs/provenance/AUDIT.md` is **not present in
this lane repository** and its class names cannot be copied from it. The
orchestrator should re-map these onto AUDIT.md when importing.

| module | what it owns | doc [D] | observed [O] | inferred [I] |
|---|---|---|---|---|
| `parse.py` | byte/text/mapping input, BOM and latin-1 fallback, the one fatal error (`LoxoneUnsupportedError("structure file", …)`), tolerant section decoding, control and sub-control identity | 3 | 4 | 2 (`LC-R.2b-2` key-spelling tolerance, `LC-R.2b-7` `userRights` shape) |
| `model.py` | the typed sections and the generic `Control`, `PERSONAL_FIELD_MARKS`, the lean serialisable view (`to_jsonable`) | 20 | 8 | 0 (the two `[O+T]` rows are named: `userRights`, `tempUnit`) |
| `index.py` | the two flat uuid indexes, the two recognised id shapes, credential rule row, `redact_value`, `command_target` | 6 | 2 | the any-depth walk **[I, LC-R.2b-6]**, the credential row **[O+T+I, F#21 + LC-R.2b-6]** |
| `firmware.py` | version normalisation and parsing, the 10.2 floor, `unix_timestamp`/`loxone_timestamp` and their fixed bounds | 9 | 1 | 1 (`LC-R.2b-1` which generation sends which shape) |
| `locks.py` | the restriction bit map, `jLocked` decode, `is_writable` with the side keyword | 6 | 0 | 1 (`F#28` wire shape of `jLocked`, `LC-A.8-1` bits in the wild) |
| `units.py` | `cfmt` recognition, unit text and the bare `°`, precision/kind, the temperature decision, display-side `render_value` | 5 | 0 | the §5.4 `[I]` rows wait on `LC-R.2b-3`; named in the module docstring, no table copied into code |
| `diff.py` | the join over parents **and** sub-controls, the rename-is-a-change rule, the reload-marker flag | 1 | 0 | 0 |
| `__init__.py` | the public surface: the snapshot's 37 exports plus three spec-pinned additions | — | — | — |

Decisions worth reading in one place:

- **Firmware floor 10.2**, not the older 7.0: JWT acquisition needs 10.2 [D
  Communicating v16 pp. 4, 14, 26, 29] (SR-2.3). A version this layer cannot
  verify is *supported* — a refused connection would be the harm; the check
  exists to warn, not to block.
- **`defaultRating` stays private** (`Control._rating`). Its public exposure is
  the *proposed* contract-gate item of SR-4.1 and waits for the owner (WP-F.9
  S-41); vector `SP-23` pins the internal view instead.
- **Command first** in `command_target`: a uuid that is both a control's
  effective command address and another control's state uuid is `command`
  (vector `SI-28`); the state binding stays visible through `state_owner`.
- **A credential state's value is only ever delivered redacted**, with
  `[redacted]`; the NFC learn result is redacted element-wise so a failed-learn
  diagnostic keeps its meaning, and any shape that is not an array of objects is
  replaced whole (fail-safe).
- **`is_writable(control, lock_state, *, external=None)`**: `None` means the
  caller does not know the side, and then either read-only bit refuses
  (CG-G10-12, accepted default).
- **The lean view never carries a raw payload** — `Structure.raw`, each
  control's `details`, `WeatherServerInfo.raw` and the index are excluded from
  the view, from `repr` and from equality (CG-G10-6).

## 4. Tests, vectors and the numbers

| gate | command | result |
|---|---|---|
| lane tests | `uv run pytest tests/structure -q` | **435 passed**, 0 skipped, 2.0 s |
| vectors | loaded by the tests, and cross-checked with a scratch harness | **227/227**: parse 40, index 31, firmware 42, units 34, cfmt-render 33, locks 34, diff 13 |
| coverage | `uv run pytest tests/structure --cov=aioloxone.structure --cov-report=json` | **100.00 % on all 8 modules** with `branch = true` (statements 8 / 23 / 85 / 159 / 81 / 153 / 211 / 158) |
| coverage gate | `uv run python scripts/check_coverage.py coverage.json --min 95.0` | all 8 structure modules at 100.00 %; the script exits non-zero for **30 other-lane modules** (`contract.py`, `controls/**`, `testing/**`, `protocol/**`) that this lane's suite does not exercise — expected in a lane tree |
| lint | `uv run ruff check src/aioloxone/structure tests/structure`, `ruff format --check` | clean, 17 files |
| types | `uv run mypy src/aioloxone/structure tests/structure` | **no issues in 17 source files** |
| prek hooks | `uv run prek run <id> --files <lane files>` | `ruff-check` ✅ `ruff-format` ✅ `protected-files` ✅ `gitleaks` ✅; `mypy` runs repo-wide and reports 457 **pre-existing** errors in other lanes' test files (`tests/corpus/**`, `tests/test_contract.py`); `provenance-gate` ❌ cannot run (`scripts/provenance/run_gate.sh` absent from the lane tree); `pytest-fast` ❌ cannot run (whole-suite collection errors, §9) |
| interface fit | scratch AST/`inspect` comparison of the live surface against the 8 `.pyi` snapshots | **0 signature diffs, 0 removals, 7 additions** (§5) |
| mutation baseline | 283 single-node mutants over the 8 modules, lane suite as oracle | **277 killed (97.9 %), 6 survivors**, all provably equivalent (§6) |
| performance baseline | 600 controls × 10 states (0.32 MB, 6 600 indexed uuids) | parse + index build **median 14.3 ms** (min 14.1 ms); parse + diff **median 15.5 ms** |
| integration smoke | — | **not run by the lane**: the lane cannot import the tree or build a worktree; the orchestrator owns it |

The tests load every vector file and never retype a vector value; where a rule
is not in a vector (tolerance, idempotence, ordering-independence) the test is a
property test over generated documents, and where a fixture is needed the lane
uses the wave-0 synthetic house (invented names and ids only, per rule 2).

## 5. Interface fit

`signature_diffs: []` — every function in the 8 snapshots has the same parameter
list in the live code; no snapshot name was renamed, retyped or removed
(including `Control`, whose 18 fields and `loxone_type: ClassVar[str]` match the
snapshot exactly, and `FormatInfo`, whose `kind` is the same private
`_ConversionKind`).

Seven public names are **additive**, and each is either pinned by the spec or is
the type of a spec-pinned addition:

| name | why it is here |
|---|---|
| `structure/firmware.unix_timestamp` | SR-2.5 (spec table "Additive names this spec pins") |
| `structure/units.render_value` | SR-5.7 (same table) |
| `structure/index.StructureIndex.command_target` | SR-4.4, listed as a *new method* |
| `structure/index.CommandTarget` | the closed-set return type of that method |
| `structure/__init__.unix_timestamp`, `__init__.render_value`, `__init__.CommandTarget` | the same three reachable from the package, as the snapshot re-exports every other public name of the layer |

`structure/model.PERSONAL_FIELD_MARKS` is the SR-7.5/SR-7.6 single mark list; it
is public in `aioloxone.structure.model` but deliberately **not** re-exported at
package level, because the snapshot's `__init__` list is the shipped surface.
`is_writable`'s keyword-only `external` is the accepted CG-G10-12 change, not a
free addition.

## 6. Mutation baseline, and why the six survivors are equivalent

`mutmut run` cannot run in this lane tree, for two reproducible reasons: (a) it
copies the repository into `mutants/` and re-runs the suite there, and the lane
tests read `docs/spec/vectors/*.json` and `tests/fixtures/structure/*.json` by
repository path, which `[tool.mutmut].also_copy` does not carry (first run dies
with `FileNotFoundError: mutants/docs/spec/vectors/structure-diff.json`);
(b) with `also_copy` patched in a scratch copy, mutmut 3.8.1 still mapped no test
to any mutant ("the selected tests do not cover any code that we mutated"),
because the editable install of `aioloxone` shadows the copied sources in its
runner. Both are shared-tree configuration facts, not lane findings — the
orchestrator's run needs `also_copy = ["schema/", "docs/spec/vectors/",
"tests/fixtures/"]`.

So the lane measured its own baseline: single-node AST mutants (comparison swaps,
boolean-operator swaps, boolean-literal flips, integer steps) generated for the 8
modules and each run against `tests/structure` under a shadowed `PYTHONPATH`,
which is how a mutmut run decides killed-or-survived anyway. **283 mutants → 277
killed, 6 survivors** (all 6 argued equivalent, none silenced with a pragma):

| location | mutant | why it cannot change behaviour |
|---|---|---|
| `index.py` `_is_hex_byte` | `and → or` | checked exhaustively over 22 620 id spellings (1-4 groups, wrong-length and non-hex groups included): the sentinel decision never differs, because the all-`00` head test compares whole two-digit groups either way |
| `index.py` `_build` tie-break | `< → <=` | two controls can never share a file key (dict keys) and a sub-control identity always contains `/`, so the comparison is never reached with equal keys |
| `units.py` `_first_slot` | `<= → <` | a conversion specifier starts at `%` and a placeholder at `<`; the two matches cannot start at the same index |
| `units.py` `_first_specifier` | `%`-skip `+1 → +2` | a specifier could only start at `index+1` when `text[index+1] == '%'`, and that case is consumed by the `%%` branch first |
| `units.py` `_non_finite_text` | `< 0 → <= 0`, `< 0 → < 1` | reached only for ±∞ (`nan` returns earlier): `-inf` satisfies all three tests and `+inf` none of them |

The sweep also paid for itself: it found the dead `_CODE_NOT_LOCKED` constant, a
dead `StrEnum` branch in `_lean`, five dataclass-flag and field-flag behaviours
the first draft did not pin (frozen / `__slots__` / keyword-only for every model
type, and raw-payload invisibility in `repr` and equality), the generation-code
table, the operating-mode key bound, the statistic and message-center defaults,
zero- vs one-padding of the firmware floor, the literal-`%%`-then-specifier
scan, and the fail-safe NFC-name rule (`376ee4d`).

## 7. Non-vacuity: each defect reintroduced, each refused by a named test

Each row is one single edit to the lane source, one `pytest tests/structure`
run, then a revert from a backup copy; the counts are from a full
`tests/structure` run. Reproduce with the same nine one-line edits.

| defect reintroduced | result |
|---|---|
| sub-control bare key completes against the **file key** instead of the parent `uuidAction` (SR-4.2) | `1 failed` — `test_parse.py::test_parse_vector[SP-33-bare-key-completes-parent-uuidaction]` |
| `command_target` checks state before command (SR-4.4) | `2 failed` — `test_index.py::test_index_vector[SI-28-dual-uuid-classifies-command]`, `test_index.py::test_a_dual_uuid_classifies_command_first` |
| `%%` no longer skipped while scanning for the first specifier (SR-5.1) | `2 failed` — first `test_units.py::test_render_vector[CR-30-percent-escape-then-letter-no-slot]` |
| an unverifiable firmware version counts as **unsupported** (SR-2.3) | `4 failed` — first the vector case `SR23-12-default-floor-unparsable` |
| the failed-learn sentinels are redacted like a tag id (SR-7.1) | `5 failed` — first `test_index.py::test_index_vector[SI-22-nfclearn-element-wise-redaction]` |
| `external=None` consults only the internal read-only bit (SR-6.4) | `3 failed` — first `test_locks.py::test_writable_vector[SL-33-side-unknown-external-read-only-refused]` |
| the temperature decision reads the **substituted** text instead of the raw unit text (§5.3, S-48) | `3 failed` — first `test_units.py::test_temperature_unit_vector[T53-05-bare-degree-follows-device]` |
| the lean view emits raw payloads again (SR-1.6, CG-G10-6) | `5 failed` — first `test_contract_fit.py::test_lean_view_is_plain_json_with_snake_case_names` |
| the diff joins over parents only (SR-8.2) | `2 failed` — `test_diff.py::test_diff_vector[SD-11-sub-control-added]` |

## 8. The five improvements of `structure.md`

1. **One redaction hook** — **done for this layer.** `StructureIndex.redact_value`
   is the only place in the layer that replaces a value, `PERSONAL_FIELD_MARKS`
   is the only mark list, and `to_jsonable` refuses every raw payload, so the
   hook has nothing second to compete with. The package-level `aioloxone.redaction`
   payload producer named by SR-7.6 is not a `structure` file and was not added
   here; it must be built on these two hooks and no other.
2. **Single-source tables pinned by test** — **done.** §5.4 unit-category rows
   (`tests/structure/test_units.py::UNIT_CATEGORIES`, source tag per row), the
   SR-7.1 credential row and the SR-6.1 bit map (`test_index.py`,
   `test_locks.py`), the generation-code table (`test_parse.py`). The layer keeps
   no copy of the unit-category table, so there is nothing to drift.
3. **No dead model fields** — **done.** `defaultRating` is parsed and kept
   private; no public field was added (rating) and none was dropped; the sweep
   removed the two dead code paths named in §6.
4. **Parse once and share, with the large-house baseline** — **done.** One parse
   builds the typed view and both indexes; nothing in the layer walks the
   document per query. Baseline recorded once: 6 000-state house, parse + index
   **14.3 ms**, parse + diff **15.5 ms**, and
   `test_parse.py::test_the_large_house_baseline_parses_indexes_and_diffs_once`
   keeps a deliberately generous ceiling so a regression into per-query walking
   turns red rather than merely slow.
5. **Vectors replace old tooling** — **done.** All 227 cases are consumed from
   `docs/spec/vectors/`; no expected value was retyped into a test, and none came
   from an earlier project's test output.

## 9. Gaps, open questions and lane-tree conditions

Spec gaps this lane hands on (nothing here is settled by code):

- **SR-3.9 registry boundary.** Structure must log each unknown type once at
  debug level, but the table of *typed* Loxone type names belongs to
  `aioloxone.controls` (R.2c), which imports this layer — structure cannot consult
  it without a cycle, and the snapshot gives structure no hook to be told.
  Structure honours the halves it can: one debug line per distinct type string,
  debug level, no project text in the line (`tests/structure/test_registry.py`
  pins exactly that and names the boundary). If R.2c needs "unknown" to be a
  decision rather than a debug line, the hook must become an input to
  `parse_structure` — a contract decision, not a lane one.
- **A bare `°` on a coordinate.** §5.4 lists `°` for longitude/latitude and marks
  it `[I, LC-R.2b-3]`; SR-5.3 replaces a bare `°` with the caller's temperature
  unit. If the census finds a coordinate format spelled `%.5f°`, that format
  renders as a temperature today. Pinned as
  `test_units.py::test_a_bare_degree_on_a_non_temperature_value_follows_the_device_and_asks_a_question`
  so the census reopens the rule instead of shipping `47.61528°C` for a location.
- **Statistic outputs container spelling.** The document lists the output members,
  not the spelling or shape of their container, so `output` and `outputs`, list or
  keyed object, are all read **[I]** (SR-5.6). No LC id covers the container
  itself; the frequency code stays a code, never a unit.
- Open items named in code where they gate behaviour, none resolved:
  `LC-R.2b-1` (version shapes), `LC-R.2b-2` (key spellings), `LC-R.2b-3` (unit
  census), `LC-R.2b-4` (cover-lock reachability), `LC-R.2b-5` (list-valued
  states), `LC-R.2b-6` (walk depth), `LC-R.2b-7` (`userRights`), `F#21`
  (credential values), `F#28` (`jLocked` wire shape), `LC-A.8-1` (bits in the
  wild), `LC-A.8-2` / `LC-A.12-7` (sunrise/sunset base).

Lane-tree conditions the orchestrator should know before gating:

- `scripts/provenance/**` is absent, so `run_gate.sh` (citations, similarity,
  audit) and `scripts/provenance/interface_check.py` cannot run here. The lane did
  its own snapshot comparison (§5) with `inspect` + AST, which is a weaker check
  than the shipped one — the interface check must be re-run on import.
- `docs/rework/` is absent (§2), so this report is written into a new directory;
  `LANE.json.owner_only_import_allow` lists `docs/rework/reports/`, which is why
  writing it here is expected.
- `CHANGELOG.md` is absent. `structure-firmware.json` asks that the firmware floor
  behaviour change be recorded there; `CHANGELOG.md` is owner-only, so the entry
  is left to the owner: *the pre-connect firmware floor is now 10.2, the version
  JWT acquisition needs, and a version the library cannot parse no longer blocks a
  connection.*
- `tests/controls/**` is absent (it is listed in `.r3-forbidden`, so it was
  removed at lane build). `tests/controls/fixtures.py` therefore does not exist
  here; the large-house document in `test_parse.py` is written from SR-3.10's
  shapes and shares no code with it.
- `src/aioloxone/contract.py` is the WP-H.2 **stub**: its protocols are not
  `runtime_checkable` and several `__post_init__` bodies raise
  `NotImplementedError`. `test_contract_fit.py` therefore reads the contract's
  declarations (members, property return types) and checks the model against them
  rather than exercising the stub's validation; the real validation lands with the
  `contract` lane and belongs to integration smoke.
- The repository has no `.gitignore`, so `git add <dir>` picks up `__pycache__`
  and `.coverage`. The tests commit (`1cadea9`) carried nine `.pyc` blobs this
  way; the lane has not rewritten any commit, so how to drop them (amend, a
  follow-up untracking commit, or a filter at import) is the owner's call — the
  three options are laid out in §11.
- The full suite cannot run in this tree at all: `tests/r3/**`, `tests/meta/**`,
  `tests/test_package.py`, `tests/test_schema.py` and `tests/corpus/**` fail at
  collection because they load `scripts/**`, `tests/provenance/**` or schemas that
  the lane repository does not carry, and `tests/test_contract.py` fails on the
  contract stub. `tests/structure` contributes **0 failures** to that state
  (verified by running the whole tree and grepping for `tests/structure`).

## 10. Handback

The branch contains the lane base commit and these commits, nothing else: the 8
implementation files, three sweep findings folded back into them, the 9 test
files, and this report. Nothing was pushed, tagged, published, or commented on
anywhere; no live Miniserver, Audioserver or intercom was contacted, and no
secret, serial, MAC, IP, hostname or project name appears in code, tests,
fixtures or this text — the fixtures use the wave-0 synthetic house's invented
identities.

For the orchestrator: import the 17 lane-owned paths onto `r3/integration` (and
drop the nine accidental `__pycache__/*.pyc` paths that commit `1cadea9` carried
— see §11 for why they are there and what the options are), then run in the
shared tree — `scripts/lanes/lane_gate.sh` (including
`scripts/provenance/interface_check.py`, which this lane could only approximate),
`scripts/provenance/run_gate.sh`, `uv run prek run --all-files`, `uv run pytest`,
`uv run python scripts/check_coverage.py coverage.json --min 95.0`, and
`uv run mutmut run` with `docs/spec/vectors/` and `tests/fixtures/` added to
`[tool.mutmut].also_copy`; then the integration smoke and the owner's
`CHANGELOG.md` entry for the firmware floor. The six surviving mutants of §6 come
with their arguments, so a mutmut run's survivor list can be compared against
them rather than re-argued.

## 11. One open item for the owner

Nine `__pycache__/*.pyc` files are tracked in commit `1cadea9`: the lane
repository has no `.gitignore`, so `git add tests/structure` picked the caches
up alongside the nine test modules. All 17 lane-owned files are correct and
complete; the blobs are pure noise. Three ways to drop them, in the order I would
advise, and the lane has applied none of them because each rewrites a commit or
adds one that the task did not ask for:

1. amend `1cadea9` so it carries only the nine `tests/structure/*.py` files
   (`git rm -r --cached tests/structure/__pycache__`, then rebase the two commits
   on top); the branch history is local and unpushed;
2. a follow-up commit that untracks them — append-only, but the blobs stay in
   `1cadea9`;
3. filter them at import, which costs the orchestrator one pathspec.

## 12. Round 2 — the orchestrator's eight items

Round 2 review of this branch, answered by number. Each fix names the test that
pins it and the probe that reintroduced the defect (all probes were run by
hand-editing the source back to the reviewed defect, running
`pytest tests/structure`, and restoring the file).

**1 — `parse._whole_number` is exact now** (`src/aioloxone/structure/parse.py:585`).
An integer field is a JSON integer and nothing else: `isinstance(value, bool)`
returns `None` first (`true` is not the number `1`), then
`not isinstance(value, int)` returns `None`, so `3.0` — a different JSON type,
not a spelling of `3` — is no longer accepted. Every caller already applied the
field default on `None`, so the change is confined to the reader.
Pinned by `tests/structure/test_parse.py:485`
`test_an_integer_field_is_a_json_integer_and_never_a_bool` and the widened
ladder `:515` `test_the_rating_type_ladder_is_one_test_not_a_coercion_chain`
(`3.0` → absent). Non-vacuous: reinstating the integral-float branch fails both.

**2 — `units._as_float` reads JSON numbers, not text**
(`src/aioloxone/structure/units.py:410`, table at `:84`). A value is numeric
when it is a non-`bool` `int`/`float`, or one of the three exact spellings
`NaN`, `Infinity`, `-Infinity` (`_NON_FINITE_VALUES`) — because JSON has no
non-finite literal and those are the strings the spec's vectors carry. Numeric
text is no longer `float(...)`-ed, so `"12.5"`, `"1e3"`, `" 7 "`, `"nan"`,
`"Infinity "`, `"-infinity"` all render empty at `%.1f` and at `<v.N>`.
Pinned by `tests/structure/test_units.py:268`
`test_numeric_text_is_not_a_number_and_renders_empty` (the three the review
named, plus four more), `:279` (the three spellings still work), `:286` (the
`<v.N>` slot agrees with the conversion specifier). Non-vacuous: reinstating
`float(value.strip())` fails the parametrized case list.

**3 — nothing else in the structure files moved.** The full round-2 source diff
is `git diff --stat` over four files, and every hunk belongs to an item above
or below: `parse.py` (`_whole_number`, `_control_class`, `_note_unknown_type`,
`_controls`, `_flat_children`), `units.py` (`_NON_FINITE_VALUES`, `_as_float`,
imports), `model.py` (module docstring, `__all__`, the removed
`PERSONAL_FIELD_MARKS`, the default spellings, `_serialisable_field`),
`index.py` (one annotation, `:55`). `diff.py`, `firmware.py`, `locks.py` and
their tests are untouched except that `__init__.pyi`-level exports are unchanged
in this round.

**4 — HIGH: the registry is consulted while parsing**
(`parse.py:521` `_control_class`, called from `:461`). `parse_structure` builds
each control — parent or sub-control — with `_control_class(type)`, which reads
`aioloxone.controls.CONTROL_TYPES` and returns the registered class; unknown
names and every unregistered name yield `Control`. The read is through a
**function-local import** because `aioloxone.controls` imports this layer, so a
module-level import would make `import aioloxone.controls` cycle; the lookup
therefore happens per parse, not at import, which is also what makes a later
registration take effect. An empty type string takes the generic shape
silently — it means *do not visualise* [D v17 p. 15], not "unknown" — and each
distinct unknown name logs one debug line per process naming the type and no
project text (`_note_unknown_type`, `:548`).
Pinned in `tests/structure/test_registry.py`: `:92`
`test_a_registered_class_is_the_one_parsed_out` and `:126`
`test_the_registered_class_is_read_at_parse_time_not_import_time` register a
test class **after** `parse` was imported, `:107` covers the same rule for a
sub-control, `:177` shows a registered name is never logged; the existing
once-per-process and no-project-text tests still hold, and
`test_house_types_are_all_generic_or_registered` now asserts
`type(control) is CONTROL_TYPES.get(control.type, Control)` so it stays true
whatever the controls lane registers. Non-vacuous: forcing the lookup to return
`Control` fails exactly those three registry tests.

**5 — HIGH: the lean view follows the class hierarchy**
(`model.py:523` `_serialisable_field`). The exclusion set is looked up over
`type(owner).__mro__`, not by exact type, so a registered per-type control —
always a `Control` subclass — cannot ship `raw` or `details` in
`to_jsonable()`. Pinned by `tests/structure/test_contract_fit.py:242`
`test_a_subclass_lean_view_drops_raw_and_details_too`, which defines a local
subclass and asserts neither key appears under `controls` nor `all_controls` and
that its payload text is absent from the serialised JSON. Non-vacuous: changing
the lookup back to `_NEVER_SERIALISED.get(type(owner))` fails that one test.

**6 — `PERSONAL_FIELD_MARKS` is gone** from `model.py` (constant and `__all__`
entry; the module docstring now points at `aioloxone.redaction.PERSONAL_FIELDS`).
No layer-local mark list remains anywhere in `src/aioloxone/structure` or
`tests/structure`. The `SI-31` vector now runs against the real set:
`tests/structure/test_index.py:73` `_assert_personal_fields` (called from the
vector case) and `:143`
`test_the_one_personal_field_set_is_names_only_once_the_contract_lane_lands`
both go through `pytest.importorskip("aioloxone.redaction", reason="CG-G10-6:
the contract lane builds aioloxone.redaction")`, and accept the shipped set as
either a grouped mapping or one flat collection. `test_contract_fit.py:126`
reads the names out of the vector file itself rather than a copied list.
Today both cases **skip** (`SKIPPED [2] … the contract lane builds
aioloxone.redaction`) — they run unchanged once the contract lane is merged.
Non-vacuous: replacing the `importorskip` with a plain import fails both cases
in this tree, so neither passes by accident.

**7 — interface snapshot fit.** `StatisticInfo.frequency` is `int = 0` again
(`model.py:294`), `Control.details` is a plain default again (`model.py:401`, no
`repr=`/`compare=`), `CREDENTIAL_STATE_RULES` carries no `Final`
(`index.py:55`), and the remaining dataclass defaults are spelled as the
snapshot spells them. Result: `model.pyi`, `diff.pyi` and `locks.pyi` are now
**byte-identical** to `docs/provenance/interface/aioloxone/structure/`.
Two tests keep it that way: `test_contract_fit.py:163`
`test_every_snapshot_field_keeps_its_default_kind` parses the committed stubs
and compares each field's default kind and its `repr`/`compare` flags against
the live dataclasses; `:145`
`test_the_defaults_the_snapshot_prints_as_ellipsis_are_the_documented_values`
pins the *values* stubgen prints as `= ...` (frequency `0` = "none", per SR-5.6;
`details` present in equality and `repr`). Non-vacuous: `frequency: int = 1`
fails the second test; `details = field(default=_EMPTY, repr=False,
compare=False)` fails the first.

*Needs a snapshot update (owner).* Stubgen over the live lane still adds, against
the committed snapshots, and none of it is round-2 drift:

| addition | why |
|---|---|
| `index.command_target(uuid)` and `class CommandTarget(StrEnum)` | the review's own item: the command-address routing question, spec-pinned, not in the committed `index.pyi` |
| `firmware.unix_timestamp(value)` | SR-2.1 unix-epoch conversion, named by the spec, absent from `firmware.pyi` |
| `units.render_value(value, lox_format, *, unit=…, temperature_unit=…)` | SR-5.7 rendering, absent from `units.pyi` |
| `parse._Lookup`, `units._ConversionKind` | private helper types stubgen prints; no public surface |
| `__all__` order in `__init__.pyi`, `firmware.pyi`, `index.pyi`, `units.pyi` | same names plus the three additions above, in source order |

Total stub delta this round: **+33 / −10 lines** over eight files, all of it the
table above (`model`/`diff`/`locks` contribute 0). `scripts/provenance/` and
`scripts/r3/` are absent from the lane repository, so
`interface_check.py`/`run_gate.sh` cannot be run here — this comparison was made
with `uv run stubgen` against the committed `.pyi` files.

**8 — minor cleanups.** `_flat_keys(children)` is computed once per section,
outside the control loop (`parse.py:381`), instead of once per control;
`_flat_children` dropped the always-true `"/" not in parent` half of its
condition (`parse.py:414`, `separator` already proves the slash). Behaviour is
identical — same 227 vectors, same 458 tests, same coverage — so no new test
was invented for it.

### Round 2 verification

| check | result |
|---|---|
| `uv run pytest tests/structure` | 458 passed, 2 skipped (both the `aioloxone.redaction` skip, item 6) |
| vector cases collected | 227/227 — every id in `structure-parse/-index/-diff/-locks/-firmware/-units` and `cfmt-render` |
| `scripts/check_coverage.py` | 100.00 % on all eight `src/aioloxone/structure/*.py` |
| `ruff check src/aioloxone/structure tests/structure` | all checks passed; `ruff format --check`: 17 files already formatted |
| `mypy src/aioloxone/structure tests/structure` | no issues in 17 source files |
| whole-repo `mypy` | 450 errors, identical to the pre-round-2 baseline (all in other lanes' stubs) |
| whole-repo `ruff check .` | 3627 pre-existing errors in other lanes' stub files, 3632 with this round's files, of which **0** are in lane files; `prek run ruff-check` on the lane files passes |
| whole-suite `pytest --continue-on-collection-errors` | 55 failed / 570 passed / 3 skipped / 58 errors vs baseline 55 / 547 / 1 / 58 — same failures and errors (other lanes' stubs), +23 passing and +2 skipping from this round |
| `.gitignore` | added at the repository root (`__pycache__/`, `*.py[cod]`, `.coverage`, `coverage.json`, `htmlcov/`, the three agent-override names); `git ls-files` tracks no bytecode and no coverage file, and it fixes the one pre-existing meta failure `tests/meta/test_agent_files.py::test_override_files_are_gitignored` (meta failures in this tree go 14 → 13, the other 13 are pre-existing stub-dependent) |
| `prek run <id> --files <lane files>` | check-added-large-files, detect-private-key, end-of-file-fixer, trailing-whitespace, ruff-check, ruff-format, gitleaks, protected-files all Passed; the `mypy` hook runs repo-wide and reports the same 450 pre-existing errors; `agent-files` skips (AGENTS.md unchanged) |

**BLOCKED: integration smoke** — it is orchestrator-run and needs the merged
tree. Equally **BLOCKED** in this tree: the `aioloxone.redaction` half of item 6
(runs when the contract lane merges), `scripts/provenance/run_gate.sh`
(citations/similarity/audit) and `scripts/r3/interface_check.py`, none of which
exist in the lane repository. Nothing was pushed, tagged, merged, or sent to a
device.

## 13. Round 3 — two lane-only tests and the report's numbers

The re-review ran this lane's tests in the **shared** repository, where
`aioloxone.controls.CONTROL_TYPES` carries 56 rows and the contract lane's
`aioloxone.redaction` exists. Two of my tests were green only in the lane tree,
where the registry is the empty stub and `aioloxone.redaction` is absent. Both
are fixed in new commits; nothing was amended, and the round-1/round-2 history
is untouched.

| commit | change |
|---|---|
| `760eee9` | `structure: bind the accepted non-finite spellings to a read-only mapping` |
| `127fc8f` | `tests: exempt the raw-section marks from the lower-case field rule` |
| `853380a` | `tests: let the registry, not the parser, decide each control's class` |

### Item 1 — the parse-side "every control is the generic Control" sweep

`tests/structure/test_parse.py::test_generic_control_is_the_shape_for_every_type`
asserted `type(control) is Control` for every control of the synthetic house.
That sentence stopped being true in round 2, when parsing began to consult
`aioloxone.controls.CONTROL_TYPES`; in the shared repository a registered family
class (e.g. `Alarm`) makes it fail while the parser is correct.

**Disposition: deleted, not rewritten.** `tests/structure/test_registry.py::test_house_types_are_all_generic_or_registered`
already states the same claim over the same `house` fixture in the correct form,
`type(control) is CONTROL_TYPES.get(control.type, Control)`, and adds that the
fixture really carries more than ten distinct types. A second copy of one
assertion would only add a second place to update. The companion registry cases
(`test_an_unknown_type_yields_the_generic_control`,
`test_an_empty_type_yields_the_generic_control_and_is_not_visualised`) still pin
the generic fallback itself, so nothing became untested; `test_parse.py` keeps
its own SR-3.9 coverage of `visualised` (`test_empty_type_is_not_visualised_and_unknown_type_is`).

**Non-vacuous (direction of the fix proven locally).** With one row injected into
the registry — `{Alarm: _Probe}`, `_Probe(Control)` — over the house fixture:

```text
probe type 'Alarm': old assertion (type is Control) -> False; registry assertion -> True
```

so the deleted sweep really did contradict the hook, and the form that survives
in `test_registry.py` really follows it.

### Item 2 — the personal-field shape test rejected a contract-lane set

`tests/structure/test_index.py::test_the_one_personal_field_set_is_names_only_once_the_contract_lane_lands`
applied "every mark is lower-case" to every entry of
`aioloxone.redaction.PERSONAL_FIELDS`. Vector `SI-31-personal-field-marks-pinned`
itself pins `"raw_personal_sections": ["mediaServer"]`: SR-7.5 marks everything
the raw mediaServer section carries **by rule**, so that entry is a document key
spelling, not a model attribute name, and the lower-case rule (which exists
because the hook keys on attribute names) does not reach it.

The test now reads the exempt names out of the vector (`_vector_raw_section_names()`
→ `SI-31`'s `raw_personal_sections`) instead of hard-coding them, so a spec
change moves the exemption by moving the vector. The private-field assertion
still covers **every** entry, exempt ones included, and a missing `SI-31` is an
assertion failure rather than a silently widened check.

**Non-vacuous.** The lane tree has no `aioloxone.redaction`, so the case skips
here by design; the three outcomes were driven with a stub module in `sys.modules`
(`/tmp/nv_redaction.py`, scratch only, not committed):

```text
raw-only helper sanity: ['mediaServer']
good set        : pass                       # {"control": [...lower...], "raw_personal_sections": ["mediaServer"]}
capital field   : FAIL: lastCode is marked with a capital: the hook keys on field names
private field   : FAIL: _lastcode marks a private field
```

That is the point of this round: the `PERSONAL_FIELDS` spelling that failed the
shared run (`good set`) now passes, while a capitalised **field** name still
fails, so the exemption is exactly as wide as `SI-31` draws it.

### Item 3 — the verification numbers below are this suite's, now

Stated plainly: the **shared repository is the binding run**. Before these
fixes the orchestrator measured **457 passed, 1 failed** there; the lane numbers
in §4 and §12 were produced in a tree that cannot see the 56-row registry or
`aioloxone.redaction`, and the two tests above were the visible cost of that.
The table below is what this tree reports now.

### Item 4 — `_NON_FINITE_VALUES` is a read-only view

`src/aioloxone/structure/units.py` annotated the table `Final[Mapping[str, float]]`
and bound a plain dict. It now binds `types.MappingProxyType` over the same three
entries, with the same content; `_as_float` and the surrounding lines are
unchanged. `tests/structure/test_units.py::test_the_non_finite_spelling_table_cannot_be_rewritten_at_runtime`
pins the content and `not isinstance(table, MutableMapping)`.

**Non-vacuous.** With the binding replaced by `dict({...})`:

```text
FAILED tests/structure/test_units.py::test_the_non_finite_spelling_table_cannot_be_rewritten_at_runtime
1 failed, 124 deselected in 0.66s
```

The constant is private and absent from `units.pyi`, so the interface is
unaffected (see the stub check below).

### Round 3 verification (this tree, `uv run --no-sync …`)

| check | result |
|---|---|
| `pytest tests/structure` | **458 passed, 2 skipped** (both skips are the `aioloxone.redaction` gate on item 6; 458 = 457 + the new units case − the deleted parse sweep) |
| vector cases collected | **227/227** — every id of `structure-parse/-index/-diff/-locks/-firmware/-units` and `cfmt-render` appears as a parametrized test id |
| `ruff check src/aioloxone/structure tests/structure` | all checks passed; `ruff format --check`: 17 files already formatted |
| `mypy src/aioloxone/structure tests/structure` | no issues in 17 source files |
| `python scripts/check_coverage.py` | **100.00 % on all eight** `src/aioloxone/structure/*.py` (statements 8/23/85/159/81/152/217/157, missing 0 each); the script exits 1 for other lanes' stub modules, as in rounds 1–2 |
| `prek run <id> --files <lane files>` | `ruff-check`, `ruff-format`, `gitleaks`, `protected-files` Passed; `agent-files` Skipped (AGENTS.md unchanged) |
| whole-repo `ruff check .` | 3627 pre-existing errors, **0** of them in lane files (unchanged from the round-2 baseline) |
| whole-repo `mypy` | 450 pre-existing errors, all in other lanes' stubs (unchanged) |
| whole-suite `pytest --continue-on-collection-errors` | 55 failed / 570 passed / 3 skipped / 58 errors — identical to the round-2 baseline (every failure and error in another lane's stub) |
| `tests/meta` | 13 failed, 19 errors, all stub/agent-file-dependent, none naming a lane file; `test_override_files_are_gitignored` needs a root `.gitignore`, which exists here **untracked** and in no commit |
| interface delta | `stubgen` vs `docs/provenance/interface/aioloxone/structure/*.pyi`: **+33 / −10 lines, unchanged from round 2** — round 3 touched no signature, no dataclass field, no enum member, no `__all__` entry |
| `git ls-files -- <lane paths>` | 17 files tracked (8 `src/`, 9 `tests/`), i.e. exactly the row |

**Mutation baseline not re-run.** Round 2's `mutmut` numbers stand: the only
source change this round wraps three literals in `MappingProxyType` and adds one
import — no operator, comparison, boolean or constant that the configured rules
mutate, and the new test targets read-only-ness, which is not a mutation class
`mutmut` generates here.

### Identity, and what is still blocked

`.r3-removal` holds `63a5915fa8cd6789be518cd2e6edb5818f0ed56a`, and `git
rev-list --count 63a5915..HEAD` counts only my own work on top of it (the round
1, round 2 and round 3 commits, this report included): `wp/R.3-structure` holds
exactly that lane base plus my work — no derived body ever preceded it. I did
not open, `grep`, `show`, `log -p`, `blame` or `diff` any path `.r3-forbidden`
lists.

Still **BLOCKED** here, unchanged from §9 and §12: `scripts/provenance/run_gate.sh`
and `scripts/provenance/interface_check.py` are absent from the lane repository
(WP-H.2's allow-list), so the two gate commands and the citations/similarity
scans are the orchestrator's `scripts/r3/gate.sh structure` on the imported
branch, and **BLOCKED: integration smoke** remains orchestrator-run — this
worktree's sandbox denies the whole `$R3_DENY_ROOT` and `git worktree add` is
denied under `CLEAN_ROOM=1`. Nothing was pushed, tagged, merged, or sent to a
device; no `.gitignore`, `__pycache__/`, `.coverage` or `coverage.json` is in
any commit.

## 14. Round 4 — two test lines that tripped the gitleaks hook

The orchestrator's item: the repository's gitleaks hook (`generic-api-key`) reads
a variable whose name contains `key` holding a quoted 36-character fixture UUID
as a secret, and the hook runs on the owner's merge commit. It flagged
`tests/structure/test_diff.py:97` and `tests/structure/test_parse.py:261`, where
the local holding the house fixture's parent-control identity was named
`parent_key`.

### The change

Renamed that local to `parent_uuid` in both files — no value, assertion or
comment semantics moved, only the identifier:

| file | lines that changed | what moved |
|---|---|---|
| `tests/structure/test_diff.py` | 97, 98, 100, 101 | `parent_key` → `parent_uuid` in `test_sub_control_appearing_is_an_addition` (SR-8.1) |
| `tests/structure/test_parse.py` | 261–266 | same rename in `test_house_sub_controls_keep_both_file_shapes` (SR-4.5) |
| `tests/structure/test_parse.py` | 337, 342 | the unrelated local in `test_every_identity_is_unique_and_resolves` renamed too, so one name means one thing in the file |

The value of the literal is untouched. It stays the parent identity of the
shipped house (`tests/fixtures/structure/synthetic-house.json`, the `house`
fixture in `tests/structure/conftest.py`, which carries that identity 12 times),
so the sub-control join is still exercised against the real fixture document and
not against a made-up identity.

I did not widen the gitleaks allow-list: `.gitleaks.toml` is a protected
guard/config file, owner-only, and it is not in the lane tree at all (see
"Observation" below). Renaming a local in my own row is the fix.

### Grep for the same shape in the rest of the lane

Over every file in the row (`src/aioloxone/structure/*.py`,
`tests/structure/*.py`) with the rule's own shape — a name containing
`key`/`token`/`secret`/`pass`/`pwd`, ≤ 40 non-quote characters, then `=` or `:`
and a 20+ character literal:

```bash
grep -rn -iE '(key|token|secret|pass|pwd)[^,"'"'"']{0,40}[=:][[:space:]]*["'"'"']?[0-9a-zA-Z_-]{20,}' \
  tests/structure/*.py src/aioloxone/structure/*.py
```

Before the rename it returned exactly the two lines the orchestrator named;
after it returns nothing (exit 1). Other `*key*` locals in the row
(`room_key`, the loop `key` in `test_raw_only_drift_is_not_a_change`) are bound
from `next(iter(...))`, so no quoted literal follows them and the rule cannot
reach them; they are unchanged.

### Non-vacuous: the flag reproduced, then it disappeared

The lane's `prek run gitleaks --files <untracked path>` reports *no files to
check*, so I ran the same gitleaks the hook installs (v8.28.0, the binary under
`~/.cache/prek/hooks/…/bin/gitleaks`) directly, `detect --no-git`, which is what
the owner's merge-commit run sees:

| target | result |
|---|---|
| the two files as they were at `HEAD` before this round (copies in `/tmp`) | **2 findings**, `generic-api-key` at `test_diff.py` line 97 and `test_parse.py` line 261 — the orchestrator's two, verbatim |
| `tests/structure/` after the rename | **0 findings** |
| `src/aioloxone/structure/` after the rename | **0 findings** |
| `docs/rework/reports/WP-R.3-structure.md` (this file, round 4 included) | **0 findings** |
| `uv run --no-sync prek run gitleaks --files $(git ls-files 'tests/structure/*.py' 'src/aioloxone/structure/*.py')` | `Detect hardcoded secrets…Passed` |

Deliberately, this report does **not** quote the flagged assignment: writing the
old line back into a tracked `.md` would re-trip the same rule on the report.

### Round 4 verification (this tree, `uv run --no-sync …`)

| check | result |
|---|---|
| `pytest tests/structure` | **458 passed, 2 skipped** — identical to round 3 (the skips are still the `aioloxone.redaction` gate on improvement item 6) |
| `ruff check src/aioloxone/structure tests/structure` | All checks passed! |
| `ruff format --check …` | 17 files already formatted |
| `mypy src/aioloxone/structure tests/structure` | no issues in 17 source files |
| `python scripts/check_coverage.py` | **100.00 % on all eight** `src/aioloxone/structure/*.py` (statements 8/23/85/159/81/152/217/157, missing 0 each); still exits 1 on other lanes' stubs, e.g. `src/aioloxone/testing/structures.py` at 87.50 % |
| interface delta | none — round 4 touched test locals only, so `docs/provenance/interface/aioloxone/structure/*.pyi` still matches (round 3's +33 / −10 stands) |

Nothing in `src/aioloxone/structure/` changed this round, so the provenance
numbers of §4 and §12 are unchanged and the mutation baseline of §6 still
applies.

### Observation for the orchestrator, not an action

This tree carries **no `.gitleaks.toml`**, although `.pre-commit-config.yaml`
line 41 promises "default rules + Loxone rules in `.gitleaks.toml`" — the
lane-repository allow-list omitted it, as it omitted `scripts/provenance/`. So a
raw scan of *this* tree flags tracked files outside my row that the owner's
allow-listed configuration does not: `LANE.json` (8 hits),
`tests/test_gitleaks_allowlist.py:76` (the repository's own canary, which that
file pins against the allow-list),
`.agents/skills/loxone-protocol/reference/transport-and-auth.md:58` and
`tests/fixtures/structure/synthetic-house.json:266` (the same fixture identity,
which the owner's run did **not** flag). I opened none of them for editing —
all four are outside the row and two are protected — and changed nothing there.

### Identity, round 4

`.r3-removal` still holds `63a5915fa8cd6789be518cd2e6edb5818f0ed56a`; the branch
is that lane base plus my round 1–4 commits and nothing else, so no derived body
ever preceded the work. I did not open, `grep`, `show`, `log -p`, `blame` or
`diff` any path `.r3-forbidden` lists, and I pushed, tagged, merged and published
nothing. `.gitignore`, `__pycache__/`, `.coverage` and `coverage.json` remain
untracked. Integration smoke stays **BLOCKED: integration smoke** for the reasons
in §12 — orchestrator-run, outside this sandbox.
