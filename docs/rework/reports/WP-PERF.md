# WP-PERF · Offline performance baseline

Measured on `wp/PERF-bench` at library revision `e0c8a53` (0.3.0).
The complete run took **13.320 s** on CPython 3.14.10, macOS arm64.
All inputs are synthetic. No library code or dependencies changed.

## Findings

- **Weather was slowest** at 100.94 ms for 20,000 records, 2.93× the
  equivalent value table. Daytimer and text took 1.97× and 1.96× the
  value time. Their medians differ by about 1%, so the second profile
  could change between runs.
- Increasing the table size from 2,000 to 20,000 multiplied median time by
  10.83 for value, 9.92 for text, 10.73 for daytimer and 10.92 for weather.
  Going from 500 to 5,000 controls cost 10.68×. These ratios suggest
  approximately linear scaling over the measured range.
- The largest weather table peaked at 16.11 MiB, about 845 bytes per
  record including its two forecasts. The structure peaked at 11.84 MiB,
  about 2,483 bytes per control including the document and indexes.
- With the same 1,000 updates, 50 registrations cost 8.55× as much as
  one. The difference divided by the extra 49,000 callbacks is about
  0.66 µs per additional delivery. That includes the counting callback.
  It does not predict the cost of application work or async subscribers.

## Reproduction and method

Run `uv run --frozen python scripts/bench/run_bench.py` from the checkout.
The script builds inputs and registrations before timing. Each row has one
checked warm-up followed by 21 separate wall-clock samples using
`perf_counter_ns`, with normal garbage collection. The timer stops while the
result is alive. The median is sample 11 in sorted order and nearest-rank
p95 is sample 20. The single-record samples include timer overhead.
For each largest decode and parse, a separate call after garbage collection
measures peak Python allocations with `tracemalloc`. Inputs are already
allocated. Peak excludes process overhead and is not RSS.

1. **Tables.** [D] `docs/spec/protocol.md` §§4–5, *Communicating with the
   Miniserver* v16.0 pp. 21–23. The four `decode_*_table` functions receive
   one binary body per call, without framing. The seeds in
   `docs/spec/vectors/tables.json` are `value-uuid-printable-844-16`,
   the final padded UTF-8 record of `text-padding-cases-0-5-7`,
   `daytimer-two-entries` and `weather-two-entries-68-byte`. Each copy
   gets a distinct state UUID. The item count is the number of outer
   records. The largest daytimer and weather inputs each contain 40,000
   nested entries. These are scaling experiments, with no assumption
   about how often a device sends such batches.
2. **LoxAPP3.** [D/P] `docs/spec/structure.md` §§1, 4 and
   `docs/spec/controls/inputs.md` §Switch, *Structure File* v17.0.
   The resolved control in `structure-parse.json` case SP-16 supplies the
   template. All switches share one room and have distinct actions and
   two state bindings each. `parse_structure` starts with compact JSON
   bytes and includes JSON loading, typed control creation, room resolution
   and index construction. A homogeneous switch project omits the cost
   of mixed families and nested controls.
3. **Dispatch.** [P] `docs/spec/transport.md` §4.4. One predecoded
   `ValueTable` repeats a single UUID 1,000 times. An unconnected
   `MiniserverClient` with an inert session stand-in registers the same
   synchronous counter once or 50 times through `subscribe`. Delivery
   is armed directly. Timing includes entering a reused asyncio runner,
   `_apply_table_now`, state conversion and storage, queueing, dispatcher
   startup and the delivery barrier. Each call checks that 1,000 or 50,000
   callbacks completed. No socket, handshake or subscriber setup is timed.
4. **Profiles.** The two highest batch medians each get one additional
   `cProfile` call. The top ten rows are sorted by cumulative seconds.
   Parent times include callees. Profiling adds overhead, so use the
   unprofiled table for wall times.

## Runner output

| Path | Items | N | Median (ms) | p95 (ms) | Median (µs/item) | Peak (MiB) |
|---|---:|---:|---:|---:|---:|---:|
| value | 1 | 21 | 0.001958 | 0.003833 | 1.958 | — |
| value | 100 | 21 | 0.156167 | 0.163458 | 1.562 | — |
| value | 2000 | 21 | 3.174958 | 3.515708 | 1.587 | — |
| value | 20000 | 21 | 34.398583 | 44.283375 | 1.720 | 2.99 |
| text | 1 | 21 | 0.003500 | 0.004792 | 3.500 | — |
| text | 100 | 21 | 0.322208 | 0.325000 | 3.222 | — |
| text | 2000 | 21 | 6.781875 | 10.849958 | 3.391 | — |
| text | 20000 | 21 | 67.257041 | 76.616333 | 3.363 | 5.32 |
| daytimer | 1 | 21 | 0.003291 | 0.004708 | 3.291 | — |
| daytimer | 100 | 21 | 0.295542 | 0.318417 | 2.955 | — |
| daytimer | 2000 | 21 | 6.334042 | 7.007292 | 3.167 | — |
| daytimer | 20000 | 21 | 67.935792 | 93.938791 | 3.397 | 9.25 |
| weather | 1 | 21 | 0.005292 | 0.009208 | 5.292 | — |
| weather | 100 | 21 | 0.442875 | 0.565833 | 4.429 | — |
| weather | 2000 | 21 | 9.243875 | 9.851500 | 4.622 | — |
| weather | 20000 | 21 | 100.944500 | 120.817042 | 5.047 | 16.11 |
| structure | 50 | 21 | 0.545291 | 0.663708 | 10.906 | — |
| structure | 500 | 21 | 5.236333 | 5.528000 | 10.473 | — |
| structure | 5000 | 21 | 55.929125 | 66.428834 | 11.186 | 11.84 |
| dispatch (1) | 1000 | 21 | 4.293750 | 6.147375 | 4.294 | — |
| dispatch (50) | 1000 | 21 | 36.732125 | 51.553458 | 36.732 | — |

### weather (20000)

```text
         520004 function calls in 0.245 seconds

   Ordered by: cumulative time
   List reduced from 20 to 10 due to restriction <10>

   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
        1    0.000    0.000    0.253    0.253 tables.py:400(decode_weather_table)
        1    0.043    0.043    0.253    0.253 tables.py:299(decode_weather_records)
    60000    0.016    0.000    0.103    0.000 tables.py:327(<genexpr>)
    40000    0.026    0.000    0.080    0.000 tables.py:342(_weather_entry)
    20000    0.021    0.000    0.079    0.000 tables.py:116(uuid_from_bytes_le)
    40000    0.053    0.000    0.053    0.000 <string>:2(__init__)
    20000    0.025    0.000    0.033    0.000 uuid.py:178(__init__)
    20000    0.009    0.000    0.024    0.000 uuid.py:331(__str__)
    20000    0.006    0.000    0.015    0.000 uuid.py:398(hex)
    20000    0.011    0.000    0.011    0.000 timebase.py:64(loxone_time_from_2009_epoch)


```

### daytimer (20000)

```text
         460004 function calls in 0.223 seconds

   Ordered by: cumulative time
   List reduced from 18 to 10 due to restriction <10>

   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
        1    0.000    0.000    0.248    0.248 tables.py:394(decode_daytimer_table)
        1    0.059    0.059    0.248    0.248 tables.py:243(decode_daytimer_records)
    20000    0.045    0.000    0.112    0.000 tables.py:116(uuid_from_bytes_le)
    40000    0.021    0.000    0.046    0.000 tables.py:281(_daytimer_entry)
    20000    0.029    0.000    0.038    0.000 uuid.py:178(__init__)
    20000    0.010    0.000    0.027    0.000 uuid.py:331(__str__)
    20000    0.006    0.000    0.017    0.000 uuid.py:398(hex)
    60000    0.011    0.000    0.011    0.000 {method 'unpack_from' of '_struct.Struct' objects}
    20000    0.010    0.000    0.010    0.000 <string>:2(__init__)
    20000    0.004    0.000    0.008    0.000 uuid.py:335(bytes)


```

## Ranked experiments for a later change

These are estimates for the measured batches. The fractions below use
profiled cumulative times as a rough guide. They overlap and cannot be
added. No optimisation was implemented or timed.

1. **Format UUIDs directly in `protocol.tables.uuid_from_bytes_le`.**
   Evaluate unpacking the first fields and formatting the tail directly
   to avoid constructing a standard UUID and rewriting its string.
   The helper accounts for 79/253 ms of weather and 112/248 ms of
   daytimer. Cutting its cost by a third would save about **10% and 15%**
   respectively. Medium risk. [D/P] Preserve mixed byte order, exact
   grouping, lowercase output and length errors (protocol §4).
2. **Reduce forecast loop overhead in `protocol.tables.decode_weather_records`.**
   Compare a cursor loop with the generator at line 327 while retaining
   `_weather_entry`. Its 16 ms self time is about 6% of the profile.
   Halving that overhead could save **3%** on weather. Low to medium risk.
   [P] Keep negative-count and short-body diagnostics and test that the
   next record still starts at the correct offset (protocol §5.6).
3. **Reduce per-entry call overhead in `protocol.tables._weather_entry`
   and `protocol.tables._daytimer_entry`.** Evaluate moving unpacking
   and construction into the corresponding record loops while retaining
   named fields. Saving a quarter of the helpers' 26 and 21 ms self time
   would yield roughly **2–3%** per batch. Medium risk. Removing the
   single field-mapping helper can obscure field order. Reject the
   change if it duplicates mappings or the gain disappears without profiling.

## Evidence for review

- `tests/meta/test_bench.py` initially failed with
  `ModuleNotFoundError: No module named 'run_bench'`.
- Non-vacuous: reverting distinct UUID generation to a constant fails
  `tests/meta/test_bench.py::test_synthetic_inputs`.
- Non-vacuous: reverting the dispatch barrier or removing the profile
  printout independently fails `tests/meta/test_bench.py::test_benchmark_output`.
  Each mutation was run separately and restored.

```text
$ uv run --frozen pytest -q -p no:cacheprovider --no-cov tests/meta/test_bench.py
..                                                                       [100%]
2 passed in 0.21s
$ uv run --frozen ruff check
All checks passed!
$ uv run --frozen ruff format --check
207 files already formatted
$ uv run --frozen mypy
Success: no issues found in 206 source files
```

## Packaging

The worktree-only rule takes precedence over the requested external
temporary directory. The offline build used an ignored directory inside
the checkout and a local copy of cached build requirements. This uv
version rejects `uv build --frozen`, so the frozen runner invoked the
offline build with `UV_FROZEN=1`. The cache warning is covered by the
archive listings and a separate member-name check with tarfile and zipfile.

```text
$ uv run --frozen uv build --offline --out-dir build/perf/dist
warning: The cache directory `build/perf/uv` is inside the build source directory `.` and may be included in distributions
Building source distribution...
Building wheel from source distribution...
Successfully built build/perf/dist/aioloxone-0.3.0.tar.gz
Successfully built build/perf/dist/aioloxone-0.3.0-py3-none-any.whl
$ uv run --frozen python scripts/check_package_contents.py build/perf/dist
aioloxone-0.3.0.tar.gz: 259 files  .gitignore=1 CHANGELOG.md=1 LICENSE=1 NOTICE=1 PKG-INFO=1 README.md=1 conftest.py=1 docs=43 pyproject.toml=1 schema=2 src=68 tests=138
aioloxone-0.3.0-py3-none-any.whl: 74 files  aioloxone=68 aioloxone-0.3.0.dist-info=6

check_package_contents: no repository-process paths in the sdist or the wheel
aioloxone-0.3.0-py3-none-any.whl benchmark members: 0
aioloxone-0.3.0.tar.gz benchmark members: 0
```

## Provenance

The repository-wide report returned zero but missed the zero-findings
target. The separate scan of both new Python files found no matches.

```text
$ PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran, flagged 5
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
$ PROVENANCE_TARGETS="scripts/bench/run_bench.py tests/meta/test_bench.py" uv run --frozen --no-sync scripts/provenance/run_gate.sh
2 file(s) scanned, 0 over threshold (exact > 0.00 %, shape > 1.00 %).
citations: 0 hit(s) in 0 file(s) under scripts/bench/run_bench.py, tests/meta/test_bench.py
provenance gate: summary
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 0
```

## Blocked verification and handoff

The full suite reported permission errors when the fake server tried to
bind a loopback socket. It also reported failures in the lane tests.
The cause of every failure has not been established. Coverage from this
run falls below the required floor. The hook runner exited 2 at
`end-of-file-fixer`. The available output does not establish why.

```text
$ uv run --frozen pytest -q -p no:cacheprovider
TOTAL                                    14125   1855   3674    128    85%
384 failed, 4226 passed, 2 skipped, 307 errors in 584.48s (0:09:44)
$ uv run --frozen python scripts/check_coverage.py
check_coverage: FAIL - 14 module(s) at or below 95.00 %:
$ uv run --frozen prek run --all-files
error: Failed to run hook `end-of-file-fixer`
```

The brief requires stopping at a hook failure. No hooks were bypassed
and no commits were made. The benchmark, tests, Unreleased entry and
this report remain in the working tree at `e0c8a53`. Packaging checks used
the working tree. No protected files or owner patches are required.
