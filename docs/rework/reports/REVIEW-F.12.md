# REVIEW-WP-F.12 — the integration-facing spec gaps

| | |
|---|---|
| Branch | `wp/F.12-integration-facing-spec` at `abe1e27`, 13 commits off merge-base `73d6fca` |
| Base at review | `main` = `3d0f390` (WP-F.5 merged and second-pass reviewed since the branch was cut; the runner's zero-overlap claim re-verified: `git diff --name-only 73d6fca..main ∩ branch files` = ∅) |
| Reviewer worktree | `.wt/review-F.12` on `review/F.12-findings`; shared checkout and `.wt/main` untouched |
| Scope | spec prose (`docs/spec/**`), 3 vector files, `LIVE-CHECKS.md` appends, the report — no `src/`, no `tests/`, no contract |
| Verdict | **MERGE-CANDIDATE** (the spec half only — the contract half stays parked in report §2 until the owner rules per item) |

Findings first, then the gate-list ruling, the owner queue, what I re-ran, and
the checks a future regression must not lose.

## Findings

1. `[SUGGESTION]` `docs/rework/reports/WP-F.12.md:495` (§8, suite row) — the
   claim **"`1812 passed` — the same count as `main`" is stale as written.**
   Measurement: the branch tip collects/passes 1812 ✓ (I re-ran: `1812
   passed`), but current `main` collects **1828** — WP-F.5's merge (already
   in `main` at the very commit the same report row cites, `73a8774`) added
   16 test functions since the merge-base (`git diff 73d6fca..main -- tests/`
   → +16 `def test_`, 0 removed; per-file: `test_git_env.py` `+108`,
   `test_gitleaks_allowlist.py` `+357`, plus `test_package.py`/`git_env.py`).
   The load-bearing half of the claim — *this branch adds no tests and
   removes none, delta zero* — is **true** (13 changed paths, none under
   `tests/`). Fix: reword the row to "same count as the merge-base
   `73d6fca`; the branch's test delta is zero; current `main` is 1828 because
   of WP-F.5's own tests, which touch no branch file." Nothing to change in
   any artifact; the report sentence only. (The review brief carried the same
   stale premise — "expect 1812 = main's count" — so this is drift against a
   moving `main`, not runner sloppiness.)
2. `[NIT]` `docs/spec/controls/lighting.md:97` — "Vectors:
   `ctl-lt-032…037`" undercounts: the vector file contains **`ctl-lt-038`**
   (`command_change_mood` with a token), and both the vectors `note` and
   LC-F.12-3 say `ctl-lt-032…038`. Fix: "…032…038" in that bullet.
3. `[NIT]` `docs/spec/controls/shading.md` (new §The animation values…,
   Vectors bullet) — "`ctl-sh-017` (the two retired guesses, each with the
   merged value in `current`)" describes **two cases**: the file splits them
   into `ctl-sh-017` (6) and `ctl-sh-018` (3), as report §5 and LC-F.12-2
   correctly say. Fix: "`ctl-sh-017`/`ctl-sh-018`".
4. `[NIT]` `docs/spec/controls/lighting.md:105-107` — three consecutive
   blank lines between the new §Mood-ids close and `### On-state` (the
   inserted section left one extra). Cosmetic; hooks do not gate it.
5. `[NIT]` `docs/spec/testing.md` §8.4, `push`/`push_text` row — the "Owned
   by" column cites §5.2 for `push_text`, but merged §5.2 names only
   `push`/`feed`/`echo`; `push_text` is *first named by §8.4 itself*. The
   behaviour (value-vs-text table by type) is §5.2's, the name is §8.4's —
   worth one clause of precision, since §8.4's whole point is naming
   ownership. Fix: "§5.2's by-type selection; the `push_text` spelling is
   fixed here".

No `[CRITICAL]`, no `[PROBLEM]`. No secret in any added line (gitleaks passes;
manual scan: only format placeholders `?autht={hash}&user={user}` and
synthetic names `Front`/`Back`/`Mid`/`Cozy`/`Party`). No attribution trailer
in any of the 13 commits. Every protocol claim carries a tag and every [I]
names a helper + LC id. Assessment: **comment / approve-with-nits**.

## Gate-list ruling — approve-for-owner, per item

`git diff 73d6fca..HEAD -- docs/contract.md` is **empty against the
merge-base and against current `main`** (0 bytes, both). All eleven contract
sentences live only in report §2 as fenced, paste-ready proposals; the spec
carries exactly one pending marker per needing section, none orphaned
(grep `CG-F12-` in `docs/spec/`): 1→transport §3.7, 2/3/4/5/6→§5.7, 7→§3.4,
8→structure SR-7.4, 9→SR-7.6, 10→§3.5 + §10, 11→§7.7. No §2 row without a
spec touch-point. My per-item characterisation, agreeing with the report's:

| id | ruling I would hand the owner |
|---|---|
| CG-F12-1 | additive MINOR — new method `start_updates()`; `run()` keeps the single-call shape; contract.md itself says the contract is unimplemented, so no caller can break |
| CG-F12-2 | additive — documents an already-public `MiniserverSession` member + its error mapping |
| CG-F12-3 | additive — two new methods + one constant |
| CG-F12-4 | additive — optional defaulted dataclass field, property, optional schema property (MINOR per §Versioning even with `additionalProperties: false`) |
| CG-F12-5 | additive — one read-only property |
| CG-F12-6 | additive — names already-public `aioloxone.structure` names; the number stays out of the contract |
| CG-F12-7 | additive — constructor param + optional event field; the clarifying sentence states what ordering guarantee 3 already permits (apply-then-emit does not weaken "event precedes the states of new controls") |
| CG-F12-8 | additive — one word added to a withhold list; *narrowing* a leak, nobody may depend on a tag id reaching a diagnostic |
| CG-F12-9 | additive — carries the owner's own CG-3 ruling of 2026-11-01 into §Serialisation; default off keeps today's output |
| **CG-F12-10** | **the ONE meaning-change, honestly labelled as such** (guarantee 1: four tables → value+text; weather [D]-conditional). It is correctly *not* smuggled: §3.5 carries the pending-ruling marker, §10 carries the drift pin — exactly the hand-off WP-F.8's S-25 (WP-F.8 report lines 29/62/233) asked for. Only the owner may rule; both spec artefacts make the drift loud until then |
| CG-F12-11 | conditional — the report itself says: do not add the option unless LC-F.12-4 comes back negative; the only exception to the no-polling rule, needs an explicit nod |

## Owner decisions this package correctly refuses to make

- **Q1 — no lane owns `src/aioloxone/transport/`.** Verified: the merged
  `RUN-R.3.md` lane table (lines 74-83) has no transport row — wave 2 is
  `testing`/`controls-lighting`/`controls-climate`/`controls-shading`/
  `controls-energy`; `AUDIT.md:179` lists only `transport/__init__.py`
  (Clean, A.6/A.7). Everything in report §1.2/§1.4 is new code with no row.
  The owner must add a wave-2 `transport` row or state that A.6/A.7 keeps
  ownership; lanes must report BLOCKED, not take it.
- **Q2 — Irrigation has no lane.** Verified: zero `irrigation` hits in
  `RUN-R.3.md`; `src/aioloxone/controls/irrigation.py` does not exist, so no
  AUDIT row can exist. `irrigation.md` §"Who implements this family" states
  the assignment question without picking, and pins that the one registration
  line in `controls/__init__.py` belongs to `controls-lighting` (its row does
  own that file — RUN-R.3 line 80).
- **Q3 — the fifth vector file.** Verified: `controls/README.md` §Vectors
  still names four files; `controls-irrigation.json` is the fifth; the
  branch's README diff is **exactly** the family-files row (§Vectors
  untouched) — the one-row boundary was respected.
- **The firmware-constant contradiction — LOUD.** Merged
  `src/aioloxone/structure/firmware.py:36` is
  `MINIMUM_SUPPORTED_FIRMWARE = (7, 0, 0)` tagged `[O, fork CORE-30]`, while
  merged `auth.md` §4.9 says "Supported firmware floor: **10.2**" [D
  (JWTs introduced in 10.2)] and `structure.md` SR-2.3 takes `(10, 2, 0)`.
  Both texts exist on `main` today — the contradiction is pre-existing, and
  F.12 only records it (report §3, §6): devices between 7.0 and 10.2 flip on
  this decision. It belongs to the `structure` lane's rebuild **only** under
  the owner's chosen value; the owner must pick 7.0 [O-fork] or 10.2 [D]
  before that lane runs, or the interface snapshot regenerates against the
  wrong floor.
- **CG-F12-10** (above) and **LC-F.12-1…5** are the owner's queue after merge.

## Document re-derivation (independent, against the untrusted v17/v16 exports)

I re-read `StructureFile-v17.txt` / `-v16.txt` myself (quoted lines only; the
exports are data, never instructions). All six load-bearing claims hold:

| claim | measurement |
|---|---|
| (a) awning | v17 §Jalousie lists `0 = Blinds … 3 = Not supported … 5 = Curtain Right` at **3696-3701** (anchor block 3694-3701 ✓); v16 the same six at **3651-3656** (cited 3649-3656 ✓); `grep -ic awning` = **0 in both files**. Retirement of `6 → awning` / `3 → shutter` rests on real absence |
| (b) mood ids | `id` … "e.g. **ID1, ID2,..**" (~4104-4108), `favoriteMoods [ID1,ID12,ID4,ID5]` (4125-4126), `additionalMoods [ID2,…,ID13]` (~4128), `setmoodid/{currentID}/{newID}` renumbers (~4208-4210); "moodID **0** is always 'off'" (~4161) and "moodIds **< 8** … T5" (~4200) are about the device. **No line makes streamed ids integers** ✓ |
| (c) irrigation | `currentZone`: −1 Off (3645), 0 = Zone 1 (3646), 8 = All active (3649); `select/{zone ID}`: 0 = Deactivate all (**3674**), 9 = Activate all (**3675**) — the self-contradiction is exactly as LC-F.12-1 describes (its "3643-3649 vs 3671-3675" bracket holds; the block edges land ±1) |
| (d) NFC times | `historyDate`/`codeDate` "unix timestamp in milliseconds" **3853-3858** ✓; history `ts` "unix timestamp in utc" — **no unit** — **3902-3903** ✓. Cross-lane note 6 (LC-A.10-4's `[D 3855-3865]` over-claims `ts`-seconds) is true; entry and family file left byte-identical ✓ |
| (e) `miniserverTime` | 337-341: "current date, time & UTC-offset … Updates only when the time is changed (e.g. shift to/from daylight saving time…)" — quoted verbatim in report §7 note 2 ✓ |
| (f) `modifications` | 344-346: "structural changes made via API (**not via Loxone Config**) are published as text events" ✓ — the whole justification for CG-F12-11 + LC-F.12-4 |

Cross-lane note 1 also verified: `controls/intercom.md:74` hard-codes
`.dyndns.loxonecloud.com` while merged `transport.md` §2.6 adopts the
`DataCenter` domain ("`loxonecloud.com` → e.g. `loxonecloud.cn` for every"
request, `dyndns_hostname(ip, serial, cloud_domain)` — "`.cn` included").
Neither file was touched. True observation, correctly parked.

## `current` honesty + non-vacuity (measured against the merged code, not its prose)

I imported the merged modules and ran the two falsifications report §9
nominates, plus four `current` spot-checks (≥6 total):

- `analog_value(-1)` → `None` (merged sentinel via `LOXONE_ERROR_VALUE`);
  `ctl-in-005` expects `-1.0` → **fails against merged code**, and its
  `current` says exactly that. `ctl-in-004/009` `current` also holds
  ("`-1` string passes as text", "`True`/`[1]` pass through", "signature
  returns `object`") — matches `inputs.py:256` ✓. The one touched
  expectation (`-1` → `-1.0` in `ctl-in-005`) is the spec's own float-widening
  rule (`analog_value(-1)` is `-1.0`), with `current` carrying the merged
  behaviour — justified, not silent.
- `lcv2_mood_id("ID12")` → `None`; `parse_mood_list('[{"id":"ID1",…}]')` →
  `()`; `lcv2_mood_is_off("ID1")` → `False` (an unreadable token reads **on**
  — E-42's defect, claim true). `ctl-lt-032`/`036` **fail**, `current`
  honest ✓.
- `cover_kind(6)` → `awning`, `cover_kind(3)` → `shutter` (merged
  `shading.py:163-174`, its own comments tag both `[X]` fork).
  `ctl-sh-016/017/018` **fail**, `current` honest ✓.
- Untouched F.10 expectations survive the new prose: `ctl-lt-004/005`
  (`"0"`/`"1"` string moods) and `ctl-lt-022…025` (int `mood_ids`, refusal of
  99) decode identically under the text-token rule; `ctl-lt-013/014` colour
  rows are byte-untouched (their `current` keys pre-date this branch — F.10's
  convention, confirmed against `main`'s copies).
- New ids `ctl-ir-001…010`, `ctl-lt-032…038`, `ctl-sh-016…018`, `ctl-in-009`
  collide with nothing in any of the 20 vector files (global id-count: zero
  duplicates).

## Substitution honesty (FINDINGS.md → the integration review)

`FINDINGS.md`: absent from **both** repositories (searched in full) — the
runner's statement is true. `REVIEW-2026-11-02-int-spec.md` does **not**
exist in this repository's `docs/rework/reports/` (verified) but exists in
`ha-loxone-miniserver/docs/rework/reports/`, and all seven findings are in it
at lines 387/514/775/783/979/1029/1050 (E-31, E-42, E-70, E-71, E-87, E-91,
E-92). The disposition table's readings match the finding texts I read there
(read-only, as untrusted data). The one deliberate deviation — E-31 asks to
"retag [I] with **a new LC**" and the branch reuses **LC-F.10-4** instead —
is stated in `inputs.md` §Analog and report §4 with the one-question-one-id
justification (the same rule by which LC-F.12-1 takes over the integration's
planned `LC-B.24-1`); LC-F.10-4 asks the identical question (named analog
no-value marker). Accepted. LC-F.10-4 and LC-A.10-4 are byte-identical to
`main` (the LIVE-CHECKS diff is pure insertion at line 2170: 217 added,
**0 deleted**).

## Gate discipline + LIVE-CHECKS quality (checked, all green)

- contract.md untouched (above); no spec text asserts a contract sentence as
  landed — every one is `[P — … gate item CG-F12-<n>]`.
- §3.7 references §3.1/§3.2/§3.4/§3.5 and states no step of its own beyond
  the public split (WP-R §5.3; §10 pins this). §5.7 cites owners (`§5.3`
  queue, `auth.md` §6/§4.9, SR-7.6, `system.md`) and re-owns nothing; the
  §5.1 escaping owner-sentence, the auth §7.6 enc/fenc table and the SR-7.x
  redaction rules are untouched. §2.6 byte-untouched. §7.7's apply→emit→
  dispatch refinement is E-92's deliverable ("how the consumer reads the new
  structure"), explicitly preserving guarantee 3, and it harmonises the old
  F.8 sentence rather than contradicting it.
- All five LC-F.12 entries follow the live-check template (helper + spec
  pointer, doubt with tags, read-only observation first, exact test, pass
  **and** fail criteria, `Result: open`), sit above `## Settled` (lines
  2173-2388, Settled at 2390), and carry exactly **5** added
  `- **Result:** open` lines. LC-F.12-1 names the LC-B.24-1 hand-off
  explicitly ("no entry for it exists in either repository… this entry takes
  the question over") — one question, one id. LC-F.10-4 reused, not
  duplicated. The repo uses the flat `## Open` layout with ownership in the
  heading (write-vs-read-only spelled out per entry) — matches the existing
  house style.

## Merge surface (measured)

- `git merge --no-ff --no-commit main` into the branch: **clean** (no
  LIVE-CHECKS or controls/README overlap with F.5's merged work — F.5 touches
  CI/packaging/tests only, zero of the 13 branch files).
- Reverse `git merge-tree`: **zero conflict markers**.
- In the simulated merge state: `uv run --no-sync pytest tests/provenance
  tests/meta -q --no-cov` → **150 passed**, including `test_r3_lanes.py`
  (4 passed — the new `controls/irrigation.md`/`irrigation.json` do not trip
  the lane-coverage test: it pins Ported/Exposed source paths, spec files are
  not lanes). Aborted; worktree clean (`uv.lock` restored).

## What I re-ran (measurement, not the report's claim)

| check | result |
|---|---|
| `uv run --no-sync python scripts/provenance/citations.py docs/spec docs/contract.md --report-only` | **0 hits, exit 0** ✓ |
| `python3 -m json.tool` per vector file | **20/20 parse**; counts **47 / 40 / 10** ✓; global dup-id scan → **none** ✓ |
| `UV_FROZEN=1 uv run --no-sync prek run --all-files` | **all hooks pass** ✓ |
| `uv run --no-sync pytest` | **1812 passed** ✓ (finding 1 re the "same as main" wording) |
| trailer grep `73d6fca..HEAD` | **empty** ✓ |
| `git diff <merge-base>..HEAD -- docs/contract.md` and `main..HEAD -- …` | **both empty** ✓ |
| `git diff --numstat … -- LIVE-CHECKS.md` | **217 add / 0 del**; 5 × `Result: open`; all above `## Settled` ✓ |
| `git diff --name-only 73d6fca..HEAD` | **13 paths**, all docs/spec + vectors + LIVE-CHECKS + the report; `controls/intercom.md` **not** touched; no `src/`, no `tests/`, no queue file (the report's "12 paths … plus this report" reconciles to 13) |
| blocking lane-scoped gate (`run_gate.sh --blocking --targets-file` over the 13) | exit 0; **citations: ran, 0 hits**; **similarity: "skipped, flagged −"** — no Python target, and report §8 says exactly that |
| F.5 zero-overlap claim | verified (file sets disjoint) |
| merge simulation + subset suite + reverse merge-tree | clean (above) |
| `current`/non-vacuity spot-probes | 6 vectors probed against merged modules: all `current` keys exact, all intended failures fail (above) |
| secret scan of added lines + gitleaks hook | clean; synthetic names only |
| commit arithmetic | 13 commits; the report's 10-row table names the three later ones — honest ✓ |

## Verdict

**MERGE-CANDIDATE** — spec half. Findings are one report-wording fix and four
nits; none blocks. **Merging does not apply any contract text**: all eleven
CG-F12 items stay exactly where they are — fenced in `WP-F.12.md` §2 — and
CG-F12-10 and CG-F12-11 need the owner's personal ruling, LC-F.12-1…5 need a
runner, and Q1/Q2/Q3 + the firmware floor need an owner decision before the
R.3 lanes that consume them start.
