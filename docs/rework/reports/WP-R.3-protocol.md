# WP-R.3 — lane `protocol` rebuild report

Lane: `protocol` (`LANE.json` lane `protocol`, targets `src/aioloxone/protocol/{__init__,const,framing,ll,messages,tables,timebase}.py`,
`tests/protocol/{test_framing,test_ll,test_messages,test_no_io_imports,test_tables,test_timebase}.py`).
Repository: this lane repository, HEAD `a503b5c` (`lane base (protocol, from 4f8feae40cfb…)`), one commit before this work.
Environment at run time: `CLEAN_ROOM=1`, `R3_PREREWRITE=7de6aed`, `R3_REMOVAL=a503b5ce13c0…`,
`R3_FORBIDDEN_SHA256=a62e42fd2939…49f4` (verified against `.r3-forbidden` before any read).
Date: 2026-11-07.
Status: **lane complete except for the four `BLOCKED-*` items in §8; no merge, no push.**

## 1. Inputs, and what was never opened

Read as the source of truth: `docs/spec/protocol.md` (§§1–10), `docs/spec/auth.md` (§7.4, §7.4a, §7.5, §7.6),
`docs/spec/transport.md` (§4.2 for the unsolicited-reply diagnostic), `docs/spec/contract-pending.md` (CG-G10-8),
`docs/contract.md`, the seven interface snapshots under `docs/provenance/interface/aioloxone/protocol/` plus
`contract.pyi` and `errors.pyi`, the five vector files `docs/spec/vectors/{framing,ll,messages,tables,timebase}.json`
(100 cases in total: framing 39, timebase 23, ll 14, tables 14, messages 10), `pyproject.toml`, `conftest.py`,
`scripts/check_coverage.py`, `src/aioloxone/errors.py`, `src/aioloxone/contract.py` (WP-H.2 stubs, read for shape only),
`src/aioloxone/testing/replay.py`, `tests/corpus/test_a3_framing_tables.py`.

Not read, not searched, not copied: anything named by `.r3-forbidden`. `git log --name-only` was used only to
confirm the tree holds exactly the base commit. `scripts/provenance/` is **absent from this lane tree**, which
matters for §6.

No Miniserver, Audioserver or intercom was contacted; no `loxone` MCP tool was used; nothing was written to a device.
Every wire-behaviour claim below is tagged **[D]** documented, **[O]** observed, **[R]** reverse-engineered,
**[X]** other implementation, **[I]** inferred, exactly as the spec states it.

## 2. What was built, per module

### `const.py` (24 statements)
One table for the §2.2 identifiers, the `0x03` identifier byte, the `0x01` estimated flag, the LL `Code 200`
value and auth spec §7.5's auth command words — each named once (§10.5). Additions over the snapshot:
`ProtocolDiagnostic` (see **BLOCKED-diag-1**), `LL_CODE_OK`, `LL_AUTH_COMMAND_WORDS`.
`TOKEN_REUSE_MIN_SECONDS` is a placeholder (**BLOCKED-const-1**).

### `framing.py` (222 statements, 46 branches)
The 8-byte header as one `Struct("<BBBBI")`; `parse_header` refuses a short frame (`header-length`), a non-`0x03`
first byte (`header-byte-0`) and an identifier outside 0–7 (`header-identifier`) [D v16 p. 19–20 + §2.1/§2.2].
`MessageType` covers identifiers 0–7 with no "unknown" member — an unknown identifier is a diagnostic/error, not a
message type, so the enum cannot lie (§2.2).

The state machine's identifier rules are **row-sum types**: `_BodylessRow` (identifiers 5, 6) and `_BodyRow`
(0, 1, 2, 3, 4, 7). A body-carrying rule is unrepresentable for 5 and 6, and `_PendingBody` carries a narrowed
`_BodyRow`, so no branch of the machine needs an `assert` or an unreachable-line pragma (§10.4's honesty goal).

§3.2's rows are applied in the section's order: text frame first, then header-shaped, then body-material.
Two decisions are **not** documented and are named helpers behind hardware checks:

* an **estimated header whose exact successor never arrives**: the payload is accepted only when the collected size
  equals the declared size (diagnostic `estimated-without-exact`); any other size drops the pending header and
  resynchronises (`mid-body-resync`) [X `vendor/WebSocketWrapper.js` — accepts a payload after an estimated header
  only when the sizes are exactly equal] + **LC-A.3-1** (estimated headers unobserved in this repository);
* a **text frame under a table identifier** resynchronises rather than completing, while under identifiers 0/1 it
  completes and a length difference is only `text-length-mismatch` (§3.2's text rows).

`decode_frame_text` uses latin-1 (§3.1's tolerance row). No socket, clock or logging import; `FrameDecoder` returns
diagnostics as values via `drain_diagnostics()` and never logs (§1.4, §10.1, §10.2).

### `ll.py` (155 statements, 50 branches)
`parse_ll` dispatches HTML error page → LL envelope → bare JSON → `ll-unparsable` (§6.5–§6.7).
`json.loads(text, strict=False)` accepts the control characters firmware emits in text values [O].
`LLResponse` carries `control`, `code`, `value`, `dialect`; a missing `Code` alongside a usable control is
reported as `0` (§6.3 — the transport decides, and the test `test_a_control_reply_without_a_code_carries_code_zero`
pins that reading). A non-string `control` yields `control=""`, never the foreign object (§6.3).

`command_word_of_control` implements auth spec §7.4 steps 1–6 in one extractor (`_command_word`), shared with
`is_auth_response` (§10.5). `is_auth_response` answers `False` for the `fenc` echo even when the payload is a
`token_reply`, because the extracted word `fenc` is not on §6.9's eleven-word set; classifying `authwithtoken`
under `fenc` needs the transport's outstanding-request knowledge — **LC-F.7-2**. `BareJson.data` is `repr=False`,
and `recognise_html_error` keeps the page text so the unknown-route evidence survives (§6.4, §6.5).

### `messages.py` (76 statements, 24 branches)
One mapping from §3.5's carriers to §3.6's contract events (`to_contract_events`) and one vector-shaped view of the
same rows (`expected_events`); the tests compare the two against each other so the mapping cannot drift in one
place only (§10.5). `UNSTAMPED_TS` is the sentinel in `StateValue.ts`: the protocol layer must not read a clock
(§1.4), so the transport stamps with `dataclasses.replace`. An unknown carrier raises `RuntimeError` naming the
carrier class — a code bug, not wire behaviour, so it is deliberately not a `LoxoneProtocolError` (§10.2).

### `tables.py` (138 statements, 30 branches)
Four record decoders and the four snapshot table wrappers. Every read is `Struct.unpack_from(memoryview(body), offset)`
— no slice, no `bytes()` copy (§10.3); `test_bodies_are_unpacked_in_place_from_one_view` proves it by wrapping every
module `Struct` in a spy that records the object each unpack received.
`uuid_from_bytes_le` prints the 8-4-4-16 form with the last group undashed (§5.1) [O].
`_DAYTIMER_ENTRY` is `<iiiid` (24 bytes): the vector file pins four integers plus a double, which is what corrected
my first `<iiiidd` guess (§5.3).
Truncation is a **value, not an error** (§5.6): records decoded so far plus one `truncated-table:<table>` diagnostic
naming `declared_bytes`/`available_bytes`. Text records distinguish §5.2's two short cases: a short **pad** keeps the
record and reports `text-pad-short`; short **text bytes** drop it and report `truncated-table:text`.
`weather_entry_time` forwards to `timebase` rather than restating the base (§5.5, §10.5).

### `timebase.py` (41 statements, 8 branches)
One epoch (`EPOCH_2009_UTC` = Unix 1230768000), one named conversion per base (§9.2), `MINUTES_PER_DAY` with the
`0..1440` domain and the `24:00` end-of-day form (§9.4). Nothing reads a clock; a naive datetime into
`loxone_time_to_2009_epoch` is a caller bug and raises `ValueError` (see **BLOCKED-argument-error-1**), never a
`LoxoneProtocolError` (§10.2 reserves that type for the wire). `weather_entry_time` is the single [I] switch-point
that **LC-A.3-3** settles.

### `__init__.py`
Docstring only. `tests/protocol/test_no_io_imports.py` asserts the `aioloxone.protocol` package root binds no names,
so the submodules stay the only import surface.

## 3. Sans-I/O proof

`tests/protocol/test_no_io_imports.py` (20 tests) installs a meta-path blocker for `asyncio`, `aiohttp`, `socket`,
`ssl`, `selectors`, `subprocess`, `random`, `logging`, `os`, `pathlib`, `time` and the `urllib`/`http` trees, then
imports every lane module and asserts a transitive import of the whole package pulls in none of them. A subprocess
probe (`python -E -c …`) repeats the check in a clean interpreter so a harness-injected `PYTHONPATH` cannot
whitewash it. `datetime.fromtimestamp` is deliberately **not** in the forbidden-call list: converting a supplied
number is arithmetic, not a clock read.

The blocker is scoped to `LANE_MODULES` (the seven lane targets). `protocol/auth.py`, `commands.py` and `crypto.py`
belong to other R.3 lanes and are still WP-H.2 stubs that import `random`; failing them here would be a false alarm
about my code.

## 4. Benchmarks (pytest-benchmark, `@pytest.mark.slow`)

Synthetic house of 5 000 states, decoded in one call, host quiet:

| benchmark | mean | min | rounds |
|---|---|---|---|
| `test_benchmark_value_table_of_five_thousand_states` | 9.41 ms | 8.80 ms | 109 |
| `test_benchmark_text_table_of_five_thousand_states` | 17.84 ms | 17.16 ms | 55 |
| `test_house_of_five_thousand_states_decodes_in_one_pass` | correctness gate, no ceiling | | |

Both benchmark tests assert `benchmark.stats.stats.mean < 0.2` (200 ms ceiling ≈ 20× headroom), so the suite fails
on a 10× regression rather than printing a number nobody reads. `benchmark.stats` is a `Metadata` object: the mean
is `benchmark.stats.stats.mean`, not a subscript.

## 5. Coverage (R.3 requires 100 % for lane modules)

`uv run --no-sync pytest tests/protocol --cov=aioloxone.protocol --cov-report=json:coverage-lane.json`:

| module | statements | missing | branches | missing | coverage |
|---|---|---|---|---|---|
| `protocol/__init__.py` | 0 | 0 | 0 | 0 | 100.00 % |
| `protocol/const.py` | 24 | 0 | 0 | 0 | 100.00 % |
| `protocol/framing.py` | 222 | 0 | 46 | 0 | 100.00 % |
| `protocol/ll.py` | 155 | 0 | 50 | 0 | 100.00 % |
| `protocol/messages.py` | 76 | 0 | 24 | 0 | 100.00 % |
| `protocol/tables.py` | 138 | 0 | 30 | 0 | 100.00 % |
| `protocol/timebase.py` | 41 | 0 | 8 | 0 | 100.00 % |

No `# pragma: no cover` was added; the `TYPE_CHECKING` blocks are the only non-executed lines and they are excluded
by the coverage configuration, not by a pragma. `scripts/check_coverage.py` lists all seven at 100 % and names none of
them in its FAIL list (it exits 1 for 30 other modules — see §7).

## 6. Gate results

| gate | command | result |
|---|---|---|
| ruff | `uv run --no-sync ruff check src/aioloxone/protocol/{const,framing,ll,messages,tables,timebase}.py tests/protocol` | **Passed** |
| ruff format | `… ruff format --check` same paths | **Passed** (13 files already formatted) |
| mypy | `uv run --no-sync mypy` | **0 errors in lane files** (repo-wide 538 errors in 20 files, all other lanes' stubs) |
| lane tests | `uv run --no-sync pytest tests/protocol -q -p no:cacheprovider` | **322 passed, 6 skipped** |
| full suite | `uv run --no-sync pytest -q --continue-on-collection-errors` | 55 failed, 420 passed, 7 skipped, 58 errors — same failure/error set as the pre-work baseline, passed up from 374 to 420 |
| coverage gate | `uv run --no-sync python scripts/check_coverage.py` | lane modules 100 %; script exits 1 for 30 non-lane modules at or below 95 % |
| prek (lane files) | `uv run --no-sync prek run <hook> --files <13 lane files>` | Passed: check-added-large-files, detect-private-key, end-of-file-fixer, trailing-whitespace, ruff-check, ruff-format, **gitleaks**, protected-files; agent-files/agent-files-test and the yaml/json/toml/symlink checks skipped (no matching files) |
| prek (whole tree) | `uv run --no-sync prek run --all-files` | **Cannot complete in this tree**: `end-of-file-fixer` gets `Permission denied` on `LANE.json`, which the lane ships mode `0444` |
| mypy hook | `prek run mypy` | Fails repo-wide (other lanes' stubs); zero errors name a lane file |
| provenance gate | `PROVENANCE_TARGETS=… scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed` | **Not runnable: `scripts/provenance/` is absent from the lane tree** (`prek run provenance-gate` fails the same way: `No such file or directory`) |
| interface check | `scripts/provenance/interface_check.py` | **Not runnable** for the same reason; replaced by the one-off comparison below |
| tracked files | `git ls-files -- src/aioloxone/protocol docs/spec/protocol.md docs/spec/vectors` | all seven lane sources tracked; `tests/protocol/` is new and was added by this commit |

Interface comparison against the snapshots (`/tmp/iface/check.py`, `/tmp/iface/annotations.py`, both
`ast`/`inspect` over `docs/provenance/interface/aioloxone/protocol/*.pyi`): **no snapshot name was removed or
re-typed**, and every snapshot parameter list matches. Two known comparison artefacts are recorded so the next
reader does not chase them: the scripts count `__all__` itself as an exported name, and they compare a
`@classmethod` signature including `cls` (`ll.BareJson.token_reply` is reported as a mismatch but matches
`def token_reply(cls, token: str) -> BareJson` in the snapshot exactly).

**Additive public names** (allowed, reported as required): `const.LL_AUTH_COMMAND_WORDS`, `const.LL_CODE_OK`,
`const.ProtocolDiagnostic`, `ll.command_word_of_control`, `ll.ll_value_shape`, `ll.recognise_html_error`,
`messages.OutOfService`, `messages.TextFile`, `tables.DaytimerEntry`, `tables.WeatherEntry`, `timebase.MINUTES_PER_DAY`,
`timebase.minutes_to_time_of_day`, `timebase.time_of_day_to_minutes`, `timebase.weather_entry_time`.

**Annotation deltas** (six, all on names the snapshot carries as stubs; none is a name removal or a re-type):

| name | snapshot | this build | why |
|---|---|---|---|
| `const.SALT_MAX_AGE_SECONDS` | `Final[Incomplete]` | `Final[int]` | the stub value became the documented constant |
| `const.MAX_REFRESH_DELAY` | `Final[Incomplete]` | `Final[int]` | same |
| `const.JSON_WEB_MIN_FIRMWARE` | `Final[Incomplete]` | `Final[str]` | same |
| `framing.IDENTIFIER_BYTE` | `int` | `Final[int]` | a wire byte must not be reassignable |
| `framing.HEADER_LENGTH` | `int` | `Final[int]` | a frame-layout constant; the integrator should widen the snapshot |
| `timebase.EPOCH_2009_UTC` | `Incomplete` | `Final[datetime]` | §9.2's single epoch, typed once |

## 7. Mutation baseline (mutmut)

**Recipe** (kept here because mutmut 3.8.1 does not run out of the box in this tree):

```bash
# shadow copy of the lane, so the lane tree is never mutated
mkdir /tmp/r3-mut && cp -R src tests docs schema pyproject.toml uv.lock /tmp/r3-mut/
# pyproject [tool.mutmut]:
#   source_paths  = ["src/aioloxone"]                      # the whole package must be copied,
#   only_mutate   = ["*protocol/const.py", … seven patterns] # protocol is restricted by only_mutate
#   do_not_mutate = ["src/aioloxone/transport/*", "src/aioloxone/cli/*"]
#   also_copy     = ["schema/", "docs/spec/vectors"]        # tests load vectors by path
cd /tmp/r3-mut
PYTHONPATH=/tmp/r3-mut/mutants/src PYTEST_ADDOPTS="--no-cov" mutmut run
```

Two adjustments were needed and are worth keeping in the lane's notes: without `also_copy` the vector files are
missing in `mutants/` and every vector test errors; and `--no-cov` keeps `pytest-cov` (in the project `addopts`) from
taking over the tracing that mutmut's test selection relies on. `source_paths = ["src/aioloxone/protocol"]` is a trap:
it copies only that subtree and the child then fails on `import aioloxone.contract`.

**Result** (`mutmut run`, 24–25 mutants/second, ~70 s):

| count | value |
|---|---|
| mutants generated | 1075 |
| **killed** | **1053 (98.0 %)** |
| timeout (mutant makes the decoder non-terminating) | 2 |
| **survived** | **20** |
| untested / skipped | 0 |

The two timeouts are `tables.x_decode_value_records__mutmut_29` and `tables.x_decode_weather_records__mutmut_69`:
each mutates a cursor step so the decode loop never ends — the harness cannot observe a failed assertion, which is
exactly why a hang is a detection, not an escape.

**All 20 survivors are triaged.** Nothing is left as "probably fine".

*7 × `messages.to_contract_events` (`StateValue(value=…, ts=…, confirmed=…)` field substitutions)* —
**BLOCKED-contract-stub-1**: `contract.StateValue.__post_init__` raises `NotImplementedError: lane stub:
implementation absent by design (WP-H.2)`, so the six value-table mapping tests skip. No test in this tree can
construct the object these mutants change. The tests are written and self-skip with that reason; they will run and
kill these mutants the moment WP-H.2 lands.

*7 × `framing`: `self._collected = bytearray()` → `= None`* (`__init__`, `reset`, `_estimated_without_exact`,
`_append_body`, `_complete_text`, `_install` ×2) — **equivalent**: every read of `_collected` is preceded by an
assignment (`_install` sets `bytearray(tail)` for each new header before anything appends), so the reset value is
never observed. Verified by experiment: mutating **all seven at once** leaves the suite green and a header+body still
completes into a `ValueTable`.

*1 × `framing.decode_frame_text`: `"latin-1"` → `"LATIN-1"`* — **equivalent**: Python codec names are
case-insensitive.

*1 × `framing._start_of_message`: `len(frame) > HEADER_LENGTH` → `>=`* — **equivalent**: the `len(frame) ==
HEADER_LENGTH` branch is evaluated first, so the 8-byte case never reaches this test.

*3 × `ll`*: `json.loads(..., strict=None)` (both falsy → identical parse), `_code_value` `raw = None` → `raw = ""`
(both fall through to the same `ll-unparsable` raise), `segments = ["dev", …]` → `["DEV", …]` (every later
comparison lower-cases segment 0 and the returned word is lower-cased) — **equivalent**.

*1 × `timebase.loxone_time_to_2009_epoch`: `tzinfo is None or utcoffset() is None` → `… and …`* — **equivalent**:
a naive value has `tzinfo is None` **and** `utcoffset() is None`, an aware one has neither, so the truth table is
unchanged.

**Hand verification.** mutmut 3.8.1 selects tests per mutant from its own static span map, and that map missed
several lines my suite does cover. I therefore re-checked the reported survivors one at a time against a pristine
copy of the lane source (`/tmp/r3-hand`, one mutation applied at a time, `PYTHONPATH` pointed at it, full
`tests/protocol` run). Of the 14 mutations tried that way, **10 were killed by the suite** — e.g. `from_unix`
returning a naive datetime, `code=0 if code is None else code` → `1`, the negative-count detail, the
`remaining < _TEXT_HEAD.size` boundary, the unknown-carrier class name, both `__parse_envelope` guard operator
flips, `HtmlError(text=None)`, the `nextsalt` word match, and `_DAYTIMER_HEAD.unpack_from(view, offset)` → `0`.
The four that genuinely survived became the tests listed in §9. Two side effects of that work are in the source:
`_command_word` lost a redundant inner `nextsalt` strip (the standalone branch already covered it — behaviour
unchanged, one rule in one place per §10.5), and `test_no_io_imports`' subprocess probe now runs with `-E`.

## 8. `BLOCKED-*` — spec gaps and missing inputs, with what clears each

| id | what is blocked | why | what clears it |
|---|---|---|---|
| **BLOCKED-diag-1** | `ProtocolDiagnostic` lives in `protocol/const.py` | §10.1 defines the diagnostics value, but the lane targets list has no `protocol/diagnostics.py`, and inventing a target is out of lane | the integrator decides the home module; the class is self-contained, so a move is a rename plus import |
| **BLOCKED-argument-error-1** | naive-datetime refusal and the `LLResponse` dialect/value mismatch raise plain `ValueError` | `errors.py` in this tree has **no** `LoxoneArgumentError`, though `docs/provenance/interface/aioloxone/errors.pyi` and `contract-pending.md` CG-G10-8 both name it; inventing a class in `errors.py` is out of lane | land `LoxoneArgumentError(ValueError)` in `errors.py` (WP-H/contract lane) and swap the two raise sites — the tests already assert `ValueError`, so they stay green |
| **BLOCKED-contract-stub-1** | 6 value-table mapping tests skip; 7 mutation survivors | `contract.StateValue.__post_init__` raises `NotImplementedError: lane stub` (WP-H.2) | WP-H.2 lands the real dataclass |
| **BLOCKED-const-1** | `const.TOKEN_REUSE_MIN_SECONDS = 0` | neither `protocol.md` nor `auth.md` in this tree states the reuse window; the value belongs to auth §7.x and the auth lane owns it | the auth lane pins it; the constant is in place for that value |
| **BLOCKED-minutes-1** | a malformed `HH:MM` is reported with reason `minutes-out-of-range` | §9.4 names the out-of-range reason but gives no separate reason for a malformed string, and §10.2 forbids inventing a reason word | a spec decision (add `minutes-not-hhmm`, or accept this) |
| un-named reason | text bytes that are not UTF-8 use reason `text-not-utf8` | §5.2 says the record is refused but names no reason word; the word is only exercised by lane tests | same kind of decision as BLOCKED-minutes-1 — reported, not blocked on hardware |

Hardware questions this build depends on are **already** in `LIVE-CHECKS.md` and are not re-opened here:
**LC-A.3-1** (estimated headers), **LC-A.3-3** (the weather forecast epoch behind `weather_entry_time`),
**LC-F.7-2** (`authwithtoken` echoing under `fenc`). No live check was run, and none was started.

## 9. Non-vacuity proofs

Each line is a change I actually reverted or applied, watched the suite fail, and restored.

* reverting `_DAYTIMER_ENTRY` from `<iiiid` to `<iiiidd` fails the daytimer vector cases (§5.3, 24-byte entry);
* `datetime.fromtimestamp(seconds, UTC)` → `(seconds, None)` fails
  `test_every_datetime_that_leaves_this_module_is_aware_in_utc` (a naive result prints the same clock reading on a
  UTC host, which is why the test pins `utcoffset()`, not the string);
* `code=0 if code is None else code` → `code=1` fails
  `test_a_control_reply_without_a_code_carries_code_zero`;
* `remaining < _TEXT_HEAD.size` → `<=` fails `test_a_record_that_is_exactly_the_header_is_an_empty_text_record`;
* `if count < 0` → `<= 0` and `remaining < _VALUE_RECORD.size` → `<=` fail the truncation detail tests;
* `_truncated("weather", WEATHER_ENTRY_SIZE * -count, 0)` → `0, 0` fails
  `test_a_negative_count_reports_the_bytes_it_asked_for`;
* `unpack_from(view, offset)` → `unpack_from(view, 0)` fails `test_the_second_record_is_read_at_its_own_offset`;
  `remaining = len(view) - offset` → `+ offset` fails
  `test_text_records_leave_the_cursor_after_the_record_they_decoded`;
* `type(message).__name__` → `type(None).__name__` fails `test_an_unmapped_carrier_is_refused_not_dropped`;
* `HtmlError(..., text=None)` fails `test_an_html_page_keeps_its_text`;
* dropping the `nextsalt` envelope strip fails `test_a_nextsalt_envelope_is_stripped_before_the_word_is_taken`;
* removing any raise site's message (`message = None`, or dropping the positional) fails the
  `test_every_raise_carries_a_reason_and_a_readable_message` parametrizations in `test_ll`, `test_framing`,
  `test_tables` and `test_timebase`;
* leaving a stale pending header (`self._pending = None` → `""`) fails
  `test_the_decoder_is_back_at_the_header_after_each_completion`, which feeds a further message after every
  completion and resync path;
* `to_contract_events` and `expected_events` are cross-checked against each other, so a one-sided edit to the §3.6
  mapping fails immediately — that test is the reason the mapping cannot drift in one direction only;
* the zero-copy claim is not prose: `test_bodies_are_unpacked_in_place_from_one_view` replaces every module `Struct`
  with a spy and fails if any unpack receives anything but one `memoryview` over the caller's buffer.

## 10. Out-of-lane observations for the integrator

1. **`scripts/provenance/` is absent from this lane tree**, so `run_gate.sh --blocking --prerewrite 7de6aed` and
   `interface_check.py` — both named in the clean-room rules as part of done — cannot run here, and the
   `provenance-gate` prek hook fails with "No such file or directory". This is the one gate in the definition of
   done that this report cannot mark green; it must run in the integration repository.
2. **The lane repository has no `.gitignore`.** `git check-ignore` reports `__pycache__` not ignored, so
   `git add -A` would commit `src/aioloxone/protocol/__pycache__/`, root `__pycache__/`, `.coverage`,
   `coverage.json`, `.hypothesis/` and `.pytest_cache`. I added only the 13 lane targets plus this report and
   deleted my own artefacts; a `.gitignore` is a repository-level change I did not make.
3. **`LANE.json` is mode `0444`**, which makes `prek run --all-files` abort in `end-of-file-fixer`
   (`Permission denied`). Lane-scoped `prek run <hook> --files …` works and is what §6 records.
4. `tests/corpus/test_a3_framing_tables.py` errors on all 17 cases: `CorpusError: tables-text-alignment:
   meta.json is required`, and `tests/corpus/tables-text-alignment/meta.json` is not in git. Out of lane,
   pre-existing, and it hides the corpus check that would otherwise cross-validate my table decoders.
5. Full-suite failures are pre-existing and unchanged by this work: `tests/test_contract.py` (28, contract stubs),
   `tests/meta/*`, `tests/r3/*` (missing `.github/copilot-instructions.md` and `scripts/provenance/*`),
   `tests/test_package.py`, `tests/test_schema.py`.
6. mypy repo-wide (538 errors) is dominated by other lanes' stubs — `protocol/auth.py`, `protocol/commands.py`,
   `protocol/crypto.py`, `src/aioloxone/testing/server.py` (`Name "Incomplete" is not defined`),
   `src/aioloxone/contract.py:162` (`type X = …` under the py313 target) — and `ruff check .` reports 157 errors,
   all in those stubs. Lane files are clean under both.
7. The venv is Python 3.14 while ruff targets py313 on purpose (see `AGENTS.md`); nothing in the lane uses the
   unparenthesised `except A, B:` form.

## 11. Handoff

* Branch is prepared locally; **nothing was pushed, tagged, published, merged, and no issue or PR was opened or
  commented on** — a human sends it, and the DCO sign-off is the human's.
* The PR text should carry: the 100 vector cases as the behaviour source, the §5/§6/§9/§10 citations above, the
  non-vacuity list in §9, the mutation numbers in §7, and the disclosure that an agent drafted the code with a
  human reviewing every change.
* Before merge, in the integration repository: `PROVENANCE_TARGETS=src/aioloxone/protocol tests/protocol
  scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed` and
  `scripts/provenance/interface_check.py src/aioloxone/protocol`.
* Then: `contract.StateValue` (clears BLOCKED-contract-stub-1 and 7 survivors), `errors.LoxoneArgumentError`
  (clears BLOCKED-argument-error-1), the `tests/corpus/tables-text-alignment` fixture, and the two spec reason-word
  decisions (BLOCKED-minutes-1, `text-not-utf8`).
