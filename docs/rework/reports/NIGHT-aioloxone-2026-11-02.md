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

Current phase: R.2b review in flight (last of the three lanes; R.2a merged
`6678ba6`, R.2c merged `04d4984`). Next: on its verdict — merge (with the
anchor trap warning already sent) or one re-run — then tag-notation
reconciliation (`[P]`/`[policy]`/`[contract]`/`[S]`), the `protocol.md:391`
2009-base re-point, Final state, STOP at the owner gate.
