# REVIEW-R.2d — transport + testing-kit specs, CG-6 pass, prompt clean-up

Branch `wp/R.2d-transport-testing-spec`, base `6b72744`, tip `0891fdd`
(`1916959` specs + vectors + LIVE-CHECKS → `0891fdd` prompt clean-up +
report). Reviewed in a detached worktree at the tip; `main` (`abdced8`)
untouched; the shared checkout never switched. Decision: **NOT MERGED** —
findings 1–3 (one artifact defect in `LIVE-CHECKS.md`, two report-accuracy
defects; all fixes are text-sized). Findings branch `review/R.2d-findings`
carries this file on top of `0891fdd`.

## Findings (ranked)

1. `[PROBLEM]` `LIVE-CHECKS.md:1701` and `LIVE-CHECKS.md:1738` — neither
    new entry carries its `- **Result:** open` line. `LC-R.2d-1` ends at
    its *Why it matters* bullet ("…nothing below the auth layer explains
    why.") and `LC-R.2d-2` likewise ("…the consumer can explain."), both
    followed only by a blank line. Every one of the 59 open entries above
    them ends `- **Result:** open`; the live-check skill's entry
    convention and the R.2d run gate both require it, and the report
    (`WP-R.2d.md` §1) claims "each ending `- **Result:** open`" — false as
    committed. **Fix:** append `- **Result:** open` as the last line of
    each entry (blank line before `### LC-R.2d-2` / `## Settled`).
    Everything else about the entries passes: correct position (after
    `LC-R.2b-7`, above `## Settled`), pure addition (69 lines, no existing
    entry touched), named helpers (`encrypted_command`,
    `should_escalate_auth_failure`), read-only-first observation for
    `LC-R.2d-1` and a written-out justification why none precedes
    `LC-R.2d-2`'s test ("the test itself is the observation"; bench
    device, household-consent note), exact test, pass/fail outcomes.

2. `[PROBLEM]` `docs/rework/reports/WP-R.2d.md` §1 (lines 15–19) and §4
    (109–115) misdescribe the shipped vector file — the orchestrator-flagged
    discrepancy, resolved in favour of the artifact: the file is right,
    the report is wrong. `docs/spec/vectors/transport.json`: **63** cases
    (report: 62), keys `id` / `source` / `given` / `expect`|`error`
    (report: `id` + `group` + `note` + `in`/`expect` (+ `env`)), **no
    case carries `status`** — the report's "all `status: confirmed`" is
    false; the file's single `status` hit is the nested HTTP status
    `"status": 404` inside `remote-006`'s `given` (line 171). The file
    itself matches the R.2 convention exactly (same top-level
    `{vectors_version, layer, note, cases}` and case keys as
    `vectors/framing.json`). The §1 per-group table is wrong on 10 of 15
    groups; the committed recount is url 12, tls 5, dyndns 1, redirect 2,
    remote 6, http 6, backoff 5, jitter 2, escalate 3, close 8, code 3,
    watchdog 2, keepalive 2, verify 4, secured 2 = 63, ids unique, exactly
    one of `expect`/`error` in all 63. Not a single stale sentence — the
    primary artifact's key schema, count and status field are all
    misstated, twice — hence PROBLEM, not NIT. **Fix:** rewrite §1's third
    bullet and §4's first paragraph to the shipped shape and the recount
    above.

3. `[PROBLEM]` same report, further report-vs-artifact misses (each
    verified against the committed tree):
   - §1 (5, 11): line counts "319" / "302" vs actual `transport.md` 508 /
     `testing.md` 274.
   - §1 (14), §6 (166), §8 (196): a "fake's per-WP status table" said to
     be in `testing.md` ("Full tables in `docs/spec/testing.md` §9")
     **does not exist** — §9 is the corpus/vectors split; there is no
     per-WP status table and no gen-1-refresh / websocket-mode gap list
     anywhere in `testing.md` (grep `A.13`, `gen-1`, `gap`: zero). The
     nearest real artifacts are the §2 honours table and the §3
     deviation-knob table; the "deliberate-deviation knobs list … §5.5"
     cite is also wrong (§5.5 is `accept_token`; the knobs are §3).
     §8's "A.13 can move on this report" leans on the undelivered table.
     **Fix:** either add the promised status/gap table to `testing.md`
     §9 or restate §1/§6/§8 around the §2/§3 tables and drop the A.13
     unblock claim.
   - §1 (24–27) and §3 audio row (90): "two 'no open LC-' claims now name
     `F#10` / `F#11` inline" — `audio.md` carries no `F#10`/`F#11`
     mention before or after this branch; its two new annotations name
     **LC-A.12-4** (`audio.md:78`, `audio.md:114`). The F#10/F#11 inline
     namings sit where their own rules are (`transport.md` §2.5, §6.2,
     §10; `protocol.md:376`) — CG-6 holds, the attribution is wrong.
   - §1/§2/§4/§7 cite rule ids `T-7`, `T-8.4`, `T-9.2` that do not exist:
     the committed numbering is `transport.md` §5.6 (NUL), §7.5
     (escalation), §5–§9. §4 (137) "Watchdog … encode the T-9.2 *bounds*
     (30 s default, strict inequality)" is doubly wrong: the watchdog is
     90 s (§6.3), non-strict (vector `watchdog-002` fires at exactly
     90.0); 30 s is the secured-command bound, also non-strict.
   - §4 (131): "`/J19062:80` capture id" appears in no case of the
     committed vector file (grep zero).

4. `[SUGGESTION]` secured-queue boundary reads two ways:
    `transport.md:278` and `auth.md:318` drop an entry "**older than**"
    30 s (strict `>`), while `secured-002`
    (`vectors/transport.json:424-427`) pins a drop at exactly age 30.0
    (`≥`), the vector note's "at the bound" wording agreeing with the
    case. An implementation that follows the prose passes prose and fails
    the vector. **Fix:** make the prose normative for the vector —
    "reached or exceeded `SECURED_COMMAND_TIMEOUT`" (the safe direction:
    never late-execute). The watchdog (`watchdog-*`) and keepalive
    (`keepalive-*`) boundary cases agree with their spec text as written.

5. `[NIT]` report §3 audio row counts `audio.md` at 4 `[I]` markers; the
    file carries 6 bracket instances. The report declares its counting
    method approximate (both new specs' `[I]` counts match exactly: 3 and
    8), so this rides on finding 3's fix rather than standing alone.

6. `[NIT]` `WP-A.7-supervisor-and-close-codes.md:154` cites external
    tracker reports "#475/#486/#491"; `transport.md` §6.2 cites
    "#457/#486/#514" for the same history. Neither is load-bearing;
    align or drop one set when the prompt is next touched.

## Checks — all pass unless a finding says otherwise

1. **No code, no old-project identifiers.** Diff touches exactly the 19
   permitted paths (two specs, one vector file, `protocol.md`,
   `audio.md`, `LIVE-CHECKS.md`, the twelve prompt/queue files, the
   report); zero `.py`/`.sh`, nothing under `src/` or `tests/`.
   `citations.py docs/spec` prints nothing and is non-vacuous (planted
   `helpers.py:392 of pyloxone_api` line → 2 hits, exit 1; restored,
   clean). Forbidden-word grep over `docs/spec` empty (exit 1). Commit
   trailers: none (no `Co-authored`/`Assisted`/`Signed-off`).

2. **Vector file quality (finding 2 is only about the report *text*):**
   63 cases, unique ids, exactly one of `expect`/`error` in each.
   Re-derived independently: back-off
   `min(300, 1·2ⁿ)` n=0..11 = `[1,2,4,8,16,32,64,128,256,300,300,300]`
   (awk and python agree; cases `backoff-001/002/003/004/005` all
   consistent); jitter bounds `[0.5d, 1.0d]` (8→[4,8], 300→[150,300]);
   escalate conjunction (4,900)→false, (9,299.999)→false, (5,300)→true —
   count-only and elapsed-only both keep retrying, matching §7.5's "at
   least 5 … at least 300 s"; close rows 4003/4006 fatal-never-retried
   and 4004/4005/4007/4008 match `transport.md` §7.4 rows; watchdog
   boundary 89.999→false / 90.0→true matches §6.3; `verify-001..004`
   match §5.2 (Code 200 + `"0"` + no update → False; match → True;
   mismatch → False; no verify → None). All hosts RFC 5737
   (`192.0.2.x`, `198.51.100.x`) or Loxone's own service domains; serial
   `001122334455` synthetic. Capture cross-check: `001122334455`,
   `192.0.2.55`, `198.51.100.7`, `192-0-2-10` → 0 hits across all three
   2026-10-18 capture trees; non-vacuity proven — the known captured
   device port (1900) hits `20261018-transport-auth/port-probe.json`
   (a port number, not a rule-2 secret).

3. **CG-6 integrity.** `protocol.md`/`audio.md` diffs are annotation-only.
   (a) §9's 2009-local row now delegates to `structure.md` SR-2.5, which
   carries the rule with `[D v17 p. 19, BinaryFormat]`
   (`structure.md:181-184`, restated in §5's time-base list); the dropped
   AlarmClock `nextEntryTime` claim was unsupported — the token appears
   nowhere in `docs/spec/` (grep exit 1), consistent with REVIEW-R.2c
   second-pass item 7. (b) `audio.md`'s corrected claim is true: no
   `F#5`/`F#6`/`F#7`/`F#14` entries exist in this repo's `LIVE-CHECKS.md`
   (word-boundary grep; the naive grep hit is the substring of `F#501`).
   The rules that really rest on F#10/F#11 name them inline where they
   live (`transport.md` §2.5/§6.2/§10) — finding 3 covers the misattribution.
   (c) CG-6 table spot-verified on `energy.md` (all 3 `[I]` name
   LC-A.12-1/LC-A.12-2 inline), `ventilation.md` (single `[D + I]` rule
   names LC-A.11-6), `auth.md` (every `[I]` names a helper —
   `command_word_of_control` — or an id: F#8, LC-A.4-2, LC-A.5-1,
   LC-R.2a-1/-2).

4. **Source discipline.** Every sampled rule tags a non-code source.
   `[D R4 §2.3]` is the repo's own research report
   `docs/rework/research/04-loxone-protocol-and-features.md` §2.3 — whose
   legend sources its D tags to *Communicating with the Miniserver*
   v17/v16 and which carries the Remote Connect ≥17 307/getip-JSON rows,
   the CloudDNS field/code list and "websocket does not follow redirects"
   tagged D there; `transport.md` states the legend-projection rule
   ("carries the tag it prints there"). Port-443-may-be-plain cites
   `[O R4 §2.1]`, which prints O with the `WRONG_VERSION_NUMBER`
   observation. Keepalive §6.1–6.2 `[D v16 p. 32, p. 20]` + F#10 for the
   no-library-ping policy; watchdog §6.3 `[P]` tuning over the `[D]`
   5-minute server rule. Close-code table: 4003/4006 "fatal — never
   retried", matching AGENTS hard rule; meanings cited to auth §8.1, not
   re-derived. CG-1 §4.4 matches the owner ruling verbatim (awaitable
   awaited; raising callback logged once, session survives, other
   subscribers unaffected). CG-4 stated as a corpus-author rule
   (`testing.md` §6.2, schema stays authority). N1 as-is (§7.2 pairing +
   meta-test); N2 import-never-copy (§8.1, quote included). Both
   old-code-only rules are `[I]` behind their named helper with their LC
   entry (finding 1 is the Result line only). `[P]` rules are client
   decisions throughout; hardware facts never carry `[P]` (spot-checked
   §2.3, §6.1, §6.5, §7.4). Legends present in both new files; `[P]`
   consistent with protocol/auth; the `[P]/[policy]/[S]` fold stays R.6.

5. **Prompt clean-up.** The run-file grep over exactly the twelve files
   prints **zero** lines (residual list: empty). Broader sweep
   (`pyloxone|jodehli|reference map|port from|.py:<n>` …) leaves only
   permitted forms: the `~/Library/Caches/pyloxone/` PDF-cache source
   path, the clean-room prohibition sentences, "no reference map"
   statements, and `legacy/` as this repo's own deletion target in
   A.16's mandate. Replacement pointers verified open: WP-A.6 →
   `transport.md` §3.1–3.3, §6.2–6.3, §2.5 (all exist and say what is
   claimed); WP-A.7 → §6–§8 + auth §8.1; WP-A.15 semantics table →
   transport §7.4/§7.5/§8. CG-3 in WP-A.15 (Rules item 5 "no unredacted
   mode" + mandatory byte-for-byte leak test named) and RUN-A.15
   (binding line + "bypassing the hook must fail that test"). The
   reverted out-of-scope batch is genuinely absent: the diff touches no
   `WP-A.4/5/8/9/10/11/12` prompt and no matching RUN file. A.16 commit
   sample: `1409f37` and `25167ec` absent from `git log --all` as
   claimed (all five absent).

6. **Battery** (this review worktree at `0891fdd`,
   `PYTHONDONTWRITEBYTECODE=1`, tree clean after): `ruff check` pass;
   `ruff format --check` 113 files formatted; `mypy` strict clean (112
   files); `pytest -q` **1774 passed**; `check_coverage.py` OK, 43
   modules > 95 %; `prek run --all-files` every hook Passed;
   `citations.py docs/spec` clean; all `docs/spec/vectors/*.json` parse;
   `scripts/provenance/run_gate.sh` exit 0 (report-only, as designed).

## Merge

Not attempted — findings 1–3 are open. Suggested sequence: fix 1 in
`LIVE-CHECKS.md` (mechanical), rewrite the report passages in 2–3 (the
shipped data needs no change, and the A.13 question in finding 3 needs
an owner-or-runner call: add the table or withdraw the claim), then
merge. The anchor-merge trap still applies (REVIEW-R.2c §Second pass
item 7): main carries `LC-R.2a/b/c` entries ending `- **Result:** open`
+ blank + `## Settled`; after fix 1 the branch's entries will too, so
verify byte-exactly that every entry header **and** every `- **Result:**
open` survives — and precisely because of finding 1, the branch side
currently has two entries *without* that line; do not let a fold
"restore" what was never there or "lose" what was never there.

NOT MERGED

## Second pass — re-review of the fixes (`009edc7` + `1393ac3`), decision: **MERGED**

Delta-reviewed `51fcbc8..1393ac3` in a detached worktree at the tip
(exactly six files changed: `LIVE-CHECKS.md`, `docs/spec/transport.md`,
`docs/spec/auth.md`, `docs/spec/testing.md`, `WP-A.7-supervisor-and-close-codes.md`,
`docs/rework/reports/WP-R.2d.md`; zero code). Fix commits taken as-is;
history not rewritten.

1. **Finding 1 — fixed.** `LC-R.2d-1` and `LC-R.2d-2` each end
   `- **Result:** open`, byte-conformant with the entry convention
   (`LC-R.2b-7` checked); the `51fcbc8..1393ac3` diff of `LIVE-CHECKS.md`
   is pure addition (two `+` lines, nothing else). Count on the branch:
   **61** `Result:** open` lines (59 base + our two).
2. **Findings 2–3 — fixed, report now matches artifacts.** Mechanical
   re-derivation: `vectors/transport.json` **63** cases, case keys exactly
   `id/source/given/expect|error` (58 `expect` / 5 `error`), unique ids,
   no case-level `status`; per-group counts url 12, tls 5, dyndns 1,
   redirect 2, remote 6, http 6, backoff 5, jitter 2, escalate 3, close 8,
   code 3, watchdog 2, keepalive 2, verify 4, secured 2 = 63 — exactly as
   §1/§4 now state. `wc -l`: transport 508, testing 311 (report states
   508/311). No `T-` rule id left in the report (grep exit 1); `/J19062:80`
   survives only in the fix note saying it was deleted; `audio.md` names
   LC-A.12-4 inline and carries no `F#10`/`F#11` (they sit in
   `transport.md` §2.5/§6.2/§10, as §1/§7 now say). Route (a) delivered:
   `testing.md` §11 exists with a twelve-row kit table naming real
   `tests/testing/` files (spot-checked `test_auth_flow.py`,
   `test_faults.py`, `test_corpus_replay.py`, `test_secrets.py` — all
   exist) and the two gaps are true: `gettoken` appears nowhere in
   `src/aioloxone/testing/` or `tests/testing/` (auth §4.9 exists), and
   `src/aioloxone/transport/` is a placeholder package (only
   `__pycache__` sibling of `__init__.py`).
3. **Finding 4 — fixed.** `transport.md` §5.3 and `auth.md` §6.4 both
   read "reached or exceeded `SECURED_COMMAND_TIMEOUT`"; `secured-002`
   unchanged (drop at exactly 30.0), `secured-001` releases at 29.9. The
   auth.md delta is that one clause only (plus its re-wrap).
4. **NITs 5–6 — fixed.** Report §3 audio `[I]` row now 6; `WP-A.7`
   backoff row cites `#457/#486/#514`, matching `transport.md` §6.2; the
   mandated twelve-file grep prints **zero** lines (exit 1).
5. **Delta surface + hygiene — pass.** Exactly the six files; zero
   `.py`/`.sh`, nothing under `src/` or `tests/`; `citations.py docs/spec`
   clean and non-vacuous (planted `helpers.py:392 of pyloxone_api` →
   2 hits exit 1, restored clean); forbidden-word grep over `docs/spec`
   empty; no attribution/DCO trailers in `main..HEAD`.
6. **Battery — green** (tip tree, `PYTHONDONTWRITEBYTECODE=1`): ruff
   check pass; format 113 files already formatted; mypy clean (112
   files); `pytest -q` **1774 passed**; `check_coverage.py` OK (43
   modules > 95 %); `prek run --all-files` all 16 hooks Passed (first run
   flagged only the tracked `scripts/__pycache__` .pyc artifact —
   restored, not counted, not committed); `run_gate.sh` exit 0.

New observations from the fix commits (non-blocking):

- 7. `[SUGGESTION]` `WP-A.7-supervisor-and-close-codes.md:154-155` — the
  tracker-id alignment wrapped the backoff row across two physical lines;
  a GFM table row must stay on one line, so as committed the rendered
  table splits that row (cells land in a stray continuation row). Content
  and greps are unaffected; join the two lines next time the file is
  touched.
- 8. `[NIT]` `testing.md` §11 and report §6 say "172 kit tests at writing
  time"; `pytest tests/testing --collect-only` collects **185** at this
  tree. Snapshot number off by 13 — refresh or drop it next touch.

**Merge.** `main` had moved only `NIGHT-aioloxone-2026-11-02.md` since the
branch base (`6b72744`), so `LIVE-CHECKS.md` — untouched on main since
base — merged with **no conflict** (the predicted same-anchor clash did
not materialise; both R.2a/R.2b/R.2c entries predate the branch base).
Merged `wp/R.2d-transport-testing-spec` (`1393ac3`) into `main` with
`git merge --no-ff` as `41528d3` (`.wt/main` working tree was clean;
verified clean again after). Post-merge integrity: **61** `Result:** open`
lines, **14** `### LC-R.*` headers (3+2+7+2), every one above `## Settled`
and each carrying its own Result line inside its entry (two carry
pre-existing main-side parentheticals, e.g. `open (volunteer wanted)`,
counted in the 61), one blank line after the `## Settled` heading, and
**zero** deleted main-side lines in `bc923b7..41528d3 -- LIVE-CHECKS.md`.
Post-merge on main: `pytest -q` **1774 passed**, `check_coverage.py` OK,
`citations.py docs/spec` clean, forbidden-word grep over `docs/spec`
empty. This report rides on top as its own commit.

**MERGED** — branch tip `1393ac3`, merge commit `41528d3`.
