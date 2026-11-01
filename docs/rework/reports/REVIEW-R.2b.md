# REVIEW-R.2b — structure-model behaviour spec and vectors: NOT MERGED

Branch `wp/R.2b-structure-spec`, tip `a23bde8` (one commit, base `abf0853`),
reviewed from a detached worktree at that tip. `main` at review time:
`936365f` (R.2a merged at `6678ba6`; R.2c merged at `04d4984`). Decision:
**NOT MERGED** — six PROBLEM findings, all inside this lane's own files
(five in the vectors, one shared spec-text/vector): the vector suite as
committed cannot be executed by a spec-faithful R.3 implementation (two
cases contradict the spec's own rules, one expects prose, one expects a
value no documented rule produces), one captured device value was copied
into a committed fixture, and three `[I]` rules carry no evidence anchor.
This review is stacked on the tip as `review/R.2b-findings`; it does not
touch `wp/R.2b-structure-spec`.

## Findings

1. `[PROBLEM]` `docs/spec/vectors/cfmt-render.json:75-76` (`CR-12`) — the
   fixture value `6792.2xx` (full value redacted here post-review; it
   was quoted in this first-pass text) is a **real captured reading**, present verbatim
   in the private 2026-10-18 capture (`…/pyloxone/live/README.md` —
   `"Val8":6792.2xx` on a Meter whose format is `%.1fkWh`). It contradicts
   the run file's invented-values rule and the report's own claim at
   `WP-R.2b.md:104-105` ("shapes only — no id, name, serial or value
   copied"); the same value also sits in the report's command transcripts
   at `WP-R.2b.md:78,86,88`. A committed energy reading from the owner's
   house in a public repo is the exact class R.2c finding 2 caught (the
   captured IP). **Fix:** invent the value (e.g. `1234.567` →
   `"1234.6kWh"`), keep the [O] "format observed" wording — the format
   string itself may stay — and update the three report lines.
2. `[PROBLEM]` `docs/spec/vectors/structure-index.json` note (4) and cases
   `SI-12/13/14/17` — the credential cases feed `states` as a JSON **list**
   of `{name, uuid}` records, the shape SR-1.2 (`structure.md:52-58`) says
   is *never* a state-name binding, and which `SP-17`
   (`structure-parse.json`) pins as skipped. A spec-faithful R.3 build
   therefore creates no bindings from these givens and the redaction
   expectations cannot pass; the note's workaround ("the harness builds the
   map from the records") asks the runner to pre-transform inputs, which no
   shared-vector convention allows (WP-R §5.4). The stated justification —
   keeping credential-shaped keys out of the repository — is void: state
   names like `lastcode` are not secrets (SR-7.1 and the shipped
   `CREDENTIAL_STATE_RULES` spell them out; AGENTS rule 2 protects the
   *values*, which are already placeholders). **Fix:** give `states` as the
   documented map `{"lastcode": "<uuid>", …}` in all four cases and rewrite
   the note.
3. `[PROBLEM]` `docs/spec/vectors/structure-index.json:135-146` (`SI-11`) —
   the `expect` value is prose, not data: `"the earlier file key of the two
   controls in the document's own key order"`. Machine-checked vectors
   cannot carry prose, and the tie-break behind it is not
   language-neutral: SR-4.2's "first writer wins" (`structure.md:285-287`)
   depends on JSON key order, which Python preserves and Go randomises
   (WP-R's language-neutrality rule). **Fix:** pin a deterministic
   tie-break in SR-4.2 (e.g. lexicographically smallest file key) and make
   `SI-11`'s `expect` the concrete key `"11111111-…-555555555555"`.
4. `[PROBLEM]` SR-4.3 / `SI-03` / `SI-04` (`structure.md:290-303`,
   `structure-index.json:19-29`) — three defects in the id-shape rules:
   (a) `SI-04`'s given is `8-4-4-4-16` (40 chars): neither documented shape
   matches it wholly, and a leading-match extractor returns the 36-char
   RFC prefix, so the whole-string `expect` is derivable from neither
   SR-4.3 operation; its id and source ("device shape preferred when both
   match") describe a case that cannot exist — `8-4-4-16` needs a hex digit
   at position 14 and RFC needs a dash there, so no string leading-matches
   both, and the sentence "The 35-character form is preferred when a string
   could match both shapes [O]" (`:302-303`) is unsatisfiable *and*
   mis-tagged [O] (no capture can observe a preference between mutually
   exclusive matches).
   (b) The 36-char RFC acceptance "[policy]: so synthetic test fixtures
   work" (`:294-295`) does not serve this repository's fixtures: the kit
   uses `8-4-4-4-18` (42-char) ids — 277 unique across `tests/` (e.g.
   `tests/fixtures/structure/fork-synthetic.json`,
   `tests/fixtures/controls/A.10.json`) — and the shipped extractor accepts
   35/42 and **rejects** 36 (`src/aioloxone/structure/index.py:53-56`,
   verified live: a 36-char RFC id yields no match). An R.3 built to the
   spec truncates every existing 42-char fixture id to a 36-char prefix —
   an unrecorded behaviour change against WP-R §6 drift rules.
   **Fix:** document the 42-char fixture shape (or migrate the fixtures and
   say so), delete or ground the preference sentence, and make `SI-03`/
   `SI-04` consistent with the final rule.
5. `[PROBLEM]` SR-3.1 (`structure.md:197-199`) types the current user's
   rights as "a list of permission strings" `[D]` and `SP-25` pins list
   filtering (`["Web", 7] → ["Web"]`), but the cited 2026-10-18 capture
   delivers `"userRights": 4294967295` — an **integer bitmap**. The
   doc-vs-device conflict is recorded nowhere (no LC entry, no contradiction
   note); under the spec's own file-real-first rule (SR-1.9) plus SR-1.4
   the real value is silently dropped from the typed view while the `[D]`
   tag hides the conflict. **Fix:** record the conflict (LC entry or an
   SR-1.9-style clause naming `userRights`), and state whether the bitmap
   is modelled, preserved raw, or explicitly out of scope.
6. `[PROBLEM]` Three `[I]`-tagged rules carry no LC entry and no existing
   evidence anchor, against AGENTS rule 8, README §4.4 and the report's
   claim that every `[I]` is served: `SR-4.3` (`:290`, `[D + O + I]`),
   `SR-4.4` (`:304`, `[D-derived + I]`), `SR-5.1` (`:356`, `[D + I]` — the
   wider C-grammar match is flagged `[I]` at `:367` with no entry).
   Mechanical count: 12 rule headers carry `[I]`; 9 name an `LC-`/`F#`
   anchor, these 3 name none. **Fix:** drop `I` from the headers where the
   substance is actually D/O/[R]/policy, or add the LC entry / name the
   existing anchor.
7. `[SUGGESTION]` SR-3.4 (`structure.md:218-223`) cites `[D v17 p. 12]`
   for cats carrying a "default-rating number", but p. 12 documents
   `defaultRating` under **rooms** only (the cats list is type/colour/
   colour-shade). Recite the citation to the rooms entry with an explicit
   inference for cats, or re-tag.
8. `[SUGGESTION]` `cfmt-render.json:25-28` (`CR-04`: `%f` → six decimals)
   is not derivable from §5.2, which never states the default precision of
   a precision-less conversion. **Fix:** add one clause to §5.2 ("a
   conversion without precision renders six decimals for `f`, as C's
   printf") — the vector is then non-vacuous instead of hopeful.
9. `[NIT]` Gate-6 tag verdict: the legend (`structure.md:14-25`) defines
   `[contract]` but **never defines `[policy]`**, which is the primary tag
   of 10 rules and appears 12 times in `docs/spec` (plus `[policy: …]`
   variants in vector sources). Add a legend line (or map it to an existing
   tag). Cross-lane fold for the R.6 reconciler (no fix here):
   R.2a introduced `[P]`, R.2c `[S]`, this lane `[policy]` — three spellings
   of the same "our own decision" tag must collapse to one.
10. `[NIT]` The `LIVE-CHECKS.md` diff adds a stray blank line after
    `## Settled` (the entries themselves are correctly appended above the
    heading; "append-only" otherwise holds).
11. `[NIT]` Language-neutrality: `dataclass` (`structure.md:97`) and `` `None` ``
    (`:142,144,153,266`) are Python spellings; `docs/contract.md` itself
    says "frozen dataclass", so this is borderline — either neutralise
    ("a frozen record", "absent/null") or record the contract vocabulary as
    the sanctioned exception, as the run file already does for
    `last_modified` / `controls` / `to_jsonable` / `defaultRating`.
12. `[INFO]` Report census: `WP-R.2b.md:23` says "[I] appears in 17 places
    — 11 rules"; the mechanical count is 12 rule headers carrying `[I]`
    (plus the four table rows at `:432-434`). The primary-tag table itself
    reproduces exactly: 50 rules, contiguous `SR-1.1`–`SR-8.4`, each
    defined once — 27 D (3 of them D-derived), 8 O, 1 R, 3 I, 10 policy,
    1 contract.

## Merge-conflict note for the re-run

`main` carries `LC-R.2a-1..3` then `LC-R.2c-1/2` appended immediately
above `## Settled`; this branch appends `LC-R.2b-1..6` at the same anchor,
so the merge conflicts there. Expected resolution: keep **all** sides (R.2a,
R.2c, then R.2b, all above `## Settled`). Apply the anchor-merge trap rule
recorded by the R.2c merge (`REVIEW-R.2c.md` §Second pass, item 7): both
sides' last entries end with the identical lines `- **Result:** open` +
blank + `## Settled`, so git folds that suffix outside the conflict —
verify the resolution byte-exactly: the merged file must contain all six
`### LC-R.2b-<n>` headers **and** each entry's `- **Result:** open`, plus
every main-side line. Also fold finding 10 (drop the stray blank line)
into the resolution.

## Verified green (re-runs by this review)

- **Package surface:** `git diff abf0853..a23bde8` touches exactly ten
  files: `docs/spec/structure.md`, the six
  `docs/spec/vectors/structure*.json` plus `cfmt-render.json`,
  `LIVE-CHECKS.md` (append-only apart from finding 10) and
  `docs/rework/reports/WP-R.2b.md`. Zero `.py`.
- **Gate 1 (no code, no old-project identifiers):** `citations.py
  docs/spec` prints nothing, and the lint is non-vacuous (it walks and
  scans all `docs/spec/*.md`; a planted old-project line hits, clean lines
  do not). The RUN-file forbidden-word grep over the lane's deliverables,
  the added LIVE-CHECKS entries and this report's findings lines is empty.
- **Citation spot-checks (18 rules vs the v17/v16 text exports):** p. 9
  `squareMeasureligh` misspelling, `lastModified`, `tempUnit` ✓; p. 10
  `miniserverType` 0–4 and no firmware-version field ✓; p. 11
  sunrise-seconds/sunset-minutes contradiction ✓; p. 12 cats/rooms fields
  and colour-shade "Since V17.0" ✓ (finding 7 excepted); p. 13 "(C-Style)"
  ✓; p. 15 mandatory fields + restrictions bit 0 ✓; p. 16 bits 1–5,
  `jLockable`, `hasControlNotes`, 11.3.2.11 ✓; p. 17 locked 0/1/2 and the
  empty-string note ✓; p. 17-18 statistic frequency/outputs/visuType ✓;
  p. 19 BinaryFormat 1.1.2009 ✓; p. 87-88 Jalousie `isAutomatic`, `locked`
  QI, `safetyActive`, `deviceState` 0/1/2 ✓; p. 90-92 `historyDate`,
  `codeDate`, history types 0–13 ✓; p. 142-143 window counts ✓; p. 155-157
  revision history ✓; Communicating v16 p. 8 step 1a `jdev/cfg/apiKey`,
  p. 10 `httpsStatus`, p. 25 `LoxAPPversion3`/`lastModified` ✓.
- **Capture-shape claims vs the 2026-10-18 capture:** 36/84 controls,
  22 field types / 29 texts, weather formats, `operatingModes` 0–11 and
  −1…−6, Jalousie `jLockable`+`jLocked` all reproduce; finding 1 is the
  single value-hygiene miss and finding 5 the single file-vs-doc conflict
  left unrecorded.
- **Vector re-derivations (independent):** all four cited `cfmt` values and
  `%5.2f`, `%-5.2f`, `%1.3f`, `%f`, `%d` agree across three independent
  printf implementations (`LC_ALL=C printf`, awk `sprintf`, Python `%`);
  firmware base `1230768000` → `2009-01-01T00:00:00+00:00` and `+86 400
  000` ms → next day (Python, BSD `date -u -r`, Perl); the overflow case
  `1000000000000000` ms genuinely raises (Python: "year 33697 is out of
  range") and the vector expects the error ✓; the locks bitmap decodes
  match a re-derived bit table for 0/1/2/12/16/32/3/18/63 ✓. All seven
  files parse; 154 cases (28/18/29/28/25/14/12 per file), ids unique,
  exactly one of `expect`/`error` per case; case counts match the report's
  table.
- **Dispositions:** 11–15→8.x.y parking is executed as a non-rule note in
  SR-2.4 with `LC-R.2b-1` ✓; the "[X] web client" claim is dropped ([X]
  appears only in the legend) ✓; the printf-flags claim is re-tagged [I]
  ✓ (finding 6 covers its missing anchor).
- **Anchors referenced exist:** `F#8`, `F#21`, `F#28`, `LC-A.8-1`,
  `LC-A.8-2`, `LC-A.12-7`, `LC-A.12-9`, `CG-3`.
- **Battery (review worktree at the tip):** `prek run --all-files` every
  hook Passed incl. gitleaks (the known tracked `scripts/__pycache__`
  `.pyc` rewritten by the local run was restored, never committed);
  `pytest -q` **1774 passed**; `check_coverage.py` OK (43 modules > 95 %);
  `ruff check` + `ruff format --check` pass; `mypy` strict clean; trailer
  scan `main..HEAD` empty; single commit subject
  `docs(spec): structure-model behaviour spec + vectors (R.2b)` per
  convention.

## Assessment

Request changes: findings 1–6. One is hygiene (a copied captured value),
four are vector-execution blockers (a spec-faithful R.3 cannot pass SI-11
through SI-17 as written, and SR-4.3 as written breaks the shipped fixture
kit), one is a process rule (unanchored `[I]`). All are contained in this
lane's own ten files; the spec's method, evidence tagging discipline and
the other 147 cases held up under re-derivation. On the re-run, expect the
known `LIVE-CHECKS.md` anchor conflict and apply the byte-exact
keep-all-sides rule above.

NOT MERGED
