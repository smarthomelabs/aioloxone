# REVIEW-F.9 — `wp/F.9-structure-spec` (structure spec fixes, S-33…S-51)

Reviewed in `.wt/review-F.9` (branch `review/F.9-findings` off
`wp/F.9-structure-spec` @ `3f7dcb6`) against base `cdcfdce` — 11 commits,
9 files, +1015/−155. Reviewed against the package
(`docs/rework/prompts/WP-F.9-structure-spec.md`), not the report.

## Findings (ranked)

1. **[PROBLEM] `docs/spec/structure.md:25-28` — `[P]` is defined here with a
   meaning that contradicts the `[P]` already merged on `main`.** The new
   legend line reads `"[P]" is pending — the claim's only current backing is
   this repository's own test assertion…`; on `main`,
   `docs/spec/protocol.md:28` defines `| **[P]** | Policy of this library (a
   decision, not a hardware claim)… |` and uses it that way ~100 times across
   `protocol.md`, `auth.md`, `transport.md`, `testing.md` (and
   `docs/spec/vectors/timebase.json:38` cites it as a derivation note).
   F.9 then tags `SR-7.1 [O + P + I]` (`structure.md:786,793`) and the F#21
   open item (`structure.md:972`) with the *pending* meaning, and the legend
   claims "WP-F.9 S-50 named the first case" — false repo-wide: R.2a's `[P]`
   predates it (and the nightly final state accepted `[P]` **as the policy
   spelling** for the R.6 fold). This is not a fourth spelling of the deferred
   "our own decision" fold — it is a *homonym*: the same token with a second,
   conflicting definition, which silently changes what R.6's fold must
   reconcile and misleads every reader of the six merged spec files. The
   package prompt did say "S-50: retag [P]", but with `[P]` already fixed as
   *policy* on `main`, the retag needs a spelling or a ruling, not a new
   legend line. **Fix (structure.md only, ~5 edits):** rename the pending
   concept to a non-colliding token, e.g. `[T]` (test-assertion-backed,
   pending the named live check) at `structure.md:25-28`, `:786`, `:793`,
   `:972`, and report it to the R.6 fold list; alternatively the orchestrator
   rules the other way and amends the other four files' vocabulary in the
   fold — but this branch must not carry two live definitions of `[P]`.
   Everything else in S-50 (the rule, the [O]→pending demotion, "never relax
   before F#21") is sound and survives either fix.

2. **[NIT] `docs/spec/structure.md:74-75` and `:295-297` — "available since
   Miniserver 8" cited for both weather sections; the document attaches it to
   only one.** SF v17 p. 13 prints the line "available since Miniserver 8."
   under `weatherFieldTypes` only; the `weatherTypeTexts` entry has no
   since-line ("Each forecast and the actual weather situation has a type…").
   SR-1.3 ("`weatherFieldTypes` and `weatherTypeTexts` carry their names
   since Miniserver 8") and SR-3.6 (the quoted sentence with both names after
   it) stretch the annotation. The core S-45 correction — both *names* are
   documented on p. 13, neither *shape* — verifies. **Fix:** scope the
   annotation to `weatherFieldTypes` in both places (SR-3.6 line 296,
   SR-1.3 line 74).

3. **[SUGGESTION] `docs/spec/vectors/structure-parse.json:156-164` (`SP-23`) —
   the `rating` projection pin is not aligned with the S-41 deferral the same
   branch wrote.** `SP-23` expects a `rating` key in the per-control parse
   projection while SR-4.1 now says public exposure of `defaultRating` is a
   *proposed* CG item "deferred until the owner rules" and "R.3 must not add
   the public field on this spec's authority". The vector pre-dates this branch
   (present at `cdcfdce`), but F.9 rewrote the prose around it without
   clarifying which view the vector pins; a Go implementer must otherwise read
   SP-23 as pinning a public field and the deferral as decorative. **Fix (a
   scope-permitted file):** one sentence in the file's `note`: `SP-23` pins
   the *parsed model view* (SR-4.1 "kept internally"); the public `Control`
   field is the deferred CG item and is not asserted by these vectors.

4. **[NIT] `docs/spec/structure.md:609`, `docs/spec/vectors/cfmt-render.json:4`
   and the report — "the shell `printf` rejects float arguments to `%d`" is
   tool-dependent.** Reproduced here: `/usr/bin/printf '%d' 7.9` errors
   ("not completely converted" — not the quoted "invalid number"), while the
   zsh builtin accepts it and prints `7`, agreeing with the truncate-toward-
   zero rule and with awk/Python. Expected values are unaffected — three
   independent tools already pin the rule — but the sentence overstates.
   **Fix:** "BSD `/usr/bin/printf` rejects float arguments to `%d` (message
   `not completely converted`); zsh's builtin truncates like C."

5. **[NIT][PRE-EXISTING] `docs/spec/structure.md:281-284` (SR-3.4, untouched by
   this diff) — "no allowed source gives [`defaultRating`] to categories" sits
   awkwardly against SF v17 p. 15, whose Controls mandatory-fields entry
   explains `defaultRating` as "just like rooms and categories, controls can
   also be rated".** That parenthetical is at least weak evidence that cats
   carry the field. Outside F.9's findings list (S-33…S-51) and outside its
   diff — flagged for the owner/R.6, not for this branch.

6. **[INFO] The report's "recurring pyc artifact" note — partially
   reproduced.** The tracked `scripts/__pycache__/sync-agent-files.cpython-314.pyc`
   does get rewritten on a fresh worktree (confirmed via `git status` after
   the full pytest run), and warming `tests/meta` does yield 17/17 — but a
   cold `uv run prek run agent-files-test` after restoring the tracked pyc
   passed without modifying it here, so the "first prek run reports files
   modified" trigger is warmer than the note states (it is any first import
   of the script, whichever tool does it). Harmless, pre-existing on `main`
   (two tracked pycs); the report's recommendation (A.16 untracks them) is
   right.

## What I re-ran (all in my own worktree)

| command | result |
|---|---|
| `uv run python scripts/provenance/citations.py docs/spec` | `no citations found`, exit 0 |
| `grep -rniE 'pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b' docs/spec` | empty |
| `grep -n 'tests/fixtures' docs/spec/structure.md` | empty (S-51 holds) |
| `python3 -m json.tool` on all `docs/spec/vectors/*.json` | all 18 parse |
| `uv run pytest` | **1774 passed**, total coverage 99 % — matches the report |
| `uv run prek run --all-files` | **17/17 Passed** (after the report's `tests/meta` warm-up step; 17 hooks at `cdcfdce` too — verified) |
| `git log cdcfdce..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | empty |
| `git diff --name-only cdcfdce..HEAD` | exactly the 9 permitted files; no `src/`, no `tests/`, no `contract-gate.md` |
| `git diff --numstat cdcfdce..HEAD -- LIVE-CHECKS.md` | **35 / 0**; `LC-F.9-1` the only new id; sits directly above `## Settled` (line 1739 vs 1774); ends with its own `- **Result:** open`; no other lane's entry touched |

## Independent verification

**Document spot-checks** (bash reads of `~/Library/Caches/pyloxone/`, treated
as data; PDF page = printed page):

- **S-35 floor chain — verifies verbatim.** CM v16 **p. 4**: "As of Loxone
  Config 10.2 JSON Web Tokens … have been introduced"; "As of Loxone Config
  9.3 password based authentication has been removed in favor of token based
  authentication. Token based authentication has been introduced in Loxone
  Config 9.0." **p. 14**: "Available since 7.4.4.14 … capable of using
  HTTPS/WSS … some commands … require application layer encryption."
  **p. 26**: "Command Encryption — Available since 8.1". **p. 29**: "Tokens —
  Available since 9.0, Updated in 10.2 … JSON Web Tokens have been introduced
  in version 10.2." `(10, 2, 0)` is the honest floor for a `getjwt`-only
  client; consistent with F.7 §4.9's written default (branch `wp/F.7`, read
  not merged) and correctly flagged as pending the owner's ruling. (Minor:
  the doc says *Config* 10.2, the spec says "version 10.2" — same number
  space as used repo-wide; no finding.)
- **S-34 — verifies.** SF v17 p. 14→15, `messageCenter` → "States ● changed":
  "Unixtimestamp when the the Systemstate entries have been modified the last
  time" (the spec quotes the double "the" faithfully; v16 p. 14 line 464 has
  the same sentence). `changed` is the only member the section documents —
  S-44's retag is right. LIVE-CHECKS confirms neither F#21 (codeDate/auth
  events) nor LC-A.12-9 (`getEntries` timestamps) observes `changed`, so the
  withdrawn [O] is correctly withdrawn.
- **S-39 — verifies.** SF v17 p. 91: "nfcLearnResult … json array with nfc
  objects: … name - name of nfc tag, or 0 … id - **Tag Id, always given**.
  In case of error: 00 00 00 00 00 00 00 00 E8 read error / …EE / …EF /
  all-zeros … userUuid … or 0 … deviceUuid … or 0". SI-22's element-wise
  projection (id+name redacted, uuids and `0` and the E8 sentinel kept) and
  the fail-safe SI-23 match the document; `historyDate`/`codeDate` on p. 90
  are "unix timestamp in milliseconds" — SR-7.1's "timestamps, not
  credentials" holds. LC-F.9-1 correctly parks the delivery-form [I].
- **S-40 — verifies.** SF v17 p. 15-16: "0 = referenced only (internal) …
  1 = read only (internal) — Not allowed to send any commands … 2..3 reserved
  … 4 = referenced only (external) — just like bit #0, but for external
  connections … 5 = read only (external) — same as bit #1". SR-6.1/SR-6.4's
  side split and the SL-29/SL-30 opposite-side cases follow the labels; the
  `external` query (any of 4/5) is a named composition of documented bits.
- **S-45 — verifies with the NIT 2 caveat.** p. 13 lists both
  `weatherTypeTexts` and `weatherFieldTypes` (names only, no shapes);
  the "available since Miniserver 8" annotation appears under
  `weatherFieldTypes` only.
- Supporting citations sampled: `tempUnit` p. 9 (0 = °C, 1 = °F),
  `miniserverType` 0-4 codes, `sortByRating` (p. 9/10 region),
  `links … uuid array of linked controls` p. 16, `defaultRating` a Controls
  mandatory field p. 15, "seconds since 1.1.2009 in local Miniserver-time"
  p. 19 (BinaryFormat) — all present as cited.

**Vector re-derivation** (independent tools only, never the repo's code):

- ID shapes: `1111…555` (SI-03) → 42 chars, groups `[8,4,4,4,18]`; the old
  44-char string → `[8,4,4,4,20]` and its first 42 chars equal SI-03's id —
  SI-20's leading-match expectation confirmed; SI-04's `8-4-4-4-16` is 40
  chars and matches neither recognised shape; the device shape needs a hex
  digit exactly at the fixture shape's fourth dash, so the "mutually
  exclusive" claim holds.
- Clocks: `date -u -r` (BSD) and `datetime.fromtimestamp(…, timezone.utc)`
  agree on 0, 86400, 1766016000 → `2025-12-18T00:00:00+00:00`, and at the
  bounds −62135596800 → `0001-01-01T00:00:00+00:00`, 253402300799 →
  `9999-12-31T23:59:59+00:00`; `datetime(1,1,1)/datetime(9999,12,31,23,59,59)`
  reproduce the bounds and their ±1 rejects — SR25-01…10 confirmed.
- Rendering, three tools agreeing: `LC_ALL=C printf`: `2.5`@`%.0f`→`2`,
  `0.35`@`%.1f`→`0.3`, `-0.4`@`%.0f`→`-0`, `-0.04`@`%.1f`→`-0.0`,
  `%.3f 2.5`→`2.500`, `%.0f 12.34`→`12`, `%.0f 417.6`→`418`,
  `%.3f 230.4567`→`230.457`, `%.1f 1234.567`→`1234.6`, `%f 1.5`→`1.500000`,
  `%5.2f 7.5`→`' 7.50'`, `%-5.2f 7.5`→`'7.50 '`, `nan/inf/-inf`→lowercase;
  Python `%` identical on every case incl. `%d` of `7.9`→`7`, `-2.9`→`-2`;
  awk `%d`: `7.9`→`7`, `-2.9`→`-2`. Every CR-01…28 expectation reproduced.
- SR23 floor cases: integer-tuple comparison against `(10,2,0)` — equal,
  9.3.0 below, `10.2` padded equal, 11.0.0 above, 10.3.0 above, 10.1.255
  below (`1 < 2`), unparseable/missing pass — all eight confirmed.
- SP-32 last-key-wins: Python `json` → `"Second"`, node `JSON.parse` →
  `"Second"`; Go's `encoding/json` documents the same. SP-30: Python `json`
  chokes on a raw BOM (`utf-8-sig` note), so the strip-before-decode rule is
  load-bearing as stated.
- Report-vs-artifact accuracy: 17/17 hooks (and 17 hooks at `cdcfdce`), 1774
  passed, "all 18 parse", per-file growth matches the claimed new ids exactly
  (index 19→23, locks 28→30, parse 29→32, units 25→30, firmware 29→36,
  cfmt 14→28 with the 14 pre-existing CR cases unchanged in expectation),
  "no `tests/` file changed" holds while `fork-synthetic.json` is named only
  in the report for the owner — all confirmed.

**Cross-lane:** `structure.md:669-674` §5.4 *cites* rather than restates
`protocol.md` §9.4; reading `wp/F.6-framing-and-text-replies:docs/spec/protocol.md`
first-hand, §9.4 exists and carries exactly the cited content (closed domain
0–1440 inclusive, `1440` → `24:00`, out-of-domain reported never wrapped).
Not dangling while F.6 merges in the same wave (F-QUEUE wave 1, both listed).
S-36 mirror sentence: F.6 `protocol.md` §6.8 last line and F.10
`controls/README.md:65` both say path *arguments* are case-sensitive; F.9's
sentence makes uuids the named exception and mirrors to F.6/F.7/F.10 without
editing them — handled exactly as the package ordered; the siblings must
adopt the sentence in this wave or R.3 sees the base contradiction again
(F.7's branch line 774 still reads "path **arguments** are not" unqualified —
same mirror request, already reported). Case-rule sources verified:
LC-A.11-2 line 1061-1062 really records "the 2026-09-10 run confirmed the
websocket command path is case-insensitive [O, F#27]".
Tag-vocabulary: the diff edits **only** `structure.md`'s own legend (adds the
one `[P]` line); no other spec's legend touched, no other lane's tags renamed,
no `[S]` introduced — see finding 1 for the homonym issue.

**Secrets/hygiene:** gitleaks hook passed; scan of all added lines found no
IP/MAC/serial/password material; SI-22's tag id and name are synthetic, the
E8 sentinel is a documented constant; LC-F.9-1 explicitly forbids recording
`id`/`name`/`userUuid`.

## Assessment

Request changes — solely on finding 1, the `[P]` homonym; it is a five-line,
scope-internal fix (or an orchestrator ruling) and everything else in the
package reproduced green.

MERGE-CANDIDATE or NOT MERGED: **NOT MERGED** (finding 1; findings 2-4 are
cheap to fold into the same fix pass; 5-6 need no action here).

---

# Second pass — delta review on `review/F.9-findings-b`

Reviewed the delta `3f7dcb6..610b672` (commits `f799804`, `2ef43fb`,
`610b672`) in `.wt/review-F.9b`, plus the merge surface against current
`main` (`c899059`, containing WP-F.1 `f0aa599` and WP-F.6 `771be87`). The
first pass above is untouched; nothing here rewrites it.

## Verdicts on the round-1 findings

**1. `[P]` homonym (PROBLEM) — CLOSED.** `grep -n '\[P\]'
docs/spec/structure.md` returns exactly two hits (`:29`, `:31`), both inside
the legend's explanatory parenthetical *quoting* the retired token — no
remaining hit carries the pending/test-assertion sense, and none carries the
policy sense either (structure.md no longer uses `[P]` at all). `grep -n
'\[T\]'` shows the legend defines the token once (`:25`, continuing through
`:32`), and it is applied at exactly the three other places that used the
pending meaning: SR-7.1's tag `**SR-7.1 [O + T + I, F#21 + LC-R.2b-6]**`
(`:796`), its body sentence `so it is tagged **[T]**` (`:803`) and the F#21
open item (`:982`). The false "WP-F.9 S-50 named the first case" claim is
gone from the spec (the surviving repo-wide hit is WP-F.9.md `:226`, quoting
its own removal — correct). Vocabulary containment holds: `git diff
3f7dcb6..HEAD --name-only` lists exactly the four permitted files, and `git
diff cdcfdce..HEAD -- docs/spec/protocol.md docs/spec/auth.md
docs/spec/transport.md docs/spec/testing.md docs/spec/controls/` is empty.
`[T]` is recorded as a new R.6-fold item in WP-F.9.md (`:226-229`,
"alongside R.6's `[P]`/`[policy]`/`[contract]`/`[S]` fold — recorded here,
folded there"). Everything else in S-50 survives unchanged, as ruled.

**2. "available since Miniserver 8" over-attached (NIT) — CLOSED, and
re-verified at the source.** From `~/Library/Caches/pyloxone/` (treated as
data): p. 13 of *Structure File* v17 (page footer "Page 13 of 157" confirmed
bracketing the passage) prints "available since Miniserver 8." under
`weatherFieldTypes`; the `weatherTypeTexts` entry carries only its
descriptive sentence, no since-line. SR-1.3 (`:77-80`) now reads
`` `weatherFieldTypes` (printed with an "available since Miniserver 8" line)``,
SR-3.6 (`:299-303`) scopes the line "under `weatherFieldTypes` only —
`weatherTypeTexts` carries no since-line"; both keep the S-45 split (names
[D v17 p. 13], shapes [O capture 2026-10-18]). Note for the record: the
document prints the same since-line under `times`, `caller` and `autopilot`
too — the new sentence is a contrast between the two *weather* names it
discusses, which its own syntax (`— weatherTypeTexts carries no since-line`)
pins; not a defect.

**3. SP-23 vs deferred public field (SUGGESTION) — CLOSED.** The
`structure-parse.json` note now states SP-23 pins the **parsed model view**
(SR-4.1 "kept internally") and that the public `Control.rating` field is the
deferred contract-gate proposal, not asserted by the vectors. Structured
JSON diff of `3f7dcb6..HEAD` over both vector files: changed paths are
exactly `.note` (both files) and `.cases[23].source` (CR-24) — **no
given/expect anywhere moved**, list lengths identical.

**4. `%d`-of-float tool wording (NIT) — CLOSED, reproduced on this machine.**
Measured: BSD `/usr/bin/printf '%d' 7.9` → `printf: 7.9: not completely
converted`, exit 1; bash builtin → `printf: 7.9: invalid number`, exit 1;
zsh builtin → prints `7`, exit 0; awk → `7` / `-2`; Python `%d` → `7` / `-2`.
The spec §5.2 note, `cfmt-render.json`'s note, CR-24's source line and the
report's re-derivation list now name each tool with these exact facts; the
rule (C truncation, as awk and Python exhibit) and CR-24's expected `7` are
untouched. Two precision notes, neither a defect: BSD writes `7` and bash
writes `0` to stdout *before* erroring — the wording says "errors", which is
true and claims nothing about stdout; and the round-1 fix text named only
BSD/zsh while the delta additionally recorded bash (correctly — verified
above).

**Nothing else moved.** The full delta (`git diff 3f7dcb6..HEAD`) was read
hunk by hunk: WP-F.9.md — S-45 rewording (finding 2), S-50 retitle/body
(finding 1), new "Review round 1" section (all four), re-derivation list
(finding 4); structure.md — legend, SR-7.1 tag+body, F#21 item (finding 1),
SR-1.3 and SR-3.6 (finding 2), §5.2 note (finding 4); cfmt-render.json —
note + CR-24 source (finding 4); structure-parse.json — note (finding 3).
Every hunk belongs to findings 1-4. `git diff --numstat cdcfdce..HEAD --
LIVE-CHECKS.md` = **35 / 0**; `LC-F.9-1` is the only new id; it sits directly
above `## Settled` and still ends `- **Result:** open`.

## Merge surface against `main`

Merge-base is `cdcfdce` (the stated base). Simulated with `git merge
--no-commit --no-ff main` in `.wt/review-F.9b` (aborted afterwards; branch
untouched): the **only** conflict is `LIVE-CHECKS.md` — everything else
(WP-F.1's provenance tree, WP-F.6's protocol spec, `.gitignore`,
`CHANGELOG.md`) auto-merges; `main` does not touch `structure.md` or any
`docs/spec/vectors/` file of this package.

**§5.4 citation resolves.** `main`'s `protocol.md` carries `## 9. Timebase`
(`:504`) with item **9.4** (`:536`): closed domain **0-1440 inclusive**,
`1440` → **`24:00`** distinct from `00:00`, and out-of-domain reported as
`minutes-out-of-range` (`:555-559`). The §5.4 pointer ("fixed by the protocol
spec, `protocol.md` §9.4 (WP-F.6)") is true after the merge. **No dangling
section cites in the merged pair:** every `§` reference in `structure.md`
resolves — `docs/spec/auth.md` §4.9 → main `auth.md:239` ("Pre-10.2
firmware…"), `protocol.md` §6.8 → main `protocol.md:434` (`control` echo),
`protocol.md` §9.4 (`:681`, `:977`) → as above; the bare-`§` references
(§2-§9, §4, §5, §5.3, §5.4, §6, §7) are structure.md's own headings, all
present; prompts README §4.4 exists; every `LC-` id cited by the spec
(LC-R.2b-3/-6, LC-A.8-2, LC-A.12-7, LC-F.9-1) exists in LIVE-CHECKS.md.

**`LIVE-CHECKS.md` conflict — expected add/add, exact resolution.** Both
lanes appended above the same `## Settled` anchor. Conflict shape (merged
index): `<<<<<<< HEAD` at 1739, LC-F.9-1 body 1740-1771, `=======` 1773, LC-
F.6-1 body 1774-1818, `>>>>>>> main` 1819, then a **single shared**
`- **Result:** open` (1820), blank, `## Settled` (1822). Keep-both
resolution, in the required order: delete the three marker lines and lay the
file out as `### LC-F.6-1` … its last line `…rather than a shape mismatch.`
then **an inserted `- **Result:** open` + blank line**, then
`### LC-F.9-1` … `…silently passes credentials through.`, then the
**already-shared** `- **Result:** open`, blank, `## Settled`. I applied this
verbatim in a throwaway detached worktree (removed afterwards): it resolves
cleanly, both entries end with their own `- **Result:** open`, and `##
Settled` follows — verified byte-level at 1783-1786 and 1816-1821.

**⚠ Anchor trap — real here.** Because both entries end with the identical
`- **Result:** open` block, git factored that line *out* of the conflict as
common trailing context, and it belongs to only ONE entry after resolution.
Keep-both-by-concatenation without adding the second copy **silently drops
LC-F.6-1's `- **Result:** open`** (no marker, no diff hunk screams), and
`checkout --ours`/`--theirs` silently drops a whole entry. Post-resolution
check the merger MUST run: `grep -n '### LC-F.6-1\|### LC-F.9-1\|## Settled'
LIVE-CHECKS.md` shows two entries above `## Settled`, and `grep -B8 '##
Settled'` plus a look at the LC-F.6-1 tail confirm **two** `- **Result:**
open` lines, one per entry.

## Report-vs-artifact check — "Review round 1" section

- `protocol.md:28` quoted as `[P] = Policy of this library…` — exact match.
- "`[P]` … used ~100× across protocol/auth/transport/testing specs and
  `timebase.json`" — counted **119** occurrences (protocol 22, auth 26,
  transport 39, testing 30, `timebase.json` 1); "~100×" holds; the list
  omits one further `[P]` in `docs/spec/vectors/auth-commands.json` —
  incomplete by one name, immaterial to the collision claim.
- "the four places that used the pending meaning" — all four verified at the
  cited spellings, including the quoted tag `[O + T + I, F#21 + LC-R.2b-6]`
  verbatim.
- Per-tool `%d` facts — all three reproduce exactly (see finding 4).
- "no expected value changed" — true (structured diff: `.note` ×2 +
  `.cases[23].source` only).
- "one PROBLEM, three cheap items; findings 5 and 6 need no action" —
  matches the round-1 ranking (1 PROBLEM; 2/4 NIT, 3 SUGGESTION; 5
  pre-existing for the owner/R.6; 6 INFO).

## What I re-ran (`.wt/review-F.9b`, own worktree)

| command | result |
|---|---|
| `grep -n '\[P\]' docs/spec/structure.md` | 2 hits, both legend-internal quotes of the retired token; no pending sense |
| `grep -n '\[T\]' docs/spec/structure.md` | legend `:25-32`, SR-7.1 tag `:796` + body `:803`, F#21 `:982` |
| `git diff 3f7dcb6..HEAD --name-only` | exactly the 4 delta files |
| `git diff cdcfdce..HEAD -- <other specs>` | empty |
| SF v17 p. 13 spot-check (bash reads of `~/Library/Caches/pyloxone/`, data only) | since-line under `weatherFieldTypes` only (also `times`/`caller`/`autopilot`); `weatherTypeTexts` none; footer confirms p. 13 |
| `/usr/bin/printf` / bash / zsh / awk / Python `%d` of `7.9` | matches spec/report wording exactly |
| structured `json.load` diff of `docs/spec/vectors/` `3f7dcb6..HEAD` | changed paths `.note`, `.cases[23].source` only; no expectation moved |
| `git diff --numstat cdcfdce..HEAD -- LIVE-CHECKS.md` | **35 / 0**; `LC-F.9-1` only new id; above `## Settled`; ends `Result: open` |
| `git merge --no-commit --no-ff main` (simulated, aborted) | single conflict `LIVE-CHECKS.md`; keep-both resolution applied+verified in a scratch worktree, then removed |
| cross-ref sweep: all `§` refs in structure.md vs merged `main` | all resolve (auth §4.9, protocol §6.8, §9.4 ×2, internal sections, prompts README §4.4, all LC ids) |
| `uv run python scripts/provenance/citations.py docs/spec` | `no citations found`, exit 0 |
| `grep -rniE 'pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b' docs/spec`; `grep -n 'tests/fixtures' docs/spec/structure.md` | both empty |
| `python3 -m json.tool` on all `docs/spec/vectors/*.json` | all 18 parse |
| `uv run prek run --all-files` | **17/17 Passed** on the warm run; first cold run rewrites the tracked `sync-agent-files.cpython-314.pyc` — pre-existing on `main` (round-1 finding 6), not this branch |
| `uv run pytest` | **1774 passed**, total coverage 99 % |
| `git log cdcfdce..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | empty |

## Verdict

Round-1 findings 1-4 are all closed exactly as ordered, with no collateral
movement; the merge surface is one known `LIVE-CHECKS.md` add/add with the
keep-both resolution above (mind the shared-`Result:` trap) and every §5.4-
class cross-reference resolves against post-merge `main`.

MERGE-CANDIDATE or NOT MERGED: **MERGE-CANDIDATE** (merge per the "Merge
surface" section; run its post-resolution grep before committing the merge).
