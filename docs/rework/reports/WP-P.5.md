# WP-P.5 — redaction and repr hardening

* Branch `wp/P.5-redaction`, base `wp/P.1` tip `dd5a6fc` (stacked; not rebased, not pushed).
* Goal (brief `~/github/wt/opencode/P.5-prompt.md`): close the review findings
  **L-B1** (secured-details credentials through `redacted_payload`/`to_jsonable`/`repr`),
  **L-M14** (marked personal text still printed by `repr`; two redaction owners
  missing; the two serialisation paths disagree) and **L-m18** (private model
  fields in payloads) from `~/github/wt/P.0/reports/aioloxone-review.md`.
* Outcome: **achieved** in three commits — `e0b54a8`, `d88ea91`, `7365d4b`.
  Full suite 3842 passed; every gate §6 green; no protected path touched; no
  owner patch needed.

## 1. L-B1 — the secured-details pair is never serialised (`e0b54a8`)

| what | where | test |
|---|---|---|
| `redaction.refuses_serialisation(owner)` + `_NEVER_SERIALISED_OWNERS = {"secured_details", "__channel_credentials"}` (the doubled underscore is exactly what `owner_of` derives from the private class name; the split rule is test-pinned and untouched) | `src/aioloxone/redaction.py` | `tests/test_redaction.py::test_the_secured_details_pair_owners_refuse_any_payload` |
| `_convert_dataclass` refuses those owners **in both modes** before anything else; the refusal message names the class, never a value | `src/aioloxone/contract.py` | `tests/controls/test_intercom.py::test_secured_details_is_never_serialised[False/True/None]`, `::test_redacted_payload_refuses_secured_details_too`, `::test_channel_credentials_are_never_serialised_either` |
| `SecuredDetails` / `_ChannelCredentials` `__repr__` print every field name and no value | `src/aioloxone/controls/intercom.py` | `::test_channel_credentials_repr_is_masked`, `::test_secured_details_repr_hides_the_addresses` |
| refusing is the ruling, not marking: SR-7.4 says secured details are never serialised, and a `[redacted]`-shaped payload would still say which channel holds a usable pair. Recorded in `docs/contract.md` §Serialisation | — | — |

## 2. One shared hiding repr (`e0b54a8`)

`redaction.hidden_repr(obj, shown, *, hidden="'***'")` is public and is the one
implementation: it renders every `repr`-visible field in declaration order, a
field not listed as **shown** prints as the mark, and a field declared
`repr=False` stays absent exactly as in the generated repr. `TokenData`,
`SessionKey`, `Salt` and `ApiKeyInfo` render through it with **byte-identical**
output (their existing pins — `test_token_data_is_secret_free_in_repr`,
`test_the_secret_fields_are_plain_and_the_repr_hides_them`, the `Salt` and
`ApiKeyInfo` repr pins — pass unchanged), so P.1c's ruling stands (each class
still lists what it shows; no shared hidden-mark list) while a field added
later cannot show itself.
Unit pins: `test_hidden_repr_shows_only_the_listed_fields`,
`test_hidden_repr_hides_a_field_the_class_never_listed`,
`test_hidden_repr_keeps_fields_declared_repr_false_absent`.

**Mechanism deviation (deliberate, disclosed).** The brief and the review
suggest `field(repr=False)` per field. Delivered instead: per-class `__repr__`
through the public helper. Reasons: (a) `repr=False` changes the stubgen
spelling of the field line, drifting the **protected**
`docs/provenance/interface/**` snapshots and failing
`tests/structure/test_contract_fit.py::test_every_snapshot_field_keeps_its_default_kind`;
and (b) P.1c (`884df4f`) deliberately replaced a shared `_marked_repr` with
per-class literal reprs, ruling against one hidden-mark list classes lean on
blindly — `hidden_repr` keeps that ruling's shape: each class names the
fields it shows, the helper supplies the hide-by-default rest. Same
guarantee, no snapshot churn.

## 3. L-M14 owners — the two missing names, and path parity (`d88ea91`)

* `PERSONAL_FIELDS["project_names"]` gains `message_center.name`,
  `message_center_entry.name` (the same text, one leaf per path: the section
  key `owner_hint` resolves and the class owner `owner_of` derives) and
  `statistic_output.name`.
* Pinned by vector **SI-31** (`docs/spec/vectors/structure-index.json`, the
  owner-approved extension is recorded in its `source`), `docs/spec/structure.md`
  SR-7.5 and `docs/contract.md` §Serialisation.
* Tests: `test_the_message_center_name_is_marked_on_both_paths`,
  `test_the_statistic_output_name_is_marked_on_both_paths`,
  `test_the_two_serialisation_paths_redact_identically` (control alone ==
  control inside its structure, sentinel absent, no `_`-keys, no `details`).
  The generic `test_every_pinned_field_is_actually_marked` /
  `test_marked_names_are_real_model_fields` cover the new leaves automatically.

## 4. L-M14 reprs — personal text out of the debug view (`7365d4b`)

Every record that can reach a marked leaf renders through `hidden_repr` with an
explicit shown-list: `MsInfo`, `CurrentUser`, `Room`, `Category`, `Control`
(name and `details` hidden; `raw`/`_rating` stay `repr=False`),
`StatisticOutput`, `MessageCenterEntry`, `Structure` (operating-mode texts
hidden), `Target` (all four members hidden — the rule set marks all four),
`DialTarget` (host, cloud domain hidden) and `NfcAccessEvent` (user hidden).
Control subclasses inherit the hiding. Docstrings that promised the old leak
(`Control.details` "in … the debug representation alike", `NfcAccessEvent`
"the generated repr is therefore safe to log") now state the new rule.

Two pins flipped with the ruling:
`tests/structure/test_contract_fit.py::test_the_defaults_the_snapshot_prints_as_ellipsis_are_the_documented_values`
asserts `details='***'` and no payload content; `tests/controls/test_security.py::test_access_record_repr_carries_no_credential_field`
asserts the user name is **not** in the repr. New pins:
`test_no_personal_text_survives_any_model_repr` (unique sentinel in every
marked leaf of a synthetic document; walks structure, ms_info, current user,
rooms, categories, all controls, message-center entries, statistic blocks —
`operating_modes` is deliberately not walked: the mapping *is* the texts, and
the record holding it hides them), `test_the_target_repr_prints_no_address_and_no_serial`,
`test_dial_target_repr_hides_the_address`.

## 5. L-m18 — private fields out, half-scope noted

`_convert_dataclass` skips `_`-prefixed fields: `Control._rating` (the model's
private rating view, SR-4.1) never reaches a payload again
(`test_private_model_fields_never_reach_a_payload`). Parity with the redacted
path is covered by §3's identity test. **Scope note:** the review's wider m18
complaint — unredacted `to_jsonable(control)` still refusing on the raw
`details` block — is *kept*: `docs/contract.md` §Serialisation documents that
refusal as intended behaviour ("refuses it rather than emitting a copy that
happens to look clean"), and silently turning it into an emission would be a
contract change the brief did not approve. Noted for the orchestrator, with the
control names printed by two exception messages in `controls/inputs.py`
(996, 1002): exception text, not repr/payload, untouched here.

## 6. Non-vacuity and gates

Every defect was re-introduced once on the branch and the named test watched red, then reverted:

| reverted change | failed |
|---|---|
| never-serialised refusal in `_convert_dataclass` | `tests/controls/test_intercom.py -k never_serialised` → **4 failed** |
| `_`-field skip | `tests/test_redaction.py::test_private_model_fields_never_reach_a_payload` → **1 failed** |
| the three new `project_names` leaves | `test_the_message_center_name_is_marked_on_both_paths`, `test_the_statistic_output_name_is_marked_on_both_paths`, `test_the_two_serialisation_paths_redact_identically` → **3 failed** |
| `Structure.__repr__` deleted | `test_no_personal_text_survives_any_model_repr` → **1 failed** |

The §1/§4 tests were additionally written **red first** against the unhardened
code (5 failed with the leak list in the message, e.g. `Structure prints
['PERSONAL-serialnr-LEAF', …]`).

| command | result |
|---|---|
| `uv run --frozen pytest -q -p no:cacheprovider` | `3842 passed in 993.46s` |
| `uv run --frozen python scripts/check_coverage.py` | `check_coverage: OK - all 62 modules are above 95.00 %` |
| `uv run --frozen mypy` | `Success: no issues found in 182 source files` |
| `uv run --frozen ruff check .` / `ruff format --check .` | `All checks passed!` / `183 files already formatted` |
| `uv run --frozen prek run --all-files` | every hook **Passed** (1210.85 s) |
| `PROVENANCE_TARGETS="src tests" PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml uv run --frozen --no-sync scripts/provenance/run_gate.sh` | similarity flagged 1 (`tests/controls/test_weather.py` 360-364, exact 0.18 %), citations flagged 18 — **identical at base** `dd5a6fc` (measured in a scratch worktree of the base commit), none of P.5's 16 touched files flagged; P.5 adds zero flags |

## 7. Notes

1. No protected path was edited; no owner patch is queued. No network, no
   device, no real serial or credential anywhere in code, fixtures or this
   report (all synthetic: `PERSONAL-*-LEAF`, TEST-NET addresses, invented uuids).
2. `CHANGELOG.md` `## Unreleased` gains a `### Fixed` block covering all three
   findings in user-impact voice.
3. AI assistance is disclosed here and belongs in the PR description; commits
   carry no attribution trailers (hook-verified).
4. Skipped: nothing. Out of scope, flagged above: `controls/inputs.py`
   exception-message names; the m18 unredacted-raw-block refusal.

---

# P.5a — fix round for the independent review (2026-12-06)

Fixes F1–F8 of `~/github/wt/P.0/reports/P.5-review.md` on top of the P.5
tip (`fa0ff68`); base `dd5a6fc` unchanged. Head at report time: `67d5776`.

## 1. F1 — refusals hold across the hierarchy (`957ee0c`)

`owner_of` now matches the class name and the whole MRO against
`_CLASS_OWNERS` (owners plus the refused sets), so a decorated subclass of
`Target` or of a never-serialised record refuses too, and a subclass cannot
replace the hiding `__repr__` with the generated one: a package-walking
guard (`_hiding_repr_records`) asserts every `aioloxone.*` subclass of a
hardened record keeps a repr built on `hidden_repr`, and hardening the base
record itself hides a field added to it. The `Control.__repr__` docstring
and the CHANGELOG sentence corrected to match ("a subclass keeps…", not
"only the listed records").

* Non-vacuity: before the fix `refuses_serialisation(owner_of(GrownSecuredDetails()))`
  returned False — the new refusal test failed red on the old code; the
  guard flagged the decorated `_GrownTarget` and a regenerated `_BodyRow`
  during development before each was fixed.

## 2. F2 — marks, spec text, and repr↔payload parity (`8f6d138`)

`nfc_access_event.user` joins `PERSONAL_FIELDS` (vector SI-31 and SR-7.5
text updated with the owner ruling); `dial_target` gains `host`,
`cloud_domain` and `port`, `api_key_info` gains `serial`, and the session
key and salt members move into the secret table. Payload tests pin each
mark, and `test_every_field_the_repr_hides_the_payload_hides` scans every
record with a hiding repr: a sentinel in every field, and every field the
`repr` hides must be marked, left out, or refused by `redacted_payload` —
the two paths can no longer disagree toward printing.

* Non-vacuity: removing the three new marks turns six tests red (three
  payload pins + the parity test for `DialTarget`, `ApiKeyInfo`,
  `NfcAccessEvent`); restored, green.

## 3. F3 + F7 — reasons without review ids (`34aa63b`)

The `securedDetails` userinfo sentence retagged `[O]`→`[I]` with a
standalone reason (URL syntax allows a userinfo pair; nothing observed
shows the device sending one; hiding it needs no live check). All ~30
L-B1/L-M14/L-m18 citations in `src/`, `docs/` (including the vector note)
and `tests/` replaced by the reason itself or the spec reference;
`git grep` shows none left outside `docs/rework/`.

## 4. F4 + F8 — default-deny payloads (owner ruling 2026-12-06) (`45263db`)

Under `redact=True` a dataclass with no registered owner now **raises**
(`no registered redaction owner`, naming the class, never a value) instead
of passing fields through — the anonymiser's principle. Registered owners
that publish by allow-list (contract event shapes pinned to
`schema/contract-v1.json`, and the structure records the diagnostics
export consumes) emit only listed fields; an unlisted field — including one
a record grows later — carries the marker, shapes kept. A never-shown
field-name floor (`name`, `title`, `message`, `user`, `ip`, `mac`, `host`,
`serial`, `snr`) marks under every owner. The 19 records on the review's
leak list (SysInfo, CfgApi, MessageEntry, Notification, SysInfoNode,
NamedMode, VentilationPreset, IRoomControllerV2Details, VentilationDetails,
SourceRef, Mood, LightsceneRGBDetails, WallboxSession, RadioDetails,
RadioOption, IntercomOutput, StreamAddressParts, ParsedUrl,
DiscoveredMiniserver) got the shared hiding repr and are not registered —
they print identities/numbers only and have no payload at all until
someone registers what may travel. F8: the radio out-of-range errors name
the control by `uuid_action`; the project name is gone from the exception
text. `docs/contract.md` §Serialisation and the CHANGELOG carry the rule.

* Non-vacuity: `has_registered_owner`→True + `is_allowed_field`→True (two
  temp lines) turns all 20 parametrised leak-list/new-class tests red;
  restored, 20 green. Full suite with default-deny active: 3895 passed
  (only the direct-`.venv/bin` stubgen artifacts, see §7.2).
* Judgement calls: `VentilationPreset.use_case` and `WallboxSession.ext_authority`
  treated as text (hidden); `VentilationDetails` hides `modes` and
  `timer_profiles` outright although the nested records hide their names —
  a raw string in a probe must not survive either; the raw-block test's
  local `Leaky` became a local `Control` stand-in because an unregistered
  probe class is now refused before the raw-block rule is reached.

## 5. F5 — the part-versus-whole asymmetry (`e648a8a`)

`to_jsonable`'s docstring and contract §Serialisation now state it: a
structure resolves through its own lean view and serialises in either
mode; a bare control has no lean view, so the walk reaches `details` and
the whole-document rule refuses it unredacted — pass `redact=True`.
Docstrings only, no behaviour change (both behaviours were already tested).

## 6. F6 — the dial target's port (`67d5776`)

`DialTarget.__repr__` shows only the scheme: the port pins a service on a
personal host, matching what the resolved `Target` already hides and what
the payload already marks (the parity test covers the mark automatically).
`test_dial_target_repr_hides_the_address` asserts `1900` stays out.

* Non-vacuity: restoring `("scheme", "port")` turns that assertion red;
  restored, green.

## 7. Gates (head `67d5776`, all `--frozen`, pytest `-p no:cacheprovider`)

```
uv run --frozen pytest -q                 3905 passed in 406.19s
uv run --frozen python scripts/check_coverage.py
                                          check_coverage: OK - all 62 modules are above 95.00 %
uv run --frozen mypy                      Success: no issues found in 182 source files
uv run --frozen ruff check                All checks passed!
uv run --frozen ruff format --check       183 files already formatted
uv run --frozen prek run --all-files      18 hooks, all Passed
PROVENANCE_TARGETS="src tests" PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml \
  uv run --frozen --no-sync scripts/provenance/run_gate.sh
                                          scan similarity: ran, flagged 1   (tests/controls/test_weather.py, untouched here — expected per the review)
                                          scan citations: ran, flagged 18   (all 'pyloxone' spelling hits in tests/r3/*, untouched here)
                                          gate is report-only until WP-R R.3
```

1. 1. Non-vacuity summary: F1 refusal + guard red pre-fix; F2 six tests red
       with the marks removed; F4 twenty tests red with registration stubbed;
       F6 red with the port shown. All restored and green before the gates.
2. The ten `tests/provenance/test_interface_check.py` failures seen in
   intermediate runs were `stubgen` missing from `PATH` when calling
   `.venv/bin/python` directly (the brief's `uv run python` note); under
   `uv run --frozen pytest` they pass, as the 3905 above show.

## 8. Notes

1. No protected path edited; no owner patch queued; commits carry no
   attribution trailers; no rebase/amend/push — six new commits on
   `wp/P.5-redaction`.
2. `docs/contract.md` and `docs/spec/*` are not protected
   (`scripts/guard/protected-paths.txt` checked); the vector note in
   `structure-index.json` was text-replaced in place, not re-dumped.
3. The allow-lists contain no personal field by construction: every name
   on the never-shown floor is unreachable through them, and the contract
   shapes match `schema/contract-v1.json` leaf for leaf.

# P.5b — fix round for the re-review (2026-12-06)

Input: `P.5a-review.md` (FIX FIRST), its "Fix list for the round", and the
orchestrator's ruling (a) on G2. Six commits on `wp/P.5-redaction`, all on
top of `130a004`.

| Item | Commit | Test(s) |
|---|---|---|
| G1 allow-list + floor pinned | `2d08005` | `tests/test_redaction.py::test_a_field_an_allow_listed_record_grows_carries_the_marker`, `::test_the_never_shown_floor_marks_a_field_no_table_marks` |
| G2 floor scoped to dataclass fields (ruling (a)) | `8816d13` | `tests/test_redaction.py::test_the_never_shown_floor_applies_to_dataclass_fields_only` |
| G3 radio refusals | `7178adc` | `tests/controls/test_inputs.py::test_radio_refusals_name_the_control_by_uuid_never_by_its_project_name` |
| G4 allow-lists for the six mark-table owners | `e8f4f71` | `tests/test_redaction.py::test_a_field_a_consumer_subclass_adds_to_a_secret_record_carries_the_marker[*]` (6 cases) |
| G5 `is_raw_block` back in `__all__` | `7c87382` | `tests/test_redaction.py::test_the_owner_resolution_helpers_stay_public` |
| G6 CHANGELOG wording, G7 SI-31 full stop | `0fb7b9d` | (text only) |

## 1. G1 — the allow-list and the floor have tests that fail without them (`2d08005`)

* Allow-list: a `@dataclass` subclass of the allow-listed `Room` adds
  `note`; `owner_of` resolves it to `room`, and the payload carries the
  marker for `note` while `uuid` stays readable.
* Floor: a `@dataclass` subclass of `Target` (a mark-table owner, no
  allow-list) adds `ip`, `mac`, `message`, `name`, `snr`, `title`, `user`
  and an off-floor `note`. The test first asserts `is_marked("target", x)`
  is False for each floor name, so only the floor can mark them; each is
  the marker, `note` passes.
* How the mutants were run: each mutant was applied to
  `src/aioloxone/redaction.py` in the worktree, then
  `uv run --frozen pytest -q -p no:cacheprovider --no-cov tests/test_redaction.py tests/test_contract.py`
  ran, and the file was restored from a scratch copy. These modules are
  part of the full suite, so a red here is a red in the full suite.
  * **M6** (`is_allowed_field` returns `True`):
    `FAILED tests/test_redaction.py::test_a_field_an_allow_listed_record_grows_carries_the_marker`,
    `1 failed, 175 passed`. After G4, M6 also turns the six
    consumer-subclass cases red (see §4).
  * **M7** (the floor set emptied to `set[str]()`):
    `FAILED tests/test_redaction.py::test_the_never_shown_floor_marks_a_field_no_table_marks`,
    `1 failed, 175 passed`.
  * Restored: `git diff` empty on `src/`; both tests green.

## 2. G2 — the floor applies to dataclass fields only (`8816d13`)

* Ruling (a). `is_marked` no longer includes the floor: it answers SR-7.5
  plus the secret table, for keys and fields alike. The new public
  `is_never_shown_field(name)` is asked in `contract._dataclass_field`
  only, under `redact=True`, after the raw-block check and before the
  allow-list check. An allow-list still cannot re-allow a floor name.
* Plain JSON data keeps the owner-hint rules. Two cases now pass unchanged:
  `{"detail_shape": {"name": "str", "host": "str", "outputs": {"title": "str"}, "url": "str"}}`
  and a control's `states` `{"message": <uuid>, "user": <uuid>}`. SR-7.5
  marks on plain data, such as `rooms.<uuid>.name`, still hold, and the
  test asserts that too.
* Non-vacuous: before the code change, the scope test failed with
  `AssertionError: assert {'detail_shap...'url': 'str'}} == {...}`, and the
  floor test failed on `assert not is_marked("target", ...)`. After the
  change, both pass.
* Docs: `redaction.py` module docstring, the `_NEVER_SHOWN_FIELD_NAMES`
  comment, the `is_marked` docstring, `docs/contract.md` §Serialisation
  (default-deny paragraph) and the CHANGELOG default-deny entry now say the
  floor is about record fields and that plain keys are not marked for their
  spelling.
* Integration: `tests/unsupported/test_unsupported.py::test_the_snippet_is_shape_only_and_carries_no_project_text`
  passes again (full run in §7).

## 3. G3 — both radio refusals carry no project name (`7178adc`)

* A Radio is built through the structure parser with
  `name="PROJECT-NAME-SENTINEL"`, and `command_select(True)` and
  `command_select(4)` are both refused. The sentinel is absent from
  `str(exc)` and from every `exc.args` item; `uuid_action` is present.
* Non-vacuous: putting `({self.name!r})` back into the boolean message
  (M10) fails the test, and so does putting it back into the out-of-range
  message (M11). Each was applied and restored separately.

## 4. G4 — the six mark-table owners publish by allow-list (`e8f4f71`)

* `_ALLOWED_FIELDS` gains `token_data`, `api_key_info`, `dial_target`,
  `nfc_access_event`, `salt` and `session_key`. Each list is exactly what
  that record's own repr shows (the review's table). The mark tables stay
  as they are, because `is_marked` answers from them.
* Test: for each record, `make_dataclass` builds a consumer subclass with
  an added `grown` field, and `_probe` fills every field with a sentinel.
  The test asserts that the owner resolves to the base, that `grown` is the
  marker, and that every value-carrying field in the payload is one the
  base repr prints.
* Non-vacuous: before the change, all 6 cases failed
  (`'PERSONAL-grown-SENTINEL' == '[redacted]'`). Removing the six entries
  again gives `6 failed, 110 passed` on `tests/test_redaction.py`.
  Restored: green.
* Payload of the unsubclassed records: unchanged. Every field that is not
  listed was already marked, and the parity test
  `test_every_field_the_repr_hides_the_payload_hides` stays green.
* Docs: the `_ALLOWED_FIELDS` comment, `docs/contract.md` §Serialisation
  and the CHANGELOG say these records publish by allow-list and that the
  resolved `Target` publishes by marks.

## 5. G5 — `is_raw_block` stays public (`7c87382`)

* Restored in `redaction.__all__`, next to the new `is_never_shown_field`.
  A test pins the owner-resolution helpers in `__all__`.
* CHANGELOG: a new `### Added` under `## Unreleased` names the
  default-deny questions the module exports (`has_registered_owner`,
  `has_allow_list`, `is_allowed_field`, `is_never_shown_field`) and says
  `is_raw_block` stays exported. My first attempt put this under 0.1.0's
  `### Added`. The `protected-files` hook refused it ("released sections
  changed"), and I moved it under `## Unreleased`.

## 6. G6, G7 — text (`0fb7b9d`)

* `CHANGELOG.md`: "and a / proves" now reads "and a test proves". The
  subclass sentence now says "a library subclass", and that a consumer's
  `@dataclass` subclass generates a fresh repr that prints everything.
* `docs/spec/vectors/structure-index.json` SI-31 `source` gets the full stop
  before "Owner ruling 2026-12-06 (P.5a)". The text was replaced in place,
  and the JSON still loads.

## 7. Gates (all `--frozen`, pytest `-p no:cacheprovider`)

```
uv run --frozen pytest -q                 3916 passed in 425.04s (0:07:05), rc 0
uv run --frozen python scripts/check_coverage.py
                                          check_coverage: OK - all 62 modules are above 95.00 %., rc 0
uv run --frozen mypy                      Success: no issues found in 182 source files
uv run --frozen ruff check .              All checks passed!
uv run --frozen ruff format --check .     183 files already formatted
uv run --frozen prek run --all-files      18 hooks Passed, rc 0, git status clean afterwards (head 7c87382)
PROVENANCE_TARGETS="src tests" PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml \
  uv run --frozen --no-sync scripts/provenance/run_gate.sh
                                          scan similarity: ran, flagged 1   (tests/controls/test_weather.py, untouched; as in P.5a)
                                          scan citations: ran, flagged 18   (unchanged from P.5a)
                                          report-only, rc 0
```

The full pytest and coverage run started while the G5 commit was still
staged, with its CHANGELOG entry briefly in the wrong section. The code and
tests were byte-identical to `7c87382`, and the prek run at `7c87382`
(fast tests and protected files included) passed.

Integration suite (`~/github/wt/P.2/ha-loxone-miniserver` at `5d97aa2`):

* Run from a `git archive` copy in my scratch directory, because that
  worktree has someone's staged changes and is read-only for me.
* It used the integration's own `.venv`, with
  `PYTHONPATH=~/github/wt/P.5/aioloxone/src`.
* The override took effect: `aioloxone.redaction.__file__` is
  `.../P.5/aioloxone/src/aioloxone/redaction.py`.
* Result: `2164 passed, 12 skipped, 7 warnings in 418.58s`, rc 0. The
  review's `130a004` run had `1 failed`.

## 8. Notes

1. No protected path edited and no owner patch queued. Commits carry no
   trailers. No amend, rebase or push.
2. `is_never_shown_field` is a new public name in this unreleased branch,
   listed in the CHANGELOG. `is_marked` changed meaning within this branch
   only: the floor was part of it since P.5a, and 0.1.0 never had a floor.
3. G8 (owner resolution by class name) is pre-existing. The review asked for
   no action, and none was taken.
4. Not verified: Python 3.13 (the venv is 3.14).

# P.5c — fix round for the P.5b re-review (2026-12-06)

Input: `P.5b-review.md` (FIX FIRST), blocker 1 and minor 2. The review's
permission-denied failures came from its sandbox (loopback sockets), not from
the branch; this round's runs had loopback and show none. Two commits on
`wp/P.5-redaction`, on top of `481f4de`, plus this report.

| Item | Commit | Test(s) |
|---|---|---|
| 1 (CRITICAL) structure fields reach shareable payloads | `fc845f8` | `tests/test_redaction.py::test_a_typed_floor_field_inside_a_structure_carries_the_marker`, `::test_a_typed_floor_field_inside_a_snapshot_structure_carries_the_marker`, `::test_parsed_names_under_a_colliding_key_never_reach_the_payload`, `::test_a_lean_view_under_a_colliding_key_keeps_its_section_owner`, `::test_the_integration_device_entry_of_a_colliding_control_carries_no_project_text`, `::test_real_control_states_publish_their_uuids_under_floor_spelled_names`, `::test_a_structure_subclass_is_judged_by_the_structure_allow_list`, `::test_the_entry_sections_are_the_structure_record_maps`, `::test_the_redacted_structure_keeps_the_lean_view_shape` |
| 2 G4 parity both directions, narrower docstring | `afcd30a` | `tests/test_redaction.py::test_a_field_a_consumer_subclass_adds_to_a_secret_record_carries_the_marker[*]` (6 cases) |

## 1. Blocker 1 — the structure is redacted as typed records (`fc845f8`)

What changed:

* `contract._convert_object`: under `redact=True`, a dataclass with a lean
  view **and a registered owner** is walked with `_convert_dataclass`. The
  walk is limited to the field names its own lean view returns
  (`published=frozenset(view)`), so the lean-field exclusions (`raw` and
  `index` on the structure; `raw` and `details` on a control through the
  existing raw-block rule) are reused, not restated. The unredacted path
  still returns the lean view, unchanged. A foreign object with a lean view
  and no registered owner keeps the old path. That is
  `tests/test_contract.py::test_an_object_with_a_lean_view_is_asked_before_its_fields_are_walked`,
  still green.
* `redaction._ALLOWED_FIELDS` gains `structure` (the ten lean-view fields)
  and `global_states` (`states`). These are the two structure-model records
  that had no owner, because they never reached the dataclass walk before.
* Mapping fields of a typed record (`entries=redact` from
  `_dataclass_field`) hold data keys. Each value stays under the record's
  owner with an empty container, so a state named `name` or `title` keeps
  its uuid, and a room under `token_data` is still judged as a `Room` by its
  class.
* Caller dicts keep the owner-hint rules, with one change. The new public
  `redaction.holds_entries(container)` names the structure's entry sections
  (`rooms`, `categories`, `controls`, `all_controls`, `message_center`). An
  entry key inside one of them no longer overrides the section's owner. The
  set is pinned against the `Mapping[str, <dataclass>]` fields of
  `Structure`, found with `typing.get_type_hints`.
* `redaction._CLASS_OWNERS` includes the allow-listed owners. A
  `@dataclass` subclass of `Structure`, or of any allow-listed record, now
  resolves to its base's list. Before this, it resolved to its own
  unregistered name. For `Structure` that meant the old dict path, and the
  field it grew plus every typed room inside it leaked (my probe, the same
  class as finding 1). Other allow-listed records were refused, and their
  subclasses now publish with markers.

Failing on `481f4de`: all eight item-1 tests above, run with
`PYTHONPATH=<git archive 481f4de>/src`, gave `8 failed, 118 passed`. The
shape guard `test_the_redacted_structure_keeps_the_lean_view_shape` passes on
both, as intended.

Non-vacuous. Each mutant was applied to the worktree, the redaction and
contract suites were run, and the file was restored:

* `Non-vacuous: reverting the typed walk in _convert_object fails` the two
  typed-floor tests, `test_parsed_names_under_a_colliding_key_never_reach_the_payload`,
  `test_the_integration_device_entry_of_a_colliding_control_carries_no_project_text`,
  `test_real_control_states_publish_their_uuids_under_floor_spelled_names`
  and `test_a_structure_subclass_is_judged_by_the_structure_allow_list`
  (6 failed).
* `Non-vacuous: reverting holds_entries in _convert_mapping fails test_a_lean_view_under_a_colliding_key_keeps_its_section_owner`.
* `Non-vacuous: reverting entries=redact on typed mapping fields fails test_the_integration_device_entry_of_a_colliding_control_carries_no_project_text and test_real_control_states_publish_their_uuids_under_floor_spelled_names`.
* `Non-vacuous: reverting the allow-listed owners in _CLASS_OWNERS fails test_a_structure_subclass_is_judged_by_the_structure_allow_list`.

Integration probe (the review's device-diagnostics case):

* Setup: a scratch copy of the integration at `2985a71` with one extra test.
  It took the real `hass` fixture and the B.16 house, plus a room and a
  `Switch` under file key `token_data`, both named with a sentinel, and
  state names `active` and `name`. It called `async_get_device_diagnostics`
  for that device.
* With the library at `481f4de`: failed,
  `assert 'P5C-PROJECT-TEXT-SENTINEL' == '[redacted]'`.
* With this branch: `1 passed`. The control name and room name were the
  marker, and the `name` state kept its uuid.
* The library-side mirror is
  `test_the_integration_device_entry_of_a_colliding_control_carries_no_project_text`.
  It does what `diagnostics._redacted_control_payload` does:
  `redacted_payload(structure)["all_controls"][uuid]`.

G2 stays green. The integration's
`tests/unsupported/test_unsupported.py::test_the_snippet_is_shape_only_and_carries_no_project_text`
passed in the full integration run below. Real control state maps keep their
uuids under floor-spelled names (`name`, `title`, `message`, `user`, `host`)
on both the structure path and the bare-control path.

## 2. Minor 2 — G4 parity both directions (`afcd30a`)

The test now asserts `shown == _VISIBLE_FIELDS[cls.__name__]`, a per-record
expected set written in the test (its own oracle, not read from
`_ALLOWED_FIELDS`). The repr check stays. The docstring now names the six
records and says `Target` publishes by marks and is not covered.

This is a test-only fix, so the test passes on `481f4de`, whose allow-lists
are right. The defect was the test's blindness:
`Non-vacuous: dropping "local" from the api_key_info allow-list fails test_a_field_a_consumer_subclass_adds_to_a_secret_record_carries_the_marker[ApiKeyInfo]`.
The review measured that the old test passed this same mutant.

## 3. Gates (head `afcd30a`, all `--frozen`, pytest `-p no:cacheprovider`)

```
uv run --frozen pytest -q                 3925 passed in 421.52s (0:07:01), rc 0
uv run --frozen python scripts/check_coverage.py
                                          check_coverage: OK - all 62 modules are above 95.00 %., rc 0
uv run --frozen mypy                      Success: no issues found in 182 source files
uv run --frozen ruff check                All checks passed!
uv run --frozen ruff format --check       183 files already formatted
uv run --frozen prek run --all-files      18 hooks Passed, rc 0
PROVENANCE_TARGETS="src tests" PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml \
  uv run --frozen --no-sync scripts/provenance/run_gate.sh
                                          scan similarity: ran, flagged 1   (tests/controls/test_weather.py, untouched; as in P.5a/P.5b)
                                          scan citations: ran, flagged 18   (unchanged)
                                          report-only, rc 0
```

Integration suite (`~/github/wt/P.2/ha-loxone-miniserver` at `2985a71`):

* Setup: run in place, read only, with the integration's `.venv`,
  `PYTHONPATH=~/github/wt/P.5/aioloxone/src`, `PYTHONDONTWRITEBYTECODE=1`,
  `-p no:cacheprovider` and `--no-cov`. `git status --short` was identical
  before and after.
* The override took effect: `aioloxone.redaction.__file__` resolved to this
  worktree.
* Result: `2 failed, 2167 passed, 7 skipped in 409.02s`. Both failures,
  `tests/parity/test_entity_contract.py::test_the_contract_file_is_current`
  and `tests/parity/test_parity.py::test_the_snapshot_is_the_generator_output`,
  launch `scripts/gen_*.py` relative to the working directory. That run's
  cwd was the P.5 directory: `can't open file '.../wt/P.5/scripts/gen_entity_contract.py'`.
* Rerun of those two with cwd set to the integration: `2 passed`.

## 4. Notes

1. `holds_entries` is a new public name in this unreleased branch, listed in
   the CHANGELOG with the behaviour changes. One change could surprise a
   caller: a subclass of an allow-listed record used to be refused and is
   now published with markers.
2. No protected path edited and no owner patch queued. Commits carry no
   trailers. No amend, rebase or push.
3. Not verified: Python 3.13 (the venv is 3.14).

# P.5d — fix round for the P.5c re-review (2026-12-06)

Brief: `~/github/wt/opencode/P.5d-prompt.md`. Review: `P.5c-review.md`
(FIX FIRST, items 1–3). Orchestrator design decision: redaction under
`redact=True` is fail-closed and schema-driven — no more special cases.

## 1. The fail-closed rule (`12322a1`)

`src/aioloxone/contract.py`:

* `_convert_object` under `redact=True` goes to the new
  `_convert_owned_record`: a dataclass whose **exact** class is defined in
  the `aioloxone` package (`_library_owned`) is walked by its declared fields
  (`_convert_dataclass`, which still refuses unregistered owners and applies
  the allow-list and the floor). Anything else — a consumer subclass of any
  library record, a consumer dataclass, any object with its own
  `to_jsonable()` — raises the existing `TypeError` ("… has no registered
  redaction owner …", the class name only); a consumer subclass of a
  never-serialised record keeps the "never serialised" refusal. A
  `to_jsonable()` is never asked under `redact=True`. The P.5c
  `published=frozenset(view)` path is gone; the structure's lean-view
  exclusion of `index` is the fixed table `_LEAN_OMITTED`, and `raw` and
  `details` stay whole-document blocks. Unredacted serialisation is
  unchanged (lean view first, then fields).
* Item 1: `_dataclass_field` passes `entries=True` only for fields
  `redaction.holds_keyed_entries(owner, field)` names (new public helper,
  table `_KEYED_FIELDS`: the structure's five record maps and the `states`
  maps of control, global states, message-center entry, weather server and
  snapshot). Ordinary mapping fields keep `owner_hint` and container rules.
* Item 3: in `_convert_mapping` under `redact=True`, keyed-entry keys are
  data and are walked before the raw-block and whole-personal-section
  checks. The whole-section rule now only meets a `mediaServer` reached as
  a document key (the raw section).

Tests (`tests/test_redaction.py` unless noted). Tests that pinned P.5c's
"subclass judged by its base's list" behaviour were rewritten to pin the
refusal; the allow-list and floor pins now use the library's own `Room`
with a monkeypatched rule table instead of a consumer subclass.

| Probe (review) | Test |
|---|---|
| P.5c 1: `Target` subclass + `metadata` dict, direct and in dict/list/tuple, both APIs | `test_a_consumer_target_subclass_with_a_metadata_dict_is_refused` |
| P.5c 1: ordinary mapping field keeps owner rules; `states` keeps uuids | `test_an_ordinary_mapping_field_keeps_the_owner_rules` |
| P.5c 2: `Room` subclass with substituted `image` view → refused; unredacted keeps projection | `test_a_room_subclass_whose_lean_view_substitutes_a_value_is_refused` |
| P.5c 2: `Structure` subclass whose view filters rooms → refused | `test_a_structure_subclass_whose_lean_view_filters_rooms_is_refused` |
| Foreign non-dataclass `to_jsonable()` | `test_an_object_with_its_own_view_is_refused_under_redact`; `tests/test_contract.py::test_an_object_with_a_lean_view_is_asked_before_its_fields_are_walked`, `::test_snapshot_structure_uses_the_lean_view_only` |
| P.5c 3: control/room/category/message-center keyed `mediaServer`, `raw`, `details` | `test_a_control_keyed_like_a_raw_section_stays_a_control[mediaServer|raw|details]` |
| Raw `mediaServer` section still marked whole | `test_the_raw_media_server_section_is_still_marked_whole` |
| P.5b 1: room subclass with `title` in a structure / in a snapshot | `test_a_room_subclass_inside_a_structure_is_refused`, `test_a_room_subclass_inside_a_snapshot_structure_is_refused` |
| Library room in structure, snapshot, list-wrapped snapshot; snapshot state map | `test_the_library_room_inside_a_structure_and_a_snapshot_is_marked` |
| Structure subclass | `test_a_structure_subclass_is_refused` |
| Colliding keys (`token_data`) | `test_parsed_names_under_a_colliding_key_never_reach_the_payload`, `test_a_lean_view_under_a_colliding_key_keeps_its_section_owner`, `test_the_integration_device_entry_of_a_colliding_control_carries_no_project_text` (unchanged, pass) |
| State uuids under floor-spelled names | `test_real_control_states_publish_their_uuids_under_floor_spelled_names` (unchanged, pass) |
| G2 shape-only snippet | `test_the_never_shown_floor_applies_to_dataclass_fields_only` (unchanged); integration `tests/unsupported/test_unsupported.py::test_the_snippet_is_shape_only_and_carries_no_project_text` (in the full run below) |
| Consumer subclasses of the six secret records | `test_a_consumer_subclass_of_a_secret_record_is_refused[×6]` |
| G4 both directions on the exact records | `test_a_secret_record_publishes_exactly_its_visible_fields[×6]` |
| Allow-list / floor (M6, M7) | `test_a_field_an_allow_listed_record_does_not_list_carries_the_marker`, `test_the_never_shown_floor_marks_a_field_no_table_marks` |
| Stand-in class spelled `Control` | `test_raw_document_blocks_are_never_copied` (now uses the model's `Control`, and pins that the stand-in is refused) |

Non-vacuity (each mutation applied in place, `tests/test_redaction.py tests/test_contract.py --no-cov`, then restored with `git checkout`):

```
Ma  entry-keys-first branch disabled          3 failed, 206 passed  test_a_control_keyed_like_a_raw_section_stays_a_control[mediaServer|raw|details]
Mb  entries=redact (the P.5c defect)          1 failed, 208 passed  test_an_ordinary_mapping_field_keeps_the_owner_rules
Mc  _library_owned -> True                    12+ failed            every *_is_refused subclass test, test_raw_document_blocks_are_never_copied
Md  foreign to_jsonable() not refused         2 failed, 207 passed  test_an_object_with_its_own_view_is_refused_under_redact, test_contract::test_snapshot_structure_uses_the_lean_view_only
M6  is_allowed_field -> True                  1 failed, 208 passed  test_a_field_an_allow_listed_record_does_not_list_carries_the_marker
M7  is_never_shown_field -> False             1 failed, 208 passed  test_the_never_shown_floor_marks_a_field_no_table_marks
G4  drop "local" from api_key_info            1 failed, 142 passed  test_a_secret_record_publishes_exactly_its_visible_fields[ApiKeyInfo]
```

Non-vacuous: reverting `entries=keyed` to `entries=redact` fails
`tests/test_redaction.py::test_an_ordinary_mapping_field_keeps_the_owner_rules`;
removing the entry-keys-first branch fails
`tests/test_redaction.py::test_a_control_keyed_like_a_raw_section_stays_a_control`;
accepting non-library types fails
`tests/test_redaction.py::test_a_consumer_target_subclass_with_a_metadata_dict_is_refused`.

## 2. Docs (`9885602`)

`CHANGELOG.md` `## Unreleased`: the P.5c sentence "a subclass … is now
judged by its base's list" and the P.5b "a field your own subclass … adds
arrives as the marker" were false under the new rule and are replaced; new
entries state the fail-closed rule (flagged **breaking** for `redact=True`
callers passing their own types), the keyed-map rule and the
`mediaServer`-keyed entry fix. `docs/contract.md` §Serialisation gains the
fail-closed paragraph; the `to_jsonable` docstring says the view is asked
only unredacted.

## 3. Integration device diagnostics probe

Read-only against `~/github/wt/P.2/ha-loxone-miniserver` at `2985a71`. The
probe test lives outside both repositories (session scratchpad), runs with
the integration's `.venv`, the real `hass` fixture, `PYTHONPATH=<P.5 worktree>/src:<integration>`,
and calls `custom_components.loxone_miniserver.diagnostics.async_get_device_diagnostics`
with a synthetic parsed structure whose control is filed under the key.
It asserts the library path is this worktree, `payload["control"]` is a
dict, the control/room/category names are `[redacted]`, `states` equals the
synthetic state-uuid map (including `name`/`title`), and the sentinel is
absent. It is mirrored in the library as
`test_a_control_keyed_like_a_raw_section_stays_a_control`.

```
library at 9885602 (tip):   3 passed in 0.38s            (path check, mediaServer, token_data)
library at f5930da (P.5c):  1 failed, 2 passed in 0.45s  FAILED ...[mediaServer]: isinstance('[redacted]', dict) is False
```

## 4. Gates (head `9885602`, all `--frozen`, pytest `-p no:cacheprovider`)

```
uv run --frozen pytest -q -p no:cacheprovider                3942 passed in 451.49s (0:07:31)
uv run --frozen python scripts/check_coverage.py             check_coverage: OK - all 62 modules are above 95.00 %.
                                                             contract.py 99.60 %, redaction.py 100.00 %, structure/model.py 100.00 %
uv run --frozen mypy                                         Success: no issues found in 182 source files
uv run --frozen ruff check                                   All checks passed!
uv run --frozen ruff format --check                          183 files already formatted
uv run --frozen prek run --all-files                         every hook Passed (incl. mypy --strict, protected files,
                                                             guard parity, agent files, provenance gate, pytest fast subset)
PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
                                                             scan similarity: ran, flagged 0
                                                             scan citations: ran, flagged 18 (pre-existing; this round's
                                                             changed files' hits are all in CHANGELOG lines >= 473, untouched)
                                                             report-only, rc 0
```

Integration suite (`~/github/wt/P.2/ha-loxone-miniserver` at `2985a71`,
read only, integration `.venv`, `PYTHONPATH=<P.5 worktree>/src:<integration>`,
`uv --directory <integration>`, `-p no:cacheprovider --no-cov`):

```
472 snapshots passed.
2169 passed, 7 skipped, 7 warnings in 435.17s (0:07:15)
```

`git -C <integration> status --short` was empty afterwards.

## 5. Notes

1. Behaviour change for callers: under `redact=True`, consumer subclasses
   and custom `to_jsonable()` objects are now refused (P.5c published a
   subclass with markers; P.5b–P.5c redacted a foreign view as plain data).
   Plain JSON data is unaffected. In a caller's plain lean dict a control's
   state named `name` is still marked (plain data has no class, so keys are
   judged by spelling); the typed walk keeps it. That is over-redaction in
   the plain path, pre-existing, not changed here.
2. New public name: `aioloxone.redaction.holds_keyed_entries`.
3. While the full library suite ran in the background, the G4 mutation was
   applied to `redaction.py` for about two seconds and restored; the full
   run reported no failure.
4. No protected path edited, no owner patch queued. Commits carry no
   trailers. No amend, rebase or push. Python 3.13 not verified (venv 3.14).

# P.5e — fix round for the P.5d re-review (2026-12-06)

Brief: `~/github/wt/opencode/P.5e-prompt.md`. Review: `P.5d-review.md` (FIX FIRST,
items 1–6). Base `9e92c4b`, head `4cff3cd` before this report. Threat model as
the orchestrator decided it: redaction protects against **accidental** exposure
through the library's own types and documented paths (diagnostics, recordings,
logs, reprs); it is not a sandbox against consumer code written to defeat it.
It is written into `docs/contract.md` §Serialisation and the
`aioloxone.redaction` module docstring.

## 1. Item 1 (CRITICAL): plain documents keep the P.5c rules (`1e42941`)

`_convert_mapping` takes the "entry key is data, judge it before the raw-block
and whole-section rules" branch only for a **typed** record's mapping field
(`entries=True`, from `holds_keyed_entries`). A plain document under
`holds_entries(container)` goes back to the P.5c order: an entry keyed
`mediaServer` is marked whole, `raw`/`details` entries are left out, and the
other keys still keep the section's owner.

* `tests/test_redaction.py::test_a_plain_document_keeps_the_raw_section_rules_under_entry_keys`:
  the review's probe (controls keyed `mediaServer`/`raw`/`details`, each with a
  private `host`, plus a top-level `mediaServer`), through both serializers.
* `tests/cli/test_record.py::test_a_recording_never_writes_a_host_filed_under_a_raw_section_key`:
  `build_entry` then `write_entry` on `house()` plus the three entries, reading
  every written file back. No host is written, `controls.mediaServer` is fully marked, and `raw`/`details` are absent.
* `test_a_control_keyed_like_a_raw_section_stays_a_control[×3]`: the typed
  half is unchanged. Its plain lean-dict half pinned P.5d's behaviour, so it now
  pins the restored rule: marked whole for `mediaServer`, dropped for the other two.

## 2. Items 2–5 (`bdf9e2f`, `4cff3cd`)

* Item 2, registration by class identity: `_library_records()` (cached, lazy
  imports because those modules import `contract`) is the registry. It holds the contract's
  own dataclasses (`_CONTRACT_RECORDS`, read from this module's namespace), every
  `CONTROL_TYPES` value, `Control`, the two control classes that are not in that table
  (`shading.Central`, `lighting.LightControllerSwitch`), the structure-model records,
  `Restrictions`, `FormatInfo`, `MessageCenter`, `NfcAccessEvent`, `Salt`,
  `SessionKey`, `DialTarget` and `ApiKeyInfo`. `_convert_owned_record` publishes a record only when
  `type(node) in _library_records()`. `_library_owned` (module-label check) is
  gone. The unredacted lean-view exclusion of contract shapes is identity-based too.
  `test_the_record_registry_is_every_library_record_with_a_registered_owner` scans
  every `aioloxone` module. The registry must equal the set of library dataclasses whose owner is registered and not
  refused in every mode. That test found the two control classes missing from the first draft.
* Item 3, exact built-ins: `_refuse_custom_type` runs under `redact=True` after
  the marked-field check and before any data path. It reads only `type(node)`. Types that pass:
  `NoneType bool int float str dict list tuple`, plus `MappingProxyType` (the
  parser's read-only views), `datetime` (naive is still refused by the scalar
  path), the registered records and the enums defined in the registered records'
  modules (`_library_enums`, by identity from those namespaces). Exact
  `bytes/bytearray/memoryview/set/frozenset` pass through to their existing messages. Any other subclass of
  `str int float datetime Mapping list tuple`, or a class declaring
  `to_jsonable`, raises the unregistered-record `TypeError` with only the class name.
* Item 4, no descriptor runs: `_declares_lean_view` and `_own_lean_view` use
  `inspect.getattr_static` on the class. Only a plain function counts as a view
  (bound with `functools.partial`). A property is never executed in either mode.
  Unredacted, such an object is refused as outside the contract.
* Item 5: `test_the_never_shown_floor_marks_each_text_name_on_its_own[name|message|title]`
  registers a test-only `FloorProbe` record through the monkeypatched registry. It allow-lists all of
  its fields and no table marks them, so only the floor marks them.
  `test_a_secret_record_publishes_exactly_its_visible_fields[×6]` now also asserts
  `has_allow_list(owner_of(record))`.

| Review probe | Test |
|---|---|
| 2: consumer `Target` subclass labelled `aioloxone.contract`, direct and in dict/list/tuple, both APIs | `test_a_consumer_target_subclass_labelled_with_the_library_module_is_refused` |
| 2: consumer `Room` labelled `aioloxone.structure.model` in a typed room map in a snapshot | `test_a_consumer_room_labelled_with_the_library_module_is_refused_inside_a_snapshot` |
| 3: dict/list/tuple/str subclasses with lean views, a plain dict subclass, a foreign `Mapping` holding a `Room` (its `__getitem__`/`__iter__` never run) | `test_a_custom_container_or_scalar_is_refused_before_its_data_is_read[×6]` |
| 3: plain wrappers, `MappingProxyType`, a parsed structure still publish | `test_the_exact_built_ins_and_the_parsers_read_only_views_still_publish` |
| 4: property `to_jsonable` raising `TypeError(<sentinel>)`, both modes, at depth; never executed | `test_a_descriptor_backed_view_is_never_executed_and_never_quoted` |
| set / foreign object keep their own messages under redact | `test_a_foreign_object_and_a_set_keep_their_own_refusals_under_redact` |

Every new or changed test fails on `9e92c4b`. Setup: a scratch copy of `src/`
with `contract.py` from `git cat-file -p 9e92c4b:src/aioloxone/contract.py`,
`PYTHONPATH=<copy>`, `tests/test_redaction.py tests/cli/test_record.py`. The
worktree was not touched. Result: `18 failed, 164 passed`. The failures were
the 3 floor cases, the 3 typed/plain `…stays_a_control` cases, the plain-document
probe, both labelled-class tests, the 6 custom-type cases, the descriptor test,
the registry test and the recorder test. The floor cases fail there only because
the registry does not exist. Their real proof is M5a–c below.

Mutation runs on the current code. Each ran in a scratch copy of `src/` via
`PYTHONPATH`, with the worktree untouched:

```
M1  typed-only entry shortcut -> every keyed section   5 failed  …stays_a_control[mediaServer|raw|details], test_a_plain_document_keeps_the_raw_section_rules_under_entry_keys, cli/test_record.py::test_a_recording_never_writes_a_host_filed_under_a_raw_section_key
M2  registry also accepts an aioloxone.* module label   2 failed  test_a_consumer_target_subclass_labelled_…, test_a_consumer_room_labelled_…_inside_a_snapshot
M3  _refuse_custom_type call removed                    6 failed  test_a_custom_container_or_scalar_is_refused_before_its_data_is_read[×6]
M4  lean view looked up with getattr again              2 failed  test_an_object_with_its_own_view_is_refused_under_redact, test_a_descriptor_backed_view_is_never_executed_and_never_quoted
M5a floor without "name"                                2 failed  test_the_never_shown_floor_marks_a_field_no_table_marks, …each_text_name_on_its_own[name]
M5b floor without "message"                             1 failed  …each_text_name_on_its_own[message]
M5c floor without "title"                               1 failed  …each_text_name_on_its_own[title]
M5d all six G4 allow-lists deleted                      6 failed  test_a_secret_record_publishes_exactly_its_visible_fields[×6]
```

Non-vacuous: reverting the typed-only shortcut fails
`tests/cli/test_record.py::test_a_recording_never_writes_a_host_filed_under_a_raw_section_key`.
Accepting a module label fails
`tests/test_redaction.py::test_a_consumer_target_subclass_labelled_with_the_library_module_is_refused`.
Removing the type check fails `test_a_custom_container_or_scalar_is_refused_before_its_data_is_read`.
Restoring `getattr` fails `test_a_descriptor_backed_view_is_never_executed_and_never_quoted`.
Each floor name and the G4 lists are pinned by M5a–d.

## 3. Item 6 and the threat model: docs (`bbb7ef9`)

`docs/contract.md` §Serialisation gains the threat-model paragraph. The
fail-closed paragraph now covers class identity, the exact built-ins, the
no-descriptor lookup, and the statement that refusal applies to values the
serializer would otherwise publish (values under marked fields, raw blocks or raw personal
sections are dropped or marked, not refused). It also says plain documents keep the
whole-section and raw-block rules under every key. The `aioloxone.redaction`
module docstring states the same threat model. `CHANGELOG.md` `## Unreleased`
records the plain-document rule for recordings. It flags the refusal of custom
containers and scalars as **breaking** for `redact=True` callers, and it records
that a `to_jsonable` property is no longer run in either mode.

## 4. Gates (head `4cff3cd`, all `--frozen`, pytest `-p no:cacheprovider`)

```
uv run --frozen pytest -q -p no:cacheprovider                3959 passed in 505.41s (0:08:25)
uv run --frozen python scripts/check_coverage.py             check_coverage: OK - all 62 modules are above 95.00 %.
                                                             contract.py 99 % (missing 1441: the unregistered refusal
                                                             inside _convert_dataclass, now reached first by the registry)
uv run --frozen mypy                                         Success: no issues found in 182 source files
uv run --frozen ruff check                                   All checks passed!
uv run --frozen ruff format --check                          183 files already formatted
uv run --frozen prek run --all-files                         rc 0, 18 hooks Passed, none failed
PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
                                                             scan similarity: ran, flagged 0
                                                             scan citations: ran, flagged 18 (pre-existing, all under
                                                             tests/meta and tests/r3; none in a file this round touched)
                                                             report-only, rc 0
```

Integration suite (`~/github/wt/P.2/ha-loxone-miniserver` at `2985a71`, read only,
integration `.venv`, `PYTHONPATH=<P.5 worktree>/src:<integration>`,
`PYTHONDONTWRITEBYTECODE=1`, `uv --directory <integration> run --frozen --no-sync`,
`-p no:cacheprovider --no-cov`). It ran at `bbb7ef9`; `4cff3cd` adds one library test only:

```
aioloxone loaded from <P.5 worktree>/src/aioloxone/__init__.py (registry present: True)
472 snapshots passed.
2169 passed, 7 skipped, 7 warnings in 523.39s (0:08:43)
```

`git -C <integration> status --short` was empty afterwards.

## 5. Notes

1. Behaviour changes for callers. Under `redact=True`, custom scalar and
   container types are refused (breaking, in the changelog). In both modes, a
   `to_jsonable` that is not a plain method on the class is no longer called,
   and an instance attribute named `to_jsonable` no longer counts as a view.
   Library enums that live outside the registered records' modules (for
   example `structure.index.CommandTarget`, the fake server's enums) would be
   refused under `redact=True`. None of them reach a registered record's
   fields today.
2. The orchestrator's spot check that the round regressed the plain path
   (P.5d review item 1) was right. The P.5d plain-lean-dict assertion in
   `test_a_control_keyed_like_a_raw_section_stays_a_control` encoded the leak and is reversed.
3. An attempt to swap `contract.py` in place for the 9e92c4b comparison was
   refused by the session's permission classifier. The comparison and all
   mutations were then run on scratch copies of `src/` instead, so the worktree
   was never modified for them.
4. No protected path edited, no owner patch queued, no new dependency, no new
   public name. Commits carry no trailers. No amend, rebase or push. Python 3.13
   not verified (venv 3.14).
