# WP-P.8 — the public API for core (breaking, 0.2.0)

* Branch `wp/P.8-public-api`, made from `main` at the P.6/P.7 merge
  (`a19905b`). Nothing was rebased, amended, reset or pushed; every commit is
  additive on top of the last.
* Goal (brief): the core plan's row **P.8**
  (`~/github/wt/P.0/reports/core-plan.md` line 256), review finding **M16**
  (`~/github/wt/P.0/reports/aioloxone-review.md` line 124) and the platinum
  audit's **A-M8** (`~/github/wt/P.0/reports/platinum-audit.md` line 179):
  one `Structure` type, a root `probe()`, the root exports the client and its
  companions, `validate_command_path()`, the four names missing from a
  module's `__all__`, a test that reads the integration's imports, and the
  P.6/P.7 lifecycle rules untouched.
* Clean room: `legacy/`, PyLoxone and loxone-mac were not opened. No network,
  no LAN host, no Miniserver: every socket in the tests is the shipped
  `FakeMiniserver` on loopback. Every `uv` command carried `--frozen`.
* `docs/contract.md` is the consumer-facing contract and changed in four
  deliberate places (§1, §2, §3, and the §Versioning note); each is listed in
  `CHANGELOG.md` under `### Breaking changes (0.2.0)` /
  `### Added (0.2.0)`.

## 1. Commits

| Commit | Subject | What it settles |
|---|---|---|
| `045294d` | `contract: hand out aioloxone.structure.Structure, one type and no protocol twin` | item 1 |
| `c02fb2f` | `api: export the client and its companions, add probe() and the raw-path gate` | items 2, 3, 4 |
| this commit | `docs: report the P.8 public-API run` | contract, CHANGELOG, this report, proposed patch 54 |

Items 2 and 3 share one commit because the root's `__all__` and the test that
reads it (`tests/meta/test_public_surface.py`) cannot be split without leaving
a commit whose own hook run fails; the copy that runs in the pre-commit hook
stages nothing, so `probe` and its export were one change from the first line.

## 2. Item 1 — one structure type (`045294d`)

`docs/contract.md` (§The three operations) and `schema/contract-v1.json`
(`Snapshot.structure`) already said `aioloxone.structure.Structure`; the code
carried a second shape. What changed:

* `src/aioloxone/contract.py`: the two-member `Structure` protocol is gone.
  `Snapshot.structure` and `MiniserverSession.structure` name
  `aioloxone.structure.model.Structure` through a type-checking import — the
  structure layer imports this module, so the type is named, never imported
  (module docstring, `_library_records`' own note says the same).
* `src/aioloxone/__init__.py`: `Structure` now comes from `.structure`.
* `src/aioloxone/transport/session.py`: `structure` returns the applied model
  and `snapshot()` passes it through; both `cast("Structure", …)` calls are
  gone, and `ParsedStructure` is now just `Structure`.
* `src/aioloxone/cli/__init__.py`, `record.py`: two casts that existed only to
  convert the protocol into the model are gone.
* Tests: `tests/test_contract.py` stands in with a **parsed** structure
  (`tests/fixtures/structure/synthetic-house.json`, invented ids only) instead
  of the `DummyStructure` duck; `tests/structure/test_contract_fit.py`'s
  protocol-member test became
  `test_the_contract_names_this_model_as_its_one_structure_type`, which reads
  the two annotations as text and asserts `aioloxone.Structure is
  aioloxone.structure.Structure`.
* The committed interface snapshot (`docs/provenance/interface/`, owner-only)
  still declares `class Structure(Protocol)`. The conformance test retires the
  row **by name** (`AUTHORED_RETIRED_ROWS`) with the ruling in the comment, and
  the row is carried to the owner as proposed patch **54** (§8). A new
  `test_every_retired_snapshot_row_is_still_in_the_snapshot` fails once the
  owner applies the patch, which is the signal that the entry can go — the
  rule `AUTHORED_ANNOTATION_DELTA` already follows. Proven (§5).

Non-vacuous: restoring the protocol and `cast("Structure", self._structure)`
fails `tests/structure/test_contract_fit.py::test_the_contract_names_this_model_as_its_one_structure_type`
(`the contract defines no second structure type`).

## 3. Item 2 — a root `probe()` (`c02fb2f`)

```python
async def probe(session, host, *, port=None, ssl=None, sleep=None) -> ApiKeyInfo
```

in `src/aioloxone/transport/session.py`, exported from `aioloxone.transport`
and (deferred) from `aioloxone`. It is the same probe the session's first step
sends — `parse_url` (§2.1), `decide_tls` (§2.3), `HttpApi.probe_api_key()`
(§2.7) and the §3.3 retry budget — and nothing else: no public key, no
websocket, no login, no token. Three notes the contract text states too:

* `ssl` means exactly what the constructor's `ssl` means (§2.3), and the
  no-choice branch probes plain and reports `https_status` rather than
  guessing a port; a TLS choice on a scheme-less input dials the HTTPS default
  through `tls_port_for_upgrade`, one helper, `LC-A.6-3`'s flip point.
* `sleep` is the §3.3 back-off seam the transport tests already inject
  (`HttpApi`'s own parameter); the brief's signature is unchanged otherwise.
* It **reports, it does not gate**: the firmware floor stays
  `meets_minimum_firmware`'s, and `connect()` keeps its non-optional `probe`
  accessor (see §7 for the reading of the brief's sentence).

Tests: `tests/transport/test_probe.py` (10 cases) — the device facts against
the fake, the no-choice branch, the explicit port, an unusable port and a
`https`-with-`ssl=False` contradiction both refused **before any request**
(the trace hook of the injected session stays empty), an empty host, an
unreachable device (the budget really backs off), and that the call sends
exactly `["/jdev/cfg/apiKey"]`.

Non-vacuous: dropping the `port` range check fails
`test_an_unusable_port_is_a_configuration_refusal_before_any_traffic[0|-1|65536]`;
dropping the `decide_tls` call fails
`test_a_tls_scheme_with_a_plain_choice_is_refused_before_any_traffic`.

## 4. Item 3 — the root exports, the four names, `validate_command_path` (`c02fb2f`)

`aioloxone.MiniserverClient`, `ApiKeyInfo`, `AuthFailureLedger` and
`probe` resolve on first attribute access (PEP 562, `_DEFERRED_EXPORTS` and
`module __getattr__`), because a plain module-level import would put
`aioloxone.transport` — and therefore `aiohttp` — into every `import
aioloxone`, which the shipped fake Miniserver's isolation rule forbids
(`docs/spec/testing.md` §8.5, pinned by
`tests/testing/test_plugin.py::test_the_fake_never_imports_the_client`). The
name is still typed statically: the same four names are imported under
`TYPE_CHECKING`, so a consumer's `from aioloxone import MiniserverClient`
type-checks (verified with a strict mypy run on a scratch consumer, §5).
`validate_command_path` needs no deferral: `aioloxone.protocol.commands` is
sans-I/O.

`validate_command_path(path)` lives in `src/aioloxone/protocol/commands.py`,
next to the path builders (`_command_path`, `io`), and is the gate for an
action segment a consumer did not build from a typed control: empty/`.`/`..`
segments (again after percent-decoding), `?`/`#`/`@`/backslash/control
characters, a malformed escape or an escape of a structural character, and an
argument that is spelled as a number but is not finite, or starts like one and
is neither a number nor a hex id. It refuses with the contract's
`LoxoneArgumentError`/`argument_out_of_range` and its message names no value,
so a command path that looks like a credential never reaches a log. The rule
set is the one the integration ships today in `services.py`
(`services-and-events.md` §1, owner decision O7); moving it into the library is
A-M8's fix. The grammar is the library's own — the device documents none of it
— so `docs/contract.md` §"A raw command path" states it as a project rule
(`[P]`) with the controls README's escaping-ownership rule beside it.

Not `_shared.py`: `tests/controls/test_lighting_structure.py` pins
`_shared.__all__` as "the value reads, the two argument gates and the number
format, and no more", and the first draft that put the gate there failed it.
That test is why the gate went to the path builders instead.

The four names that were public but missing from a module's `__all__`:
`AcControlMode` and `VentilationDetails` (`controls/climate.py`),
`AUTO_ACTIVE_STATE` and `AUTO_STATE_FALLBACK` (`controls/shading.py`).

`tests/test_contract.py`'s `AUTHORED___ALL___DELTA` grew from three names to
eight, with the ruling for each written above it.

## 5. Item 4 — the integration's imports, read once (`c02fb2f`)

`tests/fixtures/integration-imports.txt` lists every `from aioloxone… import
…` statement of `ha-loxone-miniserver`, read from its `integration/` and
`custom/overlay/` trees at commit `3c45804` (read-only; the integration is
never imported by this repository): **19 modules, 202 names**. The header
records where it came from and how to regenerate it.

`tests/meta/test_public_surface.py` asserts, per module, that every imported
name exists **and** is in that module's `__all__`; that the names imported
from the bare root are in `aioloxone.__all__`; that the five P.8 names are
root exports; that every name in `__all__` resolves; and that `__all__` lists
each name once. A fixture that is empty or unnamed fails its own first test
(`test_the_fixture_names_the_module_it_was_read_from`), so the check cannot go
vacuous.

Non-vacuous: removing `AcControlMode`/`VentilationDetails` from
`controls/climate.py.__all__` fails
`test_every_name_the_integration_imports_is_in_its_module_all` with
`{'aioloxone.controls.climate': ['AcControlMode', 'VentilationDetails']}`;
removing `MiniserverClient` from the root fails
`test_the_client_and_its_companions_are_imported_from_the_root[MiniserverClient]`
and `test_the_package_exports_the_snapshot_list_plus_the_ruled_delta`.
An eager `from .transport import …` in the root fails
`tests/testing/test_plugin.py::test_the_fake_never_imports_the_client`.

## 6. Item 5 — the P.6/P.7 lifecycle rules stay intact

No behaviour on the session's lifecycle, delivery or teardown was touched:
`docs/spec/transport.md` §3.7 (one first pass, shared; delivered before
return), §4.4 (one dispatcher, one FIFO, what is awaited, §4.4.4's exception
rule) and §7.6 (`close()`'s rules, the awaited shutdown) are unchanged, and so
are `src/aioloxone/transport/session.py`'s dispatcher and close paths — the
only edits there are the structure type, the `probe()` function and its
imports. `docs/contract.md` keeps its "`close()` is the awaited shutdown"
paragraph verbatim (P.6c), and the P.6/P.7 tests run green in both full runs:
`tests/transport/test_session_lifecycle.py`, `test_session_robustness.py`,
`test_connect_grace.py`, `test_structure_change.py`,
`tests/transport/test_session.py`, `test_session_failures.py`,
`test_session_edges.py`.

The one CHANGELOG correction the brief asked for is a wording fix, not a
behaviour change: the two P.6 entries that said a failing callback is logged
"by its name" / "from its code or its type" now state what §4.4.4 has said
since P.6d — the line names the subscriber by its **registration number** in
this session and the exception **type** only for a built-in, `asyncio` or
`aioloxone` exception (matched by identity); any other type is "a
consumer-defined exception type", and the callback object is never read.

## 7. Migration note for `ha-loxone-miniserver` (read-only; nothing edited there)

The integration repository was not touched. What each call becomes, with the
line numbers as they stand at `3c45804`:

| Where | Today | Becomes |
|---|---|---|
| `integration/loxone_miniserver/__init__.py:144` | `probe = cast("ApiKeyInfo", session.probe)` | keep the cast, or replace it with an explicit `None` guard: `session.probe` is `ApiKeyInfo | None` before the first pass. The root `probe()` is the alternative for a flow that has no session yet — see below |
| `__init__.py:147`, `entry.py:269`, `entity.py:351`, `config_flow.py:414` | `cast("Structure", …)` | delete the cast: `session.structure` **is** `aioloxone.structure.Structure` now |
| `config_flow.py:234-240` (DHCP discovery) | `HttpApi(session, DialTarget(scheme="http", host=ip, port=DHCP_PROBE_PORT), ssl=False, sleep=asyncio.sleep, tries=1).probe_api_key()` | `probe(async_get_clientsession(self.hass), ip, port=DHCP_PROBE_PORT, ssl=False)`; the §3.3 budget now backs off between tries (`tries=1` is not a `probe()` parameter), which is the transport's documented budget for a bootstrap GET |
| `config_flow.py:390-397` (user step) | `parse_url(url)` + `HttpApi(...).probe_api_key()` | `address = parse_url(url)` then `probe(http, address.host, port=address.port, ssl=use_tls)` — or `probe(http, url, ssl=use_tls)` and let the library parse it |
| `integration/loxone_miniserver/replaced.py:180-186` | `probe, _ = await HttpApi(http, DialTarget(scheme=address.scheme, host=address.host, port=address.port), ssl=use_tls, sleep=asyncio.sleep, tries=1).probe_api_key()`, on an `address = parse_url(url)` just above it | `probe = await probe(http, url, ssl=use_tls)`: the library parses the URL, so `parse_url`, `DialTarget` and `HttpApi` leave this flow. `probe()` has no `tries=`, so the §3.3 budget backs off between its three tries |
| `services.py:190` `validate_command_value` + every call site (`services.py:480`, `custom/overlay/compat/takeover/shims.py:754`) | ~90 lines of local rules; the call site at `services.py:480` sits **outside** `_send_raw`'s `try: … except LoxoneError` (`services.py:476-492`), and the one at `shims.py:754` sits inside `try: … except HomeAssistantError` (`shims.py:752-758`) | `from aioloxone import validate_command_path` and **two** edits per site, because `LoxoneArgumentError` is a `LoxoneCommandError` (`errors.py:203`) and **not** a `HomeAssistantError`: (1) at `services.py:480` **move the call inside the `try`**, so the refusal reaches the translation instead of escaping the service as a raw library exception — then add one branch to `_translate_service_error` (`services.py:246-270`) ahead of its fallthrough: `isinstance(err, LoxoneArgumentError)` → `ServiceValidationError(translation_domain=DOMAIN, translation_key="command_value_invalid")`, the key `validate_command_value` raises today; (2) at `shims.py:754` **widen that handler** to `except (HomeAssistantError, LoxoneArgumentError)`, or the refusal escapes the event callback instead of landing in the §2 refusal warning (`shims.py:755-758`). The library refuses **before** anything is sent, so each `Command(uuid=…, action=validate_command_value(value))` becomes `Command(uuid=…, action=validate_command_path(value))` |
| `transport` imports (`from aioloxone.transport import ApiKeyInfo, AuthFailureLedger, MiniserverClient, parse_url`) | three to six names from a submodule | `from aioloxone import ApiKeyInfo, AuthFailureLedger, MiniserverClient`; `parse_url`/`DialTarget`/`HttpApi` disappear from the integration once the probe above replaces them |
| `aioloxone.contract.StructureChanged` (`entry.py`, several) | the contract module | `from aioloxone import StructureChanged` — one import path for a contract event |
| `if TYPE_CHECKING: from aioloxone.structure import Structure` shims | the protocol annotation imports | `from aioloxone import Structure` (or keep `aioloxone.structure`, which is the same class) |
| `climate.AcControlMode`, `climate.VentilationDetails`, `shading.AUTO_ACTIVE_STATE`, `shading.AUTO_STATE_FALLBACK` | imported from their module (worked, but not in `__all__`) | no change needed; `from aioloxone.controls.climate import *` and a linter now see them |

Reading of the brief's sentence "`connect()` keeps `probe` non-optional": the
session's `probe` accessor keeps its guarantee — after `connect()` returned,
the pass's probe is set — and P.8 adds the standalone `probe()` for a caller
that has no session at all; it does **not** narrow the accessor's type to
`ApiKeyInfo`. A narrowing accessor would be an additive API change of its own
(and would need a rule for what it raises before the first pass), so it is left
for a later package; the integration's remaining `cast` at `__init__.py:144`
follows from that reading, and §7's table says so rather than pretending the
cast disappears.

## 8. Proposed owner patch — `docs/provenance/proposed-patches/54-p8-one-structure-type.patch`

* **sha256**: `211640647b94ed158e6453cdbfbec5bcf5a14754616f8667fb11dcde7c3582b6`
  (of the committed file: the trailing-whitespace hook trims a unified diff's
  blank context lines to empty lines, which `git apply` accepts as context —
  re-checked after the trim on a fresh clone of `c02fb2f`: `git apply --check`
  and `git apply` both pass, 3 insertions and 8 deletions in the two stubs)
* **Base**: `c02fb2f` (the branch tip before this commit). `git apply --check`
  passes on a clone of that commit, and applying it there changes exactly the
  two snapshot files.
* **Applies**: `git apply 54-p8-one-structure-type.patch` from the repository
  root, alone and in any order after this branch merges (it touches only
  `docs/provenance/interface/aioloxone/{contract,__init__}.pyi`).
* **What it does**: removes `class Structure(Protocol)` from `contract.pyi`
  (and `Structure` from that stub's `__all__`), and moves the root stub's
  `Structure` import from `.contract` to `.structure`. Nothing else: the other
  names P.8 adds are not in the snapshot, and adding snapshot rows is the
  owner's act, not a package's.
* **After applying**: delete `AUTHORED_RETIRED_ROWS` (and its two tests) from
  `tests/test_contract.py` — the pin fails on purpose until then (§2).

## 9. Gates

Every command ran in this session, from `/private/tmp` with
`uv --directory <worktree>` and `--frozen`. Pasted verbatim.

### 9.1 Full suite, run 1

```
$ uv run --frozen --no-sync --directory <worktree> pytest -q -p no:cacheprovider
4684 passed in 307.93s (0:05:07)
exit=0
```

### 9.2 Full suite, run 2

```
$ uv run --frozen --no-sync --directory <worktree> pytest -q -p no:cacheprovider
4684 passed in 302.40s (0:05:02)
exit=0
```

A third full run, on the committed tree (`a31a331`), for the same count:

```
$ uv run --frozen --no-sync --directory <worktree> pytest -q -p no:cacheprovider
4684 passed in 369.68s (0:06:09)
exit=0
```

### 9.3 Per-module coverage (95 % gate)

```
$ uv run --frozen --no-sync --directory <worktree> python scripts/check_coverage.py
  ...
  99.04 %  src/aioloxone/transport/rules.py  (statements 82, missing 0)
  95.87 %  src/aioloxone/transport/session.py  (statements 1292, missing 32)
  97.37 %  src/aioloxone/transport/supervisor.py  (statements 122, missing 1)
 100.00 %  src/aioloxone/transport/tuning.py  (statements 26, missing 0)
  98.31 %  src/aioloxone/transport/websocket.py  (statements 152, missing 3)

check_coverage: OK - all 65 modules are above 95.00 %.
```

### 9.4 mypy (strict) and ruff

```
$ uv run --frozen --no-sync --directory <worktree> mypy
Success: no issues found in 196 source files
$ uv run --frozen --no-sync --directory <worktree> ruff check
All checks passed!
$ uv run --frozen --no-sync --directory <worktree> ruff format --check
197 files already formatted
```

A scratch consumer of the root exports type-checks too (the deferred names are
static for a checker):

```
$ uv run --frozen mypy --strict --python-version 3.13 --follow-imports=silent /private/tmp/p8_consumer.py
Success: no issues found in 1 source file
```

where `p8_consumer.py` is `from aioloxone import ApiKeyInfo, MiniserverClient,
probe, validate_command_path` plus one async function that awaits `probe(...)`
and narrows `client.probe`.

### 9.5 `prek run --all-files`

```
$ uv run --frozen --no-sync --directory <worktree> prek run --all-files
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
exit=0
```

### 9.6 The provenance gate, and its one open ruling

**As the brief spells it** — the P.1 consolidated allow-list, unpatched:

```
$ PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml \
  PROVENANCE_TARGETS="src tests" \
  uv run --frozen --no-sync --directory <worktree> scripts/provenance/run_gate.sh
...
FLAG src/aioloxone/__init__.py
      shape  22.50 % (9/40) lines 37-84
FLAG tests/transport/test_probe.py
      shape   2.65 % (3/113) lines 12-18
provenance gate: summary
  scan similarity: ran, flagged 2
  scan citations: ran, flagged 18
exit=0
```

Both files are flagged only in the **shape** pass, and every hit is inside the
import header — the nine windows of `src/aioloxone/__init__.py` are runs of
`, N , N ,` inside its four import blocks and `__all__`, and the three of
`tests/transport/test_probe.py` are the five import statements of a test
module. `--show-shapes` on the two files, verbatim (the `shape` pass only):

```
FLAG src/aioloxone/__init__.py
      exact   0.00 % (0/61) lines -
      shape  22.50 % (9/40) lines 37-84
      shape 37-50  reference:custom_components/loxone/__init__.py
        fingerprint 857722974618191422
        tokens . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N ,
      shape 72-84  reference:custom_components/loxone/config_flow.py
        fingerprint 1062173297451049266
        tokens N , N , N , N , N , N , N , N , N , N , N , ) from . N . N import N
FLAG tests/transport/test_probe.py
      exact   0.00 % (0/108) lines -
      shape   2.65 % (3/113) lines 12-18
      shape 12-18  reference-current:custom_components/loxone/climate.py
        fingerprint 3237103440395095672
        tokens N from N . N import N from N . N import N from N . N import N from N . N . N import N from N .
```

(7 of the 9 `__init__.py` windows are elided here; every one is a run of
`, N , N ,` inside the import blocks or `__all__`.) The P.8 root names re-cut
`__init__.py`'s header, which the existing `reexport-header-src-aioloxone`
entry masks by exact token sequence, so that entry no longer covers it; the new
test file's header is the same boilerplate, three windows over its own 113
lines. Both are part 2 of the owner's own rule in that allow-list's header
("import / re-export boilerplate — the contiguous import/`__all__` header of
the file named in the reason"), and neither is code that could be rewritten
without doing what `lib-builder` forbids — reshaping clear code to get past the
gate.

That file is **outside this worktree** (it lives in the P.1 provenance
worktree), so the fix is delivered as proposed patch **55** (§10), which
re-cuts the `src/aioloxone/__init__.py` entry and adds one for the new test
module. Applied to a copy of that file, it applies clean and the scan reports:

```
$ cd <copy of P.1's prov/> && git apply 55-p8-allowlist-header-entries.patch     # check + apply: ok, 46 entries
$ PROVENANCE_ALLOWLIST=<that copy>/allowlist-final.toml PROVENANCE_TARGETS="src tests" \
  uv run --frozen --no-sync --directory <worktree> scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
exit=0
```

So: **similarity flagged 0** with patch 55 applied — the same "0 similarity, 18
citations" the P.5, P.6 and P.7 reports carry, the citations being the
pre-existing guard tests under `tests/r3/` and `tests/meta/` that must name
what they hunt. With the repository's own committed allow-list
(`scripts/provenance/allowlist.toml`, 183 entries, the one `prek` and CI run)
the gate reports `flagged 0` for similarity today, without any patch:

```
$ PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync --directory <worktree> scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
exit=0
```

The open question is which of the two lists this branch is judged against
(§11 Q1); nothing in the code changes either way.

## 10. Proposed owner patch 55 — `docs/provenance/proposed-patches/55-p8-allowlist-header-entries.patch`

* **sha256**: `449db14248489e23795d4efc0dd755f56f3c12a68003ac51e30adacdb3c50784`
* **Base**: `allowlist-final.toml` at `~/github/wt/P.1/prov/` as this session
  read it (44 entries, its header dated 2026-12-06). `git apply --check` and
  `git apply` both pass on a copy of that file, giving 46 entries.
* **Applies**: in the P.1 worktree's `prov/` directory, not in this
  repository — the file it changes is not a path of `aioloxone`. It is ordered
  after patch 54 and independent of it.
* **What it does**: re-cuts `reexport-header-src-aioloxone` (as
  `reexport-header-src-aioloxone-p8`, the new header of
  `src/aioloxone/__init__.py`) and adds
  `import-header-tests-transport-test_probe` (the import header of
  `tests/transport/test_probe.py`). Both sequences were dumped from this
  repository's own masked token stream, never from a reference file, and both
  reasons state which file and which lines.

## 11. Questions for the owner

**Q1 — which allow-list judges this branch?** The brief names the P.1
consolidated list (`allowlist-final.toml`), which does not mask P.8's new root
header and flags two files until patch 55 lands; the repository's own
`scripts/provenance/allowlist.toml` (what `prek` and CI run) reports `0
flagged` without a patch. Options: (a) apply patch 55 to the consolidated list
and judge by it — the similarity figure the brief asks for, at the cost of one
owner action; (b) keep judging by the in-repo list until R.4 adopts the
consolidated one, and drop patch 55 then. Recommendation: (a), because it is
the list the brief names and the two entries are the sanctioned boilerplate
class.

**Q2 — the reading of "`connect()` keeps `probe` non-optional".** Taken as
"the accessor's guarantee is unchanged" (§7), not "the annotation narrows to
`ApiKeyInfo`". The narrower annotation would remove the integration's last
`cast` but needs a rule for what the accessor does before the first pass
(raise? return a sentinel?), which is a public-API decision of its own.
Recommendation: keep the reading in §7; the narrowing belongs to a later MINOR.

## 12. What I did not do

* Did not edit `ha-loxone-miniserver`: §7 is a note, not a change.
* Did not regenerate or touch `docs/provenance/interface/**` (§8's patch 54) or
  any other owner path, and did not apply either patch.
* Did not change the transport's behaviour: no dispatcher, back-off, keepalive,
  close or auth code was touched (§6).
* Did not add a `tries=` parameter to `probe()` (the DHCP flow's `tries=1`) and
  did not add the firmware-floor check inside it; §7 and §3 state both.
* Did not touch `docs/spec/**`: no behaviour in this package is a protocol
  statement, so no spec section had to move. Two observations for a later
  package: `docs/spec/controls/README.md` has no section for a *raw* command
  path (the gate in §4 is a project rule, cited as `[P]`), and
  `docs/contract.md`'s header still says "Nothing in this file is implemented
  yet", which has been false for a while.
* The one CHANGELOG wording correction the brief asked for (§6) is in this
  commit.

## 13. P.8b — the fix round for the review (`P.8-review-ds.md`)

Every Blocker, Major and Minor in that review is addressed below, test first
where it is code. Commits `6404c52..5c7ace6`, seven of them, one topic each.
Nothing in `docs/provenance/interface/**` or the allow-list itself was touched.

### 13.1 Blockers

**B1 — `probe()`'s two port arms were unexecuted by any test (`6404c52`,
`ac6b9bd`).** Failing before, measured with only the file's own tests loaded:

```
$ uv run --frozen --no-sync --directory <worktree> pytest -q -p no:cacheprovider \
    --cov=aioloxone.transport.session --cov-report=term-missing tests/transport/test_probe.py
src/aioloxone/transport/session.py  1292  1069  428  1  13%  311-314, 377-467, ...
10 passed
```

After the two cases, the same command's missing list starts at `377`: the
arms at 311-314 are executed. The full-suite figure moves with them (§13.4:
`session.py` 95.87 % → 96.22 %, missing 32 → 29).

* `test_the_inputs_own_port_is_dialled_when_no_port_is_named` — `probe(http,
  fake.url, ssl=False)` with no `port=`: the `else` arm, the input's own port
  kept. It asserts the dialled `(scheme, port)` against `parse_url(fake.url)`,
  and the probe's success itself proves the port was the one the fake listens
  on. This test replaces `test_the_port_and_the_scheme_defaults_are_kept_apart`,
  which passed an explicit port and asserted the serial — the first test's
  assertion again (Minor 8).
* `test_a_tls_choice_without_a_scheme_dials_the_https_default` — a scheme-less
  `127.0.0.1` with a real `SSLContext` and an `InstantClock` sleep: the upgrade
  arm. It asserts the dialled `(scheme, host, port) == ("https", "127.0.0.1",
  443)`, read from the injected session's trace, because the port is the whole
  question and the answer (there is no TLS Miniserver at 443 on loopback) is
  not what is under test. `RequestLog` now records `params.url` beside the
  path, so a test can ask where a request went, not only what path it asked
  for. `yarl`'s normalisation of the default port is why the assertion reads
  `url.port` and not the URL string.

Non-vacuous: with the `elif decision.tls and not address.scheme_given:` arm
replaced by `dialled = address.port`, the second case fails on
`{("https", "127.0.0.1", 80)} != {("https", "127.0.0.1", 443)}`.

The prose half (`ac6b9bd`): `probe()`'s docstring no longer claims to follow
§2.3 "exactly as the session's own dial does" (Minor 9). It now says the TLS
value uses §2.3's decision *dialled directly*, and that the session's own pass
is a probe-then-upgrade — it probes at the parsed scheme and port and only then
rebuilds its target through `plan_dial` — so the standalone call answers for
the one target it decided. `docs/contract.md` says the same in its own words.

**B2 — the percent-decoded dot-segment rule was pinned by nothing
(`7113cf6`).** Failing before: the statement deleted from
`protocol/commands.py`, then:

```
FAILED tests/protocol/test_command_path.py::test_a_malformed_path_refuses_before_the_wire[a%2F..%2Fb-a decoded '/' rebuilds a dot segment across the split] - Failed: DID NOT RAISE LoxoneArgumentError
FAILED tests/protocol/test_command_path.py::test_a_malformed_path_refuses_before_the_wire[..%2Fb-a decoded '/' at the head rebuilds a dot segment] - Failed: DID NOT RAISE LoxoneArgumentError
2 failed, 29 passed
```

The 29 that still pass include `a/%2e%2e/b`, which is the review's point: that
case is refused by the escape rule, so it reads with its reason corrected and
the two new cases carry the decode rule. Restored, `31 passed`.

**B3 — `import aioloxone` loaded `cryptography` (`0331a10`).** Test first, a
child interpreter because this process imported both long ago:

```
E       AssertionError: import aioloxone must not load cryptography
E       assert 'LOADED True' == 'LOADED False'
```

`_DEFERRED_EXPORTS` is now a mapping from name to the module that defines it,
`__getattr__` imports that module on first access, and `validate_command_path`
joined the four transport names (`TYPE_CHECKING` keeps it static). Measured
after, three runs, `-E -s`:

```
  45.9 ms  cryptography=False  aiohttp=False  protocol.commands=False
  44.8 ms  cryptography=False  aiohttp=False  protocol.commands=False
  43.8 ms  cryptography=False  aiohttp=False  protocol.commands=False
```

against the review's 113.4 ms at `e582e05` and its 46.3 ms at `a19905b`. The
new test is `tests/meta/test_public_surface.py::test_importing_the_root_loads_no_cryptography`;
it also imports and calls the deferred name afterwards, so the deferral cannot
pass by breaking the import path. §4's sentence "`validate_command_path` needs
no deferral: `aioloxone.protocol.commands` is sans-I/O" is superseded: sans-I/O
is true and beside the point, since that module imports `protocol.crypto`.

### 13.2 Majors

**M4/M6 — the migration note (`c24e801`).** Read at `3c45804` in the
integration's checkout, both call sites and the path:

| what the note now says | why |
|---|---|
| `services.py:480` sits **outside** `_send_raw`'s `try: … except LoxoneError` (`services.py:476-492`); **move the call inside the `try`** and add `isinstance(err, LoxoneArgumentError)` → `ServiceValidationError(translation_domain=DOMAIN, translation_key="command_value_invalid")` to `_translate_service_error` (`services.py:246-270`) | `LoxoneArgumentError` is a `LoxoneCommandError` (`errors.py:203`), so a bare substitution raises before the `try` and the service surfaces a raw library exception instead of the shipped `command_value_invalid` |
| `shims.py:754` sits inside `try: … except HomeAssistantError` (`shims.py:752-758`); **widen it** to `except (HomeAssistantError, LoxoneArgumentError)` | the class is not a `HomeAssistantError`, so the refusal would escape the event callback instead of landing in the §2 refusal warning |
| `integration/loxone_miniserver/replaced.py:180-186` | the overlay has no `replaced.py` and no `HttpApi(` call; the git tree's path is the integration's |

**M5 — owner-local paths (`c24e801`).** The eight `--directory` fragments in §9
that spelled this worktree's absolute path are `<worktree>` now, as §9.6
already wrote it. A search of the whole report for the home-directory prefix
returns nothing.

### 13.3 Minors

* **7** — `docs/contract.md` carries the signature that ships
  (`sleep=None`), calls `sleep` the §3.3 back-off and an injected test seam,
  and names the accessor as `aioloxone.transport.MiniserverClient.probe`;
  `CHANGELOG.md`'s Added line names `sleep` too (`ac6b9bd`).
* **8** — the misnamed duplicate became the no-`port=` case (§13.1, `6404c52`).
* **9** — "same decision, dialled directly" replaces "follows §2.3 exactly as
  the session's own dial does" (`ac6b9bd`).
* **10** — `_log_failure` and `_error_label` now name a built-in, an `asyncio`
  or an `aioloxone` exception, as `_known_errors()` does (`ac6b9bd`).
* **11** — `Sleep` is in `aioloxone.transport.http.__all__` (`26e55e8`).

### 13.4 Gates

All run in this session, `--frozen --no-sync`, from `/private/tmp` with
`--directory <worktree>`.

**Full suite, twice, on the committed tree:**

```
$ uv run --frozen --no-sync --directory <worktree> pytest -q -p no:cacheprovider
4688 passed in 323.30s (0:05:23)

$ uv run --frozen --no-sync --directory <worktree> pytest -q -p no:cacheprovider
4688 passed in 336.30s (0:05:36)
```

4688 is 4684 plus the four cases this round adds (one probe case, two
command-path cases, one root-import case; the fifth new test replaces one).

**Per-module coverage (95 % gate):**

```
$ uv run --frozen --no-sync --directory <worktree> python scripts/check_coverage.py
 100.00 %  src/aioloxone/transport/http.py  (statements 141, missing 0)
  99.04 %  src/aioloxone/transport/rules.py  (statements 82, missing 0)
  96.22 %  src/aioloxone/transport/session.py  (statements 1292, missing 29)
  97.37 %  src/aioloxone/transport/supervisor.py  (statements 122, missing 1)
  98.31 %  src/aioloxone/transport/websocket.py  (statements 152, missing 3)

check_coverage: OK - all 65 modules are above 95.00 %.
```

**mypy (strict) and ruff:**

```
$ uv run --frozen --no-sync --directory <worktree> mypy
Success: no issues found in 196 source files
$ uv run --frozen --no-sync --directory <worktree> ruff check .
All checks passed!
$ uv run --frozen --no-sync --directory <worktree> ruff format --check .
197 files already formatted
```

**`prek run --all-files`:** every hook `Passed`, `exit=0` — yaml/json/toml
checks, private-key and secret detection, end-of-file and whitespace, `ruff
check`, `ruff format`, `mypy --strict`, protected files, guard parity, agent
files and its meta test, the provenance gate and the fast suite.

**The provenance gate, unpatched allow-list (as the brief spells it):**

```
$ PROVENANCE_ALLOWLIST=<P.1>/prov/allowlist-final.toml PROVENANCE_JSON_DIR=/tmp/p8bprov \
  PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync --directory <worktree> scripts/provenance/run_gate.sh
-- scan similarity --
187 file(s) scanned, 2 over threshold (exact > 0.00 %, shape > 1.00 %).
flagged: src/aioloxone/__init__.py, tests/transport/test_probe.py

provenance gate: summary
  scan similarity: ran, flagged 2
  scan citations: ran, flagged 18
exit=0
```

The two files, from the run's own JSON: `src/aioloxone/__init__.py` shape
15.38 % (8 of 52 grams) lines 40-78 against `reference:custom_components/loxone/__init__.py`,
`config_flow.py` and `pyloxone_api/connection.py`; `tests/transport/test_probe.py`
shape 1.38 % (2 of 145) lines 17-21 against
`reference-current:custom_components/loxone/alarm_control_panel.py`. Both are
the import/`__all__` header and the test module's import header, nothing else:
this round's two code changes moved both headers, so the spans are not the
`37-84` / `12-18` the review saw, and **patch 55 had to be re-cut** (§13.5).
That is the one accepted flag and it is not dodged: the code shape is what the
fixes require.

### 13.5 Proposed patch 55, re-cut (`5c7ace6`)

`docs/provenance/proposed-patches/55-p8-allowlist-header-entries.patch`,
sha256 `9650ecdcfde6e227220e1aa9fbfbaa5484d42a0c658d260fbbb75a5fb32fb703`
(was `449db14248489e23795d4efc0dd755f56f3c12a68003ac51e30adacdb3c50784`).
Base: the P.1 `prov/allowlist-final.toml` at 342 lines, ending in
`idiom-dict-literal-of-attribute-reads`; applied to a copy it goes 342 → 356.
Both sequences are dumped from this repository's own masked token stream over
lines 36-143 and 9-22, none from a reference file, and no other entry is
touched. With it applied to a copy of the owner's list:

```
$ PROVENANCE_ALLOWLIST=<copy>/allowlist-final.toml PROVENANCE_TARGETS="src tests" \
  uv run --frozen --no-sync --directory <worktree> scripts/provenance/run_gate.sh
-- scan similarity --
187 file(s) scanned, 0 over threshold (exact > 0.00 %, shape > 1.00 %).
provenance gate: summary
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
```

The `citations: flagged 18` line is unchanged from §9.6 and is the R.3 backlog,
not this round's. The patch is delivered, not applied; the allow-list and
`docs/provenance/interface/**` stay the owner's.

### 13.6 What this round did not do

* Did not touch `ha-loxone-miniserver`: §7 is still a note, and the `services.py`
  and `shims.py` edits it now describes are for that repository's own PR.
* Did not touch the allow-list, `docs/provenance/interface/**`, patch 54, or
  `docs/spec/**`; did not apply patch 54 or 55.
* Did not change any behaviour the review did not name: `probe()`'s arms, the
  command-path rules and the root's exports are the only code that moved, and
  each has a test above.
* Minor 10 is a docstring alignment the review suggested for a follow-up; it is
  in `ac6b9bd` because the file was already open for B1's prose, and it changes
  no behaviour.
