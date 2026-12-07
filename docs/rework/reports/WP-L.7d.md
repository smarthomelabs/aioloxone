# WP-L.7d — the five edge findings of the L.7c review (low-priority backlog)

Branch `wp/L.7d-protocol-edges`; base `fe38758` (the WP-L.7 merge; the branch
point the review's range `0e0b6a9..HEAD` ends at, with the item-1 fix
`7720991` already in). Adds commits only, no rebase. Review input:
`~/github/wt/P.0/reports/L.7c-review.md`, items 2–6. Every behavioral fix was
written test-first and seen to fail against the pre-fix tree before the fix
was written; the reintroduction was re-observed after the fix by restoring
the pre-fix file, running the test, and putting the fix back.

## Items

### 2 — one cold-seed RSA mint shared across fakes (commit `63f1887`)

The L.7c lock guarded each fake's own cold mint, so two same-seed fakes
started together both missed the cache and minted two objects with equal
material, and a synchronous key read that slipped in before the worker
entered minted on the event loop — the review's probe, reproduced. The cold
mint's lock and cache now live per seed at module level
(`src/aioloxone/testing/server.py`): one `_ColdMint` cell per seed
(`_SEED_MINTS`), `start()` and the `on_startup` hook claim the seed's mint
through `_claim_cold_mint()` **before their first yield**, the worker mints
under the cell's lock (`_complete_seed_mint`), and any key read on any fake
of that seed (`_seeded_key`, behind the unchanged per-instance
`_ensure_key_pair`) waits for the pair instead of minting a second one. The
per-instance rule is retained for unseeded fakes (fresh pair per instance,
instance lock only), and a start cancelled before its worker runs withdraws
its claim (`_ColdMint.withdraw`) so a later read mints instead of waiting
forever. The `functools.lru_cache` bounded cache is gone: the per-seed cell
keeps one pair per seed for the process's lifetime, and the docstrings state
that a synchronous getter blocks while a cold pair is prepared. The
changelog entry's "bounded 32-seed LRU / may each mint" promise is replaced
accordingly.

Tests (`tests/testing/test_determinism.py`):

- `test_two_cold_fakes_on_one_seed_started_together_mint_once` — two fakes,
  one cold seed, `start()` gathered; one mint, off the loop, one shared PEM.
  On the pre-fix tree: `2 failed` with `assert 2 == 1` (mints from
  `asyncio_0` and `asyncio_1`).
- `test_a_sync_read_on_a_second_fake_waits_for_the_cold_mint` — the reader
  ordering: the read waits for the first fake's worker. On the pre-fix
  tree: `2 failed` with the same `assert 2 == 1`.
- `test_a_cold_sync_read_before_a_same_seed_start_mints_once` — the
  reader-first ordering pinned (passes on the pre-fix tree as well; it pins
  the documented synchronous fallback).
- `test_a_cancelled_start_leaves_the_seed_mint_usable` — the withdrawal
  contract: a cancelled start leaves the seed mintable, no wedge.

Non-vacuous: restoring the pre-fix `server.py` on the committed tree fails
both ordering tests again (observed `2 failed, 12 deselected`, `assert
2 == 1`), then the fix was put back (`14 passed`).

### 3 — jdev normalization on short routes (commit `5a70817`)

`command_route`'s fallback picked the raw first segment, so a route shorter
than three nonempty segments whose first segment is `jdev` reported the word
`jdev` where auth spec §7.4's step-2 normalization (strip the leading `j`
before the length rule) gives `dev` — a regression against the pre-rework
parser the review measured (`dev` at base, `jdev` at HEAD). The
normalization now happens on the search view before the length rule
(`src/aioloxone/protocol/ll.py`), so the word is `dev` for `jdev`,
`JdEv/sys` and `salt/example/jdev/sys` while `CommandRoute.segments` keeps
the wire spelling and the word's slot stays the `jdev` segment's. Since
`correlation_key` is built from the same `command_route` reading (§10.5),
word extraction and correlation agree by construction; the agreement table
pins both.

Tests: the three short-route rows
(`[jdev-dev-dev]`, `[JdEv/sys-dev-dev]`, `[salt/example/jdev/sys-dev-dev]`)
of `test_both_public_extractions_agree_with_the_spec_on_every_documented_echo`
in `tests/protocol/test_commands.py`. On the pre-fix tree: `3 failed, 51
passed, 71 deselected` with `AssertionError: assert 'jdev' == 'dev'`.

Non-vacuous: restoring the pre-fix `ll.py` on the committed tree failed the
same three rows again (observed `3 failed, 51 passed, 71 deselected`), then
the fix was put back (`209 passed` for the two protocol files).

### 4 — the agreement table's action-coverage claim (commit `5555f82`)

**The choice: the claim is narrowed to what the table covers.** The table's
comment claimed "one row per action their control specs document" (commit
`d33752b`'s message said "every command-bearing control type"); the review
caught the overstatement. Completing the table to that claim would
duplicate the per-family control tests' coverage (`tests/controls`, with
the §controls vectors) and put a spec-wide enumeration into a routing
table, so the comment now states the actual extent: every §6.9 auth word
and §7.4 step-3 word in both spellings, the shading family's full
documented action set, plus documented actions for the other families named
below — deliberately not a row per documented action of every
command-bearing type.

The review's named omissions are in: Window's full documented set
(`fullopen`, `fullclose`, `moveToPosition/50`, `slightlyOpen`, the
`open/on|off` and `close/on|off` jog pairs; `stop` is the shared row)
[D §Window 6182-6199], Gate's documented set (`open`, `close`, `forceOpen`,
`forceClose`, `PartiallyOpen`, `getState`; `stop` shared) [D §Gate
2854-2873], LightControllerV2's `learn/ID12/Evening` [D §LCV2 4198-4201],
and Ventilation's documented return-to-automatic `setTimer/0` [D
§Ventilation 6106-6107]. The shared `stop` row's family list no longer
names Ventilation (its spec documents no stop command); it now names
Jalousie, Window, Gate and Irrigation.

Tests: the new rows of
`test_both_public_extractions_agree_with_the_spec_on_every_documented_echo`.
This item is a claim-accuracy fix, so the rows have no pre-fix failure to
show: they pin shapes the parser already reads correctly, as the L.7c
review itself noted for its item 4 ("the four control-action rows exercise
coverage and also pass against the base parser"). The commit therefore
carries the corrected claim, not a behavior change.

### 5 — the overlapping-start RSA race test is now socket-free (commit `6b63f08`)

The L.7c report and the test docstring called the race test socket-free;
the review's audit caught it reaching the aiohttp listener bind. The
overlap that matters is between the startup hook's mint and the
synchronous read, so the test now drives `AppRunner.setup()` — the same
mint path, no `TCPSite` — and `socket.socket.bind` **raises inside the
test**, which turns the socket-free claim from prose into an enforced
property. The test is renamed to
`test_a_key_read_overlapping_the_startup_mint_gets_that_pair` (its old name
said `start`).

Fail-before/pass-after, on the same test body:

- pre-conversion (`start()`-based) with the same bind blocker: `1 failed`,
  `AssertionError: bind attempted: this test must stay socket-free (L.7c
  review item 5)` raised at `sock.bind` inside `TCPSite.start()`;
- converted: the full determinism file passes (`14 passed`) with the
  blocker active — no socket is touched.

The flagged report line carries a dated correction:
`docs/rework/reports/WP-L.7.md` ("both socket-free" → corrected in place,
marked "[L.7d correction: …]", with the new test name).

### 6 — an ios echo with an empty uuid slot is refused (commit `042f1d0`)

`correlation_key`'s `ios` reading fell back to a uuid-shape scan when the
documented slot held no uuid, and that scan ran past an **empty**
documented slot: `dev/sps/ios/{hash}//{uuid}` keyed on the uuid of the
later slot — the promotion §7.4a's positional slots forbid, and which the
`io` slot read already refuses. The scan (`_ios_uuid` in
`src/aioloxone/protocol/commands.py`) now refuses an empty documented slot
and runs only from a slot that is absent or holds no uuid, never past an
empty one; the slot-first-then-shape order is unchanged, so the pinned
`routing-ios-without-hash` case keeps passing. The flagged report line
carries a dated correction (`docs/rework/reports/WP-L.7.md`, the
"restoring the pre-`0e0b6a9` refusal" sentence).

Test: the agreement-table row
`[dev/sps/ios/VISU-HASH-PLACEHOLDER//00112233-…-raise:unroutable-control]`.
On the pre-fix tree: `1 failed, 70 passed, 71 deselected` with
`AssertionError: assert 'ios:00112233...-bbccddeeff00' ==
'raise:unroutable-control'`.

Non-vacuous: restoring the pre-fix `commands.py` on the committed tree
failed the same row again (observed `1 failed, 70 passed, 71 deselected`),
then the fix was put back (`142 passed`).

## Gates (all run in this session on the committed tree, before the commit
of this report and the changelog entry; that commit changes only markdown)

```text
$ uv run --frozen pytest -q -p no:cacheprovider
4344 passed in 423.54s (0:07:03)

$ uv run --frozen python scripts/check_coverage.py
  97.08 %  src/aioloxone/transport/websocket.py  (statements 147, missing 4)

check_coverage: OK - all 63 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 188 source files

$ uv run --frozen ruff check
All checks passed!

$ uv run --frozen ruff format --check
189 files already formatted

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

The `check_coverage.py` line above the verdict is the lowest module of the
run (the full per-module table scrolled past); the gate's own verdict line
is what it prints last. `prek`'s pytest fast subset and the report-mode
provenance hook ran inside the `prek run --all-files` block above; the
citation scan's status is in its own section below.

## Corrections to WP-L.7.md

Two in-place corrections, both marked "[L.7d correction: …]": the "both
socket-free" claim of the L.7c round (review item 5) and the empty-slot
refusal sentence (review item 6). The L.7c round's own §4 section in that
report makes no per-action coverage claim; the overstatement lived in the
test file's comment and commit `d33752b`'s message, which are corrected
(narrowed) in `5555f82` and left as history otherwise.

## Citation scan (inherited findings, unchanged)

`uv run --no-sync python scripts/provenance/citations.py --all src tests`
reports the same `18 hit(s) in 4 file(s)` the L.7c review recorded — all in
`tests/meta` and `tests/r3` guard/lane tests naming the reference path for
audit purposes; none of this package's touched files appears among them.

## Questions

None: the brief delegated the item-4 choice to the builder ("choose and
state it" — chosen above) and offered item 5's two options (socket-free
test taken, wording also corrected).

## What was not done

- The review's "later findings" (the pre-existing secured-echo UUID
  fallback policy, equal public material for opposite-sign seeds, the
  inherited citation hits, the full-suite/aggregate-hook/similarity
  reruns) — out of this package's scope.
- No `LIVE-CHECKS.md` entry: no new inferred hardware semantics — item 3
  and item 6 align code with §7.4/§7.4a as already tagged [P]/[D]; item 2
  is fake-kit determinism with no hardware claim.
- The provenance similarity scan was not run separately; the report-mode
  aggregate hook inside `prek` (below) is the gate this session ran.

## L.7e — the second review's six items

The L.7e brief fixed the six findings of the L.7d review; each code item
below carries a test that failed before the fix and passes after it.

### Items 1-2 — the shared cold-seed mint (review blocker 1 + item 2)

The cold mint's claim/wake-up state (`claimed` plus a `done` Event) was
shared across start-up attempts: cancelling one of two queued starts
cleared the surviving start's claim, and a same-seed getter minted a second
pair on the event loop while the surviving start was pending. The cell now
holds one pending future per seed (`_ColdMint.claim`): the claim that
creates it spawns the mint's dedicated thread — never an executor worker,
so a synchronous getter parked on the default executor cannot starve the
mint it waits for — and the thread always completes the future, so a
cancelled attempt cancels only its own wait and a retry shares the one
signal that completes exactly when the pair is ready. `_ColdMint.withdraw`
is gone.

### Item 4 — the cancellation test gates the worker before execution

`test_a_cancelled_start_leaves_the_seed_mint_usable` now gates the mint
thread behind an Event before the start is cancelled, and asserts which
thread built the pair: the build lands on the mint's own thread
(`aioloxone-fake-mint-<seed>`), never on the reader's, and the read ends on
that pair instead of minting a second one.

### Item 3 — the agreement table covers Jalousie's full documented action set

The review named Jalousie's gap (only `up` and `stop` among the documented
`up`/`UpOff`, `down`/`DownOff`, `FullUp`/`FullDown`, `stop`, `shade`,
`auto`/`NoAuto`, `manualPosition/{0-100}`, `manualLamelle/{0-100}`,
`manualPosBlind/{p}/{l}`); the table now carries a row for every documented
Jalousie action, and the test is renamed to
`test_both_public_extractions_agree_with_the_spec_on_the_pinned_control_echos`
so its name says what the table covers.

### Item 5-6 — the report corrections

The item-5 socket-free claim is scoped to the converted test (the rest of
the determinism file still runs fakes that bind a loopback listener through
`FakeMiniserver.start()`), and the item-6 coverage line names the last
module of the gate's path-sorted table, not the lowest.

### Gates (all run in this session on the committed tree)

```text
$ uv run --frozen pytest -q -p no:cacheprovider
4355 passed in 407.02s

$ uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 63 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 188 source files

$ uv run --frozen ruff check
All checks passed!

$ uv run --frozen ruff format --check
189 files already formatted

$ uv run --frozen prek run --all-files
17 hooks passed (see the run above).
```

## L.7f — owner ruling after the L.7e review

The L.7e review (`P.0/reports/L.7e-review.md`, FIX FIRST) found that the
cross-fake shared cold-seed RSA mint still had two races after two rounds (a
failed thread launch strands the seed's pending future; an overlapping getter
can hold the instance lock on the event loop) and a cancellation test that did
not bite. Owner decision 2026-12-07: drop the shared mint. The orchestrator
restored `src/aioloxone/testing/server.py` and `tests/testing/test_determinism.py`
to the branch base (`fe38758`, L.7 as on main: one per-seed cache per process,
the pair minted on `start()` off the loop, the documented bound), restored the
CHANGELOG entry to L.7's wording and removed the L.7e entry, and corrected the
L.7 report's race-test note. Kept: the `jdev` normalisation on short routes
(`5a70817`), the empty `ios` uuid slot refusal (`042f1d0`), and the agreement
table's stated coverage (`5555f82`, comments now name Window/Gate documented sets
and the Jalousie clean-room table, review item 6). The sections above about the
shared mint (items 2, 5 and the L.7e round) are superseded.
