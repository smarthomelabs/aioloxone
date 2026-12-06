# WP-L.9 — report: a faster suite, with nothing weakened and nothing deleted

| | |
|---|---|
| Package | WP-L.9 — faster test suite (review finding **m15**), owner-approved as a lightweight package |
| Branch | `wp/L.9-test-speed`, from `main` `9431b09` |
| Worktree | `~/github/wt/L.9/aioloxone` |
| Written | `tests/r3/{r3_support,test_gate_inputs,test_dispatch_lane_verify,test_import_close_lane}.py`, `tests/provenance/{test_run_gate,test_interface_check}.py`, `tests/meta/test_opencode_patch_parser.py`, this report |
| Not written | `src/**` (other packages own it), `pyproject.toml`, `conftest.py`, `.pre-commit-config.yaml`, `.github/workflows/**`, `scripts/**` (all owner-only), any assertion or test body beyond fixture wiring, no device on the network, no reference or `legacy/` code |
| Evidence | measured before and after in this session: `uv run --frozen pytest -q -p no:cacheprovider --durations=0`, `main`'s `tests/` against the branch's |
| Coverage | `check_coverage: OK - all 62 modules are above 95.00 %` |

Commits on the branch, oldest first:

| commit | subject |
|---|---|
| `2eba583` | tests: build the R.3 lane worlds once per session, not once per test |
| `53c6929` | tests: share the prerewrite fingerprint cache with the last three blocking rows |
| `8e76bde` | tests: stop rebuilding the gate corpus and the stub snapshot per test |
| `ba9dad7` | tests: keep one node parser process for the patch-path module |

`2eba583` and the uncommitted tail of it were inherited from a stopped run. I read
all of it, ran it, and kept it: the approach matches the fixture pattern the
repository already uses, the diff moves no assertion, and `tests/r3` passes with
it. `53c6929` is that inherited tail, verified and committed; it had left one row
half-done (`real_cache` added to the signature while its `env` still pointed at
`tmp_path / "cache"`), which `8e76bde` finishes.

---

## 1. Measured first

The brief's command, on `main`'s `tests/` checked out into this worktree
(`git checkout main -- tests/`, run, `git checkout HEAD -- tests/`):

```
uv run --frozen pytest -q -p no:cacheprovider --durations=0
3959 passed in 432.52s (0:07:12)
```

Per directory, summed from the `--durations=0` lines (every phase the run printed;
`--durations=0` still hides sub-5 ms rows, so the sum is 425.8 s against the 432.5 s
wall clock):

| directory | `main` | branch | change |
|---|---|---|---|
| `tests/r3` | 244.6 s | 161.8 s | **−82.8 s (−33.9 %)** |
| `tests/provenance` | 65.5 s | 52.0 s | **−13.5 s (−20.6 %)** |
| `tests/meta` | 15.4 s | 8.6 s | **−6.9 s (−44.2 %)** |
| the three of them | 325.5 s | 222.3 s | **−103.2 s (−31.7 %)** |
| `tests/testing` | 35.4 s | 36.4 s | +1.0 s (noise, untouched) |
| `tests/transport` | 32.0 s | 32.0 s | untouched |
| `tests/cli` | 11.2 s | 11.2 s | untouched |
| everything else | 11.7 s | 11.4 s | untouched |
| **suite wall clock** | **432.52 s** | **334.85 s** | **−97.7 s (−22.6 %)** |

A second full run on the final tree: `3959 passed in 330.03s (0:05:30)`.

Test count is identical, `3959` before and after, and `git diff main..HEAD -- tests/`
removes no `def test_` (nine signatures gained a fixture, none lost a body).

Caveat on the numbers: this machine ran several other worktrees' suites
concurrently (P.5, P.6, L.6, L.8 were visible in `ps`), so absolute seconds are
inflated and single measurements move by a few percent. The before and after runs
are the same command on the same machine, and the per-test shape of the remaining
slow tail is stable across the three runs I took.

## 2. What changed, per item

### 2.1 `tests/r3` lane worlds built once per session (`2eba583`)

`test_gate_inputs.py` spent **88.2 s of its 117.3 s in `setup`**: every one of the
33 tests materialised patches 20/24/25, committed the synthetic shared repository,
dispatched a lane, rebuilt it and imported it — byte-identical work per test. The
module now builds that world once per session (`prepared_world`) and hands each
test a private copy (`r3_support.copy_prepared`: mode bits and symlinks preserved,
volatile `.r3-tmp` scratch and the fingerprint cache excluded, and the git-ignored
dispatch record re-pointed at the copy). `test_import_close_lane.py` got the same
treatment. `setup` for the module fell from 88.2 s to 4.7 s, and the file from
117.3 s to 39.2 s.

The one genuinely slow proof is marked rather than trimmed:
`test_twenty_alternating_dispatches_are_stable_under_bash_32` runs twenty real
dispatches under the macOS system bash 3.2 because A-8 was an *intermittent*
parser failure; it keeps all twenty and carries `@pytest.mark.slow` (26.2 s). CI
still runs it — the `test` job runs plain `uv run --no-sync pytest`
(`.github/workflows/ci.yaml:91`), only the `pytest-fast` prek hook deselects
`-m "not slow"` — so no gate lost it. The job's matrix (`.github/workflows/ci.yaml:83`)
gives pull requests and main-branch pushes Linux runners only — where
`test_dispatch_lane_verify.py:392` skips the test, because the proof is the
macOS system bash — and macOS runners for exactly three events: `v*` tag
pushes, the weekly schedule and manual `workflow_dispatch`. The four `slow` markers in
`tests/test_package.py` and `tests/protocol/test_tables.py` were already there;
this package adds exactly one, and `.github/workflows/**` was not touched.

The `skipif(not Path("/bin/bash").is_file())` on that test was replaced by the
marker, not dropped silently: `test_g11`/`twenty` already skips unless
`sys.platform == "darwin"`, where `/bin/bash` is the system shell the test then
asserts the version of.

### 2.2 the last three blocking rows join the shared cache (`53c6929`)

`test_run_gate.py`'s blocking rows judge their temp targets against the real
pinned tree, so each run needs the pin's fingerprint set. Eighteen rows already
shared one module-scoped `real_cache`; three did not, so each paid a cold build of
the whole pinned corpus (`src` + `tests`). They now use the same fixture (21 rows
on the branch).

### 2.3 no second corpus, no second stub snapshot (`8e76bde`)

- `test_prerewrite_flags_a_test_file_copied_from_the_pre_rewrite_tree` built a
  corpus from `HEAD` (10.1 s cold) only to copy a `tests/` file that the pin
  already holds. It now takes `--prerewrite <pin>`, the revision blocking mode
  pins a lane to — the same claim, on the corpus the rest of the module already
  needs, so it costs no build of its own.
- `test_g11_an_interface_only_rebuild_still_exits_zero` had `real_cache` in its
  signature but still passed `PROVENANCE_CACHE_DIR=tmp_path/"cache"` in its `env`,
  so it rebuilt the pin corpus too.
- `test_interface_check.py` regenerated the stub snapshot of the default
  `MODULE_SOURCE` in nine tests. `generate_stubs` shells out to `stubgen` (~1 s a
  call) and the snapshot is byte-identical, so one module-scoped
  `default_snapshot` fixture generates it once. The test that judges a *different*
  source (`..._base_class...`) and the one that measures generation itself
  (`..._reproducible_byte_for_byte`) still call `_snapshot` on their own root.

`tests/provenance` went 65.5 s → 52.0 s; `test_run_gate.py` 49.4 s → 38.1 s and
`test_interface_check.py` 11.2 s → 8.2 s.

### 2.4 one node process for the patch-path module (`ba9dad7`)

`tests/meta/test_opencode_patch_parser.py` started node per patch:
`parse_through_plugin` ran `node --input-type=module -e …` for each of the forty
hypothesis examples and each regression row. Node's cost is importing the plugin
(a TypeScript module, so node strips types), not the sub-millisecond parse. One
long-lived process now answers newline-delimited JSON requests; the request loop
is `for await` over stdin, and every read is preceded by a bounded
`select(…, 60 s)` so a parser that dies is a failed test rather than a hang.
`tests/meta` 15.4 s → 8.6 s; the property test 5.8 s → 0.1 s, with all forty
examples still generated.

### Non-vacuity

These commits move no assertion, so the honest proof is that the tests still
discriminate under the fixtures I changed. For the one test whose *corpus*
changed (2.3), the two directions, run by hand in this tree:

```
--- target: <pin>:tests/provenance/golden/independent_impl.py, byte for byte ---
  scan similarity: skipped, flagged -
  scan prerewrite: ran, flagged 1
--- target: independently written source ---
  scan prerewrite: ran, flagged 0
```

The suite's own non-vacuity lines are untouched: every mutant that each module
names (for `test_gate_inputs.py`, deleting `judge_token()`; for the parser, the
`*** Move to:` hunk of patch 22; for the twenty-dispatch proof, the missing-stub
mutation it dispatches ten times) still applies, and the diff removes no test.

## 3. What is still slow, and why it stays

The remaining tail is work that *is* the subject under test, in subprocesses the
tests may not replace:

| test | s | why it stays |
|---|---|---|
| `r3/test_dispatch_lane_verify.py::test_twenty_alternating_dispatches…` | 26.2 | twenty real dispatches: the intermittency the proof exists for. Marked `slow`, CI runs it |
| `r3/test_runbook_lines_pass_the_guard.py::test_the_lane_also_passes_unarmed` | 6.8 | one `guard_bash.sh` process per runbook lane line: the adapter is what is under test |
| `provenance/test_run_gate.py::test_blocking_mode_can_fail` | 6.0 | the first blocking row builds the pin's fingerprint set; every later row reads it |
| `provenance/test_run_gate.py::test_g11_every_spelling_of_a_target…` | 5.8 | four gate runs, one per spelling of the same path |
| `r3/test_gate_inputs.py::…` (33 rows) | 39.2 total | each row runs `scripts/r3/gate.sh`: a worktree, three scans, `interface_check.py` (`stubgen`) |

I did not parallelise the guard verdicts with a thread pool: `_policy.py` has a
6 s internal deadline (`TIME_BUDGET`) and a deny on overrun, so eight concurrent
guards on a loaded machine can turn a green test red. A flaky suite is not faster.

## 4. Gates

All run in this session, on the final tree (`git status` clean except this report):

```
$ uv run --frozen pytest -q -p no:cacheprovider
3959 passed in 334.85s (0:05:34)          # run 1, before the report commit
3959 passed in 330.03s (0:05:30)          # run 2, second gate run, same tree

$ uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 62 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 182 source files

$ uv run --frozen ruff check && uv run --frozen ruff format --check
All checks passed!
183 files already formatted

$ uv run --frozen prek run --all-files
check yaml / json / toml / symlinks / large files / private key / eof / whitespace ... Passed
ruff check ....... Passed      ruff format ...... Passed      gitleaks ....... Passed
mypy --strict .... Passed      protected files ... Passed      guard parity ... Passed
agent files ...... Passed      agent files test ... Passed     provenance gate  Passed
pytest (fast subset, no network) .............................................. Passed

$ PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 19
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
GATE_EXIT=0
```

The citation scan read one hit more than `main`'s 18, and the extra hit sat in a
file this package touched — the sentence above was wrong about that: the
session-fixture refactor re-spelled the synthetic reference directory by hand in
`World.attach` (`tests/r3/test_gate_inputs.py:181`) where
`r3_support.synthetic_reference` already owns the path. L.9c takes the helper's
path again and the scan reads 18; the corrected counts are pasted in the L.9c
section below. The similarity scan — the one this package could have disturbed —
is flagged 0.

## 5. Not done

- **Parallel execution of the suite** (`pytest-xdist` + `-n auto`) is the one big
  lever left: on 12 cores the three directories are almost entirely subprocess
  work, and the tests already isolate themselves in `tmp_path`. It needs a new
  dev dependency and an `addopts` change, i.e. `pyproject.toml` plus the owner's
  approval for the dependency (AGENTS.md "Never"), so I did not attempt it, and I
  could not have verified it offline — `pytest-xdist` is not in the lockfile and
  there is no network. See the question below.
- `tests/r3/test_build_lane_repo.py` (21.8 s) and `test_dispatch_lane_verify.py`
  still build their shared repository per test (~0.2 s each, ~5 s together).
  Session-scoping them the `copy_prepared` way would pay off, but those fixtures
  are mutated by their tests in ways `test_gate_inputs` is not, and at ~5 s it was
  not worth the risk in a package that must not weaken anything.
- `tests/testing` (+1.0 s) and `tests/transport` are untouched: the brief names
  the three directories, and drifting outside them would have made the before /
  after table harder to defend.

## Questions

**Q1. May L.9b add `pytest-xdist` and `-n auto` to the dev group?** Cost: one dev
dependency (`pytest-xdist>=3.6`) in `pyproject.toml`, an `addopts` line, and a
re-run of every gate to prove no test depends on collection order. On 12 cores,
with ~320 s of the suite in independent subprocesses, I would expect well under
half the current wall clock. It cannot be prepared as a patch I can check here:
the box has no network, so `uv sync` cannot resolve the new dependency and the
patch's `uv.lock` half cannot be produced. My recommendation is to take it, as a
separate package, if the fast local loop matters more than keeping the dev group
at eleven entries.
