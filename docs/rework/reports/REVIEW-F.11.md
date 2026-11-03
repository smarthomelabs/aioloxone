# REVIEW-F.11 — `LIVE-CHECKS.md` clean-room rewrite (WP-F.11)

| | |
|---|---|
| Branch reviewed | `wp/F.11-live-checks-clean-room` (7 commits, tip `1d13785`), branched off `main` `20fe4c5` (post-F.4) |
| Base used | merge-base `20fe4c5`; **`main` moved during the review** to `913d167` (WP-F.7 merged) and then `a85e084` (WP-F.2, WP-F.3 merged). Every invariant and the merge simulation were re-run against the moving `main`. |
| Worktree | `.wt/review-F.11`, branch `review/F.11-findings`. Two probe worktrees were created for merge simulation (`.wt/main-probe` at `main`; `.wt/merge-probe` was not created — the `merge-tree` result is a tree, not a commit). Leave or prune at the orchestrator's choice; nothing else was touched. |
| Verdict | **NOT MERGED** — one PROBLEM (the LC-A.4-2 F.7 collision, now live because F.7 merged mid-review), mechanical rework, everything else green. |

## What the diff is

`git diff 20fe4c5..HEAD` = `LIVE-CHECKS.md` + `docs/rework/reports/WP-F.11.md`, exactly. 41 hunks
touch the preamble, the file's own rule paragraph, 40 entries, the Settled intro, and the
LC-F.10-2 Helper bullet. No `src/`, no `docs/spec/`, no queue files, no `.py` — verified.

## Findings (ranked)

1. **[PROBLEM] `LIVE-CHECKS.md:231,233–234,237–238,249–256` (LC-A.4-2) — after merging F.11 into
   current `main` the entry contradicts its own Test/Pass and the merged `auth.md`.**
   WP-F.7 (merged mid-review as `49ba471`) rewrote the entry's *Test*/*Pass*: expected order is now
   `keyexchange, getkey, authwithtoken`, *`checktoken` is not on this path*, and `docs/spec/auth.md`
   §4.4 (merged) renames the helper "the token-auth branch" and states "checktoken is **not** part of
   the startup path". F.11 rewrote *Helper*/*doubt*/*Fail* against base main, keeping the old premise:
   - the **title** still reads "`checktoken` then `authwithtoken`" (:231);
   - the **Helper** names "the `TOKEN_CHECK` step of the startup pass" (:233–234) — merged §4.4 says
     TOKEN_CHECK is not a startup step;
   - the **doubt** premise still says the client "reuses the persisted token via `checktoken` +
     `authwithtoken`" (:237–238) — the merged Test says checktoken is never sent pre-auth (it answers
     `400` there);
   - the **Fail** bullet hunts "`checktoken` is answered unexpectedly (codes other than 401/477)"
     (:249) — unreachable under the merged Test, and under §4.7 an unexpected code on a token command
     keeps the token (fail retryable), not "drop it".
   The report's consistency argument ("That text is correct under either ruling",
   `docs/rework/reports/WP-F.11.md:129–140`) does not survive F.7's merge: the Helper and doubt are
   *not* sequence-agnostic, they encode the pre-F.7 sequence. This is exactly the defect class the
   package exists to remove (a stale expectation steering the hardware operator), and the file is the
   R.3 gate.
   **Concrete fix (one follow-up commit on `wp/F.11`, after merging `main` into it):**
   - Title → `### LC-A.4-2. First connect after an HA restart: token reuse without the password — owned by A.4` (id untouched).
   - Helper → "the token-auth branch of the auth state machine — the startup pass over a stored token
     (`docs/spec/auth.md` §1 sequence, §4.4 re-use, §4.7 invalid-token policy, §4.10 state list)" —
     matching merged §4.4's own "helper: the token-auth branch" wording.
   - Doubt premise → "…reuses the persisted token through the stored-token command (`authwithtoken`)
     instead of logging in with the password again." Keep the rest of the bullet verbatim (it is
     already sequence-agnostic) and keep `**Result:** open`.
   - Fail first clause → "`authwithtoken` is answered unexpectedly (error codes other than 401/477, or
     a hang) → …" and keep the §4.7 sentence; this realigns the Fail bullet with the criterion F.7's
     merged *Pass* already moved onto `authwithtoken` — flag the amended bullet for auth-lane
     ack in the merge note. Keep the second clause (plain-`authwithtoken` form flag, §1.1/§7.2) as is.
   *Non-vacuity of the finding*: `git merge-tree --write-tree main HEAD` (tree `e3fb351`) yields the
   merged entry quoted above — title/Helper/doubt from F.11, Test/Pass from F.7, contradiction visible.

2. **[PROBLEM][PRE-EXISTING, from the F.7 merge on `main`, not this diff] merged `LIVE-CHECKS.md`
   ~:1440–1442 (LC-R.2a-2 Helper) points at a dead builder and a deleted vector.** The Helper still
   says "`refreshtoken_legacy` … named in `docs/spec/auth.md` §4.9; the vector is pinned in
   `docs/spec/vectors/auth-commands.json`". Merged `auth.md` §4.9 records the 10.2 floor and dropped
   the builder; `auth-commands.json` on main has no `refreshtoken` entry (verified in the merge-preview
   tree). F.7's Withdrawn note mostly rescues the reader, but the Helper bullet is a dangling pointer.
   Fix in the same follow-up commit: Helper → "the pre-JWT refresh builder, removed with the 10.2
   firmware floor (`docs/spec/auth.md` §4.9; see the Withdrawn note below)". Not F.11's mandate to fix
   alone, but it lands in this file the same day — fold it in.

3. **[NIT][PRE-EXISTING, from F.7] the merged file gains three new old-workflow tracking mentions** —
   merged `LIVE-CHECKS.md:246` (`WP-F.7 S-15 and S-14`), `:1466` (`Withdrawn (2026-11-03, WP-F.7)`),
   `:1802` (`WP-F.7 S-11`), plus the Withdrawn sentence "The entry and its id stay here, **unedited
   above**", which F.11's title/doubt reword makes false. Rewrite to address the reader ("the
   firmware-floor decision removed this path"; "the entry above is not re-decided") in the follow-up.
   None trips the gate greps; none smuggles the reference project.

4. **[NIT] `LIVE-CHECKS.md:345` (F#21 doubt (1))** — "a history entry's `ts` is Unix **seconds**" is
   stated inside the [D] citation to §NFC 3855–3861. The v17 document says for `ts` only "unix
   timestamp in utc" (3902–3904); *seconds* is an inference from contrast with the explicit
   "milliseconds" of 3854/3858. Suggest "(`ts` is a plain unix timestamp — seconds by contrast, [I])".
   Not blocking: (1b) keeps the live check open and the Test still records the raw shape.

5. **[NIT] `LIVE-CHECKS.md:460` (LC-A.3-2)** — "could not be fetched during WP-A.3" names this repo's
   own work-package code; "during an earlier spec pass" says the same to the reader.

6. **[NIT] report `docs/rework/reports/WP-F.11.md:262`** says "the six flagged ones" while the
   criteria list is numbered 1–7 (`:166–199`). Counting slip only.

## The F.7 collision — exact merge-order instruction

F.7 is no longer a pending branch: it **merged into `main` during this review** (`49ba471`, reviews
`872a9ba`/`913d167`), followed by F.2 (`232781a`) and F.3 (`7200c43`). Current `main` = `a85e084`.

- **Git level:** `git merge-tree --write-tree main HEAD` → clean (exit 0, no conflict). F.11 does not
  touch the `## Open` tail, so the tail-append conflict my earlier simulation showed (base `20fe4c5`
  vs `wp/F.7`, which predated F.6–F.10) does not occur against today's `main`. **F.11 can be merged
  into `main` without rebase — but do not merge it as-is (finding 1).** The safe order is:
  merge `main` (or rebase `a85e084`) into `wp/F.11`, apply finding 1's four bullets (plus finding 2's
  Helper line, finding 3's sweep), then merge into `main`. Any auth-lane ack needed for the Fail-bullet
  realignment should ride the merge note, not a second round.
- **LC-R.2d-1:** F.11 leaves it byte-identical to base (verified entry-level); main carries F.7's
  amended block-aligned Test. Merged result = F.7's version, self-coherent; its `crypto.json` vector
  id `aes-256-cbc-unaligned-nul-same-as-stripped` exists on main. No F.11 side-effect.
- **LC-F.7-1…3:** added by F.7 only; untouched by F.11; all their pointers/vectors resolve in the
  merged tree.
- **Residual `WP-` mentions, judgement (the 5 in the branch file):** `:14` and `:1775` cite `WP-R §3`
  — that is the rule *governing the reader's own rewrite policy*, addressed to the reader, keep;
  `:902` "created by WP-B.1, fed by B.4" is a provenance pointer to the sibling repo's live-check file
  the owner maintains, keep; `:1984` "WP-F.10 restatements" is provenance for the three settled
  entries (the entry headings repeat "(restated by F.10)"), keep; `:460` "during WP-A.3" → finding 5.
  Post-merge add three more from F.7's text → finding 3.

## Invariants re-run by this review (all against `20fe4c5` unless noted)

- **Entry headings:** 71 in base and branch; id list **identical**; 9 title changes = the seven
  `(API-n)/(WP-…, PS-…)/(CORE-…)` tag drops + F#15 + the two rewordings (LC-A.11-4 "Legacy room
  controller" → "`IRoomController` (v1)", LC-R.2a-2 "legacy" → "pre-JWT"). Every cross-file reference
  in `docs/spec/` and the merged reports cites these entries **by id only** (grep over
  `docs/spec/**` + `docs/rework/reports/`); the new titles match the specs' own vocabulary
  (`climate.md` §IRoomController (v1), `auth.md` "pre-JWT refresh"). "Ids stay untouched" survives.
- **`**Result:**` blocks:** machine-diffed block-by-block (block = Result line + its bullet block):
  70 extracted units base/branch (69 real Result bullets + the Settled intro's literal "**Result:**"
  mention), **0 differ**. Result *count* reconciliation: 71 entries − F#15 (pointer, by design) −
  LC-A.9-7 (finding below) = 69, matching the report.
- **Dates/outcomes:** all `#### ` outcome headings identical; dates live only inside Result blocks
  (identical) and the two verified rewrites (LC-A.11-6's "CONFIRMED NEGATIVE 2026-09-13", F#21's
  Confirmed-half) keep every date.
- **Settled section:** full-section diff vs base = exactly two edits — the intro's "The fork's
  2026-09-10 live run" → "The 2026-09-10 live run" (no fact moves) and the LC-F.10-2 **Helper** bullet
  (nit 5b). `git diff c0f723b..20fe4c5 -- LIVE-CHECKS.md` is empty, so main's Settled intro at review
  time was exactly F.10's merged text. The added sentence's claims verify: `ventilation.md` §Commands
  row cites **LC-F.10-2** for the −1 default (`:46`), LC-A.11-6 keeps the beyond-−1 half open
  (`:1275–1279`). Settled *outcome* blocks untouched (covered by the 0-differ Result diff). Editing a
  settled entry's Helper is the widest defensible reading of the mandate ("results are facts; the spec
  team rewrites any entry"), accepted: it adds traceability, moves no fact.
- **File end/anchor:** `grep 'None yet'` empty; merged file still ends at LC-F.10-3's anchor sentence
  ("…is-off rules ride on that anchor."); LC-F.10-1/2/3 intact.
- **Merge-preview invariants:** merged tree (main `a85e084` ⊕ F.11, identical merge-preview file to
  `913d167` ⊕ F.11) → Result blocks 73/73 **0 differ vs main** (F.11 removes no recorded fact F.7
  added); all four gate greps empty; entry-id list = main's (nothing added/removed by F.11).
- **Report per-entry table coverage:** enumerated touched entries by mapping each `+` hunk line to its
  `###` heading (40 entries + preamble + Settled intro; the apparent LC-F.10-5 "change" is the Settled
  intro trailing into the last Open entry — entry itself byte-identical). Every touched bullet maps to
  a report row; nothing listed as rewritten is untouched in the diff; the "Not rewritten" list is
  accurate (F#28, LC-F.6-1, LC-F.9-1 verified byte-identical).

## Fidelity spot-check (10 entries: F#8, F#9, F#21, LC-A.3-1, LC-A.9-2, LC-A.10-1, LC-A.11-6,
LC-A.12-9, LC-R.2c-2, LC-F.6-1/9-1)

Each: the *same* question is asked, the same evidence-tag types survive (fork-specific tags become
`[X]` earlier-client / `[O]` prior field survey / `[I]`, per the file's new rule), Pass/Fail semantics
unchanged — the owner observes the same artefacts, records the same values. Notable judgements:
LC-A.12-3 `[D vs X, I]` → `[D vs O, I]` with the honest qualifier "files observed elsewhere, never
captured here" — better than the old tag (the evidence is files, not code), accept. LC-A.9-2
"fork ported 255/255" → "the shipped fallback is 100 %" — same fact in the same units domain. LC-A.10-1
(3) `[I, fork PC-19]` → `[I, prior field note]` — bound kept. LC-A.10-3's doubt-sync to
`[D SF 6227-6240]` verified against `StructureFile-v17.txt` 6226–6240 (0/none,1,2,4,8,16 table).
LC-F.6-1/LC-F.9-1 byte-identical (report says not rewritten — true).

## F#21 correction (check #4)

`~/Library/Caches/pyloxone/StructureFile-v17.txt` lines **3853–3858** carry `historyDate` and
`codeDate` with "**unix timestamp in milliseconds**", `0` = no history — the retag `[I]` → `[D]` with
"§NFC Code Touch 3855–3861" is accurate (state list spans 3853–3861; the §-span the spec itself uses).
The split keeps the live check standing: (1b) [I] asks whether firmware writes that form, the Test is
unchanged ("record the raw value shape (epoch-ms / Unix / ISO)"), the ISO-8601 fallback is stated,
`**Result:**` byte-identical, nothing crosses into Settled. LC-A.10-4 carries the same split with the
cross-reference. Only finding 4's `ts`-seconds nuance remains.

## Spec-pointer verification (check #5)

Throwaway checker in `$TMPDIR` (not committed): every `docs/spec/…` reference resolves (file exists),
and every `§` in its context resolves to a real section/numbered item — **82 refs in the branch file,
91 in the merge-preview file, 0 dangling** (four apparent misses are the checker pairing a `§` to the
wrong file in mixed sentences; each verified by hand: `transport.md` §3.5 exists at :208,
`protocol.md` §9.4 at :535, `lighting.md` "On-state — the decision order" at :34 and "Turn-on
planning" at :176). All 18 cited vector ids (`ctl-*`, `SI-22/23`, `ll-dialects`, the two
`aes-256-*` names) exist under `docs/spec/vectors/` in the merged tree. The runner-fixed pointers
(LC-A.5-1 → testing.md §2/§3, LC-A.11-6 → ventilation.md §Commands/§The model) resolve; no `§9.5`
and no LC-A.16/LC-F.9-3 entries exist in the file (nothing invented survived). The only pointer-shaped
dangling claim post-merge is finding 2 (content-level, section itself exists).

## Criteria flagged — verification (check #6)

All seven report items verify against the tree; each is a real conflict left unfixed for its owner —
correct call. Specifically:
- **LC-A.11-1** vs merged `climate.md`: the spec says "An older 'at or above 112' split **contradicted
  rule 1**" (`0x10` flag decode, `ctl-cl-008/029…031`) while the entry's Pass still asks for
  "≥ 112" (`LIVE-CHECKS.md:1096 region`). The rewritten Fail already speaks the flag reading, so the
  entry is pass/fail-internal-tense — report item 1 is right that only the climate lane may re-word
  the Pass criterion.
- **LC-A.5-1**: merged tree really disagrees with itself — `auth.md` §1.2 ":76 default 5 s" vs
  `testing.md` §3 table "`auth_deadline` | 10 s". Real spec pair + the live check settles the number.
- **LC-A.5-2**: `testing.md` §3 now defaults `initial_tables` to value, text, daytimer, weather; the
  entry's Pass predates it. Confirmed.
- **F#20**: `grep -rli 'discovery|LoxLIVE' docs/spec/` is empty in the merged tree — genuine spec gap,
  honestly stated in the entry.
- **LC-A.9-7**: no `**Result:**` line in base **and** branch (pre-existing defect, confirmed against
  `20fe4c5`); the file nowhere claims it settled — the doubt's "field-confirmed once" is an [O/I] tag,
  not a settled claim. Reporting rather than silently adding `**Result:** open` is correct: adding a
  Result line is a content change, out of this package's mandate. Owner action item.

## Commands re-run by this reviewer

| Command | Result |
|---|---|
| `uv run prek run --all-files` (branch tip) | every hook Passed |
| `uv run pytest` (branch tip) | **1806 passed**, coverage gate held — exactly the orchestrator's arithmetic (1804 at F.4 + F.4's two meta tests) |
| `uv run pytest` (`.wt/main-probe` @ `main` `a85e084`) | **1810 passed** — the count delta to expect at merge (F.2/F.3 add 4 tests; F.11 adds none; no test parses `LIVE-CHECKS.md`) |
| `uv run python scripts/provenance/citations.py LIVE-CHECKS.md` | "citations: 0 hit(s) … no citations found" |
| `awk '/^### /{h=$0} /legacy\/\|_api\/\|[Ff]ork/{print h}' \| sort -u` | empty (base: 39 lines, matches report) |
| `git grep -nE '\.py:[0-9]+\|legacy/\|_api/\|[Ff]ork' -- LIVE-CHECKS.md` | empty |
| RUN-R.2a gate grep (`pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b`) | empty |
| dropped-identifier sweep (`API-n/PS-n/PC-n/CORE-n/WP-n.n/#nnn/the old project-client-library/vendored`) | empty |
| `grep WP-` on branch / merged file | 5 / 8 — judged above (finding 3, 5) |
| heading-id list vs base; Result-block machine diff (base and vs merged main) | identical / 0 differ |
| spec-pointer + vector-id checkers on branch and merge-preview trees | 0 dangling (post-merge finding 2 is content-level) |
| `git log 20fe4c5..HEAD --format=%B \| grep -icE 'co-authored-by\|assisted-by\|signed-off-by'` | 0 |
| `git merge-base main HEAD` | `20fe4c5` — post-F.4 base, no tracked `.pyc` (`git ls-files \| grep pyc` empty; the report's churn note holds) |
| `git diff --name-only 20fe4c5..HEAD` | `LIVE-CHECKS.md`, `docs/rework/reports/WP-F.11.md` only |
| `git worktree add` probe of merged tree; provenance tests on real `main` | 3 preview failures were a `.git`-less-archive artifact; `tests/provenance` 126 passed on the real main worktree |
| Secrets scan | no password/token/hash/serial/IP/name introduced; F#21/LC-A.9-7/LC-F.9-1 redaction language intact |

## Overall assessment

**request changes** — one mechanical follow-up commit (finding 1's four LC-A.4-2 bullets; fold in
findings 2 and 3) turns this into a clean merge: the rewrite itself is faithful, the invariants hold
byte-exactly, every pointer and gate resolves, and the flagged-criteria discipline was right.
Do not merge as-is; merge `main` into `wp/F.11`, apply the LC-A.4-2 fix, merge into `main`.

NOT MERGED
---

# Second pass — delta review (`8d6916c..HEAD`), round 1 fixes

| | |
|---|---|
| Delta reviewed | `8d6916c..HEAD` on `wp/F.11-live-checks-clean-room`: merge `main` `a85e084` (`8d6916c`), `a0be0a8` (LC-A.4-2 realign), `e971a27` (report round-1 section), `aa7717f` (line-wrap fix), `1b55182` (report commit-shaping). Two files: `LIVE-CHECKS.md`, `docs/rework/reports/WP-F.11.md` |
| Base used | merge-base `a85e084` (= `main` tip, verified `git rev-parse main`) |
| Worktree | `.wt/review-F.11b`, branch `review/F.11-findings-b`. First pass above untouched, restored verbatim from `95469c8` |
| Verdict | **MERGE-CANDIDATE** — findings 1–6 all closed; residuals accepted with named owners; both merge orders against `wp/F.8` verified clean |

## Verdicts on the six findings

**1. [PROBLEM] LC-A.4-2 / F.7 collision — CLOSED.** The merged entry was read end to
end and byte-diffed against `a85e084:LIVE-CHECKS.md`:

- Title → "First connect after an HA restart: token reuse without the password —
  owned by A.4", exactly the instructed string; id untouched.
- Helper → "the token-auth branch of the auth state machine — the startup pass over
  a stored token" with all four pointers `auth.md` §1/§4.4/§4.7/§4.10; wording
  matches merged §4.4's own "helper: the token-auth branch".
- Doubt premise → authwithtoken-only ("reuses the persisted token through the
  stored-token command (`authwithtoken`)"); the fork sentence is gone and the rest
  of the bullet is sequence-agnostic.
- **Pass bullet: byte-identical to `a85e084`'s** (absent from the entry diff —
  verified with a per-bullet diff, not eyeballed).
- Test: the only change inside the bullet is the reviewer-approved code→spec swap in
  the parenthetical (`WP-F.7 S-15 and S-14` → `docs/spec/auth.md §4.4 and §4.4a`);
  the rest is byte-identical to main's F.7 text.
- Fail: authwithtoken-first clause as instructed, §4.7 sentence added, plain-form
  second clause kept with its §1.1/§7.2 pointers as the first pass directed.
- `checktoken` survives in the entry exactly once — the Test bullet's correctly
  negated "`checktoken` is **not** on this path". No steering use anywhere else.
- `**Result:** open` intact.
- **Cross-read against the merged spec, not just F.7's bullets:** merged §4.4
  ("checktoken is not part of the startup path … sent before authentication it
  would answer `400`"), §4.4a (fresh key per token command), §4.7 (drop-never-kill
  on 401/477 + one password login; any other code keeps the token, pass retryable),
  §4.10 (state list incl. `TOKEN_CHECK` covering both token commands) and the §1
  diagram (`keyexchange → getkey → authwithtoken`, no `checktoken`) all back the
  entry's claims one by one. The entry agrees with the spec itself.

**2. LC-R.2a-2 Helper — CLOSED.** Helper now reads "the pre-JWT refresh builder,
removed with the 10.2 firmware floor (`docs/spec/auth.md` §4.9; see the Withdrawn
note below)". Merged §4.9 really records this: the pre-JWT `refreshtoken` command
"removed from the builders", its trailing-slash shape "[I], sourced only from an
old-client behaviour note", Loxone's own client's form "carries no trailing slash at
all [X]", and "LC-R.2a-2 is withdrawn as 'path removed' with a dated note under the
entry; its id is never reused". Dangling pointers gone: `refreshtoken_legacy` is
named nowhere in `LIVE-CHECKS.md`; `auth-commands.json` has zero `refreshtoken`
entries (the Helper no longer claims it does).

**3. F.7's merged additions (Withdrawn note + three `WP-F.7` mentions) — CLOSED.**
Withdrawn note heading "Withdrawn (2026-11-03, with the 10.2 firmware floor)" is
dated as §4.9 requires, and the falsifiable "unedited above" is replaced by "the
firmware-floor decision removed this path, it did not re-decide the entry above" —
accurate, because the branch's own edits above the note are terminology only
(legacy→pre-JWT, old-client→earlier-client) and re-decide nothing. The three
`WP-F.7` mentions on main (Test parenthetical, Withdrawn heading, LC-R.2d-1 pin):
the first now points at §4.4/§4.4a, the second is the rewritten heading (the note
body carries the §4.9 pointer), the third is dropped — and the dropped one's claim
("a plaintext and that plaintext plus one NUL encrypt to the same bytes unless the
length is a multiple of 16") is pinned by the retained vector id
`aes-256-cbc-unaligned-nul-same-as-stripped`, which exists in merged
`vectors/crypto.json`. Zero `WP-F.7` strings remain in the file.

*The three KEPT bare `S-nn` mentions* (LC-A.4-2 *Pass* "S-15 keeps the token …"
:255, LC-F.7-1 "the exact defect the review found (S-14)" :1949, LC-F.7-3 "the
failure the review recorded as S-14" :2016): judged **provenance, not steering** —
the LC-A.4-2 rule is stated inline and completely ("keeps the token on every code
except 401/477 and fails the pass as retryable") with S-15 only naming its origin,
and the two others sit in *Why it matters*, which steers no step of any test. All
three resolve in `REVIEW-2026-11-02-lib-spec.md` (S-11 :21, S-14 :24, S-15 :25).
None of the three leaves the operator unable to run the check. **Kept: correct.**
Queue nit, not for this package: the *Pass* bullet could one day cite §4.7 (the
authority) instead of S-15 — the auth lane's text, their call.

**4. F#21 doubt (1) — CLOSED.** Now "(… while a history entry's `ts` is a plain
unix timestamp — seconds by contrast, [I])": the [D] covers the millisecond
`codeDate`/`historyDate` reading; the seconds attribution is tagged [I] and marked
as by-contrast, exactly the suggested shape. (1b) untouched, Result unchanged.

**5. LC-A.3-2 — CLOSED.** "could not be fetched during an earlier spec pass"; the
403/CDN facts and the cyberattack parenthetical survive unchanged.

**6. Report six→seven — CLOSED.** "the seven flagged ones above" over a list that
numbers 1–7 (verified: the list in *Criteria flagged for their owning package* has
exactly seven items).

## The LC-A.10-4 residual — ACCEPTED, with a merge-note action

`LC-A.10-4` still states "Unix seconds (`events.ts`)" inside its
`[D SF 3855-3861, 3897-3945]` tag — the identical defect class finding 4 fixed in
F#21. Accepting the runner's refusal to touch it is **right**: F#21 was this
package's own deliverable 4, LC-A.10-4 was never flagged, and the package's own
contract ("criteria changed beyond wording are reported, not changed") plus the
scope discipline of this workflow forbid re-tagging another lane's evidence block
mid-delta — the first pass itself left findings it found in other lanes' text.
The asymmetry with the F#21 twin is mandate, not inconsistency. Two conditions:
(i) the residual is disclosed with owner and rationale (it is, in the report's
*Two residuals*); (ii) **the merge note carries an A.10/B.11 action to re-tag the
seconds half as [I]** (v17 says only "unix timestamp in utc" for `ts`) the same way
it carries the auth-lane ack. Non-blocking.

## Nothing else moved

`git diff 8d6916c..HEAD` read in full: every hunk maps to findings 1–6. The
`aa7717f` wrap fix is a pure line-break move — with **all whitespace stripped the
two file versions are byte-identical** (`cmp` clean). Its rendered effect is the
one disclosed improvement: "firmware- floor" (soft wrap after the hyphen) renders
"firmware-floor"; that single hyphen join is the fix's whole point, so the
rendered text is unchanged everywhere else and improved exactly where the commit
message says. Report round-1 section: six disposition rows match the live text;
auth-lane-ack note present; base `a85e084` correct; every gate number in its
verification block reproduced by me (below). One trivia: the sentence naming the
follow-up commits lists `a0be0a8`/`e971a27`/`aa7717f` but not itself (`1b55182`
edits the same sentence) — self-reference trivia, not a false claim.

**Observation, inherited, not a delta finding:** the Withdrawn note's "builder …
are gone" mirrors merged §4.9's normative "removed from the builders"; the legacy
`refreshtoken_legacy` still ships in `src/aioloxone/protocol/commands.py` until the
code lane removes the pre-rework modules (F.7 merged spec + vectors only). The
claim is the auth lane's wording verbatim; when R.4 lands it becomes true of the
code too. Nothing for F.11 here.

## Merge surface — `main` `a85e084`, and the `wp/F.8` interaction

- `git merge-base main HEAD` = `a85e084` = `main` tip: `main` is already inside the
  branch, so the merge is a clean **fast-forwardable** `--no-ff` merge;
  `git merge-tree --write-tree main HEAD` → exit 0, tree `9d6862d`, no conflicts.
- **`wp/F.8` (unmerged) is disjoint:** its `LIVE-CHECKS.md` diff vs main is a
  **single pure insertion** — one hunk `@@ -2012,6 +2012,63 @@`, zero removed lines —
  placing LC-F.8-1 between LC-F.10-5's `- **Result:** open` anchor and `## Settled`.
  It amends no entry; F.11's amendments (LC-A.4-2, LC-R.2a-2, LC-F.10-2 Helper,
  F#21, LC-A.3-2, LC-R.2d-1 pin) are nowhere in it. The closest approach is real
  but benign: F.11 rewrites the Settled intro's "The fork's 2026-09-10 live run"
  two lines below F.8's insertion point. Changed-line intervals are disjoint.
- **Shared-anchor trap (`- **Result:** open`):** checked specifically — the anchor
  line itself is unchanged by F.11 and F.8's insertion is pure addition, so no
  order can collide there. Both orders simulated to a tree: F.11→F.8 and F.8→F.11
  each `merge-tree` exit 0, no conflict lines. **Either order merges clean;
  recommended: F.11 first, then F.8** — F.11's merge note is the one that carries
  the auth-lane ack and the A.10/B.11 retag action, and landing the file-wide
  rewrite first gives F.8's entry insertion its final stable context.

## Commands re-run by the second-pass reviewer

| Command | Result |
|---|---|
| `git diff 8d6916c..HEAD` (full read) | two files, all hunks map to findings 1–6 + the disclosed wrap fix |
| LC-A.4-2 per-bullet diff vs `a85e084` | Pass byte-identical; Test differs only in the approved parenthetical; Fail per instruction |
| merged `auth.md` §1/§4.4/§4.4a/§4.7/§4.9/§4.10/§7.2 read against the entry | every claim backed; entry agrees with the spec, not only F.7's bullets |
| `refreshtoken_legacy` grep (`LIVE-CHECKS.md`, `docs/spec/`) | absent (legacy `src/` hit is pre-rework code, R-lane scope) |
| `refreshtoken` in `docs/spec/vectors/auth-commands.json` | 0 occurrences; `aes-256-cbc-unaligned-nul-same-as-stripped` in `crypto.json` | 1 (exists) |
| `grep 'WP-F.7' LIVE-CHECKS.md` | empty; bare `S-nn` only at :255/:1949/:2016 (the three kept, judged provenance) |
| `S-11`/`S-14`/`S-15` resolvable | `REVIEW-2026-11-02-lib-spec.md:21,24,25` |
| `aa7717f` all-whitespace-stripped `cmp` | identical (pure line-break move) |
| Result-block machine diff vs `a85e084` (strict, heading-scoped) | **69 / 69, 0 differ** |
| entry-id list vs `a85e084` | identical, **74** headings |
| `grep -n 'None yet' LIVE-CHECKS.md` | empty |
| file end | LC-F.10-3's anchor sentence ("…is-off rules ride on that anchor.") |
| awk legacy grep / `git grep -nE '\.py:[0-9]+\|legacy/\|_api/\|[Ff]ork'` / RUN-R.2a grep / dropped-identifier sweep | all **0 hits** |
| `uv run python scripts/provenance/citations.py LIVE-CHECKS.md` | 0 hits |
| `grep -c 'docs/spec/' LIVE-CHECKS.md` | 84 (main: 34) — matches report |
| `git merge-tree --write-tree main HEAD` | exit 0, clean, tree `9d6862d` |
| merge order simulations (both directions vs `wp/F.8`) | exit 0, no conflicts, both orders |
| `uv run pytest` (branch tip) | **1810 passed**, coverage gate held |
| `uv run prek run --all-files` | **17 hooks, every one Passed** (uv.lock rewritten by the run, restored with `git checkout --`, never staged) |
| trailer grep `20fe4c5..HEAD` (`co-authored-by\|assisted-by\|signed-off-by\|generated with\|…`) | 0 hits; 39 commits since `20fe4c5` |
| `git status --short` after restores | clean; `git diff --name-only main..HEAD` = `LIVE-CHECKS.md` + `docs/rework/reports/WP-F.11.md` |

## Verdict

**MERGE-CANDIDATE.** Findings 1–6 closed; the LC-A.10-4 residual accepted with a
merge-note action for the A.10/B.11 lane; the auth-lane ack for the Fail-bullet
realignment rides the merge note as the first pass directed. Merge `wp/F.11` into
`main` with `--no-ff`; then `wp/F.8` (either order is clean, F.11 first
recommended).

MERGE-CANDIDATE
