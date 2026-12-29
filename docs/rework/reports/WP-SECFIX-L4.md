# WP SECFIX-L4 report

## Summary

Implemented the approved 0.3.1 hardening items against the fake Miniserver and
synthetic archives. No real host, LAN host or web service was contacted.
`transport/session.py` connection-pass logic, `protocol/auth.py` token logic
and message-center ids were not changed.

## Items

- **SL-7 — bounded metadata and logical-body reads.** Added the shared bounded
  HTTP reader, applied it to bootstrap, cloud and one-time-key GETs, and added
  declared/cumulative frame-body limits. Commit `03c54faa7e`. Focused result:
  225 passed. Non-vacuous: reverting the change fails
  `test_a_declared_body_over_the_client_limit_is_refused_before_buffering`,
  `test_the_cumulative_body_limit_is_checked_before_appending`,
  `test_a_bootstrap_metadata_body_over_the_limit_is_refused`,
  `test_a_cloud_metadata_body_over_the_limit_is_refused` and
  `test_a_getkey_metadata_body_over_the_limit_is_refused` (5 failed; 5 passed
  after restore).
- **SL-9 — numeric validation and typed nesting errors.** Added finite/range
  checks, one iterative JSON depth policy and typed structure failures.
  Commit `508746a74d`. Affected result: 1,646 passed. Non-vacuous: reverting
  the change fails the new auth, structure, probe, fenc and cloud cases (12
  failed, 5 passed; 17 passed after restore).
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
- **SL-13 — synthetic package provenance.** The archive gate now inspects
  every corpus entry in both archive formats, rejects missing/unreadable or
  non-synthetic metadata, and excludes recorded fixtures through an owner
  patch. Commit `18641803dc`. Result: 15 package tests passed. Non-vacuous:
  reverting the gate fails five negative cases (5 failed, 1 passed; 6 passed
  after restore).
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

## Gates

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

No deferred code items. No push, tag, merge, rebase, stash, real-hardware
check or live network check was performed. No questions remain.
