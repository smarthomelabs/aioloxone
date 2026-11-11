# WP-A.15c report: the record checklist, and the shapes review A.15b found

- **Branch:** `wp/A.15c-record-checklist-and-shapes`, in the worktree `.wt/A.15c`.
- **Base:** cut from `main` at `43444eb`, the merge of WP-A.15b. At cut time `main` had no newer commit; the CHANGELOG commit had not landed yet.
- **State:** not merged, and nothing pushed.
- **No hardware or network:**
  - no live device was contacted;
  - no discovery ran;
  - `~/github/loxone-mac` was not read.
- **Test data:** synthetic values only.
- **Source:** the follow-ups in `/tmp/claude-501/r3-review/A.15b-review.md`.

## Commits

```
<this report>  docs(rework): WP-A.15c run report
69a0cc1  docs(record): a step-by-step manual pass in the record checklist
31b187a  fix(anonymise): catch the shapes review A.15b found in structural strings
```

## 1. Checklist (`scripts/record-checklist.md` §3a and §4)

**§3a is now an 11-step manual pass.** The owner reads every string value in each of these places:

1. `rooms`: fields other than `name` and `uuid`, `image` included.
2. `cats`: the same.
3. `controls`: every field other than `name`, `type`, `uuidAction`, `room`, `cat` and the `states` uuids. This includes `defaultIcon`, `image` and `statistic` with its `outputs`.
4. `subControls`: the same fields as `controls`.
5. `messageCenter`.
6. `weatherServer`, except `format` and the `weatherFieldTypes` labels.
7. `globalStates`.
8. `operatingModes`.
9. `times`, `autopilot`, `modes` and `roomGroups`.
10. Any other top-level section.
11. `msInfo`, with what is allowed to stay listed.

**What the tool catches is now stated precisely.** "Addresses" now reads *IP addresses (not postal addresses)*. The other caught shapes are listed: MACs of any vendor, phone forms, IBAN, the national register number and e-mail addresses.

**What it does not catch is now listed explicitly:**
- postal addresses;
- licence plates;
- coordinates written in text;
- e-mail addresses written out (`at`/`dot`, `[at]`);
- names inside sentences;
- comma-written phones (this follows from the comma-decimal rule);
- tokens and base64;
- an IP address in a `version` or `firmware` field.

These shapes, from the review's "not detected" list, are now caught and so are no longer listed:
- an IPv4 address followed by a full stop;
- Unicode spaces and dashes in phones, and phones glued to a prefix;
- IBANs and national register numbers;
- other vendors' MACs.

**§4 now decodes the text tables.** It gives a copy-paste snippet built on `load_corpus` and `to_expected`; I verified it on a shipped corpus entry. The owner checks that:
- every kept value is a `Text …` pseudonym, a measurement or a clock time;
- no kept number is recognisable: a code, a PIN, a latitude or longitude, part of a phone number;
- the NFC reader's state uuids carry no text.

## 2. Code fixes

Each fix applies in both `scrub_text` and the self-check shape scan, so a recording that still carries one of these shapes is refused.

| Review id | Fix |
|---|---|
| L1 | `_IPV4` ends with `(?!\d\|\.\d)`, so `10.0.1.77.` is caught |
| L2 | phone separators are any Unicode space (`\s`, so NBSP and thin space), `/`, `.`, `-`, U+2010–U+2015 and `()` |
| L3 | a phone candidate may start right after `:`, `.` or `/` that follows a letter: `tel:`, `GSM:`, `Tel.`, `Anna/` |
| L7 | `_IBAN`: a compact IBAN (`BE71096123456769`, generic `[A-Z]{2}\d{2}[A-Z0-9]{11,30}`), or one in groups of four |
| L8 | `_NATIONAL_NUMBER` (`85.07.30-033.28`, separators optional but at least one) is replaced before the phone/date logic runs, so the date exemption no longer hides it |
| L10 | `_DOTTED_MAC` (Cisco form), and `_BARE_MAC`: 12 bare hex digits holding at least one letter and one digit. That condition is the "unambiguous" rule: an all-digit run is a number and the digit-run rule takes it; 8 hex digits (`deadbeef`) is not a MAC |
| L14 | an unknown **number** in `msInfo` becomes `0`; `miniserverType` and `tempUnit`, the codes the structure model reads, are kept, and so are booleans |
| optional 8 | a key containing `firmware` is a version key, like `version`, so `17.2.8.28` stays text |
| optional 9 | `weatherFieldTypes[].name` is judged under an owner the rule set never marks, so `temperature` and the other labels are kept, and those words are no longer learned as names |

- **Unchanged:** the comma-decimal rule. `0475,1234` is still kept; the test pins this.
- **Over-redaction is pinned too:**
  - `2026-11-11 08:00:00`, `11.11.2026` and `1234,56 kWh on 11.11.2026` are kept;
  - `12345678 kWh`, `21,5 °C`, `deadbeef`, `IRoomControllerV2`, an icon path and `12:34.` are kept.

## 3. Tests

**Unit tests** (`tests/test_anonymise.py`):
- the review's L1, L2 (NBSP, thin space, en dash), L3 (`tel:`, `GSM:`, `Tel.`, `Anna/`), L7, L8 and L10 (bare, Cisco);
- own probes:
  - `gw 192.168.1.1. then`;
  - `fax:` with non-breaking hyphens;
  - a spaced Dutch IBAN;
  - `rr 850730 033 28`;
  - a sentence with a colon MAC and a dotted MAC.

Each probe is asserted twice: replaced by `scrub_text`, and refused by the shape scan. Separate tests cover over-redaction, `msInfo` numbers, `firmware` and `weatherFieldTypes`.

**Through the full `record` path** (`tests/cli/test_record.py::test_a15c_each_new_shape_stays_off_the_disk_wherever_it_sits`):
- **9 shapes**, each placed at once in a room's extra field, a category's extra field, a sub-control's extra field and `messageCenter`, and also pushed as a text state;
- an unknown `msInfo.phoneNumber` is included as well;
- **assertion:** the original is absent from every written file, both raw and JSON-escaped, and from the decoded frames.

## 4. Non-vacuity (each mutation restored afterwards)

| Mutation | Fails |
|---|---|
| `_IPV4` rejects a trailing dot again | 5, including the record case |
| ASCII-only phone separators | 10, including 2 record cases |
| no phone start after a letter and `:`/`.`/`/` | 12, including 2 record cases |
| IBAN not scrubbed | the scrub test and the record test (the recording refuses: `iban_shape`) |
| IBAN not in the shape scan | the shape-scan test |
| national register number not scrubbed | the scrub test and the record test (refused: `national_number_shape`) |
| bare MAC not scrubbed | the scrub test and the record test (refused: `mac_shape`) |
| dotted MAC not scrubbed | 2 scrub tests and the record test |
| unknown `msInfo` numbers kept | the unit test and all 9 record cases |
| `firmware` not a version key | `test_a15c_a_firmware_field_is_a_version_not_an_address` |
| `weatherFieldTypes` names pseudonymised again | `test_a15c_weather_field_type_names_are_protocol_labels` |

## 5. Commands

| Command | Result |
|---|---|
| `uv run pytest` | **3729 passed** (main: 3673) |
| `uv run mypy` | no issues, 179 files |
| ruff check and format | clean |
| `check_coverage.py` | pass; anonymise 96.73 %, `cli/record.py` 98.71 % |
| `uv run prek run --all-files` | exit 0 |
| `run_gate.sh --blocking --targets-file <3 changed src/tests files> --prerewrite 7de6aed` (unsandboxed) | **exit 0**, 0 flags |

The machine was heavily loaded (load average about 66), so the suite took 23 minutes. The first commit attempt failed its `pytest-fast` hook, because the checklist was edited in the worktree while the hooks were running. The commit was retried unchanged, with no `--no-verify`, and passed.

## CHANGELOG text (owner file; append to the anonymiser entry under `## Unreleased`)

> The anonymiser now also catches an IP address at the end of a sentence,
> phone numbers written with non-breaking spaces or dashes or glued to
> `tel:`/`GSM:`, IBANs, Belgian national register numbers and MAC addresses
> of any vendor, and replaces unknown numbers in the Miniserver's `msInfo`.
> Weather field labels such as `temperature` are kept. Before committing a
> recording, follow the step-by-step manual pass in
> `scripts/record-checklist.md`: it lists every place to read and the
> things no tool can recognise (postal addresses, licence plates, names in
> sentences, coordinates written in text).
