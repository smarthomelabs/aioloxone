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

The 18 citation hits are all `term hit on 'pyloxone'` lines in
`tests/r3/test_guard_patch21_false_positives.py` — the guard tests that name
what they hunt. `tests/r3/` is untouched by this branch; the same 18 stand
on the base commit. The similarity scan, the gate this branch could move,
flags 0.

Full-suite honesty: of three full runs in this session, run 1 (pre-commit
bytes) and run 3 (final bytes) were fully green (3850 passed); run 2
reported `1 failed, 3849 passed` with the failure id not captured — the
last log line shown was an `aioloxone.transport.session` DEBUG line.
`pytest-randomly` reshuffles order each run and the repository documents
timing flakes of this shape on counter-waiting session tests
(`docs/rework/reports/WP-A.15.md`, `WP-L.2.md`). Nothing in L.7 touches
`transport/`; both post-commit gates on the final bytes are green.

## Proposed patches

None. No protected path needed a change.

## Not done

- Nothing pushed, tagged, or sent anywhere (`AGENTS.md` rule 10).
- The pre-existing `tests/r3` citation hits were left as they are: they are
  the gate's known report-only state, not this package's scope.
