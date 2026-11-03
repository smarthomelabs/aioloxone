# REVIEW-F.10 — controls spec (S-52…S-76 + S-9 controls part)

Branch `wp/F.10-controls-spec` @ `69f7c55`, base `cdcfdce`, 19 commits,
reviewed on `review/F.10-findings` in `.wt/review-F.10`. Spec package:
prose + JSON vectors only; no code touched.

## Findings (ranked)

1. [PROBLEM] LIVE-CHECKS.md:1857-1862 — the *Settled* section is textually
   corrupted and the report misdescribes the edit. The paragraph that
   opened *Settled* on the base was not rewritten in place: a corrected
   copy now opens the section (LIVE-CHECKS.md:1802-1810), while the
   **original paragraph still dangles, glued mid-sentence to the last
   bullet of the *new* Settled entry LC-F.10-3**:
   `…is-off rules ride on that anchor.None yet — the fork's 2026-09-10
   live run settled no `F#` entry from the list above … move the entry
   here.` The diff's single deletion is that paragraph's first line
   (`-None yet — the fork's 2026-09-10 live run settled no `F#` entry
   from the`); the rest of it survived inside the LC-F.10-3 entry, so
   the report's claim "the same paragraph minus *None yet —*, extended"
   (WP-F.10.md:63) is not what the file contains, and a *Settled* entry
   — the class of entry the owner stops re-checking — ends with a
   sentence that asserts the opposite of the entry above it. No earlier
   text was destroyed and nothing crossed the Open/Settled boundary, so
   the fix is purely subtractive: end the LC-F.10-3 Result line at
   "…ride on that anchor." and delete the residual
   "None yet — … move the entry here." block (1857-1862).
2. [PROBLEM] cross-lane quote breakage —
   `git show wp/F.6-framing-and-text-replies:docs/spec/protocol.md`
   line 529 quotes this package's side verbatim: *"the sibling controls
   spec treats a `to` bound of 1440 as legal, \"bounded by 1440\"
   (`controls/daytimer.md`)"* — but this branch deleted that phrase
   (daytimer.md:41-47 now delegates the domain to protocol.md §9.4
   instead of stating it). After both wave-1 packages merge, in either
   order, F.6's §9.4 [P] basis quotes text that exists in no tree. The
   forward direction is fine — daytimer.md:45 and :123 *cite* §9.4
   (which exists at wp/F.6 protocol.md:526, matching on
   closed-domain/`24:00`/no-wrap) and do not restate it. F.10 cannot fix
   F.6's file; fix is orchestration: before F.6 merges, re-point its
   line 529 quote at the new delegation sentence ("the minutes domain
   (closed, 0–1440 inclusive)"), or restore a compatible phrase in
   daytimer.md. Do not merge the two halves without this reconciliation.
3. [PROBLEM] docs/rework/reports/WP-F.10.md:144-147 — vector counts
   wrong against the artifacts. Actual: lighting-inputs **39** (base
   **25**, not "was 26" — and 26+14 contradicts the stated 39),
   shading-security-intercom **37** (not 36), climate **32**,
   energy-audio-weather-system **43**; new case ids total **27**
   (14+5+4+4), no duplicates, none removed. Fix: restate the four
   counts and the base count from `json.load(...)['cases']`.
4. [SUGGESTION] docs/spec/vectors/controls-lighting-inputs.json:212 —
   `ctl-lt-014`'s `current` ends "regression pin, see report §5.1": an
   unresolvable report reference introduced by commit 48ac577, exactly
   the class S-56 removed. Fix: cite "lighting.md §Turn-on planning"
   (or README §Value reading rule 1 / owner decision N7), or drop the
   clause.
5. [SUGGESTION] LIVE-CHECKS.md:1802-1810 (Settled intro) — the intro
   sources all three restatements to
   `docs/rework/research/01-current-state-audit.md` "live-verified rows"
   only. LC-F.10-1 and LC-F.10-3 map cleanly onto its §3.2 rows
   (alarm 2026-09-13; rescale 128→75, 1–2 % not off). LC-F.10-2's
   specifics (`speed` 50, `ventReason` 7, profile index −1) are **not**
   on the audit row; they are recorded in-repo in LC-A.11-6 itself
   (LIVE-CHECKS.md:1190-1193) and `docs/decisions/A.11-ventilation-model.md:19-23`
   — so the entry is supported, but the stated source is incomplete.
   LC-F.10-1 also adds "reproduced what the app showed" and "disarm
   cleared `armed`" beyond the audit row's wording (the latter is
   already an [O 2026-09-13] claim in base access-security.md, so it is
   recorded, just not in the cited file). Fix: cite LC-A.11-6 beside the
   audit in the intro (or in LC-F.10-2), and trim or attribute the two
   alarm embellishments.
6. [SUGGESTION] docs/spec/controls/energy.md:171-177 and vector
   `ctl-en-009` — SF v17 line 4825's own prose says "as JSON **array**"
   while the reply example on 4826-4848 is an **object**; the spec
   asserts "a JSON object, not a bare array [D …, the document's own
   reply example]" without acknowledging that the tagged document
   contradicts itself one line above the example. The
   not-an-object→no-forecast fallback already covers the risk; one
   honest sentence naming the contradiction makes the [D] tag
   unimpeachable. (Everything else in the rewrite verifies: keys and
   units at 4801-4822, `after` = day-after-tomorrow at 4810, seconds
   since 2009, `t` Unix seconds with the document's own
   1756072800/1756076400 example; and `periodValue`/`dayAfter` greps
   return **0 hits in both** StructureFile-v16.txt and -v17.txt, and v16
   carries no PVProductionForecast section — the package's strongest
   claim is true.)
7. [NIT][PRE-EXISTING] SF line-anchor drift in LCV2/climate citations
   (content verified correct in every case): mood-0-at-4155 is actually
   4161; presence bits cited 4146-4152 (base line) and 4149-4153 (new
   `ctl-lt-030` source) are actually 4151-4155; the inherited climate
   command anchors 3236-3241 (setComfortTolerance domain is at
   3254-3257), 3242-3250 (setAbsent* at 3258-3266) and 3301-3306
   (increasetemperature at 3306-3308) drift by 5-15 lines. Base
   anchors; new lines perpetuate them. Worth a one-time anchor sweep by
   whoever next owns these files.

## Verified independently (highest-risk first)

- **S-75 / PVProductionForecast** — re-read SF v17 §PV 4778-4850 in
  full: all state names, units and stamps match; the reply example is
  the object form quoted in `ctl-en-009`; Unix-seconds `t` confirmed
  against the doc's own example values (2025-08-24T22:00Z/23:00Z,
  re-derived). v16+v17 grep: `periodValue`/`dayAfter` absent, v16 has no
  PV section → the "no structure-file version" claim holds (subject to
  finding 6's wording note).
- **S-57 Settled restatements** — LC-F.10-1/2/3 each map to a
  live-verified row of 01-current-state-audit.md §3.2 (or, for the
  ventReason-7 numbers, to LC-A.11-6/A.11 — finding 5); dates 2026-09-13
  / 2026-09-10 match the records and the base spec's own [O …] claims.
  The 128→75 anchor paraphrased as "midpoint … position 75 … 50 %" is
  faithful (0–255 consumer scale midpoint; audit asserts both
  directions). No uuids, device names or house data in the entries. The
  Settled *edit* itself is finding 1. LC-F.10-4/5 sit above `## Settled`
  (1739, 1770 < 1800) and each ends `- **Result:** open`.
- **Flag-bit and mask decodes** — SF 2393-2410 (5th bit = 0x10, bit 6 =
  0x20 heat, bit 7 = 0x40 cool; the doc's own 57648 example), §IRCv2
  3029-3036 + 3196-3201 capability names, mode table 3055-3063,
  §PowerUnit 6278-6296 (fuse Bit 1 = Output 1; deviceInfo Bit 1 =
  backup; `supplyTimeRemaining` 0 = unknown), §EFM 2640-2668 signs,
  §EM 2489-2491 (`activeUntil` "0 when active without end"), §WindowMonitor
  6227-6240 bits, §NFC 3905-3931 (output 0 = first factor, −1 denied,
  types 0-6/10 allowed, 7-9/11-13 denied). All re-derived with stdlib
  Python: packs 57648/57712/16764496/112/51216; unpacks 16→custom 0 none,
  48→custom 0 heat, 80→custom 0 cool, 112→custom 0 heat+cool; caps
  6→heat+cool, 1→unnamed, 0x42→heat+passive; fuse 0x0A→[1,3]; kelvin
  clamps 3000/4000; `activeUntil` 100→2009-01-01T00:01:40Z; NFC
  1735689600→2025-01-01T00:00:00Z; escapes `a%2Fb`, `100%25 sure`,
  `q%3Fx%23y`, `SET(Ap;Fav;4)` raw, `Küche 21°C` raw; rescale
  0.0/1.0/50.0/50.0 and at-/below-min → 0.0. Every matches the vectors.
- **S-58 / S-52 / S-53** — lighting.md:34-56 decision order moods →
  circuit levels → master → unknown with `[]` = *no mood information*
  (ctl-lt-006/007/021 agree with the prose; ctl-lt-006's source text is
  corrected); the README verbatim sentence matches the report's for-F.8
  quote character for character, and auth.md 3.5/§6 exist as cited; one
  range rule with no surviving raise/clamp pair (grep: only the README's
  historical note names the deleted pair; system.md's "never a raise" is
  a decode-path rule). Secured path: README §Secured controls +
  access-security.md (`jdev/sps/ios/{secHash}/{uuid}/{action}` matches
  auth.md:291) + `ctl-se-013`; intercom cites the shared rule; S-9 issue
  number gone, fact kept with [D §Intercom 3526 + O].
- **[I] discipline** — generic −1.0 sentinel deleted behind
  `analog_value`/LC-F.10-4 (§InfoOnlyAnalog 2933-2947 defines only
  `format`/`value` — verified); `setBrightness/0` retagged [I] LC-A.9-2
  (lighting.md:170, ctl-lt-017); daytimer window edges [I] behind
  `entry_covers_minute`/LC-F.10-5; every cited LC id
  (LC-A.9-1/-2/-5, LC-A.10-1/-3/-6, LC-A.11-1/-6/-8/-9, LC-A.12-2/-4/-9,
  LC-R.2c-1/-2) exists in LIVE-CHECKS.md.
- **Cross-lane** — daytimer.md cites, not restates, protocol.md §9.4;
  §9.4 exists on wp/F.6 and matches (finding 2 covers the reverse quote).
- **LC-R.2c-2 note (for F.11)** — true at current text: LIVE-CHECKS.md
  (LC-R.2c-2 doubt paragraph) still says the specs "keep the `, ` colour
  separator" while S-65 moved the default to the documented unspaced
  form (lighting.md:168-169, ctl-lt-013…015).
- **Scope/secrecy** — `git diff --name-only cdcfdce..HEAD` contains only
  `docs/spec/controls/*.md`, `docs/spec/vectors/controls-*.json`,
  `LIVE-CHECKS.md`, `docs/rework/reports/WP-F.10.md`; no protocol/auth/
  structure/transport edits; trailer grep empty; uuids all
  `00000000-0000-0000-000000000000000X` 8-4-4-16; only IP in the diff is
  RFC 5737 `192.0.2.1` (pre-existing vector); no NFC codes, no names.
- **Report claims that check out** — "1774 passed" (I ran it), citations
  0 hits, the three hygiene greps empty, four JSON files valid, prek 17
  hooks green after the first run's rewrite of the tracked
  `scripts/__pycache__` .pyc (tracked at base, untouched here; owner
  questions 3 and 4 both confirmed genuine and out of this WP's scope).

## Re-ran myself

- `uv run python scripts/provenance/citations.py docs/spec` → 0 hits.
- report's three hygiene greps (review-id/`#NNN`; RFC-shape uuid;
  forbidden words) → all empty.
- `python3 -m json.tool` on the four controls vector files → valid.
- `uv run pytest` → **1774 passed**, coverage 99 % (matches report).
- `uv run prek run --all-files` → run 1 fails "agent files in sync"
  (rewrites the base-tracked pyc); **run 2 → 17/17 hooks pass**
  (reproduces the report's claim once the pyc is left rewritten).
- vector-id diff base↔head (added/removed/dupe analysis) → finding 3.
- all numeric vectors above re-derived with `python3` (stdlib only).

## Verdict

Findings 1 and 3 are inside files this package owns and contradict its
own report; finding 2 must be reconciled with WP-F.6 before either merge
lands the dangling quote. Everything substantive in the package — the
S-75 rewrite, the Settled facts, every flag/mask/vector, the S-52/S-53
rules, the [I] discipline — verified against the documents and
re-derivation. Fix 1 and 3 (both small, subtractive/report-only),
schedule 2 with F.6, and this is a merge candidate.

NOT MERGED

---

## Second pass (delta `69f7c55..f64dc19`, branch `review/F.10-findings-b`)

Scope per orchestration: the delta and the merge surface only. First pass
above unchanged. Merge base `cdcfdce`; `main` = `526baea` (contains WP-F.1
`f0aa599`, WP-F.6 `771be87`, **and WP-F.9 `1d9796d` — LC-F.9-1 is already
on `main`, contrary to the orchestration note that it "will also be
merging"**). Delta: 5 files; every hunk maps to findings 1, 3–6 (the
Cross-lane note 1 edit is the finding-2 reconciliation record inside the
round-1 report scope — the branch touches no `protocol.md`).

### Verdicts on the first-pass findings

1. **Settled corruption — FIXED, purely subtractive.** LC-F.10-3 ends at
   "…is-off rules ride on that anchor." with nothing glued after it, and is
   the last line of the file (1863 lines). `grep -n 'None yet'
   LIVE-CHECKS.md` → empty. *Settled* reads coherently: rewritten intro →
   LC-F.10-1 → LC-F.10-2 → LC-F.10-3. Deletion-side audit
   (`git diff cdcfdce..HEAD -- LIVE-CHECKS.md`, numstat **123/5**): all 5
   deleted lines are the original paragraph verbatim —

   > None yet — the fork's 2026-09-10 live run settled no `F#` entry from the
   > list above (it covered other areas and items 1–4 could not be tested on that
   > installation). When a result comes in, replace **Result:** with the dated
   > outcome block (skill `live-check`, `reference/entry-template.md`) and move
   > the entry here.

   — and nothing else on the deletion side; the attribution edits
   (74c3de2) are purely additive against `cdcfdce` (they fix lines this
   branch itself added). The whole branch-wide diff is one hunk at line
   1736+: no earlier entry touched. LC-F.10-4 (:1739) and LC-F.10-5
   (:1770) sit above `## Settled` (:1800), each ending `- **Result:**
   open`; nothing crossed the Open/Settled boundary.
2. **F.6 dangling quote — RECONCILED, on `main`.** `git show
   main:docs/spec/protocol.md` §9.4 (re-pointed by `8272b80`) no longer
   quotes "bounded by 1440"; it now says "the sibling controls spec
   delegates the minutes domain to this section (its 'Window bounds'
   paragraph in `controls/daytimer.md` points here as the rule instead of
   restating a bound)" — which is exactly what this branch's
   `controls/daytimer.md:40-46` does ("the rule is **protocol.md §9.4**
   and this spec does not restate or re-decide it", incl. the `to`-
   exclusive tiling §9.4 cites). The branch correctly edits neither file.
3. **Report counts — FIXED.** Recomputed with `json.load(...)['cases']`
   at `cdcfdce` and HEAD: lighting-inputs **25→39**,
   shading-security-intercom **32→37**, climate **28→32**,
   energy-audio-weather-system **39→43**; added ids exactly
   `ctl-lt-021…031`+`ctl-in-006…008`, `ctl-sh-015`+`ctl-se-013…016`,
   `ctl-cl-029…032`, `ctl-en-009…012` = **27 new, 0 removed, no
   duplicates**. Matches the report's §Vectors and round-1 Finding 3.
4. **`ctl-lt-014` citation — FIXED.** `current` now cites "lighting.md
   §Turn-on planning with README §Value reading rule 1 (owner decision
   N7)": `lighting.md:176` `### Turn-on planning` exists; README §Value
   reading (`README.md:127`) rule 1 carries the N7 0 %-is-sent rule
   verbatim. "see report §5.1" is gone and `grep 'report §' docs/spec/`
   is empty across all vectors.
5. **Attributions — FIXED (true against in-repo records; two nits).**
   LC-A.11-6 (:1176) carries the 2026-09-13 ventilation record — "a timer
   set `speed` 50 with `ventReason` 7 [O, fork F#2/F#3, *CONFIRMED
   NEGATIVE 2026-09-13*]" (:1187-1189) — and the profile-index claim is
   borne by the same record's "Not yet shown: that a *profile* index (not
   `-1`) behaves the same" (:1189-1190) plus ventilation.md:46 `[O
   **LC-F.10-2** used −1]`. LC-F.10-1's read-back and disarm claims are
   carried by the [O] record in `access-security.md` §Alarm: "settles the
   mode mapping … read back from `armed` + `disabledMove`; a larger suite
   had previously encoded the opposite guess" (:26-28), "either disarms
   `off` [O LC-F.10-1]" (:39-40), and the dated trust line at :187; SF
   v17 1097-1112 independently documents the `delayedon/{0,1}` argument
   table [D]. *Nit 5a:* the record is tagged `[O **LC-F.10-1** settled…]`,
   not literally "[O 2026-09-13]" — the reference names it descriptively;
   reword on next touch. *Nit 5b:* LC-F.10-2's "profile index −1" is
   backed indirectly (the "(not `-1`)" parenthetical); cite it explicitly
   when convenient.
6. **Array-vs-object contradiction — FIXED, verified firsthand against
   `~/Library/Caches/pyloxone/StructureFile-v17.txt`:** line 4825 reads
   "Current predictions as JSON array (24 per day, for each hour):" and
   the example printed directly beneath (across the page break) is the
   day-keyed object `{"today":[…],"tomorrow":[…],"after":[…]}` — the
   self-contradiction is real and one line apart, exactly as `energy.md`
   (:171-177) and `ctl-en-009`'s source now state. The example rules; the
   not-an-object → *no forecast* fallback text in `energy.md` is unchanged
   and unweakened.

### Merge surface

`git merge-tree --write-tree main HEAD`: **exactly one conflict —
LIVE-CHECKS.md**; all 16 other branch files merge clean, and the file-list
intersection with `cdcfdce..main` is only `LIVE-CHECKS.md` (F.1 touched
`scripts/provenance`+interface snapshots, F.6 `protocol.md`/framing
vectors, F.9 `structure.md`/structure vectors — zero overlap with this
branch's controls files).

Conflict shape (corrects the orchestration's prediction): the conflict is
**not** at `## Settled` itself — main kept the base "None yet" paragraph
untouched, so the branch's Settled-intro replacement auto-merges; the
single conflict region is the **Open-tail add/add just before the
`## Settled` anchor**: main added LC-F.6-1 + LC-F.9-1 there, this branch
added LC-F.10-4 + LC-F.10-5 at the same append point.

Resolution — keep both, main side first:

1. Ordering in the Open tail: `LC-F.6-1`, `LC-F.9-1` (main, keep
   verbatim), then `LC-F.10-4`, `LC-F.10-5` (branch). This matches both
   merge chronology and ascending ids, and keeps main's line ordering
   stable. Delete only the three marker lines; both sides end with
   `- **Result:** open`, which is part of each entry, not a marker.
2. **Anchor trap:** every entry here ends with the identical line
   `- **Result:** open` (63× on `main`), and git used one such line as
   shared context, so the final Result line of LC-F.10-5 sits *outside*
   the `>>>>>>>` region. Anchor on the unique `### LC-…` headings, never
   on Result lines, or an entry loses or duplicates its Result.
3. Settled: take the branch's auto-merged version wholesale (rewritten
   intro + LC-F.10-1/2/3); do **not** re-insert main's "None yet"
   paragraph anywhere — that re-creation is precisely the round-1
   corruption. LC-F.10-3 stays the last line of the file.
4. Post-resolution checks (all verified green on the pre-merge trees):
   `grep -n 'None yet' LIVE-CHECKS.md` empty; `grep -c '^## Settled'` = 1;
   each of LC-F.6-1/9-1/10-4/10-5 present exactly once and ends
   `- **Result:** open`; LC-F.10-1/2/3 below `## Settled`; file ends at
   LC-F.10-3's anchor line.

### Round-1 report section vs artifacts (accuracy re-audit)

Two nits, one stale number; no false claim about the artifacts themselves:

- **Stale numstat:** the section cites `117\t5` for `git diff --numstat
  cdcfdce..HEAD -- LIVE-CHECKS.md`. That is the true value **at
  `cc8072f`**; at HEAD (after 74c3de2's six additive attribution lines) it
  is **123/5**. The claimed deletion-side proof ("every one of the 5
  deletion-side lines…") still holds at HEAD — verified independently
  above. Fix the number (or date it) on the merge commit or next touch.
- **Quote dash:** the "verbatim" LC-F.10-3 Result blockquote differs from
  the file only in the leading list marker ("–" vs the file's "-");
  byte-identical otherwise (checked programmatically).
- All other round-1 claims verified true: counts and id sets, removed =
  none, "LC-F.10-3 is the last entry of the file", `ctl-lt-014`
  replacement, finding-2 "no edit here" (branch touches no
  `protocol.md`), finding-6 wording, "1774 passed, coverage 99 %".

### Re-ran myself (second pass)

| Check | Result |
|---|---|
| `git diff --numstat cdcfdce..HEAD -- LIVE-CHECKS.md` + deletion-side audit | 123/5; deletions = the 5 paragraph lines only |
| `grep 'None yet' LIVE-CHECKS.md`; boundary + Open/Settled placement | empty; LC-F.10-4/5 open above, LC-F.10-1/2/3 settled below; LC-F.10-3 last |
| vector counts at `cdcfdce`↔HEAD via `json.load` + id diff | 25→39, 32→37, 28→32, 39→43; +27/−0/dupes 0 |
| `ctl-lt-014` headings; `grep 'report §' docs/spec/` | both headings exist (lighting.md:176, README.md:127 rule 1); grep empty |
| SF v17 :4825 vs example (`~/Library/Caches/pyloxone/StructureFile-v17.txt`) | "as JSON array" one line above object example — contradiction confirmed |
| SF v17 1097-1112 alarm argument table | documents `delayedon/{0,1}` = arm w/o/with movement [D] |
| `main` §9.4 vs branch `daytimer.md` "Window bounds" | "bounded by 1440" gone from main; delegation matches §9.4's description |
| `git merge-tree --write-tree main HEAD` | one conflict: LIVE-CHECKS.md (Open-tail add/add); everything else clean |
| `uv run python scripts/provenance/citations.py docs/spec` | 0 hits |
| hygiene greps (id-leak / full-UUID 8-4-4-4-12 / fork-words) | all empty (vector uuids are 8-4-4-16 sentinels only) |
| `python3 -m json.tool` ×4 vector files | all valid |
| `uv run prek run --all-files` | 17/17 Passed (2nd run; 1st "failure" = tracked pyc, restored) |
| `uv run pytest` | 1774 passed, coverage 99 % |
| trailer grep `cdcfdce..HEAD` | empty |

### Second-pass verdict

Findings 1 and 3–6 are fixed and verified against the artifacts; finding
2 is reconciled on `main`. Nits (stale `117\t5` numstat, en-dash quote
marker, descriptive "[O 2026-09-13]" tag name, indirect −1 citation) are
report-wording polish for the merge commit or next touch — none changes
an expectation, a protocol claim or a Settled fact. Merge per the
resolution above.

MERGE-CANDIDATE
