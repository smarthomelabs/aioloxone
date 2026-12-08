# WP P.10 — `aioloxone.testing.FakeClient`

Package: the library (worktree branch `wp/P.10-fake-client`, cut from
`wp/P.8-public-api` at `a3ddbd2`). Core plan row P.10 and §2.5; review finding
m28.

## Commits

| # | commit | what |
|---|---|---|
| 1 | `6681abf` | `testing: share the fake device's vocabulary, and add the in-memory FakeClient` — `src/aioloxone/testing/device.py` (new), `src/aioloxone/testing/client.py` (new), `server.py` rewired to both, the kit export, `tests/testing/test_fake_client.py`, `tests/testing/test_fake_client_equivalence.py`, `tests/testing/test_fake_client_import.py`, `tests/fixtures/testing_surface.json` |
| 2 | `bcb1325` | `docs: specify the in-memory fake client` — `docs/spec/testing.md` §12, `docs/contract.md` §Test doubles, `CHANGELOG.md` `### Added (0.2.0)` |
| 3 | `7b42962` | `testing: measure the fake client's own import graph` — the second half of the import guard (§12.2) |
| 4 | `92efbb1` | `provenance: propose the kit header's allow-list entry` — proposed patch 56 |

Three items of the brief are one feature (`FakeClient` cannot exist without its
fault vocabulary, and its import purity cannot be measured without the shared
module), so item 1 and item 3's code land together; item 4 is its own commit
and item 2 is a measurement of code that was already in the tree (below).

---

## Item 1 — an in-memory `MiniserverClient`

`aioloxone.testing.FakeClient` (`src/aioloxone/testing/client.py`, 472
statements) implements the public session surface in memory, with no socket and
no crypto: `connect`, `structure`, `probe`, the four `subscribe*` methods,
`command`, `secured_command`, `secured_details`, `fetch_file`, `sys_info`,
`start_updates`, an awaited `close`, `run`, `wait_ended`, `kill_token`,
`snapshot`, `state`, `stats`, `target` and the event stream — plus the §5
steering vocabulary `push`, `push_text`, `feed`, `echo`, `add_file`,
`set_last_modified`, `inject`, `clear_faults` and the read-only `sent` and
`states`.

* **Structure from the fixture the wire fake serves.**
  `structures.default_structure()` (or a mapping/bytes/text a test passes)
  through the same `parse_structure`, so the two fakes serve one house.
* **The same records.** `sent` is a tuple of the same `SentCommand` objects,
  with the same `jdev/sps/io/{uuid}/{action}` text, route and args.
* **The same vocabulary.** `push` picks the table by type (a `str` also
  delivers a `TextStateEvent`), `feed` never broadcasts, `echo` moves a state
  through `device.matching_echo` (§5.2's one implementation), and `inject`
  takes the same `Fault` enumeration with the same `inject`/`clear_faults` call
  style and the same `ValueError` for a missing required parameter.
* **Faults in the client's terms.** `inject` reads the transport §7.4 row of
  the signal the fault carries — `aioloxone.transport.policy` is imported on
  the call, never restated — so `CLOSE_4003` produces `AuthRequired` +
  `AUTH_REQUIRED` + the row's `LoxoneUserBlockedError`, `CLOSE_4008` the
  `SlotsExhausted` event and a back-off, the out-of-service header the
  `OutOfService` event, `LL_CODE_*` (with `route=`, the command it answers) its
  own code's row, `HTTP_STATUS` its §3.6 row through the transport's own
  `http_error`/`classify`, and `CHANGE_LAST_MODIFIED` the `StructureChanged`
  reload.
* **Static conformance.** `if TYPE_CHECKING: def _conforms_to_the_contract(
  client: FakeClient) -> MiniserverSession` (`client.py`, end of file) is the
  mypy check: a member the contract grows and this class does not implement
  fails `uv run mypy`. `test_the_fake_client_is_the_session_contract` adds the
  runtime half (`isinstance(client, MiniserverSession)`).

Tests (`tests/testing/test_fake_client.py`, 51 tests): connect/structure/
`snapshot` ordering, delivery of a value and of a text entry, `feed` not
delivering, a command's record and read-back, the no-echo trap, the
secured-control refusal and its visualisation code, the awaited and latching
`close`, the read-only views, and one test per fault family, including the §4.4
walk over every `Fault` member (`test_every_fault_member_is_handled`).

**The equivalence test** (`tests/testing/test_fake_client_equivalence.py`,
`test_the_two_fakes_are_one_behaviour`) runs one scenario — connect, structure,
a command with a read-back, a value push, a text push, close — against
`FakeClient` and against the loopback `FakeMiniserver` driven by the real
`MiniserverClient`, and asserts the two observable projections are **equal**:
the state and snapshot before updates, the structure projection, the
`CommandResult`, the writes in `sent`, the delivered values and their
`confirmed` flag, the `TextStateEvent` texts, the event sequence, the
connection transitions and the final state. Two differences are excluded and
named in the projection's docstrings, because they are properties of the wire,
not of the contract: the loopback records its own handshake in `sent` (the
probe, key exchange, login, version token and arming command), and it emits
`token_changed` where no token exists in memory.

Failing-before evidence: the module failed at collection with
`ImportError: cannot import name 'FakeClient' from 'aioloxone.testing'` before
`client.py` and the export existed.

Non-vacuity, each change reintroduced, watched fail, then restored:

* `Non-vacuous: reverting the _initial_tables() call in start_updates() fails
  tests/testing/test_fake_client_equivalence.py::test_the_two_fakes_are_one_behaviour`
  — `{'text_event': ['hello']} != {'text_event': ['test text', 'hello']}`: the
  loopback delivers the device's stored text state on arming, the fake did not.
* `Non-vacuous: reverting the record's secured=secured to secured=False fails
  tests/testing/test_fake_client.py::test_a_secured_control_is_written_only_through_secured_command`
  — `assert (False, True) == (True, True)`.
* `Non-vacuous: reverting the _index_controls() call in connect() fails
  tests/testing/test_fake_client.py::test_a_secured_control_is_written_only_through_secured_command`
  — `Failed: DID NOT RAISE LoxoneUnsupportedError`: the lookup by `uuidAction`
  is what finds the `isSecured` control and refuses the plain write.

---

## Item 2 — m28, the loopback fake's RSA key

**Already closed before this work package.** `_cached_rsa_key(seed)` (an
`lru_cache` of 32 seeds) has been in `src/aioloxone/testing/server.py` since the
P.0 m28 fix, and L.7b/L.7c later moved the mint off the event loop and behind
one instance lock (`testing: hold one key pair across start and key reads`,
`0b09343`). Two tests already pin it:
`tests/testing/test_determinism.py::test_the_rsa_key_pair_is_generated_once_per_seed`
and `::test_start_mints_the_key_once_per_seed_off_the_event_loop`. No code
change was needed and none was made.

Measurement, ten fakes at one seed (`seed=20261210`, this worktree):

```
before (a pair per instance): min 118.9 ms, median 121.4 ms, ten pairs 1211.8 ms
after  (a pair per seed):      min   0.0 ms, median   0.0 ms, ten fakes  119.3 ms
cache: CacheInfo(hits=9, misses=1, maxsize=32, currsize=1)
```

"before" is `_build_rsa_key` called directly (what a per-instance mint costs);
"after" is `_rsa_key`, the shipped path: one mint per seed, nine cache hits, and
the mint itself happens on `start()`'s worker thread rather than on the loop.

---

## Item 3 — import weight

`from aioloxone.testing import FakeClient` may not put `aiohttp`, `cryptography`
or `pytest` in the interpreter. The kit package itself still imports the wire
fake eagerly (`FakeMiniserver` is a published kit name, and that fake serves
sockets and crypto by definition), so the measurement has two halves
(`tests/testing/test_fake_client_import.py`, three tests, fresh `-E -s`
interpreter):

* `test_the_fake_clients_own_import_graph_is_weightless` copies `src` into
  `tmp_path`, replaces the copy's `aioloxone/testing/__init__.py` with a
  three-line module that imports only `FakeClient`, and imports it in the child.
  It must hold no `aiohttp`, no `cryptography`, no pytest module and no module
  outside `aioloxone` + the standard library. This is the module's own graph.
* `test_importing_the_fake_adds_nothing_to_the_kit_import` measures the real
  tree: the kit's eager imports are the baseline and importing the fake may add
  no module at all.
* `test_importing_the_fake_client_registers_no_pytest_plugin`: no pytest module
  is loaded by either import, so no plugin can be registered by it.

The shared vocabulary moved to `src/aioloxone/testing/device.py` for this: the
`Fault` enumeration, its `CLOSE_CODE_OF`/`LL_CODE_OF`/`SOCKET_FAULTS`/
`REQUIRED_PARAMETERS` tables, `SentCommand`, `EchoRule`, `matching_echo`,
`format_reply_value`, the synthetic identity and the `/jdev/sys/info` document.
`server.py` imports them and re-exports every name it defined before, so the
kit's public surface is unchanged apart from the one addition, and
`aioloxone.testing.server.Fault is aioloxone.testing.device.Fault`.
`tests/fixtures/testing_surface.json` records the addition (`FakeClient`, plus
the `client` and `device` submodules as allowed additions).

Non-vacuity: `Non-vacuous: adding from .server import SentCommand to client.py
fails tests/testing/test_fake_client_import.py::test_the_fake_clients_own_import_graph_is_weightless`
— the child then holds 102 modules starting at `aiohttp`.

---

## Item 4 — docs

* `docs/spec/testing.md` **§12** (new): why the fake exists (core plan §2.5),
  that it is the wire fake's device with one vocabulary, what it does in the
  client's terms (connect applies and stays `CONNECTING`; the arming call
  delivers the initial tables and then the first `CONNECTED`, before it
  returns; a write is only `verified` by its read-back), the fault mapping, the
  three stated differences from the wire, and the equivalence obligation. §1.3's
  shipped-surface list names the new section.
* `docs/contract.md` **§Test doubles**: a consumer may test against it; the
  fake satisfies the contract, not a subset of it.
* `CHANGELOG.md`, `## Unreleased` / `### Added (0.2.0)`: the addition in
  user-impact terms.

---

## Gates (all run in this session, on the final tree)

`uv --directory <worktree> run --frozen --no-sync ...` throughout.

```
$ pytest -q -p no:cacheprovider                      # run 1
4745 passed in 309.77s (0:05:09)
exit=0

$ pytest -q -p no:cacheprovider                      # run 2
4745 passed in 309.43s (0:05:09)
exit=0

$ python scripts/check_coverage.py
  98.31 %  src/aioloxone/transport/websocket.py  (statements 152, missing 3)
check_coverage: OK - all 67 modules are above 95.00 %.

   aioloxone/testing/client.py              98.67 %  statements 472  missing 2
   aioloxone/testing/device.py             100.00 %  statements 116  missing 0
   aioloxone/testing/server.py             100.00 %  statements 1103  missing 0

$ mypy
Success: no issues found in 201 source files

$ ruff check .
All checks passed!

$ ruff format --check .
202 files already formatted
```

`prek run --all-files` (last lines; `exit=0`):

```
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
exit=0
```

One earlier `prek run --all-files` in this session failed the same hook on
`tests/transport/test_session_lifecycle.py::test_r2_concurrent_runs_share_one_first_pass_grace`
(`assert 0 == 1` counting `aioloxone-session` tasks, i.e. the task had already
finished when the count ran). That test is not touched by this package: it
passes in both full-suite runs above and in a direct
`pytest -x -q -m "not slow"` run (4740 passed, 5 deselected), and it fails when
run alone — a pre-existing ordering/race dependency of that test, reported here
rather than hidden, and not something a library builder may paper over.

Provenance gate, as the brief words it:

```
$ PROVENANCE_ALLOWLIST=<P.1>/prov/allowlist-final.toml PROVENANCE_JSON_DIR=/tmp/p10prov-final \
  PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
-- scan similarity --
192 file(s) scanned, 3 over threshold (exact > 0.00 %, shape > 1.00 %).
flagged: src/aioloxone/__init__.py, src/aioloxone/testing/__init__.py, tests/transport/test_probe.py
-- scan citations --
citations: 18 hit(s) in 4 file(s) under src, tests
provenance gate: summary
  scan similarity: ran, flagged 3
  scan citations: ran, flagged 18
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
exit=0
```

Two of those three are the P.8 import-header spans of patch 55
(`src/aioloxone/__init__.py`, `tests/transport/test_probe.py`). The third is new
and is the same kind of span: the kit package's header, flagged in the **shape**
pass only, lines 49-89, share 0.227, 10 of 44 grams. It is not reshaped: patch
56 proposes the allow-list entry, and with 55 + 56 applied to a scratch copy of
the owner's file the same run reports

```
192 file(s) scanned, 0 over threshold (exact > 0.00 %, shape > 1.00 %).
```

Citations stay at 18 — the R.3 backlog the P.5/P.6/P.7/P.8 reports carry
(`tests/meta` and `tests/r3` naming the reference repository), unchanged by this
work package and, like them, out of an agent's hands.

---

## Proposed patch

| # | patch | sha256 | base | apply order |
|---|---|---|---|---|
| 56 | `docs/provenance/proposed-patches/56-p10-allowlist-testing-header.patch` | `064b30535aff3c72a706cff4465b63132c1804c0388dd189cb167f6e5ea398da` | `allowlist-final.toml` **after** patch 55 (356 lines) | apply 55, then 56, in the P.1 `prov/` directory |

It appends one `[[allow]]` entry (`reexport-header-src-aioloxone-testing`,
`pass = "shape"`) whose sequence is that file's own masked token stream over
lines 44-92. Checked with `git apply --check` in a scratch copy of the owner's
file with 55 applied; 56 alone does not apply on the pre-55 file, which the
patch header states.

---

## Decisions and limits

* **The kit's package import is not weightless, and does not become so here.**
  `aioloxone.testing` imports the wire fake eagerly, so `aiohttp` and
  `cryptography` are in the interpreter before `FakeClient` is. Making the kit
  lazy is a surface change (the `dirmods`/`__all__` pin in
  `tests/test_import_weight.py`) that belongs to P.9's entry-point work, not
  here; item 3 is measured as the fake client's own graph plus a zero-addition
  check in the real tree.
* **`LL_CODE_477` emits no `AuthRequired`.** §7.4's 477 row is the password-login
  retry, and the fake has no token ladder, so the row's observable is the
  reconnect. The fake invents no event the table does not name; the fatal auth
  endings are `CLOSE_4003`/`CLOSE_4006`/`LL_CODE_423`.
* **A secured write is recorded on the plain route** with `secured=True`: the
  fake has no salt to hash, and manufacturing an `ios/…/{hash}` text would put a
  credential-shaped string in a record for no gain. Stated in §12.4.
* **`probe`, `target` and the fault tables read the transport on the call.**
  That is the only way to keep the fake's import graph light while using the
  §7.4/§3.6 tables rather than restating them; each such import is a documented
  `# noqa: PLC0415` with the reason.

## Not done

* Nothing was pushed, tagged or opened; no PR text was written.
* No hardware was touched and no live check was needed: every rule this package
  depends on is documented (testing §1-§12, transport §7.4) or is the
  integration's own behaviour.
* `docs/provenance/interface/` was not edited. Its `aioloxone/testing/*.pyi`
  snapshot does not yet know `FakeClient`, `client.py`, `device.py` or the three
  names that moved out of `server.py`'s module body; the interface check reports
  additions as notes and one moved name as a removal for
  `aioloxone/testing/server.py`, so the snapshot should be regenerated when the
  owner next touches that path (the same "a lane never regenerates the
  snapshot" rule patch 54/55 live under). It is not part of this package's
  gates (`prek`, the provenance gate and CI do not run it).
* `README.md`, `AGENTS.md` and `pyproject.toml` are untouched (owner paths or
  outside the row).

---

# P.10b — fix round 1

Read: `P.0/reports/P.10-review-ds.md` (verdict **FIX FIRST**). Branch
`wp/P.10-fake-client`, cut from `wp/P.8-public-api` at `a3ddbd2`; this round
starts at `0a81641`. Two commits carry the work (the report itself is `6b10825` and `d6fe872`):

| # | commit | what |
|---|---|---|
| 1 | `06349df` | `testing: fire a routed fault on the command or request it names` — the blocker, plus the minors that live in `testing/` and its tests |
| 2 | `8ce4f0b` | `docs: state the fake's real seam, its routed faults and its probe fields` — §12.1/§12.3/§12.4, `docs/contract.md`, `CHANGELOG.md` |

Every finding in the review is either fixed or answered below; nothing in the
review is silently dropped.

## 1 — Blocker: a routed fault fired nothing (fixed)

`inject` returned as soon as `route=` was present, and `_answer_from_faults`
skipped every fault outside `LL_CODE_OF`, so `CLOSE_4003(route=…)` and
`DROP_TCP(route=…)` were armed and then ignored: the write answered
`Code 200 / "0"` where the loopback fake and the device end the socket. The same
hole swallowed `HTTP_STATUS(path=…)` from the other side — the path was never
read and the status fired at `inject`.

**What the wire does** (a throwaway probe script, loopback fake behind
the real `MiniserverClient`, three identical runs per fault; the routed command
is one `jdev/sps/io/{action}/on` write):

```
CLOSE_4003 route=  -> LoxoneUserBlockedError reason=user-blocked
                      state auth_required, events ['connection', 'auth_required']
                      flip AUTH_REQUIRED reason='user-blocked' close_code=4003
                      the write is recorded in sent
CLOSE_4008 route=  -> LoxoneConnectionError close=4008, flip RECONNECTING
                      close_code=4008, event slots_exhausted, write recorded
DROP_TCP  route=   -> LoxoneConnectionError close=1006, flip RECONNECTING
                      close_code=1006, write recorded
```

**Fix.** `_answer_from_faults` now walks `LL_CODE_OF | SOCKET_FAULTS` and, on a
matching `route=`, applies the row and raises it: the row's fatal error
(`LoxoneUserBlockedError` for 4003) when it is never retried, `LoxoneConnectionError`
carrying the row's reason when it is. `HTTP_STATUS`'s `path=` now selects the
request it answers — the probe (`jdev/cfg/apiKey`) and the structure download
(`data/LoxAPP3.json`) that `connect()` makes, and the `sys_info`/`fetch_file`
reads — so a status armed on a path the fake never requests stays armed, exactly
as it does on the wire, instead of firing at the wrong moment. Without `path=`
an `HTTP_STATUS` still acts on the pass at `inject`, the documented in-memory
reading of "the HTTP phase is the pass" (that is what
`test_an_http_status_uses_the_transport_map` has always pinned).

`_end_fatally` now posts the lifecycle flip **before** the `AuthRequired` event,
the order the wire's supervisor produces, so the parity projection can compare
the event sequence instead of excluding it.

New tests:

* `tests/testing/test_fake_client.py::test_a_routed_socket_fault_fires_on_the_command_it_names`
* `::test_a_routed_drop_is_the_retryable_row_for_that_command`
* `::test_a_routed_socket_fault_ignores_another_control`
* `::test_a_status_fault_waits_for_the_request_its_path_names`
* `::test_a_status_fault_naming_the_structure_fires_at_connect` (probe path, structure path, and no path)
* `::test_a_status_fault_naming_a_file_fires_on_that_fetch`
* `tests/testing/test_fake_client_equivalence.py::test_a_routed_close_is_one_behaviour_on_both_fakes` — the same routed 4003 on the same write, run against both fakes, compared field by field: error class, state, the `AUTH_REQUIRED` flip, the event sequence, the recorded write. Nothing is excluded from this projection.

Failing before the fix:

```
$ pytest tests/testing/test_fake_client.py -k "routed or status_fault" -q --no-cov
4 failed, 5 passed, 48 deselected in 0.22s
FAILED ::test_a_routed_socket_fault_fires_on_the_command_it_names - Failed: DID NOT RAISE LoxoneAuthError
FAILED ::test_a_routed_drop_is_the_retryable_row_for_that_command - Failed: DID NOT RAISE LoxoneConnectionError
FAILED ::test_a_status_fault_waits_for_the_request_its_path_names - LoxoneUserDisabledError (the status had fired at inject)
FAILED ::test_a_status_fault_naming_a_file_fires_on_that_fetch - Failed: DID NOT RAISE LoxoneConnectionError
```

(The two new tests that already passed before the fix pass for the wrong reason
and are named for the record: the "ignores another control" case passes because
*nothing* fired, and the connect case passes because a `path=`-less status was
fired at connect regardless of its path.)

Non-vacuity:

* `Non-vacuous: reverting "fault not in LL_CODE_OF and fault not in SOCKET_FAULTS" to "fault not in LL_CODE_OF" fails test_a_routed_socket_fault_fires_on_the_command_it_names, ::test_a_routed_drop_is_the_retryable_row_for_that_command and test_a_routed_close_is_one_behaviour_on_both_fakes` (`3 failed, 4 passed`; the parity failure reads "the routed fault left the command answered").
* `Non-vacuous: reverting inject()'s "route or path" early return to "route" only fails ::test_a_status_fault_waits_for_the_request_its_path_names and ::test_a_status_fault_naming_a_file_fires_on_that_fetch` (`2 failed, 1 passed`).
* `Non-vacuous: restoring the old post order in _end_fatally (AuthRequired before the flip) fails test_a_routed_close_is_one_behaviour_on_both_fakes` (`1 failed, 3 passed`).

## 2 — Major: "patch it in at the integration's import site" (fixed)

The claim was false in both halves: `FakeClient.__init__` takes no host, user,
password or token, so it cannot stand where `_build_session` calls
`MiniserverClient(...)`, and `isinstance(FakeClient(), MiniserverClient)` is
`False`. The review measured the call sites in the integration
(`entry.py:143`, `config_flow.py:401`, `replaced.py:191`, and the `MiniserverClient`
annotation on `LoxoneRuntime.session`); I did not re-measure them — they are in
another repository, outside this worktree — and the report cites the review for
them rather than pretending to have run it.

The three places that made the claim now say what works: patch the **call that
builds the session** (`_build_session`) and annotate the field that holds it
`MiniserverSession`, which is the contract this class implements.
`src/aioloxone/testing/client.py`'s first paragraph and a new second paragraph,
`docs/spec/testing.md` §12.1, `docs/contract.md` §Test doubles, and
`CHANGELOG.md`'s entry. The static half was sound and is unchanged (mypy proves
conformance to `MiniserverSession`, which is now also what the documents ask a
consumer to annotate).

## 3 — Major: `command_timeout`'s second clause (fixed)

`verify.timeout` is the read-back's budget (`_read_back`), and `_command_timeout`
is read only by the `STALL`/`NO_REPLIES` sleep. The docstring now says exactly
that and points at `VerifySpec.timeout`. I did **not** take the review's
alternative `min(verify.timeout, self._command_timeout)`: that would couple two
knobs no spec row couples, and would change what a test can drive.

## 4 — Minor: `https_status` and the probe's TLS/relay fields (fixed by a knob)

`https_status` was hard-wired `None`, which made the integration's certificate
issue (`https_status == HTTPS_STATUS_CERT_EXPIRED`) unreachable from a test.
`FakeClient` now takes `https_status`, `local` and `in_trust` (the probe record
`ApiKeyInfo` carries all three), `probe` reports them once a pass is open, and
`https_status` reads the knob the way the client reads its probe
(`probe.https_status if probe is not None else None`). `docs/spec/testing.md`
§12.3 and `docs/contract.md`'s surface list name it.

Test: `::test_the_probe_reports_the_tls_and_relay_fields_it_was_given`.
`Non-vacuous: returning None from FakeClient.https_status fails test_the_probe_reports_the_tls_and_relay_fields_it_was_given` (`assert None == 2`).

## 5 — Minor: `server.__all__` grew from 10 names to 17 (documented and pinned)

The four new public names (`FAKE_PASSWORD`, `FAKE_SERIAL`, `FAKE_USER`,
`FAKE_VISU_CODE`) stay, and are now stated: the CHANGELOG names them, and
`::test_the_wire_fake_reexports_the_shared_vocabulary` asserts each of the ten
shared names is in `aioloxone.testing.server.__all__` **and** is the same object
as in `aioloxone.testing.device`.

I chose the CHANGELOG clause over the review's other option (module-level but out
of `__all__`): a `from aioloxone.testing.server import *` consumer keeps the
names, and dropping the four from `__all__` would remove exactly the synthetic
identity constants the kit documents. `Non-vacuous: removing "FAKE_SERIAL" from server.__all__ fails test_the_wire_fake_reexports_the_shared_vocabulary`.

## 6 — Minor: the import guard measured whatever the venv pointed at (fixed)

The child now reports `sys.modules["aioloxone"].__file__`, and both halves assert
it: the real-tree child under `REPO_ROOT / "src"`, the bare-copy child under the
copy. The value it measured in this checkout is this repository's own
`src/aioloxone/__init__.py`.
`Non-vacuous: aiming the assertion at REPO_ROOT/docs instead of REPO_ROOT/src fails test_importing_the_fake_adds_nothing_to_the_kit_import`.

## 7 — Minor: the enumeration walk overstated what it proves (narrowed)

`test_every_fault_member_is_handled`'s docstring now says it pins *arming* only,
and points at the behaviour tests that own the rows. The blocker is the example
it was missing, and `::test_a_routed_socket_fault_fires_on_the_command_it_names`
is the behaviour test that closes it.

## 8 — Minor: CHANGELOG "runs against the other" (fixed)

Now "the same scenario produces the same observable results on both", and the
sentence names which scenarios are asserted (connect, a command, a push, a
close, and the routed close).

## 9 — NIT: the owner-local path in patch 56's header (kept, on purpose)

I judge this not wrong, so no code changed. `56-…patch:5` carries
`cd ~/github/wt/P.1/prov && git apply …`, exactly as `55-…patch:5` does (the two
files are the only ones in `docs/provenance/proposed-patches/` that name that
directory, and they are the pair the owner applies in one order). The line is an
instruction to the owner in a file that is never imported, shipped or parsed, it
contains no secret and no device value (`AGENTS.md` rule 2 is about the real
serial/MAC/IP/hostname/project name, not about the owner's own tree), and
rewording 56 alone would desynchronise the pair. If the owner wants the idiom
gone, it should be one change over both files — not a P.10b edit.

## Proposed patch 56 — no re-cut needed

The span patch 56 describes is untouched: `git diff --stat 0a81641 HEAD --
src/aioloxone/testing/__init__.py src/aioloxone/__init__.py
tests/transport/test_probe.py` is empty, and the entry's own sequences still
match the file. Re-derived for this round from the repository's own tokeniser
(`similarity.tokenise` over `src/aioloxone/testing/__init__.py` lines 44-92):

```
patch tokens == patch shape (one stream, as cut): True
tokens match the file's masked stream:            True
shape  match the file's masked stream:            True
```

So `56-p10-allowlist-testing-header.patch` stands as committed at `92efbb1`
(sha256 `064b3053…`), and the owner allow-list was not edited.

## The "pre-existing flaky transport test" — proved, not dropped

The claim stands, and it is reproducible here:

| Command (this branch, this session) | Result |
|---|---|
| `pytest tests/transport/test_session_lifecycle.py::test_r2_concurrent_runs_share_one_first_pass_grace -q -p no:cacheprovider` ×6 | **6 failed**, `2.34-2.63 s` each |
| the same with `--no-cov` ×6 | **6 passed**, `0.20-0.23 s` each |
| `pytest tests/transport/test_session_lifecycle.py -q --no-cov` | `62 passed in 2.58 s` |

The failure is a race between the test's own `await client.close()` and its two
`run()` tasks, and the message varies with the timing:
`LoxoneConnectionError: no open pass`, `…: the pass ended`
(`session.py:843`), and `LoxoneInvalidCredentialsError … code=401
reason=credentials-rejected` — the same family as the `assert 0 == 1` the
original report saw in a `prek` run. It is **pre-existing on
`wp/P.8-public-api`**: `git diff --stat a3ddbd2 HEAD -- tests/transport
src/aioloxone/transport` is empty, so the test file and every transport module
are byte-identical to the base commit, and P.10/P.10b touch no transport file.
Under the coverage addopts it fails every time; with coverage off it passes every
time. It is not P.10's to fix, and this report does not paper over it.

## Gates (this session, final tree)

`uv run --frozen …` throughout, from the worktree.

```
$ pytest -q -p no:cacheprovider            # run 1
4754 passed in 331.36s (0:05:31)
exit=0

$ pytest -q -p no:cacheprovider            # run 2
4754 passed in 304.19s (0:05:04)
exit=0

$ pytest -q -p no:cacheprovider            # run 3, on the committed tree (6b10825)
4754 passed in 309.88s (0:05:09)
exit=0

$ python scripts/check_coverage.py
  98.13 %  src/aioloxone/testing/client.py  (statements 502, missing 4)
 100.00 %  src/aioloxone/testing/device.py  (statements 116, missing 0)
 100.00 %  src/aioloxone/testing/server.py  (statements 1103, missing 0)
check_coverage: OK - all 67 modules are above 95.00 %.
exit=0

$ mypy
Success: no issues found in 201 source files

$ ruff check .
All checks passed!

$ ruff format --check .
202 files already formatted
```

`prek run --all-files`, 18 hooks, `prek exit=0`:

```
check yaml/json/toml, broken symlinks, added large files, private key,
fix end of files, trim trailing whitespace................Passed
ruff check................................................Passed
ruff format...............................................Passed
Detect hardcoded secrets..................................Passed
mypy --strict.............................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG)....Passed
guard parity (scripts/guard/* against PARITY.sha256)......Passed
agent files in sync with AGENTS.md........................Passed
agent files meta test.....................................Passed
provenance gate (report-only until WP-R R.3)...............Passed
pytest (fast subset, no network)..........................Passed
```

`4754` is the previous `4745` plus this round's nine tests (six fault tests, the
probe-field test, the re-export pin and the routed-close parity test).

## Decisions and limits

* **The routed fault raises the row's error, not a generic one.** A fatal row
  raises `row.error` (`LoxoneUserBlockedError` for 4003, `LoxoneUserDisabledError`
  for 4006/423); a retryable row raises `LoxoneConnectionError` with the row's
  reason, because in memory there is no socket to lose — only the pass. Both
  match the class the wire produced in the probe.
* **`HTTP_STATUS` without `path=` still acts on the pass at `inject`.** That is
  the in-memory reading of "the HTTP phase of the pass", it is what the shipped
  test pins, and §12.4 states it; adding `path=` is what makes it a selector.
* **`command_timeout` was documented, not coupled** (finding 3) — see above.
* **The fatal-event order changed** to match the wire (flip, then
  `AuthRequired`). A consumer that asserted on the other order in memory now
  sees the order the library produces on hardware.
* **Not re-measured here:** the integration's own mypy and the `LoxoneRuntime`
  annotation (finding 2) — another repository, quoted from the review.

## Not done

* Nothing was pushed, tagged, opened or commented on; no PR text was written.
* No hardware, no network, no `loxone`/HA MCP tool: every behaviour above is
  `aioloxone.testing.FakeClient` against `aioloxone.testing.FakeMiniserver` on
  loopback.
* `docs/provenance/interface/` was not regenerated (same rule as P.10: a lane
  never regenerates the snapshot) and the owner allow-list was not edited.
* The pre-existing race in `tests/transport/test_session_lifecycle.py` was
  proved and reported, not fixed: it belongs to the transport lane, and a fix
  here would be an unrelated change in a test P.10 must not touch.
