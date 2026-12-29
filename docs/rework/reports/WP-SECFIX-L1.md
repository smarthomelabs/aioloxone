# SECFIX-L1 · TLS bootstrap

Base `e0c8a53` on `wp/SECFIX-L1-tls`. The orchestrator committed the
Remote Connect, redirect and dial checks as `12414ea` and owns subsequent
commits. The linked worktree's Git metadata is outside the writable sandbox.

STEP 1 READY: Q1 / SL-3. Direct sessions and standalone probes now share HTTPS-first target selection, with contract, spec, changelog and trace tests updated.

STEP 2 READY: Q2 / NEW-3. Direct TLS identity checks, redirect handling, vectors, regression tests, contract and migration notes are ready. The focused run passed 124 tests.

STEP 3 READY: Final gate results and failure breakdown recorded. An unrestricted rerun is still needed for loopback tests, coverage and prek.

## PR draft

The client rejects a plain-mode request for Remote Connect before sending
traffic. It also checks bootstrap redirects before following them and checks
the dial plan before fetching the public key and opening the websocket.
The orchestrator approved option A for both Q1 and Q2.

- **NEW-1 (high)**. [P] `MiniserverClient._http_phase` applies
  `decide_tls` to the HTTPS-only service before resolution. A caller passing
  `remote_serial` with `ssl=False` gets `LoxoneConnectionError` with reason
  `url-choice`. This prevents aiohttp interpreting plain mode as permission
  to skip certificate verification. The existing CloudDNS fallback test now
  explicitly requests the default verification policy. Evidence is
  `docs/spec/transport.md` §§1.2, 2.3 and 2.6 [D v16 p. 13].
- **SL-3 (high)**. [P] A conflicting redirect fails before the
  next GET, including intermediate hops and the public-key fetch. The
  session and standalone probe share `_probe_target` before any GET.
  The selected scheme now carries the decision into `HttpApi`. The HTTP
  loop keeps one timeout per attempt and the ten-redirect limit.
  Automatic discovery checks each redirect before following it.
  `plan_dial` checks the final scheme against the caller's choice and a
  TLS resolution. A plain CloudDNS fallback cannot override a caller's TLS
  context. The adoption helper still takes permitted final targets verbatim
  [I, F#11]. Evidence is `docs/spec/transport.md` §§2.3, 2.5, 2.6 and 3.3.
  Q1 replaces the initial HTTP request for explicit TLS contexts.
- **NEW-3 (medium)**. [P] `probe()` and `MiniserverClient` accept
  keyword-only `expected_serial` for direct connections. The first secure
  GET, redirect hops and automatic upgrades use the configured identity
  for TLS at an IP. An HTTP probe can no longer choose the certificate
  name. An existing DNS name still works without a serial. Evidence is
  Q2 A, `docs/spec/transport.md` §§2.4–2.7 and the `tls-target-*` and
  `direct-*` vectors. Migration guidance is in `docs/transport.md`,
  `docs/cli.md` and the Unreleased changelog.

Shared-file changes in `src/aioloxone/transport/session.py` are confined
to direct probing, the constructor and `_http_phase`. No leak-fix paths,
protected files, fixtures, dependencies or release versions changed.
No proposed owner patches. No real devices or external services were used.

### Non-vacuity

The first two regression tests failed on the release base. The Q1 and
Q2 tests failed before their respective changes. Each reversal below was
tested and the corresponding test passed again after restoration.

- Non-vacuous: reverting the Remote Connect check fails
  `tests/transport/test_session.py::test_remote_plain_choice_is_refused_before_resolution`
  with `AssertionError: assert None == 'url-choice'`. The fixed test also
  checks the request trace is empty.
- Non-vacuous: reverting the dial check fails
  `tests/transport/test_router_and_rules.py::test_a_plain_redirect_cannot_override_explicit_tls`
  for both inputs with `Failed: DID NOT RAISE LoxoneConnectionError`.
- Non-vacuous: reverting the per-hop check fails
  `tests/transport/test_http.py::test_bootstrap_tls_redirects_check_each_hop`
  with `Failed: DID NOT RAISE LoxoneConnectionError`. This additional test
  passed again after restoration. The socket-based checks for both GET
  paths require an unrestricted loopback rerun.
- Non-vacuous: reverting HTTPS-first session probing fails
  `tests/transport/test_probe.py::test_a_tls_choice_without_a_scheme_dials_the_https_default[False]`.
  The trace saw HTTP on 1900 instead of HTTPS on 443 both before the fix
  and after restoring the old target selection. The trace stops before
  DNS. After restoration, both entry points passed. The focused run gave
  `113 passed in 0.32s`. Ruff and strict mypy passed.
- Non-vacuous: reverting to the probe serial fallback fails
  `tests/transport/test_router_and_rules.py::test_plain_probe_cannot_choose_the_tls_name`
  and `test_a_redirect_is_adopted_and_its_scheme_decides` with
  `Failed: DID NOT RAISE LoxoneConnectionError`.
- Non-vacuous: reverting direct serial comparison fails
  `tests/transport/test_router_and_rules.py::test_a_mismatched_serial_is_refused_without_echoing_either_value`
  with `Failed: DID NOT RAISE LoxoneConnectionError`.
- Non-vacuous: reverting initial TLS hostname construction fails all four
  cases of `tests/transport/test_probe.py::test_tls_ip_requires_trusted_serial_before_first_request`.
  The trace asserts no request without a pin and the exact DNS name and
  port when pinned. Bypassing the same step on redirects fails
  `tests/transport/test_http.py::test_redirect_to_tls_ip_needs_the_configured_serial_before_following`.

## Decisions

- Q1 A [P]. Use HTTPS on the first direct probe with an explicit context.
  Explicit HTTPS URLs retain their port. Scheme-less inputs use 443.
- Q2 A [P]. Add a trusted `expected_serial` to direct connections, check
  the probe against it and require a configured identity for TLS at an IP.
  The implementation compares the reported serial verbatim, uses the
  existing `url-choice` reason for a mismatch or conflicting direct and
  cloud options, and requires one DNS label when building a TLS name.
  The CLI uses a configured certificate hostname. No serial flag was added.

## Verification after Q1 and Q2

Offline on Python 3.14.10. The focused run below covered the transport
rules and vectors, the offline TLS and redirect cases, and the original
Remote Connect refusal. The expanded run added the contract and errors
modules, transport policy and CLI TLS option selection. An independent
request-start trace checked both direct entry points with an explicit
context, IPv4 and IPv6, a port override on the standalone call, and with
and without the configured serial. All eight combinations passed before
DNS. An IPv6 redirect also retained its path, query and adopted cloud domain.

```text
uv run --frozen ruff check
All checks passed!
uv run --frozen ruff format --check
205 files already formatted
uv run --frozen mypy
Success: no issues found in 204 source files
uv run --frozen pytest -p no:cacheprovider --no-cov -q --tb=short [focused selection]
124 passed in 0.39s
uv run --frozen pytest -p no:cacheprovider --no-cov -q --tb=no [expanded selection]
351 passed in 1.69s
uv run --frozen prek run --all-files
error: Failed to run hook `end-of-file-fixer`
  caused by: failed to open file `.agents/skills/review/SKILL.md`: Operation not permitted (os error 1)
PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran (1 of 3 refs), flagged 2
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
```

Prek exited 2. No protected files were edited. The same two references
remained unavailable under the clean-room restriction. The JSON reports
again located all flags in the unchanged files described below.

### Full suite after both decisions

```text
uv run --frozen pytest -q -p no:cacheprovider
TOTAL                                    14178   1899   3692    124    85%
Coverage JSON written to file coverage.json
370 failed, 4259 passed, 2 skipped, 309 errors in 477.05s (0:07:57)

uv run --frozen python scripts/check_coverage.py
check_coverage: FAIL - 14 module(s) at or below 95.00 %:
    58.78 %  src/aioloxone/cli/__init__.py
    89.36 %  src/aioloxone/cli/record.py
    76.71 %  src/aioloxone/cli/web.py
    75.79 %  src/aioloxone/discovery.py
    90.48 %  src/aioloxone/testing/device.py
    50.00 %  src/aioloxone/testing/harness.py
    85.71 %  src/aioloxone/testing/pytest_plugin.py
    33.47 %  src/aioloxone/testing/server.py
    92.02 %  src/aioloxone/transport/cloud.py
    81.14 %  src/aioloxone/transport/http.py
    22.57 %  src/aioloxone/transport/reads.py
    35.78 %  src/aioloxone/transport/session.py
    84.87 %  src/aioloxone/transport/supervisor.py
    71.35 %  src/aioloxone/transport/websocket.py
```

The full run used the worktree-local offline build cache and limited
parent Git repository discovery for scratch trees. The table counts
individual pytest summary entries by their reported error.

| Group | Bind permission errors | Other permission errors | Other failures or errors |
| --- | ---: | ---: | ---: |
| Transport | 320 | 4 | 0 |
| Testing kit | 204 | 0 | 2 |
| CLI | 37 | 3 | 0 |
| Discovery | 0 | 6 | 0 |
| Meta | 0 | 0 | 1 |
| R3 | 0 | 0 | 102 |
| Total | 561 | 13 | 105 |

The two new fake-device mismatch cases could not bind. The 105 other
results comprise 47 R3 failures, 55 R3 errors, the guard patch ordering
test and the two testing plugin subprocess tests below. Their causes
remain unverified. No transport assertion failure was reported. The
orchestrator needs to rerun the gates outside the sandbox.

## Initial gates (before Q1 and Q2)

Offline on Python 3.14. The focused run selected the router and vector
modules, the new offline HTTP and Remote Connect checks and the standalone
probe's contradictory-choice test. It used `--no-cov` to leave full-suite
coverage separate.

```text
uv run --frozen ruff check
All checks passed!
uv run --frozen ruff format --check
205 files already formatted
uv run --frozen mypy
Success: no issues found in 204 source files
uv run --frozen pytest -p no:cacheprovider --no-cov -q --tb=short [focused selection]
111 passed in 0.26s
uv run --frozen prek run --all-files
error: Failed to run hook `end-of-file-fixer`
```

Prek exited 2 before the later hooks. The clean-room instructions excluded
the external reference checkout, so the provenance command used an absent
local reference location. The remaining comparison and citation results
are partial. The JSON reports locate both similarity flags in unchanged
package initializers and all citation flags under `tests/meta` and
`tests/r3`.

```text
PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran (1 of 3 refs), flagged 2
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
```

### Full suite and coverage

The full run used line tracebacks. Output excerpts omit addresses and
local paths.

```text
uv run --frozen pytest -q -p no:cacheprovider
TOTAL                                    14157   1899   3684    123    85%
389 failed, 4228 passed, 2 skipped, 307 errors in 453.73s (0:07:33)

uv run --frozen python scripts/check_coverage.py
check_coverage: FAIL - 14 module(s) at or below 95.00 %:
    58.78 %  src/aioloxone/cli/__init__.py
    89.36 %  src/aioloxone/cli/record.py
    76.71 %  src/aioloxone/cli/web.py
    75.79 %  src/aioloxone/discovery.py
    90.48 %  src/aioloxone/testing/device.py
    50.00 %  src/aioloxone/testing/harness.py
    85.71 %  src/aioloxone/testing/pytest_plugin.py
    33.47 %  src/aioloxone/testing/server.py
    91.85 %  src/aioloxone/transport/cloud.py
    79.91 %  src/aioloxone/transport/http.py
    22.57 %  src/aioloxone/transport/reads.py
    35.50 %  src/aioloxone/transport/session.py
    84.87 %  src/aioloxone/transport/supervisor.py
    71.35 %  src/aioloxone/transport/websocket.py
```

| Full-suite group | Failed | Errors |
| --- | ---: | ---: |
| Transport | 103 | 219 |
| Testing kit | 202 | 4 |
| CLI | 11 | 29 |
| Discovery | 6 | 0 |
| R3 | 52 | 55 |
| Gitleaks allowlist | 9 | 0 |
| Package | 3 | 0 |
| Meta | 2 | 0 |
| Provenance | 1 | 0 |

**Loopback and permission failures.** A separate run of the first four
groups reproduced all 574 unsuccessful outcomes. With wider pytest
summaries, 559 explicitly reported a bind `PermissionError`, including
both cases of `test_plain_mode_refuses_a_tls_redirect_before_following_it`.
Another 13 reported `PermissionError`. The two remaining assertions were
the consumer subprocess tests in `tests/testing/test_plugin.py`. The
orchestrator needs to rerun the suite and coverage with loopback available.

**Other failures.** The R3 results remain unresolved. The original package
build could not resolve Hatchling offline because the worktree cache lacked
tomlkit. I copied that already cached build dependency into the local
cache and limited parent Git repository discovery for scratch trees.
The package, allowlist and previously failing provenance checks then
passed. The remaining meta failure was
`test_the_guard_patches_apply_in_the_numbered_order`, where
`git hash-object` exited 128. These diagnostic reruns used no coverage.

```text
uv run --frozen pytest -p no:cacheprovider -q --no-cov tests/cli tests/testing tests/transport tests/test_discovery.py
322 failed, 486 passed, 252 errors in 21.79s

uv run --frozen pytest -p no:cacheprovider --no-cov -q --tb=short tests/test_package.py tests/provenance/test_similarity.py::test_unreadable_reference_is_reported tests/meta/test_guard_budget.py tests/test_gitleaks_allowlist.py
FAILED tests/meta/test_guard_budget.py::test_the_guard_patches_apply_in_the_numbered_order
1 failed, 26 passed in 29.26s
```

No Python 3.13 or CI result was obtained. No live certificate handshake
or websocket redirect was tested. The dial check governs the URL passed
to `ws_connect`. The installed aiohttp API exposes no per-call
`allow_redirects` switch for the websocket handshake.

## Round 2

Base `119acec`. Changes left uncommitted for the orchestrator.

STEP 1 READY: Direct serial checks and the certificate label ignore colons and ASCII case, preserving the raw probe and strict DNS check. Needs a live check for spelling only (LC-SECFIX-L1-1).

STEP 2 READY: The websocket must match the dial before key exchange. Both redirect directions failed before the fix and passed afterward. Same-mode redirects remain undetected.

STEP 3 READY: A session with default HTTP authorization refuses a cross-origin bootstrap redirect before the next GET. Same-origin redirects retain the header.

STEP 4 READY: After the direct identity check, unsupported firmware takes precedence over a missing serial for an automatic TLS upgrade.

STEP 5 READY: Spec §3.6 row 13 and the contract list the uses of `url-choice`, including §§2.5 and 2.6. No new public reason.

STEP 6 READY: The breaking CLI notice covers `--tls --host <ip>`, automatic upgrades and `--no-verify`. Both verification modes report `tls-target-no-serial`. No new flag.

### PR evidence [P]

Transport §§2.5–2.7 and 3.6, vectors `tls-target-006` through `009`.
Each regression failed first. Replacing the changed source, spec text
and changelog with `119acec` reproduced the failures. Restoring the fixes
passed the same selection.

- Non-vacuous: reverting serial normalisation fails `test_serial_comparison_preserves_the_probe_spelling` and `test_direct_probe_plan[tls-target-006]`.
- Non-vacuous: reverting the socket check fails `test_websocket_downgrade_stops_before_key_exchange` and `test_plain_websocket_refuses_a_tls_redirect` in the new `tests/transport/test_tls_redirect.py`.
- Non-vacuous: reverting the origin check fails `test_default_authorization_stops_at_an_origin_change` for both GETs.
- Non-vacuous: reverting firmware precedence fails `test_identity_then_firmware_before_a_tls_upgrade`.
- Non-vacuous: reverting row 13 fails `test_url_choice_sections`.
- Non-vacuous: reverting the CLI notice fails `test_cli_breaking_notice`.

Python 3.14.10, offline. The expanded run adds HTTP and websocket tests
to the direct selection. A temporary connector paired real aiohttp clients
and servers via local socket pairs without a TCP bind. The TLS tests used
a fresh trusted test certificate and the shipped fake. The orchestrator
owns the normal loopback run, full suite, coverage, prek and CI. The
clean-room restriction excludes the reference comparison.

```text
uv run --frozen --no-sync ruff check
All checks passed!
uv run --frozen --no-sync ruff format --check
206 files already formatted
uv run --frozen --no-sync mypy
Success: no issues found in 205 source files
uv run --frozen --no-sync pytest -p no:cacheprovider --no-cov -q [selections]
119acec: 15 failed, 83 passed in 0.57s
restored: 98 passed in 0.80s
direct: 367 passed in 1.66s
expanded: 405 passed in 4.32s
```

## Round 3

Base `0ac4c37`. Both changes are uncommitted for the orchestrator.

STEP 1 READY: [P, §2.5] Both bootstrap GETs refuse cross-origin redirects
with default `Authorization`, `Cookie`, `Proxy-Authorization` or `auth=`.
Same-origin hops retain the header and the session defaults stay intact.
Updated the spec, contract, transport guide and Unreleased changelog.

STEP 2 READY: [P, §2.6] A TLS mismatch raises `url-choice` without waiting
for a close reply. The silent peer test confirms it receives a close frame.

- Non-vacuous: reverting the header check fails `test_default_authorization_stops_at_an_origin_change` for `Cookie` and `Proxy-Authorization` on both routes.
- Non-vacuous: reverting the no-wait close fails `test_websocket_mismatch_does_not_wait_for_close_reply` at the two-second guard.

Offline pytest used local socket pairs for the HTTP and TLS redirect modules.
The direct selection covered routing, vectors, policy, contract, errors and
the CLI notice. Full loopback tests, coverage, prek and CI remain with the
orchestrator. The clean-room restriction excludes the reference comparison.

```text
uv run --frozen --no-sync ruff check
All checks passed!
uv run --frozen --no-sync ruff format --check
206 files already formatted
uv run --frozen --no-sync mypy
Success: no issues found in 205 source files
pytest -p no:cacheprovider --no-cov -q [selections]
0ac4c37 source restored temporarily: 5 failed, 2 passed in 2.22s
fixes restored: 7 passed in 0.19s
HTTP and TLS redirect modules: 43 passed in 2.35s
direct: 347 passed in 1.92s
```
