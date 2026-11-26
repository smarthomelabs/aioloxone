# WP-L.4 — report: the ventilation block's observed flags, and the owner's spec edits tested

| | |
|---|---|
| Package | WP-L.4 — `VentilationDetails` gains `has_air_quality`/`has_heat_exchanger`, plus tests for the owner's committed spec edits (`c18c40a`) |
| Branch | `wp/L.4-owner-edits-and-flags`, first commit `c18c40a` (the owner's spec/contract/redaction edits — the source of truth) |
| Worktree | `~/github/wt/L.4/aioloxone` |
| Written | `src/aioloxone/controls/climate.py`, `tests/controls/test_ventilation.py`, `tests/controls/test_climate.py`, `tests/test_redaction.py`, `tests/cli/conftest.py`, `tests/cli/test_formatters.py`, `tests/cli/test_record.py`, `CHANGELOG.md`, this report |
| Not written | `docs/spec/**`, `docs/contract.md`, `docs/provenance/interface/**` (owner-only), `tests/fixtures/recorded/**`, any device on the network, anything under `~/github/ha-loxone-miniserver` (read only) |
| Evidence | `docs/spec/controls/ventilation.md` §States, [O owner's Gen 1, fw 17.3, 2026-11-26: both flags `false` while `airQualityIndoor` reads 0]; `docs/spec/structure.md` SR-7.5 (owner ruling 2026-11-26) and vector SI-31 (`docs/spec/vectors/structure-index.json`, `ms_info` list now carrying `cat_title`/`room_title`); integration `_Capability`/`_refuses` in `sensor.py` (read-only) |
| Coverage | per-module gate passes: *check_coverage: OK - all 61 modules are above 95.00 %* |

Commits, oldest first:

| commit | subject |
|---|---|
| `22f89c3` | controls: read the observed hasAirQuality/hasHeatExchanger ventilation details flags |
| `06ed6b4` | tests: pin the catTitle/roomTitle marks of the owner's SR-7.5 ruling |
| `63e5f17` | docs: changelog the ventilation flags, the section-title mark and the spec edits |

(Code and its tests share one commit: the `pre-commit` `pytest-fast` hook runs
against the staged tree, so a code-only commit fails `test_view_field_names_match_the_frozen_interface`
in the commit itself — an intermediate red commit is not shippable.)

---

## 1. What was built and why

### 1.1 The two ventilation flags (`22f89c3`)

The owner's spec edit names `hasAirQuality` and `hasHeatExchanger` as
undocumented-but-delivered details, observed on the owner's Gen 1 (fw 17.3,
2026-11-26) as `false` on a block without those sensors while
`airQualityIndoor` reads 0 (`ventilation.md` §States [O]).

`VentilationDetails` gained `has_air_quality: bool` and
`has_heat_exchanger: bool`, read in `Ventilation.typed_details` through the
existing `_details_flag` with the observed spellings only
(`_details_flag(details, "hasAirQuality")`, `_details_flag(details,
"hasHeatExchanger")`) — no corrected spelling is invented, because none has
been seen and the observed spellings are already the corrected ones. The
class docstring carries the `[O owner's Gen 1, fw 17.3, 2026-11-26]` tag.

**Absent vs explicit false.** The integration's rule (`LC-I.F9-5`, and
`_refuses`/`_Capability` in its `sensor.py`, which this lane only read): a
reading is hidden only when the block *names* the detail and answers `false`.
It distinguishes the two cases from the **raw** `control.details` mapping
(`any(name in ventilation.details …)`) and takes the *value* from the typed
view. The new flags work the same way with no new mechanism: `_details_flag`
keeps the existing `bool` semantics (absent and `false` both parse to
`False`), and the raw mapping keeps the keys apart — the integration passes
`_Capability(("hasAirQuality",), lambda d: d.has_air_quality)` and
`_Capability(("hasHeatExchanger",), lambda d: d.has_heat_exchanger)`. The
semantics of the existing flags are unchanged. The test asserts both sides of
the distinction (`"hasAirQuality" in refused.details` vs
`"hasAirQuality" not in silent.details`).

### 1.2 Tests for the owner's spec edits (`06ed6b4`)

- `tests/test_redaction.py::test_the_section_display_titles_from_the_wire_are_marked`:
  a synthetic `msInfo` (`catTitle: "Synthetic zones"`,
  `roomTitle: "Synthetic rooms"`) parsed through the real parser — pinning
  the **wire spelling** → model attribute mapping that vector SI-31 (which
  pins model names) does not — then `redacted_payload` marks both values.
- CLI: the owner's ruling reaches the CLI through the same
  `redacted_payload(structure.ms_info)` call `formatters.info_block` already
  makes (`docs/cli.md` line 39 promises "`info` … `msInfo` with personal
  fields `[redacted]`"), so `tests/cli/conftest.py` puts synthetic titles
  (`"Zones Synthetica"`, `"Ruimtes Synthetica"`, invented) into the house
  fixture's `PERSONAL` set — which the info, pretty and recorder leak-hunts
  all iterate — and `test_info_redacts_every_personal_field` asserts the two
  markers in both output formats. `test_cg3_no_personal_field_reaches_any_written_file`
  gained `catTitle`/`roomTitle` in its per-field marker loop (the recorder's
  camelCase alias hook already routes them through `PERSONAL_FIELDS`).

### 1.3 The interface snapshot delta

`test_view_field_names_match_the_frozen_interface` and
`test_no_public_name_beyond_the_snapshot` compare the live dataclass fields
with `docs/provenance/interface/aioloxone/controls/climate.pyi`, which does
not carry the two new fields. The snapshot is owner-only (CG-G10-12), so the
delta is **named in the test**, the repository's documented mechanism for
additive drift (`AUTHORED_ANNOTATION_DELTA` / `AUTHORED___ALL___DELTA` in
`tests/test_contract.py`; RUN-R.3 §5 allows an addition and asks for the
delta to be named): `AUTHORED_VIEW_FIELD_DELTA` in
`tests/controls/test_climate.py`, keyed `VentilationDetails → ("has_air_quality",
"has_heat_exchanger")`, with the ruling citation (`c18c40a`, [O owner's Gen
1, fw 17.3, 2026-11-26]). Both directions stay pinned: an unruled extra field
fails, and a ruled entry the live module no longer carries fails too (probed,
§2). `tests/test_contract.py` itself needed no change — it compares
`contract.pyi`/`__init__.pyi`, which do not mention `VentilationDetails` —
and `docs/provenance/interface/**` was not edited.

## 2. Non-vacuity evidence (real failing lines)

1. Flag read removed (the two `typed_details` lines cut):

   ```text
   >       assert advertised.typed_details.has_air_quality is True
   E       AssertionError: assert False is True
   tests/controls/test_ventilation.py:316: AssertionError
   ```

2. Ruled delta probed hollow (the two dataclass fields cut while the delta
   still names them): `test_view_field_names_match_the_frozen_interface`
   fails with `assert ('has_air_quality', 'has_heat_exchanger') == ()`
   — the entry cannot quietly hollow out.
3. `PERSONAL_FIELDS` entries removed (owner edit reverted):

   ```text
   >       assert payload["cat_title"] == REDACTION_MARKER
   E       AssertionError: assert 'Synthetic zones' == '[redacted]'
   tests/test_redaction.py:304: AssertionError
   ```

   and in the CLI tests: `tests/cli/test_record.py:95: AssertionError: catTitle`
   plus the parametrized `test_info_redacts_every_personal_field` failing on
   the fixture's personal-value sweep.

All probes were reverted by editing back; the full suite passed after each
restore.

## 3. Owner questions

1. **Snapshot regeneration** (owner-only, CG-G10-12). Exactly what changes in
   `docs/provenance/interface/aioloxone/controls/climate.pyi`: between line
   385 (`    has_indoor_humidity: bool = ...`) and line 386
   (`    type: int | None = ...`) insert

   ```text
       has_air_quality: bool = ...
       has_heat_exchanger: bool = ...
   ```

   matching the live dataclass order. Nothing else in the snapshot moves.
2. Once the snapshot carries those two lines, delete
   `AUTHORED_VIEW_FIELD_DELTA` in `tests/controls/test_climate.py` and revert
   both pinning tests to their plain `own == stub_fields` /
   `own - declared_members - inherited == set()` forms — the delta tests fail
   in that direction on purpose, so the snapshot catching up is signalled.
3. No `LIVE-CHECKS.md` entry was drafted: the flags are already the settled
   [O] observation in `ventilation.md` §States, and the integration rule
   (explicit `false` hides, absence keeps) is the owner's ruling recorded in
   the spec — nothing inferred remains unnamed.

## 4. Commands and results (each with `--frozen`, foreground)

| command | last line |
|---|---|
| `uv run --frozen pytest -q -p no:cacheprovider` | `3823 passed in 415.07s (0:06:55)` |
| `uv run --frozen ruff check .` | `All checks passed!` |
| `uv run --frozen ruff format --check .` | `182 files already formatted` |
| `uv run --frozen mypy` | `Success: no issues found in 181 source files` |
| `uv run --frozen python scripts/check_coverage.py` | `check_coverage: OK - all 61 modules are above 95.00 %.` |
| `uv run --frozen prek run --all-files` | all hooks `Passed` (last hook line: `pytest (fast subset, no network).............................Passed`) |
