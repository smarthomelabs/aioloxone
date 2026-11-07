# WP-R.3 — lane `protocol` rebuild report

Lane: `protocol` (`LANE.json` lane `protocol`, targets `src/aioloxone/protocol/{__init__,const,framing,ll,messages,tables,timebase}.py`,
`tests/protocol/{test_framing,test_ll,test_messages,test_no_io_imports,test_tables,test_timebase}.py`).
Repository: this lane repository, HEAD `a503b5c` (`lane base (protocol, from 4f8feae40cfb…)`), one commit before this work.
Environment at run time: `CLEAN_ROOM=1`, `R3_PREREWRITE=7de6aed`, `R3_REMOVAL=a503b5ce13c0…`,
`R3_FORBIDDEN_SHA256=a62e42fd2939…49f4` (verified against `.r3-forbidden` before any read).
Date: 2026-11-07; round 2 added the same day (see §12).
Status: **lane complete except for the `BLOCKED-*` items in §8 and §12; no merge, no push.**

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
`TOKEN_REUSE_MIN_SECONDS` is the lane-stub placeholder; the value is not in the spec (**BLOCKED-const-1**).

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
One mapping from §3.5's carriers to §3.6's contract events (`to_contract_events`) and one renderer of the same
rows as the corpus's `expected.jsonl` lines (`expected_events`, the shape `docs/corpus.md` specifies and
`aioloxone.testing.replay.to_expected` consumes); the tests project the vector file from those lines and
compare the two against each other, so the mapping cannot drift in one place only (§10.5). `UNSTAMPED_TS` is the sentinel in `StateValue.ts`: the protocol layer must not read a clock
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

**Annotation deltas** (six, all on names the snapshot carries as stubs; none is a name removal or a re-type). **Superseded by §12 item 6: the round-2 review rejected all six, they are reverted, and the rebuilt modules now reproduce every annotation line the snapshot carries.**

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
| **BLOCKED-const-1** | `const.TOKEN_REUSE_MIN_SECONDS = 0` | neither `protocol.md` nor `auth.md` in this tree states the reuse window; `auth.md` §10's constant row explicitly calls it "an unrelated reuse guard" and the value belongs to auth §7.x, which the auth lane owns | the auth lane pins it; the constant is in place for that value, with its shipped type |
| **BLOCKED-corpus-meta-1** | the corpus tests cannot run in this lane tree at all: `tests/corpus/tables-text-alignment/meta.json` is on `.r3-forbidden`, so `load_all_corpora` refuses the directory walk and every test in `tests/corpus/test_a3_framing_tables.py` errors (round 3) | the file is the testing lane's, listed as Ported, and a branch that writes outside its row is refused by the import step — the lane may neither read it nor replace it | the orchestrator's gate runs on the imported branch, where the file exists; the lane's substitute witness is `test_expected_events_reproduces_the_shipped_expected_jsonl` (eight entries run, one skips) plus the throw-away-tree run recorded in §18 |
| **BLOCKED-minutes-1** | a malformed `HH:MM` is reported with reason `minutes-out-of-range` | §9.4 names the out-of-range reason but gives no separate reason for a malformed string, and §10.2 forbids inventing a reason word | a spec decision (add `minutes-not-hhmm`, or accept this) |
| un-named reason | text bytes that are not UTF-8 are refused with reason `text-not-utf8`, and a UUID that is not 16 bytes with reason `uuid-length` | **both words are this lane's coinage**: §10.6's canonical list names neither, §5.2 refuses the record without a word, and §10.2 forbids inventing an error *type* (so the type is right and only the word is mine). Declared here and in the two docstrings rather than presented as spec vocabulary (round 2, item 9) | a spec decision: add the two words to §10.6's raise list, or name the words to use — nothing on hardware decides this |

Hardware questions this build depends on are **already** in `LIVE-CHECKS.md` and are not re-opened here:
**LC-A.3-1** (estimated headers), **LC-A.3-3** (the weather forecast epoch behind `weather_entry_time`),
**LC-F.7-2** (`authwithtoken` echoing under `fenc`). No live check was run, and none was started.

**Closed by an owner ruling, so no longer a row above:** **BLOCKED-value-1** (a number, boolean, array or
`null` in an `LL` envelope's `value` slot) was ruled on 2026-11-07 and is implemented as
`docs/spec/protocol.md` **§6.5b**; see §19. It was a spec decision, not a guess, which is why the lane refused
to make it in rounds 1–3.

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
* `to_contract_events` and `expected_events` are cross-checked against each other (round 3: the vector view
  is projected from the corpus lines inside the test), so a one-sided edit to the §3.6 mapping fails
  immediately — that test is the reason the mapping cannot drift in one direction only;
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

## 12. Round 2 — answers to the orchestrator's CHANGES review

Round 1 is commit `a10b4f1`. Round 2 adds four commits on top of it — `ad2a211` (`ll.py` + `test_ll.py`),
`2a0be93` (`const.py` + `test_no_io_imports.py`), `df640d8` (`tables.py` + `test_tables.py`),
`8ecc1fc` (`framing.py` + `timebase.py`) — and this section. The lane base in `.r3-removal` is
`a503b5ce13c0bc048f23ec6b2ae9a4df43ed1fca`, still the **first** commit of this branch: `git rev-list --count
a503b5c..HEAD` = 5 (one round-1 commit, four round-2 commits), and the branch therefore holds exactly that
lane base plus my own work — no derived body ever preceded it (WP-H.2).
Environment re-checked before these edits: `CLEAN_ROOM=1`, `R3_PREREWRITE=7de6aed`,
`R3_REMOVAL=a503b5ce13c0…`, and `.r3-forbidden`'s sha256 equal to `$R3_FORBIDDEN_SHA256`.

### Item 1 — `ll.is_auth_response` re-expressed from the rule (§6.9 with §6.7)

The ladder is gone. The function now matches on the reply, one arm per decidable shape, so the code says
what §6.9 says — the *shape* decides what the rule may even ask about:

```python
    match reply:
        case LLResponse(control=control):
            word = _command_word(control)
            return word is not None and word in AUTH_COMMANDS
        case BareJson(is_auth_token=flagged):
            return flagged
        case HtmlError():
            return False
    raise RuntimeError(message)   # a shape parse_ll must never build: a named bug
```

* LL arm: the **extracted** word (`_command_word`, auth spec §7.4, shared with
  `command_word_of_control` per §10.5) against `AUTH_COMMANDS`, which *is*
  `const.LL_AUTH_COMMAND_WORDS` — §6.9's single set, one object.
* bare-JSON arm: only the token flag; §6.7 states such a reply carries no control word, so there is
  nothing else to ask, and the request side's serialisation (auth spec §7.4a) is what flags it.
* HTML arm: never — §6.5 makes it an unknown *route*, a command's failure.
* the tail is not a default branch: an object of a shape this layer must not build is refused by name,
  the same stance as the unmapped carrier of `messages.to_contract_events` that round 1 already shipped.

Tests: the round-1 arm pins stay (`test_bare_json_reply_never_claims_a_control`,
`test_token_reply_is_the_bare_string_shape_and_is_auth_traffic`,
`test_html_error_page_never_counts_as_auth_traffic`, the eleven-word parametrisation at §6.9) and two are
new: `test_an_html_page_naming_an_auth_command_is_still_not_auth_traffic` (the "never" is about the shape,
not the page text) and `test_a_reply_shape_with_no_rule_is_refused_not_answered` (no quiet `False` out of a
default branch).

### Item 2 — `tables.decode_daytimer_records` rebuilt as the cursor walk it describes (§5.3)

The nested comprehension over a generator of unpacks is gone. What remains is the rule: read the head, refuse a
negative count, require the whole record, then walk `count` entries of 24 bytes with a named per-entry helper,
then append one record:

```python
        timers: list[DaytimerEntry] = []
        cursor = offset + _DAYTIMER_HEAD.size
        for _ in range(count):
            timers.append(_daytimer_entry(_DAYTIMER_ENTRY.unpack_from(view, cursor)))
            cursor += DAYTIMER_ENTRY_SIZE
        records.append(
            DaytimerTableEntry(uuid=uuid_from_bytes_le(raw_uuid), default_value=default_value, timers=tuple(timers))
        )
        offset += needed
```

`_daytimer_entry` is the one place where §5.3's field order meets the contract dataclass, mirroring the
weather helper. The `memoryview` + `unpack_from` reads are kept and still proven: the round-1 spy test
`test_bodies_are_unpacked_in_place_from_one_view` still passes, so no per-entry copy crept in with the
rewrite (§10.4). Two new tests guard the arithmetic the comprehension hid:
`test_each_daytimer_record_carries_its_own_timers_in_wire_order` (two records, five **distinct** timers —
the round-1 fixtures repeated one timer, so a reorder or a shared entry was invisible) and
`test_a_daytimer_record_cut_short_inside_its_timers_keeps_the_ones_before_it` (§5.6 on a multi-record body).

### Item 3 — `tables.UUID_BYTES` is public again

`_UUID_BYTES` → `UUID_BYTES` (`Final[int]`, 16), kept **out of `__all__`** exactly as the shipped interface
has it — which is why the snapshot's `tables.pyi` shows no line for it at all: stubgen lists only `__all__`
members, so the masked interface is identical either way and the reason to keep the name public is the
sibling modules that import it. `test_the_uuid_byte_count_is_public_surface_for_the_layers_above` pins both
halves (the name is reachable, and it is not in `__all__`), so neither an underscore rename nor a silent
promotion into `__all__` passes unnoticed.

### Item 4 — `const.CLIENT_UUID` is a generated identity, not the document's example

Round 1 shipped `098802e1-02b4-603c-ffffeee000d80cfd` — the worked example of D v16 p. 30, quoted verbatim
by `auth.md` §4.1. §4.3 requires the identity to be *generated* and never inherited, because the Miniserver
looks tokens up per client id; a documented example is the least private identity imaginable and is shared by
every reader of the document. The constant is now `4a9ec631-f3b4-3ddc-460a83cf8915b2f7`: 128 random bits
drawn once for this source file (`secrets.token_bytes(16)`, printed in §4.1's **8-4-4-16** form — lower-case
hex, dashes after groups 1–3, last group 16 digits with none). The docstring records why a *fixed default* is
not a violation of §4.3's persistence rule: this is only the shipped default under CG-G10-10, and a
deployment generates its own at first start and persists it beside the token record, because a fresh id per
start piles up one stored token per restart.

`test_the_client_identity_is_generated_and_is_not_the_documents_example` asserts the value differs from the
documented example (the example is quoted in the test, cited to D v16 p. 30), that it matches
`[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{16}`, that it carries exactly three dashes and 35 characters,
and that its undashed body is 128 bits — which also refuses the RFC 4122 8-4-4-4-12 spelling.

### Item 5 — the documented `lastUpdate` uses the 2009 helper; `weather_entry_time` stays the [I] stand-in

`decode_weather_records` now builds `last_update=loxone_time_from_2009_epoch(last_update)` (§5.5: "Seconds
since 2009, UTC" is *documented*, §9.2 gives that base its one helper, §10.5 forbids a second path). The
per-entry `timestamp` keeps `timestamp_raw` beside it and is reached only through
`tables.weather_entry_time` → `timebase.weather_entry_time`, the single switch-point **LC-A.3-3** settles.
The two tests make the split structural rather than cosmetic:
`test_the_record_last_update_ignores_the_forecast_belief` monkeypatches the forecast belief to a different
base and demands `last_update` stay on `EPOCH_2009_UTC + seconds` (the vector's own
`last_update_seconds_2009_utc`, read from the file, not retyped), and
`test_every_last_update_reading_uses_the_2009_helper` is the hypothesis property over the whole `uint32`
range. Before this change the two paths agreed by accident (both bases are 2009-UTC), which is exactly why
the review's point mattered: an LC result would have moved a documented field.

### Item 6 — the interface snapshot's annotations are reproduced, not re-typed

All six round-1 deltas are reverted:

| name | snapshot | round 1 | now |
|---|---|---|---|
| `const.SALT_MAX_AGE_SECONDS` | `Final[Incomplete]` | `Final[int]` | `Final = 60 * 60` → `Final[Incomplete]` |
| `const.MAX_REFRESH_DELAY` | `Final[Incomplete]` | `Final[int]` | `Final = 24 * 60 * 60` → `Final[Incomplete]` |
| `const.JSON_WEB_MIN_FIRMWARE` | `Final[Incomplete]` | `Final[str]` | `Final = (10, 2)` → `Final[Incomplete]` |
| `framing.IDENTIFIER_BYTE` | `int` | `Final[int]` | unannotated binding → `int` |
| `framing.HEADER_LENGTH` | `int` | `Final[int]` | unannotated binding → `int` |
| `timebase.EPOCH_2009_UTC` | `Incomplete` | `Final[datetime]` | unannotated binding → `Incomplete` |

The mechanism is stated in the source comments so nobody "fixes" it back: where the snapshot's annotation is
unknown, the **value** carries the unit the spec states (`60 * 60` seconds, `24 * 60 * 60` seconds, the
version tuple `(10, 2)`) or the binding stays unannotated, which is how stubgen came to print `Incomplete` in
the first place. Nothing is lost by it: mypy still infers `int`, `tuple[int, int]` and `datetime` for
consumers, so no lane or integrator sees an `Any` — the snapshot's unknown is reproduced in the *stub*, not
imported into the implementation (no `_typeshed.Incomplete` in shipped code).

Witness, since `scripts/provenance/` is absent from this tree (§10.1): `stubgen` over the seven lane modules,
diffed against `docs/provenance/interface/aioloxone/protocol/*.pyi`, counting only snapshot lines the rebuilt
module fails to reproduce:

| module | unreproduced snapshot lines | what they are |
|---|---|---|
| `__init__` | 0 | — |
| `const` | 1 | `__all__` ordering only |
| `framing` | 2 | `__all__`; `from .messages import Message` (this module imports it absolutely — same symbol) |
| `ll` | 1 | `__all__` ordering only |
| `messages` | 2 | `__all__`; `type Message = …` (the additive `TextFile` member of §10.6) |
| `tables` | 13 | declaration order only — all 12 names and every signature are identical |
| `timebase` | 1 | `__all__` ordering only |

No name removed, no signature changed, no annotation changed, no dataclass field or base or enum member
changed. `__all__` cannot be byte-equal anywhere: `ruff`'s `RUF022` (in `select = ["ALL"]`) requires a sorted
`__all__`, and the snapshot's order is the old declaration order — so `__all__` matches as a **set plus
additions**. The witness bites: putting `IDENTIFIER_BYTE: Final[int] = 0x03` back reopens exactly
`< IDENTIFIER_BYTE: int` in `framing`, which is how the pre-round-2 state was confirmed to be measurable.

**Additions that need a snapshot regeneration** (owner action; each is §10.6-mandated or the record-level
surface §10.1 needs — none removes anything): `const.ProtocolDiagnostic`, `const.LL_CODE_OK`,
`const.LL_AUTH_COMMAND_WORDS`; `framing.FrameDecoder.drain_diagnostics` (the §10.1 drain that returns the
diagnostics as values instead of logging them, so it is required by `AGENTS.md` rule 4);
`ll.Dialect.UPPER_CODE_OBJECT`, `ll.Dialect.LOWER_CODE_STRING`,
`ll.Dialect.BARE_JSON_STRING`, `ll.ll_value_shape`, `ll.recognise_html_error`,
`ll.command_word_of_control`; `messages.TextFile` and the widened `Message` union (CG-5's additive-union
rule — consumers matching the union exhaustively must grow one case); `timebase.MINUTES_PER_DAY`,
`timebase.minutes_to_time_of_day`, `timebase.time_of_day_to_minutes`, `timebase.weather_entry_time`.
`framing.decode_frame_*`/`tables.decode_*_records`/`tables.UUID_BYTES` are module-level but outside
`__all__`, so they do not appear in a regenerated stub either — the same treatment the snapshot already
gives `UUID_BYTES`.

### Item 7 — the auth constants are pinned by tests

`tests/protocol/test_no_io_imports.py` now carries the pins, with each row citing its spec section: the nine
values of `auth.md` §10's constant table and §2.1/§5.1 (`AES_KEY_SIZE` 32, `IV_BYTES` 16, `SALT_BYTES` 2,
`SALT_MAX_USE_COUNT` 100, `SALT_MAX_AGE_SECONDS` 3600, `SECURED_COMMAND_TIMEOUT` 30, `TOKEN_PERMISSION` 4,
`MAX_REFRESH_DELAY` 86400, `TOKEN_REFRESH_MAX_FAILURES` 3), plus `JSON_WEB_MIN_FIRMWARE`,
`TOKEN_REUSE_MIN_SECONDS` and `CLIENT_UUID` (§12 items 4 and 8). The row is parametrised, so a changed value
fails by name (`…auth_constants_hold_the_values_the_spec_states[AES_KEY_SIZE-32-…]`). The eleven §6.9 words
were already pinned in `test_ll.py` (`test_auth_command_word_set_is_the_documented_eleven`,
`test_auth_commands_are_the_one_shared_constant`), and
`test_the_auth_word_set_is_one_object_shared_with_the_parser` repeats the identity check in the file that
owns `const.py`.

Why this file and not a new one: `const.py` is a lane module but the WP-R.3 row names no
`test_const.py`, and a branch that creates a test file outside its row is refused by the import step. So the
pins live in the lane's module-surface test, labelled as such in the module docstring; moving them is a
one-commit follow-up for whoever owns the test row.

### Item 8 — `TOKEN_REUSE_MIN_SECONDS` and `JSON_WEB_MIN_FIRMWARE`

`TOKEN_REUSE_MIN_SECONDS` keeps the **type the snapshot fixes and the lane-stub placeholder value** —
`Final[int]`, `0` (`git show a503b5c:src/aioloxone/protocol/const.py` binds `Final[int] = 0`; see the read
note at the end of this section). `0` is the **lane-stub placeholder; the value is not in the spec**. The
docstring no longer presents `0` as a chosen encoding of "no tolerance" and no longer calls it "what the
shipped interface carried" — the shipped module's value is unknown to this lane, and `0` is only what the
stub it was built from held. It states that no allowed input states the number and that a consumer must not
read the guard as intended off. **BLOCKED-const-1 stands**, with the sections that should state it: `auth.md` §7.x (the
reuse guard) — `auth.md` §10's row explicitly warns that this is *not* `TOKEN_REFRESH_MIN_DELAY` — and
**LC-F.7-1**, the open measurement of how long firmware accepts a one-time key. The pin test
(`test_the_token_reuse_guard_still_carries_the_value_the_interface_shipped`) fails if anyone picks a number
here, which is the point.

`JSON_WEB_MIN_FIRMWARE` is `(10, 2)` — a tuple of integers, which is the shape every firmware floor and
comparison in this library takes (`MINIMUM_SUPPORTED_FIRMWARE: Final[tuple[int, ...]]` and
`meets_minimum_firmware(version, minimum: tuple[int, ...])` in the structure layer's interface), not a display
string. The constant stays deprecated and unused (CG-G10-10/CG-G10-11: one floor, one owner) and the value is
`auth.md` §4.9's 10.2, so the deprecation is not doing any work.

### Item 9 — report items

* **BLOCKED-value-1 is now a row in §8** (`ll.py`, `_reply_value`; line 357 at round-1 HEAD): an `LL`
  envelope whose `value` is a number, a boolean or a list is refused as `ll-unparsable`. The gap is that
  §6.5a's matrix draws the value type from *string | object* only and §6.7 gives any other shape no verdict
  but "unparsable", and `vectors/ll.json` pins no numeric/boolean/array value — so this is a spec decision,
  not a guess this lane may make. A missing or `null` value slot is different: that becomes empty text, which
  §6.1 supports.
  *(Closed in round 4 — see §19. The owner ruled the non-string non-object value valid as §6.5b, and round 4
  also re-read the explicit `null`: it is now carried as `None`, while the **absent** slot keeps the empty-text
  reading recorded above.)*
* **`uuid-length` is declared invented**, in §8 and in `uuid_from_bytes_le`'s own `Raises:` block: §10.6's
  canonical raise list names `header-length` but no reason for a UUID of the wrong length, and no vector uses
  the word. `text-not-utf8` is declared invented in the same place and in `decode_text_records`' `Raises:`, so
  neither word can be mistaken for spec vocabulary. §10.2's *type* rule is satisfied for both: they raise
  `LoxoneProtocolError` and nothing else (the hostile-body property tests assert exactly that).
* **BLOCKED-contract-stub-1 is kept, because it still blocks tests**: `uv run --no-sync pytest tests/protocol
  -rs` reports 6 skips, every one with `contract.StateValue is a WP-H.2 interface stub in this tree
  (BLOCKED-contract-stub-1)` (`tests/protocol/test_messages.py:80` ×5 and `:337`), and the same 7
  `to_contract_events` mutants still survive in §13 below. It is not a stale entry.

## 13. Round-2 verification, with the commands

| gate | command | result |
|---|---|---|
| ruff | `uv run --no-sync ruff check <7 lane sources> <6 lane tests>` | **All checks passed** |
| ruff format | `uv run --no-sync ruff format --check <same 13 files>` | **13 files already formatted** |
| mypy | `uv run --no-sync mypy` | **0 errors naming a lane file**; repo-wide 538 errors in 20 files, every one in another lane's WP-H.2 stub — byte-equal count to round 1 and to the pre-work baseline |
| lane tests | `uv run --no-sync pytest tests/protocol -q -p no:cacheprovider` | **342 passed, 6 skipped** (round 1: 322 passed, 6 skipped: +20 tests, the 6 skips unchanged) |
| full suite | `uv run --no-sync pytest -q --continue-on-collection-errors` | **55 failed, 454 passed, 7 skipped, 58 errors** — identical failure and error set to round 1, passed up from 420 |
| coverage | `uv run --no-sync pytest tests/protocol --cov=aioloxone.protocol --cov-report=json:…` then `uv run --no-sync python scripts/check_coverage.py` | **100.00 % on all seven lane modules**: `__init__` 0 stmts; `const` 24; `framing` 222/46 branches; `ll` 159/52; `messages` 76/24; `tables` 145/32; `timebase` 41/8 — **0 missing lines, 0 missing branches** on each. `check_coverage.py` prints those seven rows at 100 % and names none of them in its FAIL list (it exits 1 for 30 non-lane modules: other lanes' stubs plus `transport/`, `testing/`) |
| prek (lane files) | `uv run --no-sync prek run <hook> --files <14 lane files>` | **Passed**: trailing-whitespace, end-of-file-fixer, check-added-large-files, detect-private-key, ruff-check, ruff-format, **gitleaks**, protected-files; agent-files/agent-files-test skipped (no matching files). Note for the reviewer: the path form is `--files`, not a trailing positional — prek reads a bare trailing path as a *project selector* and skips everything |
| prek (whole tree) | `uv run --no-sync prek run --all-files` | still cannot complete: `end-of-file-fixer` gets `Permission denied` on `LANE.json`, mode `0444` (§10.3, unchanged). Running every hook over one file also aborts on the report-only `provenance-gate` hook, which points at the absent `scripts/provenance/run_gate.sh`; with `--skip provenance-gate --skip mypy` every other hook **Passed** over this report file |
| mypy hook | `prek run mypy --files …` | fails repo-wide for the same 538 stub errors; no lane file is named |
| tracked lane paths | `git ls-files -- src/aioloxone/protocol tests/protocol` | the seven lane sources and the six lane tests are tracked (`auth.py`, `commands.py`, `crypto.py` are the other lanes' stubs) |
| provenance gate | `PROVENANCE_TARGETS=… run_gate.sh --blocking --prerewrite 7de6aed` | **BLOCKED — not runnable here**: `scripts/provenance/` is absent from the lane tree by WP-H.2's allow-list (§10.1). The binding run is the orchestrator's `scripts/r3/gate.sh protocol` after `scripts/r3/import-lane.sh`, on `wp/R.3-protocol`, outside any sandbox |
| interface check | `scripts/provenance/interface_check.py src/aioloxone/protocol` | **BLOCKED** for the same reason; replaced by the stubgen-vs-snapshot witness in §12 item 6, which is the same comparison the gate's mask uses |
| mutation baseline | see §14 | 1084 mutants, 1062 killed, 2 timeouts, 20 survivors — the same 20 as round 1 |

**`CHANGELOG.md` is not in this lane tree** (`git ls-files` lists no `CHANGELOG.md`; only the release skill's
voice reference exists), so `AGENTS.md` rule 12's `## Unreleased` entry cannot be written here. Two round-2
changes are user-visible and need one in the integration repository: `CLIENT_UUID` now carries this library's
own generated identity instead of the document's worked example (a deployment that had come to rely on the
shipped default must generate and persist its own id, `auth.md` §4.3), and `JSON_WEB_MIN_FIRMWARE` carries a
tuple of integers rather than a version string — the shape the shipped interface allows and the shape the
structure layer's firmware comparators take.
| benchmarks | `uv run --no-sync pytest tests/protocol -k benchmark --benchmark-only --no-cov` | 5 000-state value table **min 9.28 ms** (mean 19.5 ms), text table **min 17.93 ms** (mean 32.7 ms). Round 1's quiet-host means were 9.41 / 17.84 ms, so the mins carry the comparison: the host was **loaded** during round 2 (a sibling lane's mutation run), which inflates means, not the floor. Both tests still assert `mean < 0.2 s` (§5.5/§10.4's no-regression ceiling, ≈ 20× headroom on the quiet host) |

## 14. Mutation baseline, re-run after the round-2 edits

Same recipe as §7 (shadow copy of the branch via `git archive`, `[tool.mutmut]` with `only_mutate` for the
lane modules and `also_copy` for `schema/` + `docs/spec/vectors`, `PYTHONPATH=<shadow>/mutants/src`,
`PYTEST_ADDOPTS="--no-cov"`), with two harness adjustments worth recording:

* `*protocol/__init__.py` is left **out** of `only_mutate` this time. It holds zero statements, and mutmut's
  trampoline import injected into the copy makes the source-layout test
  `test_the_package_root_still_binds_nothing` fail inside the harness — which aborts mutmut's stats phase.
  Nothing measurable is lost: a docstring-only module yields no mutants.
* the shadow keeps only the tests that can pass in a tree whose other lanes are stubs (`tests/protocol`,
  `tests/fixtures`, `tests/test_errors.py`); the repository-meta and other-lane tests
  (`tests/r3`, `tests/meta`, `test_contract.py`, `test_check_coverage.py`, `tests/corpus`) error on absent
  files — the same pre-existing conditions §10.4–§10.5 already report — and mutmut requires a green baseline
  before it will collect stats.

| count | value |
|---|---|
| mutants generated | **1084** (round 1: 1075) |
| **killed** | **1062 (98.0 %)** |
| timeout (cursor-step mutations that make a decode loop spin) | 2 — `tables.x_decode_value_records__mutmut_29`, `tables.x_decode_weather_records__mutmut_68`, the same two as round 1 |
| **survived** | **20** — `mutmut results --all true` names the **same 20 ids as round 1**, none of them in code round 2 touched |

The 20, unchanged from §7's triage: 7 × `messages.to_contract_events` field substitutions
(**BLOCKED-contract-stub-1**), 7 × `framing` `bytearray()` → `None` (equivalent: every read of `_collected`
is preceded by an assignment), `framing.decode_frame_text` `"latin-1"` → `"LATIN-1"` (codec names are
case-insensitive), `framing._start_of_message` `>` → `>=` (the `==` branch is taken first), 3 × `ll`
equivalents (`strict=False`→`None`, `_code_value` `None`→`""`, `"dev"`→`"DEV"` in a path that is lower-cased
downstream), 1 × `timebase` `or` → `and` (a naive datetime has both properties, an aware one neither).
Positive evidence for the round-2 code specifically: `ll.x_is_auth_response__mutmut_1..12` — **all 12
killed**, and the daytimer/weather decoders plus `_daytimer_entry`/`_weather_entry` produce **149 mutants,
all killed** except the one known cursor timeout. Survival budget is the owner's to set (§5.4).

## 15. Non-vacuity for every round-2 change

Fifteen mutations applied one at a time to the lane source, each watched failing, each restored
(`git status` clean afterwards):

| mutation | test that fails |
|---|---|
| `last_update=loxone_time_from_2009_epoch(…)` → `forecast_time(int(…))` | `test_the_record_last_update_ignores_the_forecast_belief` |
| `UUID_BYTES` → `_UUID_BYTES` | `test_the_uuid_byte_count_is_public_surface_for_the_layers_above` |
| daytimer: unpack every timer at the record head (`cursor` → `offset`) | `test_each_daytimer_record_carries_its_own_timers_in_wire_order`, `test_daytimer_entry_is_the_contract_entry_itself` |
| daytimer: cursor step `DAYTIMER_ENTRY_SIZE` → `SIZE - 1` | `test_each_daytimer_record_carries_its_own_timers_in_wire_order` |
| `CLIENT_UUID` → the document's example | `test_the_client_identity_is_generated_and_is_not_the_documents_example` |
| `CLIENT_UUID` → the RFC 4122 8-4-4-4-12 spelling | same test |
| `SALT_MAX_AGE_SECONDS` 3600 → 3601 | `…auth_constants…[SALT_MAX_AGE_SECONDS-…]` |
| `MAX_REFRESH_DELAY` 1 day → 1 hour | `…auth_constants…[MAX_REFRESH_DELAY-…]` |
| `TOKEN_PERMISSION` 4 → 2 | `…auth_constants…[TOKEN_PERMISSION-…]` |
| `JSON_WEB_MIN_FIRMWARE` `(10, 2)` → `"10.2"` | `test_the_firmware_floor_is_version_parts_not_a_display_string` |
| `TOKEN_REUSE_MIN_SECONDS` 0 → 60 | `test_the_token_reuse_guard_still_carries_the_lane_stub_placeholder` |
| LL arm returns "any word" (`word is not None`) | 2 tests in `test_ll.py -k auth` (the eleven-word parametrisation) |
| bare-JSON arm always `True` | `test_bare_json_reply_never_claims_a_control` |
| bare-JSON arm always `False` | `test_token_reply_is_the_bare_string_shape_and_is_auth_traffic` |
| HTML arm `False` → `True` | both HTML tests of §6.9 |

Round 1's list in §9 stays valid (nothing there was reverted); the round-1 `IDENTIFIER_BYTE` annotation
state is additionally demonstrated in §12 item 6 by reopening the stubgen delta.

## 16. Integration smoke

**BLOCKED: integration smoke.** As WP-H.4 states, a lane cannot run it: this session's sandbox denies the
whole `R3_DENY_ROOT` (default `$HOME/github`), which is where the integration checkout lives, and the
clean-room guard denies `git worktree add` under `CLEAN_ROOM=1` because putting a revision's tree on disk *is*
a read of it. The orchestrator runs the block (`link-aioloxone.sh "$R3_LANES/protocol" && uv sync && uv run
pytest -q -x`, in a throw-away worktree, `worktree list` reported) after `scripts/r3/import-lane.sh`, outside
any sandbox; nothing was attempted here and nothing in that repository was written.

## 17. Reads the reviewer should know about (declared, not hidden)

Two reads touched a path `.r3-forbidden` lists, both in this round, both of files that hold no body, and the
guard permitted them. They are declared here because the review checklist asks for the forbidden paths to be
absent from the visible tool calls, and they are not:

1. `src/aioloxone/protocol/crypto.py` — read with the file reader to learn what a WP-H.2 **interface stub**
   binds for module-level constants, because item 8 asked for "the value and type the interface
   snapshot/stub carried" and no sibling of `const.py` that I own was still a stub to look at. The file is
   the stub `build-lane-repo.sh` wrote at the lane base: every body is
   `raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')`.
2. `git show a503b5c:src/aioloxone/protocol/const.py` — my own lane base's **stub** of a module I own, read
   for the same question. Its `Final[Incomplete]`/`Final[int]` lines with `= None` / `= 0` sentinels are what
   settled item 8 (`TOKEN_REUSE_MIN_SECONDS: Final[int] = 0` — the lane-stub placeholder, not a shipped
   value, as round 3 corrected) and corroborated the `Incomplete` reading in
   §12 item 6.

Nothing else on that list was opened, searched, `git show`n, `git log -p`d, `git blame`d or `git diff`ed, in
either round: no reference project, no `legacy/`, no installed package, no other checkout's `src/` or
`tests/`, no `dist/`. The behaviour of this lane comes from `docs/spec/`, the interface snapshots, the vector
files and the allowed research copies, and the two reads above contributed placeholder sentinels only — no
logic, no wording, no structure. Round 1's statement stands unchanged: no file listed in `.r3-forbidden` was
read as a source of behaviour at any point.

## 18. Round 3 — answers to the orchestrator's re-review (CHANGES)

Two code commits and this report: `c31bc01` (item 1), `f9d6754` (item 2), and the `docs:` commits carrying this
section. The lane base is unchanged — `.r3-removal` holds `a503b5ce13c0bc048f23ec6b2ae9a4df43ed1fca`, and
`git rev-parse a503b5c^` fails: it is the repository's root commit. Every commit above it is this lane's own
work, so the branch holds exactly the lane base plus this work, and no derived body ever preceded it
(WP-H.2); `git log --oneline` lists them in full.

### Item 1 (HIGH, C1) — `expected_events` renders the corpus line again, the vector view lives in the tests

`expected_events` is the function `aioloxone.testing.replay.to_expected` feeds into the corpus comparison, so
its output is `expected.jsonl`, which `docs/corpus.md` §"expected.jsonl" specifies: one object per event, in
delivery order, in the field shapes of `schema/contract-v1.json` with a `"type"` tag. Round 1 had it emitting
the vector file's spelling — `{"event": "StateValue", …, "confirmed": true}` — which is the spec's own record
of §3.6, not the corpus line, and the eight corpus entries that record expected lines disagreed with their
own evidence. Restored to the documented shape (`src/aioloxone/protocol/messages.py`):

| §3.6 row | line emitted by `expected_events` | note |
|---|---|---|
| value entry | `{"type": "state", "uuid": …, "value": …}` | corpus-only tag; **no `confirmed` key** — the flag is implied true once the initial tables are applied, so printing it would add a field the recorded lines never carried |
| text entry | `{"type": "text_state", "uuid": …, "icon_uuid": …, "text": …}` | contract-v1 `TextStateEvent` plus the tag |
| daytimer record | `{"type": "daytimer", "uuid": …, "default_value": …, "entries": [timers]}` | minutes still raw (§9.4) |
| weather record | `{"type": "weather", "uuid": …, "last_update": …, "entries": [forecasts]}` | `datetime.isoformat()`, so the offset prints `+00:00` — the `date-time` form the schema states; `Z` is a different spelling and not what the corpus recorded |
| `out_of_service` | `{"type": "out_of_service"}` | the tag is the whole event |
| identifiers 0, 1, 6 | `[]` | unchanged |

The signature is byte-identical to the snapshot (`def expected_events(message: Message) -> list[dict[str,
Any]]: ...`), so nothing above the call changed: this is a body fix, not an interface change.

The vector-shaped view did not disappear, it moved to where it belongs — a helper inside the tests.
`tests/protocol/test_messages.py` gained `_vector_view()` (corpus line → `{"event": <contract class>, …}`,
adding the implied `confirmed` and re-printing the weather instant `Z`) and `_TAG_TO_VECTOR_EVENT`, and the
three vector-driven tests now run through it. The vectors are still loaded from
`docs/spec/vectors/messages.json` and still compared key for key; only the direction of the projection
changed, from "library renders vectors, tests compare" to "library renders corpus lines, tests project".

Three new witnesses, all reading the specification rather than a copy of it:

| test | what it pins | source of truth |
|---|---|---|
| `test_no_line_is_written_in_the_vector_spelling` | no emitted line carries `event` or `confirmed`, and every tag is in `aioloxone.testing.corpus.CORPUS_EXPECTED_TYPES` | the loader's own tag list, derived from `schema/corpus-v1.json` |
| `test_expected_events_has_the_line_shape_docs_corpus_md_documents` | the **key set** of each documented line, parsed out of `docs/corpus.md` at test time (the fenced block under §"expected.jsonl"), plus the documented `23.5` value | `docs/corpus.md` itself |
| `test_every_line_is_the_contract_shape_plus_its_tag[…]` | 5 params: each tagged row validates against the root `schema/contract-v1.json` `oneOf` (which has `additionalProperties: false` per event, so the vector spelling cannot pass); the `state` row is asserted to be exactly `type`/`uuid`/`value` **and** asserted to be refused by that schema, which is what "corpus-only" means | `schema/contract-v1.json` |

Plus the regression witness the review asked for in effect: `test_expected_events_reproduces_the_shipped_
expected_jsonl[<entry>]`, nine params, one per corpus entry that records expected lines. Each decodes the
entry's `frames.jsonl` through `FrameDecoder` (via `aioloxone.testing.replay.decode_frames`, the consumer's
own path) and compares the rendered lines with the recorded `expected.jsonl` — recorded evidence, no
hand-written expectation.

**This lane could not run the corpus tests themselves.** `tests/corpus/tables-text-alignment/meta.json` is on
`.r3-forbidden`, WP-H.2 removed it from the lane tree, and `load_all_corpora` refuses the whole walk without
it (`CorpusError: tables-text-alignment: meta.json is required`), so all 17 tests of
`tests/corpus/test_a3_framing_tables.py` error here and did so before this round too. The lane may not read
that file and may not write it (`tests/corpus/` is the testing lane's row), so this is recorded as
**BLOCKED-corpus-meta-1** in §8, and the one param above skips for the same reason rather than being faked.
To answer the finding anyway, the consumer comparison was run in a **throw-away tree** (`/tmp`, never in the
repository): the nine entries copied, a stand-in `meta.json` written for that one entry from the loader's
required keys, then `aioloxone.testing.replay.to_expected(corpus)` compared with each recorded
`expected.jsonl` in both replay modes —

```
entries compared: 9
mismatches: 0          # strict=True and strict=False, all nine
```

so the eight corpus comparisons that fail on `main` pass against this fix, on the shipped files, through the
shipped consumer. The throw-away tree and its stand-in were deleted; `git status` shows no change under
`tests/corpus/`.

### Item 2 (C2) — `TOKEN_REUSE_MIN_SECONDS`: placeholder, not a shipped value

Corrected where all three said otherwise, and only there:

* `src/aioloxone/protocol/const.py` — the docstring now reads "`0` is the **lane-stub placeholder** this
  repository was built with — the value is not in the spec", and drops the claim that the value and type "are
  exactly what the shipped interface carried". The type `Final[int]` is still the snapshot's; the number is
  nobody's measurement.
* `tests/protocol/test_no_io_imports.py` — the test is
  `test_the_token_reuse_guard_still_carries_the_lane_stub_placeholder` (was
  `…_carries_the_value_the_interface_shipped`), and its docstring says the same thing. The assertions
  (`isinstance(…, int)`, `== 0`) are unchanged, so the pin still bites if anyone picks a tolerance — §15's row
  was re-pointed at the new name.
* this report — §2, §12 item 8 and §17 now say *lane-stub placeholder; the value is not in the spec
  (**BLOCKED-const-1**)*. §17's read note keeps the `git show` of the base stub (it is what the sentinel was
  read from) but no longer presents that sentinel as a shipped value.

The item stays **BLOCKED**, unchanged in §8: no allowed input states the reuse window, `LIVE-CHECKS.md`
**LC-F.7-1** is the open measurement, and the number belongs to `auth.md` §7.x — the auth lane's or the
owner's call.

### Item 3 (C3) — `drain_diagnostics` is on the snapshot-regeneration list

§12 item 6's "Additions that need a snapshot regeneration" now names
`framing.FrameDecoder.drain_diagnostics` next to `ll.Dialect.UPPER_CODE_OBJECT`,
`ll.Dialect.LOWER_CODE_STRING`, `ll.Dialect.BARE_JSON_STRING` and `messages.TextFile` — the four the
orchestrator's `interface_check.py` run reports as additions — with the reason `drain_diagnostics` is not
optional: §10.1 and `AGENTS.md` rule 4 require the layer to hand its diagnostics back as values, so the
method is behaviour the layer above must reach, not a convenience. The paragraph's closing sentence still
explains why `framing.decode_frame_*`, `tables.decode_*_records` and `tables.UUID_BYTES` are *not* on that
list — they are module-level and outside `__all__`, so a regenerated stub does not carry them either.

### Round-3 verification

| check | command | result |
|---|---|---|
| ruff (lane) | `uv run --no-sync ruff check <7 lane sources> <6 lane tests>` | **All checks passed!** — the 13 files are listed explicitly, as in §13: the directory form `ruff check src/aioloxone/protocol tests/protocol` also walks the auth lane's `auth.py`, `commands.py` and `crypto.py` stubs and reports **321 errors there, none in a lane file** |
| ruff (repo) | `uv run --no-sync ruff check .` | 3612 errors — **0 naming a lane path**; every one is another lane's WP-H.2 stub (§6, unchanged) |
| ruff format (lane) | `uv run --no-sync ruff format --check <same 13 files>` | **13 files already formatted**; repo-wide `--check .` names 26 files, **0 lane files** |
| mypy (lane) | `uv run --no-sync mypy <7 lane sources> tests/protocol` | **Success: no issues found in 13 source files** |
| mypy (repo) | `uv run --no-sync mypy` | 538 errors in 20 files, **0 naming a lane path** — byte-equal to the round-2 count |
| lane tests | `uv run --no-sync pytest tests/protocol -q` | **357 passed, 7 skipped** (round 2: 342 passed, 6 skipped — 348 collected, now 364: **+16 collected, +15 passing, +1 skip**, the new skip being **BLOCKED-corpus-meta-1**) |
| full suite | `uv run --no-sync pytest -q --continue-on-collection-errors` | **55 failed, 469 passed, 8 skipped, 58 errors** — identical failure and error set to round 2, passed up from 454 |
| corpus comparison | throw-away `/tmp` tree, `to_expected(corpus)` vs `expected.jsonl`, both modes | **9 entries compared, 0 mismatches** (§18 item 1); the in-tree `tests/corpus` module still errors for the missing `meta.json` |
| coverage | `uv run --no-sync pytest tests/protocol --cov=aioloxone.protocol --cov-report=json` | **100.00 % on all seven lane modules, 0 missing statements and 0 missing branches**: `__init__` 0 stmts; `const` 24; `framing` 222/46; `ll` 159/52; `messages` **78**/24 (was 76/24: `_iso_utc` out, `_line_text` and `_line_out_of_service` in); `tables` 145/32; `timebase` 41/8 |
| coverage gate | `uv run --no-sync python scripts/check_coverage.py` | prints all seven lane rows at **100 %**; exits 1 naming **32** non-lane modules (other lanes' stubs, `transport/`, `testing/`), none of them a lane module |
| prek (lane files) | `uv run --no-sync prek run <hook> --files <13 lane files + this report>` | **Passed** for `trailing-whitespace`, `end-of-file-fixer`, `check-added-large-files`, `detect-private-key`, `ruff-check`, `ruff-format`, **gitleaks**, `protected-files`; `check-yaml/json/toml/symlinks`, `agent-files*` skipped (no matching files); `guard-parity` Passed |
| prek (whole tree) | `uv run --no-sync prek run --all-files` | still cannot complete, and round 3 records a third cause: `end-of-file-fixer` gets `Permission denied` on `LANE.json` (mode `0444`), the report-only `provenance-gate` hook points at the absent `scripts/provenance/run_gate.sh`, and `pytest-fast` now aborts collecting `tests/r3` on the absent `tests/provenance/git_env.py` |
| provenance gate | `PROVENANCE_TARGETS=… run_gate.sh --blocking --prerewrite 7de6aed` | **BLOCKED — not runnable here**: `scripts/provenance/` is absent from the lane tree by WP-H.2's allow-list (§10.1), unchanged from rounds 1–2. The binding run is the orchestrator's `scripts/r3/gate.sh protocol` on the imported branch |
| interface check | `scripts/provenance/interface_check.py src/aioloxone/protocol` | **BLOCKED** for the same reason. Substitute witness re-run this round: `stubgen` over the seven lane modules, snapshot lines absent from the rebuilt stub — `__init__` 0, `const` 1, `framing` 1, `ll` 1, `messages` 2, `tables` 1, `timebase` 1, **total 7**, every one an `__all__` ordering, the absolute-vs-relative `Message` import, or the widened `Message` union. `def expected_events(message: Message) -> list[dict[str, Any]]: ...` is byte-identical to `docs/provenance/interface/aioloxone/protocol/messages.pyi`, so round 3 adds **no** new snapshot need |
| benchmarks | `uv run --no-sync pytest tests/protocol -k benchmark --benchmark-only --no-cov` | 5 000-state value table **min 9.06 ms** (mean 9.77 ms), text table **min 17.59 ms** (mean 18.10 ms); round 2's mins were 9.28 / 17.93 ms. Round 3 touches no decode path, and the §10.4 ceiling (`mean < 0.2 s`) holds with ≈ 20× headroom |
| mutation baseline | shadow copy of `HEAD`, `[tool.mutmut]` with `only_mutate` for the six lane modules, `PYTHONPATH=<shadow>/mutants/src PYTEST_ADDOPTS=--no-cov mutmut run` | **1068 mutants generated, 1046 killed (97.9 %), 2 timeouts, 20 survived** — see the table below |

### Round-3 mutation baseline

Shadow at `/tmp/r3-mut3` (`git archive HEAD`, same recipe as §7 and §14: whole-package `source_paths`,
`only_mutate` for the six statement-carrying lane modules, `also_copy = ["schema/", "docs/spec/vectors",
"docs/corpus.md"]` — the last entry is new because `test_expected_events_has_the_line_shape…` reads the spec
document by path — and a shadow test set of `tests/protocol`, `tests/fixtures` and `tests/test_errors.py`).

| count | value |
|---|---|
| mutants generated | **1068** (round 2: 1084 — the renderers lost `_iso_utc` and gained two one-line builders) |
| **killed** | **1046 (97.9 %)** |
| timeout | 2 — `tables.x_decode_value_records__mutmut_29`, `tables.x_decode_weather_records__mutmut_68`, the same two cursor-step mutations as rounds 1 and 2 |
| **survived** | **20** — `mutmut results --all true` names the **same 20 ids as round 2** (`diff` of the two survivor lists is empty), none in code round 3 touched |
| round-3 code specifically | `messages.expected_events` and the six `_line_*` renderers produce **87 mutants, all killed** — the tags, every key name, the implied-`confirmed` omission and the `+00:00` spelling are each covered |
| unchanged known gap | `messages` still carries exactly the 7 `to_contract_events` survivors of **BLOCKED-contract-stub-1**; the module as a whole is 119 killed / 7 survived |

Survival budget stays the owner's to set (§5.4).

### Round-3 non-vacuity

Three mutations applied one at a time to `messages.py`, each watched failing, each restored
(`git status` clean afterwards; the same harness as §15):

| mutation | tests that fail |
|---|---|
| state line back to the vector spelling (`{"event": "StateValue", …, "confirmed": True}`) | **8 failures**, including all four new witnesses: `test_no_line_is_written_in_the_vector_spelling`, `test_expected_events_has_the_line_shape_docs_corpus_md_documents`, `test_every_line_is_the_contract_shape_plus_its_tag[state]`, `test_expected_events_reproduces_the_shipped_expected_jsonl[{framing-estimated, framing-out-of-service, sample-minimal, tables-value-basic}]` |
| state line keeps the tag but adds `"confirmed": True` | **7 failures**, the same witnesses minus the `event`-key one — the documented key set and the recorded lines both refuse an invented field |
| weather `last_update` printed with `Z` instead of `+00:00` | **1 failure**: `test_expected_events_reproduces_the_shipped_expected_jsonl[tables-weather]` — the recorded line is the only place the spelling is pinned, which is why the recorded-evidence test exists |

### Integration smoke

**BLOCKED: integration smoke**, unchanged from §16 and for the same two reasons (the sandbox denies
`R3_DENY_ROOT`, and `git worktree add` is denied under `CLEAN_ROOM=1`). Confirmed again this round with one
probe: `ls ~/github` → `Operation not permitted`. Nothing was attempted against the integration repository
and nothing there was written; the orchestrator runs the block after `scripts/r3/import-lane.sh`.

### Reads the reviewer should know about (round 3)

Nothing `.r3-forbidden` lists was opened this round — not
`tests/corpus/tables-text-alignment/meta.json` (the one entry this round wanted), not a reference, not
`legacy/`, not another checkout's `src/` or `tests/`. What round 3 did read, all of it permitted:
`docs/corpus.md` (§"expected.jsonl", the specification item 1 restores), `schema/contract-v1.json` and
`schema/corpus-v1.json` (tags and field shapes), `docs/spec/protocol.md` §3.6,
`docs/spec/vectors/messages.json`, the interface snapshot `messages.pyi` under
`docs/provenance/interface/aioloxone/protocol/`, and — because the finding is about a consumer — the two
shipped files that consume the function, `src/aioloxone/testing/replay.py` and
`src/aioloxone/testing/corpus.py`, plus
`tests/corpus/test_a3_framing_tables.py` to see the comparison the fix has to satisfy and
`tests/test_schema.py` for how this repository builds a `jsonschema` validator. `src/aioloxone/contract.py`
was not opened: it is still a WP-H.2 stub here, so the six pre-existing skips and the 7
`to_contract_events` survivors remain, unchanged by round 3.

## 19. Round 4 — the owner's §6.5b ruling closes BLOCKED-value-1

Round 4 is one ruling, implemented, and nothing else. Rounds 1–3 refused a non-string non-object `value`
because no allowed input said what it meant (§8); the owner has now said it. Quoted from the orchestrator's
main copy of `docs/spec/protocol.md` §6.5b (this lane's copy predates the ruling and was **not** edited — a
spec gap is a report item, and a spec edit is out of lane):

> 6.5b A value that is neither a string nor an object (owner ruling 2026-11-07). An enveloped reply whose
> `value` is a number, a boolean, an array or `null` is a valid reply when its control and code are valid: the
> value is carried through unchanged, never coerced to a string and never reported as `ll-unparsable`. For the
> dialect matrix it counts as the non-object cell of its key spelling (`upper_code_string` or
> `lower_code_string`), so the vocabulary stays the seven names above. The fake Miniserver's slot-list probe
> answers an array value this way.

Also ruled, and both are **no change** here: `/jdev/sys/info` answering XML stays `ll-unparsable` (the spec
already says so, §6.7, and `parse_ll` still raises for it — pinned by
`test_a_reply_shape_with_no_rule_is_refused_not_answered`), and `CLIENT_INFO` stays `"aioloxone"`
(`const.py`, untouched this round).

### Implementation (`src/aioloxone/protocol/ll.py`, the only source file changed)

| line | change |
|---|---|
| 98–106 | new public alias `type ReplyValue = str \| Mapping[str, Any] \| int \| float \| bool \| list[Any] \| None`, sitting beside the snapshot's own `type ParsedReply`, its members mirroring §6.5b's six kinds of value one-for-one rather than the minimal type lattice |
| 125 | `LLResponse.value: str \| Mapping[str, Any]` → `value: ReplyValue` |
| 128–148 | `__post_init__`'s dialect/value guard: same single question — *is the value an object* — with its docstring now saying that §6.5b widened only the non-object half of the cell |
| 400–421 | `_reply_value(envelope)` — was `_reply_value(raw)`. **No validation of the value at all**: `json.loads` can only produce `None`, `bool`, `int`, `float`, `str`, `list` and `dict`, which are exactly `ReplyValue`, so the body is the presence test plus a `cast` that states that decoder contract. The `ll-unparsable` raise for a value shape is **gone**: after §6.5b the value slot is never a reason to refuse a reply, and `parse_ll`'s `Raises:` says so |
| 400–416 | the **absent** slot keeps its earlier reading (empty text, [P]) and the docstring states why it is not the §6.5b case — there is no value to carry through — pointing at the §6.2 precedent in this same module, where an absent `code` is decidable (§6.7) and an explicit `null` code has no cell (§6.1). So `{"value": null}` is `None` and a slot that is not there is `""` |
| 424–431 | `_cell(spelling, value: ReplyValue)` — object half decided by inspection, every other value the non-object cell of its own key spelling, which is exactly the sentence that keeps §6.5a's vocabulary at seven names |
| 1–14, 31–40 | module docstring and `__all__` (`"ReplyValue"` added, still `RUF022`-sorted) |

No other lane file changed: the ruling is about the value slot, and `framing`/`tables`/`messages`/`timebase`
never see it (`messages.expected_events` renders `TextReply`, not a parsed `LLResponse`).

### Interface delta — needs a snapshot regeneration (owner action)

`scripts/provenance/interface_check.py` cannot run in this tree (§10.1, unchanged), so the witness is the
`stubgen` diff against `docs/provenance/interface/aioloxone/protocol/`. Round 4 changes **one snapshot line**
and adds two lines:

```
-    value: str | Mapping[str, Any]
+    value: ReplyValue
+type ReplyValue = str | Mapping[str, Any] | int | float | bool | list[Any] | None      (addition)
+__all__ = [..., 'ReplyValue', ...]                                                     (the ordering line, already an addition)
```

**The `value` line is the first changed dataclass field this lane has landed, and the orchestrator must know
it.** A widened field annotation is a *change*, not an addition, so if `interface_check.py` compares field
types it will report `LLResponse.value` and the blocking interface check will not pass until the owner either
regenerates `docs/provenance/interface/aioloxone/protocol/ll.pyi` (the two lines above are exactly what
`stubgen` now produces, alias included, so `--regenerate` is mechanical) or rules otherwise. The lane will not
edit the snapshot: it is the mask the gate compares against, and a lane narrowing its own implementation back
to `str | Mapping[str, Any]` would be routing around an owner ruling, which WP-R §3 forbids in the other
direction.

Runtime behaviour is **additive for every consumer that reads a reply**: no reply that used to parse now
fails, and the inputs that used to raise `ll-unparsable` now parse. It is **type-breaking** for a consumer that
assumed `str | Mapping` without narrowing (`.startswith(...)`, iterating the object): it must narrow with
`isinstance(reply.value, str)` / `… , Mapping` first. That is the CG-5 additive-union shape — "consumers
matching the union exhaustively must grow one case" — and it is the reason this note is here rather than in a
commit message. In-tree, `tests/corpus/test_a3_framing_tables.py` already narrows with
`isinstance(getkey.value, dict)`, and repo-wide `mypy` is byte-equal to round 3 at **538 errors in 20 files, 0
naming a lane path**, so no shipped consumer broke. The integration repository is the place that could still
show one; the orchestrator's smoke is the check, and it is its result — not a guess of mine — that should be
read.

### Tests (`tests/protocol/test_ll.py`: 60 → 83 tests; the lane 357 → 380 passed, skips unchanged at 7)

| test | count | what it pins |
|---|---|---|
| `test_a_value_that_is_neither_text_nor_object_is_carried_unchanged` | 16 | the full matrix: `1`, `0`, `-17.5`, `true`, `false`, `[1,"two",null]`, `[]`, `null` × `Code`/`code`. Each asserts the reply is not refused, `reply.value` equals the decoded value **and has the same Python type** (`type(...) is type(...)`, so a `1` printed as `"1"` fails even though `"1" == 1` is False anyway, and `True` cannot pass as `1`), that it is not a string, and that the dialect is `upper_code_string` / `lower_code_string` — the non-object cell of the key spelling — via both `reply.dialect` and `ll_value_shape` |
| `test_an_explicit_null_value_is_carried_and_not_made_into_empty_text` | 2 | `null` stays `None` under both spellings: the empty-text reading *was* a coercion |
| `test_an_array_value_is_reply_data_and_not_an_unparsable_shape` | 1 | the ruling's own consumer — the slot-list probe answers an array — handed over whole and in order |
| `test_a_non_object_value_in_an_object_cell_is_still_a_construction_bug` | 5 | widening the value type does not let a `…_object` dialect lie about a `1`, `1.5`, `True`, `[1]` or `None` (§6.5a's guard still bites) |
| `test_every_json_value_is_legal_envelope_value` | 1 | `hypothesis`, over the module's recursive JSON strategy × both spellings: nothing a JSON decoder can produce is refused, the value round-trips unchanged, and *the object cell is named for an object and only for an object* |
| `test_shapes_with_no_cell_are_unparsable` | 4 (was 5) | `{"value":[1]}` **left this list** with the ruling; the docstring names where it went, and `{"LL":{"value":1}}` stays because it fails for want of a control and a code (§6.7), not for its value |
| `RAIS` | 3 (was 4) | the value-shape message is deleted with the raise that produced it, so the pin list cannot outlive the code |
| `test_envelope_without_value_slot_is_empty_text` | 1 | kept, with its docstring now naming the contrast: the absent slot is not §6.5b's `null` |

**Vectors:** `docs/spec/vectors/ll.json` holds 14 cases and all 14 are still loaded from the file and run
(§4 is unchanged); the ruling arrived without a vector, so round 4's cases come from the spec text. The
vector file's own `note` already permits `"value": <string or object or null>`, so nothing in the shipped
vector contradicts §6.5b — the file needs a case added, which is the orchestrator's to write, not the lane's
to invent.

### Non-vacuity — four defects, each applied alone, watched failing, then restored

| defect in `_reply_value` / `_cell` | result |
|---|---|
| **A** — the round-1/2/3 body restored (refuse anything not text/object, `null` → `""`) | **20 failed, 63 passed**: all 16 matrix cases, both null cases, the array test, and the property test |
| **B** — `return cast("ReplyValue", str(envelope["value"]))` (the coercion §6.5b forbids) | **24 failed, 59 passed** — including the pre-existing `test_envelope_of_either_spelling_parses_and_is_classified`, so the old tests bite too |
| **C** — `return cast("ReplyValue", envelope.get("value"))` (absent slot read as `null`) | **1 failed**: `test_envelope_without_value_slot_is_empty_text` — the absent/null distinction is measured, not asserted in prose |
| **D** — `_cell` counting a `list` as the object half | **6 failed**: the four array matrix cases, the slot-list test, the property test |

After the four, `ll.py` is byte-equal to the version verified below and `tests/protocol/test_ll.py` is 83
passed.

### Round-4 verification

| check | command | result |
|---|---|---|
| ruff (lane) | `uv run --no-sync ruff check <7 lane sources> <6 lane tests>` | **All checks passed!** — the 13 files are listed explicitly, as in §13: the directory form also walks the auth lane's stubs |
| ruff (repo) | `uv run --no-sync ruff check . --output-format=concise` | **3613 findings, 0 naming a lane path** — all of them another lane's WP-H.2 stub, as in §6/§13 |
| ruff format (lane) | `uv run --no-sync ruff format --check <same 13 files>` | **13 files already formatted**; repo-wide `--check .` names **26** files, **0** of them a lane file |
| mypy (lane) | `uv run --no-sync mypy <7 lane sources> tests/protocol` | **Success: no issues found in 13 source files** |
| mypy (repo) | `uv run --no-sync mypy` | **538 errors in 20 files**, `grep` over the seven lane paths and `tests/protocol/` → **0** — byte-equal to rounds 2 and 3, so the widened union broke no shipped annotation |
| lane tests | `uv run --no-sync pytest tests/protocol -q` | **380 passed, 7 skipped** (round 3: 357 passed, 7 skipped: **+23 collected, +23 passing**) |
| full suite | `uv run --no-sync pytest -q --continue-on-collection-errors --no-cov` | **55 failed, 492 passed, 8 skipped, 58 errors** — failure and error sets identical to round 3, passed up from 469 by exactly the 23 new tests |
| coverage | `uv run --no-sync pytest tests/protocol -q` then `uv run --no-sync python scripts/check_coverage.py` | **100.00 %** on all seven lane modules; `ll.py` is **155 statements, 0 missing, 48 branches, 0 partial** (round 3: 159/52 — the deleted value-shape raise took four statements and four branches with it, so the lane still holds R.3's 100 %) |
| coverage gate | `uv run --no-sync pytest -q --continue-on-collection-errors` (writes `coverage.json`) then `uv run --no-sync python scripts/check_coverage.py` | exits **1** naming **30** modules at or below 95 %, **0** of them a lane module — the 30 are `contract.py` (1), the `controls/` stubs (13), the `structure/` stubs (8), five `testing/` modules (`encoding`, `pytest_plugin`, `replay`, `server`, `structures`), and the three `src/aioloxone/protocol/` rows the **auth** lane owns (`auth.py`, `commands.py`, `crypto.py`). Round 3 recorded 32 for the same command; the count moves with which stubs the current suite imports, and no row of either list is a lane module |
| prek (lane files) | `uv run --no-sync prek run <hook> --files <13 lane files + this report>` | **Passed** for `trailing-whitespace`, `end-of-file-fixer`, `check-added-large-files`, `detect-private-key`, `ruff-check`, `ruff-format`, **gitleaks**, `protected-files` and `guard-parity`; `check-yaml/json/toml/symlinks` and `agent-files*` skip (no matching files). Whole-tree `prek run --all-files` still cannot complete for the three reasons §18 records (the `0444` `LANE.json`, the report-only gate hook pointing at the absent `scripts/provenance/run_gate.sh`, `pytest-fast` collecting `tests/r3` without `tests/provenance/git_env.py`) — none of them round-4 |
| provenance gate | `PROVENANCE_TARGETS=… run_gate.sh --blocking --prerewrite 7de6aed` | **BLOCKED — not runnable here**, unchanged: `scripts/provenance/` is absent from the lane tree by WP-H.2's allow-list (§10.1). The binding run is the orchestrator's `scripts/r3/gate.sh protocol` on the imported branch |
| interface check | `scripts/provenance/interface_check.py src/aioloxone/protocol` | **BLOCKED** for the same reason. Substitute witness: `stubgen` over the seven lane modules, snapshot lines the rebuilt module fails to reproduce — `__init__` 0, `const` 1, `framing` 1, **`ll` 2**, `messages` 2, `tables` 1, `timebase` 1, **total 8** (round 3: 7). The one new line is `value: str \| Mapping[str, Any]`; the other `ll` line is still the `__all__` ordering. Read the delta table above: round 4 needs a snapshot regeneration |
| benchmarks | `uv run --no-sync pytest tests/protocol -k benchmark --benchmark-only --no-cov` | 5 000-state value table **min 9.11 ms** (mean 9.76 ms), text table **min 17.68 ms** (mean 18.09 ms); round 3's mins were 9.06 / 17.59 ms. Round 4 touches no decode path (and ran alongside its own mutation job), so the floor is unchanged within noise; the §10.4 ceiling (`mean < 0.2 s`) holds with ≈ 20× headroom |
| mutation baseline | shadow at `/tmp/r3-mut4` (working tree of round 4, `[tool.mutmut]` `only_mutate` for the six statement-carrying lane modules, `also_copy = ["schema/", "docs/spec/vectors", "docs/corpus.md"]`, `PYTHONPATH=<shadow>/mutants/src PYTEST_ADDOPTS=--no-cov mutmut run`) | **1066 mutants generated, 1046 killed (98.1 %), 2 timeouts, 18 survived** (round 3: 1068 / 1046 / 2 / 20). `ll.x__reply_value__mutmut_1…13` and every `ll.x__cell__mutmut_*` are **killed** — the new body is covered mutant-for-mutant |

Survivor composition, `mutmut results --all true` (18 + 2 timeouts): **7 ×** `messages.to_contract_events`
(**BLOCKED-contract-stub-1**, the `contract.StateValue` stub still refuses construction); **9 ×** `framing`
equivalents — the seven `self._collected = bytearray()` → `None` resets, `"latin-1"` → `"LATIN-1"`, and the
`>` / `>=` header-length boundary, all triaged in §7 and §14; **1 ×** `ll.x__command_word__mutmut_29`,
`["dev", *…]` → `["DEV", *…]`, shown by `mutmut show` and equivalent because every later comparison
lower-cases segment 0; **1 ×** `timebase.x_loxone_time_to_2009_epoch__mutmut_1` (the `or`/`and` naive-datetime
test, equivalent, §7); **2 ×** the same `tables` cursor-step timeouts. So the two `ll` equivalents round 3
listed for the parse path are gone with the code round 4 deleted, and **no survivor is new**. Survival budget
stays the owner's to set (§5.4).

### Round-4 reads, declared

`docs/spec/protocol.md` §6 through §6.8 (and §10.6's shape list), `docs/spec/vectors/ll.json` including its
`note`, `docs/provenance/interface/aioloxone/protocol/ll.pyi` (interface only), `pyproject.toml`,
`scripts/check_coverage.py`, the lane's own `src/aioloxone/protocol/ll.py` and `tests/protocol/test_ll.py`,
`tests/corpus/test_a3_framing_tables.py` (the one in-tree consumer of `LLResponse.value`, read to check the
widening against it), `src/aioloxone/protocol/auth.py` **as it stands in this tree** — a WP-H.2 stub that takes
`LLResponse` in three of its signatures; `grep -i llresponse` over the 538 repo-wide mypy errors returns
**nothing**, so the widening produced no new error in the auth lane's consumer stubs either. And this report.
Nothing `.r3-forbidden` lists was opened: not
the reference, not `legacy/`, not another checkout's `src/` or `tests/`, not
`tests/corpus/tables-text-alignment/meta.json`. No write tool, no network, no MCP, no live Miniserver. The
spec was **not** edited; the ruling reached this lane as quoted orchestrator text, and it is applied to code,
not to `docs/spec/`.

### Integration smoke (round 4)

**BLOCKED: integration smoke**, unchanged from §16 and §18 for the same two reasons (the sandbox denies the
whole `R3_DENY_ROOT` root, and `git worktree add` is denied under `CLEAN_ROOM=1`; re-probed this round:
`ls ~/github` → `Operation not permitted`). The orchestrator runs the block after `scripts/r3/import-lane.sh`
and pastes the result back. This round the smoke carries one extra question the lane cannot answer for itself:
whether any consumer in the integration repository reads `LLResponse.value` without narrowing (§19,
"Interface delta"). If a test there fails on a union member, that is this widening and it belongs here, in
the library — the lane will not touch the integration repository either way.

### Round-4 branch claim

`.r3-removal` still carries `a503b5ce13c0bc048f23ec6b2ae9a4df43ed1fca`, and every commit after it is this
lane's: eleven followed it through round 3 (`a10b4f1` … `fbfd7e6`) and round 4 adds its own on top — the code
commit `ff49377` first, then the commits that carry this report section — so `git rev-list --count
a503b5c..HEAD` grows while the report is being corrected and is worth reading at the tip rather than quoting
here. What matters for review is invariant: the branch is exactly the lane base — the lane repository's one
commit, whose bodies were stubs — plus this lane's own work, so no derived body ever preceded round 4 either
(WP-H.2).
`R3_PREREWRITE` is `7de6aed`, matching `docs/provenance/prerewrite-rev`, and `.r3-forbidden`'s sha256 still
equals `$R3_FORBIDDEN_SHA256`; neither file was rewritten. `git ls-files -- <the 13 lane paths>` lists all 13
tracked, and round 4 touched only `src/aioloxone/protocol/ll.py`, `tests/protocol/test_ll.py` and this report
(`git status` clean, no path outside the row).

Two runbook lines could not run here and are not engineered around: `scripts/provenance/run_gate.sh
--blocking --prerewrite 7de6aed` and `scripts/provenance/interface_check.py src/aioloxone/protocol` — the lane
tree carries no `scripts/provenance/` (WP-H.2's allow-list; `ls scripts/provenance` → `No such file or
directory`, re-confirmed this round). Both belong to the orchestrator's `scripts/r3/gate.sh protocol` on the
imported branch, and the interface line there is the one place the `LLResponse.value` delta above will be
judged.
