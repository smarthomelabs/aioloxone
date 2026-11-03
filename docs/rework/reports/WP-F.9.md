# WP-F.9 — Structure spec fixes: vectors, timebases, firmware floor, rendering, credentials

Branch `wp/F.9-structure-spec` (base `main` = `cdcfdce`). Spec-team package:
prose and JSON vectors only. Files touched: `docs/spec/structure.md`,
`docs/spec/vectors/structure-index.json`, `structure-firmware.json`,
`structure-locks.json`, `structure-parse.json`, `structure-units.json`,
`cfmt-render.json`, one appended `LIVE-CHECKS.md` entry, and this report.
No code, no `tests/`, no `contract-gate.md`, nothing under `src/`.

Every claim below cites its non-code source; documents cited are the Loxone
*Structure File* v16/v17 (SF) and *Communicating with the Miniserver* v16
(CMv16), read as data only. No reference implementation, no derived code,
no `tests/fixtures/recorded/**` values, no live device.

## Finding dispositions

### S-33 — SI-03 contradicted the fixture shape it pinned (blocking) — FIXED
`structure-index.json` SI-03 carried `11111111-2222-3333-4444-55555555555555555555`
— 44 chars, groups `[8,4,4,4,20]` — while SR-4.3's fixture shape is 42 chars,
`8-4-4-4-18`. SI-03's input is now the true 42-character shape
`11111111-2222-3333-4444-555555555555555555` (groups `[8,4,4,4,18]`, verified:
`python3 -c "s='…555';print(len(s),[len(p) for p in s.split('-')])"` →
`42 [8, 4, 4, 4, 18]`). New **SI-20** keeps the old 44-character string as a
fixture-shape-plus-suffix case: the leading id is the first 42 characters
(SR-4.3 leading-match rule, same as SI-07's device-shape case; the fourth dash
rules out the device shape, so the match is unambiguous).

### S-34 — Message Center `changed` is Unix time — FIXED (retag [O]→[D])
SF v17 p. 14-15 (v16 p. 14, same sentence): the block's `changed` state is
"Unixtimestamp when the the Systemstate entries have been modified the last
time" — **Unix seconds**, not milliseconds since 2009. The old [O] tag cited
F#21 and LC-A.12-9; neither observes `changed` (F#21 is `codeDate`,
LC-A.12-9 is `getEntries` timestamps), so the observation claim is withdrawn
rather than demoted — no observation of a different base exists, and no new
live check stands behind the reading. SR-2.5 rewritten: two named clocks (the
2009 base stays [D SF v17 p. 19] for the binary statistics stream, owned by
the statistics package), one `unix_seconds()` helper for `changed`; SR-3.7
retagged: only `changed` is [D], the other block fields are [O capture shapes]
(this also closes half of S-44). SR25 vectors converted to `unix_seconds`.
F.6's new `protocol.md` §9.4 owns the minutes-since-midnight domain; §5.4 of
this file now cites §9.4 instead of restating it (read from
`git show wp/F.6-framing-and-text-replies:docs/spec/protocol.md`, not merged).

### S-35 — firmware floor — FIXED to (10, 2, 0), [I]→[D], floor pending owner ruling
CMv16 states the history the old SR-2.3 claimed no document gave:
HTTPS/WSS and application-layer encryption for auth commands **since
7.4.4.14** (p. 14), Command Encryption **since 8.1** (p. 26), token-based
authentication **introduced 9.0**, password authentication **removed 9.3**
(p. 4, p. 29), and JSON Web Tokens — which `auth.md` §4.9's `getjwt`-only
login requires — **introduced 10.2** (p. 4 banner, p. 29 "Tokens … Updated in
10.2"). The honest floor is where JWT acquisition begins: `(10, 2, 0)`.
**Note per the package:** this follows the WP-F.7 S-18 default of 10.2 (F.7
not merged at run time); see Owner questions. SR23 vectors re-pinned to the
new floor (equal, 9.3.0 below, `10.2` padded equal, newer major, minor above,
`10.1.255` below, unparseable and missing pass). The fail-open for
"not checkable" is unchanged.

### S-36 — one case sentence — FIXED; mirrors reported, not edited
SR-4.3 now states, as one bolded sentence: **"uuid arguments compare
case-insensitively; other path arguments (user names, free text) are
case-sensitive."** Two sources named for the uuid half: the 2026-10-18
capture's upper/lower-case command-path test [O] and the 2026-09-10 live run
recorded at `LC-A.11-2` citing F#27 [O]. **To mirror verbatim** (their files,
not edited here): WP-F.6 `protocol.md` §6.8 last sentence, WP-F.7 `auth.md`
(the case sentence near §4.9's command paths), WP-F.10 `controls/README.md`
(the "path *arguments* are not [case-sensitive]" bullet).

### S-37 — unit duplication and CR-08 — FIXED via SR-5.7
§5.2 rewritten as SR-5.7: render the **first value slot** (earliest of first
conversion specifier / first value placeholder); repeated occurrences of the
first specifier's exact text take the same value (mirrors SR-5.3's parse-side
rule); literal text is kept verbatim except `%%`→`%` and a **bare `°` expanded
to the caller's temperature resolution**; the caller's unit is appended **only
when the format carries none**. "Carries a unit" is one test on the format
text: remove placeholders and every occurrence of the first specifier,
collapse `%%`, trim — non-empty ⇒ carries. CR-08 (format `%%`) now follows
from the rule (`%` with nothing appended) instead of contradicting it. New
real-format vectors: CR-15 `%.1f°`+°C→`21.5°C`, CR-16 `%.1f°`+°F→`21.5°F`,
CR-17 `%.0f%%`→`12%`, CR-18 `%.3fkW`→`2.500kW`, CR-19 `%dms`→`1500ms`,
CR-20 `<v.1> °C`→`21.5 °C`. All 14 pre-existing CR cases were re-checked
under the new rule and stand unchanged.

### S-38 — number formatting — FIXED via SR-5.8
C-`printf` semantics on the float64 binary value: half-to-even on the binary
value (`2.5`@`%.0f`→`2`; `0.35`@`%.1f`→`0.3` because its double is
`0.3499…`); integer conversions **truncate toward zero** (`7.9`@`%d`→`7`,
`-2.9`→`-2`); non-finite render the lowercase policy strings `nan`/`inf`/`-inf`
for every conversion [policy: C99 printf here prints lowercase; rendering
never reaches the wire]; negative zero keeps its sign under `%.Nf` (`-0.4`→`-0`,
`-0.04`@`%.1f`→`-0.0`) and loses it under `%d` (`-0.4`→`0`); no-precision
conversions keep C defaults. Vectors CR-21…CR-28 (JSON cannot write NaN
numbers — the strings `"NaN"`/`"Infinity"`/`"-Infinity"` mean the doubles,
stated in the file's note).

### S-39 — NFC learn result escaped the credential rule (security) — FIXED
SF v17 p. 91 documents `nfcLearnResult` as a **state** of NFC Code Touch:
"json array with nfc objects" with `name` ("name of nfc tag, or 0"), `id`
(**"Tag Id, always given"** — the credential), `userUuid`, `deviceUuid`.
SR-7.1's row gains `nfcLearnResult`; SR-7.2 gains structured, element-wise
redaction (each `id` → marker; personal `name` → marker; uuids and `0` names
stay — uuids may show per SR-7.2; an unparsable value is replaced **whole**,
fail-safe); SR-7.3 corrected (it had filed the learn result as a not-fetched
payload; the `history` fetch stays there). Vectors **SI-22** (element-wise
projection with a real-looking synthetic array, a `0` name and the documented
error sentinel `00 00 00 00 00 00 00 00 E8` passing through) and **SI-23**
(unparsable → whole marker). Synthetic uuids are placeholder tokens, as the
file's note requires; no captured value was copied. The streamed delivery
shape is [I] → **LC-F.9-1**.

### S-40 — writability ignored the connection side — FIXED
[D SF v17 p. 15-16] labels the pair "(internal)"/"(external)" and bit 5 is
"same as bit #1" *for external connections*: **bit 1 gates internal
connections, bit 5 external** — never "either of 1/5". SR-6.4 rewritten to
take the side as an input (the transport passes it, SR-6.1 unchanged on who
knows local-vs-remote); the firmware's own per-side enforcement is carried
as [I] on the existing **LC-A.8-1**. `structure-locks.json`: every writable
case gained `"connection": "internal"|"external"`; SL-24/SL-25 keep
false (bit 1 + internal, bit 5 + external); **SL-29** (bit 5, internal →
*writable* — the old rule's wrong refusal) and **SL-30** (bit 1, external →
writable) pin the opposite sides.

### S-41 — public-API changes with no CG ruling — FIXED (ordered → proposed)
SR-4.1, §9 and Improvement 3 now keep `defaultRating` **parsed internally**
and mark its *public* exposure as a **proposed** contract-gate item — one-line
pointer in the spec, full text below; `contract-gate.md` not touched.
"No dead fields" is limited to **private** fields; any public removal needs a
CG ruling.

**Proposed CG item (text for the owner; CG-7 if accepted):** *Add
`rating: int | None` to the public `Control`.* Shape: one new read-only
dataclass field, `None` when the document omits `defaultRating`.
Compatibility: purely additive — no signature changes, no renamed field, no
behaviour change for existing consumers; a serialisation addition only for
consumers that already enumerate all fields. Evidence: `defaultRating` is a
**documented mandatory field** of every control [SF v17 p. 15]; the consumer
needs it to mirror the app's default sort when the project sorts by rating
(`msInfo.sortByRating`, [D v17 p. 9]). Implemented by: R.3 lane `structure`.

### S-42 — lock vectors' undefined query and contradictory note — FIXED
The note now describes the **partial projection** comparison actually used
(listed keys must match, unlisted not asserted — the "sorted list" wording
contradicted the objects), and `external` is defined in SR-6.1 [D v17 p. 16,
the bit-pair labels]: true iff any external-scope bit (4 or 5) is set. Every
decode query is named in the note.

### S-43 — defaulted `uuidAction` — RULING (index literal-only; classification effective-address)
SR-4.2/SR-4.4/SR-4.1 state one ruling: the whole-document index counts
**literal document strings only** — a defaulted file key is never injected
(SI-08 unchanged and stays non-vacuous: its parent carries an explicit
`uuidAction`); command-target classification reads the typed control's
**effective command address**, so a control with no `uuidAction` is
command-addressable by its file key. Vector **SI-21** pins `command`;
`SP-22` already pinned the typed default.

### S-44 — SR-3.7 tag — FIXED with S-34
Only `changed` stays [D v17 p. 14-15]; uuid/name/`uuidAction`/states map are
[O capture 2026-10-18 shapes].

### S-45 — weather fields were documented — FIXED (retag)
SF v17 p. 13 lists `weatherTypeTexts` and `weatherFieldTypes`, names only, no
shape. SR-1.3's premise list no longer calls them undocumented; SR-3.6 splits
the tag: names [D v17 p. 13], entry shape [O capture 2026-10-18]. Review
round 1 scoped the "available since Miniserver 8" line to `weatherFieldTypes`
only — v17 p. 13 prints it under that heading alone; `weatherTypeTexts`
carries no since-line.

### S-46 — BOM, duplicate keys, two parents — FIXED (SR-1.11, SR-1.12, SR-4.5)
New [policy] rules, each with a vector: **SP-30** leading UTF-8 BOM stripped
before decode; **SP-32** duplicate JSON keys resolve **last-occurrence-wins**
(the reading Python `json`, `JSON.parse` and Go `encoding/json` share, so no
language diverges); **SP-31** a nested sub-control's identity is the full
derived key `<parent>/<key>`, so one suffix under two parents yields two
entries, each under its own parent — no cross-parent dedup.

### S-47 — unassigned conversions — FIXED
SR-5.5 assigns `o` and `Z` → `integer`, `C` and `S` → `text` (C-family
analogy; no observed literal uses them [R census]). Vectors SR55-17…20.

### S-48 — bare-`°` order — FIXED
§5.3 decides on the **raw** unit text **before** SR-5.3's replacement; the
outcome is what the replacement uses; a bare `°` is never a decision of its
own, it means "follow the device". T53-05 (fahrenheit device) already pinned
it; **T53-10** adds the integer-conversion shape (`%d°`, fahrenheit device →
fahrenheit) to pin the order per SR-5.7's integer path too.

### S-49 — platform-dependent bounds — FIXED
SR-2.5 guards to the **fixed** bound `-62135596800 ≤ x ≤ 253402300799`
(`0001-01-01T00:00:00Z` … `9999-12-31T23:59:59Z`, inclusive — vectors
SR25-04/05 at the bounds, SR25-06/07 one second outside). SR-2.1's fallback
render is pinned platform-neutral: integer → plain base-10 text
(SR21-07 `7`→`"7"`), **boolean or non-integer number → empty string**
(SR21-08 `2.5`→`""`, SR21-09 `true`→`""`) — a boolean is never a version
(SR-2.2) and float text is locale/rounding dependent.

### S-50 — "F#21 confirmed" was a test assertion — FIXED (token `[T]`, see Review round 1)
SR-7.1's credential-carrier claim is demoted from [O] to the new
test-assertion-backed-pending token **[T]** (the vocabulary line defines it):
the backing is this repository's own test assertion, not hardware; F#21 stays
the check that settles it and the rule is never relaxed before it. The
contract already forbids the values leaving the library either way, so no
behaviour depends on the retag. No new check (it names the existing F#21).
*Originally written as `[P]`; renamed to `[T]` in review round 1 — see below.*

### S-51 — fixture path pointer — FIXED; file named for the owner here only
SR-4.3's `tests/fixtures/structure/` pointer is gone (`grep -n
'tests/fixtures' docs/spec/structure.md` prints nothing); the prose now pins
the **shape** only. The offending fixture file, for the owner to rename
outside this package's scope: **`tests/fixtures/structure/fork-synthetic.json`**
(the word marking the predecessor project is in the file name, not the
content; renaming it touches `tests/`, out of scope for a spec package).

## Review round 1 (review commit `c573376` on `review/F.9-findings`)

Verdict NOT MERGED: one PROBLEM, three cheap items; findings 5 and 6 need no
action. Dispositions, all on top of the reviewed commits (nothing rewritten):

1. **[P] homonym (PROBLEM) — orchestrator ruling taken.** This file's legend
   defined `[P]` as *pending on a test assertion*, colliding with the
   protocol spec's `[P] = policy of this library` (`protocol.md:28`, used
   ~100× across protocol/auth/transport/testing specs and `timebase.json`).
   The pending sense now has a **non-colliding token `[T]` (test-assertion-
   backed, pending the named live check)**, defined in this file's legend and
   applied at the legend itself, SR-7.1's tag (`[O + T + I, …]`) and body, and
   the F#21 open item — the four places that used the pending meaning. No
   other spec's vocabulary was touched; the legend's own false claim that
   S-50 "named the first case" is gone. **New item for the R.6 vocabulary
   fold list: `[T]`** (test-assertion-backed pending) alongside R.6's
   `[P]`/`[policy]`/`[contract]`/`[S]` fold — recorded here, folded there.
   Everything else in S-50 survives unchanged (rule kept, [O] demoted to [T],
   never relaxed before F#21 observes it).
2. **"available since Miniserver 8" over-attached (NIT) — FIXED.** SF v17
   p. 13 prints that line under `weatherFieldTypes` only. SR-1.3 and SR-3.6
   now scope the since-line to `weatherFieldTypes` and leave
   `weatherTypeTexts` as a documented name without a since-line; the S-45
   correction (names [D], shapes [O]) stands.
3. **SP-23 vs deferred public field (SUGGESTION) — FIXED.** The
   `structure-parse.json` note now states that SP-23 pins the **parsed model
   view** (SR-4.1 "kept internally") and that the public `Control.rating`
   field is the deferred contract-gate proposal, not asserted by the vectors.
4. **"the shell printf rejects float arguments to %d" (NIT) — FIXED.**
   Tool-dependent wording replaced by per-tool fact, verified on this machine:
   BSD `/usr/bin/printf '%d' 7.9` → error `7.9: not completely converted`
   (exit 1); bash builtin → `invalid number` (exit 1); zsh builtin → prints
   `7` (truncates like C). The spec §5.2 note, `cfmt-render.json`'s note and
   CR-24's source line, and this report's re-derivation list now name the
   tools; **no expected value changed** (awk and Python `%d`, which the rule
   follows, are unaffected).

## New LIVE-CHECKS entries (exact ids appended)

- **LC-F.9-1** — `nfcLearnResult` streamed shape (text vs parsed, empty
  arrays, error sentinels) behind SR-7.1/SR-7.2's element-wise redaction.
  Appended as a pure addition at the end of the open block, immediately above
  `## Settled`, ending with its own `- **Result:** open` line (git diff:
  35 insertions, 0 deletions; `## Settled` and all other lanes' entries
  untouched). No other LC id was added, edited or renumbered.

## Vector re-derivation commands (all expectations, none from our code)

- ID shapes (S-33): `python3 -c "s='11111111-2222-3333-4444-555555555555555555';print(len(s),[len(p) for p in s.split('-')])"` → `42 [8,4,4,4,18]`; same on the 44-char string → `44 [8,4,4,4,20]`, `s[:42]` = the fixture id SI-20 expects.
- Datetimes (S-34/S-49), two independent tools agreeing:
  `for ts in 0 86400 1766016000 253402300799; do date -u -r $ts -Iseconds; done`
  (BSD `date`) and
  `python3 -c "from datetime import datetime,timezone; [print(datetime.fromtimestamp(t,timezone.utc).isoformat()) for t in (0,86400,1766016000,-62135596800,253402300799)]"`;
  bounds: `int(datetime(1,1,1,tzinfo=utc).timestamp())` = `-62135596800`,
  `int(datetime(9999,12,31,23,59,59,tzinfo=utc).timestamp())` = `253402300799`;
  out-of-bound cases checked a third way (`epoch + timedelta` after an
  explicit range guard).
- Rendering numbers (S-37/S-38), two tools each:
  `printf '%.0f' 2.5` → `2`; `printf '%.1f' 0.35` → `0.3`; `printf '%.0f' -0.4`
  → `-0`; `printf '%.1f' -0.04` → `-0.0`; `printf '%.3f' 2.5` → `2.500`;
  `printf '%.0f' 12.34` → `12`; `printf '%.1f' 21.5` → `21.5`; `printf '%d'
  1500` → `1500`; `printf '%f' nan`/`printf '%.0f' inf`/`printf '%f' -inf` →
  `nan`/`inf`/`-inf` (all under `LC_ALL=C`); Python: `'%.0f' % 2.5` → `'2'`,
  `'%.1f' % 0.35` → `'0.3'`, `'%.0f' % -0.4` → `'-0'`, `'%d' % 7.9` → `'7'`,
  `'%d' % -2.9` → `'-2'`, `'nan'/'inf'/'-inf'` likewise. `%d` of a float via
  `awk 'BEGIN{printf "%d\n", 7.9}'` → `7` and `-2.9` → `-2`. The shell
  `%d`-of-float behaviour is tool-dialect-dependent and was recorded per tool
  (review round 1): BSD `/usr/bin/printf '%d' 7.9` errors `7.9: not completely
  converted` (exit 1), bash's builtin errors `invalid number`, the zsh builtin
  truncates like C and prints `7`; awk matches C, and awk/Python are what the
  rule's expectation follows — recorded rather than hidden.
- Floor cases (S-35): integer-tuple comparison by hand against `(10,2,0)`
  (e.g. `10.1.255` → `1 < 2` → below; `9.3.0` → below; `10.2` zero-padded →
  equal).
- SI-22/SI-23/SP-30/SP-32: JSON parse projections re-checked with
  `python3 -c` (BOM prefix present at `[0]`, duplicate-key object keeps
  `"Second"` — Python's last-wins parse, which the rule pins).

## Verification (package block, run in `.wt/F.9`)

| command | result |
|---|---|
| `uv run python scripts/provenance/citations.py docs/spec` | `no citations found` |
| `grep -rniE 'pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b' docs/spec` | empty |
| `grep -n 'tests/fixtures' docs/spec/structure.md` | empty (S-51) |
| `python3 -m json.tool` each `docs/spec/vectors/*.json` | all 18 parse |
| `uv run prek run --all-files` | 17/17 Passed |
| `uv run pytest` | 1774 passed, total coverage 99 % |

Known recurring artifact, same as the F.6 report notes: on a fresh checkout
the first prek run recompiles the **tracked**
`scripts/__pycache__/sync-agent-files.cpython-314.pyc` (committed on main;
its header records an mtime no fresh checkout can match), so the
*agent files meta test* hook reports "files were modified" although its
17 tests pass. Warming that test once (`uv run pytest tests/meta -q --no-cov`)
makes the full run 17/17. The rewritten pyc was restored and is **not** part
of this branch; untracking it belongs to A.16 / an owner patch, not to a
spec package.

## Owner questions

1. **Firmware floor (S-35):** written as **(10, 2, 0)** — CMv16 p. 4/29 (JWT
   `getjwt` only from 10.2, and `auth.md` §4.9 logs in only through `getjwt`)
   and the documented F-QUEUE default. The floor is one constant plus the
   SR23 vectors; confirm or rule otherwise (the F-QUEUE owner step 3 item).
2. **CG proposal (S-41):** adopt the `Control.rating` item above as CG-7?
   Until ruled, R.3 keeps the value parsed internally and ships no public field.

## Spec facts deliberately NOT invented

- No observation ever claimed for `changed` being millisecond- or 2009-based —
  the mis-tag is withdrawn because **no** check observes it (S-34).
- `nfcLearnResult`'s delivery form (JSON text vs parsed) is [I] behind
  LC-F.9-1, not asserted; the fail-safe whole-value redaction covers the
  unobserved case.
- Firmware enforcement of the read-only bits **per side** is carried [I] on
  LC-A.8-1; the spec states only the documented bit labels.
- The lowercase `nan`/`inf`/`-inf` spellings are a [policy] choice, not a
  portability claim — other C libraries spell them differently, stated inline.
- `MWh`, the `°`-in-label edge beyond the documented floor-heating shape, and
  any real per-generation `userRights` semantics stay exactly where they were
  (LC-R.2b-3, LC-R.2b-7) — no new claims.

## Cross-lane notes

- **F.6** (branch `wp/F.6-framing-and-text-replies`, read not merged):
  §9.4 minutes-domain cited by §5.4; the S-36 mirror sentence belongs in
  §6.8's case line.
- **F.7**: floor 10.2 here assumes the S-18 default (see Owner question);
  the S-36 sentence mirrors into `auth.md`.
- **F.10**: mirror the S-36 sentence into `controls/README.md`; `SP-31`
  (two parents) and the SI-21 classification feed the controls lane's
  sub-control handling.
- **F.11**: `LC-R.2b-1`'s floor half is settled by documentation [D] at 10.2
  (SR-2.3); its version-shape and 11–15-claim halves stay open. Flagged for
  the rewrite, the entry itself untouched.
- `/Users/alexandergeeraerts/github/wt/aioloxone-main` (detached `cdcfdce`)
  exists on this machine. This session's own worktree is `.wt/F.9` only; no
  record exists here of creating that one, and it is completely clean (no
  modifications, no stashes, no commits of its own), so it was left untouched
  — the removal command in the tasking is guard-blocked from this session
  anyway (writes outside the workspace are denied). If the owner wants it
  gone: `git -C ~/github/aioloxone worktree remove /Users/alexandergeeraerts/github/wt/aioloxone-main`.

Do not merge; branch `wp/F.9-structure-spec` left for review with
`docs/rework/queue/REVIEW-template.md`.
