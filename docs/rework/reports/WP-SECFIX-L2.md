# WP SECFIX-L2: leaks (SL-1, SL-2, SL-4, SL-5, SL-6)

Base `e0c8a53` (v0.3.0), branch `wp/SECFIX-L2-leaks`. No network, no hardware, `uv run --frozen`
throughout, `-p no:cacheprovider` for pytest. Severities are the verifier's.

No breaking API change: no name, signature or exception type changed. What changed is log text, `repr`
text, one error message, and which values arrive redacted. All of it is in `CHANGELOG.md` `## Unreleased`,
under Security.

## Per finding

Every "fails on the old source" line below was run: the source files of the finding were put back to their
previous revision, the new tests run and seen to fail, and the fix restored.

### SL-1 (high): command text in the DEBUG log and in `Send`'s `repr` — `bd6fa0b`

- `command_for_log` (`src/aioloxone/protocol/commands.py`) is now an allow-list. It prints the route prefix, a
  known command word, the uuid of an `io`/`ios` command when it is spelled as one, and the fixed
  `securedDetails` action. Everything behind that is one `***`; an unknown word is `***` as a whole.
  `Send.__repr__` uses the same function.
- This also hides the client identity, which `docs/spec/auth.md` §4.3 already says is not logged.
- Tests: `tests/protocol/test_commands.py::test_command_for_log_prints_the_route_and_the_uuid_only`,
  `::test_command_for_log_masks_what_it_does_not_know`, and end to end
  `tests/transport/test_session.py::test_no_command_argument_reaches_the_debug_log`.
- Non-vacuous: reverting `commands.py` fails 8 tests, these three functions among them.
- Changed expectations: the old tests pinned the user, permission, client identity and action as visible. That
  was the defect. `docs/protocol/auth.md` described the old behaviour and is updated.
- Cost: `On` and `Off` are masked too, so the log no longer says which action was sent.

### SL-2 (medium): raw `repr` of replies, tables and the recorder tap — `32c3554`

- `field(repr=False)` on `LLResponse.control` and `.value`, `HtmlError.text`, `TextReply.text`, `TextFile.text`,
  `StateEntry.value`, `TextEntry.text`, `TappedFrame.data`, `FrameTap.frames` and `FrameTap._pending`.
- Three of these go beyond the verifier's list: `control` (the echo of a token command carries its hash),
  `HtmlError.text` (a device page), and `StateEntry.value` (a numeric credential, see SL-4).
- Tests: `tests/protocol/test_ll.py::test_no_reply_prints_what_the_device_sent`,
  `tests/protocol/test_messages.py::test_no_carrier_prints_its_payload`,
  `tests/cli/test_record.py::test_the_tap_never_prints_a_raw_frame`.
- Non-vacuous: reverting the four source files fails all 8 cases.

### SL-4 (medium): a credential state on another carrier — `de0b715`

- The redaction runs in `MiniserverClient._apply_state`, which every value- and text-table state passes. The text
  event takes the value as it was stored. `_apply_structure` classifies the cached values again.
- `FakeClient` had the same gap and got the same fix, so a consumer's tests see what the client delivers.
- Tests: `tests/transport/test_session_failures.py::test_a_credential_on_the_value_table_is_never_cached_or_delivered_raw`,
  `::test_a_value_cached_before_its_structure_is_redacted_when_the_structure_is_applied`,
  `tests/testing/test_fake_client.py::test_a_credential_state_is_redacted_on_either_table`.
- Non-vacuous: reverting `session.py` fails the first two (3 cases); reverting `testing/client.py` fails the
  `135790.0` case of the third. Its text case passed before and guards the refactor.

### SL-5 (low): external text in read errors and log labels — `60cc536`

- A refused read repeats the control echo only when it is `jdev/sys/info` or `dev/sys/info`; otherwise the message
  says "the device read". The failed-read line names `jdev`, `dev`, `camimage` or `data`, else `other`.
- The unsolicited-reply line printed any word the reply carried. It now goes through `command_for_log`, as
  `docs/spec/transport.md` §9.2 asks.
- The existing LC-L.1-1 test still sees `dev/sys/info` in the message, unchanged.
- Tests: `tests/transport/test_reads.py::test_a_failed_read_repeats_neither_the_file_name_nor_the_echo`,
  `tests/transport/test_session_edges.py::test_reply_helpers` (extended).
- Non-vacuous: reverting `reads.py` and `session.py` fails both.

### SL-6 (medium): unlisted members of a learn result — `236be04`

- `_redact_element` (`src/aioloxone/structure/index.py`) lists what may show: `userUuid`, `deviceUuid`, a sentinel
  `id`, an empty `name`. Any other member keeps its key and gets the marker, which is what `docs/contract.md`
  §Serialisation does with an unlisted record field.
- Plain mappings given to `redacted_payload` are unchanged: `docs/contract.md` decides that on purpose.
- Test: `tests/structure/test_index.py::test_a_learn_result_member_the_document_does_not_name_is_marked`.
- Non-vacuous: reverting `index.py` fails it.

## Shared file with SECFIX-L1

`src/aioloxone/transport/session.py` is touched in four places, none of them in the dial or TLS code:
`_apply_structure`, `_apply_table_now` with `_redacted` (was `_redacted_text`), `_apply_state`, and `_describe`.
`src/aioloxone/transport/reads.py`: `_refused`, `_route_word` and two constants. `CHANGELOG.md` may conflict in
`## Unreleased`.

## Left as it is

- `SecuredRequest.action` still shows in that record's `repr`. No finding names it and no library path logs it.
- The credential rule covers the value and text tables. A daytimer or weather record for a credential uuid is
  delivered as it comes; nothing suggests a device sends one.
- `docs/spec/structure.md` SR-7.1 does not say what happens to an undocumented learn-result member. The code now
  marks it; a spec sentence would be a small follow-up.
- No protected path was needed, so there is no owner patch. There are no open questions.

## Gates

Run on `236be04`, before this report was added. Long output is cut to its last lines, and the benchmark
table's rules are left out.

The provenance gate is report-only and is **not** at 0: 5 similarity and 18 citation hits. None is in a file this
branch changes. Similarity: `src/aioloxone/__init__.py`, `controls/daytimer.py`, `errors.py`,
`testing/__init__.py` and `tests/transport/test_probe.py`. Citations: four guard test files under `tests/meta/`
and `tests/r3/`.

```text
236be04
$ uv run --frozen ruff check
All checks passed!
exit 0

$ uv run --frozen ruff format --check
205 files already formatted
exit 0

$ uv run --frozen mypy
Success: no issues found in 204 source files
exit 0

$ uv run --frozen pytest -q -p no:cacheprovider
Legend:
  Outliers: 1 Standard Deviation from Mean; 1.5 IQR (InterQuartile Range) from 1st Quartile and 3rd Quartile.
  OPS: Operations Per Second, computed as 1 / Mean
4939 passed in 340.68s (0:05:40)
exit 0

$ uv run --frozen python scripts/check_coverage.py
 100.00 %  src/aioloxone/testing/replay.py  (statements 27, missing 0)
 100.00 %  src/aioloxone/testing/server.py  (statements 1103, missing 0)
 100.00 %  src/aioloxone/testing/structures.py  (statements 30, missing 0)
 100.00 %  src/aioloxone/transport/__init__.py  (statements 7, missing 0)
 100.00 %  src/aioloxone/transport/cloud.py  (statements 195, missing 0)
 100.00 %  src/aioloxone/transport/http.py  (statements 139, missing 0)
 100.00 %  src/aioloxone/transport/policy.py  (statements 135, missing 0)
 100.00 %  src/aioloxone/transport/reads.py  (statements 190, missing 0)
  99.04 %  src/aioloxone/transport/rules.py  (statements 82, missing 0)
  96.41 %  src/aioloxone/transport/session.py  (statements 1297, missing 28)
  97.37 %  src/aioloxone/transport/supervisor.py  (statements 122, missing 1)
 100.00 %  src/aioloxone/transport/tuning.py  (statements 26, missing 0)
  98.31 %  src/aioloxone/transport/websocket.py  (statements 152, missing 3)

check_coverage: OK - all 67 modules are above 95.00 %.
exit 0

$ uv run --frozen prek run --all-files
check yaml...................................................................................Passed
check json...................................................................................Passed
check toml...................................................................................Passed
check for broken symlinks....................................................................Passed
check for added large files..................................................................Passed
detect private key...........................................................................Passed
fix end of files.............................................................................Passed
trim trailing whitespace.....................................................................Passed
ruff check...................................................................................Passed
ruff format..................................................................................Passed
Detect hardcoded secrets.....................................................................Passed
mypy --strict................................................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG).......................Passed
guard parity (scripts/guard/* against PARITY.sha256).........................................Passed
agent files in sync with AGENTS.md...........................................................Passed
agent files meta test........................................................................Passed
provenance gate (report-only until WP-R R.3).................................................Passed
pytest (fast subset, no network).............................................................Passed
exit 0

$ uv run --frozen --no-sync scripts/provenance/run_gate.sh
[term hits in tests/r3/test_guard_patch21_false_positives.py omitted]

provenance gate: summary
  scan similarity: ran, flagged 5
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
exit 0
```

## Round 2

Fixes for the review `WP-SECFIX-L2-r1`, on top of `0f3eadd`. Where this section and the text above differ,
this section holds: learn-result members, daytimer and weather records, and the SR-7.1 sentence changed.
No name, signature or exception type changed. No protected path was needed.

"Fails without it" was run each time, against the source as it was before that fix.

| Item | Commit | Change | Fails without it |
|---|---|---|---|
| 1 | `0b74462` | A decoder depth failure marks the learn result whole (SR-7.2). `_apply_structure` builds states and controls first, then installs all three together. | `tests/transport/test_session_failures.py::test_a_learn_result_nested_too_deep_neither_shows_nor_stops_the_reload`, `::test_a_structure_that_cannot_be_applied_changes_nothing` |
| 2 | `0439f1e` | A pass holds its tables until its structure is validated, releases them after `StructureChanged`, and discards them when it fails. | `tests/transport/test_structure_change.py::test_a_table_before_the_structure_check_waits_for_the_structure`, `::test_a_table_held_by_a_failed_pass_is_discarded` |
| 3 | `3011616` | `userUuid`/`deviceUuid` show a complete recognised id (SR-4.3) or the integer `0`; unknown members are dropped with their key. | `tests/structure/test_index.py::test_a_learn_result_member_the_document_does_not_name_is_dropped`, `::test_a_learn_result_uuid_member_shows_a_complete_uuid_or_zero_only` (24 of 30 cases; the other 6 are the valid and zero values) |
| 4 | `dad05c1` | Daytimer and weather records of a credential uuid are dropped; the rest of the table is delivered. | `tests/transport/test_session_edges.py::test_a_daytimer_or_weather_record_of_a_credential_is_dropped` |
| 5 | `ca50585` | A log line prints a uuid only in an exact grouping, and not when the `ios` hash slot holds a uuid. Reply routing is unchanged. | `tests/protocol/test_commands.py::test_command_for_log_masks_what_it_does_not_know` (4 new cases), `tests/transport/test_session_edges.py::test_reply_helpers` |
| 7 | `42804b6` | `FakeClient.push_text` stores and delivers text again. | `tests/testing/test_fake_client.py::test_push_text_always_delivers_text` (the two float cases) |
| 8 | `4a4bf29` | `CHANGELOG.md` and `docs/protocol/auth.md` name what still shows. | text only |
| 9 | `0b74462` | The offline test client uses a reserved `.invalid` host. | text only |

Spec edits to review:

- `docs/spec/transport.md` §7.7 and `docs/spec/structure.md` SR-7.1 each gained a sentence for items 2 and 3.
- Vectors SI-22 and SI-29 had `<uuid-user>` and `<uuid-device>` placeholders. Those are no uuids, so the stricter
  rule marks them. They now hold synthetic uuid-shaped values; the expected result is otherwise the same.

## Follow-up

- Review item 6 (out of scope, a contract question): the action text shows in the `repr` of `Command` and
  `SecuredRequest`, and in `redacted_payload(Command(...))`. The reviewer found no library log call that prints them.
- A value already queued for a slow subscriber when a new structure is applied keeps the old classification.
  Item 2 covers tables that arrive on the new pass, not that queue. Found by reading the code, not tested.

### Gates

Run on `4a4bf29`, before this section was added; output cut to its result lines. The provenance gate is
report-only and unchanged from round 1: 5 similarity and 18 citation hits. The 5 similarity files are the
same ones, none changed by this branch.

```text
$ uv run --frozen ruff check
All checks passed!
$ uv run --frozen ruff format --check
205 files already formatted
$ uv run --frozen mypy
Success: no issues found in 204 source files
$ uv run --frozen pytest -q -p no:cacheprovider
4987 passed in 470.30s (0:07:50)
$ uv run --frozen python scripts/check_coverage.py
 100.00 %  src/aioloxone/protocol/commands.py  (statements 194, missing 0)
 100.00 %  src/aioloxone/structure/index.py  (statements 162, missing 0)
  98.88 %  src/aioloxone/testing/client.py  (statements 554, missing 2)
  96.42 %  src/aioloxone/transport/session.py  (statements 1302, missing 28)
check_coverage: OK - all 67 modules are above 95.00 %.
$ uv run --frozen prek run --all-files
all 18 hooks Passed
$ uv run --frozen --no-sync scripts/provenance/run_gate.sh
  scan similarity: ran, flagged 5
  scan citations: ran, flagged 18
```
Every command exited 0.
