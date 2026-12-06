# WP-L.7 — two de-duplications (m7, m28)

Branch `wp/L.7-dedupe` on `wp/P.1-provenance-zero` (`caff962`), not rebased.
Worktree `~/github/wt/L.7/aioloxone`. Clean room held; no protected path
touched; no `session.py`, `transport/`, `redaction.py`, `contract.py`,
`anonymise.py` edit.

## Items

### m7 — one `command_word_of_control` (commit `42ab1ca`)

`protocol/ll.py` and `protocol/commands.py` each held a full implementation
of the §7.4 extraction, both documented as "the single" one. They agreed on
every documented echo and disagreed on one shape: a control echo of
separators alone (`"/"`). The `ll` reading raised `unroutable-control` —
§7.4 step 5's "nothing usable" — and the `commands` reading answered the
empty word `""`.

Kept: the `ll` implementation. Why this one:

- it answers step 5 correctly for the separator-only echo;
- the direction matters — `commands.py` imports `secrets` (legitimately,
  for the client identity of §4.3), and `tests/protocol/test_no_io_imports.py`
  imports `ll.py` in a subprocess with `secrets` blocked: making `ll` forward
  to `commands` is impossible without pulling randomness into the sans-I/O
  probe lane (it fails there; observed). `commands → ll` is import-legal.

Changes:

- `commands.command_word_of_control` is now a forward of
  `ll.command_word_of_control` (one implementation, §10.5's one extractor).
- `commands._route_segments` — kept for the §7.4a correlation key, which
  needs the segments, not just the word — now also treats a separator-only
  echo as unusable, so `correlation_key("/")` raises `unroutable-control`
  instead of returning an empty key.
- `ll.py` and its tests are byte-identical to the base commit (the attempted
  `ll → commands` direction was reverted after the lane probe rejected it).

Tests (both new, in `tests/protocol/test_commands.py`):

- `test_both_public_extractions_agree_with_the_spec_on_every_documented_echo`
  — 21 documented echoes (all §7.4 step 3 words in both `dev`/`jdev`
  spellings, the step 4 un-prefixed route, salt/nextSalt envelopes alone,
  stacked and in place of each other, the step 5 shapes) with their expected
  word or `raise:unroutable-control` written as data; asserted through BOTH
  public functions, so the agreement is pinned to the spec, not to each other.
- `test_an_echo_of_nothing_usable_raises_in_both_readings` — word and key
  refuse `""`, `"/"`, `salt/1a2b`, `nextSalt/1a2b/3c4d`.

Non-vacuous: reverting the forward (restoring the second implementation)
fails `test_both_public_extractions_agree_with_the_spec_on_every_documented_echo[/]`;
reverting the separator guard fails
`test_an_echo_of_nothing_usable_raises_in_both_readings[/]`. Both proven by
reintroducing the defects on the committed tree (3 failed, 23 passed), then
`git checkout` restore.

### m28 — RSA key minted once per seed (commit `d165edf`)

`FakeMiniserver.__init__` minted a fresh 1024-bit key pair on the calling
event loop for every instance. `_rsa_key` now routes a seeded stream through
a module-level `functools.lru_cache(maxsize=32)` keyed on the seed
(`_cached_rsa_key`); the mint itself is the unchanged `_build_rsa_key`. An
unseeded stream is never cached — `test_without_a_seed_two_fakes_differ`
requires fresh values, and §1.4's point is the same.

Determinism: one seed still yields one key pair (the primes are the head of
`Random(seed)`, the same draws a fresh seeded stream made before). The mint
no longer consumes the *instance* stream, so salts and tokens for a given
seed are drawn from earlier stream positions than before this change —
still pure functions of the seed, and nothing in the suite pins absolute
minted values (`test_determinism.py` compares runs, not constants; the two
`test_determinism.py` byte-identity tests pass unchanged).

Measured (M2 Max, same process, five `FakeMiniserver(seed=7)` builds):
`before: 0.708 s`, `after: 0.144 s`, `CacheInfo(hits=4, misses=1,
maxsize=32, currsize=1)`. About 140 ms saved per repeat build.

Test (new, `tests/testing/test_determinism.py`):
`test_the_rsa_key_pair_is_generated_once_per_seed` — same seed returns the
identical key object, a different seed a different one, `None` never cached.

Non-vacuous: reverting the cache (always `_build_rsa_key(stream)`) fails
that test; proven on the committed tree, then restored.

### CHANGELOG (commit `8d68918`)

Two bullets under `## Unreleased` → `### Changed`, user impact first.

## Gates (all run in this session on the final tree)

```text
uv run --frozen pytest -q -p no:cacheprovider
  3850 passed in 476.64s (0:07:56)        [run 3, green]

uv run --frozen python scripts/check_coverage.py
  check_coverage: OK - all 62 modules are above 95.00 %.

uv run --frozen mypy
  Success: no issues found in 182 source files

uv run --frozen ruff check            → All checks passed!
uv run --frozen ruff format --check   → 183 files already formatted

uv run --frozen prek run --all-files
  all hooks Passed (ruff, mypy strict, gitleaks, protected files,
  guard parity, agent files, provenance gate, fast pytest)

PROVENANCE_TARGETS="src tests" PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml \
  uv run --frozen --no-sync scripts/provenance/run_gate.sh
  scan similarity: ran, flagged 0
  scan citations:  ran, flagged 18
```

The 18 citation hits break down (corrected in L.7b, review item 4 — the
first version of this report attributed all 18 to one file) as: 13 in
`tests/r3/test_guard_patch21_false_positives.py`, 3 in
`tests/r3/r3_support.py`, 1 in `tests/r3/test_guard_patch17.py` and 1 in
`tests/meta/test_guard_budget.py`. They are guard- and budget-test lines
that name what they hunt. All four files and the scanner are byte-identical
to the base commit and untouched by this branch; the same 18 stand on the
base. The similarity scan, the gate this branch could move, flags 0.

Full-suite honesty: of three full runs in this session, run 1 (pre-commit
bytes) and run 3 (final bytes) were fully green (3850 passed); run 2
reported `1 failed, 3849 passed`. Classified in L.7b (review item 4) as an
**unexplained failure**: the failing test id and the `pytest-randomly` seed
were not captured, and the last log line shown — an
`aioloxone.transport.session` DEBUG line — does not identify a timing
flake. The counter-waiting session flakes documented in
`docs/rework/reports/WP-A.15.md` and `WP-L.2.md` are a plausible shape for
it, not an established cause; nothing here proves that classification.
Nothing in L.7 touches `transport/`; both post-commit gates on the final
bytes are green.

## Proposed patches

None. No protected path needed a change.

## Not done

- Nothing pushed, tagged, or sent anywhere (`AGENTS.md` rule 10).
- The pre-existing `tests/r3` citation hits were left as they are: they are
  the gate's known report-only state, not this package's scope.

---

# WP-L.7b — fix round for the L.7 review (FIX FIRST)

Branch `wp/L.7-dedupe` again; adds commits on `d6defde`, no rebase. Review
input: `~/github/wt/P.0/reports/L.7-review.md`, items 1–6.

## Items

### 1 — RSA mint off the event loop (commit `7a319ca`)

The L.7 cache left the mint itself synchronous in `FakeMiniserver.__init__`,
so every async startup path (the factory at the old line 2004, the context
manager at the old line 2039, `harness.run_harness` and the shipped plugin
fixture, which also construct) spent 60–350 ms of the caller's event loop in
prime search on a cold seed.

Fix: the constructor no longer mints at all. `_private_key` became a property
over `_key_pair: RSAPrivateKey | None`; `start()` mints once per instance with
`asyncio.to_thread(_rsa_key, self._stream)` before binding, and keeps a pair a
synchronous reader minted earlier (one instance, one pair). Reading the key of
a never-started fake still mints on the calling thread — the documented
fallback for synchronous kit, pinned by
`test_a_key_read_before_start_mints_once_and_start_keeps_the_pair`. This
covers the factory, the context manager, the harness and the plugin fixture at
the one point they all share (`start()`); the per-seed cache and the unseeded
fresh-pair rule are untouched.

Tests (new, `tests/testing/test_determinism.py`):

- `test_the_constructor_never_calls_the_generator_under_a_running_loop` —
  socket-free: under a running loop, three constructions (two seeded, one
  unseeded) leave the mint spy empty; the constructor path calls no generator.
- `test_start_mints_the_key_once_per_seed_off_the_event_loop` — the spy
  records the minting thread: `start()` mints exactly once for two same-seed
  fakes and not on the loop thread, and both fakes share the public key
  (the cache still holds). Loopback sockets like the rest of the suite.
- `test_an_unseeded_start_still_mints_a_fresh_pair_off_the_loop` — two
  unseeded fakes: two mints, both off the loop, different public keys.

Non-vacuous: reverting the fix on the committed tree (constructor mints
synchronously, `start()` mints nothing) fails the three new tests — observed
`3 failed, 5 passed` in `tests/testing/test_determinism.py` — then restored
from git.

### 2 — the correlation key reads the route once (commit `bb4478c`)

`commands.correlation_key` kept its own `_route_segments`: it preserved empty
segments and stripped envelopes through `crypto.strip_salt_prefix` while
`ll._command_word` dropped empty segments. At head `/dev/sps/version`
extracted the word `version` but keyed on `''`, and `dev/sps//status` keyed
on `''` while the word was `status` — and `ReplyRouter` registers word and key
separately, so the split misroutes instead of failing.

Fix: `ll.command_route_segments` is the single §7.4 steps 1–2 reading (drop
empty segments, strip `salt/` while it leads then one `nextsalt` with its two
hex segments, normalise `jdev` to `dev`); `ll._command_word` takes the word
out of it and `correlation_key` takes the word from `ll.command_word_of_control`
and the uuid slot from the same segments. `commands._route_segments` and the
module's `strip_salt_prefix` import are gone; `crypto.strip_salt_prefix`
remains what the decrypt path strips.

Consequence for one pinned shape: under the shared reading a separator carries
no content, so `dev/sps/io//on` reads as `dev/sps/io/on` and keys on `io:on`
instead of raising (that key matches a queue only if the client itself sent
that route; an unmatched reply still lands in transport §4.2's
unsolicited-reply diagnostic). The pre-existing
`test_an_empty_uuid_slot_is_unroutable_in_every_prefixed_shape` pinned the
split, not the spec; it is rewritten as
`test_an_io_echo_with_nothing_after_the_word_is_unroutable`, keeping the
no-slot cases raising and pinning the new verdict. This is the branch's one
changed pre-existing assertion, disclosed here as the review's practice asks.

Test: `test_the_correlation_key_reads_the_route_exactly_as_the_word_does`
(4 parametrised shapes: leading separators, empty word slot, empty segments
inside a salt/nextSalt stack).

Non-vacuous: all 4 fail on the pre-fix tree (observed `4 failed`); with only
the source reverted to `d6defde` on the committed tree the 4 cases and the
rewritten slot test fail (`5 failed, 111 passed`), then restored.

### 3 — agreement table over every documented word (commit `02d0b83`)

`tests/protocol/test_commands.py::DOCUMENTED_CONTROL_ECHOS` went from 21 rows
to 46: every §7.4 step 3 word and every §6.9 auth word in both accepted
`dev`/`jdev` spellings (every `jdev` row is [P] — accepting that echo is this
library's tolerance, the documented echo carries `dev`), the five missing
§6.9 words (`getvisusalt`, `gettoken`, `checktoken`, `refreshtoken`,
`killtoken`) — `gettoken` on a labelled-synthetic [P] step-4 shape because
§4.9 specifies no route for it — the control families on the
family-independent io route with their documented action slots (Switch
`on`/`off`, Jalousie `up`/`stop`, Dimmer `setBrightness/{v}` and
`temp({b},{k})`, the energy-meter `getEntries/2` and intercom
`securedDetails` vectors, secured `ios` in both spellings), and the read-only
families recorded as absent by rule (no action is ever echoed for them). The
oracle stays literal data. The table is now asserted through `correlation_key`
as well: the key equals the word, or prefixes it for `io`/`ios`, or raises
exactly where the word raises. The test docstring is corrected — `commands`
forwards to `ll`, not the reverse.

Non-vacuous: with the protocol source reverted to base `caff962` the `[/]` row
fails against the two-implementation split (`1 failed, 45 passed` with
`-k agree_with_the_spec`), then restored; the key assertions fail against
`d6defde` as shown under item 2.

### 4 — this report corrected

The citation breakdown is corrected above to the measured 13/3/1/1 (verified
with `uv run --no-sync python scripts/provenance/citations.py --all src tests`,
per-file counts pasted in the gates block) and the run-2 full-suite failure is
reclassified there as an unexplained failure.

### 5 and 6 — bounded promise, disclosed stream (commit `71c3394`)

`_cached_rsa_key` and `_rsa_key` now state the bounds: a bounded 32-seed LRU
remints an evicted seed, and `functools.lru_cache` does not coalesce
simultaneous misses, so two builds at one instant on a cold seed may each mint
(the same pair, one of them kept) — review item 5. No coalescing was added:
the async fix does not need one-mint-per-seed under overlapping startup, only
the honest promise. The changelog carries both the bound and the
cross-version disclosure: key generation no longer consumes the instance
stream, so seeded salts and tokens sit at earlier stream positions than
0.1.0's; same-version repeatability holds and the cold seed's pair is
unchanged — review item 6 answered as disclosure (the review's alternative,
preserving the old stream, was not taken). The `once_per_seed` test's
docstring says "once per cache window" for the same reason.

Wording items: verified by reading the review text against the diff; no test
is claimed for prose.

## Gates (all run in this L.7b session on the committed tree, before the
commit of this report; this report commit changes only this markdown file)

```text
uv run --frozen pytest -q -p no:cacheprovider
  3882 passed in 399.05s (0:06:39)

uv run --frozen python scripts/check_coverage.py
  check_coverage: OK - all 62 modules are above 95.00 %.

uv run --frozen mypy
  Success: no issues found in 182 source files

uv run --frozen ruff check            → All checks passed!
uv run --frozen ruff format --check   → 183 files already formatted

uv run --frozen prek run --all-files
  all hooks Passed (ruff, mypy strict, gitleaks, protected files,
  guard parity, agent files, provenance gate, fast pytest)

PROVENANCE_TARGETS="src tests" PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml \
  uv run --frozen --no-sync scripts/provenance/run_gate.sh
  scan similarity: ran, flagged 0
  scan citations:  ran, flagged 18

uv run --no-sync python scripts/provenance/citations.py --all src tests   (per-file counts)
      13 tests/r3/test_guard_patch21_false_positives.py
       3 tests/r3/r3_support.py
       1 tests/r3/test_guard_patch17.py
       1 tests/meta/test_guard_budget.py

non-vacuity runs (each reverted state restored from git afterwards):
  item 1: constructor-mint revert        → 3 failed, 5 passed  (test_determinism.py)
  item 2: source revert to d6defde       → 5 failed, 111 passed (test_commands.py)
  item 3: source revert to base caff962  → 1 failed, 45 passed  (-k agree_with_the_spec)
```

Full-suite honesty for this round: one full run, green (3882 passed); no
unexplained failure to report.

## Questions

None.

## Not done (L.7b)

- Nothing pushed, tagged, or sent anywhere; no protected path touched; no
  proposed patch needed.
- The review's optional coalescing of simultaneous cold misses was not
  implemented — item 5 offers it only "if the async fix needs to guarantee"
  one mint per seed during overlapping startup, and it does not.
- Review item 7 (seeds `+7` and `-7 use distinct cache entries whose public
  material is equal because `Random` ignores the sign) is a pre-existing nit
  outside items 1–6 and was left as is; a seed policy that separates them
  needs its own decision.

Correction after writing: the test-split commit `7e4d4b5` landed after the
block above; the final tree was then re-run — `3883 passed in 410.91s`,
coverage OK (62 modules), mypy clean, ruff clean. The quoted 3882 is the
run before that split added one test.
