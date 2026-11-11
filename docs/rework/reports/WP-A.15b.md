# WP-A.15b report — anonymiser hardening before the owner's house recording

Branch `wp/A.15b-anonymiser-hardening` (worktree `.wt/A.15b`), cut from `main` `4c2478b`. Not merged, nothing pushed. No real network: discovery is untouched, and every test uses the fake kit. The source is the round-2 follow-ups in the A.15 review.

## Commits

```
<this report>  docs(rework): WP-A.15b run report
24424a1 refactor(cli): spell the redaction walk with match statements
b575d8f test(redaction): catch a second personal-field list under any name
2335b4b fix(anonymise): national phones, Unicode e-mails, kept-field shapes, TextInput
```

## Items

1. **National phones and Unicode e-mails.** Both patterns now apply in `scrub_text` *and* in the self-check shape scan.
   - **Phones:** 8 or more digits with space, `/`, `.`, `-` or parentheses between them, *and* either a leading `0`/`00` or at least 3 digit groups.
     - Caught: `0475 12 34 56`, `(03) 123 45 67`, `0475/12.34.56`, `0032 475 12 34 56`, `02-123.45.67`, `12 34 56 78`.
     - Not phones: dates (`2026-01-01 00:00:00`, `11.11.2026`), IPv4 addresses and versions. An IPv4 address splits a candidate.
   - **E-mail:** the pattern is Unicode-aware (`jörg@müller.de`, `élodie.dupont@exämple.be`).
   - **Still kept:** `4711 W`, `12:34`, `21.5 °C` and `1234567,8 €`.
   - **Deliberate call:** a comma is *not* a phone separator, because it is the Belgian decimal mark. So `0475,1234` is a measurement and is kept. A comma-written phone of 10 digits (`0475,123456`) has a fraction too long for a measurement, so it is pseudonymised anyway.
2. **Kept `msInfo` fields must have their own shape.**
   - `languageCode` must match `[A-Za-z]{2,3}([-_][A-Za-z]{2,4})?` (`en`, `nl-BE`, `DEU`).
   - `swVersion` must be a dotted version.
   - Anything else is pseudonymised as `Value …`.
3. **`TextInput.text` is a free-text state**, like the NFC reader's `codes`/`history` and the intercom `address`. It is always pseudonymised.
4. **Structural sections** (`messageCenter`, `weatherServer`, a control's own extra fields) go through `scrub_text`, which now has the new shapes. `scripts/record-checklist.md` §3a says that short names inside sentences cannot be detected automatically, and lists the exact strings the owner must read.
5. **Second personal-field list under any name.** The new guard `test_no_second_personal_field_list_exists_under_any_name` reads every set, list, tuple and dict-key literal in `src/`. It fails when one names two or more rule-set fields, in either spelling.
   - **What it found:** the recorder's camelCase→snake_case map. The CG-3 hook now converts every camelCase key to snake_case generically, with one section alias (`cats`), and restores the raw spelling by walking the original beside the redacted copy.
   - **What it exempts:** `testing/structures.py`, because it holds the synthetic device's document. This exemption is in the test, with its reason.
   - **Collateral change:** `anonymise.py`'s `msInfo` labels, address rule and coordinate rule are now derived from the rule set's field names instead of a literal list.

## Tests

| Item | Reviewer's failing probes | Own probes |
|---|---|---|
| 1 | `0475 12 34 56`, `(03) 123 45 67`, `jörg@müller.de`, `call Anna at 0475/123456` | `0475/12.34.56`, `0032 475 12 34 56`, `02-123.45.67`, `12 34 56 78`, `élodie.dupont@exämple.be`, `+32 (0)475 12 34 56` |
| 2 | `languageCode` = phone, `+32…`, `alice@gmail.com`, `10.0.1.5` | `Anna`, `nl BE`, `swVersion` = `17.2 Anna` or a phone |
| 3 | — | `Hi Jo, door open`, `21`, `Pa`, `12:34` in a TextInput |
| 4 | in `messageCenter`, `weatherServer` and a control's own field | each shape in each of the 3 places |
| 5 | — | a disguised `frozenset` and a disguised dict in a parsed source |

- **End to end:** `test_hardening_every_new_shape_stays_off_the_disk` records against the fake with a phone in `languageCode`, an IDN e-mail in `swVersion`, a phone in `messageCenter`, an IDN e-mail in `weatherServer`, a phone on a control's field, and a pushed TextInput sentence, national phone and IDN e-mail. None of them appears in any written file, raw or JSON-escaped, or in the decoded frames.
- **Regression checks:** measurements, clock times, dates, versions and addresses are not taken for phones.

## Non-vacuity (each mutation restored afterwards)

| Mutation | Fails |
|---|---|
| `scrub_text` without national phones | 29 tests: structural sections, text states, scrub, end to end |
| shape scan without national phones | 7 cases of `test_the_shape_scan_refuses_national_phones_and_unicode_emails` (the 3 e-mail cases still fail through `email_shape`) |
| the ASCII-only e-mail pattern | 11 tests |
| keep `languageCode`/`swVersion` whatever they hold | 8 cases of `test_kept_ms_info_fields_must_have_their_own_shape`, plus the end-to-end test |
| drop the TextInput row | `test_a_text_input_is_free_text_and_always_pseudonymised` |
| `frozenset({"serialNr", "projectName"})` added under an innocent name in `src/` | `test_no_second_personal_field_list_exists_under_any_name` |

## Commands

| Command | Result |
|---|---|
| `uv run pytest` | **3673 passed** |
| `uv run mypy` | no issues, 179 files |
| ruff check and format | clean |
| `check_coverage.py` | pass; anonymise 96.95 %, `cli/record.py` 98.7 % |
| `uv run prek run --all-files` | exit 0 |
| `run_gate.sh --blocking --targets-file <5 changed src/tests files> --prerewrite 7de6aed` (unsandboxed) | **exit 0**, 0 flags |

The first gate run flagged `cli/record.py`: a prerewrite shape match of 1.59 % on the generic recursive dict/list walk. It was rewritten with `match` statements in `24424a1`. The allowlist is untouched.

## CHANGELOG text (owner file, for `## Unreleased` → `### Added`, appended to the anonymiser entry)

> The anonymiser also recognises national phone numbers (`0475 12 34 56`,
> `(03) 123 45 67`, `0032 475 12 34 56`) and e-mail addresses with accents
> (`jörg@müller.de`) wherever they appear, keeps a language code or
> firmware version only when it looks like one, and always replaces what a
> `TextInput` holds. A number written with a decimal comma (`0475,1234`)
> is treated as a measurement. Names inside free sentences cannot be
> recognised automatically; `scripts/record-checklist.md` lists exactly
> where to read them before a recording is committed.
