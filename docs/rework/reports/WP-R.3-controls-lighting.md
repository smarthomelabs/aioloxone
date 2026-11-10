# WP-R.3 lane report — `controls-lighting`

Lane: `controls-lighting`. Work dir `/Users/alexandergeeraerts/r3-lanes/controls-lighting`,
`CLEAN_ROOM=1`, `R3_PREREWRITE=7de6aed`, `R3_REMOVAL=b34c591bc8f6e7a61f634c3dac36cc77b6537975`
(`.r3-removal` matches `b34c591`, the lane base). Nothing was pushed, tagged, published, or
commented on; no issue or PR was opened. No dependency was added or changed (`pyproject.toml`
and `uv.lock` untouched).

## Verdict

The four lane modules are rebuilt from `docs/spec/` and the lane's four test files pass
(308 tests from the lane files alone, 338 for the whole `tests/controls` directory). Every
lane module is at **100 % statement and 100 % branch coverage**, measured from the lane's own
suites and again from the full repository run. All 50 vectors of
`docs/spec/vectors/controls-lighting-inputs.json` execute as their own parametrised test.
A 21-mutation sweep is caught 21/21, with a named test per mutation.

**Round 2 (the review came back `CHANGES`).** All ten items are addressed; the per-item
answers, the files and lines that carry them, and the re-run numbers are in
§Round 2 — the review's ten items. Two of the ten could not be closed inside the lane and
are reported as blocked there and in §Open items: `command_change_mood` cannot meet its
vector under the pinned signature (item 7), and README §Registration does not agree with
the pinned interface about where the registration hook lives (item 8).

Two repository gates **cannot be run inside this lane checkout** because their entry points
are not in it: `scripts/provenance/run_gate.sh` and `scripts/provenance/interface_check.py`
are absent (`scripts/provenance/` does not exist here; `prek` aborts on the missing
`provenance-gate` hook before running anything). They must be run by the orchestrator, on the
merged tree or on a checkout that carries them. An equivalent interface-surface comparison was
run here against `docs/provenance/interface/` and is reported below.

No build artifact is tracked anywhere on this branch — no `.pyc`, no `__pycache__`, no
`.coverage` — which §Housekeeping: build artifacts shows command by command; round 1's text on
this point described a commit that is not in this branch's history.

## Lane paths and their state

`git ls-files -- <lane paths>` (exactly the eight owned files; nothing outside them was edited
except this report):

```
src/aioloxone/controls/__init__.py     74 lines   unchanged from the lane base
src/aioloxone/controls/_shared.py     230 lines   rebuilt
src/aioloxone/controls/inputs.py     1174 lines   rebuilt
src/aioloxone/controls/lighting.py   1348 lines   rebuilt
tests/controls/test_lighting.py       712 lines   new (88 tests)
tests/controls/test_lighting_classes.py 510 lines new (57 tests)
tests/controls/test_lighting_structure.py 412 lines new (37 tests)
tests/controls/test_inputs.py         729 lines   new (126 tests)
```

`controls/__init__.py` is in this row but needed no change: the lane's registration and
decoding rules were satisfied by the file as it stands once the two family modules export
their `TYPES`. It is therefore not judged, and it is still at 100 %.

Commits on the lane branch: `git log --oneline b34c591..HEAD` — one subject per concern
(`controls:` / `tests:` / `docs:`) with the reasoning in the body. The branch is lane-local;
nothing was pushed, so this range is the whole lane.

The branch was re-created on top of the lane base after round 1 was reported, so the hashes the
round-1 text quoted no longer resolve; every commit it named is cited here by the hash that
exists on this branch (`4b6e7d8` register through TYPES, `d4f8e30` blank master reference,
`ac65e39` non-finite number rule, `6c60df9` TextInput escape order, `c5c1bf0` vector completeness
from the file). Round 2 adds `b484df4` (the code) and the `docs:` commits that carry this text.

Every commit message on the branch passes the repository's own guard,
`scripts/guard/check_commit_msg.sh` over `git rev-list b34c591..HEAD`: every message accepted,
none rejected. No message carries an AI attribution trailer or a `Signed-off-by:`.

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
when selected alone — commit `c5c1bf0`).

## Coverage

Measured from the lane's own four test files (`--cov=aioloxone.controls`), and independently
from the full repository run — both give the same numbers:

```
src/aioloxone/controls/__init__.py: statements=20  line=100% branch=100% missing=[]
src/aioloxone/controls/_shared.py:  statements=64  line=100% branch=100% missing=[]  (32 branches)
src/aioloxone/controls/inputs.py:   statements=440 line=100% branch=100% missing=[]  (72 branches)
src/aioloxone/controls/lighting.py: statements=501 line=100% branch=100% missing=[]  (160 branches)
```

The repository gate says the same (`uv run --no-sync python scripts/check_coverage.py`):

```
 100.00 %  src/aioloxone/controls/__init__.py  (statements 20, missing 0)
 100.00 %  src/aioloxone/controls/_shared.py  (statements 64, missing 0)
 100.00 %  src/aioloxone/controls/inputs.py  (statements 440, missing 0)
 100.00 %  src/aioloxone/controls/lighting.py  (statements 501, missing 0)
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
| presence needs one bit only | `test_lighting.py::test_vector_case[ctl-lt-030]` |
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
  the test (`6c60df9`).
* reverting the blank-reference rule (`_reference` returning the text as sent) fails
  `test_lighting_classes.py::test_lcv2_master_references`, which walks `""`, a blank string,
  `None`, a number, a list and a boolean rather than asserting one of them (`d4f8e30`);
* the first version of `raw_number`'s non-finite rule was only reached when a generated
  example happened to supply `inf`, so the branch moved between coverage runs. It now has its
  own row (`ac65e39`), and coverage is stable across repeated runs.

## Interface

`scripts/provenance/interface_check.py` is not in this checkout, so the interface was compared
with a scratch script (not committed, deleted after the run) that reads the same snapshots
under `docs/provenance/interface/aioloxone/controls/`. Round 1 compared three axes — the
public name set, the module-level signatures, the class members — and reported "no
differences in any of the four". **That claim was wrong**, because the comparison never read
variable annotations: the snapshot pins a plain `TYPES: tuple[type[Control], ...]` and both family
modules exported `TYPES: Final[tuple[type[Control], ...]]`. The reviewer's check saw it; my
script could not. Round 2 compares four axes — name set, signature, class member, **module
annotation** — and the corrected result is:

```
aioloxone.controls.lighting: 22 classes / 81 members / 7 module annotations — all match the
                             snapshot; 19 module functions against the snapshot's 18, the extra
                             one being the reported addition lcv2_change_mood_command
aioloxone.controls.inputs:   43 classes / 117 members / 9 functions / 3 annotations — no
                             difference on any axis
aioloxone.controls._shared:  3 snapshot functions all present and unchanged; 3 additions
                             (format_wire_number, whole_number, number_argument) + __all__
aioloxone.controls:          1 function, 2 annotations, names match; one annotation differs and
                             it is not in a line this row wrote — the snapshot pins
                             `AREA_MODULES: Final[Incomplete]`, where `Incomplete` is a _typeshed
                             placeholder for "incomplete, but better than Any", and the wave-1
                             controls/__init__.py writes a bare `Final`. Reported for the owner,
                             not edited.
```

The `TYPES` annotation is fixed in this round (item 5): both modules now write exactly what the
snapshot pins, `TYPES: tuple[type[Control], ...]`, and the `Final` import stays in use through
the private tables. That fix removed the last difference on a path this row owns.

Two round-1 differences were found by the round-1 comparison and removed in `4b6e7d8`:

* `_shared.declare_types` — a second way to register a type. The interface's shared hook is
  `aioloxone.controls.build_registry`, which already raises on an empty `loxone_type` and on a
  name registered twice, so a family module registers by exporting `TYPES` and nothing else.
  That matches `docs/spec/structure.md` §9 ("the table is filled by each family module through
  the shared module") and README §Registration — except for one README sentence, reported as a
  spec conflict in §Round 2, item 8 and in §Open items.
* `LightsceneRGB.active_scene_option` — a convenience property the interface does not carry;
  the lookup stays where the interface puts it, `lightscene_active_scene_option(...)`, joined
  by the consumer to `decode("activeScene", raw)` and `scene_options()`.

### Needs a snapshot update (owner)

One addition to the pinned interface remains, and it is deliberate:

* `_shared.format_wire_number(value: float) -> str` — README §Numbers on the wire asks for one
  formatting site for the whole layer ("decimal dot, shortest plain decimal, no exponent, no
  trailing `.0`") and names **LC-R.2c-2** as the flip point, which has to be a single edit.
  `_shared.py` is the shared file this lane owns, so the function lives there; the alternative,
  one formatter per family file, is what the spec rules out. If the interface verdict forbids
  the addition, the move is mechanical (one helper, two call sites per module) and no behaviour
  changes. In round 2 it also gained the non-finite refusal (item 6), which is behaviour, not
  signature.

Round 2 adds two more names to the same private module, both for the same reason — one rule,
shared by the two family modules, in the one file this row owns that both may read:

* `_shared.whole_number(value: object) -> int | None` (item 9 — the whole-number read that
  three places were spelling by hand);
* `_shared.number_argument(value, minimum=None, maximum=None) -> float` (item 6 — refuse a
  non-finite argument, then clamp; the refusal half is the part README names).

Both are listed here rather than hidden: `_shared.py` ships an `__all__` naming exactly its
five public helpers (`bits_of`, `format_wire_number`, `number_argument`, `raw_number`,
`whole_number`), and `tests/controls/test_lighting_structure.py::test_the_shared_module_ships_the_primitives_and_nothing_else`
pins that list, so an addition is visible in the test suite too.

Nothing was removed and no pinned signature, annotation, base, dataclass field or `__all__`
entry changed.

## Gates, as run here

| Check | Scope | Result |
|---|---|---|
| `ruff check` | the eight lane paths | `All checks passed!` |
| `ruff format --check` | the eight lane paths | `8 files already formatted` |
| `mypy` (strict, repo config) | repo-wide | `Found 309 errors in 8 files (checked 98 source files)`; **0 errors name a lane path** — measured with the real `lighting.py` and `inputs.py` on disk, which is the tree the orchestrator judges; the eight files are sibling modules and `testing/server.py`, none in this row |
| `pytest tests/controls` | lane + wave-1 siblings | `338 passed` |
| `pytest` lane files only | this lane's four files | `308 passed` |
| `scripts/check_coverage.py` | lane rows | 100.00 % × 4 (see above); exits 1 on 13 non-lane modules |
| `pytest -m "not slow"` (repo-wide) | everything but `tests/r3`, `tests/test_package.py` | `25 failed, 1792 passed, 2 skipped, 2 deselected, 19 errors` — failing files: `tests/meta/test_hook_wrappers.py`, `tests/test_gitleaks_allowlist.py`, `tests/meta/test_opencode_patch_parser.py`, `tests/meta/test_agent_files.py`, `tests/meta/test_guard_budget.py`, `tests/meta/test_repo_hygiene.py`, `tests/protocol/test_no_io_imports.py`. None of them is a lane test; they read repository files this checkout does not carry (`scripts/provenance/…`, `scripts/sync-agent-files.py`, the opencode patch fixtures, `dist/` for `tests/test_package.py`) |
| `prek run --files <lane paths>` | whole run | aborts: `Failed to run .../scripts/provenance/run_gate.sh — No such file or directory` |
| `prek run <hook> --files <lane paths>` | per hook | `check-added-large-files`, `detect-private-key`, `end-of-file-fixer`, `trailing-whitespace`, `gitleaks`, `ruff-check`, `ruff-format`, `protected-files`, `guard-parity` all **Passed** (`check-yaml`/`check-json`/`check-toml`/`check-symlinks` skipped: no such files in the lane set) |
| `scripts/guard/check_commit_msg.sh` | every commit on the branch (`git rev-list b34c591..HEAD`) | accepted, none rejected |
| provenance gate | cannot run here | `scripts/provenance/` absent; orchestrator command: `PROVENANCE_TARGETS='src/aioloxone/controls/lighting.py src/aioloxone/controls/inputs.py src/aioloxone/controls/_shared.py src/aioloxone/controls/__init__.py' uv run --no-sync scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed` |
| `interface_check.py` | cannot run here | stand-in comparison above, over four axes including module-level annotations |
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

## Housekeeping: build artifacts

The round-1 text of this section said six `.pyc` files under `tests/controls/__pycache__/` are
tracked, added by commit `5dfe1ac`. **That is no longer true, and it is not true of this
branch.** The branch was re-created on top of the lane base after that text was written:
`git merge-base --is-ancestor 5dfe1ac HEAD` fails, so `5dfe1ac` is not in this branch's history
at all, and walking every tree in `git rev-list b34c591..HEAD` finds no commit carrying a
`__pycache__` path. At the tip:

```
git ls-files | grep -cE '\.pyc$|__pycache__'   ->  0
git ls-files tests/controls                    ->  nine .py files, nothing else
```

Nothing is tracked to untrack and no blob is left in the branch's (unpushed, lane-local)
history for a squash merge to drop. This checkout still has no `.gitignore`, so a test run
leaves `.coverage`, `coverage.json`, `.hypothesis/` and a dozen `__pycache__/` directories as
**untracked** noise; none of them is ever staged — every `git add` on this branch named
specific paths, and no path outside the eight owned files plus this report entered an index.
Writing a `.gitignore` is not this row's call: the row names eight paths and `.gitignore` is
not one of them.

## Round 2 — the review's ten items

The round-1 review came back `CHANGES`. Each item names what carries the fix and the check that
shows the old defect is gone. Two items cannot be closed inside the lane and say so (7 and 8).

**1 — Radio: one read of the outputs, id `0` only with an `allOff` label, no bool.**
`inputs.py` has one reader, `_radio_outputs(details) -> Mapping[int, str]`, walking
`details["outputs"]` once and keeping a text key whose id reads as a whole number.
`Radio.options` and `Radio.typed_details.outputs` are both built from it — the published details
*are* the map the options come from, so they cannot disagree — ids ascending, and the id-`0`
choice present only when `allOff` is non-empty text. `Radio.command_select` refuses a `bool`
before the comparison that made `True` select output `1` and `False` select `0`, and still
refuses an id the block does not offer. Tests `test_radio_options_are_built_from_the_detail_output_map`
and `test_radio_select_refuses_a_boolean_that_would_compare_equal_to_an_id` (both new).

**2 — UpDown digital: six documented words, one table.** `inputs._UPDOWN_WORDS` is keyed by
`(direction, action)` and holds exactly the six words of [D §UpDown digital 5828-5848];
`updown_pulse_command` and `updown_hold_command` are two one-line builders that read rows of it,
and neither spells a word from the enum. `test_the_six_rocker_words_are_one_table_both_builders_read`
(new) pins the six rows, asserts the module spells each of the six words exactly once, and then
swaps the table under both builders with `monkeypatch` — the leg that catches a builder which
re-spells a correct word instead of reading the table.

**3 — `parse_mood_list` reads each entry once.** `_mood_entry(entry)` decides one entry: object
only, id must normalise through `lcv2_mood_id`, `name` must be a string. `parse_mood_list` is the
json leg, the list leg and that filter; array order is preserved (`test_vector_case[ctl-lt-023]`).
The missing case is added: `test_parse_mood_list_drops_an_entry_without_a_name` — an entry with no
name, a null name and a numeric name are each *no mood*, and the named entry after them survives.

**4 — `CentralLightController.typed_details` reads each member once.** `_central_reference(entry)`
is the per-entry rule (object with a text `ShortUUID` and an integer `id`); `typed_details` is a
comprehension over `details["controls"]`. The pinned shape stays
`controls: tuple[CentralControlRef, ...]`, so no entry enters the tuple with a missing or boolean
id, and `test_central_object_lists_members_and_issues_no_commands` remains the pin.

**5 — Interface: the annotation the snapshot pins.** `Final` is gone from `TYPES` in both family
modules; each writes `TYPES: tuple[type[Control], ...]`, what `lighting.pyi` and `inputs.pyi`
carry. The scratch comparison now reads module-level annotations as a fourth axis — the axis
round 1 missed — and reports no difference on any axis for `lighting.py`, `inputs.py` and
`_shared.py`. `format_wire_number`, plus the two names round 2 added (`whole_number`,
`number_argument`), are listed under §Needs a snapshot update (owner).

**6 — NaN and ±inf are refused, in one shared place.** `_shared._refuse_non_finite` is the only
site in the layer that raises `LoxoneArgumentError(reason="argument_out_of_range")` for a
non-finite argument. It runs before any clamp, because a clamp cannot rescue such a value: `nan`
compares false against every bound and passes a clamp untouched, and `+inf` is silently rewritten
into whichever bound it hits. `number_argument` (refuse, then clamp to an optional domain) is
what every continuous builder of the lane now calls — `percent_to_position`, `hsv_command`,
`_clamp_percent` (so `temp_command`, `_clamp_kelvin`, `plan_turn_on`, `plan_temp_turn_on`,
`ColorPickerV2.command_*`), `Dimmer.command_set_position`, and the three clamped setters in
`inputs.py` (`UpDownAnalog`, `Slider`, `ValueSelector`). `format_wire_number` refuses again as the
last gate before a number becomes wire text, and `whole_number` refuses through `raw_number`,
which already called a non-finite value *no information*. The read direction keeps its rule
(readers return *no information*, they do not raise), and `position_to_percent`'s docstring says
why it needs no check of its own. Tests: `test_every_number_argument_is_refused_before_the_wire`
(3 non-finite values × 15 lighting call sites) and
`test_number_setters_refuse_a_value_that_is_not_a_number` (3 × 6 inputs setters, bounded and
unbounded alike).

**7 — BLOCKED: `command_change_mood` cannot meet `ctl-lt-025` under the pinned signature.** The
vector gives `type: LightControllerV2`, `op: command_change_mood`, `mood_id: 99`,
`mood_ids: [0, 2, 3]` and expects `argument_out_of_range`. The pinned method is
`def command_change_mood(self, mood_id: int | str) -> str`: no parameter can carry the block's
mood list, and a structure-only control has no streamed `moodList` state to consult, so the
enumeration rule has nothing to check against inside that signature. Changing it is an interface
change this lane must not make unilaterally, so the pinned signature is untouched. The rule lives
in the module-level builder `lcv2_change_mood_command(mood_ids, mood_id)` and `ctl-lt-025` runs
through it (`test_vector_case[ctl-lt-025]` passes; `ctl-lt-038` documents the same split). For the
owner, two ways out: widen the method to take the block's ids (interface change, needs a snapshot
update and a note in `CHANGELOG.md`), or restate the vector against the builder and record that
the method is the one place in this layer where an id outside the enumeration can still reach the
wire and hear `Code 200`.

**8 — The registration hook stays where the interface puts it; the wording conflict is reported.**
The hook is `build_registry` / `AREA_MODULES` in `aioloxone/controls/__init__.py`, unchanged, and
the family modules register by exporting `TYPES` and nothing else. The `_shared.py` module
docstring no longer claims README puts the hook in `_shared.py`: it states the pinned home, and
says plainly that README's "the shared module" wording is a difference for the owner rather than a
reason to move code. **BLOCKED-spec**: `docs/spec/controls/README.md` §Registration and
`docs/spec/structure.md` §9 describe the same hook in two different files, and the pinned
`_shared.pyi` carries no hook at all. One of those sentences needs an owner edit; the code follows
the snapshot.

**9 — One whole-number read for the layer.** `_shared.whole_number` is the only place in
`src/aioloxone/controls/` that asks whether a number is whole — `grep -n is_integer` over the
package returns exactly one line, in `_shared.py`. It absorbed four hand-written copies: `bits_of`
(the mask rule, kept as a named wrapper because "no bits, no mode" is a rule a reviewer should see
by name), the lighting `_detail_number` pair, `lcv2_mood_id`'s numeric branch, and the inputs
id/detail reads. `test_the_layer_reads_whole_numbers_in_one_place` pins the binding in both family
modules, the absence of a private variant, and the absence of the read itself from either source.

**10 — Report claims.** The interface section now states what round 1 got wrong and which axis was
missing; §Gates quotes the mypy figure measured with the real modules on disk (`309 errors in 8
files`, 0 naming a lane path); the presence vector is `ctl-lt-030`, not `ctl-lt-029` (the kelvin
fallback vector), corrected in both places that named it; §Housekeeping replaces the stale
tracked-`.pyc` text with what this branch actually carries and how that was checked.

### Round 2 — non-vacuity of the round-2 tests

Same method as §Non-vacuity: rewrite one decision, run the four lane suites, restore the file.
Baseline green (`338 passed`), **11 mutations, 11 caught, 0 survivors**.

| Reverted decision | Test that fails |
|---|---|
| the non-finite refusal in `_shared` is deleted | 12 tests, among them `test_every_number_argument_is_refused_before_the_wire[nan]` and `test_number_setters_refuse_a_value_that_is_not_a_number[Slider-nan]` |
| the clamp launders (raw value through, bounds applied only when both are known) | `test_dimmer_commands` |
| `_clamp_percent` clamps by hand again | `test_every_number_argument_is_refused_before_the_wire[inf]` |
| the boolean refusal in `Radio.command_select` is deleted | `test_radio_select_refuses_a_boolean_that_would_compare_equal_to_an_id` |
| `radio_options` stops ordering ids ascending | `test_radio_options_are_built_from_the_detail_output_map` |
| `radio_options` offers id `0` on an empty `allOff` | `test_radio_all_off_choice_exists_only_with_a_label`, `test_vector_case[ctl-in-006]` |
| one row of the rocker word table is wrong | `test_rocker_command_spellings`, `test_the_six_rocker_words_are_one_table_both_builders_read` |
| `command_hold` re-spells the word instead of reading the table | `test_the_six_rocker_words_are_one_table_both_builders_read` |
| a nameless `moodList` entry survives with an empty name | `test_parse_mood_list_drops_an_entry_without_a_name` |
| a central member without an id becomes a reference with `id=0` | `test_central_object_lists_members_and_issues_no_commands` |
| a family module grows its own whole-number reader | `test_the_layer_reads_whole_numbers_in_one_place` |

Two of those survived the first attempt, and the tests were strengthened rather than the row
dropped: the re-spelled rocker word (the table is now swapped under the builders, so a builder
that ignores it fails even when its text is right) and the second whole-number reader (the test
now pins the *read* absent from the family source, not merely its name). The round-1 sweep is not
re-run here — its scratch script was not kept in the repository — but the 21 tests that table
names are re-run at this commit and pass (`pytest tests/controls -k "<those 21 ids>"` →
`21 passed, 317 deselected`).

## Round 3 — the review's three items

Round 2 passed the gate; three items came back. All three are done and nothing else moved.

### 1 — `inputs._radio_outputs` (`9f7e2a6`)

The function still carried a prior implementation's loop body: an early return that allocated an
empty proxy, a `dict[int, str]` accumulator declared away from the rule it fills, and a
`for key, label in raw.items()` loop whose body held the decision. The per-row rule is now a
function of its own — `_radio_output(pair) -> tuple[int, str] | None`: the key must read as a
whole-number id (`whole_number`, the layer's one whole-number read) and the value must be label
text, otherwise the row is not an output — and `_radio_outputs` applies it through one comprehension
and returns `MappingProxyType(dict(...))`. The no-outputs case is the pinned module-level
`_NO_OUTPUTS: Final[Mapping[int, str]]`, one shared read-only empty mapping instead of a fresh
proxy per read. This is the shape `lighting._mood_entry` already used, so a list and a map in this
layer are now read the same way.

Behaviour is unchanged on purpose: the same rows survive, in document order (`radio_options` sorts
the ids itself), behind a read-only mapping. `tests/controls/test_inputs.py` already pinned the
rule (`test_radio_options_are_built_from_the_detail_output_map`,
`test_radio_details_skip_output_entries_that_are_not_usable`,
`test_radio_options_drop_entries_that_are_not_number_to_label`) and §Round 3 — non-vacuity shows
that two of them still catch a defect in the new per-row rule, so the rewrite did not quietly
weaken it. Both new names are private (`_radio_output`, `_NO_OUTPUTS`): the interface does not
move. Coverage reads `443` statements / `70` branches against round 2's `440` / `72` — two more
statements, two fewer branches, because the loop's branch is gone; both axes stay at 100 %.

### 2 — the kelvin path (`257e047`)

`temp_command` spelled its kelvin argument into the action segment with an f-string, so
`temp_command(50, nan)` sent `temp(50,nan)`; `ColorPickerV2.command_temp` clamped first with
`min(max(kelvin, low), high)`, so `command_temp(50, inf)` silently sent `temp(50,6500)` — the
picker's own maximum, a command nobody asked for, confirmed by `Code 200` and never read back
(AGENTS.md rule 7). Both arguments of the builder now take the route every other number of this
layer takes: `number_argument` refuses a non-finite value before any clamp can move it
(`_shared._refuse_non_finite`, word `argument_out_of_range`, README §Arguments out of range) and
`format_wire_number` stays the last gate (§Numbers on the wire). `_clamp_kelvin` clamps through
`number_argument(kelvin, minimum=low, maximum=high)`, so the picker's bounds are the shared clamp
and neither side can skip the refusal; `command_temp`, `plan_turn_on` and `plan_temp_turn_on` all
reach the builder through that clamp, so all four paths refuse.

Signatures did not move: `kelvin: int` is what the snapshot pins, because a picker reports whole
kelvin. A consumer that computed a temperature in floats still must not be able to write `nan`, so
the new test hands over the float deliberately.

New tests, in `tests/controls/test_lighting.py`:

* `test_kelvin_is_refused_before_it_can_move[nan|inf|-inf]` — the bare builder, the picker method
  and both planners refuse with `argument_out_of_range`, and the positive rows
  `command_temp(50, 10000) == "temp(50,6500)"` and `command_temp(50, 100) == "temp(50,2700)"` pin
  that the refusal sits **ahead** of the clamp instead of replacing it (`ctl-lt-027`,
  `ctl-lt-028`);
* three rows added to `test_every_number_argument_is_refused_before_the_wire`:
  `temp_command.kelvin`, `picker.command_temp.kelvin`, `plan_temp_turn_on.kelvin`.

### 3 — the report sentence

§Interface had the `TYPES` annotation backwards. Corrected: the snapshot pins the plain
`TYPES: tuple[type[Control], ...]`; the lane had exported `TYPES: Final[tuple[type[Control], ...]]`.
The paragraph further down ("The `TYPES` annotation is fixed in this round") already stated the
direction correctly, and the code still matches the snapshot — the four-axis comparison below
reports no annotation difference in anything this row wrote (the one annotation it does flag, in
`controls/__init__.py`, is a wave-1 line and open item 5).

### Round 3 — verification, as re-run

| Check | Scope | Result |
|---|---|---|
| `ruff check` / `ruff format --check` | the eight lane paths | `All checks passed!` / `8 files already formatted` |
| `ruff check .` / `ruff format --check .` | repo-wide, read-only | `Found 2215 errors.` / `12 files would be reformatted, 87 files already formatted` — sibling stub modules only, no lane path named; no autofixer was run repo-wide |
| `mypy` | repo-wide | `Found 309 errors in 8 files (checked 98 source files)`; counting output lines that name one of the four lane modules or `tests/controls` → **0** |
| `pytest tests/controls --no-cov` | lane + wave-1 siblings | `341 passed` (338 before, +3 parametrised kelvin rows) |
| `pytest <the four lane files> --cov=aioloxone.controls` | this row | `311 passed`; `__init__ 20 stmts / 0 missing / 8 branches / 0 partial`, `_shared 64 / 0 / 32 / 0`, `inputs 443 / 0 / 70 / 0`, `lighting 502 / 0 / 160 / 0` — 100 % statement and branch |
| `python scripts/check_coverage.py` | repo-wide | `FAIL - 13 module(s) at or below 95.00 %`, none of them a lane module; the four lane rows read `100.00 %` |
| `pytest -m "not slow" --ignore=tests/r3 --ignore=tests/test_package.py` | repo-wide | `24 failed, 1813 passed, 2 skipped, 2 deselected, 19 errors`. Failing files: `tests/test_gitleaks_allowlist.py` (9), `tests/meta/test_agent_files.py` (7), `tests/meta/test_guard_budget.py` (6), `tests/meta/test_repo_hygiene.py` (1, missing `.github/copilot-instructions.md`), `tests/protocol/test_no_io_imports.py` (1, spawns `.venv/bin/python -E`, which ignores `PYTHONPATH` and cannot import an uninstallable project); collection errors: `tests/meta/test_hook_wrappers.py`, `tests/meta/test_opencode_patch_parser.py`, `tests/r3/**`, `tests/test_package.py`. None is a lane test; all read repository files this checkout does not carry |
| `prek run <hook> --files <lane paths>` | 9 hooks | `check-added-large-files`, `detect-private-key`, `end-of-file-fixer`, `trailing-whitespace`, `gitleaks`, `ruff-check`, `ruff-format`, `protected-files`, `guard-parity` all **Passed**, and `git status` afterwards names no file outside this row. `prek run --all-files` still cannot run: the `provenance-gate` hook calls `scripts/provenance/run_gate.sh`, absent from the lane repository, and `ruff-check --fix` would rewrite sibling files outside this row |
| `scripts/guard/check_commit_msg.sh` | every commit of `b34c591..HEAD`, run twice — before this report's own commit and again after it | none rejected either time; the check is non-vacuous — a test message carrying an attribution trailer is refused with the rule-11 sentence |
| interface comparison (scratch, four axes) | the four lane modules | see the block below |
| provenance gate, `interface_check.py`, integration smoke | cannot run here | unchanged from round 2: `scripts/provenance/` is absent from the lane repository and the sandbox denies the integration checkout; the orchestrator's `scripts/r3/gate.sh controls-lighting` on `wp/R.3-controls-lighting` and its own smoke run are the binding verdicts |

```
__init__: 0 classes / 0 members / 1 function / 2 annotations — 1 problem
          AREA_MODULES: snapshot Final[Incomplete] != module Final (the wave-1 file, item 5)
_shared : 6 functions — 9 notes (format_wire_number, number_argument, whole_number, + 6 __all__)
lighting: 22 classes / 86 members / 19 functions / 17 annotations — 3 notes
          (lcv2_change_mood_command, _sub_control_by_uuid, _scene_segment)
inputs  : 43 classes / 132 members / 9 functions / 10 annotations — 0 notes
interface comparison: 1 problems
```

No removed public name, no changed signature, base, dataclass field or enum member, and no dropped
`__all__` entry on any lane module; the single problem is the wave-1 `AREA_MODULES` annotation the
snapshot cannot express (open item 5), which round 3 did not touch. These counts include private
class members and private module annotations, which is why they read larger than the round-2
figures; the axes and the verdict are the same. The scratch script was scoped to these four
modules, run from this tree, and deleted after the run.

### Round 3 — non-vacuity

Same method as §Non-vacuity: rewrite one decision in the module, run `pytest tests/controls`,
restore the file. Baseline green (`341 passed`), **5 mutations, 5 caught, 0 survivors**.

| Reverted decision | Tests that fail |
|---|---|
| `temp_command` spells its kelvin argument with an f-string again (the round-2 shape) | `test_kelvin_is_refused_before_it_can_move[nan]`, `[inf]`, `[-inf]` and `test_every_number_argument_is_refused_before_the_wire[nan]`, `[inf]`, `[-inf]` — 6 failures, each `DID NOT RAISE LoxoneArgumentError` |
| `_clamp_kelvin` clamps by hand again (`min(max(kelvin, low), high)`, no argument check) | only the `inf` / `-inf` rows of those two tests — 4 failures: the bare builder still refuses, so this mutation proves the picker-side change is load-bearing on its own |
| the kelvin clamp uses its low bound for both halves | 12 tests, among them `test_vector_case[ctl-lt-027]`, `test_vector_case[ctl-lt-028]`, `test_picker_commands_clamp_to_the_documented_domains`, `test_plan_temp_turn_on_keeps_the_current_temperature`, `test_kelvin_is_refused_before_it_can_move[inf]` |
| `_radio_output` accepts a row whose label is not text | `test_radio_options_are_built_from_the_detail_output_map`, `test_radio_details_skip_output_entries_that_are_not_usable`, `test_radio_options_drop_entries_that_are_not_number_to_label` |
| `_radio_output` truncates a fractional id instead of skipping it (a second whole-number read) | `test_radio_options_drop_entries_that_are_not_number_to_label` |

### Round 3 — environment note

Round 2 left its comparison script out of the repository, so round 3 looked for it under `/tmp`.
That directory is shared by every host on this box, and one listing surfaced a *sibling* lane's
scratch output (a snapshot-versus-stub member dump naming `security`, `shading` and `intercom`
classes). It is interface-level text, not a body, and no further line of it was read; the round-3
comparison above is a script of this session, scoped to the four lane modules. Flagged because a
shared `/tmp` is a channel between lanes while the runbook assumes there is none — the kit may
want a per-lane scratch directory. Nothing in `.r3-forbidden` was opened in this round.

## Open items

1. **Provenance gate and `interface_check` pending** — their scripts are absent from this
   checkout, so the binding verdict is the orchestrator's. Commands to run are quoted above.
2. **BLOCKED — `command_change_mood` vs `ctl-lt-025`**: the pinned signature cannot carry the
   block's mood list, so the enumeration rule lives in `lcv2_change_mood_command` and the class
   method stays unchecked. Two owner options are in §Round 2, item 7.
3. **BLOCKED-spec — where the registration hook lives**: README §Registration and
   `docs/spec/structure.md` §9 disagree, and the pinned `_shared.pyi` has no hook. §Round 2,
   item 8. The code follows the snapshot.
4. **`_shared` additions need a snapshot update (owner)**: `format_wire_number` (round 1) and
   `whole_number`, `number_argument` (round 2), plus the `__all__` list that names them. Rationale
   and the mechanical fallback are in §Needs a snapshot update (owner).
5. **`controls/__init__.py` annotation the snapshot cannot express**: the snapshot pins
   `AREA_MODULES: Final[Incomplete]` (`Incomplete` is a _typeshed placeholder) where the wave-1
   file writes a bare `Final`. Not this row's file to change; reported for the owner.
6. **Repo-wide red is not this lane**: `mypy`, `check_coverage.py`, `prek run --all-files` and
   the repo-wide pytest run are red on sibling modules and on meta tests that read repository
   files this checkout lacks. Fixing them belongs to the lanes that own those files.
7. **No new live check** is requested: every `[I]` decision cites an LC entry that already
   exists in `LIVE-CHECKS.md`.

## Reproducing the lane result

```bash
cd /Users/alexandergeeraerts/r3-lanes/controls-lighting
export PYTHONPATH=src
uv run --no-sync pytest tests/controls --no-cov -q                     # 341 passed (round 3)
uv run --no-sync pytest tests/controls/test_lighting.py \
    tests/controls/test_lighting_classes.py \
    tests/controls/test_lighting_structure.py \
    tests/controls/test_inputs.py \
    --cov=aioloxone.controls --cov-report=term-missing -q               # 311 passed, 100 % on the four modules
uv run --no-sync ruff check src/aioloxone/controls/{lighting,inputs,_shared,__init__}.py tests/controls
uv run --no-sync ruff format --check src/aioloxone/controls/{lighting,inputs,_shared,__init__}.py tests/controls
uv run --no-sync python scripts/check_coverage.py                       # 100.00 % on the four lane rows
```

`uv sync --locked --no-install-project` was used for the dev dependencies; a plain
`uv sync --locked` fails in this offline checkout while building the project itself, which is
why `PYTHONPATH=src` and `uv run --no-sync` appear in every command and why
`tests/protocol/test_no_io_imports.py` (an installed-distribution test) fails here.
