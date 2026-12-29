# WP SECFIX-L4 report

## Summary

Implemented the approved 0.3.1 hardening items against the fake Miniserver and
synthetic archives. No real host, LAN host or web service was contacted.
Connection-pass advancement, token transitions, retries and message-center
ids stayed unchanged. SL-9 changed how token metadata and refresh inputs
are converted. Round 2 also preserves absent rights and stored expiry.

## Items

- **SL-7 — bounded metadata and logical-body reads.** Added the shared bounded
  HTTP reader, applied it to bootstrap, cloud and one-time-key GETs, and added
  declared/cumulative frame-body limits. Commit `03c54faa7e`. Focused result:
  225 passed. The original five failures included two framing tests
  that stopped at monkeypatch setup on base. The other three HTTP tests
  used declared lengths. Round 2 tests the public decoder and streamed
  chunks separately.
- **SL-9 — numeric conversion and nesting errors.** Commit `508746a74d`
  checked representable expiry, rejected booleans and non-finite numbers
  in token conversions, and added an iterative depth check. Rights have
  no bitmap range validation. The original run reported 1,646 passes.
  Of 17 selected cases, 12 failed and five passed on base. The original
  cloud and probe arrays already failed the object requirement. Text
  expiry, text rights and absent rights also passed on base. See Round 2
  for object inputs and coverage of the remaining decoding paths.
- **SL-10 — bounded display formats.** Limited format length to 256
  characters, width/precision to two digits and output to 1,024 characters;
  invalid settings fall back to bounded literal text. Commit `6a1f59db27`.
  Structure/control/testing result: 1,981 passed. Non-vacuous: reverting the
  budgets fails all five new cases (5 failed; 5 passed after restore).
- **SL-11 — public auth snapshot.** `_on_auth_event` now copies the machine's
  current token record on `Authenticated`, preserving client identity and
  rotation-only events without changing connection-pass logic. Commit
  `3902e0ffd6`. Result: 56 passed. Non-vacuous: reverting the copy fails
  `test_a_metadata_only_auth_reply_updates_the_public_token_snapshot` (1
  failed; 1 passed after restore).
- **SL-12 — exclusive owner-only recordings.** Added an atomic destination
  reservation, exclusive `0o600` payload files, a `0o700` directory and
  metadata-last completion. Commit `d3d73688ba`. Result: 77 CLI tests passed.
  Non-vacuous: reverting the change fails the permission, two-writer race and
  partial-write tests (3 failed; 3 passed after restore).
- **SL-13 — synthetic package provenance.** Commit `18641803dc` checked
  top-level entry metadata. The owner exclusion patch remains unapplied.
  The original 15 package tests passed. Four negative sdist cases found
  missing checks on base. The fifth failure called a missing helper, the
  wheel was a stub and nested entries escaped validation. See Round 2.
- **SL-14 — recorder guidance.** CLI output, README, CLI guide, checklist,
  contributor guidance and the two affected skill documents now keep hardware
  recordings local and require review before voluntary sharing. Commit
  `577d9dffca`. Result: 77 CLI tests and 22 recorder/meta tests passed.
  Non-vacuous: reverting the output change fails the new guidance assertion
  (1 failed; 1 passed after restore).
- **NEW-4 — escaped terminal text.** Text formatters escape non-printable
  characters in state, event, tree and info output; JSON remains JSON. Commit
  `4a0dccd881`. Result: 112 CLI tests passed. Non-vacuous: reverting the
  formatter fails `test_text_formats_escape_non_printable_device_text` (1
  failed; 1 passed after restore).
- **NEW-5 — host-free tracebacks.** HTTP TLS and websocket open errors are
  raised after their handlers, so aiohttp's URL-bearing cause is not chained.
  Commit `7faa5c3b9b`. Result: 91 affected transport tests passed. Non-vacuous:
  reverting the change fails both traceback tests (2 failed; 2 passed after
  restore). The first commit hook caught a test typing error; the corrected
  test passes strict mypy.

## SL-8 design note — no code

The existing ordered, unbounded delivery FIFO and the recorder's in-memory
frame collection remain unchanged in this package.

- **Slow consumers:** propose separate queued-item and queued-byte budgets.
  On overflow, end the pass with a typed connection error rather than silently
  dropping values; reconnect then performs a full structure/state
  resynchronisation. Delivery before the explicit overflow remains ordered.
  Budget values and the public overflow reason remain owner decisions.
- **Recordings:** propose independent raw-frame byte and frame-count budgets.
  The tap stops before conversion, and an overflow discards the partial entry
  instead of writing a complete-looking `meta.json`. Payload files are still
  written exclusively with metadata last, as in SL-12. File bodies are not
  retained for conversion.

## Gates from the initial implementation

All commands used `--frozen`; pytest used `-p no:cacheprovider`.

- `uv run --frozen pytest -q -p no:cacheprovider`:
  `pytest: 5074 passed in 597.75s (0:09:57)`.
- `uv run --frozen python scripts/check_coverage.py`:
  `check_coverage: OK - all 68 modules are above 95.00 %.`
- `uv run --frozen mypy`:
  `Success: no issues found in 208 source files`.
- `uv run --frozen ruff check && uv run --frozen ruff format --check`:
  `All checks passed!` and `209 files already formatted`.
- `uv run --frozen prek run --all-files`: every hook passed, ending with
  `provenance gate (report-only until WP-R R.3)...Passed` and
  `pytest (fast subset, no network)...Passed`.
- `PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync
  scripts/provenance/run_gate.sh`: report mode succeeded; the expected
  existing findings were `flagged: 5` similarity and `flagged: 18` citation
  hits. Final line: `provenance gate: report-only, so this run succeeds; R.4
  makes it blocking.`.

## Owner patches

- `docs/provenance/proposed-patches/SECFIX-L4-sdist-recorded.patch`
  — sha256 `13f53b72ba8003d3f0d90d228f293f5ad94d744bc10ddd66d4149c94b581f078`;
  base `d3d73688ba3396091d071f47f30886d61639a214`. `git apply --check` passed
  in a scratch clone. It is not applied; owner apply order is after the
  SECFIX-L4 commits.

## Deferred and not done

The initial implementation left the packaging patch for the owner.
The token conversion changes affect metadata and refresh inputs and
need to be retained when integrating SECFIX-L3. No push, tag, merge,
rebase, stash, hardware check or live network check was performed.

## Round 2

All changes are uncommitted on `wp/SECFIX-L4` at `b34ad1e` as requested.
The numbered steps correspond to the twelve review findings. Evidence
uses synthetic inputs only. The testing guidance in step 12 needs owner
application.

### Changes and PR evidence

STEP 1 READY: Preserve another writer's completion marker (SL-12).

Cleanup begins only after a successful exclusive open. Non-vacuous:
reverting the ownership check fails
`test_write_entry_preserves_competing_metadata`. Reading the competing
bytes raised `FileNotFoundError`. Removing cleanup entirely in memory
fails `test_write_entry_removes_its_failed_metadata` because the marker
still exists after an encoding failure. This second case already passed
on the incoming branch.

STEP 2 READY: Enforce the flat layout in both archive formats (SL-13).

The gate flags nested payloads under a corpus entry (`docs/corpus.md`).
Non-vacuous: reverting the layout check fails
`test_package_gate_rejects_nested_recording`. No offender named the
nested directory under a synthetic parent. The test requires an offender
for each archive.

STEP 3 READY: Keep absent rights and the last supplied expiry (SL-11).

[P] Under `docs/contract.md` TokenData and auth §§4.5–4.6, 9.2, rights
may be absent and expiry is a required integer. A partial update keeps
the stored expiry when omitted. A nonempty reply missing expiry still
uses the minimum refresh delay. Both fields accept explicit zero. The
low-level `Token.rights` type now admits `None`. No transition, retry
or rotation rule changed.

Non-vacuous: reverting the metadata changes fails
`test_partial_auth_preserves_absent_metadata` on both empty and partial
replies. The public rights were zero instead of `None`, and rights-only
updates replaced expiry 100 with the clock reading. The test checks
both public rights properties, exact expiry, client identity and the
single `Authenticated` action. Reverting grant handling fails
`test_a_grant_without_rights_keeps_the_field_absent` on zero rights.
The fake-server snapshot test now checks the exact expiry and both
properties. Its loopback run is pending.

STEP 4 READY: Apply the same depth check at the final object read (SL-9).

[P] Probe and secured details use the shared reader for text and
mappings. The depth limit is 1,000 with the root at zero (transport
§§2.7, 5.4 and structure SR-1.4). Non-vacuous: reverting the reader
changes fails `test_a_decoded_probe_obeys_the_same_depth_limit` and
`test_secured_details_refuses_excessive_depth`. Neither expected typed
exception was raised. The probe test also accepts depth 1,000.

STEP 5 READY: Check the cumulative HTTP size before appending (SL-7).

[P] Transport §5.7 documents the 8 MiB metadata budget separately from
file reads. Removed the unused duplicate refusal in `reads.py`.
Non-vacuous: reverting the check order fails
`test_stream_checks_before_buffering[5]`. The buffer contained six
bytes instead of four. The exact-fit case already passed. Both cases
report observed totals of four and six bytes.

STEP 6 READY: Escape generic terminal event details (NEW-4).

Non-vacuous: reverting terminal escaping fails
`test_structure_change_stays_on_one_terminal_line` at
`assert line.isprintable()`. The test also checks printable Unicode and
the original marker after JSON decoding.

STEP 7 READY: Support recording without descriptor chmod (SL-12).

Each exclusive payload open requests mode `0600`. The descriptor mode
is set only where supported. Non-vacuous: reverting the capability check
fails `test_write_entry_without_fchmod` with `AttributeError`. The test
observes all three open modes and completion. Missing support was
simulated on POSIX. Native Windows permissions were not tested.

STEP 8 READY: Keep long display formats literal (SL-10).

[P] Structure SR-5.7 now explicitly preserves the first 256 characters
across parsing, cleaning and rendering. Non-vacuous: reverting the
fallback fails `test_overlong_format_is_literal_in_both_paths` in three
cases. The prefix gained a unit, expanded degree signs or lost a percent
sign. The 1,024-character output cap remains in place.

STEP 9 READY: Prove the decoder and package behavior on base.

Non-vacuous: reverting to `9c1ae63` fails these assertions.

- `test_a_deep_probe_value_is_the_typed_error` received no connection
  error. `test_a_deep_cloud_json_object_is_absent` returned a mapping.
  Both inputs have valid required fields and a nested extra field.
- `test_a_declared_body_over_the_client_limit_is_refused_before_buffering`
  received no protocol error for 64 MiB plus one byte.
  `test_the_cumulative_body_limit_is_checked_before_appending` got
  `body-overrun` instead of `oversize-message`. After refusal the next
  header diagnostic now reports only the one previously accepted byte.
  The decoder docstring includes this refusal (protocol §10.2 [P]).
- `test_package_gate_checks_recorded_fixture_provenance` and the four
  negative cases of `test_package_gate_requires_synthetic_corpus_provenance`
  found no offenders through `check()`. Both archives carry the actual
  synthetic test payloads. The valid synthetic case passed on base.

STEP 10 READY: Document boolean fallbacks and qualify scope (SL-9).

[P] Auth §9.2 and Unreleased now specify zero rights and unknown lifetime
for boolean inputs. Finite fractional rights truncate toward zero and
negative integers are retained. The converters are unchanged this round.
Non-vacuous: reverting to the base conversions fails
`test_token_rights_are_stored_as_the_integer_the_reply_gives[bool]`
(true compared unequal to zero) and
`test_an_invalid_token_instant_uses_the_unknown_lifespan[True]`
(the result differed from the injected instant). Text checks for the two
fallbacks failed in both documents before editing and pass now.

STEP 11 READY: Refuse unusable CloudDNS ports (SL-9).

[P] Transport §2.6 limits supplied port text to five decimal digits and
the value to 1–65,535. Non-vacuous: reverting validation fails
`test_clouddns_refuses_unusable_ports`. A 4,500-digit port escaped as
`ValueError` and zero and 65,536 produced no `url-host` refusal.

STEP 12 READY: Correct the package comment and prepare the testing guide patch (SL-14).

The package gate now describes the retired path and immutable evidence.
The sandbox denied writing
`.agents/skills/aioloxone-lib/reference/testing.md` with `PermissionError`.
The original guide still invites a new capture directory. The owner
patch removes this instruction and keeps new hardware recordings outside
the repository. Text checks failed on both original instructions and
passed on the updated gate and the proposed guide text in memory.

- Patch `docs/provenance/proposed-patches/SECFIX-L4b-testing-guidance.patch`
- Base `b34ad1e2e2696d7cf5cfb319916b957d12e1d89e`
- SHA-256 `ce4a2d4df7b4a89b84b1cd8eccc86447fd2501f5db1b853d343a7f0805cb5af8`
- `git apply --check` exited 0 in the worktree.
  `git apply --check --cached` exited 0 in a local scratch clone at the
  same head. Apply after the branch changes. It is independent of the
  prior sdist patch. Neither owner patch was applied.

### Round 2 checks

Offline Python 3.14.10. Commands used `uv run --frozen --no-sync`.
Pytest used `-p no:cacheprovider --no-cov -q`. Earlier full-suite
and hook results above belong to the initial implementation.

- `ruff check` — `All checks passed!`
- `ruff format --check` — `209 files already formatted`
- `mypy --cache-dir=/dev/null` — `Success: no issues found in 208 source files`
- `pytest --collect-only` — `5096 tests collected in 2.11s`
- Targeted pytest — `762 passed in 3.30s`. Selection covered auth,
  framing, structure parse/index/units, CLI formatters, router and rules,
  synchronous recorder, HTTP and cloud tests, package gate cases, and the
  new offline session and streaming tests.
- Loaded selected original modules in memory from `git show` with the
  revised tests. On `b34ad1e` the result was
  `20 failed, 2 passed, 553 deselected in 1.24s`. With fixes restored,
  `22 passed, 553 deselected in 0.83s`. For the base evidence and token
  conversions, `9c1ae63` gave `18 failed, 7 passed, 365 deselected in 0.71s`.
  The same 25 selected cases passed with the changes.
- Full pytest, loopback tests, full coverage and prek are left for the
  orchestrator under the sandbox restrictions. The provenance gate
  requires access outside this clean-room run. No network, hardware,
  protected edits, commit or branch operation was used.
