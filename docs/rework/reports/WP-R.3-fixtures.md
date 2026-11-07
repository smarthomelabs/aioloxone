# WP-R R.3 — lane `fixtures` (wave 0) report

Lane repository: `~/r3-lanes/fixtures`, branch `wp/R.3-fixtures`.
Lane base commit (`.r3-removal`): `f9de45562125547b9060519e9f7c985cbf0f85e2` (`f9de455`, "lane base (fixtures, from bf31da72…)").
Dispatch pin: `R3_PREREWRITE=7de6aed`. `.r3-forbidden` sha256 `a62e42fd29396a99aee97883113cf77f69f3c842119280eff5d27c8e3a5649f4`, equal to `$R3_FORBIDDEN_SHA256` and to `LANE.json → forbidden_sha256`.

**The branch holds exactly the lane base commit plus my own work**: `f9de455` (lane base — the only commit that repository ever had, and its only root commit) → `6e22545` (house + helper) → `4dc83b3` (mapping test) → this report. `git diff --stat f9de455 HEAD` is the three row files plus this report, insertions only, no deletions, and no path outside the row except the report the runbook asks for under `docs/rework/reports/`.

## 1. What this lane owns and what it rebuilt

Row (RUN-R.3 wave 0, `fixtures`): `tests/controls/fixtures.py`, `tests/controls/test_structure_mapping.py`, `tests/fixtures/structure/fork-synthetic.json`.

| Path | AUDIT class before | Now |
|---|---|---|
| `tests/fixtures/structure/fork-synthetic.json` | Ported | gone from the lane tree before I started (WP-H.2 deleted every `.r3-forbidden` path when it built this repository); replaced by `tests/fixtures/structure/synthetic-house.json` |
| `tests/controls/fixtures.py` | Exposed | re-authored with a fresh API (`tests/controls/fixtures.py`) |
| `tests/controls/test_structure_mapping.py` | Exposed | re-authored from the spec (`tests/controls/test_structure_mapping.py`) |

`git rm` of the old fixture was **not possible and not needed**: `git ls-files -- tests/fixtures/structure` returns `edge-cases.json`, `flat-subcontrols.json`, `minimal.json`, `sections.json` and my new `synthetic-house.json` — `fork-synthetic.json` is not tracked here, so there was nothing to delete and nothing to read.

**I did not open any file that `.r3-forbidden` lists.** The three row paths and every sibling lane's path were absent from the worktree, so a read was physically impossible; `git ls-files` / `find` / `git grep -l` produced *names only*, which is how the "repoint every user" list was obtained. Two disclosure items, because they are reads I attempted or performed:

* I ran `head -3 tests/corpus/tables-text-alignment/meta.json` **as a guard probe** (that path is in `.r3-forbidden` and exists in the shared checkout). In this worktree it is absent, so the command returned `No such file or directory`. No content of any forbidden path entered this session.
* `tests/fixtures/structure/{edge-cases,flat-subcontrols,minimal,sections}.json` are tracked and not forbidden, but `tests/fixtures/**` is **not** on the WP-R §3 read allow-list, so I did not open them either — including `sections.json`, which `docs/spec/structure.md` SR-3.10 cites as the kit's own `weatherTypeTexts` shape. My house is therefore independent of every kit fixture; the spec tables alone authorised it.

Inputs read: `AGENTS.md`; `docs/spec/structure.md` (§1, §3 incl. the SR-3.10 key tables, §4, §5, §6, §7, §9, Improvements); `docs/spec/controls/README.md` and the family files `lighting`, `inputs`, `shading`, `energy`, `climate`, `ventilation`, `audio`, `access-security`, `intercom` (their state/detail tables and the "Registered name" lines); `docs/spec/vectors/cfmt-render.json` and `structure-units.json` (loaded, never retyped); `docs/provenance/interface/README.md` and the `.pyi` list; `LANE.json`, `.r3-forbidden`, `.r3-removal`, `pyproject.toml`, `.pre-commit-config.yaml`, `scripts/guard/*` (as configuration, to prove the guards); `LIVE-CHECKS.md` (only the two entries I cite: `LC-R.2b-3`, `LC-R.2b-7`). No PDF, no RE note, no `lxcommunicator`, no `docs/rework/**` (absent from this repository), nothing under any other checkout.

## 2. Step 0 — preflight (all lines re-runnable)

| line | result |
|---|---|
| `CLEAN_ROOM`, `R3_REMOVAL`, `R3_PREREWRITE`, `R3_FORBIDDEN_SHA256` in env | `1`, `f9de4556…`, `7de6aed`, set |
| `git rev-parse HEAD` == `$R3_REMOVAL`, `git rev-list --count HEAD` | matched `f9de455`, count 1 (before my work) |
| `shasum -a 256 .r3-forbidden` == `$R3_FORBIDDEN_SHA256` | `PREFLIGHT forbidden-hash: OK` |
| guard armed | `printf '{"tool_name":"Bash","tool_input":{"command":"cat legacy/aioloxone/protocol/auth.py"}}' \| CLEAN_ROOM=1 ./scripts/guard/hook.sh guard_bash.sh` → `BLOCKED by _policy.py: Clean-room run…`, hook exit 2 |
| OS sandbox denies the reference root | `ls "$HOME/github"` → `Operation not permitted` |

Two preflight findings that shape every number below (both are lane-tree conditions, not lane work):

* **The project guard hooks are not wired into this harness.** `CLEAN_ROOM=1 ./scripts/guard/hook.sh guard_bash.sh` denies correctly when called directly, but `git log -n 3 -- legacy/` — a command the policy must deny — executed in-session (printing nothing, `legacy/` is not tracked here). Pi does not load `.claude/settings.json` hooks. So the sandbox plus my own discipline were the enforcement; the guard was never the thing standing between me and a forbidden body, and I treated it as absent.
* **When the guard does run in this sandbox it fails closed on ordinary commands.** Feeding it `head -20 tests/r3/test_dispatch.py | grep -n import` returned `guard error in mode clean-room: PermissionError: [Errno 1] Operation not permitted: '/Users/alexandergeeraerts/github'; the guard fails closed (WP-G.3)`, because `_policy.py` enumerates sibling checkouts to judge `tests/` paths and the sandbox denies the parent. One command in this session vanished behind exactly that (`(no output)`), which is why I re-ran it rather than trusting it.

## 3. Environment findings: the lane loop cannot be run as written

Every line of the runbook §Gate block was attempted. `uv.lock` is **byte-unchanged** throughout: `63f752171f39b3d00843c8a7f689dc3672abb665f262fb5e4a27d2d554672dc8` before my first command and after my last (`uv sync --locked` cannot re-lock, and I never edited `pyproject.toml`).

| gate line | outcome in this lane |
|---|---|
| `uv run --no-sync ruff check .` | `Found 3851 errors.` **at the lane base commit** (the WP-H.2 stub bodies). With my work: `Found 3851 errors.` — my files add **0**. `ruff check tests/controls` → `All checks passed!`, and `prek run ruff-check --files <my two files>` → `Passed` |
| `uv run --no-sync ruff format --check .` | `32 files would be reformatted` at base; `32 files would be reformatted, 42 files already formatted` with my work — none of mine. `ruff format --check tests/controls` → `2 files already formatted` |
| `uv run --no-sync mypy` | `Found 563 errors in 27 files (checked 71 source files)` at base; `… (checked 73 source files)` with mine — my two files contribute **0** errors (`mypy 2>&1 \| grep -c '^tests/controls'` → `0`) |
| `uv run --no-sync pytest` | base: `Interrupted: 11 errors during collection` (0 tests run). With `--continue-on-collection-errors`: base `56 failed, 111 passed, 1 skipped, 58 errors`; mine `56 failed, 141 passed, 1 skipped, 58 errors`. **Exactly +30 passing, no new failure**; `grep -c 'tests/controls'` over the `FAILED`/`ERROR` list → `0` |
| `uv run --no-sync python scripts/check_coverage.py` | `check_coverage: FAIL - 36 module(s) at or below 95.00 %` — all 36 are other lanes' stubs at 0 % (`src/aioloxone/structure/*.py`, `controls/*.py`, …). My row contains no `src/` module, so this gate is not this lane's to move |
| `uv run --no-sync prek run --all-files` | **cannot run here**: `error: Failed to run hook end-of-file-fixer — failed to open file LANE.json: Permission denied (os error 13)`. `LANE.json`, `.r3-forbidden`, `.r3-removal` are sealed `0444` by dispatch, and a formatting hook wants to rewrite them; I did not chmod a lane control file. Running the rest: `check-toml`, `check-symlinks`, `check-added-large-files`, `detect-private-key`, `Detect hardcoded secrets` (gitleaks), `protected files`, `guard parity` all **Passed**; `provenance-gate` aborts (`No such file or directory: scripts/provenance/run_gate.sh`), `agent-files` aborts (`scripts/sync-agent-files.py` absent), `agent-files-test` and `pytest-fast` abort (`No module named 'aioloxone'`), `mypy` fails with the 563 stub errors |
| `git ls-files -- <lane paths>` | `tests/controls/fixtures.py`, `tests/controls/test_structure_mapping.py`, `tests/fixtures/structure/synthetic-house.json` |
| `PROVENANCE_TARGETS='…' uv run --no-sync scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed` | **not runnable in a lane repository**: `error: Failed to spawn: scripts/provenance/run_gate.sh — No such file or directory`. WP-H.2's allow-list keeps `scripts/provenance/` out of the tree under judgment, so there are no gate summary lines to paste verbatim. `run_gate.sh --help` cannot be printed either. The binding verdict is the orchestrator's `scripts/r3/gate.sh fixtures` on the imported branch |
| `uv run --no-sync python scripts/provenance/interface_check.py <lane src paths>` | same absence (`can't open file '…/scripts/provenance/interface_check.py'`). **And the argument set is empty by construction**: this row is tests-only, it rebuilds no `src/` module, so there is no public interface for this lane to drift from — `interface_check.py` has nothing to judge, and nothing in `docs/provenance/interface/` changed in my branch |

Two more blockers of the same kind, both pre-existing:

* **The lane repository cannot be installed.** `uv sync --locked` dies with `OSError: Readme file does not exist: README.md` — `pyproject.toml` builds with hatchling and `README.md` is not in the lane tree. So the project is never importable and `uv run --no-sync pytest` fails on `Error importing plugin "aioloxone.testing.pytest_plugin": No module named 'aioloxone'` (the root `conftest.py` registers that plugin). Workaround I used, and the only one available without touching the tree: `uv sync --locked --no-install-project` for the dev dependencies, then `PYTHONPATH=src uv run --no-sync python -m pytest …` for every pytest/mypy line above. I did not create `README.md`: a new tracked path outside the row is a gate refusal, and the shared checkout has it.
* **`hypothesis` and `pytest-benchmark` are present and used** (dev group, patch 09): `hypothesis` 6.x, `pytest-benchmark` 5.x, no dependency added, no `uv add`/`pip install`/`uv lock`.

## 4. Step 1 — interface

No removal commit exists to verify (WP-H.2 built this repository without the bodies; `HEAD` *is* `$R3_REMOVAL`, its only commit). The committed interface under `docs/provenance/interface/` is the binding one; `interface_snapshot.py --check` is not a lane command and was not run here — that is the orchestrator's checklist step and its blocking gate. This lane changes no interface: it adds no `src/` file and touches no `.pyi`.

## 5. What I authored

### `tests/fixtures/structure/synthetic-house.json` (771 lines, 25,463 B)

Authored only from `docs/spec/structure.md`, and generated through the builder below (see the reproducibility claim in §5.3), so the file is the builder's output and not hand-typed data.

* **§3.10 floor, in full**: top-level `lastModified`; `msInfo` with `tempUnit` 0 and `miniserverType` 2; `globalStates` with `sunrise`/`sunset` and every other documented name **plus** the undocumented `operatingMode`, `hasInternet`, `plannedTasks` (SR-1.3 tolerance); `rooms`; `cats`; `controls` carrying, inside them, a plain control with `states`, an `NfcCodeTouch`, a control with `restrictions`, a parent with a **nested** `subControls` object and a **flat `<parent>/<suffix>` sibling key**; `operatingModes`, `messageCenter` and `weatherServer` join as the floor says they should once a §3.5/§3.6/§3.7 or `structure-index` vector runs against the same house.
* **§4.3 kit rule**: 178 distinct ids, every one the 35-character device shape `8-4-4-16`, lowercase; the 42-character kit shape and the RFC `8-4-4-4-12` shape appear nowhere. Ids are `md5("aioloxone-synthetic/" + label)` re-cut, so they are invented, reproducible and carry no real device value (AGENTS rule 2).
* **§4.5 both sub-control shapes**: a verbatim `<uuid>/AI1` key, a **bare** `AI2` key whose `uuidAction` is `<uuidAction>/AI2` (the form the document prints side by side), a flat `<uuid>/masterValue` sibling that joins the parent, and a flat `<uuid>/AI2` sibling with the **same identity** as the completed bare key — the "nested first" dedup, with different payloads so the winner is visible.
* **§5 cfmt**: `actualFormat`/`totalFormat`/`totalFormatNeg`/`storageFormat` on three Meters, `details.format` on `Slider` and three `InfoOnlyAnalog`s, `statistic.outputs[].format`, and the five `weatherServer.format` keys. Every string is drawn from the vocabulary the spec itself prints (§5's `[R binary census]` / `[O capture 2026-10-18]` literals) or from a vector case — `%.3fkW`, `%.1fkWh`, `%.0f%%`, `%.1f°`, `%.1f°C Fußboden`, `%5.2f€`, `%.0fppm`, `<v.2>m3/h`, `<v.1>l/h`, `%.0fkm/h`, `%.1fl/m²/h`, `%.0fhPa`.
* **§6** three restriction bitmaps — 3 (bits 0+1, internal), 48 (bits 4+5, external), 32 (bit 5 only: read-only externally, writable locally, which is exactly the SR-6.4 side-scoping case) — and two controls with `details.jLockable` beside a `jLocked` state (SR-6.2/SR-6.3).
* **§7** one `NfcCodeTouch` carrying all five credential state **names** (`lastcode`, `lasttag`, `events`, `lastid`, `nfcLearnResult`) — as uuids, because a structure file carries no values at all, so the house cannot hold a credential; `isSecured` true on it and on the intercom, each with the `securedDetails` flag.
* 20 Loxone types across 9 family specs; 124 states; 26 top-level keys (24 parents + 2 flat siblings) and 4 nested sub-controls → `all_controls` = 28.
* `msInfo.userRights` is delivered as the **integer bitmap** (`2147483647`), the shape the captured device sends rather than the documented list (SR-3.1, `LC-R.2b-7`), and `msInfo.squareMeasure` uses the real spelling rather than the documented mis-spelling (SR-1.9).
* Nothing personal: demo names only, `.invalid` URLs, an obviously fake serial, no IP, no MAC, no real project/room/user name, no captured value. gitleaks passes (`Detect hardcoded secrets … Passed`).

### `tests/controls/fixtures.py` (283 lines) — the API, named in its docstring

`SYNTHETIC_HOUSE`, `load_synthetic_house()`, `make_control(...)` (**the** builder), `new_object_id(label)`, `sub_control_identity(parent_address, key)`, `all_controls(house)`, plus `MANDATORY_CONTROL_FIELDS` and `OBJECT_ID_RE`. Fully typed, `__all__` explicit.

The builder always writes the five documented mandatory members (`name`, `type`, `uuidAction`, `defaultRating`, `isSecured`) and **nothing else unless asked**: `room`, `cat`, `states`, `details`, `restrictions`, `statistic`, `securedDetails`, `hasControlNotes`, `subControls` appear only when passed, because "missing → default" is itself a rule under test; `omit_uuid_action=True` is the only way to reach SR-4.1's defaulted effective command address, and `raw=` is the SR-1.3 undocumented-key escape hatch. `states` takes either state *names* (uuids are derived) or an explicit mapping (so a test can place a list value for SR-1.2 or a shared uuid for SR-4.2's owner tie-break). No type table: the caller names what it cares about, so the module never duplicates the family specs.

`all_controls()` is SR-4.5's projection written out once — parents plus sub-controls, flat siblings joined, nested first, orphans kept — so a fixture assertion and the library's own view can be compared. It types nothing, indexes nothing, redacts nothing; it is not a second structure layer.

### `tests/controls/test_structure_mapping.py` (866 lines, 30 tests)

It asserts claims about **the authored document and the specs that authorised it**, and it deliberately does not call the library: in a lane repository `aioloxone.structure.*` and `aioloxone.controls.*` are interface stubs whose bodies `raise NotImplementedError`, so a call would only prove the stub raises. When the structure lane's body lands it reads this same fixture, and these claims stay true of it.

Covered: §3.10 floor; §4.3 id shape (walk of all keys and string values at any depth, the walk `structure_ids` performs); §3.4 room/category keying including a category without `defaultRating`; §3.3 + SR-1.3 undocumented global states; §3.5 canonical-decimal mode keys (rejecting `01`, `-0`, `+3`, `1.0`); §3.6 weather sub-sections sitting **inside** `weatherServer`; §3.7 `states.changed`; SR-3.8 untyped sections; SR-4.1 mandatory members and resolvable `room`/`cat`; SR-4.5 identity and the nested-first dedup; §5 format vocabulary; §6.1/§6.4 bit pairs; §6.2/§6.3 lock flag and state; §7.1/§7.2 credential states as uuids only; plus the two tables that make the fixture a contract — `HOUSE_STATES`/`HOUSE_DETAILS` (per type the table bounds the house, and one exemplar carries the whole documented role set) and `SHORTHAND_DOCUMENTED` (the one cited expansion of the specs' stem/suffix shorthand).

## 6. Step 3 — vectors, properties, mutation

**Vectors: 2 loaded, 20 present.** The row owns no vector file; the two whose *inputs* the fixture must match are loaded with `json.load` and never retyped — `cfmt-render.json` (`given.format`/`given.placeholder`, 33 cases) and `structure-units.json` (`given.parse`, 34 cases). At least 5 distinct house formats must be pinned by a vector case, not merely named in §5 prose (`len(hit) >= 5`). The other 18 vector files are self-contained: `grep -rl 'fixtures/\|fork' docs/spec/vectors/` returns nothing, so no vector named the deleted fixture and none names a fixture at all — they carry their own `given` documents and belong to the module lanes that consume them (`structure-parse` SP-23/SP-31/SP-33/SP-34/SP-35, `structure-index` SI-08/SI-21/SI-24/SI-25/SI-28, etc.). Those rules are exercised here only where the *house* must agree with them (identity, index-walkable id shape, command-address fields).

**Properties (hypothesis, 5):** id derivation is always 35-char `8-4-4-16` and deterministic for any label; the builder always emits the mandatory members for arbitrary type/name/rating/restriction values; the builder never aliases the caller's `details` (SR-1.5); `sub_control_identity` is verbatim for a slashed key, completes a bare key, and never lets two parents share an identity; `all_controls` loses no entry, keeps an orphan flat key top-level, and never lets a flat sibling displace the nested entry.

**No encoder/decoder pair and no byte parser exist in this row** — the lane authors a JSON document and a builder, so "arbitrary bytes raise only the protocol error type" has nothing to bind to here; that property belongs to the `protocol` lane's `framing`/`tables` builders.

**`mutmut`: not run, deliberately.** `[tool.mutmut] source_paths = ["src/aioloxone"]`, and this lane rebuilt **no** `src/` module; every module in that target set is another lane's stub raising `NotImplementedError`, so a survival count from this tree would be a false number about somebody else's code. The survival budget stays with the module lanes and the owner (WP-R §5.4).

**Benchmark:** `test_building_the_large_house_is_measurable` composes the ≥ 5,000-state house the structure layer's Improvements 4 asks for (600 controls × 10 states, all ids unique) and measures it: `Min 6.1550 ms, Max 15.4480 ms, Mean 6.5479 ms, StdDev 0.7993, Median 6.4487, Rounds 154`. The house itself is 124 states — a lane builds the big one with the builder rather than a committed megabyte (the `check-added-large-files` hook caps at 1 MB anyway).

**Non-vacuity — 11 defects reintroduced, 11 caught** (`/tmp/nonvacuity.py`; it restores both files byte-identically and asserts that: `deliverables restored byte-identical: True`):

| defect | test that fails |
|---|---|
| M1 hand-edited state uuid | `test_control_entries_are_exactly_what_the_builder_produces` — `assert '00000000-000…00aa' == 'a448addc-7c8…ba7e'` |
| M2 a 42-char kit id in `globalStates` | `test_every_object_id_uses_the_35_character_device_shape` — `… is not <id> or <id>/<suffix>` |
| M3 invented state name `brightness` on a Switch | `test_state_and_detail_keys_are_documented_for_their_type` — `Switch state 'brightness' is not documented in inputs.md` |
| M4 unpinned format `%.4f€` | `test_every_format_string_is_pinned_by_the_spec` — `formats not in the spec vocabulary: ['%.4f€']` |
| M5 flat sibling key moved off its parent | `test_sub_control_identities_and_the_flat_sibling_dedup` — `assert 30 == (25 + 4)` |
| M6 `restrictions: 4` (reserved bits 2-3) | `test_restriction_bitmaps_cover_both_connection_sides` — `4 sets a reserved bit [SR-6.1 bits 2-3]` |
| M7 identity rule stops honouring a verbatim key | `test_sub_control_identity_rules` — `…072/0' == …072/072/0` (double prefix) |
| M8 loader hands out one shared document | `test_loader_returns_an_independent_document` — `the loader handed out one object twice` |
| M9 a documented Meter `total` removed | `test_house_covers_exactly_the_states_and_details_the_lanes_rely_on` |
| M10 a Meter `actualFormat` removed | same |
| M11 a credential state removed | `test_house_covers_exactly_the_states_and_details_the_lanes_rely_on` — `NfcCodeTouch states drifted from the table` |

M9/M10 initially **passed**, and that is worth recording: my first coverage rule was a per-type *union*, and three Meters hid the absence of a register from one of them. The rule was rewritten to "the table bounds every control of the type **and** one exemplar carries the whole set", which is what made them fail as they must. Two earlier probes were also vacuous before the fix (a per-control absence hidden by a sibling of the same type, and a shared-document loader that a top-level `.clear()` could not detect because `dict.update` repopulates).

## 7. WP-R §5 / Improvements disposition

| item | disposition |
|---|---|
| structure.md Improvements 2 — "single-source tables … generated or pinned by test from the spec's data" | **done for the fixture side**: the credential-state set, the restriction bit pairs and the format vocabulary are asserted against the spec text/vectors at test time, not restated as literals. The unit-category table itself stays the structure lane's to pin |
| structure.md Improvements 4 — "the large-house baseline (≥ 5,000 states synthetic house)" | **done**: `build_bulk_house(600)` gives 6,000 unique-id states on demand, plus a benchmark baseline. Delivered as a *builder*, not a committed file (1 MB hook cap; the fixture stays reviewable at 25 KB) |
| structure.md Improvements 1/3/5 (one redaction hook, no dead model fields, vectors replace old tooling) | **not this row** — they are `src/aioloxone/structure/*` and gate work; the `structure` lane reports them |
| N7 explicit 0 % brightness sent as 0 % (controls-lighting) | **not this row**. The house's relevance is that it gives the lighting lane a real `LightControllerV2` with `Dimmer`/`ColorPickerV2` circuits and a `masterValue`/`masterColor` pair to build the case on |
| N5 `protocol/` returns diagnostics instead of logging | **not this row** (`protocol` lane). Nothing in this lane logs |
| CG-1/2/3 (contract) | **not this row**; this lane touches no `src/` name. CG-3's redaction payload needs nothing from a structure *file*: the house carries credential state uuids only, so there is no value for the hook to redact |
| buffer-view decode + `pytest-benchmark` baseline (protocol) | **not this row**; the benchmark that belongs to wave 0 is the one above |
| WP-R §7.3 drift list for this layer | **n/a**: the drift list is for `src/` modules; this row is tests-only |
| `tests/testing/harness.py` | **not this row** since the row was rewritten — the `testing` lane rebuilds the harness in `aioloxone.testing`. I never opened it (`tests/testing/harness.py` is absent here and in `.r3-forbidden`) |

## 8. Spec gaps found (nothing was guessed to close them)

None stopped the lane: each gap was closed by **omitting** the shape rather than inventing one, so the rule "an invented shape is worse than the derived one it replaces" holds. They are for the spec team, not BLOCKED items for this lane.

1. **`statistic` frequency key spelling.** SR-5.6 gives the frequency *codes* and the `outputs` member shape `{id, name, format, uuid, visuType}`, but never spells the JSON key that carries the frequency code. The house therefore carries `statistic.outputs` only. Named file/section: `docs/spec/structure.md` §5.5/SR-5.6 (and the §5.4 "statistic frequency" row). The existing read-only census `LC-R.2b-3` is the natural place to settle the spelling.
2. **`securedDetails` member type.** §3.10's controls table lists `securedDetails` as an optional member without a JSON type; `docs/spec/controls/intercom.md` §Secured details says "a control whose `securedDetails` flag is set", which reads as a boolean, and that is the only reading the house uses. §3.10 should say so.
3. **`squareMeasure` value spellings.** §3.10 pins the *key* spellings (`squareMeasure` first, `squareMeasureligh` fallback) but no area-unit value set; the §5.4 category table has no area row. The house carries `"m²"` as display text; treat that as demo text, not as a validated enumeration.
4. **Family specs print some state names only in stem/suffix shorthand** — `totalDay/Week/Month/Year`, `totalNeg{Day,Week,Month,Year}` (energy.md §Meter) and `presenceMin/Max`, `absenceMin/Max`, `temperatureIndoor/Outdoor/Target` (ventilation.md §States). A machine check of "is this wire key documented?" cannot read those out of backticks. Handled by the explicitly cited `SHORTHAND_DOCUMENTED` table in the test; the clean fix is one spelled-out list per row in the two family files.
5. **Value shapes not documented in the allowed sources, so omitted**: `NfcCodeTouch` `details.accessOutputs` and `details.storageMax` (only the key names are cited), and `IRoomControllerV2` `details.possibleCapabilities` (the mask semantics are documented, the JSON type — hex string vs integer — is not). Also no family file gives a **registered type name** for daytimer entries; `daytimer.md` says the schedule is not in the structure file, so no daytimer control is in the house.
6. **`NfcCodeTouch` `details.type`** has a key but no documented value set; the house carries `0` and the `HOUSE_DETAILS` table pins only the key, not the value.

## 9. Repointing the users of the deleted path — not done, on purpose

`git grep -l 'fork-synthetic'` lists three paths, and **none of them is a consumer of the fixture**:

* `LANE.json` — the orchestrator's record (it names the path in `derived_paths`), sealed `0444`, mine to read only.
* `tests/test_gitleaks_allowlist.py:63` — an entry in `NFC_FILES`, whose paired allowlist lives in `.gitleaks.toml` delivered by `docs/provenance/owner-patches/12b-gitleaks-history-allowlists.patch`; neither file is in this tree, and the whole module **already fails at the lane base commit** (`9 failed` before I wrote anything).
* `tests/test_package.py:178` — `assert set(contents.ALLOWED_UNTIL_R3) == {"tests/fixtures/structure/fork-synthetic.json"}`, whose other half is `scripts/check_package_contents.py` (absent here; the module errors at collection at the base commit). Its own docstring says the test is *meant* to fail when wave 0 removes the fixture, so that the exception is deleted with the file.

I left both files untouched and report the two one-line edits instead: delete the `NFC_FILES` entry in `tests/test_gitleaks_allowlist.py`; and in the same change set `scripts/check_package_contents.py → ALLOWED_UNTIL_R3` to empty and `tests/test_package.py:178` to `== set()`. Two reasons, and I want them on the record rather than resolved silently: the runbook's §Gate paragraph says "a branch that touched a path outside its row is refused rather than scanned quietly", and both files are `tests/` paths outside this row — editing them could get the whole branch refused; and each edit's other half is a file that does not exist in this repository, so I could not have tested what I wrote. If the orchestrator wants these inside the lane, say so and I will make them as one droppable commit.

## 10. Integration smoke

**BLOCKED: integration smoke** — as the runbook instructs, I report it and stop rather than making it run. Both barriers are the ones the runbook predicts: this lane's OS sandbox denies the whole deny root, where the integration checkout lives (`ls "$HOME/github"` → `Operation not permitted`), and the clean-room guard denies `git worktree add` under `CLEAN_ROOM=1`. The block belongs to the orchestrator, unsandboxed, in the integration repository:

```bash
S="$(mktemp -d)/smoke"
git -C ~/github/ha-loxone-miniserver worktree add --detach "$S" main
trap 'git -C ~/github/ha-loxone-miniserver worktree remove --force "$S"' EXIT
cd "$S" && scripts/link-aioloxone.sh "$R3_LANES/fixtures" && uv sync && uv run pytest -q -x
```

run as one shell so the `EXIT` trap fires, followed by `git -C ~/github/ha-loxone-miniserver worktree list` in the result. Nothing in this lane's interface can break it: the lane exports no `src/` name. It also cannot compile anything new — the integration imports the library, not the library's test helpers — so the expected result is whatever `main` gives with these three test files replaced.

## 11. Incident during the run: a truncated branch ref, repaired

My `git commit -F -` heredoc was split by the harness, which replayed the command body a second time; the duplicate raced on `.git/refs/heads/wp/R.3-fixtures` and left that file **0 bytes**, so `git rev-parse HEAD` reported "your current branch appears to be broken" and `git fsck` reported one defect, `refs/heads/wp/R.3-fixtures: badRefContent`. The garbled status block it printed made the tree look invaded; every alarming path (`uv.lock.orig`, `uv.lock.rejected`, `tests/testing/harness.py`, `tests/controls/__init__.py`, `tests/**.pyi`, `.r3-lane-state`) was then checked and is **absent**, so no foreign process touched this worktree.

Sequence, all reversible: backed up the empty ref, the branch reflog and the three files, then exported all three commits with `git format-patch --root` to `/tmp/lane-rescue/` (so the branch is reconstructable with `git am` from nothing); `git bundle create` refused ("Refusing to create empty bundle") because no ref was readable, and `git update-ref` refused to lock a ref it could not parse — so I wrote the sha directly into the loose ref file, the value its own reflog already records. No commit was created, amended, dropped or moved; `legacy/` was never touched, `git rm`'d or removed from history (R.4 owns that).

After the repair: `HEAD = 4dc83b3`, `git fsck` silent, `git reflog` shows the same three entries it always had, `git status --short` is **empty**, and the three files are byte-identical to the rescue copies.

## 12. Verdict numbers to reproduce

```
uv run --no-sync ruff check tests/controls            -> All checks passed!
uv run --no-sync ruff format --check tests/controls   -> 2 files already formatted
PYTHONPATH=src uv run --no-sync mypy | grep -c '^tests/controls'  -> 0   (repo total 563, unchanged from base)
PYTHONPATH=src uv run --no-sync python -m pytest tests/controls -q --no-cov  -> 30 passed
PYTHONPATH=src uv run --no-sync python -m pytest -q --no-cov --continue-on-collection-errors
   base  -> 56 failed, 111 passed, 1 skipped, 58 errors
   mine  -> 56 failed, 141 passed, 1 skipped, 58 errors
uv run --no-sync python scripts/check_coverage.py     -> FAIL - 36 module(s) at or below 95.00 %   (all other lanes' stubs)
git ls-files -- tests/controls tests/fixtures/structure/synthetic-house.json
   -> tests/controls/fixtures.py, tests/controls/test_structure_mapping.py, tests/fixtures/structure/synthetic-house.json
PROVENANCE_TARGETS='tests/controls/fixtures.py tests/controls/test_structure_mapping.py tests/fixtures/structure/synthetic-house.json' \
  uv run --no-sync scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed
   -> error: Failed to spawn: `scripts/provenance/run_gate.sh` — No such file or directory (WP-H.2: not in a lane tree)
```

The gate's own `provenance gate: summary` lines cannot be quoted from inside a lane repository, and I am not inventing them. The similarity and citation verdicts for these three paths belong to `scripts/r3/gate.sh fixtures` on `wp/R.3-fixtures` after `scripts/r3/import-lane.sh`, run outside any sandbox where the reference is readable. What this lane can state about similarity in its own words: the fixture is generated data whose content is the spec's own tables and vector inputs, the helper and the test were written from `docs/spec/`, and neither ever read a body it was told not to read.

## 13. Reviewer checklist (R.3 additions)

* Re-run §2 and §12 verbatim. §3's four blockers are lane-tree facts, reproducible at `f9de455` with my files removed — I measured exactly that by moving them aside and re-running (`3851`, `563`, `11 collection errors`, `56 failed, 111 passed`).
* **Lane base is the first commit of the branch the import carries**: `f9de455` is `git rev-list --max-parents=0 HEAD` and the repository's only pre-existing commit; no derived body ever preceded this work (WP-H.2 replaced the old removal-commit check).
* Every path `.r3-forbidden` listed is absent from this session's visible tool calls, with the two disclosures in §1 (a probe against an absent forbidden path that returned "No such file", and name-only listings).
* Every vector of the lane is loaded by a test: the two that constrain this row are loaded and not retyped; the other 18 name no fixture and belong to module lanes.
* `interface_check.py` green: nothing to check — this row adds no `src/` path, so the argument list is empty; re-run it in the shared checkout to confirm zero notes.
* Gate numbers reproduced, and the gate itself run by the orchestrator (it cannot run here, §3).
* `.coverage`, `.pytest_cache/` and `__pycache__/` produced by my runs were deleted; the lane tree has no `.gitignore`, so `git add -A` was never used.
