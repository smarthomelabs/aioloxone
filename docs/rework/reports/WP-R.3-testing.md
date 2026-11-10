# WP-R.3 lane `testing` — report

Lane repository `~/r3-lanes/testing`, branch `wp/R.3-testing`. Lane base commit
(`.r3-removal`): `9dd6723c30a219902a756973de0a8ad196f776c1`. The branch holds
exactly that one commit followed by this lane's own commits:

| commit | subject |
|---|---|
| `6994187` | testing: rebuild the synthetic house and the server-side encoders |
| `c119de0` | testing: rebuild the fake Miniserver from the test-kit spec |
| `c39a2da` | testing: cover replay, determinism, cleanup, plugin pairing and secrecy |
| (this file) | docs(rework): WP-R.3 testing lane report |

No push, no tag, no dependency change, no `uv.lock` change.

## Summary

* Rebuilt from `docs/spec/testing.md` (with `protocol.md`, `auth.md`,
  `transport.md`, `docs/corpus.md` for the rules the device honours):
  `structures.py`, `encoding.py`, `server.py`. Additive edits to `corpus.py`
  (the single `HASH_PLACEHOLDER` constant, testing §10) and `__init__.py`
  (export `LlCode401`, docstring points at the spec instead of the
  non-normative `docs/testing/fake-miniserver.md`).
* 14 of the row's 15 test paths written from the spec (`__init__.py`,
  `conftest.py` and 12 test modules; `harness.py` see BLOCKED-1/2). 197 kit
  self-tests (`PYTHONPATH=src uv run --no-sync pytest tests/testing`), all
  green; the kit is validated with raw aiohttp plus the protocol primitives only
  (testing §8.3).
* All seven `aioloxone.testing` modules at **100 % statement and branch**
  coverage in the full suite.
* **BLOCKED:** the integration harness of testing §8 — the transport client is
  not in this lane's base (details below). The integration smoke is the
  orchestrator's (BLOCKED: integration smoke).

## Per module

AUDIT.md is not in the lane repository; the class column is read from
`.r3-forbidden` (listed = Ported/Exposed, arrived as an interface stub) and the
lane row.

| module | class before | inputs read | interface result |
|---|---|---|---|
| `testing/structures.py` | Ported/Exposed (stub) | testing §1.2, §1.3, §5.2, §10; structure.md §3 (minimal house), controls/inputs.md + lighting.md (state names) | snapshot names and signatures unchanged; `DEFAULT_ICON_UUID`, `DEFAULT_LAST_MODIFIED` now bound and in `__all__` (additive) |
| `testing/encoding.py` | Ported/Exposed (stub) | protocol §2.1, §2.4, §4.1–4.2, §5.1–5.5, §10.3; vectors `tables.json`, `framing.json` | unchanged (no addition) |
| `testing/server.py` | Ported/Exposed (stub) | testing §1–§6, §9.3, §10; auth §1–§9; protocol §1–§3, §6, §8; transport §2.7, §3.1, §3.4–3.6, §5.7, §6.5; controls/system.md (sys/info), controls/intercom.md (securedDetails) | every snapshot name, signature, dataclass field and enum member kept. Additions: `Fault.OVERSIZED_FRAME`, `LL_CODE_423`, `HTTP_STATUS` (testing §4.2); config fields `announce_empty_tables`, `ack_after_tables`, `file_identifier`, `stale_key_401_after`, `keyexchange_401`, `ll_code_401`, `https_status` (testing §3), `clock` (§1.4 determinism); `FakeMiniserver.push_text` (§5.2, §8.4); class `LlCode401`; `FakeMiniserverFactory.__call__`; `UserAccount`, `EchoRule`, `LlCode401`, `FakeMiniserverFactory` added to `__all__` |
| `testing/corpus.py` | kept (not forbidden) | testing §6.2, §10 | addition: `HASH_PLACEHOLDER` |
| `testing/replay.py` | kept | — | unchanged |
| `testing/pytest_plugin.py` | kept | testing §7 | unchanged |
| `testing/__init__.py` | kept | testing §1.3 | addition: `LlCode401` export |

`scripts/provenance/interface_check.py` does not exist in the lane repository,
so the check above was done by running `stubgen` on the rebuilt modules into
scratch (not committed) and diffing against
`docs/provenance/interface/aioloxone/testing/*.pyi`: the only differences are the
additions listed (and `SentCommand.received_at`'s `default_factory`, which the
snapshot records as `Incomplete`). The orchestrator's `interface_check.py` run is
the binding one.

## Gate commands, as run

```
uv run --no-sync ruff check .                 -> All checks passed!
uv run --no-sync ruff format --check .        -> 123 files already formatted
PYTHONPATH=src uv run --no-sync mypy          -> 4 errors, all in src/aioloxone/transport/__init__.py
                                                 (outside this row; imports missing submodules)
                                                 lane files: Success, no issues (21 files)
uv run --no-sync pytest                       -> cannot import aioloxone without PYTHONPATH (the lane
                                                 venv does not install the project)
PYTHONPATH=src uv run --no-sync pytest        -> 10 collection errors (tests/r3/*, tests/test_package.py:
                                                 scripts/check_package_contents.py etc. absent in the lane)
PYTHONPATH=src uv run --no-sync pytest --ignore=tests/r3 --ignore=tests/test_package.py --ignore=tests/meta
                                              -> 10 failed, 2580 passed
uv run --no-sync python scripts/check_coverage.py
                                              -> FAIL, 1 module: src/aioloxone/transport/__init__.py 0.00 %
                                                 (outside this row); every testing module 100.00 %
uv run --no-sync prek run --all-files         -> not run: it runs fixing hooks over the whole
                                                 repository, which this lane's instructions forbid
git ls-files -- src/aioloxone/testing tests/testing
                                              -> the 7 src modules and 14 test files of the row
run_gate.sh / interface_check.py              -> BLOCKED: gate tooling (scripts/provenance/ is not in
                                                 the lane repository); no gate summary lines exist
```

The 10 failures are the lane base's own and unchanged by this work: before any
change the same command gave `10 failed, 2383 passed` with the same ten ids —
`tests/protocol/test_no_io_imports.py::test_importing_the_package_never_pulls_a_forbidden_module`
(spawns `python -E`, which drops `PYTHONPATH`) and nine
`tests/test_gitleaks_allowlist.py` cases (files absent in the lane).

Similarity numbers (vs reference and vs pre-rewrite) cannot be produced here:
**BLOCKED: gate reference / gate tooling** — the orchestrator's
`scripts/r3/gate.sh testing` is the verdict.

## Improvements (testing.md §Improvements, WP-R §5)

| item | disposition |
|---|---|
| Harness shipped, not copied (§8, N2) | **BLOCKED** — see BLOCKED-1 |
| Fault-list completeness (§4) | **done**: `test_faults.py::test_every_fault_member_has_a_trigger_check` fails on any `Fault` member without a check; `test_walk_every_fault` injects every member (26) |
| Completeness as a table (§4.2, §9.3) | **done, fake side**: each §3 knob and §4 fault has a kit test of its trigger; the §9.3 `kit-*` ids are pinned on the fake side (`kit-one-time-key`, `kit-bootstrap-routes`, `kit-ack-after-tables`, `kit-file-identifier-0`, `kit-file-fetch-autht`, the empty-table and file-identifier vectors); the client-side halves are BLOCKED-3 |
| Determinism (§1.4) | **done**: `test_determinism.py` compares raw frames of two seeded runs byte-for-byte; every minted value (RSA key pair included — primes drawn from the seeded stream) comes from `seed` |
| Vacuity defence (§5.3) | **done**: no echo rule ⇒ `Code 200` `"0"` and no state moved; tests assert on `fake.states` and pushed tables |
| Vectors shared across languages | **done**: vectors are loaded from the JSON, never retyped |
| Orchestrator gap list | apiKey shape **done** (single-quoted pseudo-JSON, `httpsStatus` only with the knob); `fenc` reply **done** (only the §7.7 value is encrypted; tests decrypt the value); `getkey` answers a key only **done**; spent key refused **done**; structure over the authenticated websocket **done**; unauthenticated structure request refused **done** (ws `400`, HTTP refused); LL value of any JSON type **done** through `add_handler` (array value test), but see GAP-1; `/jdev/sys/info` XML stays `ll-unparsable` **done**; legacy `refreshtoken`/`gettoken` refused **done**; "`Authenticated` on every entry" is the auth machine's (protocol lane), nothing in the kit |
| Corpus `ll-dialects` `[O]` tag (protocol §6.8 asks the testing lane) | **not done**: `tests/corpus/` is not in this row |

## Vectors

| file | cases present | loaded by a kit test |
|---|---|---|
| `tables.json` | 14 | 14 (`test_encoding.py::test_tables_vector_reencodes_to_its_body`) |
| `framing.json` | 39 | 8 `parse-header-*` (`test_framing_header_vector_round_trips`) + the 4 cases §3/§9.3 name as knob pins: `stream-exact-header-2-empty-value-table`, `stream-exact-header-3-empty-text-table` (`announce_empty_tables`), `stream-header-1-text-file`, `stream-header-0-text-reply` (`file_identifier`) |
| `messages.json` | 10 | 1 (`msg-text-file-produces-none`, the `file_identifier` pin) |
| `transport.json` | 104 | 0 — `initial-*` and `escalate-*` are the client predicates' arguments; the predicates live in the transport package, absent here (BLOCKED-3) |

The other vector files belong to other layers (testing §9.1: per-layer vectors
stay per layer).

## Property and mutation results

`hypothesis` (in `test_encoding.py`): round trip of every encoder/decoder pair —
value, text (plus "body length is a multiple of 4"), daytimer, weather tables,
the header, the uuid wire form — plus "arbitrary bytes never raise from the
table decoders" and "arbitrary header bytes raise only the protocol error's
three header reasons". All pass.

Mutation (`mutmut`): not run — RUN-R.3 step 3 assigns the baseline to the
protocol and auth lanes.

## Non-vacuity

Each defect was reintroduced in the working tree, the named test run, then the
file restored with `git checkout`:

| defect reintroduced | failing test |
|---|---|
| a one-time key never spent | `test_auth_flow.py::test_a_spent_key_is_refused_401`, `::test_stale_key_401_after_makes_a_key_reusable` |
| aiohttp access log left on | `test_endpoints_http.py::test_file_fetch_autht_succeeds_once_per_key_and_is_never_logged` |
| an `io` write without an echo moves state / answers `"1"` | `test_state_and_echo.py::test_an_io_write_without_an_echo_rule_changes_nothing` |
| text table without its 4-byte pad | `test_encoding.py::test_tables_vector_reencodes_to_its_body[text-padding-cases-0-5-7]`, `::test_text_table_round_trips` |
| plain `getjwt` accepted | `test_auth_flow.py::test_a_plain_getjwt_is_refused_400` |
| seed ignored | `test_determinism.py::test_one_seed_gives_byte_identical_frames` |
| empty table announced with an estimated header | `test_status_updates.py::test_announce_empty_tables_sends_the_vector_pinned_zero_length_header` |
| one visualisation challenge releasing two commands | `test_secured_commands.py::test_a_challenge_is_spent_by_its_command` |
| a handler route answering before authentication | `test_endpoints_http.py::test_a_handler_route_is_gated_like_every_other_command` |
| the structure file served over HTTP | `test_endpoints_http.py::test_the_structure_file_is_refused_over_http` |

## BLOCKED items

* **BLOCKED-1 — the integration harness (testing.md §8.2, §8.4; lane row "N2").**
  `MiniserverHarness`, `run_harness(fake=…, client_session=…, config=…)`,
  `harness.setup()`/`.session`/`.push`/`.push_text`/`.feed`/`.echo`/`.sent`/`.inject`/`.clear_faults`,
  the `miniserver_harness` fixture and the §10 test that imports every §8.4 name
  are **not built**. The harness binds a contract-shaped client
  (`MiniserverClient`, `connect()` then `start_updates()`), and the lane base
  carries no client: `src/aioloxone/transport/` holds only `__init__.py`, which
  imports `aioloxone.transport.cloud/http/session/websocket` — none present, so
  `import aioloxone.transport` raises `ModuleNotFoundError`. The row says
  "Dispatch after the transport (WP-A.6/A.7) merges"; this base predates it.
  Also note `docs/spec/README.md` places the harness in "the harness module",
  a path the row's file list does not name. The fake-side steering the harness
  wraps is all present (`push`, `push_text`, `feed`, `echo`, `sent`, `inject`,
  `clear_faults`, `add_handler`).
* **BLOCKED-2 — `tests/testing/harness.py` "deleted with `git rm`".** The file
  does not exist in the lane base, so there is nothing to remove.
* **BLOCKED-3 — client-side conformance halves (testing §9.3, §4.3).** The
  `kit-*` scenarios that need a client (`kit-empty-table-window`,
  `kit-ack-after-tables` client half, `kit-stale-key-retry`,
  `kit-keyexchange-401`, `kit-401-quiet-retry`, the setup() half of
  `kit-bootstrap-routes`) and the `transport.json` `initial-*`/`escalate-*`
  vectors need the transport package (absent, BLOCKED-1). The fake-side
  triggers are tested.
* **BLOCKED: integration smoke** — run by the orchestrator, outside the lane.
  Expect it to fail on any integration import of the §8.4 harness names.
* **BLOCKED: gate tooling / gate reference** — `scripts/provenance/` is not in
  the lane repository; no similarity or interface-check numbers from this side.

## Spec gaps (interpretations taken, for review)

The spec leaves these details open; the fake implements the reading named here
and nothing else depends on it. Each is a candidate for an owner ruling.

* **GAP-1 (protocol.md §6.5b):** "the fake Miniserver's slot-list probe answers
  an array value" — no spec names that route, so it is **not modelled**; an
  array value is reachable through `add_handler` (tested).
* **GAP-2 (auth.md §7.7):** how an *object* reply value is serialised before
  `fenc` encryption is not stated; the fake encrypts its compact JSON text (a
  string value is encrypted as is).
* **GAP-3 (testing.md §3 `require_visu_challenge`):** "off skips that check" vs
  "with no challenge outstanding the fake still answers 500/401" — read as: off
  = the most recent challenge is not consumed (one challenge serves many
  commands); with no challenge ever issued the 500/401 pair still holds.
* **GAP-4 (testing.md §3 `stale_key_401_after`):** the number's meaning is read
  as "a key serves `max(1, n)` token-hash commands"; `0` (default) = strict.
* **GAP-5 (testing.md §4.2, socket faults):** "at the moment the fault says" —
  `inject` acts on every open socket at once; with none open the fault fires on
  the next `count` (default 1) sockets right after the handshake.
* **GAP-6 (testing.md §4.2 `LL_CODE_503`/`LL_CODE_901`):** the command that gets
  the code is not named; all four `LL_CODE_*` faults answer the next `count`
  token/password commands (`getjwt`, `authwithtoken`, `checktoken`, `refreshjwt`).
* **GAP-7 (codes not stated):** `checkuservisupwd` with a wrong hash → `500`;
  plain `securedDetails` → `400`; legacy `refreshtoken`/`gettoken` → `400`;
  HTTP `data/LoxAPP3.json` → HTTP `401`; protected HTTP route without
  credentials → HTTP `401`; the key-exchange success value → `""` (auth §2.5
  leaves it open); `tokenRights` → the synthetic `4`.
* **GAP-8 (testing.md §5.2 `echo`):** `value=None` read as "the action's own
  number"; a non-numeric action never fires such a rule.
* **GAP-9 (testing.md §2 table set):** daytimer and weather tables have no data
  source in the spec; the fake keeps none, so those tables are only ever
  announced empty (with `announce_empty_tables`).
* **GAP-10 (testing.md §3 gate):** the gate rides `AuthMode` (`BASIC` = on,
  default; `NONE` = off); "protected HTTP route" read as "needs HTTP basic
  credentials of a configured user" — the only HTTP authentication the enum's
  name suggests.
* **GAP-11:** `api_version` and `mac_address` stay in the config (interface) but
  no spec row names a route answering them.

## Clean-room statement

Read: the instruction file named in the dispatch, and inside the lane only
`docs/spec/` (testing, protocol, auth, transport, structure §3–4 excerpts,
controls/system.md, controls/intercom.md, controls/inputs.md and lighting.md
excerpts), `docs/spec/vectors/`, `docs/corpus.md`,
`docs/provenance/interface/` (README and the testing `.pyi` files), the rebuilt
library modules under `src/aioloxone` (protocol, structure, contract, errors,
transport `__init__`), the kept testing modules, `tests/corpus/`,
`tests/fixtures/structure/minimal.json`, `AGENTS.md`, the
`aioloxone-lib` skill's testing reference, `pyproject.toml`, `conftest.py`,
`scripts/check_coverage.py` and `LANE.json`.

Of the paths `.r3-forbidden` lists, the three `src/aioloxone/testing/` ones
(`encoding.py`, `server.py`, `structures.py`) were opened **in their lane-base
form only** — the interface stubs written by `build-lane-repo.sh`
(`NotImplementedError` bodies, byte-for-byte the snapshot signatures) — because
they are this row's targets and had to be read before being overwritten; no
derived body exists in this repository. The `tests/testing/*` paths it lists did
not exist in the lane base and were written from the spec. Nothing outside the
lane repository was read except the instruction file; no reference project, no
installed package, no other lane. No tool output claimed an incident.

## Round 2 (lane rebuilt on the reviewed audit, transport in the base)

Lane base is now `4f311cadbc2624e4f6b5ec2eed863919e8400e64` (`.r3-removal`); the
round-1 commits were replayed by the orchestrator as `48746df`, `03595db`,
`57e3278`, `79f6ff9` (the commit ids in the table at the top are the round-1
ids). The lane venv had to be recreated with `uv sync --frozen
--no-install-project` (no dependency or lock change). Round-2 commits:

| commit | subject |
|---|---|
| `476bf91` | testing: align the fake with the client's view of the kit |
| `a8da2f8` | testing: ship the integration harness of testing.md section 8 |
| `3f540fb` | testing: add the client-side kit scenarios of section 9.3 |
| `4a4bb99` | testing: default the fake's user to the generic name the transport suite logs in with |
| (this edit) | docs(rework): WP-R.3 testing report, round 2 |

### BLOCKED-1 resolved: the harness

`MiniserverHarness`, `run_harness(*, client_session, fake=None, config=None,
**client_options)` and the `miniserver_harness` fixture ship and drive the real
`aioloxone.transport.MiniserverClient` against the rebuilt fake.

* **Placement (BLOCKED-spec note kept):** `docs/spec/README.md` places the
  harness in "the harness module", a file the lane row does not list, while the
  row and testing.md §8.4 say only "in `aioloxone.testing`". The harness lives
  in **`src/aioloxone/testing/server.py`** (the row's module for the device it
  wraps) and is re-exported from `aioloxone.testing`; the fixture is in
  `pytest_plugin.py`. A move to its own module is an owner ruling.
* `config=` and `fake=` together are refused; the caller's `ClientSession` is
  never closed; every device the harness built or started is stopped; extra
  keywords go to `MiniserverClient` (token, clock, window, store).
* The fixture has no caller to borrow a session from, so it owns one
  `aiohttp.ClientSession` per test (test scaffolding, not the library's client
  path that `AGENTS.md` rule 5 governs) — noted for review.
* `test_plugin.py::test_every_section_8_4_name_imports` imports every §8.4
  name (testing §10); further harness tests cover steering, faults, teardown,
  the session rule and the configured-user login.

### BLOCKED-3 resolved, mostly: client-side scenarios

Through the harness (clearly separated from the §8.3 raw self-tests):

| pin | result |
|---|---|
| `kit-empty-table-window` | **pass** (and without the announcement the window expires) |
| `kit-file-identifier-0` | **pass** for 0 and 1 |
| `kit-bootstrap-routes` | **pass** |
| `kit-stale-key-retry` | **pass**, strict (one fresh-key retry, token kept) and `stale_key_401_after=2` (no retry) |
| `kit-keyexchange-401` | **pass** for the pass half (`public-key-stale`, connection class, one `keyexchange`, one key fetch); the cross-pass `PUBLIC_KEY_FAILURE_LIMIT` count needs the supervisor (WP-A.7), not in the base — **BLOCKED** |
| `kit-one-time-key` | **pass** (token auth + kill, each hashed command behind its own `getkey`) |
| `kit-ack-after-tables` | **strict xfail — spec conflict (GAP-12)** |
| `kit-401-quiet-retry` | **BLOCKED** — needs the supervisor and `should_escalate_auth_failure`, neither in the base |
| `kit-file-fetch-autht` | client half **BLOCKED** — `MiniserverClient` has no `fetch_file` (transport §5.7) in the base; the fake half is tested raw |

Vectors: `transport.json` `initial-*` 7/7 now loaded by the kit
(`test_status_updates.py`); `escalate-*` 0/3 — **BLOCKED** (no escalation
helper in the base).

### Fake changes from running tests/transport against it

`tests/transport/conftest.py`'s `SpecFake` subclasses the fake and overrides
private hooks of the pre-R.3 kit (`_handle_api_key`, `_auth_command`,
`_answer_command`, `_send_ll`, `_issue_token`). None of them exists in the
rebuilt fake, so those overrides are dead and `SpecFake` *is* the rebuilt fake
plus a few unused attributes — the four bridged answers (probe shape, `fenc`
value, `getkey`, authenticated structure) come from the rebuild itself.
`tests/transport` was not edited.

The first run exposed one bug and several unspecified choices where the kit
now follows the interface its consumers already use (commit `476bf91`):

* **bug:** `getkey2`/`getvisusalt` did not percent-decode the user, so a user
  name with a space could not log in;
* `add_handler`: the handler's text is the `Code 200` **value** (encrypted
  under `fenc`), `None` passes on to the core answer (was: raw reply text);
* `LL_CODE_*` faults answer the **next command**, whatever it is (GAP-6 revised);
* `connections` counts **open** sockets (`connections_opened` added for the total);
* the structure request records as route `data`, args `("LoxAPP3.json",)`;
* an echo rule without a value reads `on`/`off` as 1/0 besides a number (GAP-8 revised);
* `STALL`/`NO_REPLIES`/`REPLY_DELAY` act on the websocket only;
* `securedDetails` answers `"0"` unless a handler supplies content — the kit
  no longer invents stream credentials (GAP-7 revised);
* defaults: user `loxone` (generic name, the one the transport suite logs in
  with), visualisation code `0000`, text state `test text`; the synthetic ids
  were re-minted with no run of four zeros so `0000` never appears inside an
  id in a log line.

Result, `PYTHONPATH=src uv run --no-sync pytest tests/transport`:
**223 passed, 14 failed** (before these changes: 172 passed, 65 failed). What
still differs:

| failing test(s) | cause | owner |
|---|---|---|
| `test_bootstrap_runs_in_the_documented_order`, `test_the_token_path_reuses_a_stored_token` | the fake records the HTTP probe and key fetch — testing §9.3 `kit-bootstrap-routes` requires it | transport tests |
| `test_a_refused_upgrade_carries_the_status` | `REFUSE_CONNECTIONS` drops the TCP connection (testing §4.2 → transport §3.6 row 9) and the client's §3.3 retry then succeeds; the test expects an HTTP 503 | transport tests / owner |
| `test_two_concurrent_commands_are_correlated` | a known control with no echo answers `"0"` (testing §2 zero algebra); the test expects `"OK"` | transport tests |
| `test_firmware_below_the_floor_…`, `test_the_session_reports_its_probe`, `test_an_expired_certificate_warns` | set `SpecFake.probe_version` / `.https_status` attributes; the rebuilt fake's knobs are `FakeMiniserverConfig.firmware_version` / `.https_status` | transport tests |
| `test_the_structure_file_timeout`, `test_a_close_while_the_file_is_outstanding`, `test_a_weak_password_is_warned_once`, `test_a_file_answer_that_is_not_the_structure_fails_the_pass[*]` (3), `test_close_during_the_http_phase_stops_the_pass` | depend on `SpecFake`-only knobs bound to old private hooks (`file_delay`/`_answer_command`, `file_close_code`, `weak_password`, `file_answer`, `SlowProbe._handle_api_key`) that the spec gives the kit no knob for | transport tests (or an owner-approved kit knob) |

`mypy` reports 15 errors in `tests/transport/conftest.py` (the dead hook
overrides), and `check_coverage.py` now fails on
`src/aioloxone/transport/session.py` at 94.77 % because those 14 tests no
longer reach their paths — both are the transport row's to adapt.

### Full suite (round 2)

```
PYTHONPATH=src uv run --no-sync pytest          -> 10 collection errors (tests/r3/*, tests/test_package.py:
                                                   scripts absent in the lane)
PYTHONPATH=src uv run --no-sync pytest --ignore=tests/r3 --ignore=tests/test_package.py --ignore=tests/meta
                                                -> 24 failed, 2824 passed, 1 xfailed
   = the 10 lane-base failures of round 1 (test_no_io_imports, 9 gitleaks) + the 14 tests/transport above;
     tests/testing: 218 passed, 1 xfailed, 0 failed
uv run --no-sync python scripts/check_coverage.py -> FAIL, 1 module: transport/session.py 94.77 %;
                                                   all 7 aioloxone.testing modules 100.00 %
uv run --no-sync ruff check . / format --check . -> pass / 138 files formatted
PYTHONPATH=src uv run --no-sync mypy            -> 15 errors, all tests/transport/conftest.py; lane files clean
```

No `tests/testing` file existed in the new base either, so there were no
"old tests/testing failures" to retire: all 14 row test files are this lane's.

### Non-vacuity (round 2)

| defect reintroduced | failing test |
|---|---|
| the harness closes the caller's session | `test_plugin.py::test_run_harness_owns_teardown_and_never_closes_the_callers_session` |
| the harness leaves a device it built running | same test |
| the challenge user not percent-decoded | `test_plugin.py::test_the_harness_logs_in_as_the_devices_configured_user` |
| empty tables never announced | `test_status_updates.py::test_kit_empty_table_window` |
| `ll_code_401` ignored | `test_auth_flow.py::test_kit_stale_key_retry_strict` |

### Spec gaps (round 2)

GAP-1 to GAP-11 above stand as listed; GAP-1 now also covers that a handler
answers a string value only, so no route of the kit answers an array value;
GAP-6, GAP-7 and GAP-8 changed reading as described in "Fake changes" (still
open for an owner ruling). New:

* **GAP-12 (testing.md §9.3 vs transport.md §3.5):** `kit-ack-after-tables`
  says the pass completes with the acknowledgement after the first table
  frame; transport §3.5 (and vector `initial-005`) count only tables completed
  since the acknowledgement, so the client correctly times out. Kept as a
  strict xfail naming the conflict.
* **GAP-13 (README vs row):** the harness module placement (above).
* **GAP-14 (testing.md §5.4):** what a handler returns (raw reply vs value)
  and what `None` means are unstated; the kit follows the consumers' reading.

## Round 3 (lane rebuilt on r3/integration with WP-A.7 and the owner's 2026-11-11 kit rulings)

Lane base `c28353f41294e8d97d76fa4eb4ec939e6b9592cb` (`.r3-removal`); the nine
earlier commits were replayed as `9b1c712` … `d0cc42d`. The venv was recreated
with `uv sync --frozen --no-install-project` (no dependency or lock change).
Round-3 commits:

| commit | subject |
|---|---|
| `f1cc9e1` | testing: apply the 2026-11-11 kit rulings to the fake, the harness and the plugin |
| `a524f70` | testing: gather the section 9.3 client scenarios in their own module |
| (this edit) | docs(rework): WP-R.3 testing report, round 3 |

### The review's items

1. **GAP-12 — `kit-ack-after-tables`.** The fake's ack position is §2/§3's one
   statement: the `Code 200` after the first table's header+body pair, before
   the next table's header (`test_status_updates.py::test_ack_after_tables_puts_the_ack_after_the_first_table`).
   The client scenario now **expects CONNECTED** (`test_kit_scenarios.py::test_kit_ack_after_tables`),
   but it is still marked a strict xfail, with a new reason: the **client**
   (`transport/session.py` `_record_arrival`) still drops a table that completes
   before the acknowledgement, so it does not yet implement transport §3.5 as
   amended (vector `initial-008`, which the kit loads and passes). That is the
   transport row's fix; the strict xfail turns red the day it lands. I did not
   drop the marker, because the scenario fails today for a reason outside this
   row — **flagged for the coordinator**.
2. **GAP-13 — harness module.** `MiniserverHarness` and `run_harness` live in
   `src/aioloxone/testing/harness.py`; `aioloxone.testing` re-exports them
   **lazily** (PEP 562 `__getattr__`), because `import aioloxone.testing.server`
   runs the package `__init__` first and an eager re-export would import the
   client. `server.py` imports nothing from `aioloxone.transport`.
   `test_plugin.py::test_the_fake_never_imports_the_client` checks it in a fresh
   interpreter.
3. **§8.6.** `pytest_plugin.py` ships the function-scope, overridable
   `client_session` fixture; `miniserver_harness` requests it.
   `test_client_session_is_created_exactly_once_in_src` finds exactly one
   `ClientSession(` in `src/`, inside that fixture (AST-checked). The kit's
   conftest no longer defines `client_session`, so every raw self-test uses the
   plugin's fixture. `TestAConsumerOverridesClientSession` shows a consumer
   override reaching the harness, with the kit never closing it.
4. **§4.1a / §4.2.**
   - `LL_CODE_*` without `route=` answer only the next token or password command
     (`getjwt`, `gettoken`, `authwithtoken`, `refreshjwt`, `checktoken`), before
     the `ll_code_401` knob.
   - `route=` fires on the first command whose decrypted text starts with it:
     socket faults on websocket commands only, `LL_CODE_*` over HTTP
     `jdev/`/`data/` too.
   - `HTTP_STATUS` takes `path=`, the `/ws/rfc6455` upgrade included.
   - Re-arming replaces.
   - A fault answers before handlers, and its command stays recorded.
   - `gettoken` joined the pre-auth word set.
5. **Knobs.**
   - **K2:** `ll_code_401` is re-armable; a new value restarts the count and the
     clock, `None` disarms, and a fault-answered command does not spend it.
   - **K3:** `unsecure_pass`.
   - **K4:** `revoke_token(token)`.
   - **K5:** `structure_text`.
   - **§5.4:** handlers return any JSON value (`CommandReply = JSONValue | None`),
     `None` falls through, and handlers may wait (only their own socket waits).
     `stop()` now also cancels a pending HTTP handler.
6. **New §9.3 pins**, each with a test:
   - `kit-fault-route`: `test_faults.py::test_kit_fault_route`.
   - `kit-ll-code-target`: `test_faults.py::test_kit_ll_code_target`, plus the
     client half in `test_kit_scenarios.py`.
   - `kit-401-rearm`: `test_auth_flow.py::test_kit_401_rearm`.
   - `kit-unsecure-pass`: `test_auth_flow.py::test_kit_unsecure_pass`, plus the
     client's single warning in `test_kit_scenarios.py`.
   - `kit-revoke-token`: `test_auth_flow.py::test_kit_revoke_token`, plus the
     client falling back to the password.
   - `kit-structure-text`: `test_status_updates.py::test_kit_structure_text`,
     plus the client failing the pass.
   - `kit-handler-pass-through`: `test_endpoints_http.py::test_kit_handler_pass_through`
     and `::test_stop_cancels_a_handler_that_never_returns`.
7. **Review lows.**
   - The `add_handler` docstring now states §5.4.
   - `run_harness` reads a new public `FakeMiniserver.running` property instead
     of `_runner`. This is an **additive name not yet in the owner's snapshot**,
     to be added with the 2026-11-11 snapshot items.
   - The §9.3 client scenarios moved to `tests/testing/test_kit_scenarios.py`.
     **Note:** that path is not in `LANE.json`'s target list (the coordinator
     asked for a separate file); if the gate refuses it, the scenarios can move
     back into a listed module.
8. **Supervisor scenarios, through `run()` under the harness.** A
   `ScaledClock` (1000× wall time) drives the back-off and the 300 s line.
   - `kit-401-quiet-retry`: `ll_code_401(count=3)` is retried quietly to
     CONNECTED with four `getjwt` and no `AuthRequired`; a long stretch
     escalates **once**, `run()` raises `LoxoneInvalidCredentialsError`, and no
     login follows.
   - The `escalate-*` vectors: 3/3 loaded.
   - The cross-pass count of `kit-keyexchange-401`: after a CONNECTED pass the
     device turns stale and drops the socket; the supervisor's passes push the
     machine's `public_key_failures` past `PUBLIC_KEY_FAILURE_LIMIT`
     (`public_key_repair_hint` true), with one key fetch per pass. The
     transport has no public read-out of that count, so the test reads it
     through the session's private `_machine` — noted for the transport row.
     The first pass alone cannot show it, because `run()` ends when the first
     pass fails (transport §3.7).

### Interface

Additions only, versus the committed snapshot:
- `harness.py` (`MiniserverHarness`, `run_harness`);
- `FakeMiniserver.revoke_token` and `.running`, plus `.connections_opened`
  from round 2;
- `FakeMiniserverConfig.unsecure_pass` and `.structure_text`;
- the `client_session` fixture;
- `JSONValue` and the widened `CommandReply` alias.

All except `running` and `connections_opened` are owner snapshot items the
contract-pending section already lists.

### Numbers (round 3)

```
PYTHONPATH=src uv run --no-sync pytest tests/testing         -> 248 passed, 1 xfailed (kit-ack-after-tables, above)
PYTHONPATH=src uv run --no-sync pytest                       -> 10 collection errors (tests/r3/*, tests/test_package.py)
PYTHONPATH=src uv run --no-sync pytest --ignore=tests/r3 --ignore=tests/test_package.py --ignore=tests/meta
                                                             -> 44 failed, 2949 passed, 1 xfailed
   = 10 lane-base failures (test_no_io_imports, 9 gitleaks) + 34 tests/transport (below)
coverage: all 8 aioloxone.testing modules 100.00 % (statement + branch);
          check_coverage.py FAIL on transport/session.py 94.03 % (the failing transport tests)
ruff check . / ruff format --check .                         -> pass / 146 files formatted
PYTHONPATH=src uv run --no-sync mypy                         -> 17 errors, all in tests/transport (16 conftest.py, 1 test_token_persistence.py)
```

### tests/transport against the fake (not edited): 318 passed, 34 failed

All 34 come from the old `SpecFake` bridge or from §4.1a as ruled:

- **`SpecFake`-only knobs and hooks that bind to the pre-R.3 kit's private
  methods:**
  - `scripted_codes` (most of `test_supervisor.py`, `test_token_persistence.py`,
    `test_structure_change.py`);
  - `_revoked_tokens`, `probe_version`, `https_status`, `file_*`,
    `weak_password`, `SlowProbe`, the `_answer_command` monkeypatch.
- **§4.1a / GAP-6 as ruled:** `LL_CODE_*` without `route=` no longer answer an
  `io`, `getvisusalt`, `securedDetails` or `enablebinstatusupdate` command:
  - `test_a_non_success_code_is_rejected`;
  - `test_a_refused_salt_fails_only_its_entry`;
  - `test_secured_details_without_an_object_is_refused`;
  - `test_a_refused_enablebinstatusupdate_ends_the_pass`;
  - the supervisor rows that arm `LL_CODE_901`/`503` "for the next key
    exchange".
- **By spec, unchanged from round 2:** the HTTP probe is recorded
  (`kit-bootstrap-routes`), `REFUSE_CONNECTIONS` is a TCP drop, and a known
  control without an echo answers `"0"`.
- **Not the kit's:** `test_policy.py::test_the_documentation_table_is_the_policy_table`
  reads `docs/transport.md`, absent in the lane.

The adapting package rewrites these onto `route=`, `path=`, `revoke_token`,
`structure_text`, `unsecure_pass` and handlers.

### Non-vacuity (round 3)

| defect reintroduced | failing test |
|---|---|
| `LL_CODE_*` without `route=` answer any command | `test_faults.py::test_kit_ll_code_target` |
| `revoke_token` ignored by the token check | `test_auth_flow.py::test_kit_revoke_token`, `::test_killtoken_revokes_the_token` |
| `structure_text` ignored | `test_status_updates.py::test_kit_structure_text[0/1]` |
| the harness re-exported eagerly | `test_plugin.py::test_the_fake_never_imports_the_client` |
| a handler's `None` not passed through | `test_endpoints_http.py::test_kit_handler_pass_through` |
| `ll_code_401` not re-armed on a new value | `test_auth_flow.py::test_kit_401_rearm` |
| `HTTP_STATUS` ignoring `path=` | `test_faults.py::test_kit_fault_route` |

### Spec gaps after round 3

- **Closed by the owner's 2026-11-11 rulings, and implemented as ruled:**
  GAP-2 (compact JSON before encryption), GAP-3, GAP-4, GAP-5, GAP-6 (now the
  token-command target), GAP-7, GAP-8, GAP-10, GAP-11, GAP-12, GAP-13 and
  GAP-14.
- **Answered by the ruling, functionality deferred:** GAP-1 (the slot-list
  probe is a handler's job; arrays now pass) and GAP-9 (no daytimer/weather
  data until `push_table`).
- **Open, for the transport row:**
  - the client does not yet implement GAP-12's predicate;
  - no public read-out of `PUBLIC_KEY_FAILURE_LIMIT`.
- **Open, for the owner's snapshot:** the `running` and `connections_opened`
  names.

No tool output claimed an incident; nothing outside the lane was read except
the instruction file.
