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

# P.10c — fix round 2 (the last one)

Review rechecked: `P.0/reports/P.10b-review-ds.md` (verdict FIX FIRST). Round
start `8e06796`; four commits: `03b4425` (bootstrap and reads), `7c0854c` (probe
retention), `553d011` (stray selector), `5682c92` (`CONNECTED` only when armed).
Every measurement ran in this worktree against
`aioloxone.testing.FakeMiniserver` on loopback or `aioloxone.testing.FakeClient`;
no hardware, no network, and no reference checkout or `legacy/` tree was
opened.

## P1 — the priority item: the structure download is a websocket request (N1, N2)

`src/aioloxone/transport/session.py:162-164` and
`src/aioloxone/testing/server.py:1771-1774` say it, and the loopback fake behind
the real client confirms it: `data/LoxAPP3.json` is a request on the
authenticated socket, the wire fake refuses that path over HTTP with `401`, and
a status naming it is never met.

Measured in this session with probe scripts that drove the loopback fake
through the real client (scratch files, never added to the tree):

| fault armed before `connect()` | wire `connect()` | reconnects | state | structure |
|---|---|---|---|---|
| `HTTP_STATUS code=503 path=data/LoxAPP3.json` | returned | 0 | connecting | served (5 controls) |
| `HTTP_STATUS code=423 path=data/LoxAPP3.json` | returned | 0 | connecting | served |
| `HTTP_STATUS code=503 path=jdev/cfg/apiKey` | raised `LoxoneOutOfServiceError` | 0 | connecting | — |
| `HTTP_STATUS code=503` (no `path=`) | raised `LoxoneOutOfServiceError` | 0 | connecting | — |
| `CLOSE_4003 route=data/LoxAPP3.json` | raised `LoxoneUserBlockedError` (`user-blocked`) | 0 | connecting | — |
| `DROP_TCP route=data/LoxAPP3.json` | raised `LoxoneConnectionError` | 0 | connecting | — |
| `LL_CODE_503 route=data/LoxAPP3.json` | raised `LoxoneConnectionError` | 0 | connecting | — |
| `LL_CODE_423 route=data/LoxAPP3.json` | raised `LoxoneConnectionError` | 0 | connecting | — |

Before this round the fake fired an `HTTP_STATUS` naming the structure at
`connect()` (`reconnects=1`, structure still applied) and ignored a `route=`
naming it entirely — the split the review described.

**What changed** (`03b4425`, `src/aioloxone/testing/client.py`):

- `_STRUCTURE_PATH` became `_STRUCTURE_REQUEST`, the websocket request, matched
  by `route=` and never by `path=`; `_PROBE_PATH` and `_SYS_INFO_PATH` stay the
  two HTTP requests the fake models.
- `_names_a_bootstrap_request` became `_names_the_probe`: an `HTTP_STATUS` fires
  at `connect()` only when it names the probe or carries no `path=`, so one
  naming the structure stays armed (§4.1a's "a path naming a request the fake
  never makes stays armed").
- `_fire_armed_pass_faults` became `_fail_the_attempt` + `_meets_the_attempt` +
  `_attempt_error` + `_abandon_the_attempt`: the attempt fails — `connect()`
  raises, `stats.reconnects` stays `0`, no structure is applied, the lifecycle
  never passes `CONNECTING`. That covers the probe status, an un-routed socket
  fault, and a `route=` naming the structure download; an `LL_CODE_*` where the
  structure should be raises the client's own refusal (transport §3.4: an answer
  that is not the document the version token announced), which is the class the
  wire produced for all four codes.

**Tests** (`tests/testing/test_fake_client.py`):
`test_a_status_fault_naming_the_structure_is_not_a_request_connect_makes`,
`test_a_fault_naming_the_structure_fires_on_the_websocket_request` (three arms,
the measured classes, `reconnects == 0`, no structure),
`test_a_status_fault_met_at_connect_raises_instead_of_reconnecting` (N2), and
`test_a_retryable_fault_armed_before_the_pass_fails_the_attempt`, which replaces
`…_reconnects_at_once` — the test the review asked to re-point.

**Parity**: `test_a_fault_naming_the_structure_is_one_behaviour_on_both_fakes`
(`tests/testing/test_fake_client_equivalence.py`) runs the three arms against
both fakes and compares error class, `reconnects`, state and whether a structure
was applied.

**Docs**: `docs/spec/testing.md` §12.4 (the structure request, the failing
attempt, the read; the difference list restated, no longer a count of three),
§12.3, the `inject` docstring, the module docstring, `CHANGELOG.md`.

**Chosen over the alternative**: for N2 the review offered "extend the documented
difference" or "raise the row's error from `connect()` too". The fake raises,
because the difference measured there was caller-visible (`connect()` returning
where the wire raises), and documenting it would leave the false-parity family
the review was hunting.

## P2 — N2's second half, argued

The review measured `state=connecting` after a failed `connect()` and asked which
of the two the test asserts: it asserts the wire — the raise, `reconnects == 0`,
`state is CONNECTING`. One divergence is left and **stated in §12.4**: a fatal
row met at `connect()` still posts its `AUTH_REQUIRED` flip and its
`AuthRequired` event, where a single wire `connect()` only closes the socket and
its supervisor reaches `AUTH_REQUIRED` on the next iteration (measured,
`CLOSE_4006` → `state=connecting`, one `CLOSED` flip). Changing that would flip
`test_a_fatal_fault_armed_before_the_pass_fails_connect`, which P.10 and P.10b
accepted, and the fake has no supervisor to reproduce it faithfully.

## P3 — N3: the probe record outlives the pass (`7c0854c`)

The wire reports `https_status == 2` and a probe record before and after
`close()`; the fake reported `(None, None)` after it. `probe` and `https_status`
now gate on `_has_a_probe_record()` (`_connected or _ever_connected`) instead of
`_connected`, so the readout is `None` only before the first pass — the shape
`snapshot()` already had. Test: `test_the_probe_record_outlives_the_pass`. Docs:
§12.3, `CHANGELOG.md`.

## P4 — N4: the uncovered statements, and the vacuous half

- The connect-phase skip (`client.py:781-782` in the reviewed tree) is now
  `_names_the_probe`'s "names another request" branch, covered by
  `test_a_status_fault_naming_the_structure_is_not_a_request_connect_makes`. The
  review suggested arming a file path before `connect()`; the branch is the same
  one, and naming the structure is the case that matters — a file path is never a
  bootstrap request either way.
- The other-path return in `_fire_http_status` (`:803`) is covered by
  `test_a_status_fault_naming_a_file_fires_on_that_fetch`, rewritten to read the
  **non-matching** path first (`camimage/two/1`, served, fault still armed), then
  the matching one (raises), then the matching one again (served, the one firing
  spent). Removing the `path=` check fails it at the first read — exactly the
  vacuity the review named.

Reading that method for this item exposed a class mismatch the review had not
listed, so it is fixed and pinned here: a status answering `fetch_file` /
`sys_info` raised a generic `LoxoneConnectionError`, after counting a reconnect
and, on a fatal row, ending the pass. Measured, the wire raises the §3.6 error of
the status (`LoxoneOutOfServiceError code=503`, `LoxoneUserDisabledError
code=423`, `LoxoneUnsupportedError route-unknown`) and leaves the pass connected
with `reconnects == 0`. `_fire_http_status` now raises through the transport's own
`http_error` (one implementation, shared with `_http_row`) and touches no
lifecycle; `test_a_status_fault_waits_for_the_request_its_path_names` changed its
state assertion from `AUTH_REQUIRED` to `CONNECTED` for that reason.

## P5 — N5: the fatal-event order, in the spec and the CHANGELOG

§12.4 states it as the wire's ("the ending's lifecycle flip is posted **before**
the `AuthRequired` event — the order the wire's supervisor produces"), and the
`CHANGELOG.md` entry says the same; before, only the docstring and the test did.

## P6 — N6: `inject` refuses a selector the fault does not carry (`553d011`)

`route=` belongs to `SOCKET_FAULTS | LL_CODE_OF`, `path=` to `HTTP_STATUS`;
anything else is refused with `ValueError`, the type the missing-parameter refusal
already raises, before the fault is armed. Test:
`test_inject_refuses_a_selector_the_fault_does_not_carry`, which also asserts the
three legal combinations still arm. §12.4 and `CHANGELOG.md` say so.

## P7 — N7: the parity test's projection claim

`test_a_routed_close_is_one_behaviour_on_both_fakes` now says the projection
"inherits only the two §12.2 exclusions" (the write filter and `token_changed`)
instead of "excludes nothing here".

## P8 — found while covering P4: `CONNECTED` before the stream armed (`5682c92`)

A retryable fault on a pass that opened but was never armed ended in `CONNECTED`:
`_reconnect` posted `RECONNECTING` (which transport §1.4 keeps quiet before the
first `CONNECTED`) and then `CONNECTED`, so the fake reported a pass the stream
had not armed and `snapshot()` answered early. `_reconnect` now announces
`CONNECTED` only once the first pass armed. Two tests came with it:
`test_a_retryable_fault_on_a_pass_that_never_armed_is_no_transition` and
`test_a_fatal_status_met_at_connect_ends_the_session` (423 on the probe →
user-disabled, `reconnects == 0`, `AUTH_REQUIRED`); together they cover the two
statements the bootstrap change left without a caller.

## Non-vacuity, measured in this worktree

Each perturbation was applied to `src/aioloxone/testing/client.py`, the named
tests were run, and the file restored from a copy (the tree matched afterwards).

| # | perturbation | non-vacuity |
|---|---|---|
| P1 | the structure is a bootstrap HTTP path again | reverting `_names_the_probe` fails `test_a_status_fault_naming_the_structure_is_not_a_request_connect_makes` and `test_a_fault_naming_the_structure_is_one_behaviour_on_both_fakes` |
| P2 | `route=` never reaches the structure request | reverting `_meets_the_attempt`'s route arm fails `test_a_fault_naming_the_structure_fires_on_the_websocket_request` and that parity test |
| P3 | a retryable row at `connect()` returns instead of raising | reverting `_fail_the_attempt`'s raise fails `test_a_retryable_fault_armed_before_the_pass_fails_the_attempt` and `test_a_status_fault_met_at_connect_raises_instead_of_reconnecting` |
| P4 | the read-phase status raises a generic connection error | reverting `_fire_http_status`'s `_http_error` fails `test_a_status_fault_naming_a_file_fires_on_that_fetch` and `test_a_status_fault_waits_for_the_request_its_path_names` |
| P5 | `https_status` gated on the open pass again | reverting `_has_a_probe_record` fails `test_the_probe_record_outlives_the_pass` |
| P6 | a stray selector accepted again | removing the `_refuse_a_stray_selector` call fails `test_inject_refuses_a_selector_the_fault_does_not_carry` |
| P7 | the `path=` selector not checked on a read | removing the check fails `test_a_status_fault_naming_a_file_fires_on_that_fetch` (the "only that one" half) |
| P8 | `CONNECTED` announced by a reconnect of an unarmed pass | reverting the `_ever_connected` arm fails `test_a_retryable_fault_on_a_pass_that_never_armed_is_no_transition` |
| P9 | a fatal status at `connect()` announces no ending | removing `_end_fatally` from that arm fails `test_a_fatal_status_met_at_connect_ends_the_session` |

## Proposed patch 56 — no re-cut

The span patch 56 records (`src/aioloxone/testing/__init__.py` lines 44-92,
import statements only) is untouched this round: `git diff 8e06796 HEAD
--name-only` names no file under `src/aioloxone/testing/__init__.py`,
`src/aioloxone/__init__.py` or `tests/transport/test_probe.py`. The owner
allow-list was not edited.

## Gates (this session, final tree)

```console
$ uv run --frozen pytest -q -p no:cacheprovider
4761 passed in 312.75s (0:05:12)

$ uv run --frozen pytest -q -p no:cacheprovider
4761 passed in 316.54s (0:05:16)

$ uv run --frozen python scripts/check_coverage.py
  98.83 %  src/aioloxone/testing/client.py  (statements 536, missing 2)
check_coverage: OK - all 67 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 201 source files

$ uv run --frozen ruff check
All checks passed!

$ uv run --frozen ruff format --check
202 files already formatted

$ uv run --frozen prek run --all-files
check yaml...............................................................Passed
check json...............................................................Passed
check toml...............................................................Passed
check for broken symlinks................................................Passed
check for added large files..............................................Passed
detect private key.......................................................Passed
fix end of files.........................................................Passed
trim trailing whitespace.................................................Passed
ruff check...............................................................Passed
ruff format..............................................................Passed
Detect hardcoded secrets.................................................Passed
mypy --strict............................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG)...Passed
guard parity (scripts/guard/* against PARITY.sha256).....................Passed
agent files in sync with AGENTS.md.......................................Passed
agent files meta test....................................................Passed
provenance gate (report-only until WP-R R.3).............................Passed
pytest (fast subset, no network).........................................Passed
```

`4761` is the previous `4754` plus this round: seven tests in
`tests/testing/test_fake_client.py` and one in the parity file, minus none — the
re-pointed test kept its slot.

Both suites were run again on the committed tree: `4761 passed in 311.81s
(0:05:11)` and `4761 passed in 314.86s (0:05:14)`.

## Decisions and limits

- **The fatal-at-connect announcement stays** (P2): stated in §12.4 rather than
  changed, because the fake has no supervisor and P.10's test pins it.
- **An `HTTP_STATUS` without `path=` still acts on the pass at `inject`** (the
  P.10b owner decision), now stated beside the selector behaviour in §12.4. With
  `path=` it answers a real request instead.
- **`reconnects` counts a pass that opened**: a fault met before the first pass
  counts nothing, which is what the wire measures.
- **Coverage of `testing/client.py`**: 99 %, two statements left —
  `_drop_waiter`'s `waiter.cancel()` (pre-existing, unchanged) and `_reconnect`'s
  `if not self._connected` guard (defensive; both callers already hold an open
  pass).

## Not done

- No push, tag, PR, issue or comment; no change in the integration repository, so
  the `LoxoneRuntime.session` annotation quoted in finding 2 is still that
  repository's.
- No hardware, no network, no MCP tool: every behaviour above is the fake against
  the fake on loopback.
- `docs/provenance/interface/` not regenerated (lane rule), owner allow-list not
  edited, patch 56 not re-cut.

# P.10d — the owner-approved extra fix round

Review rechecked: `P.0/reports/P.10-final-review.md` (verdict FIX FIRST). Round
start `88d1be3`; four commits: `40acf47` (the close paths), `52a412b` (the probe
record), `a745635` (the two parity arms), `0fd3a94` (spec §12.3/§12.4). Every
measurement ran in this worktree against `aioloxone.testing.FakeMiniserver` on
loopback behind the real `MiniserverClient`, or against
`aioloxone.testing.FakeClient`; no hardware, no network, and no reference
checkout, `legacy/` tree or third-party client was opened. The probe scripts
live under `/tmp/p10d/` and are not in the tree.

## B1 — `close()` deadlocked unless the stream had been armed (`40acf47`)

Measured before the fix (`/tmp/p10d/probe_wire.py`: a 2 s `asyncio.timeout`
around `close()`), at round start `88d1be3`:

| path | `MiniserverClient` + loopback fake | `FakeClient` |
|---|---|---|
| never connected | `OK closed`, state `closed` | **hangs** |
| `connect()` | `OK closed` | **hangs** |
| `connect()` + `start_updates()` | `OK closed` | `OK closed` |
| failed attempt (`DROP_TCP` `route=data/LoxAPP3.json`) | `OK closed` | **hangs** |
| failed attempt (`HTTP_STATUS 503 path=jdev/cfg/apiKey`) | `OK closed` | **hangs** |
| fatal attempt (`CLOSE_4006`, and `423` on the probe) | `OK closed` | **hangs** |

The mechanism is the one the review named: `close()` posts `CLOSED`, `_post`
clears `_idle`, and `_drained()` waited on `_idle`, which only the dispatcher
sets — and only `start_updates()` starts it. Both sides ran the same interpreter
(3.14.8) against the same synthetic device, so the session is the only
difference: the fake hangs on a call the client returns from.

**Tests first**, and the run that failed before the fix:

```console
$ uv run --frozen --no-sync pytest tests/testing/test_fake_client.py -q -p no:cacheprovider -k close
FAILED tests/testing/test_fake_client.py::test_close_returns_on_a_session_that_never_connected - TimeoutError
FAILED tests/testing/test_fake_client.py::test_close_returns_after_connect_without_arming_the_stream - TimeoutError
FAILED tests/testing/test_fake_client.py::test_close_returns_after_a_failed_attempt - TimeoutError
3 failed, 3 passed, 62 deselected in 6.08s

$ uv run --frozen --no-sync pytest tests/testing/test_fake_client_equivalence.py -q -p no:cacheprovider --no-cov
FAILED tests/testing/test_fake_client_equivalence.py::test_close_is_one_behaviour_on_both_fakes - TimeoutError
1 failed, 5 passed in 5.43s
```

A `TimeoutError`, not a hang: every new test wraps the close in
`asyncio.timeout` (`CLOSE_TIMEOUT` in the kit test, `DELIVERY_TIMEOUT` in the
parity file), so a regression fails the test that caused it.

**What changed.** `_drained()` now delivers the queue in its own task when no
dispatcher runs — `_deliver_queued()`, the loop `_dispatch` used inline and now
shares — which is the client's own teardown rule: with no dispatcher alive it
becomes the dispatcher for the final events (transport §7.6). `close()`
therefore returns, and `CLOSED` reaches a subscriber, on all four paths.

**What a subscriber sees, measured rather than assumed.** The review asked for
the event sequence, not only termination (`/tmp/p10d/probe_events.py`; the
callback is registered on `subscribe_connection` and `subscribe_events` before
`connect()`):

| path | wire before `close()` | wire at `close()` | wire state before → after |
|---|---|---|---|
| never connected | — | `CLOSED` | `connecting` → `closed` |
| `connect()`, no arming | nothing | `CLOSED` | `connecting` → `closed` |
| armed pass | `CONNECTED` | `CLOSED` | `connected` → `closed` |
| retryable attempt failure | nothing | `CLOSED` | `connecting` → `closed` |
| fatal attempt (`4006`, `423`) | nothing | `CLOSED` | `connecting` → `closed` |

The fake had queued its attempt-time `AUTH_REQUIRED` flip and its `AuthRequired`
event, and nothing would ever have delivered them. With the drain in place they
would have arrived at `close()`, and the fatal path would have delivered three
events where the wire delivers one. `_end_fatally` therefore takes `announce`,
and the two attempt-time callers pass `False`: the state still moves — that is
m3's difference — and nothing is announced, which is what the wire does and what
§12.4 now states.

Tests: `test_close_returns_on_a_session_that_never_connected`,
`test_close_returns_after_connect_without_arming_the_stream`,
`test_close_returns_after_a_failed_attempt` (three arms: a retryable row, `423`
on the probe, `CLOSE_4006`), the guarded `test_close_is_awaited_and_latches`, and
the parity arm `test_close_is_one_behaviour_on_both_fakes` — four paths, the
whole projection compared, the close itself under `asyncio.timeout`.

## m1 — the probe record, in the two places the wire keeps it (`52a412b`)

Measured with `https_status=2` (`/tmp/p10d/probe_probe_record.py`):

| case | wire `probe` / `https_status` | fake at `88d1be3` |
|---|---|---|
| `DROP_TCP route=data/LoxAPP3.json` (probe answered, structure failed) | `True` / `2` | `False` / `None` |
| `LL_CODE_423 route=data/LoxAPP3.json` | `True` / `2` | `False` / `None` |
| `CLOSE_4006` at `connect()` | `True` / `2` | `False` / `None` |
| `connect()` then `close()`, no `start_updates()` | `True` / `2` | `False` / `None` |
| `HTTP_STATUS 503 path=jdev/cfg/apiKey` (the probe itself) | `False` / `None` | `False` / `None` |
| `HTTP_STATUS 423 path=jdev/cfg/apiKey` | `False` / `None` | `False` / `None` |

The record belongs to the probe request, not to an announced `CONNECTED`.
`_has_a_probe_record()` is now `self._probed`: set as `connect()` opens the
attempt — the probe is the request it opens with (transport §3.1) — and cleared
in `_fail_the_attempt` when the fault the attempt met is an `HTTP_STATUS`, the
one fault that can answer the probe.

Tests: `test_the_probe_record_outlives_an_attempt_that_probed` (three arms),
`test_the_probe_record_outlives_a_pass_that_never_armed`,
`test_the_probe_record_is_absent_when_the_probe_itself_failed` (`503` and `423`,
the case that must **not** change), and the record is part of the close-path
parity projection (`probe_before`, `probe_after`, `https_status`, with
`https_status=2` on both sides).

## m2 — §12.4's "the `CLOSED` flip the wire posts" (`0fd3a94`)

The sentence was wrong, and the measurement is in B1's second table: a retryable
attempt failure delivers **nothing** on the wire — no `CLOSED`, no transition of
any kind — and its state stays `connecting`; the `CLOSED` flip comes from the
`close()` the test calls, on both fakes. §12.4 now says that, says that an
attempt's ending is not announced at all (no stream was armed to carry it), and
names the one divergence left, the state. §12.3 gained the four close paths and
the probe-record rule; `CHANGELOG.md` says both in user terms.

## m3 — the fatal-at-connect state difference, pinned (`a745635`)

`test_the_fatal_attempt_state_is_the_one_documented_difference` arms the three
ways the review measured — `CLOSE_4006`, `CLOSE_4003 route=data/LoxAPP3.json`,
`HTTP_STATUS 423 path=jdev/cfg/apiKey` — runs them against both fakes, and
asserts that the projection differs in exactly one field: `state_before` is
`auth_required` on the fake and `connecting` on the wire. The error class
(`LoxoneUserDisabledError`, `LoxoneUserBlockedError`,
`LoxoneUserDisabledError`), the transitions a subscriber received (`["closed"]`),
the probe record (`True`, `True`, `False`) and `reconnects` (`0`) are asserted
equal, beside the equality, so either side drifting fails the test.

## Non-vacuity, measured in this worktree

Each perturbation was applied to `src/aioloxone/testing/client.py`, the named
tests were run, and the file was restored with `git checkout --`; the tree was
clean after each (the script is `/tmp/p10d/nonvacuity.sh`).

| # | perturbation | non-vacuity |
|---|---|---|
| B1 | `_drained` waits on `_idle` again when no dispatcher runs | `3 failed` by `TimeoutError`: `test_close_returns_on_a_session_that_never_connected`, `…_after_connect_without_arming_the_stream`, `…_after_a_failed_attempt` |
| B1 | an attempt's fatal ending announces its flip again | `test_close_returns_after_a_failed_attempt` fails: the stream carries `[AUTH_REQUIRED, CLOSED]` where it must carry `[CLOSED]` |
| m1 | `_has_a_probe_record` is `_connected or _ever_connected` again | `2 failed`: `test_the_probe_record_outlives_an_attempt_that_probed` and `…_outlives_a_pass_that_never_armed` |
| m1 | `_probed` set `True` whatever the fault was | `test_the_probe_record_is_absent_when_the_probe_itself_failed` fails on the `503` arm |
| m3 | the fake's fatal attempt ends in `CONNECTING`, as the wire does | `test_the_fatal_attempt_state_is_the_one_documented_difference` fails on `state_before` |

## Gates (this session, on `0fd3a94`)

```console
$ uv run --frozen pytest -q -p no:cacheprovider
4769 passed in 313.41s (0:05:13)

$ uv run --frozen pytest -q -p no:cacheprovider
4769 passed in 331.04s (0:05:31)

$ uv run --frozen python scripts/check_coverage.py
  98.86 %  src/aioloxone/testing/client.py  (statements 547, missing 2)
check_coverage: OK - all 67 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 201 source files

$ uv run --frozen ruff check
All checks passed!

$ uv run --frozen ruff format --check
202 files already formatted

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
```

`4769` is P.10c's `4761` plus eight: three close-path tests, three probe-record
tests, the close parity arm and the fatal-attempt arm. The two statements still
uncovered in `testing/client.py` are the same two P.10c left: `_drop_waiter`'s
`waiter.cancel()` and `_reconnect`'s defensive `if not self._connected` return.

## Decisions and limits

- **The attempt-time announcement is gone** (B1), which reverses P.10c §P2's
  "stated, not changed". The review asked for the event sequence, the
  measurement says the wire delivers nothing there, and a drain that delivered
  the queued flip would have made the fatal path the one place the two fakes
  differ in events as well as in state. The state difference that decision
  protected is unchanged, and m3 pins it.
- **`_drained()` delivers instead of returning empty.** The review's first
  suggestion was to return at once; that would leave `CLOSED` undelivered on
  these paths, against `close()`'s own docstring and against the measured wire.
  The alternative the review offered — "deliver or drop the queue" — is the one
  taken, and it delivers.
- **The probe record is one flag, not a second source**: `_probed` replaces
  `_connected or _ever_connected`, and `probe`/`https_status` still read it
  through `_has_a_probe_record()`.
- **The fatal-at-connect state difference stays**, as §12.4 and m3 say: the fake
  has no supervisor, and a single `connect()` on the wire never reaches the
  classification that would move it.
- **Patch 56 was not re-cut**: no file under its span changed this round.
  `src/aioloxone/testing/__init__.py` and `src/aioloxone/__init__.py` are
  untouched, and the owner allow-list was not edited.
- **Coverage of `testing/client.py`** is 98.86 % (547 statements, 2 missing),
  the same two statements P.10c left uncovered: `_drop_waiter`'s
  `waiter.cancel()` and `_reconnect`'s defensive `if not self._connected`
  return.

## Not done

- No push, tag, PR, issue or comment; nothing upstream, and nothing in the
  integration repository.
- No hardware, no network, no MCP tool: every number above is the fake against
  the fake on loopback.
- Nothing was run under Python 3.13 here; the interpreter was 3.14.8, and CI's
  other leg is the one that covers 3.13.
