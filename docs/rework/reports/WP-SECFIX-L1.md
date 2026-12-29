# SECFIX-L1 · TLS bootstrap

Base and HEAD are `e0c8a53` on `wp/SECFIX-L1-tls`. The linked worktree's
Git metadata is outside the writable sandbox. Creating `index.lock` while
staging NEW-1 failed with `Operation not permitted`. No files were staged and no commit
was created. All edits below, including this report, are in the worktree.

## PR draft

The client rejects a plain-mode request for Remote Connect before sending
traffic. It also checks bootstrap redirects before following them and checks
the dial plan before fetching the public key and opening the websocket.
Two decisions about the first probe and certificate identity remain open.

- **NEW-1 (high)**. [P] `MiniserverClient._http_phase` applies
  `decide_tls` to the HTTPS-only service before resolution. A caller passing
  `remote_serial` with `ssl=False` gets `LoxoneConnectionError` with reason
  `url-choice`. This prevents aiohttp interpreting plain mode as permission
  to skip certificate verification. The existing CloudDNS fallback test now
  explicitly requests the default verification policy. Evidence is
  `docs/spec/transport.md` §§1.2, 2.3 and 2.6 [D v16 p. 13].
- **SL-3 (high, partial)**. [P] A conflicting redirect fails before the
  next GET, including intermediate hops and the public-key fetch. The
  session carries the TLS decision into `HttpApi` via the optional
  `require_tls` keyword. The HTTP loop keeps one timeout per attempt and
  the ten-redirect limit. Automatic discovery still uses aiohttp redirects.
  `plan_dial` checks the final scheme against the caller's choice and a
  TLS resolution. A plain CloudDNS fallback cannot override a caller's TLS
  context. The adoption helper still takes permitted final targets verbatim
  [I, F#11]. Evidence is `docs/spec/transport.md` §§2.3, 2.5, 2.6 and 3.3.
  See Q1 for the remaining initial HTTP probe.
- **NEW-3 (medium, pending Q2)**. No new public serial parameter or change
  to the configured-or-probed serial rule in §2.6. An offline plan check
  with a synthetic IP, context and no configured serial still accepted the
  probe's serial as the source for the TLS name.

Shared-file changes in `src/aioloxone/transport/session.py` are confined
to the constructor documentation and `_http_phase`. No leak-fix paths,
protected files, fixtures, dependencies or release versions changed.
No proposed owner patches. No real devices or external services were used.

### Non-vacuity

Both regression tests failed on the base implementation before the fixes.
Restoring each affected module to the base reproduced the failures, then
restoring the fix passed the same tests.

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

## Questions

**Q1 · SL-3**. May the session change its first probe for an explicit TLS
context on a scheme-less host? `docs/contract.md` lines 206–211 explicitly
distinguish the session's parsed-scheme probe from standalone `probe()`.
An offline request-start trace aborted before I/O and confirmed that the
session still starts with HTTP. A plain responder can still influence the
destination even when its redirect names an HTTPS host.

- **A (recommended)**. Use the same HTTPS-first decision as `probe()` for an
  explicit TLS context. Update the contract and tests together. This drops
  compatibility with installations relying on an initial HTTP discovery
  port. Bare IPs need the identity rule in Q2.
- **B**. Keep the two-stage contract and require users to supply an
  explicit HTTPS URL for a protected first probe. This retains the
  unauthenticated first response on scheme-less inputs.

**Q2 · NEW-3**. May the library require a trusted identity for TLS at an
IP? `docs/spec/transport.md` §2.6 explicitly accepts the probe's serial.
`remote_serial` selects cloud resolution and cannot pin a direct connection.

- **A (recommended)**. Add a keyword-only `expected_serial` for direct
  connections, construct the TLS name before the first secure request and
  reject a mismatch. Require a configured serial or certificate hostname
  when the only serial came from HTTP, including automatic upgrades.
  This changes the API and breaks unpinned IP setups. Update the spec,
  vectors, contract and migration notes together.
- **B**. Require callers to provide a certificate hostname for direct
  TLS and refuse bare IPs without a trusted serial. This avoids a new
  argument but moves name construction to consumers.
- **C**. Keep the current fallback. No migration, but the unauthenticated
  response can still select the certificate identity.

## Gates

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
