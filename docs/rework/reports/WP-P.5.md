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
