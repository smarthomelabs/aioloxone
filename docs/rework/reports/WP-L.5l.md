# WP L.5l — the anonymiser and a URL-shaped host

* Worktree `~/github/wt/L.5l/aioloxone`, branch `wp/L.5l-anonymise-scheme-host`, from `main` at
  `6e59504`. `main..HEAD` was empty at the start, and `git status` was clean.
* Branch head when this report was written: `30f1764` (`anonymise: scrub the host of a
  URL-shaped value of any scheme`); this report is the commit on top of it.
* Brief: the orchestrator's L.5l prompt. `pytest` on `main` reproduces
  `test_p11c_random_unknown_keys_and_values_at_random_depths_never_reach_disk` failing with
  `original values survived (9 host)` for `path=[], key='zqxK0', value='zqx://0'`.
* Outcome: the falsifier is pinned with `@example` and the property test is green over five
  fresh databases. The host of a URL-shaped value does not reach disk, **before as well as
  after** the fix for `zqx://0` — §1 says what actually failed — and one form that really did
  keep its host (`z://0`, a one-letter scheme) is now scrubbed too.

## 1. What the falsifier does (measured, not assumed)

Reproduced first, source untouched, on `6e59504`:

```
$ uv run --frozen pytest tests/test_anonymise_p11c.py -q -p no:cacheprovider \
    -k random_unknown --hypothesis-seed=1 --no-cov
FAILED tests/test_anonymise_p11c.py::test_p11c_random_unknown_keys_and_values_at_random_depths_never_reach_disk
  - aioloxone.anonymise.AnonymiserLeakError: anonymiser self-check failed: original values survived (9 host)
Failing explicit example: (path=[], key='zqxK0', value='zqx://0',)
```

The same test **passes** on `6e59504` when the Hypothesis database holds no example, which is
why the brief asked for the pin and why an empty database is used in §5.

Then traced, same input:

```
$ uv run --frozen python -c "... Anonymiser(1).scrub_text('zqx://0') ..."
URL match: ['zqx://0']
scrub_text: 'zqx://host-4eec03.example.invalid'
originals host: {'0'}
originals url: {'zqx://0'}
```

and the structure output for `document["zqxK0"] = "zqx://0"` contains no `zqx` at all.

So the brief's premise — "keeps its host on disk" — is not what happens for `zqx://0`. `_URL`
matches and `_fake_url` replaces the value whole. What fails is the **needle**:
`_fake_url` registers the bare host `0` as an original, and `_check_string` searched for it as
a plain substring, so that one character counted the `0` of nine unrelated documented numbers
(a rating, an offset) and refused a recording whose identity it can never tell apart. The
required end state of the brief (the case pinned, the property green, no host on disk, no
over-scrubbing, every existing anonymiser test green) holds; the mechanism is this one.

## 2. One form that did keep its host

Measuring the neighbouring shapes the brief named (other schemes, numeric and single-letter
hosts, with port and path) found a real survival:

```
'zqx://0'                              url=['zqx://0']    out='zqx://host-4eec03.example.invalid'   hosts=['0']
'zqx://a'                              url=['zqx://a']    out='zqx://host-4bf134.example.invalid'   hosts=['a']
'zqx://7:8080/api'                     url=[...]          out='zqx://host-35dbed.example.invalid'   hosts=['7']
'qqq://0/path'                         url=[...]          out='qqq://host-ff255d.example.invalid'   hosts=['0']
'z://0'                                url=[]             out='z://0'                               hosts=[]
'zqx://[2001:db8::1]:80/x'             url=[...]          out='zqx://host-d7f1c8.example.invalid'   hosts=['[2001']
'zqx://0?q=1'                          url=[...]          out='zqx://host-9aab7b.example.invalid'   hosts=['0?q=1']
```

`z://0` was not a URL to the anonymiser at all: `_URL` required two characters before `://`, the
value passed through whole, and `self_check` did not raise on it (`Failed: DID NOT RAISE` before
the fix). RFC 3986 §3.1 reads `scheme = ALPHA *( ALPHA / DIGIT / "+" / "-" / "." )`, so
`z://host` is a URL. Two further shapes of the same function were wrong without being leaks: the
host of a `#frag` URL and of a bracketed IPv6 literal were registered as needles (`host#frag`,
`[2001`) that can never fire.

## 3. What changed — `src/aioloxone/anonymise.py`

| place | before | after |
|---|---|---|
| `_URL` | `[A-Za-z][A-Za-z0-9+.-]{1,15}://` | `{0,15}`: a one-letter scheme is a URL (RFC 3986 §3.1) |
| `_fake_url` | inline `split`/`rsplit` chain | `_url_host(url)` (new, module level): path, query, fragment, userinfo, port and IPv6 brackets stripped, so the original registered is the host alone |
| `_check_string` | substring needle for every original of `serial/url/email/host/number` | originals shorter than `_VALUE_SUBSTRING_MIN` (3) are not needles at all; the file already stated this rule ("any other replaced value is matched as a word from this length on") and `_check_names` already applied it to names |
| `ANONYMISER_VERSION` | `"5"` | `"6"`: the module says to bump it when a rule changes what an output looks like, and `z://host` is now a pseudonym. `tests/cli/test_record.py:75` pinned the literal and moved with it |
| module docstring, Known limits | — | the new limit is stated: an original shorter than three characters is not searched for, because as a needle it reads every documented `0` |

Nothing else changed: no transport, no `__init__`, no `docs/contract.md`. No over-scrubbing of
values that are not URLs — `_URL` still requires `://`, and `_url_host` only decides which
original is registered, never what a URL becomes (still `scheme://host-<hash>.example.invalid`).

## 4. Tests

`tests/test_anonymise_p11c.py`:

* four `@example` decorators on the property test, so the case runs whatever the database holds:
  `(path=[], key="zqxK0", value="zqx://0")` — the reported falsifier — plus `zqx://a`
  (one-letter host), `qqq://7:8080/api` (another scheme, port, path) and `z://0` (one-letter
  scheme);
* `test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm`, 9 parameters: the value
  leaves the output, `self_check` accepts the output, the URL original is still hunted, and a
  host of three characters or more is still a needle. Four parameters pin the extraction
  (`.../x?q=1`, `#frag`, `user@host:8080`, `[2001:db8::1]:80`).

Red before the fix (pins in, source untouched) — `5 failed, 1 passed, 146 deselected`:

```
FAILED ...never_reach_disk                          original values survived (9 host)
FAILED ...loses_its_host[zqx://0]                    original values survived (9 host)
FAILED ...loses_its_host[zqx://a]                    original values survived (271 host)
FAILED ...loses_its_host[qqq://7:8080/api]           original values survived (1 host)
FAILED ...loses_its_host[z://0]                      Failed: DID NOT RAISE AnonymiserLeakError
```

Non-vacuity, measured in this session:

`Non-vacuous: reverting src/aioloxone/anonymise.py to 6e59504 (pins kept) fails test_p11c_random_unknown_keys_and_values_at_random_depths_never_reach_disk on the zqx://0 example, 9 host, and 4 of the 9 test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm parameters (5 failed, 1 passed)`

`Non-vacuous: reverting only the _url_host call to the old split chain fails test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm[zqx://nas.synthetica.lan#frag-nas.synthetica.lan] and [zqx://[2001:db8::1]:80/x-2001:db8::1] (2 failed, 7 passed)`

## 5. Fresh database, five seeds

Each run used its own empty storage directory (`HYPOTHESIS_STORAGE_DIRECTORY`), so nothing was
replayed from a database, and every run also executed the four `@example` pins:

```
=== seed 1  fresh db=/private/tmp/hypdb-l5l-seed1 ===
1 passed, 151 deselected in 32.72s
=== seed 2  fresh db=/private/tmp/hypdb-l5l-seed2 ===
1 passed, 151 deselected in 20.55s
=== seed 3  fresh db=/private/tmp/hypdb-l5l-seed3 ===
1 passed, 151 deselected in 15.71s
=== seed 4  fresh db=/private/tmp/hypdb-l5l-seed4 ===
1 passed, 151 deselected in 15.49s
=== seed 5  fresh db=/private/tmp/hypdb-l5l-seed5 ===
1 passed, 151 deselected in 15.61s
```

Command per seed: `HYPOTHESIS_STORAGE_DIRECTORY=<fresh dir> uv run --frozen pytest
tests/test_anonymise_p11c.py -q -p no:cacheprovider -k random_unknown --no-cov
--hypothesis-seed=<n>`. `--no-cov` because these are diagnostics; the gate run is §6.

## 6. Gates (all run in this session, `uv run --frozen`)

```
$ uv run --frozen pytest -q -p no:cacheprovider
src/aioloxone/anonymise.py               1045     31    484     33    96%   ...
TOTAL                                   13986     75   3654     86    99%
4796 passed in 311.27s (0:05:11)
exit=0
```

```
$ uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 67 modules are above 95.00 %.
```

```
$ uv run --frozen mypy
Success: no issues found in 202 source files
```

```
$ uv run --frozen ruff check
All checks passed!
$ uv run --frozen ruff format --check
203 files already formatted
```

```
$ uv run --frozen prek run --all-files
check yaml ... Passed      ruff check ... Passed        ruff format ... Passed
Detect hardcoded secrets ... Passed                    mypy --strict ... Passed
protected files ... Passed  guard parity ... Passed     agent files in sync ... Passed
agent files meta test ... Passed                       provenance gate (report-only) ... Passed
pytest (fast subset, no network) ... Passed
PREK_EXIT=0
```

Note on the commit itself: `git commit` first failed with
`/Users/alexandergeeraerts/github/aioloxone/.git/hooks/pre-commit: line 13: exec: prek: not found`
— the installed hook expects `prek` on `PATH`. The commit was rerun with `.venv/bin` on `PATH`
so the hook ran; it passed every hook listed above. No `--no-verify`, no `SKIP=`.

## 7. CHANGELOG

`CHANGELOG.md` `## Unreleased` → `### Fixed`, first entry: the host of a URL-shaped value of any
scheme leaves a recording, a one-letter scheme counts as a scheme, the host taken off a URL is
the host alone, and a one-character host is no longer searched for; the entry names the new
`"version": "6"`.

## 8. What I did not do

* No host *shape* rule was added: a bare hostname inside free text that is kept (a frame's text,
  a documented reading) is still not recognised. That is the module's pre-existing, documented
  limit; this fix is about the URL form and the needle.
* A URL followed by sentence punctuation (`(zqx://host)`) still registers `host)` as the host.
  The whole URL is still replaced, so nothing survives; only the needle is misspelled. Left out
  of scope.
* `scripts/record-checklist.md` was not touched: none of its lines became wrong. No owner patch
  was needed (no protected path), nothing was pushed, tagged or merged. No reference
  repository, `legacy/` directory, real recording or network was used.

## 9. Questions

None. The one premise of the brief that does not hold is answered by measurement in §1 and §2,
and the end state the brief asks for is met.

WP L.5l STATUS: DONE | head 30f1764 | The falsifier is pinned and green over five fresh databases; the URL scrub now covers a one-letter scheme (the one form that really kept its host) and the one-character host needle that refused valid recordings is gone.
