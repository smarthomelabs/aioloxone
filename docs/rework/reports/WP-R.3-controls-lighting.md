# WP-R.3 lane report — `controls-lighting`

Lane: `controls-lighting`. Work dir `/Users/alexandergeeraerts/r3-lanes/controls-lighting`,
`CLEAN_ROOM=1`, `R3_PREREWRITE=7de6aed`, `R3_REMOVAL=b34c591bc8f6e7a61f634c3dac36cc77b6537975`
(`.r3-removal` matches `b34c591`, the lane base). Nothing was pushed, tagged, published, or
commented on; no issue or PR was opened. No dependency was added or changed (`pyproject.toml`
and `uv.lock` untouched).

## Verdict

The four lane modules are rebuilt from `docs/spec/` and the lane's four test files pass
(291 tests from the lane files alone, 321 for the whole `tests/controls` directory). Every
lane module is at **100 % statement and 100 % branch coverage**, measured from the lane's own
suites and again from the full repository run. All 50 vectors of
`docs/spec/vectors/controls-lighting-inputs.json` execute as their own parametrised test.
A 21-mutation sweep is caught 21/21, with a named test per mutation.

Two repository gates **cannot be run inside this lane checkout** because their entry points
are not in it: `scripts/provenance/run_gate.sh` and `scripts/provenance/interface_check.py`
are absent (`scripts/provenance/` does not exist here; `prek` aborts on the missing
`provenance-gate` hook before running anything). They must be run by the orchestrator, on the
merged tree or on a checkout that carries them. An equivalent interface-surface comparison was
run here against `docs/provenance/interface/` and is reported below.

One housekeeping decision is with the owner, and it is the only blemish on the diff: commit
`5dfe1ac` tracked six build artifacts — `tests/controls/__pycache__/`'s `fixtures`,
`test_inputs`, `test_lighting`, `test_lighting_classes`, `test_lighting_structure` and
`test_structure_mapping` `.pyc` files. This checkout has no `.gitignore`, so
`git add tests/controls` swept them in; every later commit named its paths explicitly.
`git diff --name-only b34c591..HEAD` therefore lists ten wanted files and those six. Awaiting
a ruling: rewrite the lane-local unpushed commits so the blobs never enter history, or untrack
them with a follow-up `git rm --cached`. Nothing was pushed either way.

## Lane paths and their state

`git ls-files -- <lane paths>` (exactly the eight owned files; nothing outside them was edited
except this report):

```
src/aioloxone/controls/__init__.py     74 lines   unchanged from the lane base
src/aioloxone/controls/_shared.py     143 lines   rebuilt
src/aioloxone/controls/inputs.py     1134 lines   rebuilt
src/aioloxone/controls/lighting.py   1315 lines   rebuilt
tests/controls/test_lighting.py       629 lines   new (83 tests)
tests/controls/test_lighting_classes.py 508 lines new (57 tests)
tests/controls/test_lighting_structure.py 404 lines new (37 tests)
tests/controls/test_inputs.py         624 lines   new (114 tests)
```

`controls/__init__.py` is in this row but needed no change: the lane's registration and
decoding rules were satisfied by the file as it stands once the two family modules export
their `TYPES`. It is therefore not judged, and it is still at 100 %.

Commits on the lane branch, newest first (subject only; bodies carry the reasoning):

```
42be005 controls: a blank master reference is no reference
f1d012e docs: report the WP-R.3 controls-lighting rebuild
8e741c1 tests: undo the TextInput escapes in the order that inverts them
b7a6e30 tests: pin what the shared module ships
f4bbc5c tests: read vector completeness from the file, not from run history
04ffa92 controls: register through TYPES and drop a convenience method
7c39194 tests: pin the non-finite number rule and type the mood shapes
d45b650 controls: say why the master references are not circuits
5dfe1ac tests: close the last lane gaps and pin the shared value rules
55a2f59 tests: cover the input families and the lighting classes through the parser
8f26b89 tests: run every ctl-lt vector against the lighting helpers
6147aa7 controls: rebuild lighting and inputs from the spec
b34c591 lane base (controls-lighting, from 6109845a6338240f5194d0b50d1f537741b1f61a)
```

Every commit message on the branch passes the repository's own guard,
`scripts/guard/check_commit_msg.sh`, run once per commit: `11 OK, 0 REJECTED`. No message
carries an AI attribution trailer or a `Signed-off-by:`.

## Clean-room statement

No forbidden path was opened. The reading list for this lane was:

* `docs/spec/controls/README.md`, `docs/spec/controls/lighting.md`,
  `docs/spec/controls/inputs.md`, and the vector file;
* the interface snapshots `docs/provenance/interface/aioloxone/controls/*.pyi`;
* the lane's own four test files and `tests/controls/fixtures.py` / `tests/fixtures/**`
  (the synthetic house), plus `src/aioloxone/structure/model.py` for the base-class contract;
* `LIVE-CHECKS.md` and `scripts/guard/*` read-only, for gate and citation checks.

Nothing under a reference checkout, nothing from the removed merged implementation (its bodies
are absent from this tree by construction: `.r3-removal` = `b34c591`), no PyLoxone or other
third-party protocol code, and no `homeassistant` import anywhere. `.env*`, `~/.lox/`, token
caches and any real structure file were not touched. Every protocol statement in the modules
carries an evidence tag — `[D]` with document and section, `[O]` for an observation with its LC
id, `[I]` behind a named helper whose LC entry exists in `LIVE-CHECKS.md` (checked: all eleven
LC ids cited by these modules are present there — LC-A.9-1 … LC-A.9-7, LC-A.12-2, LC-F.12-3,
LC-G.14-1, LC-R.2c-2 — so this lane asks for no new live-check entry).

## Vectors: all 50 execute

`docs/spec/vectors/controls-lighting-inputs.json` carries 50 cases: 41 `ctl-lt-*` and 9
`ctl-in-*`. Each becomes its own test (`test_vector_case[ctl-lt-009]`), collected as 41 + 9
ids, and the assertion is `run_case(case) == case["expect"]` — the JSON is never retyped into
Python, so wire strings stay byte-exact and a changed expectation fails without touching a
test. The `current` fields describe the merged behaviour and are never read by the tests; they
appear only in prose quoted in commit messages and docstrings.

`test_every_lighting_vector_is_executed` and `test_every_inputs_vector_is_executed` read the
vector file and assert two things: the ids on disk are exactly the ids parametrised, and every
`op` the cases carry has a runner that reaches the library. Both legs are non-vacuous:

* `CASES = CASES[:-1]` in the lighting file →
  `FAILED tests/controls/test_lighting.py::test_every_lighting_vector_is_executed`;
  the same for the inputs file → `FAILED tests/controls/test_inputs.py::test_every_inputs_vector_is_executed`;
* deleting the `command_select` runner entry → `FAILED …test_vector_case[ctl-in-007]` **and**
  `FAILED …test_every_inputs_vector_is_executed`.

The guard is written against the file rather than a run-history set, so it still holds under
`-k` and `-x` selection (the first version compared a set filled during the run and so failed
when selected alone — commit `f4bbc5c`).

## Coverage

Measured from the lane's own four test files (`--cov=aioloxone.controls`), and independently
from the full repository run — both give the same numbers:

```
src/aioloxone/controls/__init__.py: statements=20  line=100% branch=100% missing=[]
src/aioloxone/controls/_shared.py:  statements=50  line=100% branch=100% missing=[]
src/aioloxone/controls/inputs.py:   statements=445 line=100% branch=100% missing=[]
src/aioloxone/controls/lighting.py: statements=511 line=100% branch=100% missing=[]
```

The repository gate says the same (`uv run --no-sync python scripts/check_coverage.py`):

```
 100.00 %  src/aioloxone/controls/__init__.py  (statements 20, missing 0)
 100.00 %  src/aioloxone/controls/_shared.py  (statements 50, missing 0)
 100.00 %  src/aioloxone/controls/inputs.py  (statements 445, missing 0)
 100.00 %  src/aioloxone/controls/lighting.py  (statements 511, missing 0)
```

`check_coverage.py` as a whole exits 1, and that is not this lane: the 13 modules at or below
the floor are `controls/climate.py` 68.98 %, `controls/daytimer.py` 67.42 %,
`controls/energy.py` 70.83 %, `controls/intercom.py` 61.83 %, `controls/media.py` 52.71 %,
`controls/security.py` 61.03 %, `controls/shading.py` 56.67 %, `controls/system.py` 75.89 %,
`controls/weather.py` 83.00 %, `testing/encoding.py` 0.00 %, `testing/pytest_plugin.py` 50.00 %,
`testing/server.py` 73.47 %, `testing/structures.py` 87.50 % — the sibling lanes and WP-H,
which are still stubs in this tree.

## Non-vacuity: revert one decision, name the test

Each row rewrites one decision in the module, runs the four lane suites, and restores the
file. Baseline green, **21 mutations, 21 caught, 0 survivors**.

| Reverted decision | Test that fails |
|---|---|
| mood ids lose their `ID` spelling | `test_lighting.py::test_the_all_on_mood_is_found_under_both_spellings` |
| off table loses `778` | `test_lighting.py::test_vector_case[ctl-lt-023]` |
| all-on id moves onto the off token (`777`→`778`) | `test_lighting.py::test_vector_case[ctl-lt-022]` |
| on-state asks the master before the circuits | `test_lighting.py::test_circuit_axis_beats_master` |
| on-state treats 0 % as lit (`> 0` → `>= 0`) | `test_lighting.py::test_vector_case[ctl-lt-006]` |
| the active-mood test is inverted | `test_lighting.py::test_vector_case[ctl-lt-004]` |
| 0 % sends the bare position again | `test_lighting.py::test_vector_case[ctl-lt-009]` |
| 0 % is rescaled into the dead band | `test_lighting.py::test_vector_case[ctl-lt-040]` |
| kelvin fallback reads the v16 key first | `test_lighting.py::test_vector_case[ctl-lt-029]` |
| presence needs one bit only | `test_lighting.py::test_vector_case[ctl-lt-029]` |
| picker circuit reads the wrong level state | `test_lighting.py::test_circuit_level_state_table` |
| a negative scene number reaches the wire | `test_lighting.py::test_a_negative_scene_number_never_reaches_the_wire` |
| digital `"0"` stops meaning off | `test_lighting_classes.py::test_lcv2_circuit_level_per_circuit_type` |
| TextInput stops escaping `?` | `test_inputs.py::test_vector_case[ctl-in-008]` |
| TextInput stops escaping `%` first | `test_inputs.py::test_vector_case[ctl-in-008]` |
| Radio output 0 loses its `reset` token | `test_inputs.py::test_vector_case[ctl-in-007]` |
| the on/off pair is matched before the category | `test_inputs.py::test_digital_kind_table_is_data[details1-None-door]` |
| `raw_number` accepts a boolean again | `test_lighting_classes.py::test_dimmer_number_states[position-True-None]` |
| `raw_bool` stops passing booleans | `test_lighting_structure.py::test_raw_bool_is_the_digital_read_of_the_shared_layer` |
| a fraction becomes a bit mask | `test_lighting_structure.py::test_bits_of_reads_a_mask_and_nothing_else` |
| wire numbers go back to exponent form | `test_lighting_structure.py::test_wire_numbers_are_the_shortest_plain_decimal` |

Two more non-vacuity results came out of writing the tests rather than out of the sweep:

* hypothesis found a wrong test, not a wrong library: the TextInput round-trip property fed
  `%2F` back and got `/`, because the test's inverse replaced `%25` first. The builder's
  order — `%` escaped before the others — is what makes the segment invertible; the fix is in
  the test (`8e741c1`).
* reverting the blank-reference rule (`_reference` returning the text as sent) fails
  `test_lighting_classes.py::test_lcv2_master_references`, which walks `""`, a blank string,
  `None`, a number, a list and a boolean rather than asserting one of them (`42be005`);
* the first version of `raw_number`'s non-finite rule was only reached when a generated
  example happened to supply `inf`, so the branch moved between coverage runs. It now has its
  own row (`7c39194`), and coverage is stable across repeated runs.

## Interface

`scripts/provenance/interface_check.py` is not in this checkout, so the interface was compared
with a scratch script (not committed, deleted after the run) that reads the same snapshots
under `docs/provenance/interface/aioloxone/controls/` and compares three axes: the public name
set, the module-level signatures, and the members each class declares.

```
aioloxone.controls.lighting: name set matches the snapshot (47 public names)
   signatures match for all 18 compared module-level functions
   class members match for all 22 compared classes
aioloxone.controls.inputs: name set matches the snapshot (54 public names)
   signatures match for all 9 compared module-level functions
   class members match for all 42 compared classes
aioloxone.controls._shared: name-set differs  missing=[] added=['format_wire_number']
   signatures match for all 3 compared module-level functions
aioloxone.controls: name set matches the snapshot (3 public names)
   signatures match for all 1 compared module-level functions
```

Two differences were found by this comparison and removed in `04ffa92`:

* `_shared.declare_types` — a second way to register a type. The interface's shared hook is
  `aioloxone.controls.build_registry`, which already raises on an empty `loxone_type` and on a
  name registered twice, so a family module registers by exporting `TYPES` and nothing else.
  That matches `docs/spec/structure.md` §9 ("the table is filled by each family module through
  the shared module") and README §Registration.
* `LightsceneRGB.active_scene_option` — a convenience property the interface does not carry;
  the lookup stays where the interface puts it, `lightscene_active_scene_option(...)`, joined
  by the consumer to `decode("activeScene", raw)` and `scene_options()`.

One deliberate difference remains: `format_wire_number` in the private `controls/_shared.py`.
README §Numbers on the wire asks for one formatting site for the whole layer — "decimal dot,
shortest plain decimal, no exponent, no trailing `.0`" — and names **LC-R.2c-2** as the flip
point, which has to be a single edit. `_shared.py` is the shared file this lane owns, so the
function lives there; the alternative, one formatter per family file, is what the spec rules
out. If the interface verdict forbids the addition, the move is mechanical (one helper, two
call sites per module) and no behaviour changes.

## Gates, as run here

| Check | Scope | Result |
|---|---|---|
| `ruff check` | the eight lane paths | `All checks passed!` |
| `ruff format --check` | the eight lane paths | `8 files already formatted` |
| `mypy` (strict, repo config) | repo-wide | `Found 309 errors in 8 files (checked 98 source files)`; **0 errors name a lane path** — the eight files are `controls/climate.py` (165), `testing/server.py` (46), `controls/energy.py` (41), `controls/system.py` (29), `controls/daytimer.py` (13), `controls/intercom.py` (8), `controls/weather.py` (6), `controls/security.py` (1) |
| `pytest tests/controls` | lane + wave-1 siblings | `321 passed` |
| `pytest` lane files only | this lane's four files | `291 passed` |
| `scripts/check_coverage.py` | lane rows | 100.00 % × 4 (see above); exits 1 on 13 non-lane modules |
| `pytest -m "not slow"` (repo-wide) | everything but `tests/r3`, `tests/test_package.py` | `25 failed, 1792 passed, 2 skipped, 2 deselected, 19 errors` — failing files: `tests/meta/test_hook_wrappers.py`, `tests/test_gitleaks_allowlist.py`, `tests/meta/test_opencode_patch_parser.py`, `tests/meta/test_agent_files.py`, `tests/meta/test_guard_budget.py`, `tests/meta/test_repo_hygiene.py`, `tests/protocol/test_no_io_imports.py`. None of them is a lane test; they read repository files this checkout does not carry (`scripts/provenance/…`, `scripts/sync-agent-files.py`, the opencode patch fixtures, `dist/` for `tests/test_package.py`) |
| `prek run --files <lane paths>` | whole run | aborts: `Failed to run .../scripts/provenance/run_gate.sh — No such file or directory` |
| `prek run <hook> --files <lane paths>` | per hook | `check-added-large-files`, `detect-private-key`, `end-of-file-fixer`, `trailing-whitespace`, `gitleaks`, `ruff-check`, `ruff-format`, `protected-files`, `guard-parity` all **Passed** (`check-yaml`/`check-json`/`check-toml`/`check-symlinks` skipped: no such files in the lane set) |
| `scripts/guard/check_commit_msg.sh` | all 10 lane commits | 10 OK |
| provenance gate | cannot run here | `scripts/provenance/` absent; orchestrator command: `PROVENANCE_TARGETS='src/aioloxone/controls/lighting.py src/aioloxone/controls/inputs.py src/aioloxone/controls/_shared.py src/aioloxone/controls/__init__.py' uv run --no-sync scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed` |
| `interface_check.py` | cannot run here | stand-in comparison above |
| `scripts/sync-agent-files.py --check` | cannot run here | file absent from this checkout |

No repository-wide autofixer was run: `ruff check --fix` and `ruff format` were invoked with
the lane paths only, and `prek` only with `--files` on those paths.

## Behaviour worth a reviewer's eye

Each of these is a spec rule the lane pins, with the test that owns it:

* **Mood ids are opaque text.** `lcv2_mood_id` answers a token or `None`; nothing coerces
  through `int`, so `"007"` cannot lose its identity. `OFF_MOOD_IDS = {"0","ID0","778","ID778"}`
  and `ALL_ON_MOOD_ID = "777"` are compared together with their `ID` forms, because a
  token-spelled project holds `ID777` and matching only the numeric spelling the document
  writes would play a different mood (**LC-A.9-1**, **LC-F.12-3**).
* **On-state order**: moods → circuits → master → unknown, and "no fact" stays `None` rather
  than becoming off (`ctl-lt-004…007`, `test_master_axis_decides_only_when_no_circuit_level_is_known`).
* **0 % is honoured and spelled `off`.** `command_set_position(0)` never sends the bare `0`,
  which the documented under-min clamp can raise back to `min` (**LC-G.14-1**, `ctl-lt-009`);
  and `percent_to_position(0, …)` returns `0.0` instead of rescaling into the dead band.
* **The scale is the block's own** (`min`/`max` streamed as states); an unusable pair passes
  the percent through unrescaled rather than inventing a range.
* **Kelvin keys** fall back `TWMin → minKelvin → 2700` and `TWMax → maxKelvin → 6500`, always
  in that order, and the block's own range is never widened by the clamp.
* **Presence** is allowed only when bits 0 **and** 1 are both set; a missing or unreadable mask
  is not allowed (`ctl-lt-030`).
* **Circuit level map**: `Dimmer → position`, `ColorPickerV2 → color`, `Switch → active` read as
  100 %/0 % rather than 1/0, and any other type is no level at all (`ctl-lt-008`).
* **Scene lists**: an array of names is numbered from one in the order given, a mapping keeps
  its keys, and a negative scene number refuses instead of reaching the wire (the transport
  would hear `Code 200` for a command that did nothing).
* **`masterValue`/`masterColor` are optional** and an unresolvable reference is *no master*, not
  a partial one (**LC-A.9-1** / O LC-A.9-1). Consequence worth confirming: a project that points
  a master reference *at* one of its circuits drops that circuit from `circuit_controls` and
  exposes it through `master_control`/`master_color_control`; the synthetic house does exactly
  this with its `AI2` picker, and the docstring says so.
* **Inputs**: digital `"0"` is off (the historical mis-read is a defect, not a requirement);
  analog has no generic `-1` marker; TextInput escapes exactly `% / ? #` with `%` first
  (**LC-A.9-5**, `ctl-in-008`); Radio routes id `0` to `reset` and refuses an id the block does
  not offer (`ctl-in-007`); the InfoOnly kind table is data, most specific phrase first, and
  every unknown phrase is *no kind* (**LC-A.9-6**).

## Integration smoke

Not run in this lane, and not because it was skipped: `aioloxone.testing.server.FakeMiniserver`
is an interface stub here — `__init__` raises
`NotImplementedError('lane stub: implementation absent by design (WP-H.2)')` — so no
fake-server round trip is possible in this tree. The closest smoke that *is* possible here runs
the typed view end to end without a transport: `parse_structure(load_synthetic_house())` gives
`LightControllerV2`, `Dimmer`, `ColorPickerV2` and `LightsceneRGB` instances, resolves their
master and circuit sub-controls, and reads their commands back as wire segments
(`tests/controls/test_lighting_structure.py`, 37 tests). What remains for the orchestrator is
the session-level round trip against `FakeMiniserver` and the `ha-loxone-miniserver` consumption
check, once WP-H ships the fake.

## Open items

1. **Provenance gate and `interface_check` pending** — their scripts are absent from this
   checkout, so the binding verdict is the orchestrator's. Commands to run are quoted above.
2. **`_shared.format_wire_number`** is the single interface addition; rationale and the
   mechanical fallback are in the interface section.
3. **`tests/controls/__pycache__` tracked by `5dfe1ac`** — awaiting the owner's ruling
   (rewrite the lane-local unpushed commits, or untrack with a follow-up commit). Caused by
   this checkout having no `.gitignore`; subsequent commits used explicit paths only.
4. **Repo-wide red is not this lane**: `mypy`, `check_coverage.py`, `prek run --all-files` and
   the repo-wide pytest run are red on sibling modules and on meta tests that read repository
   files this checkout lacks. Fixing them belongs to the lanes that own those files.
5. **No new live check** is requested: every `[I]` decision cites an LC entry that already
   exists in `LIVE-CHECKS.md`.

## Reproducing the lane result

```bash
cd /Users/alexandergeeraerts/r3-lanes/controls-lighting
export PYTHONPATH=src
uv run --no-sync pytest tests/controls --no-cov -q                     # 321 passed
uv run --no-sync pytest tests/controls/test_lighting.py \
    tests/controls/test_lighting_classes.py \
    tests/controls/test_lighting_structure.py \
    tests/controls/test_inputs.py \
    --cov=aioloxone.controls --cov-report=term-missing -q               # 291 passed, 100 % on the four modules
uv run --no-sync ruff check src/aioloxone/controls/{lighting,inputs,_shared,__init__}.py tests/controls
uv run --no-sync ruff format --check src/aioloxone/controls/{lighting,inputs,_shared,__init__}.py tests/controls
uv run --no-sync python scripts/check_coverage.py                       # 100.00 % on the four lane rows
```

`uv sync --locked --no-install-project` was used for the dev dependencies; a plain
`uv sync --locked` fails in this offline checkout while building the project itself, which is
why `PYTHONPATH=src` and `uv run --no-sync` appear in every command and why
`tests/protocol/test_no_io_imports.py` (an installed-distribution test) fails here.
