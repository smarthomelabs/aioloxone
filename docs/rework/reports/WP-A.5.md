# WP-A.5 — Wire-level fake Miniserver test kit

Branch `wp/A.5-fake-miniserver`, seven commits on top of `main`; nothing
pushed, nothing merged. Spec:
`docs/rework/prompts/WP-A.5-fake-miniserver.md`.

## 1. What changed

```
dec53be feat(testing): wire-level fake Miniserver over HTTP and /ws/rfc6455
35b4d4d fix(protocol): never forward a salt-prefixed or checktoken auth reply
85f3766 feat(testing): finish the fake's command engine against real drivers
3dac5a9 test(testing): drive the fake with raw aiohttp and the A.4 primitives
71418f0 docs(testing): fake Miniserver guide, LC-A.5-1 and LC-A.5-2
6e746f8 test(testing): pin that every Fault member has a self-test
```

plus this report itself, committed last as `docs(rework): WP-A.5 report`.

| File | One line |
|---|---|
| `src/aioloxone/testing/server.py` | the fake: aiohttp app, command engine, auth/token server side, framing of outbound tables, `Fault`/`FakeMiniserverConfig`/`SentCommand`. |
| `src/aioloxone/testing/encoding.py` | encoders that mirror `protocol/tables.py`'s decoders (value, text, daytimer, weather entries). |
| `src/aioloxone/testing/structures.py` | the synthetic structure and state store, and its uuid constants. |
| `src/aioloxone/testing/pytest_plugin.py` | `fake_miniserver`, `fake_miniserver_config`, `fake_miniserver_factory`. |
| `src/aioloxone/testing/__init__.py` | exports, including the synthetic structure ids. |
| `src/aioloxone/protocol/ll.py` | `is_auth_response` strips the `salt/<hex>/` envelope and knows `checktoken` (found by driving the real `AuthMachine` against the fake). |
| `tests/protocol/test_ll.py` | the two regression tests for that fix (a salt-prefixed auth reply is still auth; a `checktoken` reply is never forwarded). |
| `tests/testing/harness.py` | the self-test driver: raw aiohttp + A.4 primitives, nothing mocked. |
| `tests/testing/conftest.py` | `client_session`, `driver`, `driver_factory`, `connected_driver` (authenticated). |
| `tests/testing/test_*.py` | 185 self-tests: auth flow, HTTP endpoints, state and echo, secured commands, status updates, faults, determinism, cleanup, plugin, corpus replay, secrets, encoding. |
| `tests/corpus/sample-minimal/` | not added here (it arrived with A.2): this WP is the first thing that *replays* it, and its `commands.jsonl` is what `assert_sent_matches_corpus` now checks. |
| `conftest.py`, `pyproject.toml` | load the shipped plugin from the root conftest, `-p no:aioloxone` in `addopts` (see §5). |
| `docs/testing/fake-miniserver.md` | consumer guide + the tagged behaviour table. |
| `LIVE-CHECKS.md` | LC-A.5-1, LC-A.5-2. |
| `CHANGELOG.md` | `## Unreleased` Added (the kit) and Fixed (the auth-reply leak). |

## 2. Verification

| Command | Result |
|---|---|
| `uv run ruff check .` | pass (all checks passed) |
| `uv run ruff format --check .` | pass (103 files already formatted) |
| `uv run mypy` | pass (strict, 102 source files) |
| `uv run pytest -q` | pass — 1682 tests, 12.6 s |
| `uv run python scripts/check_coverage.py` | pass — all 43 modules above 95.00 % |
| `uv run prek run --all-files` | pass — all 16 hooks, including gitleaks, protected files, agent-file sync and the fast pytest subset |
| `uv run python -c "import aioloxone.testing"` | pass, and `pytest` is not in `sys.modules` afterwards |

Coverage of the shipped kit: `corpus.py`, `encoding.py`, `pytest_plugin.py`,
`replay.py`, `structures.py`, `__init__.py` at 100.00 %; `server.py` at
98.90 % (5 statements). The five lines are defensive branches that need a
teardown race on a real socket, not a fake we are allowed to patch: the
websocket reader's `else: break` (aiohttp's server iterator swallows the close
message before the app sees it), the stand-in connection guard in
`_close_with` (nothing on the HTTP path closes a socket), and the
peer-gone-and-send-failed guard in `_send_raw`. Reaching them would mean
fabricating a half-closed aiohttp transport, i.e. patching the fake, which the
WP forbids.

## 3. Non-vacuity evidence

Each defect was reintroduced into `server.py`, the named self-tests were run,
and the file was restored (`cmp` against the pre-proof copy, byte-identical).

| Defect reintroduced | Failing self-tests |
|---|---|
| unknown **command word** answers `Code 404` | `test_state_and_echo.py::test_an_unknown_command_word_is_the_zero_trap_too`, `test_endpoints_http.py::test_any_sps_path_is_a_command` |
| unknown **control** answers `Code 404` | `test_state_and_echo.py::test_unknown_command_is_code_200_with_zero`, `test_endpoints_http.py::test_unknown_command_answers_the_zero_trap` |
| a plain `getjwt` is accepted | `test_auth_flow.py::test_plain_getjwt_is_declined`, `test_endpoints_http.py::test_plain_getjwt_is_declined_over_http_too` |
| the out-of-service header is skipped | `test_faults.py::test_out_of_service_header_precedes_the_close` |
| the keepalive answer carries a body | `test_status_updates.py::test_keepalive_is_answered_with_an_empty_identifier_6` |

The prompt named four defects; the first is two defects in the code (the
unknown-command-word path and the unknown-control path are different returns),
so both are proven. The keepalive assertion had to be strengthened first: it
compared the parsed reply, which a stray body frame does not change, so the
test now also asserts the socket stays silent after the header frame. Without
that change the fourth proof was vacuous — recorded here because it is the
kind of near-miss this WP exists to catch.

## 4. Evidence

Confirmed from the documents and recorded in docstrings with page or section
citations ([D]): key exchange payload and reply, the credential and token
hash chain, encrypted-only commands and plain `getjwt` → `400`, the `420`
auth timeout code, close codes 4003-4008, `enablebinstatusupdate` and the
value/text table layouts, the text row's icon uuid (v16.0 p. 21), keepalive as
header identifier 6, secured `jdev/sps/ios` with one `getvisusalt` challenge
per command and `500` for a wrong visualisation hash, `POST` → 501, the URL
path as the command over HTTP (p. 33).

Observed ([O], from R4 and the fork's captures): the zero trap for an unknown
command/control/action, HTML `<errorcode>404` for an unknown route,
`getkey2`/`getvisusalt` never rejecting a user, the `salt/<hex>/` reply
envelope. Reverse-engineered ([R]): the `io/listening` slot probe;
`[X lxcommunicator]`: the 477 invalid-token code.

Inferred ([I]), each behind a named knob so a hardware answer changes one
line: initial table set, order, empty-table omission and the ack's position
(`initial_tables`, LC-A.5-2); the unauthenticated deadline in seconds
(`auth_deadline`), the issued token lifetime and clamp (`token_ttl`,
`max_token_ttl`), the salt counter (`enforce_salt_registration`), the
challenge-less visualisation command (`require_visu_challenge`) and the fact
that a plain `jdev/sps/io` write to a control marked `isSecured` is **not**
refused — all LC-A.5-1. Two kit policies are tagged [design] rather than
pretending to be protocol facts: the HTTP Basic gate (`auth_mode`) and the
corpus command-matching rule.

New live checks: **LC-A.5-1** and **LC-A.5-2**, both read-only, both open.

## 5. Deviations, and what is left for the owner

- **The suite does not load the plugin through its entry point.** An
  entry-point plugin is imported before pytest-cov starts measuring, so the
  shipped `src/aioloxone/testing/*` measured 0-74 % and the per-module gate
  could not see the shortfall. The root `conftest.py` declares
  `pytest_plugins = ["aioloxone.testing.pytest_plugin"]` and `addopts` carries
  `-p no:aioloxone`. `test_plugin.py` still pins that the `pytest11` entry
  point is registered, so consumers are unaffected. Keep the two changes
  together; dropping `conftest.py` silently empties the kit's coverage again.
  **Owner decision needed:** accept, or move the kit's self-tests to a separate
  pytest run with `-p aioloxone`.
- **No CLI/E2E smoke test.** The prompt's verification assumed A.6's CLI
  exists; `src/aioloxone/cli/` is still an empty placeholder (the CLI is A.15),
  so nothing end-to-end can be driven yet. The self-tests drive the fake with
  raw aiohttp plus `protocol/` primitives instead, which is the stronger form
  of the same check.
- **Corpus command matching changed** from "auth commands match on their
  command word" to "arguments match, `{hash}` matches any hash, and the login
  command's client-uuid and app-name arguments are not compared". The old rule
  let *any* login satisfy a recorded login and could not be satisfied by a
  recorded `getjwt` at all (its client uuid is per run). The user and the
  permission stay strict, and both directions are tested.
- **TLS is not modelled** (prompt lists it as optional-if-cheap): a self-signed
  variant needs an `SSLContext`, which library code never builds (AGENTS.md
  rule 5), so it belongs in the consumer's fixture, not the kit.
- **`Fault` is complete, the endpoints are not the whole protocol.**
  Implemented faults: `CLOSE_4003/4004/4005/4006/4007/4008`, `CLOSE_1011`,
  `CLOSE_1000`, `CLOSE_CODE`, `STALL`, `DROP_TCP`, `REFUSE_CONNECTIONS`,
  `NO_REPLIES`, `REPLY_DELAY`, `AUTH_TIMEOUT`, `LL_CODE_503`, `LL_CODE_901`,
  `LL_CODE_477`, `OUT_OF_SERVICE`, `ESTIMATED_HEADER`, `GARBAGE_HEADER`,
  `TRUNCATED_BODY`, `CHANGE_LAST_MODIFIED` (23;
  `test_faults.py::test_no_fault_member_is_left_unarmed` reads that module's
  own source and fails if a member is added to `Fault` without being armed in a
  self-test — proven by adding a dummy member and watching it fail).
  Implemented endpoints: the websocket command socket, `/jdev/cfg/apiKey`,
  `/jdev/cfg/api`, `/jdev/sys/getPublicKey`, `/jdev/sys/info`,
  `/data/LoxAPP3.json`, `/data/LoxAPPversion3.json`,
  `/jdev/sps/LoxAPPversion3`, `/jdev/sps/home`, `/jdev/sps/io/listening`, the
  generic `/jdev/sps/…`, `/jdev/sps/io/…`, `/jdev/sps/ios/…`, `/jdev/sys/…`
  command routes, HTML 404 for any other `/jdev` or `/data` path, 501 for
  `POST`.
- **What R4 describes that the fake does not model, and why:** statistics and
  the mini-log endpoints (`jdev/sps/mini/…`) — A.13 owns them and `add_handler`
  is the extension point they will use; the Audioserver and intercom command
  families — A.14, same extension point; UDP discovery and the `enc` broadcast
  — no socket type the kit may open on loopback-only policy; per-user
  `VisuAuth` permission checks beyond the single visualisation code — the
  protocol document describes the hash chain, not the per-user ACL, so a fake
  would be inventing policy; `checkuservisupwd` per-entry codes — same reason;
  the real firmware's *timings* (how long the auth deadline is, how fast the
  first table follows the ack) — a config knob plus LC-A.5-1/LC-A.5-2, not a
  constant; event slots (`jdev/sps/io/listening` always answers `[]`) — the
  fake holds no slots, and the fork only polls the probe; NfcCode `events`
  payloads — credential-shaped by rule 2, so a test supplies its own synthetic
  value with `push`.
- **How the integration (B.3) loads the plugin:** it does nothing. Installing
  `aioloxone` registers the `pytest11` entry point named `aioloxone`, so
  `fake_miniserver`, `fake_miniserver_config` and `fake_miniserver_factory`
  are ordinary fixtures in the integration's tests; override
  `fake_miniserver_config` in a test module to steer one device, use
  `fake_miniserver_factory.create(...)` for a second. `-p no:aioloxone`
  disables it, and `import aioloxone.testing` never imports pytest, so a
  non-pytest harness (or the library's own suite) uses
  `run_fake_miniserver(...)`/`FakeMiniserverFactory` directly.
  **Owner decision needed for B.3:** whether the integration copies
  `tests/testing/harness.py` (the wire driver the self-tests use) into its own
  test suite or whether a shipped harness is worth adding to
  `aioloxone.testing` — copying keeps the shipped surface small; shipping one
  means the kit owns a client-shaped API that A.6 is about to provide anyway.
- **Hardware steps left:** run LC-A.5-1 and LC-A.5-2 (read-only). The exact
  questions: (a) how many seconds does an unauthenticated socket get before
  `420` and the close, what token lifetime does the device hand out
  unasked and does it clamp a longer request, does it refuse an `enc` command
  whose salt it never announced, what does a visualisation command get with no
  outstanding `getvisusalt`, and is a plain `jdev/sps/io` write to a control
  marked `isSecured` refused? (b) which header identifiers arrive after
  `enablebinstatusupdate`, in what order, is a table with no rows announced,
  and does the `Code 200` acknowledgement precede the first table frame?
