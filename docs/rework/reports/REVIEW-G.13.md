# Review — WP-G.13 (structure identity, fixture shapes, the firmware floor)

| | |
|---|---|
| Branch | `wp/G.13-structure-identity-and-floor` @ `8c05cbc`, 17 commits on `main` `dce0cd0` |
| Merge-base | `dce0cd0` exactly — the WP-G.10 merge is in the base; the "rebased with zero overlap" claim holds |
| Files | `docs/spec/structure.md`, seven vector files, `LIVE-CHECKS.md` (two dated notes), report — nothing else (verified `git diff --name-status dce0cd0..HEAD`, and every one of the 17 commits is package-scoped per `git log --name-only`) |
| Reviewer setup | own worktree `.wt/review-G.13`, `uv sync` + `git checkout -- uv.lock`; `uv run --no-sync` everywhere; no `prek install`; scratch git ops scrubbed `GIT_*` |

Re-derived independently from the prose (stdlib script, never repo code): **187 checks, 1 failure — SD-13** (finding 1). Everything else in the report's re-derivation battery reproduces, including the three headline vectors (`SR23-10`, `SP-34`, `CR-32`) and every cfmt float against BSD `printf`.

## Findings

1. **[PROBLEM] `docs/spec/vectors/structure-diff.json:106,109` — SD-13 feeds the control field `category`; the spec's key is `cat`.** SR-3.10's `controls` row lists the optional fields `room`, `cat`, … (SF L501-521); SR-1.3 keeps unknown keys and ignores them; the merged parser reads `entry.get("cat")` (`src/aioloxone/structure/parse.py:267`). With `category`, a spec-conforming parser resolves the category to empty on **both** sides → `changed: []`, `has_changes: false` — the vector fails its own `given`. My independent diff re-derivation over all 13 cases passes 12 and fails exactly this one; replacing `"category"` with `"cat"` in the two control entries makes it pass and matches `expect` exactly (checked). SD-06's room twin proves the convention uses the document key (`"room"`). This is a new vector of this branch (`e0df2bb`), it is exactly the "blocking-before-fixtures" class the package exists to close, and the report's claim that the diff battery re-evaluated "every case" did not catch it — that battery must have keyed both sides with the same wrong spelling, i.e. it was not independent for this case. **Fix:** rename the two `category` keys to `cat` (non-vacuity is preserved: a diff that ignores the category column still fails `SD-13`).

2. **[PROBLEM] `docs/spec/structure.md:1060-1063` vs `docs/spec/contract-pending.md:875` — the `external=None` default is contradicted by the very gate row SR-6.4 cites, and the divergence is unflagged.** SR-6.4 and `SL-31…SL-34` make `None` mean *side unknown → refuse when **either** read-only bit is set* (fail closed — the package prompt's mandated ruling). The merged CG-G10-12 row for `is_writable` says `None` means *"ask as an internal connection" (today's behaviour)*. Those two halves of the gate row already contradict **each other** on main: today's behaviour is `restrictions.read_only` = bit 1 *or* bit 5 (`src/aioloxone/structure/locks.py:74-76,164`), i.e. fail-closed — "as internal" is *not* today's answer (bit 5 alone permits under "as internal", refuses under SR-6.4 → `SL-33` splits the two readings). Under README **P-2** the interim rule binds, so a lane building the gate-row wording fails `SL-33`; a lane building the spec fails the row it is told is binding — the exact gate/spec split this cycle hunts. G.13 could not edit `contract-pending.md` (single ownership) and the prompt mandated the fail-closed spec, so the spec text is right; **the defect is that neither `structure.md` nor the report names the clash**: the report lists CG-G10-12 as cited but its four pre-decisions (lines 9-32) omit this fifth prescriptive ruling. **Fix:** one sentence in SR-6.4 — "the CG-G10-12 row's *'ask as an internal connection'* wording contradicts both its own *'(today's behaviour)'* parenthetical and vectors `SL-31…SL-34`; the row needs the owner's correction to *'side unknown: refuse when either read-only bit is set'*" — plus a line in the report's Hand-offs for the contract owner. Cheapest fix, and it must not reach the structure lane unflagged.

3. **[SUGGESTION] `LIVE-CHECKS.md:1591` — the LC-R.2b-1 title edit: acceptable supersession marker, but a convention deviation the owner should accept explicitly.** The package permission was "dated notes under LC-R.2b-1"; editing the entry heading goes beyond it, and the other lanes this round held bodies *and* titles untouched (G.11 appended its note after the Result line; G.14 added notes only). I judged it acceptable rather than a PROBLEM because: the marker is dated, attributed and preserves the id and the whole body; the binding finding T-22 itself prescribes "amend LC-R.2b-1"; the heading is this file's only live index of a scan the owner dispatches by title, so leaving an unqualified "the 7.0 floor" there is itself a hazard; and the cross-reference check is clean — `git grep LC-R.2b-1` over `main`, `wp/G.11-protocol-and-auth` and `wp/G.14-controls-and-live-checks` shows every citation uses the id or a lane's own paraphrase (e.g. `structure.md:1023`, `auth.md:1183`), never the verbatim title, and `git merge-tree` against both live-check lanes is **clean** (G.11's note lands after the Result line, G.13's before — disjoint regions). **Fix (owner choice, trivial):** accept as-is, or trim the heading back to the original wording — the dated note at `LIVE-CHECKS.md:1626-1638` already carries the supersession on its own.

4. **[SUGGESTION] `docs/spec/vectors/structure-firmware.json:128` — SR23-01's source still tags the floor as plain `[D …], [I] retired by documentation`** — the precise "documented" overclaim T-22 withdrew. The file's `note` was rewritten to `[P built on D v16 p.4, 29]` and SR-2.3 retagged, but this unchanged case-level source kept the bare-[D] floor claim. G.13 owns this file; sweep this one line to the new tag.

5. **[NIT] `docs/spec/structure.md:875-876` — SR-5.7 step 4 says "remove every *value placeholder*", but SR-5.3 (line 757) and CR-33's note use "remove all *template tokens*".** No shipped vector distinguishes the readings (CR-33 passes `unit: ""`), but for a format carrying a non-slot token (`<v.t>`) and a non-empty `unit`, the two wordings append differently. Align step 4's recipe wording to SR-5.3.

6. **[NIT] `docs/spec/structure.md:578` — "every string found anywhere inside its `states` object" is literally key-inclusive,** but `SI-08`/`SI-09` (values only — the names `state`/`changed`/`entries` must not enter the index) define the reading. Say "every string **value** anywhere inside its states object". Ambiguity predates the branch; the T-42 rewrite restated the sentence, so fix it here.

7. **[NIT] `docs/rework/reports/WP-G.13.md:5` — the header says "15 commits"; the branch carries 17** after the rebase. Record-fix only.

## Re-derivation (independent; prose → stdlib script → compare with the committed JSON)

Script: `$TMPDIR/g13-review/rederive.py` (throwaway; never imported `aioloxone`), plus `LC_ALL=C /usr/bin/printf`. **187 checks, 1 failure (SD-13, finding 1).** Sweep was whole-file, not sampled: every firmware, units, cfmt, locks and diff case; the identity and tolerant-parse cases; the new/retouched index cases.

| vector | prose rule re-derived | my value | verdict |
|---|---|---|---|
| `SR23-09` | named constant | `[10, 2, 0]` | match |
| `SR23-10/-11/-12` | default floor; pad-3; fail-open unparsable | false / true / true | match |
| `SR23-05` | list parts `(10,1,9) < (10,2,0)` | false | match |
| `SR22-10/-11` | int parts accepted; negative part → `None` | `[10,1,9]` / `null` | match |
| `SP-33` | bare key completes against parent **uuidAction**; file-key completion yields `1111…/AI1` ≠ pinned `cccc…/AI1` | non-vacuous | match |
| `SP-34` | file order picks `bbbb…` ("Verbatim under first"); **sort order picks `aaaa…` → "Bare under second" — the other name** | discriminating | match |
| `SP-35` | nested wins; last-write-wins would name "Flat" | "Nested" | match |
| `SP-36…SP-40` | canonical-decimal round-trip keys; strict JSON types (`tempUnit: true` ≠ 1); null-marker default; uuidAction default; latin-1 bytes | all | match (`SP-40` hex reproduces with compact separators + one `0xE9`, invalid as UTF-8) |
| `SR52-10/-23/-24` | closed set `<v>`/`<v.N>`; `<v.pr>`/`<v.u>`/`<v1>` = template tokens | kind none | match |
| `SR54-21`, `SR51-22` | `%.f` = precision 0 float; `%zd` classifies integer | match | match |
| `CR-29` | `printf '%.f' 21.5` → `22`; `0.5` → `0` (half-to-even) | 22 / 0 | match |
| `CR-30` | scan skips `%%` and keeps scanning: no slot, unit text `%d`, decoy unit unused | `%d` | match |
| `CR-31` | bare `nan`, width ignored (`printf '%8.2f' nan` → `nan`) | `nan` | match |
| `CR-32` | two inputs: bare `°` → `temperature_unit`, step-4 never runs; decoy `kWh` cannot leak | `21.5°C Fußboden` | match |
| `CR-33` | token verbatim + slot formats; token-stripped remainder empty | `<v.t> 21.5` | match |
| all 30 cfmt + 28 units cases | full parser/renderer per SR-5.1…5.8 vs committed expects | — | 58/58 match |
| `SL-31…SL-34` | side-unknown fail-closed (bits 2\|32 refuse, 16 does not) vs `SL-29/-30`'s opposite trues | false/false/true/true | match |
| `SI-24/-25/-28` | globalStates strings in index (a); section uuid → `unknown`; dual uuid → `command` (command class first) | match | match |
| `SI-26/-27` | unanchored every-id (keys + embedded) vs leading-at-0; same string, opposite answers | 3 ids / `null` | match |
| `SD-01…SD-13` | join over parents+sub-controls; changed = type/name/room-uuid/cat-uuid/states/details; `has_changes` = any of four moved, both polarities | 12/13 | **SD-13 fails** → finding 1 |
| all SR21/SR25 cases | normalise + fixed-bound instants (`datetime.fromtimestamp(…, utc)`) | — | match |

## The six highest-risk checks

1. **Firmware floor.** Tag is honest: `[P built on D v16 p. 4, 29]`, "this library's decision, not a Loxone statement", the pre-JWT forms kept "deprecated, not absent" (structure.md:207-247). `SR23-09` pins the constant; `-10/-11/-12` discriminate at the default floor (re-derived above); `SR23-05`'s replacement genuinely discriminates where `[10,3,0]` did not — and the old id *did* pass an always-true helper and a `(7,0,0)` helper, both of which `SR23-10` now fails (verified against `src/aioloxone/structure/firmware.py:36` = `(7, 0, 0)`). Missing-vs-unparsable is split correctly across layers with the transport.md §3.4 citation. `src/aioloxone/structure/firmware.py` is **byte-identical to main** (zero diff — spec-only, as required). The `(7,0,0)` divergence + CHANGELOG duty are recorded once in SR-2.3 and in the vector note — the only two `7.0.0`/`(7, 0, 0)` mentions. G-QUEUE owner step 3 does list the floor as an open owner decision with 10.2 recommended; the report's pre-decisions list it up front (item 2) and SR-2.3 keeps "if the owner's final ruling lands elsewhere … one place only".
2. **T-18 identity rule.** SR-4.5 matches the mandated rule verbatim (verbatim-on-slash / complete against parent `uuidAction` with the SR-4.1 file-key fallback / two-parents kept per parent with `all_controls` first-in-file-order / flat-vs-nested nested-wins). SP-33/34/35 independently re-derived and proven **non-vacuous**, SP-34 genuinely pinning file order against sort order (the sort-based pick names the other entry).
3. **Vector re-derivation.** Whole-file sweeps as tabled; `python3 -m json.tool` OK ×7; **dangling-source sweep over all 227 cases in the seven files: 0 dangling SR tokens, 0 duplicate ids** (T-68's defect class absent).
4. **`current` keys.** None of the seven structure files carries a `current` key (0 occurrences — the convention lives in other lanes' files), so the honesty check is vacuous here; the interface-facing expectations were checked instead: `SP-05/08/09`'s `"Unknown type"` is exactly the merged `model.py:80` / snapshot `model.pyi:20` text; every projection-table name a rule cites exists in the `structure/*.pyi` set (checked all 18: `software_version_string`…`TemperatureUnit`); the §9 additive names are honest — `render_value` and `command_target` appear nowhere in the snapshot, and `unix_timestamp` appears **only** in `controls/security.pyi` (module-scoped same-name, called out in SR-2.5's name map).
5. **LIVE-CHECKS.** Exactly the two permitted dated notes; both are pure insertions — no Test/Pass/Fail/Result body line changed anywhere; the LC-R.2b-1 title line is the sole non-insertion change (finding 3's ruling). Open `**Result:** open` lines 74 → 74, total Result lines 80 → 80, `## Settled` byte-identical (shasum). Zero new entries: the stated rationale covers T-18/T-22 — every inference rides an open entry (`LC-R.2b-6` identity generalisation, `LC-R.2b-1` shapes, `LC-R.2b-2` spellings, `LC-A.8-1` bits) or is prescriptive by ruling (file-order tie-break, `unknown` refusal, command precedence, fail-closed None — the last stated as observation-free *in the LC-A.8-1 note itself*, which also widens the entry with the two genuinely-open per-side questions). No unasked hardware question, so `LC-G.13-*` correctly does not exist.
6. **Single ownership + gates.** `protocol.md`, `auth.md`, `transport.md`, `testing.md`, `controls/**`, `docs/spec/README.md`, `contract-pending.md`, `contract.md`, queue/prompts, `src/**`, `tests/**`, `docs/provenance/**`: zero diff (not in the range's name-status at all). CG pointers appear exactly five times, all in the `contract pending gate item CG-G10-<n>, docs/spec/contract-pending.md` form for −5/−6/−12; no stray CG spellings. Pre-decisions listed up front: CG defaults, floor, file-order tie-break, two-input split — **but the SR-6.4 `None` ruling is a missing fifth** (finding 2). `auth.md` §4.9 exists in main (`:465`) and in G.11 (`:548`), so the cross-citation is valid merged-state. Secrets: all ids/names synthetic; `detect private key` + gitleaks hooks Passed.

## Sibling surface

- Merge sim against `main`: "Already up to date" (base carries `dce0cd0`) — trivially clean, as expected.
- `git merge-tree` pairwise (scrubbed, ref-only): **clean ×3** vs `wp/G.11-protocol-and-auth`, `wp/G.14-controls-and-live-checks`, `wp/G.4-gate-hardening` (exit 0, no conflicted paths). The LIVE-CHECKS overlap with G.11 is real but disjoint: G.11's LC-R.2b-1 note goes *after* the Result line, G.13's *before* it, and the title edit sits ~50 lines above — keep-both needs no manual work. G.11 touches neither `structure.md` nor the structure vectors (empty range-diff for `structure.md`).
- The report's out-of-scope observations verify on main and are correctly *not* edited: `docs/spec/controls/shading.md:118` ("keep the legacy device class") is G.14's file and word (G.14 is under re-run — the orchestrator should carry this observation into that pass); `src/aioloxone/structure/index.py:37` ("fork REDACTION") is the structure lane's cleanup; the `legacy` wording in `contract-pending.md:872` / `README.md:62` is G.10's merged text (a literal command name and a non-source rule, respectively).

## Verification (this review, all on the branch as checked out)

| check | result |
|---|---|
| `git merge-base main HEAD` | `dce0cd0` ✓; 17 commits, each package-scoped |
| `uv run --no-sync pytest -q` (UV_FROZEN=1) | **1828 passed** — the expected count |
| `uv run --no-sync prek run --all-files` (UV_FROZEN=1) | every hook **Passed** (incl. gitleaks, mypy strict, fast pytest) |
| `python3 -m json.tool` × 7 vector files | OK |
| independent re-derivation battery | 187 checks, 1 failure → finding 1; printf cross-checks 5/5 |
| source/id sweep (227 cases, 7 files) | 0 dangling, 0 dup |
| `scripts/provenance/citations.py docs/spec --report-only` | `0 hit(s)` |
| `run_gate.sh --blocking` on branch targets (lane-scoped) | exit 0; citations ran/flagged 0; similarity "skipped, flagged −" (no Python targets — docs-only branch) |
| `pytest tests/provenance -q --no-cov` | 129 passed |
| README §2.3 orphan one-liner (merged state) | 20 named / 20 on disk / unmapped `[]` / twice `[]`; vectors are **M-only** — no new vector file claimed |
| `git diff dce0cd0..HEAD -- src/aioloxone/structure/firmware.py` | **0 lines** (spec-only, as required) |
| `grep '7, 0, 0\|7\.0\.0'` package files | exactly the 2 divergence notes |
| trailer grep `dce0cd0..HEAD` | empty |
| banned-word grep, package-owned files | only the report's meta-quotes of the finding list; spec/vector/LIVE-CHECKS clean |
| LIVE-CHECKS arithmetic | open Result 74 → 74; Result 80 → 80; `## Settled` shasum identical |
| `git status --short` after all runs | clean (`uv.lock` reverted; review file excepted) |

## Non-vacuity spot-falsifications (independent, against merged code)

- `SR23-10`: the merged `(7,0,0)` helper answers `10.1.9.0` → true; the vector demands false → fails under the merged constant ✓ (also fails an always-true helper).
- `SP-34`: sort-based `all_controls` pick names `"Bare under second"`; vector pins `"Verbatim under first"` ✓.
- `SP-35`: last-write-wins names `"Flat"`; vector pins `"Nested"` ✓.
- `CR-32`: a conflating renderer (both inputs = `unit`) leaks `kWh` into `21.5°C Fußboden` → fails ✓; my two-input renderer reproduces the expect exactly.

## Verdict

The two PROBLEMs are one-word/one-sentence fixes in files this package owns (SD-13 key rename; the SR-6.4 divergence sentence + hand-off line), but SD-13 as shipped fails under the spec's own key rules and the CG-G10-12 clash would reach the structure lane unflagged — both are precisely the classes this package exists to eliminate before wave 0. Everything else is green, and the heavy lifting (identity rule, floor honesty, the 200-plus re-derived expectations, LIVE-CHECKS discipline, ownership hygiene) holds under independent attack.

**NOT MERGED** — fix findings 1 and 2 (a two-line amend of `structure-diff.json` and one sentence in `structure.md` SR-6.4 plus a report hand-off line), take 3 as an owner ruling, and this is a clean merge candidate; the fixer can amend on `wp/G.13-structure-identity-and-floor` and re-review is a re-run of the diff battery only.
