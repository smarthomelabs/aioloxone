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
