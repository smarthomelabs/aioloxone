# WP-P.11a — anonymiser privacy fixes (findings L-M10, L-M11)

* Branch `wp/P.11a-anonymiser`, stacked on `wp/P.1-provenance-zero` at `081e7ad` (not rebased).
* Brief: the orchestrator's P.11a prompt (kept outside the repository); findings M10 and M11
  of the P.0 library review.
* Outcome: both findings fixed in `src/aioloxone/anonymise.py`, with a regression test per
  shape and a non-vacuity run for every fix. The committed recording
  `tests/corpus/house-2026-11-11` is **not edited** (rule 9). Its removal from the sdist is
  owner patch 50. The owner decisions are in §5.

## 1. Commits

| commit | item |
|---|---|
| `2371093` | anonymise: replace location state values in event tables (M10) |
| `30f4f74` | anonymise: default-deny in the structural sections (M11) |
| `bde6a36` | docs: describe the anonymiser's default-deny and location rules (item 3, M10 checklist line) |
| `987ff88` | provenance: propose leaving the house recording out of the sdist (M10, owner patch 50) |
| `6325d7c` | docs: note the anonymiser privacy fixes in the changelog |

`ANONYMISER_VERSION` goes from `"1"` to `"2"`: the module says to bump it whenever outputs
change, and a recording's `meta.json` names the version. That changes every pseudonym hash for
a given seed. `tests/cli/test_record.py` pinned `"version": "1"` as a literal, and the pin now
reads `"2"`.

## 2. M10 — location values

**What changed.** `Anonymiser.structure()` collects the uuid of every state whose name places
the house (`_LOCATION_STATE`). It reads `globalStates` and every `states` map outside `msInfo`,
case-insensitively. It matches `sunrise`, `sunset`, `dawn`, `dusk`, `twilight`, `azimuth`,
`elevation`, `altitude`, `latitude`, `longitude`, `sun(position|height|angle)`,
`time_zone`/`timezone`, `utc_offset`, `tz_offset` and `miniserverTime`. `globalStates.sunrise`
and `sunset` are documented members (structure SR-3.3 [D]); the rest is a fail-safe name rule
[policy]. These states then become:

* in the value table: `0.0` (`_state_value`; the record stays, so a consumer still sees the
  state update);
* in the text table: a `Text …` pseudonym, whatever the text looks like (`_state_text`).

`self_check()` decodes every value and text table. Any record of a location state that is not
`0.0` or a pseudonym counts as `location`. The report counts `location_values`.

**Checklist.** `scripts/record-checklist.md` said value, daytimer and weather tables carry
"nothing to read" (the review's line 140). The replacement says numbers can place the house. It
names the states set to `0`, shows how to confirm it (decode the value table and look up the
`sunrise`/`sunset`/`miniserverTime` uuids), and tells the reviewer to stop on any other state
whose value is a place or a local time. It also notes that the weather table (local forecast)
is left unchanged.

**Tests** (`tests/test_anonymise.py`):

* `test_p11a_location_values_in_the_value_table_are_replaced[sunrise|sunset|miniserverTime]`
  (also a control state `sunAzimuth`, and a plain state that keeps `42.5`)
* `test_p11a_a_location_value_in_the_text_table_is_pseudonymised`
* `test_p11a_the_self_check_refuses_a_surviving_location_value[sunrise|sunset]` (value and text table)

**Non-vacuous** (each revert in a copy, then restored):

* `Non-vacuous: reverting _state_value to return the value unchanged fails test_p11a_location_values_in_the_value_table_are_replaced[sunrise], [sunset], [miniserverTime] (3 failed)`
* `Non-vacuous: removing the hits["location"] count in _check_binary fails test_p11a_the_self_check_refuses_a_surviving_location_value[sunrise], [sunset] (2 failed)`
* Before the fix, all six M10 tests failed (`6 failed`).

**sdist.** `tests/corpus` ships in the sdist and the house entry is in it (proven on a build of
`bde6a36`: 3 files under `tests/corpus/house-2026-11-11/`). `pyproject.toml` is protected, so
the exclusion is owner patch 50 (§4). The wheel never carried the recording: its only
`corpus` file is the module `aioloxone/testing/corpus.py`.

## 3. M11 — default-deny in the structural sections

**What changed.** Every top-level section except `msInfo` (which was already default-deny and
is unchanged) goes through one walker, `_deny`/`_deny_dict`. A rewrite and a check share the
same verdicts (`_key_passes`, `_string_verdict`, `_deny_number`); with `hits` they count
instead of replace.

* **Keys.** A key is kept if it is a protocol key of structure §3 (SR-3.4, SR-3.6, SR-3.7,
  SR-3.10: `name`, `type`, `uuid`, `uuidAction`, `room`, `cat`, `image`, `defaultIcon`, `icon`,
  `states`, `subControls`, `statistic`, `outputs`, `format`, `unit`, `isSecured`,
  `defaultRating`, `restrictions`, `id`, `color`, `colorShade`, `visuType`, `frequency`,
  `analog`, `isFavorite`, `default`, `hasControlNotes`, `securedDetails`, the section names, …).
  It is also kept if it is a uuid (remapped, `/suffix` kept), or an id in an id-keyed map
  (decimal of at most three digits; a bare sub-control suffix such as `AI2` under
  `subControls`, SR-4.5). Inside `states`/`globalStates`/`format`, protocol identifiers are kept
  as keys. Every other key becomes `Key <hash>`. That includes an unknown **top-level** section
  name, whose content is then read as opaque.
* **Strings.** A string is kept only under a protocol key and in that key's shape. A uuid is
  always kept and remapped. `type` must be one identifier. `format` must be a printf format
  plus at most a unit (`%.1fl/m²/h`). `unit` must be a unit. `image`/`icon`/`defaultIcon` must
  be an icon path without a dot other than `.svg`/`.png`. `color` must be `#RRGGBB`. A `states`
  or `globalStates` value must be a uuid. A `name` is a pseudonym of its section's kind, except
  a weather field type's label, which is kept when it is one identifier. A kept value that
  contains a known name is denied, except `type` (a control named `Dimmer` must not rewrite the
  type `Dimmer`). Every other string is scrubbed (so its shapes are learned) and then becomes
  `Value <hash>`; operating-mode names become `Mode <hash>`. A bare version number is replaced
  but not learned as an original: it names nobody, and `msInfo.swVersion` keeps the same text.
* **Numbers.** A number is kept only under a numeric protocol key; every other number becomes
  `0`. Booleans and `null` are kept.
* **`details`.** A control's or sub-control's `details` block is left out by
  `Anonymiser.structure()` itself (camera and intercom `user`/`pass`), not only by
  `cli.record.redact_for_disk`. Its strings are scrubbed first, so the self-check still knows
  their originals.
* **Names in any case, from two characters.** Name scrubbing and the self-check match known
  names case-insensitively, as whole words, from two characters (`_NAME_SUBSTRING_MIN = 2`). A
  one-character name counts only as a whole value. A value replaced for any other reason (the
  `m²` of `msInfo.squareMeasure`) is still matched only from three characters
  (`_VALUE_SUBSTRING_MIN`); without that, the unit `l/m²/h` read as a leak.
* **Self-check.** `self_check()` re-judges any mapping that carries a known top-level section,
  using the same verdicts. It counts `unreviewed_key`, `unreviewed_text`, `unreviewed_number`
  and `details`. A structure output that did not come from `structure()`, or was hand-edited,
  fails.

**Sanity on real shapes** (read-only, nothing written): re-anonymising
`tests/corpus/house-2026-11-11/structure.json` keeps every control, room and category key. No
`Key …` appears under `controls`, `rooms` or `cats`. What default-deny replaces there is the
`caller`/`mailer` fields, the weather-type texts and weather labels that are not one
identifier. The self-check on that re-run reports `151 host, 151 serial` with the old and the
new code alike: feeding an already-anonymised file back in is not a supported use, and this is
no regression.

**Tests** (`tests/test_anonymise.py`), one per shape the review listed:

| review shape | test |
|---|---|
| free-text person name | `test_p11a_free_text_in_structural_sections_is_pseudonymised[person]` |
| scheme-less hostname | `…[host]` |
| JWT, also nested (`messageCenter.<block>.auth.session.token`) | `…[jwt]` |
| `user=… pass=…` | `…[credentials]` |
| street address | `…[street]` |
| (each placed in a control field, a room field, a nested message-centre object, a `states` value and a `times` entry; the self-check side for each) | `test_p11a_the_self_check_refuses_free_text_the_rewrite_would_replace[…]` |
| room name in another case | `test_p11a_a_name_in_another_case_is_found[keuken synthetica|KEUKEN SYNTHETICA|Keuken synthetica]` |
| names under three characters | `test_p11a_a_two_letter_name_is_found_as_a_word_and_a_one_letter_one_as_a_value` |
| JSON numbers (phone, latitude) | `test_p11a_numbers_outside_the_allow_list_become_zero` |
| unknown-section keys and numbers | `test_p11a_an_unknown_section_loses_its_keys_and_numbers` |
| text- and value-table values | the M10 tests in §2 (location states in both tables) |
| `controls.*.details` `user`/`pass` | `test_p11a_control_details_with_credentials_are_left_out_by_the_anonymiser_itself` |
| guard against over-denial | `test_p11a_protocol_keys_and_shapes_survive_the_default_deny` (parses the output: same controls, types, state names, ratings, weather formats, global-state names, mode ids, `lastModified`, room images) |

The JWT is the repository's placeholder token shape (`eyJhbGciOiJub25lIn0.PLACEHOLDER.…`, as in
`tests/protocol/test_auth.py`). A JWT-shaped literal was refused by the gitleaks hook.

Before the fix, 17 of the 18 M11 tests failed. The over-denial guard passed before and after,
as it should.

**Non-vacuous** (each revert in a copy of the module, run on `-k p11a`, then restored; the file
compared byte-identical afterwards):

* `Non-vacuous: making _string_verdict keep every record string fails the five free-text tests, the five self-check tests, the numbers, unknown-section, details and protocol-key tests (14 failed)`
* `Non-vacuous: making _deny_number keep every number fails test_p11a_numbers_outside_the_allow_list_become_zero and test_p11a_an_unknown_section_loses_its_keys_and_numbers`
* `Non-vacuous: making _key_passes keep every key fails the five free-text tests, the numbers and the unknown-section tests (7 failed)`
* `Non-vacuous: dropping re.IGNORECASE from _whole_words fails test_p11a_a_name_in_another_case_is_found[3 spellings] and the two-letter test`
* `Non-vacuous: setting _NAME_SUBSTRING_MIN back to 3 fails test_p11a_a_two_letter_name_is_found_as_a_word_and_a_one_letter_one_as_a_value`
* `Non-vacuous: keeping the details block fails test_p11a_control_details_with_credentials_are_left_out_by_the_anonymiser_itself (and 8 others)`
* `Non-vacuous: skipping _check_structure fails the five self-check tests, the numbers, unknown-section and details tests (8 failed)`
* One revert failed nothing: case-sensitive pseudonym stripping inside `_without_pseudonyms`
  (the helper that keeps a name inside `Room 3fa2c1` from counting). It is a helper detail,
  not a fix the brief asks for, and is reported here rather than tested.

**Existing tests changed** (the old expectation was the default-allow behaviour M11 removes):

* `test_every_uuid_keeps_the_loxone_shape_and_no_original_uuid_survives`: uuids that sit only
  inside a `details` block are no longer in the output, so the one-to-one count leaves them out.
* `test_free_text_loses_emails_macs_cloud_hosts_and_known_names`,
  `test_review_p3_names_like_control_types_do_not_corrupt_types`: their free text sat in
  `details`, which is now dropped. The same text is now scrubbed through a frame (`ll(...)`),
  and both tests also assert `details` is gone.
* `test_review_p5_unknown_fields_and_sections_are_pseudonymised`: the unknown section's name
  is now a `Key …` pseudonym, so the test finds it by that prefix.
* `test_a15c_a_firmware_field_is_a_version_not_an_address`: an unknown control field
  `firmware` is now pseudonymised whole. The test asserts it never turns into a documentation
  address, that `scrub_text(version=True)` keeps a version, and that the self-check passes.

## 4. Proposed owner patch

| # | patch | sha256 | base | apply order |
|---|---|---|---|---|
| 50 | `docs/provenance/proposed-patches/50-p11a-sdist-exclude-house-recording.patch` | `88438a52c7803497778b3848337c4ab516f70250b2380c0802c70fa3aecf16d7` | `bde6a36` on this branch; touches only `pyproject.toml` and `scripts/check_package_contents.py`, neither changed by this branch | independent of 45-49 |

What it does:

* Adds `/tests/corpus/house-2026-11-11` to `[tool.hatch.build.targets.sdist].exclude`, with a
  comment saying why and that the next recorded entry needs its own line.
* Adds the same path to `FORBIDDEN_PREFIXES` in `scripts/check_package_contents.py`, so the
  release-content gate (and the slow `tests/test_package.py::test_built_artefacts_carry_no_repository_process_files`)
  fails if the recording ever ships again.

Both changes are in one patch because the checker line alone would turn the slow sdist test
red until `pyproject.toml` changes. `scripts/check_package_contents.py` is not protected, but
the two must land together.

Proof, in a scratch clone at `bde6a36`:

* `git apply --check`: OK.
* Unpatched build: 3 house files in the sdist; the unpatched checker exits 0.
* The patched checker on the unpatched build lists `tests/corpus/house-2026-11-11/frames.jsonl`,
  `meta.json`, … as offenders.
* Patched build: 0 house files and 29 other `tests/corpus/` files (the synthetic entries still
  ship); the patched checker exits 0.
* With the patch applied, `uv run --frozen pytest tests/test_package.py`: 8 passed.

The trailing-whitespace hook trimmed the blank context lines of the committed patch (the hook
has no `*.patch` exclusion). `git apply --check` passes on the trimmed bytes, and applying them
gives a diff identical to the untrimmed one. The sha256 above is of the committed, trimmed
file.

## 5. For the owner

### 5.1 The published 0.1.0 sdist (OS-4: yank or not)

`aioloxone-0.1.0.tar.gz` on PyPI carries `tests/corpus/house-2026-11-11/`. Its value table
holds `sunrise = 470` and `sunset = 1019` (minutes) beside `"date": "2026-11-11"` in
`meta.json`. Day length gives the latitude, and solar noon the longitude, to a few tens of
kilometres; `languageCode: "NLD"` agrees with the region. Nothing finer (no address,
coordinate, name, IP or serial) was found by the review or by this package. The exposure is
**region-level**. The wheel does not carry the recording.

The options and what each does:

1. **Leave 0.1.0 as is**, and ship patch 50 in the next release. The region stays public in
   0.1.0 for anyone who unpacks that sdist.
2. **Yank 0.1.0.** pip no longer picks it for unpinned installs, but the file stays
   downloadable (`==0.1.0`, the files page, every mirror). Yanking hides nothing; it only steers
   resolvers.
3. **Delete the sdist file of 0.1.0 on PyPI** and keep the wheel. This removes the file from
   PyPI, though not from mirrors or caches that already copied it (PyPI mirrors, Software
   Heritage). PyPI never allows re-uploading the same filename, so a corrected sdist has to be a
   new version (0.1.1 with patch 50).

Recommendation: decide first whether the region is sensitive at all. If it is, option 3 plus a
0.1.1 that carries patch 50 removes the most; yanking alone (2) does not remove the data. If it
is not, option 1. Either way, apply patch 50 before the next release. The same recording is
also in this repository's git history and in tag `v0.1.0`. Removing it from history means a
history rewrite and a force-push, and that is the owner's call too.

### 5.2 Retiring and replacing the recording

Rule 9 forbids editing the entry, and patch 50 only keeps it out of the sdist. A path to retire
it:

1. Record a new entry with this branch's recorder (`aioloxone record`, anonymiser version 2),
   review it with the updated `scripts/record-checklist.md` (§4: confirm the location states
   read `0.0`), and commit it as a new folder on its own, as the checklist says.
2. Add the new entry's path to the sdist exclusion and to `FORBIDDEN_PREFIXES`, one line each,
   as patch 50 does: recorded entries are not told apart by name.
3. Once nothing depends on `house-2026-11-11` (today no file references it), delete the folder
   in one owner commit. Deleting is retiring, not editing, but it is still evidence, so it is
   your call. The bytes stay in history unless §5.1's rewrite happens.

### 5.3 Open point: kept text-table numbers

The review listed "numeric text-table and value-table values" among the shapes that survived.
This package covers them where the state's name says what it is (the M10 location states, in
both tables). It does **not** change `_safe_state_text`. That function still keeps a bare
decimal with up to four fraction digits, so a coordinate written as the text of a state with an
innocent name (`51.0543`) would survive. Tightening it (for example, at most two fraction
digits without a unit) would reverse the deliberate call recorded in
`test_measurements_and_clock_times_are_still_kept` (`"0475,1234"` is kept because the comma is
the Belgian decimal mark) and change `test_short_unit_texts_are_kept[1.013 hPa]`. That is an
owner ruling, not something to change on the side. The checklist still tells the reviewer to
read every kept number.

## 6. Gates (run in this session, on `6325d7c`)

```
$ uv run --frozen pytest -q -p no:cacheprovider
3848 passed in 434.58s (0:07:14)

$ uv run --frozen python scripts/check_coverage.py
  96.14 %  src/aioloxone/anonymise.py  (statements 858, missing 23)
Coverage gate: every module must be above 95.00 %
check_coverage: OK - all 62 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 182 source files

$ uv run --frozen ruff check && uv run --frozen ruff format --check
All checks passed!
183 files already formatted

$ PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml PROVENANCE_TARGETS="src tests" \
    uv run --frozen --no-sync scripts/provenance/run_gate.sh
173 file(s) scanned, 0 over threshold (exact > 0.00 %, shape > 1.00 %).
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
```

The 18 citation hits are pre-existing term hits in `tests/meta/test_guard_budget.py` and
`tests/r3/**`, the same 18 the P.1 report records. This branch changes no file in either
directory. Similarity is 0 flagged.

```
$ uv run --frozen prek run --all-files        # on 6325d7c, this report not yet staged
check yaml / check json / check toml / check for broken symlinks /
check for added large files / detect private key / fix end of files /
trim trailing whitespace / ruff check / ruff format / Detect hardcoded secrets /
mypy --strict / protected files / guard parity / agent files in sync with AGENTS.md /
agent files meta test / provenance gate / pytest (fast subset, no network) ....... Passed
prek exit 0
```

The report commit itself passed the same hooks when it was committed.

## 7. What I did not do

* Did not edit `tests/corpus/house-2026-11-11` (rule 9) or any file under
  `tests/fixtures/recorded/`.
* Did not apply patch 50, touch `pyproject.toml`, or use `ALLOW_PROTECTED_EDIT`.
* Did not record new traffic or contact any host.
* Did not tighten `_safe_state_text` (§5.3).
* Did not change the weather table: forecasts are left as they are, and the checklist says so.
* Did not exclude future recorded entries by pattern; recorded entries carry no name marker
  (§5.2 step 2).
