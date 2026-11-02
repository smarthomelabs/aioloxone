# Night log: aioloxone — 2026-11-02 (WP-R clean-room)

Orchestrator: third night. Plan changed: **no further A-package runs** until the
clean-room rewrite (WP-R) is through R.2. Previous log:
`NIGHT-aioloxone-2026-11-01.md`.

## State at start

- `main` = `6e41f54` (also on `origin`; the owner pushes).
- Merged: A.1–A.5, A.8–A.12 — all fork-ported, rebuilt in R.3; untouched tonight.
- The A.5 owner gate stays CLOSED: no A.6, A.7, A.13–A.16 runs tonight.
- Night's plan: R.1 (run + review + merge) → write `queue/RUN-R.2a/b/c.md` →
  R.2a first, R.2b/R.2c in parallel (spec team, file-disjoint) → review + merge
  each → **stop at the owner gate "R.1 owner patches applied + contract-gate
  list decided"**. No R.3, no implementation runs: they need the clean-room
  deny profile only the owner can install.

## Environment notes (verified 2026-11-02)

- `opencode.json` still sets `external_directory: deny`: a write under
  `~/github/wt/` is refused by the file tools (probe rejected; `~/github/wt/aioloxone`
  is a symlink to the checkout). Worktrees therefore live at `.wt/<WP>` inside
  the checkout (git-excluded) on the mandated branches `wp/<WP>-<slug>` —
  same isolation, never the shared checkout (which stays parked on
  `wp/A.2-day-wip`). `main` is checked out in `.wt/main` (the orchestrator's
  merge/log worktree). Re-adding `external_directory` read access is the
  owner's config, not ours to change.
- `scripts/guard/guard_paths.sh` denies agent edits to `.pre-commit-config.yaml`,
  `.github/workflows/`, `scripts/guard/`, `.claude/settings.json`,
  `opencode.json`: R.1's prek/CI wiring is therefore delivered as additional
  owner patches under `docs/provenance/owner-patches/`, with a real
  report-only wrapper under `scripts/provenance/` that always exits 0.
- `guard_bash.sh` still matches only bare `git push` (WP-R §7.2 gap): every
  prompt states that pushing via any path or form is forbidden; the owner
  pushes.
- Reference corpus reads (fork `d266d8e`, `legacy/`, Loxone PDFs in
  `~/Library/Caches/pyloxone/`) go through bash — the file tools refuse
  external paths.

## Log

| Time | Pkg | Action | Result |
|---|---|---|---|
| 21:30 | R.1 | RUN-R.1 dispatched (fixer agent, `.wt/R.1`, branch `wp/R.1-provenance-gate` off `6e41f54`): similarity + citation scripts with §2.1 calibration, AUDIT.md, prompt amendments for A.6/A.7/A.13–A.16, contract-gate list, owner patches (guards incl. §7.2 push fix, deny profile, AGENTS.md rule-4/N5 wording), report-only wrapper | running |
| ~23:30 | R.1 | RUN-R.1 reported: 12 commits `a516dd2..bf1b6ad` off `2f337b5`; calibration within ~1 pt on every §2.1 row; AUDIT 44 Ported / 39 Exposed / 39 Clean / 11 Gate; 92 gate tests, 9 mutation proofs; 5 owner patches (`git apply --check` clean) incl. §7.2 push fix; contract gate CG-1…CG-6 (CG-5 = sentence-level restatements in merged A.2 files — new owner question); 1774 tests green. Runner disclosed a `git stash`/stray commit in the shared checkout — verified fully undone (`b3796a2`, clean). Orchestrator spot-check: no `src/`, guard, settings or protected-file diff; trailer grep empty | ready for review |
| ~23:35 | R.1 | REVIEW-R.1 dispatched (`.wt/review-R.1`; merge via `.wt/main`): template + extra checks — zero diff under `src/aioloxone/`, protected files untouched (patches are the only carrier), calibration reproduced independently on ≥2 rows, golden-pair mutation re-run, patches `git apply --check` clean but NOT applied, amended prompts free of fork paths | running |
| ~00:40 | R.1 | REVIEW-R.1: **NOT MERGED** — calibration, golden-pair mutation, gate modes, AUDIT regeneration (byte-identical), patch apply + 18/18 clean-room cases all reproduced green; blocked only on 3 doc findings: fork paths still in `Read first` of `WP-A.7:25` (incident doc) and `WP-A.16:24` (rework proposal), and report's "41 places" claim overstated (41 of 43). Review committed `abb0df2` on `review/R.1-findings`, fast-forwarded into the branch | request changes |
| ~00:45 | R.1 | re-run #2 dispatched (same session, `.wt/R.1`, findings appended verbatim; expects delta-only fixes + full battery) | running |
| ~01:20 | R.1 | re-run reported: one docs commit `824419b` on top of 13 (delta = exactly the 4 expected docs files); A.7 incident bullet moved to the spec-team map, A.16 repointed to the in-repo proposal, report counts restated, suggestion 4 taken (grep-able sweep in prompts README); battery green (1774 tests, 16/16 hooks) | delta verified by orchestrator; re-review dispatched |
| ~01:25 | R.1 | REVIEW-R.1 second pass dispatched (`.wt/review-R.1b`, merge via `.wt/main`): delta-only per the first review's path-to-merge — verdicts on findings 1–3, the sweep grep, four-file delta, battery, merge | running |
| ~02:10 | R.1 | REVIEW-R.1 second pass: **MERGED** — `5909b56`, review appended `2bbd480`; findings 1–3 verified at current text (in-repo §3.1 content opened, counts reproduced 22/55/24, sweep grep reproduced non-vacuously); post-merge main 1774 passed, `run_gate.sh` exit 0 report-only; one non-blocking nit (report's "24" could name its scope) | merged |
| ~02:15 | R.2 | R.1 runner worktree removed; `queue/RUN-R.2a/b/c.md` written and committed (`a3fff9c`); spec team dispatched: R.2a protocol+auth (`.wt/R.2a`), R.2b structure (`.wt/R.2b`), R.2c controls (`.wt/R.2c`) — parallel, file-disjoint, each briefed on prose+JSON-only writes, no old-project identifiers (gate: `citations.py docs/spec`), non-code source per rule, vectors via openssl/hashlib only. Merge order on completion: a, b, c; LIVE-CHECKS appends scoped per lane, keep-both conflict rule | running |
| ~02:20 | R.2 | R.2a reported: `wp/R.2a-protocol-auth-spec` @ `a5b68f4` (2 commits) — protocol.md + auth.md, 6 vector files (77 cases), LC-R.2a-1..3; found a contradiction in merged `docs/protocol/auth.md` re the fixed key-exchange key. Orchestrator spot-check clean (no code files, sweep empty, no trailers). REVIEW-R.2a dispatched with the R.2 gates: PDF spot-check of ~15 rules, 3 crypto vectors re-derived via openssl, decisions on the new `[P]` tag and the `refreshtoken_legacy` identifier | running |
| ~02:40 | R.2 | R.2b reported: `wp/R.2b-structure-spec` @ `a23bde8` (1 commit) — structure.md (50 contiguous SR-rules), 7 vector files (~154 cases, cfmt values dual-derived via printf + Python), LC-R.2b-1..6; two [X] claims dropped for non-verification, the 11–15→8.x.y claim parked as an explicit non-rule. Spot-check clean (in-scope files only, no code, sweep empty, no trailers). REVIEW-R.2b dispatched: SR-citation checks vs Structure File v17, vector re-derivation, capture-shape hygiene, verdict on its `[policy]`/`[contract]` tags (cross-lane tag inconsistency noted for reconciliation) | running |
| ~03:20 | R.2a | REVIEW-R.2a: **NOT MERGED** — everything reproduced green (24 [D] rules re-verified against the v16 PDF, all 77 vectors re-derived independently, keyexchange drop confirmed correct); blocked on 2 attribution findings: §6.8 "replies echo `dev/…`" tagged [O] but the cited `ll-dialects` corpus pin shows `jdev/` (truth is [X] via WebSocket.js; rule to be stated prefix-agnostically) + the same claim repeated as fact in `auth-commands.json`'s note. Decisions recorded: `refreshtoken_legacy` ACCEPTED as NIT; **`[P]` tag ACCEPTED** (fold into documented vocabulary at R.6). Review `1859d6b` fast-forwarded into the branch | request changes |
| ~03:25 | R.2a | re-run dispatched (same session, findings 1–2 verbatim + suggested 3–4, battery + greps to be re-run) | running |
| ~03:45 | R.2c | R.2c reported: `wp/R.2c-controls-spec` @ `c9a5755` (1 commit, 19 files +3500) — 13 family specs + shared README conventions, 4 vector files (124 cases), LC-R.2c-1/2; surfaces a real N7 defect pin (`plan_turn_on` or-chain sends explicit 0 % as 100 %, vector `ctl-lt-014`), an Alarm `dismv` polarity contradiction (LC-R.2c-1), a Meter type-word gate conflict and a merged-docs drift list for the owner gate; new `[S]` tag (third spelling of the policy concept — reconcile after merges). Spot-check clean (in-scope files only, no code, sweep empty, no trailers) | REVIEW-R.2c dispatched (verify both contradiction pins against v17 + merged code, vector re-derivations, `current`-field convention, `[S]` verdict, reproduce the word-gate conflict without weakening the lint) | running |
| ~04:10 | R.2a | re-run reported: one fix commit `0df266e` (delta = exactly the 5 expected docs/vector files); §6.8 now prefix-agnostic with the ll-dialects contradiction recorded explicitly + [X] WebSocket.js citation; auth-commands note fixed and both echo spellings now routing cases (19 cases); suggestions 3–4 and NITs 5/7/8 taken, NIT 6 skipped as reviewer accepted; battery green. Orchestrator spot-check: delta files, §6.8 text, routing cases all as claimed | REVIEW-R.2a second pass dispatched (delta-only: corpus-echo contradiction re-checked, new vector re-derived, gates + battery, merge via `.wt/main` with LIVE-CHECKS keep-all-sides) | running |
| ~04:40 | R.2a | REVIEW-R.2a second pass: **MERGED** — `6678ba6`, report appended `de63613`; contradiction re-verified from raw corpus frames (both carry `jdev/`), new framing vector re-derived fresh (24-byte tail = UUID + 1.5), all 12 tally cells reproduce under the stated grep, battery + citations lint green; no LIVE-CHECKS conflict (b/c had not landed yet) | merged |
| ~05:05 | R.2c | REVIEW-R.2c: **NOT MERGED** — all gates reproduced green (both contradiction pins confirmed first-hand: v17 1124-1128 vs `security.py` inverse; N7 defect at `lighting.py:518,521`; 14 v17 citation spot-checks; all vectors re-derived; `[S]` verdict sound), blocked on 2 findings: `current` vector-field under-documented in the shared README (Go-client contract) and a private-range IP `10.0.0.2` in a `parse_sys_info` fixture (rule 2). 3 NITs + 2 INFO items (dangling protocol.md:391 delegation → reconciler; Meter word-gate conflict clarified: it is the RUN-file word list, not the R.1 lint, that needs the owner exemption). Review `8264723` fast-forwarded into the branch | request changes |
| ~05:10 | R.2c | re-run dispatched (findings 1–2 + NITs 3–5 verbatim, IP sweep, battery; note: sent to the session that authored the findings — same warm context, fix is text-only; delta review will be a fresh session). `.wt/R.2a` removed (lane closed at `6678ba6`) | running |
| ~05:45 | R.2c | re-run reported: one fix commit `d4a78f2` (delta = exactly the 5 expected files); `current` key defined in README §Vectors + mirrored in notes, `given.current` renamed `given.last_color` in three lighting cases, IP → TEST-NET-1 `192.0.2.1`, presence-mask and Improvements-pointer NITs taken; IP sweep clean; battery green. **Incident disclosed by runner: the energy vector file was found truncated to 0 bytes by an external actor between verification runs — restored from git and re-edited.** Orchestrator spot-check: committed file complete (39 cases), all fixes present. Second pass carries an explicit truncation-integrity check (diff tightness per file vs reviewed state) | REVIEW-R.2c second pass dispatched (delta-only + integrity + LIVE-CHECKS keep-all-sides merge) | running |
| ~06:20 | R.2c | REVIEW-R.2c second pass: **MERGED** — `04d4984`, report appended `dcd8912`; truncation restore proven faithful (energy file delta = exactly note + IP swap, 39 cases intact), rename byte-identical expects, gates non-vacuous, battery green. **Merge trap recorded:** identical `- **Result:** open` + `## Settled` suffix makes git fold LIVE-CHECKS conflicts so marker-stripping silently drops an entry line — caught by byte-exact reconstruction; warning sent mid-flight to the still-running R.2b reviewer | merged |
| ~06:40 | R.2b | REVIEW-R.2b first pass died on provider HTTP 502; resumed same session with the anchor-trap warning restated. Verdict: **NOT MERGED** — 6 PROBLEM findings in-lane: captured real reading `6792.272` committed in a cfmt fixture + report transcripts (value-hygiene miss, same class as R.2c's IP); 4 credential-index cases feed the state shape SR-1.2 says is never a binding (spec-faithful R.3 cannot pass them); `SI-11` expects prose + key-order-dependent tie-break (Go-randomises violation); SR-4.3 id-shape rules unsatisfiable as written and would truncate the 42-char fixture-kit ids (drift rule); `userRights` bitmap-vs-list doc/device conflict unrecorded; 3 `[I]` headers without anchors. 147/154 vectors, 18 citation spot-checks, capture-shape claims, battery all reproduced green. Review `d97a46a` fast-forwarded into the branch | request changes |
| ~06:55 | R.2b | re-run dispatched (same runner session, findings 1–6 verbatim + suggestions 7–10, capture-value sweep + [I]-anchor grep demanded; new LC entries to continue `LC-R.2b-7..`, anchor trap documented for merge time). Note: my pending night-log entry was lost in the reviewer's stash/restore cycle and is re-applied here — future lanes get `.wt/main` left alone entirely during reviews | running |
| ~07:40 | R.2b | re-run reported (final message lost to a session error — branch state verified directly): two commits `306e0c1` + `7f5bfd4`, clean tree. Orchestrator spot-check confirms all six fixes: captured `6792.272` gone from spec/vectors/report (survives only inside the review file itself → second-pass reviewer instructed to redact it post-merge), SI ids descriptively renamed, `SI-11` expects a concrete key with SR-4.2 lexicographic tie-break, `SI-12` feeds the name→uuid map, `SI-04`/`SI-19` consistent with the documented 42-char fixture shape, userRights conflict + `LC-R.2b-7` present, no trailers | REVIEW-R.2b second pass dispatched (delta `d97a46a..7f5bfd4` + review-file redaction + anchor-trap merge) | running |

| ~07:40 | R.2b | re-run reported (final message lost to a session error — branch state verified directly): two commits `306e0c1` + `7f5bfd4`, clean tree. Orchestrator spot-check confirms all six fixes: captured `6792.272` gone from spec/vectors/report (survives only inside the review file itself → second-pass reviewer instructed to redact it post-merge), SI ids descriptively renamed, `SI-11` expects a concrete key with SR-4.2 lexicographic tie-break, `SI-12` feeds the name→uuid map, `SI-04`/`SI-19` consistent with the documented 42-char fixture shape, userRights conflict + `LC-R.2b-7` present, no trailers | REVIEW-R.2b second pass dispatched (delta `d97a46a..7f5bfd4` + review-file redaction + anchor-trap merge) | running |
| ~08:30 | R.2b | REVIEW-R.2b second pass: **MERGED** — `a16edc6`, redaction of the review file's own two captured-value quotes `f4dd6e4`, report `3dba9f4`; anti-recapture sweep 10 values × 3 capture trees = 0 hits (non-vacuous), id rules spot-verified against shipped `index.py` (drift closed), `[I]` audit 10/10 anchored, anchor-trap merge handled byte-exactly (12/12 entries + Result lines) | merged |
| ~08:40 | all | **Owner worked on `main` in parallel**: applied R.1 owner patches `01`/`02a`/`03`/`04` at `7971e41` (22:33) and strengthened the push guard at `163ec4a` (`02b` deliberately held for the R.3 window). Orchestrator verified the applied state: push-guard cases all pass, clean-room cases all pass, `run_gate.sh` exit 0 report-only. Merged runner worktrees removed; shared checkout untouched at `b3796a2` | verified |

## Final state

Night's plan completed: **R.1 + R.2a/b/c all reviewed and merged**;
stopping here at the owner gate. Nothing pushed by any agent; the owner
pushes. `main` = `3dba9f4` at close, working tree clean.

### Merged phases

| phase | merge | review artifact | notes |
|---|---|---|---|
| R.1 provenance gate | `5909b56` | `REVIEW-R.1.md` (2nd pass `2bbd480`) | 1st pass NOT MERGED on two leftover `Read first` fork paths + one overstated count; fixed in one re-run |
| R.2a protocol+auth spec | `6678ba6` | `REVIEW-R.2a.md` (2nd pass `de63613`) | 1st pass NOT MERGED on two evidence-attribution findings (`dev/` echo [O]→[X], prefix-agnostic rule); all vectors re-derived twice by the reviewer |
| R.2c controls spec | `04d4984` | `REVIEW-R.2c.md` (2nd pass `dcd8912`) | 1st pass NOT MERGED on undocumented `current` vector key + captured private IP in fixture; truncation incident (energy vector zeroed by an external actor mid-run) proven faithfully restored |
| R.2b structure spec | `a16edc6` | `REVIEW-R.2b.md` (2nd pass `3dba9f4`) | 1st pass NOT MERGED on 6 findings incl. a captured kWh reading in a fixture and four non-executable index vectors; redaction commit `f4dd6e4` masks the value the review file itself quoted |

Every lane was bounced exactly once and passed its second pass; nothing
ended NOT MERGED. Spec suite on `main`: `docs/spec/{protocol,auth,structure}.md`,
`docs/spec/controls/` (13 files), `docs/spec/vectors/` (17 files, ~360
language-neutral cases), 12 new `LIVE-CHECKS.md` entries — all gates green
(citations lint, forbidden-word sweeps, battery 1774 tests).

### Owner gate status — "R.1 owner patches applied + contract-gate list decided"

- **Patches: applied by the owner tonight.** `01` push guard, `02a`
  clean-room read block (`AIOLXONE_CLEAN_ROOM=1`), `03` AGENTS rule 4 (N5),
  `04` prek/CI report-only gate — in `7971e41`/`163ec4a`; case suites
  re-run green against the live guards. `02b` (unconditional deny profile)
  awaits the R.3 window, as designed.
- **Contract gate: still open — this is what blocks R.3.**
  `docs/provenance/contract-gate.md`: CG-1 async callbacks · CG-2
  `to_jsonable` rejects sets · CG-3 single redaction hook · CG-4 corpus
  `{hash}` wildcard as contract · **CG-5 restate-vs-rebuild for the merged
  A.2 files (R.3 cannot start on `contract.py` without it)** · CG-6 spec
  rules name their live checks (de facto satisfied by R.2: every `[I]`
  header is anchored).

### Open [I] rules per spec (all drafted, none run — hard rule 1)

| spec | new live checks | inherited anchors |
|---|---|---|
| protocol/auth | `LC-R.2a-1` reply envelope · `LC-R.2a-2` pre-10.2 refresh form · `LC-R.2a-3` plain keyexchange on fw 17 (cheapest, gates the start sequence) | `LC-A.3-1..3`, `LC-A.4-1/2`, `LC-A.2-1`, `LC-A.5-1`, `F#8`–`F#10`, `F#12` |
| structure | `LC-R.2b-1..7` (firmware shapes, key-spelling survey, unit-suffix census, cover-lock reach, list-valued states, walk depth, `userRights` shape) | `F#8`, `F#21` (half), `F#28`, `LC-A.8-1`, `LC-A.8-2`/`LC-A.12-7` |
| controls | `LC-R.2c-1` Alarm `dismv` polarity (spec and shipped builder are exact opposites) · `LC-R.2c-2` argument format (locale dot/comma, trailing `.0`, colour separator) | `LC-A.9-*`…`LC-A.12-*` families |

Overall: 41 `LC-A.*` + 9 `F#` + 12 `LC-R.2*` = 62 open checks, none run.

### Decisions and debts for the owner / R.6

1. **Tag vocabulary fold:** one "our own decision" concept written three
   ways — `[P]` (R.2a, reviewer-accepted), `[policy]`+`[contract]` (R.2b,
   legend now complete), `[S]` (R.2c, reviewer-accepted). Each reviewer
   accepted in-lane usage; the orchestrator deliberately did not late-edit
   reviewed spec text. Fold one spelling into AGENTS rule 8 + the skills at
   R.6.
2. **Dangling pointer:** merged `docs/spec/protocol.md:391` delegates the
   "seconds since 2009, Miniserver-local" base to "the controls spec", but
   no controls spec carries it (AlarmClock/statistics are outside R.2c's
   families) — re-point to an extras spec or its own LC entry.
3. **Meter `legacy` type-word:** the documented `details.type` value
   collides with the RUN-file forbidden-word grep (the R.1 citation lint
   does *not* flag it) — grant the narrow exemption or schedule a contract
   rename; `energy.md` cites line-only and survives either.
4. **Merged-docs drift list** (code right, docs wrong): `drill`→
   `startDrill`, `autoOn/autoOff`→`auto/NoAuto`, TimedSwitch phantom
   states. Plus R.2a's finding that merged `docs/protocol/auth.md:60`'s
   fixed-key-exchange-key claim contradicts the pages it cites (spec
   resolved it [D+X]; the old doc line wants correcting at R.4).
5. **N7 defect pin:** `plan_turn_on`'s or-chain sends explicit 0 %
   brightness as 100 % (vector `ctl-lt-014` expects the intended
   behaviour) — R.3 regression target, proof of non-vacuity by
   construction.
6. **`docs/spec/transport.md` does not exist** — R.1's stated prerequisite
   for reopening the A.5 gate for A.6; still missing.
7. **`lxcommunicator` licence unrecorded** — owner call before R.3 cites
   it `[X]` in shipped specs (R.2 already cites it [X] in specs; R.4
   wording should not depend on it until cleared).
8. **A.16 debt** (pre-existing): untrack `scripts/__pycache__/*.pyc` — the
   artifact bit every lane tonight.

### Incidents (all disclosed, all contained)

- R.2b runner's final report lost to a provider session error — branch
  state verified commit-by-commit instead; second pass reviewed blind.
- One reviewer session died on HTTP 502; resumed warm, finished clean.
- The R.2b first-pass reviewer's stash cycle in `.wt/main` destroyed one
  pending orchestrator log edit (re-applied); later review briefs forbid
  touching `.wt/main`'s working tree at all.
- An external actor zeroed one vector file mid-run (R.2c); restored from
  git, faithfulness proven byte-wise at review.
- The owner committed to `main` during the night (patch application
  above) — handled with merge-retries; no collision.

## Continuation — 2026-11-02 (owner gate passed; R.2d)

| Time | Pkg | Action | Result |
|---|---|---|---|
| 23:22 | gate | Owner decided the contract gate (`6b72744`, `contract-gate.md` §Owner decisions): CG-1/2/4/6 accepted, CG-3 accepted-with-change (A.15 recorder + integration diagnostics always redact, leak-failing test), CG-5 middle route (restate sentences; rebuild `contract.py` implementation only). Owner gate "R.1 owner patches applied + contract-gate list decided" is **passed**; `RUN-R.2d.md` and `RUN-R.3.md` added | passed |
| 08:31 | R.2d | RUN-R.2d dispatched (fresh fixer session, `.wt/R.2d`, branch `wp/R.2d-transport-testing-spec` off `6b72744`): transport spec + testing-kit spec + `transport.json` vectors; CG-6 annotation pass across all specs (incl. the dangling 2009-base pointer fix); prompt clean-up of the twelve A.6/A.7/A.13–A.16 files (CG-3 rule into A.15); binding role text inherited verbatim from RUN-R.2a. Orchestrator brief adds: binding CG rulings; new specs use the `[P]` tag (suggestion, no cross-lane renames — the R.6 fold is not this lane); LIVE-CHECKS append after `LC-R.2b-7` above `## Settled` with the anchor-trap hygiene; per-file `json.tool`; bash-only external reads; no `.wt/main`/shared-checkout touching; no push in any spelling | running |
| ~08:32 | R.3 | Owner-side parallel session: an R.3 orchestrator run correctly stopped at the `CLEAN_ROOM=1` gate and logged to this file (`abdced8`) — no R.3 lanes started; noted here because it commits to the same log | ok |
| ~10:05 | R.2d | RUN-R.2d reported: `wp/R.2d-transport-testing-spec` @ `0891fdd` (2 commits, 19 files) — transport.md (319 l) + testing.md (302 l), `vectors/transport.json` (**63** cases, RFC 5737 ranges only), CG-6 pass (2 merged-spec edits: protocol.md 2009-base pointer → SR-2.5, audio.md F#-claim fix), LC-R.2d-1/2 appended after LC-R.2b-7; twelve prompts cleaned (residual grep zero hits; A.15 gained CG-3 rule + leak-test requirement); disclosed a reverted out-of-scope batch touch of A.4/A.5/A.10–A.12 prompts — **verified absent from the committed diff**; also surfaced that A.16's "no gates" claim is stale (gitleaks/wheel-scan/push-guard all live) and its five cited evidence commits exist on no ref here. Orchestrator spot-check: file set exact, no code, no trailers, LC order correct, vector file follows the R.2 convention (id/source/given/expect) — but the **report's own vector-schema paragraph misdescribes it** (claims `group`/`in`/`status` keys, 62 cases; actual 63, none of those keys) | REVIEW-R.2d dispatched (R.2 gates + report-vs-artifact accuracy, annotation-only proof for the two merged-spec edits, CG-1/3/4 fidelity to owner rulings, 15-rule source spot-check, vector re-derivations, capture-recapture sweep, twelve-file grep, battery + merge) | running |
| ~11:10 | R.2d | REVIEW-R.2d: **NOT MERGED** — specs/vectors/prompt-cleanup all passed independent re-derivation (back-off twice over, close-code rows vs §7.4, CG-1 verbatim vs owner ruling, capture cross-check 0 hits non-vacuously, twelve-file grep empty, A.4/A.5/A.8–A.12 provably untouched, A.16 phantom commits confirmed absent); blocked on: **both new LC entries missing their `- **Result:** open` line** (artifact defect), the report systematically misdescribing its own vector file (62→63, wrong keys, wrong group counts), and further report-vs-artifact misses (line counts, an undelivered A.13 status table the unblock claim leans on, phantom `T-x` rule ids, wrong watchdog bound description). Suggestion: secured-queue prose `>` → `≥` to match its pinned vector | request changes |
| ~11:15 | R.2d | re-run dispatched (same session, findings 1–4 verbatim; A.13 table: add-and-source or withdraw-the-claim, runner's honest choice; LIVE-CHECKS Result-line count 59→61 demanded as a self-check before reporting). Review `51fcbc8` fast-forwarded into the branch | running |
| ~12:20 | R.2d | re-run reported: two commits `009edc7` + `1393ac3` (delta = exactly the six expected files); both `Result: open` lines byte-conformant (count 59→61, pure additions), report rewritten to shipped truth (63 cases, correct keys/group table, real section ids, 90 s non-strict watchdog, `/J19062:80` claim deleted), **A.13 route (a) taken**: `testing.md` §11 kit-status table added from the real `tests/testing/` files + the two honest gaps (gen-1 `gettoken` unserved; no client-side conformance scenarios), secured-queue prose conformed to `≥` in transport.md §5.3 + one clause in merged auth.md, tracker ids aligned; twelve-file grep still zero; battery green. Orchestrator spot-check: delta files exact, 61 Result lines, LC-R.2d-1/2 each end correctly, vectors untouched, no trailers | REVIEW-R.2d second pass dispatched (delta-only + route-(a) truth-check of §11 against the tree + byte-exact LIVE-CHECKS merge with the anchor trap) | running |

---

## R.3 session start and immediate stop (08:35, orchestrator)

A new orchestrator session for **WP-R R.3** (clean implementation, lanes per
`docs/rework/queue/RUN-R.3.md`) started at 08:31. Its prompt gates the whole
phase on `CLEAN_ROOM=1` in the session environment — because the guard
switches that activate the clean-room denials (`scripts/guard/guard_bash.sh:94`,
`guard_paths.sh:87`: `legacy/`, `PyLoxone`, `pyloxone_api`, the three RE-note
files) read the environment of the agent host process. Verified:
`echo $CLEAN_ROOM` → empty, `printenv CLEAN_ROOM` → unset in the host process
environment. **The orchestrator stopped before dispatching any lane**: with the
switch off, R.3 implementation runners would technically be able to open the
forbidden reference implementation, and the WP-R premise would be enforcement-
free. No lanes dispatched, no branches or worktrees created, nothing pushed.

**Owner step to unblock R.3:** launch the agent host with the switch on (e.g.
`env CLEAN_ROOM=1 <how you start the agent>`, or an `env` entry in
`opencode.json`), optionally confirm with
`CLEAN_ROOM=1 bash docs/provenance/owner-patches/guard-clean-room-cases.sh`
(the denied paths must be denied, allowed paths must pass), then restart the
R.3 session. The gate check stays in the orchestrator prompt; the host
provides the enforcement.

State seen at stop: `main` = `6b72744` (R.1+R.2 merged, RUN-R.3 dispatched-ready,
owner gate half-open, seven owner items in the previous final state). Night log
above untouched.

## Final state — 2026-11-02 close (orchestrator, R.2d)

| Time | Pkg | Action | Result |
|---|---|---|---|
| ~12:20 | R.2d | re-run reported: two commits `009edc7` + `1393ac3` (delta = exactly the six expected files); both `Result: open` lines byte-conformant (59→61, pure additions), report rewritten to shipped truth (63 cases, real keys/group table, real section ids, 90 s non-strict watchdog, `/J19062:80` claim deleted), **A.13 route (a)**: `testing.md` §11 kit-status table added from the real `tests/testing/` files + two honest gaps (gen-1 `gettoken` unserved; no client-side conformance scenarios), secured-queue prose conformed to `≥` (transport.md §5.3 + one clause in merged auth.md), tracker ids aligned; twelve-file grep zero; battery green. Orchestrator spot-check: delta files exact, 61 Result lines, vectors untouched, no trailers | REVIEW-R.2d second pass dispatched |
| ~13:30 | R.2d | REVIEW-R.2d second pass: **MERGED** — `41528d3`, report `bac54df`; findings 1–6 all verified fixed mechanically (63-case recount exact, route-(a) table rows checked against the real `tests/testing/` files, both gaps true, `secured-002` consistent with conformed prose); predicted LIVE-CHECKS conflict did not materialise (branch base already carried a/c/b entries); post-merge main: 61 Result lines, 14 `LC-R.*` headers all above `## Settled`, zero deleted main-side lines, 1774 tests, citations clean | merged |

**Merged phase:** R.2d — merge `41528d3`, second-pass review `bac54df`
(run commits `1916959`/`0891fdd`, fixes `009edc7`/`1393ac3`, review file
`51fcbc8`). First pass NOT MERGED (two missing live-check `Result:` lines +
report-vs-artifact misstatements), fixed in one re-run, passed the second
pass. Nothing else ended NOT MERGED. Runner worktree `.wt/R.2d` removed;
shared checkout untouched at `b3796a2`; `main` = `bac54df`, clean; nothing
pushed — the owner pushes.

**Spec suite is now complete for R.3:** `docs/spec/` carries protocol, auth,
structure, transport, testing + 13 controls specs and 18 vector files; all
twelve implementer prompts (A.6/A.7/A.13–A.16 + RUNs) are reference-free;
CG-1/CG-3/CG-4 rulings are embedded as behaviour; CG-6 holds suite-wide.
Open items carried forward unchanged from the R.2 final state (tag-vocabulary
fold, Meter `legacy` word, merged-docs drift list, N7 pin, `lxcommunicator`
licence call, `__pycache__` untracking) plus two new non-blocking notes:
`WP-A.7:154` backoff row wrapped across two lines (renders as a split table
row — join next touch) and `testing.md` §11's "172 kit tests" is 185 at the
current tree. The A.13 queue-row unblock is deliberately **not** flipped: it
is the owner's/next orchestrator's call at R.3 start, not an action from this
session.

**STOP.** Next phase is R.3 per `RUN-R.3.md` — it requires a session started
by the owner with `CLEAN_ROOM=1`; no R.3 lane and no A-package was started
here.
