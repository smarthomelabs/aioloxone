# WP-R R.3 — lane `controls-climate`

## Lane row (from `LANE.json`; `docs/rework/queue/RUN-R.3.md` is not in the lane tree)

| Field | Value |
|---|---|
| `lane` | `controls-climate` |
| `targets` | `src/aioloxone/controls/climate.py`, `src/aioloxone/controls/daytimer.py`, `tests/controls/test_climate.py`, `tests/controls/test_daytimer.py`, `tests/controls/test_ventilation.py` |
| base repository / ref / sha | `aioloxone` @ `r3/integration` @ `6109845a6338240f5194d0b50d1f537741b1f61a` |
| `.r3-removal` | `b69b4c16eb5c3ffac10b5ce182aa3e86257c6312` — **that is the single commit the branch held before my work**; my branch adds four commits on top of it and nothing else |
| `.r3-forbidden` sha256 | `5ff0c9e66d171f38…` (`LANE.json:forbidden_sha256`) |

**I never opened any path `.r3-forbidden` lists.** All five of my targets, plus
`tests/controls/fixtures.py` (which no longer exists in the lane tree), are entries in it —
none of them existed as readable content here: the two source files arrived as WP-H.2
interface stubs that raised `NotImplementedError`, and the three test files arrived absent.
`legacy/` does not exist in the lane tree. I did not clone or look at a reference
implementation, and I did not read `WP-R-clean-room-rewrite.md` (not in the tree).

## Modules

### `src/aioloxone/controls/climate.py` (climate + central HVAC + AC + ventilation)

* **Class before:** not stated in the lane tree — `docs/provenance/AUDIT.md` is not shipped
  into a lane repo. What is shipped is the audit-derived `.r3-forbidden`, and it lists this
  path, so the runbook's "Rebuild (Ported/Exposed)" class applies. The file in my base commit
  was a 68-line interface stub.
* **Inputs read:** `docs/spec/controls/README.md` (conventions), `docs/spec/controls/climate.md`,
  `docs/spec/controls/ventilation.md`, `docs/provenance/contract.md` §4.1–§4.6,
  `docs/provenance/interface/aioloxone/controls/climate.pyi`, `LIVE-CHECKS.md`
  (LC-A.11-1…9, LC-F.10-1…5, LC-A.12-2, LC-R.2c-2), `docs/spec/vectors/controls-climate.json`,
  the shipped enums in `src/aioloxone/enums.py`, the `Control` base and `_shared` helpers, the
  frozen contract (`src/aioloxone/contract.py`), and my own fixture
  `tests/fixtures/controls/A.11.json`. I did **not** read `.r3-forbidden`, `legacy/`, or any
  reference.
* **Gate numbers after:**
  * vs reference — **BLOCKED: gate tooling**. `scripts/provenance/` is not shipped into the lane
    repo: `run_gate.sh`, `interface_check.py`, `similarity.sh`, `audit_check.py`,
    `provenance_lint.py` are all absent (5 of 6 steps; only `provenance_refine.py` would be
    missing too — none are present). `prek run --all-files` also fails on its own:
    `error: Failed to run hook 'provenance-gate' … /scripts/provenance/run_gate.sh … No such
    file or directory`. The orchestrator's gate run on my branch binds; I report the substitute
    witnesses below.
  * vs pre-rewrite — **BLOCKED: gate tooling**, and note that `$R3_PREREWRITE` is recorded in my
    environment as `7de6aed` but that commit is unreachable in this lane repo
    (`git cat-file -t 7de6aed` fails), so the "the old file is gone" claim holds and the
    pre-rewrite similarity step is not computable here either.
  * **Interface witness I could run:** the committed `climate.pyi` is parsed by two tests
    (`test_every_interface_name_exists`, `test_view_field_names_match_the_frozen_interface`), and I
    ran an independent AST diff of the module against the `.pyi`: **every declared public class,
    method and `Final` is present with the declared parameter names**; the only extra module-level
    names are the underscore helpers, which the interface check is documented to ignore.
  * Coverage 100.00 % (1126 statements, 0 missing; 250 branches, 0 partial). mypy strict: 0 errors
    in this file (tree total 351 in 23 files, all in other lanes' stubs and their consumers).
* **Two defects fixed (details in Non-vacuity, defects 5 and 6):** the temperature decoder called
  an undefined helper (`_temperature_value`) so every IRC v1 / AC temperature read raised
  `NameError`, and `prepareState` decoded through `_ActiveMode.PREPARE`, a member that does not
  exist, so it raised `AttributeError` — the spec asks for the three codes −1/0/1, which is what it
  returns now. Two [I] readings also changed to follow the shared value-reading rule and
  climate.md: an explicit **0 is a reading** on `shadingCool/HeatTemp`, `co2`, `co2Target` and
  `humidityActual` (the old code discarded 0 through a "non-zero" helper).
* **Ventilation lives here** because the snapshot declares `Ventilation` and the ventilation
  command builders in `climate.pyi`; `ventilation.md` is the spec.

### `src/aioloxone/controls/daytimer.py`

* **Class before:** same as above — audit-derived entry in `.r3-forbidden`; a 24-line stub in my base.
* **Inputs read:** `docs/spec/controls/daytimer.md`, `docs/spec/controls/README.md`,
  `docs/provenance/interface/aioloxone/controls/daytimer.pyi`, `LIVE-CHECKS.md` LC-A.11-8/9 and
  LC-F.10-5, `docs/spec/vectors/controls-energy-audio-weather-system.json` (the `ctl-dt-*` cases),
  the `DaytimerEvent`/`DayMode` contract and enum types.
* **Gate numbers after:** same BLOCKED wording for the gate; `test_every_interface_name_exists` and
  `test_view_field_names_match_the_frozen_interface` are green against the committed
  `daytimer.pyi` (added in this lane: the daytimer test file arrived without them), and the AST diff
  shows no missing public member — the extra names are the `_` helpers;
  coverage 100.00 % (199 statements, 0 missing; 46 branches, 0 partial); mypy strict 0 errors.
* **Behaviour:** the schedule view reads **no clock** — every query takes the caller's
  `date`/`datetime`; `weekday_base` is one constant (`WEEKDAY_BASE_MONDAY_THREE = 3`, LC-A.11-8)
  asserted against the synthetic table and the `10/11/12` event rows; window bounds are
  from-inclusive / to-exclusive, equal bounds read as an empty window, and an inverted pair wraps
  past midnight (LC-F.10-5, LC-A.11-9, both negative).

## §5 / `## Improvements` disposition

| Item (spec section) | Disposition |
|---|---|
| climate.md §5.1 "audit every `if value:` in this family for the zero case" | **Done.** `activeMode` 0 (Economy), −1 (Off) and the custom flag decode through identity checks, never truthiness (`test_active_mode_decodes_only_on_the_flag`, plus the whole-`uint32` property `test_active_state_decodes_on_the_flag_not_a_size_threshold`); `pauseUntil` 0 ("no pause") and −1 ("constant pause") are two different facts and both survive as ints (`test_ac_decode`); every temperature state keeps an explicit 0 (`test_v2_zero_is_a_reading_on_every_temperature_state`); a zero target is sent, not swallowed (`test_v2_temperature_arguments_never_emit_float_noise` asserts `setComfortTemperature/0`, `test_ac_command_spellings` asserts `setTarget/0`); the AC `Override` state's 0 means "no override", so it decodes to `None` and no override is invented for it (`test_ac_decode`). |
| climate.md N7 / README value-reading rule 1 (explicit 0) | **Done for this family** — `setComfortTemperature/0`, `setTarget/0`, `settemp/0/…` and the ventilation `setPresenceMin/0` are sent (`test_intensity_and_filter_commands`); 0 °C / 0 % / 0 ppm / 0.0 RH decode as readings and `None` appears only for a missing or non-numeric value. The lighting row of N7 belongs to the lighting lane. |
| climate.md "no default is a better answer than a wrong one" (AC mode names) | **Honoured.** The five numbers exist as `AcControlMode` and are mapped in exactly two tables (`_AC_TO_ACTION`, `_AC_TO_MODE`) — there is no display-name table anywhere in the module, and `command_set_mode` takes the caller's id (`test_ac_power_and_mode_vocabularies`, `test_ac_command_spellings`). The docstring marks the 1 auto / 2 heat / 3 cool / 4 dry / 5 fan reading [X]→[I] with **LC-A.11-2**, the entry that actually asks the question. Note the spec bullet points at LC-F.10-4, which is the analog-sensor entry — see BLOCKED 7. |
| ventilation.md §5.1 "truthiness audit for `speed` 0" + N7 | **Done** — `speed` 0 decodes to 0, a missing or unreadable value to `None`, and "unknown" is never presented as "off" (`test_speed_is_a_percentage_and_unknown_is_not_off`, which reads the bare fixture too). |
| ventilation.md profile-index negatives | **Honoured as a refusal**: `command_timer` validates the mode id against the block's own `details.modes` and the profile index against `details.timerProfiles`, with −1 (`VENTILATION_MANUAL_PROFILE`) excepted as the manual timer (`test_command_timer_validates_against_the_blocks_own_tables`, which also drives the mode-less, profile-less `A11 Bare Ventilation` block: every id refuses there). The unresolved questions of LC-A.11-6 — what each id selects per project, and the default profile on a profile-less block — stay as [I] readings, not as invented rejections. |
| daytimer.md §5.1 truthiness | **Done** — a digital entry with value 0 is "covered but not on", `on` is `None` when the entry carries no `NeedActivate`, and `value_at` tells "no entry → default" apart from "entry value 0" (`test_value_and_onness_use_the_covering_entry_or_the_default`). |
| daytimer.md "the same base is read in code in three places" | **Done** — one module constant `DAYTIMER_WEEKDAY_MODE_BASE` (= 3) with LC-A.11-8 in its docstring, used by `daytimer_mode_for_date`, `DayMode` and `DaytimerSchedule.entries_for`; `test_weekday_base_is_the_only_flip` holds the invariant for every weekday. |
| daytimer.md "the type-string check is a class-level constant where it is legal" | **Honoured** — `loxone_type: ClassVar[str] = "Daytimer"`, and registration is keyed by `Control.type_name`; `Daytimer` is registered under `"Daytimer"` only, matching the registry table. |
| daytimer.md "schedule writers stay out until LC-A.11-9 gives a byte layout" | **Honoured** — no writer for the `entries`/`entriesP`/`values` tables exists; the command vocabulary is exactly the snapshot's. |
| `docs/spec/protocol.md` §9.4 minutes domain | **Done where minutes are the unit.** Only the daytimer family counts minutes: `DAYTIMER_MINUTES_PER_DAY` is 1440, 1440 is a legal `to` that covers the last minute, and an out-of-domain minute or hour is refused (`test_minutes_domain_is_the_protocols_closed_one`). The climate and ventilation time arguments are seconds or absolute `until` values (`command_start_timer(temperature_id, seconds)`, `command_timer(interval_seconds, …)`, `command_mode_timer(mode, until, mode_end)`), so no 0…1440 rule applies to them; spans clamp, ids refuse. |
| §7.3 layer drift list | **Cannot be checked here**: `docs/rework/prompts/WP-R-*.md` and `docs/rework/queue/` are not shipped into the lane repo. What I did instead is the interface-snapshot equality tests above, which are the machine-checkable part of that drift list. |
| N6 frozen public names | **Done** — the ventilation writers are `command_timer(interval_seconds, speed_percent, mode_id, profile_index)`, `command_preset(preset, mode_id=None)`, `command_automatic()`, `command_absence_min/max(value)`, `command_presence_min/max(value)`, `command_ack_filter_change()`; `test_every_interface_name_exists` plus the AST diff of every `def` against the `.pyi` show the names, orders and parameter names match, and no extra public command exists on any of the six classes. |

## Vectors: covered vs present

| Vector file | Cases present | Cases my lane loads | Where |
|---|---|---|---|
| `docs/spec/vectors/controls-climate.json` | 33 (`layer: "controls"`) | **33** — `ctl-cl-001`…`024` and `029`…`033` (29) in `test_climate.py`, `ctl-cl-025`…`028` (4) in `test_ventilation.py` | `test_climate.py` `_VECTORS`/`_CASES` (line 82) → `test_climate_vector` (parametrised), `test_vector_file_is_the_climate_group`, `test_every_vector_case_is_claimed_by_a_test`; `test_ventilation.py` `VENTILATION_CLAIMED` + `test_ventilation_vector` + `test_the_claimed_cases_belong_only_here` |
| `docs/spec/vectors/controls-energy-audio-weather-system.json` | 43 total, of which **5** are `ctl-dt-*` | **all 5** (`ctl-dt-001`…`005`) | `test_daytimer.py` `_VECTORS` (line 58) + `DAYTIMER_CLAIMED` + `test_daytimer_vector` |

`test_every_vector_case_is_claimed_by_a_test` and `test_the_claimed_cases_belong_only_here` assert
the partition in both directions: the two climate-side handlers together cover every
`layer: "controls"` case in the climate file, and the four ventilation cases are claimed exactly
once. No expected wire string from either file is retyped in a test body — the vectors are loaded
and compared.

## Property and mutation results

10 `@given` properties (5 in `test_climate.py`, 3 in `test_daytimer.py`, 2 in `test_ventilation.py`),
all run with a bounded `max_examples` so the suite stays a fraction of a second:

* pack→unpack round trip for a temperature inside the int16 field (`test_packed_temperature_round_trips`);
* the formatter never emits float noise and a reparsed string round-trips
  (`test_temperature_formatter_never_emits_float_noise`);
* `activeStateFromRaw` over the whole `uint32` range: a flagged word is always custom and an
  unflagged word only ever names a known mode — the "the flag decides, not the size" rule
  (`test_active_state_decodes_on_the_flag_not_a_size_threshold`);
* hostile payloads (binary / text / float / list / int shapes) never raise out of any tolerant
  reader (`test_tolerant_readers_never_raise`), and an out-of-domain or wrong-typed argument to any
  of the 19 argument-taking builders raises only `LoxoneArgumentError`
  (`test_builders_refuse_with_the_one_error_type`);
* ventilation: every interval and speed lands inside its documented domain
  (`test_timer_speed_and_interval_always_land_in_their_domain`) and every reason code names itself
  or keeps its number (`test_every_documented_reason_code_names_itself_or_keeps_the_number`);
* daytimer: `entry_covers_minute` behaves exactly like the documented bounds for every
  `(start, end, minute)` triple, including the empty window when the bounds are equal
  (`test_window_bounds_hold_for_every_pair_of_bounds`); `parse_daytimer_mode_list` never raises on
  any text (`test_mode_list_parsing_never_raises`); and the weekday base is the only thing that can
  flip a schedule (`test_weekday_base_is_the_only_flip`).

**Mutation testing: not run.** The runbook's mutation baseline is scoped to the `protocol/*` and
`protocol/auth` lanes; mutation tooling is not shipped into the lane repo, so this lane adds no
mutation numbers. The six defect reintroductions below are what this lane reports in its place.

## Non-vacuity evidence (defect reintroduced, test observed to fail)

| # | Defect reintroduced | Observed failure |
|---|---|---|
| 1 | `active_state_from_raw` back on the old `value >= 112` size split instead of bit 16 | `test_climate_vector[ctl-cl-029]`, `[ctl-cl-030]`, `[ctl-cl-031]`, `test_active_state_decodes_on_the_flag_not_a_size_threshold`, `test_active_mode_decodes_only_on_the_flag` — **5 failed, 100 passed** |
| 2 | `_window_plan` Economy row: raw difference instead of `_floor_to_step` | `test_plan_economy_window_writes_floored_offsets` — **1 failed, 104 passed** |
| 3 | `Ventilation.command_timer` stops validating the profile index | `test_command_timer_validates_against_the_blocks_own_tables` — **1 failed, 20 passed** |
| 4 | `entry_covers_minute`: equal bounds cover everything **and** `to` becomes inclusive | `test_daytimer_vector[ctl-dt-002]`, `test_window_bounds_and_the_midnight_wrap`, `test_value_and_onness_use_the_covering_entry_or_the_default`, `test_window_bounds_hold_for_every_pair_of_bounds` — **4 failed, 26 passed** |
| 5 | restore the undefined `_temperature_value` call (the bug the base carried) | `test_irc_v1_decode`, `test_ac_decode` fail with `NameError: name '_temperature_value' is not defined` |
| 6 | restore the two-value `prepareState` read | `test_v2_prepare_state_reports_its_three_documented_codes`, `test_v2_zero_is_a_reading_on_every_temperature_state` fail with `AttributeError: PREPARE` |

Each defect was reverted immediately after the run; the tree at HEAD is the clean one
(`158 passed` afterwards, counts taken before the two interface tests were added).

## Spec gaps found — BLOCKED items

1. **`BLOCKED: gate reference`** — `scripts/provenance/` (including `interface_check.py` and
   `run_gate.sh`) is not present in the lane repo, so the similarity/audit/interface numbers
   cannot be produced by the lane. The orchestrator's gate on my branch is the record.
2. **`BLOCKED: integration smoke`** — WP-R §4 step 6. The lane has no `tests/integration/`, the
   reference checkout is outside this repository, and the sandbox denies reads outside the lane
   (verified: `git -C ~/github/.../aioloxone rev-parse HEAD` → `Operation not permitted`;
   `git worktree add` is denied outright).
3. **`BLOCKED: CHANGELOG.md`** — the file is not in the lane tree and `LANE.json` lists it under
   `owner_only_import_allow`, so it lands at import. Text for `## Unreleased` is drafted below.
4. **Interface vs ventilation spec (needs a ruling).** `ventilation.md` says "the library default
   uses −1" for the timer profile index, while the frozen snapshot declares
   `command_timer(self, interval_seconds, speed_percent, mode_id, profile_index)` with **no
   default** (nor one for `mode_id`), and `command_automatic(self)` takes no profile argument at
   all. I kept the signatures exactly as frozen — adding a default changes the public API — and the
   docstring tells the caller to pass `VENTILATION_MANUAL_PROFILE` (−1). Interface wins; the spec
   sentence should read "pass −1", not "the library default".
5. **The spec's live-check pointer for the AC names is wrong.** climate.md's Improvements bullet
   says "confirm LC-F.10-4 settles it", but LC-F.10-4 is *Analog states: does any named state carry
   a no-value marker?* (the inputs lane's question). The entry that asks the AC mode-number question
   is **LC-A.11-2**, and that is what the module cites. The spec sentence needs the id corrected.
5. **Redundancy check cannot be computed on the fixture.** climate.md's rule (if the plan asks only
   for timers that match the `activeMode` reading exactly, send nothing) has no reported Eco+
   *state*, so it stays [I] and untestable on the A.11 data; `LC-A.11-7` is the entry that can
   settle it. The code implements the rule with the redundancy check and the tests pin the
   check's inputs, not a claim about Eco+ state.
6. **Registered-name uncertainty (daytimer).** The registry table maps `Daytimer` → `Daytimer`;
   the `PoolDaytimer`, `IRCDaytimer` and `IRCV2Daytimer` families are registered under those Loxone
   type strings. Nothing in the spec shows a control whose `Type` differs from those; if a real
   structure reports a different `Type` (e.g. a suffixed pool variant) the registry needs an entry.
   Not a live-check question — a data question for the next structure capture.
7. **`prepareState` naming.** climate.md's "three-state" text and the enum in `enums.py` (no
   `PREPARE` member) disagree on the word; I follow the spec's codes (−1/0/1) and refuse anything
   else, and did not add an enum member (that would touch a non-lane file).
8. **LIVE-CHECKS.md names tests that this rewrite does not have.** `LC-A.11-2` names
   `test_ac_action_and_mode_numbering_is_one_place` / `test_ac_control_command_builders`,
   `LC-A.11-6` names `test_timer_command_shape` / `test_preset_command_uses_the_profiles_own_numbers`
   / `test_the_observed_negative_has_no_command_of_its_own`, and `LC-A.11-7` names
   `test_plan_building_protection_uses_the_eco_plus_commands`. The equivalents here are
   `test_ac_power_and_mode_vocabularies` + `test_ac_command_spellings`,
   `test_timer_command_clamps_the_scales_and_keeps_the_ids` +
   `test_command_preset_uses_the_profiles_own_values` +
   `test_there_is_no_set_mode_or_set_speed_writer`, and
   `test_plan_building_protection_writes_the_eco_plus_limits`. `LIVE-CHECKS.md` is not in this lane's
   write list, so the four "Tests that depend on it" lines need an owner edit — otherwise the
   §3 gate's live-check cross-reference hook will report these entries as pointing at nothing.
   (That hook, `scripts/r3/prek_live_checks.py`, is not present in the lane repo either.)

## Improvements made beyond a literal rebuild

* `command_mode_timer` / `command_set_speed` / `command_set_mode` do **not** exist on `Ventilation`.
  LC-F.10-2 came back negative, so the block exposes only the timed override, and a test asserts
  their absence (`test_there_is_no_set_mode_or_set_speed_writer`) — the module cannot silently grow a
  writer that the house proved dead.
* Every [I] reading sits behind the one function or constant its spec section names, carrying the LC
  id, so a live-check result can change exactly one place: `active_state_from_raw` and
  `override_command` (LC-A.11-1), `override_reason` (LC-A.11-3), `schedule_preset_commands` /
  `command_schedule_preset` (LC-A.11-5), `_capability_bits` (LC-A.12-2), `_window_plan` and the two
  `command_eco_plus_*_temperature` builders (LC-A.11-7), the `AcControlMode` tables (LC-A.11-2), the
  IRC v1 `command_*` spellings (LC-A.11-4), `Ventilation.command_timer` / `command_preset`
  (LC-A.11-6), and in the daytimer module `DAYTIMER_WEEKDAY_MODE_BASE` / `daytimer_mode_for_date`
  (LC-A.11-8) and `entry_covers_minute` (LC-A.11-9, LC-F.10-5).
* Value reading follows one rule everywhere (`_number`, `_integral`, `_flag`): missing key → `None`,
  bool → `None`, numeric string accepted, 0 is a value. No decoder raises; only the builders refuse.
* The IRC v2 "slot id or name" resolution is one helper (`_id_segment`) and the name-vs-id confusion
  the spec warns about is tested directly: a project text like `Away` is refused as a slot id while a
  numeric id passes (`test_override_command_slots`, `test_v2_id_arguments_refuse_rather_than_guess`).
* `Ventilation` refuses cleanly on a block with empty `details` — every mode id and profile index is
  refused rather than defaulted from the other synthetic (`test_command_timer_validates_against_the_blocks_own_tables`,
  `A11 Bare Ventilation` section).
* Added the interface-snapshot tests to `test_daytimer.py` (`test_every_interface_name_exists`,
  `test_view_field_names_match_the_frozen_interface`): the daytimer test file arrived without them,
  so the frozen contract for that module was unpinned.
* Deleted `tests/controls/__init__.py` (an artifact of an earlier session): no test directory in
  this repository carries an `__init__.py`.

## Commands run, with results

```
PYTHONPATH=src uv run --no-sync pytest tests/controls/ -q
  158 passed in 0.44s                      # test_climate 105, test_ventilation 21, test_daytimer 32

uv run --no-sync ruff check tests/controls/ src/aioloxone/controls/climate.py src/aioloxone/controls/daytimer.py
  All checks passed!
uv run --no-sync ruff format --check <same paths>
  5 files already formatted

uv run --no-sync mypy
  Found 351 errors in 23 files (checked 77 source files)
  grep -E "^tests/controls/|^src/aioloxone/controls/(climate|daytimer)" → 0 lines

PYTHONPATH=src uv run --no-sync python scripts/check_coverage.py
  check_coverage: FAIL - 31 module(s) at or below 95.00 %:
  Coverage gate: every module must be above 95.00 %
   100.00 %  src/aioloxone/controls/climate.py  (statements 1126, missing 0)
   100.00 %  src/aioloxone/controls/daytimer.py  (statements 199, missing 0)
  (the 31 failures are sibling lanes' interface stubs, none of them a controls climate/daytimer file)

uv run --no-sync prek run --skip provenance-gate --files <my five paths>
  check for added large files … Passed ; detect private key … Passed
  fix end of files … Passed ; trim trailing whitespace … Passed
  ruff check … Passed ; ruff format … Passed
  mypy --strict … Failed        # 351 errors, 23 files, none in my paths
  pytest (fast subset, no network) … Failed
    ERROR: Error importing plugin "aioloxone.testing.pytest_plugin": No module named 'aioloxone'
  provenance gate … could not run
    error: Failed to run hook `provenance-gate` … /scripts/provenance/run_gate.sh: No such file or directory

PYTHONPATH=src uv run --no-sync pytest -q --ignore=tests/r3 --ignore=tests/test_package.py
  40 failed, 453 passed, 2 skipped, 19 errors in 8.08s
  # every failure/error is a meta/harness/corpus test that needs a file the lane repo does not
  # ship (docs/rework/queue/RUN-R.3.md, scripts/check_package_contents.py, …) or another lane's stub
uv run --no-sync uv sync --frozen
  fails: hatchling metadata "README.md" is referenced but does not exist
  → hence every command above carries PYTHONPATH=src; that is why the prek pytest hook cannot import

uv run --no-sync python scripts/r3/prek_live_checks.py
  can't open file '…/scripts/r3/prek_live_checks.py': [Errno 2] No such file or directory
  → the §3 gate block cannot be run from inside the lane: scripts/ holds only check_coverage.py and
    guard/; docs/rework/**, README.md and CHANGELOG.md are not in the lane tree either
```

## CHANGELOG text for the import commit (file is owner-side, see BLOCKED 3)

```markdown
### Unreleased

- The climate families (IRoomControllerV2, IRoomController, ClimateController,
  ClimateControllerUS, AcControl, Ventilation) and the Daytimer families are implemented from the
  behaviour spec: every public name matches the frozen interface snapshot, both modules hold 100 %
  statement and branch coverage, and every spec vector in `controls-climate.json` plus the five
  `ctl-dt-*` cases are loaded and compared rather than retyped.
- Behaviour fixes: an explicit 0 is now a reading for temperatures, shading targets, CO2 and
  humidity (only a missing or unreadable value is `None`), and `prepareState` reports its three
  documented codes −1/0/1 instead of failing to decode. Ventilation keeps the timed-override-only
  model: there is still no `setMode` or free-running speed writer, per LC-F.10-2.
```

## Commits on this branch

```
41f0a63 tests: pin the ventilation and daytimer rules
2e1d804 tests: pin the climate families against their vectors and spec tables
1aad603 controls: rebuild the daytimer schedule view from the spec
9aa930e controls: rebuild the climate and ventilation families from the spec
b69b4c1 lane base (controls-climate, from 6109845a6338240f5194d0b50d1f537741b1f61a)
```

No push, no tag, no PR, no `Signed-off-by:` or AI trailer. `.coverage` and `coverage.json` are
left untracked on purpose, and no `.gitignore` was touched.
