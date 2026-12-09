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

Reproduced with `6e59504`'s `anonymise.py` and this branch's test file — the file that carries
the four `@example` pins — against a fresh database and seed 1:

```
$ git show 6e59504:src/aioloxone/anonymise.py > src/aioloxone/anonymise.py   # restored after
$ HYPOTHESIS_STORAGE_DIRECTORY=<empty dir> uv run --frozen pytest tests/test_anonymise_p11c.py \
    -q -p no:cacheprovider --no-cov -k random_unknown --hypothesis-seed=1
FAILED tests/test_anonymise_p11c.py::test_p11c_random_unknown_keys_and_values_at_random_depths_never_reach_disk
  - aioloxone.anonymise.AnonymiserLeakError: anonymiser self-check failed: original values survived (9 host)
Failing explicit example: test_p11c_random_unknown_keys_and_values_at_random_depths_never_reach_disk(
    path=[],
    key='zqxK0',
    value='zqx://0',
)
1 failed, 158 deselected in 1.03s
```

What fails there is the `@example` pin, not the random search: `6e59504` with **its own** test
file (no pins), an empty database and seed 1 passes — the random part alone does not build this
input. That is why the brief asked for the pin, and why §5 gives every run an empty database.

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
* `test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm`, 11 parameters (9 at
  L.5l, two added by L.5l2): the value is planted in the documented address field
  `msInfo.localUrl`, the rewritten value is asserted to be `scheme://host-<hash>.example.invalid`,
  the original leaves the output, `self_check` accepts the output, the URL original is still
  hunted, and a host of three characters or more is still a needle. Five parameters pin the
  extraction (`.../x?q=1`, `#frag`, `user@host:8080`, `[2001:db8::1]:80`, `2001:db8::1`), one
  the trailing root dot;
* `test_p11c_a_bare_ipv6_url_authority_is_no_needle_for_its_first_hextet` (L.5l2): a
  `zqx://2001:db8::1/x` value keeps `2001:db8::1` as its needle, and a note that says
  "a copyright from 2001" is clean.

Red with `6e59504`'s `anonymise.py` in place and this branch's committed test file
(`git show 6e59504:src/aioloxone/anonymise.py > src/aioloxone/anonymise.py`, restored
afterwards) — `9 failed, 150 passed` for the whole file, `9 failed, 4 passed, 146 deselected`
for `-k "random_unknown or url_of_any_scheme or first_hextet"`:

```
FAILED ...never_reach_disk                                   original values survived (9 host)
FAILED ...loses_its_host[zqx://0-0]                          original values survived (9 host)
FAILED ...loses_its_host[zqx://a-a]                          original values survived (271 host)
FAILED ...loses_its_host[qqq://7:8080/api-7]                 original values survived (1 host)
FAILED ...loses_its_host[z://0-0]                            'host-069689.example.invalid'.startswith('z://host-') is False
FAILED ...loses_its_host[zqx://nas.synthetica.lan#frag-...]     Failed: DID NOT RAISE AnonymiserLeakError
FAILED ...loses_its_host[zqx://nas.synthetica.lan./x-...]       Failed: DID NOT RAISE AnonymiserLeakError
FAILED ...loses_its_host[zqx://[2001:db8::1]:80/x-...]          Failed: DID NOT RAISE AnonymiserLeakError
FAILED ...first_hextet                                       original values survived (1 host)
```

Non-vacuity, measured in this session (both lines at the L.5l state of the test file, 156
collected; the fix round re-measured them on the committed file, see its own section):

`Non-vacuous: reverting src/aioloxone/anonymise.py to 6e59504 (pins kept) fails test_p11c_random_unknown_keys_and_values_at_random_depths_never_reach_disk on the zqx://0 example, 9 host, and 4 of the 9 test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm parameters (5 failed, 1 passed)`

`Non-vacuous: reverting only the _url_host call to the old split chain fails test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm[zqx://nas.synthetica.lan#frag-nas.synthetica.lan] and [zqx://[2001:db8::1]:80/x-2001:db8::1] (2 failed, 7 passed)`

## 5. Fresh database, five seeds

Each run used its own empty storage directory (`HYPOTHESIS_STORAGE_DIRECTORY`), so nothing was
replayed from a database, and every run also executed the four `@example` pins. Measured in the
L.5l2 fix round, against the committed test file (159 collected, so `-k random_unknown`
deselects 158):

```
=== seed 1  fresh db=/private/tmp/hypdb-l5l2-seed1 ===
1 passed, 158 deselected in 24.08s
=== seed 2  fresh db=/private/tmp/hypdb-l5l2-seed2 ===
1 passed, 158 deselected in 22.64s
=== seed 3  fresh db=/private/tmp/hypdb-l5l2-seed3 ===
1 passed, 158 deselected in 18.99s
=== seed 4  fresh db=/private/tmp/hypdb-l5l2-seed4 ===
1 passed, 158 deselected in 27.43s
=== seed 5  fresh db=/private/tmp/hypdb-l5l2-seed5 ===
1 passed, 158 deselected in 25.12s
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
`.git/hooks/pre-commit: line 13: exec: prek: not found`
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

## L.5l2 - fix round 1 (review `L.5l-review-ds.md`, FIX FIRST)

Read-only review of `09895a1`. No Blocker, and both Majors are about the evidence artifact, not
about `src/` or `tests/`. Two commits on top of `09895a1`; the one code change answers Minor 2,
the rest is the test, the CHANGELOG, two docs and this report. Every number below was measured
in this session with `uv run --frozen`.

### Blocker and Major

| item | what changed |
|---|---|
| Blocker | none was raised, so none is argued |
| Major 1 - three pasted blocks did not reproduce | §1, §4 and §5 re-measured against the committed test file and re-pasted: §1 now says what its block is (this branch's test file against `6e59504`'s source) and why the pin, not the random search, fails it; §4 gives `9 failed, 150 passed` for the file and the full list of the nine; §5 gives `1 passed, 158 deselected` per fresh database, the 158 being 159 collected minus the one selected |
| Major 2 - owner-local path | the report quotes the hook error as `.git/hooks/pre-commit: line 13: exec: prek: not found`. a grep for an absolute home-directory path finds nothing in this report, in `git diff 6e59504`, or in either new commit message |

### Minor and Suggestion

| item | what changed | evidence |
|---|---|---|
| Minor 1 | `CHANGELOG.md` says "a host shorter than three characters" - the rule `_VALUE_SUBSTRING_MIN = 3` implements, and the rule the module docstring states | two-character host measured: `zqx://ab/x` gives `RAISE {'host': 4}` on `6e59504` and is clean on the branch |
| Minor 2, needle `2001` | `_url_host` returns the whole authority when it holds more than one colon, so a bare IPv6 literal is its own needle and the digits before its first colon are not a needle at all | `test_p11c_a_bare_ipv6_url_authority_is_no_needle_for_its_first_hextet`, `test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm[zqx://2001:db8::1/x-2001:db8::1]` |
| Minor 2, needle `host.` | `_url_host` strips a trailing root dot, so `nas.synthetica.lan.` registers `nas.synthetica.lan`; before, the needle could not fire and the host without its dot passed the self-check unseen | `test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm[zqx://nas.synthetica.lan./x-nas.synthetica.lan]` |
| Minor 3 | `CHANGELOG.md` says the version is mixed into the key the pseudonyms come from, so a recording made with the previous rules and one made with these share no name and no uuid | `anonymise.py` `_seed_key` |
| Minor 4 | `docs/rework/design/P.11c-anonymiser-schema.md` names the current `ANONYMISER_VERSION` instead of the stale `4`. Pre-existing, not introduced here; one line, so fixed rather than filed | - |
| Suggestion 1, vacuous first assertion | the parametrised test plants the value in `msInfo.localUrl`, the documented address field of SR-7.5 and the one place the rewrite keeps a scrubbed URL, and asserts the replacement `scheme://host-<hash>.example.invalid` with its scheme kept. The old line planted under an undocumented top-level key, which the schema drops with its value: measured, `document["zqxK0"] = "12:30"` (a value `scrub_text` keeps verbatim) is also absent from the output, so the line could not fail | with `_URL` reverted to `{1,15}`, `[z://0-0]` fails on the new assertion and the old block's assertion passed with the same revert |

### The one place I did not take the review's advice

Minor 2 offered "treat a host that still contains `:` as no needle at all" for a bare IPv6
authority. The trailing-dot half is applied as offered; the no-needle half is not, because the
bracketed spelling of the same address already registers `2001:db8::1` whole and that needle
fires (measured on `09895a1`: `self_check({"note": "kept 2001:db8::1"})` raises `{'host': 1}`).
Registering nothing for the unbracketed spelling would let the same literal pass the self-check
whenever a recording repeats it without its scheme, and would make the check depend on which
spelling a document happened to use. RFC 3986 §3.2.2 defines `host = IP-literal / IPv4address /
reg-name`, and an `IP-literal` must be bracketed - which is why that authority is not a legal
host in the first place - so the literal is registered whole: it fires on its own name and not
on the year `2001`, which is what the finding asks for.

### Measured

| probe | before (`09895a1`) | after |
|---|---|---|
| `_url_host("zqx://2001:db8::1/x")` | `'2001'` | `'2001:db8::1'` |
| `_url_host("zqx://nas.synthetica.lan./x")` | `'nas.synthetica.lan.'` | `'nas.synthetica.lan'` |
| `self_check({"note": "a copyright from 2001"})` with that URL in the document | `RAISE {'host': 1}`, a false alarm | `clean` |
| `self_check({"note": "kept nas.synthetica.lan"})` with the root-dot URL | `clean` - the silence the finding names | `RAISE {'host': 1}` |
| all 11 `URL_FORMS` values as `msInfo.localUrl` | - | `scheme://host-<6 hex>.example.invalid`, nothing of the value in the JSON, `self_check` accepts |
| 26 values that are not URLs (`12:30`, `12:30:45`, `12:30 Uhr`, `a:b`, `1:2`, `C:\x`, `C:\Users\...\file.txt`, `Z:\path`, `word: colon`, `note:`, `http`, `ftp:/x`, `https:/broken`, `//host/x`, `s7 ://`, `51.05`, `rating 3 of 10`, `wert 16:9 verhaltnis`, `see https://example.invalid/x`, `mailto:user@example.invalid`, `file:///C:/x`, `°C`, `A`, `7`, `ab`, `0`) | - | `scrub_text` byte-identical and the same `self_check` verdict on both sides: the change picks which host string is registered as a needle, never what a value becomes |
| 23 URL forms (one-letter and dotted schemes, userinfo, port, path, query, fragment, bracketed and bare IPv6, IPv4) | - | `scrub_text` byte-identical on all 23; one verdict moves, and it is the fix: `zqx://2001:db8::1/x` gave `{'host': 2, 'url': 1}` (the two overlapping needles `2001` and `2001:db8::1`) and gives `{'host': 1, 'url': 1}` (one needle for one name) |

Non-vacuity, measured in this session:

`Non-vacuous: reverting the two lines added to _url_host (the "more than one colon" branch and the rstrip) fails test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm[zqx://nas.synthetica.lan./x-nas.synthetica.lan] with Failed: DID NOT RAISE AnonymiserLeakError and test_p11c_a_bare_ipv6_url_authority_is_no_needle_for_its_first_hextet with original values survived (1 host); 2 failed, 10 passed, 147 deselected`

`Non-vacuous: reverting _URL to {1,15} (the L.5l rule) fails test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm[z://0-0] on the new first assertion - 'host-069689.example.invalid'.startswith('z://host-') is False; 1 failed, 12 passed, 146 deselected`

### Gates (all in this session, `uv run --frozen`)

```
$ uv run --frozen pytest -q -p no:cacheprovider
src/aioloxone/anonymise.py               1047     31    486     33    96%
TOTAL                                   13988     75   3656     86    99%
4799 passed in 458.77s (0:07:38)
exit=0

$ uv run --frozen python scripts/check_coverage.py
  98.31 %  src/aioloxone/transport/websocket.py  (statements 152, missing 3)
check_coverage: OK - all 67 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 202 source files

$ uv run --frozen ruff check
All checks passed!
$ uv run --frozen ruff format --check
203 files already formatted

$ bash scripts/guard/check_protected.sh                            # exit 0, no output
$ uv run --frozen python scripts/sync-agent-files.py --check       # exit 0, no output
```

`anonymise.py` is at 96 % with none of `_url_host`'s lines in `missing_lines`, and the two new
branches are covered by the two tests named above. The suite grows from 4796 to 4799 tests (159
in the p11c file, up from 156).

The five fresh-database runs of the property test are in §5: `1 passed, 158 deselected` each.

`uv run --frozen prek run --all-files` was tried first and produced no output for 240 s; another
checkout on this machine was running its own `prek hook-impl` at the time, so the shared hook
cache was contended. It was stopped rather than left running. The pre-commit hook itself then
ran the whole chain - trailing whitespace, private key, large files, ruff check, ruff format,
gitleaks, mypy --strict, protected files, guard parity, the provenance gate and the fast pytest
subset - on the staged tree of both commits, and both commits were created, which a failing hook
would have prevented. The gates I ran by hand are the ones pasted above; the diff was also read
for secret-shaped text: the hunks carry `zqx`, `synthetica` and `example.invalid` values only,
no token, key, serial, MAC, address or owner name.

### What I did not do

* No behaviour changed beyond the two needle shapes and the assertion. The replacement of a URL
  is still `scheme://host-<hash>.example.invalid`, so nothing about what a recording looks like
  moved, and `ANONYMISER_VERSION` stays `"6"`.
* `_url_host` still reads `host)` as the host of `(zqx://host)`: the sentence-punctuation case
  of §8, unchanged, and still not a leak.
* The 16-character scheme and the bare-host-in-free-text limits of §8 are unchanged.
* No new protocol or hardware claim, so no `LC-<n>` entry is owed; the one citation added is
  RFC 3986 §3.2.2's `host` grammar, which says what it is quoted for.
* Nothing was pushed, tagged or merged; no reference repository, `legacy/` directory, real
  recording or network was used.

WP L.5l2 STATUS: DONE | head dbab011 (this report is the commit on top of it) | The two residual needle shapes (a bare IPv6 authority read as `2001`, a root-dot host that could not fire) are fixed and pinned, the vacuous first assertion now measures the scrub itself, and the report's evidence blocks, owner-local path and CHANGELOG wording are corrected.
