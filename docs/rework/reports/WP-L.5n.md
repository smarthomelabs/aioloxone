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
