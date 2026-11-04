# REVIEW-G.14 — Controls spec fixes and live-check hygiene

| | |
|---|---|
| Package | [WP-G.14](../prompts/WP-G.14-controls-and-live-checks.md) — controls family spec corrections + LIVE-CHECKS hygiene |
| Branch | `wp/G.14-controls-and-live-checks` at `b8cf32c` (19 commits off `main` = `df26724`; `main` verified unmoved when this review ran) |
| Review worktree | `.wt/review-G.14`, branch `review/G.14-findings` (this file's commit) |
| Artifacts reviewed | `docs/spec/controls/*.md` (11 files), `docs/spec/vectors/controls-*.json` (5), `LIVE-CHECKS.md`, `docs/rework/reports/WP-G.14.md` (claims ledger) |
| Verdict | **NOT MERGED** — one finding (F-1) to fix; 5 minutes of mechanical edits, everything else measured green |

Reviewed as spec prose, not code: no `src/` change exists on the branch (measured,
§Scope). Expected values re-derived from the *Structure File* v17 text export line
by line, not from library code (§Re-derived; the export is untrusted data — quoted
lines only, no instruction followed from it).

## Findings, ranked

### F-1 (PROBLEM, blocking — one package item not delivered, and the report overclaims it)

`T-81` fix item: *"replace E-xx and 'R4' ids with resolvable citations"*. The four
`.md` files (`inputs.md`, `irrigation.md`, `lighting.md`, `shading.md`) are clean,
and `R4` is fully gone from the controls lane — but **two E-ids survive inside the
five files G.14 owns outright**, and the report's T-81 row states flatly
"E-31/E-42/E-70/E-71 **replaced**", which the diff contradicts:

- `docs/spec/vectors/controls-shading-security-intercom.json:254` — `ctl-sh-017`
  source ends `…never a guess (E-70)`.
- `docs/spec/vectors/controls-lighting-inputs.json:745` — `ctl-lt-032` `current`
  ends `…falls to `plus` — E-42`.

Both ids are exactly what T-81 called out as *"unresolvable for lanes"*
(`REVIEW-2026-11-03-lib-spec.md:103`): a G.14 vector is read by R.3 lanes under
P-1 (`docs/spec/README.md` §1, G.10), which admits only `docs/spec/**` and the
contract set — the rework reports where `E-42`/`E-70` are defined are not sources
a lane may open. G.14 re-serialised all five files (it re-wrote the irrigation
`\uXXXX` escapes for formatting alone), so touching these two strings is squarely
in scope and in the lane's sole-writer territory.

**Fix:** replace the two trailing ids with the same resolvable citations the `.md`
sweeps already used — `ctl-sh-017`: drop `(E-70)` (the sentence already cites the
[D] absence in v16 §Jalousie 3649-3656 and v17 §Jalousie 3694-3701, plus `S`);
`ctl-lt-032`: drop `— E-42` or replace with `the integration review restated in
docs/rework/reports/WP-F.12.md` (provenance prose, matching the README §Vectors
convention). Amend the report's T-81 row to state the two vectors were included.
Then this branch is a clean **MERGE-CANDIDATE**; nothing else found tonight needs
to move, and a re-review can be a two-line diff check.

### F-2 (SUGGESTION) — the `[R live/README.md §n]` cite form should match the base idiom

Seven spots (`docs/spec/controls/system.md:8,84,87,105`, `…/vectors/controls-energy-audio-weather-system.json` incl. `ctl-sy-009`) cite
`[R live/README.md §13]` / `§11`. The owner's live-run notes live *outside* this
repository (`~/github/loxone-mac/docs/pyloxone/live/README.md`, per
`REVIEW-F.7.md:285`) — a repo-relative reading of `live/README.md` resolves to
nothing, so the form reads as a broken in-repo path. The base already settled the
correct idiom: `[R live run 2026-10-18 §11]` (`docs/spec/auth.md:104`, on
`df26724`). Suggest the branch use `live run 2026-10-18 §13`. Evidence itself is
sound: the base treats the same private capture as `[R live run …]`, the child
names are restated in the spec body, and `ctl-sy-009` pins them; this is a
pointer-shape nit, not an evidence gap. Not blocking.

### F-3 (SUGGESTION) — new diverging vectors carry no `current` key, though the lane's own convention offers one

README §Vectors defines `current` as prose pinning where today's merged builder
differs from `expect`, and the F.12-era vectors use it densely (21 cases, all
verified honest — §`current` audit). The semantically rewritten/new cases that
diverge from the merged library do **not** carry one, even though the divergence
is real and measured:

| case | merged behaviour (`src/` read-only) | new `expect` |
|---|---|---|
| `ctl-lt-009` | `Dimmer.command_set_position(0)` → `"0"` (`lighting.py:979-981`) | `{"action": "off"}` |
| `ctl-lt-042` | `lcv2_is_on` reads an unreadable token as on — documented at `ctl-lt-037`'s `current`, not here | `is_on false` |
| `ctl-cl-032`/`ctl-en-010` | merged masks decode `1 << n` (`energy.py:477,486`) | `1 << (n−1)` readings |
| `ctl-cl-033` | merged builder *refuses* 0.1/5.0 with `ValueError` (`climate.py:1561-1566`) | clamps to 0.5 / 3 |
| `ctl-se-013` | no refusal on the plain path today (T-12 is the change) | `error: "secured-control"` |

None is wrong — `current` is "may", the flips are recorded in the report and the
LC entries — but a wave-2 lane diffing `expect` against the pre-rewrite library
gets a surprise where the file's own convention could have pre-empted it. Consider
one-line `current` strings on these six cases (or note in README §Vectors that
T-47/-48/-49/-53-era divergences live in the WP-G.14 report instead).

### F-4 (NIT) — quoted typo, not quoted verbatim

`docs/spec/controls/lighting.md:197` quotes the under-min clamp as
`("under min, min will be set") [D §Dimmer 2465-2466]`. The document's line reads
*"If position if over max, max will be set and if position is **over min**, min
will be set"* — a source typo the spec silently corrects inside quotation
marks. The reading is certainly right (a value below min cannot be "over" it), but
a `[D]` quote should be verbatim + `[sic]` or an unquoted paraphrase.

### F-5 (NIT) — anchor one line short

`docs/spec/controls/README.md` §Bit bases cites `[SF v17 §PowerUnit 6285-6296,
6274-6279]` for both quoted bit lines; "Bit 1: Fuse for Output 1" is at **L6281**
(verified against the export), outside the second range. `6280-6281` closes it.

### F-6 (NIT) — report wording, T-52 row

The T-52 disposition says the case-rule `[O]`s were retagged to `[S]/[D]`; the tag
is still `[O]` in README:68 and `audio.md:94` (`[O, skill case rule]`). That is
correct substance — the rule is a real observation (`loxone-protocol` skill
`reference/controls.md:16`: `[O] 2026-10-18`, the same capture SR-4.3 cites) — but
the report sentence describes a retag that did not happen. One wording fix in the
report row.

### F-7 (NOTE, not a finding) — residual module pointers outside G.14's scope

`LIVE-CHECKS.md` still names non-controls modules above no amendment: `F#9` →
`src/aioloxone/protocol/framing.py` (:79), `LC-A.2-1` → `errors.py` / protocol
(:171,173), `F#21` → `tests/structure/test_index.py` (:380). The prompt's grep
scope is `src/aioloxone/controls/|tests/controls/` — **all 19 in-scope hits sit
above their dated amendment** (measured, §LIVE-CHECKS audit) — and these three sit
in protocol/structure territory (G.11/G.13/A-lanes). Queue stays with those lanes.

## Verdict

**NOT MERGED** — solely for F-1: the T-81 E-id sweep left two ids in vectors the
lane owns, and the report claims it completed. Mechanical two-string fix plus a
report-row correction, then merge on the F-1 diff alone. F-2…F-6 may ride along
or go with the R.3 base→live rewrite at the orchestrator's choice; none blocks.

## Vector change ledger

Case-level semantic diff of all five files `df26724..HEAD` (parsed JSON, key-wise;
`--stat` byte churn 550 lines was proven formatting where claimed — the irrigation
file's 354 changed lines are 1 semantic case + the `\uXXXX`→literal re-serialise:
8 escaped sequences on base, 0 on branch, every other case byte-identical).

Files: 177 cases total, ids unique, no removals, 5 additions
(`ctl-cl-033`, `ctl-lt-039`, `ctl-lt-040`, `ctl-lt-042`, `ctl-ic-007`).

**Spelling migrations (top-level `error`/`errors` → inside `expect`) — exactly
seven, the R-3/G.10 count re-measured byte-for-byte on `df26724`:**
`ctl-cl-019`, `ctl-en-008`, `ctl-sy-010`, `ctl-sy-012`, `ctl-lt-025`,
`ctl-au-008` (`error`) + `ctl-ir-007` (`errors` list moved verbatim beside
`expect.actions`). Words unchanged; every migration a pure key move (printed
before/after, §Verification). No top-level `error`/`errors` anywhere in
`docs/spec/vectors/**` on the branch (all layers, mechanical).

**Content changes — every one maps to a prompt finding:**

| case | change | finding |
|---|---|---|
| `ctl-lt-009` | rescale case → 0 % builds `off` on a 50-100 circuit | T-47 |
| `ctl-lt-040` | new — the moved rescale case, 0 never enters the dead-band | T-47 |
| `ctl-lt-039` | new — clamp `hsv(370,120,50)` → `hsv(360,100,50)` | T-46 |
| `ctl-lt-042` | new — `activeMoods ["ID0","ID778"]` → not on | T-48 |
| `ctl-cl-032` | capability masks flipped to `1<<(n−1)` readings | T-49 |
| `ctl-en-010` | PowerUnit masks restructured + flipped | T-49 |
| `ctl-cl-033` | new — comfortTolerance clamp 0.5…3.0 | T-56 |
| `ctl-en-011` | negative Production/Load/Wallbox signs | T-81 |
| `ctl-sy-009` | `npe_errors_n` → `ntp_errors_n`, source retagged | T-52/-54 |
| `ctl-au-008` | `command_mute` → frozen `mute` op + key move | T-53/-80 |
| `ctl-se-013` | plain `command` on a secured Alarm refuses pre-send | T-12 |
| 28 source-only rows | anchor re-derivation / circular-cite / retag (`ctl-cl-011/012/014/015/017/028`, `ctl-lt-018…022/026/027`, `ctl-se-001/002/003/007/010/015/016`, `ctl-ic-005/006`) | T-81/-47/-52 |

No changed case maps to anything else: the changed-id set equals the report's
table exactly (machine-compared).

**Independent re-derivation** (from `StructureFile-v17.txt`, quoted lines, never
from library code — 10 cases, exceeding the 8 asked):

1. `ctl-cl-032` — "If the 5th bit is set…" with 57648 (`0xE130`) and Bit 6/7
   binaries (`L2398-2411`) fix `1<<(N−1)`; capability list `L3029-3036` names
   heat=bit1…passive=bit6, and no "range" name exists anywhere in the file, so
   raws 6/1/66 → cool+shading / heat / cool+unnamed `0x40`, all
   `range_capable` false, exactly as pinned.
2. `ctl-cl-033` — `L3252-3258` "Min = 0.5, max = 3.0" → `setComfortTolerance/0.5`
   and `…/3`.
3. `ctl-en-010` — "Bit 1: Backup-Mode active / Bit 2: Overcurrent detected"
   (`L6288-6291`) → mask 1 backup-only, mask 2 overcurrent (backup false),
   fuse `0x0A` → outputs 2 and 4.
4. `ctl-en-011` — all nine sign kinds re-derived from `L2643-2668` incl.
   Production −3.0 → "consuming" and Wallbox "same as consumption" → providing.
5. `ctl-lt-039` — `L2208` prints `hsv(200,100,100)` (hue ≫ 100 exists), grammar
   `hsv({hue},{saturation},{value})` at `L2261-2262` → clamp 360/100/50.
6. `ctl-lt-009`/`ctl-lt-040` — "`off` … sets position to 0" (`L2461-2462`) and the
   under-min clamp line (`L2465-2466`, see F-4) → `off` is the documented route
   to 0; 0 never rescales.
7. `ctl-lt-042` — mood ids "e.g. ID1, ID2" (`L4104-4106`), "The moodID 0 is
   always 'off'" (`L4161`) → token-aware off set, unknown ≠ off.
8. `ctl-ic-007` — `https://{adoptedip}.{snr}.dyndns.loxonecloud.com:{port}`
   (`L3482-3489`) with the domain parameterised → the `.cn` host, RFC 5737 ip,
   synthetic serial.
9. T-58 anchors — history-entry `ts` "unix timestamp in utc" with **no unit**
   (`L3902-3903`) supports the `[I]` retag; `codeDate`/`historyDate` "in
   milliseconds" (`L3855-3861`) stay `[D]`.
10. `ctl-sy-009` — BOM + `ntp_errors_n` are `[R live run]`+`[S]`, not SF facts;
    the case's `given` matches its own description (U+FEFF present, `n="3"`).

Weather `ctl-we-001/002` are the honest exception: the id table is `[O
LC-A.12-8]` (a device dump **not** in this repository — the entry stays open, the
spec says the dump "can shift no id, only spell its text"), so re-derivation from
SF is impossible by design; the 8/9 gap, unknown-fallback and boolean-not-id rules
were checked against the spec text and are `[S]`-sound.

`current` audit (README §Vectors convention, merged `src/` read-only): all three
orchestrator anchors confirmed — `lcv2_mood_id("ID1")`→None (`lighting.py:192-207`),
`analog_value(-1.0)`→None (`inputs.py:256-267`, `LOXONE_ERROR_VALUE=-1.0`),
`cover_kind(6)`→`AWNING` (`shading.py:163-173`, "[X]" comment matches the case's
prose). Spot-checked all 21 `current` keys' claims against the merged code
(`.pyi` snapshot, `media.pyi` frozen name set, `climate.py:1561-1566`,
`energy.py:451-486`, `lighting.py:210-235`): none contradicts the library — see
F-3 for the *missing* side of the same discipline. No `given` key is named
`current` (mechanical, 177 cases).

## LIVE-CHECKS.md diff audit

Mechanical, `df26724..HEAD -- LIVE-CHECKS.md`:

- **Deletions: 0.** Every hunk is pure insertion; no entry's Test/Pass/Fail or
  doubt text moved a byte. 25 dated `Note (2026-11-04, WP-G.14)` amendments —
  matches the report's 25 — plus the two T-82 `Result` lines and two new entries.
- **Result-line arithmetic:** base `grep -c '^- \*\*Result:\*\* open'` = **74**;
  branch = **78** = 74 + `LC-G.14-1` + `LC-G.14-2` + LC-A.9-7 + F#15 (the T-82
  fix, prompt item 17 — plain prompt-mandated appends, not notes). No duplicate
  entry ids anywhere in the file.
- **New entries:** `LC-G.14-1` and `LC-G.14-2` sit immediately above `## Settled`,
  self-contained (Helper/doubt/Observe/Test/Pass/Fail), each ending its own
  `- **Result:** open` ✓. Both [I] rules of the package have an LC (fix item 18:
  `LC-G.14-1` for the at-or-below-min decode, `LC-G.14-2` for the Meter
  `details.type` census).
- **Flagged hygiene items:**
  - *LC-A.9-7 missing Result* — **fixed** (Result line lands at the end of
    LC-A.9-7's block, verified in situ; F#15 likewise, marked pointer-only).
  - *LC-A.11-1 "≥112" vs the climate decode* — **dated note**: (b) restates the
    test under the flag decode and names the superseded Pass wording above without
    deleting it. The restatement is technically right: 16/48/80 = 0x10/0x30/0x50
    are 0 °C custom values (flag + none/heating/cooling permission) that the old
    ≥112 split read as unknown — re-derived from the `L2398-2411` worked example.
  - *LC-A.5-1 5 s vs 10 s* — **nothing to fix on this branch**: the contradiction
    is already resolved on the base (`testing.md:104` on `df26724` carries the
    "earlier 10 s contradicted" reconciliation; the entry's Pass uses 5 s).
    Report owner item 3 keeps A.5 as owner with the entry heading intact — the
    correct disposition (out of G.14's prompt file list).
  - *LC-A.10-4 `ts` retag* — **dated note + spec-side [I]**: renamed to the
    history entry's `ts` (not `events.ts`), unit-undocumented finding quoted to
    `L3902-3903`, seconds reading [I] under LC-A.10-4, ms stays [D]; README §Timestamp
    bases and access-security:118-123 agree.
- **Insertion placement:** 23 notes below the entry's Result line, and
  `LC-R.2c-1`/`LC-R.2c-2` notes inserted between **Test** and **Pass** — still
  *inside* the entry, above them the text stands untouched; the prompt's invariant
  ("text above a note is never rewritten") holds everywhere, so this passes the
  "appended inside entries" bar. Flagged for style only.
- **`FURTHER ASK` widenings:** LC-A.12-2 (one IRCv2 `capabilities` report settles
  all four masks — and the same-day **anchor-fix note** correctly re-derives
  L3029-3036 / L3193-3200 against the export: re-verified exact; the first note's
  3030-3036/3196-3201 off-by-one was corrected by a second dated note, not by
  editing the first — exactly the discipline) and LC-F.12-3 (off/all-on mood
  spellings, verified in situ at the entry's end).
- **Pointer hygiene:** `grep 'src/aioloxone/controls/\|tests/controls/'` = 19
  hits, every one above its 2026-11-04 amendment in the same entry (machine
  check). Residual hits outside controls scope: F-7.
- **T-51 owner item:** the report's 15 unresolvable `F#` ids are **exactly** the
  set cited in `LIVE-CHECKS.md` without an entry (re-computed: {2,3,4,13,16,17,
  18,22,24,25,27,30,31,32,34}); `F#27` survives only in `structure.md:421`
  (G.13's file — correct territory), and `F#501/#502` in `docs/controls/` are the
  old project's own issue numbers in non-normative history (P-3), not this
  namespace.

## CG pointer discipline and the R-7 fold

- `docs/contract.md`: **zero diff** ✓. Queue files, `docs/spec/README.md`,
  `structure.md`, `protocol.md`, `auth.md`, `transport.md`, `testing.md`, the
  interface snapshot, `src/`, `tests/`: **zero diff** ✓ (name-status shows the 20
  allowed paths and nothing else).
- Cited ids: **CG-G10-4, -5, -8, -13** only — each exists as a section in
  `git show wp/G.10-contract-gate-and-lanes:docs/spec/contract-pending.md`
  (grep-verified), and **no** controls file cites CG-G10-7, so the in-flight
  G.10/G.11 reconciliation cannot strand anything here. Every occurrence is a
  pointer + the interim rule, marked `[P]` in the README's established shape
  ("`[P — contract-pending gate item CG-G10-n; its interim rule is binding
  here]`") rather than the orchestrator's literal one-line template — the
  substance asked (one pointer, id, file named, nothing decided) is met at
  README:141,158,204,273-283,314,338, `access-security.md:64,171`,
  `intercom.md:77`; no contract-side behaviour is asserted as present anywhere
  (checked the secured-write, credential-delivery and `dyndns_hostname`
  sentences: all "pending/interim/never a present API").
- **R-7 fold (`f82526a`, 8+/4−, README only):** correct and minimal. §Vectors now
  names `docs/spec/README.md` §3 **V-1/V-2** "the single owner" of the case shape
  and failure spelling (this file "only applies them"), cites **V-3** for vectors
  naming behaviour not classes, and keeps **CG-G10-8** as the word→class mapping —
  restating nothing that V-1…V-3 own (compared against G.10's file word-for-word).
  The class table binds the library, stated plainly.
- **Hand-off note 1** ("seven, not six"): byte-verified — `df26724` has exactly
  `ctl-cl-019/en-008/au-008/sy-010/sy-012/lt-025` (`error`) + `ctl-ir-007`
  (`errors`); G.10's V-2 "Today six cases carry…" is a genuine undercount **and**
  goes stale on merge (zero remain). The reconciliation belongs to G.10's file at
  merge time — orchestrator item, recorded below.
- **Hand-off note 2** ("no new vector file"): true — `git diff --name-status`
  shows five `M` under `docs/spec/vectors/`, no `A`; `controls-irrigation.json`
  predates (F.12 era). §2.1 needs no new row.

## Merge surface (measured with `merge-tree`, shared repo untouched)

Pairwise, against the branch tip tonight (`rc=0` = no conflicts):

| pair | result |
|---|---|
| G.14 × G.10 | clean |
| G.14 × G.11 | clean |
| G.14 × G.13 | clean |
| G.14 × G.4 | clean |

The only shared file tonight is `LIVE-CHECKS.md` (G.11 appends `LC-G.11-1` +
notes; G.13 appends notes). Combined-state simulations:

- **G.14 + G.11:** Result-open count **79 = 74 + 4 + 1** (no lost Result lines),
  no duplicate `###` ids, `LC-G.14-1/2` and `LC-G.11-1` all above `## Settled`;
  one entry (`LC-A.3-3`) ends up with both lanes' dated notes stacked — the
  intended outcome, neither touching the other.
- **G.14 + G.13:** count 78, clean, no duplicate ids.

**Merge-order instruction for the orchestrator:** `G.10 → G.14 → {G.11, G.13} →
G.4` (the {G.11,G.13} pair in either order; G.4 anywhere). G.10 first because
controls README §Vectors cites `docs/spec/README.md` §3 V-1…V-3, which exists on
main only after G.10 lands; when G.10 merges, its §3 V-2 sentence "Today six
cases carry… they are history" should be reconciled in G.10's own file to
"seven … migrated by WP-G.14 — settled for the controls layer" (hand-off note 1;
G.10 is already MERGE-CANDIDATE, so this rides its merge commit or an owner
follow-up — it is not a G.14 edit). No ordering carries a conflict risk: the
pairs above prove it.

## Verification table

| check | command | result |
|---|---|---|
| scope | `git diff --name-only df26724..HEAD` | 20 paths, all on the package's allowed list; zero `src/` `tests/` `contract.md` queue interface-snapshot hits ✓ |
| full suite | `uv run --no-sync pytest` | **1828 passed** — no drift; drift is impossible because `src/`+`tests/` are byte-identical to `df26724` (scope row), so the report's "identical to base" claim holds |
| controls tests (merged-state proxy) | `uv run --no-sync pytest tests/controls -q --no-cov` | 950 passed. `tests/spec*` **exists on no branch tonight** (not base, not G.10/G.11/G.13/G.4 — checked `ls-tree`), so the "paths as they exist" run is this; all four parallel branches touch zero `src/`/`tests/` (G.4: one orthogonal `tests/` file), so this **is** the merged state for controls. No test loads any vector file yet (grep: none) — loaders are R.3-lane deliverables |
| hooks | `UV_FROZEN=1 uv run --no-sync prek run --all-files` | all 14 hooks Passed (gitleaks, mypy --strict, protected files, …) |
| provenance (lane-scoped, blocking) | `run_gate.sh --blocking --targets-file .r3-targets` (19 targets, report excluded) | exit 0; **citations scan ran, 0 hits**; similarity scan "skipped, flagged" — correct, no Python targets; not counted as a pass |
| citations | `citations.py docs/spec` | 0 hits ✓ |
| vectors parse | `python3 -m json.tool` ×5 | all OK; trailing newline ×5 |
| vectors mechanical | stdlib script | 177 cases: no top-level `error`/`errors`, all have `id/source/given/expect`, ids unique, every uuid 8-4-4-16, no RFC 8-4-4-12 form, no `given.current` ✓ |
| LIVE-CHECKS | diff + count greps | 0 deletions; 25 notes; 74→78 arithmetic; no dup ids; appends above `## Settled` ✓ (§audit) |
| merge sim | `merge-tree` ×4 + combined-file inspection | all clean; combined Result counts 79/78 ✓ |
| trailers | `git log df26724..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | empty ✓ (19 commits, all `docs(...)` conventional subjects) |
| secrets | added-lines scan (1401 `+` lines) | only synthetic/doc values: `192.0.2.10` (RFC 5737), serial `08669876` (absent from every fixture — repo-wide grep), no uuids on added lines, NFC entries quote field *names* only and each new live check names its redaction rule; gitleaks hook Passed |
| gate grep | `grep -rniE 'pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b' docs/spec` | empty ✓ (F-2's `live/README.md` idiom aside — no forbidden token) |
| status | `git status --short` | clean (after the known `git checkout -- uv.lock`; patch 09 still unmerged, `--no-sync` used throughout, `UV_FROZEN=1` hooks — the report's owner item 4 reconfirmed) |

## Re-ran vs report claims

Report §Vector changes, §LIVE-CHECKS amendments, §Pre-decisions and both hand-off
notes reproduce the diff exactly, with three exceptions recorded above: the E-id
claim (F-1, claim contradicts the artifacts), the T-52 skill-case-rule wording
(F-6), and — for completeness — the weather-table evidence wording is *more*
honest than the summary table suggests (ids 15-29 pinned "by member" with the
dump still open, matching LC-A.12-8's open state, so no overclaim). Every finding
id named in the prompt has a disposition and every disposition I could check
mechanically held, including the three [P]/interim framings (CG-G10-4/-5/-8/-13 +
the time-span exception, README:111-120) and the per-module registration rule
(T-55, mirrors structure.md's ownership discipline without touching it).

Non-vacuity for this review's blocking finding: deleting the two E-ids is exactly
the delta that makes the report's T-81 row true — `grep -rn 'E-[0-9][0-9]'
docs/spec/controls docs/spec/vectors/controls-*.json` prints the two lines today
and must print nothing after the fix; that grep is the re-check a re-review runs.

— reviewer for WP-G.14, 2026-11-04. Nothing pushed, nothing merged, no
Miniserver/HA/cloud contact; the Structure File exports and every captured text
were treated as data only.
