# SECFIX-L3 library handoff

Base `9c1ae63`. Commits belong to the orchestrator. Each numbered section
is a separate step. Evidence is synthetic. No live checks or new wire commands.

## PR text and regression evidence

AI assisted with implementation, documentation and tests. Human review required.

STEP 1 READY: stop on a direct identity mismatch before key retrieval.

[P] SI-4, SI-7, SI-9, NEW-1. The existing §2.6 check in `plan_dial`
already ran on every pass. A generic `url-choice` let the supervisor
retry. The distinct `serial-mismatch` closes the session and reaches
subscribers and callers. Matching a serial cannot authenticate HTTP.

Non-vacuous: reverting the terminal branch fails
`tests/transport/test_session_security.py::test_identity_mismatch_ends_the_session_before_key_retrieval`.
Both cases failed before implementation. The reconnect case observed a second
probe. A second test, `test_serial_swap_on_reconnect_sends_only_a_probe`,
changes the fake's serial between real passes and checks all received routes.
The identity, rules, vectors and errors selection gave `207 passed in 2.04s`.

STEP 2 READY: add `MiniserverClient.token_only` and update D7.

[P] SI-8, M1, auth §§4.7-4.8. The factory uses an absent password. The
machine handles both invalid-token rows without a password challenge,
including during checks and refreshes. Ordinary password recovery remains
available. Explicit revocation covers this client's unused validation and
superseded tokens, never ordinary reload or a connection failure.

Non-vacuous: reverting the token-only refusal guard fails
`tests/protocol/test_auth.py::test_token_only_refusal_never_starts_password_login`
(all six cases). The factory test also failed before implementation.
Auth, policy and session security tests gave `267 passed in 0.96s`.
The orchestrator should run the fake revocation state check in
`tests/transport/test_token_persistence.py` with loopback.

STEP 3 READY: check each redirect before any subsequent request.

[P] SI-18, transport §§2.5-2.6. L1 already checked explicit TLS choices,
protected default headers, disabled redirects on signed reads, their
challenges and cloud lookups, and checked the final websocket TLS mode.
Bootstrap now checks every origin even without headers. Only explicit
cloud resolution can select another origin. Remote redirect targets must
be absolute HTTPS without user information. HTTPS CloudDNS cannot select
a plain endpoint. Upgrades refuse all redirects. The installed aiohttp
3.14.5 has no public websocket redirect switch. The small handshake
adapter depends on private aiohttp 3.x attributes and delegates the
actual request to the injected session without mutating its settings.
Recheck this seam when upgrading aiohttp.

Non-vacuous: reverting the origin comparison fails
`tests/transport/test_http.py::test_origin_change_stops_on_the_first_unsafe_hop`.
Non-vacuous: reverting the handshake request option fails
`tests/transport/test_tls_redirect.py::test_websocket_redirect_never_reaches_a_second_origin`.
The cloud redirect test failed on all three original inputs.
Non-vacuous: reverting the resolver floor fails
`tests/transport/test_tls_redirect.py::test_https_remote_connect_never_falls_back_to_a_plain_resolver`.
The former final-mode test now exercises the independent check directly on
an open socket, since redirects no longer reach a second handshake.

A temporary offline pytest plugin paired the asyncio client and server
transports with local socket pairs in place of TCP listeners and disabled
external resolution. This also ran step 2's real fake revocation assertions.
The first expanded run hit the unused TCP port fixture after 65 passes.
Excluding four port-binding cases gave the following result.

```text
uv run --frozen pytest -p no:cacheprovider -p socketpairs --no-cov -q --tb=short --show-capture=no tests/transport -k 'not unreachable_port and not unreachable_device'
627 passed, 4 deselected in 33.87s
```

STEP 4 READY: replace the Message Center entry suffix with a masked digest.

[P] SI-2, controls/system §Message Center. SHA-256 covers the entry text
after masking the last 12 hex digits of both UUID spellings. Hardware-only
differences therefore coincide. Keep a distinct non-personal namespace per
installation. Retire the raw entry ids and recreate active repairs when
updating the integration pin. No integration files changed.

Non-vacuous: reverting just the masking before hashing fails
`tests/controls/test_system.py::test_issue_id_masks_hardware_before_hashing`
for both spellings. The module gave `38 passed in 1.06s`.

STEP 5 READY: close and notify on a defect after the first CONNECTED.

[P] VER-SL NEW-2, transport §7.2. The connected first pass now closes
before settling `run()` with the original exception. No second flip on
explicit close and no change to startup failures.

Non-vacuous: reverting the first-pass close fails
`tests/transport/test_supervisor.py::test_first_connected_pass_defect_closes_once_before_run_raises`.
The original session still read CONNECTED. The three defect tests gave
`3 passed in 1.38s` over the offline socket pairs.

STEP 6 READY: hide action text in both representations and shareable payloads.

[P] L2 follow-up 6, auth §9.1. The shareable walk now accepts the exact
secured request type with only uuid and timestamp visible. The queue
and ordinary builder tests check the original free text reaches the wire.

Non-vacuous: reverting either representation change fails its respective
test, `tests/protocol/test_auth.py::test_command_action_is_private_but_sent_verbatim`
or `tests/protocol/test_auth.py::test_secured_action_is_private_but_sent_verbatim`.
Removing the plain action mark independently failed the first test.
Auth, contract, schema and redaction gave `476 passed in 3.18s`.

## Verification and handoff

The four gates in the brief used Python 3.14.10 and the existing environment,
with offline mode, no sync and a worktree-local cache. The default cache
was read-only. The socket-pair plugin was temporary and is not shipped.
The first combined selection gave `1896 passed, 4 deselected in 43.34s`.
I then restored independent coverage of closing a mismatched socket
without waiting for a peer and added the mixed-resolver regression.

```text
uv run --frozen ruff check
All checks passed!
uv run --frozen ruff format --check
209 files already formatted
uv run --frozen mypy
Success: no issues found in 208 source files
git diff --check
uv run --frozen pytest -p no:cacheprovider -p socketpairs -q --tb=short --show-capture=no tests/transport tests/protocol tests/controls/test_system.py tests/test_errors.py tests/test_schema.py tests/test_contract.py tests/test_redaction.py tests/cli/test_cli.py::test_cli_breaking_notice -k 'not unreachable_port and not unreachable_device'
1898 passed, 4 deselected in 38.42s
```

The diff check exited 0 with no output. The exclusions were the standalone
probe's unused-port fixture and the three signed-read tests that reserve a
port using a TCP bind. The targeted coverage run is not the full gate.
Per the brief, the orchestrator owns commits, normal TCP tests, full pytest,
the coverage gate, prek and CI. The clean-room boundary excludes the
reference comparison. No protected patches or dependencies. No commits,
hardware contact, network requests or external submissions.

## Round 2

STEP 1 READY: [P] A token forgotten during key exchange ends a token-only
pass with `token-invalid`. The challenge handler also checks for a password
before hashing (auth §4.7).
Non-vacuous: reverting the guards fails
`test_token_forgotten_during_key_exchange_never_starts_password_login` and
`test_token_only_rejects_an_unexpected_password_challenge`.

STEP 2 READY: [P] Mask dashless 32-hex UUIDs too (controls/system §Message
Center). The numeric namespace assertion now uses an independent digest.
Non-vacuous: reverting the dashless mask fails
`test_issue_id_masks_hardware_before_hashing` for that spelling.

STEP 3 READY: [P] F#11 is superseded by origin refusal (transport §§2.5–2.6).
The spec and helper docstring now agree with
`test_a_changed_probe_origin_cannot_be_adopted`.

STEP 4 READY: [P] Retain and document `_Handshake`. A preflight cannot
guarantee the upgrade response and a socket check is too late to prevent
another request. The uv cache lacked aiohttp 3.11, so the floor remains
unverified. Cached 3.13.2, 3.13.3, 3.13.5, 3.14.3, 3.14.4 and 3.14.5
all use `request`, `_loop` and `_ws_response_class` in `_ws_connect`
without passing `allow_redirects`. All seven TLS redirect tests passed
on 3.13.2 and 3.14.5. Breaking the response factory lookup failed
`test_websocket_handshake_aiohttp_contract`. All mutations were restored.

```text
uv run --frozen ruff check
All checks passed!
uv run --frozen ruff format --check
209 files already formatted
uv run --frozen mypy
Success: no issues found in 208 source files
uv run --frozen pytest -p no:cacheprovider -p l3_pairs -q --tb=no --show-capture=no tests/protocol tests/controls/test_system.py tests/transport -k 'not unreachable_port and not unreachable_device'
1542 passed, 4 deselected in 45.92s
```

`git diff --check` exited 0. The temporary offline socket-pair plugin was
removed. The four TCP bind cases, full suite, coverage gate, prek and
commits remain with the orchestrator. No reference comparison or downloads.
