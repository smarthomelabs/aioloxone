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
