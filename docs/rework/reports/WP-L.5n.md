# WP L.5n: residual anonymiser leaks (privacy)

Worktree `wt/L.5n/aioloxone`, branch `wp/L.5n-anonymise-url-forms`, from the L.5l head
`8452044`. One code commit: `a4cf956 anonymise: scrub the hosts glued schemes and
schemeless URLs hide`, plus this report. Every value here is synthetic.

## 1. A scheme glued to a word character (`x_http://host`, `1z://host`) — closed

Measured before (head `8452044`, `Anonymiser(1)`):

```
scrub_text("x_http://nasbox.home.lan")     -> 'x_http://nasbox.home.lan'      (leak)
scrub_text("1z://nasbox.home.lan")         -> '1z://nasbox.home.lan'          (leak)
frame(JSON, value nested in the LL value string) passed both through unchanged.
```

`_URL` started with `\b`, so a scheme preceded by a word character never matched.
The pattern loses the anchor and the length cap (items 1 and 2 are one change):

```python
_URL: Final = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s\"'<>]+")
```

After: `x_http://host-c321f6.example.invalid`, `1z://host-89afbb.example.invalid` — the
match starts inside the glued word, the host and everything after it become the fake URL.

**Superset check (fuzzed):** 200 000 random strings over an alphabet including `://`
fragments; every match of the old pattern is covered by a match of the new one
(`old matches not covered by new: 0`). The new pattern adds matches, it takes none
away, so a value the old rule rewrote still rewrites to the same span and the same
digest input.

Test: `tests/test_anonymise_p11c.py::test_p11c_a_url_of_any_scheme_loses_its_host_without_a_false_alarm`
— three new `URL_FORMS` parameters (`x_http://…`, `1z://…`, `abcdefghijklmnopq://…`),
red before the source change (shown below), green after.

Non-vacuous: reverting the `_URL` line to `\b[A-Za-z][A-Za-z0-9+.-]{0,15}://` fails
exactly those three parameters (`3 failed, 11 passed`).

## 2. A scheme longer than 16 characters — closed

Measured before: `abcdefghijklmnopq://nasbox.home.lan` passed through unchanged.
The `{0,15}` cap contradicted RFC 3986 §3.1, which sets no length limit; dropping the
cap closes it (same one-line change as item 1). After:
`abcdefghijklmnopq://host-48606f.example.invalid`.

Test and non-vacuity: the same parameter and the same revert as item 1.

## 3. URL-like forms without `://` — three closed, five left (each with a reason)

Measured before: `//nasbox.home.lan/x`, `\\nasbox.home.lan\share`,
`smb:\\nasbox\share`, `http%3A%2F%2Fnasbox.home.lan`,
`http%3a%2f%2fnasbox.home.lan%2Fx` all passed through `scrub_text` and `frame()`
(JSON-nested) unchanged.

Three new rules replace **only the host group** (via `_fake_embedded_host`, which keeps
the whole rewritten form as a pseudonym, the way `_fake_url` keeps a whole URL, so the
schema check settles the value while the host alone stays a search needle):

| pattern | matches | deliberately not |
|---|---|---|
| `_RELATIVE_URL` `(?<![\w:/])//(?P<host>[A-Za-z][A-Za-z0-9-]*(?:\.[^\s./@?:#%|<>[\]\\\"']+)+)` | `//nas.synthetica.lan/x`, `src="//cdn…/a.js"` | a lone `//` comment (host starts after `//` with no space), `a//b` (word character before, single label), `//printer/jobs` (single label — see below) |
| `_UNC_PATH` `(?<![\w\\/])(\\\\)(?P<host>…)(?=\\)` | `\\nas.synthetica.lan\share`, `smb:\\nasbox\share` | `\\nasbox` (no share backslash), one-backslash Windows paths (`C:\x`) |
| `_PERCENT_URL` `(?i:%3a%2f%2f)(?P<host>…)` | `http%3A%2F%2Fnas.synthetica.lan[%2Fx]` | `%253A%252F%252F` (double-encoded, see below) |

They run in `_scrub_segment` **after** the e-mail and cloud rules, so a value those
rules already rewrote keeps its previous replacement byte for byte: a protocol-relative
cloud URL is still rewritten by `_CLOUD_HOST`, a `//user@host/x` authority is still
rewritten by `_EMAIL` (a dotted-letter host is required partly for this reason).
An IPv4-shaped server (`//10.20.30.41/x`, `\\10.20.30.41\share`) starts with a digit,
so the address rule keeps taking it exactly as before.

After:

```
//nasbox.home.lan/x                  -> //host-19ff2b.example.invalid/x
\\nasbox.home.lan\share              -> \\host-19ff2b.example.invalid\share
smb:\\nasbox\share                   -> smb:\\host-954e20.example.invalid\share
http%3A%2F%2Fnasbox.home.lan         -> http%3A%2F%2Fhost-19ff2b.example.invalid
```
(the same values die inside a JSON text-frame string and in the structure output,
`self_check` clean).

Test: `tests/test_anonymise_p11c.py::test_l5n_a_url_like_form_without_a_scheme_loses_its_host`
(six parameters; structure via the documented `msInfo.localUrl`, JSON-nested frame
value, `scrub_text`, `self_check(out, frame)` clean, and the host still raises as a
needle).

Non-vacuous: deleting the three `_scrub_segment` sub lines fails all six parameters
(`6 failed`). Non-vacuous the other way (the shape is chosen, not arbitrary):
relaxing `_RELATIVE_URL` to a naive `//(?P<host>[^\s]+)` fails
`test_l5n_ordinary_values_survive_every_url_rule[//fixme later]`
(`//host-068ead.example.invalid later`).

### Left open, with the reason

* **bare host (`nasbox.home.lan`)** — not a shape: no delimiter tells it from a
  dotted version, a filename or a reverse-DNS key. Already a documented known limit;
  scrubbing dotted words would rewrite firmware strings and `image` identifiers.
* **`scheme:/host` (one slash)** — `file:/home/x` is a legal URL, but `C:/x` is the
  same shape as a drive-letter path; closing it would over-scrub an ordinary value
  the brief lists in the must-not-change family. Errs toward the documented keep.
* **single-label `//printer/jobs`** — the dot requirement is what keeps `//etc/passwd`
  style path comments ordinary text; a single-label protocol-relative reference is
  accepted collateral. Now listed in the module docstring's Known limits.
* **`\\server` without a share** — the share backslash is what separates a UNC
  authority from doubled-backslash noise.
* **double-encoded `%253A%252F%252F`** — matching it means decoding levels; one level
  already covers the query-parameter case the review measured. Listed in Known limits.

## Over-scrubbing, measured before and after

`scrub_text` on ordinary values, head `8452044` versus HEAD — every value's verdict is
identical (kept values stay kept, the one scrubbed value below stays scrubbed):

| value | before | after |
|---|---|---|
| `12:30`, `12:30:05`, `07:50:12` | kept | kept |
| `a:b`, `16:9`, `key: value, ratio 2:1`, `Note: buy milk` | kept | kept |
| `C:\x`, `C:\Users\…\note.txt` | kept | kept |
| `1.2.3` | kept | kept |
| `// this is a comment`, `//fixme later`, `a//b`, `end//start` | kept | kept |
| `\\nasbox` (no share) | kept | kept |
| `tel:0475 12 34 56` | `tel:num-…` (phone rule) | `tel:num-…` (phone rule) |
| `https://example.com/x` | `https://host-…example.invalid` | `https://host-…example.invalid` |

`test_l5n_ordinary_values_survive_every_url_rule` pins 15 such values through
`scrub_text` **and** a JSON text frame. Note the digests of pseudonyms move with the
version bump (that is the key change below), not the keep/scrub verdicts.

## Version bump: 6 → 7 — which outputs change

The rules change what previously-kept values are rewritten to, and the version is part
of the HMAC key, so every pseudonym for a seed changes too. Concretely, on seed `1`
these inputs changed output (all previously kept verbatim, now host-rewritten):
`x_http://host…`, `1z://host…`, `abcdefghijklmnopq://host…`, `//host.example/x`,
`\\server\share`, `http%3A%2F%2Fhost.example` — and every pseudonym digest, e.g.
`tel:0475 12 34 56` → `tel:num-46af3e` became `tel:num-693a44`. `tests/cli/test_record.py:75`
pins the new `meta["redaction"]` version `7`. The module docstring's Known limits
gained the scheme-less shapes the patterns now know and the ones they still miss.

## Disclosure: the pins on the random-plant property

The three new `@example` pins (`zqxK4`–`zqxK6`) on
`test_p11c_random_unknown_keys_and_values_at_random_depths_never_reach_disk` ride the
root-plant path, where an unknown key is dropped before the leaf rules run — they pass
on the leaking head for the same structural reason three of the four L.5l pins could,
and the parametrised test is the one that bites (the L.5l review accepted the same
shape, §Pins). They are kept so the falsifying forms stay in the property whatever the
Hypothesis database holds.

## Red, shown

Before the source change, the four new/extended URL targets:

```
9 failed, 27 passed in 4.43s   # 3 URL_FORMS params + 6 schemeless params, red
```

The `prek` `pytest-fast` hook refused the tests-only commit for the same reason
(`FAILED …[x_http://nas.synthetica.lan-…] assert False`) — the red is recorded twice.

## A test fix the version bump required

`tests/test_anonymise.py::test_p11a_an_unknown_section_is_dropped_whole` searched the
dropped year as the bare substring `2019` in the JSON text; the version-7 key happened
to open one room pseudonym with the digits `201963`, so the substring needle read a
pseudonym. The assertion now searches `(?<!\d)2019(?!\d)` — a dropped number as its
own number — which no pseudonym digest can forge (pseudonyms are single digit runs)
and which still catches the value the test drops (`"since": 2019` in the output).

## Gates (all `uv run --frozen`, this session, on the committed tree)

```
pytest -q -p no:cacheprovider tests/test_anonymise.py tests/test_anonymise_p11c.py tests/cli
  601 passed in 61.23s
pytest -q -p no:cacheprovider                                  (full suite, once)
  4824 passed in 319.88s (0:05:19)
mypy        Success: no issues found in 202 source files
ruff check  All checks passed!
ruff format --check: 203 files already formatted
python scripts/check_coverage.py
  check_coverage: OK - all 67 modules are above 95.00 %.
PROVENANCE_TARGETS="src tests" scripts/provenance/run_gate.sh
  scan similarity: ran, flagged 3;  scan citations: ran, flagged 18 (report-only;
  no hit names anonymise.py, test_anonymise*.py or test_record.py — the flagged files
  are pre-existing ones, e.g. tests/r3/test_guard_patch21_false_positives.py)
prek run --all-files
  every hook Passed (incl. mypy --strict, gitleaks, protected files, fast pytest)
```

## Questions

None.

## What I did not do

* No single-slash, bare-host, single-label, share-less or double-encoded closure
  (reasons above, each now listed in the module docstring's Known limits).
* No change to `_check_shapes`: a bare host stays an unknown shape and the self-check
  still finds the now-registered hosts as needles; adding scheme-less shapes there
  would need a host vocabulary the module does not have.
* The pre-existing `stash@{0}` (from another branch's worktree) was left untouched.

---

# WP L.5n2: fix round 1 for the L.5n review (privacy and performance)

Same worktree, same branch, on top of the reviewed head `164d6b3`. Commits:
`e2f666f anonymise: settle only whole forms and anchor the URL scheme run` (B1 + B2,
one commit because the pre-commit fast suite needs both source hunks green together),
`3a3c24d anonymise: close the encoded, digit-led and colon URL host leaks`
(M1, minors, version 8, CHANGELOG) and this report. Every value here is synthetic.

## B1: a partly scrubbed address value is replaced whole — closed

`_rewrite_address` kept `_keep(scrubbed)` for any value the scrub changed, settling
whatever the patterns missed. It now keeps a value only when it is itself a
pseudonym (an already-settled value, a whole URL, a rewritten scheme-less form) and
otherwise returns `_fake_host(value)` — the whole-field replacement the docstring
always described and main performed for scheme-less values. The brief's words were
"restore the refusal"; the review explicitly accepts "either a whole replacement or
an `AnonymiserLeakError`" and the whole replacement is what I built, so a recording
is no longer refused over these values — it carries one host pseudonym and nothing
of the original. The refusal path itself is untouched: any other unsettled leaf
still raises `unreviewed_text`.

Test `test_l5n2_a_partly_scrubbed_address_is_replaced_whole` (three rows: the
review's `nasbox.home.lan 10.0.0.5` plus `10.0.0.5 via secret-router` and
`http://10.0.0.5 nasbox.home.lan`) asserts a single `host-xxxxxx.example.invalid`
replacement, a clean `self_check(out)` and the IP original still a needle.
Red on head, the exact values of the review's table:

```
FAILED …[nasbox.home.lan 10.0.0.5-…] assert None = re.fullmatch(…, 'nasbox.home.lan 192.0.2.7')
FAILED …[10.0.0.5 via secret-router-…] assert None = …('192.0.2.7 via secret-router')
FAILED …[http://10.0.0.5 nasbox.home.lan-…] assert None = …('http://host-bd4557.example.invalid nasbox.home.lan')
```

Consequence pinned in `URL_FORMS`: `x_http://host` in `msInfo.localUrl` now becomes
one host pseudonym (the `x_` glue stays outside the URL match, so the scrubbed value
is not one registered pseudonym); `1z://host` keeps its scheme because the B2 anchor
makes the whole match one registered pseudonym.
Non-vacuous: reverting `_rewrite_address` to the reviewed form fails
`test_l5n2_a_partly_scrubbed_address_is_replaced_whole` (the pre-fix run above).

## B2: `_URL` is linear again — closed

`_URL` is anchored at the start of a run of scheme characters,
`(?<![A-Za-z0-9+.-])[0-9+.-]*[A-Za-z][A-Za-z0-9+.-]*://[^\s"'<>]+`: inside a run only
the first position is tried, the glued (`x_http`, glue ends the run) and long-scheme
fixes are kept, and the whole match (run lead included) goes into `_fake_url`, so
`1z://host` rewrites to `1z://host-<d>.example.invalid` as one registered pseudonym.
Measured here (`Anonymiser(1).scrub_text`, `time.perf_counter`):

```
"Ab3+" * 50_000 (200 kB, one run)   head 24.74 s   →  L.5n2 0.099 s
"aB3d/9xQ+Lm2=" * 20_000 (200 kB)   head  0.115 s  →  L.5n2 0.125 s; slash-broken runs were linear on head too, this row only guards it
```

Test `test_l5n2_scrubbing_a_long_token_like_run_stays_linear` (two 200 kB rows,
asserts the text unchanged and under 1 s). Red on head:
`AssertionError: scrubbing 200000 characters took 24.74 s`.
Non-vacuous: that same red is the revert state; with the anchor it passes in 0.1 s.

## M1: percent-encoded authorities — closed

`_PERCENT_URL` accepts `%3A%2F%2F`, `%3A//` and `:%2F%2F` (either hex case) and takes
the whole authority up to the next `%2F`, `%3F`, `%23`, a plain `|&"'<>` or a space
— no dot required — and `_fake_embedded_host` replaces it whole after
`_encoded_host` splits off the `%40` user info and the `%3A` port, registering both
the authority as written and the bare host as needles. All seven rows the review
lists are green in `SCHEMELESS_FORMS` on every path (structure address field,
scrubbed text, JSON-in-JSON frame), red before the fix:
`http%3A%2F%2Fnasbox%2Fx`, `http%3A%2F%2Fnasbox%3A8080`,
`http%3A%2F%2Fuser%40nas.synthetica.lan`, `http%3A%2F%2Fuser%3Apw%40nas.synthetica.lan`,
`http%3A%2F%2Fnas%2Esynth%2Elan` (needle: the encoded spelling),
`http%3A//nas.synthetica.lan`, `http:%2F%2Fnas.synthetica.lan`.
Non-vacuous: replacing the three scheme-less patterns with their pre-fix forms fails
all 20 `SCHEMELESS_FORMS` rows; restoring them passes 20.

## Minors

* Digit-led, underscore and IDN first host labels are closed for `//host.example`
  (`//1nas.synthetica.lan/x`, `//_svc.synthetica.lan`, `//nås.synthetica.lan/x`) and
  for UNC (`\\1nasbox\share`), each requiring a letter in the first label so
  `//1.2`, `//1.2.3` and a bare IPv4 authority stay ordinary. Closed with the rows
  above; red before.
* `\\?\UNC\nasbox\share` (and `\\.\UNC\`) and the mixed separator `\\nasbox/share`
  are closed; `\\.\pipe\name`, `\\wsl$\…`, `\\?\C:\…` are pinned ordinary in
  `ORDINARY_URL_NEIGHBOURS`.
* `://nas.synthetica.lan/x` is closed (`_RELATIVE_URL` takes a `:` the scheme rule
  did not consume); **`1://nas.synthetica.lan` is documented as a limit instead** —
  an all-digit lead before the colon has the same shape the rule must leave alone,
  closing it would over-scrub `12://`-like text for no real gain. `//printer/jobs`,
  `//1.2 upgrade`, `scheme:/host`, `\\nasbox` without a share and `%253A…`
  double-encoding are likewise documented limits, all six pinned by
  `test_l5n2_documented_limits_stay_ordinary`; the JSON-string-in-JSON-string case
  (review minor 3) is now named in the module docstring's Known limits too.
* CHANGELOG: the stale "Recordings … say version 6" sentence is dropped and the two
  overlapping Unreleased entries merged into one that claims only the shapes now
  fixed. Output changes for previously kept values, so `ANONYMISER_VERSION` is 8
  (`AGENTS.md`: the version is the pseudonym key's salt), pinned in
  `tests/cli/test_record.py:75`.

## Over-scrub: measured before/after (all values synthetic)

`scrub_text` over 35 ordinary values (times, ratios, `C:\x`, `C:\Users\…`, versions,
colon words, `//` comments, `a//b`, `\\.\pipe\…`, `\\wsl$\…`, `std::vector`,
`%3A%2F%2F` alone, `50%2F50`, look-alike limits) main `8452044` vs this head: 3
values differ and all three differ only in the pseudonym digest, not in what is
scrubbed (`17.2.8.28` → `192.0.2.206`→`192.0.2.201`, the two `http://…` URLs → other
`host-<d>` digests) — the digest key carries the version, already 6→7 on the
reviewed head. Over the 47-value superset reviewed head `a4cf956` vs this head: one
diff, `1z://…` digest only (the run lead now belongs to the URL). Nothing ordinary
newly scrubs; the accepted L.5n over-scrubs (`//config.yaml`, `//v1.2`, …) are
unchanged from the reviewed head and stated in its report.

## Gates (all `uv run --frozen`, `-p no:cacheprovider`)

```
pytest -q tests/test_anonymise.py tests/test_anonymise_p11c.py tests/cli
  635 passed in 64.79s
pytest -q (full)
  4858 passed in 357.54s
mypy                Success: no issues found in 202 source files
ruff check          All checks passed!
ruff format --check 203 files already formatted
python scripts/check_coverage.py
  check_coverage: OK - all 67 modules are above 95.00 %.
PROVENANCE_TARGETS="src tests" scripts/provenance/run_gate.sh
  similarity flagged 3, citations flagged 18 (report-only; the gate marks
  src/aioloxone/anonymise.py and tests/test_anonymise.py "ok" — pre-existing
  findings elsewhere, same set the reviewed head reported)
prek run --all-files
  every hook Passed (incl. mypy --strict, gitleaks, protected files, fast pytest)
```

## Questions

None.

## What I did not do

* No owner patches: no protected path is touched.
* No closure of `1://`, single-label `//printer`, `scheme:/host`, share-less
  `\\server`, double-encoding or the nested-JSON-string UNC — documented limits,
  the six pattern-shaped ones pinned by `test_l5n2_documented_limits_stay_ordinary`.
* No change to `_check_shapes` (unchanged position from the L.5n report).
* The reviewed head's `_IPV6_CANDIDATE` and coordinate rules were not touched; the
  anchor change was checked against their inputs (200 kB runs in both alphabets).

# WP L.5n3: fix round 2 (the last) for the L.5n review (linear encoded userinfo, minor 4, report correction)

Branch `wp/L.5n-anonymise-url-forms`, `9a97641..HEAD`. The recheck (Opus) said
FIX FIRST: one new quadratic regex (N1), minor 4 neither fixed nor mentioned,
and one wrong sentence in the L.5n2 report. All values synthetic, no
recordings, no network; every probe ran against the anonymiser of this tree
(main comparisons through a `git archive` export of `8452044` in scratch, with
`__file__` checked).

## N1: `_PCT_USERINFO` is anchored — fixed (commit `9fe16b5`)

`re.compile(r"(?i:.*%40)")` was unanchored, so the `.sub` in `_encoded_host`
retried the greedy `.*` from every position of a percent-encoded authority run
that holds no `%40` — the B2 defect class reached through the M1 fix. The fix
is the anchor `(?i:\A.*%40)`. No output changes: the leftmost match of the
unanchored pattern already started at position zero and the greedy `.*` still
reaches the last `%40`; the 635 pre-existing anonymise and CLI tests, which pin
pseudonym digests, pass unchanged.

Tests first, red on head: `test_l5n3_scrubbing_a_long_encoded_url_run_stays_linear`,
the two shapes the recheck names, ~400 kB rows, limit 1.0 s:

| shape | head `9a97641` (test fails) | this head | main `8452044` |
|---|---|---|---|
| `"http%3A%2F%2F" + "A" * 400_000` (400 013 chars) | 63.38 s | 0.057 s | 0.113 s |
| `"%3a%2f%2fa" + "%3a" * 133_331` (400 003 chars) | 114.65 s | 0.077 s | — (form unknown to main) |

Non-vacuous: reverting the anchor is what head is, and the measured red run above
(`2 failed` at 63.38 s and 114.65 s) was executed on `9a97641` before the fix
went in.

## Minor 4: the `//user:pw@host` user — pinned as a documented limit (commit `f52b609`)

The brief's choice, answered with **pin, not scrub**. In `//user:pw@nas/x` the
e-mail rule runs first and rewrites `pw@nas.synthetica.lan` as an address: the
output `//user:user-<d6>@example.invalid/x` loses the password and the host,
and only the name before the colon survives. Closing that word would mean
moving the scheme-less rules before the e-mail rule — the documented order that
lets an already-rewritten value keep its replacement — and would re-pseudonym
every e-mail in every recording, to close a leak carrying neither password nor
host. The module docstring's Known limits now names the shape and
`test_l5n3_a_scheme_less_reference_keeps_its_user_as_a_documented_limit` pins
the exact replacement shape plus that the original still trips the self-check.
Probed on `8452044`: identical there, so a limit, not a regression.

## Report correction: "Nothing ordinary newly scrubs" was wrong

L.5n2 stated that no ordinary value newly scrubs. The recheck named four that
main keeps and head scrubs; I re-probed all four on both trees. They are
accepted behaviour, listed here:

| value | main `8452044` | head | rule behind it |
|---|---|---|---|
| `x ://y.z` | kept | `x ://host-<d6>.example.invalid` | the `:`-before-`//` alternative of `_RELATIVE_URL` |
| `//1st.floor` | kept | `//host-<d6>.example.invalid` | first label only needs a letter or `_` somewhere |
| `//_x.y` | kept | `//host-<d6>.example.invalid` | same |
| `\\a/b` (written `\\\\a/b`) | kept | `\\host-<d6>.example.invalid/b` | `_UNC_PATH` accepts the forward-slash share separator |

All four err toward scrubbing — ordinary text becomes an `example.invalid`
pseudonym rather than a host slipping through — the same safe-side trade the
already-accepted over-scrubs (`//config.yaml`, `//a.b`, JSON-escaped Windows
paths) make, so no rule change and no `ORDINARY_URL_NEIGHBOURS` row (that list
pins kept values; these are scrubbed).

## Gates (all `uv run --frozen`, `-p no:cacheprovider`)

```
pytest -q tests/test_anonymise.py tests/test_anonymise_p11c.py tests/cli
  638 passed in 72.95s
pytest -q (full)
  4861 passed in 372.84s      (4858 from the recheck + the 3 new rows/tests)
mypy                Success: no issues found in 202 source files
ruff check          All checks passed!
ruff format --check 203 files already formatted
```

`prek run --all-files` was not rerun as a standalone command: both commits
passed every pre-commit hook (ruff, ruff format, mypy --strict, gitleaks,
protected files, provenance gate, fast pytest) with Passed.
`scripts/check_coverage.py` was not rerun: nothing was removed from any module
(a regex anchor, a docstring bullet, two tests) and the full suite is green.

## Version and CHANGELOG

No bump and no CHANGELOG edit: this round changes no output. The anchor leaves
every replacement byte-identical (the pinned digests above) and minor 4 is
documentation, so version 8 and the merged L.5n entry stay accurate.

## Questions

None.

## What I did not do

* No owner patches: no protected path touched.
* The recheck's two undocumented low-risk leaks (`path//nas.synth.lan/x` and
  `x\\nasbox\share` — a `//`/`\\` glued behind a word character) stay as they
  are; the brief limits this round to N1, minor 4 and the report claim.
* No pipeline reordering and no `_EMAIL` change (the minor 4 fix option).
* No touch to `tests/fixtures/recorded/`, `_URL`, `_PERCENT_URL` or the version.
