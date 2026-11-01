# WP-R.2b report — behaviour specification: structure model

| | |
|---|---|
| Branch | `wp/R.2b-structure-spec` (off `main` at `abf0853`) |
| Deliverables | `docs/spec/structure.md`, `docs/spec/vectors/structure-{firmware,units,parse,index,locks,diff}.json`, `docs/spec/vectors/cfmt-render.json`, seven `LC-R.2b-<n>` entries appended to `LIVE-CHECKS.md` (six at first submission, +LC-R.2b-7 on re-run), this report |
| Written | 2026-11-01, spec team (R.2b), parallel with R.2a/R.2c; no file outside the deliverable list touched |

## Rule counts per tag

`docs/spec/structure.md` carries **50 numbered rules** (`SR-*`). Primary
tag (the first tag on each rule line), counted mechanically:

| primary tag | rules |
|---|---|
| [D] documented (cited by page/section; 3 of them "D-derived") | 27 |
| [O] observed (capture / live-check / shape observation) | 8 |
| [R] Config-analysis note restated | 1 |
| [I] inferred | 3 |
| `[policy]` prescriptive spec decision (premises tagged inside) | 10 |
| `[contract]` clean in-repo input (session contract, contract-gate list, rework proposal) | 1 |

Beyond primary tags: **[I] appears in 17 places** — 11 rules, the four
[I] rows of the unit-category table (§5.4), and two inline claims — served
by **six new live-check ids** (`LC-R.2b-1..6`) and by **naming five open
existing entries instead of duplicating** (F#8, F#21, F#28, LC-A.8-1,
LC-A.8-2 re-asked as LC-A.12-7). (Counts superseded by "Post-fix census"
in the re-run section: 10 [I] headers, LC-R.2b-1..7.) **[D] page/section citations appear in
over 40 places** including premises inside policy rules; **[R]** premises
(the format/unit census restated from the Config-analysis notes) in 7;
**[X] in 0** — the two candidate [X] claims did not survive verification
(dispositions below).

## Old-code-only rules: dispositions

Every behaviour whose only traceable source was the pre-rewrite code was
either labelled [I] with a live check (naming an existing entry where one
already asks the question) or dropped.

| rule (spec id) | disposition |
|---|---|
| firmware string/list duality, non-numeric parts, fail-open floor, floor=7.0.0 (SR-2.1/2.2/2.3) | [I] + **LC-R.2b-1** |
| firmware 11-15 reports 8.x.y; `majorVersion` interplay | no source found in any allowed input at all; recorded as an explicit non-rule: classification is `miniserverType` only [D]; claim parked in **LC-R.2b-1** |
| capital `LastModified` tolerance (SR-1.9) | [I] + **LC-R.2b-2** (the documented/real `squareMeasureligh`/`squareMeasure` pair gives the survey its anchor) |
| bare-number `jLocked` acceptance (SR-6.3) | [I], named in **F#28** (existing entry — not duplicated) |
| list-valued `states` entries (SR-1.2) | [I] + **LC-R.2b-5** |
| whole-document depth of the uuid/credential walks (SR-4.2, SR-7.1) | [I] + **LC-R.2b-6** |
| jalousie "manual / automatic / all" lock bits | **dropped as structure data** — no source in any allowed input; explicit non-rule that the operating-unit flag `isAutomatic` is not a lock flag [D v17 p. 87]; reachability question kept alive in **LC-R.2b-4** |
| UTF-8 + latin-1 byte fallback (SR-1.10) | kept as prescriptive policy `[policy]`; the code-page doubt rides on existing **F#8** (not duplicated) |
| "[X] the web client decodes the same way" (byte fallback) | **dropped** — I could not verify it in the allowed other-client source, so the claim was removed rather than carried |
| "[X] printf flag set as other matchers use it" (SR-5.1) | claim not re-verified in a client, so removed; SR-5.1 first stood as [I] by C analogy, final re-tag (re-run, finding 6): **[D + policy, from R]** — the wider grammar is a prescriptive acceptance that never executes |

## Open [I] rules with live-check ids

LC-R.2b-1 (firmware shapes/floor/11-15 claim — volunteers per generation),
LC-R.2b-2 (key-spelling survey), LC-R.2b-3 (unit-suffix census: pins the
four [I] rows of the §5.4 table — illuminance/irradiance, coordinate
degrees, `MWh`, time suffixes), LC-R.2b-4 (cover-lock reach — volunteer),
LC-R.2b-5 (list-valued states), LC-R.2b-6 (walk depth). Named-not-duplicated:
F#8, F#21 (half), F#28, LC-A.8-1, LC-A.8-2 / LC-A.12-7.

## Vector inventory and how expected values were produced

`docs/spec/vectors/` (all files parse with `python3 -m json.tool`; shapes
follow the R.2 convention stated in `RUN-R.2b.md` / `RUN-R.2a.md` —
R.2a had not landed a convention file at write time).

| file | layer | cases | how expected values were produced |
|---|---|---|---|
| `structure-firmware.json` | structure | 29 | hand-derived from SR-2.1-SR-2.5; timestamps = base 1230768000 + ms/1000, computed with two interpreters (system python3.9 + `uv run python` 3.14), overflow guard reproduced (ValueError) |
| `structure-units.json` | structure | 25 | hand-derived from the SR-5.1-SR-5.5 definitions (removal order, `%%` collapse, token rules) |
| `cfmt-render.json` | cfmt | 14 | C-printf semantics; every rendered value produced twice by independent tools — `LC_ALL=C printf` and Python's percent formatter — both recorded below; placeholder rows apply the documented N-decimals reading |
| `structure-parse.json` | structure | 29 | projections hand-derived from the parse rules over synthetic inline documents (28 at first submission, +SP-29 on re-run) |
| `structure-index.json` | structure | 19 | hand-derived walks over inline synthetic documents (18 at first submission, +SI-19 on re-run) |
| `structure-locks.json` | structure | 28 | bit decode straight from the documented bit numbers; lock decode from SR-6.3 |
| `structure-diff.json` | structure | 12 | hand-derived over inline document pairs |

Spot-verification (three+ values reproduced by a second tool):
`%.1f 1234.567 → 1234.6`, `%.0f 417.6 → 418`, `%5.2f 7.5 → ' 7.50'`,
`%1.3f 230.4567 → 230.457` — `printf` and the percent formatter agree.

Commands used for the value computations (throwaway shell/stdlib only,
nothing committed, nothing run in any old project's environment):

```bash
LC_ALL=C printf '%.1f|%.1f|%.0f|%.3f|%.3f|%f|%.0f|%5.2f|%-5.2f|\n' \
  21.5 1234.567 12.34 2.5 230.4567 1.5 417.6 7.5 7.5
uv run python -c 'print("%.1f|%.1f|%.0f|%.3f|%.3f|%f|%.0f|%5.2f|%-5.2f|" \
  % (21.5, 1234.567, 12.34, 2.5, 230.4567, 1.5, 417.6, 7.5, 7.5))'
# timestamps: python heredoc computing datetime.fromtimestamp(1230768000 + ms/1000, utc)
# on the base, on +86400000 ms, and on the overflow value (ValueError -> no value);
# run twice (system 3.9 and uv-managed 3.14), identical results.
# The vector files were validated per file with
#   for f in docs/spec/vectors/*.json; do python3 -m json.tool "$f" >/dev/null || echo FAIL; done
# because the system python3 (3.9) rejects the multi-file --quiet form of the
# RUN-file command; the loop is equivalent.
```

## Provenance hygiene

- Sources used: *Structure File* v16/v17 text exports (page/section cites),
  *Communicating with the Miniserver* v16 (page cites; text extracted to a
  temp dir, not committed), the Config-analysis RE notes (restated, the
  three excluded notes never opened), `LIVE-CHECKS.md` entries, the
  2026-10-18 read-only captures (**shapes only** — no id, name, serial or
  value copied), the in-repo research notes by section, `docs/contract.md`,
  `docs/provenance/contract-gate.md`, the rework proposal's design rules,
  and the current merged layer read strictly as fact input (nothing
  quoted, no identifiers reused).
- The 2026-10-18 capture of the reachability reply contains a real serial:
  only its *shape* (field names, four-part version) is used here.
- No Python or other code files written; no code quoted; the words the
  clean-room gate forbids appear nowhere in the deliverables (grep below).

## Commands run (verification)

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv run python scripts/provenance/citations.py docs/spec
grep -rniE '<the clean-room forbidden-word pattern exactly as printed in
docs/rework/queue/RUN-R.2b.md>' docs/spec/structure.md docs/spec/vectors/structure*.json docs/spec/vectors/cfmt*.json
python3 -m json.tool --quiet docs/spec/vectors/structure*.json docs/spec/vectors/cfmt*.json
git log --oneline  # every hash cited here checked against it
```

Results (this branch): all green; the citations lint prints nothing; the
forbidden-word grep is empty; every vector file parses. `scripts/__pycache__`
rewrites produced by the first prek run were restored with
`git checkout -- scripts/__pycache__` per the known A.1 artifact and are
not part of any commit.

## Re-run after REVIEW-R.2b

`REVIEW-R.2b` (tip `d97a46a`) returned **NOT MERGED** with six PROBLEM
findings. Findings 1–10 are fixed here as new commits on top of the
original `a23bde8` (no history rewritten); the review's "Verified green"
items were not re-touched.

### Per-finding changes

| # | what was changed |
|---|---|
| 1 | `cfmt-render.json` `CR-12` now uses the invented reading `1234.567` → `"1234.6kWh"` (verified with `LC_ALL=C printf` and Python's `%`); the source line keeps the [O] observed-format claim and says "value invented". The three command-transcript lines in this report no longer carry the captured value. Sweep below. |
| 2 | The four credential cases (`SI-12/13/14/17`) feed `states` as the documented name-to-uuid **map**, so a spec-faithful R.3 build creates the bindings and the redaction expectations are reachable. The file note was rewritten: no harness pre-processing; the map values are placeholder tokens (`<uuid-code>` etc.) — opaque strings, the same input shape a real file delivers — needed only because the repository guard declines quoted uuid-like text beside credential-shaped keys. |
| 3 | SR-4.2 now pins the tie-break: the owner of a doubly-bound state uuid is the **lexicographically smallest file key** (key-text order; no JSON-key-order dependence, so Python and Go agree) [policy]. `SI-11` became `SI-11-state-owner-earliest-key` with the concrete key `"11111111-2222-3333-4444555555555555"` as `expect`. Lane-wide: no `expect` string anywhere carries ≥ 4 words. |
| 4 | SR-4.3 rewritten: exactly two recognised shapes — the 35-character device shape `8-4-4-16` [O capture] and the 42-character **fixture shape** `8-4-4-4-18` used throughout `tests/` [policy] — and the RFC shape is deliberately **not** recognised [policy: a leading RFC match would truncate the 42-character fixture ids, the exact drift the review caught]. The unsatisfiable "preferred when both match" sentence is deleted; mutual exclusivity is stated where it actually sits (the device shape needs a hex digit exactly where the fixture shape carries its fourth dash). `SI-03` now accepts the fixture shape whole; `SI-04` (the 40-character `8-4-4-4-16` string, matching neither shape wholly) expects `null`; new `SI-19` pins the RFC rejection. |
| 5 | SR-3.1 records the `userRights` contradiction in the open: a list of permission strings [D v17 p. 10] versus the captured device's **integer bitmap** [O capture 2026-10-18], undismentioned by any document. Disposition: keep the delivered value — an integer survives whole (bits NOT decoded), a list is filtered to strings, anything else becomes empty. New **LC-R.2b-7** asks the shape per generation and the bit meanings. `SP-25` keeps pinning the list form; new `SP-29` pins integer preservation (invented value 5). |
| 6 | `I` dropped where the substance is D/O/[R]/policy: `SR-4.3` → `[D + O + policy]`, `SR-4.4` → `[D-derived + policy]`, `SR-5.1` → `[D + policy, from R]` (the wider grammar is a prescriptive acceptance, classification never executes). Every header still carrying `I` now names its anchor **in the header line** (`SR-1.9`, `SR-2.1`, `SR-2.4`, `SR-6.3`, `SR-7.1` gained inline anchors for the mechanical check). Result of `grep -nE '^- \*\*SR-[0-9.]+ \[[^]]*\bI\b[^]]*\]' docs/spec/structure.md`: **10 headers, 0 without an `LC-`/`F#` anchor**. |
| 7 | SR-3.4: `defaultRating` is cited under rooms only [D v17 p. 12]; the typed category object carries no rating field, and the rule says so explicitly so the rooms citation cannot be stretched. |
| 8 | §5.2 gained the missing clause: a conversion carrying no precision behaves as C's printf — six decimals for `f e E g G a A`, no decimal point for the integer conversions. `CR-04` is now derived, not hoped. |
| 9 | The legend defines `[policy]`; no cross-lane rename (the three-lane fold stays an R.6 item). |
| 10 | The stray blank line after `## Settled` in `LIVE-CHECKS.md` is gone. |
| 11 | (optional, taken) The legend notes `dataclass` and `None` as sanctioned contract vocabulary, like `last_modified`/`controls`. |

### Capture-value sweep (finding 1)

Every float literal and quoted name-like token was extracted from the
private 2026-10-18 capture notes and files under the live-capture tree
(131 tokens) and each was grepped verbatim (`grep -F`) over all ten
deliverable files. Findings: the `CR-12` meter reading named in the
review was the **only** genuine captured reading present (one vector
case + this report's three transcript lines — all fixed); the other 44 hits are generic
vocabulary ("model", "local", "secured", …) and dotted substrings of
version numbers and rule ids ("1.1" inside `SR-1.1`, "2.2" inside
`SR-2.2`) — reviewed one by one, no captured name, id or value. The
provenance claim "shapes only — no id, name, serial or value copied"
was therefore untrue at first submission and is true again after this
re-run.

### Post-fix census (finding 12)

- 50 rules, contiguous `SR-1.1`–`SR-8.4`, each defined once. Primary
  tags unchanged: [D] 27 (3 of them D-derived, 1 tagged D/O), [O] 8,
  [R] 1, [I] 3, [policy] 10, [contract] 1.
- Rule headers carrying `I` anywhere in the tag list: **10** (was 12);
  every one names an `LC-`/`F#` anchor in its own line.
- The §5.4 table carries 4 `[I, LC-R.2b-3]` cells; body-internal `[I…]`
  claims each cite their anchor in the same or the following line.
- New live-check ids this re-run: **LC-R.2b-7** (`userRights`); the
  lane now owns LC-R.2b-1..7.

### Vector suite after the re-run

Case counts: firmware 29, index **19**, parse **29**, locks 28,
units 25, cfmt 14, diff 12 — **156 cases total** (was 154: +`SI-19`,
+`SP-29`; `SI-11` renamed; `SI-03`/`SI-04` re-pinned; the credential
cases reshaped). All seven files parse with `python3 -m json.tool`;
ids unique; exactly one of `expect`/`error` per case; no `expect` is
prose.

### Commands re-run on the re-run tip

`scripts/provenance/citations.py docs/spec` — prints nothing; the
forbidden-word grep over the deliverables **plus only the added
`LC-R.2b-*` block** of `LIVE-CHECKS.md` — empty (the file's pre-existing
port-history lines are main-side text, outside this lane); every vector
file parses; `ruff check` and `ruff format --check` pass; `mypy` strict
clean; `pytest -q` **1774 passed**; `check_coverage.py` OK (43 modules
> 95 %); `prek run --all-files` every hook Passed — with
`PYTHONDONTWRITEBYTECODE=1` the known `scripts/__pycache__` rewrite did
not occur and nothing needed restoring.

### Merge note

`LC-R.2b-1..7` stay above `## Settled`; `LC-R.2b-7`'s final line is
exactly `- **Result:** open`, per the anchor-merge trap rule
(`REVIEW-R.2c.md` §Second pass item 7). The expected merge resolution is
unchanged: keep all of main's `LC-R.2a-*` / `LC-R.2c-*` entries plus all
seven `LC-R.2b-*`, verify byte-exactly.

## What R.3 needs first

1. `docs/spec/structure.md` §1 (parsing contract) and §4 (controls/index)
   are the load-bearing sections; the session-contract placeholder
   (`last_modified`, `controls`) is satisfied by §9 — implement those and
   the diff (§8) first, they unlock the supervisor's reload path.
2. The three pinned tables (§5.4 units, SR-6.1 bits, SR-7.1 credentials)
   are data, not code — generate or pin them per §5.5; each cell carries a
   tag or an LC id, keep that in the data.
3. `defaultRating` is the one typed field the old model lacked (§9);
   ship it additively.
4. Do not resolve sunrise/sunset units (LC-A.8-2 open), do not classify
   generations from version numbers (SR-2.4), do not model manual/auto/all
   cover locks (SR-6.5), do not decode the `userRights` bitmap
   (SR-3.1, LC-R.2b-7 open), and route every redaction through the single
   hook (SR-7.6) when CG-3 passes.
5. The `LC-R.2b-*` entries are all surveys the owner or volunteers can run
   read-only; none blocks the implementation — every [I] rule fails open
   or is insurance.
